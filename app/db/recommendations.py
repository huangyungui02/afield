"""Persist displayed cards, track adopted items, and summarize changes."""

from collections import defaultdict
from typing import Literal, cast

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.flyai import display_price
from app.db.tables import FlyaiResult, Recommendation, RecommendationItem
from app.models.hotels import HotelCard, HotelItem
from app.models.products import ProductCard
from app.models.recommendations import (
    AdoptionState,
    Card,
    Cart,
    CartGroup,
    Kind,
    ProductCartGroup,
)
from app.models.transport import FlightCard, TrainCard

CARD_TYPES: dict[Kind, type[Card]] = {
    "train": TrainCard,
    "flight": FlightCard,
    "hotel": HotelCard,
    "product": ProductCard,
}


class SelectionConflict(Exception):
    """Raised when selecting another item in a single-select group before cancelling."""


def recommendation_card[T: Card](
    card_type: type[T],
    context: dict,
    rows: list[FlyaiResult],
    reasons: list[str | None] | None = None,
) -> T:
    items = []
    for index, row in enumerate(rows):
        extra = row.raw_data
        if card_type is ProductCard:
            product = row.raw_data.get("info", row.raw_data)
            extra = {
                "title": product.get("title") or product.get("name"),
                "image_url": product.get("picUrl") or product.get("mainPic"),
            }
        item = {
            **extra,
            "item_id": row.id,
            "price": display_price(row),
            "purchase_url": row.purchase_url,
        }
        if reasons is not None:
            item["reason"] = reasons[index]
        items.append(item)
    return card_type.model_validate({**context, "recommendations": items})


def _describe_item(
    recommendation: Recommendation, item: RecommendationItem, result: FlyaiResult
) -> str:
    kind = cast(Kind, recommendation.kind)
    card = recommendation_card(
        CARD_TYPES[kind],
        recommendation.context,
        [result],
        [item.reason] if kind == "hotel" else None,
    )
    price = display_price(result)
    price_part = f"，{price}" if price else ""
    if isinstance(card, (TrainCard, FlightCard)):
        entry = card.recommendations[0]
        mode = "火车" if kind == "train" else "航班"
        numbers = "、".join(
            segment.number for journey in entry.journeys for segment in journey.segments
        )
        first = entry.journeys[0].segments[0]
        last = entry.journeys[-1].segments[-1]
        dep_clock = first.departure_at.replace(" ", "T").split("T")[-1][:5]
        arr_clock = last.arrival_at.replace(" ", "T").split("T")[-1][:5]
        return (
            f"{mode} {card.departure_date} {card.departure_city}→{card.arrival_city} "
            f"{numbers}（{first.departure_station} {dep_clock} - "
            f"{last.arrival_station} {arr_clock}{price_part}）"
        )
    if isinstance(card, HotelCard):
        entry = card.recommendations[0]
        return (
            f"住宿 {card.destination}（{card.check_in} 入住 / {card.check_out} 退房）"
            f"{entry.name}{price_part}"
        )
    raise ValueError(f"Unsupported selectable recommendation kind: {kind}")


class RecommendationStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def save(
        self, conversation_id: str, tool_call_id: str, kind: Kind, card: Card
    ) -> None:
        async with AsyncSession(self.engine) as session, session.begin():
            result = await session.scalar(
                insert(Recommendation)
                .values(
                    conversation_id=conversation_id,
                    tool_call_id=tool_call_id,
                    kind=kind,
                    context=card.model_dump(mode="json", exclude={"recommendations"}),
                )
                .on_conflict_do_nothing(
                    index_elements=["conversation_id", "tool_call_id"]
                )
                .returning(Recommendation.tool_call_id)
            )
            if result is not None:
                session.add_all(
                    RecommendationItem(
                        conversation_id=conversation_id,
                        tool_call_id=tool_call_id,
                        kind=kind,
                        result_id=item.item_id,
                        position=position,
                        reason=item.reason if isinstance(item, HotelItem) else None,
                    )
                    for position, item in enumerate(card.recommendations)
                )

    async def adopted(self, conversation_id: str) -> dict[str, list[str]]:
        grouped: dict[str, list[str]] = defaultdict(list)
        async with AsyncSession(self.engine) as session:
            rows = await session.execute(
                select(
                    RecommendationItem.tool_call_id,
                    RecommendationItem.result_id,
                )
                .where(
                    RecommendationItem.conversation_id == conversation_id,
                    RecommendationItem.kind != "product",
                    RecommendationItem.adopted.is_(True),
                )
                .order_by(RecommendationItem.tool_call_id, RecommendationItem.position)
            )
            for tool_call_id, result_id in rows:
                grouped[tool_call_id].append(result_id)
        return dict(grouped)

    async def cart(self, conversation_id: str) -> Cart:
        grouped = defaultdict(list)
        async with AsyncSession(self.engine) as session:
            rows = await session.execute(
                select(Recommendation, RecommendationItem, FlyaiResult)
                .join_from(Recommendation, RecommendationItem)
                .join_from(
                    RecommendationItem,
                    FlyaiResult,
                    and_(
                        FlyaiResult.conversation_id
                        == RecommendationItem.conversation_id,
                        FlyaiResult.id == RecommendationItem.result_id,
                    ),
                )
                .where(Recommendation.conversation_id == conversation_id)
                .order_by(
                    Recommendation.created_at.desc(),
                    Recommendation.tool_call_id,
                    RecommendationItem.position,
                )
            )
            for recommendation, item, result in rows:
                grouped[recommendation].append((item, result))

        transport = []
        lodging = []
        other = []
        for recommendation, entries in grouped.items():
            kind = cast(Kind, recommendation.kind)
            card = recommendation_card(
                CARD_TYPES[kind],
                recommendation.context,
                [result for _, result in entries],
                [item.reason for item, _ in entries] if kind == "hotel" else None,
            )
            if isinstance(card, ProductCard):
                other.append(
                    ProductCartGroup(
                        tool_call_id=recommendation.tool_call_id,
                        kind="product",
                        card=card,
                    )
                )
                continue
            group = CartGroup(
                tool_call_id=recommendation.tool_call_id,
                kind=cast(Literal["train", "flight", "hotel"], kind),
                card=card,
                adopted_item_ids=[
                    item.result_id for item, _ in entries if item.adopted
                ],
            )
            if isinstance(card, (TrainCard, FlightCard)):
                transport.append(
                    (
                        (card.departure_date, card.departure_city, card.arrival_city),
                        group,
                    )
                )
            else:
                lodging.append(
                    ((card.check_in, card.destination, card.check_out), group)
                )

        return Cart(
            transport=[
                group for _, group in sorted(transport, key=lambda entry: entry[0])
            ],
            lodging=[group for _, group in sorted(lodging, key=lambda entry: entry[0])],
            other=other,
        )

    async def adopt(
        self,
        conversation_id: str,
        tool_call_id: str,
        item_id: str,
        adopted: bool,
    ) -> AdoptionState | None:
        async with AsyncSession(self.engine) as session, session.begin():
            group = await session.get(
                Recommendation, (conversation_id, tool_call_id), with_for_update=True
            )
            if group is None or group.kind == "product":
                return None
            item = await session.get(
                RecommendationItem, (conversation_id, tool_call_id, item_id)
            )
            if item is None:
                return None

            members = (
                RecommendationItem.conversation_id == conversation_id,
                RecommendationItem.tool_call_id == tool_call_id,
            )
            if adopted:
                existing = await session.scalar(
                    select(RecommendationItem.result_id).where(
                        *members,
                        RecommendationItem.adopted.is_(True),
                        RecommendationItem.result_id != item_id,
                    )
                )
                if existing is not None:
                    raise SelectionConflict("请先取消当前已加入方案，再选择其他项")

            item.adopted = adopted
            adopted_ids = await session.scalars(
                select(RecommendationItem.result_id)
                .where(*members, RecommendationItem.adopted.is_(True))
                .order_by(RecommendationItem.position)
            )
            return AdoptionState(adopted_item_ids=list(adopted_ids))

    async def consume_changes(self, conversation_id: str) -> list[str]:
        async with AsyncSession(self.engine) as session, session.begin():
            rows = await session.execute(
                select(Recommendation, RecommendationItem, FlyaiResult)
                .join_from(Recommendation, RecommendationItem)
                .join_from(
                    RecommendationItem,
                    FlyaiResult,
                    and_(
                        FlyaiResult.conversation_id
                        == RecommendationItem.conversation_id,
                        FlyaiResult.id == RecommendationItem.result_id,
                    ),
                )
                .where(
                    RecommendationItem.conversation_id == conversation_id,
                    RecommendationItem.kind != "product",
                    RecommendationItem.adopted != RecommendationItem.synced_adopted,
                )
                .order_by(
                    Recommendation.created_at,
                    Recommendation.tool_call_id,
                    RecommendationItem.position,
                )
                .with_for_update(of=RecommendationItem)
            )
            changes: list[str] = []
            for recommendation, item, result in rows:
                summary = _describe_item(recommendation, item, result)
                prefix = "加入行程" if item.adopted else "取消加入行程"
                changes.append(f"- {prefix}：{summary}")
                item.synced_adopted = item.adopted
            return changes

    async def selections(self, conversation_id: str) -> list[dict[str, str]]:
        async with AsyncSession(self.engine) as session:
            rows = await session.execute(
                select(Recommendation, RecommendationItem, FlyaiResult)
                .join_from(Recommendation, RecommendationItem)
                .join_from(
                    RecommendationItem,
                    FlyaiResult,
                    and_(
                        FlyaiResult.conversation_id
                        == RecommendationItem.conversation_id,
                        FlyaiResult.id == RecommendationItem.result_id,
                    ),
                )
                .where(
                    RecommendationItem.conversation_id == conversation_id,
                    RecommendationItem.kind != "product",
                    RecommendationItem.adopted.is_(True),
                )
                .order_by(
                    Recommendation.created_at,
                    Recommendation.tool_call_id,
                    RecommendationItem.position,
                )
            )
            return [
                {
                    "kind": recommendation.kind,
                    "summary": _describe_item(recommendation, item, result),
                }
                for recommendation, item, result in rows
            ]
