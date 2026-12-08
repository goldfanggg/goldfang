"""Gold per hour out in the world: Goldfang counts time outside cities/inns and splits earned vs market money;
the pipeline turns it into a rate and a projection to the goal level, shown as the plan's strategy line."""
import re

import pytest

from wowgold import advisor as V
from tests.test_addon_lua import load_addon
from tests.test_analytics import ORE, T0, addons, con  # noqa: F401  (pytest fixtures)

SETUP = "MOCK.resting = false; IsResting = function() return MOCK.resting end"


def test_session_counts_time_and_money_outside_cities():
    L, ns = load_addon(None, setup=SETUP)
    L.execute("""
        MOCK.gametime = 0; MOCK.money = 1000
        MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
        MOCK.tickers[1]()                                         -- first tick starts the clock
        MOCK.gametime = 60; MOCK.tickers[1]()                     -- 60 s out in the world
        MOCK.money = 1500; MOCK.fire('PLAYER_MONEY')              -- quest reward: earned
        MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)     -- vendor: its own bucket
        MOCK.money = 1700; MOCK.fire('PLAYER_MONEY')
        MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 5)
        MOCK.resting = true                                       -- into the city
        MOCK.gametime = 600; MOCK.tickers[1]()                    -- 9 min in town: not counted
        MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)    -- AH: a deposit is market money
        MOCK.money = 1650; MOCK.fire('PLAYER_MONEY')
        MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21)
        MOCK.resting = false
        MOCK.gametime = 1200; MOCK.tickers[1]()                   -- a 10-min stall only gets 2 min of credit
        MOCK.fire('PLAYER_LOGOUT')
    """)
    s = L.globals().GoldfangDB.sessions[1]
    # vendor sales are kept apart: the loot they turn into gold is valued when looted
    assert s.fieldSecs == 60 + 120 and s.fieldMoney == 500 and s.vendorMoney == 200 and s.marketMoney == -50


def test_field_rate_counts_money_and_gathered_goods(con):  # noqa: F811
    con.execute("""INSERT INTO addon_sessions (character, start, stop, start_money, stop_money, unclean, field_seconds, field_money)
                   VALUES ('Tarn Ember', ?, ?, 0, 0, 0, 3600, 5000)""", (T0, T0 + 4000))
    con.execute("INSERT INTO addon_gathered VALUES ('Tarn Ember', ?, ?, 10, 'The Barrens')", (T0 + 100, ORE))
    r = V.field_rate(con, "Tarn Ember")
    price = V.A.current_prices(con).set_index("item_id")["price"][ORE]
    assert r["hours"] == 1 and r["money"] == 5000
    assert r["gathered"] == pytest.approx(10 * price * 0.95) and r["gph"] == pytest.approx(5000 + 10 * price * 0.95)
    assert V.field_rate(con, "Lira Ember") is None                 # not measured yet


def test_projection_and_top_up(con, addons):  # noqa: F811
    con.execute("""INSERT INTO addon_sessions (character, start, stop, start_money, stop_money, unclean, field_seconds, field_money)
                   VALUES ('Tarn Ember', ?, ?, 0, 0, 0, 7200, 20000)""", (T0, T0 + 8000))     # 2g in 2 h = 1g/h
    status = {"total": 100000, "target": 1_000_000, "hours_to_level": 50.0}
    p = V.projection(con, "Tarn Ember", status, {}, addons)
    assert p["rate"] == pytest.approx(10000) and p["projected"] == pytest.approx(600000)
    assert p["short"] == pytest.approx(400000) and p["farm_gph"] is None and p["topup_hours"] == 0


PLAN = """
local _, ns = ...
ns.data = { generated = os.time(), names = {}, items = {},
  plan = { crafts = {}, flags = {}, alts = {}, advice = {
    ["Tarn Ember"] = { goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 100000, pct = 0.09, level = 26,
      goalLevel = 40, needGph = 9980,
      route = { hours = 71.3, segments = {
        { mode = "questing", label = "Quest", hours = 53.1, gold = 471127, xp = 795896, source = "measured over 2.1 h" },
        { mode = "gathering", label = "Mine Iron", hours = 18.0, gold = 563873, xp = 0, source = "estimate: ~25 Iron Deposits/h",
          unlock = "Get Mining 118 -> 125: mine ~9 Tin Veins (unlocks Iron Deposits, ~2.6x the gold per node)" } } },
      rates = { { label = "Quest", gph = 8879, source = "measured over 2.1 h" }, { label = "Fish", gph = 5970, source = "estimate" },
                { label = "Mine Iron", gph = 31347, source = "estimate" } } }, options = {} },
    ["Lira Ember"] = { goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 100000, pct = 0.09, level = 26,
      goalLevel = 40 }, options = {} },
  } } }
"""


def test_route_is_shown_with_its_rates():
    L, ns = load_addon(PLAN)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 0))
    assert "Route (~71 h of play): Quest ~53 h (+47g 11s), then Mine Iron ~18 h (+56g 39s)" in t
    assert "Rates:" not in t                                    # sources and rates: Details
    # the unlock is the first step out in the world, then questing
    assert re.search(r"\d\. Get Mining 118 -> 125: mine ~9 Tin Veins \(unlocks Iron Deposits, ~2.6x the gold per node\)\n\d\. Then quest", t)
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.PlanText("Tarn Ember", 0))
    assert "Route to 113g 40s 00c by level 40 (fewest hours from your data: ~71 h of play, not counting breaks)" in t
    assert "Quest ~53 h -> +47g 11s 27c, level 40 (measured over 2.1 h)" in t
    assert "then Mine Iron ~18 h -> +56g 38s 73c (estimate: ~25 Iron Deposits/h)" in t
    assert "Rates: Quest 88s 79c/h · Fish 59s 70c/h* · Mine Iron 3g 13s 47c/h*" in t
    alt = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Lira Ember", 0))
    assert "Plan: Tarn's Mount at 40. Here: level and gather, sell at the AH, and mail spare gold to Tarn." in alt


def test_another_characters_goal_is_named_as_set_not_always_mount():
    # 2026-11-22: the alt and bank lines (Today's text and its goal card) always said "Tarn's mount"
    L, ns = load_addon(PLAN.replace('name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 100000, pct = 0.09, level = 26,\n      goalLevel = 40 }',
                                    'name = "Arcanite Reaper", owner = "Tarn Ember", target = 1134000, total = 100000, pct = 0.09, level = 26,\n      goalLevel = 40 }'))
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    strip = lambda s: re.sub(r"\|c[0-9a-f]{8}|\|r", "", s)
    alt = strip(ns.SummaryText("Lira Ember", 0))
    assert "Plan: Tarn's Arcanite Reaper. Here: level and gather" in alt and "mount" not in alt
    L.execute("UnitName = function() return 'Lira', 'Ember' end; SlashCmdList.GOLDFANG('')")
    assert strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()")).startswith(
        "Tarn's Arcanite Reaper: level and gather here, and mail spare gold to Tarn.")
    ns.SetBank("Lira Ember", True)
    assert "Plan: Tarn's Arcanite Reaper. Here (your bank)" in strip(ns.SummaryText("Lira Ember", 0))
    ns.RefreshPlan()
    assert strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()")).startswith(
        "Your bank: buy, sell and post at the AH for Tarn's Arcanite Reaper.")


def test_route_names_the_zone_and_the_skill_for_later_tiers():
    plan = PLAN.replace('label = "Quest", hours = 53.1', 'label = "Quest in Iron zones", zone = "Arathi Highlands", level = 30, hours = 53.1')
    plan = plan.replace('label = "Mine Iron", hours = 18.0', 'label = "Mine Mithril in Badlands", skill = 175, hours = 18.0')
    L, ns = load_addon(plan)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 0))
    assert "Route (~71 h of play): Quest in Iron zones ~53 h (+47g 11s), then Mine Mithril in Badlands at Mining 175 ~18 h (+56g 39s)" in t



def test_details_show_your_dungeon_runs_per_instance():
    plan = PLAN.replace('{ label = "Mine Iron", gph = 31347, source = "estimate" } } }',
                        '{ label = "Mine Iron", gph = 31347, source = "estimate" }, { label = "Run Scarlet Monastery", gph = 30000, '
                        'source = "measured over 1.2 h, 2 runs", instances = { { zone = "Scarlet Monastery", hours = 1.2, runs = 2, '
                        'gph = 30000, xph = 36000 } } } } }')
    assert plan != PLAN
    L, ns = load_addon(plan)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.PlanText("Tarn Ember", 0))
    assert "Scarlet Monastery: 2 runs, 1.2 h: ~3g 00s 00c/h, 36000 XP/h" in t


def test_a_route_error_is_shown_not_hidden():
    plan = PLAN.replace('route = { hours = 71.3', 'routeError = "OperationalError: no such column: dungeon", xroute = { hours = 71.3')
    L, ns = load_addon(plan)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 0))
    assert "Route unavailable (companion error: OperationalError: no such column: dungeon). The generic plan:" in t


def test_a_bank_character_gets_no_levelling_steps():
    # 2026-11-14: "is there a way I can assign my bank as a bank so we know it's not going to go level and it's not suggested"
    L, ns = load_addon(PLAN)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    plain = lambda s: re.sub(r"\|c[0-9a-f]{8}|\|r", "", s)
    alt = plain(ns.SummaryText("Lira Ember", 0))
    assert "level and gather" in alt and "Level up" in alt
    ns.SetBank("Lira Ember", True)
    alt = plain(ns.SummaryText("Lira Ember", 0))
    assert "Here (your bank): buy, sell and post at the AH; no leveling." in alt
    assert "Level up" not in alt and "level and gather" not in alt
    ns.SetBank("Lira Ember", False)
    assert "Level up" in plain(ns.SummaryText("Lira Ember", 0))
