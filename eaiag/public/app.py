"""The small public service behind the site's sign-up form.

It is separate from the newsroom app: readers never reach editor pages. It stores only what a
reader typed (email, optional name, interests) and rate-limits sign-ups per address.
"""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, PackageLoader, select_autoescape

from .. import ads, ask as ask_module, contributors, dealroom, newsletter, plans, taxonomy
from ..config import Settings, get_settings
from ..db import init_db, session_scope

WINDOW_SECONDS, MAX_PER_WINDOW = 3600, 5


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if not settings.public_secret:
        raise RuntimeError("Set EAIAG_PUBLIC_SECRET before starting the public service")
    init_db(settings.database_url)
    app = FastAPI(title="EAIAG", docs_url=None, redoc_url=None, openapi_url=None)
    env = Environment(loader=PackageLoader("eaiag", "templates/public"), autoescape=select_autoescape(["html"]))
    recent: dict[str, deque] = defaultdict(deque)  # in memory only; nothing about the visitor is stored

    def page(title: str, body: str, status: int = 200, **extra) -> HTMLResponse:
        return HTMLResponse(env.get_template("page.html").render(title=title, body=body, site_url=settings.site_url, **extra),
                            status_code=status)

    def limited(key: str, maximum: int = MAX_PER_WINDOW) -> bool:
        now, q = time.monotonic(), recent[key]
        while q and now - q[0] > WINDOW_SECONDS:
            q.popleft()
        q.append(now)
        return len(q) > maximum

    @app.get("/subscribe", response_class=HTMLResponse)
    def form():
        return HTMLResponse(env.get_template("subscribe.html").render(
            site_url=settings.site_url, sectors=taxonomy.SECTORS,
            countries=sorted(c for c in taxonomy.COUNTRIES if c not in taxonomy.ALIASES)))

    @app.post("/subscribe", response_class=HTMLResponse)
    async def subscribe(request: Request, email: str = Form(""), name: str = Form(""), website: str = Form("")):
        form_data = await request.form()
        if website:  # hidden field that only bots fill in
            return page("You're subscribed", "subscribed")
        try:
            address = newsletter.normalise_email(email)
        except newsletter.SignupError as exc:
            return page("Please check your email address", str(exc), 400)
        if not limited(address):
            with session_scope(settings.database_url) as s:
                newsletter.subscribe(s, address, name, form_data.getlist("sectors"), form_data.getlist("countries"),
                                     watch=newsletter.parse_watch(str(form_data.get("watch", ""))),
                                     alerts=True if form_data.get("alerts") == "daily" else None)
        return page("You're subscribed", "subscribed")

    countries = sorted(c for c in taxonomy.COUNTRIES if c not in taxonomy.ALIASES)

    def contribute_page(error: str = "", status: int = 200, **values) -> HTMLResponse:
        return HTMLResponse(env.get_template("contribute.html").render(
            site_url=settings.site_url, kinds=contributors.KINDS, terms_version=contributors.TERMS_VERSION,
            error=error, v=values), status_code=status)

    @app.get("/contribute", response_class=HTMLResponse)
    def contribute_form():
        return contribute_page()

    @app.get("/contribute/terms", response_class=HTMLResponse)
    def contribute_terms():
        return HTMLResponse(env.get_template("contributor_terms.html").render(
            site_url=settings.site_url, terms_version=contributors.TERMS_VERSION))

    @app.post("/contribute", response_class=HTMLResponse)
    def contribute(kind: str = Form("contributor"), name: str = Form(""), email: str = Form(""),
                   organisation: str = Form(""), website: str = Form(""), about: str = Form(""),
                   terms: str = Form(""), website2: str = Form("")):
        if website2:  # hidden field that only bots fill in
            return page("Thank you", "applied")
        if limited(f"apply:{email.strip().lower()}"):
            return page("Thank you", "applied")
        try:
            with session_scope(settings.database_url) as s:
                contributors.apply(s, kind, name, email, organisation, website, about, terms == "yes")
        except contributors.ContributorError as exc:
            return contribute_page(str(exc), 400, kind=kind, name=name, email=email, organisation=organisation,
                                   website=website, about=about)
        return page("Thank you", "applied")

    @app.get("/submit", response_class=HTMLResponse)
    def submit_form(c: int = 0, t: str = ""):
        with session_scope(settings.database_url) as s:
            person = contributors.from_token(s, settings.public_secret, c, t)
            if person is None:
                return page("This link is not valid", "Use the submission link an EAIAG editor sent you.", 403)
            return HTMLResponse(env.get_template("submit.html").render(
                site_url=settings.site_url, person=person, c=c, t=t, sectors=taxonomy.SECTORS,
                countries=countries, error="", v={}))

    @app.post("/submit", response_class=HTMLResponse)
    async def submit(request: Request, c: int = 0, t: str = ""):
        form_data = await request.form()
        if limited(f"submit:{c}"):
            return page("Please wait", "You have sent several submissions this hour. Please try again later.", 429)
        with session_scope(settings.database_url) as s:
            person = contributors.from_token(s, settings.public_secret, c, t)
            if person is None:
                return page("This link is not valid", "Use the submission link an EAIAG editor sent you.", 403)
            v = {k: str(form_data.get(k, "")) for k in ("headline", "text", "link", "deadline", "disclosure")}
            try:
                contributors.submit(s, person, v["headline"], v["text"], form_data.getlist("sectors"),
                                    form_data.getlist("countries"), v["link"], v["deadline"], v["disclosure"])
            except (contributors.ContributorError, ValueError) as exc:
                return HTMLResponse(env.get_template("submit.html").render(
                    site_url=settings.site_url, person=person, c=c, t=t, sectors=taxonomy.SECTORS,
                    countries=countries, error=str(exc), v=v), status_code=400)
        return page("Submission received", "submitted")

    @app.get("/ask", response_class=HTMLResponse)
    def ask(q: str = "", request: Request = None):
        q = q.strip()[:300]
        result = None
        if q:
            client_ip = request.client.host if request and request.client else "anon"
            if limited(f"ask:{client_ip}", 30):
                return page("Please wait", "You have asked several questions this hour. Please try again later.", 429)
            with session_scope(settings.database_url) as s:
                result = ask_module.ask(s, q, settings)
                stories = [{"id": b.id, "headline": b.headline, "summary": b.summary, "label": b.label,
                            "countries": b.countries, "approved_at": b.approved_at} for b in result.stories]
        return HTMLResponse(env.get_template("ask.html").render(
            site_url=settings.site_url, q=q, result=result, stories=stories if q else [], labels=taxonomy.LABELS))

    def plans_page(error: str = "", status: int = 200) -> HTMLResponse:
        if not settings.plans_public:
            raise HTTPException(404)
        return HTMLResponse(env.get_template("plans.html").render(site_url=settings.site_url, plans=plans.PLANS, error=error),
                            status_code=status)

    @app.get("/plans", response_class=HTMLResponse)
    def plans_get():
        return plans_page()

    @app.post("/plans", response_class=HTMLResponse)
    def plans_post(plan: str = Form(""), name: str = Form(""), email: str = Form(""), organisation: str = Form(""),
                   seats: str = Form("1"), message: str = Form(""), website: str = Form("")):
        if not settings.plans_public:
            raise HTTPException(404)
        if website or limited(f"plan:{email.strip().lower()}"):
            return page("Request received", "plan")
        try:
            with session_scope(settings.database_url) as s:
                plans.request(s, plan, name, email, organisation, seats, message)
        except plans.PlanError as exc:
            return plans_page(str(exc), 400)
        return page("Request received", "plan")

    @app.post("/intro", response_class=HTMLResponse)
    def intro(l: int = 0, name: str = Form(""), email: str = Form(""), organisation: str = Form(""),
              message: str = Form(""), website: str = Form("")):
        if website or limited(f"intro:{email.strip().lower()}"):
            return page("Request received", "intro")
        try:
            with session_scope(settings.database_url) as s:
                dealroom.request_intro(s, l, name, email, organisation, message)
        except dealroom.DealError as exc:
            return page("We couldn't send your request", str(exc), 400)
        return page("Request received", "intro")

    @app.get("/go/{code}")
    def go(code: str, v: str = "web"):
        """Tracked link and dynamic QR code target: count the click, then send the reader on."""
        with session_scope(settings.database_url) as s:
            ad = ads.record_click(s, code[:16], v)
            target = ad.url if ad is not None and ad.status != "ended" else settings.site_url
        return RedirectResponse(target, status_code=302)

    @app.get("/unsubscribe", response_class=HTMLResponse)
    def unsubscribe_form(s: int = 0, t: str = ""):
        return page("Unsubscribe", "unsubscribe", s=s, t=t)

    @app.post("/unsubscribe", response_class=HTMLResponse)
    def unsubscribe(s: int = 0, t: str = ""):
        """One click, also used by mail apps through the List-Unsubscribe-Post header."""
        with session_scope(settings.database_url) as session:
            sub = newsletter.unsubscribe(session, settings.public_secret, s, t)
        if sub is None:
            return page("This link is not valid", "Use the unsubscribe link in your latest EAIAG email.", 400)
        return page("You're unsubscribed", "unsubscribed")

    @app.post("/brevo/webhook")
    async def webhook(request: Request, token: str = ""):
        expected = newsletter.webhook_token(settings.public_secret)
        if not hmac.compare_digest(expected, token):
            raise HTTPException(403)
        data = await request.json()
        events = data if isinstance(data, list) else [data]
        with session_scope(settings.database_url) as s:
            matched = sum(newsletter.record_event(s, e) for e in events[:500] if isinstance(e, dict))
        return {"received": len(events), "matched": matched}

    return app
