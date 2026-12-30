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

local secret = ns.Secret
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
	local get = C_Item and C_Item.GetItemInfo
	if not get then return nil end
	return get(id)
end

-- the items quests still need: your log's (objectives and the items needed first) and the guide's route steps yours now
-- (each quest's items, from the quest data once: worked out again after every guide pass, its to-do list a new table,
-- and each quest was decoded again for them. 2026-12-06, the owner's profiler at 23, "getting stutters")
local itemsOfQ, itemsData = {}, nil
local function questItems(q)
	if itemsData ~= ns.qdb then itemsOfQ, itemsData = {}, ns.qdb end
	local l = itemsOfQ[q]
	if l == nil then
		local Q = ns.Quest and ns.Quest(q)
		l = false
		if Q then
			l = {}
			for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do l[#l + 1] = iid end
			for _, iid in ipairs(Q.need or {}) do l[#l + 1] = iid end
		end
		itemsOfQ[q] = l
	end
	return l
end
-- (item -> the quest that wants it, a list when more than one does, 0 for one the route wants later: ns.QuestKeep)
local function questNeeds()
	local out, seen = {}, {}
	local function addQuest(q)
		for _, iid in ipairs(questItems(q) or {}) do
			local v = out[iid]
			if not v then out[iid] = q
			elseif type(v) == "table" then if v[#v] ~= q then v[#v + 1] = q end
			elseif v ~= q then out[iid] = { v, q } end
		end
	end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		if e.id and not seen[e.id] then seen[e.id] = true; addQuest(e.id) end
	end
	for _, t in ipairs(ns.GuideTodo and ns.GuideTodo() or {}) do
		local q = t.st and t.st.q
		if q and q > 0 and not seen[q] then seen[q] = true; addQuest(q) end
	end
	-- (and what the route's quests will want within a few levels: Guide.lua's ns.GuideSoonItems, Goldfang Guide on)
	if ns.GuideSoonItems and not (ns.GuideOn and not ns.GuideOn()) then
		for iid in pairs(ns.GuideSoonItems() or {}) do out[iid] = out[iid] or 0 end
	end
	return out
end

-- (for the vendor and AH sell lists too: kept a second, as they ask once per bag slot; 2026-12-05 in game, Blood Shards
-- sold at a vendor the route needed soon)
-- (worked out again only when your quest log changes or the guide's steps do: its to-do list is a new table each pass)
local needsSet, needsTodo, needsDirty = nil, nil, true
local keepOf = {}   -- (item -> how many quests want: ns.QuestKeep)
local leftCache = {}   -- (item -> no quest needs it any more: leftover, below)
local anyLeft = nil    -- (the leftover BagsRow shows, or false: none; nil, not worked out since your bags or quests changed)
-- (and the least worth one it shows when it's always on or your bags are nearly full, the same way: every redraw of the
-- Next box went through your bags, ~2 ms with them full. 2026-12-06, the owner's profiler, "getting stutters")
local leastKept = nil
do
	local f = CreateFrame("Frame")
	for _, e in ipairs({ "QUEST_LOG_UPDATE", "QUEST_ACCEPTED", "QUEST_TURNED_IN", "QUEST_REMOVED", "PLAYER_LEVEL_UP" }) do
		pcall(f.RegisterEvent, f, e)
	end
	f:SetScript("OnEvent", function(_, e)
		needsDirty = true
		-- (what's left over changes with the quests you take, finish or drop and your level, not your log's counts:
		-- 2026-12-06 in game, the owner's profiler, "getting stutters": every kill's QUEST_LOG_UPDATE started the look
		-- through the quest data again)
		if e ~= "QUEST_LOG_UPDATE" then leftCache, anyLeft, leastKept = {}, nil, nil end
	end)
end
function ns.QuestNeedsItem(id)
	local todo = ns.GuideTodo and ns.GuideTodo() or false
	if needsDirty or not needsSet or todo ~= needsTodo then needsSet, needsTodo, needsDirty, keepOf = questNeeds(), todo, false, {} end
	return needsSet[id] ~= nil
end

-- how many of an item those quests want in all: 0 when none does, math.huge when the quest data doesn't say. (2026-12-23,
-- the advice review: 20 Bolts of Runecloth kept off the AH for a quest that takes 4)
function ns.QuestKeep(id)
	if not ns.QuestNeedsItem(id) then return 0 end
	if keepOf[id] then return keepOf[id] end
	local n, seen, first = 0, {}, nil
	local function add(q)
		if not q or q <= 0 or seen[q] then return end
		seen[q] = true
		for _, iid in ipairs(questItems(q) or {}) do
			if iid == id then
				local Q = ns.Quest(q)
				n = n + (Q.counts and Q.counts[id] or math.huge)
				first = first or q
				return
			end
		end
	end
	local v = needsSet[id]
	for _, q in ipairs(type(v) == "table" and v or { v }) do add(q) end
	if ns.GuideSoonFor and not (ns.GuideOn and not ns.GuideOn()) then
		for _, q in ipairs(ns.GuideSoonFor(id)) do add(q) end
	end
	keepOf[id], keepOf[-id] = n, first
	return n
end

-- why what you hold of an item isn't in the steps to sell, for its tooltip: "4 for the quest Bolts for Battle", "30 for
-- your crafting", or nil. (2026-12-23, the advice review: 26 Runecloth in the bank, 1g 20s, and not a word of why)
function ns.KeptWhy(id)
	if ns.IsKept(id) then return "you chose to keep it" end
	local it = ns.data and ns.data.items and ns.data.items[id]
	-- (food, potions, ammo and tools: never in a step to sell, and nothing said why. 2026-12-23, 43 Healing Potions)
	if it and it.ns and ns.ForSale(id) == 0 and (C_Item.GetItemCount(id, true, false, true, true) or 0) > 0 then return "for you to use" end
	local held = it and it.p and C_Item.GetItemCount(id, true, false, true, true) or 0
	if held <= 0 then return nil end
	local out = {}
	local quest = ns.QuestKeep(id)
	if quest > 0 then
		local Q = keepOf[-id] and ns.Quest(keepOf[-id])
		out[1] = (quest < held and (quest .. " ") or "") .. "for " .. (Q and Q.name and ("the quest " .. Q.name) or "a quest")
	end
	local craft = ns.CraftKeep and (ns.CraftKeep(ns.PlayerName()) or {})[id] or 0
	local b = craft > 0 and quest < held and ns.BoughtKept and ns.BoughtKept(id)
	if b then
		out[#out + 1] = string.format("%d you bought at %s each, for %s from %d", b.qty, ns.UI.Plain(ns.MoneyShort(b.unit)), b.prof, b.at)
		craft = craft - b.qty
	end
	if craft > 0 and quest < held then
		out[#out + 1] = (craft < held and (string.format("%d ", craft)) or "") .. "for your crafting"
	end
	return out[1] and table.concat(out, ", ") or nil
end

-- what your plan and professions use: the crafts' reagents, what your professions hold back, the vendor mats they need,
-- what the plan mails to an alt
local function planNeeds()
	local out = ns.PlanMats()
	local me = ns.PlayerName and ns.PlayerName()
	if me then
		local ok, res = pcall(function() return ns.CraftKeep and (ns.CraftKeep(me)) end)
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

-- what one sells for on the AH, after the cut, where it really sells (a sale a day or more), else 0 (held to a vendor's
-- selling price: ns.WorthCap)
local function ahUnit(id) return (ns.AHWorth(id)) or 0 end

-- a quest item no quest needs any more (2026-12-06 in game, the owner: "anything in my bags I can drop and are no longer
-- needed for quests?", after "I have a lot of quest items stacking"): none in your log or on the guide's route soon
-- (questNeeds), and no quest still open to you uses it (its objectives, the items it needs first, the item its giver
-- hands you, the item that starts it): one you're in, or one you could still take that isn't gray. Found by the item's
-- number in the quest rows (Pack.lua's buckets: only rows with it are read), kept per item till your quests change
local function itemIn(list, id)
	for _, x in ipairs(list or {}) do if x == id then return true end end
	return false
end
local ROW_BACK = 256   -- bytes: a stretch of a bucket looked back through for its row's start (stillUsed)
local function stillUsed(id)
	local quests = ns.qdb and ns.qdb.quests
	local mt = quests and getmetatable(quests)
	local buckets = mt and mt.packed
	if not buckets then return true end   -- (no quest rows to judge by: kept)
	local level = UnitLevel and UnitLevel("player") or 1
	local grey = ns.QuestGreyLevel and ns.QuestGreyLevel(level) or 0
	local key = tostring(id)
	local seen = {}
	for _, b in ipairs(buckets) do
		-- (each place the number is in the bucket, as a whole number: its row only, not every row of the bucket. The
		-- whole look took ~13 ms for 15 quest items when it walked every row of each bucket with the number in it)
		local at = b:find(key, 1, true)
		while at do
			local pre, post = b:byte(at - 1), b:byte(at + #key)
			local whole = not (pre and pre >= 48 and pre <= 57) and not (post and post >= 48 and post <= 57)
			-- (the row's start only for the number as a whole, found by the string library a stretch at a time: it went
			-- back a byte at a time for every place the digits were, part of a longer number too, ~3 ms an item;
			-- 2026-12-07, Details > Speed's "Next box")
			local qid
			if whole then
				local rs, to = nil, at - 1
				while not rs do
					local lo = to > ROW_BACK and to - ROW_BACK + 1 or 1
					local p = b:sub(lo, to):match(".*\n()")
					if p then rs = lo + p - 1 elseif lo == 1 then rs = 1 else to = lo - 1 end
				end
				qid = tonumber(b:match("^(%-?%d+)=", rs))
			end
			local re = b:find("\n", at, true) or (#b + 1)
			at = b:find(key, re, true)
			if qid and not seen[qid] then
				seen[qid] = true
				local Q = ns.Quest(qid)
				if Q and (itemIn(Q.obj and Q.obj[3], id) or itemIn(Q.need, id) or Q.src == id
					or itemIn(Q.start and Q.start[3], id) or (Q.counts and Q.counts[id])) then
					if ns.QuestInLog and ns.QuestInLog(qid) then return true end
					if not (ns.QuestDone and ns.QuestDone(qid)) and not (Q.lvl and Q.lvl <= grey)
						and ns.QuestEligible and ns.QuestEligible(Q, 99) then
						return true
					end
				end
			end
		end
	end
	return false
end
-- (LEFT_PER_FRAME new items looked up a frame at most: the rest are kept as quest items till a later look, leftPending)
local LEFT_PER_FRAME = 1
local leftFrame, leftDone, leftPending = nil, 0, false
-- (full: no limit a frame, for a one-off report: /gf check's, Check.lua)
local function leftover(id, quest, full)
	if quest[id] then return false end
	local v = leftCache[id]
	if v == nil then
		if not full then
			local now = GetTime and GetTime() or 0
			if now ~= leftFrame then leftFrame, leftDone = now, 0 end
			if leftDone >= LEFT_PER_FRAME then leftPending = true; return nil end
			leftDone = leftDone + 1
		end
		v = not stillUsed(id)
		leftCache[id] = v
	end
	return v
end
-- a quest item no quest needs any more, the one rule for it (2026-12-08: /gf check had its own, the quests in your log
-- only, and could list an item the guide's route wants soon); nil: not looked at yet (full: looked at now)
function ns.BagsLeftover(id, full) return leftover(id, questNeeds(), full) end

function ns.IsTool(id) return TOOLS[id] == true end   -- (a profession's tool: never one to sell)

-- why an item in your bags is kept whatever it's worth, or nil (it can be suggested)
local function kept(bag, slot, c, quest, plan)
	local id = c.itemID
	if TOOLS[id] then return "a tool" end
	if ns.IsKept(id) then return "you keep it" end
	local grey = c.quality == 0
	local q = C_Container.GetContainerItemQuestInfo and C_Container.GetContainerItemQuestInfo(bag, slot)
	if quest[id] then return "a quest needs it" end
	local _, _, _, ilvl, _, _, _, _, equip, _, sell, classID = info(id)
	-- (the game hasn't loaded what it is yet, just after login: kept until it has, rather than judged blind)
	if classID == nil then return "not loaded yet" end
	if (q and (q.isQuestItem or q.questID)) or classID == 12 then
		if leftover(id, quest) then return nil, true end   -- (no quest needs it any more: LeastWorth suggests it)
		return "a quest item"
	end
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

-- the least valuable stack in your bags: { bag, slot, item, count, value, grey, leftover } or nil (a quest item no
-- quest needs any more comes first: leftover)
function ns.LeastWorth()
	local C = C_Container
	if not (C and C.GetContainerNumSlots and C.GetContainerItemInfo) then return nil end
	local quest, plan = questNeeds(), planNeeds()
	local best
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, C.GetContainerNumSlots(bag) or 0 do
			local c = ns.BagSlot(bag, slot)   -- (kept for the moment: Common.lua)
			local id = c and c.itemID
			local why, left
			if id and not secret(id) and not secret(c.stackCount) and not c.isLocked then why, left = kept(bag, slot, c, quest, plan) end
			if id and not secret(id) and not secret(c.stackCount) and not c.isLocked and not why then
				local n = c.stackCount or 1
				local unit = math.max((ns.VendorPrice and ns.VendorPrice(id)) or 0, ahUnit(id))
				local x = { bag = bag, slot = slot, item = id, count = n, value = math.floor(unit * n + 0.5), grey = c.quality == 0,
					leftover = left or nil }
				-- (a quest item no quest needs any more first: it's only taking a slot)
				if not best or (x.leftover and not best.leftover)
					or (not x.leftover == not best.leftover and (x.value < best.value or (x.value == best.value and x.grey and not best.grey))) then
					best = x
				end
			end
		end
	end
	return best
end

-- what in your bags is worth taking to the auction house (2026-11-29, the owner: "work on all" of the gold-while-
-- levelling ideas: "sell these here" and "keep for the AH, worth about X", and an AH stop in a city): unbound stacks
-- that sell there every day for more than a vendor pays (ns.VendorIsBest: after the cut and the deposits lost, the rule the
-- Gold page posts by; it was 1.25 times the vendor here: "Post Star Ruby x3" on one page, "1 item for the AH" without
-- them on the next. 2026-12-23, the advice review), that nothing of yours
-- needs (quests, your plan's crafts, things you use) and that your own posts haven't shown to come back unsold.
-- { {item, qty, value}, ... } biggest first, and their total. Worked out again only when your bags change.
local forAH, forAHTotal
function ns.BagsForAH()
	if forAH then return forAH, forAHTotal end
	local out, total = {}, 0
	local bags = ns.TradableBagCounts and ns.TradableBagCounts() or {}
	local quest, plan = questNeeds(), planNeeds()
	local day   -- (today's plan, made once, when a mat of its crafts is in your bags)
	for id, n in pairs(bags) do
		-- (what's over what your climbs and your other characters need, as the Gold page posts it: 29 Iron Ore it posts were
		-- "nothing to sell" here for a climb that takes a few. 2026-12-22, the advice review)
		if plan[id] and ns.SpareOf and ns.CraftSource() then
			if day == nil then
				local ok, p = pcall(ns.BuildPlan, GetMoney and GetMoney() or 0, ns.PlayerName())
				day = ok and p or false
			end
			local over = day and ns.SpareInBags(id, day, n) or 0
			if over > 0 then n, plan[id] = over, nil end
		end
		local it = ns.data and ns.data.items and ns.data.items[id]
		if it and it.ns then n = math.min(n, ns.ForSale(id)) end   -- (yours to use, but for what you made to sell)
		local unit = ahUnit(id)
		local verdict = ns.PostVerdict and ns.PostVerdict(id)
		if n > 0 and unit > 0 and not ns.VendorIsBest(id, unit / ns.AH_KEEP, n) and not TOOLS[id] and not quest[id] and not plan[id]
				and not ns.IsKept(id) and verdict ~= "vendor" then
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
	ev:SetScript("OnEvent", function() forAH, forAHTotal, anyLeft, leastKept = nil, nil, nil, nil end)
end

-- "6 items, about 4g 20s (Linen Cloth x20, Copper Ore x12...)" for what BagsForAH lists, or nil
-- (now: without what's held a day, dipped: "Holding a day: Firebloom x43" above "Post what's in your bags: Dreamfoil,
-- Firebloom". 2026-12-23, the advice review)
function ns.BagsForAHNow()
	local out, total = {}, 0
	for _, x in ipairs((ns.BagsForAH())) do
		if not (ns.DipWaits and ns.DipWaits(x.item)) then out[#out + 1] = x; total = total + x.value end
	end
	return out, total
end
function ns.BagsForAHText(maxNames, now)
	local list, total = (now and ns.BagsForAHNow or ns.BagsForAH)()
	if #list == 0 then return nil end
	local names = {}
	for i, x in ipairs(list) do
		if i > (maxNames or 2) then break end
		names[#names + 1] = string.format("%s x%d", (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item), x.qty)
	end
	return string.format("%d item%s, about %s (%s%s)", #list, #list == 1 and "" or "s",
		ns.UI and ns.UI.PlainShort(total) or tostring(total), table.concat(names, ", "),
		#list > #names and string.format(" and %d more", #list - #names) or "")
end

local function merchantOpen() return ns.VendorOpen and ns.VendorOpen() or false end

-- the Next box's row: its text, and its tooltip lines, or nil (only when your bags are nearly full, or /gf bags)
function ns.BagsRow()
	local full, free = false, nil
	if ns.BagsNearlyFull then full, free = ns.BagsNearlyFull() end
	-- (one bags row, 2026-12-13 in game, the owner: "Bags full" with slots left, beside "Bags: 1 slot free: sell 2
	-- grays at the next vendor". Grays to sell and a slot free: the vendor line says it, not this row; none free: this
	-- row, whatever else)
	if full and free and free > 0 and not (ns.db and ns.db.settings.bagsRow) and not merchantOpen() then   -- (at a vendor: its sell click)
		local _, greys = nil, 0
		if ns.BagState then _, greys = ns.BagState() end
		if (greys or 0) > 0 then full = false end
	end
	local always = full or (ns.db and ns.db.settings.bagsRow)
	-- (a quest item no quest needs any more shows the row too: worked out again when your bags or quests change)
	local x
	if always then
		if leastKept == nil then
			leftPending = false
			leastKept = ns.LeastWorth() or false
			local kept = leastKept
			if leftPending then leastKept = nil end   -- (items not looked up yet: again next time)
			x = kept or nil
		else
			x = leastKept or nil
		end
	else
		if anyLeft == nil then
			leftPending = false
			local y = ns.LeastWorth()
			anyLeft = (y and y.leftover) and y or false
			if not anyLeft and leftPending then anyLeft = nil end   -- (items not looked up yet: again next time)
		end
		x = anyLeft or nil
	end
	if not x then return nil end
	local name = (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item)
	-- (2026-12-07, the text audit: the item first, its worth left out when it's nothing, and the click last; it was cut off
	-- before the useful part, "No quest needs Silithid Egg x2 · 0c · shift-clic...")
	local item = string.format("%s x%d", name, x.count)
	local value = (type(x.value) == "number" and x.value > 0) and (ns.UI and ns.UI.Plain(ns.Money(x.value)) or tostring(x.value)) or nil
	local worth = item .. (value and (" · " .. value) or "")
	local del = x.grey and "Shift-click deletes" or "Shift-click twice deletes"
	local text = merchantOpen() and string.format("Sell %s: click (%s)", worth, del:lower())
		or (x.leftover and string.format("%s: quest done%s · %s", item, value and (" · " .. value) or "", del))
		or string.format("%s%s · %s", not full and "Cheapest in your bags: " or (free and free > 0)
			and string.format("%d slot%s left: ", free, free == 1 and "" or "s") or "Bags full: ", worth, del)
	local tip = { (x.leftover and "A quest item no quest needs any more (none in your log, none you can still take): " or "Cheapest in your bags: ") .. worth,
		(free and string.format("%d bag slot%s free. ", free, free == 1 and "" or "s") or "") ..
			"Worth: the better of a vendor's price and the AH's where it sells. Quest items, tools, reagents, food, " ..
			"bags and gear you might wear are never suggested; a quest item only once no quest needs it.",
		"Click (at a vendor): sell it",
		"Shift-click: delete it",
		(ns.SettingPath and ns.SettingPath("display", "Bags row always") or "Details > Settings > Display") ..
			": show this row always, or only when your bags are nearly full" }
	-- (no slot free: urgent, on the box whatever else is there. 2026-12-08 in game, the owner, a grey he couldn't loot:
	-- "inventory full and no option to drop cheapest"; the row was there, in the hover list under As you go and Hand in)
	return text, tip, x, free ~= nil and free <= 0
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
		local pick = C and C.PickupContainerItem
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
		ns.Print("Bags: cheapest now " .. what .. (ns.db.settings.bagsRow and ". The guide box shows it always (/gf bags again: only when nearly full)."
			or ". The guide box shows it when your bags are nearly full."))
	end
	if ns.RefreshTracker then ns.RefreshTracker() end
end
