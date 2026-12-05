from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from models import SoberConfig


class ConfigStore:
    def __init__(self, path: Path | None = None, client: str = "Sober"):
        self.client = client
        self.path = path or self.path_for(client)

    @staticmethod
    def path_for(client: str) -> Path:
        if client == "Mocktail":
            config_home = Path(
                __import__("os").environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
            )
            return config_home / "mocktail/fflags.json"
        return Path.home() / ".var/app/org.vinegarhq.Sober/config/sober/config.json"

    def switch_client(self, client: str) -> None:
        if client not in {"Sober", "Mocktail"}:
            raise ValueError("Unsupported client")
        self.client = client
        self.path = self.path_for(client)

    def load(self) -> SoberConfig:
        if not self.path.exists():
            return SoberConfig()
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("Die Sober-Konfiguration muss ein JSON-Objekt sein.")
        if self.client == "Mocktail":
            return SoberConfig(fflags=dict(data))
        return SoberConfig.from_json(data)

    def save(self, config: SoberConfig) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(self.path, self.path.with_name(f"config.backup-{stamp}.json"))
        temporary = self.path.with_suffix(".json.tmp")
        payload = config.to_json() if self.client == "Sober" else dict(config.fflags)
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temporary, self.path)
        return self.path

    def export_json(self, config: SoberConfig, target: Path) -> None:
        payload = config.to_json() if self.client == "Sober" else dict(config.fflags)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")

    def import_json(self, source: Path) -> SoberConfig:
        with source.open("r", encoding="utf-8") as handle:
            data: Dict[str, Any] = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("Die importierte Datei muss ein JSON-Objekt enthalten.")
        if self.client == "Mocktail":
            return SoberConfig(fflags=dict(data))
        return SoberConfig.from_json(data)
