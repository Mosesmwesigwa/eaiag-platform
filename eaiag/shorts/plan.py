"""EAIAG Shorts: the daily plan and the script for each short video.

Shorts are cut only from briefs an editor has already approved and published. Every
line on screen comes from the published brief (headline, summary, deadline, sources),
so nothing new is written, no figures are invented and no AI credits are spent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import taxonomy
from ..models import Brief

EAT = ZoneInfo("Africa/Nairobi")

# Seconds of video for each format.
FORMATS = {"flash": 15, "headline": 30, "market": 60, "opportunity": 90}
ASPECTS = {"9x16": (1080, 1920), "1x1": (1080, 1080), "16x9": (1920, 1080)}


@dataclass(frozen=True)
class Slot:
    at: time  # East Africa Time
    segment: str
    fmt: str
    picks: str  # which briefs: top | opportunity | sector | global | closing | recap
    count: int = 1


# Seven shorts a day, every day (owner, Dec 2026: daily posting, high volume).
DAILY_SLOTS = [
    Slot(time(7, 30), "EAIAG in 60", "market", "top", 3),
    Slot(time(10, 0), "The Deal Window", "opportunity", "opportunity", 1),
    Slot(time(12, 30), "Flash", "flash", "top", 1),
    Slot(time(15, 0), "Sector Spotlight", "headline", "sector", 1),
    Slot(time(17, 30), "Global Markets", "headline", "global", 1),
    Slot(time(19, 0), "Closing Soon", "flash", "closing", 1),
    Slot(time(21, 0), "The Day in 60", "market", "recap", 3),
]

# Sector Spotlight rotates through the sectors by day of the year, so every sector gets airtime.
SECTOR_ORDER = list(taxonomy.SECTORS)


@dataclass
class Scene:
    kind: str  # title | point | deadline | source | end
    text: str
    sub: str = ""
    seconds: float = 3.0


@dataclass
class ShortPlan:
    day: date
    slot: Slot
    briefs: list[Brief]
    scenes: list[Scene] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.day.isoformat()}-{self.slot.at.strftime('%H%M')}"

    @property
    def starts_at(self) -> datetime:
        return datetime.combine(self.day, self.slot.at, EAT).astimezone(timezone.utc)

    @property
    def sector(self) -> str:
        return (self.briefs[0].sectors or ["business"])[0] if self.briefs else "business"


_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'])")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(" ".join((text or "").split())) if s.strip()]


def _clip(text: str, words: int) -> str:
    parts = text.split()
    return text if len(parts) <= words else " ".join(parts[:words]).rstrip(",;:") + "…"


def _publishers(brief: Brief) -> str:
    names = []
    for s in brief.sources or []:
        name = (s.get("publisher") or s.get("title") or "").strip()
        if name and name not in names:
            names.append(name)
    return ", ".join(names[:2]) or "the original publisher"


def _where(brief: Brief) -> str:
    return ", ".join(brief.countries[:2]) if brief.countries else (brief.region or "")


def build_scenes(plan: ShortPlan) -> list[Scene]:
    """Turn published briefs into timed scenes that fill the format's length exactly."""
    total = FORMATS[plan.slot.fmt]
    scenes: list[Scene] = []
    for brief in plan.briefs:
        tag = " · ".join(p for p in [taxonomy.sector_label(brief.sectors[0]) if brief.sectors else "", _where(brief)] if p)
        scenes.append(Scene("title", _clip(brief.headline, 16), tag))
        points = sentences(brief.summary)[: (1 if plan.slot.fmt == "flash" else 2 if len(plan.briefs) > 1 else 3)]
        scenes += [Scene("point", _clip(p, 24)) for p in points]
        if brief.deadline:
            note = brief.deadline_note or "Check the official notice for the time and how to apply."
            scenes.append(Scene("deadline", f"Closes {brief.deadline.strftime('%d %B %Y')}", _clip(note, 18)))
        scenes.append(Scene("source", f"Source: {_publishers(brief)}",
                            "Reported. Summary by EAIAG. The facts are the original publisher's."))
    scenes.append(Scene("end", "Read the full brief at eaiag.com", "Free business intelligence for Africa and the world"))
    # Share the time: titles and points get more, source and end cards stay short.
    weights = {"title": 1.3, "point": 1.6, "deadline": 1.3, "source": 0.8, "end": 0.9}
    scale = total / sum(weights[s.kind] for s in scenes)
    for s in scenes:
        s.seconds = round(weights[s.kind] * scale, 2)
    scenes[-1].seconds = round(total - sum(s.seconds for s in scenes[:-1]), 2)
    return scenes


def _published(session: Session, since: datetime) -> list[Brief]:
    return session.scalars(select(Brief).where(Brief.status == "published", Brief.approved_at >= since)
                           .order_by(Brief.approved_at.desc())).all()


def _pick(slot: Slot, day: date, pool: list[Brief], used: set[int]) -> list[Brief]:
    fresh = [b for b in pool if b.id not in used] or pool
    if slot.picks == "opportunity":
        fresh = [b for b in fresh if b.stage in ("announced", "financing", "tender_open") or b.deadline]
    elif slot.picks == "closing":
        fresh = sorted([b for b in fresh if b.deadline and b.deadline >= day], key=lambda b: b.deadline)
    elif slot.picks == "global":
        fresh = [b for b in fresh if b.region == taxonomy.GLOBAL] or [b for b in fresh if not b.countries]
    elif slot.picks == "sector":
        offset = day.timetuple().tm_yday
        for i in range(len(SECTOR_ORDER)):
            key = SECTOR_ORDER[(offset + i) % len(SECTOR_ORDER)]
            match = [b for b in fresh if key in b.sectors]
            if match:
                fresh = match
                break
    elif slot.picks == "recap":
        fresh = [b for b in pool if b.id in used] or fresh
    return fresh[: slot.count]


def plan_day(session: Session, day: date, lookback_days: int = 7) -> list[ShortPlan]:
    """The day's shorts. A slot with no suitable published brief is left out, never padded."""
    since = datetime.combine(day - timedelta(days=lookback_days), time(0), EAT).astimezone(timezone.utc)
    pool = _published(session, since)
    used: set[int] = set()
    plans = []
    for slot in DAILY_SLOTS:
        picked = _pick(slot, day, pool, used)
        if not picked:
            continue
        if slot.picks != "recap":
            used.update(b.id for b in picked)
        plan = ShortPlan(day, slot, picked)
        plan.scenes = build_scenes(plan)
        plans.append(plan)
    return plans
