"""The skill-up coach (2026-12-07, the owner: "why when I'm trying to skill up my skills is there no advice here?",
"there's actually nothing in there for cooking", "I have loads of copper ore in my bank. Why isn't it saying to use the
materials I already have"; then "yes go ahead with all four"): plans for Cooking and First Aid, what you own used
before buying, one profession's page, the panel beside the profession window, and the guide box's hints."""
import pandas as pd
import pytest

from wowgold import addon as W
from wowgold import analytics as A
from wowgold import profplan as P
from wowgold import skillup
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP, strip

LINES = {v: k for k, v in skillup.SKILL_LINES.items()}
COOK, FA, MINE, BS = LINES["Cooking"], LINES["First Aid"], LINES["Mining"], LINES["Blacksmithing"]
MEAT, SPICE, SPICED, CHARRED, LINEN, BANDAGE = 2672, 2678, 2680, 2679, 2589, 1251
ORE, BAR, TIN_ORE, TIN_BAR, BRONZE, BRACERS, BOOK = 2770, 2840, 2771, 3576, 2841, 2853, 16072


def _setup(monkeypatch, meat_price=None, bar_price=60.0, ore_price=20.0):
    R = {2538: {"skill_line": COOK, "reagents": [(MEAT, 1)], "output": (CHARRED, 1)},            # free with Cooking
         2539: {"skill_line": COOK, "reagents": [(MEAT, 1), (SPICE, 1)], "output": (SPICED, 1)},  # trainer's
         2546: {"skill_line": COOK, "reagents": [(MEAT, 2), (SPICE, 1)], "output": (2687, 1)},    # trainer's, to Expert
         3275: {"skill_line": FA, "reagents": [(LINEN, 1)], "output": (BANDAGE, 1)},
         2657: {"skill_line": MINE, "reagents": [(ORE, 1)], "output": (BAR, 1)},                  # Smelt Copper: free
         3304: {"skill_line": MINE, "reagents": [(TIN_ORE, 1)], "output": (TIN_BAR, 1)},          # Smelt Tin: trainer's
         2663: {"skill_line": BS, "reagents": [(BAR, 3)], "output": (BRACERS, 1)}}
    T = {"Thresholds": {2538: [1, 45, 65, 85], 2539: [1, 50, 70, 90], 2546: [80, 160, 180, 240], 3275: [1, 30, 45, 60],
                        2657: [1, 25, 47, 70], 3304: [1, 50, 62, 75], 2663: [1, 20, 40, 60]},
         "TrainerFees": {2539: [50, 10], 2546: [100, 80], 3304: [50, 65]},
         "TrainerRanks": {COOK: [[150, 500, 50, 10]], FA: [[150, 500, 50, 0]], BS: [[150, 450, 50, 10]]},
         "RankBooks": {COOK: [[225, BOOK, 10000, 125, 0]], FA: [[225, 16084, 10000, 125, 0]]},
         "RankQuests": {COOK: [[300, 6610, 225, 35, "A"], [300, 6610, 225, 35, "H"]],
                        FA: [[300, 6624, 225, 35, "A"], [300, 6622, 225, 35, "H"]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({SPICE: 2}, {MEAT: 1, CHARRED: 3, SPICED: 4, BANDAGE: 2, BRACERS: 20}))
    rows = [{"item_id": LINEN, "price": 20.0, "name": "Linen Cloth"}, {"item_id": BAR, "price": bar_price, "name": "Copper Bar"},
            {"item_id": ORE, "price": ore_price, "name": "Copper Ore"}, {"item_id": TIN_ORE, "price": 30.0, "name": "Tin Ore"},
            {"item_id": TIN_BAR, "price": 50.0, "name": "Tin Bar"}, {"item_id": BOOK, "price": None, "name": "Expert Cookbook"}]
    rows.append({"item_id": MEAT, "price": meat_price, "name": "Stringy Wolf Meat"})   # (no price: not on the AH)
    prices = pd.DataFrame(rows).assign(DBRegionSaleAvg=lambda d: d["price"], DBRegionSoldPerDay=1.0)
    monkeypatch.setattr(A, "current_prices", lambda con: prices)


WOLVES = {MEAT: [{"npc": 299, "name": "Young Wolf", "min": 1, "max": 3, "zone": 12},
                 {"npc": 525, "name": "Mangy Wolf", "min": 6, "max": 7, "zone": 12},
                 {"npc": 1131, "name": "Prairie Wolf", "min": 7, "max": 8, "zone": 215}]}


# ------------------------------------------------------------------------------------------------ the companion's plans


def test_cooking_is_planned_from_drops_on_your_way_and_its_expert_rank_is_a_book(monkeypatch):
    _setup(monkeypatch)
    chars = {"Mira Ember": {"Cooking": {"rank": 40, "max": 150, "spells": set()}}}
    pl = P.plan(None, None, chars, "Mira Ember", "Cooking", level=6, target=225, drops=WOLVES, faction="H")
    # Charred Wolf Meat is known with Cooking itself (no scan saw it); the meat costs what a vendor gives (1c): kept as you go
    steps = [s for m in pl["milestones"] for s in m["steps"]]
    assert steps[0]["item"] == CHARRED and steps[0]["from"] == 40
    meat = next(x for x in pl["milestones"][0]["mats"] if x["item"] == MEAT)
    assert meat["drop"]["on"] and meat["drop"]["mobs"][0] == "Young Wolf" and meat["drop"]["zones"] == [12, 215]
    keep = pl["keep"][0]
    assert keep["item"] == MEAT and set(keep["zones"]) == {12, 215} and keep["need"] >= 1
    # Expert from the book (a vendor's), at 125: the trainer only teaches Journeyman
    book = next(t for t in pl["training"] if t.get("cap") == 225)
    assert book == {"cap": 225, "fee": 10000, "level": 0, "how": "book", "item": BOOK, "itemName": "Expert Cookbook", "skill": 125}
    # far from your level, the wolves aren't on your way, and with no price the meat can't be planned
    far = P.plan(None, None, chars, "Mira Ember", "Cooking", level=40, target=150, drops=WOLVES)
    assert "keep" not in far and not any(s["item"] == CHARRED for m in far["milestones"] for s in m["steps"])


def test_first_aid_is_planned_and_its_artisan_quest_is_your_sides(monkeypatch):
    _setup(monkeypatch)
    chars = {"Mira Ember": {"First Aid": {"rank": 1, "max": 75, "spells": {3275}}}}
    pl = P.plan(None, None, chars, "Mira Ember", "First Aid", level=40, target=300, faction="H")
    assert pl["milestones"][0]["steps"][0]["item"] == BANDAGE
    assert pl["milestones"][0]["mats"][0]["item"] == LINEN
    assert P.rank_list(A._skillup(None)[0], FA, "H")[-1] == [300, 0, 225, 35, "quest", 6622]
    assert P.rank_list(A._skillup(None)[0], FA, "A")[-1] == [300, 0, 225, 35, "quest", 6624]


def test_your_own_ore_is_smelted_before_buying_bars_a_few_copper_cheaper(monkeypatch):
    # the owner's: "for this it says buy copper bars, I have loads of copper ore in my bank"
    _setup(monkeypatch, bar_price=18.0, ore_price=20.0)   # bars 18c, ore 20c: buying is 2c a bar cheaper
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 1, "max": 75, "spells": {2663}},
                          "Mining": {"rank": 50, "max": 75, "spells": set()}}}   # (no scan saw Smelt Copper)
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=20, target=20, stock={ORE: 200})
    bar = next(x for x in pl["milestones"][0]["mats"] if x["item"] == BAR)
    assert "make" not in bar                                   # (buying is the cheaper way for bars you don't have)
    own = bar["own"]
    assert own["prof"] == "Mining" and own["known"] is True and own["n"] == min(bar["qty"], 200)
    assert own["recipes"] == [{"item": BAR, "out": 1, "spell": 2657, "inputs": [{"item": ORE, "qty": 1}]}]
    # ...but not when buying saves a clear amount (more than a quarter of what the ore would sell for)
    _setup(monkeypatch, bar_price=5.0, ore_price=20.0)
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=20, target=20, stock={ORE: 200})
    assert "own" not in next(x for x in pl["milestones"][0]["mats"] if x["item"] == BAR)
    # ...and without ore, the smelt still, none made yet: the game counts ore you pick up before you craft (2026-12-14,
    # the owner's Silver Ore mined after the companion's run, the Silver Bars still to buy)
    _setup(monkeypatch, bar_price=18.0, ore_price=20.0)
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=20, target=20)
    own = next(x for x in pl["milestones"][0]["mats"] if x["item"] == BAR)["own"]
    assert own["n"] == 0 and own["recipes"][0]["inputs"] == [{"item": ORE, "qty": 1}]


def test_alts_ore_counts_and_a_trainer_recipe_no_scan_saw_is_asked_of_the_game(monkeypatch):
    _setup(monkeypatch, bar_price=18.0, ore_price=20.0)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 1, "max": 75, "spells": {2663}},
                          "Mining": {"rank": 50, "max": 75, "spells": set()}}}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=20, target=20, alts={ORE: {"Bank Ember": 40}})
    bar = next(x for x in pl["milestones"][0]["mats"] if x["item"] == BAR)
    assert bar["own"]["n"] == min(bar["qty"], 40) and pl["altStock"] == {ORE: {"Bank Ember": 40}}
    # Smelt Tin: the trainer's (50c at 65), Mining 70, never scanned: offered for your tin ore, the game confirms it
    R = A._skillup(None)[1]
    R[2664] = {"skill_line": BS, "reagents": [(TIN_BAR, 2)], "output": (2852, 1)}
    A._skillup(None)[0]["Thresholds"][2664] = [1, 15, 35, 55]
    A._skillup(None)[0]["Thresholds"][2663] = [1, 60, 80, 100]   # (the bracers: not known here)
    chars["Tarn Ember"]["Blacksmithing"]["spells"] = {2664}
    chars["Tarn Ember"]["Mining"]["rank"] = 70
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=20, target=15, stock={TIN_ORE: 50})
    tin = next(x for x in pl["milestones"][0]["mats"] if x["item"] == TIN_BAR)
    assert tin["own"]["known"] is False and tin["own"]["recipes"][0]["spell"] == 3304


def test_the_game_says_which_recipes_you_know(tmp_path):
    sv = tmp_path / "Goldfang.lua"
    sv.write_text('GoldfangDB = { ["known"] = { ["Tarn Ember - Realm"] = { [2657] = true, [3304] = true }, '
                  '["Mira Ember - Realm"] = { [2538] = true } } }\n', encoding="utf-8")
    known = W.known_from_game(sv)
    assert known == {"Tarn Ember": {2657, 3304}, "Mira Ember": {2538}}
    R = {2657: {"skill_line": MINE}, 3304: {"skill_line": MINE}, 2538: {"skill_line": COOK}}
    chars = W.with_known({"Tarn Ember": {"Mining": {"rank": 70, "max": 75, "spells": set()}, "Cooking": {"rank": 1, "max": 75, "spells": set()}}},
                         known, R)
    assert chars["Tarn Ember"]["Mining"]["spells"] == {2657, 3304} and chars["Tarn Ember"]["Cooking"]["spells"] == set()
    assert W.known_from_game(None) == {}


def test_profession_plans_cover_cooking_and_first_aid_with_your_stock(monkeypatch):
    _setup(monkeypatch)
    seen = []
    monkeypatch.setattr(P, "plan", lambda con, addons, chars, char, prof, **kw: seen.append((char, prof, kw)) or
                        {"to": 2, "from": 1, "earn": []})
    monkeypatch.setattr(P, "drop_sources", lambda addons, items, con=None: WOLVES)

    class Con:
        def execute(self, *a):
            class R:
                def fetchone(self):
                    return (6,)

                def fetchall(self):   # (advisor.levels: Mira at 6)
                    return [("Mira Ember", 1, 6)]
            return R()
    inv = pd.DataFrame([{"character": "Mira Ember", "item_id": MEAT, "location": "bank", "quantity": 5},
                        {"character": "Bank Ember", "item_id": MEAT, "location": "bags", "quantity": 7},
                        {"character": "Bank Ember", "item_id": MEAT, "location": "auctions", "quantity": 9}])
    chars = {"Mira Ember": {"Cooking": {"rank": 1, "max": 75, "spells": set()}, "First Aid": {"rank": 1, "max": 75, "spells": set()},
                          "Fishing": {"rank": 1, "max": 75, "spells": set()}}}
    out = W.profession_plans(Con(), None, chars, inv=inv)
    assert set(out["Mira Ember"]) == {"Cooking", "First Aid"}          # Fishing's advice is the game's own
    cook = next(kw for c, p, kw in seen if p == "Cooking")
    assert cook["stock"] == {MEAT: 5} and cook["alts"][MEAT] == {"Bank Ember": 7} and cook["drops"] == WOLVES


# ------------------------------------------------------------------------------------------------ in game


COACH = """
-- the profession window (the classic calls Forever's client has; the newer ones are tried first and absent here)
MOCK.trade = { name = 'Cooking', rank = 75, max = 150, list = {} }
GetTradeSkillLine = function() return MOCK.trade.name, MOCK.trade.rank, MOCK.trade.max end
GetNumTradeSkills = function() return #MOCK.trade.list end
GetTradeSkillInfo = function(i) local r = MOCK.trade.list[i]; return r.name, r.kind, r.avail or 0 end
GetTradeSkillItemLink = function(i) return '|cffffffff|Hitem:' .. MOCK.trade.list[i].item .. '::::::::|h[x]|h|r' end
SelectTradeSkill = function(i) MOCK.selected = i end
TradeSkillFrame = CreateFrame('Frame'); TradeSkillFrame:Hide()
MOCK.known = {}
IsPlayerSpell = function(id) return MOCK.known[id] == true end
"""

COOK_PLAN = """plan = { profPlans = { ["Tarn Ember"] = {
  Cooking = { from = 75, capNow = 150, to = 150, training = { { cap = 225, fee = 10000, level = 0, how = "book", item = 16072, itemName = "Expert Cookbook", skill = 125 } },
    keep = { { item = 2672, need = 30, zones = { [17] = { "Prairie Wolf", "Savannah Prowler" } } } },
    milestones = { { skill = 125, capital = 300, net = 200, crafts = {},
      steps = { { item = 2680, spell = 2539, n = 5, from = 75, to = 80, ah = 0, vendor = 4, made = 1, learn = 0,
                  reagents = { { item = 2672, qty = 1 }, { item = 2678, qty = 1 } } } },
      mats = { { item = 2672, qty = 5, price = 10, drop = { on = true, mobs = { "Prairie Wolf" }, zones = { 17 } } },
               { item = 2678, qty = 5, price = 2, vendor = true } } } } },
  Blacksmithing = { from = 40, capNow = 75, to = 75,
    milestones = { { skill = 75, capital = 600, net = 300, crafts = {},
      steps = { { item = 2853, spell = 2663, n = 10, from = 40, to = 50, ah = 0, vendor = 20, made = 1, learn = 0,
                  reagents = { { item = 2840, qty = 3 } } } },
      mats = { { item = 2840, qty = 30, price = 18,
                 own = { prof = "Mining", n = 30, value = 570, known = false, crafts = { { item = 2840 } },
                         recipes = { { item = 2840, out = 1, spell = 2657, inputs = { { item = 2770, qty = 1 } } } } } } } } } },
  } },"""

NAMES = {2672: "Stringy Wolf Meat", 2678: "Mild Spices", 2680: "Spiced Wolf Meat", 2840: "Copper Bar", 2770: "Copper Ore",
         2853: "Copper Bracers", 16072: "Expert Cookbook"}


def boot(plan=COOK_PLAN, setup=""):
    L, ns = load_addon(DATA.replace("plan = {", plan, 1) if plan else DATA, setup=SETUP + COACH + setup)
    for i, n in NAMES.items():
        ns.data.names[i] = n
    L.execute("MOCK.money = 1000000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def crafting_rows(L):
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    # (Professions' Crafting tab since 2026-12-11: its intro line and tab strip aren't the crafting rows)
    return [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()
            if not (r.lead or r.tabs)]


def steps_of(rows):
    return {r["title"].split(". ", 1)[1]: r for r in rows if (r.get("title") or "")[:1].isdigit()}


def test_copper_ore_in_the_bank_is_taken_out_and_smelted_not_bought():
    L, ns = boot()
    ns.craftFocus = "Blacksmithing"
    L.execute("MOCK.bankcounts[2770] = 30; MOCK.known[2657] = true")     # Smelt Copper known (the spellbook says)
    steps = steps_of(crafting_rows(L))
    assert steps["Take from the bank"]["sub"] == "Copper Ore x30"
    assert steps["Smelt"]["sub"] == "Copper Bar x30"
    assert "Check prices, then buy on the AH" not in steps
    assert L.eval("GoldfangDB.known['Tarn Ember - CAMWOW US1 Realm 5 PvE'][2657]") is True   # (the companion learns it)
    # 20 ore: 20 smelted, the other 10 bars bought
    L.execute("MOCK.bankcounts[2770] = 20")
    steps = steps_of(crafting_rows(L))
    assert steps["Smelt"]["sub"] == "Copper Bar x20" and steps["Check prices, then buy on the AH"]["sub"] == "Copper Bar x10"
    # the game says you don't know Smelt Copper: bars are bought
    L.execute("MOCK.known[2657] = nil; GoldfangDB.known = nil")
    steps = steps_of(crafting_rows(L))
    assert "Smelt" not in steps and steps["Check prices, then buy on the AH"]["sub"] == "Copper Bar x30"


def test_an_alts_ore_is_mailed_over_before_buying():
    plan = COOK_PLAN.replace("Blacksmithing = { from = 40,", "Blacksmithing = { altStock = { [2770] = { [\"Bank Ember\"] = 12 } }, from = 40,")
    L, ns = boot(plan)
    ns.craftFocus = "Blacksmithing"
    L.execute("MOCK.bankcounts[2770] = 10; MOCK.known[2657] = true")
    steps = steps_of(crafting_rows(L))
    # (2026-12-14: the alts' counts are the companion's last look, and the title says how old)
    mail = next(v for k, v in steps.items() if k.startswith("Mail from your alts"))
    assert mail["sub"] == "Copper Ore x12 (Bank Ember)" and "(counts from" in mail["title"]
    assert steps["Smelt"]["sub"] == "Copper Bar x22" and steps["Check prices, then buy on the AH"]["sub"] == "Copper Bar x8"


def test_cooking_says_keep_the_meat_as_you_go_and_buy_only_the_spices():
    L, ns = boot()
    ns.craftFocus = "Cooking"
    rows = crafting_rows(L)
    assert rows[0]["header"] == "Cooking 75/150"
    steps = steps_of(rows)
    assert steps["Buy on the AH, or keep as you go"]["sub"] == "Stringy Wolf Meat x5"
    assert steps["Buy from a trade supplies vendor"]["sub"] == "Mild Spices x5"
    assert "Check prices, then buy on the AH" not in steps
    assert steps["Make Spiced Wolf Meat until 80 (about 5)"]


def test_clicking_a_profession_opens_its_own_page_with_the_others_folded():
    L, ns = boot(setup="""
      GetProfessions = function() return 1, 2 end
      GetProfessionInfo = function(i)
        if i == 1 then return 'Blacksmithing', 136241, 40, 75, 0, 0, 164 end
        return 'Cooking', 133971, 125, 150, 0, 0, 185
      end""")
    items = list(ns.ProfessionItems().values())
    cook = next(i for i in items if (i.title or "").startswith("Cooking"))
    assert cook.click.startswith("Click: its own page")
    cook.onClick(cook)
    rows =[{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    heads = [r.get("header") for r in rows if r.get("header")]
    assert heads[0] == "Cooking 125/150" and "Blacksmithing 40/75" in heads
    # its trainer rank: Expert at 125 is a book from a vendor (on Your professions, the tab you clicked it on, since
    # 2026-12-11: it was on both tabs)
    assert any(strip(i.title or "").startswith("Get Expert now: the book \"Expert Cookbook\"") for i in items)
    assert not any((r.get("title") or "").startswith("Get Expert now") for r in rows)
    # Blacksmithing below, folded: one row, a click unfolds it
    show = next(r for r in rows if r.get("title") == "Show Blacksmithing")
    show["onClick"](show)
    rows = crafting_rows(L)
    at = [x.get("header") for x in rows].index("Blacksmithing 40/75")
    assert any((r.get("title") or "").endswith("Make Copper Bracers until 50 (about 10)") for r in rows[at:])
    # the "Your climb" row on Details > Professions opens it too
    bs = next(i for i in ns.ProfessionItems().values() if (i.title or "").endswith("Your climb|r"))
    bs.onClick(bs)
    assert ns.craftFocus == "Blacksmithing" and crafting_rows(L)[0]["header"] == "Blacksmithing 40/75"


def test_the_trainer_line_names_the_nearest_trainer_and_points_the_arrow():
    L, ns = boot(setup="""
      GetProfessions = function() return 2 end
      GetProfessionInfo = function(i) return 'Cooking', 133971, 60, 75, 0, 0, 185 end""")
    ns.NearestService = L.eval("function(kind) MOCK.asked = kind; return { area = 1637, x = 57.5, y = 53.1, who = 'Zamja' }, 40 end")
    ns.ZoneName = L.eval("function(a) return a == 1637 and 'Orgrimmar' or nil end")
    tl = ns.ProfessionTrainerLine(L.eval("{ name = 'Cooking', rank = 60, max = 75 }"))
    assert tl.text == "Train Journeyman now: Zamja, Orgrimmar" and tl.ready
    L.execute("MOCK.arrow = nil; ns_near_called = nil")
    ns.ArrowOverride = L.eval("function(t, who) MOCK.arrowTo = who end")   # (the trainer the line names: 2026-12-14)
    tl.onClick()
    assert L.eval("MOCK.arrowTo") == "Zamja"
    early = ns.ProfessionTrainerLine(L.eval("{ name = 'Cooking', rank = 30, max = 75 }"))
    assert early.text == "Journeyman at 50: Zamja, Orgrimmar" and not early.due
    quest = ns.ProfessionTrainerLine(L.eval("{ name = 'First Aid', rank = 225, max = 225 }"))
    assert quest.text.startswith("Artisan at 225") and "quest" in quest.text
    # the Fishing row says where to fish at your skill
    f = ns.FishingSpots(80)
    assert [z.name for z in f.good.zones.values()] == ["The Barrens", "Silverpine Forest"] and f.next.at == 125
    # (your side's zones, your continent's first: 2026-12-24, an orc sent to fish in Redridge and Duskwood)
    assert [z.name for z in ns.FishingSpots(155).good.zones.values()] == ["Stonetalon Mountains", "Ashenvale", "Hillsbrad Foothills"]


def test_the_panel_beside_the_profession_window_says_the_next_recipe_and_picks_it():
    L, ns = boot()
    L.execute("""MOCK.counts[2672] = 3; MOCK.counts[2678] = 5
      MOCK.trade.list = { { name = 'Meat', kind = 'header' }, { name = 'Charred Wolf Meat', kind = 'easy', item = 2679 },
                          { name = 'Spiced Wolf Meat', kind = 'optimal', item = 2680, avail = 3 } }
      TradeSkillFrame:Show(); MOCK.fire('TRADE_SKILL_SHOW')""")
    p = L.eval("GoldfangProfCoachFrame")
    assert p.IsShown(p)
    assert p.nextText == "Next: Spiced Wolf Meat until 80 (about 5)" and p.subText == "mats for 3, need 2 Stringy Wolf Meat"
    assert L.eval("GoldfangProfCoachFrame._point[2] == TradeSkillFrame")      # beside the window
    # clear of the profession tabs down its right side (2026-12-20, the owner: "can we make the panel sit further away
    # from the skill tabs?"): 50 at least, past any of the window's own frames that stick out
    assert L.eval("GoldfangProfCoachFrame._point[4]") >= 50
    ns.ProfCoachClick()
    assert L.eval("MOCK.selected") == 3
    # the bags change as you craft: the counts follow
    L.execute("MOCK.counts[2672] = 5; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert p.subText == "mats for all 5"
    # closing the window hides it
    L.execute("TradeSkillFrame:Hide(); MOCK.fire('TRADE_SKILL_CLOSE')")
    assert not p.IsShown(p)


def test_the_panel_shows_the_rank_due_and_works_from_the_windows_colors_without_a_plan():
    L, ns = boot(plan="plan = {")                      # no plans at all
    L.execute("""MOCK.trade = { name = 'First Aid', rank = 52, max = 75, list = {
        { name = 'Linen Bandage', kind = 'medium', item = 1251, avail = 7 }, { name = 'Heavy Linen Bandage', kind = 'optimal', item = 2581, avail = 0 } } }
      TradeSkillFrame:Show(); MOCK.fire('TRADE_SKILL_SHOW')""")
    ns.NearestService = L.eval("function() return { area = 1637, x = 1, y = 1, who = 'Arnok' }, 40 end")
    ns.ProfCoachRefresh()
    p = L.eval("GoldfangProfCoachFrame")
    assert p.nextText == "Next: Linen Bandage" and "yellow" in p.subText and "mats for 7" in p.subText
    assert p.trainText.startswith("Train Journeyman now: Arnok")
    ns.ProfCoachClick()
    assert L.eval("MOCK.selected") == 1
    # nothing to make and no rank due: hidden
    L.execute("MOCK.trade = { name = 'First Aid', rank = 20, max = 75, list = {} }; MOCK.fire('TRADE_SKILL_UPDATE')")
    assert not p.IsShown(p)


def test_the_guide_box_says_train_here_and_keep_the_meat():
    from tests.test_next_box import titles
    from tests.test_next_box_step2 import KINDS, boot as box_boot, draw
    L, ns = box_boot()
    ns.ProfTrainHere = L.eval("""function() return { text = 'Cooking: train Journeyman here', prof = 'Cooking', tip = { 'x' },
      onClick = function() MOCK.trainClick = true end } end""")
    draw(L, ns, KINDS[8][1])
    assert "Cooking: train Journeyman here" in titles(L, ns)
    order = list(ns.NextContextOrder.values())
    assert order.index("restock") < order.index("proftrain") < order.index("bags") and order.index("gather") < order.index("keep")


def test_train_here_and_keep_here_from_the_real_data():
    L, ns = boot(setup="""
      GetProfessions = function() return 2 end
      GetProfessionInfo = function(i) return 'Cooking', 133971, 60, 75, 0, 0, 185 end""")
    ns.MyProfessions = L.eval("function() return { { name = 'Cooking', rank = 60, max = 75 } } end")
    ns.NearestService = L.eval("function(kind, straight) MOCK.straight = straight; return { area = 1637, x = 1, y = 1, who = 'Zamja' }, 25 end")
    row = ns.ProfTrainHere()
    assert row.text == "Cooking: train Journeyman here" and L.eval("MOCK.straight") is True
    L.execute("MOCK.gametime = MOCK.gametime + 10")
    ns.NearestService = L.eval("function() return { area = 1637, x = 1, y = 1, who = 'Zamja' }, 400 end")
    assert ns.ProfTrainHere() is None                                       # not here: nothing
    # the meat the cooking plan keeps, in the zone you're in, while you're short of it
    ns.MyArea = L.eval("function() return 17 end")
    k = ns.ProfKeepHere()
    assert k.text == "As you go: keep Stringy Wolf Meat (Cooking)" and "Prairie Wolf" in k.tip[2]
    L.execute("MOCK.gametime = MOCK.gametime + 10; MOCK.counts[2672] = 30")
    assert ns.ProfKeepHere() is None                                        # you have the 30 the climb uses
    L.execute("MOCK.gametime = MOCK.gametime + 10; MOCK.counts[2672] = 0")
    ns.MyArea = L.eval("function() return 14 end")
    assert ns.ProfKeepHere() is None                                        # no wolves here


def test_data_without_the_new_fields_still_works():
    # a plan from an older companion: no Cooking, no own, no drop, no keep, no altStock, no training how
    from tests.test_health import NEXT
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP + COACH)
    L.execute("MOCK.money = 10000000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    rows = crafting_rows(L)
    assert rows[0]["header"].startswith("Blacksmithing") and rows[1]["header"] == "Next: 112 to 125"
    ns.MyArea = L.eval("function() return 17 end")
    assert ns.ProfKeepHere() is None
    L.execute("MOCK.trade.name = 'Blacksmithing'; MOCK.trade.rank = 112; TradeSkillFrame:Show(); MOCK.fire('TRADE_SKILL_SHOW')")
    assert L.eval("GoldfangProfCoachFrame").nextText.startswith("Next: ")


def test_stock_the_climb_leaves_is_named_to_sell_in_the_panel_and_the_crafting_page():
    # 2026-12-08, the owner: "now I have the meat but no use for it?" The plan's `unused`: what you hold that the climb
    # doesn't use, with what it sells for; the panel's last line (no rank due here) and Details > Crafting
    plan = COOK_PLAN.replace("keep = {", 'unused = { { item = 2672, qty = 20, ah = 96, vendor = 4 } },\n    keep = {', 1)
    plan = plan.replace('training = { { cap = 225, fee = 10000, level = 0, how = "book", item = 16072, itemName = "Expert Cookbook", skill = 125 } },', "training = {},", 1)
    L, ns = boot(plan)
    L.execute("""MOCK.counts[2672] = 12; MOCK.counts[2678] = 5
      MOCK.trade.list = { { name = 'Spiced Wolf Meat', kind = 'optimal', item = 2680, avail = 5 } }
      TradeSkillFrame:Show(); MOCK.fire('TRADE_SKILL_SHOW')""")
    p = L.eval("GoldfangProfCoachFrame")
    # (12 in the bags now, not 20; the plan's next step still uses 5 of them)
    assert p.IsShown(p) and p.sellText == "Sell 7 Stringy Wolf Meat on the AH: ~96c each"
    rows = crafting_rows(L)
    sell = next(r for r in rows if "Not needed for the climb" in (r.get("title") or ""))
    assert sell["sub"] == "Stringy Wolf Meat x7" and "worth more sold" in sell["tip"]
    # none left in the bags: nothing to say
    L.execute("MOCK.counts[2672] = 0; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert p.sellText is None


def test_a_rank_that_is_a_book_names_its_vendor_and_never_sends_you_to_the_trainer():
    # 2026-12-08, the owner at Kah Mistrunner for Expert Fishing: "he cant train it"; at "Get Expert now: the Expert
    # Cookbook, from a vendor": "what vendor?". The vendors ship as services "Book<item>" (the Classic vendor table)
    L, ns = boot(setup="""
      GetProfessions = function() return nil, nil, nil, 3 end
      GetProfessionInfo = function(i) return 'Fishing', 136245, 150, 150, 0, 0, 356 end
      MOCK.level = 24""")
    L.execute("""local ns = ...; ns.qdb.svc = ns.qdb.svc or {}
      ns.qdb.svc.Book16083 = '2626@AH@Old Man Heming@33:27.42,77.16'
      ns.qdb.svc.Book16072 = '12033@H@Wulan@405:26.17,69.65#3955@A@Shandrina@331:49.48,67.09'
      ns.ServicePlacesReset()""", ns)
    ns.ZoneName = L.eval("function(a) return ({ [33] = 'Stranglethorn Vale', [405] = 'Desolace' })[a] end")
    # Booty Bay is on the other continent: named, no arrow
    ns.NearestService = L.eval("function(kind) MOCK.asked = kind; return nil end")
    fish = ns.ProfessionTrainerLine(L.eval("{ name = 'Fishing', rank = 150, max = 150 }"))
    assert fish.text == "Get Expert now: the book \"Expert Fishing - The Bass and You\", from Old Man Heming, Stranglethorn Vale"
    assert "not the trainer" in fish.tip and fish.onClick is None
    # the Professions page's Fishing row: never the arrow to a fishing trainer
    ns.Near = L.eval("function(what) MOCK.near = what end")
    row = next(r for r in ns.ProfessionItems().values() if (r.title or "").startswith("Fishing"))
    assert row.onClick is None and L.eval("MOCK.near") is None
    # Cooking's book on your continent: your side's vendor (Wulan, not the Alliance's Shandrina), and the arrow
    ns.NearestService = L.eval("function(kind) if kind == 'Book16072' then return { area = 405, x = 26.17, y = 69.65, who = 'Wulan' }, 900 end end")
    ns.ArrowOverride = L.eval("function(t, who) MOCK.arrowTo = who end")
    cook = ns.ProfessionTrainerLine(L.eval("{ name = 'Cooking', rank = 150, max = 150 }"))
    assert cook.text == "Get Expert now: the book \"Expert Cookbook\", from Wulan, Desolace" and "Click: the arrow to Wulan." in cook.tip
    cook.onClick()
    assert L.eval("MOCK.arrowTo") == "Wulan"
    assert "from Wulan, Desolace" in ns.ProfessionLine() or "Cooking" not in ns.ProfessionLine()


def test_train_here_looks_again_only_once_a_trainer_could_be_in_reach():
    # (2026-12-09, the owner's saved state: three professions due, every trainer of each searched every 2 s, ~17% of the
    # Next box's redraw): with the nearest 400 yards off, no look till you've walked 340 yards or 30 s have passed
    L, ns = boot(setup="""
      GetProfessions = function() return 2 end
      GetProfessionInfo = function(i) return 'Cooking', 133971, 60, 75, 0, 0, 185 end""")
    ns.MyProfessions = L.eval("function() return { { name = 'Cooking', rank = 60, max = 75 } } end")
    L.execute("MOCK.pw = { 1, 1000, 1000 }; MOCK.looks = 0")
    ns.PlayerWorld = L.eval("function() return MOCK.pw[1], MOCK.pw[2], MOCK.pw[3] end")
    ns.NearestService = L.eval("""function() MOCK.looks = MOCK.looks + 1
      local d = math.sqrt((MOCK.pw[2] - 1400) ^ 2 + (MOCK.pw[3] - 1000) ^ 2)
      return { area = 1637, x = 1, y = 1, who = 'Zamja' }, d end""")
    assert ns.ProfTrainHere() is None and L.eval("MOCK.looks") == 1
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.pw = { 1, 1200, 1000 }")   # 200 yards on: can't be in reach yet
    assert ns.ProfTrainHere() is None and L.eval("MOCK.looks") == 1
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.pw = { 1, 1350, 1000 }")   # 350 yards on: looked at again, here
    row = ns.ProfTrainHere()
    assert L.eval("MOCK.looks") == 2 and row.text == "Cooking: train Journeyman here"


def test_a_rank_goes_to_a_trainer_who_teaches_it_not_the_nearest_of_the_profession():
    """2026-12-14, the owner sent to Karn Stonehoof in Thunder Bluff for Expert Blacksmithing: "Karn doesn't teach
    expert". The trainers that teach a rank ship as services "<profession> <rank>" (the Classic trainer table)"""
    L, ns = boot(setup="""
      GetProfessions = function() return 1 end
      GetProfessionInfo = function(i) return 'Blacksmithing', 136241, 125, 150, 0, 0, 164 end
      MOCK.level = 24""")
    L.execute("""local ns = ...; ns.qdb.svc = ns.qdb.svc or {}
      ns.qdb.svc.Blacksmithing = '2998@H@Karn Stonehoof@1638:39.4,55.1#3355@H@Saru Steelfury@1637:82.3,23'
      ns.qdb.svc['Blacksmithing Expert'] = '3355@H@Saru Steelfury@1637:82.3,23'
      ns.ServicePlacesReset()""", ns)
    assert ns.RankTrainerKind("Blacksmithing", "Expert") == "Blacksmithing Expert"
    assert ns.RankTrainerKind("Blacksmithing", "Artisan") == "Blacksmithing"        # (no list: every trainer)
    ns.ZoneName = L.eval("function(a) return ({ [1637] = 'Orgrimmar', [1638] = 'Thunder Bluff' })[a] end")
    ns.NearestService = L.eval("""function(kind) MOCK.asked = kind
      if kind == 'Blacksmithing Expert' then return { area = 1637, x = 82.3, y = 23, who = 'Saru Steelfury' }, 4000 end
      return { area = 1638, x = 39.4, y = 55.1, who = 'Karn Stonehoof' }, 30 end""")
    line = ns.ProfessionTrainerLine(L.eval("{ name = 'Blacksmithing', rank = 125, max = 150 }"))
    assert line.text == "Train Expert now: Saru Steelfury, Orgrimmar"
    ns.ArrowOverride = L.eval("function(t, who) MOCK.arrowTo = who end")
    line.onClick()
    assert L.eval("MOCK.arrowTo") == "Saru Steelfury"
    # beside Karn: no "train Expert here"
    assert ns.ProfTrainHere() is None and L.eval("MOCK.asked") == "Blacksmithing Expert"
    # /gf near blacksmithing, with Expert due: Saru
    L.execute("MOCK.arrowTo = nil")
    ns.Near("blacksmithing")
    assert L.eval("MOCK.asked") == "Blacksmithing Expert"


COMPARE_PLAN = """plan = { profCompare = { at = 1, rows = {
    { prof = "Alchemy", net = 150000, capital = 870000, usual = 440000, train = 70000, recipes = 1200, crafts = 336, steps = 13, to = 300,
      mats = { { item = 3820, name = "Stranglekelp", qty = 51 } },
      earn = { { item = 12360, name = "Arcanite Bar", profit = 200000, per_week = 3.5, weekly = 700000, cooldown = 172800 } } },
    { prof = "Tailoring", net = 1600000, capital = 5600000, usual = 3000000, train = 160000, recipes = 30000, crafts = 400, steps = 20, to = 300,
      mats = {}, earn = {} } } },
  profPlans = { ["Tarn Ember"] = {
  Blacksmithing = { from = 140, capNow = 225, to = 160, training = { { recipe = "Gauntlets", fee = 200, buy = { item = 40, name = "Plans: Gauntlets", where = "vendor" } } },
    milestones = { { skill = 150, capital = 600, net = 300, crafts = {},
      steps = { { item = 2853, spell = 2663, n = 10, from = 140, to = 150, ah = 0, vendor = 20, made = 1, learn = 200,
                  buy = { item = 40, name = "Plans: Gauntlets", where = "vendor" }, reagents = { { item = 2840, qty = 3 } } } },
      mats = { { item = 2840, qty = 30, price = 18 } } } } } } },"""


def test_a_bought_recipe_says_where_to_buy_it_and_every_profession_can_be_compared():
    L, ns = boot(COMPARE_PLAN)
    ns.craftFocus = "Blacksmithing"
    rows = crafting_rows(L)
    make = next(r for r in rows if "Make Copper Bracers" in (r.get("title") or ""))
    # (its plans are a step of their own, before it: 2026-12-26)
    buy = next(r for r in rows if (r.get("title") or "").endswith("Buy Plans: Gauntlets"))
    assert buy["sub"] == "2s 00c from a vendor, then use it to learn Copper Bracers" and rows.index(buy) < rows.index(make)
    assert "Buy Plans: Gauntlets from a vendor first (2s 00c), then learn it." in make["tip"]
    learn = next(r for r in rows if (r.get("title") or "") == "1 recipe to learn on the way")
    assert "bought as recipe items" in learn["sub"] and "Plans: Gauntlets, from a vendor: 2s 00c" in learn["tip"]
    # the comparison: folded after your own climbs, one click opens it
    fold = next(r for r in rows if r.get("title") == "Compare every profession")
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    items = L.execute("return GoldfangCurrentItems()")
    for r in items.values():
        if r.title == "Compare every profession":
            r.onClick()
    rows = crafting_rows(L)
    alch = next(r for r in rows if r.get("title") == "Alchemy")
    assert "best earner at the top: Arcanite Bar" in alch["sub"] and "(one every 2 days)" in alch["tip"]
    assert "Buying every mat and selling everything you make to a vendor: about 44g" in alch["tip"]
    assert any((r.get("text") or "").startswith("The figure on the right") for r in rows)
    assert fold


def test_a_character_without_a_crafting_profession_sees_the_comparison_open():
    plan = COMPARE_PLAN.replace('profPlans = { ["Tarn Ember"] = {', 'profPlans = { ["Someone Else"] = {', 1)
    L, ns = boot(plan)
    rows = crafting_rows(L)
    assert any(r.get("title") == "Alchemy" for r in rows) and any(r.get("title") == "Tailoring" for r in rows)
    assert not any(r.get("title") == "Compare every profession" for r in rows)


def test_the_panel_on_its_own_follows_your_bags():
    L, ns = boot()
    ns.ProfCoachOpen("Cooking")                      # (from the guide box's row, no profession window)
    L.execute("local ns = ...; MOCK.drawn = 0; ns.ProfCoachRefresh = function() MOCK.drawn = MOCK.drawn + 1 end", ns)
    L.execute("MOCK.fire('BAG_UPDATE_DELAYED')")
    assert L.eval("MOCK.drawn") == 1


def test_meat_you_can_buy_says_so_and_a_click_puts_it_on_the_buy_tab():
    """in a city with Cooking to level, "Keep as you go" left you waiting for wolves with 5,059 of the meat listed"""
    L, ns = boot()
    ns.craftFocus = "Cooking"
    L.eval("""function(ns) for _, by in pairs(ns.data.plan.profPlans) do for _, m in ipairs(by.Cooking.milestones) do
      for _, x in ipairs(m.mats) do if x.drop then x.price = 365 end end end end end""")(ns)
    steps = steps_of(crafting_rows(L))
    row = steps["Buy on the AH, or keep as you go"]
    assert row["sub"] == "Stringy Wolf Meat x5" and strip(row["note"]).startswith("About 18")
    row["onClick"](row)
    steps = steps_of(crafting_rows(L))
    assert not any("keep as you go" in t.lower() for t in steps)
    buy = steps["Check prices, then buy on the AH"]
    assert "Stringy Wolf Meat x5" in buy["sub"]
    buy["onClick"](buy)                                      # off again: back to both ways
    assert "Buy on the AH, or keep as you go" in steps_of(crafting_rows(L))
    L.eval("""function(ns) for _, by in pairs(ns.data.plan.profPlans) do for _, m in ipairs(by.Cooking.milestones) do
      for _, x in ipairs(m.mats) do if x.drop then x.price = nil end end end end end""")(ns)
    assert "Keep as you go" in steps_of(crafting_rows(L))      # none on the AH: only from the mobs
