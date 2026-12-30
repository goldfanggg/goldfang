"""The gold figures' review (2026-12-22, the product review): each worked out by hand first, then what the companion says."""
import time

import pandas as pd
import pytest

from tests.test_analytics import BAR, BRACERS, ORE, T0, addons, con  # noqa: F401
from wowgold import activity as Y
from wowgold import addon as W
from wowgold import advisor as V
from wowgold import analytics as A
from wowgold import opportunities as O
from wowgold import profplan as P
from wowgold import report as R
from wowgold import review as RV

TARN, FISH = "Tarn Ember", 6303
SMITH = {TARN: {"Blacksmithing": {"rank": 50, "max": 75, "spells": {2663}}}}


def _no_sales(con):  # noqa: F811
    for t in ("tsm_sales", "tsm_buys", "tsm_expired"):
        con.execute(f"DELETE FROM {t}")


def _trade(con, table, item, qty, price, t):  # noqa: F811
    con.execute(f"INSERT INTO {table} VALUES ('Normal', ?, ?, ?, ?, 'x', ?, ?, 'Auction', 0, 1)", (f"i:{item}", qty, qty, price, TARN, t))


@pytest.mark.parametrize("gap", [0, 600])
def test_an_hours_fishing_in_a_city_isnt_the_next_minutes_questing(con, monkeypatch, gap):  # noqa: F811
    """half an hour's questing, an hour's fishing while resting (no minutes logged), half an hour's questing: 1s a minute"""
    monkeypatch.setattr(Y, "item_values", lambda *a: {FISH: 500})
    monkeypatch.setattr(Y, "item_sources", lambda *a: {FISH: (500, True)})
    t0 = int(time.time()) - 6 * 3600
    for start in (t0, t0 + 5400 + gap):
        con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone) VALUES (?, ?, 60, 250, 100, 'The Barrens')",
                        [(TARN, start + 60 * i) for i in range(30)])
        con.executemany("INSERT INTO addon_quests VALUES (?, ?, ?, 1000, 500)", [(TARN, start + 600 * i, start + i) for i in range(3)])
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES (?, ?, 'fish', ?, 1)",
                    [(TARN, t0 + 1860 + 23 * i, FISH) for i in range(150)])
    # looted a minute into the questing: that minute's
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES (?, ?, 'mob', ?, 2)", (TARN, t0 + 90, FISH))
    con.commit()
    loot, got = 1000, Y.measured(con, TARN, None)   # (none of the 7g 50s of fish)
    assert got["questing"]["gph"] == pytest.approx(6000 + 1000 if gap else (5800 + 1000) / (58 / 60))
    assert sum(m["loot"] for m in got.values()) == loot
    assert sum(m["gold"] for m in RV._field(con, None, t0 - 60).values()) == 6000 + loot
    assert sum(s["ah"] for s in RV.spots(con, None, t0 - 60)) == loot


LOST = 0.2 * 5000 * 0.85 / 0.15   # the deposits lost before one bracers sells: 56s 67c


def _two_a_craft(monkeypatch, folder):
    """bracers made two at a time, 1g 50s each on the AH where 15% of auctions sell; the mats cost 1g 10c a craft"""
    T, recipes = A._skillup(folder)
    T = {**T, "ItemSellPrices": {BRACERS: 5000}}
    recipes = {**recipes, 2663: {**recipes[2663], "output": (BRACERS, 2)}}
    monkeypatch.setattr(A, "_skillup", lambda a: (T, recipes))
    prices = A.current_prices

    def slow(c):
        p = prices(c)
        it = p["item_id"] == BRACERS
        p.loc[it, ["price", "DBRegionSaleRate", "DBRegionSoldPerDay"]] = [15000.0, 0.15, 5.0]
        p.loc[it, "thin_market"] = False
        p.loc[p["item_id"] == BAR, "buy_price"] = 5000.0
        return p
    monkeypatch.setattr(A, "current_prices", slow)


def test_a_crafts_profit_has_the_lost_deposits_off(con, addons, monkeypatch):  # noqa: F811
    _two_a_craft(monkeypatch, addons)
    cm = A.crafting_margins(con, addons, SMITH).set_index("spell")
    assert cm.at[2663, "cost"] == 10010
    assert cm.at[2663, "profit"] == pytest.approx(2 * (15000 * 0.95 - LOST) - 10010)   # +71s 57c, not +1g 84s 90c
    assert cm.at[2663, "deposits_lost"] == pytest.approx(2 * LOST)
    # never under what a vendor pays for it: it would be sold there
    monkeypatch.setattr(A, "vendor_prices", lambda a, **k: ({2320: 10}, {BRACERS: 14000}))
    assert A.crafting_margins(con, addons, SMITH).set_index("spell").at[2663, "revenue_net"] == 2 * 14000
    # and the day-by-day history the "newly profitable" note goes by
    hist = A.crafting_margin_history(con, addons)
    assert hist[hist["spell"] == 2663]["profit"].tolist() == [pytest.approx(2 * 950 - 610)] * 4   # (never over the AH's)


def test_what_a_profession_earns_has_the_lost_deposits_off():
    r = {"item": BRACERS, "q": 2, "cost": 10010, "sale": 15000, "vendor": 5000, "lost": LOST, "th": [1, 20, 40, 60], "fee": [50, 1]}
    earn = P.earnings({2663: r}, {BRACERS: "Bracers"}, {BRACERS: 5.0})
    assert earn[0]["profit"] == int((2 * (15000 * 0.95 - LOST) - 10010) / 2)   # 35s 78c each, not 92s 45c
    assert P.COMPARE_CALC == 6   # (the rows kept from before are worked out again)
    # (one that returns under a fifth of its mats is no earner: "+31g 75s a week" beside "Skip: only 9% return". 2026-12-23)
    assert P.earnings({2663: {**r, "cost": 24000}}, {BRACERS: "Bracers"}, {BRACERS: 5.0}) == []


def test_each_is_an_items_profit_not_a_crafts():
    cm = pd.DataFrame([{"spell": 1, "name": "Tarn's Bracers", "profit": 18490.0, "margin": 1.8, "mine": True, "learnable_by": "", "output_qty": 2},
                       {"spell": 2, "name": "Rough Arrow", "profit": 40.0, "margin": 0.5, "mine": True, "learnable_by": "", "output_qty": 200}])
    assert [f.split("|r ")[1] for f in W.newly_profitable_flags(cm, {1, 2})] == ["Tarn's Bracers (+92s 45c each)"]   # (0.2c an arrow: no news)


def test_the_flip_way_is_one_off_gold_from_what_sells(con, monkeypatch):  # noqa: F811
    rows = [{"item": ORE, "qty": 3, "cost": 180, "profit": 105}, {"item": BAR, "qty": 2, "cost": 900, "profit": 100}]
    asked = []
    monkeypatch.setattr(O, "flips", lambda *a, **k: asked.append(1) or {"at": 1, "list": rows})
    o = V.opt_flips(con, 1000)
    assert (o.gold, o.capital, o.hours, o.gph) == (105, 180, None, None)   # (the bars don't fit what's left)
    assert V.opt_flips(con, 100).verdict == "not yet" and V.opt_flips(con, 100).capital == 180
    rows.clear()
    assert V.opt_flips(con, 1000) is None


def test_five_thousand_cheap_ore_are_not_five_thousand_sales(con):  # noqa: F811
    con.execute("INSERT INTO ah_snapshots VALUES (100, 114, 'commodities', ?, ?, 2, NULL, 1)", (T0 + 10 * 86400,) * 2)
    con.execute("INSERT INTO ah_item_stats VALUES (100, ?, 2, 60, 1000, 1000, 1000, 1000, NULL, NULL, NULL, NULL)", (ORE,))
    con.executemany("INSERT INTO ah_last_listings VALUES (114, 'commodities', ?, ?, ?, ?, 'LONG')", [(1, ORE, 5000, 600.0), (2, ORE, 50, 1000.0)])
    con.execute("INSERT INTO apphelper_blocks VALUES (50, 'AUCTIONDB_REGION_SALE', 'Forever-US', 1, 1, 1)")
    con.executemany("INSERT INTO apphelper_values VALUES (50, ?, ?, ?)",
                    [(f"i:{ORE}", "DBRegionSaleAvg", 1000.0), (f"i:{ORE}", "DBRegionSoldPerDay", 30.0)])
    o = V.opt_flips(con, 10_000_000)
    assert o is None or (o.capital <= 3 * 600 and o.gph is None)   # a tenth of a day's 30 sales


def test_a_canceled_auction_costs_a_flip_its_deposit(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(A, "vendor_sells", lambda c, a=None: {BRACERS: 5000})
    now = int(time.time())
    con.execute("INSERT INTO addon_purchases (character, t, item_id, qty, unit, source) VALUES (?, ?, ?, 1, 10000, 'flip')", (TARN, now - 9000, BRACERS))
    put = "INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES (?, ?, ?, ?, 1, ?, ?)"
    con.executemany(put, [(TARN, f"k{i}", now - 8000 + i, BRACERS, "cancelled", 0) for i in range(3)])
    con.execute(put, (TARN, "s", now - 100, BRACERS, "sold", 13300 + 1000))   # (its own deposit back with the takings)
    r = O.flip_results(con, None, 0.2, 100)
    assert r["profit"] == 13300 - 10000 - 3 * 1000 and r["expired"] == 0   # +3s, not +33s
    assert r["by"]["flip"]["profit"] == 300


def test_mats_you_bought_are_paid_for_once(con, addons):  # noqa: F811
    """10 ore bought, smelted and sold as bars, then 10 ore you mined sold"""
    _no_sales(con)
    _trade(con, "tsm_buys", ORE, 10, 100, T0)
    _trade(con, "tsm_sales", BAR, 10, 285, T0 + 100)
    _trade(con, "tsm_sales", ORE, 10, 95, T0 + 200)
    p = A.realized_profit(con, addons, {BAR}).set_index("item_id")
    assert p.at[ORE, "cost"] == 0 and p.at[ORE, "profit"] == 950   # (it read -50)
    assert p.at[BAR, "basis"] == "crafted" and p.at[BAR, "cost"] > 0
    # ore bought and sold on as ore is still charged
    con.execute("DELETE FROM tsm_sales")
    _trade(con, "tsm_sales", ORE, 10, 95, T0 + 200)
    assert A.realized_profit(con, addons, {BAR}).set_index("item_id").at[ORE, "profit"] == -50


def test_one_bought_and_twenty_looted_sold_together_is_one_resold(con):  # noqa: F811
    _no_sales(con)
    con.execute("INSERT INTO addon_purchases (character, t, item_id, qty, unit, source) VALUES (?, ?, ?, 1, 100, 'flip')", (TARN, T0, FISH))
    _trade(con, "tsm_buys", FISH, 1, 100, T0)
    _trade(con, "tsm_sales", FISH, 21, 150, T0 + 100)
    s = RV._sales(con, None, {}, T0 - 5)
    assert s["ah_resale"] == {"gold": 50.0, "n": 1, "takings": 150.0, "cost": 100.0}
    assert s["ah_other"] == {"gold": 3000.0, "n": 20}


def test_best_sellers_profit_has_the_weeks_lost_deposits_off(con, addons, monkeypatch):  # noqa: F811
    import datetime as dt
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    t = int(dt.datetime.combine(monday, dt.time(0, 1)).timestamp())
    _no_sales(con)
    monkeypatch.setattr(A, "vendor_sells", lambda c, a=None: {ORE: 500})
    _trade(con, "tsm_sales", ORE, 10, 950, t)
    for when in (t - 3 * 86400, t):   # (last week's isn't this week's)
        con.execute("INSERT INTO tsm_expired VALUES ('Normal', ?, 10, 10, ?, ?, 0, 1)", (f"i:{ORE}", TARN, when))
    page = R.build(con, addons, {}, monday)
    seller = page[page.index("Best sellers"):][:900]
    assert "95s 00c" in seller and "85s 00c" in seller   # 95s taken, 10 x 5s x 20% = 10s lost


def test_a_craft_is_weighed_at_its_usual_price(con, addons, monkeypatch):  # noqa: F811
    """2026-12-29, the owner made a breastplate listed high that day, and lost by it"""
    from wowgold import opportunities as O
    _two_a_craft(monkeypatch, addons)
    row = lambda: A.crafting_margins(con, addons, SMITH).set_index("spell").loc[2663]
    lost = lambda p: 2 * max(p * 0.95 - LOST, 5000) - 10010   # (never under what a vendor pays)
    for usual, want in (({}, 15000), ({BRACERS: 20000.0}, 15000), ({BRACERS: 9000.0}, 9000)):   # (never over today's)
        monkeypatch.setattr(O, "usual_prices", lambda c, u=usual: u)
        assert row()["profit"] == pytest.approx(lost(15000)) and row()["profit_usual"] == pytest.approx(lost(want))
    assert row()["profit_usual"] < 0 < row()["profit"]


def test_the_usual_price_is_the_last_weeks(monkeypatch):
    import pandas as pd
    from wowgold import opportunities as O
    hour = lambda h, p, i=1: (i, 1_000_000 + h * 3600, p)
    rows = [hour(h, 100) for h in range(0, 150, 10)] + [hour(h, 300) for h in range(150, 168, 6)] + [hour(160, 50, 2)]
    frame = pd.DataFrame(rows, columns=["item_id", "t", "market_unit"])
    monkeypatch.setattr(A, "cached", lambda k, c, d, build: build())
    monkeypatch.setattr(O, "_trend_rows", lambda c, d: (frame, int(frame["t"].max())))
    assert O.usual_prices(None) == {1: 100.0}                    # (one seen once has none)
    # no snapshots of your own: the price feed's changes, and never its pre-raid price
    monkeypatch.setattr(O, "_trend_rows", lambda c, d: (frame[:0], None))
    monkeypatch.setattr(A, "FEED", {1: [200], 2: [200], 3: [200]})
    monkeypatch.setattr(A, "FEED_HIST", {1: {"chg7": 1.0, "hrs7": 168, "chg2": 0.0, "chg3": 1.0, "base": 7},
                                         2: {"chg7": 1.0, "hrs7": 20}, 3: {"base": 7}})
    assert O.usual_prices(None) == {1: 150.0}                    # (200 now and 2 days ago, 100 before)
