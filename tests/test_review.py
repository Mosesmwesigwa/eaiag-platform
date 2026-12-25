from datetime import datetime, timezone

from sqlalchemy import select

from eaiag.db import session_scope
from eaiag.models import Brief, Edition
from eaiag.review import approve_waiting, build_preview, parse_ids

TUESDAY = datetime(2026, 12, 22, 4, 0, tzinfo=timezone.utc)
SRC = [{"title": "SAMPLE source", "url": "https://news.example.com/a"}]


def _add(db_url, **extra):
    with session_scope(db_url) as s:
        b = Brief(headline=extra.pop("headline", "SAMPLE: draft"), summary="SAMPLE summary.", sectors=["farming"],
                  countries=["Kenya"], region="East Africa", sources=SRC, checks=[], label="reported", **extra)
        s.add(b)
        s.flush()
        return b.id


def test_preview_changes_nothing(db_url, tmp_path):
    ok = _add(db_url, headline="SAMPLE: ready")
    special = _add(db_url, headline="SAMPLE: land", needs_specialist=True)
    out = tmp_path / "review"
    assert build_preview(db_url, out, "https://eaiag.example", kind="tue", now=TUESDAY) == 2
    assert "SAMPLE: ready" in (out / "index.html").read_text(encoding="utf-8")
    page = (out / "review.html").read_text(encoding="utf-8")
    assert "needs specialist sign-off" in page and "noindex" in page
    assert "Disallow: /" in (out / "robots.txt").read_text(encoding="utf-8")
    assert "noindex" in (out / "_headers").read_text(encoding="utf-8")
    with session_scope(db_url) as s:
        assert {b.status for b in s.scalars(select(Brief))} == {"pending"}
        assert s.scalar(select(Edition)) is None
    assert ok and special


def test_owner_approves_with_holds_and_sign_off(db_url):
    a = _add(db_url)
    held = _add(db_url)
    land = _add(db_url, needs_specialist=True)
    land2 = _add(db_url, needs_specialist=True)
    with session_scope(db_url) as s:
        r = approve_waiting(s, "owner", parse_ids(f"{held}"), parse_ids(f" {land} "))
    assert sorted(r.approved) == sorted([a, land])
    assert dict(r.held).keys() == {held, land2}
    with session_scope(db_url) as s:
        assert s.get(Brief, a).approved_by == "owner"
        assert s.get(Brief, held).status == "pending"


def test_static_site_without_public_service(db_url, tmp_path, monkeypatch):
    from eaiag.publish import build_site

    monkeypatch.setenv("EAIAG_SIGNUP_URL", "https://sample.sibforms.com/serve/SAMPLE")
    with session_scope(db_url) as s:
        build_site(s, tmp_path, "https://eaiag.example", public_url="")
    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'action="https://sample.sibforms.com/serve/SAMPLE"' in home and 'name="EMAIL"' in home
    assert "/ask" not in home and "/contribute" not in home and "Applications open soon." in home
    page = (tmp_path / "newsletter.html").read_text(encoding="utf-8")
    assert 'name="COUNTRY"' in page and 'name="SECTOR"' in page
    # Cloudflare Pages redirects /x.html to /x, so a rule from /x to /x.html would loop for ever.
    rules = [line.split() for line in (tmp_path / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert ["/join", "/newsletter", "302"] in rules
    for source, target, _ in rules:
        assert not target.endswith(".html") and not (tmp_path / f"{source.strip('/')}.html").exists()
    monkeypatch.setenv("EAIAG_SIGNUP_URL", "javascript:alert(1)")
    with session_scope(db_url) as s:
        build_site(s, tmp_path, "https://eaiag.example", public_url="")
    assert "Sign-up opens soon." in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_unsafe_source_links_are_never_rendered(db_url, tmp_path):
    from eaiag.publish import build_site

    with session_scope(db_url) as s:
        b = Brief(headline="SAMPLE: link", summary="SAMPLE.", sectors=["farming"], status="published", label="reported",
                  checks=[], sources=[{"title": "bad", "url": "javascript:alert(1)"}],
                  explore_links=[{"title": "bad", "url": "data:text/html,x"}])
        s.add(b)
        s.flush()
        build_site(s, tmp_path, "https://eaiag.example", public_url="")
        page = (tmp_path / "brief" / f"{b.id}.html").read_text(encoding="utf-8")
    assert "javascript:" not in page and "data:text" not in page


def test_worker_blocks_code_branches():
    from pathlib import Path

    worker = (Path(__file__).parents[1] / "_worker.js").read_text(encoding="utf-8")
    assert "status: 404" in worker
