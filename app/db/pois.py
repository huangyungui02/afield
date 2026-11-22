"""按会话保存和查询飞猪 POI 快照。"""

from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Poi
from app.models.pois import PoiDetails, SavedPoi


class PoiStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(self, conversation_id: str, items: list[object]) -> None:
        records = {}
        fetched_at = datetime.now(UTC)
        for item in items:
            try:
                details = PoiDetails.model_validate(item)
            except ValidationError:
                continue
            records[details.poi_id] = {
                "conversation_id": conversation_id,
                "id": details.poi_id,
                "raw_data": item,
                "fetched_at": fetched_at,
            }
        if not records:
            return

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

    async def get(self, conversation_id: str, poi_id: str) -> SavedPoi | None:
        async with AsyncSession(self.engine) as session:
            record = await session.get(Poi, (conversation_id, poi_id))
            return self._to_saved_poi(record) if record is not None else None

    async def get_many(
        self, conversation_id: str, poi_ids: list[str]
    ) -> dict[str, SavedPoi]:
        async with AsyncSession(self.engine) as session:
            records = await session.scalars(
                select(Poi).where(
                    Poi.conversation_id == conversation_id, Poi.id.in_(poi_ids)
                )
            )
            return {record.id: self._to_saved_poi(record) for record in records}

    @staticmethod
    def _to_saved_poi(record: Poi) -> SavedPoi:
        return SavedPoi.model_validate(
            {**record.raw_data, "fetched_at": record.fetched_at}
        )
