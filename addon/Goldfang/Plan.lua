-- Goldfang "today's plan" window: a budgeted craft plan for the character you're logged in as,
-- a shopping list that fits your gold, mats to mail from alts, and flags from the pipeline.
-- Informational only: you do every craft, purchase, mail and post yourself.
local _, ns = ...
ns.P = ns.P or {}   -- locals the view files share (see Today.lua and the others)
local P = ns.P

local function num(v, d) return type(v) == "number" and v or d end
local GOLD, GREY, GREEN, RED, WHITE = "|cffd4af37", "|cff9d9d9d", "|cff40c040", "|cffe06060", "|cffffffff"
local DEFAULT_RESERVE = 1000   -- 10s kept back for repairs, deposits and vendor bits
local MIN_BUY_ROI = 0.2        -- buy mats only for crafts that return at least 20% on the gold spent

local function have(itemID)
	return C_Item.GetItemCount(itemID, true, false, true, true) or 0   -- bags + bank + reagent/warband bank
end

local function name(itemID)
	return ns.ItemName(itemID)
end

local function knows(craft, me)
	return (", " .. (craft.who or "") .. ","):find(", " .. me .. ",", 1, true) ~= nil
end

-- known by a character on your ruleset (2026-11-27, ns.Ruleset: another ruleset's characters can't craft for you)
local function knownHere(craft)
	for who in (craft.who or ""):gmatch("[^,]+") do
		if ns.SameRuleset(strtrim and strtrim(who) or who:match("^%s*(.-)%s*$")) then return true end
	end
	return false
end

function ns.Reserve()
	return (ns.db and ns.db.settings.reserve) or DEFAULT_RESERVE
end

-- the gold plan's crafting mats on the AH panel's Buy tab: only once you've added them (Today's "Buy on the AH" step),
-- per character (2026-12-14, the owner: "this buy tab needs to show what I added to the buy list, for example I am only
-- doing blacksmithing right now, but it's showing me mats for other professions I've not even opened yet")
function ns.PlanBuyOn()
	local me = ns.PlayerName and ns.PlayerName()
	local t = ns.db and ns.db.settings.planBuy
	return t ~= nil and me ~= nil and t[me] == true
end
function ns.SetPlanBuy(on)
	local me = ns.PlayerName and ns.PlayerName()
	if not (ns.db and me) then return end
	ns.db.settings.planBuy = ns.db.settings.planBuy or {}
	ns.db.settings.planBuy[me] = on and true or nil
	if ns.AHInvalidate then ns.AHInvalidate("buy") end
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- a mat the Buy tab skipped as over your max (AH.lua): { u = cheapest each, m = your max, t } for PRICEY_FOR, or until a
-- scan of your own sees it at your max or under (2026-12-14, the owner: Coarse Stone at 1s 78c, max 1s 33c, "it's on
-- the buy but says not to buy it, so now what?"): the crafting checklist marks the steps that wait on it
local PRICEY_FOR = 6 * 3600
function ns.NotePricey(item, unit, max)
	if not (ns.db and item) then return end
	ns.db.pricey = ns.db.pricey or {}
	ns.db.pricey[item] = unit and { u = unit, m = max, t = time() } or nil
end
function ns.Pricey(item)
	local p = ns.db and ns.db.pricey and ns.db.pricey[item]
	if not p then return nil end
	local live, at = ns.Live and ns.Live(item)
	if time() - (p.t or 0) > PRICEY_FOR or (live and at and at > (p.t or 0) and live <= (p.m or 0)) then
		ns.db.pricey[item] = nil
		return nil
	end
	return p
end

-- the share of your gold a crafting climb may spend at a time while you save for your next mount (Mount money on,
-- short, under the mount's level; not on a bank character), else nil (2026-12-14, the owner: 9g 19s of mats planned
-- out of his 10g while saving for riding at 40). Settings > Money and AH; 1 = no limit
local CRAFT_SHARE = 1 / 3
function ns.CraftShare() return (ns.db and ns.db.settings.craftShare) or CRAFT_SHARE end
function ns.CraftShareNow()
	local share = ns.CraftShare()
	if share >= 1 or not (ns.MountMoney and ns.MountMoney()) then return nil end
	local me = ns.PlayerName and ns.PlayerName()
	if ns.IsBank and me and ns.IsBank(me) then return nil end
	local m = ns.MountProgress and ns.MountProgress()
	local level = UnitLevel and UnitLevel("player") or 1
	if not (m and (m.short or 0) > 0 and level < m.level) then return nil end
	return share
end

-- Budget planner (pure apart from the injected counts, so it is testable).
--   money: copper the character has; me: character name; haveFn(item) -> count you hold
-- Order: crafts you can make from your own mats first (no gold), then mats your alts hold (mail them),
-- then buy what's missing while the budget lasts, in the pipeline's profit x volume order.
local SKIP_FOR = 24 * 3600

-- Steps you skipped (right-click in the window), by key: hidden until the step changes (its key carries what it
-- names) or SKIP_FOR passes.
function ns.IsSkipped(key)
	local sk = ns.db and ns.db.settings and ns.db.settings.skipped
	local at = key and sk and sk[key]
	if at and time() - at < SKIP_FOR then return true end
	if at then sk[key] = nil end
	return false
end

function ns.SkipStep(key)   -- a step's key, or a list of them (the steps inside "Small stuff")
	if not (ns.db and key) then return end
	ns.db.settings.skipped = ns.db.settings.skipped or {}
	for _, k in ipairs(type(key) == "table" and key or { key }) do ns.db.settings.skipped[k] = time() end
	if ns.RefreshPlan then ns.RefreshPlan() end
end

function ns.UnskipSteps()
	if ns.db then ns.db.settings.skipped = {} end
	if ns.RefreshPlan then ns.RefreshPlan() end
end

ns.MinMailValue = 2000   -- mats from alts worth under 20s in all aren't worth logging on to mail them

function ns.BuildPlan(money, me, haveFn, noAlts)
	local d = ns.data
	local plan = { budget = math.max(0, money - ns.Reserve()), crafts = {}, others = {}, buy = {}, mail = {}, spent = 0 }
	if not d or not d.plan then return plan end
	local own, alt = {}, {}
	local altHolders = (d.plan.alts or {})
	local function ownLeft(item)
		if own[item] == nil then own[item] = haveFn(item) end
		return own[item]
	end
	local function altLeft(item)
		if noAlts then return 0 end
		if alt[item] == nil then
			local n = 0
			for char, q in pairs(altHolders[item] or {}) do
				if char ~= me and ns.SameRuleset(char) then n = n + q end   -- (2026-11-27: your ruleset's, ns.Ruleset)
			end
			alt[item] = n
		end
		return alt[item]
	end
	local buyQty, mailQty = {}, {}
	local mine = {}
	for _, c in ipairs(d.plan.crafts or {}) do
		if knows(c, me) then
			mine[#mine + 1] = { c = c, n = 0, fromOwn = 0, bought = 0 }
		elseif knownHere(c) then
			plan.others[#plan.others + 1] = c
		end
	end

	-- one more craft of `entry` using sources allowed by `mode` ("own", "alt", "buy"); returns true if done
	local function tryOne(entry, mode)
		local c, cost, take = entry.c, 0, {}
		for _, r in ipairs(c.reagents or {}) do
			local need = r.qty
			local fromOwn = math.min(need, ownLeft(r.item)); need = need - fromOwn
			local fromAlt = 0
			if need > 0 and (mode == "alt" or mode == "buy") and not r.vendor then
				fromAlt = math.min(need, altLeft(r.item)); need = need - fromAlt
			end
			if need > 0 then
				if mode ~= "buy" or not r.price then return false end
				cost = cost + need * r.price
			end
			take[#take + 1] = { r = r, own = fromOwn, alt = fromAlt, buy = need }
		end
		if plan.spent + cost > plan.budget then return false end
		for _, t in ipairs(take) do
			own[t.r.item] = own[t.r.item] - t.own
			alt[t.r.item] = (alt[t.r.item] or 0) - t.alt
			if t.alt > 0 then mailQty[t.r.item] = (mailQty[t.r.item] or 0) + t.alt end
			if t.buy > 0 then buyQty[t.r.item] = (buyQty[t.r.item] or 0) + t.buy end
		end
		plan.spent = plan.spent + cost
		entry.n = entry.n + 1
		if mode == "own" then entry.fromOwn = entry.fromOwn + 1 elseif cost > 0 then entry.bought = entry.bought + 1 end
		return true
	end
	-- per-craft cost of buying everything: for the buy order and the "not in budget" hint
	for _, e in ipairs(mine) do
		local full = 0
		for _, r in ipairs(e.c.reagents or {}) do full = full + r.qty * (r.price or 0) end
		e.fullCost = full
		plan.crafts[#plan.crafts + 1] = e
	end
	-- free sources keep the pipeline's profit x volume order; buying goes by profit per gold spent,
	-- so a small budget is not sunk into one expensive craft
	local byROI = {}
	for i, e in ipairs(mine) do byROI[i] = e end
	table.sort(byROI, function(a, b)
		return (a.c.profit or 0) / math.max(a.fullCost, 1) > (b.c.profit or 0) / math.max(b.fullCost, 1)
	end)
	-- How many to make. `suggest` is a sensible amount to have on the market, so what you already hold or
	-- have listed counts toward it; and nothing is crafted while the AH sits under its break-even floor.
	for _, e in ipairs(mine) do
		local item = e.c.item
		local held = haveFn(item) + (ns.Listed and ns.Listed(item) or 0)
		e.target = math.max(0, (e.c.suggest or 1) - held)
		if ns.PostOK and ns.PostOK(item) == false then
			e.target, e.skip = 0, "AH price is under break-even right now"
		elseif e.target == 0 then
			e.skip = string.format("you already have %d to sell", held)
		end
	end
	for _, mode in ipairs({ "own", "alt", "buy" }) do
		for _, e in ipairs(mode == "buy" and byROI or mine) do
			local worthBuying = (e.c.profit or 0) >= MIN_BUY_ROI * math.max(e.fullCost, 1)
			if mode ~= "buy" or worthBuying then
				while e.n < e.target and tryOne(e, mode) do end
			elseif e.n == 0 and not e.skip then
				e.skip = string.format("only %d%% return on %s of mats; worth it only with mats you already have",
					math.floor(100 * (e.c.profit or 0) / math.max(e.fullCost, 1)), ns.Money(e.fullCost))
			end
		end
	end
	plan.left = function(item) return ownLeft(item) end   -- your stock left after the crafts above
	local priceOf = {}
	for _, e in ipairs(mine) do
		for _, r in ipairs(e.c.reagents or {}) do priceOf[r.item] = r end
	end
	for item, q in pairs(buyQty) do
		local r = priceOf[item]
		plan.buy[#plan.buy + 1] = { item = item, qty = q, price = r.price, vendor = r.vendor }
	end
	table.sort(plan.buy, function(a, b) return a.qty * (a.price or 0) > b.qty * (b.price or 0) end)
	for item, q in pairs(mailQty) do
		local holders = {}
		for char, n in pairs(altHolders[item] or {}) do
			if char ~= me and n > 0 and ns.SameRuleset(char) then holders[#holders + 1] = char end
		end
		table.sort(holders)
		plan.mail[#plan.mail + 1] = { item = item, qty = q, from = table.concat(holders, ", ") }
	end
	table.sort(plan.mail, function(a, b) return a.qty > b.qty end)
	-- a mail run is a log-in on another character and a trip to the mailbox: only worth it for mats worth something
	if #plan.mail > 0 and not noAlts then
		local value = 0
		for _, m in ipairs(plan.mail) do
			local it = d.items and d.items[m.item]
			value = value + m.qty * ((priceOf[m.item] and priceOf[m.item].price) or (it and it.p) or 0)
		end
		if value < (ns.MinMailValue or 0) then return ns.BuildPlan(money, me, haveFn, true) end
	end
	return plan
end

function ns.MaxPricePct()
	return (ns.db and ns.db.settings.maxPricePct) or 120
end

-- One setter for the Buy tab's max price, from Settings and /gf maxprice (2026-11-22, the owner: "these should be the
-- same setting": Settings took 100-300, /gf maxprice 50-500). Under 100 buys only below the plan's price; 300 caps
-- what a mistyped number can overpay. Returns the value set, or nil and the range when it's out of it.
ns.MAX_PRICE_RANGE = { 50, 300 }
function ns.SetMaxPricePct(v)
	v = tonumber(v and tostring(v):gsub("%%", "") or nil)
	local lo, hi = ns.MAX_PRICE_RANGE[1], ns.MAX_PRICE_RANGE[2]
	if not v or v < lo or v > hi then return nil, string.format("%d-%d", lo, hi) end
	ns.db.settings.maxPricePct = math.floor(v)
	if ns.RefreshPlan then ns.RefreshPlan() end
	return ns.db.settings.maxPricePct
end


-- "Heavy Stone x1 (have 0; AH ~4s 32c, or gather: Mining (your miner))"
-- leftFn (optional): stock left after the planned crafts, so "have 8, all used above" is honest
function ns.MatSources(craft, haveFn, leftFn)
	local parts = {}
	for _, r in ipairs(craft.reagents or {}) do
		local src = {}
		if r.vendor then
			src[#src + 1] = "vendor ~" .. ns.Money(r.price)
		else
			if r.price then src[#src + 1] = "AH ~" .. ns.Money(r.price) end
			if r.node then
				local g = ns.data.plan.gathering and ns.data.plan.gathering[ns.PlayerName()]
				local rank = g and g.Mining and g.Mining.rank
				if rank and rank < r.nodeSkill then
					src[#src + 1] = string.format("mine %s at Mining %d (you: %d)", r.node, r.nodeSkill, rank)
				else
					src[#src + 1] = "mine " .. r.node
				end
			elseif r.gather then
				src[#src + 1] = "gather: " .. r.gather
			end
			if r.make then src[#src + 1] = "make: " .. r.make end
		end
		local h = haveFn(r.item)
		local left = leftFn and leftFn(r.item) or h
		local haveText = (left < h) and string.format("have %d, %s", h, left == 0 and "all used above" or (left .. " left after above"))
			or string.format("have %d", h)
		parts[#parts + 1] = string.format("%s x%d (%s; %s)", name(r.item), r.qty, haveText, table.concat(src, ", or "))
	end
	return table.concat(parts, " + ")
end

-- Valuable tradable things in your bags that the plan doesn't need: sell them (post them at the AH).
function ns.SellFromBags(plan)
	local d, out = ns.data, {}
	-- bag slots only, unbound only: GetItemCount would include what you're wearing, and bound items can't be posted
	local tradable = ns.TradableBagCounts and ns.TradableBagCounts() or {}
	local reserved = ns.CraftKeep and ns.CraftKeep(ns.PlayerName()) or {}   -- (your climbs' mats: Crafting.lua)
	-- (what's in your bags, each looked up: every priced item was unpacked and looked through, ~15,000, twice a guide
	-- pass; 2026-12-04, the owner: "trim and optimize")
	local items = d and d.items or {}
	-- an item the companion's data doesn't have (loot since its last run: 2026-12-13, the owner, a recipe looted that
	-- hour "why aren't these on my post tab?"): the bags' own call on it (ns.BagsForAH: sells every day on the price
	-- file, clearly over a vendor's price, nothing of yours needs it), its price before the AH's cut as the plan's are
	local fromBags = {}
	if ns.BagsForAH then
		for _, x in ipairs((ns.BagsForAH())) do
			if not items[x.item] and x.qty > 0 then fromBags[x.item] = x.value / x.qty / (ns.AH_KEEP or 1) end
		end
	end
	for item, bags in pairs(tradable) do
		local it = items[item]
		local p = it and not it.ns and it.p or (not it and fromBags[item])
		local spare = math.min(bags, plan.left and plan.left(item) or bags)
		if reserved[item] then spare = math.min(spare, math.max(0, have(item) - reserved[item])) end   -- your crafting needs it
		if p and spare > 0 and spare * p >= 50 and not (ns.QuestNeedsItem and ns.QuestNeedsItem(item)) then
			out[#out + 1] = { item = item, qty = spare, value = spare * p }
		end
	end
	table.sort(out, function(a, b) return a.value > b.value or (a.value == b.value and a.item < b.item) end)
	return out
end

-- What to post now with the cash you have. Each post costs a deposit, refunded when it sells and lost if it
-- expires. Most expected value per copper of deposit goes first (value x the share of auctions that sell: yours
-- once you've posted it a few times, else the region's); whatever the cash doesn't cover waits for sales.
-- Things whose auctions keep coming back and that a vendor pays more for go to `vendor` instead (ns.PostVerdict).
-- Returns now, later (lists of {item, qty, value, deposit}), the deposit total for `now`, hold and vendor.
-- a dip's hold only for what's worth the wait: the dips held bounced a median 14% the next day (wowgold.opportunities.dips),
-- a few silver on a stack worth under this, not worth a second trip to the AH (2026-12-09)
ns.DIP_HOLD_VALUE = 10000
function ns.PostQueue(plan, cash)
	local d, cands = ns.data, {}
	for _, e in ipairs(plan.crafts or {}) do
		local it = d and d.items and d.items[e.c.item]
		if e.n > 0 and it and it.p then
			cands[#cands + 1] = { item = e.c.item, qty = e.n, value = e.n * it.p }
		end
	end
	local byItem = {}
	for _, c in ipairs(cands) do byItem[c.item] = c end
	for _, x in ipairs(ns.SellFromBags(plan)) do
		local c = byItem[x.item]
		if c then   -- crafting more of something you already hold: one line for both
			c.qty, c.value = c.qty + x.qty, c.value + x.value
		else
			cands[#cands + 1] = { item = x.item, qty = x.qty, value = x.value }
		end
	end
	local hold, keep, vendor, raidHold, dipHold = {}, {}, {}, {}, {}
	for _, c in ipairs(cands) do
		local verdict, rate = nil, nil
		if ns.PostVerdict then verdict, rate = ns.PostVerdict(c.item) end
		if ns.RaidHold(c.item) then   -- the week before raids open: kept for raid week (wowgold.raidprep.annotate)
			raidHold[#raidHold + 1] = c
		elseif c.value >= ns.DIP_HOLD_VALUE and ns.DipHold and ns.DipHold(c.item) then   -- dipped 10%+: a day off the AH for the bounce (Market.lua)
			dipHold[#dipHold + 1] = c
		elseif verdict == "vendor" then
			vendor[#vendor + 1] = c
		elseif ns.PostOK and ns.PostOK(c.item) == false then
			hold[#hold + 1] = c
		else
			c.slow = verdict == "slow" and rate or nil
			keep[#keep + 1] = c
		end
	end
	cands = keep
	for _, c in ipairs(cands) do
		c.deposit = ns.Deposit(c.item, c.qty)
		local rate = ns.SellRate and ns.SellRate(c.item)
		c.ratio = c.value * (rate or 1) / math.max(c.deposit, 1)
	end
	table.sort(cands, function(a, b) return a.ratio > b.ratio end)
	local now, later, left = {}, {}, math.max(0, cash or 0)
	for _, c in ipairs(cands) do
		if c.deposit <= left then
			now[#now + 1] = c
			left = left - c.deposit
		else
			-- post part of the stack if the cash covers some of it
			local q = math.floor(c.qty * left / c.deposit)
			while q > 0 and ns.Deposit(c.item, q) > left do q = q - 1 end
			if q > 0 then
				local dq = ns.Deposit(c.item, q)
				now[#now + 1] = { item = c.item, qty = q, value = c.value * q / c.qty, deposit = dq }
				left = left - dq
			end
			later[#later + 1] = { item = c.item, qty = c.qty - q, value = c.value * (c.qty - q) / c.qty,
				deposit = c.deposit - (q > 0 and ns.Deposit(c.item, q) or 0) }
		end
	end
	-- everything in `now` fits the cash, so show it biggest first
	table.sort(now, function(a, b) return a.value > b.value end)
	return now, later, math.max(0, cash or 0) - left, hold, vendor, raidHold, dipHold
end

-- raid-week watch (2026-11-15): the pipeline's phase ("before", "week" = the 7 days before Dec 9, "open" = Dec 9 to
-- Dec 23, "after") and the raid mats to keep off the AH in the week before
-- The phase is worked out again from the game's clock (phase.unlockAt and its rules, 2026-11-23 rehearsal): data
-- from before a change of phase would keep holding raid mats into raid week. Then holds are the raid mats in the week
-- before (not one sliding, x.slide: holding an item that keeps falling loses money), and from Dec 9 each is "now"
-- once its move (on the data's prices: stale says so) is SELL_UP or more, or on the last day; the same rules as
-- wowgold.raidprep.annotate.
local rwCache
local function raidish(x) return x.role == "raid" or (x.role == nil and (x.verdict == "buy" or x.verdict == "watch")) end
function ns.RaidWatch()
	local r = ns.data and ns.data.plan and ns.data.plan.raid
	if not (r and not r.error and r.phase) then return nil end
	local ph = r.phase
	if not (ph.unlockAt and time) then return r end
	local days = math.ceil((ph.unlockAt - time()) / 86400)
	local hold, sellDays = ph.holdDays or 7, ph.sellDays or 15
	local name = days > hold and "before" or days > 0 and "week" or days > -sellDays and "open" or "after"
	if name == ph.name then return r end
	if rwCache and rwCache.src == r and rwCache.name == name and rwCache.days == days then return rwCache.out end
	local out = {}
	for k, v in pairs(r) do out[k] = v end
	out.phase = {}
	for k, v in pairs(ph) do out.phase[k] = v end
	out.phase.name, out.phase.days, out.stale = name, days, true
	out.baseLocked = name == "open" or name == "after"
	local held, notHeld = {}, {}
	for _, key in ipairs({ "list", "supply" }) do
		out[key] = {}
		for i, x in ipairs(r[key] or {}) do
			local y = {}
			for k, v in pairs(x) do y[k] = v end
			y.sell = nil
			if raidish(y) and name == "week" then
				if y.slide then notHeld[#notHeld + 1] = y.item else held[#held + 1] = y.item end
			end
			if raidish(y) and name == "open" and y.base then   -- (no pre-raid price: no call, as the companion has it)
				y.sell = ((y.move or 0) >= (ph.sellUp or 0.10) or days <= -(sellDays - 1)) and "now" or "wait"
			end
			out[key][i] = y
		end
	end
	table.sort(held)
	table.sort(notHeld)
	out.hold, out.notHeld = held, notHeld
	rwCache = { src = r, name = name, days = days, out = out }
	return out
end
function ns.RaidHold(item)
	local r = ns.RaidWatch()
	if not (r and r.phase.name == "week" and r.hold) then return false end
	for _, i in ipairs(r.hold) do if i == item then return true end end
	return false
end

-- ---------------------------------------------------------------- flips, vendor flips, zones (wowgold.opportunities)

local REACH = 5   -- vendors in zones up to this many levels above you
-- zones whose way in is harder than their own level says (2026-12-14, the owner's level 1 bank in Orgrimmar sent to
-- Moonglade for a vendor flip: the companion's zone table had it at 1, as it has no mobs of its own. The way in is
-- Felwood's Timbermaw tunnel or Winterspring, 48+; a druid's Teleport: Moonglade from 10). The companion's table says 48
-- since 0.29.84; this holds for its older data too
local WAY_IN = { [1450] = { lvl = 48, DRUID = 10 } }

local function reachable(w, level)
	local lvl = w.lvl
	local way = w.map and WAY_IN[w.map]
	if way then
		local cls = UnitClass and select(2, UnitClass("player"))   -- (an "and" keeps only the first value it returns)
		lvl = (cls and way[cls]) or math.max(lvl or 0, way.lvl)
	end
	return not lvl or lvl <= (level or UnitLevel("player") or 1) + REACH
end

-- "Arathi Highlands 74.8, 34.6" for a vendor flip's vendor: the one in your zone, else the first you can reach.
-- A vendor in a zone above your level says so: "Winterspring 61.2, 37.2 (level 55+ zone)".
function ns.VendorFlipWhere(v, level)
	local here = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pick
	for _, w in ipairs(v.where or {}) do if w.map == here then pick = w; break end end
	for _, w in ipairs(v.where or {}) do
		if pick then break end
		if reachable(w, level) then pick = w end
	end
	pick = pick or (v.where and v.where[1])
	if not pick then return nil end
	local info = C_Map and C_Map.GetMapInfo and C_Map.GetMapInfo(pick.map)
	return string.format("%s %.1f, %.1f%s", (info and info.name) or ("map " .. pick.map), pick.x, pick.y,
		reachable(pick, level) and "" or string.format(" (level %d+ zone)", pick.lvl))
end

-- Vendor flips you can afford with `cash` at a vendor in a zone you can reach, best first. A bank character, which
-- stays in its city, only at vendors on the map it's on (2026-12-14, the owner: "on my level 1 bank, says to go to
-- moonglade for a flip?")
function ns.VendorFlips(cash, level)
	local out = {}
	local me = ns.PlayerName and ns.PlayerName()
	local bank = ns.IsBank and me and ns.IsBank(me)
	local here = bank and C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player") or nil
	for _, v in ipairs(ns.data and ns.data.plan and ns.data.plan.vendorFlips or {}) do
		local ok = false
		for _, w in ipairs(v.where or {}) do
			if bank then ok = ok or (here ~= nil and w.map == here) else ok = ok or reachable(w, level) end
		end
		if v.buy <= cash and ok then out[#out + 1] = v end
	end
	return out
end

-- Flips come from the pipeline's hourly AH snapshot. Older than FLIP_FRESH_HOURS, they aren't offered: the live price
-- check confirms what you'd pay, but what it resells for is the snapshot's, and that moves within hours (2026-11-14:
-- a 10 h old list bought Scroll of Liminal Passage at 7s 39c to resell at 11s; by then it was back to ~7s 40c).
local FLIP_FRESH_HOURS = 3
function ns.FlipsFresh()
	local f = ns.data and ns.data.plan and ns.data.plan.flips
	return f and f.at and (time() - f.at) < FLIP_FRESH_HOURS * 3600 or false
end

-- What you bought `item` for, to resell (a flip, hold flip, snipe, reset or vendor flip in the last 14 days), as text.
function ns.BoughtToResell(item)
	local since, last = time() - 14 * 86400, nil
	for _, x in ipairs(ns.db and ns.db.purchases or {}) do
		if x.i == item and ns.IsResaleBuy(x.s) and (x.t or 0) >= since then last = x end
	end
	if not last then return nil end
	return string.format("a %s at %s", last.s == "hold" and "hold flip" or last.s, ns.Money(last.u or 0))
end

-- AH flips that fit `cash`: how many, their total profit and cost, and when the AH data was taken.
-- (flips you've already worked in the AH panel's Flip tab, ns.FlipChecked, aren't counted again)
-- Hold flips (may sit for days) and gear snipes (bought and relisted by hand) are off unless you turn them on with
-- /gf holds (2026-11-14: 15 hold buys and none sold yet, ~3g 88s sitting in unsold resale while crafting waited for gold).
-- Quick flips, commodity snipes and resets stay on.
function ns.HoldsOn()
	return ns.db ~= nil and ns.db.settings.holds == true
end

function ns.FlipSummary(cash)
	local f = ns.data and ns.data.plan and ns.data.plan.flips
	local profit, cost, n, holds = 0, 0, 0, 0
	if not ns.FlipsFresh() then return 0, 0, 0, f and f.at, 0 end
	for _, list in ipairs({ f and f.list or {}, ns.HoldsOn() and f and f.hold or {} }) do
		for _, x in ipairs(list) do
			if not ns.FlipChecked(x.item, x.max) and cost + x.cost <= cash then
				profit, cost, n = profit + x.profit, cost + x.cost, n + 1
				if x.hold then holds = holds + 1 end
			end
		end
	end
	return n, profit, cost, f and f.at, holds
end

-- A flip you've worked in the Flip tab (bought, skipped, over the max, or gone): done for FLIP_RECHECK, unless the AH
-- data now shows it cheaper than when you checked it (a higher max is a new chance).
local FLIP_RECHECK = 6 * 3600
function ns.FlipChecked(item, max)
	local c = ns.db and ns.db.flipsChecked and ns.db.flipsChecked[item]
	if not c then return false end
	if time() - (c.t or 0) > FLIP_RECHECK then ns.db.flipsChecked[item] = nil; return false end
	return (max or 0) <= (c.max or 0)
end

function ns.MarkFlipChecked(item, max)
	if not (ns.db and item) then return end
	ns.db.flipsChecked = ns.db.flipsChecked or {}
	if ns.db.flipsChecked.at then ns.db.flipsChecked = {} end   -- the earlier format (per AH data)
	ns.db.flipsChecked[item] = { max = max or 0, t = time() }
end

-- Your gathering zones for a profession, best gold per hour first: {zone, hours, nodes, nph, gph}.
function ns.GatherZones(me, prof)
	local z = ns.data and ns.data.plan and ns.data.plan.zones and ns.data.plan.zones[me]
	return z and z[prof] or {}
end

local function gatherLines(me, add)
	local g = ns.data.plan.gathering and ns.data.plan.gathering[me]
	if not g then return false end
	local any = false
	if g.Mining then
		local m, nowNodes, nextNode = g.Mining, {}, nil
		for _, n in ipairs(m.nodes or {}) do
			if n.can then nowNodes[#nowNodes + 1] = n elseif not nextNode then nextNode = n end
		end
		-- most valuable node you can work now first
		local function best(n) local b = 0; for _, x in ipairs(n.items) do b = math.max(b, x.price or 0) end; return b end
		table.sort(nowNodes, function(a, b) return best(a) > best(b) end)
		for i, n in ipairs(nowNodes) do
			if i > 3 then break end
			local items = {}
			for j, x in ipairs(n.items) do
				if j > 4 then break end
				items[#items + 1] = string.format("%s %s", name(x.item), ns.Money(x.price))
			end
			add(string.format("  %sMine %s|r %s(Mining %d)|r: %s", WHITE, n.name, GREY, n.skill, table.concat(items, ", ")))
			local where = (#(n.yours or {}) > 0) and ("you found it in " .. table.concat(n.yours, ", "))
				or ("Where to mine: " .. table.concat(n.zones or {}, ", "))   -- ("Tanaris ~22 up": nodes up at once, 2026-12-08)
			add(GREY .. "      " .. where .. "|r")
			any = true
		end
		for i, z in ipairs(ns.GatherZones(me, "Mining")) do
			if i > 3 then break end
			add(string.format("  %sYou in %s:|r %s%.0f nodes/h, ~%s/h|r %s(%.1f h measured)|r", WHITE, z.zone, GREEN, z.nph, ns.Money(z.gph),
				GREY, z.hours))
		end
		if nextNode then
			local items = {}
			for j, x in ipairs(nextNode.items) do
				if j > 2 then break end
				items[#items + 1] = string.format("%s %s", name(x.item), ns.Money(x.price))
			end
			add(string.format("  %sNext: %s at Mining %d (you: %d): %s|r", GREY, nextNode.name, nextNode.skill, m.rank, table.concat(items, ", ")))
		end
	end
	for _, prof in ipairs({ "Skinning", "Fishing", "Herbalism" }) do
		local p = g[prof]
		if p and #(p.items or {}) > 0 then
			local now, later = {}, {}
			for _, x in ipairs(p.items) do
				if x.can then
					now[#now + 1] = string.format("%s %s", name(x.item), ns.Money(x.price))
				else
					later[#later + 1] = string.format("%s %s at %d", name(x.item), ns.Money(x.price), x.atSkill or 0)
				end
			end
			if #now > 0 then
				add(string.format("  %s%s|r %s(%d/%d)|r: %s", WHITE, prof, GREY, p.rank or 0, p.max or 0, table.concat(now, ", ")))
				any = true
			end
			for i, z in ipairs(ns.GatherZones(me, prof)) do
				if i > 2 then break end
				add(string.format("      %sYou in %s: %.0f nodes/h, ~%s/h (%.1f h)|r", GREY, z.zone, z.nph, ns.Money(z.gph), z.hours))
			end
			if #later > 0 then add(GREY .. "      later: " .. table.concat(later, ", ") .. "|r") end
		end
	end
	return any
end

local VERDICT = { required = "|cffd4af37[needed]|r", ["do"] = "|cff40c040[do]|r", consider = "|cff8fb8ff[consider]|r", ["not yet"] = "|cff9d9d9d[not yet]|r" }

local function adviceFor(me)
	local a = ns.data and ns.data.plan and ns.data.plan.advice
	return a and a[me]
end

function ns.OptionValue(o)
	local parts = {}
	if o.gph and o.hours and o.hours > 0 and o.gold and o.gold > 0 then
		parts[#parts + 1] = "~" .. ns.Money(o.gph) .. "/h"
	elseif o.gold and o.gold > 0 then
		parts[#parts + 1] = "+" .. ns.Money(o.gold)
	elseif o.gold and o.gold < 0 then
		parts[#parts + 1] = "costs " .. ns.Money(-o.gold)
	end
	if o.capital and o.capital > 0 and o.key ~= nil and not o.key:find("^train") then
		parts[#parts + 1] = "needs " .. ns.Money(o.capital)
	end
	if o.confidence == "estimate" then parts[#parts + 1] = "est." end
	return table.concat(parts, ", ")
end

-- ---------------------------------------------------------------- crafting professions as an investment (wowgold.profplan)

local RANK_NAME = { [150] = "Journeyman", [225] = "Expert", [300] = "Artisan" }

local function crafted(list)
	local t = {}
	for _, c in ipairs(list or {}) do t[#t + 1] = string.format("%s x%d", c.name or "?", c.n or 0) end
	return table.concat(t, ", ")
end

-- The next milestone above your skill, if it pays for itself once the products sell and its mats fit `cash`.
function ns.ProfNextStep(me, cash)
	for prof, pl in pairs(ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me] or {}) do
		local m = pl.milestones and pl.milestones[1]
		if m and m.net <= 0 and m.capital <= cash then return prof, pl, m end
	end
end

local function profPlanLines(me, add)
	local pp = ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	for prof, pl in pairs(pp or {}) do
		add("\n" .. GOLD .. prof .. " plan|r " .. GREY .. string.format("(%d/%d now. Mats at what they sell for, your ore too; the " ..
			"products sold as fast as the market takes them, the rest vendored)", pl.from or 0, pl.capNow or 0) .. "|r")
		for _, m in ipairs(pl.milestones or {}) do
			add(string.format("  %sto %d:|r %s~%s of mats as you go;|r %s%s|r %s(%s)|r", WHITE, m.skill, GREY, ns.Money(m.capital),
				m.net <= 0 and GREEN or WHITE, m.net <= 0 and ("pays for itself, +" .. ns.Money(-m.net)) or ("~" .. ns.Money(m.net) .. " net cost"),
				GREY, crafted(m.crafts)))
		end
		local ranks, learn, learnCost = {}, 0, 0
		for _, t in ipairs(pl.training or {}) do
			if t.cap then
				ranks[#ranks + 1] = string.format("%s (to %d) %s at level %d", RANK_NAME[t.cap] or "rank", t.cap, ns.Money(t.fee), t.level or 0)
			else
				learn, learnCost = learn + 1, learnCost + (t.fee or 0)
			end
		end
		if #ranks > 0 or learn > 0 then
			add(string.format("  %sTrainer: %s%s|r", GREY, table.concat(ranks, " · "),
				learn > 0 and string.format("%s%d recipes to learn on the way (%s, in the totals)", #ranks > 0 and "; " or "", learn,
					ns.Money(learnCost)) or ""))
		end
		if pl.stop then add(string.format("  %sStops at %d: %s.|r", GREY, pl.to or 0, pl.stop)) end
		local mats = {}
		for i, m in ipairs(pl.mats or {}) do
			if i > 5 then break end
			mats[#mats + 1] = string.format("%s x%d", m.name or "?", m.qty or 0)
		end
		if #mats > 0 then
			add(string.format("  %sMats for the whole climb: %s. Mats you gather yourself save buying them, but they're mats you won't sell.|r", GREY,
				table.concat(mats, ", ")))
		end
		if pl.earn and #pl.earn > 0 then
			add(string.format("  %sWhat it earns|r %s(profit at what it sells for; you selling ~10%% of the region's sales):|r", WHITE, GREY))
			for i, e in ipairs(pl.earn) do
				if i > 6 then break end
				add(string.format("    %s%s|r %s(%s)|r %s+%s|r each, ~%s a week: %s~%s/week|r", WHITE, e.name or "?", GREY,
					e.skill and e.skill > 1 and ("skill " .. e.skill) or (e.source == "trainer" and "from the trainer" or "recipe from a drop, quest or vendor"),
					GREEN, ns.Money(e.profit),
					e.per_week >= 10 and string.format("%d", e.per_week) or e.per_week, GREEN, ns.MoneyShort(e.weekly)))
			end
		end
	end
end

local function goalLines(me, add)
	local a = adviceFor(me)
	if not a or not a.goal then return end
	local g = a.goal
	add(string.format("%sGoal: %s|r  %s%s|r of %s (%d%%)", GOLD, g.name or "?", WHITE, ns.Money(g.total), ns.Money(g.target),
		math.floor((g.pct or 0) * 100 + 0.5)))
	add(string.format("%s  gold %s + sellable goods %s, %s|r", GREY, ns.Money(g.gold), ns.Money(g.liquid), ns.CharactersLabel()))
	if g.hours and g.hours > 0 then
		add(string.format("%s  %s: level %d -> %d in ~%d h of play, not counting breaks (%s)|r", GREY, me, g.level or 0, g.goalLevel or 0,
			math.floor(g.hours + 0.5), g.xpSource or "estimate"))
		if g.needGph then
			add(string.format("  To arrive with the gold: aim for %s~%s per hour played|r", WHITE, ns.Money(g.needGph)))
		end
	end
	if g.training and g.training > 0 then
		local cls = (g.cls or ""):sub(1, 1) .. (g.cls or ""):sub(2):lower()
		add(string.format("%s  %s for the mount + %s %s spells to %d%s|r", GREY, ns.Money(g.mount or 0), ns.Money(g.training), cls,
			g.goalLevel or 0, (g.trainingOptional or 0) > 0 and string.format(" (optional ones: ~%s more)", ns.Money(g.trainingOptional)) or ""))
	end
	-- the route behind the summary's one line: each leg's source, and every rate it chose from
	if g.route and g.route.segments and #g.route.segments > 0 and not (g.owner and g.owner ~= me) then
		add(string.format("  %sRoute to %s by level %d|r %s(fewest hours from your data: ~%d h of play, not counting breaks)|r", WHITE, ns.Money(g.target),
			g.goalLevel or 40, GREY, math.floor((g.route.hours or 0) + 0.5)))
		local lastXP = 0   -- you reach the goal level at the end of the last leg that earns XP
		for i, sgm in ipairs(g.route.segments) do if (sgm.xp or 0) > 0 then lastXP = i end end
		for i, sgm in ipairs(g.route.segments) do
			add(string.format("    %s%s%s ~%d h|r %s-> +%s%s (%s)|r", WHITE, i > 1 and "then " or "", sgm.label,
				math.floor((sgm.hours or 0) + 0.5), GREY, ns.Money(sgm.gold or 0),
				i == lastXP and string.format(", level %d", g.goalLevel or 40) or "", sgm.source or ""))
		end
		if g.rates and #g.rates > 0 then
			local r = {}
			for _, x in ipairs(g.rates) do
				r[#r + 1] = string.format("%s %s/h%s", x.label, ns.Money(x.gph or 0), (x.source or ""):find("^measured") and "" or "*")
			end
			add(GREY .. "    Rates: " .. table.concat(r, " · ") .. "  (* estimate until you've done 30+ min of it)|r")
			-- your dungeon runs, per instance
			for _, x in ipairs(g.rates) do
				for _, i in ipairs(x.instances or {}) do
					add(string.format("%s    %s: %d run%s, %.1f h: ~%s/h, %d XP/h|r", GREY, i.zone, i.runs, i.runs == 1 and "" or "s",
						i.hours, ns.Money(i.gph or 0), i.xph or 0))
				end
			end
		end
	end
end

local function optionLines(me, add)
	local a = adviceFor(me)
	if not a or not a.options or #a.options == 0 then return false end
	for _, o in ipairs(a.options) do
		local v = ns.OptionValue(o)
		add(string.format("  %s %s%s|r%s", VERDICT[o.verdict] or "", WHITE, o.title, v ~= "" and (GREY .. "  (" .. v .. ")|r") or ""))
		if o.why and o.why ~= "" then add(GREY .. "      " .. o.why .. "|r") end
	end
	return true
end

function ns.PlanText(me, money)
	local d = ns.data
	if not d or not d.plan then
		return GREY .. "No companion data yet.\n\nGoldfang works on its own; the Goldfang companion on your PC adds your plan, then /reload.|r"
	end
	me = me or ns.PlayerName()
	money = money or GetMoney()
	local p, out = ns.BuildPlan(money, me, have), {}
	local function add(s) out[#out + 1] = s end
	local age = time() - (d.generated or 0)
	add(string.format("%sData from %s%s", GREY, date("%a %H:%M", d.generated or 0),
		age > 86400 and (RED .. " (over a day old: is the Goldfang companion running?)" .. GREY) or "") .. "|r")
	if d.plan.raidDays and d.plan.raidDays >= 0 then
		add(string.format("%sRaids unlock %s (Dec 9)|r", GREY, d.plan.raidDays == 0 and "today"
			or d.plan.raidDays == 1 and "tomorrow" or string.format("in %d days", d.plan.raidDays)))
	end
	local delta, perHour
	if ns.SessionStats then delta, perHour = ns.SessionStats() end   -- not `a and f()`: that keeps only one return value
	local earned, coin, loot, eph
	if ns.SessionEarned then earned, coin, loot, eph = ns.SessionEarned() end
	if earned and earned > 0 then
		add(string.format("This session: %s+%s|r earned (%s/h): coin %s + loot ~%s %s(valued when looted; gold change %s)|r", GREEN,
			ns.Money(earned), ns.Money(eph), ns.Money(coin), ns.Money(loot), GREY, ns.Money(delta or 0)))
	elseif delta then
		add(string.format("This session: %s%s|r  (%s/h)", delta >= 0 and GREEN or RED, ns.Money(delta), ns.Money(perHour)))
	end
	add(string.format("Budget: %s%s|r of %s %s(keeping %s: %s)|r",
		WHITE, ns.Money(p.budget), ns.Money(money), GREY, ns.Money(ns.Reserve()), ns.SettingPath("money", "Reserve")))
	if p.budget == 0 and money > 0 then
		add(GREY .. "  All your gold is inside the reserve, so only crafts from mats you have are planned.|r")
	end

	if adviceFor(me) then
		add("")
		goalLines(me, add)
		add("\n" .. GOLD .. "Best ways to make gold now|r " .. GREY .. "(ranked for your goal)|r")
		optionLines(me, add)
	end

	-- Do now: a short checklist
	add("\n" .. GOLD .. "Do now|r")
	local step = 0
	local function stepLine(s) step = step + 1; add(string.format("  %s%d.|r %s", WHITE, step, s)) end
	local toCraft = {}
	for _, e in ipairs(p.crafts) do
		if e.n > 0 then toCraft[#toCraft + 1] = string.format("%s x%d", e.c.name, e.n) end
	end
	if #p.buy > 0 then stepLine("Buy the shopping list below (Goldfang AH panel > Buy)") end
	if #p.mail > 0 then stepLine("Mail the listed mats from your alts") end
	if #toCraft > 0 then stepLine("Craft: " .. table.concat(toCraft, ", ")) end
	local cash = math.max(0, money - (p.spent or 0))
	local now, later, deposits = ns.PostQueue(p, cash)
	if #now > 0 then
		local s = {}
		for _, x in ipairs(now) do
			local fl = ns.Floor and ns.Floor(x.item)
			s[#s + 1] = string.format("%s x%d (~%s, deposit ~%s%s)", name(x.item), x.qty, ns.Money(x.value), ns.Money(x.deposit),
				fl and (", min " .. ns.Money(fl)) or "")
		end
		stepLine(string.format("Post from the Goldfang AH panel (deposits ~%s of your %s): %s", ns.Money(deposits),
			ns.Money(cash), table.concat(s, ", ")))
	end
	if #later > 0 then
		local s = {}
		for _, x in ipairs(later) do s[#s + 1] = string.format("%s x%d (deposit ~%s)", name(x.item), x.qty, ns.Money(x.deposit)) end
		stepLine("Post later, as sales bring in deposit money: " .. table.concat(s, ", "))
	end
	local dep = d.plan.deposit
	if dep then
		add(string.format("     %sDeposits: %d%% of vendor price per post, %s.|r", GREY, math.floor(dep.rate * 100 + 0.5), dep.source))
	end
	local a = adviceFor(me)
	local mined = false
	if a and a.options then
		for _, o in ipairs(a.options) do
			if o.verdict == "do" and o.key and o.key:find("^train") and o.steps and o.steps[1] then stepLine(o.steps[1]) end
		end
		for _, o in ipairs(a.options) do
			if o.key == "mine" and o.steps and o.steps[1] then stepLine("Then: " .. o.steps[1]); mined = true end
		end
		for _, o in ipairs(a.options) do
			if o.key == "level" then stepLine("Keep questing toward level " .. ((a.goal and a.goal.goalLevel) or 40) .. ": the mount needs it, and quest gold adds up") end
		end
	end
	if not mined then stepLine("Then gather: see \"Best gold for your time\" below") end

	profPlanLines(me, add)
	add("\n" .. GOLD .. "Crafts for " .. me .. "|r")
	if #p.crafts == 0 then add(GREY .. "  " .. me .. " knows no profitable crafts right now|r") end
	local profit = 0
	for _, e in ipairs(p.crafts) do
		local c = e.c
		if e.n > 0 then
			profit = profit + e.n * (c.profit or 0)
			local how
			if e.bought == 0 and e.fromOwn == e.n then how = "from your mats"
			elseif e.bought == 0 then how = "using alt mats"
			else how = string.format("%d with bought mats", e.bought) end
			add(string.format("  %s%s|r  %s+%s|r each, make %s%d|r  %s(%s)|r", WHITE, c.name, GREEN, ns.Money(c.profit), WHITE, e.n, GREY, how))
		elseif e.skip then
			add(string.format("  %s%s  +%s each, skip: %s|r", GREY, c.name, ns.Money(c.profit), e.skip))
		else
			add(string.format("  %s%s  +%s each, not in budget (mats ~%s per craft)|r", GREY, c.name, ns.Money(c.profit), ns.Money(e.fullCost)))
			add(GREY .. "      needs: " .. ns.MatSources(c, have, p.left) .. "|r")
		end
	end
	if profit > 0 then
		add(string.format("  %sExpected profit if all sell: %s%s|r", GREY, GREEN, ns.Money(profit)))
	end

	add("\n" .. GOLD .. "Shopping list|r " .. GREY .. string.format("(%s of %s budget)", ns.Money(p.spent), ns.Money(p.budget)) .. "|r")
	if #p.buy == 0 then add(GREY .. "  nothing to buy|r") else add(GREY .. "  (Goldfang AH panel > Buy; vendor items at a trade supplies vendor)|r") end
	for _, b in ipairs(p.buy) do
		add(string.format("  %s%s|r x%d  %s~%s%s|r", WHITE, name(b.item), b.qty, GREY, ns.Money(b.qty * (b.price or 0)),
			b.vendor and " (vendor)" or " (AH)"))
	end
	if #p.mail > 0 then
		add("\n" .. GOLD .. "Mail to " .. me .. " from alts|r")
		for _, m in ipairs(p.mail) do
			add(string.format("  %s%s|r x%d  %sfrom %s|r", WHITE, name(m.item), m.qty, GREY, m.from))
		end
	end

	local f = d.plan.flips
	if f and f.list and #f.list > 0 then
		add("\n" .. GOLD .. "AH flips|r " .. GREY .. string.format("(from the AH data at %s; AH panel > Flip re-checks each price)",
			date("%a %H:%M", f.at or 0)) .. "|r")
		for i, x in ipairs(f.list) do
			if i > 8 then break end
			add(string.format("  %s%s|r x%d %sunder %s each (%s), resells ~%s:|r %s+%s|r %s(%s/day region)|r", WHITE, name(x.item), x.qty,
				GREY, ns.Money(x.max), ns.Money(x.cost), ns.Money(x.sell), GREEN, ns.Money(x.profit), GREY, x.spd))
		end
	end
	local fr = d.plan.flipResults
	if fr and fr.bought and fr.bought > 0 then
		add("\n" .. GOLD .. string.format("Did your flips pay?|r %s(last %d days: what you bought to resell, matched to its sales)|r", GREY,
			fr.days or 14))
		add(string.format("  Bought %d for %s; sold %d%s. %sProfit on what sold: %s%s%s|r", fr.bought, ns.Money(fr.cost or 0), fr.sold or 0,
			(fr.expired or 0) > 0 and string.format(", %d auction%s expired (deposit lost)", fr.expired, fr.expired == 1 and "" or "s") or "",
			WHITE, (fr.profit or 0) >= 0 and GREEN or RED, (fr.profit or 0) >= 0 and "+" or "", ns.Money(fr.profit or 0)))
		if (fr.unsold or 0) > 0 then
			add(string.format("  %sStill to sell: %d (cost %s)|r", GREY, fr.unsold, ns.Money(fr.unsold_cost or 0)))
		end
		local src = {}
		for k, v in pairs(fr.by or {}) do
			src[#src + 1] = string.format("%s %s%s|r (%d bought)", k, (v.profit or 0) >= 0 and GREEN .. "+" or RED, ns.Money(v.profit or 0), v.bought or 0)
		end
		table.sort(src)
		if #src > 0 then add("  " .. GREY .. table.concat(src, " · ") .. "|r") end
		for i, x in ipairs(fr.items or {}) do
			if i > 3 then break end
			if (x.profit or 0) < 0 then
				add(string.format("  %sLost on %s: %s (bought %d, sold %d)|r", RED, name(x.item), ns.Money(-x.profit), x.bought, x.sold))
			end
		end
	end
	local vf = d.plan.vendorFlips
	if vf and #vf > 0 then
		add("\n" .. GOLD .. "Vendor flips|r " .. GREY .. "(limited stock: buy from the vendor, sell on the AH)|r")
		for i, v in ipairs(vf) do
			if i > 8 then break end
			local where = ns.VendorFlipWhere(v)
			add(string.format("  %s%s|r %s%s at the vendor, AH ~%s:|r %s+%s|r %s(%s/day region)|r", WHITE, name(v.item), GREY, ns.Money(v.buy),
				ns.Money(v.sell), GREEN, ns.Money(v.profit), GREY, v.spd))
			if where then add(GREY .. "      " .. where .. (#v.where > 1 and string.format(" (+%d more vendors)", #v.where - 1) or "") .. "|r") end
		end
	end

	add("\n" .. GOLD .. "Best gold for your time|r " .. GREY .. "(sell these raw at today's prices)|r")
	if not gatherLines(me, add) then add(GREY .. "  no gathering professions on " .. me .. "|r") end

	if #p.others > 0 then
		add("\n" .. GOLD .. "Other characters|r " .. GREY .. "(log in to plan these)|r")
		local by = {}
		for _, c in ipairs(p.others) do
			local who = c.who or "?"
			by[who] = by[who] or {}
			if #by[who] < 3 then table.insert(by[who], string.format("%s +%s", c.name, ns.Money(c.profit))) end
		end
		for who, list in pairs(by) do
			add(string.format("  %s%s:|r %s", WHITE, who, GREY .. table.concat(list, ", ") .. "|r"))
		end
	end

	if #(d.plan.flags or {}) > 0 then
		add("\n" .. GOLD .. "Flags|r")
		for _, f in ipairs(d.plan.flags) do
			add("  " .. f)
		end
	end
	return table.concat(out, "\n")
end


P.GOLD = GOLD
P.GREEN = GREEN
P.GREY = GREY
P.RANK_NAME = RANK_NAME
P.RED = RED
P.WHITE = WHITE
P.adviceFor = adviceFor
P.crafted = crafted
P.gatherLines = gatherLines
P.have = have
P.name = name
P.num = num
