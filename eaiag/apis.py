"""Readers for free official APIs and open indexes.

Each reader turns one API response into plain entries (title, link, summary, published),
so the collector can tag, rank and de-duplicate them like RSS items. Every reader keeps
only metadata and the link to the original: no article text is copied.

All of these are free. Some ask for a free key or name, read from the environment:
  EAIAG_CONTACT_EMAIL      Crossref "polite pool" contact (optional)
  EAIAG_OPENALEX_KEY       free OpenAlex account key (US$1 of free use a day)
  EAIAG_RELIEFWEB_APPNAME  ReliefWeb appname, requested free from ReliefWeb
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl

import feedparser


@dataclass
class Entry:
    title: str
    link: str
    summary: str = ""
    published: datetime | None = None
    lead: bool = False  # a pointer to someone else's article: editors find the primary source first


class ApiNotReady(RuntimeError):
    """The API needs a free key or name that is not set yet."""


def _date(value: str | None, *formats: str) -> datetime | None:
    if not value:
        return None
    for fmt in formats:
        try:
            return datetime.strptime(value[: len(datetime(2000, 1, 1).strftime(fmt))], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _with_params(url: str, **params: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query.update({k: v for k, v in params.items() if v})
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def prepare_url(kind: str, url: str) -> str:
    """Add the free keys an API asks for. Raises ApiNotReady when one is missing."""
    if kind == "openalex":
        key = os.environ.get("EAIAG_OPENALEX_KEY", "")
        if not key:
            raise ApiNotReady("OpenAlex needs a free account key in EAIAG_OPENALEX_KEY")
        return _with_params(url, api_key=key)
    if kind == "crossref":
        return _with_params(url, mailto=os.environ.get("EAIAG_CONTACT_EMAIL", ""))
    if kind == "reliefweb":
        name = os.environ.get("EAIAG_RELIEFWEB_APPNAME", "")
        if not name:
            raise ApiNotReady("ReliefWeb needs a free appname in EAIAG_RELIEFWEB_APPNAME")
        return _with_params(url, appname=name)
    return url


def gdelt(raw: bytes) -> list[Entry]:
    """GDELT DOC 2.0 article list (mode=artlist&format=json). Titles and links to world media."""
    data = json.loads(raw or b"{}")
    return [Entry(a.get("title", ""), a.get("url", ""), published=_date(a.get("seendate"), "%Y%m%dT%H%M%SZ"), lead=True)
            for a in data.get("articles", [])]


def worldbank(raw: bytes) -> list[Entry]:
    """World Bank search API (procurement notices or news). Facts and a link only."""
    data = json.loads(raw or b"{}")
    rows = data.get("procnotices") or data.get("documents") or data.get("news") or []
    if isinstance(rows, dict):
        rows = [v for v in rows.values() if isinstance(v, dict)]
    entries = []
    for r in rows:
        title = r.get("bid_description") or r.get("project_name") or r.get("title") or r.get("display_title") or ""
        if isinstance(title, dict):
            title = title.get("cdata!", "") or ""
        country = r.get("project_ctry_name") or r.get("countryshortname") or ""
        deadline = r.get("submission_deadline_date") or r.get("submission_date") or ""
        summary = " ".join(p for p in [
            r.get("notice_type", ""), f"Country: {country}." if country else "",
            f"Project: {r['project_name']}." if r.get("project_name") and r.get("project_name") != title else "",
            f"Submission deadline: {deadline}." if deadline else ""] if p)
        link = r.get("url") or r.get("noticeurl") or ""
        if not link and r.get("id"):
            link = f"https://projects.worldbank.org/en/projects-operations/procurement-detail/{r['id']}"
        entries.append(Entry(str(title), link, summary,
                             _date(r.get("noticedate") or r.get("lnchdt") or r.get("docdt"), "%d-%b-%Y", "%Y-%m-%d")))
    return entries


def openalex(raw: bytes) -> list[Entry]:
    """OpenAlex works (CC0 metadata). Research titles linked to their landing page."""
    data = json.loads(raw or b"{}")
    entries = []
    for w in data.get("results", []):
        loc = w.get("primary_location") or {}
        link = loc.get("landing_page_url") or w.get("doi") or w.get("id") or ""
        entries.append(Entry(w.get("display_name") or w.get("title") or "", link, "Research paper.",
                             _date(w.get("publication_date"), "%Y-%m-%d")))
    return entries


def crossref(raw: bytes) -> list[Entry]:
    """Crossref works. Bibliographic metadata and the DOI link; abstracts are not copied."""
    data = json.loads(raw or b"{}")
    entries = []
    for w in (data.get("message") or {}).get("items", []):
        parts = ((w.get("issued") or {}).get("date-parts") or [[None]])[0]
        published = datetime(parts[0], (parts[1:2] or [1])[0], (parts[2:3] or [1])[0], tzinfo=timezone.utc) if parts and parts[0] else None
        title = (w.get("title") or [""])[0]
        entries.append(Entry(title, w.get("URL", ""), f"Research: {(w.get('container-title') or [''])[0]}".strip(": "), published))
    return entries


def reliefweb(raw: bytes) -> list[Entry]:
    """ReliefWeb reports. Each report keeps its own publisher's terms: treat as a lead."""
    data = json.loads(raw or b"{}")
    entries = []
    for row in data.get("data", []):
        f = row.get("fields", {})
        sources = ", ".join(s.get("name", "") for s in f.get("source", []) if isinstance(s, dict))
        entries.append(Entry(f.get("title", ""), f.get("url_alias") or f.get("url") or "",
                             f"Published by {sources}." if sources else "",
                             _date((f.get("date") or {}).get("created"), "%Y-%m-%dT%H:%M:%S"), lead=True))
    return entries


def federal_register(raw: bytes) -> list[Entry]:
    """US Federal Register documents (US government works are public domain)."""
    data = json.loads(raw or b"{}")
    return [Entry(d.get("title", ""), d.get("html_url", ""), d.get("abstract") or "",
                  _date(d.get("publication_date"), "%Y-%m-%d")) for d in data.get("results", [])]


def atom_or_rss(raw: bytes) -> list[Entry]:
    """arXiv and other Atom APIs. feedparser reads them like feeds."""
    feed = feedparser.parse(raw)
    out = []
    for e in feed.entries:
        parsed = e.get("published_parsed") or e.get("updated_parsed")
        out.append(Entry(e.get("title", ""), e.get("link", ""), e.get("summary", ""),
                         datetime(*parsed[:6], tzinfo=timezone.utc) if parsed else None))
    return out


READERS = {
    "gdelt": gdelt, "worldbank": worldbank, "openalex": openalex, "crossref": crossref,
    "reliefweb": reliefweb, "federal_register": federal_register, "arxiv": atom_or_rss,
}

# Official APIs whose published terms grant programmatic access. robots.txt is written for
# crawlers of web pages; these hosts invite API clients under their own rate limits.
API_TERMS_GRANT_ACCESS = {"arxiv"}

# Free APIs ask clients to space their calls. The collector waits this long between calls to a host.
MIN_SECONDS_BETWEEN_CALLS = {"api.gdeltproject.org": 5.0, "export.arxiv.org": 3.0, "api.crossref.org": 1.0}
