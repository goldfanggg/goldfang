"""The world map's guide line across travel steps (2026-12-16, the guide review's stage 5, flights on the map): the line
stopped at the flight master. Now a flight or a boat goes on dashed from where you board to where it lands, a hearth or a
teleport goes on from where it lands with no line across, and the steps after are drawn on from there while they're on
this map. The minimap keeps to the leg from you."""
from tests.test_guide import DB, _q, _travel_boot
from tests.test_next_box import MAP_LINES, _drawn, boot

YOU = """C_Map.GetWorldPosFromMapPos = function(map, v)
    if map == 1416 then return 0, { x = v.x * 1000, y = v.y * 1000 } end   -- (another continent)
    local east = map == 1442 and 1000 or map == 1500 and 5000 or 0          -- (1442 east of 1441; 1500 far off)
    return 1, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 - east } end
  C_Map.GetBestMapForUnit = function() return 1441 end
  C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end"""


def _boot():
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")              # (straight legs on foot here)
    L.execute(MAP_LINES)
    L.execute(YOU)
    return L, ns


def _steps(L, ns, body):
    L.eval("function(ns) ns.GuideSteps = function() return {" + body + "} end end")(ns)
    ns.GuideWayReset()


def _pts(ns):
    return [(p.n, round(p.x), round(p.y), bool(p.land), bool(p.ride), bool(p.off))
            for p in ns.GuideMapPoints(1441).values()]


def _draw(L, ns):
    return ns.DrawGuideMap(L.eval("WorldMapFrame.ScrollContainer.Child"), 1441, 1000, 1000, 1)   # (its lines kept: MAP_LINES)


def test_a_flight_goes_on_dashed_to_where_it_lands_then_on_to_the_steps_after():
    L, ns = _boot()
    _steps(L, ns, """
        { title = 'Fly to the south', st = { k = 'fly', q = 0 }, where = { map = 1441, x = 52, y = 30 },
          special = { to = { area = 400, x = 52, y = 80, who = 'A flight master' } } },
        { title = 'Thousand Needles', st = { k = 'a', q = 5 }, where = { map = 1441, x = 45, y = 90 } },
        { title = 'Then east', st = { k = 't', q = 5 }, where = { map = 1441, x = 60, y = 90 } }""")
    # the flight master, where it lands (no step of its own), and the steps after it
    assert _pts(ns) == [(1, 52, 30, False, False, False), (1, 52, 80, True, True, False),
                        (2, 45, 90, False, False, False), (3, 60, 90, False, False, False)]
    nl, marks, _ = _draw(L, ns)
    assert marks == 3                                                 # (the flight master and the two steps; none where it lands)
    drawn = _drawn(L)
    assert ((40.0, 45.0), (52.0, 30.0)) in drawn                      # from you to the flight master, solid
    assert ((52.0, 80.0), (45.0, 90.0)) in drawn and ((45.0, 90.0), (60.0, 90.0)) in drawn   # on foot after it, solid
    # the flight: dashes along it, the first at the flight master and the last where it lands, with gaps between
    assert ((52.0, 30.0), (52.0, 80.0)) not in drawn
    fly = sorted(s for s in drawn if s[0][0] == 52.0 and s[1][0] == 52.0 and 30.0 <= s[0][1] < 80.0)
    assert len(fly) == 31                                             # (500 px at 16 px a dash)
    assert fly[0][0] == (52.0, 30.0) and fly[-1][1] == (52.0, 80.0)
    assert all(a[1][1] < b[0][1] for a, b in zip(fly, fly[1:]))       # (a gap after each)
    assert nl == 1 + 31 + 2


def test_a_long_flights_dashes_are_bounded():
    # (the map redraw is performance-sensitive: a flight across the whole map costs no more than DASH_MAX pieces)
    L, ns = _boot()
    _steps(L, ns, """
        { title = 'Fly far', st = { k = 'fly', q = 0 }, where = { map = 1441, x = 1, y = 1 },
          special = { to = { map = 1441, x = 99, y = 99 } } }""")
    nl, marks, _ = _draw(L, ns)
    assert marks == 1 and nl == 1 + 40


def test_a_flight_landing_off_this_map_heads_out_over_the_edge_and_one_over_the_sea_stops_at_the_flight_master():
    L, ns = _boot()
    _steps(L, ns, """
        { title = 'Fly east', st = { k = 'fly', q = 0 }, where = { map = 1441, x = 52, y = 30 },
          special = { to = { map = 1442, x = 30, y = 30 } } },
        { title = 'Over there', st = { k = 'a', q = 5 }, where = { map = 1442, x = 35, y = 30 } }""")
    # (where it lands, 1,300 yards east: past the edge, the line heads there and the way stops)
    assert _pts(ns) == [(1, 52, 30, False, False, False), (1, 130, 30, True, True, True)]
    _, marks, _ = _draw(L, ns)
    assert marks == 1
    # far off on this continent, or on another: no dashes, the way stops at the flight master as before
    for to in ("{ map = 1500, x = 30, y = 30 }", "{ map = 1416, x = 80, y = 67 }"):
        _steps(L, ns, """
            { title = 'Fly away', st = { k = 'fly', q = 0 }, where = { map = 1441, x = 52, y = 30 },
              special = { to = """ + to + """ } },
            { title = 'Back here', st = { k = 'a', q = 5 }, where = { map = 1441, x = 45, y = 90 } }""")
        assert _pts(ns) == [(1, 52, 30, False, False, False)]


def test_a_boat_on_this_continent_is_dashed_to_its_other_dock():
    L, ns = _boot()
    _steps(L, ns, """
        { title = 'Hand in here', st = { k = 't', q = 4 }, where = { map = 1441, x = 50, y = 40 } },
        { title = 'Take the zeppelin', st = { k = 'boat', q = 0 }, where = { map = 1441, x = 50, y = 10 },
          special = { to = { map = 1441, x = 10, y = 10 } } },
        { title = 'Over there', st = { k = 'a', q = 5 }, where = { map = 1441, x = 10, y = 20 } }""")
    assert [p[:5] for p in _pts(ns)] == [(1, 50, 40, False, False), (2, 50, 10, False, False), (2, 10, 10, True, True),
                                         (3, 10, 20, False, False)]
    _, marks, _ = _draw(L, ns)
    drawn = _drawn(L)
    assert marks == 3 and ((50.0, 40.0), (50.0, 10.0)) in drawn and ((10.0, 10.0), (10.0, 20.0)) in drawn
    assert ((50.0, 10.0), (10.0, 10.0)) not in drawn and any(s[0] == (50.0, 10.0) and s[1][1] == 10.0 for s in drawn)


def test_the_travel_steps_carry_where_they_land():
    # (the crossing from Travel.lua: its other dock; flights and teleports had theirs, the hearth gets your inn)
    quests = {**DB["quests"], 150: _q("Over the Sea", 26, 11, zone=33)}
    L, ns = _travel_boot("z17 a150 t150", quests, {}, far_barrens=False, other_continent=[1413, 1434, 1420])
    first = ns.GuideSteps(3)[1]
    assert first.st.k == "boat" and first.special.to.area in (33, 85) and first.special.to.x
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 17, x = 51, y = 31, name = 'Crossroads' }}
      GoldfangDB.travel['{me}'].hearthAt = nil
      MOCK.counts[6948] = 1""")
    ns.GuideUpcoming = L.eval("function() return {} end")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Hearth to Crossroads"
    to = first.special.to
    assert (to.area, to.x, to.y, to.who) == (17, 51, 31, "Crossroads")


def test_a_hearth_or_a_teleport_goes_on_from_where_it_lands_with_no_line_across():
    L, ns = _boot()
    for k in ("hearth", "teleport"):
        _steps(L, ns, """
            { title = 'Hand in here', st = { k = 't', q = 4 }, where = { map = 1441, x = 50, y = 40 } },
            { title = 'Home', st = { k = '""" + k + """', q = 0 }, special = { to = { area = 400, x = 20, y = 20 } } },
            { title = 'By the inn', st = { k = 'a', q = 5 }, where = { map = 1441, x = 25, y = 30 } }""")
        assert _pts(ns) == [(1, 50, 40, False, False, False), (2, 20, 20, True, False, False),
                            (3, 25, 30, False, False, False)]
        nl, marks, _ = _draw(L, ns)
        drawn = _drawn(L)
        assert marks == 2 and nl == 2
        assert ((40.0, 45.0), (50.0, 40.0)) in drawn and ((20.0, 20.0), (25.0, 30.0)) in drawn
        assert not any(s[0] == (50.0, 40.0) for s in drawn)           # (nothing from the hand-in to the inn)
    # the hearth the step you're on: no line from you to the inn (you cast it where you are), the inn on from there
    _steps(L, ns, """
        { title = 'Hearth home', st = { k = 'hearth', q = 0 }, special = { to = { map = 1441, x = 20, y = 20 } } },
        { title = 'By the inn', st = { k = 'a', q = 5 }, where = { map = 1441, x = 25, y = 30 } }""")
    way = ns.GuideWay(1441)
    assert way.fromYou is None
    nl, marks, _ = _draw(L, ns)
    assert (nl, marks) == (1, 1) and ((20.0, 20.0), (25.0, 30.0)) in _drawn(L)
    # an inn off this map, or a hearth with no inn known: the way stops before it, as before
    for to in ("special = { to = { map = 1442, x = 20, y = 20 } }", "special = {}", ""):
        _steps(L, ns, """
            { title = 'Hand in here', st = { k = 't', q = 4 }, where = { map = 1441, x = 50, y = 40 } },
            { title = 'Home', st = { k = 'hearth', q = 0 }, """ + to + """ },
            { title = 'By the inn', st = { k = 'a', q = 5 }, where = { map = 1441, x = 25, y = 30 } }""")
        assert [p[0] for p in _pts(ns)] == [1]


def test_the_minimap_keeps_to_the_leg_from_you():
    L, ns = _boot()
    _steps(L, ns, """
        { title = 'Fly near', st = { k = 'fly', q = 0 }, where = { map = 1441, x = 45, y = 40 },
          special = { to = { map = 1441, x = 42, y = 42 } } },
        { title = 'Close by', st = { k = 'a', q = 5 }, where = { map = 1441, x = 41, y = 44 } }""")
    M, size = L.eval("CreateFrame('Frame')"), L.eval("{ w = 1000, h = 1000 }")
    nl, nd = ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 300, 70, False, 0, 1)
    assert (nl, nd) == (1, 1)                                         # (the leg to the flight master and its dot alone)
