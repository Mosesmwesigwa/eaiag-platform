"""The small public service behind the site's sign-up form.

It is separate from the newsroom app: readers never reach editor pages. It stores only what a
reader typed (email, optional name, interests) and rate-limits sign-ups per address.
"""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, PackageLoader, select_autoescape

from .. import newsletter, taxonomy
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

    def limited(key: str) -> bool:
        now, q = time.monotonic(), recent[key]
        while q and now - q[0] > WINDOW_SECONDS:
            q.popleft()
        q.append(now)
        return len(q) > MAX_PER_WINDOW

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
                newsletter.subscribe(s, address, name, form_data.getlist("sectors"), form_data.getlist("countries"))
        return page("You're subscribed", "subscribed")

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
