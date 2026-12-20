"""Newsletter: sign-up, one-click unsubscribe, edition sending and stats.

A reader enters an email and is subscribed. Each edition email puts the briefs that match the
reader's sectors and countries first, carries a one-click unsubscribe link and header, and is sent
at most once per reader. Brevo's free tier allows 300 emails a day, so a run stops at the daily
limit and the next run carries on where it stopped.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ads, taxonomy
from .db import audit
from .mailer import Mail, MailError
from .models import AlertSend, Brief, Edition, EmailSend, Subscriber
from .publish import EAT, _environment

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9-]{1,63})+$")


class SignupError(ValueError):
    pass


def normalise_email(value: str) -> str:
    email = (value or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise SignupError("Please enter a valid email address.")
    return email


def unsubscribe_token(secret: str, sub: Subscriber) -> str:
    if not secret:
        raise RuntimeError("Set EAIAG_PUBLIC_SECRET to a long random value")
    return hmac.new(secret.encode(), f"unsubscribe:{sub.id}:{sub.email}".encode(), hashlib.sha256).hexdigest()[:40]


def webhook_token(secret: str) -> str:
    """The token in the webhook address given to Brevo, so only Brevo's calls are accepted."""
    return hmac.new(secret.encode(), b"brevo-webhook", hashlib.sha256).hexdigest()[:32]


def unsubscribe_url(settings, sub: Subscriber) -> str:
    return f"{settings.public_url.rstrip('/')}/unsubscribe?s={sub.id}&t={unsubscribe_token(settings.public_secret, sub)}"


def parse_watch(text: str) -> list[str]:
    """Up to 10 watch words or phrases, separated by commas or new lines."""
    words: list[str] = []
    for part in re.split(r"[,\n;]", text or ""):
        w = " ".join(part.split())[:60]
        if len(w) >= 2 and w.lower() not in (x.lower() for x in words):
            words.append(w)
    return words[:10]


def subscribe(session: Session, email: str, name: str = "", sectors: list[str] | None = None,
              countries: list[str] | None = None, now: datetime | None = None,
              watch: list[str] | None = None, alerts: bool | None = None) -> Subscriber:
    """Subscribe a reader, or update their interests. Signing up again after unsubscribing resubscribes."""
    now = now or datetime.now(timezone.utc)
    email = normalise_email(email)
    sub = session.scalars(select(Subscriber).where(Subscriber.email == email)).first()
    if sub is None:
        sub = Subscriber(email=email, subscribed_at=now)
        session.add(sub)
    elif sub.status == "unsubscribed":
        sub.status, sub.subscribed_at, sub.unsubscribed_at = "subscribed", now, None
    sub.name = " ".join((name or "").split())[:100] or sub.name
    sub.sectors = [s for s in (sectors or []) if s in taxonomy.SECTORS] or sub.sectors or []
    sub.countries = [c for c in (countries or []) if c in taxonomy.COUNTRIES and c not in taxonomy.ALIASES] or sub.countries or []
    sub.watch = (watch or [])[:10] or sub.watch or []
    if alerts is not None:
        sub.alerts = "daily" if alerts else "off"
    session.flush()
    return sub


def unsubscribe(session: Session, secret: str, sub_id: int, token: str, now: datetime | None = None) -> Subscriber | None:
    sub = session.get(Subscriber, sub_id)
    if sub is None or not hmac.compare_digest(unsubscribe_token(secret, sub), token or ""):
        return None
    if sub.status != "unsubscribed":
        sub.status, sub.unsubscribed_at = "unsubscribed", now or datetime.now(timezone.utc)
        audit(session, "reader", "subscriber_unsubscribed", str(sub.id))
    return sub


def _for_reader(briefs: list[Brief], sub: Subscriber) -> list[Brief]:
    def match(b: Brief) -> int:
        return int(bool(set(b.sectors) & set(sub.sectors))) + int(bool(set(b.countries) & set(sub.countries)))
    return sorted(briefs, key=lambda b: -match(b))  # stable: edition order within each group


def edition_mail(settings, edition: Edition, briefs: list[Brief], sub: Subscriber, ad=None) -> Mail:
    ordered = _for_reader(briefs, sub)
    unsub = unsubscribe_url(settings, sub)
    picks = {b.id for b in ordered if set(b.sectors) & set(sub.sectors) or set(b.countries) & set(sub.countries)}
    html = _environment().get_template("email.html").render(
        edition=edition, briefs=ordered, site_url=settings.site_url, unsubscribe_url=unsub, picks=picks, reader=sub,
        nl_ad=ad, ad_link=lambda a, via="web": ads.go_url(settings.public_url, a, via))
    day = "Tuesday" if edition.kind == "tue" else "Friday"
    lines = [f"EAIAG {day} edition: {edition.focus}", ""]
    for b in ordered:
        lines += [b.headline, b.summary, f"{settings.site_url}/brief/{b.id}.html", ""]
    lines += ["AI-assisted and editor-reviewed. Read each full story on eaiag.com.",
              f"Unsubscribe: {unsub}"]
    subject = f"EAIAG {day}: {ordered[0].headline}" if ordered else f"EAIAG {day} edition"
    headers = {"List-Unsubscribe": f"<{unsub}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
    return Mail(sub.email, subject[:150], html, "\n".join(lines), headers, tags=[edition.slug])


@dataclass
class SendResult:
    edition: str
    sent: int = 0
    failed: list[str] = field(default_factory=list)
    waiting: int = 0  # readers left for the next run because of the daily limit


def sent_today(session: Session, now: datetime) -> int:
    start = datetime.combine(now.astimezone(EAT).date(), time(0), EAT).astimezone(timezone.utc)
    editions = session.scalar(select(func.count(EmailSend.id)).where(EmailSend.sent_at >= start)) or 0
    alerts = session.scalar(select(func.count(AlertSend.id)).where(AlertSend.sent_at >= start)) or 0
    return editions + alerts


def send_edition(session: Session, edition: Edition, mailer, settings, now: datetime | None = None) -> SendResult:
    """Send an edition to every reader who has not had it, within today's free allowance."""
    now = now or datetime.now(timezone.utc)
    result = SendResult(edition.slug)
    briefs = session.scalars(select(Brief).where(Brief.edition_id == edition.id, Brief.status == "published")
                             .order_by(Brief.approved_at)).all()
    if edition.kind == "fri":  # nearest deadline first, as on the edition page
        briefs = sorted(briefs, key=lambda b: (b.deadline is None, b.deadline or date.max))
    if not briefs:
        return result
    live = getattr(mailer, "live", True)
    # With sending off, emails are previews in the outbox: nothing is recorded as sent.
    done = set(session.scalars(select(EmailSend.subscriber_id).where(EmailSend.edition_id == edition.id)))
    readers = [s for s in session.scalars(select(Subscriber).where(Subscriber.status == "subscribed").order_by(Subscriber.id))
               if s.id not in done]
    allowance = max(0, settings.email_daily_limit - sent_today(session, now)) if live else len(readers)
    ad = ads.placements(ads.running(session, now.astimezone(EAT).date())).get("newsletter")
    for sub in readers:
        if result.sent >= allowance:
            result.waiting += 1
            continue
        try:
            message_id = mailer.send(edition_mail(settings, edition, briefs, sub, ad))
        except (MailError, OSError) as exc:
            result.failed.append(sub.email)
            if live:
                session.add(EmailSend(edition_id=edition.id, subscriber_id=sub.id, status="failed", error=str(exc)[:300], sent_at=now))
            continue
        if live:
            session.add(EmailSend(edition_id=edition.id, subscriber_id=sub.id, message_id=message_id, sent_at=now))
        result.sent += 1
    audit(session, "system", "newsletter_sent", f"{edition.slug}: {result.sent} sent, {len(result.failed)} failed, {result.waiting} waiting")
    return result


_STATUS_EVENTS = {"delivered": "delivered", "hard_bounce": "bounced", "soft_bounce": "bounced", "blocked": "bounced",
                  "invalid_email": "bounced", "spam": "spam", "error": "failed"}


def record_event(session: Session, event: dict) -> bool:
    """Apply one Brevo webhook event to its send. Returns False when the event matches no send."""
    message_id = str(event.get("message-id") or event.get("message_id") or "")
    send = session.scalars(select(EmailSend).where(EmailSend.message_id == message_id)).first() if message_id else None
    if send is None:
        return False
    kind = str(event.get("event", ""))
    if kind in ("opened", "unique_opened"):
        send.opens += 1
    elif kind == "click":
        send.clicks += 1
        link = str(event.get("link", ""))
        if link.startswith(("http://", "https://")) and link not in send.clicked_links:
            send.clicked_links = [*send.clicked_links, link][:20]
    elif kind in _STATUS_EVENTS and send.status not in ("bounced", "spam"):
        send.status = _STATUS_EVENTS[kind]
    if kind in ("hard_bounce", "spam", "unsubscribed"):
        sub = session.get(Subscriber, send.subscriber_id)
        if sub and sub.status == "subscribed":  # stop sending to bounced or complaining addresses
            sub.status, sub.unsubscribed_at = "unsubscribed", datetime.now(timezone.utc)
    return True


def edition_stats(session: Session) -> list[dict]:
    rows = []
    for ed in session.scalars(select(Edition).order_by(Edition.published_at.desc()).limit(20)):
        sends = session.scalars(select(EmailSend).where(EmailSend.edition_id == ed.id)).all()
        ok = [s for s in sends if s.status not in ("failed",)]
        links: dict[str, int] = {}
        for s in ok:
            for link in s.clicked_links:
                links[link] = links.get(link, 0) + 1
        rows.append({"slug": ed.slug, "sent": len(ok), "failed": len(sends) - len(ok),
                     "bounced": sum(s.status == "bounced" for s in ok),
                     "opened": sum(s.opens > 0 for s in ok), "clicked": sum(s.clicks > 0 for s in ok),
                     "top_links": sorted(links.items(), key=lambda kv: -kv[1])[:5]})
    return rows


def subscriber_counts(session: Session) -> dict[str, int]:
    return dict(session.execute(select(Subscriber.status, func.count(Subscriber.id)).group_by(Subscriber.status)).all())
