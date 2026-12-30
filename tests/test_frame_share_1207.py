"""The speed check's stress run on 2026-12-07 (a full 40-quest log, every display option on, the world map open):
running around, one frame did ~8.2 ms, over its ~8 ms limit. It was the map pins' rebuild (~4.5 ms) on top of the
guide's pass's share of the frame (~3.6 ms): the pins waited out three of the pass's frames (ns.FrameUsed) and then
rebuilt anyway, in a frame the pass had taken too. Now a big job that waits claims the next frame and the pass leaves it
(ns.FrameClaim, ns.FrameClaimed), the pass also leaves a frame another job already took a whole share of, the walk
searches' time counts against the pass's share, and two long stretches with no look at the clock inside a pass are
gone: the camps' hold for a quest with spots all over a map (Danger.lua's DangerLift, ~1 ms a spawn list) and the
shortest way round six objectives (GuideOrder.lua's replan, 720 orders)."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_stutters_1207 import boot   # noqa: E402
from tests import test_guide_hold as H   # noqa: E402


# ---------------------------------------------------------------- a frame claimed

def test_a_claim_is_for_the_next_frame_only():
    L, ns = boot()
    L.execute("MOCK.gametime = 100")
    ns.FrameClaim()
    assert not ns.FrameClaimed()                                         # (the frame it was made in: not yet)
    L.execute("MOCK.gametime = 100.02")
    assert ns.FrameClaimed() and ns.FrameClaimed()                      # (the next: all through it)
    L.execute("MOCK.gametime = 100.04")
    assert not ns.FrameClaimed()                                         # (then gone)
    L.execute("MOCK.gametime = 100.06")
    assert not ns.FrameClaimed()


def _counting_pass(L, ns):
    """a pass that never ends, its frames counted (MOCK.steps)"""
    ns.GuideSteps(3)
    ns.GuideRedo()
    assert ns.GuideRefreshBusy()
    L.execute("MOCK.steps = 0; local ns = ...; ns.GuidePassStep = function() MOCK.steps = MOCK.steps + 1 end", ns)

    def tick(t, used=0):
        L.execute(f"MOCK.gametime = {t}")
        if used:
            ns.FrameNote(used)
        ns.GuideTick(t)
        return L.eval("MOCK.steps")
    return tick


def test_a_pass_leaves_a_frame_the_pins_claimed_to_them():
    L, ns = boot()
    tick = _counting_pass(L, ns)
    L.execute("MOCK.gametime = 200")
    ns.FrameClaim()                                                      # (the pins waited this frame: the next is theirs)
    assert tick(200.02) == 0                                             # (left to them)
    assert tick(200.04) == 1                                             # (on with it the frame after)
    assert tick(200.06) == 2


def test_a_pass_leaves_a_frame_already_taken_three_frames_in_a_row_at_most():
    L, ns = boot()
    tick = _counting_pass(L, ns)
    assert tick(300.00, used=1) == 1                                     # (a little taken: its share less, PASS_MS)
    assert tick(300.02, used=4) == 1                                     # (a whole share taken: the next frame)
    assert tick(300.04, used=4) == 1
    assert tick(300.06, used=4) == 1
    assert tick(300.08, used=4) == 2                                     # (three waited: whatever the frame holds)
    assert tick(300.10) == 3


def test_the_pins_waiting_for_a_taken_frame_claim_the_next_and_rebuild_in_it():
    L, ns = boot()
    L.execute("""MOCK.builds = 0
      local ns = ...
      local r = ns.RefreshPins
      ns.RefreshPins = function(...) MOCK.builds = MOCK.builds + 1; return r(...) end""", ns)
    look = L.eval("function(ns, dt) ns.PinsTicker:GetScript('OnUpdate')(ns.PinsTicker, dt) end")
    L.execute("MOCK.gametime = 400")
    ns.PinsStale()                                                       # (a quest taken: rebuilt at the next look)
    ns.FrameNote(3)                                                      # (the guide's pass took 3 ms of this frame)
    look(ns, 0.2)
    assert L.eval("MOCK.builds") == 0                                    # (waited)
    L.execute("MOCK.gametime = 400.02")                                 # (the next frame)
    assert ns.FrameClaimed()                                             # (claimed: the pass leaves it)
    look(ns, 0.02)
    assert L.eval("MOCK.builds") == 1                                    # (rebuilt in it)


# ---------------------------------------------------------------- the camps' hold by squares

# (x, y, r in map percent, levels, elite, side, the mob: each with spawns round its middle, HOLD_MIN of them near a spot;
# camps over camps, the higher first in the list and last, and two of a level, so the order they're looked in decides)
CAMPS = [(31, 40, 5, 16, 16, 0, "", "Top"), (40, 46, 3, 9, 10, 0, "", "Vile Fin Muckdweller"),
         (20, 20, 5, 12, 13, 0, "", "Harpy"), (30, 41, 6, 14, 15, 0, "", "Middle"), (62, 70, 8, 11, 12, 1, "", "Ogre"),
         (45, 52, 20, 11, 12, 0, "", "Big Camp"), (80, 20, 4, 13, 14, 0, "A", "Guard"), (32, 39, 6, 11, 12, 1, "", "Elite"),
         (70, 30, 6, 16, 16, 0, "", "Hill"), (25, 75, 10, 10, 11, 0, "", "Swamp"), (60, 68, 5, 15, 15, 0, "", "Inner")]


def _camp_npcs():
    npcs = dict(H.NPCS)
    for n, (x, y, r, lo, hi, *_rest, name) in enumerate(CAMPS):
        pts = [(x + dx * r / 2, y + dy * r / 2) for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2) if dx * dx + dy * dy <= 4]
        npcs[90 + n] = {"name": name, "min": lo, "max": hi, "zone": 400, "f": None, "spawns": {400: pts}}
    return npcs


def _lifts(L, ns, escort):
    """each spot's hold on its own (one spot: no squares), and every spot's together"""
    return L.eval("""function(ns, escort, camps)
      local pts = {}
      for i = 0, 59 do pts[#pts + 1] = (i * 37) % 97 + 1; pts[#pts + 1] = (i * 53) % 89 + 5 end
      for _, c in ipairs(camps) do
        for dx = -2, 2 do for dy = -2, 2 do pts[#pts + 1] = c[1] + dx * c[3] / 2.5; pts[#pts + 1] = c[2] + dy * c[3] / 2.5 end end
      end
      local one = {}
      for i = 1, #pts - 1, 2 do
        local l, c = ns.DangerLift({ [400] = { pts[i], pts[i + 1] } }, escort, { ['Harpy'] = true }, 7)
        one[#one + 1] = l .. '@' .. (c and c.name or '-')
      end
      local l, c = ns.DangerLift({ [400] = pts }, escort, { ['Harpy'] = true }, 7)
      return table.concat(one, ';') .. '|' .. l .. '@' .. (c and c.name or '-')
    end""")(ns, escort, L.table_from([list(c) for c in CAMPS], recursive=True))


@pytest.mark.parametrize("escort", [False, True])
def test_a_hold_looked_for_by_squares_finds_what_a_look_through_every_camp_does(escort):
    camps = ";".join(",".join(str(v) for v in c) for c in CAMPS)
    L, ns = H.boot(6, camps=camps, npcs=_camp_npcs())
    ns.DangerLiftSquare(0)                                               # (none: every spot through every camp)
    every = _lifts(L, ns, escort)
    held = [s for s in every.split("|")[0].split(";") if not s.startswith("0@")]
    names = {s.split("@")[1] for s in held}
    assert len(held) >= 20 and {"Top", "Elite", "Inner"} <= names, names   # (held, by several camps)
    for yards in (50, 120, 333, 1000):                                   # (squares smaller and larger than the camps)
        ns.DangerLiftSquare(yards)
        assert _lifts(L, ns, escort) == every, yards


# ---------------------------------------------------------------- the shortest way round, a frame at a time

def test_the_way_round_worked_out_a_frame_at_a_time_is_the_one_worked_out_at_once():
    import tests.test_guide as TG
    from tests.test_replan import _boot, _order
    L, ns = _boot(0.457, 0.507)
    whole = _order(ns)
    assert whole[1] == 302                                               # (re-planned: test_replan's)
    old = TG.SETUP
    TG.SETUP = old + "\nMOCK.ms = 0; debugprofilestop = function() MOCK.ms = MOCK.ms + 1; return MOCK.ms end\n"
    try:
        L2, ns2 = _boot(0.457, 0.507)                                   # (each look at the clock a millisecond on)
    finally:
        TG.SETUP = old
    L2.execute("""MOCK.sliced = 0; local ns = ...; local s = ns.GuideSlice
      ns.GuideSlice = function() MOCK.sliced = MOCK.sliced + 1; return s() end""", ns2)
    ns2.GuideSteps(3)
    ns2.GuideReplanReset()
    ns2.GuideRedo()
    frames = 0
    while ns2.GuideRefreshBusy() and frames < 10000:
        ns2.GuidePassStep(1e-9)                                          # (a share that's spent at the first look)
        frames += 1
    assert frames > 1 and L2.eval("MOCK.sliced") > 0
    assert _order(ns2) == whole


def test_a_quest_with_many_spots_is_looked_through_a_share_a_frame_to_the_same_hold():
    """~3 ms in one go for one quest's spots, in the Barrens (2026-12-29, the speed check on 0.29.148's build)"""
    camps = ";".join(",".join(str(v) for v in c) for c in CAMPS)
    L, ns = H.boot(6, camps=camps, npcs=_camp_npcs())
    whole, out, pauses = L.eval("""function(ns)
      local pts = {}
      for i = 0, 199 do pts[#pts + 1] = (i * 37) % 97 + 1; pts[#pts + 1] = (i * 53) % 89 + 5 end
      local function ask() local l, c = ns.DangerLift({ [400] = pts }, false, {}, 7); return l .. '@' .. (c and c.name or '-') end
      local whole, n, out = ask(), 0, nil
      local slice = ns.GuideSlice
      ns.GuideSlice = function() coroutine.yield() end
      local co = coroutine.create(function() out = ask() end)
      repeat local ok, err = coroutine.resume(co); assert(ok, err); n = n + 1 until coroutine.status(co) == 'dead'
      ns.GuideSlice = slice
      return whole, out, n - 1
    end""")(ns)
    assert whole == out and pauses >= 20
