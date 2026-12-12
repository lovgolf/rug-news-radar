from pathlib import Path

from rug_news_radar.cli import main

S = Path(__file__).resolve().parent / "samples"


def write_feeds(tmp_path, lines):
    f = tmp_path / "feeds.txt"
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(f)


def test_cli_writes_digest_files(tmp_path, capsys):
    feeds = write_feeds(tmp_path, [
        f"Sample Crypto Daily | {(S / 'crypto_rss.xml').as_uri()} | crypto",
        f"Sample Chain Wire | {(S / 'chain_atom.xml').as_uri()} | crypto",
    ])
    out = tmp_path / "out"
    assert main(["--feeds", feeds, "--out-dir", str(out), "--now", "2026-12-12T08:00:00Z"]) == 0
    md = (out / "digest-2026-12-12.md").read_text(encoding="utf-8")
    assert "# Rug news radar: 2026-12-12" in md and "Fakeswap" in md
    assert (out / "digest-2026-12-12.json").exists()
    assert "wrote" in capsys.readouterr().out


def test_cli_prints_when_no_out_dir(tmp_path, capsys):
    feeds = write_feeds(tmp_path, [f"A | {(S / 'crypto_rss.xml').as_uri()} | crypto"])
    assert main(["--feeds", feeds, "--now", "2026-12-12T08:00:00Z"]) == 0
    assert "## UNVERIFIED (one source)" in capsys.readouterr().out


def test_cli_exit_1_when_every_feed_fails(tmp_path, capsys):
    feeds = write_feeds(tmp_path, [f"A | {(S / 'broken.xml').as_uri()} | crypto"])
    assert main(["--feeds", feeds, "--now", "2026-12-12T08:00:00Z"]) == 1
    assert "feed failed: A" in capsys.readouterr().err


def test_cli_bad_inputs(tmp_path, capsys):
    assert main(["--feeds", str(tmp_path / "missing.txt")]) == 2
    empty = write_feeds(tmp_path, ["# nothing"])
    assert main(["--feeds", empty]) == 2
    feeds = write_feeds(tmp_path, [f"A | {(S / 'crypto_rss.xml').as_uri()} | crypto"])
    assert main(["--feeds", feeds, "--now", "yesterday"]) == 2


def test_no_login_or_key_handling_in_source():
    import rug_news_radar

    src = "".join(p.read_text() for p in Path(rug_news_radar.__file__).parent.glob("*.py")).lower()
    for word in ("api_key", "apikey", "password", "authorization", "cookie", "token="):
        assert word not in src
