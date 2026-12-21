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
    add = next(r for r in rows if r.get("title") == "1. Buy on the AH")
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
    assert len(list(ns.CraftBuys("Tarn Ember").values())) == 0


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
    assert label() == "Nothing left to do here"                     # (the gold plan's Bar: not added)
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    assert label() == "Get a price for Bar x4 (max 3s 60c each)"
    ns.SetPlanBuy(False)
    ns.AHTab("buy")
    assert label() == "Nothing left to do here"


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
