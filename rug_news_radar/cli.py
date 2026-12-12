"""Command line for rug-news-radar."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .digest import build_digest, render_markdown, to_json
from .feeds import Feed, load_feeds
from .fetch import fetch


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rug-news-radar",
        description="Build a digest of scam, exploit and rug headlines from public RSS/Atom feeds. No logins, no keys.",
    )
    p.add_argument("--feeds", default="feeds.txt", help="feeds list (default: %(default)s)")
    p.add_argument("--hours", type=int, default=24, help="look back this many hours (default %(default)s)")
    p.add_argument("--out-dir", help="write digest-YYYY-MM-DD.md and .json here instead of printing")
    p.add_argument("--cache-dir", default=".radar-cache", help="where to keep ETag caches (default: %(default)s)")
    p.add_argument("--no-cache", action="store_true", help="do not read or write the cache")
    p.add_argument("--delay", type=float, default=1.0, help="seconds to wait between web feeds (default %(default)s)")
    p.add_argument("--timeout", type=float, default=20.0, help="seconds per feed (default %(default)s)")
    p.add_argument("--now", help="pretend the time is this ISO timestamp (for tests and replays)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        feeds = load_feeds(args.feeds)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not feeds:
        print("error: the feeds list is empty", file=sys.stderr)
        return 2
    now = None
    if args.now:
        try:
            now = datetime.fromisoformat(args.now.replace("Z", "+00:00"))
        except ValueError:
            print("error: --now must look like 2026-12-12T08:00:00Z", file=sys.stderr)
            return 2
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

    state = {"first": True}

    def fetcher(feed: Feed) -> bytes:
        if feed.url.lower().startswith("http"):
            if not state["first"] and args.delay > 0:
                time.sleep(args.delay)
            state["first"] = False
        return fetch(feed.url, None if args.no_cache else args.cache_dir, args.timeout)

    digest = build_digest(feeds, fetcher, now=now, hours=args.hours)
    md = render_markdown(digest)
    if args.out_dir:
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        stem = f"digest-{digest.now:%Y-%m-%d}"
        (out / f"{stem}.md").write_text(md, encoding="utf-8")
        (out / f"{stem}.json").write_text(to_json(digest) + "\n", encoding="utf-8")
        print(f"wrote {out / (stem + '.md')}: {len(digest.stories)} stories, {len(digest.feeds_ok)}/{digest.feeds_total} feeds read")
    else:
        print(md)
    for name, why in digest.feeds_failed:
        print(f"warning: feed failed: {name}: {why}", file=sys.stderr)
    return 1 if not digest.feeds_ok else 0
