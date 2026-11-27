"""Major Indian festivals and marketing occasions for 2026-2027.

Lunar and moon-sighted dates differ between regional calendars and are marked
`approximate`; they can move by a day. Review this table before each year.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Festival:
    date: date
    name: str
    approximate: bool = False


_FIXED = (
    (1, 1, "New Year's Day"),
    (1, 26, "Republic Day"),
    (2, 14, "Valentine's Day"),
    (3, 8, "International Women's Day"),
    (4, 14, "Baisakhi and Ambedkar Jayanti"),
    (8, 15, "Independence Day"),
    (9, 5, "Teachers' Day"),
    (10, 2, "Gandhi Jayanti"),
    (11, 14, "Children's Day"),
    (12, 25, "Christmas"),
    (12, 31, "New Year's Eve"),
)

# (year, month, day, name, approximate)
_MOVABLE = (
    (2026, 1, 14, "Makar Sankranti and Pongal", False),
    (2026, 1, 23, "Vasant Panchami", True),
    (2026, 2, 15, "Maha Shivaratri", True),
    (2026, 3, 4, "Holi", True),
    (2026, 3, 19, "Gudi Padwa, Ugadi and Chaitra Navratri", True),
    (2026, 3, 21, "Eid al-Fitr", True),
    (2026, 3, 26, "Ram Navami", True),
    (2026, 4, 19, "Akshaya Tritiya", True),
    (2026, 5, 10, "Mother's Day", False),
    (2026, 5, 28, "Eid al-Adha", True),
    (2026, 6, 21, "Father's Day", False),
    (2026, 8, 2, "Friendship Day", False),
    (2026, 8, 26, "Onam", True),
    (2026, 8, 28, "Raksha Bandhan", True),
    (2026, 9, 4, "Janmashtami", True),
    (2026, 9, 14, "Ganesh Chaturthi", True),
    (2026, 10, 11, "Sharad Navratri begins", True),
    (2026, 10, 20, "Dussehra", True),
    (2026, 10, 29, "Karwa Chauth", True),
    (2026, 11, 6, "Dhanteras", True),
    (2026, 11, 8, "Diwali", True),
    (2026, 11, 11, "Bhai Dooj", True),
    (2026, 11, 15, "Chhath Puja", True),
    (2026, 11, 24, "Guru Nanak Jayanti", True),
    (2027, 1, 15, "Makar Sankranti and Pongal", True),
    (2027, 2, 11, "Vasant Panchami", True),
    (2027, 3, 6, "Maha Shivaratri", True),
    (2027, 3, 10, "Eid al-Fitr", True),
    (2027, 3, 22, "Holi", True),
    (2027, 4, 7, "Gudi Padwa, Ugadi and Chaitra Navratri", True),
    (2027, 4, 15, "Ram Navami", True),
    (2027, 5, 9, "Akshaya Tritiya", True),
    (2027, 5, 9, "Mother's Day", False),
    (2027, 5, 17, "Eid al-Adha", True),
    (2027, 6, 20, "Father's Day", False),
    (2027, 8, 1, "Friendship Day", False),
    (2027, 8, 17, "Raksha Bandhan", True),
    (2027, 8, 25, "Janmashtami", True),
    (2027, 9, 4, "Ganesh Chaturthi", True),
    (2027, 9, 12, "Onam", True),
    (2027, 9, 30, "Sharad Navratri begins", True),
    (2027, 10, 9, "Dussehra", True),
    (2027, 10, 18, "Karwa Chauth", True),
    (2027, 10, 27, "Dhanteras", True),
    (2027, 10, 29, "Diwali", True),
    (2027, 10, 31, "Bhai Dooj", True),
    (2027, 11, 4, "Chhath Puja", True),
    (2027, 11, 14, "Guru Nanak Jayanti", True),
)

FESTIVALS: tuple[Festival, ...] = tuple(
    sorted(
        [Festival(date(y, m, d), name) for y in (2026, 2027) for m, d, name in _FIXED]
        + [Festival(date(y, m, d), name, approx) for y, m, d, name, approx in _MOVABLE],
        key=lambda f: (f.date, f.name),
    )
)


def festivals_between(start: date, end: date) -> list[Festival]:
    return [f for f in FESTIVALS if start <= f.date <= end]


def festivals_for_campaign(start: date, duration_days: int) -> list[tuple[int, Festival]]:
    """`(day_number, festival)` pairs falling inside the campaign."""
    end = start + timedelta(days=duration_days - 1)
    return [((f.date - start).days + 1, f) for f in festivals_between(start, end)]
