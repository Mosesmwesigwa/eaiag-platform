from datetime import timedelta

import pytest
from eaiag import taxonomy as tags
from eaiag.discovery import preview, health
from eaiag.collect import Collector, shortlist
from eaiag.models import Item, Source
from conftest import NOW


@pytest.mark.parametrize("title,region,sector", [
    ("ECOWAS trade corridor", "West Africa", "transport"),
    ("COMESA investment report", "Africa", "invest"),
    ("AfCFTA freight agreement", "Africa", "transport"),
    ("Ugandan real estate financing", "East Africa", "realestate"),
    ("Lagos housing market", "West Africa", "realestate"),
    ("CAF football sponsorship", "Africa", "sports"),
    ("Investissement au Sénégal", "West Africa", "invest"),
    ("Energia em Moçambique", "Southern Africa", "energy"),
    ("Kilimo Nairobi", "East Africa", "farming"),
    ("Kenya transport and trade financing", "East Africa", "transport"),
])
def test_signals(title, region, sector):
    assert tags.africa_region(title) == region
    assert sector in tags.classify_sectors(title)


def test_review_only():
    title = "Uganda solar energy tender"
    data = {"message": {"items": [{"title": [title], "URL": "https://example.org/doi"}]}}
    assert list(preview("crossref", data))[0]["opportunity_lead"]
    assert list(preview("openalex", {"results": [{"display_name":title, "id":"https://example.org/a"}]}))[0]["review_required"]
    for kind in ("social", "geo"):
        assert len(list(preview(kind, [{"title":title,"url":"https://example.org/a"}]*2))) == 1


def test_exclude_unrelated(session, source, feed_client):
    assert not tags.africa_region("Papua New Guinea LNG")
    collector = Collector(session, "test", client=feed_client)
    collector.collect_source(source, NOW)
    assert health(source, NOW) == "ok"
    for item in session.query(Item):
        item.title, item.summary, item.score = "Bishkek investment workshop", "", 99
    assert not shortlist(session, 10, now=NOW)
    source.active = False
    assert collector.collect_source(source, NOW).error == "inactive source"


def test_closed_by_default(tmp_path):
    from eaiag.sources import read_registry, SourceError
    path = tmp_path / "sources.yaml"
    for flags in ["active: true", "active: 'false'", "active: true, status: approved, tier: later"]:
        path.write_text("sources:\n  - {key: x, url: https://x.example, name: X, permitted_use: review, "+flags+"}", encoding="utf-8")
        with pytest.raises(SourceError):
            read_registry(path)


def test_duplicate_titles_and_revocation(session, source, feed_client):
    Collector(session, "test", client=feed_client).collect_source(source, NOW)
    items = session.query(Item).filter_by(status="new").all()
    for item in items:
        item.title = "Kenya opens solar investment programme for new projects"
        item.score = 10
    source.active = False
    session.flush()
    assert not shortlist(session, 10, now=NOW)
    source.active = True
    session.flush()
    assert len(shortlist(session, 10, now=NOW)) == 1


@pytest.mark.parametrize("title", [
    "African swine fever spreads in Vietnam",
    "African American entrepreneurs launch a fund in Atlanta",
    "Bishkek investment workshop",
])
def test_bare_african_is_not_enough(title):
    assert tags.africa_region(title) is None


@pytest.mark.parametrize("title", [
    "African banks raise capital for trade finance",
    "Investors pile into Africa's fintech startups",
    "The African Union adopts carbon market rules",
])
def test_africa_as_business_subject(title):
    assert tags.africa_region(title) == "Africa"


def _items(session, rows):
    """rows: (source key, title, age in days)"""
    made = []
    for n, (key, title, age) in enumerate(rows):
        src = session.query(Source).filter_by(key=key).one_or_none()
        if src is None:
            src = Source(key=key, name=key, url=f"https://{key}.example/feed", permitted_use="test")
            session.add(src)
            session.flush()
        item = Item(source_id=src.id, url=f"https://{key}.example/{n}", title=title, summary="", content_hash=str(n),
                    published_at=NOW - timedelta(days=age), collected_at=NOW, score=10 - n / 100, status="new")
        session.add(item)
        made.append(item)
    session.flush()
    return made


def test_world_stories_lead(session):
    _items(session, [
        ("a", "Kenya opens a solar energy investment programme", 1), ("a", "Ghana bank reports higher profit this year", 1),
        ("b", "Uganda signs a railway construction contract", 1), ("b", "Nigeria exports more cocoa to Europe", 1),
        ("c", "Fed holds interest rates as inflation cools", 1), ("c", "Copper price hits a record on supply fears", 1),
        ("d", "ECB cuts interest rates for banks again", 1), ("d", "Oil prices fall as OPEC adds crude", 1)])
    chosen = shortlist(session, 5, now=NOW)
    assert [i.region == tags.GLOBAL for i in chosen] == [True, True, True, False, False]  # 60% world, and world first


def test_one_side_fills_in_when_the_other_is_short(session):
    _items(session, [("a", "Fed holds interest rates as inflation cools", 1), ("b", "Kenya opens a solar energy programme", 1),
                     ("c", "Ghana bank reports higher profit this year", 1), ("d", "Uganda signs a railway contract", 1)])
    assert len(shortlist(session, 4, now=NOW)) == 4


def test_no_source_fills_a_run(session):
    _items(session, [("a", f"Fed holds interest rates for the {n} time", 1) for n in ("first", "second", "third", "fourth")])
    assert len(shortlist(session, 8, now=NOW)) == 2


def test_old_and_future_news_is_never_shortlisted(session):
    old, future, fresh = _items(session, [
        ("a", "Fed holds interest rates as inflation cools", 8), ("b", "Copper price hits a record on supply fears", -300),
        ("c", "ECB cuts interest rates for banks again", 6)])
    assert shortlist(session, 8, now=NOW) == [fresh]
    assert old.status == future.status == "skipped"


def test_old_tender_only_while_open(session):
    still_open, closed = _items(session, [("a", "Uganda electricity transformer tender", 40), ("b", "Kenya road construction tender", 40)])
    still_open.summary = "Submission deadline: 2027-01-30T00:00:00Z."
    closed.summary = "Submission deadline: 2026-12-01T00:00:00Z."
    assert shortlist(session, 8, now=NOW) == [still_open]


def test_global_market_signals():
    assert not tags.is_global_market("Bishkek investment workshop")
    assert tags.region_for([], "Copper price hits a record") == tags.GLOBAL
    assert tags.market_signals("Fed holds interest rates as the dollar and oil prices fall") >= 3
