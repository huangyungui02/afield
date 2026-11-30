"""会话、景点与住宿详情和商品备选接口。"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response

from app.chat.workflows import Replies
from app.db.conversations import ConversationStore
from app.db.tables import Conversation, User
from app.db.travel import TravelStore
from app.dependencies import (
    get_conversations,
    get_current_user,
    get_replies,
    get_settings,
    get_store,
    require_conversation,
)
from app.models.conversations import ConversationSummary, ConversationTitle
from app.models.hotels import SavedHotel
from app.models.itineraries import ItineraryMap, ItineraryMapStop
from app.models.pois import SavedPoi
from app.settings import Settings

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
        "products": await store.products.list(conversation_id),
        "itineraries": [
            day.card() for day in await store.itineraries.list(conversation_id)
        ],
        "recovery": checkpoint,
        "summary": ConversationSummary.model_validate(record),
        "messages": replies.ui_messages(conversation.messages),
    }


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
    settings: Settings = Depends(get_settings),
) -> ItineraryMap:
    itinerary = await store.itineraries.get(conversation_id, day)
    if itinerary is None:
        raise HTTPException(404, "未找到当天行程")
    if itinerary.id != itinerary_id:
        raise HTTPException(409, "已有新版行程，请从新版卡片查看地图。")

    stops = [
        ItineraryMapStop(
            item_index=index,
            title=item.title,
            start_time=item.start_time,
            place=item.map_stop,
        )
        for index, item in enumerate(itinerary.items)
        if item.map_stop is not None
    ]
    response.headers["Cache-Control"] = "no-store"
    return ItineraryMap(
        stops=stops,
        jsapi_key=settings.amap_jsapi_key.get_secret_value(),
    )


@router.get(
    "/{conversation_id}/pois/{poi_id}",
    response_model=SavedPoi,
    dependencies=[Depends(require_conversation)],
)
async def get_poi(
    conversation_id: str,
    poi_id: str,
    store: TravelStore = Depends(get_store),
):
    poi = await store.pois.get(conversation_id, poi_id)
    if poi is None:
        raise HTTPException(404, "未找到此景点")
    return SavedPoi.model_validate({**poi.raw_data, "fetched_at": poi.fetched_at})


@router.get(
    "/{conversation_id}/hotels/{snapshot_id}",
    response_model=SavedHotel,
    dependencies=[Depends(require_conversation)],
)
async def get_hotel(
    conversation_id: str,
    snapshot_id: str,
    store: TravelStore = Depends(get_store),
):
    hotel = await store.hotels.get(conversation_id, snapshot_id)
    if hotel is None:
        raise HTTPException(404, "未找到此住宿")
    raw_data = hotel.raw_data.get("item", hotel.raw_data)
    return SavedHotel.model_validate({**raw_data, "fetched_at": hotel.fetched_at})


@router.delete(
    "/{conversation_id}/products/{product_id}",
    status_code=204,
    dependencies=[Depends(require_conversation)],
)
async def remove_product(
    conversation_id: str,
    product_id: str,
    store: TravelStore = Depends(get_store),
):
    if not await store.products.remove(conversation_id, product_id):
        raise HTTPException(404, "备选商品不存在")


@router.delete(
    "/{conversation_id}", status_code=204, dependencies=[Depends(require_conversation)]
)
async def delete_conversation(
    conversation_id: str,
    replies: Replies = Depends(get_replies),
):
    handle = await replies.submit(conversation_id, "delete", "")
    await handle.get_result()
