"""One calendar event per post at its date and time in Asia/Kolkata."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ics import Calendar, Event

from app.exports.data import ExportData, clean_text

IST = ZoneInfo("Asia/Kolkata")
EVENT_MINUTES = 30


def render_ics(data: ExportData) -> bytes:
    calendar = Calendar(creator="-//AI Marketing Campaign Planner//EN")
    for post in data.posts:
        start = datetime.combine(post.date, post.time, tzinfo=IST)
        description = f"{post.hook}\n\n{post.caption}\n\n{' '.join(post.hashtags)}".strip()
        calendar.events.add(
            Event(
                name=clean_text(f"[{post.platform}] {post.topic}"),
                begin=start,
                duration=timedelta(minutes=EVENT_MINUTES),
                description=clean_text(description),
                uid=f"{post.post_id}@campaign-planner",
            )
        )
    document: str = calendar.serialize()
    return document.encode("utf-8")
