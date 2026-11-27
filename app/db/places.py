"""会话内的高德地点详情快照。"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Place
from app.models.itineraries import ItineraryPlace


class PlaceStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self, conversation_id: str, fields: dict[str, Any], raw_data: dict[str, Any]
    ) -> None:
        statement = insert(Place).values(
            **fields,
            conversation_id=conversation_id,
            raw_data=raw_data,
            fetched_at=datetime.now(UTC),
        )
        async with AsyncSession(self.engine) as session, session.begin():
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[Place.conversation_id, Place.id],
                    set_={
                        column.name: getattr(statement.excluded, column.name)
                        for column in Place.__table__.columns
                        if not column.primary_key
                    },
                )
            )

    async def list_details(self, conversation_id: str) -> list[dict[str, Any]]:
        async with AsyncSession(self.engine) as session:
            details = await session.scalars(
                select(Place.raw_data)
                .where(Place.conversation_id == conversation_id)
                .order_by(Place.id)
            )
            return list(details)

    async def map_places(
        self, conversation_id: str, place_ids: set[str]
    ) -> dict[str, ItineraryPlace]:
        if not place_ids:
            return {}
        async with AsyncSession(self.engine) as session:
            places = await session.scalars(
                select(Place).where(
                    Place.conversation_id == conversation_id, Place.id.in_(place_ids)
                )
            )
            return {
                place.id: ItineraryPlace(
                    id=place.id,
                    name=place.name,
                    longitude=place.longitude,
                    latitude=place.latitude,
                )
                for place in places
                if place.longitude is not None and place.latitude is not None
            }
