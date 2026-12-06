"""Per-user AquaStrap preferences, kept separate from Sober's own configuration."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_DISCORD_APP_ID = "1578481973226250434"


def default_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "aquastrap" / "settings.json"


@dataclass
class AppSettings:
    discord_enabled: bool = True
    discord_app_id: str = ""
    discord_image_key: str = "logo"
    overlay_timer: bool = True
    overlay_labels: bool = True
    overlay_topmost: bool = True
    overlay_watermark: bool = False
    overlay_goodbye: bool = True
    overlay_sounds: bool = True
    path: Path = field(default_factory=default_path)

    @classmethod
    def load(cls, path: Path | None = None) -> "AppSettings":
        target = Path(path) if path is not None else default_path()
        data: dict = {}
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except (OSError, ValueError):
            data = {}
        return cls(
            discord_enabled=bool(data.get("discord_enabled", True)),
            discord_app_id=str(data.get("discord_app_id") or DEFAULT_DISCORD_APP_ID).strip(),
            discord_image_key=str(data.get("discord_image_key") or "logo").strip() or "logo",
            overlay_timer=bool(data.get("overlay_timer", True)),
            overlay_labels=bool(data.get("overlay_labels", True)),
            overlay_topmost=bool(data.get("overlay_topmost", True)),
            overlay_watermark=bool(data.get("overlay_watermark", False)),
            overlay_goodbye=bool(data.get("overlay_goodbye", True)),
            overlay_sounds=bool(data.get("overlay_sounds", True)),
            path=target,
        )

    def save(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "discord_enabled": self.discord_enabled,
            "discord_app_id": "" if self.discord_app_id == DEFAULT_DISCORD_APP_ID else self.discord_app_id,
            "discord_image_key": self.discord_image_key,
            "overlay_timer": self.overlay_timer,
            "overlay_labels": self.overlay_labels,
            "overlay_topmost": self.overlay_topmost,
            "overlay_watermark": self.overlay_watermark,
            "overlay_goodbye": self.overlay_goodbye,
            "overlay_sounds": self.overlay_sounds,
        }
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.path)
        return self.path
