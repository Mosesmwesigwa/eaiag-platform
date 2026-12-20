"""Reader watchlists and alerts, and the free WhatsApp Channel digest.

Readers who ask for alerts get at most one email a day listing the newly published stories
that match their sectors, countries or watch words. Alerts share Brevo's free daily allowance
with the newsletter, and nothing is recorded as sent while sending is off.

The WhatsApp digest is text for the EAIAG WhatsApp Channel, which an editor posts by hand
(free). Sending through the WhatsApp Business API costs money per message, so it is not built.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import taxonomy
from .db import audit
from .mailer import Mail, MailError
from .models import AlertSend, Brief, Subscriber
from .newsletter import sent_today, unsubscribe_url
from .publish import EAT, _environment


def tracked(site_url: str, brief_id: int, source: str, medium: str, campaign: str) -> str:
    query = urlencode({"utm_source": source, "utm_medium": medium, "utm_campaign": campaign})
    return f"{site_url.rstrip('/')}/brief/{brief_id}.html?{query}"


def reasons(brief: Brief, sub: Subscriber) -> list[str]:
    """Why a story matches a reader, in words they will recognise."""
    why = [taxonomy.sector_label(s) for s in brief.sectors if s in (sub.sectors or [])]
    why += [c for c in brief.countries if c in (sub.countries or [])]
    text = f"{brief.headline} {brief.summary} {brief.reported_fact} {brief.claim}"
    why += [w for w in sub.watch or [] if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text, re.IGNORECASE)]
    return why


@dataclass
class AlertResult:
    sent: int = 0
    failed: list[str] = field(default_factory=list)
    waiting: int = 0


def alert_mail(settings, sub: Subscriber, matches: list[tuple[Brief, list[str]]], day: str) -> Mail:
    unsub = unsubscribe_url(settings, sub)
    links = {b.id: tracked(settings.site_url, b.id, "alert", "email", f"alert-{day}") for b, _ in matches}
    html = _environment().get_template("alert.html").render(matches=matches, links=links, site_url=settings.site_url,
                                                             unsubscribe_url=unsub, labels=taxonomy.LABELS)
    lines = ["New on EAIAG for you", ""]
    for b, why in matches:
        lines += [b.headline, f"Matches: {', '.join(why)}", links[b.id], ""]
    lines += [f"Unsubscribe: {unsub}"]
    first = matches[0][0].headline
    subject = f"EAIAG alert: {first}" if len(matches) == 1 else f"EAIAG alert: {first} and {len(matches) - 1} more"
    headers = {"List-Unsubscribe": f"<{unsub}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
    return Mail(sub.email, subject[:150], html, "\n".join(lines), headers, tags=["alert"])


def send_alerts(session: Session, mailer, settings, now: datetime | None = None) -> AlertResult:
    now = now or datetime.now(timezone.utc)
    result = AlertResult()
    live = getattr(mailer, "live", True)
    since_default = now - timedelta(days=1)
    recent = session.scalars(select(Brief).where(Brief.status == "published", Brief.approved_at >= now - timedelta(days=7))
                             .order_by(Brief.approved_at.desc())).all()
    readers = session.scalars(select(Subscriber).where(Subscriber.status == "subscribed", Subscriber.alerts == "daily")
                              .order_by(Subscriber.id)).all()
    allowance = max(0, settings.email_daily_limit - sent_today(session, now)) if live else len(readers)
    day = now.astimezone(EAT).date().isoformat()
    for sub in readers:
        since = sub.last_alert_at or since_default
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)
        if now - since < timedelta(hours=20):
            continue  # at most one alert a day
        fresh = [b for b in recent if (b.approved_at.replace(tzinfo=timezone.utc) if b.approved_at.tzinfo is None else b.approved_at) > since]
        matches = [(b, why) for b in fresh if (why := reasons(b, sub))][:10]
        if not matches:
            continue
        if result.sent >= allowance:
            result.waiting += 1
            continue
        try:
            message_id = mailer.send(alert_mail(settings, sub, matches, day))
        except (MailError, OSError):
            result.failed.append(sub.email)
            continue
        if live:
            session.add(AlertSend(subscriber_id=sub.id, brief_ids=[b.id for b, _ in matches], message_id=message_id, sent_at=now))
            sub.last_alert_at = now
        result.sent += 1
    audit(session, "system", "alerts_sent", f"{result.sent} sent, {len(result.failed)} failed, {result.waiting} waiting")
    return result


def whatsapp_digest(session: Session, settings, now: datetime | None = None, limit: int = 5) -> str:
    """Text for the EAIAG WhatsApp Channel: the day's top published stories with tracked links."""
    now = now or datetime.now(timezone.utc)
    briefs = session.scalars(select(Brief).where(Brief.status == "published", Brief.approved_at >= now - timedelta(days=1))
                             .order_by(Brief.deadline.is_(None), Brief.approved_at.desc()).limit(limit)).all()
    day = now.astimezone(EAT)
    lines = [f"*EAIAG daily: {day.strftime('%A %d %B %Y')}*", ""]
    if not briefs:
        lines.append("No new stories today. Catch up on the latest at " + settings.site_url.rstrip("/") + "/today")
    for i, b in enumerate(briefs, 1):
        tag = taxonomy.sector_label(b.sectors[0]) if b.sectors else "Business"
        where = ", ".join(b.countries[:2]) or b.region
        lines.append(f"{i}. *{b.headline}*")
        lines.append(f"{tag} · {where}" + (f" · Closes {b.deadline.strftime('%d %b')}" if b.deadline else ""))
        lines.append(tracked(settings.site_url, b.id, "whatsapp", "channel", f"digest-{day.date().isoformat()}"))
        lines.append("")
    lines.append(f"Free newsletter: {settings.site_url.rstrip('/')}/newsletter")
    return "\n".join(lines).strip() + "\n"


def write_digest(session: Session, settings, now: datetime | None = None) -> Path:
    now = now or datetime.now(timezone.utc)
    folder = Path(settings.whatsapp_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now.astimezone(EAT).date().isoformat()}.txt"
    path.write_text(whatsapp_digest(session, settings, now), encoding="utf-8")
    return path
