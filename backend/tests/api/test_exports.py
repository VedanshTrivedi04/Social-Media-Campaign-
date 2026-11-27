"""Every export is opened and checked with a real parser."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from zoneinfo import ZoneInfo

from ics import Calendar
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AuditLog
from app.services import exports as exports_service
from tests.conftest import Account, World


async def setup(world: World) -> tuple[Account, dict[str, object], str]:
    user = await world.user()
    result = await world.generated(user)
    return user, result, f"/campaigns/{result['campaign']['id']}/export"


async def test_csv(world: World) -> None:
    user, result, path = await setup(world)
    post_id = result["posts"][0]["id"]  # type: ignore[index]
    await world.call(
        "PATCH", f"/posts/{post_id}", user, status=200, json={"topic": '=HYPERLINK("evil")'}
    )

    response = await world.call("GET", f"{path}?format=csv", user, status=200)

    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].endswith('.csv"')
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 15
    assert list(rows[0]) == [
        "day", "date", "time", "platform", "format", "pillar", "stage", "topic", "hook",
        "caption", "CTA", "hashtags", "status", "score",
    ]  # fmt: skip
    assert rows[0]["topic"] == '\'=HYPERLINK("evil")'  # neutralised formula
    assert rows[0]["caption"] and rows[0]["CTA"] and rows[0]["score"]


async def test_xlsx(world: World) -> None:
    user, result, path = await setup(world)
    post_id = result["posts"][0]["id"]  # type: ignore[index]
    await world.call("PATCH", f"/posts/{post_id}", user, status=200, json={"hook": "=1+1"})

    response = await world.call("GET", f"{path}?format=xlsx", user, status=200)

    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames == ["Calendar", "Strategy"]
    sheet = workbook["Calendar"]
    assert sheet.max_row == 16 and sheet.freeze_panes == "A2"
    assert sheet["A1"].font.bold and sheet["A1"].fill.fgColor.rgb.endswith("0F766E")
    assert sheet.column_dimensions["J"].width == 60
    assert (sheet["I2"].value, sheet["I2"].data_type) == ("=1+1", "s")
    labels = [row[0].value for row in workbook["Strategy"].iter_rows(min_row=2)]
    assert "Big idea" in labels


async def test_pdf(world: World) -> None:
    user, _, path = await setup(world)
    response = await world.call("GET", f"{path}?format=pdf", user, status=200)
    assert response.content.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(response.content))
    assert len(reader.pages) >= 18  # cover, strategy, calendar and 15 post pages
    text = "".join(page.extract_text() for page in reader.pages)
    for expected in ("Strategy", "Content calendar", "Day 1:", "Day 15:", "Creative brief"):
        assert expected in text


async def test_ics(world: World) -> None:
    user, result, path = await setup(world)
    response = await world.call("GET", f"{path}?format=ics", user, status=200)
    assert response.headers["content-type"].startswith("text/calendar")
    events = sorted(Calendar(response.text).events, key=lambda e: e.begin)
    assert len(events) == 15
    first = result["posts"][0]  # type: ignore[index]
    expected = datetime.fromisoformat(f"{first['post_date']}T{first['post_time']}").replace(
        tzinfo=ZoneInfo("Asia/Kolkata")
    )
    assert events[0].begin.datetime == expected
    assert len({e.uid for e in events}) == 15


async def test_slow_pdf_becomes_a_job(world: World, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    user, _, path = await setup(world)
    world.resources.settings.pdf_sync_timeout_sec = 0.01
    render, mime = exports_service.FORMATS["pdf"]

    def slow(data):  # type: ignore[no-untyped-def]
        import time

        time.sleep(0.2)
        return render(data)

    monkeypatch.setitem(exports_service.FORMATS, "pdf", (slow, mime))

    response = await world.call("GET", f"{path}?format=pdf", user, status=202)

    job_id = response.json()["job_id"]
    await world.run_jobs()
    job = await world.job(user, job_id)
    assert job["status"] == "succeeded" and job["credits_cost"] == 0
    assert job["download_url"].startswith("https://storage.test/assets/")
    stored = [d for d, m in world.resources.storage.objects.values() if m == mime]  # type: ignore[attr-defined]
    assert stored and stored[0].startswith(b"%PDF-")


async def test_export_errors_and_audit(world: World) -> None:
    user = await world.user()
    campaign = await world.campaign(user)
    path = f"/campaigns/{campaign['id']}/export"
    await world.call("GET", f"{path}?format=docx", user, status=422)
    await world.call("GET", path, user, status=422)
    await world.call("GET", f"{path}?format=csv", user, status=409)

    await world.run(f"/campaigns/{campaign['id']}/generate", user)
    await world.call("GET", f"{path}?format=csv", user, status=200)
    async with world.resources.sessions() as db:
        audits = list(await db.scalars(select(AuditLog).where(AuditLog.action == "export")))
    assert [a.meta for a in audits] == [{"format": "csv"}]
