"""Learning from play (2026-11-22, the owner: "i guess thats why other addons draw the path to the next location not
just dot and arrow ... do all three? but also maybe we can learn from player data? I would like to use GF to gather data
to make itself better"): spawn groups, the indoor rule, exits and walking routes (Paths.lua), and where mobs, NPCs and
objects are, how long quests take, skips and stalls (Learn.lua)."""
from tests.test_analytics import con  # noqa: F401  (pytest fixture)
from tests.test_guide import boot_with_steps


def boot():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("""MOCK.inside = false; IsIndoors = function() return MOCK.inside end
      MOCK.map = 1441; C_Map.GetBestMapForUnit = function() return MOCK.map end""")
    return L, ns


def walk(L, ns, pts, inside=False):
    for x, y in pts:
        ns.PathSample(1441, x / 100, y / 100, inside)


def test_a_kill_step_aims_at_where_its_mobs_mostly_are_not_a_stray_spawn():
    # Sting of the Scorpid pointed at one Scorpid Worker spawn on the rock above the Den; the rest were in the valley
    L, ns = boot()
    pts = L.table_from([40.7, 68.5] + [41.0, 62.0, 40.5, 61.5, 41.5, 62.5, 40.8, 63.0])
    g = ns.SpawnGroup(pts, 41.2, 68.1)
    assert abs(g.x - 40.95) < 0.1 and abs(g.y - 62.25) < 0.1
    assert ns.SpawnGroup(L.table_from([10.0, 10.0, 50.0, 50.0]), 0, 0) is None   # no group: the nearest point, as before


def test_walking_out_of_a_cave_teaches_the_way_out_and_the_arrow_uses_it():
    L, ns = boot()
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)       # in the Den
    walk(L, ns, [(42.6, 69.2)])                                                 # out of its mouth
    door = ns.PathDoor(1441, 41.2, 68.1)
    assert door and abs(door.x - 42.75) < 0.3 and abs(door.y - 69.25) < 0.3
    # back inside by the trainer, a kill step outside: the arrow points at the way out
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681")
    t = L.table_from({"area": 400, "x": 41.0, "y": 62.0, "objective": True})
    via = ns.PathVia(t)
    assert via.kind == "door"
    L.execute("MOCK.inside = false")
    # someone nearer you than the way out is most likely in here with you (2026-11-27 in game, the owner: "arrow saying
    # hes outside but hes inside": Jorin Croge 26 yd off, the arrow on "42 yd the way out"): straight at them
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681")
    assert ns.PathVia(L.table_from({"area": 400, "x": 41.0, "y": 68.4, "npc": True})) is None
    L.execute("MOCK.inside = false")


def test_a_walked_route_round_an_obstacle_is_followed_when_it_is_no_big_detour():
    L, ns = boot()
    # an L round a cliff: east along y=50, then north up x=60
    route = [(40 + i * 0.5, 50.0) for i in range(41)] + [(60.0, 50 - i * 0.5) for i in range(1, 21)]
    walk(L, ns, route)
    r = ns.PathRoute(1441, 40.0, 50.0, 60.0, 40.0)
    pts = [(p.x, p.y) for p in r.values()]
    assert len(pts) > 10 and abs(pts[-1][0] - 60.25) < 0.5
    # from the start, the arrow points along the walked line (the bend), not straight at the end
    L.execute("MOCK.px, MOCK.py = 0.40, 0.50")
    via = ns.PathVia(L.table_from({"area": 400, "x": 60.0, "y": 40.0}))
    assert via.kind == "route" and abs(via.y - 50.0) <= 0.6 and via.x > 55          # the bend
    # nothing walked near the target: straight at it
    assert ns.PathRoute(1441, 40.0, 50.0, 20.0, 80.0) is None
    # learning off: nothing recorded
    L.execute("GoldfangDB.settings.learn = false")
    ns.PathSample(1441, 0.10, 0.10, False); ns.PathSample(1441, 0.11, 0.10, False)
    assert ns.PathRoute(1441, 10.0, 10.0, 11.0, 10.0) is None


def test_a_walked_route_to_a_cliffs_foot_isnt_the_way_up_to_what_is_on_top():
    # 2026-12-18 in game, the owner under Darkcloud Pinnacle, the Document Chest on its top: squares walked at the cliff's
    # foot were within the target's snap, the walked route to them was taken as the way, and the arrow and both maps went
    # straight up the cliff. A walked route counts only when the walking map lets you walk on from its end to the place
    L, ns = boot()
    walk(L, ns, [(40 + i * 0.5, 50.0) for i in range(31)])                     # east to 55, 50: the cliff's foot
    chest = (55.6, 50.9)                                                      # on the mesa, within the snap
    assert ns.PathRoute(1441, 40.0, 50.0, *chest) is not None                 # (no walking map: the walked route)
    # the walking map says the last stretch crosses a cliff: no walked route (the arrow takes the walking map's way)
    L.execute("""ns_cliff = true""")
    L.eval("""function(ns)
      ns.WorldOf = function(map, x, y) return 1, x * 1000, y * 1000 end
      ns.WalkLineOpen = function(c, an, aw, bn, bw) return not (ns_cliff and math.abs(bw - 509) < 2) end
    end""")(ns)
    L.execute("MOCK.t = (MOCK.t or 0) + 100")
    ns.PathReachReset()
    assert ns.PathRoute(1441, 40.0, 50.0, *chest) is None
    # the same with nothing between: the walked route, as before
    L.execute("ns_cliff = false")
    ns.PathReachReset()
    assert ns.PathRoute(1441, 40.0, 50.0, *chest) is not None


def test_the_map_line_follows_the_walked_route_and_goes_by_the_way_out():
    # 2026-11-22, the owner: "yes draw the learned path on the map too"
    L, ns = boot()
    route = [(40 + i * 0.5, 50.0) for i in range(41)] + [(60.0, 50 - i * 0.5) for i in range(1, 21)]
    walk(L, ns, route)
    line, walked = ns.PathLine(1441, 40.0, 50.0, 60.0, 40.0)
    pts = [(p.x, p.y) for p in line.values()]
    assert walked and pts[0] == (40.0, 50.0) and pts[-1] == (60.0, 40.0)
    assert 3 <= len(pts) <= 6                                         # the bend kept, the walked squares between dropped
    assert any(abs(x - 60.25) < 0.5 and abs(y - 50.25) < 0.5 for x, y in pts)   # round the corner, not across it
    straight, walked = ns.PathLine(1441, 40.0, 50.0, 20.0, 80.0)
    assert not walked and len(list(straight.values())) == 2           # nothing walked there: straight, as before
    # on the map: the leg to the step is drawn as the walked pieces
    L.execute("MOCK.px, MOCK.py = 0.40, 0.50")
    L.eval("function(ns) ns.GuideMapPoints = function() return { { n = 1, x = 60.0, y = 40.0, title = 'There' } } end end")(ns)
    canvas = L.eval("CreateFrame('Frame')")
    nl, nm, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    assert nm == 1 and nl == len(pts) - 1
    # indoors by a learned way out: the line goes to it first
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)
    walk(L, ns, [(42.6, 69.2)])
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681")
    L.eval("function(ns) ns.GuideMapPoints = function() return { { n = 1, x = 41.0, y = 62.0, title = 'Out' } } end end")(ns)
    nl, nm, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    assert nl >= 2                                                    # you -> the way out -> the step


def test_indoors_a_kill_step_is_not_you_are_here_through_the_roof():
    L, ns = boot()
    L.execute("""MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681
      CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end""")
    ns.ArrowTarget(L.table_from({"area": 400, "x": 41.25, "y": 68.15, "objective": True}), "Sting of the Scorpid", "right here")
    text = L.eval("GoldfangArrow and GoldfangArrow.dist and GoldfangArrow.dist:GetText() or ''") or ""
    assert text == "|cff8d8b85It's outside: head out the door|r"           # not "You're here"


def test_where_you_loot_talk_and_hand_in_is_learned_and_used():
    L, ns = boot()
    L.execute("""MOCK.px, MOCK.py = 0.33, 0.39
      GetNumLootItems = function() return 1 end
      GetLootSourceInfo = function() return 'Creature-0-1-2-3-20-00001', 1 end""")
    for x in (0.330, 0.335, 0.340):
        L.execute(f"MOCK.px = {x}; MOCK.fire('LOOT_OPENED')")
    pts = list(ns.LearnedSpawns(ns.QNpc(20), 400).values())
    assert len(pts) == 6 and abs(pts[0] - 33.0) < 0.05                  # three corpses where you killed them
    # talking to a quest giver: it's where you found it, not where the data had it
    L.execute("""MOCK.px, MOCK.py = 0.50, 0.55
      UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-10-000AB' or nil end
      MOCK.fire('GOSSIP_SHOW')""")
    sp = ns.QNpc(10).spawns
    assert abs(sp[400][1] - 50.0) < 0.05 and abs(sp[400][2] - 55.0) < 0.05
    # a quest's minutes: your playing time from accepting it to handing it in, in the same login; from two goes on
    # (2026-11-25, the owner: "I'm not rushing when I play ... I spend a lot of time doing nothing")
    est = ns.Quest(100).mins
    L.execute("""MOCK.gt = 1000; GetTime = function() return MOCK.gt end
      MOCK.fighting = true; UnitAffectingCombat = function() return MOCK.fighting end
      function Play(mins, idle)   -- (5-second ticks; idle: standing still out of a fight)
        MOCK.fighting = not idle
        for i = 1, mins * 12 do MOCK.gt = MOCK.gt + 5; Goldfang_NS.LearnTick(5) end
      end""")
    L.globals().Goldfang_NS = ns
    L.execute("MOCK.fire('QUEST_ACCEPTED', 3, 100); Play(12); MOCK.fire('QUEST_TURNED_IN', 100, 0, 0)")
    assert ns.Quest(100).mins == est                                    # (one go: not yet)
    # the second go: 14 minutes playing and 20 standing about (the clock stops a minute in)
    L.execute("MOCK.fire('QUEST_ACCEPTED', 3, 100); Play(14); Play(20, true); MOCK.fire('QUEST_TURNED_IN', 100, 0, 0)")
    assert L.eval("GoldfangDB.learn.qmin[100]") == "12,15"
    assert ns.Quest(100).mins == 12
    L.execute("MOCK.fighting = true")
    # skips and stalls
    ns.LearnSkip(100); ns.LearnSkip(100)
    assert L.eval("GoldfangDB.learn.skip[100]") == 2
    L.execute("ns_first = true")
    ns.LearnFirst(101)
    ns.LearnTick(25 * 60)                                               # 25 minutes of play (not AFK, not in town)
    ns.LearnFirst(102)
    assert L.eval("GoldfangDB.learn.stuck[101]") == "25"                 # the last few stalls, "m,m,m"


def test_the_companion_reads_what_was_learned_and_can_share_it_without_names(con):  # noqa: F811
    from wowgold import ingest, share
    db = {"paths": {"v": 1, "maps": {1441: {"e": {float(100 * 200 + 50) * 40000 + 100 * 200 + 51: 3}, "d": {float(8551): 2}}}},
          "learn": {"mob": {3124: "400:40.9,62.1;400:41.2,61.8"}, "npc": {3145: "400:42.9,69.2", 3146: "400:42.1,69.8:i"}, "obj": {},
                    "qmin": {788: "12,14"}, "skip": {788: 3}, "stuck": {792: 25}, "qv": 2}}
    stats = ingest.ingest_learning(con, db)
    assert stats == {"learned_path_edges": 1, "learned_doors": 1, "learned_mob_points": 2, "learned_places": 2, "learned_quests": 2}
    # found indoors (":i", 2026-11-22): kept as a flag; a place from before it reads as outdoors
    assert con.execute("SELECT id, inside FROM learn_places ORDER BY id").fetchall() == [(3145, 0), (3146, 1)]
    assert con.execute("SELECT map, a, b, n FROM learn_paths").fetchall() == [(1441, 100 * 200 + 50, 100 * 200 + 51, 3)]
    assert con.execute("SELECT quest, minutes, skips, stuck FROM learn_quests ORDER BY quest").fetchall() == [
        (788, "12,14", 3, None), (792, None, None, 25)]
    ingest.ingest_learning(con, db)                                       # the current state: read again, not doubled
    assert con.execute("SELECT COUNT(*) FROM learn_mobs").fetchone()[0] == 2
    b = share.bundle(con)
    assert b["mobs"] == [[3124, 400, 41.0, 62.0], [3124, 400, 41.0, 62.0]]   # half a percent of the map
    assert sorted(b["places"]) == [["n", 3145, 400, 43.0, 69.0, 0], ["n", 3146, 400, 42.0, 70.0, 1]]
    assert len(b["paths"]) == 1 and b["questtimes"]
    assert "paths" in share.summary(b)


# ------------------------------------------------------------------ the companion plans with your own quest times
# (2026-11-22, the owner wants the companion to use your own quest times; and on steps you get stuck on: "Lower its
# priority")

def _fast_db(monkeypatch):
    """Four alike level 25 quests from one giver (the same estimate each), the route as one leg of the pool."""
    from tests.test_guide import DB, _one_leg, _q
    from wowgold import routetime as RT
    _one_leg(monkeypatch)
    # (four quests never reach 60: the rest at grinding's pace, routetime.hours' finish, would outweigh everything the
    # paths differ by; here the paths are compared on what they do)
    real = RT.hours
    monkeypatch.setattr(RT, "hours", lambda *a, finish=False, **k: real(*a, **k))
    quests = {500 + i: _q(f"Scouts {i}", 25, 10, obj={"n": [20]}, counts={20: 8}, xp=2000, money=500) for i in range(4)}
    return dict(DB, quests=quests)


def test_your_own_quest_time_is_the_middle_one_held_near_the_estimate():
    from wowgold import guide as G
    assert G.own_minutes(6.0, None) == 6.0 and G.own_minutes(6.0, {}) == 6.0     # nothing learned: the estimate
    assert G.own_minutes(6.0, {"times": [12.0, 14.0], "stuck": None}) == 12.0    # the lower middle, as the game's
    assert G.own_minutes(6.0, {"times": [3.0, 40.0, 5.0], "stuck": None}) == 5.0  # one long time doesn't count
    assert G.own_minutes(6.0, {"times": [200.0, 210.0], "stuck": None}) == 24.0   # left in the log: 4x the estimate at most
    assert G.own_minutes(6.0, {"times": [0.0, 0.0], "stuck": None}) == 1.5        # handed straight back: a quarter at least
    assert G.own_minutes(1.0, {"times": [0.0, 0.0], "stuck": None}) == 0.5        # and never under half a minute
    assert G.own_minutes(6.0, {"times": [200.0], "stuck": None}) == 6.0           # one go isn't how long it takes
    # a stall: its minutes when slower, never quicker, and not a whole evening away
    assert G.own_minutes(6.0, {"times": [], "stuck": 25.0}) == 25.0
    assert G.own_minutes(6.0, {"times": [12.0, 12.0], "stuck": 10.0}) == 12.0
    assert G.own_minutes(6.0, {"times": [], "stuck": 600.0}) == 240.0


def test_the_companion_reads_your_quest_times_and_stalls_and_an_old_database_has_none(con):  # noqa: F811
    import sqlite3
    from wowgold import guide as G, ingest
    assert G.learned_quests(con) == {}                                       # nothing learned yet
    assert G.learned_quests(sqlite3.connect(":memory:")) == {}               # a database from before learning
    # (times from before the idle rule, no "qv": set aside, 2026-11-25)
    ingest.ingest_learning(con, {"learn": {"qmin": {788: "12,14", 790: "x,"}, "skip": {789: 2}, "stuck": {792: 25}}})
    assert G.learned_quests(con) == {}
    ingest.ingest_learning(con, {"learn": {"qmin": {788: "12,14", 790: "x,"}, "skip": {789: 2}, "stuck": {792: 25}, "qv": 2}})
    assert G.learned_quests(con) == {788: {"times": [12.0, 14.0], "stuck": None}, 792: {"times": [], "stuck": 25.0}}


def test_the_fast_path_and_quests_lua_use_your_quest_times_and_nothing_learned_changes_nothing(monkeypatch):
    from wowgold import guide as G, questdb as QD
    db = _fast_db(monkeypatch)
    before = G.build_steps(db, ("H",))
    est = db["quests"][500]["mins"]
    lua = QD.render(db, 0)
    db = _fast_db(monkeypatch)
    assert G.build_steps(dict(db, learned={}), ("H",)) == before and QD.render(db, 0) == lua   # byte for byte
    assert "a500" in before["H"].split()
    # 500 takes you four times as long as the others: under the usual XP a minute, the levelling route (Fast's) leaves it out
    db = _fast_db(monkeypatch)
    steps = G.build_steps(dict(db, learned={500: {"times": [est * 5, est * 4], "stuck": None}}), ("H",))
    assert db["quests"][500]["mins"] == round(est * 4, 1) and db["quests"][501]["mins"] == est
    assert "a500" not in steps["H"].split() and "a501" in steps["H"].split()
    # the gold path goes by gold a minute (wowgold.journey, 2026-11-23): four times as long pays a quarter as much for your
    # time, so it can go from gold too; the completionist's keeps it
    assert "a500" in steps["H.all"].split()
    assert QD.render(db, 0) == lua               # Quests.lua's minutes stay the estimates: the game puts yours on itself
    # a step you were stuck on 40 minutes: slower than the data says, so the levelling route drops it (and gold, a minute's
    # gold being what it goes by); the completionist's keeps it
    db = _fast_db(monkeypatch)
    steps = G.build_steps(dict(db, learned={501: {"times": [], "stuck": 40.0}}), ("H",))
    assert db["quests"][501]["mins"] == 40.0
    assert "a501" not in steps["H"].split() and "a501" in steps["H.all"].split()


def test_the_release_package_ships_the_estimate_not_your_quest_times():
    import inspect
    from wowgold import questdb as QD, release
    assert "own_times=False" in inspect.getsource(release.build_quests)
    src = inspect.getsource(QD.build)
    assert 'db["learned"] = learned_quests(con) if own_times else {}' in src
    assert src.index('db["learned"]') < src.index("build_steps(db")


def test_the_release_package_ships_classics_drop_rates_not_your_looting():
    """2026-11-22, the owner: the release's Quests.lua had your own drop rates (source 1, "yours"); now Classic's only."""
    import inspect
    from wowgold import questdb as QD, release
    assert "own_drops=False" in inspect.getsource(release.build_quests)
    src = inspect.getsource(QD.build)
    assert src.index("if not own_drops:") < src.index("for iid in sorted(set(drop_items or ())")

MAP_OPEN = """
UIParent.GetEffectiveScale = function() return 1 end
local canvas = CreateFrame('Frame'); canvas:SetSize(1000, 1000); canvas.GetEffectiveScale = function() return 1 end
MOCK.starts = {}
local function keepStart()   -- a line that keeps where it starts
  local ln = CreateFrame('Frame')
  ln.SetStartPoint = function(s, _, _, x, y) s.sx, s.sy = x, y end
  MOCK.starts[#MOCK.starts + 1] = ln
  return ln
end
canvas.CreateLine = keepStart
-- (the lines are drawn on Goldfang's own frame on the canvas, Pins.lua's lineHost: its frames' lines kept too)
local make = CreateFrame
CreateFrame = function(kind, name, parent, ...)
  local f = make(kind, name, parent, ...)
  if parent == canvas then
    f.CreateLine = keepStart
    f.SetFrameLevel = function(s, n) s._level = n end
    f.GetFrameLevel = function(s) return s._level end
  end
  return f
end
WorldMapFrame = CreateFrame('Frame'); WorldMapFrame.ScrollContainer = { Child = canvas }
WorldMapFrame.GetMapID = function() return 1441 end
MOCK.builds, MOCK.guide = 0, 0
"""


def test_the_map_line_keeps_up_with_you_while_the_map_is_open():
    # 2026-11-22, the owner: "the map line goes stale while the map is open"
    L, ns = boot()
    L.execute(MAP_OPEN)
    L.eval("""function(ns)
      local build = ns.BuildPins
      ns.BuildPins = function() MOCK.builds = MOCK.builds + 1; return build() end
      ns.GuideMapPoints = function() MOCK.guide = MOCK.guide + 1; return { { n = 1, x = 60.0, y = 40.0, title = 'There' } } end
    end""")(ns)
    L.execute("MOCK.px, MOCK.py = 0.40, 0.50")
    tick = L.eval("function(ns, dt) MOCK.gametime = MOCK.gametime + dt; ns.PinsTicker:GetScript('OnUpdate')(ns.PinsTicker, dt) end")
    for _ in range(3):
        tick(ns, 1.0)                                                     # opened: pins built, everything drawn
    first = lambda: (L.eval("MOCK.starts[1].sx"), L.eval("MOCK.starts[1].sy"))
    assert first() == (400.0, -500.0)
    builds, drawn = L.eval("MOCK.builds"), L.eval("MOCK.guide")
    L.execute("MOCK.px = 0.45"); tick(ns, 1.0)                           # walked 5% east with the map open
    assert first() == (450.0, -500.0) and L.eval("MOCK.guide") == drawn + 1
    assert L.eval("MOCK.builds") == builds                                # the line alone: no pins rebuilt
    L.execute("MOCK.px = 0.451"); tick(ns, 1.0)                          # a step: not worth a redraw
    assert L.eval("MOCK.guide") == drawn + 1
    L.execute("MOCK.px = 0.47"); tick(ns, 0.5)                           # moved, but under a second since the last look
    assert L.eval("MOCK.guide") == drawn + 1
    tick(ns, 0.6)
    assert first() == (470.0, -500.0) and L.eval("MOCK.guide") == drawn + 2
    L.execute("WorldMapFrame:Hide(); MOCK.px = 0.30"); tick(ns, 1.0)     # map shut: nothing drawn
    assert L.eval("MOCK.guide") == drawn + 2 and L.eval("MOCK.builds") == builds


def test_a_quest_giver_found_indoors_is_reached_by_its_way_in():
    # 2026-11-22, the owner: quest givers inside buildings, the arrow should go to the door first
    L, ns = boot()
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)       # in the building
    walk(L, ns, [(42.6, 69.2)])                                                 # out of its door
    # talking to Cliffwatcher Longhorn (Pacify the Centaur's giver) inside it
    L.execute("""MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681
      UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-10-000AB' or nil end
      MOCK.fire('GOSSIP_SHOW')""")
    assert L.eval("GoldfangDB.learn.npc[10]") == "400:41.2,68.1:i"
    n = ns.QNpc(10)
    assert n.inside and abs(n.spawns[400][1] - 41.2) < 0.01 and abs(n.spawns[400][2] - 68.1) < 0.01
    # a place learned before the flag: still read, not indoors
    L.execute("GoldfangDB.learn.npc[10] = '400:41.2,68.1'")
    n = ns.QNpc(10)
    assert n.inside is None and abs(n.spawns[400][1] - 41.2) < 0.01
    L.execute("GoldfangDB.learn.npc[10] = '400:41.2,68.1:i'")
    # the guide's step carries it
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.50, 0.80")
    ns.GuideInvalidate()
    step = ns.GuideSteps(1)[1]
    assert step.title == "Accept Pacify the Centaur" and step.where.inside
    # outside: the arrow goes to the way in first
    via = ns.PathVia(step.where)
    assert via.kind == "door" and via.into and abs(via.x - 42.75) < 0.3 and abs(via.y - 69.25) < 0.3
    L.execute("CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end")
    ns.ArrowTarget(step.where, step.title, "here")
    assert "to the door" in L.eval("GoldfangArrow.text:GetText()")   # (the way: its own line)
    # the map line: you -> the way in -> the step
    pts = list(ns.GuideMapPoints(1441).values())
    assert pts[0].inside
    leg = [(p.x, p.y) for p in ns.PathLeg(1441, 50.0, 80.0, False, 41.2, 68.1, True).values()]
    assert len(leg) == 3 and abs(leg[1][0] - 42.75) < 0.3 and leg[-1] == (41.2, 68.1)
    nl, nm, _ = ns.DrawGuideMap(L.eval("CreateFrame('Frame')"), 1441, 1000, 1000, 1)
    assert nm >= 1 and nl >= 2
    # inside the same building: straight at it
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.inside = true; MOCK.px, MOCK.py = 0.415, 0.683")
    assert ns.PathVia(step.where) is None
    assert len(list(ns.PathLeg(1441, 41.5, 68.3, True, 41.2, 68.1, True).values())) == 2
    # inside another cave far off: out of it first (the way out, not in)
    walk(L, ns, [(19.0, 19.0), (19.4, 19.4)], inside=True)
    walk(L, ns, [(19.8, 19.8)])
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.px, MOCK.py = 0.19, 0.19")
    via = ns.PathVia(step.where)
    assert via.kind == "door" and not via.into and abs(via.x - 19.75) < 0.3
    L.execute("MOCK.inside = false")


def test_the_way_in_is_left_once_reached_and_only_taken_when_it_is_on_the_way():
    """2026-11-25 in game, the owner: "this arrow is pointing to the wrong place": Devrak at the Crossroads, outside by
    the inn you'd been in, sent you 66 yd off to a door, and at it, still outside, "2 yd the way in" for good."""
    L, ns = boot()
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)
    walk(L, ns, [(42.6, 69.2)])
    L.execute("""MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681
      UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-10-000AB' or nil end
      MOCK.fire('GOSSIP_SHOW')""")   # (Cliffwatcher Longhorn, Pacify the Centaur's giver, found inside)
    L.execute("CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end")
    text = lambda: L.eval("GoldfangArrow.text:GetText()")   # (the way: its own line)
    # a door farther from the step than you are: not its way in, straight at it
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.412, 0.672")
    ns.GuideInvalidate()
    step = ns.GuideSteps(1)[1]
    assert step.where.inside
    ns.ArrowTarget(step.where, step.title, "here")
    assert "to the door" not in text()
    # from afar, by the way in...
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.px, MOCK.py = 0.50, 0.80")
    ns.ArrowUpdate()
    assert "to the door" in text()
    # ...at it and still outside: done with it, straight at the step, and still after stepping back out
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.px, MOCK.py = 0.4275, 0.6925")
    ns.ArrowUpdate()
    assert "to the door" not in text()
    L.execute("MOCK.gametime = MOCK.gametime + 5; MOCK.px, MOCK.py = 0.45, 0.72")
    ns.ArrowUpdate()
    assert "to the door" not in text()
    # another step: its own way in again
    ns.ArrowTarget(L.eval("{ area = %d, x = 41.3, y = 68.2, inside = true }" % step.where.area), "Another", "here")
    assert "to the door" in text()


def test_gf_learned_says_what_goldfang_has_learned_so_far():
    """2026-11-22, the owner, while testing: see in game that learning works (/gf learned)."""
    L, ns = boot()
    walk(L, ns, [(40 + i * 0.5, 50.0) for i in range(11)])                      # 10 stretches walked
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4)], inside=True)                     # in the Den...
    walk(L, ns, [(42.6, 69.2)])                                                 # ...and out of its mouth
    L.execute("""local l = GoldfangDB.learn or {}; GoldfangDB.learn = l
      l.npc = { [3441] = '400:41.2,68.1:i', [3442] = '400:45,50' }; l.obj = { [9] = '400:1,2' }
      l.mob = { [3415] = '400:40,60;400:41,61;400:42,62' }; l.qmin = { [100] = '12,14' }; l.skip = { [100] = 1 }""")
    L.globals().SlashCmdList.GOLDFANG("learned")
    chat = "\n".join(L.eval("MOCK.chat").values())
    assert "Learn from your play: on" in chat
    assert "on 1 map" in chat and "1 way out of caves and buildings (1 here)" in chat
    assert "2 NPCs and 1 object where you found them (1 indoors), 1 mob at 3 spots" in chat
    assert "Quest times: 1 quest. Skipped: 1 quest (0 left out). Stalled on: 0 quests." in chat
    assert "From your party: 0 stretches and 0 ways out." in chat
    s = ns.PathStats(1441)
    assert s.edges >= 10 and s.here == s.edges and s.exits == 1
    L.execute("GoldfangDB.settings.learn = false; GoldfangDB.settings.partySync = false")
    L.globals().SlashCmdList.GOLDFANG("learned")
    chat = "\n".join(L.eval("MOCK.chat").values())
    assert "Learn from your play: off" in chat and "(Party sync is off)" in chat


def test_goldfang_measures_each_quest_maps_size_and_the_companion_walks_by_it(con):  # noqa: F811
    # 2026-11-24, the owner: "fix hillsbrad too": every zone had been taken as 1,200 yards across (Hillsbrad is ~4,850,
    # the Barrens ~10,000), so a walk to the far end of a zone and back read as 3 minutes and the route kept them
    L, ns = boot_with_steps("z400 a100 c100 t100")
    sizes = L.eval("GoldfangDB.mapYards")
    assert sizes[1441] == "1000.0,1000.0" and sizes[1413] == "1000.0,1000.0"   # (the test game's maps are 1,000 yards)
    from wowgold import guide as G, ingest, questdb as QD
    assert ingest.ingest_map_yards(con, {"mapYards": {1441: "4400.0,2933.3", 99: "bad"}}) == {"map_sizes": 1}
    assert QD._map_yards(con) == {1441: (4400.0, 2933.3)}
    # walking by each zone's size, and quicker on your mount
    G.set_zones({"zones": {17: "The Barrens", 12: "Elwynn Forest", 400: "Thousand Needles"}})
    assert G.walk_min(10, 17) > 2.5 * G.walk_min(10, 12)
    assert G.walk_min(10, 17, 45) < G.walk_min(10, 17, 30)
    G.set_zones({"zones": {400: "Thousand Needles"}, "yards": {"Thousand Needles": (1000.0, 1000.0)}})
    assert abs(G.walk_min(40, 400) - 40 * 10 / G.YD_PER_MIN) < 1e-9      # (a measured size before Classic's)
    G.set_zones({})


def test_a_giver_found_outdoors_by_a_building_you_walked_into_has_no_way_in():
    """2026-11-25, the owner: "510 yd the way in · Gazrog", who stands outside the Crossroads inn; you'd been in the inn,
    within the indoor grid's reach of his spot (a Barrens square is ~50 yards, and the squares beside it counted too)"""
    L, ns = boot()
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)       # in the inn
    walk(L, ns, [(42.6, 69.2)])                                                 # out of its door
    L.execute("GoldfangDB.learn = GoldfangDB.learn or {}; GoldfangDB.learn.npc = GoldfangDB.learn.npc or {}")
    L.execute("GoldfangDB.learn.npc[10] = '400:41.3,68.3'")                     # met him outdoors, by its wall
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.50, 0.80")
    ns.GuideInvalidate()
    step = ns.GuideSteps(1)[1]
    assert step.title == "Accept Pacify the Centaur" and step.where.outside and not step.where.inside
    via = ns.PathVia(step.where)
    assert not (via and via.kind == "door")
    # and on a big map a square's neighbours aren't "where he stands" (never met him: the grid alone)
    assert ns.PathIndoorAt(1441, 41.25, 68.65)                                  # (the mock's map: 5-yard squares)
    ns.MapYards = L.eval("function() return { w = 10000, h = 6700 } end")      # (the Barrens: 50-yard squares)
    assert not ns.PathIndoorAt(1441, 41.25, 68.65)
    assert ns.PathIndoorAt(1441, 41.2, 68.1)                                    # (its own square still counts)


def test_who_gives_and_takes_a_quest_is_learned_where_you_see_it():
    # 2026-12-02, the overnight research: WoW Forever quests the quest data has no giver for; the game shows you who
    L, ns = boot()
    L.execute("""MOCK.px, MOCK.py = 0.50, 0.55
      UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-10-000AB' or nil end
      MOCK.qid = 777; GetQuestID = function() return MOCK.qid end
      MOCK.fire('QUEST_DETAIL', 0)
      MOCK.fire('QUEST_ACCEPTED', 777)""")
    assert L.eval("GoldfangDB.learn.qs[777]") == "n10@400:50.0,55.0"
    # an item that opened it (QUEST_DETAIL's start item), and one accepted with no offer shown (shared)
    L.execute("MOCK.qid = 778; MOCK.fire('QUEST_DETAIL', 4926); MOCK.fire('QUEST_ACCEPTED', 778)")
    assert L.eval("GoldfangDB.learn.qs[778]").startswith("i4926@")
    L.execute("MOCK.fire('QUEST_ACCEPTED', 779)")
    assert L.eval("GoldfangDB.learn.qs[779]").startswith("?@400:")
    # who takes it: the hand-in's window
    L.execute("MOCK.qid = 777; MOCK.fire('QUEST_COMPLETE')")
    assert L.eval("GoldfangDB.learn.qf[777]") == "n10@400:50.0,55.0"
    # (once: the first giver kept)
    L.execute("MOCK.qid = 777; MOCK.fire('QUEST_DETAIL', 0); MOCK.fire('QUEST_ACCEPTED', 777)")
    assert L.eval("GoldfangDB.learn.qs[777]") == "n10@400:50.0,55.0"


def searched(ns, target):
    """the arrow's way to a target once its walked route is found: searched a frame at a time (ns.WalkPump), straight at
    it meanwhile (2026-12-07, Details > Speed: searched at once it was ~13 ms in the frame a new step was shown)"""
    if ns.PathVia(target) is None:
        ns.WalkPump(1e9)
    return ns.PathVia(target)


def test_the_arrow_aims_past_route_points_you_have_reached_and_walks_on_beside_a_route():
    # 2026-12-02 in game, the owner: "the arrow doesn't swap soon enough ... I'm close to it and kinda past it, I think
    # the radius for me getting there needs to be bigger": walking beside the road to the zeppelin, it held "42 yd along
    # your route" on the road square beside you, though straight on was the way
    L, ns = boot()
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 5000, y = (1 - v.x) * 5000 } end""")
    road = [(50.0, 80 - i * 0.5) for i in range(121)]                       # a road north, y 80 to 20 (1% = 50 yd)
    walk(L, ns, road)
    target = L.table_from({"area": 400, "x": 50.0, "y": 20.0})
    L.execute("MOCK.px, MOCK.py = 0.492, 0.60")                              # 40 yd west of it, going north
    via = searched(ns, target)
    assert via is None or (via.kind == "route" and via.y < 50)               # on north, not across to the road
    # an L round a cliff: the bend is still followed, and once you're within reach of it, the arrow aims past it
    L, ns = boot()
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 5000, y = (1 - v.x) * 5000 } end""")
    walk(L, ns, [(40 + i * 0.5, 50.0) for i in range(41)] + [(60.0, 50 - i * 0.5) for i in range(1, 21)])
    target = L.table_from({"area": 400, "x": 60.0, "y": 40.0})
    L.execute("MOCK.px, MOCK.py = 0.45, 0.50")
    via = searched(ns, target)
    assert via.kind == "route" and abs(via.y - 50.0) <= 0.6 and via.x > 58   # the bend
    L.execute("MOCK.px, MOCK.py = 0.595, 0.50; MOCK.t = (MOCK.t or 0) + 5")  # 25 yd short of it
    L.execute("GetTime = function() return 99999 end")
    via = searched(ns, target)
    assert via is None or via.y < 49.5                                       # past it, up the north leg


def test_the_walked_line_bends_where_you_walked_not_at_every_square():
    """2026-12-06, the owner: the learned-path lines showed square corners, stair-steps from the ~25-yard squares. A
    road walked at a slant and round a bend: the line is the fewest points it bends at, every point of it near a square
    you walked (Paths.lua's NEAR_SQUARE), not the squares' staircase (Douglas-Peucker kept 32 points, 30 corners)"""
    import math
    L, ns = boot()
    route, x, y, ang = [], 30.0, 30.0, math.radians(17)
    for i in range(400):                                   # (a sample each 3.5 yards, a little wobble)
        if i == 220:
            ang = math.radians(70)
        x += 0.07 * math.cos(ang)
        y += 0.07 * math.sin(ang) + 0.01 * math.sin(i / 9)
        route.append((x, y))
    walk(L, ns, route)
    a, b = route[0], route[-1]
    squares = list(ns.PathRoute(1441, *a, *b).values())
    line, walked = ns.PathLine(1441, *a, *b)
    pts = [(p.x, p.y) for p in line.values()]
    assert walked and pts[0] == a and pts[-1] == b
    assert len(pts) <= 10 < len(squares)
    turns = 0
    for p, q, r in zip(pts, pts[1:], pts[2:]):
        v1, v2 = (q[0] - p[0], q[1] - p[1]), (r[0] - q[0], r[1] - q[1])
        cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2))
        turns += math.degrees(math.acos(max(-1, min(1, cos)))) > 20
    assert turns <= 2                                      # (the bend, its corner cut; not a step each few squares)
    walked_sq = {(math.floor(x * 2), math.floor(y * 2)) for x, y in route}
    for p, q in zip(pts[1:-2], pts[2:-1]):                 # (every point of it within ~20 yards of where you walked;
                                                           # the ends: where you are and the step, joined to the line)
        n = max(1, int(math.dist(p, q) / 0.05))
        for k in range(n + 1):
            sx, sy = (p[0] + (q[0] - p[0]) * k / n) * 2, (p[1] + (q[1] - p[1]) * k / n) * 2
            assert any((cx + 0.5 - sx) ** 2 + (cy + 0.5 - sy) ** 2 <= 0.85 ** 2 or (cx, cy) == (math.floor(sx), math.floor(sy))
                       for cx, cy in walked_sq if abs(cx - sx) < 2 and abs(cy - sy) < 2)
    # where the walking map says a line crosses ground you can't walk (a cliff, a wall: Walk.lua), it isn't drawn: the
    # line keeps to the walked squares' own steps there (the ends: where you are and the step)
    L, ns = boot()
    walk(L, ns, route)
    L.eval("""function(ns)
      ns.WalkHasMap = function() return true end
      ns.WorldOf = function(map, x, y) return 1, -y * 5000, -x * 5000 end
      ns.WalkLineClear = function() return false end
    end""")(ns)
    kept, _ = ns.PathLine(1441, *a, *b)
    assert len(list(kept.values())) == len(squares)


def test_no_walked_route_searches_pile_up_in_a_fight():
    # 2026-12-18, the owner's Goldfang Perf: 28 frames of walking searches after every fight's end, the arrow having
    # asked for the walked route from every square crossed in the fight, a search each. None in a fight, one a place
    L, ns = boot()
    walk(L, ns, [(40 + i * 0.5, 50.0) for i in range(41)] + [(60.0, 50 - i * 0.5) for i in range(1, 21)])
    L.execute("MOCK.jobs = {}")
    L.eval("function(ns) local real = ns.WalkLater; ns.WalkLater = function(k, run, done, f) "
           "table.insert(MOCK.jobs, k); return real(k, run, done, f) end end")(ns)
    L.eval("function(ns) ns.InCombat = function() return MOCK.fight == true end end")(ns)
    L.execute("MOCK.fight = true")
    for k in range(5):
        ns.PathRoute(1441, 40.0 + k, 50.0, 60.0, 40.0, True)
    assert len(L.eval("MOCK.jobs")) == 0                       # (in a fight: none queued)
    L.execute("MOCK.fight = false")
    for k in range(5):
        ns.PathRoute(1441, 40.0 + k, 50.0, 60.0, 40.0, True)
    assert len(L.eval("MOCK.jobs")) == 1                       # (out of it: one for the place, not one a square)
