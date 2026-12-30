"""The route's time as the play-through plays it (wowgold.routetime.hours, 2026-11-25: the journey builder picks Fast's
way with it, and its own measure had ranked the ways against the play-through)."""
import pytest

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
    # (2026-12-06: an item counts as kills when a mob drops it; one no mob drops is gathered: the item a mob's here)
    db = _db({7: q})
    db["items"] = {20: {"n": [10]}}
    h, qxp, reached = RT.hours(db, "H", [("accept", 7, 1, 50.0, 50.0), ("objective", 7, 1, 50.0, 50.0)], level=60)
    assert abs(h * 3600 - (2 * RT.TALK_SECS + 14 * RT.kill_time(1))) < 1e-6
    assert reached == 2   # (14 kills of 50 XP: past level 1's 400)


def test_a_quest_too_high_for_you_waits_and_with_nothing_else_you_grind_to_it():
    low = {"lvl": 1, "xp": 100}
    high = {"lvl": 10, "xp": 1000}
    walk = [("accept", 8, 1, 50.0, 50.0), ("turnin", 8, 1, 50.0, 50.0),
            ("accept", 7, 1, 50.0, 50.0), ("turnin", 7, 1, 50.0, 50.0)]
    h, qxp, reached = RT.hours(_db({7: low, 8: high}), "H", walk, level=60)
    assert qxp == 1100   # (both done: the low one first, then ground up to the high one's)
    ground = sum((XP_TO_NEXT[lv] - (100 if lv == 1 else 0)) / RT.kill_xp_at(lv) * RT.kill_time(lv) / RT.GRIND_SHARE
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
    t = _trip([(9000001, "H", 1, 1.0, 0.0), (9000002, "H", 1, 99.0, 0.0)])   # (not on the game's chart: a straight line)
    a, b = _place(1, 0.0, 0.0), _place(1, 100.0, 0.0)
    walk = 10000 / RT.RUN_YPS
    assert abs(t.go(a, b) - walk) < 1e-6
    t.learn(a)                       # (100 yd from the first: learnt)
    assert abs(t.go(a, b) - walk) < 1e-6   # (only one known: nowhere to fly to)
    t.learn(b)
    flown = t.go(a, b)
    assert flown < walk / 2.5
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
    a = ("K", 4.6 * 100, 60.0 * 100)
    b = ("L", 32.4 * 100, 50.0 * 100)
    secs = t.go(a, b)
    to_dock = ((4.6 - 4.6) ** 2 + (60.0 - 57.1) ** 2) ** 0.5 * 100   # (the Auberdine boat, Menethil's north pier)
    off = (50.0 - 43.8) * 100
    assert abs(secs - (to_dock / RT.RUN_YPS + RT.TALK_SECS + RT.BOAT_SECS + off / RT.RUN_YPS)) < 1e-6
    assert _trip().go(_place(1, 0, 0), _place(100, 0, 0)) == RT.BOAT_SECS   # (Forever's own lands: no dock to it)


def test_a_flight_goes_stop_by_stop_over_the_paths_you_know():
    """2026-12-24, the play review: a flight was its straight line, 1.7 times too quick for one with stops, and any two
    flight masters you know were taken for joined"""
    from wowgold.flight_data import LEGS
    (a, b), first = next(((x, y), s) for (x, y), s in LEGS.items()
                         if any(p == y and q != x and (x, q) not in LEGS for p, q in LEGS))
    c = next(q for p, q in LEGS if p == b and q != a and (a, q) not in LEGS)
    rows = RT.flight_rows({a, b, c})
    assert rows[a][c] == first + LEGS[(b, c)]
    assert c not in RT.flight_rows({a, c}).get(a, {})   # (the stop between them not known: no such flight)
    fms = [(a, "H", 1, 1.0, 0.0), (b, "H", 1, 50.0, 50.0), (c, "H", 1, 99.0, 0.0)]
    t = _trip(fms)
    for x in (1.0, 99.0):
        t.learn(_place(1, x, 0.0))
    walk = t.go(_place(1, 1.0, 0.0), _place(1, 99.0, 0.0))
    assert abs(walk - 9800 / RT.RUN_YPS) < 1e-6
    t.learn(_place(1, 50.0, 50.0))
    assert t.flight(_place(1, 1.0, 0.0), _place(1, 99.0, 0.0)) == rows[a][c] + RT.FLY_SECS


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
    # (KILL_SECS at every level had the play-through's 40-60 at 51-64k XP an hour, past every human benchmark; the
    # hand-drawn curve that followed, KILL_PACE, is kept by its points; 2026-12-05 the default is wowgold.killtime's)
    pace = RT.KILL_PACE
    assert (RT.kill_time(1, pace), RT.kill_time(5, pace), RT.kill_time(10, pace), RT.kill_time(30, pace)) == (25, 25, 33, 33)
    assert tuple(RT.kill_time(lv, pace) for lv in (40, 50, 60, 70)) == (42, 55, 62, 62)
    assert RT.kill_time(45, pace) == (42 + 55) / 2 and RT.kill_time(None) == RT.KILL_SECS
    secs = [RT.kill_time(lv) for lv in range(1, 61)]   # (the classes' average: the builder's)
    assert secs[-1] > 2 * secs[0] and all(secs[i + 10] > secs[i] for i in range(50))
    assert RT.kill_time(50, ((1, 25.0),)) == 25 and RT.kill_time(50, pace) == 55   # (another pace's points)


def test_the_kills_and_the_grinding_go_by_your_levels_kill_time():
    q = {"lvl": 45, "xp": 0, "obj": {"n": [10]}, "counts": {10: 10}}
    walk = [("accept", 7, 1, 50.0, 50.0), ("objective", 7, 1, 50.0, 50.0)]
    h = RT.hours(_db({7: q}), "H", walk, level=60, start_xp=_xp_to(45))[0]
    assert abs(h * 3600 - (2 * RT.TALK_SECS + 10 * RT.kill_time(45))) < 1e-6
    h, _, reached = RT.hours(_db({}), "H", [], level=52, start_xp=_xp_to(50), finish=True)
    ground = sum(XP_TO_NEXT[lv] / RT.kill_xp_at(lv) * RT.kill_time(lv) / RT.GRIND_SHARE for lv in (50, 51))
    # (the 50 to 52 ground pays ~86 g of loot: under the mount's 100 g, so no trip to the riding trainer in it)
    assert reached == 50 and abs(h * 3600 - ground) < 1e-6


# ------------------------------------------------------------------ the clock made honest (2026-12-06)
def test_the_mount_is_bought_when_the_money_is_there_not_given_at_40():
    # (Forever's riding at 40 costs 100 g with the first mount: on foot until your money covers it)
    assert RT.MOUNT_COST == 1_000_000
    assert RT.run_yps(45, False) == RT.RUN_YPS and RT.run_yps(30, True) == RT.RUN_YPS * RT.MOUNT_SPEED
    assert RT.run_yps(45) == RT.RUN_YPS * RT.MOUNT_SPEED                   # (no say: by level, as before)
    walk = [("accept", 7, 1, 10.0, 50.0), ("turnin", 7, 1, 10.0, 50.0), ("accept", 8, 1, 30.0, 50.0)]
    poor = {7: {"lvl": 40, "xp": 10}, 8: {"lvl": 40, "xp": 10}}
    rich = {7: {"lvl": 40, "xp": 10, "money": RT.MOUNT_COST}, 8: {"lvl": 40, "xp": 10}}
    on_foot = RT.hours(_db(poor), "H", walk, level=60, start_xp=_xp_to(41))[0] * 3600
    riding = RT.hours(_db(rich), "H", walk, level=60, start_xp=_xp_to(41))[0] * 3600
    # (the trip to the trainer, then the walk after it ridden: 60% quicker)
    walked = on_foot - 2 * RT.TALK_SECS - RT.TALK_SECS
    assert abs((riding - RT.MOUNT_TRIP_SECS) - (on_foot - walked + walked / RT.MOUNT_SPEED)) < 1e-6


def test_the_trainer_is_paid_before_the_mount():
    # (2026-12-17, the builder's 40-50: it bought the mount at 40-42 on money the play-through spends at its trainer,
    # and rode the 40s the play-through walks; the play-through bought it at 45-49)
    assert RT.TRAIN_DUE[40] > 100_000 and 45 * 10_000 < sum(c for lv, c in RT.TRAIN_DUE.items() if lv <= 40) < 60 * 10_000
    walk = [("accept", 7, 1, 10.0, 50.0), ("turnin", 7, 1, 10.0, 50.0), ("accept", 8, 1, 30.0, 50.0)]
    just = {7: {"lvl": 40, "xp": 10, "money": RT.MOUNT_COST}, 8: {"lvl": 40, "xp": 10}}
    level_up = {7: {"lvl": 41, "xp": _xp_to(42) - _xp_to(41), "money": RT.MOUNT_COST}, 8: {"lvl": 40, "xp": 10}}
    start = _xp_to(41)
    # (from 41 with nothing owed: the mount's money buys it, the trip to the riding trainer in the time)
    riding = RT.hours(_db(just), "H", walk, level=60, start_xp=start)[0] * 3600
    assert riding > RT.MOUNT_TRIP_SECS
    # (the same money, the hand-in taking you to 42: 42's spells paid first, so no mount and no trip)
    walking = RT.hours(_db(level_up), "H", walk, level=60, start_xp=start)[0] * 3600
    assert walking < RT.MOUNT_TRIP_SECS


def test_only_a_quest_with_a_fight_level_and_no_group_is_held_as_the_guide_holds_it():
    # (2026-12-17, the Orc's 20-40 9.5 h over the play-through: Guide.lua's holdOf holds a quest's objectives only by its
    # mobs' fight level, never a group quest's; the builder held every quest to its level - OWN_OVER, so it left zones
    # with deliveries and group quests undone and came back for them: Humbert's Sword, The Tear of the Moons)
    npcs = {10: {"name": "Ogre", "min": 30, "max": 30, "zone": 1, "f": None, "spawns": {1: [(50.0, 50.0)] * 20}}}
    quests = {7: {"lvl": 30, "xp": 1000, "obj": {"i": [20]}, "counts": {20: 1}},           # (no fight: an item no mob drops)
              8: {"lvl": 30, "xp": 1000, "obj": {"n": [10]}, "counts": {10: 1}},           # (its ogres, 5 over you)
              9: {"lvl": 30, "xp": 1000, "obj": {"n": [10]}, "counts": {10: 1}, "grp": 3}}  # (a group quest)
    db = _db(quests)
    db["npcs"], db["items"] = npcs, {20: {}}

    def handed_in(q, level=26):   # (26: short of 28, where 8 is released)
        walk = [("accept", q, 1, 50.0, 50.0), ("objective", q, 1, 50.0, 50.0), ("turnin", q, 1, 50.0, 50.0)]
        return RT.hours(db, "H", walk, level=level, start_xp=_xp_to(25))[1] > 0
    assert handed_in(7) and handed_in(9)
    assert not handed_in(8)   # (held: its fight more than OWN_OVER over you, and nothing else to do)
    assert handed_in(8, 60)   # (ground to where it's released, as the guide's grind step does: then done)


def test_a_quest_the_data_knows_nothing_of_is_its_levels_usual_quest_in_its_work_too():
    # (2026-12-06: Forever's own quests, no XP and no counts in the data, paid their level's usual XP for a kill or two)
    usual = RT.usual_counts([(50, {"n": [10, 1, 1], "i": [8]}), (51, {"n": [8], "o": [], "i": []}),
                             (20, {"n": [5]})])
    assert usual[50] == {"n": 5, "i": 8} and usual[20] == {"n": 5}               # (the mean: the work adds up)
    assert RT.usual_of(usual, 52, "n") == 5 and RT.usual_of(usual, 50, "o") == 1 and RT.usual_of(None, 50, "n") == 1
    npcs = {1: {"spawns": {1: [(1, 1)] * 20}}, 2: {"spawns": {1: [(5, 5)]}}}    # (2: a named mob)
    items = {3: {"n": [2]}}
    known = {"lvl": 50, "xp": 6000, "obj": {"n": [1]}}                         # (Classic's: its one is one)
    unknown = {"lvl": 50, "obj": {"n": [1, 2], "i": [3]}}
    assert RT.objective_kills(known, usual, npcs, items) == 1
    assert RT.objective_kills(unknown, usual, npcs, items) == 5 + 1 + 2 * 1    # (the named mob and its item: one)
    assert RT.objective_kills(unknown) == 4                                    # (no usual counts: one each, as before)


def test_what_only_objects_hold_is_gathered_not_killed():
    # (2026-12-06: two kills an item, a fight, a rest and their XP, for every mushroom picked)
    q = {"lvl": 30, "xp": 0, "obj": {"o": [5], "i": [20, 21]}, "counts": {5: 2, 20: 4, 21: 3}}
    items = {20: {"o": [6]}, 21: {"n": [10]}}
    assert RT.objective_kills(q, None, {}, items) == 6 and RT.objective_gathers(q, None, {}, items) == 2 + 4
    db = _db({7: q})
    db["items"] = items
    h = RT.hours(db, "H", [("accept", 7, 1, 50.0, 50.0), ("objective", 7, 1, 50.0, 50.0)], level=60,
                 start_xp=_xp_to(30))[0]
    assert abs(h * 3600 - (2 * RT.TALK_SECS + 6 * RT.kill_time(30) + 6 * RT.GATHER_SECS)) < 1e-6


def test_elites_need_a_party_found_for_them_and_pay_double_split_with_it():
    assert RT.elite_party(50) > 1 and RT.elite_party(50, cls="HUNTER") == 1 and RT.elite_party(50, group=3) == 3
    assert RT.mob_xp(50, 50, 1, elite=True) == 2 * RT.mob_xp(50, 50, 1)
    assert RT.mob_xp(50, 50, 2, group=2) == RT.mob_xp(50, 50, 1)
    q = {"lvl": 50, "xp": 0, "obj": {"n": [10]}, "counts": {10: 6}}
    walk = [("accept", 7, 1, 50.0, 50.0), ("objective", 7, 1, 50.0, 50.0)]
    alone = RT.hours(_db({7: q}), "H", walk, level=60, start_xp=_xp_to(50))[0]
    elite = RT.hours(_db({7: dict(q, grp=3)}), "H", walk, level=60, start_xp=_xp_to(50))[0]
    # (a party of three kills an elite about as quickly as you a normal mob; finding it is the cost)
    assert elite * 3600 > alone * 3600 + RT.GROUP_FIND_SECS / 2


def test_a_dungeon_run_takes_the_part_of_it_your_quests_need():
    full, xp, n = RT.dungeon_run(20, 1581)                                     # (the Deadmines, the dump's spawns)
    half = RT.dungeon_run(20, 1581, 0.5)
    least = RT.dungeon_run(20, 1581, 0.01)
    assert 30 * 60 < full < 75 * 60 and half[0] < full and xp > 0 and n == 198
    assert least[0] == RT.dungeon_run(20, 1581, RT.DUNGEON_MIN_SHARE)[0]      # (the way to its first bosses at least)
    assert RT.dungeon_run(55, 1584)[0] > 3 * full                              # (Blackrock Depths: a big one)
    other = RT.dungeon_run(50, None)                                           # (Forever's own: a middling one)
    assert 30 * 60 < other[0] < 4 * 3600 and other[2] == RT.DUNGEON_DEFAULT[0]


def test_a_dungeon_runs_xp_is_each_mobs_at_its_own_level(monkeypatch):
    # (2026-12-07: the owner's runs gave about twice the model's XP an hour inside): each mob's XP at its own level, an
    # elite twice a normal's and a boss twice that (the dump's weights), your share of a party of five's (the group
    # bonus, 1.4, five ways), at Forever's 60% of Classic's (Blizzard's 8 Nov hotfix: 40% to 60%)
    assert RT.FOREVER_DUNGEON_XP == 0.60 and RT.KT.xp_share(False, RT.PARTY) == pytest.approx(1.4 / 5)
    monkeypatch.setitem(RT.KT.GAME["dungeon"], 2437, (3, 14.0, 2 / 3, 3000, ((12, 2.0), (16, 4.0))))
    secs, xp, n = RT.dungeon_run(14, 2437)
    each = lambda mob: RT.mob_xp(14, mob)   # (a mob two under you gives less, one two over more: not one middle level's)
    assert xp == pytest.approx((2 * each(12) + 4 * each(16)) * 1.4 / 5 * 0.60) and n == 3
    assert each(12) < each(14) < each(16)
    assert RT.dungeon_run(14, 2437, 0.5)[1] == pytest.approx(xp / 2)   # (half the dungeon: half its mobs)
    # (an old four-number entry: its spawns at the middle level, the elites ELITE_XP)
    monkeypatch.setitem(RT.KT.GAME["dungeon"], 2437, (3, 14.0, 2 / 3, 3000))
    assert RT.dungeon_run(14, 2437)[1] == pytest.approx(3 * (1 + 2 / 3) * each(14) * 1.4 / 5 * 0.60)


def test_the_owners_runs_are_nearer_the_models_xp_an_hour_inside():
    # (2026-12-07, a Tauren warrior: Ragefire Chasm at 16, 5.2k XP in 0.47 h; Wailing Caverns at 22, 17.9k in 2.08 h:
    # 11.1k and 8.6k an hour inside; the model had ~4.5k and ~5.2k). Not fitted to two runs (rested XP and the party's
    # size unknown): the model below them, within half
    for level, area, real in ((16, 2437, 5200 / 0.47), (22, 718, 17900 / 2.08)):
        secs, xp, _ = RT.dungeon_run(level, area, 1.0, "WARRIOR")
        assert real / 2 < xp / secs * 3600 < real


def test_a_caves_way_in_is_fought_once_and_less_of_it_as_you_outlevel_it(monkeypatch):
    """the mobs beside a cave's way in that no quest asks for take time and pay XP: all of them at their level, some
    walked past well over it, none again for the next quest inside while they're down (2026-12-27)"""
    monkeypatch.setattr(RT._CD, "WAY_IN", {1: (5, 10, 30.0, 1.0, 0.0, 200), 2: (5, 10, 30.0, 1.0, 0.0, 200),
                                           3: (6, 10, 30.0, 4.0, 0.0, 200)})
    sec, xp, kills, visit = RT.way_in(1, 30, None, 0.0, lambda mob: 20.0)
    assert (kills, sec) == (10, 200.0) and xp > 0
    assert RT.way_in(2, 30, visit, 250.0, lambda mob: 20.0)[2] == 0          # the same cave, just cleared
    assert RT.way_in(2, 30, visit, 1000.0, lambda mob: 20.0)[2] == 10        # they're back
    assert RT.way_in(3, 30, visit, 250.0, lambda mob: 20.0)[2] == 10         # another cave
    assert RT.way_in(3, 30, None, 0.0, lambda mob: 20.0)[0] > sec            # packed together: deaths cost time too
    assert 0 < RT.way_in(1, 41, None, 0.0, lambda mob: 20.0)[2] < 10         # 11 levels over them
    assert RT.way_in(99, 30, visit, 0.0, lambda mob: 20.0) == (0.0, 0.0, 0.0, visit)   # not in a cave


def test_the_kurzen_crates_cave_costs_minutes():
    """the owner's own: ten mobs beside the way to the supply crates"""
    sec, _, kills, _ = RT.way_in(97047, 36, None, 0.0, lambda mob: 25.0)
    assert kills >= 8 and sec >= 200


def test_an_item_asked_for_by_the_hundred_comes_many_at_a_time():
    """Desolace's two quests for 426 bones: two kills for one, some thirty big bones for the other, not 426 each
    (2026-12-27: 19 hours of the play-through, 90 minutes in the guide's estimate)"""
    from wowgold import guide as G
    assert RT.takes(254842, 426) == 2 and RT.takes(254663, 426) == 29
    assert RT.takes(1, 30) == 30 and RT.takes(1, 200) == 10 and RT.takes(1, None) is None
    items = {254842: {"n": [253360]}, 254663: {"o": [581734]}, 1: {"n": [5]}}
    x = {"obj": {"i": [254842]}, "counts": {254842: 426}, "lvl": 41, "xp": 2450}
    assert RT.objective_kills(x, None, {}, items) == 4      # (an item: two kills a take, as any other)
    assert G.quest_minutes(x, {}, {}, items, {}) < 10
    y = {"obj": {"i": [254663]}, "counts": {254663: 426}, "lvl": 42, "xp": 3450}
    assert RT.objective_gathers(y, None, {}, items) == 29 and RT.objective_kills(y, None, {}, items) == 0
    assert G.quest_minutes(y, {}, {}, items, {}) < 40
    z = {"obj": {"n": [5]}, "counts": {5: 100}, "lvl": 60, "xp": 100}
    assert RT.objective_kills(z, None, {}, items) == 100    # (a hundred kills are a hundred kills)
