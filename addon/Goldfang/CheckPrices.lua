-- Prices checked at the auction house for what your plan buys (2026-12-23, the owner, on a Buy tab where four of seven
-- mats were over their max: "why is gold planning things that I can't buy again"; "maybe give a plan but require a scan
-- of items in the plan first and then adjust the plan as needed"). The Buy tab looks each of them up first, one click for
-- the lot (AH.lua: searches only, as Snipe's auto-scan), and keeps the listings here: what the amount you need costs, not
-- the cheapest one. ns.BuildPlan (Plan.lua) and the crafting stretch (Crafting.lua) go by them.
--   GoldfangDB.checked[house][item] = { t = when, l = { price, how many, price, how many, ... cheapest first },
--                                       m = true: there are more listings past these, u = true: the AH didn't say }
local _, ns = ...

local FRESH = 15 * 60        -- seconds: the Buy tab checks again after this (as a Scan prices settles the Post tab)
local KEEP = 6 * 3600        -- the plan goes by a check for this long (as a mat found over your max: ns.Pricey),
local NEWER = 3600           -- or till the companion's prices are this much newer (its AH data can be an hour old itself)
local LEVELS = 25            -- listings kept an item

-- (on the steps that send you to buy, till the prices are checked)
ns.CHECK_FIRST = "An estimate, at the companion's prices. At the auction house, the Goldfang panel's Buy tab checks them all with " ..
	"one click, then keeps what's worth buying."

local function store(create)
	if not ns.db then return nil end
	if create then ns.db.checked = ns.db.checked or {} end
	local all = ns.db.checked
	if not all then return nil end
	local key = ns.HouseKey()   -- (each ruleset and side has its own auction house)
	if create then all[key] = all[key] or {} end
	return all[key]
end

local function record(item)
	local t = store(false)
	local r = t and t[item]
	if not r then return nil end
	local made, now = ns.data and ns.data.generated, time()
	-- (a companion's time in the future is a clock that's wrong, not newer prices)
	if now - (r.t or 0) > KEEP or (type(made) == "number" and made > (r.t or 0) + NEWER and made <= now) then
		t[item] = nil
		return nil
	end
	return r
end
-- (one with prices: the AH answered)
local function priced(item)
	local r = record(item)
	return r and not r.u and r or nil
end

-- what a search found: levels = { { unit price, how many }, ... } by other sellers, none = nothing listed, nil = the
-- auction house gave no answer (the companion's price then stands). more: it has listings past these
function ns.CheckSave(item, levels, more)
	local t = store(true)
	if not (t and item) then return end
	for id, r in pairs(t) do if time() - (r.t or 0) > KEEP then t[id] = nil end end
	if not levels then t[item] = { t = time(), u = true } return end
	table.sort(levels, function(a, b) return a[1] < b[1] end)
	local l = {}
	for _, x in ipairs(levels) do
		if l[#l - 1] == x[1] then
			l[#l] = l[#l] + x[2]
		elseif #l >= LEVELS * 2 then
			more = true
			break
		else
			l[#l + 1], l[#l + 2] = x[1], x[2]
		end
	end
	t[item] = { t = time(), l = l, m = more and #l > 0 and true or nil }
	if l[1] then ns.SetLive(item, math.max(1, math.floor(l[1])), time()) end
end

-- the units after the first `from`, cheapest first: their cost and how many there are of the `qty` asked for (fewer: not
-- enough listed). nil when it isn't checked
function ns.CheckedCost(item, from, qty)
	local r = priced(item)
	if not r then return nil end
	local cost, got, past = 0, 0, from or 0
	for i = 1, #r.l, 2 do
		local q = r.l[i + 1]
		local skip = math.min(past, q)
		past = past - skip
		local n = math.min(q - skip, qty - got)
		cost, got = cost + n * r.l[i], got + n
		if got >= qty then break end
	end
	if got < qty and r.m then cost, got = cost + (qty - got) * r.l[#r.l - 1], qty end   -- (more past the ones kept)
	return cost, got
end

-- how many of `qty` (after the first `from`) can be bought at `max` each or less on average; nil when it isn't checked
function ns.CheckedWithin(item, from, qty, max)
	if not priced(item) then return nil end
	local lo, hi = 0, qty
	while lo < hi do   -- (cheapest first: the average only goes up)
		local mid = math.ceil((lo + hi) / 2)
		local cost, got = ns.CheckedCost(item, from, mid)
		if got >= mid and cost <= max * mid then lo = mid else hi = mid - 1 end
	end
	return lo
end

-- what `qty` of something would sell for each: 1c under the listing the cheaper ones run out at, so a single bait listing
-- doesn't count as the price. nil: not checked, or fewer listed than that
function ns.CheckedSale(item, qty)
	local r = priced(item)
	local n = 0
	for i = 1, r and #r.l or 0, 2 do
		n = n + r.l[i + 1]
		if n >= qty then return math.max(1, r.l[i] - 1) end
	end
	return nil
end

-- bought: those listings are gone
function ns.CheckTake(item, qty)
	local r = priced(item)
	if not r then return end
	local l = {}
	for i = 1, #r.l, 2 do
		local n = math.min(qty, r.l[i + 1])
		qty = qty - n
		if r.l[i + 1] > n then l[#l + 1], l[#l + 2] = r.l[i], r.l[i + 1] - n end
	end
	r.l = l
end

-- (what doesn't stack is bought one auction at a time, by hand: there's no price for an amount of it)
local function stacks(item)
	local n = C_Item and C_Item.GetItemInfo and select(8, C_Item.GetItemInfo(item))
	return type(n) ~= "number" or n > 1
end
ns.CheckStacks = stacks

local function fresh(item)
	local r = record(item)
	return r and time() - r.t <= FRESH and r.t or nil
end
-- when a list of { item, vendor } was checked (its oldest), nil when one of them wasn't in the last FRESH seconds
function ns.CheckedAt(list)
	local at
	for _, b in ipairs(list or {}) do
		if not b.vendor and stacks(b.item) then
			local t = fresh(b.item)
			if not t then return nil end
			at = math.min(at or t, t)
		end
	end
	return at
end

local function have(item) return C_Item.GetItemCount(item, true, false, true, true) or 0 end

-- what the Buy tab's lists still need looked up: { { item, qty, price }, ... }, the mats first, then what the gold
-- plan's crafts would sell (sell = true). Worked out again after each answer, so what takes a dropped craft's place is
-- checked too
function ns.CheckTodo()
	local out, seen, me = {}, {}, ns.PlayerName()
	local function add(item, qty, price, sell, one)
		if seen[item] or fresh(item) or not (one or stacks(item)) then return end
		seen[item] = true
		out[#out + 1] = { item = item, qty = qty, price = price, sell = sell }
	end
	-- (a mat you could make: it and what goes into it, to tell which is cheaper here)
	local function both(list)
		local ids = {}
		for item, x in pairs(list or {}) do if not x.vendor and not ns.BuySkipped(item) then ids[#ids + 1] = item end end
		table.sort(ids)
		for _, item in ipairs(ids) do add(item, list[item].qty, list[item].price) end
	end
	local buys, weighed = {}, nil
	if ns.CraftBuys then buys, weighed = ns.CraftBuys(me) end
	for _, b in ipairs(buys) do
		if not ns.BuySkipped(b.item) then add(b.item, b.qty, b.price) end
	end
	both(weighed)
	-- (a recipe to learn: bought by hand in Browse, its price looked up all the same)
	for _, r in ipairs(ns.CraftRecipes and ns.CraftRecipes(me) or {}) do add(r.item, 1, r.price, nil, true) end
	if ns.PlanBuyOn and ns.PlanBuyOn() then
		local p = ns.BuildPlan(GetMoney(), me, have)
		for _, b in ipairs(p.buy) do if not b.vendor and b.price then add(b.item, b.qty, b.price) end end
		both(p.look)
		for _, e in ipairs(p.crafts) do
			if e.n > 0 and (e.bought or 0) > 0 then add(e.c.item, e.n * (e.c.out or 1), nil, true) end
		end
	end
	return out
end

-- ---------------------------------------------------------------- left off the Buy tab by you (Skip), for SKIP_KEEP

local SKIP_KEEP = 6 * 3600
local function skips(create)
	if not ns.db then return nil end
	if create then ns.db.buySkip = ns.db.buySkip or {} end
	local all = ns.db.buySkip
	if not all then return nil end
	local key = ns.CharKey()
	if create then all[key] = all[key] or {} end
	return all[key]
end
function ns.BuySkipped(item)
	local t = skips(false)
	local at = t and t[item]
	if at and time() - at > SKIP_KEEP then t[item], at = nil, nil end
	return at ~= nil
end
function ns.SkipBuy(item, on)   -- on = false: back on the list; no item: all of them back
	local t = skips(true)
	if not t then return end
	if item then t[item] = on ~= false and time() or nil else ns.db.buySkip[ns.CharKey()] = nil end
end
function ns.BuySkips()
	local out = {}
	for item in pairs(skips(false) or {}) do if ns.BuySkipped(item) then out[#out + 1] = item end end
	table.sort(out)
	return out
end

-- ---------------------------------------------------------------- bought and still in the mail

-- what you bought on the AH and haven't opened a mailbox for since: { how many, what you held then } (2026-12-22, the
-- product review: closing and opening the auction house before the mail offered the same mats again; 2026-12-23: the Gold
-- page did too, and after a /reload both). Yours, for the plan and the stretch
local function mailed(create)
	if not ns.db then return nil end
	if create then ns.db.coming = ns.db.coming or {} end
	local all = ns.db.coming
	if not all then return nil end
	local key = ns.CharKey()
	if create then all[key] = all[key] or {} end
	return all[key]
end
function ns.InMail(item)
	local t = mailed(false)
	local c = t and t[item]
	return c and math.max(0, c[1] - math.max(0, have(item) - c[2])) or 0
end
function ns.NoteInMail(item, qty)
	local n, t = ns.InMail(item), mailed(true)
	if t then t[item] = { qty + n, have(item) } end
end
function ns.MailOpened()
	if ns.db and ns.db.coming then ns.db.coming[ns.CharKey()] = nil end
end
