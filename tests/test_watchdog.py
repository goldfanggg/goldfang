"""The pipeline-down alert (wowgold.watchdog): which problems, and when to say them."""
import json
from wowgold import db as D
from wowgold import watchdog as W

NOW = 1794800000
FULL = "run 1; steps=['files', 'api', 'items']"


def _db(tmp_path, runs, snap):
    path = tmp_path / "w.sqlite"
    con = D.connect(path)
    con.executemany("INSERT INTO runs (started_at, finished_at, status, notes) VALUES (?,?,?,?)", runs)
    if snap:
        con.execute("INSERT INTO ah_snapshots VALUES (1, 114, 'items', ?, ?, 1, NULL, NULL)", (snap, snap))
    con.commit()
    con.close()
    return path


def test_all_well_then_stopped_then_failing(tmp_path):
    ok = [(NOW - 3600 * k, NOW - 3600 * k + 60, "ok", FULL) for k in (3, 2, 1)]
    (tmp_path / "a").mkdir()
    assert W.problems(_db(tmp_path / "a", ok, NOW - 1800), NOW) == []
    old = [(NOW - 3600 * k, NOW - 3600 * k + 60, "ok", FULL) for k in (7, 6, 5)]
    (tmp_path / "b").mkdir()
    assert [p["key"] for p in W.problems(_db(tmp_path / "b", old, NOW - 5 * 3600), NOW)] == ["stopped"]
    bad = [(NOW - 3600 * k, NOW - 3600 * k + 60, "ok", FULL + "\nreport: FAILED (KeyError: x)") for k in (3, 2, 1)]
    (tmp_path / "c").mkdir()
    got = W.problems(_db(tmp_path / "c", bad, NOW - 4 * 3600), NOW)
    assert [p["title"] for p in got] == ["WoWGold: 3 runs failing", "WoWGold: no new AH data"]
    assert "report: FAILED" in got[0]["text"]
    # one-off runs (no 'files' step) don't count as the hourly task running
    manual = old + [(NOW - 600, NOW - 540, "ok", "run 9; steps=['addon']")]
    (tmp_path / "d").mkdir()
    assert [p["key"] for p in W.problems(_db(tmp_path / "d", manual, NOW - 1800), NOW)] == ["stopped"]


def test_held_back_data_is_said_at_once(tmp_path):
    runs = [(NOW - 600, NOW - 540, "ok", FULL + "\naddon: dry run FAILED (kept the last good data): Tarn Ember: boom")]
    got = W.problems(_db(tmp_path, runs, NOW - 600), NOW)
    assert got[0]["title"] == "WoWGold: kept the last good data" and "boom" in got[0]["text"]


def test_said_once_repeated_after_12_h_and_back_to_normal_once():
    p = [{"key": "stopped", "title": "WoWGold pipeline stopped", "text": "x"}]
    say, st = W.decide(p, {}, NOW)
    assert [s["key"] for s in say] == ["stopped"]
    say, st = W.decide(p, st, NOW + 3600)
    assert say == []
    say, st = W.decide(p, st, NOW + 13 * 3600)
    assert [s["key"] for s in say] == ["stopped"]
    say, st = W.decide([], st, NOW + 14 * 3600)
    assert [s["key"] for s in say] == ["ok"]
    say, st = W.decide([], st, NOW + 15 * 3600)
    assert say == []


def test_a_stale_price_feed_is_said_and_a_silent_server_isnt():
    # 2026-11-26: the VPS's hourly pull (goldfang-prices) stopping would leave the feed going stale with nobody told
    from wowgold import watchdog as W
    ok = lambda url: {"ok": True, "prices_age": {"us": 1800}}
    assert W.feed_problems("https://x", get=ok) == []
    old = lambda url: {"ok": True, "prices_age": {"us": 4 * 3600}}
    assert W.feed_problems("https://x", get=old)[0]["title"] == "WoWGold: the price feed is stale"
    none = lambda url: {"ok": True, "prices_age": {}}
    assert W.feed_problems("https://x", get=none)[0]["title"] == "WoWGold: no price feed"

    def down(url):
        raise OSError("no answer")
    assert W.feed_problems("https://x", get=down) is None        # (not "back to normal" either: 2026-11-26 review)


def test_each_watched_regions_feed_is_checked_on_its_own():
    # 2026-11-28: the EU feed too (wowgold.toml prices.watch_feed = ["us", "eu"])
    from wowgold import watchdog as W
    both = lambda url: {"ok": True, "prices_age": {"us": 1800, "eu": 5 * 3600}}
    got = W.feed_problems("https://x", ["us", "eu"], get=both)
    assert [(p["key"], p["title"]) for p in got] == [("feed:eu", "WoWGold: the EU price feed is stale")]
    only_us = lambda url: {"ok": True, "prices_age": {"us": 1800}}
    assert W.feed_problems("https://x", ["us", "eu"], get=only_us)[0]["title"] == "WoWGold: no EU price feed"
    assert W.feed_problems("https://x", "us", get=only_us) == []


def test_the_companion_is_watched_when_it_has_stopped_updating(tmp_path):
    # 2026-11-29, the owner chose the Companion over the toolkit's pipeline task: the watchdog says when it's stopped
    (tmp_path / "work").mkdir()
    now = 1_800_000_000
    assert W.companion_problems(tmp_path, now)[0]["key"] == "stopped"                  # never ran
    (tmp_path / "work" / "companion-run.json").write_text(json.dumps({"t": now - 3600, "ok": True}), encoding="utf-8")
    assert W.companion_problems(tmp_path, now) == []                                    # an hour ago: fine
    (tmp_path / "work" / "companion-run.json").write_text(json.dumps({"t": now - 4 * 3600, "ok": True}), encoding="utf-8")
    p = W.companion_problems(tmp_path, now)
    assert p[0]["title"] == "Goldfang Companion isn't updating" and "No update since" in p[0]["text"]
