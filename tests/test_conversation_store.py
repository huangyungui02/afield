"""验证官方消息存储与旅行数据库的接线。"""

from asyncio import gather
from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic_ai import Conversation
from pydantic_ai.conversation_store import ConversationConflict, ConversationRecord
from pydantic_ai.messages import ModelRequest, UserPromptPart
from pydantic_ai_harness.conversation_store import PostgresConversationStore
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tables import AgentConversation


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
    entries = await conversations._history.save(conversation)
    assert len(entries) == 1
    assert await conversations._history.save(conversation) == []
    conversation.messages.append(message("两晚"))
    assert len(await conversations._history.save(conversation)) == 1
    loaded_entries = await conversations._history.load_entries(agent_id)
    assert loaded_entries is not None and len(loaded_entries) == 2
    window = await conversations._history.load(agent_id, limit=1)
    assert window is not None
    assert window.messages == [message("两晚")]
    window.messages.append(message("近车站"))
    await conversations._history.save(window)
    assert len((await conversations._history.load(agent_id)).messages) == 3
    assert await conversations._history.load(agent_id, scope="other") is None
    assert await conversations._history.list_conversations(scope="other") == []
    assert len(await conversations._history.list_conversations(scope=travel.id)) == 1

    fork = await conversations._history.fork(
        agent_id, at=1, new_conversation_id="fork", scope=travel.id
    )
    fork_entries = await conversations._history.load_entries("fork")
    assert fork_entries is not None and fork_entries[0].id == entries[0].id
    fork.messages.append(message("改成一天"))
    await conversations._history.save(fork)
    first = await conversations._history.load(agent_id)
    assert first is not None
    branch = await conversations._history.branch(
        agent_id, at=1, expected_revision=first.revision
    )
    branch.messages.append(message("改住湖边"))
    await conversations._history.save(branch)
    reopened = (await store_factory(tmp_path / "history.db")).conversations._history
    assert (await reopened.load(agent_id)).messages == [
        message("杭州"),
        message("改住湖边"),
    ]
    record = await reopened.read_record(agent_id)
    assert record is not None and record.branches

    await conversations._history.delete(agent_id, scope="other")
    assert await conversations._history.load(agent_id) is not None
    await conversations._history.delete(agent_id)
    assert await conversations._history.load(agent_id) is None
    assert (await reopened.load("fork")).messages == [
        message("杭州"),
        message("改成一天"),
    ]
    # 官方允许后端保留消息日志；删除不能破坏其他会话共享的历史。
    await conversations._history.delete("fork")
    assert await conversations._history.load("fork") is None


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
    await conversations._history.save(conversation)
    stale = await conversations._history.load(agent_id)
    current = await conversations._history.load(agent_id)
    assert stale is not None and current is not None
    current.messages.append(message("两人"))
    await conversations._history.save(current)
    stale.messages.append(message("三人"))
    with pytest.raises(ConversationConflict):
        await conversations._history.save(stale)
    with pytest.raises(ConversationConflict):
        await conversations._history.save(
            Conversation(conversation_id=agent_id, messages=[message("覆盖")])
        )
    missing = ConversationRecord(
        conversation_id="missing", head_id="deleted-entry", forked_from=agent_id
    )
    with pytest.raises(ConversationConflict):
        await conversations._history.write_record(missing, expected_revision=None)
    assert await conversations._history.load("missing") is None
    assert (await conversations._history.load(agent_id)).messages == current.messages
    async with AsyncSession(store.engine) as session:
        assert (
            await session.scalar(
                text("SELECT count(*) FROM agent_history_conv_entries")
            )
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
async def test_inflight_load_handles_deleted_history(
    tmp_path, monkeypatch, store_factory, create_travel
):
    store = await store_factory(tmp_path / "delete-race.db")
    conversations = store.conversations
    travel = await create_travel(store)
    history = await conversations.load_agent(travel.id)
    history.messages.append(message("杭州"))
    await conversations._history.save(history)
    agent_id = history.conversation_id
    read_history = conversations._history.read_history

    async def delete_before_history(head_id, *, limit=None):
        await conversations._history.delete(agent_id)
        return await read_history(head_id, limit=limit)

    monkeypatch.setattr(conversations._history, "read_history", delete_before_history)
    # 官方 Store 发现日志已被删除时会重读记录，返回已删除。
    assert await conversations._history.load(agent_id) is None
    assert await conversations._history.load(agent_id) is None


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


@pytest.mark.anyio
async def test_migrate_existing_agent_history_and_keep_entry_ids(
    tmp_path, store_factory, create_travel
):
    from alembic import command
    from alembic.config import Config
    from pg_database import ALEMBIC_INI
    from pydantic import TypeAdapter
    from pydantic_ai.messages import ModelMessage

    store = await store_factory(tmp_path / "migrated-history.db")
    travel = await create_travel(store)
    agent_id = (await store.conversations.load_agent(travel.id)).conversation_id
    map_id = (
        await store.conversations.load_or_create_agent(travel.id, "map")
    ).conversation_id
    records = TypeAdapter(ConversationRecord)
    messages = TypeAdapter(ModelMessage)

    def migrate(connection, direction, target):
        getattr(command, direction)(
            Config(ALEMBIC_INI, attributes={"connection": connection}), target
        )

    async with store.engine.begin() as connection:
        await connection.run_sync(migrate, "downgrade", "0004")
        await connection.execute(
            text("""
                INSERT INTO conversation_entries (id, parent_id, message_data, conversation_id)
                VALUES (:id, :parent, CAST(:message AS jsonb), :travel)
            """),
            [
                {
                    "id": entry_id,
                    "parent": parent,
                    "message": messages.dump_json(message(content)).decode(),
                    "travel": travel.id,
                }
                for entry_id, parent, content in (
                    ("root", None, "杭州"),
                    ("head", "root", "现用方案"),
                    ("branch", "root", "原备选方案"),
                    ("map-head", None, "高德结果"),
                )
            ],
        )
        for record in (
            ConversationRecord(
                conversation_id=agent_id,
                head_id="head",
                branches=["branch"],
                scope=travel.id,
                revision="old-revision",
            ),
            ConversationRecord(
                conversation_id=map_id, head_id="map-head", scope=travel.id
            ),
            ConversationRecord(
                conversation_id="legacy-fork",
                head_id="branch",
                forked_from=agent_id,
                forked_at="branch",
                scope=travel.id,
            ),
        ):
            await connection.execute(
                text("""
                    INSERT INTO agent_conversations (id, conversation_id, scope, revision, record_data, updated_at)
                    VALUES (:id, :travel, :travel, :revision, CAST(:record AS jsonb), :updated_at)
                    ON CONFLICT (id) DO UPDATE SET revision = excluded.revision, record_data = excluded.record_data
                """),
                {
                    "id": record.conversation_id,
                    "travel": travel.id,
                    "revision": record.revision,
                    "record": records.dump_json(record).decode(),
                    "updated_at": record.updated_at,
                },
            )
        await connection.run_sync(migrate, "upgrade", "head")

    history = await store.conversations.load_agent(travel.id)
    assert history.revision == "old-revision"
    assert history.messages == [message("杭州"), message("现用方案")]
    assert (await store.conversations.load_agent(travel.id, "map")).messages == [
        message("高德结果")
    ]
    assert (await store.conversations._history.read_record(agent_id)).branches == [
        "branch"
    ]
    assert [
        entry.id
        for entry in await store.conversations._history.load_entries("legacy-fork")
    ] == ["root", "branch"]
    history.messages.append(message("继续安排"))
    await store.conversations.save_agent(travel.id, history)

    async with store.engine.begin() as connection:
        await connection.run_sync(migrate, "downgrade", "0004")
        await connection.run_sync(migrate, "upgrade", "head")

    assert (
        await store.conversations.load_agent(travel.id)
    ).messages == history.messages
    await store.delete_conversation(travel.id)
    assert await store.conversations._history.list_conversations(scope=travel.id) == []
    async with AsyncSession(store.engine) as session:
        assert (
            await session.scalar(
                text("SELECT count(*) FROM agent_history_conv_entries")
            )
            == 0
        )
        assert (
            await session.scalar(
                text("SELECT count(*) FROM agent_history_conv_messages")
            )
            == 0
        )
