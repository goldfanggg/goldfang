"""The Target button as a macro for your action bars (2026-11-28, the owner: "yes build the self-updating macro"). A macro
can't /click a button that runs a macro on this client, so Goldfang keeps a character macro of its own with the button's
lines, made on a right-click and rewritten (out of combat) as the step changes."""
import pytest
lupa = pytest.importorskip("lupa.lua51")

from tests.test_guide import boot_with_steps

MACROS = """
MOCK.macros = {}; MOCK.cursor = nil; MOCK.edits = 0
GetMacroIndexByName = function(n) for i, m in ipairs(MOCK.macros) do if m.name == n then return i end end return 0 end
GetMacroBody = function(i) return MOCK.macros[i] and MOCK.macros[i].body end
CreateMacro = function(name, icon, body, per) table.insert(MOCK.macros, { name = name, icon = icon, body = body, per = per }); return #MOCK.macros end
EditMacro = function(i, name, icon, body) MOCK.edits = MOCK.edits + 1; MOCK.macros[i].body = body; return i end
PickupMacro = function(i) MOCK.cursor = i end
"""


def test_right_click_makes_the_macro_and_it_follows_the_steps_out_of_combat():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute(MACROS)
    ns.UpdateGuideButtons()
    tgt = L.eval("GoldfangTargetButton")
    assert tgt.GetAttribute(tgt, "type2") == ""                           # the right-click runs nothing secure
    assert L.execute("return #MOCK.macros") == 0                           # nothing made until you ask
    tgt._scripts["PostClick"](tgt, "RightButton", True)                    # (the press: nothing yet)
    assert L.execute("return #MOCK.macros") == 0
    tgt._scripts["PostClick"](tgt, "RightButton", False)                   # the release: made, on your cursor
    m = L.execute("return MOCK.macros[1]")
    assert m.name == "Goldfang Target" and m.per is True and L.execute("return MOCK.cursor") == 1
    assert m.body.startswith("/cleartarget\n/targetexact Cliffwatcher Longhorn\n/cleartarget [dead]")
    assert m.body.endswith("\n/tm [@target,exists] 0\n/tm [@target,exists,nodead] 1") and len(m.body) <= 255
    # the step moves on: the macro follows; the same lines again: no edit
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    ns.GuideInvalidate(); ns.UpdateGuideButtons()
    assert "/targetexact Galak Scout" in L.execute("return MOCK.macros[1].body")
    n = L.execute("return MOCK.edits"); ns.UpdateGuideButtons()
    assert L.execute("return MOCK.edits") == n
    # in combat: it waits, then catches up
    L.execute("MOCK.log = {}; MOCK.combat = true"); ns.GuideInvalidate(); ns.UpdateGuideButtons()
    assert "Galak Scout" in L.execute("return MOCK.macros[1].body")
    L.execute("MOCK.combat = false; MOCK.fire('PLAYER_REGEN_ENABLED')")
    assert "Galak Scout" not in L.execute("return MOCK.macros[1].body")
    # a second right-click doesn't make another
    tgt._scripts["PostClick"](tgt, "RightButton", False)
    assert L.execute("return #MOCK.macros") == 1


def test_in_combat_or_with_no_macro_slots_it_says_so():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute(MACROS + "CreateMacro = function() error('too many macros') end")
    ns.UpdateGuideButtons()
    ns.MakeTargetMacro()
    assert "macro slots may be full" in list(L.eval("MOCK.chat").values())[-1]
    L.execute("MOCK.combat = true")
    ns.MakeTargetMacro()
    assert "once you're out of combat" in list(L.eval("MOCK.chat").values())[-1]


def test_a_drag_in_combat_never_calls_the_blocked_stop_and_a_caught_move_ends_after_the_fight():
    # 2026-11-28 in game: "AddOn 'Goldfang' tried to call the protected function 'GoldfangTargetButton:StopMovingOrSizing()'",
    # a drag mid-fight with no move started; the drag's end always stopped one
    L, ns = boot_with_steps("z400 a100 c100 t100")
    ns.UpdateGuideButtons()
    L.execute("""
        MOCK.stops = 0
        local b = GoldfangTargetButton
        b.StopMovingOrSizing = function(self) MOCK.stops = MOCK.stops + 1 end
        b.GetPoint = function() return "TOP", nil, "TOP", 12, -150 end
    """)
    tgt = L.eval("GoldfangTargetButton")
    L.execute("MOCK.combat = true")
    tgt._scripts["OnDragStart"](tgt)                                     # (in combat: no move starts)
    tgt._scripts["OnDragStop"](tgt)
    assert L.execute("return MOCK.stops") == 0
    # a shift-drag out of combat that a fight catches: stopped once the fight's over, and its place saved
    L.execute("MOCK.combat = false; IsShiftKeyDown = function() return true end")
    tgt._scripts["OnDragStart"](tgt)
    L.execute("MOCK.combat = true")
    tgt._scripts["OnDragStop"](tgt)
    assert L.execute("return MOCK.stops") == 0
    L.execute("MOCK.combat = false; MOCK.fire('PLAYER_REGEN_ENABLED')")
    assert L.execute("return MOCK.stops") == 1
    assert L.execute("return GoldfangDB.settings.buttonPos.target.x") == 12
    L.execute("MOCK.fire('PLAYER_REGEN_ENABLED')")                       # (once: it isn't moving now)
    assert L.execute("return MOCK.stops") == 1
