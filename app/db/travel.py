"""旅行咨询的业务存储入口。"""

from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.db.conversations import ConversationStore
from app.db.hotels import HotelStore
from app.db.itineraries import ItineraryStore
from app.db.pois import PoiStore
from app.db.products import ProductStore
from app.db.tables import Conversation, Hotel, Itinerary, Poi, Product, Transport
from app.db.transport import TransportStore


class TravelStore:
    def __init__(self, database: str):
        # 各 Store 共用异步 Engine，每个操作独立创建 Session。
        url = make_url(database)
        if url.get_backend_name() != "postgresql":
            raise ValueError("DATABASE_URL 必须使用 PostgreSQL")
        self.engine = create_async_engine(
            url.set(drivername="postgresql+psycopg"),
            pool_pre_ping=True,
            hide_parameters=True,
        )
        self.conversations = ConversationStore(self.engine)
        self.products = ProductStore(self.engine)
        self.pois = PoiStore(self.engine)
        self.hotels = HotelStore(self.engine)
        self.transport = TransportStore(self.engine)
        self.itineraries = ItineraryStore(self.engine)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        await self.engine.dispose()

    async def delete_conversation(self, conversation_id: str) -> None:
        async with AsyncSession(self.engine) as session, session.begin():
            await session.execute(
                delete(Conversation).where(Conversation.id == conversation_id)
            )
            for table, column in (
                (Product, Product.conversation_id),
                (Itinerary, Itinerary.conversation_id),
                (Poi, Poi.conversation_id),
                (Hotel, Hotel.conversation_id),
                (Transport, Transport.conversation_id),
            ):
                await session.execute(delete(table).where(column == conversation_id))


@dataclass(frozen=True)
class TravelRun:
    store: TravelStore
    travel_id: str
