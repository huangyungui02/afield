"""验证官方 ConversationStore 算法与 SQLAlchemy 原语的接线。"""

from asyncio import gather
from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic_ai import Conversation
from pydantic_ai.conversation_store import ConversationConflict, ConversationRecord
from pydantic_ai.messages import ModelRequest, UserPromptPart
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tables import AgentConversation, ConversationEntry


def message(text):
    return ModelRequest(
        parts=[UserPromptPart(text, timestamp=datetime(2026, 12, 1, tzinfo=UTC))]
    )


@pytest.mark.anyio
async def test_append_window_branch_fork_and_delete_shared_history(
    tmp_path, store_factory, create_travel
):
    store = await store_factory(tmp_path / "history.db")
    conversations = store.conversations

    travel = await create_travel(store)
    conversation = await conversations.load_agent(travel.id)
    agent_id = conversation.conversation_id
    conversation.messages.append(message("杭州"))
    entries = await conversations.save(conversation)
    assert len(entries) == 1
    assert await conversations.save(conversation) == []
    conversation.messages.append(message("两晚"))
    assert len(await conversations.save(conversation)) == 1
    loaded_entries = await conversations.load_entries(agent_id)
    assert loaded_entries is not None and len(loaded_entries) == 2
    window = await conversations.load(agent_id, limit=1)
    assert window is not None
    assert window.messages == [message("两晚")]
    window.messages.append(message("近车站"))
    await conversations.save(window)
    assert len((await conversations.load(agent_id)).messages) == 3
    assert await conversations.load(agent_id, scope="other") is None
    assert await conversations.list_conversations(scope="other") == []
    assert len(await conversations.list_conversations(scope=travel.id)) == 1

    fork = await conversations.fork(
        agent_id, at=1, new_conversation_id="fork", scope=travel.id
    )
    fork_entries = await conversations.load_entries("fork")
    assert fork_entries is not None and fork_entries[0].id == entries[0].id
    fork.messages.append(message("改成一天"))
    await conversations.save(fork)
    first = await conversations.load(agent_id)
    assert first is not None
    branch = await conversations.branch(
        agent_id, at=1, expected_revision=first.revision
    )
    branch.messages.append(message("改住湖边"))
    await conversations.save(branch)
    reopened = (await store_factory(tmp_path / "history.db")).conversations
    assert (await reopened.load(agent_id)).messages == [
        message("杭州"),
        message("改住湖边"),
    ]
    record = await reopened.read_record(agent_id)
    assert record is not None and record.branches

    await conversations.delete(agent_id, scope="other")
    assert await conversations.load(agent_id) is not None
    await conversations.delete(agent_id)
    assert await conversations.load(agent_id) is None
    assert (await reopened.load("fork")).messages == [
        message("杭州"),
        message("改成一天"),
    ]
    # 官方允许后端保留消息日志；删除不能破坏其他会话共享的历史。
    await conversations.delete("fork")
    assert await conversations.load("fork") is None


@pytest.mark.anyio
async def test_stale_write_and_missing_fork_head_roll_back(
    tmp_path, store_factory, create_travel
):
    store = await store_factory(tmp_path / "conflicts.db")
    conversations = store.conversations

    travel = await create_travel(store)
    conversation = await conversations.load_agent(travel.id)
    agent_id = conversation.conversation_id
    conversation.messages.append(message("杭州"))
    await conversations.save(conversation)
    stale = await conversations.load(agent_id)
    current = await conversations.load(agent_id)
    assert stale is not None and current is not None
    current.messages.append(message("两人"))
    await conversations.save(current)
    stale.messages.append(message("三人"))
    with pytest.raises(ConversationConflict):
        await conversations.save(stale)
    with pytest.raises(ConversationConflict):
        await conversations.save(
            Conversation(conversation_id=agent_id, messages=[message("覆盖")])
        )
    missing = ConversationRecord(
        conversation_id="missing", head_id="deleted-entry", forked_from=agent_id
    )
    with pytest.raises(ConversationConflict):
        await conversations.write_record(missing, expected_revision=None)
    assert await conversations.load("missing") is None
    assert (await conversations.load(agent_id)).messages == current.messages
    async with AsyncSession(store.engine) as session:
        assert (
            await session.scalar(select(func.count()).select_from(ConversationEntry))
        ) == 2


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
    record = await conversations.read_record(agent_id)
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
    assert (await conversations.read_record(agent_id)).head_id == record.head_id


@pytest.mark.anyio
async def test_inflight_load_can_finish_from_retained_log_after_delete(
    tmp_path, monkeypatch, store_factory, create_travel
):
    store = await store_factory(tmp_path / "delete-race.db")
    conversations = store.conversations
    travel = await create_travel(store)
    history = await conversations.load_agent(travel.id)
    history.messages.append(message("杭州"))
    await conversations.save(history)
    agent_id = history.conversation_id
    read_history = conversations.read_history

    async def delete_before_history(head_id, *, limit=None):
        await conversations.delete(agent_id)
        return await read_history(head_id, limit=limit)

    monkeypatch.setattr(conversations, "read_history", delete_before_history)
    # 读取已取得记录时可以完成该次快照；之后的读取必须看不到已删除会话。
    loaded = await conversations.load(agent_id)
    assert loaded is not None and loaded.messages == [message("杭州")]
    assert await conversations.load(agent_id) is None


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

    await store.delete_conversation(trip.id)
    async with AsyncSession(store.engine) as session:
        assert (
            await session.scalar(
                select(func.count())
                .select_from(AgentConversation)
                .where(AgentConversation.conversation_id == trip.id)
            )
        ) == 0
    assert await store.conversations.load_agent(other_trip.id, "map") is not None
