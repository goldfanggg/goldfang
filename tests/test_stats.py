"""The Stats tab (wowgold.stats + Plan.lua statsItems), 2026-11-15: "there's a web based dashboard, can that be built in
game?" Also the session-end repair found while building it (Forever reads 0 gold during logout)."""
import pandas as pd

from wowgold import analytics as A
from wowgold import ingest
from wowgold import stats as S
from tests.test_alts_raid_review import boot, line, tab
from tests.test_analytics import T0, con  # noqa: F401

STATS = """
  stats = {
    gold = { series = { { t = 1794400000, c = 10000 }, { t = 1794450000, c = 35000 }, { t = 1794500000, c = 227500 } },
             chars = { { char = "Tarn Ember", c = 200000, t = 1794500000, src = "syndicator" }, { char = "Bank Ember", c = 27500, t = 1794499000 } } },
    inventory = { chars = { { char = "Tarn Ember", v = 107924, bags = 17152, bank = 43672, mail = 47100 } },
                  top = { { item = 2771, qty = 40, v = 12000 } } },
    selling = { items = { { item = 2771, sold = 251, exp = 3, can = 0, rate = 0.99, rev = 36564 },
                          { item = 2836, sold = 1, exp = 6, can = 3, rate = 0.1, rev = 300 } },
                hours = 6.5, sales = 19, span = 6.2 },
    movers = { up = { { item = 2771, now = 300, d1 = 0.05, d3 = 0.2, trend = 0.08, spd = 1760 } },
               down = { { item = 2836, now = 40, d1 = -0.1, d3 = -0.3, trend = -0.12, spd = 900 } } },
    margins = { { spell = 2663, item = 2851, prof = "Blacksmithing", cost = 1000, net = 1600, profit = 600, margin = 0.6, spd = 30,
                  mine = true, hist = { 300, -100, 600 } },
                { spell = 2664, item = 2852, prof = "Blacksmithing", cost = 900, net = 1000, profit = 100, margin = 0.11, spd = 12,
                  mine = false, learn = "Tarn Ember", hist = { 50, 80, 100, 120 } } },
    sessions = { list = { { char = "Tarn Ember", t = 1794490000, h = 0.7, zone = "Thousand Needles", lvl = 30 },
                          { char = "Tarn Ember", t = 1794480000, h = 1.2, zone = "Thousand Needles", g = 12000, gph = 10000, lvl = 29 },
                          { char = "Tarn Ember", t = 1794470000, h = 0.5, zone = "Ashenvale", g = -2000, gph = -4000, lvl = 29 } },
                 gathering = { { char = "Tarn Ember", t = 1794480000, h = 1.2, zone = "Thousand Needles", n = 14, top = 2771, v = 4200, vph = 3500 } },
                 played = { { char = "Tarn Ember", t = 1794480000, h = 3.1, g = 31000, gph = 10000 } } } },"""


def test_stats_tab_shows_the_dashboards_sections_with_charts():
    L, ns = boot(STATS)
    rows = tab(L, "stats")
    heads = [d["header"] for d in rows if d.get("header")]
    # the Review section (2026-11-15 layout): what you hold moved to Characters, price movers to Market; crafting
    # margins to Crafting (2026-12-10, docs/ui-review-plan.md step 3)
    assert heads == ["Gold", "Selling", "Sessions", "Gathering sessions", "Gold per /played hour"]
    craft = tab(L, "crafting")
    assert "Crafting margins" in [d.get("header") for d in craft]
    assert "What you hold" in [d.get("header") for d in tab(L, "characters")]
    assert "Price movers" in [d.get("header") for d in tab(L, "market")]
    text = "\n".join(line(d) for d in rows)
    assert "median 6.5 h from post to sale (19 sales)" in text
    assert "best hour and day to post show after 7 days of AH snapshots (6.2 so far)" in text
    # charts: the gold line and sessions' gold per hour here; the first craft's profit by day on Crafting (picked by default)
    charts = [d for d in rows if d.get("chart")]
    assert len(charts) == 2 and charts[0]["title"] == "Gold across your characters"
    assert charts[1]["title"] == "Gold per hour by session (oldest left)" and charts[0]["chart"]["kind"] == "line"
    cchart = next(d for d in craft if d.get("chart"))
    assert cchart["title"].endswith(": profit per craft by day") and cchart["chart"]["kind"] == "bars"
    rows = tab(L, "stats")
    assert L.execute("return MOCK.lines") == 2                 # the gold line: 3 points, 2 segments
    # a session whose end the game read as 0 gold: unknown, not a loss
    ses = [d for d in rows if d.get("title", "").startswith("Tarn Ember · Thousand Needles") and "0.7 h" in d.get("sub", "")][0]
    assert ses["pill"] == "end unknown" and ses.get("value") in (None, "")
    sell = next(d for d in rows if d.get("sub", "").startswith("sold 1 ·"))
    assert sell["pill"] == "10% sold" and sell["pillStyle"] == "bad"


def test_clicking_a_craft_shows_its_profit_by_day():
    L, ns = boot(STATS)
    rows = tab(L, "crafting")                                  # (the margins are on Crafting since 2026-12-10)
    crafts = [d for d in rows if d.get("pill") in ("+60%", "+11%")]
    assert crafts[0]["selected"] and not crafts[1]["selected"]
    L.execute("""for _, d in ipairs(GoldfangCurrentItems()) do if d.pill == '+11%' then d.onClick(d) end end""")
    rows = tab(L, "crafting")
    chart = next(d for d in rows if d.get("chart") and "profit per craft" in d["title"])
    assert list(chart["chart"]["values"].values()) == [50, 80, 100, 120]
    assert next(d for d in rows if d.get("pill") == "+11%")["selected"]


def test_stats_tab_says_what_failed_and_keeps_the_rest():
    L, ns = boot(STATS.replace("movers = {", "movers = { error = 'KeyError: x', ", 1))
    text = "\n".join(line(d) for d in tab(L, "stats") + tab(L, "market") + tab(L, "crafting"))
    assert "Movers unavailable: KeyError: x" in text and "Crafting margins" in text


def test_session_ends_read_during_logout_are_repaired_from_the_next_login(con):  # noqa: F811
    rows = [("Tarn Ember", T0, T0 + 600, 35042, 0, 30, 29, 100, 50),          # 0 gold and a level lower at logout
            ("Tarn Ember", T0 + 900, T0 + 1500, 35500, 36000, 30, 30, 120, 140),
            ("Tarn Ember", T0 + 2000, T0 + 2600, 36000, 0, 30, 30, 140, 160)]  # the latest: nothing to repair it from yet
    con.executemany("INSERT INTO addon_sessions (character, start, stop, start_money, stop_money, start_level, stop_level, "
                    "start_xp_total, stop_xp_total) VALUES (?,?,?,?,?,?,?,?,?)", rows)
    assert ingest.repair_session_ends(con) == 1
    got = con.execute("SELECT stop_money, stop_level, stop_xp_total FROM addon_sessions ORDER BY start").fetchall()
    assert got[0] == (35500, 30, 120) and got[2] == (0, 30, 160)
    assert ingest.repair_session_ends(con) == 0                              # idempotent
    # the stats call the unrepaired one unknown rather than a 3g 60s loss
    s = S.sessions(con)["list"]
    latest = next(x for x in s if x["t"] == T0 + 2000)
    assert latest["g"] is None and latest["gph"] is None
    assert next(x for x in s if x["t"] == T0)["g"] == 35500 - 35042


def test_gold_series_is_thinned_and_movers_need_real_markets(monkeypatch, con):  # noqa: F811
    hist = pd.DataFrame([{"character": c, "ts": T0 + i * 600, "copper": 1000 * i + (5 if c == "B" else 0), "source": "x",
                          "time": pd.Timestamp(T0 + i * 600, unit="s")} for i in range(200) for c in ("A", "B")])
    monkeypatch.setattr(A, "gold_history", lambda c: hist)
    g = S.gold(con)
    assert len(g["series"]) <= S.GOLD_POINTS and g["series"][-1]["c"] == 2 * 199000 + 5
    tr = pd.DataFrame([{"item_id": 1, "days": 3, "price_now": 500, "chg_1d": 0.1, "chg_3d": 0.3, "daily_trend": 0.1},
                       {"item_id": 2, "days": 3, "price_now": 500, "chg_1d": -0.1, "chg_3d": -0.3, "daily_trend": -0.2},
                       {"item_id": 3, "days": 3, "price_now": 500, "chg_1d": 2.0, "chg_3d": 5.0, "daily_trend": 3.0},   # thin
                       {"item_id": 4, "days": 3, "price_now": 24, "chg_1d": 1.0, "chg_3d": 2.0, "daily_trend": 0.9},   # 24c, 28 a day
                       {"item_id": 5, "days": 3, "price_now": 500, "chg_1d": 0.01, "chg_3d": -0.13, "daily_trend": 0.12}])   # (falling)
    monkeypatch.setattr(A, "trends", lambda c: tr)
    prices = pd.DataFrame([{"item_id": 1, "DBRegionSoldPerDay": 100}, {"item_id": 2, "DBRegionSoldPerDay": 50},
                           {"item_id": 3, "DBRegionSoldPerDay": 2}])
    m = S.movers(con, prices)
    assert [x["item"] for x in m["up"]] == [1] and [x["item"] for x in m["down"]] == [2]


def test_ledger_shows_recent_transactions_including_ones_since_the_last_run():
    led = """
    ledger = { recent = { { t = 1794490000, k = "sale", item = 2771, qty = 20, unit = 180, char = "Tarn Ember" },
                          { t = 1794480000, k = "expired", item = 2836, qty = 5 } },
               best = { { item = 2771, units = 251, rev = 36564, cost = 0, profit = 36564, basis = "gathered/looted (no cost)" } },
               worst = { { item = 248705, units = 5, rev = 2000, cost = 6000, profit = -4000, basis = "bought" } },
               total = { rev = 38564, cost = 6000, profit = 32564, days = 30 } },"""
    L, ns = boot(STATS.replace("stats = {", "stats = {" + led, 1))
    # bought just now in game (after Data.lua was written): on the ledger before the pipeline has seen it
    L.execute("""table.insert(GoldfangDB.purchases, { t = time() + 5, c = 'Tarn Ember - R', i = 2836, q = 10, u = 40, s = 'flip' })""")
    rows = tab(L, "stats")
    text = "\n".join(line(d) for d in rows)
    assert "Ledger | last 30 days: 3g 26s profit on 3g 86s takings" in text
    led_rows = [d for d in rows if d.get("pill") in ("sold", "bought", "expired")]
    assert [d["pill"] for d in led_rows] == ["bought", "sold", "expired"]          # newest first
    assert "since the companion's last run" in led_rows[0]["sub"] and led_rows[0]["value"].startswith("-4")   # 10 x 40c paid: money out
    assert "Profit by item" in text


def test_ledger_profit_takes_off_deposits_lost_to_expired_auctions(con):  # noqa: F811
    import time
    now = int(time.time())
    for t in ("tsm_sales", "tsm_buys", "tsm_expired", "tsm_cancelled"):
        con.execute(f"DELETE FROM {t}")
    con.execute("INSERT INTO items(item_id, name, sell_price, status) VALUES (901, 'x', 1000, 200)")
    con.execute("INSERT INTO tsm_buys VALUES ('r','i:901',2,2,100,'b','X',?, 'Auction',0,1)", (now - 900,))
    con.execute("INSERT INTO tsm_sales VALUES ('r','i:901',1,1,500,'a','X',?, 'Auction',0,1)", (now - 600,))
    con.execute("INSERT INTO tsm_expired VALUES ('r','i:901',1,1,'X',?,0,1)", (now - 300,))
    led = S.ledger(con, None, {})
    # 500 - 100 = 400, less the expired auction's deposit (20% of 1,000)
    assert led["total"]["profit"] == 200 and led["best"][0]["profit"] == 200
