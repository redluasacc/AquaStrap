"""Identify the Roblox session running in Sober, then resolve its display names.

Sober's log records the place, universe, and user ids when the client joins a
game; the friendly names come from Roblox's public endpoints and are cached, so
the dock still works (without names) when the network is unavailable.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

from sober_fonts import sober_data_dir

JOIN = re.compile(r"Joining game '[^']*' place (\d+)")
JOIN_IDS = re.compile(r"placeid:(\d+), userid:(\d+), universeid:(\d+)")
TAIL_BYTES = 400_000
_CACHE: dict[tuple[str, int], str] = {}
_LOG_CACHE: tuple[tuple[str, int, int], "SessionInfo"] | None = None


@dataclass(frozen=True)
class SessionInfo:
    place_id: int | None = None
    universe_id: int | None = None
    user_id: int | None = None
    game: str | None = None
    player: str | None = None

    @property
    def identified(self) -> bool:
        return bool(self.universe_id or self.user_id)


def _latest_log() -> Path | None:
    logs = sober_data_dir() / "sober_logs"
    latest = logs / "latest.log"
    if latest.exists():
        return latest
    try:
        candidates = sorted(logs.glob("*.log"), key=lambda path: path.stat().st_mtime)
    except OSError:
        return None
    return candidates[-1] if candidates else None


def read_session() -> SessionInfo:
    """Newest join found in the tail of the active Sober log."""
    global _LOG_CACHE
    path = _latest_log()
    if path is None:
        return SessionInfo()
    try:
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return SessionInfo()
    if _LOG_CACHE is not None and _LOG_CACHE[0] == key:
        return _LOG_CACHE[1]
    try:
        with path.open("rb") as handle:
            handle.seek(max(0, stat.st_size - TAIL_BYTES))
            text = handle.read().decode("utf-8", "replace")
    except OSError:
        return SessionInfo()

    place = universe = user = None
    join_place, join_position = None, -1
    for match in JOIN.finditer(text):
        join_position = match.start()
        join_place = int(match.group(1))
    ids_position = -1
    for match in JOIN_IDS.finditer(text):
        ids_position = match.start()
        place, user, universe = (int(group) for group in match.groups())
    if join_place is not None and join_position > ids_position:
        # The client is mid-join: the previous session's ids no longer apply.
        place, universe, user = join_place, None, None
    info = SessionInfo(place_id=place, universe_id=universe, user_id=user)
    _LOG_CACHE = (key, info)
    return info


def resolve(info: SessionInfo) -> SessionInfo:
    """Fill in game and player names, using the public Roblox APIs."""
    game = _cached(("universe", info.universe_id), _game_name) if info.universe_id else None
    player = _cached(("user", info.user_id), _user_name) if info.user_id else None
    return replace(info, game=game, player=player)


def _cached(key: tuple[str, int], produce) -> str | None:
    if key in _CACHE:
        return _CACHE[key]
    value = produce(key[1])
    if value:
        _CACHE[key] = value
    return value


def avatar_path(user_id: int) -> Path | None:
    """Local circular headshot for a user, downloaded once and cached."""
    if not user_id:
        return None
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    target = base / "aquastrap" / "avatars" / f"{user_id}.png"
    try:
        if target.stat().st_size > 256:
            return target
    except OSError:
        pass
    payload = _http_json(
        "https://thumbnails.roblox.com/v1/users/avatar-headshot"
        f"?userIds={user_id}&size=150x150&format=Png&isCircular=true"
    )
    rows = payload.get("data") if isinstance(payload, dict) else None
    url = str(rows[0].get("imageUrl") or "") if rows else ""
    if not url:
        return None
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "AquaStrap/2.0"})
        with urllib.request.urlopen(request, timeout=6) as response:
            data = response.read()
    except Exception:
        return None
    if not data.startswith(b"\x89PNG"):
        return None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)
    except OSError:
        return None
    return target


def _http_json(url: str) -> object | None:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "AquaStrap/2.0"})
        with urllib.request.urlopen(request, timeout=6) as response:
            return json.loads(response.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _game_name(universe_id: int) -> str | None:
    payload = _http_json(f"https://games.roblox.com/v1/games?universeIds={universe_id}")
    rows = payload.get("data") if isinstance(payload, dict) else None
    if rows:
        name = str(rows[0].get("name") or "").strip()
        return name or None
    return None


def _user_name(user_id: int) -> str | None:
    payload = _http_json(f"https://users.roblox.com/v1/users/{user_id}")
    if isinstance(payload, dict):
        name = str(payload.get("displayName") or payload.get("name") or "").strip()
        return name or None
    return None


RECENT_LIMIT = 6


def recent_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "aquastrap" / "recent.json"


def load_recent() -> list[dict]:
    """Recently joined experiences, newest first."""
    try:
        rows = json.loads(recent_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(rows, list):
        return []
    recent: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            place = int(row.get("place_id") or 0)
        except (TypeError, ValueError):
            continue
        if place <= 0:
            continue
        universe = row.get("universe_id")
        try:
            universe = int(universe) if universe is not None else None
        except (TypeError, ValueError):
            universe = None
        name = str(row.get("game") or "").strip()
        recent.append({"place_id": place, "universe_id": universe,
                       "game": name[:80] or None})
    return recent[:RECENT_LIMIT]


def remember(info: SessionInfo) -> None:
    """Record a joined experience so the F8 shelf can offer it again."""
    if not info.place_id:
        return
    rows = [row for row in load_recent() if row["place_id"] != info.place_id]
    rows.insert(0, {"place_id": info.place_id, "universe_id": info.universe_id,
                    "game": info.game})
    target = recent_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(json.dumps(rows[:RECENT_LIMIT], indent=2) + "\n",
                             encoding="utf-8")
        os.replace(temporary, target)
    except OSError:
        return


def place_icon(place_id: int) -> Path | None:
    """Square cover art for a place, downloaded once and cached."""
    if not place_id:
        return None
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    target = base / "aquastrap" / "places" / f"{place_id}.png"
    try:
        if target.stat().st_size > 512:
            return target
    except OSError:
        pass
    payload = _http_json(
        "https://thumbnails.roblox.com/v1/places/gameicons"
        f"?placeIds={place_id}&size=150x150&format=Png&isCircular=false"
    )
    rows = payload.get("data") if isinstance(payload, dict) else None
    url = str(rows[0].get("imageUrl") or "") if rows else ""
    if not url:
        return None
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "AquaStrap/2.0"})
        with urllib.request.urlopen(request, timeout=6) as response:
            data = response.read()
    except Exception:
        return None
    if not data.startswith(b"\x89PNG"):
        return None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)
    except OSError:
        return None
    return target
