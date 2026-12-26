"""The guide code nobody had read before (2026-12-22, a review): plans at 60, pins of deliveries, objects and finished
objectives, an item-started quest listed twice, a moment without your name."""
from tests import test_guide as TG
from tests.test_guide import DATA, OPP_SETUP, QD, SETUP, _q, boot_with_steps, load_addon
from tests.test_quests import DB

OBJECTS = {70: {"name": "Wanted Poster", "zone": 400, "spawns": {400: [(10.0, 10.0)]}},
           71: {"name": "Crate B", "zone": 400, "spawns": {400: [(80.0, 80.0)]}}}


def _pins(ns, kind):
    return [(p.title, p.x, p.y) for p in ns.BuildPins().values() if p.kind == kind]


def _log(L, quest, complete, objs=""):
    L.execute(f"MOCK.log = {{ {{ id = {quest}, title = 'It', complete = {str(complete).lower()}, objs = {{ {objs} }} }} }}")


def _steps(ns, n=8):
    ns.GuideInvalidate()
    return [(s.st.k, int(s.st.q or 0)) for s in ns.GuideSteps(n).values()]


def test_a_reputation_you_chose_keeps_the_guide_on_at_60():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("UnitLevel = function() return 60 end")
    ns.SetMountMoney(False)
    assert not ns.GuideOn()
    ns.PlanRep(576)
    assert ns.GuideOn()
    ns.PlanRep(None)
    assert not ns.GuideOn()


def test_a_dungeon_you_chose_keeps_the_guide_on_at_60_till_its_hand_ins_are_done():
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}, finish=11)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); UnitLevel = function() return 60 end")
    ns.SetMountMoney(False)
    assert not ns.GuideOn()
    ns.DungeonCommand("wc")
    assert ns.GuideOn()
    _log(L, 160, True)
    for _ in range(3):   # (the run's over at the first pass, its hand-in isn't: the guide went blank at the second)
        L.execute("MOCK.gametime = MOCK.gametime + 5")
        assert ("t", 160) in _steps(ns) and ns.GuideOn()
    assert ns.DungeonPlanned() is None
    L.execute("MOCK.log = {}; MOCK.done[160] = true; MOCK.gametime = MOCK.gametime + 5")
    ns.GuideInvalidate()
    assert not ns.GuideOn()


def test_a_delivery_has_its_hand_in_pin():
    # (nothing to do for it, so the game never calls it complete: the guide said "Hand in" with no "?" on the map)
    L, ns = boot_with_steps("z400 a170 t170", {**DB["quests"], 170: _q("Orb", 26, 10, finish=11)})
    _log(L, 170, False)
    assert _steps(ns)[0] == ("t", 170) and len(_pins(ns, "turnin")) == 1


def test_an_object_that_takes_or_gives_a_quest_has_its_pin(monkeypatch):
    q = {**DB["quests"], 171: _q("Poster", 26, 10), 172: _q("From a Crate", 26, None)}
    q[171]["finish"], q[172]["start"] = {"o": [70]}, {"o": [71]}
    monkeypatch.setattr(TG, "DB", dict(DB, objects=OBJECTS))
    L, ns = boot_with_steps("z400 a171 t171 a172 t172", q)
    _log(L, 171, True)
    assert _pins(ns, "turnin") == [("It", 10, 10)]
    assert ("From a Crate", 80, 80) in _pins(ns, "avail")


def test_a_finished_objective_leaves_the_map(monkeypatch):
    q = {**DB["quests"], 172: _q("Two Crates", 26, 10, obj={"o": [70, 71]}), 173: _q("Two Kills", 26, 10, obj={"n": [20, 21]})}
    monkeypatch.setattr(TG, "DB", dict(DB, objects=OBJECTS))
    for quest, one, two, left in ((172, "Wanted Poster", "Crate B", {(80, 80)}), (173, "Galak Scout slain", "Grimtotem Spy slain", {(15, 30)})):
        L, ns = boot_with_steps(f"z400 a{quest} c{quest} t{quest}", q)
        kind = "object" if quest == 172 else "monster"
        _log(L, quest, False, f"{{ text = '{one}: 0/8', finished = false, type = '{kind}' }}, {{ text = '{two}: 0/8', finished = false, type = '{kind}' }}")
        ns.GuideInvalidate()
        both = {(a.x, a.y) for a in ns.GuideAreas(ns.GuideSteps(1)[1]).values()}
        assert left < both and {p[1:] for p in _pins(ns, "obj")} == both
        _log(L, quest, False, f"{{ text = '{one}: 8/8', finished = true, type = '{kind}' }}, {{ text = '{two}: 0/8', finished = false, type = '{kind}' }}")
        ns.GuideInvalidate()
        assert {(a.x, a.y) for a in ns.GuideAreas(ns.GuideSteps(1)[1]).values()} == left
        assert {p[1:] for p in _pins(ns, "obj")} == left


def test_an_item_that_starts_a_quest_is_one_step():
    q = {**DB["quests"], 150: _q("Empty Keg", 26, None, finish=10)}
    q[150]["start"] = {"i": [50]}
    L, ns = boot_with_steps("z400 a100 c100 t100 a150 t150", q)
    L.execute("""C_Container = C_Container or {}
      C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end
      C_Container.GetContainerItemID = function() return 50 end
      C_Container.GetContainerItemQuestInfo = function() return { isQuestItem = true, questID = 150, isActive = false } end
      GetItemInfo = function(id) if id == 50 then return 'Empty Keg' end end
      MOCK.counts[50] = 1""")
    got = _steps(ns)
    assert got[0] == ("use", 150) and [q for _, q in got].count(150) == 1


def test_your_name_is_kept_when_the_game_doesnt_say_it():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    key = ns.CharKey()
    L.execute("UnitName = function() return nil end; MOCK.gametime = MOCK.gametime + 60")
    assert ns.CharKey() == key and ns.PlayerNameNow() == "Tarn Ember"
