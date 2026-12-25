import json

import httpx

from eaiag import apis
from eaiag.collect import Collector, shortlist
from eaiag.models import Item, Source
from conftest import NOW


def _client(payload: bytes, robots: str = "User-agent: *\nDisallow: /\n"):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return httpx.Response(200, content=payload)
    return httpx.Client(transport=httpx.MockTransport(handler))


def _source(session, kind, url="https://api.example.org/v2/doc"):
    src = Source(key=kind, name=kind, url=url, kind=kind, publisher=kind, permitted_use="test", active=True)
    session.add(src)
    session.flush()
    return src


GDELT = json.dumps({"articles": [
    {"url": "https://media.example.com/kenya-port", "title": "Kenya port expansion draws investors",
     "seendate": "20261218T101500Z"}]}).encode()


def test_gdelt_items_are_leads_not_drafts(session):
    src = _source(session, "gdelt")
    res = Collector(session, "test", client=_client(GDELT, robots="")).collect_source(src, NOW)
    assert (res.new, res.leads, res.error) == (0, 1, "")
    item = session.query(Item).one()
    assert item.status == "lead" and item.published_at.day == 18
    assert not shortlist(session, 10, now=NOW)


def test_worldbank_notice_keeps_facts_and_link(session):
    data = json.dumps({"procnotices": [{"id": "OP00012345", "notice_type": "Invitation for Bids",
        "bid_description": "Uganda rural electrification transformers", "project_ctry_name": "Uganda",
        "submission_deadline_date": "2027-01-30", "noticedate": "15-Dec-2026"}]}).encode()
    entry = apis.worldbank(data)[0]
    assert entry.link.endswith("OP00012345") and "Submission deadline: 2027-01-30" in entry.summary
    assert entry.published.month == 12


def test_arxiv_follows_api_terms_not_crawler_robots(session):
    atom = b"""<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom'><entry><title>AI for Rwanda farm credit</title>
    <link href='https://arxiv.org/abs/2612.00001'/><summary>Paper.</summary><published>2026-12-17T00:00:00Z</published></entry></feed>"""
    src = _source(session, "arxiv", "https://export.arxiv.org/api/query?search_query=Africa")
    res = Collector(session, "test", client=_client(atom)).collect_source(src, NOW)
    assert res.new == 1 and res.error == ""


def test_robots_still_blocks_other_apis(session):
    src = _source(session, "federal_register")
    res = Collector(session, "test", client=_client(b"{}")).collect_source(src, NOW)
    assert res.error == "robots.txt does not allow collection"


def test_free_keys_are_required_before_calling(session, monkeypatch):
    monkeypatch.delenv("EAIAG_OPENALEX_KEY", raising=False)
    src = _source(session, "openalex")
    res = Collector(session, "test", client=_client(b"{}", robots="")).collect_source(src, NOW)
    assert "free account key" in res.error
    monkeypatch.setenv("EAIAG_OPENALEX_KEY", "k")
    assert "api_key=k" in apis.prepare_url("openalex", "https://api.openalex.org/works?search=Kenya")


def test_relative_feed_links_are_resolved(session):
    rss = b"""<?xml version='1.0'?><rss version='2.0'><channel><title>x</title><item><title>Kenya bank rate decision</title>
    <link>/en/home/publications/rate-decision</link><pubDate>Thu, 17 Dec 2026 08:00:00 GMT</pubDate></item></channel></rss>"""
    src = _source(session, "rss", "https://bank.example.org/feed")
    Collector(session, "test", client=_client(rss, robots="")).collect_source(src, NOW)
    assert session.query(Item).one().url == "https://bank.example.org/en/home/publications/rate-decision"


def test_other_readers_parse_metadata_only():
    cr = apis.crossref(json.dumps({"message": {"items": [{"title": ["Mobile money in Ghana"], "URL": "https://doi.org/10.1/x",
                                    "issued": {"date-parts": [[2026, 11]]}, "abstract": "long text"}]}}).encode())[0]
    assert cr.link == "https://doi.org/10.1/x" and "long text" not in cr.summary
    fr = apis.federal_register(json.dumps({"results": [{"title": "Critical minerals tariff notice",
                                           "html_url": "https://www.federalregister.gov/d/1", "publication_date": "2026-12-01"}]}).encode())[0]
    assert fr.published.year == 2026
    rw = apis.reliefweb(json.dumps({"data": [{"fields": {"title": "Sudan food prices", "url_alias": "https://reliefweb.int/r/1",
                                    "source": [{"name": "WFP"}], "date": {"created": "2026-12-10T00:00:00+00:00"}}}]}).encode())[0]
    assert rw.lead and rw.summary == "Published by WFP."
