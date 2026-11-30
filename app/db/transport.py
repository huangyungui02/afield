"""会话内飞猪交通查询的快照。"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import Transport
from app.models.transport import TransportKind


class TransportStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self,
        conversation_id: str,
        search_id: str,
        kind: TransportKind,
        items: list[dict],
    ) -> list[dict]:
        fetched_at = datetime.now(UTC)
        rows = [
            {
                "conversation_id": conversation_id,
                "id": f"{search_id}:{index}",
                "search_id": search_id,
                "type": kind,
                "raw_data": item,
                "fetched_at": fetched_at,
            }
            for index, item in enumerate(items, start=1)
        ]
        async with AsyncSession(self.engine) as session, session.begin():
            if rows:
                # 通过第一条方案的主键保证整批结果只提交一次。
                first = (
                    insert(Transport)
                    .values(rows[0])
                    .on_conflict_do_nothing()
                    .returning(Transport.id)
                )
                if await session.scalar(first) is not None:
                    if rows[1:]:
                        await session.execute(insert(Transport).values(rows[1:]))
                    return [{**row["raw_data"], "option_id": row["id"]} for row in rows]

            # 工作流重试时读取已提交的方案，保持候选 ID 的含义和排序。
            existing = await session.scalars(
                select(Transport).where(
                    Transport.conversation_id == conversation_id,
                    Transport.type == kind,
                    Transport.search_id == search_id,
                )
            )
            ordered = sorted(existing, key=lambda row: int(row.id.rsplit(":", 1)[1]))
            return [{**row.raw_data, "option_id": row.id} for row in ordered]

    async def get_options(
        self, conversation_id: str, kind: TransportKind, option_ids: list[str]
    ) -> dict[str, dict]:
        async with AsyncSession(self.engine) as session:
            rows = await session.scalars(
                select(Transport).where(
                    Transport.conversation_id == conversation_id,
                    Transport.type == kind,
                    Transport.id.in_(option_ids),
                )
            )
            return {row.id: {**row.raw_data, "option_id": row.id} for row in rows}
