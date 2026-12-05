from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

API_HOSTS = {"apis.roblox.com", "games.roblox.com", "thumbnails.roblox.com"}


def place_id(value):
    if isinstance(value, bool):
        raise ValueError("Enter a Roblox game link or a numeric place ID.")
    raw = str(value).strip()
    if not raw.isascii():
        raise ValueError("Use a Roblox game link or numeric place ID.")
    if not raw.isdigit():
        parsed = urlsplit(raw)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in {"www.roblox.com", "roblox.com"}
            or parsed.username
            or parsed.password
            or parsed.port
        ):
            raise ValueError("Use an https://www.roblox.com/games/… link.")
        match = re.match(r"^/games/([0-9]+)(?:/|$)", parsed.path)
        if not match:
            raise ValueError(
                "Use a game’s /games/ link, not a private-server or share link."
            )
        if any(
            key.lower() in {"privateserverlinkcode", "code", "authenticationticket"}
            for key in parse_qs(parsed.query)
        ):
            raise ValueError(
                "Private or account-bearing links are not stored. Use the public game link."
            )
        raw = match.group(1)
    if len(raw) > 18 or not 0 < int(raw) < 2**63:
        raise ValueError("The place ID is invalid.")
    return int(raw)


def game_uri(value):
    return "roblox://experiences/start?placeId=" + str(place_id(value))


def allowed_url(value, image=False):
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or parsed.port
        ):
            return False
        host = parsed.hostname or ""
        return host.endswith(".rbxcdn.com") if image else host in API_HOSTS
    except ValueError:
        return False
