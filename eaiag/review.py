"""Owner review without a server.

GitHub Actions builds a preview of the next edition from the drafts waiting for review, and
Cloudflare Pages shows it on the `review` branch's preview address. The owner looks at it, then
approves with the "Approve drafts" workflow (a button in GitHub), naming any drafts to hold back.
Nothing reaches the public site until the owner has approved it and the next morning's
edition is published.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from . import freshness
from .checks import has_failures
from .db import get_engine
from .models import Brief
from .publish import PublishError, edition_kind, publish_edition
from .workflow import WorkflowError, approve, sign_off_specialist

WAITING = ("pending", "changes")
NOINDEX = "User-agent: *\nDisallow: /\n"


def parse_ids(text: str | None) -> set[int]:
    return {int(p) for p in (text or "").replace(" ", ",").split(",") if p.strip().isdigit()}


def waiting(session: Session) -> list[Brief]:
    return list(session.scalars(select(Brief).where(Brief.status.in_(WAITING)).order_by(Brief.id)))


def blocker(brief: Brief, now: datetime | None = None) -> str:
    if why := freshness.brief_problem(brief, now or datetime.now(timezone.utc)):
        return why
    if has_failures(brief.checks or []):
        return "an automated check failed"
    if brief.needs_specialist and not brief.specialist_signed_by:
        return "needs specialist sign-off"
    return ""


def next_morning(now: datetime) -> datetime:
    """The next 07:00 EAT (04:00 UTC) publishing time, so the preview shows what would go out then."""
    slot = now.astimezone(timezone.utc).replace(hour=4, minute=0, second=0, microsecond=0)
    return slot if now <= slot else slot + timedelta(days=1)


def build_preview(url: str, out_dir: Path, site_url: str, kind: str | None = None,
                  now: datetime | None = None) -> int:
    """Build the site as it would look if every waiting draft were approved. The database is not changed."""
    now = next_morning(now or datetime.now(timezone.utc))
    session = sessionmaker(get_engine(url), expire_on_commit=False)()
    try:
        drafts = waiting(session)
        rows = []
        for b in drafts:
            why = blocker(b, now)
            if not why:
                b.status, b.approved_by, b.approved_at = "approved", "preview", now
            rows.append((b.id, b.headline or "", why))
        session.flush()
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            publish_edition(session, out_dir, site_url, kind=kind or edition_kind(now), now=now, actor="preview",
                            limit=max(len(drafts) + 50, 50))  # show every draft, not just the first eight
        except PublishError:
            from .publish import build_site
            build_site(session, out_dir, site_url, now)
        (out_dir / "robots.txt").write_text(NOINDEX, encoding="utf-8", newline="")
        (out_dir / "_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow\n", encoding="utf-8", newline="")
        items = "".join(
            f"<tr><td>{i}</td><td>{html.escape(h) if w else f'<a href=/brief/{i}.html>{html.escape(h)}</a>'}</td>"
            f"<td>{html.escape(w) or 'ready'}</td></tr>" for i, h, w in rows)
        (out_dir / "review.html").write_text(
            "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<meta name=robots content=noindex><title>Drafts waiting</title>"
            "<style>body{font:17px/1.5 system-ui,sans-serif;margin:20px;max-width:900px}td,th{padding:8px;"
            "text-align:left;vertical-align:top;border-top:1px solid #ccc}</style>"
            "<h1>Drafts waiting for your approval</h1><p>The rest of this preview shows the site with every ready "
            "draft approved. To approve, run the Approve drafts workflow in GitHub and list any numbers to hold back."
            f"</p><table><tr><th>No.</th><th>Headline</th><th>Status</th></tr>{items}</table>",
            encoding="utf-8", newline="")
        return len(rows)
    finally:
        session.rollback()
        session.close()


@dataclass
class ApproveResult:
    approved: list[int] = field(default_factory=list)
    held: list[tuple[int, str]] = field(default_factory=list)


def approve_waiting(session: Session, owner: str, hold: set[int] = frozenset(),
                    signed_off: set[int] = frozenset(), now: datetime | None = None) -> ApproveResult:
    result = ApproveResult()
    for b in waiting(session):
        if b.id in hold:
            result.held.append((b.id, "held by the owner"))
            continue
        if b.id in signed_off and b.needs_specialist and not b.specialist_signed_by:
            sign_off_specialist(session, b, owner)
        try:
            approve(session, b, owner, "Approved by the owner after reviewing the preview.", now)
            result.approved.append(b.id)
        except WorkflowError as exc:
            result.held.append((b.id, str(exc)))
    return result
