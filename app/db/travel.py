"""旅行咨询的业务存储入口。"""

from dataclasses import dataclass

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.amap import AmapPoiStore
from app.db.conversations import ConversationStore
from app.db.flyai import FlyaiStore
from app.db.itineraries import ItineraryStore
from app.db.preferences import PreferenceStore
from app.db.recommendations import RecommendationStore
from app.models.preferences import Preferences


class TravelStore:
    def __init__(self, database: str):
        # 各 Store 共用异步 Engine，每个操作独立创建 Session。
        url = make_url(database)
        if url.get_backend_name() != "postgresql":
            raise ValueError("DATABASE_URL 必须使用 PostgreSQL")
        self.engine = create_async_engine(
            url.set(drivername="postgresql+asyncpg"),
            pool_pre_ping=True,
            hide_parameters=True,
        )
        self.conversations = ConversationStore(self.engine)
        self.flyai = FlyaiStore(self.engine)
        self.recommendations = RecommendationStore(self.engine)
        self.itineraries = ItineraryStore(self.engine)
        self.amap_pois = AmapPoiStore(self.engine)
        self.preferences = PreferenceStore(self.engine)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        await self.engine.dispose()

    async def delete_conversation(self, conversation_id: str) -> None:
        await self.conversations.delete_travel(conversation_id)


@dataclass(frozen=True)
class TravelRun:
    travel_id: str
    preferences: Preferences
