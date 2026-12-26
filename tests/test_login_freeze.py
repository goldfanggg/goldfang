"""The guide's work after a login spread over frames, not a third of a second in one of them (2026-12-26, the owner's
Details > Speed: "Guide box" 303-324 ms and "Map pins" 202-300 ms on six logins from Dec 22 to 25)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "tools", ROOT / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

CLOCK = "\nMOCK.ms = 0; debugprofilestop = function() MOCK.ms = MOCK.ms + 0.5; return MOCK.ms end\n"   # (each look: half a ms on)
CALENDAR = """C_Calendar = { GetMonthInfo = function() return { year = 2026, month = 12 } end,
  GetNumDayEvents = function() return MOCK.holiday and 1 or 0 end,
  GetDayEvent = function() return { calendarType = 'HOLIDAY', title = MOCK.holiday } end }
C_DateAndTime = { GetCurrentCalendarTime = function() return { year = 2026, month = 12, monthDay = 25 } end }"""


@pytest.fixture()
def booted():
    import playthrough as PT
    import test_guide as TG
    old = TG.SETUP
    TG.SETUP = old + CLOCK
    try:
        L, ns = PT.boot("Tauren", "warrior")
    finally:
        TG.SETUP = old
    L.execute(CALENDAR)
    return L, ns


def frames(L, ns, n):
    L.eval("function(ns, n) for _ = 1, n do MOCK.gametime = (MOCK.gametime or 0) + 0.05; ns.GuideTick() end end")(ns, n)


def settle(L, ns):
    ns.GuideInvalidate()
    assert ns.GuideWarm()
    frames(L, ns, 3000)
    assert not ns.GuideWarming() and not ns.GuideRefreshBusy()


def ids(t):
    return [q.id for q in t.values()]


def test_the_calendar_loading_as_it_was_leaves_the_steps_alone(booted):
    L, ns = booted
    settle(L, ns)
    L.execute("MOCK.fire('CALENDAR_UPDATE_EVENT_LIST')")
    assert not ns.GuideRefreshBusy() and not ns.GuideWarming()


def test_a_holiday_found_after_login_is_worked_out_a_frame_at_a_time(booted):
    L, ns = booted
    settle(L, ns)
    was = [s.st.q for s in ns.GuideSteps(3).values()]
    L.execute("MOCK.holiday = 'Feast of Winter Veil'; MOCK.fire('CALENDAR_UPDATE_EVENT_LIST')")
    assert ns.GuideRefreshBusy()                                         # (on its way...)
    assert [s.st.q for s in ns.GuideSteps(3).values()] == was            # (...the steps of now on show meanwhile)
    frames(L, ns, 3000)
    assert not ns.GuideRefreshBusy() and len(ns.GuideSteps(3)) > 0


def test_steps_thrown_away_come_back_a_frame_at_a_time(booted):
    L, ns = booted
    settle(L, ns)
    ns.GuideInvalidate()
    ns.GuideRefreshLater()
    assert ns.GuideWarming() and ns.GuideRefreshBusy()                   # (was the whole route in this frame)
    frames(L, ns, 3000)
    assert not ns.GuideWarming() and len(ns.GuideSteps(3)) > 0


def test_the_quests_near_your_level_are_read_a_frame_at_a_time_and_come_out_the_same(booted):
    L, ns = booted
    zone = ns.ZoneName(215)
    whole = {}
    for level in (1, 9):
        L.eval("function(ns) ns.QuestsNearReady(60, 1e9) end")(ns)       # (another level's kept: this one's afresh)
        whole[level] = ids(ns.ScanAvailableQuests(level, zone, True)[0])
        L.eval("function(ns) ns.QuestsNearReady(60, 1e9) end")(ns)
        n = 1
        while not ns.QuestsNearReady(level, 3):
            n += 1
            assert n < 5000
        assert n > 10                                                    # (spread over many frames)
        assert ids(ns.ScanAvailableQuests(level, zone, True)[0]) == whole[level]
        assert ns.QuestsNearReady(level, 3)                              # (and kept)
    assert whole[1] and whole[1] != whole[9]


def test_the_map_pins_wait_for_them_and_are_then_drawn(booted):
    L, ns = booted
    L.execute("InCombatLockdown = function() return false end")
    L.eval("""function(ns) MOCK.built = 0; local b = ns.BuildPins
      ns.BuildPins = function(...) MOCK.built = MOCK.built + 1; return b(...) end end""")(ns)
    ns.QuestsNearReady(60, 1e9)
    ns.PinsStale()
    tick = L.eval("function(ns) MOCK.gametime = (MOCK.gametime or 0) + 0.25; ns.PinsTicker._scripts.OnUpdate(ns.PinsTicker, 0.25) end")
    tick(ns)
    assert L.eval("MOCK.built") == 0
    n = 0
    while L.eval("MOCK.built") == 0:
        tick(ns)
        n += 1
        assert n < 5000
    assert n > 10
