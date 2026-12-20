from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from eaiag.db import init_db, session_scope
from eaiag.models import Source

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 19, 6, 0, tzinfo=timezone.utc)


@pytest.fixture()
def db_url(tmp_path):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    init_db(url)
    return url


@pytest.fixture()
def session(db_url):
    with session_scope(db_url) as s:
        yield s


@pytest.fixture()
def feed_client():
    feed = (FIXTURES / "feed.xml").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, content=feed)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture()
def source(session):
    src = Source(key="test", name="Test feed", url="https://news.example.com/feed.xml", publisher="Example News", permitted_use="test")
    session.add(src)
    session.flush()
    return src
