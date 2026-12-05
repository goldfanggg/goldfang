"""Goldfang's own route (release plan section 3): legs by zone and level band, the gold-ranked route through them,
and the walking order inside a leg."""
from wowgold import questdb as QD
from wowgold import questroute as QR

XP = lambda lv: 1000


def test_legs_split_a_zone_by_level_band_and_need_three_quests():
    rows = [(1, 10, 5, 100, 200), (2, 11, 5, 100, 200), (3, 13, 5, 100, 200),     # 10-13: one leg
            (4, 20, 5, 900, 200), (5, 21, 5, 900, 200),                            # two quests: too few for a leg
            (6, 10, 7, 50, 200), (7, 10, 7, 50, 200), (8, 12, 7, 50, 200)]
    legs = {(g["zone"], g["lo"]): g for g in QR.build_legs(rows, XP)}
    assert sorted(legs) == [(5, 10), (7, 10)]
    assert legs[(5, 10)]["quests"] == [1, 2, 3] and legs[(5, 10)]["perLevel"] == int(300 / 0.6)


def test_route_takes_the_best_gold_per_level_you_can_do_now():
    legs = [{"zone": "A", "lo": 10, "hi": 12, "quests": [1], "gold": 100, "xp": 1000, "perLevel": 100},
            {"zone": "B", "lo": 10, "hi": 12, "quests": [2], "gold": 500, "xp": 1000, "perLevel": 500},
            {"zone": "C", "lo": 15, "hi": 17, "quests": [3], "gold": 900, "xp": 3000, "perLevel": 300}]
    r = QR.plan_route(legs, 10, 16, XP)
    assert [g["zone"] for g in r] == ["B", "A", "C"]       # B pays most at 10; C waits until you're 13+
    assert r[0]["startLevel"] == 10 and r[0]["endLevel"] == 11 and r[-1]["endLevel"] == 16


def test_inside_a_leg_quests_follow_the_walk_and_prerequisites_come_first():
    quests = {1: {"lvl": 10, "start": {"n": [100]}}, 2: {"lvl": 10, "start": {"n": [101]}, "pre": [3]},
              3: {"lvl": 11, "start": {"n": [102]}}, 4: {"lvl": 10, "start": {"n": [100]}}}
    npcs = {100: {"spawns": {5: [(50.0, 50.0)]}}, 101: {"spawns": {5: [(52.0, 50.0)]}}, 102: {"spawns": {5: [(90.0, 90.0)]}}}
    order = QD._walk([1, 2, 3, 4], 5, quests, npcs)
    assert order[:2] == [1, 4]                              # the hub (two quests from one giver) first
    assert order.index(3) < order.index(2)                  # 2 needs 3, though its giver is nearer


def test_quests_of_the_other_faction_are_left_out_in_game():
    from tests.test_quests import DB, SETUP, load_addon
    db = {**DB, "quests": {**DB["quests"]}}
    q = dict(next(iter(db["quests"].values())))
    q["races"] = 1          # human only
    db["quests"][999] = {**q, "name": "Alliance Errand"}
    L, ns = load_addon(None, setup=SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.Quest(999)["races"] == 1
    assert not ns.QuestEligible(ns.Quest(999), 30)          # the mock player is an orc (race 2)
