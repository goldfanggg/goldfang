-- Goldfang accounting (2026-11-15: the owner asked for purchase records in the app): every purchase, whatever window made it
-- (the default AH, another AH addon or Goldfang's own panel), and what you sell to vendors. Auction sales, expiries and
-- cancels come from your mailbox (Outcomes.lua), which sees every auction even when it ended while you were offline.
--
-- Read-only: post-hooks on the purchase calls (they see every purchase, whichever window made it) note what was bought and at what price; nothing is called,
-- clicked or bought by these. A purchase is logged only once the game confirms it (an AH addon may log on the call).
-- Sources: Goldfang's AH panel says why (plan / flip / snipe / reset / hold); other AH windows are "ah", the default
-- merchant window "merchant" (neither is a resale: ns.IsResaleBuy).
local _, ns = ...

local function secret(v) return issecretvalue and issecretvalue(v) end
local function ok(v) return v ~= nil and not secret(v) end

-- why the next purchase of an item was made (Goldfang's AH panel); else "ah"
local reasons = {}
-- expect: what the panel expected it to resell for, a unit (the advice scorecard checks it against the sale)
function ns.SetBuyReason(itemID, reason, expect) reasons[itemID] = { r = reason, e = expect, t = GetTime() } end
local function reason(itemID)
	local x = reasons[itemID]
	reasons[itemID] = nil
	if x and GetTime() - x.t < 120 then return x.r, x.e end
	return "ah"
end

-- the game's answers that mean an AH buyout didn't happen (as the AH addons read them)
local BUY_FAILED = {}
for _, k in ipairs({ "ERR_ITEM_NOT_FOUND", "ERR_NOT_ENOUGH_MONEY", "ERR_AUCTION_HIGHER_BID", "ERR_AUCTION_BID_OWN",
	"ERR_AUCTION_DATABASE_ERROR", "ERR_ITEM_MAX_COUNT" }) do
	if type(_G[k]) == "string" then BUY_FAILED[_G[k]] = true end
end

-- ---------------------------------------------------------------- AH: commodities (stackable trade goods)
local quote, pendingC   -- the last price quote; the commodity purchase confirmed and waiting for the game's answer
if C_AuctionHouse and hooksecurefunc then
	if C_AuctionHouse.StartCommoditiesPurchase then
		hooksecurefunc(C_AuctionHouse, "StartCommoditiesPurchase", function(itemID, qty)
			if ok(itemID) and ok(qty) then quote = { item = itemID, qty = qty } end
		end)
	end
	if C_AuctionHouse.ConfirmCommoditiesPurchase then
		hooksecurefunc(C_AuctionHouse, "ConfirmCommoditiesPurchase", function(itemID, qty)
			if not (ok(itemID) and ok(qty)) then return end
			local unit = quote and quote.item == itemID and quote.unit
			local why, expect = reason(itemID)
			pendingC = unit and { item = itemID, qty = qty, unit = unit, why = why, expect = expect } or nil
		end)
	end
end

-- ---------------------------------------------------------------- AH: other items (one auction at a time)
-- auction id -> {item, qty, buyout} from the search results the AH shows you, so a buyout can be priced
local auctions, nAuctions = {}, 0
local pendingI = {}   -- buyouts waiting: {id, item, qty, unit, why, t}, oldest first
local function noteResults(itemKey)
	if not (itemKey and C_AuctionHouse.GetNumItemSearchResults and C_AuctionHouse.GetItemSearchResultInfo) then return end
	local n = C_AuctionHouse.GetNumItemSearchResults(itemKey) or 0
	for i = 1, n do
		local info = C_AuctionHouse.GetItemSearchResultInfo(itemKey, i)
		if info and ok(info.auctionID) and ok(info.buyoutAmount) and info.itemKey and ok(info.itemKey.itemID) then
			if not auctions[info.auctionID] then nAuctions = nAuctions + 1 end
			auctions[info.auctionID] = { item = info.itemKey.itemID, qty = info.quantity or 1, buyout = info.buyoutAmount }
		end
	end
	if nAuctions > 2000 then auctions, nAuctions = {}, 0 end
end
local function settleBuyouts()
	local now = GetTime()
	while pendingI[1] and now - pendingI[1].t >= 2.9 do   -- no failure came back for it: it went through
		local p = table.remove(pendingI, 1)
		if ns.RecordBought then ns.RecordBought(p.item, p.unit, p.qty, p.why, p.expect) end
	end
end
if C_AuctionHouse and C_AuctionHouse.PlaceBid and hooksecurefunc then
	hooksecurefunc(C_AuctionHouse, "PlaceBid", function(auctionID, amount)
		local a = ok(auctionID) and auctions[auctionID]
		if a and ok(amount) and amount == a.buyout then   -- a buyout (bids are left alone: you may not win them)
			local why, expect = reason(a.item)
			pendingI[#pendingI + 1] = { id = auctionID, item = a.item, qty = a.qty, unit = a.buyout / math.max(a.qty, 1),
				why = why, expect = expect, t = GetTime() }
			C_Timer.After(3, settleBuyouts)
		end
	end)
end

-- ---------------------------------------------------------------- vendors
-- buys in the default merchant window (Goldfang's Vendor panel logs its own on arrival: ns.vendorPanelBuying)
local merchantOpen = false
if hooksecurefunc and BuyMerchantItem then
	hooksecurefunc("BuyMerchantItem", function(index, qty)
		if ns.vendorPanelBuying or not ok(index) or not ns.MerchantItem then return end
		local id, price, stack = ns.MerchantItem(index)
		if ok(id) and ok(price) and price > 0 and ns.ExpectVendorBuy then
			stack = (ok(stack) and stack > 0) and stack or 1
			local n = (ok(qty) and qty) or stack
			ns.ExpectVendorBuy(id, price / stack, n, "merchant")
		end
	end)
end
-- sales to a vendor: queued as they're made, logged as their money arrives (a junk seller sells many in one go)
local sales = {}
if hooksecurefunc and C_Container and C_Container.UseContainerItem then
	hooksecurefunc(C_Container, "UseContainerItem", function(bag, slot)
		if not merchantOpen then return end
		local info = C_Container.GetContainerItemInfo(bag, slot)
		if not (info and ok(info.itemID)) then return end
		local each = ns.VendorPrice and ns.VendorPrice(info.itemID)
		if each and each > 0 then
			local qty = info.stackCount or 1
			sales[#sales + 1] = { item = info.itemID, qty = qty, expect = each * qty, t = GetTime() }
		end
	end)
end
local lastMoney
local function onMoney()
	local m = GetMoney()
	local d = lastMoney and (m - lastMoney) or 0
	lastMoney = m
	local now = GetTime()
	while sales[1] and now - sales[1].t > 5 do table.remove(sales, 1) end   -- never sold (no money came for it)
	if d <= 0 or not ns.db then return end
	-- the money that came in pays for the oldest sales first
	while sales[1] and d >= sales[1].expect - 1 do
		local s = table.remove(sales, 1)
		d = d - s.expect
		ns.db.vendorSales = ns.db.vendorSales or {}
		table.insert(ns.db.vendorSales, { t = time(), c = ns.CharKey(), i = s.item, q = s.qty, m = s.expect })
	end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "COMMODITY_PRICE_UPDATED", "COMMODITY_PURCHASE_SUCCEEDED", "COMMODITY_PURCHASE_FAILED", "ITEM_SEARCH_RESULTS_UPDATED",
	"UI_ERROR_MESSAGE", "PLAYER_MONEY", "PLAYER_LOGIN", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" }) do
	pcall(f.RegisterEvent, f, e)   -- an event this client lacks must not stop the file
end
f:SetScript("OnEvent", function(_, event, a1, a2)
	if event == "COMMODITY_PRICE_UPDATED" then
		if quote and ok(a1) then quote.unit = a1 end
	elseif event == "COMMODITY_PURCHASE_SUCCEEDED" then
		local p = pendingC
		if p then
			pendingC = nil
			if ns.RecordBought then ns.RecordBought(p.item, p.unit, p.qty, p.why, p.expect) end
		end
	elseif event == "COMMODITY_PURCHASE_FAILED" then
		pendingC = nil
	elseif event == "UI_ERROR_MESSAGE" then
		-- only the AH's own "that buyout failed" answers drop the newest pending buyout
		if #pendingI > 0 and type(a2) == "string" and BUY_FAILED[a2] then table.remove(pendingI) end
	elseif event == "ITEM_SEARCH_RESULTS_UPDATED" then
		pcall(noteResults, a1)
	elseif event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" or event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		local T = Enum and Enum.PlayerInteractionType
		if T and a1 == T.Merchant then merchantOpen = event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" end
		lastMoney = GetMoney()
	elseif event == "PLAYER_LOGIN" then
		lastMoney = GetMoney()
	elseif event == "PLAYER_MONEY" then
		onMoney()
	end
end)
