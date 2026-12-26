"""The gold plan smelts your own ore for its crafts instead of selling it and buying the bars (2026-12-22, the product
review: "Post Copper Ore x40" beside "Buy Copper Bar x22", about 14% lost a bar)."""
import pytest

from wowgold.addon import makes_worth

COPPER, COPPER_BAR, TIN_BAR, BRONZE, SILVER, SILVER_BAR, COAL, STEEL, IRON_BAR = 2770, 2840, 3576, 2841, 2775, 2842, 3857, 3859, 3575
RECIPES = {
    2657: {"profession": "Mining", "output": (COPPER_BAR, 1), "reagents": [(COPPER, 1)]},
    2659: {"profession": "Mining", "output": (BRONZE, 2), "reagents": [(COPPER_BAR, 1), (TIN_BAR, 1)]},
    2658: {"profession": "Mining", "output": (SILVER_BAR, 1), "reagents": [(SILVER, 1)]},
    3569: {"profession": "Mining", "output": (STEEL, 1), "reagents": [(IRON_BAR, 1), (COAL, 1)]},
    9999: {"profession": "Blacksmithing", "output": (2862, 1), "reagents": [(2835, 1)]},
    10000: {"profession": "Mining", "output": None, "reagents": []},
}


def test_only_bars_dearer_than_what_their_ore_brings_in():
    price = {COPPER: 244, COPPER_BAR: 270, TIN_BAR: 300, BRONZE: 316, SILVER: 1100, SILVER_BAR: 735, IRON_BAR: 400, STEEL: 949, 2862: 50, 2835: 1}
    worth = lambda *a: {k for k, x in makes_worth(*a).items() if not x.get("keep")}   # noqa: E731
    got = makes_worth(RECIPES, price, {COAL: 500})
    assert worth(RECIPES, price, {COAL: 500}) == {COPPER_BAR, BRONZE, STEEL}
    assert got[SILVER_BAR]["keep"] is True                              # (silver's ore is worth more than the bar: never used unasked)
    assert got[BRONZE] == {"spell": 2659, "out": 2, "mats": [{"item": COPPER_BAR, "qty": 1, "price": 270, "own": got[COPPER_BAR]},
                                                             {"item": TIN_BAR, "qty": 1, "price": 300}]}
    assert got[STEEL]["mats"][1] == {"item": COAL, "qty": 1, "price": 500, "vendor": True}
    assert COPPER_BAR not in worth(RECIPES, price | {COPPER_BAR: 232}, {COAL: 500})   # (244 less the cut: 231.8)
    assert COPPER_BAR not in makes_worth(RECIPES, price | {COPPER_BAR: 150}, {})      # (far dearer to make: not weighed at all)
    assert COPPER_BAR not in makes_worth(RECIPES, {COPPER_BAR: 270}, {})   # (an ore with no price: not known)
    assert STEEL not in worth(RECIPES, price, {COAL: 600})
    # another profession's mats once one of yours has it; a cooldown's never
    assert 2862 in makes_worth(RECIPES, price, {}, {"Blacksmithing"}) and COPPER_BAR not in makes_worth(RECIPES, price, {}, {"Blacksmithing"})
    assert 2862 not in makes_worth({9999: RECIPES[9999] | {"cooldown": 86400}}, price, {}, {"Blacksmithing"})


DATA = """
local _, ns = ...
local copper = { spell = 2657, out = 1, mats = { { item = 2770, qty = 1 } } }
local bronze = { spell = 2659, out = 2, mats = { { item = 2840, qty = 1, own = copper }, { item = 3576, qty = 1 } } }
ns.data = { generated = os.time(), names = { [2840] = "Copper Bar", [2841] = "Bronze Bar", [2770] = "Copper Ore" },
  items = { [2770] = { p = 244, fl = 200, dp = 5 } },
  plan = { flags = {}, alts = {}, deposit = { rate = 0.2, source = "estimate", duration = 2 },
    crafts = {
      { name = "Maul", item = 6214, profit = 900, suggest = 2, who = "Tarn Ember",
        reagents = { { item = 2840, qty = 12, price = 270, own = copper } } },
      { name = "Rod", item = 6215, profit = 800, suggest = 1, who = "Tarn Ember",
        reagents = { { item = 2841, qty = 3, price = 316, own = bronze } } } } } }
"""


@pytest.fixture
def plan():
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon

    def make(counts, knows=True, money=100000, more=None):
        L, ns = load_addon(DATA)
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        L.execute("local ns, k = ...; ns.KnowsRecipe = function() return k end", ns, knows)
        if more:
            L.execute("local ns = ...; table.insert(ns.data.plan.crafts, " + more + ")", ns)
        for i, n in counts.items():
            L.execute(f"MOCK.counts[{i}] = {n}")
        p = L.execute("local ns, m = ...; return ns.BuildPlan(m, ns.PlayerName(), function(i) return MOCK.counts[i] or 0 end)", ns, money)
        return {"buy": {x.item: x.qty for x in p.buy.values()}, "own": {x.item: x.qty for x in p.make.values()},
                "made": {e.c.name: e.n for e in p.crafts.values()}, "left": p.left, "spent": p.spent,
                "text": ns.SummaryText(None, money), "ns": ns, "L": L, "plan": p}
    return make


def test_own_ore_is_smelted_kept_and_only_the_rest_bought(plan):
    p = plan({2770: 40})
    assert p["own"] == {2840: 24} and p["made"]["Maul"] == 2 and 2840 not in p["buy"]
    assert p["left"](2770) == 16                                        # (what's left to sell)
    assert "Make from your own mats" in p["text"] and "Copper Bar x24" in p["text"]
    # bars in hand first, then the ore, then the auction house
    p = plan({2770: 5, 2840: 10})
    assert p["own"] == {2840: 5} and p["buy"][2840] == 9 and p["left"](2770) == p["left"](2840) == 0


def test_a_smelt_that_makes_two_leaves_the_spare_and_never_uses_a_bar_twice(plan):
    p = plan({2840: 26, 3576: 9})                                       # (24 for the mauls, 2 for four bronze)
    assert p["own"] == {2841: 4} and p["buy"] == {} and p["left"](2841) == 1 and p["left"](2840) == 0 and p["left"](3576) == 7


def test_bronze_from_the_ore_itself(plan):
    p = plan({2770: 26, 3576: 9})                                       # (as above, its copper still ore)
    assert p["own"] == {2840: 26, 2841: 4} and p["buy"] == {} and p["left"](2770) == 0 and p["left"](2841) == 1
    p = plan({2770: 25, 3576: 1})                                       # (one bronze smelt: a bar short, all three bought or none)
    assert p["own"] == {2840: 25, 2841: 2} and p["buy"] == {2841: 1} and p["left"](2770) == p["left"](3576) == 0


def test_what_one_craft_makes_feeds_another_instead_of_being_bought(plan):
    # (a bronze craft of its own to sell, from bars in hand: the rod's three come out of its four, and it's made first)
    p = plan({2840: 26, 3576: 9}, knows=False, more="""{ name = "Bronze", item = 2841, profit = 100, suggest = 2, out = 2, who = "Tarn Ember",
        reagents = { { item = 2840, qty = 1, price = 270 }, { item = 3576, qty = 1, price = 300 } } }""")
    assert p["made"] == {"Bronze": 2, "Maul": 2, "Rod": 1} and list(p["made"])[0] == "Bronze"
    assert p["buy"] == {} and p["spent"] == 0


def test_no_smelting_when_you_dont_know_how_or_cant_pay_for_the_rest(plan):
    p = plan({2770: 40}, knows=False)
    assert p["own"] == {} and p["buy"][2840] == 24 and p["left"](2770) == 40 and "Make from" not in p["text"]
    p = plan({2770: 5}, money=0)                                        # (7 bars short of one: nothing is taken)
    assert p["own"] == {} and p["left"](2770) == 5


def test_the_ore_a_plan_needs_is_kept_and_what_a_craft_makes_is_posted_in_full(plan):
    ns = plan({2770: 40})["ns"]
    assert set(ns.PlanMats().keys()) == {COPPER_BAR, BRONZE, COPPER, TIN_BAR}
    assert set(plan({2770: 40}, knows=False)["ns"].PlanMats().keys()) == {COPPER_BAR, BRONZE}
    p = plan({2840: 30, 3576: 9}, knows=False, more="""{ name = "Bronze", item = 2841, profit = 100, suggest = 4, out = 2, who = "Tarn Ember",
        reagents = { { item = 2840, qty = 1, price = 270 }, { item = 3576, qty = 1, price = 300 } } }""")
    q = p["L"].execute("""local ns, plan = ...; ns.data.items[2841] = { p = 316, fl = 200, dp = 5 }
      local now, later = ns.PostQueue(plan, 100000); local n = 0
      for _, t in ipairs({ now, later }) do for _, x in ipairs(t) do if x.item == 2841 then n = n + x.qty end end end return n""", p["ns"], p["plan"])
    assert q == 4 * 2 - 3                                               # (four crafts of two, three of them for the rod; it said 4)


def test_bars_and_crafts_come_in_an_order_you_can_make_them(plan):
    """2026-12-22, the second review: "Copper Bar x13, Bronze Bar x2, Tin Bar x1" (by item id), and a chain of three crafts
    could start with its second"""
    p = plan({2770: 40, 2771: 9})
    words = p["L"].execute("""local ns = ...; ns.data.names[3576] = "Tin Bar"
      ns.data.plan.crafts[2].reagents[1].own.mats[2].own = { spell = 3304, out = 1, mats = { { item = 2771, qty = 1 } } }
      return ns.MakeWords(ns.BuildPlan(0, ns.PlayerName(), function(i) return MOCK.counts[i] or 0 end))""", p["ns"])
    assert "Tin Bar" in words and words.index("Tin Bar") < words.index("Bronze Bar")
    craft = lambda name, item, mat: f"""{{ name = "{name}", item = {item}, profit = 5000, suggest = 1, who = "Tarn Ember",
        reagents = {{ {{ item = {mat}, qty = 1, price = 100 }} }} }}"""   # noqa: E731
    p = plan({}, knows=False, more="1, " + craft("Last", 9003, 9002) + "); table.insert(ns.data.plan.crafts, 2, "
             + craft("Middle", 9002, 9001) + "); table.insert(ns.data.plan.crafts, 3, " + craft("First", 9001, 9000))
    order = [n for n in p["made"] if n in ("First", "Middle", "Last")]
    assert order == ["First", "Middle", "Last"] and 9000 in p["buy"] and 9001 not in p["buy"] and 9002 not in p["buy"]
    last = next(e for e in p["plan"].crafts.values() if e.c.name == "Last")
    assert last.n == 1 and last.bought == 0


# 2026-12-22, the owner: "why is this saying to buy coarse grinding stone, when it's cheaper to make it and I have the skill
# to?"; "just saw it tell me to buy copper bars, when ore is cheaper and I have the skill too"
STONE, GRIND, GOLD_BAR, DAGGER_ORE = 2836, 3478, 3577, 2770
BOTH = """
local _, ns = ...
local grind = { spell = 3326, out = 1, mats = { { item = 2836, qty = 2, price = 160 } } }
local copper = { spell = 2657, out = 1, keep = KEEP, mats = { { item = 2770, qty = 1, price = 330 } } }
ns.data = { generated = os.time(), names = { [3478] = "Coarse Grinding Stone", [2836] = "Coarse Stone", [3577] = "Gold Bar",
    [2840] = "Copper Bar", [2770] = "Copper Ore" },
  items = {}, plan = { flags = {}, alts = { [2836] = { ["Bank Ember"] = STONES } }, deposit = { rate = 0.2, source = "estimate", duration = 2 },
    crafts = {
      { name = "Golden Rod", item = 11128, profit = 729, suggest = 3, who = "Tarn Ember",
        reagents = { { item = 3478, qty = 2, price = 550, own = grind }, { item = 3577, qty = 1, price = 1429 } } },
      { name = "Copper Dagger", item = 7166, profit = 903, suggest = 1, who = "Tarn Ember",
        reagents = { { item = 2840, qty = 6, price = 338, own = copper } } } } } }
"""


@pytest.fixture
def both():
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon

    def make(counts=None, knows=True, money=100000, keep="nil", stones=0, checked=None, skip=()):
        L, ns = load_addon(BOTH.replace("KEEP", keep).replace("STONES", str(stones)))
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        L.execute("local ns, k = ...; ns.KnowsRecipe = function() return k end; ns.CanMail = function() return true end; ns.MinMailValue = 0", ns, knows)
        for i, n in (counts or {}).items():
            L.execute(f"MOCK.counts[{i}] = {n}")
        for i, (price, n) in (checked or {}).items():
            L.execute(f"(...).CheckSave({i}, {{ {{ {price}, {n} }} }})", ns)
        for i in skip:
            ns.SkipBuy(i)
        p = L.execute("local ns, m = ...; return ns.BuildPlan(m, ns.PlayerName(), function(i) return MOCK.counts[i] or 0 end)", ns, money)
        return {"buy": {x.item: x.qty for x in p.buy.values()}, "make": {x.item: x.qty for x in p.make.values()}, "spent": p.spent,
                "mail": {x.item: x.qty for x in p.mail.values()}, "made": {e.c.name: e.n for e in p.crafts.values()},
                "gain": {e.c.name: e.gain for e in p.crafts.values()}, "p": p, "ns": ns, "L": L}
    return make


def test_the_cheaper_of_buying_a_mat_and_buying_what_goes_into_it(both):
    p = both()
    assert p["buy"] == {STONE: 12, GOLD_BAR: 3, COPPER: 6} and p["make"] == {GRIND: 6, COPPER_BAR: 6}
    assert p["spent"] == 12 * 160 + 3 * 1429 + 6 * 330
    assert p["gain"]["Golden Rod"] == 729 + 2 * (550 - 320)             # (what it saves is the craft's to keep)
    assert {x.item: x.into for x in p["p"].buy.values()} == {STONE: GRIND, GOLD_BAR: None, COPPER: COPPER_BAR}
    titles = [s.meta.title for s in p["L"].eval("function(ns, t) return ns.summaryModel end")(p["ns"], p["ns"].SummaryText(None, 100000)).steps.values()]
    assert titles.index("Make your mats") < next(i for i, t in enumerate(titles) if t.startswith("Craft "))
    assert next(e for e in p["p"].crafts.values() if e.c.name == "Golden Rod").bought == 3   # (not "another craft makes them")
    p = both(knows=False)
    assert p["buy"] == {GRIND: 6, GOLD_BAR: 3, COPPER_BAR: 6} and p["make"] == {}


def test_the_prices_you_check_decide_it(both):
    # the finished stones cheaper here than what they're made of; the bars the other way round, though the plan had the ore dearer
    p = both(keep="true", checked={GRIND: (300, 50), STONE: (200, 50), COPPER_BAR: (400, 50), COPPER: (298, 50)})
    assert p["buy"] == {GRIND: 6, GOLD_BAR: 3, COPPER: 6} and p["make"] == {COPPER_BAR: 6}
    # only four cheap stones listed: two made, the rest bought as they are
    p = both(checked={GRIND: (500, 50), STONE: (100, 4)})
    assert p["buy"][STONE] == 4 and p["buy"][GRIND] == 4 and p["make"][GRIND] == 2
    # one of them left off the Buy tab: the other way
    p = both(skip=[STONE])
    assert p["buy"][GRIND] == 6 and STONE not in p["buy"]
    p = both(checked={GRIND: (300, 50), STONE: (200, 50)}, skip=[GRIND])
    assert p["buy"][STONE] == 12 and GRIND not in p["buy"]


def test_yours_and_your_alts_go_first_and_ore_worth_more_than_the_bar_is_not_used_up(both):
    p = both(counts={STONE: 5}, stones=4)
    assert p["mail"] == {STONE: 4} and p["buy"][STONE] == 3 and p["make"][GRIND] == 6
    # six ore in hand that would sell for more than the bars cost: sold, and the bars bought
    p = both(counts={COPPER: 6}, keep="true", checked={COPPER_BAR: (200, 50), COPPER: (330, 50)})
    assert p["buy"][COPPER_BAR] == 6 and p["p"].left(COPPER) == 6


def test_the_check_looks_up_both(both):
    p = both()
    p["ns"].SetPlanBuy(True)
    p["L"].execute("C_Item.GetItemInfo = function() return 'x', nil, 1, 1, 1, 'Trade Goods', 'x', 20 end; MOCK.money = 100000")
    todo = {x.item for x in p["ns"].CheckTodo().values()}
    assert {STONE, GRIND, COPPER, COPPER_BAR, GOLD_BAR} <= todo


def test_a_fish_you_can_catch_says_where(both):
    p = both()
    ns, L = p["ns"], p["L"]
    fish = lambda rank, item=6289: ns.FishFor(item, rank)   # noqa: E731
    assert fish(75) == "Thunder Bluff, Orgrimmar" and fish(None) is None and fish(75, 2770) is None
    assert fish(10) == "Mulgore, Tirisfal Glades"                       # (a capital's water needs 50 to land most casts)
    L.execute("local ns = ...; ns.MyArea = function() return 215 end; ns.MyProfessions = function() return { { name = 'Fishing', rank = 80 } } end", ns)
    assert ns.GatherHint(6289) == "fish them instead (Mulgore, Thunder Bluff)"


def test_a_craft_that_brings_in_next_to_nothing_is_not_a_step(both):
    """2026-12-22, the owner, on ten Mud Snappers to buy for a dish that made 16c each"""
    p = both()
    add = lambda name, item, profit, n, mat: p["L"].execute(f"""local ns = ...; table.insert(ns.data.plan.crafts, {{ name = "{name}", item = {item},
        profit = {profit}, suggest = {n}, who = "Tarn Ember", reagents = {{ {{ item = {mat}, qty = 1, price = 19 }} }} }})""", p["ns"])   # noqa: E731
    add("Snapper", 4592, 16, 10, 6289)
    add("Stew", 4593, 45, 10, 6290)
    p["L"].execute("UnitLevel = function() return 32 end; MOCK.counts[6290] = 10")
    build = "local ns = ...; return ns.BuildPlan(100000, ns.PlayerName(), function(i) return MOCK.counts[i] or 0 end)"
    got = {e.c.name: e for e in p["L"].execute(build, p["ns"]).crafts.values()}
    assert got["Snapper"].n == 0 and p["ns"].UI.Plain(got["Snapper"].skip) == "1s 60c in all, not worth the time"
    assert got["Stew"].n == 10 and got["Golden Rod"].n == 3              # (from what's in the bags: a click, no trip)
    # three from your own mats are made, and none bought to go with them (at 90c each; for 16c they aren't worth the clicks)
    p["L"].execute("MOCK.counts[6289] = 3")
    assert {e.c.name: e.n for e in p["L"].execute(build, p["ns"]).crafts.values()}["Snapper"] == 0
    p["L"].execute("local ns = ...; for _, c in ipairs(ns.data.plan.crafts) do if c.item == 4592 then c.profit = 90 end end", p["ns"])
    e = {e.c.name: e for e in p["L"].execute(build, p["ns"]).crafts.values()}["Snapper"]
    assert (e.n, e.fromOwn, e.bought) == (3, 3, 0)
    p["L"].execute("local ns = ...; for _, c in ipairs(ns.data.plan.crafts) do if c.item == 4592 then c.profit = 16 end end", p["ns"])
    p["L"].execute("MOCK.counts[6289] = nil")
    p["L"].execute("UnitLevel = function() return 7 end")                 # (at 7 it's something)
    assert {e.c.name: e.n for e in p["L"].execute(build, p["ns"]).crafts.values()}["Snapper"] == 10


def test_what_a_vendor_pays_as_much_for_is_not_a_post(both):
    p = both()
    names = p["L"].execute("""local ns = ...
      ns.data.items[15248] = { p = 1780, v = 1791, dp = 358, fl = 1886 }; ns.data.items[2901] = { p = 1780, v = 300, dp = 60, fl = 500 }
      ns.SellFromBags = function() return { { item = 15248, qty = 1, value = 1780 }, { item = 2901, qty = 1, value = 1780 } } end
      MOCK.counts[15248] = 1
      local now, _, _, _, vendor = ns.PostQueue({ crafts = {} }, 100000)
      return now[1].item, #now, vendor[1].item, #vendor""", p["ns"])
    assert names == (2901, 1, 15248, 1)
    # the step names them and gives the real reason (it said their auctions keep coming back, of ones never posted)
    p["L"].execute("local ns = ...; ns.data.items[15248].p = 1780", p["ns"])
    p["ns"].SummaryText("Tarn Ember", 100000)
    st = next(s for s in p["L"].eval("function(ns) return ns.summaryModel end")(p["ns"]).steps.values() if s.meta and s.meta.title == "Vendor instead")
    assert "x1. A vendor pays about as much" in p["ns"].UI.Plain(st.meta.sub) and "coming back" not in st.meta.sub
