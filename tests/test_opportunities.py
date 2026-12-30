"""Goldfang 0.8.0: learning what sells (mailbox outcomes), AH flips, vendor flips, best gathering zone and the
merchant panel. Pipeline side in Python, addon side in Lua 5.1 against the mocked WoW API."""
import re
import time

import pytest

from wowgold import addon as W
from wowgold import ingest
from wowgold import opportunities as O
from tests.test_addon_lua import load_addon
from tests.test_analytics import BAR, BRACERS, ORE, T0, addons, con  # noqa: F401  (pytest fixtures)

TIN, RECIPE = 2771, 13287


def strip(s):
    return re.sub(r"\|c[0-9a-f]{8}|\|r", "", s or "")


def _region(con, item, **sources):  # noqa: F811
    con.execute("INSERT OR IGNORE INTO apphelper_blocks VALUES (9,'AUCTIONDB_REGION_SALE','Forever-US',1,3,1)")
    con.executemany("INSERT INTO apphelper_values VALUES (9, ?, ?, ?)", [(f"i:{item}", k, v) for k, v in sources.items()])


# ============================================================================ pipeline

def test_outcomes_take_the_source_that_saw_more_auctions(con):  # noqa: F811
    # TSM saw bracers sell once and expire once; Goldfang's mailbox log saw 4 bracer auctions end
    con.executemany("INSERT INTO addon_outcomes VALUES ('Tarn Ember', ?, ?, ?, 1, ?, NULL)",
                    [(f"k{i}", T0 + i, BRACERS, r) for i, r in enumerate(["sold", "expired", "expired", "expired"])])
    o = O.outcomes(con).set_index("item_id")
    assert (o.at[BRACERS, "tries"], o.at[BRACERS, "sold"], o.at[BRACERS, "expired"]) == (4, 1, 3)
    assert o.at[BRACERS, "source"] == "Goldfang" and o.at[BRACERS, "st"] == 0.25
    assert (o.at[BAR, "tries"], o.at[BAR, "st"], o.at[BAR, "source"]) == (1, 1.0, "TSM")   # TSM only: auctions, not units


def _commodity_ah(con, listings):  # noqa: F811
    con.execute("INSERT INTO ah_snapshots VALUES (100, 114, 'commodities', ?, ?, 9, NULL, 1)", (T0 + 5 * 86400,) * 2)
    con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, min_unit, market_unit) VALUES (100, ?, 9, 40, 150, 300)",
                (TIN,))
    con.executemany("INSERT INTO ah_last_listings VALUES (114, 'commodities', ?, ?, ?, ?, 'LONG')",
                    [(i, TIN, q, p) for i, (q, p) in enumerate(listings)])
    _region(con, TIN, DBMarket=300, DBRegionMarketAvg=300, DBRegionSaleAvg=300, DBRegionSoldPerDay=100, DBRegionSaleRate=0.9)


def test_flips_buy_cheap_listings_and_resell_under_the_next_one(con):  # noqa: F811
    _commodity_ah(con, [(5, 150), (2, 160), (3, 200), (30, 290)])
    con.execute("INSERT INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status) VALUES ('Tarn Ember', 1, ?, 2, 160, 'active')",
                (TIN,))   # the 160 listing is yours
    f = O.flips(con, None, 0.2)
    assert f["at"] == T0 + 5 * 86400
    # 5 @ 150 and 3 @ 200 (yours at 160 skipped); then the next ask is 290, so it resells at 289 (under the 300 market);
    # cap: 10% of 100 sold/day = 10, so the 290 wall itself isn't a flip
    assert f["list"] == [{"item": TIN, "qty": 8, "max": 200, "cost": 1350, "sell": 289, "profit": 846, "spd": 100.0}]


def test_a_sliding_price_is_resold_for_less(con, monkeypatch):  # noqa: F811
    """2026-12-24, the play review: a flip of something falling 17% a day (33% of such lost money, 11% of steady ones)"""
    _commodity_ah(con, [(5, 150), (3, 200), (30, 290)])
    sliding = {TIN: (0.88 ** 6 - 1, 144)}                    # 12% a day over the week
    late = {TIN: (0.88 ** 3 - 1, 72)}
    steady = O.snipe_prices(con, None, 0.2)[TIN]["s"]
    monkeypatch.setattr(O, "price_trends", lambda con, days=O.TREND_DAYS: sliding if days == O.TREND_DAYS else late)
    f = O.flips(con, None, 0.2)["list"]
    assert [(x["qty"], x["max"], x["sell"]) for x in f] == [(5, 150, 199)]   # (at 200 it no longer pays: 300 is 232 in 2 days)
    assert abs(O.snipe_prices(con, None, 0.2)[TIN]["s"] - steady * 0.88 ** 2) < 2
    # down over the week but not lately: no slide
    late[TIN] = (0.02, 72)
    assert O.flips(con, None, 0.2)["list"][0]["sell"] == 289 and O.snipe_prices(con, None, 0.2)[TIN]["s"] == steady


def test_flips_skip_items_that_dont_sell_daily(con):  # noqa: F811
    _commodity_ah(con, [(5, 150), (30, 290)])
    con.execute("UPDATE apphelper_values SET value=2 WHERE item=? AND source='DBRegionSoldPerDay'", (f"i:{TIN}",))
    assert O.flips(con, None, 0.2)["list"] == []


def test_deposits_lost_grow_as_the_sale_rate_falls():
    assert O.deposits_lost(10, None) == 10                 # unknown: one deposit, to be safe
    assert O.deposits_lost(10, 0.5) == pytest.approx(10)   # one expiry per sale on average
    assert O.deposits_lost(10, 0.2) == pytest.approx(40)
    assert O.deposits_lost(10, 0.01) == pytest.approx(99)  # 0.99 / a 10% floor on the rate


def _vendor_data(addons_dir, monkeypatch=None):
    """Two vendors of RECIPE: 5001 Alliance-only, 5002 Horde-only (places from Questie via wowgold.gamedata.npcs)."""
    from pathlib import Path
    from wowgold import gamedata as G
    if monkeypatch is not None:
        monkeypatch.setattr(G, "npcs", lambda a: {5001: {"map": 1411, "x": 10.0, "y": 20.0, "side": "A"},
                                                  5002: {"map": 1417, "x": 74.85, "y": 34.57, "side": "H"}})
    src = Path(addons_dir) / "SkillUpForever" / "Data" / "Sources.lua"
    src.write_text(src.read_text(encoding="utf-8") + f"\nns.LimitedStock = {{\n\t[{RECIPE}] = {{ [5001] = 1, [5002] = 1 }},\n}}\n",
                   encoding="utf-8")
    z = Path(addons_dir) / "ZygorGuidesViewerForever" / "Data-Forever"
    z.mkdir(parents=True)
    (z / "NPCData.lua").write_text('NPCs = {\n\t["Vendor"] = [[\n\t\t5001=sA|m1411|x10.0|y20.0\n\t\t5002=sH|m1417|x74.85|y34.57\n\t]],\n}\n',
                                   encoding="utf-8")


def test_a_vendors_recipe_names_who_sells_it_on_your_side(con, addons, monkeypatch):  # noqa: F811
    """2026-12-26, the owner on "Buy Plans: Massive Iron Axe (44s 00c)": "where do I learn this plan?\""""
    from wowgold import gamedata as G
    _vendor_data(addons, monkeypatch)
    npcs = G.npcs(addons)
    monkeypatch.setattr(G, "npcs", lambda a: {k: {**v, "name": f"Vendor {k}"} for k, v in npcs.items()})
    place = {"map": 1417, "x": 74.8, "y": 34.6, "lvl": 30, "who": "Vendor 5002"}
    assert O.recipe_vendors(con, addons, "H")(RECIPE) == ([place], False)       # (one at a time: not to count on)
    # another of your side's with no end of it: that one, alone; the other side's doesn't count
    con.execute("CREATE TABLE IF NOT EXISTS classic_vendor (npc INTEGER, item INTEGER, maxcount INTEGER, incrtime INTEGER)")
    con.execute("DELETE FROM classic_vendor")
    con.executemany("INSERT INTO classic_vendor VALUES (?, ?, ?, 0)", [(5002, RECIPE, 1), (5003, RECIPE, 0), (5004, 77, 2), (5005, 78, 0)])
    more = {**npcs, 5003: {"map": 1417, "x": 10.0, "y": 11.0, "side": "B"}, 5004: npcs[5002], 5005: npcs[5001]}
    monkeypatch.setattr(G, "npcs", lambda a: more)
    of = O.recipe_vendors(con, addons, "H")
    got, always = of(RECIPE)
    assert always is True and [p["x"] for p in got] == [10.0]
    assert of(77)[1] is False and of(78) == ([], False) and of(999) == ([], None)


def test_vendor_flips_list_limited_stock_that_resells(con, addons, monkeypatch):  # noqa: F811
    _vendor_data(addons, monkeypatch)
    con.execute("INSERT INTO items(item_id, name, purchase_price, sell_price, status) VALUES (?, 'Pattern: Raptor Hide Harness', 2500, 625, 200)",
                (RECIPE,))
    _region(con, RECIPE, DBMarket=50000, DBRegionMarketAvg=50000, DBRegionSaleAvg=50000, DBRegionSoldPerDay=1.6, DBRegionSaleRate=0.6)
    v = O.vendor_flips(con, addons, 0.2, faction="H")
    # 50000 x 0.95 - 125 deposit x 0.4/0.6 expected expiries - 2500; only the Horde vendor
    assert v == [{"item": RECIPE, "buy": 2500, "stock": 1, "sell": 50000, "profit": 44917, "spd": 1.6,
                  "where": [{"map": 1417, "x": 74.8, "y": 34.6, "lvl": 30, "npc": 5002}]}]


def test_best_gathering_zone_from_your_own_loot(con):  # noqa: F811
    _region(con, ORE, DBRegionSoldPerDay=30.0)
    rows = []
    for start, zone, every in ((T0 + 20000, "Stonetalon Mountains", 120), (T0 + 30000, None, 180)):
        con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', ?, 60, 0, 0)",
                        [(start + 60 * i,) for i in range(30)])
        for t in range(start, start + 1800, every):
            rows.append((t, zone))
            if zone is None:   # 0.7.0 loot rows have no zone: the gathering log's zone for the same ore is used
                con.execute("INSERT INTO addon_gathered VALUES ('Tarn Ember', ?, ?, 2, 'The Barrens')", (t + 1, ORE))
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'node', ?, 2, ?)", [(t, ORE, z) for t, z in rows])
    z = O.gather_zones(con, "Tarn Ember", None)
    got = [(r["zone"], r["nodes"]) for r in z["Gathering"]]
    assert got == [("Stonetalon Mountains", 15), ("The Barrens", 10)]
    assert z["Gathering"][0]["nph"] == pytest.approx(30, abs=3) and z["Gathering"][1]["nph"] == pytest.approx(20, abs=3)


def test_build_data_exports_outcomes_flips_and_floors_over_cost(con, addons):  # noqa: F811
    _commodity_ah(con, [(5, 150), (3, 200), (30, 290)])
    con.executemany("INSERT INTO addon_outcomes VALUES ('Tarn Ember', ?, ?, ?, 1, ?, NULL)",
                    [(f"k{i}", T0 + i, BRACERS, r) for i, r in enumerate(["sold", "expired", "expired", "expired"])])
    d = W.build_data(con, addons, {})
    it = d["items"][BRACERS]
    assert (it["tr"], it["ok"], it["ex"], it["st"]) == (4, 1, 3, 0.25)
    assert d["plan"]["flips"]["list"][0]["item"] == TIN
    assert d["items"][TIN]["fl"] >= 200 / 0.95 and "ns" not in d["items"][TIN]   # never posted under what a flip cost
    assert d["items"][TIN]["sr"] == 0.9
    assert d["plan"]["vendorFlips"] == [] and d["plan"]["zones"] == {}


def test_ingest_reads_outcomes_and_zones(con, tmp_path):  # noqa: F811
    f = tmp_path / "Goldfang.lua"
    f.write_text("""GoldfangDB = {
  ["outcomes"] = { { t = 100, c = "Tarn Ember - R", k = "expired|Auction expired: Tin Ore|0|5#1", i = 2771, q = 20, r = "expired" },
                   { t = 101, c = "Tarn Ember - R", k = "sold|Auction successful: Tin Ore|4500|5#1", i = 2771, q = 20, r = "sold", m = 4500 },
                   { t = 102, c = "Tarn Ember - R", k = "bogus", r = "lost" } },
  ["loot"] = { { t = 200, c = "Tarn Ember - R", k = "node", items = { [2771] = 2 }, coin = 0, z = "Hillsbrad Foothills" } },
  ["minutes"] = { { t = 300, c = "Tarn Ember - R", f = 60, x = 0, m = 0, z = "Hillsbrad Foothills" },
                  { t = 360, c = "Tarn Ember - R", f = 60, x = 0, m = 0, z = "Scarlet Monastery", d = 1 } },
}""", encoding="utf-8")
    s = ingest.ingest_ledgerwright(con, f)
    assert s["outcomes"] == 2
    assert con.execute("SELECT result, item_id, qty, money FROM addon_outcomes ORDER BY t").fetchall() == [
        ("expired", 2771, 20, None), ("sold", 2771, 20, 4500)]
    assert con.execute("SELECT zone FROM addon_loot").fetchall() == [("Hillsbrad Foothills",)]
    assert con.execute("SELECT zone, dungeon FROM addon_minutes ORDER BY t").fetchall() == [
        ("Hillsbrad Foothills", 0), ("Scarlet Monastery", 1)]
    assert ingest.ingest_ledgerwright(con, f).get("outcomes", 0) == 0   # re-reading the file adds nothing


# ============================================================================ addon

from wowgold.luapack import packed_records   # noqa: E402  (Data.lua packs the Snipe rows as records: 2026-11-22)

DATA = """
local _, ns = ...
ns.data = { generated = 1794500000 - 3600,
  names = { [2771] = "Tin Ore", [2836] = "Coarse Stone", [3300] = "Rabbit's Foot", [4000] = "Soulbound Sword", [10] = "Bar",
            [13287] = "Pattern: Raptor Hide Harness" },
  items = {
    [2771] = { p = 250, fl = 200, dp = 5, v = 300, tr = 4, ok = 1, ex = 3, st = 0.25 },   -- keeps expiring, vendor pays more
    [2836] = { p = 100, fl = 80, dp = 2, v = 10, tr = 4, ok = 1, ex = 3, st = 0.25 },     -- slow, but still worth the AH
    [4000] = { p = 5000, v = 1000 },
    [13287] = { p = 53900, fl = 43120, dp = 125, v = 625 },
  },
  plan = { flags = {}, alts = {}, deposit = { rate = 0.2, source = "estimate", duration = 2 }, crafts = {},
    flips = { at = 1794500000 - 1800, list = { { item = 2771, qty = 5, max = 250, cost = 1200, sell = 290, profit = 900, spd = 100 } } },
    snipe = """ + packed_records({2771: {"s": 300, "d": 1, "c": 10}, 2836: {"s": 100, "d": 1, "c": 5},
                                 4000: {"s": 5000, "d": 1, "c": 1, "g": 1}, 13287: {"s": 90000000, "d": 1, "c": 1}}) + """,
    gathering = { ["Tarn Ember"] = { Mining = { rank = 100, max = 150, nodes = {} } } },
    vendorFlips = { { item = 13287, buy = 2500, stock = 1, sell = 53900, profit = 48580, spd = 1.6, where = { { map = 1417, x = 74.8, y = 34.6, npc = 5002 } } } },
    zones = { ["Tarn Ember"] = { Mining = { { zone = "Stonetalon Mountains", hours = 0.8, nodes = 26, nph = 32.5, gph = 2600 } } } },
  } }
"""

SETUP = """
MOCK.level = 20   -- (its flips are pennies: small to a high level, ns.MinuteWorth)
MOCK.calls = {}
local function log(...) table.insert(MOCK.calls, table.concat({ ... }, " ")) end
MOCK.quality, MOCK.sell = { [3300] = 0 }, { [3300] = 50 }
local getInfo = C_Container.GetContainerItemInfo
C_Container.GetContainerItemInfo = function(bag, slot)
  local info = getInfo(bag, slot)
  if info then info.quality = MOCK.quality[info.itemID] or 1 end
  return info
end
C_Container.UseContainerItem = function(bag, slot) log("use", bag, slot, getInfo(bag, slot).itemID) end
GetItemInfo = function(id) return nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, MOCK.sell[id] end
MOCK.merchant = { { id = 13287, price = 2500, stack = 1, available = 1 } }
GetMerchantNumItems = function() return #MOCK.merchant end
GetMerchantItemLink = function(i) return "|cff1eff00|Hitem:" .. MOCK.merchant[i].id .. "::::::::26:::::|h[x]|h|r" end
C_MerchantFrame = { GetItemInfo = function(i) local m = MOCK.merchant[i]; return { price = m.price, stackCount = m.stack, numAvailable = m.available } end }
BuyMerchantItem = function(i, q) log("buymerchant", i, q) end
-- mailbox
AUCTION_SOLD_MAIL_SUBJECT, AUCTION_EXPIRED_MAIL_SUBJECT, AUCTION_REMOVED_MAIL_SUBJECT = "Auction successful: %s", "Auction expired: %s", "Auction cancelled: %s"
MOCK.inbox = {}
GetInboxNumItems = function() return #MOCK.inbox end
GetInboxHeaderInfo = function(i) local m = MOCK.inbox[i]; return nil, nil, m.from or "Auction House", m.subject, m.money or 0, 0, m.days, nil, nil, nil, nil, m.canReply or false end
GetInboxItem = function(i) local m = MOCK.inbox[i]; return m.name, m.id, nil, m.count end
GetInboxInvoiceInfo = function(i) local m = MOCK.inbox[i]; if m.sold and not m.canReply then return "seller", m.name, "Bob", 0, m.money, 0, 0, 0, 0, 0, m.count end end
-- AH (for the Flip tab)
ItemLocation = { CreateEmpty = function() return { SetBagAndSlot = function() end } end }
Enum.ItemCommodityStatus = { Item = 1, Commodity = 2 }
C_AuctionHouse = { MakeItemKey = function(id) return { itemID = id } end, SendSearchQuery = function() end,
  StartCommoditiesPurchase = function(id, q, max) log("quote", id, q, max) end,
  ConfirmCommoditiesPurchase = function(id, q) log("buy", id, q) end, CancelCommoditiesPurchase = function() log("cancelquote") end }
"""


def boot(money=100000, counts="MOCK.counts[2771] = 29; MOCK.counts[2836] = 10; MOCK.counts[3300] = 1; MOCK.counts[4000] = 1; MOCK.bound[4000] = true"):
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute(f"MOCK.money = {money}; {counts}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    calls = lambda: list(L.globals().MOCK.calls.values())
    return L, ns, calls


def test_mailbox_outcomes_are_counted_once_each():
    L, ns, _ = boot()
    L.execute("""MOCK.inbox = {
      { subject = "Auction expired: Tin Ore", name = "Tin Ore", id = 2771, count = 20, days = 29.5 },
      { subject = "Auction expired: Tin Ore", name = "Tin Ore", id = 2771, count = 20, days = 29.5 },   -- two stacks, same hour
      { subject = "Auction successful: Tin Ore", name = "Tin Ore", sold = true, money = 4500, count = 20, days = 29.9 },
      { subject = "Auction cancelled: Coarse Stone", name = "Coarse Stone", id = 2836, count = 10, days = 29.0 },
      { subject = "Hello", days = 3 } }
      MOCK.fire('MAIL_INBOX_UPDATE')""")
    db = L.globals().GoldfangDB
    got = sorted((o.r, o.i, o.q) for o in db.outcomes.values())
    assert got == [("cancelled", 2836, 10), ("expired", 2771, 20), ("expired", 2771, 20), ("sold", 2771, 20)]
    # reading the same mailbox 40 s later (days left a little lower) adds nothing; a new mail adds one
    L.execute("""MOCK.now = MOCK.now + 40
      for _, m in ipairs(MOCK.inbox) do m.days = m.days - 40 / 86400 end
      MOCK.fire('MAIL_INBOX_UPDATE')""")
    assert len(list(db.outcomes.values())) == 4
    L.execute("""table.insert(MOCK.inbox, { subject = "Auction expired: Tin Ore", name = "Tin Ore", id = 2771, count = 9, days = 29.5 })
      MOCK.fire('MAIL_INBOX_UPDATE')""")
    assert len(list(db.outcomes.values())) == 5
    # the pipeline's 4 tries for Tin Ore + the 4 seen since it ran (3 expired, 1 sold)
    assert tuple(ns.SellStats(2771)) == (8, 2, 6)
    # a player's mail made to look like the auction house's (it can be replied to): not counted (2026-12-02, the security
    # review: "Auction successful: Tin Ore" from anyone, with 1c in it, was logged as a sale at 1c)
    L.execute("""table.insert(MOCK.inbox, { subject = "Auction successful: Tin Ore", name = "Tin Ore", sold = true, money = 1,
        count = 1, days = 29.8, from = "Griefer", canReply = true })
      MOCK.fire('MAIL_INBOX_UPDATE')""")
    assert len(list(db.outcomes.values())) == 5


def test_items_that_keep_expiring_go_to_the_vendor_not_the_ah():
    L, ns, _ = boot()
    verdict, rate, net, vendor = ns.PostVerdict(2771)
    assert verdict == "vendor" and rate == 0.25 and vendor == 300
    assert net == pytest.approx(250 * 0.95 - 5 * 3)          # 3 expiries expected per sale at 25%
    assert ns.PostVerdict(2836)[0] == "slow"                 # nets ~89c on the AH vs 10c at the vendor: keep posting
    t = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Vendor instead" in t and "Tin Ore x29 (1 of 4 sold; vendor 3s 00c each)" in t
    assert re.search(r"Coarse Stone x10.*\(slow: 1 of 4 sold\)", t)
    tt = {l[1]: l[2] for l in ns.TooltipLines(2771).values()}
    assert strip(tt["Your auctions"]) == "1 of 4 sold, 3 expired vendor it"


def test_summary_lists_flips_and_vendor_flips():
    L, ns, _ = boot()
    t = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Flip on the AH +9s 00c (1 listing for ~12s 00c; AH panel > Flip)" in t
    assert "Vendor flip when you pass by: Pattern: Raptor Hide Harness (25s 00c, AH ~5g 39s; map 1417 74.8, 34.6)" in t
    d = strip(ns.PlanText("Tarn Ember", 100000))
    assert "AH flips" in d and "Vendor flips" in d
    # can't afford the vendor flip: not suggested
    assert "Vendor flip" not in strip(ns.SummaryText("Tarn Ember", 2000))


def test_vendor_flips_in_zones_above_your_level_wait():
    L, ns, _ = boot()
    v = ns.data.plan.vendorFlips[1]
    v.where[1].lvl = 55                        # Winterspring-like: you're 26
    assert "Vendor flip" not in strip(ns.SummaryText("Tarn Ember", 100000))
    assert strip(ns.VendorFlipWhere(v)) == "map 1417 74.8, 34.6 (level 55+ zone)"
    L.execute("MOCK.level = 50")
    assert "Vendor flip when you pass by: Pattern: Raptor Hide Harness" in strip(ns.SummaryText("Tarn Ember", 100000))


def test_moonglade_is_reached_at_48_or_a_druids_10_and_a_bank_flips_only_where_it_stands():
    """2026-12-14, the owner: "on my level 1 bank, says to go to moonglade for a flip?" (the companion's zone table had
    Moonglade at 1; "moonglade isnt a level 1 zone for anyone but maybe druid")"""
    L, ns, _ = boot()
    v = ns.data.plan.vendorFlips[1]
    v.where[1].map, v.where[1].lvl = 1450, 1                      # (the companion's older data)
    L.execute("MOCK.level = 1")
    assert len(ns.VendorFlips(100000)) == 0                       # level 1: no
    L.execute("MOCK.level = 45")
    assert len(ns.VendorFlips(100000)) == 1                       # 48 within 5 levels of 45
    L.execute("MOCK.level = 10; UnitClass = function() return 'Druid', 'DRUID' end")
    assert len(ns.VendorFlips(100000)) == 1                       # a druid's Teleport: Moonglade
    # a bank character: only vendors on the map it's on
    L.execute("""UnitClass = function() return 'Warrior', 'WARRIOR' end; MOCK.level = 60
      local ns = ...; GoldfangDB.roles = { [ns.PlayerName()] = 'bank' }
      C_Map = C_Map or {}; C_Map.GetBestMapForUnit = function() return 1454 end""", ns)
    assert len(ns.VendorFlips(100000)) == 0                       # in Orgrimmar, the vendor in Moonglade: no
    L.execute("C_Map.GetBestMapForUnit = function() return 1450 end")
    assert len(ns.VendorFlips(100000)) == 1


def test_item_names_fall_back_to_the_game():
    L, ns, _ = boot()
    L.execute("C_Item.GetItemNameByID = function(id) if id == 3196 then return 'Heavy Linen Gloves' end end")
    assert ns.ItemName(3196) == "Heavy Linen Gloves" and ns.ItemName(9999) == "item 9999" and ns.ItemName(2771) == "Tin Ore"


def test_flip_tab_buys_with_a_live_price_and_raises_the_min():
    L, ns, calls = boot()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    ns.AHTab("flip")
    label = lambda: L.execute("return GoldfangAHFrame.actionText")
    assert label() == "Get a price for Tin Ore x5 (max 2s 50c each, resells ~2s 90c)"
    # (2026-12-24: "Perfect Deviate Scale x2 (max 15s 98c each, resells ~2..." ran past the button: the first part whole)
    shown = lambda: L.execute("return GoldfangAHFrame.action.text:GetText()")  # noqa: E731
    assert shown() == label()
    L.execute("GoldfangAHFrame.action.text.IsTruncated = function() return true end")
    ns.RefreshAH()
    assert shown() == "Get a price for Tin Ore x5 (max 2s 50c each)"
    L.execute("GoldfangAHFrame.action.text.IsTruncated = function() return false end")
    ns.AHClick()
    assert calls()[-1] == "quote 2771 5 250"
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 240, 1200)")
    assert label() == "Buy Tin Ore x5 for 12s 00c (2s 40c each)"
    ns.AHClick()
    assert calls()[-1] == "buy 2771 5"
    assert ns.Floor(2771) == 200
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    assert ns.Floor(2771) == 258                               # (240 paid + 5 deposit) / 0.95: never sold at a loss
    assert label() == "Nothing left to do here"


def test_flips_never_spend_the_reserve():
    L, ns, _ = boot(money=1000)            # 10s, of which 9s is kept back: 1s can't buy one at the 2s 50c max
    L.execute("SlashCmdList.GOLDFANG('reserve 9s'); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    ns.AHTab("flip")
    assert L.execute("return GoldfangAHFrame.actionText") == "Nothing left to do here"


def test_a_flip_checks_the_reserve_again_at_the_quote_and_at_confirm():
    # (the 2026-12-08 review: the reserve was checked when the offer was made, only your gold at confirm)
    L, ns, calls = boot()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    ns.AHTab("flip")
    label = lambda: L.execute("return GoldfangAHFrame.actionText")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 240, 1200)")
    assert label() == "Buy Tin Ore x5 for 12s 00c (2s 40c each)"
    # your gold changed since (a repair, mail): 12s more would now dip into what you keep back
    money = L.execute("return GetMoney()")
    L.execute(f"SlashCmdList.GOLDFANG('reserve {(money - 1100) // 100}s')")
    ns.AHClick()
    assert "buy 2771 5" not in calls() and not label().startswith("Buy Tin Ore")


def test_merchant_panel_buys_vendor_flips_and_sells_only_what_the_ah_wont_pay_for():
    L, ns, calls = boot()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)")
    label = lambda: L.execute("return GoldfangVendorFrame.actionText")
    lst = lambda: strip(L.execute("return GoldfangVendorFrame.list:GetText()"))
    assert label() == "Buy Pattern: Raptor Hide Harness for 25s 00c (AH ~5g 39s 00c)"
    # Tin Ore (keeps expiring) and the grey Rabbit's Foot; not Coarse Stone (sells on the AH) or the soulbound sword
    assert "Tin Ore x29  87s 00c  sold 1 of 4 on the AH" in lst() and "Rabbit's Foot x1  50c  junk" in lst()
    assert "Coarse Stone" not in lst() and "Soulbound Sword" not in lst()
    ns.VendorClick()
    assert calls()[-1] == "buymerchant 1 1"
    # logged once it's in your bags, not on the click (bags full or sold out: no phantom purchase)
    purchases = lambda: len(list(L.globals().GoldfangDB.purchases.values()))
    assert purchases() == 0
    L.execute("MOCK.counts[13287] = (MOCK.counts[13287] or 0) + 1; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert purchases() == 1
    assert ns.Floor(13287) == 43120                         # bought for 25s: the pipeline's min is already higher
    assert label() == "Sell Tin Ore x29 for 87s 00c"
    ns.VendorClick()
    assert calls()[-1] == "use 0 1 2771"                    # bag 0 slot 1 (the mock sorts slots by item id)
    assert label() == "Sell Rabbit's Foot x1 for 50c"
    # the merchant window closed: clicks do nothing (the game would *use* the item instead of selling it)
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 5)")
    n = len(calls())
    ns.VendorClick()
    assert len(calls()) == n


def test_merchant_panel_can_be_turned_off():
    L, ns, _ = boot()
    L.execute("SlashCmdList.GOLDFANG('vendor'); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)")
    assert L.execute("return GoldfangVendorFrame") is None


def test_zones_show_in_the_plan():
    L, ns, _ = boot()
    d = strip(ns.PlanText("Tarn Ember", 100000))
    assert "You in Stonetalon Mountains: 32 nodes/h, ~26s 00c/h (0.8 h measured)" in d or \
           "You in Stonetalon Mountains: 33 nodes/h, ~26s 00c/h (0.8 h measured)" in d


def test_loot_and_minutes_record_the_zone():
    L, ns, _ = boot()
    L.execute("""GetLootSourceInfo = function() return "GameObject-0-1-2-3-4-5" end
      MOCK.fire('LOOT_OPENED'); MOCK.counts[2771] = 31; MOCK.fire('LOOT_CLOSED')
      MOCK.gametime = MOCK.gametime + 60
      MOCK.tickers[#MOCK.tickers]()""")
    db = L.globals().GoldfangDB
    assert ns.LootRow(db.loot[1]).z == "The Barrens" and ns.LootRow(db.loot[1]).k == "node"
    assert [ns.MinuteRow(m).z for m in db.minutes.values()][-1] == "The Barrens"


def test_snipe_prices_cover_liquid_items(con):  # noqa: F811
    _commodity_ah(con, [(5, 150), (30, 290)])
    s = O.snipe_prices(con, None, 0.2)
    assert s[TIN] == {"s": 300, "d": s[TIN]["d"], "c": 10}            # a commodity: no "g"
    con.execute("UPDATE apphelper_values SET value=2 WHERE item=? AND source='DBRegionSoldPerDay'", (f"i:{TIN}",))
    assert TIN not in O.snipe_prices(con, None, 0.2)                 # doesn't sell daily: not sniped


SNIPE_AH = """
C_AuctionHouse.SendSearchQuery = function(key) table.insert(MOCK.calls, "search " .. key.itemID) end
C_AuctionHouse.SendBrowseQuery = function(q) table.insert(MOCK.calls, "browse " .. #q.filters) end
C_AuctionHouse.RequestMoreBrowseResults = function() table.insert(MOCK.calls, "more") end
MOCK.browse, MOCK.full = {}, false
C_AuctionHouse.GetBrowseResults = function() return MOCK.browse end
C_AuctionHouse.HasFullBrowseResults = function() return MOCK.full end
MOCK.ah = {}
C_AuctionHouse.GetNumCommoditySearchResults = function(id) return #(MOCK.ah[id] or {}) end
C_AuctionHouse.GetCommoditySearchResultInfo = function(id, i) return MOCK.ah[id][i] end
Enum.AuctionHouseFilter = { PoorQuality = 2, ArtifactQuality = 8 }
Enum.AuctionHouseSortOrder = { Price = 0, Name = 1 }
MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)
"""


def test_snipe_scans_the_whole_ah_for_price_errors_one_click_at_a_time():
    L, ns, calls = boot()
    L.execute("GoldfangDB.settings.holds = true")   # gear snipes are off unless /gf holds
    L.execute(SNIPE_AH)
    ns.AHTab("snipe")
    label = lambda: L.execute("return GoldfangAHFrame.actionText")
    lst = lambda: strip(L.execute("return GoldfangAHFrame.list:GetText()"))
    assert label() == "Scan the whole AH for price errors"
    ns.AHClick()
    assert calls()[-1] == "browse 7"                                  # every quality, one browse query
    # page 1: Tin listed at 1s 50c (a deal is under 2s 47c), Coarse Stone at 99c (over its 81c), the gear under its price
    L.execute("""MOCK.browse = { { itemKey = { itemID = 2771 }, minPrice = 150 }, { itemKey = { itemID = 2836 }, minPrice = 99 },
      { itemKey = { itemID = 4000 }, minPrice = 2000 }, { itemKey = { itemID = 13287 }, minPrice = 2000000 }, { itemKey = { itemID = 7 }, minPrice = 1 } }
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    assert "Checked 5 items so far · 2 under their deal price · 0 bought" in lst()
    assert "listed 20s 00c, sells ~50s 00c" in lst()                 # the gear: yours to check
    # the commodity candidate comes first; one click searches it live
    assert label() == "Check Tin Ore (listed at 1s 50c, sells ~3s 00c)"
    ns.AHClick()
    assert calls()[-1] == "search 2771"
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 5 }, { unitPrice = 200, quantity = 3 }, { unitPrice = 290, quantity = 30 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    assert label() == "Get a price for Tin Ore x8 (max 2s 00c each, resells ~2s 89c)"
    ns.AHClick()
    assert calls()[-1] == "quote 2771 8 200"
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 169, 1350)")
    ns.AHClick()
    assert calls()[-1] == "buy 2771 8"
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    assert ns.Floor(2771) >= 169 / 0.95                               # the Post tab can't sell it at a loss
    # nothing left to check on this page: the next click loads the next page
    assert label() == "Load more of the AH (5 items checked)"
    ns.AHClick()
    assert calls()[-1] == "more"
    L.execute("""MOCK.full = true
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_ADDED', { { itemKey = { itemID = 2836 }, minPrice = 60 } })""")
    assert "Checked 5 items (the whole AH)" in lst()                 # Coarse Stone was already checked on page 1
    assert label() == "Scan the AH again"


def test_snipe_says_why_a_cheap_listing_is_no_deal():
    L, ns, calls = boot()
    L.execute(SNIPE_AH)
    ns.AHTab("snipe")
    ns.AHClick()
    L.execute("""MOCK.full = true; MOCK.browse = { { itemKey = { itemID = 2771 }, minPrice = 150 } }
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    ns.AHClick()
    # cheap, but a wall right behind it: no margin left to resell into
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 5 }, { unitPrice = 151, quantity = 50 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    lst = strip(L.execute("return GoldfangAHFrame.list:GetText()"))
    assert "Last: Tin Ore cheapest 1s 50c, but more are listed at 1s 51c: reselling under those leaves no 15% margin" in lst
    assert "No deal (1): Tin Ore" in lst
    assert L.execute("return GoldfangAHFrame.actionText") == "Scan the AH again"


def test_the_ah_panel_scrolls_instead_of_growing():
    L, ns, calls = boot()
    L.execute(SNIPE_AH)
    ns.AHTab("snipe")
    assert L.execute("return GoldfangAHFrame:GetHeight()") == 470    # fixed size: the rows scroll inside it


def test_snipe_auto_scan_repeats_searches_but_never_buys():
    L, ns, calls = boot()
    # IsThrottledMessageSystemReady isn't a reliable gate, and may say "not ready" on Forever: it must not stall the scan
    L.execute(SNIPE_AH + "PlaySound = function() table.insert(MOCK.calls, 'sound') end; MOCK.gametime = 100; "
              "C_AuctionHouse.IsThrottledMessageSystemReady = function() return false end")
    ns.AHTab("snipe")
    btn = lambda: L.execute("return GoldfangAHFrame.auto.label:GetText()")
    assert btn() == "Start auto-scan"
    ns.SnipeAuto(True)
    assert btn() == "Stop auto-scan" and calls()[-1] == "browse 7"     # starts with a scan

    def tick(secs=3):
        L.execute(f"MOCK.gametime = MOCK.gametime + {secs}")
        ns.SnipeTick()
    L.execute("""MOCK.browse = { { itemKey = { itemID = 2771 }, minPrice = 150 }, { itemKey = { itemID = 2836 }, minPrice = 50 } }
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    n = len(calls())
    ns.SnipeTick()
    assert len(calls()) == n                                          # not within 2 s of the last request
    tick()
    assert calls()[-1] == "search 2771"                               # checks the candidate live by itself
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 5 }, { unitPrice = 200, quantity = 3 }, { unitPrice = 290, quantity = 30 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    assert calls()[-1] == "sound"                                     # a deal: tell you, list it, and carry on
    lst = lambda: strip(L.execute("return GoldfangAHFrame.list:GetText()"))
    assert "Deals found (1 to buy or skip)" in lst() and "Tin Ore x8" in lst()
    tick()
    assert calls()[-1] == "search 2836"                               # the scan goes on: no waiting for the deal
    L.execute("""MOCK.ah[2836] = { { unitPrice = 50, quantity = 5 }, { unitPrice = 51, quantity = 50 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2836)""")         # no deal: a wall right behind it
    # you come back and work the deal: the scan waits while you're on it
    ns.AHClick()
    assert calls()[-1] == "quote 2771 8 200"                          # your click: the live price
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 169, 1350)")
    n = len(calls())
    tick(); tick()
    assert len(calls()) == n and "waiting while you buy Tin Ore" in lst()
    ns.AHSkip()                                                       # not this one after all
    assert "Deals found (0 to buy or skip)" in lst()
    tick()
    assert calls()[-1] == "more"                                      # next page
    # the AH refuses the page ("Internal auction error."): say so, and back off before asking again
    L.execute("ERR_AUCTION_DATABASE_ERROR = 'Internal auction error.'; MOCK.fire('UI_ERROR_MESSAGE', 1, 'Internal auction error.')")
    assert "Internal auction error" in strip(L.execute("return GoldfangAHFrame.list:GetText()"))
    n = len(calls())
    tick()
    assert len(calls()) == n                                          # backing off
    tick(4)
    assert calls()[-1] == "more"                                      # asks again
    L.execute("MOCK.full = true; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_ADDED', {})")
    assert "Internal auction error" not in strip(L.execute("return GoldfangAHFrame.list:GetText()"))
    tick()
    assert calls()[-1] == "browse 7"                                  # the whole AH done, 10 s+ since the last: rescan
    # Coarse Stone at the same 50c was just found to be no deal: not checked again; Tin's new low price is
    L.execute("""MOCK.full = true; MOCK.browse = { { itemKey = { itemID = 2836 }, minPrice = 50 }, { itemKey = { itemID = 2771 }, minPrice = 140 } }
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    tick()
    assert calls()[-1] == "search 2771"
    # leaving the tab stops it
    ns.AHTab("post")
    assert not ns.SnipeAutoOn()


def test_a_deal_you_leave_lets_the_scan_go_on_and_nothing_is_bought():
    L, ns, calls = boot()
    L.execute(SNIPE_AH + "PlaySound = function() end; MOCK.gametime = 100")
    ns.AHTab("snipe")
    ns.SnipeAuto(True)

    def tick(secs=3):
        L.execute(f"MOCK.gametime = MOCK.gametime + {secs}")
        ns.SnipeTick()
    L.execute("""MOCK.browse = { { itemKey = { itemID = 2771 }, minPrice = 150 } }
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    tick()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 150, quantity = 5 }, { unitPrice = 200, quantity = 3 }, { unitPrice = 290, quantity = 30 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 169, 1350)")     # priced, then you walk away
    assert L.execute("return GoldfangAHFrame.actionText").startswith("Buy Tin Ore x8")
    n = len(calls())
    tick()
    assert len(calls()) == n                                          # waits while you're on it
    tick(50)                                                          # 45 s+ idle: you've gone
    assert "cancelquote" in calls()[n:]                               # the price you got is let go
    assert L.execute("return GoldfangAHFrame.actionText").startswith("Get a price for Tin Ore")
    assert not any(c.startswith("buy ") for c in calls())             # nothing bought without your click


def test_merchant_panel_says_when_a_vendor_flip_is_sold_out():
    # 2026-11-14: Joseph Moore (Undercity) had no Pattern: Barbaric Bracers; the panel said only "Nothing to buy"
    L, ns, _ = boot()
    L.execute("""UnitGUID = function(u) return u == "npc" and "Creature-0-5-0-1-5002-0000ABCD" or nil end
      MOCK.merchant = { { id = 2880, price = 100, stack = 1, available = -1 } }   -- the pattern isn't listed
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    assert L.execute("return GoldfangVendorFrame.actionText") != "Buy Pattern: Raptor Hide Harness for 25s 00c (AH ~5g 39s 00c)"
    assert "Pattern: Raptor Hide Harness is sold out right now" in strip(L.execute("return GoldfangVendorFrame.list:GetText()"))
    # in the list but with none left: also sold out
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 5)
      MOCK.merchant = { { id = 13287, price = 2500, stack = 1, available = 0 } }
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    assert "sold out" in strip(L.execute("return GoldfangVendorFrame.list:GetText()"))
    # another vendor: nothing said about it
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 5)
      UnitGUID = function(u) return u == "npc" and "Creature-0-5-0-1-9999-0000ABCD" or nil end
      MOCK.merchant = { { id = 2880, price = 100, stack = 1, available = -1 } }
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    assert "sold out" not in strip(L.execute("return GoldfangVendorFrame.list:GetText()"))


def test_vendor_flips_follow_your_faction(con, addons, monkeypatch):  # noqa: F811
    _vendor_data(addons, monkeypatch)
    con.execute("INSERT INTO items(item_id, name, purchase_price, sell_price, status) VALUES (?, 'Pattern: Raptor Hide Harness', 2500, 625, 200)",
                (RECIPE,))
    _region(con, RECIPE, DBMarket=50000, DBRegionMarketAvg=50000, DBRegionSaleAvg=50000, DBRegionSoldPerDay=1.6, DBRegionSaleRate=0.6)
    where = lambda f: [w["npc"] for w in O.vendor_flips(con, addons, 0.2, faction=f)[0]["where"]]
    assert where("A") == [5001] and where("H") == [5002] and sorted(where("B")) == [5001, 5002]


def test_only_the_dips_that_bounce_are_dips(monkeypatch):
    # (2026-12-09, the backtest of 44,181 dips: those that sell 5+ a day region-wide and are down 10%+ over the week too
    # came back a median 14% the next day; the rest didn't: a spike wearing off, or a thin market)
    two = {1: (-0.3, 48), 2: (-0.3, 48), 3: (-0.3, 48), 4: (-0.05, 48)}
    week = {1: (-0.2, 167), 2: (-0.02, 167), 3: (-0.2, 167), 4: (-0.3, 167)}
    monkeypatch.setattr(O, "price_trends", lambda con, days=O.TREND_DAYS: two if days == O.DIP_DAYS else week)
    monkeypatch.setattr(O, "_region_sold", lambda con: {1: 12.0, 2: 40.0, 3: 3.9, 4: 50.0})
    assert O.dips(None) == {1: -0.3}     # 2: at its usual price again; 3: sells 3.9 a day; 4: no 2-day dip


def test_a_merchants_prices_are_written_down_for_the_vendor_price_check():
    # (2026-12-15, the owner: "yes build the vendor price check"; wowgold.vendorcheck reads them)
    L, ns, _ = boot()
    L.execute("""MOCK.merchant = { { id = 13287, price = 2250, stack = 1, available = 1 }, { id = 2880, price = 500, stack = 5, available = -1 },
        { id = 9999, price = 0, stack = 1, available = -1 } }
      UnitGUID = function() return 'Creature-0-1-0-1-4610-0000AB' end
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    seen = L.globals().GoldfangDB.merchantSeen
    t = int(L.eval("time()"))
    assert seen[13287] == f"2250:1:{t}:4610" and seen[2880] == f"500:5:{t}:4610"
    assert seen[9999] is None                                                   # (no price: nothing to check)
    from wowgold import vendorcheck as V
    got = V.parse({int(k): v for k, v in seen.items()})
    assert got[2880] == {"price": 500, "stack": 5, "t": t, "npc": 4610}
    # a month on, the next login lets it go
    L.execute("GoldfangDB.merchantSeen[2880] = '500:5:' .. (time() - 31 * 86400) .. ':4610'")
    L.execute("local ns = ...; ns.PruneMerchantSeen(GoldfangDB, time())", ns)
    kept = L.globals().GoldfangDB.merchantSeen
    assert kept[13287] and kept[2880] is None


def test_the_flips_page_lists_vendor_prices_that_changed():
    L, ns, _ = boot()
    L.execute("local ns = ...; ns.data.plan.vendorChanged = { { item = 13287, was = 2500, now = 50000, t = time(), npc = 4610 } }", ns)
    rows = [r for r in ns.P.flipsItems("Tarn Ember").values()]
    assert strip(str(rows[0].header)) == "Vendor prices that changed"
    assert strip(str(rows[1].sub)) == ("A vendor now charges 5g, up from 25s. Your flips and crafting plans use the new "
                                       "price.") and rows[1].pill == "up"


def test_the_first_login_with_the_companions_data_says_its_connected():
    # (2026-12-15, the companion review: after setup nothing in the game said the companion had worked)
    L, ns, _ = boot()
    chat = [strip(str(m)) for m in L.globals().MOCK.chat.values()]
    said = [m for m in chat if "the companion is connected" in m]
    assert len(said) == 1 and "your realm's prices and your plan are from " in said[0]
    assert L.globals().GoldfangDB.companionSeen


def test_flips_see_one_price_split_over_two_auctions(con):  # noqa: F811
    _commodity_ah(con, [(3, 150), (2, 150), (30, 290)])
    f = O.flips(con, None, 0.0)["list"][0]
    # 5 bought at 1s 50c, resold at 2s 89c: 5 x 289 x 0.95 - 750 = 622.75
    assert (f["qty"], f["cost"], f["sell"], f["profit"]) == (5, 750, 289, 623)


def test_snipe_buys_what_stacks_even_when_the_companion_couldnt_tell_it_from_gear():
    """2026-12-22, the product review: only a PC with its own API keys knows which items are commodities; on the price feed
    every item came marked as gear, which Snipe leaves out, so it never found a deal"""
    def scan(stack, cls):
        L, ns, _ = boot()
        L.execute(SNIPE_AH)
        L.execute("""local ns = ...; ns.data.plan.snipe[2771].g = 1
      local was = C_Item.GetItemInfo
      C_Item.GetItemInfo = function(id) if id == 2771 then return "Tin Ore", nil, 1, 1, 1, "", "", STACK end return was(id) end
      C_Item.GetItemInfoInstant = function(id) return id, "", "", "", 1, CLASS end""", ns)
        L.execute(f"STACK, CLASS = {stack}, {cls}; MOCK.full = true")
        ns.AHTab("snipe")
        ns.AHClick()
        L.execute("""MOCK.browse = { { itemKey = { itemID = 2771 }, minPrice = 150 } }
          MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
        return L.execute("return GoldfangAHFrame.actionText")
    assert scan(20, 7).startswith("Check Tin Ore")
    assert not scan(1, 4).startswith("Check Tin Ore")         # (gear, by the game's own word)
    assert scan("nil", 7).startswith("Check Tin Ore")         # (not loaded yet: trade goods by its kind)
    assert not scan("nil", 4).startswith("Check Tin Ore")


def _off_the_feed(con, monkeypatch, listings):  # noqa: F811
    """the producer's flips for house 114, then a player's companion that has only the feed"""
    from wowgold import analytics as A
    from wowgold import pricefeed as PF
    _commodity_ah(con, listings)
    own = O.flips(con, None, 0.2, dep_min=100)
    rows = PF.house_flips(con, 114, {TIN: [100.0, 300, 0.9]})
    assert A.HOUSE_ID == 114 and A.USE_TSM                               # (put back)
    at = T0 + 5 * 86400
    feed = {"flipFields": list(PF.FLIP_FIELDS), "houses": {"114": {"at": at, "flips": rows}}}
    con.execute("DELETE FROM ah_item_stats")
    con.execute("DELETE FROM ah_snapshots")
    con.execute("DELETE FROM ah_last_listings")
    monkeypatch.setattr(A, "FEED_FLIPS", PF.flips_for(feed, 114, now=at + 3600))
    return own, feed, at, PF


def test_a_player_on_the_price_feed_has_the_flips_found_in_every_listing(con, monkeypatch):  # noqa: F811
    """2026-12-22, the product review: flips came only from listings pulled with your own API keys, which players don't have"""
    own, feed, at, PF = _off_the_feed(con, monkeypatch, [(5, 150), (3, 200), (30, 290)])
    f = O.flips(con, None, 0.2, dep_min=100)
    assert f["at"] == at and [x["item"] for x in f["list"]] == [TIN]
    assert {k: f["list"][0][k] for k in ("qty", "max", "cost", "sell")} == {"qty": 8, "max": 200, "cost": 1350, "sell": 289}
    assert f["list"][0]["profit"] == pytest.approx(own["list"][0]["profit"], abs=1)
    # the real deposit counts, which the producer couldn't know: one that eats the profit isn't a flip
    monkeypatch.setattr(O, "_vendor_sell", lambda c, a: lambda i: 100000)
    assert O.flips(con, None, 0.2, dep_min=100)["list"] == []
    monkeypatch.undo()
    # none from another house, a day later, or an older feed
    assert PF.flips_for(feed, 115, now=at) == {} and PF.flips_for(feed, 114, now=at + PF.FLIP_MAX_AGE + 1) == {}
    assert PF.flips_for({"houses": {"114": {"at": at}}}, 114, now=at) == {}
    assert O.flips(con, None, 0.2)["at"] is None


def test_the_feeds_flips_leave_out_what_you_have_listed_and_rows_that_make_no_sense(con, monkeypatch):  # noqa: F811
    own, feed, at, PF = _off_the_feed(con, monkeypatch, [(5, 150), (3, 200), (30, 290)])
    con.execute("INSERT INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status) VALUES ('Tarn Ember', 1, ?, 5, 150, 'active')", (TIN,))
    assert O.flips(con, None, 0.2)["list"] == []
    good = feed["houses"]["114"]["flips"][0]
    bad = [good[:-1], ["x"] + good[1:], [TIN, 0] + good[2:], [TIN, 5, 300, 1500, 200, 50, 9.0, 0], "x", None]
    feed["houses"]["114"]["flips"] = bad + [good]
    assert len(PF.flips_for(feed, 114, now=at)["list"]) == 1


def test_the_feed_carries_each_houses_flips(con, monkeypatch):  # noqa: F811
    from wowgold import pricefeed as PF
    monkeypatch.setattr(PF, "house_flips", lambda c, h, r: [[TIN, 5, 150, 750, 289, 500, 9.0, 0]])
    _commodity_ah(con, [(5, 150), (30, 290)])
    feed = PF.build(con, [{"id": 114, "name": "Horde Auction House"}], "us")
    assert feed["houses"]["114"]["flips"] and feed["flipFields"][0] == "item"


def test_a_cheap_price_with_a_slightly_dearer_one_behind_it_is_still_a_flip(con):  # noqa: F811
    """2026-12-22, the product review: 34 listed at 39c, one at 45c, the next at 90c, sold for 84c: the look stopped at the
    first price, which would resell under the second"""
    _commodity_ah(con, [(5, 150), (2, 151), (1, 160), (30, 290)])
    f = O.flips(con, None, 0.2, dep_min=100)["list"]
    assert [(x["qty"], x["max"], x["cost"], x["sell"]) for x in f] == [(8, 160, 1212, 289)]
    # each price just behind the last, up to one too dear to resell: none is a flip
    con.execute("DELETE FROM ah_last_listings")
    con.executemany("INSERT INTO ah_last_listings VALUES (114, 'commodities', ?, ?, 1, ?, 'LONG')", [(i, TIN, 150 + i) for i in range(140)])
    assert O.flips(con, None, 0.2, dep_min=100)["list"] == []


def test_snipe_looks_past_a_cheap_price_with_a_slightly_dearer_one_behind_it():
    L, ns, _ = boot()
    L.execute(SNIPE_AH)
    L.execute("""MOCK.ah[2771] = { { unitPrice = 39, quantity = 34 }, { unitPrice = 45, quantity = 1 }, { unitPrice = 90, quantity = 26 } }""")
    deal = L.eval("function(ns, budget) return (ns.SnipeDeal({ item = 2771, sell = 84, dl = 2, cap = 60, maxPay = 60 }, budget)) end")
    d = deal(ns, 10000)
    assert (int(d.qty), int(d.max), int(d.cost), int(d.sell)) == (35, 45, 34 * 39 + 45, 84)
    assert deal(ns, 34 * 39) is None or int(deal(ns, 34 * 39).max) == 39


def test_your_own_expired_auctions_count_in_what_a_craft_loses(con, monkeypatch):  # noqa: F811
    # 15 Heavy Bronze Maces sold and 56 expired in a week, and the climb made more at the region's 38%
    import wowgold.addon as AD
    monkeypatch.setattr(AD, "deposit_model", lambda *a: (0.2, 0, "test"))
    plain = O.unit_deposits_lost(con, None, {1: 0.376}, {1: 2741})(1)
    con.executemany("INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES ('Tarn', ?, 1, 1, 1, ?, ?)",
                    [(f"k{n}", "sold" if n < 15 else "expired", 9000 if n < 15 else None) for n in range(71)])
    mine = O.unit_deposits_lost(con, None, {1: 0.376}, {1: 2741})(1)
    assert mine > 1.8 * plain and mine == pytest.approx(O.deposits_lost(548.2, (15 + 3.76) / 81))
    assert O.unit_deposits_lost(con, None, {2: 0.5}, {2: 1000})(2) == pytest.approx(200)      # (none of your own: the region's)


def test_a_house_with_no_price_history_still_gets_its_data(con, addons, monkeypatch):  # noqa: F811
    """2026-12-23, the advice review: a companion's first day (or a PC back after days away) has no trends, and the whole
    export stopped on a name set only where there are some"""
    import pandas as pd
    _commodity_ah(con, [(5, 150), (3, 200), (30, 290)])
    monkeypatch.setattr(W.A, "trends", lambda con, min_days=2: pd.DataFrame())
    d = W.build_data(con, addons, {"Tarn Ember": {}})
    assert d["items"] and not [f for f in d["plan"]["flags"] if "Risen" in f]


def test_a_brand_new_companion_writes_its_data(tmp_path):
    # its first minute: no prices, no characters, nothing learned (2026-12-23, the advice review: an export that stopped on
    # a table with nothing in it was seen only on a copy of a real player's data)
    from wowgold import analytics as A
    from wowgold.db import connect
    con = connect(tmp_path / "new.sqlite")
    for chars in ({}, {"Tarn Ember": {}}):
        with A.run_cache():
            d = W.build_data(con, str(tmp_path), chars)
        assert "plan" in d and W.prices_body(con)
