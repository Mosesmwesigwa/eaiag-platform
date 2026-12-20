"""Render EAIAG Shorts on our own machine with free tools: Pillow draws the frames, ffmpeg encodes.

No paid video service, no stock footage and no third-party images: every frame is drawn
from EAIAG's own design (white page, charcoal text, red action colour, gold only for
opportunities) and the text of a published brief.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageDraw, ImageFont

from .. import taxonomy
from .plan import ASPECTS, Scene, ShortPlan

RED, INK, WHITE, GREY, MUTE = (219, 0, 17), (29, 29, 27), (255, 255, 255), (243, 243, 243), (95, 95, 92)
GOLD, GOLD_TEXT, GOLD_TINT = (242, 169, 0), (138, 90, 0), (253, 243, 217)
SECTOR_COLOURS = {
    "business": (29, 29, 27), "invest": (219, 0, 17), "transport": (240, 140, 0), "realestate": (12, 133, 153),
    "farming": (47, 158, 68), "land": (130, 92, 50), "carbon": (18, 150, 110), "tech": (112, 72, 232),
    "minerals": (110, 110, 120), "oil": (60, 60, 70), "energy": (230, 119, 0), "tourism": (0, 140, 200),
    "arts": (214, 51, 132), "environment": (55, 140, 60), "manufacturing": (73, 80, 87), "health": (0, 150, 136),
    "education": (25, 113, 194), "sports": (224, 49, 49), "culture": (184, 134, 11),
}
FPS = 24
INTRO_FRAMES = 10
HOLD_FPS = 8  # frames a second while a scene holds: enough for the map pulse, light on the CPU

# Same coarse outline and hubs as the home page hero (eaiag/static/motion.js).
AFRICA = [(-17.1, 21), (-13, 27.5), (-9.8, 30), (-6, 35.8), (10, 37.2), (11.5, 33), (20, 32), (25, 31.6), (32.3, 31.3),
          (34.5, 28), (37.5, 22), (39, 16), (43.3, 12.5), (51.2, 11.8), (51, 10.5), (44, 1), (40.5, -2.5), (39.3, -7.5),
          (40.5, -11), (40.8, -15), (35.3, -22), (32.9, -26), (30, -31), (25.5, -34), (20, -34.8), (18.3, -31.8),
          (15, -27), (11.8, -17.5), (13.5, -11), (12, -5), (9.5, -1), (9.5, 3.5), (8, 4.5), (4.5, 6.3), (-2, 4.7),
          (-7.5, 4.4), (-12.5, 7.5), (-15, 10.9), (-17.1, 14.7), (-16.5, 19.5)]
MADAGASCAR = [(49.3, -12), (50.5, -15.5), (47.2, -25), (44, -24.5), (43.3, -21.5), (44.4, -16.2)]
HUBS = {"Uganda": (32.58, 0.35), "Kenya": (36.82, -1.29), "Rwanda": (30.06, -1.95), "Tanzania": (39.28, -6.79),
        "Ethiopia": (38.75, 9.03), "Nigeria": (3.38, 6.52), "Ghana": (-0.19, 5.6), "Senegal": (-17.45, 14.69),
        "Côte d'Ivoire": (-4.01, 5.35), "South Africa": (28.05, -26.2), "Zambia": (28.32, -15.39), "Egypt": (31.24, 30.04),
        "Morocco": (-7.59, 33.57), "DR Congo": (15.27, -4.44), "Angola": (13.23, -8.84), "Mozambique": (32.57, -25.97)}
# Where world links leave the map, towards Europe, the Gulf and Asia, and the Americas.
OUTBOUND = [(-5, 37.5), (51, 13), (-17.5, 12)]


def _inside(poly, x, y) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside
FONTS = Path(__file__).parent / "fonts"
CHANNELS = ["youtube", "tiktok", "instagram", "facebook", "linkedin", "x", "whatsapp"]


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def _ease(t: float) -> float:
    """Spring-like ease out with a small overshoot, matching the site's reveal motion."""
    t = max(0.0, min(1.0, t))
    c = 1.4
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def brief_link(site_url: str, brief_id: int, channel: str, campaign: str) -> str:
    query = urlencode({"utm_source": channel, "utm_medium": "social", "utm_campaign": campaign})
    return f"{site_url.rstrip('/')}/brief/{brief_id}.html?{query}"


def _qr(url: str, size: int) -> Image.Image:
    import segno
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=10, border=2, dark="#1d1d1b")
    return Image.open(buf).convert("RGB").resize((size, size), Image.NEAREST)


class Painter:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.u = min(w, h) / 1080  # one unit at 1080 px on the short side
        self.pad = int(80 * self.u)
        if h > w * 1.3:      # 9:16 and 4:5: map in the lower part, under the text
            side = min(w - 2 * self.pad, int(h * 0.42))
            self.map_box = ((w - side) // 2, int(h * 0.50), side)
        elif w > h * 1.3:    # 16:9: map on the right
            side = int(h * 0.70)
            self.map_box = (w - self.pad - side, int(h * 0.20), side)
        else:                # 1:1: a faint map behind the lower right
            side = int(w * 0.55)
            self.map_box = (w - self.pad - side, int(h * 0.38), side)
        self.text_width = w - 2 * self.pad - (self.map_box[2] + self.pad if w > h * 1.3 else 0)
        self._base: Image.Image | None = None

    def project(self, lon: float, lat: float) -> tuple[float, float]:
        x0, y0, side = self.map_box
        return x0 + (lon + 18) / 72 * side, y0 + (38 - lat) / 74 * side

    def base(self) -> Image.Image:
        """White page with the dotted map, drawn once per size."""
        if self._base is None:
            img = Image.new("RGB", (self.w, self.h), WHITE)
            d = ImageDraw.Draw(img)
            r = max(2, int(5 * self.u * self.map_box[2] / 800))
            dot = (226, 226, 224) if self.w <= self.h * 1.3 and self.h <= self.w * 1.3 else (214, 214, 212)
            lat = 37.0
            while lat > -35:
                lon = -17.5
                while lon < 52:
                    if _inside(AFRICA, lon, lat) or _inside(MADAGASCAR, lon, lat):
                        x, y = self.project(lon, lat)
                        d.ellipse([x - r, y - r, x + r, y + r], fill=dot)
                    lon += 1.7
                lat -= 1.7
            self._base = img
        return self._base.copy()

    def network(self, d: ImageDraw.ImageDraw, plan: ShortPlan, clock: float, accent) -> None:
        """Pulsing hubs for the brief's countries, with links drawing out to the world."""
        countries = [c for b in plan.briefs for c in b.countries if c in HUBS] or ["Kenya", "Nigeria", "South Africa"]
        points = [self.project(*HUBS[c]) for c in dict.fromkeys(countries)]
        lw = max(2, int(4 * self.u))
        for i, (x, y) in enumerate(points):
            for k, (lon, lat) in enumerate(OUTBOUND):
                tx, ty = self.project(lon, lat)
                grow = min(1.0, max(0.0, (clock - 0.3 * (i + k)) / 1.6))
                if grow > 0:
                    mx, my = x + (tx - x) * grow, y + (ty - y) * grow
                    d.line([(x, y), (mx, my)], fill=(240, 160, 165), width=lw)
            phase = (clock * 0.8 + i * 0.37) % 1.0
            ring = (8 + 46 * phase) * self.u
            shade = tuple(int(c + (255 - c) * phase) for c in accent)
            d.ellipse([x - ring, y - ring, x + ring, y + ring], outline=shade, width=lw)
            core = 11 * self.u
            d.ellipse([x - core, y - core, x + core, y + core], fill=RED)

    def f(self, name: str, px: float):
        return _font(name, max(12, int(px * self.u)))

    def frame(self, plan: ShortPlan, scene: Scene, index: int, total: int, t: float, qr: Image.Image | None,
              clock: float = 0.0, progress: float | None = None) -> Image.Image:
        w, h, u, pad = self.w, self.h, self.u, self.pad
        img = self.base()
        d = ImageDraw.Draw(img)
        accent = SECTOR_COLOURS.get(plan.sector, INK)
        # Top bar: brand and segment.
        bar = int(120 * u)
        d.rectangle([0, 0, w, bar], fill=RED)
        d.text((pad, bar / 2), "EAIAG", font=self.f("InterDisplay-Bold.otf", 52), fill=WHITE, anchor="lm")
        d.text((w - pad, bar / 2), plan.slot.segment.upper(), font=self.f("Inter-SemiBold.otf", 30), fill=WHITE, anchor="rm")
        d.rectangle([0, bar, w, bar + int(10 * u)], fill=accent)
        if scene.kind not in ("deadline",) or w > h * 1.3:
            self.network(d, plan, clock, accent)
        # Progress ticks, one per scene; the current one fills as the scene plays.
        gap, tick_y = int(8 * u), h - int(36 * u)
        tick_w = (w - 2 * pad - gap * (total - 1)) / total
        for i in range(total):
            x0 = pad + i * (tick_w + gap)
            d.rectangle([x0, tick_y, x0 + tick_w, tick_y + int(8 * u)], fill=RED if i < index else GREY)
            if i == index:
                fill = 1.0 if progress is None else progress
                d.rectangle([x0, tick_y, x0 + tick_w * fill, tick_y + int(8 * u)], fill=RED)
        # Trust label, always visible.
        label = taxonomy.LABELS["reported"][0]
        lf = self.f("Inter-SemiBold.otf", 28)
        lw = d.textlength(label, font=lf) + 40 * u
        ly = tick_y - int(80 * u)
        d.rectangle([pad, ly, pad + lw, ly + int(52 * u)], outline=INK, width=max(2, int(3 * u)))
        d.text((pad + 20 * u, ly + int(26 * u)), label, font=lf, fill=INK, anchor="lm")
        d.text((w - pad, ly + int(26 * u)), "eaiag.com", font=lf, fill=MUTE, anchor="rm")

        # Body: slides up with a spring as the scene starts.
        e = _ease(t)
        shift = int((1 - e) * 90 * u)
        top = bar + int(150 * u) + shift
        width = self.text_width
        ink = tuple(int(255 - (255 - c) * min(1, e + 0.15)) for c in INK)
        if scene.kind == "title":
            if scene.sub:
                kf = self.f("Inter-SemiBold.otf", 32)
                d.rectangle([pad, top, pad + int(12 * u), top + int(40 * u)], fill=accent)
                d.text((pad + int(28 * u), top + int(20 * u)), scene.sub.upper(), font=kf, fill=accent, anchor="lm")
                top += int(90 * u)
            size = 92 if h > w else 78
            font = self.f("InterDisplay-Bold.otf", size)
            lines = _wrap(d, scene.text, font, width)
            for line in lines:
                d.text((pad, top), line, font=font, fill=ink)
                top += int(size * 1.12 * u)
            # Drawn red swoosh under the headline, growing with the reveal.
            sw = int(min(width, 520 * u) * e)
            if sw > 4:
                d.arc([pad, top + int(6 * u), pad + sw, top + int(70 * u)], 200, 340, fill=RED, width=max(4, int(10 * u)))
        elif scene.kind == "point":
            size = 62 if h > w else 54
            font = self.f("Inter-SemiBold.otf", size)
            d.rectangle([pad, top, pad + int(80 * u), top + int(8 * u)], fill=RED)
            top += int(50 * u)
            for line in _wrap(d, scene.text, font, width):
                d.text((pad, top), line, font=font, fill=ink)
                top += int(size * 1.3 * u)
        elif scene.kind == "deadline":
            box_h = int(330 * u)
            d.rectangle([pad, top, w - pad, top + box_h], fill=GOLD_TINT)
            d.rectangle([pad, top, pad + int(16 * u), top + box_h], fill=GOLD)
            tag = self.f("Inter-SemiBold.otf", 30)
            tw = d.textlength("OPPORTUNITY", font=tag) + 36 * u
            d.rectangle([pad + int(50 * u), top + int(40 * u), pad + int(50 * u) + tw, top + int(94 * u)], fill=GOLD)
            d.text((pad + int(68 * u), top + int(67 * u)), "OPPORTUNITY", font=tag, fill=INK, anchor="lm")
            d.text((pad + int(50 * u), top + int(130 * u)), scene.text, font=self.f("InterDisplay-Bold.otf", 70), fill=GOLD_TEXT)
            sub_top = top + box_h + int(50 * u)
            for line in _wrap(d, scene.sub, self.f("Inter-Regular.otf", 44), w - 2 * pad):
                d.text((pad, sub_top), line, font=self.f("Inter-Regular.otf", 44), fill=INK)
                sub_top += int(60 * u)
        else:  # source or end card
            font = self.f("InterDisplay-Bold.otf", 64 if scene.kind == "end" else 56)
            for line in _wrap(d, scene.text, font, width):
                d.text((pad, top), line, font=font, fill=ink)
                top += int(78 * u)
            top += int(24 * u)
            for line in _wrap(d, scene.sub, self.f("Inter-Regular.otf", 40), width):
                d.text((pad, top), line, font=self.f("Inter-Regular.otf", 40), fill=MUTE)
                top += int(56 * u)
            if qr is not None:
                size = qr.size[0]
                x, y = (pad, top + int(40 * u))
                if y + size < ly - int(30 * u):
                    img.paste(qr, (x, y))
        return img


def _encode(frames_dir: Path, durations: list[tuple[str, float]], out: Path) -> None:
    listing = frames_dir / "frames.txt"
    with listing.open("w") as fh:
        for name, seconds in durations:
            fh.write(f"file '{name}'\nduration {seconds:.4f}\n")
        fh.write(f"file '{durations[-1][0]}'\n")  # the concat demuxer needs the last frame repeated
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
           "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
           "-movflags", "+faststart", "-an", str(out)]
    subprocess.run(cmd, check=True)


def _srt(scenes: list[Scene]) -> str:
    def stamp(s: float) -> str:
        ms = int(round(s * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    out, t = [], 0.0
    for i, s in enumerate(scenes, 1):
        text = s.text if s.kind in ("point", "end") else f"{s.text}\n{s.sub}".strip()
        out.append(f"{i}\n{stamp(t)} --> {stamp(t + s.seconds)}\n{text}\n")
        t += s.seconds
    return "\n".join(out)


def post_text(plan: ShortPlan, channel: str, site_url: str) -> str:
    """The caption for one channel: EAIAG's summary in 50 to 100 words, links and attribution."""
    from .plan import sentences
    lead = plan.briefs[0]
    words: list[str] = []
    for b in plan.briefs:
        for s in [b.headline + "."] + sentences(b.summary):
            if len(words) + len(s.split()) > 100:
                break
            words += s.split()
    body = " ".join(words)
    tags = ["#Africa", "#Business", "#EAIAG"]
    tags += ["#" + "".join(p.title() for p in taxonomy.sector_label(s).replace("and", " ").split()) for s in lead.sectors[:1]]
    tags += ["#" + c.replace(" ", "").replace("'", "") for c in lead.countries[:2]]
    link = brief_link(site_url, lead.id, channel, f"short-{plan.key}")
    sources = "; ".join(f"{(s.get('publisher') or s.get('title') or '').strip()} {s.get('url', '')}".strip()
                        for s in (lead.sources or [])[:2] if str(s.get("url", "")).startswith(("http://", "https://")))
    label = "Reported: summarised from a published source, attributed and linked. The facts are the original publisher's."
    if channel == "x":  # 280 characters: headline, link and label only
        short = lead.headline if len(lead.headline) <= 150 else lead.headline[:147] + "…"
        return f"{short}\n{link}\nReported. Source linked on EAIAG.\n{' '.join(tags[:3])}"
    parts = [f"{plan.slot.segment}: {body}", f"Read more: {link}",
             f"Free newsletter, Tuesdays and Fridays: {site_url.rstrip('/')}/newsletter"]
    if sources:
        parts.append(f"Original source: {sources}")
    parts += [label, " ".join(tags)]
    return "\n\n".join(parts)


def render_plan(plan: ShortPlan, out_root: Path, site_url: str, aspects: list[str] | None = None,
                carousel: bool = True) -> dict:
    """Render one short: a video per aspect ratio, captions, carousel, per-channel captions and a manifest."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed. It is free: https://ffmpeg.org/download.html")
    out = out_root / plan.key
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    lead = plan.briefs[0]
    qr_link = brief_link(site_url, lead.id, "qr", f"short-{plan.key}")
    for aspect in aspects or list(ASPECTS):
        w, h = ASPECTS[aspect]
        painter = Painter(w, h)
        qr = _qr(qr_link, int(300 * painter.u))
        with tempfile.TemporaryDirectory() as tmp:
            tmpd = Path(tmp)
            durations = []
            clock = 0.0
            for i, scene in enumerate(plan.scenes):
                with_qr = qr if scene.kind in ("source", "end") else None
                times = [(f + 1) / FPS for f in range(INTRO_FRAMES)]
                held = INTRO_FRAMES / FPS
                while held + 1 / HOLD_FPS < scene.seconds:
                    held += 1 / HOLD_FPS
                    times.append(held)
                times.append(scene.seconds)
                start = 0.0
                for f, end in enumerate(times):
                    name = f"s{i:02d}_{f:03d}.jpg"
                    painter.frame(plan, scene, i, len(plan.scenes), min(1.0, end * FPS / INTRO_FRAMES), with_qr,
                                  clock=clock + start, progress=start / scene.seconds).save(tmpd / name, quality=88)
                    durations.append((name, end - start))
                    start = end
                clock += scene.seconds
            _encode(tmpd, durations, out / f"video-{aspect}.mp4")
        files[f"video_{aspect}"] = f"video-{aspect}.mp4"
    (out / "captions.srt").write_text(_srt(plan.scenes), encoding="utf-8")
    files["captions"] = "captions.srt"
    (out / "voiceover-script.txt").write_text(
        "\n".join(f"[{s.seconds:.1f}s] {s.text}" + (f" — {s.sub}" if s.sub and s.kind != "title" else "") for s in plan.scenes),
        encoding="utf-8")
    files["voiceover_script"] = "voiceover-script.txt"
    if carousel:
        painter = Painter(1080, 1350)
        qr = _qr(qr_link, int(300 * painter.u))
        slides = plan.scenes[:8]
        for i, scene in enumerate(slides):
            painter.frame(plan, scene, i, len(slides), 1.0, qr if scene.kind in ("source", "end") else None) \
                .save(out / f"carousel-{i + 1}.png")
        files["carousel"] = [f"carousel-{i + 1}.png" for i in range(len(slides))]
    for channel in CHANNELS:
        (out / f"post-{channel}.txt").write_text(post_text(plan, channel, site_url), encoding="utf-8")
    files["posts"] = [f"post-{c}.txt" for c in CHANNELS]
    manifest = {
        "key": plan.key, "segment": plan.slot.segment, "format": plan.slot.fmt,
        "post_at_eat": f"{plan.day.isoformat()} {plan.slot.at.strftime('%H:%M')}",
        "briefs": [b.id for b in plan.briefs], "seconds": sum(s.seconds for s in plan.scenes),
        "links": {"eaiag": brief_link(site_url, lead.id, "short", f"short-{plan.key}"),
                  "sources": [s.get("url") for s in lead.sources or [] if str(s.get("url", "")).startswith(("http://", "https://"))]},
        "label": "Reported", "files": files,
        "posting": "off until an editor approves this short and the owner switches posting on",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
