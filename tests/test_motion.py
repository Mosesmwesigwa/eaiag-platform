from pathlib import Path

from eaiag.charts import chart_figures, chart_name, figures
from eaiag.db import session_scope
from eaiag.models import Brief
from eaiag.publish import build_site

FACT = ("SAMPLE: The port handled US$120 million in cargo in 2025, up from US$80 million in 2024; "
        "the new berth adds US$45 million of capacity. Inflation was 5%.")


def test_figures_come_only_from_the_story():
    found = figures(FACT)
    assert [f.text for f in found] == ["US$120 million", "US$80 million", "US$45 million", "5%"]
    picked = chart_figures(Brief(id=1, reported_fact=FACT))
    assert [f.value for f in picked] == [120e6, 80e6, 45e6]  # the single percentage is left out
    assert picked[0].context == "The port handled"
    assert chart_figures(Brief(id=2, reported_fact="SAMPLE: one figure, US$5 million.")) == []


def test_story_page_and_home_page(db_url, tmp_path, monkeypatch):
    charts = tmp_path / "charts"
    charts.mkdir()
    monkeypatch.setenv("EAIAG_CHARTS_DIR", str(charts))
    with session_scope(db_url) as s:
        b = Brief(headline="SAMPLE: port", summary="SAMPLE.", reported_fact=FACT, sectors=["transport"], countries=["Kenya"],
                  status="published", label="reported", checks=[], sources=[{"title": "x", "url": "https://x.example"}])
        s.add(b)
        s.flush()
        name = chart_name(b, chart_figures(b))
        (charts / f"{name}.mp4").write_bytes(b"x")
        (charts / f"{name}.jpg").write_bytes(b"x")
        build_site(s, tmp_path / "site", "https://eaiag.example", public_url="")
        page = (tmp_path / "site" / "brief" / f"{b.id}.html").read_text(encoding="utf-8")
    assert f"/static/charts/{name}.mp4" in page and (tmp_path / "site" / "static" / "charts" / f"{name}.jpg").exists()
    home = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    assert "/static/media/globe.mp4" in home and 'data-name="Kenya"' in home and 'data-name="Uganda"' in home
    assert (Path(__file__).parents[1] / "eaiag/static/media/globe.mp4").stat().st_size < 120_000
