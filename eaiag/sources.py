"""Load the source registry (sources.yaml) into the database."""

from __future__ import annotations

from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Source

REQUIRED = ("key", "name", "url", "permitted_use")
FAMILIES = {
    "media", "government", "procurement", "events", "research", "open_data", "company", "workshops", "registry",
}


class SourceError(ValueError):
    pass


def read_registry(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = data.get("sources", [])
    keys: set[str] = set()
    for entry in entries:
        missing = [f for f in REQUIRED if not str(entry.get(f, "")).strip()]
        if missing:
            raise SourceError(f"Source {entry.get('key', '?')} is missing {', '.join(missing)}")
        if entry["key"] in keys:
            raise SourceError(f"Duplicate source key {entry['key']}")
        if entry.get("family", "media") not in FAMILIES:
            raise SourceError(f"Source {entry['key']} has unknown family {entry.get('family')}")
        keys.add(entry["key"])
    return entries


def sync_sources(session: Session, path: Path) -> tuple[int, int]:
    """Insert or update sources from the registry. Sources removed from the file are deactivated."""
    entries = read_registry(path)
    existing = {s.key: s for s in session.scalars(select(Source))}
    added = updated = 0
    for entry in entries:
        source = existing.pop(entry["key"], None)
        if source is None:
            source = Source(key=entry["key"])
            session.add(source)
            added += 1
        else:
            updated += 1
        source.name = entry["name"]
        source.url = entry["url"]
        source.kind = entry.get("kind", "rss")
        source.family = entry.get("family", "media")
        source.publisher = entry.get("publisher", entry["name"])
        source.permitted_use = entry["permitted_use"]
        source.active = bool(entry.get("active", True))
    for leftover in existing.values():
        leftover.active = False
    return added, updated
