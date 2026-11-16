"""按会话逐日保存行程。"""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Arrangement, Itinerary
from app.models.arrangements import TravelArrangements
from app.models.itineraries import DayItinerary, SavedDayItinerary


class ItineraryStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self, conversation_id: str, itinerary: DayItinerary, tool_call_id: str
    ) -> SavedDayItinerary:
        async with AsyncSession(self.engine) as session, session.begin():
            arrangement = await session.get(
                Arrangement, conversation_id, with_for_update=True
            )
            if (
                arrangement is None
                or arrangement.data is None
                or arrangement.pending_data is not None
            ):
                raise ValueError("请先确认当前交通和住宿方案，再保存每日行程。")
            plan = TravelArrangements.model_validate(arrangement.data)
            start = plan.transports[0].departure_time.date()
            end = max(
                [
                    plan.transports[-1].arrival_time.date(),
                    *(stay.check_out for stay in plan.stays),
                ]
            )
            if not start <= itinerary.date <= end:
                raise ValueError(f"每日行程日期应在 {start} 至 {end} 之间。")
            saved = SavedDayItinerary(
                **itinerary.model_dump(),
                id=tool_call_id,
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

    async def list(self, conversation_id: str) -> list[SavedDayItinerary]:
        async with AsyncSession(self.engine) as session:
            records = await session.scalars(
                select(Itinerary)
                .where(Itinerary.conversation_id == conversation_id)
                .order_by(Itinerary.date)
            )
            return [SavedDayItinerary.model_validate(record.data) for record in records]
