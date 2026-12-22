from asyncio import gather

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.recommendations import SelectionConflict, recommendation_card
from app.db.tables import FlyaiResult
from app.models.hotels import HotelCard
from app.models.products import ProductCard


@pytest.mark.anyio
async def test_recommendation_groups_and_adoption(
    store_factory, create_travel, tmp_path
):
    store = await store_factory(tmp_path / "recommendations")
    trip = await create_travel(store)
    another = await create_travel(store)
    await store.flyai.save(trip.id, "hotels", "hotel", [{"name": "甲"}, {"name": "乙"}])
    await store.flyai.save(
        trip.id,
        "tickets",
        "other",
        [{"name": "成人票"}, {"name": "早场票"}, {"name": "未展示"}],
    )
    hotels = await store.flyai.get_items(trip.id, "hotel", ["hotels:1", "hotels:2"])
    products = await store.flyai.get_items(trip.id, "other", ["tickets:1", "tickets:2"])
    hotel_card = recommendation_card(
        HotelCard,
        {"destination": "杭州", "check_in": "2026-12-10", "check_out": "2026-12-12"},
        [hotels["hotels:2"], hotels["hotels:1"]],
        ["邻近车站", "方便散步"],
    )
    product_card = recommendation_card(
        ProductCard, {"category": "门票"}, list(products.values())
    )
    recommendations = store.recommendations
    assert (await recommendations.cart(trip.id)).model_dump() == {
        "transport": [],
        "lodging": [],
        "other": [],
    }
    await gather(
        *(recommendations.save(trip.id, "first", "hotel", hotel_card) for _ in range(2))
    )
    await recommendations.save(trip.id, "second", "hotel", hotel_card)
    await recommendations.save(trip.id, "products", "product", product_card)

    # Selecting one hotel locks out other hotels in the same group until cancelled.
    assert (
        await recommendations.adopt(trip.id, "first", "hotels:1", True)
    ).adopted_item_ids == ["hotels:1"]
    with pytest.raises(SelectionConflict):
        await recommendations.adopt(trip.id, "first", "hotels:2", True)
    # Cancelling unlocks the group.
    assert (
        await recommendations.adopt(trip.id, "first", "hotels:1", False)
    ).adopted_item_ids == []
    assert (
        await recommendations.adopt(trip.id, "first", "hotels:2", True)
    ).adopted_item_ids == ["hotels:2"]

    # Net change tracking only emits effective changes since last sync.
    assert (
        await recommendations.adopt(trip.id, "second", "hotels:1", True)
    ).adopted_item_ids == ["hotels:1"]
    assert (
        await recommendations.adopt(trip.id, "second", "hotels:1", False)
    ).adopted_item_ids == []
    changes = await recommendations.consume_changes(trip.id)
    assert len(changes) == 1
    assert "加入行程" in changes[0] and "乙" in changes[0]
    assert await recommendations.consume_changes(trip.id) == []

    # Selections summary reflects current active items.
    selections = await recommendations.selections(trip.id)
    assert len(selections) == 1
    assert selections[0]["kind"] == "hotel"
    assert "乙" in selections[0]["summary"]

    # Cancelling a previously synced item emits a cancellation change.
    await recommendations.adopt(trip.id, "first", "hotels:2", False)
    changes = await recommendations.consume_changes(trip.id)
    assert len(changes) == 1
    assert "取消加入行程" in changes[0] and "乙" in changes[0]
    await recommendations.adopt(trip.id, "first", "hotels:2", True)

    await recommendations.save(trip.id, "first", "hotel", hotel_card)
    assert await recommendations.adopt(trip.id, "first", "tickets:1", True) is None
    assert await recommendations.adopt(another.id, "first", "hotels:1", True) is None

    # Products do not support adoption.
    assert await recommendations.adopt(trip.id, "products", "tickets:1", True) is None

    cart = await recommendations.cart(trip.id)
    lodging = {group.tool_call_id: group for group in cart.lodging}
    assert lodging["first"].card == hotel_card
    assert lodging["first"].adopted_item_ids == ["hotels:2"]
    assert lodging["second"].adopted_item_ids == []
    assert cart.other[0].card == product_card
    assert not hasattr(cart.other[0], "adopted_item_ids")
    assert await recommendations.adopted(trip.id) == {
        "first": ["hotels:2"],
    }

    with pytest.raises(IntegrityError):
        await recommendations.save(another.id, "bad-reference", "hotel", hotel_card)
    assert (await recommendations.cart(another.id)).lodging == []
    with pytest.raises(IntegrityError):
        async with AsyncSession(store.engine) as session, session.begin():
            await session.execute(
                delete(FlyaiResult).where(FlyaiResult.conversation_id == trip.id)
            )
    await store.delete_conversation(trip.id)
    assert (await recommendations.cart(trip.id)).lodging == []
    assert (await recommendations.cart(trip.id)).other == []
