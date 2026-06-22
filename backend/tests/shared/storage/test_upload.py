import uuid

import pytest
from httpx import AsyncClient

from app.shared.config.settings import settings
from app.shared.storage.service import storage_service
from app.shared.web.exceptions import BadRequestError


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


@pytest.mark.asyncio
async def test_upload_profile_avatar_uses_avatar_category(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    expected_key = (
        "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/profile-avatars/avatar.webp"
    )

    def fake_upload_bytes(**kwargs):
        assert kwargs["category"] == "profile-avatars"
        return {"object_key": expected_key, "access_url": "https://files.example.com/avatar.webp"}

    monkeypatch.setattr(storage_service, "upload_bytes", fake_upload_bytes)

    res = await client.post(
        "/api/v1/upload/file",
        data={"purpose": "profile_avatar"},
        files={"file": ("avatar.webp", b"webp-bytes", "image/webp")},
    )

    assert res.status_code == 200
    assert res.json() == {
        "object_key": expected_key,
        "access_url": "https://files.example.com/avatar.webp",
    }


def test_normalize_object_reference_rejects_cross_tenant_keys():
    owner = uuid.UUID("00000000-0000-0000-0000-000000000001")
    other_owner = uuid.UUID("00000000-0000-0000-0000-000000000002")

    own_key = f"tenants/{owner}/financial-attachments/abc.pdf"
    other_key = f"tenants/{other_owner}/financial-attachments/abc.pdf"

    assert (
        storage_service.normalize_object_reference(
            own_key, expected_owner_user_id=owner
        )
        == own_key
    )

    with pytest.raises(BadRequestError):
        storage_service.normalize_object_reference(
            other_key, expected_owner_user_id=owner
        )


def test_resolve_access_url_rejects_cross_tenant_keys(monkeypatch: pytest.MonkeyPatch):
    owner = uuid.UUID("00000000-0000-0000-0000-000000000010")
    other_owner = uuid.UUID("00000000-0000-0000-0000-000000000011")

    monkeypatch.setattr(
        storage_service,
        "generate_presigned_download_url",
        lambda key: f"https://files.example.com/{key}?signed=1",
    )

    own_key = f"tenants/{owner}/counterparty-attachments/x.pdf"
    other_key = f"tenants/{other_owner}/counterparty-attachments/x.pdf"

    assert (
        storage_service.resolve_access_url(own_key, expected_owner_user_id=owner)
        == f"https://files.example.com/{own_key}?signed=1"
    )

    assert (
        storage_service.resolve_access_url(other_key, expected_owner_user_id=owner)
        is None
    )

    assert (
        storage_service.resolve_access_url(
            "financial-attachments/legacy.pdf",
            expected_owner_user_id=owner,
        )
        is None
    )


def test_normalize_object_reference_passes_external_urls():
    owner = uuid.UUID("00000000-0000-0000-0000-000000000020")
    external = "https://cdn.example.com/banner.jpg"
    assert (
        storage_service.normalize_object_reference(
            external, expected_owner_user_id=owner
        )
        == external
    )


def test_normalize_external_url_rejects_unsafe_schemes():
    with pytest.raises(BadRequestError):
        storage_service.normalize_external_url("javascript:alert(1)")
