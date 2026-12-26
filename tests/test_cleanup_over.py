"""Quests you've over-leveled (2026-11-27, the owner: "If we over-level an area and the quests are no longer optimal we
can drop them (if plan is leveling). Other addons have a quest clean up function"). On the leveling route a gray quest
in your log, its objectives not right where you are, isn't routed any more and the cleanup offers to drop it, even on
this map; never one ready to hand in, nor one a quest still to come needs, nor on the completionist route. Gray is where
the route itself stops taking a quest (wowgold.journey's available()). A level 26 character; the test world is 1000 x
1000 yards a map."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import boot_with_steps, _q
from tests.test_quests import DB
from tests.test_next_box import ROWS, plain

# Old Scouts: level 10 (grey at 26), the scouts at 33,39 its objective; Next Scouts needs it first
_QUESTS = {**DB["quests"],
           905: _q("Old Scouts", 10, 10, obj={"n": [20]}, counts={20: 5}),
           906: _q("Next Scouts", 26, 10, obj={"n": [20]}, counts={20: 5}, pre=[907]),
           907: _q("Old Chain", 10, 10, obj={"n": [20]}, counts={20: 5})}
_STEPS = "z400 a905 c905 t905 a907 c907 t907 a906 c906 t906 a100 c100 t100"


def _boot(at=(60, 60)):
    L, ns = boot_with_steps(_STEPS, _QUESTS)
    L.execute(f"MOCK.px, MOCK.py = {at[0] / 100}, {at[1] / 100}")
    return L, ns


def _log(L, *entries):
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = 'q{q}', complete = {'true' if c else 'false'}, "
        f"objs = {{ {{ text = 'Galak Scout slain: {5 if c else 0}/5', finished = {'true' if c else 'false'} }} }} }}"
        for q, c in entries) + "}")


def _drops(ns):
    return {int(u.e.id): u.why for u in (ns.GuideUnneeded() or {}).values()}


def _steps(ns):
    ns.GuideInvalidate()
    return [(s.st.k, int(s.st.q)) for s in ns.GuideSteps(8).values()]


def test_a_grey_quest_whose_objectives_are_off_over_here_is_dropped_and_not_routed():
    L, ns = _boot()
    _log(L, (905, False))
    assert _drops(ns) == {905: "over-leveled: gray now, the Fastest route won't do it"}
    assert ("c", 905) not in _steps(ns)


def test_a_grey_quest_elsewhere_that_something_later_needs_is_never_offered_to_drop():
    """a review, 2026-12-22: with its objectives on another map it was "gray, and it's elsewhere": dropped, its giver is
    no stop on the route any more, and the quest after it was out of reach for good. A class quest likewise"""
    npcs = {**DB["npcs"], 40: {"name": "Far Boar", "min": 10, "max": 11, "zone": 17, "f": None, "spawns": {17: [(20.0, 20.0)]}}}
    far = {**_QUESTS, 907: _q("Old Chain", 10, 11, obj={"n": [40]}), 905: _q("Old Boars", 10, 11, obj={"n": [40]})}
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a907 c907 t907 a905 c905 t905 z400 a906 c906 t906", far, npcs)
    _log(L, (907, False), (905, False))
    assert _drops(ns) == {905: "gray: no XP left in it, and it's elsewhere"}   # (907: Next Scouts needs it)
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 k1 a910 c910 t910",
                            {**DB["quests"], 910: _q("Class Thing", 12, 11, obj={"n": [40]}, cls=1)}, npcs)
    _log(L, (910, False))
    assert _drops(ns) == {}


def test_right_where_you_are_it_is_still_done_when_whats_left_is_quick():
    # (2026-12-12 in game, the owner 81 yards from Elixir of Suffering's camp, ~17 minutes for 144 XP: "got me killing
    # grey mobs". Right here was enough before; now only when what's left takes LOW_QUICK minutes or less)
    L, ns = _boot(at=(34, 41))                          # among the scouts
    L.execute("""MOCK.log = { { id = 905, title = 'q905', complete = false, objs = { { text = 'Galak Scout slain: 4/5',
        finished = false, numFulfilled = 4, numRequired = 5 } } } }""")
    ns.QuestMinutes = L.eval("function() return 6 end")   # (6 minutes in all: a fifth of it left, 1.2)
    assert 905 not in _drops(ns)
    assert ("c", 905) in _steps(ns)
    L.execute("""MOCK.log = { { id = 905, title = 'q905', complete = false, objs = { { text = 'Galak Scout slain: 0/5',
        finished = false, numFulfilled = 0, numRequired = 5 } } } }""")
    assert ("c", 905) not in _steps(ns)                  # (all 6 minutes of it: not worth it, even right here)


def test_never_one_ready_to_hand_in_nor_one_a_quest_to_come_needs():
    L, ns = _boot()
    _log(L, (905, True))
    assert 905 not in _drops(ns)                         # (done: hand it in)
    _log(L, (907, False))
    assert 907 not in _drops(ns)                         # (Next Scouts needs it first)
    assert ("c", 907) in _steps(ns)


def test_the_completionist_keeps_them():
    L, ns = _boot()
    ns.SetGuidePath("all")
    _log(L, (905, False))
    assert 905 not in _drops(ns)


def test_the_next_box_offers_the_drop_with_the_log_not_full():
    L, ns = _boot()
    _log(L, (905, False))
    ns.GuideInvalidate()
    ns.RefreshTracker()
    rows = [plain(r.title) for r in L.execute(ROWS).values()]
    assert "Drop q905" in rows


def test_a_grey_class_quest_the_guide_still_sends_you_to_is_never_offered_for_dropping():
    # 2026-11-28: a route kept Forged Steel, a grey warrior quest in a class chain, at level 16. The guide sent you to its
    # objectives (a class quest is never "low") and the cleanup offered to drop it as over-levelled, so the play-through
    # took it and dropped it 4,406 times. The cleanup now keeps the guide's own exceptions, and anything it's sending you to
    quests = {**_QUESTS, 908: _q("Old Armor", 10, 10, cls=1, obj={"n": [20]}, counts={20: 5}, nxt=909),
              909: _q("New Armor", 26, 10, cls=1, obj={"n": [20]}, counts={20: 5})}
    L, ns = boot_with_steps("z400 a100 c100 t100 z400 k1 a908 c908 t908 a909 c909 t909", quests)
    L.execute("MOCK.px, MOCK.py = 0.6, 0.6")
    _log(L, (908, False))
    assert ("c", 908) in _steps(ns)                      # (the guide's on it: a class chain)
    assert 908 not in _drops(ns)
    # and a plain grey quest off over here is still offered, as before
    _log(L, (908, False), (905, False))
    assert 905 in _drops(ns) and 908 not in _drops(ns)


def test_a_grey_quest_whose_chain_is_all_grey_is_not_needed_later():
    # 2026-12-06 in game, the owner at 23 in Mulgore, sent to Winterhoof Cleansing (level 6): "a grey quest". The rest
    # of its chain (Thunderhorn Totem to Thunderhorn's Report, levels 7-10) was gray too, yet counted as quests to come,
    # so the first stayed "needed later" and the guide led him to it. Only a chain that reaches a quest you'd still do
    # keeps it: Old Chain (10) stays for Next Scouts (26); Old Start (10) before Old Middle (10), both gray, doesn't
    quests = {**_QUESTS, 910: _q("Old Start", 10, 10, obj={"n": [20]}, counts={20: 5}),
              911: _q("Old Middle", 10, 10, obj={"n": [20]}, counts={20: 5}, pre=[910]),
              912: _q("Old Lead", 10, 10, obj={"n": [20]}, counts={20: 5}),
              913: _q("Old Link", 10, 10, obj={"n": [20]}, counts={20: 5}, pre=[912]),
              914: _q("New End", 26, 10, obj={"n": [20]}, counts={20: 5}, pre=[913])}
    L, ns = boot_with_steps(_STEPS + " a910 c910 t910 a911 c911 t911 a912 c912 t912 a913 c913 t913 a914 c914 t914", quests)
    L.execute("MOCK.px, MOCK.py = 0.6, 0.6")
    _log(L, (910, False), (912, False))
    drops = _drops(ns)
    assert drops.get(910) == "over-leveled: gray now, the Fastest route won't do it"
    assert ("c", 910) not in _steps(ns)
    assert 912 not in drops and ("c", 912) in _steps(ns)   # (the chain reaches New End, level 26: through Old Link)


def test_one_done_for_a_map_the_route_goes_back_to_is_kept_for_its_hand_in():
    # 2026-12-06 in game, the owner at 23 in the Barrens with Silverpine quests done (Thule Ravenclaw, Mura Runetotem,
    # off the route, gray) and the route back in Silverpine at 24: "are they still valid?". Kept while there's room in
    # the log: handed in when you're there. Thork (11) is in the Barrens (17); you're in map 400
    quests = {**_QUESTS, 920: _q("Old Delivery", 10, 10, finish=11)}
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a103 t103", quests)
    L.execute("MOCK.px, MOCK.py = 0.6, 0.6")
    _log(L, (920, True))
    _steps(ns)
    assert 920 not in _drops(ns)                         # (the route has the Barrens still to come)
    L2, ns2 = boot_with_steps("z400 a100 c100 t100", quests)
    L2.execute("MOCK.px, MOCK.py = 0.6, 0.6")
    _log(L2, (920, True))
    _steps(ns2)
    assert 920 in _drops(ns2)                            # (nothing more there: drop it)


def test_a_gray_quest_is_kept_while_its_hand_in_beats_your_pace_and_says_why():
    """2026-12-08 in game, the owner at 25 on Blood Feeders (a level 19 quest, gray mobs): "why am I doing quests with
    mobs that give no exp?" Kept while its hand-in's XP an hour beats your own pace (the XP per hour bar), with why on
    the step; not once your pace is the better"""
    quests = {**_QUESTS, 908: _q("Blood Feeders", 19, 10, obj={"n": [20]}, counts={20: 5}, xp=1450, mins=8.0)}
    npcs = {**DB["npcs"], 20: {**DB["npcs"][20], "min": 16, "max": 16}}   # (level 16 mobs, as Deepmoss Creepers: gray at 25)
    L, ns = boot_with_steps("z400 a908 c908 t908", quests, npcs)
    L.execute("MOCK.lvl = 25; MOCK.px, MOCK.py = 0.60, 0.60")
    _log(L, (908, False))
    # its hand-in at 25: 80% of 1,450 = 1,160 XP; the quest's minutes from its estimate
    w = ns.GuideLowWorth(908, 25)
    assert round(w.xp) == 1160 and w.mins and w.mins > 0
    per_hour = w.xp / w.mins * 60
    # your pace under it: kept on this map, and the step says why
    ns.XPPerHour = L.eval(f"function() return {per_hour * 0.7} end")
    assert ns.GuideLowPays(908, 25) is True
    assert 908 not in _drops(ns)
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.st.q == 908 and first.why.startswith("its mobs give no XP; the hand-in pays 1.2k XP")
    assert "your pace" in first.why
    # at 27 the quest itself is gray (40% of its XP, 8 under): kept while it beats your pace, offered for dropping once it isn't
    L.execute("MOCK.lvl = 27")
    w27 = ns.GuideLowWorth(908, 27)
    assert round(w27.xp) == 580
    ns.XPPerHour = L.eval(f"function() return {w27.xp / w27.mins * 60 * 0.7} end")
    assert ns.GuideLowPays(908, 27) is True and 908 not in _drops(ns)
    ns.XPPerHour = L.eval(f"function() return {w27.xp / w27.mins * 60 * 1.5} end")
    ns.GuideInvalidate()                                 # (the guide's next pass: its steps no longer send you to it)
    ns.GuideSteps(3)
    assert ns.GuideLowPays(908, 27) is False and 908 in _drops(ns)


def test_gray_is_the_games_own_line_and_the_level_your_quest_log_shows():
    # 2026-12-12 in game, the owner at 28 on Elixir of Suffering (level 22 by the data): "the quest was grey for me".
    # The guide's own formula had 21 the highest gray at 28; the game's green range (and the log's level) decide
    L, ns = _boot()
    L.execute("MOCK.lvl = 28; UnitQuestTrivialLevelRange = nil")
    assert ns.QuestGreyLevel(28) == ns.GreyLevel(28) == 21              # (no number from the game: the formula)
    L.execute("MOCK.lvl = 29; UnitQuestTrivialLevelRange = function() return 5 end")
    assert ns.QuestGreyLevel(29) == 23                                   # (29 less 5 less 1: 24 and up green)
    assert ns.QuestGreyLevel(30) == ns.GreyLevel(30) + (23 - ns.GreyLevel(29))   # (another level: moved the same)
    # the level your log shows wins over the data's
    assert ns.QuestLevelOf(905) == 10
    ns.QuestLogLevel(905, 12)
    assert ns.QuestLevelOf(905) == 12


def test_a_quest_with_its_xp_cut_is_judged_by_what_it_and_the_quests_after_it_pay():
    # Elixir of Suffering at 28 (level 22: 80% of its XP): 180 XP and its follow-up's 1,750, ~17 and 1 minutes; its
    # mobs mostly gray. Not paying your pace: its kills aren't a step, nor taking it; paying: they are
    quests = {**_QUESTS,
              496: _q("Elixir of Suffering", 22, 10, obj={"n": [20]}, counts={20: 10}, xp=180, mins=17.4, next=499),
              499: _q("Elixir of Suffering", 22, 10, xp=1750, mins=1.0, pre1=[496])}
    npcs = {**DB["npcs"], 20: {**DB["npcs"][20], "min": 20, "max": 21}}   # (Forest Moss Creepers: gray at 28)
    L, ns = boot_with_steps("z400 a496 c496 t496 a499 t499 a100 c100 t100", quests, npcs)
    L.execute("MOCK.lvl = 28; MOCK.px, MOCK.py = 0.60, 0.60; UnitQuestTrivialLevelRange = nil")
    w = ns.GuideLowWorth(496, 28)
    assert round(w.xp) == round(0.8 * 180 + 0.8 * 1750) and abs(w.mins - 18.4) < 0.01   # (its kills: gray, none)
    assert ns.GuideKillXP(28, 20) == 0 and ns.GuideKillXP(28, 28) == 28 * 5 + 45
    ns.XPPerHour = L.eval(f"function() return {w.xp / w.mins * 60 * 1.5} end")     # your pace over it
    assert ns.GuideLowPays(496, 28) is False
    ns.GuideInvalidate()
    assert all(int(s.st.q) != 496 for s in ns.GuideSteps(5).values())             # (not taken)
    _log(L, (496, False))
    assert ("c", 496) not in _steps(ns)                                           # (in your log: its kills not a step)
    ns.XPPerHour = L.eval(f"function() return {w.xp / w.mins * 60 * 0.5} end")    # your pace under it
    assert ("c", 496) in _steps(ns)


def test_a_grey_class_quest_is_not_offered_when_the_log_is_nearly_full():
    # 2026-12-22, a review: the nearly-full log's own pick still named one ("gray, no XP left in it")
    npcs = {**DB["npcs"], 40: {"name": "Far Boar", "min": 10, "max": 11, "zone": 17, "f": None, "spawns": {17: [(20.0, 20.0)]}}}
    fill = {950 + i: _q(f"Fill{i}", 26, 20, obj={"n": [20]}, counts={20: 5}) for i in range(40)}
    quests = {**_QUESTS, 910: _q("Class Thing", 12, 11, obj={"n": [40]}, cls=1), **fill}
    steps = "z400 " + " ".join(f"a{q} c{q} t{q}" for q in fill) + " z17 k1 a910 c910 t910"
    L, ns = boot_with_steps(steps, quests, npcs)
    _log(L, (910, False), *[(950 + i, False) for i in range(int(ns.QuestLogMax()) - 1)])
    got = _drops(ns)
    assert got and 910 not in got
