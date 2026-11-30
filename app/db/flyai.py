"""按会话保存和读取飞猪查询候选。"""

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import FlyaiResult

FlyaiType = Literal["poi", "train", "flight", "hotel", "other"]

_CNY_PRICE = re.compile(r"[¥￥]?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*起?")


def _price_amount(price: str | float | None) -> Decimal | None:
    if price is not None and (match := _CNY_PRICE.fullmatch(str(price).strip())):
        amount = Decimal(match[1].replace(",", ""))
        if amount < 10**10 and amount == amount.quantize(Decimal("0.01")):
            return amount
    return None


def _offer(kind: str, item: dict) -> tuple[str | float | None, str | None]:
    match kind:
        case "train":
            price = item.get("price")
            if price in (None, ""):
                price = item.get("adultPrice")
            return price, item.get("jumpUrl")
        case "flight":
            price = item.get("ticketPrice")
            if price is None:
                price = item.get("adultPrice")
            return price, item.get("jumpUrl")
        case "hotel":
            return item.get("price"), item.get("detailUrl")
        case "other":
            if "info" in item:
                info = item["info"]
                return info.get("price"), info.get("jumpUrl")
            # 万豪套餐使用平铺字段。
            return item.get("price"), item.get("detailUrl")
        case _:
            return None, None


def display_price(result: FlyaiResult) -> str | None:
    raw_price, _ = _offer(result.type, result.raw_data)
    price = result.price if result.price is not None else _price_amount(raw_price)
    if price is None:
        return str(raw_price) if raw_price not in (None, "") else None
    amount = format(price, ".2f").rstrip("0").rstrip(".")
    suffix = (
        " 起"
        if isinstance(raw_price, str) and raw_price.rstrip().endswith("起")
        else ""
    )
    return f"¥{amount}{suffix}"


class FlyaiStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self,
        conversation_id: str,
        call_id: str,
        kind: FlyaiType,
        items: list[dict],
    ) -> list[dict]:
        fetched_at = datetime.now(UTC)
        rows = []
        for index, item in enumerate(items, start=1):
            price, purchase_url = _offer(kind, item)
            rows.append(
                {
                    "conversation_id": conversation_id,
                    "id": f"{call_id}:{index}",
                    "type": kind,
                    "raw_data": item,
                    "fetched_at": fetched_at,
                    "price": _price_amount(price),
                    "purchase_url": purchase_url or None,
                }
            )
        async with AsyncSession(self.engine) as session, session.begin():
            if rows:
                # 第一行占用这次调用的编号，其他行与它在同一事务提交。
                first = (
                    insert(FlyaiResult)
                    .values(rows[0])
                    .on_conflict_do_nothing()
                    .returning(FlyaiResult.id)
                )
                if await session.scalar(first) is not None:
                    if len(rows) > 1:
                        await session.execute(insert(FlyaiResult).values(rows[1:]))
                    return [{**row["raw_data"], "item_id": row["id"]} for row in rows]

        return await self.get_batch(conversation_id, call_id, kind)

    async def get_batch(
        self, conversation_id: str, call_id: str, kind: FlyaiType
    ) -> list[dict]:
        async with AsyncSession(self.engine) as session:
            saved = await session.scalars(
                select(FlyaiResult).where(
                    FlyaiResult.conversation_id == conversation_id,
                    FlyaiResult.type == kind,
                    FlyaiResult.id.startswith(f"{call_id}:", autoescape=True),
                )
            )
            indexed = []
            for row in saved:
                prefix, _, suffix = row.id.rpartition(":")
                if prefix == call_id and suffix.isdecimal():
                    indexed.append((int(suffix), row))
            indexed.sort(key=lambda entry: entry[0])
            return [{**row.raw_data, "item_id": row.id} for _, row in indexed]

    async def get_items(
        self, conversation_id: str, kind: FlyaiType, item_ids: list[str]
    ) -> dict[str, FlyaiResult]:
        async with AsyncSession(self.engine) as session:
            rows = await session.scalars(
                select(FlyaiResult).where(
                    FlyaiResult.conversation_id == conversation_id,
                    FlyaiResult.type == kind,
                    FlyaiResult.id.in_(item_ids),
                )
            )
            return {row.id: row for row in rows}
