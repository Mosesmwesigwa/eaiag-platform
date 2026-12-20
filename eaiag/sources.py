"""Load the source registry (sources.yaml) into the database."""

from __future__ import annotations

from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import taxonomy
from .models import Source

REQUIRED = ("key", "name", "url", "permitted_use")
FAMILIES = {
    "media", "government", "procurement", "events", "research", "open_data", "company", "workshops", "registry",
}


TIERS = {"pilot", "pilot_pending", "later", "excluded"}
STATUSES = {"approved", "summary_only", "ask_permission", "check_terms", "excluded"}
REGIONS = set(taxonomy.REGIONS) | {"Africa", "World"}
COLLECTABLE = {"approved", "summary_only"}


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
        _check_optional(entry)
        keys.add(entry["key"])
    return entries


def _check_optional(entry: dict) -> None:
    """Validate the fields that record the terms check, when present."""
    key = entry["key"]
    if "tier" in entry and entry["tier"] not in TIERS:
        raise SourceError(f"Source {key} has unknown tier {entry['tier']}")
    status = entry.get("status")
    if status is not None and status not in STATUSES:
        raise SourceError(f"Source {key} has unknown status {status}")
    if not isinstance(entry.get("active", False), bool):
        raise SourceError(f"Source {key} requires a boolean active flag")
    if entry.get("active") and (status not in COLLECTABLE or entry.get("tier") != "pilot"):
        raise SourceError(f"Source {key} is active but its status is {status}; only approved or summary_only sources may be collected")
    unknown = [s for s in entry.get("sectors", []) if s not in taxonomy.SECTORS]
    if unknown:
        raise SourceError(f"Source {key} has unknown sectors {', '.join(unknown)}")
    regions = [r for r in entry.get("regions", []) if r not in REGIONS]
    if regions:
        raise SourceError(f"Source {key} has unknown regions {', '.join(regions)}")
    if not str(entry["url"]).startswith(("http://", "https://")):
        raise SourceError(f"Source {key} url must be http(s)")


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
        source.active = bool(entry.get("active", False))
    for leftover in existing.values():
        leftover.active = False
    return added, updated
