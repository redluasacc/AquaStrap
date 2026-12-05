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
    discord_image_key: str = "logo_2"
    path: Path = field(default_factory=default_path)
    ui: dict = field(default_factory=dict)
    games: list = field(default_factory=list)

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
            discord_app_id=str(
                data.get("discord_app_id") or DEFAULT_DISCORD_APP_ID
            ).strip(),
            discord_image_key=str(data.get("discord_image_key") or "logo").strip()
            or "logo",
            path=target,
            ui=data.get("ui", {}) if isinstance(data.get("ui"), dict) else {},
            games=data.get("games", [])[:100]
            if isinstance(data.get("games"), list)
            else [],
        )

    def save(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ui": self.ui,
            "games": self.games,
            "discord_enabled": self.discord_enabled,
            "discord_app_id": ""
            if self.discord_app_id == DEFAULT_DISCORD_APP_ID
            else self.discord_app_id,
            "discord_image_key": self.discord_image_key,
        }
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.path)
        return self.path
