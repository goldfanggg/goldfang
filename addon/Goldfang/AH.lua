-- Goldfang AH panel: post the plan's items, cancel undercut auctions and buy the plan's mats yourself,
-- without another AH addon, flip underpriced listings the pipeline found, and snipe: browse the whole AH for price errors,
-- one scan per click. It opens next to the auction house.
--
-- One click = one action, as Blizzard's rules require (the game only accepts posts, cancels and purchases from a
-- hardware click): each click of the big button sends one search, one post, one cancel, or one step of a purchase,
-- and the button then shows what the next click will do. Nothing runs on a timer, in a loop or by itself.
--
-- Price: 1c under the cheapest listing by another seller, never under your floor (the pipeline's "post at least").
-- No other sellers: the market price (or the floor if that's higher). Cheapest under the floor: hold the item.
-- Only AH calls known to work on Forever.
local _, ns = ...

local GOLD, GREY, GREEN, RED, WHITE = "|cffd4af37", "|cff9d9d9d", "|cff40c040", "|cffe06060", "|cffffffff"
local TIMEOUT = 10   -- seconds to wait for the AH to answer before the button works again
local TITLE_H = 22
local FINISHED = { done = true, skipped = true, hold = true, ok = true, pricey = true, none = true, found = true }

local panel
local tab = "post"
local lists = {}          -- tab -> tasks, built when the panel opens (Refresh rebuilds)
local SCAN_FRESH = 15 * 60   -- seconds: a Scan prices this recent settles the post list (fromScan)
local decidePost, fromScan   -- (below: what the AH answered)
local busy                -- the click we're waiting on: { kind, task, at, qty }
local ownedLoaded = false

local secret = ns.Secret
local function name(item) return ns.ItemName(item) end
local function have(item) return C_Item.GetItemCount(item, true, false, true, true) or 0 end
local function duration()
	local dep = ns.data and ns.data.plan and ns.data.plan.deposit
	return (dep and dep.duration) or 2
end

-- Price to post one unit at, given the cheapest listing by someone else (nil = nobody else). nil = hold.
-- (scale: a version of gear priced apart, its price against the item's: ns.VersionScale)
function ns.AHPostPrice(item, low, scale)
	local floor = ns.Floor and ns.Floor(item)
	if floor and scale then floor = math.floor(floor * scale + 0.5) end
	local rule = ns.PostRule and ns.PostRule(item)   -- your posting rule: its undercut, normal and max (its min is in the floor)
	if low then
		local p = low - ((rule and rule.uc) or 1)
		if floor and p < floor then return nil end
		if rule and rule.mx and p > rule.mx then p = math.max(rule.mx, floor or 0) end   -- above max: post at max
		return math.max(p, 1)
	end
	if rule and rule.nm then return math.max(rule.nm, floor or 0) end   -- nobody else selling: your normal price
	local it = ns.data and ns.data.items and ns.data.items[item]
	local p = math.max(floor or 0, ((it and it.p) or 0) * (scale or 1))
	return p > 0 and math.floor(p + 0.5) or nil
end

-- ---------------------------------------------------------------- task lists

-- Goldfang on its own (no companion plan): what's in your bags that your own AH scans have a price for, worth posting
local LIVE_DAYS = 7
local function bagsWithPrices()
	local bags, out = ns.TradableBagCounts(), {}
	for item, n in pairs(bags) do
		local price, at = ns.Live(item)
		if n > 0 and price and time() - (at or 0) < LIVE_DAYS * 86400 and price * n >= 50 then
			out[#out + 1] = { kind = "post", item = item, qty = n, step = "scan", value = price * n }
		end
	end
	table.sort(out, function(a, b) return a.value > b.value end)
	return out
end

-- no more than sells (2026-11-29, smarter selling: "how many to post a day without flooding the market"): a post
-- task capped at about what sells in an auction's time (Gold.lua's ns.PostCap); the rest stays in your bags for when
-- those have sold. Your own resale buys too.
local function capped(list)
	for _, t in ipairs(list) do
		local cap, spd = nil, nil
		if ns.PostCap then cap, spd = ns.PostCap(t.item) end
		if cap and t.qty > cap then
			t.held = t.qty - cap
			t.qty = cap
			t.capNote = string.format("posting %d of %d: about %s sell%s a day here, the rest once these have", cap, cap + t.held,
				spd >= 10 and string.format("%d", spd) or string.format("%.1f", spd), spd == 1 and "s" or "")
		end
	end
	return list
end

-- what the post list holds back (shown under it, so the tab never says "nothing to do" while it's holding things:
-- 2026-12-09, the owner: five things in the bags, "Nothing left to do here", each held only in its tooltip)
local heldPost = { dip = {}, raid = {}, craft = {} }
local function buildPost()
	heldPost = { dip = {}, raid = {}, craft = {} }
	if not (ns.HasCompanion and ns.HasCompanion()) then return fromScan(capped(bagsWithPrices())) end
	local plan = ns.BuildPlan(GetMoney(), ns.PlayerName(), have)
	local now, _, _, _, _, raidHold, dipHold = ns.PostQueue(plan, math.max(0, GetMoney() - (plan.spent or 0)))
	local bags, out = ns.TradableBagCounts(), {}
	-- (what your crafting keeps, said under the list: "Kept for Blacksmithing: Gold Bar 11, ...". 2026-12-14, the owner)
	local keep, keepProf = {}, {}
	if ns.CraftKeep then keep, keepProf = ns.CraftKeep(ns.PlayerName()) end
	for item, q in pairs(keep or {}) do
		local held = math.min(q, bags[item] or 0)
		if held > 0 then
			local p = keepProf[item] or "your crafting"
			heldPost.craft[p] = heldPost.craft[p] or {}
			table.insert(heldPost.craft[p], { item = item, qty = held })
		end
	end
	for kind, list in pairs({ dip = dipHold or {}, raid = raidHold or {} }) do
		for _, x in ipairs(list) do
			local q = math.min(x.qty, bags[x.item] or 0)
			if q > 0 then heldPost[kind][#heldPost[kind] + 1] = { item = x.item, qty = q, value = x.value } end
		end
	end
	for _, x in ipairs(now) do
		local q = math.min(x.qty, bags[x.item] or 0)   -- crafts you haven't made yet aren't in your bags
		if q > 0 then out[#out + 1] = { kind = "post", item = x.item, qty = q, step = "scan" } end
	end
	-- what you bought to resell (flip, snipe, reset, vendor flip) in the last 14 days and still have: the plan doesn't
	-- list it (crates and other consumables never are), so without this it would be bought and forgotten. It goes
	-- first: it's the most time-sensitive thing you hold (a flip's margin, or a buy into a reset that can end any hour).
	-- bought by any of your characters: crates one character sniped and mailed to the bank are still to resell (2026-11-14)
	local resale, seen, since = {}, {}, time() - 14 * 86400
	for _, x in ipairs(ns.db and ns.db.purchases or {}) do
		if (x.t or 0) >= since and ns.IsResaleBuy(x.s) and not seen[x.i] and (bags[x.i] or 0) > 0 then
			seen[x.i] = true
			resale[#resale + 1] = { kind = "post", item = x.i, qty = bags[x.i], step = "scan", resale = true }
		end
	end
	for _, t in ipairs(out) do
		if not seen[t.item] then resale[#resale + 1] = t; seen[t.item] = true end
	end
	-- (what a crafting climb would rather sell than make a mat from: the Silver Ore beside bought Silver Bars, 2026-12-14)
	for _, x in ipairs(ns.BuyOverHeld and ns.BuyOverHeld() or {}) do
		if not seen[x.item] then resale[#resale + 1] = { kind = "post", item = x.item, qty = x.qty, step = "scan" }; seen[x.item] = true end
	end
	return fromScan(capped(resale))
end

local function buildCancel()
	local A, out, byItem = C_AuctionHouse, {}, {}
	if not (A and A.GetNumOwnedAuctions) then return out end
	local SOLD = (Enum and Enum.AuctionStatus and Enum.AuctionStatus.Sold) or 1
	for i = 1, A.GetNumOwnedAuctions() or 0 do
		local info = A.GetOwnedAuctionInfo(i)
		local id = info and info.auctionID
		if id and not secret(id) and info.status ~= SOLD and info.itemKey and info.itemKey.itemID and info.buyoutAmount then
			local item = info.itemKey.itemID
			local t = byItem[item]
			if not t then
				t = { kind = "cancel", item = item, itemKey = info.itemKey, auctions = {}, step = "scan" }
				byItem[item], out[#out + 1] = t, t
			end
			-- buyoutAmount is per unit for commodities, as the default UI's Auctions tab shows it
			t.auctions[#t.auctions + 1] = { id = id, qty = info.quantity or 1, unit = info.buyoutAmount }
		end
	end
	return out
end

local function buildBuy()
	local plan, out, byItem = ns.BuildPlan(GetMoney(), ns.PlayerName(), have), {}, {}
	local function add(item, qty, price)
		local t = byItem[item]
		if t then t.qty = t.qty + qty; return end
		t = { kind = "buy", item = item, qty = qty, max = math.floor(price * ns.MaxPricePct() / 100), step = "quote" }
		byItem[item], out[#out + 1] = t, t
	end
	-- the plan's buys count everything you hold as theirs; what the Crafting tab's added stretch takes from your bags and
	-- bank isn't there for them (2026-11-14 review: both lists subtracted the same stock, so the sum under-bought)
	local reserved = ns.CraftReserved and ns.CraftReserved(ns.PlayerName()) or {}
	-- (the gold plan's, once you've added them: Today's "Buy on the AH" step. 2026-12-14, the owner, only doing his
	-- Blacksmithing, saw Mageroyal and fish for crafts he'd never opened)
	for _, b in ipairs(ns.PlanBuyOn and ns.PlanBuyOn() and plan.buy or {}) do
		if not b.vendor and b.price then add(b.item, b.qty + math.min(reserved[b.item] or 0, have(b.item)), b.price) end
	end
	-- Crafting mats you added from the Crafting tab's shopping list ("Add to the AH Buy tab")
	local planN, craft = #out, ns.CraftBuys and ns.CraftBuys(ns.PlayerName()) or {}
	for _, b in ipairs(craft) do add(b.item, b.qty, b.price) end
	-- (what it found, kept for a look afterwards: 2026-12-20, the owner, the Crafting tab's "on Buy tab" beside a Buy
	-- tab with "Nothing to buy", not seen in tests)
	if ns.db then
		local flags = ns.db.craftBuy and ns.db.craftBuy[ns.CharKey()]
		local f = {}
		for prof, skill in pairs(flags or {}) do f[#f + 1] = prof .. "=" .. tostring(skill) end
		ns.db.buyLook = { t = time(), key = ns.CharKey(), flags = table.concat(f, ","), craft = #craft, plan = planN,
			planOn = (ns.PlanBuyOn and ns.PlanBuyOn()) and true or false }
	end
	return out
end

-- Flips: listings in the pipeline's last hourly AH snapshot priced well under what they resell for (wowgold.opportunities).
-- The snapshot can be hours old, so every buy gets a live price first and is skipped if it's over the max. Gold kept
-- out of the plan (/gf reserve) is never spent on flips.
local function buildFlip()
	local f, out = ns.data and ns.data.plan and ns.data.plan.flips, {}
	if not ns.FlipsFresh() then return out end   -- an old list: the live check sees today's price, not today's resale
	local budget = math.max(0, GetMoney() - (ns.Reserve and ns.Reserve() or 0))
	-- strict flips first, then hold flips (bought well under what it sells for over time; may sit before it sells)
	local all = {}
	for _, x in ipairs(f and f.list or {}) do all[#all + 1] = x end
	for _, x in ipairs(ns.HoldsOn() and f and f.hold or {}) do all[#all + 1] = x end   -- paused unless /gf holds
	for _, x in ipairs(all) do
		if not (ns.FlipChecked and ns.FlipChecked(x.item, x.max)) then   -- worked already at this price: not again
			local qty = x.qty
			while qty > 0 and qty * x.max > budget do qty = qty - 1 end
			if qty > 0 then
				out[#out + 1] = { kind = "buy", flip = true, hold = x.hold, item = x.item, qty = qty, max = x.max, sell = x.sell, step = "quote" }
				budget = budget - qty * x.max
			end
		end
	end
	return out
end

-- Snipe: one click browses the whole AH (C_AuctionHouse.SendBrowseQuery: the cheapest listing
-- of every item on sale, cheapest first) and flags anything listed under its deal price, by the pipeline's prices
-- (wowgold.opportunities.snipe_prices). Commodities then get a live search (ns.SnipeDeal decides from their listings)
-- and the usual get-a-price / buy clicks. Gear and other single items are listed for you to check and buy yourself:
-- one price per item can't tell a good random suffix from a bad one. The browse comes in pages: each further page is
-- one more click ("Load more").
-- Auto-scan (the Start/Stop toggle, your choice on 2026-11-13): while it's on, the searches repeat by themselves:
-- the browse, its pages, and the live check of each candidate. Searches only: every purchase step is
-- still one click. It stops when you leave the Snipe tab or close the AH.
-- Deals build up in a list (2026-11-16, the owner: "build a list which I can buy or skip ... leave it running and then
-- do something, come back and buy what I want"): each deal found plays a sound and goes on the list, and the scan
-- carries on. You click a deal (or the button: the best one) to buy it, and auto-scan waits while you're on it. The live
-- price is got again before every purchase and checked against the deal's max, so an old deal can't cost more.
local SNIPE_MARGIN, SNIPE_MIN_PROFIT = 0.15, 100   -- as FLIP_MIN_MARGIN / FLIP_MIN_PROFIT in the pipeline
local KEEP = ns.AH_KEEP   -- (what the AH's 5% cut leaves you: Core.lua)
local GEAR_MIN_PROFIT = 1000   -- gear you buy and relist by hand: only listed if it makes 10s+ after the cut

local ahOpen = false   -- the auctioneer window is open (the main window's steps open AH tabs only then)
local lastSnipe   -- the Snipe task searched last, so its result stays in view after the button moves on
local noDeal = {}    -- item -> { price, at }: checked and no deal at that price; auto-scan doesn't recheck it for a while
local NO_DEAL_FOR = 300
local snipeBought = 0   -- this AH visit, across scans
local RESCAN = 10       -- auto-scan: seconds between full browses once the whole AH has been checked
local auto = { on = false, scans = 0, lastFull = -RESCAN, lastAsk = -10, pauseUntil = 0 }
function ns.SnipeAutoOn() return auto.on end   -- the price scan (Scan.lua) won't start while this pages the AH
local PAGE_GAP, BACK_OFF = 2, 6   -- auto-scan: seconds between AH requests, and after an "Internal auction error"
local scan = { sent = false, full = false, checked = 0, ids = {}, gear = {} }
local deals, gearFound, focus = {}, {}, nil   -- this AH visit: deals to buy or skip, gear to check, the deal you're on
local FOCUS_IDLE = 45   -- seconds: a deal you clicked and then left lets auto-scan carry on

-- a deal found: on the list, best first (one entry per item: a newer find replaces an older one you're not on)
local function addDeal(d)
	for i, x in ipairs(deals) do
		if x.item == d.item and not FINISHED[x.step] then
			if x == focus then return end
			table.remove(deals, i)
			break
		end
	end
	deals[#deals + 1] = d
	table.sort(deals, function(a, b)
		local fa, fb = FINISHED[a.step] and 1 or 0, FINISHED[b.step] and 1 or 0
		if fa ~= fb then return fa < fb end
		return (a.profit or 0) > (b.profit or 0)
	end)
end

local ago = ns.Ago   -- (Core.lua)

local function snipeBudget() return math.max(0, GetMoney() - (ns.Reserve and ns.Reserve() or 0)) end
local function snipeMaxPay(x) return math.floor((x.sell * KEEP - x.dl) / (1 + SNIPE_MARGIN)) end

local function buildSnipe()
	scan, lastSnipe = { sent = false, full = false, checked = 0, ids = {}, gear = {} }, nil
	return {}
end

-- One batch of browse results: each item listed under its deal price (and within your spare gold) becomes a candidate.
local function onBrowse(results)
	scan.error = nil
	local P, budget = ns.data and ns.data.plan and ns.data.plan.snipe or {}, snipeBudget()
	lists.snipe = lists.snipe or {}
	for _, r in ipairs(results or {}) do
		local id, min = r.itemKey and r.itemKey.itemID, r.minPrice
		if id and min and not secret(id) and not secret(min) and not scan.ids[id] then
			scan.ids[id], scan.checked = true, scan.checked + 1
			-- the cheapest listing of every item on the AH, right now: the live price tooltips, holds and the plan use
			-- (not when the cheapest might be yours)
			if not r.containsOwnerItem then
				ns.SetLive(id, min, time())
			end
			local x = P[id]   -- { s = sells for, d = deposits lost, c = cap, g = 1 for gear } (packed records: Pack.lua)
			local maxPay = x and snipeMaxPay({ sell = x.s, dl = x.d })
			local known = noDeal[id] and noDeal[id].price == min and time() - noDeal[id].at < NO_DEAL_FOR
			if maxPay and min <= maxPay and min <= budget and not known then
				local profit = math.floor(x.s * KEEP - x.d - min)
				if x.g and (profit < GEAR_MIN_PROFIT or not ns.HoldsOn()) then
					-- a few silver isn't worth buying and relisting by hand; and gear is paused unless /gf holds
				elseif x.g then
					noDeal[id] = { price = min, at = time() }   -- not checked again until its price changes
					local seen = false
					for _, g in ipairs(gearFound) do seen = seen or (g.item == id and g.price == min) end
					if not seen then
						gearFound[#gearFound + 1] = { item = id, price = min, sell = x.s, profit = profit, found = time() }
						table.sort(gearFound, function(a, b) return a.profit > b.profit end)
						if ns.SnipeAlert then ns.SnipeAlert() end
					end
				else
					table.insert(lists.snipe, { kind = "snipe", snipe = true, item = id, sell = x.s, dl = x.d, cap = x.c, maxPay = maxPay,
						listed = min, step = "scan" })
				end
			end
		end
	end
	local A = C_AuctionHouse
	if A.HasFullBrowseResults then scan.full = A.HasFullBrowseResults() and true or false else scan.full = true end
end


-- The best buy in the current search results for a Snipe task, the pipeline's flip rule on live listings: cheapest
-- first, each unit must still clear the margin against the resale price (the market price, or 1c under the next
-- listing left once you've bought), at most t.cap units and `budget` copper. Returns {qty, max, cost, sell, profit}
-- or nil, and the cheapest listing by someone else.
-- Other sellers' listings of a commodity in the current search results: { {unit price, quantity}, ... } cheapest first.
local function commodityLevels(item)
	local AH, levels = C_AuctionHouse, {}
	for i = 1, math.min(AH.GetNumCommoditySearchResults(item) or 0, 50) do
		local info = AH.GetCommoditySearchResultInfo(item, i)
		local price = info and info.unitPrice
		if price and not secret(price) then
			local q = (info.quantity or 0) - (info.numOwnerItems or 0)   -- never your own listings
			if q > 0 then levels[#levels + 1] = { price, q } end
		end
	end
	table.sort(levels, function(a, b) return a[1] < b[1] end)
	return levels
end

-- Post tab: buy the few cheapest listings instead of undercutting them? Worth it when posting everything (yours and
-- what you bought) 1c under the next listing beats undercutting the cheap ones by RESET_MIN_GAIN, every bought unit
-- resells for 5%+ more than it cost after the cut, you'd buy no more than you're posting, and it fits your spare gold.
-- Returns { qty, max, post, gain } or nil. Looks at most RESET_LEVELS price levels deep.
local RESET_LEVELS, RESET_MIN_GAIN = 3, 100
function ns.ResetPlan(t, levels, floor, budget)
	local best, k, cost = nil, 0, 0
	local undercut = levels[1] and levels[1][1] - 1
	local held = not undercut or (floor and undercut < floor)
	for j = 1, math.min(RESET_LEVELS, #levels - 1) do
		local unit, qty = levels[j][1], levels[j][2]
		k, cost = k + qty, cost + unit * qty
		if k > t.qty or cost > budget then break end
		local post = levels[j + 1][1] - 1
		if (not floor or post >= floor) and post * KEEP >= unit * 1.05 then
			-- what posting brings in either way (held: nothing now)
			local gain = (t.qty + k) * post * KEEP - cost - (held and 0 or t.qty * undercut * KEEP)
			if gain >= RESET_MIN_GAIN and (not best or gain > best.gain) then
				best = { qty = k, max = unit, post = post, gain = math.floor(gain) }
			end
		end
	end
	return best
end

function ns.SnipeDeal(t, budget)
	local levels = commodityLevels(t.item)
	local best, taken, cost = nil, 0, 0
	for i, l in ipairs(levels) do
		local unit, qty = l[1], l[2]
		local q = math.min(qty, t.cap - taken)
		while q > 0 and cost + q * unit > budget do q = q - 1 end
		if q <= 0 then break end
		local rest = (q == qty and levels[i + 1]) and levels[i + 1][1] or unit
		local sell = math.min(t.sell, rest - 1)
		local net = sell * KEEP - t.dl
		if net < unit * (1 + SNIPE_MARGIN) then break end
		taken, cost = taken + q, cost + q * unit
		local profit = taken * net - cost
		if profit >= SNIPE_MIN_PROFIT and (not best or profit > best.profit) then
			best = { qty = taken, max = unit, cost = cost, sell = sell, profit = math.floor(profit) }
		end
		if q < qty then break end
	end
	return best, levels
end

-- Why a search found no deal, in words: nothing listed, too dear, or cheap but with more listings right behind it
-- (you'd have to resell under those, which leaves no margin), or more than your gold.
local function noDealWhy(t, levels, budget)
	if #levels == 0 then return "none listed" end
	local c = levels[1][1]
	if c > budget then return string.format("cheapest %s, more than your spare gold", ns.Money(c)) end
	if c > t.maxPay then
		return string.format("cheapest %s, over the %s a deal needs (it sells for ~%s)", ns.Money(c), ns.Money(t.maxPay), ns.Money(t.sell))
	end
	local nxt = levels[2] and levels[2][1] or c
	return string.format("cheapest %s, but more are listed at %s: reselling under those leaves no 15%% margin", ns.Money(c), ns.Money(nxt))
end

local BUILD = { post = buildPost, cancel = buildCancel, buy = buildBuy, flip = buildFlip, snipe = buildSnipe }

-- waiting on the AH's answer to a click; the button comes back after TIMEOUT if it never answers
local function wait(kind, t, qty)
	busy = { kind = kind, task = t, qty = qty, at = GetTime() }
	C_Timer.After(TIMEOUT + 0.1, function() ns.RefreshAH() end)
end

local function waiting()
	return busy ~= nil and GetTime() - busy.at < TIMEOUT
end

local function browse()
	local A, F, S = C_AuctionHouse, Enum.AuctionHouseFilter, Enum.AuctionHouseSortOrder
	local filters = {}
	if F and F.PoorQuality and F.ArtifactQuality then
		for i = F.PoorQuality, F.ArtifactQuality do filters[#filters + 1] = i end   -- every quality, as the AH addons ask
	end
	lists.snipe, lastSnipe = {}, nil
	scan = { sent = true, full = false, checked = 0, ids = {}, gear = {} }
	A.SendBrowseQuery({ searchString = "", sorts = { { sortOrder = S and S.Price or 0, reverseSort = false },
		{ sortOrder = S and S.Name or 1, reverseSort = false } }, filters = filters, itemClassFilters = {} })
	wait("browse")
end

local function browseMore()
	C_AuctionHouse.RequestMoreBrowseResults()
	wait("browse")
end

local function nextCandidate()
	for _, t in ipairs(lists.snipe or {}) do
		if not FINISHED[t.step] then return t end
	end
end

local function openDeal()
	if focus and not FINISHED[focus.step] then return focus end
	for _, d in ipairs(deals) do
		if not FINISHED[d.step] then return d end
	end
end

local function current()
	if tab == "snipe" then return openDeal() or nextCandidate() end
	for _, t in ipairs(lists[tab] or {}) do
		if not FINISHED[t.step] then return t end
	end
end

-- ---------------------------------------------------------------- one action per click

local function findSlot(item)
	for bag = 0, 5 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = C_Container.GetContainerItemInfo(bag, slot)
			if info and info.itemID == item and not info.isBound then return bag, slot end
		end
	end
end

-- the bag item a post of gear goes from, and which version it is (2026-12-19, the owner: "different versions are worth
-- different prices"): its slot, its exact item key (a random suffix's search shows that version's listings only) and
-- its link (its price: Tooltip.lua's ns.VariantPrice). Nothing for a stack of a commodity: one price, whoever made it
local function postSource(t)
	local bag, slot = findSlot(t.item)
	if not bag then return nil end
	local A = C_AuctionHouse
	local loc = ItemLocation:CreateEmpty()
	loc:SetBagAndSlot(bag, slot)
	local ok, status = pcall(A.GetItemCommodityStatus, loc)
	if not ok or status ~= Enum.ItemCommodityStatus.Item then return nil end
	local info = C_Container.GetContainerItemInfo(bag, slot)
	local link = info and info.hyperlink
	local key
	if A.GetItemKeyFromItem then
		local ok2, k = pcall(A.GetItemKeyFromItem, loc)
		key = ok2 and type(k) == "table" and k or nil
	end
	return bag, slot, key, (type(link) == "string" and not secret(link)) and link or nil
end

-- a post's name: the version in your bags when the item comes in versions (2026-12-20, the owner: the Post tab said
-- "Robust Girdle of the Tiger" for a Robust Girdle of Arcane Protection), else the item's. The bag item is looked up
-- once; each search looks again (postSource), as the next one can be another version
local function postName(t)
	if t.kind == "post" and not t.link and not t.linkLooked then
		t.linkLooked = true
		local bag, slot = findSlot(t.item)
		local info = bag and C_Container.GetContainerItemInfo(bag, slot)
		local l = info and info.hyperlink
		t.link = (type(l) == "string" and not secret(l)) and l or nil
	end
	local l = t.kind == "post" and t.link
	local n = l and ns.VariantKey and ns.VariantKey(l) and l:match("|h%[(.-)%]|h")
	if n and n ~= "" then return n end
	return name(t.item)
end
ns.AHPostName = postName   -- (tests)

local function search(t)
	local A = C_AuctionHouse
	if t.kind == "post" then   -- (gear: the version in your bags, looked at again each time: the next one can be another)
		t.bag, t.slot, t.itemKey, t.link = postSource(t)
	end
	A.SendSearchQuery(t.itemKey or A.MakeItemKey(t.item), {}, true)
	wait("search", t)
	t.note = "searching the AH..."
end

local function post(t)
	local A, floor = C_AuctionHouse, ns.Floor and ns.Floor(t.item)
	if not t.price or (floor and t.price < floor) then   -- never under the floor, whatever happened since the scan
		t.step, t.note = "hold", "price under your min"
		return
	end
	local count = ns.TradableBagCounts()[t.item] or 0
	local bag, slot = findSlot(t.item)
	if t.bag then   -- (the very one the search priced, while it's still there)
		local info = C_Container.GetContainerItemInfo(t.bag, t.slot)
		if info and info.itemID == t.item and not info.isBound then bag, slot = t.bag, t.slot end
	end
	if not bag or count == 0 then
		t.step, t.note = "done", "none left in your bags"
		return
	end
	local loc = ItemLocation:CreateEmpty()
	loc:SetBagAndSlot(bag, slot)
	local S, status, dur = Enum.ItemCommodityStatus, A.GetItemCommodityStatus(loc), duration()
	local q, dep
	if status == S.Commodity then
		q = math.min(t.qty, count)
		dep = A.CalculateCommodityDeposit(t.item, dur, q) or 0
	elseif status == S.Item then
		q = 1   -- gear and other non-stacking items: one auction per click
		dep = A.CalculateItemDeposit and A.CalculateItemDeposit(loc, dur, 1) or 0
	else
		t.note = "the game hasn't loaded this item yet: click again"
		return
	end
	if dep > GetMoney() then
		t.note = "not enough gold for the " .. ns.Money(dep) .. " deposit"
		return
	end
	if status == S.Commodity then
		A.PostCommodity(loc, dur, q, t.price)
	else
		A.PostItem(loc, dur, 1, nil, t.price)
	end
	wait("post", t, q)
	t.note = "posting..."
end

local function cancel(t)
	local a, A = t.under and t.under[1], C_AuctionHouse
	if not a then t.step = "done"; return end
	local cost = A.GetCancelCost and A.GetCancelCost(a.id) or 0
	if cost > GetMoney() then
		t.note = "canceling costs " .. ns.Money(cost) .. ", more than you have"
		return
	end
	A.CancelAuction(a.id)
	wait("cancel", t)
	t.note = "canceling..."
end

-- what a buy can spend now: a flip, snipe, hold or reset never your reserve (Settings > Money and AH), checked again at the quote and
-- at confirm, as your gold can have changed since the offer was made (the 2026-12-08 review: an 80s buy went through
-- with 50s over the reserve); a buy for your plan, all your gold
local function spendable(t)
	local cash = GetMoney()
	if t.flip or t.snipe or t.hold or t.reset then cash = math.max(0, cash - (ns.Reserve and ns.Reserve() or 0)) end
	return cash
end
local function overBudget(t, total)
	if total <= GetMoney() and total <= spendable(t) then return nil end
	if total > GetMoney() then return "costs " .. ns.Money(total) .. ", more than you have" end
	return string.format("costs %s: that would dip into the %s you keep back (%s)", ns.Money(total),
		ns.Money(ns.Reserve and ns.Reserve() or 0), ns.SettingPath and ns.SettingPath("money", "Reserve") or "Settings")
end

local function quote(t)
	C_AuctionHouse.StartCommoditiesPurchase(t.item, t.qty, t.max)
	wait("quote", t)
	t.note = "getting the price..."
end

local function confirm(t)
	local over = overBudget(t, t.total or 0)
	if over then
		t.step, t.note = "pricey", over
		if C_AuctionHouse.CancelCommoditiesPurchase then C_AuctionHouse.CancelCommoditiesPurchase() end
		return
	end
	if ns.SetBuyReason then   -- Accounting.lua logs the purchase once it goes through, with why you bought it
		ns.SetBuyReason(t.item, t.snipe and "snipe" or t.reset and "reset" or t.hold and "hold" or t.flip and "flip" or "plan",
			(t.snipe or t.hold or t.flip) and t.sell or nil)
	end
	C_AuctionHouse.ConfirmCommoditiesPurchase(t.item, t.qty)
	wait("buy", t)
	t.note = "buying..."
end

-- ---------------------------------------------------------------- what the AH answered

-- post at the price the cheapest listing `low` leaves, or hold under your min (the reason in the note)
decidePost = function(t, low)
	local scale = ns.VersionScale and ns.VersionScale(t.item, t.link)
	local floor = ns.Floor and ns.Floor(t.item)
	if floor and scale then floor = math.floor(floor * scale + 0.5) end
	t.price = ns.AHPostPrice(t.item, low, scale)
	if t.price then
		t.step = "ready"
	else
		local why = ns.BoughtToResell and ns.BoughtToResell(t.item)
		local paid = why and ns.CostFloor and ns.CostFloor(t.item)
		if why and paid and paid >= (floor or 0) then
			t.step, t.note = "hold", string.format("cheapest is %s, under the %s that covers what you paid (%s): it posts " ..
				"once the price is back over that", ns.Money(low), ns.Money(floor), why)
		elseif why then
			t.step, t.note = "hold", string.format("cheapest is %s, under your min %s (80%% of what it sells for; you paid " ..
				"%s): someone listed cheap, so wait for those to go", ns.Money(low), ns.Money(floor), why:match("at (.+)$") or "less")
		else
			t.step, t.note = "hold", string.format("cheapest is %s, under your min %s: keep it", ns.Money(low), ns.Money(floor))
		end
	end
end

-- a fresh Scan prices settles the post list (2026-12-14, the owner: "why when I press scan prices and it completes does
-- it not apply whether I should post or hold to the items in the post list? I just did a full scan and now im
-- individually scanning for each item"): an item the scan saw in the last SCAN_FRESH seconds is ready at its price or
-- held, with no search of its own; the rest, and anything older, are checked one by one as before
fromScan = function(list)
	for _, t in ipairs(list or {}) do
		if t.kind == "post" and t.step == "scan" and not t.resetOffered then
			local p, at = ns.Live(t.item)
			if p and at and time() - at <= SCAN_FRESH then
				t.low, t.fromScan = p, true
				decidePost(t, p)
			end
		end
	end
	return list
end
ns.AHPostFromScan = function(list) return fromScan(list or lists.post) end   -- (tests)

local function onSearch(itemID, itemKey)
	local t = busy and busy.kind == "search" and busy.task
	if not t or t.item ~= itemID then return end
	busy = nil
	local low = itemKey and ns.LowestItem(itemKey) or ns.LowestCommodity(itemID)
	t.low, t.note = low, nil
	local floor = ns.Floor and ns.Floor(t.item)
	if t.kind == "post" then
		t.fromScan = nil
		decidePost(t, low)
		-- a few cheap units in the way? offer to buy them first, once per item (Skip declines it)
		local r = not itemKey and not t.resetOffered and ns.ResetPlan(t, commodityLevels(t.item), floor, snipeBudget())
		if r then
			t.resetOffered, t.step = true, "scan"   -- searched again after the buy, then posted
			t.note = string.format("buying the %d cheap ones first, then posting at ~%s", r.qty, ns.Money(r.post))
			local list = lists.post or {}
			for i, x in ipairs(list) do
				if x == t then
					table.insert(list, i, { kind = "buy", reset = true, item = t.item, qty = r.qty, max = r.max, post = r.post, gain = r.gain,
						forPost = t, step = "quote",
						note = string.format("instead of undercutting them: ~+%s overall", ns.Money(r.gain)) })
					break
				end
			end
		end
	elseif t.kind == "snipe" then
		local budget = snipeBudget()
		local deal, levels = ns.SnipeDeal(t, budget)
		if deal then
			-- a deal: on the list (get the price, then buy, like a flip), and the scan goes on
			addDeal({ kind = "buy", flip = true, snipe = true, item = t.item, dl = t.dl, cap = t.cap, maxPay = t.maxPay,
				listed = t.listed, qty = deal.qty, max = deal.max, sell = deal.sell, profit = deal.profit, step = "quote", found = time(),
				note = string.format("%d listed under %s: resells ~%s, ~+%s", deal.qty, ns.Money(deal.max + 1), ns.Money(deal.sell),
					ns.Money(deal.profit)) })
			t.step = "found"
			noDeal[t.item] = { price = t.listed, at = time() }   -- not checked again until its price changes
			if ns.SnipeAlert then ns.SnipeAlert() end
		else
			t.step, t.note = "none", noDealWhy(t, levels, budget)
			noDeal[t.item] = { price = t.listed, at = time() }
		end
		lastSnipe = t
	elseif t.kind == "cancel" then
		t.under = {}
		for _, a in ipairs(t.auctions) do
			if low and a.unit > low and (not floor or low - 1 >= floor) then t.under[#t.under + 1] = a end
		end
		if #t.under > 0 then
			t.step = "cancel"
		else
			local beaten = false
			for _, a in ipairs(t.auctions) do beaten = beaten or (low ~= nil and a.unit > low) end
			t.step = "ok"
			t.note = beaten and string.format("undercut to %s, but reposting would go under your min %s: leave it",
				ns.Money(low), ns.Money(floor)) or "you're the cheapest"
		end
	end
end

local function onEvent(event, ...)
	if event == "UI_ERROR_MESSAGE" then
		-- "Internal auction error.": the AH refused a search or a page, usually asked too soon after the last one
		local _, msg = ...
		if secret(msg) or not ERR_AUCTION_DATABASE_ERROR or msg ~= ERR_AUCTION_DATABASE_ERROR then return end
		if not (busy and (busy.kind == "browse" or busy.kind == "search")) then return end
		local t = busy.task
		busy = nil
		scan.error = "The AH answered \"Internal auction error\" (too many requests too quickly): wait a few seconds and click again."
		if t then t.note = "the AH refused that search: click again in a few seconds" end
		if ns.SnipeBackOff then ns.SnipeBackOff() end
	elseif event == "COMMODITY_SEARCH_RESULTS_UPDATED" then
		local id = ...
		if id ~= nil and not secret(id) then onSearch(id, nil) end
	elseif event == "ITEM_SEARCH_RESULTS_UPDATED" then
		local key = ...
		if type(key) == "table" and key.itemID then onSearch(key.itemID, key) end
	elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED" and busy and busy.kind == "browse" then
		busy = nil
		onBrowse(C_AuctionHouse.GetBrowseResults())
		fromScan(lists.post)
	elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_ADDED" and busy and busy.kind == "browse" then
		busy = nil
		onBrowse((...))
		fromScan(lists.post)
	elseif event == "AUCTION_HOUSE_AUCTION_CREATED" and busy and busy.kind == "post" then
		local t = busy.task
		t.posted, t.qty = (t.posted or 0) + busy.qty, t.qty - busy.qty
		busy = nil
		t.step, t.note = (t.qty > 0) and "ready" or "done", nil
	elseif event == "AUCTION_HOUSE_POST_ERROR" and busy and busy.kind == "post" then
		busy.task.note, busy = "the AH refused that post", nil
	elseif event == "OWNED_AUCTIONS_UPDATED" then
		-- the full list of your auctions (we asked, or another AH addon / the default UI did). Rebuilt only when we asked or have
		-- none yet, so a cancel in progress keeps its place.
		ownedLoaded = true
		local asked = busy and busy.kind == "owned"
		if asked then busy = nil end
		if asked or not lists.cancel then lists.cancel = buildCancel() end
	elseif event == "AUCTION_CANCELED" and busy and busy.kind == "cancel" then
		local t = busy.task
		busy = nil
		table.remove(t.under, 1)
		t.cancelled = (t.cancelled or 0) + 1
		if #t.under == 0 then
			t.step, t.note = "done", "they come back by mail; post them again from the Post tab"
		else
			t.note = nil
		end
	elseif event == "COMMODITY_PRICE_UPDATED" and busy and busy.kind == "quote" then
		local unit, total = ...
		local t = busy.task
		if secret(unit) or secret(total) then busy = nil; return end
		-- the event doesn't say which item: a quote for another quantity is another addon's (its total won't be ~unit x ours)
		if type(unit) ~= "number" or type(total) ~= "number" or math.abs(total - unit * t.qty) > t.qty then return end
		busy = nil
		t.unit, t.total = unit, total
		if unit > t.max then
			local hint = ns.GatherHint and ns.GatherHint(t.item)
			t.step, t.note = "pricey", string.format("%s each, over your max %s: skipped%s", ns.Money(unit), ns.Money(t.max),
				hint and ("; " .. hint) or "")
			if ns.NotePricey then ns.NotePricey(t.item, unit, t.max) end
			if C_AuctionHouse.CancelCommoditiesPurchase then C_AuctionHouse.CancelCommoditiesPurchase() end
		elseif overBudget(t, total) then
			t.step, t.note = "pricey", overBudget(t, total)
			if C_AuctionHouse.CancelCommoditiesPurchase then C_AuctionHouse.CancelCommoditiesPurchase() end
		else
			t.step, t.note = "confirm", nil
		end
	elseif event == "COMMODITY_PRICE_UNAVAILABLE" and busy and busy.kind == "quote" then
		busy.task.step, busy.task.note, busy = "none", "none for sale (if it isn't a stackable trade good, buy it in the Browse tab)", nil
	elseif event == "COMMODITY_PURCHASE_SUCCEEDED" and busy and busy.kind == "buy" then
		local t = busy.task
		if t.forPost then t.forPost.qty = t.forPost.qty + t.qty end   -- a reset: post what you bought along with yours
		-- logged by Accounting.lua (ns.SetBuyReason above), which sees every AH purchase whichever window made it
		if t.snipe then snipeBought = snipeBought + 1 end
		t.step, t.note, busy = "done", t.flip and "post them from the Post tab (its min covers what you paid)" or nil, nil
	elseif event == "COMMODITY_PURCHASE_FAILED" and busy and busy.kind == "buy" then
		busy.task.step, busy.task.note, busy = "quote", "the purchase failed (the price may have changed): get a new price", nil
	else
		return
	end
	ns.RefreshAH()
end

-- ---------------------------------------------------------------- the click

local function actionLabel(t)
	if tab == "cancel" and not ownedLoaded then return "Load my auctions" end
	if tab == "snipe" and not t then
		if not scan.sent then return "Scan the whole AH for price errors" end
		if not scan.full then return string.format("Load more of the AH (%d items checked)", scan.checked) end
		return "Scan the AH again"
	end
	if not t then return nil end
	if t.kind == "post" then
		if t.step == "scan" then return string.format("Check the AH price for %s x%d", postName(t), t.qty) end
		local each = t.qty > 1 and " each" or ""
		return string.format("Post %s x%d at %s%s", postName(t), t.qty, ns.Money(t.price), each)
	elseif t.kind == "cancel" then
		if t.step == "scan" then return string.format("Check %s (%d listed)", name(t.item), #t.auctions) end
		local a = t.under[1]
		return string.format("Cancel %s x%d at %s (cheapest other: %s)", name(t.item), a.qty, ns.Money(a.unit), ns.Money(t.low))
	elseif t.kind == "snipe" then
		return string.format("Check %s (listed at %s, sells ~%s)", name(t.item), ns.Money(t.listed), ns.Money(t.sell))
	elseif t.kind == "buy" then
		if t.step == "quote" then
			return string.format("Get a price for %s x%d (max %s each%s)", name(t.item), t.qty, ns.Money(t.max),
				t.reset and (", then post at ~" .. ns.Money(t.post)) or t.hold and (", hold to sell ~" .. ns.Money(t.sell))
				or t.flip and (", resells ~" .. ns.Money(t.sell)) or "")
		end
		return string.format("Buy %s x%d for %s (%s each)", name(t.item), t.qty, ns.Money(t.total), ns.Money(t.unit))
	end
end

function ns.AHClick()
	if waiting() then return end
	busy = nil
	local A = C_AuctionHouse
	if tab == "cancel" and not ownedLoaded then
		A.QueryOwnedAuctions({})
		wait("owned")
	else
		local t = current()
		if t then
			if t.kind == "post" then
				if t.step == "scan" then search(t) elseif t.step == "ready" then post(t) end
			elseif t.kind == "cancel" then
				if t.step == "scan" then search(t) elseif t.step == "cancel" then cancel(t) end
			elseif t.kind == "snipe" then
				if t.step == "scan" then search(t) end
			elseif t.kind == "buy" then
				if t.snipe then focus, t.touched = t, GetTime() end   -- auto-scan waits while you're on a deal
				if t.step == "quote" then quote(t) elseif t.step == "confirm" then confirm(t) end
			end
		elseif tab == "snipe" then
			if scan.sent and not scan.full then browseMore() else browse() end
		end
	end
	ns.RefreshAH()
end

function ns.AHSkip()
	local t = current()
	if t then
		if t.kind == "buy" and t.step == "confirm" and C_AuctionHouse.CancelCommoditiesPurchase then
			C_AuctionHouse.CancelCommoditiesPurchase()
		end
		t.step = "skipped"
		if t == focus then focus = nil end
	end
	busy = nil
	ns.RefreshAH()
end

-- a deal row clicked: that one next (the button then gets its price)
function ns.SnipeFocus(d)
	if not d or FINISHED[d.step] then return end
	focus, d.touched = d, GetTime()
	ns.RefreshAH()
end

function ns.AHTab(which)
	if which ~= "snipe" then auto.on = false end
	tab = which
	if not lists[tab] and (tab ~= "cancel" or ownedLoaded) then lists[tab] = BUILD[tab]() end
	ns.RefreshAH()
end

-- a list to build again next time it's shown (the Crafting tab added to the Buy tab)
function ns.AHInvalidate(which)
	lists[which] = nil
	if which == tab and ns.AHIsOpen and ns.AHIsOpen() then ns.AHRebuild() end
end

function ns.AHRebuild()
	if tab == "cancel" then ownedLoaded = false end   -- reload your auctions first
	lists[tab], busy = (tab ~= "cancel") and BUILD[tab]() or nil, nil
	if tab == "snipe" then lastSnipe = nil end
	ns.RefreshAH()
end

-- ---------------------------------------------------------------- Snipe auto-scan (searches only)


function ns.SnipeScans() return auto.scans end
function ns.SnipeState() return auto.state end

function ns.SnipeBackOff() auto.pauseUntil = GetTime() + BACK_OFF end

function ns.SnipeAlert()
	if auto.on and PlaySound then PlaySound(SOUNDKIT and SOUNDKIT.RAID_WARNING or 8959) end
end

-- one step of the scan, when the AH is free: check the next candidate live, load the next page, or browse again.
-- A deal (a candidate that became a buy) waits for your clicks: nothing else happens until you buy or skip it.
local function stopTicker()
	if auto.ticker then auto.ticker:Cancel(); auto.ticker = nil end
end

function ns.SnipeTick()
	if not auto.on then stopTicker(); return end
	if tab ~= "snipe" or not (panel and panel:IsShown()) then auto.on = false; stopTicker(); return end
	-- what it's doing right now, shown in the panel (so a stall says where it is)
	local now = GetTime()
	-- a deal you clicked and then left: the scan carries on (a price you got has to be got again)
	if focus and not FINISHED[focus.step] and now - (focus.touched or 0) > FOCUS_IDLE then
		if focus.step == "confirm" then
			if C_AuctionHouse.CancelCommoditiesPurchase then C_AuctionHouse.CancelCommoditiesPurchase() end
			focus.step, focus.note = "quote", "the price you got has expired: get it again"
		end
		focus = nil
	end
	local t = nextCandidate()
	if waiting() then
		auto.state = "waiting for the AH's answer"
	elseif focus and not FINISHED[focus.step] then
		auto.state = "waiting while you buy " .. name(focus.item)
	elseif now < auto.pauseUntil then
		auto.state = string.format("the AH said slow down: asking again in %d s", math.ceil(auto.pauseUntil - now))
	elseif now - auto.lastAsk < PAGE_GAP then
		auto.state = "pausing between requests"
	elseif t then
		busy, auto.lastAsk = nil, now
		search(t)
		auto.state = "checking " .. name(t.item) .. " live"
	elseif scan.sent and not scan.full then
		busy, auto.lastAsk = nil, now
		browseMore()
		auto.state = "loading the next page of the AH"
	elseif now - auto.lastFull >= RESCAN then
		busy, auto.lastAsk = nil, now
		auto.lastFull, auto.scans = now, auto.scans + 1
		browse()
		auto.state = "scanning the whole AH"
	else
		auto.state = string.format("whole AH checked: next scan in %d s", math.ceil(RESCAN - (now - auto.lastFull)))
	end
	ns.RefreshAH()
end

function ns.SnipeAuto(on)
	auto.on = on and true or false
	if auto.on and not auto.ticker then
		auto.ticker = C_Timer.NewTicker(1, function() ns.SnipeTick() end)
	elseif not auto.on then
		stopTicker()   -- nothing ticks while auto-scan is off
	end
	if auto.on then ns.SnipeTick() end
	ns.RefreshAH()
end

-- ---------------------------------------------------------------- the panel

local STEP_TAG = {
	post = { scan = "", ready = GREEN .. "ready|r", done = GREEN .. "posted|r", hold = RED .. "hold|r", skipped = GREY .. "skipped|r" },
	cancel = { scan = "", cancel = RED .. "undercut|r", done = GREEN .. "canceled|r", ok = GREEN .. "ok|r", skipped = GREY .. "skipped|r" },
	buy = { quote = "", confirm = WHITE .. "priced|r", done = GREEN .. "bought|r", pricey = RED .. "skipped|r", none = GREY .. "none|r",
		skipped = GREY .. "skipped|r" },
}
STEP_TAG.flip = STEP_TAG.buy
STEP_TAG.snipe = { scan = "", none = GREY .. "no deal|r", quote = GREEN .. "deal|r", confirm = WHITE .. "priced|r", done = GREEN .. "bought|r",
	pricey = RED .. "skipped|r", skipped = GREY .. "skipped|r" }

local HELP = {
	post = "Your plan's post list, in your bags now. Each item: check the AH price, then post at 1c under the cheapest " ..
		"other seller, never under your min.",
	cancel = "Your auctions that someone has undercut, when reposting would still be above your min. Canceling loses the deposit; " ..
		"the items come back by mail.",
	buy = "The AH part of your plan's shopping list, and Crafting mats you added. Each item: get the price, then buy if it's within your max.",
	flip = "Listings the companion found under what they resell for, after the 5% cut and deposits, for items that sell every " ..
		"day: flips first (resell now), then hold flips (30%+ under what it sells for over time; may sit until the cheaper " ..
		"listings in front go). Each one: get the live price, then buy if it's still under the max. Then post them from the Post tab.",
	snipe = "Price errors: one click scans the whole AH (the cheapest listing of every item) for anything listed well under " ..
		"what it sells for, after the 5% cut and deposits. Auto-scan keeps scanning and lists every deal it finds: click one " ..
		"to get its live price and buy it, then post them from the Post tab. Gear: listed for you to check. Never spends your reserve.",
}

local function flipAge()
	local f = ns.data and ns.data.plan and ns.data.plan.flips
	if not (f and f.at) then return "" end
	local h = (time() - f.at) / 3600
	if not ns.FlipsFresh() then
		return string.format(" |cffe06060This list is from the AH data at %s, %d h ago: too old to buy from (what things " ..
			"resell for moves within hours). /reload once the companion has run for a fresh one.|r", date("%H:%M", f.at), math.floor(h))
	end
	return string.format(" From the AH data at %s.", date("%H:%M", f.at))
end

-- Snipe: progress, the deals found (to buy or skip), the gear to check, and the searches with no deal in one line
local AUTO_NOTE = "New deals go on the list with a sound; click one to buy it (auto-scan waits while you do)."

local function snipeCounts()
	local list, open, toCheck, none = lists.snipe or {}, 0, 0, {}
	for _, d in ipairs(deals) do if not FINISHED[d.step] then open = open + 1 end end
	for _, t in ipairs(list) do
		if t.step == "none" then none[#none + 1] = name(t.item) elseif not FINISHED[t.step] then toCheck = toCheck + 1 end
	end
	return open, toCheck, none
end

local function snipeListText()
	local out = {}
	if not scan.sent and #deals == 0 then return GREY .. "Not scanned yet." .. "|r" end
	local open, toCheck, none = snipeCounts()
	if scan.error then out[#out + 1] = RED .. scan.error .. "|r" end
	out[#out + 1] = string.format("%sChecked %d items%s · %d under their deal price · %d bought this visit|r", GREY, scan.checked,
		scan.full and " (the whole AH)" or " so far", #(lists.snipe or {}) + #gearFound, snipeBought)
	if ns.SnipeAutoOn and ns.SnipeAutoOn() then
		out[#out + 1] = string.format("%sAuto-scan on (scan %d): %s.|r %s%s|r", GREEN, ns.SnipeScans(), ns.SnipeState() or "starting",
			GREY, AUTO_NOTE)
	end
	if lastSnipe and lastSnipe.step == "none" then
		out[#out + 1] = string.format("%sLast: %s|r %s%s|r", WHITE, name(lastSnipe.item), GREY, lastSnipe.note or "")
	end
	if #deals > 0 then
		out[#out + 1] = string.format("%sDeals found (%d to buy or skip)|r", GOLD, open)
		for i, d in ipairs(deals) do
			if i > 15 then out[#out + 1] = string.format("%s  + %d more|r", GREY, #deals - 15); break end
			local tag = STEP_TAG.snipe[d.step] or ""
			local line = string.format("  %s%s x%d|r  %s  %s%s|r", d == current() and WHITE or GREY, name(d.item), d.qty, tag, GREY, ago(d.found))
			if d.note and d ~= current() then line = line .. GREY .. "  " .. d.note .. "|r" end
			out[#out + 1] = line
		end
	end
	if toCheck > 0 then out[#out + 1] = string.format("%s%d more to check live|r", GREY, toCheck) end
	if #gearFound > 0 then
		out[#out + 1] = GOLD .. "Gear and single items, 10s+ under what they sell for|r " .. GREY .. "(check the stats; buy in the AH's Browse tab):|r"
		for i, g in ipairs(gearFound) do
			if i > 5 then out[#out + 1] = string.format("%s  + %d more|r", GREY, #gearFound - 5); break end
			out[#out + 1] = string.format("  %s%s|r %slisted %s, sells ~%s:|r %s+%s|r %s%s|r", WHITE, name(g.item), GREY, ns.Money(g.price),
				ns.Money(g.sell), GREEN, ns.Money(g.profit), GREY, ago(g.found))
		end
	end
	if #none > 0 then
		local shownNone = {}
		for i = 1, math.min(6, #none) do shownNone[i] = none[i] end
		out[#out + 1] = string.format("%sNo deal (%d): %s%s|r", GREY, #none, table.concat(shownNone, ", "), #none > 6 and string.format(", + %d more", #none - 6) or "")
	end
	if scan.full and #deals == 0 and toCheck == 0 and #gearFound == 0 then
		out[#out + 1] = GREY .. "No price errors right now. Listings change all the time: scan again later." .. "|r"
	end
	return table.concat(out, "\n")
end

local function listText()
	if tab == "snipe" then return snipeListText() end
	local out, MAX = {}, 12
	for i, t in ipairs(lists[tab] or {}) do
		if i > MAX then
			out[#out + 1] = string.format("%s+ %d more|r", GREY, #lists[tab] - MAX)
			break
		end
		local tag = STEP_TAG[t.kind == "buy" and "buy" or tab][t.step] or ""
		local qty = t.kind == "cancel" and #t.auctions or t.qty and (t.qty + (t.posted or 0))
		local line = string.format("%s%s|r%s  %s", t == current() and WHITE or GREY, name(t.item), qty and (" x" .. qty) or "", tag)
		if t.note and t ~= current() then line = line .. GREY .. "  " .. t.note .. "|r" end
		out[#out + 1] = line
	end
	if #out == 0 then
		out[1] = GREY .. (tab == "post" and (#heldPost.dip + #heldPost.raid > 0 and "Nothing to post now: some held for a better price."
			or "Nothing in your bags is on the post list.") or tab == "buy" and
			"Nothing to buy on the AH for your plan." or tab == "flip" and "No flips in the last AH data (or none fit your gold)."
			or tab == "snipe" and "Nothing on the watch list fits your gold (after your reserve)."
			or "No auctions listed.") .. "|r"
	end
	return table.concat(out, "\n")
end

local function statusText(t)
	if not t then return GREY .. HELP[tab] .. (tab == "flip" and flipAge() or "") .. "|r" end
	local parts = {}
	if t.kind == "snipe" then
		-- what decides a deal: the cheapest listing the scan saw, what it sells for, the most a deal can cost
		parts[#parts + 1] = "listed at " .. ns.Money(t.listed)
		parts[#parts + 1] = "sells ~" .. ns.Money(t.sell)
		parts[#parts + 1] = "a deal is under " .. ns.Money(t.maxPay + 1)
		return WHITE .. name(t.item) .. "|r  " .. GREY .. table.concat(parts, " · ") .. "|r\n" .. GREY ..
			"Checking its live listings: is there room to resell above the cheap ones?|r"
	end
	local floor = ns.Floor and ns.Floor(t.item)
	if floor then parts[#parts + 1] = "min " .. ns.Money(floor) end
	local it = ns.data and ns.data.items and ns.data.items[t.item]
	if it and it.p then parts[#parts + 1] = "market " .. ns.Money(it.p) end
	if t.low then parts[#parts + 1] = "cheapest other " .. ns.Money(t.low) end
	if t.flip then parts[#parts + 1] = "resells ~" .. ns.Money(t.sell) end
	if t.step == "ready" and t.price then
		local dep = ns.Deposit(t.item, t.qty)
		parts[#parts + 1] = "deposit ~" .. ns.Money(dep)
	end
	local s = WHITE .. postName(t) .. "|r  " .. GREY .. table.concat(parts, " · ") .. "|r"
	if t.note then s = s .. "\n" .. GOLD .. t.note .. "|r" end
	if t.capNote then s = s .. "\n" .. GREY .. t.capNote .. "|r" end
	if t.kind == "post" and ns.Underwater and ns.Underwater(t.item) then
		local b, it = ns.db.bought[t.item], ns.data.items[t.item]
		s = s .. "\n" .. RED .. string.format("Bought at %s, but it normally sells for ~%s: sell while the AH pays more than that.",
			ns.Money(b.unit), ns.Money(it.p)) .. "|r"
	end
	local ruleNote = t.kind == "post" and ns.PostRuleNote and ns.PostRuleNote(t.item)
	if ruleNote then s = s .. "\n" .. ruleNote end
	return s
end

-- ---------------------------------------------------------------- rows (ns.UI.List items)

local function money(c) return c and ns.UI.Coin(c, true) or nil end

local function taskItem(t, cur)
	local pill, style = ns.UI.StepPill(t.kind == "buy" and (t.snipe and "snipe" or "buy") or t.kind, t.step, t == cur)
	local qty = t.kind == "cancel" and #t.auctions or t.qty and (t.qty + (t.posted or 0))
	local value, sub
	if t.kind == "post" then
		value = t.price and (money(t.price) .. ((t.qty or 0) > 1 and " |cff8d8b85each|r" or "")) or (t.low and ("|cff8d8b85" .. ns.UI.Plain(ns.Money(t.low)) .. "|r"))
		local floor = ns.Floor and ns.Floor(t.item)
		sub = t.note or t.capNote or (floor and ("Min " .. ns.UI.Plain(ns.Money(floor))) or nil)
	elseif t.kind == "cancel" then
		value = t.low and money(t.low)
		sub = t.note or "Your auctions: check whether someone undercut them"
	elseif t.kind == "snipe" then
		value = money(t.listed)
		sub = t.note or ("Sells ~" .. ns.UI.Plain(ns.Money(t.sell)) .. " · a deal is under " .. ns.UI.Plain(ns.Money(t.maxPay + 1)))
	else
		value = t.total and money(t.total) or (t.max and ("|cff8d8b85max|r " .. money(t.max)))
		sub = t.note or (t.reset and ("Then post at ~" .. ns.UI.Plain(ns.Money(t.post))))
			or (t.hold and ("Hold flip: sells ~" .. ns.UI.Plain(ns.Money(t.sell)) .. " over time; may sit a while"))
			or (t.flip and ("Resells ~" .. ns.UI.Plain(ns.Money(t.sell)))) or nil
	end
	local finished = FINISHED[t.step]
	local link = t.kind == "post" and t.link and ns.VariantKey and ns.VariantKey(t.link) and t.link or nil
	return { item = t.item, itemLink = link, title = postName(t) .. (qty and (" x" .. qty) or ""), sub = sub, value = value, pill = pill,
		pillStyle = style, selected = (t == cur), dim = finished and t.step ~= "done" and t.step ~= "ok", showItem = true,
		tip = t.note and ns.UI.Plain(t.note) or nil }
end

local function snipeItems(cur)
	local items = {}
	if scan.error then items[#items + 1] = { text = scan.error, color = { 0.94, 0.45, 0.45 } } end
	if not scan.sent and #deals == 0 then
		items[#items + 1] = { text = "Not scanned yet. The button scans the whole AH (the cheapest listing of every item) for anything listed " ..
			"well under what it sells for. Start auto-scan to keep scanning: deals build up below for you to buy or skip." }
		return items
	end
	local open, toCheck, none = snipeCounts()
	items[#items + 1] = { text = string.format("Checked %d items%s · %d under their deal price · %d bought this visit", scan.checked,
		scan.full and " (the whole AH)" or " so far", #(lists.snipe or {}) + #gearFound, snipeBought) }
	if ns.SnipeAutoOn and ns.SnipeAutoOn() then
		items[#items + 1] = { text = string.format("Auto-scan on (scan %d): %s. %s", ns.SnipeScans(), ns.SnipeState() or "starting", AUTO_NOTE),
			color = { 0.37, 0.75, 0.37 } }
	end
	if lastSnipe and lastSnipe.step == "none" then
		items[#items + 1] = { item = lastSnipe.item, title = "Last: " .. name(lastSnipe.item), sub = lastSnipe.note, pill = "no deal",
			pillStyle = "mute", tip = lastSnipe.note, dim = true }
	end
	if #deals > 0 then
		items[#items + 1] = { header = "Deals found", note = open > 0 and (open .. " to buy or skip: click one") or "all bought or skipped" }
		for i, d in ipairs(deals) do
			if i > 25 then break end
			local row = taskItem(d, cur)
			row.sub = (row.sub or "") .. " · found " .. ago(d.found)
			if not FINISHED[d.step] then
				row.click = "Click: buy this one next (the button gets its live price)."
				row.onClick = function() ns.SnipeFocus(d) end
			end
			items[#items + 1] = row
		end
	end
	if toCheck > 0 then items[#items + 1] = { text = string.format("%d more to check live", toCheck) } end
	if #gearFound > 0 then
		items[#items + 1] = { header = "Gear and single items", note = "10s+ under what they sell for: check the stats, buy in Browse" }
		for i, g in ipairs(gearFound) do
			if i > 8 then break end
			items[#items + 1] = { item = g.item, title = name(g.item), sub = string.format("Listed %s, sells ~%s · found %s",
				ns.UI.Plain(ns.Money(g.price)), ns.UI.Plain(ns.Money(g.sell)), ago(g.found)),
				value = "|cff5fbf5f+" .. ns.UI.Coin(g.profit, true) .. "|r", pill = "check", pillStyle = "warn", showItem = true }
		end
	end
	if #none > 0 then
		local shown = {}
		for i = 1, math.min(6, #none) do shown[i] = none[i] end
		items[#items + 1] = { text = string.format("No deal (%d): %s%s", #none, table.concat(shown, ", "),
			#none > 6 and string.format(", + %d more", #none - 6) or "") }
	end
	if scan.full and #deals == 0 and toCheck == 0 and #gearFound == 0 then
		items[#items + 1] = { text = "No price errors right now. Listings change all the time: scan again later." }
	end
	return items
end

local EMPTY = { post = (ns.HasCompanion and not ns.HasCompanion()) and "Nothing in your bags that your AH scans have a price for: " ..
		"click Scan prices first." or "Nothing in your bags is on the post list.", buy = "Nothing to buy on the AH for your plan.",
	flip = "No flips left in the last AH data: you've checked them, or none fit your gold. New AH data comes in after you log out or /reload.",
	cancel = "No auctions listed." }

local NEEDS = {
	buy = "Buying for your plan needs the Goldfang companion (it works out what your crafts and climbs need).",
	flip = "Flips need the Goldfang companion: it finds them in the hourly AH data, against what things actually sell for.",
	snipe = "Snipe needs prices from the Goldfang companion: without them Goldfang can't tell a price error from a normal " ..
		"listing. Scan prices (button above) works on its own and keeps the tooltips and posting current.",
}

-- what the post list holds back: a dip held a day for the bounce ("Post anyway" ends the hold), and raid-week stock
local function heldRows(items)
	if #heldPost.dip > 0 then
		items[#items + 1] = { header = "Held a day for the bounce", note = "click one to post it anyway" }
		for _, x in ipairs(heldPost.dip) do
			local it = ns.data and ns.data.items and ns.data.items[x.item]
			local dip = it and it.dip and string.format("Down %d%% in 2 days", math.floor(math.abs(it.dip) * 100 + 0.5)) or "Dipped"
			local left = ns.DipHoldLeft and ns.DipHoldLeft(x.item)
			local sub = dip .. (left and string.format(" · held about %d h more", math.max(1, math.floor(left / 3600 + 0.5))) or "")
			items[#items + 1] = { item = x.item, title = name(x.item) .. " x" .. x.qty, sub = sub, value = money(x.value),
				pill = "held", pillStyle = "mute", dim = true, showItem = true,
				tip = "Dips like this one, on things that sell often, have come back up the next day: a median 14%.",
				click = "Click: post it anyway.",
				onClick = function() if ns.DipRelease then ns.DipRelease(x.item) end; ns.AHRebuild() end }
		end
	end
	-- (your crafting's mats: one line a profession, the setting named)
	local profs = {}
	for p in pairs(heldPost.craft or {}) do profs[#profs + 1] = p end
	table.sort(profs)
	for _, p in ipairs(profs) do
		local list = heldPost.craft[p]
		table.sort(list, function(a, b) return name(a.item) < name(b.item) end)
		local bits = {}
		for _, x in ipairs(list) do bits[#bits + 1] = name(x.item) .. " " .. x.qty end
		items[#items + 1] = { header = "Kept for " .. p, note = "Details > Settings > Money and AH" }
		items[#items + 1] = { text = table.concat(bits, " · "),
			tip = { "Kept for " .. p, "Your " .. p .. " climb still needs these, so they're not posted. To post them anyway, turn " ..
				"off Details > Settings > Money and AH > Keep mats for my professions." } }
	end
	if #heldPost.raid > 0 then
		items[#items + 1] = { header = "Kept for raid week", note = "sells higher once raids open" }
		for _, x in ipairs(heldPost.raid) do
			items[#items + 1] = { item = x.item, title = name(x.item) .. " x" .. x.qty, value = money(x.value), pill = "kept",
				pillStyle = "mute", dim = true, showItem = true, sub = "Raid week's demand: post it when raids open" }
		end
	end
end

local function ahItems()
	local cur = current()
	-- (and where to get it, by clicking: 2026-12-15, the addon-only review: the auction house is where a gold-minded
	-- player most wants it, and the tabs named it with nothing to click)
	if NEEDS[tab] and not (ns.HasCompanion and ns.HasCompanion()) then
		return ns.NeedsCompanion and ns.NeedsCompanion(tab) or { { text = NEEDS[tab] } }   -- (its own page, 2026-12-15)
	end
	if tab == "snipe" then return snipeItems(cur) end
	if tab == "cancel" and not ownedLoaded then
		return { { text = "Click the button to load your auctions; then each one is checked against the cheapest other seller." } }
	end
	local items = {}
	for _, t in ipairs(lists[tab] or {}) do items[#items + 1] = taskItem(t, cur) end
	local held = tab == "post" and (#heldPost.dip + #heldPost.raid) or 0
	if #items == 0 then
		items[1] = { text = held > 0 and string.format("Nothing to post now: %d held for a better price, below.", held)
			or EMPTY[tab] or "Nothing here." }
	end
	if held > 0 or (tab == "post" and next(heldPost.craft or {})) then heldRows(items) end
	-- when this auction house sells most (Gold.lua, from the companion's snapshots or the price feed)
	local hours = tab == "post" and ns.PostHoursText and ns.PostHoursText()
	if hours then items[#items + 1] = { text = GREY .. hours .. ": posts then sell before they run out more often.|r" } end
	return items
end

local function settings()
	ns.db.settings.ahWindow = ns.db.settings.ahWindow or {}
	return ns.db.settings.ahWindow
end

local function Build()
	local UI = ns.UI
	panel = CreateFrame("Frame", "GoldfangAHFrame", UIParent, "BackdropTemplate")
	panel:SetSize(430, 470)
	panel:SetFrameStrata("HIGH")
	panel:SetMovable(true)
	panel:SetClampedToScreen(true)
	panel:EnableMouse(true)
	UI.Flat(panel)

	-- (the big "g" over its corner, as every Goldfang window: 2026-11-27, the owner)
	local bar = UI.TitleBar(panel, "Goldfang AH", function()
		local point, _, rel, x, y = panel:GetPoint(1)
		local w = settings()
		w.point, w.rel, w.x, w.y = point, rel, x, y
	end, true)
	local close = UI.TextButton(bar, "x", function() panel:Hide() end)
	close:SetPoint("RIGHT", -2, 0)
	panel.tabs = {}
	local prev = close
	for _, which in ipairs({ "snipe", "flip", "buy", "cancel", "post" }) do
		local b = UI.TextButton(bar, which:sub(1, 1):upper() .. which:sub(2), function() ns.AHTab(which) end)
		b:SetPoint("RIGHT", prev, "LEFT", -2, 0)
		panel.tabs[which], prev = b, b
	end

	-- the button first, at a fixed place: the status text under it changes length ("posting...", notes) and used to
	-- push the button up and down between clicks (2026-11-14)
	local action = UI.ActionButton(panel, function() ns.AHClick() end)
	action:SetPoint("TOPLEFT", 10, -(TITLE_H + 8))
	action:SetPoint("TOPRIGHT", -10, -(TITLE_H + 8))
	panel.action = action

	local status = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	status:SetPoint("TOPLEFT", action, "BOTTOMLEFT", 0, -6)
	status:SetPoint("TOPRIGHT", action, "BOTTOMRIGHT", 0, -6)
	status:SetJustifyH("LEFT")
	status:SetSpacing(2)
	-- (a fixed three lines: "Checking..." and the price lines came and went, and the buttons and list under them moved
	-- with each; 2026-12-07 in game, the owner: "can that space always be there ... so it's not constantly resizing?")
	status:SetJustifyV("TOP")
	status:SetHeight(3 * 12 + 2 * 2 + 2)
	if status.SetMaxLines then status:SetMaxLines(3) end
	status:SetWordWrap(true)
	panel.status = status

	local skip = UI.TextButton(panel, "Skip", function() ns.AHSkip() end)
	skip:SetPoint("TOPLEFT", status, "BOTTOMLEFT", -4, -4)
	local refresh = UI.TextButton(panel, "Refresh list", function() ns.AHRebuild() end)
	refresh:SetPoint("LEFT", skip, "RIGHT", 4, 0)
	-- the price scan (Scan.lua): every item's cheapest price and quantity, for tooltips and history without the companion
	local scanBtn = UI.TextButton(panel, "Scan prices", function()
		local ok, msg = ns.ScanStart()
		if ns.Print then ns.Print(ok and ("AH scan: " .. msg .. ".") or ("Can't scan: " .. msg .. ".")) end
	end)
	scanBtn:SetPoint("LEFT", refresh, "RIGHT", 8, 0)
	-- hover: the last scan of this ruleset's auction house, or how this one is going
	local enter, leave = scanBtn:GetScript("OnEnter"), scanBtn:GetScript("OnLeave")
	scanBtn:SetScript("OnEnter", function(self)
		if enter then enter(self) end
		if not GameTooltip then return end
		GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
		GameTooltip:AddLine("Scan prices")
		GameTooltip:AddLine(ns.ScanStatus and ns.ScanStatus() or "", 1, 1, 1)
		GameTooltip:AddLine("Every item's cheapest price, for tooltips and the companion. Keep the AH open until it's done.", 0.8, 0.8, 0.8, true)
		GameTooltip:Show()
	end)
	scanBtn:SetScript("OnLeave", function(self)
		if leave then leave(self) end
		if GameTooltip then GameTooltip:Hide() end
		if ns.OnScanProgress then ns.OnScanProgress() end   -- the hover colour off again: green while it runs
	end)
	panel.scanBtn = scanBtn
	local autoBtn = UI.TextButton(panel, "Start auto-scan", function() ns.SnipeAuto(not auto.on) end)
	autoBtn:SetPoint("LEFT", scanBtn, "RIGHT", 8, 0)
	panel.auto = autoBtn

	-- the rows: item icon, name and quantity, price, status; the current one highlighted; hover for the full note
	local scroll, child = UI.ScrollArea(panel)
	scroll:SetPoint("TOPLEFT", skip, "BOTTOMLEFT", 4, -6)
	scroll:SetPoint("BOTTOMRIGHT", -1, 6)
	panel.scroll, panel.rows = scroll, UI.List(child)
	panel.child = child
	-- the same list as text (hidden): what /gf ahtext would print, and what the tests read
	local list = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	list:Hide()
	panel.list = list
	panel:Hide()
end

local function place()
	local w = settings()
	panel:ClearAllPoints()
	if w.point then
		panel:SetPoint(w.point, UIParent, w.rel or w.point, w.x or 0, w.y or 0)
	elseif AuctionHouseFrame and AuctionHouseFrame:IsShown() then
		panel:SetPoint("TOPLEFT", AuctionHouseFrame, "TOPRIGHT", 4, 0)
	else
		panel:SetPoint("LEFT", UIParent, "CENTER", 120, 60)
	end
end

-- the Scan prices button shows how far a running scan has got (Scan.lua calls this as it goes); green while it runs
function ns.OnScanProgress()
	if not (panel and panel.scanBtn and ns.ScanLabel) then return end
	local running = ns.ScanRunning and ns.ScanRunning()
	panel.scanBtn:SetLabel(ns.ScanLabel())
	panel.scanBtn.label:SetTextColor(running and 0.37 or 1, running and 0.75 or 0.82, running and 0.37 or 0)
end

function ns.RefreshAH()
	if not panel or not panel:IsShown() then return end
	-- flips worked in the Flip tab are done for this AH data (Today stops listing them)
	for _, x in ipairs(lists.flip or {}) do
		if FINISHED[x.step] and ns.MarkFlipChecked and not x.checked then x.checked = true; ns.MarkFlipChecked(x.item, x.max) end
	end
	local t = current()
	panel.status:SetText(statusText(t))
	local label = actionLabel(t)
	local held = tab == "post" and (#heldPost.dip + #heldPost.raid) or 0
	panel.actionText = label or (held > 0 and "Nothing to post now: what's held is below") or "Nothing left to do here"
	panel.action:SetText(panel.actionText)
	panel.action:SetUsable(label ~= nil and not waiting())
	panel.list:SetText(listText())
	panel.child:SetWidth(math.max(200, (type(panel:GetWidth()) == "number" and panel:GetWidth() or 430) - 2))
	panel.rows:Set(ahItems())
	if ns.OnScanProgress then ns.OnScanProgress() end
	panel.auto:SetShown(tab == "snipe")
	panel.auto:SetLabel(auto.on and "Stop auto-scan" or "Start auto-scan")
	panel.auto.label:SetTextColor(auto.on and 0.37 or 1, auto.on and 0.75 or 0.82, auto.on and 0.37 or 0)
	for which, b in pairs(panel.tabs) do b:SetActive(which == tab) end
end

function ns.AHIsOpen() return ahOpen end

function ns.ShowAH()
	if not panel then Build() end
	lists, busy = {}, nil
	if tab ~= "cancel" or ownedLoaded then lists[tab] = BUILD[tab]() end
	place()
	panel:Show()
	ns.RefreshAH()
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "COMMODITY_SEARCH_RESULTS_UPDATED",
	"ITEM_SEARCH_RESULTS_UPDATED", "AUCTION_HOUSE_AUCTION_CREATED", "AUCTION_HOUSE_POST_ERROR", "OWNED_AUCTIONS_UPDATED",
	"AUCTION_CANCELED", "COMMODITY_PRICE_UPDATED", "COMMODITY_PRICE_UNAVAILABLE", "COMMODITY_PURCHASE_SUCCEEDED",
	"COMMODITY_PURCHASE_FAILED", "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED", "AUCTION_HOUSE_BROWSE_RESULTS_ADDED", "UI_ERROR_MESSAGE" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, ...)
	if not ns.db or not C_AuctionHouse then return end
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" or event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		local kind = ...
		local T = Enum and Enum.PlayerInteractionType
		if not T or kind ~= T.Auctioneer then return end
		ahOpen = event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"
		if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" then
			ownedLoaded = false
			if ns.db.settings.ahPanel ~= false then ns.ShowAH() end
		elseif panel then
			busy, auto.on, snipeBought, noDeal = nil, false, 0, {}
			deals, gearFound, focus = {}, {}, nil
			panel:Hide()
		end
		return
	end
	onEvent(event, ...)
end)
