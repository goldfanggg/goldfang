"""The arrow goes round camps of mobs well over your level (2026-11-25, the owner, on a level 13 warrior in the Barrens:
"shouldn't the pathing just avoid those areas rather than have me walk through them?"). Danger.lua, wowgold.camps."""
from tests.test_learning import boot


def at(L, ns, level, camps):
    L.execute(f"UnitLevel = function() return {level} end; MOCK.inside = false")
    L.execute("CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end")
    ns.qdb.camps[400] = camps
    ns.DangerReset()


def test_the_arrow_goes_round_a_camp_three_levels_over_you_the_shorter_way():
    L, ns = boot()
    # (the mock's map is 1,000 yards a side: 10 yards a percent) Scytheclaws 16-18 between you and the step
    at(L, ns, 13, "50,51,3,16,18,0,,Sunscale Scytheclaw")
    L.execute("MOCK.px, MOCK.py = 0.30, 0.50")
    t = L.table_from({"area": 400, "x": 70.0, "y": 50.0})
    via = ns.PathVia(t)
    assert via.kind == "danger" and via.camp.name == "Sunscale Scytheclaw"
    # past the camp's side (its 30 yards, the 20 a mob notices you from, and room), the side it's less in the way of
    assert abs(via.x - 50.0) < 1 and via.y < 51 - 5
    ns.ArrowTarget(t, "Kill Razormane", "here")
    # (2026-12-07, the text audit: the warning line's words; the mob on the arrow's hover)
    assert "around a level 16-18 camp" in L.eval("GoldfangArrow.text:GetText()")   # (the way: its own line)
    assert any("Sunscale Scytheclaw" in t for t in ns.ArrowTip().values())


def test_camps_you_can_handle_friendly_ones_and_the_one_the_step_is_in_arent_gone_round():
    L, ns = boot()
    L.execute("MOCK.px, MOCK.py = 0.30, 0.50")
    # (a new target each time: PathVia keeps its answer for a target 2 seconds)
    tgt = lambda: L.table_from({"area": 400, "x": 70.0, "y": 50.0})
    at(L, ns, 13, "50,50,3,14,15,0,,Sunscale Lashtail")                         # 1-2 over you: straight on
    assert ns.PathVia(tgt()) is None
    at(L, ns, 13, "50,50,3,30,30,1,H,Crossroads Grunt")                         # your side's guards
    assert ns.PathVia(tgt()) is None
    at(L, ns, 13, "50,50,3,30,30,1,A,Theramore Marine")                         # the other side's: round them
    assert ns.PathVia(tgt()).kind == "danger"
    at(L, ns, 8, "50,50,3,9,10,1,,Kolkar Pack Runner")                          # an elite counts 3 more
    assert ns.PathVia(tgt()).kind == "danger"
    # the step in the camp: no way round; the arrow says what's there
    at(L, ns, 13, "70,50,3,16,18,0,,Sunscale Scytheclaw")
    assert ns.PathVia(tgt()) is None
    ns.ArrowTarget(tgt(), "Kill Scytheclaw", "here")
    # (on its own line under the distance, 2026-11-27: one line was "a lot of text")
    assert "camp" not in L.eval("GoldfangArrow.dist:GetText()")
    assert L.eval("GoldfangArrow.text:GetText()") == "|cffff7f50Camp · level 16-18|r"


def test_the_camp_warning_is_its_own_line_under_the_distance_and_name():
    # 2026-11-27, the owner, from a screenshot: "1,017 yd · Kreenig Snarlsnout · among the level 18-19 elite Razormane
    # Berserker", "is a lot of text for one line"
    import re
    L, ns = boot()
    L.execute("MOCK.px, MOCK.py = 0.30, 0.50")
    at(L, ns, 13, "70,50,3,18,19,1,,Razormane Berserker")
    ns.ArrowTarget(L.table_from({"area": 400, "x": 70.0, "y": 50.0, "who": "Tarn Ember"}), "Kill Tarn Ember", "here")
    plain = lambda s: re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s or "")
    assert re.fullmatch(r"[\d,]+ yd · ~[\d a-z]+\nTarn Ember", plain(L.eval("GoldfangArrow.dist:GetText()")))
    assert L.eval("GoldfangArrow.text:GetText()") == "|cffff7f50Elite camp · level 18-19|r"
    assert "Elite camp: level 18-19 Razormane Berserker" in list(ns.ArrowTip().values())
    # the line sits under the distance, the distance under the arrow
    assert L.eval("GoldfangArrow.text._point[2] == GoldfangArrow.dist and GoldfangArrow.text._point[1] == 'TOP'")
    assert L.eval("GoldfangArrow.dist._point[2] == GoldfangArrow.arrow and GoldfangArrow.dist._point[3] == 'BOTTOM'")
    # there: "You're here", and the warning goes
    L.execute("MOCK.px, MOCK.py = 0.70, 0.50")
    ns.ArrowUpdate()
    assert plain(L.eval("GoldfangArrow.dist:GetText()")).startswith("You're here")
    assert L.eval("GoldfangArrow.text:GetText()") == ""


def test_two_camps_in_a_row_the_arrow_heads_round_the_nearer_first():
    L, ns = boot()
    at(L, ns, 13, "45,50,2,16,18,0,,Sunscale Scytheclaw;60,50,2,20,21,0,,Razormane Raider")
    L.execute("MOCK.px, MOCK.py = 0.30, 0.50")
    via = ns.PathVia(L.table_from({"area": 400, "x": 75.0, "y": 50.0}))
    assert via.kind == "danger" and via.camp.name == "Sunscale Scytheclaw" and via.x < 50


def test_camps_are_built_from_hostile_mobs_only_and_ride_in_quests_lua():
    from wowgold import camps as CM
    from wowgold import questdb as QD
    from tests.test_quests import DB
    out = CM._clusters([(10.0, 10.0), (12.0, 11.0), (40.0, 40.0)])
    assert sorted(len(g) for g in out) == [1, 2]
    db = dict(DB, camps={17: "50.0,51.0,3.0,16,18,0,,Sunscale Scytheclaw"})
    assert 'ns.qdb.camps = {[17]="!Sunscale Scytheclaw,?D?N0N@B0"}' in QD.render(db, 0)
    lua = QD.render(db, 0, 2)
    assert 'ns.qdb.camps = {[17]="50.0,51.0,3.0,16,18,0,,Sunscale Scytheclaw"}' in lua


def test_the_planner_and_play_through_go_round_the_same_way_as_the_arrow():
    """2026-11-25, the owner: "do the planner detour cost and simulator too": wowgold.camps is Danger.lua's twin"""
    from wowgold import camps as CM
    L, ns = boot()
    camps = "45,52,2,16,18,0,,Sunscale Scytheclaw;60,49,2,20,21,0,,Razormane Raider"
    at(L, ns, 13, camps)
    L.execute("MOCK.px, MOCK.py = 0.30, 0.50")
    lua = ns.PathVia(L.table_from({"area": 400, "x": 75.0, "y": 50.0}))
    lst = CM.dangers(CM.parse(camps), 13, "H", 1000.0, 1000.0)        # (the mock's map: 1,000 yards a side)
    py = CM.via(lst, (300.0, 500.0), (750.0, 500.0))
    assert abs(py[0] / 10 - lua.x) < 0.01 and abs(py[1] / 10 - lua.y) < 0.01
    straight = 450.0
    assert CM.path_yards(lst, (300.0, 500.0), (750.0, 500.0)) > straight + 20
    assert CM.path_yards(CM.dangers(CM.parse(camps), 20, "H", 1000.0, 1000.0), (300.0, 500.0), (750.0, 500.0)) == straight


def test_the_planner_counts_the_walk_round_a_camp_well_over_you():
    from wowgold import camps as CM
    from wowgold import guide as G
    from wowgold import journey as JY
    from tests.test_journey import _db, _journey, _npc
    from tests.test_guide import _q
    J, _ = _journey(_db({650: _q("Plainstrider Menace", 12, 90, obj={"n": [92]})},
                        {90: _npc("Sergra", 400, (62.0, 36.0)), 92: _npc("Plainstrider", 400, (54.0, 32.0), (55.0, 33.0))}))
    J.camps = {400: CM.parse("50,50,3,16,18,0,,Sunscale Scytheclaw")}
    yd = G.yd_per_pct(400)
    extra = J.detour(400, (30.0, 50.0), (70.0, 50.0), 13)
    assert extra * yd > 20                                                  # round it
    assert J.detour(400, (30.0, 50.0), (70.0, 50.0), 16) == 0               # at 16 it's 0-2 over you: straight through
    assert J.detour(400, (30.0, 20.0), (70.0, 20.0), 13) == 0               # not in the way
    JY.DETOUR = False
    try:
        assert J.detour(400, (30.0, 50.0), (70.0, 50.0), 13) == 0
    finally:
        JY.DETOUR = True


def test_only_quests_whose_mobs_are_thin_on_the_ground_are_done_as_you_go(monkeypatch):
    """2026-11-25, the play-through with mobs found as the land has them: of ~300 quests spread over their zone most had
    plenty of mobs (met anyway); Raptor Thieves' raptors are few and far between, Plainstrider Menace's aren't"""
    from wowgold import camps as CM
    from wowgold import guide as G
    from tests.test_guide import _q
    grid = [[x, y] for x in (10.0, 30.0, 50.0, 70.0, 90.0) for y in (15.0, 45.0, 75.0)]   # (all over: journey.is_spread)
    thick = [[x + dx, y + dy] for x, y in grid for dx in (0, 0.3, 0.6) for dy in (0, 0.3, 0.6)]   # (9 a spot)
    full = {"X-Npc-60-7": {400: grid}, "X-Npc-61-7": {400: thick}}
    monkeypatch.setattr(CM.Q, "_meta", lambda a: {"x": 1})
    monkeypatch.setattr(CM.Q, "_row", lambda meta, k: full.get(k))
    monkeypatch.setattr(G, "zone_yards", lambda z: (1000.0, 1000.0))
    npc = lambda n: {"name": n, "min": 12, "max": 13, "zone": 400, "f": None, "spawns": {400: [tuple(p) for p in grid]}}
    db = {"npcs": {60: npc("Sunscale Lashtail"), 61: npc("Plainstrider")}, "objects": {}, "items": {},
          "quests": {1: _q("Raptor Thieves", 12, 10, obj={"n": [60]}), 2: _q("Plainstrider Menace", 12, 10, obj={"n": [61]}),
                     3: _q("A camp", 12, 10, obj={"n": [62]})}}
    db["npcs"][62] = dict(npc("Razormane"), spawns={400: [(50.0, 50.0), (51.0, 50.0)]})
    # (objects to collect over the zone: not met as you go; Filthy Paws' Miners' Gear was left to the end of Loch Modan)
    db["objects"][70] = {"name": "Miners' Gear", "zone": 400, "spawns": {400: [tuple(p) for p in grid]}}
    db["quests"][4] = _q("Filthy Paws", 12, 10, obj={"o": [70]})
    assert CM.mark_sparse(db, "x") == 1
    assert [db["quests"][q]["spread"] for q in (1, 2, 3, 4)] == [True, False, False, False]


def test_forevers_own_nameless_side_npcs_far_over_their_area_are_not_camps(monkeypatch):
    # 2026-11-27 in game, the owner at Deathguard Bartholomew in Brill: "elite camp, level 60 (Harvest Golem V000-A)"
    from wowgold import camps as CM
    rows = {
        "X-Npc-1501-S": {1: "Mindless Zombie", 4: 5, 5: 6, 13: None}, "X-Npc-1501-7": {85: [[30, 66], [31, 66]]},
        "X-Npc-1502-S": {1: "Wretched Zombie", 4: 6, 5: 7, 13: None}, "X-Npc-1502-7": {85: [[32, 64], [33, 64]]},
        "X-Npc-1503-S": {1: "Scarlet Warrior", 4: 9, 5: 10, 13: None}, "X-Npc-1503-7": {85: [[50, 40], [51, 40]]},
        "X-Npc-212252-S": {1: "Harvest Golem V000-A", 4: 60, 5: 60, 6: 1}, "X-Npc-212252-7": {85: [[52, 56], [53, 57]]},
        "X-Npc-1700-S": {1: "Classic Ogre", 4: 60, 5: 60, 6: 1}, "X-Npc-1700-7": {85: [[70, 70], [71, 70]]},
    }
    monkeypatch.setattr(CM.Q, "_meta", lambda a: rows)
    monkeypatch.setattr(CM.Q, "_row", lambda meta, k: meta.get(k))
    monkeypatch.setattr(CM.Q, "zone_map", lambda v: v)
    names = [c[7] for c in CM.parse(CM.build("x")[85])]
    assert "Harvest Golem V000-A" not in names and "Classic Ogre" in names and "Scarlet Warrior" in names


def test_a_camp_in_a_cave_under_the_ground_is_gone_round_only_from_inside():
    # 2026-12-12 in game, the owner at 28 in Hillsbrad, the way to Farmer Ray swinging north round "a level 31-32 camp":
    # the Ferocious Yetis, all 17 spawns 44-123 yards under the hill in their cave. "the quest was just straight
    # forwards, there's no reason to go in the cave"
    L, ns = boot()
    L.execute("MOCK.px, MOCK.py = 0.30, 0.50")
    tgt = lambda: L.table_from({"area": 400, "x": 70.0, "y": 50.0})
    at(L, ns, 28, "50,50,5,31,32,2,,Ferocious Yeti")                            # (e 2: underground)
    assert ns.PathVia(tgt()) is None                                            # straight over the hill
    at(L, ns, 28, "50,50,5,31,32,3,,Ferocious Yeti")                            # (3: an elite one underground)
    assert ns.PathVia(tgt()) is None
    assert ns.CampElite(400, "Ferocious Yeti") is True
    # inside (the cave itself): it's there
    at(L, ns, 28, "50,50,5,31,32,2,,Ferocious Yeti")
    L.execute("IsIndoors = function() return true end")
    assert ns.DangerVia(1441, 30, 50, 70, 50) is not None
    L.execute("IsIndoors = function() return false end")
    assert ns.DangerVia(1441, 30, 50, 70, 50) is None
    # the planner walks over it too
    from wowgold import camps as CM
    c = CM.parse("50,50,5,31,32,2,,Ferocious Yeti;20,20,3,31,32,1,,Elite Yeti")
    assert [x[8] for x in c] == [True, False] and [x[5] for x in c] == [False, True]
    assert len(CM.dangers(c, 28, "H", 1000, 1000)) == 1


def test_the_underground_mobs_are_read_from_the_terrain():
    # (tools/terrain.py underground: Classic's spawn heights against the game's ground) the Ferocious Yetis are in the
    # list, the Cave Yetis (7 of 17 on the surface by the cave's mouth) and the farmers out in the fields aren't
    from wowgold.underground_data import UNDERGROUND
    assert 2249 in UNDERGROUND and 2248 not in UNDERGROUND and 2266 not in UNDERGROUND
    assert 80 in UNDERGROUND                                                    # (Kobold Laborers, Northshire's mine)
