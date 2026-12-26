"""The route build, quicker and the same (2026-12-07, the owner: "is there a way to make the route builds faster"):
improve's trials (journey._Trials) and the levelling ways side by side (journey._ways)."""
import random

from tests.test_journey import _db, _journey, _npc
from tests.test_guide import _q
from tests.test_quests import DB
from wowgold import guide as G
from wowgold import journey as JY


def _camp():
    """a hub and six fields round it, two of them a chain: a visit worth improving"""
    npcs = {90: _npc("Hub", 400, (50.0, 50.0)), 97: _npc("Far", 400, (20.0, 80.0))}
    quests = {}
    for i, (x, y) in enumerate([(50, 25), (75, 50), (65, 30), (30, 40), (40, 70), (70, 72)]):
        npcs[91 + i] = _npc(f"Field {i}", 400, (float(x), float(y)), (x + 1.0, y + 1.0))
        quests[700 + i] = _q(f"Field {i}", 10, 90 if i != 5 else 97, obj={"n": [91 + i]}, counts={91 + i: 6}, xp=800)
    quests[705]["pre"] = [704]
    return _journey(_db(quests, npcs))


def test_a_trial_is_checks_walk_where_it_beats_the_best_and_none_where_it_cant():
    J, pool = _camp()
    s0 = JY.State(JY.xp_at(10), 400, (50.0, 50.0))
    seq = J.plan_visit(400, s0.copy(), pool)
    assert len(seq) >= 12
    trial = JY._Trials(J, 400, s0, pool)
    rnd = random.Random(7)
    # (the planned visit is as good as improve makes it: shuffled within the rules first, so trials can beat it)
    for _ in range(300):
        cand = list(seq)
        cand.insert(rnd.randrange(len(cand)), cand.pop(rnd.randrange(len(cand))))
        if J.check(400, s0, cand, pool) is not None:
            seq = cand
    cur, best = seq, J.check(400, s0, seq, pool)
    seen = {"taken": 0, "under": 0, "broken": 0}
    for n in range(600):
        cand = list(cur)
        i = rnd.randrange(len(cand))
        j = rnd.randrange(len(cand))
        if n % 3 == 0:   # (a stretch turned round, as improve's 2-opt does)
            a, b = sorted((i, j))
            cand[a:b + 1] = cand[a:b + 1][::-1]
        else:            # (a step moved)
            cand.insert(j, cand.pop(i))
        want = J.check(400, s0, cand, pool)
        got = trial(cur, cand, best)
        if want is not None and want < best - 0.01:
            assert got == want   # (to the bit: the same sums in the same order)
            seen["taken"] += 1
            if n % 5 == 0:   # (taken now and then: the next trials part from a new order)
                cur, best = J.placed(400, s0, cand), want
        else:
            assert got is None
            seen["under" if want is not None else "broken"] += 1
    assert all(seen.values()), seen


def test_the_levelling_ways_side_by_side_build_the_route_they_build_one_after_the_other(monkeypatch):
    def fresh():
        return dict(DB, quests={q: dict(x) for q, x in DB["quests"].items()})
    monkeypatch.setattr(JY, "BUILD_WORKERS", 1)
    JY.WAYS_CHOSEN.clear()   # (another test's Alliance build, in the same run, isn't this one's: 2026-12-22)
    alone = G.build_steps(fresh(), ("H",))
    chosen = dict(JY.WAYS_CHOSEN)
    # side by side (the test data is small: PARALLEL_MIN put down so it's split)
    import concurrent.futures as CF
    pools = []
    real = CF.ProcessPoolExecutor

    class Spy(real):
        def __init__(self, *a, **k):
            pools.append(k.get("max_workers"))
            super().__init__(*a, **k)
    monkeypatch.setattr(CF, "ProcessPoolExecutor", Spy)
    monkeypatch.setattr(JY, "BUILD_WORKERS", 4)
    monkeypatch.setattr(JY, "PARALLEL_MIN", 0)
    monkeypatch.setattr(JY, "_main_guarded", lambda: True)
    JY.WAYS_CHOSEN.clear()
    together = G.build_steps(fresh(), ("H",))
    # (the side's journey and its solo route side by side, each with two workers for its ways: journey.builds)
    assert pools and pools[0] == 2
    assert together == alone and JY.WAYS_CHOSEN == chosen


def test_a_quick_build_builds_only_the_way_chosen_last_time(monkeypatch):
    def fresh():
        return dict(DB, quests={q: dict(x) for q, x in DB["quests"].items()})
    monkeypatch.setattr(JY, "BUILD_WORKERS", 1)
    full = G.build_steps(fresh(), ("H",))
    chosen = dict(JY.WAYS_CHOSEN)
    assert "H" in chosen
    tried = []
    way = JY._way
    monkeypatch.setattr(JY, "_way", lambda J, c, pi, share: tried.append((pi, share)) or way(J, c, pi, share))
    import json
    monkeypatch.setenv("GF_ROUTE_WAYS", json.dumps(chosen))
    quick = G.build_steps(fresh(), ("H",))
    assert set(tried) == {tuple(v) for v in chosen.values()}   # (one way a build)
    assert quick["H"] == full["H"]


def test_a_script_without_a_main_guard_builds_its_ways_one_after_the_other(monkeypatch, tmp_path):
    import sys
    import types
    script = tmp_path / "s.py"
    script.write_text("from wowgold import guide\nguide.build_steps({}, ())\n", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "__main__", types.SimpleNamespace(__file__=str(script)))
    assert not JY._main_guarded()
    script.write_text('def main():\n    pass\n\n\nif __name__ == "__main__":\n    main()\n', encoding="utf-8")
    assert JY._main_guarded()
