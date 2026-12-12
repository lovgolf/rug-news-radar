"""Download a feed politely: identifying User-Agent, timeout, size cap, optional ETag cache."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "rug-news-radar/0.1 (+https://github.com/lovgolf/rug-news-radar; reads public feeds only)"
MAX_BYTES = 5_000_000


class FetchError(Exception):
    pass


def _paths(cache_dir: Path, url: str) -> tuple[Path, Path]:
    key = hashlib.sha256(url.encode()).hexdigest()[:24]
    return cache_dir / f"{key}.body", cache_dir / f"{key}.json"


def fetch(url: str, cache_dir: str | Path | None = None, timeout: float = 20.0, opener=urllib.request.urlopen) -> bytes:
    """Return the feed bytes. http(s) and file:// only. Sends no login data."""
    low = url.lower()
    if not low.startswith(("http://", "https://", "file://")):
        raise FetchError(f"unsupported url scheme: {url}")
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5"}
    body_path = meta_path = None
    if cache_dir and low.startswith("http"):
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        body_path, meta_path = _paths(cache_dir, url)
        if body_path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("last_modified"):
                headers["If-Modified-Since"] = meta["last_modified"]
    req = urllib.request.Request(url, headers=headers)
    try:
        with opener(req, timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
            etag = resp.headers.get("ETag") if getattr(resp, "headers", None) else None
            last_mod = resp.headers.get("Last-Modified") if getattr(resp, "headers", None) else None
    except urllib.error.HTTPError as exc:
        if exc.code == 304 and body_path is not None and body_path.exists():
            return body_path.read_bytes()
        raise FetchError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}") from exc
    if len(data) > MAX_BYTES:
        raise FetchError("feed is larger than 5 MB; skipped")
    if body_path is not None and meta_path is not None and (etag or last_mod):
        body_path.write_bytes(data)
        meta_path.write_text(json.dumps({"etag": etag, "last_modified": last_mod}))
    return data
