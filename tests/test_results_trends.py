"""Goldfang 0.9.x: did flips pay (purchase log -> results), AH price trends (sell, don't hold, in a slide), the
deposit model (rate + minimum per auction), and buying the cheap listings instead of undercutting them (Post tab)."""
import re
import time

import pandas as pd
import pytest

from wowgold import addon as AD
from wowgold import analytics as A
from wowgold import ingest
from wowgold import opportunities as O
from tests.test_analytics import T0, con  # noqa: F401
from tests.test_ah_panel import open_ah, strip
from tests.test_opportunities import DATA as OPP_DATA, SETUP as OPP_SETUP
from tests.test_addon_lua import load_addon

TIN = 2771


# ============================================================================ deposits

def test_deposit_model_separates_the_rate_from_the_minimum(monkeypatch):
    # 2026-11-13: Tin x28 (25c each) paid 1s 40c = 20%; cheap stacks all paid exactly the 1s minimum
    rows = pd.DataFrame([{"deposit": 140, "rate": 0.2}, {"deposit": 112, "rate": 0.1996}, {"deposit": 100, "rate": 1.8},
                         {"deposit": 100, "rate": 0.67}, {"deposit": 100, "rate": 0.33}])
    monkeypatch.setattr(A, "deposit_calibration", lambda con, addons: rows)
    rate, minimum, source = AD.deposit_model(None, None)
    assert rate == pytest.approx(0.1998) and minimum == 100 and "at least 1s 00c per auction" in source
    monkeypatch.setattr(A, "deposit_calibration", lambda con, addons: pd.DataFrame())
    assert AD.deposit_model(None, None) == (AD.POST_DEPOSIT_RATE, 0, "estimate (20% of vendor price a post)")


def test_deposits_after_the_nov_17_ah_change_replace_the_old_ones(monkeypatch):
    # Forever's Nov 17 maintenance is reported to cut deposits: the old 1s minimum mustn't stay in the deal maths
    old = [{"time": AD.AH_RULES_CHANGED - 86400, "deposit": d, "rate": r} for d, r in ((140, 0.2), (112, 0.2), (100, 1.8), (100, 0.6))]
    new = [{"time": AD.AH_RULES_CHANGED + 3600 * i, "deposit": d, "rate": r} for i, (d, r) in enumerate(((2, 0.002), (3, 0.002), (1, 0.01), (1, 0.02)))]
    monkeypatch.setattr(AD.time, "time", lambda: AD.AH_RULES_CHANGED + 86400)
    monkeypatch.setattr(A, "deposit_calibration", lambda con, addons: pd.DataFrame(old + new[:2]))
    rate, minimum, source = AD.deposit_model(None, None)
    assert minimum == 100 and "re-measure" in source          # 2 new posts aren't enough yet: the old rules, flagged
    monkeypatch.setattr(A, "deposit_calibration", lambda con, addons: pd.DataFrame(old + new))
    rate, minimum, source = AD.deposit_model(None, None)
    assert minimum == 1 and rate == pytest.approx(0.002) and "since the Nov 17 AH change" in source


def test_the_deposit_estimate_has_a_minimum_per_auction():
    L, ns = load_addon(OPP_DATA.replace('deposit = { rate = 0.2, source = "estimate", duration = 2 }',
                                        'deposit = { rate = 0.2, min = 100, source = "measured", duration = 2 }'), setup=OPP_SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.Deposit(2836, 10)[0] == 100     # 10 x 2c = 20c, but an auction costs at least 1s
    assert ns.Deposit(2771, 29)[0] == 145     # 29 x 5c: over the minimum


# ============================================================================ trends

def _snapshots(con, item, prices, start=T0, step=3600):  # noqa: F811
    for i, p in enumerate(prices):
        sid = 500 + i
        con.execute("INSERT OR IGNORE INTO ah_snapshots VALUES (?, 114, 'commodities', ?, ?, 1, NULL, 1)", (sid, start + i * step, start + i * step))
        con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, min_unit, market_unit) VALUES (?, ?, 5, 50, ?, ?)",
                    (sid, item, p, p))


def test_price_trends_compare_the_first_and_last_half_day(con):  # noqa: F811
    _snapshots(con, TIN, [300] * 12 + [280] * 13 + [240] * 12)     # 36 hourly snapshots: 300 -> 240
    tr = O.price_trends(con)
    assert tr[TIN][0] == pytest.approx(-0.2) and tr[TIN][1] == pytest.approx(36)
    _snapshots(con, 2836, [100] * 10, start=T0 + 30 * 3600)          # only 9 h of data: no trend
    assert 2836 not in O.price_trends(con)


def test_a_sliding_price_no_longer_lowers_the_floor():
    assert AD.post_floor(300) == 240                           # 80%: a dip under that usually recovers
    assert AD.post_floor(300, falling=True) == 240             # 2026-11-15 flip: slides have bounced, don't dump into one
    assert AD.post_floor(300, vendor_sell=300, falling=True) == 316   # never under what a vendor pays


def test_trend_in_the_tooltip_and_on_the_post_list():
    data = OPP_DATA.replace("[2836] = {", "[2836] = { td = -0.18, tdh = 49, dip = -0.18,", 1)
    assert data != OPP_DATA
    L, ns = load_addon(data, setup=OPP_SETUP)
    L.execute("MOCK.money = 100000; MOCK.counts[2836] = 10; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.TrendText(2836) == "down 18% in 2 days" and ns.Falling(2836)
    lines = {l[1]: strip(l[2]) for l in ns.TooltipLines(2836).values()}
    # (ten of them are too little to wait for, as the Post tab has it; more, held a day: 2026-12-23)
    assert lines["AH price"] == "down 18% in 2 days: dipped, but what you have is too little to wait for: post it"
    L.execute("MOCK.counts[2836] = 2000")
    lines = {l[1]: strip(l[2]) for l in ns.TooltipLines(2836).values()}
    assert lines["AH price"] == "down 18% in 2 days: dipped, tends to bounce: hold a day"
    L.execute("MOCK.counts[2836] = 10")
    # a stack worth under ns.DIP_HOLD_VALUE (1g) posts: the bounce is a few silver (2026-12-09)
    s = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Holding a day" not in s and "Coarse Stone x10" in s
    # held off the post list for a day, for the bounce; after that it posts
    L.execute("MOCK.counts[2836] = 200")
    s = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Holding a day, dipped" in s and "Coarse Stone x200 (down 18% in 2 days)" in s
    L.execute("MOCK.now = MOCK.now + 25 * 3600")
    s = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Holding a day" not in s and "(AH price down 18% in 2 days, held a day: post it)" in s


# ============================================================================ did flips pay?

def test_flip_results_match_buys_to_later_sales(con, monkeypatch):  # noqa: F811
    now = int(time.time())
    monkeypatch.setattr(O, "_vendor_sell", lambda con, addons: (lambda iid: 25))
    con.executemany("INSERT INTO addon_purchases (character, t, item_id, qty, unit, source) VALUES ('Tarn Ember', ?, ?, ?, ?, ?)",
                    [(now - 5000, TIN, 10, 150, "snipe"), (now - 4000, TIN, 5, 200, "flip"), (now - 3000, 2836, 4, 50, "plan")])
    con.executemany("INSERT INTO addon_outcomes VALUES ('Tarn Ember', ?, ?, ?, ?, ?, ?)",
                    [("k1", now - 6000, TIN, 20, "sold", 9000),        # before the buys: not theirs
                     ("k2", now - 2000, TIN, 12, "sold", 3600 + 100),  # 12 sold, 3s 00c each + the 1s deposit back
                     ("k3", now - 1000, TIN, 3, "expired", None)])     # the rest expired: deposit lost
    r = O.flip_results(con, None, 0.2, 100)
    # 10 @ 1s 50c (snipe) + 2 @ 2s 00c (flip) sold at 3s 00c: +15s + +2s; the expiry loses the 1s minimum deposit
    assert (r["bought"], r["sold"], r["unsold"], r["expired"]) == (15, 12, 3, 1)
    assert r["profit"] == 1500 + 200 - 100
    assert r["by"]["snipe"]["profit"] == 1500 and r["by"]["flip"]["profit"] == 200 - 100 and "plan" not in r["by"]
    assert r["unsold_cost"] == 600


def test_purchases_are_ingested(con, tmp_path):  # noqa: F811
    f = tmp_path / "Goldfang.lua"
    f.write_text("""GoldfangDB = { ["purchases"] = {
      { t = 100, c = "Tarn Ember - R", i = 2771, q = 8, u = 169, s = "snipe" }, { t = 101, c = "Tarn Ember - R", i = 0 } } }""",
                 encoding="utf-8")
    assert ingest.ingest_ledgerwright(con, f)["purchases"] == 1
    assert con.execute("SELECT character, item_id, qty, unit, source FROM addon_purchases").fetchall() == [
        ("Tarn Ember", 2771, 8, 169, "snipe")]


def test_flip_results_in_the_summary_and_details():
    data = OPP_DATA.replace("zones = {", '''flipResults = { days = 14, bought = 15, cost = 2500, sold = 12, revenue = 3600, profit = 1600, unsold = 3,
      unsold_cost = 600, expired = 1, by = { snipe = { profit = 1500, bought = 10, sold = 10 }, flip = { profit = 100, bought = 5, sold = 2 } },
      items = { { item = 2771, bought = 15, sold = 12, profit = 1600 } } },
    zones = {''', 1)
    assert data != OPP_DATA
    L, ns = load_addon(data, setup=OPP_SETUP)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    s = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Your flips and snipes (14 days): +16s 00c (12 of 15 sold, 1 expired; Details)" in s
    d = strip(ns.PlanText("Tarn Ember", 100000))
    assert "Did your flips pay?" in d and "Bought 15 for 25s 00c; sold 12, 1 auction expired (deposit lost). Profit on what sold: +16s 00c" in d
    assert "flip +1s 00c (5 bought) · snipe +15s 00c (10 bought)" in d


def test_every_ah_purchase_is_logged_with_why():
    L, ns, label, calls = open_ah()
    ns.SetPlanBuy(True)   # (the plan's mats, added: 2026-12-14)
    L.execute("local ns = ...; ns.CheckSave(10, { { 290, 50 } }); ns.CheckSave(20, {})", ns)
    ns.AHTab("buy")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 290, 1160)")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    p = list(L.globals().GoldfangDB.purchases.values())
    assert [(x.i, x.q, x.u, x.s) for x in p] == [(10, 4, 290, "plan")]


# ============================================================================ buy the cheap ones instead of undercutting

def test_post_tab_buys_a_few_cheap_listings_instead_of_undercutting_them():
    L, ns, label, calls = open_ah()
    ns.AHClick()
    # 3 Tin at 1s 50c (under your 2s 00c min: you'd hold), then 40 at 2s 80c
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 3 }, { unitPrice = 280, quantity = 40 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    assert label() == "Get a price for Tin Ore x3 (max 1s 50c each, then post at ~2s 79c)"
    ns.AHClick()
    assert calls()[-1] == "quote 2771 3"
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 150, 450)")
    ns.AHClick()
    assert calls()[-1] == "buy 2771 3"
    L.execute("MOCK.counts[2771] = 32; MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    p = list(L.globals().GoldfangDB.purchases.values())
    assert (p[-1].q, p[-1].s) == (3, "reset")
    # then the post: checked again, now with yours and the 3 bought
    assert label() == "Check the AH price for Tin Ore x32"
    ns.AHClick()
    L.execute("MOCK.ah[2771] = { { unitPrice = 280, quantity = 40 } }; MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)")
    assert label() == "Post Tin Ore x32 at 2s 79c each"


def test_a_declined_reset_is_not_offered_again():
    L, ns, label, calls = open_ah()
    ns.AHClick()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 3 }, { unitPrice = 280, quantity = 40 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    ns.AHSkip()                                               # no thanks
    assert label() == "Check the AH price for Tin Ore x29"
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)")
    assert "hold" in strip(L.execute("return GoldfangAHFrame.list:GetText()"))   # back to the plain rule


def test_no_reset_when_the_cheap_listings_are_a_wall():
    L, ns, label, calls = open_ah()
    ns.AHClick()
    # 60 cheap ones: more than you're posting, so undercut (here: hold) as usual
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 60 }, { unitPrice = 280, quantity = 40 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    assert not label().startswith("Get a price")


# ============================================================================ market resets

def test_a_market_reset_cannot_set_the_price(con):  # noqa: F811
    # Waylaid Crate on 2026-11-13: listed at 84s (live and TSM min buyout agree), sells for 17s 70c region-wide
    con.execute("INSERT INTO apphelper_blocks VALUES (2,'AUCTIONDB_REGION_SALE','Forever-US',1,1,1)")
    con.execute("INSERT INTO apphelper_blocks VALUES (3,'AUCTIONDB_REALM_DATA','Normal',1,1,1)")
    con.executemany("INSERT INTO apphelper_values VALUES (?,?,?,?)",
                    [(2, "i:248705", "DBRegionSaleAvg", 1770.0), (2, "i:248705", "DBRegionSoldPerDay", 62.8),
                     (3, "i:248705", "DBMinBuyout", 8400.0), (3, "i:248705", "DBMarket", 2947.0)])
    _snapshots(con, 248705, [8400])                                   # the live AH agrees with the reset
    p = A.current_prices(con).set_index("item_id")
    assert p.at[248705, "price"] == pytest.approx(1.5 * 1770)       # capped at 1.5x what it sells for


def test_flips_and_snipes_count_on_the_sale_price_and_skip_spikes(con, monkeypatch):  # noqa: F811
    from tests.test_opportunities import _commodity_ah, _region
    _commodity_ah(con, [(5, 150), (30, 290)])
    con.execute("UPDATE apphelper_values SET value = 200 WHERE item = ? AND source = 'DBRegionSaleAvg'", (f"i:{TIN}",))
    s = O.snipe_prices(con, None, 0.2)
    assert s[TIN]["s"] == 200                                          # sells for 2s, not the 3s listings
    monkeypatch.setattr(O, "price_trends", lambda con, days=7: {TIN: (0.8, 48.0)})   # up 80%: a reset
    assert TIN not in O.snipe_prices(con, None, 0.2) and O.flips(con, None, 0.2)["list"] == []
    # up 15% in 2 days, flat over the week (2026-11-15: rises have mostly fallen back): not bought to resell either
    monkeypatch.setattr(O, "price_trends", lambda con, days=7: {TIN: (0.15 if days == 2 else 0.0, 48.0)})
    assert TIN not in O.snipe_prices(con, None, 0.2)
    monkeypatch.setattr(O, "price_trends", lambda con, days=7: {TIN: (0.0, 48.0)})
    assert TIN in O.snipe_prices(con, None, 0.2)


def test_bought_to_resell_is_posted_and_an_underwater_buy_sells_at_what_the_ah_pays():
    L, ns, label, calls = open_ah(counts="MOCK.counts[2771] = 0; MOCK.counts[2836] = 0; MOCK.counts[20] = 7")
    # bought 7 Bracers at 50s by Snipe; they sell for ~20s (p), so it's underwater
    L.execute("""ns_now = time()
      GoldfangDB.purchases = { { t = time() - 60, c = 'Tarn Ember - Realm', i = 20, q = 7, u = 5000, s = 'snipe' } }
      GoldfangDB.bought = { [20] = { unit = 5000, t = time() - 60 } }""")
    ns.data["items"][20]["p"] = 2000
    assert ns.Underwater(20) and ns.Floor(20) == 1500                 # the cost floor (53s) is dropped
    ns.AHRebuild()
    assert label() == "Check the AH price for Bracers x7"
    ns.AHClick()
    assert "it normally sells for ~20s 00c" in strip(L.execute("return GoldfangAHFrame.status:GetText()"))


def test_resale_items_come_first_on_the_post_list():
    L, ns, label, calls = open_ah(counts="MOCK.counts[2771] = 29; MOCK.counts[2836] = 10; MOCK.counts[20] = 7")
    L.execute("GoldfangDB.purchases = { { t = time() - 60, c = 'Tarn Ember - Realm', i = 20, q = 7, u = 1500, s = 'snipe' } }")
    ns.AHRebuild()
    assert label() == "Check the AH price for Bracers x7"            # before the plan's Tin and Coarse Stone
    assert "Tin Ore x29" in strip(L.execute("return GoldfangAHFrame.list:GetText()"))


def test_resale_bought_on_another_character_is_posted_where_it_is():
    # 2026-11-14: Tarn sniped Waylaid Crates and mailed them to Bank Ember; Bank Ember's Post tab didn't list them
    L, ns, label, calls = open_ah(counts="MOCK.counts[2771] = 0; MOCK.counts[2836] = 0; MOCK.counts[20] = 8")
    ns.data["items"][20]["ns"] = True                                 # a "Use:" item: the plan never sells it itself
    L.execute("GoldfangDB.purchases = { { t = time() - 3600, c = 'Bank Ember - Realm', i = 20, q = 8, u = 1500, s = 'snipe' } }")
    ns.AHRebuild()
    assert label() == "Check the AH price for Bracers x8"



def test_paying_more_than_it_sells_for_is_underwater_but_a_real_deal_is_not():
    L, ns, label, calls = open_ah()
    ns.data["items"][20]["p"] = 8600                                   # Small Radiant Shard: sells for ~86s
    L.execute("GoldfangDB.bought = { [20] = { unit = 10000, t = time() - 60 } }")   # the old Flip tab paid 1g
    assert ns.Underwater(20) and ns.Floor(20) == 1500                 # posts at what the AH pays, not 1g 06s
    L.execute("GoldfangDB.bought = { [20] = { unit = 7100, t = time() - 60 } }")    # a real deal: 83% of 86s
    assert not ns.Underwater(20) and ns.Floor(20) >= 7100 / 0.95      # protected: never sold at a loss


# ============================================================================ hold flips

def test_hold_flips_price_against_what_it_sells_for_not_the_listings_in_front(con, monkeypatch):  # noqa: F811
    from tests.test_opportunities import _commodity_ah
    # 5 @ 1s 50c, then 30 @ 1s 60c: reselling 1c under 1s 60c leaves no 15% margin, so it's no strict flip; but it
    # sells for 3s over time, and 1s 50c / 1s 60c are 30%+ under that: a hold flip, 10 of them (a tenth of 100/day)
    _commodity_ah(con, [(5, 150), (30, 160)])
    monkeypatch.setattr(O, "price_trends", lambda con: {TIN: (0.02, 48.0)})          # flat
    f = O.flips(con, None, 0.2)
    assert f["list"] == []
    h = f["hold"][0]
    assert (h["item"], h["qty"], h["max"], h["sell"], h["hold"]) == (TIN, 10, 160, 300, True) and h["profit"] > 0
    monkeypatch.setattr(O, "price_trends", lambda con: {TIN: (-0.12, 48.0)})         # sliding: holding sells for less
    assert O.flips(con, None, 0.2)["hold"] == []
    monkeypatch.setattr(O, "price_trends", lambda con: {})                            # no history: no hold flips
    assert O.flips(con, None, 0.2)["hold"] == []


def test_hold_flips_in_the_flip_tab_and_logged_apart():
    from tests.test_opportunities import DATA, SETUP, SNIPE_AH
    data = DATA.replace("spd = 100 } } },", "spd = 100 } }, hold = { { item = 2836, qty = 5, max = 60, cost = 300, sell = 100, "
                        "profit = 120, spd = 60, hold = true } } },", 1)
    assert data != DATA
    L, ns = load_addon(data, setup=OPP_SETUP)
    L.execute("MOCK.money = 100000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # off by default (2026-11-14): the quick flip only
    ns.SummaryText("Tarn Ember", 100000)
    sub = [s.meta.sub for s in ns.summaryModel.steps.values() if s.meta.title == "Flip on the AH"][0]
    assert "to hold" not in sub
    L.execute("SlashCmdList.GOLDFANG('holds')")
    t = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Flip on the AH" in t
    sub = [s.meta.sub for s in ns.summaryModel.steps.values() if s.meta.title == "Flip on the AH"][0]
    assert sub.endswith("(1 to hold)")
    L.execute(SNIPE_AH)
    ns.AHTab("flip")
    calls = lambda: list(L.globals().MOCK.calls.values())
    label = lambda: L.execute("return GoldfangAHFrame.actionText")
    assert label().startswith("Get a price for Tin Ore x5")                          # the strict flip first
    ns.AHSkip()
    assert label() == "Get a price for Coarse Stone x5 (max 60c each, hold to sell ~1s 00c)"
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 58, 290)")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    p = list(L.globals().GoldfangDB.purchases.values())
    assert (p[-1].i, p[-1].s) == (2836, "hold")                                      # "Did your flips pay?" shows it apart


def test_a_rise_says_sell_now_in_the_tooltip_and_on_the_post_list():
    data = OPP_DATA.replace("[2836] = {", "[2836] = { rise = 0.25,", 1)
    L, ns = load_addon(data, setup=OPP_SETUP)
    L.execute("MOCK.money = 100000; MOCK.counts[2836] = 10; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.Risen(2836) and not ns.Falling(2836)
    lines = {l[1]: strip(l[2]) for l in ns.TooltipLines(2836).values()}
    assert lines["AH price"] == "up 25% in 2 days: sell now, rises fall back"
    s = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "(up 25% in 2 days: post it now, rises have mostly fallen back)" in s
