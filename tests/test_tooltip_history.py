"""Price history on item tooltips (2026-11-30, the owner: "so a player can tell whether today's price is a good one
before buying or posting"): the 7-day low and high on your AH, carried in Prices.lua as whole percents of the price
(only with 3+ days of history), and a line "7 days: low 22s · high 31s · rising"."""
import pandas as pd
import pytest

from wowgold import addon as W
from wowgold import analytics as A
from wowgold import opportunities as O
from wowgold import pricefeed as PF
from wowgold.db import connect
from tests.test_addon_lua import load_addon
from tests.test_opportunities import strip
from tests.test_pricefeed_history import PRICES as HOURLY, _hourly

lupa = pytest.importorskip("lupa.lua51")

PRICES = pd.DataFrame([
    {"item_id": 2772, "price": 2600.0, "DBMarket": 2700.0, "DBRegionSaleAvg": 2500.0, "DBRegionSoldPerDay": 40.0,
     "listed_qty": 300.0, "api_min": 2550.0},
    {"item_id": 2589, "price": 50.0, "DBMarket": 52.0, "DBRegionSaleAvg": 50.0, "DBRegionSoldPerDay": 900.0,
     "listed_qty": 2000.0, "api_min": 49.0},
    {"item_id": 3860, "price": 12000.0, "DBMarket": 12500.0, "DBRegionSaleAvg": 11800.0, "DBRegionSoldPerDay": 6.0,
     "listed_qty": 20.0, "api_min": 11900.0},
    {"item_id": 4306, "price": 900.0, "DBMarket": 950.0, "DBRegionSaleAvg": 880.0, "DBRegionSoldPerDay": 30.0,
     "listed_qty": 80.0, "api_min": 890.0},          # too little history: no low and high
])
TRENDS = {2772: (-0.12, 168), 2589: (0.01, 168), 3860: (0.2, 168)}
LOHI = {2772: (2200, 3100), 2589: (45, 56), 3860: (9000, 12500)}


def lines_of(ns, item):
    return [(strip(a), strip(b)) for a, b in ((l[1], l[2]) for l in (ns.TooltipLines(item) or {}).values())]


def loaded(text):
    L, ns = load_addon(None, guide=False)
    L.eval("loadstring")(text, "@Prices.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    return L, ns


def test_prices_lua_carries_the_low_and_high_as_percents_of_the_price():
    text = W.render_prices_lua(PRICES, TRENDS, at=1794700000, lohi=LOHI)
    assert "2772=2600,2700,2500,40,300,2550,-0.12,,85,119" in text      # 22s and 31s at 26s; no expires flag
    assert "2589=50,52,50,900,2000,49,,,90,112" in text                 # a 1% trend isn't written: steady
    assert "4306=900,950,880,30,80,890\\n" in text                       # no history: the string ends as before


def test_the_history_line_rising_falling_and_steady():
    L, ns = loaded(W.render_prices_lua(PRICES, TRENDS, lohi=LOHI))
    pi = ns.PriceInfo(2772)
    assert (pi.low, pi.high, pi.trend) == (2210, 3094, -0.12)            # back to copper, to the percent
    assert ("7 days", "low 22s · high 31s · falling -12%") in lines_of(ns, 2772)
    assert ("7 days", "low 45c · high 56c · steady") in lines_of(ns, 2589)
    assert ("7 days", "low 90s · high 1g 25s · rising +20%") in lines_of(ns, 3860)
    # the history line says the week's trend: no separate "AH price" line on it
    assert not [l for l in lines_of(ns, 2772) if l[0] == "AH price"]
    assert tuple(ns.PriceHistory(3860))[2] == "rising" and tuple(ns.PriceHistory(2589))[2] == "steady"


def test_too_little_history_means_no_line():
    L, ns = loaded(W.render_prices_lua(PRICES, TRENDS, lohi=LOHI))
    assert ns.PriceHistory(4306) is None and ns.HistoryLine(4306) is None
    assert not [l for l in lines_of(ns, 4306) if l[0] == "7 days"]
    assert lines_of(ns, 4306)[0][0] == "Market"


def test_old_format_price_strings_still_parse():
    """a Prices.lua from before (eight fields, or fewer): no low or high, the rest as it was"""
    L, ns = load_addon(None, guide=False)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    L.eval("function(ns) ns.prices = { [2772] = '2600,2700,2500,40,300,2550,-0.12', [2589] = '50,,50,0.4', "
           "[7] = '311,330,244,1760.4,900,290,,1' } end")(ns)
    pi = ns.PriceInfo(2772)
    assert (pi.price, pi.min, pi.trend, pi.low, pi.high, pi.lop) == (2600, 2550, -0.12, None, None, None)
    assert ns.PriceInfo(7).xp == 1 and ns.PriceInfo(7).low is None
    assert ns.HistoryLine(2772) is None and ns.HistoryLine(2589) is None
    assert ("AH price", "-12% this week") in lines_of(ns, 2772)          # the old trend line, as before
    assert not [l for l in lines_of(ns, 2772) if l[0] == "7 days"]


def test_plan_items_get_the_line_too():
    L, ns = loaded(W.render_prices_lua(PRICES, TRENDS, lohi=LOHI))
    L.eval("function(ns) ns.data = { items = { [2772] = { p = 2600, s = 40 } } } end")(ns)
    got = lines_of(ns, 2772)
    assert got[0][0] == "Market" and ("7 days", "low 22s · high 31s · falling -12%") in got


def test_the_low_and_high_need_three_days_of_your_snapshots(tmp_path, monkeypatch):
    con = connect(tmp_path / "h.sqlite")
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    monkeypatch.setattr(A, "FEED_HIST", {})
    _hourly(con, 114, HOURLY, hours=60)                                   # two and a half days: too little
    assert O.price_lohi(con) == {}
    con2 = connect(tmp_path / "h2.sqlite")
    _hourly(con2, 114, HOURLY)                                            # a week
    got = O.price_lohi(con2)
    assert got[13444] == (10000 - 168 * 20, 10000) and got[13457] == (3000, 3000 + 168 * 15) and got[2589] == (50, 53)
    # the same low and high the price feed sends for the house (pricefeed.house_hist's lo7, hi7)
    hist = PF.house_hist(con2, 114)
    lo, hi = PF.HIST_FIELDS.index("lo7"), PF.HIST_FIELDS.index("hi7")
    assert all(got[i] == (hist[i][lo], hist[i][hi]) for i in got)


def test_a_house_priced_from_the_feed_uses_its_history_once_it_spans_three_days(tmp_path, monkeypatch):
    con = connect(tmp_path / "none.sqlite")                               # no snapshots of yours
    monkeypatch.setattr(A, "HOUSE_ID", 113)
    monkeypatch.setattr(A, "FEED_HIST", {13444: {"lo7": 400, "hi7": 2000, "hrs7": 64},     # not yet three days
                                         13457: {"lo7": 900, "hi7": 1100, "hrs7": 160},
                                         2589: {"lo7": None, "hi7": None, "hrs7": 160}})
    assert O.price_lohi(con) == {13457: (900, 1100)}
    monkeypatch.setattr(A, "FEED_HIST", {})
    assert O.price_lohi(con) == {}
