"""tools/guide_compare.py: a live run and a route read as lists of quest events, to be played by the same engine."""
import json

from tools import guide_compare as GC


def _run(tmp_path, rows):
    f = tmp_path / "run.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return [(e["k"], e["q"]) for e in GC.ours(str(f))]


def _row(n, k, qs, log, x=50.0):
    return {"n": n, "lvl": 5, "t": n * 60, "zone": "Mulgore", "at": [None, {}], "log": log,
            "steps": [[k, qs[0], "a step", [1412, x, 50.0], 10, "route", 5, qs, ""]]}


def test_a_quest_taken_where_another_is_handed_in_is_taken_not_handed_in(tmp_path):
    # 2026-12-29: "Hand in and accept" had both read as hand-ins, the new quest's whole work charged at its giver
    got = _run(tmp_path, [_row(1, "a", [752], {}), _row(2, "t", [753, 752], {"752": 1}), _row(3, "c", [753], {"753": 0}),
                          _row(4, "t", [753], {"753": 1})])
    assert got == [("a", 752), ("t", 752), ("a", 753), ("c", 753), ("t", 753)]


def test_a_quest_taken_with_no_step_of_its_own_is_taken_too(tmp_path):
    got = _run(tmp_path, [_row(1, "a", [752], {}), _row(2, "c", [752], {"752": 0, "900": 0}), _row(3, "t", [752], {"752": 1, "900": 0})])
    assert got == [("a", 752), ("a", 900), ("c", 752), ("t", 752)]


def _db():
    boar, wolf, far = ({"spawns": {215: [p]}} for p in ((50.0, 50.0), (50.5, 50.0), (80.0, 50.0)))
    return {"maps": {215: 1412}, "npcs": {1: boar, 2: wolf, 3: far}, "objects": {}, "items": {9: {"n": [3], "o": None}},
            "quests": {7: {"obj": {"n": [1, 2], "o": [], "i": [9]}}}}


def test_a_quests_work_is_walked_to_everywhere_it_is():
    ev = [{"k": "c", "q": 7, "m": 1412, "x": 50.0, "y": 50.0}, {"k": "t", "q": 7, "m": 1412, "x": 50.0, "y": 50.0}]
    got = [(e["k"], e["x"]) for e in GC.every_place(ev, _db())]
    assert got == [("c", 50.0), ("c", 80.0), ("t", 50.0)]      # (the wolves are by the boars; the item's mobs aren't)
