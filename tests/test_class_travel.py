"""Your class's own ways about (2026-12-13, the classes' play-throughs: the route was only ever timed with a warrior).
A mage's teleports (and a druid's to Moonglade) are weighed as the hearth is, and a paladin's or warlock's level 40 mount
quests come next once you can take them, wherever they are."""
import pytest

from tests.test_travel_clock import _boot, _first, _know

lupa = pytest.importorskip("lupa.lua51")


def _mage(L, ns, runes=1, spells=(3567,)):
    """you know these spells, with this many Runes of Teleportation; Teleport: Orgrimmar lands by the step (the
    Barrens' Far Away, Thork's), so the test world has it"""
    known = "{" + ",".join(f"[{s}]=true" for s in spells) + "}"
    L.execute(f"IsPlayerSpell = function(id) return ({known})[id] == true end; MOCK.counts[17031] = {runes}")
    for tp in ns.TELEPORTS.values():
        if tp.spell == 3567:
            tp.pt.area, tp.pt.x, tp.pt.y = 17, 51.5, 30.0


def test_a_mage_teleports_when_it_is_the_quickest_way():
    """3,000 yd off, the flight ~2 min and the walk far longer: the teleport, its cast and load, lands by the step"""
    L, ns = _boot(3000, ground=2.5)
    _know(L, 10, 11)
    _mage(L, ns)
    first = _first(ns)
    assert first.title == "Teleport to Orgrimmar"
    assert first.why.startswith("Teleport ~1 min (to Orgrimmar)")
    assert first.special.to.area == 17


def test_no_rune_no_spell_or_the_other_sides_city_is_no_teleport():
    for runes, spells in ((0, (3567,)), (1, ()), (1, (3561,))):   # (no rune; not known; Stormwind's, for the Horde)
        L, ns = _boot(3000, ground=2.5)
        _know(L, 10, 11)
        _mage(L, ns, runes, spells)
        if 3561 in spells:   # (the Alliance's, put by the step too: still not yours)
            for tp in ns.TELEPORTS.values():
                if tp.spell == 3561:
                    tp.pt.area, tp.pt.x, tp.pt.y = 17, 51.5, 30.0
        assert not _first(ns).title.startswith("Teleport"), (runes, spells)


def test_a_teleport_close_to_the_walk_is_walked():
    """a teleport has to save what the hearth must (a minute): a step 300-odd yards off is walked"""
    L, ns = _boot(0, ground=1.0)
    _know(L, 10, 11)
    _mage(L, ns)
    L.execute("MOCK.px, MOCK.py = 0.49, 0.3")   # (beside the step)
    assert not _first(ns).title.startswith("Teleport")


def test_no_teleport_to_where_you_already_stand():
    """a mage in Ironforge, the way out long: "Teleport to Ironforge" at the spot it lands, four times over (2026-12-24)"""
    for x, y, says in ((None, None, False), (51.5, 30.0, True)):
        L, ns = _boot(3000, ground=2.5)
        _know(L, 10)   # (no flight there)
        _mage(L, ns)
        if x is None:   # (it lands where you are)
            for tp in ns.TELEPORTS.values():
                if tp.spell == 3567:
                    tp.pt.area, tp.pt.x, tp.pt.y = 400, L.eval("MOCK.px") * 100, L.eval("MOCK.py") * 100
        assert _first(ns).title.startswith("Teleport") == says, (x, y)


def test_a_teleport_done_does_not_stick_as_the_next_citys():
    """landed in one city, the other's a near tie: the way on, not "Teleport to Undercity", then "to Orgrimmar", in turns"""
    L, ns = _boot(3000, ground=2.5)
    _know(L, 10, 11)
    _mage(L, ns, spells=(3567, 3563))
    by = {tp.spell: tp for tp in ns.TELEPORTS.values()}
    by[3563].pt.area, by[3563].pt.x, by[3563].pt.y = 17, 51.5, 34.0
    assert _first(ns).title == "Teleport to Orgrimmar"
    # (that one landed where you are now; the other doesn't save enough to be picked anew, only by sticking)
    by[3567].pt.area, by[3567].pt.x, by[3567].pt.y = 400, 45.7, 50.7
    L.eval("function(ns) ns.TravelTune = { saves = 200 } end")(ns)
    assert not _first(ns).title.startswith("Teleport")


def test_the_mount_quests_cover_the_planners_and_are_first_only_for_a_race_that_can_take_the_last():
    """GuideOrder.lua's MOUNT_QUESTS (each step: its chain's last quest) and wowgold.goldmethods' CLASS_MOUNT_QUESTS_40
    (the last ones) say the same"""
    from tests.test_addon_lua import load_addon
    from wowgold.goldmethods import CLASS_MOUNT_QUESTS_40
    L, ns = load_addon(None)
    gs = L.eval("function(ns) return ns.GuideShared end")(ns) or ns.GuideShared
    lua = {int(k): int(v) for k, v in gs.MOUNT_QUESTS.items()}
    assert set(lua.values()) == {q for qs in CLASS_MOUNT_QUESTS_40.values() for q in qs}
    assert all(lua[q] == q for q in lua.values())


def test_the_play_through_rides_from_a_class_mount_quest():
    """a paladin's or warlock's level 40 mount quest handed in: riding without the 100 g (tools/playthrough.py)"""
    import tools.playthrough as PT
    P = PT.Player.__new__(PT.Player)
    P.mounted, P.level, P.acct = False, 40, {}
    keep = PT.PLAY_CLASS
    try:
        PT.PLAY_CLASS = "WARRIOR"
        P.class_mount(4490)
        assert not P.mounted
        PT.PLAY_CLASS = "WARLOCK"
        P.class_mount(4489)   # (the first part: not yet)
        assert not P.mounted
        P.class_mount(4490)
        assert P.mounted and P.acct["mount_level"] == 40
    finally:
        PT.PLAY_CLASS = keep
