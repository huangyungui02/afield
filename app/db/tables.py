"""业务数据与外部查询快照的存储表。"""

from datetime import date as CalendarDate
from datetime import datetime
from decimal import Decimal
from secrets import token_hex
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(default="新的旅行")
    outcome: Mapped[str] = mapped_column(default="completed")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_conversations_recent", updated_at.desc(), "id"),)


class AgentConversation(Base):
    __tablename__ = "agent_conversations"

    id: Mapped[str] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    agent_key: Mapped[str | None]

    __table_args__ = (UniqueConstraint("conversation_id", "agent_key"),)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    invite_code: Mapped[str] = mapped_column(unique=True, default=lambda: token_hex(12))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserPreference(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    content: Mapped[str] = mapped_column(Text, server_default="")
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    refresh_token_hash: Mapped[str]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Itinerary(Base):
    __tablename__ = "itineraries"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    date: Mapped[CalendarDate] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)


class AmapPoi(Base):
    __tablename__ = "amap_pois"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    raw_data: Mapped[dict] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class FlyaiResult(Base):
    """一次飞猪查询返回的一条候选。"""

    __tablename__ = "flyai_results"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    type: Mapped[str]
    raw_data: Mapped[dict] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    purchase_url: Mapped[str | None]

    __table_args__ = (
        CheckConstraint(
            "type IN ('poi', 'train', 'flight', 'hotel', 'other')",
            name="ck_flyai_results_type",
        ),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    tool_call_id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    context: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "kind IN ('train', 'flight', 'hotel', 'product')",
            name="ck_recommendations_kind",
        ),
        UniqueConstraint("conversation_id", "tool_call_id", "kind"),
    )


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"

    conversation_id: Mapped[str] = mapped_column(primary_key=True)
    tool_call_id: Mapped[str] = mapped_column(primary_key=True)
    result_id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    position: Mapped[int]
    reason: Mapped[str | None]
    adopted: Mapped[bool] = mapped_column(server_default=text("false"))
    synced_adopted: Mapped[bool] = mapped_column(server_default=text("false"))

    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "tool_call_id", "kind"],
            [
                "recommendations.conversation_id",
                "recommendations.tool_call_id",
                "recommendations.kind",
            ],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["conversation_id", "result_id"],
            ["flyai_results.conversation_id", "flyai_results.id"],
            deferrable=True,
            initially="DEFERRED",
        ),
        UniqueConstraint("conversation_id", "tool_call_id", "position"),
        Index("ix_recommendation_items_result", "conversation_id", "result_id"),
        Index(
            "ix_recommendation_items_adopted",
            "conversation_id",
            "tool_call_id",
            unique=True,
            postgresql_where=text("adopted AND kind IN ('train', 'flight', 'hotel')"),
        ),
    )
