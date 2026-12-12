"""Keyword matching. Plain word lists, written from scratch. Edit them freely."""

from __future__ import annotations

import re

from .parse import Item

# category -> phrases. Matched as whole words, case-insensitive.
KEYWORDS: dict[str, list[str]] = {
    "rug": ["rug pull", "rug pulls", "rugpull", "rugpulls", "rugged", "exit scam", "soft rug", "liquidity pulled"],
    "exploit": [
        "exploit", "exploited", "exploits", "hack", "hacked", "hacks", "drained", "drain",
        "stolen", "theft", "breach", "breached", "flash loan", "reentrancy", "oracle manipulation",
        "private key leak", "compromised",
    ],
    "scam": [
        "scam", "scams", "scammer", "scammers", "fraud", "ponzi", "fake token", "honeypot",
        "pump and dump", "pump-and-dump", "impersonation", "address poisoning", "fake airdrop",
    ],
    "phishing": ["phishing", "wallet drainer", "drainer", "malicious", "malware", "fake app", "fake website", "social engineering"],
}

# Words that show a general security story is about crypto.
CRYPTO_CONTEXT = [
    "crypto", "cryptocurrency", "solana", "sol", "wallet", "wallets", "token", "tokens", "defi", "bridge",
    "blockchain", "bitcoin", "btc", "ethereum", "eth", "nft", "nfts", "airdrop", "dex", "stablecoin",
    "memecoin", "web3", "smart contract", "smart contracts", "exchange hack", "seed phrase", "usdc", "usdt",
]

SUMMARY_CHARS = 500  # how much of the description is searched, to avoid matching long article bodies


def _compile(words: list[str]) -> re.Pattern:
    alts = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(words, key=len, reverse=True))
    return re.compile(r"(?<![\w])(?:" + alts + r")(?![\w])", re.IGNORECASE)


_PATTERNS = {cat: _compile(words) for cat, words in KEYWORDS.items()}
_CONTEXT = _compile(CRYPTO_CONTEXT)


def match_item(item: Item, category: str = "crypto") -> list[str]:
    """Return the alert tags for an item, or [] if it does not qualify.

    A "security" feed item must also mention crypto, otherwise a router
    malware story would show up in a crypto digest."""
    text = item.title + " . " + item.summary[:SUMMARY_CHARS]
    tags = [cat for cat, pat in _PATTERNS.items() if pat.search(text)]
    if not tags:
        return []
    if category == "security" and not _CONTEXT.search(text):
        return []
    return tags
