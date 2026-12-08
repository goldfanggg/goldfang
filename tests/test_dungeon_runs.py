"""A planned dungeon run and the quests you carry (2026-12-05, the quest-carry investigation: the owner's Ragefire Chasm
run, planned at 16 in the Barrens, sent him at once to Orgrimmar and Undercity for its pick-ups, and about 20 Barrens
quests in his log waited ~8 hours of play)."""
from tests.test_guide import boot_with_steps as _boot_steps
from tests.test_quests import DB

# (the run's quest has something to do inside: a dungeon quest with nothing to kill, loot or use is done outside it,
# 2026-12-06's The Glowing Shard rule in Dungeons.lua)
_QUESTS = {**DB["quests"], 103: {**DB["quests"][103], "obj": {"n": [20]}, "counts": {20: 1}}}


def boot_with_steps(steps, quests=None):
    return _boot_steps(steps, quests or _QUESTS)

RUN = ("function(ns) ns.qdb.dsteps = { H = { [719] = 'a103c103t103' } }; ns.qdb.dungeons = { H = { [719] = "
       "'Blackfathom Deeps|20|28|24|1|1000|0|17:40.0,40.0' } }; ns.PlanDungeon(719) end")
CARRIED = """MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
  objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }"""


def firsts(ns, n=3):
    return [(str(x.st.k), int(x.st.q or 0)) for x in ns.GuideSteps(n).values()]


def test_a_run_elsewhere_waits_for_the_quests_you_carry_here():
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a103 t103")
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")   # (at Cliffwatcher Longhorn, the Galak Scouts a walk away)
    # Pacify the Centaur in your log as the run comes up, its objectives and hand-in here (Thousand Needles): those
    # first, then the run's pick-up in the Barrens
    L.execute(CARRIED)
    L.eval(RUN)(ns)
    ns.GuideInvalidate()
    got = firsts(ns, 4)
    assert got[0] == ("c", 100) and ("a", 103) in got
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true")   # its hand-in, here, before the run
    ns.GuideInvalidate()
    got = firsts(ns, 4)
    assert got.index(("t", 100)) < got.index(("a", 103))
    # done and handed in: the run
    L.execute("MOCK.log = {}; MOCK.done[100] = true")
    ns.GuideInvalidate()
    assert firsts(ns)[0] == ("a", 103)


def test_the_run_waits_two_levels_at_most():
    # (with no end, a Zul'Farrak run waited from 45 to 60 in the play-through, every zone having quests of yours in it)
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a103 t103")
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")
    L.execute(CARRIED)
    L.eval(RUN)(ns)
    ns.GuideInvalidate()
    assert firsts(ns)[0] == ("c", 100)                 # came up at 26: your quests here first
    L.execute("MOCK.lvl = 27")
    ns.GuideInvalidate()
    assert firsts(ns)[0] == ("c", 100)
    L.execute("MOCK.lvl = 28")                         # two levels on: the run first, as before
    ns.GuideInvalidate()
    assert firsts(ns)[0] == ("a", 103)


def test_a_run_that_starts_where_you_are_goes_first():
    # in the Barrens, where the run's pick-up is, with a Thousand Needles quest in your log: nothing here is left behind
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a103 t103")
    L.eval(RUN)(ns)
    L.execute(CARRIED + "; C_Map.GetBestMapForUnit = function() return 1413 end; MOCK.px, MOCK.py = 0.515, 0.309")
    ns.GuideInvalidate()
    assert firsts(ns)[0] == ("a", 103)


def test_a_quest_the_route_carries_many_levels_is_found():
    # 2026-12-05: quests the route takes and hands in (or does) many levels later, in the log all that while (Martek the
    # Exiled taken at 30 and handed in at 44)
    from wowgold import guide as G
    lv = {10: 10, 11: 10, 12: 10, 13: 10, 20: 15, 21: 15, 30: 20, 31: 21, 32: 20}
    quests = {q: {"lvl": v} for q, v in lv.items()}
    quests[31]["pre"] = [12]                       # (12 opens 31: kept, whatever its carry)
    route = "z1 a10 a11 a12 a13 c13 t11 z2 a20 a21 t20 t21 z3 a30 a31 a32 t10 t12 t31 t13 t30 t32 z9 k1 a99 t99"
    levels = G.route_levels(route, quests)
    assert levels[0] == 10 and levels[-1] == 20
    assert G.long_carries(route, quests, 8) == {10}         # (13's objectives done at once: its hand-in later is kept)
    assert G.long_carries(route, quests, 4) == {10}
    assert G.long_carries(route, quests, 12) == set()
    assert "a10" not in G.drop_quests(route, {10}).split()


def test_a_quest_your_run_needs_isnt_offered_for_dropping():
    # 2026-12-05, the play-through: a run's quest gone gray while the run waited was offered for dropping, dropped and
    # taken again for the run, over and over
    L, ns = _boot_steps("z400 a100 c100 t100 z17 a103 t103")   # (the plain fixture, as written)
    L.eval(RUN)(ns)
    L.execute("MOCK.lvl = 60; MOCK.log = { { id = 103, title = 'Elsewhere', complete = false, objs = {} } }")
    ns.GuideInvalidate()
    assert not any(int(u.e.id) == 103 for u in (ns.GuideUnneeded() or {}).values())
    L.execute("GoldfangDB.dungeonPlan = nil")
    assert any(int(u.e.id) == 103 for u in (ns.GuideUnneeded() or {}).values())


def test_a_dungeon_quest_with_nothing_to_do_inside_is_done_where_it_says():
    """2026-12-06 in game, the owner: The Glowing Shard (from Wailing Caverns) says "Speak with someone in Ratchet", and
    the run showed "In Wailing Caverns: Speak with someone in Ratchet": "location is ratchet not wailing caverns". A
    dungeon quest with nothing in the data to kill, loot or use inside is done outside, where the route's steps go"""
    L, ns = _boot_steps("z400 a100 c100 t100 z17 a103 t103")    # (the plain fixture: 103 has no objectives)
    L.execute("MOCK.lvl = 28")
    L.execute("MOCK.log = { { id = 103, title = 'Elsewhere', complete = false, objs = { { text = 'Speak with someone in Ratchet', finished = false } } } }")
    L.eval(RUN)(ns)
    ns.GuideInvalidate()
    assert not any(str(s.title).startswith("In Blackfathom Deeps") for s in ns.GuideSteps(6).values())
    assert [s.outside for s in ns.DungeonSteps(719).values() if s.k == "c"] == [True]
