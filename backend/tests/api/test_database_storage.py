"""Files stored in PostgreSQL: signed upload and download links, no object storage."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import func, select

from app.core.security import create_access_token
from app.integrations import file_links
from app.integrations.database_storage import DatabaseStorage
from app.models import StoredFile
from app.services import account as account_service
from tests.conftest import Account, World

PNG = b"\x89PNG\r\n\x1a\n" + b"d" * 40


@pytest.fixture
def stored(world: World) -> World:
    resources = world.resources
    resources.storage = DatabaseStorage(resources.settings, resources.sessions)
    return world


def local(url: str) -> str:
    """The path and query of an absolute link, for the in-process client."""
    parts = urlsplit(url)
    return f"{parts.path}?{parts.query}"


def token_of(url: str) -> str:
    return parse_qs(urlsplit(url).query)["token"][0]


async def count(world: World) -> int:
    async with world.resources.sessions() as db:
        return int(await db.scalar(select(func.count(StoredFile.id))) or 0)


async def request_upload(world: World, user: Account, data: bytes = PNG) -> dict[str, str]:
    body = {"kind": "logo", "mime": "image/png", "size": len(data)}
    response = await world.call("POST", "/assets/upload-url", user, status=201, json=body)
    result: dict[str, str] = response.json()
    return result


async def test_upload_confirm_download_delete(stored: World) -> None:
    user = await stored.user()
    upload = await request_upload(stored, user)
    link = local(upload["upload_url"])
    assert upload["upload_url"].startswith("http://localhost:8000/api/v1/files?token=")

    # No Authorization header: the signed link is the permission, as with a presigned URL.
    put = await stored.client.put(link, content=PNG, headers={"Content-Type": "image/png"})
    assert put.status_code == 200, put.text
    path = f"/assets/{upload['asset_id']}"
    asset = (await stored.call("POST", f"{path}/confirm", user, status=200)).json()
    assert await count(stored) == 1  # the staging copy is gone

    got = await stored.client.get(local(asset["url"]))
    assert got.status_code == 200 and got.content == PNG
    assert got.headers["content-type"] == "image/png"
    assert "content-disposition" not in got.headers
    assert got.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in got.headers["content-security-policy"]

    # The upload link is dead once the asset is confirmed.
    replay = await stored.client.put(link, content=PNG, headers={"Content-Type": "image/png"})
    assert replay.status_code == 404

    await stored.call("DELETE", path, user, status=204)
    assert await count(stored) == 0
    assert (await stored.client.get(local(asset["url"]))).status_code == 404


@pytest.mark.parametrize(
    ("data", "content_type"),
    [(PNG + b"x", "image/png"), (PNG[:-1], "image/png"), (PNG, "text/html")],
)
async def test_upload_must_match_the_signed_size_and_type(
    stored: World, data: bytes, content_type: str
) -> None:
    user = await stored.user()
    upload = await request_upload(stored, user)
    response = await stored.client.put(
        local(upload["upload_url"]), content=data, headers={"Content-Type": content_type}
    )
    assert response.status_code == 422
    assert await count(stored) == 0


async def test_forged_expired_and_misused_links_are_rejected(stored: World) -> None:
    user = await stored.user()
    settings = stored.resources.settings
    upload = await request_upload(stored, user)
    put_token = token_of(upload["upload_url"])
    expired = token_of(file_links.create_url(settings, "get", "assets/x", -1))
    access = create_access_token(user.id, settings)
    for token in ("garbage", put_token, expired, access, put_token[:-4] + "AAAA"):
        response = await stored.client.get(f"/api/v1/files?token={token}")
        assert response.status_code == 401, token
    # A file link is not an access token either.
    await stored.call("GET", "/me", status=401, headers={"Authorization": f"Bearer {put_token}"})


async def test_non_images_download_as_attachments_with_safe_names(stored: World) -> None:
    storage = stored.resources.storage
    await storage.put("assets/u/report.pdf", b"%PDF-1.7", "application/pdf")
    plain = await stored.client.get(local(storage.presign_get("assets/u/report.pdf", 60)))
    assert plain.headers["content-disposition"] == 'attachment; filename="report.pdf"'
    named = storage.presign_get("assets/u/report.pdf", 60, 'a"\r\nb.pdf')
    response = await stored.client.get(local(named))
    assert response.headers["content-disposition"] == 'attachment; filename="a-b.pdf"'
    with pytest.raises(FileNotFoundError):
        await storage.get("assets/missing")


async def test_background_pdf_and_account_erasure_use_the_database(stored: World) -> None:
    user = await stored.user()
    result = await stored.generated(user)
    stored.resources.settings.pdf_sync_timeout_sec = 0.0001
    path = f"/campaigns/{result['campaign']['id']}/export?format=pdf"
    job_id = (await stored.call("GET", path, user, status=202)).json()["job_id"]
    await stored.run_jobs()
    job = await stored.job(user, job_id)
    assert job["status"] == "succeeded"
    pdf = await stored.client.get(local(job["download_url"]))
    assert pdf.content.startswith(b"%PDF-")

    await stored.call("DELETE", "/me", user, status=200)
    await account_service.purge_account(stored.resources, user.id)
    assert await count(stored) == 0


async def test_file_routes_are_off_with_object_storage(world: World) -> None:
    world.resources.settings.storage_backend = "s3"
    assert (await world.client.get("/api/v1/files?token=x")).status_code == 404
