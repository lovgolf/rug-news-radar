"""Read the editable feeds list."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CATEGORIES = ("crypto", "security")


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    category: str = "crypto"


def parse_feeds(text: str) -> list[Feed]:
    """Lines look like:  name | url | category.  Blank lines and # lines are ignored."""
    feeds: list[Feed] = []
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            raise ValueError(f"feeds line {n}: expected 'name | url | category', got: {line!r}")
        category = parts[2].lower() if len(parts) > 2 and parts[2] else "crypto"
        if category not in CATEGORIES:
            raise ValueError(f"feeds line {n}: category must be one of {CATEGORIES}, got {category!r}")
        if not parts[1].lower().startswith(("http://", "https://", "file://")):
            raise ValueError(f"feeds line {n}: url must start with http://, https:// or file://")
        feeds.append(Feed(parts[0], parts[1], category))
    return feeds


def load_feeds(path: str | Path) -> list[Feed]:
    return parse_feeds(Path(path).read_text(encoding="utf-8"))
