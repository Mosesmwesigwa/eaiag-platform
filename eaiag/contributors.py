"""Registered contributors and company submissions.

1. Someone applies at /contribute with their name, email and organisation, and accepts the
   contributor terms.
2. An editor checks their identity (for example a call to a known number, a company register
   entry or an official email domain) and marks them verified in the newsroom, noting how.
3. The newsroom shows a private submission link. Submissions go into the normal review queue
   with the label set automatically: Registered contributor, or Company or sponsored. Editors
   still approve everything, and the usual checks and specialist sign-off apply.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import taxonomy
from .checks import run_checks
from .db import audit
from .models import Brief, Contributor
from .newsletter import SignupError, normalise_email

TERMS_VERSION = "2026-12"
KINDS = {"contributor": "Registered contributor", "company": "Company writing about its own business"}


class ContributorError(ValueError):
    pass


def _clean(text: str, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _https(url: str) -> str:
    url = (url or "").strip()
    if url and not url.startswith(("https://", "http://")):
        raise ContributorError("Links must start with https://")
    return url[:300]


def apply(session: Session, kind: str, name: str, email: str, organisation: str, website: str,
          about: str, accepted_terms: bool) -> Contributor:
    if kind not in KINDS:
        raise ContributorError("Choose contributor or company")
    if not accepted_terms:
        raise ContributorError("Please accept the contributor terms to apply")
    name = _clean(name, 120)
    if not name:
        raise ContributorError("Please give your full name")
    try:
        address = normalise_email(email)
    except SignupError as exc:
        raise ContributorError(str(exc)) from exc
    if kind == "company" and not _clean(organisation, 160):
        raise ContributorError("Please give the company name")
    existing = session.scalar(select(Contributor).where(Contributor.email == address))
    if existing:
        return existing  # no duplicate applications; an editor follows up either way
    person = Contributor(kind=kind, name=name, email=address, organisation=_clean(organisation, 160),
                         website=_https(website), about=str(about or "").strip()[:2000],
                         terms_version=TERMS_VERSION, terms_accepted_at=datetime.now(timezone.utc))
    session.add(person)
    session.flush()
    audit(session, "public", "contributor_apply", f"contributor {person.id}")
    return person


def verify(session: Session, person: Contributor, editor: str, how: str) -> None:
    how = _clean(how, 300)
    if not how:
        raise ContributorError("Note how you checked their identity")
    person.status, person.verified_by, person.verified_how = "verified", editor, how
    person.verified_at = datetime.now(timezone.utc)
    audit(session, editor, "contributor_verify", f"contributor {person.id}")


def set_status(session: Session, person: Contributor, editor: str, status: str) -> None:
    if status not in ("declined", "suspended", "pending"):
        raise ContributorError("Unknown status")
    person.status = status
    audit(session, editor, f"contributor_{status}", f"contributor {person.id}")


def submit_token(secret: str, person: Contributor) -> str:
    return hmac.new(secret.encode(), f"submit:{person.id}:{person.email}".encode(), hashlib.sha256).hexdigest()[:40]


def submit_url(public_url: str, secret: str, person: Contributor) -> str:
    return f"{public_url.rstrip('/')}/submit?c={person.id}&t={submit_token(secret, person)}"


def from_token(session: Session, secret: str, cid: int, token: str) -> Contributor | None:
    person = session.get(Contributor, cid)
    if person is None or not hmac.compare_digest(submit_token(secret, person), token or ""):
        return None
    return person if person.status == "verified" else None


def submit(session: Session, person: Contributor, headline: str, text: str, sectors: list[str],
           countries: list[str], link: str = "", deadline: str = "", disclosure: str = "",
           today: date | None = None) -> Brief:
    """Turn a submission into a pending brief. The label follows from who submitted it."""
    if person.status != "verified":
        raise ContributorError("Only verified contributors can submit")
    headline, text = _clean(headline, 200), str(text or "").strip()[:6000]
    if not headline or len(text.split()) < 20:
        raise ContributorError("Give a headline and at least 20 words")
    link = _https(link)
    sectors = [s for s in sectors if s in taxonomy.SECTORS] or taxonomy.classify_sectors(f"{headline} {text}", 2)
    countries = [c for c in countries if c in taxonomy.COUNTRIES] or taxonomy.find_countries(f"{headline} {text}")
    label = "company" if person.kind == "company" else "contributor"
    who = person.name + (f", {person.organisation}" if person.organisation else "")
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    brief = Brief(
        headline=headline, summary=paragraphs[0][:800], reported_fact=" ".join(paragraphs[1:])[:3000],
        sectors=sectors, countries=countries, region=taxonomy.region_for(countries, f"{headline} {text}"),
        sources=[{"title": f"Submitted by {who}", "url": link, "publisher": who}],
        label=label, contributor_id=person.id, byline=who, disclosure=_clean(disclosure, 300),
        submitted_text=text, needs_specialist=taxonomy.needs_specialist(sectors, f"{headline} {text}"),
        deadline=date.fromisoformat(deadline) if deadline else None, ai_model="", claim="", analysis="",
        deadline_note="", stage="", status="pending",
    )
    session.add(brief)
    session.flush()
    brief.checks = run_checks(brief, text, today)
    audit(session, person.email, "submission", f"brief {brief.id}")
    return brief
