import base64
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from eaiag import plans, translate
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.models import Brief, PlanRequest
from eaiag.publish import build_site

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def _settings(db_url, tmp_path, **kw):
    return Settings(database_url=db_url, editor_token="secret", public_secret="s3cret", public_url="https://join.example.org",
                    site_url="https://eaiag.example.org", site_dir=tmp_path / "site", **kw)


def _brief(s, status="published"):
    b = Brief(headline="SAMPLE: Kenya port adds 2 berths", summary="SAMPLE CONTENT. The port adds 2 berths.", reported_fact="",
              claim="", analysis="", sectors=["transport"], countries=["Kenya"], status=status, approved_at=NOW, label="reported",
              sources=[{"title": "Sample", "url": "https://example.org/a", "publisher": "Sample"}])
    s.add(b)
    s.flush()
    return b


def test_translation_needs_english_approval_and_matching_figures(db_url):
    with session_scope(db_url) as s:
        pending = _brief(s, "pending")
        translate.save(s, pending, "fr", {"headline": "Le port ajoute 2 postes", "summary": "Deux."}, "Amina")
        with pytest.raises(translate.TranslationError):
            translate.approve(s, pending, "fr", "Amina")
        b = _brief(s)
        translate.save(s, b, "sw", {"headline": "Bandari yaongeza gati 3", "summary": "Sampuli."}, "Amina")
        with pytest.raises(translate.TranslationError, match="Figures not in the English brief: 3"):
            translate.approve(s, b, "sw", "Amina")
        translate.save(s, b, "sw", {"headline": "Bandari yaongeza gati 2", "summary": "Sampuli."}, "Amina")
        assert translate.approve(s, b, "sw", "Amina").status == "approved"
        with pytest.raises(translate.TranslationError):
            translate.save(s, b, "de", {}, "Amina")


def test_ai_draft_off_by_default_and_budgeted_when_on(db_url, tmp_path):
    class Fake:
        def __init__(self):
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

        def create(self, **kw):
            assert "<brief>" in kw["messages"][0]["content"] and kw["fallbacks"] == "default"
            data = {f: "Texte" for f in translate.FIELDS}
            return SimpleNamespace(model=kw["model"], stop_reason="end_turn", usage=SimpleNamespace(input_tokens=500, output_tokens=300),
                                   content=[SimpleNamespace(type="text", text=json.dumps(data))])

    with session_scope(db_url) as s:
        b = _brief(s)
        with pytest.raises(translate.TranslationError):
            translate.ai_draft(s, b, "fr", _settings(db_url, tmp_path))
        t = translate.ai_draft(s, b, "fr", _settings(db_url, tmp_path, translate_ai=True), client=Fake())
        assert t.made_by == "ai" and t.status == "draft" and t.headline == "Texte"


def test_site_publishes_only_approved_translations_with_rtl(db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    with session_scope(db_url) as s:
        b = _brief(s)
        translate.save(s, b, "ar", {"headline": "الميناء يضيف 2 مرسى", "summary": "<b>نص</b>"}, "Amina")
        translate.approve(s, b, "ar", "Amina")
        translate.save(s, b, "fr", {"headline": "Brouillon", "summary": "Pas encore."}, "Amina")
        build_site(s, settings.site_dir, settings.site_url, public_url=settings.public_url)
        bid = b.id
    site = settings.site_dir
    ar = (site / "ar" / "brief" / f"{bid}.html").read_text(encoding="utf-8")
    assert 'dir="rtl"' in ar and 'lang="ar"' in ar and "&lt;b&gt;" in ar and f'href="/brief/{bid}.html"' in ar
    assert not (site / "fr" / "brief" / f"{bid}.html").exists() and (site / "fr" / "index.html").exists()
    en = (site / "brief" / f"{bid}.html").read_text(encoding="utf-8")
    assert f"/ar/brief/{bid}.html" in en and f"/fr/brief/{bid}.html" not in en


def test_plans_hidden_until_switched_on(db_url, tmp_path):
    from eaiag.editor.app import create_app as editor_app
    from eaiag.public.app import create_app as public_app

    assert TestClient(public_app(_settings(db_url, tmp_path))).get("/plans").status_code == 404
    pub = TestClient(public_app(_settings(db_url, tmp_path, plans_public=True)))
    assert "US$25" in pub.get("/plans").text
    assert pub.post("/plans", data={"plan": "gold", "name": "A", "email": "a@example.org"}).status_code == 400
    r = pub.post("/plans", data={"plan": "team", "name": "Sample Buyer", "email": "b@example.org", "seats": "x"})
    assert r.status_code == 200 and "invoice" in r.text
    with session_scope(db_url) as s:
        req = s.query(PlanRequest).one()
        assert req.plan == "team" and req.seats == 1
    ed = TestClient(editor_app(_settings(db_url, tmp_path)))
    hdr = {"Authorization": "Basic " + base64.b64encode(b"Amina:secret").decode()}
    assert "Sample Buyer" in ed.get("/plans", headers=hdr).text
    with pytest.raises(plans.PlanError):
        with session_scope(db_url) as s:
            plans.request(s, "team", "", "x@example.org")


def test_editor_translation_page(db_url, tmp_path):
    from eaiag.editor.app import create_app

    with session_scope(db_url) as s:
        bid = _brief(s).id
    ed = TestClient(create_app(_settings(db_url, tmp_path)))
    hdr = {"Authorization": "Basic " + base64.b64encode(b"Amina:secret").decode()}
    page = ed.get(f"/translations/{bid}", headers=hdr).text
    assert "Kiswahili" in page and 'dir="rtl"' in page
    token = page.split('name="csrf" value="')[1].split('"')[0]
    ed.post(f"/translations/{bid}/pt/save", headers=hdr, data={"csrf": token, "headline": "Porto adiciona 2 cais", "summary": "Amostra."})
    r = ed.post(f"/translations/{bid}/pt/approve", headers=hdr, data={"csrf": token}, follow_redirects=False)
    assert "Approved" in r.headers["location"].replace("%20", " ")
