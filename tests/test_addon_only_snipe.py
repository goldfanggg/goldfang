"""Snipe and Reputation without the companion (2026-12-20, the addon-only first hour review; the owner: "yes do both
fixes and build it"). Snipe was a dead tab without the companion: it now flags listings well under the region's sale
price the release ships, for items that sell every day. Reputation listed every faction in the quest data, Forever's
own as "Faction 2827" and one with nothing left as "0 quests left, 0 reputation"."""
import re

from tests.test_addon_only_newbie import boot, page
from tests.test_opportunities import SNIPE_AH

ITEM = 2589   # (Linen Cloth: a commodity, priced here by hand so the test doesn't hang on the shipped numbers)


def strip(s):
    return re.sub(r"\|c[0-9a-f]{8}|\|r|\|T.*?\|t", "", s or "")


def _at_the_ah(spd=60):   # (a day; at most a tenth of it is bought: 6)
    L, ns = boot("Orc")
    assert not ns.HasCompanion() and ns.SnipeRegionPrices()
    L.execute(f"""local ns = ...; local pi = ns.PriceInfo
      ns.PriceInfo = function(id) if id == {ITEM} then return {{ price = 1000, sale = 1000, spd = {spd} }} end return pi(id) end
      MOCK.money = 100000; MOCK.calls = MOCK.calls or {{}}""", ns)
    L.execute(SNIPE_AH)
    ns.AHTab("snipe")
    return L, ns


def _rows(L):
    """the AH panel's list, a line each"""
    return strip(L.execute("return GoldfangAHFrame.list:GetText()") or "").split("\n")


def test_snipe_without_the_companion_flags_a_listing_well_under_the_regions_sale_price():
    L, ns = _at_the_ah()
    assert not any("needs" in r and "companion" in r for r in _rows(L))   # the tab works, no "needs the companion" page
    ns.AHClick()
    # 1000c sells for 950c after the cut; a region deal is 40% under: up to 678c. Listed at 500c: a candidate
    L.execute(f"""MOCK.full = true; MOCK.browse = {{ {{ itemKey = {{ itemID = {ITEM} }}, minPrice = 500 }} }}
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    rows = _rows(L)
    assert any("1 under their deal price" in r for r in rows), rows
    assert any("40% or more under your region's sale price" in r for r in rows), rows
    ns.AHClick()   # the live search
    L.execute(f"""MOCK.ah[{ITEM}] = {{ {{ unitPrice = 500, quantity = 4 }}, {{ unitPrice = 1000, quantity = 20 }} }}
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', {ITEM})""")
    assert any("Deals found (1 to buy or skip)" in r for r in _rows(L)) and any(" x4 " in r for r in _rows(L)), _rows(L)
    assert L.execute("return GoldfangAHFrame.actionText").startswith("Get a price for")


def test_snipe_without_the_companion_wants_a_wider_margin_and_items_that_sell():
    L, ns = _at_the_ah()
    ns.AHClick()
    # 700c: under the companion's 15% margin (826c) but not the region's 40% (678c)
    L.execute(f"""MOCK.full = true; MOCK.browse = {{ {{ itemKey = {{ itemID = {ITEM} }}, minPrice = 700 }} }}
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    assert any("0 under their deal price" in r for r in _rows(L))
    # hardly sells in the region (2 a day): never a deal, however cheap
    L, ns = _at_the_ah(spd=2)
    ns.AHClick()
    L.execute(f"""MOCK.full = true; MOCK.browse = {{ {{ itemKey = {{ itemID = {ITEM} }}, minPrice = 100 }} }}
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    assert any("0 under their deal price" in r for r in _rows(L))


def test_reputation_lists_only_named_factions_with_something_left_to_give():
    L, ns = boot("Orc")
    _, texts = page(L, ns, "reputation")
    assert texts and not any(t.startswith("Faction ") for t in texts), texts
    assert not any("0 quests left" in t and "repeatable" not in t for t in texts), texts
    assert any(t.startswith("Orgrimmar") for t in texts)


def test_goods_with_no_prices_yet_say_to_scan_not_that_theres_nothing_to_post():
    """("Nothing in your bags to post yet" beside the Gold tab's "3 items, about 1g 62s", 2026-12-24, the play review)"""
    L, ns = _at_the_ah()
    L.execute("""local set = GoldfangAHFrame.rows.Set
      GoldfangAHFrame.rows.Set = function(self, items) MOCK.said = items[1] and items[1].text; return set(self, items) end""")
    said = lambda: strip(L.execute("return MOCK.said"))  # noqa: E731
    ns.AHTab("post")
    assert "Nothing in your bags is on the post list" in said()
    assert L.execute("return GoldfangAHFrame.actionText") == "Nothing left to do here"
    L.eval("function(ns, id) ns.BagsForAH = function() return { { item = id, qty = 20, value = 20000 } }, 20000 end end")(ns, ITEM)
    ns.RefreshAH()
    assert "What's in your bags needs prices first" in said()
    assert L.execute("return GoldfangAHFrame.actionText") == "Click Scan prices first"
