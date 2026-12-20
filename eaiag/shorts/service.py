"""Record, review and release EAIAG Shorts. Posting stays off until the owner switches it on.

Flow: render (status rendered) -> an editor approves or rejects -> with EAIAG_SHORTS_POSTING=on,
approved shorts are copied to outbox/<channel>/ ready to upload. Uploading uses each channel's
own free tools (or its official API once the owner connects it); nothing here posts by itself.
"""

from __future__ import annotations

import shutil
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditLog, Short
from .plan import plan_day
from .render import CHANNELS, render_plan


class ShortError(ValueError):
    pass


def render_day(session: Session, day: date, out_dir: Path, site_url: str, aspects: list[str] | None = None) -> list[Short]:
    """Render the day's shorts. A slot already rendered is skipped, so the job is safe to rerun."""
    done = {s.key for s in session.scalars(select(Short).where(Short.key.like(f"{day.isoformat()}-%")))}
    made = []
    for plan in plan_day(session, day):
        if plan.key in done:
            continue
        render_plan(plan, out_dir, site_url, aspects)
        short = Short(key=plan.key, segment=plan.slot.segment, fmt=plan.slot.fmt,
                      brief_ids=[b.id for b in plan.briefs], folder=str(out_dir / plan.key))
        session.add(short)
        made.append(short)
    session.flush()
    return made


def review(session: Session, key: str, editor: str, approve: bool) -> Short:
    short = session.scalars(select(Short).where(Short.key == key)).first()
    if short is None:
        raise ShortError(f"No short {key}")
    if not editor.strip():
        raise ShortError("An editor name is required")
    if short.status not in ("rendered", "approved", "rejected"):
        raise ShortError(f"Short {key} is already {short.status}")
    short.status = "approved" if approve else "rejected"
    short.reviewed_by, short.reviewed_at = editor.strip()[:100], datetime.now(timezone.utc)
    session.add(AuditLog(actor=short.reviewed_by, action=f"short_{short.status}", detail=key))
    return short


def export_outbox(session: Session, outbox: Path, posting_on: bool) -> list[Path]:
    """Copy approved shorts into outbox/<channel>/<key>/ for upload. Does nothing while posting is off."""
    if not posting_on:
        raise ShortError("Posting is off. The owner switches it on with EAIAG_SHORTS_POSTING=on.")
    written = []
    for short in session.scalars(select(Short).where(Short.status == "approved").order_by(Short.key)):
        src = Path(short.folder)
        for channel in CHANNELS:
            dest = outbox / channel / short.key
            dest.mkdir(parents=True, exist_ok=True)
            aspect = "1x1" if channel in ("linkedin", "facebook") else "9x16"
            for name in (f"video-{aspect}.mp4", "captions.srt", f"post-{channel}.txt"):
                if (src / name).exists():
                    shutil.copy2(src / name, dest / name)
            if channel in ("instagram", "linkedin", "facebook"):
                for png in sorted(src.glob("carousel-*.png")):
                    shutil.copy2(png, dest / png.name)
            written.append(dest)
        short.status = "exported"
        session.add(AuditLog(actor="system", action="short_exported", detail=short.key))
    return written
