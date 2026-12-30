"""A quest held for a camp of mobs well over you (2026-11-27, the owner, on a level 6 Undead priest sent to Seeking
Refuge, a level 7 escort whose giver stands on the edge of the Vile Fin camp: the guide holds it, "come back at level 8
(Vile Fin camp, 9-10)", and moves on; the hold lifts when you're clear of the camp). Guide.lua's heldAt, Danger.lua's
ns.DangerLift (the arrow's check: a camp's lowest level, an elite 3 more, 3 or more over you, 2 for an escort)."""
import re

import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_guide import SETUP, _q, asked   # noqa: E402
from tests.test_opportunities import DATA, SETUP as OPP_SETUP   # noqa: E402
from tests.test_quests import DB   # noqa: E402
from wowgold import questdb as QD   # noqa: E402

# (the mock's map: 1,000 yards a side, 10 yards a map percent) Bareth at 32, 46.4; the Muckdwellers 66-100 yards east of
# him: out of reach of a quest taken there (HOLD_NEAR 60), not of an escort that walks you out (HOLD_NEAR_ESCORT 100)
MUCK = [(39.0, 46.0), (39.0, 47.0), (38.5, 45.0), (40.0, 44.0), (41.0, 48.0), (42.0, 46.0)]
CAMP = "40,46,3,9,10,0,,Vile Fin Muckdweller"
NPCS = {**DB["npcs"], **{
    50: {"name": "Bareth Dawnstone", "min": 8, "max": 8, "zone": 400, "f": "H", "spawns": {400: [(32.0, 46.4)]}},
    51: {"name": "Deathguard Burgess", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(60.0, 52.0)]}},
    52: {"name": "Coleman Farthing", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(70.0, 50.0)]}},
    60: {"name": "Vile Fin Muckdweller", "min": 9, "max": 10, "zone": 400, "f": None, "spawns": {400: MUCK}},
    61: {"name": "Rattlecage Soldier", "min": 6, "max": 7, "zone": 400, "f": None,
         "spawns": {400: [(75.0, 55.0), (76.0, 56.0), (77.0, 55.0)]}},
}}
QUESTS = {**DB["quests"], **{
    300: _q("Seeking Refuge", 7, 50, finish=51, escort=True),
    301: _q("Fields of Grief", 6, 52, obj={"n": [61]}),
    302: _q("Murloc Fins", 9, 52, obj={"n": [60]}, req=5),
    303: _q("Gills for the Apothecary", 7, 52, obj={"i": [70]}),
}}
ITEMS = {**DB["items"], 70: {"name": "Vile Fin Gill", "n": [60], "o": None}}
NO_ESCORT = {**QUESTS, 300: _q("Seeking Refuge", 7, 50, finish=51)}   # (the same, no escort, its giver by the camp)
BY_CAMP = {**NPCS, 50: {**NPCS[50], "spawns": {400: [(36.0, 46.4)]}}}
STEPS = "z400 a300 t300 a301 c301 t301"


def boot(level, steps=STEPS, quests=QUESTS, npcs=NPCS, camps=CAMP, escorts=True, release=5):
    """escorts: only escorts held (as shipped); False: every quest so placed. release: Guide.lua's HOLDS.release"""
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=quests, npcs=npcs, items=ITEMS, camps={400: camps})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute(f"MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = {level}; MOCK.px, MOCK.py = 0.50, 0.50")
    ns.GuideHolds.escorts, ns.GuideHolds.release = escorts, release
    ns.GuideInvalidate()
    return L, ns


def at(L, ns, level):
    L.execute(f"MOCK.lvl = {level}")
    ns.GuideInvalidate()


def first(ns):
    return ns.GuideSteps(3)[1].title


def test_an_escort_whose_giver_is_by_a_camp_two_levels_over_you_is_held_till_you_are_clear_of_it():
    L, ns = boot(6)
    assert first(ns) == "Accept Fields of Grief"                       # moved on: the route's next
    held = list(ns.GuideHeld().values())
    assert [h.st.q for h in held] == [300]
    assert ns.GuideHeldWords(held[0], True) == "Seeking Refuge at level 8 (Vile Fin Muckdweller camp, level 9-10)"
    assert ns.GuideHeldWords(held[0]) == ("Seeking Refuge: come back at level 8 (its giver is in the Vile Fin "
                                          "Muckdweller camp, level 9-10; an escort drags you through it)")
    assert "a:held" in list(ns.GuideStepStates(300).values())
    at(L, ns, 7)                                                      # the camp's lowest 2 over you: still held
    assert first(ns) == "Accept Fields of Grief"
    at(L, ns, 8)                                                      # 1 over: back, in the route's place
    assert first(ns).startswith("Accept Seeking Refuge")
    assert ns.GuideHeld() is None


def test_said_once_in_chat_and_on_the_next_box():
    from tests.test_next_box import titles
    L, ns = boot(6)
    said = []
    ns.Print = lambda s: said.append(s)
    ns.GuideSteps(3)
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    assert said == ["Guide: holding Seeking Refuge: come back at level 8 (its giver is in the Vile Fin Muckdweller camp, "
                    "level 9-10; an escort drags you through it)."]
    for f in ("GuideNearby", "GuideAsYouGo", "RestockLine", "PartyLines", "GuideUnneeded"):
        setattr(ns, f, L.eval("function() return nil end"))
    assert "Held: Seeking Refuge at level 8 (Vile Fin Muckdweller camp, level 9-10)" in titles(L, ns)


def test_a_quest_taken_there_is_not_held_by_mobs_out_of_reach_of_its_giver():
    quests = {**QUESTS, 300: _q("Seeking Refuge", 7, 50, finish=51)}   # (not an escort)
    L, ns = boot(6, quests=quests)
    assert first(ns).startswith("Accept Seeking Refuge")
    assert ns.GuideHeld() is None


def test_a_camp_of_the_quests_own_mobs_at_its_level_is_the_quest_over_it_its_a_danger():
    L, ns = boot(6, steps="z400 a302 c302 t302 a303 c303 t303 a301 c301 t301", escorts=False)
    # Murloc Fins (9) is for the Muckdwellers (9-10): killing them is the quest. Gills for the Apothecary (7) wants their
    # drops: 9-10 is over a level 7 quest's, so they count, and it's held till they're 2 over you
    assert list(ns.GuideSteps(3)[1].quests.values()) == [302, 301]           # (Coleman gives all three)
    held = list(ns.GuideHeld().values())
    assert [h.st.q for h in held] == [303] and held[0].at == "objectives" and held[0].lift == 7
    assert ns.GuideHeldWords(held[0]) == ("Gills for the Apothecary: come back at level 7 (its objectives are in the Vile "
                                          "Fin Muckdweller camp, level 9-10)")
    at(L, ns, 7)
    assert ns.GuideHeld() is None


def test_in_your_log_its_objectives_step_waits_too():
    L, ns = boot(6, steps="z400 a303 c303 t303 a301 c301 t301", escorts=False)
    L.execute("MOCK.log = { { id = 303, title = 'Gills for the Apothecary', complete = false, "
              "objs = { { text = '0/6 Vile Fin Gill', finished = false } } } }")
    ns.GuideInvalidate()
    assert first(ns) == "Accept Fields of Grief"
    assert "c:held" in list(ns.GuideStepStates(303).values())


@pytest.mark.parametrize("camps, npc", [
    # the other side's NPCs: the arrow goes round their guards; for a hold, a town's Alliance by a giver isn't a camp
    ("40,46,3,30,30,0,A,Vile Fin Muckdweller", {"f": "A", "min": 30, "max": 30}),
    # a named mob: a few spawns of it in the data, not a camp
    (CAMP, {"spawns": {400: MUCK[:3]}}),
    # a camp's circle round all of a mob's spawns, the giver in it, its mobs far off
    ("40,46,12,9,10,0,,Vile Fin Muckdweller", {"spawns": {400: [(x + 12, y) for x, y in MUCK]}}),
    # Forever's NPCs with levels no mob has (9999)
    ("40,46,3,9999,9999,1,,Vile Fin Muckdweller", {"min": 9999, "max": 9999}),
])
def test_not_held_for_what_isnt_a_camp(camps, npc):
    npcs = {**NPCS, 60: dict(NPCS[60], **npc)}
    L, ns = boot(6, npcs=npcs, camps=camps)
    assert first(ns).startswith("Accept Seeking Refuge")


def test_shipped_only_escorts_are_held_and_last_in_the_zone_one_still_waits():
    # (every quest so placed held: +5 to +26 h to 60 on the play-through; escorts alone, done last in their zone, -0.1 to
    # +1.0 h: Guide.lua's HOLDS)
    L, ns = boot(6, steps="z400 a300 t300 a303 c303 t303 a301 c301 t301")
    assert [h.st.q for h in ns.GuideHeld().values()] == [300]            # Gills (not an escort) isn't held
    L.execute("MOCK.done[301] = true; MOCK.done[303] = true")               # the rest of the zone done, still 6
    ns.GuideInvalidate()
    # (an escort isn't let through as the last one here: too soon it fails, 2026-12-26 in game, the owner's caravan)
    assert not any("Seeking Refuge" in s.title for s in ns.GuideSteps(3).values() if s.st and s.st.k == "a")
    assert first(ns).startswith("Grind") and [h.st.q for h in ns.GuideHeld(True).values()] == [300]


def test_last_in_the_zone_another_held_quest_is_done_with_a_warning():
    L, ns = boot(6, steps="z400 a300 t300", quests=NO_ESCORT, npcs=BY_CAMP, escorts=False)
    s = ns.GuideSteps(3)[1]
    assert s.title.startswith("Accept Seeking Refuge")
    assert s.why == "last here, careful: the Vile Fin Muckdweller camp, level 9-10"
    assert ns.GuideHeld() is None


def test_with_only_held_quests_left_you_grind_to_the_first_of_them_not_past_it():
    # (Grimtotem Spying, 28, opens at 24: grinding to 24 would go past the hold's 8)
    L, ns = boot(6, steps="z400 a300 t300 a101 t101", release=-1)
    g = ns.GuideSteps(3)[1]
    assert g.st.k == "grind" and g.title == "Grind to level 8"


def test_one_open_now_in_a_zone_the_route_has_left_isnt_gone_back_for():
    # Seeking Refuge was held in Tirisfal (400) at 6; you've gone on to the Barrens (17) at 8: it's open now, but the guide
    # doesn't send you back for it while the route has work where you are; back in its zone, it's offered
    steps = "z400 a300 t300 a301 c301 t301 z17 a103 t103"
    quests = {**QUESTS, 103: dict(QUESTS[103], lvl=8, req=6)}
    L, ns = boot(8, steps=steps, quests=quests)
    L.execute("MOCK.done[301] = true; C_Map.GetBestMapForUnit = function() return 1413 end")
    ns.GuideInvalidate()
    assert first(ns) == "Accept Elsewhere"
    # (back in its zone, by its giver: the zone you're working on now. 2026-12-08: a zone's border alone no longer
    # switches it, the nearer step does)
    L.execute("C_Map.GetBestMapForUnit = function() return 1441 end; MOCK.px, MOCK.py = 0.32, 0.464")
    ns.GuideInvalidate()
    assert first(ns).startswith("Accept Seeking Refuge")


def test_the_play_through_counts_the_holds():
    import inspect
    P = pytest.importorskip("tools.playthrough", reason="the play-through stays on the owner's PC")
    assert "GuideHeld(True)" in inspect.getsource(P.run) and "held for a camp over you" in inspect.getsource(P.report)
    assert re.search(r'"held": held', inspect.getsource(P.run))


def _db(camps=CAMP):
    return dict(DB, quests=QUESTS, npcs=NPCS, items=ITEMS, camps={400: camps}, yards={"Thousand Needles": (1000.0, 1000.0)})


def test_the_planner_holds_the_same_quests_as_the_game():
    """wowgold.camps.hold_lifts is Danger.lua's twin: the route plans a held quest from the level the game offers it at"""
    from wowgold import camps as CM
    lifts = CM.hold_lifts(_db())
    assert lifts == {300: 8, 303: 7}
    L, ns = boot(6, steps="z400 a300 t300 a302 c302 t302 a303 c303 t303 a301 c301 t301", escorts=False)
    for q in (300, 301, 302, 303):
        lua = ns.GuideHeldAt(q, "a", 1)   # (lift, camp, at)
        assert (lua[0] if lua else 0) == lifts.get(q, 0), q


def test_the_planner_takes_a_held_quest_from_the_level_its_clear_from():
    from wowgold import journey as JY
    from tests.test_journey import _journey
    pool = {q: dict(QUESTS[q]) for q in (300, 301, 303)}
    db = dict(_db(), quests=pool)
    # (off as shipped: rebuilding the route around them reshuffled it, Alliance +6 to +8 h to 60; journey.CAMP_HOLD)
    assert JY.CAMP_HOLD is False
    J, _ = _journey(db, pool)
    assert JY.hold_reqs(J, db, pool) == 0 and J.Q[300].req == 5
    try:
        JY.CAMP_HOLD = True
        J, _ = _journey(db, pool)
        assert JY.hold_reqs(J, db, pool) == 2
        assert (J.Q[300].req, J.Q[301].req, J.Q[303].req) == (8, 4, 7)
        JY.CAMP_HOLD = "escort"
        J, _ = _journey(db, pool)
        assert JY.hold_reqs(J, db, pool) == 1 and (J.Q[300].req, J.Q[303].req) == (8, 5)
    finally:
        JY.CAMP_HOLD = False


def test_an_escort_whose_attackers_arent_known_waits_for_its_own_level():
    """2026-12-26 in game, the owner, 33, on a level 38 escort: "first pack of mobs that spawns was level 40\""""
    quests = {**QUESTS, 304: _q("Caravan", 12, 51, finish=52, escort=True)}
    L, ns = boot(6, steps="z400 a301 a304 t304 c301 t301", quests=quests, camps="")
    assert ns.GuideHeldAt(304, "a", 9) and ns.GuideHeldAt(304, "a", 9)[0] == 10
    assert not ns.GuideHeldAt(304, "a", 10)
    assert not ns.GuideHeldAt(301, "a", 6)                                      # (no escort: as before)
    assert "Caravan" not in " ".join(s.title for s in ns.GuideSteps(5).values())
    h = L.eval("function(ns) local l, c, at = ns.GuideHeldAt(304, 'a', 9); return ns.GuideHeldWords({ st = { q = 304 }, lift = l, camp = c, at = at }, true) end")(ns)
    assert h == "Caravan at level 10 (a level 12 escort)"


def test_two_deaths_to_a_quests_mobs_hold_it_till_two_levels_on():
    """2026-12-08 in game, the owner, dead twice to Burning Destroyers (26-27, not elite) at 25: "I've died twice to
    these, they're too strong for my level". Two deaths to one kind of mob near your level hold its quests, as a camp
    over you does, till you're two levels past the last one"""
    from tests.test_guide import boot_with_steps
    from tests.test_quests import DB
    L, ns = boot_with_steps("z400 a100 c100 t100", DB["quests"])
    L.execute("MOCK.lvl = 25")
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = { { text = 'Galak Scout slain: 0/12', finished = false } } } }")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100
    ns.DeathNote(L.eval("{ [20] = true }"), 25)
    assert ns.GuideHeldAt(100, "c", 25) is None                   # (one death: not yet)
    ns.DeathNote(L.eval("{ [20] = true }"), 25)
    lift = ns.GuideHeldAt(100, "c", 25)
    assert lift[0] == 27 and lift[2] == "objectives"
    words = ns.GuideHeldWords(L.eval("function(ns) local l, c, at = ns.GuideHeldAt(100, 'c', 25); return { st = { q = 100 }, lift = l, camp = c, at = at } end")(ns))
    assert words.startswith("Pacify the Centaur: come back at level 27 (you died to Galak Scout 2 times)")
    ns.GuideInvalidate()
    assert all(s.st.q != 100 or s.st.k == "t" for s in ns.GuideSteps(4).values())   # (its objectives held)
    assert ns.GuideHeldAt(100, "c", 27) is None                   # (two levels on: back)
    # a death long ago doesn't count toward a new one: the count starts again
    ns.DeathNote(L.eval("{ [20] = true }"), 30)
    assert ns.GuideHeldAt(100, "c", 30) is None


def test_dying_with_a_mob_targeted_counts_it():
    from tests.test_guide import boot_with_steps
    from tests.test_quests import DB
    L, ns = boot_with_steps("z400 a100 c100 t100", DB["quests"])
    L.execute("MOCK.lvl = 25; UnitGUID = function(u) if u == 'target' then return 'Creature-0-1-1-1-20-00001' end end")
    L.execute("MOCK.fire('PLAYER_DEAD'); MOCK.fire('PLAYER_DEAD')")
    d = L.eval("function(ns) return ns.db.deaths[ns.CharKey()][20] end")(ns)
    assert d.n == 2 and d.lv == 25
    assert ns.GuideHeldAt(100, "c", 25)[0] == 27


def test_a_flight_taken_for_a_quest_released_in_its_zone_is_still_for_it_where_you_land():
    # 2026-12-24, the play review: in Booty Bay with only a held quest left in Stranglethorn it was released, and the way
    # there a flight to Duskwood; landed, out of Stranglethorn, it was held again and the guide flew back for the route's
    # next zone: "Fly to Duskwood" and "Fly to Booty Bay" five times in a row, for 3 of 14 characters
    quests = {**NO_ESCORT, 304: _q("Far Off", 6, 52, zone=17)}
    L, ns = boot(6, steps="z400 a300 t300 z17 a304 t304", quests=quests, npcs=BY_CAMP, escorts=False)
    assert first(ns).startswith("Accept Seeking Refuge")                 # (nothing else left here: released)
    land = "C_Map.GetBestMapForUnit = function() return 1411 end"
    L.execute(land)                                                      # (walked out of the zone: the route's next)
    ns.GuideInvalidate()
    assert first(ns) == "Accept Far Off"
    L, ns = boot(6, steps="z400 a300 t300 z17 a304 t304", quests=quests, npcs=BY_CAMP, escorts=False)
    assert first(ns).startswith("Accept Seeking Refuge")
    L.execute(land)
    ns.ArrowBearing = L.eval("function(w) return w and 3000 end")        # (farther than STICK_NEAR)
    fly = L.table(st=L.table(k="fly"))
    ns.GuideTripNote(fly, 400, 400)                                      # (flown out of it for that quest: still that)
    ns.GuideInvalidate()
    assert first(ns).startswith("Accept Seeking Refuge")
    ns.GuideInvalidate()
    assert first(ns).startswith("Accept Seeking Refuge") and ns.GuideTripFor() == 400
    L.execute("C_Map.GetBestMapForUnit = function() return 1441 end")    # (there: the trip's over)
    ns.GuideInvalidate()
    assert first(ns).startswith("Accept Seeking Refuge") and ns.GuideTripFor() is None
    ns.GuideTripNote(fly, 400, 400)                                      # (a trip long ago isn't one)
    L.execute(land + "; MOCK.gametime = (MOCK.gametime or 100) + 700")
    ns.GuideInvalidate()
    assert first(ns) == "Accept Far Off"
