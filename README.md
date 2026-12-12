# rug-news-radar

[![tests](https://github.com/lovgolf/rug-news-radar/actions/workflows/tests.yml/badge.svg)](https://github.com/lovgolf/rug-news-radar/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A small tool that reads **public RSS and Atom feeds** from security and crypto news sites and writes a **daily markdown digest** of scam, exploit, rug-pull and phishing headlines.

- Every line shows the **source** and the **time in UTC and IST**.
- The same story from several feeds is merged into one entry.
- A story that only **one source** carries is tagged **UNVERIFIED**.
- No logins, no API keys, no scraping behind walls. Plain Python, standard library only.

It reports what the sources said. It does not judge any coin or project.

## Install

~~~bash
git clone https://github.com/lovgolf/rug-news-radar
cd rug-news-radar
python -m pip install .
~~~

Python 3.10 or newer.

## Run

~~~bash
rug-news-radar                                   # print today's digest (last 24 hours)
rug-news-radar --hours 48 --out-dir digests      # writes digests/digest-YYYY-MM-DD.md and .json
rug-news-radar --feeds my_feeds.txt              # use your own feeds list
~~~

Example of what a digest line looks like (made-up sample feeds from `tests/samples/`):

~~~text
## Reported by 2 or more sources

- [Fakeswap pool drained for $2M in exploit](https://example.com/sample-crypto-daily/fakeswap-drained) | Sample Crypto Daily | 2026-12-12 05:00 UTC / 10:30 IST | exploit
  - also: [Exploit hits Fakeswap, $2M drained](https://www.example.org/chain-wire/fakeswap) | Sample Chain Wire | 2026-12-12 06:15 UTC / 11:45 IST

## UNVERIFIED (one source)

- **UNVERIFIED** [Fake memecoin founders rug pull investors, sleuths say](https://example.com/sample-crypto-daily/fake-rug) | Sample Crypto Daily | 2026-12-11 22:00 UTC / 03:30 IST | rug
~~~

The digest also starts with exact counts (feeds read, items seen, matches, stories) and lists any feed that failed, with the time it failed, so a quiet digest is never a silent failure.

## Editable feeds list

`feeds.txt` holds one feed per line: `name | url | category`.

- `crypto` feeds: every item is checked for alert words.
- `security` feeds: an item must also mention crypto (wallet, token, solana, defi and so on), so general malware news stays out.
- Give two feeds from the same publisher the **same name**, so they count as one source.

All feeds in the list were fetched successfully on 12 Dec 2026. Feeds change or block over time, which is why failures are reported in the digest.

## How it works

1. Download each feed (identifying User-Agent, 20 second timeout, 5 MB cap, 1 second pause between sites, ETag cache so unchanged feeds are not downloaded again).
2. Keep items inside the time window. Items with no date are counted but skipped.
3. Match the title and the first 500 characters of the description against short word lists (`rug_news_radar/match.py`).
4. Merge items with the same link (tracking parameters ignored) or a very similar title.
5. A story with one source name gets **UNVERIFIED**.
6. Write markdown and JSON.

## Optional: build a digest on GitHub Actions

`.github/workflows/digest.yml` is **manual**. Run it from the Actions tab and download the digest as an artifact. It only builds and uploads the file. It never commits or pushes. To run it daily, uncomment the `schedule` lines in that file.

## Limits

- Headlines are what a source reported. They can be wrong, late or later retracted. UNVERIFIED does not mean false, and 2 sources does not mean true (sources often copy each other).
- Keyword matching is crude. It will miss stories that use other words and will pick up some that are not scams.
- Story merging is strict on purpose. Two sources that word a title very differently may stay separate, so a story can show UNVERIFIED when it is in fact widely reported.
- It only sees what is in the feeds you list. Many scams are first seen on social media, which this does not read.
- Feeds can block or rate-limit you. A failed feed is listed in the digest, not hidden.
- Times come from the feed. If a feed gives a wrong time, the digest repeats it.
- Not financial advice. Do not buy or sell because of a digest line.

## Develop

~~~bash
python -m pip install -e . pytest
python -m pytest -q
~~~

The tests use saved, **made-up** sample feeds in `tests/samples/` and never touch the network.

## Credit

Idea inspired by TrendRadar (GPL-3.0). No code copied.

## Not financial advice

This tool is a news filter. It is not financial advice, it promises nothing, and it comes with no guarantee of any kind (see the MIT [LICENSE](LICENSE)).
