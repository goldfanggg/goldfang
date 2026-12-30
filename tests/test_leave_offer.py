"""Everything left in the zone you're in is over your level, and the route has work for your level elsewhere: the Next box
offers that zone, and the route itself stays as it is (2026-12-27, the owner at 36 in Stranglethorn)."""
from tests.test_next_box import boot


def _offer(ns, L, here, away, level=36, pinned=None):
    """what's offered in Stranglethorn (33) with these steps' levels there, and elsewhere {area: levels}, the route's order"""
    ns.GuideFocus(pinned)
    ns.GuideSteps(3)
    return L.eval("""function(ns, here, away, level)
      local G, todo, legs, q, i = ns.GuideShared, {}, {}, 900000, 0
      local lv, oq, ol, oa = {}, ns.Quest, ns.QuestLevelOf, G.legArea
      ns.Quest = function(id) return lv[id] and { lvl = lv[id] } or oq(id) end
      ns.QuestLevelOf = function(id) return lv[id] or ol(id) end
      G.legArea = {}
      local function add(area, k, l)
        q, i = q + 1, i + 1; lv[q] = l; G.legArea[area] = area
        todo[i] = { key = area, i = i, st = { k = k, q = q, leg = area } }
        legs[area] = legs[area] or { key = area, area = area, first = i, n = 0, xp = 0, gold = 0 }; legs[area].n = legs[area].n + 1
      end
      for w in here:gmatch("%S+") do local k, l = w:match("(%a)(%d+)"); add(33, k, tonumber(l)) end
      for w in away:gmatch("%S+") do local a, l = w:match("(%d+):(%d+)"); add(tonumber(a), "a", tonumber(l)) end
      local c = ns.GuideChooseZone(legs, todo, 33, level, function(L) return "zone " .. L.area end, {})
      local o = ns.GuideLeaveOffer()
      ns.Quest, ns.QuestLevelOf, G.legArea = oq, ol, oa
      return (o and o.name or "none") .. ", in " .. tostring(c.area)
    end""")(ns, here, away, level)


def test_a_zone_for_your_level_is_offered_when_all_thats_left_here_is_over_it():
    L, ns = boot(log=False)
    # the route's next step is here, all of it over you: the first zone after it with work for your level
    assert _offer(ns, L, "t36 c38 c40", "36:33 36:33 45:35 45:36 45:36 45:37") == "zone 45, in 33"
    assert _offer(ns, L, "t36 c37 c40", "45:35 45:36 45:36") == "none, in 33"    # (one here is within a level of you)
    assert _offer(ns, L, "c38 c40", "45:35 45:36") == "none, in 33"              # (too little there for the trip)
    assert _offer(ns, L, "c38 c40", "45:38 45:39 45:40") == "none, in 33"        # (over you there too)
    assert _offer(ns, L, "t36", "45:35 45:36 45:36") == "none, in 33"            # (only hand-ins left: done first)
    assert _offer(ns, L, "c38 c40", "45:35 45:36 45:36", pinned=33) == "none, in 33"   # (you said to stay)
    ns.GuideFocus(None)
