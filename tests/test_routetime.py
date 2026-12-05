"""The route's time as the play-through plays it (wowgold.routetime.hours, 2026-11-25: the journey builder picks Fast's
way with it, and its own measure had ranked the ways against the play-through)."""
from wowgold import routetime as RT
from wowgold.advisor import XP_TO_NEXT


def _db(quests, zones=None):
    return {"quests": quests, "npcs": {}, "objects": {}, "items": {},
            "zones": zones or {1: "Durotar", 2: "The Barrens"}}


def _xp_to(level):
    return sum(XP_TO_NEXT[lv] for lv in range(1, level))


def test_a_trip_to_another_zone_takes_time_without_the_games_maps():
    # (the builder's database has no maps yet: every zone was nameless, the trips between them free)
    q = {"lvl": 1, "xp": 100}
    here = RT.hours(_db({7: q}), "H", [("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 1, 52.0, 50.0)], level=60)[0]
    there = RT.hours(_db({7: q}), "H", [("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 2, 50.0, 50.0)], level=60)[0]
    assert there - here > 60 / 3600   # (on foot: the zones a continent apart, no flight paths learnt)


def test_kills_pay_as_the_play_through_counts_them():
    # each mob of the objective, two kills for each item; the XP of a kill at your level
    q = {"lvl": 1, "xp": 0, "obj": {"n": [10], "i": [20]}, "counts": {10: 8, 20: 3}}
    assert RT.objective_kills(q) == 8 + 6
    h, qxp, reached = RT.hours(_db({7: q}), "H", [("accept", 7, 1, 50.0, 50.0), ("objective", 7, 1, 50.0, 50.0)],
                               level=60)
    assert abs(h * 3600 - (2 * RT.TALK_SECS + 14 * RT.KILL_SECS)) < 1e-6
    assert reached == 2   # (14 kills of 50 XP: past level 1's 400)


def test_a_quest_too_high_for_you_waits_and_with_nothing_else_you_grind_to_it():
    low = {"lvl": 1, "xp": 100}
    high = {"lvl": 10, "xp": 1000}
    walk = [("accept", 8, 1, 50.0, 50.0), ("turnin", 8, 1, 50.0, 50.0),
            ("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 1, 50.0, 50.0)]
    h, qxp, reached = RT.hours(_db({7: low, 8: high}), "H", walk, level=60)
    assert qxp == 1100   # (both done: the low one first, then ground up to the high one's)
    ground = sum((XP_TO_NEXT[lv] - (100 if lv == 1 else 0)) / RT.kill_xp_at(lv) * RT.KILL_SECS / RT.GRIND_SHARE
                 for lv in range(1, 10 - RT.RED_GAP))
    assert h * 3600 >= ground


def test_a_quest_grey_when_you_come_to_it_is_passed_over():
    q = {"lvl": 5, "xp": 500}
    h, qxp, _ = RT.hours(_db({7: q}), "H", [("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 1, 50.0, 50.0)], level=60,
                         start_xp=_xp_to(20))
    assert qxp == 0 and h == 0


def test_the_map_youre_on_comes_first():
    # (the guide's: what's left here, in the route's order, before the route's next step elsewhere)
    qs = {7: {"lvl": 1, "xp": 10}, 8: {"lvl": 1, "xp": 10}, 9: {"lvl": 1, "xp": 10}}
    walk = [("accept", 7, 1, 50.0, 50.0), ("accept", 8, 2, 50.0, 50.0), ("accept", 9, 1, 50.0, 50.0),
            ("turnin", 7, 1, 50.0, 50.0), ("turnin", 9, 1, 50.0, 50.0), ("turnin", 8, 2, 50.0, 50.0)]
    one_trip = RT.hours(_db(qs), "H", walk, level=60)[0]
    by_order = [("accept", 7, 1, 50.0, 50.0), ("accept", 9, 1, 50.0, 50.0), ("turnin", 7, 1, 50.0, 50.0),
                ("turnin", 9, 1, 50.0, 50.0), ("accept", 8, 2, 50.0, 50.0), ("turnin", 8, 2, 50.0, 50.0)]
    assert abs(one_trip - RT.hours(_db(qs), "H", by_order, level=60)[0]) < 1e-9


def test_finish_grinds_what_the_route_leaves_short():
    q = {"lvl": 1, "xp": 100}
    walk = [("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 1, 50.0, 50.0)]
    short = RT.hours(_db({7: q}), "H", walk, level=5)
    done = RT.hours(_db({7: q}), "H", walk, level=5, finish=True)
    assert short[2] == 1 and done[0] > short[0]


# ------------------------------------------------------------------ the trips as the guide takes them (Travel.lua's twin)
def _place(m, x, y):
    """a flat world: map m's percent as 100 yards each, every map on one continent unless m >= 100"""
    return ("K" if m < 100 else m, x * 100.0, y * 100.0)


def _trip(flights=(), f="H"):
    return RT.Travel({"flights": list(flights)}, f, _place)


def test_a_long_trip_is_walked_until_you_know_the_flight_paths_at_both_ends():
    t = _trip([(1, "H", 1, 1.0, 0.0), (2, "H", 1, 99.0, 0.0)])
    a, b = _place(1, 0.0, 0.0), _place(1, 100.0, 0.0)
    walk = 10000 / RT.RUN_YPS
    assert abs(t.go(a, b) - walk) < 1e-6
    t.learn(a)                       # (100 yd from the first: learnt)
    assert abs(t.go(a, b) - walk) < 1e-6   # (only one known: nowhere to fly to)
    t.learn(b)
    flown = t.go(a, b)
    assert flown < walk / 3
    assert abs(flown - (100 / RT.RUN_YPS + RT.TALK_SECS + 9800 / RT.FLY_YPS + RT.FLY_SECS + 100 / RT.RUN_YPS)) < 1e-6


def test_a_flight_master_is_learnt_only_when_you_pass_close_by_and_only_your_sides():
    t = _trip([(1, "A", 1, 2.0, 0.0), (2, "H", 1, 50.0, 0.0)])
    secs, at = t.learn(_place(1, 0.0, 0.0))
    assert secs == 0.0 and not t.known   # (the Alliance's isn't yours)
    secs, at = t.learn(_place(1, 46.0, 0.0))   # (400 yd off: within FP_NEAR)
    assert at == _place(1, 50.0, 0.0) and len(t.known) == 1
    assert abs(secs - (400 / RT.RUN_YPS + RT.TALK_SECS)) < 1e-6
    assert t.learn(_place(1, 46.0, 0.0))[0] == 0.0   # (once)


def test_another_continent_goes_by_the_dock_and_lands_at_its_far_end():
    t = RT.Travel({"flights": []}, "A", lambda m, x, y: ({11: "K", 148: "L"}.get(m, "K"), x * 100.0, y * 100.0))
    a = ("K", 5.0 * 100, 60.0 * 100)
    b = ("L", 32.4 * 100, 50.0 * 100)
    secs = t.go(a, b)
    to_dock = ((5.0 - 5.0) ** 2 + (60.0 - 63.4) ** 2) ** 0.5 * 100   # (the Auberdine boat, nearest of the Alliance's)
    off = (50.0 - 43.8) * 100
    assert abs(secs - (to_dock / RT.RUN_YPS + RT.TALK_SECS + RT.BOAT_SECS + off / RT.RUN_YPS)) < 1e-6
    assert _trip().go(_place(1, 0, 0), _place(100, 0, 0)) == RT.BOAT_SECS   # (Forever's own lands: no dock to it)


def test_the_docks_are_travel_luas():
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang_Guide" / "Travel.lua").read_text(encoding="utf-8")
    lua = [(s, (int(a), float(ax), float(ay)), (int(b), float(bx), float(by))) for s, a, ax, ay, b, bx, by in re.findall(
        r'\{ side = "(\w)", what = "[^"]+", from = \{ (\d+), ([\d.]+), ([\d.]+) \}, to = \{ (\d+), ([\d.]+), ([\d.]+) \} \}', src)]
    assert lua and lua == list(RT.DOCKS)


def test_flights_read_the_services_string_as_the_addon_does():
    got = RT.flights("123@AH@Tarn Ember@1:50.5,40,51,41|14:10,20#9@H@Bank Ember@2:5,6#junk")
    assert got == [(123, "AH", 1, 50.5, 40.0), (123, "AH", 14, 10.0, 20.0), (9, "H", 2, 5.0, 6.0)]


def test_a_quest_waiting_on_the_one_before_it_doesnt_stop_the_walk():
    # (2026-11-26: the lowest accept waiting was taken for the level to grind to, and one waiting on its chain's first
    # part, not on your level, stopped the walk: the rest ground to 60)
    first = {"lvl": 10, "xp": 1000}
    second = {"lvl": 2, "xp": 100, "pre": [8]}
    walk = [("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 1, 50.0, 50.0),
            ("accept", 8, 1, 50.0, 50.0), ("turnin", 8, 1, 50.0, 50.0)]
    h, qxp, reached = RT.hours(_db({7: second, 8: first}), "H", walk, level=60)
    assert qxp >= 1000 + 100 * 0.1   # (the first part done once you'd ground up to it; the second after it)


def test_a_walk_goes_round_a_camp_well_over_you():
    q = {"lvl": 1, "xp": 0}
    walk = [("accept", 7, 1, 42.0, 50.0), ("turnin", 7, 1, 58.0, 50.0)]   # (a walk, not a flight)
    plain = RT.hours(_db({7: q}), "H", walk, level=60)[0]
    db = _db({7: q})
    db["camps"] = {1: "50,50,3,30,32,0,A,Tarn Ember's guards"}
    round_it = RT.hours(db, "H", walk, level=60)[0]
    assert round_it > plain


# ------------------------------------------------------------------ riding and a kill's time by level (2026-11-30)
def test_from_40_you_ride_on_every_walk_and_trip():
    # (Forever's riding at 40, the first mount free and 60% faster: the builder and the play-through by one measure)
    assert (RT.MOUNT_LEVEL, RT.MOUNT_SPEED) == (40, 1.6)
    assert RT.run_yps() == RT.run_yps(1) == RT.run_yps(39) == RT.RUN_YPS
    assert RT.run_yps(40) == RT.run_yps(60) == RT.RUN_YPS * 1.6
    a, b = _place(1, 0.0, 0.0), _place(1, 100.0, 0.0)
    assert abs(_trip().go(a, b, level=39) - 10000 / RT.RUN_YPS) < 1e-6
    assert abs(_trip().go(a, b, level=40) - 10000 / (RT.RUN_YPS * 1.6)) < 1e-6
    t = _trip([(1, "H", 1, 4.0, 0.0)])
    assert abs(t.learn(_place(1, 0.0, 0.0), 45)[0] - (400 / (RT.RUN_YPS * 1.6) + RT.TALK_SECS)) < 1e-6


def test_a_kill_takes_longer_as_you_level():
    # (KILL_SECS at every level had the play-through's 40-60 at 51-64k XP an hour, past every human benchmark)
    pace = RT.KILL_PACE
    assert RT.kill_time(1) == RT.kill_time(5) == 25 and RT.kill_time(10) == RT.kill_time(30) == 33
    assert (RT.kill_time(40), RT.kill_time(50), RT.kill_time(60), RT.kill_time(70)) == (42, 55, 62, 62)
    assert RT.kill_time(45) == (42 + 55) / 2 and RT.kill_time(None) == RT.KILL_SECS
    secs = [RT.kill_time(lv) for lv in range(1, 61)]
    assert secs == sorted(secs)
    assert RT.kill_time(50, ((1, 25.0),)) == 25 and RT.kill_time(50, pace) == 55   # (another pace's points)


def test_the_kills_and_the_grinding_go_by_your_levels_kill_time():
    q = {"lvl": 45, "xp": 0, "obj": {"n": [10]}, "counts": {10: 10}}
    walk = [("accept", 7, 1, 50.0, 50.0), ("objective", 7, 1, 50.0, 50.0)]
    h = RT.hours(_db({7: q}), "H", walk, level=60, start_xp=_xp_to(45))[0]
    assert abs(h * 3600 - (2 * RT.TALK_SECS + 10 * RT.kill_time(45))) < 1e-6
    h, _, reached = RT.hours(_db({}), "H", [], level=52, start_xp=_xp_to(50), finish=True)
    ground = sum(XP_TO_NEXT[lv] / RT.kill_xp_at(lv) * RT.kill_time(lv) / RT.GRIND_SHARE for lv in (50, 51))
    assert reached == 50 and abs(h * 3600 - ground) < 1e-6
