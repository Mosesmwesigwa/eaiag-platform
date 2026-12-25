"""Advertising: labelled sponsor slots, tracked links, dynamic QR codes and aggregated reports.

Every ad is shown as "Sponsored" with the advertiser's name. An editor creates and switches on
each ad in the newsroom. Links and QR codes go through EAIAG's own /go/<code> address, so the
advertiser's destination can change without reprinting a QR code, and every click or scan is
counted. Reports are totals by day and channel: nothing about the reader is stored.
"""

from __future__ import annotations

import secrets
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import taxonomy
from .db import audit
from .models import Ad, AdClick

SLOTS = {"home": "Home page and story pages", "sector": "Sector page", "opportunities": "Opportunities page", "newsletter": "Newsletter"}
PACKAGES = {"single": ("Single edition", 50), "monthly": ("Monthly placement", 150), "sector": ("Sector partnership", 300)}
CHANNELS = ("web", "qr", "email", "social")


class AdError(ValueError):
    pass


def _url(url: str) -> str:
    url = (url or "").strip()
    if not url.startswith(("https://", "http://")):
        raise AdError("The advertiser link must start with https://")
    return url[:500]


def create(session: Session, editor: str, advertiser: str, title: str, url: str, text: str = "",
           slot: str = "home", sector: str = "", package: str = "single", starts: str = "", ends: str = "") -> Ad:
    advertiser, title = " ".join(advertiser.split())[:120], " ".join(title.split())[:120]
    if not advertiser or not title:
        raise AdError("Give the advertiser and a title")
    if slot not in SLOTS:
        raise AdError("Unknown slot")
    if slot == "sector" and sector not in taxonomy.SECTORS:
        raise AdError("Choose the sector for a sector page ad")
    name, price = PACKAGES.get(package, PACKAGES["single"])
    ad = Ad(code=secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")[:8], advertiser=advertiser, title=title,
            text=" ".join(text.split())[:300], url=_url(url), slot=slot, sector=sector if slot == "sector" else "",
            package=name, price_usd=price, starts=date.fromisoformat(starts) if starts else None,
            ends=date.fromisoformat(ends) if ends else None, created_by=editor)
    session.add(ad)
    session.flush()
    audit(session, editor, "ad_create", f"ad {ad.id}")
    return ad


def set_status(session: Session, ad: Ad, editor: str, status: str) -> None:
    if status not in ("live", "paused", "ended"):
        raise AdError("Unknown status")
    ad.status = status
    audit(session, editor, f"ad_{status}", f"ad {ad.id}")


def change_url(session: Session, ad: Ad, editor: str, url: str) -> None:
    ad.url = _url(url)
    audit(session, editor, "ad_url", f"ad {ad.id}")


def running(session: Session, today: date) -> list[Ad]:
    ads = session.scalars(select(Ad).where(Ad.status == "live").order_by(Ad.id)).all()
    return [a for a in ads if (a.starts is None or a.starts <= today) and (a.ends is None or a.ends >= today)]


def placements(ads: list[Ad]) -> dict[str, Ad]:
    """One ad per slot: home, opportunities, newsletter and sector:<key>. The first booked wins."""
    out: dict[str, Ad] = {}
    for a in ads:
        out.setdefault(f"sector:{a.sector}" if a.slot == "sector" else a.slot, a)
    return out


def go_url(public_url: str, ad: Ad, via: str = "web") -> str:
    return f"{public_url.rstrip('/')}/go/{ad.code}" + ("" if via == "web" else f"?v={via}")


def qr_svg(public_url: str, ad: Ad) -> str:
    import segno

    return segno.make(go_url(public_url, ad, "qr"), error="m").svg_inline(scale=6, dark="#1d1d1b", light="#ffffff")


def record_click(session: Session, code: str, via: str = "web", now: datetime | None = None) -> Ad | None:
    ad = session.scalar(select(Ad).where(Ad.code == code))
    if ad is None or ad.status not in ("live", "paused", "ended"):
        return None
    session.add(AdClick(ad_id=ad.id, via=via if via in CHANNELS else "web", at=now or datetime.now(timezone.utc)))
    return ad


def report(session: Session, ad: Ad, days: int = 30, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    clicks = session.scalars(select(AdClick).where(AdClick.ad_id == ad.id)).all()
    recent = [c for c in clicks if (c.at if c.at.tzinfo else c.at.replace(tzinfo=timezone.utc)) >= now - timedelta(days=days)]
    by_day = Counter(c.at.date().isoformat() for c in recent)
    return {"total": len(clicks), "recent": len(recent), "by_channel": dict(Counter(c.via for c in clicks)),
            "by_day": sorted(by_day.items())}
