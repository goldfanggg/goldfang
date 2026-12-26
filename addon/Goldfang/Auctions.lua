-- Goldfang auction tracker: what you have on the AH, so posting doesn't make your goal total dip.
-- Read-only listeners (it never queries, posts, cancels or clicks anything):
--  * OWNED_AUCTIONS_UPDATED: the game's full list of your auctions. Other AH and bag addons request it when you
--    open the AH; we read it with C_AuctionHouse.GetOwnedAuctionInfo, which works on Forever.
--  * AUCTION_HOUSE_AUCTION_CREATED: a new post. The item is whatever just left your bags.
--  * AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION: "sold" and "expired" messages.
-- Sold gold and returned items wait in your mailbox; those entries clear when you open your mail.
local _, ns = ...

local DURATION_HOURS = { 12, 24, 48 }     -- the auction durations 1/2/3
local MAIL_DELAY = 3600                    -- sold gold can take up to an hour to reach the mailbox
local KEEP_DAYS = 30

local secret = ns.Secret

function ns.Auctions()
	ns.db.auctions = ns.db.auctions or {}
	local k = ns.CharKey()
	ns.db.auctions[k] = ns.db.auctions[k] or {}
	return ns.db.auctions[k]
end

-- Item counts in your bags (not bank, not equipped). tradableOnly skips soulbound items.
local function bagCounts(tradableOnly)
	local counts = {}
	if not (C_Container and C_Container.GetContainerNumSlots) then return counts end
	for bag = 0, 5 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = ns.BagSlot(bag, slot)   -- (kept for the moment: Common.lua)
			if info and info.itemID and not (tradableOnly and info.isBound) then
				counts[info.itemID] = (counts[info.itemID] or 0) + (info.stackCount or 1)
			end
		end
	end
	return counts
end
function ns.TradableBagCounts() return bagCounts(true) end
function ns.BagCounts() return bagCounts(false) end

-- ---------------------------------------------------------------- new posts: match to what left your bags

local before, pending = nil, {}
local atAH = false   -- (the baseline is only kept at the AH: else every bag change after one visit counted the bags)

local function Attribute()
	local now = bagCounts()
	if before and #pending > 0 then
		local drops = {}
		for item, q in pairs(before) do
			if (now[item] or 0) < q then drops[#drops + 1] = { item = item, qty = q - (now[item] or 0) } end
		end
		-- only when it's unambiguous: one post, one item gone. Otherwise the next full list sorts it out.
		if #pending == 1 and #drops == 1 then
			local dep = ns.data and ns.data.plan and ns.data.plan.deposit
			local hours = DURATION_HOURS[(dep and dep.duration) or 2] or 24
			ns.Auctions()[pending[1]] = { item = drops[1].item, qty = drops[1].qty, pq = drops[1].qty, status = "active",
				posted = time(), expires = time() + hours * 3600, t = time() }
		end
	end
	pending, before = {}, atAH and now or nil
end

-- ---------------------------------------------------------------- the full list from the AH

local function OnOwnedAuctions()
	local AH = C_AuctionHouse
	if not (AH and AH.GetNumOwnedAuctions) then return end
	local list, seen, now = ns.Auctions(), {}, time()
	local SOLD = (Enum and Enum.AuctionStatus and Enum.AuctionStatus.Sold) or 1
	-- 0.4.0 kept sold auctions under +ID; move them to -ID so they aren't counted twice
	local move = {}
	for key, a in pairs(list) do
		if key > 0 and a.status == "sold" then move[#move + 1] = key end
	end
	for _, key in ipairs(move) do
		list[-key] = list[-key] or list[key]
		list[key] = nil
	end
	for i = 1, AH.GetNumOwnedAuctions() or 0 do
		local info = AH.GetOwnedAuctionInfo(i)
		local id = info and info.auctionID
		if id and not secret(id) and info.itemKey and info.itemKey.itemID then
			-- a partly sold commodity listing shows up twice under one ID (the sold part and the rest),
			-- so the sold part is kept under -ID
			local sold = info.status == SOLD
			local key = sold and -id or id
			local old = list[key] or list[id] or {}
			-- (posted: when first seen, when the post itself wasn't matched to your bags; the daily bounty counts it.
			-- 2026-11-30 review)
			local first = list[key] == nil and list[id] == nil and not sold
			list[key] = { item = info.itemKey.itemID, qty = info.quantity or 1, buyout = info.buyoutAmount,
				status = sold and "sold" or "active", posted = old.posted or (first and now or nil), pq = old.pq,
				expires = (not sold and info.timeLeftSeconds) and (now + info.timeLeftSeconds) or old.expires,
				t = (sold and old.status == "sold") and old.t or now }
			seen[key] = true
		end
	end
	for key, a in pairs(list) do
		if key > 0 and not seen[key] and a.status == "active" then
			if seen[-key] then
				list[-key].pq = list[-key].pq or a.pq   -- all of it sold: the -ID entry covers it
				list[key] = nil
			else
				a.status, a.t = "mail", now        -- gone: expired or cancelled (item in the mail), or sold
			end
		end
	end
end

-- ---------------------------------------------------------------- notifications and the mailbox

local function OnNotification(kind, _, auctionID)
	local N = Enum and Enum.AuctionHouseNotification
	if not N or auctionID == nil or secret(auctionID) then return end
	local list = ns.Auctions()
	local a = list[auctionID]
	if not a then return end
	if kind == N.AuctionSold then
		a.status, a.t = "sold", time()
		list[-auctionID], list[auctionID] = a, nil
	elseif kind == N.AuctionExpired then
		a.status, a.t = "mail", time()
	end
end

local function OnMailbox()
	local now, list = time(), ns.Auctions()
	for id, a in pairs(list) do
		local expired = a.status == "active" and a.expires and a.expires < now
		if a.status == "mail" or expired or (a.status == "sold" and now - (a.t or 0) >= MAIL_DELAY)
			or now - (a.t or now) > KEEP_DAYS * 86400 then
			list[id] = nil
		end
	end
end

-- How many of an item you have listed right now (active, not past expiry).
function ns.Listed(itemID)
	local n, now = 0, time()
	for _, a in pairs(ns.db and ns.db.auctions and ns.db.auctions[ns.CharKey()] or {}) do
		if a.item == itemID and a.status == "active" and (not a.expires or a.expires > now) then n = n + (a.qty or 0) end
	end
	return n
end

-- the auctions of a character (this one unless named) that have ended since it last opened its mailbox, by item, the most
-- asked for first: { {item, qty, ask} }, and what was asked in all. They ran out or were canceled, and what didn't sell is
-- in the mail; one that ran out while you were away may have sold (2026-12-24, the play review: 14 maces back in two
-- mailboxes, counted as "goods you can sell" and no step said to fetch them)
function ns.AuctionsEnded(who)
	local out, by, asked, now = {}, {}, 0, time()
	for key, list in pairs(ns.db and ns.db.auctions or {}) do
		if type(list) == "table" and (who and tostring(key):match("^(.-) %- ") == who or not who and key == ns.CharKey()) then
			for _, a in pairs(list) do
				if type(a) == "table" and a.item and (a.status == "mail" or a.status == "active" and a.expires and a.expires < now) then
					local x = by[a.item]
					if not x then x = { item = a.item, qty = 0, ask = 0 }; by[a.item], out[#out + 1] = x, x end
					x.qty, x.ask = x.qty + (a.qty or 1), x.ask + (a.buyout or 0)
					asked = asked + (a.buyout or 0)
				end
			end
		end
	end
	table.sort(out, function(x, y) if x.ask ~= y.ask then return x.ask > y.ask end return x.item < y.item end)
	return out, asked
end

-- Summary for the plan window: count and market value of what's listed or on its way to you.
function ns.AuctionTotals()
	local n, value = 0, 0
	for _, a in pairs(ns.db and ns.db.auctions and ns.db.auctions[ns.CharKey()] or {}) do
		local it = ns.data and ns.data.items and ns.data.items[a.item]
		n = n + 1
		value = value + (a.qty or 0) * ((it and it.p) or 0)
	end
	return n, value
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "OWNED_AUCTIONS_UPDATED", "AUCTION_HOUSE_AUCTION_CREATED", "AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION",
	"PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "BAG_UPDATE_DELAYED" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, ...)
	if not ns.db then return end
	if event == "OWNED_AUCTIONS_UPDATED" then
		OnOwnedAuctions()
	elseif event == "AUCTION_HOUSE_AUCTION_CREATED" then
		local id = ...
		if id ~= nil and not secret(id) then
			pending[#pending + 1] = id
			C_Timer.After(0.5, Attribute)
		end
	elseif event == "AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION" then
		OnNotification(...)
	elseif event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" then
		local kind = ...
		local T = Enum and Enum.PlayerInteractionType
		if T and kind == T.Auctioneer then atAH, before, pending = true, bagCounts(), {} end
		if T and kind == T.MailInfo then OnMailbox() end
	elseif event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		local T = Enum and Enum.PlayerInteractionType
		if T and ... == T.Auctioneer then
			atAH = false
			if #pending == 0 then before = nil end   -- (a post still to be matched: Attribute lets it go)
		end
	elseif event == "BAG_UPDATE_DELAYED" and before then
		-- the bag update for a post can arrive before AUCTION_HOUSE_AUCTION_CREATED, so only ever raise the
		-- baseline here (loot, crafting); drops are left for Attribute to see
		for item, q in pairs(bagCounts()) do
			if q > (before[item] or 0) then before[item] = q end
		end
	end
end)
