"""The seven-day rule (owner, Dec 2026): EAIAG shares current news, never old news.

A story is used only while its source is at most seven days old. An older tender or call is kept
while its deadline is still open. The rule applies when stories are chosen, when a draft is
approved and again when it is published, because days pass between those steps.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

MAX_AGE = timedelta(days=7)
CLOCK_SLACK = timedelta(days=1)  # time zones and date-only feeds
EAT = ZoneInfo("Africa/Nairobi")

_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_DATE = r"(\d{4})-(\d{2})-(\d{2})|(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})"
_DEADLINE = re.compile(r"\b(?:deadline|closing date|closes?|due)\b[^.;\n]{0,40}?(?:" + _DATE + ")", re.IGNORECASE)


def stated_deadline(text: str) -> date | None:
    """The first closing date written in a source's text, or None."""
    for m in _DEADLINE.finditer(text or ""):
        y, mo, d, day, month, year = m.groups()
        try:
            return date(int(y), int(mo), int(d)) if y else date(int(year), _MONTHS.index(month.lower()) + 1, int(day))
        except ValueError:
            continue
    return None


def problem(published: datetime | None, deadline: date | None, now: datetime) -> str:
    """Why a story may not be used today, or an empty string when it may."""
    if published is not None and published.tzinfo is None:  # SQLite returns naive UTC datetimes
        published = published.replace(tzinfo=timezone.utc)
    if published is not None and published > now + CLOCK_SLACK:
        return "the source is dated in the future"
    if deadline and deadline >= now.astimezone(EAT).date():
        return ""
    if published is None:
        return "the source gives no publication date"
    if now - published > MAX_AGE:
        return f"the source is older than {MAX_AGE.days} days ({published.date().isoformat()})"
    return ""


def item_problem(item, now: datetime) -> str:
    return problem(item.published_at, stated_deadline(f"{item.title}. {item.summary}"), now)


def brief_problem(brief, now: datetime) -> str:
    """Contributor submissions have no collected source, so the rule does not apply to them."""
    return problem(brief.item.published_at, brief.deadline, now) if brief.item else ""
