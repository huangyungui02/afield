import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import make_url
from sqlalchemy.engine import URL, Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.db.tables import Base
from app.settings import DatabaseSettings

config = context.config


def database_url() -> URL:
    url = make_url(DatabaseSettings().database_url.get_secret_value())
    if url.get_backend_name() != "postgresql":
        raise ValueError("DATABASE_URL 必须使用 PostgreSQL")
    return url.set(drivername="postgresql+asyncpg")


def include_name(name, type_, parent_names):
    # Harness owns the message tables independently of the business ORM mappings.
    return type_ != "table" or not name.startswith("agent_history_conv_")


def run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


if config.config_file_name and "connection" not in config.attributes:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    context.configure(
        dialect_name="postgresql",
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
elif (connection := config.attributes.get("connection")) is not None:
    run_migrations(connection)
else:

    async def migrate() -> None:
        engine = create_async_engine(
            database_url(), poolclass=NullPool, hide_parameters=True
        )
        try:
            async with engine.connect() as connection:
                await connection.run_sync(run_migrations)
        finally:
            await engine.dispose()

    asyncio.run(migrate())
