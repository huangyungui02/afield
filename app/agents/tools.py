"""旅行安排、地图委派、飞猪查询和天气工具。"""

import asyncio
import json
import os
import subprocess
from datetime import date
from pathlib import Path
from typing import Annotated

from dbos import DBOS
from httpx2 import AsyncClient, HTTPError, InvalidURL
from pydantic import Field, StringConstraints, ValidationError
from pydantic_ai import Agent, ModelRetry, RunContext

from app.db.hotels import hotel_snapshot_id
from app.db.travel import TravelRun
from app.models.hotels import HotelCard, HotelCards, HotelRecommendation, HotelStay
from app.models.itineraries import DayItinerary, DayItineraryCard
from app.models.pois import PoiCard, PoiRecommendation
from app.models.products import Product
from app.models.questions import Questions
from app.models.transport import FlightCard, TrainCard, TransportKind, TransportOption
from app.settings import Settings

TransportPlace = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


@DBOS.step()
async def present_products(
    ctx: RunContext[TravelRun],
    products: Annotated[list[Product], Field(min_length=1)],
) -> list[Product]:
    """展示查到的景点门票、大巴票、轮渡票等商品，并保存到本次旅行的备选清单。

    介绍当天行程时展示对应的景点门票。住宿候选用 display_hotels 展示。
    使用查询返回的真实预订链接和对应图片，在介绍或价格说明中保留适用日期、场次和票种。
    图片或价格缺失时留空。同一批商品集中展示一次，后续讨论时引用已展示的商品。
    """
    await ctx.deps.store.products.save(ctx.deps.travel_id, products)
    return products


@DBOS.step()
async def display_poi(ctx: RunContext[TravelRun], poi: PoiRecommendation) -> PoiCard:
    """在对应的正文介绍之后展示一张景点卡片。

    先用飞猪 search-poi 查到与推荐地点匹配的记录，再传入原始 id 和本次推荐理由。
    卡片会自动展示景点名称、可用封面和详情入口。没有匹配记录时，用正文介绍该景点。
    """
    details = await ctx.deps.store.pois.get(ctx.deps.travel_id, poi.poi_id)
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
    ctx: RunContext[TravelRun],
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
    cards = []
    stay = None
    for hotel in hotels:
        snapshot_id = hotel_snapshot_id(search_id, hotel.hotel_id)
        details = await ctx.deps.store.hotels.get(ctx.deps.travel_id, snapshot_id)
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
async def display_trains(
    ctx: RunContext[TravelRun],
    departure_city: TransportPlace,
    arrival_city: TransportPlace,
    departure_date: date,
    options: Annotated[list[TransportOption], Field(min_length=1, max_length=3)],
) -> TrainCard:
    """在正文当前位置展示火车候选方案。

    填写本段出发地、目的地和出发日期作为卡片标题。候选使用 search-train 返回的完整
    option_id。每条候选展示整条方案，含所有乘降站、换乘段和该方案的报价。
    """
    option_ids = [option.option_id for option in options]
    if len(set(option_ids)) != len(option_ids):
        raise ModelRetry("请在同一张卡片中只展示一次相同的火车方案。")
    saved = await ctx.deps.store.transport.get_options(
        ctx.deps.travel_id, "train", option_ids
    )
    for option_id in option_ids:
        if option_id not in saved:
            raise ModelRetry(
                f"找不到火车方案 {option_id}，请核对本次旅行火车查询返回的完整 option_id。"
            )
    return TrainCard.model_validate(
        {
            "departure_city": departure_city,
            "arrival_city": arrival_city,
            "departure_date": departure_date,
            "options": [saved[option_id] for option_id in option_ids],
        }
    )


@DBOS.step()
async def display_flights(
    ctx: RunContext[TravelRun],
    departure_city: TransportPlace,
    arrival_city: TransportPlace,
    departure_date: date,
    options: Annotated[list[TransportOption], Field(min_length=1, max_length=3)],
) -> FlightCard:
    """在正文当前位置展示航班候选方案。

    填写本段出发地、目的地和出发日期作为卡片标题。候选使用 search-flight 返回的完整
    option_id。每条候选展示整条方案，含所有机场、中转段和该方案的报价。
    """
    option_ids = [option.option_id for option in options]
    if len(set(option_ids)) != len(option_ids):
        raise ModelRetry("请在同一张卡片中只展示一次相同的航班方案。")
    saved = await ctx.deps.store.transport.get_options(
        ctx.deps.travel_id, "flight", option_ids
    )
    for option_id in option_ids:
        if option_id not in saved:
            raise ModelRetry(
                f"找不到航班方案 {option_id}，请核对本次旅行航班查询返回的完整 option_id。"
            )
    return FlightCard.model_validate(
        {
            "departure_city": departure_city,
            "arrival_city": arrival_city,
            "departure_date": departure_date,
            "options": [saved[option_id] for option_id in option_ids],
        }
    )


@DBOS.step()
async def save_day_itinerary(
    ctx: RunContext[TravelRun], itinerary: DayItinerary
) -> DayItineraryCard:
    """交通住宿已确认后，保存并展示一天的完整行程，然后可继续规划下一天。

    按实际日期逐天提交，包含游览、用餐、休息、市内移动及必要缓冲。
    给确实会到访的景点、住宿、车站等关键地点附上地图助手核实的 POI ID、名称和经纬度。
    计划到访但位置还待核实时保留该活动，map_stop 留空。时间缓冲等没有具体地点的安排也留空。
    填写建议开始时间，结束时间不确定时留空；描述可附已核实的信息来源和日期，无法核实的内容明确说明。
    修改某天时重新提交该天完整内容，覆盖当天而保留其他日期；卡片展示后正文不重复时间线。
    """
    assert ctx.tool_call_id is not None
    saved = await ctx.deps.store.itineraries.save(
        ctx.deps.travel_id, itinerary, ctx.tool_call_id
    )
    return saved.card()


def register_tools(
    agent: Agent[TravelRun, str | Questions],
    settings: Settings,
) -> None:
    """将业务工具注册到旅行 Agent。"""
    agent.tool(sequential=True)(present_products)
    agent.tool(sequential=True)(save_day_itinerary)
    agent.tool(sequential=True)(display_poi)
    agent.tool(sequential=True)(display_hotels)
    agent.tool(sequential=True)(display_trains)
    agent.tool(sequential=True)(display_flights)

    # 先在工作流事件循环中登记步骤，再把阻塞的 CLI 交给线程执行。
    @agent.tool(sequential=True)
    @DBOS.step(name="create_agent.<locals>.call_flyai")
    async def call_flyai(ctx: RunContext[TravelRun], args: list[str]) -> dict:
        """根据飞猪 Skill 执行旅行查询，成功时返回查询结果。

        先加载 flyai Skill 并阅读对应命令参考。args 填写子命令及各个参数，
        不包含 flyai 可执行文件名，例如 ["search-train", "--origin", "上海",
        "--destination", "杭州", "--dep-date", "2026-12-01"]。
        search-train 和 search-flight 返回带 option_id 的完整方案。比较全部分段后，
        将完整 option_id 交给对应的 display_trains 或 display_flights 展示。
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
        if args[0] in {"search-train", "search-flight"}:
            assert ctx.tool_call_id is not None
            kind: TransportKind = "train" if args[0] == "search-train" else "flight"
            options = await ctx.deps.store.transport.save(
                ctx.deps.travel_id, ctx.tool_call_id, kind, response["data"]["itemList"]
            )
            return {"status": 0, "data": {"itemList": options}}

        if (
            args[0] in {"search-poi", "search-hotel"}
            and isinstance(data := response.get("data"), dict)
            and isinstance(items := data.get("itemList"), list)
            and items
        ):
            if args[0] == "search-poi":
                await ctx.deps.store.pois.save(ctx.deps.travel_id, items)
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
                await ctx.deps.store.hotels.save(
                    ctx.deps.travel_id, ctx.tool_call_id, stay, items
                )
                response["search_id"] = ctx.tool_call_id
        return response

    @agent.tool
    @DBOS.step(name="get_weather_forecast")
    async def get_weather_forecast(
        _ctx: RunContext[TravelRun],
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
