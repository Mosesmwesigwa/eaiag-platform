from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from eaiag import alerts, newsletter
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.mailer import OutboxMailer
from eaiag.models import AlertSend, Brief, Subscriber

NOW = datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)


class Fake:
    live = True

    def __init__(self):
        self.sent = []

    def send(self, mail):
        self.sent.append(mail)
        return f"<m{len(self.sent)}>"


def _settings(db_url, tmp_path, **kw):
    return Settings(database_url=db_url, public_secret="s3cret", public_url="https://join.example.org",
                    site_url="https://eaiag.example.org", email_outbox=tmp_path / "out", whatsapp_dir=tmp_path / "wa", **kw)


def _briefs(s):
    s.add_all([
        Brief(headline="SAMPLE: SGR freight volumes rise", summary="SAMPLE CONTENT for tests.", sectors=["transport"],
              countries=["Kenya"], status="published", approved_at=NOW - timedelta(hours=3)),
        Brief(headline="SAMPLE: Ghana cocoa outlook", summary="SAMPLE CONTENT for tests.", sectors=["farming"],
              countries=["Ghana"], status="published", approved_at=NOW - timedelta(hours=2)),
        Brief(headline="SAMPLE: Old story", summary="SAMPLE.", sectors=["transport"], countries=["Kenya"],
              status="published", approved_at=NOW - timedelta(days=3)),
    ])
    s.flush()


def test_watch_words_and_alerts(db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    assert newsletter.parse_watch("SGR, mobile money ,sgr\n x, Lake Albert") == ["SGR", "mobile money", "Lake Albert"]
    with session_scope(db_url) as s:
        _briefs(s)
        a = newsletter.subscribe(s, "a@example.org", watch=["SGR"], alerts=True)
        newsletter.subscribe(s, "b@example.org", countries=["Ghana"])  # alerts off
        c = newsletter.subscribe(s, "c@example.org", sectors=["health"], alerts=True)  # nothing matches
        fake = Fake()
        res = alerts.send_alerts(s, fake, settings, NOW)
        assert res.sent == 1 and fake.sent[0].to == "a@example.org"
        assert "SGR freight" in fake.sent[0].subject and "Old story" not in fake.sent[0].html
        assert "utm_source=alert" in fake.sent[0].html and "List-Unsubscribe" in fake.sent[0].headers
        assert a.last_alert_at == NOW and c.last_alert_at is None
        assert alerts.send_alerts(s, fake, settings, NOW + timedelta(hours=1)).sent == 0  # one a day
        assert newsletter.sent_today(s, NOW) == 1  # shares the daily allowance


def test_outbox_records_nothing_and_whatsapp_digest(db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    with session_scope(db_url) as s:
        _briefs(s)
        newsletter.subscribe(s, "a@example.org", sectors=["farming"], alerts=True)
        mailer = OutboxMailer(tmp_path / "out", "news@example.org", "EAIAG")
        assert alerts.send_alerts(s, mailer, settings, NOW).sent == 1
        assert s.query(AlertSend).count() == 0 and s.query(Subscriber).one().last_alert_at is None
        text = alerts.whatsapp_digest(s, settings, NOW)
        assert "SGR freight" in text and "Ghana cocoa" in text and "Old story" not in text
        assert "utm_source=whatsapp" in text and "/newsletter" in text
        assert alerts.write_digest(s, settings, NOW).read_text(encoding="utf-8") == text


def test_public_form_saves_watchlist(db_url, tmp_path):
    from eaiag.public.app import create_app

    client = TestClient(create_app(_settings(db_url, tmp_path)))
    assert "Watch list" in client.get("/subscribe").text
    client.post("/subscribe", data={"email": "w@example.org", "watch": "Lake Albert, <script>", "alerts": "daily"})
    with session_scope(db_url) as s:
        sub = s.query(Subscriber).one()
        assert sub.alerts == "daily" and sub.watch == ["Lake Albert", "<script>"]


def test_editor_whatsapp_page(db_url, tmp_path):
    import base64

    from eaiag.editor.app import create_app

    settings = _settings(db_url, tmp_path, editor_token="secret")
    client = TestClient(create_app(settings))
    hdr = {"Authorization": "Basic " + base64.b64encode(b"Amina:secret").decode()}
    page = client.get("/whatsapp", headers=hdr)
    assert page.status_code == 200 and "EAIAG daily" in page.text
