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
    # the route the fixes made: none of them (each quest's kill XP set first, as build_steps does)
    for x in quests.values():
        x["kxp"] = G.kill_xp(x, {}, {})
    db["steps"] = {"H": "z400 a1 a5 c1 t1 a2 a4 a3 c2+3 t2 t3 c5 t5 t4"}   # (what the leg builder made, 2026-11-23)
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


def test_a_quest_the_data_gives_no_xp_is_planned_with_its_levels_usual_xp():
    # 2026-11-23, the left-out quests: ~1,000 a side had no XP in the data (most of them Forever's own) and the route only
    # plans quests with XP, so they were never in it
    quests = {1: {"name": "A", "lvl": 10, "xp": 800}, 2: {"name": "B", "lvl": 10, "xp": 900}, 3: {"name": "C", "lvl": 10, "xp": 1000},
              4: {"name": "Forever's", "lvl": 10, "xp": None}, 5: {"name": "Next level", "lvl": 11, "xp": None},
              6: {"name": "DND FLAG", "lvl": 10, "xp": None}, 7: {"name": "Welcome!", "lvl": None, "xp": None}}
    assert G.estimate_xp(quests) == 2
    assert quests[4]["xpe"] == 900 and quests[5]["xpe"] == 900 and quests[4]["xp"] is None   # (the data's stays none)
    assert "xpe" not in quests[6] and "xpe" not in quests[7]                                   # placeholders stay out

