"""Offline discovery preview. No network, writes, AI credentials or publication."""
import json
import re
import sys
from datetime import timedelta, timezone
from urllib.parse import urlsplit

from . import taxonomy as tags


def fingerprint(title):
    words = re.findall(r"\w+", title.casefold())
    return " ".join(words) if len(words) >= 6 else ""


def health(source, now):
    if not source.active:
        return "disabled"
    if source.last_error:
        return "error"
    stamp = source.last_collected_at
    if not stamp:
        return "never"
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return "stale" if now - stamp > timedelta(days=2) else "ok"


def records(kind, data):
    """Accept only metadata exports supplied by the operator."""
    if kind == "crossref":
        for row in data["message"]["items"]:
            yield (row.get("title") or [""])[0], row.get("URL", "")
    elif kind == "openalex":
        for row in data["results"]:
            yield row.get("display_name"), row.get("doi") or row.get("id")
    elif kind in {"social", "geo", "news"}:
        for row in data:
            yield row["title"], row["url"]
    else:
        raise ValueError("unsupported export format")


def preview(kind, data):
    seen = set()
    for title, url in records(kind, data):
        if not title or not url or not url.startswith("https://") or not urlsplit(url).hostname:
            continue
        key = fingerprint(title) or title.casefold()
        if key in seen:
            continue
        seen.add(key)
        region = tags.africa_region(title)
        sectors = tags.classify_sectors(title)
        if not region or not sectors:
            continue
        opportunity = tags.is_opportunity(title)
        yield dict(title=title, lead=url, region=region, countries=tags.find_countries(title),
                   sectors=sectors, opportunity_lead=opportunity, review_required=True,
                   evidence_to_find="Issuing authority notice and deadline" if opportunity else
                   "Original study or DOI" if kind in {"openalex", "crossref"} else
                   "Issuer statement or public filing")


if __name__ == "__main__":
    for result in preview(sys.argv[1], json.load(sys.stdin)):
        print(json.dumps(result, ensure_ascii=False))
