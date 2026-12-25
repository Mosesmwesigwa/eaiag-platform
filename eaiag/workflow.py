"""Editorial decisions. Nothing is published without an editor's approval."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import freshness, taxonomy
from .checks import has_failures, run_checks
from .db import audit
from .models import Brief


class WorkflowError(ValueError):
    pass


EDITABLE = ("headline", "summary", "reported_fact", "claim", "analysis", "deadline_note", "stage", "label")


def update_brief(session: Session, brief: Brief, editor: str, fields: dict, today: date | None = None) -> Brief:
    """Apply an editor's changes and re-run the automated checks."""
    for name in EDITABLE:
        if name in fields and fields[name] is not None:
            setattr(brief, name, str(fields[name]).strip())
    if brief.label not in taxonomy.LABELS:
        raise WorkflowError(f"Unknown label {brief.label}")
    if brief.stage and brief.stage not in taxonomy.STAGES:
        raise WorkflowError(f"Unknown stage {brief.stage}")
    if "deadline" in fields:
        brief.deadline = date.fromisoformat(fields["deadline"]) if fields["deadline"] else None
    if "sectors" in fields:
        brief.sectors = [s for s in fields["sectors"] if s in taxonomy.SECTORS]
    if "countries" in fields:
        brief.countries = [c.strip() for c in fields["countries"] if c.strip()]
        brief.region = taxonomy.region_for(brief.countries, f"{brief.headline} {brief.summary}")
    if "explore_links" in fields:
        brief.explore_links = [link for link in fields["explore_links"] if link.get("url", "").startswith("https://")]
    if brief.submitted_text:
        source_text = brief.submitted_text  # a contributor's own words are the source
    else:
        source_text = " ".join(filter(None, [brief.item.title, brief.item.summary])) if brief.item else brief.summary
    brief.checks = run_checks(brief, source_text, today)
    audit(session, editor, "edit", f"brief {brief.id}")
    return brief


def sign_off_specialist(session: Session, brief: Brief, specialist: str) -> None:
    brief.specialist_signed_by = specialist
    audit(session, specialist, "specialist_sign_off", f"brief {brief.id}")


def approve(session: Session, brief: Brief, editor: str, note: str = "", now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    if brief.status not in ("pending", "changes"):
        raise WorkflowError(f"Brief {brief.id} is {brief.status} and cannot be approved")
    if brief.needs_specialist and not brief.specialist_signed_by:
        raise WorkflowError("This brief needs specialist sign-off before approval")
    if has_failures(brief.checks):
        raise WorkflowError("Fix the failed checks before approving")
    if why := freshness.brief_problem(brief, now):
        raise WorkflowError(f"Too old to publish: {why}")
    brief.status = "approved"
    brief.approved_by = editor
    brief.approved_at = now
    brief.editor_note = note
    audit(session, editor, "approve", f"brief {brief.id}: {note}")


def request_changes(session: Session, brief: Brief, editor: str, note: str) -> None:
    if not note.strip():
        raise WorkflowError("Say what needs to change")
    brief.status = "changes"
    brief.editor_note = note
    audit(session, editor, "request_changes", f"brief {brief.id}: {note}")


def reject(session: Session, brief: Brief, editor: str, note: str = "") -> None:
    if brief.status == "published":
        raise WorkflowError("Published briefs are corrected, not rejected")
    brief.status = "rejected"
    brief.editor_note = note
    audit(session, editor, "reject", f"brief {brief.id}: {note}")


def reject_stale(session: Session, now: datetime | None = None, actor: str = "seven-day rule") -> list[tuple[int, str]]:
    """Reject drafts still waiting for review whose source has become too old. Each one is recorded in the audit log."""
    now = now or datetime.now(timezone.utc)
    rejected = []
    for brief in session.scalars(select(Brief).where(Brief.status.in_(("pending", "changes"))).order_by(Brief.id)):
        if why := freshness.brief_problem(brief, now):
            reject(session, brief, actor, f"Rejected automatically: {why}.")
            rejected.append((brief.id, why))
    return rejected


def correct(session: Session, brief: Brief, editor: str, text: str, fields: dict | None = None) -> None:
    """Record a public correction on a published brief."""
    if not text.strip():
        raise WorkflowError("Describe the correction")
    if fields:
        update_brief(session, brief, editor, fields)
    brief.corrections = [*brief.corrections, {"date": date.today().isoformat(), "text": text.strip()}]
    audit(session, editor, "correction", f"brief {brief.id}: {text}")
