"""The walk's order (2026-11-23, the owner on the loop round Sen'jin: "whats the reasoning for that?", "does it
dynamically define the guide as we do the next step?", then "yes do all of it"): the route plans each batch of nearby
stops as the shortest loop back to the hub (guide._tour_first), the addon re-plans the zone's next objective steps from
where you are (Guide.lua replan), and a stretch over water you've swum in costs more (Paths.lua PathWalkCost)."""
from wowgold import guide as G
from tests.test_guide import _q
from tests.test_quests import DB


def test_the_loop_goes_the_way_that_ends_nearer_the_hand_ins():
    # nearest first would go to A (2 away), then B, then a long way to the hub; B first ends at A, beside the hub
    a, b = (2.0, 0.0), (-2.5, 0.0)
    cands = [(2.0, "c", 1, a), (2.5, "c", 2, b)]
    assert G._tour_first(cands, (0.0, 0.0), (2.0, 8.0))[2] == 2
    # nowhere in particular to end: the nearest, as before
    assert G._tour_first(cands, (0.0, 0.0), None)[2] == 1
    # a far stop isn't pulled into the loop (TOUR_SLACK): the nearest of the near ones
    far = [(2.0, "c", 1, a), (30.0, "c", 3, (0.0, 30.0))]
    assert G._tour_first(far, (0.0, 0.0), (0.0, 30.0))[2] == 1
    # a hand-in at the chosen spot goes first
    both = [(2.5, "c", 2, b), (2.5, "t", 4, b), (2.0, "c", 1, a)]
    assert G._tour_first(both, (0.0, 0.0), (2.0, 8.0))[1] == "t"


def _boot(px, py, steps="z400 a300 a301 a302 c300 c301 c302 t300 t301 t302"):
    from tests.test_guide import boot_with_steps
    npcs = {**DB["npcs"],
            30: {"name": "East Mob", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [(60.0, 50.0)]}},
            31: {"name": "West Mob", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [(30.0, 50.0)]}},
            32: {"name": "North Mob", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [(45.7, 35.0)]}}}
    quests = {**DB["quests"],
              300: _q("East Job", 25, 10, obj={"n": [30]}),
              301: _q("West Job", 25, 10, obj={"n": [31]}),
              302: _q("North Job", 25, 10, obj={"n": [32]})}
    import tests.test_guide as TG
    old = TG.DB
    TG.DB = dict(DB, npcs=npcs)
    try:
        L, ns = boot_with_steps(steps, quests)
    finally:
        TG.DB = old
    L.execute("""MOCK.log = {
      { id = 300, title = 'East Job', complete = false, objs = { { text = 'East Mob slain: 0/5', finished = false } } },
      { id = 301, title = 'West Job', complete = false, objs = { { text = 'West Mob slain: 0/5', finished = false } } },
      { id = 302, title = 'North Job', complete = false, objs = { { text = 'North Mob slain: 0/5', finished = false } } } }""")
    L.execute(f"MOCK.px, MOCK.py = {px}, {py}")
    ns.GuideReplanReset()
    ns.GuideInvalidate()
    return L, ns


def _order(ns):
    return [s.st.q for s in ns.GuideSteps(3).values()]


def test_the_next_objectives_are_re_planned_from_where_you_are():
    # at the hub: east, west, north, back is 82; east or west, north, the other, back is 73 (more than 10% shorter)
    L, ns = _boot(0.457, 0.507)
    order = _order(ns)
    assert order[1] == 302 and set(order) == {300, 301, 302}
    assert "the shortest way round from where you are" in ns.GuideSteps(1)[1].why
    # moving a little doesn't flip it back and forth
    first = order[0]
    L.execute("MOCK.px, MOCK.py = 0.46, 0.50")
    ns.GuideInvalidate()
    assert _order(ns)[0] == first


def test_the_route_order_stands_when_its_already_the_shortest():
    # the route goes east, north, west: from the hub that's already the shortest way round, so nothing moves
    L, ns = _boot(0.457, 0.507, "z400 a300 a301 a302 c300 c302 c301 t300 t301 t302")
    assert _order(ns) == [300, 302, 301]
    assert "the shortest way round" not in (ns.GuideSteps(1)[1].why or "")
    # standing at the north mob: north first (it's right here), then the nearer of the other two
    L.execute("MOCK.px, MOCK.py = 0.457, 0.36")
    ns.GuideReplanReset()
    ns.GuideInvalidate()
    assert _order(ns)[0] == 302


def test_a_swim_costs_more_than_the_same_walk():
    from tests.test_learning import boot as learn_boot
    L, ns = learn_boot()
    dry = ns.PathWalkCost(1441, 40.0, 50.0, 60.0, 50.0)
    assert abs(dry - 20.0) < 1e-6
    # swim along the middle of it
    for x in (0.48, 0.50, 0.52):
        ns.PathSample(1441, x, 0.50, False, True)
    wet = ns.PathWalkCost(1441, 40.0, 50.0, 60.0, 50.0)
    assert 20.0 < wet < 30.0
    # a walk elsewhere on the map: as before
    assert abs(ns.PathWalkCost(1441, 40.0, 20.0, 60.0, 20.0) - 20.0) < 1e-6


def test_a_step_right_here_waits_for_the_quests_that_share_it_when_their_giver_is_near():
    # 2026-11-25 in game, the owner, at the Crossroads: "you have me farming plainstriders without picking up the other
    # quests when some of these mob groups overlap": the route had the beaks, raptors and water seekers as one step after
    # Raptor Thieves' and Thork's accepts, and "right here: do it on the way" pulled the beaks ahead of them
    L, ns = _boot(0.457, 0.507, steps="z400 a300 a301 c300+301 t300 t301")
    L.execute("""table.remove(MOCK.log, 3); table.remove(MOCK.log, 2)   -- (East Job's in your log; West Job isn't yet)
      MOCK.px, MOCK.py = 0.595, 0.50""")                                 # (at the East Mob, its giver a way off)
    ns.GuideInvalidate()
    steps = list(ns.GuideSteps(3).values())
    assert steps[0].title.startswith("Accept West Job"), [s.title for s in steps]
    # a quest to take right here (within HUB_NEAR, 138 yd) comes first anyway: what you'll do out there is taken
    # before you head out (the owner: "We should really be collecting what we can ... before we head out")
    L2, ns2 = _boot(0.457, 0.507, steps="z400 a301 c300 t300 t301")
    L2.execute("table.remove(MOCK.log, 3); table.remove(MOCK.log, 2); MOCK.px, MOCK.py = 0.595, 0.50")
    ns2.GuideInvalidate()
    assert list(ns2.GuideSteps(3).values())[0].st.k == "a"
    # ...but with its giver farther off (163 yd), the objectives right here come first, as before
    L2.execute("MOCK.px = 0.62")
    ns2.GuideInvalidate()
    assert list(ns2.GuideSteps(3).values())[0].st.k == "c"


def _boot_near(px, py, steps, log, **errand):
    """(the test map is 1,000 yards a side) East Mob at 95,95; Near Giver (33) beside the hub; Close Mob (34) at 52,70"""
    from tests.test_guide import boot_with_steps
    npcs = {**DB["npcs"],
            30: {"name": "East Mob", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [(95.0, 95.0)]}},
            33: {"name": "Near Giver", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(46.5, 50.7)]}},
            34: {"name": "Close Mob", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [(52.0, 70.0)]}}}
    quests = {**DB["quests"],
              300: _q("East Job", 25, 10, obj={"n": [30]}),
              303: _q("Errand Nearby", 25, 33, **{"obj": {"n": [30]}, **errand}),
              304: _q("Close Job", 25, 10, obj={"n": [34]})}
    import tests.test_guide as TG
    old = TG.DB
    TG.DB = dict(DB, npcs=npcs)
    try:
        L, ns = boot_with_steps(steps, quests)
    finally:
        TG.DB = old
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = '{quests[q]['name']}', complete = false, "
        f"objs = {{ {{ text = '{npcs[quests[q]['obj']['n'][0]]['name']} slain: 0/5', finished = false }} }} }}"
        for q in log) + "}")
    L.execute(f"MOCK.px, MOCK.py = {px}, {py}")
    ns.GuideReplanReset()
    ns.GuideInvalidate()
    return L, ns


def test_a_quest_to_take_right_beside_you_comes_before_a_long_walk():
    # 2026-11-27, the play-through: the step 600+ yards off while a later quest's giver was within 150, 85-97 times
    # on the way to 60, and a walk back for it later. At the hub, East Mob is ~660 yd off; Near Giver 8 yd
    # (Errand Nearby on the Close Mob here: on East Mob, East Job's own, it's taken first anyway, a camp's quests
    # together, test_quest_carry)
    close = {"obj": {"n": [34]}}
    L, ns = _boot_near(0.457, 0.507, "z400 c300 a303 c303 t300 t303", [300], **close)
    first = ns.GuideSteps(1)[1]
    assert first.st.k == "a" and first.st.q == 303
    assert first.why == "right here: take it before you head out"
    # the giver farther off (~380 yd: over TAKE_NEAR's 300 since 2026-12-03): the route's order
    L, ns = _boot_near(0.30, 0.85, "z400 c300 a303 c303 t300 t303", [300], **close)
    assert ns.GuideSteps(1)[1].st.q == 300


def test_no_quest_is_taken_ahead_with_the_log_full():
    L, ns = _boot_near(0.457, 0.507, "z400 c300 a303 c303 t300 t303", [300])
    ns.QuestLogMax = L.eval("function() return 1 end")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 300


def test_objectives_a_short_way_off_come_first_when_the_step_is_a_long_walk():
    # Close Mob 120 yd off (over NEAR_OBJ's 100), East Mob ~600: Close Job first. (Errand Nearby taken already: its
    # giver, ~200 yd off, would be a quest to take first since TAKE_NEAR went to 300, 2026-12-03)
    L, ns = _boot_near(0.40, 0.70, "z400 c300 a303 c304 t300 t304 c303 t303", [300, 304, 303])
    first = ns.GuideSteps(3)[1]   # (the Next box asks for 3: the pick is among the steps listed)
    assert first.st.q == 304                     # (on the way, or the shortest way round: either puts it first)
    assert first.why in ("right here: do it on the way",
                         "here in Thousand Needles, on your route · the shortest way round from where you are")
    # the step itself near too: the route's order
    L, ns = _boot_near(0.90, 0.92, "z400 c300 a303 c304 t300 t304 c303 t303", [300, 304])
    assert ns.GuideSteps(3)[1].st.q == 300


def test_a_timed_or_escort_quest_isnt_taken_ahead_of_a_long_walk():
    # taking it starts the clock (or the escort), and the step after it is a walk away
    for errand in ({"timer": 900}, {"escort": True}):
        L, ns = _boot_near(0.457, 0.507, "z400 c300 a303 c303 t300 t303", [300], **errand)
        assert ns.GuideSteps(1)[1].st.q == 300, errand


def _round(steps):
    """five quests in your log at the two ends of the zone by turns, you at the west end"""
    from tests.test_guide import boot_with_steps
    import tests.test_guide as TG
    at = {300: (22.0, 45.0), 301: (80.0, 45.0), 302: (24.0, 55.0), 303: (78.0, 55.0), 304: (26.0, 50.0)}
    npcs = {**DB["npcs"], **{q - 270: {"name": f"Mob {q}", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [xy]}}
                             for q, xy in at.items()}}
    quests = {**DB["quests"], **{q: _q(f"Job {q}", 25, 10, obj={"n": [q - 270]}) for q in at}}
    old = TG.DB
    TG.DB = dict(DB, npcs=npcs)
    try:
        L, ns = boot_with_steps(steps, quests)
    finally:
        TG.DB = old
    L.execute("MOCK.log = {" + ",".join(f"{{ id = {q}, title = 'Job {q}', complete = false, objs = {{ {{ text = 'Mob {q} slain: 0/5', "
                                        f"finished = false }} }} }}" for q in at) + "}; MOCK.px, MOCK.py = 0.2, 0.5")
    # (a zone's real size: the mock's is 1,000 yards across, and nothing there wastes that much)
    L.execute("C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 2900, y = (1 - v.x) * 4400 } end")
    ns.GuideReplanReset()
    ns.GuideInvalidate()
    return [s.st.q for s in ns.GuideSteps(5).values()]


def test_a_round_from_many_visits_goes_round_once():
    # 2026-12-28 in game, the owner in Arathi with quests of four of the route's visits: west, far east, west again. A
    # quest to take in between stopped the rule above, so the far side went before what was right there
    take = "a300 a301 a302 a303 a304"
    many = _round(f"z400 {take} c300 z17 a103 z400 c301 a100 c302 z17 t103 z400 c303 c304 t300 t301 t302 t303 t304")
    west = [q for q in many if q in (300, 302, 304)]
    east = [q for q in many if q in (301, 303)]
    side = ["w" if q in west else "e" for q in many if q in west + east]
    assert sum(a != b for a, b in zip(side, side[1:])) <= 1, many                # one end, then the other
