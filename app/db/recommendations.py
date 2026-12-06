"""Persist displayed cards and rebuild them from their original query results."""

from collections import defaultdict
from typing import cast

from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.flyai import display_price
from app.db.tables import FlyaiResult, Recommendation, RecommendationItem
from app.models.hotels import HotelCard, HotelItem
from app.models.products import ProductCard
from app.models.recommendations import AdoptionState, Card, Cart, CartGroup, Kind
from app.models.transport import FlightCard, TrainCard

CARD_TYPES: dict[Kind, type[Card]] = {
    "train": TrainCard,
    "flight": FlightCard,
    "hotel": HotelCard,
    "product": ProductCard,
}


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
            group = CartGroup(
                tool_call_id=recommendation.tool_call_id,
                kind=kind,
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
            elif isinstance(card, HotelCard):
                lodging.append(
                    ((card.check_in, card.destination, card.check_out), group)
                )
            else:
                other.append(group)

        return Cart(
            transport=[
                group for _, group in sorted(transport, key=lambda entry: entry[0])
            ],
            lodging=[group for _, group in sorted(lodging, key=lambda entry: entry[0])],
            other=other,
        )

    async def adopt(
        self, conversation_id: str, tool_call_id: str, item_id: str, adopted: bool
    ) -> AdoptionState | None:
        async with AsyncSession(self.engine) as session, session.begin():
            group = await session.get(
                Recommendation, (conversation_id, tool_call_id), with_for_update=True
            )
            if group is None:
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
            if adopted and group.kind != "product":
                await session.execute(
                    update(RecommendationItem)
                    .where(
                        *members,
                        RecommendationItem.adopted,
                        RecommendationItem.result_id != item_id,
                    )
                    .values(adopted=False)
                )
            item.adopted = adopted
            ids = await session.scalars(
                select(RecommendationItem.result_id)
                .where(*members, RecommendationItem.adopted)
                .order_by(RecommendationItem.position)
            )
            return AdoptionState(adopted_item_ids=list(ids))
