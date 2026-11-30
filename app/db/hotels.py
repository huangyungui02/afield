"""按会话保存和查询飞猪住宿快照。"""

from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Hotel


class HotelStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self,
        conversation_id: str,
        search_id: str,
        items: list[dict],
    ) -> list[dict]:
        if not items:
            return []
        fetched_at = datetime.now(UTC)
        rows = [
            {
                "conversation_id": conversation_id,
                "id": f"{search_id}:{item['shId']}",
                "raw_data": item,
                "fetched_at": fetched_at,
            }
            for item in items
        ]
        records = {row["id"]: row for row in rows}

        statement = insert(Hotel).values(list(records.values()))
        async with AsyncSession(self.engine) as session, session.begin():
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[Hotel.conversation_id, Hotel.id],
                    set_={
                        "raw_data": statement.excluded.raw_data,
                        "fetched_at": statement.excluded.fetched_at,
                    },
                )
            )
        return [{**row["raw_data"], "option_id": row["id"]} for row in rows]

    async def get(self, conversation_id: str, snapshot_id: str) -> Hotel | None:
        async with AsyncSession(self.engine) as session:
            return await session.get(Hotel, (conversation_id, snapshot_id))
