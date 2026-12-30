-- What each of your characters holds and can craft, in item tooltips (2026-12-21, the rival research's build list #5:
-- the bag addons made "Bank alt: 40, Main: 12" on a tooltip a basic expectation, and Goldfang only knew alts' bags
-- through the companion). Each character's bags are noted as they change and its bank when you open it; the recipes
-- you know (Crafting.lua's list, read in the profession window) are matched to what they make. Your own characters on
-- this ruleset only; nothing leaves the game.
local _, ns = ...

local GREY = "|cff8d8b85"
local NAMES_SHOWN = 4

local function held()
	if not ns.db then return nil end
	ns.db.held = ns.db.held or {}
	local key = ns.CharKey()
	ns.db.held[key] = ns.db.held[key] or {}
	return ns.db.held[key]
end

-- the containers of each part. Forever's bank is tabs (CharacterBankTab_1 up, bought one by one) and it has a reagent bag
-- (2026-12-21, the review: the old bank bags' numbers counted the reagent bag as bank and missed the last tab); the old
-- numbers where the game has no tabs
local function containers(part)
	local B, out = Enum and Enum.BagIndex or {}, {}
	if part == "bags" then
		for b = 0, NUM_BAG_SLOTS or 4 do out[#out + 1] = b end
		out[#out + 1] = B.ReagentBag
	elseif B.CharacterBankTab_1 then
		local i = 1
		while B["CharacterBankTab_" .. i] do
			out[i] = B["CharacterBankTab_" .. i]
			i = i + 1
		end
	else
		out[1] = BANK_CONTAINER or -1
		for b = 1, NUM_BANKBAGSLOTS or 6 do out[#out + 1] = (NUM_BAG_SLOTS or 4) + b end
	end
	return out
end

-- { itemID = count } of a part, and of those how many are soulbound (the companion counts what could be sold); nil when the game shows no slots at all (not loaded, or the bank's shut)
local function countPart(part)
	local C = C_Container
	if not (C and C.GetContainerNumSlots) then return nil end
	local counts, bound, slots = {}, {}, 0
	for _, b in ipairs(containers(part)) do
		for slot = 1, C.GetContainerNumSlots(b) or 0 do
			slots = slots + 1
			-- (your bags from the look Common.lua keeps; the bank's from the game each time)
			local info
			if part == "bags" and ns.BagSlot then info = ns.BagSlot(b, slot)
			elseif C.GetContainerItemInfo then info = C.GetContainerItemInfo(b, slot) end
			if info and info.itemID then
				local id, n = info.itemID, info.stackCount or 1
				counts[id] = (counts[id] or 0) + n
				if ns.Known(info.isBound) then bound[id] = (bound[id] or 0) + n end
			end
		end
	end
	if slots > 0 then return counts, bound end
end

local index   -- itemID -> { {char, n}... } and itemID -> {char...}: built when asked, dropped when anything changes
local function changed() index = nil end
ns.HeldChanged = changed   -- (a character forgotten: Core.lua)

function ns.NoteBags()
	local h = held()
	if not h then return end
	local bags, bound = countPart("bags")
	if bags then h.bags, h.bagsBound, h.at = bags, bound, time() end
	h.gold = GetMoney and tonumber(ns.Known(GetMoney())) or h.gold
	changed()
end

local bankOpen = false
function ns.NoteBank()
	local h = held()
	if not (h and bankOpen) then return end
	local bank, bound = countPart("bank")
	if bank then h.bank, h.bankBound, h.bankAt = bank, bound, time() end
	changed()
end

-- what a recipe you know makes (the profession window's schematic): kept for every character's recipes
function ns.NoteRecipeOutputs()
	local T = C_TradeSkillUI
	local known = ns.db and ns.db.known and ns.db.known[ns.CharKey()]
	if not (T and T.GetRecipeSchematic and known) then return end
	ns.db.recipeOut = ns.db.recipeOut or {}
	local out, any = ns.db.recipeOut, false
	for spell in pairs(known) do
		if out[spell] == nil then
			local ok, s = pcall(T.GetRecipeSchematic, spell, false)
			if ok and type(s) == "table" then   -- (none yet: asked again next time)
				out[spell] = type(s.outputItemID) == "number" and s.outputItemID or false
				any = true
			end
		end
	end
	if any then changed() end
end

local function short(key) return (type(key) == "string" and key:match("^(.-) %- ")) or key end

local function sameWorld(key)
	if key == ns.CharKey() then return true end
	if ns.Gone(short(key)) then return false end
	local r = ns.db and ns.db.chars and ns.db.chars[key]
	return not r or not ns.RowRuleset or (ns.RowRuleset(r) or "Normal") == (ns.Ruleset() or "Normal")
end

local function build()
	index = { have = {}, craft = {} }
	for key, h in pairs(ns.db and ns.db.held or {}) do
		if type(h) == "table" and sameWorld(key) then
			local per = {}
			for _, part in ipairs({ "bags", "bank" }) do
				for id, n in pairs(h[part] or {}) do
					per[id] = per[id] or { char = short(key), bags = 0, bank = 0, bound = 0 }
					per[id][part] = per[id][part] + n
					per[id].bound = per[id].bound + (h[part .. "Bound"] and h[part .. "Bound"][id] or 0)
				end
			end
			for id, p in pairs(per) do
				index.have[id] = index.have[id] or {}
				table.insert(index.have[id], p)
			end
		end
	end
	local out = ns.db and ns.db.recipeOut or {}
	for key, k in pairs(ns.db and ns.db.known or {}) do
		if type(k) == "table" and sameWorld(key) then
			for spell in pairs(k) do
				local id = out[spell]
				if id then
					index.craft[id] = index.craft[id] or {}
					local list, name = index.craft[id], short(key)
					local dup = false
					for _, n in ipairs(list) do if n == name then dup = true end end
					if not dup then list[#list + 1] = name end
				end
			end
		end
	end
	for _, list in pairs(index.have) do
		table.sort(list, function(a, b) return a.bags + a.bank > b.bags + b.bank end)
	end
	for _, list in pairs(index.craft) do table.sort(list) end
end

-- all of it (Owned.lua): { [itemID] = { { char, bags, bank, bound }, ... } }, the characters' gold together, how many
-- characters, and the names of those whose gold isn't noted yet
function ns.HeldAll()
	ns.NoteBags()
	build()
	local gold, n, unseen = 0, 0, {}
	for key, h in pairs(ns.db and ns.db.held or {}) do
		if type(h) == "table" and sameWorld(key) then
			n = n + 1
			if h.gold then gold = gold + h.gold else unseen[#unseen + 1] = short(key) end
		end
	end
	table.sort(unseen)
	return index.have, gold, n, unseen
end

-- the tooltip's lines: { "You have", "52: you 12, Bank Ember 40 (bank)" }, { "Can craft", "you, Lira" }, as each
-- character was last seen. nil when there's nothing to say
function ns.HeldLines(itemID)
	if not (ns.db and itemID) then return nil end
	if not index then build() end
	local lines = {}
	local have = index.have[itemID]
	local me = short(ns.CharKey())
	if have then
		local total, words = 0, {}
		for i, p in ipairs(have) do
			local n = p.bags + p.bank
			total = total + n
			if i <= NAMES_SHOWN then
				words[#words + 1] = string.format("%s %d%s", p.char == me and (#have > 1 and "you" or "") or p.char, n,
					(p.bank > 0 and p.bags == 0) and " (bank)" or "")
			end
		end
		if #have > 1 or have[1].char ~= me or have[1].bank > 0 then   -- (only what's in your own bags: you can see it)
			lines[#lines + 1] = { "You have", (#have > 1 and (total .. ": ") or "") .. strtrim(table.concat(words, ", ")) ..
				(#have > NAMES_SHOWN and (GREY .. " +" .. (#have - NAMES_SHOWN) .. " more|r") or "") }
		end
	end
	local craft = index.craft[itemID]
	if craft then
		local words = {}
		for _, n in ipairs(craft) do if n == me then words[1] = "you" end end   -- (you first)
		for _, n in ipairs(craft) do
			if n ~= me and #words < NAMES_SHOWN then words[#words + 1] = n end
		end
		lines[#lines + 1] = { "Can craft", table.concat(words, ", ") .. (#craft > NAMES_SHOWN and (" +" .. (#craft - NAMES_SHOWN)) or "") }
	end
	return #lines > 0 and lines or nil
end

-- of `want` of an item, what your bags don't have: how many to buy, how many your bank has, how many you've bought that are
-- in your mail, and the name of another character of yours with the most of it, with how many (the guide's steps for a
-- quest's items. 2026-12-26, the owner, "Buy 8 Liferoot at the auction house" for Cyclonian: "Telling me to buy more but
-- I have 16 in the bank")
function ns.QuestStock(id, want)
	local count = C_Item and C_Item.GetItemCount
	local bags = count and count(id) or 0
	local left = math.max(0, want - bags)
	if left == 0 then return 0, 0, 0 end
	local bank = math.min(left, math.max(0, (count(id, true, false, true, true) or 0) - bags))
	local mail = math.min(left - bank, ns.InMail and ns.InMail(id) or 0)
	left = left - bank - mail
	local who, n
	if left > 0 and ns.db then
		if not index then build() end
		local me = short(ns.CharKey())
		for _, p in ipairs(index.have[id] or {}) do
			local free = p.bags + p.bank - p.bound
			if p.char ~= me and free > (n or 0) then who, n = p.char, free end
		end
	end
	return left, bank, mail, who, n
end

-- ---------------------------------------------------------------- out of the bank
-- the bank step's Take out button (Tracker.lua; 2026-12-23, the owner: "can we do a button to move the items from the bank
-- to bags?"): its items into your bags, a stack at a time, the next once your bags show the last. Only picked up and put
-- down, never "used" (a used item is eaten or opened if the bank has just shut); a stack is split when the step needs part
-- of it. It stops when the bank shuts, your bags are full or you hold something. The Put in button is the same the other way
local MOVE_EVERY, MOVE_WAIT = 0.1, 3
local job   -- { way = "take" or "put", list = { { id, target (how many there should be where they go) } }, ticker, wait = { id, n, till } }

function ns.BankOpen() return bankOpen end
function ns.BankTaking() return job and job.way or nil end

local function eachSlot(part, id, fn)
	local C = C_Container
	for _, b in ipairs(containers(part)) do
		for slot = 1, C.GetContainerNumSlots(b) or 0 do
			local c = C.GetContainerItemInfo(b, slot)
			if c and c.itemID == id then fn(b, slot, c) end
		end
	end
end

local WAY = {
	take = { from = "bank", to = "bags", button = "Take out", full = "Your bags are full. Make some room", stuck = "out of" },
	put = { from = "bags", to = "bank", button = "Put in", full = "Your bank is full. Make some room", stuck = "into" },
}
local function countIn(part, id)
	local n = 0
	eachSlot(part, id, function(_, _, c) n = n + (c.stackCount or 1) end)
	return n
end

-- where n of an item go in your bags or bank: onto a stack with room for them, else the first empty slot of an ordinary bag
local function roomFor(part, id, n, isBound)
	local C, bag, at = C_Container, nil, nil
	local max = C_Item and C_Item.GetItemMaxStackSizeByID and C_Item.GetItemMaxStackSizeByID(id)
	if type(max) == "number" and max > 1 then
		eachSlot(part, id, function(b, slot, c)
			if not bag and not c.isLocked and (c.stackCount or 1) + n <= max
					and (ns.Known(c.isBound) and true or false) == isBound then bag, at = b, slot end
		end)
		if bag then return bag, at end
	end
	for _, b in ipairs(containers(part)) do
		local free, family = C.GetContainerNumFreeSlots(b)
		if part == "bags" and b > (NUM_BAG_SLOTS or 4) then free = 0 end   -- (the reagent bag takes only reagents)
		if (free or 0) > 0 and (family or 0) == 0 then
			for slot = 1, C.GetContainerNumSlots(b) or 0 do
				if not C.GetContainerItemInfo(b, slot) then return b, slot end
			end
		end
	end
end

local function stopTaking(why)
	if not job then return end
	if job.ticker then job.ticker:Cancel() end
	job = nil
	if why then ns.Print(why) end
	ns.PlanAgain()   -- (the step gone, or what's left of it)
end
-- the bank step's button comes and goes with the bank, just after the event
local function drawSoon() ns.Later("bankBox", 0.1, function() if ns.RefreshTracker then ns.RefreshTracker() end end) end

local function takeNext()
	if not job then return end
	if not bankOpen then return stopTaking() end
	local w, way = job.wait, WAY[job.way]
	if w then
		if countIn(way.to, w.id) >= w.n then job.wait = nil
		elseif GetTime() < w.till then return
		else return stopTaking(string.format("The game didn't move %s %s the bank. Press %s to try again.", ns.ItemName(w.id), way.stuck, way.button)) end
	end
	if GetCursorInfo and GetCursorInfo() then return stopTaking("Put down what you're holding, then press " .. way.button .. " again.") end
	while job.list[1] do
		local x = job.list[1]
		local have = countIn(way.to, x.id)
		local need, from, slot, info = x.target - have, nil, nil, nil
		if need > 0 then   -- (a whole stack that fits what's needed first, the biggest; else part of one)
			eachSlot(way.from, x.id, function(b, s, c)
				local n = c.stackCount or 1
				if c.isLocked then return end
				local best = info and (info.stackCount or 1)
				if not best or (n <= need and (best > need or n > best)) then from, slot, info = b, s, c end
			end)
		end
		if info then
			local n = math.min(need, info.stackCount or 1)
			local bag, at = roomFor(way.to, x.id, n, ns.Known(info.isBound) and true or false)
			if not bag then return stopTaking(way.full .. ", then press " .. way.button .. " again.") end
			if n < (info.stackCount or 1) then C_Container.SplitContainerItem(from, slot, n)
			else C_Container.PickupContainerItem(from, slot) end
			C_Container.PickupContainerItem(bag, at)
			job.wait = { id = x.id, n = have + n, till = GetTime() + MOVE_WAIT }
			return
		end
		table.remove(job.list, 1)   -- (all of it, or all the bank has)
	end
	stopTaking()
end

-- items: { { item, qty }... }, an item once or more (for the crafts and to sell)
local function move(way, items)
	local C = C_Container
	if job or not bankOpen or not (C and C.SplitContainerItem and C.PickupContainerItem and C.GetContainerNumFreeSlots) then return end
	local by, list = {}, {}
	for _, x in ipairs(items or {}) do
		local e = by[x.item]
		if not e then e = { id = x.item, target = countIn(WAY[way].to, x.item) }; by[x.item] = e; list[#list + 1] = e end
		e.target = e.target + (x.qty or 1)
	end
	if #list == 0 then return end
	job = { way = way, list = list }
	job.ticker = C_Timer.NewTicker(MOVE_EVERY, takeNext)
	takeNext()
	if job and ns.RefreshTracker then ns.RefreshTracker() end
end
function ns.BankTake(items) move("take", items) end
function ns.BankPut(items) move("put", items) end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "BAG_UPDATE_DELAYED", "BANKFRAME_OPENED", "BANKFRAME_CLOSED", "PLAYERBANKSLOTS_CHANGED",
	"BANK_TABS_CHANGED", "TRADE_SKILL_SHOW", "TRADE_SKILL_LIST_UPDATE" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event)
	if not ns.db then return end
	if event == "BANKFRAME_OPENED" then
		bankOpen = true
		pcall(ns.NoteBank)
		drawSoon()
	elseif event == "BANKFRAME_CLOSED" then
		bankOpen = false   -- (each change was read as it happened; shut, the game may show it empty)
		stopTaking()
		drawSoon()
	elseif event == "PLAYERBANKSLOTS_CHANGED" or event == "BANK_TABS_CHANGED" then
		pcall(ns.NoteBank)
	elseif event:find("^TRADE_SKILL") then
		-- (after Crafting.lua's own read of the list, which comes 0.3 s after the event)
		ns.Later("heldRecipes", 1, ns.NoteRecipeOutputs)
	elseif event == "BAG_UPDATE_DELAYED" then
		if ns.db.forSale then ns.Later("forSale", 5, ns.ForSaleTrim) end   -- (5 s: what you just made is in your bags by then)
		-- (looting sends it often: one read a few seconds after the first. At the bank both parts at once, so what you
		-- move isn't in both or neither)
		if bankOpen then
			pcall(ns.NoteBank)
			pcall(ns.NoteBags)
		else
			ns.Later("heldBags", 3, ns.NoteBags)
		end
	else
		pcall(ns.NoteBags)
	end
end)
