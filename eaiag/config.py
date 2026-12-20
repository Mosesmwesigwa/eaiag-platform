"""Settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo


def _float(name: str, default: float) -> float:
    value = os.environ.get(name)
    return float(value) if value else default


def _int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value else default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("EAIAG_DATABASE_URL", "sqlite:///eaiag.db"))
    sources_file: Path = field(default_factory=lambda: Path(os.environ.get("EAIAG_SOURCES_FILE", "sources.yaml")))
    site_dir: Path = field(default_factory=lambda: Path(os.environ.get("EAIAG_SITE_DIR", "site")))
    site_url: str = field(default_factory=lambda: os.environ.get("EAIAG_SITE_URL", "https://eaiag.com"))
    # Claude model used for drafting. Override with EAIAG_MODEL.
    model: str = field(default_factory=lambda: os.environ.get("EAIAG_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: os.environ.get("EAIAG_EFFORT", "medium"))
    # Monthly ceiling for paid AI calls, in US dollars (concept note: US$10 of the US$30 total).
    ai_monthly_budget: float = field(default_factory=lambda: _float("EAIAG_AI_MONTHLY_BUDGET_USD", 10.0))
    drafts_per_run: int = field(default_factory=lambda: _int("EAIAG_DRAFTS_PER_RUN", 8))
    editor_token: str = field(default_factory=lambda: os.environ.get("EAIAG_EDITOR_TOKEN", ""))
    user_agent: str = field(default_factory=lambda: os.environ.get("EAIAG_USER_AGENT", "EAIAG-collector/0.1"))
    # EAIAG Shorts: where videos are written, and whether approved shorts may go to the posting outbox.
    # Story chart animations (Manim), rendered once and reused by every build.
    charts_dir: Path = field(default_factory=lambda: Path(os.environ.get("EAIAG_CHARTS_DIR", "charts")))
    shorts_dir: Path = field(default_factory=lambda: Path(os.environ.get("EAIAG_SHORTS_DIR", "shorts")))
    shorts_posting: bool = field(default_factory=lambda: os.environ.get("EAIAG_SHORTS_POSTING", "off").lower() == "on")
    # Newsletter. Sending is off until the owner sets EAIAG_NEWSLETTER_SENDING=on; until then emails go to a local outbox.
    # Ask EAIAG: free search by default. "on" adds short AI answers inside the AI budget.
    ask_ai: bool = field(default_factory=lambda: os.environ.get("EAIAG_ASK_AI", "off").lower() == "on")
    ask_daily_limit: int = field(default_factory=lambda: _int("EAIAG_ASK_DAILY_LIMIT", 40))
    translate_ai: bool = field(default_factory=lambda: os.environ.get("EAIAG_TRANSLATE_AI", "off").lower() == "on")
    plans_public: bool = field(default_factory=lambda: os.environ.get("EAIAG_PLANS_PUBLIC", "off").lower() == "on")
    newsletter_sending: bool = field(default_factory=lambda: os.environ.get("EAIAG_NEWSLETTER_SENDING", "off").lower() == "on")
    brevo_api_key: str = field(default_factory=lambda: os.environ.get("EAIAG_BREVO_API_KEY", ""))
    sender_email: str = field(default_factory=lambda: os.environ.get("EAIAG_SENDER_EMAIL", "news@eaiag.com"))
    sender_name: str = field(default_factory=lambda: os.environ.get("EAIAG_SENDER_NAME", "EAIAG"))
    email_daily_limit: int = field(default_factory=lambda: _int("EAIAG_EMAIL_DAILY_LIMIT", 300))  # Brevo free tier
    whatsapp_dir: Path = field(default_factory=lambda: Path(os.environ.get("EAIAG_WHATSAPP_DIR", "whatsapp")))
    email_outbox: Path = field(default_factory=lambda: Path(os.environ.get("EAIAG_EMAIL_OUTBOX", "email-outbox")))
    # Public sign-up service (separate from the newsroom), and the secret that signs its links.
    public_url: str = field(default_factory=lambda: os.environ.get("EAIAG_PUBLIC_URL", "http://127.0.0.1:8081"))
    # Static-only hosting (GitHub Actions + Cloudflare Pages): set EAIAG_PUBLIC_URL to empty. Forms that need the
    # public service are then left off the site, and the newsletter sign-up posts to Brevo's free embedded form.
    signup_url: str = field(default_factory=lambda: os.environ.get("EAIAG_SIGNUP_URL", ""))
    public_secret: str = field(default_factory=lambda: os.environ.get("EAIAG_PUBLIC_SECRET", ""))
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Africa/Nairobi"))


def get_settings() -> Settings:
    return Settings()
