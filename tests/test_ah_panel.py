"""Goldfang's own AH panel (post, cancel undercut, buy mats: one click = one AH call) and the optional
read-only TSM checks, run in Lua 5.1 against a mocked C_AuctionHouse / TSM_API."""
import re

from tests.test_addon_lua import load_addon

DATA = """
local _, ns = ...
ns.data = { generated = os.time(),
  names = { [2771] = "Tin Ore", [2836] = "Coarse Stone", [10] = "Bar", [20] = "Bracers" },
  items = { [2771] = { p = 250, fl = 200, dp = 5 }, [2836] = { p = 100, fl = 80, dp = 2 }, [20] = { p = 2000, fl = 1500, dp = 50 } },
  plan = { flags = {}, alts = {}, deposit = { rate = 0.2, source = "estimate", duration = 2 },
    crafts = { { name = "Bracers", item = 20, profit = 340, suggest = 2, who = "Tarn Ember",
                 reagents = { { item = 10, qty = 2, price = 300 } } } } } }
"""

AH = """
MOCK.ah, MOCK.owned, MOCK.calls = {}, {}, {}
local function log(...) table.insert(MOCK.calls, table.concat({ ... }, " ")) end
ItemLocation = { CreateEmpty = function()
  local l = {}
  function l:SetBagAndSlot(b, s) self.bag, self.slot = b, s end
  return l
end }
Enum.ItemCommodityStatus = { Unknown = 0, Item = 1, Commodity = 2 }
Enum.AuctionStatus = { Active = 0, Sold = 1 }
C_AuctionHouse = {
  MakeItemKey = function(id) return { itemID = id } end,
  SendSearchQuery = function(key) log("search", key.itemID) end,
  GetNumCommoditySearchResults = function(id) return #(MOCK.ah[id] or {}) end,
  GetCommoditySearchResultInfo = function(id, i) return MOCK.ah[id][i] end,
  GetNumItemSearchResults = function() return 0 end,
  GetItemCommodityStatus = function() return 2 end,
  CalculateCommodityDeposit = function(id, d, q) return q * 5 end,
  PostCommodity = function(loc, d, q, price) log("post", loc.bag, loc.slot, d, q, price) end,
  PostItem = function(loc, d, q, bid, buyout) log("postitem", q, buyout) end,
  QueryOwnedAuctions = function() log("owned") end,
  GetNumOwnedAuctions = function() return #MOCK.owned end,
  GetOwnedAuctionInfo = function(i) return MOCK.owned[i] end,
  GetCancelCost = function() return 10 end,
  CancelAuction = function(id) log("cancel", id) end,
  StartCommoditiesPurchase = function(id, q) log("quote", id, q) end,
  ConfirmCommoditiesPurchase = function(id, q) log("buy", id, q) end,
  CancelCommoditiesPurchase = function() log("cancelquote") end,
}
"""

TSM = """
TSM_API = {
  GetGroupPathByItem = function(s)
    if s == "i:2771" then return "Mats`Ore" end
    if s == "i:20" then error("TSM not ready") end
  end,
  GetCustomPriceValue = function(src, s) if src == "auctioningopmin" and s == "i:2771" then return 150 end end,
  CraftingQueueIterator = function()
    local t = { "r:1", "i:20", 3 }
    return function(tbl, i) i = i + 3; if i > #tbl then return end; return i, tbl[i - 2], tbl[i - 1], tbl[i] end, t, 0
  end,
}
"""


def strip(s):
    return re.sub(r"\|c[0-9a-f]{8}|\|r", "", s or "")


def open_ah(setup=AH, money=100000, counts="MOCK.counts[2771] = 29; MOCK.counts[2836] = 10"):
    L, ns = load_addon(DATA, setup=setup)
    L.execute(f"MOCK.money = {money}; {counts}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    label = lambda: L.execute("return GoldfangAHFrame.actionText")
    calls = lambda: list(L.globals().MOCK.calls.values())
    return L, ns, label, calls


def priced(L, ns, **levels):
    """the Buy tab's price check done (tests/test_check_prices.py has the check itself): item = [(price, how many), ...]"""
    for item, l in levels.items():
        t = ", ".join("{ %d, %d }" % x for x in l)
        L.execute("local ns = ...; ns.CheckSave(%s, { %s })" % (item.strip("i"), t), ns)


def test_post_takes_one_click_per_step_and_holds_under_the_floor():
    L, ns, label, calls = open_ah()
    assert L.execute("return GoldfangAHFrame:IsShown()") is True
    assert label() == "Check the AH price for Tin Ore x29"
    ns.AHClick()
    assert calls() == ["search 2771"]
    ns.AHClick()                                   # waiting for the AH: a second click does nothing
    assert calls() == ["search 2771"]
    L.execute("""MOCK.ah[2771] = { { unitPrice = 290, quantity = 5, numOwnerItems = 5 },     -- ours: ignored
                                   { unitPrice = 300, quantity = 20, numOwnerItems = 0 } }
                 MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)""")
    assert label() == "Post Tin Ore x29 at 2s 99c each"     # 1c under the cheapest other seller
    ns.AHClick()
    assert calls()[-1] == "post 0 1 2 29 299"               # bag 0 slot 1 (sorted ids), 24h, all 29, unit price
    L.execute("MOCK.counts[2771] = 0; MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 9001)")
    # next item: the AH is under its floor (80c), so it's held, never posted
    assert label() == "Check the AH price for Coarse Stone x10"
    ns.AHClick()
    L.execute("MOCK.ah[2836] = { { unitPrice = 70, quantity = 50, numOwnerItems = 0 } }; MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2836)")
    assert label() == "Nothing left to do here"
    assert sum(c.startswith("post") for c in calls()) == 1
    lst = strip(L.execute("return GoldfangAHFrame.list:GetText()"))
    assert "Tin Ore x29  posted" in lst and "Coarse Stone x10  hold" in lst and "under your min 80c" in lst


def test_post_price_rules():
    L, ns, *_ = open_ah()
    assert ns.AHPostPrice(2771, 201) == 200            # 1c under, exactly the floor: ok
    assert ns.AHPostPrice(2771, 200) is None           # would be under the floor: hold
    assert ns.AHPostPrice(2771, None) == 250           # nobody else selling: the market price
    L.execute("ns_items = nil")
    assert ns.AHPostPrice(9999, None) is None          # no price known: nothing to post at


def test_cancel_only_undercut_auctions_that_can_be_reposted():
    L, ns, label, calls = open_ah()
    L.execute("""MOCK.owned = { { auctionID = 55, itemKey = { itemID = 2771 }, quantity = 20, status = 0, buyoutAmount = 300 },
                                { auctionID = 56, itemKey = { itemID = 2771 }, quantity = 5, status = 0, buyoutAmount = 240 },
                                { auctionID = 57, itemKey = { itemID = 2836 }, quantity = 9, status = 1, buyoutAmount = 99 } }""")
    ns.AHTab("cancel")
    assert label() == "Load my auctions"
    ns.AHClick()
    assert calls()[-1] == "owned"
    L.execute("MOCK.fire('OWNED_AUCTIONS_UPDATED')")
    assert label() == "Check Tin Ore (2 listed)"        # the sold Coarse Stone auction isn't listed
    ns.AHClick()
    L.execute("MOCK.ah[2771] = { { unitPrice = 250, quantity = 5, numOwnerItems = 0 } }; MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)")
    # 300 is undercut and 249 is still above the 2s floor; the 240 one is already cheapest
    assert label() == "Cancel Tin Ore x20 at 3s 00c (cheapest other: 2s 50c)"
    ns.AHClick()
    assert calls()[-1] == "cancel 55"
    L.execute("MOCK.fire('AUCTION_CANCELED', 55); MOCK.fire('OWNED_AUCTIONS_UPDATED')")   # the game's own refresh keeps our place
    assert label() == "Nothing left to do here"
    assert sum(c.startswith("cancel") for c in calls()) == 1


def test_undercut_below_the_floor_is_left_alone():
    L, ns, label, calls = open_ah()
    L.execute("MOCK.owned = { { auctionID = 55, itemKey = { itemID = 2771 }, quantity = 20, status = 0, buyoutAmount = 300 } }")
    ns.AHTab("cancel")
    L.execute("MOCK.fire('OWNED_AUCTIONS_UPDATED')")   # TSM or the default UI asked: we use it
    ns.AHClick()
    L.execute("MOCK.ah[2771] = { { unitPrice = 190, quantity = 5, numOwnerItems = 0 } }; MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)")
    assert label() == "Nothing left to do here" and not any(c.startswith("cancel") for c in calls())
    assert "leave it" in strip(L.execute("return GoldfangAHFrame.list:GetText()"))


def test_buy_gets_a_price_then_buys_on_the_second_click():
    L, ns, label, calls = open_ah()
    ns.SetPlanBuy(True)   # (the plan's mats, added: Today's "Buy on the AH", 2026-12-14)
    priced(L, ns, i10=[(300, 50)], i20=[])
    ns.AHTab("buy")
    assert label() == "Get a price for Bar x4 (max 3s 60c each)"   # plan price 3s, max 120%
    ns.AHClick()
    assert calls()[-1] == "quote 10 4"
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 320, 1280)")
    assert label() == "Buy Bar x4 for 12s 80c (3s 20c each)"
    ns.AHClick()
    assert calls()[-1] == "buy 10 4"
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    assert label() == "Nothing left to do here"


def test_buy_skips_a_price_over_the_max():
    L, ns, label, calls = open_ah()
    ns.SetPlanBuy(True)   # (the plan's mats, added: Today's "Buy on the AH", 2026-12-14)
    priced(L, ns, i10=[(300, 50)], i20=[])
    ns.AHTab("buy")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 400, 1600)")
    assert calls()[-1] == "cancelquote" and label() == "Nothing left to do here"
    assert not any(c.startswith("buy") for c in calls())


def test_panel_can_be_turned_off():
    L, ns, label, calls = open_ah()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21)")
    assert L.execute("return GoldfangAHFrame:IsShown()") is False
    L.execute("SlashCmdList.GOLDFANG('ah'); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    assert L.execute("return GoldfangAHFrame:IsShown()") is False


def test_nothing_in_game_names_tsm_even_with_tsm_loaded():
    L, ns, *_ = open_ah(setup=AH + TSM)
    t = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "TSM" not in t and "Post on the AH" in t
    assert ns.TSMPostNote is None and ns.TSMQueued is None


CRAFT = """
ns.data.plan.profPlans = { ["Tarn Ember"] = { Blacksmithing = { from = 112, capNow = 150, to = 150,
  milestones = { { skill = 125, capital = 3000, net = -500, crafts = {},
    steps = { { item = 31, n = 10, from = 112, to = 118, ah = 10, sale = 900, vendor = 100, made = 1, learn = 0, reagents = { { item = 2841, qty = 2 } } },
              { item = 32, n = 40, from = 118, to = 125, ah = 40, sale = 400, vendor = 50, made = 1, learn = 0, reagents = { { item = 2771, qty = 1 } } } },
    mats = { { item = 2841, qty = 20, price = 167, make = { prof = "Mining", cost = 132, crafts = { { item = 2840 }, { item = 3576 }, { item = 2841 } },
        recipes = { { item = 2840, out = 1, inputs = { { item = 2770, qty = 1 } } }, { item = 3576, out = 1, inputs = { { item = 2771, qty = 1 } } },
                   { item = 2841, out = 2, inputs = { { item = 2840, qty = 1 }, { item = 3576, qty = 1 } } } },
               buy = { { item = 2770, per = 0.5, price = 106 }, { item = 2771, per = 0.5, price = 159 } } } },
             { item = 2771, qty = 40, price = 159 } } } } } } }
ns.data.names[2770], ns.data.names[2841], ns.data.names[2840], ns.data.names[3576] = "Copper Ore", "Bronze Bar", "Copper Bar", "Tin Bar"
"""


def test_crafting_mats_go_on_the_buy_tab_when_you_add_them():
    # 2026-11-14: "shouldn't it be on my shopping list? or have a way for me to add it to the list?"
    L, ns = load_addon(DATA + CRAFT, setup=AH)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    text = lambda: strip(L.execute("return GoldfangAHFrame.list:GetText()") or "")
    ns.AHTab("buy")
    assert "Copper Ore" not in text()
    # the Crafting tab: Bronze Bar the cheapest way (ore + smelting), Tin Ore for both crafts, minus the 29 you have
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    add = next(r for r in rows if r.get("title") == "1. Check prices, then buy on the AH")
    assert strip(add["sub"]) == "Copper Ore x10, Tin Ore x21" and add["pill"] == "add to Buy tab"
    smelt = next(r for r in rows if r.get("title") == "2. Smelt")
    assert strip(smelt["sub"]) == "Copper Bar x10, then Tin Bar x10, then Bronze Bar: 10 smelts, makes 20"
    add["onClick"](add)
    assert "Copper Ore x10" in text() and "Tin Ore x21" in text()
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    on = next(r for r in rows if r.get("pill") == "on Buy tab")
    on["onClick"](on)                                         # and off again
    assert "Copper Ore" not in text()
    # added, then the milestone is done (the game says 125): they come off by themselves
    add["onClick"](add)
    L.execute("GetProfessions = function() return 1, nil end; GetProfessionInfo = function() return 'Blacksmithing', 0, 125, 150 end")
    assert len(list(ns.CraftBuys("Tarn Ember")[0].values())) == 0


def test_bars_already_smelted_and_ore_in_the_bank_are_counted_and_not_sold():
    # 2026-11-14: bought 45 Copper + 31 Tin Ore (14 Tin in the bank), smelted 62 Bronze Bar and 14 Copper Bar; the list
    # then asked for 14 more Copper Ore. Nothing was missing: 14 Tin Ore from the bank + the 14 Copper Bars make the rest.
    L, ns = load_addon(DATA + CRAFT.replace("n = 10, from = 112", "n = 45, from = 112").replace("qty = 20, price = 167", "qty = 90, price = 167")
                       .replace("n = 40, from = 118", "n = 0, from = 118"), setup=AH)
    L.execute("""MOCK.money = 100000; MOCK.counts[2841] = 62; MOCK.counts[2840] = 14; MOCK.counts[2771] = 0; MOCK.bankcounts[2771] = 14
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    steps = [(strip(r["title"]), strip(r.get("sub") or "")) for r in rows if (r.get("title") or "")[:1].isdigit()]
    # nothing to buy: the Tin Ore from the bank, smelted with the Copper Bars you have
    assert steps[:2] == [("1. Take from the bank", "Tin Ore x14"), ("2. Smelt", "Tin Bar x14, then Bronze Bar: 14 smelts, makes 28")]
    # added: the ore you hold for it isn't offered for sale
    L.execute("MOCK.bankcounts[2771] = 0; MOCK.counts[2771] = 14")
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    sell = lambda: [x["item"] for x in ns.SellFromBags(ns.BuildPlan(100000, "Tarn Ember", L.eval("function(i) return C_Item.GetItemCount(i, true) end"))).values()]
    # (2026-12-14: your climb keeps it whether or not you've added the stretch to the Buy tab; off, only once added)
    assert 2771 not in sell()
    L.execute("GoldfangDB.settings.keepCraftMats = false"); ns.CraftKeepReset()
    assert 2771 in sell()
    ns.SetCraftBuy("Tarn Ember", "Blacksmithing", 125); ns.CraftKeepReset()
    assert 2771 not in sell()


def test_what_the_post_list_holds_is_shown_with_post_anyway():
    # (2026-12-09, the owner: five things in the bags, the panel said "Nothing left to do here", each one held for a dip
    # only in its tooltip): the held ones listed under the post list, a click posts one anyway
    data = DATA.replace("[2836] = { p = 100,", "[2836] = { dip = -0.3, p = 100,", 1)
    assert data != DATA
    L, ns = load_addon(data, setup=AH)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 0; MOCK.counts[2836] = 200; MOCK.fire('ADDON_LOADED', 'Goldfang'); "
              "MOCK.fire('PLAYER_LOGIN')")
    L.execute("""local real = nil
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)
      real = GoldfangAHFrame.rows.Set
      GoldfangAHFrame.rows.Set = function(self, items) MOCK.ahRows = items; return real(self, items) end""")
    ns.RefreshAH()
    rows = lambda: [dict(r) for r in L.execute("return MOCK.ahRows").values()]
    got = rows()
    assert L.execute("return GoldfangAHFrame.actionText") == "Nothing to post now: what's held is below"
    assert strip(got[0]["text"]) == "Nothing to post now: 1 held for a better price, below."
    assert any(r.get("header") == "Held a day for the bounce" for r in got)
    held = next(r for r in got if strip(r.get("title") or "") == "Coarse Stone x200")
    assert held["pill"] == "held" and strip(held["sub"]).startswith("Down 30% in 2 days · held about 24 h more")
    held["onClick"]()                                     # post it anyway
    assert L.execute("return GoldfangAHFrame.actionText") == "Check the AH price for Coarse Stone x200"
    assert not any(r.get("header") for r in rows())


def test_a_dip_on_a_stack_worth_under_a_gold_isnt_held():
    data = DATA.replace("[2836] = { p = 100,", "[2836] = { dip = -0.3, p = 100,", 1)
    L, ns = load_addon(data, setup=AH)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 0; MOCK.counts[2836] = 50; MOCK.fire('ADDON_LOADED', 'Goldfang'); "
              "MOCK.fire('PLAYER_LOGIN'); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    assert L.execute("return GoldfangAHFrame.actionText") == "Check the AH price for Coarse Stone x50"   # 1s x50: 50s, posted


def test_a_fresh_scan_settles_the_post_list_without_a_search_each():
    """2026-12-14, the owner: "why when I press scan prices and it completes does it not apply whether I should post or
    hold to the items in the post list? I just did a full scan and now im individually scanning for each item\""""
    L, ns = load_addon(DATA, setup=AH)
    L.execute("""MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.counts[2836] = 10
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L.execute("local ns = ...; ns.SetLive(2771, 300, time() - 60); ns.SetLive(2836, 70, time() - 60)", ns)   # a minute ago
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    label = lambda: L.execute("return GoldfangAHFrame.actionText")
    calls = lambda: list(L.globals().MOCK.calls.values())
    assert label() == "Post Tin Ore x29 at 2s 99c each"                 # no "Check the AH price" first
    assert not any(c.startswith("search") for c in calls())
    # (under your min at the scan's price: held. Here the plan itself holds the Coarse Stone back at 70c, under the list)
    t = list(ns.AHPostFromScan().values())[0]
    assert t.fromScan and int(t.price) == 299
    # a scan over 15 minutes old: checked one by one, as before
    L2, ns2 = load_addon(DATA, setup=AH)
    L2.execute("""MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.counts[2836] = 10
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L2.execute("local ns = ...; ns.SetLive(2771, 300, time() - 3600)", ns2)
    L2.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    assert L2.execute("return GoldfangAHFrame.actionText") == "Check the AH price for Tin Ore x29"


def test_the_buy_tab_holds_only_what_you_added():
    """2026-12-14, the owner: "this buy tab needs to show what I added to the buy list, for example I am only doing
    blacksmithing right now, but it's showing me mats for other professions I've not even opened yet\""""
    L, ns, label, calls = open_ah()
    ns.AHTab("buy")
    # (the gold plan's Bar: not added, so not listed; one line offers it. 2026-12-23, the advice review: the Gold page
    # said to buy it here, and here there was nothing)
    assert label() == "Pick what to buy for, below"
    assert [(o.title, o.sub) for o in ns.BuyOffers(ns.PlayerName()).values()] == [("Mats for today's crafts", "Bar x4")]
    priced(L, ns, i10=[(300, 50)], i20=[])
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    assert label() == "Get a price for Bar x4 (max 3s 60c each)"
    ns.SetPlanBuy(False)
    ns.AHTab("buy")
    assert label() == "Pick what to buy for, below"


def test_your_crafting_climb_keeps_its_mats_off_the_post_tab_and_says_so():
    """2026-12-14, the owner, his Gold Bars for Golden Rod x11 on the Post tab: only a stretch added to the Buy tab was
    kept. "I'm always scared im going to sell something I need"; "yes do all three\""""
    L, ns = load_addon(DATA, setup=AH)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.counts[2836] = 14; MOCK.fire('ADDON_LOADED', 'Goldfang'); "
              "MOCK.fire('PLAYER_LOGIN')")
    L.eval("""function(ns)
      ns.LiveProfessions = function() return { Blacksmithing = { rank = 80, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 60, milestones = {
        { skill = 75, steps = { { item = 3470, n = 9, from = 65, to = 75, reagents = { { item = 2836, qty = 2 } } } } },   -- (passed)
        { skill = 125, steps = { { item = 3478, n = 4, from = 80, to = 90, reagents = { { item = 2836, qty = 2 } } } } },
        { skill = 150, steps = { { item = 3478, n = 2, from = 125, to = 130, reagents = { { item = 2836, qty = 1 } } } } } } } } }
      ns.CraftKeepReset()
    end""")(ns)
    assert ns.CraftKeep(ns.PlayerName())[0][2836] == 10                       # 8 + 2, not the passed stretch's 18
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)
      local real = GoldfangAHFrame.rows.Set
      GoldfangAHFrame.rows.Set = function(self, items) MOCK.ahRows = items; return real(self, items) end""")
    ns.RefreshAH()
    rows = [dict(r) for r in L.execute("return MOCK.ahRows").values()]
    titles = [strip(r.get("title") or "") for r in rows]
    assert "Coarse Stone x4" in titles and "Coarse Stone x14" not in titles        # (the 4 over what the climb needs)
    i = next(i for i, r in enumerate(rows) if r.get("header") == "Kept for Blacksmithing")
    assert strip(rows[i + 1]["text"]) == "Coarse Stone 10" and rows[i]["note"] == "Details > Settings > Money and AH"
    # off: the Buy tab's stretch only, and none added
    L.execute("GoldfangDB.settings.keepCraftMats = false")
    ns.CraftKeepReset()
    assert ns.CraftKeep(ns.PlayerName())[0][2836] is None


def test_the_post_tab_says_what_waits_for_gold_for_its_deposit():
    """2026-12-24, the play review: "Nothing left to do here" beside the Gold tab's "Post Golden Rod x8", to a player whose
    gold didn't cover a deposit till a vendor had paid for their silk"""
    L, ns = load_addon(DATA, setup=AH)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.eval("function(ns) ns.Deposit = function(_, q) return q * 10, true end end")(ns)
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)
      local real = GoldfangAHFrame.rows.Set
      GoldfangAHFrame.rows.Set = function(self, items) MOCK.ahRows = items; return real(self, items) end""")

    def look(money):
        L.execute(f"MOCK.money = {money}")
        ns.AHRebuild()
        rows = [dict(r) for r in L.execute("return MOCK.ahRows").values()]
        i = next((i for i, r in enumerate(rows) if r.get("header") == "Waiting for gold"), None)
        return L.execute("return GoldfangAHFrame.actionText"), strip(rows[i + 1]["text"]) if i is not None else None, strip(rows[0].get("text") or "")
    assert look(100000)[:2] == ("Check the AH price for Tin Ore x29", None)
    assert look(5) == ("Not enough gold to post yet", "Tin Ore 29", "Your gold doesn't cover a deposit yet: these are next once it does.")
    assert look(100)[:2] == ("Check the AH price for Tin Ore x10", "Tin Ore 19")       # (part of them)


def test_the_vendor_panel_sells_what_the_gold_page_says_it_does():
    """2026-12-24, the play review: "Vendor instead: Shadow Silk x20 ... the merchant panel sells them", and the panel kept
    back the mats of every craft there is, known or not: 42 of 91 such things on the test characters"""
    L, ns, label, calls = open_ah()
    L.execute("C_Item.GetItemInfo = function(id) return 'x', nil, 1, 1, nil, nil, nil, 20, '', nil, 150, 7 end; MOCK.counts[2836] = 30")
    stone, part = L.eval("{ itemID = 2836, quality = 1, stackCount = 20 }"), L.eval("{ itemID = 2836, quality = 1, stackCount = 10 }")
    L.eval("function(ns) ns.PlanMats = function() return { [2836] = true } end end")(ns)      # (some craft takes it: none of today's)
    assert ns.VendorReason(stone) and ns.VendorReason(part)
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 1")
    L.eval("function(ns) ns.CraftKeep = function() return { [2836] = 15 }, {} end end")(ns)
    assert ns.VendorReason(stone) is None and ns.VendorReason(part)                            # (15 spare: the 10, not the 20)
    assert ns.VendorReason(part, L.eval("{ [2836] = 10 }")) is None                            # (ten of the 15 sold before it)


GEAR = AH + """
-- (the bracers are gear in bag 0 slot 1, with a random suffix: bonus 12735 or 12747, MOCK.bonus)
C_AuctionHouse.GetItemCommodityStatus = function() return 1 end
C_AuctionHouse.GetItemKeyFromItem = function(loc) return { itemID = 20, itemSuffix = MOCK.bonus } end
C_AuctionHouse.SendSearchQuery = function(key) table.insert(MOCK.calls, "search " .. key.itemID .. " " .. tostring(key.itemSuffix)) end
C_AuctionHouse.GetNumItemSearchResults = function() return #(MOCK.items or {}) end
C_AuctionHouse.GetItemSearchResultInfo = function(key, i) return MOCK.items[i] end
local info = C_Container.GetContainerItemInfo
C_Container.GetContainerItemInfo = function(bag, slot)
  local x = info(bag, slot)
  if x and x.itemID == 20 then x.hyperlink = "|Hitem:20::::::::17:1491:::1:" .. MOCK.bonus .. "::::::|h[Bracers]|h" end
  return x
end
"""


def test_gear_is_posted_by_its_own_versions_price():
    """2026-12-19, the owner: "different versions are worth different prices". A random-suffix item in your bags is
    searched for as that version (its item key), and its min goes with that version's price against the item's: the
    Bracers sell for 20s, "of the Eagle" (12735) for 40s and "of the Bear" (12747) for 10s; another seller's at 25s"""
    for bonus, want in ((12735, "hold"), (12747, "Post Bracers x1 at 24s 99c")):
        L, ns, label, calls = open_ah(setup=GEAR, counts=f"MOCK.counts[20] = 1; MOCK.bonus = {bonus}")
        L.eval('function(ns) ns.priceVars = { [20] = "12735=4000;12747=1000" } end')(ns)
        ns.AHClick()
        assert calls()[-1] == f"search 20 {bonus}"                    # (that version's listings only)
        L.execute("MOCK.items = { { buyoutAmount = 2500 } }; MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 20, itemSuffix = MOCK.bonus })")
        if want == "hold":   # (its min: 15s x 2 = 30s, over the 25s listing)
            assert "under your min 30s" in strip(L.execute("return GoldfangAHFrame.list:GetText()"))
        else:                # (its min: 15s x 0.5 = 7s 50c: under 25s, posted 1c under)
            assert label() == want


def test_a_post_of_gear_is_named_by_the_version_in_your_bags():
    """2026-12-20, the owner: the Post tab said "Robust Girdle of the Tiger" while the girdle in the bags was "of Arcane
    Protection". A post of an item sold in versions is named by the one in your bags, before and after its search, and its
    row's tooltip is that version's"""
    L, ns, label, calls = open_ah(setup=GEAR.replace("[Bracers]", "[Bracers of the Eagle]"),
                                  counts="MOCK.counts[20] = 1; MOCK.bonus = 12735")
    assert label() == "Check the AH price for Bracers of the Eagle x1"
    L.execute("""local real = GoldfangAHFrame.rows.Set
      GoldfangAHFrame.rows.Set = function(self, items) MOCK.ahRows = items; return real(self, items) end""")
    ns.RefreshAH()
    row = next(dict(r) for r in L.execute("return MOCK.ahRows").values() if "Bracers" in strip(dict(r).get("title") or ""))
    assert strip(row["title"]) == "Bracers of the Eagle x1" and "12735" in row["itemLink"]
    assert L.eval("function(ns) return ns.AHPostName({ kind = 'buy', item = 20 }) end")(ns) != "Bracers of the Eagle"


# ------------------------------------------------------------- 2026-12-22, the product review: gear in versions

TWO_VERSIONS = GEAR + """
MOCK.slots = { [1] = 12735, [2] = 12747 }
C_Container.GetContainerNumSlots = function(b) return b == 0 and 2 or 0 end
C_Container.GetContainerItemInfo = function(b, s)
  local v = b == 0 and MOCK.slots[s]
  if v then return { itemID = 20, stackCount = 1, quality = 2, isBound = false,
    hyperlink = "|Hitem:20::::::::17:1491:::1:" .. v .. "::::::|h[Bracers " .. v .. "]|h" } end
end
C_AuctionHouse.GetItemKeyFromItem = function(loc) return { itemID = 20, itemSuffix = MOCK.slots[loc.slot] } end
C_AuctionHouse.PostItem = function(loc, d, q, bid, buyout) table.insert(MOCK.calls, "postitem " .. MOCK.slots[loc.slot] .. " " .. buyout) end
"""


def test_a_scan_never_prices_gear_that_comes_in_versions():
    """the scan holds one price for an item, the cheapest of any version: a version worth 2g was ready to post at 16s"""
    L, ns = load_addon(DATA, setup=GEAR)
    L.execute("MOCK.money = 100000; MOCK.counts[20] = 1; MOCK.bonus = 12735; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.eval('function(ns) ns.priceVars = { [20] = "12735=20000;12747=1000" } end')(ns)
    ns.SetLive(20, 1600, L.eval("os.time()"))
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    assert L.execute("return GoldfangAHFrame.actionText") == "Check the AH price for Bracers x1"


def test_each_version_is_posted_at_its_own_price():
    """two of an item in two versions: the second was posted at the first one's price without a search"""
    L, ns, label, calls = open_ah(setup=TWO_VERSIONS, counts="MOCK.counts[20] = 2; MOCK.bonus = 12735")
    L.eval('function(ns) ns.priceVars = { [20] = "12735=4000;12747=20000" } end')(ns)
    ns.AHClick()
    L.execute("MOCK.items = { { buyoutAmount = 3500 } }; MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 20, itemSuffix = 12735 })")
    assert label() == "Post Bracers 12735 x1 at 34s 99c"
    ns.AHClick()
    L.execute("MOCK.slots[1] = nil; MOCK.counts[20] = 1; MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 1)")
    assert label() == "Check the AH price for Bracers 12747 x1"
    ns.AHClick()
    assert calls()[-2:] == ["postitem 12735 3499", "search 20 12747"]
    # the bags not caught up when the post went through: the click finds only the other version left, and searches for it
    L, ns, label, calls = open_ah(setup=TWO_VERSIONS, counts="MOCK.counts[20] = 2; MOCK.bonus = 12735")
    ns.AHClick()
    L.execute("MOCK.items = { { buyoutAmount = 3500 } }; MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 20, itemSuffix = 12735 })")
    ns.AHClick()
    L.execute("MOCK.counts[20] = 1; MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 1); MOCK.slots[1] = nil")
    ns.AHClick()
    assert [c for c in calls() if c.startswith("postitem")] == ["postitem 12735 3499"] and calls()[-1] == "search 20 12747"


def test_a_cheaper_version_posts_under_the_items_own_min():
    """ready at 11s 99c (its version's min is 7s 50c), then refused at the click by the item's 15s"""
    L, ns, label, calls = open_ah(setup=GEAR, counts="MOCK.counts[20] = 1; MOCK.bonus = 12747")
    L.eval('function(ns) ns.priceVars = { [20] = "12735=4000;12747=1000" } end')(ns)
    ns.AHClick()
    L.execute("MOCK.items = { { buyoutAmount = 1200 } }; MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 20, itemSuffix = 12747 })")
    ns.AHClick()
    assert calls()[-1] == "postitem 1 1199"


def test_cancel_looks_at_each_version_by_itself():
    """a 90s listing of one version was offered for cancel over a 19s one of another, its deposit lost"""
    L, ns, label, calls = open_ah(setup=GEAR, counts="MOCK.counts[20] = 0; MOCK.bonus = 1")
    L.execute("""MOCK.owned = {
      { auctionID = 1, itemKey = { itemID = 20, itemSuffix = 12747 }, buyoutAmount = 2000, quantity = 1, status = 0 },
      { auctionID = 2, itemKey = { itemID = 20, itemSuffix = 12735 }, buyoutAmount = 9000, quantity = 1, status = 0 } }""")
    ns.AHTab("cancel")
    ns.AHClick()
    L.execute("MOCK.fire('OWNED_AUCTIONS_UPDATED')")
    ns.AHClick()
    L.execute("MOCK.items = { { buyoutAmount = 1900 } }; MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 20, itemSuffix = 12747 })")
    ns.AHClick()
    L.execute("MOCK.fire('AUCTION_CANCELED', 1)")
    ns.AHClick()
    assert calls()[-2:] == ["cancel 1", "search 20 12735"]


def test_the_vendor_is_never_offered_a_dear_version_or_what_your_crafting_needs():
    L, ns, label, calls = open_ah()
    L.execute("C_Item.GetItemInfo = function(id) return 'x', nil, 1, 1, nil, nil, nil, 20, '', nil, id == 20 and 1950 or 150, 7 end")
    dear = L.eval("{ itemID = 20, quality = 2, hyperlink = '|Hitem:20::::::::17:1491:::1:12735::::::|h[Bracers]|h' }")
    stone = L.eval("{ itemID = 2836, quality = 1 }")
    L.execute("MOCK.counts[20] = 1; MOCK.counts[2836] = 1")
    assert ns.VendorReason(dear) and ns.VendorReason(stone)      # (the vendor beats what the item's price nets)
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 1")
    L.eval("function(ns) ns.CraftKeep = function() return { [2836] = 10 }, {} end; ns.priceVars = { [20] = '12735=200000' } end")(ns)
    assert ns.VendorReason(dear) is None and ns.VendorReason(stone) is None


def test_what_is_kept_stays_kept_when_the_item_sold_badly_before():
    """2026-12-22, the product review: three unsold auctions of an item, and the vendor panel offered a climb's mats, a
    20g version and a green worth more disenchanted, for the vendor's price"""
    L, ns, label, calls = open_ah()
    L.execute("C_Item.GetItemInfo = function(id) return 'x', nil, 1, 1, nil, nil, nil, 20, '', nil, id == 20 and 1950 or 150, 7 end")
    L.eval("function(ns) ns.PostVerdict = function() return 'vendor', 0.25 end; ns.SellStats = function() return 4, 1 end end")(ns)
    dear = L.eval("{ itemID = 20, quality = 2, hyperlink = '|Hitem:20::::::::17:1491:::1:12735::::::|h[Bracers]|h' }")
    stone = L.eval("{ itemID = 2836, quality = 1 }")
    L.execute("MOCK.counts[20] = 1; MOCK.counts[2836] = 1")
    assert ns.VendorReason(dear) == "sold 1 of 4 on the AH" == ns.VendorReason(stone)
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 1")
    L.eval("function(ns) ns.CraftKeep = function() return { [2836] = 10 }, {} end; ns.priceVars = { [20] = '12735=200000' } end")(ns)
    assert ns.VendorReason(dear) is None and ns.VendorReason(stone) is None
    L.eval("function(ns) ns.priceVars = { [20] = '12735=300' } end")(ns)       # (a version worth less than the vendor pays)
    assert ns.VendorReason(dear) == "sold 1 of 4 on the AH"
    L.eval("function(ns) ns.HasEnchanter = function() return true end; ns.DisenchantValue = function() return 5000 end end")(ns)
    assert ns.VendorReason(dear) is None


def test_two_climbs_using_one_mat_keep_both_lots():
    """2026-12-22, the product review: 200 Linen for Tailoring and 100 for First Aid kept 200"""
    L, ns = load_addon(DATA, setup=AH)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.eval("""function(ns)
      local function climb(qty) return { from = 1, milestones = { { skill = 75,
        steps = { { item = 1, n = qty, from = 1, to = 75, reagents = { { item = 2589, qty = 1 } } } } } } } end
      ns.LiveProfessions = function() return {} end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Tailoring = climb(200), ["First Aid"] = climb(100) } }
      ns.CraftKeepReset()
    end""")(ns)
    assert ns.CraftKeep(ns.PlayerName())[0][2589] == 300


def test_buying_shows_the_price_you_pay_and_never_the_same_mats_twice():
    """2026-12-22, the product review of the clicks that spend gold"""
    L, ns, label, calls = open_ah()
    priced(L, ns, i10=[(300, 50)], i20=[])
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    ns.AHClick()
    ns.AHSkip()                                                 # (the price on its way doesn't say whose it is)
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 320, 1280)")
    assert strip(label()) == "Buy Bar x4 for 12s 80c (3s 20c each)"
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 340, 1360)")   # (it changed before the click)
    assert strip(label()).startswith("Get a price for Bar x4") and "cancelquote" not in calls()   # (it may be another window's)
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 340, 1360)")
    assert strip(label()) == "Buy Bar x4 for 13s 60c (3s 40c each)"
    ns.AHTab("post")                                            # (changed while another tab shows)
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 900, 3600)")
    ns.AHTab("buy")
    assert strip(label()).startswith("Get a price for Bar x4") and "buy 10 4" not in calls()
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 320, 1280)")
    ns.AHClick()
    ns.AHRebuild()                                              # (Refresh before the auction house has answered)
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    assert "Bar" not in strip(label() or "")
    again = "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)"
    L.execute(again)
    ns.AHTab("buy")
    assert "Bar" not in strip(label() or ""), "still in the mail"
    L.execute("Enum.PlayerInteractionType.MailInfo = 17; MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 17); MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 17); " + again)
    ns.AHTab("buy")
    assert strip(label()).startswith("Get a price for Bar x4")   # (the mailbox opened and none came: needed again)


def test_no_reset_into_a_bait_listing():
    L, ns, label, calls = open_ah()
    ns.AHClick()
    L.execute("MOCK.ah[2771] = { { unitPrice = 250, quantity = 1 }, { unitPrice = 5000, quantity = 1 }, { unitPrice = 900000, quantity = 1 } }; "
              "MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)")
    assert strip(label()) == "Post Tin Ore x29 at 2s 49c each"


def test_never_posted_under_what_a_vendor_pays():
    L, ns, label, calls = open_ah()
    L.execute("C_Item.GetItemInfo = function() return 'x', nil, 1, 1, 1, '', '', 20, '', 1, 95 end")
    assert ns.AHPostPrice(9999, 2) is None and ns.AHPostPrice(9999, 101) == 100
    assert ns.AHPostPrice(2771, 251) == 250                      # (its own min is higher)
    assert ns.AHPostPrice(9999, None) is None                    # (no other seller, no price known: held, not at the vendor's)


def test_your_other_characters_listings_arent_competitors():
    L, ns, label, calls = open_ah()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 210, quantity = 5, containsAccountItem = true, totalNumberOfOwners = 1 },
      { unitPrice = 230, quantity = 5, containsAccountItem = true, totalNumberOfOwners = 2 }, { unitPrice = 250, quantity = 9 } }""")
    assert ns.LowestCommodity(2771) == 230                       # (one shared with another seller still counts)


# ---------------------------------------------------------------- the AH that stops answering (2026-12-30 in game)

STUCK = AH + """
MOCK.ready = true
C_AuctionHouse.IsThrottledMessageSystemReady = function() return MOCK.ready end
C_AuctionHouse.SendSearchQuery = function(key, sorts, apart)
  log("search", key.itemID, #sorts, sorts[1] and sorts[1].sortOrder or "-", tostring(apart)) end
"""


def _status(L): return strip(L.execute("return GoldfangAHFrame.status:GetText()"))



def test_a_search_is_asked_as_the_games_own_window_asks():      # ("your own apart", true, was never answered)
    L, ns, label, calls = open_ah(setup=STUCK)
    ns.AHClick()
    assert calls() == ["search 2771 0 - false"]


# an item the game hasn't loaded yet: a search for it goes unanswered and blocks every one after it (2026-12-30 in game)
LOADS = STUCK + """
MOCK.loaded, MOCK.later = {}, {}
GetTime = function() return MOCK.gametime end; MOCK.gametime = 1000
C_Timer.After = function(s, fn) table.insert(MOCK.later, { MOCK.gametime + s, fn }) end
MOCK.pass = function(to)
  while MOCK.gametime < to do
    MOCK.gametime = MOCK.gametime + 0.1
    local due, rest = {}, {}
    for _, x in ipairs(MOCK.later) do table.insert(x[1] <= MOCK.gametime and due or rest, x) end
    MOCK.later = rest
    for _, x in ipairs(due) do x[2]() end
  end
end
C_AuctionHouse.GetItemKeyInfo = function(key) return MOCK.loaded[key.itemID] end
"""


def test_a_search_waits_till_the_game_has_loaded_the_item():
    L, ns, label, calls = open_ah(setup=LOADS)
    ns.AHClick()
    L.execute("MOCK.pass(1001)")
    assert calls() == []                                                # (asked for, not there yet)
    L.execute("MOCK.loaded[2771] = { isCommodity = true }; MOCK.pass(1002)")
    assert calls() == ["search 2771 0 - false"]                         # a commodity: no order; and once only
    L.execute("MOCK.pass(1004)")
    assert len(calls()) == 1


def test_gear_is_asked_for_by_buyout():
    L, ns, label, calls = open_ah(setup=LOADS)
    L.execute("MOCK.loaded[2771] = { isCommodity = false, isEquipment = true }")
    ns.AHClick()
    assert calls() == ["search 2771 2 4 false"]


def test_an_item_that_never_loads_is_never_searched_and_isnt_a_stuck_ah():
    L, ns, label, calls = open_ah(setup=LOADS)
    ns.AHClick()
    L.execute("MOCK.ready = false; MOCK.pass(1030)")
    assert calls() == [] and "stopped answering" not in _status(L)
    L.execute("MOCK.ready = true"); ns.RefreshAH()
    assert label().startswith("Check the AH price")                     # (the button works again)


def test_closing_the_ah_drops_a_search_still_waiting():
    L, ns, label, calls = open_ah(setup=LOADS)
    ns.AHClick()
    ns.AHClosed()
    L.execute("MOCK.loaded[2771] = { isCommodity = true }; MOCK.pass(1005)")
    assert calls() == []


def test_an_ah_that_no_longer_answers_is_said_and_nothing_more_is_asked():
    L, ns, label, calls = open_ah(setup=STUCK)
    L.execute("GetTime = function() return MOCK.gametime end; MOCK.gametime = 1000")
    ns.AHClick()
    L.execute("MOCK.ready = false; MOCK.gametime = 1012")
    ns.RefreshAH()
    assert "stopped answering" not in _status(L)                        # (slow, so far)
    L.execute("MOCK.gametime = 1021")
    ns.RefreshAH()
    assert "stopped answering" in _status(L) and "Log out" in _status(L)
    assert label() == "The auction house isn't answering"
    ns.AHClick()
    assert len(calls()) == 1
    # it answers after all: as before
    L.execute("MOCK.ready = true; MOCK.fire('AUCTION_HOUSE_THROTTLED_MESSAGE_RESPONSE_RECEIVED')")
    assert "stopped answering" not in _status(L) and label().startswith("Check the AH price")


def test_a_client_that_always_says_not_ready_isnt_taken_for_a_stuck_ah():
    L, ns, label, calls = open_ah(setup=STUCK)
    L.execute("GetTime = function() return MOCK.gametime end; MOCK.gametime = 1000; MOCK.ready = false")
    L.execute("MOCK.gametime = 1100")
    ns.RefreshAH()
    assert "stopped answering" not in _status(L)                        # (nothing asked)
    ns.AHClick()
    L.execute("""MOCK.gametime = 1105; MOCK.ah[2771] = { { unitPrice = 300, quantity = 20, numOwnerItems = 0 } }
                 MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771); MOCK.gametime = 1200""")
    ns.RefreshAH()
    assert "stopped answering" not in _status(L) and label().startswith("Post Tin Ore")
