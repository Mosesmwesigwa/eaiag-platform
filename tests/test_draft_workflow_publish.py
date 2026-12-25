import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from eaiag import workflow
from eaiag.budget import Budget
from eaiag.collect import Collector, shortlist
from eaiag.draft import Drafter
from eaiag.checks import run_checks
from eaiag.models import AuditLog, Brief, Edition, Item, Source
from eaiag.publish import PublishError, build_site, publish_edition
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
    items = sorted(shortlist(session, limit=5, now=NOW), key=lambda i: i.title)  # cold chain first, then Nigeria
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
    items = shortlist(session, limit=5, now=NOW)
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
        workflow.approve(session, brief, "editor", "ok", now=NOW)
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


def _brief(session, title, published, **extra):
    src = session.query(Source).first() or Source(key="t", name="T", url="https://t.example", permitted_use="test")
    session.add(src)
    session.flush()
    item = Item(source_id=src.id, url=f"https://t.example/{title}", title=title, summary="", content_hash=title, published_at=published)
    session.add(item)
    session.flush()
    b = Brief(item_id=item.id, headline=title, summary="SAMPLE", checks=[], region=extra.pop("region", "East Africa"),
              sources=[{"title": title, "url": item.url, "publisher": "Example News"}], **extra)
    session.add(b)
    session.flush()
    return b


def test_stories_go_live_every_morning(session, tmp_path):
    for n in range(3):
        workflow.approve(session, _brief(session, f"story {n}", NOW - timedelta(days=n)), "owner", now=NOW)
    result = publish_edition(session, tmp_path, "https://eaiag.example", now=NOW)  # a Saturday
    assert result.edition == "2026-12-19-day" and len(result.published) == 3
    assert "Daily stories" in (tmp_path / "edition" / "2026-12-19-day.html").read_text(encoding="utf-8")


def test_seven_day_rule_at_approval_and_publication(session, tmp_path):
    old = _brief(session, "old", NOW - timedelta(days=8))
    future = _brief(session, "future", NOW + timedelta(days=300))
    tender = _brief(session, "tender", NOW - timedelta(days=40), deadline=date(2027, 1, 30))
    ageing = _brief(session, "ageing", NOW - timedelta(days=6))
    for b in (old, future):
        with pytest.raises(workflow.WorkflowError, match="Too old"):
            workflow.approve(session, b, "owner", now=NOW)
    for b in (tender, ageing):
        workflow.approve(session, b, "owner", now=NOW)
    result = publish_edition(session, tmp_path, "https://eaiag.example", now=NOW + timedelta(days=2))
    assert result.published == [tender.id] and result.held[0][0] == ageing.id
    # The clean-up rejects waiting drafts that are too old and records each one.
    assert [i for i, _ in workflow.reject_stale(session, NOW + timedelta(days=2))] == [old.id, future.id, ageing.id]
    assert session.query(AuditLog).filter_by(action="reject").count() == 3


def test_readers_are_never_told_the_text_was_cut_off():
    def fails(text):
        b = Brief(headline="x", summary=text, reported_fact="", claim="", analysis="", sources=[{"title": "x", "url": "https://x.example"}])
        return any("cut off" in c["text"] for c in run_checks(b, text) if c["result"] == "fail")
    assert fails("The source text is truncated, so further details are not available.")
    assert fails("The published excerpt mentions gas but is cut off before giving details.")
    assert not fails("Power was cut off in Lagos after the grid failed.")
    assert not fails("The company listed its shares; the notice sets out the terms.")


def test_front_page_leads_with_world_news_and_story_has_source_button(session, tmp_path):
    _brief(session, "africa story", NOW, status="published", approved_at=NOW, analysis="Exporters could gain.")
    world = _brief(session, "world story", NOW - timedelta(days=2), region="Global Markets", status="published", approved_at=NOW,
                   analysis="Interpretation: borrowing could cost less.", claim="The bank says so.", reported_fact="Rates fell.")
    build_site(session, tmp_path, "https://eaiag.example", NOW, public_url="")
    page = lambda p: (tmp_path / p).read_text(encoding="utf-8")
    home = page("index.html")
    assert home.index("world story") < home.index("africa story") and "<b>For Africa:</b> Borrowing" in home
    menu = home[home.index('<nav class="main"'):home.index("</nav>")]
    assert [menu.count(x) for x in ("<a ", ">World<", ">Africa<", ">Sectors<", ">Opportunities<")] == [4, 1, 1, 1, 1]
    assert "<video" not in home and "<script" not in home
    story = page(f"brief/{world.id}.html")
    assert "Read the full story at Example News" in story and 'href="https://t.example/world story"' in story
    assert story.index("Read the full story") < story.index("Reported fact") < story.index("Official claim") < story.index("Our analysis")
    assert "mailto:engage@eaiag.com" in story
    assert "world story" in page("world.html") and "africa story" not in page("world.html")
    assert "africa story" in page("africa.html") and "world story" not in page("africa.html")
    assert "/sector/tech.html" in page("sectors.html")
