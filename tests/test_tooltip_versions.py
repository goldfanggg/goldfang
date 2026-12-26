"""Each version's price on item tooltips (2026-12-19, the owner on two tooltips: "why doesnt the tool tip ref the item,
different versions are worth different prices"): an item with random suffixes priced per version (the item link's bonus
ids, the same ids as the auction data's), and the item's price said to be for all versions when one has too few sales."""
import pandas as pd
import pytest

from wowgold import addon as W
from tests.test_opportunities import strip
from tests.test_tooltip_history import loaded

lupa = pytest.importorskip("lupa.lua51")

GIRDLE = 15120   # (a random-suffix belt; fictional prices)
PRICES = pd.DataFrame([{"item_id": GIRDLE, "price": 5000.0, "DBMarket": 5200.0, "DBRegionSaleAvg": 5100.0,
                        "DBRegionSoldPerDay": 3.0, "listed_qty": 12.0, "api_min": 4600.0}])
VARS = {GIRDLE: {"12735": 11000, "12747": 4600, "3524,12729": 7000}}
EAGLE = "|cff1eff00|Hitem:15120::::::::17:1491:::1:12735::::::|h[Robust Girdle of the Eagle]|h|r"
BEAR = "|cff1eff00|Hitem:15120::::::::17:1491:::1:12729::::::|h[Robust Girdle of the Bear]|h|r"
TWO = "|cff1eff00|Hitem:15120::::::::17:1491::1:2:12729:3524:1:28:5244:::::|h[Robust Girdle]|h|r"


def lines_of(ns, item, link=None):
    return [(strip(a), strip(b)) for a, b in ((l[1], l[2]) for l in (ns.TooltipLines(item, link) or {}).values())]


def test_the_version_comes_from_the_links_bonus_ids():
    L, ns = loaded(W.render_prices_lua(PRICES, {}, at=1794700000, vars_=VARS))
    assert ns.VariantKey(EAGLE) == "12735"
    assert ns.VariantKey(TWO) == "3524,12729"                             # (sorted; the modifiers after them ignored)
    assert ns.VariantKey("|Hitem:2589::::::::12:1491:::::::::|h[Linen Cloth]|h") is None
    assert ns.VariantKey(None) is None


def test_a_priced_version_shows_its_own_price_beside_all_versions():
    L, ns = loaded(W.render_prices_lua(PRICES, {}, at=1794700000, vars_=VARS))
    first = lines_of(ns, GIRDLE, EAGLE)[0]
    assert first == ("This version", "1g 10s 00c  (all versions 50s 00c)")
    assert lines_of(ns, GIRDLE, TWO)[0] == ("This version", "70s 00c  (all versions 50s 00c)")


def test_a_version_with_too_few_sales_says_the_price_is_for_all_versions():
    L, ns = loaded(W.render_prices_lua(PRICES, {}, at=1794700000, vars_=VARS))
    assert lines_of(ns, GIRDLE, BEAR)[0] == ("This version", "too few sold to price: the price is for all versions")
    # (no link, or an item without versions: no such line)
    assert all(a != "This version" for a, _ in lines_of(ns, GIRDLE))


def test_prices_lua_without_versions_still_loads():
    L, ns = loaded(W.render_prices_lua(PRICES, {}, at=1794700000))
    assert all(a != "This version" for a, _ in lines_of(ns, GIRDLE, EAGLE))


def test_every_version_reads_back_from_the_packed_form():
    """2026-12-22, the memory pass: versions two characters each, those within 5% sharing a price"""
    vs = {GIRDLE: {str(12718 + k): 5000 + 37 * k * k for k in range(42)} | {"3524,12729": 7012, "13181": 998, "99999": 1234567},
          20: {"12000": 5, "15843": 235260}, 21: {"12718": 100}}
    L, ns = loaded(W.render_prices_lua(PRICES, {}, at=1794700000, vars_=vs))
    L.execute("local ns = ...; ns.VariantKey = function(k) return k end", ns)
    for item in (GIRDLE, 20):
        for k, m in vs[item].items():
            assert abs(ns.VariantPrice(item, k) - m) <= m * 0.056, (item, k)
    assert ns.VariantPrice(GIRDLE, "3524,12729") == 7012 and ns.VariantPrice(GIRDLE, "99999") == 1234567   # (written in full)
    assert ns.VariantPrice(GIRDLE, "12799") == (None, True) and ns.VariantPrice(21, "12718") is None      # (one version: no row)
    L.execute("local ns = ...; ns.priceVars = { [20] = '12735=4000;12747=1000' }", ns)                   # (an older companion's)
    assert ns.VariantPrice(20, "12747") == 1000


def test_a_price_in_three_figures():
    assert [W.var_price(x) for x in (48123, 6500, 998, 1000, 99960, 5, 235260)] == ["481b", "65b", "998", "1c", "1e", "5", "235c"]
    assert W.var_key("999") is None and W.var_key("1,2") is None and len(W.var_key("12718")) == 2
