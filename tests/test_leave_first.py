"""Before you leave (Leave.lua, 2026-11-27 in game, the owner, a level 8 paladin at Bandarion Keep: "why is it telling
me to hearth when I have these quests nearby?"): before a hearth, a flight or a crossing, the objectives of quests
already in your log right by you, that the route would otherwise bring you back here for, come first.

The test world: Thousand Needles (map 1441); a map percent is 10 yards, or 30 with the big map (_boot(big=True))."""
import pytest

pytest.importorskip("lupa.lua51")

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, asked

# you stand by the Galak Scouts (33, 39 and 34, 40: Pacify the Centaur's, in your log); three errands at the far end of
# the map, then the scouts' step in the route
_NPCS = {**DB["npcs"],
         40: {"name": "Far Fen", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(90.0, 90.0)]}},
         41: {"name": "Far Moss", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(92.0, 88.0)]}},
         42: {"name": "Far Reed", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(88.0, 92.0)]}},
         43: {"name": "Scout Watcher", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(30.0, 37.0)]}},
         44: {"name": "Innkeeper Far", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(89.0, 89.0)]}}}
_QUESTS = {**DB["quests"],
           160: _q("Fen Errand", 25, 40), 161: _q("Moss Errand", 25, 41), 162: _q("Reed Errand", 25, 42),
           163: _q("Watch the Scouts", 25, 43)}
_ROUTE = "z400 a160 t160 a161 t161 a162 t162 c100 t100"
_LOG = """MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
                         objs = { { text = '0/12 Galak Scout slain', finished = false } } } }"""


def _boot(route=_ROUTE, big=False, lvl=26):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": route}, quests=_QUESTS, npcs=_NPCS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    if big:   # (a map 3,000 yards across: far enough off for the hearth)
        L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 3000, y = (1 - v.x) * 3000 } end""")
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute(f"MOCK.lvl = {lvl}; MOCK.px, MOCK.py = 0.36, 0.42")
    L.execute(_LOG)
    ns.GuideInvalidate()
    return L, ns


def _home_at_the_far_end(L, ns):
    me = ns.PlayerName()
    L.execute(f"""GoldfangDB.travel = GoldfangDB.travel or {{}}
      GoldfangDB.travel['{me}'] = GoldfangDB.travel['{me}'] or {{ fp = {{}}, nodes = {{}} }}
      GoldfangDB.travel['{me}'].home = {{ area = 400, x = 89, y = 89, name = 'Far Inn' }}
      MOCK.counts[6948] = 1; GetItemCooldown = function() return 0, 0 end""")
    ns.GuideInvalidate()


def test_before_you_hearth_the_objectives_beside_you_come_first():
    L, ns = _boot(big=True)
    _home_at_the_far_end(L, ns)
    shown = ns.GuideSteps(3)
    first, second = shown[1], shown[2]
    assert first.st.k == "c" and first.st.q == 100
    assert first.why.startswith("before you hearth to Far Inn: Pacify the Centaur is ")
    assert "from you (or a trip back for it later)" in first.why
    assert second.title == "Hearth to Far Inn"
    # the objectives done: Longhorn on the way (391 yd off, by the way you'd walk), then the hearth again
    L.execute("""MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true; MOCK.log[1].objs[1].text = '12/12 Galak Scout slain'""")
    ns.GuideHoldReset(); ns.GuideInvalidate()
    shown = list(ns.GuideSteps(3).values())
    assert shown[0].title == "Hand in Pacify the Centaur" and not any(x.st.k == "c" for x in shown)


def test_without_the_rule_the_hearth_came_first():
    # (the owner's case as it was: the Next box said hearth with the scouts beside you)
    L, ns = _boot(big=True)
    _home_at_the_far_end(L, ns)
    ns.GuideLeaveFirst = None
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Hearth to Far Inn"


def test_not_before_a_walk_off_on_foot():
    # (the play-through, 2026-11-27: before a walk of 600 or 1,500+ yards it was 0.2-0.3 h slower to 60 for four of five
    # characters; before travel, no slower for any)
    L, ns = _boot()   # (the errands 700 yards off, on foot; no hearth)
    shown = list(ns.GuideSteps(3).values())
    # (the scouts beside you first: a pass works out 8 steps and pulls the near kill forward, as the play-through always
    # has, 2026-12-04; not the leave-first rule's "before you")
    assert shown[0].title != "Hearth to Far Inn"
    assert not any((x.why or "").startswith("before you") for x in shown)


def test_not_when_the_next_step_is_near():
    L, ns = _boot(route="z400 a163 t163 a160 t160 a161 t161 a162 t162 c100 t100")
    first = ns.GuideSteps(3)[1]
    assert first.title.startswith("Accept Watch the Scouts")   # (the watcher 60 yards off: not leaving)


def test_not_a_quest_well_over_you_nor_one_the_route_comes_back_for_anyway(monkeypatch):
    # (3 over you at 26, and its mobs too: one whose mobs are your level is yours to do, 2026-12-26 in game, the owner)
    monkeypatch.setitem(_QUESTS, 100, dict(DB["quests"][100], lvl=29))
    L, ns = _boot(big=True)
    _home_at_the_far_end(L, ns)
    assert ns.GuideSteps(3)[1].title.startswith("Kill Galak Scout")
    with monkeypatch.context() as m:
        m.setitem(_NPCS, 20, dict(DB["npcs"][20], min=30, max=31))
        L, ns = _boot(big=True)
        _home_at_the_far_end(L, ns)
        assert ns.GuideSteps(3)[1].title == "Hearth to Far Inn"
    # the route comes back here first for another step by the scouts: that's when
    monkeypatch.setitem(_QUESTS, 100, DB["quests"][100])
    L, ns = _boot(route="z400 a160 t160 a161 t161 a163 t163 a162 t162 c100 t100", big=True)
    L.execute("MOCK.px, MOCK.py = 0.40, 0.45")   # (the watcher 384 yd off, the scouts 234)
    _home_at_the_far_end(L, ns)
    # (2026-11-28, Guide.lua's hearthFirst: town, the watcher, town again is now the watcher first, then the hearth;
    # this rule's own case with that off)
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 163 and first.why.startswith("on the way: then back to Far Inn")
    ns.GuideHearthFirstSet(False)
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.title == "Hearth to Far Inn"
    ns.GuideHearthFirstSet(True)


def test_not_a_timed_quest_an_escort_or_one_done_as_you_go(monkeypatch):
    for flag in ("timer", "escort", "spread"):
        q = dict(DB["quests"][100], **{flag: 1 if flag == "spread" else (900 if flag == "timer" else True)})
        monkeypatch.setitem(_QUESTS, 100, q)
        L, ns = _boot(big=True)
        _home_at_the_far_end(L, ns)
        first = ns.GuideSteps(3)[1]
        assert not (first.st.k == "c" and first.st.q == 100 and first.why.startswith("before you")), flag


def test_a_town_visit_keeps_its_stops_first():
    # (Guide.lua asks Leave.lua only when no visit is on)
    import inspect  # noqa: F401
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang_Guide" / "Guide.lua").read_text(encoding="utf-8")
    assert "if ns.GuideLeaveFirst and not order.visit" in src
    assert src.index("ns.VisitOrder(order, log, here") < src.index("ns.GuideLeaveFirst(order,")


def test_not_objectives_in_a_camp_well_over_you():
    # (Danger.lua's hold check, as Guide.lua works it out for a quest: its objectives clear of camps 3+ over you from
    # level 27 here; the route does them later)
    L, ns = _boot(big=True)
    _home_at_the_far_end(L, ns)
    L.execute("function _G.__camp(q) return { o = 27, g = 0 } end")
    L.eval("function(ns) ns.GuideCampOf = __camp end")(ns)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Hearth to Far Inn"
    L.execute("MOCK.lvl = 27")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].st.q == 100


def test_the_words_say_how_you_are_leaving():
    L, ns = _boot()
    t = L.eval("function(how) return { st = { k = 'c', q = 100 }, leaveHow = how, leaveYards = 120 } end")
    assert ns.GuideLeaveWords(t("Take the zeppelin to Undercity")) == \
        "before you take the zeppelin to Undercity: Pacify the Centaur is 120 yd from you (or a trip back for it later)"
    assert ns.GuideLeaveWords(t("Fly to The Barrens")).startswith("before you fly to The Barrens: ")
