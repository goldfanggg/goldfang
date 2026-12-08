"""Downstairs, upstairs, and NPCs who walk a route (2026-11-27, the owner: the Captured Scarlet Zealot is in the cellar of
the Brill inn and couldn't be found; Deathguard Bartholomew walks round Brill while the arrow pointed at one spot)."""
import math
import sqlite3

import pytest

from wowgold import classicdb as C
from wowgold import floors as F
from wowgold import questdb as QD
from tests.test_quests import DB


# ------------------------------------------------------------------------------------------- floors (wowgold.floors)

def _town(z0=34.0, slope=(0.0, 0.0), n=10, r=30.0, kinds=8):
    """ground spawns round (0, 0): a ring of NPCs and objects on a plane through z0"""
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        for rr in (r * 0.3, r * 0.7):
            x, y = rr * math.cos(a), rr * math.sin(a)
            out.append(("n", 100 + (i % kinds), 0, x, y, z0 + slope[0] * x + slope[1] * y))
    return out


def test_a_spawn_well_under_the_ground_round_it_is_downstairs_and_one_over_it_upstairs():
    ground = _town()
    cellar = [("n", 1, 0, 2.0, 1.0, 27.0)]            # 7 yards under the inn's floor (the Brill inn's cellar)
    upper = [("n", 2, 0, -2.0, 1.0, 41.0)]            # 7 over it: the trainers' floor
    bar = [("n", 3, 0, 1.0, -2.0, 34.3)]              # the innkeeper, on the ground
    got = F.floors(cellar + upper + bar, ground + cellar + upper + bar)
    assert got == {("n", 1): -1, ("n", 2): 1}


def test_a_hillside_is_never_a_floor():
    # the ground climbs 0.3 yards a yard: a spawn on the slope 6 yards over the ground 20 yards off is on it
    ground = _town(slope=(0.3, 0.0))
    on_hill = [("n", 1, 0, 0.0, 0.0, 34.0)]
    assert F.floors(on_hill, ground) == {}
    # too steep to say (a cliff): nothing
    steep = _town(slope=(0.8, 0.0))
    assert F.floors([("n", 1, 0, 0.0, 0.0, 26.0)], steep) == {}


def test_a_terrace_or_another_ring_of_a_city_is_not_upstairs():
    ground = _town()
    # 15 yards up: more than a floor or two (Undercity's rings, a mesa)
    assert F.floors([("n", 1, 0, 0.0, 0.0, 49.0)], ground) == {}
    # its own level busier than the ground: two decks, neither the ground (Booty Bay)
    deck = [("n", 200 + i, 0, 3.0 * math.cos(i), 3.0 * math.sin(i), 41.0) for i in range(30)]
    assert F.floors([("n", 1, 0, 0.0, 0.0, 41.0)], ground + deck) == {}
    # too few spawns round it to know the ground
    assert F.floors([("n", 1, 0, 0.0, 0.0, 27.0)], ground[:4]) == {}


def test_every_spawn_must_agree_and_a_camp_isnt_judged():
    ground = _town() + [("n", 150 + i, 0, 1000 + 3 * i, 2.0, 50.0) for i in range(12)] + \
        [("n", 160 + i, 0, 1000 - 3 * i, -9.0, 50.0) for i in range(12)]
    two = [("n", 1, 0, 2.0, 1.0, 27.0), ("n", 1, 0, 1000.0, 0.0, 50.0)]   # a cellar and out in the open
    assert F.floors(two, ground) == {}
    camp = [("n", 9, 0, float(i), 0.0, 27.0) for i in range(F.MAX_SPAWNS + 1)]
    assert F.floors(camp, ground) == {}


def test_the_ground_is_what_stands_on_something():
    cols = {"creature": ["guid", "id", "map", "position_x", "position_y", "position_z"],
            "gameobject": ["guid", "id", "map", "position_x", "position_y", "position_z"],
            "creature_template": ["Entry", "InhabitType"], "gameobject_template": ["entry", "type"],
            "game_event_creature": ["guid", "event"], "game_event_gameobject": ["guid", "event"]}
    data = {"creature": [["1", "10", "0", "1", "2", "3"], ["2", "11", "0", "1", "2", "3"], ["3", "12", "0", "1", "2", "3"]],
            "creature_template": [["10", "1"], ["11", "4"], ["12", "3"]],                 # 11 flies
            "gameobject": [["7", "50", "0", "1", "2", "9"], ["8", "51", "0", "1", "2", "3"], ["9", "52", "0", "1", "2", "3"]],
            "gameobject_template": [["50", "5"], ["51", "7"], ["52", "3"]],               # 50 a lamp on the ceiling
            "game_event_creature": [["3", "12"]], "game_event_gameobject": [["9", "2"]]}  # an event's spawns
    assert sorted((k, i) for k, i, *_ in F.ground_points(data, cols)) == [("n", 10), ("o", 51)]
    assert sorted((k, i) for k, i, *_ in F.all_spawns(data, cols)) == [("n", 10), ("n", 11), ("n", 12), ("o", 51), ("o", 52)]


# ------------------------------------------------------------------------------------------- the routes NPCs walk

def test_a_walk_is_a_one_spawn_npc_on_its_usual_route():
    cols = {"creature": ["guid", "id", "map", "position_x", "position_y", "MovementType"],
            "creature_movement": ["Id", "Point", "PositionX", "PositionY"],
            "creature_movement_template": ["Entry", "PathId", "Point", "PositionX", "PositionY"]}
    data = {"creature": [["1", "10", "0", "0", "0", "2"],     # walks its own waypoints
                         ["2", "11", "0", "0", "0", "2"],     # walks its kind's
                         ["3", "12", "0", "0", "0", "0"],     # stands (an escort's script has a route)
                         ["4", "13", "0", "0", "0", "2"],     # paces by its stall
                         ["5", "14", "0", "0", "0", "2"], ["6", "14", "0", "50", "0", "2"]],   # two of it
            "creature_movement": [["1", "2", "40", "0"], ["1", "1", "0", "0"], ["1", "3", "40", "40"],
                                  ["4", "1", "0", "0"], ["4", "2", "3", "2"]],
            "creature_movement_template": [["11", "0", "1", "0", "0"], ["11", "0", "2", "0", "30"],
                                           ["11", "1", "1", "500", "500"], ["11", "1", "2", "600", "600"],
                                           ["12", "0", "1", "0", "0"], ["12", "0", "2", "90", "0"],
                                           ["14", "0", "1", "0", "0"], ["14", "0", "2", "90", "0"]]}
    w = C.walks(data, cols)
    assert sorted(w) == [10, 11]
    assert w[10][3] == [(0.0, 0.0), (40.0, 0.0), (40.0, 40.0)]   # in its waypoints' order
    assert w[11][3] == [(0.0, 0.0), (0.0, 30.0)]                  # (its usual path, not a script's)


def _classic_con():
    con = sqlite3.connect(":memory:")
    con.executescript(C.SCHEMA)
    return con


def test_classics_floors_go_on_the_npcs_and_objects_of_the_same_name():
    con = _classic_con()
    con.executemany("INSERT INTO classic_floor VALUES (?,?,?,?)",
                    [("n", 10, -1, "Cliffwatcher Longhorn"), ("n", 11, 1, "Someone Else"), ("o", 5, 1, "Locked Cabinet")])
    npcs = {10: {"name": "Cliffwatcher Longhorn", "spawns": {}}, 11: {"name": "Thork", "spawns": {}}}
    objects = {5: {"name": "Locked Cabinet", "spawns": {}}}
    QD._classic_places(con, npcs, objects, {10: "Cliffwatcher Longhorn", 11: "Thork"}, {5: "Locked Cabinet"}, set())
    assert npcs[10]["fl"] == -1 and "fl" not in npcs[11]          # (Forever's 11 is another NPC: left alone)
    assert objects[5]["fl"] == 1


def _frame(zone=400):
    """NPCs with one spawn in both datas, the zone's map 1000 x 800 yards: x% = (2000 - world y) / 10,
    y% = (3000 - world x) / 8"""
    pairs, npcs, one = [], {}, []
    for i in range(10):
        wx, wy = 2500 + 37 * i, 1300 + 53 * i
        px, py = (2000 - wy) / 10, (3000 - wx) / 8
        npcs[500 + i] = {"name": f"n{i}", "spawns": {zone: [(round(px, 1), round(py, 1))]}}
        one.append((500 + i, 0, wx, wy))
        pairs.append((zone, px, py, 0, wx, wy))
    return pairs, npcs, one


def test_a_zones_map_is_lined_up_with_world_yards_and_one_moved_on_forever_set_aside():
    pairs, _, _ = _frame()
    pairs.append((400, 10.0, 10.0, 0, 2600, 1400))                 # an NPC Forever moved
    m, (a, b), (c, d) = QD.zone_frames(pairs)[400]
    assert m == 0 and abs(a + 0.1) < 1e-6 and abs(b - 200) < 1e-3 and abs(c + 0.125) < 1e-6 and abs(d - 375) < 1e-3
    assert QD.zone_frames(pairs[:5]) == {}                           # too few to go by


def test_a_quest_giver_without_a_route_in_the_quest_data_gets_classics_on_the_map():
    pairs, npcs, one = _frame()
    con = _classic_con()
    con.executemany("INSERT INTO classic_spawn1 VALUES (?,?,?,?)", one + [(10, 0, 2600, 1500)])
    # Cliffwatcher Longhorn stands at world (2600, 1500): map 50, 50; walks 40 yards each way
    con.execute("INSERT INTO classic_walk VALUES (10, 0, 2600, 1500, '2600.0,1500.0;2600.0,1460.0;2560.0,1460.0;2560.0,1500.0', 'x')")
    con.execute("INSERT INTO classic_walk VALUES (11, 0, 2600, 1500, '2600.0,1500.0;2600.0,1460.0', 'x')")
    npcs[10] = {"name": "Cliffwatcher Longhorn", "spawns": {400: [(50.0, 50.0)]}}
    npcs[11] = {"name": "Moved", "spawns": {400: [(80.0, 20.0)]}}   # (Forever has it elsewhere: not Classic's walk)
    QD._classic_places(con, npcs, {}, {}, {}, set())
    assert npcs[10]["path"] == {400: [(50.0, 50.0), (54.0, 50.0), (54.0, 55.0), (50.0, 55.0)]}
    assert "path" not in npcs[11]
    # one the quest data has a route for keeps its own
    npcs[10] = {"name": "Cliffwatcher Longhorn", "spawns": {400: [(50.0, 50.0)]}, "path": {400: [(1.0, 1.0), (9.0, 9.0)]}}
    QD._classic_places(con, npcs, {}, {}, {}, set())
    assert npcs[10]["path"] == {400: [(1.0, 1.0), (9.0, 9.0)]}
    # a mob to kill with one spawn gets its route too (2026-12-06 in game, the owner waiting at Hezrul Bloodmark's spot:
    # "does this guy actually spawn here? I've been here a while"; he walks a loop round the Lushwater Oasis)
    npcs[10] = {"name": "Hezrul Bloodmark", "spawns": {400: [(50.0, 50.0)]}}
    QD._classic_places(con, npcs, {}, {}, {}, {10})
    assert npcs[10]["path"] == {400: [(50.0, 50.0), (54.0, 50.0), (54.0, 55.0), (50.0, 55.0)]}


def test_quests_lua_carries_the_floors():
    npcs = {**DB["npcs"], 10: {**DB["npcs"][10], "fl": -1}, 11: {**DB["npcs"][11], "fl": 1}}
    out = QD.render(dict(DB, npcs=npcs, objects={5: {"name": "Locked Cabinet", "zone": 400, "spawns": {400: [(1.0, 2.0)]}, "fl": 1},
                                                  6: {"name": "Crate", "zone": 400, "spawns": {400: [(1.0, 2.0)]}}}), 0)
    assert "10=Cliffwatcher Longhorn\t30\t30\t400\tH\t400:45.7,50.7\t\td\\n" in out
    assert "11=Thork\t42\t42\t17\tH\t17:51.5,30.9\t\tu\\n" in out
    assert "5=Locked Cabinet\t400\t400:1,2\tu\\n" in out and "6=Crate\t400\t400:1,2\\n" in out


def test_the_real_data_finds_the_brill_cellar():
    # the cmangos dump (data/cmangos, git-ignored): the Captured Scarlet Zealot is downstairs, the trainers over the bar
    # upstairs, the innkeeper on the ground; Deathguard Bartholomew walks round Brill
    path = C.dump_path()
    if not path:
        pytest.skip("no Classic dump here")
    data, cols = C._read(path, {"creature", "gameobject", "creature_template", "gameobject_template", "game_event_creature",
                                "game_event_gameobject", "creature_movement", "creature_movement_template"})
    got = F.floors(F.all_spawns(data, cols), F.ground_points(data, cols))
    assert got.get(("n", 1931)) == -1            # Captured Scarlet Zealot
    assert got.get(("n", 2128)) == 1             # Cain Firesong, upstairs in the inn
    assert ("n", 5688) not in got                # Innkeeper Renee
    assert 200 < len(got) < 1500, len(got)       # (a few hundred of Classic's ~13,000 things: not every hillside)
    assert 1742 in C.walks(data, cols)           # Deathguard Bartholomew


# ------------------------------------------------------------------------------------------- in game

lupa = pytest.importorskip("lupa.lua51")


def _boot(npc10):
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    from tests.test_guide import SETUP, asked
    db = dict(DB, npcs={**DB["npcs"], 10: {**DB["npcs"][10], **npc10}}, maps={400: 1441, 17: 1413},
              steps={"H": "z400 a100 c100 t100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def _plain(s):
    import re
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s or "")


def _arrow(L, ns, px, py):
    L.execute(f"MOCK.px, MOCK.py = {px}, {py}")
    ns.GuideInvalidate()
    ns.GuideChanged()
    ns.ArrowUpdate()
    return _plain(L.eval("GoldfangArrow.dist:GetText()")), _plain(L.eval("GoldfangArrow.text:GetText()"))


def test_a_quest_giver_downstairs_is_said_to_be_on_the_arrow_the_next_box_and_the_hover():
    L, ns = _boot({"fl": -1})
    dist, _ = _arrow(L, ns, 0.40, 0.45)
    assert dist.endswith("\nCliffwatcher Longhorn (downstairs)")
    step = ns.GuideSteps(1)[1]
    assert step.where.floor == "d" and "Cliffwatcher Longhorn (downstairs)" in ns.NextWhere(step)
    assert "Downstairs: in a cellar or a lower floor" in list(ns.ArrowTip().values())
    # over the spot (the bar over the cellar): you're here, and the stairs
    dist, text = _arrow(L, ns, 0.457, 0.507)
    assert dist.startswith("You're here") and text == "downstairs: take the stairs down"
    # upstairs
    L2, ns2 = _boot({"fl": 1})
    assert _arrow(L2, ns2, 0.457, 0.507)[1] == "upstairs: take the stairs up"
    assert "(upstairs)" in ns2.NextWhere(ns2.GuideSteps(1)[1])
    # on the ground: nothing said
    L3, ns3 = _boot({})
    assert _arrow(L3, ns3, 0.457, 0.507) == ("You're here\nCliffwatcher Longhorn", "")


SQUARE = {400: [(45.0, 40.0), (55.0, 40.0), (55.0, 50.0), (45.0, 50.0)]}   # (the test map: 10 yards a percent)


def test_round_a_loop_the_arrow_points_at_the_route_then_along_it_against_their_way():
    L, ns = _boot({"path": SQUARE})
    L.execute("MOCK.px, MOCK.py = 0.50, 0.20")
    ns.GuideInvalidate()
    w = ns.GuideSteps(1)[1].where
    assert w.walks and w.route.loops and (w.x, w.y) == (50.0, 40.0)        # 200 yards off: its nearest point
    p, on, d = ns.RouteAim(w)
    assert not on and (p.x, p.y) == (50.0, 40.0) and abs(d - 200) < 1e-6
    dist, _ = _arrow(L, ns, 0.50, 0.20)
    assert dist == "200 yd · ~30 s\nCliffwatcher Longhorn (walks a loop)"
    # 10 yards from it: 25 yards along it against the way it's walked (45,40 -> 55,40 -> ...: back towards 45, 40)
    L.execute("MOCK.px, MOCK.py = 0.50, 0.39")
    p, on, _ = ns.RouteAim(w)
    assert on and abs(p.x - 47.5) < 1e-6 and abs(p.y - 40.0) < 1e-6
    # round the corner: 25 yards back from 46, 40 is 1 yard to the corner, then 1.5 percent down its last side
    L.execute("MOCK.px, MOCK.py = 0.46, 0.40")
    p, on, _ = ns.RouteAim(w)
    assert on and abs(p.x - 45.0) < 1e-6 and abs(p.y - 41.5) < 1e-6
    dist, text = _arrow(L, ns, 0.50, 0.39)
    assert dist == "On their path\nCliffwatcher Longhorn (walks a loop)" and text == "follow the arrow to meet them"
    assert any("Walks a loop: the arrow takes you against their direction" in t for t in ns.ArrowTip().values())


def test_up_and_down_a_path_the_arrow_goes_to_its_far_end_and_back():
    L, ns = _boot({"path": {400: [(45.0, 40.0), (45.0, 50.0), (45.0, 60.0)]}})
    L.execute("MOCK.px, MOCK.py = 0.46, 0.42")
    ns.GuideInvalidate()
    w = ns.GuideSteps(1)[1].where
    assert not w.route.loops
    p, on, _ = ns.RouteAim(w)
    assert on and (p.x, abs(p.y - 44.5) < 1e-6) == (45.0, True)             # towards the far end
    L.execute("MOCK.px, MOCK.py = 0.46, 0.598")                             # at it: back
    p, on, _ = ns.RouteAim(w)
    assert on and abs(p.y - 57.3) < 1e-6
    L.execute("MOCK.px, MOCK.py = 0.46, 0.50")                              # halfway back: still back
    p, on, _ = ns.RouteAim(w)
    assert abs(p.y - 47.5) < 1e-6
    assert _arrow(L, ns, 0.46, 0.50)[1] == "follow the arrow to meet them"


def test_the_map_draws_the_route_the_step_npc_walks():
    L, ns = _boot({"path": SQUARE})
    L.execute("MOCK.px, MOCK.py = 0.50, 0.20")
    ns.GuideInvalidate()
    steps = len(list(ns.GuideMapPoints(1441).values()))
    nl, _, _ = ns.DrawGuideMap(L.eval("CreateFrame('Frame')"), 1441, 1000, 1000, 1)
    assert nl == steps + 4                       # the line to each step, and the loop's four sides
    L2, ns2 = _boot({})
    L2.execute("MOCK.px, MOCK.py = 0.50, 0.20")
    ns2.GuideInvalidate()
    assert ns2.DrawGuideMap(L2.eval("CreateFrame('Frame')"), 1441, 1000, 1000, 1)[0] == steps


def test_a_named_mob_that_walks_a_loop_is_looked_for_along_it():
    # Hezrul Bloodmark walks a loop round the oasis; the arrow went to the one spot he starts at
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    from tests.test_guide import SETUP, asked, _q
    npcs = {**DB["npcs"], 21: {"name": "Hezrul Bloodmark", "min": 19, "max": 19, "zone": 400, "f": None,
                               "spawns": {400: [(45.0, 40.0)]}, "path": SQUARE}}
    quests = {**DB["quests"], 100: _q("Hezrul Bloodmark", 25, 10, obj={"n": [21]}, counts={21: 1})}
    db = dict(DB, npcs=npcs, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.log = { { id = 100, title = 'Hezrul Bloodmark', complete = false, "
              "objs = { { text = 'Hezrul Bloodmark slain: 0/1', finished = false } } } }")
    L.execute("MOCK.px, MOCK.py = 0.50, 0.20")
    ns.GuideInvalidate()
    st = ns.GuideSteps(1)[1]
    assert st.st.k == "c" and st.where.walks and st.where.route.loops
    assert (st.where.x, st.where.y) == (50.0, 40.0)                          # (the nearest point of his loop)
