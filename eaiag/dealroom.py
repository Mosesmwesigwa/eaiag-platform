"""Events calendar, deal room with consent-based introductions, and the diaspora corner.

Deal room: an editor lists a project for a verified company (see contributors.py). The public page
shows the project but never the company's contact details. Anyone can ask for an introduction.
An editor asks the company; only when the company agrees does EAIAG email both sides each other's
details. If the company says no, the requester is told politely and nothing is shared.
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import taxonomy
from .db import audit
from .mailer import Mail
from .models import Brief, Contributor, DealListing, Event, IntroRequest
from .newsletter import SignupError, normalise_email

DIASPORA_WORDS = re.compile(r"(?<!\w)(diaspora|remittances?|returnees?|non-resident|overseas investors?|diaspora bonds?)(?!\w)", re.I)


class DealError(ValueError):
    pass


def _clean(text: str, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _http(url: str) -> str:
    url = (url or "").strip()
    if not url.startswith(("https://", "http://")):
        raise DealError("Links must start with https://")
    return url[:500]


def slug(country: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", country.lower().replace("'", "").replace("ô", "o").replace("é", "e").replace("ã", "a")).strip("-")


def african_countries() -> list[str]:
    return sorted(c for c in taxonomy.COUNTRIES if c not in taxonomy.ALIASES)


def is_diaspora(brief: Brief) -> bool:
    return bool(DIASPORA_WORDS.search(f"{brief.headline} {brief.summary} {brief.reported_fact} {brief.claim}"))


# Events ---------------------------------------------------------------------------------------

def add_event(session: Session, editor: str, title: str, starts: str, url: str, organiser: str = "", ends: str = "",
              city: str = "", country: str = "", online: bool = False, sectors: list[str] | None = None,
              diaspora: bool = False) -> Event:
    title = _clean(title, 200)
    if not title or not starts:
        raise DealError("Give the event name and start date")
    start = date.fromisoformat(starts)
    end = date.fromisoformat(ends) if ends else None
    if end and end < start:
        raise DealError("The end date is before the start date")
    ev = Event(title=title, organiser=_clean(organiser, 160), starts=start, ends=end, city=_clean(city, 100),
               country=country if country in taxonomy.COUNTRIES else _clean(country, 60), online=online, url=_http(url),
               sectors=[s for s in sectors or [] if s in taxonomy.SECTORS], diaspora=diaspora, added_by=editor)
    session.add(ev)
    session.flush()
    audit(session, editor, "event_add", f"event {ev.id}")
    return ev


def upcoming_events(session: Session, today: date) -> list[Event]:
    events = session.scalars(select(Event).where(Event.status == "published").order_by(Event.starts)).all()
    return [e for e in events if (e.ends or e.starts) >= today]


def ics(events: list[Event], site_url: str, now: datetime) -> str:
    """An iCalendar feed readers can subscribe to in any calendar app."""
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    host = re.sub(r"^https?://", "", site_url).split("/")[0] or "eaiag"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//EAIAG//Events//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:EAIAG events"]
    for e in events:
        end = (e.ends or e.starts).toordinal() + 1
        where = "Online" if e.online else ", ".join(p for p in [e.city, e.country] if p)
        lines += ["BEGIN:VEVENT", f"UID:event-{e.id}@{host}", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{e.starts.strftime('%Y%m%d')}",
                  f"DTEND;VALUE=DATE:{date.fromordinal(end).strftime('%Y%m%d')}",
                  f"SUMMARY:{esc(e.title)}", f"LOCATION:{esc(where)}", f"URL:{e.url}",
                  f"DESCRIPTION:{esc((e.organiser + '. ' if e.organiser else '') + 'Confirm details on the organiser page.')}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


# Deal room ------------------------------------------------------------------------------------

def add_listing(session: Session, editor: str, contributor_id: int, title: str, summary: str, sector: str = "",
                country: str = "", seeking: str = "", size: str = "", diaspora: bool = False) -> DealListing:
    owner = session.get(Contributor, contributor_id)
    if owner is None or owner.status != "verified":
        raise DealError("Deal room listings are only for verified contributors or companies")
    title, summary = _clean(title, 200), str(summary or "").strip()[:3000]
    if not title or len(summary.split()) < 10:
        raise DealError("Give a title and a summary of at least 10 words")
    listing = DealListing(contributor_id=owner.id, title=title, summary=summary,
                          sector=sector if sector in taxonomy.SECTORS else "",
                          country=country if country in taxonomy.COUNTRIES else "", seeking=_clean(seeking, 160),
                          size=_clean(size, 80), diaspora=diaspora, added_by=editor)
    session.add(listing)
    session.flush()
    audit(session, editor, "deal_add", f"listing {listing.id}")
    return listing


def set_listing_status(session: Session, listing: DealListing, editor: str, status: str) -> None:
    if status not in ("draft", "live", "closed"):
        raise DealError("Unknown status")
    listing.status = status
    audit(session, editor, f"deal_{status}", f"listing {listing.id}")


def live_listings(session: Session) -> list[DealListing]:
    # A company that is suspended drops out of the deal room at the next build.
    return list(session.scalars(select(DealListing).join(Contributor, Contributor.id == DealListing.contributor_id)
                                .where(DealListing.status == "live", Contributor.status == "verified")
                                .order_by(DealListing.created_at.desc())))


def request_intro(session: Session, listing_id: int, name: str, email: str, organisation: str, message: str) -> IntroRequest:
    listing = session.get(DealListing, listing_id)
    if listing is None or listing.status != "live":
        raise DealError("This listing is not open for introductions")
    name = _clean(name, 120)
    if not name:
        raise DealError("Please give your name")
    try:
        address = normalise_email(email)
    except SignupError as exc:
        raise DealError(str(exc)) from exc
    req = IntroRequest(listing_id=listing.id, name=name, email=address, organisation=_clean(organisation, 160),
                       message=str(message or "").strip()[:2000])
    session.add(req)
    session.flush()
    audit(session, "public", "intro_request", f"request {req.id} for listing {listing.id}")
    return req


def _html(text: str) -> str:
    return '<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.6;color:#1d1d1b">' + \
        html.escape(text).replace("\n", "<br>") + "</div>"


def decide_intro(session: Session, req: IntroRequest, editor: str, company_agreed: bool, mailer) -> list[Mail]:
    """Record the company's answer. Only a yes shares contact details, by email to both sides."""
    if req.status != "pending":
        raise DealError("This request has already been answered")
    listing = session.get(DealListing, req.listing_id)
    owner = session.get(Contributor, listing.contributor_id)
    req.status = "introduced" if company_agreed else "declined"
    req.decided_by, req.decided_at = editor, datetime.now(timezone.utc)
    requester = req.name + (f" ({req.organisation})" if req.organisation else "")
    company = owner.name + (f" ({owner.organisation})" if owner.organisation else "")
    if company_agreed:
        body = (f"Hello,\n\nBoth of you have agreed to be introduced about \"{listing.title}\" in the EAIAG deal room.\n\n"
                f"{requester}: {req.email}\n{company}: {owner.email}\n\nMessage from {req.name}:\n{req.message or '(none)'}\n\n"
                "EAIAG makes introductions only. It does not advise on, check or take part in any deal. "
                "Do your own checks before you agree anything.\n\nEAIAG deal room")
        mails = [Mail(to, f"EAIAG introduction: {listing.title}"[:150], _html(body), body, {}, tags=["intro"]) for to in (req.email, owner.email)]
    else:
        body = (f"Hello {req.name},\n\nThank you for your interest in \"{listing.title}\". The company has decided not to "
                "take this further, so no details have been shared.\n\nEAIAG deal room")
        mails = [Mail(req.email, f"EAIAG deal room: {listing.title}"[:150], _html(body), body, {}, tags=["intro"])]
    for m in mails:
        mailer.send(m)
    audit(session, editor, f"intro_{req.status}", f"request {req.id}")
    return mails
