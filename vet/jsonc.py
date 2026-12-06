"""Read Sober's commented JSON configuration.

Sober's ``config.json`` starts with a ``//`` documentation block. Python's
``json`` module rejects those comments, so the launcher and FastFlag editor
need a small JSONC reader instead of treating a valid Sober file as corrupt.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _without_comments(text: str) -> str:
    characters = list(text)
    index = 0
    in_string = False
    escaped = False
    while index < len(text):
        character = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            index += 1
            continue
        if character == '"':
            in_string = True
            index += 1
            continue
        if text.startswith("//", index):
            characters[index] = characters[index + 1] = " "
            index += 2
            while index < len(text) and text[index] not in "\r\n":
                characters[index] = " "
                index += 1
            continue
        if text.startswith("/*", index):
            characters[index] = characters[index + 1] = " "
            index += 2
            while index < len(text):
                if text.startswith("*/", index):
                    characters[index] = characters[index + 1] = " "
                    index += 2
                    break
                if text[index] not in "\r\n":
                    characters[index] = " "
                index += 1
            continue
        index += 1
    return "".join(characters)


def _without_trailing_commas(text: str) -> str:
    characters = list(text)
    in_string = False
    escaped = False
    for index, character in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
            continue
        if character != ",":
            continue
        following = index + 1
        while following < len(text) and text[following] in " \t\r\n":
            following += 1
        if following < len(text) and text[following] in "}]":
            characters[index] = " "
    return "".join(characters)


def loads(text: str) -> Any:
    """Parse JSONC: JSON plus // and /* */ comments and trailing commas."""
    return json.loads(_without_trailing_commas(_without_comments(text)))


def load(path: Path) -> Any:
    return loads(Path(path).read_text(encoding="utf-8"))


def header(text: str) -> str:
    """The leading comment block, retained when the document is rewritten."""
    index = 0
    end = 0
    while index < len(text):
        if text[index].isspace():
            index += 1
        elif text.startswith("//", index):
            newline = text.find("\n", index)
            if newline < 0:
                return text
            index = newline + 1
            end = index
        elif text.startswith("/*", index):
            closing = text.find("*/", index + 2)
            if closing < 0:
                return text
            index = closing + 2
            end = index
        else:
            break
    return text[:end]
