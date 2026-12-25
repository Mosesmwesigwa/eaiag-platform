import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from eaiag import newsletter
from eaiag.config import Settings
from eaiag.db import session_scope
from eaiag.mailer import BrevoMailer, Mail, OutboxMailer
from eaiag.models import Brief, Edition, EmailSend, Subscriber
from eaiag.public.app import create_app

NOW = datetime(2026, 12, 22, 4, 5, tzinfo=timezone.utc)


def _settings(db_url, tmp_path, **kw):
    return Settings(database_url=db_url, public_secret="s3cret", public_url="https://join.example.org",
                    site_url="https://eaiag.example.org", email_outbox=tmp_path / "outbox", **kw)


def _edition(session):
    ed = Edition(slug="2026-12-22-tue", kind="tue", focus="Business and markets", published_at=NOW)
    session.add(ed)
    session.flush()
    session.add_all([
        Brief(headline="SAMPLE: Nigeria bank raises capital", summary="SAMPLE CONTENT.", sectors=["business"], countries=["Nigeria"],
              status="published", approved_at=NOW, edition_id=ed.id),
        Brief(headline="SAMPLE: Kenya solar tender opens", summary="SAMPLE CONTENT.", sectors=["energy"], countries=["Kenya"],
              status="published", approved_at=NOW, edition_id=ed.id),
    ])
    session.flush()
    return ed


class FakeBrevo:
    live = True

    def __init__(self, fail_for=()):
        self.sent, self.fail_for = [], set(fail_for)

    def send(self, mail: Mail) -> str:
        if mail.to in self.fail_for:
            from eaiag.mailer import MailError
            raise MailError("rejected")
        self.sent.append(mail)
        return f"<m{len(self.sent)}@brevo>"


def test_signup_is_simple_and_interests_are_kept(session):
    sub = newsletter.subscribe(session, " Amina@Example.COM ", "Amina", ["energy", "nonsense"], ["Kenya", "Atlantis"])
    assert (sub.email, sub.status, sub.sectors, sub.countries) == ("amina@example.com", "subscribed", ["energy"], ["Kenya"])
    with pytest.raises(newsletter.SignupError):
        newsletter.subscribe(session, "not-an-email")
    sub.status = "unsubscribed"
    assert newsletter.subscribe(session, "amina@example.com").status == "subscribed"
    assert session.query(Subscriber).count() == 1


def test_send_personalises_and_never_sends_twice(session, db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    ed = _edition(session)
    newsletter.subscribe(session, "amina@example.com", sectors=["energy"])
    newsletter.subscribe(session, "obi@example.com")
    gone = newsletter.subscribe(session, "gone@example.com")
    gone.status = "unsubscribed"
    mailer = FakeBrevo()
    res = newsletter.send_edition(session, ed, mailer, settings, NOW)
    assert res.sent == 2 and [m.to for m in mailer.sent] == ["amina@example.com", "obi@example.com"]
    amina = mailer.sent[0]
    assert amina.subject == "EAIAG Tuesday: SAMPLE: Kenya solar tender opens"  # her sector first
    assert "For you" in amina.html and "List-Unsubscribe-Post" in amina.headers
    assert amina.headers["List-Unsubscribe"].startswith("<https://join.example.org/unsubscribe?s=")
    assert newsletter.send_edition(session, ed, mailer, settings, NOW).sent == 0


def test_daily_free_allowance_carries_over(session, db_url, tmp_path):
    settings = _settings(db_url, tmp_path, email_daily_limit=2)
    ed = _edition(session)
    for i in range(3):
        newsletter.subscribe(session, f"r{i}@example.com")
    res = newsletter.send_edition(session, ed, FakeBrevo(), settings, NOW)
    assert (res.sent, res.waiting) == (2, 1)
    tomorrow = NOW.replace(day=23)
    assert newsletter.send_edition(session, ed, FakeBrevo(), settings, tomorrow).sent == 1


def test_outbox_previews_do_not_count_as_sent(session, db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    ed = _edition(session)
    newsletter.subscribe(session, "amina@example.com")
    res = newsletter.send_edition(session, ed, OutboxMailer(tmp_path / "outbox", "news@x.org", "EAIAG"), settings, NOW)
    assert res.sent == 1 and list((tmp_path / "outbox").glob("*.eml"))
    assert session.query(EmailSend).count() == 0
    assert newsletter.send_edition(session, ed, FakeBrevo(), settings, NOW).sent == 1  # the real send still happens


def test_brevo_request_shape():
    seen = {}

    def handler(request):
        seen["key"], seen["body"] = request.headers["api-key"], request.content
        return httpx.Response(201, json={"messageId": "<abc@smtp-relay>"})
    mailer = BrevoMailer("k", "news@x.org", "EAIAG", httpx.Client(transport=httpx.MockTransport(handler)))
    assert mailer.send(Mail("a@b.org", "S", "<p>h</p>", "t", tags=["ed"])) == "<abc@smtp-relay>"
    body = json.loads(seen["body"])
    assert seen["key"] == "k" and body["to"] == [{"email": "a@b.org"}] and body["tags"] == ["ed"]


def test_public_signup_unsubscribe_and_webhook(db_url, tmp_path):
    settings = _settings(db_url, tmp_path)
    client = TestClient(create_app(settings))
    assert "Kenya" in client.get("/subscribe").text
    r = client.post("/subscribe", data={"email": "amina@example.com", "sectors": ["energy", "farming"], "countries": ["Uganda"]})
    assert r.status_code == 200 and "subscribed" in r.text
    assert client.post("/subscribe", data={"email": "bot@example.com", "website": "x"}).status_code == 200
    assert client.post("/subscribe", data={"email": "nope"}).status_code == 400
    with session_scope(db_url) as s:
        subs = s.query(Subscriber).all()
        assert [x.email for x in subs] == ["amina@example.com"] and subs[0].sectors == ["energy", "farming"]
        sub = subs[0]
        ed = _edition(s)
        s.add(EmailSend(edition_id=ed.id, subscriber_id=sub.id, message_id="<m1@brevo>"))
        token, sid = newsletter.unsubscribe_token("s3cret", sub), sub.id
    hook = f"/brevo/webhook?token={newsletter.webhook_token('s3cret')}"
    assert client.post("/brevo/webhook?token=wrong", json={}).status_code == 403
    events = [{"event": "unique_opened", "message-id": "<m1@brevo>", "email": "amina@example.com"},
              {"event": "click", "message-id": "<m1@brevo>", "link": "https://eaiag.example.org/brief/2.html"},
              {"event": "click", "message-id": "<m1@brevo>", "link": "javascript:alert(1)"}]
    assert client.post(hook, json=events).json() == {"received": 3, "matched": 3}
    with session_scope(db_url) as s:
        stats = newsletter.edition_stats(s)[0]
        assert (stats["sent"], stats["opened"], stats["clicked"]) == (1, 1, 1)
        assert stats["top_links"] == [("https://eaiag.example.org/brief/2.html", 1)]
    assert client.post(f"/unsubscribe?s={sid}&t=bad").status_code == 400
    assert "Unsubscribe" in client.get(f"/unsubscribe?s={sid}&t={token}").text
    assert client.post(f"/unsubscribe?s={sid}&t={token}").status_code == 200
    with session_scope(db_url) as s:
        assert s.get(Subscriber, sid).status == "unsubscribed"


def test_bounce_stops_future_sends(session):
    sub = newsletter.subscribe(session, "bad@example.com")
    ed = _edition(session)
    session.add(EmailSend(edition_id=ed.id, subscriber_id=sub.id, message_id="<x>"))
    session.flush()
    assert newsletter.record_event(session, {"event": "hard_bounce", "message-id": "<x>"})
    assert sub.status == "unsubscribed"
    assert not newsletter.record_event(session, {"event": "opened", "message-id": "<unknown>"})


def test_sponsor_is_labelled_and_short_links_exist(session, db_url, tmp_path):
    from eaiag.publish import build_site
    settings = _settings(db_url, tmp_path)
    ed = _edition(session)
    ed.sponsor_name, ed.sponsor_url = "SAMPLE Bank", "https://bank.example.org"
    sub = newsletter.subscribe(session, "amina@example.com")
    html = newsletter.edition_mail(settings, ed, session.query(Brief).all(), sub).html
    assert "Sponsored." in html and "Sponsors do not choose or edit" in html and "https://bank.example.org" in html
    build_site(session, tmp_path / "site", "https://eaiag.example.org", NOW, public_url="https://join.example.org")
    redirects = (tmp_path / "site" / "_redirects").read_text(encoding="utf-8")
    assert ["/newsletter", "https://join.example.org/subscribe", "302"] in [r.split() for r in redirects.splitlines()] and "/deals" in redirects
    assert 'action="https://join.example.org/subscribe"' in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
