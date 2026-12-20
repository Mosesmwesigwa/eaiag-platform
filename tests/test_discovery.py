import pytest
from eaiag import taxonomy as tags
from eaiag.discovery import preview, health
from eaiag.collect import Collector, shortlist
from eaiag.models import Item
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
    assert not shortlist(session, 10)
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
    assert not shortlist(session, 10)
    source.active = True
    session.flush()
    assert len(shortlist(session, 10)) == 1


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


def test_world_stories_go_to_global_markets(session, source, feed_client):
    Collector(session, "test", client=feed_client).collect_source(source, NOW)
    items = session.query(Item).filter_by(status="new").all()
    titles = ["Fed holds interest rates as inflation cools", "Copper price hits a record on supply fears",
              "Kenya opens a solar energy investment programme"]
    for item, title in zip(items, titles):
        item.title, item.summary, item.score = title, "", 10
    session.flush()
    chosen = shortlist(session, 4)                  # room for one Global Markets story in four
    assert sorted(i.region for i in chosen) == ["East Africa", tags.GLOBAL]
    assert not tags.is_global_market("Bishkek investment workshop")
    assert tags.region_for([], "Copper price hits a record") == tags.GLOBAL
