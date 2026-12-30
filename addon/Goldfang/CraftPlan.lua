-- A profession's climb worked out in the game, for a player without the companion (2026-12-29, the owner: "yes start on
-- the profession plans without the companion"): what to craft next, how many and what it costs, from your own auction house
-- scans, else the region's prices this version came with. The same plan the companion makes (wowgold.profplan), in the same
-- shape, so every screen that shows one shows this one too: the Professions tab, the panel beside the profession window,
-- the crafting page, the Buy tab, and what's kept off the Post tab. ns.ProfPlans(me) is the one way to either.
--
-- The recipes are CraftData.lua's (tools/craft_data.py). The planner is kept as text till it's first asked for
-- (ns.LaterFile), and works SLICE ms a frame, never in a fight: a climb of 300 points takes some 0.1-0.3 s in all.
local _, ns = ...

local SLICE = 0.8              -- (ms a frame)
local FIRST = 8                -- (seconds after you log in or a loading screen: there's enough going on then)
local OLD = 3600               -- (worked out again after this long, for what you hold by then)
local SCAN_KEEP = 3 * 86400    -- (your own scan's price counts this long; then the region's)
local SELL_KEEP = 2 * 86400    -- (crafts to sell only go by a scan this fresh: a region's price isn't your auction house's)
local COMPARE_KEEP = 12 * 3600
local FEW = 10                 -- (an auction or two at under half the region's price isn't what a stack costs)

local own = {}                 -- { [profession] = plan }: a new table each time one's done, so what's kept by it is dropped
local info = {}                -- { [profession] = { t, cap, level, scan, news } }: what each was worked out from
local sell, compare, wanted     -- (the crafts that sell; the professions side by side, once their page asks)
local job, readyAt, whose
local screens = {}              -- (to draw again once everything due is done, one a frame: all at once took 11 ms)
local LOOK, lookedAt = 2, -1e9   -- (seconds between looks at whether one's due: this is asked at every cast)

local function scanTime()
	local l = ns.LastScan and ns.LastScan()
	return l and l.t or 0
end

-- what the auction house asks for one: your own scan's, else the region's. { price, yours, listed }
local function asked(item)
	local p, at, q = ns.Live(item)
	local pi = ns.PriceInfo(item)
	local region = pi and pi.price
	if p and time() - (at or 0) <= SCAN_KEEP and not (region and q and q < FEW and p < region / 2) then return p, true, q or 0 end
	return region, false, 0
end
local function capped(item, v) return v and ns.WorthCap and ns.WorthCap(item, v) or v end

-- what the planner asks of the game
local function world(prof, live)
	local me = ns.PlayerName()
	local W = { prof = prof, me = me, drops = true, rank = live.rank, max = live.max, level = UnitLevel and UnitLevel("player") or 1, side = ns.Side() or "H",
		profs = {}, alts = {}, deposit = 0.2, yours = 0, region = 0 }
	for p, l in pairs(ns.LiveProfessions()) do W.profs[p] = l.rank or 0 end
	-- (a price asked once a plan: the counts say whose prices it went by)
	local prices = {}
	local function price(item)
		local x = prices[item]
		if x == nil then
			local p, yours, q = asked(item)
			x = p and { capped(item, p), yours, q } or false
			prices[item] = x
			if x then
				local k = yours and "yours" or "region"
				W[k] = W[k] + 1
			end
		end
		return x or nil
	end
	function W.price(item) local x = price(item); return x and x[1] end
	function W.listed(item) local x = price(item); return x and x[2] and x[3] or 0 end
	function W.sale(item)   -- (what one sells for: the lower of your auction house's and the region's)
		local x, pi = price(item), ns.PriceInfo(item)
		local s = pi and capped(item, pi.sale or pi.price)
		return x and math.min(x[1], s or x[1]) or nil
	end
	function W.perDay(item) local pi = ns.PriceInfo(item); return pi and pi.spd or 0 end
	function W.held(item) return C_Item.GetItemCount(item, true, false, true, true) or 0 end
	W.known = ns.KnowsRecipe
	W.minute = ns.MinuteWorth and ns.MinuteWorth(W.level) or 0
	-- (your other characters' bags and bank, as Holdings.lua saw them)
	for key, h in pairs(ns.db and ns.db.held or {}) do
		local who = type(key) == "string" and key:match("^(.-) %- ") or key
		if type(h) == "table" and who ~= me and ns.CanMail(who) then
			for _, part in ipairs({ "bags", "bank" }) do
				for item, n in pairs(h[part] or {}) do
					n = n - (h[part .. "Bound"] and h[part .. "Bound"][item] or 0)
					if n > 0 then
						W.alts[item] = W.alts[item] or {}
						W.alts[item][who] = (W.alts[item][who] or 0) + n
					end
				end
			end
		end
	end
	return W
end

-- does this have to be worked out (again)? prof: a profession, "sell" or "compare"
local function due(prof, live)
	local pl, i = own[prof], info[prof]
	if not i or i.scan ~= scanTime() then return true end
	if prof == "compare" then return time() - i.t > COMPARE_KEEP end
	if i.cap ~= live.max or i.level ~= (UnitLevel and UnitLevel("player") or 1) or i.news ~= (ns.recipesNew or 0) then return true end
	if pl and (live.rank or 0) >= (pl.to or 0) and (pl.to or 0) > (pl.from or 0) then return true end
	return time() - i.t > OLD
end

local function finish(prof, live, got)
	if got then got.at = time() end
	if prof == "sell" then sell = got
	elseif prof == "compare" then compare = got
	else
		local new = {}
		for p, x in pairs(own) do new[p] = x end
		new[prof] = got
		own = new
	end
	info[prof] = { t = time(), cap = live.max, level = UnitLevel and UnitLevel("player") or 1, scan = scanTime(), news = ns.recipesNew or 0 }
	if ns.CraftKeepReset then ns.CraftKeepReset() end
	if ns.BuyOffersReset then ns.BuyOffersReset() end
	if ns.BagsForAHReset then ns.BagsForAHReset() end
	screens = { "ProfCoachRefresh", "RefreshTracker", "RefreshPlan" }
end

-- the next one due (the one you're looking at before the others, then the crafts that sell, then the comparison)
local NONE = { rank = 1, max = 0 }
local function nextDue()
	local L, pick, crafts = ns.LiveProfessions(), nil, false
	for prof, live in pairs(L) do
		if (live.max or 0) > 0 and ns.craftData.ranks[prof] then
			crafts = true
			if not (ns.GATHER_ONLY and ns.GATHER_ONLY[prof]) and due(prof, live)
					and (not pick or prof == ns.craftFocus or (prof < pick and pick ~= ns.craftFocus)) then pick = prof end
		end
	end
	if pick then return pick, L[pick] end
	if crafts and time() - scanTime() <= SELL_KEEP and due("sell", NONE) then return "sell", NONE end
	if wanted and time() - wanted < 60 and due("compare", NONE) then return "compare", NONE end
end

local runner = CreateFrame("Frame", "GoldfangCraftPlan")
runner:Hide()
local function start()
	local prof, live = nextDue()
	if not prof then
		job = nil
		if #screens > 0 then runner:Show() else runner:Hide() end
		return
	end
	live = { rank = live.rank, max = live.max }
	local j = { prof = prof, live = live, ends = 0 }
	j.co = coroutine.create(function()
		local clock = debugprofilestop
		local n = 0
		local function rest()   -- (the clock read every few looks)
			n = n + 1
			if n % 8 == 0 and clock and clock() >= j.ends then coroutine.yield() end
		end
		local W = world(prof, live)
		if prof == "sell" then j.plan = ns.CraftSellWork(W, rest) return end
		if prof == "compare" then
			local rows = ns.CraftCompareWork(W, rest)
			j.plan = { own = true, rows = rows, yours = W.yours, region = W.region }
			return
		end
		W.prev = {}
		for _, m in ipairs(own[prof] and own[prof].milestones or {}) do for _, s in ipairs(m.steps) do W.prev[s.spell] = true end end
		j.plan = ns.CraftPlanWork(W, rest)
	end)
	job = j
	runner:Show()
end
runner:SetScript("OnUpdate", function()
	if InCombatLockdown and InCombatLockdown() then return end
	if not job then
		local k = table.remove(screens)
		if k and ns[k] then pcall(ns[k]) end
		if #screens == 0 and not job then runner:Hide() end
		return
	end
	job.ends = (debugprofilestop and debugprofilestop() or 0) + SLICE
	local ok, err = coroutine.resume(job.co)
	if ok and coroutine.status(job.co) ~= "dead" then return end
	local j = job
	job = nil
	if not ok and ns.NoteError then pcall(ns.NoteError, tostring(err)) end
	ns.craftPlanError = not ok and tostring(err) or nil   -- (tests)
	finish(j.prof, j.live, j.plan)   -- (one that couldn't be worked out isn't tried again till something changes)
	start()
end)

-- this character's climbs worked out here: { [profession] = plan }, and the work started when one's due
local function mine(me)
	if me ~= ns.PlayerName() or not ns.craftData or not ns.db then return nil end
	if whose ~= me then own, info, whose, job, sell, compare = {}, {}, me, nil, nil, nil end
	local now = GetTime and GetTime() or 0
	if not job and now >= (readyAt or math.huge) and (now - lookedAt >= LOOK or now < lookedAt) then
		lookedAt = now
		start()
	end
	return own
end

-- a character's climbs by profession: the companion's, or without it the ones worked out here (yours only). nil: none
function ns.ProfPlans(me)
	if not me then return nil end
	local plan = ns.data and ns.data.plan
	if plan then return plan.profPlans and plan.profPlans[me] or nil end
	return mine(me)
end
-- the crafts that sell, for the gold plan (ns.BuildPlan): { crafts, alts, own }, the companion's plan or, without it, the ones
-- worked out here from a scan of yours no older than SELL_KEEP; nil: none yet, or no such scan
function ns.CraftSource()
	local plan = ns.data and ns.data.plan
	if plan then return plan end
	mine(ns.PlayerName())
	return sell and time() - scanTime() <= SELL_KEEP and sell or nil
end
-- every profession from 1 to 300 side by side: { rows, at }, worked out once it's asked for. nil: not yet
function ns.ProfCompare()
	local plan = ns.data and ns.data.plan
	if plan then return plan.profCompare end
	wanted = time()   -- (only while its page is up)
	mine(ns.PlayerName())
	return compare
end
-- being worked out now (the pages say so rather than that there's none)
function ns.ProfPlanning(prof)
	if ns.data and ns.data.plan then return false end
	return info[prof] == nil and ns.craftData ~= nil and ns.craftData.ranks[prof] ~= nil
end
-- why there's no plan to show for one: it's being worked out, or there's none to be had
function ns.CraftPlanWords(prof)
	if ns.ProfPlanning(prof) then return "Working out the cheapest way to level it. It takes a few seconds." end
	return "There's no plan for this one."
end
-- why there are no crafts to sell yet, for a player without the companion; nil: there are, or none of your recipes pays
function ns.CraftSellWords()
	if ns.CraftSource() then return nil end
	if time() - scanTime() > SELL_KEEP then
		return "Click Scan prices on Goldfang's panel at an auction house, and the recipes you know that sell for a profit there are " ..
			"listed here for the next two days."
	end
	return info.sell and "There are no crafts to sell to show." or "Working out which of your recipes sell for a profit. It takes a few seconds."
end
-- whose prices a climb worked out here goes by: { text, tip }, or nil with the companion's
function ns.ProfPlanPrices(pl)
	if not (pl and pl.own) then return nil end
	local scanned = pl.yours > pl.region
	if scanned then return "At the prices of your own auction house scans", nil end
	local age = ns.PricesAgeWords and ns.PricesAgeWords()
	return "At your region's average prices" .. (age and " from " .. age or ""), "Click Scan prices on Goldfang's panel at an auction " ..
		"house, and the plan goes by that one's prices and the recipes for sale there."
end

local ev = CreateFrame("Frame")
pcall(ev.RegisterEvent, ev, "PLAYER_ENTERING_WORLD")
ev:SetScript("OnEvent", function()
	if ns.data and ns.data.plan then ns.craftData = nil; ev:UnregisterEvent("PLAYER_ENTERING_WORLD"); return end   -- (the companion's: not needed)
	readyAt = GetTime() + FIRST
end)

ns.LaterFile("CraftPlan", "CraftPlanWork CraftBook CraftCompareWork CraftSellWork", [==[
local _, ns = ...
local D = ns.craftData
local ABSORB, HORIZON, WEEK_MAKE = 0.10, 7, 70
local MILESTONES = { [125] = true, [150] = true, [200] = true, [225] = true, [250] = true, [300] = true }
local COMMON, MIN_SPD = 10, 0.5
local SAVE_SHARE, SAVE_MIN, STOCK_RATIO, EFFORT, SURE, STICK = 0.25, 500, 3, 3, 0.85, 0.2
local TRIP_MINS, TRIP_POINTS, LATER_POINTS, LATER_LEFT = 12, 25, 50, 10
local EARN_PROFIT, EARN_RETURN, EARN_LIMIT, UNUSED_LIMIT = 500, 0.2, 8, 8
local DROP_BEHIND, DROP_AHEAD, KEEP_LIMIT = 3, 8, 8
local floor, ceil, min, max, huge = math.floor, math.ceil, math.min, math.max, math.huge
local byte = string.byte

local function num(s, i, w)
	local n = 0
	for k = i, i + w - 1 do
		local b = byte(s, k)
		n = n * 90 + b - (b > 93 and 37 or 35)
	end
	return n
end
local function trunc(x) return x < 0 and ceil(x) or floor(x) end
local function up(x) return ceil(x - 1e-9) end

-- (a name comes from the game when it has it, else when it's asked for)
local NAMED = { __index = function(t, k)
	if k ~= "name" then return nil end
	local n = t.item and ns.ItemName(t.item)
	return n and not n:match("^item %d+$") and n or nil
end }
local function named(t) t.name = NAMED.__index(t, "name"); return setmetatable(t, NAMED) end

local items, vbuy, vsell = {}, {}, {}
for i = 0, #D.items / 9 - 1 do
	local id, b, s = num(D.items, i * 9 + 1, 3), num(D.items, i * 9 + 4, 3), num(D.items, i * 9 + 7, 3)
	items[i + 1] = id
	vbuy[id], vsell[id] = b > 0 and b or nil, s
end
local places
local function placesAt(n)
	if not places then
		places = {}
		for line in D.places:gmatch("([^\n]*)\n") do places[#places + 1] = line end
	end
	local out = {}
	for map, x, y, lvl, who in (places[n + 1] or ""):gmatch("(%d+),([%d%.]+),([%d%.]+),(%d*),([^;]*)") do
		out[#out + 1] = { map = tonumber(map), x = tonumber(x), y = tonumber(y), lvl = tonumber(lvl), who = who ~= "" and who or nil }
	end
	return #out > 0 and out or nil
end

-- a profession's recipes as the data has them: { { sp, item, q, vendor, th = { orange, yellow, green, gray }, reag = { { item, n } },
-- trainer = { fee, skill, sides }, recipe = { item, skill, price, side, places, always } , hours, shared, free }, ... }
function ns.CraftBook(prof, side)
	local s, i, out = D.recipes[prof] or "", 1, {}
	local function get(w) i = i + w; return num(s, i - w, w) end
	while i <= #s do
		local r = { sp = get(4), item = get(3), vendor = get(3), reag = {} }
		if (vsell[r.item] or 0) == 0 then vsell[r.item] = r.vendor end
		local kind = get(1)
		r.only = kind >= 32 or nil   -- (nobody to learn it from that can be counted on: for who knows it already)
		kind = kind % 32
		local w = kind >= 16 and 2 or 1
		kind = kind % 16
		r.q = get(w)
		local th = { get(2) }
		for n = 2, 4 do th[n] = th[n - 1] + get(w) end
		r.th = th
		if kind % 8 >= 4 then r.hours = get(2) end
		r.shared = kind >= 8 or nil
		r.free = not r.only and kind % 4 == 0 or nil
		if kind % 2 == 1 then r.trainer = { get(3), get(2), get(1) } end
		if kind % 4 >= 2 then
			local x = { item = get(3), skill = get(2), price = get(3), side = get(1) }
			local h, a, always = get(2), get(2), get(1)
			x.places = placesAt(side == "A" and a or h)
			x.always = (side == "A" and floor(always / 3) or always) % 3   -- (0: nobody known, 1: a few at a time, 2: always)
			r.recipe = x
		end
		for _ = 1, get(1) do r.reag[#r.reag + 1] = { items[get(2)], get(w) } end
		out[#out + 1] = r
	end
	return out
end

-- what one brings in when you make it to sell: the auction house's after its cut and a deposit lost on the way (a share of
-- the vendor price), or a vendor's
local function brings(sale, vendor, deposit)
	return max(sale * (ns.AH_KEEP or 0.95) - (deposit or 0) * vendor, vendor)
end
-- who drops what Cooking uses: { [item] = { { npc, name, min, max, zone }, ... } }, the lowest level first
local function dropRows(rest)
	local s, i, out = D.drops or "", 1, {}
	local function get(w) i = i + w; return num(s, i - w, w) end
	while i <= #s do
		local item, rows = get(3), {}
		for _ = 1, get(1) do
			local n = ns.QNpc and ns.QNpc(get(3))
			if n and n.min and n.zone then rows[#rows + 1] = { name = n.name, min = n.min, max = n.max or n.min, zone = n.zone } end
			rest()
		end
		if #rows > 0 then out[item] = rows end
	end
	return out
end

local function chance(th, skill)
	if skill >= th[4] then return 0 end
	return skill < th[2] and 1 or (th[4] - skill) / (th[4] - th[2])
end

local function rankList(prof, side)
	local h, a = (D.ranks[prof] or "|"):match("^([^|]*)|(.*)$")
	local out = {}
	for cap, fee, skill, level, how, ref in ((side == "A" and a ~= "=" and a or h) .. ";"):gmatch("(%d+),(%d+),(%d+),(%d+),(%a+),(%d*);") do
		out[#out + 1] = { cap = tonumber(cap), fee = tonumber(fee), skill = tonumber(skill), level = tonumber(level), how = how, ref = tonumber(ref) }
	end
	return out
end

-- one pass. credit: { item = how many the climb uses of a mat it makes itself }
local function climb(W, credit, rest)
	local prof, level, target = W.prof, W.level, W.target or 300   -- (level nil: no level's asked for, the comparison's)
	local KEEP = ns.AH_KEEP or 0.95
	local alts = W.alts
	local prev, changed = W.prev or {}, nil
	local function buy(i) return vbuy[i] or W.price(i) end
	local function sale(i)
		local s = W.sale(i)
		return s and min(s, vbuy[i] or s)
	end
	local function net(p, vendor) return max(p and p * KEEP or 0, vendor or 0) end
	local held0 = {}
	local function stock(i) if not held0[i] then held0[i] = W.held(i) end; return held0[i] end
	local function owned(i)
		local n = stock(i)
		for _, q in pairs(alts[i] or {}) do n = n + q end
		return n
	end
	local trip = TRIP_MINS * (W.minute or 0)
	-- a meat that mobs about your level drop is "on your way": kept as you go, so it costs what a vendor would give for it
	-- to buy, and what it sells for to use
	local drops, onWay = W.drops and prof == "Cooking" and dropRows(rest) or {}, {}
	local function near(x) return not level or (x.max >= level - DROP_BEHIND and x.min <= level + DROP_AHEAD) end
	for i, rows in pairs(drops) do
		for _, x in ipairs(rows) do if near(x) then onWay[i] = true end end
	end
	local function costOf(i)
		if not onWay[i] or vbuy[i] then return buy(i) end
		local c, v = sale(i), vsell[i] or 0
		return c and min(c, v) or v
	end
	local function worthOf(i)
		if not onWay[i] or vbuy[i] then return buy(i) end
		local s, v = sale(i), vsell[i] or 0
		return max(costOf(i), min(s and W.perDay(i) >= 1 and max(v, s * KEEP) or v, buy(i) or huge))
	end

	local list, recipes, known = {}, {}, {}
	local data = ns.CraftBook(prof, W.side)
	for _, d in ipairs(data) do
		rest()
		local sp = d.sp
		if d.free or W.known(sp) then known[sp] = true end
		local cost = 0
		for _, x in ipairs(d.reag) do
			local c = worthOf(x[1])
			cost = cost and c and cost + c * x[2]
		end
		if cost then
			local r = { sp = sp, item = d.item, q = d.q, cost = cost, sale = sale(d.item), vendor = d.vendor, th = d.th, reag = d.reag,
				hours = d.hours, shared = d.shared, spd = W.perDay(d.item) }
			r.absorb = floor(r.spd * ABSORB * HORIZON)
			local bit = W.side == "A" and 2 or 1
			local t, x = d.trainer, d.recipe
			if t and (known[sp] or t[3] % (bit * 2) >= bit) then
				r.fee, r.req, r.away = t[1], t[2], t[3] % (bit * 8) >= bit * 4
			end
			if not r.fee and not known[sp] and x then
				local mine, listed = stock(x.item) > 0, W.listed(x.item)
				local common = listed >= COMMON
				local otherSide = x.side ~= 0 and x.side ~= bit
				if x.price > 0 and not (x.always == 1 and common and not mine) and not otherSide then
					r.fee, r.req, r.rare = x.price, x.skill, x.always == 1 and not mine
					r.scroll = { item = x.item, where = "vendor", places = x.places, open = x.always ~= 1 or nil }
					local city = W.side == "A" and { [1453] = true, [1455] = true, [1457] = true } or { [1454] = true, [1456] = true, [1458] = true }
					local near = not x.places or mine
					for _, p in ipairs(x.places or {}) do near = near or city[p.map] end
					r.away = not near
				else
					local p = W.price(x.item)
					if p and (listed > 0 or W.perDay(x.item) >= MIN_SPD) then
						r.fee, r.req, r.rare = p, x.skill, not mine and not common
						r.scroll = { item = x.item, where = "ah", open = common or nil }
					elseif mine then
						r.fee, r.req, r.scroll = 1, x.skill, { item = x.item, where = "ah" }
					end
				end
			end
			if not r.fee and not known[sp] and D.inside[sp] and t then r.fee, r.req, r.rare, r.inside = t[1], t[2], true, D.inside[sp] end
			recipes[sp] = r
			list[#list + 1] = r
		end
	end

	-- mats you can make: your other professions' recipes first (a miner's bars), then this one's own
	local makers = {}
	local function makes(p, rows)
		for _, d in ipairs(rows) do
			if not makers[d.item] and (d.free or W.known(d.sp)) then makers[d.item] = { p, d.reag, d.q, d.sp } end
		end
	end
	local others = {}
	for p in pairs(W.profs) do if p ~= prof and D.recipes[p] then others[#others + 1] = p end end
	table.sort(others)
	for _, p in ipairs(others) do makes(p, ns.CraftBook(p, W.side)); rest() end
	makes(prof, data)

	local function addTo(chain, more)
		for _, c in ipairs(more) do
			local dup = false
			for _, x in ipairs(chain) do dup = dup or x == c end
			if not dup then chain[#chain + 1] = c end
		end
	end
	-- the cheapest way to get one: cost, { item to buy = how many }, { items made, in order }
	local function route(i, depth)
		local direct, m = buy(i), makers[i]
		local cost, get, crafts = direct, { [i] = 1 }, {}
		if m and depth <= 2 then
			local c, leaves, cr = 0, {}, {}
			for _, x in ipairs(m[2]) do
				local rc, rl, rcr = route(x[1], depth + 1)
				if not rc then return direct, get, crafts end
				c = c + rc * x[2]
				for k, v in pairs(rl) do leaves[k] = (leaves[k] or 0) + v * x[2] / m[3] end
				addTo(cr, rcr)
			end
			c = c / m[3]
			if not cost or c < cost - 1e-9 then
				cr[#cr + 1] = i
				return c, leaves, cr
			end
		end
		return cost, get, crafts
	end
	-- what you'd make, inputs first, to make it from what you own; all the way down, whatever you hold (full)
	local function chainOf(i, depth, full)
		local m, chain = makers[i], {}
		if not m or depth > 2 then return chain end
		local any = full
		for _, x in ipairs(m[2]) do
			if full or owned(x[1]) <= 0 then addTo(chain, chainOf(x[1], depth + 1, full)) else any = true end
		end
		if any or #chain > 0 then chain[#chain + 1] = i end
		return chain
	end
	-- how many of qty your own stock makes, what selling that stock would bring, and which
	local function ownMakes(i, qty)
		local pool, used = {}, {}
		local function take(j, q)
			pool[j] = pool[j] or owned(j)
			local n = min(pool[j], q)
			pool[j], used[j] = pool[j] - n, (used[j] or 0) + n
			return n
		end
		local function make(j, q, depth)
			local got, m = depth > 0 and take(j, q) or 0, makers[j]
			if got >= q or not m or depth > 2 then return got end
			local crafts = ceil((q - got) / m[3])
			local can = crafts
			for _, x in ipairs(m[2]) do can = min(can, floor(make(x[1], x[2] * crafts, depth + 1) / x[2])) end
			return got + can * m[3]
		end
		local n, value = make(i, qty, 0), 0
		for j, q in pairs(used) do
			value = value + q * (sale(j) or 0) * KEEP
			if q <= 0 or j == i then used[j] = nil end
		end
		return min(n, qty), value, used
	end
	local function recipeRows(chain)
		local out = {}
		for _, c in ipairs(chain) do
			local m, inputs = makers[c], {}
			for _, x in ipairs(m[2]) do inputs[#inputs + 1] = { item = x[1], qty = x[2] } end
			out[#out + 1] = { item = c, out = m[3], spell = m[4], inputs = inputs }
		end
		return out
	end
	local function leavesOf(i)
		local out = {}
		local function down(j, q, depth)
			local m = makers[j]
			if depth > 0 and (not m or depth > 2 or vbuy[j]) then out[j] = (out[j] or 0) + q; return end
			for _, x in ipairs(m[2]) do down(x[1], q * x[2] / m[3], depth + 1) end
		end
		down(i, 1, 0)
		for j in pairs(out) do if not buy(j) then return nil end end
		return out
	end
	local function buyRows(got)
		local out = {}
		for k, v in pairs(got) do out[#out + 1] = named({ item = k, per = v, price = floor(buy(k) + 0.5), vendor = vbuy[k] ~= nil }) end
		table.sort(out, function(a, b) return a.item < b.item end)
		return out
	end
	local function craftRows(chain)
		local out = {}
		for _, c in ipairs(chain) do out[#out + 1] = named({ item = c }) end
		return out
	end

	local ownUsed = {}
	local function matInfo(i, qty)
		local price = buy(i)
		local out = named({ item = i, qty = ceil(qty), vendor = vbuy[i] ~= nil, price = price and floor(price) })
		local cost, get, crafts = route(i, 0)
		if cost and #crafts > 0 then
			out.make = { prof = makers[i][1], cost = floor(cost + 0.5), crafts = craftRows(crafts), recipes = recipeRows(crafts), buy = buyRows(get) }
		elseif makers[i] and not vbuy[i] then
			local chain, full = chainOf(i, 0, false), chainOf(i, 0, true)
			local n, value, uses = 0, 0, {}
			if #chain > 0 then n, value, uses = ownMakes(i, qty) else chain = full end
			if #chain > 0 and (not price or value - n * price <= max(SAVE_MIN, SAVE_SHARE * value)) then
				for k, q in pairs(uses) do ownUsed[k] = (ownUsed[k] or 0) + q end
				out.own = { prof = makers[i][1], n = floor(n), value = floor(value + 0.5), known = true, crafts = craftRows(chain), recipes = recipeRows(chain) }
				local raw = #chain == #full and leavesOf(i)
				if raw then out.own.buy = buyRows(raw) end
			elseif #chain > 0 and n > 0 and next(uses) then
				local j
				for k, q in pairs(uses) do if not j or q > uses[j] or (q == uses[j] and k < j) then j = k end end
				out.buyOver = named({ item = j, qty = floor(uses[j]), each = floor((sale(j) or 0) * KEEP + 0.5) })
			end
		end
		local rows = drops[i]
		if rows then
			local d, seen = { on = onWay[i] or false, mobs = {}, zones = {}, min = rows[1].min, max = 0 }, {}
			for k, x in ipairs(rows) do
				d.max = max(d.max, x.max)
				if k <= 3 then d.mobs[k] = x.name end
				if not seen[x.zone] and #d.zones < 3 then seen[x.zone] = true; d.zones[#d.zones + 1] = x.zone end
			end
			out.drop = d
		end
		return out
	end

	local left = {}
	local function held(i) if not left[i] then left[i] = owned(i) end; return left[i] end
	local function ownValue(i)
		local c, s = worthOf(i), sale(i)
		local v = s and s * KEEP or vsell[i] or 0
		return c and min(c, v) or v
	end
	local function covered(r, ch)
		for _, x in ipairs(r.reag) do if held(x[1]) < x[2] / ch - 1e-9 then return false end end
		return true
	end
	-- a point's crafts: what it costs to choose by (your stock a little under what it'd sell for, so it goes first), what it
	-- costs you, the gold spent
	local function craftCost(r, ch, stocked)
		local choose, worth, spend = 0, 0, 0
		for _, x in ipairs(r.reag) do
			local i, need = x[1], x[2] / ch
			local mine = min(held(i), need)
			local short, v = need - mine, mine > 0 and mine * ownValue(i) or 0
			local bought = short * worthOf(i)
			choose = choose + v * (1 - SAVE_SHARE) + bought * (stocked and 1 + SAVE_SHARE or 1)
			worth, spend = worth + v + bought, spend + (onWay[i] and short * costOf(i) or bought)
		end
		return choose, worth, spend
	end
	local made = {}
	local function ahItems(r, ch)
		if net(r.sale) <= r.vendor then return 0 end
		return max(0, min(r.q / ch, r.absorb - (made[r.sp] or 0) * r.q))
	end

	local ranks = rankList(prof, W.side)
	local skill, cap, from = W.rank, W.max, W.rank
	local runs, segMats, crafts, used, seg = {}, {}, {}, {}, {}
	local creditLeft, selfMade = {}, {}
	for i, q in pairs(credit or {}) do creditLeft[i] = q end
	local matsNow, firstCap = {}, nil
	local capital, total = 0, 0
	local training, stop, milestones = {}, nil, {}
	local startKnown = {}
	for sp in pairs(known) do startKnown[sp] = true end

	local function scrollInfo(r) return r.scroll and named({ item = r.scroll.item, where = r.scroll.where, places = r.scroll.places, open = r.scroll.open }) or nil end
	local function matRows(t, info, most)
		local out = {}
		for i, q in pairs(t) do
			if q >= 0.5 then out[#out + 1] = info and matInfo(i, q) or named({ item = i, qty = ceil(q), vendor = vbuy[i] ~= nil }) end
		end
		table.sort(out, function(a, b) return a.qty > b.qty or (a.qty == b.qty and a.item < b.item) end)
		for k = #out, (most or huge) + 1, -1 do out[k] = nil end
		return out
	end
	local function closeMilestone()
		local top, steps = {}, {}
		for sp, n in pairs(seg) do top[#top + 1] = { sp = sp, n = n } end
		table.sort(top, function(a, b) return a.n > b.n or (a.n == b.n and a.sp < b.sp) end)
		local topRows = {}
		for k = 1, min(3, #top) do topRows[k] = named({ item = recipes[top[k].sp].item, n = ceil(top[k].n) }) end
		for _, x in ipairs(runs) do
			local r = x.r
			local n, reag = up(x.n), {}
			for k, y in ipairs(r.reag) do reag[k] = named({ item = y[1], qty = y[2] }) end
			steps[#steps + 1] = named({ item = r.item, n = n, from = x.from, to = x.to, spell = r.sp,
				ah = min(n, r.q > 1 and up(x.ah) or floor(x.ah + 0.5)), sale = r.sale and floor(r.sale), vendor = r.vendor, made = r.q,
				learn = floor(x.learn), buy = scrollInfo(r), reagents = reag, later = (x.later or 0) >= 0.5 and floor(x.later + 0.5) or nil,
				yg = { r.th[2], r.th[4] }, req = r.req or r.th[1] })
		end
		local mine = {}
		for i, q in pairs(segMats) do   -- (less what the climb has made of them)
			local use = min(q, selfMade[i] or 0)
			if use > 0 then selfMade[i] = selfMade[i] - use end
			mine[i] = q - use
		end
		milestones[#milestones + 1] = { skill = skill, capital = floor(capital), net = trunc(total), crafts = topRows, steps = steps, mats = matRows(mine, true) }
		seg, runs, segMats = {}, {}, {}
	end

	-- the rare recipe that would carry the climb on from here: named, never a step
	local function gives(r, s)
		return not r.hours and (known[r.sp] or (r.fee and r.req <= s)) and chance(r.th, s) > 0
	end
	local function carryOn(at)
		local best, bestTo
		for _, r in ipairs(list) do
			if r.rare and gives(r, at) then
				local to = at + 1
				local function sure(s)
					for _, o in ipairs(list) do if not o.rare and gives(o, s) then return true end end
				end
				while to < min(target, 300) and gives(r, to) and not sure(to) do to = to + 1 end
				if not best or to > bestTo or (to == bestTo and r.fee < best.fee) then best, bestTo = r, to end
			end
		end
		if not best then return nil end
		local c = scrollInfo(best) or { where = "inside", who = best.inside }
		c.spell, c.makes, c.fee, c.to = best.sp, NAMED.__index({ item = best.item }, "name"), floor(best.fee), bestTo
		return c
	end

	local carry
	local effort = EFFORT * max(1, level or 30)
	while skill < min(target, 300) do
		rest()
		if skill >= cap then
			local nx
			for _, r in ipairs(ranks) do if r.cap > cap then nx = r; break end end
			if not nx then stop = "no higher rank to train"; break end
			if level and level < nx.level then stop = string.format("the next rank (to %d) needs level %d", nx.cap, nx.level); break end
			local t = { cap = nx.cap, fee = nx.fee, level = nx.level, skill = nx.skill }
			if nx.how ~= "trainer" then
				t.how = nx.how
				t[nx.how == "book" and "item" or "quest"] = nx.ref
				if nx.how == "book" then t.itemName = NAMED.__index({ item = nx.ref }, "name") end
			end
			training[#training + 1] = t
			capital, total, cap = capital + nx.fee, total + nx.fee, nx.cap
		else
			firstCap = firstCap or cap
			local usable, stocked = {}, false
			for _, r in ipairs(list) do
				if not r.hours and (known[r.sp] or (r.fee and r.req <= skill and not r.rare)) then
					local ch = chance(r.th, skill)
					if ch > 0 then
						usable[#usable + 1] = { r = r, ch = ch }
						stocked = stocked or (known[r.sp] and covered(r, ch))
					end
				end
			end
			local best
			for k, c in ipairs(usable) do
				if k % 6 == 0 then rest() end
				local r, ch = c.r, c.ch
				local share, ah = ahItems(r, ch) * ch / r.q, net(r.sale)
				local back = (share * ah + (1 - share) * r.vendor) * r.q
				local sure = (share * max(ah * SURE, r.vendor) + (1 - share) * r.vendor) * r.q
				local cr = creditLeft[r.item] or 0
				if cr > 0 and r.sale then
					local v = r.sale * min(r.q, cr * ch)
					back, sure = max(back, v), max(sure, v)
				end
				local learn = known[r.sp] and 0 or r.fee
				local n = craftCost(r, ch, stocked) - sure / ch
				local pp = (n > 0 and n or n * ch) + learn + effort / ch
				if learn > 0 and r.away then pp = pp + trip / max(1, min(TRIP_POINTS, r.th[3] - skill)) end
				c.raw = pp
				if prev[r.sp] then pp = pp - STICK * math.abs(pp) end
				c.pp, c.back, c.learn, c.gold = pp, back, learn, pp - effort / ch
				if not best or pp < best.pp then best = c end
			end
			if best then
				-- your stock that goes gray soonest first, where a point from it doesn't cost clearly more than the best other way
				local pick, pickGray, pickPP
				for _, c in ipairs(usable) do
					local r, ch = c.r, c.ch
					local spare = held(r.item) >= 1 and (creditLeft[r.item] or 0) <= 0
					if spare then for _, x in ipairs(r.reag) do if x[1] == r.item then spare = false end end end
					if c.learn == 0 and not spare and covered(r, ch) then
						local pp, alt, ok = c.gold, nil, true
						for _, o in ipairs(usable) do if o ~= c and (not alt or o.gold < alt) then alt = o.gold end end
						if alt and pp > alt then
							local _, worth = craftCost(r, ch)
							local n = huge
							for _, x in ipairs(r.reag) do n = min(n, floor(held(x[1]) / x[2])) end
							local extra = pp - alt
							if extra > SAVE_SHARE * worth and (extra * min(max(0, r.th[4] - skill), n * ch) > SAVE_MIN or pp > STOCK_RATIO * max(alt, 1)) then ok = false end
						end
						if ok and (not pick or r.th[4] < pickGray or (r.th[4] == pickGray and pp < pickPP)) then pick, pickGray, pickPP = c, r.th[4], pp end
					end
				end
				best = pick or best
				-- a mat the climb uses that this profession makes, while it's orange or yellow: made anyway, so its points are free
				local mine
				for _, c in ipairs(usable) do
					if (creditLeft[c.r.item] or 0) > 0 and skill < c.r.th[3] and (not mine or c.pp < mine.pp) then mine = c end
				end
				best = mine or best
			end
			if not best then
				carry = carryOn(skill)
				stop = string.format("no recipe you can be sure to get gives skill-ups at %d%s", skill, carry and "" or " (one from a drop or a quest may be needed)")
				break
			end
			local r, ch, learn = best.r, best.ch, best.learn
			if next(prev) and not changed and #milestones == 0 and not prev[r.sp] then
				local o
				for _, c in ipairs(usable) do if prev[c.r.sp] and (not o or c.raw < o.raw) then o = c end end
				if o then
					changed = { from = NAMED.__index({ item = o.r.item }, "name"), to = NAMED.__index({ item = r.item }, "name"), at = skill,
						pct = o.raw > 0 and best.raw >= 0 and floor(100 * (o.raw - best.raw) / o.raw + 0.5) or nil }
					if not (changed.from and changed.to) then changed = nil end
				end
			end
			local run = runs[#runs]
			if not (run and run.r == r) then
				run = { r = r, from = skill, n = 0, ah = 0, learn = 0 }
				runs[#runs + 1] = run
			end
			run.n, run.to = run.n + 1 / ch, skill + 1
			run.ah = run.ah + ahItems(r, ch) / r.q
			if learn > 0 then
				run.learn = learn
				known[r.sp] = true
				capital, total = capital + learn, total + learn
				training[#training + 1] = { recipe = NAMED.__index({ item = r.item }, "name"), fee = floor(learn), buy = scrollInfo(r) }
			end
			local _, worth, spend = craftCost(r, ch)
			capital, total = capital + spend, total + worth - best.back / ch
			for _, x in ipairs(r.reag) do left[x[1]] = max(0, held(x[1]) - x[2] / ch) end
			if (creditLeft[r.item] or 0) > 0 then
				local got = r.q / ch
				run.later = (run.later or 0) + got
				creditLeft[r.item] = creditLeft[r.item] - got
				left[r.item] = held(r.item) + got
				selfMade[r.item] = (selfMade[r.item] or 0) + got
			end
			made[r.sp] = (made[r.sp] or 0) + 1 / ch
			crafts[r.sp], seg[r.sp] = made[r.sp], (seg[r.sp] or 0) + 1 / ch
			for _, x in ipairs(r.reag) do
				local i, q = x[1], x[2] / ch
				used[i], segMats[i] = (used[i] or 0) + q, (segMats[i] or 0) + q
				if cap == firstCap then matsNow[i] = (matsNow[i] or 0) + q end
			end
			skill = skill + 1
			if MILESTONES[skill] or skill >= min(target, 300) then closeMilestone() end
		end
	end
	if next(seg) then closeMilestone() end

	-- the same climb with every mat bought and everything made sold to a vendor (ns.ProfSaving)
	local usual, knownU = 0, {}
	for _, t in ipairs(training) do if t.cap then usual = usual + t.fee end end
	for sp in pairs(startKnown) do knownU[sp] = true end
	for s = from, skill - 1 do
		rest()
		local best, bpp
		for _, r in ipairs(list) do
			if not r.hours and (knownU[r.sp] or (r.fee and r.req <= s and not r.rare)) then
				local ch = chance(r.th, s)
				if ch > 0 then
					local pp = (r.cost - r.vendor * r.q) / ch + (knownU[r.sp] and 0 or r.fee)
					if not best or pp < bpp then best, bpp = r, pp end
				end
			end
		end
		if not best then usual = nil; break end
		usual, knownU[best.sp] = usual + bpp, true
	end

	local path = {}
	for _, r in ipairs(list) do
		local n = crafts[r.sp]
		if n and n >= 0.5 then path[#path + 1] = named({ item = r.item, n = ceil(n), made = r.q > 1 and r.q or nil }) end
	end
	local out = { own = true, yours = W.yours, region = W.region, char = W.char, prof = prof, from = from, capNow = W.max, to = skill, cap = cap,
		level = level, stop = stop, capital = floor(capital), net = trunc(total), training = training, path = path, mats = matRows(used, false, 10),
		matsNow = matRows(matsNow, false, 10), stretchCap = firstCap, milestones = milestones, changed = changed, carry = carry,
		usual = usual and skill > from and floor(usual + 0.5) or nil }

	-- the drops on your way it uses, by zone: the guide's "As you go: keep"
	for _, m in ipairs(matRows(used)) do
		if onWay[m.item] and #(out.keep or {}) < KEEP_LIMIT then
			local zones = {}
			for _, x in ipairs(drops[m.item]) do
				if near(x) then
					local z = zones[x.zone] or {}
					zones[x.zone] = z
					local dup = #z >= 3
					for _, nm in ipairs(z) do dup = dup or nm == x.name end
					if not dup then z[#z + 1] = x.name end
				end
			end
			out.keep = out.keep or {}
			table.insert(out.keep, named({ item = m.item, need = m.qty, zones = zones }))
		end
	end

	-- the mats of the next stretch this profession makes: the second pass gives their points to the climb
	if not credit then
		local mine, any = {}, false
		for _, d in ipairs(data) do mine[d.item] = true end
		for _, x in ipairs(milestones[1] and milestones[1].mats or {}) do
			if mine[x.item] then out.selfMats = out.selfMats or {}; out.selfMats[x.item] = x.qty end
		end
		if out.selfMats then return out end
	end

	-- what each recipe earns a week
	local earn = {}
	for _, r in ipairs(list) do
		if r.sale and not r.rare and (startKnown[r.sp] or r.fee) then
			local profit = brings(r.sale, r.vendor, W.deposit) * r.q - r.cost
			local week = min(r.spd * ABSORB * 7, WEEK_MAKE * r.q)
			if r.hours then week = min(week, 7 * 24 / r.hours * r.q) end
			if profit >= EARN_PROFIT and profit >= EARN_RETURN * r.cost and week >= 1 then
				local sc = scrollInfo(r)
				if sc then sc.price = floor(r.fee) end
				earn[#earn + 1] = named({ item = r.item, skill = r.req or (r.th[1] > 1 and r.th[1] or r.th[2]), spell = r.sp, cost = floor(r.cost / r.q),
					known = startKnown[r.sp], fee = not startKnown[r.sp] and not sc and r.fee or nil, profit = floor(profit / r.q),
					per_week = floor(week * 10 + 0.5) / 10, weekly = floor(profit * week / r.q), source = (sc or not r.fee) and "recipe" or "trainer",
					cooldown = r.hours and r.hours * 3600 or nil, shared = r.shared, buy = sc })
			end
		end
	end
	table.sort(earn, function(a, b) return a.weekly > b.weekly or (a.weekly == b.weekly and a.spell < b.spell) end)
	local seen
	seen, out.earn = {}, {}
	for _, e in ipairs(earn) do
		if not seen[e.item] and #out.earn < EARN_LIMIT then seen[e.item] = true; out.earn[#out.earn + 1] = e end
	end
	rest()

	-- what the recipes of the next points use, on the climb or not, and from what skill: what you bought is kept for them
	local later = {}
	for _, r in ipairs(list) do
		local has = startKnown[r.sp]
		if not r.rare and (has or r.fee) then
			local at = max(from, r.th[1], not has and r.req or 0)
			if at <= from + LATER_POINTS and r.th[3] - at >= LATER_LEFT then
				local mats = {}
				for _, x in ipairs(r.reag) do mats[#mats + 1] = x[1] end
				for _ = 1, 3 do
					local deeper = {}
					for _, i in ipairs(mats) do
						if not vbuy[i] then later[i] = min(later[i] or at, at) end
						for _, x in ipairs(makers[i] and makers[i][2] or {}) do deeper[#deeper + 1] = x[1] end
					end
					mats = deeper
				end
			end
		end
	end
	if next(later) then out.later = later end

	-- your stock of this profession's reagents the climb leaves
	local unused, asked = {}, {}
	for _, d in ipairs(data) do
		if known[d.sp] then
			for _, x in ipairs(d.reag) do
				local i = x[1]
				local n = not asked[i] and floor(stock(i) - ceil((used[i] or 0) + (ownUsed[i] or 0) - 1e-9)) or 0
				asked[i] = true
				if n > 0 then
					local ah = floor(net(sale(i)))
					unused[#unused + 1] = named({ item = i, qty = n, ah = W.perDay(i) >= 1 and ah > (vsell[i] or 0) and ah or nil, vendor = vsell[i] or 0 })
				end
			end
		end
	end
	if #unused > 0 then
		local function worth(u) return (u.ah or u.vendor) * u.qty end
		table.sort(unused, function(a, b) return worth(a) > worth(b) or (worth(a) == worth(b) and a.item < b.item) end)
		for k = #unused, UNUSED_LIMIT + 1, -1 do unused[k] = nil end
		out.unused = unused
	end

	-- what your other characters hold of the mats, and of what those are made from
	local function alt(i) if alts[i] then out.altStock = out.altStock or {}; out.altStock[i] = alts[i] end end
	for _, m in ipairs(milestones) do
		for _, x in ipairs(m.mats) do
			alt(x.item)
			for _, way in ipairs({ x.own or false, x.make or false }) do
				for _, r in ipairs(way and way.recipes or {}) do for _, j in ipairs(r.inputs) do alt(j.item) end end
			end
		end
	end
	return out
end

-- a profession's climb from W (world(), above); rest: called often, to give the frame back
function ns.CraftPlanWork(W, rest)
	rest = rest or function() end
	local first = climb(W, nil, rest)
	if first.selfMats then first = climb(W, first.selfMats, rest) end
	places = nil   -- (read again for the next one)
	return first
end

-- every profession from 1 to 300 for a new character, at the prices W has: which to pick (profplan.compare). Rows as the
-- companion's plan.profCompare, the cheapest first
function ns.CraftCompareWork(W, rest)
	local rows = {}
	local function none() return 0 end
	for _, prof in ipairs({ "Alchemy", "Blacksmithing", "Cooking", "Enchanting", "Engineering", "First Aid", "Leatherworking", "Tailoring" }) do
		local pl = ns.CraftPlanWork({ prof = prof, rank = 1, max = 75, side = W.side, profs = { [prof] = 1 }, alts = {}, yours = 0, region = 0,
			minute = ns.MinuteWorth and ns.MinuteWorth(30) or 0, price = W.price, sale = W.sale, listed = W.listed, perDay = W.perDay,
			held = none, known = function() return false end }, rest)
		if pl.to > 1 then
			local r = { prof = prof, net = pl.net, capital = pl.capital, usual = pl.usual, train = 0, recipes = 0, crafts = 0, to = pl.to,
				stop = pl.stop, carry = pl.carry, mats = {}, earn = { pl.earn[1] } }
			for _, t in ipairs(pl.training) do
				local k = t.cap and "train" or "recipes"
				r[k] = r[k] + (t.fee or 0)
			end
			for _, x in ipairs(pl.path) do r.crafts = r.crafts + x.n end
			for k = 1, min(3, #pl.mats) do r.mats[k] = pl.mats[k] end
			rows[#rows + 1] = r
		end
	end
	table.sort(rows, function(a, b)
		if (a.to < 300) ~= (b.to < 300) then return a.to >= 300 end
		return a.net < b.net
	end)
	return rows
end

-- the crafts you know that sell for a profit, as the gold plan takes them (Plan.lua's ns.BuildPlan; wowgold.addon's crafts,
-- analytics.crafting_margins): { crafts, alts }. What one sells for is the lower of your scan's price and the region's,
-- less the cut and a lost deposit; only what your auction house has a few of, and the region buys every day.
local SELL_MIN, SELL_BEST, SELL_MOST, SELL_SHARE, SELL_LISTED, SUPPLY_DAYS = 10, 10, 10, 0.05, 2, 14
local MAKE_LOOK, SPIKE = 1.5, 1.25
function ns.CraftSellWork(W, rest)
	local KEEP, books, own = ns.AH_KEEP or 0.95, {}, {}
	local profs = {}
	for p in pairs(W.profs) do if D.recipes[p] then profs[#profs + 1] = p end end
	table.sort(profs)
	local function price(i) return vbuy[i] or W.price(i) end
	for _, p in ipairs(profs) do
		for _, d in ipairs(ns.CraftBook(p, W.side)) do
			rest()
			if not d.hours and (d.free or W.known(d.sp)) then
				-- (what a mat is made from, when that's no more than MAKE_LOOK dearer: the plan weighs it at the prices you check)
				local cost, sum = 0, 0
				for _, x in ipairs(d.reag) do
					local c = price(x[1])
					cost = cost and c and cost + c * x[2]
					sum = cost and sum + c * x[2] * (vbuy[x[1]] and 1 or KEEP)
				end
				if cost then
					books[#books + 1] = { d = d, cost = cost, prof = p }
					local worth = not vbuy[d.item] and W.price(d.item)
					local each = sum / d.q
					if worth and each <= worth * MAKE_LOOK and not (own[d.item] and own[d.item].saves >= worth - each) then
						local x = { spell = d.sp, out = d.q, saves = worth - each, keep = worth - each < 1 or nil, mats = {} }
						for k, y in ipairs(d.reag) do x.mats[k] = { item = y[1], qty = y[2], price = floor(price(y[1])), vendor = vbuy[y[1]] and true or nil } end
						own[d.item] = x
					end
				end
			end
		end
	end
	-- (a bar made of bars: those from their own ore too)
	local function ownOf(i, inside)
		local x = own[i]
		if not x then return nil end
		local out = { spell = x.spell, out = x.out, keep = x.keep, mats = {} }
		for k, m in ipairs(x.mats) do
			local y, loop = { item = m.item, qty = m.qty, price = m.price, vendor = m.vendor }, false
			for _, z in ipairs(own[m.item] and own[m.item].mats or {}) do loop = loop or z.item == i end
			if not inside and not loop then y.own = ownOf(m.item, true) end
			out.mats[k] = y
		end
		return out
	end
	local best = {}
	for _, b in ipairs(books) do
		rest()
		local d = b.d
		local s, spd, listed = not vbuy[d.item] and W.sale(d.item), W.perDay(d.item), W.listed(d.item)
		if s and spd >= 1 and listed > SELL_LISTED and listed <= SUPPLY_DAYS * spd then
			local profit = brings(s, d.vendor, W.deposit) * d.q - b.cost
			if profit >= SELL_MIN then best[#best + 1] = { b = b, profit = profit, spd = spd, score = profit * min(spd, 50) } end
		end
	end
	table.sort(best, function(a, b) return a.score > b.score or (a.score == b.score and a.b.d.sp < b.b.d.sp) end)
	local out, alts = {}, {}
	local function alt(i) alts[i] = W.alts[i] end
	for k = 1, min(SELL_BEST, #best) do
		local x = best[k]
		local d, reag = x.b.d, {}
		for n, y in ipairs(d.reag) do
			local i, p, pi = y[1], floor(price(y[1])), ns.PriceInfo(y[1])
			local u = pi and pi.price
			reag[n] = { item = i, qty = y[2], vendor = vbuy[i] ~= nil, price = p, usual = not vbuy[i] and u and p > SPIKE * u and floor(u) or nil, own = ownOf(i) }
			alt(i)
			for _, m in ipairs(reag[n].own and reag[n].own.mats or {}) do
				alt(m.item)
				for _, z in ipairs(m.own and m.own.mats or {}) do alt(z.item) end
			end
		end
		out[k] = named({ spell = d.sp, item = d.item, profit = floor(x.profit), suggest = min(SELL_MOST, max(1, ceil(floor(x.spd * SELL_SHARE + 0.5) / d.q))),
			who = W.me, reagents = reag, out = d.q > 1 and d.q or nil, cost = floor(x.b.cost), prof = x.b.prof })
	end
	return { own = true, crafts = out, alts = alts }
end
]==])
