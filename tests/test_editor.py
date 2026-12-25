import base64
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.editor.app import create_app
from eaiag.models import Brief, Item, Source


def auth(name="Amina", token="secret"):
    return {"Authorization": "Basic " + base64.b64encode(f"{name}:{token}".encode()).decode()}


@pytest.fixture()
def app_client(db_url, tmp_path):
    settings = Settings(database_url=db_url, editor_token="secret", site_dir=tmp_path / "site")
    with session_scope(db_url) as s:
        src = Source(key="s", name="S", url="https://s.example/feed", permitted_use="ok")
        s.add(src)
        s.flush()
        item = Item(source_id=src.id, url="https://s.example/a", title="Uganda solar plant", summary="A 20 MW solar plant in Uganda.", content_hash="h",
                    published_at=datetime.now(timezone.utc))
        s.add(item)
        s.flush()
        s.add(Brief(item_id=item.id, headline="Uganda solar plant", summary="A 20 MW solar plant in Uganda.", sectors=["energy"],
                    countries=["Uganda"], sources=[{"title": "a", "url": "https://s.example/a", "publisher": "S"}], checks=[]))
    app = create_app(settings)
    return TestClient(app), app


def csrf(client):
    page = client.get("/brief/1", headers=auth()).text
    return page.split('name="csrf" value="')[1].split('"')[0]


def test_requires_token(app_client):
    client, _ = app_client
    assert client.get("/").status_code == 401
    assert client.get("/", headers=auth(token="wrong")).status_code == 401
    assert "Uganda solar plant" in client.get("/", headers=auth()).text


def test_csrf_and_approve(app_client):
    client, _ = app_client
    assert client.post("/brief/1/approve", data={"note": "x"}, headers=auth()).status_code == 403
    r = client.post("/brief/1/approve", data={"note": "good", "csrf": csrf(client)}, headers=auth(), follow_redirects=False)
    assert r.status_code == 303 and "Approved" in r.headers["location"].replace("%20", " ")
    assert "Approved" in client.get("/?status=approved", headers=auth()).text


def test_edit_reruns_checks_and_escapes(app_client):
    client, _ = app_client
    token = csrf(client)
    r = client.post("/brief/1/edit", headers=auth(), data={
        "csrf": token, "headline": "<script>x</script> Uganda 99 MW plant", "summary": "A 99 MW plant.", "label": "company",
        "sectors": ["energy", "environment"], "countries": "Uganda, Kenya", "explore": "Background | https://e.example/bg | Research\nBad | javascript:alert(1)",
    })
    page = r.text
    assert "<script>x</script>" not in page and "&lt;script&gt;" in page
    assert "Figures not found in the source: 99" in page
    assert "javascript:alert" not in page
    assert 'value="company" selected' in page


def test_shorts_page_review_and_file_guard(app_client, db_url, tmp_path):
    from eaiag.models import Short
    client, _ = app_client
    folder = tmp_path / "2026-12-20-0730"
    folder.mkdir()
    (folder / "post-linkedin.txt").write_text("caption", encoding="utf-8")
    with session_scope(db_url) as s:
        s.add(Short(key="2026-12-20-0730", segment="EAIAG in 60", fmt="market", brief_ids=[1], folder=str(folder)))
    page = client.get("/shorts", headers=auth())
    assert page.status_code == 200 and "EAIAG in 60" in page.text and "off" in page.text
    token = page.text.split('name="csrf" value="')[1].split('"')[0]
    assert client.post("/shorts/2026-12-20-0730/approve", data={"csrf": "bad"}, headers=auth()).status_code == 403
    r = client.post("/shorts/2026-12-20-0730/approve", data={"csrf": token}, headers=auth(), follow_redirects=False)
    assert r.status_code == 303
    with session_scope(db_url) as s:
        assert s.query(Short).one().status == "approved"
    assert client.get("/shorts/2026-12-20-0730/post-linkedin.txt", headers=auth()).text == "caption"
    assert client.get("/shorts/2026-12-20-0730/..%2Feaiag.db", headers=auth()).status_code == 404
    assert client.get("/shorts/2026-12-20-0730/manifest.json", headers=auth()).status_code == 404


def test_newsletter_page(app_client):
    client, _ = app_client
    page = client.get("/newsletter", headers=auth())
    assert page.status_code == 200 and "Subscribed" in page.text and "off" in page.text
