import pytest
from httpx import AsyncClient

from app.shared.config.settings import settings
from app.shared.storage.service import storage_service


@pytest.mark.asyncio
async def test_upload_image_rejects_oversized_file(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "UPLOAD_IMAGE_MAX_BYTES", 1)

    res = await client.post(
        "/api/v1/upload/image",
        files={"file": ("cover.jpg", b"12", "image/jpeg")},
    )

    assert res.status_code == 400
    assert "不能超过" in res.json()["detail"]


@pytest.mark.asyncio
async def test_upload_attachment_rejects_invalid_content_type(
    client: AsyncClient,
):
    res = await client.post(
        "/api/v1/upload/file",
        data={"purpose": "financial_attachment"},
        files={"file": ("payload.exe", b"123", "application/octet-stream")},
    )

    assert res.status_code == 400
    assert res.json()["detail"] == "文件类型不支持"


@pytest.mark.asyncio
async def test_upload_attachment_returns_object_key_and_access_url(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    expected_key = (
        "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/financial-attachments/test.pdf"
    )

    def fake_upload_bytes(**kwargs):
        assert kwargs["category"] == "financial-attachments"
        return {"object_key": expected_key, "access_url": "https://files.example.com/test.pdf"}

    monkeypatch.setattr(storage_service, "upload_bytes", fake_upload_bytes)

    res = await client.post(
        "/api/v1/upload/file",
        data={"purpose": "financial_attachment"},
        files={"file": ("test.pdf", b"pdf-bytes", "application/pdf")},
    )

    assert res.status_code == 200
    assert res.json() == {
        "object_key": expected_key,
        "access_url": "https://files.example.com/test.pdf",
    }
