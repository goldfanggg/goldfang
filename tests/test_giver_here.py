"""A quest giver who's there but isn't offering anything is said to be there (2026-12-26, in game: "it wasnt true, he is
there, just doesn't offer a quest", with Cork Gizelton targeted)."""
import pytest

from tests.test_quest_carry import _boot, _log

GUID = "Creature-0-1-2-3-10-0000ABCD"


@pytest.fixture
def at_giver():
    L, ns = _boot("z400 a102 t102 a100 c100 t100")
    _log(L)
    L.execute("SAID = {}; UNIT = nil; UnitGUID = function(u) if u == UNIT then return '%s' end end;"
              "C_GossipInfo = C_GossipInfo or {}; OFFERS = {}; C_GossipInfo.GetAvailableQuests = function() return OFFERS end" % GUID)
    L.execute("local ns = ...; ns.Print = function(s) SAID[#SAID + 1] = s end", ns)
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507; MOCK.gametime = 100")
    ns.GuideInvalidate(); ns.GuideStepsCached(1)
    return L, ns


def _said(L):
    return " ".join(L.globals().SAID.values())


def test_one_nobody_has_seen_is_away(at_giver):
    L, ns = at_giver
    ns.GiverCheck(100); ns.GiverCheck(146)
    assert ns.GiverAway(10) and "doesn't seem to be here" in _said(L)


def test_one_you_have_targeted_is_here(at_giver):
    L, ns = at_giver
    ns.GiverCheck(100)
    L.execute("UNIT = 'target'"); ns.GiverCheck(120); L.execute("UNIT = nil")
    assert not ns.GiverAway(10)
    ns.GiverCheck(146)
    assert ns.GiverAway(10)
    assert "is here but isn't offering a quest right now" in _said(L) and "doesn't seem" not in _said(L)
