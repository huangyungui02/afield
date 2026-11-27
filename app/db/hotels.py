"""按会话保存和查询飞猪住宿快照。"""

from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Hotel
from app.models.hotels import HotelDetails, HotelStay, SavedHotel


def hotel_snapshot_id(search_id: str, hotel_id: str) -> str:
    return f"{search_id}:{hotel_id}"


class HotelStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self,
        conversation_id: str,
        search_id: str,
        stay: HotelStay | None,
        items: list[object],
    ) -> None:
        records = {}
        fetched_at = datetime.now(UTC)
        stay_data = stay.model_dump(mode="json") if stay else None
        for item in items:
            try:
                details = HotelDetails.model_validate(item)
            except ValidationError:
                continue
            records[details.hotel_id] = {
                "conversation_id": conversation_id,
                "id": hotel_snapshot_id(search_id, details.hotel_id),
                "raw_data": {"item": item, "stay": stay_data},
                "fetched_at": fetched_at,
            }
        if not records:
            return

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

    async def get(self, conversation_id: str, snapshot_id: str) -> SavedHotel | None:
        async with AsyncSession(self.engine) as session:
            record = await session.get(Hotel, (conversation_id, snapshot_id))
            if record is None:
                return None
            return SavedHotel.model_validate(
                {
                    **record.raw_data.get("item", record.raw_data),
                    "stay": record.raw_data.get("stay"),
                    "fetched_at": record.fetched_at,
                }
            )
