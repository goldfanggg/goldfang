"""Where the arrow sends you for a kill step (2026-11-23 in game: it went to 3 Scorpid Worker spawns by the Den, "where
I am i'm waiting on respawns as there arent many mobs", while the valley had 7; the owner: "yes do both, 1 minute and
5 minutes is fine"): the most spawns for the walk, and a group worked out is set aside until its mobs are back."""
from tests.test_learning import boot

# Scorpid Worker (3124) in Durotar, from the quest data
SCORPIDS = [40.9, 62, 46.8, 60, 42, 58.4, 45.2, 72.8, 40.1, 67.8, 43.3, 58.4, 47.1, 63, 46.4, 60.1, 47.2, 64, 40.7, 66.8,
            39.4, 61.1, 41.3, 70.6, 40.8, 65.8, 47.1, 61.3, 43.2, 73.6, 42.8, 58.5, 41.8, 65.8, 40.7, 68.5, 41.4, 60.4,
            40, 63.4]


def test_the_group_with_the_most_spawns_for_the_walk_beats_the_nearest_three():
    L, ns = boot()
    g = ns.SpawnGroup(L.table_from(SCORPIDS), 42.3, 71.9, 400)
    assert g.n >= 5 and g.x < 41.5 and g.y < 70                      # into the valley, not 43, 72 by the Den
    # where you stand among as many as anywhere else: there
    here = ns.SpawnGroup(L.table_from(SCORPIDS), 40.8, 66.5, 400)
    assert abs(here.x - 40.8) < 0.6 and abs(here.y - 66.5) < 1.2


def test_a_worked_out_group_is_set_aside_for_five_minutes_then_comes_back():
    L, ns = boot()
    L.execute("""MOCK.gametime = 1000; MOCK.inview = 0
      ns_wanted = function() return MOCK.inview end
      UnitAffectingCombat = function() return MOCK.fighting end
      GetCVar = function() return '1' end""")
    ns.WantedInView = L.eval("function() return MOCK.inview end")
    pts = L.table_from(SCORPIDS)
    g = ns.SpawnGroup(pts, 40.8, 66.5, 400)
    where = L.eval("function(x, y) return { area = 400, x = x, y = y, group = true } end")(g.x, g.y)
    ids = L.eval("{ [3124] = true }")
    watch = lambda: ns.SpawnWatch(where, ids, 40.8, 66.5, L.eval("MOCK.gametime"))
    assert not watch()                                                  # nothing in view: the minute starts
    L.execute("MOCK.gametime = 1030; MOCK.inview = 1")
    assert not watch()                                                  # one spawned: still worth staying
    L.execute("MOCK.gametime = 1040; MOCK.inview = 0")
    assert not watch()
    L.execute("MOCK.gametime = 1070; MOCK.fighting = true")
    assert not watch()                                                  # in a fight: not quiet
    L.execute("MOCK.gametime = 1080; MOCK.fighting = false")
    assert not watch()
    L.execute("MOCK.gametime = 1141")
    assert watch()                                                      # a minute with nothing: set aside
    nxt = ns.SpawnGroup(pts, 40.8, 66.5, 400)
    assert (nxt.x - g.x) ** 2 + (nxt.y - g.y) ** 2 > 2.5 ** 2          # the next group along
    L.execute("MOCK.gametime = 1141 + 301")
    back = ns.SpawnGroup(pts, 40.8, 66.5, 400)
    assert abs(back.x - g.x) < 0.01 and abs(back.y - g.y) < 0.01        # five minutes on: respawned, back to it


def test_a_group_isnt_set_aside_when_you_arent_there_or_cant_see_mobs():
    L, ns = boot()
    L.execute("MOCK.gametime = 1000; GetCVar = function() return MOCK.plates end; MOCK.plates = '0'")
    ns.WantedInView = L.eval("function() return 0 end")
    where = L.eval("{ area = 400, x = 40.8, y = 66.5, group = true }")
    ids = L.eval("{ [3124] = true }")
    for t in (1000, 1100):                                               # enemy nameplates off: never "nothing in view"
        assert not ns.SpawnWatch(where, ids, 40.8, 66.5, t)
    L.execute("MOCK.plates = '1'")
    for t in (1200, 1300):                                               # 10% of the map away
        assert not ns.SpawnWatch(where, ids, 50.8, 66.5, t)


def test_the_guide_moves_the_arrow_on_once_a_group_is_worked_out():
    from tests.test_addon_lua import load_addon
    from tests.test_guide import DATA, OPP_SETUP, SETUP, DB, QD
    # Galak Scouts in two camps: three where you stand, three further on
    npcs = {**DB["npcs"], 20: {**DB["npcs"][20], "spawns": {400: [(33.0, 39.0), (34.0, 40.0), (33.5, 39.5),
                                                                  (45.0, 45.0), (45.5, 45.5), (46.0, 45.0)]}}}
    db = dict(DB, npcs=npcs, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GetCVar = function() return '1' end; MOCK.gametime = 5000; MOCK.px = 0.335; MOCK.py = 0.395
      MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }""")
    ns.WantedInView = L.eval("function() return 0 end")
    ns.GuideInvalidate()
    w = ns.GuideSteps(1)[1].where
    assert w.group and w.ids[20] and abs(w.x - 33.5) < 0.1                # the camp you're in
    for t in (5000, 5004, 5030, 5065):                                      # (5000 arms the 3 s check)
        ns.GuideTick(t)
        ns.GuideTick(t + 0.02)   # (the pass, a frame at a time)
    w = ns.GuideSteps(1)[1].where
    assert abs(w.x - 45.5) < 0.2 and abs(w.y - 45.2) < 0.2               # worked out: the next camp


def test_a_named_mob_not_at_the_nearer_of_its_spots_sends_the_arrow_to_the_next():
    # 2026-12-12 in game, the owner in Durnholde Keep's building at Jailor Eston's nearer spot (75.3, 41.7), the jailor
    # at the other (79.6, 41.8): "telling me to go here but the jailor isnt here?". Two spots make no group; the nearer
    # one is watched as a group is, and 15 seconds there with him not in view sets it aside
    L, ns = boot()
    L.execute("""MOCK.gametime = 1000; GetCVar = function() return '1' end
      UnitAffectingCombat = function() return false end""")
    ns.WantedInView = L.eval("function() return 0 end")
    pts = L.table_from([79.6, 41.8, 75.3, 41.7])
    assert ns.SpawnGroup(pts, 75.0, 41.7, 400) is None                   # (two spots: no group)
    s = ns.SpawnSpot(pts, 75.0, 41.7, 400)
    assert (s.x, s.y) == (75.3, 41.7)
    where = L.eval("function(x, y) return { area = 400, x = x, y = y, group = true, spot = true } end")(s.x, s.y)
    ids = L.eval("{ [2427] = true }")
    assert not ns.SpawnWatch(where, ids, 75.0, 41.7, 1000)              # there, nobody in view: 15 s starts
    assert not ns.SpawnWatch(where, ids, 75.0, 41.7, 1010)
    assert ns.SpawnWatch(where, ids, 75.0, 41.7, 1016)                   # not here: set aside
    L.execute("MOCK.gametime = 1016")
    s2 = ns.SpawnSpot(pts, 75.0, 41.7, 400)
    assert (s2.x, s2.y) == (79.6, 41.8)                                  # the other spot
    # not at the spot (3 map percent off): never set aside
    assert not ns.SpawnWatch(where, ids, 72.0, 41.7, 1100) and not ns.SpawnWatch(where, ids, 72.0, 41.7, 1200)


# ---------------------------------------------------------------- a share a frame (2026-12-29)

def _paused(L, ns, ask):
    """what ask gives in one go, and in a coroutine that stops at every pause; how many pauses"""
    return L.eval("""function(ns, ask)
      local whole = ask(ns)
      local n, out = 0, nil
      local slice = ns.GuideSlice
      ns.GuideSlice = function() coroutine.yield() end
      local co = coroutine.create(function() out = ask(ns) end)
      repeat local ok, err = coroutine.resume(co); assert(ok, err); n = n + 1 until coroutine.status(co) == 'dead'
      ns.GuideSlice = slice
      return whole, out, n - 1
    end""")(ns, ask)


def test_a_long_list_of_spawns_is_grouped_a_share_a_frame_to_the_same_group():
    """~3 ms in one go for a few hundred spawns, in the Barrens (the speed check on 0.29.148's build)"""
    L, ns = boot()
    whole, out, pauses = _paused(L, ns, L.eval("""function(ns)
      local pts = {}   -- (a new list each time: a list's groups are kept)
      for i = 0, 299 do pts[#pts + 1] = (i * 37) % 97 + (i % 7) / 10; pts[#pts + 1] = (i * 53) % 89 + (i % 5) / 10 end
      local g = ns.SpawnGroup(pts, 40, 60, 400)
      return g.x .. ' ' .. g.y .. ' ' .. g.n
    end"""))
    assert whole == out and pauses >= 25


def test_a_pass_never_pauses_inside_a_protected_call():
    """Lua 5.1 can't: the pause was an error, and a step kept the words it had"""
    L, ns = boot()
    L.execute("GF_ERR = nil")
    got = L.eval("""function(ns)
      local slice, seen = ns.GuideSlice, nil
      local r = { ns.GuideWhole(function(a, b) ns.GuideSlice('a test'); return a + b, 'x' end, 2, 3) }
      local bad = { ns.GuideWhole(function() error('no') end) }
      return tostring(r[1]) .. ' ' .. r[2] .. ' ' .. r[3] .. ' ' .. tostring(bad[1])
    end""")(ns)
    assert got == "true 5 x false"
    import re
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "addon" / "Goldfang_Guide"
    for f in ("Guide.lua", "GuideText.lua", "GuideOrder.lua", "GuideRoute.lua"):
        text = (src / f).read_text(encoding="utf-8")
        assert not re.search(r"\bpcall\((ns\.Guide\w*Text|state)\b", text), f
