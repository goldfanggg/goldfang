"""The arrow straight at a step near you in a city, or where you've walked straight (2026-12-28, the owner 72 yards from an
auctioneer up an open path in Thunder Bluff, the arrow behind them, "180 yd, the way around")."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP


def _world(width, away):
    L, ns = load_addon(DATA, setup=OPP_SETUP)
    L.execute(f"MOCK.t = 100; GetTime = function() return MOCK.t end; MOCK.searches = 0; MOCK.wide = {width}; MOCK.away = {away}")
    L.eval("""function(ns)
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 77 end
      ns.MapYards = function() return { w = MOCK.wide, h = MOCK.wide * 0.67 } end
      ns.PlayerWorld = function() return 1, 0, MOCK.away end
      ns.WorldPos = function(t) return 1, 0, 0 end
      ns.WalkLineOpen = function() return false end
      ns.CampAcross = function() return nil end
      ns.WalkLater = function(key, run, done) MOCK.searches = MOCK.searches + 1; done(run()); return true end
      ns.WalkPath = function(c, an, aw) return { { an, aw }, { an + 90, aw }, { an + 90, 0 }, { 0, 0 } }, 180 end
      ns.CampWay = function(f, ...) return f(...) end
    end""")(ns)
    return L, ns, L.eval("{ map = 77, x = 40, y = 52 }")


def test_near_you_in_a_city_the_arrow_goes_straight():
    L, ns, t = _world(1044, 72)
    assert ns.WayTerrain(t) is None and L.eval("MOCK.searches") == 0


def test_far_across_a_city_or_out_in_a_zone_it_still_goes_round():
    for width, away in ((1044, 300), (4900, 72)):
        L, ns, t = _world(width, away)
        ns.WayTerrain(t)
        assert ns.WayTerrain(t) is not None and L.eval("MOCK.searches") >= 1, (width, away)


def test_ground_you_have_walked_straight_over_has_no_wall():
    L, ns, t = _world(4900, 72)
    L.eval("function(ns) ns.PathStraight = function() return true end end")(ns)
    assert ns.WayTerrain(t) is None
    # ...but a camp well over you is still gone round
    L.eval("function(ns) ns.CampAcross = function() return { name = 'Ogres' } end end")(ns)
    ns.WayTerrain(t)
    assert ns.WayTerrain(t) is not None
