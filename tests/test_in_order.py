"""A route made to be followed in its own order (2026-12-29, the route review): "o1" at its start.

The rules that make an order out of a list of quests by zone (the zone that pays best, the nearest next, camps together,
town visits) only took you out of one searched step by step: 15-20 h more to 60 in the play-through."""
from tests.test_guide import _q, boot_with_steps
from tests.test_quests import DB
from tests.test_opportunities import strip
from wowgold import guide as G
from wowgold import routetime as RT

NPCS = {**DB["npcs"], 40: {"name": "Near Giver", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(50.5, 50.5)]}},
        41: {"name": "Far Giver", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(80.0, 80.0)]}},
        42: {"name": "Barrens Giver", "min": 30, "max": 30, "zone": 17, "f": "H", "spawns": {17: [(50.0, 50.0)]}}}
QUESTS = {**DB["quests"],
          500: _q("Far One", 26, 41, xp=1000), 501: _q("Near One", 26, 40, xp=1000), 502: _q("Barrens One", 26, 42, zone=17, xp=1000),
          503: _q("Soon", 28, 41, req=27, xp=1000), 504: _q("Later On", 26, 40, xp=1000),
          **{510 + i: _q(f"Filler {i}", 26, 40, xp=1000) for i in range(30)}}


def boot(steps):
    L, ns = boot_with_steps(steps, QUESTS, NPCS)
    L.execute("C_Map.GetBestMapForUnit = function() return 1441 end; MOCK.px, MOCK.py = 0.50, 0.50")
    return L, ns


def first(ns):
    ns.GuideInvalidate()
    return strip(ns.GuideSteps(3)[1].title)


def test_its_next_step_is_the_routes_not_the_nearest():
    steps = "z400 a500 t500 a501 t501"
    assert first(boot(steps)[1]) == "Accept Near One"             # (a route without it: as before)
    L, ns = boot("o1 " + steps)
    assert first(ns) == "Accept Far One"
    assert ns.GuideSteps(3)[1].why == "here in Thousand Needles, on your route"


def test_a_step_passed_on_another_map_waits_till_the_routes_there_again():
    fill = " ".join(f"a{510 + i} t{510 + i}" for i in range(10))
    L, ns = boot(f"o1 z17 a502 t502 z400 {fill} a500 t500")
    assert first(ns) == "Accept Barrens One"                      # (the route's first, nothing passed yet)
    L.execute("for q = 510, 519 do MOCK.done[q] = true end")
    assert first(ns) == "Accept Far One"
    L.execute("MOCK.done[500] = true")
    assert first(ns) == "Accept Barrens One"                      # (nothing else left)


def test_where_you_are_isnt_a_stretch_of_quests_done_further_on():
    L, ns = boot("o1 z400 " + " ".join(f"a{510 + i} t{510 + i}" for i in range(30)))
    at = L.eval("""function(ns, states)
      ns.GuideSteps(1)
      local P = ns.GuideRouteAtNew()
      for i = 1, #states do ns.GuideRouteAtStep(P, i, states:sub(i, i) == 'd' and 'done' or 'skip') end
      return P.at end""")
    assert at(ns, "." * 60) == 1
    assert at(ns, "d" * 20 + "." * 40) == 20
    assert at(ns, "d" * 20 + "." * 25 + "d" * 12 + "...") == 20    # (a camp your race's own start had you do)
    assert at(ns, "d" * 9 + "." + "d" * 9 + "." * 41) == 19        # (one passed over)


def test_a_level_short_of_its_next_quest_you_go_on_to_the_ones_open():
    """never "Grind to level 27" while the route has a quest open: at the start of a level that was four hours of killing"""
    fill = " ".join(f"a{510 + i}" for i in range(8))
    L, ns = boot(f"o1 z400 a500 t500 a503 t503 {fill} a504")
    L.execute("MOCK.done[500] = true")
    L.execute("for q = 510, 517 do MOCK.done[q] = true end")
    assert first(ns) == "Accept Later On"


def test_another_races_start_doesnt_hide_a_quest_from_yours():
    """each race has a start of its own, the same quest in several: the Tauren's (r32) read first, the Orc's (r2) yours"""
    L, ns = boot("o1 z400 r32 a501 t501 p500 z400 r2 a500 t500 a501 t501")
    assert first(ns) == "Accept Far One"
    assert ns.GuideRouteAt(500) == 1 and ns.GuideRouteAt(501) == 3
    assert not L.eval("function(ns) return ns.GuideShared.steps.later[500] end")(ns)


def test_every_other_reader_of_a_route_passes_over_the_mark():
    steps = "z400 a100 c100 t100 z17 a103 t103"
    db = dict(DB, maps={400: 1441, 17: 1413})
    assert RT.walk_of(db, "o1 " + steps, "Orc", False, set()) == RT.walk_of(db, steps, "Orc", False, set())
    assert G.drop_quests("o1 " + steps, {103}) == "o1 z400 a100 c100 t100"
    assert G.route_quests("o1 " + steps) == {100, 103}
    assert G.route_levels("o1 " + steps, DB["quests"])[1:] == G.route_levels(steps, DB["quests"])
    assert G.fill_objectives("o1 " + steps, DB["quests"]).startswith("o1 ")


def test_a_town_visits_stops_are_in_the_routes_order_with_the_vendor_among_them():
    from tests import test_visit as V
    text = "z400 a901 a902 a900 c900 c901 c902 t900 t901 t902"      # (the far one first, then the south, then where you are)
    want = ["Accept quest at Bartholomew", "Accept quest at Mara", "Accept quest at Gorn"]
    quests = lambda st: [x for x in st if "quest" in x]   # noqa: E731
    L, ns = V._boot("o1 " + text)
    V._at(L, ns, 50, 50)
    assert quests(V._stops(ns)) == want
    L, ns = V._boot(text)
    V._at(L, ns, 50, 50)
    assert quests(V._stops(ns)) != want                             # (else: the shortest way round)
    L, ns = V._boot("o1 " + text)
    L.execute("MOCK.free = 2")                                      # (bags nearly full: the vendor's stop too)
    V._at(L, ns, 50, 50)
    st = V._stops(ns)
    assert quests(st) == want and any(x.startswith("Sell") for x in st)


def test_someone_new_to_the_route_joins_it_at_their_level():
    """none of it done at 31: not the quests of 27 at its start; one who has followed it isn't moved on"""
    early = {700 + i: _q(f"Early {i}", 27, 40, xp=1000) for i in range(90)}
    late = {800 + i: _q(f"Late {i}", 31, 40, xp=1000) for i in range(40)}
    text = "o1 z400 " + " ".join(f"a{q} t{q}" for q in (*early, *late))
    L, ns = boot_with_steps(text, {**DB["quests"], **early, **late}, NPCS)
    now = L.eval("function(ns, at, lv) return ns.GuideRouteNow({ at = at }, lv) end")
    ns.GuideSteps(1)
    assert now(ns, 1, 27) == 1 and now(ns, 1, 31) > 150
    assert now(ns, 175, 31) == 175



def test_a_quest_that_only_leads_to_yours_isnt_waited_for_when_your_route_leaves_it_out():
    """the data's "next in chain" isn't a requirement: with the one before on another race's part of the route, yours never
    came, nor the quests after it (2026-12-29: Goblin Invaders and the six from it, Gathering Idols)"""
    quests = {**QUESTS, 505: _q("Leads There", 26, 40, xp=1000, next=500)}
    def b(steps):
        L, ns = boot_with_steps(steps, quests, NPCS)
        L.execute("C_Map.GetBestMapForUnit = function() return 1441 end; MOCK.px, MOCK.py = 0.50, 0.50")
        return L, ns
    assert first(b("o1 z400 r32 a505 t505 a500 t500 z400 r2 a500 t500 a501 t501")[1]) == "Accept Far One"
    L, ns = b("o1 z400 a500 t500 a505 t505")
    assert first(ns) == "Accept Leads There"                        # (on your route: it first, as the game may ask)


def test_its_own_hand_ins_wait_their_turn_unless_youre_beside_them():
    """a quest done early is handed in where the route has it; right beside its giver you hand it in now"""
    L, ns = boot("o1 z400 a500 a501 t500 t501")
    L.execute("MOCK.done[500] = nil; MOCK.log = { { id = 501, title = 'Near One', complete = true } }")
    ready = L.eval("""function(ns, px)
      MOCK.px, MOCK.py = px, 0.5
      local log = { [501] = { id = 501, complete = true, objectives = {} } }
      local a = { st = { k = 'a', q = 500, leg = 1 }, i = 1, key = 400 }
      local t = { st = { k = 't', q = 501, leg = 1 }, i = 4, key = 400 }
      local o = ns.GuideHandinsFirst({ a, t }, log, {}, 400, { key = 400, area = 400 }, true)
      return o[1].st.q end""")
    assert ready(ns, 0.505) == 501      # 5 yards off
    assert ready(ns, 0.55) == 500       # 45 yards off: the route's next step first


def test_it_takes_nothing_the_route_doesnt_have():
    L, ns = boot("o1 z400 a500 t500")
    assert ns.GuideInOrder() and ns.GuideBeside(501) is None
    assert ns.GuideLoopWaits(L.eval("{ k = 'a', q = 500, leg = 1 }"), 1, 26) is False


def test_the_build_stops_when_its_route_lost_quests(tmp_path):
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import build_companion as B
    route = "o1 z400 " + " ".join(f"a{q} t{q}" for q in range(1, 21))
    (tmp_path / "route.json").write_text(json.dumps({"steps": {"H": route, "H.all": "z1 a9 t9"}}), encoding="utf-8")
    put = lambda r: (tmp_path / "GuideData.lua").write_text('ns.qdb.steps = {["H"]="%s",["H.all"]=""}' % r, encoding="utf-8")
    put(route)
    assert B.lost_quests(tmp_path) == []
    put(route.split(" a10 ")[0])
    assert B.lost_quests(tmp_path) == ["H 11"]


def test_a_searched_route_isnt_planned_over_by_the_next_build(tmp_path, monkeypatch):
    import json
    from wowgold import questdb as QD
    from wowgold import routeguard as RG
    monkeypatch.setattr(RG, "available", lambda: True)
    for first, pending in (("o1 z400 a500 t500", False), ("z400 a500 t500", True)):
        (tmp_path / "route_old.json").write_text(json.dumps({"steps": {"H": first}, "mins": {}}), encoding="utf-8")
        db = {"quests": {500: QUESTS[500]}, "npcs": NPCS, "items": {}, "objects": {}, "zones": {}}
        monkeypatch.setattr(G, "plan_minutes", lambda db: None)
        monkeypatch.setattr(QD, "kept_steps", lambda steps, db, gone=frozenset(): steps)
        assert QD._cached_steps(db, ("H",), tmp_path)["H"] == first
        assert ("_route_pending" in db) is pending
