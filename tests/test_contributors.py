import base64
from datetime import date

import pytest
from fastapi.testclient import TestClient

from eaiag import contributors, workflow
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.models import Brief, Contributor

TEXT = ("SAMPLE CONTENT. Sample Advisory says the Kampala logistics park will open a second warehouse.\n"
        "The firm says 40 jobs will be created in the first year. This is sample text for tests only, not real news.")


def _settings(db_url, tmp_path):
    return Settings(database_url=db_url, editor_token="secret", public_secret="s3cret",
                    public_url="https://join.example.org", site_url="https://eaiag.example.org", site_dir=tmp_path / "site")


def test_apply_needs_terms_and_submit_needs_verification(db_url):
    with session_scope(db_url) as s:
        with pytest.raises(contributors.ContributorError):
            contributors.apply(s, "contributor", "Sample Person", "a@example.org", "", "", "", False)
        person = contributors.apply(s, "contributor", "Sample Person", "A@Example.org", "Sample Advisory", "", "", True)
        assert person.status == "pending" and person.terms_version == contributors.TERMS_VERSION and person.terms_accepted_at
        assert contributors.apply(s, "contributor", "Again", "a@example.org", "", "", "", True).id == person.id
        with pytest.raises(contributors.ContributorError):
            contributors.submit(s, person, "Headline", TEXT, [], [])
        with pytest.raises(contributors.ContributorError):
            contributors.verify(s, person, "Amina", "")
        contributors.verify(s, person, "Amina", "Called the number on the firm's registry entry")
        brief = contributors.submit(s, person, "SAMPLE: Kampala logistics park adds warehouse", TEXT, [], [],
                                    disclosure="I advise Sample Advisory.", today=date(2026, 12, 20))
        assert brief.label == "contributor" and brief.status == "pending" and brief.byline == "Sample Person, Sample Advisory"
        assert "Uganda" in brief.countries and brief.sectors
        assert not any(c["result"] == "fail" for c in brief.checks)  # figures are checked against the contributor's own text
        workflow.approve(s, brief, "Amina")
        assert brief.status == "approved"


def test_company_label_and_invented_figure_blocks(db_url):
    with session_scope(db_url) as s:
        co = contributors.apply(s, "company", "Sample Officer", "co@example.org", "Sample Ports Ltd", "https://example.org", "", True)
        contributors.verify(s, co, "Amina", "Official email domain")
        brief = contributors.submit(s, co, "SAMPLE: Sample Ports opens berth", TEXT, ["transport"], ["Kenya"])
        assert brief.label == "company" and brief.countries == ["Kenya"]
        workflow.update_brief(s, brief, "Amina", {"summary": brief.summary + " It will cost 9,999 dollars."})
        with pytest.raises(workflow.WorkflowError):
            workflow.approve(s, brief, "Amina")


def test_public_flow_and_editor_page(db_url, tmp_path):
    from eaiag.editor.app import create_app as editor_app
    from eaiag.public.app import create_app as public_app

    settings = _settings(db_url, tmp_path)
    pub = TestClient(public_app(settings))
    assert "contributor terms" in pub.get("/contribute").text
    r = pub.post("/contribute", data={"kind": "contributor", "name": "<b>Sample</b>", "email": "x@example.org"})
    assert r.status_code == 400 and "accept" in r.text
    r = pub.post("/contribute", data={"kind": "contributor", "name": "<b>Sample</b>", "email": "x@example.org", "terms": "yes"})
    assert r.status_code == 200 and "editor will contact you" in r.text
    with session_scope(db_url) as s:
        person = s.query(Contributor).one()
        bad = contributors.submit_token("s3cret", person)
    assert pub.get(f"/submit?c={person.id}&t={bad}").status_code == 403  # not verified yet

    ed = TestClient(editor_app(settings))
    hdr = {"Authorization": "Basic " + base64.b64encode(b"Amina:secret").decode()}
    page = ed.get("/contributors", headers=hdr).text
    assert "&lt;b&gt;Sample&lt;/b&gt;" in page and "<b>Sample</b>" not in page
    token = page.split('name="csrf" value="')[1].split('"')[0]
    assert ed.post(f"/contributors/{person.id}/verify", data={"how": "x"}, headers=hdr).status_code == 403
    ed.post(f"/contributors/{person.id}/verify", data={"how": "Video call with ID", "csrf": token}, headers=hdr)
    link = ed.get("/contributors", headers=hdr).text.split("<code>")[1].split("</code>")[0].replace("&amp;", "&")
    assert link.startswith("https://join.example.org/submit?c=")

    path = link.split("join.example.org")[1]
    assert pub.get(path.replace("&t=", "&t=x")).status_code == 403
    assert "Send a story" in pub.get(path).text
    r = pub.post(path, data={"headline": "SAMPLE: Kampala logistics park adds warehouse", "text": TEXT, "link": "javascript:alert(1)"})
    assert r.status_code == 400
    r = pub.post(path, data={"headline": "SAMPLE: Kampala logistics park adds warehouse", "text": TEXT, "countries": ["Uganda"]})
    assert r.status_code == 200 and "editor will review" in r.text
    with session_scope(db_url) as s:
        brief = s.query(Brief).one()
        assert brief.label == "contributor" and brief.status == "pending" and brief.countries == ["Uganda"]
    assert "Submitted by" in ed.get(f"/brief/{brief.id}", headers=hdr).text
