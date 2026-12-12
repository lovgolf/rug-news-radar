"""Fetch, match, de-duplicate and render the daily digest."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

from .dedupe import Hit, Story, group_stories, strip_tracking
from .feeds import Feed
from .match import match_item
from .parse import FeedError, Item, parse_feed

IST = timezone(timedelta(hours=5, minutes=30), "IST")
Fetcher = Callable[[Feed], bytes]


@dataclass
class Digest:
    now: datetime
    hours: int
    feeds_total: int = 0
    feeds_ok: list[str] = field(default_factory=list)
    feeds_failed: list[tuple[str, str]] = field(default_factory=list)  # (name, reason)
    items_seen: int = 0
    items_undated: int = 0
    items_old: int = 0
    items_matched: int = 0
    stories: list[Story] = field(default_factory=list)


def fmt_time(dt: datetime | None) -> str:
    if dt is None:
        return "time unknown"
    u = dt.astimezone(timezone.utc)
    i = dt.astimezone(IST)
    return f"{u:%Y-%m-%d %H:%M} UTC / {i:%H:%M} IST"


def build_digest(feeds: list[Feed], fetcher: Fetcher, now: datetime | None = None, hours: int = 24) -> Digest:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cutoff = now - timedelta(hours=hours)
    d = Digest(now=now, hours=hours, feeds_total=len(feeds))
    hits: list[Hit] = []
    for feed in feeds:
        try:
            items: list[Item] = parse_feed(fetcher(feed), source=feed.name)
        except FeedError as exc:
            d.feeds_failed.append((feed.name, f"bad feed: {exc}"))
            continue
        except Exception as exc:  # fetch errors are reported, never hidden
            d.feeds_failed.append((feed.name, str(exc) or type(exc).__name__))
            continue
        d.feeds_ok.append(feed.name)
        for it in items:
            d.items_seen += 1
            if it.published is None:
                d.items_undated += 1
                continue
            if it.published < cutoff:
                d.items_old += 1
                continue
            tags = match_item(it, feed.category)
            if tags:
                d.items_matched += 1
                hits.append(Hit(it, tags))
    d.stories = sorted(group_stories(hits), key=lambda s: s.latest, reverse=True)
    return d


def _line(story: Story) -> list[str]:
    lead = story.lead
    it = lead.item
    title = it.title.replace("[", "(").replace("]", ")")
    title_md = f"[{title}]({strip_tracking(it.link)})" if it.link else title
    prefix = "**UNVERIFIED** " if story.unverified else ""
    out = [f"- {prefix}{title_md} | {it.source} | {fmt_time(it.published)} | {', '.join(story.tags)}"]
    for h in sorted(story.hits, key=lambda h: h.item.published or datetime.min.replace(tzinfo=timezone.utc)):
        if h is lead:
            continue
        x = h.item
        t = x.title.replace("[", "(").replace("]", ")")
        ref = f"[{t}]({strip_tracking(x.link)})" if x.link else t
        out.append(f"  - also: {ref} | {x.source} | {fmt_time(x.published)}")
    return out


def render_markdown(d: Digest) -> str:
    L = [f"# Rug news radar: {d.now:%Y-%m-%d}", ""]
    L.append(f"Built {fmt_time(d.now)}. Looking back {d.hours} hours.")
    L.append("")
    L.append("These are headlines that public feeds reported. They are not confirmed facts, and no coin or project is judged here.")
    L.append("**UNVERIFIED** means only one source in the feeds list carries the story.")
    L.append("")
    L.append("## Counts")
    L.append("")
    L.append(f"- Feeds read: {len(d.feeds_ok)} of {d.feeds_total}")
    L.append(f"- Items seen: {d.items_seen} ({d.items_old} older than {d.hours}h, {d.items_undated} without a date)")
    L.append(f"- Items matching scam, exploit, rug or phishing words: {d.items_matched}")
    multi = [s for s in d.stories if not s.unverified]
    single = [s for s in d.stories if s.unverified]
    L.append(f"- Stories after de-duplication: {len(d.stories)} ({len(multi)} from 2+ sources, {len(single)} UNVERIFIED)")
    L.append("")
    if d.feeds_failed:
        L.append("## Feeds that failed")
        L.append("")
        for name, why in d.feeds_failed:
            L.append(f"- {name}: {why} (checked {fmt_time(d.now)})")
        L.append("")
    if not d.stories:
        if d.feeds_ok:
            L.append("Quiet: no matching headlines in this window.")
        else:
            L.append("No feed could be read, so this digest says nothing about today. Check your connection and feeds list.")
        L.append("")
    if multi:
        L.append("## Reported by 2 or more sources")
        L.append("")
        for s in multi:
            L.extend(_line(s))
        L.append("")
    if single:
        L.append("## UNVERIFIED (one source)")
        L.append("")
        for s in single:
            L.extend(_line(s))
        L.append("")
    L.append("Not financial advice. Headlines can be wrong or late. Check anything yourself before acting.")
    L.append("")
    return "\n".join(L)


def to_json(d: Digest) -> str:
    return json.dumps(
        {
            "built_utc": d.now.isoformat(),
            "hours": d.hours,
            "feeds_total": d.feeds_total,
            "feeds_ok": d.feeds_ok,
            "feeds_failed": [{"name": n, "reason": r} for n, r in d.feeds_failed],
            "items_seen": d.items_seen,
            "items_matched": d.items_matched,
            "stories": [
                {
                    "unverified": s.unverified,
                    "tags": s.tags,
                    "sources": s.sources,
                    "items": [
                        {
                            "title": h.item.title, "link": h.item.link, "source": h.item.source,
                            "published_utc": h.item.published.isoformat() if h.item.published else None,
                        }
                        for h in s.hits
                    ],
                }
                for s in d.stories
            ],
        },
        indent=2,
        ensure_ascii=False,
    )
