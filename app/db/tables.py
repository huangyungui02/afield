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
    UniqueConstraint,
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
    # 独立的 PydanticAI fork 继承旅行归属，但不占用 Agent 的常用历史。
    agent_key: Mapped[str | None]
    scope: Mapped[str | None]
    revision: Mapped[str]
    record_data: Mapped[dict] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("conversation_id", "agent_key"),
        Index("ix_agent_conversations_scope_recent", "scope", updated_at.desc(), "id"),
    )


class ConversationEntry(Base):
    __tablename__ = "conversation_entries"

    id: Mapped[str] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    parent_id: Mapped[str | None] = mapped_column(index=True)
    message_data: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("conversation_id", "id"),
        ForeignKeyConstraint(
            ["conversation_id", "parent_id"],
            ["conversation_entries.conversation_id", "conversation_entries.id"],
            deferrable=True,
            initially="DEFERRED",
        ),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    invite_code: Mapped[str] = mapped_column(unique=True, default=lambda: token_hex(12))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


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
