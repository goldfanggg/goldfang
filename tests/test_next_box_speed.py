"""The Next box's redraw made lighter (2026-12-08, the owner's Details > Speed: "Guide box" 147 ms questing in
Stonetalon, "still feeling laggy"); each keeps the answer it gave before:

  - the nearest merchant and repairer looked for only when there's something to sell or mend (Services.lua's townLine)
  - each kind's nearest places kept while you stay near where they were looked for, only those measured again
    (ns.NearestService): the same nearest as looking through them all, as you move
  - your auction outcomes counted by item once per change of the list (ns.SellStats): the same counts, a new one
    counted at once"""
import pytest

lupa = pytest.importorskip("lupa.lua51")

from tests.test_memory_pass import load   # noqa: E402


@pytest.fixture(scope="module")
def horde():
    return load("Horde")


def test_nothing_to_sell_or_mend_looks_for_no_merchant(horde):
    L, ns = horde
    n = L.eval("""function(ns)
      local real, n = ns.NearestService, 0
      -- (the town line's own looks: the food and ammo checks after it look when you're low)
      ns.NearestService = function(...) if debug.traceback():find('townLine') then n = n + 1 end; return real(...) end
      local bs, ws = ns.BagState, ns.WornShare
      ns.BagState = function() return 20, 0, 0 end   -- (20 free, no grays)
      ns.WornShare = function() return 1 end
      MOCK.px, MOCK.py = 0.45, 0.55
      ns.RestockLine()
      local none = n
      -- (grays to sell and worn gear: the merchant and the repairer looked for)
      ns.BagState = function() return 20, 5, 500 end
      ns.WornShare = function() return 0.2 end
      MOCK.px = 0.46
      ns.RestockLine()
      ns.NearestService, ns.BagState, ns.WornShare = real, bs, ws
      return none .. ' ' .. n end""")(ns)
    none, both = map(int, n.split())
    assert none == 0
    assert both >= 2


@pytest.mark.parametrize("kind", ["repair", "general", "mail"])
def test_the_kept_nearest_is_the_nearest_of_them_all_as_you_walk(horde, kind):
    L, ns = horde
    res = L.eval("""function(ns, kind)
      local side = UnitFactionGroup('player') == 'Alliance' and 'A' or 'H'
      ns.ServicePlacesReset()
      local out = {}
      -- (small steps, kept between them, then across the map)
      for i = 0, 40 do
        MOCK.px, MOCK.py = 0.40 + i * 0.002, 0.50 + i * 0.001
        if i == 40 then MOCK.px, MOCK.py = 0.8, 0.2 end
        local t, yards = ns.NearestService(kind, true)
        local mc, mn, mw = ns.PlayerWorld()
        local bd
        for _, thing in ipairs(ns.ServiceList(kind)) do
          if not thing.f or thing.f:find(side, 1, true) then
            for area, pts in pairs(thing.spawns) do
              for j = 1, #pts - 1, 2 do
                local c, n, w = ns.WorldPos({ area = area, x = pts[j], y = pts[j + 1] })
                if c == mc then
                  local d = math.sqrt((n - mn) ^ 2 + (w - mw) ^ 2)
                  if not bd or d < bd then bd = d end
                end
              end
            end
          end
        end
        out[#out + 1] = string.format('%.3f %.3f', yards or -1, bd or -1)
      end
      return out end""")(ns, kind)
    lines = list(res.values())
    bad = [(i, ln) for i, ln in enumerate(lines) if ln.split()[0] != ln.split()[1]]
    assert lines and not bad, bad


def test_sell_stats_count_your_outcomes_and_a_new_one_at_once(horde):
    L, ns = horde
    got = L.eval("""function(ns)
      local before = ns.db.outcomes
      ns.db.outcomes = {
        { t = 9e9, i = 2589, r = 'sold' }, { t = 9e9, i = 2589, r = 'expired' }, { t = 9e9, i = 2592, r = 'sold' },
        { t = 0, i = 2589, r = 'sold' },   -- (before the companion's data: in its counts already)
      }
      local a = { ns.SellStats(2589) }
      table.insert(ns.db.outcomes, { t = 9e9, i = 2589, r = 'sold' })
      local b = { ns.SellStats(2589) }
      local c = { ns.SellStats(2592) }
      ns.db.outcomes = before
      return table.concat(a, ',') .. ' ' .. table.concat(b, ',') .. ' ' .. table.concat(c, ',') end""")(ns)
    base = L.eval("""function(ns) local it = ns.data and ns.data.items and ns.data.items[2589]
      return ((it and it.tr) or 0) .. ',' .. ((it and it.ok) or 0) .. ',' .. ((it and it.ex) or 0) end""")(ns)
    t0, s0, e0 = map(int, base.split(","))
    a, b, c = got.split()
    assert a == f"{t0 + 2},{s0 + 1},{e0 + 1}"
    assert b == f"{t0 + 3},{s0 + 2},{e0 + 1}"
    assert int(c.split(",")[1]) >= 1
