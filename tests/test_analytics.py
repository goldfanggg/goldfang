import datetime as dt

import pytest

from wowgold import analytics as A
from wowgold.db import connect

DAY = 86400
T0 = int(dt.datetime(2026, 11, 8, 12, 0).timestamp())
ORE, BAR, BRACERS, THREAD = 2770, 2840, 2853, 2320


@pytest.fixture()
def addons(tmp_path):
    d = tmp_path / "AddOns" / "SkillUpForever" / "Data"
    d.mkdir(parents=True)
    (d / "Recipes.lua").write_text(
        "local _, ns = ...\nns.RecipeData = {\n"
        f"\t[2657] = {{ skillLine = 186, reagents = {{ {{ itemID = {ORE}, quantity = 1 }} }}, output = {{ itemID = {BAR}, quantity = 1 }} }},\n"
        f"\t[2663] = {{ skillLine = 164, reagents = {{ {{ itemID = {BAR}, quantity = 2 }}, {{ itemID = {THREAD}, quantity = 1 }} }}, output = {{ itemID = {BRACERS}, quantity = 1 }} }},\n"
        "}\nns.ItemSellPrices = { [2853] = 40, [2840] = 10 }\n", encoding="utf-8")
    (d / "Thresholds.lua").write_text("local _, ns = ...\nns.Thresholds = { [2657] = { 1, 25, 47, 70 }, [2663] = { 1, 20, 40, 60 } }\n", encoding="utf-8")
    (d / "Trainer.lua").write_text("local _, ns = ...\nns.TrainerFees = { [2657] = { 50, 1 } }\n", encoding="utf-8")
    (d / "Vendor.lua").write_text(f"local _, ns = ...\nns.VendorPrices = {{ [{THREAD}] = 10 }}\n", encoding="utf-8")
    (d / "Sources.lua").write_text(f"local _, ns = ...\nns.GatheredBy = {{ [{ORE}] = 186 }}\n", encoding="utf-8")
    return str(tmp_path / "AddOns")


@pytest.fixture()
def con(tmp_path):
    c = connect(tmp_path / "db.sqlite")
    c.executemany("INSERT INTO items(item_id, name, item_class, item_subclass, status) VALUES (?,?,?,?,200)",
                  [(ORE, "Copper Ore", "Trade Goods", "Metal & Stone"), (BAR, "Copper Bar", "Trade Goods", "Metal & Stone"),
                   (BRACERS, "Copper Bracers", "Armor", "Mail")])
    # 4 days x 2 snapshots: ore decays 100 -> 70, bar flat 300, bracers 1000
    sid = 0
    for day in range(4):
        for half in range(2):
            sid += 1
            ts = T0 + day * DAY + half * 3600
            c.execute("INSERT INTO ah_snapshots VALUES (?,?,?,?,?,?,?,?)", (sid, 114, "items", ts, ts, 3, None, 1))
            ore = 100 * (0.9 ** day)
            sold_ore = 50 if day == 3 else 10
            for iid, p, sold in ((ORE, ore, sold_ore), (BAR, 300, 5), (BRACERS, 1000, 1)):
                c.execute("INSERT INTO ah_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (sid, iid, 5, 50, p, p, p, p, 1, sold, sold, sold * p))
    # TSM: buy 10 bars at 250, sell 4 at 320 net; sell 2 bracers; 3 bracers expired
    c.execute("INSERT INTO tsm_buys VALUES ('Normal','i:2840',10,10,250,'Bob','Tarn Ember',?, 'Auction',0,1)", (T0,))
    c.execute("INSERT INTO tsm_sales VALUES ('Normal','i:2840',4,4,320,'Ann','Tarn Ember',?, 'Auction',0,1)", (T0 + DAY,))
    c.execute("INSERT INTO tsm_sales VALUES ('Normal','i:2853',1,2,950,'Cid','Tarn Ember',?, 'Auction',0,1)", (T0 + 2 * DAY,))
    c.execute("INSERT INTO tsm_expired VALUES ('Normal','i:2853',1,3,'Tarn Ember',?,0,1)", (T0 + DAY,))
    c.execute("INSERT INTO auctionator_posts VALUES (?,?,?,?)", (BRACERS, T0 + 2 * DAY - 7200, 1000, 1))
    c.commit()
    return c


def test_money():
    assert A.money(12345) == "1g 23s 45c" and A.money(250) == "2s 50c" and A.money(-7) == "-7c" and A.money(None) == "—"


def test_current_prices_prefers_api(con):
    p = A.current_prices(con).set_index("item_id")
    assert p.at[BAR, "price"] == 300 and p.at[BAR, "price_source"] == "api+tsm"
    assert p.at[ORE, "price"] == pytest.approx(72.9)


def test_trends_flags_decay_and_spike(con):
    t = A.trends(con).set_index("item_id")
    assert t.at[ORE, "decaying"] and t.at[ORE, "daily_trend"] == pytest.approx(-0.1, abs=1e-6)
    assert t.at[ORE, "demand_spike"]           # 100 sold today vs 20/day baseline
    assert not t.at[BAR, "decaying"]


def test_crafting_margins(con, addons):
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 105, "max": 150, "spells": {2663}}, "Mining": {"rank": 118, "max": 150, "spells": set()}}}
    m = A.crafting_margins(con, addons, chars).set_index("spell")
    assert m.at[2663, "cost"] == 2 * 300 + 10                    # vendor thread at vendor price
    assert m.at[2663, "profit"] == pytest.approx(1000 * 0.95 - 40 * 0.2 - 610)   # (one lost deposit: no sale rate known)
    assert m.at[2663, "learned_by"] == "Tarn Ember"
    assert m.at[2657, "learnable_by"] == "Tarn Ember"              # trainer recipe, req 1, Mining 118
    assert m.at[2657, "learn_from"].startswith("trainer")
    assert m.at[2663, "learn_from"] == "unknown"                  # placeholder orange 1 and no trainer/scroll row


def test_newly_profitable(con, addons):
    import pandas as pd
    h = pd.DataFrame({"spell": [1, 1, 1, 2, 2], "day": [1, 2, 3, 1, 2], "profit": [-5, -1, 3, 4, 5]})
    assert A.newly_profitable(h) == {1}
    hist = A.crafting_margin_history(con, addons)
    assert set(hist["spell"]) == {2657, 2663}


def test_realized_profit_fifo_and_craft(con, addons):
    r = A.realized_profit(con, addons, crafted_items={BRACERS}).set_index("item_id")
    assert r.at[BAR, "cost"] == 4 * 250 and r.at[BAR, "basis"] == "bought"
    assert r.at[BAR, "profit"] == 4 * 320 - 1000
    assert r.at[BRACERS, "basis"] == "crafted" and r.at[BRACERS, "cost"] == 2 * 610
    assert r.at[BRACERS, "est_lost_deposits_item"] == pytest.approx(3 * 40 * A.DEPOSIT_RATE)


def test_sell_through_and_days_to_sell(con):
    s = A.sell_through(con)
    s = s[s["source"] == "TSM"].set_index("item_id")
    assert s.at[BRACERS, "sell_through"] == pytest.approx(2 / 5)
    assert s.at[BRACERS, "expire_rate"] == pytest.approx(3 / 5)
    d = A.days_to_sell(con)
    assert d.iloc[0]["hours_to_sell"] == pytest.approx(2.0)


def test_group_audit(con):
    g = A.group_audit(con, {BAR: "P`Stackable`Crafted`Mining", BRACERS: "P`Non-Stackable`Crafted`Blacksmithing",
                            ORE: "P`Stackable`Non-Crafted`Trade Goods"}, depth=3).set_index("group")
    assert g.at["Stackable`Crafted`Mining", "verdict"] == "earning"
    assert g.at["Stackable`Non-Crafted`Trade Goods", "units_sold"] == 0


def test_empty_db_is_safe(tmp_path, addons):
    c = connect(tmp_path / "empty.sqlite")
    assert A.trends(c).empty and A.realized_profit(c).empty and A.sell_through(c).empty
    assert A.inventory_value(c).empty and A.gold_history(c).empty and A.days_to_sell(c).empty
    assert A.crafting_margin_history(c, addons).empty
    assert A.time_patterns(c) == {"hours_of_data": 0}


def test_price_resists_troll_listings(con):
    # item with only two region values: a troll market average and a sane sale average -> take the lower
    con.execute("INSERT INTO apphelper_blocks VALUES (1,'AUCTIONDB_REGION_STAT','Forever-US',1,1,1)")
    con.execute("INSERT INTO apphelper_blocks VALUES (2,'AUCTIONDB_REGION_SALE','Forever-US',1,1,1)")
    con.executemany("INSERT INTO apphelper_values VALUES (?,?,?,?)",
                    [(1, "i:833", "DBRegionMarketAvg", 1.2e10), (2, "i:833", "DBRegionSaleAvg", 209000.0),
                     (2, "i:833", "DBRegionSoldPerDay", 0.25)])
    p = A.current_prices(con).set_index("item_id")
    assert p.at[833, "price"] == 209000.0
    assert p.at[833, "thin_market"]


def test_addon_sessions_gathering_and_deposit_calibration(con, addons):
    con.execute("INSERT INTO addon_sessions (character, start, stop, start_money, stop_money, unclean, level, zone) VALUES ('Tarn Ember', ?, ?, 1000, 31000, 0, 26, 'The Barrens')", (T0, T0 + 3600))
    con.executemany("INSERT INTO addon_gathered VALUES ('Tarn Ember', ?, ?, ?, 'The Barrens')",
                    [(T0 + 60, ORE, 10), (T0 + 120, ORE, 20), (T0 + 7200, ORE, 99)])   # last one outside the session
    con.execute("INSERT INTO addon_deposits VALUES ('Tarn Ember', ?, 4242, 12)", (T0 + 500,))
    con.execute("INSERT INTO tsm_post_hints VALUES ('Tarn Ember', 'i:2853', 2, 2000, ?)", (T0 + 503,))
    s = A.sessions(con)
    assert s.iloc[0]["gold_per_hour"] == 30000
    g = A.gathering_sessions(con)
    assert g.iloc[0]["items_gathered"] == 30 and g.iloc[0]["top_item"] == "Copper Ore"
    assert g.iloc[0]["value_per_hour"] == pytest.approx(30 * 72.9)
    c = A.deposit_calibration(con, addons)
    assert c.iloc[0]["item_id"] == BRACERS and c.iloc[0]["rate"] == pytest.approx(12 / (40 * 2))


def test_oversupplied_when_listings_outlast_two_weeks_of_sales(con):
    con.execute("INSERT INTO ah_snapshots VALUES (100, 114, 'commodities', ?, ?, 2, NULL, 1)", (T0 + 10 * DAY,) * 2)
    con.execute("INSERT INTO ah_item_stats VALUES (100, ?, 2, 600, 50, 60, 100, 60, NULL, NULL, NULL, NULL)", (ORE,))
    con.execute("INSERT INTO apphelper_blocks VALUES (77,'AUCTIONDB_REGION_SALE','Forever-US',1,1,1)")
    con.execute("INSERT INTO apphelper_values VALUES (77, ?, 'DBRegionSoldPerDay', 20.0)", (f"i:{ORE}",))
    p = A.current_prices(con).set_index("item_id")
    assert p.loc[ORE, "listed_qty"] == 600 and p.loc[ORE, "days_of_supply"] == pytest.approx(30)   # 600 listed / 20 a day
    assert bool(p.loc[ORE, "oversupplied"]) and not bool(p.loc[BAR, "oversupplied"])


def test_price_is_what_is_listed_now_and_what_sells_not_listing_averages(con):
    # Runecloth on 2026-11-13: listing averages 18s 82c / 18s 56c, but it sells for 8s 50c and is listed at 7s 40c
    con.execute("INSERT INTO apphelper_blocks VALUES (1,'AUCTIONDB_REGION_STAT','Forever-US',1,1,1)")
    con.execute("INSERT INTO apphelper_blocks VALUES (2,'AUCTIONDB_REGION_SALE','Forever-US',1,1,1)")
    con.execute("INSERT INTO apphelper_blocks VALUES (3,'AUCTIONDB_REALM_DATA','Normal',1,1,1)")
    con.executemany("INSERT INTO apphelper_values VALUES (?,?,?,?)",
                    [(1, "i:14047", "DBRegionMarketAvg", 1856.0), (2, "i:14047", "DBRegionSaleAvg", 850.0),
                     (2, "i:14047", "DBRegionSoldPerDay", 2458.0), (3, "i:14047", "DBMarket", 1882.0),
                     (3, "i:14047", "DBMinBuyout", 740.0)])
    p = A.current_prices(con).set_index("item_id")
    assert p.at[14047, "price"] == 740.0     # two sources (min buyout, sale avg): the lower; listing averages ignored


def test_mats_are_costed_at_what_buying_them_costs_today_not_their_reset_capped_value(con, addons):
    # 2026-12-20, the owner: Copper Bar valued at 2s 55c (1.5 x its sale price) with 3s 45c the cheapest on the AH, so the
    # Buy tab's max skipped every mat of crafts the plan said paid ("yes switch the plan to today's AH prices").
    # A bar listed at 400 today: bought at 400, whatever its value
    con.execute("UPDATE ah_item_stats SET market_unit = 400, min_unit = 400 WHERE item_id = ?", (BAR,))
    con.commit()
    p = A.current_prices(con).set_index("item_id")
    assert p.at[BAR, "buy_price"] == 400 and p.at[BAR, "buy_price"] >= p.at[BAR, "price"]
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 105, "max": 150, "spells": {2663}}}}
    m = A.crafting_margins(con, addons, chars).set_index("spell")
    assert m.at[2663, "cost"] == 2 * 400 + 10


def test_a_sold_mails_returned_deposit_is_not_revenue(con):
    con.execute("UPDATE items SET sell_price=1000 WHERE item_id=?", (BAR,))
    t = T0 + 10 * DAY   # after TSM's last record
    con.execute("DELETE FROM tsm_buys")
    con.execute("INSERT INTO addon_purchases (character, t, item_id, qty, unit, source) VALUES ('X', ?, ?, 1, 1000, 'flip')", (t, BAR))
    # sold for 1,000c: the mail holds 950 after the cut and the 200c deposit (20% of vendor) coming back
    con.execute("INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES ('X', 'k', ?, ?, 1, 'sold', 1150)",
                (t + 60, BAR))
    r = A.realized_profit(con)
    last = r[r["time"] == t + 60].iloc[0]
    assert last["revenue_net"] == 950


def test_an_item_nothing_sells_of_is_not_worth_its_asking_price(con):
    con.execute("INSERT INTO apphelper_blocks VALUES (1,'AUCTIONDB_REGION_SALE','Forever-US',1,1,1)")
    for iid, ask in ((901, 999_990_000), (902, 20_000)):
        con.execute("INSERT INTO items(item_id, name, sell_price, status) VALUES (?, 'x', 10, 200)", (iid,))
        con.executemany("INSERT INTO apphelper_values VALUES (1,?,?,?)",
                        [(f"i:{iid}", "DBRegionSaleAvg", ask), (f"i:{iid}", "DBRegionSoldPerDay", 0)])
        con.execute("INSERT INTO inventory_snapshots(character, observed_at, location, item_id, quantity) VALUES ('X', 1, 'bags', ?, 5)", (iid,))
    v = A.inventory_value(con, mailboxes={}).set_index("item_id")["value"]
    assert v[901] == 5 * A.NO_SALE_MAX     # 99,999g asked, none sold: 10g each
    assert v[902] == 5 * 20_000            # a plausible asking price stays


def test_a_save_file_is_read_once_a_run_and_again_when_it_changes(tmp_path, monkeypatch):
    # 2026-12-22: one update read the same megabyte 30 times, a third of its time
    from wowgold import luasv
    p, reads, real = tmp_path / "Goldfang.lua", [], luasv.load_savedvariables
    p.write_text("GoldfangDB = { a = 1 }", encoding="utf-8")
    monkeypatch.setattr(luasv, "load_savedvariables", lambda f: reads.append(1) or real(f))
    with A.run_cache():
        assert A.saved_file(p) is A.saved_file(p) and len(reads) == 1
        p.write_text("GoldfangDB = { a = 23 }", encoding="utf-8")
        assert A.saved_file(p)["GoldfangDB"] == {"a": 23} and len(reads) == 2
    A.saved_file(p), A.saved_file(p)      # (outside a run nothing is kept)
    assert len(reads) == 4
