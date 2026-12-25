"""Command line: eaiag <command>. Schedule these with cron (see deploy/crontab.example)."""

from __future__ import annotations

import argparse
import logging
import sys

from .config import get_settings
from .db import init_db, session_scope


def cmd_init(args, settings) -> int:
    added = init_db(settings.database_url)
    print(f"Database ready at {settings.database_url}")
    if added:
        print("Upgraded: added " + ", ".join(added))
    return 0


def cmd_upgrade(args, settings) -> int:
    """Bring an existing database up to date with the current code. Safe to run more than once."""
    added = init_db(settings.database_url)
    print("Upgraded: added " + ", ".join(added) if added else "Database already up to date")
    return 0


def cmd_sources(args, settings) -> int:
    from .sources import sync_sources

    with session_scope(settings.database_url) as s:
        added, updated = sync_sources(s, settings.sources_file)
    print(f"Sources: {added} added, {updated} updated from {settings.sources_file}")
    return 0


def cmd_health(args, settings):
    from datetime import datetime, timezone
    from sqlalchemy import select
    from .models import Source
    from .discovery import health

    with session_scope(settings.database_url) as s:
        now = datetime.now(timezone.utc)
        for source in s.scalars(select(Source).order_by(Source.key)):
            print(source.key, health(source, now))
    return 0


def cmd_collect(args, settings) -> int:
    from .collect import Collector

    with session_scope(settings.database_url) as s:
        results = Collector(s, settings.user_agent).collect_all()
    for r in results:
        print(f"{r.source}: {r.new} new, {r.duplicates} duplicates{(' - ' + r.error) if r.error else ''}")
    return 0


def cmd_draft(args, settings) -> int:
    from .budget import Budget
    from .collect import shortlist
    from .draft import Drafter

    with session_scope(settings.database_url) as s:
        items = shortlist(s, args.limit or settings.drafts_per_run)
        if not items:
            print("Nothing shortlisted for drafting.")
            return 0
        drafter = Drafter(s, Budget(s, settings.ai_monthly_budget), settings.model, settings.effort)
        outcomes = drafter.draft_items(items)
        status = drafter.budget.status()
    for o in outcomes:
        print(f"item {o.item_id}: " + (f"brief {o.brief_id} (US${o.cost_usd:.4f})" if o.brief_id else o.error))
    print(f"AI budget {status.month}: US${status.committed:.2f} of US${status.limit:.2f} ({status.level})")
    return 0


def cmd_publish(args, settings) -> int:
    from .publish import PublishError, publish_edition

    try:
        with session_scope(settings.database_url) as s:
            result = publish_edition(s, settings.site_dir, settings.site_url, kind=args.kind)
    except PublishError as exc:
        print(f"Not published: {exc}", file=sys.stderr)
        return 1
    print(f"Published {result.edition} with {len(result.published)} briefs into {settings.site_dir}")
    for brief_id, reason in result.held:
        print(f"Held brief {brief_id}: {reason}")
    if result.warning:
        print(f"Warning: {result.warning}")
    return 0


def cmd_build(args, settings) -> int:
    from .publish import build_site

    with session_scope(settings.database_url) as s:
        count = build_site(s, settings.site_dir, settings.site_url)
    print(f"Rebuilt {count} published briefs into {settings.site_dir}")
    return 0


def cmd_review(args, settings) -> int:
    from pathlib import Path

    from .review import approve_waiting, build_preview, parse_ids

    if args.action == "expire":
        from .workflow import reject_stale

        with session_scope(settings.database_url) as s:
            rejected = reject_stale(s)
        for brief_id, why in rejected:
            print(f"Rejected draft {brief_id}: {why}")
        print(f"{len(rejected)} old drafts rejected under the seven-day rule")
        return 0
    if args.action == "preview":
        count = build_preview(settings.database_url, Path(args.out), settings.site_url, kind=args.kind)
        print(f"Preview built in {args.out} with {count} drafts waiting (see review.html)")
        return 0
    with session_scope(settings.database_url) as s:
        result = approve_waiting(s, args.by, parse_ids(args.hold), parse_ids(args.signed_off))
    print(f"Approved: {result.approved or 'none'}")
    for brief_id, reason in result.held:
        print(f"Not approved {brief_id}: {reason}")
    return 0


def cmd_budget(args, settings) -> int:
    from .budget import Budget

    with session_scope(settings.database_url) as s:
        st = Budget(s, settings.ai_monthly_budget).status()
    print(f"{st.month}: US${st.committed:.2f} of US${st.limit:.2f} ({st.share:.0%}, {st.level})")
    return 0


def cmd_shorts(args, settings) -> int:
    from datetime import date, datetime

    from .shorts import service
    from .shorts.plan import plan_day

    day = date.fromisoformat(args.date) if args.date else datetime.now(settings.timezone).date()
    with session_scope(settings.database_url) as s:
        if args.action == "plan":
            for p in plan_day(s, day):
                print(f"{p.slot.at:%H:%M} EAT  {p.slot.segment:<18} {p.slot.fmt:<11} briefs {[b.id for b in p.briefs]}")
        elif args.action == "render":
            made = service.render_day(s, day, settings.shorts_dir, settings.site_url, args.aspects.split(",") if args.aspects else None)
            print(f"Rendered {len(made)} shorts into {settings.shorts_dir}. Each needs an editor's approval.")
        elif args.action in ("approve", "reject"):
            if not args.key or not args.editor:
                print("Give --key and --editor")
                return 2
            short = service.review(s, args.key, args.editor, args.action == "approve")
            print(f"{short.key}: {short.status} by {short.reviewed_by}")
        elif args.action == "outbox":
            try:
                written = service.export_outbox(s, settings.shorts_dir / "outbox", settings.shorts_posting)
            except service.ShortError as exc:
                print(exc)
                return 1
            print(f"Copied {len(written)} channel packages to {settings.shorts_dir / 'outbox'}")
    return 0


def cmd_newsletter(args, settings) -> int:
    from sqlalchemy import select

    from . import newsletter
    from .mailer import MailError, get_mailer
    from .models import Edition
    from .publish import NEWSLETTER_KINDS

    with session_scope(settings.database_url) as s:
        if args.action == "stats":
            print("Readers:", newsletter.subscriber_counts(s))
            for r in newsletter.edition_stats(s):
                rate = lambda n: f"{n / r['sent']:.0%}" if r["sent"] else "-"
                print(f"{r['slug']}: {r['sent']} sent, opened {rate(r['opened'])}, clicked {rate(r['clicked'])}, {r['bounced']} bounced")
            return 0
        # The newsletter goes out on Tuesdays and Fridays; the other mornings only update the website.
        query = select(Edition).where(Edition.kind.in_(NEWSLETTER_KINDS)).order_by(Edition.published_at.desc())
        edition = s.scalars(query.where(Edition.slug == args.edition) if args.edition else query).first()
        if edition is None:
            print("No edition found.")
            return 1
        if args.action == "sponsor":
            if args.url and not args.url.startswith(("http://", "https://")):
                print("The sponsor link must start with http:// or https://")
                return 2
            edition.sponsor_name, edition.sponsor_url = (args.name or "")[:100], (args.url or "")[:300]
            print(f"{edition.slug}: sponsor {'set to ' + edition.sponsor_name if edition.sponsor_name else 'removed'}")
            return 0
        try:
            mailer = get_mailer(settings)
        except MailError as exc:
            print(exc)
            return 1
        res = newsletter.send_edition(s, edition, mailer, settings)
    where = "sent through Brevo" if settings.newsletter_sending else f"written to {settings.email_outbox} (sending is off)"
    print(f"{res.edition}: {res.sent} {where}, {len(res.failed)} failed, {res.waiting} waiting for tomorrow's allowance")
    return 0


def cmd_alerts(args, settings) -> int:
    from . import alerts
    from .mailer import MailError, get_mailer

    with session_scope(settings.database_url) as s:
        if args.action == "whatsapp":
            print(f"WhatsApp Channel digest written to {alerts.write_digest(s, settings)}. Post it by hand.")
            return 0
        try:
            mailer = get_mailer(settings)
        except MailError as exc:
            print(exc)
            return 1
        res = alerts.send_alerts(s, mailer, settings)
    where = "sent through Brevo" if settings.newsletter_sending else f"written to {settings.email_outbox} (sending is off)"
    print(f"Alerts: {res.sent} {where}, {len(res.failed)} failed, {res.waiting} waiting for tomorrow's allowance")
    return 0


def cmd_public(args, settings) -> int:
    import uvicorn

    from .public.app import create_app

    uvicorn.run(create_app(settings), host=args.host, port=args.port)
    return 0


def cmd_editor(args, settings) -> int:
    import uvicorn

    from .editor.app import create_app

    uvicorn.run(create_app(settings), host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eaiag", description="EAIAG newsroom pipeline")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create the database tables")
    sub.add_parser("upgrade", help="add new tables and columns to an existing database (back it up first)")
    sub.add_parser("sources", help="load sources.yaml into the database")
    sub.add_parser("health", help="inspect source collection status without fetching feeds")
    sub.add_parser("collect", help="collect new items from active sources")
    p = sub.add_parser("draft", help="shortlist the best items and draft briefs with Claude")
    p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("publish", help="publish today's edition from approved briefs")
    p.add_argument("--kind", choices=["tue", "fri", "day"], help="override the edition day")
    sub.add_parser("build", help="rebuild the static site, for example after a correction")
    sub.add_parser("budget", help="show this month's AI spending")
    p = sub.add_parser("review", help="owner review without a server: build a preview, approve waiting drafts, or reject the ones that are too old")
    p.add_argument("action", choices=["preview", "approve", "expire"])
    p.add_argument("--out", default="review", help="preview folder (preview action)")
    p.add_argument("--kind", choices=["tue", "fri", "day"], help="edition day to preview")
    p.add_argument("--hold", default="", help="draft numbers not to approve, e.g. 4,9")
    p.add_argument("--signed-off", default="", help="draft numbers whose specialist sign-off the owner gives")
    p.add_argument("--by", default="owner", help="name recorded as the approver")
    p = sub.add_parser("shorts", help="plan, render, review and release EAIAG Shorts (posting is off by default)")
    p.add_argument("action", choices=["plan", "render", "approve", "reject", "outbox"])
    p.add_argument("--date", help="YYYY-MM-DD, default today in EAT")
    p.add_argument("--aspects", help="comma list of 9x16,1x1,16x9 (default all)")
    p.add_argument("--key", help="short key for approve or reject, e.g. 2026-12-22-0730")
    p.add_argument("--editor", help="editor name for approve or reject")
    p = sub.add_parser("newsletter", help="email the latest edition to subscribers, or show stats")
    p.add_argument("action", choices=["send", "stats", "sponsor"])
    p.add_argument("--edition", help="edition slug, default the latest")
    p.add_argument("--name", help="sponsor name (sponsor action); leave out to remove the sponsor")
    p.add_argument("--url", help="sponsor link (sponsor action)")
    p = sub.add_parser("alerts", help="email daily reader alerts, or write the WhatsApp Channel digest")
    p.add_argument("action", choices=["send", "whatsapp"])
    p = sub.add_parser("public", help="run the public sign-up service")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8081)
    p = sub.add_parser("editor", help="run the newsroom review app")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    if args.command not in ("init", "upgrade"):
        init_db(settings.database_url)
    return globals()[f"cmd_{args.command}"](args, settings)


if __name__ == "__main__":
    sys.exit(main())
