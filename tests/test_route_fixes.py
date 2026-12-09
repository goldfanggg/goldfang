"""The levelling route's fixes from the Valley of Trials (2026-11-23 in game: "Why doesn't it pick this quest up? and why
doesn't it do Sarkoth? Other guides do the scorpid tail quest and this together"; the owner chose "all four fixes + the
audit"), and the audit itself (wowgold.routeaudit)."""
from tests.test_guide import _q
from tests.test_quests import DB
from wowgold import guide as G
from wowgold import routeaudit as RA


def _valley():
    """A small Valley of Trials: Gornek's camp at (42, 68) with the scorpids, Hana'zua among them at (40.6, 62.6), a
    town 16% away at (56, 75)."""
    npcs = {**DB["npcs"],
            50: {"name": "Gornek", "spawns": {400: [(42.1, 68.3)]}},
            51: {"name": "Hana'zua", "spawns": {400: [(40.6, 62.6)]}},
            52: {"name": "Master Gadrin", "spawns": {400: [(56.0, 74.7)]}},
            53: {"name": "Scorpid Worker", "min": 3, "max": 3, "spawns": {400: [(40.7, 68.5), (40.8, 65.8), (40.9, 62.0)]}},
            54: {"name": "Sarkoth", "min": 4, "max": 4, "spawns": {400: [(40.5, 66.8)]}},
            55: {"name": "Mottled Boar", "min": 1, "max": 2, "spawns": {400: [(46.0, 72.0), (47.0, 73.0)]}},
            56: {"name": "Vile Familiar", "min": 3, "max": 4, "spawns": {400: [(45.0, 57.0)]}}}
    quests = {
        1: _q("Cutting Teeth", 2, 50, obj={"n": [55]}, xp=170, counts={55: 10}),
        2: _q("Sting of the Scorpid", 3, 50, obj={"n": [53]}, xp=250, counts={53: 10}, pre=[1]),
        3: _q("Sarkoth", 5, 51, obj={"n": [54]}, xp=450, counts={54: 1}),
        4: _q("Report to Sen'jin Village", 5, 50, finish=52, xp=230),
        5: _q("Vile Familiars", 4, 50, obj={"n": [56]}, xp=450, counts={56: 12}),
    }
    for x in quests.values():
        x["req"] = 1
    return quests, npcs


def test_a_giver_among_the_mobs_youre_killing_is_talked_to_first():
    quests, npcs = _valley()
    for x in quests.values():
        x["kxp"] = G.kill_xp(x, {}, {})
    steps = G.leg_steps([1, 2, 5, 4, 3], 400, quests, npcs, {}, {})
    # Sarkoth (level 5) taken from Hana'zua on the way to the scorpids, and done in the same step
    assert steps.index("a3") < next(i for i, s in enumerate(steps) if s.startswith("c") and "2" in s[1:].split("+"))
    assert any(s.startswith("c") and set(s[1:].split("+")) >= {"2", "3"} for s in steps)


def test_a_hand_in_in_the_next_town_waits_for_the_end_of_the_area():
    quests, npcs = _valley()
    for x in quests.values():
        x["kxp"] = G.kill_xp(x, {}, {})
    steps = G.leg_steps([1, 2, 5, 4, 3], 400, quests, npcs, {}, {})
    assert steps.index("t4") > max(steps.index("t3"), steps.index("t5"))   # Sen'jin after the valley's own


def test_kill_xp_counts_the_kills_an_objective_takes():
    x = _q("Cutting Teeth", 2, 50, obj={"n": [55]}, counts={55: 10})
    assert G.kill_xp(x, {}, {}) == 10 * (2 * 5 + 45)
    drop = _q("Sting", 3, 50, obj={"i": [9]}, counts={9: 10})
    assert G.kill_xp(drop, {9: {"n": [53]}}, {9: [(0.5, 53, None)]}) == 20 * (3 * 5 + 45)
    from wowgold.advisor import level_of_xp, total_xp
    assert level_of_xp(0) == 1 and level_of_xp(400) == 2 and level_of_xp(1299) == 2 and level_of_xp(1300) == 3
    # (2026-12-08: one XP-to-level search, advisor's: below nothing is level 1, past the cap is 60, and it's total_xp's
    # inverse at every level)
    assert level_of_xp(-5) == 1 and level_of_xp(10 ** 9) == 60
    assert all(level_of_xp(total_xp(lv, 0)) == lv and level_of_xp(total_xp(lv, 0) - 0.5) == lv - 1 for lv in range(2, 61))


def test_forevers_own_quests_are_filed_with_the_giver_beside_them():
    quests, npcs = _valley()
    objects = {70: {"name": "Lost Journal", "spawns": {400: [(42.8, 69.1)]}}}
    quests[9] = _q("The Adventurer", 6, None, finish=52, zone=-666, xp=410)
    quests[9]["start"] = {"o": [70]}
    db = {"quests": quests, "npcs": npcs, "objects": objects, "items": {}, "zones": {400: "Durotar"}}
    got = G.guide_quests(db, "H")
    assert got[9]["zone"] == 400 and quests[9]["zone"] == -666            # (a copy: the data stays as it was)
    far = dict(quests[9], start={"o": [71]})
    db["objects"][71] = {"name": "Far Journal", "spawns": {400: [(90.0, 10.0)]}}
    db["quests"] = {**quests, 9: far}
    assert 9 not in G.guide_quests(db, "H")                                # nobody near: stays out


def test_account_rewards_pvp_weeklies_and_writs_come_out_of_the_route():
    """2026-11-27, the owner: skip them. The Legacy Rewards had their level's usual XP and the route went to Ratchet at ~56
    for two; the Craftsman's Writs want a crafted item and were offered to every class."""
    N = G.NOT_LEVELLING
    assert all(N.match(n) for n in ("Legacy Reward: Spectral Bear Cub", "Field of Honor: Week 2",
                                    "Craftsman's Writ: Practice Lock", "Craftsman's Writ - Dense Weightstone"))
    assert not any(N.match(n) for n in ("Honor Bound", "Field of Honorable", "A Craftsman's Writs"))
    # the cloth donations (2026-11-28: 94 minutes gathering Mageweave at 59 for one), not a quest about a donation box
    assert all(N.match(n) for n in ("A Donation of Wool", "A Donation of Mageweave", "Additional Runecloth"))
    assert not any(N.match(n) for n in ("The Donation Box", "Donations"))
    # each step's other quests stay; a step, then a leg, with nothing left goes
    assert G.drop_quests("r5 z14 a1 a2 c2+3 t2|9 z17 a2 t2 z20 a4", {2}) == "r5 z14 a1 c3 t9 z20 a4"
    assert G.drop_quests("z14 a1 z17 p2", {2}) == "z14 a1"

def test_the_audit_finds_a_giver_passed_a_trip_away_and_a_quest_left_out():
    quests, npcs = _valley()
    objects = {70: {"name": "Lost Journal", "spawns": {400: [(42.8, 69.1)]}}}
    quests[9] = _q("The Adventurer", 6, None, finish=52, zone=-666, xp=410, req=4)   # (Forever's, left out by the old route)
    quests[9]["start"] = {"o": [70]}
    db = {"quests": quests, "npcs": npcs, "objects": objects, "items": {}, "drops": {}, "zones": {400: "Durotar"},
          # the old route: Sen'jin mid-valley, Sarkoth after the scorpids
          "steps": {"H": "z400 a1 c1 t1 a2 a5 c2 t2 a4 t4 c5 t5 a3 c3 t3"}}
    res = RA.audit(db, "H")
    t = res["totals"]
    assert t["passed"] == 1 and t["away"] == 1 and t["left_out"] == 1, res["legs"][0]["examples"]
    assert "passed Sarkoth" in " ".join(res["legs"][0]["examples"])
    # the route built today: none of them (build_steps sets each quest's kill XP first)
    for x in quests.values():
        x["kxp"] = G.kill_xp(x, {}, {})
    db["steps"] = {"H": "z400 " + " ".join(G.leg_steps([1, 2, 5, 4, 3], 400, quests, npcs, objects, {}))}
    fixed = RA.audit(db, "H")["totals"]
    assert fixed["passed"] == 0 and fixed["away"] == 0
    assert "H:" in RA.report(res, "H")


def test_the_audit_waits_for_one_of_several_prerequisites_as_the_build_does():
    # (2026-11-23: most of its "trips back" were quests needing one of several earlier quests, which it didn't check)
    quests, npcs = _valley()
    quests[6] = _q("Follow-up", 3, 50, obj={"n": [53]}, xp=100, counts={53: 2}, pre1=[2])
    db = {"quests": quests, "npcs": npcs, "objects": {}, "items": {}, "drops": {}, "zones": {400: "Durotar"},
          "steps": {"H": "z400 a1 c1 t1 a2 c2 t2 a4 a5 c5 t5 a6 c6 t6 t4"}}
    found = RA.audit(db, "H")["legs"][0]["found"]
    assert not [x for x in found if x[1] == 6]                             # not ready until Sting is handed in


def test_the_end_of_an_area_does_whats_left_there_before_the_next_town():
    quests, npcs = _valley()
    quests[7] = _q("Late Errand", 3, 50, xp=100, pre=[4])                  # opened by the hand-in in town
    quests[8] = _q("Leftover", 2, 50, obj={"n": [55]}, xp=100, counts={55: 1}, pre1=[2])
    for x in quests.values():
        x["kxp"] = G.kill_xp(x, {}, {})
    steps = G.leg_steps([1, 2, 5, 4, 3, 8, 7], 400, quests, npcs, {}, {})
    assert steps.index("t8") < steps.index("t4") < steps.index("a7")      # the valley's, the town, what the town opens


def test_one_area_flows_into_the_next_on_the_same_map():
    # 2026-11-23 in game: from Sen'jin Village the guide sent you up to Razor Hill to hand in The Adventurer, with
    # Sen'jin's quests in your log; the owner: "I dont think each area needs to be fully segregated, but the flow of the
    # quests needs to be optimal for what we're trying to achieve in the area"
    quests, npcs = _valley()
    npcs[60] = {"name": "Brakk", "spawns": {400: [(52.0, 47.3)]}}                # Razor Hill, far north
    npcs[61] = {"name": "Vel'rin Fang", "spawns": {400: [(55.8, 74.1)]}}         # Sen'jin
    npcs[62] = {"name": "Durotar Tiger", "spawns": {400: [(60.0, 80.0)]}}
    npcs[63] = {"name": "Gar'Thok", "spawns": {400: [(51.9, 43.5)]}}
    quests[9] = _q("The Adventurer", 6, 50, finish=60, xp=410)
    quests[20] = _q("Practical Prey", 7, 61, obj={"n": [62]}, xp=500, counts={62: 4})
    quests[21] = _q("Vanquish the Betrayers", 7, 63, obj={"n": [62]}, xp=500, counts={62: 4})
    for x in quests.values():
        x["req"] = 1
        x["kxp"] = G.kill_xp(x, {}, {})
    state = {"defer": True}
    _, valley = G.leg_map_steps([1, 2, 5, 4, 3, 9], 400, quests, npcs, {}, {}, state=state)
    assert "t9" not in valley and 9 in state["carry"]                          # Brakk isn't a trip at the valley's end
    state["defer"] = False
    _, durotar = G.leg_map_steps([20, 21], 400, quests, npcs, {}, {}, state=state)
    # from Sen'jin, where the valley left you: its quest first, then Razor Hill with the journal handed in there
    assert durotar.index("t20") < durotar.index("t9")
    assert abs(durotar.index("t9") - durotar.index("a21")) <= 2


def test_a_chains_next_part_goes_on_with_its_carried_hand_in():
    quests, npcs = _valley()
    npcs[60] = {"name": "Brakk", "spawns": {400: [(52.0, 47.3)]}}
    quests[9] = _q("Part One", 3, 50, finish=60, xp=100)
    quests[10] = _q("Part Two", 4, 50, xp=100, pre1=[9])                  # back in the valley, once Brakk has had part one
    for x in quests.values():
        x["req"] = 1
    state = {"defer": True}
    G.leg_map_steps([1, 9, 10], 400, quests, npcs, {}, {}, state=state)
    assert 10 in state["left"]
    state["defer"] = False
    _, nxt = G.leg_map_steps([2], 400, quests, npcs, {}, {}, state=state)
    assert nxt.index("t9") < nxt.index("a10")


def test_a_quest_the_data_gives_no_xp_is_planned_with_its_levels_usual_xp():
    # 2026-11-23, the left-out quests: ~1,000 a side had no XP in the data (most of them Forever's own) and the route only
    # plans quests with XP, so they were never in it
    quests = {1: {"name": "A", "lvl": 10, "xp": 800}, 2: {"name": "B", "lvl": 10, "xp": 900}, 3: {"name": "C", "lvl": 10, "xp": 1000},
              4: {"name": "Forever's", "lvl": 10, "xp": None}, 5: {"name": "Next level", "lvl": 11, "xp": None},
              6: {"name": "DND FLAG", "lvl": 10, "xp": None}, 7: {"name": "Welcome!", "lvl": None, "xp": None}}
    assert G.estimate_xp(quests) == 2
    assert quests[4]["xpe"] == 900 and quests[5]["xpe"] == 900 and quests[4]["xp"] is None   # (the data's stays none)
    assert "xpe" not in quests[6] and "xpe" not in quests[7]                                   # placeholders stay out


def test_a_quest_done_in_another_zone_is_picked_up_at_its_camp_and_done_there():
    # 2026-11-23, the owner: "cross zone quests can be picked up, if they're worth it for the guide type ... just make
    # sure to wrap them into an optimal path. In wow forever you can hold 40 quests at a time"
    quests = {**DB["quests"], 300: _q("Message to Thork", 26, 10, finish=11, xp=5000, gv=100)}
    out = G.refine_legs([{"zone": 400, "quests": [100]}, {"zone": 17, "quests": [103]}], quests, DB["npcs"], DB["objects"],
                        DB["items"])
    assert out[0]["pickups"] == [300] and 300 not in out[0]["quests"]          # taken in Thousand Needles...
    assert out[1]["held"] == [300] and 300 in out[1]["quests"]                 # ...handed in to Thork in the Barrens
    steps = G.leg_steps([100], 400, quests, DB["npcs"], DB["objects"], DB["items"])
    state = {"pickups": [300], "held": []}
    _, here = G.leg_map_steps([100, 101], 400, quests, DB["npcs"], DB["objects"], DB["items"], state=state)
    assert "p300" in here and "t300" not in here and state["picked"] == [300]
    _, there = G.leg_map_steps([103], 17, quests, DB["npcs"], DB["objects"], DB["items"], state={"held": [300]})
    assert "a300" not in there and "p300" not in there and "t300" in there
    assert G.LOG_CAP >= 36


def test_a_quest_too_far_on_isnt_carried():
    quests = {**DB["quests"], 300: _q("Message to Thork", 26, 10, finish=11, xp=5000, gv=100)}
    far = {**quests, 103: dict(quests[103], lvl=40)}                           # the Barrens leg at 40: 14 levels on
    out = G.refine_legs([{"zone": 400, "quests": [100]}, {"zone": 17, "quests": [103]}], far, DB["npcs"], DB["objects"],
                        DB["items"])
    assert not out[0]["pickups"]


def test_objectives_well_over_you_wait_for_the_end_of_the_area():
    quests, npcs = _valley()
    quests[11] = _q("Hard Thing", 6, 50, obj={"n": [56]}, xp=500, counts={56: 5})   # level 6 at level ~2
    for x in quests.values():
        x["req"] = 1
        x["kxp"] = G.kill_xp(x, {}, {})
    steps = G.leg_steps([1, 11, 2, 5, 4, 3], 400, quests, npcs, {}, {})
    assert steps.index("c11") > steps.index("t5")                                # after the rest of the valley


def test_a_breadcrumb_goes_only_where_the_route_goes():
    quests = {**DB["quests"], 300: _q("Message to Thork", 26, 10, finish=11, xp=500),
              301: _q("Note to Nobody", 26, 10, finish=21, xp=500)}               # Grimtotem Spy's map: never visited
    out = G.refine_legs([{"zone": 400, "quests": [100, 300, 301]}, {"zone": 17, "quests": [103]}], quests, DB["npcs"],
                        DB["objects"], DB["items"], zones={400: "Thousand Needles", 17: "The Barrens"})
    assert 300 in out[0]["pickups"] and 300 in out[1]["held"]                  # carried to the Barrens
    assert 301 in out[0]["quests"]                                              # (Grimtotem Spy is on this map: done here)


def test_a_timed_quest_only_when_it_fits_the_clock_never_for_later_and_done_at_once():
    # 2026-11-23, the owner: "yes do the timed quests too"
    quests = {**DB["quests"], 300: _q("Hot Delivery", 26, 10, finish=11, xp=500, timer=300, mins=1.0),   # the Barrens: 8 min
              301: _q("Quick Errand", 26, 10, obj={"n": [20]}, xp=500, timer=1800, mins=3.0)}
    db = {"quests": quests, "npcs": DB["npcs"], "objects": {}, "items": DB["items"], "zones": DB["zones"]}
    pool = G.guide_quests(db, "H")
    assert 300 not in pool and 301 in pool                                     # 9 min against 5: left out
    assert G.timed_minutes(quests[300], DB["npcs"], {}) == 1.0 + G.TIMER_OTHER_MAP
    out = G.refine_legs([{"zone": 400, "quests": [100]}, {"zone": 17, "quests": [103]}],
                        {**quests, 300: dict(quests[300], timer=3600)}, DB["npcs"], DB["objects"], DB["items"])
    assert 300 not in out[0]["pickups"]                                         # never taken for later
    q2 = {**DB["quests"], 301: quests[301], 302: _q("Slow Errand", 26, 10, obj={"n": [21]}, xp=500)}
    steps = G.leg_steps([302, 301], 400, q2, DB["npcs"], DB["objects"], DB["items"])
    assert steps.index("c301") < steps.index("c302")                            # the clock's running: it first
