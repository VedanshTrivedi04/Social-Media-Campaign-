from __future__ import annotations

from typing import Any

import pytest

from tests.conftest import Account, World

PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 40
SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>alert(2)</script>'
    b'<rect width="10" height="10" fill="url(http://evil.test/x)"/><circle r="2" fill="red"/>'
    b"</svg>"
)


async def request_upload(
    world: World, user: Account, data: bytes, mime: str = "image/png", kind: str = "logo"
) -> dict[str, Any]:
    response = await world.call(
        "POST",
        "/assets/upload-url",
        user,
        status=201,
        json={"kind": kind, "mime": mime, "size": len(data)},
    )
    result: dict[str, Any] = response.json()
    return result


def put(world: World, user: Account, asset_id: str, data: bytes, mime: str) -> None:
    world.resources.storage.upload(f"uploads/{user.id}/{asset_id}", data, mime)  # type: ignore[attr-defined]


async def test_upload_confirm_list_delete(world: World) -> None:
    user = await world.user()
    upload = await request_upload(world, user, PNG)
    assert upload["method"] == "PUT" and upload["expires_in"] == 900
    assert upload["headers"] == {"Content-Type": "image/png"}
    assert (await world.call("GET", "/assets", user)).json()["items"] == []

    path = f"/assets/{upload['asset_id']}"
    await world.call("POST", f"{path}/confirm", user, status=422)  # nothing uploaded yet
    put(world, user, upload["asset_id"], PNG, "image/png")
    asset = (await world.call("POST", f"{path}/confirm", user, status=200)).json()
    assert asset["is_confirmed"] and asset["url"].startswith("https://storage.test/assets/")
    await world.call("POST", f"{path}/confirm", user, status=200)  # idempotent

    # Re-using the upload URL afterwards cannot alter the confirmed object.
    put(world, user, upload["asset_id"], b"<script>", "image/png")
    storage = world.resources.storage
    assert storage.objects[f"assets/{user.id}/{upload['asset_id']}.png"][0] == PNG  # type: ignore[attr-defined]

    kit = await world.brand_kit(user)
    brand_path = f"/brands/{kit['brand']['id']}"
    await world.call("PATCH", brand_path, user, status=200, json={"logo_asset_id": asset["id"]})
    listed = (await world.call("GET", "/assets?kind=logo", user)).json()["items"]
    assert [a["id"] for a in listed] == [asset["id"]]
    assert (await world.call("GET", "/assets?kind=product", user)).json()["items"] == []

    await world.call("DELETE", path, user, status=204)
    assert (await world.call("GET", brand_path, user)).json()["logo_asset_id"] is None
    assert f"assets/{user.id}/{upload['asset_id']}.png" not in storage.objects  # type: ignore[attr-defined]


async def test_product_images_must_be_confirmed_product_assets(world: World) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    product = f"/brands/{kit['brand']['id']}/products/{kit['product']['id']}"
    upload = await request_upload(world, user, PNG, kind="product")
    body = {"image_asset_ids": [upload["asset_id"]]}
    await world.call("PATCH", product, user, status=422, json=body)
    put(world, user, upload["asset_id"], PNG, "image/png")
    await world.call("POST", f"/assets/{upload['asset_id']}/confirm", user, status=200)
    await world.call("PATCH", product, user, status=200, json=body)
    await world.call(
        "PATCH",
        f"/brands/{kit['brand']['id']}",
        user,
        status=422,
        json={"logo_asset_id": upload["asset_id"]},
    )
    await world.call("DELETE", f"/assets/{upload['asset_id']}", user, status=204)
    assert (await world.call("GET", product, user)).json()["image_asset_ids"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "logo", "mime": "image/gif", "size": 10},
        {"kind": "export", "mime": "image/png", "size": 10},
        {"kind": "logo", "mime": "image/png", "size": 10 * 1024 * 1024 + 1},
        {"kind": "logo", "mime": "image/png", "size": 0},
    ],
)
async def test_upload_request_validation(world: World, body: dict[str, Any]) -> None:
    user = await world.user()
    await world.call("POST", "/assets/upload-url", user, status=422, json=body)


async def test_unverified_user_cannot_upload(world: World) -> None:
    user = await world.user(verified=False)
    await world.call(
        "POST",
        "/assets/upload-url",
        user,
        status=403,
        json={"kind": "logo", "mime": "image/png", "size": 5},
    )


@pytest.mark.parametrize(
    ("uploaded", "content_type"),
    [
        (PNG + b"extra", "image/png"),  # size differs
        (PNG, "image/jpeg"),  # declared type differs
        (b"MZ" + b"x" * (len(PNG) - 2), "image/png"),  # contents differ
    ],
)
async def test_confirm_rejects_mismatches_and_removes_object(
    world: World, uploaded: bytes, content_type: str
) -> None:
    user = await world.user()
    upload = await request_upload(world, user, PNG)
    put(world, user, upload["asset_id"], uploaded, content_type)
    await world.call("POST", f"/assets/{upload['asset_id']}/confirm", user, status=422)
    assert world.resources.storage.objects == {}  # type: ignore[attr-defined]


async def test_svg_is_sanitised(world: World) -> None:
    user = await world.user()
    upload = await request_upload(world, user, SVG, "image/svg+xml")
    put(world, user, upload["asset_id"], SVG, "image/svg+xml")
    await world.call("POST", f"/assets/{upload['asset_id']}/confirm", user, status=200)
    stored = world.resources.storage.objects[f"assets/{user.id}/{upload['asset_id']}.svg"][0]  # type: ignore[attr-defined]
    for forbidden in (b"script", b"onload", b"evil.test"):
        assert forbidden not in stored
    assert b"circle" in stored


async def test_malicious_svg_is_rejected(world: World) -> None:
    user = await world.user()
    bomb = b'<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg>&a;</svg>'
    upload = await request_upload(world, user, bomb, "image/svg+xml")
    put(world, user, upload["asset_id"], bomb, "image/svg+xml")
    await world.call("POST", f"/assets/{upload['asset_id']}/confirm", user, status=422)
