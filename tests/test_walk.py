"""Where you can walk (2026-12-01, the owner, sent from the Barrens' edge to Frang in the Valley of Trials, 848 yards in a
straight line over the mountains: "this is dumb"; then "what ever we can do without user data we should"). Walk.lua over
WalkData.lua (tools/terrain.py, from WoW Forever's own terrain)."""
import math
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
    frames = 0
    while ns.WalkBusy("t"):
        clock = L.eval("os.clock")
        t0 = clock()
        ns.WalkPump(2)
        assert (clock() - t0) * 1000 < 15                              # (a frame's share, and a little over at most)
        frames += 1
    assert frames > 5 and len(whole) == 0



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
