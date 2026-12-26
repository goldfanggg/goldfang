"""2026-12-08 in game, the owner: "getting some stutters when killing mobs or looting quest items". Details > Speed:
"Guide: UPDATE_INVENTORY_DURABILITY" 155 ms on average, up to 225 (a whole pass at once: nothing worked out and nothing on
show, the first durability event after login, or in a fight); "Every frame: Guide #1" ~8 ms in 1,611 frames for a 4 ms
share (which stretch of the pass: now noted by name)."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import boot


def _passes(L, ns):
    L.execute("MOCK.passCount = 0")
    L.execute("local ns = ...; local orig = ns.GuideChanged; ns.GuideChanged = function(...) MOCK.passCount = MOCK.passCount + 1; return orig(...) end", ns)


def test_the_first_durability_event_only_notes_your_gear():
    L, ns = boot()
    ns.GuideInvalidate()
    _passes(L, ns)
    L.execute("MOCK.fire('UPDATE_INVENTORY_DURABILITY')")
    assert L.eval("MOCK.passCount") == 0 and not ns.GuideRefreshBusy()   # (no pass at once: the first look does it)


def test_nothing_worked_out_in_a_fight_waits_for_the_fight_to_end():
    L, ns = boot()
    ns.GuideInvalidate()
    _passes(L, ns)
    L.execute("InCombatLockdown = function() return true end")
    ns.GuideRedo()
    assert L.eval("MOCK.passCount") == 0                                   # (was a whole pass in that frame)
    L.execute("InCombatLockdown = function() return false end")
    ns.GuideRedo()
    assert L.eval("MOCK.passCount") == 0 and ns.GuideWarming()             # (out of it: on its way, a frame at a
    ns.GuidePassStep(1e9)                                                  # time; it was all in that frame till 2026-12-26)
    assert not ns.GuideWarming() and len(ns.GuideSteps(3)) > 0


def test_a_stretch_of_the_pass_over_its_budget_is_noted_by_name():
    from tests.test_addon_lua import load_addon
    from tests.test_guide import DATA, OPP_SETUP, SETUP, DB, QD, asked
    # a slow clock from the start: every look at it 10 ms on, so each stretch between pause points is over STRETCH_MS
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + chr(10) + "MOCK.clk = 0; debugprofilestop = function() MOCK.clk = MOCK.clk + 10; return MOCK.clk end")
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    ns.GuideSteps(3)
    L.execute("MOCK.noted = {}")
    ns.SpeedSlow = L.eval("function(tag, ms) MOCK.noted[#MOCK.noted + 1] = tag end")
    ns.GuideRedo()
    for _ in range(200):
        if not ns.GuideRefreshBusy():
            break
        ns.GuidePassStep(4)
    noted = list(L.eval("MOCK.noted").values())
    assert noted and all(t.startswith("Guide pass: ") for t in noted)
    assert any(" to " in t for t in noted)
