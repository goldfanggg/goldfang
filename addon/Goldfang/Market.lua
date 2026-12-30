-- Goldfang live price check.
-- When an AH addon's post scan (or you) searches the AH for an item, the game fires a search-results event. We read
-- those results to note the cheapest listing from another seller and warn if it's under the item's floor
-- (the "post at least" price from the pipeline). We only listen: no searches, no posting, no clicks.
-- Field names match what the AH addons read on Forever.
local _, ns = ...

local RED, GREY, GREEN = "|cffe06060", "|cff9d9d9d", "|cff40c040"
local WARN_EVERY = 600   -- seconds between repeat warnings for the same item
local FRESH = 2 * 3600   -- live prices older than this aren't shown
local warned = {}

local secret = ns.Secret

local function mine(owners)
	for _, o in ipairs(owners or {}) do
		if o == "player" then return true end
	end
	return false
end

-- listed by your other characters alone: undercutting them, or canceling over them, costs you (2026-12-22)
function ns.AltsOnly(info) return info.containsAccountItem and (info.totalNumberOfOwners or 1) <= 1 end

local function lowestCommodity(itemID)
	local AH, low = C_AuctionHouse, nil
	for i = 1, math.min(AH.GetNumCommoditySearchResults(itemID) or 0, 20) do
		local info = AH.GetCommoditySearchResultInfo(itemID, i)
		local price = info and info.unitPrice
		if price and not secret(price) and (info.quantity or 0) > (info.numOwnerItems or 0)
			and not ns.AltsOnly(info) then
			low = math.min(low or price, price)
		end
	end
	return low
end

local function lowestItem(itemKey)
	local AH, low = C_AuctionHouse, nil
	for i = 1, math.min(AH.GetNumItemSearchResults(itemKey) or 0, 50) do
		local info = AH.GetItemSearchResultInfo(itemKey, i)
		local price = info and info.buyoutAmount
		-- (a stack's too: its buyout is per unit, as the default UI's Buy list shows it beside how many are available.
		-- Single items only, it was: 2026-12-14, the owner's Golden Rods, 54 at 27s 50c and more stacks under his own
		-- 34s 97c singles, "cheapest other 34s 97c": "why am I posting rods at this price if the floor is a lot lower?".
		-- Were it a stack's whole price, it'd read higher than the real one: never a post too low)
		if price and not secret(price) and not info.containsOwnerItem and not info.containsAccountItem and not mine(info.owners) then
			low = math.min(low or price, price)
		end
	end
	return low
end

-- cheapest listing by someone else in the current search results (the AH panel uses these too)
ns.LowestCommodity, ns.LowestItem = lowestCommodity, lowestItem

-- Cheapest listing by someone else, if we've seen one in the last FRESH seconds: price, age in seconds.
function ns.LivePrice(itemID)
	local price, at = ns.Live(itemID)
	if not price then return nil end
	local age = time() - (at or 0)
	if age > FRESH then return nil end
	return price, age
end

-- Lowest price worth posting at: the pipeline's floor, and never under what you paid for it on the AH or at a vendor
-- in the last BOUGHT_DAYS (grossed up for the cut and deposit), so a flip can't be sold at a loss.
local BOUGHT_DAYS = 14
-- What you paid is kept per ruleset, each with its own auction house: Normal's under the item's id (as every buy was
-- saved before), another's under "PvP:id" ("Normal:A:id" the other faction's: ns.HouseKey)
local function boughtKey(itemID)
	local rs = ns.HouseKey()
	if rs == "Normal" then return itemID end
	return rs .. ":" .. itemID
end
function ns.Bought(itemID)
	local all = ns.db and ns.db.bought
	if not all then return nil end
	local b = all[boughtKey(itemID)]
	if not b and ns.aside then
		local rs = ns.Ruleset() or "Normal"
		b = all[rs == "Normal" and itemID or rs .. ":" .. itemID]
		if b and (b.t or 0) >= (ns.db.ahSide.t or 0) then b = nil end
	end
	-- a buy from before rulesets were told apart (no rs) may be any character's: a floor for all until it's too old,
	-- also once there's a newer one (kept beside Normal's as `was`)
	local any = all[itemID]
	any = any and (not any.rs and any or any.was) or nil
	if any and any ~= b and time() - (any.t or 0) < BOUGHT_DAYS * 86400 and (not b or (any.unit or 0) > (b.unit or 0)) then
		return any
	end
	return b
end
-- What you paid for an item, on its tooltip (2026-12-27, the owner: "add the paid price and thin price warning too"): the
-- average a unit of your buys in the last BOUGHT_DAYS, and what one brings over that at price, after the AH's cut. Only
-- on this auction house's side (ns.Bought knows it; the log's rows over what it has are another's). { left, right } or nil
function ns.PaidLine(itemID, price)
	local b = ns.Bought(itemID)
	if not (b and b.unit and b.unit > 0) or time() - (b.t or 0) >= BOUGHT_DAYS * 86400 then return nil end
	local n, cost, since = 0, 0, time() - BOUGHT_DAYS * 86400
	for _, x in ipairs(ns.db.purchases or {}) do
		if x.i == itemID and (x.t or 0) >= since and (x.q or 0) > 0 and (x.u or 0) <= math.ceil(b.unit) then
			n, cost = n + x.q, cost + x.q * x.u
		end
	end
	local paid = n > 0 and cost / n or b.unit
	local right = ns.Money(math.floor(paid + 0.5)) .. " each"
	if price then
		local gain = math.floor(price * ns.AH_KEEP - paid + 0.5)
		right = right .. (gain >= 0 and "|cff40c040  (+" or "|cffe06060  (-") .. ns.Money(math.abs(gain)) ..
			(gain >= 0 and "|cff40c040" or "|cffe06060") .. " after the cut)|r"
	end
	return { "You paid", right }
end

-- A price few sales are behind (the same day): fewer than THIN_SOLD sold a day region-wide, THIN_SINGLE for gear and other
-- single items, which nearly all sell slower. That's 1 in 10 of the trade goods a flip or snipe can offer, half the
-- singles. (Not a price that swings in a week: four in five do, so it says nothing.) Words for a row, or nil
local THIN_SOLD, THIN_SINGLE = 20, 8
function ns.ThinPrice(itemID, single, sold)
	local pi = not sold and ns.PriceInfo and ns.PriceInfo(itemID)
	sold = tonumber(sold) or pi and pi.spd
	if not sold or sold >= (single and THIN_SINGLE or THIN_SOLD) then return nil end
	return string.format("thin price: only about %d sell%s a day", math.max(1, math.floor(sold + 0.5)), sold < 1.5 and "s" or "")
end

-- The min from what you paid (a recent AH or vendor buy): (unit + deposit) / 0.95, or nil.
function ns.CostFloor(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local b = ns.Bought(itemID)
	if b and b.unit and time() - (b.t or 0) < BOUGHT_DAYS * 86400 and not ns.Underwater(itemID) then
		return math.ceil((b.unit + ((it and it.dp) or 0)) / ns.AH_KEEP)
	end
end

-- Your posting rule for an item (Prices.lua's ns.postRules, evaluated by the pipeline from your AH addon's groups and
-- operations; 2026-11-15): {mn = min, nm = normal, mx = max, uc = undercut, g = group, op = operation}, or nil.
-- 2026-12-05 (memory): the group and operation are written once each in ns.postRuleNames, a row giving their number
-- (5 fields; 3 when it's no undercut and the first name, 2026-12-22); an older Prices.lua has them in every row (6)
function ns.PostRule(itemID)
	local r = ns.postRules and ns.postRules[itemID]
	if type(r) ~= "string" then return nil end
	local f, i = {}, 0
	for v in (r .. "\t"):gmatch("([^\t]*)\t") do i = i + 1; f[i] = v end
	if i == 3 then f[4], f[5], i = 0, 1, 5 end
	local g, op = f[5], f[6]
	local names = ns.postRuleNames
	if i == 5 and names then
		local n = names[tonumber(g)]
		g, op = n and n[1], n and n[2]
	end
	return { mn = tonumber(f[1]), nm = tonumber(f[2]), mx = tonumber(f[3]), uc = tonumber(f[4]), g = g, op = op }
end

function ns.Floor(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local fl = it and it.fl
	-- your rule's min raises the floor (not when you bought it above what it now sells for: see ns.Underwater)
	local rule = ns.PostRule(itemID)
	if rule and rule.mn and not ns.Underwater(itemID) then fl = math.max(fl or 0, rule.mn) end
	local b = ns.Bought(itemID)
	if b and b.unit and time() - (b.t or 0) < BOUGHT_DAYS * 86400 and not ns.Underwater(itemID) then
		fl = math.max(fl or 0, math.ceil((b.unit + ((it and it.dp) or 0)) / ns.AH_KEEP))
	end
	return fl
end

-- Bought for more than it sells for (over UNDERWATER x the price, which never exceeds 1.5x the region sale price). A
-- real deal is bought at most ~83% of the sale price ((x 0.95) / 1.15), so this only catches a buy Goldfang
-- misjudged (a market reset; the old listing-average prices, e.g. Small Radiant Shards at 1g that sell for ~85s) or
-- one whose market has since fallen 25%+. Holding out for what you paid would wait for a price that isn't coming,
-- so the cost floor is dropped and it posts at what the AH pays.
local UNDERWATER = 1.1
function ns.Underwater(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local b = ns.Bought(itemID)
	return (b and b.unit and it and it.p and b.unit > UNDERWATER * it.p) and true or false
end

-- Remember what you paid per unit (the AH panel's buys, vendor flips) for ns.Floor.
-- source: plan | flip | snipe | reset | vendor. Every purchase is also logged (db.purchases) so the pipeline can tell
-- whether flips and snipes paid (opportunities.flip_results).
-- bought to sell again (Goldfang's flips, hold flips, snipes, resets and vendor flips); "plan" (crafting mats), "ah"
-- (another AH window) and "merchant" (the default merchant window) are not (2026-11-15 review)
local RESALE = { flip = true, hold = true, snipe = true, reset = true, vendor = true }
function ns.IsResaleBuy(source) return RESALE[source] == true end

function ns.RecordBought(itemID, unit, qty, source, expect)
	if not (ns.db and itemID and unit) then return end
	if qty and qty > 0 then
		ns.db.purchases = ns.db.purchases or {}
		table.insert(ns.db.purchases, { t = time(), c = ns.CharKey(), i = itemID, q = qty, u = math.floor(unit + 0.5), s = source or "plan",
			e = type(expect) == "number" and math.floor(expect + 0.5) or nil })
	end
	ns.db.bought = ns.db.bought or {}
	local key = boughtKey(itemID)
	local old = ns.db.bought[key]
	local was = old and (not old.rs and { unit = old.unit, t = old.t } or old.was) or nil   -- (ns.Bought)
	-- keep the higher cost while both are recent: a cheaper second buy doesn't make the first one cheaper
	if old and time() - (old.t or 0) < BOUGHT_DAYS * 86400 and old.unit > unit then unit = old.unit end
	ns.db.bought[key] = { unit = unit, t = time(), rs = 1, was = was }
end

-- at login: buys past BOUGHT_DAYS set no floor, and a dip first seen weeks ago is over
local DIP_KEEP = 14 * 86400
function ns.PruneMarket(db, now)
	for k, b in pairs(db.bought or {}) do
		if type(b) ~= "table" or now - (b.t or 0) >= BOUGHT_DAYS * 86400 then db.bought[k] = nil end
	end
	for k, t in pairs(db.dips or {}) do
		-- (not while it still falls: its day's hold would start over)
		if type(t) ~= "number" or (now - t >= DIP_KEEP and not ns.Falling(k)) then db.dips[k] = nil end
	end
end

-- ---------------------------------------------------------------- does it sell?

local MIN_TRIES = 3      -- your own auctions before your sell rate replaces the region's

-- What a vendor pays for one, in copper (the game's own number, else the pipeline's), or nil.
function ns.VendorPrice(itemID)
	local get = C_Item and C_Item.GetItemInfo
	if get then
		local v = select(11, get(itemID))
		if type(v) == "number" and not secret(v) and v > 0 then return v end
	end
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	return it and it.v
end

-- How your auctions of an item ended: tries, sold, expired. The pipeline's counts plus anything Goldfang saw
-- in your mailbox since it ran (Outcomes.lua). Counts auctions, not units.
-- (your outcomes since the companion's data, counted by item once per change of the list: every outcome was looked
-- through for each item, each item of the gold plan, and the Next box worked the plan out after each loot. 2026-12-08,
-- the owner's Details > Speed, "Guide box" 147 ms in Stonetalon)
local byItemKey, byItem = nil, {}
local function outcomesByItem()
	local list = ns.db and ns.db.outcomes or {}
	local since = ns.ReadUntil()
	local key = tostring(list) .. "|" .. #list .. "|" .. tostring(list[1]) .. "|" .. tostring(list[#list]) .. "|" .. since
	if key == byItemKey then return byItem end
	byItem = {}
	for _, o in ipairs(list) do
		if type(o) == "table" and o.i and (o.t or 0) > since then
			local c = byItem[o.i]
			if not c then c = { 0, 0, 0 }; byItem[o.i] = c end
			c[1] = c[1] + 1
			if o.r == "sold" then c[2] = c[2] + 1 elseif o.r == "expired" then c[3] = c[3] + 1 end
		end
	end
	byItemKey = key
	return byItem
end
function ns.SellStats(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local tries, sold, expired = (it and it.tr) or 0, (it and it.ok) or 0, (it and it.ex) or 0
	local c = outcomesByItem()[itemID]
	if c then tries, sold, expired = tries + c[1], sold + c[2], expired + c[3] end
	return tries, sold, expired
end

-- Share of auctions that sell: yours once you've had MIN_TRIES, else the region's (the companion's price data), else nil. Second value
-- says which ("yours" / "region").
function ns.SellRate(itemID)
	local tries, sold = ns.SellStats(itemID)
	if tries >= MIN_TRIES then return sold / tries, "yours" end
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	if it and it.sr then return it.sr, "region" end
	return nil
end

-- What posting one at `price` nets you on average: the price after the 5% cut, minus the deposits you expect to
-- lose to expiries before it sells (each try sells with the sell rate; at most 10 tries).
function ns.AHNet(itemID, price, rate)
	if not price then return nil end
	rate = rate or ns.SellRate(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local dep = (it and it.dp) or 0
	local lost = rate and dep * math.min(10, (1 - math.min(rate, 1)) / math.max(rate, 0.1)) or 0
	return price * ns.AH_KEEP - lost
end

-- true: a vendor is the better buyer of `qty` of it. An auction takes POST_SECS of yours, so what it brings over the
-- vendor has to be worth them at your level (ns.MinuteWorth). One rule for the Gold page, the bags, the bank and the
-- vendor panel: each had its own, and a level 60 was told to post three Star Rubies for 6s 60c more on one page and not on
-- the next. 2026-12-23, the advice review
local POST_SECS = 15   -- (picking it, the price, the click, and the gold out of the mailbox later)
function ns.VendorIsBest(itemID, price, qty, rate)
	local vendor = ns.VendorPrice(itemID) or 0
	if vendor <= 0 then return false end
	local net = ns.AHNet(itemID, price, rate)
	return not net or (net - vendor) * (qty or 1) <= (ns.MinuteWorth and ns.MinuteWorth() or 0) * POST_SECS / 60, net
end

-- "vendor": your own auctions of it mostly come back and a vendor pays more than the AH nets you on average.
-- "slow": under half of your auctions of it sell. nil: fine, or not enough of your own auctions to tell.
-- Also returns your sell rate, the AH net per unit and the vendor price.
function ns.PostVerdict(itemID)
	local tries, sold = ns.SellStats(itemID)
	if tries < MIN_TRIES then return nil end
	local rate = sold / tries
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local vendor = ns.VendorPrice(itemID) or 0
	local net = it and it.p and ns.AHNet(itemID, it.p, rate)
	if vendor > 0 and (not net or vendor >= net) then return "vendor", rate, net, vendor end
	if rate < 0.5 then return "slow", rate, net, vendor end
	return nil, rate, net, vendor
end

-- "post / hold" for an item: true if fine to post, false if the AH is under the floor, nil if unknown.
-- Not seen on the AH just now: by the last price, and only when it's under what you paid or your own rule's min (the page
-- said to post what the AH panel then held; 2026-12-23, the advice review)
function ns.PostOK(itemID)
	local floor, live = ns.Floor(itemID), ns.LivePrice(itemID)
	if not floor then return nil end
	if live then return live >= floor end
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	if it and it.p and floor > (it.fl or 0) and it.p < floor then return false end
	return nil
end

-- Which of your posting rules prices this item, as a note for the AH panel: "group (rule): min · normal · max".
function ns.PostRuleNote(itemID, scale)
	local r = ns.PostRule and ns.PostRule(itemID)
	if not r then return nil end
	-- (scale: a version of gear priced apart, its prices against the item's; the rule's for this version, said so)
	local m = function(v) return v and ns.Money(scale and math.floor(v * scale + 0.5) or v) or "-" end
	return string.format("|cff9d9d9d%s (%s): min %s · normal %s · max %s%s|r", r.g or "?", r.op or "?", m(r.mn), m(r.nm), m(r.mx),
		scale and string.format(" (x%.1f for this version)", scale) or "")
end

function ns.RecordLive(itemID, price)
	if not itemID or not price or not ns.db then return end
	ns.SetLive(itemID, price, time())
	local floor = ns.Floor(itemID)
	-- (not while Snipe auto-scan or the price scan pages the AH: a scan isn't you about to post)
	local scanning = (ns.SnipeAutoOn and ns.SnipeAutoOn()) or (ns.ScanRunning and ns.ScanRunning())
	if floor and price < floor and not scanning and (C_Item.GetItemCount(itemID, false, false, false, false) or 0) > 0
		and (warned[itemID] or 0) + WARN_EVERY <= time() then
		warned[itemID] = time()
		local name = ns.ItemName(itemID)
		ns.Print(string.format("%sHold %s:|r cheapest on the AH is %s, under your %s floor. Keep it for now "
			.. "(the Goldfang AH panel holds it).", RED, name, ns.Money(price), ns.Money(floor)))
	end
	if ns.OnBagsChangedUI then ns.OnBagsChangedUI() end
end

-- Short tag for the plan window: "min 1s 90c" plus what the AH showed, if we've seen it.
-- "down 18% in 2 days" when the AH price has moved 5%+ over the pipeline's window (hourly snapshots); nil otherwise.
function ns.TrendText(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	if not (it and it.td) then return nil end
	local span = (it.tdh or 0) >= 36 and string.format("%d days", math.floor((it.tdh + 12) / 24)) or string.format("%d h", it.tdh or 0)
	return string.format("%s %d%% in %s", it.td < 0 and "down" or "up", math.floor(math.abs(it.td) * 100 + 0.5), span)
end

-- down 10%+ in the last 2 days (Data.lua dip, opportunities.dips; dp is the deposit). Since 2026-11-15 (the advice scorecard) that reads as
-- a dip that tends to bounce: after such a drop the next day's price was up a median 3.7% (49% rose 5%+, vs 31%).
function ns.Falling(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	return (it and it.dip and it.dip <= -0.10) and true or false
end
ns.Dipped = ns.Falling

-- up 10%+ in the last 2 days (Data.lua rise, opportunities.rises). Rises have mostly fallen back (2026-11-15, the
-- advice scorecard: +20%+ moves were down a median 30% the next day), so: post now, don't buy or hold.
function ns.Risen(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	return (it and it.rise and it.rise >= 0.10) and true or false
end

-- hold a dipped item off the AH for a day, for the bounce; after DIP_HOLD it posts anyway (a real slide doesn't wait forever)
local DIP_HOLD = 24 * 3600
function ns.DipHold(itemID)
	if not ns.db then return false end
	ns.db.dips = ns.db.dips or {}
	if not ns.Falling(itemID) then
		ns.db.dips[itemID] = nil
		return false
	end
	local first = ns.db.dips[itemID]
	if not first then
		first = time()
		ns.db.dips[itemID] = first
	end
	return time() - first < DIP_HOLD
end
-- what to do with a dipped item, for its tooltip, as the plan and the Post tab have it: its day's hold over, or what you
-- have of it too little to wait for, it's posted. (2026-12-23, the advice review: "hold a day" on the Liferoot the Gold
-- page said to post)
function ns.DipWords(itemID)
	local first = ns.db and ns.db.dips and ns.db.dips[itemID]
	if first and time() - first >= DIP_HOLD then return "held a day already: post it" end
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local n = C_Item.GetItemCount(itemID, true, false, true, true) or 0
	if n > 0 and it and it.p and n * it.p < ns.DIP_HOLD_VALUE then return "dipped, but what you have is too little to wait for: post it" end
	return "dipped, tends to bounce: hold a day"
end
-- ...and whether what you have of it waits today
function ns.DipWaits(itemID)
	return ns.DipHold(itemID) and ns.DipWords(itemID):find("hold a day", 1, true) ~= nil
end
-- how long a dipped item's hold has left (seconds), nil when it isn't held
function ns.DipHoldLeft(itemID)
	local first = ns.db and ns.db.dips and ns.db.dips[itemID]
	if not first or not ns.DipHold(itemID) then return nil end
	return math.max(0, DIP_HOLD - (time() - first))
end
-- "Post anyway" (the AH panel's Post tab): the hold over now
function ns.DipRelease(itemID)
	if not ns.db then return end
	ns.db.dips = ns.db.dips or {}
	ns.db.dips[itemID] = time() - DIP_HOLD
end

function ns.FloorTag(itemID)
	local floor = ns.Floor(itemID)
	if not floor then return "" end
	local live = ns.LivePrice(itemID)
	if not live then return GREY .. "min " .. ns.Money(floor) .. "|r" end
	if live >= floor then
		return GREY .. "min " .. ns.Money(floor) .. ", AH " .. ns.Money(live) .. "|r " .. GREEN .. "ok|r"
	end
	return RED .. "HOLD|r " .. GREY .. "(AH " .. ns.Money(live) .. " < min " .. ns.Money(floor) .. ")|r"
end

-- Deposit for posting qty of an item, in copper, and whether it came from the game.
-- At the auctioneer we ask the game for commodities (C_AuctionHouse.CalculateCommodityDeposit, which
-- works on Forever) using your posting rules' duration; otherwise, or for non-commodities, the pipeline's estimate.
local ahOpen = false
function ns.Deposit(itemID, qty)
	if qty <= 0 then return 0, false end
	local AH = C_AuctionHouse
	if ahOpen and AH and AH.CalculateCommodityDeposit then
		local dep = ns.data and ns.data.plan and ns.data.plan.deposit
		local ok, v = pcall(AH.CalculateCommodityDeposit, itemID, (dep and dep.duration) or 2, qty)
		if ok and type(v) == "number" and not secret(v) then return v, true end
	end
	-- not at the AH: the pipeline's estimate per unit, and the minimum deposit per auction it measured from your posts
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local dep = ns.data and ns.data.plan and ns.data.plan.deposit
	local est = math.ceil(qty * ((it and it.dp) or 0))
	if est > 0 and dep and dep.min then est = math.max(est, dep.min) end
	return est, false
end

local f = CreateFrame("Frame")
if C_AuctionHouse and C_AuctionHouse.GetCommoditySearchResultInfo then
	pcall(f.RegisterEvent, f, "COMMODITY_SEARCH_RESULTS_UPDATED")
	pcall(f.RegisterEvent, f, "ITEM_SEARCH_RESULTS_UPDATED")
end
pcall(f.RegisterEvent, f, "PLAYER_INTERACTION_MANAGER_FRAME_SHOW")
pcall(f.RegisterEvent, f, "PLAYER_INTERACTION_MANAGER_FRAME_HIDE")
pcall(f.RegisterEvent, f, "PLAYER_MONEY")   -- deposits and sales change what you can post next
f:SetScript("OnEvent", function(_, event, arg)
	if event == "PLAYER_MONEY" then
		if ns.OnBagsChangedUI then ns.OnBagsChangedUI() end
		return
	end
	if arg == nil or secret(arg) then return end
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" or event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		if Enum and Enum.PlayerInteractionType and arg == Enum.PlayerInteractionType.Auctioneer then
			ahOpen = (event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW")
			if ns.OnBagsChangedUI then ns.OnBagsChangedUI() end
		end
	elseif event == "COMMODITY_SEARCH_RESULTS_UPDATED" then
		ns.RecordLive(arg, lowestCommodity(arg))
	elseif type(arg) == "table" and arg.itemID then
		ns.RecordLive(arg.itemID, lowestItem(arg))
	end
end)
