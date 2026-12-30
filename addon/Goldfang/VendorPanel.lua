-- Goldfang merchant panel: at a vendor, what in your bags a vendor pays more for than the AH would net you, and
-- anything this vendor sells that resells on the AH (vendor flips from the pipeline).
--
-- One click = one action: each click of the button sells one stack to the vendor or buys one item. Nothing runs by
-- itself. It only sells while the merchant window is open (otherwise the game would *use* the item), and only:
--   * junk (grey items), or
--   * unbound items the AH won't pay for: your own auctions of it keep expiring (ns.PostVerdict), or the vendor price
--     beats what an AH post nets on average after the cut and the deposits you'd lose to expiries (ns.AHNet).
-- Never: soulbound non-junk items, things you use (food, potions, tools: the pipeline's "ns" flag), reagents your plan
-- crafts with. Sold something by mistake? The vendor's Buyback tab has it.
-- (never kept as text, ns.LaterFile, though it's seldom opened: the game blocks searching, posting, canceling, buying
-- and sending mail from code that came through loadstring; 2026-12-30, 0.29.147's panel stuck the whole AH that way)
local _, ns = ...
local GOLD, GREY, GREEN, WHITE = "|cffd4af37", "|cff9d9d9d", "|cff40c040", "|cffffffff"
local TITLE_H = 22

local panel
local tasks = {}       -- { kind = "sell" | "buy", ... } in click order
local skipped = {}     -- item -> true for this merchant visit

local secret = ns.Secret
local function name(item) return ns.ItemName(item) end
local merchantItem = ns.MerchantItem

-- Why a vendor is the better buyer for this bag slot, or nil to keep it. What's spare is what the Gold page has as spare
-- (ns.SpareInBags): it said "Vendor instead: Shadow Silk x20, the merchant panel sells them", and the panel kept back the
-- mats of every craft there is, known or not. (taken: {item = how many of it the stacks before this one sell). 2026-12-24,
-- the play review)
local planAt, planHere
function ns.VendorReason(info, taken)
	local id = info and info.itemID
	if not id or info.hasNoValue then return nil end
	local vendor = ns.VendorPrice(id)
	if not vendor or vendor <= 0 or ns.IsKept(id) then return nil end
	if info.quality == 0 then return "junk" end
	if info.isBound then return nil end
	if ns.QuestNeedsItem and ns.QuestNeedsItem(id) then return nil end   -- (a quest in your log or soon on your route wants it)
	local it = ns.data and ns.data.items and ns.data.items[id]
	if not it or it.ns then return nil end
	-- (what's kept is kept, however the item sold before: the auction history's "vendor" came first and passed these by,
	-- so a climb's mats and a 20g version of an item went on the sell button. 2026-12-22, the product review)
	-- (worth more disenchanted, and one of your characters can: kept for them. Disenchant.lua, 2026-12-21)
	local de = ns.DisenchantValue and ns.HasEnchanter and ns.HasEnchanter() and ns.DisenchantValue(id)
	if de and de > vendor then return nil end
	-- (gear by its own version's price: a 20g one of an item whose versions go for silver was offered to the vendor)
	local verdict, rate = ns.PostVerdict(id)
	local own = ns.VariantPrice and ns.VariantPrice(id, info.hyperlink)
	local price = own or it.p
	local net = price and ns.AHNet(id, price, rate)
	if verdict ~= "vendor" and not (net and ns.VendorIsBest(id, price, 1, rate)) then return nil end
	if not planHere or planAt ~= GetTime() then
		local ok, plan = pcall(ns.BuildPlan, GetMoney(), ns.PlayerName())
		planAt, planHere = GetTime(), ok and plan or {}
	end
	local spare = ns.SpareInBags(id, planHere, (ns.TradableBagCounts and ns.TradableBagCounts() or {})[id] or info.stackCount or 1)
	if (taken and taken[id] or 0) + (info.stackCount or 1) > spare then return nil end   -- (a stack sells whole)
	if verdict == "vendor" and not (own and net and net > vendor) then
		local tries, sold = ns.SellStats(id)
		return string.format("sold %d of %d on the AH", sold, tries)
	end
	if net and ns.VendorIsBest(id, price, spare, rate) then
		-- ("Worth more at the vendor" over "the AH nets ~50s 05c", for 50s: 2026-12-23, the advice review)
		return net > vendor and string.format("the AH pays only ~%s more each, not worth the posting", ns.Money(net - vendor))
			or "the AH nets ~" .. ns.Money(math.max(0, net))
	end
	return nil
end

-- vendor flips this merchant sells but has none of right now (limited stock: one at a time, restocked on a timer)
local soldOut = {}
-- ...and those it asks too much for now to resell: { item, price }
local dear = {}
local FLIP_PROFIT, FLIP_MARGIN = 100, 0.25   -- (the companion lists them from 50% over the price it knew: opportunities.vendor_flips)

-- what today's crafts need from a vendor, the Gold page's "Buy from a trade supplies vendor": as it was when the merchant
-- opened, less what's come in since. (2026-12-23, the panel check: ten Simple Wood on the Gold page, and nothing said at the
-- vendor who has them. Worked out once a visit: the plan is too much for each sale's bag update)
local planWants = {}
local function count(item) return (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(item, true, false, true, true)) or 0 end
local function planNeeds()
	planWants = {}
	local ok, plan = pcall(function() return ns.BuildPlan(GetMoney(), ns.PlayerName()) end)
	for _, b in ipairs(ok and plan and plan.buy or {}) do
		if b.vendor and (b.qty or 0) > 0 then planWants[b.item] = { qty = b.qty, had = count(b.item) } end
	end
end

local function build()
	tasks, soldOut, dear = {}, {}, {}
	if not ns.VendorOpen() then return end
	-- sell: one task per bag slot, biggest value first
	local sells, taken = {}, {}
	planHere = nil
	for bag = 0, 4 do
		for slot = 1, (C_Container.GetContainerNumSlots(bag) or 0) do
			local info = C_Container.GetContainerItemInfo(bag, slot)
			local why = info and not skipped[info.itemID] and ns.VendorReason(info, taken)
			if why then
				local n = info.stackCount or 1
				taken[info.itemID] = (taken[info.itemID] or 0) + n
				sells[#sells + 1] = { kind = "sell", bag = bag, slot = slot, item = info.itemID, qty = n,
					value = n * (ns.VendorPrice(info.itemID) or 0), why = why }
			end
		end
	end
	table.sort(sells, function(a, b) return a.value > b.value end)
	-- buy first: mats your crafting still needs that this merchant sells (Weak Flux for Blacksmithing), as many as needed
	local needs = ns.CraftVendorNeeds and ns.CraftVendorNeeds(ns.PlayerName()) or {}
	for id, w in pairs(planWants) do
		local left = w.qty - math.max(0, count(id) - w.had)
		if left > 0 then
			needs[id] = { qty = left + (needs[id] and needs[id].qty or 0), prof = needs[id] and needs[id].prof or "today's crafts" }
		end
	end
	if GetMerchantNumItems then
		for i = 1, GetMerchantNumItems() or 0 do
			local id, price, stack, available = merchantItem(i)
			local need = id and needs[id]
			if need and not skipped[id] and available ~= 0 and price and not secret(price) and price > 0 then
				stack = math.max(stack or 1, 1)
				-- one click = one purchase: up to a stack's worth (GetMerchantItemMaxStack), or one bundle of `stack`
				local max = (stack == 1 and GetMerchantItemMaxStack and GetMerchantItemMaxStack(i)) or 1
				local units = stack == 1 and math.min(need.qty, math.max(max or 1, 1)) or 1
				if available and available > 0 then units = math.min(units, available) end
				-- (as many as you can pay for: with 50c for twenty threads it offered none. 2026-12-23, the panel check)
				if stack == 1 then units = math.max(1, math.min(units, math.floor(GetMoney() / price))) end
				local cost = price * (stack == 1 and units or 1)
				if cost <= GetMoney() then
					tasks[#tasks + 1] = { kind = "mats", index = i, item = id, price = price, qty = stack == 1 and units or stack,
						units = units, cost = cost, need = need.qty, prof = need.prof }
				end
			end
		end
	end
	-- buy: this merchant's items that are vendor flips
	local flips = {}
	for _, v in ipairs(ns.VendorFlipList()) do flips[v.item] = v end
	local listed = {}
	if GetMerchantNumItems then
		for i = 1, GetMerchantNumItems() or 0 do
			local id, price, qty, available = merchantItem(i)
			local v = id and flips[id]
			if id then listed[id] = true end
			if v and available == 0 then
				soldOut[#soldOut + 1] = id
			elseif v and not skipped[id] then
				if price and not secret(price) and price > 0 then
					-- (by the price it asks now: the companion's profit is from the one it knew. 2026-12-23, the panel check)
					local n = math.max(qty or 1, 1)
					local profit = v.buy and (v.profit + v.buy) * n - price or v.profit
					if profit < math.max(FLIP_PROFIT, FLIP_MARGIN * price) then
						dear[#dear + 1] = { item = id, price = price }
					elseif price <= GetMoney() then
						tasks[#tasks + 1] = { kind = "buy", index = i, item = id, price = price, qty = qty or 1, sell = v.sell,
							profit = math.floor(profit), available = available }
					end
				end
			end
		end
	end
	-- a limited-stock item that's sold out isn't in the merchant's list at all: this is its vendor, but it's not there
	local here = ns.MerchantNpc()
	for _, v in ipairs(ns.VendorFlipList()) do
		if here and not listed[v.item] then
			for _, w in ipairs(v.where or {}) do
				if w.npc == here then soldOut[#soldOut + 1] = v.item; break end
			end
		end
	end
	for _, t in ipairs(sells) do tasks[#tasks + 1] = t end
	if #soldOut > 0 and ns.db then   -- (the Gold page leaves it a while: ns.VendorFlipWaits)
		local now, out = time(), {}
		for id, t in pairs(ns.db.vendorOut or {}) do if now - t < 86400 then out[id] = t end end
		for _, id in ipairs(soldOut) do out[id] = now end
		ns.db.vendorOut = out
	end
end

local function label(t)
	if not t then return nil end
	if t.kind == "buy" then
		return string.format("Buy %s for %s (AH ~%s)", name(t.item), ns.Money(t.price), ns.Money(t.sell))
	end
	if t.kind == "mats" then
		return string.format("Buy %s x%d for %s (for %s)", name(t.item), t.qty, ns.Money(t.cost), t.prof)
	end
	return string.format("Sell %s x%d for %s", name(t.item), t.qty, ns.Money(t.value))
end

function ns.VendorClick()
	local t = tasks[1]
	if not (t and ns.VendorOpen()) then return end
	if t.kind == "sell" then
		-- the slot must still hold what we listed: never sell (or use) anything else
		local info = C_Container.GetContainerItemInfo(t.bag, t.slot)
		if info and info.itemID == t.item and ns.VendorReason(info) then
			C_Container.UseContainerItem(t.bag, t.slot)
		end
	elseif t.kind == "mats" then
		-- the slot must still be the mat we listed, at the price we showed
		local id, price = merchantItem(t.index)
		if id == t.item and price == t.price and t.cost <= GetMoney() then
			-- a bundle (several items per purchase): one purchase, no count (the count would be read as items)
			ns.vendorPanelBuying = true   -- logged here on arrival, so Accounting.lua's hook leaves it
			if t.qty ~= t.units then BuyMerchantItem(t.index) else BuyMerchantItem(t.index, t.units) end
			ns.vendorPanelBuying = nil
			ns.ExpectVendorBuy(t.item, t.cost / math.max(t.qty, 1), t.qty, "plan")
		end
		-- the rest (more than a stack) comes back when your bags update
	elseif t.kind == "buy" then
		if merchantItem(t.index) == t.item and t.price <= GetMoney() then
			ns.vendorPanelBuying = true
			BuyMerchantItem(t.index, 1)
			ns.vendorPanelBuying = nil
			ns.ExpectVendorBuy(t.item, t.price / math.max(t.qty, 1), math.max(t.qty, 1), "vendor")
			skipped[t.item] = true   -- one at a time: limited stock, and the pipeline sized it for one
		end
	end
	table.remove(tasks, 1)
	ns.RefreshVendor()
end

function ns.VendorSkip()
	local t = tasks[1]
	if t then skipped[t.item] = true end
	build()
	ns.RefreshVendor()
end

local function listText()
	local out, sellTotal, n = {}, 0, 0
	for i, t in ipairs(tasks) do
		if t.kind == "sell" then sellTotal = sellTotal + t.value end
		if i <= 10 then
			local line = t.kind == "mats"
				and string.format("%sBuy|r %s%s x%d|r %s  %s(for %s)|r", GREEN, i == 1 and WHITE or GREY, name(t.item), t.qty, ns.Money(t.cost), GREY, t.prof)
				or t.kind == "buy"
				and string.format("%sBuy|r %s%s|r %s  %s(AH ~%s, +%s)|r", GREEN, i == 1 and WHITE or GREY, name(t.item), ns.Money(t.price),
					GREY, ns.Money(t.sell), ns.Money(t.profit))
				or string.format("%s%s|r x%d  %s  %s%s|r", i == 1 and WHITE or GREY, name(t.item), t.qty, ns.Money(t.value), GREY, t.why)
			out[#out + 1] = line
		else
			n = n + 1
		end
	end
	if n > 0 then out[#out + 1] = string.format("%s+ %d more|r", GREY, n) end
	for _, id in ipairs(soldOut) do
		out[#out + 1] = string.format("%s%s is sold out right now (one in stock, restocks over time)|r", GREY, name(id))
	end
	local keep = ns.BagsForAHText and ns.BagsForAHText(3)
	if keep then out[#out + 1] = GREY .. "Keep for the AH: " .. keep .. "|r"
	elseif #out == 0 then out[1] = GREY .. "Nothing here: keep the rest for the AH." .. "|r" end
	if sellTotal > 0 then
		table.insert(out, 1, string.format("%sBetter sold here than posted: %s|r", GREY, ns.Money(sellTotal)))
	end
	return table.concat(out, "\n")
end

-- rows: what you'd buy (vendor flips) and sell, biggest first; the next click's row highlighted
local function rows()
	local items, total = {}, 0
	for _, t in ipairs(tasks) do if t.kind == "sell" then total = total + t.value end end
	if total > 0 then
		items[#items + 1] = { text = "Not worth posting on the AH: a vendor pays " .. ns.UI.Coin(total, true) .. " for these. Anything sold by mistake is in the vendor's Buyback tab." }
	end
	for i, t in ipairs(tasks) do
		if i > 30 then break end
		if t.kind == "mats" then
			items[#items + 1] = { item = t.item, title = string.format("Buy %s x%d", name(t.item), t.qty),
				sub = t.need > t.qty and string.format("For %s: %d needed, up to a stack per click", t.prof == "today's crafts" and t.prof or "your " .. t.prof, t.need)
					or t.prof == "today's crafts" and "For today's crafts on the Gold page"
					or string.format("For your %s (Details > Professions > Crafting)", t.prof),
				value = ns.UI.Coin(t.cost, true), pill = "crafting", pillStyle = "info", selected = i == 1, showItem = true }
		elseif t.kind == "buy" then
			items[#items + 1] = { item = t.item, title = "Buy " .. name(t.item), sub = string.format("Resells ~%s on the AH", ns.UI.Plain(ns.Money(t.sell))),
				value = "|cff5fbf5f+" .. ns.UI.Coin(t.profit, true) .. "|r", pill = "flip", pillStyle = "good", selected = i == 1, showItem = true }
		else
			items[#items + 1] = { item = t.item, title = string.format("%s x%d", name(t.item), t.qty), sub = t.why, value = ns.UI.Coin(t.value, true),
				pill = t.why == "junk" and "junk" or "sell", pillStyle = t.why == "junk" and "mute" or "warn", selected = i == 1, showItem = true }
		end
	end
	for _, id in ipairs(soldOut) do
		items[#items + 1] = { item = id, title = name(id) .. " is sold out", sub = "One in stock at a time; it restocks over time. Check again when you pass.",
			pill = "sold out", pillStyle = "mute", dim = true, showItem = true }
	end
	for _, x in ipairs(dear) do
		items[#items + 1] = { item = x.item, title = name(x.item), sub = "This vendor asks too much for it now to resell it at a profit.",
			value = ns.UI.Coin(x.price, true), pill = "leave it", pillStyle = "mute", dim = true, showItem = true }
	end
	-- what to keep for the auction house (Bags.lua): not sold here, worth more there
	local keep = ns.BagsForAHText and ns.BagsForAHText(3)
	if keep then
		items[#items + 1] = { text = "|cffd9aa45Keep for the AH:|r " .. keep .. "." }
	elseif #items == 0 then
		items[1] = { text = "Nothing here: keep the rest for the AH." }
	end
	return items
end

local function Build()
	local UI = ns.UI
	panel = CreateFrame("Frame", "GoldfangVendorFrame", UIParent, "BackdropTemplate")
	panel:SetSize(360, 320)
	panel:SetFrameStrata("HIGH")
	panel:SetClampedToScreen(true)
	panel:SetMovable(true)
	panel:EnableMouse(true)
	UI.Flat(panel)
	-- (the big "g" over its corner, as every Goldfang window: 2026-11-27, the owner)
	local bar = UI.TitleBar(panel, "Goldfang Vendor", nil, true)
	local close = UI.TextButton(bar, "x", function() panel:Hide() end)
	close:SetPoint("RIGHT", -2, 0)

	local action = UI.ActionButton(panel, function() ns.VendorClick() end)
	action:SetPoint("TOPLEFT", 10, -(TITLE_H + 10))
	action:SetPoint("TOPRIGHT", -10, -(TITLE_H + 10))
	panel.action = action
	local skip = UI.TextButton(panel, "Skip", function() ns.VendorSkip() end)
	skip:SetPoint("TOPLEFT", action, "BOTTOMLEFT", -4, -4)

	local scroll, child = UI.ScrollArea(panel)
	panel.scroll = scroll
	scroll:SetPoint("TOPLEFT", skip, "BOTTOMLEFT", 4, -6)
	scroll:SetPoint("BOTTOMRIGHT", -1, 6)
	panel.child, panel.rows = child, UI.List(child)
	-- the same list as text (hidden): what the tests read
	local list = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	list:Hide()
	panel.list = list
	panel:Hide()
end

function ns.RefreshVendor()
	if not panel or not panel:IsShown() then return end
	local t = tasks[1]
	panel.actionText = label(t) or (#soldOut > 0 and (name(soldOut[1]) .. " is sold out right now")) or "Nothing to sell or buy here"
	panel.action:SetText(panel.actionText)
	panel.action:SetUsable(t ~= nil and ns.VendorOpen())
	panel.list:SetText(listText())
	panel.scroll:FitChild(349)
	panel.rows:Set(rows())
end

-- the merchant's window opened, closed, or your bags or its stock changed (Vendor.lua)
function ns.VendorShow()
	skipped = {}
	planNeeds()
	build()
	if #tasks == 0 then   -- nothing to sell or buy here: no panel in the way (2026-11-15 review)
		if panel then panel:Hide() end
		return
	end
	if not panel then Build() end
	panel:ClearAllPoints()
	if MerchantFrame and MerchantFrame:IsShown() then
		panel:SetPoint("TOPLEFT", MerchantFrame, "TOPRIGHT", 4, 0)
	else
		panel:SetPoint("LEFT", UIParent, "CENTER", 120, 60)
	end
	panel:Show()
	ns.RefreshVendor()
end
ns.VendorClosed = function()
	if not panel then return end
	tasks = {}
	panel:Hide()
end
ns.VendorChanged = function()
	if not (panel and panel:IsShown()) then return end
	build()   -- a sale or purchase changed your bags or the vendor's stock
	ns.RefreshVendor()
end

