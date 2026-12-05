-- The least valuable thing in your bags (2026-11-27: the owner asked Goldfang to suggest the least valuable item and give
-- a quick way to delete it, a shift-click on the button or similar, worked out by value for any item, not only greys:
-- "I imagine you could calculate the lowest value/useless items regardless of grey or not").
--
-- Each stack's worth is the better of what a vendor pays and what it fetches on the AH where it really sells (the
-- plan's price for an item sold every day, else Prices.lua's with a sale a day, after the cut): a stack of Linen Cloth
-- can be worth less than a grey. Left out whatever its worth: quest items and anything a quest in your log or on the
-- guide's route still needs (objectives, the items needed first), items that start a quest, your hearthstone,
-- profession tools, bags and keys, reagents (your class's, your plan's crafts, your professions'), food, drink and
-- potions, things the companion marks as used, and gear: soulbound gear that isn't grey (it could be an upgrade, so it's
-- never suggested), and unbound gear unless it's a lower item level than what you wear there. Something with no sell
-- price is only suggested when it's grey. Greys first when worth the same.
--
-- The Next box shows it when your bags are nearly full (ns.BAGS_AT free slots, Visit.lua) or always with /gf bags.
-- Nothing happens without your click: a click at a vendor sells it; a shift-click deletes a grey, and anything better
-- takes a second shift-click within a few seconds, the first naming what it'll delete (2026-11-29, the security pass:
-- the game's DeleteCursorItem asks nothing, so one stray shift-click lost a stack of mats or a green for good); a plain
-- click away from a vendor does nothing but say so.
local _, ns = ...

local function secret(v) return issecretvalue and issecretvalue(v) end
local CONFIRM_SECS, armed = 5, nil   -- (a delete of anything better than grey: the second shift-click, BagsClick)

-- profession tools and the like, kept whatever they're worth (Classic's ids)
local TOOLS = {
	[6948] = true,   -- Hearthstone
	[2901] = true, [7005] = true, [5956] = true, [6219] = true, [10498] = true, [9149] = true, [5060] = true,
	[4471] = true, [6256] = true, [6365] = true, [6366] = true, [6367] = true, [12225] = true, [19022] = true,
	[19970] = true, [6218] = true, [6339] = true, [11130] = true, [11145] = true, [16207] = true,
}
-- item classes (GetItemInfo's 12th): kept unless grey
local KEEP_CLASS = { [0] = "food, drink and potions", [1] = "bags", [5] = "reagents", [6] = "ammo", [11] = "quivers",
	[12] = "quest items", [13] = "keys" }
-- where gear goes: the slots it'd replace (INVTYPE -> inventory slots)
local SLOTS = {
	INVTYPE_HEAD = { 1 }, INVTYPE_NECK = { 2 }, INVTYPE_SHOULDER = { 3 }, INVTYPE_BODY = { 4 }, INVTYPE_CHEST = { 5 },
	INVTYPE_ROBE = { 5 }, INVTYPE_WAIST = { 6 }, INVTYPE_LEGS = { 7 }, INVTYPE_FEET = { 8 }, INVTYPE_WRIST = { 9 },
	INVTYPE_HAND = { 10 }, INVTYPE_FINGER = { 11, 12 }, INVTYPE_TRINKET = { 13, 14 }, INVTYPE_CLOAK = { 15 },
	INVTYPE_WEAPON = { 16, 17 }, INVTYPE_SHIELD = { 17 }, INVTYPE_2HWEAPON = { 16 }, INVTYPE_WEAPONMAINHAND = { 16 },
	INVTYPE_WEAPONOFFHAND = { 17 }, INVTYPE_HOLDABLE = { 17 }, INVTYPE_RANGED = { 18 }, INVTYPE_THROWN = { 18 },
	INVTYPE_RANGEDRIGHT = { 18 }, INVTYPE_RELIC = { 18 }, INVTYPE_TABARD = { 19 },
}

local function info(id)
	local get = (C_Item and C_Item.GetItemInfo) or GetItemInfo
	if not get then return nil end
	return get(id)
end

-- the items quests still need: your log's (objectives and the items needed first) and the guide's route steps yours now
local function questNeeds()
	local out = {}
	local function addQuest(q)
		local Q = ns.Quest and ns.Quest(q)
		if not Q then return end
		for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do out[iid] = true end
		for _, iid in ipairs(Q.need or {}) do out[iid] = true end
	end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do addQuest(e.id) end
	local seen = {}
	for _, t in ipairs(ns.GuideTodo and ns.GuideTodo() or {}) do
		local q = t.st and t.st.q
		if q and q > 0 and not seen[q] then seen[q] = true; addQuest(q) end
	end
	return out
end

-- what your plan and professions use: the crafts' reagents, what your professions hold back, the vendor mats they need,
-- what the plan mails to an alt
local function planNeeds()
	local out = {}
	for _, c in ipairs(ns.data and ns.data.plan and ns.data.plan.crafts or {}) do
		for _, r in ipairs(c.reagents or {}) do out[r.item] = true end
	end
	local me = ns.PlayerName and ns.PlayerName()
	if me then
		local ok, res = pcall(function() return ns.CraftReserved and ns.CraftReserved(me) end)
		for id in pairs(ok and res or {}) do out[id] = true end
		ok, res = pcall(function() return ns.CraftVendorNeeds and ns.CraftVendorNeeds(me) end)
		for id in pairs(ok and res or {}) do out[id] = true end
		local ap = ns.data and ns.data.plan and ns.data.plan.altPlans and ns.data.plan.altPlans[me]
		for _, x in ipairs(ap and ap.todo or {}) do if x.item then out[x.item] = true end end
	end
	return out
end

-- the lowest item level you wear in any of slots (nil when one is empty or can't be read: then nothing's worse)
local function wornLevel(slots)
	local low
	for _, s in ipairs(slots) do
		local link = GetInventoryItemLink and GetInventoryItemLink("player", s)
		if not link or secret(link) then return nil end
		local lvl = select(4, info(link))
		if type(lvl) ~= "number" then return nil end
		low = math.min(low or lvl, lvl)
	end
	return low
end

-- what one sells for on the AH, after the cut, where it really sells (a sale a day or more), else 0
local function ahUnit(id)
	local it = ns.data and ns.data.items and ns.data.items[id]
	if it and it.p and (it.s or 0) >= 1 and not it.xp then return it.p * 0.95 end
	local p = ns.PriceInfo and ns.PriceInfo(id)
	if p and p.price and (p.spd or 0) >= 1 and p.xp ~= 1 then return p.price * 0.95 end
	return 0
end

-- why an item in your bags is kept whatever it's worth, or nil (it can be suggested)
local function kept(bag, slot, c, quest, plan)
	local id = c.itemID
	if TOOLS[id] then return "a tool" end
	local grey = c.quality == 0
	local q = C_Container.GetContainerItemQuestInfo and C_Container.GetContainerItemQuestInfo(bag, slot)
	if q and (q.isQuestItem or q.questID) then return "a quest item" end
	if quest[id] then return "a quest needs it" end
	local _, _, _, ilvl, _, _, _, _, equip, _, sell, classID = info(id)
	-- (the game hasn't loaded what it is yet, just after login: kept until it has, rather than judged blind)
	if classID == nil then return "not loaded yet" end
	if KEEP_CLASS[classID] and not grey then return KEEP_CLASS[classID] end
	if classID == 12 or classID == 13 or classID == 1 or classID == 11 then return KEEP_CLASS[classID] end
	if plan[id] then return "your plan uses it" end
	local it = ns.data and ns.data.items and ns.data.items[id]
	if it and it.ns and not grey then return "you use it" end
	if (c.hasNoValue or not (ns.VendorPrice and ns.VendorPrice(id) or (type(sell) == "number" and sell > 0))) and not grey then
		return "no sell price"
	end
	local slots = equip and SLOTS[equip]
	if slots and not grey then
		if c.isBound then return "soulbound gear" end
		local worn = wornLevel(slots)
		if not (worn and type(ilvl) == "number" and ilvl < worn) then return "gear you might wear" end
	end
	return nil
end

-- the least valuable stack in your bags: { bag, slot, item, count, value, grey } or nil
function ns.LeastWorth()
	local C = C_Container
	if not (C and C.GetContainerNumSlots and C.GetContainerItemInfo) then return nil end
	local quest, plan = questNeeds(), planNeeds()
	local best
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, C.GetContainerNumSlots(bag) or 0 do
			local c = C.GetContainerItemInfo(bag, slot)
			local id = c and c.itemID
			if id and not secret(id) and not secret(c.stackCount) and not c.isLocked and not kept(bag, slot, c, quest, plan) then
				local n = c.stackCount or 1
				local unit = math.max((ns.VendorPrice and ns.VendorPrice(id)) or 0, ahUnit(id))
				local x = { bag = bag, slot = slot, item = id, count = n, value = math.floor(unit * n + 0.5), grey = c.quality == 0 }
				if not best or x.value < best.value or (x.value == best.value and x.grey and not best.grey) then best = x end
			end
		end
	end
	return best
end

-- what in your bags is worth taking to the auction house (2026-11-29, the owner: "work on all" of the gold-while-
-- levelling ideas: "sell these here" and "keep for the AH, worth about X", and an AH stop in a city): unbound stacks
-- that sell there every day for clearly more than a vendor pays (AH_OVER_VENDOR, after the cut), that nothing of yours
-- needs (quests, your plan's crafts, things you use) and that your own posts haven't shown to come back unsold.
-- { {item, qty, value}, ... } biggest first, and their total. Worked out again only when your bags change.
local AH_OVER_VENDOR = 1.25
local forAH, forAHTotal
function ns.BagsForAH()
	if forAH then return forAH, forAHTotal end
	local out, total = {}, 0
	local bags = ns.TradableBagCounts and ns.TradableBagCounts() or {}
	local quest, plan = questNeeds(), planNeeds()
	local reserved = (ns.CraftReserved and ns.PlayerName) and ns.CraftReserved(ns.PlayerName()) or {}
	for id, n in pairs(bags) do
		local it = ns.data and ns.data.items and ns.data.items[id]
		local unit = ahUnit(id)
		local vendor = (ns.VendorPrice and ns.VendorPrice(id)) or 0
		local verdict = ns.PostVerdict and ns.PostVerdict(id)
		if n > 0 and unit > 0 and unit >= vendor * AH_OVER_VENDOR and not TOOLS[id] and not quest[id] and not plan[id]
			and not reserved[id] and not (it and it.ns) and verdict ~= "vendor" then
			local v = math.floor(unit * n + 0.5)
			out[#out + 1] = { item = id, qty = n, value = v }
			total = total + v
		end
	end
	table.sort(out, function(a, b) return a.value > b.value end)
	forAH, forAHTotal = out, total
	return out, total
end
function ns.BagsForAHReset() forAH, forAHTotal = nil, nil end
do
	local ev = CreateFrame("Frame")
	pcall(ev.RegisterEvent, ev, "BAG_UPDATE_DELAYED")
	ev:SetScript("OnEvent", function() forAH, forAHTotal = nil, nil end)
end

-- "6 items, about 4g 20s (Linen Cloth x20, Copper Ore x12...)" for what BagsForAH lists, or nil
function ns.BagsForAHText(maxNames)
	local list, total = ns.BagsForAH()
	if #list == 0 then return nil end
	local names = {}
	for i, x in ipairs(list) do
		if i > (maxNames or 2) then break end
		names[#names + 1] = string.format("%s x%d", (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item), x.qty)
	end
	return string.format("%d item%s, about %s (%s%s)", #list, #list == 1 and "" or "s",
		ns.UI and ns.UI.Plain(ns.MoneyShort(total)) or tostring(total), table.concat(names, ", "),
		#list > #names and ", ..." or "")
end

local function merchantOpen() return ns.VendorOpen and ns.VendorOpen() or false end

-- the Next box's row: its text, and its tooltip lines, or nil (only when your bags are nearly full, or /gf bags)
function ns.BagsRow()
	local full, free = false, nil
	if ns.BagsNearlyFull then full, free = ns.BagsNearlyFull() end
	if not (full or (ns.db and ns.db.settings.bagsRow)) then return nil end
	local x = ns.LeastWorth()
	if not x then return nil end
	local name = (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item)
	local worth = string.format("%s x%d · %s", name, x.count, ns.UI and ns.UI.Plain(ns.Money(x.value)) or tostring(x.value))
	local head = full and "Bags full: " or "Least worth: "
	local del = x.grey and "shift-click deletes" or "shift-click twice deletes"
	local text = merchantOpen() and string.format("Sell %s: click (%s)", worth, del)
		or string.format("%s%s · %s", head, worth, x.grey and "shift-click to delete" or "shift-click twice to delete")
	local tip = { "Least worth in your bags: " .. worth,
		(free and string.format("%d bag slot%s free. ", free, free == 1 and "" or "s") or "") ..
			"Worth: the better of a vendor's price and the AH's where it sells. Quest items, tools, reagents, food, " ..
			"bags and gear you might wear are never suggested.",
		"Click (at a vendor): sell it",
		"Shift-click: delete it",
		(ns.SettingPath and ns.SettingPath("display", "Bags row always") or "Details > Settings > Display") ..
			": show this row always, or only when your bags are nearly full" }
	return text, tip, x
end

-- the row's click: at a vendor, sell; shift-click, delete; else say how. The slot must still hold what was shown
function ns.BagsClick(x)
	x = x or ns.LeastWorth()
	if not x then return end
	local C = C_Container
	local c = C and C.GetContainerItemInfo and C.GetContainerItemInfo(x.bag, x.slot)
	if not (c and c.itemID == x.item) then
		if ns.RefreshTracker then ns.RefreshTracker() end
		return
	end
	local name = (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item)
	if IsShiftKeyDown and IsShiftKeyDown() then
		-- (nothing on the cursor first: picking up would put that down in its place)
		if GetCursorInfo and GetCursorInfo() then
			if ns.Print then ns.Print("Bags: put down what you're holding first, then shift-click again.") end
			return
		end
		-- (better than grey: a second shift-click on the same stack within CONFIRM_SECS)
		local now = GetTime and GetTime() or 0
		if not x.grey and not (armed and armed.bag == x.bag and armed.slot == x.slot and armed.item == x.item
			and now - armed.at <= CONFIRM_SECS) then
			armed = { bag = x.bag, slot = x.slot, item = x.item, at = now }
			if ns.Print then
				ns.Print(string.format("Bags: shift-click again within %d s to delete %s x%d. It can't be undone.", CONFIRM_SECS, name, x.count))
			end
			return
		end
		armed = nil
		local pick = (C and C.PickupContainerItem) or PickupContainerItem
		if not (pick and DeleteCursorItem) then return end
		pick(x.bag, x.slot)
		local kind, id = nil, nil
		if GetCursorInfo then kind, id = GetCursorInfo() end
		if kind == "item" and id == x.item then
			DeleteCursorItem()
			if ns.Print then ns.Print(string.format("Bags: deleted %s x%d.", name, x.count)) end
		elseif ClearCursor then
			ClearCursor()
		end
	elseif merchantOpen() and C.UseContainerItem then
		C.UseContainerItem(x.bag, x.slot)   -- (at a merchant, the game sells it: the Buyback tab has it back)
	elseif ns.Print then
		ns.Print(string.format("Bags: %s x%d. At a vendor a click sells it; shift-click deletes it.", name, x.count))
	end
end

-- /gf bags: the row always on (or back to only when your bags are nearly full), and what's least worth now
function ns.BagsToggle()
	if not ns.db then return end
	ns.db.settings.bagsRow = not ns.db.settings.bagsRow or nil
	local x = ns.LeastWorth()
	if ns.Print then
		local what = x and string.format("%s x%d (%s)", (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item), x.count,
			ns.UI and ns.UI.Plain(ns.Money(x.value)) or tostring(x.value)) or "nothing to suggest"
		ns.Print("Bags: least worth now " .. what .. (ns.db.settings.bagsRow and ". The Next box shows it always (/gf bags again: only when nearly full)."
			or ". The Next box shows it when your bags are nearly full."))
	end
	if ns.RefreshTracker then ns.RefreshTracker() end
end
