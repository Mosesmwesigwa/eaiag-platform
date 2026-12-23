import json
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from eaiag import workflow
from eaiag.budget import Budget
from eaiag.collect import Collector, shortlist
from eaiag.draft import Drafter
from eaiag.models import Brief, Edition, Item
from eaiag.publish import PublishError, publish_edition
from conftest import NOW


class FakeMessages:
    def __init__(self, payloads):
        self.payloads = payloads
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        payload = self.payloads[len(self.calls) - 1]
        return SimpleNamespace(
            model=kwargs["model"], stop_reason=payload.get("stop_reason", "end_turn"),
            usage=SimpleNamespace(input_tokens=1200, output_tokens=400),
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=json.dumps(payload.get("data", {})))],
        )


def fake_client(payloads):
    return SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages(payloads)))


COLD = {"headline": "Kenya cold chain hub secures US$48m financing", "summary": "A refrigerated logistics hub near Nairobi has agreed US$48m in debt financing.",
        "reported_fact": "The hub agreed US$48m in debt financing.", "claim": "The sponsor says a tender will open in March.",
        "analysis": "Equipment suppliers in Uganda and Rwanda could prepare bids.", "stage": "financing", "deadline": "", "deadline_note": "",
        "sectors": ["transport", "farming"], "countries": ["Kenya", "Uganda", "Rwanda"]}
GRID = {"headline": "Nigeria mini-grid round opens", "summary": "Developers can bid for solar mini-grid sites in four states.",
        "reported_fact": "A new bidding round opened.", "claim": "", "analysis": "Developers with operating sites should look.",
        "stage": "tender_open", "deadline": "2027-03-03", "deadline_note": "Bids close 3 March 2027, 12:00 WAT.",
        "sectors": ["energy"], "countries": ["Nigeria"]}


@pytest.fixture()
def drafted(session, source, feed_client):
    Collector(session, "t", client=feed_client).collect_source(source, now=NOW)
    items = sorted(shortlist(session, limit=5), key=lambda i: i.title)  # cold chain first, then Nigeria
    client = fake_client([{"data": COLD}, {"data": GRID}])
    drafter = Drafter(session, Budget(session, 10.0), "claude-opus-5-5", client=client)
    outcomes = drafter.draft_items(items)
    return session, outcomes, client


def test_drafting_creates_checked_briefs(drafted):
    session, outcomes, client = drafted
    assert all(o.brief_id for o in outcomes)
    call = client.beta.messages.calls[0]
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["fallbacks"] == "default"
    assert "<source_text>" in call["messages"][0]["content"]
    cold = session.query(Brief).filter(Brief.headline.like("Kenya%")).one()
    assert cold.label == "reported" and cold.status == "pending"
    assert cold.sources[0]["url"] == "https://news.example.com/cold-chain"
    assert all(c["result"] != "fail" for c in cold.checks)
    grid = session.query(Brief).filter(Brief.headline.like("Nigeria%")).one()
    assert grid.deadline == date(2027, 3, 3)
    assert any("matches the source" in c["text"] for c in grid.checks)
    assert Budget(session, 10.0).status().committed == pytest.approx(2 * (1200 * 4 + 400 * 20) / 1e6)


def test_invented_figure_fails_check(session, source, feed_client):
    Collector(session, "t", client=feed_client).collect_source(source, now=NOW)
    item = session.query(Item).filter(Item.title.like("Nigeria%")).one()
    bad = dict(GRID, summary="Developers can bid for 250 mini-grid sites.")
    Drafter(session, Budget(session, 10.0), "claude-opus-5-5", client=fake_client([{"data": bad}])).draft_item(item)
    brief = session.query(Brief).one()
    assert any(c["result"] == "fail" and "250" in c["text"] for c in brief.checks)
    with pytest.raises(workflow.WorkflowError):
        workflow.approve(session, brief, "editor")


def test_refusal_skips_item(session, source, feed_client):
    Collector(session, "t", client=feed_client).collect_source(source, now=NOW)
    item = session.query(Item).filter(Item.title.like("Nigeria%")).one()
    out = Drafter(session, Budget(session, 10.0), "claude-opus-5-5", client=fake_client([{"stop_reason": "refusal"}])).draft_item(item)
    assert out.brief_id is None and item.status == "skipped"


def test_budget_stops_drafting(session, source, feed_client):
    Collector(session, "t", client=feed_client).collect_source(source, now=NOW)
    items = shortlist(session, limit=5)
    outs = Drafter(session, Budget(session, 0.01), "claude-opus-5-5", client=fake_client([])).draft_items(items)
    assert len(outs) == 1 and outs[0].budget_stop


def test_specialist_gate(session):
    brief = Brief(headline="Land lease rules", summary="Draft rules", sectors=["land"], needs_specialist=True,
                  sources=[{"title": "x", "url": "https://x.example"}], checks=[])
    session.add(brief)
    session.flush()
    with pytest.raises(workflow.WorkflowError):
        workflow.approve(session, brief, "editor")
    workflow.sign_off_specialist(session, brief, "specialist")
    workflow.approve(session, brief, "editor")
    assert brief.status == "approved"


def test_publish_edition_and_site(drafted, tmp_path):
    session, outcomes, _ = drafted
    for brief in session.query(Brief):
        workflow.approve(session, brief, "editor", "ok")
    friday = datetime(2026, 12, 18, 4, 0, tzinfo=timezone.utc)  # 07:00 EAT Friday
    result = publish_edition(session, tmp_path / "site", "https://eaiag.example", now=friday)
    assert result.edition == "2026-12-18-fri"
    assert len(result.published) == 2 and "target" in result.warning
    site = tmp_path / "site"
    index = (site / "index.html").read_text(encoding="utf-8")
    assert "Kenya cold chain hub" in index and "Reported" in index
    edition = (site / "edition" / "2026-12-18-fri.html").read_text(encoding="utf-8")
    assert edition.index("Nigeria mini-grid") < edition.index("Kenya cold chain")  # deadlines first on Friday
    assert (site / "feed.xml").exists() and (site / "static" / "site.css").exists()
    assert "javascript:" not in index
    with pytest.raises(PublishError):
        publish_edition(session, site, "https://eaiag.example", now=friday)  # never twice


def test_publish_holds_expired_deadline(session, tmp_path):
    expired = Brief(headline="Old tender", summary="Closed", status="approved", deadline=date(2026, 12, 1), checks=[],
                    sources=[{"title": "x", "url": "https://x.example"}], approved_at=datetime(2026, 11, 30, tzinfo=timezone.utc))
    session.add(expired)
    session.flush()
    with pytest.raises(PublishError):
        publish_edition(session, tmp_path, "https://eaiag.example", kind="tue", now=NOW)
    assert expired.status == "changes"


def test_wrong_day_needs_override(session, tmp_path):
    with pytest.raises(PublishError):
        publish_edition(session, tmp_path, "https://eaiag.example", now=NOW)  # Saturday


def test_daily_publishing_then_edition_gathers(session, tmp_path):
    from eaiag.publish import publish_approved

    def approved(headline, day):
        b = Brief(headline=headline, summary="SAMPLE.", status="approved", checks=[], label="reported",
                  sources=[{"title": "x", "url": "https://x.example"}], approved_at=datetime(2026, 12, day, tzinfo=timezone.utc))
        session.add(b)
        session.flush()
        return b

    monday = approved("SAMPLE: Monday story", 21)
    r1 = publish_approved(session, tmp_path, "https://eaiag.example", now=datetime(2026, 12, 21, 4, tzinfo=timezone.utc))
    assert r1.published == [monday.id] and monday.status == "published" and monday.edition_id is None
    assert "SAMPLE: Monday story" in (tmp_path / "index.html").read_text(encoding="utf-8")
    with pytest.raises(PublishError):  # nothing new approved
        publish_approved(session, tmp_path, "https://eaiag.example", now=datetime(2026, 12, 21, 5, tzinfo=timezone.utc))
    tuesday = approved("SAMPLE: Tuesday story", 22)
    edition = publish_edition(session, tmp_path, "https://eaiag.example", now=datetime(2026, 12, 22, 4, tzinfo=timezone.utc))
    assert sorted(edition.published) == sorted([monday.id, tuesday.id])
    assert monday.edition_id == tuesday.edition_id is not None
