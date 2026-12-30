"""Loops and the quest log (2026-12-06, the owner, at 33-37 quests for hours in the Barrens: "I think we should be doing
loops for the most part anyway, go to camp grab quests, make a loop to complete them, hand them in, grab next quests or
move on. I don't really see why we'd have 40 quests unless the guide is not handing quests in early enough").

* The route's dungeon quests are taken with their run (GuideRoute.lua's LOOP.dungeon = "run", the default): the
  play-through with Dungeon quests on carried 8-10 of them at a time, its log at 44-47, and with Forever's 40 kept
  couldn't take 37-60 of the route's accepts. With the run: log at most 29-41, 0-22 h at 30+ (was ~50 h), and 2-11 h
  quicker to 60.
* The loop gate (LOOP.on, off by default: measured 1-5 h slower to 60 for one or two quests fewer): an accept whose
  quest isn't done on this visit waits for the route's last visit to its giver's map before it's needed."""
from tests.test_guide import boot_with_steps as _boot_steps
from tests.test_quests import DB

NPCS = {**DB["npcs"],
        22: {"name": "Grimtotem Brute", "min": 31, "max": 31, "zone": 400, "f": None,
             "spawns": {400: [(20.0, 60.0), (21.0, 61.0)]}}}
QUESTS = {**DB["quests"],
          103: {**DB["quests"][103], "obj": {"n": [20]}, "counts": {20: 1}},   # (something to do inside the dungeon)
          # a delivery from Cliffwatcher Longhorn to Thork in the Barrens
          200: {"name": "Delivery", "lvl": 25, "req": 20, "zone": 400, "next": None, "src": None,
                "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [11], "o": [], "i": []}, "obj": {},
                "pre": None, "pre1": None, "cls": None, "money": 100, "xp": 500, "counts": None},
          # a quest for the route's later visit here, not open yet at 26
          201: {"name": "Later Here", "lvl": 33, "req": 31, "zone": 400, "next": None, "src": None,
                "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []}, "obj": {"n": [20]},
                "pre": None, "pre1": None, "cls": None, "money": 100, "xp": 3000, "counts": {20: 5}},
          # open now, but its mobs are level 31: its objectives wait till 29
          202: {"name": "Brutes", "lvl": 28, "req": 22, "zone": 400, "next": None, "src": None,
                "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []}, "obj": {"n": [22]},
                "pre": None, "pre1": None, "cls": None, "money": 100, "xp": 2500, "counts": {22: 8}}}
RUN = ("function(ns) ns.qdb.dsteps = { H = { [719] = 'a103c103t103' } }; ns.qdb.dungeons = { H = { [719] = "
       "'Blackfathom Deeps|20|28|24|1|1000|0|17:40.0,40.0' } } end")
BARRENS = "C_Map.GetBestMapForUnit = function() return 1413 end; MOCK.px, MOCK.py = 0.515, 0.309"


def boot(steps):
    L, ns = _boot_steps(steps, QUESTS, NPCS)
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    return L, ns


def quests_shown(ns, n=8):
    out = set()
    for s in ns.GuideSteps(n).values():
        for q in (s.quests.values() if s.quests else [s.st.q]):
            out.add((str(s.st.k), int(q)))
    return out


def accepts_shown(ns, n=8):
    """the quests the steps shown take (a stop at one NPC: all it takes)"""
    out = set()
    for s in ns.GuideSteps(n).values():
        for d in (s.does.values() if s.does else [s.st]):
            if str(d.k) == "a":
                out.add(int(d.q))
    return out


def test_a_dungeon_quest_on_the_route_waits_for_its_run():
    L, ns = boot("z400 a100 c100 t100 z17 a103 t103")
    L.eval(RUN)(ns)
    L.execute(BARRENS)   # (in the Barrens, at the dungeon quest's giver, level 26: the run's levels are 20-28)
    ns.GuideInvalidate()
    assert 103 not in accepts_shown(ns)
    assert not ns.GuideTakesNow(103)            # (auto-accept leaves it too)
    ns.PlanDungeon(719)                          # planned: its pick-up is the run's first step
    ns.GuideInvalidate()
    assert 103 in accepts_shown(ns)
    assert ns.GuideTakesNow(103)


def test_dungeon_quests_as_the_route_has_them_when_turned_off():
    L, ns = boot("z400 a100 c100 t100 z17 a103 t103")
    L.eval(RUN)(ns)
    L.execute(BARRENS)
    ns.GuideLoop.dungeon = None
    ns.GuideInvalidate()
    assert 103 in accepts_shown(ns)
    # (a number: from that many levels before its run's lowest level, 20; -7: from 27, and you're 26)
    ns.GuideLoop.dungeon = -7
    ns.GuideInvalidate()
    assert 103 not in accepts_shown(ns)
    ns.GuideLoop.dungeon = 0
    ns.GuideInvalidate()
    assert 103 in accepts_shown(ns)


def test_the_loop_gate_takes_a_delivery_on_the_last_visit_to_its_giver():
    route = "z400 a100 a200 c100 t100 z17 a103 t103 z400 a201 c201 t201 z17 t200"
    L, ns = boot(route)
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")   # (at Cliffwatcher Longhorn, level 26)
    ns.GuideInvalidate()
    assert {100, 200} <= accepts_shown(ns)        # (off, the default: taken now, with Pacify the Centaur)
    ns.GuideLoop.on = True
    ns.GuideInvalidate()
    # the route comes back here (Later Here, not open till 31) before the Barrens' hand-in: the delivery waits for it
    got = accepts_shown(ns)
    assert 100 in got and 200 not in got
    assert not ns.GuideTakesNow(200)
    # with nothing left to come back for, this is the last visit: taken now
    L.execute("MOCK.done[201] = true")
    ns.GuideInvalidate()
    assert 200 in accepts_shown(ns)


def test_the_loop_gate_waits_while_the_objectives_are_held():
    route = "z400 a100 a202 c100 t100 z17 a103 t103 z400 a201 c202 t202 c201 t201"
    L, ns = boot(route)
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")
    ns.GuideInvalidate()
    assert 202 in accepts_shown(ns)               # (off, the default: taken now)
    ns.GuideLoop.on = True
    ns.GuideInvalidate()
    assert 202 not in accepts_shown(ns)           # (its brutes are 31: held till 29, on the route's later visit)
    L.execute("MOCK.lvl = 29")
    ns.GuideInvalidate()
    assert 202 in accepts_shown(ns)               # (open now: taken while here, the zone worked as one)


def test_a_quest_carried_many_levels_to_its_last_step_is_left_out():
    """guide.long_carries to "last" (2026-12-06): a quest done at once and handed in many levels on is carried all that
    while (The Absent Minded Prospector, taken at 21 and handed in at 46 in the play-through); the release leaves out
    those carried LONG_CARRY (8) levels or more from accept to hand-in, not what the route needs first, nor the
    dungeons' quests and what they need (keep)"""
    from wowgold import guide as G
    lv = {10: 10, 11: 10, 12: 10, 13: 10, 20: 15, 21: 15, 30: 20, 31: 21, 32: 20}
    quests = {q: {"lvl": v} for q, v in lv.items()}
    quests[31]["pre"] = [12]                       # (12 opens 31: kept, whatever its carry)
    # 13: its objectives at once (its next step), its hand-in two zones on (its last)
    route = "z1 a10 a11 a12 a13 c13 t11 z2 a20 a21 t20 t21 z3 a30 a31 a32 t10 t12 t31 t13 t30 t32 z9 k1 a99 t99"
    assert G.long_carries(route, quests, 8) == {10}
    assert G.long_carries(route, quests, 8, "last") == {10, 13}
    assert G.long_carries(route, quests, 8, "last", keep={13}) == {10}   # (a dungeon run's quest, or one it needs)
    assert G.long_carries(route, quests, 12, "last") == set()


def test_the_release_leaves_long_carries_out_of_the_levelling_route_only():
    from wowgold import questdb as QD
    quests = {10: {"lvl": 10}, 11: {"lvl": 10}, 20: {"lvl": 20}, 21: {"lvl": 20}, 50: {"lvl": 10, "pre": [51]},
              51: {"lvl": 10}}
    db = {"quests": quests}
    route = "z1 a10 a11 a51 t11 z2 a20 a21 t20 t21 t10 t51"
    dungeons = {"X": {"steps": ["a50", "c50", "t50"]}}   # (a run's quest needs 51: kept)
    assert QD._long_out_of("H", route, db, {"H": dungeons}) == {10}
    assert QD._long_out_of("H.solo", route, db, {"H": dungeons}) == set()     # (solo: its log's small already)
    assert QD._long_out_of("H.all", route, db, {"H": dungeons}) == set()      # (the completionist does them all)
    assert QD._long_out_of("H.money", route, db, {"H": dungeons}) == set()
    assert QD._long_out_of("H", route, db, {}) == {10, 51}
    assert QD._long_out_of("H", "o1 " + route, db, {}) == set()    # (its own order: a start for each race, 95 quests lost)
