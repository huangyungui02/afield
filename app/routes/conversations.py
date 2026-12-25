"""会话、景点与住宿详情接口。"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response

from app.chat.workflows import Replies
from app.db.conversations import ConversationStore
from app.db.flyai import display_price
from app.db.recommendations import SelectionConflict
from app.db.tables import Conversation, User
from app.db.travel import TravelStore
from app.dependencies import (
    get_conversations,
    get_current_user,
    get_replies,
    get_store,
    require_conversation,
)
from app.models.conversations import ConversationSummary, ConversationTitle
from app.models.hotels import HotelDetail
from app.models.itineraries import ItineraryMap, ItineraryMapStop
from app.models.pois import PoiDetail
from app.models.recommendations import Adoption, AdoptionState, Cart

router = APIRouter(
    prefix="/api/conversations", dependencies=[Depends(get_current_user)]
)


@router.get("", response_model=list[ConversationSummary])
async def list_conversations(
    user: User = Depends(get_current_user),
    conversations: ConversationStore = Depends(get_conversations),
    replies: Replies = Depends(get_replies),
):
    records = await conversations.list(user_id=user.id)
    for record in records:
        record.outcome = await replies.outcome(record.id, record.outcome)
    return records


@router.post("", status_code=201, response_model=ConversationSummary)
async def new_conversation(
    user: User = Depends(get_current_user),
    conversations: ConversationStore = Depends(get_conversations),
):
    return await conversations.create(user_id=user.id)


@router.patch(
    "/{conversation_id}", status_code=204, dependencies=[Depends(require_conversation)]
)
async def rename_conversation(
    conversation_id: str,
    body: ConversationTitle,
    conversations: ConversationStore = Depends(get_conversations),
):
    await conversations.rename(conversation_id, body.title)


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    record: Conversation = Depends(require_conversation),
    replies: Replies = Depends(get_replies),
    conversations: ConversationStore = Depends(get_conversations),
    store: TravelStore = Depends(get_store),
):
    conversation = await conversations.load_agent(conversation_id)
    if conversation is None:
        raise HTTPException(404, "会话不存在")
    checkpoint = await replies.recovery(conversation_id)
    record.outcome = await replies.outcome(conversation_id, record.outcome)
    return {
        "itineraries": await store.itineraries.list(conversation_id),
        "recommendations": await store.recommendations.adopted(conversation_id),
        "recovery": checkpoint,
        "summary": ConversationSummary.model_validate(record),
        "messages": replies.ui_messages(conversation.messages),
    }


@router.get("/{conversation_id}/cart", dependencies=[Depends(require_conversation)])
async def get_cart(
    conversation_id: str,
    response: Response,
    store: TravelStore = Depends(get_store),
) -> Cart:
    response.headers["Cache-Control"] = "no-store"
    return await store.recommendations.cart(conversation_id)


@router.put(
    "/{conversation_id}/recommendations/{tool_call_id}/items/{item_id}/adoption",
    dependencies=[Depends(require_conversation)],
)
async def adopt_recommendation(
    conversation_id: str,
    tool_call_id: str,
    item_id: str,
    body: Adoption,
    store: TravelStore = Depends(get_store),
) -> AdoptionState:
    try:
        state = await store.recommendations.adopt(
            conversation_id, tool_call_id, item_id, body.adopted
        )
    except SelectionConflict as exc:
        raise HTTPException(409, str(exc)) from None
    if state is None:
        raise HTTPException(404, "未找到此推荐候选")
    return state


@router.get(
    "/{conversation_id}/itineraries/{day}/map",
    dependencies=[Depends(require_conversation)],
)
async def get_itinerary_map(
    conversation_id: str,
    day: date,
    itinerary_id: str,
    response: Response,
    store: TravelStore = Depends(get_store),
) -> ItineraryMap:
    itinerary = await store.itineraries.get(conversation_id, day)
    if itinerary is None:
        raise HTTPException(404, "未找到当天行程")
    if itinerary.id != itinerary_id:
        raise HTTPException(409, "已有新版行程，请从新版卡片查看地图。")

    places = await store.amap_pois.map_stops(conversation_id, itinerary.amap_place_ids)
    stops = [
        ItineraryMapStop(
            item_index=index,
            title=item.title,
            start_time=item.start_time,
            place=place,
        )
        for index, item in enumerate(itinerary.items)
        if item.amap_place_id is not None
        if (place := places.get(item.amap_place_id)) is not None
    ]
    response.headers["Cache-Control"] = "no-store"
    return ItineraryMap(stops=stops)


@router.get(
    "/{conversation_id}/pois/{item_id}",
    response_model=PoiDetail,
    dependencies=[Depends(require_conversation)],
)
async def get_poi(
    conversation_id: str,
    item_id: str,
    store: TravelStore = Depends(get_store),
):
    rows = await store.flyai.get_items(conversation_id, "poi", [item_id])
    if (poi := rows.get(item_id)) is None:
        raise HTTPException(404, "未找到此景点")
    return PoiDetail.model_validate(
        {
            **poi.raw_data,
            "item_id": poi.id,
            "fetched_at": poi.fetched_at,
        }
    )


@router.get(
    "/{conversation_id}/hotels/{item_id}",
    response_model=HotelDetail,
    dependencies=[Depends(require_conversation)],
)
async def get_hotel(
    conversation_id: str,
    item_id: str,
    store: TravelStore = Depends(get_store),
):
    rows = await store.flyai.get_items(conversation_id, "hotel", [item_id])
    if (hotel := rows.get(item_id)) is None:
        raise HTTPException(404, "未找到此住宿")
    return HotelDetail.model_validate(
        {
            **hotel.raw_data,
            "item_id": hotel.id,
            "price": display_price(hotel),
            "purchase_url": hotel.purchase_url,
            "fetched_at": hotel.fetched_at,
        }
    )


@router.delete(
    "/{conversation_id}", status_code=204, dependencies=[Depends(require_conversation)]
)
async def delete_conversation(
    conversation_id: str,
    replies: Replies = Depends(get_replies),
):
    handle = await replies.submit(conversation_id, "delete", "")
    await handle.get_result()
