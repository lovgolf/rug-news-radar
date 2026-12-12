from datetime import datetime, timezone
from pathlib import Path

import pytest

from rug_news_radar.dedupe import Hit, group_stories, normalise_url, title_tokens, jaccard
from rug_news_radar.digest import build_digest, fmt_time, render_markdown, to_json
from rug_news_radar.feeds import Feed, parse_feeds
from rug_news_radar.fetch import FetchError, fetch
from rug_news_radar.match import match_item
from rug_news_radar.parse import FeedError, Item, parse_date, parse_feed

S = Path(__file__).resolve().parent / "samples"
NOW = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)


def feed(name, file, cat="crypto"):
    return Feed(name, (S / file).as_uri(), cat)


def fetcher(f):
    return fetch(f.url)


FEEDS = [
    feed("Sample Crypto Daily", "crypto_rss.xml"),
    feed("Sample Chain Wire", "chain_atom.xml"),
    feed("Sample Security Weekly", "security_rss.xml", "security"),
]


# ---- parsing
def test_parse_rss_and_atom():
    rss = parse_feed((S / "crypto_rss.xml").read_bytes(), "A")
    assert len(rss) == 6 and rss[0].title.startswith("Fakeswap")
    assert rss[4].published is None            # undated item
    assert "&" in rss[5].summary and "<" not in rss[5].summary   # html stripped, entity decoded
    atom = parse_feed((S / "chain_atom.xml").read_bytes(), "B")
    assert len(atom) == 2
    assert atom[0].link == "https://www.example.org/chain-wire/fakeswap"
    assert atom[0].published == datetime(2026, 12, 12, 6, 15, tzinfo=timezone.utc)   # +05:30 converted
    assert atom[1].published == datetime(2026, 12, 12, 6, 30, tzinfo=timezone.utc)   # <updated> fallback


def test_broken_and_entity_feeds_are_refused():
    with pytest.raises(FeedError):
        parse_feed((S / "broken.xml").read_bytes())
    with pytest.raises(FeedError):
        parse_feed((S / "entity.xml").read_bytes())
    with pytest.raises(FeedError):
        parse_feed(b"<html><body>hi</body></html>")


def test_parse_date_variants():
    assert parse_date("Sat, 12 Dec 2026 05:00:00 GMT") == datetime(2026, 12, 12, 5, tzinfo=timezone.utc)
    assert parse_date("2026-12-12T05:00:00Z") == datetime(2026, 12, 12, 5, tzinfo=timezone.utc)
    assert parse_date("2026-12-12 05:00:00") == datetime(2026, 12, 12, 5, tzinfo=timezone.utc)
    assert parse_date("garbage") is None and parse_date("") is None and parse_date(None) is None


# ---- matching
def test_match_tags_and_whole_words():
    it = lambda t: Item(t, "", "", NOW)
    assert match_item(it("Protocol exploited, funds drained")) == ["exploit"]
    assert set(match_item(it("Phishing scam drains wallets"))) == {"scam", "phishing"}
    assert match_item(it("Hackathon winners announced")) == []      # 'hack' inside a word
    assert match_item(it("Market update")) == []


def test_security_category_needs_crypto_context():
    assert match_item(it_ := Item("Router malware spreads", "", "", NOW), "security") == []
    assert match_item(Item("Malware targets crypto wallets", "", "", NOW), "security") == ["phishing"]
    assert match_item(it_, "crypto") == ["phishing"]


# ---- de-dupe
def test_normalise_url():
    a = normalise_url("http://www.Example.com/a/b/?utm_source=x&id=7#frag")
    b = normalise_url("https://example.com/a/b?id=7")
    assert a == b


def test_title_similarity():
    a = title_tokens("Fakeswap pool drained for $2M in exploit")
    b = title_tokens("Exploit hits Fakeswap, $2M drained")
    assert jaccard(a, b) >= 0.5
    assert jaccard(a, title_tokens("Phishing site clones wallet app")) < 0.2


def test_same_url_groups_even_with_different_titles():
    h1 = Hit(Item("One thing", "https://x.example/a?utm_medium=z", "", NOW, "A"), ["scam"])
    h2 = Hit(Item("Totally different words", "https://x.example/a", "", NOW, "B"), ["scam"])
    stories = group_stories([h1, h2])
    assert len(stories) == 1 and not stories[0].unverified


def test_same_source_twice_is_still_unverified():
    h1 = Hit(Item("Fakeswap drained exploit", "https://x.example/1", "", NOW, "A"), ["exploit"])
    h2 = Hit(Item("Fakeswap drained in exploit", "https://x.example/2", "", NOW, "A"), ["exploit"])
    stories = group_stories([h1, h2])
    assert len(stories) == 1 and stories[0].unverified and stories[0].sources == ["A"]


# ---- feeds list
def test_parse_feeds():
    feeds = parse_feeds("# c\n\nA | https://a.example/rss | security\nB | https://b.example/rss\n")
    assert feeds == [Feed("A", "https://a.example/rss", "security"), Feed("B", "https://b.example/rss", "crypto")]
    with pytest.raises(ValueError):
        parse_feeds("just a name")
    with pytest.raises(ValueError):
        parse_feeds("A | ftp://a.example | crypto")
    with pytest.raises(ValueError):
        parse_feeds("A | https://a.example | weird")


def test_shipped_feeds_file_parses():
    from rug_news_radar.feeds import load_feeds

    feeds = load_feeds(Path(__file__).resolve().parent.parent / "feeds.txt")
    assert len(feeds) >= 10 and all(f.url.startswith("https://") for f in feeds)


# ---- the whole pipeline, offline
def test_digest_exact_counts():
    d = build_digest(FEEDS, fetcher, now=NOW, hours=24)
    assert d.feeds_total == 3 and len(d.feeds_ok) == 3 and d.feeds_failed == []
    assert d.items_seen == 11
    assert d.items_old == 1 and d.items_undated == 1
    assert d.items_matched == 6
    assert len(d.stories) == 5
    multi = [s for s in d.stories if not s.unverified]
    assert len(multi) == 1 and set(multi[0].sources) == {"Sample Crypto Daily", "Sample Chain Wire"}
    assert len([s for s in d.stories if s.unverified]) == 4


def test_router_malware_is_not_in_digest():
    md = render_markdown(build_digest(FEEDS, fetcher, now=NOW))
    assert "router malware" not in md.lower()
    assert "Malware steals crypto wallet seed phrases" in md


def test_markdown_lines_carry_source_and_both_times():
    md = render_markdown(build_digest(FEEDS, fetcher, now=NOW))
    assert "- **UNVERIFIED** [Fake memecoin founders rug pull investors, sleuths say](https://example.com/sample-crypto-daily/fake-rug) | Sample Crypto Daily | 2026-12-11 22:00 UTC / 03:30 IST | rug" in md
    # the multi-source story is not marked, and lists the second source with its own time
    assert "- [Fakeswap pool drained for $2M in exploit]" in md
    assert "  - also: [Exploit hits Fakeswap, $2M drained](https://www.example.org/chain-wire/fakeswap) | Sample Chain Wire | 2026-12-12 06:15 UTC / 11:45 IST" in md
    assert "- Items seen: 11 (1 older than 24h, 1 without a date)" in md
    assert "- Stories after de-duplication: 5 (1 from 2+ sources, 4 UNVERIFIED)" in md
    assert "Not financial advice" in md
    for line in md.splitlines():
        if line.startswith("- [") or line.startswith("- **UNVERIFIED**"):
            assert " UTC / " in line and " IST" in line


def test_utm_tracking_is_not_kept_as_a_different_story():
    # the same link seen twice (one with utm) must collapse
    h1 = Hit(Item("Phishing campaign targets wallets", "https://example.com/p?utm_source=feed", "", NOW, "A"), ["phishing"])
    h2 = Hit(Item("Phishing campaign targets wallets", "https://example.com/p", "", NOW, "B"), ["phishing"])
    assert len(group_stories([h1, h2])) == 1


def test_failed_feeds_are_reported_not_hidden():
    feeds = FEEDS + [feed("Broken", "broken.xml"), feed("Entity", "entity.xml"), Feed("Missing", (S / "nope.xml").as_uri())]
    d = build_digest(feeds, fetcher, now=NOW)
    names = {n for n, _ in d.feeds_failed}
    assert names == {"Broken", "Entity", "Missing"}
    md = render_markdown(d)
    assert "## Feeds that failed" in md and "- Feeds read: 3 of 6" in md
    assert len(d.stories) == 5   # the working feeds still produce their stories


def test_quiet_and_all_failed_messages():
    quiet = render_markdown(build_digest(FEEDS, fetcher, now=datetime(2027, 3, 1, tzinfo=timezone.utc)))
    assert "Quiet: no matching headlines" in quiet
    dead = render_markdown(build_digest([feed("Broken", "broken.xml")], fetcher, now=NOW))
    assert "No feed could be read" in dead


def test_window_hours_changes_results():
    d = build_digest(FEEDS, fetcher, now=NOW, hours=6)
    assert len(d.stories) < 5


def test_json_output():
    import json

    data = json.loads(to_json(build_digest(FEEDS, fetcher, now=NOW)))
    assert data["items_matched"] == 6 and len(data["stories"]) == 5
    assert sum(1 for s in data["stories"] if s["unverified"]) == 4


def test_fmt_time():
    assert fmt_time(datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)) == "2026-12-12 20:00 UTC / 01:30 IST"
    assert fmt_time(None) == "time unknown"


# ---- fetch (no real network: a fake opener)
class FakeResp:
    def __init__(self, body, headers):
        self._b, self.headers = body, headers

    def read(self, n=-1):
        return self._b[:n] if n >= 0 else self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_cache_uses_etag_then_304(tmp_path):
    import urllib.error

    calls = []

    def opener(req, timeout=0):
        calls.append(dict(req.header_items()))
        if len(calls) == 1:
            return FakeResp(b"<rss/>", {"ETag": '"abc"', "Last-Modified": "Sat, 12 Dec 2026 00:00:00 GMT"})
        raise urllib.error.HTTPError(req.full_url, 304, "Not Modified", {}, None)

    assert fetch("https://example.com/feed", tmp_path, opener=opener) == b"<rss/>"
    assert fetch("https://example.com/feed", tmp_path, opener=opener) == b"<rss/>"
    assert calls[1]["If-none-match"] == '"abc"'
    assert "rug-news-radar" in calls[0]["User-agent"]
    assert "Cookie" not in calls[0] and "Authorization" not in calls[0]


def test_fetch_errors_are_fetch_errors():
    import urllib.error

    def boom(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {}, None)

    with pytest.raises(FetchError, match="HTTP 429"):
        fetch("https://example.com/feed", opener=boom)
    with pytest.raises(FetchError):
        fetch("ftp://example.com/feed")


def test_fetch_size_cap():
    def big(req, timeout=0):
        return FakeResp(b"x" * 5_000_100, {})

    with pytest.raises(FetchError, match="larger"):
        fetch("https://example.com/feed", opener=big)


def test_tracking_params_are_stripped_from_shown_links():
    md = render_markdown(build_digest(FEEDS, fetcher, now=NOW))
    assert "utm_source" not in md
    assert "https://example.com/sample-crypto-daily/phishing)" in md
