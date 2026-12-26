"""Quests format 3 and guide format 2 (2026-12-23 memory pass): an area's camps by name, nine characters each, and a side's
races as its letter; the addon reads both, and an older addon gets what it reads"""
import pytest

from tests.test_addon_lua import load_addon
from tests.test_quests import DB
from wowgold import camps as CM
from wowgold import questdb as QD

CAMPS = ("19.0,37.7,1.1,26,26,3,,Cave Looter;20.4,36.6,15.0,24,25,0,H,Tarn's Guard;33.3,0.0,3.3,9999,9999,1,A,Old Watcher;"
         "33.3,70.1,0.0,60,63,1,,Cave Looter;33.3,70.1,0.0,61,63,2,,Cave Bat")


def test_packed_camps_are_the_camps():
    p = CM.pack(CAMPS)
    assert p.startswith("!") and p.count("Cave Looter") == 1 and CM.parse(p) == CM.parse(CAMPS)
    for odd in ("19.05,37.7,1.1,26,26,3,,Cave Looter", "19.0,37.7,1.1,80,80,3,,Cave Looter", "19.0,37.7,1.1,2,2,0,X,Cave Looter", ""):
        assert CM.pack(odd) == odd                    # what doesn't fit stays text


@pytest.mark.parametrize("fmt", [2, None])
def test_the_addon_reads_both(fmt):
    q = next(iter(DB["quests"]))
    db = dict(DB, camps={400: CAMPS}, quests={q: dict(DB["quests"][q], races=8589934770), q + 1: dict(DB["quests"][q], races=4294967373),
                                              q + 2: dict(DB["quests"][q], races=34), q + 3: dict(DB["quests"][q], races=None)})
    core, guide = QD.render_parts(db, 5, fmt)
    assert ("8589934770" in core) == (fmt == 2) and f"ns.dataFormat.guide = {1 if fmt == 2 else 2};" in guide
    L, ns = load_addon(f"local _, ns = ...\n(function(...) {core} end)(...);\n(function(...) {guide} end)(...)")
    assert [ns.Quest(q + k).races for k in range(4)] == [8589934770, 4294967373, 34, None]
    assert list(ns.QuestClassRaces(q))[1] == 8589934770
    assert [ns.CampElite(400, n) for n in ("Cave Looter", "Tarn's Guard", "Old Watcher", "Cave Bat", "Nobody")] == [True, False, True, False, None]
