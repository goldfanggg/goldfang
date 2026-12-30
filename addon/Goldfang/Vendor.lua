-- What Goldfang does at a merchant whether or not its panel is open: that the window's open, what the merchant charges and
-- has written down, and what you buy logged once it's in your bags. The panel is VendorPanel.lua's.
local _, ns = ...

local merchantOpen = false
local secret = ns.Secret
function ns.VendorOpen() return merchantOpen end   -- (Bags.lua: a click sells only at a vendor)

-- How many of `qty` go in whole stacks from your bags: a click sells a stack ("Vendor instead: Copper Bar x1", of 20).
function ns.WholeStacks(item, qty)
	local n = 0
	for bag = 0, 4 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = ns.BagSlot(bag, slot)
			local k = info and info.itemID == item and not info.isBound and (info.stackCount or 1) or 0
			if n + k <= qty then n = n + k end
		end
	end
	return n
end

-- A merchant item: id, price, stack size, how many are left (-1 = unlimited). As other addons read it on Forever:
-- C_MerchantFrame.GetItemInfo, the item ID from the item link.
local function merchantItem(i)   -- also ns.MerchantItem (Accounting.lua)
	local link = GetMerchantItemLink and GetMerchantItemLink(i)
	local id = type(link) == "string" and not secret(link) and tonumber(link:match("item:(%d+)"))
	local price, stack, available
	if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
		local info = C_MerchantFrame.GetItemInfo(i)
		if info then price, stack, available = info.price, info.stackCount, info.numAvailable end
	end
	return id, price, stack, available
end
ns.MerchantItem = merchantItem

-- the NPC id of the merchant you're talking to, from its GUID (Creature-0-server-instance-zone-npcID-spawn)
local function npcID()
	local g = UnitGUID and UnitGUID("npc")
	if type(g) ~= "string" or secret(g) then return nil end
	return tonumber(g:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
end
ns.MerchantNpc = npcID

-- What this merchant charges, written down for the companion (2026-12-15, the owner: "yes build the vendor price check";
-- Blizzard changed vendor prices on 2026-12-07 without a word in the notes): GoldfangDB.merchantSeen[item] =
-- "price:stack:time:npc", the price as shown to you (your reputation's discount in it). One visit's items share a time,
-- so the companion can tell the visit's discount from a changed price (wowgold.vendorcheck). Items that cost honor or
-- tokens are left out. Read-only: the merchant's list, nothing bought.
local function noteSeen()
	if not (merchantOpen and ns.db and GetMerchantNumItems) then return end
	ns.db.merchantSeen = ns.db.merchantSeen or {}
	local seen, t, npc = ns.db.merchantSeen, time(), npcID() or 0
	-- and what this one has (2026-12-23, the owner: "can we get the same kind of data but pulled from forever?"; who sells
	-- what was Classic's): GoldfangDB.vendorStock[npc] = "time:all;item,item=most,...", most: of limited stock, the most
	-- you've seen it have (0: sold out each time). all 1: its whole list, 0: your class filter hid some, or it wasn't
	-- all read yet. On your PC only (wowgold.vendorcheck.stock)
	ns.db.vendorStock = ns.db.vendorStock or {}
	local was, list = ns.db.vendorStock[npc] or "", {}
	local all = GetMerchantFilter == nil or GetMerchantFilter() == (LE_LOOT_FILTER_ALL or 1)
	for i = 1, GetMerchantNumItems() or 0 do
		local id, price, stack, left = merchantItem(i)
		if not id then all = false
		elseif type(left) == "number" and not secret(left) and left >= 0 then
			local before = tonumber((";" .. was .. ","):match("[;,]" .. id .. "=(%d+),")) or 0
			list[#list + 1] = id .. "=" .. math.max(left, before)
		else list[#list + 1] = tostring(id) end
		local extra = GetMerchantItemCostInfo and GetMerchantItemCostInfo(i)
		if id and type(price) == "number" and not secret(price) and price > 0 and not (type(extra) == "number" and extra > 0) then
			seen[id] = string.format("%d:%d:%d:%d", price, (type(stack) == "number" and stack > 0) and stack or 1, t, npc)
		end
	end
	if npc > 0 and #list > 0 then
		ns.db.vendorStock[npc] = string.format("%d:%d;%s", t, all and 1 or 0, table.concat(list, ","))
	end
end

-- A purchase is logged once its items reach your bags (2026-11-14 review: bags full or sold out logged a buy that
-- never happened): {item, before (count held), unit, qty, source, t}
local pendingBuys = {}
local function held(item) return (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(item, true, false, true, true)) or 0 end
local function expectBuy(item, unit, qty, source)
	pendingBuys[#pendingBuys + 1] = { item = item, before = held(item), unit = unit, qty = qty, source = source, t = GetTime() }
end
local function settleBuys()
	for i = #pendingBuys, 1, -1 do
		local b = pendingBuys[i]
		local got = math.min(b.qty, held(b.item) - b.before)
		if got > 0 then
			if ns.RecordBought then ns.RecordBought(b.item, b.unit, got, b.source) end
			table.remove(pendingBuys, i)
		elseif GetTime() - b.t > 10 then
			table.remove(pendingBuys, i)   -- it didn't happen
		end
	end
end
ns.ExpectVendorBuy = expectBuy   -- Accounting.lua: buys made in the default merchant window

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "BAG_UPDATE_DELAYED",
	"MERCHANT_UPDATE" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, kind)
	if not ns.db then return end
	if event == "BAG_UPDATE_DELAYED" and #pendingBuys > 0 then settleBuys() end
	local T = Enum and Enum.PlayerInteractionType
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" or event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		if not T or kind ~= T.Merchant then return end
		merchantOpen = event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"
		if merchantOpen and C_Timer then C_Timer.After(1, function() pcall(noteSeen) end) end   -- (its list filled in)
		if merchantOpen then
			if ns.db.settings.vendorPanel ~= false then ns.VendorShow() end
		elseif ns.VendorClosed then ns.VendorClosed() end
	elseif merchantOpen and ns.VendorChanged then ns.VendorChanged()
	end
end)
