"""Fixes to learning where you walk and the party's routes (2026-11-22, reviewing the learning; the owner approved them
all): Party.lua's sender and group checks, the route search, the graph's rebuilds, the cap, cliffs, boats, the way out,
the arrow's lag, the map's edge, PathSync's ranking and its ways out, and errors in the arrow and the sampler
(Paths.lua, PathSync.lua, Arrow.lua, Party.lua)."""
import random

from tests.test_learning import boot, walk
from tests.test_path_sync import L_ROUTE, b36, client, deliver, edge

MAP = 1441


def cell(x, y):
    """the square of a point in map percent"""
    return int(x * 2) * 200 + int(y * 2)


def has_edge(L, a, b, field="e"):
    a, b = min(a, b), max(a, b)
    return L.eval(f"(function() local m = GoldfangDB.paths and GoldfangDB.paths.maps[{MAP}]; "
                  f"return m ~= nil and m.{field} ~= nil and m.{field}[{a * 40000 + b}] ~= nil end)()")


def count(L, field, map=MAP):
    return L.eval(f"(function() local m = GoldfangDB.paths and GoldfangDB.paths.maps[{map}]; local n = 0; "
                  f"for _ in pairs(m and m.{field} or {{}}) do n = n + 1 end return n end)()")


def sampler(L):
    """the game's sampler, as the client runs it: a sample every half second, with the clock moving"""
    L.execute("""IsFalling = function() return MOCK.falling end
      GetUnitSpeed = function() return MOCK.speed or 7 end""")
    tick = L.eval("""function(ns, x, y, inside, falling, speed)
      MOCK.px, MOCK.py, MOCK.inside, MOCK.falling, MOCK.speed = x / 100, y / 100, inside, falling, speed
      MOCK.gametime = MOCK.gametime + 0.5
      local f = ns.PathSampler; f:GetScript('OnUpdate')(f, 0.5)
    end""")

    def go(ns, x, y, inside=False, falling=False, speed=7):
        tick(ns, x, y, inside, falling, speed)
    return go


# ---------------------------------------------------------------- 1. Party.lua

def test_a_party_message_is_taken_whatever_the_game_says_of_the_senders_name():
    L, ns = boot()
    L.execute("UnitInParty = function() return false end")             # (a name format it doesn't know)
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'PARTY', 'Ayla Stone-Realm')")
    assert list(ns.party.keys()) == ["Ayla Stone"]
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'WHISPER', 'Brann-Realm')")
    assert list(ns.party.keys()) == ["Ayla Stone"]                     # still only on the party's channel


def test_the_group_changing_forgets_by_first_name_and_everyone_out_of_a_group():
    L, ns = boot()
    for who in ("Ayla Stone-Realm", "Brann-Realm"):
        L.execute(f"MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'PARTY', '{who}')")
    L.execute("UnitInParty = nil; MOCK.fire('GROUP_ROSTER_UPDATE')")    # without the game's group calls: kept
    assert sorted(ns.party.keys()) == ["Ayla Stone", "Brann"]
    L.execute("""UnitInParty = function() return false end
      IsInGroup = function() return true end; IsInRaid = function() return false end
      UnitName = function(u) if u == 'party1' then return 'Ayla', 'Stone' end if u == 'player' then return 'Tarn', 'Ember' end end
      MOCK.fire('GROUP_ROSTER_UPDATE')""")
    assert list(ns.party.keys()) == ["Ayla Stone"]                     # Brann left; Ayla kept, UnitInParty or not
    L.execute("IsInGroup = function() return false end; MOCK.fire('GROUP_ROSTER_UPDATE')")
    assert list(ns.party.keys()) == []


# ---------------------------------------------------------------- 2. the route search stops early

SNAKE = """function(ns)   -- 60 rows of 60 squares (10%-40% of the map), walked as one snake: 3600 squares joined up
  for r = 0, 59 do
    for i = 0, 59 do
      local c = r % 2 == 0 and i or 59 - i
      ns.PathSample(1441, (20 + c + 0.5) / 200, (20 + r + 0.5) / 200, false)
    end
  end
  for i = 0, 5 do ns.PathSample(1441, (160 + i + 0.5) / 200, 160.5 / 200, false) end   -- a stretch of its own, far off
end"""


def test_a_step_you_cant_reach_by_your_routes_is_given_up_on_early():
    L, ns = boot()
    L.eval(SNAKE)(ns)
    # (3,600 stretches: the map's first graph is built a frame at a time, the straight line meanwhile; 2026-12-08)
    assert ns.PathRoute(MAP, 10.25, 10.25, 39.75, 10.25) is None and ns.PathGraphBuilds() == 1
    ns.WalkPump(float("inf"))
    assert ns.PathRoute(MAP, 10.25, 10.25, 80.25, 80.25) is None
    # the snake is all one: the search used to look at all of it (3600 squares) before giving up
    assert ns.PathLastSearch() < 600
    # a route the snake does make is still found, all of it
    r = ns.PathRoute(MAP, 10.25, 10.25, 39.75, 10.25)
    pts = list(r.values())
    assert len(pts) == 60 and abs(pts[-1].x - 39.75) < 0.01


def test_a_search_that_runs_out_of_squares_ends():
    """(found while testing the above: the open list's last square never left it, so a step near your walking but not
    reached by it looped for ever, freezing the game)"""
    L, ns = boot()
    walk(L, ns, [(40.25 + i * 0.5, 50.25) for i in range(5)])
    walk(L, ns, [(45.25 + i * 0.5, 52.25) for i in range(5)])            # apart from the first: not joined
    L.execute("debug.sethook(function() error('the search never ended') end, '', 10000000)")
    try:
        assert ns.PathRoute(MAP, 40.25, 50.25, 47.25, 52.25) is None
    finally:
        L.execute("debug.sethook()")
    assert ns.PathLastSearch() == 5


# ---------------------------------------------------------------- 3. the graph is built again only when it changed

def rebuilt(ns, *leg):
    """a route once its map's walked graph, built again, is in: built a frame at a time while the last one serves
    (ns.WalkPump; 2026-12-07, Details > Speed: at once it was ~5 ms each minute you walked a map you know well)"""
    r = ns.PathRoute(*leg)
    ns.WalkPump(1e9)
    return ns.PathRoute(*leg) or r


def test_the_graph_is_built_again_only_when_a_new_stretch_was_walked():
    L, ns = boot()
    walk(L, ns, L_ROUTE)
    assert ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0) is not None
    b = ns.PathGraphBuilds()
    L.execute("MOCK.gametime = MOCK.gametime + 120")
    assert ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0) is not None
    assert ns.PathGraphBuilds() == b                                    # nothing changed: not built again
    walk(L, ns, L_ROUTE)                                                # the same stretches again: counts only
    L.execute("MOCK.gametime = MOCK.gametime + 120")
    ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0)
    assert ns.PathGraphBuilds() == b
    walk(L, ns, [(20.25 + i * 0.5, 20.25) for i in range(10)])          # somewhere new, a while since the last build
    assert rebuilt(ns, MAP, 20.25, 20.25, 24.75, 20.25) is not None
    assert ns.PathGraphBuilds() == b + 1
    walk(L, ns, [(20.25 + i * 0.5, 30.25) for i in range(10)])          # and more: it can wait a minute
    L.execute("MOCK.gametime = MOCK.gametime + 10")
    assert ns.PathRoute(MAP, 20.25, 30.25, 24.75, 30.25) is None
    assert ns.PathGraphBuilds() == b + 1
    L.execute("MOCK.gametime = MOCK.gametime + 51")
    assert rebuilt(ns, MAP, 20.25, 30.25, 24.75, 30.25) is not None
    assert ns.PathGraphBuilds() == b + 2


def test_a_burst_from_the_party_is_one_build():
    L, ns = client()
    walk(L, ns, L_ROUTE)
    ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0)
    b = ns.PathGraphBuilds()
    toks = [edge(80 + i, 40, 1, 0, 2) for i in range(40)]
    for i in range(5):                                                   # one message every 2 seconds
        deliver(L, ["P1|1441|e|" + "".join(toks[i * 8:i * 8 + 8])])
        ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0)
        L.execute("MOCK.gametime = MOCK.gametime + 2")
        ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0)
    assert ns.PathGraphBuilds() == b                                    # still coming: not yet
    L.execute("MOCK.gametime = MOCK.gametime + 2")
    r = rebuilt(ns, MAP, 40.25, 20.25, 59.75, 20.25)                   # along what they sent
    assert r is not None and ns.PathGraphBuilds() == b + 1
    ns.PathRoute(MAP, 40.0, 50.0, 60.0, 40.0)
    assert ns.PathGraphBuilds() == b + 1


# ---------------------------------------------------------------- 4. the cap keeps your party's routes

def test_past_the_cap_your_party_s_routes_are_kept():
    L, ns = client()
    deliver(L, ["P1|1441|e|" + "".join(edge(80 + i, 40, 1, 0, 2) for i in range(10))])
    L.execute("""local m = GoldfangDB.paths.maps; m[1411] = { e = {}, d = {} }
      for i = 1, 60000 do m[1411].e[i * 3] = 1 end""")
    walk(L, ns, [(50.25, 50.25), (50.75, 50.25)])                       # one more of your own: past 60000
    assert count(L, "pe") == 10                                          # theirs untouched
    assert count(L, "e", 1411) + count(L, "e") <= 54001
    assert ns.PathStats(MAP).partyEdges == 10


# ---------------------------------------------------------------- 5. a fall isn't a way back up

def test_a_jump_down_a_ledge_isnt_a_way_back_up():
    L, ns = boot()
    go = sampler(L)
    go(ns, 50.25, 50.25)                                                # on the ledge
    go(ns, 50.75, 50.25, falling=True)                                 # off it
    go(ns, 51.25, 50.25)                                               # landed
    go(ns, 51.75, 50.25)                                               # walking on
    ledge, mid, land, on = cell(50.25, 50.25), cell(50.75, 50.25), cell(51.25, 50.25), cell(51.75, 50.25)
    assert not has_edge(L, ledge, mid) and not has_edge(L, mid, land) and not has_edge(L, ledge, land)
    assert has_edge(L, land, on)
    # the game without IsFalling: walking is learned as before
    L.execute("IsFalling = nil")
    go(ns, 52.25, 50.25)
    assert has_edge(L, on, cell(52.25, 50.25))


# ---------------------------------------------------------------- 6. a boat isn't walking

def test_on_a_boat_or_a_lift_nothing_is_learned_and_no_position_is_skipped():
    L, ns = boot()
    go = sampler(L)
    go(ns, 50.10, 50.25, speed=0)                                       # aboard, standing still
    go(ns, 50.40, 50.25, speed=0)                                       # the boat moves
    go(ns, 50.60, 50.25, speed=0)                                       # into the next square
    go(ns, 52.10, 50.25, speed=0)                                       # a square or more at once
    assert count(L, "e") == 0
    go(ns, 52.60, 50.25)                                                # off it, walking: afresh
    go(ns, 52.90, 50.25)
    # a stop just after a square's edge (moving, then still): still walking
    go(ns, 53.10, 50.25, speed=0)
    assert has_edge(L, cell(52.90, 50.25), cell(53.10, 50.25)) and count(L, "e") == 1
    # no position (0, 0): skipped, not a stretch to the map's corner
    go(ns, 0.60, 0.60)
    go(ns, 0.0, 0.0)
    assert not has_edge(L, cell(0.60, 0.60), 0)
    # aboard with your speed hidden (a secret number): as it last said, still, so not walking
    go(ns, 40.10, 40.10, speed=0)
    go(ns, 40.30, 40.10, speed=0)
    L.execute("SPEED_WAS = GetUnitSpeed; GetUnitSpeed = function() return {} end")
    go(ns, 41.30, 40.10)
    go(ns, 42.30, 40.10)
    assert not has_edge(L, cell(41.30, 40.10), cell(42.30, 40.10)) and not has_edge(L, cell(40.30, 40.10), cell(41.30, 40.10))
    L.execute("GetUnitSpeed = SPEED_WAS")
    # the game without GetUnitSpeed: walking is learned as before
    L.execute("GetUnitSpeed = nil")
    go(ns, 30.25, 30.25)
    go(ns, 30.75, 30.25)
    assert has_edge(L, cell(30.25, 30.25), cell(30.75, 30.25))


# ---------------------------------------------------------------- 7. the way out on the way; a short indoor blip

def test_the_way_out_is_the_one_on_the_way_to_the_step():
    L, ns = boot()
    walk(L, ns, [(45.75, 50.25)], inside=True); walk(L, ns, [(45.25, 50.25)])    # a back door, west
    walk(L, ns, [(54.25, 50.25)], inside=True); walk(L, ns, [(54.75, 50.25)])    # the front door, east
    near = ns.PathDoor(MAP, 49.0, 50.0)
    assert abs(near.x - 45.25) < 0.01                                   # the nearest, as before
    on_way = ns.PathDoor(MAP, 49.0, 50.0, 80.0, 50.0)
    assert abs(on_way.x - 54.75) < 0.01                                 # the step is east: the east door
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.49, 0.50")
    via = ns.PathVia(L.table_from({"area": 400, "x": 80.0, "y": 50.0}))
    assert via.kind == "door" and abs(via.x - 54.75) < 0.01
    # the way in, from the west: the west door
    via = ns.PathDoor(MAP, 49.0, 50.0, 10.0, 50.0)
    assert abs(via.x - 45.25) < 0.01


def test_a_moment_indoors_under_an_arch_teaches_no_way_out():
    L, ns = boot()
    go = sampler(L)
    go(ns, 30.25, 30.25)
    go(ns, 30.75, 30.25, inside=True)                                   # under the arch: a second indoors
    go(ns, 31.25, 30.25, inside=True)
    go(ns, 31.75, 30.25)
    assert count(L, "d") == 0
    for x in (40.25, 40.75, 41.25):                                     # in a building: 1.5 seconds and more
        go(ns, x, 30.25, inside=True)
    go(ns, 41.75, 30.25)
    assert count(L, "d") == 1 and ns.PathDoor(MAP, 41.0, 30.25).x == 41.75


def test_the_arrow_counts_you_indoors_only_once_it_holds():
    L, ns = boot()
    walk(L, ns, [(45.75, 50.25)], inside=True); walk(L, ns, [(45.25, 50.25)])    # a way out
    go = sampler(L)
    t = L.table_from({"area": 400, "x": 20.0, "y": 50.0})
    go(ns, 46.25, 50.25)
    go(ns, 46.25, 50.25, inside=True)                                   # a moment indoors
    assert ns.PathVia(t) is None or ns.PathVia(t).kind != "door"
    go(ns, 46.25, 50.25, inside=True)
    go(ns, 46.25, 50.25, inside=True)                                   # held: indoors
    assert ns.PathVia(t).kind == "door"


# ---------------------------------------------------------------- 8. the arrow keeps up when you step out

def test_stepping_outside_or_onto_another_map_drops_the_way_out_at_once():
    L, ns = boot()
    walk(L, ns, [(45.75, 50.25)], inside=True); walk(L, ns, [(45.25, 50.25)])
    go = sampler(L)
    t = L.table_from({"map": MAP, "x": 20.0, "y": 50.0})
    for _ in range(3):
        go(ns, 46.25, 50.25, inside=True)
    assert ns.PathVia(t).kind == "door"
    go(ns, 45.25, 50.25)                                                # out: half a second later
    via = ns.PathVia(t)
    assert via is None or via.kind != "door"
    for _ in range(3):
        go(ns, 46.25, 50.25, inside=True)
    assert ns.PathVia(t).kind == "door"
    L.execute("MOCK.map = 1411")                                         # another map (a loading screen)
    assert ns.PathVia(t) is None


# ---------------------------------------------------------------- 9. the map's bottom edge

def test_a_point_at_the_bottom_of_the_map_doesnt_snap_to_the_top_of_the_next_column():
    L, ns = boot()
    walk(L, ns, [(50.75, 0.25 + i * 0.5) for i in range(11)])            # down the top of column 101
    assert ns.PathRoute(MAP, 50.25, 99.9, 50.75, 5.25) is None          # (100, 199): nothing walked near it


# ---------------------------------------------------------------- 10. PathSync's ranking

def test_ranking_keeps_the_best_and_matches_a_full_sort():
    L, ns = boot()
    rnd = random.Random(7)
    for size, cap in ((5000, 300), (250, 300), (2000, 60), (1, 1), (40, 0)):
        t = {}
        while len(t) < size:
            t[rnd.randrange(1, 40000 * 40000)] = rnd.randint(1, 12)
        got = list(ns.PathSyncRanked(L.table_from(t), cap).values())
        want = sorted(t, key=lambda k: (-t[k], k))[:cap]
        assert [int(k) for k in got] == want
    # not a count, or under 1: left out, as before
    got = list(ns.PathSyncRanked(L.table_from({5: 2, 6: 0, 7: "x", 8: 1}), 10).values())
    assert [int(k) for k in got] == [5, 8]


# ---------------------------------------------------------------- 11. the party's ways out, when full

def test_new_ways_out_from_the_party_are_taken_when_the_store_is_full():
    L, ns = client()
    toks = [b36(c, 3) + ("1" if c % 2 else "2") for c in range(200)]
    # (each part from another party member: one adds at most MAX_DOORS a map, 2026-11-30)
    for i in range(0, 200, 60):
        deliver(L, ["P1|1441|d|" + "".join(toks[i:i + 60])], sender=f"A{i}-Realm")
    assert count(L, "pd") == 200
    deliver(L, ["P1|1441|d|" + b36(5000, 3) + "3"], sender="New1-Realm")                    # a new one: taken, the least used goes
    assert count(L, "pd") == 200
    assert L.eval("GoldfangDB.paths.maps[1441].pd[5000]") == 3
    assert L.eval("GoldfangDB.paths.maps[1441].pd[1]") is None         # the lowest square of the once-used
    assert L.eval("GoldfangDB.paths.maps[1441].pd[0]") == 2            # one used twice: kept
    # across all maps: 2000 at most, and still taken
    for map in range(1401, 1411):
        for i in range(0, 200, 60):
            deliver(L, ["P1|%d|d|%s" % (map, "".join(toks[i:i + 60]))], sender=f"M{map}x{i}-Realm")
    total = sum(count(L, "pd", m) for m in [MAP] + list(range(1401, 1411)))
    assert total <= 2000
    deliver(L, ["P1|1441|d|" + b36(5001, 3) + "1"], sender="New2-Realm")
    assert L.eval("GoldfangDB.paths.maps[1441].pd[5001]") == 1
    assert sum(count(L, "pd", m) for m in [MAP] + list(range(1401, 1411))) <= 2000
    assert ns.PathStats(MAP).partyExits == sum(count(L, "pd", m) for m in [MAP] + list(range(1401, 1411)))
    assert list(L.eval("MOCK.reported").values()) == []


# ---------------------------------------------------------------- 12. an error isn't a popup every tick

def test_a_failing_route_points_the_arrow_straight_and_is_reported_once():
    L, ns = boot()
    L.execute("CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end")
    L.eval("function(ns) ns.PathVia = function() error('boom') end end")(ns)
    ns.ArrowTarget(L.table_from({"area": 400, "x": 60.0, "y": 40.0}), "There", "here")
    for _ in range(5):
        ns.ArrowUpdate()
    reported = list(L.eval("MOCK.reported").values())
    assert len(reported) == 1 and "boom" in reported[0]
    text = L.eval("GoldfangArrow.dist:GetText()")
    assert "yd" in text and "the way" not in text and "door" not in text and "along your route" not in text


def test_a_failing_sample_is_reported_once():
    L, ns = boot()
    go = sampler(L)
    L.execute("C_Map.GetPlayerMapPosition = function() error('no map') end")
    for _ in range(5):
        go(ns, 50.25, 50.25)
    reported = list(L.eval("MOCK.reported").values())
    assert len(reported) == 1 and "no map" in reported[0]
