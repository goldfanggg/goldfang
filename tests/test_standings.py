"""The standing with a faction a quest asks for (2026-12-28: every route sent you to both centaur clans in Desolace, each
quest for one costing five times as much with the other, and the play-through counted all their XP): wowgold.standings,
and the guide in the game."""
import pytest

from wowgold import standings as S

SP = {405: [(10, 10), (20, 20), (30, 30)]}


@pytest.fixture
def clans(monkeypatch):
    """two clans, 1 and 2, whose quests undo each other; you start at 2,000 with each"""
    monkeypatch.setattr(S, "START", {1: 2000, 2: 2000})
    monkeypatch.setattr(S, "NEEDS", {11: [[1, 3000]], 12: [[1, 9000]], 21: [[2, 3000]], 13: [[1, 42000]]})
    monkeypatch.setattr(S, "GIVES", {10: [[1, 3000], [2, -15000]], 11: [[1, 1000], [2, -5000]], 12: [[1, 500], [2, -2500]],
                                     21: [[2, 1000], [1, -5000]]})
    monkeypatch.setattr(S, "KILLS", {1: {901: 20, 902: 20}, 2: {903: 20, 904: 20}})
    monkeypatch.setattr(S, "_FEUDS", [])
    monkeypatch.setattr(S, "SIDES", {"H": 1, "H.solo": 2})
    npcs = {n: {"spawns": SP} for n in (901, 902, 903, 904)}
    q = lambda **k: dict({"lvl": 35, "obj": {}}, **k)
    return {10: q(lvl=45), 11: q(), 12: q(pre=[11]), 13: q(), 21: q()}, npcs


def test_a_route_keeps_one_of_two_that_undo_each_other(clans):
    quests, _ = clans
    assert S.feuds() == {frozenset((1, 2))}
    assert S.other_side("H", quests) == {21}
    assert S.other_side("H.solo", quests) == {10, 11, 12, 13}
    assert S.other_side("H.all", quests) == {21}   # (the route of its side)


def test_the_missing_standing_is_kills_of_its_own_and_what_gives_it_goes_first(clans):
    quests, npcs = clans
    kills, after, never = S.plan({q: x for q, x in quests.items() if q != 21}, npcs, {})
    # 2,000 + 3,000 is past Friendly; and 1,000 more leaves 3,000 to Honored: 150 kills at 20
    assert 11 not in kills and after[11] == [10]
    assert kills[12] == {901: 75, 902: 75}
    assert never == {13}   # (Exalted: more kills than a route goes for)


def test_a_quest_nobody_but_a_crafter_can_do_isnt_counted_on(clans):
    quests, npcs = clans
    quests[10]["craft"] = 5
    kills, after, _ = S.plan({q: x for q, x in quests.items() if q in (10, 11)}, npcs, {})
    assert kills[11] == {901: 25, 902: 25} and 11 not in after


def test_a_kept_route_loses_what_it_cant_get_the_standing_for(clans):
    quests, _ = clans
    assert S.out_of_reach("a11 t11 a12 t12 a10 t10 a21 t21", "H", quests) >= {11, 12, 21}
    out = S.out_of_reach("a10 t10 a11 t11 a12 t12", "H", quests)
    assert 11 not in out and 10 not in out and 12 in out
    quests[12]["obj"] = {"n": [901, 902]}   # (its own kills get you there)
    assert 12 not in S.out_of_reach("a10 t10 a11 t11 a12 t12", "H", quests)


def test_the_real_clans_are_the_only_feud():
    if not S.NEEDS:
        pytest.skip("no standings read")
    assert S.feuds() == {frozenset((92, 93))}
    assert S.START[92] == S.START[93] == 2000
    assert S.NEEDS[1368] == [[92, 3000]] and [93, -1250] in S.GIVES[1368]


def test_what_the_guide_gets(clans):
    quests, _ = clans
    quests[12]["obj"] = {"n": [901, 902]}
    stand, feud = S.shipped(quests)
    assert stand[11] == 103001 and stand[12] == 100000 and stand[10] == 100000 and stand[21] == 203001
    assert feud == {1: 2, 2: 1}


LUA = """
MOCK_STAND = {}
C_Reputation = { GetFactionDataByID = function(id) return MOCK_STAND[id] and { name = 'Clan', currentStanding = MOCK_STAND[id] } or nil end }
"""


def guide(stand):
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None, setup=LUA)
    L.eval("function(ns) ns.qdb = ns.qdb or {}; ns.qdb.stand = { [11] = 103001, [12] = 100000, [21] = 203001, [31] = 303001, [32] = 300001 }; ns.qdb.feud = { [1] = 2, [2] = 1 } end")(ns)
    L.execute("MOCK_STAND = {" + ",".join(f"[{f}]={n}" for f, n in stand.items()) + "}")
    return lambda q: L.eval("function(ns, q) return ns.StandingShort(q) end")(ns, q)


def test_the_guide_waits_for_a_standing():
    short = guide({1: 2000, 2: 2000})
    assert short(11) and short(21)
    assert not short(12)   # (its own kills get you there)
    assert not guide({1: 3000, 2: 2000})(11)


def test_the_guide_hides_the_other_clans_quests_once_youve_joined_one():
    short = guide({1: 5000, 2: -13000})
    assert not short(11) and not short(12) and short(21)
    short = guide({1: -13000, 2: 5000})
    assert short(11) and short(12) and not short(21)


def test_neutral_is_a_standing_to_wait_for():
    # (Barkskin Beginnings needs Neutral, a standing of 0, and you start hated: the guide offered it at once)
    assert guide({3: -3400})(32) and not guide({3: 0})(32)
    x = {q: {} for q in S.NEEDS if S.NEEDS[q] == [[2747, 0]]}
    assert not x or set(S.shipped(x)[0].values()) == {2747 * 100000 + 1}


def test_a_standing_the_game_doesnt_give_hides_nothing():
    short = guide({})
    assert not short(11) and not short(31) and not short(99)
