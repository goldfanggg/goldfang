"""The advice review (2026-12-22): what Goldfang tells real and made-up players, read as the player reads it
(tools/advice_audit.py prints it). One test for each kind of wrong advice it found."""
import re

import pandas as pd
import pytest

from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from wowgold import alts as AL
from wowgold import mobfarm as MF

AIR, BROOM, PATTERN = 7069, 3300, 18949


# ---------------------------------------------------------------- farms: no more than the auction house takes
def test_an_hours_farm_is_worth_what_the_auction_house_takes_of_it():
    # a level 8 was offered 16g an hour from Farmer's Brooms, nine of which sell a day
    per = {BROOM: 0.1}
    assert MF.an_hour(per, 0, 100, {BROOM: 1000}, {}, {}) == 10 * 1000             # (its sales not known: all of it)
    assert MF.an_hour(per, 0, 100, {BROOM: 1000}, {BROOM: 1000.0}, {}) == 10 * 1000
    assert MF.an_hour(per, 0, 100, {BROOM: 1000}, {BROOM: 9.0}, {BROOM: 25}) == pytest.approx(0.9 * 1000 + 9.1 * 25)
    assert MF.an_hour({}, 7, 100, {}, {}, {}) == 700                               # (coin is coin)


def test_an_elemental_without_coin_has_no_known_rate():
    # Classic's list says 84% a Whirlwind Stormwalker; players got 2 Elemental Air from 50 (their corpses are mostly empty)
    assert not MF.guess_ok(MF.ELEMENTAL, 0) and MF.guess_ok(MF.ELEMENTAL, 12) and MF.guess_ok(1, 0)


def test_an_estimate_counts_only_what_an_hour_would_show():
    assert MF.common({PATTERN: 0.021, 14047: 0.66}) == {14047: 0.66}


# ---------------------------------------------------------------- other characters: what they keep
def _plans(con, addons, levels, gold, cls=None, plans=None, inv=None):   # noqa: F811
    con.executemany("INSERT INTO character_xp (character, observed_at, level) VALUES (?, ?, ?)", [(c, T0, n) for c, n in levels.items()])
    con.execute("CREATE TABLE IF NOT EXISTS addon_characters (character TEXT PRIMARY KEY, class TEXT)")
    for c, k in (cls or {}).items():
        con.execute("INSERT OR REPLACE INTO addon_characters (character, class) VALUES (?, ?)", (c, k))
    prices = pd.DataFrame({"price": {2318: 100}, "DBRegionSaleAvg": {2318: 100}, "DBRegionSoldPerDay": {2318: 5000}, "name": {2318: "Light Leather"}})
    out = AL.plans(con, addons, {c: {} for c in levels}, inv, plans or {}, [], prices, gold, "Oro Ember")
    return {c: [(t["value"], t["sub"]) for t in x["todo"] if t["kind"] == "gold"] for c, x in out.items()}


def test_a_character_near_its_mount_keeps_its_gold(con, addons):  # noqa: F811
    # level 39 with 80g was told to mail 74g 80s of it to a level 60's goal
    got = _plans(con, addons, {"Oro Ember": 60, "Tarn Ember": 39, "Lira Ember": 14}, {"Oro Ember": 0, "Tarn Ember": 800000, "Lira Ember": 50000})
    # (and the others' spare gold goes to that mount before the level 60's goal: a bank's 10g to an epic mount years off,
    # with a level 38 of theirs 96g short of its first)
    assert got["Tarn Ember"] == [] and got["Lira Ember"] == [(48000, "Toward its first mount at 40; keeps 20s 00c here")]
    more = _plans(con, addons, {}, {"Tarn Ember": 1500000})["Tarn Ember"]
    assert more == [(1500000 - 2000 - AL.MOUNT_COST, "Toward the goal; keeps 100g 20s 00c here for its mount")]


def test_a_character_keeps_what_its_own_plan_still_has_to_buy(con, addons):  # noqa: F811
    plans = {"Lira Ember": {"Leatherworking": {"from": 20, "capNow": 75, "stretchCap": 75, "matsNow": [{"item": 2318, "qty": 40, "vendor": False}]}}}
    got = _plans(con, addons, {"Oro Ember": 60, "Lira Ember": 14}, {"Oro Ember": 0, "Lira Ember": 50000}, plans=plans)
    assert got["Lira Ember"] == [(44000, "Toward the goal; keeps 60s 00c here for its materials")]
    inv = pd.DataFrame([("Lira Ember", "bags", 2318, 40)], columns=["character", "location", "item_id", "quantity"])
    con.execute("DELETE FROM character_xp")
    got = _plans(con, addons, {"Oro Ember": 60, "Lira Ember": 14}, {"Oro Ember": 0, "Lira Ember": 50000}, plans=plans, inv=inv)
    assert got["Lira Ember"] == [(48000, "Toward the goal; keeps 20s 00c here")]


# ---------------------------------------------------------------- the Gold page
LEATHER, MEAT, ORE = 2318, 2672, 2770
DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [2318] = "Light Leather", [2672] = "Stringy Wolf Meat", [2770] = "Copper Ore" },
  items = { [2318] = { p = 3000, fl = 200, dp = 5, s = 50 }, [2672] = { p = 3000, fl = 200, dp = 5, s = 50 }, [2770] = { p = 3000, fl = 200, dp = 5, s = 50 } },
  advice = { ["Tarn Ember"] = { options = {
     { key = "train:Tarn Ember:Engineering", verdict = "do", title = "Train", steps = { "Visit the trainer: Engineering 225" } } } } },
  plan = { flags = {}, alts = {}, crafts = {}, deposit = { rate = 0.2, source = "estimate", duration = 2 },
    altPlans = { ["Tarn Ember"] = { level = 20, todo = {
      { kind = "mail", title = "Mail Light Leather x4 to Oro Ember", sub = "For x", item = 2318, qty = 4, to = "Oro Ember", value = 12000 },
      { kind = "mail", title = "Mail Stringy Wolf Meat x2 to Oro Ember", sub = "For y", item = 2672, qty = 2, to = "Oro Ember", value = 6000 } } } } } }
"""


@pytest.fixture
def gold():
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon

    def make(bags, bank=None, level=20):
        L, ns = load_addon(DATA)
        L.execute(f"MOCK.level = {level}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        for i, n in bags.items():
            L.execute(f"MOCK.counts[{i}] = {n}")
        L.execute("MOCK.bankcounts = MOCK.bankcounts or {}; local ns = ...; ns.TradableBagCounts = function() return MOCK.counts end", ns)
        for i, n in (bank or {}).items():
            L.execute(f"MOCK.bankcounts[{i}] = {n}; local ns = ...; local h, k = GoldfangDB.held, ns.CharKey(); h = h or {{}}; GoldfangDB.held = h;"
                      f" h[k] = h[k] or {{}}; h[k].bank = h[k].bank or {{}}; h[k].bank[{i}] = {n}", ns)
        ns.SummaryText("Tarn Ember", 1000000)
        return [(s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values()]
    return make


def test_one_letter_for_each_character_and_nothing_mailed_is_posted(gold):
    steps = gold({LEATHER: 10, MEAT: 2, ORE: 5})
    assert ("Mail 2 things to Oro Ember", "Light Leather x4, Stringy Wolf Meat x2") in steps
    post = next(sub for title, sub in steps if title == "Post on the AH")
    assert "Light Leather x6" in post and "Copper Ore x5" in post and "Wolf Meat" not in post


def test_goods_in_the_bank_that_would_sell_are_named(gold):
    assert any(t == "Take from the bank" and "Copper Ore x20 to post on the AH" in s for t, s in gold({}, {ORE: 20}))
    assert not any(t == "Take from the bank" for t, _ in gold({}, {ORE: 1}, level=60))       # (28s: not worth a 60's walk)


def test_a_climbs_mats_are_not_posted_as_raid_mats():
    # level 59: "Raids are open: post Mithril Bar x30" with an Engineering climb that needs 38 of them
    pytest.importorskip("lupa")
    from tests.test_raid_watch import _boot
    MITHRIL_BAR = 3860

    def raid_step(keep):
        L, ns = _boot("open", 1, sell=('"now"', '"wait"'), locked="true")
        L.execute(f"MOCK.counts[3858] = 20; local ns = ...; ns.CraftKeep = function() return {{ [3858] = {keep}, [{MITHRIL_BAR}] = 5 }}, {{}} end", ns)
        ns.SummaryText("Tarn Ember", 100000)
        return next((s.meta.sub for s in ns.summaryModel.steps.values() if s.meta.title.startswith("Raids are open")), None)
    assert "x20 (+30%" in raid_step(0) and "x5 (+30%" in raid_step(15) and raid_step(38) is None


def test_one_named_mob_is_no_farm(monkeypatch):
    # "Worth grinding: Granistad": one beast in all of Hillsbrad
    from wowgold import questdb as DB
    from wowgold import questie as Q
    monkeypatch.setattr(Q, "_meta", lambda addons: {})
    monkeypatch.setattr(Q, "_row", lambda meta, key: key)
    monkeypatch.setattr(DB, "_spawns", lambda v, cap: {267: [(1, 1)]} if "2473" in v else {40: [(i, i) for i in range(9)], 12: [(1, 2)]})
    assert MF.spots("x", 2473) == 1 < MF.FARM_SPAWNS <= MF.spots("x", 834) == 10


def test_the_bags_list_and_the_gold_page_post_the_same(gold, monkeypatch):
    # 29 Iron Ore on the Gold page's "Post", and "4 items, about 22s" in the hour plan under it
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    data = DATA.replace("crafts = {}", "crafts = { { name = 'Bar', item = 9001, profit = 5000, suggest = 2, who = 'Tarn Ember', "
                        "reagents = { { item = 2770, qty = 2, price = 3000 } } } }")
    L, ns = load_addon(data)
    L.execute("MOCK.level = 20; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[2770] = 29")
    L.execute("local ns = ...; ns.KnowsRecipe = function() return true end; ns.TradableBagCounts = function() return MOCK.counts end; ns.BagsForAHReset()", ns)
    lst, total = ns.BagsForAH()
    assert [(x.item, x.qty) for x in lst.values()] == [(2770, 25)]          # (4 go into the day's 2 crafts)


def test_vendor_flips_are_one_step_with_all_of_them(gold):
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    flips = ", ".join("{ item = %d, buy = 1000, sell = 60000, profit = %d, spd = 2, where = { { map = 1454, x = 53.9, y = 38, lvl = 1 } } }" % (i, p)
                      for i, p in ((9101, 50000), (9102, 40000), (9103, 30000), (9104, 20000)))
    L, ns = load_addon(DATA.replace("crafts = {}", "crafts = {}, vendorFlips = { %s }" % flips))
    L.execute("MOCK.level = 20; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.SummaryText("Tarn Ember", 1000000)
    row = next(s.meta for s in ns.summaryModel.steps.values() if "vendor flip" in s.meta.title)
    assert row.title == "4 vendor flips: buy there, sell on the AH" and row.gain == 140000 and "+ 1 more. Vendors stock only one or two" in row.sub
    ns.Reserve = L.eval("function() return 0 end")
    ns.SummaryText("Tarn Ember", 1500)                                      # (gold for one of them only)
    row = next(s.meta for s in ns.summaryModel.steps.values() if "endor flip" in s.meta.title)
    assert row.title.startswith("Vendor flip: ") and row.gain == 50000


def test_a_letter_is_what_the_other_character_lacks_and_sent_once(con, addons):  # noqa: F811
    # a bank mailed 18 Wool Cloth to a priest holding 59, and the priest's own page sold 48 of them
    WOOL = LEATHER
    need = lambda q: {"First Aid": {"from": 20, "capNow": 75, "stretchCap": 75, "matsNow": [{"item": WOOL, "qty": q, "vendor": False}]}}  # noqa: E731
    con.executemany("INSERT INTO character_xp (character, observed_at, level) VALUES (?, ?, ?)", [(c, T0, 10) for c in ("Lira Ember", "Tarn Ember", "Oro Ember", "Mira Ember")])
    inv = pd.DataFrame([("Lira Ember", "bank", WOOL, 59), ("Oro Ember", "bags", WOOL, 60), ("Mira Ember", "bags", WOOL, 50)],
                       columns=["character", "location", "item_id", "quantity"])
    prices = pd.DataFrame({"price": {WOOL: 100}, "DBRegionSaleAvg": {WOOL: 100}, "DBRegionSoldPerDay": {WOOL: 5000}, "name": {WOOL: "Wool Cloth"}})
    chars = {c: {} for c in ("Lira Ember", "Tarn Ember", "Oro Ember", "Mira Ember")}
    out = AL.plans(con, addons, chars, inv, {"Lira Ember": need(18), "Tarn Ember": need(80)}, [], prices, {}, None)
    todo = {c: [(t["kind"], t.get("to"), t["qty"]) for t in x["todo"]] for c, x in out.items()}
    assert todo["Oro Ember"] == [("mail", "Tarn Ember", 60)]                                       # (the most first)
    assert todo["Lira Ember"] == [("mail", "Tarn Ember", 20), ("sell", None, 21)]                  # (the rest of the 80, once; 18 kept)
    assert todo["Mira Ember"] == [("sell", None, 50)] and todo["Tarn Ember"] == []


def test_training_is_an_errand_near_the_cap_only():
    ranks = {186: [(150, 500, 50, 1)]}
    got = {r: AL.trainable({"Tarn Ember": {"Mining": {"rank": r, "max": 75}}}, ranks, {"Mining": 186}, {})[0] for r in (55, 66, 75)}
    assert [(got[r]["soon"], got[r]["capped"]) for r in (55, 66, 75)] == [(False, False), (True, False), (True, True)]


def _plan_of(data, level, money, lua=""):
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(data)
    L.execute(f"MOCK.level = {level}; UnitRace = function() return 'Tauren', 'Tauren', 6 end; MOCK.fire('ADDON_LOADED', 'Goldfang');"
              f" MOCK.fire('PLAYER_LOGIN'); GetMoney = function() return {money} end; {lua}")
    ns.SummaryText("Tarn Ember", money)
    return L, ns, [(s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values()]


def test_past_40_on_foot_riding_comes_first():
    # a 40 with 60g and no mount: "Epic mount at 60, 60g/1,046g" and not a word of the riding 100g buys now
    L, ns, steps = _plan_of(DATA, 45, 600000)
    m = ns.MountProgress()
    assert (m.first, m.target, m.short) == (True, 1000000, 400000) and "riding" not in str(steps).lower()
    L, ns, steps = _plan_of(DATA, 45, 1200000)
    assert steps[0][0] == "Learn riding and get your first mount" and "Mulgore 46.8, 61.9" in steps[0][1]
    L.execute("IsMounted = function() return true end")
    assert ns.MountProgress().level == 60                                   # (seen riding: the epic mount from here)
    assert not any("riding" in t for t, _ in _plan_of(DATA, 39, 1200000)[2])
    L, ns, _ = _plan_of(DATA, 45, 1200000, "UnitClass = function() return 'Paladin', 'PALADIN', 2 end")
    assert ns.RidingDue() is None  # (its class quest gives it)


def test_a_climbs_cost_leaves_out_what_you_hold():
    climb = DATA.replace("crafts = {}", "crafts = {}, profPlans = { ['Tarn Ember'] = { Leatherworking = { from = 55, milestones = { { skill = 75, "
                         "capital = 6000, net = -100, crafts = {}, mats = { { item = 2318, qty = 122, price = 40 } } } } } } }")
    assert not any("Leatherworking" in t for t, _ in _plan_of(climb, 20, 1000)[2])                # (60s of mats, 10s)
    L, ns, steps = _plan_of(climb, 20, 4000, "MOCK.counts[2318] = 126")
    assert next(s for t, s in steps if t == "Level Leatherworking to 75").startswith("Pays for itself · ~11s 20c of mats to buy")


def test_the_writs_worth_the_walk_are_a_step():
    # ~120g of them for a 60 with 500g, and only Details > Gold said so
    from tests.test_writs import PRICES, _boot
    _, ns = _boot(PRICES)
    pays = ns.WritsThatPay()
    all_ = ns.WritsWorth(10000000)
    ns.MinuteWorth = lambda *a: 0
    w = ns.WritsWorth(10000000)
    assert len(w.zones) == min(3, len(pays.zones)) and w.more == len(pays.zones) - len(w.zones)         # (a few zones at a time)
    assert w.n == sum(z.n for z in w.zones.values()) > 0 and ns.WritsWorth(1) is None                   # (your gold buys none)
    ns.MinuteWorth = lambda *a: 10000000
    assert ns.WritsWorth(10000000) is None and (all_ is None or all_.n <= pays.n)                      # (none worth a minute)


def test_the_gold_page_picks_the_better_of_grinding_and_gathering():
    # a 59 with Mining: "Worth grinding, ~6g an hour", with Thorium at ~20g an hour in the hour plan under it
    data = DATA.replace("crafts = {}", "crafts = {}, advice = { ['Tarn Ember'] = { options = {}, goal = { goalLevel = 60, target = 1, total = 1, gold = 1, "
                        "rates = { { label = 'Questing', gph = 10000 } } } } }, mobFarms = { ['Tarn Ember'] = { try = { { npc = 1, name = 'Ursa', zone = 'Winterspring', "
                        "gph = 60000, perKill = 2000, min = 57 } } } }")
    L, ns, steps = _plan_of(data, 59, 1000, "IsMounted = function() return true end")
    assert any(t == "Worth grinding: Ursa" for t, _ in steps)
    # (skinned too: the rate the hour plan and Mount money say. "11g 86s", "14g 54s" and "~15g an hour" for one farm)
    ns.FarmFor = L.eval("function() return { kind = 'mob', npc = 1, name = 'Ursa', gph = 80000, area = 618, skin = true } end")
    ns.SummaryText("Tarn Ember", 1000)
    sub_ = next(s.meta.sub for s in ns.summaryModel.steps.values() if s.meta.title == "Worth grinding: Ursa")
    assert "About 8g" in sub_ and "level 57 · kill and skin them" in sub_, sub_
    ns.FarmFor = L.eval("function() return { kind = 'M', name = 'Small Thorium Vein', gph = 200000, area = 618 } end")
    ns.SummaryText("Tarn Ember", 1000)
    titles = [s.meta.title for s in ns.summaryModel.steps.values()]
    assert "Worth mining: Small Thorium Vein" in titles and "Worth grinding: Ursa" not in titles


def test_the_gathering_pick_counts_the_nodes_there_are():
    # "Herbalism, best: Grave Moss, ~3g 10s/h": the most a node, in a dozen graveyards
    L, ns, _ = _plan_of(DATA, 28, 1000, "")
    L.execute("""local ns = ...; local rows = { Moss = { kind = 'H', need = 120, zones = { { area = 1, count = 4 } } },
      Kings = { kind = 'H', need = 125, zones = { { area = 1, count = 40 } } } }
      ns.qdb = { nodes = { Moss = '', Kings = '' } }; ns.NodeRow = function(n) return rows[n] end
      ns.NodeValue = function(n) return n == 'Moss' and 1200 or 600 end""", ns)
    pick = ns.GatherPick(28)[1]
    assert (pick.what, pick.gph) == ("Kings", 15000)


def test_a_gathering_run_counts_the_nodes_there_are():
    # "Gather Ghost Mushroom in The Hinterlands, 29g in 52 minutes": 25 an hour, where five are up at once
    L, ns, _ = _plan_of(DATA, 60, 1000, "IsMounted = function() return true end")

    def run(up):
        L.execute(f"""local ns = ...; ns.MyProfessions = function() return {{ {{ name = 'Herbalism', rank = 300 }} }} end
          ns.qdb = ns.qdb or {{}}; ns.qdb.farms = nil; ns.qdb.zoneLevel = {{ [47] = 48 }}; ns.qdb.nodeGph = {{ ['Ghost Mushroom'] = 250000 }}
          ns.qdb.nodes = {{ ['Ghost Mushroom'] = 'x' }}
          ns.NodeRow = function() return {{ kind = 'H', need = 245, zones = {{ {{ area = 47, count = {up}, x = 1, y = 1 }} }} }} end""", ns)
        return ns.FarmForNow(60)
    assert (run(5).gph, run(5).nodes) == (100000, 10) and run(20).gph == 250000


def test_a_veins_ore_is_not_the_loot_of_the_mob_with_its_number(tmp_path, monkeypatch):
    # "Farm Sickly Refugee in Silverpine Forest", for a Tin Ore a kill: a Tin Vein has the same number in the old data
    from wowgold import classicdb
    data = {"gameobject_template": [("2054", "3", "0", "18093"), ("2850", "3", "0", "77")],
            "gameobject_loot_template": [("18093", "2771", "100", "0", "1", "3"), ("18093", "2836", "66", "0", "1", "3"), ("18093", "1206", "1", "0", "1", "1"),
                                         ("77", "5", "100", "0", "-9", "1")]}
    cols = {"gameobject_template": ["entry", "type", "data0", "data1"]}
    assert classicdb.object_loot(data, cols) == {2054: {2771, 2836}} and classicdb.object_loot({}, {}) == {}


def _climbs(plans, ranks, counts=""):
    from tests.test_health import SETUP, load_addon
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); " + counts)
    live = ", ".join(f"{p} = {{ rank = {r}, max = 225 }}" for p, r in ranks.items())
    L.eval(f"function(ns) ns.LiveProfessions = function() return {{ {live} }} end ns.data.plan.profPlans = {{ [ns.PlayerName()] = {{ {plans} }} }} "
           "if ns.CraftKeepReset then ns.CraftKeepReset() end end")(ns)
    return L, ns


def test_the_ore_a_climb_smelts_is_kept():
    # "Post Iron Ore x29" on one page, "Smelt Iron Bar x29" from it on the next
    way = "{ prof = 'Mining', recipes = { { item = 3575, inputs = { { item = 2772, qty = 1 } } } }, buy = { { item = 2772, per = 1, price = 300 } } }"
    plan = ("Blacksmithing = { from = 150, milestones = { { skill = 200, net = -1, capital = 9, steps = {}, mats = { "
            "{ item = 3575, qty = 20, price = 400, make = " + way + "%s } } } } }")
    keep = lambda extra="", held=0: _climbs(plan % extra, {"Blacksmithing": 150}, f"MOCK.counts[2772] = 29; MOCK.counts[3575] = {held}")  # noqa: E731
    _, ns = keep()
    assert ns.CraftKeep(ns.PlayerName())[0][2772] == 20                                     # (of 29, what the bars take)
    _, ns = keep(held=15)
    assert ns.CraftKeep(ns.PlayerName())[0][2772] == 5                                      # (15 bars held)
    _, ns = keep(", buyOver = { item = 2772, each = 900 }")
    assert ns.CraftKeep(ns.PlayerName())[0][2772] is None                                   # (the ore sells for more: post it)


def test_the_climb_that_pays_most_comes_first():
    # it took whichever the data had first: "Level Cooking to 150", with Blacksmithing's +7g 86s a page away
    plan = ("Cooking = { from = 1, milestones = { { skill = 50, net = -5, capital = 100 } } }, Tailoring = { from = 1, milestones = { { skill = 50, net = -50, "
            "capital = 450 } } }, Leatherworking = { from = 1, milestones = { { skill = 50, net = -20, capital = 300 } } }")
    _, ns = _climbs(plan, {"Cooking": 1, "Tailoring": 1, "Leatherworking": 1})
    got = lambda cash: [x.prof for x in ns.ProfNextSteps(ns.PlayerName(), cash).values()]  # noqa: E731
    assert got(500) == ["Tailoring"] and got(1000) == ["Tailoring", "Leatherworking"] and got(100) == ["Cooking"]


def test_a_character_sells_nothing_its_climb_is_made_of():
    plan = {"Blacksmithing": {"from": 150, "milestones": [{"skill": 150, "mats": [{"item": 9, "qty": 5}]}, {"skill": 200, "mats": [
        {"item": 3575, "qty": 20, "own": {"recipes": [{"item": 3575, "inputs": [{"item": 2772, "qty": 1}]}]}}, {"item": 2880, "qty": 6, "vendor": True},
        {"item": 2841, "qty": 10, "make": {"recipes": [{"item": 2841, "out": 2, "inputs": [{"item": 2840, "qty": 1}, {"item": 3576, "qty": 1}]},
                                                       {"item": 3576, "inputs": [{"item": 2771, "qty": 1}]}]}}]}]}}
    got = AL.climb_keep(plan, {3575: 5, 2772: 29, 2840: 9, 2771: 38})
    assert got == {3575: 20, 2880: 6, 2841: 10, 2772: 15, 2840: 5, 2771: 5}
    plan["Blacksmithing"]["milestones"][1]["mats"][0]["buyOver"] = {"item": 2772}
    assert 2772 not in AL.climb_keep(plan, {2772: 29})


def test_a_level_from_the_mount_a_climb_gets_only_whats_over_it():
    # a 39 with 80g of the 100g (33g more to come from quests) was to put 32g into Blacksmithing
    L, ns = _climbs("", {"Cooking": 1})

    def share(level, gold, to_come, target=1000000):
        L.eval(f"""function(ns) MOCK.money = {gold}; UnitLevel = function() return {level} end; ns.MountMoney = function() return true end
          ns.MountProgress = function() return {{ level = 40, target = {target}, have = {gold}, gold = {gold}, toCome = {to_come},
            short = math.max(0, {target} - {gold} - {to_come}) }} end end""")(ns)
        got = ns.CraftShareNow()
        return round(got[0], 3) if got else None
    assert share(39, 800000, 320000) == 0.15 and share(39, 800000, 0) == 0.05       # (12g over the mount; short of it)
    assert share(30, 800000, 0) == 0.333 and share(30, 800000, 320000) == 0.333     # (time yet to sell what's made)
    assert share(30, 2500000, 0) == 0.6 and share(30, 800000, 1200000) is None      # (all of it free)


def test_what_a_craft_uses_stays_in_the_bags():
    # a Shadowgem taken out of the bank for a craft, then "Vendor instead: Shadowgem x1"; and spare ore taken out of the
    # bank, then the same "take 16" again
    L, ns = _climbs("", {"Cooking": 1}, "MOCK.counts[2771] = 3")
    f = L.eval("function(ns, bags, left, spare) ns.SpareOf = function() return spare end return ns.SpareInBags(2771, { left = function() return left end }, bags) end")
    assert f(ns, 1, 2, 2) == 0 and f(ns, 3, 2, 2) == 2 and f(ns, 2, 3, 1) == 1


def test_where_to_mine_starts_with_your_zone_and_your_level():
    # a dwarf of 10 in Dun Morogh was sent to Westfall for copper first; "gives skill to 51", where it's green, not gray
    L, ns = _climbs("", {"Cooking": 1})
    L.eval("""function(ns) ns.qdb = ns.qdb or {}; ns.qdb.nodes = { ['Copper Vein'] = 'x' }; ns.qdb.zoneLevel = { [40] = 14, [1] = 8, [405] = 35 }
      UnitLevel = function() return 10 end; ns.PlayerWorld = function() end; ns.MyArea = function() return 1 end
      ns.NodeRow = function() return { kind = 'M', need = 1, zones = { { area = 405, count = 40 }, { area = 40, count = 33 }, { area = 1, count = 28 } } } end end""")(ns)
    ns.Side = L.eval("function() return 'A' end")
    assert [z.area for z in ns.GatherNode("M", 30).zones.values()] == [1, 40, 405]
    # (the other side's own lands: a Tauren of 10 was sent to Teldrassil for Mageroyal. 2026-12-24, the play review)
    ns.Side = L.eval("function() return 'H' end")
    assert [z.area for z in ns.GatherNode("M", 30).zones.values()] == [405]


def test_the_mounts_shortfall_counts_the_spells_on_the_way():
    # a level 1 warrior with the addon alone was "~12g short" of the 100g, its spells to 40 (~41g) never mentioned
    L, ns = _climbs("", {"Cooking": 1})
    L.eval("""function(ns) UnitLevel = function() return 10 end; UnitClass = function() return 'Warrior', 'WARRIOR' end
      ns.qdb = ns.qdb or {}; ns.qdb.train = { WARRIOR = '8:100,10:1000,12:50000,38:150000,40:900000,42:70000' }
      ns.GuideGoldToCome = function() return 800000 end end""")(ns)
    assert tuple(ns.GoldToCome(40)) == (600000, 200000)      # (12 and 38: not what's learned, nor 40's, the mount first)
    L.eval("function(ns) ns.GuideGoldToCome = function() return 100000 end end")(ns)
    assert ns.GoldToCome(40)[0] == -100000                   # (the spells cost more than the quests pay)
    # 2026-12-24, the play review: the ones due by now and not learned count too (at 60 none did, ~26g still to buy)
    ns.TrainMissing = L.eval("function(upTo) return { { level = 12, cost = 30000 }, { level = 20, cost = 20000 } } end")
    ns.SpellsDueReset()
    assert ns.GoldToCome(40)[0] == -150000


def test_a_small_spend_after_a_surplus_isnt_a_shortfall():
    # the owner's 32: 6g over the mount by the companion's projection, 42s spent since, and "~42s 03c short"
    L, ns = _climbs("", {"Cooking": 1})
    goal = L.table_from({"goalLevel": 40, "target": 1082000, "total": 645156, "gold": 428000, "projected": 1141772, "short": 0})
    L.eval("function(ns) UnitLevel = function() return 32 end; GetMoney = function() return 423797 end; ns.session = { startMoney = 428000 } end")(ns)
    n = ns.GoalNow(goal, "Tarn Ember")
    assert n.total < 645156 and n.short == 0
    L.eval("function(ns) GetMoney = function() return 328000 end end")(ns)      # (10g spent: 4g of it over)
    assert abs(ns.GoalNow(goal, "Tarn Ember").short - 40228) < 5


def test_writs_are_for_zones_the_guide_goes_to():
    L, ns = _climbs("", {"Cooking": 1})
    L.eval("""function(ns) UnitLevel = function() return 32 end; ns.MinuteWorth = function() return 1 end; ns.MyArea = function() return 1 end
      local function z(a) return { area = a, rows = { { f = { gain = 9000, cost = 100 } } } } end
      ns.WritsThatPay = function() return { zones = { z(10), z(405), z(267) } } end
      ns.GuideOn = function() return true end; ns.GuideZonesLeft = function() return { [405] = true } end end""")(ns)
    assert [z.area for z in ns.WritsWorth(100000).zones.values()] == [405]
    L.eval("function(ns) UnitLevel = function() return 60 end end")(ns)        # (at 60: wherever they pay)
    assert len(list(ns.WritsWorth(100000).zones.values())) == 3


def test_an_asking_price_isnt_what_a_slow_item_sells_for():
    # 4 vendor recipes "+29g 68s" by their asking prices, on a realm with no sale averages; they sell for 12g
    import pandas as pd
    from wowgold import analytics as AN
    from wowgold import opportunities as O
    assert list(AN.asked_share(pd.Series([0.1, 0.5, 2.9, float("nan")]))) == [0.41, 0.81, 1.0, 1.0]
    assert 25000 < O.vendor_asked(87499, 2500) < 35000 and O.vendor_asked(10000, 4000) == 7500


def test_a_recipe_that_pays_for_itself_in_a_week_is_a_step():
    # an alchemist of 60 with 650g: Arcanite Bar, 7g to learn and ~40g a week, was only in a table two pages away
    L, ns = _climbs("", {"Cooking": 1})
    earn = [{"item": 1, "name": "Fire Oil", "skill": 100, "spell": 11, "known": True, "profit": 100000, "per_week": 9, "weekly": 900000},
            {"item": 2, "name": "Arcanite Bar", "skill": 275, "spell": 12, "profit": 113600, "per_week": 3.6, "weekly": 406000,
             "buy": {"where": "ah", "item": 77, "name": "Recipe: Transmute Arcanite", "price": 68200}},
            {"item": 3, "name": "Essence of Water", "skill": 275, "spell": 13, "fee": 5000000, "profit": 36700, "per_week": 100, "weekly": 3670000},
            {"item": 4, "name": "Flask of Doom", "skill": 300, "spell": 14, "fee": 100, "profit": 36700, "per_week": 200, "weekly": 7340000},
            {"item": 5, "name": "Flask of Supreme Power", "skill": 250, "spell": 15, "cost": 174900, "profit": 13900, "per_week": 74, "weekly": 10236060,
             "buy": {"where": "ah", "name": "Recipe: Flask of Supreme Power", "price": 999999}}]
    L.eval("""function(ns, earn) local me = ns.PlayerName(); ns.data.plan.profPlans = { [me] = { Alchemy = { from = 280, earn = earn } } }
      ns.LiveProfessions = function() return {} end end""")(ns, L.table_from(earn, recursive=True))
    ns.SummaryText(ns.PlayerName(), 6500000)
    got = [s.meta for s in ns.summaryModel.steps.values() if str(s.meta.key).startswith("learn:")]
    assert [m.title for m in got] == ["Learn Arcanite Bar"]
    assert "Recipe: Transmute Arcanite (6g 82s, on the AH)" in got[0].sub and "~34g 08s a week if you make 3" in got[0].sub
    # with a cooldown one's sold before the next: gold for one's mats is enough, and the pace is said
    earn[1].update(cooldown=172800, cost=300000)
    L.eval("function(ns, earn) ns.data.plan.profPlans[ns.PlayerName()].Alchemy.earn = earn end")(ns, L.table_from(earn, recursive=True))
    ns.SummaryText(ns.PlayerName(), 500000)
    got = [s.meta for s in ns.summaryModel.steps.values() if str(s.meta.key).startswith("learn:")]
    assert "~40g 90s a week if you make one every 2 days" in got[0].sub
    assert ns.VendorFlipWaits(77) and not ns.VendorFlipWaits(78)   # (the vendor's one is to learn, not to sell on as well)


def test_a_run_overseas_counts_the_way_there():
    # "Mine Iron Deposit in Ashenvale", an hour of it, to a mage standing in Redridge with iron near too
    L, ns, _ = _plan_of(DATA, 28, 1000)

    def run(level, near):
        L.execute(f"""local ns = ...; ns.MyArea = function() return 44 end; ns.GuideLegAreas = function() return {{}} end
          ns.ArrowBearing = function(w) if w.area == 331 then return nil, nil, 'on another continent' end return 900 end
          ns.MyProfessions = function() return {{ {{ name = 'Mining', rank = 300 }} }} end; ns.NodeValue = nil or function() return 0 end
          ns.qdb = ns.qdb or {{}}; ns.qdb.farms = nil; ns.qdb.zoneLevel = {{ [331] = {level}, [11] = {level} }}
          ns.qdb.nodeGph = {{ ['Iron Deposit'] = 26000 }}; ns.qdb.nodes = {{ ['Iron Deposit'] = 'x' }}
          ns.NodeRow = function() return {{ kind = 'M', need = 125, zones = {{ {{ area = 331, count = 30, x = 1, y = 1 }},
            {{ area = 11, count = {near}, x = 1, y = 1 }} }} }} end""", ns)
        return ns.FarmForNow(level).area
    assert run(28, 24) == 11 and run(28, 15) == 331                         # (30 veins across the sea are worth 20 here)
    assert run(60, 24) == 331                                               # (at 60 you're there for hours)


def test_a_trainer_in_this_zone_is_a_step():
    # Artisan Skinning's trainer stood in the zone, at 200 of 225, and only the Professions page said so
    L, ns = _climbs("", {"Skinning": 200})

    def titles(area, rank=200):
        L.eval(f"""function(ns) ns.LiveProfessions = function() return {{ Skinning = {{ rank = {rank}, max = 225 }} }} end
          ns.ProfessionRankInfo = function() return {{ ready = true, name = 'Artisan', cap = 300, how = 'trainer' }} end
          ns.NearestService = function() return {{ area = {area}, who = 'Kulleg Stonehorn', x = 1, y = 1 }} end; ns.MyArea = function() return 357 end end""")(ns)
        ns.SummaryText(ns.PlayerName(), 100000)
        return [s.meta.title for s in ns.summaryModel.steps.values()]
    assert "Train Artisan Skinning" in titles(357)
    assert "Train Artisan Skinning" not in titles(17)                       # (a walk for 25 more points: not yet)
    assert "Train Artisan Skinning" in titles(17, 225)                      # (at the cap: nothing more is learned till you do)


def test_the_plan_page_has_riding_before_the_epic_mount():
    # on foot at 45 with 60g: "Epic mount at 60: 6%", with the riding 40g away not on the page
    data = DATA.replace("crafts = {}", "crafts = {}, advice = { ['Tarn Ember'] = { options = {}, goal = { name = 'Epic mount', level = 45, goalLevel = 60, "
                        "target = 10000000, total = 600000, gold = 600000 } } }")
    L, ns, _ = _plan_of(data, 45, 600000)
    rows = [(r.header or r.title, r.pill) for r in ns.P.routeItems("Tarn Ember").values()]
    i = [h for h, _ in rows].index("First: riding, at 40")
    assert rows[i + 1] == ("60g 00s of 100g 00s", "40g 00s short") and rows[i + 2][0].startswith("Epic mount")
    L.execute("IsMounted = function() return true end")
    ns.MountProgress()
    assert not any(r.header == "First: riding, at 40" for r in ns.P.routeItems("Tarn Ember").values())


def test_what_sells_for_less_than_its_mats_is_still_posted():
    # Copper Bracers sell for 48c and cost 6s 13c to make: held for 6s 45c for good, with the climb's cost counting the sale
    from wowgold.addon import post_floor
    assert post_floor(48, vendor_sell=17, craft_profit=-572) == 39
    assert post_floor(1000, craft_profit=50) == 948                         # (one that pays: never under its cost)


def test_a_bank_character_keeps_what_the_climb_mails_for(con, addons):  # noqa: F811
    # the main's page: "Mail from your alts: Tin Ore x12 (Bank Ember)"; the bank's: "Sell Tin Ore x12"
    from wowgold import alts as AL
    way = {"prof": "Mining", "recipes": [{"item": 3576, "inputs": [{"item": ORE, "qty": 1}]}]}
    plan = {"Tarn Ember": {"Blacksmithing": {"from": 100, "matsNow": [], "milestones": [
        {"skill": 125, "net": -1, "capital": 9, "steps": [], "mats": [{"item": 3576, "qty": 12, "price": 400, "make": way}]}]}}}
    inv = pd.DataFrame([("Bank Ember", "bank", ORE, 20)], columns=["character", "location", "item_id", "quantity"])
    price = pd.DataFrame({"price": [500.0], "DBRegionSaleAvg": [500.0], "DBRegionSoldPerDay": [900.0], "name": ["Tin Ore"]}, index=[ORE])
    todo = AL.plans(con, addons, {"Tarn Ember": {}}, inv, plan, [], price, {}, None)["Bank Ember"]["todo"]
    got = {(t["kind"], t["qty"]) for t in todo if t.get("item") == ORE}
    assert ("mail", 12) in got and ("sell", 20) not in got


def test_the_mounts_farm_is_the_best_there_is():
    # a 60 told "121 h of Rock Stalker at 3g an hour", with a 6g an hour farm on the same page
    data = DATA.replace("crafts = {}", "crafts = {}, mobFarms = { ['Tarn Ember'] = { try = { { npc = 1, name = 'Winterfall Ursa', zone = 'Winterspring', "
                        "gph = 62800, perKill = 2000, min = 57 } } } }")
    L, ns, _ = _plan_of(data, 60, 5000000, "IsMounted = function() return true end")
    ns.FarmFor = L.eval("function() return { kind = 'mob', name = 'Rock Stalker', gph = 32000, area = 139 } end")
    assert (ns.MountFarm(60).name, ns.MountProgress().farm.name) == ("Winterfall Ursa", "Winterfall Ursa")
    ns.PickpocketBRD = L.eval("function() return { gph = 450000 } end")
    assert ns.MountFarm(60).kind == "pockets" and ns.MountFarm(60, True).name == "Rock Stalker"      # (no place known: not for the arrow)


def test_a_climb_that_pays_can_go_a_little_over_your_max():
    # 1s 20c over the max on Medium Leather held up two steps of a climb worth 1g 52s
    plan = ("Blacksmithing = { from = 100, milestones = { { skill = 125, net = %d, capital = 900, steps = { { item = 1, n = 12, from = 100, to = 125, "
            "reagents = { { item = 2319, qty = 1 } } } }, mats = { { item = 2319, qty = 12, price = 100 } } } } }")
    rooms = []
    for net in (-4800, 4800):
        L, ns = _climbs(plan % net, {"Blacksmithing": 100})
        ns.SetCraftBuy(ns.PlayerName(), "Blacksmithing", 125)
        rows = ns.CraftBuys(ns.PlayerName())
        rows = rows[0] if isinstance(rows, tuple) else rows
        rooms.append(rows[1].room)
    assert rooms[0] > 0 and rooms[1] == 0


def test_a_class_quest_in_a_zone_far_over_you_waits():
    # a paladin of 10 in Dun Morogh: "A Taste of Darkness · Duskwood | now"
    L, ns, _ = _plan_of(DATA, 10, 900)
    L.execute("local ns = ...; ns.qdb = ns.qdb or {}; ns.qdb.zoneLevel = { [10] = 28, [38] = 16 }", ns)
    if not ns.ZoneOver:
        pytest.skip("the guide isn't loaded here")
    assert (ns.ZoneOver(10, 10), ns.ZoneOver(38, 10), ns.ZoneOver(10, 18), ns.ZoneOver(None, 10)) == (18, None, None, None)


def test_what_a_climbs_page_uses_is_kept():
    # halfway through a batch of an earlier plan: "Post Tin Ore x38" beside "make Tin Bar x17" from it
    plan = ("Blacksmithing = { from = 100, milestones = { { skill = 125, net = -1, capital = 900, steps = { { item = 1, n = 12, from = 100, to = 125, "
            "reagents = { { item = 2319, qty = 1 } } } }, mats = { { item = 2319, qty = 12, price = 100 } } } } }")
    L, ns = _climbs(plan, {"Blacksmithing": 100})
    real = ns.ProfNext
    L.execute(f"local ns = ...; local real = ns.ProfNext; ns.ProfNext = function(...) local nx = real(...); if nx then nx.reserved = {{ [{ORE}] = 17 }} end return nx end", ns)
    ns.CraftKeepReset()
    keep = ns.CraftKeep(ns.PlayerName())
    keep = keep[0] if isinstance(keep, tuple) else keep
    assert real and keep[ORE] == 17 and keep[2319] == 12


def test_starter_trainers_are_for_starters():
    # a hunter of 20 in the Barrens sent to the Valley of Trials, whose trainer stops at level 6
    got = {}
    for level in (5, 20):
        L, ns, _ = _plan_of(DATA, level, 900)
        L.execute("""local ns = ...
          ns.qdb = ns.qdb or {}; ns.qdb.svc = { ClassHunter = "3154@H@Jen'shan@14:42.8,69.3#3171@H@Thotar@14:51.9,43.5" }
          ns.WorldPos = function(p) return 1, p.x * 10, p.y * 10 end; ns.PlayerWorld = function() return 1, 428, 693 end; ns.WalkFrom = nil
          ns.ServicePlacesReset()""", ns)
        w = ns.NearestService("ClassHunter", True)
        w = w[0] if isinstance(w, tuple) else w
        got[level] = w.who if isinstance(w.who, str) else w.who.name
    assert got == {5: "Jen'shan", 20: "Thotar"}


def test_what_a_climb_uses_is_not_posted_for_another_mats_sake():
    # Light Leather x46 on the Post list, and "Kept for Leatherworking: Light Leather 46" under it
    plan = ("Leatherworking = { from = 100, milestones = { { skill = 125, net = -1, capital = 900, steps = { { item = 1, n = %d, from = 100, to = 125, "
            "reagents = { { item = 2318, qty = 1 } } } }, mats = { { item = 2318, qty = %d, price = 30 }, "
            "{ item = 2319, qty = 5, price = 90, buyOver = { item = 2318 } } } } } }")
    left = []
    for n in (60, 6):
        L, ns = _climbs(plan % (n, n), {"Leatherworking": 100})
        L.execute(f"MOCK.counts[{LEATHER}] = 46")
        ns.CraftKeepReset()
        left.append(sum(x.qty for x in ns.BuyOverHeld().values() if x.item == LEATHER))
    assert left[0] == 0 and left[1] == 40


def test_writs_that_near_enough_pay_for_the_mount_are_named():
    # 40g short of riding with 36g of writs on the same page
    L, ns, _ = _plan_of(DATA, 40, 600000, "IsMounted = function() return false end")
    L.execute("local ns = ...; ns.WritsThatPay = function() return { n = 52, gain = 360000, cost = 1, zones = {} } end", ns)
    m = L.table_from({"level": 40, "short": 400000, "have": 600000, "target": 1000000})
    said = ns.MountHoursWords(m)
    assert "Craftsman's Writs could pay about 36g" in said and "52 writs" in said
    assert "Writs" not in (ns.MountHoursWords(L.table_from({"level": 60, "short": 400000, "have": 0, "target": 1})) or "")


def test_a_starting_valleys_quests_are_its_zones():
    # a new orc's list: a level 5 and a level 6 quest, the ones beside it under "Other zones"
    from tests.test_memory_pass import load
    L, ns = load("Horde")
    here = ns.ScanAvailableQuests(1, "Durotar", True)
    here = here[0] if isinstance(here, tuple) else here
    assert "Your Place in the World" in [q.name for q in here.values()]


def test_another_characters_gold_pays_for_the_mount():
    # 38g short of riding, told to post her loot for it, with 585g on another character
    L, ns, _ = _plan_of(DATA, 40, 600000, "IsMounted = function() return false end")
    L.execute("local ns = ...; ns.data.plan.gold = { ['Oro Ember'] = 5850000, ['Bank Ember'] = 500000 }; ns.CanMail = function() return true end", ns)
    m = L.table_from({"level": 40, "short": 380000, "have": 620000, "target": 1000000})
    assert ns.MountDonor(m) == "Oro Ember has 585g: 38g of it by mail pays for the rest. "
    L.execute("local ns = ...; ns.CanMail = function(c) return c == 'Bank Ember' end", ns)   # (50g: it would be left with 12g)
    assert ns.MountDonor(m) == ""


def test_only_what_you_can_spare_and_is_worth_it_is_called_to_post():
    # "Risen: Herb Baked Egg +625%, post now", for a few copper; and Linen Cloth to post that a climb was made of
    import pandas as pd

    from wowgold.addon import on_the_move
    inv = pd.DataFrame([(1, "Tarn", "bags", 3), (2, "Tarn", "bags", 20), (2, "Bank Ember", "bank", 60), (3, "Tarn", "bags", 10),
                        (4, "Tarn", "auctions", 50)], columns=["item_id", "character", "location", "quantity"])
    got = on_the_move(inv, {1: 40, 2: 100, 3: 500, 4: 900}, {2: 30, 3: 10})
    assert got == {2: (50, ["Bank Ember", "Tarn"])}   # (an egg's pennies, the climb's ten and what's already up: not named)


def test_a_hunters_arrows_are_never_spare(tmp_path):
    # "Risen: Feathered Arrow +17%, post the 159 now"; a hunter shoots them
    import sqlite3

    import pandas as pd

    from wowgold import addon
    con = sqlite3.connect(":memory:")
    con.executescript("""CREATE TABLE items (item_id INTEGER, item_class TEXT); INSERT INTO items VALUES (3464, 'Projectile'), (2840, 'Trade Goods');
        CREATE TABLE addon_characters (character TEXT, class TEXT); INSERT INTO addon_characters VALUES ('Lira', 'HUNTER'), ('Tarn', 'WARRIOR');""")
    inv = pd.DataFrame([(i, c, "bags", 100) for i in (3464, 2840) for c in ("Lira", "Tarn")], columns=["item_id", "character", "location", "quantity"])
    left = addon.without_ammo(con, inv)
    assert sorted(zip(left["item_id"], left["character"])) == [(2840, "Lira"), (2840, "Tarn"), (3464, "Tarn")]
    for cls, spare in (("HUNTER", 0), ("WARRIOR", 100)):
        L, ns, _ = _plan_of(DATA, 20, 900)
        L.execute(f"UnitClass = function() return 'x', '{cls}' end; C_Item.GetItemInfoInstant = function(i) return i, '', '', '', 1, i == 3464 and 6 or 7, 0 end; "
                  "MOCK.counts[3464] = 100")
        assert ns.SpareOf(3464, None) == spare


def test_the_gold_page_does_not_wait_for_the_guides_first_pass():
    # asked for its steps at login, the guide worked its whole route out in that one frame
    L, ns, _ = _plan_of(DATA.replace("plan = { flags", "plan = { advice = { ['Tarn Ember'] = { goal = { goalLevel = 40 }, options = {} } }, flags"), 30, 900)
    asked = L.eval("""function(ns)
      local n = 0
      ns.GuideOn = function() return true end; ns.GuideWarming = function() return true end
      ns.GuideSteps = function() n = n + 1; return { { title = 'Accept a quest' } } end
      ns.SummaryText(ns.PlayerName(), GetMoney())
      local warm = n; ns.GuideWarming = function() return false end
      ns.SummaryText(ns.PlayerName(), GetMoney())
      return warm, n end""")(ns)
    assert asked[0] == 0 and asked[1] > 0


def test_what_another_character_needs_from_the_bank_is_fetched(gold):
    # a bank character: "post Stranglekelp x30" from the bags, "mail 12", and the 12 in the bank no step named
    steps = gold({LEATHER: 3}, {LEATHER: 40, ORE: 20})                    # 4 to mail to Oro
    bank = next(s for t, s in steps if t == "Take from the bank")
    post = next((s for t, s in steps if t == "Post on the AH"), "")
    assert "Light Leather x1 to mail" in bank and "Light Leather" not in post       # (the bags' 3 stay for the letter)
    steps = gold({LEATHER: 10}, {ORE: 20})
    assert "to mail" not in next(s for t, s in steps if t == "Take from the bank")  # (enough in the bags)


def test_what_is_kept_for_crafting_is_said():
    # 98 Thick Leather and 26 Rugged Leather held back for a climb, and nothing on the Gold page about them
    L, ns, _ = _plan_of(DATA, 30, 900)
    said = L.eval("""function(ns, n)
      MOCK.counts[2318] = n; ns.CraftKeep = function() return { [2318] = 90 }, { [2318] = 'Leatherworking' } end
      local text; for _, it in ipairs(ns.GoldItems()) do if it.title == 'Kept for your professions' then text = it.sub end end
      return text end""")
    assert "Light Leather x40, worth ~" in said(ns, 40)
    assert said(ns, 2) is None                                                      # (a few silver: not worth a line)


def test_a_trainer_across_the_sea_is_named():
    # a Horde engineer in Tirisfal: "Visit the Engineering trainer for Expert (45s)", who's in Orgrimmar, and not where
    L, ns, _ = _plan_of(DATA, 34, 900)
    where = L.eval("""function(ns, cont)
      ns.qdb = ns.qdb or {}
      local rows = "8736@AH@Buzzek@440:52.3,27.7#11017@H@Roxxik@1637:76.2,25.2#5174@A@Springspindle@1537:68.5,43.5"
      ns.qdb.svc = { Engineering = rows, ["Engineering Journeyman"] = rows, ["Engineering Expert"] = rows }
      ns.ZoneName = function(a) return ({ [440] = "Tanaris", [1637] = "Orgrimmar", [1537] = "Ironforge" })[a] end
      ns.WorldPos = function(p) return 1, p.x * 10, p.y * 10 end; ns.WalkFrom = nil
      ns.PlayerWorld = function() if cont then return cont, 400, 400 end end
      ns.ServicePlacesReset()
      return ns.TrainerWhere("Engineering", "Engineering trainer for Expert") end""")
    assert where(ns, 0) == "Orgrimmar 76.2, 25.2, across the sea"
    assert where(ns, None) == "Orgrimmar 76.2, 25.2"                               # (inside a dungeon: not known)
    assert where(ns, 1) in ("Orgrimmar 76.2, 25.2", "Tanaris 52.3, 27.7")


def test_skinning_is_advised_for_the_beasts_you_fight():
    # Skinning 285 at level 52: "skin what you kill (Heavy Hide, Medium Hide)", the rule's two bands the wrong way round
    from wowgold.addon import skin_reach, skins_for
    from wowgold.gathersim import skin_need
    assert all(skin_need(int(skin_reach(r))) <= r < skin_need(int(skin_reach(r)) + 1) for r in range(20, 301, 5))
    names = {2318: "Light Leather", 2319: "Medium Leather", 4234: "Heavy Leather", 4304: "Thick Leather", 8170: "Rugged Leather",
             4232: "Medium Hide", 4235: "Heavy Hide", 8154: "Scorpid Scale"}
    lv = {2318: 10, 2319: 20, 4234: 30, 4304: 40, 8170: 50, 4232: 20, 4235: 30, 8154: 45}
    price = {2318: 34, 2319: 95, 4234: 247, 4304: 551, 8170: 1329, 4232: 564, 4235: 770, 8154: 1800}
    spd = dict.fromkeys(names, 900)
    now, nxt = skins_for(285, 52, list(names), lv, names, price, spd)
    assert [names[i] for i in now[:2]] == ["Rugged Leather", "Thick Leather"] and 4232 not in now and not nxt
    now, nxt = skins_for(120, 24, list(names), lv, names, price, spd)
    assert names[now[0]] == "Medium Leather" and nxt[4234] == 150
    now, _ = skins_for(60, 40, list(names), lv, names, price, spd)                 # (behind on skill: what it can skin)
    assert [names[i] for i in now] == ["Light Leather"]


def test_a_spider_is_no_farm_to_skin(monkeypatch):
    # "Farm Wildthorn Stalker in Ashenvale: 52 min, kill and skin them", a spider, to a hunter of 20: every beast was
    # counted as having a skin of its level's leather
    import sqlite3
    from wowgold import activity as ACT
    from wowgold import classicdb as C
    from wowgold import questdb as DB
    from wowgold import questie as Q
    con = sqlite3.connect(":memory:")
    con.executescript(C.SCHEMA)
    con.executemany("INSERT INTO classic_npc VALUES (?,?,20,21,0,20,1)", [(1, "Wildthorn Stalker"), (2, "Rabid Dire Wolf")])
    con.execute("INSERT INTO classic_skins VALUES (2, 2318, 1.1)")
    for obj, name, fn in ((C, "ensure", lambda c: True), (Q, "available", lambda a: True), (Q, "_meta", lambda a: {}), (Q, "_row", lambda m, k: None),
                          (Q, "npc", lambda a, n: {"rank": 0, "zone": 331, "min": 20, "max": 21, "name": None}),
                          (DB, "_spawns", lambda v, cap: {331: [(1, 1)] * 10}), (ACT, "vendor_sells", lambda c, a: {}),
                          (MF, "_values", lambda c, a: ({2318: 300}, None)), (MF, "estimate_values", lambda v, a: v),
                          (MF, "depth", lambda p: {}), (MF, "an_hour", lambda *a: 600)):
        monkeypatch.setattr(obj, name, fn)
    got = {m["name"]: m["skin"] for m in MF.level_farms(con, "x", "H")[20]}
    assert got == {"Wildthorn Stalker": 0, "Rabid Dire Wolf": int(1.1 * 300 * MF.FARM_KPH)}


def test_the_best_beast_to_skin_says_when_you_can():
    # level 20, Skinning 125: "Skinning | best: Young Panther | you have it", a cat of 30 that needs 150
    L, ns, _ = _plan_of(DATA, 20, 900)
    need = L.eval("""function(ns)
      ns.qdb = ns.qdb or {}; ns.qdb.nodes = ns.qdb.nodes or {}
      ns.qdb.farms = { H = { [21] = "1@Wolf@100@50@17:1,1", [30] = "2@Young Panther@100@900@33:1,1" } }
      for _, g in ipairs(ns.GatherPick(20)) do if g.name == 'Skinning' then return g.what .. ' ' .. g.need end end end""")(ns)
    assert need == "Young Panther 150"


def test_a_quest_that_only_sends_you_here_is_passed_over():
    # a paladin of 40 in Stormwind sent to Ironforge for the quest that sends you to Duthorian Rall, in Stormwind, who
    # gives the mount's quest without it
    pytest.importorskip("lupa")
    from tests.test_guide import _cls_boot, _cq
    here = {"n": [10], "o": [], "i": []}                                              # (Longhorn: Thousand Needles)
    head = {**_cq("Go and see Longhorn", 40, 11, next=671), "finish": here}             # (from Thork, in the Barrens)
    shown = {}
    for name, obj in (("sent", {}), ("does", {"n": [22]})):
        L, ns = _cls_boot("z400 a100 c100 t100 z17 k1 a670 z400 k1 t670 a671 t671", {670: {**head, "obj": obj}, 671: _cq("The Tome", 40, 10)}, 40)
        shown[name] = [s.title for s in ns.GuideSteps(6).values()]
    assert "Accept The Tome" in shown["sent"] and "Accept Go and see Longhorn" not in shown["sent"]
    assert "Accept Go and see Longhorn" in shown["does"] and "Accept The Tome" not in shown["does"]
    # and with the quest it leads to not one the guide has: it stays, wherever you are (it went from the list in the zone
    # it sends you to, and the guide flew a level 23 there and back five times; 2-3 h of the play-through to 60)
    L, ns = _cls_boot("z400 a100 c100 t100 z17 k1 a670 z400 k1 t670", {670: {**head, "obj": {}}, 671: _cq("The Tome", 40, 10)}, 40)
    assert "Accept Go and see Longhorn" in [s.title for s in ns.GuideSteps(6).values()]
    # nor well under the mount's level: the errand is on the route's way there (a warlock 1.2 h slower to 60)
    low = {**_cq("Go and see Longhorn", 25, 11, next=671), "finish": here, "obj": {}}
    L, ns = _cls_boot("z400 a100 c100 t100 z17 k1 a670 z400 k1 t670 a671 t671", {670: low, 671: _cq("The Tome", 25, 10)})
    assert "Accept Go and see Longhorn" in [s.title for s in ns.GuideSteps(6).values()]


def test_the_shared_table_stays_under_the_size_that_doubles_it():
    # over 1,024 names a Lua table is given 2,048 slots, 40 KB more: the rest are kept behind it, read and set as one
    L, ns, _ = _plan_of(DATA, 20, 900)
    got = L.eval("""function(ns) local n, more = 0, getmetatable(ns).__index
      for _ in pairs(ns) do n = n + 1 end
      local k = next(more); local was = more[k]
      ns[k] = 'set'; local a = ns[k]; ns[k] = nil; local b = ns[k]; ns[k] = was
      return n .. ' ' .. tostring(a) .. ' ' .. tostring(b) .. ' ' .. tostring(ns[k] == was) end""")(ns).split()
    assert int(got[0]) <= 1024 and got[1:] == ["set", "nil", "true"]


def test_a_posting_rule_from_old_prices_is_left_out(con):  # noqa: F811
    # rules worked out from two-day-old prices held a third of the owner's goods over today's cheapest listing
    import time
    from wowgold import postrules as PR
    con.execute("INSERT INTO apphelper_blocks (tag, realm, download_time, n_rows, run_id) VALUES ('T', 'US', ?, 1, 1)", (int(time.time()) - 3600,))
    assert not PR._old_prices(con)
    con.execute("UPDATE apphelper_blocks SET download_time = ?", (int(time.time()) - 2 * 86400,))
    assert PR._old_prices(con) and PR.rules(con, "x") == {}


def test_the_tooltip_says_the_post_tabs_own_minimum():
    L, ns, _ = _plan_of(DATA, 20, 900)
    said = L.eval("""function(ns) ns.data.items[2592] = { p = 160, fl = 128 }
      ns.postRules = { [2592] = "208\\t340\\t570\\t0\\tx\\ty" }; ns.VendorPrice = function() return 33 end
      for _, l in ipairs(ns.TooltipLines(2592) or {}) do if l[1] == 'Post at least' then return l[2] .. ' ' .. ns.Floor(2592) end end end""")(ns)
    assert "2s 08c" in re.sub(r"\|c\w{8}|\|r", "", str(said)) and str(said).endswith("208"), said


def test_what_the_post_tab_holds_isnt_a_step_to_post():
    L, ns, _ = _plan_of(DATA, 20, 900)
    ok = L.eval("""function(ns, mn, live) ns.data.items[2592] = { p = 160, fl = 128 }
      ns.LivePrice = function() return live end; ns.postRules = mn and { [2592] = mn .. "\\t340\\t570\\t0\\tx\\ty" } or {}
      return ns.PostOK(2592) end""")
    assert ok(ns, 208, None) is False   # (your own min over the last price: the AH panel holds it)
    assert ok(ns, None, None) is None and ok(ns, 100, None) is None and ok(ns, 208, 210) is True


ZONES = """ns.qdb = ns.qdb or {}; ns.qdb.zoneLevel = { [1537] = 60, [8] = 40, [130] = 15 }"""


def test_a_capital_is_never_too_dangerous_and_a_far_higher_zone_is():
    # Ironforge's quests are level 60: a dwarf of 10 was kept from the class quest there, half an hour more to 60
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("local ns = ...; " + ZONES, ns)
    assert ns.ZoneOver(1537, 10) is None and ns.ZoneLevel(1537) is None
    assert ns.ZoneOver(8, 15) == 30 and ns.ZoneOver(130, 10) is None and ns.ZoneOver(8, 30) is None
    # Moonglade is safe and a druid's to teleport to: Bear Form's quests waited till 45, 3 h more to 60
    L.eval("function(ns) ns.qdb.zoneLevel[493] = 55 end")(ns)
    assert ns.ZoneOver(493, 10) == 45
    L.execute("UnitClass = function() return 'Druid', 'DRUID', 11 end")
    assert ns.ZoneOver(493, 10) is None


def test_no_trainer_in_a_zone_far_over_you():
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("local ns = ...; " + ZONES + """
      ns.qdb.svc = { ClassShaman = "3344@H@Kardris Dreamseeker@1637:38.8,36.4#986@H@Haromm@8:48.2,57.9" }
      ns.Side = function() return "H" end; ns.PlayerWorld = function() return 0, 0, 0 end
      ns.WorldPos = function(t) return t.area == 8 and 0 or 1, 10, 10 end; UnitLevel = function() return LEVEL end; LEVEL = 15""", ns)
    where = L.eval("function(ns, lv) LEVEL = lv; ns.ServicePlacesReset(); return ns.TrainerWhere('ClassShaman') end")
    L.execute("local ns = ...; ns.ZoneName = function(a) return a == 8 and 'Swamp of Sorrows' or 'Orgrimmar' end", ns)
    assert where(ns, 15) == "Orgrimmar 38.8, 36.4, across the sea"   # (it said the Swamp of Sorrows, 25 levels over)
    assert where(ns, 36).startswith("Swamp of Sorrows")


def test_only_what_a_quest_wants_is_kept_from_the_ah():
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("""local ns = ...; ns.QuestLogEntries = function() return { { id = 7 } } end
      ns.Quest = function(q) return { obj = { [3] = { 2592 } }, counts = COUNTS } end; COUNTS = { [2592] = 4 }
      ns.CraftKeep = function() return {} end; ns.ForOthers = function() return {} end; MOCK.counts[2592] = 20; ns.GuideSoonItems = nil""", ns)
    assert ns.QuestNeedsItem(2592) is True and ns.QuestKeep(2592) == 4 and ns.SpareOf(2592, None) == 16
    # (and its tooltip says why: 26 Runecloth in the bank, 1g 20s, no step to sell it and not a word of the reason)
    L.execute("""local ns = ...; ns.data.items[2592] = { p = 100 }; local q = ns.Quest
      ns.Quest = function(id) local Q = q(id); Q.name = 'Wool for All'; return Q end""", ns)
    assert ns.KeptWhy(2592) == "4 for the quest Wool for All" and ns.KeptWhy(2318) is None
    L.execute("local ns = ...; ns.CraftKeep = function() return { [2592] = 30 } end", ns)
    assert ns.KeptWhy(2592) == "4 for the quest Wool for All, for your crafting"
    L.execute("COUNTS = nil; MOCK.fire('QUEST_ACCEPTED')")
    assert ns.SpareOf(2592, None) == 0   # (the data doesn't say how many: all kept)


def test_a_vendor_recipe_one_of_yours_has_isnt_told_again():
    # the vendor has one: bought, it was still the step, for every character
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("""local ns = ...; ns.PlanOld = function() return false end; ns.IsBank = function() return false end
      ns.data.plan.vendorFlips = { { item = 6346, buy = 400, stock = 1, sell = 15000, profit = 13000, spd = 3, where = { { map = 1454, x = 53, y = 38 } } } }""", ns)
    n = lambda: len(ns.VendorFlips(100000))
    assert n() == 1
    for busy, free in (("ns.db.held = { ['Lira Ember'] = { bags = {}, bank = { [6346] = 1 } } }", "ns.db.held = nil"),
                       ("ns.db.auctions = { ['Lira Ember'] = { { item = 6346, status = 'active', qty = 1, expires = time() + 60 } } }", "ns.db.auctions = {}"),
                       ("ns.db.purchases = { { t = time() - 60, i = 6346, q = 1, s = 'vendor' } }", "ns.db.purchases[1].t = time() - 8000"),
                       ("ns.db.vendorOut = { [6346] = time() - 60 }", "ns.db.vendorOut[6346] = time() - 8000")):
        L.execute("local ns = ...; " + busy, ns)
        assert n() == 0, busy
        L.execute("local ns = ...; " + free, ns)
        assert n() == 1, free


def test_a_herbalist_has_a_rate_as_a_miner_does(monkeypatch):
    # the companion's window said "not rated yet" to a herbalist the game sent to Demonsage at 55g an hour
    from wowgold import advisor as AD, gathering_ref as GR
    monkeypatch.setattr(AD.A, "_skillup", lambda addons: ({}, {}))
    monkeypatch.setattr(AD, "_price_maps", lambda con: ({785: 100, 3356: 900, 3369: 90000}, {}, {}, {}))
    at = lambda rank: AD.opt_herbs(None, "Tarn", {"Tarn": {"Herbalism": {"rank": rank}}}, None)
    assert at(100).title.startswith("Pick Mageroyal") and at(1) is None          # (nothing priced it can pick)
    o = at(150)   # (not Grave Moss, though it's worth most: too few of them for an hour)
    assert o.title == "Pick Kingsblood (and level Herbalism for free)"
    assert abs(o.gph - GR.herb_value("Kingsblood", {3356: 900}) * AD.NODES_PER_HOUR_DEDICATED) < 1
    assert AD.opt_herbs(None, "Tarn", {"Tarn": {"Mining": {"rank": 100}}}, None) is None


def test_a_profession_the_steps_level_isnt_an_investment_too():
    # "Level Tailoring to 75 · nothing to buy", and under it "Level Tailoring to 75 as an investment, ~99s of mats up front"
    data = DATA.replace("crafts = {}", "crafts = {}, advice = { ['Tarn Ember'] = { goal = { goalLevel = 60 }, options = { "
                        "{ key = 'invest:Tailoring', title = 'Tailoring', verdict = 'consider', why = 'It pays.' }, "
                        "{ key = 'invest:First Aid', title = 'First Aid', verdict = 'consider', why = 'It pays.' } } } }")
    L, ns, _ = _plan_of(data, 20, 1000)
    titles = lambda: [x.title for x in _items(L, ns, "BestWaysItems") if x.title]
    L.execute("local ns = ...; ns.summaryModel = { steps = {} }", ns)
    assert titles() == ["Tailoring", "First Aid"]
    L.execute("local ns = ...; ns.summaryModel = { steps = { { meta = { key = 'prof:Tailoring75' } } } }", ns)
    assert titles() == ["First Aid"]
    L.execute("local ns = ...; ns.summaryModel = { steps = { { meta = { key = 'prof:First Aid150' } } } }", ns)
    assert titles() == ["Tailoring"]


def _items(L, ns, fn):
    return list(L.eval("function(ns, fn) local t = {}; ns[fn](t); return t end")(ns, fn).values())


def test_mats_are_mailed_for_the_next_points_not_the_whole_way(con, addons):  # noqa: F811
    # a level 57 with 65s was to mail 19 Mageweave Cloth to a tailor of 49, who can use it from 140
    mile = lambda skill, item, qty: {"skill": skill, "mats": [{"item": item, "qty": qty}]}
    plans = {"Tarn Ember": {"Tailoring": {"from": 50, "capNow": 150, "stretchCap": 150,
             "matsNow": [{"item": 2318, "qty": 80, "vendor": False}],
             "milestones": [mile(75, 2592, 10), mile(100, 2592, 10), mile(150, 2318, 80)]}}}
    con.executemany("INSERT INTO character_xp (character, observed_at, level) VALUES (?, ?, ?)", [("Tarn Ember", T0, 18), ("Lira Ember", T0, 57)])
    prices = pd.DataFrame({"price": {2318: 500, 2592: 100}, "DBRegionSaleAvg": {2318: 500, 2592: 100},
                           "DBRegionSoldPerDay": {2318: 5000, 2592: 5000}, "name": {2318: "Mageweave Cloth", 2592: "Wool Cloth"}})
    inv = pd.DataFrame([("Lira Ember", "bags", 2318, 40), ("Lira Ember", "bags", 2592, 40)], columns=["character", "location", "item_id", "quantity"])
    def mails(crafts=()):
        out = AL.plans(con, addons, {"Tarn Ember": {}, "Lira Ember": {}}, inv, plans, list(crafts), prices, {}, None)
        return [(t["item"], t["qty"], t["sub"]) for t in out["Lira Ember"]["todo"] if t["kind"] == "mail"]
    assert mails() == [(2592, 20, "For Tailoring 50 to 100")]
    # ...nor what a trade supplies vendor sells ("Mail Simple Wood x10 to Tarn Ember")
    plans["Tarn Ember"]["Tailoring"]["milestones"][0]["mats"][0]["vendor"] = True
    assert mails() == [(2592, 10, "For Tailoring 50 to 100")] or mails() == []
    plans["Tarn Ember"]["Tailoring"]["milestones"][0]["mats"][0]["vendor"] = False
    # ...nor for a craft its maker's own page drops as not worth the time
    craft = lambda profit: {"name": "Robe", "who": "Tarn Ember", "profit": profit, "suggest": 1, "reagents": [{"item": 2318, "qty": 3}]}
    assert 2318 not in [m[0] for m in mails([craft(20)])] and (2318, 3, "For crafting Robe") in mails([craft(9000)])
    # ...nor for one that brings in less than the letter takes of your time ("Mail Raw Brilliant Smallfish x7, for crafting Fish Bowl", +1s 8c)
    assert 2318 not in [m[0] for m in mails([craft(5000)])]


def test_the_minutes_worth_is_the_same_in_both():
    L, ns, _ = _plan_of(DATA, 20, 900)
    for lv in (1, 14, 30, 47, 60):
        assert AL.minute_worth(lv) == pytest.approx(ns.MinuteWorth(lv))


def test_gold_toward_the_goal_leaves_what_the_steps_buy():
    # "Mail 287g 80s to Ed Elm, keeps 20s here" under two steps that buy 19g of recipes and writs
    L, ns, _ = _plan_of(DATA, 20, 900)
    t = L.eval("""{ kind = "gold", goal = true, to = "Lira", value = 100000, keep = 2000, title = "Mail 10g to Lira", sub = "Toward the goal; keeps 20s 00c here" }""")
    ns.goldSpoken = 30000
    now = ns.AltErrandNow(t)
    assert now.value == 70000 and now.keep == 32000 and "7g" in now.title and "keeps 3g 20s" in now.sub
    ns.goldSpoken = 95000
    assert ns.AltErrandNow(t) is None
    t.goal = None
    assert ns.AltErrandNow(t).value == 100000   # (a training fee is sent whole)


def test_what_todays_crafts_use_isnt_mailed_too():
    # "Craft 10 Basic Campfire Kit" and "Mail Simple Wood x10 to Tarn Ember", of the same ten
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("MOCK.counts[2318] = 10")
    t = L.eval("{ kind = 'mail', item = 2318, qty = 10, to = 'Lira', title = 'Mail Light Leather x10 to Lira', sub = 'For x', value = 100 }")
    assert ns.AltErrandNow(t).qty == 10
    ns.craftsUse = L.eval("function() return 6 end")
    assert ns.AltErrandNow(t).qty == 4 and ns.AltErrandNow(t).title == "Mail Light Leather x4 to Lira"
    ns.craftsUse = L.eval("function() return 10 end")
    assert ns.AltErrandNow(t) is None


def test_the_trainer_inside_a_dungeon_has_a_place():
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("local ns = ...; ns.qdb = ns.qdb or {}; ns.qdb.svc = { ['Enchanting Journeyman'] = '' }", ns)
    assert "Uldaman" in ns.TrainerWhere("Enchanting", "Visit the Enchanting trainer for Artisan (5g 00s 00c)")


def test_a_rank_taught_inside_a_dungeon_sends_you_there_not_to_the_nearest_trainer():
    # "Train Artisan now: Mot Dawnstrider, Thunder Bluff", who teaches Journeyman; and the climb's page began past the cap
    L, ns, _ = _plan_of(DATA, 40, 900)
    L.execute("""local ns = ...
      ns.ProfessionRankInfo = function(p) return { name = 'Artisan', ready = true, due = true, level = 35, skill = 200, cap = 300, how = 'trainer' } end
      ns.NearestService = function() return { who = 'Mot Dawnstrider', area = 1638 }, 10 end""", ns)
    line = ns.ProfessionTrainerLine(L.eval("{ name = 'Enchanting', rank = 225, max = 225 }"))
    assert "Uldaman" in line.text and "Mot" not in line.text
    assert "Mot" in ns.ProfessionTrainerLine(L.eval("{ name = 'Mining', rank = 225, max = 225 }")).text


def test_a_miner_between_two_veins_still_has_one_to_go_to():
    # Mining 227: Mithril gave its last yellow point at 225, the next vein needs 230
    L, ns, _ = _plan_of(DATA, 60, 900)
    L.execute("""local ns = ...
      ns.qdb = ns.qdb or {}; ns.qdb.nodes = { ['Mithril Deposit'] = 1, ['Iron Deposit'] = 1, ['Small Thorium Vein'] = 1 }
      ns.PlayerWorld = function() end
      local need = { ['Mithril Deposit'] = 175, ['Iron Deposit'] = 125, ['Small Thorium Vein'] = 230 }
      ns.NodeRow = function(n) return { kind = 'M', need = need[n], zones = { { area = 3, count = 10, x = 1, y = 1 } } } end""", ns)
    assert ns.GatherNode("M", 227).name == "Mithril Deposit"
    assert ns.GatherNode("M", 232).name == "Small Thorium Vein"


def test_a_dear_rank_waits_till_what_comes_after_it_pays():
    # 5g of a level 35's 12g for Artisan Enchanting, "do": its next 25 points cost 45g more, and the mount is at 40
    G = 10000
    climb = lambda net, capital=0: {"from": 225, "milestones": [{"skill": 225, "net": 0}, {"skill": 250, "net": net, "capital": capital}]}
    waits = lambda *a: AL.rank_waits(*a)
    assert "to 250" in waits("Enchanting", 35, "HUNTER", 12 * G, climb(45 * G), 5 * G)
    assert waits("Enchanting", 60, "HUNTER", 60 * G, climb(45 * G), 5 * G) is None                 # (they can pay for it)
    assert "mount" in waits("Leatherworking", 40, "HUNTER", 16 * G, climb(-60 * G, 400 * G), 5 * G)   # (pays, with 400g of mats)
    assert waits("Leatherworking", 40, "HUNTER", 16 * G, climb(-60 * G, 9 * G), 5 * G) is None
    assert waits("Leatherworking", 40, "PALADIN", 16 * G, climb(-60 * G, 400 * G), 5 * G) is None   # (its class quest gives it)
    assert waits("Mining", 35, "HUNTER", 12 * G, climb(45 * G), 5 * G) is None and waits("Enchanting", 35, "HUNTER", 12 * G, None, 5 * G) is None
    assert waits("Enchanting", 20, "HUNTER", 3 * G, climb(9 * G), 5000) is None                     # (a cheap rank isn't weighed)
    # gathering's Artisan opens what grows in zones for 40 and up: "Train Herbalism, 5g" to a level 27 with 7g
    assert "level 40" in waits("Herbalism", 27, "WARRIOR", 7 * G, None, 5 * G)
    assert waits("Herbalism", 27, "WARRIOR", 60 * G, None, 5 * G) is None and waits("Mining", 41, "WARRIOR", 7 * G, None, 5 * G) is None


def test_farms_to_try_are_no_more_than_two_levels_over():
    assert MF.TRY_LEVELS == (-2, 2)   # (a level 44 was sent to "level 46-48" at its own level's pace)


def test_a_flip_worth_pennies_isnt_a_best_way_to_make_gold():
    # a level 60 with 288g: "Best ways to make gold now: Flip underpriced listings, +11s 97c", and nothing else
    from tests.test_addon_lua import load_addon as load
    L, ns = load("GoldfangData = {}")
    L.execute("""local ns = ...
      function UnitLevel() return 60 end
      ns.PlayerName = function() return 'Tarn' end
      FLIP = { key = 'flip', title = 'Flip underpriced listings', gold = 1197, capital = 7313, verdict = 'consider', why = 'Some.' }
      HERB = { key = 'gather', title = 'Pick Fadeleaf', gold = 27436, gph = 27436, hours = 1, verdict = 'do', why = 'Good.', confidence = 'estimate' }
      ns.data = { plan = { advice = { Tarn = { options = { FLIP, HERB } } } } }""", ns)
    rows = lambda: [(x.title, x.value) for x in _items(L, ns, "BestWaysItems") if x.title]
    assert rows() == [("Pick Fadeleaf", "~2g 70s/h, est.")]   # (and an estimate isn't told to the copper: ~2g 74s 36c/h)
    L.execute("FLIP.gold = 50000")
    assert len(rows()) == 2


def test_the_mount_line_says_when_the_gold_goes_to_another():
    # "288g of 1,000g by level 60" under "Mail 270g to Ed Elm"
    L, ns, _ = _plan_of(DATA, 58, 2880000, "IsMounted = function() return true end")
    L.execute("""local ns = ...; ns.db.settings.mountMoney = true
      ns.data.plan.altPlans = ns.data.plan.altPlans or {}
      ns.data.plan.altPlans['Tarn Ember'] = { todo = { { kind = 'gold', goal = true, to = 'Lira Ember', value = 2703126, title = 'Mail', sub = '' } } }""", ns)
    subs = [x.sub for x in ns.GoldItems().values() if x.title and "by level 60" in x.title]
    assert len(subs) == 1 and subs[0].startswith("270g of it goes to Lira Ember first")
    L.execute("local ns = ...; ns.data.plan.altPlans['Tarn Ember'].todo = {}", ns)
    assert not any("goes to" in (x.sub or "") for x in ns.GoldItems().values() if x.title and "by level 60" in x.title)
    L.execute("local ns = ...; local m = { level = 60, target = 1e7, have = 2880000, gold = 2880000, goods = 0, toCome = 0, short = 7120000, hours = 10, "
              "farm = { kind = 'mob', name = 'Wolf', gph = 712000 } }; ns.MountProgress = function() return m end", ns)
    short = lambda: [x.title for x in ns.GoldItems().values() if str(x.title).endswith(" short")]  # noqa: E731
    without = short()
    L.execute("local ns = ...; ns.data.plan.altPlans['Tarn Ember'].todo = { { kind = 'gold', goal = true, to = 'Lira Ember', value = 2703126, title = 'Mail', sub = '' } }", ns)
    g = lambda t: int(t[0].strip("~").split("g")[0].replace(",", ""))  # noqa: E731
    assert g(short()) - g(without) in (270, 271)   # (the 270g mailed away is short too)
    L.execute("local ns = ...; ns.data.plan.altPlans['Tarn Ember'].todo = {}", ns)
    assert short() == without


def test_a_vendor_who_pays_as_much_is_said_for_other_characters_too(con, addons, monkeypatch):  # noqa: F811
    # "Bo Elm: Sell Khadgar's Whisker x20, on the AH" and, once logged in on Bo Elm, "Vendor instead: Khadgar's Whisker x20"
    from wowgold import analytics as AN
    monkeypatch.setattr(AN, "vendor_sells", lambda *a, **k: {3358: 175, 2592: 33})
    prices = pd.DataFrame({"price": {3358: 187, 2592: 400}, "DBRegionSaleAvg": {3358: 187, 2592: 400},
                           "DBRegionSoldPerDay": {3358: 5000, 2592: 5000}, "name": {3358: "Khadgar's Whisker", 2592: "Wool Cloth"}})
    inv = pd.DataFrame([("Lira Ember", "bags", 3358, 20), ("Lira Ember", "bank", 2592, 40)], columns=["character", "location", "item_id", "quantity"])
    con.executemany("INSERT INTO character_xp (character, observed_at, level) VALUES (?, ?, ?)", [("Tarn Ember", T0, 18), ("Lira Ember", T0, 49)])
    todo = AL.plans(con, addons, {"Tarn Ember": {}, "Lira Ember": {}}, inv, {}, [], prices, {}, None)["Lira Ember"]["todo"]
    assert [(t["title"], t["sub"], t["value"]) for t in todo] == [
        ("Sell Wool Cloth x40", "On the AH (in the bank)", 15200),
        ("Sell Khadgar's Whisker x20", "To a vendor, who pays as much as the AH", 3500)]


def test_an_alts_gold_for_the_deposits_is_a_step_you_can_read():
    # "Mail 3g 68s 00c from Ed Umber (has 288g 00s 00c) to Till Umber for deposits. It comes back as things sell.", all of it a title
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("""local ns = ...
      ns.data.plan.gold = { ['Oro Ember'] = 2880000 }; ns.CanMail = function() return true end
      ns.PostQueue = function() return {}, { { item = 2318, qty = 60, value = 100000, deposit = 5000 } }, 0, {}, {}, {}, {} end""", ns)
    ns.SummaryText("Tarn Ember", 900)
    got = [(s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values() if str(s.meta.key).startswith("fund:")]
    assert got == [("Have Oro Ember mail you 50s 00c", "For the auction house deposits on Light Leather x60. It comes back as they sell.")]
    # ...and where the other's own page mails it more: that letter, not one of 10s beside it
    L.eval("function(ns) ns.data.plan.altPlans['Lira Ember'] = { todo = { { kind = 'gold', to = 'Tarn Ember', value = 321500 } } } end")(ns)
    ns.SummaryText("Tarn Ember", 900)
    got = [(s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values() if str(s.meta.key).startswith("fund:")]
    assert got == [("Have Lira Ember mail you 32g 15s", "It's on Lira Ember's own list. It covers the auction house deposits on Light Leather x60 too.")]


def test_neither_sides_guards_are_a_farm(monkeypatch):
    # "Worth grinding: Stonard Grunt, about 7g 16s an hour", to a dwarf: a Horde town's guard
    rows = {"X-Npc-1-S": {1: "Stonard Grunt", 13: "H"}, "X-Npc-2-S": {1: "Winterfall Ursa"}}
    monkeypatch.setattr(MF.Q, "_meta", lambda addons: None)
    monkeypatch.setattr(MF.Q, "_row", lambda meta, key: rows.get(key))
    assert MF.townsfolk(None, 1) and not MF.townsfolk(None, 2) and not MF.townsfolk(None, 3)


def test_a_craft_of_many_mats_must_be_worth_the_shopping():
    # one Goblin Rocket Boots, five things to buy or make for it, "+97s" to a level 60
    def crafts(n, gain, level):
        mats = ", ".join("{ item = %d, qty = 1, price = 100 }" % (9000 + i) for i in range(n))
        items = "".join(", [%d] = { p = 100, fl = 90, dp = 5, s = 50 }" % (9000 + i) for i in range(n))
        data = DATA.replace("items = { ", "items = { [6214] = { p = 90000, fl = 200, dp = 5, s = 50 }" + items + ", ", 1).replace(
            "crafts = {}", 'crafts = { { name = "Boots", item = 6214, profit = %d, suggest = 1, who = "Tarn Ember", reagents = { %s } } }' % (gain, mats))
        L, ns, _ = _plan_of(data, level, 1000000)
        ns.KnowsRecipe = L.eval("function() return true end")
        return ns, sum(e.n for e in ns.BuildPlan(1000000, "Tarn Ember").crafts.values())
    ns, _ = crafts(1, 1, 60)
    worth = ns.MinuteWorth()
    two = int(worth * 2.5)                                         # (2.5 minutes' worth: one trip to the AH is 1.5)
    assert crafts(1, two, 60)[1] == 1 and crafts(6, two, 60)[1] == 0
    assert crafts(6, int(worth * 4.5), 60)[1] == 1


def test_a_climb_todays_sales_pay_for_is_named_and_says_so():
    # 126 Light Leather in the bags, and no word of the points they pay for
    climb = DATA.replace("crafts = {}", "crafts = {}, profPlans = { ['Tarn Ember'] = { Leatherworking = { from = 55, milestones = { { skill = 75, "
                         "capital = 6000, net = -100, crafts = {}, mats = { { item = 4231, qty = 60, price = 100 } } } } } } }")
    assert not any("Leatherworking" in t for t, _ in _plan_of(climb, 20, 1000)[2])
    steps = _plan_of(climb, 20, 1000, "MOCK.counts[2770] = 40")[2]
    assert next(s for t, s in steps if t == "Level Leatherworking to 75") == (
        "Pays for itself · ~60s 00c of mats to buy, once the sales above come in · click: what to make and buy")


def test_a_zone_of_three_hand_ins_isnt_the_best_gold_a_level():
    from wowgold import questroute as QR
    rows = {i: {"xp": 100, "gold": 3000, "money": 3000, "reward": 0, "killGold": 0, "kills": 0, "own": False, "boss": i == 9} for i in range(1, 10)}
    v = type("V", (), {"quest": lambda self, q: rows.get(q)})()
    sec = {"source": "guide", "name": "x", "lo": 50, "hi": 52}
    got = QR._section(v, sec, [1, 2, 3, 9], lambda level: 100000)
    assert got["quests"] == 3 and got["perLevel"] == 9000 / QR.LEAST_LEVELS          # (not 300g: 0.003 of a level; no world boss's)


def test_the_faires_vendors_are_no_vendor_flip(con, addons, monkeypatch):  # noqa: F811
    # "Enchanted Leather, Elwynn Forest", to a Horde hunter: Darkmoon Faire's, there one week a month
    from tests.test_opportunities import RECIPE, _region, _vendor_data
    from wowgold import opportunities as O
    _vendor_data(addons, monkeypatch)
    con.execute("INSERT INTO items(item_id, name, purchase_price, sell_price, status) VALUES (?, 'Pattern', 2500, 625, 200)", (RECIPE,))
    _region(con, RECIPE, DBMarket=50000, DBRegionMarketAvg=50000, DBRegionSaleAvg=50000, DBRegionSoldPerDay=1.6, DBRegionSaleRate=0.6)
    assert [w["npc"] for w in O.vendor_flips(con, addons, 0.2, faction="H")[0]["where"]] == [5002]
    monkeypatch.setattr(O, "FAIRE", range(5002, 5003))
    assert O.vendor_flips(con, addons, 0.2, faction="H") == []


def test_what_todays_crafts_use_isnt_fetched_from_the_bank_to_mail():
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("""local ns = ...; ns.ForOthers = function() return { [2318] = 10 } end
      C_Item.GetItemCount = function(_, bank) return bank and 10 or 0 end""", ns)
    plan = lambda left: L.eval(f"{{ left = function() return {left} end }}")   # noqa: E731
    got = ns.BankToMail(plan(10))
    got = got[0] if isinstance(got, tuple) else got
    before = [(x.item, x["qty"]) for x in got.values()]
    got = ns.BankToMail(plan(4))
    got = got[0] if isinstance(got, tuple) else got
    assert before == [(2318, 10)] and [(x.item, x["qty"]) for x in got.values()] == [(2318, 4)]


def test_a_ranks_level_is_the_same_on_every_page():
    # "Train Herbalism, Journeyman (5s)" on a level 8's Gold page, "Journeyman at level 10" on the Professions page
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    from wowgold import skillup as S
    L, ns = load_addon("")
    L.execute("MOCK.level = 8")
    info = lambda prof, rank, cap: ns.ProfessionRankInfo(L.eval(f"{{ name = '{prof}', rank = {rank}, max = {cap} }}"))   # noqa: E731
    assert info("Herbalism", 75, 75).ready and info("Skinning", 60, 75).ready and not info("Tailoring", 75, 75).ready
    T = {"TrainerRanks": {182: [[150, 500, 50, 0], [225, 5000, 125, 0], [300, 50000, 200, 0]], 197: [[150, 450, 50, 10], [300, 50000, 200, 0]]}}
    S._rank_levels(T)
    assert [r[3] for r in T["TrainerRanks"][182]] == [0, 10, 25] and [r[3] for r in T["TrainerRanks"][197]] == [10, 35]
    for prof, line in (("Herbalism", 182), ("Tailoring", 197)):
        for cap, _, skill, level in T["TrainerRanks"][line]:
            assert info(prof, skill, cap - 75).level == level


def test_what_a_craft_earns_a_week_is_what_one_player_makes():
    # Dragonbreath Chili: "~239/wk, +71g 69s/wk" on the crafting page, "~20g 93s a week if you make 70" on the Gold page
    from wowgold import profplan as P
    r = {"item": 1, "sale": 4000, "vendor": 0, "lost": 0, "q": 1, "cost": 800, "th": [200, 200, 220, 240], "fee": None}
    got = P.earnings({5: r}, {1: "Chili"}, {1: 342.0})[0]
    assert got["per_week"] == P.WEEK_MAKE == 70 and got["weekly"] == got["profit"] * 70
    assert P.earnings({5: r}, {1: "Chili"}, {1: 20.0})[0]["per_week"] == 14
    # (two ways to one product, "Essence of Water" twice in the list: its best. 2026-12-24, the play review)
    two = P.earnings({5: r, 6: {**r, "cost": r["cost"] * 0.5}}, {1: "Chili"}, {1: 342.0})
    assert [x["spell"] for x in two] == [6]


def test_a_tooltip_names_the_mobs_you_can_hunt_first():
    # "Gold Ore: drops from Hahk'Zor 1%, Lady Szallah 0%, Smoldar 0%": three rares, two of them at nothing
    from wowgold.questdb import farm_first
    rows = {"X-Npc-1-S": {1: "Hahk'Zor", 6: 4}, "X-Npc-2-S": {1: "Pack Kodo"}, "X-Npc-3-S": {1: "Ansirem", 13: "AH"}, "X-Npc-4-S": {1: "Apothecary Faustin"},
            "X-Npc-5-S": {1: "Szallah"}, "X-Npc-6-S": {1: "Yours"}, "X-Npc-7-S": {1: "Hatchling"}}
    spawns = {2: 30, 4: 1, 5: 9, 6: 2, 7: 40}
    rated = [(0.93, 4, 0), (0.5, 3, 0), (0.3, 1, 0), (0.25, 2, 0), (0.1, 6, 1), (0.004, 5, 0), (-1.0, 7, 2)]
    got = [n for _, n, _ in farm_first(rated, lambda k: rows.get(k) or {}, lambda n: spawns.get(n, 0))]
    assert got == [6, 2, 4, 1, 7]


def test_a_recipe_is_worth_learning_when_its_first_week_pays_for_it():
    # "Worth learning: Greenhouse (+22s 74c each, recipe ~16g 79s 92c)", two of which one player sells a day
    from wowgold.addon import worth_learning
    row = lambda spell, name, profit, sold, recipe: {"spell": spell, "name": name, "learnable_by": "Tarn Ember", "profit": profit, "thin_market": False,   # noqa: E731
                                                     "output_qty": 1, "region_sold_per_day": sold, "recipe_item_price": recipe}
    cm = pd.DataFrame([row(1, "Greenhouse", 2274, 21, 167992), row(2, "Phoenix Bindings", 5614, 1, None), row(3, "Gift of Arthas", 2419, 146, 8250),
                       row(4, "Demon Slaying", 3338, 80, None)])
    assert list(worth_learning(cm, {4: [10000, 250]}, {"Tarn Ember": 55})["name"]) == ["Demon Slaying", "Gift of Arthas"]
    assert "Phoenix Bindings" in list(worth_learning(cm, {}, {"Tarn Ember": 18})["name"])


def _cancel(sold, under, left=20):
    """The Cancel tab on Tin Ore x20 at 3s, with `under` listed at 2s 50c and `sold` a day"""
    import tests.test_ah_panel as T
    old = T.DATA
    T.DATA = old.replace("[2771] = { p = 250, fl = 200, dp = 5 }", "[2771] = { p = 250, fl = 200, dp = 5, s = %s }" % sold)
    assert T.DATA != old
    try:
        L, ns, label, calls = T.open_ah(T.AH)
    finally:
        T.DATA = old
    L.execute("MOCK.owned = { { auctionID = 55, itemKey = { itemID = 2771 }, quantity = 20, status = 0, buyoutAmount = 300, timeLeftSeconds = %d } }" % (left * 3600))
    ns.AHTab("cancel")
    L.execute("MOCK.fire('OWNED_AUCTIONS_UPDATED')")
    ns.AHClick()
    L.execute("MOCK.ah[2771] = { { unitPrice = 250, quantity = %d, numOwnerItems = 0 } }; MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)" % under)
    return label(), T.strip(L.execute("return GoldfangAHFrame.list:GetText()"))


def test_an_auction_that_sells_soon_anyway_isnt_canceled_for_a_few_under_it():
    # 5 Tin Ore listed under yours, 400 sold a day: canceling lost the deposit and a trip for nothing
    label, text = _cancel(400, 5)
    assert label == "Nothing left to do here" and "only 5 listed under yours and about 400 sell a day" in text
    assert _cancel(400, 500)[0].startswith("Cancel Tin Ore x20")          # (a day's sales under yours: they won't get to it)
    assert _cancel(400, 5, left=1)[0].startswith("Cancel Tin Ore x20")    # (an hour left)
    assert _cancel(3, 1)[0].startswith("Cancel Tin Ore x20")              # (sells slowly: the cheapest one goes)


def test_the_best_spot_has_an_hour_behind_it():
    # "best" on Ashenvale for 36 minutes' grinding; and "Fishing 0.0 h, 0c" as somewhere gold came from
    from tests.test_gold import _ITEMS, _TOWN, _boot
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      ns.data.plan = ns.data.plan or {}
      ns.data.plan.review = { days = 7, sources = { { label = 'Questing', hours = 2, gold = 500, gph = 250 }, { label = 'Fishing', hours = 0.01, gold = 0 } },
        spots = { { zone = 'Ashenvale', hours = 0.6, gph = 300 }, { zone = 'The Barrens', hours = 2, gph = 200 } } }""", ns)
    got = L.eval("""function(ns) local out = {}
      for _, d in ipairs((ns.P).weekItems()) do out[#out + 1] = (d.title or '') .. '=' .. (d.pill or '') end
      return table.concat(out, ' ') end""")(ns)
    assert "Ashenvale=little data" in got and "The Barrens=best" in got and "Questing=" in got and "Fishing" not in got


def test_the_hour_has_no_posting_thats_worth_less_than_its_five_minutes():
    # "Post what's in your bags on the AH, 5 min: 1s 12c" (two Light Hides) before a farm that brings 3s in them
    from tests.test_price_snapshot import _boot, LINEN
    L, ns = _boot(region=1)
    L.execute(f"MOCK.counts[{LINEN}] = 20; MOCK.fire('BAG_UPDATE_DELAYED')")
    steps = lambda: [str(s.title) for s in ns.HourPlan(60).steps.values()]   # noqa: E731
    farm = "local ns = ...; ns.MountFarm = function() return { kind = 'mob', name = 'Boar', area = 1, gph = %d } end"
    L.execute(farm % 1200, ns)
    assert "Post what's in your bags on the AH" in steps()
    L.execute(farm % 1200000, ns)
    got = steps()
    assert "Post what's in your bags on the AH" not in got and "Scan prices at the auction house" not in got and got[0].startswith("Farm Boar")


def test_the_mail_panel_says_the_goods_are_in_the_bank():
    # "Nothing to collect or send" on the button, over two letters to send whose goods were in the bank
    from tests import test_mail as M
    old, setup = M.DATA, M.SETUP
    M.DATA = old.split('      { kind = "gold"')[0] + " } } } } }"
    M.SETUP = re.sub(r"MOCK\.inbox = \{.*?\n\}", "MOCK.inbox = {}", setup, flags=re.S).replace("MOCK.timers = {}", "MOCK.timers = {}", 1)
    assert M.SETUP != setup
    try:
        L, ns = M.boot()
        assert M.action(L).startswith("Mail") or "Iron Ore" in M.action(L)     # (25 in your bags: it can go)
        L.execute("local ns = ...; ns.AltErrandNow = function(x) return x end", ns)   # (the bank has them)
        L.execute("MOCK.counts[2772] = 0; MOCK.fire('BAG_UPDATE_DELAYED')")
        L.execute("local ns = ...; local due = MOCK.timers; MOCK.timers = {}; for _, f in ipairs(due) do f() end; ns.RefreshMail()", ns)
        assert M.action(L) == "Not in your bags yet: get it from the bank"
    finally:
        M.DATA, M.SETUP = old, setup


def test_a_quests_worth_is_from_mobs_there_are_many_of(con):   # noqa: F811
    # "Twisted Evils, 16g 50s": fifteen crystals priced at one rare centaur's loot, nineteen times
    from wowgold import questroute as QR
    con.executescript("""CREATE TABLE IF NOT EXISTS classic_npc (npc INTEGER, name TEXT, min INT, max INT, rank INT, coin REAL, ctype INT);
      CREATE TABLE IF NOT EXISTS classic_quest_drops (item INTEGER, npc INTEGER, chance REAL);
      CREATE TABLE IF NOT EXISTS classic_drops (npc INTEGER, item INTEGER, per_kill REAL);
      CREATE TABLE IF NOT EXISTS classic_item_facts (item INTEGER, name TEXT, quality INT, class INT);
      CREATE TABLE IF NOT EXISTS classic_quests (quest INTEGER, title TEXT, level INT, min INT, races INT, zone INT, money INT, xp INT, choice TEXT, fixed TEXT, kills TEXT, items TEXT);
      DELETE FROM classic_npc; DELETE FROM classic_quest_drops; DELETE FROM classic_quests;
      INSERT INTO classic_npc (npc, name, min, max, rank, coin, ctype) VALUES (1, 'Cursed Centaur', 43, 43, 4, 5000, 7), (2, 'Poison Sprite', 43, 43, 0, 100, 7);
      INSERT INTO classic_quest_drops (item, npc, chance) VALUES (90, 1, 100), (90, 2, 80);
      INSERT INTO classic_quests (quest, title, level, min, races, zone, money, xp, choice, fixed, kills, items) VALUES
        (7028, 'Twisted Evils', 47, 41, 0, 1, 0, 5000, '[]', '[]', '[]', '[[90, 8]]'), (7029, 'One of them', 47, 41, 0, 1, 0, 5000, '[]', '[]', '[]', '[[90, 1]]');""")
    v = QR.Valuer(con, None, {}, {}, set(), {})
    assert v.quest(7028)["killGold"] == pytest.approx(1000) and v.quest(7029)["killGold"] == pytest.approx(5000)


def test_a_quest_says_how_many_kills_its_xp_counts():
    # "Pirate Hats Ahoy!: 57400 XP", its hand-in 3,900 and the rest 200 pirates
    from tests.test_gold import _ITEMS, _TOWN, _boot
    L, ns = _boot(_TOWN, setup=_ITEMS)
    k = lambda s: ns.QuestKills(L.eval(s))   # noqa: E731
    assert k("{ lvl = 45, xp = 3900, gx = 57900 }") == 200 and k("{ lvl = 45, xp = 3900, gx = 3900 }") is None
    assert k("{ lvl = 45, gx = 3900 }") is None and k("{ lvl = 45, xp = 3900, gx = 4980 }") == 4


def test_a_craft_let_in_by_anothers_going_is_weighed_too():
    # Fire Goggles, 38s for three kinds of mat to buy at 60, in the plan only because a pair of boots went out of it
    def made(gains, money=22000):
        one = '{ name = "Craft%d", item = %d, profit = %d, suggest = 1, who = "Tarn Ember", reagents = { { item = %d, qty = 1, price = 15000 } } }'
        crafts = ", ".join(one % (i, 6214 + i, g, 9000 + i) for i, g in enumerate(gains))
        items = "".join(", [%d] = { p = 15000, fl = 90, dp = 5, s = 50 }, [%d] = { p = 90000, fl = 200, dp = 5, s = 50 }" % (9000 + i, 6214 + i) for i in range(len(gains)))
        data = DATA.replace("items = { ", "items = { [1] = { p = 1 }" + items + ", ", 1).replace("crafts = {}", "crafts = { %s }" % crafts)
        L, ns, _ = _plan_of(data, 60, money)
        ns.KnowsRecipe = L.eval("function() return true end")
        return sum(e.n for e in ns.BuildPlan(money, "Tarn Ember").crafts.values())
    assert made([9000]) == 1                                             # (worth its trip)
    assert made([4500, 4300, 4100]) == 0                                 # (none is, whichever the gold is for)


def test_mats_mailed_from_another_character_cost_a_letter():
    # "Have your alts mail you Iron Bar x20", for ten Iron Struts that made 15s in all, at 60
    # (flux: one more mat, from a vendor. With it to buy too, the letter was free: "post Weak Flux x3", then "buy Weak
    # Flux x2" for the maul that wasn't worth the letter while the flux was there. 2026-12-24, the play review)
    def made(gain, flux=""):
        data = DATA.replace("items = { ", "items = { [9000] = { p = 5000, fl = 90, dp = 5, s = 50 }, [6214] = { p = 90000, fl = 200, dp = 5, s = 50 }, ", 1).replace(
            "crafts = {}", "alts = { [9000] = { ['Lira Ember'] = 10 } }, crafts = { { name = 'Strut', item = 6214, profit = %d, suggest = 1, who = 'Tarn Ember', "
            "reagents = { { item = 9000, qty = 10, price = 1000 }%s } } }" % (gain, flux))
        L, ns, _ = _plan_of(data, 60, 20000)
        ns.KnowsRecipe = L.eval("function() return true end")
        ns.CanMail = L.eval("function() return true end")
        p = ns.BuildPlan(20000, "Tarn Ember")
        return sum(e.n for e in p.crafts.values()), len(p.mail)
    assert made(5000) == (0, 0) and made(20000) == (1, 1)                 # (two and a half minutes at 60 are worth ~83s)
    flux = ", { item = 2880, qty = 2, price = 100, vendor = true }"
    assert made(10300, flux) == (0, 0) and made(20000, flux) == (1, 1)     # (the vendor's trip and the letter: ~108s)


def test_bank_goods_a_vendor_pays_as_much_for_are_fetched_too():
    # 31 Thick Hides in the bank that a vendor pays as much for: not a word of them in any step
    data = DATA.replace("items = { ", "items = { [9000] = { p = 100, fl = 90, dp = 5, s = 50 }, [9001] = { p = 100, fl = 90, dp = 5, s = 50, ns = true }, ", 1).replace(
        "names = { ", "names = { [9000] = 'Thick Hide', [9001] = 'Healing Potion', ", 1)
    bank = ("GoldfangDB = GoldfangDB or {}; MOCK.after = function(ns) ns.db.held = { [ns.CharKey()] = { bank = { [9000] = 31, [9001] = 43 } } } "
            "C_Item.GetItemCount = function(i, b) return b and (i == 9000 and 31 or i == 9001 and 43) or 0 end "
            "ns.VendorPrice = function(i) return (i == 9000 or i == 9001) and 500 or 0 end end")
    L, ns, _ = _plan_of(data, 20, 1000, bank)
    L.eval("function(ns) MOCK.after(ns) end")(ns)
    out, total, vend, worth = ns.BankToSell(None)
    assert len(out) == 0 and [(v["item"], v["qty"]) for v in vend.values()] == [(9000, 31)] and worth == 15500
    assert ns.KeptWhy(9001) == "for you to use"


def test_who_still_walks_past_40(tmp_path, monkeypatch):
    import sqlite3
    from wowgold import addon as W
    f = tmp_path / "Goldfang.lua"
    f.write_text('GoldfangDB = { ["travel"] = { ["Tarn Ember"] = { ["fp"] = {} }, ["Oro Ember"] = { ["rides"] = true }, ["Lira Ember"] = {} } }', encoding="utf-8")
    db = sqlite3.connect(":memory:")
    assert W.on_foot(db) == set()                                         # (an older database, no save file)
    db.execute("CREATE TABLE addon_characters (character TEXT, class TEXT)")
    db.executemany("INSERT INTO addon_characters VALUES (?, ?)", [("Tarn Ember", "WARRIOR"), ("Oro Ember", "MAGE"), ("Lira Ember", "PALADIN")])
    monkeypatch.setattr(W, "_save_file", lambda con: f)
    assert W.on_foot(db) == {"Tarn Ember"}                                # (a Paladin's mount is its class quest's)
    # who has bought which mount, and the goals that ends (2026-12-24, the play review)
    f.write_text('GoldfangDB = { ["travel"] = { ["Tarn Ember"] = { ["epic"] = true, ["rides"] = true }, ["Oro Ember"] = { ["rides"] = true }, ["Lira Ember"] = {} } }', encoding="utf-8")
    m = W.mounts_bought(db)
    assert m == {"Tarn Ember": 60, "Oro Ember": 40}
    epic, first = {"name": "Epic mount at 60", "level": 60}, {"name": "Mount at 40", "level": 40}
    assert W.goal_bought(epic, "Tarn Ember", m) and not W.goal_bought(epic, "Oro Ember", m) and W.goal_bought(first, "Oro Ember", m)
    assert not W.goal_bought({"name": "Mining to 300", "level": 60}, "Tarn Ember", m)
    assert W.goal_bought({"name": "Charger at 60", "level": 60, "class_quest": "Charger"}, "Tarn Ember", m)


def test_a_dipped_items_tooltip_says_what_the_plan_does():
    # Liferoot x20, 30s in all: the Gold page posts it, its tooltip said to hold it a day
    data = DATA.replace("items = { ", "items = { [9000] = { p = 150, fl = 90, dp = 5, s = 50, dip = -0.4, td = -0.4 }, ", 1).replace(
        "names = { ", "names = { [9000] = 'Liferoot', ", 1)
    L, ns, _ = _plan_of(data, 20, 1000, "MOCK.n = 20; C_Item.GetItemCount = function(i) return i == 9000 and MOCK.n or 0 end")
    assert ns.DipWords(9000).endswith("too little to wait for: post it")
    L.execute("MOCK.n = 5000")
    assert ns.DipWords(9000) == "dipped, tends to bounce: hold a day" and ns.DipHold(9000)
    L.execute("MOCK.n = 0")
    assert ns.DipWords(9000) == "dipped, tends to bounce: hold a day"
    ns.DipRelease(9000)
    assert ns.DipWords(9000) == "held a day already: post it" and not ns.DipHold(9000)


def test_a_rank_a_quest_gives_is_no_visit_to_a_trainer():
    # "Visit the Fishing trainer for Artisan (1g)", and no such trainer to name: Nat Pagle's quest gives it
    from wowgold import profplan as PP
    T = {"TrainerRanks": {356: [[150, 500, 50, 0], [300, 10000, 200, 35]], 186: [[300, 50000, 200, 25]]},
         "RankBooks": {356: [[225, 16083, 10000, 125, 20]]}, "RankQuests": {356: [[300, 6607, 225, 35, "A"], [300, 6607, 225, 35, "H"]]}}
    assert PP.trainer_ranks(T) == {356: [[150, 500, 50, 0]], 186: [[300, 50000, 200, 25]]}
    assert [r[4] for r in PP.rank_list(T, 356, "A")] == ["trainer", "book", "quest"]


def test_what_grows_or_bites_here():
    # Tin and Silver to a level 51 in the Searing Gorge, which has neither; Deviate Fish to anyone who fishes
    from wowgold import questdb as QD
    per = {z: [20 - z if z < 7 else 3, 50, 50] for z in range(1, 9)}
    row = QD.node_row("M", 65, per)
    assert row.startswith("M:65|1:19:50,50;") and row.endswith("|7,8")      # (past its best six: the zone alone)
    L, ns = _climbs("", {"Cooking": 1})
    here = L.eval("function(ns, z) ns.MyArea = function() return z end end")
    L.eval("""function(ns, tin) ns.qdb = ns.qdb or {}; ns.qdb.nodes = { ['Tin Vein'] = tin, ['Copper Vein'] = 'M:1|1:30:50,50', ['Iron Deposit'] = 'M:125|9:5:5,5',
      Peacebloom = 'H:1|1:9:5,5', ['Gold Vein'] = 'M:75|1:2:5,5' } end""")(ns, row)
    grows = lambda z, kind="M", rank=70: (here(ns, z), ns.GrowsHere(kind, rank, L.eval("function(n) return n == 'Tin Vein' and 200 or 100 end")))[1]
    got = grows(1)
    assert list(got[0].values()) == ["Tin Vein", "Copper Vein"] and got[1].name == "Gold Vein"
    seven = grows(7)
    assert list((seven[0] if isinstance(seven, tuple) else seven).values()) == ["Tin Vein"]
    nine = grows(9)
    assert len(list((nine[0] if isinstance(nine, tuple) else nine).values())) == 0     # (Iron, 125: none you can take)
    none = grows(1519)
    assert (none[0] if isinstance(none, tuple) else none) is None                      # (a city: nothing's known)
    fish = lambda z, rank: (here(ns, z), ns.FishHere(rank, L.eval("{ 6522, 6358, 6361 }")))[1]
    assert list(fish(17, 100).values()) == [6358, 6361] and list(fish(405, 300).values()) == []
    assert fish(618, 100) is False                                                    # (Winterspring at 100: no catch to speak of)


def test_the_quests_pay_what_everyone_does_not_the_best_one_at_each_level():
    # a level 32 promised 99g in 29 hours beside 84s an hour of their own: the best section at every level, as nobody plays
    from wowgold.questroute import usual_rate
    secs = [{"lo": 10, "hi": 12, "gold": 900, "xp": 100, "perLevel": True}, {"lo": 10, "hi": 11, "gold": 100, "xp": 900, "perLevel": True}]
    rate, share = usual_rate({"sections": secs}, 10, 13)
    assert rate == pytest.approx((1 + 1 + 9) / 3) and share == 0.75
    assert usual_rate({"sections": []}, 10, 13) is None


def test_an_hours_worth_goes_by_your_newest_hours(con):  # noqa: F811
    # a level 40's rate held down by what an hour made at 10: the newest FIELD_HOURS alone
    from wowgold import advisor as AD
    n = int(AD.FIELD_HOURS)
    for i in range(n + 10):   # (an hour each, newest first; the older ones made a hundredth)
        t = T0 - i * 86400
        con.execute("INSERT INTO addon_sessions (character, start, stop, field_seconds, field_money) VALUES (?,?,?,?,?)",
                    ("Tarn Ember", t, t + 3600, 3600, 10000 if i < n else 100))
    r = AD.field_rate(con, "Tarn Ember")
    assert r["money"] == n * 10000 and r["hours"] == n


def test_where_a_recipes_vendor_is():
    L, ns = _climbs("", {"Cooking": 1})
    at = L.eval("function(ns) ns.VendorFlipWhere = function(x) return 'Tanaris 50.9, 27.0' end end")
    at(ns)
    t = L.table_from
    assert ns.RecipeFrom(t({"where": "ah"})) == "on the AH" and ns.RecipeFrom(t({"where": "vendor"})) == "from a vendor"
    spot = L.eval("{ { map = 1446, x = 50.9, y = 27.0 } }")
    assert ns.RecipeFrom(L.eval("function(p) return { where = 'vendor', places = p } end")(spot)) == "from the vendor at Tanaris 50.9, 27.0"


def test_at_a_cap_the_book_or_the_quest_comes_before_the_climb():
    # "Level Cooking to 250" at 225 of 225, with not a word of the quest
    L, ns = _climbs("Cooking = { from = 225, milestones = { { skill = 250, capital = 0, net = -100, crafts = {}, mats = {} } } }", {"Cooking": 225})
    L.eval("function(ns) UnitLevel = function() return 40 end; ns.ProfNextSteps = function(me) local pl = ns.data.plan.profPlans[me].Cooking "
           "return { { prof = 'Cooking', plan = pl, m = pl.milestones[1] } } end end")(ns)
    ns.SummaryText(ns.PlayerName(), 500000)
    got = [(s.meta.key, s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values()]
    assert any(k == "cap:Cooking225" and t == "Raise Cooking's cap (225/225)" and "quest" in s for k, t, s in got)
    assert not any("Level Cooking" in (t or "") for _, t, _ in got)


def test_errands_agree_with_the_characters_own_pages(con, addons):  # noqa: F811
    # "Sell Healing Potion x36, on the AH" beside "Kept for you to use"; hides mailed for a craft its page skips (15% back)
    con.executemany("INSERT INTO character_xp (character, observed_at, level) VALUES (?, ?, ?)", [("Tarn Ember", T0, 18), ("Lira Ember", T0, 49)])
    prices = pd.DataFrame({"price": {929: 500, 2318: 300}, "DBRegionSaleAvg": {929: 500, 2318: 300}, "DBRegionSoldPerDay": {929: 5000, 2318: 5000},
                           "name": {929: "Healing Potion", 2318: "Light Leather"}})
    inv = pd.DataFrame([("Lira Ember", "bags", 929, 36), ("Lira Ember", "bags", 2318, 40)], columns=["character", "location", "item_id", "quantity"])

    def todo(crafts=(), **k):
        out = AL.plans(con, addons, {"Tarn Ember": {}, "Lira Ember": {}}, inv, {}, list(crafts), prices, {}, None, **k)
        return [t["title"] for t in out["Lira Ember"]["todo"]]
    assert "Sell Healing Potion x36" in todo() and "Sell Healing Potion x36" not in todo(own_use={929})
    craft = lambda cost: {"name": "Robe", "who": "Tarn Ember", "profit": 9000, "cost": cost, "suggest": 1, "reagents": [{"item": 2318, "qty": 30}]}  # noqa: E731
    assert "Mail Light Leather x30 to Tarn Ember" in todo([craft(20000)])
    assert todo([craft(60000)]) == todo()


def test_a_rise_is_no_word_to_post_what_another_character_is_sent(con):  # noqa: F811
    # "Risen: Solid Stone, post the 65 now" beside "Mail Solid Stone x57 to Di Quarry"
    from wowgold.addon import risen_flags
    inv = pd.DataFrame([("Lira Ember", "bags", 7912, 65)], columns=["character", "location", "item_id", "quantity"])
    said = lambda plans: risen_flags(con, inv, {7912: 9000.0}, {}, {7912: 0.14}, {7912: "Solid Stone"}, plans)  # noqa: E731
    letter = {"Lira Ember": {"todo": [{"kind": "mail", "item": 7912, "qty": 57, "to": "Tarn Ember"}]}}
    assert "post the 65 now (Lira Ember has them)" in said({})[0]
    assert "post the 8 now" in said(letter)[0]
    assert "post the 65 now" in said({"error": "none"})[0]


def test_whats_held_a_day_isnt_in_the_hours_posting():
    # "Holding a day, dipped: Firebloom x43" over "Post what's in your bags: Dreamfoil x38, Firebloom x43"
    data = DATA.replace("items = { ", "items = { [9000] = { p = 150, fl = 90, dp = 5, s = 50, dip = -0.4, td = -0.4 }, ", 1).replace(
        "names = { ", "names = { [9000] = 'Liferoot', ", 1)
    L, ns, _ = _plan_of(data, 20, 1000, "MOCK.n = 5000; C_Item.GetItemCount = function(i) return i == 9000 and MOCK.n or 0 end")
    L.execute("local ns = ...; ns.BagsForAH = function() return { { item = 9000, qty = 5000, value = 750000 }, { item = 2589, qty = 20, value = 3000 } }, 753000 end", ns)
    rows, total = ns.BagsForAHNow()
    assert [x.item for x in rows.values()] == [2589] and total == 3000
    assert ns.BagsForAHText(None, True).startswith("1 item") and ns.BagsForAHText().startswith("2 items")
    L.execute("MOCK.n = 20")   # (too little to wait for: posted)
    assert len(list(ns.BagsForAHNow()[0].values())) == 2


def test_todays_price_is_part_of_the_weeks():
    # "Market 78c ... 7 days low 1s 17c, steady"
    L, ns, _ = _plan_of(DATA, 20, 1000)
    L.execute("local ns = ...; ns.PriceInfo = function() return { low = 117, high = 299, trend = 0.02 } end; ns.data.items[2589] = { p = 78 }", ns)
    lo, hi, way, by = ns.PriceHistory(2589)
    assert (lo, hi, way, by) == (78, 299, "falling", None)
    L.execute("local ns = ...; ns.data.items[2589].p = 400", ns)
    assert tuple(ns.PriceHistory(2589)[:3]) == (117, 400, "rising")
    L.execute("local ns = ...; ns.data.items[2589].p = 150", ns)
    assert tuple(ns.PriceHistory(2589)[:3]) == (117, 299, "steady")


def test_the_mount_gold_your_characters_have_between_them_is_enough():
    # "Goal reached: pick the next one" over "~107g short, 17.1 h of Winterfall Ursa", 288g of it on another character
    L, ns, _ = _plan_of(DATA, 60, 2880000, "IsMounted = function() return true end")
    L.execute("""local ns = ...; ns.db.settings.mountMoney = true
      ns.data.plan.advice = { ['Tarn Ember'] = { goal = { owner = 'Tarn Ember', name = 'Epic mount at 60', goalLevel = 60, level = 60, target = 5384446,
        gold = 6000100, total = 6366582 } } }""", ns)
    m = ns.MountProgress()
    assert m.short == 0 and m.have == 2880000
    row = next(x for x in ns.GoldItems().values() if x.title and "by level 60" in x.title)
    assert row.pill == "ready" and row.sub.startswith("Your characters have ") and "mail you theirs" in row.sub
    assert not any(str(x.title).endswith(" short") for x in ns.GoldItems().values())
    # (short between them too: said as before)
    L.execute("local ns = ...; ns.GuideGoldToCome = function() return 0 end; ns.data.plan.advice['Tarn Ember'].goal = { owner = 'Tarn Ember', "
              "goalLevel = 60, level = 60, target = 5384446, gold = 100000, total = 100000 }", ns)
    assert (ns.MountProgress().short or 0) > 0


def _today(L, ns, money):
    ns.SummaryText(ns.PlayerName(), money)
    return [(s.meta.key, s.meta.title, s.meta.sub, s.meta.pill) for s in ns.summaryModel.steps.values()]


def test_a_climbs_mats_are_spent_before_the_flips():
    # 58s of mats for Cooking, six recipes to flip and five writs: 5g 70s of steps with 5g 29s in hand
    plan = "Cooking = { from = 100, milestones = { { skill = 125, capital = 5800, net = 10, crafts = {}, mats = {} } } }"
    L, ns = _climbs(plan, {"Cooking": 100})
    asked = []
    L.eval("function(ns, saw) ns.ProfNextSteps = function(me) local pl = ns.data.plan.profPlans[me].Cooking return { { prof = 'Cooking', plan = pl, m = pl.milestones[1] } } end "
           "ns.VendorFlips = function(g) saw(g) return {} end end")(ns, lambda g: asked.append(g))
    got = _today(L, ns, 500000)
    L.eval("function(ns) ns.ProfNextSteps = function() return {} end end")(ns)
    _today(L, ns, 500000)
    assert asked[1] - asked[0] == 5800
    assert [(t, p) for k, t, _, p in got if str(k).startswith("prof:")] == [("Level Cooking to 125", "pays back")]


def test_gathering_you_cant_learn_isnt_offered():
    # Mining, Skinning and Herbalism "that pays now" to an alchemist who's a blacksmith
    L, ns, _ = _plan_of(DATA, 42, 50000)
    def offered(profs):
        L.execute("local ns, s = ...; ns.MyProfessions = function() return loadstring('return ' .. s)() end "
                  "ns.GatherPick = function() return { { name = 'Mining', gph = 9000 }, { name = 'Skinning', gph = 8000 } } end", ns, profs)
        return [x.title for x in ns.GatherItems().values() if x.title in ("Mining", "Skinning")]
    assert offered("{ { name = 'Alchemy', rank = 200 }, { name = 'Blacksmithing', rank = 190 }, { name = 'Cooking', rank = 9 } }") == []
    assert offered("{ { name = 'Skinning', rank = 200 }, { name = 'Leatherworking', rank = 190 } }") == ["Skinning"]
    assert offered("{ { name = 'Alchemy', rank = 200 }, { name = 'Cooking', rank = 9 } }") == ["Mining", "Skinning"]


def test_the_letter_with_the_gold_is_the_first_step():
    # "Train Mining, 45s" with 19s in hand, over "Have Till mail you 32g": the letter's an hour on its way
    L, ns, _ = _plan_of(DATA, 20, 900)
    L.execute("""local ns = ...
      ns.data.plan.gold = { ['Oro Ember'] = 2880000 }; ns.CanMail = function() return true end
      ns.data.plan.advice = { ['Tarn Ember'] = { options = { { key = 'train:Tarn Ember:Mining', verdict = 'do', title = 'Train Mining', capital = 4500,
        steps = { 'Tarn Ember: visit the trainer' } } } } }
      ns.PostQueue = function() return {}, { { item = 2318, qty = 60, value = 100000, deposit = 5000 } }, 0, {}, {}, {}, {} end""", ns)
    keys = [str(k) for k, *_ in _today(L, ns, 900)]
    assert any(k.startswith("train:") for k in keys), keys
    assert keys[0] == "fund:Oro Ember", keys


def test_an_hours_mining_is_in_zones_you_can_go_to(monkeypatch):
    # "Mine Iron Deposits, 60 min" to a level 21 with Mining 150: iron's zones start at 27 and up
    from wowgold import advisor as AD, gamedata as GD, gathering_ref as GR
    zones = {"Tin Vein": [("Stonetalon Mountains", 19, 14.0)], "Iron Deposit": [("Thousand Needles", 29, 24.0)], "Rich Thorium Vein": [("Mount Hyjal", None, 4.0)]}
    monkeypatch.setattr(AD.A, "_skillup", lambda addons: ({}, {}))
    monkeypatch.setattr(AD, "_price_maps", lambda con: ({2771: 100, 2772: 400, 10620: 900}, {}, {}, {}))
    monkeypatch.setattr(GD, "character_faction", lambda con, c: "H")
    monkeypatch.setattr(GD, "node_zones", lambda con, addons, node, skill, side, n: zones.get(node, [("Nowhere", 70, 9.0)]))
    level = {}
    monkeypatch.setattr(AD, "levels", lambda con: level)
    monkeypatch.setattr("wowgold.activity.rates", lambda *a: {})

    def way(lv, rank):
        level["Tarn"] = lv
        o = AD.opt_mining(object(), "Tarn", {"Tarn": {"Mining": {"rank": rank}}}, "x")
        return o and (o.title.split(" (")[0], round(o.gph))
    assert way(21, 150)[0] == "Mine Tin Veins" and way(30, 150)[0] == "Mine Iron Deposits"
    assert way(12, 150) is None                                              # (none it can go to: no word)
    thorium = way(60, 300)                                                   # (four up at once: eight an hour, not 25)
    assert thorium is None or thorium[0] != "Mine Rich Thorium Veins" or thorium[1] == round(8 * AD.node_value("Rich Thorium Vein", {10620: 900}))
    assert way(45, 300)[0] == "Mine Iron Deposits"                           # (Hyjal's no zone for 45)
    assert GR


def test_a_profession_short_of_its_cap_is_no_trip_of_its_own():
    # at 218 of 225, "Visit the Tailoring trainer at Dustwallow Marsh, across the sea" was the first step of the day
    L, ns = _climbs("", {"Tailoring": 218})
    L.eval("""function(ns) ns.TrainerWhere = function() return "Dustwallow Marsh 66.2, 51.8, across the sea" end
      ns.data.plan.advice = { [ns.PlayerName()] = { options = { { key = 'train:' .. ns.PlayerName() .. ':Tailoring', verdict = 'do', title = 'Train', capital = 5,
        steps = { ns.PlayerName() .. ': visit the Tailoring trainer for Artisan' } } } } } end""")(ns)
    row = next(x for x in _today(L, ns, 500000) if str(x[0]).startswith("train:"))
    assert row[1] == "Train Tailoring when you pass a trainer" and row[2].startswith("At 218 of 225, so no trip for it yet. Visit the Tailoring trainer")
    L.eval("function(ns) ns.LiveProfessions = function() return { Tailoring = { rank = 225, max = 225 } } end end")(ns)
    row = next(x for x in _today(L, ns, 500000) if str(x[0]).startswith("train:"))
    assert row[1] == "Train Tailoring" and row[2].startswith("Visit the Tailoring trainer")


def test_the_vendor_or_the_auction_house_is_one_rule():
    # "Post Star Ruby x3" (52s after the cut, 50s at any vendor) on the Gold page, "1 item for the AH" on the next, without them
    from tests.test_gold import _ITEMS, _TOWN, _bags, _boot, _prices
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 3}, {50001: 1})
    _prices(L, ns, {50001: (5495, 232)})
    L.execute("local ns = ...; local was = ns.VendorPrice; ns.VendorPrice = function(id) if id == 50001 then return 5000 end return was(id) end; "
              "LEVEL = 60; UnitLevel = function() return LEVEL end", ns)
    ns.BagsForAHReset()
    line = " ".join(str(x) for x in ns.VerdictLine(50001, 5495).values())
    assert "Vendor" in line and "not worth the posting" in line                             # (why, when the AH says more)
    assert ns.VendorIsBest(50001, 5495, 3)[0] is True and int(ns.BagsForAH()[1]) == 0       # (6s 60c more in all, for a quarter minute of a level 60's)
    L.execute("LEVEL = 5")
    ns.BagsForAHReset()
    assert ns.VendorIsBest(50001, 5495, 3)[0] is False and int(ns.BagsForAH()[1]) == 15661  # (a level 5 keeps them)
    assert ns.VendorIsBest(50001, 5000, 3)[0] is True                                       # (4s 75c each: never)


def test_an_hour_has_no_farm_that_brings_a_silver():
    # "Farm Scarlet Convert, 55 min: 1s" to a level 2
    from tests.test_price_snapshot import _boot, LINEN
    L, ns = _boot(region=1)
    L.execute(f"UnitLevel = function() return 2 end; MOCK.counts[{LINEN}] = 20; MOCK.fire('BAG_UPDATE_DELAYED')")
    farm = "local ns = ...; ns.MountFarm = function() return { kind = 'mob', name = 'Boar', area = 1, gph = %d } end"
    L.execute(farm % 110, ns)
    got = [(str(s.title), s.gold) for s in ns.HourPlan(60).steps.values()]
    assert got[-1] == ("Quest", None) and not any("Boar" in t for t, _ in got) and any(t.startswith("Post") for t, _ in got)
    L.execute(farm % 2000, ns)
    assert [str(s.title) for s in ns.HourPlan(60).steps.values()][-1].startswith("Farm Boar")


def test_a_drop_you_cook_with_is_worth_what_it_sells_for(monkeypatch):
    # 90 Gingerbread Cookies "pay for themselves, +1g 75s" to a level 4: that was the 90 Small Eggs in them, 2s each on the AH
    from tests import test_profcoach as TP
    from wowgold import profplan as P
    chars = {"Mira Ember": {"Cooking": {"rank": 40, "max": 150, "spells": set()}}}
    plan = lambda: P.plan(None, None, chars, "Mira Ember", "Cooking", level=6, target=150, drops=TP.WOLVES, faction="H")  # noqa: E731
    TP._setup(monkeypatch)
    free = plan()
    TP._setup(monkeypatch, meat_price=200.0)
    dear = plan()
    n = next(x["qty"] for x in dear["milestones"][-1]["mats"] if x["item"] == TP.MEAT)
    assert dear["net"] - free["net"] > n * 150                   # (each meat is 1s 90c you don't get)
    assert dear["capital"] <= free["capital"] + 200              # (and still nothing to buy: kept as you go)


def test_a_dungeons_levels_are_its_own_quests():
    # the City of Dalaran (28-33) has four quests of 33 for the Alliance and three of 52-60 that send you back: "run at 56-60"
    from tests.test_guide import DB, _q
    from wowgold import guide as G
    npcs = {**DB["npcs"], 24: {"name": "Deviate Ravager", "zone": 718, "spawns": {}}}
    table = {718: {"name": "Wailing Caverns", "alt": [], "entrances": [(17, 46.0, 36.5)]}}
    quests = {**DB["quests"], **{160 + i: _q(f"In {i}", 33, 24, obj={"n": [24]}, xp=2500) for i in range(4)},
              **{170 + i: _q(f"Back {i}", lv, lv - 8, obj={"n": [24]}, xp=9000) for i, lv in enumerate((52, 54, 60))}}
    d = G.dungeon_guides(dict(DB, quests=quests, npcs=npcs, zones={**DB["zones"], 718: "Wailing Caverns"}), "H", table)[718]
    assert 24 <= d["lo"] <= d["best"] <= d["hi"] <= 45 and not any(s.endswith(("170", "171", "172")) for s in d["steps"])


def test_a_fishing_pole_is_a_tool():
    # "Vendor: Strong Fishing Pole", to the one who fishes with it: never on a sell list
    from tests.test_gold import _ITEMS, _TOWN, _bags, _boot, _prices
    L, ns = _boot(_TOWN, setup=_ITEMS)
    for pole in (6256, 6365, 6367, 19970):
        _bags(L, {50001: 20, pole: 1}, {50001: 1, pole: 1})
        _prices(L, ns, {50001: (200, 30), pole: (90000, 30)})
        assert [int(x.item) for x in ns.BagsForAH()[0].values()] == [50001]


def test_goods_held_a_day_arent_in_the_hours_posting():
    # "Holding a day: Firebloom x43" above "Post what's in your bags: Dreamfoil, Firebloom"
    from tests.test_gold import _ITEMS, _TOWN, _bags, _boot, _prices
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 20}, {50001: 1})
    _prices(L, ns, {50001: (200, 30)})
    assert len(ns.BagsForAHNow()[0]) == 1 and ns.BagsForAHText(None, True)
    L.execute("local ns = ...; ns.DipWaits = function(i) return i == 50001 end", ns)
    assert len(ns.BagsForAHNow()[0]) == 0 and ns.BagsForAHText(None, True) is None and len(ns.BagsForAH()[0]) == 1


def test_a_bank_character_of_a_few_levels_keeps_nothing_for_spells(monkeypatch):
    # a bank left at level 2 kept 40s "for its spells" to 10
    monkeypatch.setattr("wowgold.gamedata.training_cost", lambda *a, **k: (4000, []))
    keeps = lambda lv: AL.keeps(None, None, "Bank Ember", lv, "MAGE", {}, {}, lambda i: 0)[0]  # noqa: E731
    assert keeps(2) == keeps(AL.BANK_LEVEL) == AL.GOLD_RESERVE
    assert keeps(AL.BANK_LEVEL + 1) == AL.GOLD_RESERVE + 4000 and keeps(60) == AL.GOLD_RESERVE


def test_a_vein_that_gives_no_points_isnt_said_to_level_you():
    from wowgold.advisor import teaches
    assert teaches({"rank": 80, "max": 150}, 65)            # Tin, orange to gray by 165
    assert not teaches({"rank": 225, "max": 225}, 175)      # at the cap: a trainer first
    assert not teaches({"rank": 180, "max": 225}, 65)       # Tin is gray by then
    assert teaches({"rank": 299, "max": 300}, 230) and not teaches({"rank": 300, "max": 300}, 230)


def test_training_you_cant_pay_for_isnt_a_step():
    # "Train Tailoring", 5g, second of the day's steps for a level 55 with 60s
    L, ns = _climbs("", {"Tailoring": 218})
    opt = """function(ns, rank) ns.TrainerWhere = function() return "Orgrimmar 50, 50" end
      ns.LiveProfessions = function() return { Tailoring = { rank = rank, max = 225 } } end
      ns.data.plan.advice = { [ns.PlayerName()] = { options = { { key = 'train:' .. ns.PlayerName() .. ':Tailoring', verdict = 'do', title = 'Train', capital = 50000,
        steps = { ns.PlayerName() .. ': visit the Tailoring trainer for Artisan' } } } } } end"""
    rows = lambda: [x[1:3] for x in _today(L, ns, 500000) if str(x[0]).startswith("train:")]   # noqa: E731
    L.eval(opt)(ns, 218)
    L.execute("MOCK.money = 6050")
    assert rows() == []
    L.eval(opt)(ns, 225)                                     # (at the cap, no more points till then: said, after what earns it)
    assert rows()[0][0] == "Save for Tailoring training" and rows()[0][1].startswith("It costs 5g 00s and you have 60s 50c")
    line = lambda: ns.ProfessionTrainerLine(L.eval("{ name = 'Tailoring', rank = 225, max = 225 }")).text   # noqa: E731
    L.execute("UnitLevel = function() return 55 end")
    assert line().startswith("Artisan once you have 5g")
    L.execute("MOCK.money = 90000")
    assert rows()[0][0] == "Train Tailoring" and line().startswith("Train Artisan now")


def test_your_own_errands_are_the_gold_pages_steps():
    # "Sell Copper Bar x40" on Characters, "Copper Bar x8 for the crafts below" on the Gold page
    L, ns = _climbs("", {"Tailoring": 10})
    L.eval("""function(ns) ns.data.plan.altPlans = { [ns.PlayerName()] = { level = 21, todo = { { kind = 'sell', title = 'Sell Copper Bar x40', value = 5 } } },
      ['Lira Ember'] = { level = 14, todo = { { kind = 'sell', title = 'Sell Linen Cloth x20', value = 5 } } } }
      ns.summaryModel = { notes = {}, steps = { { n = 1, text = 'x', notes = {}, meta = { title = 'Post on the AH', sub = 'Copper Bar x32' } } } } end""")(ns)
    said = [ns.UI.Plain(d.title) for d in ns.P.charactersItems(ns.PlayerName()).values() if d.title]
    assert "Post on the AH" in said and "Sell Linen Cloth x20" in said and "Sell Copper Bar x40" not in said


def test_the_hours_count_the_gold_that_goes_to_another_first():
    # "~779g short | ~96.7 h at ~6g 20s an hour": the hours were for 595g
    L, ns = _climbs("", {"Tailoring": 10})
    m = L.eval("{ level = 60, target = 10000000, short = 4000000, hours = 40, farm = { name = 'Mithril Deposit', gph = 100000 } }")
    assert ns.MountShortWords(m).startswith("~40.0 h of Mithril")
    m.away = 1000000
    assert ns.MountShortWords(m).startswith("~50.0 h of Mithril")


def test_tin_next_door_before_tin_over_the_sea():
    # a level 21 in Stonetalon sent to Silverpine for tin, over the sea from Ashenvale's
    from tests.test_gold import _ITEMS, _TOWN, _boot
    L, ns = _boot(_TOWN, setup=_ITEMS)
    pick = """local ns, lv, sea = ...
      ns.qdb.farms = {}; ns.qdb.nodeGph = { ['Tin Vein'] = 10000, ['Iron Deposit'] = 20000 }
      ns.qdb.zoneLevel = { [331] = 26, [130] = 15 }
      ns.qdb.nodes = { ['Tin Vein'] = 'M:65|130:19:50,50;331:14:50,50', ['Iron Deposit'] = 'M:125|331:14:50,50' }
      ns.NodeValue = function() return 0 end
      ns.MyProfessions = function() return { { name = 'Mining', rank = 150 } } end
      ns.MyArea = function() return 406 end
      ns.ArrowBearing = function(t) if t.area == 130 then return nil, nil, 'on another continent' end return 1, 1 end
      local f = ns.FarmForNow(lv)
      return f and (f.name .. ' ' .. f.area)"""
    f = L.eval("function(ns, lv) " + pick.replace("local ns, lv, sea = ...\n", "") + " end")
    assert f(ns, 21) == "Tin Vein 331" and f(ns, 26) == "Iron Deposit 331" and f(ns, 15) == "Tin Vein 130"


def test_an_alts_gold_buys_a_recipe_that_pays():
    # 44s in hand next door to Un'Goro, whose vendor has a 2g 20s recipe that sells for ~50g; 48g on an alt; not a word of it
    L, ns = _climbs("", {"Cooking": 100})
    L.eval("""function(ns) ns.data.plan.gold = { [ns.PlayerName()] = 4400, ['Lira Ember'] = 480000 }
      ns.CanMail = function() return true end; ns.VendorFlipWhere = function() return "Un'Goro Crater 43.3, 7.7" end
      ns.VendorFlips = function(cash) local x = { item = 2589, buy = 22000, sell = 509800, profit = 460000 } return x.buy <= cash and { x } or {} end end""")(ns)
    L.execute("MOCK.money = 4400")
    lend = lambda money: [x[1:3] for x in _today(L, ns, money) if str(x[0]).startswith("lend:")]   # noqa: E731
    title, sub = lend(4400)[0]
    assert title.startswith("Have Lira Ember mail you 3g 00s for ") and "costs 2g 20s at Un'Goro Crater" in sub
    assert lend(500000) == []                                               # (your own gold covers it: the flip's own step)
    L.eval("function(ns) ns.data.plan.altPlans = { ['Lira Ember'] = { todo = { { kind = 'gold', to = ns.PlayerName(), value = 30000 } } } } end")(ns)
    assert lend(4400) == []                                                 # (a letter's on its way anyway)
    L.eval("function(ns) ns.data.plan.altPlans = {}; ns.data.plan.gold['Lira Ember'] = 60000 end")(ns)
    assert lend(4400) == []                                                 # (a quarter of the alt's gold at most)


def test_the_vendor_panel_says_why_it_sells_whats_a_little_more_at_the_ah():
    # "Worth more at the vendor" over "the AH nets ~50s 05c", for 50s
    from tests.test_gold import _ITEMS, _TOWN, _bags, _boot, _prices
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 3}, {50001: 1})
    _prices(L, ns, {50001: (5600, 30)})
    why = L.eval("""function(ns, net) ns.VendorPrice = function() return 5000 end; ns.VendorIsBest = function() return true end
      ns.AHNet = function() return net end; ns.PostVerdict = function() return nil end; ns.PlanMats = function() return {} end
      return ns.VendorReason({ itemID = 50001, quality = 2, stackCount = 3 }) end""")
    assert ns.UI.Plain(why(ns, 5005)) == "the AH pays only ~5c more each, not worth the posting"
    assert ns.UI.Plain(why(ns, 4000)) == "the AH nets ~40s 00c"


def test_a_climb_of_one_point_isnt_the_days_step():
    # "Level Engineering to 143" at 142 of 300, 12s of mats, over everything else
    L, ns = _climbs("", {"Cooking": 100})
    L.eval("""function(ns) ns.data.plan.profPlans = { [ns.PlayerName()] = { Cooking = { from = 100, milestones = {
        { skill = 125, net = -500, capital = 90000, crafts = {}, steps = {}, mats = {} } } } } }
      ns.CraftShareNow = nil; HI = 101
      ns.ProfNext = function() return { later = true, cost = 1200, steps = { { hi = HI, n = 1, step = { item = 2589, name = 'Tea' } } } } end end""")(ns)
    nx = lambda: [x.m.skill for x in ns.ProfNextSteps(ns.PlayerName(), 5000).values()]   # noqa: E731
    assert nx() == []
    L.execute("HI = 106")
    assert nx() == [106]


def test_a_quest_in_this_zone_that_raises_a_cap_is_a_step():
    # Cooking 225 of 225 in Tanaris, the quest for Artisan from someone there, and no word of it
    L, ns = _climbs("", {"Cooking": 100})
    L.eval("""function(ns) ns.LiveProfessions = function() return { Cooking = { rank = 225, max = 225 } } end
      ns.data.plan.profPlans = {}; UnitLevel = function() return 45 end
      HERE = 440; ns.MyArea = function() return HERE end; ns.ZoneName = function(a) return a == 440 and 'Tanaris' or 'Durotar' end
      ns.ProfessionTrainerLine = function() return { ready = true, needs = 'Giant Egg x12',
        text = 'Get Artisan now: the quest Clamlette Surprise, from Dirge Quikcleave, Tanaris' } end end""")(ns)
    caps = lambda: [x[1:3] for x in _today(L, ns, 5000) if str(x[0]).startswith("cap:")]   # noqa: E731
    title, sub = caps()[0]
    assert title == "Raise Cooking's cap (225/225)" and sub.endswith("Tanaris. It asks for Giant Egg x12")
    L.execute("HERE = 14")
    assert caps() == []


def test_a_rank_here_you_cant_pay_for_isnt_a_step():
    # Journeyman Tailoring's 4s 50c, first step of the day for a level 14 with 3s 92c. The fee is in the climb's training
    L, ns = _climbs("", {"Tailoring": 53})
    L.eval("""function(ns) UnitLevel = function() return 14 end; ns.data.plan.advice = {}
      ns.LiveProfessions = function() return { Tailoring = { rank = 53, max = 75 } } end; ns.InsideTrainer = function() return nil end
      ns.MyArea = function() return 1637 end; ns.NearestService = function() return { who = 'Magar', area = 1637, x = 1, y = 1 }, 50 end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Tailoring = { from = 53, milestones = {},
        training = { { recipe = 'Bolt', fee = 90 }, { cap = 150, fee = 450, skill = 50 } } } } } end""")(ns)
    ranks = lambda: [x[1] for x in _today(L, ns, 392) if str(x[0]).startswith("rank:")]   # noqa: E731
    line = lambda: ns.ProfessionTrainerLine(L.eval("{ name = 'Tailoring', rank = 53, max = 75 }")).text   # noqa: E731
    L.execute("MOCK.money = 392")
    assert ranks() == [] and line().startswith("Journeyman once you have 4s 50c")
    L.execute("MOCK.money = 900")
    assert ranks() == ["Train Journeyman Tailoring"] and line().startswith("Train Journeyman now")


def test_the_hours_crafts_and_flips_beat_the_farm_or_arent_in_it():
    # ten minutes of crafts for 41s ahead of mining that brings 80s in them; "Work 2 flips", 12s, where herbs bring 55g an hour
    from tests.test_price_snapshot import _boot
    L, ns = _boot(region=1)
    L.eval("""function(ns) UnitLevel = function() return 40 end; GPH = 1000; ns.FlipSummary = function() return 2, 1200 end
      ns.BuildPlan = function() return { crafts = { { n = 5, c = { profit = 800, title = 'Rod' } } }, buy = {}, spent = 0 } end
      ns.MountFarm = function() return { kind = 'M', name = 'Iron Deposit', area = 1, gph = GPH } end; ns.PickpocketHour = nil end""")(ns)
    steps = lambda: [str(s.title) for s in ns.HourPlan(60).steps.values()]   # noqa: E731
    got = steps()
    assert "Work 2 flips" in got and any("craft" in t for t in got)
    L.execute("GPH = 550000")
    got = steps()
    assert len(got) == 1 and got[0].startswith("Mine Iron Deposit")


def test_the_same_run_twice_is_the_one_that_says_where():
    # "Mine Iron Deposits (and level Mining for free)", in no zone, over "Mine Iron Deposit in Ashenvale" at a little less
    from tests.test_price_snapshot import _boot
    L, ns = _boot(region=1)
    L.eval("""function(ns) UnitLevel = function() return 25 end; GPH = 20000; ns.PickpocketHour = nil
      ns.ZoneName = function() return 'Ashenvale' end; ns.data = ns.data or {}; ns.data.plan = ns.data.plan or {}
      ns.data.plan.advice = { [ns.PlayerName()] = { options = { { key = 'mine', gph = 26000, verdict = 'do', title = 'Mine Iron Deposits (and level Mining for free)', why = 'x' } } } }
      ns.MountFarm = function() return { kind = 'M', name = 'Iron Deposit', area = 331, gph = GPH } end end""")(ns)
    last = lambda: str(list(ns.HourPlan(60).steps.values())[-1].title)   # noqa: E731
    assert last() == "Mine Iron Deposit in Ashenvale"
    L.execute("GPH = 9000")                                                # (far less than the other: the other stays)
    assert last().startswith("Mine Iron Deposits (and")


def test_gold_asked_of_another_character_is_on_its_own_list_too():
    # "Have Lira Ember mail you 3g" on one, and not a word of it when you log in on Lira
    L, ns = _climbs("", {"Cooking": 100})
    L.eval("""function(ns) ns.data.plan.gold = { [ns.PlayerName()] = 4400, ['Lira Ember'] = 480000 }; ns.data.plan.altPlans = {}
      ns.CanMail = function() return true end; ns.VendorFlipWhere = function() return "Un'Goro Crater 43.3, 7.7" end
      ns.VendorFlips = function(cash) local x = { item = 2589, buy = 22000, sell = 509800, profit = 460000 } return x.buy <= cash and { x } or {} end end""")(ns)
    L.execute("MOCK.money = 4400")
    me = str(ns.PlayerName())
    assert any(str(x[0]).startswith("lend:") for x in _today(L, ns, 4400))
    t = ns.ErrandsOf("Lira Ember")[1]
    assert (t.kind, t.to, t.value) == ("gold", me, 30000) and str(t.title) == f"Mail 3g 00s 00c to {me}"
    assert len(list(ns.ErrandsOf(me).values())) == 0
    ns.db.mailed = L.eval(f"{{ ['alt:gold:0:{me}'] = time() }}")            # (sent: off both lists, it's in the mailbox)
    assert len(list(ns.ErrandsOf("Lira Ember").values())) == 0
    assert not any(str(x[0]).startswith("lend:") for x in _today(L, ns, 4400)) and ns.db.lend is None


def test_the_characters_page_has_the_gold_you_asked_for():
    L, ns = _climbs("", {"Cooking": 100})
    L.eval("""function(ns) ns.summaryModel = nil
      ns.data.plan.altPlans = { ['Lira Ember'] = { level = 50, gold = 480000, todo = {} } }
      ns.db.lend = { from = 'Lira Ember', to = ns.PlayerName(), value = 30000, item = 2589, at = time() } end""")(ns)
    said = lambda: [ns.UI.Plain(d.title or d.text or "") for d in ns.P.charactersItems(ns.PlayerName()).values()]   # noqa: E731
    assert any(str(s).startswith("Mail 3g 00s 00c to ") for s in said()) and "Nothing to do here right now." not in said()
    ns.db.lend.at = 0                                                       # (asked long ago: gone)
    assert "Nothing to do here right now." in said()


def test_a_flip_worth_less_than_the_minutes_it_takes_isnt_a_step():
    # "Flip on the AH +3s 3c, 1 listing" to a level 32 with 17g
    L, ns = _climbs("", {"Cooking": 100})
    L.eval("function(ns) UnitLevel = function() return 32 end; P3 = 303; ns.FlipSummary = function() return 1, P3, 266, time(), 0 end; ns.FlipsFresh = function() return true end end")(ns)
    flips = lambda: [x[1] for x in _today(L, ns, 169151) if str(x[0]).startswith("flip")]   # noqa: E731
    assert flips() == []
    L.execute("P3 = 5000")
    assert flips() == ["Flip on the AH"]
