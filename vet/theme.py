"""Shared visual language for AquaStrap: palette, rounded shapes, ocean backdrop."""

from __future__ import annotations

import math
import random
import tkinter as tk
from pathlib import Path

APP_NAME = "AquaStrap"
APP_VERSION = "Vet"
APP_TITLE = f"{APP_NAME} Version {APP_VERSION}"

DISCORD_URL = "https://discord.gg/ECsQ7xa3Xd"
GITHUB_URL = "https://github.com/redluasacc/AquaStrap"
# An empty value shows a "coming soon" note in the UI rather than a dead link.

INK = "#040a14"
SIDEBAR = "#060f1c"
SURFACE = "#081424"
CARD = "#0b1a2b"
CARD_HI = "#102439"
STROKE = "#18304a"
TEXT = "#e9f4ff"
MUTED = "#8aa6c4"
FAINT = "#5c7692"
ACCENT = "#38bdf8"
ACCENT_SOFT = "#22d3ee"
ACCENT_DEEP = "#0b6c8f"
DANGER = "#e05a72"

SKY_TOP = "#050c26"
SKY_HORIZON = "#155f8c"
SEA_TOP = "#0d3f63"
SEA_BOTTOM = "#03101f"
MOON = "#f4fbff"
MOON_SHADE = "#d9ecfb"
STAR_COLORS = ("#dcefff", "#a8cbe8", "#7fa8cc", "#eff9ff")

IMAGE_ROOT = Path(__file__).with_name("images") / "AquaStrap"
ASSET_ROOT = IMAGE_ROOT / "assets"
_ICON_CACHE: dict[tuple[str, str, int], tk.PhotoImage | None] = {}


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def mix(first: str, second: str, amount: float) -> str:
    """Blend two hex colours; amount 0 keeps first, 1 keeps second."""
    amount = max(0.0, min(1.0, amount))
    a = _rgb(first)
    b = _rgb(second)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * amount) for i in range(3))


def round_rect(canvas: tk.Canvas, x1, y1, x2, y2, radius, **options):
    """Draw a rounded rectangle as one smooth polygon so outlines stay clean."""
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1, x2 - radius, y1,
        x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2,
        x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius,
        x1, y1 + radius, x1, y1,
    ]
    options.setdefault("splinesteps", 24)
    return canvas.create_polygon(points, smooth=True, **options)


def gradient_round_rect(canvas: tk.Canvas, x1, y1, x2, y2, radius, top: str, bottom: str, *, tags=()):
    """Fill a rounded rectangle with a vertical gradient built from thin bands.

    Returns the band items with their vertical position (0 = top, 1 = bottom) so
    callers can animate or recolour the gradient without rebuilding the shape.
    """
    height = y2 - y1
    width = x2 - x1
    if height <= 0 or width <= 0:
        return []
    radius = max(0.0, min(radius, width / 2, height / 2))
    steps = max(6, min(40, int(height)))
    bands: list[tuple[int, float]] = []
    for index in range(steps):
        t = index / (steps - 1)
        band_top = y1 + height * index / steps
        band_bottom = min(y2, y1 + height * (index + 1) / steps + 1.0)
        inset = 0.0
        for edge in (band_top, band_bottom):
            distance = min(edge - y1, y2 - edge)
            if distance < radius:
                curve = radius * radius - (radius - distance) ** 2
                inset = max(inset, radius - math.sqrt(max(0.0, curve)))
        item = canvas.create_rectangle(
            x1 + inset, band_top, x2 - inset, band_bottom,
            fill=mix(top, bottom, t), outline="", tags=tags,
        )
        bands.append((item, t))
    return bands


def tween(widget: tk.Widget, key: str, steps: int, delay: int, apply) -> None:
    """Run apply(0..1) in steps, replacing any animation already running under key."""
    jobs: dict[str, str] = getattr(widget, "_tween_jobs", {})
    widget._tween_jobs = jobs
    previous = jobs.pop(key, None)
    if previous is not None:
        try:
            widget.after_cancel(previous)
        except tk.TclError:
            pass

    def run(index: int) -> None:
        apply(index / steps)
        if index < steps:
            jobs[key] = widget.after(delay, lambda: run(index + 1))
        else:
            jobs.pop(key, None)

    run(1)


def load_icon(name: str, size: int = 18, variant: str = "") -> tk.PhotoImage | None:
    """Load a navigation or launcher icon, cached and subsampled to roughly `size`."""
    key = (name, variant, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    filename = f"{name}-{variant}.png" if variant else f"{name}.png"
    path = ASSET_ROOT / filename
    image = None
    if path.exists() and size >= 4:
        try:
            source = tk.PhotoImage(file=str(path))
        except tk.TclError:
            source = None
        else:
            factor = max(1, round(source.height() / size))
            image = source.subsample(factor, factor) if factor > 1 else source
            image._source = source
    _ICON_CACHE[key] = image
    return image


def load_logo(height: int) -> tk.PhotoImage | None:
    """Load the trimmed logo (falling back to the icon) at roughly the requested height."""
    base = Path(__file__).with_name
    candidates = (
        IMAGE_ROOT / "AquaStrap-Logo.png",
        IMAGE_ROOT / "AquaStrap.png",
        base("logo.png"),
        base("icon.png"),
    )
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None or height < 8:
        return None
    try:
        source = tk.PhotoImage(file=str(path))
    except tk.TclError:
        return None
    factor = max(1, round(source.height() / height))
    image = source.subsample(factor, factor)
    image._source = source  # keep the original image alive for Tk
    return image


class OceanScene:
    """Starry moonlit seascape painted onto a Tk canvas, with gentle animation."""

    SPECS = (
        (0.660, 0.016, 0.42, 0.55, "#0c3a56", "#3ad6d0"),
        (0.762, 0.026, 0.58, 0.85, "#092b44", "#2bb6c2"),
        (0.870, 0.034, 0.76, 1.15, "#061d30", "#1f8ea4"),
    )

    def __init__(self, canvas: tk.Canvas, *, dim: float = 0.0, animate: bool = True, moon=(0.72, 0.18)):
        self.canvas = canvas
        self.dim = dim
        self.animate = animate
        self.moon_anchor = moon
        self.width = 0
        self.height = 0
        self.phase = 0.0
        self._job = None
        self._waves: list[tuple[int, int, int]] = []
        self._stars: list[int] = []

    # -- painting ---------------------------------------------------------
    def _c(self, color: str) -> str:
        return mix(color, INK, self.dim) if self.dim else color

    def paint(self, width: int, height: int) -> None:
        self.width = max(1, width)
        self.height = max(1, height)
        canvas = self.canvas
        canvas.delete("scene")
        self._waves = []
        self._stars = []
        if width < 60 or height < 60:
            return

        width, height = self.width, self.height
        horizon = int(height * 0.60)

        steps = max(20, min(64, horizon // 7))
        for index in range(steps):
            start = int(index * horizon / steps)
            end = int((index + 1) * horizon / steps) + 1
            tone = mix(SKY_TOP, SKY_HORIZON, (index / (steps - 1)) ** 1.5)
            canvas.create_rectangle(0, start, width, end, fill=self._c(tone), outline="", tags="scene")

        steps = max(16, min(44, (height - horizon) // 7))
        for index in range(steps):
            start = horizon + int((height - horizon) * index / steps)
            end = min(height, horizon + int((height - horizon) * (index + 1) / steps) + 1)
            tone = mix(SEA_TOP, SEA_BOTTOM, index / (steps - 1))
            canvas.create_rectangle(0, start, width, end, fill=self._c(tone), outline="", tags="scene")

        rng = random.Random(1234)
        for _ in range(max(18, int(width * height / 5200))):
            x = rng.uniform(0, width)
            y = rng.uniform(0, horizon * 0.86)
            size = rng.choice((0.8, 1.0, 1.0, 1.4, 1.8))
            item = canvas.create_oval(
                x, y, x + size, y + size,
                fill=self._c(rng.choice(STAR_COLORS)), outline="", tags="scene",
            )
            self._stars.append(item)

        self._paint_moon(horizon)
        self._paint_clouds(horizon)
        self._paint_rocks(horizon)

        for index, (_, _, _, _, color, crest) in enumerate(self.SPECS):
            top = self._wave_top(index)
            polygon = canvas.create_polygon(
                top + [width, height, 0, height], smooth=True, splinesteps=22,
                fill=self._c(color), outline="", tags="scene",
            )
            line = canvas.create_line(
                top, smooth=True, splinesteps=22, fill=self._c(crest), width=2, tags="scene",
            )
            self._waves.append((polygon, line, index))

        canvas.create_line(
            0, horizon, width, horizon,
            fill=self._c(mix(SKY_HORIZON, "#b9f0ff", 0.35)), width=1, tags="scene",
        )

    def _paint_moon(self, horizon: int) -> None:
        canvas = self.canvas
        width, height = self.width, self.height
        cx = width * self.moon_anchor[0]
        cy = height * self.moon_anchor[1]
        radius = max(9.0, min(width, height) * 0.055)
        sky = mix(SKY_TOP, SKY_HORIZON, min(1.0, (cy / max(1, horizon)) ** 1.5))
        for ring in range(16, 0, -1):
            t = ring / 16
            size = radius * (1.12 + 2.9 * t)
            canvas.create_oval(
                cx - size, cy - size, cx + size, cy + size,
                fill=self._c(mix(MOON, sky, t ** 0.65)), outline="", tags="scene",
            )
        canvas.create_oval(
            cx - radius, cy - radius, cx + radius, cy + radius,
            fill=self._c(MOON), outline="", tags="scene",
        )
        canvas.create_oval(
            cx - radius * 0.55, cy - radius * 0.42, cx + radius * 0.08, cy + radius * 0.10,
            fill=self._c(MOON_SHADE), outline="", tags="scene",
        )
        canvas.create_oval(
            cx + radius * 0.05, cy + radius * 0.22, cx + radius * 0.52, cy + radius * 0.55,
            fill=self._c(MOON_SHADE), outline="", tags="scene",
        )

    def _paint_clouds(self, horizon: int) -> None:
        width, height = self.width, self.height
        body = mix(SKY_HORIZON, "#06101f", 0.62)
        rim = mix(body, SKY_HORIZON, 0.28)
        clusters = (
            (0.17, 0.30, 0.36, 0.115),
            (0.55, 0.17, 0.28, 0.090),
            (0.87, 0.34, 0.30, 0.100),
            (0.32, 0.46, 0.22, 0.070),
        )
        for cx, cy, cw, ch in clusters:
            px = width * cx
            py = min(height * cy, horizon * 0.82)
            self._cloud(px, py, width * cw, height * ch, body, rim)

    def _cloud(self, cx: float, cy: float, width: float, height: float, body: str, rim: str) -> None:
        canvas = self.canvas
        lobes = (
            (-0.36, 0.10, 0.30, 0.52),
            (-0.20, -0.10, 0.36, 0.62),
            (0.00, -0.24, 0.42, 0.70),
            (0.20, -0.06, 0.38, 0.62),
            (0.36, 0.12, 0.28, 0.46),
        )
        for dx, dy, lw, lh in lobes:
            x1 = cx + (dx - lw / 2) * width
            y1 = cy + (dy - lh / 2) * height
            x2 = cx + (dx + lw / 2) * width
            y2 = cy + (dy + lh / 2) * height
            canvas.create_oval(x1, y1, x2, y2, fill=self._c(body), outline="", tags="scene")
        for dx, dy, lw, lh in lobes[:4]:
            x1 = cx + (dx - lw / 2) * width * 0.86
            y1 = cy + (dy - lh / 2) * height * 0.84
            x2 = cx + (dx + lw / 2) * width * 0.86
            y2 = cy + (dy + lh / 2) * height * 0.84
            canvas.create_oval(x1, y1, x2, y2, fill=self._c(rim), outline="", tags="scene")

    def _paint_rocks(self, horizon: int) -> None:
        color = mix(SEA_TOP, INK, 0.58)
        for cx, width, height in ((0.075, 0.16, 0.075), (0.93, 0.12, 0.060), (0.20, 0.07, 0.036)):
            self._rock(self.width * cx, horizon + 2, self.width * width, self.height * height, color)

    def _rock(self, cx: float, base: float, width: float, height: float, color: str) -> None:
        points = [
            cx - width / 2, base,
            cx - width * 0.34, base - height * 0.45,
            cx - width * 0.24, base - height * 0.34,
            cx - width * 0.10, base - height,
            cx - width * 0.02, base - height * 0.40,
            cx + width * 0.10, base - height * 0.58,
            cx + width * 0.22, base - height * 0.30,
            cx + width * 0.34, base - height * 0.44,
            cx + width / 2, base,
        ]
        self.canvas.create_polygon(points, fill=self._c(color), outline="", tags="scene")

    # -- animation --------------------------------------------------------
    def _wave_top(self, index: int) -> list[float]:
        base, amplitude, wavelength, speed, _, _ = self.SPECS[index]
        width, height = self.width, self.height
        step = max(8, width // 48)
        phase = self.phase * speed + index * 0.9
        span = wavelength * width
        points: list[float] = []
        for x in range(0, width + step, step):
            y = height * base - height * amplitude * math.sin(2 * math.pi * x / span + phase)
            y -= height * amplitude * 0.32 * math.sin(2 * math.pi * x / (span * 0.41) - phase * 0.7)
            points.extend((x, y))
        return points

    def start(self) -> None:
        if not self.animate or self._job is not None:
            return
        self._job = self.canvas.after(90, self._tick)

    def stop(self) -> None:
        if self._job is None:
            return
        try:
            self.canvas.after_cancel(self._job)
        except tk.TclError:
            pass
        self._job = None

    def _tick(self) -> None:
        self._job = None
        if not self.canvas.winfo_exists():
            return
        self.phase += 0.42
        for polygon, line, index in self._waves:
            top = self._wave_top(index)
            self.canvas.coords(polygon, *top, self.width, self.height, 0, self.height)
            self.canvas.coords(line, *top)
        if self._stars:
            for _ in range(2):
                self.canvas.itemconfigure(
                    random.choice(self._stars), fill=self._c(random.choice(STAR_COLORS))
                )
        self._job = self.canvas.after(90, self._tick)
