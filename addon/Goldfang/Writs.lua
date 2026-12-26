-- Craftsman's Writs that pay (2026-12-22, from the owner's "new methods to make gold"): a writ is a one-time quest you can
-- buy, it asks for one crafted item, and a coin pouch and trade reputation come back. On the owner's auction house that day 109
-- of the 146 with a price cost less, writ and item together, than the pouch was likely to hold. Here: which ones pay for
-- this character at today's prices, by the zone they're handed in, without those already done (the game has no list of
-- them). WritData.lua has the quests (wowgold/writs.py).
local _, ns = ...

-- each tier: the level it asks and the most its pouch holds (Blizzard's hotfix notes, 8 December 2026: "up to 1 gold",
-- "up to 2 gold 50 silver", "up to 6 gold"), and the reputation
local TIERS = {
	{ level = 10, pouch = 10000, rep = 175 },
	{ level = 20, pouch = 25000, rep = 225 },
	{ level = 35, pouch = 60000, rep = 300 },
}
-- what a pouch holds on average, as a share of its most: players' averages before the notes doubled them were 35s of 50s,
-- 75s of 1g and 1g 52s of 2g (Wowhead's guide, its comments); the lowest of the three. Not measured since: the ones
-- you open are (below), and count more with each
local SHARE = 0.7
local POUCHES = { [284584] = 1, [284585] = 2, [284586] = 3 }   -- the Coin Pouch items (Wowhead's quest pages, 2026-12-22): tier
local ASSUMED = 4           -- SHARE counts as this many pouches opened, so one lucky or poor one doesn't swing the list
local SETTLE, GIVE_UP = 1, 15   -- seconds between looks at an opened pouch's money, and till it's left
local MIN_GAIN = 2000       -- copper: a writ that gains less isn't worth the walk
local ZONE_ABOVE = 5        -- a zone's quests this far over your level: too dangerous to go to for a writ
local NO_LEVEL = 55         -- a zone with no quest level to go by (Deadwind Pass): counted as a high one
local SCAN_FRESH = 86400
local FEW = 4               -- zones shown before "Show all"
local KEEP = 30             -- seconds the list is kept

local parsed, byWrit
local function all()
	if parsed then return parsed end
	parsed, byWrit = {}, {}
	for line in (ns.writData or ""):gmatch("[^\n]+") do
		local q, w, i, t, a, x, y, who = line:match("^(%d+),(%d+),(%d+),(%d),(%d+),([%d.]+),([%d.]+),(.*)$")
		if q then
			local r = { quest = tonumber(q), writ = tonumber(w), item = tonumber(i), tier = tonumber(t), area = tonumber(a),
				x = tonumber(x), y = tonumber(y), who = who }
			parsed[#parsed + 1] = r
			byWrit[r.writ] = r
		end
	end
	ns.writData = nil
	return parsed
end

-- what one costs to buy now: your own scan of the last day, the cheapest the companion saw at your auction house, else the
-- item's price (nil: not known). And whether it's up for sale at your auction house now: seen there in the last day, or by
-- the companion. One with none up can't be bought, whatever it usually costs. (Prices without any of your own house's
-- listings, the region's, can't tell: nil for every one)
-- live: ns.LiveTable(), looked up once for a whole list
-- (read: the price file's answer kept by item till a new file comes, twice the price, and one more when it's up)
local read, readOf = {}, nil
local function costs(id, live)
	local seen, at
	if not live or live[id] then seen, at = ns.Live(id) end
	if seen and seen > 0 and time() - (at or 0) < SCAN_FRESH then return seen, true end
	-- (Tooltip.lua's PriceInfo's "price" and "min", the two it needs of ten: ~300 of these a list)
	if readOf ~= ns.prices then read, readOf = {}, ns.prices end
	local k = read[id]
	if not k then
		local s = ns.prices and ns.prices[id]
		if type(s) ~= "string" then return nil end
		local price, min = s:match("^([^,]*),[^,]*,[^,]*,[^,]*,[^,]*,([^,]*)")
		min = tonumber(min)
		k = math.floor(min or tonumber(price or s:match("^[^,]*")) or 0) * 2 + (min and min > 0 and 1 or 0)
		read[id] = k
	end
	local up = k % 2 == 1
	return k > 1 and (k - k % 2) / 2 or nil, up or nil
end

-- (the writs handed in, by their place in the list, asked of the game once and again after a quest's handed in: every
-- one was asked each time the list was made, twice a minute on the move. 2026-12-23, the speed check)
local isDone, doneFn = nil, nil
do
	local f = CreateFrame("Frame")
	for _, e in ipairs({ "QUEST_TURNED_IN", "PLAYER_ENTERING_WORLD" }) do pcall(f.RegisterEvent, f, e) end
	f:SetScript("OnEvent", function() isDone = nil end)
end
local function doneAt(i, q)
	if not isDone or doneFn ~= ns.QuestDone then isDone, doneFn = {}, ns.QuestDone end
	local v = isDone[i]
	if v == nil then v = ns.QuestDone and ns.QuestDone(q) or false; isDone[i] = v end
	return v
end
-- (in your bags or bank: a second writ of the same is no use to this character)
local function have(id) return C_Item and C_Item.GetItemCount and (C_Item.GetItemCount(id, true, false, true, true) or 0) > 0 or false end

-- what a tier's pouch is counted at, and how many you've opened with their average (GoldfangDB.pouches: tier -> { n, c })
local function pouchPay(tier)
	local guess = TIERS[tier].pouch * SHARE
	local o = GoldfangDB and type(GoldfangDB.pouches) == "table" and GoldfangDB.pouches[tier]
	if type(o) ~= "table" or (o.n or 0) < 1 then return guess, 0 end
	return (guess * ASSUMED + o.c) / (ASSUMED + o.n), o.n, o.c / o.n
end
ns.PouchPay = pouchPay

-- a writ's figures: { cost, writCost, itemCost, gain, room, hasWrit, hasItem } (no more than eight: a ninth doubles its size), and
-- whether both are to be had; nil without a price for what you'd have to buy.
-- A writ you hold is paid for, whatever one costs now: at the price of buying it again, what you carried dropped off
-- every list once the next one up was dearer (2026-12-22, the product review). An item you hold still counts at what it
-- would sell for: a bag worth more than the pouch is better sold. cost: what's left to buy; room: what the pair would
-- gain bought today
local NONE = {}
local function figures(r, bags, bank, pay, w, writUp, live)
	if not (w or bags[r.writ] or bank[r.writ]) then return nil end
	local i, itemUp = costs(r.item, live)
	-- (the game is asked only about one that pays, or that your bags and bank held when last looked at: Holdings.lua)
	local pays = w and i and pay - w - i >= MIN_GAIN
	local hw = (pays or bags[r.writ] or bank[r.writ]) and have(r.writ) or false
	local hi = (pays or bags[r.item] or bank[r.item]) and have(r.item) or false
	if not ((w or hw) and (i or hi)) then return nil end
	w, i = w or 0, i or 0
	return { writCost = w, itemCost = i, cost = (hw and 0 or w) + (hi and 0 or i),
		gain = math.floor(pay - (hw and 0 or w) - (hi and i * 0.95 or i)), room = pay - w - i, hasWrit = hw, hasItem = hi },
		(writUp or hw) and (itemUp or hi)
end

-- the writs that pay for you now: { zones = { { area, gain, rows = { {r, f}, ... } }, ... }, n, gain, cost, done, total }
local kept, keptAt
function ns.WritsThatPay()
	local now = GetTime and GetTime() or 0
	if kept and now >= keptAt and now - keptAt < KEEP then return kept end
	local level = UnitLevel and UnitLevel("player") or 1
	local out, zones = { zones = {}, n = 0, gain = 0, cost = 0, done = 0, total = 0 }, {}
	local tells, live = false, ns.LiveTable() or NONE
	local held = ns.db and ns.db.held and ns.CharKey and ns.db.held[ns.CharKey()] or NONE
	local bags, bank = held.bags or NONE, held.bank or NONE
	local price, up, pay, reach, rest = {}, {}, {}, {}, {}
	for i, r in ipairs(all()) do
		out.total = out.total + 1
		local handed = doneAt(i, r.quest)
		if handed then out.done = out.done + 1 end
		if not handed and level >= TIERS[r.tier].level and (ns.ZoneLevel(r.area) or NO_LEVEL) <= level + ZONE_ABOVE then
			reach[#reach + 1] = r
			price[r], up[r] = costs(r.writ, live)
			tells = tells or up[r]
		else
			rest[#rest + 1] = r
		end
	end
	for _, r in ipairs(rest) do   -- (none in reach is up: is any writ, or can't your prices tell?)
		if tells then break end
		tells = select(2, costs(r.writ, live))
	end
	for tier = 1, #TIERS do pay[tier] = pouchPay(tier) end
	for _, r in ipairs(reach) do
		local f, toBeHad = figures(r, bags, bank, pay[r.tier], price[r], up[r], live)
		-- (both to be had: a writ whose potion nobody lists can't be handed in)
		if f and f.gain >= MIN_GAIN and (toBeHad or not tells) then
			local z = zones[r.area]
			if not z then
				z = { area = r.area, gain = 0, rows = {} }
				zones[r.area], out.zones[#out.zones + 1] = z, z
			end
			z.rows[#z.rows + 1] = { r = r, f = f }
			z.gain = z.gain + f.gain
			out.n, out.gain, out.cost = out.n + 1, out.gain + f.gain, out.cost + f.cost
		end
	end
	for _, z in ipairs(out.zones) do table.sort(z.rows, function(a, b) return a.f.gain > b.f.gain end) end
	table.sort(out.zones, function(a, b) return a.gain > b.gain end)
	kept, keptAt = out, now
	return out
end
function ns.WritsReset() kept, isDone = nil, nil end   -- (tests)

local function plain(c) return ns.MoneyApprox(c) end
local function nameOf(id) return ns.ItemName and ns.ItemName(id) or ("item " .. id) end
local function zoneOf(a) return ns.ZoneName and ns.ZoneName(a) or (C_Map and C_Map.GetAreaInfo and C_Map.GetAreaInfo(a)) or "?" end

-- how the pouches are counted, for the tip
local function pouchWords()
	local n, parts = 0, {}
	for tier = 1, #TIERS do
		local _, k, avg = pouchPay(tier)
		if k > 0 then
			n = n + k
			parts[#parts + 1] = string.format("%d of the \"up to %s\" pouch, %s on average", k, plain(TIERS[tier].pouch), plain(avg))
		end
	end
	if n == 0 then
		return "Goldfang counts a coin pouch at 70% of the most it can hold (1g, 2g 50s or 6g), so one pouch can pay more or less. " ..
			"It learns from the ones you open. "
	end
	return "You've opened " .. table.concat(parts, "; ") .. ". Goldfang counts your own pouches more with each one you open, and " ..
		"starts from 70% of the most one can hold. "
end

-- the Gold page's step: the writs worth the walk to their hand-in (WALK_MINS of yours each) that this much gold buys,
-- the zone you're in first (2026-12-23, the advice review: ~120g of them for a 60 with 500g, and only Details said so).
-- { n, gain, cost, zones = { { area, n, gain } }, more = zones after these } or nil. A few zones at a time: the next
-- come once these are handed in (a level 39, 20g short of the mount, was to put 21g in 50 writs over 14 zones)
local WALK_MINS = 2.5
local WRIT_ZONES = 3
function ns.WritsWorth(gold)
	local least, here = ns.MinuteWorth() * WALK_MINS, ns.MyArea and ns.MyArea()
	local out = { n = 0, gain = 0, cost = 0, zones = {}, more = 0 }
	local function take(z)
		if #out.zones >= WRIT_ZONES then
			for _, x in ipairs(z.rows) do if x.f.gain >= least then out.more = out.more + 1 return end end
			return
		end
		local t = { area = z.area, n = 0, gain = 0 }
		for _, x in ipairs(z.rows) do
			if x.f.gain >= least and out.cost + x.f.cost <= gold then
				t.n, t.gain = t.n + 1, t.gain + x.f.gain
				out.n, out.gain, out.cost = out.n + 1, out.gain + x.f.gain, out.cost + x.f.cost
			end
		end
		if t.n > 0 then out.zones[#out.zones + 1] = t end
	end
	-- (the guide on: the zones its route goes to, no other. "When you're there" was Duskwood for a Horde of 32 who never
	-- goes: gold tied up, or a trip for less than it costs. 2026-12-23, the advice review)
	local zones, route = ns.WritsThatPay().zones, nil
	if ns.GuideOn and ns.GuideOn() and (UnitLevel and UnitLevel("player") or 60) < 60 and ns.GuideZonesLeft then route = ns.GuideZonesLeft() end
	for _, z in ipairs(zones) do if z.area == here then take(z) end end
	for _, z in ipairs(zones) do if z.area ~= here and (not route or route[z.area]) then take(z) end end
	return out.n > 0 and out or nil
end

-- Details > Gold's part: the sum, then the zones, best first
local showAll = false
function ns.WritItems(items)
	if ns.IsBank and ns.PlayerName and ns.IsBank(ns.PlayerName()) then return end
	local w = ns.WritsThatPay()
	if w.n == 0 then return end
	items[#items + 1] = { header = "Craftsman's Writs", note = "each pays once a character · the Gold list has those worth a stop" }
	items[#items + 1] = { title = string.format("%d %s more than %s", w.n, w.n == 1 and "writ pays" or "writs pay", w.n == 1 and "it costs" or "they cost"),
		sub = string.format("%s%s", w.cost > 0 and string.format("Buy the writ and the item it asks for (about %s in all), then hand both in", plain(w.cost))
			or "You have what it takes: hand in the writ with its item",
			w.done > 0 and string.format(" · you've done %d of %d", w.done, w.total) or ""),
		value = "~" .. ns.UI.Coin(w.gain, true),
		tipTitle = "Craftsman's Writs",
		tip = pouchWords() ..
			"Each writ also gives 175 to 300 reputation with your trade faction. The item can't be soulbound when you hand it in." ..
			(ns.pricesAt and time() - ns.pricesAt > SCAN_FRESH and ns.PricesAgeWords and (" Prices are from " .. ns.PricesAgeWords() .. ".") or "") }
	local on = ns.WritBuyOn()
	items[#items + 1] = { title = "Buy them at the auction house", icon = "Interface\\Icons\\INV_Misc_Coin_02",
		sub = "Lists each writ and its item on the Goldfang AH panel's Buy tab, with the most to pay",
		pill = on and "on Buy tab" or "add to Buy tab", pillStyle = on and "good" or "info",
		click = on and "Click: take them off the Buy tab." or "Click: put them on the Buy tab.",
		onClick = function()
			ns.SetWritBuy(not on)
			if ns.RefreshDetails then ns.RefreshDetails() end
		end }
	for i, z in ipairs(w.zones) do
		if i > FEW and not showAll then break end
		local names, lines = {}, {}
		for _, x in ipairs(z.rows) do
			names[#names + 1] = nameOf(x.r.item)
			lines[#lines + 1] = string.format("%s: %s, %s. %s takes it.", nameOf(x.r.item),
				x.f.hasWrit and "you have the writ" or "writ " .. plain(x.f.writCost), x.f.hasItem and "you have the item" or "item " .. plain(x.f.itemCost),
				x.r.who ~= "" and x.r.who or "The place on your map")
		end
		local first = z.rows[1].r
		items[#items + 1] = { title = string.format("%s: %d %s", zoneOf(z.area), #z.rows, #z.rows == 1 and "writ" or "writs"),
			sub = table.concat(names, ", "), value = "~" .. ns.UI.Coin(z.gain, true), icon = "Interface\\Icons\\INV_Misc_Note_02",
			tipTitle = zoneOf(z.area), tip = table.concat(lines, "\n"),
			click = "Click: point the arrow to " .. (first.who ~= "" and first.who or "the hand-in") .. ".",
			onClick = function()
				if ns.ArrowOverride then
					ns.ArrowOverride({ area = first.area, x = first.x, y = first.y }, first.who ~= "" and first.who or nameOf(first.writ),
						"hand in the writ", "arrive")
				end
			end }
	end
	if #w.zones > FEW then
		items[#items + 1] = { title = showAll and "Show the best zones only" or string.format("Show all %d zones", #w.zones), dim = true,
			click = showAll and "Click: show fewer." or "Click: show them all.", onClick = function()
				showAll = not showAll
				if ns.RefreshDetails then ns.RefreshDetails() end
			end }
	end
end

-- the AH panel's Buy tab, once you've put them there (per character): each writ that pays and the item it asks for,
-- whichever you don't have yet, by zone. A click searches the auction house for it and you buy it (writs and gear are
-- single auctions, which Goldfang doesn't buy). The most to pay leaves MIN_GAIN: what the pair gains is split between them,
-- half each also once you have one of the two (what you paid for it isn't known: it may have been its most)
local SHOP_ROWS = 24
function ns.WritBuyOn() return ns.db and ns.db.writBuy and ns.db.writBuy[ns.CharKey()] or false end
function ns.SetWritBuy(on)
	if not ns.db then return end
	ns.db.writBuy = ns.db.writBuy or {}
	ns.db.writBuy[ns.CharKey()] = on and true or nil
	if ns.RefreshAH then ns.RefreshAH() end
end
function ns.WritBuyItems(items)
	if not ns.WritBuyOn() then return end
	local w = ns.WritsThatPay()
	local rows, more, ready = {}, 0, 0
	for _, z in ipairs(w.zones) do
		for _, x in ipairs(z.rows) do
			local need = {}
			if not have(x.r.writ) then need[#need + 1] = { x.r.writ, x.f.writCost } end
			if not have(x.r.item) then need[#need + 1] = { x.r.item, x.f.itemCost } end
			if #need == 0 then ready = ready + 1 end
			for _, n in ipairs(need) do
				if #rows >= SHOP_ROWS then
					more = more + 1
				else
					local id, most = n[1], math.floor(n[2] + math.max(0, x.f.room - MIN_GAIN) / 2)
					rows[#rows + 1] = { item = id, title = nameOf(id), showItem = true,
						sub = (id == x.r.writ and "The writ" or "For the writ") .. " · " .. zoneOf(z.area) .. " · about " .. plain(n[2]),
						value = "|cff8d8b85max|r " .. ns.UI.Coin(most, true),
						click = "Click: search the auction house for it. You buy it there.",
						onClick = function() ns.AHSearch(id) end }
				end
			end
		end
	end
	if #rows == 0 and ready == 0 then return end
	items[#items + 1] = { header = "Craftsman's Writs", note = "click one to search for it, then buy it yourself" }
	for _, r in ipairs(rows) do items[#items + 1] = r end
	if #rows > 0 then items[#items + 1] = { text = "|cff8d8b85What you buy stays on this list until you take it out of the mailbox.|r" } end
	if more > 0 then items[#items + 1] = { text = string.format("+ %d more, once you have some of these.", more) } end
	if ready > 0 then
		items[#items + 1] = { text = string.format("%d %s ready to hand in: Details > Gold points the arrow.", ready, ready == 1 and "writ is" or "writs are") }
	end
end

-- a writ's tooltip: whether this character has done it, where it goes, and what it asks against what it pays
local FIRST, LAST = 264011, 264160   -- (the writs' item ids: nothing's read for any other item's tooltip)
function ns.WritLines(id)
	if type(id) ~= "number" or id < FIRST or id > LAST then return nil end
	all()
	local r = byWrit[id]
	if not r then return nil end
	if ns.QuestDone and ns.QuestDone(r.quest) then return { { "This writ", "|cffe06060already done on this character|r" } } end
	local lines = { { "Hand in", (r.who ~= "" and (r.who .. ", ") or "") .. zoneOf(r.area) } }
	local i = costs(r.item)
	if i then
		lines[#lines + 1] = { "The item it asks for", "about " .. plain(i) }
		lines[#lines + 1] = { "The pouch pays", "up to " .. plain(TIERS[r.tier].pouch) .. ", about " .. plain((pouchPay(r.tier))) }
	end
	return lines
end

-- What a pouch really held: opened from your bags, it goes and your money rises. Its count and your money are read before
-- and after, once both have stopped moving, so several opened in a row are counted together. Anything else that pays in
-- the meantime (a quest, a merchant, the mail) drops the look: a pouch missed costs nothing, a wrong one stays
local opening
local function pouchCount(id) return C_Item and C_Item.GetItemCount and C_Item.GetItemCount(id) or 0 end
local function settle()
	local o = opening
	if not o then return end
	local gone, got = o.had - pouchCount(o.id), GetMoney() - o.money
	if gone >= 1 and got > 0 and gone == o.gone and got == o.got then
		opening = nil
		local tier = POUCHES[o.id]
		if got <= gone * TIERS[tier].pouch * 2 then   -- (more than twice the most: some of it came from elsewhere)
			GoldfangDB.pouches = type(GoldfangDB.pouches) == "table" and GoldfangDB.pouches or {}
			local p = GoldfangDB.pouches[tier] or { n = 0, c = 0 }
			p.n, p.c = p.n + gone, p.c + got
			GoldfangDB.pouches[tier] = p
			kept = nil
		end
		return
	end
	o.gone, o.got = gone, got
	if GetTime() - o.t > GIVE_UP then opening = nil return end
	C_Timer.After(SETTLE, settle)
end
local paying = {}   -- windows open that pay money too
if hooksecurefunc and C_Container and C_Container.UseContainerItem then
	hooksecurefunc(C_Container, "UseContainerItem", function(bag, slot)
		if next(paying) or not GoldfangDB then return end
		local info = C_Container.GetContainerItemInfo(bag, slot)
		local id = info and info.itemID
		if not id or (ns.Secret and ns.Secret(id)) or not POUCHES[id] then return end
		if opening and opening.id == id then opening.t = GetTime() return end   -- (one more of the same: counted together)
		if opening then opening = nil return end                                 -- (two kinds at once: can't be told apart)
		opening = { id = id, had = pouchCount(id), money = GetMoney(), t = GetTime() }
		C_Timer.After(SETTLE, settle)
	end)
end
local PAYS = { MERCHANT_SHOW = "m", MERCHANT_CLOSED = "m", MAIL_SHOW = "p", MAIL_CLOSED = "p", TRADE_SHOW = "t", TRADE_CLOSED = "t" }
local f = CreateFrame("Frame")
pcall(f.RegisterEvent, f, "QUEST_TURNED_IN")
for e in pairs(PAYS) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function(_, event, quest)
	opening = nil
	for _, z in ipairs(event == "QUEST_TURNED_IN" and kept and kept.zones or NONE) do
		for _, x in ipairs(z.rows) do
			if x.r.quest == quest then kept = nil return end   -- (a writ just handed in isn't one to buy again)
		end
	end
	if PAYS[event] then paying[PAYS[event]] = event:find("_SHOW", 1, true) and true or nil end
end)
