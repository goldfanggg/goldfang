"""Copies match: the route builder (wowgold/*.py), the play-through (tools/playthrough.py) and the addon (addon/**.lua)
each keep their own copy of some travel and level numbers. (2026-12-16, the guide review's stage 7, one time model: the
copies had drifted with nothing to catch it. Each test names the concept and where every copy lives, and holds them
equal; the Python copies that could import one another now do (journey and the play-through take routetime's), the
Lua ones are read from the source here. Where two copies disagree today the test is marked xfail with both values in
its reason, for the owner to decide which is right; no number was changed.)"""
import re
from pathlib import Path

import pytest

from tools import playthrough as PT
from wowgold import guide as G
from wowgold import journey as J
from wowgold import routetime as RT
from wowgold import walkratio as WR

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "addon" / "Goldfang_Guide"
CORE = ROOT / "addon" / "Goldfang"
RELEASE_QUESTS = ROOT / "release-data" / "Quests.lua"

_LOCAL = re.compile(r"^local\s+([A-Z][A-Z0-9_]*(?:\s*,\s*[A-Z][A-Z0-9_]*)*)\s*=\s*([^{\n]*?)\s*(?:--.*)?$", re.M)
_ARITH = re.compile(r"[\d.\s+*/()-]+")
_CACHE: dict = {}


def _src(path: Path) -> str:
    if path not in _CACHE:
        _CACHE[path] = path.read_text(encoding="utf-8")   # (universal newlines: the files' CRLF and LF alike)
    return _CACHE[path]


def lua_consts(path: Path) -> dict:
    """{NAME: value} of a Lua file's top-level `local NAME[, NAME] = value[, value]` lines whose names are in capitals:
    a number (simple arithmetic worked out), else the text as written. The first line that sets a name wins"""
    out: dict = {}
    for names, values in _LOCAL.findall(_src(path)):
        ns = [n.strip() for n in names.split(",")]
        vs = [v.strip() for v in values.split(",")]
        for n, v in zip(ns, vs):
            if n in out:
                continue
            out[n] = eval(v, {"__builtins__": {}}) if _ARITH.fullmatch(v) else v   # (digits and operators only)
    return out


def lua_const(path: Path, name: str):
    got = lua_consts(path)
    assert name in got, f"{name} isn't a top-level local of {path.name} any more: update this test"
    return got[name]


def lua_fallback(path: Path, pattern: str) -> float:
    """the number a regex's one group finds in a Lua file (a fallback written inline, `x or 14`)"""
    m = re.search(pattern, _src(path))
    assert m, f"{pattern!r} not found in {path.name}: update this test"
    return float(m.group(1))


def release_quests() -> str:
    if not RELEASE_QUESTS.is_file():
        pytest.skip("no release-data/Quests.lua (run from the source)")
    return _src(RELEASE_QUESTS)


def release_zones() -> dict:
    """{area id: zone name} as the shipped quest data names them (its Z[id]="name" lines)"""
    return {int(z): n for z, n in re.findall(r'^Z\[(\d+)\]="([^"]*)"', release_quests(), re.M)}


def run_lua_function(path: Path, header: str, call: str, args):
    """[call(a) for a in args] in real Lua 5.1, the function whose definition starts with header taken from the file"""
    lupa = pytest.importorskip("lupa.lua51")
    m = re.search(re.escape(header) + r"\n.*?\nend\n", _src(path), re.S)
    assert m, f"{header!r} not found in {path.name}: update this test"
    L = lupa.LuaRuntime()
    body = m.group(0).replace("function ns.", "function M.").replace("local function ", "function M.")
    fn = L.execute("local M = {}\n" + body + "\nreturn M." + call)
    return [fn(a) for a in args]


TRAVEL = GUIDE / "Travel.lua"
ORDER = GUIDE / "GuideOrder.lua"
ROUTE = GUIDE / "GuideRoute.lua"
DUNGEONS = GUIDE / "Dungeons.lua"
QUESTDB = CORE / "QuestDB.lua"
COMMON = CORE / "Common.lua"


# ---- travel: speeds and times ---------------------------------------------------------------------------------------

def test_run_speed_on_foot():
    """Running speed on foot, 7 yards a second: routetime.RUN_YPS (the play-through's RUN_YPS is it), journey.RUN_PCT
    (seconds a continent percent: RT.CONTINENT_YARDS / 100 / RT.RUN_YPS) and Travel.lua's RUN."""
    assert lua_const(TRAVEL, "RUN") == RT.RUN_YPS == PT.RUN_YPS == 7
    assert J.RUN_PCT == 36000.0 / 100 / 7 == RT.CONTINENT_YARDS / 100 / RT.RUN_YPS


@pytest.mark.xfail(reason="guide.YD_PER_MIN is 400 yards a minute (6.67 yd/s, guide.walk_min and so journey.walk_sec, "
                          "a map's own walk) while routetime.RUN_YPS and Travel.lua's RUN are 7 yd/s (420 a minute). "
                          "2026-12-16: 420 in the builder played 0.5 to 3.1 h slower to 60 for the four races, so 400 "
                          "stays, an allowance for ground that isn't a straight line", strict=True)
def test_guide_walk_minutes_use_the_same_run_speed():
    """Running speed on foot as guide.walk_min has it: guide.YD_PER_MIN (yards a minute) against routetime.RUN_YPS and
    Travel.lua's RUN (yards a second)."""
    assert G.YD_PER_MIN / 60 == RT.RUN_YPS == lua_const(TRAVEL, "RUN")


def test_mount_level_and_speed():
    """Riding: from level 40, 60% faster. routetime.MOUNT_LEVEL, MOUNT_SPEED (the play-through's are them), guide.py's
    MOUNT_LEVEL and MOUNT_YD_PER_MIN / YD_PER_MIN, and Travel.lua's MOUNT_LEVEL, MOUNT_SPEED."""
    assert (lua_const(TRAVEL, "MOUNT_LEVEL"), lua_const(TRAVEL, "MOUNT_SPEED")) == (RT.MOUNT_LEVEL, RT.MOUNT_SPEED)
    assert (PT.MOUNT_LEVEL, PT.MOUNT_SPEED) == (RT.MOUNT_LEVEL, RT.MOUNT_SPEED) == (40, 1.6)
    assert G.MOUNT_LEVEL == RT.MOUNT_LEVEL
    assert G.MOUNT_YD_PER_MIN / G.YD_PER_MIN == RT.MOUNT_SPEED


def test_flight_speed_and_takeoff():
    """A flight the game's chart hasn't: 23 yards of straight line a second (30 till 2026-12-24: a flight's path, 32 yards
    a second, is 1.4 times its line), and 20 s for the takeoff and landing. routetime.FLY_YPS, FLY_SECS (the
    play-through's FLY_YPS, FLY_SECS are them), journey.FLY_PCT and FLY_WAIT, and Travel.lua's FLY and FLY_OVER."""
    assert lua_const(TRAVEL, "FLY") == RT.FLY_YPS == PT.FLY_YPS == 23
    assert lua_const(TRAVEL, "FLY_OVER") == RT.FLY_SECS == PT.FLY_SECS == J.FLY_WAIT == 20
    assert J.FLY_PCT == 36000.0 / 100 / 23 == RT.CONTINENT_YARDS / 100 / RT.FLY_YPS


def test_boat_crossing():
    """A boat or zeppelin, the wait and the crossing: 240 s. routetime.BOAT_SECS (the play-through's BOAT_SECS and
    journey.DOCK_SEC are it) and Travel.lua's BOAT_SECS. (journey.BOAT_SEC, 420 s, is another thing: getting to the
    dock as well, for the journey without TRIPS.)"""
    assert lua_const(TRAVEL, "BOAT_SECS") == RT.BOAT_SECS == PT.BOAT_SECS == J.DOCK_SEC == 240


def test_hearth_cast_and_cooldown():
    """The hearthstone: 30 s for the cast and the load, an hour's cooldown. Travel.lua's HEARTH_SECS and HEARTH_CD,
    GuideOrder.lua's HEARTH_YARDS (the hearth as a walk: HEARTH_SECS times RUN), and the play-through's HEARTH_SECS and
    HEARTH_CD. (The builder plans no hearth, so routetime has none.)"""
    secs, cd = lua_const(TRAVEL, "HEARTH_SECS"), lua_const(TRAVEL, "HEARTH_CD")
    assert secs == PT.HEARTH_SECS == 30 and cd == PT.HEARTH_CD == 3600
    assert lua_const(ORDER, "HEARTH_YARDS") == secs * lua_const(TRAVEL, "RUN")


def test_teleport_cast():
    """A class teleport (a mage's, a druid's Moonglade): 30 s for the cast and the load. Travel.lua's TELE_SECS and the
    play-through's TELE_SECS."""
    assert lua_const(TRAVEL, "TELE_SECS") == PT.TELE_SECS == 30


def test_a_long_trip():
    """A long trip, 1,500 yards: from here a flight is weighed and the hearth's hand-ins go first. routetime.FAR,
    Travel.lua's FAR (ns.HEARTH_FAR) and GuideOrder.lua's fallback when Travel.lua isn't loaded (ns.HEARTH_FAR or 1500).
    (The play-through's FAR, 600, is another thing: what it calls a walk.)"""
    assert lua_const(TRAVEL, "FAR") == RT.FAR == 1500
    assert lua_fallback(ORDER, r"local FAR = ns\.HEARTH_FAR or (\d+)") == RT.FAR


def test_a_flight_master_near_you():
    """A flight master you haven't talked to within 450 yards: go and learn the flight path. routetime.FP_NEAR and
    Travel.lua's FP_NEAR. (The play-through's FP_NEAR, 300, is another thing: when the reference guide's player has
    passed a flight master.)"""
    assert lua_const(TRAVEL, "FP_NEAR") == RT.FP_NEAR == 450


def test_continent_span():
    """A continent map's span, about 36,000 yards. routetime.CONTINENT_YARDS (the play-through's CONT_YARDS is it, and
    journey's RUN_PCT and FLY_PCT are worked out from it). No Lua copy: the addon has the game's own map sizes."""
    assert PT.CONT_YARDS == RT.CONTINENT_YARDS == 36000.0


def test_walk_ratio_cap():
    """The most a walk counts over its straight line: 4. wowgold.walkratio.MAX_FACTOR and Travel.lua's MAX_RATIO."""
    assert lua_const(TRAVEL, "MAX_RATIO") == WR.MAX_FACTOR == 4


def test_mount_cost():
    """Riding at 40: 100 g (1,000,000 copper). routetime.MOUNT_COST (the builder's and the play-through's clock) and
    Common.lua's ns.MountTargets (the gold goal at 40 when you haven't set your own)."""
    got = lua_fallback(COMMON, r"level = 40, gold = \(g\.level == 40 and g\.gold\) or (\d+)")
    assert got == RT.MOUNT_COST == PT.MOUNT_COST == 1_000_000


# ---- travel: docks and flight masters -------------------------------------------------------------------------------

def _transport():
    return re.findall(r'\{ side = "(\w)", what = "[^"]+", from = \{ (\d+), [\d.]+, [\d.]+ \}, '
                      r'to = \{ (\d+), [\d.]+, [\d.]+ \} \}', _src(TRAVEL))


def test_docks_journey_and_travel_lua():
    """The boats and zeppelins between the continents. routetime.DOCKS (held to Travel.lua's TRANSPORT place for place
    by tests/test_routetime.py), journey.DOCKS (pairs of zone names, each side's) and Travel.lua's TRANSPORT (zone ids,
    named here by the shipped quest data's zone list)."""
    zn = release_zones()
    rows = _transport()
    assert rows
    for f in ("A", "H"):
        lua = {frozenset((zn[int(a)], zn[int(b)])) for side, a, b in rows if side in (f, "B")}
        lua = {p for p in lua if len(p) == 2 and p <= set(J.GEO)}   # (within one zone, or to Zephras Isle, off its map)
        # (a crossing on one continent is the journey's only where there's no way on foot: Teldrassil's. The Menethil
        # ship's stop at Southshore isn't)
        over = {p for p in lua if len({J.GEO[z][0] for z in p}) == 2}
        assert over == {frozenset(p) for p in J.DOCKS[f]}, f
        assert {frozenset(p) for p in J.FERRIES[f]} - {frozenset(("Darnassus", "Darkshore"))} <= lua - over, f


def _flight_zones(f: str) -> set:
    zn = release_zones()
    m = re.search(r'\["flight"\]="([^"]*)"', release_quests())
    assert m
    return {zn.get(z, str(z)) for _, side, z, _x, _y in RT.flights(m.group(1)) if not side or f in side}


def test_the_journeys_flight_zones_have_flight_masters():
    """The zones with a flight master of your side. journey.FLIGHTS (a hand list, the journey's trips) against the
    shipped quest data's flight masters (ns.qdb.svc["flight"], which routetime.Travel and Travel.lua go by). Darnassus is
    on the journey's list for the one beside it, Rut'theran Village's in Teldrassil (the list's own note: "a capital's
    own or the one beside it")."""
    for f in ("A", "H"):
        real = _flight_zones(f)
        if "Teldrassil" in real:
            real.add("Darnassus")
        assert J.FLIGHTS[f] <= real, (f, sorted(J.FLIGHTS[f] - real))


def test_every_flight_master_zone_on_the_journeys_map_is_on_its_list():
    """The zones with a flight master of your side, the other way round: every zone on the journey's map (journey.GEO)
    with a flight master of your side in the shipped quest data (ns.qdb.svc["flight"]) is on journey.FLIGHTS."""
    for f in ("A", "H"):
        missing = {z for z in _flight_zones(f) if z in J.GEO} - J.FLIGHTS[f]
        assert not missing, (f, sorted(missing))


# ---- level windows --------------------------------------------------------------------------------------------------

def test_how_far_over_you_a_quest_is_taken():
    """A quest is taken up to 5 levels over you (red: 5 over). routetime.RED_GAP (the builder's measure),
    GuideRoute.lua's RED_GAP (ns.GuideCanTake) and Dungeons.lua's RED_GAP."""
    assert lua_const(ROUTE, "RED_GAP") == lua_const(DUNGEONS, "RED_GAP") == RT.RED_GAP == 5


@pytest.mark.xfail(reason="journey.LEVEL_AHEAD is 3 (the journey takes a quest up to 3 over you when it orders the "
                          "zones) while the guide takes one up to 5 over (GuideRoute.lua's RED_GAP, measured "
                          "2026-12-03) and routetime.RED_GAP is 5 too. 2026-12-16, the owner: 3; the guide at 3 played "
                          "5 to 7 h slower to 60 for the Alliance's warriors; the owner: keep 5", strict=True)
def test_the_journey_takes_quests_as_far_ahead_as_the_guide():
    """A quest taken up to N levels over you, as the journey plans it: journey.LEVEL_AHEAD against GuideRoute.lua's
    RED_GAP (and routetime.RED_GAP)."""
    assert J.LEVEL_AHEAD == lua_const(ROUTE, "RED_GAP") == RT.RED_GAP


def test_objectives_over_you_wait():
    """Objectives more than 2 levels over you wait. routetime.OWN_OVER, GuideRoute.lua's OWN_OVER, and journey.HARD_OVER
    (3: "this many over you wait", so OWN_OVER + 1). (The journey counts the quest's level, the addon the fight's; that
    is another difference, of rule not number, for a later stage.)"""
    assert lua_const(ROUTE, "OWN_OVER") == RT.OWN_OVER == J.HARD_OVER - 1 == 2


def test_grey_level():
    """The highest quest level that's grey at your level (the game's steps). guide.grey_level and QuestDB.lua's
    ns.GreyLevel (run here in Lua), at every level 1 to 70."""
    levels = list(range(1, 71))
    got = run_lua_function(QUESTDB, "function ns.GreyLevel(level)", "GreyLevel", levels)
    assert [int(g) for g in got] == [G.grey_level(lv) for lv in levels]


def _zero_diff_py(level):
    return next((z for top, z in RT.ZERO_DIFF if level <= top), 17)


def test_zero_difference_to_59():
    """The zero-difference levels (a mob that far under you gives no XP): routetime.ZERO_DIFF and GuideRoute.lua's
    zeroDiff (run here in Lua), at levels 1 to 59."""
    levels = list(range(1, 60))
    got = run_lua_function(ROUTE, "local function zeroDiff(l)", "zeroDiff", levels)
    assert [int(g) for g in got] == [_zero_diff_py(lv) for lv in levels]


def test_zero_difference_at_60():
    """The zero-difference levels at 60: routetime.ZERO_DIFF and GuideRoute.lua's zeroDiff."""
    assert int(run_lua_function(ROUTE, "local function zeroDiff(l)", "zeroDiff", [60])[0]) == _zero_diff_py(60)


def test_starter_quests_up_to_level_14():
    """A starting zone's quests up to level 14 are its races' own. guide.STARTER_MAX, written into the shipped data as
    ns.qdb.startMax by questdb.render, and QuestDB.lua's fallback for older data (db().startMax or 14)."""
    assert lua_fallback(QUESTDB, r"db\(\)\.startMax or (\d+)") == G.STARTER_MAX == 14
    m = re.search(r"ns\.qdb\.startMax = (\d+)", release_quests())
    assert m and int(m.group(1)) == G.STARTER_MAX


def test_starting_zones_shipped_as_the_builder_has_them():
    """Each race's starting zone. guide.STARTERS (zone name: race bits), written into the shipped data as ns.qdb.starts
    (area id: race bits) by questdb.render, which QuestDB.lua and GuideRoute.lua read."""
    zone_id = {n: z for z, n in release_zones().items()}
    want: dict = {}
    for side in G.STARTERS.values():
        for name, bits in side.items():
            if name in zone_id:
                want[zone_id[name]] = want.get(zone_id[name], 0) | bits
    m = re.search(r"ns\.qdb\.starts = \{([^}]*)\}", release_quests())
    assert m
    shipped = {int(z): int(b) for z, b in re.findall(r"\[(\d+)\]=(\d+)", m.group(1))}
    assert shipped == want


@pytest.mark.xfail(reason="the addon holds you in your starting zone while you're under level 12 (GuideOrder.lua's "
                          "GuideChooseZone, `level < 12`) while the builder plans the starting zone's quests to level "
                          "14 (guide.STARTER_MAX); one is your level, the other the quests'. 2026-12-16: 14 played the "
                          "same to 60 for six races but held a Human at 12 in Westfall to Elwynn: 12 stays", strict=True)
def test_starting_zone_held_as_long_as_the_builder_plans_it():
    """How long your starting zone comes first: GuideOrder.lua's `start == cur or level < 12` against
    guide.STARTER_MAX."""
    assert lua_fallback(ORDER, r"start == cur or level < (\d+)") == G.STARTER_MAX
