from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from pg_database import ALEMBIC_INI
from sqlalchemy import create_engine, inspect, make_url, select, text

from app.db.tables import (
    Conversation,
    FlyaiResult,
    Recommendation,
    RecommendationItem,
    User,
)
from app.settings import DatabaseSettings


def test_adopt_existing_business_schema():
    url = make_url(DatabaseSettings().database_url.get_secret_value())
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    try:
        with engine.begin() as connection:
            config = Config(ALEMBIC_INI, attributes={"connection": connection})
            command.check(config)
            command.downgrade(config, "0001")
            connection.execute(text("DROP TABLE alembic_version"))

            now = datetime.now(UTC)
            connection.execute(
                User.__table__.insert().values(
                    id="existing-user",
                    username="existing",
                    password_hash="test-hash",
                    invite_code="existing-invite",
                    created_at=now,
                )
            )
            connection.execute(
                Conversation.__table__.insert().values(
                    id="existing-trip",
                    user_id="existing-user",
                    title="旧旅行",
                    updated_at=now,
                )
            )
            connection.execute(text("CREATE SCHEMA dbos"))
            connection.execute(
                text("CREATE TABLE dbos.example (id integer PRIMARY KEY)")
            )
            connection.execute(text("INSERT INTO dbos.example VALUES (1)"))

            command.stamp(config, "0001")
            command.upgrade(config, "head")
            command.check(config)

            assert connection.scalar(select(Conversation.title)) == "旧旅行"
            assert connection.scalar(select(User.username)) == "existing"
            assert connection.scalar(text("SELECT id FROM dbos.example")) == 1
    finally:
        engine.dispose()


def test_flyai_results_migration_only_changes_schema():
    url = make_url(DatabaseSettings().database_url.get_secret_value())
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    old_tables = {"pois", "hotels", "transports", "products"}
    try:
        with engine.begin() as connection:
            config = Config(ALEMBIC_INI, attributes={"connection": connection})
            command.downgrade(config, "0002")
            connection.execute(
                text("""
                    INSERT INTO pois (conversation_id, id, raw_data, fetched_at)
                    VALUES ('trip', '123', '{"id": "123"}', now())
                """)
            )

            command.upgrade(config, "0003")
            assert old_tables.isdisjoint(inspect(connection).get_table_names())
            assert connection.scalars(select(FlyaiResult.id)).all() == []

            connection.execute(
                FlyaiResult.__table__.insert().values(
                    conversation_id="trip",
                    id="call_abc:1",
                    type="poi",
                    raw_data={"id": "456"},
                    fetched_at=datetime.now(UTC),
                )
            )
            command.downgrade(config, "0002")
            tables = inspect(connection).get_table_names()
            assert old_tables.issubset(tables)
            assert "flyai_results" not in tables
            assert connection.execute(text("SELECT id FROM pois")).all() == []
    finally:
        engine.dispose()


def test_recommendations_migration_starts_empty_with_existing_results():
    url = make_url(DatabaseSettings().database_url.get_secret_value())
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    try:
        with engine.begin() as connection:
            config = Config(ALEMBIC_INI, attributes={"connection": connection})
            command.downgrade(config, "0006")
            connection.execute(
                text("""
                INSERT INTO users (id, username, password_hash, invite_code, is_active, created_at)
                VALUES ('user', 'traveler', 'hash', 'invite', true, now());
                INSERT INTO conversations (id, user_id, title, outcome, updated_at)
                VALUES ('trip', 'user', '旧旅行', 'completed', now());
                INSERT INTO flyai_results (conversation_id, id, type, raw_data, fetched_at)
                VALUES ('trip', 'search:1', 'other', '{"name": "门票"}', now());
            """)
            )
            command.upgrade(config, "head")
            command.check(config)
            assert connection.scalar(select(Conversation.title)) == "旧旅行"
            assert connection.scalar(select(FlyaiResult.raw_data)) == {"name": "门票"}
            assert connection.scalars(select(Recommendation)).all() == []
            assert connection.scalars(select(RecommendationItem)).all() == []
    finally:
        engine.dispose()


def test_conversation_cascade_migration_preserves_owned_rows():
    url = make_url(DatabaseSettings().database_url.get_secret_value())
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    try:
        with engine.begin() as connection:
            config = Config(ALEMBIC_INI, attributes={"connection": connection})
            command.downgrade(config, "0003")
            connection.execute(
                text("""
                INSERT INTO users
                    (id, username, password_hash, invite_code, is_active, created_at)
                VALUES ('user', 'traveler', 'hash', 'invite', true, now())
            """)
            )
            connection.execute(
                text("""
                INSERT INTO conversations (id, user_id, title, outcome, updated_at)
                VALUES ('trip', 'user', '行程', 'completed', now()),
                       ('other', 'user', '另一个行程', 'completed', now())
            """)
            )
            connection.execute(
                text("""
                INSERT INTO agent_conversations
                    (id, conversation_id, revision, updated_at, record_data)
                VALUES ('agent', 'trip', 'r1', now(),
                        '{"head_id": "head", "branches": ["branch"]}'),
                       ('fork', 'trip', 'r2', now(),
                        '{"head_id": "fork-head", "forked_at": "root"}'),
                       ('other-agent', 'other', 'r3', now(), '{"head_id": "other-entry"}')
            """)
            )
            connection.execute(
                text("""
                INSERT INTO conversation_entries (id, parent_id, message_data)
                VALUES ('root', NULL, '{}'), ('head', 'root', '{}'),
                       ('branch', 'root', '{}'), ('fork-head', 'root', '{}'),
                       ('other-entry', NULL, '{}'), ('orphan', NULL, '{}')
            """)
            )
            connection.execute(
                text("""
                INSERT INTO itineraries (conversation_id, date, data)
                VALUES ('trip', '2026-12-01', '{}'), ('other', '2026-12-01', '{}'),
                       ('missing', '2026-12-01', '{}')
            """)
            )
            connection.execute(
                text("""
                INSERT INTO flyai_results (conversation_id, id, type, raw_data, fetched_at)
                VALUES ('trip', 'result', 'poi', '{}', now()),
                       ('other', 'result', 'poi', '{}', now()),
                       ('missing', 'result', 'poi', '{}', now())
            """)
            )

            command.upgrade(config, "0004")
            assert set(
                connection.execute(
                    text("""
                SELECT id, conversation_id FROM conversation_entries
            """)
                )
            ) == {
                ("root", "trip"),
                ("head", "trip"),
                ("branch", "trip"),
                ("fork-head", "trip"),
                ("other-entry", "other"),
            }
            for table in ("itineraries", "flyai_results"):
                assert set(
                    connection.scalars(text(f"SELECT conversation_id FROM {table}"))
                ) == {"trip", "other"}

            connection.execute(text("DELETE FROM conversations WHERE id = 'trip'"))
            for table in (
                "agent_conversations",
                "conversation_entries",
                "itineraries",
                "flyai_results",
            ):
                assert connection.scalars(
                    text(f"SELECT conversation_id FROM {table}")
                ).all() == ["other"]
            assert connection.scalar(select(User.id)) == "user"
    finally:
        engine.dispose()
