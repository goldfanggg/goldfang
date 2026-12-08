"""What the Next box's redraw, the target row and button, and the guide's passes work out is kept until what it's made
from changes (2026-12-06 in game, the owner's profiler at level 23 round Camp Taurajo with 27 quests, ~15 quest items
in the bags and a dungeon run planned: "getting stutters", Goldfang Guide 141 frames over 10 ms in 15 minutes). Each
kept answer is the same as working it out again; these check both."""
import math

import pytest

pytest.importorskip("lupa.lua51")

from tests.test_dungeon_runs import RUN
from tests.test_guide import boot
from tests.test_spawn_groups import SCORPIDS

def same(L, a, b):
    """the same Lua table (lupa's proxies of one table aren't ==)"""
    return bool(L.eval("rawequal")(a, b))


GALAK = """MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
  objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }"""


def _group_by_hand(pts, px, py, r=4, least=3, d0=3):
    """Paths.lua's spawn group, every spawn against every other (as it was worked out each time before)"""
    best = None
    for i in range(0, len(pts) - 1, 2):
        x, y = pts[i], pts[i + 1]
        near = [(pts[j], pts[j + 1]) for j in range(0, len(pts) - 1, 2) if (pts[j] - x) ** 2 + (pts[j + 1] - y) ** 2 <= r * r]
        if len(near) >= least:
            cx, cy = sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near)
            score = len(near) / (1 + math.hypot(cx - px, cy - py) / d0)
            if best is None or score > best[0]:
                best = (score, cx, cy, len(near))
    return best


def test_a_spawn_lists_groups_are_worked_out_once_and_give_the_same_answer_from_anywhere():
    L, ns = boot()
    pts = L.table_from(SCORPIDS)
    for px, py in ((42.3, 71.9), (40.8, 66.5), (47.0, 60.0), (10.0, 90.0), (42.3, 71.9)):
        g = ns.SpawnGroup(pts, px, py, 400)
        _, cx, cy, n = _group_by_hand(SCORPIDS, px, py)
        assert (round(g.x, 6), round(g.y, 6), g.n) == (round(cx, 6), round(cy, 6), n)
    # (a list that's grown is worked out again: a learned one with a spawn more)
    more = L.table_from(SCORPIDS + [60.0, 60.0, 60.5, 60.5, 61.0, 60.0, 60.2, 60.8])
    g = ns.SpawnGroup(more, 60.0, 60.0, 400)
    assert abs(g.x - 60.4) < 0.1 and g.n == 4


def test_the_logs_version_changes_only_with_whats_in_it():
    L, ns = boot()
    L.execute(GALAK)
    ns.QuestLogEntries()
    v = ns.QuestLogVersion()
    ns.QuestLogEntries()
    assert ns.QuestLogVersion() == v                                   # read again, the same: the same version
    L.execute("MOCK.log[1].objs[1].text = 'Galak Scout slain: 4/12'")
    ns.QuestLogEntries()
    assert ns.QuestLogVersion() == v + 1                               # a kill: a new one
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true")
    ns.QuestLogEntries()
    assert ns.QuestLogVersion() == v + 2


def test_the_target_row_and_buttons_mobs_are_kept_while_the_log_is_the_same():
    L, ns = boot()
    L.execute(GALAK + "; MOCK.px, MOCK.py = 0.34, 0.40")
    a = ns.GuideLogMobs(400)
    assert a is not None and len(a) == 2 and int(a[1]) == 20       # (Galak Scout, npc 20)
    assert same(L, ns.GuideLogMobs(400), a)                                  # the same list, not looked through again
    assert ns.GuideTargetRow(None)[1].name == "Galak Scout"
    # the objective done: the next look has none, and the row's empty
    L.execute("MOCK.log[1].objs[1].text = 'Galak Scout slain: 12/12'; MOCK.log[1].objs[1].finished = true")
    b = ns.GuideLogMobs(400)
    assert not same(L, b, a) and len(b) == 0
    assert len(ns.GuideTargetRow(None)) == 0


def test_what_quests_to_come_need_is_worked_out_again_when_a_quest_is_handed_in_not_on_each_log_update():
    L, ns = boot()
    L.execute(GALAK)
    a = ns.GuideNeededLater(26)
    L.execute("MOCK.fire('QUEST_LOG_UPDATE'); MOCK.fire('BAG_UPDATE_DELAYED'); MOCK.fire('PLAYER_REGEN_ENABLED')")
    assert same(L, ns.GuideNeededLater(26), a)
    L.execute("MOCK.done[100] = true; MOCK.log = {}; MOCK.fire('QUEST_TURNED_IN', 100, 0, 0)")
    assert not same(L, ns.GuideNeededLater(26), a)
    b = ns.GuideNeededLater(26)
    assert not same(L, ns.GuideNeededLater(27), b)                               # (and a level up)


def test_a_planned_runs_steps_are_one_list_and_its_quests_are_the_plans():
    L, ns = boot()
    L.eval(RUN.replace("a103c103t103", "a103c103t103a999"))(ns)       # (999: the run's, not the route's)
    s = ns.DungeonSteps(719)
    assert same(L, ns.DungeonSteps(719), s) and [str(x.k) for x in s.values()] == ["a", "c", "t", "a"]
    assert ns.GuideHas(999) and ns.GuideHas(999)                        # (the second from the kept set)
    ns.PlanDungeon(None)
    assert not ns.GuideHas(999)                                         # no run planned: not the guide's
    ns.PlanDungeon(719)
    assert ns.GuideHas(999)
