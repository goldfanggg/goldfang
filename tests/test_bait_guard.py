"""Flip and Snipe want a price under the item's usual low, and say how old their prices are and how long an item has been
this cheap (2026-12-21: three weeks of hourly AH data: a price the item was at over a quarter of the week lost money 19-33%
of the time, a rarer one 8-10%)."""
import re

from tests.test_analytics import T0, con  # noqa: F401
from tests.test_opportunities import SNIPE_AH, TIN, _commodity_ah, boot
from wowgold import opportunities as O


def strip(s):
    return re.sub(r"\|c[0-9a-f]{8}|\|r|\|T.*?\|t", "", s or "")


def _snapshots(con, lows):  # noqa: F811
    """hourly snapshots before the fixture's latest (id 100), oldest first"""
    now = T0 + 5 * 86400
    for i, low in enumerate(lows):
        t = now - (len(lows) - i) * 3600
        con.execute("INSERT INTO ah_snapshots VALUES (?, 114, 'commodities', ?, ?, 9, NULL, 1)", (200 + i, t, t))
        con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, min_unit, market_unit) "
                    "VALUES (?, ?, 9, 40, ?, 300)", (200 + i, TIN, low))


def test_a_price_the_item_is_often_at_is_no_flip_and_no_snipe(con):  # noqa: F811
    _commodity_ah(con, [(5, 150), (30, 290)])
    before = O.snipe_prices(con, None, 0.2)[TIN]
    assert O.flips(con, None, 0.2)["list"]          # (no history yet: as before)
    _snapshots(con, ([290, 290, 150] * 20))        # at 1s 50c a third of the time
    assert O.usual_lows(con)[TIN] == 150
    assert O.flips(con, None, 0.2)["list"] == []
    row = O.snipe_prices(con, None, 0.2)[TIN]
    assert row["s"] < before["s"] and (row["s"] * 0.95 - row["d"]) / 1.15 < 150   # 1s 50c isn't a deal any more


def test_a_price_the_item_is_rarely_at_still_counts(con):  # noqa: F811
    _commodity_ah(con, [(5, 150), (30, 290)])
    before = O.snipe_prices(con, None, 0.2)[TIN]
    _snapshots(con, [290] * 55 + [150] * 5)         # (cheap for the last 5 hours, never before)
    assert O.flips(con, None, 0.2)["list"][0]["item"] == TIN
    assert O.snipe_prices(con, None, 0.2)[TIN] == before


def _snipe(L, ns, price=150, owner="false"):
    """one scan of the whole AH with Tin Ore at `price`; the panel's lines"""
    L.execute(SNIPE_AH)
    ns.AHTab("snipe")
    ns.AHClick()
    L.execute(f"""MOCK.full = true; MOCK.browse = {{ {{ itemKey = {{ itemID = 2771 }}, minPrice = {price}, containsOwnerItem = {owner} }} }}
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    return strip(L.execute("return GoldfangAHFrame.list:GetText()"))


def _cheap_since(L, first, last, low=150):
    L.execute(f"""GoldfangDB.snipeCheap = {{ Normal = {{ [2771] = (time() - {first}) .. ':' .. (time() - {last}) .. ':{low}' }} }}""")


def _kept(L):
    return L.execute("return GoldfangDB.snipeCheap and GoldfangDB.snipeCheap.Normal and GoldfangDB.snipeCheap.Normal[2771]")


def _deal(L, ns):
    """the live search after the scan: 8 to buy under the 2s 90c wall"""
    ns.AHClick()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 5 }, { unitPrice = 200, quantity = 3 }, { unitPrice = 290, quantity = 30 } }
      MOCK.shown = {}
      GoldfangAHFrame.rows.Set = function(_, items) MOCK.shown = {}; for i, it in ipairs(items) do MOCK.shown[i] = tostring(it.sub) end end
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    return strip(L.execute("return table.concat(MOCK.shown, '; ')"))


def test_a_deal_says_your_scans_saw_it_this_cheap_hours_ago():
    L, ns, _ = boot()
    _cheap_since(L, 5 * 3600, 1800)
    assert "1 under their deal price" in _snipe(L, ns)     # (still offered)
    text = _deal(L, ns)
    assert "this cheap for 5 h already" in text, text


def test_a_new_low_price_is_remembered_without_a_note():
    L, ns, _ = boot()
    assert "1 under their deal price" in _snipe(L, ns)
    assert re.fullmatch(r"\d+:\d+:150", _kept(L))
    assert "already" not in _deal(L, ns)


def test_a_much_lower_price_starts_the_clock_again():
    L, ns, _ = boot()
    _cheap_since(L, 5 * 3600, 1800, low=240)
    _snipe(L, ns)                                           # (1s 50c, over 30% under the 2s 40c seen)
    assert "already" not in _deal(L, ns)


def test_a_dearer_scan_or_a_day_without_one_starts_the_clock_again():
    L, ns, _ = boot()
    _cheap_since(L, 5 * 3600, 1800)
    _snipe(L, ns, price=290)
    assert _kept(L) is None
    L, ns, _ = boot()
    _cheap_since(L, 40 * 3600, 30 * 3600)
    assert "1 under their deal price" in _snipe(L, ns)


def test_your_own_cheap_listing_doesnt_start_the_clock():
    L, ns, _ = boot()
    _snipe(L, ns, owner="true")
    assert _kept(L) is None


def test_snipe_says_how_old_its_prices_are_and_wants_more_from_old_ones():
    L, ns, _ = boot()
    L.execute("local ns = ...; ns.data.generated = time() - 2 * 3600", ns)
    text = _snipe(L, ns, price=240)      # (a deal is under 2s 47c)
    assert "from the companion's prices, 2h ago" in text and "1 under their deal price" in text, text
    L, ns, _ = boot()
    L.execute("local ns = ...; ns.data.generated = time() - 3 * 86400", ns)
    text = _snipe(L, ns, price=240)
    assert "from 3d ago" in text and "40% or more" in text and "0 under their deal price" in text, text


def test_a_flip_says_how_old_its_price_is():
    L, ns, _ = boot()
    L.execute("local ns = ...; ns.data.plan.flips.at = time() - 40 * 60", ns)
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    ns.AHTab("flip")
    L.execute("""local ns = ...; local rows = GoldfangAHFrame.rows
      rows.Set = function(_, items) MOCK.shown = {}; for i, it in ipairs(items) do MOCK.shown[i] = tostring(it.sub) end end
      ns.AHTab("post"); ns.AHTab("flip")""", ns)
    text = strip(L.execute("return table.concat(MOCK.shown, '; ')"))
    assert "price from 40 min ago" in text, text
