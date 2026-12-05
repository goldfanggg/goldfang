"""Quests you've over-levelled (2026-11-27, the owner: "If we over-level an area and the quests are no longer optimal we
can drop them (if plan is levelling). Other addons have a quest clean up function"). On the levelling route a grey quest
in your log, its objectives not right where you are, isn't routed any more and the cleanup offers to drop it, even on
this map; never one ready to hand in, nor one a quest still to come needs, nor on the completionist route. Grey is where
the route itself stops taking a quest (wowgold.journey's available()). A level 26 character; the test world is 1000 x
1000 yards a map."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import boot_with_steps, _q
from tests.test_quests import DB
from tests.test_next_box import ROWS, plain

# Old Scouts: level 10 (grey at 26), the scouts at 33,39 its objective; Next Scouts needs it first
_QUESTS = {**DB["quests"],
           905: _q("Old Scouts", 10, 10, obj={"n": [20]}, counts={20: 5}),
           906: _q("Next Scouts", 26, 10, obj={"n": [20]}, counts={20: 5}, pre=[907]),
           907: _q("Old Chain", 10, 10, obj={"n": [20]}, counts={20: 5})}
_STEPS = "z400 a905 c905 t905 a907 c907 t907 a906 c906 t906 a100 c100 t100"


def _boot(at=(60, 60)):
    L, ns = boot_with_steps(_STEPS, _QUESTS)
    L.execute(f"MOCK.px, MOCK.py = {at[0] / 100}, {at[1] / 100}")
    return L, ns


def _log(L, *entries):
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = 'q{q}', complete = {'true' if c else 'false'}, "
        f"objs = {{ {{ text = 'Galak Scout slain: {5 if c else 0}/5', finished = {'true' if c else 'false'} }} }} }}"
        for q, c in entries) + "}")


def _drops(ns):
    return {int(u.e.id): u.why for u in (ns.GuideUnneeded() or {}).values()}


def _steps(ns):
    ns.GuideInvalidate()
    return [(s.st.k, int(s.st.q)) for s in ns.GuideSteps(8).values()]


def test_a_grey_quest_whose_objectives_are_off_over_here_is_dropped_and_not_routed():
    L, ns = _boot()
    _log(L, (905, False))
    assert _drops(ns) == {905: "over-levelled: grey now, the levelling route won't do it"}
    assert ("c", 905) not in _steps(ns)


def test_right_where_you_are_it_is_still_done():
    L, ns = _boot(at=(34, 41))                          # among the scouts
    _log(L, (905, False))
    assert 905 not in _drops(ns)
    assert ("c", 905) in _steps(ns)


def test_never_one_ready_to_hand_in_nor_one_a_quest_to_come_needs():
    L, ns = _boot()
    _log(L, (905, True))
    assert 905 not in _drops(ns)                         # (done: hand it in)
    _log(L, (907, False))
    assert 907 not in _drops(ns)                         # (Next Scouts needs it first)
    assert ("c", 907) in _steps(ns)


def test_the_completionist_keeps_them():
    L, ns = _boot()
    ns.SetGuidePath("all")
    _log(L, (905, False))
    assert 905 not in _drops(ns)


def test_the_next_box_offers_the_drop_with_the_log_not_full():
    L, ns = _boot()
    _log(L, (905, False))
    ns.GuideInvalidate()
    ns.RefreshTracker()
    rows = [plain(r.title) for r in L.execute(ROWS).values()]
    assert "Drop q905" in rows


def test_a_grey_class_quest_the_guide_still_sends_you_to_is_never_offered_for_dropping():
    # 2026-11-28: a route kept Forged Steel, a grey warrior quest in a class chain, at level 16. The guide sent you to its
    # objectives (a class quest is never "low") and the cleanup offered to drop it as over-levelled, so the play-through
    # took it and dropped it 4,406 times. The cleanup now keeps the guide's own exceptions, and anything it's sending you to
    quests = {**_QUESTS, 908: _q("Old Armour", 10, 10, cls=1, obj={"n": [20]}, counts={20: 5}, nxt=909),
              909: _q("New Armour", 26, 10, cls=1, obj={"n": [20]}, counts={20: 5})}
    L, ns = boot_with_steps("z400 a100 c100 t100 z400 k1 a908 c908 t908 a909 c909 t909", quests)
    L.execute("MOCK.px, MOCK.py = 0.6, 0.6")
    _log(L, (908, False))
    assert ("c", 908) in _steps(ns)                      # (the guide's on it: a class chain)
    assert 908 not in _drops(ns)
    # and a plain grey quest off over here is still offered, as before
    _log(L, (908, False), (905, False))
    assert 905 in _drops(ns) and 908 not in _drops(ns)
