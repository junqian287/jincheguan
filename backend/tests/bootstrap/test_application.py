import logging

import pytest
from httpx import ASGITransport, AsyncClient

from app.bootstrap import application as application_module
from app.bootstrap.application import create_app


@pytest.mark.asyncio
async def test_unhandled_exception_returns_json_response_with_cors(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.ERROR, logger="app.api")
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
    assert any(
        "api_request_error" in record.getMessage()
        and "method=GET" in record.getMessage()
        and "path=/boom" in record.getMessage()
        for record in caplog.records
    )


@pytest.mark.asyncio
async def test_slow_request_timing_is_logged(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    monkeypatch.setattr(application_module.settings, "API_SLOW_REQUEST_THRESHOLD_MS", 0)
    caplog.set_level(logging.INFO, logger="app.api")
    app = create_app()

    @app.get("/timed-ping")
    async def timed_ping() -> dict[str, bool]:
        return {"ok": True}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        res = await client.get("/timed-ping")

    assert res.status_code == 200
    assert any(
        "api_request" in record.getMessage()
        and "method=GET" in record.getMessage()
        and "path=/timed-ping" in record.getMessage()
        and "status_code=200" in record.getMessage()
        and "duration_ms=" in record.getMessage()
        for record in caplog.records
    )
