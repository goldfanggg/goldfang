"""The planner review's findings (2026-12-22): stranded follow-ups, crashed play-throughs, held objectives, the route
file, group kills, the overlap cache."""
import pytest

from wowgold import journey as J
from wowgold import questdb as QD
from wowgold import routeguard as RG
from wowgold import routetime as RT

Z = 14


def npc(x, y, lvl=5):
    return {"spawns": {Z: [[x, y]]}, "min": lvl, "max": lvl, "name": "n"}


NPCS = {1: npc(50, 50), 2: npc(55, 55), 3: npc(60, 60, 8)}


def quest(lvl=5, pre=None, pre1=None, obj=None, grp=None, xp=500, cls=None):
    return {"name": "q", "lvl": lvl, "req": 1, "xp": xp, "money": 10, "start": {"n": [1]}, "finish": {"n": [1]},
            "obj": {"n": [obj]} if obj else {}, "counts": {obj: 5} if obj else {}, "pre": pre, "pre1": pre1,
            "grp": grp, "cls": cls}


def journey(quests):
    return J.Journey(quests, NPCS, {}, {}, {Z: "Durotar"}, "H")


def db_of(quests):
    return {"quests": quests, "npcs": NPCS, "objects": {}, "items": {}, "zones": {Z: "Durotar"}}


def test_stranded_follows_the_games_rule():
    jn = journey({11: quest(pre=[10]), 12: quest(pre=[11]), 13: quest(pre1=[10, 20]), 14: quest(pre=[30]),
                  20: quest()})
    jn.classq = {30}   # (a class leg's: met)
    qs = {11, 12, 13, 14, 20}
    assert jn.stranded(qs) == {11, 12}          # (13 has its other way, 14 the class quest)
    assert jn.stranded(qs - {20}) == {11, 12, 13}
    assert jn.stranded(qs - {20}, {10}) == set()


def test_a_discarded_quest_takes_its_followups():
    jn = journey({10: quest(), 11: quest(pre=[10]), 12: quest(pre1=[11]), 13: quest(pre1=[10, 20]), 20: quest()})
    pool, s = {10, 11, 12, 13, 20}, J.State(J.xp_at(5), Z, None)
    jn.discard(10, s, pool)
    assert pool == {13, 20}


def test_leaving_a_map_takes_the_followups_too():
    jn = journey({10: quest(lvl=20, obj=2), 11: quest(pre=[10])})
    pool, s = {10, 11}, J.State(J.xp_at(5), Z, None)
    s.open[10] = "acc"
    jn.leave(Z, s, pool)
    assert pool == set()


def test_solo_route_has_no_followup_of_a_group_quest():
    routes = J.build(db_of({10: quest(grp=3), 11: quest(pre=[10]), 12: quest()}), "H", ("levelling",), no_group=True)
    words = " ".join(routes["levelling"] + routes["all"]).split()
    assert "a12" in words and not {"a11", "t11"} & set(words)


def test_hours_gives_nothing_for_a_quest_whose_prerequisite_the_walk_lacks():
    db = db_of({10: quest(), 11: quest(pre=[10]), 12: quest(pre1=[10])})
    for q in (11, 12):
        _, qxp, _ = RT.hours(db, "H", RT.walk_of(db, f"z{Z} a{q} t{q}"), start_xp=J.xp_at(5), level=12)
        assert qxp == 0
        _, qxp, _ = RT.hours(db, "H", RT.walk_of(db, f"z{Z} a10 t10 a{q} t{q}"), start_xp=J.xp_at(5), level=12)
        assert qxp == 1000


def test_hours_grinds_to_where_a_held_objective_is_released():
    db = db_of({10: quest(obj=3), 11: quest(pre=[10])})
    walk = RT.walk_of(db, f"z{Z} a10 c10 t10 a11 t11")
    _, qxp, reached = RT.hours(db, "H", walk, start_xp=J.xp_at(5), level=12)
    assert qxp == 1000 and reached >= 6


def test_a_harder_mob_takes_a_group_longer():
    secs = [RT.kill_secs_at(10, m, group=5) for m in (8, 10, 12)]
    assert secs == sorted(secs)
    assert secs[2] == pytest.approx(RT.kill_secs_at(10, 12) / 5)


CRASH = RG.parse("Traceback (most recent call last):")


@pytest.mark.parametrize("old", [{"reached": False, "hours": 200.0, "at25": 20}, CRASH])
def test_a_crashed_play_is_never_taken(old):
    races = [race for f, race in RG.RACES if f == "H"]
    res = {(n, r): old for n in ("old", "old_solo") for r in races}
    res.update({(n, r): CRASH for n in ("new", "new_solo") for r in races})
    _, said = RG.pick({"H": "a1"}, {"H": "a2"}, res)
    assert said == {"H": "old", "H.solo": "old"}
    res.update({("new", r): {"reached": True, "hours": 100.0, "at25": 15} for r in races})
    res.update({("alt_H_0", r): CRASH for r in races})
    _, said = RG.pick({"H": "a1"}, {"H": "a2"}, res, {"alt_H_0": {"H": "a3"}})
    assert said["H"] == "new"


def test_the_route_file_is_never_lost(tmp_path, monkeypatch):
    kept = tmp_path / "route_old.json"
    kept.write_text("{}", encoding="utf-8")
    import os

    def crash(*a):
        raise OSError("power cut")
    with monkeypatch.context() as m:
        m.setattr(os, "replace", crash)
        with pytest.raises(OSError):
            QD.write_route(tmp_path, "new", {"steps": {}})
    assert [p.name for p in tmp_path.glob("route_*.json")] == ["route_old.json"]
    QD.write_route(tmp_path, "new", {"steps": {}})
    assert [p.name for p in tmp_path.glob("route_*")] == ["route_new.json"]


def test_overlap_goes_by_the_spots_not_the_ids():
    near = journey({901: quest(obj=2), 902: quest(obj=2)})
    far = J.Journey({901: quest(obj=2), 902: quest(obj=4)}, {**NPCS, 4: npc(10, 10)}, {}, {}, {Z: "Durotar"}, "H")
    assert J.objectives_overlap(near.Q[901], near.Q[902], Z)
    assert not J.objectives_overlap(far.Q[901], far.Q[902], Z)


def test_a_followup_of_a_spare_quest_isnt_in_the_tail(monkeypatch):
    # (a spare is done only by someone who leaves other quests out: its follow-up, an ordinary step, was never offered)
    q = {1: quest(56), 2: quest(56, pre=[1], xp=90000), 3: quest(56, xp=90000)}
    Jn = journey(q)
    visits = [(Z, [("a", 1, (50, 50)), ("t", 1, (50, 50))])]
    tail = lambda spare: {s[1] for _, seq in J.level_tail(Jn, visits, {2, 3}, {2, 3}, Z, spare) for s in seq}
    assert tail(()) == {2, 3} and tail({1}) == {3}


def test_the_judged_route_is_filed_under_its_own_key(tmp_path, monkeypatch):
    # (the splices' loop reused the name: the file was route_H.solo.json, never found again, so judged each time)
    quests = {i: {"name": "q", "lvl": i, "req": 1} for i in range(1, 61)}
    walk = lambda n: "z14 " + " ".join(f"a{i} t{i}" for i in range(1, n))
    old, new = {"H": walk(61), "H.solo": "z14 a1 t1"}, {"H": walk(60), "H.solo": "z14 a2 t2"}
    from wowgold import guide as G
    monkeypatch.setattr(G, "build_steps", lambda db, f: new)
    monkeypatch.setattr(RG, "play", lambda files, work: {(n, r): {
        "reached": True, "hours": 90.0 if n.startswith("new") else 100.0, "at25": 10.0} for n in files for r in RG.races_of(n)})
    db = {"quests": quests}
    RG.judge(dict(db, _route_pending={"folder": str(tmp_path), "key": "abc", "old": old, "factions": ["H"], "db": db}),
             render=lambda s: "x")
    assert [p.name for p in tmp_path.glob("route_*")] == ["route_abc.json"]
