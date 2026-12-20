"""Team and Research plans, switched off until the owner decides to sell them.

News, company listings and opportunities always stay free. With EAIAG_PLANS_PUBLIC=on the site
shows a plans page and a request form. There is no online payment: EAIAG replies to each request
and invoices by hand, so no paid payment service is needed.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .db import audit
from .models import PlanRequest
from .newsletter import SignupError, normalise_email

PLANS = {
    "free": {"name": "Free", "price": "US$0", "per": "always", "items": [
        "Every story, edition and opportunity", "Tuesday and Friday newsletter", "Watch list and daily alerts",
        "Basic company listing", "Ask EAIAG search"]},
    "team": {"name": "Team", "price": "About US$25", "per": "per person a month", "items": [
        "Everything in Free", "Shared watch lists for your team", "Opportunity and deadline exports",
        "Priority deal room introductions", "Invoice billing"]},
    "research": {"name": "Research and data", "price": "On request", "per": "per project", "items": [
        "Custom sector or country briefings", "Data extracts from EAIAG's archive", "Briefings for boards and investors"]},
}


class PlanError(ValueError):
    pass


def request(session: Session, plan: str, name: str, email: str, organisation: str = "", seats: str = "1",
            message: str = "") -> PlanRequest:
    if plan not in ("team", "research"):
        raise PlanError("Choose Team or Research")
    name = " ".join(str(name or "").split())[:120]
    if not name:
        raise PlanError("Please give your name")
    try:
        address = normalise_email(email)
    except SignupError as exc:
        raise PlanError(str(exc)) from exc
    try:
        n = max(1, min(500, int(seats or 1)))
    except ValueError:
        n = 1
    req = PlanRequest(plan=plan, name=name, email=address, organisation=" ".join(str(organisation).split())[:160],
                      seats=n, message=str(message or "").strip()[:2000])
    session.add(req)
    session.flush()
    audit(session, "public", "plan_request", f"request {req.id} {plan}")
    return req
