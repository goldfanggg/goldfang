"""Held by its mobs, kept once you're sent to it, and quests done beside the route's (2026-12-26 in game, the owner, a
level 33 among naga of 32 to 35 for a level 36 quest, sent 2,380 yards off to take another: "it dropped telling me to do
the crawler quest completely"; offered The Corrupter with its mobs still to kill for the route: "why dont I pick this
up?")."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import _q   # noqa: E402
from tests.test_guide_hold import NPCS, QUESTS, at, boot   # noqa: E402

NAGA = [(52.0, 50.0), (53.0, 50.0), (52.0, 52.0), (53.0, 53.0), (54.0, 51.0), (55.0, 50.0)]


def _npc(name, lo, hi, spawns, f=None):
    return {"name": name, "min": lo, "max": hi, "zone": 400, "f": f, "spawns": {400: spawns}}


N = {**NPCS, 80: _npc("Slith Naga", 32, 33, NAGA), 81: _npc("Slith Myrmidon", 34, 35, NAGA),
     82: _npc("Reef Brute", 38, 39, NAGA), 83: _npc("Far Ogre", 32, 33, [(5.0, 5.0), (6.0, 5.0), (5.0, 6.0), (6.0, 6.0), (7.0, 6.0)])}
Q = {**QUESTS,
     400: _q("Other Fish", 36, 52, obj={"n": [80, 81]}, req=20),
     401: _q("Bigger Fish", 38, 52, obj={"n": [82]}, req=20),
     402: _q("Far Errand", 33, 51, obj={"n": [80]}, req=20),
     403: _q("Naga Scalp", 33, 51, obj={"n": [80]}, req=20),
     404: _q("Ogre Teeth", 33, 51, obj={"n": [83]}, req=20),
     405: _q("Old Naga", 10, 51, obj={"n": [80]}, req=5)}


def _log(L, *qs):
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = 'q{q}', complete = {'true' if done else 'false'}, "
        f"objs = {{ {{ text = 'x: 0/5', finished = {'true' if done else 'false'} }} }} }}" for q, done in qs) + "}")


def _boot(level, steps, **kw):
    return boot(level, steps, quests=Q, npcs=N, camps="", **kw)


def _states(ns, q):
    return list(ns.GuideStepStates(q).values())


def test_a_quest_is_held_by_its_mobs_not_by_its_own_level():
    L, ns = _boot(33, "z400 a400 c400 t400 a401 c401 t401", release=-1)
    _log(L, (400, False), (401, False))
    ns.GuideInvalidate()
    assert "c:todo" in _states(ns, 400)     # (level 36, its mobs 32 to 35)
    assert "c:held" in _states(ns, 401)     # (its mobs 38 and 39)
    assert ns.GuideSteps(3)[1].st.q == 400
    at(L, ns, 30)
    assert "c:held" in _states(ns, 400)


def test_a_held_quest_youve_been_sent_to_stays_when_another_opens():
    L, ns = _boot(35, "z400 a401 c401 t401 a301 c301 t301")   # (held till 36)
    L.execute("MOCK.done = { [301] = true }")
    _log(L, (401, False))
    ns.GuideInvalidate()
    s = ns.GuideSteps(3)[1]
    assert s.st.q == 401 and s.released      # (nothing else left here)
    assert ns.GuideSentTo(401) == "visit"
    L.execute("MOCK.done = {}")
    ns.GuideInvalidate()
    assert "c:todo" in _states(ns, 401)      # (another quest open: still yours)
    for mark in (False, True):               # (True: one 0.29.141 kept, or done beside another)
        ns.GuideSentTo(401, mark)
        ns.GuideInvalidate()
        assert "c:held" in _states(ns, 401)
    ns.GuideSentTo(401, "visit")
    at(L, ns, 30)                            # (more than five levels off: held whatever it was sent for)
    assert "c:held" in _states(ns, 401)


def test_a_held_quest_well_over_you_is_not_the_last_thing_left_in_a_zone():
    # 2026-12-26 in game, the owner, 34, with only Ghost-o-plasm Round Up left in Desolace, its spirits 38 and 39: "at this
    # point I feel I should have been sent somewhere else already" (within five levels it's let through, if it's of this
    # visit: the next test)
    L, ns = _boot(30, "z400 a301 c301 t301 a401 c401 t401 z17 a402 c402 t402")
    L.execute("MOCK.done = { [301] = true }")
    _log(L, (401, False))
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].st.q == 402 and "c:held" in _states(ns, 401)
    assert [h.st.q for h in ns.GuideHeld(True).values()] == [401]


def test_a_held_quest_of_a_later_visit_to_the_zone_waits_for_it():
    steps = "z400 a301 c301 t301 {0} z17 a402 c402 t402 z400 {1}"
    held = "a401 c401 t401"
    for here in (True, False):
        L, ns = _boot(35, steps.format(*((held, "") if here else ("", held))))   # (held till 36)
        L.execute("MOCK.done = { [301] = true }")
        _log(L, (401, False))
        ns.GuideInvalidate()
        s = ns.GuideSteps(3)[1]
        assert (s.st.q == 401 and s.released) if here else s.st.q == 402
        assert ns.GuideSentTo(401) == ("visit" if here else False)


def test_a_quest_off_the_route_is_taken_when_its_mobs_are_the_ones_youre_killing():
    L, ns = _boot(33, "z400 a402 c402 t402")
    _log(L, (402, False))
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    assert ns.GuideBeside(403) == 402 and ns.GuideTakesNow(403)
    assert ns.GuideBeside(404) is None and not ns.GuideTakesNow(404)   # (its mobs are elsewhere)
    assert ns.GuideBeside(405) is None                                 # (gray)
    _log(L, (402, True))
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    assert ns.GuideBeside(403) is None                                 # (those mobs are done with)


def test_it_goes_in_the_other_quests_step_and_isnt_offered_for_dropping():
    L, ns = _boot(33, "z400 a402 c402 t402")
    _log(L, (402, False), (403, False), (404, False))
    ns.GuideInvalidate()
    g = ns.GuideSteps(3)[1]
    assert sorted(g.quests.values()) == [402, 403]
    assert [u.e.id for u in ns.GuideUnneeded().values()] == [404]


def _pages(rate):
    """a page all three naga drop, its rate known from the one of them that isn't here"""
    from tests.test_guide_hold import ITEMS
    L, ns = boot(33, "z400 a402 c402 t402", camps="", npcs=N,
                 quests={**Q, 406: _q("Lost Page", 33, 51, obj={"i": [900]}, req=20, counts={900: 1})})
    assert 900 not in ITEMS
    L.eval("""function(ns, rate)
      local item, drops = ns.QItem, ns.QDrops
      ns.QItem = function(i) if i == 900 then return { name = 'Lost Page', npcs = { 80, 83 } } end return item(i) end
      ns.QDrops = function(i) if i == 900 then return { 83, rate, 0 } end return drops(i) end
    end""")(ns, rate)
    _log(L, (402, False))
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    return ns


def test_a_seldom_drop_known_from_another_mob_isnt_taken_for_a_common_one():
    """2026-12-29, the play-through: Stranglethorn's pages, 1-4 in a hundred from the trolls the data names, taken for 35
    in a hundred from the rest: an hour or more each beside another quest"""
    assert _pages(0.02).GuideBeside(406) is None
    assert _pages(0.5).GuideBeside(406) == 402
    assert _pages(-1).GuideBeside(406) == 402      # (nothing known of it: as before)
