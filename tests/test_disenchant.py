"""Auction, vendor or disenchant (2026-12-21, the rival research's build list #1): the tooltip's Best line compares
the AH after its cut, the vendor and what disenchanting gives on average (Classic's table), and the vendor panel keeps
a green worth more disenchanted when one of your characters is an enchanter."""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_opportunities import DATA, SETUP   # noqa: E402
from tests.test_opportunities import strip   # noqa: E402

# a level 24 green chest (armor, item level 24), a level 34 green sword, a blue at 44 and a shirt
ITEMS = """
MOCK.iteminfo = {
  [9001] = { 'Green Chest', 2, 24, 4, 'INVTYPE_CHEST', 1500, 2 },
  [9002] = { 'Green Sword', 2, 34, 2, 'INVTYPE_WEAPON', 4000, 2 },
  [9003] = { 'Blue Ring', 3, 44, 4, 'INVTYPE_FINGER', 3000, 1 },
  [9004] = { 'Shirt', 2, 20, 4, 'INVTYPE_BODY', 100, 2 },
}
C_Item.GetItemInfo = function(id) local i = MOCK.iteminfo[id]
  if i then return i[1], nil, i[2], i[3], 1, nil, nil, 1, i[5], nil, i[6], i[4], 0, i[7] end
  if GetItemInfo then return GetItemInfo(id) end end
"""
PRICES = {10940: 1000, 10998: 4000, 10978: 6000, 11083: 2000, 11134: 9000, 11138: 12000, 11177: 30000}


def boot():
    L, ns = load_addon(DATA, setup=SETUP + ITEMS)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("local ns, p = ...; local old = ns.Price; ns.Price = function(id) return p[id] or old(id) end", ns,
              L.table_from(PRICES))
    return L, ns


def test_the_disenchant_average_follows_classics_table():
    L, ns = boot()
    # 21-25 armor: 75% 4-6 Strange Dust, 15% 1-2 Lesser Astral, 10% Small Glimmering; after the 5% cut
    want = (0.75 * 5 * 1000 + 0.15 * 1.5 * 4000 + 0.10 * 6000) * 0.95
    assert abs(ns.DisenchantValue(9001) - want) <= 1
    # a 31-35 weapon gives mostly essence
    want = (0.20 * 3.5 * 2000 + 0.75 * 1.5 * 9000 + 0.05 * 12000) * 0.95
    assert abs(ns.DisenchantValue(9002) - want) <= 1
    assert abs(ns.DisenchantValue(9003) - 30000 * 0.95) <= 1   # (a blue: its shard)
    assert ns.DisenchantValue(9004) is None   # (a shirt)


def test_the_tooltip_says_which_is_best():
    L, ns = boot()
    best, v = ns.ItemVerdict(9001, 3000)
    assert best == "disenchant" and v.auction == 2850 and v.vendor == 1500
    line = [strip(str(x)) for x in ns.VerdictLine(9001, 3000).values()]
    assert line[0] == "Best" and line[1].startswith("Disenchant ~") and "AH" in line[1] and "vendor" in line[1]
    # a bound blue isn't for the AH
    best, v = ns.ItemVerdict(9003, 90000)
    assert v.auction is None and best == "disenchant"
    # nothing to disenchant and the AH pays more: no line (the Market line says it)
    assert ns.VerdictLine(9004, 3000) is None


def test_the_vendor_keeps_a_green_for_your_enchanter():
    L, ns = boot()
    L.execute("GoldfangDB.enchanters = {}")
    info = L.eval("{ itemID = 9001, quality = 2, isBound = false }")
    L.execute("local ns = ...; MOCK.counts[9001] = 1; ns.data.items[9001] = { p = 1000 }; ns.VendorPrice = function() return 1500 end", ns)
    assert ns.VendorReason(info) is not None   # (no enchanter: the vendor pays more than the AH nets)
    L.execute("GoldfangDB.enchanters['Lira Ember - Testrealm'] = true")
    assert ns.VendorReason(info) is None


def test_an_enchanter_on_another_ruleset_doesnt_count():
    # (2026-12-21, the review: you can't mail them, so the vendor panel kept greens nobody could disenchant)
    L, ns = boot()
    L.execute("GoldfangDB.enchanters = { ['Oro Ember - Testrealm'] = true };"
              " GoldfangDB.chars['Oro Ember - Testrealm'] = { t = 1, ruleset = 'Hardcore' }")
    assert ns.HasEnchanter() is False
    L.execute("GoldfangDB.chars['Oro Ember - Testrealm'].ruleset = 'Normal'; local ns = ...; ns.keptKey = nil", ns)
    assert ns.HasEnchanter() is True
