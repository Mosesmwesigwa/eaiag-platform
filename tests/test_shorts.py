import json
import shutil
import subprocess
from datetime import date, datetime, timezone

import pytest

pytest.importorskip("PIL")
pytest.importorskip("segno")

from eaiag.models import Brief, Short
from eaiag.shorts import service
from eaiag.shorts.plan import FORMATS, plan_day
from eaiag.shorts.render import post_text, render_plan

NOW = datetime(2026, 12, 19, 6, tzinfo=timezone.utc)
DAY = date(2026, 12, 20)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def _briefs(session, opportunity=True):
    session.add_all([
        Brief(headline="SAMPLE: Port authority invites bids for a container terminal",
              summary="SAMPLE CONTENT. The authority published an invitation for bids. Bidders must register first.",
              sectors=["transport"], countries=["Kenya"], region="East Africa", stage="tender_open" if opportunity else "",
              deadline=date(2027, 1, 30) if opportunity else None, sources=[{"publisher": "Sample Ports", "url": "https://example.org/n"}],
              status="published", approved_at=NOW),
        Brief(headline="SAMPLE: Central bank holds its policy rate", summary="SAMPLE CONTENT. The committee kept the rate unchanged.",
              sectors=["business"], region="Global Markets", sources=[{"publisher": "Sample Bank", "url": "https://example.org/r"}],
              status="published", approved_at=NOW),
        Brief(headline="SAMPLE: Draft waiting for review", summary="Not approved.", sectors=["energy"], status="pending"),
    ])
    session.flush()


def test_plan_uses_only_published_briefs_and_fills_each_format(session):
    _briefs(session)
    plans = plan_day(session, DAY)
    assert len(plans) == 7
    for p in plans:
        assert all(b.status == "published" for b in p.briefs)
        assert abs(sum(s.seconds for s in p.scenes) - FORMATS[p.slot.fmt]) < 0.05
        text = " ".join(f"{b.headline} {b.summary}" for b in p.briefs)
        for s in p.scenes:
            if s.kind in ("title", "point"):
                assert s.text.rstrip("…").split()[-1] in text  # on-screen words come from the brief
    deal = next(p for p in plans if p.slot.segment == "The Deal Window")
    assert any(s.kind == "deadline" and "30 January 2027" in s.text for s in deal.scenes)
    assert next(p for p in plans if p.slot.segment == "Global Markets").briefs[0].region == "Global Markets"


def test_slots_without_a_suitable_brief_are_left_out(session):
    _briefs(session, opportunity=False)
    segments = [p.slot.segment for p in plan_day(session, DAY)]
    assert "The Deal Window" not in segments and "Closing Soon" not in segments


def test_captions_carry_links_label_and_fit_x(session):
    _briefs(session)
    plan = plan_day(session, DAY)[0]
    li = post_text(plan, "linkedin", "https://eaiag.com")
    assert "utm_source=linkedin" in li and "Reported" in li and "eaiag.com" in li
    assert "example.org" not in li and "source" not in li.replace("utm_source", "").lower()
    assert "https://eaiag.com/newsletter" in li and plan.scenes[-1].sub.endswith("eaiag.com/newsletter")
    assert len(li.split("\n\n")[0].split()) <= 103  # at most 100 words of EAIAG summary, never padded
    assert len(post_text(plan, "x", "https://eaiag.com")) <= 280


@needs_ffmpeg
def test_render_review_and_outbox(session, tmp_path):
    _briefs(session)
    plan = next(p for p in plan_day(session, DAY) if p.slot.fmt == "flash")
    manifest = render_plan(plan, tmp_path, "https://eaiag.com", aspects=["1x1"], carousel=False)
    video = tmp_path / plan.key / "video-1x1.mp4"
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                   capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert abs(seconds - 15) < 0.5
    assert "off" in json.loads((tmp_path / plan.key / "manifest.json").read_text(encoding="utf-8"))["posting"]

    session.add(Short(key=plan.key, segment=plan.slot.segment, fmt=plan.slot.fmt, brief_ids=manifest["briefs"],
                      folder=str(tmp_path / plan.key)))
    session.flush()
    with pytest.raises(service.ShortError):
        service.export_outbox(session, tmp_path / "outbox", posting_on=False)
    assert service.export_outbox(session, tmp_path / "outbox", posting_on=True) == []  # not approved yet
    service.review(session, plan.key, "Amina", approve=True)
    written = service.export_outbox(session, tmp_path / "outbox", posting_on=True)
    assert (tmp_path / "outbox" / "linkedin" / plan.key / "video-1x1.mp4").exists()
    assert len(written) == 7 and session.query(Short).one().status == "exported"
