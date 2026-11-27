import httpx2
from fastapi.testclient import TestClient

from app.dependencies import get_amap_transport

PATH = "/_AMapService/v3/map/example"


def test_map_proxy_uses_server_credentials_and_existing_cors(app_factory, monkeypatch):
    monkeypatch.setenv("AMAP_JSAPI_KEY", "offline-web-key")
    monkeypatch.setenv("AMAP_JSAPI_SECURITY_CODE", "offline-security-code")
    monkeypatch.setenv("CORS_ORIGINS", '["capacitor://localhost"]')
    requests = []

    def upstream(request):
        requests.append(request)
        if "redirect" in request.url.params:
            return httpx2.Response(302, headers={"location": "https://example.com"})
        return httpx2.Response(
            200,
            content=b'callback({"status":"1"})',
            headers={
                "content-type": "application/javascript",
                "cache-control": "no-store",
                "set-cookie": "provider=example",
            },
        )

    app = app_factory()
    app.dependency_overrides[get_amap_transport] = lambda: httpx2.MockTransport(
        upstream
    )
    with TestClient(app) as client:
        assert client.get(PATH, params={"key": "unknown"}).status_code == 404
        assert client.post(PATH, params={"key": "offline-web-key"}).status_code == 405
        assert not requests

        result = client.get(
            PATH,
            params=[
                ("key", "ignored"),
                ("key", "offline-web-key"),
                ("jscode", "caller-value"),
                ("layer", "a"),
                ("layer", "b"),
            ],
            headers={"origin": "capacitor://localhost", "cookie": "private=example"},
        )
        assert result.status_code == 200
        assert result.content == b'callback({"status":"1"})'
        assert result.headers["content-type"] == "application/javascript"
        assert result.headers["access-control-allow-origin"] == "capacitor://localhost"
        assert "set-cookie" not in result.headers

        (request,) = requests
        assert request.url.host == "restapi.amap.com"
        assert request.url.path == "/v3/map/example"
        assert request.url.params.get_list("key") == ["offline-web-key"]
        assert request.url.params.get_list("jscode") == ["offline-security-code"]
        assert request.url.params.get_list("layer") == ["a", "b"]
        assert request.headers["origin"] == "capacitor://localhost"
        assert "cookie" not in request.headers
        assert "authorization" not in request.headers

        redirect = client.get(PATH, params={"key": "offline-web-key", "redirect": "1"})
        assert redirect.status_code == 502
        assert "location" not in redirect.headers
        assert len(requests) == 2
