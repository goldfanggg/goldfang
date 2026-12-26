"""Guards for companion and pipeline lines a mutation run could break without any other test noticing."""
import os
import socket
import sys
import time

import pandas as pd
import pytest

from wowgold import advisor as V
from wowgold import analytics as A
from wowgold import companion as C
from wowgold import opportunities as O
from wowgold import pipeline, profplan as P, settingsfile, skillup
from wowgold.db import connect
from tests.test_analytics import BRACERS, T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import TIN, _commodity_ah


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("a test reached for the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))


# ---------------------------------------------------------------- the companion

@pytest.mark.parametrize("choice, on, parts", [
    ("levelling", True, {"prices": False, "sales": False, "levelling": True, "loot": False, "errors": True}),
    ("all", True, {"prices": True, "sales": True, "levelling": True, "loot": True, "errors": True}),
    ("none", False, {}),
])
def test_each_share_choice_turns_on_exactly_its_own_kinds(tmp_path, choice, on, parts):
    assert C.SHARE_CHOICES[choice] == {"enabled": on, **parts}
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": choice, "t": 1000}}) == choice
    share = C.read_settings(tmp_path)["share"]
    assert share["enabled"] is on
    assert {k: share[k] for k in parts} == parts


def test_a_blocked_update_stops_retrying_after_three_tries(tmp_path, monkeypatch):
    from wowgold import updater as UP
    downloads = []
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(UP, "check_track", lambda *a, **k: {"version": "99.0.0", "sha256": "x"})
    monkeypatch.setattr(UP, "download", lambda m, folder: downloads.append(m["version"]) or tmp_path / "setup.exe")

    def blocked(*a, **k):
        raise OSError("blocked")
    monkeypatch.setattr(UP, "install", blocked)
    monkeypatch.setattr(C, "release_instance", lambda: None)
    monkeypatch.setattr(C, "single_instance", lambda: True)
    tray = C.Tray(tmp_path)
    monkeypatch.setattr(tray, "notify", lambda *a: None)
    monkeypatch.setattr(tray, "quit", lambda *a, **k: None)
    for _ in range(5):
        tray.maybe_update()
    assert len(downloads) == 3 and UP.load_state(tmp_path)["fails"] == 3


def _old_saved_file(tmp_path):
    """a database whose only copy of Goldfang.lua is months old"""
    db = tmp_path / pipeline.load_config(tmp_path)["db_path"]
    db.parent.mkdir(parents=True, exist_ok=True)
    c = connect(db)
    c.execute("INSERT INTO runs(run_id, started_at, status) VALUES (1, 0, 'ok')")
    copy = tmp_path / pipeline.load_config(tmp_path)["raw_dir"] / "20260101-120000" / "forever" / "Goldfang.lua"
    copy.parent.mkdir(parents=True)
    copy.write_text("GoldfangDB = {}")
    c.execute("INSERT INTO source_files VALUES (1, 'Goldfang.lua', 'x', ?, 0, 1, 'h')", (str(copy),))
    c.commit()
    c.close()
    return copy


def test_freeing_space_keeps_the_only_copy_in_use(tmp_path):
    copy = _old_saved_file(tmp_path)
    gone = copy.parents[2] / "20260102-120000"
    gone.mkdir()
    C.free_up(tmp_path)
    assert copy.exists() and not gone.exists()


def test_the_runs_prune_step_keeps_the_copy_in_use_and_api_data_at_most_30_days(tmp_path, monkeypatch):
    from wowgold import addon, share
    settingsfile.write(tmp_path, f"install_dir = '{tmp_path / 'no-game'}'\nkeep_api_raw_days = 90\n[api]\nhouse_id = 114\n")
    monkeypatch.setattr(addon, "write_status", lambda *a, **k: None)
    monkeypatch.setattr(share, "sharing_off", lambda *a, **k: None)
    for name in ("USE_TSM", "FEED", "FEED_AT", "FEED_USED", "FEED_REGION", "FEED_HIST", "FEED_LOCKOUT", "FEED_VARS"):
        monkeypatch.setattr(A, name, getattr(A, name))
    copy = _old_saved_file(tmp_path)
    dump = tmp_path / pipeline.load_config(tmp_path)["api_raw_dir"] / "house114_old.json.gz"
    dump.parent.mkdir(parents=True, exist_ok=True)
    dump.write_bytes(b"x")
    os.utime(dump, (time.time() - 45 * 86400,) * 2)
    assert pipeline.main(["--steps", "prune", "--no-api"]) == 0
    assert copy.exists()
    assert not dump.exists()


def test_only_our_own_plain_https_links_are_opened(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(os, "startfile", opened.append, raising=False)
    api = C.Api(tmp_path, C.Tray(tmp_path))
    for url in ("http://goldfang.gg/x", "https://goldfang.gg@evil.example", "https://evil@goldfang.gg/",
                "https://:pw@goldfang.gg/", "https://goldfang.gg.evil.example/", "https://goldfang.gg/privacy.html"):
        api.open_link(url)
    assert opened == ["https://goldfang.gg/privacy.html"]


def test_an_empty_settings_file_never_replaces_the_good_backup(tmp_path):
    settingsfile.write(tmp_path, "a = 1\n")
    settingsfile.write(tmp_path, "a = 2\n")
    (tmp_path / settingsfile.NAME).write_bytes(b"")          # (cut short by a full disk)
    settingsfile.write(tmp_path, "a = 3\n")
    assert (tmp_path / (settingsfile.NAME + ".bak")).read_text() == "a = 1\n"


# ---------------------------------------------------------------- flips

def test_a_flip_never_buys_past_its_share_of_a_days_sales(con):  # noqa: F811
    _commodity_ah(con, [(6, 100), (6, 150), (30, 290)])     # 100 sold a day: 10 at most, so not both cheap lots
    assert [f["qty"] for f in O.flips(con, None, 0.2)["list"]] == [6]


def test_a_hold_flip_counts_the_ahs_cut(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(O, "price_trends", lambda con: {TIN: (0.0, 0.0)})
    _commodity_ah(con, [(5, 210), (5, 211), (100, 212)])    # sells at 300, 285 after the cut
    (h,) = O.flips(con, None, 0.2)["hold"]
    assert h["profit"] == h["qty"] * 285 - h["cost"]
    con.execute("UPDATE ah_last_listings SET unit_price = unit_price + 15")   # 225: 30% under 300, not under 285
    assert O.flips(con, None, 0.2)["hold"] == []


def test_a_sale_before_a_purchase_isnt_that_flips(con):  # noqa: F811
    now = int(time.time())
    con.executemany("INSERT INTO addon_purchases VALUES ('Tarn', ?, ?, 5, 100, 'flip', NULL)",
                    [(now - 3000, TIN), (now - 1000, TIN)])
    con.execute("INSERT INTO addon_outcomes VALUES ('Tarn', 'k', ?, ?, 8, 'sold', 1600)", (now - 2000, TIN))
    r = O.flip_results(con, None, 0.2)
    assert (r["sold"], r["unsold"]) == (5, 5)


# ---------------------------------------------------------------- the goal, plans and profits

def test_thin_and_unpriced_items_dont_count_toward_the_goal(monkeypatch):
    monkeypatch.setattr(A, "gold_history", lambda con: pd.DataFrame([{"ts": 1, "character": "Tarn", "copper": 100}]))
    monkeypatch.setattr(A, "inventory_value", lambda con: pd.DataFrame([
        {"character": "Tarn", "location": "bags", "item_id": i, "quantity": 1, "value": v}
        for i, v in ((1, 1000.0), (2, 20000.0), (3, 300000.0))]))
    monkeypatch.setattr(A, "current_prices", lambda con: pd.DataFrame(
        [{"item_id": 1, "thin_market": False}, {"item_id": 2, "thin_market": True}]))
    assert V.net_worth(None)["total"] == pytest.approx(100 + 950)


def test_your_own_stocks_worth_has_the_cut_taken_off(monkeypatch):
    lines = {v: k for k, v in skillup.SKILL_LINES.items()}
    BAR, SWORD, ORE, SBAR = 1, 10, 2775, 2842
    R = {101: {"skill_line": lines["Blacksmithing"], "reagents": [(BAR, 2), (SBAR, 1)], "output": (SWORD, 1)},
         201: {"skill_line": lines["Mining"], "reagents": [(ORE, 1)], "output": (SBAR, 1)}}
    T = {"Thresholds": {101: [30, 90, 100, 110]}, "TrainerFees": {},
         "TrainerRanks": {lines["Blacksmithing"]: [[150, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 50}))
    monkeypatch.setattr(A, "current_prices", lambda con: pd.DataFrame(
        [{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": 500.0, "name": str(i)}
         for i, p in ((BAR, 100.0), (SWORD, 260.0), (ORE, 600.0), (SBAR, 537.0))]))
    chars = {"Tarn": {"Blacksmithing": {"rank": 100, "max": 150, "spells": [101]},
                      "Mining": {"rank": 131, "max": 150, "spells": [201]}}}
    plan = P.plan(None, None, chars, "Tarn", "Blacksmithing", level=30, target=125, stock={ORE: 11})
    own = next(m for m in plan["milestones"][0]["mats"] if m["item"] == SBAR)["own"]
    assert own["n"] > 0 and own["value"] == int(round(own["n"] * 600 * 0.95))


def test_lost_deposits_count_expired_and_cancelled_auctions(con, addons):  # noqa: F811
    con.execute("INSERT INTO tsm_cancelled VALUES ('Normal','i:2853',1,2,'Tarn Ember',?,0,1)", (T0 + 100,))
    df = A.realized_profit(con, addons, deposit_rate=0.5)
    assert list(df[df["item_id"] == BRACERS]["est_lost_deposits_item"]) == [pytest.approx((3 + 2) * 40 * 0.5)]
    assert list(df[df["item_id"] != BRACERS]["est_lost_deposits_item"]) == [0] * (len(df) - 1)


def test_the_edges_of_the_flip_rules(con, monkeypatch):  # noqa: F811
    """the numbers a changed sign or rule slipped past (2026-12-22, one small error at a time put in on purpose)"""
    import pytest
    from tests.test_opportunities import TIN, _commodity_ah
    from wowgold import analytics as A, opportunities as O
    # what it's usually at: 5% under that just clears the margin, a copper more doesn't
    price = O._under_usual(1e9, 1050, 40)
    assert (price * (1 - A.AH_CUT) - 40) / (1 + O.FLIP_MIN_MARGIN) == pytest.approx(1000)
    assert O._under_usual(900, 1050, 40) == 900 and O._under_usual(900, None, 40) == 900
    # what it sells for: a region price of nothing is no price
    assert O._resale({"price": 500.0, "DBRegionSaleAvg": 0.0}) == 500.0
    assert O._resale({"price": 500.0, "DBRegionSaleAvg": 300.0}, realm=0) == 300.0
    # a hold flip: exactly 50 sold a day will do, and a price 5% down, not one further down
    _commodity_ah(con, [(5, 175), (30, 200)])   # (200 next: no strict flip)
    monkeypatch.setattr(O, "_spiked", lambda c: lambda i: False)

    def hold(drop, spd):
        con.execute("UPDATE apphelper_values SET value=? WHERE item=? AND source='DBRegionSoldPerDay'", (spd, f"i:{TIN}"))
        monkeypatch.setattr(O, "price_trends", lambda c: {TIN: (drop, 7)})
        return [(h["qty"], h["cost"]) for h in O.flips(con, None, 0.0)["hold"]]
    assert hold(O.HOLD_MAX_DROP, 50) == [(5, 875)]
    assert hold(O.HOLD_MAX_DROP - 0.001, 50) == [] and hold(0.0, 49.9) == []
    # a snipe's deposit is one unit's, at least the minimum, for the tries it takes: 0.9 sells, so a ninth of one
    monkeypatch.setattr(O, "_vendor_sell", lambda c, a: lambda i: 200)
    row = O.snipe_prices(con, None, 0.2)[TIN]
    assert row["d"] == 5   # (0.2 x 200 = 40, a ninth of it, rounded up)
    assert O.snipe_prices(con, None, 0.2, dep_min=900)[TIN]["d"] == 100


def _pipeline_home(tmp_path, monkeypatch):
    from wowgold import addon, share
    settingsfile.write(tmp_path, f"install_dir = '{tmp_path / 'no-game'}'\n[api]\nhouse_id = 114\n")
    monkeypatch.setattr(addon, "write_status", lambda *a, **k: None)
    monkeypatch.setattr(share, "sharing_off", lambda *a, **k: None)
    for name in ("USE_TSM", "FEED", "FEED_AT", "FEED_USED", "FEED_REGION", "FEED_HIST", "FEED_LOCKOUT", "FEED_VARS", "HOUSE_SIDE"):
        monkeypatch.setattr(A, name, getattr(A, name))
    return connect(tmp_path / pipeline.load_config(tmp_path)["db_path"])


def test_the_prune_step_keeps_only_the_newest_price_block_of_each_kind(tmp_path, monkeypatch):
    """2026-12-22, the product review: each download of another program's price data added all of it again, for good"""
    con = _pipeline_home(tmp_path, monkeypatch)
    for block, tag, realm in ((1, "R", "a"), (2, "R", "a"), (3, "S", "a"), (4, "R", "b")):
        con.execute("INSERT INTO apphelper_blocks(block_id, tag, realm, download_time, n_rows, run_id) VALUES (?,?,?,?,1,1)", (block, tag, realm, block))
        con.execute("INSERT INTO apphelper_values VALUES (?, 'i:1', 'x', 5)", (block,))
    con.commit()
    assert pipeline.main(["--steps", "prune", "--no-api"]) == 0
    assert [b for (b,) in con.execute("SELECT block_id FROM apphelper_values ORDER BY block_id")] == [2, 3, 4]


def test_a_step_that_fails_leaves_nothing_half_written(tmp_path, monkeypatch):
    """2026-12-22, the product review: an auction snapshot was kept without its prices, and read as the current one"""
    con = _pipeline_home(tmp_path, monkeypatch)

    def half(c, *a, **k):
        c.execute("INSERT INTO apphelper_blocks(block_id, tag, realm, download_time, n_rows, run_id) VALUES (9, 'R', 'a', 9, 1, 1)")
        raise ValueError("cut short")
    monkeypatch.setattr(pipeline, "newest_copies", half)
    with pytest.raises(ValueError):
        pipeline.main(["--steps", "prune", "--no-api"])
    assert con.execute("SELECT COUNT(*) FROM apphelper_blocks").fetchone()[0] == 0
    assert "error: ValueError" in con.execute("SELECT status FROM runs ORDER BY run_id DESC LIMIT 1").fetchone()[0]
