"""Database tables."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Source(Base):
    """A registered source. Only sources whose terms permit monitoring are added."""

    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    kind: Mapped[str] = mapped_column(String(20), default="rss")
    family: Mapped[str] = mapped_column(String(60), default="media")
    publisher: Mapped[str] = mapped_column(String(200), default="")
    permitted_use: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


class Item(Base):
    """One collected entry from a source, before drafting."""

    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("url"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    url: Mapped[str] = mapped_column(String(1000))
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    sectors: Mapped[list] = mapped_column(JSON, default=list)
    countries: Mapped[list] = mapped_column(JSON, default=list)
    region: Mapped[str] = mapped_column(String(40), default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    # new -> shortlisted -> drafted | skipped | duplicate
    status: Mapped[str] = mapped_column(String(20), default="new")
    source: Mapped[Source] = relationship()


class Brief(Base):
    """An AI-drafted brief that an editor must approve before publication."""

    __tablename__ = "briefs"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"), nullable=True)
    headline: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    reported_fact: Mapped[str] = mapped_column(Text, default="")
    claim: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[str] = mapped_column(Text, default="")
    sectors: Mapped[list] = mapped_column(JSON, default=list)
    countries: Mapped[list] = mapped_column(JSON, default=list)
    region: Mapped[str] = mapped_column(String(40), default="")
    stage: Mapped[str] = mapped_column(String(20), default="")
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline_note: Mapped[str] = mapped_column(String(200), default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)  # [{"title", "url", "publisher"}]
    explore_links: Mapped[list] = mapped_column(JSON, default=list)  # optional further reading added by editors
    label: Mapped[str] = mapped_column(String(20), default="reported")  # reported | contributor | company
    checks: Mapped[list] = mapped_column(JSON, default=list)  # [{"result": "pass|warn|fail", "text": ...}]
    needs_specialist: Mapped[bool] = mapped_column(Boolean, default=False)
    specialist_signed_by: Mapped[str] = mapped_column(String(100), default="")
    # pending -> approved | changes | rejected ; approved -> published
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    editor_note: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[str] = mapped_column(String(100), default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edition_id: Mapped[int | None] = mapped_column(ForeignKey("editions.id"), nullable=True)
    ai_model: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    corrections: Mapped[list] = mapped_column(JSON, default=list)  # [{"date", "text"}]
    # Set only for submissions from a verified contributor or company.
    contributor_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id"), nullable=True)
    byline: Mapped[str] = mapped_column(String(200), default="")
    disclosure: Mapped[str] = mapped_column(String(300), default="")
    submitted_text: Mapped[str] = mapped_column(Text, default="")
    item: Mapped[Item | None] = relationship()


class Edition(Base):
    __tablename__ = "editions"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)  # e.g. 2026-12-22-tue
    kind: Mapped[str] = mapped_column(String(10))  # tue | fri | day
    focus: Mapped[str] = mapped_column(String(100))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Optional newsletter sponsor, always shown as sponsored. Sponsors never choose or edit the stories.
    sponsor_name: Mapped[str] = mapped_column(String(100), default="")
    sponsor_url: Mapped[str] = mapped_column(String(300), default="")


class AiSpend(Base):
    """Budget ledger. A row is reserved before each paid call and settled after it."""

    __tablename__ = "ai_spend"
    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    purpose: Mapped[str] = mapped_column(String(60))
    model: Mapped[str] = mapped_column(String(60))
    reserved_usd: Mapped[float] = mapped_column(Float)
    actual_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(Text, default="")


class Short(Base):
    """One EAIAG Short (video, carousel and captions) cut from published briefs."""

    __tablename__ = "shorts"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True)  # YYYY-MM-DD-HHMM (EAT slot)
    segment: Mapped[str] = mapped_column(String(60))
    fmt: Mapped[str] = mapped_column(String(20))
    brief_ids: Mapped[list] = mapped_column(JSON, default=list)
    folder: Mapped[str] = mapped_column(String(300), default="")
    # rendered -> approved | rejected ; approved -> exported (copied to the outbox for posting)
    status: Mapped[str] = mapped_column(String(20), default="rendered", index=True)
    reviewed_by: Mapped[str] = mapped_column(String(100), default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Subscriber(Base):
    """A newsletter reader: email, optional name and interests. Signing up is the request to receive it."""

    __tablename__ = "subscribers"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100), default="")
    sectors: Mapped[list] = mapped_column(JSON, default=list)
    countries: Mapped[list] = mapped_column(JSON, default=list)
    language: Mapped[str] = mapped_column(String(5), default="en")
    # Watchlist: words such as company names or topics. Alerts: "off" or "daily".
    watch: Mapped[list] = mapped_column(JSON, default=list)
    alerts: Mapped[str] = mapped_column(String(10), default="off")
    last_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="subscribed", index=True)  # subscribed | unsubscribed
    subscribed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailSend(Base):
    """One edition email to one subscriber, with what the email provider reported back."""

    __tablename__ = "email_sends"
    __table_args__ = (UniqueConstraint("edition_id", "subscriber_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("editions.id"), index=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("subscribers.id"))
    message_id: Mapped[str] = mapped_column(String(200), default="", index=True)
    status: Mapped[str] = mapped_column(String(20), default="sent")  # sent | delivered | bounced | spam | failed
    opens: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    clicked_links: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(String(300), default="")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Contributor(Base):
    """A registered contributor or a company that writes about its own business.

    Only an editor can mark someone verified, after checking who they are. Until then
    they cannot submit. Verified contributors have accepted terms that make them
    responsible for the accuracy of what they submit.
    """

    __tablename__ = "contributors"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), default="contributor")  # contributor | company
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    organisation: Mapped[str] = mapped_column(String(160), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    about: Mapped[str] = mapped_column(Text, default="")
    # pending -> verified | declined ; verified -> suspended
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    terms_version: Mapped[str] = mapped_column(String(20), default="")
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str] = mapped_column(String(100), default="")
    verified_how: Mapped[str] = mapped_column(String(300), default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertSend(Base):
    """One alert email: the stories that matched a reader's sectors, countries or watch words."""

    __tablename__ = "alert_sends"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("subscribers.id"), index=True)
    brief_ids: Mapped[list] = mapped_column(JSON, default=list)
    message_id: Mapped[str] = mapped_column(String(200), default="")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Ad(Base):
    """A labelled sponsor placement. Ads never affect which stories are chosen or how they rank."""

    __tablename__ = "ads"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)  # used in /go/<code> and QR codes
    advertiser: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(String(300), default="")
    url: Mapped[str] = mapped_column(String(500))  # can change at any time; printed QR codes keep working
    slot: Mapped[str] = mapped_column(String(20), default="home")  # home | sector | opportunities | newsletter
    sector: Mapped[str] = mapped_column(String(40), default="")
    package: Mapped[str] = mapped_column(String(40), default="")  # e.g. single edition, monthly, sector partner
    price_usd: Mapped[int] = mapped_column(Integer, default=0)
    starts: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | live | paused | ended
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdClick(Base):
    """One click or QR scan. No reader details are stored: only when, and through which channel."""

    __tablename__ = "ad_clicks"
    id: Mapped[int] = mapped_column(primary_key=True)
    ad_id: Mapped[int] = mapped_column(ForeignKey("ads.id"), index=True)
    via: Mapped[str] = mapped_column(String(20), default="web")  # web | qr | email | social
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Event(Base):
    """A conference, summit, workshop or deadline-driven event for the calendar. Editors add them."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    organiser: Mapped[str] = mapped_column(String(160), default="")
    starts: Mapped[date] = mapped_column(Date, index=True)
    ends: Mapped[date | None] = mapped_column(Date, nullable=True)
    city: Mapped[str] = mapped_column(String(100), default="")
    country: Mapped[str] = mapped_column(String(60), default="")  # empty for online or worldwide
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    url: Mapped[str] = mapped_column(String(500))  # the organiser's official page
    sectors: Mapped[list] = mapped_column(JSON, default=list)
    diaspora: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="published")  # published | hidden
    added_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DealListing(Base):
    """A deal room listing for a verified company. Contact details are never shown publicly."""

    __tablename__ = "deal_listings"
    id: Mapped[int] = mapped_column(primary_key=True)
    contributor_id: Mapped[int] = mapped_column(ForeignKey("contributors.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    sector: Mapped[str] = mapped_column(String(40), default="")
    country: Mapped[str] = mapped_column(String(60), default="")
    seeking: Mapped[str] = mapped_column(String(160), default="")  # e.g. equity partner, offtaker, distributor
    size: Mapped[str] = mapped_column(String(80), default="")  # as stated by the company
    diaspora: Mapped[bool] = mapped_column(Boolean, default=False)  # open to diaspora investors
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | live | closed
    added_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IntroRequest(Base):
    """A request to be introduced to a deal room company. Contacts are shared only when both agree."""

    __tablename__ = "intro_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("deal_listings.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    organisation: Mapped[str] = mapped_column(String(160), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    # pending -> introduced | declined
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    decided_by: Mapped[str] = mapped_column(String(100), default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Translation(Base):
    """An editor-approved translation of a published brief. The English brief stays the original."""

    __tablename__ = "translations"
    __table_args__ = (UniqueConstraint("brief_id", "lang"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("briefs.id"), index=True)
    lang: Mapped[str] = mapped_column(String(5))  # fr | pt | sw | ar
    headline: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    reported_fact: Mapped[str] = mapped_column(Text, default="")
    claim: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | approved
    made_by: Mapped[str] = mapped_column(String(20), default="editor")  # editor | ai
    approved_by: Mapped[str] = mapped_column(String(100), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PlanRequest(Base):
    """A request for the Team or Research plan. EAIAG follows up and invoices by hand; no online payment."""

    __tablename__ = "plan_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan: Mapped[str] = mapped_column(String(20))  # team | research
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    organisation: Mapped[str] = mapped_column(String(160), default="")
    seats: Mapped[int] = mapped_column(Integer, default=1)
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="new")  # new | contacted | closed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
