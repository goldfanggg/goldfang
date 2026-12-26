"""Forever's own facts in place of Classic's (2026-12-23, the owner: "a lot of our data was based on classic, is there anyway
we can get the same kind of data but pulled from forever?"): quests, what mobs drop, and what vendors have."""
import json
import sqlite3

import pytest

from tests.test_analytics import addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import RECIPE, _region, _vendor_data, boot
from wowgold import analytics as A
from wowgold import classicdb as C
from wowgold import opportunities as O
from wowgold import vendorcheck as V


@pytest.fixture
def db():
    c = sqlite3.connect(":memory:")
    c.executescript(C.SCHEMA)
    return c


def test_forevers_quest_facts_go_over_classics(db):
    db.executemany("INSERT INTO classic_quests (quest, title, level, min, races, zone, money, xp, choice, fixed, kills, items) "
                   "VALUES (?,?,?,?,?,?,?,?,'[]','[]',?,?)",
                   [(541, "Battle of Hillsbrad", 30, 19, 178, 267, 2500, 2450, "[[2344, 8]]", "[]"),
                    (822, "Chen's Empty Keg", 24, 11, 0, 17, 0, 975, "[]", "[[4898, 5]]"),
                    (9, "Untouched", 10, 8, 0, 17, 100, 800, "[]", "[]")])
    rows = {541: (30, 19, 2500, 2450, [], [], [[2344, 10]], []), 822: (24, 11, 50, 970, [[1, 1]], [], [], []),
            94974: (41, 38, 5500, 3300, [], [[267089, 1]], [], [[3575, 12]])}
    assert C.forever_quests(db, rows) == 3
    q = lambda i, what: db.execute(f"SELECT {what} FROM classic_quests WHERE quest=?", (i,)).fetchone()
    assert json.loads(q(541, "kills")[0]) == [[2344, 10]] and q(541, "races, zone, title") == (178, 267, "Battle of Hillsbrad")
    # its XP table is rounded (970 for one that pays 975): Classic's stays when it's that close; what it asks for stays
    # where the reading says nothing of it
    assert q(822, "money, xp") == (50, 975) and json.loads(q(822, "items")[0]) == [[4898, 5]] and json.loads(q(822, "choice")[0]) == [[1, 1]]
    # Forever's own quest: what it pays, in no zone's list
    assert q(94974, "level, money, xp, zone") == (41, 5500, 3300, 0) and q(9, "money, xp") == (100, 800)
    assert C.forever_quests(db, rows) == 0                                    # (once a reading)


def test_classics_drops_count_for_what_forevers_mobs_give_of_them(db):
    db.executemany("INSERT INTO classic_drops VALUES (100, ?, ?)", [(2589, 0.4), (50, 0.4), (51, 0.4), (52, 0.4), (53, 0.4)])
    db.executemany("INSERT INTO classic_item_facts (item, name, quality, class) VALUES (?,?,?,?)",
                   [(2589, "Linen Cloth", 1, 7), (50, "Chipped Claw", 0, 15), (51, "Ring of the Moon", 2, 4), (52, "A Head", 1, 12)])
    r = C.rates(db, 100)
    assert r[2589] == pytest.approx(0.4 * C.FOREVER_CLOTH) and r[50] == r[53] == pytest.approx(0.4 * C.FOREVER_COMMON)
    assert r[51] == pytest.approx(0.4 * C.FOREVER_GREEN) and r[52] == pytest.approx(0.4)      # (a quest's item: not touched)
    from wowgold import questdb as QD
    assert QD._drop_rates(db)[0][50][100] == pytest.approx(r[50])                              # (the tooltip says the same)


def test_real_kills_take_the_guess_place(db, monkeypatch):
    from wowgold import share
    db.execute("INSERT INTO classic_drops VALUES (100, 50, 0.4)")
    monkeypatch.setattr(share, "CURRENT", {"drops": {"100": {"corpses": 180, "items": {"50": 0.5}}}})
    assert C.rates(db, 100)[50] == pytest.approx((0.5 * 180 + 0.4 * C.FOREVER_COMMON * 20) / 200)


def test_a_vendors_list_is_written_down_and_read_back():
    L, ns, _ = boot()
    L.execute("""MOCK.merchant = { { id = 13287, price = 2250, stack = 1, available = 1 }, { id = 2880, price = 500, stack = 5, available = -1 } }
      UnitGUID = function() return 'Creature-0-1-0-1-4610-0000AB' end
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    t, rec = int(L.eval("time()")), lambda: L.globals().GoldfangDB.vendorStock[4610]
    assert rec() == f"{t}:1;13287=1,2880"
    # sold out now: it has had one. The class filter on: not its whole list
    L.execute("""MOCK.merchant[1].available = 0; GetMerchantFilter = function() return 2 end
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 5); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    assert rec() == f"{t}:0;13287=1,2880"
    got = V.stock({4610: rec(), 1: "nonsense", 2: f"{t - 90 * 86400}:1;5"}, now=t)
    assert got == {4610: {"t": t, "all": False, "items": {13287: 1, 2880: None}}}
    # two months on it's let go
    L.execute("local ns = ...; ns.PruneVendorStock(GoldfangDB, time() + 61 * 86400)", ns)
    assert rec() is None


def test_limited_stock_goes_by_what_vendors_really_have():
    seen = {10: {"t": 1, "all": True, "items": {5: 2, 6: None}}, 11: {"t": 1, "all": False, "items": {7: 0}}}
    got = V.limited({"5": {"12": 1}, "6": {"10": 1, "12": 1}, "7": {"10": 1}, "8": {"11": 1}}, seen)
    # 5 had by one more; 6 without end at 10; 7 not on 10's whole list, and sold out at 11; 8 not seen at 11, whose list wasn't whole
    assert got == {5: {12: 1, 10: 2}, 6: {12: 1}, 7: {11: 1}, 8: {11: 1}}


def test_a_vendor_who_hasnt_it_on_forever_is_no_flip(con, addons, monkeypatch):  # noqa: F811
    _vendor_data(addons, monkeypatch)
    con.execute("INSERT INTO items(item_id, name, purchase_price, sell_price, status) VALUES (?, 'Pattern', 2500, 625, 200)", (RECIPE,))
    _region(con, RECIPE, DBMarket=50000, DBRegionMarketAvg=50000, DBRegionSaleAvg=50000, DBRegionSoldPerDay=1.6, DBRegionSaleRate=0.6)
    assert O.vendor_flips(con, addons, 0.2, faction="H")
    monkeypatch.setattr(A, "VENDOR_STOCK", {5002: {"t": 1, "all": True, "items": {2880: None}}})
    assert O.vendor_flips(con, addons, 0.2, faction="H") == []
    monkeypatch.setattr(A, "VENDOR_STOCK", {5002: {"t": 1, "all": True, "items": {RECIPE: 3}}})
    assert O.vendor_flips(con, addons, 0.2, faction="H")[0]["stock"] == 3
