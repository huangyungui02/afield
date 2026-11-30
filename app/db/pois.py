"""按会话保存和查询飞猪 POI 快照。"""

from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Poi


class PoiStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(self, conversation_id: str, items: list[dict]) -> None:
        if not items:
            return
        fetched_at = datetime.now(UTC)
        records = {
            item["id"]: {
                "conversation_id": conversation_id,
                "id": item["id"],
                "raw_data": item,
                "fetched_at": fetched_at,
            }
            for item in items
        }

        statement = insert(Poi).values(list(records.values()))
        async with AsyncSession(self.engine) as session, session.begin():
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[Poi.conversation_id, Poi.id],
                    set_={
                        "raw_data": statement.excluded.raw_data,
                        "fetched_at": statement.excluded.fetched_at,
                    },
                )
            )

    async def get(self, conversation_id: str, poi_id: str) -> Poi | None:
        async with AsyncSession(self.engine) as session:
            return await session.get(Poi, (conversation_id, poi_id))
