"""按对话缓存高德 POI 详情。"""

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import AmapPoi
from app.models.itineraries import MapStop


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

    async def map_stops(
        self, conversation_id: str, poi_ids: set[str]
    ) -> dict[str, MapStop]:
        if not poi_ids:
            return {}
        async with AsyncSession(self.engine) as session:
            rows = await session.execute(
                select(AmapPoi.id, AmapPoi.raw_data).where(
                    AmapPoi.conversation_id == conversation_id, AmapPoi.id.in_(poi_ids)
                )
            )
            stops = {}
            for poi_id, data in rows:
                location = data.get("location")
                if not isinstance(location, str):
                    continue
                longitude, _, latitude = location.partition(",")
                try:
                    stops[poi_id] = MapStop.model_validate(
                        {
                            "amap_place_id": poi_id,
                            "name": data.get("name"),
                            "longitude": longitude,
                            "latitude": latitude,
                        }
                    )
                except ValidationError:
                    continue
            return stops
