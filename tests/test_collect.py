from eaiag.collect import Collector, normalise_url, shortlist
from eaiag.models import Item
from conftest import NOW


def test_normalise_url_strips_tracking():
    assert normalise_url("HTTPS://News.Example.com/a/?utm_source=x&id=2#top") == "https://news.example.com/a?id=2"


def test_collect_dedupes_tags_and_ranks(session, source, feed_client):
    result = Collector(session, "test-agent", client=feed_client).collect_source(source, now=NOW)
    assert result.error == ""
    assert result.new == 3 and result.duplicates == 1  # copy of the cold chain story
    items = {i.title: i for i in session.query(Item) if i.status != "duplicate"}
    assert "Bad link" not in items
    cold = items["Kenya cold chain hub secures US$48m financing; equipment tender expected"]
    assert cold.url == "https://news.example.com/cold-chain"
    assert "transport" in cold.sectors and cold.countries[:3] == ["Kenya", "Uganda", "Rwanda"]
    assert cold.region == "East Africa"
    assert cold.score > items["Weather is nice today"].score

    # Collecting again adds nothing.
    again = Collector(session, "test-agent", client=feed_client).collect_source(source, now=NOW)
    assert again.new == 0 and again.duplicates == 0


def test_robots_blocks(session, source, feed_client):
    source.url = "https://news.example.com/private/feed.xml"
    result = Collector(session, "test-agent", client=feed_client).collect_source(source, now=NOW)
    assert "robots" in result.error


def test_shortlist_skips_untagged(session, source, feed_client):
    Collector(session, "test-agent", client=feed_client).collect_source(source, now=NOW)
    chosen = shortlist(session, limit=5, now=NOW)
    assert {i.title for i in chosen} >= {"Nigeria mini-grid programme opens new bidding round"}
    weather = session.query(Item).filter_by(title="Weather is nice today").one()
    assert weather.status == "skipped"
