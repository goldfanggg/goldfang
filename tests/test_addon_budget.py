"""Budget planner scenarios for Goldfang's Today's plan (real Lua 5.1 via lupa, hand-built data)."""
import pytest

from tests.test_addon_lua import load_addon as _load_addon


def load_addon(*args, **kwargs):
    """These tests are about how alts' mats are used, with small sample prices: no minimum value for a mail run
    (test_a_trivial_mail_run_is_left_out covers that)."""
    L, ns = _load_addon(*args, **kwargs)
    ns.MinMailValue = 0
    return L, ns
from tests.test_analytics import addons, con  # noqa: F401  (pytest fixtures)

pytest.importorskip("lupa.lua51")

BUDGET_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [10] = "Bar", [11] = "Thread", [12] = "Ore", [20] = "Bracers", [21] = "Bar", [30] = "Boots", [40] = "Leather" },
  plan = { raidDays = 5, flags = {},
    alts = { [12] = { ["Bank Ember"] = 5, ["Tarn Ember"] = 99 } },
    crafts = {
      { name = "Bracers", item = 20, profit = 340, suggest = 2, who = "Tarn Ember",
        reagents = { { item = 10, qty = 2, price = 300 }, { item = 11, qty = 1, price = 10, vendor = true } } },
      { name = "Bar", item = 21, profit = 212, suggest = 2, who = "Tarn Ember, Oro Ember",
        reagents = { { item = 12, qty = 1, price = 73 } } },
      { name = "Boots", item = 30, profit = 100, suggest = 3, who = "Oro Ember",
        reagents = { { item = 40, qty = 4, price = 28 } } },
    } } }
"""


def budget_plan(money, counts, reserve=None):
    L, ns = load_addon(BUDGET_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    if reserve is not None:
        L.execute(f"GoldfangDB.settings.reserve = {reserve}")
    have = L.eval("function(t) return function(item) return t[item] or 0 end end")(L.table_from(counts))
    return L, ns, ns.BuildPlan(money, "Tarn Ember", have)


def test_own_mats_first_then_alts_then_buy_within_budget():
    _, _, p = budget_plan(5000, {10: 4, 11: 1})          # 50s with the default 10s reserve = 40s budget
    bracers, bar = p.crafts[1], p.crafts[2]
    assert (bracers.n, bracers.fromOwn, bracers.bought) == (2, 1, 1)   # the 2nd needs a vendor thread
    assert (bar.n, bar.bought) == (2, 0)                               # ore mailed from Bank Ember, not bought
    assert p.spent == 10 and p.budget == 4000
    buy = list(p.buy.values())
    assert len(buy) == 1 and (buy[0].item, buy[0].qty, buy[0].vendor) == (11, 1, True)
    mail = list(p.mail.values())
    assert len(mail) == 1 and (mail[0].item, mail[0].qty, mail[0]["from"]) == (12, 2, "Bank Ember")  # own row ignored
    assert [o.name for o in p.others.values()] == ["Boots"]           # Oro-only craft


def test_buys_mats_when_affordable():
    _, _, p = budget_plan(10000, {})                       # 1g, 90s budget, no mats anywhere except alt ore
    bracers = p.crafts[1]
    assert bracers.n == 2 and bracers.bought == 2          # 2 x (2 bars at 3s + thread 10c) = 12s 20c
    assert p.spent == 2 * (2 * 300 + 10) and p.spent <= p.budget


def test_never_overspends_and_shows_unaffordable():
    L, ns, p = budget_plan(1300, {}, reserve=1000)          # 3s budget, no mats, no thread
    assert p.budget == 300 and p.spent <= p.budget
    assert p.crafts[1].n == 0                              # Bracers need 6s 10c of mats
    text = ns.PlanText("Tarn Ember", 1300)
    assert "not in budget" in text and "Mail to Tarn Ember from alts" in text


def test_parse_money_and_reserve_command():
    L, ns = load_addon(BUDGET_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.ParseMoney("1g 20s") == 12000 and ns.ParseMoney("50s") == 5000 and ns.ParseMoney("75c") == 75
    assert ns.ParseMoney("2") == 20000 and ns.ParseMoney("abc") is None
    L.execute("SlashCmdList.GOLDFANG('reserve 25s')")
    assert L.globals().GoldfangDB.settings.reserve == 2500


ROI_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = {},
  plan = { raidDays = 5, flags = {}, alts = {},
    crafts = {
      { name = "Expensive", item = 1, profit = 145, suggest = 3, who = "Tarn Ember", reagents = { { item = 100, qty = 1, price = 432 } } },
      { name = "Cheap", item = 2, profit = 76, suggest = 10, who = "Tarn Ember", reagents = { { item = 101, qty = 1, price = 72 } } },
    } } }
"""


def test_buying_prefers_profit_per_gold():
    L, ns = load_addon(ROI_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    have = L.eval("function(item) return C_Item.GetItemCount(item, true) end")   # bags + bank + worn, as in game
    p = ns.BuildPlan(1000 + 1000, "Tarn Ember", have)       # 10s budget
    expensive, cheap = p.crafts[1], p.crafts[2]
    assert cheap.n == 10 and expensive.n == 0              # 10 x 72c = 7s 20c; 4s 32c more won't fit
    assert p.spent == 720


def test_maxprice_is_the_buy_tabs_and_no_copy_search():
    L, ns = load_addon(BUDGET_DATA)
    L.execute("MOCK.money = 10000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("SlashCmdList.GOLDFANG('maxprice 150')")
    assert L.globals().GoldfangDB.settings.maxPricePct == 150 and ns.MaxPricePct() == 150
    L.execute("SlashCmdList.GOLDFANG('maxprice 9999')")   # rejected
    assert L.globals().GoldfangDB.settings.maxPricePct == 150
    assert ns.ShowSearchCopy is None and ns.TSMSearch is None and L.globals().GoldfangCopyFrame is None


def test_no_single_backslash_texture_paths():
    # Lua 5.1 silently turns "\T" into "T", which breaks texture paths without any error
    import re
    from pathlib import Path
    for f in (Path(__file__).resolve().parent.parent / "addon").glob("Goldfang*/*.lua"):
        assert not re.search(r'"Interface\[A-Za-z]', f.read_text(encoding="utf-8")), f.name


SOURCES_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [2838] = "Heavy Stone", [2880] = "Weak Flux", [2840] = "Copper Bar" },
  plan = { raidDays = 5, flags = {}, alts = {},
    crafts = {
      { name = "Heavy Weightstone", item = 3241, profit = 145, suggest = 3, who = "Tarn Ember",
        reagents = { { item = 2838, qty = 1, price = 432, gather = "Mining (Tarn Ember)" },
                     { item = 2840, qty = 1, price = 98, make = "Tarn Ember (Mining)" },
                     { item = 2880, qty = 1, price = 100, vendor = true } } },
    } } }
"""


def test_unaffordable_crafts_show_where_mats_come_from():
    L, ns = load_addon(SOURCES_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.counts[2840] = 1")
    text = ns.PlanText("Tarn Ember", 994)                    # below the 10s reserve -> budget 0
    assert "not in budget" in text and "inside the reserve" in text
    assert "Heavy Stone x1 (have 0; AH ~4s 32c, or gather: Mining (Tarn Ember))" in text
    assert "Copper Bar x1 (have 1; AH ~98c, or make: Tarn Ember (Mining))" in text
    assert "Weak Flux x1 (have 0; vendor ~1s 00c)" in text


SHARED_DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = { [2836] = "Coarse Stone" },
  plan = { raidDays = 5, flags = {}, alts = {},
    crafts = {
      { name = "Coarse Weightstone", item = 3240, profit = 76, suggest = 10, who = "Tarn Ember", reagents = { { item = 2836, qty = 1, price = 72 } } },
      { name = "Coarse Grinding Stone", item = 3478, profit = 50, suggest = 5, who = "Tarn Ember", reagents = { { item = 2836, qty = 2, price = 72 } } },
    } } }
"""


def test_mat_line_reports_stock_already_used_by_earlier_crafts():
    L, ns = load_addon(SHARED_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[2836] = 8")
    import re
    text = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.PlanText("Tarn Ember", 994))
    assert "Coarse Weightstone" in text and "make 8" in text
    assert "Coarse Stone x2 (have 8, all used above; AH ~72c)" in text


GATHER_DATA = """
local _, ns = ...
ns.data = { generated = os.time(),
  names = { [2775] = "Silver Ore", [2771] = "Tin Ore", [1705] = "Lesser Moonstone", [2772] = "Iron Ore", [2838] = "Heavy Stone", [3240] = "Coarse Weightstone" },
  items = { [2775] = { p = 824 }, [3240] = { p = 156 }, [2581] = { p = 28, ns = true } },
  plan = { raidDays = 5, flags = {}, alts = {},
    crafts = {
      { name = "Heavy Weightstone", item = 3241, profit = 145, suggest = 3, who = "Tarn Ember",
        reagents = { { item = 2838, qty = 1, price = 428, gather = "Mining (Tarn Ember)", node = "Iron Deposit", nodeSkill = 125 } } },
      { name = "Coarse Weightstone", item = 3240, profit = 76, suggest = 2, who = "Tarn Ember",
        reagents = { { item = 2836, qty = 1, price = 72 } } },
    },
    gathering = { ["Tarn Ember"] = { Mining = { rank = 118, max = 150, nodes = {
      { name = "Tin Vein", skill = 65, can = true, zones = { "Hillsbrad Foothills" }, yours = {},
        items = { { item = 2771, price = 209 }, { item = 1705, price = 609 } } },
      { name = "Silver Vein", skill = 75, can = true, zones = { "Ashenvale" }, yours = { "The Barrens" },
        items = { { item = 2775, price = 824 } } },
      { name = "Iron Deposit", skill = 125, can = false, zones = { "Arathi Highlands" }, yours = {},
        items = { { item = 2772, price = 480 }, { item = 2838, price = 428 } } },
    } } } } } }
"""


def test_do_now_best_gold_and_skill_aware_hints():
    import re
    L, ns = load_addon(GATHER_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[2836] = 2; MOCK.counts[2775] = 12; MOCK.counts[2581] = 54")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.PlanText(None, 994))
    assert "Do now" in t and "1. Craft: Coarse Weightstone x2" in t
    assert "Post from the Goldfang AH panel" in t and "Silver Ore x12 (~98s 88c, deposit" in t     # spare Silver Ore to sell
    assert "item 2581" not in t and "Wool Bandage" not in t                                   # consumables you use are never suggested
    assert "mine Iron Deposit at Mining 125 (you: 118)" in t                                  # skill-aware hint
    best = t[t.index("Best gold for your time"):]
    assert best.index("Mine Silver Vein") < best.index("Mine Tin Vein")                       # most valuable first
    assert "you found it in The Barrens" in best and "Classic spawns: Hillsbrad Foothills" in best
    assert "Next: Iron Deposit at Mining 125 (you: 118)" in best


def test_exporter_training_and_dont_smelt_flags(con, addons):
    from wowgold import addon as W
    # Tarn capped in Mining with a trainer rank available; smelting copper loses money in this fixture?
    con.execute("INSERT INTO character_played VALUES ('Tarn Ember', 1, 1000, 26)")
    tr = addons + "/SkillUpForever/Data/Trainer.lua"
    with open(tr, "a", encoding="utf-8") as fh:
        fh.write("ns.TrainerRanks = { [186] = { { 150, 500, 50, 0 }, { 225, 4500, 125, 0 } } }\n")
    from wowgold import analytics as A
    A._skillup.cache_clear()
    chars = {"Tarn Ember": {"Mining": {"rank": 75, "max": 75, "spells": {2657}}}}
    d = W.build_data(con, addons, chars)
    flags = " | ".join(d["plan"]["flags"])
    assert "Train now:" in flags and "Journeyman Mining (cap 75 -> 150" in flags and "you are capped" in flags


def test_stock_you_hold_or_have_listed_counts_toward_the_craft_amount():
    # Bracers: suggest 2; you hold 1 already -> craft 1. Bar: suggest 2; 3 listed on the AH -> craft none.
    L, ns = load_addon(BUDGET_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("GoldfangDB.auctions = { ['Tarn Ember - CAMWOW US1 Realm 5 PvE'] = { [7] = { item = 21, qty = 3, status = 'active' } } }")
    have = L.eval("function(t) return function(item) return t[item] or 0 end end")(L.table_from({10: 4, 11: 1, 12: 5, 20: 1}))
    p = ns.BuildPlan(10000, "Tarn Ember", have)
    bracers, bar = p.crafts[1], p.crafts[2]
    assert bracers.n == 1 and bar.n == 0 and bar.skip == "you already have 3 to sell"
    text = ns.PlanText("Tarn Ember", 10000)
    assert "Bar  +2s 12c each, skip: you already have 3 to sell" in text.replace("|r", "").replace("|cff9d9d9d", "")


def test_no_crafting_while_the_ah_is_under_break_even():
    L, ns = load_addon(BUDGET_DATA.replace('names = {', 'items = { [20] = { p = 1000, fl = 900 } }, names = {'))
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("GoldfangDB.live = { [20] = { price = 850, at = MOCK.now } }")   # AH shows bracers at 8s 50c
    have = L.eval("function(t) return function(item) return t[item] or 0 end end")(L.table_from({10: 4, 11: 1}))
    p = ns.BuildPlan(10000, "Tarn Ember", have)
    assert p.crafts[1].n == 0 and p.crafts[1].skip == "AH price is under break-even right now"
    # the bars it would have used are free to sell instead
    assert p.left(10) == 4


def test_post_list_has_one_line_per_item():
    data = BUDGET_DATA.replace('names = {', 'items = { [21] = { p = 300, dp = 1 } }, names = {')
    L, ns = load_addon(data)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[21] = 1")
    have = L.eval("function(t) return function(item) return t[item] or 0 end end")(L.table_from({12: 5, 21: 1}))
    p = ns.BuildPlan(10000, "Tarn Ember", have)
    now, later, *_ = ns.PostQueue(p, 10000)
    bars = [x for x in now.values() if x.item == 21]
    assert len(bars) == 1 and bars[0].qty == p.crafts[2].n + 1   # crafted + the one in your bags


def test_low_return_crafts_use_your_mats_but_never_buy_them():
    # Kit: 45s of mats for 4s profit (9%). Buy nothing for it; craft it only from mats already held.
    data = BUDGET_DATA.replace('''      { name = "Boots"''', '''      { name = "Kit", item = 50, profit = 414, suggest = 1, who = "Tarn Ember",
        reagents = { { item = 51, qty = 1, price = 4500 } } },
      { name = "Boots"''')
    L, ns = load_addon(data)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    have = lambda counts: L.eval("function(t) return function(item) return t[item] or 0 end end")(L.table_from(counts))
    p = ns.BuildPlan(100000, "Tarn Ember", have({}))
    kit = [e for e in p.crafts.values() if e.c.name == "Kit"][0]
    assert kit.n == 0 and kit.skip.startswith("only 9% return on 45s 00c of mats")
    assert all(b.item != 51 for b in p.buy.values())
    p = ns.BuildPlan(100000, "Tarn Ember", have({51: 1}))
    kit = [e for e in p.crafts.values() if e.c.name == "Kit"][0]
    assert kit.n == 1 and kit.fromOwn == 1


def test_summary_names_what_to_buy_and_where():
    # Bracers need 2 bars (AH) + 1 thread (vendor) each; nothing held, so both get bought
    L, ns = load_addon(BUDGET_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    import re
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 10000))
    assert "1. Buy from a trade supplies vendor: Thread x2 (~20c)" in t
    assert "2. Buy on the AH: Bar x4 (~12s 00c; Goldfang AH panel > Buy)" in t
    assert "Craft 2 Bracers" in t and "with the mats from above" in t


def test_never_suggests_selling_worn_or_soulbound_gear():
    data = BUDGET_DATA.replace('names = {', 'items = { [60] = { p = 1500 }, [61] = { p = 1200 }, [62] = { p = 900 } }, names = { [60] = "Shoulders", [61] = "Cuirass", [62] = "Spare Bracers", ')
    L, ns = load_addon(data)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.equipped[60] = 1; MOCK.counts[61] = 1; MOCK.bound[61] = true; MOCK.counts[62] = 1")
    have = L.eval("function(item) return C_Item.GetItemCount(item, true) end")   # bags + bank + worn, as in game
    sell = [x.item for x in ns.SellFromBags(ns.BuildPlan(10000, "Tarn Ember", have)).values()]
    assert sell == [62]          # worn shoulders and soulbound cuirass are left alone


def test_held_items_are_not_posted_or_charged_a_deposit():
    data = BUDGET_DATA.replace('names = {', 'items = { [70] = { p = 200, fl = 160, dp = 2 }, [71] = { p = 300, fl = 240, dp = 2 } }, '
                                            'names = { [70] = "Stone", [71] = "Fish", ')
    L, ns = load_addon(data)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.counts[70] = 10; MOCK.counts[71] = 5")
    L.execute("GoldfangDB.live = { [70] = { price = 120, at = MOCK.now } }")      # stone: AH under its min
    have = L.eval("function(item) return C_Item.GetItemCount(item, true) end")
    p = ns.BuildPlan(10000, "Tarn Ember", have)
    now, later, dep, hold, *_ = ns.PostQueue(p, 10000)
    assert [x.item for x in now.values()] == [71] and [x.item for x in hold.values()] == [70] and dep == 10
    import re
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 10000))
    assert "Holding (the AH is under your min): Stone x10." in t and "Fish x5" in t
    # nothing left to post: the held line stands on its own, not indented under a step that isn't there
    L.execute("GoldfangDB.live[71] = { price = 100, at = MOCK.now }")
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 10000))
    assert "\nNot posting yet (the AH is under your min): Stone x10, Fish x5." in t and "Post on the AH" not in t


def test_mining_text_comes_from_your_skill_and_nodes():
    data = BUDGET_DATA.replace("plan = { raidDays = 5, flags = {},", '''plan = { raidDays = 5, flags = {},
    gathering = { ["Tarn Ember"] = { Mining = { rank = 118, max = 150, nodes = {
      { name = "Copper Vein", skill = 1, can = true, items = { { item = 1, price = 98 } } },
      { name = "Tin Vein", skill = 65, can = true, items = { { item = 2, price = 189 } } },
      { name = "Silver Vein", skill = 75, can = true, items = { { item = 3, price = 742 } } },
      { name = "Iron Deposit", skill = 125, can = false, items = { { item = 4, price = 438 } } } } } } },
    advice = { ["Tarn Ember"] = { goal = { name = "Mount at 40", level = 26, goalLevel = 40, total = 1, target = 2 },
      options = { { key = "level", verdict = "required", steps = {} } } } },''')
    L, ns = load_addon(data)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    import re
    t = re.sub(r"\|c[0-9a-f]{8}|\|r", "", ns.SummaryText("Tarn Ember", 0))
    assert "mine every Silver Vein and Tin Vein you pass (Iron Deposits from Mining 125)" in t



def test_a_trivial_mail_run_is_left_out():
    # alts hold the mats, but they're worth a few silver: not worth logging on to mail them, so no mail step
    L, ns = _load_addon(BUDGET_DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    have = L.eval("function(t) return function(item) return t[item] or 0 end end")(L.table_from({}))
    assert len(list(ns.BuildPlan(100000, "Tarn Ember", have).mail.values())) == 0
    ns.MinMailValue = 0
    assert len(list(ns.BuildPlan(100000, "Tarn Ember", have).mail.values())) > 0
