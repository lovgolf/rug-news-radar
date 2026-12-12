"""Parse RSS 2.0 and Atom feeds with the standard library."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


@dataclass
class Item:
    title: str
    link: str
    summary: str
    published: datetime | None  # always timezone-aware UTC when present
    source: str = ""


class FeedError(Exception):
    pass


_TAG_RE = re.compile(r"<[^>]+>")


def clean_text(s: str | None) -> str:
    if not s:
        return ""
    return " ".join(html.unescape(_TAG_RE.sub(" ", s)).split())


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(el: ET.Element, *names: str) -> ET.Element | None:
    for c in el:
        if _local(c.tag) in names:
            return c
    return None


def _text(el: ET.Element, *names: str) -> str:
    c = _child(el, *names)
    return (c.text or "") if c is not None else ""


def parse_date(s: str | None) -> datetime | None:
    if not s or not s.strip():
        return None
    s = s.strip()
    try:
        dt = parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        dt = None
    if dt is None:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _atom_link(entry: ET.Element) -> str:
    best = ""
    for c in entry:
        if _local(c.tag) == "link":
            href = c.get("href", "")
            rel = c.get("rel", "alternate")
            if rel == "alternate" and href:
                return href
            best = best or href
    return best


def parse_feed(data: bytes, source: str = "") -> list[Item]:
    """Return the items in an RSS or Atom document. Raises FeedError if it is neither."""
    if b"<!entity" in data.lower():
        raise FeedError("feed declares XML entities; refused for safety")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise FeedError(f"not valid XML: {exc}") from exc
    kind = _local(root.tag)
    items: list[Item] = []
    if kind == "rss" or kind == "RDF":
        for it in root.iter():
            if _local(it.tag) != "item":
                continue
            date = _text(it, "pubDate", "date", "published", "updated")
            items.append(
                Item(
                    title=clean_text(_text(it, "title")),
                    link=_text(it, "link").strip(),
                    summary=clean_text(_text(it, "description", "encoded", "summary")),
                    published=parse_date(date),
                    source=source,
                )
            )
    elif kind == "feed":
        for en in root:
            if _local(en.tag) != "entry":
                continue
            date = _text(en, "published", "updated")
            items.append(
                Item(
                    title=clean_text(_text(en, "title")),
                    link=_atom_link(en).strip(),
                    summary=clean_text(_text(en, "summary", "content")),
                    published=parse_date(date),
                    source=source,
                )
            )
    else:
        raise FeedError(f"unknown feed type <{kind}>")
    return [i for i in items if i.title]
