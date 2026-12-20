"""Newsroom review app for editors. Run with `eaiag editor`.

Editors sign in with HTTP Basic auth: any editor name as the user name and the
shared EAIAG_EDITOR_TOKEN as the password. Put it behind HTTPS in production.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, PackageLoader, select_autoescape
from sqlalchemy import func, select

from .. import ads, contributors, dealroom, taxonomy, translate, workflow
from ..budget import Budget
from ..config import Settings, get_settings
from ..db import init_db, session_scope
from ..models import Ad, PlanRequest, AuditLog, Brief, Contributor, DealListing, Event, IntroRequest, Item, Short, Source
from ..publish import build_site

STATUSES = ["pending", "changes", "approved", "published", "rejected"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if not settings.editor_token:
        raise RuntimeError("Set EAIAG_EDITOR_TOKEN before starting the editor app")
    init_db(settings.database_url)
    app = FastAPI(title="EAIAG newsroom", docs_url=None, redoc_url=None)
    env = Environment(loader=PackageLoader("eaiag", "templates/editor"), autoescape=select_autoescape(["html"]))
    env.globals.update(sectors=taxonomy.SECTORS, labels=taxonomy.LABELS, stages=taxonomy.STAGES,
                       stage_labels=taxonomy.STAGE_LABELS, sector_label=taxonomy.sector_label, statuses=STATUSES)
    templates = Jinja2Templates(env=env)
    security = HTTPBasic(realm="EAIAG newsroom")

    def editor(credentials: HTTPBasicCredentials = Depends(security)) -> str:
        if not secrets.compare_digest(credentials.password.encode(), settings.editor_token.encode()) or not credentials.username.strip():
            raise HTTPException(401, "Wrong editor name or token", headers={"WWW-Authenticate": "Basic"})
        return credentials.username.strip()[:100]

    def csrf_for(name: str) -> str:
        return hmac.new(settings.editor_token.encode(), name.encode(), hashlib.sha256).hexdigest()

    def check_csrf(name: str, token: str) -> None:
        if not hmac.compare_digest(csrf_for(name), token or ""):
            raise HTTPException(403, "Form expired. Reload the page and try again.")

    def render(request: Request, name: str, who: str, **context) -> HTMLResponse:
        return templates.TemplateResponse(request, name, {"who": who, "csrf": csrf_for(who), **context})

    def back(brief_id: int, message: str = "") -> RedirectResponse:
        suffix = f"?msg={quote(message)}" if message else ""
        return RedirectResponse(f"/brief/{brief_id}{suffix}", status_code=303)

    @app.get("/", response_class=HTMLResponse)
    def queue(request: Request, status: str = "pending", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            statuses = [status] if status in STATUSES else ["pending"]
            briefs = s.scalars(select(Brief).where(Brief.status.in_(statuses)).order_by(Brief.needs_specialist.desc(), Brief.created_at.desc()).limit(200)).all()
            counts = dict(s.execute(select(Brief.status, func.count()).group_by(Brief.status)).all())
            budget = Budget(s, settings.ai_monthly_budget).status()
            log = s.scalars(select(AuditLog).order_by(AuditLog.at.desc()).limit(12)).all()
            return render(request, "queue.html", who, briefs=briefs, counts=counts, status=statuses[0], budget=budget, log=log)

    @app.get("/brief/{brief_id}", response_class=HTMLResponse)
    def detail(request: Request, brief_id: int, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            brief = s.get(Brief, brief_id) or _missing()
            _ = brief.item  # load the source item while the session is open
            return render(request, "brief.html", who, brief=brief, msg=msg)

    @app.post("/brief/{brief_id}/edit")
    def edit(brief_id: int, csrf: str = Form(""), headline: str = Form(...), summary: str = Form(...),
             reported_fact: str = Form(""), claim: str = Form(""), analysis: str = Form(""), stage: str = Form(""),
             deadline: str = Form(""), deadline_note: str = Form(""), label: str = Form("reported"),
             sectors: list[str] = Form([]), countries: str = Form(""), explore: str = Form(""),
             who: str = Depends(editor)):
        check_csrf(who, csrf)
        links = []
        for line in explore.splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 2 and parts[1].startswith("https://"):
                links.append({"title": parts[0], "url": parts[1], "kind": parts[2] if len(parts) > 2 else ""})
        with session_scope(settings.database_url) as s:
            brief = s.get(Brief, brief_id) or _missing()
            try:
                workflow.update_brief(s, brief, who, {
                    "headline": headline, "summary": summary, "reported_fact": reported_fact, "claim": claim,
                    "analysis": analysis, "stage": stage, "deadline": deadline, "deadline_note": deadline_note,
                    "label": label, "sectors": sectors, "countries": countries.split(","), "explore_links": links,
                })
            except (workflow.WorkflowError, ValueError) as exc:
                s.rollback()
                return back(brief_id, str(exc))
        return back(brief_id, "Saved and checks re-run")

    @app.post("/brief/{brief_id}/{action}")
    def act(brief_id: int, action: str, csrf: str = Form(""), note: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        with session_scope(settings.database_url) as s:
            brief = s.get(Brief, brief_id) or _missing()
            try:
                if action == "approve":
                    workflow.approve(s, brief, who, note)
                elif action == "changes":
                    workflow.request_changes(s, brief, who, note)
                elif action == "reject":
                    workflow.reject(s, brief, who, note)
                elif action == "specialist":
                    workflow.sign_off_specialist(s, brief, who)
                elif action == "correct":
                    workflow.correct(s, brief, who, note)
                    build_site(s, settings.site_dir, settings.site_url)
                else:
                    raise HTTPException(404)
            except workflow.WorkflowError as exc:
                return back(brief_id, str(exc))
        return back(brief_id, {"approve": "Approved for the next edition", "changes": "Changes requested",
                               "reject": "Rejected", "specialist": "Specialist sign-off recorded",
                               "correct": "Correction published"}[action])

    @app.get("/leads", response_class=HTMLResponse)
    def leads(request: Request, who: str = Depends(editor)):
        """Discovery leads (GDELT, ReliefWeb): pointers to other publishers' stories, never drafted directly."""
        with session_scope(settings.database_url) as s:
            rows = s.scalars(select(Item).where(Item.status == "lead").order_by(Item.score.desc(), Item.collected_at.desc()).limit(200)).all()
            return render(request, "leads.html", who, items=rows)

    @app.get("/shorts", response_class=HTMLResponse)
    def shorts(request: Request, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            rows = s.scalars(select(Short).order_by(Short.key.desc()).limit(60)).all()
            return render(request, "shorts.html", who, shorts=rows, msg=msg, posting=settings.shorts_posting)

    @app.get("/shorts/{key}/{name}")
    def short_file(key: str, name: str, who: str = Depends(editor)):
        allowed = name.startswith(("video-", "carousel-", "post-", "captions")) and "/" not in name and ".." not in name
        with session_scope(settings.database_url) as s:
            short = s.scalars(select(Short).where(Short.key == key)).first()
            folder = Path(short.folder) if short else None
        path = (folder / name) if folder and allowed else None
        if path is None or not path.is_file():
            raise HTTPException(404, "No such file")
        return FileResponse(path)

    @app.post("/shorts/{key}/{action}")
    def short_review(key: str, action: str, csrf: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        if action not in ("approve", "reject"):
            raise HTTPException(404, "No such action")
        from ..shorts.service import ShortError, review
        with session_scope(settings.database_url) as s:
            try:
                review(s, key, who, action == "approve")
            except ShortError as exc:
                return RedirectResponse(f"/shorts?msg={quote(str(exc))}", status_code=303)
        return RedirectResponse(f"/shorts?msg={quote(key + ': ' + action + 'd')}", status_code=303)

    @app.get("/contributors", response_class=HTMLResponse)
    def contributors_page(request: Request, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            people = s.scalars(select(Contributor).order_by(Contributor.status, Contributor.created_at.desc()).limit(500)).all()
            links = {p.id: contributors.submit_url(settings.public_url, settings.public_secret, p)
                     for p in people if p.status == "verified" and settings.public_secret}
            counts = dict(s.execute(select(Brief.contributor_id, func.count()).where(Brief.contributor_id.is_not(None))
                                    .group_by(Brief.contributor_id)).all())
            return render(request, "contributors.html", who, people=people, links=links, counts=counts,
                          kinds=contributors.KINDS, msg=msg)

    @app.post("/contributors/{cid}/{action}")
    def contributor_action(cid: int, action: str, csrf: str = Form(""), how: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        with session_scope(settings.database_url) as s:
            person = s.get(Contributor, cid) or _missing()
            try:
                if action == "verify":
                    contributors.verify(s, person, who, how)
                elif action in ("decline", "suspend", "reopen"):
                    contributors.set_status(s, person, who, {"decline": "declined", "suspend": "suspended", "reopen": "pending"}[action])
                else:
                    raise HTTPException(404)
            except contributors.ContributorError as exc:
                return RedirectResponse(f"/contributors?msg={quote(str(exc))}", status_code=303)
        return RedirectResponse("/contributors?msg=Saved", status_code=303)

    @app.get("/ads", response_class=HTMLResponse)
    def ads_page(request: Request, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            rows = s.scalars(select(Ad).order_by(Ad.created_at.desc()).limit(300)).all()
            reports = {a.id: ads.report(s, a) for a in rows}
            links = {a.id: {v: ads.go_url(settings.public_url, a, v) for v in ads.CHANNELS} for a in rows}
            return render(request, "ads.html", who, rows=rows, reports=reports, links=links, slots=ads.SLOTS,
                          packages=ads.PACKAGES, msg=msg)

    @app.post("/ads/new")
    def ads_new(csrf: str = Form(""), advertiser: str = Form(""), title: str = Form(""), url: str = Form(""),
                text: str = Form(""), slot: str = Form("home"), sector: str = Form(""), package: str = Form("single"),
                starts: str = Form(""), ends: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        try:
            with session_scope(settings.database_url) as s:
                ads.create(s, who, advertiser, title, url, text, slot, sector, package, starts, ends)
        except (ads.AdError, ValueError) as exc:
            return RedirectResponse(f"/ads?msg={quote(str(exc))}", status_code=303)
        return RedirectResponse("/ads?msg=Ad saved as a draft. Switch it on when it is paid for.", status_code=303)

    @app.post("/ads/{ad_id}/{action}")
    def ads_action(ad_id: int, action: str, csrf: str = Form(""), url: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        with session_scope(settings.database_url) as s:
            ad = s.get(Ad, ad_id) or _missing()
            try:
                if action == "url":
                    ads.change_url(s, ad, who, url)
                elif action in ("live", "paused", "ended"):
                    ads.set_status(s, ad, who, action)
                else:
                    raise HTTPException(404)
            except ads.AdError as exc:
                return RedirectResponse(f"/ads?msg={quote(str(exc))}", status_code=303)
        return RedirectResponse("/ads?msg=Saved. Rebuild the site to update the pages.", status_code=303)

    @app.get("/ads/{ad_id}/qr.svg")
    def ads_qr(ad_id: int, who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            ad = s.get(Ad, ad_id) or _missing()
            svg = ads.qr_svg(settings.public_url, ad)
        return Response(svg, media_type="image/svg+xml",
                        headers={"Content-Disposition": f'attachment; filename="eaiag-qr-{ad.code}.svg"'})

    def to(path: str, msg: str) -> RedirectResponse:
        return RedirectResponse(f"{path}?msg={quote(msg)}", status_code=303)

    @app.get("/events", response_class=HTMLResponse)
    def events_page(request: Request, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            rows = s.scalars(select(Event).order_by(Event.starts.desc()).limit(300)).all()
            return render(request, "events.html", who, rows=rows, countries=dealroom.african_countries(), msg=msg)

    @app.post("/events/new")
    async def events_new(request: Request, who: str = Depends(editor)):
        f = await request.form()
        check_csrf(who, str(f.get("csrf", "")))
        try:
            with session_scope(settings.database_url) as s:
                dealroom.add_event(s, who, str(f.get("title", "")), str(f.get("starts", "")), str(f.get("url", "")),
                                   str(f.get("organiser", "")), str(f.get("ends", "")), str(f.get("city", "")),
                                   str(f.get("country", "")), f.get("online") == "yes", f.getlist("sectors"), f.get("diaspora") == "yes")
        except (dealroom.DealError, ValueError) as exc:
            return to("/events", str(exc))
        return to("/events", "Event added. Rebuild the site to show it.")

    @app.post("/events/{event_id}/{action}")
    def events_action(event_id: int, action: str, csrf: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        if action not in ("hide", "show"):
            raise HTTPException(404)
        with session_scope(settings.database_url) as s:
            ev = s.get(Event, event_id) or _missing()
            ev.status = "hidden" if action == "hide" else "published"
        return to("/events", "Saved")

    @app.get("/deals", response_class=HTMLResponse)
    def deals_page(request: Request, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            listings = s.scalars(select(DealListing).order_by(DealListing.created_at.desc()).limit(300)).all()
            owners = {c.id: c for c in s.scalars(select(Contributor).where(Contributor.status == "verified"))}
            requests = s.scalars(select(IntroRequest).order_by(IntroRequest.status.desc(), IntroRequest.created_at.desc()).limit(300)).all()
            return render(request, "deals.html", who, listings=listings, owners=owners, requests=requests,
                          titles={x.id: x.title for x in listings}, countries=dealroom.african_countries(), msg=msg)

    @app.post("/deals/new")
    def deals_new(csrf: str = Form(""), contributor_id: int = Form(0), title: str = Form(""), summary: str = Form(""),
                  sector: str = Form(""), country: str = Form(""), seeking: str = Form(""), size: str = Form(""),
                  diaspora: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        try:
            with session_scope(settings.database_url) as s:
                dealroom.add_listing(s, who, contributor_id, title, summary, sector, country, seeking, size, diaspora == "yes")
        except dealroom.DealError as exc:
            return to("/deals", str(exc))
        return to("/deals", "Listing saved as a draft")

    @app.post("/deals/{listing_id}/{status}")
    def deals_status(listing_id: int, status: str, csrf: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        with session_scope(settings.database_url) as s:
            listing = s.get(DealListing, listing_id) or _missing()
            try:
                dealroom.set_listing_status(s, listing, who, status)
            except dealroom.DealError as exc:
                return to("/deals", str(exc))
        return to("/deals", "Saved. Rebuild the site to update the deal room.")

    @app.post("/intros/{req_id}/{answer}")
    def intro_answer(req_id: int, answer: str, csrf: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        if answer not in ("agreed", "declined"):
            raise HTTPException(404)
        from ..mailer import MailError, get_mailer
        with session_scope(settings.database_url) as s:
            req = s.get(IntroRequest, req_id) or _missing()
            try:
                dealroom.decide_intro(s, req, who, answer == "agreed", get_mailer(settings))
            except (dealroom.DealError, MailError) as exc:
                return to("/deals", str(exc))
        where = "" if settings.newsletter_sending else " (sending is off: emails are in the outbox)"
        return to("/deals", ("Introduction emailed to both sides" if answer == "agreed" else "Requester told politely") + where)

    @app.get("/translations/{brief_id}", response_class=HTMLResponse)
    def translations_page(request: Request, brief_id: int, msg: str = "", who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            brief = s.get(Brief, brief_id) or _missing()
            items = {lang: translate.get_or_new(s, brief, lang) for lang in translate.LANGS}
            issues = {lang: translate.problems(brief, t) for lang, t in items.items()}
            return render(request, "translations.html", who, brief=brief, items=items, issues=issues, langs=translate.LANGS,
                          ai=settings.translate_ai, msg=msg)

    @app.post("/translations/{brief_id}/{lang}/{action}")
    async def translations_action(request: Request, brief_id: int, lang: str, action: str, who: str = Depends(editor)):
        f = await request.form()
        check_csrf(who, str(f.get("csrf", "")))
        path = f"/translations/{brief_id}"
        with session_scope(settings.database_url) as s:
            brief = s.get(Brief, brief_id) or _missing()
            try:
                if action == "save":
                    translate.save(s, brief, lang, {k: f.get(k, "") for k in translate.FIELDS}, who)
                    msg = "Saved as a draft"
                elif action == "approve":
                    translate.approve(s, brief, lang, who)
                    msg = "Approved. It is published at the next site build."
                elif action == "ai":
                    translate.ai_draft(s, brief, lang, settings)
                    msg = "AI draft ready. Check it carefully before approving."
                else:
                    raise HTTPException(404)
            except translate.TranslationError as exc:
                msg = str(exc)
        return to(path, msg)

    @app.get("/plans", response_class=HTMLResponse)
    def plans_page(request: Request, who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            rows = s.scalars(select(PlanRequest).order_by(PlanRequest.created_at.desc()).limit(300)).all()
            return render(request, "plans.html", who, rows=rows, public=settings.plans_public)

    @app.post("/plans/{req_id}/{status}")
    def plans_status(req_id: int, status: str, csrf: str = Form(""), who: str = Depends(editor)):
        check_csrf(who, csrf)
        if status not in ("contacted", "closed", "new"):
            raise HTTPException(404)
        with session_scope(settings.database_url) as s:
            (s.get(PlanRequest, req_id) or _missing()).status = status
        return RedirectResponse("/plans", status_code=303)

    @app.get("/whatsapp", response_class=HTMLResponse)
    def whatsapp_page(request: Request, who: str = Depends(editor)):
        from .. import alerts
        from ..models import Subscriber
        with session_scope(settings.database_url) as s:
            text = alerts.whatsapp_digest(s, settings)
            watchers = s.scalar(select(func.count(Subscriber.id)).where(Subscriber.status == "subscribed", Subscriber.alerts == "daily")) or 0
            return render(request, "whatsapp.html", who, text=text, watchers=watchers)

    @app.get("/newsletter", response_class=HTMLResponse)
    def newsletter_page(request: Request, who: str = Depends(editor)):
        from .. import newsletter
        with session_scope(settings.database_url) as s:
            hook = (f"{settings.public_url.rstrip('/')}/brevo/webhook?token={newsletter.webhook_token(settings.public_secret)}"
                    if settings.public_secret else "")
            return render(request, "newsletter.html", who, counts=newsletter.subscriber_counts(s),
                          stats=newsletter.edition_stats(s), sending=settings.newsletter_sending, hook=hook,
                          limit=settings.email_daily_limit)

    @app.get("/sources", response_class=HTMLResponse)
    def sources(request: Request, who: str = Depends(editor)):
        with session_scope(settings.database_url) as s:
            rows = s.scalars(select(Source).order_by(Source.family, Source.name)).all()
            return render(request, "sources.html", who, sources=rows, today=date.today())

    return app


def _missing():
    raise HTTPException(404, "No such brief")
