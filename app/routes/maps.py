"""为高德 JS API 的浏览器请求附加服务端安全密钥。"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from httpx2 import URL, AsyncBaseTransport, HTTPError, InvalidURL, Timeout
from httpx2 import Request as UpstreamRequest

from app.dependencies import get_amap_transport, get_settings
from app.settings import Settings

router = APIRouter(prefix="/_AMapService", include_in_schema=False)
AMAP_REST = URL("https://restapi.amap.com")


@router.get("/{path:path}")
async def amap_service(
    path: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    transport: AsyncBaseTransport = Depends(get_amap_transport),
) -> Response:
    key = settings.amap_jsapi_key.get_secret_value()
    security_code = settings.amap_jsapi_security_code.get_secret_value()
    if request.query_params.get("key") != key:
        raise HTTPException(404)
    if any(segment in {"", ".", ".."} for segment in path.split("/")):
        raise HTTPException(404)

    params = [
        (name, value)
        for name, value in request.query_params.multi_items()
        if name.lower() not in {"key", "jscode"}
    ]
    try:
        upstream_request = UpstreamRequest(
            "GET",
            AMAP_REST.copy_with(path=f"/{path}"),
            params=[*params, ("key", key), ("jscode", security_code)],
            headers={
                name: request.headers[name]
                for name in ("origin", "referer")
                if name in request.headers
            },
            extensions={"timeout": Timeout(8, connect=4).as_dict()},
        )
        # 直接使用传输层，避免 HTTP 客户端将带有安全密钥的查询串写入日志。
        upstream = await transport.handle_async_request(upstream_request)
        try:
            if not upstream.is_success:
                raise HTTPException(502, "高德地图服务暂不可用")
            body = await upstream.aread()
        finally:
            await upstream.aclose()
    except (HTTPError, InvalidURL):
        raise HTTPException(502, "高德地图服务暂不可用") from None

    return Response(
        content=body,
        status_code=upstream.status_code,
        headers={
            name: upstream.headers[name]
            for name in ("content-type", "cache-control")
            if name in upstream.headers
        },
    )
