"""Group items about the same story, and decide which stories have one source only."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .parse import Item

TITLE_SIMILARITY = 0.5
_STOP = {
    "the", "and", "for", "with", "from", "that", "this", "after", "over", "into", "its", "are", "was", "has",
    "have", "how", "why", "what", "who", "new", "says", "say", "his", "her", "their", "than", "more", "about",
}
_TRACKING_PREFIX = ("utm_", "mc_")
_TRACKING_EXACT = {"fbclid", "gclid", "ref", "source", "cmp"}


def normalise_url(url: str) -> str:
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not (k.lower().startswith(_TRACKING_PREFIX) or k.lower() in _TRACKING_EXACT)]
    host = p.netloc.lower().removeprefix("www.")
    path = p.path.rstrip("/") or ""
    scheme = "https" if p.scheme.lower() in ("http", "https") else p.scheme.lower()
    return urlunsplit((scheme, host, path, urlencode(q), ""))


def strip_tracking(url: str) -> str:
    """The link as given, minus tracking parameters (utm_* and similar) and any #fragment."""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not (k.lower().startswith(_TRACKING_PREFIX) or k.lower() in _TRACKING_EXACT)]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))


def title_tokens(title: str) -> frozenset[str]:
    words = re.findall(r"[a-z0-9$.]+", title.lower().replace("’", "'"))
    return frozenset(w.strip(".") for w in words if len(w.strip(".")) >= 3 and w not in _STOP)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class Hit:
    item: Item
    tags: list[str]


@dataclass
class Story:
    hits: list[Hit] = field(default_factory=list)

    @property
    def sources(self) -> list[str]:
        seen: list[str] = []
        for h in sorted(self.hits, key=lambda h: _when(h)):
            if h.item.source not in seen:
                seen.append(h.item.source)
        return seen

    @property
    def lead(self) -> Hit:
        return sorted(self.hits, key=lambda h: _when(h))[0]

    @property
    def tags(self) -> list[str]:
        out: list[str] = []
        for h in self.hits:
            for t in h.tags:
                if t not in out:
                    out.append(t)
        return out

    @property
    def unverified(self) -> bool:
        """True when only one source carries the story."""
        return len(self.sources) < 2

    @property
    def latest(self) -> datetime:
        return max(_when(h) for h in self.hits)


def _when(h: Hit) -> datetime:
    from datetime import timezone

    return h.item.published or datetime.min.replace(tzinfo=timezone.utc)


def group_stories(hits: list[Hit]) -> list[Story]:
    """Group hits that share a URL or have very similar titles.

    The rule is deliberately strict. When unsure it keeps stories apart, which
    leaves more of them marked UNVERIFIED rather than wrongly marking one as
    confirmed."""
    stories: list[Story] = []
    keys: list[tuple[set[str], list[frozenset[str]]]] = []
    for h in sorted(hits, key=_when):
        url = normalise_url(h.item.link) if h.item.link else ""
        toks = title_tokens(h.item.title)
        placed = False
        for story, (urls, tok_list) in zip(stories, keys):
            if (url and url in urls) or any(jaccard(toks, t) >= TITLE_SIMILARITY for t in tok_list):
                story.hits.append(h)
                if url:
                    urls.add(url)
                tok_list.append(toks)
                placed = True
                break
        if not placed:
            stories.append(Story([h]))
            keys.append(({url} if url else set(), [toks]))
    return stories
