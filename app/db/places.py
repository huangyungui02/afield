"""高德地点详情快照，按 POI ID 更新。"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Place


class PlaceStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(self, fields: dict[str, Any], raw_data: dict[str, Any]) -> None:
        statement = insert(Place).values(
            **fields, raw_data=raw_data, fetched_at=datetime.now(UTC)
        )
        async with AsyncSession(self.engine) as session, session.begin():
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[Place.id],
                    set_={
                        column.name: getattr(statement.excluded, column.name)
                        for column in Place.__table__.columns
                        if column.name != "id"
                    },
                )
            )
