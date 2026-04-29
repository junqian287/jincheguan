import pytest
from httpx import ASGITransport, AsyncClient

from app.bootstrap.application import create_app


@pytest.mark.asyncio
async def test_unhandled_exception_returns_json_response_with_cors():
    app = create_app()

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
        headers={"Origin": "http://localhost:3100"},
    ) as client:
        res = await client.get("/boom")

    assert res.status_code == 500
    assert res.json()["detail"] == "服务器内部错误，请稍后重试"
    assert res.headers["access-control-allow-origin"] == "http://localhost:3100"
