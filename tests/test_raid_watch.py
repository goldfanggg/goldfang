"""The raid-week watch (2026-11-15: "record today's prices for raid items as a baseline, then put buy-by / sell-when
steps on Today and flag moves as they happen"): wowgold.raidprep.phase/baseline/annotate and the addon's steps."""
import datetime as dt

from wowgold import analytics as A
from wowgold import raidprep as RP
from tests.test_alts_raid_review import ALTS, boot, line, tab
from tests.test_analytics import con  # noqa: F401  (pytest fixture)

UNLOCK = int(dt.datetime.combine(A.RAID_UNLOCK, dt.time()).timestamp())
MITHRIL, LEATHER = 3858, 4304
DAY = 86400


def test_phases_run_hold_week_then_raid_week():
    assert RP.phase(dt.date(2026, 11, 15))["name"] == "before"
    assert RP.phase(dt.date(2026, 12, 2))["name"] == "week" and RP.phase(dt.date(2026, 12, 8))["name"] == "week"
    assert RP.phase(dt.date(2026, 12, 9))["name"] == "open" and RP.phase(dt.date(2026, 12, 23))["name"] == "open"
    assert RP.phase(dt.date(2026, 12, 24))["name"] == "after"      # (2026-11-28: sell to about Dec 23, not Dec 14)
    p = RP.phase(dt.date(2026, 12, 3))
    assert (p["buyBy"], p["opens"], p["sellUntil"], p["days"]) == ("Dec 7", "Dec 9", "Dec 23", 6)


def _prices(con, item, pts):   # [(seconds before unlock, market price)]
    for k, (ago, price) in enumerate(pts):
        sid = 50000 + ago // 3600   # one snapshot per hour, shared by the items in it
        con.execute("INSERT OR IGNORE INTO ah_snapshots VALUES (?,?,?,?,?,?,?,?)", (sid, 114, "commodities", UNLOCK - ago, UNLOCK - ago, 1, None, 1))
        con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, market_unit) VALUES (?,?,?,?,?)",
                    (sid, item, 1, 10, price))


def test_baseline_is_the_week_before_raids_and_moves_are_against_it(con):  # noqa: F811
    _prices(con, MITHRIL, [(10 * DAY, 2000), (6 * DAY, 800), (3 * DAY, 900), (1 * DAY, 1000)])   # 10 days out: not in it
    _prices(con, LEATHER, [(2 * DAY, 600), (1 * DAY, 600)])
    assert RP.baseline(con, [MITHRIL, LEATHER], now=UNLOCK + 3 * DAY) == {MITHRIL: 900, LEATHER: 600}
    raid = {"list": [], "supply": [{"item": MITHRIL, "role": "raid", "now": 1170, "held": 20},
                                   {"item": LEATHER, "role": "raid", "now": 630},
                                   {"item": 2772, "role": "levelling", "now": 300}]}
    RP.annotate(raid, con, today=A.RAID_UNLOCK + dt.timedelta(days=1), now=UNLOCK + DAY)
    m, l = raid["supply"][0], raid["supply"][1]
    assert m["base"] == 900 and m["move"] == 0.3 and m["sell"] == "now"        # +30%: post it
    assert l["move"] == 0.05 and l["sell"] == "wait"                           # +5%: hold a few days
    assert "sell" not in raid["supply"][2]                                     # a levelling mat: sold as you go anyway
    assert [x["item"] for x in raid["moves"]] == [MITHRIL] and raid["baseLocked"]
    # Dec 14 is no longer the end (2026-11-28): still waiting; the last day, Dec 23: post whatever the price
    RP.annotate(raid, con, today=A.RAID_UNLOCK + dt.timedelta(days=5), now=UNLOCK + DAY)
    assert raid["supply"][1]["sell"] == "wait"
    RP.annotate(raid, con, today=A.RAID_UNLOCK + dt.timedelta(days=14), now=UNLOCK + DAY)
    assert raid["supply"][1]["sell"] == "now"
    # the week before: raid mats go on hold
    raid2 = {"list": [], "supply": [{"item": MITHRIL, "role": "raid", "now": 900}]}
    RP.annotate(raid2, con, today=A.RAID_UNLOCK - dt.timedelta(days=3), now=UNLOCK - 3 * DAY)
    assert raid2["hold"] == [MITHRIL] and not raid2["baseLocked"]


RAID = """
  raid = { days = %d, phase = { name = "%s", days = %d, buyBy = "Dec 7", opens = "Dec 9", sellUntil = "Dec 23" },
    list = { { item = 13452, now = 1000, sale = 2000, spd = 20, trend = 0, verdict = "buy", qty = 6, cost = 6000, profit = 5400 } },
    supply = { { item = 3858, role = "raid", who = "Tarn at Mining 175", now = 1170, base = 900, move = 0.3, verdict = "watch", held = 20, sell = %s },
               { item = 4304, role = "raid", who = "Lira", now = 630, base = 600, move = 0.05, verdict = "watch", sell = %s } },
    moves = { { item = 3858, now = 1170, base = 900, move = 0.3, held = 20 } }, hold = { 3858 }, baseLocked = %s },
"""


def _boot(phase, days, sell=("nil", "nil"), locked="false", setup=""):
    extra = ALTS.split("  raid = {")[0] + RAID % (max(days, 0), phase, days, sell[0], sell[1], locked)
    L, ns = boot(extra)
    if setup:
        L.execute(setup)
    return L, ns


def test_raid_week_today_says_post_what_is_up_and_hold_the_rest():
    L, ns = _boot("open", 1, sell=('"now"', '"wait"'), locked="true")
    L.execute("MOCK.counts[3858] = 20; MOCK.counts[4304] = 5")
    today = "\n".join(line(d) for d in tab(L, "today"))
    assert "Raids are open: post your raid mats" in today and "x20 (+30% on pre-raid)" in today
    text = ns.SummaryText("Tarn Ember", 100000)
    assert "Not up yet, holding:" in text and "+5%" in text and "posting from Dec 23" in text


def test_the_week_before_raid_mats_are_held_off_the_post_list():
    L, ns = _boot("week", 4)
    L.execute("MOCK.counts[3858] = 20")
    ns.data["items"][3858] = L.eval("{ p = 1170 }")
    p = ns.BuildPlan(100000, "Tarn Ember", L.eval("function(id) return C_Item.GetItemCount(id, true) end"))
    res = list(ns.PostQueue(p, 100000))
    now, raid_hold = res[0], res[5]
    assert 3858 not in [x.item for x in now.values()] and [x.item for x in raid_hold.values()] == [3858]
    assert "Holding for raid week (opens Dec 9):" in ns.SummaryText("Tarn Ember", 100000)


def test_stock_up_step_only_once_the_goal_is_reached():
    L, ns = _boot("before", 20)
    assert "Stock up for raids" not in ns.SummaryText("Tarn Ember", 100000)
    ns.GoalReached = L.eval("function() return true end")
    assert "Stock up for raids by Dec 7:" in ns.SummaryText("Tarn Ember", 100000)


def test_market_shows_pre_raid_prices_and_moves():
    L, ns = _boot("open", 1, sell=('"now"', '"wait"'), locked="true")
    rows = tab(L, "market")
    heads = [d.get("header") for d in rows if d.get("header")]
    assert "Moves" in heads
    mv = next(d for d in rows if d.get("pill") == "+30%")
    assert "pre-raid" in mv["sub"]
    text = "\n".join(line(d) for d in rows)
    assert ", settled)" in text and "+30% on pre-raid" in text
    assert "Until Dec 7" not in text                    # (raid week: the stock-up and hold lines are past)


# ---------------------------------------------------------------------------- 2026-11-28 check, 11 days out

def _pr(rows):   # item, subclass, price now, region sale, realm market, region sold/day, realm sold/day
    import pandas as pd
    return pd.DataFrame([{"item_id": i, "item_class": "Consumable", "item_subclass": s, "level": 60, "required_level": 50,
                          "price": p, "DBRegionSaleAvg": sale, "DBMarket": realm, "DBRegionSoldPerDay": spd,
                          "DBRegionSaleRate": 0.5, "realm_sold_per_day": here, "realm_spd_conf": 1.0, "name": f"item {i}"}
                         for i, s, p, sale, realm, spd, here in rows])


TITANS, SWISS, FOUNDRY, STONE = 13510, 8932, 279952, 12404


def test_raid_prep_goes_by_your_houses_sales_when_the_region_figure_lags(con, monkeypatch):  # noqa: F811
    """TSM's region sold/day lags the level-60 market: Flask of the Titans read 3 a day there and ~12 by house 114's
    own sales. Vendor food (Alterac Swiss, unlimited at 20 vendors) isn't a raid consumable, nor a profession station."""
    from wowgold import opportunities as O
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {TITANS: (0.0, 48), SWISS: (0.0, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {})
    con.execute("CREATE TABLE IF NOT EXISTS classic_vendor (npc INTEGER, item INTEGER, maxcount INTEGER, incrtime INTEGER)")
    con.execute("INSERT INTO classic_vendor VALUES (1, ?, 0, 0)", (SWISS,))
    prices = _pr([(TITANS, "Flasks", 170000, 189000, 230000, 3.1, 92.0), (SWISS, "Food & Drink", 555, 781, 781, 750.0, 3000.0),
                  (FOUNDRY, "Other", 12100, 19000, 19000, 21.7, 160.0), (STONE, "Other", 450, 510, 560, 1144.0, 5800.0)])
    prices.loc[prices["item_id"] == FOUNDRY, "required_level"] = 0   # a profession station: no level to use it
    r = RP.watch(con, None, {}, 0.2, prices=prices)
    got = {x["item"]: x for x in r["list"]}
    assert set(got) == {TITANS, STONE}
    assert got[TITANS]["spd"] == round(92.0 / A.REALM_REGION_RATIO, 1)        # (under 50 busy items: the usual ratio)
    assert "noHistory" not in r
    # the region figure when it's the bigger
    assert list(RP.market_size(_pr([(TITANS, "Flasks", 1, 1, 1, 40.0, 92.0)]))) == [40.0]


def test_without_tsm_stock_up_goes_by_what_it_sold_for_on_your_house(con, monkeypatch):  # noqa: F811
    """Without TSM the realm market column is the listing right now, so the target never cleared the margin over
    the price: the house's median over the window (the feed's sale figure here) is what it sells for."""
    import pandas as pd
    from wowgold import opportunities as O
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {TITANS: (0.0, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {})
    monkeypatch.setattr(A, "own_market", lambda c, days=7: pd.DataFrame(columns=["item_id", "own_spd", "own_sale", "own_rate"]))
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "FEED", {TITANS: [100000, 100000, 10, 2, 9.0, 200000, 0.5]})
    prices = _pr([(TITANS, "Flasks", 100000, 210000, 100000, 9.0, None)])
    got = RP.watch(con, None, {}, 0.0, prices=prices)["list"][0]
    assert got["verdict"] == "buy" and got["sale"] == 200000
    monkeypatch.setattr(A, "USE_TSM", True)      # with TSM: its realm market, as before
    assert RP.watch(con, None, {}, 0.0, prices=prices)["list"][0]["verdict"] == "watch"


def test_a_house_with_no_price_history_says_so_and_still_holds_raid_mats(con, monkeypatch):  # noqa: F811
    from wowgold import opportunities as O
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {})
    r = RP.watch(con, None, {}, 0.2, prices=_pr([(TITANS, "Flasks", 170000, 189000, 230000, 40.0, None)]))
    assert r["noHistory"] and r["list"][0]["verdict"] == "watch"
    # no snapshots of it: no pre-raid price, but the week before it's held all the same (as the game has it)
    raid = {"list": r["list"], "supply": [{"item": MITHRIL, "role": "raid", "now": 900}]}
    RP.annotate(raid, con, today=A.RAID_UNLOCK - dt.timedelta(days=3), now=UNLOCK - 3 * DAY)
    assert raid["hold"] == sorted([TITANS, MITHRIL]) and "base" not in raid["supply"][0]
    RP.annotate(raid, con, today=A.RAID_UNLOCK + dt.timedelta(days=1), now=UNLOCK + DAY)
    assert "sell" not in raid["supply"][0]       # raid week: nothing to judge a rise by, so no call
    p = RP.phase(dt.date(2026, 11, 28))
    assert (p["name"], p["days"], p["holdFrom"], p["holdTo"]) == ("before", 11, "Dec 2", "Dec 8")


RAID_BEFORE = """
  raid = { days = 11, noHistory = true, phase = { name = "before", days = 11, buyBy = "Dec 7", opens = "Dec 9", sellUntil = "Dec 23",
      holdFrom = "Dec 2", holdTo = "Dec 8" },
    list = { { item = 13452, now = 1000, sale = 1000, spd = 20, verdict = "watch" } }, supply = {}, moves = {}, hold = {} },
"""


def test_market_tab_gives_the_dates_one_line_each_and_says_when_theres_no_history():
    L, ns = boot(ALTS.split("  raid = {")[0] + RAID_BEFORE)
    text = "\n".join(line(d) for d in tab(L, "market"))
    assert 'Until Dec 7: buy what says "stock up" (none today: nothing is cheap enough to stock yet).' in text
    assert "Dec 2 to Dec 8: Goldfang keeps your raid mats off the Post list, except any still falling 5%+ a day" in text
    assert "From Dec 9: post each once it's 10%+ over its pre-raid price (its median AH price, Dec 2 to Dec 8; so far, this week's)" in text
    assert "On Dec 23, post what's left whatever the price." in text
    assert "No price history for this auction house yet" in text


def test_in_raid_week_by_the_games_clock_no_call_without_a_pre_raid_price():
    raid = """
  raid = { days = 1, phase = { name = "week", days = 1, unlockAt = %d, holdDays = 7, sellDays = 15, sellUp = 0.1, opens = "Dec 9" },
    list = { { item = 13452, now = 1300, base = 1000, move = 0.3, verdict = "watch" }, { item = 13446, now = 900, verdict = "watch" } },
    supply = {}, moves = {}, hold = { 13446, 13452 } },
""" % UNLOCK
    L, ns = boot(ALTS.split("  raid = {")[0] + raid)
    L.execute(f"MOCK.now = {UNLOCK + DAY}")
    rw = ns.RaidWatch()
    assert rw.phase.name == "open" and rw.list[1].sell == "now" and rw.list[2].sell is None


# ---------------------------------------------------------------------------- 2026-11-28, the owner's four changes

def test_a_slide_is_a_steady_fall_over_the_week_and_still_going_on():
    """Hold only what isn't sliding: -5%+ a day over the trend window, and still falling over the last three days."""
    assert RP.slide((-0.45, 153), (-0.22, 69)) == round(0.55 ** (24 / 153) - 1, 3)   # (Flask of the Titans on 114)
    assert RP.slide((-0.31, 153), (0.19, 69)) is None     # fell, then turned up again: it has stopped falling
    assert RP.slide((-0.3, 48), (-0.3, 48)) is None       # all in the last two days: a dip (dips have tended to bounce)
    assert RP.slide((-0.2, 153), (-0.1, 69)) is None      # -3.4% a day: not a slide
    assert RP.slide(None, (-0.1, 69)) is None and RP.slide((-0.45, 153), None) is None


def test_a_sliding_raid_consumable_is_neither_stocked_nor_held(con, monkeypatch):  # noqa: F811
    from wowgold import opportunities as O
    STEADY, SLIDING = 13512, TITANS
    week = {STEADY: (0.0, 153), SLIDING: (-0.45, 153)}
    lately = {STEADY: (0.0, 69), SLIDING: (-0.22, 69)}
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: lately if days == RP.SLIDE_RECENT_DAYS else week)
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {})
    prices = _pr([(STEADY, "Flasks", 100000, 200000, 200000, 40.0, None), (SLIDING, "Flasks", 100000, 200000, 200000, 40.0, None)])
    r = RP.watch(con, None, {}, 0.0, prices=prices)
    got = {x["item"]: x for x in r["list"]}
    assert got[STEADY]["verdict"] == "buy" and "slide" not in got[STEADY]
    # as cheap, but buying it to hold for raid week is holding it
    assert got[SLIDING]["verdict"] == "watch" and got[SLIDING]["slide"] <= RP.SLIDE_PER_DAY
    r["supply"] = []
    RP.annotate(r, con, today=A.RAID_UNLOCK - dt.timedelta(days=3), now=UNLOCK - 3 * DAY)
    assert r["hold"] == [STEADY] and r["notHeld"] == [SLIDING]


def test_fire_mats_are_raid_mats_held_the_week_before(con, monkeypatch):  # noqa: F811
    import pandas as pd
    from wowgold import opportunities as O
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {})
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {})
    fire = (7068, 7077, 4402, 13457, 6049)   # Elemental Fire, Heart of Fire, Small Flame Sac, the two protection potions
    prices = pd.DataFrame([{"item_id": i, "price": 1000.0, "DBRegionSaleAvg": 900.0, "DBRegionSoldPerDay": 50.0} for i in fire])
    chars = {"Tarn Ember": {"Alchemy": {"rank": 200}}}
    got = {x["item"]: x for x in RP.supply(con, prices=prices, chars=chars, skip={13457})}
    assert set(got) == {7068, 7077, 4402, 6049}        # (Greater Fire Protection Potion is on the raid list: not twice)
    assert all(x["role"] == "raid" and x["verdict"] == "watch" for x in got.values())
    assert got[6049]["who"] == "Tarn makes it: from Small Flame Sac and Fire Oil"
    raid = {"list": [], "supply": list(got.values())}
    RP.annotate(raid, con, today=A.RAID_UNLOCK - dt.timedelta(days=3), now=UNLOCK - 3 * DAY)
    assert raid["hold"] == sorted(got)
    # "wait" is left for fire resistance gear (none listed now)
    monkeypatch.setattr(RP, "SUPPLY", [(14042, "fire", None, None, None, "fire resistance gear")])
    gear = RP.supply(con, prices=pd.DataFrame([{"item_id": 14042, "price": 9000.0, "DBRegionSaleAvg": 9000.0,
                                                "DBRegionSoldPerDay": 2.0}]))
    assert gear[0]["verdict"] == "wait"
    raid = {"list": [], "supply": gear}
    assert RP.annotate(raid, con, today=A.RAID_UNLOCK - dt.timedelta(days=3), now=UNLOCK - 3 * DAY)["hold"] == []


def test_food_is_only_the_raid_buff_foods(con, monkeypatch):  # noqa: F811
    from wowgold import opportunities as O
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {})
    DUMPLINGS, TEA = 20452, 249870   # Smoked Desert Dumplings; a Forever tea nothing shows is buff food
    prices = _pr([(DUMPLINGS, "Food & Drink", 1500, 1800, 1800, 265.0, None), (TEA, "Food & Drink", 2200, 2800, 2800, 721.0, None)])
    assert [x["item"] for x in RP.watch(con, None, {}, 0.2, prices=prices)["list"]] == [DUMPLINGS]
    assert {20452, 13928, 13931, 18254, 12218, 18045} <= set(RP.BUFF_FOODS)


def test_the_game_doesnt_hold_a_sliding_raid_mat_and_says_why():
    raid = """
  raid = { days = 8, phase = { name = "before", days = 8, unlockAt = %d, holdDays = 7, sellDays = 15, sellUp = 0.1,
      opens = "Dec 9", buyBy = "Dec 7", holdFrom = "Dec 2", holdTo = "Dec 8", sellUntil = "Dec 23" },
    list = { { item = 13510, now = 170000, sale = 189000, spd = 12, trend = -0.45, slide = -0.09, verdict = "watch" } },
    supply = { { item = 3858, role = "raid", who = "Tarn at Mining 175", now = 995, verdict = "watch" } }, moves = {}, hold = {} },
""" % UNLOCK
    L, ns = boot(ALTS.split("  raid = {")[0] + raid)
    L.execute(f"MOCK.now = {UNLOCK - 3 * DAY}")
    L.execute("MOCK.counts[13510] = 2; MOCK.counts[3858] = 20")
    rw = ns.RaidWatch()
    assert rw.phase.name == "week" and list(rw.hold.values()) == [3858] and list(rw.notHeld.values()) == [13510]
    assert ns.RaidHold(3858) and not ns.RaidHold(13510)
    text = ns.SummaryText("Tarn Ember", 100000)
    assert "Still falling: not held, post as usual:" in text and "(-9% a day)" in text
    row = next(d for d in tab(L, "market") if d.get("item") == 13510)
    assert "still falling: not held" in row["sub"] and "doesn't hold it for raid week" in row["tip"]


def test_a_raid_buff_food_always_has_a_place_on_the_list(con, monkeypatch):  # noqa: F811
    """2026-11-28, the owner: a buff food slot. Flasks, potions and elixirs trade more gold a day, so the busiest buff
    food fell off the top LIMIT; it's added after them when none made it on its own."""
    from wowgold import opportunities as O
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {})
    DUMPLINGS = 20452
    big = [(90000 + k, "Potions", 50000, 60000, 60000, 200.0, None) for k in range(RP.LIMIT)]
    prices = _pr(big + [(DUMPLINGS, "Food & Drink", 1500, 1800, 1800, 26.0, None)])
    got = [x["item"] for x in RP.watch(con, None, {}, 0.2, prices=prices)["list"]]
    assert len(got) == RP.LIMIT + 1 and got[-1] == DUMPLINGS
    # one already in the top: no second
    prices = _pr(big[:3] + [(DUMPLINGS, "Food & Drink", 1500, 1800, 1800, 26.0, None),
                           (13928, "Food & Drink", 1500, 1800, 1800, 20.0, None)])
    got = [x["item"] for x in RP.watch(con, None, {}, 0.2, prices=prices)["list"]]
    assert got.count(DUMPLINGS) == 1 and 13928 in got and len(got) == 5


def test_a_watch_mats_hover_stops_naming_the_raid_date_once_raids_are_open():
    def tips(phase, days):
        L, ns = _boot(phase, days)
        items = L.table()
        ns.RaidPrepItems(items, None)
        return " ".join(str(d.tip) for d in items.values() if d.tip and d.item == 4304)
    assert "as Dec 9 gets closer" in tips("week", 4)
    after = tips("open", 1)
    assert "Steady for now" in after and "Dec 9 gets closer" not in after


def test_prices_weeks_old_carry_no_advice_to_buy_or_sell():
    """2026-12-22, the product review: back after three weeks, the Market page said "Now 16s 98c ... risen: sell"
    at the prices of the day you left"""
    def page(days):
        L, ns = _boot("open", 1)
        L.execute(f"local ns = ...; ns.data.generated = time() - {days} * 86400 - 60", ns)
        items = L.table()
        ns.RaidPrepItems(items, None)
        rows = [d for d in items.values() if d.item]
        return rows, " ".join(str(d.text) for d in items.values() if d.text)
    rows, text = page(0)
    assert rows and "days old" not in text and all("old price" != d.pill for d in rows)
    assert any("Now " in d.sub for d in rows)
    rows, text = page(20)
    assert "These prices are 20 days old: too old to buy or sell by. Start the companion, then type /reload." in text
    assert all(d.pill == "old price" or d.pill.endswith("%") for d in rows)
    assert not any("Now " in d.sub or "now " in d.sub for d in rows)
