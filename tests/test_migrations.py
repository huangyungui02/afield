from alembic import command
from alembic.config import Config
from pg_database import ALEMBIC_INI
from sqlalchemy import create_engine, make_url

from app.settings import DatabaseSettings


def test_migrations_match_models():
    url = make_url(DatabaseSettings().database_url.get_secret_value())
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    try:
        with engine.begin() as connection:
            config = Config(ALEMBIC_INI, attributes={"connection": connection})
            command.check(config)
    finally:
        engine.dispose()
