-- Goldfang AH panel: post the plan's items, cancel undercut auctions and buy the plan's mats yourself,
-- without another AH addon, flip underpriced listings the pipeline found, and snipe: browse the whole AH for price errors,
-- one scan per click. It opens next to the auction house.
--
-- One click = one action, as Blizzard's rules require (the game only accepts posts, cancels and purchases from a
-- hardware click): each click of the big button sends one search, one post, one cancel, or one step of a purchase,
-- and the button then shows what the next click will do. Only searches run on a timer, from a click that starts them:
-- Snipe's auto-scan and the Buy tab's price check. They never buy, post or cancel.
--
-- Price: 1c under the cheapest listing by another seller, never under your floor (the pipeline's "post at least").
-- No other sellers: the market price (or the floor if that's higher). Cheapest under the floor: hold the item.
-- Only AH calls known to work on Forever.
-- (never kept as text, ns.LaterFile, though it's seldom opened: the game blocks searching, posting, canceling, buying
-- and sending mail from code that came through loadstring; 2026-12-30, 0.29.147's panel stuck the whole AH that way)
local _, ns = ...
local GOLD, GREY, GREEN, RED, WHITE = "|cffd4af37", "|cff9d9d9d", "|cff40c040", "|cffe06060", "|cffffffff"
local TIMEOUT = 10   -- seconds to wait for the AH to answer before the button works again
local TITLE_H = 22
local FINISHED = { done = true, skipped = true, hold = true, ok = true, pricey = true, none = true, found = true, wait = true, browse = true }

local panel
local tab = "post"
local lists = {}          -- tab -> tasks, built when the panel opens (Refresh rebuilds)
local SCAN_FRESH = 15 * 60   -- seconds: a Scan prices this recent settles the post list (fromScan)
local decidePost, fromScan   -- (below: what the AH answered)
local busy                -- the click we're waiting on: { kind, task, at, qty }
local ownedLoaded = false

local secret = ns.Secret
local function name(item) return ns.ItemName(item) end
-- which version of a piece of gear a link is (its random suffix), nil for one that comes in no versions
local function versionOf(link) return link and ns.VariantKey and ns.VariantKey(link) or nil end
-- your min for a post or a listing: the item's, scaled to its version, and never under what a vendor pays (2026-12-22,
-- the product review: with no other min, a 2c bait listing had it posted at 1c)
local function minFor(item, scale)
	local floor, v = ns.Floor and ns.Floor(item), ns.VendorPrice and ns.VendorPrice(item)
	floor = floor and scale and math.floor(floor * scale + 0.5) or floor
	return v and v > 0 and math.max(floor or 0, math.ceil(v / ns.AH_KEEP)) or floor
end
local function floorOf(t) return minFor(t.item, ns.VersionScale and ns.VersionScale(t.item, t.link)) end
local function have(item) return C_Item.GetItemCount(item, true, false, true, true) or 0 end
local function duration()
	local dep = ns.data and ns.data.plan and ns.data.plan.deposit
	return (dep and dep.duration) or 2
end

-- Price to post one unit at, given the cheapest listing by someone else (nil = nobody else). nil = hold.
-- (scale: a version of gear priced apart, its price against the item's: ns.VersionScale)
function ns.AHPostPrice(item, low, scale)
	local floor = minFor(item, scale)
	local rule = ns.PostRule and ns.PostRule(item)   -- your posting rule: its undercut, normal and max (its min is in the floor)
	-- (its normal and max scaled to the version like the floor: they're the item's, all versions. 2026-12-20, the owner:
	-- "why is the suggested price so much lower than auctioneer?", Pathfinder Footpads of the Bandit at 81s 63c, the
	-- floor x4.1 over a 35s normal left as it was, so it posted at its own min; "yes scale the post prices")
	local nm, mx = rule and rule.nm, rule and rule.mx
	if scale then
		nm = nm and math.floor(nm * scale + 0.5)
		mx = mx and math.floor(mx * scale + 0.5)
	end
	if low then
		local p = low - ((rule and rule.uc) or 1)
		if floor and p < floor then return nil end
		if mx and p > mx then p = math.max(mx, floor or 0) end   -- above max: post at max
		return math.max(p, 1)
	end
	if nm then return math.max(nm, floor or 0) end   -- nobody else selling: your normal price
	local it = ns.data and ns.data.items and ns.data.items[item]
	-- (nobody else's, no price known and no min of yours: held. The vendor's price alone isn't one: a 5g item went up
	-- for 21s; 2026-12-22, the check of the fix above)
	if not (it and it.p) and not (ns.Floor and ns.Floor(item)) then return nil end
	local p = math.max(floor or 0, ((it and it.p) or 0) * (scale or 1))
	return p > 0 and math.floor(p + 0.5) or nil
end

-- ---------------------------------------------------------------- task lists

-- Goldfang on its own (no companion plan): what's in your bags that your own AH scans have a price for, worth posting
local LIVE_DAYS = 7
local function bagsWithPrices()
	local bags, out = ns.TradableBagCounts(), {}
	-- (less what your climbs and today's crafts use: 2026-12-29, they're planned without the companion too)
	local plan = ns.BuildPlan(GetMoney(), ns.PlayerName(), have)
	for item, n in pairs(bags) do
		local price, at = ns.Live(item)
		if price then n = ns.SpareInBags(item, plan, n) end
		if n > 0 and price and not ns.IsKept(item) and time() - (at or 0) < LIVE_DAYS * 86400 and price * n >= 50 then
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
local heldPost = { dip = {}, raid = {}, craft = {}, cash = {} }
local function buildPost()
	heldPost = { dip = {}, raid = {}, craft = {}, cash = {} }
	if not (ns.HasCompanion and ns.HasCompanion()) then return fromScan(capped(bagsWithPrices())) end
	local plan = ns.BuildPlan(GetMoney(), ns.PlayerName(), have)
	local now, later, _, _, _, raidHold, dipHold = ns.PostQueue(plan, math.max(0, GetMoney() - (plan.spent or 0)))
	local bags, out = ns.TradableBagCounts(), {}
	-- (what your crafting keeps, said under the list: "Kept for Blacksmithing: Gold Bar 11, ...". 2026-12-14, the owner)
	local keep, keepProf = {}, {}
	if ns.CraftKeep then keep, keepProf = ns.CraftKeepAfter(ns.PlayerName(), plan) end
	for item, q in pairs(keep or {}) do
		local held = math.min(q, bags[item] or 0)
		if held > 0 then
			local p = keepProf[item] or "your crafting"
			heldPost.craft[p] = heldPost.craft[p] or {}
			table.insert(heldPost.craft[p], { item = item, qty = held })
		end
	end
	-- (and what your gold doesn't cover the deposits of: "Nothing left to do here" beside the Gold tab's "Post Golden Rod x8",
	-- to a player short of gold till a vendor had paid for their silk. 2026-12-24, the play review)
	for kind, list in pairs({ dip = dipHold or {}, raid = raidHold or {}, cash = later or {} }) do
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
	local A, out, byKey = C_AuctionHouse, {}, {}
	if not (A and A.GetNumOwnedAuctions) then return out end
	local SOLD = (Enum and Enum.AuctionStatus and Enum.AuctionStatus.Sold) or 1
	for i = 1, A.GetNumOwnedAuctions() or 0 do
		local info = A.GetOwnedAuctionInfo(i)
		local id = info and info.auctionID
		if id and not secret(id) and info.status ~= SOLD and info.itemKey and info.itemKey.itemID and info.buyoutAmount then
			-- (each version of a piece of gear by itself: another version's cheaper listing doesn't undercut this one.
			-- 2026-12-22, the product review: the 90s one was offered for cancel over a 19s one of another suffix)
			local item, link = info.itemKey.itemID, info.itemLink
			if type(link) ~= "string" or secret(link) then link = nil end
			local key = table.concat({ item, info.itemKey.itemLevel or 0, info.itemKey.itemSuffix or 0, versionOf(link) or "" }, ":")
			local t = byKey[key]
			if not t then
				t = { kind = "cancel", item = item, itemKey = info.itemKey, link = link, auctions = {}, step = "scan" }
				byKey[key], out[#out + 1] = t, t
			end
			-- buyoutAmount is per unit for commodities, as the default UI's Auctions tab shows it
			local left = info.timeLeftSeconds
			t.auctions[#t.auctions + 1] = { id = id, qty = info.quantity or 1, unit = info.buyoutAmount,
				left = type(left) == "number" and not secret(left) and left / 3600 or nil }
		end
	end
	return out
end

local buying = nil   -- (the task confirmed, till the auction house answers; a Refresh drops `busy`)
local quoted         -- the task whose price is on the button

-- The Buy tab: the gold plan's mats and your crafting stretch's, once you've added them. Their prices are checked here
-- first (CheckPrices.lua), all of them with one click (ns.CheckStart, below: searches only), then the list is what's worth
-- buying at those: a craft that no longer pays drops out with its mats, a stretch's mat over your max waits
local check = { on = false }   -- the check (ns.CheckStart): { on, done, total, tries, item, was, changed, slow }
local ended = {}     -- this visit: what you bought or it couldn't buy, under the list when it's made again
local function waitNote(item, unit, max)
	local hint = ns.GatherHint and ns.GatherHint(item)
	return (unit and string.format("%s each, over your max %s: ", ns.Money(unit), ns.Money(max)) or "none listed now: ") ..
		(hint and (hint .. ", or wait") or "wait for it")
end
local function buildBuy()
	local me = ns.PlayerName()
	local plan, out, byItem, waits = ns.BuildPlan(GetMoney(), me, have), {}, {}, {}
	local todo = #ns.CheckTodo()
	out.check = todo > 0 and todo or nil
	local function add(item, qty, price, into, most, who)
		local max, t = most or math.floor(price * ns.MaxPricePct() / 100), byItem[item]
		if t then
			t.qty, t.max, t.est = t.qty + qty, math.max(t.max, max), t.est + qty * price
			t.whose[#t.whose + 1] = string.format("%d for %s", qty, who)
			return
		end
		t = { kind = "buy", mine = true, item = item, qty = qty, max = max, est = qty * price, step = out.check and "check" or "quote",
			into = into, whose = { string.format("%d for %s", qty, who) } }
		byItem[item], out[#out + 1] = t, t
	end
	-- (the gold plan's, once you've added them: Today's "Buy on the AH" step. 2026-12-14, the owner, only doing his
	-- Blacksmithing, saw Mageroyal and fish for crafts he'd never opened)
	for _, b in ipairs(ns.PlanBuyOn and ns.PlanBuyOn() and plan.buy or {}) do
		if not b.vendor and b.price then
			add(b.item, b.qty, b.price, b.into, nil, "today's crafts")   -- (what the added climbs use of yours isn't in it: ns.BuildPlan)
		end
	end
	-- Crafting mats you added from the Crafting tab's shopping list ("Add to the AH Buy tab")
	for _, b in ipairs(ns.CraftBuys and ns.CraftBuys(me) or {}) do
		local from = byItem[b.item] and byItem[b.item].qty or 0
		local max = math.floor(math.min(b.price * ns.MaxPricePct() / 100 + (b.room or 0), math.max(b.price * 2, b.price * ns.MaxPricePct() / 100)))
		local n = not out.check and ns.CheckedWithin(b.item, from, b.qty, max) or b.qty
		if ns.BuySkipped(b.item) then n = 0 elseif n < b.qty then
			-- (the rest of them: over your max, or not listed. The checklist marks the steps that wait for it)
			local cost, got = ns.CheckedCost(b.item, from + n, b.qty - n)
			local unit = got > 0 and math.floor(cost / got) or nil
			waits[#waits + 1] = { kind = "buy", item = b.item, qty = b.qty - n, max = max, step = "wait", note = waitNote(b.item, unit, max) }
			ns.NotePricey(b.item, unit or 0, max)
		elseif ns.CheckedCost(b.item, 0, 1) then
			ns.NotePricey(b.item, nil)
		end
		if n > 0 then add(b.item, n, b.price, b.into, max, b.prof) end
	end
	-- a recipe the stretch buys: its price here, and a click searches for it (single items are bought in Browse)
	for _, r in ipairs(ns.CraftRecipes and ns.CraftRecipes(me) or {}) do
		local cost, got = ns.CheckedCost(r.item, 0, 1)
		local none = cost and got < 1
		out[#out + 1] = { kind = "buy", item = r.item, qty = 1, est = r.price, step = out.check and "check" or none and "wait" or "browse",
			total = not out.check and not none and r.price or nil, recipe = true, name = r.name,
			note = none and "None listed now: wait for one" or "To learn " .. ns.CraftName({ item = r.into, name = r.intoName }) .. ". Click to find it",
			tip = not none and "Click to search for it, then buy it in the auction house's own window." ..
				(not out.check and r.price > (r.set or 0) * 1.2 and string.format(" The plan was set at %s.", ns.UI.Plain(ns.Money(r.set))) or "") or nil }
	end
	local listed = #out > 0 or #waits > 0
	for _, t in ipairs(waits) do out[#out + 1], byItem[t.item] = t, t end
	if listed or (ns.PlanBuyOn and ns.PlanBuyOn()) then
		for _, item in ipairs(ns.BuySkips()) do
			out[#out + 1] = { kind = "buy", item = item, step = "skipped", unskip = true, note = "Left off for a few hours. Click it to put it back" }
		end
	end
	for _, t in ipairs(ended) do if t.step == "done" or not byItem[t.item] then out[#out + 1] = t end end
	return out
end

-- Flips: listings in the pipeline's last hourly AH snapshot priced well under what they resell for (wowgold.opportunities).
-- The snapshot can be hours old, so every buy gets a live price first and is skipped if it's over the max. Gold kept
-- out of the plan (/gf reserve) is never spent on flips.
-- (what a deal has to bring in for its clicks: half a minute of yours, as the Gold page counts a flip. 2026-12-23, the panel
-- check: a level 60 with 500g was sent to buy 16 Crawler Claws for 2s)
local function clicksWorth(least) return ns.FlipClicks(least) end
local function buildFlip()
	local out = {}
	local list, small = ns.FlipsFor(math.max(0, GetMoney() - (ns.Reserve and ns.Reserve() or 0)))
	for _, t in ipairs(list) do
		local x = t.x
		out[#out + 1] = { kind = "buy", flip = true, hold = x.hold, item = x.item, qty = t.qty, max = x.max, sell = x.sell, spd = x.spd, step = "quote" }
	end
	out.small = small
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

local lastSnipe   -- the Snipe task searched last, so its result stays in view after the button moves on
local noDeal = {}    -- item -> { price, at }: checked and no deal at that price; auto-scan doesn't recheck it for a while
local NO_DEAL_FOR = 300
local snipeBought = 0   -- this AH visit, across scans
local RESCAN = 10       -- auto-scan: seconds between full browses once the whole AH has been checked
local auto = { stuckAfter = 20, on = false, scans = 0, lastFull = -RESCAN, lastAsk = -10, pauseUntil = 0 }
ns.SnipeAutoOn = function() return auto.on end   -- the price scan (Scan.lua) won't start while this pages the AH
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
local function snipeMaxPay(x) return math.floor((x.sell * KEEP - x.dl) / (1 + (x.m or SNIPE_MARGIN))) end

-- Without the companion (2026-12-20, the addon-only review: Snipe was a dead tab, and the release's region prices carry
-- each item's sale price and sales a day; "yes do both fixes"): an item's deal price from those, with a wider margin
-- (REGION_MARGIN: a region's price isn't your realm's), only for items that sell REGION_MIN_SOLD+ a day region-wide.
-- Stackable: a commodity (a live search and the flip rule); anything else listed for you to check, as gear.
-- { s, d, c, g, m, r = true } as the companion's records (wowgold.opportunities.snipe_prices), or nil
local REGION_MARGIN, REGION_MIN_SOLD = 0.40, 5
function ns.SnipeRegionPrices() return ns.otherHouse ~= nil or ns.pricesSource == "snapshot" and not (ns.HasCompanion and ns.HasCompanion()) end
local function regionNote()
	if ns.otherHouse then
		return string.format("The companion's prices are the %s auction house's, so here a deal is %d%% or more under them, for "
			.. "items that sell every day.", ns.otherHouse, math.floor(REGION_MARGIN * 100 + 0.5))
	end
	return string.format("Without the companion, a deal is %d%% or more under your region's sale price (prices from %s), for " ..
		"items that sell every day. The companion checks against your own realm's prices.", math.floor(REGION_MARGIN * 100 + 0.5),
		ns.PricesAgeWords and ns.PricesAgeWords() or "this version")
end
local REGION_SHARE = 0.1   -- buy at most this share of a day's sales (FLIP_DAYS_OF_SALES in the pipeline)
local function regionSnipe(id)
	if not ns.SnipeRegionPrices() then return nil end
	local pi = ns.PriceInfo and ns.PriceInfo(id)
	if not (pi and pi.price and (pi.spd or 0) >= REGION_MIN_SOLD) or pi.xp == 1 then return nil end
	local sell = ns.WorthCap(id, (pi.sale and pi.sale > 0) and math.min(pi.price, pi.sale) or pi.price)
	local stack = C_Item and C_Item.GetItemInfo and select(8, C_Item.GetItemInfo(id))
	if not stack then return nil end   -- (not in the item cache yet: next scan)
	local dl = 0
	if stack > 1 and ns.Deposit then dl = ns.Deposit(id, 1) or 0 end
	return { s = sell, d = dl, c = math.max(1, math.floor(pi.spd * REGION_SHARE)), g = stack <= 1 and 1 or nil, m = REGION_MARGIN, r = true }
end

-- How long an item has been at its deal price, from your own scans (2026-12-21): most price errors are gone within the
-- hour, so one still there hours later says so on its row (three weeks of hourly AH data: after 4 hours about twice as
-- many of these buys lost money). It's only a note: more than half still paid. The companion's prices leave out what is
-- often that cheap (wowgold.opportunities.usual_lows). Kept per ruleset as "first:last seen:lowest"; a dearer scan, a day
-- without one or a drop of 30% more starts it again.
local CHEAP_FOR, CHEAP_GAP, CHEAP_DROP = 4 * 3600, 24 * 3600, 0.7
local function cheapTable()
	if not ns.db then return {} end
	local rs = ns.HouseKey()
	ns.db.snipeCheap = ns.db.snipeCheap or {}
	ns.db.snipeCheap[rs] = ns.db.snipeCheap[rs] or {}
	return ns.db.snipeCheap[rs]
end
local function cheapParse(v)
	local first, last, low = tostring(v or ""):match("^(%d+):(%d+):(%d+)$")
	return tonumber(first), tonumber(last), tonumber(low)
end
-- seconds it's been this cheap, as far as your scans know (0: new); price nil: it isn't cheap (any more)
local function cheapFor(id, price)
	local t, now = cheapTable(), time()
	if not price then t[id] = nil return 0 end
	local first, last, low = cheapParse(t[id])
	if not first or now - last > CHEAP_GAP or price <= low * CHEAP_DROP then first, low = now, price end
	t[id] = string.format("%d:%d:%d", first, now, math.min(low, price))
	return now - first
end
local function cheapNote(secs)
	return secs and secs >= CHEAP_FOR and string.format(" · this cheap for %d h already", math.floor(secs / 3600)) or ""
end
local function thinNote(item, single)
	local w = ns.ThinPrice(item, single)
	return w and " · " .. w or ""
end
local function pruneCheap()
	local t, now = cheapTable(), time()
	for id, v in pairs(t) do
		local _, last = cheapParse(v)
		if not last or now - last > CHEAP_GAP then t[id] = nil end
	end
end

-- how old the companion's prices are, in seconds (nil without them). Over a day old, a deal needs the region's wider
-- margin: what an item resells for has moved since
local OLD_PRICES = 24 * 3600
local function pricesOld()
	local at = ns.data and ns.data.generated
	return type(at) == "number" and math.max(0, time() - at) or nil
end
local function priceNote()
	if ns.SnipeRegionPrices() then return regionNote() end
	local old = pricesOld()
	if not old then return nil end
	if old > OLD_PRICES then
		return string.format("The companion's prices are from %s, so a deal has to be %d%% or more under what an item sells for. " ..
			"Run the companion and /reload for fresh ones.", ns.Ago(ns.data.generated), math.floor(REGION_MARGIN * 100 + 0.5))
	end
	return "What items sell for is from the companion's prices, " .. ns.Ago(ns.data.generated) .. "."
end

local function buildSnipe()
	scan, lastSnipe = { sent = false, full = false, checked = 0, ids = {}, gear = {} }, nil
	pruneCheap()
	return {}
end

-- is this deal gear, bought and relisted by hand? The companion marks what isn't a commodity (x.g), but one on the price
-- feed doesn't know which are, and marked them all: Snipe then found nothing (2026-12-22, the product review). What
-- stacks isn't gear, by the game's own word; its kind (trade goods, consumables, reagents) till the item has loaded
local STACKS = { [0] = true, [5] = true, [7] = true }
local function isGear(id, x)
	if not x.g then return false end
	local stack = C_Item and C_Item.GetItemInfo and select(8, C_Item.GetItemInfo(id))
	if stack then return stack <= 1 end
	local class = C_Item and C_Item.GetItemInfoInstant and select(6, C_Item.GetItemInfoInstant(id))
	return not STACKS[class or -1]
end

-- One batch of browse results: each item listed under its deal price (and within your spare gold) becomes a candidate.
local function onBrowse(results)
	scan.error = nil
	local P, budget = ns.data and ns.data.plan and ns.data.plan.snipe or {}, snipeBudget()
	local wide = (pricesOld() or 0) > OLD_PRICES and REGION_MARGIN or nil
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
			local x = P[id] or regionSnipe(id)   -- { s = sells for, d = deposits lost, c = cap, g = 1 for gear } (Pack.lua)
			local margin = x and (x.m or wide)
			local maxPay = x and snipeMaxPay({ sell = x.s, dl = x.d, m = margin })
			local known = noDeal[id] and noDeal[id].price == min and time() - noDeal[id].at < NO_DEAL_FOR
			local cheap = (maxPay and not r.containsOwnerItem) and cheapFor(id, min <= maxPay and min or nil) or 0
			if maxPay and min <= maxPay and min <= budget and not known then
				local profit = math.floor(x.s * KEEP - x.d - min)
				local gear = isGear(id, x)
				if gear and (profit < GEAR_MIN_PROFIT or not ns.HoldsOn()) then
					-- a few silver isn't worth buying and relisting by hand; and gear is paused unless /gf holds
				elseif not gear and profit * x.c < clicksWorth(SNIPE_MIN_PROFIT) then
					-- (as many as sell in a day bring in less than the clicks are worth: a click to check it was one for
					-- nothing. 2026-12-23, the panel check: Haunch of Meat, 11c in all)
				elseif gear then
					noDeal[id] = { price = min, at = time() }   -- not checked again until its price changes
					local seen = false
					for _, g in ipairs(gearFound) do seen = seen or (g.item == id and g.price == min) end
					if not seen then
						gearFound[#gearFound + 1] = { item = id, price = min, sell = x.s, profit = profit, found = time(), region = x.r,
							cheap = cheap }
						table.sort(gearFound, function(a, b) return a.profit > b.profit end)
						if ns.SnipeAlert then ns.SnipeAlert() end
					end
				else
					table.insert(lists.snipe, { kind = "snipe", snipe = true, item = id, sell = x.s, dl = x.d, cap = x.c, maxPay = maxPay,
						listed = min, step = "scan", m = margin, region = x.r, cheap = cheap })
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
			if q > 0 and not ns.AltsOnly(info) then levels[#levels + 1] = { price, q } end
		end
	end
	table.sort(levels, function(a, b) return a[1] < b[1] end)
	return levels
end

-- (the same for a single item, a recipe: each listing's buyout)
local function itemLevels(key)
	local AH, levels = C_AuctionHouse, {}
	for i = 1, math.min(AH.GetNumItemSearchResults(key) or 0, 50) do
		local info = AH.GetItemSearchResultInfo(key, i)
		local price = info and info.buyoutAmount
		if price and not secret(price) and not info.containsOwnerItem and not info.containsAccountItem then
			levels[#levels + 1] = { price, info.quantity or 1 }
		end
	end
	return levels
end

-- Post tab: buy the few cheapest listings instead of undercutting them? Worth it when posting everything (yours and
-- what you bought) 1c under the next listing beats undercutting the cheap ones by RESET_MIN_GAIN, every bought unit
-- resells for 5%+ more than it cost after the cut, you'd buy no more than you're posting, and it fits your spare gold.
-- Returns { qty, max, post, gain } or nil. Looks at most RESET_LEVELS price levels deep.
local RESET_LEVELS, RESET_MIN_GAIN = 3, 100
function ns.ResetPlan(t, levels, floor, budget)
	local best, k, cost = nil, 0, 0
	local least = clicksWorth(RESET_MIN_GAIN)
	-- (never to post at over twice what it sells for: a 90g listing of a 2s ore is a bait. 2026-12-22, the product review)
	local pi, it = t.item and ns.PriceInfo(t.item), t.item and ns.data and ns.data.items and ns.data.items[t.item]
	local cap = t.item and 2 * (it and it.p or pi and pi.price or 0) or math.huge
	local undercut = levels[1] and levels[1][1] - 1
	local held = not undercut or (floor and undercut < floor)
	for j = 1, math.min(RESET_LEVELS, #levels - 1) do
		local unit, qty = levels[j][1], levels[j][2]
		k, cost = k + qty, cost + unit * qty
		if k > t.qty or cost > budget then break end
		local post = levels[j + 1][1] - 1
		if post <= cap and (not floor or post >= floor) and post * KEEP >= unit * 1.05 then
			-- what posting brings in either way (held: nothing now)
			local gain = (t.qty + k) * post * KEEP - cost - (held and 0 or t.qty * undercut * KEEP)
			if gain >= least and (not best or gain > best.gain) then
				best = { qty = k, max = unit, post = post, gain = math.floor(gain) }
			end
		end
	end
	return best
end

function ns.SnipeDeal(t, budget)
	local levels = commodityLevels(t.item)
	local best, taken, cost, least = nil, 0, 0, clicksWorth(SNIPE_MIN_PROFIT)
	for i, l in ipairs(levels) do
		local unit, qty = l[1], l[2]
		local q = math.min(qty, t.cap - taken)
		while q > 0 and cost + q * unit > budget do q = q - 1 end
		if q <= 0 then break end
		local rest = (q == qty and levels[i + 1]) and levels[i + 1][1] or unit
		local sell = math.min(t.sell, rest - 1)
		local net, need = sell * KEEP - t.dl, unit * (1 + (t.m or SNIPE_MARGIN))
		if t.sell * KEEP - t.dl < need then break end   -- (too dear whatever is listed behind it)
		taken, cost = taken + q, cost + q * unit
		local profit = taken * net - cost
		-- (a price with another just behind it doesn't end the look: 34 at 39c, one at 45c and the next at 90c is a deal
		-- for all 35. 2026-12-22, the product review)
		if net >= need and profit >= least and (not best or profit > best.profit) then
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
	if (math.min(t.sell, nxt - 1) * KEEP - t.dl) >= c * (1 + (t.m or SNIPE_MARGIN)) then
		return string.format("cheapest %s, but too few that cheap: under %s in all isn't worth the clicks", ns.Money(c),
			ns.Money(clicksWorth(SNIPE_MIN_PROFIT)))
	end
	return string.format("cheapest %s, but more are listed at %s: reselling under those leaves no %d%% margin", ns.Money(c), ns.Money(nxt),
		math.floor((t.m or SNIPE_MARGIN) * 100 + 0.5))
end

local BUILD = { post = buildPost, cancel = buildCancel, buy = buildBuy, flip = buildFlip, snipe = buildSnipe }

-- waiting on the AH's answer to a click; the button comes back after TIMEOUT if it never answers
local function wait(kind, t, qty)
	busy = { kind = kind, task = t, qty = qty, at = GetTime() }
	auto.asked = auto.asked or busy.at
	C_Timer.After(TIMEOUT + 0.1, function() ns.RefreshAH() end)
	C_Timer.After(auto.stuckAfter + 1, function() ns.RefreshAH() end)
end
-- one item's listings, for the click or check that's waiting (busy), asked for as the game's own window does (2026-12-30,
-- seen in game): gear by buyout and bid, a commodity with no order, not "your own apart" (the last argument): yours are
-- told apart by each listing's own marks (lowestItem, commodityLevels). The item's key info is waited on first, as the
-- client can lose a search sent before it has it
local LOADING = 8   -- (seconds; under TIMEOUT, after which the button works again)
local function ask(key)
	local A, S, mine = C_AuctionHouse, Enum.AuctionHouseSortOrder, busy
	local function try()
		if busy ~= mine then return end   -- (closed, or something else was clicked)
		local info
		if A.GetItemKeyInfo then
			info = A.GetItemKeyInfo(key)
			if not info then
				if auto.asked == mine.at then auto.asked = nil end   -- (nothing sent, so nothing of this one's is unanswered)
				if GetTime() - mine.at < LOADING then C_Timer.After(0.2, try)
				elseif mine.kind == "search" then
					busy, mine.task.note = nil, "the game hasn't loaded this item yet: click again in a few seconds"
					ns.RefreshAH()
				end
				return
			end
		end
		local gear = info and not secret(info.isCommodity) and info.isCommodity == false
		local sorts = gear and { { sortOrder = S and S.Buyout or 4, reverseSort = false },
			{ sortOrder = S and S.Bid or 3, reverseSort = false } } or {}
		auto.asked = auto.asked or GetTime()
		A.SendSearchQuery(key, sorts, false)
	end
	try()
end
-- the AH no longer answers: a request the server never replied to holds up every one after it, the game's own window's
-- too, till you log out (2026-12-30 in game, "AH isn't showing items or searching at all", the Buy tab on "Checking 1 of
-- 7" for good; other players have it with no addons on). One of ours unanswered for stuckAfter seconds, with nothing else
-- answered since, and the game still not ready for the next. (Not ready alone isn't enough: Forever can say so while all
-- works, and another addon's scan keeps it busy)
local function stalled()
	local ready = C_AuctionHouse.IsThrottledMessageSystemReady
	return auto.asked ~= nil and GetTime() - auto.asked >= auto.stuckAfter and ready ~= nil and ready() == false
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
	if tab == "buy" and lists.buy and lists.buy.check then return nil end   -- (prices first: ns.CheckStart)
	if tab == "snipe" then return openDeal() or nextCandidate() end
	for _, t in ipairs(lists[tab] or {}) do
		if not FINISHED[t.step] then return t end
	end
end

-- ---------------------------------------------------------------- one action per click

local function linkOf(info)
	local l = info and info.hyperlink
	return type(l) == "string" and not secret(l) and l or nil
end
-- the first bag slot with this item you could post; with `link`, only one of that link's version
local function findSlot(item, link, exact)
	for bag = 0, 5 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = C_Container.GetContainerItemInfo(bag, slot)
			if info and info.itemID == item and not info.isBound
				and (not exact or versionOf(linkOf(info)) == versionOf(link)) then return bag, slot, linkOf(info) end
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
	local link = linkOf(C_Container.GetContainerItemInfo(bag, slot))
	local key
	if A.GetItemKeyFromItem then
		local ok2, k = pcall(A.GetItemKeyFromItem, loc)
		key = ok2 and type(k) == "table" and k or nil
	end
	return bag, slot, key, link
end

-- a post's name: the version in your bags when the item comes in versions (2026-12-20, the owner: the Post tab said
-- "Robust Girdle of the Tiger" for a Robust Girdle of Arcane Protection), else the item's. The bag item is looked up
-- once; each search looks again (postSource), as the next one can be another version
local function postName(t)
	if t.kind == "post" and not t.link and not t.linkLooked then
		t.linkLooked = true
		local _, _, link = findSlot(t.item)
		t.link = link
	end
	local l = (t.kind == "post" or t.kind == "cancel") and t.link
	local n = l and versionOf(l) and l:match("|h%[(.-)%]|h")
	if n and n ~= "" then return n end
	return name(t.item)
end
function ns.AHPostName(...) return postName(...) end   -- (tests)

local function search(t)
	local A = C_AuctionHouse
	if t.kind == "post" then   -- (gear: the version in your bags, looked at again each time: the next one can be another)
		t.bag, t.slot, t.itemKey, t.link = postSource(t)
	end
	wait("search", t)
	t.note = "searching the AH..."
	ask(t.itemKey or A.MakeItemKey(t.item))
end

local function post(t)
	local A, floor = C_AuctionHouse, floorOf(t)
	if not t.price or (floor and t.price < floor) then   -- never under the floor, whatever happened since the scan
		t.step, t.note = "hold", "price under your min"
		return
	end
	local count = ns.TradableBagCounts()[t.item] or 0
	-- (the version that was priced, never another one at its price: 2026-12-22, the product review. Only another version
	-- left: this click searches for that one's price instead)
	local bag, slot = findSlot(t.item, t.link, true)
	if t.bag then   -- (the very one the search priced, while it's still there)
		local info = C_Container.GetContainerItemInfo(t.bag, t.slot)
		if info and info.itemID == t.item and not info.isBound and versionOf(linkOf(info)) == versionOf(t.link) then
			bag, slot = t.bag, t.slot
		end
	end
	if not bag and count > 0 and findSlot(t.item) then
		t.step, t.price = "scan", nil
		search(t)
		return
	end
	if not bag or count == 0 then
		t.step, t.note = "done", t.inMail and "the ones you bought are in your mailbox: take them out, then post them here" or "none left in your bags"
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
	buying, t.buyAt = t, GetTime()
	t.note = "buying..."
end

-- the Buy tab's list again, from what's known now: a mat that can't be bought takes its craft's other mats off with it
local function rebuy(t)
	if not (t and t.mine) then return end
	if t.step == "pricey" or t.step == "none" then ended[#ended + 1] = t end
	lists.buy = buildBuy()
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- ---------------------------------------------------------------- what the AH answered

-- Cancel tab: undercut auctions left up when what's under them and they themselves are no more than SELLS_SHARE of what
-- sells before they run out (others will list under you again meanwhile), for what sells SELLS_FAST a day or more
local SELLS_FAST, SELLS_SHARE = 20, 0.5

-- post at the price the cheapest listing `low` leaves, or hold under your min (the reason in the note)
decidePost = function(t, low)
	local scale = ns.VersionScale and ns.VersionScale(t.item, t.link)
	local floor = floorOf(t)
	t.price = ns.AHPostPrice(t.item, low, scale)
	if t.price then
		t.step = "ready"
	elseif not low then   -- (nobody else's, and nothing to go by: it said "cheapest is -, under your min 44c". 2026-12-23)
		t.step, t.note = "hold", "nobody else is selling one and its price isn't known yet: keep it, or post it yourself at a price you'd take"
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
		-- (never gear that comes in versions: the scan's price is the cheapest of any version, so a 2g one was posted at
		-- 16s. 2026-12-22, the product review; it's searched by itself, as before the scan)
		local _, _, link = findSlot(t.item)
		if t.kind == "post" and t.step == "scan" and not t.resetOffered and not versionOf(link) then
			local p, at = ns.Live(t.item)
			if p and at and time() - at <= SCAN_FRESH then
				t.low, t.fromScan = p, true
				decidePost(t, p)
			end
		end
	end
	return list
end
function ns.AHPostFromScan(list) return fromScan(list or lists.post) end   -- (tests)

local checked   -- (below: an answer for the Buy tab's price check)
local function onSearch(itemID, itemKey)
	if busy and busy.kind == "check" then
		if busy.task.item == itemID then checked(itemID, itemKey) end
		return
	end
	local t = busy and busy.kind == "search" and busy.task
	if not t or t.item ~= itemID then return end
	busy = nil
	local low = itemKey and ns.LowestItem(itemKey) or ns.LowestCommodity(itemID)
	t.low, t.note = low, nil
	local floor = floorOf(t)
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
				note = string.format("%d listed under %s: resells ~%s, ~+%s%s", deal.qty, ns.Money(deal.max + 1), ns.Money(deal.sell),
					ns.Money(deal.profit), (t.region and " (at your region's price)" or "") .. cheapNote(t.cheap)) })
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
		-- (a few listed under yours of something that sells by the hundred go first and yours go next: canceling only
		-- loses the deposit and the time. 2026-12-23, the advice review)
		local levels = not itemKey and commodityLevels(t.item) or nil
		local spd = levels and ns.PostCap and select(2, ns.PostCap(t.item)) or 0
		local waits
		for _, a in ipairs(t.auctions) do
			if low and a.unit > low and (not floor or low - 1 >= floor) then
				local ahead = 0
				for _, l in ipairs(levels or {}) do if l[1] < a.unit then ahead = ahead + l[2] end end
				-- (50 rows read at most: past those, how many are under yours isn't known)
				local all = levels and #levels > 0 and levels[#levels][1] >= a.unit
					or (C_AuctionHouse.GetNumCommoditySearchResults(t.item) or 0) <= 50
				if all and spd >= SELLS_FAST and ahead + a.qty <= spd * math.min(a.left or 12, 24) / 24 * SELLS_SHARE then
					waits = math.max(waits or 0, ahead)
				else
					t.under[#t.under + 1] = a
				end
			end
		end
		-- (worth less in all than canceling, the mailbox and posting again are: left up. 2026-12-23, the panel check)
		local back = 0
		for _, a in ipairs(t.under) do back = back + a.qty * low * KEEP end
		if #t.under > 0 and back < clicksWorth() then
			t.under, t.step = {}, "ok"
			t.note = string.format("undercut to %s, but all of it brings in about %s: not worth canceling, leave it", ns.Money(low), ns.Money(back))
		elseif #t.under == 0 and waits then
			t.step = "ok"
			t.note = string.format("only %d listed under yours and about %d sell a day: yours go next, leave it", waits, math.floor(spd + 0.5))
		elseif #t.under > 0 then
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
	if event ~= "UI_ERROR_MESSAGE" then   -- (an answer, to whoever asked: it isn't stuck)
		auto.asked = nil
		if auto.saidStuck then ns.RefreshAH() end
		if event == "AUCTION_HOUSE_THROTTLED_MESSAGE_RESPONSE_RECEIVED" then return end
	end
	if event == "UI_ERROR_MESSAGE" then
		-- "Internal auction error.": the AH refused a search or a page, usually asked too soon after the last one
		local _, msg = ...
		if secret(msg) or not ERR_AUCTION_DATABASE_ERROR or msg ~= ERR_AUCTION_DATABASE_ERROR then return end
		auto.asked = nil
		if not (busy and (busy.kind == "browse" or busy.kind == "search" or busy.kind == "check")) then return end
		local t, checking = busy.task, busy.kind == "check"
		busy = nil
		if checking then   -- (it asks again by itself in a few seconds, and slower)
			check.slow = true
			local n = (check.tries[t.item] or 0) + 1
			check.tries[t.item] = n
			if n >= 3 then ns.CheckSave(t.item, nil); check.done = check.done + 1 end   -- (never stuck on one)
			if ns.SnipeBackOff then ns.SnipeBackOff() end
			return
		end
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
		if t.qty > 0 and versionOf(t.link) and not findSlot(t.item, t.link, true) and findSlot(t.item) then
			t.step, t.price, t.link, t.linkLooked = "scan", nil, nil, nil   -- (the next one is another version: its own price)
		end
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
	elseif event == "COMMODITY_PRICE_UPDATED" and not busy and quoted and quoted.step == "confirm" then
		-- a price that changes while the button says Buy: it went on showing the first (2026-12-22). It can be another
		-- window's purchase too, so it isn't ours to show or cancel: the next click asks again
		local unit, total = ...
		if not secret(unit) and unit == quoted.unit and total == quoted.total then return end
		quoted.step, quoted.note = "quote", "the price changed: get it again"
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
			if t.mine then ns.CheckSave(t.item, { { unit, t.qty } }, true) end   -- (dearer than the check found)
			rebuy(t)
		elseif overBudget(t, total) then
			t.step, t.note = "pricey", overBudget(t, total)
			if C_AuctionHouse.CancelCommoditiesPurchase then C_AuctionHouse.CancelCommoditiesPurchase() end
		else
			t.step, t.note, quoted = "confirm", nil, t
		end
	elseif event == "COMMODITY_PRICE_UNAVAILABLE" and busy and busy.kind == "quote" then
		local t = busy.task
		t.step, t.note, busy = "none", "none for sale (if it isn't a stackable trade good, buy it in the Browse tab)", nil
		if t.mine and ns.CheckStacks(t.item) then
			ns.CheckSave(t.item, {})
			rebuy(t)
		end
	elseif event == "COMMODITY_PURCHASE_SUCCEEDED" and buying then
		local t = buying
		buying = nil
		if GetTime() - (t.buyAt or 0) > 30 then return end   -- (no answer came to ours: this is another window's)
		ns.NoteInMail(t.item, t.qty)
		ns.CheckTake(t.item, t.qty)
		if t.mine then ended[#ended + 1] = t end
		if t.forPost then t.forPost.qty, t.forPost.inMail = t.forPost.qty + t.qty, true end   -- a reset: post what you bought along with yours
		-- logged by Accounting.lua (ns.SetBuyReason above), which sees every AH purchase whichever window made it
		if t.snipe then snipeBought = snipeBought + 1 end
		if not (busy and busy.task == t) then   -- (Refresh or Skip meanwhile: the lists were made again without it)
			t.step, t.note = "done", nil
			ns.AHInvalidate("flip")
			ns.AHInvalidate("buy")
			return
		end
		t.step, t.note, busy = "done", t.flip and "take them out of your mailbox, then post them from the Post tab (its min covers what you paid)" or nil, nil
	elseif event == "COMMODITY_PURCHASE_FAILED" and buying then
		buying = nil
		if not (busy and busy.kind == "buy") then return end
		busy.task.step, busy.task.note, busy = "quote", "the purchase failed (the price may have changed): get a new price", nil
	else
		return
	end
	ns.RefreshAH()
end

-- ---------------------------------------------------------------- the click

-- seconds between its searches: one item's listings are a small question, so faster than a page of the whole AH, while the
-- game says it's ready for more; Snipe's pace once the AH has said it's too fast, or on a client that can't say
local function checkGap()
	local ready = C_AuctionHouse and C_AuctionHouse.IsThrottledMessageSystemReady
	return (check.slow or not ready) and PAGE_GAP or 1
end
local function actionLabel(t)
	if tab == "buy" and check.on then
		return string.format("Checking %d of %d: %s", math.min(check.done + 1, check.total), check.total, check.item and name(check.item) or "...")
	end
	local n = tab == "buy" and lists.buy and lists.buy.check
	if n then return string.format("Check prices for %d item%s (about %d seconds)", n, n == 1 and "" or "s", math.max(5, math.ceil(n * (checkGap() + 0.2) / 5) * 5)) end
	if tab == "cancel" and not ownedLoaded then return "Load my auctions" end
	if tab == "snipe" and not t then
		if not scan.sent then return "Scan the whole AH for price errors" end
		if not scan.full then return string.format("Load more of the AH (%d items checked)", scan.checked) end
		return "Scan the AH again"
	end
	if not t then return nil end
	if t.kind == "post" then
		local who = postName(t)
		local n = versionOf(t.link) and 1 or t.qty   -- (a version of gear: one a click, the next one can be another version)
		if t.step == "scan" then return string.format("Check the AH price for %s x%d", who, n) end
		return string.format("Post %s x%d at %s%s", who, n, ns.Money(t.price), n > 1 and " each" or "")
	elseif t.kind == "cancel" then
		if t.step == "scan" then return string.format("Check %s (%d listed)", postName(t), #t.auctions) end
		local a = t.under[1]
		return string.format("Cancel %s x%d at %s (cheapest other: %s)", postName(t), a.qty, ns.Money(a.unit), ns.Money(t.low))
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
	if waiting() or stalled() then return end
	busy = nil
	local A = C_AuctionHouse
	if tab == "cancel" and not ownedLoaded then
		A.QueryOwnedAuctions({})
		wait("owned")
	elseif tab == "buy" and lists.buy and lists.buy.check then
		ns.CheckStart()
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
	-- (not while a price is on its way: the answer doesn't say which item, and showed as the next one's. 2026-12-22)
	if waiting() and busy.kind == "quote" then return end
	if check.on then ns.CheckStop() return end
	local t = current()
	if t then
		if t.kind == "buy" and t.step == "confirm" and C_AuctionHouse.CancelCommoditiesPurchase then
			C_AuctionHouse.CancelCommoditiesPurchase()
		end
		t.step = "skipped"
		if t == focus then focus = nil end
		if t.mine then   -- (left off for a few hours, and what the plan would make of it with it)
			ns.SkipBuy(t.item)
			rebuy(t)
		end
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
	if which ~= "buy" and check.on then ns.CheckStop() end
	tab = which
	if not lists[tab] and (tab ~= "cancel" or ownedLoaded) then lists[tab] = BUILD[tab]() end
	ns.RefreshAH()
end

-- a list to build again next time it's shown (the Crafting tab added to the Buy tab)
ns.AHInvalidate = function(which)
	lists[which] = nil
	if which == tab and ns.AHIsOpen and ns.AHIsOpen() then ns.AHRebuild() end
end

function ns.AHRebuild()
	if tab == "cancel" then ownedLoaded = false end   -- reload your auctions first
	lists[tab], busy = (tab ~= "cancel") and BUILD[tab]() or nil, nil
	if tab == "snipe" then lastSnipe = nil end
	ns.RefreshAH()
end

-- ---------------------------------------------------------------- the Buy tab's price check (searches only)

-- One click looks up every mat on the list, then what the plan's crafts would sell, a search every second or two; what
-- comes on in place of a dropped craft too. It ends by itself, or when you leave the tab, close the AH or click Skip.
-- (2026-12-23, the owner: "maybe give a plan but require a scan of items in the plan first and then adjust the plan as
-- needed or something similar?")
local CHECK_MOST = 40   -- searches a click

-- the plan's crafts, to say what the check changed
local function planCrafts()
	local out = {}
	if not (ns.PlanBuyOn and ns.PlanBuyOn()) then return out end
	for _, e in ipairs(ns.BuildPlan(GetMoney(), ns.PlayerName(), have).crafts) do
		local x = out[e.c.item] or { n = 0, name = ns.CraftName(e.c) }
		x.n, x.why = x.n + e.n, e.short or e.skip
		out[e.c.item] = x
	end
	return out
end
local function whatChanged(was, now)
	local less, more = {}, {}
	for item, a in pairs(was) do
		local b = now[item] or { n = 0 }
		if b.n < a.n then
			less[#less + 1] = (b.n == 0 and string.format("Dropped %s x%d", a.name, a.n) or string.format("%s x%d, not %d", a.name, b.n, a.n)) ..
				(b.why and (": " .. b.why) or "")
		end
	end
	for item, b in pairs(now) do
		local n = b.n - (was[item] and was[item].n or 0)
		if n > 0 then more[#more + 1] = string.format("Added %s x%d", b.name, n) end
	end
	table.sort(less)
	table.sort(more)
	for _, l in ipairs(more) do less[#less + 1] = l end
	return less
end

local function stopCheck()
	if check.ticker then check.ticker:Cancel() end
	check.on, check.ticker, check.item = false, nil, nil
	if busy and busy.kind == "check" then busy = nil end
end
-- done, or stopped: the list from what was found (what's left to check, the button says)
function ns.CheckStop()
	if not check.on then return end
	stopCheck()
	lists.buy = buildBuy()
	check.changed = not lists.buy.check and whatChanged(check.was, planCrafts()) or nil
	if ns.RefreshPlan then ns.RefreshPlan() end
	ns.RefreshAH()
end

checked = function(item, itemKey)
	busy = nil
	local A = C_AuctionHouse
	local more = A.HasFullCommoditySearchResults and not A.HasFullCommoditySearchResults(item)
		or (A.GetNumCommoditySearchResults(item) or 0) > 50
	-- (an answer as single items: what stacks isn't sold so, there's nothing to go by; a recipe is)
	local levels
	if not itemKey then levels = commodityLevels(item) elseif not ns.CheckStacks(item) then levels, more = itemLevels(itemKey), nil end
	ns.CheckSave(item, levels, more)
	check.done = check.done + 1
	for _, t in ipairs(lists.buy or {}) do if t.item == item and t.step == "check" then t.step = "seen" end end
end

function ns.CheckTick()
	if not check.on then return end
	if tab ~= "buy" or not (panel and panel:IsShown()) or stalled() then ns.CheckStop() return end
	if waiting() then return end
	if busy and busy.kind == "check" then   -- (no answer in TIMEOUT: once more, then the companion's price stands)
		local item = busy.task.item
		busy = nil
		check.tries[item] = (check.tries[item] or 0) + 1
		if check.tries[item] >= 2 then ns.CheckSave(item, nil); check.done = check.done + 1 end
	end
	local now = GetTime()
	local ready = C_AuctionHouse.IsThrottledMessageSystemReady
	if ready and ready() == false then auto.asked = auto.asked or now return end   -- (held up by a request before ours: stalled)
	if ready then auto.asked = nil end
	if now < auto.pauseUntil or now - auto.lastAsk < checkGap() or (ns.ScanRunning and ns.ScanRunning()) then return end
	local todo = ns.CheckTodo()
	local x = todo[1]
	if not x or check.done >= CHECK_MOST then ns.CheckStop() return end
	check.total = math.max(check.total, check.done + #todo)
	check.item, auto.lastAsk = x.item, now
	wait("check", x)
	ask(C_AuctionHouse.MakeItemKey(x.item))
	ns.RefreshAH()
end

function ns.CheckStart()
	if check.on or not lists.buy then return end
	check = { on = true, done = 0, total = lists.buy.check or 0, tries = {}, was = planCrafts(), slow = check.slow }
	check.ticker = C_Timer.NewTicker(0.5, function() ns.CheckTick() end)
	ns.CheckTick()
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
	if stalled() then ns.SnipeAuto(false) return end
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
	buy = { quote = "", check = GREY .. "not checked|r", seen = GREEN .. "checked|r", wait = RED .. "wait|r", confirm = WHITE .. "priced|r", done = GREEN .. "bought|r", pricey = RED .. "skipped|r", none = GREY .. "none|r",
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
	buy = "The AH part of your plan's shopping list, and Crafting mats you added. The first click checks what they cost here now, for " ..
		"the amount you need, and keeps what's worth buying. Then each item: get the price, and buy it if it's within your max.",
	-- (three lines at most: the panel has no more. 2026-12-24, the play review's pictures: these two stopped mid-sentence)
	flip = "Listings under what they resell for after the AH's cut, best first; \"hold\" ones may take a while to sell. " ..
		"Get the live price, buy if it's still under the max, then post it from the Post tab.",
	snipe = "One click scans the whole AH for anything listed well under what it sells for. Auto-scan keeps looking. " ..
		"Click a deal to get its live price and buy it. Gear is for you to check. Your reserve is never spent.",
}

-- (too old to buy from: that alone. It was the end of the usual three lines, and cut there: 2026-12-24)
local function flipHelp()
	local f = ns.data and ns.data.plan and ns.data.plan.flips
	if not (f and f.at) then return GREY .. HELP.flip .. "|r" end
	local h = (time() - f.at) / 3600
	if not ns.FlipsFresh() then
		return string.format("|cffe06060This list is from the AH data at %s, %d h ago: too old to buy from (what things " ..
			"resell for moves within hours). /reload once the companion has run for a fresh one.|r", date("%H:%M", f.at), math.floor(h))
	end
	return string.format("%s%s AH data: %s.|r", GREY, HELP.flip, ns.Ago(f.at))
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
	local note = priceNote()
	if note then out[#out + 1] = GREY .. note .. "|r" end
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
				ns.Money(g.sell), GREEN, ns.Money(g.profit), GREY, ago(g.found) .. thinNote(g.item, true) .. cheapNote(g.cheap))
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
			or #heldPost.cash > 0 and "Your gold doesn't cover a deposit yet." or "Nothing in your bags is on the post list.") or tab == "buy" and
			"Nothing to buy on the AH for your plan." or tab == "flip" and "No flips in the last AH data (or none fit your gold)."
			or tab == "snipe" and "Nothing on the watch list fits your gold (after your reserve)."
			or "No auctions listed.") .. "|r"
	end
	return table.concat(out, "\n")
end

local function statusText(t)
	if not t then return tab == "flip" and flipHelp() or GREY .. HELP[tab] .. "|r" end
	local parts = {}
	if t.kind == "snipe" then
		-- what decides a deal: the cheapest listing the scan saw, what it sells for, the most a deal can cost
		parts[#parts + 1] = "listed at " .. ns.Money(t.listed)
		parts[#parts + 1] = "sells ~" .. ns.Money(t.sell)
		parts[#parts + 1] = "a deal is under " .. ns.Money(t.maxPay + 1)
		return WHITE .. name(t.item) .. "|r  " .. GREY .. table.concat(parts, " · ") .. "|r\n" .. GREY ..
			"Checking its live listings: is there room to resell above the cheap ones?|r"
	end
	-- (a version of gear priced apart: its min and market, the price it posts at: ns.VersionScale)
	local scale = t.kind == "post" and ns.VersionScale and ns.VersionScale(t.item, t.link) or nil
	local function sc(v) return scale and math.floor(v * scale + 0.5) or v end
	local floor = floorOf(t)
	if floor then parts[#parts + 1] = "min " .. ns.Money(floor) end
	local it = ns.data and ns.data.items and ns.data.items[t.item]
	if it and it.p then parts[#parts + 1] = (scale and "this version " or "market ") .. ns.Money(sc(it.p)) end
	if t.low then parts[#parts + 1] = "cheapest other " .. ns.Money(t.low) end
	if t.flip then parts[#parts + 1] = "resells ~" .. ns.Money(t.sell) end
	if t.step == "ready" and t.price then
		local dep = ns.Deposit(t.item, t.qty)
		parts[#parts + 1] = "deposit ~" .. ns.Money(dep)
	end
	local s = WHITE .. postName(t) .. "|r  " .. GREY .. table.concat(parts, " · ") .. "|r"
	if t.note then s = s .. "\n" .. GOLD .. t.note .. "|r" end
	-- (at every step up to the click that buys, not a note the next step clears)
	local thin = t.flip and not FINISHED[t.step] and ns.ThinPrice(t.item, false, t.spd)
	if thin then s = s .. "\n" .. RED .. thin:sub(1, 1):upper() .. thin:sub(2) .. " in your region, so it may sit or sell for less.|r" end
	if t.capNote then s = s .. "\n" .. GREY .. t.capNote .. "|r" end
	if t.kind == "post" and ns.Underwater and ns.Underwater(t.item) then
		local b, it = ns.Bought(t.item), ns.data.items[t.item]
		s = s .. "\n" .. RED .. string.format("Bought at %s, but it normally sells for ~%s: sell while the AH pays more than that.",
			ns.Money(b.unit), ns.Money(it.p)) .. "|r"
	end
	local ruleNote = t.kind == "post" and ns.PostRuleNote and ns.PostRuleNote(t.item, scale)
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
		local floor = floorOf(t)   -- (the one it posts by: the version's, and never under a vendor's price)
		sub = t.note or t.capNote or (floor and ("Min " .. ns.UI.Plain(ns.Money(floor))) or nil)
		-- (part of the stack: "Tin Ore x15" to post over "Kept for Blacksmithing: Tin Ore 15" read as the same fifteen.
		-- 2026-12-24, the play review)
		for p, list in pairs(t.item and heldPost.craft or {}) do
			for _, x in ipairs(list) do
				if x.item == t.item and (x.qty or 0) > 0 then
					sub = (sub and (sub .. " · ") or "") .. string.format("%d more stay for %s", x.qty, p)
				end
			end
		end
	elseif t.kind == "cancel" then
		value = t.low and money(t.low)
		sub = t.note or "Your auctions: check whether someone undercut them"
	elseif t.kind == "snipe" then
		value = money(t.listed)
		sub = t.note or ("Sells ~" .. ns.UI.Plain(ns.Money(t.sell)) .. " · a deal is under " .. ns.UI.Plain(ns.Money(t.maxPay + 1)))
	else
		value = t.total and money(t.total) or ((t.step == "check" or t.step == "seen") and ("|cff8d8b85about|r " .. money(math.floor(t.est + 0.5))))
			or (t.max and ("|cff8d8b85max|r " .. money(t.max)))
		sub = t.note or (t.reset and ("Then post at ~" .. ns.UI.Plain(ns.Money(t.post))))
			or (t.hold and ("Hold flip: sells ~" .. ns.UI.Plain(ns.Money(t.sell)) .. " over time; may sit a while"))
			or (t.flip and ("Resells ~" .. ns.UI.Plain(ns.Money(t.sell)))) or nil
		if not sub and t.mine and not FINISHED[t.step] then
			-- (what it's for when it isn't on the plan by name; or where to get it yourself)
			local hint = not t.into and ns.GatherHint and ns.GatherHint(t.item)
			sub = t.into and "To make " .. name(t.into) .. ", cheaper than buying it" or hint and "Or " .. hint or nil
			-- (more than the Gold page's crafts say: whose the rest is. 2026-12-24, the play review: x4 there, x24 here)
			if t.whose and #t.whose > 1 then sub = table.concat(t.whose, ", ") .. (sub and ". " .. sub or "") end
		end
		-- (how old the price behind a flip is: 2026-12-21)
		local f = not t.note and t.flip and not FINISHED[t.step] and ns.data and ns.data.plan and ns.data.plan.flips
		if f and f.at and sub then sub = sub .. " · price from " .. ns.Ago(f.at) end
		local thin = t.flip and not FINISHED[t.step] and ns.ThinPrice(t.item, false, t.spd)
		if thin and sub then sub = thin:sub(1, 1):upper() .. thin:sub(2) .. " · " .. sub end
	end
	local finished = FINISHED[t.step]
	local link = t.kind == "post" and t.link and ns.VariantKey and ns.VariantKey(t.link) and t.link or nil
	return { item = t.item, itemLink = link, title = (t.recipe and ns.CraftName(t) or postName(t)) .. (qty and (" x" .. qty) or ""), sub = sub, value = value, pill = pill,
		pillStyle = style, selected = (t == cur), dim = finished and t.step ~= "done" and t.step ~= "ok" and t.step ~= "browse", showItem = true,
		tip = t.tip or t.note and ns.UI.Plain(t.note) or nil }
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
	local priced = priceNote()
	if priced then items[#items + 1] = { text = priced, color = { 0.62, 0.62, 0.62 } } end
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
				ns.UI.Plain(ns.Money(g.price)), ns.UI.Plain(ns.Money(g.sell)), ago(g.found) .. thinNote(g.item, true) .. cheapNote(g.cheap)),
				value = "|cff5fbf5f+" .. ns.UI.Coin(g.profit, true) .. "|r", pill = "check", pillStyle = "warn", showItem = true,
				click = "Click: search the auction house for it.", onClick = function() ns.AHSearch(g.item) end }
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

local EMPTY = { post = "Nothing in your bags is on the post list.", buy = "Nothing to buy on the AH for your plan.",
	flip = "No flips left in the last AH data: you've checked them, or none fit your gold. New AH data comes in after you log out or /reload.",
	cancel = "No auctions listed." }

-- goods in your bags and no prices to post them by yet: a player without the companion before a scan here
local function pricesFirst()
	return tab == "post" and ns.HasCompanion ~= nil and not ns.HasCompanion() and #(ns.BagsForAH()) > 0
end

local NEEDS = {
	buy = "Buying for your plan needs the Goldfang companion (it works out what your crafts and climbs need).",
	flip = "Flips need the Goldfang companion: it finds them in the hourly AH data, against what things actually sell for.",
	snipe = "Snipe needs prices from the Goldfang companion: without them Goldfang can't tell a price error from a normal " ..
		"listing. Scan prices (button above) works on its own and keeps the tooltips and posting current.",
}

-- what the post list holds back: a dip held a day for the bounce ("Post anyway" ends the hold), and raid-week stock
local function heldRows(items)
	if #heldPost.cash > 0 then
		local bits = {}
		for i, x in ipairs(heldPost.cash) do if i <= 6 then bits[i] = name(x.item) .. " " .. x.qty end end
		if #heldPost.cash > 6 then bits[#bits + 1] = string.format("%d more", #heldPost.cash - 6) end
		items[#items + 1] = { header = "Waiting for gold", note = "each post costs a deposit" }
		items[#items + 1] = { text = table.concat(bits, " · "), tip = { "Waiting for gold", "Your gold doesn't cover the deposits for these yet. " ..
			"Sell what the Gold tab lists for a vendor, or collect your mail, and they're next." } }
	end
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
			tip = { "Kept for " .. p, ns.ClimbWords(p) .. " still needs these, so they're not posted. To post them anyway, turn " ..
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

-- over the Buy tab's list: the prices it goes by, and what checking them changed
local function checkRows(items)
	local list = lists.buy or {}
	if check.on or list.check then
		if check.on or #list > 0 then
			items[#items + 1] = { text = "An estimate, at " .. (ns.HasCompanion() and "the companion's" or "your last scan's or your region's") .. " prices. The button checks what these cost here now, then the " ..
				"list keeps what's worth buying." }
		end
		return
	end
	local n = check.changed and #check.changed or 0
	if n > 0 then items[#items + 1] = { header = "Changed by the prices you checked" } end
	for i = 1, math.min(n, 5) do items[#items + 1] = { text = check.changed[i], color = { 0.88, 0.63, 0.25 } } end
	if n > 5 then items[#items + 1] = { text = string.format("+ %d more", n - 5) } end
	if n > 0 and #list > 0 then items[#items + 1] = { header = "Buy" } end
end

local function ahItems()
	local cur = current()
	-- (and where to get it, by clicking: 2026-12-15, the addon-only review: the auction house is where a gold-minded
	-- player most wants it, and the tabs named it with nothing to click)
	if NEEDS[tab] and not (ns.HasCompanion and ns.HasCompanion()) and not (tab == "snipe" and ns.SnipeRegionPrices())
			and not (tab == "buy" and next(ns.ProfPlans(ns.PlayerName()) or {})) then   -- (your climbs' mats: CraftPlan.lua)
		local page = ns.NeedsCompanion and ns.NeedsCompanion(tab) or { { text = NEEDS[tab] } }   -- (its own page, 2026-12-15)
		local writs = {}
		if tab == "buy" and ns.WritBuyItems then ns.WritBuyItems(writs) end   -- (these need no companion: first)
		if #writs == 0 then
			-- (the one thing it does alone, when there's something in it: "Only with the companion" on the tab the Gold page's
			-- writs send you to. 2026-12-24, the play review)
			if tab == "buy" and ns.WritsThatPay and not (ns.IsBank and ns.IsBank(ns.PlayerName())) and ns.WritsThatPay().n > 0 then
				table.insert(page, 1, { title = "Craftsman's Writs work without it", icon = "Interface\\Icons\\INV_Misc_Note_01",
					sub = "Add the ones that pay to this tab from Details > Gold", click = "Click: Details > Gold",
					onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end })
			end
			return page
		end
		for _, x in ipairs(page) do writs[#writs + 1] = x end
		return writs
	end
	if tab == "snipe" then return snipeItems(cur) end
	if tab == "cancel" and not ownedLoaded then
		return { { text = "Click the button to load your auctions; then each one is checked against the cheapest other seller." } }
	end
	local items = {}
	if tab == "buy" then checkRows(items) end
	for _, t in ipairs(lists[tab] or {}) do
		local row = taskItem(t, cur)
		if t.unskip then
			row.click = "Click: put it back on the list."
			row.onClick = function() ns.SkipBuy(t.item, false); ns.AHRebuild() end
		elseif t.recipe then
			row.click = "Click: search the auction house for it."
			row.onClick = function() ns.AHSearch(t.item) end
		end
		items[#items + 1] = row
	end
	local held = tab == "post" and (#heldPost.dip + #heldPost.raid) or 0
	local offers = tab == "buy" and not check.on and ns.BuyOffers and ns.BuyOffers(ns.PlayerName()) or {}
	if #offers > 0 then
		items[#items + 1] = { header = #items == 0 and "What to buy for" or "Add to this list", note = "click one to list its mats" }
		for _, o in ipairs(offers) do
			items[#items + 1] = { title = o.title, sub = o.sub, value = ns.UI.Coin(o.cost, true), pill = "add", pillStyle = "info",
				icon = "Interface\\Icons\\INV_Misc_Bag_10", click = "Click: put these on the list. Nothing is bought until you click Buy.",
				onClick = function() o.add(); ns.AHRebuild() end }
		end
	end
	if #items == 0 then
		items[1] = { text = tab == "post" and held == 0 and #heldPost.cash > 0 and "Your gold doesn't cover a deposit yet: these are next once it does."
			or held > 0 and string.format("Nothing to post now: %d held for a better price, below.", held)
			or tab == "flip" and ns.otherHouse and ns.NoFlipsHere()
			-- ("you've checked them, or none fit your gold", to a level 60 with 288g: the list was six hours old. 2026-12-23)
			or tab == "flip" and not ns.FlipsFresh() and ns.data.plan and ns.data.plan.flips and ns.data.plan.flips.at and
				string.format("The flips are from AH data %s, too old to buy by: prices have moved since. New AH data comes in after you log out or /reload.", ago(ns.data.plan.flips.at))
			or tab == "flip" and lists.flip and lists.flip.small and string.format("%d flip%s left out: %s in under %s, less than the clicks are " ..
				"worth at your level.", lists.flip.small, lists.flip.small == 1 and "" or "s", lists.flip.small == 1 and "it brings" or "each brings",
				ns.UI.Plain(ns.MoneyAbout(clicksWorth())))
			-- ("Nothing in your bags to post yet" beside the Gold tab's "3 items, about 1g 62s", for a new player. 2026-12-24)
			or pricesFirst() and
				"What's in your bags needs prices first. Click Scan prices: Goldfang posts at your own auction house's prices."
			or EMPTY[tab] or "Nothing here." }
	end
	if held > 0 or (tab == "post" and (next(heldPost.craft or {}) or #heldPost.cash > 0)) then heldRows(items) end
	if tab == "buy" and ns.WritBuyItems then ns.WritBuyItems(items) end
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
	-- (a longer one whole on hover)
	local over = CreateFrame("Frame", nil, panel)
	over:SetAllPoints(status)
	over:SetScript("OnEnter", function(self)
		if not (GameTooltip and status.IsTruncated and status:IsTruncated()) then return end
		GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
		GameTooltip:AddLine(status:GetText(), 0.8, 0.8, 0.8, true)
		GameTooltip:Show()
	end)
	over:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)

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
ns.OnScanProgress = function()
	if not (panel and panel.scanBtn and ns.ScanLabel) then return end
	local running = ns.ScanRunning and ns.ScanRunning()
	panel.scanBtn:SetLabel(ns.ScanLabel())
	panel.scanBtn.label:SetTextColor(running and 0.37 or 1, running and 0.75 or 0.82, running and 0.37 or 0)
end

ns.RefreshAH = function()
	if not panel or not panel:IsShown() then return end
	-- flips worked in the Flip tab are done for this AH data (Today stops listing them)
	for _, x in ipairs(lists.flip or {}) do
		if FINISHED[x.step] and ns.MarkFlipChecked and not x.checked then x.checked = true; ns.MarkFlipChecked(x.item, x.max) end
	end
	local t = current()
	local stuck = stalled()
	auto.saidStuck = stuck
	panel.status:SetText(stuck and RED .. "The auction house has stopped answering, so no search works, not even in the game's own " ..
		"window. Log out to your character list and back in, then open it again.|r" or statusText(t))
	local label = not stuck and actionLabel(t) or nil
	local held = tab == "post" and (#heldPost.dip + #heldPost.raid) or 0
	panel.actionText = label or stuck and "The auction house isn't answering" or (held > 0 and "Nothing to post now: what's held is below")
		or (tab == "post" and #heldPost.cash > 0 and "Not enough gold to post yet")
		or (tab == "buy" and ns.BuyOffers and #ns.BuyOffers(ns.PlayerName()) > 0 and "Pick what to buy for, below")
		or pricesFirst() and "Click Scan prices first" or "Nothing left to do here"
	panel.action:SetText(panel.actionText)
	-- (a long name with what it sells for after it ran past the button: without that then, the row says it. 2026-12-24)
	local fs = panel.action.text
	if fs.IsTruncated and fs:IsTruncated() == true then
		panel.action:SetText((panel.actionText:gsub("( each), .*%)$", "%1)")))
	end
	panel.action:SetUsable(label ~= nil and not waiting() and not (tab == "buy" and check.on))
	panel.list:SetText(listText())
	panel.scroll:FitChild(419)
	panel.rows:Set(ahItems())
	if ns.OnScanProgress then ns.OnScanProgress() end
	panel.auto:SetShown(tab == "snipe")
	panel.auto:SetLabel(auto.on and "Stop auto-scan" or "Start auto-scan")
	panel.auto.label:SetTextColor(auto.on and 0.37 or 1, auto.on and 0.75 or 0.82, auto.on and 0.37 or 0)
	for which, b in pairs(panel.tabs) do b:SetActive(which == tab) end
end

-- the game's own auction window, searching for an item by name: for what Goldfang doesn't buy itself (gear, writs: one
-- auction at a time, yours to look at and buy). From a click only: a search a click. False when it couldn't
function ns.AHSearch(id)
	local f, text = AuctionHouseFrame, C_Item and C_Item.GetItemInfo and (C_Item.GetItemInfo(id))
	if not text then
		if ns.Print then ns.Print("The game is still loading that item's name. Click it again in a moment.") end
		return false
	end
	local bar = f and f.SearchBar
	-- (its category taken off and none of its filters used, 2026-12-22, from the window's own code: a search from its box
	-- keeps the category and the level and quality filters last picked, and a writ isn't among Weapons. The filters
	-- themselves are left as they were set)
	local ok = ns.AHIsOpen() and f and (not f.IsShown or f:IsShown()) and bar and bar.SetSearchText and f.SendBrowseQuery and f.SetDisplayMode and
		AuctionHouseFrameDisplayMode and pcall(function()
			local cats = f.GetCategoriesList and f:GetCategoriesList()
			if cats and cats.SetSelectedCategory then cats:SetSelectedCategory(nil) end
			f:SetDisplayMode(AuctionHouseFrameDisplayMode.Buy)
			bar:SetSearchText(text)
			f:SendBrowseQuery(text, 0, 0, {})
		end)
	if ok then auto.pauseUntil = math.max(auto.pauseUntil or 0, GetTime() + FOCUS_IDLE)   -- (auto-scan waits while you look)
	elseif ns.Print then ns.Print("Search the auction house for: " .. text) end
	return ok and true or false
end

function ns.ShowAH()
	if not panel then Build() end
	lists, busy = {}, nil
	if tab ~= "cancel" or ownedLoaded then lists[tab] = BUILD[tab]() end
	place()
	panel:Show()
	ns.RefreshAH()
end

-- the auctioneer's window opened, closed, and all it answers meanwhile (AH.lua)
function ns.AHOpened()
	ownedLoaded, auto.asked = false, nil
	if ns.db.settings.ahPanel ~= false then ns.ShowAH() end
end
ns.AHClosed = function()
	if not panel then return end
	stopCheck()
	busy, auto.on, snipeBought, noDeal, ended, check.changed = nil, false, 0, {}, {}, nil
	deals, gearFound, focus = {}, {}, nil
	panel:Hide()
end
ns.AHEvent = function(event, ...) return onEvent(event, ...) end

