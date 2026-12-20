import base64
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from eaiag import contributors, dealroom
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.models import Brief, IntroRequest
from eaiag.publish import build_site

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)


class Fake:
    live = True

    def __init__(self):
        self.sent = []

    def send(self, mail):
        self.sent.append(mail)
        return "<m>"


def _settings(db_url, tmp_path):
    return Settings(database_url=db_url, editor_token="secret", public_secret="s3cret", public_url="https://join.example.org",
                    site_url="https://eaiag.example.org", site_dir=tmp_path / "site", email_outbox=tmp_path / "out")


def _company(s, verified=True):
    co = contributors.apply(s, "company", "Sample Officer", "co@example.org", "Sample Solar Ltd", "", "", True)
    if verified:
        contributors.verify(s, co, "Amina", "Company register")
    return co


def test_listing_needs_verified_company_and_intro_needs_consent(db_url):
    with session_scope(db_url) as s:
        co = _company(s, verified=False)
        with pytest.raises(dealroom.DealError):
            dealroom.add_listing(s, "Amina", co.id, "SAMPLE: Solar mini-grids", "Sample text " * 6)
        contributors.verify(s, co, "Amina", "Company register")
        x = dealroom.add_listing(s, "Amina", co.id, "SAMPLE: Solar mini-grids", "SAMPLE CONTENT. A sample project for tests only, not real.",
                                 "energy", "Uganda", "Equity partner", "Stated by company", diaspora=True)
        with pytest.raises(dealroom.DealError):
            dealroom.request_intro(s, x.id, "Investor", "inv@example.org", "", "")  # still a draft
        dealroom.set_listing_status(s, x, "Amina", "live")
        req = dealroom.request_intro(s, x.id, "Sample Investor", "inv@example.org", "Sample Fund", "Keen to talk")
        fake = Fake()
        mails = dealroom.decide_intro(s, req, "Amina", False, fake)
        assert [m.to for m in mails] == ["inv@example.org"] and "co@example.org" not in mails[0].text
        req2 = dealroom.request_intro(s, x.id, "Sample Investor", "inv@example.org", "", "Again")
        mails = dealroom.decide_intro(s, req2, "Amina", True, fake)
        assert sorted(m.to for m in mails) == ["co@example.org", "inv@example.org"]
        assert "co@example.org" in mails[0].text and "inv@example.org" in mails[0].text and mails[0].html
        with pytest.raises(dealroom.DealError):
            dealroom.decide_intro(s, req2, "Amina", True, fake)
        contributors.set_status(s, co, "Amina", "suspended")
        assert dealroom.live_listings(s) == []


def test_events_ics_and_site_pages(db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    with session_scope(db_url) as s:
        with pytest.raises(dealroom.DealError):
            dealroom.add_event(s, "Amina", "X", "2027-01-10", "https://e.org", ends="2027-01-01")
        dealroom.add_event(s, "Amina", "SAMPLE: Kampala investment summit", "2027-02-10", "https://example.org/summit",
                           "Sample Org", "2027-02-11", "Kampala", "Uganda", sectors=["investment"], diaspora=True)
        dealroom.add_event(s, "Amina", "SAMPLE: Past forum", "2026-01-10", "https://example.org/past")
        s.add(Brief(headline="SAMPLE: Diaspora bond for Uganda roads", summary="SAMPLE CONTENT.", sectors=["investment"],
                    countries=["Uganda"], status="published", approved_at=NOW, label="reported",
                    deadline=date(2027, 1, 30), stage="tender_open"))
        co = _company(s)
        x = dealroom.add_listing(s, "Amina", co.id, "SAMPLE: Solar mini-grids", "SAMPLE CONTENT. A sample project for tests only, not real.",
                                 country="Uganda", diaspora=True)
        dealroom.set_listing_status(s, x, "Amina", "live")
        build_site(s, settings.site_dir, settings.site_url, now=NOW, public_url=settings.public_url)
    site = settings.site_dir
    ics = (site / "events.ics").read_text(encoding="utf-8")
    assert "SUMMARY:SAMPLE: Kampala investment summit" in ics and "Past forum" not in ics and "DTEND;VALUE=DATE:20270212" in ics
    uganda = (site / "country" / "uganda.html").read_text(encoding="utf-8")
    assert "Diaspora bond" in uganda and "Open opportunities" in uganda and "Solar mini-grids" in uganda and "Kampala investment" in uganda
    assert "1 open" in (site / "countries.html").read_text(encoding="utf-8") and (site / "country" / "cote-divoire.html").exists()
    deal = (site / "dealroom.html").read_text(encoding="utf-8")
    assert "co@example.org" not in deal and "https://join.example.org/intro?l=" in deal
    diaspora = (site / "diaspora.html").read_text(encoding="utf-8")
    assert "Diaspora bond" in diaspora and "Solar mini-grids" in diaspora and "Kampala investment" in diaspora


def test_public_intro_and_editor_pages(db_url, tmp_path):
    from eaiag.editor.app import create_app as editor_app
    from eaiag.public.app import create_app as public_app

    settings = _settings(db_url, tmp_path)
    with session_scope(db_url) as s:
        co = _company(s)
        x = dealroom.add_listing(s, "Amina", co.id, "SAMPLE: Solar mini-grids", "SAMPLE CONTENT. A sample project for tests only, not real.")
        dealroom.set_listing_status(s, x, "Amina", "live")
        lid = x.id
    pub = TestClient(public_app(settings))
    r = pub.post(f"/intro?l={lid}", data={"name": "<i>Sample</i>", "email": "inv@example.org", "message": "hi"})
    assert r.status_code == 200 and "both" in r.text
    assert pub.post("/intro?l=999", data={"name": "A", "email": "a@example.org"}).status_code == 400
    ed = TestClient(editor_app(settings))
    hdr = {"Authorization": "Basic " + base64.b64encode(b"Amina:secret").decode()}
    page = ed.get("/deals", headers=hdr).text
    assert "&lt;i&gt;Sample&lt;/i&gt;" in page
    token = page.split('name="csrf" value="')[1].split('"')[0]
    with session_scope(db_url) as s:
        rid = s.query(IntroRequest).one().id
    assert ed.post(f"/intros/{rid}/agreed", headers=hdr, data={}).status_code == 403
    r = ed.post(f"/intros/{rid}/agreed", headers=hdr, data={"csrf": token}, follow_redirects=False)
    assert "outbox" in r.headers["location"]
    assert len(list((tmp_path / "out").glob("intro-*.eml"))) == 2
    assert ed.get("/events", headers=hdr).status_code == 200
    r = ed.post("/events/new", headers=hdr, follow_redirects=False,
                data={"csrf": token, "title": "SAMPLE: Forum", "starts": "2027-03-01", "url": "javascript:x"})
    assert "https" in r.headers["location"]
