"""Who teaches a recipe (Trainers.lua, TrainerData.lua) and the arrow to them. 2026-12-26, the owner, a blacksmith of 175
in Thunder Bluff beside Karn Stonehoof, a Journeyman, with "Learn it" for Solid Sharpening Stone: "how do I learn it?",
then "arrow points to the AH and not the trainer too but yes it should route me to org and the trainer"."""
from pathlib import Path

import pytest

from tests.test_guide import _travel_boot, DB
from tests.test_health import strip
from tests.test_prof_box import rows
from tools import trainer_lists

ADDON = Path(__file__).resolve().parent.parent / "addon"
SHARP, FLUX = 9918, 9916                 # (Solid Sharpening Stone: set 18, three Expert or Artisan trainers)

BOOT = """function(ns)
  ns.data.names[7964] = "Solid Sharpening Stone"; ns.data.names[7912] = "Solid Stone"; ns.data.names[7965] = "Solid Weightstone"
  local z = { [1638] = "Thunder Bluff", [1637] = "Orgrimmar", [33] = "Stranglethorn Vale" }
  local was = ns.ZoneName
  ns.ZoneName = function(a) return z[a] or was(a) end
  ns.qdb.maps[1638], ns.qdb.maps[1637] = 1441, 1413      -- (each city on the map of the place it stands in for)
  ns.qdb.svc.Blacksmithing = "2998@H@Karn Stonehoof@1638:46,50.5#3355@H@Saru Steelfury@1637:82.3,23#4258@A@Bengus Deepforge@1638:46,50.4"
  ns.qdb.svc.ah = "8674@H@Auctioneer Stampi@1638:46,51#8673@H@Auctioneer Thathung@1637:82,24"
  ns.qdb.svc.bank = "8356@H@Chesmu@1638:46,49"
  ns.ServicePlacesReset()
  ns.LiveProfessions = function() return { Blacksmithing = { rank = 175, max = 225 } } end
  ns.data.plan = ns.data.plan or {}
  MOCK.step = { item = 7964, spell = %d, n = 8, from = 175, to = 180, made = 1, learn = 120, req = %d, reagents = { { item = 7912, qty = 1 } } }
  ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 175, milestones = { { skill = 180, net = 0,
    steps = { MOCK.step }, mats = { { item = 7912, qty = 8, price = 30 } } } } } } }
end"""


def boot(spell=SHARP, req=175, far=6000, monkeypatch=None):
    L, ns = _travel_boot("z400 a100 c100 t100", DB["quests"], {"flight": [10, 11]})
    L.execute(f"""C_Map.GetWorldPosFromMapPos = function(map, v)
        if map == 1411 or map == 1420 or map == 1434 then return 2, {{ x = 0, y = 0 }} end
        return 1, {{ x = (1 - v.y) * 1000 + (map == 1413 and {far} or 0), y = (1 - v.x) * 1000 }} end
      MOCK.px, MOCK.py = 0.457, 0.507; MOCK.money = 1000000; GoldfangDB.settings.craftShare = 1; GoldfangDB.settings.learn = false""")
    L.eval(BOOT % (spell, req))(ns)
    ns.BoxProfsAgain()
    L.execute("GoldfangDB.settings.trackerCollapsed = false")
    return L, ns


def know(L):
    for npc in (10, 11):
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    L.execute("UnitGUID = function() return nil end")


def arrow(L, ns):
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 60")
    ns.ShowProfTab("Blacksmithing")
    ns.PointArrow()
    t, label = ns.ArrowNow()
    return label, t and t.who


def test_the_data_is_the_recipe_tables_own():
    want = trainer_lists.render(trainer_lists.tables())
    assert (ADDON / "Goldfang" / "TrainerData.lua").read_text(encoding="utf-8") == want, "run python tools/trainer_lists.py"


def test_every_profession_that_crafts_has_recipes_with_their_trainers():
    from wowgold import skillup as SK
    recipes = SK.recipes(trainer_lists.tables())
    seen = {SK.SKILL_LINES[recipes[s]["skill_line"]] for _, spells in trainer_lists.lists(trainer_lists.tables()).values() for s in spells}
    assert {"Alchemy", "Blacksmithing", "Cooking", "Enchanting", "Engineering", "First Aid", "Leatherworking", "Mining", "Tailoring"} <= seen


def test_the_one_who_teaches_the_recipe_is_named_not_the_nearest_of_the_profession():
    L, ns = boot()
    assert ns.NearestService("Blacksmithing", True)[0].who == "Karn Stonehoof"
    short, long = ns.LearnHow(L.eval("MOCK.step"), "Blacksmithing")
    assert strip(short) == "Learn it from Saru Steelfury in Orgrimmar (1s 20c) · "
    assert strip(long) == "Learn the recipe from Saru Steelfury in Orgrimmar 82.3, 23.0 first (1s 20c)."
    # the panel beside the profession's window says it too
    assert "learn it from Saru Steelfury in Orgrimmar first" in strip(ns.ProfCoachAdvice("Blacksmithing", 175, 225).sub)


def test_a_recipe_nobodys_known_to_teach_says_the_rank_and_sends_you_to_no_one():
    L, ns = boot(spell=999999, req=210)
    short, long = ns.LearnHow(L.eval("MOCK.step"), "Blacksmithing")
    assert strip(short) == "Learn it from a Blacksmithing trainer of Expert rank or higher (1s 20c) · "
    L.execute("MOCK.step.req = 175")
    assert arrow(L, ns) == ("Auction house", "Auctioneer Stampi")               # (no one guessed: on to the mats)
    assert any("Learn Solid Sharpening Stone" in r for r in rows(L))


def test_in_thunder_bluff_the_arrow_leads_to_the_trainer_in_orgrimmar_and_moves_on_once_its_learned():
    L, ns = boot()
    # on foot, no flight path known: to him
    assert arrow(L, ns) == ("Saru Steelfury", "Saru Steelfury")
    titles = [strip(r.title) for r in ns.profSteps.values() if r.title]
    assert titles[:3] == ["1. Learn Solid Sharpening Stone", "2. Check prices, then buy on the AH", "3. Make Solid Sharpening Stone until 180 (about 8)"]
    first = next(r for r in ns.profSteps.values() if r.title)
    assert strip(first.sub) == "Saru Steelfury, Orgrimmar 82.3, 23.0 · 1s 20c"
    assert "Orgrimmar has an auction house and a bank" in first.tip
    # (said once: the craft's own line has no "Learn it" then)
    assert not any("Learn it" in strip(r.sub or "") for r in ns.profSteps.values())
    # a flight known: that first, named with who it's for, in the box as well
    know(L)
    label, who = arrow(L, ns)
    assert label.startswith("Fly to ") and who == "Cliffwatcher Longhorn"
    assert ns.TabLeg()[0].st.k == "fly"
    lines = [strip(x) for x in L.execute("""local t = {}
      for _, b in ipairs(MOCK.frames) do if b._parent == GoldfangTracker.body and b._shown and b.body then t[#t + 1] = b.body:GetText() or "" end end
      return t""").values()]
    assert any(x.startswith(label) and "Saru Steelfury, Orgrimmar" in x for x in lines), lines
    assert L.eval("GoldfangTargetButton:IsShown()") and "Cliffwatcher Longhorn" in L.eval("GoldfangTargetButton.label")
    # learned: on to the mats, at the nearest auction house
    # (by the game's word as you learn it, no profession window open: at once)
    L.execute("MOCK.fire('NEW_RECIPE_LEARNED', 9918)")
    t, label = ns.ArrowNow()
    assert (label, t.who) == ("Auction house", "Auctioneer Stampi")
    assert not any("Learn" in strip(r.title or "") for r in ns.profSteps.values())


def test_a_trainer_in_a_town_with_no_auction_house_comes_after_the_buying():
    L, ns = boot()
    L.execute("""local ns = ...
      ns.qdb.maps[33] = 1413; ns.qdb.zoneLevel = nil
      ns.qdb.svc.Blacksmithing = "2836@AH@Brikk Keencraft@33:29,75"; ns.ServicePlacesReset()""", ns)
    assert arrow(L, ns) == ("Auction house", "Auctioneer Stampi")
    titles = [strip(r.title) for r in ns.profSteps.values() if r.title]
    assert titles[:2] == ["1. Check prices, then buy on the AH", "2. Learn Solid Sharpening Stone"]
    L.execute("MOCK.counts[7912] = 8; MOCK.fire('BAG_UPDATE_DELAYED')")         # (bought: to him)
    assert arrow(L, ns) == ("Brikk Keencraft", "Brikk Keencraft")


def test_a_recipe_bought_from_a_vendor_or_the_ah_sends_the_arrow_there():
    L, ns = boot()
    L.execute("MOCK.step.buy = { item = 7995, name = 'Plans: Solid Sharpening Stone', where = 'ah' }")
    assert arrow(L, ns) == ("Auction house", "Auctioneer Stampi")
    assert strip(next(r for r in ns.profSteps.values() if r.title).title) == "1. Buy Plans: Solid Sharpening Stone"
    L.execute("""MOCK.step.buy = { item = 7995, name = 'Plans: Solid Sharpening Stone', where = 'vendor', places = { { map = 1413, x = 82, y = 23, lvl = 10 } } }
      GoldfangDB.craftLock, GoldfangDB.craftBatch = nil, nil; MOCK.fire('BAG_UPDATE_DELAYED')""")
    label, who = arrow(L, ns)
    assert who == "The vendor with Plans: Solid Sharpening Stone"
    # (bought: use it, and on)
    L.execute("MOCK.counts[7995] = 1; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert arrow(L, ns) == ("Auction house", "Auctioneer Stampi")
    assert strip(next(r for r in ns.profSteps.values() if r.title).sub) == "It's in your bags: use Plans: Solid Sharpening Stone"


def test_the_trip_keeps_its_own_travel_choice_beside_the_leveling_routes():
    L, ns = boot()
    know(L)
    arrow(L, ns)
    L.execute("GoldfangDB.settings.boxTab = 'level'")
    ns.GuideInvalidate()
    before = ns.GuideSteps(3)[1].title
    arrow(L, ns)
    L.execute("GoldfangDB.settings.boxTab = 'level'")
    assert ns.GuideSteps(3)[1].title == before and ns.TabLeg() is None


# (2026-12-26, the owner at 185 with "Buy Plans: Massive Iron Axe (44s 00c)" and the arrow on an auctioneer: "where do I
# learn this plan?". On a recipe its vendors always have since that evening: Massive Iron Axe's have one at a time)
BAT = """function(ns)
  ns.data.names[12224] = "Crispy Bat Wing"; ns.data.names[12223] = "Meaty Bat Wing"
  ns.LiveProfessions = function() return { Cooking = { rank = 20, max = 75 } } end
  local info = C_Map.GetMapInfo
  C_Map.GetMapInfo = function(m) if m == 1420 then return { name = "Tirisfal Glades", mapID = m } end return info(m) end
  ns.qdb.maps[85] = 1420
  ns.qdb.svc.general = "1000@A@Corporal Bluth@85:38,3#2118@H@Abigail Shiel@85:61,52.4"
  ns.ServicePlacesReset()
  MOCK.step.item, MOCK.step.spell, MOCK.step.n, MOCK.step.from, MOCK.step.to = 12224, 15935, 12, 20, 30
  MOCK.step.learn, MOCK.step.req, MOCK.step.reagents = 20, 1, { { item = 12223, qty = 1 } }
  MOCK.step.buy = { item = 12226, where = "vendor", open = true, name = "Recipe: Crispy Bat Wing",
    places = { { map = 1420, x = 38, y = 3, lvl = 1 }, { map = 1420, x = 61, y = 52.4, lvl = 1 } } }
  local all = ns.data.plan.profPlans[ns.PlayerName()]
  all.Cooking = all.Blacksmithing; all.Blacksmithing = nil
  all.Cooking.from = 20
  local m = all.Cooking.milestones[1]
  m.skill, m.mats = 30, { { item = 12223, qty = 12, price = 30 } }
end"""


def arrow_to(L, ns, prof):
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 60")
    ns.ShowProfTab(prof)
    ns.PointArrow()
    t, label = ns.ArrowNow()
    return label, t and t.who


def fresh(L, ns, lua):
    L.eval(lua)(ns)
    ns.BoxProfsAgain()
    L.execute("GoldfangDB.craftLock, GoldfangDB.craftBatch = nil, nil; MOCK.level = 34; UnitLevel = function() return 34 end")


def test_a_vendors_recipe_says_who_sells_it_and_where_and_the_arrow_goes_there_first_over_the_sea():
    L, ns = boot()
    fresh(L, ns, BAT)
    label, _ = arrow_to(L, ns, "Cooking")
    first = next(r for r in ns.profSteps.values() if r.title)
    assert strip(first.title) == "1. Buy Recipe: Crispy Bat Wing"
    # (the line itself, not its hover: and not the Alliance's, first on the list)
    assert strip(first.sub) == "20c from Abigail Shiel, Tirisfal Glades 61.0, 52.4, then use it to learn Crispy Bat Wing"
    assert "Get it before the mats" in first.tip and "only one" not in first.tip
    assert label != "Auction house"
    t = first.at
    assert t.who == "Abigail Shiel" and (t.map, t.area) == (1420, 85)
    short, _ = ns.LearnHow(L.eval("MOCK.step"), "Cooking")
    assert strip(short).startswith("Buy Recipe: Crispy Bat Wing from Abigail Shiel, Tirisfal Glades ")
    # (across the sea from Thunder Bluff: the zeppelin that starts the trip)
    assert ns.TabLeg()[0].st.k in ("boat", "fly"), label
    # the companion's own word for who it is, when the quest data has nobody there
    L.execute("for _, p in ipairs(MOCK.step.buy.places) do p.x = p.x + 5; p.who = 'Abigail Shiel' end")
    assert ns.RecipeFrom(L.eval("MOCK.step.buy")).startswith("from Abigail Shiel, ")
    # in the bank: said so, and there (2026-12-26, Recipe: Mithril Head Trout in the owner's)
    L.execute("BANKED = C_Item.GetItemCount; C_Item.GetItemCount = function(i, bank) if i == 12226 then return bank and 1 or 0 end return BANKED(i, bank) end")
    assert arrow_to(L, ns, "Cooking")[0] == "Bank"
    first = next(r for r in ns.profSteps.values() if r.title)
    assert strip(first.title) == "1. Learn Crispy Bat Wing"
    assert strip(first.sub) == "It's in your bank: take out and use Recipe: Crispy Bat Wing"
    assert strip(ns.LearnHow(L.eval("MOCK.step"), "Cooking")[0]).startswith("Learn it: it's in your bank")
    # in your bags: use it, then the mats
    L.execute("C_Item.GetItemCount = BANKED; MOCK.counts[12226] = 1; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert arrow_to(L, ns, "Cooking") == ("Auction house", "Auctioneer Stampi")
    assert strip(ns.LearnHow(L.eval("MOCK.step"), "Cooking")[0]).startswith("Learn it: it's in your bags")


# (2026-12-26, the owner on the same step, Plans: Massive Iron Axe, one at a time at both its vendors: "I don think the
# guide should route to rare plans")
AXE = """function(ns)
  ns.data.names[3855] = "Massive Iron Axe"; ns.data.names[3575] = "Iron Bar"
  ns.data.items[3575] = { p = 300, fl = 200, dp = 5, s = 50 }
  ns.LiveProfessions = function() return { Blacksmithing = { rank = 185, max = 225 } } end
  local info = C_Map.GetMapInfo
  C_Map.GetMapInfo = function(m) if m == 1434 then return { name = "Stranglethorn Vale", mapID = m } end return info(m) end
  ns.qdb.maps[33] = 1434
  RARE = { item = 3855, spell = 3498, n = 2, from = 185, to = 187, made = 1, learn = 4400, req = 160,
    reagents = { { item = 3575, qty = 14 } }, buy = { item = 12164, where = "vendor", name = "Plans: Massive Iron Axe",
      places = { { map = 1434, x = 32.4, y = 27.9, lvl = 30, who = "Vharr" } } } }
  MOCK.step.from, MOCK.step.to, MOCK.step.n = 185, 190, 6
  local pl = ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing
  pl.from, pl.milestones[1].skill = 185, 190
end"""


def _kept(L, ns, extra=""):
    """a stretch set by the companion's plan of before, with the axe in it"""
    L.execute(f"""local ns = ...
      local key = ns.CharKey()
      GoldfangDB.craftBatch = nil
      GoldfangDB.craftLock = {{ [key] = {{ Blacksmithing = {{ from = 185, skill = 200, t = time(), m = {{ skill = 200, net = 0,
        steps = {{ RARE }}, mats = {{ {{ item = 3575, qty = 28, price = 300 }} }} }} }} }} }}
      {extra}""", ns)
    pl = L.eval("function(ns) return ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing end")(ns)
    return [x.step.item for x in ns.ProfNext(ns.PlayerName(), "Blacksmithing", pl).steps.values()]


def test_a_kept_stretch_lets_go_of_a_rare_recipe_you_dont_have():
    L, ns = boot()
    fresh(L, ns, AXE)
    assert _kept(L, ns) == [7964]                                           # (today's plan's, not the axe)
    assert _kept(L, ns, "RARE.buy.where = 'ah'; RARE.buy.places = nil") == [7964]
    assert _kept(L, ns, "RARE.buy.open = true") == [3855]                                # (the AH has plenty: kept)
    assert _kept(L, ns, "RARE.buy.where = 'vendor'; RARE.buy.open = true") == [3855]     # (always there: kept)
    assert _kept(L, ns, "RARE.buy.open = nil; MOCK.counts[12164] = 1") == [3855]         # (you hold its plans)
    assert _kept(L, ns, "MOCK.counts[12164] = nil; GoldfangDB.known = { [ns.CharKey()] = { [3498] = true } }") == [3855]
    # nothing said about how it's learned (Goldthorn Tea, taught inside Razorfen Downs)
    assert _kept(L, ns, "GoldfangDB.known[ns.CharKey()] = { [1] = true }; RARE.buy, RARE.learn = nil, 0") == [7964]
    assert _kept(L, ns, "RARE.learn = 100") == [3855]                       # (a trainer's)


def test_where_the_climb_stops_the_recipe_that_would_carry_it_on_is_named_and_is_no_step():
    L, ns = boot()
    fresh(L, ns, AXE)
    L.execute("""local ns = ...
      CARRY = { item = 12164, where = "vendor", name = "Plans: Massive Iron Axe", makes = "Massive Iron Axe", fee = 4400, to = 200,
        places = RARE.buy.places }
      local pl = ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing
      pl.milestones, pl.to, pl.stop, pl.carry = {}, 185, "no recipe you can be sure to get gives skill-ups at 185", CARRY""", ns)
    say = L.eval("function(ns) return ns.ClimbStop(ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing) end")
    head = "Stops at 185: no recipe you can be sure to get gives points past it. "
    assert strip(say(ns)) == (head + "Plans: Massive Iron Axe would take you to 200. You can buy it from Vharr, Stranglethorn "
                              "Vale 32.4, 27.9 for 44s 00c, but only a few are sold at a time.")
    ns.BoxProfsAgain()
    label, _ = arrow_to(L, ns, "Blacksmithing")
    assert label not in ("Vharr", "Auction house")
    assert not [r for r in (ns.profSteps or L.table()).values() if r.title and "Massive Iron Axe" in r.title]
    shown = L.eval("""(function() local t = {}; for _, b in ipairs(MOCK.frames) do
      if b.title and b.body and b.top and b:IsShown() then t[#t + 1] = b.title:GetText() or "" end end return table.concat(t, "\\n") end)()""")
    assert "Plans: Massive Iron Axe would take you to 200" in strip(shown)
    L.execute("CARRY.where, CARRY.places = 'ah', nil")
    assert strip(say(ns)).endswith("It drops from mobs, so you'd have to find one or buy it on the AH when someone lists it (about 44s 00c).")
    L.execute("CARRY.where, CARRY.name, CARRY.who = 'inside', nil, 'Henry Stern'")
    assert strip(say(ns)) == head + "The recipe for Massive Iron Axe would take you to 200. Henry Stern teaches it, inside a dungeon."
    L.execute("local ns = ...; ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing.carry = nil", ns)
    assert strip(say(ns)) == "Stops at 185: no recipe you can be sure to get gives skill-ups at 185."
