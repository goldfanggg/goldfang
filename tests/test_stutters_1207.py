"""The stutters Details > Settings > Help > Speed still listed on 0.29.41 (2026-12-07 in game, the owner's Tauren at 24 in
the Barrens): "Guide: showing the step" 47.7 ms and "Next box" 46.8 (the whole route worked out inside the box's
redraw, at a flight master), "Guide #1" 26 and "working out the steps" 25.8 (a pass's share of a frame running on past
its 5 ms). The speed check never saw them: the guide's passes run in a coroutine, and Lua 5.1 hooks a coroutine only if
told to, so their work went uncounted and their clock stood still."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_guide import SETUP, asked, settle   # noqa: E402
from tests.test_opportunities import DATA, SETUP as OPP_SETUP   # noqa: E402
from tests.test_quests import DB   # noqa: E402
from wowgold import questdb as QD   # noqa: E402
from tests import test_guide_hold as H   # noqa: E402
from wowgold import dryrun as D   # noqa: E402


def boot(clock=False):
    """test_guide's boot; clock: the game's millisecond clock, a millisecond on at each look"""
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103"})
    tick = "MOCK.ms = 0; debugprofilestop = function() MOCK.ms = MOCK.ms + 1; return MOCK.ms end\n" if clock else ""
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + tick)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


# ---------------------------------------------------------------- the speed check sees the passes

def test_the_speed_checks_count_goes_on_inside_coroutines():
    L, dbg = D.runtime(with_debug=True)
    L.execute("MOCK = MOCK or {}")
    L.eval(D.COUNT_HOOK)(dbg)
    main, inside = L.execute("""
      local k0 = MOCK.k
      local x = 0
      for i = 1, 100000 do x = x + i end
      local main = MOCK.k - k0
      local co = coroutine.create(function() local y = 0; for i = 1, 100000 do y = y + i end end)
      k0 = MOCK.k
      coroutine.resume(co)
      return main, MOCK.k - k0""")
    assert main > 100 and abs(inside - main) <= 2                     # (the same loop, the same count: it was 0)


# ---------------------------------------------------------------- the guide's passes

def test_a_pass_with_a_small_share_takes_many_frames_and_finds_what_a_whole_one_does():
    L, ns = boot()
    whole = [(s.title, s.sub) for s in ns.GuideSteps(3).values()]
    L2, ns2 = boot(clock=True)                                         # (each look at the clock a millisecond on)
    ns2.GuideSteps(3)
    ns2.GuideRedo()
    assert ns2.GuideRefreshBusy()
    frames = 0
    while ns2.GuideRefreshBusy() and frames < 10000:
        ns2.GuidePassStep(1e-9)                                          # (a share that's spent at the first look)
        frames += 1
    assert frames > 1 and not ns2.GuideRefreshBusy()
    assert [(s.title, s.sub) for s in ns2.GuideSteps(3).values()] == whole


def test_the_slice_check_does_nothing_outside_a_pass():
    L, ns = boot()
    ns.GuideSlice()                                                      # (no coroutine to yield: no error)
    assert len(ns.GuideSteps(3)) > 0


def test_what_changes_as_you_play_is_worked_out_a_frame_at_a_time_the_steps_on_show_meanwhile():
    L, ns = boot()
    first = [s.title for s in ns.GuideSteps(3).values()]
    L.execute("MOCK.redraws = 0; local ns = ...; local r = ns.RefreshTracker; ns.RefreshTracker = function(...) MOCK.redraws = MOCK.redraws + 1; return r(...) end", ns)
    ns.GuideRedo()                                                       # (a town stop done, a flight learned: Visit, Travel)
    assert ns.GuideRefreshBusy() and L.eval("MOCK.redraws") == 0      # (nothing worked out in this frame)
    assert [s.title for s in ns.GuideSteps(3).values()] == first       # (the steps of now, on show)
    settle(ns)
    assert not ns.GuideRefreshBusy() and L.eval("MOCK.redraws") == 1


def test_a_pass_takes_less_of_a_frame_the_pins_or_the_next_box_already_took():
    L, ns = boot()
    ns.GuideSteps(3)
    L.execute("MOCK.clock = 0; debugprofilestop = function() return MOCK.clock end; GetTime = function() return 100 end")
    ns.FrameNote(3.5)                                                    # (the pins took 3.5 ms of this frame)
    assert ns.FrameUsed() == 3.5
    L.execute("GetTime = function() return 100.02 end")                 # (the next frame)
    assert ns.FrameUsed() == 0


# ---------------------------------------------------------------- the camps' holds, quicker, the same

def test_a_spot_in_two_camps_is_held_by_the_higher_one_as_before():
    camps = H.CAMP + ";40,46,3,12,13,0,,Vile Fin Tidehunter;40,46,3,11,12,1,,Vile Fin Shorecreeper"
    npcs = {**H.NPCS,
            62: {"name": "Vile Fin Tidehunter", "min": 12, "max": 13, "zone": 400, "f": None, "spawns": {400: H.MUCK}},
            63: {"name": "Vile Fin Shorecreeper", "min": 11, "max": 12, "zone": 400, "f": None, "spawns": {400: H.MUCK}}}
    from wowgold import camps as CM
    db = dict(H._db(camps), npcs=npcs)
    lifts = CM.hold_lifts(db)
    L, ns = H.boot(6, steps="z400 a300 t300 a302 c302 t302 a303 c303 t303 a301 c301 t301", npcs=npcs, camps=camps,
                   escorts=False)
    for q in (300, 301, 302, 303):
        lua = ns.GuideHeldAt(q, "a", 1)
        assert (lua[0] if lua else 0) == lifts.get(q, 0), q
    # (the elite 11-12 camp counts as 14: higher than the 12-13 one, and it's the one named)
    lua = ns.GuideHeldAt(300, "a", 1)
    assert lua and lua[1].name == "Vile Fin Shorecreeper"


# ---------------------------------------------------------------- your bags, read once a moment

def test_a_bag_slot_is_read_once_a_moment_and_again_when_a_bag_changes():
    L, ns = boot()
    L.execute("""MOCK.reads = 0
      local real = C_Container.GetContainerItemInfo
      C_Container.GetContainerItemInfo = function(...) MOCK.reads = MOCK.reads + 1; return real(...) end""")
    ns.BagSlot(0, 1)
    ns.BagSlot(0, 1)
    assert L.eval("MOCK.reads") == 2                                    # (no frame drawn yet: not kept)
    L.execute("local ns = ...; ns.keptKey = 7", ns)
    ns.BagSlot(0, 1)
    ns.BagSlot(0, 1)
    assert L.eval("MOCK.reads") == 3                                    # (kept for the moment)
    L.execute("MOCK.fire('BAG_UPDATE', 0)")
    ns.BagSlot(0, 1)
    assert L.eval("MOCK.reads") == 4                                    # (a bag changed: read again)
    L.execute("local ns = ...; ns.keptKey = 8", ns)
    ns.BagSlot(0, 1)
    assert L.eval("MOCK.reads") == 5                                    # (a new moment)


# ---------------------------------------------------------------- the map pins' quests here

def test_the_quests_here_are_the_same_looked_for_by_zone_first():
    L, ns = boot()
    lvl = L.eval("UnitLevel('player')")
    zone = L.eval("GetRealZoneText and GetRealZoneText() or ''")
    here_only = [q.id for q in ns.ScanAvailableQuests(lvl, zone, True)[0].values()]
    both = ns.ScanAvailableQuests(lvl, zone, False)
    assert here_only == [q.id for q in both[0].values()]
