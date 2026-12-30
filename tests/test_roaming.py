"""A quest only a giver on the move all over a zone has stays off the leveling routes (2026-12-26, in game: the guide sent
the owner after Cork Gizelton, whose caravan walks all of Desolace and offers its quest about once an hour)."""
from wowgold import guide as G, questdb as QD, questnotes as QN


def _db():
    far = [(10.0, 10.0), (90.0, 10.0), (90.0, 90.0), (10.0, 90.0), (10.0, 10.0)]
    near = [(50.0, 50.0), (52.0, 50.0), (50.0, 50.0)]
    npc = lambda p: {"name": "x", "path": {405: p} if p else {}}
    q = lambda *n, o=(), name="q": {"name": name, "start": {"n": list(n), "o": list(o), "i": []}}
    return {"npcs": {1: npc(far), 2: npc(near), 3: npc(None)}, "zones": {405: "Desolace"},
            "quests": {10: q(1), 11: q(2), 12: q(3), 13: q(1, 3), 14: q(1, o=[7]), 15: q()}}


def test_only_the_quests_every_giver_of_which_roams():
    assert G.roaming_quests(_db()) == {10}


def test_the_leveling_routes_leave_it_out_and_the_full_one_keeps_it():
    steps = {k: "z405 a11 a10+12 c10 t10 t11" for k in ("H", "H.solo", "H.all")}
    kept = QD.kept_steps(steps, _db())
    ids = lambda r: {int(i) for t in r.split() if t[0] in "act" for i in t[1:].replace("|", "+").split("+")}
    assert 10 not in ids(kept["H"]) | ids(kept["H.solo"]) and {11, 12} <= ids(kept["H"])
    assert 10 in ids(kept["H.all"])


def test_a_quest_the_data_hasnt_goes_from_every_route():
    kept = QD.kept_steps({"H": "z405 a11 a99", "H.all": "z405 a11 a99"}, _db(), {99})
    assert "99" not in kept["H"] and "99" not in kept["H.all"]


def test_the_caravan_quests_say_when_theyre_offered():
    assert "once an hour" in QN.EXTRA[5821] and "once an hour" in QN.EXTRA[5943]
