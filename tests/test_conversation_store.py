"""验证官方消息存储与旅行数据库的接线。"""

from asyncio import gather
from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic_ai.conversation_store import ConversationConflict
from pydantic_ai.messages import ModelRequest, UserPromptPart
from pydantic_ai_harness.conversation_store import PostgresConversationStore
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tables import AgentConversation


def message(text):
    return ModelRequest(
        parts=[UserPromptPart(text, timestamp=datetime(2026, 12, 1, tzinfo=UTC))]
    )


@pytest.mark.anyio
async def test_rename_and_save_without_rewriting_history(
    tmp_path, store_factory, create_travel
):
    store = await store_factory(tmp_path / "titles.db")
    conversations = store.conversations
    created = await create_travel(store)
    conversation = await conversations.load_agent(created.id)
    agent_id = conversation.conversation_id
    await conversations.rename(created.id, "自己起的名字")
    await conversations.save_messages(
        created.id, conversation, [message("杭州")], "running"
    )
    record = await conversations._history.read_record(agent_id)
    await conversations.save_messages(
        created.id,
        await conversations.load_agent(created.id),
        [message("杭州")],
        "completed",
    )
    recovered = await conversations.load_agent(created.id)
    metadata = await conversations.get(created.id)
    assert metadata.title == "自己起的名字"
    assert metadata.outcome == "completed"
    assert recovered.messages == [message("杭州")]
    assert (
        await conversations._history.read_record(agent_id)
    ).head_id == record.head_id


@pytest.mark.anyio
async def test_travel_owns_unique_agent_histories(
    tmp_path, store_factory, create_travel
):
    store = await store_factory(tmp_path / "agent-ownership.db")
    trip = await create_travel(store)
    other_trip = await create_travel(store)
    travel = await store.conversations.load_agent(trip.id)
    assert await store.conversations.load_agent(trip.id, "map") is None
    map_history, repeated = await gather(
        store.conversations.load_or_create_agent(trip.id, "map"),
        store.conversations.load_or_create_agent(trip.id, "map"),
    )
    other_map = await store.conversations.load_or_create_agent(other_trip.id, "map")
    for value in (trip.id, travel.conversation_id, map_history.conversation_id):
        assert str(UUID(value)) == value
    assert len({trip.id, travel.conversation_id, map_history.conversation_id}) == 3
    assert map_history.conversation_id == repeated.conversation_id
    assert map_history.conversation_id != other_map.conversation_id
    assert [r.id for r in await store.conversations.list(user_id=trip.user_id)] == [
        trip.id
    ]

    map_history.messages.append(message("同一条查询"))
    await store.conversations.save_agent(trip.id, map_history)
    with pytest.raises(ConversationConflict):
        await store.conversations.save_agent(other_trip.id, map_history)
    other_map.messages.append(message("同一条查询"))
    await store.conversations.save_agent(other_trip.id, other_map)
    fork = await store.conversations._history.fork(map_history.conversation_id)
    await store.delete_conversation(trip.id)
    await store.delete_conversation(trip.id)
    assert await store.conversations._history.list_conversations(scope=trip.id) == []
    assert await store.conversations._history.load(fork.conversation_id) is None
    async with AsyncSession(store.engine) as session:
        assert (
            await session.scalar(
                select(func.count())
                .select_from(AgentConversation)
                .where(AgentConversation.conversation_id == trip.id)
            )
        ) == 0
    assert (await store.conversations.load_agent(other_trip.id, "map")).messages == [
        message("同一条查询")
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("isolation_level", ["READ COMMITTED", "REPEATABLE READ"])
async def test_travel_delete_rolls_back_history_on_failure(
    tmp_path, monkeypatch, store_factory, create_travel, isolation_level
):
    store = await store_factory(tmp_path / "delete-rollback.db")
    store.engine.update_execution_options(isolation_level=isolation_level)
    trip = await create_travel(store)
    history = await store.conversations.load_agent(trip.id)
    history.messages.append(message("杭州"))
    await store.conversations.save_agent(trip.id, history)
    delete_record = PostgresConversationStore.delete_record

    async def fail_after_deleting(self, *args, **kwargs):
        await delete_record(self, *args, **kwargs)
        raise RuntimeError("删除步骤失败")

    with monkeypatch.context() as patch:
        patch.setattr(PostgresConversationStore, "delete_record", fail_after_deleting)
        with pytest.raises(RuntimeError, match="删除步骤失败"):
            await store.delete_conversation(trip.id)

    assert (await store.conversations.get(trip.id)).id == trip.id
    assert (await store.conversations.load_agent(trip.id)).messages == [message("杭州")]
    await store.delete_conversation(trip.id)
    assert await store.conversations.load_agent(trip.id) is None
