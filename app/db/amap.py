"""按对话缓存高德 POI 详情。"""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import AmapPoi


class AmapPoiStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(self, conversation_id: str, poi: dict) -> None:
        statement = insert(AmapPoi).values(
            conversation_id=conversation_id, id=poi["id"], raw_data=poi
        )
        async with AsyncSession(self.engine) as session, session.begin():
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[AmapPoi.conversation_id, AmapPoi.id],
                    set_={
                        "raw_data": statement.excluded.raw_data,
                        "updated_at": statement.excluded.updated_at,
                    },
                )
            )

    async def get(self, conversation_id: str, poi_id: str) -> dict | None:
        async with AsyncSession(self.engine) as session:
            return await session.scalar(
                select(AmapPoi.raw_data).where(
                    AmapPoi.conversation_id == conversation_id, AmapPoi.id == poi_id
                )
            )

    async def list(self, conversation_id: str) -> list[dict]:
        async with AsyncSession(self.engine) as session:
            return list(
                await session.scalars(
                    select(AmapPoi.raw_data)
                    .where(AmapPoi.conversation_id == conversation_id)
                    .order_by(AmapPoi.id)
                )
            )
