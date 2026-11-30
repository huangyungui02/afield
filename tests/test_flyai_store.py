import asyncio

import pytest

from app.db.flyai import FlyaiStore


@pytest.mark.anyio
async def test_concurrent_flyai_retries_keep_one_ordered_batch(
    store_factory, tmp_path, create_travel
):
    store = await store_factory(tmp_path / "flyai.db")
    trip = await create_travel(store)
    batches = [
        [
            {
                "id": str(index),
                "name": f"place-{attempt}-{index}",
                "ticketInfo": {"price": "¥60"},
                "jumpUrl": "https://example.com/booking",
            }
            for index in range(1, 13)
        ]
        for attempt in range(4)
    ]
    results = await asyncio.gather(
        *(store.flyai.save(trip.id, "call_%", "poi", items) for items in batches)
    )

    assert all(result == results[0] for result in results)
    assert [item["item_id"] for item in results[0]] == [
        f"call_%:{index}" for index in range(1, 13)
    ]
    assert await store.flyai.save(trip.id, "call_X", "poi", [{"id": "nearby"}])
    assert await store.flyai.save(trip.id, "call_%", "poi", []) == results[0]
    assert await store.flyai.save(trip.id, "empty", "poi", []) == []

    reopened = FlyaiStore(store.engine)
    rows = await reopened.get_items(trip.id, "poi", ["call_%:12"])
    row = rows["call_%:12"]
    assert row.raw_data == {
        key: value for key, value in results[0][-1].items() if key != "item_id"
    }
    assert row.price is None
    assert row.purchase_url is None
    assert await reopened.get_items("other", "poi", ["call_%:12"]) == {}
    assert await reopened.get_items(trip.id, "hotel", ["call_%:12"]) == {}
    await store.delete_conversation(trip.id)
    assert await reopened.get_items(trip.id, "poi", ["call_%:12"]) == {}
