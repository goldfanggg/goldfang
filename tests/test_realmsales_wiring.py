"""The realm sold-per-day estimate (wowgold.realmsales) wired into the planner (2026-11-22, the owner: "use it alongside
the region numbers, not instead of them"): kept hour by hour as the snapshots arrive, filled once from the raw dumps,
used alongside region sold/day for busy items, a "mostly expires on your realm" warning, and the fallback with no
region figure."""
import email.utils
import json

import pandas as pd
import pytest

from wowgold import analytics as A
from wowgold import addon as W
from wowgold import bnet
from wowgold import opportunities as O
from wowgold import realmsales as R
from wowgold.db import connect
from tests.test_opportunities import strip

H = 3600
T = 1_800_000_000
ORE, TIN, SWORD = 2770, 2771, 15248


class FakeClient:
    """Serves queued auction dumps: one {items, commodities} pair per snapshot_house call, with its Last-Modified."""

    def __init__(self):
        self.queue = []

    def push(self, ts, items=(), commodities=()):
        self.queue.append((ts, {"items": list(items), "commodities": list(commodities)}))

    def get(self, path, namespace):
        ts, dumps = self.queue[0]
        kind = "commodities" if path.endswith("/commodities") else "items"
        if kind == "commodities":
            self.queue.pop(0)
        return 200, json.dumps({"auctions": dumps[kind]}).encode(), {"Last-Modified": email.utils.formatdate(ts, usegmt=True)}


def ore(aid, qty, unit, tl):
    return {"id": aid, "item": {"id": ORE}, "quantity": qty, "unit_price": unit, "time_left": tl}


def sword(aid, buyout, tl, bonus=None):
    item = {"id": SWORD}
    if bonus:
        item["bonus_lists"] = bonus
    return {"id": aid, "item": item, "quantity": 1, "buyout": buyout, "time_left": tl}


# another item's listing that stays up: an answer with nothing in it isn't taken as a snapshot (bnet.doubt)
LEFT = {"id": 99, "item": {"id": TIN}, "quantity": 1, "unit_price": 500, "time_left": "VERY_LONG"}


def run(con, client, raw, n):
    for _ in range(n):
        bnet.snapshot_house(con, client, 1, raw)
    con.commit()


def fates(con, item):
    return [tuple(round(v, 3) for v in r) for r in con.execute(
        "SELECT f.sold_quantity, f.sold_auctions, f.cancelled_quantity, f.expired_quantity, f.expired_auctions "
        "FROM ah_item_fates f JOIN ah_snapshots s USING(snapshot_id) WHERE f.item_id=? ORDER BY s.last_modified", (item,))]


def test_each_snapshot_splits_what_vanished_into_sold_cancelled_and_ran_out(tmp_path):
    """bnet.snapshot_house classifies each new snapshot against the last one as it arrives: a SHORT listing gone an
    hour later ran out, a LONG one gone with nothing cheaper left behind was bought, a dearer one gone while a cheaper
    one sat there all hour was cancelled. The old gone_* columns are still written as before."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    c.push(T, commodities=[ore(1, 5, 100, "SHORT"), ore(2, 4, 110, "LONG"), ore(3, 3, 120, "LONG"), ore(4, 9, 150, "LONG")])
    c.push(T + H, commodities=[ore(3, 3, 120, "LONG")])
    run(con, c, tmp_path / "raw", 2)
    # 2 (4 @ 110) was bought; 4 (9 @ 150) went while 3 (120) sat there: cancelled; 1 was SHORT: ran out
    assert fates(con, ORE) == [(4, 1, 9, 5, 1)]
    assert con.execute("SELECT prev_modified FROM ah_fate_snapshots f JOIN ah_snapshots s USING(snapshot_id) "
                       "WHERE s.kind='commodities'").fetchall() == [(T,)]
    old = con.execute("SELECT gone_auctions, gone_quantity, gone_not_short_quantity FROM ah_item_stats s "
                      "JOIN ah_snapshots sn USING(snapshot_id) WHERE sn.last_modified=? AND item_id=?", (T + H, ORE)).fetchone()
    assert old == (3, 18, 13)


def test_the_expiry_bounds_carry_from_hour_to_hour(tmp_path):
    """A listing seen LONG and then MEDIUM had over an hour left when it showed MEDIUM, so gone the hour after that it
    was bought, not ran out: the bounds narrowed by the hours before are kept between runs (ah_last_bounds), as the
    replay over the raw dumps keeps them, and both give the same counts."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    keep = ore(9, 1, 100, "LONG")
    c.push(T, commodities=[ore(1, 1, 100, "LONG"), ore(2, 1, 100, "MEDIUM"), keep],
           items=[sword(7, 900, "LONG", [12725]), sword(8, 500, "LONG", [12730])])
    c.push(T + H, commodities=[ore(1, 1, 100, "MEDIUM"), ore(2, 1, 100, "MEDIUM"), keep],
           items=[sword(7, 900, "LONG", [12725]), sword(8, 500, "LONG", [12730])])
    c.push(T + 2 * H, commodities=[keep], items=[sword(8, 500, "LONG", [12730])])
    run(con, c, tmp_path / "raw", 3)
    lo, hi = con.execute("SELECT exp_lo, exp_hi FROM ah_last_bounds WHERE auction_id=9").fetchone()
    assert (lo, hi) == (T + 2 * H + 2 * H, T + 12 * H)        # LONG at T and T+H and T+2H: 2-12 h from the newest
    sold = fates(con, ORE)[-1]
    edge = R.SLACK / H
    assert sold[0] == pytest.approx(1 - edge, abs=1e-3) and sold[3] == pytest.approx(1 + edge, abs=1e-3)
    # the sword of another variant (bonus list) than the cheaper one left was bought, not cancelled
    assert fates(con, SWORD)[-1][:3] == (1, 1, 0)
    live = R.sold_per_day(R.from_fates(con), min_block_hours=1)
    replay = R.sold_per_day(R.replay_raw(tmp_path / "raw"), min_block_hours=1)
    assert {i: round(e.sold_per_day, 6) for i, e in live.items()} == {i: round(e.sold_per_day, 6) for i, e in replay.items()}


def test_listings_kept_before_the_bounds_still_classify(tmp_path):
    """The first hour after this was added: ah_last_listings has no bounds yet, so each gets its time_left bucket's at
    the last snapshot, as a first snapshot would."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    c.push(T, commodities=[ore(1, 5, 100, "SHORT"), ore(2, 4, 110, "LONG")])
    c.push(T + H, commodities=[LEFT])
    run(con, c, tmp_path / "raw", 1)
    con.execute("DELETE FROM ah_last_bounds")
    run(con, c, tmp_path / "raw", 1)
    assert fates(con, ORE) == [(4, 1, 0, 5, 1)]


def test_after_a_gap_nothing_is_classified_but_the_bounds_restart(tmp_path):
    """After the PC was off the diff covers many hours: those aren't counted as watched (no ah_fate_snapshots row)."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    c.push(T, commodities=[ore(1, 5, 100, "LONG")])
    c.push(T + 5 * H, commodities=[ore(2, 5, 100, "LONG")])
    run(con, c, tmp_path / "raw", 2)
    assert con.execute("SELECT COUNT(*) FROM ah_fate_snapshots").fetchone() == (0,)
    assert con.execute("SELECT auction_id FROM ah_last_bounds").fetchall() == [(2,)]
    assert R.per_item(con) == {}


def test_backfill_fills_the_history_once_and_can_run_again(tmp_path):
    """The raw dumps the pipeline keeps replay into the same tables (python -m wowgold.realmsales backfill; the pipeline
    runs it itself while nothing is classified yet), so the estimate doesn't start from zero. Running it again changes
    nothing, and the live diff carries on from the bounds it leaves."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    c.push(T, commodities=[ore(1, 5, 100, "SHORT"), ore(2, 4, 110, "LONG"), ore(3, 2, 130, "LONG")])
    c.push(T + H, commodities=[ore(3, 2, 130, "LONG")])
    c.push(T + 2 * H, commodities=[LEFT])
    run(con, c, tmp_path / "raw", 2)
    live = fates(con, ORE)
    for t in ("ah_item_fates", "ah_fate_snapshots", "ah_last_bounds"):
        con.execute(f"DELETE FROM {t}")
    assert R.needs_backfill(con, 114)
    res = R.backfill(con, tmp_path / "raw", 114)
    assert res["stored"] == 2 and sorted(res["bounds"]) == ["commodities", "items"]     # one hour, both kinds
    assert fates(con, ORE) == live and not R.needs_backfill(con, 114)
    R.backfill(con, tmp_path / "raw", 114)
    assert fates(con, ORE) == live
    run(con, c, tmp_path / "raw", 1)                          # the next live hour, from the bounds the backfill left
    assert fates(con, ORE)[-1] == (2, 1, 0, 0, 0)


def test_the_api_ttl_prune_takes_the_realm_sales_with_the_snapshots(tmp_path):
    """Battle.net API terms: nothing older than 30 days. The fates go with their snapshots."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    c.push(T, commodities=[ore(2, 4, 110, "LONG")])
    c.push(T + H, commodities=[LEFT])
    run(con, c, tmp_path / "raw", 2)
    assert con.execute("SELECT COUNT(*) FROM ah_item_fates").fetchone()[0] > 0
    con.execute("UPDATE ah_snapshots SET fetched_at = 0")
    bnet.prune_api_data(con)
    for t in ("ah_item_fates", "ah_fate_snapshots", "ah_last_bounds"):
        assert con.execute(f"SELECT COUNT(*) FROM {t}").fetchone() == (0,), t


# ----------------------------------------------------------------------------- the planner


def test_current_prices_carries_the_realm_figures_and_sees_each_new_hour(tmp_path):
    """current_prices merges per_item's figures (realm_sold_per_day, realm_spd_conf); a run reads prices many times,
    so they're kept until another snapshot is classified, and then read again."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    stock = [ore(100 + i, 1, 100, "LONG") for i in range(20)]
    for h in range(9):                                        # one LONG unit bought each hour
        c.push(T + h * H, commodities=stock[h:])
    run(con, c, tmp_path / "raw", 8)
    first = A.current_prices(con).set_index("item_id")
    assert first.at[ORE, "realm_sold_per_day"] == pytest.approx(24) and first.at[ORE, "realm_spd_conf"] > 0
    assert first.at[ORE, "plan_sold_per_day"] != first.at[ORE, "plan_sold_per_day"]     # no region figure, not confident
    run(con, c, tmp_path / "raw", 1)
    again = A.current_prices(con).set_index("item_id")
    assert again.at[ORE, "realm_spd_conf"] > first.at[ORE, "realm_spd_conf"]


def realm(rows):
    """realm_sales' frame from (item, sold/day, confidence, ran out/day, fates confidence)."""
    return pd.DataFrame(rows, columns=["item_id", "realm_sold_per_day", "realm_spd_conf", "realm_expired_per_day", "realm_seen_conf"])


def test_busy_items_go_by_region_and_realm_together():
    """100+ a day region-wide and a confident realm figure: the plan goes by the mean of region's and the realm's on
    region's scale (/ REALM_REGION_RATIO), at most REALM_MAX_LIFT x region's (some cancel-and-repost reads as a sale).
    Quieter items, or a realm figure with little behind it, go by region's alone. DBRegionSoldPerDay isn't touched."""
    df = pd.DataFrame({"item_id": [1, 2, 3, 4, 5], "DBRegionSoldPerDay": [200.0, 200.0, 50.0, 200.0, 200.0]})
    k = A.REALM_REGION_RATIO     # too few busy items to measure it: the fallback
    rs = realm([(1, 100 * k, 0.9, 10, 1), (2, 10 * k, 0.9, 10, 1), (3, 100 * k, 1.0, 0, 1), (4, 10 * k, 0.5, 0, 1), (5, 1000 * k, 1.0, 0, 1)])
    out = A.with_realm_sales(df, df["DBRegionSoldPerDay"], rs).set_index("item_id")
    assert out.attrs["realm_region_ratio"] == k
    assert out.at[1, "plan_sold_per_day"] == pytest.approx((200 + 100) / 2)
    assert out.at[2, "plan_sold_per_day"] == pytest.approx((200 + 10) / 2)
    assert out.at[3, "plan_sold_per_day"] == 50 and out.at[4, "plan_sold_per_day"] == 200
    assert out.at[5, "plan_sold_per_day"] == pytest.approx(200 * A.REALM_MAX_LIFT)
    assert list(out["DBRegionSoldPerDay"]) == [200, 200, 50, 200, 200]


def test_with_no_region_figure_the_confident_realm_one_stands_in():
    """An item with no region data (not in TSM's, or no TSM) goes by the realm figure on region's scale when it's
    confident; otherwise by what it had (Goldfang's own estimate without TSM)."""
    df = pd.DataFrame({"item_id": [1, 2], "DBRegionSoldPerDay": [float("nan"), 3.0]})
    region = pd.Series([float("nan"), float("nan")])
    k = A.REALM_REGION_RATIO
    out = A.with_realm_sales(df, region, realm([(1, 10 * k, 0.8, 0, 1), (2, 10 * k, 0.5, 0, 1)])).set_index("item_id")
    assert out.at[1, "plan_sold_per_day"] == pytest.approx(10) and out.at[2, "plan_sold_per_day"] == 3


def test_mostly_expires_when_the_realm_sells_far_less_than_region_predicts():
    """Region predicts REALM_REGION_RATIO x its sales here; under EXPIRES_SHARE of that, with more running out unsold
    than selling, it mostly expires on your realm (Hops on house 114: 189 a day region-wide, under 1 sold here and 300
    ran out). Not for an item that just isn't listed much here (little runs out), nor under EXPIRES_MIN_SPD a day
    region-wide (the realm figure is weak there), nor without the fates known well."""
    df = pd.DataFrame({"item_id": [1, 2, 3, 4, 5, 6], "DBRegionSoldPerDay": [189.0, 189.0, 10.0, 189.0, 189.0, 189.0]})
    rs = realm([(1, 0.4, 0.57, 300, 1), (2, 64.0, 0.7, 8, 1), (3, 0.0, 0.5, 50, 1), (4, 0.4, 0.5, 300, 0.5),
                (5, 1000.0, 1.0, 1500, 1)])
    out = A.with_realm_sales(df, df["DBRegionSoldPerDay"], rs).set_index("item_id")
    assert out["mostly_expires"].to_dict() == {1: True, 2: False, 3: False, 4: False, 5: False, 6: False}


def test_the_ratio_is_measured_from_the_busy_items():
    """The owner (2026-11-22): "use the measured value": with REALM_RATIO_MIN_ITEMS+ busy items with a confident realm
    figure, realm / region is their median (a few far off, like ammo at 25x, don't move it); fewer, the fallback; a
    broken one is clipped to REALM_RATIO_RANGE. Quiet or unconfident items don't count."""
    n = A.REALM_RATIO_MIN_ITEMS
    ids = list(range(1, n + 3))
    df = pd.DataFrame({"item_id": ids, "DBRegionSoldPerDay": [200.0] * n + [200.0, 50.0]})
    rows = [(i, 200.0 * (9 if i % 2 else 11), 0.9, 0, 1) for i in ids[:n - 1]] + [(n, 200.0 * 25, 0.9, 0, 1)]
    rows += [(n + 1, 200.0 * 2, 0.5, 0, 1), (n + 2, 50.0 * 2, 1.0, 0, 1)]
    out = A.with_realm_sales(df, df["DBRegionSoldPerDay"], realm(rows))
    assert n == 50 and out.attrs["realm_region_ratio"] == pytest.approx(10)      # 25 at 9x, 24 at 11x, one at 25x
    assert out.set_index("item_id").at[1, "plan_sold_per_day"] == pytest.approx((200 + 1800 / 10) / 2)
    few = A.with_realm_sales(df.head(n - 1), df["DBRegionSoldPerDay"].head(n - 1), realm(rows[:n - 1]))
    assert few.attrs["realm_region_ratio"] == A.REALM_REGION_RATIO
    assert A.measured_ratio(pd.Series([1.0] * n), pd.Series([100.0] * n)) == A.REALM_RATIO_RANGE[0]


def test_flips_and_snipe_go_by_the_plans_figure_and_skip_what_mostly_expires():
    """Snipe and flips buy to resell: an item that mostly runs out unsold here would sit, so it's left out; how much
    to buy (a share of a day's sales) follows the plan's sales a day."""
    p = pd.DataFrame({"item_id": [1, 2], "price": [1000.0, 1000.0], "DBRegionSaleAvg": [1000.0, 1000.0],
                      "DBRegionSoldPerDay": [200.0, 200.0], "plan_sold_per_day": [150.0, 200.0], "DBRegionSaleRate": [0.5, 0.5],
                      "thin_market": [False, False], "oversupplied": [False, False], "mostly_expires": [False, True]})
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.executescript("CREATE TABLE ah_last_listings (house_id, kind, auction_id, item_id, quantity, unit_price, time_left);"
                      "CREATE TABLE items (item_id, sell_price, status); CREATE TABLE ah_snapshots (snapshot_id, house_id, "
                      "kind, last_modified); CREATE TABLE ah_item_stats (snapshot_id, item_id, market_unit, min_unit);")
    s = O.snipe_prices(con, None, 0.2, p)
    assert list(s) == [1] and s[1]["c"] == int(150 * O.FLIP_DAYS_OF_SALES)


def test_the_warning_reaches_the_tooltip_in_plain_words():
    """Prices.lua carries it for every priced item (an 8th field, 1 or empty) and Data.lua's items as xp = 1; the
    tooltip says so in plain words."""
    lupa = pytest.importorskip("lupa.lua51")  # noqa: F841
    from tests.test_addon_lua import load_addon
    prices = pd.DataFrame([{"item_id": 1274, "price": 40.0, "DBRegionSoldPerDay": 188.8, "listed_qty": 48.0, "mostly_expires": True},
                           {"item_id": 2589, "price": 10.0, "DBRegionSoldPerDay": 9000.0, "mostly_expires": False}])
    text = W.render_prices_lua(prices, {})
    assert "1274=40,,,189,48,,,1" in text and "2589=10,,,9000\\n" in text
    data = W.render_data_lua({"generated": 1, "items": {732: {"p": 30, "s": 84.1, "xp": 1}, 2592: {"p": 50, "s": 9935.5}},
                              "names": {}, "plan": {}})
    L, ns = load_addon(data)
    L.eval("loadstring")(text, "@Prices.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    for item in (1274, 732):
        lines = [strip(l[1]) for l in ns.TooltipLines(item).values()]
        assert "Mostly expires unsold on your realm" in lines, item
    for item in (2589, 2592):
        assert "Mostly expires unsold on your realm" not in [strip(l[1]) for l in ns.TooltipLines(item).values()]


def test_an_auction_listed_twice_in_one_snapshot_is_kept_once(tmp_path):
    """The API listed one auction twice in a snapshot (2026-11-22 and 11-25): the listings' unique key failed and the
    whole hourly run with it. The first is kept; the snapshot goes in."""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    c.push(T, commodities=[ore(1, 5, 100, "LONG"), ore(1, 5, 100, "LONG"), ore(2, 4, 110, "LONG")])
    run(con, c, tmp_path / "raw", 1)
    assert con.execute("SELECT COUNT(*) FROM ah_last_listings WHERE kind='commodities'").fetchone()[0] == 2
    assert con.execute("SELECT n_auctions, quantity FROM ah_item_stats WHERE item_id=?", (ORE,)).fetchone() == (2, 9)


def test_each_version_of_an_item_gets_its_own_price_once_seen_enough(tmp_path):
    """2026-12-19, the owner on two tooltips: "different versions are worth different prices". Each items snapshot keeps
    an item's listings by version (bnet.variant_stats: only items with two or more); the feed gives a version the median
    of its snapshots' prices once it's in VAR_SEEN of them, and an item its versions when two or more are priced"""
    from wowgold import pricefeed as PF
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    for k in range(3):
        swords = [sword(10 * k + 1, 1000 + 100 * k, "LONG", [12730]), sword(10 * k + 2, 9000, "LONG", [12719]),
                  sword(10 * k + 3, 8000, "LONG", [12719])]
        if k == 2:
            swords.append(sword(10 * k + 4, 50000, "LONG", [12745]))         # (seen once: no price of its own)
        c.push(T + k * H, items=swords + [{"id": 900 + k, "item": {"id": TIN}, "quantity": 1, "buyout": 70,
                                            "time_left": "LONG"}])
    run(con, c, tmp_path / "raw", 3)
    got = {(i, v): (n, mk) for i, v, n, mk in con.execute(
        "SELECT v.item_id, v.variant, v.n_auctions, v.market_unit FROM ah_variant_stats v JOIN ah_snapshots s USING(snapshot_id) "
        "WHERE s.last_modified=?", (T + 2 * H,))}
    assert got == {(SWORD, "12730"): (1, 1200), (SWORD, "12719"): (2, 8000), (SWORD, "12745"): (1, 50000)}   # (no tin: one version)
    vs = PF.house_variants(con, 114)
    assert vs == {SWORD: {"12730": [1100, 1, 3], "12719": [8000, 2, 3]}}
    feed = PF.build(con, [{"id": 114, "name": "Test"}], "us", now=T + 3 * H)
    assert PF.vars_for(feed, 114)[SWORD]["12719"] == {"market": 8000, "listed": 2, "seen": 3}
    assert PF.vars_for({"houses": {}}, 114) == {}
    assert bnet.prune_api_data(con, now=T + 400 * 86400)["snapshots"] == 6
    assert con.execute("SELECT COUNT(*) FROM ah_variant_stats").fetchone()[0] == 0


def listed(n, first=1):
    return [ore(i, 20, 100, "VERY_LONG") for i in range(first, first + n)]


def answers(tmp_path, *counts):
    """one commodities answer an hour, of so many listings (None: cut off on the way); the connection and the notes"""
    con = connect(tmp_path / "db.sqlite")
    c = FakeClient()
    notes = []
    for h, n in enumerate(counts):
        c.push(T + h * H, commodities=listed(n or 0))
        if n is None:
            real, c.get = c.get, lambda path, ns, real=c.get: (lambda s, b, hd: (s, b[:-9], hd))(*real(path, ns))
        notes.append(bnet.snapshot_house(con, c, 1, tmp_path / "raw")["commodities"])
        if n is None:
            c.get = real
        con.commit()
    return con, notes


def kept(con):
    return (con.execute("SELECT COUNT(*) FROM ah_snapshots WHERE kind='commodities'").fetchone()[0],
            con.execute("SELECT COUNT(*) FROM ah_last_listings WHERE kind='commodities'").fetchone()[0],
            con.execute("SELECT COALESCE(SUM(gone_quantity), 0) FROM ah_item_stats").fetchone()[0],
            con.execute("SELECT COALESCE(SUM(sold_quantity), 0) FROM ah_item_fates").fetchone()[0])


@pytest.mark.parametrize("bad", [0, 3, 24, None])
def test_an_empty_or_cut_short_answer_is_not_a_snapshot(tmp_path, bad):
    con, notes = answers(tmp_path, 50, 50, bad, 50)
    assert notes[2].startswith("skipped:")
    assert kept(con) == (3, 50, 0, 0)          # nothing "sold", and the hour isn't counted
    assert not (tmp_path / "raw" / f"house114_commodities_{T + 2 * H}.json.gz").exists()


def test_a_market_that_really_emptied_is_taken_after_a_few_answers_that_agree(tmp_path):
    con, notes = answers(tmp_path, 50, 5, 6, 4)
    assert [n.startswith("skipped") for n in notes] == [False, True, True, False]
    assert kept(con) == (2, 4, 0, 0)           # taken, and what went unseen isn't counted as sold


def test_short_answers_that_disagree_or_repeat_confirm_nothing(tmp_path):
    con, notes = answers(tmp_path, 100, 0, 40, 0, 40, 100)
    assert [n.startswith("skipped") for n in notes] == [False, True, True, True, True, False]
    assert kept(con)[:2] == (2, 100)
    c = FakeClient()                           # the same answer asked for again counts once
    for _ in range(4):
        c.push(T + 9 * H)
        assert bnet.snapshot_house(con, c, 1, tmp_path / "raw")["commodities"].startswith("skipped")
