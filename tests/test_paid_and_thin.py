"""What you paid, on an item's tooltip, and a warning on a flip or snipe whose price few sales are behind (2026-12-27)."""
import re

from tests.test_addon_only_snipe import ITEM, _at_the_ah, _rows
from tests.test_advice_review import DATA, _plan_of
from tests.test_bait_guard import boot, strip


def _paid(L, ns, buys, price=160):
    """the tooltip's "You paid" of linen, with these buys [(how many, each, days ago)]"""
    L.execute("local ns = ...; ns.data.items[2592] = { p = %d }; ns.db.bought, ns.db.purchases = {}, {}; ns.LivePrice = function() end" % price, ns)
    for q, u, days in buys:
        L.execute(f"""local ns = ...; ns.RecordBought(2592, {u}, {q}, 'ah')
          ns.db.purchases[#ns.db.purchases].t = time() - {days} * 86400""", ns)
    said = L.eval("function(ns) for _, l in ipairs(ns.TooltipLines(2592) or {}) do if l[1] == 'You paid' then return l[2] end end end")(ns)
    return re.sub(r"\s+", " ", strip(said)) if said else None


def test_a_tooltip_says_what_you_paid_and_what_it_brings_now():
    L, ns, _ = _plan_of(DATA, 20, 900)
    assert _paid(L, ns, []) is None
    got = _paid(L, ns, [(10, 100, 0)])   # (160 less the 5% cut is 152)
    assert "1s 00c each" in got and "+52c after the cut" in got, got
    assert "-48c after the cut" in _paid(L, ns, [(10, 200, 0)])
    got = _paid(L, ns, [(30, 100, 2), (10, 140, 1)])   # (the average of what you bought, not the dearest)
    assert "1s 10c each" in got and "+42c" in got, got


def test_a_buy_of_weeks_ago_isnt_what_you_paid():
    L, ns, _ = _plan_of(DATA, 20, 900)
    assert "1s 00c each" in _paid(L, ns, [(10, 100, 0), (99, 20, 20)])
    L.execute("local ns = ...; ns.db.bought[2592].t = time() - 15 * 86400", ns)
    assert L.eval("function(ns) return ns.PaidLine(2592, 160) end")(ns) is None


def test_a_thin_price_is_one_few_sales_are_behind():
    _, ns, _ = _plan_of(DATA, 20, 900)
    assert ns.ThinPrice(1, False, 20) is None and "about 12 sell a day" in ns.ThinPrice(1, False, 12)
    assert ns.ThinPrice(1, True, 12) is None and "about 6 sell a day" in ns.ThinPrice(1, True, 6)   # (gear nearly all sells slower)
    assert "about 1 sells a day" in ns.ThinPrice(1, False, 1)
    assert ns.ThinPrice(999999, False) is None   # (no figures: nothing said)


def test_a_snipe_of_a_thin_price_says_so_up_to_the_buy():
    for spd, thin in ((12, True), (400, False)):
        L, ns = _at_the_ah(spd=spd)
        L.execute(f"local ns = ...; ns.PriceInfo = function() return {{ price = 10000, sale = 10000, spd = {spd} }} end", ns)   # (1g)
        ns.AHClick()
        L.execute(f"""MOCK.full = true; MOCK.browse = {{ {{ itemKey = {{ itemID = {ITEM} }}, minPrice = 5000 }} }}
          MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
        ns.AHClick()
        L.execute(f"""MOCK.ah[{ITEM}] = {{ {{ unitPrice = 5000, quantity = 1 }}, {{ unitPrice = 10000, quantity = 20 }} }}
          MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', {ITEM})""")
        assert any("Deals found (1" in r for r in _rows(L)), _rows(L)
        for _ in range(2):   # (found, then its live price asked for)
            assert ("Thin price" in strip(L.execute("return GoldfangAHFrame.status:GetText()") or "")) is thin, spd
            ns.AHClick()


def test_a_flip_of_a_thin_price_says_so_on_its_row():
    L, ns, _ = boot()
    L.execute("local ns = ...; ns.data.plan.flips.at = time() - 40 * 60; for i, x in ipairs(ns.data.plan.flips.list) do x.spd = 12 end", ns)
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    L.execute("""local ns = ...; local rows = GoldfangAHFrame.rows
      rows.Set = function(_, items) MOCK.shown = {}; for i, it in ipairs(items) do MOCK.shown[i] = tostring(it.sub) end end
      ns.AHTab("post"); ns.AHTab("flip")""", ns)
    text = strip(L.execute("return table.concat(MOCK.shown, '; ')"))
    assert "Thin price: only about 12 sell a day" in text and "price from 40 min ago" in text, text
