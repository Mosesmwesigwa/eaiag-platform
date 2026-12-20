import sqlite3

from sqlalchemy import inspect

from eaiag.db import get_engine, init_db, session_scope
from eaiag.models import Brief, Subscriber


def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    # A database from an earlier version: subscribers and briefs without the newer columns.
    con.executescript("""
        CREATE TABLE subscribers (id INTEGER PRIMARY KEY, email VARCHAR(254) UNIQUE, name VARCHAR(100), sectors JSON,
            countries JSON, language VARCHAR(5), status VARCHAR(20), subscribed_at DATETIME, unsubscribed_at DATETIME,
            created_at DATETIME);
        INSERT INTO subscribers (email, name, sectors, countries, language, status) VALUES
            ('old@example.org', '', '["energy"]', '[]', 'en', 'subscribed');
        CREATE TABLE briefs (id INTEGER PRIMARY KEY, item_id INTEGER, headline TEXT, summary TEXT, reported_fact TEXT,
            claim TEXT, analysis TEXT, sectors JSON, countries JSON, region VARCHAR(40), stage VARCHAR(20), deadline DATE,
            deadline_note VARCHAR(200), sources JSON, explore_links JSON, label VARCHAR(20), checks JSON,
            needs_specialist BOOLEAN, specialist_signed_by VARCHAR(100), status VARCHAR(20), editor_note TEXT,
            approved_by VARCHAR(100), approved_at DATETIME, edition_id INTEGER, ai_model VARCHAR(60), created_at DATETIME,
            updated_at DATETIME, corrections JSON);
        INSERT INTO briefs (headline, summary, status, label) VALUES ('SAMPLE: old', 'SAMPLE.', 'published', 'reported');
    """)
    con.commit()
    con.close()
    url = f"sqlite:///{path}"
    added = init_db(url)
    assert "subscribers.watch" in added and "subscribers.alerts" in added and "briefs.byline" in added
    cols = {c["name"] for c in inspect(get_engine(url)).get_columns("subscribers")}
    assert {"watch", "alerts", "last_alert_at"} <= cols
    assert "ads" in inspect(get_engine(url)).get_table_names()
    with session_scope(url) as s:
        sub = s.query(Subscriber).one()
        assert sub.watch == [] and sub.alerts == "off" and sub.sectors == ["energy"]
        assert s.query(Brief).one().byline == ""
    assert init_db(url) == []  # safe to run again
