from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from pg_database import ALEMBIC_INI
from sqlalchemy import create_engine, make_url, select, text

from app.db.tables import Conversation, User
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
