import re
import time

import pytest

from wowgold import advisor as V
from tests.test_analytics import BAR, BRACERS, ORE, T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_addon_lua import load_addon


def test_xp_table_matches_forever_observations():
    # maxXP seen in the Forever client: level 1 = 400, 6 = 3600, 11 = 8800, 26 = 36400
    assert (V.XP_TO_NEXT[1], V.XP_TO_NEXT[6], V.XP_TO_NEXT[11], V.XP_TO_NEXT[26]) == (400, 3600, 8800, 36400)
    assert V.total_xp(2, 0) == 400 and V.total_xp(3, 100) == 1400


def test_goal_status_and_required_rate(con):  # noqa: F811
    con.execute("INSERT INTO character_xp VALUES ('Tarn Ember', ?, 39, 0, 85700, 36000)", (T0,))   # level 39, 10 h played
    con.execute("INSERT INTO gold_observations VALUES ('Tarn Ember', 'datastore', ?, 400000)", (T0,))  # 40g
    g = V.goal_status(con, "Tarn Ember", {"name": "Mount", "target": 1_000_000, "level": 40})
    assert g["gold"] == 400000 and g["remaining"] == 1_000_000 - g["total"]
    xph = V.total_xp(39, 0) / 10
    assert g["xp_per_hour"] == pytest.approx(xph) and g["hours_to_level"] == pytest.approx(85700 / xph)
    assert g["need_gph"] == pytest.approx(g["remaining"] / g["hours_to_level"])


def test_measured_xp_rate_beats_lifetime_average(con):  # noqa: F811
    con.execute("INSERT INTO character_xp VALUES ('Tarn Ember', ?, 26, 0, 36400, 360000)", (T0,))
    con.execute("""INSERT INTO addon_sessions (character, start, stop, start_money, stop_money, unclean, start_level,
                   start_xp_total, stop_level, stop_xp_total) VALUES ('Tarn Ember', ?, ?, 0, 0, 0, 26, 1000, 26, 31000)""",
                (T0, T0 + 7200))
    lv = V.leveling(con, "Tarn Ember", 40)
    assert lv["xp_per_hour"] == pytest.approx(15000) and lv["source"].startswith("measured")


def test_profession_investment_path(con, addons):  # noqa: F811
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 1, "max": 75, "spells": {2663}}}}
    inv = V.profession_investment(con, addons, chars, "Tarn Ember", "Blacksmithing")
    # fixture thresholds for 2663: {1, 20, 40, 60}: 100% to 20, then falling, grey at 60
    assert inv["from"] == 1 and inv["to"] == 60 and inv["path"][0][0] == "Copper Bracers"
    assert inv["capital"] > 0 and inv["net_cost"] < inv["capital"]   # bracers resell for more than their mats


def test_flips_use_commodities_and_current_prices(con):  # noqa: F811
    con.execute("INSERT INTO ah_snapshots VALUES (100, 114, 'commodities', ?, ?, 2, NULL, 1)", (T0 + 10 * 86400,) * 2)
    con.execute("INSERT INTO ah_item_stats VALUES (100, ?, 2, 60, 50, 60, 100, 60, NULL, NULL, NULL, NULL)", (ORE,))
    con.executemany("INSERT INTO ah_last_listings VALUES (114, ?, ?, ?, ?, ?, 'LONG')",
                    [("commodities", 1, ORE, 10, 45.0), ("commodities", 2, ORE, 50, 100.0), ("items", 3, BRACERS, 1, 1.0)])
    con.execute("INSERT INTO apphelper_blocks VALUES (50,'AUCTIONDB_REGION_SALE','Forever-US',1,1,1)")
    con.executemany("INSERT INTO apphelper_values VALUES (50, ?, ?, ?)",
                    [(f"i:{ORE}", "DBRegionSaleAvg", 400.0), (f"i:{ORE}", "DBRegionSoldPerDay", 100.0),
                     (f"i:{BRACERS}", "DBRegionSaleAvg", 5000.0), (f"i:{BRACERS}", "DBRegionSoldPerDay", 100.0)])
    o = V.opt_flips(con, budget=10_000)
    assert o is not None and o.verdict == "consider"
    # the ore at 45c is a flip against what it's listed at today (60c, 57c after the cut); the 1c bracers (gear) is ignored
    assert (o.gold, o.hours, o.capital) == (10 * 57 - 450, None, 450)
    assert o.steps[0] == "Goldfang AH panel > Flip: Copper Ore x10"   # the bracers (gear) left out


ADVICE_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = {}, items = {},
  plan = { raidDays = 5, flags = {}, alts = {}, crafts = {},
    advice = { ["Tarn Ember"] = {
      goal = { name = "Mount at 40", target = 1000000, total = 101279, gold = 2478, liquid = 98801, pct = 0.101,
               level = 26, goalLevel = 40, hours = 98.1, xph = 8110, xpSource = "lifetime average from /played", needGph = 9158 },
      options = {
        { key = "level", title = "Level to 40", hours = 98.1, verdict = "required", confidence = "estimate", why = "~98 h", steps = {} },
        { key = "sell", title = "Sell your spare stock (one-off)", gold = 68276, verdict = "do", confidence = "market",
          why = "Coarse Grinding Stone x77", steps = { "Post with TSM Auctioning" } },
        { key = "mine", title = "Mine Tin Veins", gold = 13020, hours = 1, gph = 13020, verdict = "do", confidence = "estimate",
          why = "~5s per node", steps = { "Mine Tin Veins; sell ore raw" } },
        { key = "train:Oro Ember:Skinning", title = "Train Skinning on Oro Ember", gold = -500, hours = 0.1, capital = 500,
          verdict = "do", confidence = "market", why = "capped", steps = { "Oro Ember: visit the Skinning trainer (5s 00c)" } },
        { key = "invest:Blacksmithing", title = "Level Blacksmithing to 150", gold = 8866, capital = 114855,
          verdict = "not yet", confidence = "market", why = "needs capital", steps = {} },
      } } } } }
"""


def test_plan_shows_goal_ranked_options_and_steps():
    L, ns = load_addon(ADVICE_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.PlanText(None, 2478))
    assert "Goal: Mount at 40  10g 12s 79c of 100g 00s 00c (10%)" in t
    assert "aim for ~91s 58c per hour played" in t
    assert "[do] Mine Tin Veins  (~1g 30s/h, est.)" in t
    assert "[not yet] Level Blacksmithing to 150  (+89s, needs 11g 48s 55c)" in t
    assert "[needed] Level to 40" in t
    assert "Oro Ember: visit the Skinning trainer" in t and "Then: Mine Tin Veins; sell ore raw" in t


def test_summary_is_short_and_decisive():
    L, ns = load_addon(ADVICE_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText(None, 2478))
    lines = [x for x in t.splitlines() if x.strip()]
    assert len(lines) <= 18 and len(re.findall(r"^\d+\. ", t, re.M)) <= 6
    assert lines[0].startswith("Mount at 40: 24s 78c / 100g  (+10g in items to sell; 10%")   # (your gold, the items beside: 2026-12-11)
    assert "Prices from " in t
    assert "1. Quest toward level 40, and mine every vein you pass. Sell it raw." in t
    assert "On other characters: Oro Ember: visit the Skinning trainer" in t     # not a numbered step on Tarn
    assert "Why sell" not in t                                                  # the why lives in Details
    assert "Blacksmithing" in re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.PlanText("Tarn Ember", 0))
    # the window opens on Today; /gf details opens the Details window at Market, /gf summary goes back
    L.execute("SlashCmdList.GOLDFANG('')")
    assert L.globals().GoldfangDB.settings.details.section in (None, "today")
    L.execute("SlashCmdList.GOLDFANG('details')")
    assert L.globals().GoldfangDB.settings.details.section == "market"
    assert L.execute("return GoldfangDetailsFrame:IsShown()")
    L.execute("SlashCmdList.GOLDFANG('summary')")
    assert L.globals().GoldfangDB.settings.details.section == "today"


def test_post_floor():
    from wowgold.addon import post_floor
    assert post_floor(1000) == 800                              # 80% of market
    assert post_floor(1000, vendor_sell=900) == 948             # never under the vendor price after the 5% cut
    assert post_floor(1000, craft_profit=50) == 948             # crafts: break-even = (950 - 50) / 0.95
    assert post_floor(None) is None and post_floor(float("nan")) is None


FLOOR_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [2771] = "Tin Ore", [2836] = "Coarse Stone" }, plan = { crafts = {}, flags = {}, alts = {} },
  items = { [2771] = { p = 250, fl = 200 }, [2836] = { p = 100, fl = 80 } } }
"""

LIVE_AH = """
MOCK.ah = { [2771] = { { unitPrice = 150, quantity = 5, numOwnerItems = 5 },   -- our own: ignored
                       { unitPrice = 160, quantity = 20, numOwnerItems = 0 } },
            [2836] = { { unitPrice = 95, quantity = 10, numOwnerItems = 0 } } }
C_AuctionHouse = {
  GetNumCommoditySearchResults = function(id) return #(MOCK.ah[id] or {}) end,
  GetCommoditySearchResultInfo = function(id, i) return MOCK.ah[id][i] end,
}
"""


def test_live_ah_price_warns_under_floor():
    L, ns = load_addon(FLOOR_DATA, setup=LIVE_AH)   # the AH API must exist before Market.lua registers its events
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[2771] = 29; MOCK.counts[2836] = 4")
    L.execute("MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771); MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2836)")
    chat = "\n".join(L.globals().MOCK.chat.values())
    assert "Hold Tin Ore:" in chat and "1s 60c" in chat and "Coarse Stone" not in chat   # own 150c listing ignored
    assert ns.PostOK(2771) is False and ns.PostOK(2836) is True
    assert "HOLD" in ns.FloorTag(2771) and "ok" in ns.FloorTag(2836)
    tip = " ".join(f"{l[1]} {l[2]}" for l in ns.TooltipLines(2771).values())
    assert "Post at least" in tip and "hold" in tip
    # one warning per item per 10 minutes
    L.execute("MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)")
    assert sum("Hold Tin Ore" in m for m in L.globals().MOCK.chat.values()) == 1


QUEUE_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [1] = "Bar", [2] = "Ore" },
  plan = { crafts = {}, flags = {}, alts = {}, deposit = { rate = 0.2, source = "estimate", duration = 2 } },
  items = { [1] = { p = 1000, dp = 20 }, [2] = { p = 100, dp = 1 } } }
"""


def test_post_queue_fits_deposits_into_cash():
    L, ns = load_addon(QUEUE_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[1] = 10; MOCK.counts[2] = 5")
    plan = ns.BuildPlan(100, "Tarn Ember", L.eval("function(i) return MOCK.counts[i] or 0 end"))
    now, later, dep, *_ = ns.PostQueue(plan, 100)
    now = [(x.item, x.qty, x.deposit) for x in now.values()]
    later = [(x.item, x.qty, x.deposit) for x in later.values()]
    # ore is picked first (100x its deposit), then as many bars as the remaining 95c covers (4 x 20c), the other 6 later
    assert now == [(1, 4, 80), (2, 5, 5)] and later == [(1, 6, 120)] and dep == 85
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 100))
    assert "deposits ~85c;" in t and "Next, when you have ~1s 20c for deposits: Bar x6" in t


def test_deposit_is_exact_at_the_auctioneer():
    setup = """C_AuctionHouse = { CalculateCommodityDeposit = function(id, duration, qty) MOCK.dur = duration return 7 * qty end,
                                  GetCommoditySearchResultInfo = function() end, GetNumCommoditySearchResults = function() return 0 end }
               Enum.PlayerInteractionType.Auctioneer = 21"""
    L, ns = load_addon(QUEUE_DATA, setup=setup)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.Deposit(1, 3) == (60, False)           # estimate away from the AH
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    assert ns.Deposit(1, 3) == (21, True) and L.globals().MOCK.dur == 2   # the game's number, with TSM's duration
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21)")
    assert ns.Deposit(1, 3) == (60, False)


def test_alt_gold_funds_deposits():
    data = QUEUE_DATA.replace('duration = 2 } },', 'duration = 2 }, gold = { ["Bank Ember"] = 7587, ["Tarn Ember"] = 0, ["Lira Ember"] = 171 } },')
    L, ns = load_addon(data)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[1] = 10; MOCK.counts[2] = 5")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 0))
    # deposits for everything: 10 bars x 20c + 5 ore x 1c = 2s 05c, rounded up to whole silver
    assert "1. Mail 3s 00c from Bank Ember (has 75s 87c) to Tarn Ember for deposits" in t
    assert "2. Then post: Ore x5, Bar x10" in t or "2. Then post: Bar x10, Ore x5" in t


def test_two_layers_the_next_box_stays_and_details_opens_beside_it_and_closes():
    # release plan 8b (2026-11-16): "I feel like all 3 are not needed". 2026-12-03, the owner: "I don't like that the
    # transition from next to plan is via 'open', and that from plan to get back to it you need to go via the minimize
    # button"; "Yes, two layers": the Next box never steps aside, Details opens at Today and closes with its x
    L, ns = load_addon(ADVICE_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    shown = lambda name: L.execute(f"return {name} ~= nil and {name}:IsShown()")
    settings = lambda: L.globals().GoldfangDB.settings
    assert shown("GoldfangTracker") and not shown("GoldfangDetailsFrame") and L.execute("return GoldfangPlanFrame") is None
    L.execute("SlashCmdList.GOLDFANG('')")                            # /gf: Details at Today, the Next box stays
    assert shown("GoldfangDetailsFrame") and shown("GoldfangTracker") and settings().details.section == "today"
    L.execute("GoldfangDetailsFrame.closeButton:GetScript('OnClick')()")   # x: closed, the Next box as it was
    assert not shown("GoldfangDetailsFrame") and shown("GoldfangTracker") and not settings().details.shown
    L.execute("SlashCmdList.GOLDFANG('')"); L.execute("SlashCmdList.GOLDFANG('')")   # /gf twice: open, then closed
    assert not shown("GoldfangDetailsFrame")
    # the Next box's own buttons: Details (Today) and the gear (Settings)
    L.execute("GoldfangTracker.openTop:GetScript('OnClick')()")
    assert shown("GoldfangDetailsFrame") and settings().details.section == "today"
    L.execute("GoldfangTracker.gear:GetScript('OnClick')()")
    assert settings().details.section.startswith("settings_")
    # 2026-11-22: /gf scale is Settings > Size, for every frame alike
    L.execute("SlashCmdList.GOLDFANG('scale 1.25')")
    assert abs(settings().scale - 1.25) < 1e-9
    ns.ApplyScale()
    assert L.execute("return GoldfangTracker:GetScale()") == 1.25 and L.execute("return GoldfangDetailsFrame:GetScale()") == 1.25
    ns.SetPlanScale(0.8)                                               # Ctrl+wheel: Size too
    assert abs(settings().scale - 0.8) < 1e-9 and L.execute("return GoldfangTracker:GetScale()") == 0.8

    # "reload" from before 2026-12-03 with the old middle window left open: Details at Today instead, once
    saved = "GoldfangDB = { settings = { scale = 0.8, window = { shown = true, point = 'TOPLEFT', rel = 'TOPLEFT', x = 10, y = -20 } } }"
    L2, _ = load_addon(ADVICE_DATA, setup=saved)
    L2.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert L2.execute("return GoldfangDetailsFrame:IsShown()") is True and L2.execute("return GoldfangTracker:IsShown()") is True
    assert L2.globals().GoldfangDB.settings.details.section == "today" and not L2.globals().GoldfangDB.settings.window.shown


ALT_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [2318] = "Light Leather", [2934] = "Ruined Leather Scraps" }, items = {},
  plan = { crafts = {}, flags = {}, alts = {},
    gathering = { ["Lira Ember"] = { Skinning = { rank = 4, max = 75, items = {
      { item = 2318, price = 25, can = true }, { item = 2934, price = 8, can = true } } } } },
    advice = { ["Lira Ember"] = {
      goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1000000, total = 98727, pct = 0.099, level = 26, goalLevel = 40 },
      options = {
        { key = "train:Oro Ember:Skinning", title = "Train Skinning on Oro Ember", verdict = "do",
          steps = { "Oro Ember: visit the Skinning trainer (5s 00c)" } },
      } } } } }
"""


def test_alt_gets_its_own_quest_and_gather_step():
    L, ns = load_addon(ALT_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Lira Ember", 73))
    # the goal is Tarn's mount: shown as such, with Tarn's level; Lira just levels and skins
    assert t.splitlines()[0] == "Mount at 40 (Tarn Ember): 9g / 100g  (10%, Tarn level 26 of 40)"
    assert "1. Level up: skin what you kill (Light Leather, Ruined Leather Scraps). Sell it raw." in t
    assert "On other characters: Oro Ember: visit the Skinning trainer (5s 00c)" in t
    assert "2." not in t        # Oro's trainer is not a step for Lira


def test_one_goal_for_the_account_owned_by_the_highest_level_character(con, addons):  # noqa: F811
    con.executemany("INSERT INTO character_played VALUES (?, ?, ?, ?)",
                    [("Tarn Ember", T0, 360000, 26), ("Lira Ember", T0, 3600, 6)])
    con.execute("INSERT INTO character_xp VALUES ('Tarn Ember', ?, 26, 0, 36400, 360000)", (T0,))
    assert V.goal_character(con, V.GOAL_DEFAULT) == "Tarn Ember"
    assert V.goal_character(con, dict(V.GOAL_DEFAULT, character="Lira Ember")) == "Lira Ember"
    a = V.advise(con, addons, {}, "Lira Ember")
    assert a["goal"]["owner"] == "Tarn Ember" and a["goal"]["level"] == 26
    assert not any(o["key"] == "level" for o in a["options"])     # Lira isn't the one who needs level 40


def test_hours_to_a_level_rise_with_the_xp_a_kill_gives():
    # 2026-11-29, the time-to-60 research: a rate measured at 15, held to 40, said ~128 h for the owner's level 15
    from wowgold.advisor import hours_rising, total_xp
    flat = (total_xp(40, 0) - total_xp(15, 0)) / 8330
    rising = hours_rising(15, 0, 40, 8330)
    assert 0.55 * flat < rising < 0.7 * flat                 # ~81 h, not ~129
    assert hours_rising(39, 0, 40, 8330) < hours_rising(15, 0, 16, 8330) * 20


def test_a_characters_level_now_is_the_newest_record_of_it(con):  # noqa: F811
    # 2026-12-08: character_xp, character_played and addon_characters each recorded it and each place read one; the
    # owner's alts read 14 in one and 15 in another
    con.execute("INSERT INTO character_played VALUES ('Tarn Ember', ?, 36000, 14)", (T0,))
    con.execute("INSERT INTO character_xp VALUES ('Tarn Ember', ?, 14, 0, 12900, 36000)", (T0,))
    con.execute("INSERT INTO addon_characters (character, level, t) VALUES ('Tarn Ember', 15, ?)", (T0 + 600,))
    con.execute("INSERT INTO addon_characters (character, level, t) VALUES ('Lira Ember', 8, ?)", (T0,))
    con.execute("INSERT INTO character_played VALUES ('Lira Ember', ?, 3600, 9)", (T0 + 60,))
    con.execute("INSERT INTO addon_characters (character, level, t) VALUES ('Bank Ember', 1, NULL)")
    assert V.levels(con) == {"Tarn Ember": 15, "Lira Ember": 9, "Bank Ember": 1}
    assert V.goal_character(con, V.GOAL_DEFAULT) == "Tarn Ember"


def test_time_to_level_leaves_rested_xp_out_and_the_plan_reckons_it_the_same_way(con):  # noqa: F811
    # 2026-12-08: leveling's hours (the rate rising with level, rested XP in the rate) and activity's plan (flat, rested
    # XP out) said two things; now both are hours_rising at the rate without rested XP
    from wowgold import activity as Y
    con.execute("INSERT INTO character_xp VALUES ('Tarn Ember', ?, 26, 0, 36400, 360000)", (T0,))
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, rested_xp) VALUES ('Tarn Ember', ?, 60, 400, 0, 200)",
                    [(T0 + 60 * i,) for i in range(70)])
    lv = V.leveling(con, "Tarn Ember", 40)
    assert lv["xp_per_hour"] == pytest.approx(200 * 60)
    assert lv["hours_left"] == pytest.approx(V.hours_rising(26, 0, 40, 200 * 60))
    assert lv["xp_left_now"] < lv["xp_left"]   # (later levels' XP comes quicker)
    rates = {"questing": {"xph": 200 * 60, "gph": 1000, "label": "Quest", "source": "measured"}}
    assert Y.route(rates, lv["xp_left_now"], 0)["hours"] == pytest.approx(lv["hours_left"])


def test_what_your_profession_climbs_use_isnt_mount_money(monkeypatch):
    # (2026-12-09, the owner: "why is this saying I have 40g" with 10g in coin: 6g of the rest was Copper Ore in the bank
    # for smelting): what a climb will use comes off the items counted, its worth said apart
    import pandas as pd
    from wowgold import analytics as A
    monkeypatch.setattr(A, "gold_history", lambda con: pd.DataFrame(
        [{"ts": 1, "character": "Tarn Ember", "copper": 100000}]))
    monkeypatch.setattr(A, "inventory_value", lambda con: pd.DataFrame([
        {"character": "Tarn Ember", "location": "bank", "item_id": 2770, "quantity": 300, "value": 60000.0},
        {"character": "Tarn Ember", "location": "bags", "item_id": 2770, "quantity": 100, "value": 20000.0},
        {"character": "Tarn Ember", "location": "bags", "item_id": 2592, "quantity": 20, "value": 10000.0}]))
    monkeypatch.setattr(A, "current_prices", lambda con: pd.DataFrame(
        [{"item_id": 2770, "thin_market": False}, {"item_id": 2592, "thin_market": False}]))
    plain = V.net_worth(None)
    assert plain["liquid_goods"] == pytest.approx(90000 * 0.95) and plain["kept_goods"] == 0
    nw = V.net_worth(None, reserved={2770: 250, 9999: 5})      # the climb smelts 250 of the 400 ore
    assert nw["kept_goods"] == pytest.approx(80000 * 250 / 400 * 0.95)
    assert nw["liquid_goods"] == pytest.approx((80000 * 150 / 400 + 10000) * 0.95)
    assert nw["total"] == pytest.approx(100000 + nw["liquid_goods"])
    # more than you hold: all of it kept, never below nothing
    assert V.net_worth(None, reserved={2770: 1000})["liquid_goods"] == pytest.approx(10000 * 0.95)


def test_a_character_with_nothing_to_sell_still_has_a_plan(con, addons):  # noqa: F811
    """2026-12-22, the product review: some goods on one character, none to sell in another's bags, and that one's whole
    plan failed ("KeyError: 'item_id'"), goal and all"""
    con.execute("INSERT INTO inventory_snapshots (character, observed_at, location, item_id, quantity) "
                "VALUES ('Bank Ember', ?, 'auction returns', 2840, 5)", (int(time.time()),))
    assert not V.A.inventory_value(con).empty
    assert V.opt_sell_inventory(con, "Lira Ember") is None and V.opt_sell_inventory(con, "Nobody Ember") is None
    a = V.advise(con, addons, {}, "Lira Ember")
    assert a["goal"]["target"] > 0 and a["failed"] == []


def test_one_way_to_make_gold_that_fails_never_takes_the_plan(con, addons, monkeypatch):  # noqa: F811
    from wowgold import addon as AD
    whole = {o["key"] for o in V.advise(con, addons, {}, "Lira Ember")["options"]}

    def broken(*a, **k):
        raise KeyError("item_id")
    monkeypatch.setattr(V, "opt_flips", broken)
    monkeypatch.setattr(V, "opt_investments", broken)
    a = V.advise(con, addons, {}, "Lira Ember")
    assert a["goal"]["target"] > 0 and len(a["failed"]) == 2 and a["failed"][0].startswith("flips: KeyError")
    assert {o["key"] for o in a["options"]} <= whole
    # the log's lines: what failed and for how many, no names
    plan = {"advice": {"Lira Ember": a, "Tarn Ember": dict(a)}, "raid": {"error": "ValueError: x"}, "flips": {"list": []}}
    lines = AD.failed_parts({"Normal": {"plan": plan}, "PvP": {}})
    assert lines == ["advice: flips: KeyError: 'item_id' (2 characters)", "advice: professions: KeyError: 'item_id' (2 characters)",
                     "raid: ValueError: x"]
    assert not any("Ember" in x for x in lines)
    # the goal's route and another ruleset's goals too (2026-12-22, a review: neither reached the log)
    plan = {"advice": {"Lira Ember": {"goal": {"routeError": "KeyError: 'x'"}}, "Tarn Ember": {"goal": None}},
            "goalIdeas": {"error": "E"}, "goalIdeasSets": {"Normal": {"error": "E"}, "PvP": {"error": "F"}}}
    assert AD.failed_parts({"Normal": {"plan": plan}}) == ["advice: route: KeyError: 'x'", "goalIdeas: E", "goalIdeasSets: F"]


def test_questing_toward_a_level_you_have_goes_on_to_60():
    """2026-12-22, the product review: "Quest toward level 40" at 40 and at 60, until the companion's next run"""
    for level, want in ((26, "Quest toward level 40"), (40, "Quest toward level 60"), (59, "Quest toward level 60"), (60, None)):
        L, ns = load_addon(ADVICE_DATA)
        L.execute(f"UnitLevel = function() return {level} end; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText(None, 2478))
        assert (want in t) if want else ("toward level" not in t), (level, t)
        # and once the companion has run at that level, which left no quest step at all
        L.execute("""local ns, lv = ...; local a = ns.data.plan.advice[ns.PlayerName()]; a.goal.level = lv""", ns, level)
        t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText(None, 2478))
        assert (want in t) if want else ("toward level" not in t), (level, t)
        L.execute("""local ns = ...; ns.data.plan.advice[ns.PlayerName()].goal.owner = "Oro Ember" """, ns)
        assert ("evel up" in ns.SummaryText(None, 2478)) == (level < 60)       # (another character's goal: no "Level up" at 60)
