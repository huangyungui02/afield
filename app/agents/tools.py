"""旅行安排、地图委派、飞猪查询和天气工具。"""

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Annotated

from dbos import DBOS
from httpx2 import AsyncClient, HTTPError, InvalidURL
from pydantic import Field, StringConstraints, ValidationError
from pydantic_ai import Agent, ModelRetry, RunContext

from app.db.hotels import hotel_snapshot_id
from app.db.travel import TravelStore
from app.models.hotels import HotelCard, HotelCards, HotelRecommendation, HotelStay
from app.models.itineraries import DayItinerary, DayItineraryCard
from app.models.pois import PoiCard, PoiRecommendation
from app.models.products import Product
from app.models.questions import Questions
from app.models.transport import Flights, Trains
from app.settings import Settings


@DBOS.step()
async def present_products(
    ctx: RunContext[TravelStore],
    products: Annotated[list[Product], Field(min_length=1)],
) -> list[Product]:
    """展示查到的景点门票、大巴票、轮渡票等商品，并保存到本次旅行的备选清单。

    介绍当天行程时展示对应的景点门票。住宿候选用 display_hotels 展示。
    使用查询返回的真实预订链接和对应图片，在介绍或价格说明中保留适用日期、场次和票种。
    图片或价格缺失时留空。同一批商品集中展示一次，后续讨论时引用已展示的商品。
    """
    assert ctx.conversation_id is not None
    await ctx.deps.products.save(ctx.conversation_id, products)
    return products


@DBOS.step()
async def display_poi(ctx: RunContext[TravelStore], poi: PoiRecommendation) -> PoiCard:
    """在对应的正文介绍之后展示一张景点卡片。

    先用飞猪 search-poi 查到与推荐地点匹配的记录，再传入原始 id 和本次推荐理由。
    卡片会自动展示景点名称、可用封面和详情入口。没有匹配记录时，用正文介绍该景点。
    """
    assert ctx.conversation_id is not None
    details = await ctx.deps.pois.get(ctx.conversation_id, poi.poi_id)
    if details is None:
        raise ModelRetry(
            f"本次旅行没有找到飞猪 POI {poi.poi_id}，请核对查询结果中的 id。"
        )
    return PoiCard(
        poi_id=poi.poi_id,
        name=details.name,
        image_url=details.image_url,
        reason=poi.reason,
    )


@DBOS.step()
async def display_hotels(
    ctx: RunContext[TravelStore],
    search_id: Annotated[
        str, Field(min_length=1, description="call_flyai 查询返回的 search_id")
    ],
    hotels: Annotated[list[HotelRecommendation], Field(min_length=1)],
) -> HotelCards:
    """在当前正文位置展示同一停留地、同一入住与退房时段的住宿候选。

    先用飞猪 search-hotel 查询目的地和入住、退房日期，再传入该次查询的 search_id
    和各候选的原始 shId。每家只写一句针对用户需求的推荐理由，评分、价格和地址由查询结果提供。
    换停留地或换住宿时段时，按该段的日期重新查询并单独展示。
    """
    assert ctx.conversation_id is not None
    cards = []
    stay = None
    for hotel in hotels:
        snapshot_id = hotel_snapshot_id(search_id, hotel.hotel_id)
        details = await ctx.deps.hotels.get(ctx.conversation_id, snapshot_id)
        if details is None:
            raise ModelRetry(
                f"该次飞猪查询没有找到住宿 {hotel.hotel_id}，请核对 search_id 和 shId。"
            )
        stay = details.stay
        if stay is None:
            raise ModelRetry("请使用带入住和退房日期的飞猪查询结果展示住宿。")
        cards.append(
            HotelCard(
                snapshot_id=snapshot_id,
                name=details.name,
                reason=hotel.reason,
                image_url=details.image_url,
                purchase_url=details.purchase_url,
                price=details.price,
                rating=details.rating,
            )
        )
    assert stay is not None
    return HotelCards(**stay.model_dump(), options=cards)


@DBOS.step()
async def display_trains(trains: Trains) -> Trains:
    """在当前正文位置展示已查到的火车或高铁车次。去程、返程和换乘各段分别展示。

    同一轮内每段集中展示一次，汇总时引用已有班次。
    用实际乘车站和日期时间，标记推荐车次。优先展示已核实可购买的车次，只填写查询返回的票价和购票链接。
    """
    return trains


@DBOS.step()
async def display_flights(flights: Flights) -> Flights:
    """在当前正文位置展示已查到的航班。去程、返程和中转各段分别展示。

    同一轮内每段集中展示一次，汇总时引用已有航班。
    用实际机场和起降日期时间，标记推荐航班。优先展示已核实可购买的航班，只填写查询返回的票价和购票链接。
    """
    return flights


@DBOS.step()
async def save_day_itinerary(
    ctx: RunContext[TravelStore], itinerary: DayItinerary
) -> DayItineraryCard:
    """交通住宿已确认后，保存并展示一天的完整行程，然后可继续规划下一天。

    按实际日期逐天提交，包含游览、用餐、休息、市内移动及必要缓冲。
    给确实会到访的景点、住宿、车站等关键地点附上 consult_map 核实的高德 POI ID。
    计划到访但位置还待核实时保留该站，ID 留空；时间缓冲等没有具体地点的安排无需标注。
    填写建议开始时间，结束时间不确定时留空；描述可附已核实的信息来源和日期，无法核实的内容明确说明。
    修改某天时重新提交该天完整内容，覆盖当天而保留其他日期；卡片展示后正文不重复时间线。
    """
    assert ctx.conversation_id is not None and ctx.tool_call_id is not None
    place_ids = {
        item.map_stop.amap_place_id
        for item in itinerary.items
        if item.map_stop and item.map_stop.amap_place_id
    }
    places = await ctx.deps.places.map_places(ctx.conversation_id, place_ids)
    saved = await ctx.deps.itineraries.save(
        ctx.conversation_id, itinerary, ctx.tool_call_id, map_places=places
    )
    return saved.card()


def register_tools(
    agent: Agent[TravelStore, str | Questions],
    map_agent: Agent[TravelStore, str],
    settings: Settings,
) -> None:
    """将业务工具注册到旅行 Agent。"""
    agent.tool(sequential=True)(present_products)
    agent.tool(sequential=True)(save_day_itinerary)
    agent.tool(sequential=True)(display_poi)
    agent.tool(sequential=True)(display_hotels)
    agent.tool_plain(display_trains)
    agent.tool_plain(display_flights)

    @agent.tool(sequential=True)
    async def consult_map(ctx: RunContext[TravelStore], requirement: str) -> str:
        """委托地图助手通过高德查询地点和周边，规划路线，返回核实后的文字结论。

        仅在制定或调整每日行程时使用，例如核对当天的游览顺序、接驳路线或换乘耗时。

        requirement 用自然语言说明问题，并提供本次任务所需的城市、具体地点、交通方式、日期时间和限制；
        路线规划说明起终点和交通偏好。地图助手看不到聊天历史，需交代必要的已知信息。
        制定地图点位时，集中核对当天关键到访地点的高德 POI ID。
        根据返回的查询依据、预计耗时和未核实事项安排当天行程；信息不足时补充后再查询。
        """
        assert ctx.conversation_id is not None
        result = await map_agent.run(
            requirement,
            deps=ctx.deps,
            conversation_id=ctx.conversation_id,
            usage=ctx.usage,
            usage_limits=ctx.usage_limits,
        )
        return result.output

    # 先在工作流事件循环中登记步骤，再把阻塞的 CLI 交给线程执行。
    @agent.tool(sequential=True)
    @DBOS.step(name="create_agent.<locals>.call_flyai")
    async def call_flyai(ctx: RunContext[TravelStore], args: list[str]) -> dict:
        """根据飞猪 Skill 执行旅行查询，成功时返回飞猪的 JSON 对象。

        先加载 flyai Skill 并阅读对应命令参考。args 填写子命令及各个参数，
        不包含 flyai 可执行文件名，例如 ["search-train", "--origin", "上海",
        "--destination", "杭州", "--dep-date", "2026-12-01"]。
        search-poi 查到的景点可用结果中的 id 交给 display_poi 展示。
        用户选定停留地后，用 search-hotel 按入住、退房日期查询酒店或民宿。返回结果会附上
        search_id，将它和候选的 shId 交给 display_hotels。
        失败时根据返回的 error 和 message 说明查询情况。
        """
        commands = {
            "keyword-search",
            "ai-search",
            "search-flight",
            "search-hotel",
            "search-train",
            "search-poi",
            "search-marriott-hotel",
            "search-marriott-package",
        }
        if not args or args[0] not in commands:
            raise ModelRetry("请阅读飞猪 Skill 的对应命令参考，传入查询子命令及参数。")
        env = os.environ.copy()
        if key := settings.flyai_api_key.get_secret_value():
            env["FLYAI_API_KEY"] = key
        try:
            result = await asyncio.to_thread(
                subprocess.run,
                ["flyai", *args],
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
                cwd=Path(__file__).with_name("skills"),
            )
        except subprocess.TimeoutExpired:
            return {
                "error": "timeout",
                "message": "飞猪查询超过 60 秒，尚未取得结果。",
            }
        except FileNotFoundError:
            return {
                "error": "cli_not_found",
                "message": "未找到 flyai CLI，请先安装 @fly-ai/flyai-cli。",
            }
        except OSError:
            return {"error": "cli_unavailable", "message": "暂时无法运行 flyai CLI。"}

        if result.returncode:
            message = result.stderr.strip() or "飞猪查询失败。"
            if key := env.get("FLYAI_API_KEY"):
                message = message.replace(key, "[REDACTED]")
            return {
                "error": "command_failed",
                "message": message,
                "returncode": result.returncode,
            }

        try:
            response = json.loads(result.stdout)
        except json.JSONDecodeError:
            response = None
        if not isinstance(response, dict):
            return {
                "error": "invalid_response",
                "message": "飞猪未返回有效的 JSON 对象。",
            }
        if isinstance(status := response.get("status"), int) and status != 0:
            return {
                "error": "query_failed",
                "message": "飞猪服务未能完成查询。",
                "status": status,
            }
        if (
            args[0] in {"search-poi", "search-hotel"}
            and isinstance(data := response.get("data"), dict)
            and isinstance(items := data.get("itemList"), list)
            and items
        ):
            assert ctx.conversation_id is not None
            if args[0] == "search-poi":
                await ctx.deps.pois.save(ctx.conversation_id, items)
            else:
                assert ctx.tool_call_id is not None
                flags = {
                    "--dest-name": "destination",
                    "--check-in-date": "check_in",
                    "--check-out-date": "check_out",
                }
                stay_args = {}
                for arg, next_arg in zip(args, [*args[1:], ""]):
                    flag, separator, value = arg.partition("=")
                    if flag in flags:
                        stay_args[flags[flag]] = value if separator else next_arg
                try:
                    stay = HotelStay.model_validate(stay_args)
                except ValidationError:
                    stay = None
                await ctx.deps.hotels.save(
                    ctx.conversation_id, ctx.tool_call_id, stay, items
                )
                response["search_id"] = ctx.tool_call_id
        return response

    @agent.tool
    @DBOS.step(name="get_weather_forecast")
    async def get_weather_forecast(
        _ctx: RunContext[TravelStore],
        location: Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1)
        ],
        adm: str | None = None,
        days: Annotated[int, Field(ge=1, le=10)] = 10,
    ) -> dict:
        """查询国内城市或区县的逐日天气预报，最多 10 天。

        用于查询目的地天气或安排室内外活动。回复中说明实际匹配的地区和预报日期。

        Args:
            location: 城市或区县名称，例如杭州、朝阳区。
            adm: 已知的上级行政区，例如浙江或北京市。未知时省略。
            days: 从今天起查询的预报天数，含今天，范围 1–10 天，默认 10 天。
        """
        params = {"location": location, "range": "cn", "lang": "zh"}
        if adm and adm.strip():
            params["adm"] = adm.strip()

        try:
            async with AsyncClient(
                base_url=f"https://{settings.qweather_api_host}",
                headers={"X-QW-Api-Key": settings.qweather_api_key.get_secret_value()},
                timeout=10,
            ) as client:
                geo = await client.get("/geo/v2/city/lookup", params=params)
                lookup = (
                    {"code": "404"}
                    if geo.status_code == 404
                    else geo.raise_for_status().json()
                )
                if lookup["code"] == "404" or (
                    lookup["code"] == "200" and not lookup["location"]
                ):
                    return {"message": "和风天气未查到该地区，请核对地名和上级行政区。"}
                if lookup["code"] != "200":
                    raise ValueError("和风天气地区查询失败")

                place = lookup["location"][0]
                latitude, longitude = float(place["lat"]), float(place["lon"])
                response = await client.get(
                    f"/weather/v1/daily/{latitude:.2f}/{longitude:.2f}",
                    params={"days": days, "localTime": "true", "lang": "zh"},
                )

            return {
                "location": " ".join(
                    dict.fromkeys(
                        filter(None, (place["adm1"], place["adm2"], place["name"]))
                    )
                ),
                "forecast": response.raise_for_status().json(),
            }
        except (HTTPError, InvalidURL, KeyError, TypeError, ValueError):
            return {"message": "暂时无法取得和风天气预报，请稍后再查。"}
