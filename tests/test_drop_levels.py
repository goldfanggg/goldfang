"""A quest item's droppers by level (2026-12-13 in game, the owner's level 29 warrior in the Shimmering Flats, sent for
Hardened Shells to Sparkleshell Borers of 32-33 among level 35 basilisks: "they're clearly too high level for me and the
mobs in the area are too high").

* What drops a quest's items counts for its fight level whatever its reaction: a neutral beast is marked no faction's
  enemy, as a friendly NPC is, and every dropper of Hardened Shells was passed over (GuideRoute.lua's fightLevel).
* The step goes to droppers at your level or under first, then DROP_OVER over, then any (GuideText.lua's GuideWhere):
  the Sparkleshell Tortoises of 30-31 drop the same shells away from the basilisks."""
from tests.test_guide import boot_with_steps
from tests.test_quests import DB

NPCS = {**DB["npcs"],
        40: {"name": "Shell Tortoise", "min": 30, "max": 31, "zone": 400, "f": "AH",
             "spawns": {400: [(75.0, 55.0), (76.0, 55.0), (75.0, 56.0), (76.0, 56.0), (74.0, 55.0), (74.0, 56.0)]}},
        41: {"name": "Shell Borer", "min": 32, "max": 33, "zone": 400, "f": "AH",
             "spawns": {400: [(81.0, 87.0), (82.0, 87.0), (81.0, 88.0), (82.0, 88.0), (80.0, 87.0), (80.0, 88.0)]}}}
QUEST = {"lvl": 30, "req": 28, "zone": 400, "next": None, "src": None,
         "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []},
         "pre": None, "pre1": None, "cls": None, "money": 100, "xp": 2500}
QUESTS = {**DB["quests"],
          300: {**QUEST, "name": "Shells", "obj": {"i": [50]}, "counts": {50: 9}},
          301: {**QUEST, "name": "Borer Shells", "obj": {"i": [51]}, "counts": {51: 9}}}
ITEMS = {**DB["items"], 50: {"name": "Tough Shell", "n": [40, 41], "o": None}, 51: {"name": "Borer Shell", "n": [41], "o": None}}


def boot():
    import tests.test_guide as G
    db_items = G.DB["items"]
    G.DB["items"] = ITEMS
    try:
        L, ns = boot_with_steps("z400 a300 c300 t300 a301 c301 t301", QUESTS, NPCS)
    finally:
        G.DB["items"] = db_items
    # (by the Borers, at the south end)
    L.execute("C_Map.GetBestMapForUnit = function() return 1441 end; MOCK.px, MOCK.py = 0.80, 0.86")
    return L, ns


def test_a_neutral_mob_that_drops_the_quests_item_is_fought_and_holds_it():
    L, ns = boot()
    held = L.eval("function(ns, lv) local l = ns.GuideHeldAt(301, 'c', lv); return l end")
    assert held(ns, 29) == 30          # (its Borers of 32-33: within OWN_OVER, 2, at 30)
    assert held(ns, 30) is None


def test_the_step_goes_to_droppers_at_your_level_first():
    L, ns = boot()
    where = L.eval("""function(ns, lv) MOCK.lvl = lv
      local w = ns.GuideWhere({ k = 'c', q = 300 }, { objectives = { { text = 'Tough Shell: 0/9', done = false } } })
      return w and w.who end""")
    for lv in (29, 30, 31):
        assert where(ns, lv) == "Shell Tortoise"       # (the Borers are nearer, but over you)
    assert where(ns, 32) == "Shell Borer"              # (your level now: the nearest)
    assert where(ns, 25) == "Shell Borer"              # (none in reach: any of them, the nearest, as before)


def test_a_quest_many_mobs_drop_for_has_its_camps_checked_a_share_a_frame():
    """2026-12-26, the owner's Details > Speed: 30-40 ms in one frame of the guide in Desolace, its centaurs' twenty kinds"""
    L, ns = boot()
    pauses = L.eval("""function(ns)
      ns.GuideHoldReset()
      local n, was = 0, ns.GuideSlice
      ns.GuideSlice = function(w) if tostring(w):find('^holds') then n = n + 1 end end
      local a = ns.GuideHeldAt(301, 'c', 20)
      ns.GuideSlice = was
      ns.GuideHoldReset()
      return n, a == ns.GuideHeldAt(301, 'c', 20) end""")(ns)
    assert pauses[0] >= 3 and pauses[1] is True        # (its droppers, their camps, its own mobs; the same answer)
