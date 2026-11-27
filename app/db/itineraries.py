"""按会话逐日保存行程。"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Itinerary
from app.models.itineraries import DayItinerary, ItineraryPlace, SavedDayItinerary


class ItineraryStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self,
        conversation_id: str,
        itinerary: DayItinerary,
        tool_call_id: str,
        *,
        map_places: dict[str, ItineraryPlace] | None = None,
    ) -> SavedDayItinerary:
        async with AsyncSession(self.engine) as session, session.begin():
            saved = SavedDayItinerary(
                **itinerary.model_dump(),
                id=tool_call_id,
                map_places=map_places or {},
            )
            statement = insert(Itinerary).values(
                conversation_id=conversation_id,
                date=itinerary.date,
                data=saved.model_dump(mode="json"),
            )
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[Itinerary.conversation_id, Itinerary.date],
                    set_={"data": statement.excluded.data},
                )
            )
            return saved

    async def get(self, conversation_id: str, day: date) -> SavedDayItinerary | None:
        async with AsyncSession(self.engine) as session:
            record = await session.get(Itinerary, (conversation_id, day))
            return SavedDayItinerary.model_validate(record.data) if record else None

    async def list(self, conversation_id: str) -> list[SavedDayItinerary]:
        async with AsyncSession(self.engine) as session:
            records = await session.scalars(
                select(Itinerary)
                .where(Itinerary.conversation_id == conversation_id)
                .order_by(Itinerary.date)
            )
            return [SavedDayItinerary.model_validate(record.data) for record in records]
