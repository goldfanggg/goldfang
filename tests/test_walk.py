"""Where you can walk (2026-12-01, the owner, sent from the Barrens' edge to Frang in the Valley of Trials, 848 yards in a
straight line over the mountains: "this is dumb"; then "what ever we can do without user data we should"). Walk.lua over
WalkData.lua (tools/terrain.py, from WoW Forever's own terrain)."""
import math
import re
from pathlib import Path

import pytest
lupa = pytest.importorskip("lupa.lua51")

ADDON = Path(__file__).resolve().parents[1] / "addon" / "Goldfang"
ME = (-818.4, -3401.4)                  # the owner's spot: Durotar 27.2, 74.5, by the Southfury
FRANG = (-639.344, -4230.19)            # Valley of Trials
TARSHAW = (311.352, -4827.79)           # Razor Hill
SOREK = (1970.95, -4808.17)             # Orgrimmar


def lua():
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    ns = L.eval("{}")
    load = L.eval("function(code, ns) return loadstring(code)('Goldfang', ns) end")
    for f in ("WalkData.lua", "Walk.lua"):
        load((ADDON / f).read_text(encoding="utf-8"), ns)
    return L, ns


def test_the_real_walk_goes_round_the_mountains():
    L, ns = lua()
    t = L.table_from([L.table_from([FRANG[0], FRANG[1]]), L.table_from([TARSHAW[0], TARSHAW[1]]),
                      L.table_from([SOREK[0], SOREK[1]])])
    out = ns.WalkFrom(1, ME[0], ME[1], t, 10000)
    frang, tarshaw, sorek = out[1], out[2], out[3]
    straight = math.dist(ME, FRANG)
    assert straight < 900 and frang > 2 * straight            # (848 yards straight, about 2,400 round the mountains)
    assert tarshaw < frang < sorek                            # Razor Hill is the nearest on foot
    assert 1800 < tarshaw < 2300


def test_no_walking_map_or_no_way_says_so():
    L, ns = lua()
    assert ns.WalkFrom(530, 0, 0, L.table_from([L.table_from([1, 1])])) is None      # (a continent it hasn't)
    far = ns.WalkFrom(1, ME[0], ME[1], L.table_from([L.table_from([SOREK[0], SOREK[1]])]), 500)
    assert far is not None and far[1] is None                                       # (not within 500 yards)


def test_the_nearest_trainer_is_the_nearest_on_foot():
    # the owner's case in the addon: three warrior trainers, Frang the nearest in a straight line
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP, walk=True)
    places = {"Frang": FRANG, "Tarshaw Jaggedscar": TARSHAW, "Sorek": SOREK}
    L.execute("MOCK.world = {}")
    for i, (name, (x, y)) in enumerate(places.items()):
        L.execute(f"MOCK.world[{i + 1}] = {{ name = '{name}', x = {x}, y = {y} }}")
    L.eval("""function(ns, mx, my)
      ns.ServiceList = function()
        local out = {}
        for i, w in ipairs(MOCK.world) do out[i] = { id = i, name = w.name, spawns = { [14] = { i, i } } } end
        return out
      end
      local function placeOf(t) return MOCK.world[t.x] end
      ns.WorldPos = function(t) local w = placeOf(t); return 1, w.x, w.y end
      ns.PlayerWorld = function() return 1, mx, my end
      ns.ArrowBearing = function(t) local w = placeOf(t); return math.sqrt((w.x - mx) ^ 2 + (w.y - my) ^ 2) end
    end""")(ns, ME[0], ME[1])
    best, yards = ns.NearestService("ClassWarrior")
    assert best.who == "Frang"                     # (the straight line's nearest while the walk is worked out, a frame at a time)
    ns.WalkPump(math.inf)
    best, yards = ns.NearestService("ClassWarrior")
    assert best.who == "Tarshaw Jaggedscar" and 1800 < yards < 2300     # (not Frang, 848 yards over the mountains)


def test_the_nearest_service_is_searched_again_only_once_you_have_moved_on():
    # 2026-12-12, the owner's Goldfang Perf in Hillsbrad: "Walking routes" ~120 slices of searching after every fight. The
    # answer was kept by the 100-yard square you were in and for 30 seconds: a step over a square's edge in a fight, or
    # the next fight half a minute on, searched again. Now: within 250 yards of where it was worked out (or 25% of the
    # walk), 5 minutes
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP, walk=True)
    places = {"Frang": FRANG, "Tarshaw Jaggedscar": TARSHAW, "Sorek": SOREK}
    L.execute("MOCK.world = {}; MOCK.t = 100; GetTime = function() return MOCK.t end; MOCK.searches = 0")
    for i, (name, (x, y)) in enumerate(places.items()):
        L.execute(f"MOCK.world[{i + 1}] = {{ name = '{name}', x = {x}, y = {y} }}")
    L.eval("""function(ns, mx, my)
      MOCK.mx, MOCK.my = mx, my
      ns.ServiceList = function()
        local out = {}
        for i, w in ipairs(MOCK.world) do out[i] = { id = i, name = w.name, spawns = { [14] = { i, i } } } end
        return out
      end
      local function placeOf(t) return MOCK.world[t.x] end
      ns.WorldPos = function(t) local w = placeOf(t); return 1, w.x, w.y end
      ns.PlayerWorld = function() return 1, MOCK.mx, MOCK.my end
      ns.ArrowBearing = function(t) local w = placeOf(t); return math.sqrt((w.x - MOCK.mx) ^ 2 + (w.y - MOCK.my) ^ 2) end
      local later = ns.WalkLater
      ns.WalkLater = function(key, ...) if key:sub(1, 4) == "svc:" then MOCK.searches = MOCK.searches + 1 end return later(key, ...) end
    end""")(ns, ME[0], ME[1])
    ns.NearestService("ClassWarrior")
    ns.WalkPump(math.inf)
    assert L.eval("MOCK.searches") == 1
    # 60 yards on, over a 100-yard square's edge, and 40 seconds later: the same answer, no search
    L.execute(f"MOCK.mx = {math.floor(ME[0] / 100) * 100 - 1}; MOCK.t = 140")
    best, yards = ns.NearestService("ClassWarrior")
    assert best.who == "Tarshaw Jaggedscar" and L.eval("MOCK.searches") == 1
    # 400 yards on, under 25% of the ~2,000-yard walk: still the same (2026-12-15: 250 yards or 25%, was 100 or 15%)
    L.execute(f"MOCK.mx = {ME[0] - 400}")
    ns.NearestService("ClassWarrior")
    assert L.eval("MOCK.searches") == 1
    # 600 yards on (past 25% of it): searched again
    L.execute(f"MOCK.mx = {ME[0] - 600}")
    ns.NearestService("ClassWarrior")
    assert L.eval("MOCK.searches") == 2
    # back where it was worked out, 5 minutes on: again
    ns.WalkPump(math.inf)
    L.execute(f"MOCK.mx = {ME[0] - 600}; MOCK.t = 140 + 301")
    ns.NearestService("ClassWarrior")
    assert L.eval("MOCK.searches") == 3

def test_the_way_round_is_the_walk_and_the_arrow_points_along_it():
    # stage 3 (2026-12-01): from the Barrens' edge to Frang the straight line crosses the Valley of Trials' walls
    L, ns = lua()
    path, length = ns.WalkPath(1, ME[0], ME[1], FRANG[0], FRANG[1])
    walked = ns.WalkFrom(1, ME[0], ME[1], L.table_from([L.table_from([FRANG[0], FRANG[1]])]), 10000)[1]
    assert abs(length - walked) < 1 and len(path) > 10
    assert tuple(path[1].values()) == ME and tuple(path[len(path)].values()) == FRANG   # (from you to it)


def test_the_arrow_goes_the_way_round_when_its_much_longer():
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP, walk=True)
    L.execute("MOCK.t = 100; GetTime = function() return MOCK.t end")
    L.eval("""function(ns, mx, my, fx, fy)
      ns.PlayerWorld = function() return 1, mx, my end
      ns.WorldPos = function(t) if t.frang then return 1, fx, fy end return 1, t.n, t.w end
    end""")(ns, ME[0], ME[1], FRANG[0], FRANG[1])
    assert ns.ArrowTerrainVia(L.table_from({"frang": True})) is None      # (straight at it while the way is worked out)
    ns.WalkPump(math.inf)
    via = ns.ArrowTerrainVia(L.table_from({"frang": True}))
    assert via is not None and via.kind == "terrain" and via.total > 2 * math.dist(ME, FRANG)
    vx, vy = via.world[2], via.world[3]
    assert 100 < math.dist(ME, (vx, vy)) < 200                          # (about ROUND_LOOK along it)
    # near enough straight (Razor Hill): no way round, the arrow points at it (a moment after: one search a half second)
    L.eval("function(ns, x, y) ns.WorldPos = function(t) return 1, x, y end end")(ns, TARSHAW[0], TARSHAW[1])
    L.execute("MOCK.t = 101")
    assert ns.ArrowTerrainVia(L.table_from({"n": 0})) is None
    # (back to Frang the same moment, Razor Hill's search not done: Frang's own way still, never Razor Hill's)
    L.eval("function(ns, x, y) ns.WorldPos = function(t) return 1, x, y end end")(ns, FRANG[0], FRANG[1])
    back = ns.ArrowTerrainVia(L.table_from({"n": 0}))
    assert back is not None and abs(back.total - via.total) < 1
    L.execute("MOCK.t = 102")
    ns.WalkPump(math.inf)                                              # (Razor Hill's search done: Frang's way kept)
    assert ns.ArrowTerrainVia(L.table_from({"n": 0})).kind == "terrain"


def test_a_long_search_runs_a_frame_at_a_time():
    # 2026-12-02 in game, the owner: "the latest releases ... are making me stutter" (360-380 ms frames in the profiler):
    # a search to its limit took 130 ms at once; now each frame gives it 2 ms and it carries on in the next
    L, ns = lua()
    far = L.table_from([L.table_from([-7000.0, -3000.0])])           # (nothing within the limit: the whole search)
    whole = ns.WalkFrom(1, ME[0], ME[1], far, 8000)
    run = L.eval("function(ns, f, x, y) return function() return ns.WalkFrom(1, x, y, f, 8000) end end")(ns, far, ME[0], ME[1])
    # (asked again from the same spot: the search kept, 2026-12-04: one frame)
    assert ns.WalkLater("t", run, None)
    ns.WalkPump(2)
    assert not ns.WalkBusy("t")
    ns.WalkFieldsDrop()                                              # (a fresh one: the whole way, a frame at a time)
    assert ns.WalkLater("t", run, None) and not ns.WalkLater("t", run, None)   # (one at a time a key)
    took, clock = [], L.eval("os.clock")
    while ns.WalkBusy("t"):
        t0 = clock()
        ns.WalkPump(2)
        took.append((clock() - t0) * 1000)
    # (a frame's share, and a little over at most. The clock is the wall's: on a busy PC another program can hold up a
    # frame or two, 2026-12-22, so nine in ten are judged)
    assert len(took) > 5 and len(whole) == 0
    assert sorted(took)[len(took) * 9 // 10] < 15



def test_one_search_from_where_you_stand_answers_every_question_as_a_fresh_one_would():
    # 2026-12-04, the owner: "Look for other methods like the pathing where the same processes can be consolidated":
    # the travel times and the nearest-service lookups each searched from you again; now one search per cell you stand
    # on is kept and carried on. Its answers must be the old search's exactly, whatever was asked before and how far
    import random
    L, ns = lua()
    rnd = random.Random(1204)
    spots = [ME, FRANG, TARSHAW, SOREK]
    for trial in range(40):
        if trial % 10 == 0:
            ns.WalkFieldsDrop()
        src = rnd.choice(spots)
        sx, sy = src[0] + rnd.uniform(-60, 60), src[1] + rnd.uniform(-60, 60)
        pts = [(x + rnd.uniform(-900, 900), y + rnd.uniform(-900, 900)) for x, y in rnd.sample(spots, rnd.randint(1, 4))]
        t = L.table_from([L.table_from(list(p)) for p in pts])
        limit = rnd.choice([300, 800, 1500, 4000, 8000])
        got = dict(ns.WalkFrom(1, sx, sy, t, limit).items())
        want = dict(ns.WalkFromFresh(1, sx, sy, t, limit).items())
        assert got == want, (trial, limit, got, want)
    assert ns.WalkFieldsKept() <= 2


def test_the_shared_search_is_carried_on_a_frame_at_a_time_by_whichever_question_comes():
    L, ns = lua()
    far = L.table_from([L.table_from([SOREK[0], SOREK[1]])])
    near = L.table_from([L.table_from([FRANG[0], FRANG[1]])])
    want_far = dict(ns.WalkFromFresh(1, ME[0], ME[1], far, 8000).items())
    want_near = dict(ns.WalkFromFresh(1, ME[0], ME[1], near, 8000).items())
    got = {}
    run = L.eval("function(ns, f, x, y) return function() return ns.WalkFrom(1, x, y, f, 8000) end end")
    keep = L.eval("function(t, k) return function(r) t[k] = r end end")
    box = L.table()
    assert ns.WalkLater("far", run(ns, far, ME[0], ME[1]), keep(box, "far"))
    ns.WalkPump(0.5)                                                   # (part of the way)
    # a question meanwhile, all at once (not a frame at a time): it carries the same search on
    assert dict(ns.WalkFrom(1, ME[0], ME[1], near, 8000).items()) == want_near
    ns.WalkPump(math.inf)
    got = dict(box["far"].items())
    assert got == want_far


BARRENS_WEST = (-820.0, -1800.0)        # the Barrens, by the Wailing Caverns' latitude
SUN_ROCK = (930.0, 951.0)               # Sun Rock Retreat, Stonetalon


def test_a_straight_line_over_a_ridge_is_not_open_and_the_arrow_takes_the_way_round():
    """2026-12-05 in game, the owner, the way to Stonetalon drawn straight west from the Barrens over the hills: "there
    is no path here through that mountain". The walking map had the canyon to the north (3,650 yd against 3,260 in a
    straight line), but a walk under 1.25 times the line was drawn as the line, and a leg over 3,000 yd never searched.
    Now a line that crosses ground you can't walk (WalkLineOpen) is drawn along the walk, for legs to 6,000 yd"""
    L, ns = lua()
    assert ns.WalkLineOpen(1, *BARRENS_WEST, *SUN_ROCK) is False
    assert ns.WalkLineOpen(1, *ME, *FRANG) is False                       # (the Valley of Trials' walls)
    assert ns.WalkLineOpen(1, -820.0, -1800.0, -1200.0, -2200.0) is True  # (the Barrens' open plain)
    assert ns.WalkLineOpen(530, 0, 0, 1, 1) is None                       # (no walking map there)
    walked = ns.WalkFrom(1, *BARRENS_WEST, L.table_from([L.table_from(list(SUN_ROCK))]), 10000)[1]
    straight = math.dist(BARRENS_WEST, SUN_ROCK)
    assert straight > 3000 and walked < 1.25 * straight                   # (not much longer: drawn straight before)
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP, walk=True)
    L.execute("MOCK.t = 100; GetTime = function() return MOCK.t end")
    L.eval("""function(ns, mx, my, fx, fy)
      ns.PlayerWorld = function() return 1, mx, my end
      ns.WorldPos = function(t) return 1, fx, fy end
    end""")(ns, *BARRENS_WEST, *SUN_ROCK)
    ns.ArrowTerrainVia(L.table_from({"n": 0}))
    ns.WalkPump(math.inf)
    via = ns.ArrowTerrainVia(L.table_from({"n": 0}))
    # (the drawn line's own yards, up to 8% under the search's count from cell to cell: tests/test_arrow_walk.py)
    assert via is not None and via.kind == "terrain" and straight < via.total <= walked and walked / via.total < 1.0825


def _mulgore(x, y):   # (Mulgore's map percent to world yards)
    return (-272.9 - 2437.5 * y / 100, 2047.9 - 5137.5 * x / 100)


TB_FOOT = _mulgore(44, 30)              # below Thunder Bluff's lifts
HEZRUL = (-1167.06, -2042.27)           # Hezrul Bloodmark, the Barrens 46,41


def test_no_way_over_red_rocks_ridge_to_the_barrens():
    """2026-12-06 in game, the owner in Thunder Bluff, the line to Hezrul Bloodmark drawn straight north-east over the
    ridge east of Red Rocks into the Barrens: "This TB to crossroads route is not possible". The walking map's slope was
    the height step along the grid's two axes on the terrain's outer points (a slope across them looked gentler than it
    is, and the inner points that make the real triangles were left out), and a 50-yard cell joined the ground either
    side of a cliff inside it. Now each quad's triangles' own slopes and a cell is the ground in it you can walk round
    close by (tools/terrain.py PIECES, AROUND): the way is the road past Bloodhoof Village and Mulgore's gate east.
    The owner stood in the gully east of Red Rocks (Mulgore 59.0, 27.6): "there's no path here" (2026-12-06)"""
    L, ns = lua()
    path, length = ns.WalkPath(1, *TB_FOOT, *HEZRUL)
    assert path is not None and length > 2800                             # (2,128 yd over the ridge before)
    souths = [path[i][1] for i in range(1, len(path) + 1)]
    assert min(souths) < _mulgore(50, 60)[0]                              # (south past Bloodhoof to the gate east)
    assert ns.WalkLineOpen(1, *TB_FOOT, *HEZRUL) is False
    for start in (_mulgore(55.6, 24.0), _mulgore(59.04, 27.63)):          # (Red Rocks' floor, the owner's gully)
        walked = ns.WalkFrom(1, *start, L.table_from([L.table_from([-1007.3, -1754.7])]), 20000)[1]
        assert walked is None or walked > 2 * math.dist(start, (-1007.3, -1754.7))
        assert ns.WalkLineOpen(1, *start, -1007.3, -1754.7) is False


def test_a_bridge_joins_the_ground_either_side_and_nothing_else():
    """tools/terrain.py bridge_links (2026-12-06): a model's floor over a gorge the terrain can't cross, flush with the
    ground you walk on at both ends, is a link between those two cells costing its walk; the same floor high over both
    banks (a cliff's edge either side) or reaching one bank only is no way"""
    import numpy as np
    from tools import terrain as T
    K, U = T.K, T.UNIT
    R, C = 3, 7
    P = np.ones((R * K, C * K), dtype=bool)
    P[:, 3 * K:4 * K] = False                                   # (a gorge: the middle column of cells)
    Sw = np.zeros_like(P)
    O, I = np.zeros((R * K + 1, C * K + 1), dtype=np.float32), np.zeros((R * K, C * K), dtype=np.float32)
    M, there = T.main_ground(P)
    F = T.cell_flags(P, Sw, (M, there))
    g = (0.0, 0.0, R, C, K * U, F.reshape(-1).tolist(), {})
    left, right = 1 * C + 2, 1 * C + 4
    assert T.walk_cells(g, left, (0, R - 1, 0, C - 1), {right}) == {}

    def deck(z, y0, y1):   # (a floor 16 yards wide, west y0 to y1, at height z: two faces, up)
        x0, x1 = -(K + 4) * U, -(K + 8) * U
        return np.array([[(x0, y0, z), (x1, y0, z), (x1, y1, z)], [(x0, y0, z), (x1, y1, z), (x0, y1, z)]],
                        dtype=np.float32)
    found = T.bridge_links(F, P, Sw, M, O, I, deck(0.5, -2.5 * K * U, -4.5 * K * U), 0.0, 0.0)
    assert [(a, b) for a, b, *_ in found] == [(left + 1, right + 1)]
    assert 2.0 <= found[0][2] <= 3.0                              # (its walk in cells: about 100 yards)
    assert T.bridge_links(F, P, Sw, M, O, I, deck(10.0, -2.5 * K * U, -4.5 * K * U), 0.0, 0.0) == []
    assert T.bridge_links(F, P, Sw, M, O, I, deck(0.5, -2.5 * K * U, -3.8 * K * U), 0.0, 0.0) == []


def test_a_wall_closes_every_side_a_step_crosses_diagonals_included():
    """tools/terrain.py WALLS (2026-12-06, Mulgore's rim: "goes through land you cant traverse"): a line in world yards
    closes each cell side whose center-to-center step crosses it, so no walk on the cells gets over it, not even
    corner to corner, and a gap link across it goes"""
    import numpy as np
    from tools import terrain as T
    R = C = 12
    cell = 50.0
    north, west = 0.0, 0.0
    F = np.full((R, C), 7, dtype=np.uint8)                       # (open ground, every side open)
    F[:, -1] &= ~2 & 0xFF
    F[-1, :] &= ~4 & 0xFF
    wall = [("a test wall", 1, [(10.0, -10.0), (-610.0, -610.0)])]   # (corner to corner, north-west to south-east)
    assert T.close_walls(F, north, west, cell, 1, wall) > 0
    assert T.close_walls(F, north, west, cell, 0, wall) == 0     # (another map's walls: none)
    g = (north, west, R, C, cell, F.reshape(-1).tolist(), {})
    ne, sw = 0 * C + (C - 1), (R - 1) * C + 0                    # (the corners either side of it)
    assert T.walk_cells(g, ne, (0, R - 1, 0, C - 1), {sw}) == {}
    assert T.walk_cells(g, ne, (0, R - 1, 0, C - 1), {1}) != {}  # (its own side still walks)
    links = [(ne + 1, sw + 1, 3.0), (ne + 1, ne, 3.0)]
    assert T.over_walls(links, north, west, C, cell, 1, wall) == [links[0]]


@pytest.mark.parametrize("way", __import__("tools.terrain", fromlist=["CALIBRATION"]).CALIBRATION, ids=lambda w: w[0][:40])
def test_the_ways_the_slope_was_calibrated_on(way):
    """tools/terrain.py's CALIBRATION (the ways MAX_SLOPE was chosen by) on the shipped map, as Walk.lua walks it"""
    name, cont, a, b, kind, times = way
    L, ns = lua()
    walked = ns.WalkFrom(cont, *a, L.table_from([L.table_from(list(b))]), 30000)[1]
    line = ns.WalkLineOpen(cont, *a, *b)
    straight = math.dist(a, b)
    if kind == "open":
        assert walked is not None and walked <= times * straight, (walked, straight)
    elif kind == "line":
        assert line is False and walked is not None and walked <= times * straight, (walked, straight)
    elif kind == "closed":
        assert line is False and (walked is None or walked >= times * straight), (walked, straight)


def test_a_way_that_crosses_itself_has_its_loops_cut():
    """2026-12-24, the play review: round one rock into the next and back, 135 of 7,563 drawn ways crossed themselves"""
    L, ns = lua()
    def cut(*pts):
        got = ns.WalkUntied(L.table(*(L.table(*p) for p in pts)))
        return [tuple(round(v, 1) for v in got[i].values()) for i in range(1, len(got) + 1)]
    assert cut((0, 0), (10, 0), (10, 10), (5, 10), (5, -5)) == [(0, 0), (5, 0), (5, -5)]
    assert cut((0, 0), (10, 0), (10, 10), (0, 10)) == [(0, 0), (10, 0), (10, 10), (0, 10)]        # (none: as it was)
    # two loops one after the other: both
    assert cut((0, 0), (10, 0), (10, 9), (5, 9), (5, -9), (20, -9), (20, 5), (15, 5), (15, -20)) == [
        (0, 0), (5, 0), (5, -9), (15, -9), (15, -20)]


def _corners(pts, deg=20):
    """bends sharper than deg degrees along a line of points"""
    n = 0
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        v1, v2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 and l2:
            n += math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2))))) > deg
    return n


@pytest.mark.parametrize("a, b", [(ME, FRANG), (TB_FOOT, HEZRUL), (TARSHAW, SOREK)], ids=["frang", "hezrul", "orgrimmar"])
def test_the_way_drawn_bends_where_its_walked_not_at_every_cell(a, b):
    """2026-12-06, the owner: the path lines showed square corners, stair-steps from the grid's cells. The way the arrow
    and the maps draw (WalkPath's smooth) is the fewest points it bends at, every straight line between them over cells
    you can be in and sides you can cross, a wall's included (tools/terrain.py WALLS: Mulgore's rim), bends' corners cut
    where the cut is open too; the same length (the cells' walk) and the same ends"""
    from tools import terrain as T, walk_ins
    L, ns = lua()
    cells, length = ns.WalkPath(1, *a, *b)
    way, same = ns.WalkPath(1, *a, *b, True)
    cells = [tuple(cells[i].values()) for i in range(1, len(cells) + 1)]
    way = [tuple(way[i].values()) for i in range(1, len(way) + 1)]
    assert same == length and way[0] == cells[0] == a and way[-1] == cells[-1] == b
    # (Frang: 34 cells, 11 corners -> 14, 4; 2026-12-14, the map with the models' rocks: 33 cells, 8 corners -> 13, 7,
    # two of them where a line would go by a rock's disc, 5 without the discs)
    # (2026-12-24: the points round a rock or a building's walls aren't stair steps; Orgrimmar's buildings are discs now)
    rocks = T.read_discs()[1]
    g = T.read_walkdata()[1]
    n, w, R, C, cell, _, links = g
    # (2026-12-27: a place's own way in, tools/walk_ins.py, is the ground's line at 4 yards, not the cells': points along it, its
    # corners cut, or a rock beside it gone round)
    text = (T.ROOT / "addon" / "Goldfang" / "WalkData.lua").read_text(encoding="utf-8")
    m = re.search(r'\[1\] = \{[^\r\n]*?, p = "([^"]*)"', text)
    own = [e for _, line in walk_ins.decode_ways(m[1], n, w, C, cell).values() for e in zip(line, line[1:])]

    def ins(pt):
        for (x1, y1), (x2, y2) in own:
            d = (x2 - x1) ** 2 + (y2 - y1) ** 2
            t = min(1, max(0, ((pt[0] - x1) * (x2 - x1) + (pt[1] - y1) * (y2 - y1)) / d)) if d else 0
            if math.dist(pt, (x1 + t * (x2 - x1), y1 + t * (y2 - y1))) < 10:
                return True
        return False
    plain = [p for p in way if not any(math.dist(p, k[:2]) < (k[2] + T.DISC_CLEAR) * 1.16 + 3 for k in rocks) and not ins(p)]
    assert len(plain) * 2 < len(cells) and _corners(plain) < _corners(cells)
    at = lambda pt: int((n - pt[0]) // cell) * C + int((w - pt[1]) // cell)
    for p, q in zip(way[1:-2], way[2:-1]):                                          # (the ends: your spot and the target's)
        if ins(p) and ins(q):
            continue
        if any(j == at(q) for j, _ in links.get(at(p), ())):
            continue   # (a link, a bridge or a lift: drawn straight from end to end, over what it spans; 2026-12-11, the
            # Southfury's south bridge on the way to Frang once the map closed the ridges' gaps)
        assert ns.WalkLineClear(1, *p, *q) is True
        # (between buildings closer together than their discs the way stays as the cells have it: a point in a disc)
        if not any(math.dist(e, k[:2]) < k[2] + T.DISC_CLEAR for e in (p, q) for k in rocks):
            assert ns.WalkLineOpen(1, *p, *q) is True
    walls = [w for _, m, w in T.WALLS if m == 1]
    assert not any(T._crosses(p, q, u, v) for p, q in zip(way, way[1:]) for w in walls for u, v in zip(w, w[1:]))
    assert 0.85 * length < sum(math.dist(p, q) for p, q in zip(way, way[1:])) <= length + 1


def test_a_line_drawn_never_crosses_a_cell_or_side_it_cant():
    """the straight lines the drawn way is pulled to (Walk.lua's ns.GridCross): every cell a line touches, exactly, not
    a look each third of a cell; through a corner exactly, either way round"""
    L, ns = lua()
    got = L.eval("""function(ns, r0, c0, r1, c1)
      local out = {}
      ns.GridCross(r0, c0, r1, c1, function(r, c, dr, dc) out[#out + 1] = r .. ',' .. c .. ':' .. dr .. dc; return true end)
      return table.concat(out, ' ')
    end""")
    assert got(ns, 0.5, 0.5, 0.5, 3.5) == "0,0:00 0,1:01 0,2:01 0,3:01"
    assert got(ns, 0.5, 0.5, 2.5, 2.5) == "0,0:00 1,1:11 2,2:11"                      # (corner to corner)
    assert got(ns, 0.2, 0.1, 1.9, 0.4) == "0,0:00 1,0:10"
    assert got(ns, 0.9, 0.1, 0.1, 0.9) == "0,0:00"                                    # (inside one cell)
    assert got(ns, 2.5, 2.5, 0.5, 0.2) == "2,2:00 2,1:0-1 1,1:-10 1,0:0-1 0,0:-10"     # (backwards)
    # (it stops where enter says)
    assert ns.GridCross(0.5, 0.5, 0.5, 9.5, L.eval("function(r, c) return c < 4 end")) is False


def test_the_arrow_and_the_line_go_on_from_the_piece_of_the_way_youre_on():
    """a smooth way's points are where it bends, hundreds of yards apart: you on the line between two, the nearer point
    can be behind you; the piece you're on is what's measured (the arrow points on along it, not across the bend)"""
    L, ns = lua()
    path = L.table_from([L.table_from([0, 0]), L.table_from([0, -1000]), L.table_from([-1000, -1000])])
    assert ns.WalkNearestPiece(path, 0, -600) == 1           # (600 yd past its first point, 400 short of the bend)
    assert ns.WalkNearestPiece(path, -500, -1000) == 2
    assert ns.WalkNearestPiece(path, -1100, -1000) == 3      # (past its end: its end)


def test_searches_asked_from_about_the_same_spot_start_from_one_and_share_it():
    # 2026-12-12, the speed check's camp: the nearest services and the travel clock asked a cell apart, a few seconds
    # on, each a fresh search (7 where 5 had been): asked within ORIGIN_YARDS of the last start, they start from it
    L, ns = lua()
    clock = L.eval("function(t) GetTime = function() return t end end")
    clock(100)
    ns.WalkFieldsDrop(); ns.WalkOriginsDrop()
    assert tuple(ns.WalkOrigin(1, ME[0], ME[1])) == ME                      # (the first: from where you are)
    assert tuple(ns.WalkOrigin(1, ME[0] + 40, ME[1] - 30)) == ME            # (50 yards on: the same start)
    far = (ME[0] + 400, ME[1])
    assert tuple(ns.WalkOrigin(1, *far)) == far                             # (well away: its own)
    assert tuple(ns.WalkOrigin(530, ME[0], ME[1])) == ME                    # (another continent: its own too)
    clock(140)                                                              # (past the kept search's 30 seconds)
    assert tuple(ns.WalkOrigin(1, ME[0] + 40, ME[1] - 30)) == (ME[0] + 40, ME[1] - 30)
    # and the two searches from it are one kept search, with the answers of a fresh one from there
    ns.WalkFieldsDrop(); ns.WalkOriginsDrop()
    t = L.table_from([L.table_from([FRANG[0], FRANG[1]])])
    a = ns.WalkFrom(1, *ns.WalkOrigin(1, ME[0], ME[1]), t, 8000)
    b = ns.WalkFrom(1, *ns.WalkOrigin(1, ME[0] + 40, ME[1] - 30), t, 8000)
    assert ns.WalkFieldsKept() == 1
    assert dict(a.items()) == dict(b.items()) == dict(ns.WalkFromFresh(1, ME[0], ME[1], t, 8000).items())


def test_close_by_the_arrow_goes_round_a_cliff_as_the_line_does():
    # 2026-12-13 in game, the owner 66 yards under a hilltop spot, the arrow straight up the cliff and the map's line
    # round it: "I cant scale this hill, I thought we fixed this?" Under 120 yards the arrow didn't look for a way round
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP, walk=True)
    L.execute("MOCK.t = 100; GetTime = function() return MOCK.t end")
    # a spot 40-110 yards from you across a closed cliff side, with a way round on foot; and one in the open
    # (along the way to the Valley of Trials, whose walls the straight line crosses)
    blocked = opened = origin = None
    for t in range(0, 21):
        ox, oy = ME[0] + (FRANG[0] - ME[0]) * t / 20, ME[1] + (FRANG[1] - ME[1]) * t / 20
        for r in range(40, 111, 10):
            for k in range(24):
                a = 2 * math.pi * k / 24
                x, y = ox + r * math.cos(a), oy + r * math.sin(a)
                line = ns.WalkLineOpen(1, ox, oy, x, y)
                if line is False and blocked is None and ns.WalkPath(1, ox, oy, x, y):
                    blocked, origin = (x, y), (ox, oy)
            if blocked:
                break
        if blocked:
            break
    for k in range(24):
        a = 2 * math.pi * k / 24
        x, y = origin[0] + 60 * math.cos(a), origin[1] + 60 * math.sin(a)
        if ns.WalkLineOpen(1, origin[0], origin[1], x, y) is True:
            opened = (x, y)
            break
    assert blocked and opened
    L.eval("function(ns, mx, my) ns.PlayerWorld = function() return 1, mx, my end end")(ns, *origin)
    set_target = L.eval("function(ns, x, y) ns.WorldPos = function(t) return 1, x, y end end")
    set_target(ns, *opened)
    ns.ArrowTerrainVia(L.table_from({"n": 0}))
    ns.WalkPump(math.inf)
    assert ns.ArrowTerrainVia(L.table_from({"n": 0})) is None           # (in the open: straight at it, no search)
    set_target(ns, *blocked)
    L.execute("MOCK.t = 101")
    ns.ArrowTerrainVia(L.table_from({"n": 0}))
    ns.WalkPump(math.inf)
    via = ns.ArrowTerrainVia(L.table_from({"n": 0}))
    assert via is not None and via.kind == "terrain"                    # (across the cliff: along the way round)


def test_the_map_reads_as_it_was_written():
    """tools/terrain.py encode (runs as "~", "^" or "|" by their length since 2026-12-14) and the rocks' discs, read back
    by terrain.py and by Walk.lua alike"""
    import numpy as np
    from tools import terrain as T
    F = np.array([0] * 3 + [7] * 4 + [1] * 67 + [3] * 68 + [5] * 4100 + [15], dtype=np.uint8)
    assert T.decode(T.encode(F)) == F.tolist()
    discs = [(-5300.0, -2024.0, 12.25), (-5301.0, -2030.0, 3.0), (-4000.0, -1000.0, 24.0)]
    o = T.encode_discs(discs, 0.0, 0.0, 200, 50.0)
    back = T.decode_discs(o, 0.0, 0.0, 200, 50.0)
    assert sorted(round(r, 1) for *_, r in back) == [3.0, 12.0, 24.0]
    assert all(min(math.dist(d[:2], b[:2]) for b in back) < 1.0 for d in discs)     # (to a 64th of a cell)
    L, ns = lua()
    g, data = ns.WalkGrid(1), T.read_walkdata()[1]
    assert [T.ALPHABET.index(ch) for ch in g.s[:5000]] == data[5][:5000]
    assert len(g.s) == len(data[5])
    first = T.read_discs()[1][0]
    assert ns.WalkLineOpen(1, first[0] + first[2] + 1, first[1] - 30, first[0] + first[2] + 1, first[1] + 30) is False


TN = lambda x, y: (-3966.5799 + 0.0036 * x - 29.3387 * y, -433.0324 - 43.9887 * x - 0.0178 * y)   # (Thousand Needles)


def test_the_arrow_and_the_line_go_round_a_rock_on_the_ground():
    """2026-12-14 in game, the owner in Thousand Needles at 36.6,46.4, the arrow and the map's line to Motega Firemane
    straight into a mesa: "path is not going around this". The mesa is one of the game's models, not terrain (the
    ground under it flat), 20 yards across at its foot: the 50-yard cells never had it. Now a rock standing in open
    ground is a disc (tools/terrain.py model_discs) the straight lines keep clear of, and the way drawn goes round it"""
    from tools import terrain as T
    L, ns = lua()
    me, motega = TN(36.61, 46.36), TN(21.5, 32.4)
    assert ns.WalkLineOpen(1, *me, *TN(34.8, 44.3)) is False                 # (its first 100 yards: past the mesa)
    way, length = ns.WalkPath(1, *me, *motega, True)
    way = [tuple(way[i].values()) for i in range(1, len(way) + 1)]
    assert length < 1.3 * math.dist(me, motega)
    n, w, R, C, cell, _, _ = T.read_walkdata()[1]
    index = T.disc_index(T.read_discs()[1], n, w, cell)
    assert not any(T.disc_blocked(index, n, w, cell, p, q) for p, q in zip(way, way[1:]))
    # (the arrow aims along the first piece: not at the mesa)
    first = math.degrees(math.atan2(way[1][1] - me[1], way[1][0] - me[0]))
    straight = math.degrees(math.atan2(TN(34.8, 44.3)[1] - me[1], TN(34.8, 44.3)[0] - me[0]))
    assert abs((first - straight + 180) % 360 - 180) > 5


def _box(x0, x1, y0, y1, z0, z1):
    """a closed box's faces (world yards: x north, y west), each wound with its outside to (b - a) x (c - a)"""
    import numpy as np
    v = {(i, j, k): (x, y, z) for i, x in enumerate((x0, x1)) for j, y in enumerate((y0, y1)) for k, z in enumerate((z0, z1))}
    quads = [((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)),
             ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),
             ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))]
    tris = []
    for a, b, c, d in quads:
        for t in ((a, b, c), (a, c, d)):
            p = np.array([v[k] for k in t], dtype=np.float64)
            centre = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
            if np.dot(np.cross(p[1] - p[0], p[2] - p[0]), p.mean(axis=0) - centre) < 0:
                p = p[::-1]
            tris.append(p)
    return np.array(tris, dtype=np.float32)


def test_a_rock_closes_the_ground_under_it_and_a_roof_or_a_ramp_doesnt():
    """tools/terrain.py model_blocks (2026-12-14): a quad under a model's rock can't be stood on (the first of its faces
    looking up from the ground faces up, its top high); under a roof (the first face up faces down) or on a block whose
    top a ramp of the models' floors leads up to from the ground, it can"""
    import numpy as np
    from tools import terrain as T
    U = T.UNIT
    I = np.zeros((40, 40), dtype=np.float32)
    O = np.zeros((41, 41), dtype=np.float32)
    P = np.ones_like(I, dtype=bool)
    q = lambda i, j: (-(i + 0.5) * U, -(j + 0.5) * U)          # (a quad's centre, north 0 and west 0 the corner)
    rock = _box(-12 * U, -6 * U, -12 * U, -6 * U, -5, 40)        # (quads 6-11 each way)
    roof = _box(-12 * U, -6 * U, -32 * U, -26 * U, 5, 6)         # (a slab 5 yards up)
    block = _box(-32 * U, -26 * U, -12 * U, -6 * U, -5, 10)      # (a block 10 yards high, and below a ramp up to it)
    ramp = np.array([[(-26 * U, -6 * U, 10), (-26 * U, -12 * U, 10), (-14 * U, -12 * U, 0)],
                     [(-26 * U, -6 * U, 10), (-14 * U, -12 * U, 0), (-14 * U, -6 * U, 0)]], dtype=np.float32)
    faces = np.concatenate([rock, roof, block])
    shut = T.model_blocks(faces, None, 0.0, 0.0, I, O, P)
    assert shut[8, 8] and not shut[3, 3] and not shut[8, 28] and shut[28, 8]
    tops = block[[np.cross(t[1] - t[0], t[2] - t[0])[2] > 0 for t in block]]
    shut = T.model_blocks(faces, np.concatenate([tops, ramp]), 0.0, 0.0, I, O, P)
    assert shut[8, 8] and not shut[28, 8]                       # (the ramp's block: walked onto)
