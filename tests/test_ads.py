import base64
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from eaiag import ads
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.models import Ad, AdClick, Brief
from eaiag.publish import build_site


def _settings(db_url, tmp_path):
    return Settings(database_url=db_url, editor_token="secret", public_secret="s3cret", public_url="https://join.example.org",
                    site_url="https://eaiag.example.org", site_dir=tmp_path / "site")


def test_create_validates_and_places(db_url):
    with session_scope(db_url) as s:
        with pytest.raises(ads.AdError):
            ads.create(s, "Amina", "Sample Bank", "Open an account", "javascript:alert(1)")
        with pytest.raises(ads.AdError):
            ads.create(s, "Amina", "Sample Bank", "Title", "https://example.org", slot="sector")
        a = ads.create(s, "Amina", "Sample Bank", "Trade finance", "https://example.org/a", package="monthly")
        b = ads.create(s, "Amina", "Sample Agro", "Seeds", "https://example.org/b", slot="sector", sector="farming",
                       ends="2026-12-01")
        assert a.status == "draft" and a.price_usd == 150 and len(a.code) == 8
        assert ads.running(s, date(2026, 12, 20)) == []  # drafts never show
        ads.set_status(s, a, "Amina", "live")
        ads.set_status(s, b, "Amina", "live")
        assert [x.id for x in ads.running(s, date(2026, 12, 20))] == [a.id]  # b has ended
        assert set(ads.placements(ads.running(s, date(2026, 11, 20)))) == {"home", "sector:farming"}
        assert ads.qr_svg("https://join.example.org", a).startswith("<svg")


def test_go_link_counts_and_redirects(db_url, tmp_path):
    from eaiag.public.app import create_app

    with session_scope(db_url) as s:
        a = ads.create(s, "Amina", "Sample Bank", "Trade finance", "https://example.org/a")
        code = a.code
    client = TestClient(create_app(_settings(db_url, tmp_path)), follow_redirects=False)
    assert client.get(f"/go/{code}").headers["location"] == "https://eaiag.example.org"  # draft: not counted
    with session_scope(db_url) as s:
        ad = s.query(Ad).one()
        ads.set_status(s, ad, "Amina", "live")
    assert client.get(f"/go/{code}?v=qr").headers["location"] == "https://example.org/a"
    with session_scope(db_url) as s:
        ad = s.query(Ad).one()
        ads.change_url(s, ad, "Amina", "https://example.org/new")  # same QR code, new destination
    assert client.get(f"/go/{code}?v=bogus").headers["location"] == "https://example.org/new"
    with session_scope(db_url) as s:
        r = ads.report(s, s.query(Ad).one())
        assert r["total"] == 2 and r["by_channel"] == {"qr": 1, "web": 1}


def test_site_shows_labelled_slot_and_editor_page(db_url, tmp_path):
    from eaiag.editor.app import create_app

    settings = _settings(db_url, tmp_path)
    with session_scope(db_url) as s:
        s.add(Brief(headline="SAMPLE: story", summary="SAMPLE.", sectors=["farming"], countries=["Kenya"], status="published",
                    approved_at=datetime(2026, 12, 20, tzinfo=timezone.utc)))
        a = ads.create(s, "Amina", "<Sample Agro>", "Seeds", "https://example.org/b", slot="sector", sector="farming")
        ads.set_status(s, a, "Amina", "live")
        build_site(s, settings.site_dir, settings.site_url, public_url=settings.public_url)
        code = a.code
    page = (settings.site_dir / "sector" / "farming.html").read_text(encoding="utf-8")
    assert "Sponsored · &lt;Sample Agro&gt;" in page and f"https://join.example.org/go/{code}" in page
    assert "Sponsored" not in (settings.site_dir / "sector" / "health.html").read_text(encoding="utf-8")

    client = TestClient(create_app(settings))
    hdr = {"Authorization": "Basic " + base64.b64encode(b"Amina:secret").decode()}
    html = client.get("/ads", headers=hdr).text
    assert "&lt;Sample Agro&gt;" in html and "/go/" in html
    token = html.split('name="csrf" value="')[1].split('"')[0]
    assert client.post("/ads/new", headers=hdr, data={"advertiser": "X", "title": "Y", "url": "https://e.org"},
                       follow_redirects=False).status_code == 403
    r = client.post("/ads/new", headers=hdr, follow_redirects=False,
                    data={"csrf": token, "advertiser": "X", "title": "Y", "url": "https://e.org"})
    assert r.status_code == 303
    qr = client.get("/ads/1/qr.svg", headers=hdr)
    assert qr.headers["content-type"].startswith("image/svg") and "<svg" in qr.text


def test_newsletter_ad_is_labelled(db_url, tmp_path):
    from eaiag import newsletter
    from eaiag.models import Edition

    settings = _settings(db_url, tmp_path)
    with session_scope(db_url) as s:
        ed = Edition(slug="2026-12-22-tue", kind="tue", focus="Business and markets")
        s.add(ed)
        s.flush()
        b = Brief(headline="SAMPLE: story", summary="SAMPLE.", sectors=["farming"], countries=["Kenya"], status="published", edition_id=ed.id, label="reported")
        a = ads.create(s, "Amina", "Sample Bank", "Trade finance", "https://example.org/a", slot="newsletter")
        sub = newsletter.subscribe(s, "r@example.org")
        mail = newsletter.edition_mail(settings, ed, [b], sub, a)
        assert "Sponsored · Sample Bank." in mail.html and f"/go/{a.code}?v=email" in mail.html
        assert "Sponsored" not in newsletter.edition_mail(settings, ed, [b], sub).html
