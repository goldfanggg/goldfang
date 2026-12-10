"""Less work in a fight and in raids (2026-12-09, the owner: "any other optimization we can do? ... reduced usage during
raids"; Details > Speed had "Map pins" 35 ms, a guide frame 35 ms and "Walking routes" 16 ms mid-fight):

  - in a fight the Next box is drawn lighter: the step and its counts as they come, the rows that look through bags,
    towns, professions and dungeons kept as they were, the gold plan not worked out; in full once the fight's over
  - in a raid, a battleground or an arena the guide works nothing out (no quests to route there): once you're out, it does
  - the crowd sampling (mobs and players near) stops in any instance
  - the walking-route searches wait out a fight"""
import pytest

lupa = pytest.importorskip("lupa.lua51")

from tests.test_memory_pass import load   # noqa: E402


@pytest.fixture()
def horde():
    L, ns = load("Horde")
    L.execute("MOCK.combat = false; IsInInstance = function() if MOCK.inst then return true, MOCK.inst end return false, 'none' end")
    return L, ns


COUNT = """function(ns)
  local n = { restock = 0, plan = 0, train = 0 }
  local r, s, t = ns.RestockLine, ns.SummaryText, ns.ProfTrainHere
  ns.RestockLine = function(...) n.restock = n.restock + 1; return r(...) end
  ns.SummaryText = function(...) n.plan = n.plan + 1; return s(...) end
  ns.ProfTrainHere = function(...) n.train = n.train + 1; return t(...) end
  return n, function() ns.RestockLine, ns.SummaryText, ns.ProfTrainHere = r, s, t end
end"""


def test_a_fight_draws_the_box_lighter_then_in_full_once_its_over(horde):
    L, ns = horde
    ns.RefreshTracker()                       # (out of a fight: the rows kept from here)
    n, undo = L.eval(COUNT)(ns)
    L.execute("MOCK.combat = true; MOCK.fire('PLAYER_REGEN_DISABLED')")
    ns.RefreshTracker()
    ns.RefreshTracker()
    assert ns.NextQuiet()
    assert (n.restock, n.train, n.plan) == (0, 0, 0)
    assert L.eval("GoldfangTracker and GoldfangTracker:IsShown()")   # (still drawn: the step and its counts)
    # the fight's over: drawn in full (the mock's timers run at once)
    L.execute("MOCK.combat = false; MOCK.fire('PLAYER_REGEN_ENABLED')")
    assert not ns.NextQuiet()
    assert n.restock >= 1 and n.train >= 1
    undo()


def test_the_first_redraw_in_a_fight_still_has_its_rows(horde):
    # (nothing kept yet, a /reload mid-fight: worked out once, then kept)
    L, ns = horde
    n, undo = L.eval(COUNT)(ns)
    L.execute("MOCK.combat = true")
    ns.RefreshTracker()
    first = n.restock
    ns.RefreshTracker()
    assert first == 1 and n.restock == 1
    undo()


@pytest.mark.parametrize("kind", ["raid", "pvp", "arena"])
def test_in_a_raid_the_guide_works_nothing_out_until_youre_out(horde, kind):
    L, ns = horde
    res = L.eval("""function(ns, kind)
      local real, n = ns.GuideRefreshLater, 0
      ns.GuideRefreshLater = function(...) n = n + 1; return real(...) end
      while ns.GuideRefreshBusy() do ns.GuidePassStep(math.huge) end
      MOCK.inst = kind
      MOCK.fire('QUEST_LOG_UPDATE')
      for i = 1, 6 do MOCK.gametime = MOCK.gametime + 1; ns.GuideTick() end
      local inside, busy = n, ns.GuideRefreshBusy()
      MOCK.inst = nil
      for i = 1, 4 do MOCK.gametime = MOCK.gametime + 1; ns.GuideTick() end
      ns.GuideRefreshLater = real
      return inside, busy, n end""")(ns, kind)
    inside, busy, after = res
    assert inside == 0 and not busy
    assert after >= 1


def test_a_dungeon_still_works_quests_out(horde):
    # (a 5-player dungeon has quests: worked out as they change, as outside)
    L, ns = horde
    n = L.eval("""function(ns)
      local real, n = ns.GuideRefreshLater, 0
      ns.GuideRefreshLater = function(...) n = n + 1; return real(...) end
      while ns.GuideRefreshBusy() do ns.GuidePassStep(math.huge) end
      MOCK.inst = 'party'
      MOCK.fire('QUEST_LOG_UPDATE')
      for i = 1, 4 do MOCK.gametime = MOCK.gametime + 1; ns.GuideTick() end
      ns.GuideRefreshLater, MOCK.inst = real, nil
      return n end""")(ns)
    assert n >= 1


@pytest.mark.parametrize("kind", ["party", "raid", "pvp"])
def test_no_crowd_sampling_inside_an_instance(horde, kind):
    L, ns = horde
    res = L.eval("""function(ns, kind)
      local real, n = ns.OnCrowdSample, 0
      ns.OnCrowdSample = function() n = n + 1 end
      ns.SampleCrowd()
      local outside = n
      MOCK.inst = kind
      ns.SampleCrowd()
      MOCK.inst = nil
      ns.OnCrowdSample = real
      return outside, n end""")(ns, kind)
    outside, total = res
    assert outside == 1 and total == 1


def test_route_searches_wait_out_a_fight(horde):
    L, ns = horde
    res = L.eval("""function(ns)
      local ran = 0
      ns.WalkLater('quiet-test', function() ran = ran + 1 end, function() end)
      local function frames()
        for _, f in ipairs(MOCK.frames) do
          local u = f._scripts and f._scripts.OnUpdate
          if u then pcall(u, f, 0.016) end
        end
      end
      MOCK.combat = true
      frames()
      local inFight = ran
      MOCK.combat = false
      frames()
      return inFight, ran end""")(ns)
    in_fight, after = res
    assert in_fight == 0 and after == 1


@pytest.mark.parametrize("where", ["fight", "dungeon"])
def test_map_pins_wait_out_a_fight_or_an_instance(horde, where):
    L, ns = horde
    res = L.eval("""function(ns, where)
      local real, n = ns.RefreshPins, 0
      ns.RefreshPins = function(...) n = n + 1; return real(...) end
      local tick = ns.PinsTicker:GetScript('OnUpdate')
      if where == 'fight' then MOCK.combat = true else MOCK.inst = 'party' end
      MOCK.fire('QUEST_ACCEPTED')
      for i = 1, 3 do MOCK.gametime = MOCK.gametime + 1; tick(ns.PinsTicker, 0.3) end
      local inside = n
      MOCK.combat, MOCK.inst = false, nil
      MOCK.fire('ZONE_CHANGED_NEW_AREA')
      for i = 1, 3 do MOCK.gametime = MOCK.gametime + 1; tick(ns.PinsTicker, 0.3) end
      ns.RefreshPins = real
      return inside, n end""")(ns, where)
    inside, total = res
    assert inside == 0 and total >= 1


def test_the_instance_answer_is_kept_till_you_zone(horde):
    # (2026-12-09: asked every frame by the guide's tick, the pins and the arrow, ~5% of the work running around)
    L, ns = horde
    got = L.eval("""function(ns)
      local was = ns.keptKey
      ns.keptKey = 'frame'
      MOCK.inst = 'raid'; MOCK.fire('ZONE_CHANGED_NEW_AREA')
      local a = ns.InstanceKind()
      MOCK.inst = nil
      local b = ns.InstanceKind()          -- (kept: no zone change yet)
      MOCK.fire('ZONE_CHANGED_NEW_AREA')
      local c = ns.InstanceKind()
      ns.keptKey = was
      return a, b, c end""")(ns)
    assert got[0] == "raid" and got[1] == "raid" and got[2] is None
