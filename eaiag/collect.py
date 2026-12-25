"""Collect items from registered feeds, remove duplicates, tag and rank them.

Everything here runs locally without paid AI calls.
"""

from __future__ import annotations

import hashlib
import html
import logging
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import apis, freshness, taxonomy
from .models import Item, Source

log = logging.getLogger(__name__)

TRACKING_PARAMS = re.compile(r"^(utm_|fbclid|gclid|mc_)", re.IGNORECASE)
TAGS = re.compile(r"<[^>]+>")
SPACES = re.compile(r"\s+")


def normalise_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not TRACKING_PARAMS.match(k)])
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", query, ""))


def clean_text(value: str) -> str:
    return SPACES.sub(" ", html.unescape(TAGS.sub(" ", value or ""))).strip()


def content_hash(title: str, summary: str) -> str:
    basis = re.sub(r"[^a-z0-9 ]", "", f"{title} {summary[:300]}".lower())
    return hashlib.sha256(SPACES.sub(" ", basis).encode()).hexdigest()


def score_item(title: str, summary: str, sectors: list[str], countries: list[str], published: datetime | None, now: datetime) -> float:
    """Rank by commercial relevance, urgency and evidence before any AI credits are spent."""
    text = f"{title} {summary}"
    score = 0.0
    score += 2.0 * min(len(sectors), 2)
    # Direct African link, or, for a world story, how many markets that matter to Africa it touches.
    score += 1.5 if countries else (1.0 if taxonomy.africa_region(text) else 0.5 * min(taxonomy.market_signals(text), 3))
    score += 3.0 if taxonomy.is_opportunity(text) else 0.0
    score += 1.0 if re.search(r"(US\$|USD|\$|€|£|KES|UGX|NGN|ZAR)\s?\d", text) else 0.0
    if published:
        age_days = max((now - published).total_seconds() / 86400, 0)
        score += max(0.0, 2.0 - age_days / 2)  # fresher is better, fades over four days
    return round(score, 2)


def _feed_entries(raw: bytes) -> list[apis.Entry]:
    return apis.atom_or_rss(raw)


@dataclass
class CollectResult:
    source: str
    new: int = 0
    duplicates: int = 0
    leads: int = 0
    error: str = ""


class Collector:
    def __init__(self, session: Session, user_agent: str, client: httpx.Client | None = None, respect_robots: bool = True):
        self.session = session
        self.user_agent = user_agent
        self.client = client or httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": user_agent})
        self.respect_robots = respect_robots
        self._robots: dict[str, RobotFileParser] = {}
        self._last_call: dict[str, float] = {}
        self.sleep = time.sleep

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        parser = self._robots.get(base)
        if parser is None:
            parser = RobotFileParser()
            try:
                response = self.client.get(f"{base}/robots.txt")
                parser.parse(response.text.splitlines() if response.status_code == 200 else [])
            except httpx.HTTPError:
                parser.parse([])
            self._robots[base] = parser
        return parser.can_fetch(self.user_agent, url)

    def fetch(self, url: str) -> bytes:
        host = urlsplit(url).netloc
        wait = apis.MIN_SECONDS_BETWEEN_CALLS.get(host, 0) - (time.monotonic() - self._last_call.get(host, -1e9))
        if wait > 0:
            self.sleep(wait)
        self._last_call[host] = time.monotonic()
        response = self.client.get(url)
        response.raise_for_status()
        return response.content

    def collect_source(self, source: Source, now: datetime | None = None) -> CollectResult:
        now = now or datetime.now(timezone.utc)
        result = CollectResult(source.key)
        if not source.active:
            result.error = "inactive source"
            return result
        if source.kind != "rss" and source.kind not in apis.READERS:
            result.error = f"kind {source.kind} is not supported yet"
            return result
        try:
            url = apis.prepare_url(source.kind, source.url)
        except apis.ApiNotReady as exc:
            result.error = source.last_error = str(exc)
            return result
        if source.kind not in apis.API_TERMS_GRANT_ACCESS and not self.allowed(source.url):
            result.error = "robots.txt does not allow collection"
            source.last_error = result.error
            return result
        try:
            raw = self.fetch(url)
            entries = apis.READERS[source.kind](raw) if source.kind in apis.READERS else _feed_entries(raw)
        except (httpx.HTTPError, ValueError) as exc:
            result.error = str(exc)[:300]
            source.last_error = result.error
            return result

        known_urls = set(self.session.scalars(select(Item.url)))
        recent_hashes = set(self.session.scalars(select(Item.content_hash).where(Item.collected_at >= now - timedelta(days=14))))
        for entry in entries:
            link = urljoin(source.url, entry.link or "")
            title = clean_text(entry.title)
            if not entry.link or not title or not link.startswith(("http://", "https://")):
                continue
            url = normalise_url(link)
            summary = clean_text(entry.summary)
            digest = content_hash(title, summary)
            if url in known_urls:
                continue
            published = entry.published
            text = f"{title} {summary}"
            sectors = taxonomy.classify_sectors(text)
            countries = taxonomy.find_countries(text)
            item = Item(
                source_id=source.id, url=url, title=title, summary=summary, published_at=published,
                collected_at=now, content_hash=digest, sectors=sectors, countries=countries,
                region=taxonomy.region_for(countries, text),
                score=score_item(title, summary, sectors, countries, published, now),
                status="duplicate" if digest in recent_hashes else ("lead" if entry.lead else "new"),
            )
            self.session.add(item)
            known_urls.add(url)
            if item.status == "lead":
                result.leads += 1
            elif item.status == "duplicate":
                result.duplicates += 1
            else:
                recent_hashes.add(digest)
                result.new += 1
        source.last_collected_at = now
        source.last_error = ""
        return result

    def collect_all(self) -> list[CollectResult]:
        results = []
        for source in self.session.scalars(select(Source).where(Source.active.is_(True))):
            res = self.collect_source(source)
            log.info("%s: %d new, %d leads, %d duplicates %s", res.source, res.new, res.leads, res.duplicates, res.error)
            results.append(res)
        return results


def shortlist(session: Session, limit: int, min_score: float = 3.0, world_share: float = 0.6,
              now: datetime | None = None) -> list[Item]:
    """Mark the best new items for drafting. World business news leads (owner, Dec 2026).

    `world_share` of the run goes to world stories that move markets African businesses trade in,
    and the rest to stories about Africa. If one side is short, the other fills the space.
    No source supplies more than a quarter of a run (at least two), so one busy feed cannot fill it.
    Old news, items with no sector and world stories with no market signal are skipped.
    """
    from .discovery import fingerprint

    now = now or datetime.now(timezone.utc)
    candidates = session.scalars(
        select(Item).join(Source).where(Source.active.is_(True), Item.status == "new").order_by(Item.score.desc(), Item.collected_at.desc())
    ).all()
    per_source = max(2, limit // 4)
    seen: set[str] = set()
    world: list[Item] = []
    africa: list[Item] = []
    for item in candidates:
        if freshness.item_problem(item, now):
            item.status = "skipped"
            continue
        text = f"{item.title} {item.summary}"
        region = taxonomy.africa_region(text)
        if not region:
            if not taxonomy.is_global_market(text):
                item.status = "skipped"
                continue
            region = taxonomy.GLOBAL
        item.region = region
        item.countries = taxonomy.find_countries(text)
        item.sectors = taxonomy.classify_sectors(text)
        if not item.sectors or item.score < min_score:
            item.status = "skipped"
            continue
        key = fingerprint(item.title)
        if key and key in seen:
            item.status = "duplicate"
            continue
        if key:
            seen.add(key)
        (world if region == taxonomy.GLOBAL else africa).append(item)

    chosen: list[Item] = []
    used: dict[int, int] = {}

    def take(items: list[Item], room: int) -> None:
        for item in items:
            if room <= 0:
                return
            if item in chosen or used.get(item.source_id, 0) >= per_source:
                continue
            used[item.source_id] = used.get(item.source_id, 0) + 1
            chosen.append(item)
            room -= 1

    take(world, math.ceil(limit * world_share))
    take(africa, limit - len(chosen))
    take(world, limit - len(chosen))
    for item in chosen:
        item.status = "shortlisted"
    return chosen
