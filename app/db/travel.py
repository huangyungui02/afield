"""旅行咨询的业务存储入口。"""

from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.db.conversations import ConversationStore
from app.db.flyai import FlyaiStore
from app.db.itineraries import ItineraryStore
from app.db.tables import Conversation, FlyaiResult, Itinerary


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
        self.flyai = FlyaiStore(self.engine)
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
                (FlyaiResult, FlyaiResult.conversation_id),
                (Itinerary, Itinerary.conversation_id),
            ):
                await session.execute(delete(table).where(column == conversation_id))


@dataclass(frozen=True)
class TravelRun:
    store: TravelStore
    travel_id: str
