from pathlib import Path

import pytest

from eaiag.sources import SourceError, read_registry
from eaiag.taxonomy import SECTORS

ROOT = Path(__file__).resolve().parents[1]


def test_registry_loads_and_pilot_is_collectable():
    entries = read_registry(ROOT / "sources.yaml")
    active = [e for e in entries if e.get("active")]
    assert len(active) >= 60          # owner, Dec 2026: go wide on free, permitted sources
    from eaiag.apis import READERS
    for entry in active:
        assert entry["kind"] in {"rss", *READERS}
        assert entry["tier"] == "pilot"
        assert entry["status"] in {"approved", "summary_only"}
        assert entry["url"].startswith("https://")
        assert entry["permitted_use"].strip()
    covered = {s for e in active for s in e["sectors"]}
    assert covered == set(SECTORS)


def test_excluded_sources_stay_inactive():
    entries = read_registry(ROOT / "sources.yaml")
    for entry in entries:
        if entry["tier"] != "pilot":
            assert entry["active"] is False, entry["key"]


def _write(tmp_path, body):
    path = tmp_path / "sources.yaml"
    path.write_text("sources:\n" + body, encoding="utf-8")
    return path


def test_active_source_needs_collectable_status(tmp_path):
    path = _write(tmp_path, "  - {key: a, name: A, url: 'https://a.example/feed', permitted_use: x, status: ask_permission, active: true}\n")
    with pytest.raises(SourceError, match="only approved or summary_only"):
        read_registry(path)


def test_unknown_sector_rejected(tmp_path):
    path = _write(tmp_path, "  - {key: a, name: A, url: 'https://a.example/feed', permitted_use: x, sectors: [space], active: false}\n")
    with pytest.raises(SourceError, match="unknown sectors"):
        read_registry(path)
