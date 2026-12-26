"""Second review of the gold figures (2026-12-22): a player without Blizzard API keys has no `items` rows, so vendor
prices come from the recipe and quest data too (analytics.vendor_sells); and what goes with it."""
import time

from wowgold import analytics as A
from wowgold import opportunities as O
from wowgold import pricefeed as PF
from wowgold import profplan as P
from wowgold import raidprep as RP
from wowgold import stats as S
from tests.test_analytics import BAR, ORE, T0, addons, con  # noqa: F401
from tests.test_alts_raid_review import POT, _raid_prices

STAFF = 901


def test_a_sold_mails_returned_deposit_comes_off_without_api_item_data(con, addons):  # noqa: F811
    now = int(time.time())
    for t in ("tsm_sales", "tsm_buys", "tsm_expired", "tsm_cancelled", "items"):
        con.execute(f"DELETE FROM {t}")
    # 100 bars at 10c each to a vendor (the recipe data): a 2s deposit comes back with the takings
    con.execute("INSERT INTO addon_outcomes (character,key,t,item_id,qty,result,money) VALUES('X','k',?,?,100,'sold',2100)", (now - 100, BAR))
    con.execute("INSERT INTO addon_outcomes (character,key,t,item_id,qty,result,money) VALUES('X','k2',?,?,100,'expired',NULL)", (now - 50, BAR))
    total = S.ledger(con, addons, {})["total"]
    assert (total["rev"], total["profit"]) == (1900, 1700)


def _staff(con, monkeypatch, spd):
    con.execute("DELETE FROM items")
    con.execute("DELETE FROM ah_item_stats")
    con.execute("DELETE FROM ah_snapshots")
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "FEED", {STAFF: [4_000_000, 3_800_000, 1, 1, spd, None, None]})
    monkeypatch.setattr(A, "FEED_AT", int(time.time()))
    con.execute("INSERT INTO inventory_snapshots(character,observed_at,location,item_id,quantity) VALUES('X',1,'bags',?,1)", (STAFF,))


def test_an_unsold_items_cap_knows_the_vendor_price_from_the_quest_data(con, monkeypatch):  # noqa: F811
    _staff(con, monkeypatch, 0.0)
    assert A.inventory_value(con, mailboxes={})["value"].iloc[0] == A.NO_SALE_MAX
    con.execute("CREATE TABLE IF NOT EXISTS classic_items (item INTEGER PRIMARY KEY, sell INTEGER, quality INTEGER, class INTEGER, bonding INTEGER)")
    con.execute("INSERT OR REPLACE INTO classic_items VALUES (?, 30000, 4, 2, 0)", (STAFF,))
    assert A.inventory_value(con, mailboxes={})["value"].iloc[0] == 30000 * A.NO_SALE_VENDOR_X


def test_a_region_figure_under_half_a_hundredth_isnt_no_sales():
    def house(spd):
        return {"items": {"5": [100, 100, 1, 1, spd, 90, 0.5]}}
    houses = {str(k): house(0.0) for k in range(9)}
    assert PF.region_rows({"houses": houses})[5][0] == 0
    houses["9"] = house(0.02)   # one house in ten saw some go
    assert PF.region_rows({"houses": houses})[5][0] == 0.01


def test_a_newer_count_without_a_bank_keeps_the_inventory_addons_bank(con, monkeypatch):  # noqa: F811
    con.execute("INSERT INTO inventory_snapshots VALUES ('Lira Ember',?,'bank',?,500)", (T0 - 3 * 86400, BAR))
    con.execute("INSERT INTO inventory_snapshots VALUES ('Lira Ember',?,'bags',?,20)", (T0 - 3 * 86400, ORE))
    held = {"at": T0, "bags": {ORE: 3}, "bagsBound": {}}
    monkeypatch.setattr(A, "_goldfang_db", lambda c: {"held": {"Lira Ember - ": held}})

    def rows():
        return sorted((r.location, r.item_id, r.quantity) for r in A.inventory_value(con).itertuples())
    assert rows() == [("bags", ORE, 3), ("bank", BAR, 500)]
    held["bank"] = {}   # opened, and empty
    assert rows() == [("bags", ORE, 3)]


def test_raid_stock_up_has_none_to_buy_where_none_is_listed_and_one_minimum_deposit_a_lot(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {POT: (0.0, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {})

    def pot(prices, **kw):
        return next(x for x in RP.watch(con, None, {}, 0.0, prices=prices, **kw)["list"] if x["item"] == POT)
    none = pot(_raid_prices().assign(listed_qty=float("nan"), buy_price=110.0))
    assert none["verdict"] == "watch" and "qty" not in none
    # a 1s minimum on the one auction of 6, lost 1 time in 9: 190 - 11.1/6 = 188.1 a unit, over 150 by 25%
    got = pot(_raid_prices().assign(listed_qty=1000, buy_price=150.0, price=150), dep_min=100)
    assert (got["verdict"], got["qty"], got["profit"]) == ("buy", 6, 229)
    # one at 149 before a hundred at 150: the lot is still 6 (one alone carried the whole deposit, and it said "watch")
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    for k, (unit, qty) in enumerate(((149, 1), (150, 100))):
        con.execute("INSERT INTO ah_last_listings VALUES (114, 'commodities', ?, ?, ?, ?, 'LONG')", (k + 1, POT, qty, unit))
    got = pot(_raid_prices().assign(buy_price=150.0, price=150), dep_min=100)
    assert (got["verdict"], got["qty"], got["profit"]) == ("buy", 6, 230)


def test_profession_comparison_kept_from_an_older_calculation_is_worked_out_again(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(P, "compare", lambda *a: [{"prof": "new"}])
    con.execute(P.COMPARE_TABLE)
    con.execute("INSERT INTO prof_compare VALUES (114, 'H', 1000000, '[{\"prof\": \"old\"}]')")
    assert P.compare_cached(con, None, 114, "H", now=1_000_100)["rows"] == [{"prof": "new"}]
