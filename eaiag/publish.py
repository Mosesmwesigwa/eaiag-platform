"""Assemble editions and build the public static site.

Editions go out on Tuesday (business and markets) and Friday (investments,
procurement and deadlines) at 07:00 East Africa Time. Only approved briefs are
published, and deadlines are checked again just before release.
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, PackageLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import taxonomy
from .db import audit
from .models import Brief, Edition

log = logging.getLogger(__name__)

EAT = ZoneInfo("Africa/Nairobi")
EDITION_KINDS = {
    "tue": "Business and markets",
    "fri": "Investments, procurement and deadlines",
}
TARGET_BRIEFS = (5, 8)


class PublishError(RuntimeError):
    pass


def edition_kind(now: datetime) -> str:
    weekday = now.astimezone(EAT).weekday()
    if weekday == 1:
        return "tue"
    if weekday == 4:
        return "fri"
    raise PublishError("Editions are published on Tuesday and Friday (East Africa Time). Use --kind to override.")


def _aware(dt: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; they are stored in UTC.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _environment() -> Environment:
    env = Environment(loader=PackageLoader("eaiag", "templates/site"), autoescape=select_autoescape(["html", "xml"]))
    env.globals.update(sector_label=taxonomy.sector_label, labels=taxonomy.LABELS, stage_labels=taxonomy.STAGE_LABELS,
                       sectors=taxonomy.SECTORS, stages=taxonomy.STAGES)
    env.filters["eat"] = lambda dt: _aware(dt).astimezone(EAT).strftime("%d %B %Y, %H:%M EAT") if dt else ""
    env.filters["day"] = lambda d: d.strftime("%d %B %Y") if d else ""
    from .dealroom import slug as _country_slug
    env.filters["country_slug"] = _country_slug
    from .translate import LANGS
    env.globals["langs"] = LANGS
    return env


@dataclass
class PublishResult:
    edition: str
    published: list[int] = field(default_factory=list)
    held: list[tuple[int, str]] = field(default_factory=list)
    warning: str = ""


def _hold_expired(brief: Brief, today: date, result: PublishResult) -> bool:
    if brief.deadline and brief.deadline < today:
        brief.status = "changes"
        brief.editor_note = "Held at publication: the deadline has passed."
        result.held.append((brief.id, "deadline passed"))
        return True
    return False


def publish_approved(session: Session, site_dir: Path, site_url: str, now: datetime | None = None,
                     actor: str = "scheduler") -> PublishResult:
    """Every day: put each approved story on the website. The Tuesday and Friday editions
    (the newsletter) then gather the stories published since the last edition."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(EAT).date()
    result = PublishResult(f"{today.isoformat()}-daily")
    for brief in session.scalars(select(Brief).where(Brief.status == "approved").order_by(Brief.approved_at)).all():
        if not _hold_expired(brief, today, result):
            brief.status = "published"
            result.published.append(brief.id)
    if not result.published:
        raise PublishError("No approved stories are ready; the site was not changed")
    audit(session, actor, "publish_daily", f"{result.edition}: briefs {result.published}")
    build_site(session, site_dir, site_url, now)
    return result


def publish_edition(session: Session, site_dir: Path, site_url: str, kind: str | None = None,
                    now: datetime | None = None, actor: str = "scheduler") -> PublishResult:
    now = now or datetime.now(timezone.utc)
    kind = kind or edition_kind(now)
    if kind not in EDITION_KINDS:
        raise PublishError(f"Unknown edition kind {kind}")
    slug = f"{now.astimezone(EAT).date().isoformat()}-{kind}"
    if session.scalar(select(Edition).where(Edition.slug == slug)):
        raise PublishError(f"Edition {slug} was already published; nothing was sent twice")

    today = now.astimezone(EAT).date()
    # Approved stories, plus stories the daily runs put on the site since the last edition.
    last = session.scalar(select(Edition).order_by(Edition.published_at.desc()))
    since = (Brief.status == "published") & Brief.edition_id.is_(None)
    if last:
        since = since & (Brief.approved_at > last.published_at)
    candidates = session.scalars(select(Brief).where((Brief.status == "approved") | since)
                                 .order_by(Brief.approved_at)).all()
    result = PublishResult(slug)
    ready = []
    for brief in candidates:
        if brief.status == "approved" and _hold_expired(brief, today, result):
            continue
        ready.append(brief)
    if not ready:
        raise PublishError("No approved briefs are ready; the edition was not published")
    if kind == "fri":  # Friday leads with opportunities that have the nearest deadlines
        ready.sort(key=lambda b: (b.deadline is None, b.deadline or date.max))
    ready = ready[: TARGET_BRIEFS[1]]
    if len(ready) < TARGET_BRIEFS[0]:
        result.warning = f"Only {len(ready)} briefs; the target is {TARGET_BRIEFS[0]} to {TARGET_BRIEFS[1]}"

    edition = Edition(slug=slug, kind=kind, focus=EDITION_KINDS[kind], published_at=now)
    session.add(edition)
    session.flush()
    for brief in ready:
        brief.status = "published"
        brief.edition_id = edition.id
        result.published.append(brief.id)
    audit(session, actor, "publish_edition", f"{slug}: briefs {result.published}")
    build_site(session, site_dir, site_url, now)
    return result


def _sector_board(briefs: list[Brief], today: date) -> list[dict]:
    """Per-sector figures for the home page data board, counted from published briefs only."""
    rows = []
    for key, (label, _) in taxonomy.SECTORS.items():
        items = [b for b in briefs if key in b.sectors]
        if not items:
            continue
        open_opps = [b for b in items if b.deadline and b.deadline >= today]
        rows.append({
            "key": key, "label": label, "briefs": len(items), "open": len(open_opps),
            "next": min((b.deadline for b in open_opps), default=None),
            "countries": len({c for b in items for c in b.countries}),
        })
    return sorted(rows, key=lambda r: (-r["briefs"], r["label"]))[:10]


def build_site(session: Session, site_dir: Path, site_url: str, now: datetime | None = None, public_url: str | None = None) -> int:
    """Render every published page. Safe to run again at any time (for example after a correction)."""
    now = now or datetime.now(timezone.utc)
    env = _environment()
    from .config import get_settings
    if public_url is None:
        public_url = get_settings().public_url
    env.globals["public_url"] = public_url.rstrip("/")
    signup_url = get_settings().signup_url
    env.globals["signup_url"] = signup_url if signup_url.startswith("https://") else ""
    from . import ads as ads_module
    env.globals["ads"] = ads_module.placements(ads_module.running(session, now.astimezone(EAT).date()))
    # Without the public service there is no click counter, so sponsor links go straight to the advertiser.
    env.globals["ad_link"] = lambda ad, via="web": ads_module.go_url(public_url, ad, via) if public_url else ad.url
    site_dir.mkdir(parents=True, exist_ok=True)
    briefs = session.scalars(select(Brief).where(Brief.status == "published").order_by(Brief.approved_at.desc())).all()
    editions = session.scalars(select(Edition).order_by(Edition.published_at.desc())).all()
    by_edition: dict[int, list[Brief]] = {}
    for brief in briefs:
        by_edition.setdefault(brief.edition_id, []).append(brief)

    def write(rel: str, template: str, **context) -> None:
        path = site_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        # newline="" writes line endings exactly as rendered on every system (the .ics feed needs CRLF).
        path.write_text(env.get_template(template).render(site_url=site_url, built_at=now, **context), encoding="utf-8", newline="")

    today = now.astimezone(EAT).date()
    write("index.html", "index.html", briefs=briefs[:60], editions=editions[:6],
          board=_sector_board(briefs, today), today=today)
    from . import translate
    translations = translate.approved_for(session, [b.id for b in briefs])
    for brief in briefs:
        write(f"brief/{brief.id}.html", "brief.html", brief=brief, translations=translations.get(brief.id, {}))
    for lang in translate.LANGS:
        done = [(b, translations[b.id][lang]) for b in briefs if lang in translations.get(b.id, {})]
        for b, t in done:
            write(f"{lang}/brief/{b.id}.html", "brief_translated.html", brief=b, t=t, lang=lang,
                  ui=translate.UI[lang], others=translations[b.id])
        write(f"{lang}/index.html", "lang_index.html", items=done[:60], lang=lang, ui=translate.UI[lang])
    for edition in editions:
        in_edition = by_edition.get(edition.id, [])
        if edition.kind == "fri":  # same order as when published: nearest deadline first, whatever the clock resolution
            in_edition = sorted(in_edition, key=lambda b: (b.deadline is None, b.deadline or date.max))
        write(f"edition/{edition.slug}.html", "edition.html", edition=edition, briefs=in_edition)
        write(f"edition/{edition.slug}-email.html", "email.html", edition=edition, briefs=in_edition)
    write("editions.html", "editions.html", editions=editions)
    for key in taxonomy.SECTORS:
        write(f"sector/{key}.html", "sector.html", key=key, briefs=[b for b in briefs if key in b.sectors])
    write("markets.html", "markets.html", briefs=[b for b in briefs if b.region == taxonomy.GLOBAL])
    write("opportunities.html", "opportunities.html",
          briefs=sorted([b for b in briefs if b.stage in ("announced", "financing", "tender_open")],
                        key=lambda b: (b.deadline is None, b.deadline or date.max)), today=now.astimezone(EAT).date())
    write("standards.html", "standards.html", corrected=[b for b in briefs if b.corrections])
    from . import dealroom
    events = dealroom.upcoming_events(session, today)
    listings = dealroom.live_listings(session)
    open_opps = [b for b in briefs if b.deadline and b.deadline >= today]
    country_rows = []
    for country in dealroom.african_countries():
        cb = [b for b in briefs if country in b.countries]
        ce = [e for e in events if e.country == country]
        cl = [x for x in listings if x.country == country]
        write(f"country/{dealroom.slug(country)}.html", "country.html", country=country, region=taxonomy.COUNTRIES[country],
              briefs=cb, events=ce, listings=cl, today=today)
        country_rows.append((country, dealroom.slug(country), taxonomy.COUNTRIES[country], len(cb), len([b for b in open_opps if country in b.countries])))
    write("countries.html", "countries.html", rows=country_rows)
    write("events.html", "events.html", events=events)
    write("events.ics", "events.ics", body=dealroom.ics(events, site_url, now))
    write("dealroom.html", "dealroom.html", listings=listings)
    write("diaspora.html", "diaspora.html", briefs=[b for b in briefs if dealroom.is_diaspora(b)][:40],
          listings=[x for x in listings if x.diaspora], events=[e for e in events if e.diaspora])
    write("privacy.html", "privacy.html")
    if not public_url:
        write("newsletter.html", "newsletter.html", countries=sorted(taxonomy.COUNTRIES))
    write("_redirects", "_redirects")  # Cloudflare Pages short links
    rss_items = [(b, format_datetime(_aware(b.approved_at) or now)) for b in briefs[:30]]
    write("feed.xml", "feed.xml", items=rss_items, now_rfc=format_datetime(now))
    static = Path(__file__).parent / "static"
    shutil.copytree(static, site_dir / "static", dirs_exist_ok=True)
    log.info("Built %d briefs and %d editions into %s", len(briefs), len(editions), site_dir)
    return len(briefs)
