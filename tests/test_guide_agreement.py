"""Every surface names the same step (the guide review's stage 1, 2026-12-16): the arrow's target, the world map's first
point, the guide box's step, Today's first row and the party message all read GuideSteps' first step. The owner,
2026-12-15: "Create the route, all guides and maps follow that guide". Each case below is one of the guide's modes: a
change that makes one surface read its own step fails here."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_guide import DB, QD, SETUP, asked, _q, _cq, boot_with_steps, _travel_boot
from tests.test_next_box import rows, plain


def agree(L, ns, mapID=1441):
    """the step every surface shows, after they agree on it"""
    ns.GuideInvalidate()
    ns.GuideChanged()
    first = ns.GuideSteps(1)[1]
    assert first is not None
    same = L.eval("function(a, b) return rawequal(a, b) end")
    target, label = ns.ArrowNow()
    assert same(target, first.where) and label == first.title, (label, first.title)
    pts = list(ns.GuideMapPoints(mapID).values())
    if pts:                                                   # (a step off this map draws nothing here: fine)
        assert pts[0].n == 1 and same(pts[0].where, first.where)
    assert ns.GuideTodayRows()[1].title == first.title
    box = rows(L, ns)
    assert box and plain(box[0].title).split("\n")[0] == plain(first.title), (plain(box[0].title), first.title)
    head = ns.PartyMessage().split("|")
    assert head[1] == (first.st.k or "") and int(head[2]) == (first.st.q or 0)
    return first


def test_on_the_route():
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")
    assert agree(L, ns).st.q == 100
    # a quest taken: the next step, on every surface
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, "
              "objs = { { text = 'Galak Scout slain: 0/10', finished = false } } } }")
    agree(L, ns)


def test_after_a_skip():
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")
    before = agree(L, ns)
    ns.GuideSkip()
    after = agree(L, ns)
    assert (after.st.k, after.st.q) != (before.st.k, before.st.q)


def test_class_quests_first_and_a_planned_run():
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}), 680: _cq("Far Class Quest", 26, 11)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 z400 k1 a680 t680"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26")
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")
    ns.qdb.classKey = None   # (every class quest a key one, as the data had it before 2026-12-16: ns.ClassKey)
    ns.SetClassFirst(False, True)   # (class quests first off: the route's own order. On by default since 2026-12-16)
    ns.GuideInvalidate()
    assert agree(L, ns).st.q == 100
    ns.DungeonCommand("wc")
    assert agree(L, ns).why.startswith("your Wailing Caverns run")
    ns.ClassCommand("")
    assert agree(L, ns).st.q == 680
    ns.ClassCommand("stop")
    assert agree(L, ns).why.startswith("your Wailing Caverns run")


def test_a_step_on_another_continent():
    quests = {**DB["quests"], 150: _q("Over the Sea", 26, 11, zone=33)}
    L, ns = _travel_boot("z17 a150 t150", quests, {}, far_barrens=False, other_continent=[1413, 1434, 1420])
    first = agree(L, ns, mapID=1411)
    assert first.title.startswith("Take the zeppelin to")


def test_a_hand_in_beside_you():
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = true, objs = {} } }")
    L.execute("MOCK.px, MOCK.py = 0.50, 0.20")
    agree(L, ns)


# ------------------------------------------------------------------------- the modes together, their steps recorded

import itertools, json, os
from pathlib import Path

SNAP = Path(__file__).parent / "fixtures" / "guide_modes.json"
MODES = ("class_first", "run", "skip", "log_full", "far")


def _modes_boot():
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}), 680: _cq("Far Class Quest", 26, 11),
              681: dict(_cq("Later Class Quest", 30, 11), req=20)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413},
              steps={"H": "z400 a100 a102 c100 t102 t100 a101 c101 t101 z400 k1 a680 t680 a681 t681 z17 a103 t103"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26")
    ns.qdb.classKey = None   # (every class quest a key one, as the data had it before 2026-12-16: ns.ClassKey)
    return L, ns


def _steps_with(on):
    L, ns = _modes_boot()
    L.execute("MOCK.px, MOCK.py = %s" % ("0.90, 0.90" if "far" in on else "0.50, 0.20"))
    if "log_full" in on:
        L.execute("MOCK.log = {}; for i = 1, 40 do MOCK.log[i] = { id = 5000 + i, title = 'Filler ' .. i, complete = false, objs = {} } end")
    if "run" in on:
        ns.DungeonCommand("wc")
    ns.ClassCommand("on" if "class_first" in on else "off")   # (said either way: on by default since 2026-12-16)
    ns.GuideInvalidate()
    if "skip" in on:
        ns.GuideSkip()
        ns.GuideInvalidate()
    agree(L, ns, mapID=1441)
    return [f"{s.st.k or ''}{s.st.q or ''} | {s.title} | {s.why or ''}" for s in ns.GuideSteps(8).values()]


def test_the_modes_together_keep_their_recorded_steps():
    """Each combination of the guide's modes, its first eight steps as recorded (tests/fixtures/guide_modes.json).
    A change to the guide's order shows here, mode by mode: if it's meant, record it again with GF_RECORD=1 and say
    why in the commit."""
    got = {}
    for n in range(len(MODES) + 1):
        for on in itertools.combinations(MODES, n):
            got["+".join(on) or "route"] = _steps_with(set(on))
    if os.environ.get("GF_RECORD") or not SNAP.exists():
        SNAP.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    want = json.loads(SNAP.read_text(encoding="utf-8"))
    changed = [k for k in got if got[k] != want.get(k)]
    assert not changed, "steps changed for: " + ", ".join(changed)


# ------------------------------------------------------------------- the arrow's way and the map's line from you
# (2026-12-16, the guide review's stage 1: the map's leg from you is drawn from the arrow's own decision, Arrow.lua's
# ns.WayFromYou read by Pins.lua's arrowLeg; these check the line goes where the arrow points for each way it can go:
# straight, a door out and in, a learned route, round a camp, a camp on a learned route, and the way around on foot)

import math

from tests.test_learning import boot as learning_boot, walk
from tests.test_next_box import boot as box_boot

NEAR = 0.05     # map percent: the same point
ON_LINE = 0.5   # map percent: on the line (a learned route's square, Paths.lua's GRID of 200: the line cuts its corners)


def _seg(pt, a, b):
    """how far pt is from the piece a-b (map percent)"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / n))
    return math.hypot(a[0] + dx * t - pt[0], a[1] + dy * t - pt[1])


def _off(pt, line):
    """how far pt is from the line, and the piece of it nearest (1: the first)"""
    return min((_seg(pt, line[k], line[k + 1]), k + 1) for k in range(len(line) - 1))


def _bearing(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def arrow_and_line(L, ns, mapID=1441, fresh=True):
    """the arrow's way to the step you're on (ns.WayFromYou: its via, or straight at the step) and the map's leg from
    you (ns.GuideWay's fromYou): the kind, the point the arrow heads for on this map, and the line (map percent).
    fresh: the map's leg worked out now, not the one kept from before"""
    if fresh:
        ns.GuideWayReset()
    p = ns.GuideMapPoints(mapID)[1]
    line = [(q.x, q.y) for q in ns.GuideWay(mapID).fromYou.values()]
    via, aim_at = ns.WayFromYou(p.where)[0:2]
    head = via or aim_at
    if head.world:
        hx, hy = ns.MapPosOfWorld(mapID, head.world[1], head.world[2], head.world[3], 0.5)
    elif head.map == mapID or head is p.where:
        hx, hy = head.x, head.y
    else:
        c, n, w = ns.WorldPos(head)
        hx, hy = ns.MapPosOfWorld(mapID, c, n, w, 0.5)
    return (via.kind if via else None), (hx, hy), line


def ends_at_the_arrow(kind, head, line, want):
    """the line's first piece runs from you to the point the arrow heads for"""
    assert kind == want, (kind, want)
    assert math.hypot(line[1][0] - head[0], line[1][1] - head[1]) <= NEAR, (head, line)


def _steps(L, ns, x, y, extra=""):
    L.eval("function(ns) ns.GuideSteps = function() return { { title = 'There', where = { area = 400, x = %s, y = %s%s } } } end end"
           % (x, y, extra))(ns)
    ns.GuideInvalidate()


def _walking(L, ns, path):
    """the walking map's search (Walk.lua) answering path(an, aw, bn, bw) in one go"""
    L.eval("""function(ns)
      ns.WalkBusy = function() return false end
      ns.WalkLater = function(key, run, done) local a, b = run(); if done then done(a, b) end; return true end
      ns.WalkPath = %s
    end""" % path)(ns)


def test_the_map_line_goes_straight_where_the_arrow_does():
    L, ns = box_boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    _walking(L, ns, "function() return nil end")
    _steps(L, ns, 60, 45)
    kind, head, line = arrow_and_line(L, ns)
    assert kind is None and line == [(40, 45), (60, 45)] and head == (60, 45)


def test_the_map_line_goes_by_the_door_the_arrow_points_at():
    L, ns = learning_boot()
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)   # in the Den
    walk(L, ns, [(42.6, 69.2)])                                             # out of its mouth
    # inside, the step out in the valley: out by the door first, on the map as on the arrow
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681")
    _steps(L, ns, 41.0, 62.0)
    kind, head, line = arrow_and_line(L, ns)
    ends_at_the_arrow(kind, head, line, "door")
    assert abs(head[0] - 42.75) < 0.3 and line[-1] == (41.0, 62.0)
    # outside, a giver found indoors: in by the door first
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.50, 0.80; MOCK.gametime = MOCK.gametime + 5")
    _steps(L, ns, 41.2, 68.1, ", inside = true")
    kind, head, line = arrow_and_line(L, ns)
    ends_at_the_arrow(kind, head, line, "door")
    assert line[0] == (50.0, 80.0) and line[-1] == (41.2, 68.1)


def _l_route():
    """an L walked round a cliff on a 5,000-yard map: east along y = 50, then north up x = 60"""
    L, ns = learning_boot()
    L.execute("C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 5000, y = (1 - v.x) * 5000 } end")
    walk(L, ns, [(40 + i * 0.5, 50.0) for i in range(41)] + [(60.0, 50 - i * 0.5) for i in range(1, 21)])
    L.execute("MOCK.px, MOCK.py = 0.45, 0.50")
    _steps(L, ns, 60.0, 40.0)
    arrow_and_line(L, ns)
    ns.WalkPump(1e9)   # (the walked route searched a frame at a time: found)
    return L, ns


def test_the_map_line_follows_the_learned_route_the_arrow_points_along():
    L, ns = _l_route()
    kind, head, line = arrow_and_line(L, ns)
    assert kind == "route" and line[0] == (45.0, 50.0) and line[-1] == (60.0, 40.0)
    # the arrow's bend of the route (Paths.lua's PathVia: the farthest of its squares in a near-straight line from you)
    # is on the line, and the line's first piece heads the way the arrow points (the line cuts the bend's corner by
    # under a square: Paths.lua's walkedLine)
    off, _ = _off(head, line)
    assert off <= ON_LINE, (head, line)
    assert abs(_bearing(line[0], line[1]) - _bearing(line[0], head)) < 5
    # walked on along it, the line kept from before (Pins.lua's WAY_ON): still through where the arrow points
    L.execute("MOCK.px = 0.50; MOCK.gametime = MOCK.gametime + 3")
    kind, head, line = arrow_and_line(L, ns, fresh=False)
    assert kind == "route" and line[0] == (50.0, 50.0) and _off(head, line)[0] <= ON_LINE


def test_the_map_line_goes_round_the_camp_the_arrow_goes_round():
    L, ns = box_boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    _walking(L, ns, "function() return nil end")
    # (a camp well over you between you, at 40, 45, and the step: Danger.lua's way round, past its north side)
    L.eval("""function(ns) ns.DangerVia = function(map, px, py, tx, ty)
        if px < 49 and math.abs(py - 45) < 1 then return { x = 50, y = 40, camp = { lo = 30, hi = 32 } } end end end""")(ns)
    _steps(L, ns, 60, 45)
    kind, head, line = arrow_and_line(L, ns)
    ends_at_the_arrow(kind, head, line, "danger")
    assert line == [(40, 45), (50, 40), (60, 45)]


def test_a_camp_on_the_learned_route_is_gone_round_on_the_map_as_on_the_arrow():
    L, ns = _l_route()
    # (a camp on the road east: Danger.lua's way round it, south of the road)
    L.eval("""function(ns) ns.DangerVia = function(map, px, py, tx, ty)
        if px < 52 and math.abs(py - 50) < 1 and tx > 55 then return { x = 52, y = 53, camp = { lo = 30, hi = 32 } } end end end""")(ns)
    L.execute("MOCK.gametime = MOCK.gametime + 3")   # (the arrow's way of 2 seconds ago forgotten: Paths.lua's cache)
    kind, head, line = arrow_and_line(L, ns)
    ends_at_the_arrow(kind, head, line, "danger")
    assert head == (52, 53) and line[-1] == (60.0, 40.0)


def test_the_map_line_goes_the_way_around_the_arrow_points_along():
    L, ns = box_boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    # (Thousand Needles is world 0-1000 yards; you at 40, 45 are 550 north, 600 west; the step at 60, 45 is 200 yards
    # east, and the walk goes 150 yards south, 200 east and 150 back north: 500, the arrow's way round)
    _walking(L, ns, "function(c, an, aw, bn, bw) return { { an, aw }, { an - 150, aw }, { an - 150, bw }, { bn, bw } }, 500 end")
    _steps(L, ns, 60, 45)
    arrow_and_line(L, ns)                 # (the arrow's search: found)
    # the arrow heads 150 yards along the way (Arrow.lua's ROUND_LOOK): here its first bend, where the line's first
    # piece ends
    kind, head, line = arrow_and_line(L, ns)
    ends_at_the_arrow(kind, head, line, "terrain")
    assert line == [(40, 45), (40, 60), (60, 60), (60, 45)]
    # 60 yards on along it: the arrow still at the bend, never past it (over the corner is what the way goes round;
    # 2026-12-24), on the line the map keeps (and on the one it works out)
    L.execute("MOCK.px, MOCK.py = 0.40, 0.51")
    for fresh in (False, True):
        kind, head, line = arrow_and_line(L, ns, fresh=fresh)
        assert kind == "terrain" and line[0] == (40, 51) and line[1] == (40, 60)
        off, piece = _off(head, line)
        assert off <= NEAR and piece == 1 and head == (40, 60), (head, line)
    # round the last bend, 70 yards short of the step (under Arrow.lua's ROUND_MIN, nothing in the way): the arrow
    # straight at the step, and so is the line
    L.execute("MOCK.px, MOCK.py = 0.60, 0.52")
    kind, head, line = arrow_and_line(L, ns)
    assert kind is None and head == (60, 45)
    assert _off(head, line)[0] <= NEAR and abs(_bearing(line[0], line[1]) - _bearing(line[0], head)) < 5


def test_a_pass_dropped_part_way_changes_nothing_beyond_its_steps():
    # (the guide review's stage 6, 2026-12-16: a pass ended plans, turned modes off and printed as it ran; one dropped
    # part way, its frames replaced by a newer pass, had changed them for nothing. GS.Later: once the pass is kept)
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    L.execute("MOCK.ran = 0")
    GS = ns.GuideShared
    GS.Later(L.eval("function() MOCK.ran = MOCK.ran + 1 end"))      # (outside a pass: at once)
    assert L.eval("MOCK.ran") == 1
    L.execute("local GS = ...; GS.afterQ = {}", GS)                    # (a pass under way, then dropped)
    GS.Later(L.eval("function() MOCK.ran = MOCK.ran + 10 end"))
    assert L.eval("MOCK.ran") == 1
    ns.GuideInvalidate()
    ns.GuideSteps(1)                                                   # (the next pass begins afresh: the dropped one's gone)
    assert L.eval("MOCK.ran") == 1 and GS.afterQ is None
