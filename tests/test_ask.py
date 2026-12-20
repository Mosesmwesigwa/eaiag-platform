import json
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from eaiag import ask
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.models import AiSpend, Brief

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def _settings(db_url, tmp_path, **kw):
    return Settings(database_url=db_url, public_secret="s3cret", site_url="https://eaiag.example.org", **kw)


def _briefs(s):
    s.add_all([
        Brief(headline="SAMPLE: Uganda opens solar tender", summary="SAMPLE CONTENT. Uganda's energy ministry invites bids for solar plants.",
              sectors=["energy"], countries=["Uganda"], status="published", approved_at=NOW, label="reported"),
        Brief(headline="SAMPLE: Kenya port volumes", summary="SAMPLE CONTENT. Mombasa container traffic rose.", sectors=["transport"],
              countries=["Kenya"], status="published", approved_at=NOW, label="reported"),
        Brief(headline="SAMPLE: Unapproved solar story", summary="SAMPLE. Solar solar solar Uganda.", sectors=["energy"],
              countries=["Uganda"], status="pending", label="reported"),
    ])
    s.flush()


class FakeClient:
    def __init__(self, payload):
        self.payload, self.calls = payload, 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls += 1
        assert "<story id=" in kw["messages"][0]["content"] and kw["fallbacks"] == "default"
        return SimpleNamespace(model=kw["model"], stop_reason="end_turn", usage=SimpleNamespace(input_tokens=900, output_tokens=150),
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def test_search_only_published(db_url, tmp_path):
    with session_scope(db_url) as s:
        _briefs(s)
        found = ask.search(s, "solar tenders in Uganda?")
        assert [b.headline for b in found] == ["SAMPLE: Uganda opens solar tender"]
        assert ask.search(s, "the of and") == []
        res = ask.ask(s, "Kenya port", _settings(db_url, tmp_path))  # AI off: free search only
        assert res.stories[0].headline == "SAMPLE: Kenya port volumes" and res.text == ""
        assert s.query(AiSpend).count() == 0


def test_ai_answer_must_cite_found_stories(db_url, tmp_path):
    settings = _settings(db_url, tmp_path, ask_ai=True)
    with session_scope(db_url) as s:
        _briefs(s)
        uid = ask.search(s, "solar Uganda")[0].id
        good = FakeClient({"answer": "Uganda has opened a solar tender.", "story_ids": [uid]})
        res = ask.ask(s, "solar Uganda", settings, client=good)
        assert res.text == "Uganda has opened a solar tender." and res.used == [uid]
        assert s.query(AiSpend).one().actual_usd is not None  # spend recorded in the budget
        bad = FakeClient({"answer": "Made up.", "story_ids": [999]})
        assert ask.ask(s, "solar Uganda", settings, client=bad).text == ""
        none = FakeClient({"answer": "No sources.", "story_ids": []})
        assert ask.ask(s, "solar Uganda", settings, client=none).text == ""
        nothing = FakeClient({"answer": "x", "story_ids": []})
        assert ask.ask(s, "zebra crossing", settings, client=nothing).stories == [] and nothing.calls == 0


def test_daily_limit_and_public_page(db_url, tmp_path):
    from eaiag.public.app import create_app

    settings = _settings(db_url, tmp_path, ask_ai=True, ask_daily_limit=1)
    with session_scope(db_url) as s:
        _briefs(s)
        uid = ask.search(s, "solar Uganda")[0].id
        ask.ask(s, "solar Uganda", settings, client=FakeClient({"answer": "A.", "story_ids": [uid]}))
        res = ask.ask(s, "solar Uganda", settings, client=FakeClient({"answer": "B.", "story_ids": [uid]}))
        assert res.text == "" and "paused" in res.note
    client = TestClient(create_app(_settings(db_url, tmp_path)))
    page = client.get("/ask", params={"q": "<script>solar</script> Uganda"}).text
    assert "Uganda opens solar tender" in page and "<script>solar" not in page and "Unapproved" not in page
    assert "/brief/" in page and "Ask our archive" in client.get("/ask").text
