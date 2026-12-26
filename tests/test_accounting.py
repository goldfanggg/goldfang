"""Accounting.lua (2026-11-15): every purchase whatever window made it, and
vendor sales, logged by Goldfang itself; the pipeline uses them once TSM stops recording."""
import pandas as pd

from wowgold import analytics as A
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, con  # noqa: F401

SETUP = """
ERR_ITEM_NOT_FOUND = "Item not found"
MOCK.timers = {}
C_Timer.After = function(_, fn) table.insert(MOCK.timers, fn) end
C_AuctionHouse = {
  StartCommoditiesPurchase = function() end, ConfirmCommoditiesPurchase = function() end, PlaceBid = function() end,
  GetNumItemSearchResults = function() return #MOCK.results end,
  GetItemSearchResultInfo = function(_, i) return MOCK.results[i] end,
}
MOCK.results = {}
MOCK.merchant = { [3] = { id = 3857, price = 500, stack = 1 } }
GetMerchantItemLink = function(i) return MOCK.merchant[i] and ('|Hitem:' .. MOCK.merchant[i].id .. '::|h') end
C_MerchantFrame = { GetItemInfo = function(i) local m = MOCK.merchant[i]; if m then return { price = m.price, stackCount = m.stack, numAvailable = -1 } end end }
BuyMerchantItem = function() end
C_Container.UseContainerItem = function() end
"""


def boot():
    L, ns = load_addon(None, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def purchases(L):
    return [(p.i, p.q, p.u, p.s) for p in (L.globals().GoldfangDB.purchases or {}).values()]


def test_commodity_bought_in_another_window_is_logged_once_it_goes_through():
    L, ns = boot()
    L.execute("""C_AuctionHouse.StartCommoditiesPurchase(2772, 20)
      MOCK.fire('COMMODITY_PRICE_UPDATED', 310, 6200)
      C_AuctionHouse.ConfirmCommoditiesPurchase(2772, 20)""")
    assert purchases(L) == []                                   # not until the game says it went through
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    assert purchases(L) == [(2772, 20, 310, "ah")]
    # a failed one isn't logged
    L.execute("""C_AuctionHouse.StartCommoditiesPurchase(2772, 5); MOCK.fire('COMMODITY_PRICE_UPDATED', 320, 1600)
      C_AuctionHouse.ConfirmCommoditiesPurchase(2772, 5); MOCK.fire('COMMODITY_PURCHASE_FAILED')
      MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')""")
    assert len(purchases(L)) == 1


def test_a_buyout_of_one_auction_is_logged_and_a_failed_one_is_not():
    L, ns = boot()
    L.execute("""MOCK.results = { { auctionID = 77, buyoutAmount = 25000, quantity = 1, itemKey = { itemID = 13287 } },
                                  { auctionID = 78, buyoutAmount = 40000, quantity = 2, itemKey = { itemID = 2589 } } }
      MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 13287 })
      MOCK.gametime = 100
      C_AuctionHouse.PlaceBid(77, 25000)
      MOCK.gametime = 104; MOCK.timers[#MOCK.timers]()""")
    assert purchases(L) == [(13287, 1, 25000, "ah")]
    L.execute("""MOCK.gametime = 200
      C_AuctionHouse.PlaceBid(78, 40000)
      MOCK.fire('UI_ERROR_MESSAGE', 0, 'Item not found')   -- the AH's own answer: that buyout failed
      MOCK.gametime = 204; MOCK.timers[#MOCK.timers]()
      C_AuctionHouse.PlaceBid(77, 100)          -- a bid, not the buyout: you may not win it""")
    assert len(purchases(L)) == 1


def test_vendor_sales_and_buys_in_the_default_merchant_window():
    L, ns = boot()
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.Merchant)
      C_Container.GetContainerItemInfo = function() return { itemID = 2589, stackCount = 10 } end
      C_Item.GetItemInfo = function(id) if id == 2589 then return 'Linen Cloth', nil, 1, 1, 1, 'x', 'y', 20, '', 1, 13 end end
      MOCK.money = 10000
      C_Container.UseContainerItem(0, 1)
      MOCK.money = 10130; MOCK.fire('PLAYER_MONEY')
      -- a Coal bought in the default window: logged when it reaches your bags
      BuyMerchantItem(3, 2)
      MOCK.counts[3857] = 2; MOCK.fire('BAG_UPDATE_DELAYED')""")
    db = L.globals().GoldfangDB
    vs = list(db.vendorSales.values())
    assert [(v.i, v.q, v.m) for v in vs] == [(2589, 10, 130)]
    assert purchases(L) == [(3857, 2, 500, "merchant")]      # not a vendor flip: not a resale
    assert not ns.IsResaleBuy("merchant") and not ns.IsResaleBuy("ah") and ns.IsResaleBuy("flip")


def test_after_tsm_stops_recording_goldfangs_records_carry_on(con):  # noqa: F811
    # TSM recorded until T0 + 100; Goldfang's purchases and mailbox sales after that fill in (before it: TSM has them)
    for t in ("tsm_sales", "tsm_buys", "tsm_expired", "tsm_cancelled"):
        con.execute(f"DELETE FROM {t}")
    con.execute("INSERT INTO tsm_buys VALUES ('r', 'i:2772', 1, 20, 300, 'x', 'Tarn Ember', ?, 'Auction', 0, 0)", (T0,))
    con.execute("INSERT INTO tsm_sales VALUES ('r', 'i:2772', 1, 20, 400, 'y', 'Tarn Ember', ?, 'Auction', 0, 0)", (T0 + 100,))
    con.executemany("INSERT INTO addon_purchases (character, t, item_id, qty, unit, source) VALUES (?,?,?,?,?,?)",
                    [("Tarn Ember", T0, 2772, 20, 300, "ah"),            # the same buy TSM has: not twice
                     ("Tarn Ember", T0 + 500, 2772, 10, 310, "flip")])
    con.executemany("INSERT INTO addon_outcomes VALUES (?,?,?,?,?,?,?)",
                    [("Tarn Ember", "k1", T0 + 900, 2772, 10, "sold", 3800), ("Tarn Ember", "k2", T0 + 950, 2589, 5, "expired", None)])
    con.execute("INSERT INTO addon_vendor_sales VALUES ('Tarn Ember', ?, 2589, 10, 130)", (T0 + 990,))
    tx = A.tsm_transactions(con)
    b, s = tx["tsm_buys"], tx["tsm_sales"]
    assert sorted(zip(b["time"], b["quantity"], b["price"])) == [(T0, 20, 300), (T0 + 500, 10, 310)]
    assert (T0 + 900, 10, 380, "Auction") in set(zip(s["time"], s["quantity"], s["price"], s["source"]))
    assert (T0 + 990, 10, 13, "Vendor") in set(zip(s["time"], s["quantity"], s["price"], s["source"]))
    assert list(tx["tsm_expired"]["item_id"]) == [2589]
    assert not A.tsm_transactions(con, goldfang=False)["tsm_buys"]["time"].isin([T0 + 500]).any()



def test_two_quick_buyouts_and_a_junk_seller_are_all_logged():
    # 2026-11-15 review: one pending slot kept only the second buyout, and one sale slot only one of several sales
    L, ns = boot()
    L.execute("""MOCK.results = { { auctionID = 77, buyoutAmount = 25000, quantity = 1, itemKey = { itemID = 13287 } },
                                  { auctionID = 78, buyoutAmount = 40000, quantity = 2, itemKey = { itemID = 2589 } } }
      MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 13287 })
      MOCK.gametime = 100; C_AuctionHouse.PlaceBid(77, 25000)
      MOCK.gametime = 101; C_AuctionHouse.PlaceBid(78, 40000)
      MOCK.fire('UI_ERROR_MESSAGE', 0, 'You are too far away')   -- unrelated: drops nothing
      MOCK.gametime = 105; for _, fn in ipairs(MOCK.timers) do fn() end""")
    assert sorted(purchases(L)) == [(2589, 2, 20000, "ah"), (13287, 1, 25000, "ah")]
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.Merchant)
      local bag = { [1] = { itemID = 2589, stackCount = 10 }, [2] = { itemID = 2592, stackCount = 1 } }
      C_Container.GetContainerItemInfo = function(_, slot) return bag[slot] end
      C_Item.GetItemInfo = function(id) local v = ({ [2589] = 13, [2592] = 500 })[id]; if v then return 'x', nil, 1, 1, 1, 'x', 'y', 20, '', 1, v end end
      MOCK.money = 10000; MOCK.fire('PLAYER_MONEY')
      C_Container.UseContainerItem(0, 1); C_Container.UseContainerItem(0, 2)
      MOCK.money = 10630; MOCK.fire('PLAYER_MONEY')""")
    vs = [(v.i, v.q, v.m) for v in L.globals().GoldfangDB.vendorSales.values()]
    assert vs == [(2589, 10, 130), (2592, 1, 500)]


def test_the_cheapest_other_listing_counts_stacks_not_only_single_items():
    """2026-12-14, the owner's Golden Rods: 54 at 27s 50c and other stacks under his own 34s 97c singles; Goldfang said
    "cheapest other 34s 97c" and posted there: "why am I posting rods at this price if the floor is a lot lower?\""""
    L, ns = boot()
    L.execute("""MOCK.results = {
      { auctionID = 1, buyoutAmount = 2750, quantity = 54, itemKey = { itemID = 15869 }, owners = { 'Someone' } },
      { auctionID = 2, buyoutAmount = 2797, quantity = 5, itemKey = { itemID = 15869 }, owners = { 'Other' } },
      { auctionID = 3, buyoutAmount = 3497, quantity = 1, itemKey = { itemID = 15869 }, owners = { 'player' }, containsOwnerItem = true } }""")
    assert ns.LowestItem(L.eval("{ itemID = 15869 }")) == 2750


def test_what_you_paid_on_one_ruleset_is_no_floor_on_another():
    L, ns = boot()
    L.execute("""local ns = ...
      ns.Ruleset = function() return 'Normal' end
      ns.RecordBought(2772, 1000, 1, 'flip')
      ns.db.bought[2840] = { unit = 1000, t = time() }      -- (saved before rulesets were told apart: anyone's, so a floor for all)
      ns.Ruleset = function() return 'PvP' end
      ns.RecordBought(2589, 500000, 1, 'flip')""", ns)
    assert ns.Floor(2589) is not None and ns.Floor(2772) is None and ns.CostFloor(2772) is None
    assert ns.CostFloor(2840) is not None
    L.execute("local ns = ...; ns.Ruleset = function() return 'Normal' end;", ns)
    assert ns.Floor(2589) is None and ns.Floor(2772) is not None and ns.CostFloor(2840) is not None


def test_old_buys_and_dips_go_at_login():
    L, ns = load_addon(None, setup=SETUP)
    L.execute("""local day = 86400
      GoldfangDB = { bought = { [1] = { unit = 5, t = MOCK.now - day }, [2] = { unit = 5, t = MOCK.now - 20 * day },
        ['PvP:3'] = { unit = 5, t = MOCK.now - 20 * day } }, dips = { [1] = MOCK.now - day, [2] = MOCK.now - 30 * day } }
      MOCK.fire('ADDON_LOADED', 'Goldfang')""")
    assert set(L.eval("GoldfangDB.bought").keys()) == {1} and set(L.eval("GoldfangDB.dips").keys()) == {1}


def test_a_newer_cheaper_buy_leaves_an_old_buys_floor_on_every_ruleset():
    # 2026-12-22, a review: a 10g buy saved before rulesets were told apart, then a 10s one: the floor fell a hundredfold
    L, ns = boot()
    L.execute("""local ns = ...
      RS = 'PvP'; ns.Ruleset = function() return RS end
      ns.db.bought = { [2840] = { unit = 100000, t = time() - 3 * 86400 } }""", ns)
    before = ns.CostFloor(2840)
    ns.RecordBought(2840, 1000, 1, "flip")                  # on PvP
    assert ns.CostFloor(2840) == before
    L.execute("RS = 'Normal'")
    ns.RecordBought(2840, 1000, 1, "flip")                  # and on Normal, whose entry the old one was
    assert ns.CostFloor(2840) == before
    L.execute("RS = 'PvP'")
    assert ns.CostFloor(2840) == before
    # past its 14 days it counts no more: what was paid since does
    L.execute("local ns = ...; local t = time; time = function() return t() + 12 * 86400 end", ns)
    assert ns.Bought(2840).unit == 1000
