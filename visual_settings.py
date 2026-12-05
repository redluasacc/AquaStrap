from __future__ import annotations
from dataclasses import asdict, dataclass, fields
import re

THEMES = {
    "Version R": ("#0C0B0E", "#191519", "#FA455D"),
    "Obsidian": ("#0C0E11", "#181B20", "#D2D7E0"),
    "Afterglow": ("#150D10", "#25191F", "#F59BBA"),
    "Glacier": ("#0B1116", "#14222B", "#75D6ED"),
}


def valid_color(value):
    return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value))


@dataclass
class VisualPreferences:
    theme: str = "Version R"
    accent: str = "#FA455D"
    background: str = "#0C0B0E"
    wallpaper: str = ""
    wallpaper_enabled: bool = True
    wallpaper_dim: int = 55
    wallpaper_x: int = 50
    wallpaper_y: int = 50
    glass_opacity: int = 83
    blur: int = 24
    radius: int = 16
    ui_scale: int = 100
    font: str = "DejaVu Sans"
    compact: bool = False
    animations: bool = True
    parallax: bool = True
    drag_effects: bool = True
    reduce_motion: bool = False

    @classmethod
    def from_dict(cls, data):
        defaults = cls()
        if not isinstance(data, dict):
            return defaults
        for item in fields(cls):
            key = item.name
            value = data.get(key, getattr(defaults, key))
            current = getattr(defaults, key)
            if type(value) is type(current):
                setattr(defaults, key, value)
        if defaults.theme not in THEMES:
            defaults.theme = "Version R"
        for key in ("accent", "background"):
            if not valid_color(getattr(defaults, key)):
                setattr(defaults, key, getattr(cls(), key))
        for key, limits in {
            "wallpaper_dim": (20, 95),
            "wallpaper_x": (0, 100),
            "wallpaper_y": (0, 100),
            "glass_opacity": (50, 98),
            "blur": (0, 48),
            "radius": (4, 28),
            "ui_scale": (85, 125),
        }.items():
            setattr(
                defaults, key, max(limits[0], min(limits[1], getattr(defaults, key)))
            )
        defaults.wallpaper = defaults.wallpaper[:4096]
        defaults.font = defaults.font[:100]
        if not re.fullmatch(r"[\w .,+-]{1,100}", defaults.font):
            defaults.font = cls().font
        return defaults

    @property
    def motion(self):
        return self.animations and not self.reduce_motion

    def to_dict(self):
        return asdict(self)

    def set_theme(self, name):
        if name not in THEMES:
            raise ValueError("Unknown theme")
        self.theme = name
        self.background, _, self.accent = THEMES[name]
