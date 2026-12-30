"""The leveling guide (release plan 8b, 2026-11-16: "it needs to function in the same way with an onscreen pointer to
the next step and guided questing"): steps built from the route, the current step from your quest log, the arrow."""
import math

from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import guide as G
from wowgold import questdb as QD


def _one_leg(monkeypatch):
    """The route as one leg of every quest it's given (the planner needs far more data than this fixture has)."""
    from wowgold import questdb as QDB
    monkeypatch.setattr(QDB, "route_legs", lambda quests, npcs, f: [{"zone": 400, "quests": sorted(quests)}])


def test_dungeon_quests_are_in_every_path_and_the_game_asks(monkeypatch):
    # 2026-11-16 they were left out (a level 30 sent to a level 22 Blackfathom Deeps quest across the continent); 2026-11-23,
    # the owner: "all three routes should ask if dungeon and groups quests are included": in the route, the game asks
    _one_leg(monkeypatch)
    quests = dict(DB["quests"])
    quests[200] = dict(DB["quests"][100], name="The Essence of Aku'Mai", lvl=25)
    zones = dict(DB["zones"])
    zones[719] = "Blackfathom Deeps"
    steps = G.build_steps(dict(DB, quests=quests, zones=zones), ("H",))
    for key in ("H", "H.all"):
        assert "a100" in steps[key].split()


def test_the_other_factions_home_quests_never_reach_you(monkeypatch):
    # 2026-11-16 in game: a Tauren was sent to Darnassus (In Search of Thaelrid: no faction in the data, giver "AH")
    _one_leg(monkeypatch)
    quests = dict(DB["quests"])
    quests[300] = dict(DB["quests"][103], name="In Search of Thaelrid", zone=17, start={"n": [50]}, finish={"n": [50]})
    npcs = dict(DB["npcs"])
    npcs[50] = {"name": "Dawnwatcher Shaedlass", "spawns": {1657: [(55.4, 25.0)]}}
    zones = dict(DB["zones"])
    zones[1657] = "Darnassus"
    steps = G.build_steps(dict(DB, quests=quests, npcs=npcs, zones=zones), ("H", "A"))
    assert "a300" not in steps["H"].split() and "a100" in steps["H"].split()   # its own quests stay
    assert "a300" in steps["A"].split()                                         # the Alliance's guide has it


def test_the_flight_masters_quests_are_worked_out_with_the_zones_real_sizes():
    # 2026-12-18: _fp_quests ran before set_zones, so a release built in a fresh process measured every zone at the
    # default size, and the route check (a build in the same process before it) at the real ones: the check judged
    # routes on another fpq than players got
    import inspect
    from wowgold import questdb as QDB
    src = inspect.getsource(QDB.build)
    assert src.index("set_zones(db)") < src.index("_fp_quests(")


def test_the_builder_gives_the_guide_zone_names():
    # the dungeon filter had no zone names on the real path (questdb.build), so it filtered nothing
    import inspect
    from wowgold import questdb as QDB
    src = inspect.getsource(QDB.build)
    assert '"zones": {z: zn[z]' in src.split("build_steps(db")[0]


SETUP = """
GetRealZoneText = function() return 'Thousand Needles' end
UnitLevel = function() return MOCK.lvl or 26 end
UnitClass = function() return 'Warrior', 'WARRIOR', 1 end
UnitRace = function() return 'Orc', 'Orc', 2 end
UnitFactionGroup = function() return 'Horde' end
MOCK.done, MOCK.log = {}, {}
C_QuestLog = {
  IsQuestFlaggedCompleted = function(id) return MOCK.done[id] or false end,
  GetLogIndexForQuestID = function(id) for i, e in ipairs(MOCK.log) do if e.id == id then return i end end end,
  GetNumQuestLogEntries = function() return #MOCK.log end,
  GetInfo = function(i) local e = MOCK.log[i]; return e and { questID = e.id, title = e.title, level = e.level, isHeader = false } end,
  IsComplete = function(id) for _, e in ipairs(MOCK.log) do if e.id == id then return e.complete end end return false end,
  GetQuestObjectives = function(id) for _, e in ipairs(MOCK.log) do if e.id == id then return e.objs end end return {} end,
}
-- you stand in Thousand Needles (map 1441) at 40, 45; the world is a plain 1000 x 1000 yard square per map
C_Map = C_Map or {}
C_Map.GetBestMapForUnit = function() return 1441 end
C_Map.GetPlayerMapPosition = function() return { GetXY = function() return MOCK.px or 0.40, MOCK.py or 0.45 end } end
C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end
CreateVector2D = function(x, y) return { x = x, y = y } end
GetPlayerFacing = function() return MOCK.facing or 0 end
"""


def asked(L, ns):
    """A character that's had its first questions (the path, dungeon and group quests: 2026-11-25), as these tests'
    characters are: the box shows the guide, not the questions"""
    L.globals().GoldfangDB.guideSetup = L.eval("{}")
    L.globals().GoldfangDB.guideSetup[ns.PlayerName()] = True
    L.globals().GoldfangDB.guideMoney = L.eval("{}")   # (and Mount money answered, off: 2026-11-25)
    L.globals().GoldfangDB.guideMoney[ns.PlayerName()] = False
    ns.GuideInvalidate()


def boot_with_steps(steps, quests=None, npcs=None):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=quests or DB["quests"], npcs=npcs or DB["npcs"])
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def boot():
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def settle(ns):
    """the guide's pass, a frame at a time in game (ns.GuideRedo, a flight learned, a giver back), run to its end"""
    while ns.GuideRefreshBusy():
        ns.GuidePassStep(math.inf)


def current(ns):
    s = ns.GuideSteps(3)
    return [(x.title, x.sub) for x in s.values()]


def test_the_guide_page_keeps_its_zones_while_the_list_is_worked_out_again():
    # 2026-12-24, the play review: a death (or a flight path learned, a stop done) has the steps worked out again a frame
    # at a time, and the page asked meanwhile had lost "The route" and the zone's steps
    L, ns = boot()
    page = lambda: [str(i.header or i.title) for i in ns.GuideItems().values()]
    before = page()
    assert any(t.startswith("The route") for t in before)
    ns.GuideRedo()
    assert ns.GuideRefreshBusy() and page() == before
    settle(ns)
    assert page() == before


def test_the_current_step_follows_your_quest_log():
    L, ns = boot()
    steps = current(ns)
    assert steps[0] == ("Accept Pacify the Centaur", "from Cliffwatcher Longhorn · Thousand Needles 45.7, 50.7")
    # (102 is a mage quest: skipped for a warrior)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
      objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }""")
    ns.GuideInvalidate()
    assert current(ns)[0] == ("Kill Galak Scout (Pacify the Centaur) · 3/12", "Galak Scout · Thousand Needles 34.0, 40.0")
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true")
    ns.GuideInvalidate()
    # (the follow-up is from the same NPC: one stop, hand-in first; 2026-11-25)
    assert current(ns)[0] == ("Hand in and accept at Cliffwatcher Longhorn",
                              "hand in Pacify the Centaur · accept Grimtotem Spying · Thousand Needles 45.7, 50.7")
    L.execute("MOCK.log = {}; MOCK.done[100] = true")
    ns.GuideInvalidate()
    assert current(ns)[0][0] == "Accept Grimtotem Spying"      # the follow-up, now that its prerequisite is done


def test_skipping_and_low_quests_and_a_bank_character():
    L, ns = boot()
    ns.GuideSkip()                                               # not Pacify the Centaur
    assert current(ns)[0][0] != "Accept Pacify the Centaur"
    ns.GuideResetSkips()
    assert current(ns)[0][0] == "Accept Pacify the Centaur"
    L.execute("MOCK.lvl = 40")                                   # 15 levels over it: grey, skipped
    ns.GuideInvalidate()
    assert all("Pacify" not in t for t, _ in current(ns))
    L.execute("MOCK.lvl = 26")
    ns.SetBank(ns.PlayerName(), True)
    ns.GuideInvalidate()
    assert current(ns) == [] and not ns.GuideOn()


def test_the_arrow_points_at_the_step_and_says_how_far():
    L, ns = boot()
    t = {"area": 400, "x": 40.0, "y": 35.0}                      # 10% north of you: 100 yards
    yards, turn = ns.ArrowBearing(L.table_from(t))[:2]
    assert round(yards) == 100 and abs(turn) < 1e-6              # straight ahead (you face north)
    L.execute("MOCK.facing = math.pi / 2")                       # facing west: it's to your right
    turn = ns.ArrowBearing(L.table_from(t))[1]
    assert math.isclose(turn, -math.pi / 2)
    r = ns.ArrowBearing(L.table_from({"area": 17, "x": 50.0, "y": 50.0}))   # another map on the same continent: a bearing
    assert r[0] is not None
    ns.GuideChanged()
    assert ns.ArrowShown()
    L.execute("GoldfangDB.settings.arrow = false")
    ns.GuideChanged()
    assert not ns.ArrowShown()


def test_a_low_quest_from_your_log_far_away_does_not_take_over_and_each_step_says_why():
    # 2026-11-16 in game: a level 30 was sent 10,000 yards to a level 22 quest still in the log
    L, ns = boot()
    L.execute("""MOCK.lvl = 26; MOCK.log = { { id = 103, title = 'Elsewhere', complete = true, objs = {} } }""")
    ns.GuideInvalidate()
    assert any(x.st.q == 103 for x in ns.GuideSteps(9).values())   # at your level: hand it in, whereever it is
    L.execute("MOCK.lvl = 40")
    ns.GuideInvalidate()
    assert all(x.st.q != 103 for x in ns.GuideSteps(9).values())   # level 30 under your 40, in another zone: not the guide's
    L.execute("MOCK.log = {}")
    L.execute("MOCK.lvl = 26")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.why == "here in Thousand Needles, on your route"
    L.execute("SlashCmdList.GOLDFANG('today')")
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    # (2026-11-25, the trimmed Today: the guide's step first, one row with "then ..." under it, the why on its hover;
    # 2026-11-29: after the gold row)
    guide = next(r for r in rows if r.get("guide"))
    assert rows[0].get("tiles") and guide.get("card") and rows.index(guide) <= 2   # (tiles, the goal's bar, then the step)
    assert "here in Thousand Needles" in guide["tip"] and str(guide.get("sub")).startswith("then ")


def test_today_without_the_companion_has_the_guide_too():
    # 2026-11-22: Today on its own (AddonOnly.lua) had no "Levelling guide" rows, though the guide works without it
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    L, ns = load_addon(None, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('today')")
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    heads = [r.get("header") for r in rows if r.get("header")]
    assert "Goldfang on its own" in heads
    assert any(r.get("title") == "Accept Pacify the Centaur" and r.get("guide") for r in rows)


def test_the_arrow_shows_the_frame_for_the_way_to_turn():
    # the 3D sheet (tools/make_arrow.py): frame k is turned k/64 of a circle to the left
    L, ns = boot()
    assert ns.ArrowFrame(0) == 0                              # straight ahead
    assert ns.ArrowFrame(math.pi / 2) == 16                   # a quarter turn left
    assert ns.ArrowFrame(-math.pi / 2) == 48                  # a quarter turn right
    assert ns.ArrowFrame(math.pi) == 32                       # behind you
    ns.GuideChanged()
    assert ns.ArrowShown()
    ns.ArrowUpdate()                                          # sets the sheet's frame and the big distance line


def test_the_route_is_followed_in_its_order():
    # 2026-11-16, the owner's choice was "value, with a travel margin" between zones; 2026-11-23 the route is one journey
    # (wowgold.journey), what's left here first; 2026-12-28 (the route review): the route's own next step, wherever you
    # are, since the route leaves work in a zone on purpose for when you're back at a higher level
    L, ns = boot_with_steps("z17 a103 t103 z400 a100 c100 t100")   # the route has the Barrens (103) first
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Elsewhere" and first.why == "next on your route, The Barrens"   # (you're in Thousand Needles)
    # the Barrens done: here
    L.execute("MOCK.done[103] = true")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Pacify the Centaur" and first.why == "here in Thousand Needles, on your route"
    # whatever another zone pays
    quests = dict(DB["quests"])
    quests[103] = dict(DB["quests"][103], money=9000, gv=9000)
    L2, ns2 = boot_with_steps("z400 a100 c100 t100 z17 a103 t103", quests)
    assert ns2.GuideSteps(3)[1].title == "Accept Pacify the Centaur"
    # /gf stay still keeps you where you pinned
    L.execute("MOCK.done[103] = nil")
    ns.GuideStay()
    assert ns.GuideSteps(3)[1].title == "Accept Pacify the Centaur"
    assert ns.GuideSteps(3)[1].why == "staying in Thousand Needles"


def test_the_route_is_joined_where_it_is_for_your_level():
    # 2026-12-28 (the route review): someone new to the route at 31, none of it done, starts at the quests of that level,
    # not at its start; and a quest missed long ago doesn't call you back. One following it from the start isn't moved on
    quests = {**DB["quests"], 700: _q("Missed", 27, 11, zone=17)}
    quests.update({710 + i: _q(f"Early {i}", 27, 10, zone=17) for i in range(14)})
    quests.update({740 + i: _q(f"Next {i}", 31, 10) for i in range(14)})
    steps = "z17 a700 t700 " + " ".join(f"a{q} t{q}" for q in range(710, 724)) + " z400 " + " ".join(f"a{q} t{q}" for q in range(740, 754))
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": steps})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 27; MOCK.px, MOCK.py = 0.9, 0.9")
    ns.GuideInvalidate()
    assert ns.GuideRoutePlace(27) == 1
    assert "The Barrens" in ns.GuideSteps(3)[1].why                       # (at its level: the route from its start)
    L.execute("MOCK.lvl = 31")
    ns.GuideInvalidate()
    assert ns.GuideRoutePlace(31) > 3
    assert ns.GuideSteps(3)[1].why == "here in Thousand Needles, on your route"
    L.execute("for q = 740, 753 do MOCK.done[q] = true end")              # (nothing else left: what's behind after all)
    ns.GuideInvalidate()
    assert "The Barrens" in ns.GuideSteps(3)[1].why


def test_a_later_visits_quests_wait_when_the_log_fills_up():
    # 2026-12-29 (the route review): 25 quests of the second Riverglades visit taken on the first, the log at 40 and the
    # next zone's quests not taken at all
    npcs = {**DB["npcs"], 34: {"name": "West Giver", "min": 25, "max": 25, "zone": 400, "f": "H", "spawns": {400: [(5.0, 50.0)]}}}
    quests = {**DB["quests"], 510: _q("This Visit", 26, 10), 511: _q("Out There", 26, 11, zone=17), 512: _q("Next Visit", 26, 34)}
    db = dict(DB, npcs=npcs, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a510 t510 z17 a511 t511 z400 a512 t512"})
    for free, want in ((6, "Accept Next Visit"), (5, "Accept This Visit")):   # (room: taken beside its giver; else the route's next)
        L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
        L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.px, MOCK.py = 0.06, 0.50")
        L.execute(f"MOCK.log = {{}} for i = 1, {ns.QuestLogMax() - free} do "
                  "MOCK.log[i] = { id = 5000 + i, title = 'Q' .. i, complete = false, objs = {} } end")
        ns.GuideInvalidate()
        assert ns.GuideSteps(3)[1].title == want


def test_the_leftovers_of_a_visit_elsewhere_get_no_trip_of_their_own():
    # 2026-12-29 (the route review): a player who came to the new routes in the middle went to eight zones in three hours,
    # each for the one or two quests of a visit that weren't done yet
    quests = {**DB["quests"], **{710 + i: _q(f"Early {i}", 27, 10, zone=17) for i in range(8)}}
    steps = "z17 " + " ".join(f"a{q} t{q}" for q in range(710, 718)) + " z400 a100 c100 t100"
    L, ns = boot_with_steps(steps, quests)
    assert "The Barrens" in ns.GuideSteps(3)[1].why                       # (all of it to do: the route's order)
    L.execute("for q = 710, 713 do MOCK.done[q] = true end")
    ns.GuideInvalidate()
    assert "The Barrens" in ns.GuideSteps(3)[1].why                       # (half of it: still worth the trip)
    L.execute("for q = 714, 716 do MOCK.done[q] = true end")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].why == "here in Thousand Needles, on your route"
    L.execute("MOCK.done[100] = true")                                    # (nothing else: then the leftovers after all)
    ns.GuideInvalidate()
    assert "The Barrens" in ns.GuideSteps(3)[1].why
    L.execute("MOCK.done[100] = nil MOCK.log = { { id = 717, title = 'Early 7', complete = true, objs = {} } }")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].st.q == 717                                # (a hand-in that's ready isn't left)


# ---------------------------------------------------------------- 2026-11-17 audit of the built route ("are you sure the
# quests link together ... groups accepted and completed together in a loop back to hand in and pick up more?")

def _q(name, lvl, giver, obj=None, finish=None, **kw):
    return dict({"name": name, "lvl": lvl, "req": max(1, lvl - 2), "zone": 400, "start": {"n": [giver]} if giver else {},
                 "finish": {"n": [finish or giver or 10]}, "obj": obj or {}, "pre": None, "pre1": None}, **kw)


def test_repeatables_and_quests_you_cant_take_for_ages_stay_out(monkeypatch):
    _one_leg(monkeypatch)
    quests = {**DB["quests"], 400: _q("New Kodo - Teal", 1, 10, req=60), 401: _q("Bounty", 25, 10, repeat=True),
                                   402: _q("Camping 101", 6, 10, zone=-666), 403: _q("Mining Lore", 6, 10, zone=-121)}
    steps = G.build_steps(dict(DB, quests=quests), ("H",))["H"].split()
    assert "a100" in steps and not {"a400", "a401", "a403"} & set(steps)   # (a profession's own category: out)
    # Forever's own quests (2026-11-23: the Lost Journal by the Den was never picked up; the owner, on Camping 101: "Only
    # for my professions": the game offers it only with the skill) are filed under the zone of the giver beside them
    assert "a402" in steps


def test_each_race_starts_in_its_own_starting_zone(monkeypatch):
    # the route started every Horde race in Durotar then Tirisfal, with no Mulgore at all
    _one_leg(monkeypatch)
    quests = {**DB["quests"], 500: _q("The Hunt Begins", 2, 60, zone=215), 501: _q("Cutting Teeth", 2, 61, zone=14)}
    npcs = {**DB["npcs"], 60: {"name": "Grull Hawkwind", "spawns": {215: [(44.0, 76.0)]}},
                               61: {"name": "Gornek", "spawns": {14: [(42.0, 68.0)]}}}
    zones = {**DB["zones"], 215: "Mulgore", 14: "Durotar"}
    steps = G.build_steps(dict(DB, quests=quests, npcs=npcs, zones=zones), ("H",))["H"]
    assert "z215 r32 a500" in steps and "z14 r130 a501" in steps   # Tauren; Orc and Troll
    assert steps.split().count("a500") == 1                     # not in the shared route too


def _boot_race(race, steps):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP.replace("'Orc', 'Orc', 2", race))
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_the_game_gives_a_starting_zone_only_to_its_races():
    steps = "z400 r32 a100 c100 t100 z17 a103 t103"            # Thousand Needles marked as a Tauren starting zone
    _, orc = _boot_race("'Orc', 'Orc', 2", steps)
    assert orc.GuideSteps(3)[1].title == "Accept Elsewhere"     # not an Orc's
    _, tauren = _boot_race("'Tauren', 'Tauren', 6", steps)
    first = tauren.GuideSteps(3)[1]
    assert first.title == "Accept Pacify the Centaur" and first.why.startswith("your starting zone")


def test_your_starting_zone_is_finished_first_when_a_class_quest_took_you_out_of_it():
    # 2026-11-25, the play-through: a Troll shaman's Call of Fire ends at the Crossroads at 11, with Durotar's last
    # quests still to do; "here in The Barrens" kept him there for the zone's 150 steps, the route's Silverpine first
    # passed over (to 25: 17.6 h, an Orc 15.6)
    quests = {**DB["quests"], 510: _q("Start Here", 10, 10), 511: _q("Out There", 11, 11, zone=17)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 r32 a510 t510 z17 a511 t511"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP.replace("'Orc', 'Orc', 2", "'Tauren', 'Tauren', 6"))
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.lvl = 11; C_Map.GetBestMapForUnit = function() return 1413 end; MOCK.px, MOCK.py = 0.515, 0.309")
    ns.GuideInvalidate()
    # (Out There's giver is where you stand: taken before you head back, 2026-11-27's TAKE_HERE; then the starting zone)
    shown = ns.GuideSteps(3)
    assert shown[1].title == "Accept Out There" and shown[1].why == "right here: take it before you head out"
    assert shown[2].title == "Accept Start Here"
    L.execute("MOCK.lvl = 11; MOCK.px, MOCK.py = 0.30, 0.60")   # (away from its giver: the starting zone first)
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Start Here" and first.why.startswith("your starting zone")
    L.execute("MOCK.lvl = 12; MOCK.done[510] = true")   # (done with it: the route's next)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Accept Out There"


def test_the_routes_next_step_stays_first_over_a_border():
    # 2026-12-08 in game, the owner: a step over the line into the Barrens to hand in Protect Kaya, and the guide went
    # to Heart of Isha Awak 3,400 yards off over Stonetalon's Resonite Crystals 1,100 yards off: "my next quest should be
    # decided by where I am in the world not where I am in the zone". The route's next step now, whatever map you're on
    quests = {**DB["quests"], 610: _q("Stay Here", 20, 10), 611: _q("Over There", 20, 11, zone=17)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a610 t610 z17 a611 t611"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.lvl = 20; MOCK.yards = { [400] = 300, [17] = 3400 }")
    ns.ArrowBearing = L.eval("function(w) return w and MOCK.yards[w.area] end")
    ns.GuideInvalidate()
    assert ns.GuideSteps(2)[1].title == "Accept Stay Here"                # (in its zone, working on it)
    # over the border, its giver 1,100 yards behind you, the Barrens' 3,400 ahead: still the zone you were on
    L.execute("C_Map.GetBestMapForUnit = function() return 1413 end; MOCK.yards = { [400] = 1100, [17] = 3400 }")
    ns.GuideInvalidate()
    first = ns.GuideSteps(2)[1]
    assert first.title == "Accept Stay Here" and first.why.startswith("next on your route")


def test_the_routes_own_crossing_is_made_when_it_comes():
    # 2026-12-13 a zone over the sea with a quest or two open waited while the route had more on your side; 2026-12-28 (the
    # route review): a route planned with its crossings in it is followed as it is, quicker for both sides (0.7 and 3.8 h)
    thin = {700: _q("Over the Sea", 25, 10)}
    here = {q: _q(f"This Side {q}", 25, 11, zone=17) for q in range(701, 709)}
    quests = {**DB["quests"], **thin, **here}
    steps = "z400 a700 t700 z17 " + " ".join(f"a{q} t{q}" for q in sorted(here))
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413, 14: 1411}, zones={**DB["zones"], 14: "Durotar"},
              steps={"H": steps})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    # you stand in Durotar; Thousand Needles is over the sea (another continent), the Barrens on yours
    L.execute("C_Map.GetBestMapForUnit = function() return 1411 end; MOCK.sea = 1441; "
              "C_Map.GetWorldPosFromMapPos = function(map, v) return map == MOCK.sea and 2 or 1, "
              "{ x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end")
    ns.WorldReset()
    ns.GuideInvalidate()
    assert ns.GuideSteps(2)[1].title == "Accept Over the Sea"


def test_a_zone_over_the_sea_youve_outgrown_waits_too():
    # 2026-12-23, the advice review: an undead of 14 in Orgrimmar who starts the guide there was sent by zeppelin to
    # Tirisfal's quests of 8 to 12, never begun, with 22 open in the Barrens next door
    def first(lvl, log=""):
        behind = {q: _q(f"Behind {q}", lvl, 10) for q in range(700, 704)}
        here = {q: _q(f"This Side {q}", 25, 11, zone=17) for q in range(711, 720)}
        steps = ("z400 " + " ".join(f"a{q} t{q}" for q in behind) + " z17 " + " ".join(f"a{q} t{q}" for q in here))
        db = dict(DB, quests={**DB["quests"], **behind, **here}, maps={400: 1441, 17: 1413, 14: 1411},
                  zones={**DB["zones"], 14: "Durotar"}, steps={"H": steps})
        L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
        L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
        asked(L, ns)
        L.execute("MOCK.fire('PLAYER_LOGIN')")
        L.execute("MOCK.lvl = 25; C_Map.GetBestMapForUnit = function() return 1411 end; "
                  "C_Map.GetWorldPosFromMapPos = function(map, v) return map == 1441 and 2 or 1, "
                  "{ x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end; " + log)
        ns.WorldReset()
        ns.GuideInvalidate()
        return ns.GuideSteps(2)[1].why
    assert first(21) == "next on your route, The Barrens"                       # (well under you: where the route is for 25)
    assert first(23) == "next on your route, Thousand Needles"                 # (still for you: the route's order)
    assert first(21, "MOCK.log = { { id = 700, title = 'Behind 700', complete = true, objs = {} } }").endswith("Thousand Needles")


# ---------------------------------------------------------------- 2026-11-17, the whole route: overlapping objectives
# merged into one step (the owner asked), camps, givers where you quest, chains

def test_the_game_shows_objectives_in_one_spot_as_one_step():
    quests = {**DB["quests"], 106: _q("Scout Badges", 25, 10, obj={"n": [20]})}
    L, ns = boot_with_steps("z400 a100 a106 c100+106 t100 t106", quests)
    L.execute("""MOCK.log = {
      { id = 100, title = 'Pacify the Centaur', complete = false, objs = { { text = 'Galak Scout slain: 3/12', finished = false } } },
      { id = 106, title = 'Scout Badges', complete = false, objs = { { text = 'Galak Badge: 1/8', finished = false } } } }""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Kill Galak Scout · 3/12, Galak Badge · 1/8"
    assert first.sub.startswith("Pacify the Centaur, Scout Badges · Thousand Needles")
    assert list(first.quests.values()) == [100, 106]
    # one of them done: the other alone (out at the scouts, away from the hand-in: test_a_hand_in_ready_near_you_comes_first)
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true; MOCK.px, MOCK.py = 0.33, 0.39")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Galak Badge · 1/8"


def test_a_quest_far_above_your_level_waits_whatever_it_lets_you_take_it_at():
    # world PvP and event quests at 60 you can take at 1 sent a level 13 to Silithus
    quests = {**DB["quests"], 122: dict(_q("Scouring the Desert", 60, 10), req=1)}
    L, ns = boot_with_steps("z400 a122 a100 c100 t100", quests)
    assert ns.GuideSteps(3)[1].title == "Accept Pacify the Centaur"


def test_a_map_shared_with_a_dungeon_entrance_is_still_the_zone_you_are_in():
    # the Barrens' UI map is also Razorfen Kraul's (area 1717): a level 13 at the Crossroads was sent to Thunder Bluff
    db = dict(DB, maps={1717: 1441, 400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 z17 a103 t103"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Pacify the Centaur" and first.why.startswith("here in Thousand Needles")


# ---------------------------------------------------------------- 2026-11-17, the owner: "work class quests into the route"

def _cq(name, lvl, giver, cls=1, **kw):
    return _q(name, lvl, giver, cls=cls, req=lvl, **kw)


_CLS_NPCS = {**DB["npcs"], 12: {"name": "Ruga", "spawns": {17: [(40.0, 60.0)]}},
             22: {"name": "Lake Creature", "spawns": {17: [(30.0, 70.0)]}},
             23: {"name": "Aku'mai", "spawns": {719: [(50.0, 50.0)]}},
             24: {"name": "Twilight Acolyte", "zone": 719, "spawns": {}}}   # (a dungeon's mobs: no spawns, only their zone)


def test_class_quests_leave_the_gold_route_for_a_chain_of_their_own(monkeypatch):
    _one_leg(monkeypatch)
    quests = {**DB["quests"], 600: _cq("Veteran Uzzek", 10, 10, next=601), 601: _cq("Path of Defense", 10, 12, obj={"n": [22]}),
              602: _cq("Deep Trouble", 12, 12, obj={"n": [23]}), 603: _cq("After the Deep", 12, 12, pre1=[602]),
              604: _cq("<NYI> Old Robe", 12, 12), 605: _cq("Soran'ruk", 12, 12, obj={"n": [24]})}
    zones = {**DB["zones"], 719: "Blackfathom Deeps"}
    steps = G.build_steps(dict(DB, quests=quests, npcs=_CLS_NPCS, zones=zones), ("H",))["H"]
    assert "k1 a600 t600 a601 c601 t601" in steps                   # its own leg, in chain order
    assert "k128 a102 t102" in steps                                # the mage's
    assert not {"a602", "a603", "a604", "a605"} & set(steps.split())   # a dungeon's, what follows it, unfinished ones
    route = steps.split(" k")[0]
    assert "a100" in route and "a600" not in route and "a102" not in route


def test_the_same_class_quest_from_several_trainers_is_one_step():
    quests = {610: _cq("Call of Fire", 10, 10, cls=64, next=612, excl=[611]), 611: _cq("Call of Fire", 10, 12, cls=64, next=612, excl=[610]),
              612: _cq("Call of Fire", 11, 12, cls=64, obj={"n": [22]})}
    legs = G.class_legs(quests, _CLS_NPCS, {}, {}, DB["zones"])
    assert legs[0]["steps"] == ["a610|611", "t610|611", "a612", "c612", "t612"]


def test_two_class_chains_that_rule_each_other_out_start_as_one_step():
    # the Undead warrior's Dillinger and everyone else's Uzzek: you're on one or the other
    quests = {620: _cq("Veteran Uzzek", 10, 10, next=621), 621: _cq("Path of Defense", 10, 12, excl=[631]),
              630: _cq("Speak with Dillinger", 10, 12, next=631), 631: _cq("Ulag the Cleaver", 10, 12, excl=[621])}
    steps = G.class_legs(quests, _CLS_NPCS, {}, {}, DB["zones"])[0]["steps"]
    assert steps[0] == "a620|630" and "a621" in steps and "a631" in steps


def _cls_boot(steps, extra, lvl=26):
    L, ns = boot_with_steps(steps, {**DB["quests"], **extra})
    L.execute(f"MOCK.lvl = {lvl}")
    ns.SetClassFirst(False, True)   # (class quests first off: the route's own order. On by default since 2026-12-16)
    ns.GuideInvalidate()
    return L, ns


def test_your_class_quest_comes_first_and_other_classes_are_not_yours():
    L, ns = _cls_boot("z400 a100 c100 t100 z400 k1 a600 t600 z400 k128 a102 t102", {600: _cq("The Islander", 25, 10)})
    shown = list(ns.GuideSteps(3).values())
    assert shown[0].title == "Accept The Islander" and shown[0].why == "your class quest"
    assert shown[1].title == "Accept Pacify the Centaur" and shown[1].why.startswith("here in Thousand Needles")
    assert all(s.st.q != 102 for s in shown)                          # the mage's


def test_a_first_class_quest_a_few_levels_up_is_offered_at_level_1():
    # 2026-11-22 in game: a level 1 warlock walked past Ruzan's Vile Familiars (level 4, from level 1: the Imp)
    extra = {670: dict(_cq("Vile Familiars", 4, 10), req=1)}
    L, ns = _cls_boot("z400 a100 c100 t100 z400 k1 a670 c670 t670", extra, lvl=1)
    assert ns.GuideSteps(3)[1].st.q == 670
    L.execute("MOCK.lvl = 12"); ns.GuideInvalidate()
    extra2 = {671: dict(_cq("Further Studies", 15, 10), req=12)}
    L, ns = _cls_boot("z400 a100 c100 t100 z400 k1 a671 t671", extra2, lvl=12)
    assert all(x.st.q != 671 for x in ns.GuideSteps(3).values())   # from 10 on: two over at most, as before


def test_objectives_right_beside_you_come_before_a_step_far_off():
    # 2026-11-22 in game, the owner: "why doesn't it combo these quests? I'm next to a quest object on the way to the
    # quest you have me do" (an Abandoned Training Weapon at your feet, the first step a class quest 371 yards off)
    extra = {680: _cq("Far Class Quest", 26, 11)}                  # Thork, in the Barrens
    L, ns = _cls_boot("z400 a100 c100 t100 z400 k1 a680 t680", extra)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
                                objs = { { text = 'Galak Scout slain: 0/12', finished = false } } } }
                 MOCK.px, MOCK.py = 0.330, 0.390""")                  # standing among the scouts
    ns.GuideInvalidate()
    shown = list(ns.GuideSteps(3).values())
    assert shown[0].st.q == 100
    assert any(x.st.q == 680 for x in shown)                       # the class quest is still in the next three
    # 2026-11-25: a class quest on another map no longer goes ahead of the zone (it was first wherever you stood): it's
    # after this zone's steps, as the route doesn't pass Thork
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90"); ns.GuideInvalidate()
    shown = list(ns.GuideSteps(3).values())
    assert shown[0].st.q == 100 and [x.st.q for x in shown].index(680) > 0


def test_the_guide_keeps_up_with_your_log_and_where_you_walk_in_the_open_window_too():
    # 2026-11-22 in game: three Training Weapons looted, the window (the Next box opened out) still said 2/6
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      MOCK.t = 100; GetTime = function() return MOCK.t end
      MOCK.redraws = 0; local plan = ns.RefreshPlan
      ns.RefreshPlan = function(...) MOCK.redraws = MOCK.redraws + 1; return plan(...) end
      MOCK.changes = 0; local changed = ns.GuideChanged
      ns.GuideChanged = function(...) MOCK.changes = MOCK.changes + 1; return changed(...) end
      -- (a pass's redraw in three frames since 2026-12-11, its first the box's dear parts: ns.TrackerPrep)
      local prep = ns.TrackerPrep
      if prep then ns.TrackerPrep = function(...) MOCK.changes = MOCK.changes + 1; return prep(...) end end""")
    for i in range(40):                                                # (the login's pass done and drawn first)
        ns.GuideTick(101 + i * 0.05)
    ns.ShowDetails("today")                                            # (Details open: Today shows the guide's step)
    L.execute("MOCK.redraws = 0")
    ns.GuideChanged()
    assert L.eval("MOCK.redraws") == 1                                 # the open window is redrawn with the guide
    # the log updating every half second still gets the step worked out a second after the first update
    for t in (120, 120.5, 120.9):
        L.execute(f"MOCK.t = {t}; MOCK.fire('QUEST_LOG_UPDATE')")
    before = L.eval("MOCK.changes")
    ns.GuideTick(121.05)
    # (a count moved and nothing else: the steps' words made again and drawn, no pass; 2026-12-13, the owner: a pass
    # "should be fairly rare, only if something goes off plan or changes it")
    assert not ns.GuideRefreshBusy() and len(ns.GuideSteps(1)) == 1
    redraws = L.eval("MOCK.redraws")
    ns.GuideTick(121.07); ns.GuideTick(121.09)   # (its redraw in stages, as a pass's)
    assert L.eval("MOCK.changes") == before + 1 and not ns.GuideRefreshBusy()
    ns.GuideTick(121.11)                                                # (the window: the redraw's last frame)
    assert L.eval("MOCK.redraws") > redraws                             # the open window too
    # an objective done: a pass, a frame at a time
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
      objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }; MOCK.t = 122; MOCK.fire('QUEST_ACCEPTED')""")
    for t in (123.05, 123.07, 123.09, 123.11, 123.13, 123.15):
        ns.GuideTick(t)
    L.execute("MOCK.log[1].objs[1].text = 'Galak Scout slain: 4/12'; MOCK.t = 124; MOCK.fire('QUEST_LOG_UPDATE')")
    ns.GuideTick(125.05)
    assert not ns.GuideRefreshBusy()                                    # (a count: no pass)
    for t in (125.07, 125.09, 125.11):
        ns.GuideTick(t)
    L.execute("MOCK.log[1].objs[1].finished = true; MOCK.log[1].objs[1].text = 'Galak Scout slain: 12/12'; "
              "MOCK.log[1].complete = true; MOCK.t = 126; MOCK.fire('QUEST_LOG_UPDATE')")
    ns.GuideTick(127.05)
    assert ns.GuideRefreshBusy()                                        # (done: a pass)
    for t in (127.07, 127.09, 127.11, 127.13, 127.15):
        ns.GuideTick(t)
    # walking: worked out again once you're 60 yards on (checked every 3 seconds)
    ns.GuideTick(130); n = L.eval("MOCK.changes")
    L.execute("MOCK.px = (MOCK.px or 0.40) + 0.001"); ns.GuideTick(134)
    assert L.eval("MOCK.changes") == n                                  # a step or two: no
    L.execute("MOCK.px = MOCK.px + 0.2"); ns.GuideTick(138); ns.GuideTick(138.02); ns.GuideTick(138.04)
    assert L.eval("MOCK.changes") == n + 1


def test_auto_accept_takes_only_the_guides_quests_while_it_is_on():
    # 2026-11-22, the owner: "with auto accept on it auto accepts it even though it's not part of the guide, I think it
    # should only pick up quests that are part of the guide"
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("""MOCK.did = {}; GoldfangDB.settings.autoAccept = true
      IsShiftKeyDown = function() return false end
      AcceptQuest = function() table.insert(MOCK.did, 'accept') end
      MOCK.qid = 103; GetQuestID = function() return MOCK.qid end
      C_GossipInfo = { GetAvailableQuests = function() return { { questID = 103 }, { questID = 100 } } end,
        SelectAvailableQuest = function(id) table.insert(MOCK.did, 'gossip ' .. id) end }
      GetNumAvailableQuests = function() return 2 end
      GetAvailableQuestInfo = function() return false, 0, false end
      GetAvailableTitle = function(i) return i == 1 and 'Elsewhere' or 'Pacify the Centaur' end
      SelectAvailableQuest = function(i) table.insert(MOCK.did, 'greeting ' .. i) end""")
    assert ns.GuideOn()
    for e in ("GOSSIP_SHOW", "QUEST_GREETING", "QUEST_DETAIL"):
        ns.AutoAcceptEvent(e)
    L.execute("MOCK.qid = 100")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    # Elsewhere (103) isn't the guide's: passed over in both lists, and its page waits for your Accept
    assert list(L.eval("MOCK.did").values()) == ["gossip 100", "greeting 2", "accept"]
    L.execute("GoldfangDB.settings.guide = false; MOCK.qid = 103; MOCK.did = {}")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert list(L.eval("MOCK.did").values()) == []                 # a page you clicked in the list: yours to accept
    ns.AutoVisitEnd()                                               # walk away; the next NPC opens its one quest
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert list(L.eval("MOCK.did").values()) == ["accept"]          # no guide: any quest


def test_the_nearest_trainer_gives_a_quest_many_do_and_one_is_enough():
    extra = {610: _cq("Call of Fire", 25, 11, next=612), 611: _cq("Call of Fire", 25, 10, next=612),
             612: _cq("Call of Fire", 25, 11, obj={"n": [20]})}
    L, ns = _cls_boot("z400 k1 a610|611 t610|611 a612 c612 t612", extra)
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Call of Fire (part 1)" and first.st.q == 611          # here, not in the Barrens
    L.execute("MOCK.done[611] = true")
    ns.GuideInvalidate()
    shown = list(ns.GuideSteps(3).values())
    assert shown[0].st.q == 612 and all(s.st.q != 610 for s in shown)         # the other trainer's is done with


def test_a_class_chain_is_offered_below_your_level_but_not_far_above_it():
    extra = {640: _cq("Speak with Ruga", 10, 10, next=641), 641: _cq("Trial", 10, 12, obj={"n": [22]}),
             650: dict(_cq("Brutal Armor", 29, 10), req=20), 660: _cq("Simple Note", 10, 10)}
    L, ns = _cls_boot("z400 k1 a640 t640 a641 c641 t641 z400 k1 a650 t650 z400 k1 a660 t660", extra)
    qs = [s.st.q for s in ns.GuideSteps(5).values()]
    assert 640 in qs                  # level 10 at 26: it leads to your abilities
    assert 650 not in qs              # level 29 at 26: you can take it, but it's well over you
    assert 660 not in qs              # a lone level 10 note at 26: grey


def test_class_objectives_elsewhere_come_after_the_zone_you_are_in():
    L, ns = _cls_boot("z400 a100 c100 t100 z17 k1 a670 c670 t670", {670: _cq("Trial", 25, 12, obj={"n": [22]})})
    L.execute("MOCK.log = { { id = 670, title = 'Trial', complete = false, objs = { { text = 'Lake Creature slain: 0/6', finished = false } } } }")
    ns.GuideInvalidate()
    shown = list(ns.GuideSteps(4).values())
    assert shown[0].title == "Accept Pacify the Centaur"
    assert any(s.st.q == 670 and s.why == "then your class quest" for s in shown[1:])


def test_class_quests_first_go_ahead_of_the_route_and_a_planned_run_then_back_to_the_route():
    # 2026-12-03, the owner: Ragefire Chasm without Defensive Stance yet, "wanted to tank so I did my warrior quests
    # first": "can we have the option to set them as priority like we do with dungeon quests?"
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}), 680: _cq("Far Class Quest", 26, 11),
              681: dict(_cq("Later Class Quest", 30, 11), req=20), 682: _cq("Old Class Quest", 12, 11), 690: _cq("Mage Thing", 26, 11, cls=128)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413},
              steps={"H": "z400 a100 c100 t100 z400 k1 a682 t682 a680 t680 a681 t681 z400 k128 a690 t690"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26; MOCK.done[682] = true")
    ns.qdb.classKey = None   # (every class quest a key one, as the data had it before 2026-12-16: ns.ClassKey)
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")                       # (Thork, in the Barrens: not right here)
    ns.SetClassFirst(False, True)   # (class quests first off: the route's own order. On by default since 2026-12-16)
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                          # the route first, as before
    ns.DungeonCommand("wc")
    assert ns.GuideSteps(1)[1].why.startswith("your Wailing Caverns run")
    ns.ClassCommand("")
    assert ns.ClassFirst()
    first = ns.GuideSteps(1)[1]
    assert first.st.q == 680 and first.why == "your class quests first"
    # Details > Class quests: yours in the route's order, where you are with each; the mage's isn't yours
    items = [dict(i) for i in ns.ClassQuestItems().values()]
    assert items[1]["title"] == "Class quests first: on" and items[1]["pill"] == "on"
    rows = {i["title"]: i.get("pill") for i in items[2:]}
    assert list(rows) == ["Old Class Quest", "Far Class Quest", "Later Class Quest"]
    assert rows == {"Old Class Quest": "done", "Far Class Quest": "now", "Later Class Quest": "at 28"}
    assert "1 of 3" not in items[0]["note"] and items[0]["note"].startswith("2 of 3 still to do")
    # done with it: the run first again, the mode still on and waiting for the next (2026-12-16, the guide review's
    # stage 2: it went off for good at a level with none open)
    L.execute("MOCK.done[680] = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].why.startswith("your Wailing Caverns run")
    assert ns.ClassFirst()
    assert any("none open now, the next at level 28" in m for m in L.eval("MOCK.chat").values())
    items = [dict(i) for i in ns.ClassQuestItems().values()]
    assert items[1]["title"] == "Class quests first: on, the next at level 28" and items[1]["pill"] == "waiting"
    # the plan says so, and the Next box's plan row: waiting, not forgotten (the guide review's stage 4)
    modes = [dict(m) for m in ns.GuidePlan().modes.values()]
    cls = next(m for m in modes if m["kind"] == "class")
    assert cls["state"] == "waiting" and cls["why"] == "none open now, the next at level 28"
    assert next(m for m in modes if m["kind"] == "dungeon")["state"] == "leading"
    # (the page reads the plan's word, not a rule of its own: the guide review's stage 4, 2026-12-17)
    L.execute("local ns = ...; ns.realPlan = ns.GuidePlan; ns.GuidePlan = function() return { modes = { { kind = 'class', state = 'leading' } } } end", ns)
    assert dict(ns.ClassQuestItems()[2])["title"] == "Class quests first: on"
    L.execute("local ns = ...; ns.GuidePlan = function() return { modes = { { kind = 'class', state = 'waiting', next = 31 } } } end", ns)
    assert dict(ns.ClassQuestItems()[2])["title"] == "Class quests first: on, the next at level 31"
    L.execute("local ns = ...; ns.GuidePlan = ns.realPlan", ns)
    L.execute("MOCK.done[160] = true")                              # (the run done: its plan ends, the class one waits)
    ns.GuideInvalidate()
    ns.GuideSteps(1)
    from tests.test_next_box import rows, plain
    asked(L, ns)                                                     # (the guide's questions answered: they come first on the box)
    assert any(plain(r.text or r.title or "").startswith("Waiting: Class quests first · none open now, the next at level 28")
               for r in rows(L, ns)), [plain(r.text or r.title or "") for r in rows(L, ns)]
    # none left at all: off on its own
    L.execute("MOCK.done[681] = true")
    ns.GuideInvalidate()
    ns.GuideSteps(1)
    assert not ns.ClassFirst()
    assert any("done all your class quests" in m for m in L.eval("MOCK.chat").values())
    ns.DungeonCommand("stop")
    ns.ClassCommand("on"); ns.ClassCommand("stop")
    assert not ns.ClassFirst()


def test_class_quests_first_is_on_for_a_new_character_and_quiet_until_you_choose_it():
    # 2026-12-16, the owner: "class quests can be a toggle, but I expect most players will want it on by default"; on
    # by default, its notes in the chat and its waiting row only for a player who turned it on themselves
    quests = {**DB["quests"], 680: _cq("Far Class Quest", 26, 11), 681: dict(_cq("Later Class Quest", 30, 11), req=28)}
    L, ns = boot_with_steps("z400 a100 c100 t100 z400 k1 a680 t680 a681 t681", quests)
    ns.qdb.classKey = L.eval("{[680] = 1, [681] = 1}")   # (both key ones: the data's classKey)
    L.execute("MOCK.lvl = 26; MOCK.px, MOCK.py = 0.90, 0.90")
    ns.GuideInvalidate()
    assert ns.ClassFirst() and not ns.ClassFirstChosen()
    first = ns.GuideSteps(1)[1]
    assert first.st.q == 680 and first.why == "your class quests first"
    # none open now: the route meanwhile, said nowhere
    L.execute("MOCK.done[680] = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100 and ns.ClassFirst()
    assert not any("Class quests first" in m for m in L.eval("MOCK.chat").values())
    from tests.test_next_box import rows, plain
    asked(L, ns)
    assert not any(plain(r.text or r.title or "").startswith("Waiting: Class quests") for r in rows(L, ns))
    # turned off, it stays off; turned on, it's yours
    ns.SetClassFirst(False, True)
    assert not ns.ClassFirst()                                      # (kept as false: nil is the default's on)
    ns.ClassCommand("on")
    assert ns.ClassFirst() and ns.ClassFirstChosen()


def test_class_quests_first_puts_the_key_ones_first_and_leaves_the_rest_to_the_route():
    # 2026-12-16: the ones that teach you a tool first (the data's classKey); an armor quest across the world in the
    # route's order (the play-through: every class quest first, 2 to 7 h slower to 60 for some classes)
    quests = {**DB["quests"], 680: _cq("Far Class Quest", 26, 11), 690: _cq("Armor Errand", 26, 11)}
    L, ns = boot_with_steps("z400 a100 c100 t100 z400 k1 a690 t690 a680 t680", quests)
    L.execute("MOCK.lvl = 26; MOCK.px, MOCK.py = 0.90, 0.90; ns_key = {[680] = 1}")
    ns.qdb.classKey = L.eval("ns_key")
    ns.GuideInvalidate()
    assert ns.ClassFirst() and ns.ClassKey(680) and not ns.ClassKey(690)
    first = ns.GuideSteps(1)[1]
    assert first.st.q == 680 and first.why == "your class quests first"
    assert first.rule == "classFirst" and first.tier == 3                 # (your plan's tier: GuideOrder.lua's GS.TIER)
    # the list says which: the key one counts for "the next at level N", the armor quest doesn't
    got = {x.q: x.key for x in ns.GuideClassQuests().values()}
    assert got == {690: False, 680: True}
    L.execute("MOCK.done[680] = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100 and ns.ClassNext(26) is None   # (the route first: the armor quest in its turn)


def test_a_breadcrumb_you_went_past_is_done():
    L, ns = _cls_boot("z400 a680 t680 a100 c100 t100", {680: _q("Speak with Longhorn", 25, 10, next=100)})
    assert ns.GuideSteps(3)[1].st.q == 680
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    ns.GuideInvalidate()
    assert all(s.st.q != 680 for s in ns.GuideSteps(3).values())


# ---------------------------------------------------------------- 2026-11-17: guide parity, the quick wins

def test_the_skyborne_start_on_zephras_isle(monkeypatch):
    # Forever's new race had no starting zone in the guide (its quests, for Skyborne only, weren't even in the data)
    _one_leg(monkeypatch)
    quests = {**DB["quests"], 700: _q("Coming of Age", 1, 70, zone=16593, races=1 << 33)}
    npcs = {**DB["npcs"], 70: {"name": "Ailee Farheart", "f": "AH", "spawns": {16593: [(50.0, 50.0)]}}}
    zones = {**DB["zones"], 16593: "Zephras Isle"}
    steps = G.build_steps(dict(DB, quests=quests, npcs=npcs, zones=zones), ("H",))["H"]
    assert f"z16593 r{1 << 33} a700" in steps


def test_only_your_race_and_class_steps_are_kept_and_the_rest_still_known():
    # 2026-12-03 memory pass (the owner: "yes go ahead"): another race's starting zone and another class's quests keep
    # no steps (a quarter of the route, every pass skipped them; 83 KB at login with the quest number in the same
    # number as the leg and kind), but the guide still knows their quests are on the route
    steps = "z400 r32 a100 c100 t100 z17 a103 t103 z17 k128 a101 t101 z17 k1 a102 t102"
    _, orc = _boot_race("'Orc', 'Orc', 2", steps)
    S = orc.GuideParse()
    assert S.n == 4 and [int(S.kq[i]) // 8192 for i in range(1, 5)] == [103, 103, 102, 102]
    assert [int(S.kq[i]) % 4 for i in range(1, 5)] == [0, 2, 0, 2]
    assert orc.GuideHas(100) and orc.GuideHas(101)
    _, tauren = _boot_race("'Tauren', 'Tauren', 6", steps)
    assert tauren.GuideParse().n == 7


def test_the_game_knows_a_skyborne_by_faction_and_greys_quests_as_the_game_does():
    steps = f"z400 r{1 << 33} a100 c100 t100 z17 a103 t103"
    _, sky = _boot_race("'Skyborne', 'Skyborne', 37", steps)   # (a Horde character: SETUP's faction)
    assert sky.GuideSteps(3)[1].title == "Accept Pacify the Centaur"       # its starting zone
    _, orc = _boot_race("'Orc', 'Orc', 2", steps)
    assert orc.GuideSteps(3)[1].title == "Accept Elsewhere"
    assert [orc.GreyLevel(l) for l in (5, 20, 26, 50, 60)] == [0, 13, 19, 39, 51]


def test_an_npc_is_known_by_the_services_it_gives():
    from wowgold.gamedata import service_kinds
    assert service_kinds("Innkeeper", 1 + 2 + 4 + 128) == ["food", "inn"]
    assert service_kinds(None, 1 + 32) == ["spirit"]
    assert service_kinds("Wind Rider Master", 1 + 2 + 8) == ["flight"]
    assert service_kinds("Bowyer", 4 + 16384) == ["ammo", "repair"]
    assert service_kinds("Cooking Supplies", 4) == []                     # spices, not a meal
    assert service_kinds("Warrior Trainer", 16) == ["ClassWarrior"]


def _svc_boot(svc):
    def one(n):
        x = DB["npcs"][n]
        return f"{n}@{x['f']}@{x['name']}@" + QD._spraw(x["spawns"])
    svc = {k: "#".join(one(n) for n in ids) for k, ids in svc.items()}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, svc=svc)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_the_arrow_follows_the_boxs_tab():
    """2026-12-26, the owner, on the Gold tab with the arrow on a flight master for the leveling route: "can the arrow
    swap depending on tab?"""
    L, ns = _svc_boot({"bank": [10], "ah": [11]})
    L.execute("""local ns = ...
      local bank, ah = ns.qdb.svc.bank, ns.qdb.svc.ah
      ns.qdb.svc.supplies = (ah:gsub("@H@", "@Hab@")) .. "#" .. (bank:gsub("^10@[^@]*@", "10@Hb@"))
      ns.qdb.svc.sup = "a:2678,2692;b:2880"
      ns.ServicePlacesReset()
      function STEPS(...) local t = {}; for i, m in ipairs({ ... }) do t[i] = { n = i, text = m.title, meta = m } end
        ns.SummaryText = function() ns.summaryModel = { steps = t, notes = {} } end; ns.SummaryText() end""", ns)

    def tab(key):
        L.execute(f"GoldfangDB.settings.boxTab = '{key}'")
        ns.RefreshTracker()
        t, label = ns.ArrowNow()
        return label, t and t.who
    guide = tab("level")
    assert guide[0] not in (None, "Bank", "Auction house")
    L.execute("STEPS({ title = 'Craft to sell' }, { title = 'Take from the bank', go = 'bank' }, { title = 'Post on the AH', go = 'ah' })")
    assert tab("gold") == ("Bank", "Cliffwatcher Longhorn")                 # (the craft has no place of its own)
    assert ns.TabStep()[2] == "Take from the bank"
    L.execute("STEPS({ title = 'Post on the AH', go = 'ah' })")             # (the bank's done)
    assert tab("gold") == ("Auction house", "Thork")
    assert tab("level") == guide
    # (supplies: who sells all of them, else the first one's, the nearest of those; an item nobody's known to sell: the next step)
    buy = "STEPS({ title = 'Buy', go = 'supplies', groups = { { items = { %s } } } }, { title = 'Post', go = 'ah' })"
    L.execute(buy % "{ item = 2880, qty = 1 }")
    assert tab("gold") == ("Cliffwatcher Longhorn", "Cliffwatcher Longhorn")
    L.execute(buy % "{ item = 2880, qty = 1 }, { item = 2692, qty = 1 }")
    assert tab("gold") == ("Thork", "Thork")
    L.execute(buy % "{ item = 288, qty = 1 }")
    assert tab("gold")[0] == "Auction house"
    L.execute("STEPS({ title = 'Craft to sell' })")                         # (nowhere to go: the guide's)
    assert tab("gold") == guide
    # (and pointing it from the box's redraw never works the guide out afresh: that's a whole pass in one frame)
    L.execute("local ns = ...; PASSES = 0; local was = ns.GuideSteps; ns.GuideSteps = function(...) PASSES = PASSES + 1; return was(...) end", ns)
    ns.GuideInvalidate(True)
    ns.PointArrow()
    assert L.eval("PASSES") == 0
    # (the Professions tab's own steps, their numbers left out)
    L.execute("local ns = ...; ns.profSteps = { { header = 'Next' }, { title = '1. Take from the bank', go = 'bank' } }", ns)
    L.execute("GoldfangDB.settings.boxTab = 'prof'")
    t, label, step = ns.TabStep()[:3]
    assert (label, step) == ("Bank", "Take from the bank")
    # (sent somewhere by a click: there first)
    L.execute("GoldfangDB.settings.boxTab = 'gold'; STEPS({ title = 'Post on the AH', go = 'ah' })")
    ns.Near("bank")
    ns.RefreshTracker()
    assert ns.ArrowNow()[1] == "Cliffwatcher Longhorn"


def test_who_sells_crafting_supplies():
    sold = {(1, 2678), (1, 2692), (2, 2678), (2, 2692), (2, 2880), (3, 2880), (3, 99)}
    at = {1638: [(40.0, 50.0)]}
    out = QD.supply_places({1: ("Naal", "H", at), 2: ("Edna @ Co", "", at), 3: ("Taur", "H", at), 4: ("Nobody", "H", at)}, sold)
    assert out["sup"] == "a:2678,2692;b:2880"
    assert [r.split("@")[:3] for r in out["supplies"].split("#")] == [["1", "Ha", "Naal"], ["2", "AHab", "Edna   Co"], ["3", "Hb", "Taur"]]
    assert QD.supply_places({}, sold) == {}


def test_near_points_the_arrow_at_the_nearest_and_gives_it_back_on_arrival():
    L, ns = _svc_boot({"repair": [10, 11]})
    ns.Near("repair")
    assert ns.arrowOverride.title == "Cliffwatcher Longhorn"               # 80 yards, not Thork's 180
    assert ns.arrowOverride.t.area == 400
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")                            # you're there
    ns.ArrowUpdate()
    assert ns.arrowOverride is None
    ns.Near("nonsense")
    assert ns.arrowOverride is None


def test_a_ghost_is_pointed_at_its_corpse_then_back_to_the_guide():
    L, ns = _svc_boot({"spirit": [11]})
    L.execute("""MOCK.ghost = true
      UnitIsGhost = function() return MOCK.ghost end
      C_DeathInfo = { GetCorpseMapPosition = function(map)
        if map == 1441 and MOCK.corpse then return { GetXY = function() return 0.30, 0.60 end } end end }
      C_Map.GetMapInfo = function() return { parentMapID = 0 } end
      MOCK.corpse = true""")
    ns.DeathCheck()
    assert ns.arrowOverride.title == "Your corpse" and ns.arrowOverride.t.map == 1441
    L.execute("MOCK.corpse = false")
    ns.DeathCheck()
    assert ns.arrowOverride.title == "Spirit Healer"                        # the corpse is out of reach
    # ...or not known yet, just after you released (2026-11-24 in game, the owner: "my corpse is not out of reach"):
    # looked at again until the game says where it is
    L.execute("MOCK.corpse = true")
    L.eval("function(f) f:GetScript('OnUpdate')(f, 2.5) end")(ns.DeathFrame)
    assert ns.arrowOverride.title == "Your corpse"
    L.execute("MOCK.ghost = false")
    ns.DeathCheck()
    assert ns.arrowOverride is None


def test_the_quests_the_guide_wont_use_are_offered_to_drop_one_click_each():
    quests = {**DB["quests"], 690: _q("Old Errand", 12, 11, obj={"n": [20]})}   # grey at 26, handed in in the Barrens
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a690 c690 t690", quests)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} },
      { id = 690, title = 'Old Errand', complete = true, objs = {} },
      { id = 999, title = 'Someone Else', complete = false, objs = {} } }
      MOCK.asked = {}
      C_QuestLog.SetSelectedQuest = function(id) MOCK.asked.sel = id end
      C_QuestLog.SetAbandonQuest = function() MOCK.asked.set = true end
      C_QuestLog.AbandonQuest = function() MOCK.asked.gone = MOCK.asked.sel end
      StaticPopup_Show = function(which, name) MOCK.asked.popup = which end""")
    drop = {u.e.id: u.why for u in ns.GuideUnneeded().values()}
    assert set(drop) == {690, 999} and drop[999] == "not on Goldfang's route"
    # 2026-11-23, the owner: "use the two-click confirm" (no Blizzard popup from Goldfang)
    ns.AbandonAsk(690)
    asked = L.eval("MOCK.asked")
    assert asked.gone is None and ns.DropPending(690) and not ns.DropPending(999)   # one click: asked, nothing dropped
    ns.AbandonAsk(690)
    asked = L.eval("MOCK.asked")
    assert asked.sel == 690 and asked.set and asked.gone == 690 and asked.popup is None and not ns.DropPending(690)
    ns.AbandonAsk(999)
    L.execute("MOCK.now = MOCK.now + 11")                                   # waited: kept, and the next click asks again
    assert not ns.DropPending(999)
    ns.AbandonAsk(999)
    assert L.eval("MOCK.asked").gone == 690


def test_a_full_quest_log_says_so_on_an_accept_step():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("MOCK.log = {} for i = 1, 20 do MOCK.log[i] = { id = 5000 + i, title = 'Q' .. i, complete = false, objs = {} } end")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Pacify the Centaur" and first.why.startswith("your quest log is full")


def test_the_reward_that_sells_for_most_is_marked_never_chosen():
    L, ns = boot()
    L.execute("""
      MOCK.items = { [9001] = { sell = 120, bind = 1 }, [9002] = { sell = 300, bind = 1 }, [9003] = { sell = 50, bind = 2 } }
      GetNumQuestChoices = function() return 3 end
      GetQuestItemLink = function(kind, i) return '|Hitem:' .. (9000 + i) .. '::|h[x]|h' end
      GetItemInfo = function(link) local it = MOCK.items[tonumber(link:match('item:(%d+)'))]
        return 'x', link, 2, 20, 18, 'Armor', 'Mail', 1, 'INVTYPE_CHEST', 0, it.sell, 4, 1, it.bind end""")
    marks = list(ns.RewardMarks().values())
    assert [m.value for m in marks] == [120, 300, 50] and marks[1].best and not marks[0].best
    # a reward you can auction (bound when equipped) that the AH pays more for wins
    ns.prices = L.table_from({9003: "900,900,900,5,,,"})
    marks = list(ns.RewardMarks().values())
    assert marks[2].value == 855 and marks[2].where == "AH" and marks[2].best
    ns.prices = L.table_from({9002: "5000,5000,5000,5,,,"})                 # bound on pickup: no auction for it
    assert list(ns.RewardMarks().values())[1].where == "vendor"


def test_a_reward_the_game_loads_late_is_marked_once_it_arrives():
    # 2026-11-22: a choice without its details yet (GetItemInfo nil) had no value, and nothing tried again
    L, ns = boot()
    L.execute("""
      MOCK.items = { [9001] = { sell = 120, bind = 1 }, [9002] = { sell = 300, bind = 1 } }
      MOCK.loaded = { [9001] = true }
      GetNumQuestChoices = function() return 2 end
      GetQuestItemLink = function(kind, i) return '|Hitem:' .. (9000 + i) .. '::|h[x]|h' end
      GetItemInfo = function(link) local id = tonumber(link:match('item:(%d+)')); local it = MOCK.items[id]
        if not MOCK.loaded[id] then return nil end
        return 'x', link, 2, 20, 18, 'Armor', 'Mail', 1, 'INVTYPE_CHEST', 0, it.sell, 4, 1, it.bind end
      QuestInfoRewardsFrame = { RewardButtons = { CreateFrame('Button'), CreateFrame('Button') } }""")
    said = lambda: [m for m in L.eval("MOCK.chat").values() if "Rewards:" in m]
    L.execute("MOCK.fire('QUEST_COMPLETE')")
    assert [m.value for m in ns.RewardMarks().values()] == [120, None] and said() == []   # not yet: 9002 unknown
    L.execute("MOCK.loaded[9002] = true; MOCK.fire('GET_ITEM_INFO_RECEIVED', 9002, true)")
    assert len(said()) == 1 and "item:9002" in said()[0] and "3s 00c (vendor)" in said()[0]
    assert [m.value for m in ns.RewardMarks().values()] == [120, 300]
    L.execute("MOCK.fire('GET_ITEM_INFO_RECEIVED', 9002, true)")            # every item the game loads: once is enough
    assert len(said()) == 1


def test_group_quests_are_marked_and_left_out_when_you_play_solo():
    quests = {**DB["quests"], 100: {**DB["quests"][100], "grp": 3}}
    L, ns = boot_with_steps("z400 a100 c100 t100 z17 a103 t103", quests)
    assert ns.GuideSteps(3)[1].title == "Accept Pacify the Centaur (group of 3)"
    L.execute("GoldfangDB.settings.groupQuests = false")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Accept Elsewhere"


def test_while_youre_here_flags_a_later_step_right_beside_you():
    # (the errands from two givers in turn: three steps, not one stop at an NPC, 2026-11-25)
    quests = {**DB["quests"], **{q: _q(f"Errand {q}", 25, g) for q, g in ((120, 10), (121, 25), (122, 10))}}
    npcs = {**DB["npcs"], 25: {"name": "Errand Runner", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(46.0, 51.0)]}}}
    L, ns = boot_with_steps("z400 a120 t120 a121 t121 a122 t122 c100 t100", quests, npcs)
    assert ns.GuideNearby() is None                          # not on Pacify the Centaur yet
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    # (2026-11-27, a town visit: Longhorn's two errands are one stop, the runner's next, and the scouts come third in the
    # list, so not flagged; without the visit, as before)
    ns.GuideInvalidate()
    assert [s.st.q for s in ns.GuideSteps(3).values()][2] == 100 and ns.GuideNearby() is None
    # (a pass works out 8 steps, 2026-12-04: the scouts among them are a step of the list, not flagged; flagged when the
    # errands put them past the 8)
    ns.VisitOrder = None
    ns.GuideInvalidate()
    assert ns.GuideNearby() is None
    more = {**quests, **{q: _q(f"Errand {q}", 25, 10 if q % 2 == 0 else 25) for q in range(123, 131)}}
    L, ns = boot_with_steps("z400 " + " ".join(f"a{q} t{q}" for q in range(120, 131)) + " c100 t100", more, npcs)
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    ns.VisitOrder = None
    ns.GuideInvalidate()
    near = ns.GuideNearby()
    assert near.st.q == 100 and round(near.yards) == 78    # the scouts, 78 yards off, while the guide is on the errands
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")
    ns.GuideInvalidate()
    assert ns.GuideNearby() is None                          # far away: nothing to flag


def test_xp_pace_per_hour_time_to_level_and_each_levels_time():
    L, ns = boot()
    # (login was the first look: MOCK.gametime then, XP 20,000 of 30,000)
    L.execute("""UnitXPMax = function() return 30000 end
      MOCK.gametime = MOCK.gametime + 1800; MOCK.xp = 22500; MOCK.fire('PLAYER_XP_UPDATE')""")
    assert round(ns.XPPerHour()) == 5000                       # 2,500 in half an hour
    assert ns.PaceLine() == "XP 5.0k/h · 27 in 1 h 30 m"       # 7,500 left at 5,000 an hour
    p = L.eval("function() return GoldfangDB.pace end")()
    me = list(p.keys())[0]
    L.execute(f"GoldfangDB.pace['{me}'].level = 26; GoldfangDB.pace['{me}'].secs = 7500; MOCK.lvl = 27")
    L.execute("MOCK.fire('PLAYER_LEVEL_UP', 27)")
    assert p[me].splits[26] == 7500 and p[me].secs == 0


def test_the_step_list_shows_the_zone_the_route_and_brings_skips_back():
    L, ns = boot()
    items = list(ns.GuideItems().values())
    heads = [i.header for i in items if i.header]
    assert heads[0] == "Next" and any(h.startswith("Thousand Needles") for h in heads) and any(h.startswith("The route") for h in heads)
    ns.GuideSkip()                                                   # skip Pacify the Centaur
    assert ns.GuideSteps(3)[1].st.q != 100
    items = list(ns.GuideItems().values())
    assert any(i.pill == "skipped" for i in items) and any(i.title == "Undo last skip" for i in items)
    # (with what you skipped, under its header, not among the Next steps: 2026-12-07, the text audit)
    heads = [k for k, i in enumerate(items) if i.header]
    undo = next(k for k, i in enumerate(items) if i.title == "Undo last skip")
    assert items[max(h for h in heads if h < undo)].header.startswith("Skipped")
    assert ns.GuideUnskip() and ns.GuideSteps(3)[1].st.q == 100
    # pick the Barrens from the route: the guide goes there next, even from Thousand Needles
    ns.GuideFocus(17)
    first = ns.GuideSteps(3)[1]
    assert first.title == "Accept Elsewhere" and first.why.startswith("you picked The Barrens")
    ns.GuideFocus(None)
    assert ns.GuideSteps(3)[1].st.q == 100


def test_with_the_guide_on_the_item_button_is_only_for_the_steps_not_any_quest_in_your_log():
    # 2026-12-06 in game, the owner on Lost in Battle, the button holding the Snufflenose Command Stick (Blueleaf Tubers,
    # a Razorfen Kraul quest in the log, not in the next steps): "it's not relevant to my quest"
    quests = {**DB["quests"], 909: _q("Blueleaf Tubers", 26, 10, obj={"n": [20]}, counts={20: 6}, finish=11, src=5050)}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests)
    L.execute("MOCK.counts[5050] = 1; MOCK.itemSpells = { [5050] = 'Use: Summon' }")
    L.execute("MOCK.log = { { id = 909, title = 'Blueleaf Tubers', complete = false, objs = {} } }")
    ns.GuideInvalidate()
    assert ns.GuideButtonItem(ns.GuideSteps(1)[1], True) is None          # (the guide on: its steps only)
    assert ns.GuideButtonItem(None, False)[0] == 5050                     # (the guide off: your log's)


def test_the_item_and_target_buttons_follow_the_step_and_wait_out_combat():
    quests = {**DB["quests"], 100: {**DB["quests"][100], "src": 5050}}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests)
    L.execute("MOCK.counts[5050] = 1; MOCK.itemSpells = { [5050] = 'Use: Pacify' }")
    ns.UpdateGuideButtons()
    tgt, it = L.eval("GoldfangTargetButton"), L.eval("GoldfangItemButton")
    assert tgt.GetAttribute(tgt, "macrotext").startswith("/cleartarget\n/targetexact Cliffwatcher Longhorn\n")   # who gives it
    # ...and a star on it (2026-11-24, the owner: "maybe a star for the gold theme?"; 2026-11-25: an NPC too, not mobs alone)
    star = "\n/tm [@target,exists] 0\n/tm [@target,exists,nodead] 1"
    assert tgt.GetAttribute(tgt, "macrotext").endswith(star)   # (the game's /tm: protected)
    # (2026-12-05 in game, "targeting isnt adding the star anymore": the line went while your target wore the star, and the
    # next mob got none. Now always there: the mark cleared, then the star)
    L.execute("UnitExists = function() return true end; GetRaidTargetIndex = function() return 1 end"); ns.UpdateGuideButtons()
    assert tgt.GetAttribute(tgt, "macrotext").endswith(star)
    L.execute("GetRaidTargetIndex = function() return nil end"); ns.UpdateGuideButtons()
    # the quest gave it and has a mob to use it on: the nearest of them, then the item (2026-11-23)
    assert it.GetAttribute(it, "macrotext") == "/targetexact [nocombat] Galak Scout\n/use item:5050" and it.IsShown(it)
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }; MOCK.combat = true")
    ns.GuideInvalidate()
    ns.UpdateGuideButtons()                                          # in combat: nothing changes
    assert "Longhorn" in tgt.GetAttribute(tgt, "macrotext")
    L.execute("MOCK.combat = false; MOCK.fire('PLAYER_REGEN_ENABLED')")
    assert "/targetexact Galak Scout\n" in tgt.GetAttribute(tgt, "macrotext")   # the step's mob, once combat ends
    L.execute("GoldfangDB.settings.guideMark = false")
    ns.UpdateGuideButtons()
    assert tgt.GetAttribute(tgt, "macrotext").endswith("/targetexact Galak Scout\n/cleartarget [dead]")   # (no star)


def test_the_target_button_tries_your_other_quests_mobs_here_too():
    # 2026-11-27 in game, the owner: "if theres a scavenger or a skeleton it would target either?"
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101")
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
        objs = { { text = 'Galak Scout slain: 2/5', finished = false } } },
      { id = 101, title = 'Grimtotem Spying', complete = false, objs = { { text = 'Grimtotem Notes: 0/1', finished = false } } } }""")
    ns.GuideInvalidate()
    ns.UpdateGuideButtons()
    tgt = L.eval("GoldfangTargetButton")
    text = tgt.GetAttribute(tgt, "macrotext")
    assert text.startswith("/cleartarget\n/targetexact Galak Scout\n/cleartarget [dead]\n"
                           "/targetexact [noexists] Grimtotem Spy\n/cleartarget [dead]")   # the step's, then the drop's mob
    assert tgt.label == "Target Galak Scout (or 1 more your quests need here)"
    L.execute("MOCK.log[2].objs[1].finished = true")                     # the notes looted: not the spy
    ns.GuideInvalidate()
    ns.UpdateGuideButtons()
    assert "Grimtotem Spy" not in tgt.GetAttribute(tgt, "macrotext")

def test_an_item_the_quest_needs_first_is_fetched_before_its_objective():
    # 2026-11-27 in game, the owner: "this quest says to go to the grave but I need Samuels remains first" (Marla's Last
    # Wish: Samuel's Remains drop from Samuel Fipps; the objective is burying them at Marla's Grave)
    npcs = {**DB["npcs"], 40: {"name": "Samuel Fipps", "min": 5, "max": 5, "zone": 400, "f": "AH", "spawns": {400: [(36.7, 61.6)]}}}
    objects = {**DB.get("objects", {}), 60: {"name": "Marla's Grave", "zone": 400, "spawns": {400: [(31.2, 65.1)]}}}
    items = {**DB.get("items", {}), 16333: {"name": "Samuel's Remains", "n": [40], "o": None}}
    quests = {**DB["quests"], 300: _q("Marla's Last Wish", 5, 10, obj={"n": [], "o": [60], "i": []})}
    quests[300]["need"] = [16333]
    db = dict(DB, npcs=npcs, objects=objects, items=items, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 c300 t300"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.lvl = 5")   # (at its level: grey quests' objectives far off aren't routed, 2026-11-27)
    L.execute("MOCK.log = { { id = 300, title = \"Marla's Last Wish\", complete = false, "
              "objs = { { text = \"Samuel's Remains Buried: 0/1\", finished = false } } } }")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Loot Samuel's Remains first" and first.where.who == "Samuel Fipps" and first.where.npc
    L.execute("MOCK.counts[16333] = 1")                                  # in your bags: the grave
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.where.who == "Marla's Grave" and "first" not in first.title

def test_a_quest_an_item_starts_sends_you_for_the_item_then_has_you_use_it():
    # 2026-12-01 in game, the owner at Chen's Empty Keg, in a keg on the ground: "why dont we pick this quest up?". A
    # quest with no giver, started by an item an object holds (or a mob drops): its first step gets you the item, then
    # has you use it; the item button holds it
    objects = {**DB.get("objects", {}), 61: {"name": "Old Keg", "zone": 400, "spawns": {400: [(41.0, 52.0)]}}}
    items = {**DB.get("items", {}), 4926: {"name": "Old Empty Keg", "n": None, "o": [61]}}
    quests = {**DB["quests"], 310: _q("The Empty Keg", 24, 10)}
    quests[310]["start"] = {"n": [], "o": [], "i": [4926]}
    quests[310]["src"] = 4926
    # (the hand-in's NPC gives another quest the route takes there: the item's step still goes on its own, not as a
    # stop at that NPC: 2026-12-01, the play-through flew between the two for ever)
    db = dict(DB, objects=objects, items=items, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 t310 a100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Get Old Empty Keg (starts The Empty Keg)" and first.where.who == "Old Keg"
    L.execute("MOCK.counts[4926] = 1")                                    # in your bags: use it
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Use Old Empty Keg to start The Empty Keg" and first.sub == "Click the item button"
    assert ns.GuideItemFor(310) == 4926                                   # (the item button)
    L.execute("MOCK.log = { { id = 310, title = 'The Empty Keg', complete = true, objs = {} } }")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Hand in and accept at Cliffwatcher Longhorn"   # in your log: a stop at the NPC as before


def test_a_quest_an_item_starts_is_got_where_the_route_takes_it():
    # 2026-12-01, the play-through: the item's step went with the hand-in's zone (Cortello's Riddle: the item in
    # Stranglethorn, the hand-in in the Swamp of Sorrows) and the guide flew between the two for ever. The route has a
    # step to get the item ("a<quest>", where the journey takes it): that one sends you, the hand-in waits for it
    objects = {**DB.get("objects", {}), 61: {"name": "Old Keg", "zone": 17, "spawns": {17: [(41.0, 52.0)]}}}
    items = {**DB.get("items", {}), 4926: {"name": "Old Empty Keg", "n": None, "o": [61]}}
    quests = {**DB["quests"], 310: _q("The Empty Keg", 24, 10)}
    quests[310]["start"] = {"n": [], "o": [], "i": [4926]}
    quests[310]["src"] = 4926
    db = dict(DB, objects=objects, items=items, quests=quests, maps={400: 1441, 17: 1413},
              steps={"H": "z17 a310 z400 a100 t310"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    ns.GuideInvalidate()
    steps = list(ns.GuideSteps(4).values())
    gets = [s for s in steps if s.st.q == 310]
    assert len(gets) == 1 and gets[0].st.k == "a" and gets[0].title == "Get Old Empty Keg (starts The Empty Keg)"
    assert gets[0].where.who == "Old Keg"


def test_the_target_button_is_only_for_npcs():
    # 2026-11-22: it showed for any step's "who": an object, "the zeppelin to Undercity", a dungeon entrance
    quests = {**DB["quests"], 100: {**DB["quests"][100], "start": {"n": [], "o": [50], "i": []}}}
    db = dict(DB, quests=quests, objects={50: {"name": "Wanted Poster", "zone": 400, "spawns": {400: [(44.0, 49.0)]}}},
              maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    cur = ns.GuideSteps(1)[1]
    assert cur.title == "Accept Pacify the Centaur" and cur.where.who == "Wanted Poster" and not cur.where.npc
    ns.UpdateGuideButtons()
    tgt = L.eval("GoldfangTargetButton")
    assert not tgt.IsShown(tgt)                                          # an object: nothing to target
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    ns.GuideInvalidate()
    ns.UpdateGuideButtons()
    assert tgt.IsShown(tgt) and "/targetexact Galak Scout" in tgt.GetAttribute(tgt, "macrotext")   # a mob: yes
    dungeon =L.eval("function(ns) return ns.DungeonEntrance({ name = 'Ragefire Chasm', entrances = { { area = 400, x = 1, y = 2 } } }) end")(ns)
    assert dungeon.who == "Ragefire Chasm entrance" and not dungeon.npc


def test_a_train_step_once_your_trainer_has_something_new_until_you_visit():
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, train={"WARRIOR": "24:1000,26:2500,28:4000"},
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert all(s.st.k != "train" for s in ns.GuideSteps(3).values())     # first sight at 26: up to date
    L.execute("for k in pairs(GoldfangDB.trained) do GoldfangDB.trained[k] = 22 end")   # last trained at 22
    ns.GuideInvalidate()
    shown = list(ns.GuideSteps(3).values())
    tr = next(s for s in shown if s.st.k == "train")
    assert tr.title == "Learn new spells at your class trainer" and "Thork" in tr.sub and "35s" in tr.why   # levels 24 and 26
    # (4 levels behind, but the route's next step is near Thork: right after it, 2026-11-27, TRAIN_BEHIND)
    assert shown[0].st.k == "a" and shown[1].st.k == "train"
    L.execute("MOCK.fire('TRAINER_SHOW')")                                  # you went
    assert all(s.st.k != "train" for s in ns.GuideSteps(3).values())


def _train_boot(px, py, trained, steps="z400 c300 t300"):
    """the hub's giver (10) beside the trainer Thork at 46.5,50.7; East Mob at 95,95 (the map 1,000 yards a side); 300 in
    your log, its mobs to kill"""
    npcs = {**DB["npcs"],
            30: {"name": "East Mob", "min": 25, "max": 25, "zone": 400, "f": None, "spawns": {400: [(95.0, 95.0)]}},
            33: {"name": "Thork", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(46.5, 50.7)]}}}
    quests = {**DB["quests"], 300: _q("East Job", 25, 10, obj={"n": [30]}), 302: _q("West Job", 25, 34)}
    npcs[34] = {"name": "West Giver", "min": 25, "max": 25, "zone": 400, "f": "H", "spawns": {400: [(5.0, 50.0)]}}
    db = dict(DB, npcs=npcs, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": steps},
              train={"WARRIOR": "20:1000,26:2500"}, svc={"ClassWarrior": "33@H@Thork@" + QD._spraw(npcs[33]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.log = { { id = 300, title = 'East Job', complete = false, "
              "objs = { { text = 'East Mob slain: 0/5', finished = false } } } }")
    ns.GuideSteps(1)   # (the first pass: after a login it runs a frame at a time, GuideWarm; asked for, at once)
    L.execute(f"for k in pairs(GoldfangDB.trained) do GoldfangDB.trained[k] = {trained} end; MOCK.px, MOCK.py = {px}, {py}")
    ns.GuideReplanReset()
    ns.GuideInvalidate()
    return L, ns


def test_training_waits_for_the_route_to_pass_the_trainer():
    # 2026-11-27 in game, the owner: a level 2 priest halfway through the Deathknell zombies was sent back to train, the
    # hand-in beside the trainer anyway (it came first whenever the trainer was within 600 yards)
    L, ns = _train_boot(0.95, 0.95, 25)                                  # at the mobs, a level behind
    assert [s.st.k for s in ns.GuideSteps(3).values()] == ["c", "train"]   # after the kills (the hand-in shows once done)
    L, ns = _train_boot(0.465, 0.507, 25)                                # at Thork: now
    assert ns.GuideSteps(1)[1].st.k == "train"
    L, ns = _train_boot(0.95, 0.95, 18)                                  # 6 levels behind:
    assert [s.st.k for s in ns.GuideSteps(3).values()] == ["c", "train"]   # after this place, not first

def test_training_comes_first_before_a_long_trip_with_the_trainer_near_you():
    # 2026-12-02 in game, the owner, a level 15 warrior in Orgrimmar with 8 spells due and the zeppelin next: "I've not
    # been to the trainer in a long time but im not far from a trainer, and it's not telling me to visit it"
    L, ns = _train_boot(0.30, 0.50, 25)                                  # Thork 165 yd off, the kills 790 yd: train first
    assert [s.st.k for s in ns.GuideSteps(2).values()] == ["train", "c"]
    L, ns = _train_boot(0.50, 0.80, 25)                                  # Thork 290 yd off, the kills 470: not worth it
    assert [s.st.k for s in ns.GuideSteps(2).values()] == ["c", "train"]


def test_training_near_you_comes_before_a_zeppelin_even_when_the_dock_is_nearer():
    # 2026-12-12 in game, the owner at 28 in Orgrimmar, six spells due, the trainer ~600 yards off and the zeppelin tower
    # nearer: "guide sent me to a city but didn't say to train?"; "the guide is saying something different to the map"
    # (the box at the tower, the map's line to the trainer, its step 2). Before a long trip out, a flight, a boat or
    # zeppelin or the hearth, training at a trainer within TRAIN_LEAVE goes first
    L, ns = _train_boot(0.50, 0.80, 25)                                  # Thork 290 yd off, the kills 470
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      ns.TravelSteps = function() return { { st = { k = "boat", q = 0 }, key = "travel",
        special = { title = "Take the zeppelin to Undercity", where = { area = 400, x = 50, y = 90 } } } } end""")
    ns.GuideInvalidate()
    assert [s.st.k for s in ns.GuideSteps(3).values()][:2] == ["train", "boat"]
    L.execute("""local ns = GoldfangNS
      ns.TravelSteps = function() return { { st = { k = "getfp", q = 0 }, key = "travel",
        special = { title = "Get the flight path", where = { area = 400, x = 50, y = 90 } } } } end""")
    ns.GuideInvalidate()
    assert [s.st.k for s in ns.GuideSteps(3).values()][0] == "getfp"      # (not a trip out: as before)


def test_the_train_step_checks_your_spellbook_from_level_1():
    # 2026-11-22 in game: a level 3 warlock standing at Nartok wasn't told to train Immolate (a level 1 spell: those were
    # left out, and the step went by the level Goldfang first saw the character)
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              trainSpells={"WARRIOR": "1:10:348,4:100:172,4:100:702,10:300:1120,6:100:13908:16,10:300:15430::15237"},
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.known = {}; IsPlayerSpell = function(id) return MOCK.known[id] == true end
      MOCK.names = { [348] = 'Immolate', [172] = 'Corruption', [702] = 'Curse of Weakness', [13908] = 'Touch of Weakness' }
      GetSpellInfo = function(id) return MOCK.names[id] end
      MOCK.lvl = 3; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    tr = next(s for s in ns.GuideSteps(3).values() if s.st.k == "train")
    assert tr.why.startswith("Immolate, about 10c")                       # at first sight too; level 4's wait
    L.execute("MOCK.known[348] = true"); ns.GuideInvalidate()
    assert all(s.st.k != "train" for s in ns.GuideSteps(3).values())     # learned: gone
    L.execute("MOCK.lvl = 6"); ns.GuideInvalidate()
    tr = next(s for s in ns.GuideSteps(3).values() if s.st.k == "train")
    assert tr.why.startswith("Corruption, Curse of Weakness, about 2s")   # an Orc: no Undead priest racial
    ns.GuideSkip() if tr == ns.GuideSteps(1)[1] else ns.TrainedNow()
    ns.GuideInvalidate()
    assert all(s.st.k != "train" for s in ns.GuideSteps(3).values())     # /gf skip: not now
    L.execute("MOCK.lvl = 10"); ns.GuideInvalidate()
    assert "Corruption" in next(s for s in ns.GuideSteps(3).values() if s.st.k == "train").why   # something new: back
    assert "Holy Nova" not in next(s for s in ns.GuideSteps(3).values() if s.st.k == "train").why   # a talent you haven't
    L.execute("MOCK.names[15430] = 'Holy Nova'; MOCK.known[15237] = true"); ns.GuideInvalidate()
    assert "and 1 more" in next(s for s in ns.GuideSteps(3).values() if s.st.k == "train").why     # ...until you take it
    L.execute("MOCK.known[15237] = nil"); ns.GuideInvalidate()
    # the trainer doesn't list Curse of Weakness (Forever's differs): passed over from then on
    L.execute("""MOCK.services = { { 'Corruption', 'Rank 1', 'available' }, { 'Some Forever Spell', '', 'available' } }
      GetNumTrainerServices = function() return #MOCK.services end
      GetTrainerServiceInfo = function(i) return unpack(MOCK.services[i]) end
      GetSpellSubtext = function(id) return 'Rank 1' end
      MOCK.fire('TRAINER_SHOW')""")
    tr = next(s for s in ns.GuideSteps(3).values() if s.st.k == "train")
    assert "Curse of Weakness" not in tr.why and "Corruption" in tr.why
    # the trainer lists nothing you can learn now (2026-11-27 in game: a level 8 paladin, every spell needing 10+, "nothing
    # to train"): no step until a level with something new, whatever the data thought was due; its list can fill in
    # after the window opens (TRAINER_UPDATE)
    L.execute("""MOCK.services = {}; MOCK.fire('TRAINER_SHOW')
      MOCK.services = { { 'Corruption', 'Rank 1', 'used' }, { 'Curse of Agony', 'Rank 1', 'unavailable' } }
      MOCK.fire('TRAINER_UPDATE')""")
    ns.GuideInvalidate()
    assert all(s.st.k != "train" for s in ns.GuideSteps(3).values())
    skips = L.execute("return GoldfangDB.trainSkip")                      # put off until a level past this one
    assert list(skips.values()) == [10]


def test_a_trip_to_the_trainer_waits_until_your_gold_covers_most_of_whats_due():
    # 2026-12-29 (the route review): four trips out of Dustwallow in two hours, two of them for a single spell, the
    # other 40 waiting for gold
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 z17 a103 t103"},
              trainSpells={"WARRIOR": "1:10:348,4:5000:172,4:5000:702,6:5000:703"},
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.known = {}; IsPlayerSpell = function(id) return MOCK.known[id] == true end
      GetSpellInfo = function(id) return 'Spell ' .. id end
      MOCK.money = 100; GetMoney = function() return MOCK.money end
      MOCK.lvl = 26; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    short = ns.TrainDue()
    assert short.why.startswith("Spell 348") and "3 more for" in short.why and not short.behind
    L.execute("MOCK.money = 20000"); ns.GuideInvalidate()
    assert ns.TrainDue().behind


def test_near_trainer_finds_your_class_trainer_and_a_hunter_low_on_ammo_is_told_where():
    L, ns = _svc_boot({"ClassWarrior": [11], "ammo": [10]})
    ns.Near("trainer")
    assert ns.arrowOverride.title == "Thork"                                # (UnitClass's second value: the class)
    L.execute("""UnitClass = function() return 'Hunter', 'HUNTER', 3 end
      GetInventoryItemCount = function() return 120 end""")
    line = ns.RestockLine()[0]                                              # (and where: for the arrow)
    assert line.startswith("Ammo low (120) · Cliffwatcher Longhorn")
    assert ns.RestockLine()[2] == "ammo"                                    # (its kind: the Next box's click, ns.Near)


def test_with_nothing_for_your_level_it_says_grind_to_where_the_next_quests_open():
    quests = {**DB["quests"], 130: _q("Far Too Hard", 33, 10)}
    L, ns = boot_with_steps("z400 a130 t130", quests)                     # level 26: it opens at 28 (red gap 5)
    first = ns.GuideSteps(3)[1]
    assert first.title == "Grind to level 28" and first.why.endswith("the next open at 28")
    assert "Galak Scout" in first.sub                                      # level 25-26, on this map, nearest
    ns.GuideSkip()                                                         # 2026-11-22: it said nothing
    assert "can't skip Grind to level 28" in L.eval("MOCK.chat")[len(L.eval("MOCK.chat"))]
    assert ns.GuideSteps(3)[1].title == "Grind to level 28"


def test_the_map_draws_the_route_ahead_numbered_and_shades_where_to_quest():
    L, ns = boot()
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    ns.GuideInvalidate()
    pts = list(ns.GuideMapPoints(1441).values())
    assert pts and pts[0].n == 1
    canvas = L.eval("CreateFrame('Frame')")
    nl, nm, nshade = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    assert nm == len(pts) and nl == len(pts)            # a line from you to each step in turn
    assert nshade == 2                                  # the two Galak Scout spawns, shaded
    assert len(list(ns.GuideSteps(3).values())) <= 3    # (the map's longer list doesn't reach the Next box)


def test_one_size_for_goldfangs_frames():
    L, ns = boot()
    ns.GuideChanged()                                       # the arrow exists now
    assert ns.SetScale(1.25) and L.eval("GoldfangArrow:GetScale()") == 1.25
    assert ns.SetScale(9) and L.eval("GoldfangDB.settings.scale") == 1.6   # (kept to 0.6-1.6)


def test_two_routes_levelling_and_completionist():
    # 2026-11-25, the owner: "collapse the paths as you described": Levelling ("H") and Completionist ("H.all")
    quests = {**DB["quests"], 140: _q("Old But Gold", 12, 10, obj={"n": [20]})}   # grey at 26
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413},
              steps={"H": "z400 a100 c100 t100 z17 a103 t103",
                     "H.all": "z400 a140 c140 t140 a100 c100 t100 z17 a103 t103"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.GuidePath() == "levelling" and ns.GuideSteps(3)[1].st.q == 100
    assert ns.SetGuidePath("all")
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 140 and "every quest" in first.why                 # even a grey one
    assert ns.SetGuidePath("levelling")
    assert ns.GuideSteps(3)[1].st.q == 100
    assert not ns.SetGuidePath("nonsense") and ns.GuidePath() == "levelling"
    for old in ("fast", "balanced", "gold"):                                  # (gone: /gf path maps them)
        assert not ns.SetGuidePath(old)
    assert [ns.GUIDE_PATHS[i] for i in (1, 2)] == ["levelling", "all"]
    # (the names the player sees, 2026-12-07; the keys and what's saved as they were)
    assert ns.GuidePathName("all") == "Every quest" and ns.GuidePathName("levelling") == "Fastest"


def test_group_quests_off_takes_the_solo_route():
    # 2026-12-01, the owner: "yes build it": "H.solo", the levelling route planned without group and elite quests
    db = dict(DB, maps={400: 1441, 17: 1413},
              steps={"H": "z400 a100 c100 t100 z17 a103 t103", "H.solo": "z17 a103 t103",
                     "H.all": "z400 a100 c100 t100 z17 a103 t103"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    asked(L, ns)
    assert ns.GuideSteps(1)[1].st.q == 100                      # (asked: the levelling route)
    L.execute("GoldfangDB.settings.groupQuests = false")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 103                      # off: the solo route
    assert ns.SetGuidePath("all")
    assert ns.GuideSteps(1)[1].st.q == 100                      # (the completionist's has them all)
    assert ns.SetGuidePath("levelling")
    L.execute("GoldfangDB.settings.groupQuests = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100


def test_a_quest_has_a_time_and_the_fast_path_ranks_by_xp_a_minute():
    q = _q("Scouts", 25, 10, obj={"n": [20]}, counts={20: 12})
    m = G.quest_minutes(q, DB["npcs"], DB["objects"], DB["items"], {})
    assert 6 < m < 12                     # a minute talking, 12 kills at half a minute, the walk out and back
    steps = G.build_steps(dict(DB, quests={**DB["quests"]}), ("H",))
    # the levelling route, the completionist's, and Mount money's quests after 60 when there are any (2026-11-25)
    assert set(steps) - {"H.money"} == {"H", "H.all"}


def _travel_boot(steps, quests, svc_ids, far_barrens=True, other_continent=None):
    """The Barrens (map 1413) 3,000 yards off; maps in other_continent on continent 2."""
    def one(n):
        x = DB["npcs"][n]
        return f"{n}@{x['f']}@{x['name']}@" + QD._spraw(x["spawns"])
    svc = {k: "#".join(one(n) for n in ids) for k, ids in svc_ids.items()}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413, 14: 1411, 33: 1434, 85: 1420}, steps={"H": steps}, svc=svc)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    other = "{" + ",".join(f"[{m}]=true" for m in (other_continent or [])) + "}"
    L.execute(f"""local other = {other}
      C_Map.GetWorldPosFromMapPos = function(map, v)
        local off = ({str(far_barrens).lower()} and map == 1413) and 3000 or 0
        return other[map] and 2 or 1, {{ x = (1 - v.y) * 1000 + off, y = (1 - v.x) * 1000 }} end""")
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_a_step_on_another_continent_starts_at_the_dock():
    quests = {**DB["quests"], 150: _q("Over the Sea", 26, 11, zone=33)}
    L, ns = _travel_boot("z17 a150 t150", quests, {}, far_barrens=False, other_continent=[1413, 1434, 1420])
    first = ns.GuideSteps(3)[1]
    # (both Durotar zeppelins go to the other continent here: the nearer platform; the Ratchet boat starts over there)
    assert first.title.startswith("Take the zeppelin to") and first.why == "your next step is on another continent"
    assert first.where.area == 14


def test_the_dock_is_the_one_that_gets_you_there_soonest_not_the_nearest(monkeypatch):
    # 2026-11-22 in game: a class quest in Tirisfal got the Ratchet boat to Booty Bay (the nearer dock) rather than the
    # zeppelin that lands in Tirisfal
    monkeypatch.setitem(DB["npcs"], 12, {"name": "Deathguard Dillinger", "min": 30, "max": 30, "zone": 85, "f": "H",
                                         "spawns": {85: [(58.2, 51.5)]}})
    monkeypatch.setitem(DB["zones"], 85, "Tirisfal Glades")
    quests = {**DB["quests"], 152: _q("Speak with Coleman", 26, 12, zone=85)}
    L, ns = _travel_boot("z85 a152 t152", quests, {}, far_barrens=False, other_continent=[1420, 1434])
    first = ns.GuideSteps(3)[1]
    assert first.title == "Take the zeppelin to Undercity"


def test_a_flight_is_offered_when_its_quicker_though_it_lands_over_half_the_way_off(monkeypatch):
    # 2026-11-25, the play-through: an Orc in Splintertree walked 13,700 yd to Freewind Post, the flight path he knew
    # nearest it a little over half the way from it: the walk to the step was 23 min, the flight and the rest 20
    monkeypatch.setitem(DB["npcs"], 13, {"name": "Far Giver", "min": 30, "max": 30, "zone": 17, "f": "H",
                                         "spawns": {17: [(52.5, 2.5)]}})
    quests = {**DB["quests"], 153: _q("Far North", 26, 13)}
    L, ns = _travel_boot("z17 a153 t153", quests, {"flight": [10, 11]})
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v)
        local k = map == 1413 and 20000 or 1000
        return 1, { x = v.x * k, y = v.y * k } end
      MOCK.px, MOCK.py = 0.457, 0.507""")
    L.execute("GoldfangDB.settings.learn = false")
    for npc in (10, 11):
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    w = first.special.to if first.special else None
    assert first.title == "Fly to The Barrens (Thork)" and w.who == "Thork"   # (no flight point name from the game)
    # a step the flight doesn't help with: walked
    L.execute("MOCK.px, MOCK.py = 9.0, 0.3")   # (most of the way there already)
    ns.GuideInvalidate()
    assert not ns.GuideSteps(3)[1].title.startswith("Fly to")



def test_no_hearth_or_flight_while_an_escort_is_under_way():
    # 2026-12-05 in game, the owner, walking Gilthares Firebough to Ratchet: "im on a patrol quest and it's asking me to
    # hearth" (a hearth or a flight leaves the escort and fails it). Done or failed: travel again
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11), 160: _q("Free From the Hold", 22, 10, escort=True)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("GoldfangDB.settings.learn = false")
    for npc in (10, 11):
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("Fly to")
    L.execute("table.insert(MOCK.log, { id = 160, title = 'Free From the Hold', complete = false, objs = {} })")
    ns.GuideInvalidate()
    assert ns.EscortUnderWay() is None                                        # (in the log, never started: travel as usual)
    ns.EscortStarted(160)                                                     # (taken now: QUEST_ACCEPTED)
    ns.GuideInvalidate()
    assert ns.EscortUnderWay() == 160
    titles = [s.title for s in ns.GuideSteps(3).values()]
    assert not any(x.startswith(("Fly to", "Hearth to")) for x in titles)
    assert "Hand in Free From the Hold" not in titles                         # (nothing to count: done when the game says)
    L.execute("C_QuestLog.IsFailed = function(id) return id == 160 end")
    ns.GuideInvalidate()
    titles = [s.title for s in ns.GuideSteps(3).values()]
    assert ns.EscortUnderWay() is None and not any("Free From the Hold" in x for x in titles)
    assert any(x.startswith("Fly to") for x in titles)                                   # (and travel as usual)
    # (a failed escort is skipped, said once: its NPC takes a long while to come back; 2026-12-05 in game, the owner:
    # "this quest should be a skip if the dude isn't here, the respawn is very very long")
    assert L.eval("function(ns) return rawget(ns.db.guideSkip[ns.PlayerName()], 160) ~= nil end")(ns)
    L.execute("C_QuestLog.IsFailed = nil")


def test_flight_paths_learned_then_flown_and_the_hearth_when_home_is_near():
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    first = ns.GuideSteps(3)[1]
    assert first.title == "Get the flight path" and "Cliffwatcher Longhorn" in first.sub     # 80 yards from you
    L.execute("GoldfangDB.settings.learn = false")   # (both talked to from one spot here: not where they stand)
    for npc in (10, 11):                                                         # you talk to both flight masters
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    # (the why: each way's time, the flight first; 2026-12-05, the travel clock)
    assert first.title.startswith("Fly to The Barrens") and first.why.startswith("Fly ~") and " · or walk ~" in first.why
    # named by its flight point when the game gives one, and marked on the flight map (2026-12-05 in game, the owner:
    # "This says fly to the barrens but there are multiple paths"; "other addons highlight ... the right point")
    to = first.special.to
    L.execute(f"""C_TaxiMap = {{ GetTaxiNodesForMap = function(map)
        if map ~= 1413 then return {{}} end
        return {{ {{ name = 'Crossroads, The Barrens', position = {{ x = {to.x / 100}, y = {to.y / 100} }} }} }} end }}""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Fly to Crossroads" and first.special.to.node == "Crossroads, The Barrens"
    L.execute("""NumTaxiNodes = function() return 2 end
      TaxiNodeName = function(i) return ({ 'Thunder Bluff, Mulgore', 'Crossroads, The Barrens' })[i] end
      TaxiButton1 = CreateFrame('Button'); TaxiButton2 = CreateFrame('Button')""")
    assert ns.MarkFlight() is True
    mark = L.eval("GoldfangFlyMark")
    assert mark.IsShown(mark) and L.eval("GoldfangFlyMark._point[2] == TaxiButton2")
    L.execute("MOCK.fire('TAXIMAP_CLOSED')")
    assert not mark.IsShown(mark)
    L.execute("C_TaxiMap = nil; NumTaxiNodes = nil; TaxiNodeName = nil")
    # home is right by the step and the hearthstone is ready: hearth, with the stone on the item button
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 17, x = 51, y = 31, name = 'Crossroads' }}
      MOCK.counts[6948] = 1; GetItemCooldown = function() return 0, 0 end""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Hearth to Crossroads" and first.special.item == 6948
    ns.GuideSkip()                                                               # not this time
    assert ns.GuideSteps(3)[1].title != "Hearth to Crossroads"


def test_the_travel_choice_shown_sticks_until_another_is_clearly_quicker():
    # 2026-12-04, the owner at Orgrimmar's flight master: "Fly to The Barrens" and "Hearth to The Crossroads" three
    # seconds apart, "why isn't it a clear decision?": a minute quicker, or the shown way gone, before it changes
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    pick = lambda key, p, **cost: ns.TravelPick(key, p, L.table_from(cost))
    assert pick("a", "hearth", hearth=130, fly=200, walk=900) == "hearth"
    assert pick("a", "fly", hearth=150, fly=120, walk=900) == "hearth"          # 30 s quicker: not enough
    assert pick("a", "fly", hearth=200, fly=120, walk=900) == "fly"             # 80 s: it changes
    assert pick("a", "hearth", fly=120, walk=900) == "hearth"                   # (fly gone from the costs: no hold)
    assert pick("a", "fly", fly=120, walk=900) == "fly"                         # the hearth on cooldown: can't hold it
    assert pick("b", "walk", fly=100, walk=110) == "walk"                       # another place: worked out afresh


def test_fly_or_hearth_is_weighed_on_the_same_footing_while_walks_are_worked_out():
    # (one side's walks in and the other's straight lines tipped it either way: both straight till both are in)
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("GoldfangDB.settings.learn = false")
    for npc in (10, 11):
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 17, x = 51, y = 31, name = 'Crossroads' }}
      MOCK.counts[6948] = 1; GetItemCooldown = function() return 0, 0 end""")
    seen = set()
    for _ in range(6):   # (the walking map's searches finishing a frame at a time between looks)
        ns.GuideInvalidate()
        seen.add(ns.GuideSteps(3)[1].title)
        if ns.WalkPump:
            for _ in range(50):
                ns.WalkPump(1000)
    assert len([t for t in seen if t.startswith(("Fly to", "Hearth to"))]) == 1, seen


def test_a_flight_path_is_asked_for_until_you_talk_to_its_flight_master():
    # 2026-11-22 in game: a warrior who'd learned Freewind Post before Goldfang watched was told to get it (the game's
    # isUndiscovered was trusted then). 2026-11-24 in game, the owner: "make sure if i go to a camp with a flight path
    # that we pick it up as a prio": Forever calls every flight path discovered, so the Crossroads was never offered.
    # Only what you've shown counts now: talking to the flight master (the flight map opening) clears it
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("""C_TaxiMap = { GetTaxiNodesForMap = function(map)
        if map ~= 1441 then return {} end
        return { { name = 'Thousand Needles', position = { x = 0.457, y = 0.507 }, isUndiscovered = false } } end }""")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"
    L.execute("UnitGUID = function() return 'Creature-0-0-0-0-10-0' end; MOCK.fire('TAXIMAP_OPENED')")   # (talked to him)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title != "Get the flight path"


def test_opening_the_flight_map_again_with_nothing_new_leaves_the_steps_alone():
    # 2026-12-07 in game, the owner at Devrak: "stutter when talking to flightmaster" (Details > Speed: "Guide:
    # TAXIMAP_OPENED" 48.1 ms): each open threw the steps away and worked them out again, with nothing new learned
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("UnitGUID = function() return 'Creature-0-0-0-0-10-0' end; MOCK.fire('TAXIMAP_OPENED')")   # (learned)
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    L.execute("MOCK.redone = 0")
    count = L.eval("function(ns) local real = ns.GuideRedo; ns.GuideRedo = function(...) MOCK.redone = MOCK.redone + 1; return real(...) end end")
    count(ns)
    L.execute("MOCK.fire('TAXIMAP_OPENED')")                                             # (the same again)
    assert L.eval("MOCK.redone") == 0
    L.execute("UnitGUID = function() return 'Creature-0-0-0-0-11-0' end; MOCK.fire('TAXIMAP_OPENED')")   # (a new one)
    assert L.eval("MOCK.redone") == 1
    # (and then worked out a frame at a time, the steps on show meanwhile: 2026-12-07, "Guide: showing the step" 47.7 ms)
    assert ns.GuideRefreshBusy() and len(ns.GuideSteps(3)) > 0
    settle(ns)
    assert not ns.GuideRefreshBusy()


def test_talking_to_a_flight_master_learns_his_flight_path_without_the_flight_map():
    # 2026-11-25 in game, the owner, at Devrak: "I picked up the flight path, but the addon still says I need to pick it
    # up": Forever's flight masters talk first ("I need a ride."); the flight map only opens if you ask
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"
    L.execute("UnitGUID = function() return 'Creature-0-0-0-0-99-0' end; MOCK.fire('GOSSIP_SHOW')")   # (not a flight master)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"
    L.execute("UnitGUID = function() return 'Creature-0-0-0-0-10-0' end; MOCK.fire('GOSSIP_SHOW')")   # (him)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title != "Get the flight path"

def test_party_sync_shares_steps_and_says_who_still_needs_the_quest():
    L, ns = boot()
    L.execute("""MOCK.sent = {}
      IsInGroup = function() return true end; IsInRaid = function() return false end
      UnitInParty = function() return true end
      C_ChatInfo = C_ChatInfo or {}
      C_ChatInfo.SendAddonMessage = function(prefix, msg, chan) table.insert(MOCK.sent, prefix .. '>' .. chan .. '>' .. msg) end
      MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }""")
    ns.GuideInvalidate()
    ns.PartySend(True)
    assert not list(L.eval("MOCK.sent").values())               # (no plan yet: not "no step", a moment on)
    ns.GuideSteps(1)                                             # (the guide's pass)
    ns.PartySend(True)
    sent = list(L.eval("MOCK.sent").values())
    assert sent[-1].startswith("Goldfang>PARTY>G1|c|100|26|100|")              # objectives of 100, level 26, log: 100
    # the fiancee's Goldfang: on another step, without 100 in her log
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|a|103|24|5001c|Accept Elsewhere', 'PARTY', 'Ayla-Realm')")
    assert list(ns.PartyLines().values()) == ["Ayla (24): Accept Elsewhere"]
    settle(ns)                                                                  # (her step: a pass, a frame at a time)
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 100 and "Ayla hasn't got it: share it" in first.why
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'PARTY', 'Ayla-Realm')")
    settle(ns)
    assert "Ayla" not in (ns.GuideSteps(3)[1].why or "")                        # she has it now


def test_a_dungeon_guide_says_when_its_worth_most_and_lays_out_the_run():
    quests = {**DB["quests"], 160: _q("Deviate Hides", 21, 10, obj={"n": [24]}, xp=2000),
              161: _q("Serpentbloom", 20, 10, obj={"n": [24]}, xp=1800), 162: _q("Leaders of the Fang", 22, 11, obj={"n": [24]}, xp=3000)}
    npcs = {**DB["npcs"], 24: {"name": "Deviate Ravager", "zone": 718, "spawns": {}}}
    table = {718: {"name": "Wailing Caverns", "alt": [], "entrances": [(17, 46.0, 36.5)]}}
    d = G.dungeon_guides(dict(DB, quests=quests, npcs=npcs, zones={**DB["zones"], 718: "Wailing Caverns"}), "H", table)[718]
    assert d["n"] == 3 and d["lo"] <= 22 <= d["hi"] and d["best"] in range(18, 24)
    s = d["steps"]
    assert s.index("a160") < s.index("c160") and max(s.index(x) for x in s if x[0] == "a") < min(s.index(x) for x in s if x[0] == "c")
    assert s[-3:] == [x for x in s if x[0] == "t"]                         # pick-ups, the dungeon, then the hand-ins


def test_a_quest_is_a_dungeons_only_when_an_objective_is_found_only_inside_it():
    # 2026-12-03: Thelsamar Blood Sausages' Boar Intestines drop from boars in Razorfen Kraul and from plenty outside: it
    # was Razorfen Kraul's (any one source inside counted), and left out for a player who said no to dungeon quests
    quests = {**DB["quests"], 160: _q("Deviate Hides", 21, 10, obj={"i": [900]}, xp=2000),
              161: _q("Blood Sausages", 20, 10, obj={"i": [901]}, xp=1800)}
    npcs = {**DB["npcs"], 24: {"name": "Deviate Ravager", "zone": 718, "spawns": {}},
            25: {"name": "Plains Boar", "zone": 400, "spawns": {400: [(50.0, 50.0)]}}}
    items = {**DB["items"], 900: {"name": "Deviate Hide", "n": [24], "o": None},
             901: {"name": "Boar Intestines", "n": [24, 25], "o": None}}
    table = {718: {"name": "Wailing Caverns", "alt": [], "entrances": [(17, 46.0, 36.5)]}}
    d = G.dungeon_guides(dict(DB, quests=quests, npcs=npcs, items=items, zones={**DB["zones"], 718: "Wailing Caverns"}),
                         "H", table)[718]
    assert "c160" in d["steps"] and not any(x[1:] == "161" for x in d["steps"])


def test_a_dungeon_guide_has_the_quests_before_and_after_its_own_in_their_chains():
    # 2026-12-02 in game, the owner, of Ragefire Chasm: "you're missing a quest": Hidden Enemies' part inside (Jergosh and
    # Bazzalan) was in its guide, not Thrall's part and Lieutenant's Insignia in Durotar before it, nor the hand-ins after
    quests = {**DB["quests"],
              170: _q("Hidden Enemies", 12, 10, obj={"n": [20]}, xp=900, next=171),               # outside, first
              171: _q("Hidden Enemies", 16, 10, obj={"n": [24]}, xp=1150, pre=[170], next=172),  # inside
              172: _q("Hidden Enemies", 16, 10, xp=1450, pre1=[171])}                          # a hand-in after
    npcs = {**DB["npcs"], 24: {"name": "Jergosh", "zone": 718, "spawns": {}}}
    table = {718: {"name": "Wailing Caverns", "alt": [], "entrances": [(17, 46.0, 36.5)]}}
    d = G.dungeon_guides(dict(DB, quests=quests, npcs=npcs, zones={**DB["zones"], 718: "Wailing Caverns"}), "H", table)[718]
    s = d["steps"]
    assert s[:3] == ["a170", "C170", "t170"]                    # before the run, done outside ("C": not a dungeon quest)
    assert s.index("t170") < s.index("a171") < s.index("c171") < s.index("t171")
    assert s[-2:] == ["a172", "t172"] and d["n"] == 3


def test_a_planned_dungeon_run_comes_first_and_points_inside_at_the_entrance():
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]})}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.DungeonAdvice(26).name == "Wailing Caverns"                   # at its best now
    ns.DungeonCommand("wc")
    first = ns.GuideSteps(3)[1]
    # (its pick-up and the route's next accept at the same NPC: one stop, the run's first; 2026-11-25)
    assert first.title == "Accept 2 quests at Cliffwatcher Longhorn" and first.why.startswith("your Wailing Caverns run")
    assert first.sub.startswith("Deviate Hides, Pacify the Centaur")
    L.execute("MOCK.log = { { id = 160, title = 'Deviate Hides', complete = false, objs = { { text = 'Deviate Hide: 2/20', finished = false } } } }")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "In Wailing Caverns: Deviate Hide · 2/20" and first.where.area == 17
    items = list(ns.DungeonItems().values())
    assert any(i.pill == "planned" for i in items)
    # (the run's state is the plan's word, as the Next box has it: the guide review's stage 4, 2026-12-17)
    L.execute("local ns = ...; ns.realPlan = ns.GuidePlan; ns.GuidePlan = function() return { modes = { { kind = 'dungeon', "
              "state = 'waiting', why = 'only hand-ins left, where the route passes them' } } } end", ns)
    wc = next(i for i in ns.DungeonItems().values() if i.title == "Wailing Caverns")
    assert wc.pill == "waiting" and wc.sub.endswith(" · planned: only hand-ins left, where the route passes them")
    L.execute("local ns = ...; ns.GuidePlan = ns.realPlan", ns)
    ns.DungeonCommand("stop")


def test_a_finished_runs_hand_ins_elsewhere_go_where_the_route_passes_them_not_first():
    # 2026-12-03 in game, the owner, in Tirisfal after Ragefire Chasm, sent back by zeppelin for three hand-ins ahead of
    # the route; /gf dungeon stop was the way out: "I dont like that as a process for users"
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}, finish=11)}   # handed in to Thork, the Barrens
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 a101 c101 t101"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.DungeonCommand("wc")
    L.execute("MOCK.log = { { id = 160, title = 'Deviate Hides', complete = true, objs = { { text = 'Deviate Hide: 20/20', finished = true } } } }")
    ns.GuideInvalidate()
    shown = list(ns.GuideSteps(8).values())
    assert shown[0].st.q != 160                                          # the route here first
    hand = next(x for x in shown if x.st.q == 160 and x.st.k == "t")    # the hand-in kept, from the run
    assert hand.why == "from your Wailing Caverns run, on your way"
    assert ns.DungeonPlanned() is None                                   # the run's over (2026-12-07): its hand-in stays
    assert [d.name for d in ns.DungeonsLeft().values()] == ["Wailing Caverns"]
    L.execute("MOCK.log = {}; MOCK.done[160] = true")                    # handed in: nothing of the run left
    ns.GuideInvalidate()
    ns.GuideSteps(8)
    assert len(ns.DungeonsLeft()) == 0


def test_a_runs_far_hand_ins_dont_keep_the_next_dungeon_from_being_offered():
    """2026-12-07, the play-through (an Orc warrior, dungeon quests on): Zul'Farrak, planned at 45 and run at 47, stayed
    planned to 60 for its chain's far hand-ins and steps outside (The Ancient Egg, The God Hakkar, The Lost Tablets of
    Mosh'aru), and the Next box offered no dungeon after it: 6 runs, not 12. Once nothing's left to do inside, the run is
    over: the next dungeon is offered, the hand-ins wait where the route passes them, and a quest of the finished run not
    in your log isn't taken (unless the route has it)"""
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}, finish=11),
              161: _q("Deviate Eggs", 25, 10, finish=11, pre=[160]),                     # its chain's next, outside
              162: _q("Blackfathom Villainy", 26, 10, obj={"n": [21]})}
    npcs = {**DB["npcs"], 21: {"name": "Twilight Lord Kelris", "min": 27, "max": 27, "zone": 719, "spawns": {}}}
    db = dict(DB, quests=quests, npcs=npcs, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 a101 c101 t101"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 2, "xp": 3000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160", "a161", "t161"]},
                              719: {"name": "Blackfathom Deeps", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 40.0, 40.0)], "steps": ["a162", "c162", "t162"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26")
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    assert ns.DungeonAdvice(26).name == "Wailing Caverns"                 # the most XP first
    ns.DungeonCommand("wc")
    assert ns.DungeonAdvice(26) is None                                  # planned: nothing else offered
    L.execute("MOCK.log = { { id = 160, title = 'Deviate Hides', complete = false, objs = { { text = 'Deviate Hide: 3/20', finished = false } } } }")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("In Wailing Caverns")    # inside: the run goes on
    assert ns.DungeonPlanned() is not None
    # out of the dungeon with its part done: its hand-in far off, in the Barrens
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true")
    ns.GuideInvalidate()
    shown = list(ns.GuideSteps(8).values())
    assert ns.DungeonPlanned() is None
    assert any(x.st.q == 160 and x.st.k == "t" and x.why == "from your Wailing Caverns run, on your way" for x in shown)
    assert ns.DungeonAdvice(26).name == "Blackfathom Deeps"              # the next dungeon, offered
    assert ns.GuideHas(160) and ns.GuideHas(161)                          # (the run's quests: still the guide's)
    assert not ns.GuideTakesNow(161)                                     # (a new one of it, off the route: not taken)
    # planned: the next run's steps first, the first one's hand-in still where the route passes it
    ns.DungeonCommand("bfd")
    shown = list(ns.GuideSteps(8).values())
    assert shown[0].why.startswith("your Blackfathom Deeps run")
    assert any(x.st.q == 160 and x.st.k == "t" for x in shown)


def test_a_dungeon_is_offered_only_when_its_run_beats_questing_for_xp_an_hour():
    """2026-12-07, the play-through (Orc warrior, dungeon quests on): Blackrock Depths at 57 and Blackrock Spire at 59
    were offered as "at their best" and run, 8 h slower to 60 than questing on. The rule is time, not a level: a run's
    XP (its quests inside you can take, its mobs' for its share) over its time (finding the group, inside, the way round
    it) against the route's XP an hour at your level, both from the companion's model (ns.qdb.drun)"""
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]}, xp=2000),
              162: _q("Blackfathom Villainy", 25, 10, obj={"n": [21]}, xp=20000)}
    npcs = {**DB["npcs"], 21: {"name": "Twilight Lord Kelris", "min": 27, "max": 27, "zone": 719, "spawns": {}}}
    db = dict(DB, quests=quests, npcs=npcs, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 3000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]},
                              719: {"name": "Blackfathom Deeps", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 40.0, 40.0)], "steps": ["a162", "c162", "t162"]}}},
              # (inside 1,800 s and 2,000 mob XP a whole run, nothing outside; the route: 10,000 XP an hour at 26)
              drun={"H": {"pace": {26: 10000}, "runs": {718: {26: (1800, 2000, 0)}, 719: {26: (1800, 2000, 0)}}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26")
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    # (the shipped tolerance, then the rule at 1: a run must beat questing)
    assert "worth=0.55," in QD.render(db, 0)
    L.eval("function(ns) local H = {} for k, v in pairs(ns.qdb.drun.H) do H[k] = v end ns.qdb.drun.worth = 1 ns.qdb.drun.H = H end")(ns)
    wc, bfd = ns.Dungeon(718), ns.Dungeon(719)
    log = L.eval("{}")
    assert [round(v) for v in ns.DungeonWorth(wc, 26, log)] == [5333, 10000]   # (2,000 + 2,000 XP in 900 + 1,800 s)
    assert round(ns.DungeonWorth(bfd, 26, log)[0]) == 29333     # (20,000 + 2,000)
    assert ns.DungeonAdvice(26).name == "Blackfathom Deeps"  # (Wailing Caverns has more XP, and isn't worth its time)
    # the way round it counts: three hours outside and it isn't worth it either
    L.eval("function(ns) ns.qdb.drun.H = { pace = '26:10000', [718] = '26:1800:2000:0', [719] = '26:1800:2000:10800' } end")(ns)
    assert ns.DungeonAdvice(26) is None
    # questing quicker there: none
    L.eval("function(ns) ns.qdb.drun.H = { pace = '26:40000', [718] = '26:1800:2000:0', [719] = '26:1800:2000:0' } end")(ns)
    assert ns.DungeonAdvice(26) is None
    # the tolerance (routetime.DUNGEON_WORTH, in the data): at half the route's pace, Blackfathom Deeps is offered again
    L.eval("function(ns) ns.qdb.drun.worth = 0.5; ns.qdb.drun.H = { pace = '26:40000', [718] = '26:1800:2000:0', [719] = '26:1800:2000:0' } end")(ns)
    assert ns.DungeonAdvice(26).name == "Blackfathom Deeps" and ns.DungeonWorth(bfd, 26, log)[1] == 20000
    # without the numbers (an older data file): offered as before, the most XP
    L.eval("function(ns) ns.qdb.drun = nil end")(ns)
    assert ns.DungeonAdvice(26).name == "Wailing Caverns"


def test_a_run_isnt_over_while_the_quests_before_its_dungeon_part_are_still_to_do():
    # (Ragefire Chasm's Hidden Enemies: Thrall's part and Lieutenant's Insignia in Durotar come first, 2026-12-02; the
    # dungeon's own quest can't be taken till then, and the run mustn't end for it)
    quests = {**DB["quests"], 170: _q("Hidden Enemies", 25, 10, obj={"n": [20]}, next=171),     # outside, first
              171: _q("Hidden Enemies", 25, 10, obj={"n": [24]}, pre=[170])}                    # inside
    npcs = {**DB["npcs"], 24: {"name": "Jergosh", "min": 27, "max": 27, "zone": 718, "spawns": {}}}
    db = dict(DB, quests=quests, npcs=npcs, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a170", "C170", "t170", "a171", "c171", "t171"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26")
    ns.DungeonCommand("wc")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 170 and first.why.startswith("your Wailing Caverns run")
    assert ns.DungeonPlanned() is not None


def test_a_dungeon_runs_chain_quest_done_outside_is_shown_where_it_is_and_isnt_a_dungeon_quest():
    # ("C": Hidden Enemies' Lieutenant's Insignia in Durotar, before Ragefire Chasm's part; 2026-12-02)
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]})}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a101 c101 t101"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 2, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a100", "C100", "t100", "a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.DungeonOfQuest(160) == 718 and ns.DungeonOfQuest(100) is None
    ns.DungeonCommand("wc")
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = { { text = 'Galak Scout slain: 0/8', finished = false } } } }")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 100 and first.st.k == "c" and not first.title.startswith("In Wailing Caverns")
    ns.DungeonCommand("stop")
    assert ns.DungeonPlanned() is None


def test_a_route_quest_with_elite_mobs_outside_its_dungeon_waits_for_the_run():
    # 2026-11-29 in game, the owner: Deviate Hides "is being offered but its alot better to do this quest in the wailing
    # caverns dungeon"; asked, "Elite outside only": its objectives wait for the run, an ordinary camp outside doesn't
    quests = {**DB["quests"], 160: _q("Deviate Hides", 25, 10, obj={"n": [20]})}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a160 c160 t160 a100 c100 t100"},
              camps={400: "33.5,39.5,3.0,25,26,1,,Galak Scout"},
              dungeons={"H": {718: {"name": "Wailing Caverns", "lo": 24, "hi": 28, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 25")
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    L.execute("MOCK.log = { { id = 160, title = 'Deviate Hides', complete = false, objs = { { text = 'Galak Scout slain: 0/20', done = false } } } }")
    ns.GuideInvalidate()
    assert ns.GuideForRun(160)
    titles = [s.title for s in ns.GuideSteps(6).values()]
    assert not any("Galak Scout" in t for t in titles) and "Accept Pacify the Centaur" in " ".join(titles)
    ns.DungeonCommand("wc")                                                      # the run: done there
    assert any("In Wailing Caverns" in s.title for s in ns.GuideSteps(6).values())
    ns.DungeonCommand("stop")
    L.execute("GoldfangDB.settings.dungeonQuests = false")                       # (dungeon quests off: left out as before)
    assert not ns.GuideForRun(160)


def test_a_dungeon_quest_with_nothing_outside_waits_for_the_run_and_auto_accept_for_its_level():
    # 2026-12-03 in game, the owner at level 18 with Arugal Must Die (level 27; Head of Arugal from the dungeon's last
    # boss, who has no spawn out in the world): its step pointed at its giver, "why is this pointing at the giver and
    # not where the mob could be?", and "its level 27 im level 18": auto-accept took it with the quests due there
    npcs = {**DB["npcs"], 30: {"name": "Archmage Arugal", "min": 26, "max": 26, "zone": 719, "spawns": {}}}
    quests = {**DB["quests"], 160: _q("Arugal Must Die", 27, 10, obj={"n": [30]}, req=18)}
    db = dict(DB, quests=quests, npcs=npcs, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 a160 c160 t160"},
              dungeons={"H": {209: {"name": "Shadowfang Keep", "lo": 22, "hi": 30, "best": 26, "n": 1, "xp": 2000, "gold": 500,
                                    "entrances": [(17, 46.0, 36.5)], "steps": ["a160", "c160", "t160"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 18")
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    ns.GuideInvalidate()
    assert ns.GuideHas(160) and not ns.AutoWanted(160)        # on the route, but not for 18
    assert not ns.AutoWanted(100)                                # (Pacify the Centaur's 25: not for 18 either)
    L.execute("MOCK.lvl = 23"); ns.GuideInvalidate()
    assert ns.AutoWanted(100)                                    # (offered from 23: 4 under its level)
    # (a dungeon quest waits for its run, 2026-12-06: GuideRoute.lua's LOOP.dungeon; planned, it's the run's pick-up)
    assert not ns.AutoWanted(160)
    ns.PlanDungeon(209); ns.GuideInvalidate()
    assert ns.AutoWanted(160)
    ns.PlanDungeon(None)
    L.execute("MOCK.lvl = 18")
    L.execute("MOCK.log = { { id = 160, title = 'Arugal Must Die', complete = false, objs = { { text = 'Head of Arugal: 0/1', finished = false } } } }")
    ns.GuideInvalidate()
    assert ns.GuideForRun(160)
    assert not any(s.st.q == 160 and s.st.k == "c" for s in ns.GuideSteps(6).values())   # not at the giver
    L.execute("MOCK.lvl = 25")                                   # (at 18 the run holds it too: Arugal's 26)
    ns.DungeonCommand("sfk")                                     # (its short name, 2026-12-03)
    first = ns.GuideSteps(3)[1]
    assert first.title.startswith("In Shadowfang Keep") and first.where.area == 17         # the entrance
    ns.DungeonCommand("stop")


def test_a_reputation_plan_puts_its_quests_first():
    quests = {**DB["quests"], 170: _q("For the Timbermaw", 25, 10, obj={"n": [20]}), 171: _q("Feathers", 25, 10, repeat=True)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z17 a103 t103 z400 a100 c100 t100"},
              reps={"H": {576: "170:150,171r:50,100:25"}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    row = next(i for i in ns.RepItems().values() if i.title == "Timbermaw Hold")
    assert "2 quests left · 175 reputation · 1 repeatable turn-in" in row.sub and "turn-ins" not in row.sub
    ns.RepCommand("timber")
    first = ns.GuideSteps(3)[1]
    assert first.st.q in (170, 100) and first.why.startswith("your Timbermaw Hold reputation plan")
    ns.RepCommand("stop")
    assert ns.RepPlanned() is None


def test_a_reputation_counts_only_quests_your_class_and_race_can_take():
    quests = {**DB["quests"], 170: _q("Anyone's", 25, 10), 171: _q("Warlocks'", 25, 10), 172: _q("Undead's", 25, 10),
              173: _q("Later Part", 25, 10, pre=[170])}
    quests[171]["cls"], quests[172]["races"] = 256, 16                              # warlock; Undead
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, reps={"H": {576: "170:100,171x:100,172x:100,173:100"}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("UnitClass = function() return 'Warrior', 'WARRIOR', 1 end; UnitRace = function() return 'Orc', 'Orc', 2 end")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    row = next(i for i in ns.RepItems().values() if i.title == "Timbermaw Hold")
    assert "2 quests left · 200 reputation" in row.sub


def test_professions_say_when_a_rank_is_due_and_where_to_gather():
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              nodes={"Copper Vein": "M:1|400:120:30,40;17:80:50,50", "Tin Vein": "M:65|17:200:60,60"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.skills = { { 'Professions', true }, { 'Mining', false, false, 75, 0, 0, 75 }, { 'Skinning', false, false, 120, 0, 0, 150 } }
      GetNumSkillLines = function() return #MOCK.skills end
      GetSkillLineInfo = function(i) return unpack(MOCK.skills[i]) end""")
    assert [p.name for p in ns.MyProfessions().values()] == ["Mining", "Skinning"]
    assert ns.ProfessionLine().endswith("Train Journeyman Mining (75/75) (Details > Professions)|r")
    row = next(i for i in ns.ProfessionItems().values() if (i.title or "").startswith("Mining"))
    assert row.pill == "train" and "/gf" not in row.sub and row.click.startswith("Click: the arrow")
    node = ns.GatherNode("M", 75)
    assert node.name == "Tin Vein" and node.zones[1].area == 17                # 75: tin gives skill, copper's gone yellow
    assert ns.GatherNode("M", 40).name == "Copper Vein"
    # (2026-12-08: the counts are nodes up at once; the node with most up where you are, an orange one counting twice,
    # not the highest: Silver Vein, 75, is up at about 1 in 6 of its spots)
    ns.qdb.nodes["Silver Vein"] = "M:75|17:3:60,60"
    node = ns.GatherNode("M", 80)
    assert node.name == "Tin Vein" and node.zones[1].count == 200
    ns.qdb.nodes["Silver Vein"] = "M:75|17:150:60,60"
    assert ns.GatherNode("M", 95).name == "Silver Vein"   # (Tin yellow at 95: 200; Silver orange: 2 x 150)
    assert ns.GatherNode("M", 75).name == "Tin Vein"      # (both orange at 75: 200 to 150)
    ns.qdb.nodes["Silver Vein"] = "M:75|17:250:60,60"
    rows = [i for i in ns.ProfessionItems().values() if (i.title or "").find("Silver Vein") >= 0]
    assert rows and rows[0].sub.startswith("~250 up at once")
    items = list(ns.ProfessionItems().values())
    assert any("beasts up to level 24" in (i.sub or "") for i in items)        # skinning 120


def test_a_hand_in_ready_near_you_comes_first_on_the_route_or_not():
    # 2026-11-24 in game, the owner: "just went back to town and i have a bunch of quests that I could hand in but
    # instead it sends me back out?", and The Adventurer at Brakk (off the route) read "Drop"
    quests = {**DB["quests"], 777: _q("The Adventurer", 6, 10)}
    L, ns = boot_with_steps("z400 a100 c100 a101 c101 t100 t101", quests)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = true, objs = {} },
      { id = 777, title = 'The Adventurer', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.455, 0.505""")                                    # in camp, by Cliffwatcher Longhorn
    ns.GuideInvalidate()
    # (both at Cliffwatcher Longhorn, with the next part Pacify the Centaur opens there: one stop, 2026-11-25)
    first = ns.GuideSteps(3)[1]
    assert first.title == "Hand in and accept at Cliffwatcher Longhorn"
    assert sorted((d.k, d.q) for d in first.does.values()) == [("a", 101), ("t", 100), ("t", 777)]
    assert 777 not in {u.e.id for u in ns.GuideUnneeded().values()}          # done, its hand-in here: never "Drop"
    L.execute("MOCK.px, MOCK.py = 0.33, 0.39")                               # out at the scouts: the route's order,
    ns.GuideInvalidate()                                                     # the one off the route with this zone's
    titles = [s.title for s in ns.GuideSteps(5).values()]
    # (the one off the route right after the route's hand-in there: the same NPC, so the same stop, 2026-11-25)
    assert titles[0] == "Hand in and accept at Cliffwatcher Longhorn"


def test_an_item_in_your_bags_that_starts_a_quest_is_a_step_with_the_item_button():
    # 2026-11-24 in game, the owner: "do we have this item quest in there? or any item quests?" (the Dull Storm Orb)
    # (its hand-in on the route: 2026-11-25, one off the route isn't started, below)
    L, ns = boot_with_steps("z400 a100 c100 t100 t103")
    L.execute("""C_Container = C_Container or {}
      C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end
      C_Container.GetContainerItemID = function() return 5555 end
      C_Container.GetContainerItemQuestInfo = function() return { isQuestItem = true, questID = 103, isActive = false } end
      GetItemInfo = function(id) if id == 5555 then return 'Dull Storm Orb' end end""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Start Elsewhere: use Dull Storm Orb" and first.st.k == "use"
    assert ns.GuideButtonItem(first, True) == 5555
    L.execute("MOCK.log = { { id = 103, title = 'Elsewhere', complete = false, objs = {} } }")   # taken: gone
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.k != "use"


def test_an_item_that_starts_a_quest_off_the_route_isnt_a_step():
    # 2026-11-25, the play-through: Crystal in the Mountains, off the Fast route, was started from the bags and carried
    # to 60, the guide never sending you to hand it in
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("""C_Container = C_Container or {}
      C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end
      C_Container.GetContainerItemID = function() return 5555 end
      C_Container.GetContainerItemQuestInfo = function() return { isQuestItem = true, questID = 103, isActive = false } end
      GetItemInfo = function(id) if id == 5555 then return 'Dull Storm Orb' end end""")
    ns.GuideInvalidate()
    assert all(s.st.k != "use" for s in ns.GuideSteps(3).values())


def test_an_item_that_starts_a_quest_off_the_route_handed_in_here_is_a_step_and_then_its_hand_in():
    # 2026-12-11 in game, the owner at 27 in Ashenvale, the Befouled Water Globe from Tideress (a rare, so off the route):
    # "Why isn't this quest included". Nothing to do but hand it in, its NPC in the zone you're in: start it, then the
    # hand-in comes with this zone's steps (ns.GuideHandinsFirst). Elsewhere (Thork in the Barrens, above) it waits
    quests = {**DB["quests"], 141: _q("The Befouled Element", 27, None, finish=10)}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests)
    L.execute("""C_Container = C_Container or {}
      C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end
      C_Container.GetContainerItemID = function() return 16408 end
      C_Container.GetContainerItemQuestInfo = function() return { isQuestItem = true, questID = 141, isActive = false } end
      GetItemInfo = function(id) if id == 16408 then return 'Befouled Water Globe' end end""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Start The Befouled Element: use Befouled Water Globe" and first.st.k == "use"
    L.execute("MOCK.log = { { id = 141, title = 'The Befouled Element', complete = true, objs = {} } }")   # taken
    ns.GuideInvalidate()
    steps = list(ns.GuideSteps(5).values())
    assert all(s.st.k != "use" for s in steps)
    assert any(s.st.k == "t" and s.st.q == 141 for s in steps)            # and its hand-in, at Cliffwatcher Longhorn
    # one with something to do first isn't started off the route: the guide has no steps for its objectives
    quests2 = {**DB["quests"], 142: _q("Kill Things First", 27, None, finish=10, obj={"n": [20]})}
    L2, ns2 = boot_with_steps("z400 a100 c100 t100", quests2)
    L2.execute("""C_Container = C_Container or {}
      C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end
      C_Container.GetContainerItemID = function() return 7777 end
      C_Container.GetContainerItemQuestInfo = function() return { isQuestItem = true, questID = 142, isActive = false } end
      GetItemInfo = function(id) if id == 7777 then return 'Odd Note' end end""")
    ns2.GuideInvalidate()
    assert all(s.st.k != "use" for s in ns2.GuideSteps(3).values())


def test_an_item_that_starts_a_quest_you_cant_take_yet_waits_in_your_bags():
    # 2026-12-03 in game, the owner at level 18: "Start The Offering Stone: use Note Scrap" (level 23, needs 20; the
    # item too), so the game wouldn't take it
    quests = {**DB["quests"], 140: _q("The Offering Stone", 23, 10, req=20)}
    L, ns = boot_with_steps("z400 a100 c100 t100 t140", quests)
    L.execute("""C_Container = C_Container or {}
      C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end
      C_Container.GetContainerItemID = function() return 6666 end
      C_Container.GetContainerItemQuestInfo = function() return { isQuestItem = true, questID = 140, isActive = false } end
      GetItemInfo = function(id) if id == 6666 then return 'Note Scrap' end end
      MOCK.lvl = 18""")
    ns.GuideInvalidate()
    assert all(s.st.k != "use" for s in ns.GuideSteps(3).values())
    L.execute("MOCK.lvl = 20")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Start The Offering Stone: use Note Scrap" and first.st.k == "use"


INN_ONE = "1@H@Innkeeper One@400:40.5,45.5"            # (the hand-in town: "the Crossroads")
INN_TWO = "2@H@Innkeeper Two@400:45.0,85.0"            # (a town the route passes once: "Camp Taurajo")


def _inn_boot(inns=INN_ONE, at=(0.405, 0.455), maps=None):
    """Thousand Needles 5,000 yards across (a trip out is far enough for the hearth), you at an inn"""
    db = dict(DB, maps=maps or {400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, svc={"inn": inns})
    wide = "\nC_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 5000, y = (1 - v.x) * 5000 } end\n"
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + wide)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute(f"MOCK.px, MOCK.py = {at[0]}, {at[1]}")
    return L, ns


def _inn_route(L, ns, *steps):
    """the route ahead, as Guide.lua leaves it for Travel.lua (ns.guideOrder): (kind, x, y) in Thousand Needles"""
    rows = ",".join(f"{{ st = {{ k = '{k}', q = {900 + i} }}, where = {{ area = 400, x = {x}, y = {y} }} }}"
                    for i, (k, x, y) in enumerate(steps))
    L.eval("function(ns) ns.guideOrder = {" + rows + "} end")(ns)


def _set_home(L, ns, x, y, area=400, used=None):
    L.eval("function(ns, x, y, a, u) ns.db.travel = ns.db.travel or {}; ns.db.travel[ns.PlayerName()] = { fp = {}, nodes = {},"
           " home = { map = 1441, x = x, y = y, area = a, used = u } } end")(ns, x, y, area, used)


def test_an_inn_is_offered_as_home_when_the_route_comes_back_to_it_from_afar():
    # 2026-11-24 in game, the owner: "razor hill didnt come up as a home suggestion"; 2026-12-05: "it needs to be a
    # tactical usage": home only where the hearth back gets used, the hand-ins by the inn after a trip out
    L, ns = _inn_boot()
    _inn_route(L, ns, ("a", 41, 46), ("c", 80, 85), ("t", 41, 46))
    home = ns.HomeStep(14, 400)
    assert home and home.special.title == "Make this inn your home"
    assert "hearthing saves ~" in home.special.why
    _inn_route(L, ns, ("a", 41, 46), ("c", 50, 55), ("t", 41, 46))
    assert ns.HomeStep(14, 400) is None                                       # a trip a walk away: the hearth's no use
    _inn_route(L, ns, ("a", 41, 46), ("c", 80, 85), ("c", 81, 86))
    assert ns.HomeStep(40, 400) is None                                       # many steps, never back: no use either
    _inn_route(L, ns, ("a", 41, 46), ("c", 80, 85), ("t", 41, 46))
    L.execute("GetBindLocation = function() return 'Razor Hill' end; GetSubZoneText = function() return 'Razor Hill' end")
    assert ns.HomeStep(14, 400) is None                                       # it's your home already



def test_skipping_the_inn_sticks_though_its_answer_was_remembered():
    # 2026-12-05 in game, the owner at Innkeeper Wiley: "Skipped making this inn my home... and it wont skip" (the rule's
    # memo gave the step back after Skip)
    L, ns = _inn_boot()
    _inn_route(L, ns, ("a", 41, 46), ("c", 80, 85), ("t", 41, 46))
    home = ns.HomeStep(14, 400)
    assert home
    ns.TravelSkip(home.special.skipKey)
    assert ns.HomeStep(14, 400) is None


def test_no_home_at_an_inn_the_route_only_passes():
    # 2026-12-05 in game, the owner, flown to Camp Taurajo for one hand-in from the Crossroads and asked to bind there:
    # the route goes back north, its hand-ins at the other inn. That inn is the one offered, when you're at it
    L, ns = _inn_boot(INN_ONE + "#" + INN_TWO, at=(0.45, 0.85))
    route = (("t", 45.5, 85.5), ("c", 40, 60), ("t", 41, 46), ("c", 80, 15), ("t", 41, 46))
    _inn_route(L, ns, *route)
    assert ns.HomeStep(20, 400) is None                                       # at Taurajo: never back to it
    L.execute("MOCK.px, MOCK.py = 0.405, 0.455")
    _inn_route(L, ns, *route[2:])
    home = ns.HomeStep(20, 400)
    assert home and home.special.where.who == "Innkeeper One"                 # at the Crossroads: the hand-in town


def test_no_new_home_before_your_homes_hearth_has_had_its_use():
    # 2026-12-05 in game, the owner: "I was just told to make my inn at camp taurajo, and now its saying cross roads with
    # no useage of the stone in between". Not while your home's never been hearthed to and the route's still by it;
    # once it has, or once the route has left it for good, the new inn is offered
    L, ns = _inn_boot(INN_ONE + "#" + INN_TWO, at=(0.45, 0.85))
    _set_home(L, ns, 40.5, 45.5)                                              # home at the Crossroads, never used
    back = (("a", 45.5, 85.5), ("c", 80, 95), ("t", 45.5, 85.5), ("c", 41, 50), ("t", 41, 46))
    _inn_route(L, ns, *back)
    assert ns.HomeStep(20, 400) is None                                       # the route's back by your home
    L.execute("MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', 'cast', 8690)")
    L.eval("function(ns) ns.db.travel[ns.PlayerName()].hearthAt = nil end")(ns)   # (the stone ready again, for the test)
    assert ns.HomeOf().used == 1
    _inn_route(L, ns, *back)
    assert ns.HomeStep(20, 400)                                               # hearthed to once: free
    _set_home(L, ns, 40.5, 45.5)
    _inn_route(L, ns, *back[:3])
    assert ns.HomeStep(20, 400)                                               # never used, but left for good: free


def test_no_new_home_while_your_homes_hearth_has_a_use_first():
    L, ns = _inn_boot(INN_ONE + "#" + INN_TWO, at=(0.45, 0.85))
    _set_home(L, ns, 40.5, 45.5, used=1)
    # out north, back to the hand-ins at home (its use), then a trip that would come back to Taurajo
    _inn_route(L, ns, ("c", 80, 20), ("t", 41, 46), ("c", 80, 95), ("t", 45.5, 85.5))
    assert ns.HomeStep(20, 400) is None
    _inn_route(L, ns, ("a", 45.5, 85.5), ("c", 80, 95), ("t", 45.5, 85.5), ("c", 80, 20), ("t", 41, 46))
    assert ns.HomeStep(20, 400)                                               # Taurajo's use comes first: offered


def test_no_home_when_the_stone_wont_be_ready_for_the_trip_back():
    L, ns = _inn_boot()
    _inn_route(L, ns, ("a", 41, 46), ("c", 80, 85), ("t", 41, 46))
    L.execute("C_Container = C_Container or {}; C_Container.GetItemCooldown = function() return 1, 3600 end; MOCK.gametime = 1")
    assert ns.HomeStep(14, 400) is None                                       # back in ~10 min, the stone in an hour


def test_mount_money_stops_to_farm_for_the_level_60_mount_only():
    # 2026-11-24, the owner: the gold path is "to help players get their level 40 and 60 mount money"; "Farm stops when
    # behind"; since 2026-11-25 the Mount money toggle on either route. 2026-12-14, the owner: "go with option 1": no farm
    # stops for the level 40 mount (with the stops played, an hour at 35-39 bought riding a level sooner at best; posting
    # your loot gets you riding at 40), and for the level 60 one from 60 only
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              farms={"H": {35: [{"npc": 4528, "name": "Whirlwind Shredder", "gph": 60000, "area": 400,
                                 "spots": [(41.0, 46.0), (42.0, 47.0)]},
                                {"npc": 4129, "name": "Sawtooth Crocolisk", "gph": 40000, "skin": 50000, "area": 400,
                                 "spots": [(30.0, 30.0)]}]}},
              nodes={"Iron Deposit": "M:125|400:30:55,55"}, nodeGph={"Iron Deposit": 120000}, zoneLevel={400: 35})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); GetMoney = function() return 400000 end")
    assert all(ns.FarmDue(lv, True) is None for lv in (30, 35, 37, 39))     # 40g of 100g at 35-39: none
    L.execute("GetMoney = function() return 2000000 end")
    assert all(ns.FarmDue(lv, True) is None for lv in (55, 57, 59))         # 200g of 1,000g: none till 60
    f = ns.FarmDue(60, True)                                                # at 60: the epic mount's 1,000g
    assert f and "level 60 mount" in f.why and f.where.who == "Whirlwind Shredder"
    assert ns.FarmDue(60, False) is None                                    # Mount money off: none
    L.execute("GoldfangDB.settings.goal60 = 1500000")                        # (set lower: you have it)
    assert ns.FarmDue(60, True) is None
    L.execute("GoldfangDB.settings.goal60 = nil")
    # what your bags would fetch on the auction house counts as yours
    L.execute("local ns = ...; ns.BagsForAH = function() return {}, 9000000 end", ns)
    assert ns.FarmDue(60, True) is None
    L.execute("local ns = ...; ns.BagsForAH = function() return {}, 0 end", ns)
    # gathering and skinning (2026-11-24, the owner: "add gathering to the farm stops"): what you can do
    L.execute("""ns_prof = {}
      GetNumSkillLines = function() return #ns_prof end
      GetSkillLineInfo = function(i) return ns_prof[i][1], false, nil, ns_prof[i][2], nil, nil, 300 end""")
    L.execute("ns_prof = { { 'Skinning', 200 } }")
    f = ns.FarmFor(37)
    assert f.name == "Sawtooth Crocolisk" and f.skin and f.gph == 90000      # a skinner: the crocs, skinned
    L.execute("ns_prof = { { 'Skinning', 200 }, { 'Mining', 150 } }")
    assert ns.FarmFor(37).name == "Iron Deposit"
    L.execute("ns_prof = { { 'Mining', 100 } }")                                # (can't mine iron yet)
    assert ns.FarmFor(37).name == "Whirlwind Shredder"


def test_a_farm_stop_lasts_about_an_hour_and_one_a_day_at_60():
    # 2026-11-29, the owner: "yes switch them, cap at an hour": a stop ends after an hour at the spot or an hour's worth
    # made; at 60, one a day
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              farms={"H": {35: [{"npc": 4528, "name": "Whirlwind Shredder", "gph": 60000, "area": 400,
                                 "spots": [(41.0, 46.0)]}]}}, zoneLevel={400: 35})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("GetMoney = function() return 2000000 end; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.lvl = 60")
    f = ns.FarmDue(60, True)
    assert f and f.title == "Farm Whirlwind Shredder for your mount (about an hour)"
    # (its shortfall is the Gold tab's, on a character with no pace measured yet too: "~32g short" beside "~26g short", 2026-12-24)
    L.eval("function(ns) local was = ns.MountProgress; ns.MountProgressWas = was; ns.MountProgress = function() local m = {} for k, v in pairs(was()) do m[k] = v end m.plan, m.measured, m.level, m.short = true, false, 60, 260300 return m end end")(ns)
    assert "~26g 03s short for your level 60 mount" in ns.FarmDue(60, True).why
    L.execute("local ns = ...; ns.MountProgress = ns.MountProgressWas", ns)
    # at the spot: the clock starts
    L.execute("C_Map.GetBestMapForUnit = function() return 1441 end")
    ns.session.farmRun = None
    L.eval("function(ns) ns.YardsBetween = function() return 50 end end")(ns)
    f = ns.FarmDue(60, True)
    assert ns.session.farmRun and "60 min left" in f.sub
    ns.session.farmRun.t = ns.session.farmRun.t - 3600                         # an hour there: done
    assert ns.FarmDue(60, True) is None
    assert ns.FarmDue(60, True) is None                                         # not again today
    ns.FarmDoneReset()
    assert ns.FarmDue(60, True) is not None                                     # (another day)


def test_the_mount_line_takes_the_companions_figures_and_what_you_made_since():
    # 2026-12-05, the review: the companion's figures are from your last logout; 10g made since login counts
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.execute("GetMoney = function() return 1000000 end; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.session.startMoney = 1000000
    me = ns.PlayerName()
    L.eval("function(ns, me) ns.data.plan = ns.data.plan or {}; ns.data.plan.advice = { [me] = { goal = { goalLevel = 40, "
           "target = 1340000, total = 1000000, projected = 1190000, short = 150000 } } } end")(ns, me)
    L.execute("MOCK.lvl = 37; GetMoney = function() return 1100000 end")
    m = ns.MountProgress()
    assert m.have == 1100000 and m.short == 50000
    assert ns.FarmDue(37, True) is None                                         # (no stops before 40, whatever's short)

def test_a_quest_with_nothing_to_do_but_the_hand_in_is_ready_and_never_offered_to_drop():
    # 2026-11-24 in game: A Simmering Storm ("bring the orb to Rezlak") has no objectives and the game never calls it
    # complete; it read "Drop ... not on Goldfang's route" with Rezlak in the same zone
    quests = {**DB["quests"], 778: _q("A Simmering Storm", 26, 10)}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests)
    L.execute("""MOCK.log = { { id = 778, title = 'A Simmering Storm', complete = false, objs = {} },
      { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }""")
    ns.GuideInvalidate()
    titles = [s.title for s in ns.GuideSteps(4).values()]
    assert "Hand in A Simmering Storm" in titles and "Hand in Pacify the Centaur" not in titles   # (100 has objectives)
    assert 778 not in {u.e.id for u in ns.GuideUnneeded().values()}


def test_an_objective_nowhere_in_the_data_is_where_its_quest_is_handed_in():
    # 2026-11-24 in game, the owner: "the guide had me hand in my warlock quest and then the next step is to go quest
    # elsewhere when the next warlock quest is right where the hand in is" (The Binding: a voidwalker you summon there)
    npcs = {**DB["npcs"], 30: {"name": "Summoned Voidwalker", "min": 10, "max": 10, "zone": 400, "f": None, "spawns": {}}}
    quests = {**DB["quests"], 779: _q("The Binding", 10, 10, obj={"n": [30]})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a779 c779 t779"}, quests=quests, npcs=npcs)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.log = { { id = 779, title = 'The Binding', complete = false, objs = { { text = 'Summoned Voidwalker slain: 0/1', done = false } } } }")
    w = ns.GuideWhere(L.eval("{ k = 'c', q = 779 }"), L.eval("MOCK.log[1]"))
    assert w and w.area == 400 and round(w.x, 1) == 45.7 and round(w.y, 1) == 50.7   # at Cliffwatcher, where it's handed in


def test_an_item_the_game_calls_something_else_still_points_at_what_drops_it():
    # 2026-11-29 in game: Kolkar Leaders' "Kodobane's Head 0/1" is the data's "Barak's Head"; no objective named it, so
    # the step pointed at Regthar Deathgate, the giver, and as the nearest it took the Centaur Bracers step with it
    npcs = {**DB["npcs"], 31: {"name": "Barak Kodobane", "min": 19, "max": 19, "zone": 400, "f": None, "spawns": {400: [(20.0, 70.0)]}},
            32: {"name": "Kolkar Wrangler", "min": 12, "max": 13, "zone": 400, "f": None,
                 "spawns": {400: [(30.0 + i, 60.0 + i) for i in range(8)]}},
            33: {"name": "Warlord Krom'zar", "min": 20, "max": 20, "zone": 400, "f": None, "spawns": {400: [(45.0, 50.0)]}}}
    items = {**DB["items"], 40: {"name": "Barak's Head", "n": [31], "o": None}, 41: {"name": "Centaur Bracers", "n": [33, 32, 31], "o": None}}
    quests = {**DB["quests"], 850: _q("Kolkar Leaders", 14, 10, obj={"i": [40]}), 855: _q("Centaur Bracers", 14, 10, obj={"i": [41]})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a850 a855 c850 c855 t850 t855"}, quests=quests, npcs=npcs, items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.log = { { id = 850, title = 'Kolkar Leaders', complete = false, objs = { { text = "Kodobane's Head: 0/1", done = false } } },
      { id = 855, title = 'Centaur Bracers', complete = false, objs = { { text = 'Centaur Bracers: 0/15', done = false } } } }""")
    w = ns.GuideWhere(L.eval("{ k = 'c', q = 850 }"), L.eval("MOCK.log[1]"))
    assert w and w.who == "Barak Kodobane" and not w.near
    best = ns.GuideGroupText(L.eval("""{ { st = { k = 'c', q = 850 }, where = { area = 400, x = 45.7, y = 50.7, who = 'Cliffwatcher Longhorn', near = true } },
      { st = { k = 'c', q = 855 } } }"""), L.eval("{ [850] = MOCK.log[1], [855] = MOCK.log[2] }"))[2]
    assert best and best.who != "Cliffwatcher Longhorn"                     # a giver's spot only when nothing else has one
    # (and not an event boss with one spot by the giver, when every centaur drops them)
    L.execute("C_Map.GetPlayerMapPosition = function() return { GetXY = function() return 0.457, 0.507 end } end")
    w = ns.GuideWhere(L.eval("{ k = 'c', q = 855 }"), L.eval("MOCK.log[2]"))
    assert w and w.who == "Kolkar Wrangler"


def test_a_class_quest_from_several_trainers_is_taken_from_the_one_on_your_map():
    # 2026-11-28, the play-through: an Orc warrior in Razor Hill was sent to Thunder Bluff for Veteran Uzzek, its first
    # giver of four, with Tarshaw Jaggedscar 300 yards off
    npcs = {**DB["npcs"], 61: {"name": "Torm Ragetotem", "min": 50, "max": 50, "zone": 17, "f": "H", "spawns": {17: [(57.2, 87.4)]}},
            62: {"name": "Tarshaw Jaggedscar", "min": 43, "max": 43, "zone": 400, "f": "H", "spawns": {400: [(42.0, 46.0)]}}}
    quests = {**DB["quests"], 790: _cq("Veteran Uzzek", 10, 61, start={"n": [61, 62]}),
              791: _q("Two Givers", 10, 61, start={"n": [61, 62]})}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests, npcs)
    w = ns.GuideWhere(L.eval("{ k = 'a', q = 790, cls = 1 }"))
    assert w and w.area == 400 and w.who == "Tarshaw Jaggedscar"
    w = ns.GuideWhere(L.eval("{ k = 'a', q = 791 }"))
    assert w and w.area == 17 and w.who == "Torm Ragetotem"   # (other quests: the first, as before)


def test_the_gold_at_60_is_set_in_settings_or_with_gf_goal60():
    # 2026-11-24, the owner: "yes do both" (a Settings row for the 1,000g at 60)
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("SlashCmdList.GOLDFANG('goal60 800g')")
    assert L.eval("GoldfangDB.settings.goal60") == 8000000
    assert ns.MountTargets()[2].gold == 8000000
    L.execute("SlashCmdList.GOLDFANG('goal60 nonsense')")
    assert L.eval("GoldfangDB.settings.goal60") == 8000000                  # (kept)


def test_a_hand_in_on_the_way_to_the_next_step_comes_first():
    # 2026-11-24 in game, the owner: "why is it not sending me to the hand-in again?": a hand-in 260 yards off, on the way
    # to a step 1,280 yards off, came after it
    quests = {**DB["quests"], 780: _q("Lost But Not Forgotten", 26, 10, finish=21)}   # (handed in to the spy, 15, 30)
    L, ns = boot_with_steps("z400 a100 c100 t780", quests)
    L.execute("""MOCK.log = { { id = 780, title = 'Lost But Not Forgotten', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.05, 0.10""")                                    # the spy on the way to Cliffwatcher (45.7, 50.7)
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Hand in Lost But Not Forgotten"
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")                              # the other way: the route's order
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Accept Pacify the Centaur"


def test_in_a_camp_the_deepest_target_comes_first_with_the_rest_on_the_way():
    # 2026-11-24 in game, the owner: "the guide should route me to the most difficult of them or the deepest one so I can
    # kill the mobs on the way but yours is having me kill the mobs as the prio" (Tiragarde Keep: Lieutenant Benedict
    # inside, sailors all round it)
    sailors = [(50.0 + dx, 60.0 + dy) for dx in (-3, 0, 3) for dy in (-3, 0, 3)]
    npcs = {**DB["npcs"], 40: {"name": "Kul Tiras Sailor", "min": 5, "max": 6, "zone": 400, "f": None, "spawns": {400: sailors}},
            41: {"name": "Lieutenant Benedict", "min": 8, "max": 8, "zone": 400, "f": None, "spawns": {400: [(54.0, 64.0)]}}}
    quests = {**DB["quests"], 790: _q("Vanquish the Betrayers", 7, 10, obj={"n": [40, 41]}, counts={40: 10, 41: 1})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a790 c790 t790"}, quests=quests, npcs=npcs)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.lvl = 8; MOCK.log = { { id = 790, title = 'Vanquish the Betrayers', complete = false, objs = {
        { text = 'Kul Tiras Sailor slain: 3/10', finished = false }, { text = 'Lieutenant Benedict slain: 0/1', finished = false } } } }
      MOCK.px, MOCK.py = 0.46, 0.56""")                                     # at the edge of the camp
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    # (the sailors are done there too: listed after him, 2026-11-25)
    assert first.title == "Kill Lieutenant Benedict, Kill Kul Tiras Sailor · 3/10"
    assert first.sub.startswith("Vanquish the Betrayers")
    assert first.where.who == "Lieutenant Benedict" and "kill Kul Tiras Sailor on the way" in first.sub
    # Benedict done: the sailors, the nearest of them
    L.execute("MOCK.log[1].objs[2].finished = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Kill Kul Tiras Sailor (Vanquish the Betrayers) · 3/10"


def test_an_item_from_many_mobs_isnt_a_camp_target_because_one_of_them_is_rare():
    # 2026-11-24, the play-through: A Solvent Spirit's Makrura eyes drop from crawlers on the beach by Sen'jin and from a
    # Corrupted Surf Crawler with two spots up the coast; the camp rule sent you 1,840 yards to those two
    beach = [(62.0 + dx, 70.0 + dy) for dx in (-2, 0, 2) for dy in (-2, 0, 2)]
    npcs = {**DB["npcs"], 42: {"name": "Surf Crawler", "min": 5, "max": 6, "zone": 400, "f": None, "spawns": {400: beach}},
            43: {"name": "Corrupted Surf Crawler", "min": 6, "max": 6, "zone": 400, "f": None, "spawns": {400: [(64.0, 74.0)]}}}
    items = {**DB["items"], 44: {"name": "Intact Makrura Eye", "n": [42, 43], "o": None}}
    quests = {**DB["quests"], 791: _q("A Solvent Spirit", 7, 10, obj={"i": [44]}, counts={44: 4})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a791 c791 t791"}, quests=quests, npcs=npcs, items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.lvl = 8; MOCK.log = { { id = 791, title = 'A Solvent Spirit', complete = false, objs = {
        { text = 'Intact Makrura Eye: 0/4', finished = false } } } }
      MOCK.px, MOCK.py = 0.58, 0.66""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.where.who == "Surf Crawler" and "on the way" not in first.sub


def test_a_flight_is_offered_only_to_a_flight_path_youve_shown_you_know():
    # 2026-11-24 in game, the owner: "guide is suggesting me to fly to the barrens but I have not unlocked it on this
    # character": Forever's isUndiscovered read false for the Crossroads
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("""C_TaxiMap = { GetTaxiNodesForMap = function(map)
        if map == 1441 then return { { name = 'Thousand Needles', position = { x = 0.457, y = 0.507 }, isUndiscovered = false } } end
        if map == 1413 then return { { name = 'Crossroads', position = { x = 0.515, y = 0.303 }, isUndiscovered = false } } end
        return {} end }""")
    ns.GuideInvalidate()
    titles = [s.title for s in ns.GuideSteps(3).values()]
    assert not any(t.startswith("Fly to") for t in titles)                 # the game says so, but you've shown nothing


def test_the_inn_you_made_home_isnt_offered_again_whatever_area_it_was_saved_under():
    # 2026-11-24 in game, the owner: "I already made this in my home" (Ratchet saved under its own area, 1717)
    L, ns = _inn_boot()
    _inn_route(L, ns, ("a", 41, 46), ("c", 80, 85), ("t", 41, 46))
    assert ns.HomeStep(14, 400)                                             # (and this character's travel store made)
    L.eval("function(ns) for _, t in pairs(ns.db.travel) do t.home = { map = 1441, x = 40.6, y = 45.3, area = 1717 } end end")(ns)
    assert ns.HomeStep(14, 400) is None                                     # your home, under another area id



def test_no_second_inn_in_your_homes_zone_when_the_home_was_saved_under_another_area_on_its_map():
    # 2026-12-05 in game, the owner: "I was just told to make my inn at camp taurajo, and now its saying cross roads with
    # no useage of the stone in between": the home was kept as area 1717 (the first of several on the Barrens map), so
    # "your home is in this zone" (17) never held. The home's area is the guide's own for its map now, on every read
    L, ns = _inn_boot(INN_ONE + "#" + INN_TWO, at=(0.45, 0.85), maps={400: 1441, 1717: 1441, 17: 1413})
    _inn_route(L, ns, ("a", 45.5, 85.5), ("c", 80, 95), ("t", 45.5, 85.5), ("c", 41, 50), ("t", 41, 46))
    assert ns.HomeStep(14, 400)                                             # no home yet: offered
    L.eval("function(ns) for _, t in pairs(ns.db.travel) do t.home = { map = 1441, x = 40.6, y = 45.3, area = 1717 } end end")(ns)
    assert ns.HomeStep(14, 400) is None                                     # home's at the first inn, this zone
    assert ns.HomeOf().area == 400


def test_with_the_routes_quests_all_done_short_of_60_it_says_grind_a_level():
    # 2026-11-25, the play-through: every race ran out of route at 56 and the guide went blank
    quests = {**DB["quests"], 130: _q("Long Done", 20, 10)}
    L, ns = boot_with_steps("z400 a130 t130", quests)                     # level 26, the one quest done
    L.execute("MOCK.done = { [130] = true }"); ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Grind to level 27" and "route's quests are done" in first.why


def test_a_route_quest_youve_passed_over_turns_a_spare_quest_on():
    # 2026-11-25, the play-through: an Orc warlock on Fast passed over dozens of the route's quests by 35 and ground 14
    # levels, the route's spare quests all off (they made up only dungeon and group quests left out)
    quests = {**DB["quests"], 103: {**DB["quests"][103], "lvl": 39, "req": 30}, 104: _q("Still To Do", 40, 10, xp=4000)}
    L, ns = boot_with_steps("z400 a100 c100 t100 a104 t104 s103 a103 t103", quests)
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                                   # at 26: Pacify the Centaur, the spare off
    L.execute("UnitLevel = function() return 40 end")                       # at 40 it's grey and was never done:
    ns.GuideInvalidate()                                                     # its XP is owed
    assert 103 in [x.st.q for x in ns.GuideSteps(5).values()]
    L.execute("MOCK.done = { [100] = true }")                               # done after all: nothing owed
    ns.GuideInvalidate()
    assert [x.st.q for x in ns.GuideSteps(5).values()] == [104]
    # (not every spare of your level when the route has nothing else for you: tried, 2026-11-25, and the play-through
    # flew to them across the map, 3 to 5 h slower to 60 than grinding where you are)
    L.execute("MOCK.done = { [100] = true, [104] = true }")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.k == "grind"


def test_an_item_quest_its_own_objectives_drop_is_sent_to_before_its_in_your_log():
    # 2026-11-25, the play-through: The Offering Stone starts from a Note Scrap the Ravenclaws it's for drop; its
    # objectives step waited for it to be in your log and nothing sent you to them
    quests = {**DB["quests"], 105: {"name": "Scout's Secret", "lvl": 25, "req": 20, "zone": 400, "next": None,
                                    "start": {"n": [], "o": [], "i": [31]}, "finish": {"n": [10], "o": [], "i": []},
                                    "obj": {"i": [31]}, "counts": {31: 1}, "xp": 1500, "pre": None, "pre1": None},
              106: {"name": "Lost Letter", "lvl": 25, "req": 20, "zone": 400, "next": None,
                    "start": {"n": [], "o": [], "i": [32]}, "finish": {"n": [10], "o": [], "i": []},
                    "obj": {"n": [21]}, "counts": {21: 1}, "xp": 1500, "pre": None, "pre1": None}}
    items = {**DB["items"], 31: {"name": "Scout's Orders", "n": [20], "o": None},
             32: {"name": "Lost Letter", "n": [20], "o": None}}               # (106's from mobs not its own)
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 c105 t105 c106 t106"}, quests=quests, items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.GuideInvalidate()
    steps = list(ns.GuideSteps(5).values())
    assert [s.st.q for s in steps] == [105]
    assert steps[0].title == "Kill Galak Scout for Scout's Orders (starts Scout's Secret)"


def test_before_you_head_out_it_says_repair_sell_greys_and_mind_your_bags():
    # 2026-11-25 in game, the owner: "Maybe suggest selling Greys / managing bag space and repairs too?"
    L, ns = _svc_boot({"repair": [10], "general": [10]})
    L.execute("""C_Container.GetContainerNumFreeSlots = function(bag) return bag == 0 and (MOCK.free or 10) or 0 end
      GetInventoryItemDurability = function(slot) if slot == 5 then return MOCK.worn or 100, 100 end end
      MOCK.quality = { [9001] = 0, [9002] = 0, [9003] = 0 }
      MOCK.counts[9001], MOCK.counts[9002], MOCK.counts[9003] = 1, 2, 1""")
    L.eval("""function(ns) ns.data.items = ns.data.items or {}
      ns.data.items[9001], ns.data.items[9002], ns.data.items[9003] = { v = 25 }, { v = 10 }, { v = 5 } end""")(ns)
    line = ns.RestockLine()[0]
    assert line.startswith("Sell 3 grays (50c) at Cliffwatcher Longhorn")           # 25 + 2 x 10 + 5
    L.execute("MOCK.worn = 40")
    line = ns.RestockLine()[0]
    assert line.startswith("Repair (gear at 40%) and sell 3 grays (50c) at Cliffwatcher Longhorn")
    L.execute("MOCK.quality = {}; MOCK.worn = 30")
    assert ns.RestockLine()[0].startswith("Repair (gear at 30%) at Cliffwatcher Longhorn")
    # far from any vendor: nothing, unless the bags are nearly full
    L.execute("MOCK.worn = 100; MOCK.quality = { [9001] = 0 }; MOCK.px, MOCK.py = 0.9, 0.9; MOCK.free = 2")
    assert ns.RestockLine()[0] == "2 bag slots left: sell 1 gray at the next vendor"
    L.execute("MOCK.free = 6")
    assert ns.RestockLine() is None
    # by a mailbox with things for the AH, and a bank character: mail them (the owner: "Can also suggest mailing
    # anything for the ah to the bank alt?")
    L2, ns2 = _svc_boot({"mail": [10]})
    L2.execute("""C_Container.GetContainerNumFreeSlots = function() return 10 end
      MOCK.quality = { [9101] = 1, [9102] = 1, [9103] = 1 }
      MOCK.counts[9101], MOCK.counts[9102], MOCK.counts[9103] = 5, 5, 5
      GoldfangDB.roles = { ['Vault Ember'] = 'bank' }""")
    L2.eval("""function(ns) ns.data.items = ns.data.items or {}
      for i = 9101, 9103 do ns.data.items[i] = { p = 200, v = 5 } end end""")(ns2)
    assert ns2.RestockLine()[0].startswith("Mail 3 AH items to Vault Ember (~28s 50c) at the mailbox")   # 3 x 5 x 190


def _eastern_kingdoms(L, stv_off=20000):
    """Tirisfal (1420) and Stranglethorn (1434) on one continent, Stranglethorn stv_off yards east; you in Tirisfal"""
    L.execute(f"""C_Map.GetBestMapForUnit = function() return 1420 end
      C_Map.GetWorldPosFromMapPos = function(map, v)
        if map == 1420 or map == 1434 then return 2, {{ x = v.x * 1000 + (map == 1434 and {stv_off} or 0), y = v.y * 1000 }} end
        return 1, {{ x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 }} end""")
    ns_ = L.globals()
    ns_.MOCK.px, ns_.MOCK.py = 0.60, 0.58     # (beside the Undercity zeppelin tower)


def _down_south(monkeypatch, stv_off=20000, flight=None):
    monkeypatch.setitem(DB["npcs"], 14, {"name": "Grom Giver", "min": 30, "max": 30, "zone": 33, "f": "H",
                                         "spawns": {33: [(33.0, 30.0)]}})
    monkeypatch.setitem(DB["zones"], 33, "Stranglethorn Vale")
    quests = {**DB["quests"], 154: _q("Down South", 26, 14, zone=33)}
    L, ns = _travel_boot("z33 a154 t154", quests, flight or {}, far_barrens=False)
    asked(L, ns)
    _eastern_kingdoms(L, stv_off)
    ns.GuideInvalidate()
    return L, ns


def test_the_horde_takes_the_undercity_zeppelin_to_stranglethorn_when_its_quicker_than_going_overland(monkeypatch):
    # 2026-11-26, the play-through: Hillsbrad to Stranglethorn was 53 min on foot; the zeppelin from Undercity's tower
    # lands at Grom'gol, both docks on the one continent, so the "another continent" dock step never offered it
    L, ns = _down_south(monkeypatch)
    first = ns.GuideSteps(3)[1]
    assert first.title == "Take the zeppelin to Grom'gol" and first.why.startswith("Zeppelin ~4 min (to Grom'gol) · or walk ~")
    assert first.where.area == 85
    # a step the walk gets to sooner: no zeppelin
    L, ns = _down_south(monkeypatch, stv_off=-300)
    assert "zeppelin" not in ns.GuideSteps(3)[1].title


def test_on_the_zeppelin_no_other_travel_step_until_you_land(monkeypatch):
    # 2026-11-26 review: worked out afresh over the sea, the step pointed back at the tower behind you, then offered a
    # flight or the hearth in mid-air
    L, ns = _down_south(monkeypatch)
    assert ns.GuideSteps(3)[1].title == "Take the zeppelin to Grom'gol"       # (at the tower: taken)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 33, x = 32, y = 30, name = "Grom'gol" }}
      MOCK.counts[6948] = 1; GetItemCooldown = function() return 0, 0 end""")
    L.execute("MOCK.px, MOCK.py = 10.0, 0.45")                               # (over the sea)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Accept Down South"
    L.execute("MOCK.px, MOCK.py = 20.30, 0.30")                              # (landed at Grom'gol)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Accept Down South"
    # at the tower, then the guide's next step is another: not held back (the hold is for that crossing's step)
    L, ns = _down_south(monkeypatch)
    assert ns.GuideSteps(3)[1].title == "Take the zeppelin to Grom'gol"
    L.eval("function(ns) ns.TravelSteps({ area = 85, x = 10, y = 10 }) end")(ns)   # (another target: forgotten)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 33, x = 32, y = 30, name = "Grom'gol" }}
      MOCK.counts[6948] = 1; GetItemCooldown = function() return 0, 0 end""")
    L.execute("MOCK.px, MOCK.py = 10.0, 0.45")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Hearth to Grom'gol"     # (worked out afresh, not held)


def test_a_ready_hearth_to_grom_gol_beats_the_zeppelin(monkeypatch):
    # 2026-11-26 review: home at Grom'gol and the hearth ready, it said the zeppelin
    L, ns = _down_south(monkeypatch)
    L.execute("MOCK.px, MOCK.py = 0.30, 0.58")    # (in Tirisfal, away from the tower: nothing taken)
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 33, x = 32, y = 30, name = "Grom'gol" }}
      MOCK.counts[6948] = 1; GetItemCooldown = function() return 0, 0 end""")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Hearth to Grom'gol"


def test_a_flight_to_the_dock_when_one_you_know_gets_you_there_sooner(monkeypatch):
    # 2026-11-26, the play-through: walking to the docks was a large part of the 25-35 gap (every race 1.2-3.9 h to 60)
    monkeypatch.setitem(DB["npcs"], 15, {"name": "Tower Flier", "min": 30, "max": 30, "zone": 14, "f": "H",
                                         "spawns": {14: [(50.0, 15.0)]}})
    monkeypatch.setitem(DB["npcs"], 16, {"name": "South Flier", "min": 30, "max": 30, "zone": 14, "f": "H",
                                         "spawns": {14: [(50.0, 95.0)]}})
    quests = {**DB["quests"], 150: _q("Over the Sea", 26, 11, zone=33)}
    L, ns = _travel_boot("z17 a150 t150", quests, {"flight": [15, 16]}, far_barrens=False,
                         other_continent=[1413, 1434, 1420])
    asked(L, ns)
    L.execute("""C_Map.GetBestMapForUnit = function() return 1411 end
      C_Map.GetWorldPosFromMapPos = function(map, v)
        if map == 1411 then return 1, { x = v.x * 10000, y = v.y * 10000 } end
        return 2, { x = v.x * 1000, y = v.y * 1000 } end
      MOCK.px, MOCK.py = 0.50, 0.94""")
    L.execute("GoldfangDB.settings.learn = false")
    for npc in (15, 16):
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title.startswith("Fly to") and first.special.to.who == "Tower Flier"
    assert "on the way to the zeppelin" in first.why
    # skipped: the crossing itself, not nothing (2026-11-26 review)
    L.execute("GoldfangDB.settings.guideTravel = true")
    ns.TravelSkip(first.special.skipKey)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("Take the zeppelin to")
    # at the tower: the zeppelin
    L.execute("MOCK.px, MOCK.py = 0.505, 0.14")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("Take the zeppelin to")


def test_the_target_buttons_macro_keeps_its_star_within_the_games_255_characters():
    # 2026-11-27 in game, the owner: "auto marker is not working anymore" (five names pushed the star's line past 255)
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("""local ns = ...; ns.GuideTargetNames = function() return { 'Rattlecage Skeleton Champion', 'Young Scavenger Of The Field',
      'Duskbat Matriarch Of Brill', 'Vile Fin Muckdweller Elder', 'Scarlet Zealot Convert Of Tirisfal' } end""", ns)
    ns.UpdateGuideButtons()
    tgt = L.eval("GoldfangTargetButton")
    text = tgt.GetAttribute(tgt, "macrotext")
    assert len(text) <= 255 and text.endswith("\n/tm [@target,exists] 0\n/tm [@target,exists,nodead] 1"), (len(text), text)
    assert "Rattlecage Skeleton Champion" in text and "more your quests need here" in tgt.label


def test_a_flight_path_the_game_calls_known_is_trusted_once_your_flight_map_showed_that_one():
    # 2026-11-27 in game, the owner at Nyse, Freewind Post: "why is this saying to get the flightpath again" (learned
    # before Goldfang watched; the game's flag alone isn't trusted: it called the Crossroads discovered on 2026-11-24).
    # 2026-12-01 in game, the owner at Bragok in Ratchet: "why am i not told to grab this flightpath?": another flight
    # point of the zone on your flight map (the Crossroads) counted for it. Now that flight point by its own name
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("""C_TaxiMap = { GetTaxiNodesForMap = function(map)
        if map ~= 1441 then return {} end
        return { { name = 'Freewind Post, Thousand Needles', position = { x = 0.457, y = 0.507 }, isUndiscovered = false } } end }""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Get the flight path" and "Open any flight map" in first.why   # (says why it asks)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"GoldfangDB.travel['{me}'].nodes['Another Post, Thousand Needles'] = true")   # (another one there)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"                                  # (still asked)
    L.execute(f"GoldfangDB.travel['{me}'].nodes['Freewind Post, Thousand Needles'] = true")   # (this one)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title != "Get the flight path"


def test_a_flight_path_you_quested_by_isnt_asked_for_till_your_flight_map_is_seen():
    # 2026-12-10, the owner's screenshot: a first login at level 30 by Michael Garrett in Undercity was told to get the
    # flight path. A quest given or handed in by him done, and no flight map of yours seen yet: you most likely have it
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    first = ns.GuideSteps(3)[1]
    assert first.title == "Get the flight path"
    fid = int(first.where.whoId)
    L.execute(f"local ns = ...; ns.qdb.fpq = {{ [{fid}] = '9001,9002' }}", ns)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"                 # (none of them done: still asked)
    L.execute("MOCK.done[9002] = true")
    ns.TravelUnlearnedReset()
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title != "Get the flight path"                 # (quested by him: not asked)
    assert all(fm.id != fid for fm in L.eval("function(ns) return ns.TravelKnown() end")(ns).values())   # (no flight planned on it)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"GoldfangDB.travel['{me}'].nodes['Somewhere Else, Elsewhere'] = true")   # (your flight map, without his)
    ns.TravelUnlearnedReset()
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"                 # (the map says exactly: asked again)


def test_the_flight_masters_quests_are_those_given_or_handed_in_beside_him():
    npcs = {10: {"spawns": {17: [(50.0, 50.0)]}}, 20: {"spawns": {17: [(50.5, 50.5)]}}, 21: {"spawns": {17: [(90.0, 90.0)]}},
            22: {"spawns": {14: [(50.0, 50.0)]}}}
    quests = {1: {"start": {"n": [20]}, "finish": {"n": [21]}}, 2: {"start": {"n": [21]}, "finish": {"n": [20]}},
              3: {"start": {"n": [21]}, "finish": {"n": [21]}}, 4: {"start": {"n": [22]}}}
    out = QD._fp_quests("10@H@Flight Master@17:50,50", quests, npcs)
    assert out == {10: "1,2"}   # (given or handed in beside him; far off and another zone not)


def test_a_camp_across_two_quests_puts_the_named_target_first():
    # 2026-12-01 in game, the owner at Chief Sharptusk Thornmantle (Break Sharptusk!, one quest) among the Bristleback
    # Quilboar (Rite of Strength's belts, another): "point to the chief and then kill the mobs as side quests". The camp
    # rule only looked inside one quest, so the merged step went to the nearest quilboar
    boars = [(50.0 + dx, 60.0 + dy) for dx in (-3, 0, 3) for dy in (-3, 0, 3)]
    npcs = {**DB["npcs"], 40: {"name": "Bristleback Quilboar", "min": 3, "max": 4, "zone": 400, "f": None, "spawns": {400: boars}},
            41: {"name": "Chief Sharptusk Thornmantle", "min": 5, "max": 5, "zone": 400, "f": None, "spawns": {400: [(53.0, 62.0)]}}}
    items = {**DB["items"], 45: {"name": "Bristleback Belt", "n": [40], "o": None},
             46: {"name": "Chief Sharptusk Thornmantle's Head", "n": [41], "o": None}}
    quests = {**DB["quests"], 792: _q("Rite of Strength", 4, 10, obj={"i": [45]}, counts={45: 12}),
              793: _q("Break Sharptusk!", 5, 10, obj={"i": [46]}, counts={46: 1})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a792 a793 c792+793 t792 t793"}, quests=quests, npcs=npcs,
              items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.lvl = 8; MOCK.log = {
        { id = 792, title = 'Rite of Strength', complete = false, objs = { { text = 'Bristleback Belt: 1/12', finished = false } } },
        { id = 793, title = 'Break Sharptusk!', complete = false, objs = { { text = "Chief Sharptusk Thornmantle's Head: 0/1", finished = false } } } }
      MOCK.px, MOCK.py = 0.46, 0.56""")                                      # at the edge of the camp
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.where.who == "Chief Sharptusk Thornmantle" and "kill Bristleback Quilboar on the way" in first.sub
    assert first.title.startswith("Loot Chief Sharptusk Thornmantle's Head")
    # the chief done: not him any more (his hand-in or the quilboar, as the route has it)
    L.execute("MOCK.log[2].objs[1].finished = true; MOCK.log[2].complete = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].where.who != "Chief Sharptusk Thornmantle"


def test_the_target_row_has_a_button_for_each_mob_or_npc_your_quests_need_near_you():
    # 2026-12-01, the owner: "yes build the target buttons": under the Next box, the step's mob or NPC and your quests'
    # mobs within 120 yards, a click targets that one
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101")
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
        objs = { { text = 'Galak Scout slain: 2/5', finished = false } } },
      { id = 101, title = 'Grimtotem Spying', complete = false, objs = { { text = 'Grimtotem Notes: 0/1', finished = false } } } }
      MOCK.px, MOCK.py = 0.335, 0.395""")                                   # among the scouts; the spy far off
    ns.GuideInvalidate()
    row = [dict(r) for r in ns.GuideTargetRow(ns.GuideSteps(1)[1]).values()]
    assert [r["name"] for r in row] == ["Galak Scout"] and row[0]["kind"] == "mob" and row[0]["yards"] <= 120
    ns.RefreshTracker()   # (the Next box on screen: the row goes under it; the test client gives frames no position)
    L.execute("GoldfangTracker.GetLeft = function() return 100 end; GoldfangTracker.GetBottom = function() return 400 end")
    ns.UpdateTargetRow()
    b = L.eval("GoldfangTargetRow1")
    assert b.IsShown(b) and b.GetAttribute(b, "macrotext") == ("/cleartarget\n/targetexact Galak Scout\n/cleartarget [dead]"
                                                              "\n/tm [@target,exists] 0\n/tm [@target,exists,nodead] 1")
    # by the spy: both, the step's first
    L.execute("MOCK.px, MOCK.py = 0.17, 0.31")
    ns.GuideInvalidate()
    names = [dict(r)["name"] for r in ns.GuideTargetRow(ns.GuideSteps(1)[1]).values()]
    assert "Grimtotem Spy" in names
    # in a fight nothing changes (secure buttons); turned off in Settings: gone
    L.execute("MOCK.combat = true")
    ns.UpdateTargetRow()
    L.execute("MOCK.combat = false; GoldfangDB.settings.guideTargetRow = false")
    ns.UpdateTargetRow()
    assert not b.IsShown(b)


def test_the_target_row_says_which_quest_each_mob_is_for():
    # 2026-12-27 in game, the owner on Headhunting, whose heads only one kind of troll drops, with three other trolls of
    # another quest under it and nothing to say so: "these mobs dont seem to drop it"
    here = [(33.5, 39.5), (33.6, 39.4)]
    npcs = {**DB["npcs"], 40: {"name": "Galak Hunter", "min": 27, "max": 28, "zone": 400, "f": None, "spawns": {400: here}},
            41: {"name": "Galak Brave", "min": 27, "max": 28, "zone": 400, "f": None, "spawns": {400: here}}}
    items = {**DB["items"], 45: {"name": "Galak Head", "n": [40], "o": None},
             46: {"name": "Galak Necklace", "n": [40, 41], "o": None}}
    quests = {**DB["quests"], 792: _q("Headhunting", 27, 20, obj={"i": [45]}, counts={45: 20}),
              793: _q("Bloody Necklaces", 27, 20, obj={"i": [46]}, counts={46: 25})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a792 c792 t792 a793 c793 t793"}, quests=quests, npcs=npcs,
              items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.lvl = 27; MOCK.log = {
        { id = 792, title = 'Headhunting', complete = false, objs = { { text = 'Galak Head: 0/20', finished = false } } },
        { id = 793, title = 'Bloody Necklaces', complete = false, objs = { { text = 'Galak Necklace: 0/25', finished = false } } } }
      MOCK.px, MOCK.py = 0.335, 0.395""")
    ns.GuideInvalidate()
    step = L.table_from({"st": L.table_from({"k": "c", "q": 792}),
                         "where": L.table_from({"npc": True, "who": "Galak Hunter", "whoId": 40, "area": 400, "x": 33.5, "y": 39.5})})
    row = {r.name: r for r in ns.GuideTargetRow(step).values()}
    assert list(row["Galak Hunter"].quests.values()) == ["Headhunting", "Bloody Necklaces"] and row["Galak Hunter"].step
    assert list(row["Galak Brave"].quests.values()) == ["Bloody Necklaces"] and not row["Galak Brave"].step
    # on the buttons: the step's in gold and first, a second quest counted, on the name's own line
    L.globals().STEP = step
    L.globals().NS = ns
    ns.RefreshTracker()
    L.execute("GoldfangTracker.GetLeft = function() return 100 end; GoldfangTracker.GetBottom = function() return 400 end; "
              "NS.GuidePlan = function() return { steps = { STEP } } end")
    ns.UpdateTargetRow()
    a, b = L.eval("GoldfangTargetRow1"), L.eval("GoldfangTargetRow2")
    assert a.who == "Galak Hunter" and a.text.GetText(a.text) == "Galak Hunter  |cffffd100Headhunting +1|r"
    assert b.who == "Galak Brave" and b.text.GetText(b.text) == "Galak Brave  |cff999999Bloody Necklaces|r"
    top = [list(L.execute(f"return GoldfangTargetRow{i}:GetPoint(1)"))[4] for i in (1, 2)]
    assert top[0] - top[1] == a.GetHeight(a) + 2 and a.GetHeight(a) == 20 and a.GetWidth(a) >= 190
    # an NPC to talk to names no quest
    step.st.k = "t"
    ns.UpdateTargetRow()
    assert a.kind == "npc" and "|c" not in a.text.GetText(a.text)


def test_the_target_row_follows_the_next_box_when_its_moved():
    # 2026-12-01 in game, the owner: "when I move the window it disconnects"
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
        objs = { { text = 'Galak Scout slain: 2/5', finished = false } } } }
      MOCK.px, MOCK.py = 0.335, 0.395""")
    ns.GuideInvalidate()
    ns.RefreshTracker()
    L.execute("MOCK.left, MOCK.bottom = 100, 400; GoldfangTracker.GetLeft = function() return MOCK.left end; "
              "GoldfangTracker.GetBottom = function() return MOCK.bottom end")
    ns.UpdateTargetRow()
    b = L.eval("GoldfangTargetRow1")
    assert b.IsShown(b)
    L.execute("MOCK.left, MOCK.bottom = 600, 200")                           # the box dragged elsewhere and let go
    bar_stop = L.execute("""for _, c in ipairs(MOCK.frames) do
        if c._parent == GoldfangTracker and c._scripts.OnDragStop then c._scripts.OnDragStop(c); return true end end
        return false""")
    assert bar_stop
    moved = list(L.execute("return GoldfangTargetRow1:GetPoint(1)"))
    assert moved[3] == 600 and moved[4] < 200


def test_a_class_quest_in_a_zone_the_route_goes_to_later_waits_for_it():
    # 2026-12-01 in game, a level 10 warrior in Mulgore sent 3,491 yards to Veteran Uzzek in the Barrens, with Mulgore's
    # quests (and Thunder Bluff's flight path) still to do: "do I need to run there now?" The route's Barrens steps were
    # more than CLASS_SCAN steps on, so the hand-in went right after the place you were at
    here = {900 + i: _q(f"Local Job {i}", 10, 10) for i in range(50)}          # Mulgore's 50 steps (Cliffwatcher, here)
    quests = {**here, 511: _q("Out There", 10, 63, zone=17), 600: _cq("Veteran Uzzek", 10, 10, finish=63)}
    npcs = {**DB["npcs"], 63: {"name": "Veteran Uzzek", "min": 30, "max": 30, "zone": 17, "f": "H", "spawns": {17: [(95.0, 5.0)]}}}
    route = "z400 " + " ".join(f"a{q} t{q}" for q in sorted(here)) + " z17 a511 t511 z400 k1 a600 t600"
    L, ns = boot_with_steps(route, {**DB["quests"], **quests}, npcs)
    L.execute("MOCK.lvl = 10")
    L.execute("MOCK.log = { { id = 600, title = 'Veteran Uzzek', complete = true, objs = {} } }; MOCK.px, MOCK.py = 0.457, 0.507")
    ns.GuideInvalidate()
    steps = list(ns.GuideSteps(120).values())
    keys = [(s.st.k, s.st.q) for s in steps]
    hand_in = keys.index(("t", 600))
    first_barrens = next(i for i, s in enumerate(steps) if s.st.q == 511)
    assert hand_in > first_barrens                                             # with the Barrens, not a trip now


def test_a_pass_runs_a_frame_at_a_time_with_the_steps_of_now_on_show():
    # 2026-12-02 in game, the owner: "the latest releases ... are making me stutter": a pass took 100 ms at 20, 570 at 55,
    # a second after every kill for a quest and every 60 yards; now a few ms a frame, the steps on show meanwhile
    L, ns = boot_with_steps("z400 a100 c100 t100")
    first = ns.GuideSteps(3)
    ns.GuideRefreshLater()
    same = L.eval("rawequal")
    assert ns.GuideRefreshBusy() and same(ns.GuideSteps(3), first)      # (the same steps, not worked out again here)
    ns.GuidePassStep(math.inf)
    assert not ns.GuideRefreshBusy() and len(ns.GuideSteps(3)) == len(first)
    # a change meanwhile (a skip, a setting) works it out at once, and the pass is dropped
    ns.GuideRefreshLater()
    ns.GuideInvalidate()
    assert not ns.GuideRefreshBusy() and len(ns.GuideSteps(3)) == len(first)



def test_the_step_you_walk_to_holds_until_a_steps_boundary():
    # 2026-12-04, the owner: "I was just walking south for a while (around 2 mins) and then it just sent me running back
    # up to ratchet undoing all the running I'd done"; "your suggestion above makes sense"
    L, ns = boot_with_steps("z400 a100 c100 t100")
    ns.GuideStepHoldReset()
    L.execute("""GoldfangNS_far = { area = 400, x = 90, y = 90 }; GoldfangNS_near = { area = 400, x = 41, y = 41 }
      GoldfangNS_yards = {}""")
    ns.ArrowBearing = L.eval("function(w) return w == GoldfangNS_near and 20 or 900 end")
    order = lambda *ks: L.eval("function(...) local o = {} for _, k in ipairs({...}) do o[#o + 1] = k end return o end")(*ks)
    step = lambda k, q, near=False: L.eval(f"{{ st = {{ k = '{k}', q = {q} }}, where = {'GoldfangNS_near' if near else 'GoldfangNS_far'} }}")
    A, B, C = step("c", 1), step("a", 2), step("t", 3, near=True)
    log = L.eval("{ [1] = { id = 1 } }")
    first = lambda o: ns.GuideStepId(o[1])
    o = order(A, B); ns.GuideStepHold(o, log, 20, 400); assert first(o) == "c:1"
    o = order(B, A); ns.GuideStepHold(o, log, 20, 400); assert first(o) == "c:1"     # walking on: held
    o = order(C, A, B); ns.GuideStepHold(o, log, 20, 400); assert first(o) == "t:3"  # right where you stand: it goes first
    o = order(B, C); ns.GuideStepHold(o, log, 20, 400); assert first(o) == "t:3"     # (held: the hand-in)
    o = order(B, A); ns.GuideStepHold(o, log, 20, 400); assert first(o) == "a:2"     # the held one done: decided afresh
    o = order(A, B); ns.GuideStepHold(o, L.eval("{ [1] = { id = 1 }, [2] = { id = 2 } }"), 20, 400)
    assert first(o) == "c:1"                                                        # an accept: a boundary
    o = order(B, A); ns.GuideStepHold(o, L.eval("{ [1] = { id = 1 }, [2] = { id = 2 } }"), 21, 400)
    assert first(o) == "a:2"                                                        # a level: a boundary
    ns.GuideInvalidate()                                                             # a skip, a setting: decided afresh
    o = order(A, B); ns.GuideStepHold(o, log, 21, 400); assert first(o) == "c:1"
    D = step("c", 4, near=True)                                                      # a kill whose mobs are right by you
    o = order(D, A); ns.GuideStepHold(o, log, 21, 400); assert first(o) == "c:1"     # (the "Also here" row: not the step)
    # one of its quest's objectives done (2026-12-27, the owner in Orgrimmar): held on while the next is close by, decided
    # afresh when it's far off, and never held over the sea
    objs = lambda *done: L.eval("{ [1] = { id = 1, objectives = { " + ", ".join(f"{{ done = {d} }}" for d in done) + " } } }")
    at = lambda yards, why="nil": L.eval(f"function(w) if w == GoldfangNS_near then return 20 end return {yards}, nil, {why} end")
    ns.GuideInvalidate()
    o = order(A, B); ns.GuideStepHold(o, objs("false", "false"), 21, 400)
    ns.ArrowBearing = at(300)
    o = order(B, A); ns.GuideStepHold(o, objs("true", "false"), 21, 400); assert first(o) == "c:1"
    ns.ArrowBearing = at(900)
    o = order(B, A); ns.GuideStepHold(o, objs("true", "false"), 21, 400); assert first(o) == "c:1"    # (that walk: held)
    o = order(B, A); ns.GuideStepHold(o, objs("true", "true"), 21, 400); assert first(o) == "a:2"
    o = order(A, B); ns.GuideInvalidate(); ns.GuideStepHold(o, log, 21, 400)
    ns.ArrowBearing = at("nil", "'on another continent'")
    o = order(B, A); ns.GuideStepHold(o, log, 21, 400); assert first(o) == "a:2"


def test_a_skipped_train_step_comes_back_near_your_trainer_once_youve_been_away():
    """2026-12-07 in game, the owner: skipped training while questing, then stood by Thunder Bluff's warrior trainers
    with "Fly to Sun Rock Retreat" up: "I feel like it should tell me while I'm here to train?" """
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              trainSpells={"WARRIOR": "1:10:348,4:100:172"},
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.known = {}; IsPlayerSpell = function(id) return MOCK.known[id] == true end
      MOCK.names = { [348] = 'Immolate', [172] = 'Corruption' }
      GetSpellInfo = function(id) return MOCK.names[id] end
      MOCK.lvl = 4; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L.execute("MOCK.trainYards = 30")
    ns.NearestService = L.eval("function(kind) return { who = 'Thork', area = 400, x = 50, y = 50 }, MOCK.trainYards end")
    assert ns.TrainDue() is not None
    ns.TrainedNow()                                                             # Skip, by the trainer
    assert ns.TrainDue() is None                                                # not straight back
    L.execute("MOCK.trainYards = 2000; MOCK.gametime = (MOCK.gametime or 0) + 5"); assert ns.TrainDue() is None           # off questing
    L.execute("MOCK.trainYards = 60; MOCK.gametime = (MOCK.gametime or 0) + 5")                                           # in town again, by the trainer
    t = ns.TrainDue()
    assert t is not None and t.here                                             # back, ahead of flying out
    L.execute("MOCK.trainYards = 600; MOCK.gametime = (MOCK.gametime or 0) + 5"); assert ns.TrainDue() is None            # across town: not dragged back


def test_a_quest_needing_a_crafted_item_is_asked_about_once_and_left_out_on_no():
    # 2026-12-11 in game, the owner at Pixel: "I cant do this quest because I dont have the gun": Warsong Supplies needs
    # her saw blades, given only for a Deadly Blunderbuss, which nothing drops or sells (wowgold.questdb._crafted_needs)
    quests = {**DB["quests"], 100: {**DB["quests"][100], "craft": 4369}}
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103", quests=quests)
    assert ns.Quest(100).craft == 4369
    first = ns.GuideSteps(1)[1]
    assert first.st.q == 100
    q = ns.NextQuestion()
    assert q and "needs a" in q.title and q.title.endswith("Do it?") and "auction house" in q.sub
    # holding one: not asked
    L.execute("MOCK.counts[4369] = 1")
    assert ns.GuideCraftAsk() is None
    L.execute("MOCK.counts[4369] = 0")
    # no: left out, and not asked again
    assert ns.GuideCraftChoice(False)
    assert L.eval("GoldfangDB.craftChoice[100]") == "skip"
    assert all(s.st.q != 100 for s in ns.GuideSteps(5).values())
    assert ns.GuideCraftAsk() is None


def test_an_item_many_mobs_drop_is_got_where_another_quests_mobs_are_that_drop_it_too():
    # 2026-12-12 in game, the owner at Tarren Mill with Battle of Hillsbrad (15 Hillsbrad Peasants, the Fields) and
    # Souvenirs of Death (30 Hillsbrad Human Skulls, from every human in Hillsbrad): the arrow went 785 yards back to a
    # Syndicate Shadow Mage at Durnholde, the nearest that drops a skull, "couldn't these have been done together?". The
    # peasants drop them too, and you're going to them anyway: there
    npcs = {**DB["npcs"],
            40: {"name": "Hillsbrad Peasant", "min": 25, "max": 26, "zone": 400, "f": None,
                 "spawns": {400: [(43.0, 50.0), (42.5, 50.5), (43.0, 51.0)]}},
            41: {"name": "Syndicate Shadow Mage", "min": 25, "max": 26, "zone": 400, "f": None,
                 "spawns": {400: [(55.0, 50.0), (55.5, 50.5), (56.0, 50.0)]}}}
    items = {**DB["items"], 50: {"name": "Hillsbrad Human Skull", "n": [41, 40], "o": None}}
    quests = {**DB["quests"],
              528: _q("Battle of Hillsbrad", 25, 10, obj={"n": [40]}, counts={40: 15}),
              546: _q("Souvenirs of Death", 25, 10, obj={"i": [50]}, counts={50: 30})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a528 a546 c546 c528 t528 t546"}, quests=quests,
              npcs=npcs, items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.log = {
        { id = 528, title = 'Battle of Hillsbrad', complete = false, objs = { { text = 'Hillsbrad Peasant slain: 0/15', finished = false } } },
        { id = 546, title = 'Souvenirs of Death', complete = false, objs = { { text = 'Hillsbrad Human Skull: 0/30', finished = false } } } }
      MOCK.px, MOCK.py = 0.50, 0.50""")                       # (the mages 50 yards east, the peasants 70 west: 1.5 times at most)
    ns.GuideInvalidate()
    w = ns.GuideText(L.table_from({"k": "c", "q": 546}), L.eval("MOCK.log[2]"))[2]
    assert w.who == "Hillsbrad Peasant"                                     # (they drop it, and they're Battle's)
    first = ns.GuideSteps(1)[1]
    assert first.where.who == "Hillsbrad Peasant"
    # Battle of Hillsbrad done: the skulls from the nearest, the mages
    L.execute("MOCK.log[1].objs[1].finished = true; MOCK.log[1].complete = true")
    ns.GuideInvalidate()
    w = ns.GuideText(L.table_from({"k": "c", "q": 546}), L.eval("MOCK.log[2]"))[2]
    assert w.who == "Syndicate Shadow Mage"


def test_a_hand_in_in_town_comes_first_when_the_next_step_is_a_trip_you_cant_walk():
    # 2026-12-13 in game, the owner in Undercity, Elixir of Agony ready at Faranell 245 yards off and the route's next
    # step over the sea by zeppelin: sent out to the zeppelin, then the trainer, then back for the hand-in. "wtf?"
    quests = {**DB["quests"], 780: _q("Lost But Not Forgotten", 26, 10, finish=21)}   # (handed in to the spy, 15, 30)
    L, ns = boot_with_steps("z400 a100 c100 t780", quests)
    L.execute("""MOCK.log = { { id = 780, title = 'Lost But Not Forgotten', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.30, 0.45""")                                    # ~210 yards from the spy
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Accept Pacify the Centaur"        # (the next step a walk away: the route's order)
    ns.YardsBetween = L.eval("function() return nil end")                  # the next step over the sea: no walk there
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Hand in Lost But Not Forgotten"   # done before you leave


def test_a_class_quest_in_another_races_starting_zone_is_that_races(monkeypatch):
    # 2026-12-15, the owner, a Tauren warrior's Class quests listing The Warrior's Path on Zephras Isle: "I assume that's
    # a mistake, I'm a tauren". Forever's Skyborne class quests have no race in the data; their starting zone says whose
    _one_leg(monkeypatch)
    sky = 1 << 33
    quests = {**DB["quests"], 620: _cq("The Warrior's Path", 2, 70),
              621: _cq("Tauren Only", 10, 10, races=32)}        # (one with its own race: its zone doesn't decide)
    npcs = {**DB["npcs"], 70: {"name": "Rorian the Dayseeker", "f": "AH", "min": 20, "max": 20, "zone": 16593, "spawns": {16593: [(42.0, 23.5)]}}}
    zones = {**DB["zones"], 16593: "Zephras Isle"}
    steps = G.build_steps(dict(DB, quests=quests, npcs=npcs, zones=zones), ("H",))["H"]
    assert f"z16593 r{sky} k1 a620 t620" in steps
    assert "r32 k1 a621" not in steps and "k1 a621 t621" in steps
    # the game: the Class quests list (and the route) leave it out for a Tauren, keep it for a Skyborne
    db = dict(DB, quests=quests, npcs=npcs, zones=zones, maps={400: 1441, 17: 1413, 16593: 2200}, steps={"H": steps})

    def listed(race):
        L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP.replace("'Orc', 'Orc', 2", race))
        L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        return [str(x.name) for x in ns.GuideClassQuests().values()]
    assert "The Warrior's Path" not in listed("'Tauren', 'Tauren', 6")
    assert "The Warrior's Path" in listed("'Skyborne', 'Skyborne', 37")


def test_the_class_list_leaves_out_a_raceless_quest_from_another_races_start():
    # (the addon on its own, for route data built before the race was on the leg: a quest with no race in the data whose
    # giver stands in another race's starting zone isn't yours)
    quests = {**DB["quests"], 620: _cq("The Warrior's Path", 2, 70)}
    npcs = {**DB["npcs"], 70: {"name": "Rorian the Dayseeker", "f": "AH", "min": 20, "max": 20, "zone": 16593, "spawns": {16593: [(42.0, 23.5)]}}}
    zones = {**DB["zones"], 16593: "Zephras Isle"}
    db = dict(DB, quests=quests, npcs=npcs, zones=zones, maps={400: 1441, 17: 1413, 16593: 2200},
              steps={"H": "z400 a100 c100 t100 z16593 k1 a620 t620"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP.replace("'Orc', 'Orc', 2", "'Tauren', 'Tauren', 6"))
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert "The Warrior's Path" not in [str(x.name) for x in ns.GuideClassQuests().values()]


def test_a_class_quest_the_route_leaves_to_a_dungeon_is_on_the_class_list_with_it():
    # 2026-12-15, the owner with Brutal Armor in the log (its Vial of Phlogiston only inside Razorfen Kraul): "i dont see
    # this brutal armor quest in the warrior quests?". It's the dungeon run's; Class quests lists it in its place
    quests = {**DB["quests"], 682: _cq("Speak with Thun'grim", 20, 11),
              683: _cq("Brutal Armor", 30, 11, obj={"n": [20]}, pre=[682]), 684: _cq("Brutal Hauberk", 30, 11, pre=[683]),
              690: _cq("Mage Thing", 30, 11, cls=128, obj={"n": [20]}), 685: _cq("The Windwatcher", 30, 11)}
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413},
              steps={"H": "z400 a100 c100 t100 z400 k1 a682 t682 a685 t685"},
              dungeons={"H": {491: {"name": "Razorfen Kraul", "lo": 30, "hi": 33, "best": 31, "n": 3, "xp": 9000, "gold": 900,
                                    "entrances": [(17, 46.0, 36.5)],
                                    "steps": ["a683", "a690", "c683", "c690", "t683", "a684", "t684"]}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 30; MOCK.done[682] = true")
    L.execute("MOCK.log = { { id = 683, title = 'Brutal Armor', objs = {} } }")
    names = [str(x.name) for x in ns.GuideClassQuests().values()]
    assert names == ["Speak with Thun'grim", "Brutal Armor", "Brutal Hauberk", "The Windwatcher"]   # (not the mage's)
    items = {str(i.title): i for i in ns.ClassQuestItems().values() if i.title}
    armor, hauberk = items["Brutal Armor"], items["Brutal Hauberk"]
    assert armor.pill == "in log" and "part of it is inside Razorfen Kraul" in armor.sub
    assert hauberk.pill == "dungeon" and hauberk.click == "Click: Details > Dungeons"
    hauberk.onClick()
    assert L.execute("return GoldfangDB.settings.details.section") == "dungeons"


def test_a_step_on_another_continent_is_a_hearth_away_when_your_inn_is_over_there():
    # 2026-12-15 in game, the owner: a flight to Undercity and its zeppelin, then "Hearth to Freewind Post" as soon as
    # Orgrimmar loaded: "why not just tell me to hearth? The stone works across continents". The hearth is weighed as a
    # teleport is when the step is over the sea
    quests = {**DB["quests"], 150: _q("Over the Sea", 26, 11, zone=33)}
    L, ns = _travel_boot("z17 a150 t150", quests, {}, far_barrens=False, other_continent=[1413, 1434, 1420])
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 17, x = 51, y = 31, name = 'Crossroads' }}
      GoldfangDB.travel['{me}'].hearthAt = nil
      MOCK.counts[6948] = 1""")
    # (nothing of the route's by where the zeppelin lands within the hour: the test's maps all share one square, so the
    # look ahead is set here)
    real = ns.GuideUpcoming
    ns.GuideUpcoming = L.eval("function() return {} end")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Hearth to Crossroads" and first.special.item == 6948
    assert first.why.startswith("Hearth ~") and "zeppelin ~" in first.why        # (and what it beat)
    # the route's steps by where the crossing lands within the hour: the crossing, it's on the way (played to 60: a Human
    # hearthed from Darkshore past Menethil Harbor's steps, 0.8 h slower)
    ns.GuideUpcoming = real
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("Take the zeppelin to")
    ns.GuideUpcoming = L.eval("function() return {} end")
    # the stone on its cooldown: the crossing, as before
    L.execute(f"GoldfangDB.travel['{me}'].hearthAt = time()")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("Take the zeppelin to")
    # your inn on this side: the crossing
    L.execute(f"""GoldfangDB.travel['{me}'].hearthAt = nil
      GoldfangDB.travel['{me}'].home = {{ area = 14, x = 52, y = 42, name = 'Razor Hill' }}""")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title.startswith("Take the zeppelin to")


def test_a_timed_quest_put_first_gets_the_travel_for_it():
    # (the guide review's stage 5, 2026-12-16: travel was worked out for the route's next step before a timed quest's
    # objectives went ahead of it, so the box showed travel for a step that was no longer next. Now the travel's worked
    # out again for the one that's first, when it's a long trip away)
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11), 152: _q("Against the Clock", 26, 10, obj={"n": [11]}, counts={11: 1},
                                                                      timer=1800)}
    L, ns = _travel_boot("z400 a100 c100 t100 z17 a152 c152 t152 a151 t151", quests, {"flight": [10, 11]})
    L.execute("GoldfangDB.settings.learn = false")
    for npc in (10, 11):
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    L.execute("MOCK.px, MOCK.py = 0.50, 0.20")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                                    # (the route's next, here)
    L.execute("MOCK.log = { { id = 152, title = 'Against the Clock', complete = false, "
              "objs = { { text = 'Far Giver slain: 0/1', finished = false } } } }")
    ns.GuideInvalidate()
    steps = list(ns.GuideSteps(3).values())
    assert steps[0].title.startswith("Fly to The Barrens"), [s.title for s in steps]
    assert steps[1].st.q == 152

def test_a_later_steps_spot_is_picked_from_the_step_before_it_not_from_you():
    # 2026-12-17, the owner: "I noticed map lines moving yesterday, it was on the big map". Every step's spot was picked
    # from where you stood, so a later step's camp swapped as you walked and its line on the map with it
    quests = {**DB["quests"], 106: _q("Raider Trouble", 26, 10, obj={"n": [22]})}
    npcs = {**DB["npcs"], 22: {"name": "Grim Raider", "min": 25, "max": 26, "zone": 400, "f": None,
            "spawns": {400: [(24.0, 34.0), (25.0, 35.0), (26.0, 34.5), (74.0, 74.0), (75.0, 75.0), (76.0, 74.5)]}}}
    L, ns = boot_with_steps("z400 a100 a106 c100 c106 t100 t106", quests, npcs)
    L.execute("""MOCK.log = {
      { id = 100, title = 'Pacify the Centaur', complete = false, objs = { { text = 'Galak Scout slain: 3/12', finished = false } } },
      { id = 106, title = 'Raider Trouble', complete = false, objs = { { text = 'Grim Raider slain: 0/6', finished = false } } } }""")
    for px, py in ((0.40, 0.45), (0.52, 0.55), (0.30, 0.38)):
        L.execute(f"MOCK.px, MOCK.py = {px}, {py}")
        ns.GuideInvalidate()
        s = ns.GuideSteps(3)
        assert s[1].title.startswith("Kill Galak Scout")
        # (the raiders' camp by the scouts, wherever you stand, on the map and in its words: the far camp is nearer you
        # at 52, 55. Its spot from you stays for the guide's own rules, an objective beside you first)
        assert (round(s[2].mapWhere.x), round(s[2].mapWhere.y)) == (25, 34), (px, py)
        assert s[2].sub.endswith("Thousand Needles 25.0, 34.5")
        pts = ns.GuideMapPoints(1441)
        assert (round(pts[2].x), round(pts[2].y)) == (25, 34)
        ns.GuideRetitle()
        assert ns.GuideSteps(3)[2].sub.endswith("Thousand Needles 25.0, 34.5")
        assert s[1].mapWhere is None   # (the step you're on: from you)
    # (anything else that asks where a quest is asks from you: the far camp from 52, 55)
    L.execute("MOCK.px, MOCK.py = 0.52, 0.55")
    w = ns.GuideWhere(L.eval("{ k = 'c', q = 106 }"), L.eval("MOCK.log[2]"))
    assert (round(w.x), round(w.y)) == (75, 74)


def test_auto_accept_takes_only_the_accepts_the_guide_shows():
    # 2026-12-17, the owner's log at 30: 37 quests, auto-accept had taken every route quest a giver had, Cyclonian
    # 2,700 steps early ("we should establish the loops and take what's needed"): a quest of the route the guide
    # doesn't list among its steps isn't taken until it does
    quests = {**DB["quests"], 600: _q("Later On", 26, 21, obj={"n": [20]})}
    quests.update({700 + k: _q(f"Before It {k}", 26, 10 if k % 2 else 21, obj={"n": [20]}) for k in range(8)})
    first = " ".join(f"a{700 + k} c{700 + k} t{700 + k}" for k in range(8))
    L, ns = boot_with_steps(f"z400 a100 c100 t100 {first} z17 a103 t103 z400 a600 c600 t600", quests=quests)
    ns.GuideInvalidate()
    shown = {int(q) for s in ns.GuideSteps(8).values() for q in (s.quests or {}).values()}
    assert 600 not in shown                               # (the Next box's 8 steps: this round's first)
    assert ns.AutoWanted(100)                            # on show: taken
    assert ns.GuideHas(600) and not ns.AutoWanted(600)   # the route's, not listed: not now
    ns.GuideShared.planStrict = False                     # (as before: anything of the route yours to do now)
    assert ns.AutoWanted(600)


def test_a_quest_handed_in_after_youll_be_60_isnt_taken():
    # 2026-12-17, the owner: "whats the benefit in picking up or doing a quest that we dont hand in": at 59, the next
    # hand-in covers the XP to 60; a quest whose hand-in is well past it (GS.p60margin steps) isn't taken
    quests = {**DB["quests"], 601: _q("The Last One", 58, 10, xp=250000), 602: _q("Too Late", 58, 10, xp=5000)}
    filler = " ".join(f"a{700 + k} t{700 + k}" for k in range(4))
    quests.update({700 + k: _q(f"Filler {k}", 58, 10, xp=0) for k in range(4)})
    L, ns = boot_with_steps(f"z400 a601 t601 {filler} a602 t602", quests=quests)
    L.execute("MOCK.lvl = 59; UnitXP = function() return 0 end")
    ns.GuideShared.p60margin = 4                      # (the fixture's route: a few steps, not the real route's 300)
    ns.GuideInvalidate()
    ns.GuideSteps(8)
    assert ns.GuidePast60(602) and not ns.GuidePast60(601)
    ns.GuideInvalidate()
    assert not any(int(s.st.q) == 602 for s in ns.GuideSteps(8).values())
    # (not when the route's quests fall short: then it's every quest you need)
    L.execute("UnitXP = function() return -100000 end")
    ns.GuideShared.p60key = None
    ns.GuideInvalidate()
    ns.GuideSteps(8)
    assert not ns.GuidePast60(602)


def test_an_objectives_place_is_the_nearest_on_foot_when_the_nearest_is_across_a_cliff():
    # 2026-12-18 in game, the owner under Darkcloud Pinnacle: of Grimtotem Spying's three Document Chests the guide took
    # the one 184 yards off on the mesa's top (1,598 by the way up), not one 397 off and 562 on foot. When the straight
    # line to the nearest can't be walked, the walking map picks: the nearest on foot
    quests = {**DB["quests"], 600: _q("Two Places", 26, 10, obj={"n": [20, 21]}, counts={20: 1, 21: 1})}
    npcs = {**DB["npcs"], 20: dict(DB["npcs"][20], spawns={400: [(34.0, 40.0)]}),       # (one place each, as a chest's:
            21: dict(DB["npcs"][21], spawns={400: [(52.0, 40.0)]})}                     # the scout 78 yards off, the spy 130)
    L, ns = boot_with_steps("z400 a600 c600 t600", quests=quests, npcs=npcs)
    L.execute("MOCK.log = { { id = 600, title = 'Two Places', complete = false, objs = { "
              "{ text = 'Galak Scout slain: 0/1', finished = false }, { text = 'Grimtotem Spy slain: 0/1', finished = false } } } }")
    ns.GuideInvalidate()
    w = ns.GuideWhere(L.table_from({"k": "c", "q": 600}), None)
    assert w.x < 36 and w.x > 30                                       # (the Galak Scouts: nearest in a line)
    L.eval("""function(ns)
      ns.WorldOf = function(map, x, y) return 1, x * 1000, y * 1000 end
      ns.WalkLineOpen = function(c, an, aw, bn, bw) assert(an and aw and bn and bw); return false end   -- (a cliff)
      ns.WalkFrom = function(c, n, w, pts) assert(n and w); local out = {}
        for k, p in ipairs(pts) do out[k] = (p[1] < 400) and 3000 or 400 end   -- (the scouts 3,000 on foot, the spy 400)
        return out end
    end""")(ns)
    ns.GuidePickReset()
    ns.GuideInvalidate()
    ns.GuideShared.pickNow = True                                      # (the step you're on: the guide's first)
    w = ns.GuideWhere(L.table_from({"k": "c", "q": 600}), None)
    assert w.x > 30                                                    # (the search runs a frame at a time: meanwhile in a line)
    import math
    ns.WalkPump(math.inf)
    w = ns.GuideWhere(L.table_from({"k": "c", "q": 600}), None)
    assert abs(w.x - 52.0) < 0.5 and abs(w.y - 40.0) < 0.5            # (the spy: nearest on foot)


def test_the_quest_item_button_never_works_out_the_steps_itself():
    # 2026-12-18, the owner's Details > Speed: "Quest item button" 215 ms at login, the bags' first update asking for the
    # steps before the guide's first pass had finished, so a whole pass ran in that frame. It reads the plan as it is
    L, ns = boot_with_steps("z400 a100 c100 t100")
    ns.GuideInvalidate()
    before = ns.GuidePlan().id
    ns.UpdateGuideButtons()
    assert ns.GuidePlan().id == before            # (no pass of its own)
    ns.GuideSteps(1)                              # (the pass, as the guide runs it: the buttons then, Guide.lua's changed)
    assert ns.GuidePlan().id == before + 1


def test_an_item_started_quest_waits_for_the_quest_its_item_needs():
    """2026-12-20, the owner at the Rustmaul Digsite: "you sure this quest is real, been here ages killing these mobs".
    Parts of the Swarm (1148) starts from a Cracked Silithid Carapace, which drops only after The Swarm Grows (1147): the
    quest data keeps that in field 34 of its summary, and the route never read it"""
    rows = {"X-Quest-1148-13": None, "X-Quest-1148-12": None, "X-Quest-1184-13": [1148], "X-Quest-1184-12": None}
    row = rows.get
    assert QD.pre_lists(1148, {1: "Parts of the Swarm", 11: 5877, 34: 1147}, row) == ([], [1147])
    assert QD.pre_lists(1184, {1: "Parts of the Swarm"}, row) == ([], [1148])
    assert QD.pre_lists(1184, {34: 1148}, row) == ([], [1148])          # (not twice)


def _failed_quest_boot():
    L, ns = boot()
    L.execute("table.insert(MOCK.log, { id = 100, title = 'Tarn', complete = false, objs = {{text='a: 0/1', finished=false}} })")
    L.execute("MOCK.gametime = 100; MOCK.fire('QUEST_ACCEPTED', 1, 100); MOCK.fire('QUEST_LOG_UPDATE')")
    return L, ns


def test_skip_on_a_failed_quest_skips_it_until_undo_or_you_take_it_again():
    # 2026-12-22, the product review: "Take X again" stayed on the arrow after Skip
    L, ns = _failed_quest_boot()
    L.execute("C_QuestLog.IsFailed = function(id) return id == 100 end")
    redo = lambda: (ns.GuideInvalidate(), any(s.st.k == "redo" for s in ns.GuideSteps(3).values()))[1]
    skipped = lambda: L.eval("function(ns) return rawget(ns.db.guideSkip[ns.PlayerName()], 100) ~= nil end")(ns)
    assert redo()
    ns.GuideSkip()
    assert skipped() and not redo()
    ns.GuideUnskip()
    assert not skipped() and redo()                                     # (Undo: the step's back)
    ns.GuideSkip()
    L.execute("MOCK.log = {}; C_QuestLog.IsFailed = nil; MOCK.fire('QUEST_REMOVED', 100)")
    assert skipped()                                                    # (abandoned: still not sent back to it)
    L.execute("table.insert(MOCK.log, { id = 100, title = 'Tarn', complete = false, objs = {} })")
    L.execute("MOCK.fire('QUEST_ACCEPTED', 1, 100)")
    assert not skipped()                                                # (taken again: the guide's once more)


def test_a_quest_that_fails_with_no_count_moved_runs_a_pass():
    # 2026-12-22, the product review: standing still, the old objective stayed the step
    L, ns = _failed_quest_boot()
    def tick(a, b):
        t = a
        while t < b:
            L.execute(f"MOCK.gametime = {t}")
            ns.GuideTick(t)
            t += 0.05
    first = lambda: ns.GuidePlan().steps[1].st.k
    tick(100, 105)
    assert first() == "c"
    L.execute("C_QuestLog.IsFailed = function(id) return id == 100 end; MOCK.fire('QUEST_LOG_UPDATE')")
    tick(105, 110)
    assert first() == "redo"


def test_a_ghost_without_the_guide_is_told_the_spirit_healer_once():
    L, ns = _svc_boot({"spirit": [11]})
    ns.HasGuide = False
    L.execute("UnitIsGhost = function() return true end; C_DeathInfo = { GetCorpseMapPosition = function() end }")
    for _ in range(4):
        ns.DeathCheck()
    assert sum("Spirit Healer" in m for m in L.execute("return MOCK.chat").values()) == 1


def test_dropped_professions_are_cleared_and_a_bank_and_the_languages():
    L, ns = _svc_boot({})
    L.execute("""MOCK.skills = { { 'Mining', false, false, 75, 0, 0, 75 } }
      GetNumSkillLines = function() return #MOCK.skills end
      GetSkillLineInfo = function(i) return unpack(MOCK.skills[i]) end
      GetProfessions = function() end""")
    ns.NoteProfessions()
    key = ns.CharKey()
    L.execute("MOCK.skills = {}")
    ns.NoteProfessions()                       # (nothing read, perhaps not loaded: kept)
    assert L.eval("GoldfangDB").profs[key].Mining is not None
    ns.NoteProfessions(True)                   # (a skill change that left none: dropped)
    assert L.eval("GoldfangDB").profs[key].Mining is None
    L.execute("MOCK.skills = { { 'Mining', false, false, 75, 0, 0, 75 } }")
    ns.TF = L.eval("function(s) return 'T:' .. s end")
    assert "T:Train {1} {2} ({3}/{4})" in ns.ProfessionLine()
    L.execute("GetInventoryItemDurability = function() return 30, 100 end; "
              "C_Container.GetContainerNumFreeSlots = function() return 10 end")
    ns.NearestService = L.eval("function() return { who = 'Smith' }, 20 end")
    assert ns.RestockLine()[0].startswith("T:Repair")
    ns.IsBank = L.eval("function() return true end")
    assert ns.ProfessionLine() is None


def test_a_choice_of_several_counts_them_all_and_the_ah_price_counts_after_the_cut():
    L, ns = boot()
    L.execute("""
      MOCK.items = { [9001] = { sell = 100, bind = 1 }, [9002] = { sell = 400, bind = 1 }, [9003] = { sell = 97, bind = 2 } }
      GetNumQuestChoices = function() return 3 end
      GetQuestItemLink = function(kind, i) return '|Hitem:' .. (9000 + i) .. '::|h[x]|h' end
      GetQuestItemInfo = function(kind, i) return 'x', 1, i == 1 and 5 or 1 end
      GetItemInfo = function(link) local it = MOCK.items[tonumber(link:match('item:(%d+)'))]
        return 'x', link, 2, 20, 18, 'Armor', 'Mail', 1, 'INVTYPE_CHEST', 0, it.sell, 4, 1, it.bind end""")
    ns.prices = L.table_from({9003: "100,100,100,5,,,"})       # 100 on the AH leaves 95: the vendor's 97 is more
    marks = list(ns.RewardMarks().values())
    assert [m.value for m in marks] == [500, 400, 97] and marks[0].best
    assert marks[2].where == "vendor"


def test_the_dungeons_you_have_outgrown_come_last():
    """2026-12-22, the product review: at 60 the page opened with 17 dungeons marked "past", and gave XP nobody at 60 gains"""
    L, ns = load_addon(None)
    L.execute("""local ns = ...; local list = {}
      for i, r in ipairs({ { 12, 22 }, { 18, 28 }, { 30, 37 }, { 56, 60 }, { 58, 60 } }) do
        list[i] = { id = i, name = "D" .. i, lo = r[1], hi = r[2], best = r[1], n = 3, xp = 1000, gold = 50, entrances = {} }
      end
      ns.DungeonList = function() return list end; ns.db = ns.db or {}; ns.DungeonPlanned = function() return ns.planned end""", ns)
    names = lambda: [i.title for i in ns.DungeonItems().values() if i.title]   # noqa: E731
    for level, want in ((12, "D1 D2 D3 D4 D5"), (30, "D3 D4 D5 D1 D2"), (60, "D4 D5 D1 D2 D3")):
        L.execute(f"UnitLevel = function() return {level} end")
        assert names() == want.split()
        assert all(("XP" in i.sub) == (level < 60) for i in ns.DungeonItems().values() if i.title)
    L.execute("local ns = ...; ns.planned = ns.DungeonList()[2]", ns)   # (one you planned is never put away)
    assert names() == ["D2", "D4", "D5", "D1", "D3"]


def test_a_full_quest_log_puts_what_makes_room_first():
    L, ns = boot_with_steps("z400 a100 a102 c102 t102 c100 t100")
    fill = "MOCK.log = {} for i = 1, 39 do MOCK.log[i] = { id = 5000 + i, title = 'Q' .. i, complete = false, objs = {} } end "
    L.execute(fill + "MOCK.log[40] = { id = 102, title = 'R', complete = false, objs = { { text = 'x', finished = false } } }")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.st.k == "c" and first.st.q == 102, first.title
    L.execute("MOCK.log[40].complete = true MOCK.log[40].objs[1].finished = true")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.st.k == "t" and first.st.q == 102, first.title
    L.execute("MOCK.log[39] = nil MOCK.log[38] = nil")   # room again: the route's own order
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].st.q in (100, 102)
