"""Short looping chart animations for story pages, rendered free with Manim.

A chart is drawn only from figures already in the story's reported facts (which the checks match
against the source), and only when the story has at least two figures in the same unit. Nothing is
estimated or added. Each chart is a small MP4 with a still image as fallback, rendered once and kept
in the charts folder (on the `data` branch in GitHub Actions), so later builds just copy it.

Manim is optional: `pip install -e ".[charts]"` (needs Cairo and Pango). Without it no charts are made.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Brief

log = logging.getLogger(__name__)
FONTS = Path(__file__).parent / "shorts" / "fonts"
MAX_BARS = 5
_SCALE = {"trillion": 1e12, "billion": 1e9, "bn": 1e9, "million": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}
_CURRENCY = {"US$": "USD", "USD": "USD", "$": "USD", "KSh": "KES", "KES": "KES", "UGX": "UGX", "USh": "UGX",
             "RWF": "RWF", "Frw": "RWF", "TZS": "TZS", "TSh": "TZS", "NGN": "NGN", "₦": "NGN", "€": "EUR",
             "EUR": "EUR", "£": "GBP", "GBP": "GBP", "ZAR": "ZAR"}
MONEY = re.compile(r"(?<![\w$])(US\$|USD|KSh|KES|UGX|USh|RWF|Frw|TZS|TSh|NGN|ZAR|EUR|GBP|₦|€|£|\$)\s?"
                   r"(\d[\d,]*(?:\.\d+)?)(?:\s?(trillion|billion|million|thousand|bn|m|k)\b)?", re.I)
PERCENT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s?(%|per ?cent\b)", re.I)


@dataclass(frozen=True)
class Figure:
    text: str      # exactly as written in the story
    context: str   # up to five words before it, from the same clause
    value: float
    unit: str


def _context(text: str, start: int) -> str:
    clause = re.split(r"[,;:.()\n]", text[:start])[-1]
    return " ".join(clause.split()[-5:])


def figures(text: str) -> list[Figure]:
    found: list[tuple[int, Figure]] = []
    for m in MONEY.finditer(text or ""):
        cur = _CURRENCY.get(m.group(1)) or _CURRENCY.get(m.group(1).upper())
        if not cur:
            continue
        value = float(m.group(2).replace(",", "")) * _SCALE.get((m.group(3) or "").lower(), 1)
        found.append((m.start(), Figure(m.group(0).strip(), _context(text, m.start()), value, cur)))
    for m in PERCENT.finditer(text or ""):
        found.append((m.start(), Figure(m.group(0).strip(), _context(text, m.start()), float(m.group(1)), "%")))
    found.sort(key=lambda p: p[0])
    return [f for _, f in found]


def chart_figures(brief: Brief) -> list[Figure]:
    """The figures to chart: the most frequent unit, at least two distinct figures, in story order."""
    figs = figures(brief.reported_fact)
    by_unit: dict[str, list[Figure]] = {}
    for f in figs:
        if f.value > 0 and all(g.text != f.text for g in by_unit.get(f.unit, [])):
            by_unit.setdefault(f.unit, []).append(f)
    best = max(by_unit.values(), key=len, default=[])
    return best[:MAX_BARS] if len(best) >= 2 else []


def chart_name(brief: Brief, figs: list[Figure]) -> str:
    digest = hashlib.sha256("|".join(f"{f.context}:{f.text}" for f in figs).encode("utf-8")).hexdigest()[:10]
    return f"{brief.id}-{digest}"


def chart_for(brief: Brief, charts_dir: Path) -> str:
    """The chart file stem for this brief if one has been rendered, else an empty string."""
    figs = chart_figures(brief)
    if not figs:
        return ""
    name = chart_name(brief, figs)
    return name if (charts_dir / f"{name}.mp4").exists() and (charts_dir / f"{name}.jpg").exists() else ""


def _render(figs: list[Figure], mp4: Path, jpg: Path) -> None:
    import manimpango
    from manim import (DOWN, LEFT, RIGHT, UP, Create, FadeIn, GrowFromEdge, Rectangle, Scene, Text, VGroup, Wait,
                       config, rate_functions, tempconfig)

    for font in FONTS.glob("*.otf"):
        manimpango.register_font(str(font))
    red, ink, mute, line = "#db0011", "#1d1d1b", "#5f5f5c", "#d9d9d6"
    top = max(f.value for f in figs)

    class FigureChart(Scene):
        def construct(self):
            self.camera.background_color = "#ffffff"
            kicker = Text("FIGURES IN THIS STORY", font="Inter", weight="SEMIBOLD", color=red).scale(0.32)
            kicker.to_corner(UP + LEFT, buff=0.45)
            rule = Rectangle(width=config.frame_width - 0.9, height=0.02, color=ink, fill_opacity=1, stroke_width=0)
            rule.next_to(kicker, DOWN, buff=0.18, aligned_edge=LEFT)
            self.play(FadeIn(kicker, shift=RIGHT * 0.2), Create(rule), run_time=0.6)
            rows, bars, values = VGroup(), [], []
            width = config.frame_width - 5.6
            for i, f in enumerate(figs):
                label = Text(f.context or " ", font="Inter", color=mute).scale(0.3)
                bar = Rectangle(width=max(width * f.value / top, 0.06), height=0.34, stroke_width=0,
                                color=red if f.value == top else ink, fill_opacity=1)
                value = Text(f.text, font="Inter Display", weight="BOLD", color=ink).scale(0.36)
                gap = 1.05
                y = (len(figs) - 1) * gap / 2 - i * gap - 0.35
                label.move_to([-config.frame_width / 2 + 0.45, y + 0.33, 0], aligned_edge=LEFT)
                bar.move_to([-config.frame_width / 2 + 0.45, y, 0], aligned_edge=LEFT)
                value.next_to(bar, RIGHT, buff=0.2)
                rows.add(label)
                bars.append(bar)
                values.append(value)
            self.play(FadeIn(rows, lag_ratio=0.15), run_time=0.6)
            self.play(*[GrowFromEdge(b, LEFT, rate_func=rate_functions.ease_out_back) for b in bars], run_time=1.2)
            self.play(*[FadeIn(v, shift=LEFT * 0.15) for v in values], run_time=0.5)
            self.wait(2.5)

    with tempfile.TemporaryDirectory() as tmp, tempconfig({
            "media_dir": tmp, "pixel_width": 640, "pixel_height": 360, "frame_rate": 15, "format": "mp4",
            "disable_caching": True, "verbosity": "ERROR", "progress_bar": "none", "output_file": "chart"}):
        scene = FigureChart()
        scene.render()
        video = Path(scene.renderer.file_writer.movie_file_path)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-c:v", "libx264", "-preset", "veryslow",
                        "-crf", "30", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(mp4)], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.2", "-i", str(video), "-frames:v", "1",
                        "-q:v", "4", str(jpg)], check=True)


def render_missing(session: Session, charts_dir: Path) -> list[str]:
    """Render a chart for each story that has one to show and none yet. Rejected stories are skipped."""
    try:
        import manim  # noqa: F401
    except ImportError:
        log.warning("Manim is not installed; no charts rendered")
        return []
    if not shutil.which("ffmpeg"):
        log.warning("ffmpeg is not installed; no charts rendered")
        return []
    charts_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for brief in session.scalars(select(Brief).where(Brief.status != "rejected")):
        figs = chart_figures(brief)
        if not figs or chart_for(brief, charts_dir):
            continue
        name = chart_name(brief, figs)
        try:
            _render(figs, charts_dir / f"{name}.mp4", charts_dir / f"{name}.jpg")
            made.append(name)
        except Exception:  # one bad chart must never stop the site build
            log.exception("Chart for brief %s failed", brief.id)
    return made
