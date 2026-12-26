"""The levelling route as one journey (wowgold.journey, 2026-11-23: the owner, after Durotar, "the pathing and routing
need to be optimal ... it should flow though the zones"; they chose "Yes, rebuild")."""
from tests.test_guide import _q
from tests.test_quests import DB
from wowgold import guide as G
from wowgold import journey as JY


def _npc(name, zone, *pts):
    return {"name": name, "min": 5, "max": 5, "zone": zone, "f": None, "spawns": {zone: list(pts)}}


def _db(quests, npcs):
    return dict(DB, quests={**quests}, npcs={**DB["npcs"], **npcs})


def _journey(db, pool=None):
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], db.get("drops") or {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], db.get("drops") or {})
    pool = pool or JY.pool_of(db, "H")
    return JY.Journey(pool, db["npcs"], db["objects"], db["items"], db["zones"], "H"), set(pool)


def test_a_camp_is_finished_before_the_walk_moves_on():
    # 2026-11-23 in Durotar: Vile Familiars, taken in the valley, were done on the way north and handed in at the end
    npcs = {70: _npc("Gornek", 400, (42.0, 68.0)), 71: _npc("Vile Familiar", 400, (43.0, 55.0), (44.0, 55.0)),
            72: _npc("Gadrin", 400, (56.0, 75.0)), 73: _npc("Scorpid", 400, (60.0, 75.0), (61.0, 76.0))}
    quests = {600: _q("Vile Familiars", 4, 70, obj={"n": [71]}, counts={71: 8}, xp=300),
              601: _q("Sen'jin Work", 5, 72, obj={"n": [73]}, counts={73: 8}, xp=300)}
    J, pool = _journey(_db(quests, npcs))
    s = JY.State(JY.xp_at(4), 400, (42.0, 68.0))
    seq = J.plan_visit(400, s, pool)
    order = [(k, q) for k, q, _ in seq]
    assert order.index(("t", 600)) < order.index(("a", 601))     # the valley's quest handed in before Sen'jin's taken


def test_the_walk_round_a_camp_is_a_loop_not_a_star():
    # three fields round one camp, each quest handed back at the camp: one loop out, not out and back three times
    npcs = {80: _npc("Camp", 400, (50.0, 50.0)),
            81: _npc("North", 400, (50.0, 30.0)), 82: _npc("East", 400, (70.0, 50.0)), 83: _npc("NE", 400, (65.0, 35.0))}
    quests = {610 + i: _q(f"Field {i}", 10, 80, obj={"n": [81 + i]}, counts={81 + i: 6}, xp=800) for i in range(3)}
    J, pool = _journey(_db(quests, npcs))
    s = JY.State(JY.xp_at(10), 400, (50.0, 50.0))
    seq = J.plan_visit(400, s, pool)
    kinds = [k for k, _, _ in seq]
    # all three taken, all three fields, then all three handed in: no hand-in between the fields
    first_t = kinds.index("t")
    assert kinds[:first_t].count("c") == 3
    walk = J.check(400, JY.State(JY.xp_at(10), 400, (50.0, 50.0)), seq, pool)
    star = 2 * (20 + 20 + (15 ** 2 + 15 ** 2) ** 0.5)
    assert walk < star * 0.8


def test_the_sea_costs_more_than_the_next_zone_and_an_island_is_a_boat_from_either_side():
    assert JY.travel_sec("Durotar", "The Barrens") < JY.travel_sec("Durotar", "Silverpine Forest")
    assert JY.travel_sec("Durotar", "Silverpine Forest") >= JY.BOAT_SEC
    # (the Riverglades: on foot from Redridge, over the sea from Tanaris; an island to both till 2026-12-24)
    assert JY.travel_sec("Riverglades", "Redridge Mountains") < JY.travel_sec("Riverglades", "Tanaris")
    assert JY.travel_sec("Durotar", "Durotar") == 0


def test_a_trip_is_on_foot_until_the_flight_paths_at_both_ends_are_known():
    # 2026-11-25, the play-through against the reference: Westfall to Loch Modan at 15 was 11,000 yd on foot, and the
    # journey had it a three-minute flight
    walk = JY.trip_sec("Westfall", "Loch Modan", "A", set())
    assert walk > 15 * 60 and walk > 5 * JY.travel_sec("Westfall", "Loch Modan")
    flown = JY.trip_sec("Westfall", "Loch Modan", "A", {"Westfall", "Loch Modan"})
    assert flown < walk / 2
    # one end known, the other not: a flight to the nearest you know and the rest on foot
    part = JY.trip_sec("Westfall", "Loch Modan", "A", {"Westfall", "Ironforge"})
    assert flown < part < walk
    # over the sea by your side's docks: Stormwind to Darkshore by Menethil's boat, the flight there known
    sea = JY.trip_sec("Stormwind City", "Darkshore", "A", {"Stormwind City", "Wetlands"})
    assert sea < JY.trip_sec("Stormwind City", "Stonetalon Mountains", "A", {"Stormwind City", "Wetlands"})
    assert JY.trip_sec("Durotar", "Durotar", "H", set()) == 0


def test_the_journey_learns_the_flight_paths_of_the_zones_it_visits():
    zones = {1: "Westfall", 2: "Loch Modan", 3: "Stormwind City"}
    J = JY.Journey({}, {}, {}, {}, zones, "A")
    before = J.trip(1, 2)
    J.learn(1)
    J.learn(2)
    assert J.trip(1, 2) < before / 2
    assert J.known == {"Westfall", "Loch Modan"}
    # from TRIPS_TO on, the old measure (the play-through to 60 slower with the trips all the way)
    assert J.trip(1, 2, JY.TRIPS_TO) == JY.travel_sec("Westfall", "Loch Modan")


def test_the_pool_leaves_out_the_other_sides_lands_and_unflagged_repeatables():
    npcs = {90: _npc("Westfall Farmer", 40, (50.0, 50.0)), 91: _npc("Palandar", 10, (75.0, 45.0))}
    quests = {**DB["quests"], 620: _q("Westfall Chore", 15, 90, zone=40), 81730: _q("Duskwood Mission I", 27, 91, zone=10)}
    db = dict(_db(quests, npcs), zones={**DB["zones"], 40: "Westfall", 10: "Duskwood"})
    pool = JY.pool_of(db, "H")
    assert 100 in pool and 620 not in pool and 81730 not in pool


def test_a_leftover_far_off_is_left_out_not_a_trip_of_its_own():
    # only a one-step visit left, across the sea: those quests go (2026-11-23: the completionist's tail flew the world
    # for one objective at a time)
    npcs = {95: _npc("Here", 400, (50.0, 50.0)), 96: _npc("Far Mob", 85, (30.0, 30.0))}
    quests = {630: _q("Here", 25, 95, xp=2000), 631: _q("Far Off", 25, 95, obj={"n": [96]}, counts={96: 4}, xp=2000)}
    db = dict(_db(quests, npcs), zones={**DB["zones"], 85: "Tirisfal Glades"})
    J, pool = _journey(db)
    visits = JY.prune(J.run(JY.State(JY.xp_at(25), 400, (50.0, 50.0)), pool, stop_level=None))
    handed = {q for _, seq in visits for k, q, _ in seq if k == "t"}
    assert 630 in handed and 631 not in handed


def test_the_built_route_is_kept_and_used_again_while_nothing_it_comes_from_changes(tmp_path, monkeypatch):
    from wowgold import questdb as QD
    calls = []
    real = G.build_steps
    monkeypatch.setattr(G, "build_steps", lambda db, f: calls.append(1) or real(db, f))
    from wowgold import routeguard as RG
    monkeypatch.setattr(RG, "available", lambda: False)   # (the packaged companion: no play-through to judge by)
    db = dict(DB)
    first = QD._cached_steps(dict(db, quests={q: dict(x) for q, x in DB["quests"].items()}), ("H",), tmp_path)
    again = QD._cached_steps(dict(db, quests={q: dict(x) for q, x in DB["quests"].items()}), ("H",), tmp_path)
    assert first == again and len(calls) == 1
    changed = {q: dict(x) for q, x in DB["quests"].items()}
    changed[100]["xp"] = 99999
    QD._cached_steps(dict(db, quests=changed), ("H",), tmp_path)
    assert len(calls) == 2 and len(list(tmp_path.glob("route_*.json"))) == 1   # (the newest kept)
    # the auction house's figures moving: not built again (2026-11-26: it was every hour, and came out another way)
    priced = {q: dict(x, gv=(x.get("gv") or 0) + 777) for q, x in changed.items()}
    QD._cached_steps(dict(db, quests=priced, farms={"H": {20: [{"gph": 12345}]}}, nodeGph={"Copper Vein": 999}),
                     ("H",), tmp_path)
    assert len(calls) == 2


def test_a_new_route_waits_for_the_guard_and_is_kept_only_if_no_race_is_slower(tmp_path, monkeypatch):
    # 2026-11-27, the owner: "only replace the route if it's not slower" (a rebuild took a Human 7 h longer to 60)
    from wowgold import questdb as QD, routeguard as RG
    calls = []
    real = G.build_steps
    monkeypatch.setattr(G, "build_steps", lambda db, f: calls.append(1) or real(db, f))
    monkeypatch.setattr(RG, "available", lambda: True)
    db = dict(DB)
    first = QD._cached_steps(dict(db, quests={q: dict(x) for q, x in DB["quests"].items()}), ("H",), tmp_path)
    changed = {q: dict(x) for q, x in DB["quests"].items()}
    changed[100]["xp"] = 99999
    d2 = dict(db, quests=changed)
    kept = QD._cached_steps(d2, ("H",), tmp_path)
    assert kept == first and len(calls) == 1                              # the route of before, not built now
    pend = d2["_route_pending"]
    assert pend["old"] == first and pend["factions"] == ["H"] and changed[100].get("est") is not None   # minutes of now
    # the guard's verdict: no later to 60 or to 25, for every race
    old, new = {"reached": True, "hours": 87.4, "at25": 13.9}, {"reached": True, "hours": 87.3, "at25": 13.9}
    assert RG.not_slower(old, new) and not RG.not_slower(new, old)
    assert not RG.not_slower(old, dict(new, at25=14.0)) and not RG.not_slower(old, dict(new, reached=False))
    assert RG.not_slower({"reached": False}, new)
    # 25 a little later for a lot sooner to 60 (AT25_LEEWAY for AT25_GAIN): the Undead's solo route, 9.4 h sooner, 0.2 h later
    assert RG.not_slower({"reached": True, "hours": 164.3, "at25": 18.7}, {"reached": True, "hours": 154.9, "at25": 18.9})
    assert not RG.not_slower({"reached": True, "hours": 164.3, "at25": 18.7}, {"reached": True, "hours": 154.9, "at25": 19.0})
    assert not RG.not_slower({"reached": True, "hours": 164.3, "at25": 18.7}, {"reached": True, "hours": 160.3, "at25": 18.8})
    assert RG.parse("reached level 60 in 2000 steps\n  hours by level:  5: 0.4, 25: 13.9, 30: 21.1; in all 87.3 h") == new
    walked = "reached level 60 in 2000 steps\n  walked by level: 5: 1.8k, 25: 162.2k\n  hours by level:  5: 0.4, 25: 13.9; in all 87.3 h"
    assert RG.parse(walked) == new   # (25's hours, not the walked line's 25)
    # judged (the play-throughs stubbed): the kept route filed under the new key when the new one is slower
    monkeypatch.setattr(RG, "play", lambda files, out: {(n, r): (old if n.startswith("old") else dict(old, hours=99.0))
                                                         for n in files for _, r in RG.RACES})
    monkeypatch.setattr(G, "build_steps", lambda db, f: {k: v + " a9999" for k, v in first.items()})
    v = RG.judge(d2)
    assert v["result"].startswith("kept the route")
    # (the levelling route kept; the Completionist's the newest, every quest it can place: 2026-12-02)
    kept = QD._cached_steps(dict(db, quests={q: dict(x) for q, x in changed.items()}), ("H",), tmp_path)
    assert kept == {k: (v + " a9999" if k.endswith(".all") else v) for k, v in first.items()}
    # (played on the data it's given: the release's, routeguard.release_render, 2026-12-02: on this PC's own quest times
    # the Alliance's new route was 4 h quicker, on the data players get 5 h slower)
    d3 = dict(db, quests={q: dict(x) for q, x in changed.items()})
    d3["quests"][100]["xp"] = 12345
    QD._cached_steps(d3, ("H",), tmp_path)
    from pathlib import Path
    seen = []
    monkeypatch.setattr(RG, "play", lambda files, out: seen.extend(Path(f).read_text(encoding="utf-8") for f in files.values())
                        or {(n, r): old for n in files for _, r in RG.RACES})
    RG.judge(d3, lambda steps: "-- the release's data: " + repr(sorted(steps)))
    assert seen and all(t.startswith("-- the release's data") for t in seen)


def test_the_guard_plays_the_planners_other_ways_and_takes_the_quickest_not_slower(monkeypatch):
    # 2026-12-03, the owner: "mitigate the risk": the guard played only the planner's pick, and below its pick the
    # planner's order doesn't follow the play-through's (tools/route_explore.py: the Human's 10th way 123.0 h to 60,
    # its 3rd 125.1)
    from wowgold import routeguard as RG
    monkeypatch.setattr(RG, "ALT_PLAY", 4)
    ways = [{"h": 10.0, "pick": 0, "trim": None, "tail": True, "steps": "chosen"},
            {"h": 11.0, "pick": 0, "trim": 0.7, "tail": True, "steps": "a"},
            {"h": 12.0, "pick": 1, "trim": None, "tail": True, "steps": "b"},
            {"h": 13.0, "pick": 2, "trim": None, "tail": False, "steps": "c"},
            {"h": 11.5, "pick": 0, "trim": 1.0, "tail": True, "steps": "d"},
            {"h": 11.2, "pick": 1, "trim": 0.7, "tail": True, "steps": "b"}]       # (the same steps as another: once)
    assert [w["steps"] for w in RG.alternatives(ways, "chosen")] == ["b", "c", "a", "d"]   # each selection's first
    assert RG.races_of("alt_H_0") == ["Orc", "Scourge", "Tauren", "Troll", "SkyborneH"]   # (every race: 2026-12-17, the owner)
    assert RG.races_of("new") == ["Orc", "Scourge", "Tauren", "Troll", "Human", "NightElf", "Dwarf", "Gnome", "SkyborneH",
                                  "SkyborneA"]   # (the Skyborne too, 2026-12-18)
    old, new = {"H": "o", "H.solo": "os"}, {"H": "n", "H.solo": "ns"}
    alts = {"alt_H_0": {"H": "x", "H.solo": "ns"}, "alt_H_1": {"H": "y", "H.solo": "ns"}}

    def res(hours, solo_new=100.0):
        r = {}
        for name, (orc, scourge) in hours.items():
            r[(name, "Orc")] = {"reached": True, "hours": orc, "at25": 18.0}
            r[(name, "Scourge")] = {"reached": True, "hours": scourge, "at25": 18.0}
        for r_ in ("Orc", "Scourge"):
            r[("old_solo", r_)] = {"reached": True, "hours": 100.0, "at25": 18.0}
            r[("new_solo", r_)] = {"reached": True, "hours": solo_new, "at25": 18.0}
        return r
    # the new route slower for a race, an alternative quicker for both: the alternative
    steps, said = RG.pick(old, new, res({"old": (100, 100), "new": (101, 99), "alt_H_0": (99, 99), "alt_H_1": (98, 101)}), alts)
    assert steps == {"H": "x", "H.solo": "ns"} and said["H"] == "alt_H_0"
    # both not slower: the quicker of them; none: the route of before
    _, said = RG.pick(old, new, res({"old": (100, 100), "new": (99.5, 99.5), "alt_H_0": (99, 99), "alt_H_1": (99, 101)}), alts)
    assert said["H"] == "alt_H_0"
    _, said = RG.pick(old, new, res({"old": (100, 100), "new": (99, 99), "alt_H_0": (99.5, 99), "alt_H_1": (99, 101)}), alts)
    assert said["H"] == "new"
    _, said = RG.pick(old, new, res({"old": (100, 100), "new": (101, 99), "alt_H_0": (100.5, 99), "alt_H_1": (99, 101)}), alts)
    assert said["H"] == "old"
    # (the routes judged together, SOLO_APART off: the new solo route, which every alternative has, slower: none of them)
    monkeypatch.setattr(RG, "SOLO_APART", False)
    steps, said = RG.pick(old, new, res({"old": (100, 100), "new": (99, 99), "alt_H_0": (98, 98), "alt_H_1": (98, 98)},
                                        solo_new=101.0), alts)
    assert said == {"H": "old"} and steps["H"] == "o"
    # each judged on its own (SOLO_APART, 2026-12-07): the levelling route's quickest way taken, the solo route kept
    monkeypatch.setattr(RG, "SOLO_APART", True)
    steps, said = RG.pick(old, new, res({"old": (100, 100), "new": (99, 99), "alt_H_0": (98, 98), "alt_H_1": (98, 98)},
                                        solo_new=101.0), alts)
    assert said == {"H": "alt_H_0", "H.solo": "old"} and steps == {"H": "x", "H.solo": "os"}
    # ...and the solo route's own ways played (solo_H_0): the quickest not slower for a race, whatever the levelling
    # route's verdict
    salts = dict(alts, solo_H_0={"H": "n", "H.solo": "s0"}, solo_H_1={"H": "n", "H.solo": "s1"})
    r = res({"old": (100, 100), "new": (101, 101)}, solo_new=101.0)
    r.update({("solo_H_0", x): {"reached": True, "hours": 99.0, "at25": 18.0} for x in RG.races_of("solo_H_0")})
    r.update({("solo_H_1", x): {"reached": True, "hours": 98.0, "at25": 18.5} for x in RG.races_of("solo_H_1")})
    steps, said = RG.pick(old, new, r, salts)
    assert said == {"H": "old", "H.solo": "solo_H_0"} and steps == {"H": "o", "H.solo": "s0"}
    assert RG.races_of("solo_H_0") == ["Orc", "Scourge", "Tauren", "Troll", "SkyborneH"]
    # (a solo route the same as the levelling route chosen isn't filed twice: the game takes the levelling route then)
    steps, _ = RG.pick(old, new, r, dict(salts, solo_H_0={"H": "n", "H.solo": "o"}))
    assert steps == {"H": "o"}
    # (the planner's ways come out filed as its pick is: its pick among them, byte for byte)
    db = dict(DB, quests={q: dict(x) for q, x in DB["quests"].items()})
    monkeypatch.setattr(G, "ROUTE_ALTS", {})
    built = G.build_steps(db, ("H",))
    assert built["H"] in [w["steps"] for w in G.ROUTE_ALTS["H"]] and JY.ALTS is None
    assert built.get("H.solo", built["H"]) in [w["steps"] for w in G.ROUTE_ALTS["H.solo"]]   # (the solo route's too)

def test_the_game_asks_once_whether_dungeon_quests_are_in_your_route():
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a103 t103")
    # 100 is done in a dungeon (Quests.lua's dungeon steps)
    L.eval("function(ns) ns.qdb.dsteps = { H = { [719] = 'a100c100t100' } }; ns.qdb.dungeons = { H = { [719] = "
           "'Blackfathom Deeps|20|28|24|1|1000|0|' } } end")(ns)
    ns.GuideInvalidate()
    ask = ns.GuideDungeonAsk()
    assert ask and ask.q == 100 and ask.dungeon == "Blackfathom Deeps"
    assert ns.GuideDungeonChoice(False)
    assert ns.GuideDungeonAsk() is None
    assert ns.GuideSteps(1)[1].st.q == 103                                   # left out: solo questing only
    L.execute("SlashCmdList.GOLDFANG('dungeons')")                          # /gf dungeons: back in
    ns.GuideInvalidate()
    # (taken with its run, 2026-12-06: GuideRoute.lua's LOOP.dungeon; the run planned, its pick-up first)
    assert ns.GuideSteps(1)[1].st.q == 103
    ns.PlanDungeon(719)
    assert ns.GuideSteps(1)[1].st.q == 100


def test_kill_quests_on_the_same_mobs_share_their_kills():
    # 2026-11-23, the owner: "yes fix the shared mobs": two quests on the same mobs are done in one go
    npcs = {75: _npc("Camp", 400, (50.0, 50.0)), 76: _npc("Plainstrider", 400, (55.0, 55.0), (56.0, 56.0))}
    quests = {640: _q("Plainstrider Menace", 12, 75, obj={"n": [76]}, counts={76: 7}, xp=900),
              641: _q("Plainstrider Beaks", 12, 75, obj={"n": [76]}, counts={76: 7}, xp=900),
              642: _q("Alone", 12, 75, obj={"n": [76]}, counts={76: 7}, xp=900)}
    quests[642]["lvl"] = 20   # (too far apart in level to be done together)
    J, pool = _journey(_db(quests, npcs))
    J.share(pool)
    a, b, c = J.Q[640], J.Q[641], J.Q[642]
    assert a.mins < a.mins0 and b.mins < b.mins0 and c.mins == c.mins0
    assert abs(a.kxp - a.kxp0 / 2) < 1                                     # half the kills each: half the kill XP


def test_a_breadcrumb_you_dont_have_doesnt_hold_its_quest_back():
    # 2026-11-23: Sergra Darkthorn (a Tauren's breadcrumb from Thunder Bluff) held Plainstrider Menace back for an Orc
    npcs = {77: _npc("Sergra", 400, (52.0, 31.0)), 78: _npc("Far Giver", 17, (40.0, 40.0))}
    quests = {650: _q("Sergra Darkthorn", 10, 78, finish=77, next=651, xp=200),
              651: _q("Plainstrider Menace", 12, 77, xp=900)}
    J, pool = _journey(_db(quests, npcs))
    s = JY.State(JY.xp_at(12), 400, (52.0, 31.0))
    assert ("a", 651) in [(k, q) for k, q, _ in J.actions(400, s, pool)]
    s.open[650] = "acc"                                                    # you have it: hand it in first
    assert ("a", 651) not in [(k, q) for k, q, _ in J.actions(400, s, pool)]


def test_spare_quests_fit_into_the_route_without_moving_its_own_steps():
    # 2026-11-24, the owner, on a player who leaves out dungeon and group quests ("That makes sense"): solo quests in
    # their place, slotted into the visits the route makes anyway
    npcs = {84: _npc("Camp", 400, (50.0, 50.0)), 85: _npc("North", 400, (50.0, 30.0)), 86: _npc("Near North", 400, (52.0, 32.0)),
            87: _npc("Far Off", 400, (95.0, 95.0)), 88: _npc("Far Giver", 400, (95.0, 96.0))}
    quests = {660: _q("Route's Own", 10, 84, obj={"n": [85]}, counts={85: 6}, xp=800),
              661: _q("Spare Near", 10, 84, obj={"n": [86]}, counts={86: 6}, xp=800),
              662: _q("Spare Far", 10, 88, obj={"n": [87]}, counts={87: 6}, xp=800)}
    J, pool = _journey(_db(quests, npcs))
    own = [("a", 660, (50.0, 50.0)), ("c", 660, (50.0, 30.0)), ("t", 660, (50.0, 50.0))]
    visits = JY.fit_spares(J, [(400, list(own))], {661, 662}, JY.xp_at(10))
    seq = visits[0][1]
    assert [x for x in seq if x[1] == 660] == own                               # the route's own steps as they were
    kinds = [k for k, q, _ in seq if q == 661]
    assert kinds == ["a", "c", "t"]
    assert abs(seq.index(("c", 661, (52.0, 32.0))) - seq.index(("c", 660, (50.0, 30.0)))) == 1   # done beside the field
    assert all(q != 662 for _, q, _ in seq)                                      # too far out of the way
    toks = JY.steps_of(visits, J.Q, spare={661})
    assert toks.index("s661") < toks.index("a661") and "s660" not in toks


def test_a_spare_quest_is_done_only_after_a_quest_youve_left_out():
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 a100 c100 t100 s103 a103 t103")
    L.eval("function(ns) ns.qdb.dsteps = { H = { [719] = 'a100c100t100' } }; ns.qdb.dungeons = { H = { [719] = "
           "'Blackfathom Deeps|20|28|24|1|1000|0|' } } end")(ns)
    ns.GuideInvalidate()
    assert all(x.st.q != 103 for x in ns.GuideSteps(5).values())             # nothing left out: the spare's off
    ns.GuideDungeonChoice(False)                                             # dungeon quests out: 100 owed
    assert ns.GuideSteps(1)[1].st.q == 103
    L.execute("SlashCmdList.GOLDFANG('dungeons')")                          # back in: the spare's off again
    ns.GuideInvalidate()
    assert all(x.st.q != 103 for x in ns.GuideSteps(5).values())


def test_what_an_escorts_giver_offers_is_taken_before_you_set_off():
    # 2026-11-24 in the route review: Tooga's escort in Tanaris, then a walk back across the zone for Oasis, from the
    # same goblin
    npcs = {89: _npc("Tooga", 400, (30.0, 60.0)), 90: _npc("Far End", 400, (66.0, 26.0)), 91: _npc("Oasis Mob", 400, (32.0, 62.0))}
    quests = {670: _q("Tooga's Quest", 20, 89, finish=90, escort=True, xp=2000),
              671: _q("Oasis", 20, 89, obj={"n": [91]}, counts={91: 5}, xp=1500)}
    J, pool = _journey(_db(quests, npcs))
    seq = J.plan_visit(400, JY.State(JY.xp_at(20), 400, (30.0, 60.0)), pool)
    order = [(k, q) for k, q, _ in seq]
    assert order.index(("a", 671)) < order.index(("t", 670))


def test_a_long_trip_for_one_poor_quest_at_the_end_of_a_chain_is_left_out():
    # 2026-11-24, the owner asked to cut the walking in Hillsbrad and the other zones that walked too much: the fourth
    # Elixir of Agony took the walk from Tarren Mill to the south coast and back for little
    npcs = {92: _npc("Camp", 400, (60.0, 20.0)), 93: _npc("Near", 400, (62.0, 24.0)), 94: _npc("South Coast", 400, (70.0, 80.0))}
    quests = {680 + i: _q(f"Near {i}", 30, 92, obj={"n": [93]}, counts={93: 5}, xp=2000) for i in range(4)}
    quests[690] = _q("Far and Poor", 30, 92, obj={"n": [94]}, counts={94: 5}, xp=300)
    quests[691] = _q("Opens a Chain", 30, 92, obj={"n": [94]}, counts={94: 5}, xp=300)
    for i in range(4):
        quests[692 + i] = _q(f"Chain {i}", 30, 92, xp=2000, pre=[691] if i == 0 else [692 + i - 1])
    J, pool = _journey(_db(quests, npcs))
    camp, near, far = (60.0, 20.0), (62.0, 24.0), (70.0, 80.0)
    seq = [("a", q, camp) for q in range(680, 684)] + [("a", 690, camp), ("a", 691, camp)] \
        + [("c", q, near) for q in range(680, 684)] + [("t", q, camp) for q in range(680, 684)] \
        + [("c", 690, far), ("t", 690, camp), ("c", 691, far), ("t", 691, camp)] \
        + [x for i in range(4) for x in (("a", 692 + i, camp), ("t", 692 + i, camp))]
    out = JY.lone_trips(J, [(400, seq)], set(pool), 30)
    assert 690 not in out or 691 not in out          # (each far one shares the trip with the other: neither alone)
    assert 691 not in out                            # it opens a chain of four: kept
    out = JY.lone_trips(J, [(400, [a for a in seq if a[1] != 691 and a[1] < 692])], set(pool) - {691, 692, 693, 694, 695}, 30)
    assert out == {690}


def test_a_set_one_of_which_is_kept_comes_whole():
    # 2026-11-24, the owner: "add the un'goro pylons": the northern pylon was kept, the eastern and western not, and
    # Making Sense of It needs all three
    npcs = {96: _npc("Collie", 400, (44.0, 8.0)), 97: _npc("Pylon Mob", 400, (60.0, 50.0))}
    quests = {700: _q("Crystals of Power", 53, 96, xp=5000), 701: _q("Northern Pylon", 53, 96, xp=3950, pre1=[700]),
              702: _q("Eastern Pylon", 53, 96, xp=3950, pre1=[700]), 703: _q("Western Pylon", 53, 96, xp=3950, pre1=[700]),
              704: _q("Making Sense of It", 53, 96, xp=525, pre=[701, 702, 703]),
              705: _q("Far Off Set", 20, 96, xp=500, pre=[700, 701])}   # (too far in level from its set)
    J, pool = _journey(_db(quests, npcs))
    keep = {700, 701}
    JY.finish_sets(J, keep, set(pool), pool)
    assert keep == {700, 701, 702, 703, 704}
    # one of the set not counted on (unsure_quests): the set isn't finished, and that's the end of it (2026-11-25: it
    # went round for ever)
    J.unsure = {702}
    keep = {700, 701}
    JY.finish_sets(J, keep, set(pool), pool)
    assert keep == {700, 701}


def test_an_item_lying_about_isnt_counted_as_rare_kills():
    # 2026-11-24: Un'Goro's power crystals lie about the crater and drop from mobs one time in a thousand; read as drops,
    # Crystals of Power took 90 minutes and 173,600 XP of kills
    x = _q("Crystals of Power", 53, 70, obj={"i": [900]}, counts={900: 7})
    items = {900: {"name": "Red Power Crystal", "n": None, "o": [5000]}}
    drops = {900: [(0.001, 9166, 0)]}
    assert G.kill_xp(x, items, drops) == 0
    assert G.quest_minutes(x, {}, {}, items, drops) < 20
    # a real drop that's rare is still kills, but never more than fit in the longest a quest's estimate runs
    rare = {900: {"name": "Rare Drop", "n": [9166], "o": None}}
    assert G.kill_xp(x, rare, drops) <= G.MAX_QUEST_MIN / G.KILL_MIN * (53 * 5 + 45)


def test_a_quest_an_item_starts_with_only_a_hand_in_is_planned_where_its_item_drops():
    # 2026-11-24 in game, the owner: "do we have this item quest in there? or any item quests?": A Simmering Storm,
    # started by the Dull Storm Orb that Dustwind Storm Witches drop, is just a hand-in to Rezlak
    npcs = {98: _npc("Storm Witch", 400, (52.0, 24.0), (53.0, 25.0)), 99: _npc("Rezlak", 400, (46.0, 79.0))}
    quests = {710: _q("Securing the Lines", 11, 99, obj={"n": [98]}, counts={98: 8}, xp=900),
              711: _q("A Simmering Storm", 11, None, finish=99, xp=875)}
    quests[711]["start"] = {"n": [], "o": [], "i": [7777]}
    db = dict(_db(quests, npcs), items={**DB["items"], 7777: {"name": "Dull Storm Orb", "n": [98], "o": None}})
    J, pool = _journey(db)
    assert 711 in pool and J.Q[711].dropmap == 400
    visits = JY.prune(J.run(JY.State(JY.xp_at(11), 400, (46.0, 79.0)), pool, stop_level=None))
    toks = JY.steps_of(visits, J.Q)
    assert "t711" in toks and "a711" not in toks                              # (the item starts it: no accept step)


def test_the_gold_paths_weigh_a_quests_gold_in_farming_time_and_carry_on_after_sixty():
    # 2026-11-24, the owner: the gold path is "to help players get their level 40 and 60 mount money"; "I would also
    # expect gold to continue after level 60"
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0))}
    quests = {720: _q("Rich Errand", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=4000, money=300000),
              721: _q("Plain Errand", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=400, money=0),
              730: _q("Sixty Bounty", 58, 120, obj={"n": [121]}, counts={121: 6}, xp=6000, money=200000),
              731: _q("Sixty Chore", 58, 120, obj={"n": [121]}, counts={121: 6}, xp=6000, money=10)}
    for q in quests.values():
        q["gv"] = q["money"]
    J, pool = _journey(_db(quests, npcs))
    full = JY.prune(J.run(JY.State(JY.xp_at(30), 400, (50.0, 50.0)), pool, stop_level=None, grey=True))
    farm = lambda lv: 20000.0   # (2g an hour at the best farm)
    gold, _ = JY.select(J, full, 30, "gold", pool, gold_worth=1.0, farm_gpm=lambda lv: farm(lv) / 60, margin=1e-6)
    assert 720 in gold and 721 not in gold                                 # 30g in a few minutes: hours of farming saved
    assert JY.farm_rate({"farms": {"H": {38: [{"gph": 50000}], 50: [{"gph": 90000}]}}}, "H")(45) == 50000.0
    # after 60: what's left that pays well enough for its time, by its gold
    after = JY.after_sixty(J, [], {730, 731}, farm, 400)
    handed = {q for _, seq in after for k, q, _ in seq if k == "t"}
    assert handed == {730}


def test_fast_can_go_on_past_its_levelling_quests_with_what_beats_grinding():
    # 2026-11-25, the play-through: Fast's route ran out at 57 or 58 and you ground the rest, where Gold, with its quests
    # after 60 behind the same route, was 3 h quicker to 60
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0))}
    quests = {740: _q("Late Bounty", 57, 120, obj={"n": [121]}, counts={121: 6}, xp=9000),
              741: _q("Late Chore", 57, 120, xp=100),   # (a minute's talk for 100 XP: grinding pays more)
              742: _q("Early Errand", 40, 120, obj={"n": [121]}, counts={121: 6}, xp=3000),
              743: _q("Group Bounty", 57, 120, obj={"n": [121]}, counts={121: 6}, xp=9000)}
    J, pool = _journey(_db(quests, npcs))
    tail = JY.level_tail(J, [], pool, solo=pool - {743}, home=400)
    handed = {q for _, seq in tail for k, q, _ in seq if k == "t"}
    assert handed == {740}   # (not the slow one, nor one under AFTER_LEVEL, nor a dungeon's)


def test_the_gold_paths_count_the_goal_characters_gathering():
    # 2026-11-24, the owner: "yes do both" (the companion counting your gathering in the gold route): a miner's farming
    # time at 50 is the mithril it can mine, when that beats the mobs
    db = {"farms": {"H": {50: [{"gph": 50000, "skin": 30000}]}},
          "nodes": {"Mithril Deposit": "M:175|47:40:50,50", "Small Thorium Vein": "M:245|48:30:40,40"},
          "nodeGph": {"Mithril Deposit": 80000, "Small Thorium Vein": 140000}, "zoneLevel": {47: 42, 48: 52}}
    assert JY.farm_rate(db, "H")(50) == 50000.0                              # no gathering: the mobs
    assert JY.farm_rate(dict(db, gather=["Skinning"]), "H")(50) == 80000.0   # skinning them
    assert JY.farm_rate(dict(db, gather=["Mining"]), "H")(50) == 140000.0    # thorium at 250 skill, in a zone of ~52
    assert JY.farm_rate(dict(db, gather=["Mining"]), "H")(40) == 80000.0     # at 40: mithril (200 skill), not thorium


def test_a_quest_whose_first_part_the_pool_hasnt_got_is_on_no_route():
    # 2026-11-25, the play-through: The Admiral's Orders was on the route without the envelope that starts its first
    # part, and Chen's Empty Keg without the keg; the planner counted them done (Journey.ready) and the guide passed them
    quests = {740: _q("First Part", 10, 70), 741: _q("Second Part", 10, 70, pre1=[740, 799]),
              742: _q("Third Part", 10, 70, pre=[741]), 743: _q("Needs Two", 10, 70, pre=[740, 798]),
              744: _q("Class Follow-up", 10, 70, pre=[797])}
    db_quests = {**quests, 797: _q("Warlock's Own", 10, 70, cls=256)}
    pool = {q: x for q, x in quests.items() if q != 740}                     # (740 isn't in the pool)
    assert JY.never_quests(pool, db_quests) == {741, 742, 743}                # (744: a class quest first, the class legs')
    assert JY.never_quests(quests, db_quests) == {743}


def test_the_levelling_paths_count_only_on_item_quests_whose_item_the_route_gets_you():
    # 2026-11-25, the play-through: Lakota'mani, Owatanka, Ursangous's Paw (a rare's or a roamer's drop nobody sends you
    # for) and Resting in Pieces (a 3% drop) were on the Fast route, their XP counted and never had
    npcs = {130: _npc("Camp", 400, (50.0, 50.0)), 131: _npc("Raptor", 400, (40.0, 40.0), (41.0, 41.0)),
            132: _npc("Rare Raptor", 400, (30.0, 30.0)), 133: _npc("Ravenclaw", 400, (60.0, 60.0), (61.0, 61.0)),
            134: _npc("Boss", 400, (70.0, 70.0))}
    quests = {750: _q("Raptor Horns", 20, 130, obj={"n": [131]}, counts={131: 8}, xp=1500),
              751: _q("Rare's Hoof", 20, None, finish=130, xp=1300),               # from the rare: no
              752: _q("Rare Drop Note", 20, None, finish=130, xp=1300),            # 3% from the raptors: no
              753: _q("Ravenclaw Note", 20, None, finish=130, obj={"i": [903]}, counts={903: 1}, xp=1300),  # its own: yes
              754: _q("Boss Hunt", 20, 130, obj={"n": [134]}, counts={134: 1}, xp=1500),
              755: _q("Boss's Letter", 20, None, finish=130, xp=1300),             # the boss you kill anyway: yes
              756: _q("After the Hoof", 20, 130, xp=1300, pre1=[751]),             # needs one of the noes: no
              757: _q("Lost Orders", 20, 130, obj={"i": [905]}, counts={905: 1}, xp=1300),   # nowhere to find: no
              758: _q("Enchanter's Errand", 20, 130, xp=1300, skill=(333, 1))}     # a profession: no
    for q, i in ((751, 900), (752, 901), (753, 903), (755, 904)):
        quests[q]["start"] = {"n": [], "o": [], "i": [i]}
    items = {**DB["items"], 900: {"name": "Hoof", "n": [132], "o": None}, 901: {"name": "Note", "n": [131], "o": None},
             903: {"name": "Ravenclaw Note", "n": [133], "o": None}, 904: {"name": "Letter", "n": [134], "o": None},
             905: {"name": "Orders", "n": None, "o": None}}
    drops = {900: [(1.0, 132, 0)], 901: [(0.03, 131, 0)], 903: [(-1.0, 133, 2)], 904: [(-1.0, 134, 2)]}
    db = dict(_db(quests, npcs), items=items, drops=drops)
    J, pool = _journey(db)
    J.drops = drops
    unsure = JY.unsure_quests(J, {q: db["quests"][q] for q in pool})
    assert unsure & set(quests) == {751, 752, 756, 757, 758}
    assert J.carrier == {755: 754}
    J.unsure = unsure
    keep = set()
    JY._chain_back(J, 756, pool, keep)
    assert keep == set()                                                     # (it needs the rare's hoof: none of it)
    JY._chain_back(J, 755, pool, keep)
    assert keep == {755, 754}                                                # (the boss's letter brings the boss hunt)


def test_an_item_quest_in_a_starting_zone_is_planned_in_it():
    # 2026-11-25, the play-through: Elwynn's Nibbled-On Book, from the kobolds, was planned as nowhere's in the shared
    # journey (grey by then), and Book Inventory, which needs it, in Elwynn without it
    npcs = {140: _npc("Elwynn Giver", 12, (48.0, 42.0)), 141: _npc("Kobold Vermin", 12, (47.0, 35.0), (48.0, 36.0))}
    npcs[141]["min"] = npcs[141]["max"] = 2   # (the kobolds at their quests' level: their fight, Quest.olvl)
    quests = {760: _q("Kobold Camp Cleanup", 2, 140, obj={"n": [141]}, counts={141: 10}, xp=170, zone=12),
              761: _q("Nibbled-On Book", 2, None, finish=140, xp=100, zone=12),
              762: _q("Book Inventory", 2, 140, xp=100, pre1=[761], zone=12)}
    quests[761]["start"] = {"n": [], "o": [], "i": [906]}
    db = dict(_db(quests, npcs), items={**DB["items"], 906: {"name": "Nibbled-On Book", "n": [141], "o": None}},
              zones={**DB["zones"], 12: "Elwynn Forest", 1519: "Stormwind City"})
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], {})
    toks = JY.build(db, "A", paths=("all",))["all"]
    first = toks[:toks.index("z1519")] if "z1519" in toks else toks
    assert "t761" in first and first.index("t761") < first.index("a762")


def test_two_routes_and_mount_moneys_quests_after_sixty(monkeypatch):
    # 2026-11-25, the owner: "collapse the paths as you described": the levelling route and the completionist's, and the
    # quests after 60 that pay well enough built once, after the levelling route, for Mount money ("H.money")
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0))}
    quests = {750: _q("Errand", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=4000, money=0),
              751: _q("Sixty Bounty", 59, 120, xp=1, money=500000),   # (its XP no use: no levelling route has it)
              752: _q("Sixty Chore", 59, 120, xp=1, money=10)}
    for q in quests.values():
        q["gv"] = q["money"]
    db = _db(quests, npcs)
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], {})
    routes = JY.build(db, "H")
    assert set(routes) == {"levelling", "all", "money"}

    def handed(toks):
        return {int(t[1:]) for t in toks if t[0] == "t"}
    assert 751 in handed(routes["money"]) and 752 not in handed(routes["money"])   # (pays well enough for its time)
    assert not handed(routes["money"]) & handed(routes["levelling"])               # (none of the levelling route's)
    assert {750, 751, 752} <= handed(routes["all"])
    assert routes["money"][0].startswith("z")                                       # (a leg of its own: the game adds it)
    assert set(JY.build(db, "H", paths=("all",))) == {"all"}                         # (no levelling route: none)
    # the steps' keys: "H" levelling, "H.all" the completionist's, "H.money" Mount money's (no class quests in it)
    monkeypatch.setattr(JY, "build", lambda db, f, paths, no_group=False: {
        "levelling": ["z400", "a753" if no_group else "a750"], "all": ["z400", "a752"], "money": ["z400", "a751"]})
    steps = G.build_steps(dict(DB), ("H",))
    assert steps["H"].startswith("z400 a750") and steps["H.all"].startswith("z400 a752")
    assert steps["H.money"] == "z400 a751"
    # ...and "H.solo", the levelling route planned without group quests (2026-12-01), where it differs
    assert steps["H.solo"].startswith("z400 a753")
    monkeypatch.setattr(JY, "build", lambda db, f, paths, no_group=False: {"levelling": ["z400", "a750"]})
    assert "H.solo" not in G.build_steps(dict(DB), ("H",))
    assert G.PATHS == ("levelling", "all")


def test_levelling_out_leaves_a_chain_out_of_the_levelling_route_only(monkeypatch):
    # 2026-11-26, the play-through's removal experiments: a quest the levelling route is quicker without
    # (journey.LEVELLING_OUT) goes, with the quests that need it; the completionist's journey keeps them all
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0))}
    quests = {750: _q("Errand", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=4000),
              753: _q("Far Errand", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=4000),
              754: _q("Far Errand Two", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=4000, pre=[753]),
              755: _q("Either Way", 30, 120, xp=900, pre1=[753, 750])}
    db = _db(quests, npcs)
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], {})

    def handed(toks):
        return {int(t[1:]) for t in toks if t[0] == "t"}
    monkeypatch.setattr(JY, "LEVELLING_OUT", {753})
    routes = JY.build(db, "H")
    assert not {753, 754} & handed(routes["levelling"])     # (754 needs 753)
    assert {750, 753, 754, 755} <= handed(routes["all"])    # (the completionist's has them)
    J = JY.Journey(db["quests"], db["npcs"], db["objects"], db["items"], db["zones"], "H", {})
    J.carrier = {}
    assert JY.left_out(J, set(quests)) == {753, 754}         # (755 can come after 750 instead)


def test_the_levelling_route_does_not_move_with_auction_prices(monkeypatch):
    # 2026-11-26: two builds 3 h apart, the same code, were 4.6 h apart to 60 for the Human: the gold selection (one of
    # the levelling ways, and every quest under 25) counted the auction house's worth of each quest (gv) and your farms,
    # and the companion builds the route every run. With LEVELLING_GOLD "coin" it counts the quests' worth at vendor
    # prices (gs, as the release build values them; their coin without it) and the mobs' coin
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0))}
    quests = {750: _q("Errand", 20, 120, obj={"n": [121]}, counts={121: 6}, xp=4000)}
    db = _db({750: dict(quests[750], gv=5000000, money=300)}, npcs)
    db["farms"] = {"H": {20: [{"gph": 99999999}]}}
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], {})
    seen = []
    real = JY.select

    def spy(J, visits, start_level, path, pool, *a, **kw):
        if path == "gold":
            seen.append((kw["gold"](J.Q[750]), kw["farm_gpm"](20)))
        return real(J, visits, start_level, path, pool, *a, **kw)
    monkeypatch.setattr(JY, "select", spy)
    monkeypatch.setattr(JY, "LEVELLING_GOLD", "coin")
    JY.build(db, "H")
    assert seen == [(300, JY.coin_rate(20) / 60)]      # (the quest's coin, not its 500 g at the auction house)


def test_a_quest_whose_mobs_are_spread_over_the_zone_is_done_as_you_go_last_in_the_visit():
    # 2026-11-25 in game, the owner: "this quest has raptors few and far between over the whole barrens, other guides just
    # has this as a do this if you see them while doing other quests rather than running all over the barrens"
    raptors = [(x, y) for x in (10.0, 30.0, 50.0, 70.0, 90.0) for y in (15.0, 45.0, 75.0)]   # (15 spots, all over)
    npcs = {90: _npc("Sergra", 400, (62.0, 36.0)), 92: _npc("Plainstrider", 400, (54.0, 32.0), (55.0, 33.0)),
            93: _npc("Raptor", 400, *raptors)}
    quests = {650: _q("Plainstrider Menace", 12, 90, obj={"n": [92]}, counts={92: 7}, xp=900),
              651: _q("Raptor Thieves", 12, 90, obj={"n": [93]}, counts={93: 12}, xp=900)}
    J, pool = _journey(_db(quests, npcs))
    assert J.Q[651].spread and not J.Q[650].spread
    assert not J.overlaps(400, 650, 651)                                    # (everywhere: no camp to share)
    seq = J.plan_visit(400, JY.State(JY.xp_at(12), 400, (63.0, 36.0)), pool)
    order = [(k, q) for k, q, _ in seq]
    # (both taken at Sergra, the camp's done, then the raptors are finished, then handed in)
    assert order.index(("c", 651)) > order.index(("c", 650))
    assert all(k != "c" for k, q in order[order.index(("c", 651)) + 1:])


def test_quests_whose_mobs_share_a_place_are_taken_first_and_done_as_one_step():
    # 2026-11-25 in game, the owner, at the Crossroads: "you have me farming plainstriders without picking up the other
    # quests when some of these mob groups overlap, I could be doing 3 quests at the same time but im doing one and
    # waiting for respawns": the beaks were by the gate, so the walk alone saw nothing lost in doing them first
    # Plainstrider Menace taken on the way in, its mobs on the road to the camp, Raptor Thieves in the camp
    npcs = {90: _npc("Sergra", 400, (62.0, 36.0)), 91: _npc("Gazrog", 400, (51.0, 30.5)),
            92: _npc("Plainstrider", 400, (54.0, 32.0), (55.0, 33.0)),
            93: _npc("Raptor", 400, (54.0, 29.0), (55.0, 29.5), (54.5, 28.5))}
    quests = {650: _q("Plainstrider Menace", 12, 90, obj={"n": [92]}, counts={92: 7}, xp=900),
              651: _q("Raptor Thieves", 12, 91, obj={"n": [93]}, counts={93: 12}, xp=900)}
    J, pool = _journey(_db(quests, npcs))
    assert J.overlaps(400, 650, 651)
    seq = J.plan_visit(400, JY.State(JY.xp_at(12), 400, (63.0, 36.0)), pool)
    order = [(k, q) for k, q, _ in seq]
    assert max(order.index(("a", 650)), order.index(("a", 651))) < min(order.index(("c", 650)), order.index(("c", 651)))
    assert not J.split_pairs(400, seq)
    tokens = JY.steps_of([(400, seq)], J.Q)
    assert "c650+651" in tokens or "c651+650" in tokens                     # one step: both quests' mobs as you meet them


def test_the_route_guard_runs_at_most_once_a_day(tmp_path, monkeypatch):
    # 2026-11-27, the owner: "make it run once a day" (your quest times move the data's key every hour you play)
    import os
    import time
    from wowgold import routeguard as RG
    monkeypatch.setattr(RG, "available", lambda: True)
    started = []
    monkeypatch.setattr(RG.subprocess, "Popen", lambda *a, **k: started.append(a) or None)
    db = {"_route_pending": {"folder": str(tmp_path), "key": "k", "factions": ["H"], "old": {}}}
    (tmp_path / "guard.last").write_text("x", encoding="utf-8")
    assert not RG.start(db) and not started                               # finished just now: not again today
    old = time.time() - 25 * 3600
    os.utime(tmp_path / "guard.last", (old, old))
    assert RG.start(db) and started                                       # a day on: yes


def test_the_route_guard_plays_the_default_player_mount_money_on(tmp_path, monkeypatch):
    # 2026-12-16, the guide review's stage 1: the game's default is Mount money on (Common.lua's ns.MountMoney), and the
    # guard played every route with it off; now on, the same runs, and --no-money plays it off as before
    from wowgold import routeguard as RG
    assert RG.MONEY is True
    argv = RG.playthrough_argv("Orc", tmp_path / "Quests_new.lua")
    assert argv[2:5] == ["Orc", "warrior", "60"] and "--path=levelling" in argv and "--money" in argv
    assert f"--data={tmp_path / 'Quests_new.lua'}" in argv
    assert "--money" not in RG.playthrough_argv("Orc", "q.lua", money=False)
    # (play: one run for each race of each file, as before, every one with Mount money on)
    seen = []

    class Done:
        def poll(self):
            return 0
    monkeypatch.setattr(RG.subprocess, "Popen", lambda a, **k: seen.append(a) or Done())
    monkeypatch.setattr(RG.time, "sleep", lambda s: None)
    RG.play({"old": "a.lua", "new": "b.lua", "alt_H_0": "c.lua"}, tmp_path)
    assert len(seen) == 10 + 10 + 5 and all("--money" in a for a in seen)   # (every race; a side's own for its alternative)
    # (--no-money on the command line: off, for this run)
    monkeypatch.setattr(RG, "judge", lambda db, render=None: {"money": RG.MONEY})
    monkeypatch.setattr(RG, "release_render", lambda: None)
    import pickle
    pkl = tmp_path / "pending.pkl"
    pkl.write_bytes(pickle.dumps({}))
    monkeypatch.setattr(RG, "MONEY", True)   # (put back after the test, whatever main sets)
    RG.main([str(pkl), "--no-money"])
    assert RG.MONEY is False and '"money": false' in (tmp_path / "guard.log").read_text(encoding="utf-8")
    assert "--money" not in RG.playthrough_argv("Orc", "q.lua")


def test_a_factions_own_settings_hold_while_its_route_is_built_and_no_longer(monkeypatch):
    # 2026-11-28, the play-through, the Horde at 25-40: a zeppelin and a flight each way for a quest or two at a time;
    # the Horde's journey counts a one-quest trip as small and crosses the sea only when it's twice as good
    # (FACTION_SETTINGS), the Alliance's keeps the module's; 2026-12-07: each side's early trim, the Alliance's zone wait
    assert JY.FACTION_SETTINGS == {"H": {"CONTINENT_STICK": 2.0, "SMALL_VISIT": 6, "EARLY_TRIM": 0.5},
                                   "A": {"EARLY_TRIM": None, "ZONE_WAIT": 0.3}}
    seen = []
    monkeypatch.setattr(JY, "_build", lambda db, f, paths, no_group=False: seen.append(
        (f, JY.SMALL_VISIT, JY.CONTINENT_STICK, JY.EARLY_TRIM, JY.ZONE_WAIT)) or {})
    before = (JY.SMALL_VISIT, JY.CONTINENT_STICK, JY.EARLY_TRIM, JY.ZONE_WAIT)
    JY.build({}, "H")
    JY.build({}, "A")
    assert seen == [("H", 6, 2.0, 0.5, before[3]), ("A", before[0], before[1], None, 0.3)]
    assert (JY.SMALL_VISIT, JY.CONTINENT_STICK, JY.EARLY_TRIM, JY.ZONE_WAIT) == before    # (put back after)
    monkeypatch.setattr(JY, "_build", lambda db, f, paths, no_group=False: 1 / 0)
    try:
        JY.build({}, "H")
    except ZeroDivisionError:
        pass
    assert (JY.SMALL_VISIT, JY.CONTINENT_STICK, JY.EARLY_TRIM, JY.ZONE_WAIT) == before   # (after a failed build too)


def test_the_route_guard_judges_each_faction_by_its_own_races(monkeypatch):
    # 2026-11-28, the owner: a slower Alliance rebuild (Human 90.1 -> 98.9 h) kept the quicker Horde one out
    from wowgold import routeguard as RG
    old = {"H": "a1", "H.all": "a1 a2", "A": "a5", "A.all": "a5 a6"}
    new = {"H": "a1 a3", "H.all": "a1 a2 a3", "A": "a5 a7", "A.all": "a5 a6 a7"}
    fast, slow = {"reached": True, "hours": 86.0, "at25": 14.0}, {"reached": True, "hours": 99.0, "at25": 14.6}
    base = {"reached": True, "hours": 90.0, "at25": 14.1}
    res = {("old", r): base for _, r in RG.RACES}
    res.update({("new", r): (fast if f == "H" else slow) for f, r in RG.RACES})
    steps, said = RG.pick(old, new, res)
    assert said == {"A": "old", "H": "new"}
    assert steps == {"H": "a1 a3", "H.all": "a1 a2 a3", "A": "a5", "A.all": "a5 a6 a7"}   # (Completionist: newest)
    # one Horde race slower keeps the Horde's too; a faction left as it was is "same"
    res[("new", "Orc")] = slow
    assert RG.pick(old, new, res) == ({"H": "a1", "H.all": "a1 a2 a3", "A": "a5", "A.all": "a5 a6 a7"},
                                      {"A": "old", "H": "old"})   # (the levelling routes kept; Completionist: newest)
    same = dict(new, A="a5", **{"A.all": "a5 a6"})
    res[("new", "Orc")] = fast
    assert RG.pick(old, same, res)[1] == {"A": "same", "H": "new"}
    # ...and played solo too (Group quests off, the solo route): slower there keeps the faction's route of before
    # (2026-12-01, the owner: "yes do the solo route")
    res.update({(k, r): base for k in ("old_solo", "new_solo") for _, r in RG.RACES})
    monkeypatch.setattr(RG, "SOLO_APART", False)   # (the faction's routes judged together, as before 2026-12-07)
    assert RG.pick(old, new, res)[1] == {"A": "old", "H": "new"}
    res[("new_solo", "Scourge")] = slow
    steps, said = RG.pick(old, new, res)
    assert said == {"A": "old", "H": "old"}
    # (the Completionist's route is the newest either way: every quest it can place, not a time; 2026-12-02)
    assert steps == {"H": "a1", "H.all": "a1 a2 a3", "A": "a5", "A.all": "a5 a6 a7"}
    # each judged on its own (SOLO_APART): the Horde's levelling route taken, its solo route (the levelling route of
    # before, the route having none of its own) kept; the Alliance's solo route taken, its levelling route kept
    monkeypatch.setattr(RG, "SOLO_APART", True)
    steps, said = RG.pick(old, new, res)
    assert said == {"A": "old", "A.solo": "new", "H": "new", "H.solo": "old"}
    assert steps == {"H": "a1 a3", "H.all": "a1 a2 a3", "H.solo": "a1", "A": "a5", "A.all": "a5 a6 a7", "A.solo": "a5 a7"}
    assert "groupQuests = false" in RG.SOLO_LINE


def test_the_solo_route_is_planned_without_group_and_elite_quests():
    # 2026-12-01, the owner: "yes build it": with Group quests off the guide takes a route planned without them (the
    # levelling route planned round them left solo players grinding: 11-12 h slower to 60 in the play-through)
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0))}
    quests = {770: _q("Errand", 10, 120, obj={"n": [121]}, counts={121: 6}, xp=4000, money=0),
              771: _q("The Elite's Key", 10, 120, obj={"n": [121]}, counts={121: 1}, xp=9000, money=0)}
    quests[771]["grp"] = 2
    db = _db(quests, npcs)
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], {})

    def handed(toks):
        return {int(t[1:]) for t in toks if t[0] == "t"}
    assert 771 in handed(JY.build(db, "H", ("levelling",))["levelling"])
    solo = JY.build(db, "H", ("levelling",), no_group=True)["levelling"]
    assert 770 in handed(solo) and 771 not in handed(solo)


def test_a_quest_an_item_starts_counts_an_object_that_holds_the_item_as_where_it_starts():
    # 2026-12-01 in game, the owner at Chen's Empty Keg (a keg on the ground in the Barrens): "why dont we pick this quest
    # up?": only a mob's drop counted, so the quest was nowhere and on no route
    npcs = {120: _npc("Brewmaster", 400, (50.0, 50.0))}
    objects = {61: {"name": "Old Keg", "zone": 400, "spawns": {400: [(41.0, 52.0)]}}}
    items = {4926: {"name": "Old Empty Keg", "n": None, "o": [61]}}
    x = _q("The Empty Keg", 15, None, finish=120, xp=1050)
    x["start"] = {"n": [], "o": [], "i": [4926]}
    assert JY.drop_map(x, npcs, items, objects) == 400
    assert JY.drop_map(x, npcs, items) is None                     # (no objects: as before)
    db = dict(_db({780: x}, npcs), objects=objects, items=items)
    pool = JY.pool_of(db, "H")
    assert 780 in pool
    J = JY.Journey(pool, npcs, objects, items, db["zones"], "H")
    assert 780 not in JY.unsure_quests(J, pool)                     # (the levelling route counts on it: a sure thing)
    assert J.Q[780].objstart                                        # (the route gets the item: an "a" step)
    visits = [(400, [("a", 780, None), ("t", 780, (50.0, 50.0))])]
    assert JY.steps_of(visits, J.Q) == ["z400", "a780", "t780"]


def test_the_completionist_route_sweeps_up_what_its_journey_left():
    # 2026-12-01, the owner: "are there other quests like this we're missing?": the journey goes where the XP is, so a
    # quest grey by the time it passed was on no route, though the completionist's is the one with them all
    npcs = {120: _npc("Camp", 400, (50.0, 50.0)), 121: _npc("Field", 400, (52.0, 52.0)),
            122: _npc("Far Hut", 17, (10.0, 10.0))}
    quests = {790: _q("Errand", 30, 120, obj={"n": [121]}, counts={121: 6}, xp=4000, money=0),
              791: _q("Old Delivery", 3, 122, finish=122, xp=40, money=0)}
    db = _db(quests, npcs)
    G.estimate_xp(db["quests"])
    for x in db["quests"].values():
        x["kxp"] = G.kill_xp(x, db["items"], {})
        x["mins"] = x["est"] = G.quest_minutes(x, db["npcs"], db["objects"], db["items"], {})
    pool = JY.pool_of(db, "H")
    J = JY.Journey(pool, db["npcs"], db["objects"], db["items"], db["zones"], "H")
    s = JY.State(JY.xp_at(40), 400, None)
    s.done = {790}
    swept = J.sweep(s, set(pool))
    handed = {q for _, seq in swept for k, q, _ in seq if k == "t"}
    assert handed == {791}                                    # (grey at 40: no XP draws a trip; the sweep goes)
    assert J.sweep(s, set(pool)) == []                        # (nothing left)
    assert not J.grey and not getattr(J, "sweeping", False)    # (as it was after)


def test_the_finished_routes_visits_are_walked_the_short_way_round_again():
    # 2026-12-06, the walking: a visit is planned as the journey goes, then the route changes under it (two visits to
    # one map made one, spares and the tail put in) and its order isn't the short way round any more: refine_visits
    npcs = {80: _npc("Camp", 400, (50.0, 50.0)),
            81: _npc("North", 400, (50.0, 30.0)), 82: _npc("East", 400, (70.0, 50.0)), 83: _npc("NE", 400, (65.0, 35.0))}
    quests = {610 + i: _q(f"Field {i}", 10, 80, obj={"n": [81 + i]}, counts={81 + i: 6}, xp=800) for i in range(3)}
    J, pool = _journey(_db(quests, npcs))
    field = {610: (50.0, 30.0), 611: (70.0, 50.0), 612: (65.0, 35.0)}
    # a star: out to each field and back to the camp before the next
    star = [(k, q, field[q] if k == "c" else (50.0, 50.0)) for q in (610, 611, 612) for k in "act"]
    seq = JY.refine_visits(J, [(400, star)], JY.State(JY.xp_at(10), 400, (50.0, 50.0)))[0][1]
    assert sorted((k, q) for k, q, _ in seq) == sorted((k, q) for k, q, _ in star)   # (the same steps)
    assert JY.visit_walk(seq, 400) < JY.visit_walk(star, 400) * 0.8
    order = [(k, q) for k, q, _ in seq]
    for q in (610, 611, 612):   # (the rules hold: taken, done, handed in)
        assert order.index(("a", q)) < order.index(("c", q)) < order.index(("t", q))


def _reordered(s: set, k: int) -> set:
    """the same quests as s, listed in another order (a set copied, or pickled, lists its quests in an order of its own)"""
    pad = range(-1, -1 - 64 * k, -1)
    out = set(pad)   # (a bigger table first: the quests fall into other places)
    out.update(sorted(s, reverse=bool(k % 2)))
    out.difference_update(pad)
    return out


def test_the_planners_picks_dont_go_by_the_order_a_set_lists_its_quests_in():
    # 2026-12-07: the levelling ways built from copies of the planner (journey._ways) moved one Alliance quest, a copied
    # set listing its quests in another order: a tie among select's quests went by that order. Quest order decides
    npcs = {80: _npc("Camp", 400, (50.0, 50.0)), 81: _npc("Boar", 400, (55.0, 55.0), (56.0, 56.0)),
            82: _npc("Wolf", 400, (40.0, 60.0), (41.0, 61.0))}
    quests = {620 + i: _q(f"Good {i}", 10, 80, obj={"n": [81]}, counts={81: 4}, xp=3000) for i in range(2)}
    alike = [630 + 8192 * i for i in range(8)]   # (ids a set's table puts in one place: their order is the set's own)
    quests.update({q: _q(f"Alike {q}", 10, 80, obj={"n": [82]}, counts={82: 12}, xp=700) for q in alike})
    J, pool = _journey(_db(quests, npcs))
    visits = JY.prune(J.run(JY.State(JY.xp_at(10), 400, (50.0, 50.0)), set(pool), stop_level=None))
    picks = set()
    for k in range(6):
        keep, spare = JY.select(J, visits, 10, "fast", _reordered(set(pool), k), solo=_reordered(set(pool), k + 1))
        picks.add((frozenset(keep), frozenset(spare)))
    assert len(picks) == 1                                      # the same quests, however the sets list them
    kept = [q for q in alike if q in next(iter(picks))[0]]
    assert 0 < len(kept) < 8 and kept == alike[:len(kept)]   # (a tie: the lower quests first)


def test_a_quest_at_the_far_end_of_a_zone_pays_for_the_walk_there_in_the_selection_that_measures_it():
    # 2026-12-07, the 25-40 band: a quest given and handed in at the hub had no walk of its own in select (its nearest
    # neighbour was the hub), however far its objectives were; "removal" counts what its steps add to the visit
    npcs = {80: _npc("Hub", 400, (50.0, 50.0)), 81: _npc("Near", 400, (52.0, 52.0)), 82: _npc("Far", 400, (90.0, 90.0))}
    quests = {650: _q("Near By", 30, 80, obj={"n": [81]}, counts={81: 5}, xp=2000),
              651: _q("Far Off", 30, 80, obj={"n": [82]}, counts={82: 5}, xp=2000)}
    J, pool = _journey(_db(quests, npcs))
    hub, near, far = (50.0, 50.0), (52.0, 52.0), (90.0, 90.0)
    seq = [("a", 650, hub), ("a", 651, hub), ("c", 650, near), ("c", 651, far), ("t", 650, hub), ("t", 651, hub)]
    a, b = JY.select_walks(J, [(400, seq)]), JY.select_walks(J, [(400, seq)], "removal")
    assert a[651] == 0.0                                     # (the hub is its nearest neighbour)
    assert b[651] > 10 * b[650] and b[651] > 1.0              # the walk out to its objectives and back


def test_a_ways_later_quests_dont_pull_quests_under_the_split_level_into_it():
    # 2026-12-07: under SPLIT_LEVEL every levelling way has the early selection's quests; a later quest of a way that
    # needs one under it the early selection left out pulled it in (the Horde's gold selection: Weapons of Choice, 24,
    # for the quests after it, and the route 145.7/143.2 h to 60 for the Orc and the Undead against 140.3/137.0
    # without it): such a quest is left out of the way
    from types import SimpleNamespace as NS
    Q = {1: NS(lvl=20, pre=[], pre1=[]), 2: NS(lvl=24, pre=[], pre1=[]), 3: NS(lvl=27, pre=[2], pre1=[]),
         4: NS(lvl=28, pre=[3], pre1=[]), 5: NS(lvl=27, pre=[1], pre1=[]), 6: NS(lvl=30, pre=[], pre1=[])}
    J = NS(Q=Q, unsure=set(), carrier={})
    band = lambda q: Q[q].lvl
    keep = JY.early_keep(J, {3, 4, 5, 6, 2}, {1}, set(Q), band)
    assert keep == {1, 5, 6}        # 3 needs 2 (24), not an early quest: out, and 4 after it
    assert JY.early_keep(J, {3, 4}, {1, 2}, set(Q), band) == {1, 2, 3, 4}   # (the early quests have it: in)


def test_the_route_is_built_with_the_databases_own_zone_sizes_in_any_process(monkeypatch):
    # 2026-12-07: guide.zone_yards went by sizes only questdb.build set (guide.set_zones), so the route guard's own
    # process and tools/route_time.py planned Forever's zones at DEFAULT_YARDS and built another route than
    # tools/route_check.py on the same data (the Orc 140.3 h to 60 against 145.7)
    G.set_zones({})   # (a process that never ran questdb.build)
    seen = []
    monkeypatch.setattr(JY, "builds", lambda db, tasks, alts=False: seen.append(G.zone_yards(400)) or
                        [({}, []) for _ in tasks])
    db = dict(DB, quests={q: dict(x) for q, x in DB["quests"].items()}, yards={"Thousand Needles": (1234.0, 987.0)})
    G.build_steps(db, ("H",))
    assert seen == [(1234.0, 987.0)]


def test_the_route_check_plays_the_kept_route_to_a_level_then_the_new_one(monkeypatch):
    # 2026-12-17, the owner: "yes add the combined routes to the route check": the Horde solo route's rebuild was
    # behind the kept one at every band to 50 and ahead at 50-60, where the kept one ran out of quests
    from wowgold import routeguard as RG
    monkeypatch.setattr(RG, "SPLICE_AHEAD", 2)
    qs = {q: {"lvl": lv} for q, lv in ((1, 10), (2, 10), (3, 20), (4, 20), (5, 30), (6, 30), (7, 30), (9, 30))}
    old = "z1 a1 t1 a2 a7 t2 z2 a3 t3 a4 t4 z3 a5 t5 a6 t6 z4 c7 t7"
    new = "z1 a1 t1 z5 a3 t3 a4 t4 a2 t2 a9 t9 z6 a5 t5"
    assert RG.splice_at(old, qs, 20) == 6 and RG.splice_at(new, qs, 20) == 3   # (the zone before hand-ins of 20)
    assert RG.splice_at(old, qs, 40) is None
    s = RG.splice(old, new, qs, 20)
    # (old's to 20; then Quest 7, taken there and handed in only on old's way: old's steps for it, with its zone; then
    # new's from 20, less what old's part did: Quest 2)
    assert s == "z1 a1 t1 a2 a7 t2 z4 c7 t7 z5 a3 t3 a4 t4 a9 t9 z6 a5 t5", s
    assert RG.splice(old, old, qs, 20) is None                                  # (the same route: nothing to play)
    assert min(RG.SPLICE_LEVELS) == 20   # (the kept start, the new route from there: 2026-12-23, 12 to 28 h quicker)
    assert RG.races_of("solo_H_m50") == ["Orc", "Scourge", "Tauren", "Troll", "SkyborneH"]   # (its side's races, as the others)
