"""Objectives the guide can't place out in the world (2026-12-06 in game, the owner at Ratchet on a Tauren warrior at 24:
"Collect 6 Blueleaf Tuber · Mebok Mizzyrix · 2 yd", "this quest is wrong I'm meant to go do something somewhere else").
Blueleaf Tubers' tubers grow only in Razorfen Kraul; the crate with holes and the manual lie beside Mebok, and he hands
you the command stick. One rule for "found only inside" (guide.inside_objective), each objective judged on its own in
the game (GuideRoute.lua's GS.objWhere), the objectives at the quest's giver taken with the quest, and a place the data
hasn't said plainly."""
from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, _q
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import guide as G
from wowgold import journey as JY
from wowgold import questdb as QD

RFK = 491
ZONES = {**DB["zones"], RFK: "Razorfen Kraul", 2717: "Molten Core"}
NPCS = {**DB["npcs"], 31: {"name": "Summoned Voidwalker", "min": 20, "max": 20, "zone": None, "f": None, "spawns": {}},
        32: {"name": "Lord Garr", "min": 62, "max": 62, "zone": 2717, "f": None, "spawns": {}}}
OBJECTS = {40: {"name": "Blueleaf Tuber", "zone": RFK, "spawns": {}},
           41: {"name": "Crate with Holes", "zone": 400, "spawns": {400: [(45.8, 50.6)]}}}   # (beside the giver, 10)
ITEMS = {**DB["items"], 50: {"name": "Blueleaf Tuber", "n": None, "o": [40]},
         51: {"name": "Crate with Holes", "n": None, "o": [41]},
         52: {"name": "Snufflenose Command Stick", "n": None, "o": None}}
QUESTS = {**DB["quests"],
          # (filed under the Barrens' Thousand Needles here: the rule mustn't need the quest filed under the dungeon)
          160: _q("Blueleaf Tubers", 26, 10, obj={"i": [50, 51, 52]}, src=52, xp=2100, counts={50: 6, 51: 1, 52: 1}),
          161: _q("Crate and Scouts", 25, 10, obj={"i": [51], "n": [20]}, xp=1500),
          162: _q("The Binding", 20, 10, obj={"n": [31]}, xp=1000),
          163: _q("The Molten Core", 57, 10, obj={"n": [32]}, xp=9000)}
DBX = dict(DB, quests=QUESTS, npcs=NPCS, objects=OBJECTS, items=ITEMS, zones=ZONES)
TABLE = {RFK: {"name": "Razorfen Kraul", "alt": [], "entrances": [(17, 42.9, 90.2)]}}


def test_an_objective_found_only_inside_a_dungeon_makes_it_that_dungeons_quest_everywhere():
    # the one rule: its dungeon's guide has it, the solo quests don't, wherever the quest is filed
    assert G.inside_objective(QUESTS[160], NPCS, OBJECTS, ITEMS, lambda z: z == RFK)
    assert not G.inside_objective(QUESTS[161], NPCS, OBJECTS, ITEMS, lambda z: ZONES.get(z) in {"Razorfen Kraul"})
    assert G.instance_quest(QUESTS[160], DBX) and not G.instance_quest(QUESTS[161], DBX)
    solo, every = G.guide_quests(DBX, "H"), G.guide_quests(DBX, "H", dungeons=True)
    assert 160 not in solo and 161 in solo and 160 in every
    d = G.dungeon_guides(DBX, "H", TABLE)[RFK]
    assert "c160" in d["steps"] and not any(s[1:] == "161" for s in d["steps"])
    # (a raid's, by the same rule: not on any route, the completionist's either)
    pool = JY.pool_of(DBX, "H")
    assert 163 not in pool and 161 in pool
    # (nowhere in the data isn't inside: a mob you summon)
    assert not G.instance_quest(QUESTS[162], DBX)


def boot(steps="z400 a160 c160 t160 a161 c161 t161 a162 c162 t162 a100 c100 t100", lvl=26):
    db = dict(DBX, maps={400: 1441, 17: 1413}, steps={"H": steps},
              dungeons={"H": {RFK: {"name": "Razorfen Kraul", "lo": 25, "hi": 30, "best": 27, "n": 1, "xp": 2100,
                                    "gold": 500, "entrances": [(17, 42.9, 90.2)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute(f"MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = {lvl}")
    return L, ns


def test_an_objective_inside_a_dungeon_points_at_its_entrance_not_the_giver_or_the_crate():
    L, ns = boot()
    assert ns.DungeonOfQuest(160) == RFK
    # not taken yet (Details > Guide): the crate beside the giver is taken with the quest; the tubers are inside
    title, sub, where, *_ = ns.GuideText({"k": "c", "q": 160, "leg": 0}, None)
    assert where.area == 17 and abs(where.x - 42.9) < 0.01 and where.floor == "i" and where.dungeon == "Razorfen Kraul"
    assert "inside Razorfen Kraul" in sub and "Crate" not in sub
    # in your log, the crate and the stick got, the tubers to find: the entrance too
    entry = L.eval("""function() return { id = 160, complete = false, objectives = {
        { text = 'Blueleaf Tuber: 0/6', done = false }, { text = 'Crate with Holes: 1/1', done = true },
        { text = 'Snufflenose Command Stick: 1/1', done = true } } } end""")()
    w = ns.GuideWhere({"k": "c", "q": 160, "leg": 0}, entry)
    assert w.area == 17 and w.floor == "i" and not w.near
    # an objective at the giver beside one out in the world: the step's place is the one out there
    _, sub2, w2, *_ = ns.GuideText({"k": "c", "q": 161, "leg": 0}, None)
    assert w2.who == "Galak Scout"


def test_a_dungeon_quest_in_your_log_waits_for_its_run_whatever_dungeon_quests_says():
    L, ns = boot()
    log = ("MOCK.log = { { id = 160, title = 'Blueleaf Tubers', complete = false, objs = { "
           "{ text = 'Blueleaf Tuber: 0/6', finished = false }, { text = 'Crate with Holes: 1/1', finished = true }, "
           "{ text = 'Snufflenose Command Stick: 1/1', finished = true } } } }")
    for answer in ("true", "false"):
        L.execute(f"GoldfangDB.settings.dungeonQuests = {answer}")
        L.execute(log)
        ns.GuideInvalidate()
        assert ns.GuideForRun(160)                          # (the crate beside Mebok doesn't count as "out there")
        assert not any(s.st.q == 160 and s.st.k == "c" for s in ns.GuideSteps(8).values())   # not at Mebok's feet
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    ns.PlanDungeon(RFK)
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title.startswith("In Razorfen Kraul") and first.where.area == 17
    ns.PlanDungeon(None)


def test_a_place_the_data_hasnt_is_said_plainly():
    # The Binding's voidwalker, summoned at the circle by its giver: the giver, and said so
    L, ns = boot()
    _, sub, where, *_ = ns.GuideText({"k": "c", "q": 162, "leg": 0}, None)
    assert where.unknown and where.who == "Cliffwatcher Longhorn"
    # (in words where there's no icon: the step's line for chat and the hover; the Next box's card has its icon instead,
    # 2026-12-07)
    assert "(no exact spot: search near here)" in sub
    assert "no exact spot" in ns.WhoWords(where, None, True) and "spot" not in ns.WhoWords(where)
    assert ns.WhereSure(L.table_from({"where": where})) == "unknown"
