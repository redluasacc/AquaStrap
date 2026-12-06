from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from jsonc import header as jsonc_header, load as load_jsonc
from models import SoberConfig


class ConfigStore:
    def __init__(self, path: Path | None = None, client: str = "Sober"):
        self.client = client
        self.path = path or self.path_for(client)

    @staticmethod
    def path_for(client: str) -> Path:
        if client == "Mocktail":
            config_home = Path(__import__("os").environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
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
        data = load_jsonc(self.path)
        if not isinstance(data, dict):
            raise ValueError("Die Sober-Konfiguration muss ein JSON-Objekt sein.")
        if self.client == "Mocktail":
            return SoberConfig(fflags=dict(data))
        return SoberConfig.from_json(data)

    def save(self, config: SoberConfig) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._payload(config)
        original = ""
        if self.path.exists():
            try:
                original = self.path.read_text(encoding="utf-8")
            except OSError:
                original = ""
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(self.path, self.path.with_name(f"config.backup-{stamp}.json"))
        temporary = self.path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(jsonc_header(original))
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temporary, self.path)
        return self.path

    def _payload(self, config: SoberConfig) -> Dict[str, Any]:
        """The file to write: the current document with only the flags replaced.

        Sober's config carries launcher properties AquaStrap does not own, and
        flags belong inside the nested ``fflags`` object. Everything else in the
        document is carried over from disk as it was, so saving a flag never
        rewrites or drops the rest of the configuration.
        """
        if self.client == "Mocktail":
            return dict(config.fflags)
        data: Dict[str, Any] = {}
        if self.path.exists():
            try:
                existing = load_jsonc(self.path)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError(f"Sober's configuration is not valid JSON: {error}") from error
            if not isinstance(existing, dict):
                raise ValueError("Sober's configuration must contain a JSON object")
            data = existing
        for key, value in config.settings.items():
            if key in data or value:
                data[key] = value
        flags = dict(config.fflags)
        if flags:
            data["fflags"] = flags
        else:
            data.pop("fflags", None)
        return data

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
