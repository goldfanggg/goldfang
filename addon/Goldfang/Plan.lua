-- Goldfang "today's plan" window: a budgeted craft plan for the character you're logged in as,
-- a shopping list that fits your gold, mats to mail from alts, and flags from the pipeline.
-- Informational only: you do every craft, purchase, mail and post yourself.
local _, ns = ...
ns.P = ns.P or {}   -- locals the view files share (see Today.lua and the others)
local P = ns.P

local function num(v, d) return type(v) == "number" and v or d end
local GOLD, GREY, GREEN, RED, WHITE = "|cffd4af37", "|cff9d9d9d", "|cff40c040", "|cffe06060", "|cffffffff"
local DEFAULT_RESERVE = 1000   -- 10s kept back for repairs, deposits and vendor bits
local MAKE_SAVES = 0.98       -- a mat's made from bought ones when that costs this share of buying it, or less
-- ... and in a round you've begun, by what the page said: a tenth either way before it changes its mind (Tin Ore bought,
-- "buy Bronze Tube x2" turned into "make" them, with more ore and flux to buy, for 3% less. 2026-12-24, the play review)
local BEGUN_SAVES = { buy = 0.9, make = 1.1 }
-- ... and from what you hold alone, no gold spent: bought only when that's a tenth cheaper (80s of Heavy Grinding Stones
-- to buy with 18 Heavy Stones in the bags, for 3% less than the stones would sell for. 2026-12-24, the play review)
local OWN_SAVES = 1.1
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

-- known by a character who can mail you (2026-11-27, ns.Ruleset: another ruleset's characters can't craft for you;
-- nor the other side's, 2026-12-22, ns.CanMail)
local hereKept = {}   -- (who -> yes or no, while one plan's made: it asks for each craft, each time they're weighed)
local function knownHere(craft)
	local names = craft.who or ""
	if hereKept[names] ~= nil then return hereKept[names] end
	local yes = false
	for who in names:gmatch("[^,]+") do
		if ns.CanMail(strtrim and strtrim(who) or who:match("^%s*(.-)%s*$")) then yes = true break end
	end
	hereKept[names] = yes
	return yes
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
	if ns.BuyOffersReset then ns.BuyOffersReset() end
	if on and ns.SkipBuy then ns.SkipBuy() end   -- (added anew: with what you'd skipped)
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
-- (within a level of the mount, only a little unless you set the share yourself: 2026-12-23, the advice review: a 39 with
-- 80g of the 100g was to put 32g of it into Blacksmithing, which comes back as its crafts sell)
local CRAFT_SHARE, NEAR_SHARE = 1 / 3, 0.05
function ns.CraftShare() return (ns.db and ns.db.settings.craftShare) or CRAFT_SHARE end
function ns.CraftShareNow()
	local share = ns.CraftShare()
	if share >= 1 or not (ns.MountMoney and ns.MountMoney()) then return nil end
	local me = ns.PlayerName and ns.PlayerName()
	if ns.IsBank and me and ns.IsBank(me) then return nil end
	local m = ns.MountProgress and ns.MountProgress()
	local level = UnitLevel and UnitLevel("player") or 1
	if not (m and (level < m.level or m.first)) then return nil end
	local set = share
	if m.level <= 40 and level >= m.level - 1 and not (ns.db and ns.db.settings.craftShare) then share = NEAR_SHARE end
	-- (enough with the quests to come: what's over the mount is free to spend, and no more than that or the share)
	local gold = m.gold or m.have or 0
	if (m.short or 0) <= 0 then
		local over = (m.have or gold) + (m.toCome or 0) - (m.target or 0)
		if gold <= 0 or over >= gold then return nil end
		share = math.max(share, over / gold)
	end
	return share, set   -- (set: the setting, what a batch is kept by; the share itself moves with your gold)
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

-- the companion's prices are too old to buy and craft by: how many days old, or nil (2026-12-22, the product review: 40
-- days after its last run the plan still said what mats to buy, at those prices; flips stop after FLIP_FRESH_HOURS)
local PLAN_DAYS = 3
function ns.PlanOld()
	local at = ns.data and ns.data.plan and ns.data.generated
	local days = at and (time() - at) / 86400
	return days and days > PLAN_DAYS and math.floor(days) or nil
end

-- what the plan's crafts use, and what you'd make that from (the ore for a bar): { [item] = true }, a new table. The
-- vendor panel, the bags and the mail to your bank keep these
function ns.PlanMats()
	local out = {}
	local function add(r)
		out[r.item] = true
		if r.own and ns.KnowsRecipe and ns.KnowsRecipe(r.own.spell) then
			-- (one that sells for more than the bar: only when it's been looked up to buy for this, CheckPrices.lua)
			for _, m in ipairs(r.own.mats) do if not r.own.keep or ns.CheckedCost(m.item, 0, 1) then add(m) end end
		end
	end
	for _, c in ipairs(ns.data and ns.data.plan and ns.data.plan.crafts or {}) do
		for _, r in ipairs(c.reagents or {}) do add(r) end
	end
	return out
end

-- What the crafts you'd buy mats for have to bring in, all of them together, to be worth the shopping. What the mats in
-- your bags make is a click, but not free: ten Heavy Runecloth Bandages at 60 for 2s 20c. (2026-12-22, the
-- owner, sent to buy ten Mud Snappers for a dish that made 16c each: 1s 60c in all; the audit after it found 3 Smoked Bear Meat for 60c, and a Weightstone for 28c)
-- (2026-12-22, the advice review: by what a minute of yours is worth instead, ns.MinuteWorth, which goes up far quicker
-- than your level: a 60 bought, banked, made and crafted for one robe, 33s)
-- (mat: each more kind of mat to buy, or to make first: five of them for one Goblin Rocket Boots, 97s at 60. 2026-12-23)
local CRAFT_MINS = { ah = 1.5, vendor = 0.75, bank = 0.5, bags = 0.25, mat = 0.4, letter = 2.5 }   -- (your time for one kind of craft; from your bags, a click)
local WEIGH_ROUNDS = 4   -- (BuildPlan's weighings)
local STEP_MINS = 1   -- (a step of the plan: the crafts together have to be worth theirs, the crafting's own and what fetches for it)
-- (letter: logging on another character of yours to mail its mats: "Have your alts mail you Iron Bar x20", for ten Iron
-- Struts that made 15s. wowgold.alts' LETTER_MINS. 2026-12-23)
-- copper a minute of play is worth at a level: about what an hour's questing and gathering brings at 1, 10, 20 ... 60
-- (1 to 20 as the hourly rates on the Gold page have questing: ~40s at 8, 50s at 13, 1g 33s at 20. They were 10s, 30s and 1g:
-- "Craft 7 Rough Dynamite, +1s 89c", with a trip to the AH, to a level 10. 2026-12-23)
local HOUR_WORTH = { 3000, 5000, 13000, 25000, 50000, 100000, 200000 }
function ns.MinuteWorth(level)
	level = math.max(1, math.min(60, level or (UnitLevel and UnitLevel("player")) or 1))
	local i = math.min(6, math.floor(level / 10) + 1)
	local a, b = HOUR_WORTH[i], HOUR_WORTH[i + 1]
	return (a + (b - a) * (level / 10 - (i - 1))) / 60
end
-- A round of crafts you've begun stays on the page till it's made, and what you got for it is its own. 2026-12-24, the play
-- review, an evening played one action at a time: each craft made left the rest too small to be worth their steps, so they
-- went from the page (the owner, 2026-12-23: "I created them and then it removed the campfire and mudsnappers"); and 4
-- Coarse Stone bought for a rod were counted for the climb's 24, so the page asked for 4 more, five times over.
-- GoldfangDB.round[character] = { at = when you last did some of it, crafts = { [spell] = true }, items = { [item] = {
-- base = held before, want = asked for, got = come since, bags = in your bags, mat = goes into the crafts } } }
local ROUND_SECS = 30 * 60
-- (not in the first seconds after a login or /reload: the bags aren't read yet, and all in them would be "come since")
local BAGS_IN, upSince = 10, nil
local function bagsIn()   -- (ns.BagsIn)
	local now = GetTime()
	upSince = upSince or now
	return now - upSince >= BAGS_IN
end
ns.BagsIn = bagsIn
local function inBags(item) return C_Item.GetItemCount(item, false, false, false, false) or 0 end
function ns.RoundGoing()
	local r = ns.db and ns.db.round and ns.db.round[ns.CharKey()]
	if not r then return nil end
	for item, x in pairs(bagsIn() and r.items or {}) do
		local n, bags = have(item) + ns.InMail(item), inBags(item)
		x.base = math.min(x.base, n)
		local got = math.min(x.want, n - x.base)
		if got > x.got or (x.fetch and bags > x.bags) then r.at = time() end
		x.got, x.bags = got, bags
	end
	return r.at and time() - r.at < ROUND_SECS and r or nil
end
function ns.RoundShown(p)   -- (the page's crafts, and what it says to get for them)
	if not (ns.db and bagsIn()) then return end
	local r = ns.RoundGoing() or { items = {}, crafts = {} }
	local was = r.crafts
	r.crafts = {}
	local function note(item, qty, mat, fetch, how)
		local x = r.items[item]
		if not x then
			x = { base = have(item) + ns.InMail(item), want = 0, got = 0, bags = inBags(item) }
			r.items[item] = x
		end
		x.want, x.mat, x.fetch, x.how = math.max(x.want, x.got + qty), x.mat or mat, x.fetch or fetch, how or x.how
	end
	for _, e in ipairs(p.crafts) do
		if e.n > 0 and e.c.spell then
			r.crafts[e.c.spell] = (e.bought > 0 or was[e.c.spell] == "buy") and "buy" or true   -- (bought for, or of your own)
			if e.c.item then note(e.c.item, e.n * (e.c.out or 1)) end
		end
	end
	ns.db.round = ns.db.round or {}
	if not next(r.crafts) then ns.db.round[ns.CharKey()] = nil return end
	for _, x in ipairs(p.make) do note(x.item, x.qty, true, nil, "make") end
	for _, x in ipairs(p.buy) do note(x.item, x.qty, true, nil, "buy") end
	for _, list in ipairs({ p.bank, p.post, p.mail }) do
		for _, x in ipairs(list) do note(x.item, 0, nil, true) end
	end
	ns.db.round[ns.CharKey()] = r
end
function ns.BuildPlan(money, me, haveFn, noAlts, small)   -- (small: { [craft] = what buying for it would bring in }, not bought for)
	haveFn = haveFn or have
	if not small then hereKept = {} end
	local d = ns.data
	local plan = { budget = math.max(0, money - ns.Reserve()), crafts = {}, others = {}, buy = {}, mail = {}, make = {}, bank = {}, post = {},
		look = {}, into = {}, spent = 0 }   -- (look: mats weighed both ways, for the price check; into: what a bought one makes)
	if not d or not d.plan then return plan end
	-- (your own, here: what you bought that's still in the mail is yours, and the prices you checked at the auction house
	-- go before the companion's. 2026-12-23, the owner: "why is gold planning things that I can't buy again")
	local here = me == ns.PlayerName()
	local own, alt, start = {}, {}, {}   -- (start: what you hold, before the crafts take any)
	-- (less what the climbs you've added use now: the 2 grinding stones you have were taken off the boots' 16 and off the
	-- rods' 6 as well, so making what both pages said left you 2 short. 2026-12-23)
	local going = here and (small and small.going or not small and ns.RoundGoing()) or nil
	local function got(item)   -- (bought or made for the round you're on: no climb's)
		local x = going and going.items[item]
		return x and x.mat and x.got or 0
	end
	local claimed, first = here and ns.CraftReserved and ns.CraftReserved(me) or {}, {}
	local altHolders = (d.plan.alts or {})
	local function ownLeft(item)
		if own[item] == nil then
			start[item] = haveFn(item)
			local all = start[item] + (here and ns.InMail(item) or 0)
			local its = math.min(all, got(item))
			first[item] = its + math.max(0, all - its - (claimed[item] or 0))
			own[item] = first[item]
		end
		return own[item]
	end
	local function altLeft(item)
		if noAlts then return 0 end
		if alt[item] == nil then
			local n = 0
			for char, q in pairs(altHolders[item] or {}) do
				if char ~= me and ns.CanMail(char) then n = n + q end   -- (2026-11-27: who can mail you, ns.CanMail)
			end
			alt[item] = n
		end
		return alt[item]
	end
	local buyQty, mailQty, makeQty, late, rowOf = {}, {}, {}, {}, {}   -- (late: bars made of bars; rowOf: what's bought, its price)
	local mine = {}
	-- a mat worth making from your own rather than buying (bars from ore: the companion's makes_worth), when you know how
	local canMake = {}
	local function makeOf(r)
		local f = r.own
		if not f or me ~= ns.PlayerName() then return nil end
		if canMake[f.spell] == nil then canMake[f.spell] = ns.KnowsRecipe and ns.KnowsRecipe(f.spell) or false end
		return canMake[f.spell] and f or nil
	end
	-- what one of r of yours is worth to you, when you can make it: what making another costs, not its own price (two Copper
	-- Bolts from your bars aren't worth two bolts' price: with the bars bought, "make a Copper Modulator" turned into "buy
	-- one", as its two bolts from those bars counted at 5s 86c each. 2026-12-24, the play review)
	local function madeWorth(r, depth)
		local f = (depth or 0) < 3 and makeOf(r)
		if not f then return (r.price or 0) * (r.vendor and 1 or ns.AH_KEEP) end
		local sum = 0
		for _, m in ipairs(f.mats) do
			sum = sum + m.qty * math.min((m.price or 0) * (m.vendor and 1 or ns.AH_KEEP), madeWorth(m, (depth or 0) + 1))
		end
		return math.min((r.price or math.huge) * ns.AH_KEEP, sum / (f.out or 1))
	end
	-- one make of r from what's left of yours, its bars from their own ore when there's no bar (Bronze from two ores):
	-- the bars it makes are then yours (used, less than nothing). True, or false with nothing taken
	local function makeOne(r, left, used, made)
		local was, had = {}, {}
		for k, v in pairs(used) do was[k] = v end
		for k, v in pairs(made) do had[k] = v end
		for _, m in ipairs(r.own.mats) do
			if m.own then late[r.item] = true end
			while left(m.item) < m.qty do
				if not (makeOf(m) and makeOne(m, left, used, made)) then
					for k in pairs(used) do used[k] = was[k] end
					for k in pairs(made) do made[k] = had[k] end
					return false
				end
			end
			used[m.item] = (used[m.item] or 0) + m.qty
		end
		local out = r.own.out or 1
		used[r.item], made[r.item] = (used[r.item] or 0) - out, (made[r.item] or 0) + out
		return true
	end
	-- (not to sell what a climb of yours uses: "Craft 10 Bronze Bar" and post them, with 98 to make for Blacksmithing in
	-- the next step. 2026-12-23, the advice review)
	local climb = here and ns.CraftKeep and ns.CraftKeep(me) or {}
	for _, c in ipairs(d.plan.crafts or {}) do
		local kept = c.item and climb[c.item] and ns.BoughtKept(c.item)   -- (not what's only kept since you bought it)
		if c.item and (climb[c.item] or 0) - (kept and kept.qty or 0) > 0 and knows(c, me) then   -- (none: the climb's page makes them)
		elseif knows(c, me) then
			mine[#mine + 1] = { c = c, n = 0, fromOwn = 0, bought = 0 }
		elseif knownHere(c) then
			plan.others[#plan.others + 1] = c
		end
	end

	-- what `qty` more of a mat cost on top of what's planned: at the prices you checked (dearer the more you buy), else the
	-- companion's; and how much of that was checked. nil and why when they can't be bought
	local function matCost(r, qty, more)
		if not r.price then return nil end
		if not here or r.vendor then return qty * r.price end
		if ns.BuySkipped(r.item) then return nil, "you left " .. name(r.item) .. " off the Buy tab" end
		local cost, got = ns.CheckedCost(r.item, (buyQty[r.item] or 0) + (more or 0), qty)
		if not cost then return qty * r.price end
		if got < qty then return nil, "not enough " .. name(r.item) .. " listed" end
		return cost
	end
	local function look(r, qty) plan.look[r.item] = plan.look[r.item] or { qty = qty, price = r.price, vendor = r.vendor } end
	-- one more craft of `entry` using sources allowed by `mode` ("own", "alt", "buy"); returns true if done, else false
	-- and, when it's the auction house's doing, why
	local function tryOne(entry, mode)
		-- (what this one craft takes of yours, ore too; makes; takes from your alts; buys. pay: the gold it takes; worth:
		-- that and what your own ore or stone would have sold for)
		local S = { used = {}, made = {}, alt = {}, buy = {}, pay = 0, worth = 0 }
		local over, rows, raws = 0, {}, nil   -- (over: what its mats cost over the companion's prices)
		-- (saved: what making those you hold, or hold the ore of, takes off them, as over has it for those bought. A dagger paid
		-- with its three Tin Ore to buy and not with them in the bags: post the ore, then buy it back. 2026-12-24)
		local saved = 0
		local function left(item) return math.max(0, ownLeft(item) - (S.used[item] or 0)) end
		local function inc(t, item, q) t[item] = (t[item] or 0) + q end
		-- `need` of r: yours, made from yours, your alts', then the cheaper of buying it and buying what goes into it
		-- (2026-12-22, the owner: "why is this saying to buy coarse grinding stone, when it's cheaper to make it and I have
		-- the skill to?"; "tell me to buy copper bars, when ore is cheaper")
		local function get(r, need, depth)
			local n = math.min(need, left(r.item))
			inc(S.used, r.item, n)
			need = need - n
			local f = makeOf(r)
			local begun = going and going.items[r.item]
			while need > 0 and f and not f.keep and not (begun and begun.how == "buy") and makeOne(r, left, S.used, S.made) do
				local got = math.min(need, f.out or 1)
				need, n = need - got, n + got
				inc(S.used, r.item, got)   -- (a spare bar is yours)
			end
			if need > 0 and mode ~= "own" and not r.vendor then
				local a = math.min(need, altLeft(r.item) - (S.alt[r.item] or 0))
				if a > 0 then
					inc(S.alt, r.item, a)
					need, n = need - a, n + a
				end
			end
			if depth > 0 and n > 0 then S.worth = S.worth + n * madeWorth(r) end
			if depth == 0 and n > 0 and f and r.price then saved = saved + n * math.max(0, r.price - madeWorth(r)) end
			if need <= 0 then return true end
			if mode ~= "buy" then return false end
			local at = S.worth
			local direct, why = matCost(r, need, S.buy[r.item])
			if f and depth < 3 and not r.vendor then
				local was = { pay = S.pay, worth = S.worth }
				for _, k in ipairs({ "used", "made", "alt", "buy" }) do
					was[k] = {}
					for item, q in pairs(S[k]) do was[k][item] = q end
				end
				local out = f.out or 1
				local crafts, ok = math.ceil(need / out), true
				for _, m in ipairs(f.mats) do
					ok = ok and get(m, m.qty * crafts, depth + 1)
					if not m.vendor and m.price then look(m, m.qty * crafts) end
				end
				if r.price then look(r, need) end
				if ok and (not direct or S.worth - at < direct * (begun and BEGUN_SAVES[begun.how] or S.pay <= was.pay and OWN_SAVES or MAKE_SAVES)) then
					for _, m in ipairs(f.mats) do if m.own then late[r.item] = true end end
					inc(S.made, r.item, crafts * out)
					inc(S.used, r.item, need - crafts * out)
					if S.pay > was.pay then raws = true end
					for _, m in ipairs(f.mats) do if S.buy[m.item] then plan.into[m.item] = r.item end end
					if depth == 0 then over = over + S.worth - at - need * (r.price or 0) end
					return true
				end
				for k, v in pairs(was) do S[k] = v end
			end
			if not direct then return false, why end
			rows[r.item] = r
			inc(S.buy, r.item, need)
			S.pay, S.worth = S.pay + direct, S.worth + direct
			if depth == 0 then over = over + direct - need * r.price end
			return true
		end
		local c = entry.c
		for _, r in ipairs(c.reagents or {}) do
			local ok, why = get(r, r.qty, 0)
			if not ok then return false, why end
		end
		-- (it has to pay at the prices you checked, one craft at a time: the next one's mats can cost more)
		-- (begun: while it doesn't lose. Its margin was weighed before you bought for it: with the bars for a Bronze Battle Axe
		-- made, a few copper either way and it went from the page, the bars to post. 2026-12-24)
		local margin = going and going.crafts[c.spell] == "buy" and 0 or MIN_BUY_ROI
		if mode == "buy" and (over ~= 0 or entry.seen) and entry.profit - over + saved < margin * math.max(entry.estCost + over - saved, 1) then
			local drop = (c.profit or 0) - entry.profit   -- (what it sells for under the companion's price)
			return false, over > drop and string.format("its mats cost %s more than planned at the prices you checked", ns.Money(over))
				or drop > 0 and "it sells for too little at the prices you checked" or "it doesn't pay at the prices you checked"
		end
		if plan.spent + S.pay > plan.budget then return false end
		for item, q in pairs(S.used) do own[item] = own[item] - q end
		for item, q in pairs(S.made) do inc(makeQty, item, q) end
		for item, q in pairs(S.alt) do
			alt[item] = (alt[item] or 0) - q
			if q > 0 then inc(mailQty, item, q) end
		end
		for item, q in pairs(S.buy) do inc(buyQty, item, q); rowOf[item] = rows[item] or rowOf[item] end
		if raws then entry.raws, plan.makeBought = true, true end
		plan.spent = plan.spent + S.pay
		entry.n = entry.n + 1
		if mode == "own" then entry.fromOwn = entry.fromOwn + 1 elseif S.pay > 0 then entry.bought = entry.bought + 1 end
		return true
	end
	-- `qty` of a mat with none of your own, the cheaper way (tryOne's): its cost, and whether any of it was checked
	local function quote(r, qty, depth)
		local cost, got
		if here and not r.vendor then cost, got = ns.CheckedCost(r.item, 0, qty) end
		local best, seen = (cost and got >= qty) and cost or qty * (r.price or 0), cost ~= nil
		local f = depth < 3 and not r.vendor and makeOf(r)
		if f then
			local sum = 0
			for _, m in ipairs(f.mats) do
				if not (sum and m.price) then sum = nil break end
				local c, s = quote(m, m.qty * qty / (f.out or 1), depth + 1)
				sum, seen = sum + c, seen or s
			end
			if sum and sum < best * MAKE_SAVES then best = sum end
		end
		return best, seen
	end
	-- per-craft cost of buying everything: for the buy order and the "not in budget" hint
	for _, e in ipairs(mine) do
		local full = 0
		local now, seen = 0, false   -- (the same at the prices you checked)
		for _, r in ipairs(e.c.reagents or {}) do
			local cost, checked = quote(r, r.qty, 0)
			full, now, seen = full + r.qty * (r.price or 0), now + cost, seen or checked
		end
		-- what it sells for, when you've checked that too: never more than the companion's price for it
		local out = e.c.out or 1
		local sale = here and ns.CheckedSale(e.c.item, (e.c.suggest or 1) * out)
		local net = (e.c.profit or 0) + (e.c.cost or full)
		e.profit = (e.c.profit or 0) - (sale and math.max(0, net - sale * out * ns.AH_KEEP) or 0)
		-- your own auctions of it keep coming back, so a vendor is where it goes: what that brings. (2026-12-23: "Craft to
		-- sell: 1 Iridescent Hammer", +18s 84c, and "Vendor instead: Iridescent Hammer x1" for less than its mats)
		if here and ns.PostVerdict and ns.PostVerdict(e.c.item) == "vendor" then
			e.profit = math.min(e.profit, (ns.VendorPrice(e.c.item) or 0) * out - (net - (e.c.profit or 0)))
			e.back = e.profit <= 0
		end
		e.seen = seen or sale ~= nil
		e.estCost, e.fullCost, e.gain = full, now, e.profit + full - now
		plan.crafts[#plan.crafts + 1] = e
	end
	-- free sources keep the pipeline's profit x volume order; buying goes by profit per gold spent,
	-- so a small budget is not sunk into one expensive craft
	local byROI = {}
	for i, e in ipairs(mine) do byROI[i] = e end
	table.sort(byROI, function(a, b)
		return a.gain / math.max(a.fullCost, 1) > b.gain / math.max(b.fullCost, 1)
	end)
	-- How many to make. `suggest` is a sensible amount to have on the market, so what you already hold or
	-- have listed counts toward it; and nothing is crafted while the AH sits under its break-even floor.
	for _, e in ipairs(mine) do
		local item = e.c.item
		local held = haveFn(item) + (ns.Listed and ns.Listed(item) or 0)
		-- (in crafts, and a craft can make many: 199 arrows are not one craft of 200 yet)
		e.target = math.max(0, (e.c.suggest or 1) - math.floor(held / math.max(e.c.out or 1, 1)))
		-- (its listings checked: what the amount you'd post sells for says it, not the one cheapest listing)
		if ns.PostOK and ns.PostOK(item) == false and not (here and ns.CheckedCost(item, 0, 1)) then
			e.target, e.skip = 0, "AH price is under break-even right now"
		elseif e.target == 0 then
			e.skip = string.format("you already have %d to sell", held)
		elseif e.back then
			e.target, e.skip = 0, "your auctions of it keep coming back, and a vendor pays less than its mats"
		elseif e.seen and e.profit <= 0 then
			e.target, e.skip = 0, "it sells for too little at the prices you checked"
		end
	end
	for _, mode in ipairs({ "own", "alt", "buy" }) do
		for _, e in ipairs(mode == "buy" and byROI or mine) do
			-- (with prices you checked, each craft is weighed as it's added: tryOne)
			local worthBuying = e.seen or going and going.crafts[e.c.spell] == "buy" and e.gain > 0 or e.gain >= MIN_BUY_ROI * math.max(e.fullCost, 1)
			if small and small[e.c] and (mode == "buy" or small.own and small.own[e.c]) then
				if e.n == 0 and not e.skip then e.skip = string.format("%s in all, not worth the time", ns.Money(small[e.c])) end
			elseif mode ~= "buy" or worthBuying then
				local ok, why = true, nil
				while e.n < e.target and ok do ok, why = tryOne(e, mode) end
				if mode == "buy" and why then e.short = why end   -- (what stopped it, for the Buy tab)
				if mode == "buy" and why and e.n == 0 and not e.skip then e.skip = why end
			elseif e.n == 0 and not e.skip then
				e.skip = string.format("only %d%% return on %s of mats; worth it only with mats you already have",
					math.floor(100 * e.gain / math.max(e.fullCost, 1)), ns.Money(e.fullCost))
			end
		end
	end
	-- what one craft makes to sell goes into another that would buy it, and is made first (2026-12-22, the product review:
	-- "Buy Coarse Grinding Stone x8" beside "Craft 10 Coarse Grinding Stone")
	local by = {}
	for _, e in ipairs(plan.crafts) do
		local item, price = e.c.item, nil
		local use = e.n > 0 and math.min(buyQty[item] or 0, e.n * (e.c.out or 1)) or 0
		for _, o in ipairs(use > 0 and mine or {}) do
			for _, r in ipairs(o.c.reagents or {}) do if r.item == item then price = r.price end end
		end
		e.used = use
		if use > 0 then
			buyQty[item] = buyQty[item] > use and buyQty[item] - use or nil
			plan.spent = math.max(0, plan.spent - use * (price or 0))
		end
		if use > 0 then by[item] = e end
	end
	local order, seen = {}, {}
	local function add(e)
		if seen[e] then return end
		seen[e] = true
		for _, r in ipairs(e.n > 0 and e.c.reagents or {}) do if by[r.item] then add(by[r.item]) end end
		order[#order + 1] = e
	end
	for _, e in ipairs(plan.crafts) do if e.used > 0 then add(e) end end
	for _, e in ipairs(plan.crafts) do add(e) end
	plan.crafts = order
	-- (weighed again each time some are dropped, up to WEIGH_ROUNDS: the gold they leave buys others' mats. 2026-12-23, the
	-- advice review: Fire Goggles for 38s at 60, three kinds of mat to buy, in the plan because a boot went out)
	local round = small and small.round or 0
	if here and round < WEIGH_ROUNDS + 2 then
		local least, drop = ns.MinuteWorth(), nil
		-- (what's in the bank is a trip of its own, unless your goods there are worth one anyway: three crafts came up only
		-- after you'd taken those out. 2026-12-24)
		local trip = small and small.trip
		local function far()
			if trip == nil then
				local _, worth, _, vend = ns.BankToSell({})
				trip = worth + vend >= 3 * least
			end
			return not trip
		end
		for _, e in ipairs(round < WEIGH_ROUNDS and mine or {}) do
			-- (your own mats fetched from the bank for it: the same)
			local fetch, letter = false, false   -- (MinMailValue 0: any letter's worth it)
			for _, r in ipairs(e.n > 0 and (ns.MinMailValue or 0) > 0 and e.c.reagents or {}) do
				letter = letter or ((mailQty[r.item] or 0) > 0 and haveFn(r.item) < e.n * r.qty)
			end
			for _, r in ipairs(e.n > 0 and e.bought == 0 and e.c.reagents or {}) do
				fetch = fetch or (C_Item.GetItemCount(r.item, false, false, false, false) or 0) < math.min(e.n * r.qty, haveFn(r.item))
			end
			fetch = fetch and far()
			local on = going and going.crafts[e.c.spell]   -- (begun: weighed before you started, not again)
			if not on and (e.n > 0 and e.bought == 0) and e.used == 0 and e.n * e.gain < least * (letter and CRAFT_MINS.letter or fetch and CRAFT_MINS.bank or CRAFT_MINS.bags) then
				drop = drop or {}
				drop.own = drop.own or {}
				drop[e.c], drop.own[e.c] = math.max(0, math.floor(e.n * e.gain)), true
			end
			if on ~= "buy" and e.bought > 0 and e.used == 0 then
				local ah, more = e.raws, e.raws and 0 or -CRAFT_MINS.mat
				for _, r in ipairs(e.c.reagents or {}) do
					ah = ah or (buyQty[r.item] ~= nil and not r.vendor)
					if not r.vendor and haveFn(r.item) < e.n * r.qty then more = more + CRAFT_MINS.mat end
				end
				-- (a letter from another character costs its time here too: a maul wasn't worth one with two Weak Flux in the bags,
				-- and was with the flux to buy as well, so the flux was posted and asked for again. 2026-12-24, the play review)
				if e.bought * e.gain < least * ((ah and CRAFT_MINS.ah or CRAFT_MINS.vendor) + math.max(0, more) + (letter and CRAFT_MINS.letter or 0)) then
					drop = drop or {}
					drop[e.c] = math.max(0, math.floor(e.bought * e.gain))
				end
			end
		end
		-- (each worth its click, but all of them together not worth the steps they add: "Craft 10 Coarse Grinding Stone" for
		-- 4s at 39, a step of its own. 2026-12-23, the advice audit; the owner: "sure")
		if not drop and (ns.MinMailValue or 0) > 0 then
			local sum, any, fetch = 0, nil, false
			for _, e in ipairs(mine) do
				if e.n > 0 and not (going and going.crafts[e.c.spell]) then
					any, sum = any or {}, sum + e.n * e.gain
					any[#any + 1] = e
					for _, r in ipairs(e.c.reagents or {}) do
						fetch = fetch or (C_Item.GetItemCount(r.item, false, false, false, false) or 0) < math.min(e.n * r.qty, haveFn(r.item))
					end
				end
			end
			local ah, vend, make = false, false, false
			for item, q in pairs(buyQty) do
				if q > 0 then if rowOf[item] and rowOf[item].vendor then vend = true else ah = true end end
			end
			for _, q in pairs(makeQty) do make = make or q > 0 end
			fetch = fetch and far()
			local steps = 1 + (ah and 1 or 0) + (vend and 1 or 0) + (make and 1 or 0) + (fetch and 1 or 0) + (next(mailQty) and 1 or 0)
			if any and sum < least * STEP_MINS * steps then
				drop = { own = {} }
				for _, e in ipairs(any) do drop[e.c], drop.own[e.c] = math.max(0, math.floor(e.n * e.gain)), true end
			end
		end
		if drop then
			for c, v in pairs(small or {}) do if type(c) == "table" and drop[c] == nil then drop[c] = v end end
			for c in pairs(small and small.own or {}) do drop.own = drop.own or {}; drop.own[c] = true end
			drop.round, drop.going, drop.trip = round + 1, going, trip
			return ns.BuildPlan(money, me, haveFn, noAlts, drop)
		end
	end
	-- of what the crafts take of yours, what isn't in your bags: in the bank, or bought and still in the mail (2026-12-23,
	-- the owner, "Craft 3 Golden Rod" with the three Gold Bars banked: "I think it should be saying to collect gold bars
	-- from bank")
	for item, n in pairs(here and start or {}) do
		local took = first[item] - own[item]
		if took > 0 then
			local held = math.min(took, n)
			local b = held - math.min(held, C_Item.GetItemCount(item, false, false, false, false) or 0)
			if b > 0 then plan.bank[#plan.bank + 1] = { item = item, qty = b } end
			if took > held then plan.post[#plan.post + 1] = { item = item, qty = took - held } end
		end
	end
	table.sort(plan.bank, function(a, b) return a.item < b.item end)
	table.sort(plan.post, function(a, b) return a.item < b.item end)
	-- your stock left after the crafts above (and with what the climbs use now taken off too: free)
	plan.free = function(item) return ownLeft(item) end
	plan.left = function(item) local n = ownLeft(item) return n + start[item] + (here and ns.InMail(item) or 0) - first[item] end
	-- ... and how much of it they use, whatever you've picked up since
	plan.uses = function(item) return first[item] and math.max(0, first[item] - own[item]) or 0 end
	local priceOf = {}
	for _, e in ipairs(mine) do
		local buys
		for _, r in ipairs(e.c.reagents or {}) do priceOf[r.item], buys = r, buys or buyQty[r.item] end
		if not buys and not e.raws and e.bought > 0 then e.bought, e.fed = 0, true end   -- (another craft above makes them)
	end
	for item, q in pairs(buyQty) do
		local r = rowOf[item] or priceOf[item]
		local cost, got
		if here and not r.vendor then cost, got = ns.CheckedCost(item, 0, q) end
		local now = cost and got >= q and cost / q or nil
		plan.buy[#plan.buy + 1] = { item = item, qty = q, price = now or r.price, vendor = r.vendor, usual = not now and r.usual or nil,
			into = plan.into[item] }
	end
	for item, q in pairs(makeQty) do plan.make[#plan.make + 1] = { item = item, qty = q } end
	table.sort(plan.make, function(a, b)   -- (Copper and Tin Bar before Bronze)
		if late[a.item] ~= late[b.item] then return late[b.item] == true end
		return a.item < b.item
	end)
	table.sort(plan.buy, function(a, b) return a.qty * (a.price or 0) > b.qty * (b.price or 0) end)
	for item, q in pairs(mailQty) do
		local holders = {}
		for char, n in pairs(altHolders[item] or {}) do
			if char ~= me and n > 0 and ns.CanMail(char) then holders[#holders + 1] = char end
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
		if value < (ns.MinMailValue or 0) then return ns.BuildPlan(money, me, haveFn, true) end   -- (its small crafts afresh)
	end
	if ns.PlanOld() then   -- (nothing to make or buy at prices this old; what's left still keeps the crafts' mats)
		plan.crafts, plan.others, plan.buy, plan.mail, plan.make, plan.spent = {}, {}, {}, {}, {}, 0
		plan.bank, plan.post = {}, {}
	end
	return plan
end

-- "Copper Bar x22, Bronze Bar x6"
function ns.CountWords(list)
	local t = {}
	for _, x in ipairs(list) do t[#t + 1] = string.format("%s x%d", name(x.item), x.qty) end
	return table.concat(t, ", ")
end
function ns.MakeWords(p) return ns.CountWords(p.make) end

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

-- { [item] = how many the plan has you mail to your other characters } (2026-12-22, the advice review: "Post Wool Cloth
-- x26" above "Mail Wool Cloth x26 to Fenn")
function ns.ForOthers()
	local out, me = {}, ns.PlayerName and ns.PlayerName()
	local ap = me and ns.data and ns.data.plan and ns.data.plan.altPlans and ns.data.plan.altPlans[me]
	for _, x in ipairs(ap and ap.todo or {}) do
		if x.kind == "mail" and x.item and not (x.to and not ns.CanMail(x.to)) then
			out[x.item] = (out[x.item] or 0) + math.max(0, (x.qty or 1) - (ns.Mailed and x.to and ns.Mailed(x.to, x.item) or 0))
		end
	end
	return out
end

-- How many of an item you hold (bags and bank) nothing of yours needs: not the plan's crafts, your climbs or your other
-- characters. (2026-12-22, the advice review: "post your raid mats: Mithril Bar x30" with a climb that needs 38)
-- (nor a hunter's arrows and bullets: 2026-12-23)
local function ownAmmo(item)
	return UnitClass and select(2, UnitClass("player")) == "HUNTER" and C_Item.GetItemInfoInstant
		and select(6, C_Item.GetItemInfoInstant(item)) == 6 or false
end
-- (what's kept and what's to be mailed looked up once for a plan's whole list, the same moment; 2026-12-23, the speed check)
local keptOf, keptIn, keptFor, keptMail
local function keeps(plan)
	local now = GetTime and GetTime() or 0
	if not plan or keptOf ~= plan or keptIn ~= now then
		keptOf, keptIn = plan, now
		keptFor, keptMail = ns.CraftKeep and ns.CraftKeepAfter(ns.PlayerName(), plan) or {}, ns.ForOthers()
	end
	return keptFor, keptMail
end
function ns.SpareOf(item, plan)
	if ownAmmo(item) then return 0 end
	local reserved, mailed = keeps(plan)
	-- (what today's crafts take and what a climb keeps are both off it: of 28 Mageweave Cloth just bought, 7 for a craft and
	-- 21 for Tailoring, 7 were to post again. 2026-12-24, the play review)
	local held = plan and plan.left and math.min(have(item), plan.left(item)) or have(item)
	return math.max(0, math.min(plan and (plan.free or plan.left) and (plan.free or plan.left)(item) or math.huge, held - (reserved[item] or 0) - (mailed[item] or 0)
		- (ns.QuestKeep and ns.QuestKeep(item) or 0)))   -- (and what your quests want)
end

-- ... and how many of those are the ones in your bags: what today's crafts use stays in them first (2026-12-23, the advice
-- review: a Shadowgem taken out of the bank for a craft, then "Vendor instead: Shadowgem x1", two more being in the bank)
function ns.SpareInBags(item, plan, bags)
	local crafts = plan and plan.left and have(item) - plan.left(item) or 0
	-- (and what's to be mailed stays in them too: 30 Stranglekelp posted from the bags with 12 to mail, in the bank)
	local _, mailed = keeps(plan)
	return math.max(0, math.min(bags - math.max(0, crafts) - (mailed[item] or 0), ns.SpareOf(item, plan)))
end

-- What your other characters need that's in your bank, your bags not holding enough: { { item, qty, value }, ... } and
-- its worth. (2026-12-23, the advice review: a bank character told to mail herbs, the bank step not naming them)
function ns.BankToMail(plan)
	local d, out, total = ns.data, {}, 0
	for item, q in pairs(ns.ForOthers()) do
		local bags = C_Item.GetItemCount(item, false, false, false, false) or 0
		local crafts = plan and plan.left and have(item) - plan.left(item) or 0
		crafts = math.max(0, crafts)   -- (today's crafts have theirs first: Today.lua's AltErrandNow)
		local n = math.min(math.min(q, have(item) - crafts) - math.max(0, bags - crafts), have(item) - bags)
		if n > 0 then
			local it = d and d.items and d.items[item]
			out[#out + 1] = { item = item, qty = n }
			total = total + n * (it and it.p or 0)
		end
	end
	table.sort(out, function(a, b) return a.item < b.item end)
	return out, total
end

-- What's in your bank that would sell and nothing of yours needs, as last seen there (Holdings.lua): a list of { item,
-- qty, value (after the AH's cut) } dearest first, and its total. (2026-12-22, the advice review: a bank character with
-- goods worth gold in its bank and not a word of them)
function ns.BankToSell(plan)
	-- (and vend, its total: what a vendor pays as much for. 2026-12-23: 43 Healing Potions, 32s, and not a word of them)
	local d, out, total, vend, vendTotal = ns.data, {}, 0, {}, 0
	local row = ns.db and ns.db.held and ns.db.held[ns.CharKey()]
	for item, seen in pairs(row and row.bank or {}) do
		local it = d and d.items and d.items[item]
		local made = it and it.ns and ns.ForSale(item) or nil   -- (something you'd use: only what you made to sell)
		if it and it.p and (not made or made > 0) then
			local bags = C_Item.GetItemCount(item, false, false, false, false) or 0
			local banked = math.min(seen - (row.bankBound and row.bankBound[item] or 0), have(item) - bags)
			-- (less what of the spare is in your bags already: 16 of 38 Tin Ore taken out, and "take 16" said again, 2026-12-23)
			local spare = math.min(banked, ns.SpareOf(item, plan) - ns.SpareInBags(item, plan, bags))
			if made then spare = math.min(spare, made - math.min(bags, made)) end
			local net = spare > 0 and ns.AHNet(item, it.p) or 0
			local vp = ns.VendorPrice(item) or 0
			if spare > 0 and vp > 0 and (ns.VendorIsBest(item, it.p, spare) or ns.PostVerdict(item) == "vendor") then
				if vp * spare >= 50 then   -- (as SellFromBags: not for a few copper)
					vend[#vend + 1] = { item = item, qty = spare, value = vp * spare }
					vendTotal = vendTotal + vp * spare
				end
			elseif spare > 0 and net and net > vp and not (ns.PostOK and ns.PostOK(item) == false)
				and not ns.RaidHold(item) and not (ns.DipHold and ns.DipHold(item)) and ns.PostVerdict(item) ~= "vendor" then
				out[#out + 1] = { item = item, qty = spare, value = net * spare }
				total = total + net * spare
			end
		end
	end
	local function dear(a, b) return a.value > b.value or (a.value == b.value and a.item < b.item) end
	table.sort(out, dear)
	table.sort(vend, dear)
	return out, total, vend, vendTotal
end

-- Valuable tradable things in your bags that the plan doesn't need: sell them (post them at the AH).
function ns.SellFromBags(plan)
	local d, out = ns.data, {}
	-- bag slots only, unbound only: GetItemCount would include what you're wearing, and bound items can't be posted
	local tradable = ns.TradableBagCounts and ns.TradableBagCounts() or {}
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
		local made = it and it.ns and ns.ForSale(item) or nil   -- (something you'd use: only what you made to sell, Crafting.lua)
		local p = it and (not made or made > 0) and it.p or (not it and fromBags[item])
		local spare = p and ns.SpareInBags(item, plan, bags) or 0   -- (not what your crafting or another character needs)
		if made then spare = math.min(spare, made) end
		if p and spare > 0 and spare * p >= 50 then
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
		local qty = e.n * (e.c.out or 1) - (e.used or 0)   -- (a craft can make many; less what the other crafts take)
		if qty > 0 and it and it.p then
			cands[#cands + 1] = { item = e.c.item, qty = qty, value = qty * it.p, made = qty }   -- (made: still to be crafted)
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
		elseif verdict == "vendor" or c.qty > 0 and c.value > 0 and ns.VendorIsBest(c.item, c.value / c.qty, c.qty) then
			-- (or a vendor gives as much as the AH would after its cut and deposits, as the vendor panel has it: the Gold page
			-- said to post what that panel said to sell. 2026-12-22, the audit)
			-- (not what a quest wants some of: the vendor panel never sells it)
			local n = not c.made and ns.WholeStacks and ns.WholeStacks(c.item, c.qty) or c.qty
			if n < c.qty then c.value, c.qty = c.value * n / c.qty, n end
			if n > 0 and not (ns.QuestNeedsItem and ns.QuestNeedsItem(c.item)) then vendor[#vendor + 1] = c end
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

-- the companion's vendor flips; none by prices over PLAN_DAYS old (ns.PlanOld)
function ns.VendorFlipList()
	return not ns.PlanOld() and ns.data and ns.data.plan and ns.data.plan.vendorFlips or {}
end

-- a vendor flip that waits: one of your characters has it already, to sell first, or the vendor's only one was bought or
-- gone in the last RESTOCK seconds (Classic's vendors: an hour or two for most recipes). (2026-12-23, the advice review:
-- the step stayed after the recipe was bought, and named the same one to every character)
local RESTOCK = 2 * 3600
local NONE = {}
-- (what each character holds, what's up on the AH and what was bought just now, read once for a list of flips: they were gone through for each one,
-- a sixth of the Gold page's refresh at 60; 2026-12-23, the speed check)
local function flipBusy(db, now)
	local busy = {}
	for _, row in pairs(db.held or {}) do
		if type(row) == "table" then
			for i, n in pairs(row.bags or NONE) do if n and n > 0 then busy[i] = true end end
			for i, n in pairs(row.bank or NONE) do if n and n > 0 then busy[i] = true end end
		end
	end
	for _, list in pairs(db.auctions or {}) do
		for _, a in pairs(list) do
			if a.status == "active" and a.item and (not a.expires or a.expires > now) then busy[a.item] = true end
		end
	end
	local p = db.purchases or {}
	for i = #p, 1, -1 do   -- (newest last)
		if now - (p[i].t or 0) > RESTOCK then break end
		if p[i].i then busy[p[i].i] = true end
	end
	return busy
end
function ns.VendorFlipWaits(item, busy)
	local db, now = ns.db or {}, time()
	if item == ns.recipeToLearn or have(item) > 0 or now - (db.vendorOut and db.vendorOut[item] or 0) < RESTOCK then return true end
	return (busy or flipBusy(db, now))[item] == true
end

-- Vendor flips you can afford with `cash` at a vendor in a zone you can reach, best first. A bank character, which
-- stays in its city, only at vendors on the map it's on (2026-12-14, the owner: "on my level 1 bank, says to go to
-- moonglade for a flip?")
function ns.VendorFlips(cash, level)
	local out = {}
	local me = ns.PlayerName and ns.PlayerName()
	local bank = ns.IsBank and me and ns.IsBank(me)
	local here = bank and C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player") or nil
	local busy
	for _, v in ipairs(ns.VendorFlipList()) do
		local ok = false
		for _, w in ipairs(v.where or {}) do
			if bank then ok = ok or (here ~= nil and w.map == here) else ok = ok or reachable(w, level) end
		end
		if v.buy <= cash and ok then
			busy = busy or flipBusy(ns.db or {}, time())
			if not ns.VendorFlipWaits(v.item, busy) then out[#out + 1] = v end
		end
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

-- the flips cash covers: the strict ones first, then the hold ones, as many of each as it buys, none worth less than its
-- clicks (half a minute of yours); and how many were left out for that. The Flip tab's list and the Gold page's step both:
-- "Flip on the AH: 2 listings for ~48s" with nothing on the tab, whose gold was less the reserve (2026-12-24)
function ns.FlipClicks(least) return math.max(least or 0, (ns.MinuteWorth and ns.MinuteWorth() or 0) * 0.5) end
function ns.FlipsFor(cash)
	local f, out, small = ns.data and ns.data.plan and ns.data.plan.flips, {}, nil
	if not ns.FlipsFresh() then return out end   -- an old list: the live check sees today's price, not today's resale
	for _, list in ipairs({ f and f.list or {}, ns.HoldsOn() and f and f.hold or {} }) do
		for _, x in ipairs(list) do
			if not ns.FlipChecked(x.item, x.max) then   -- worked already at this price: not again
				local qty = x.qty
				while qty > 0 and qty * x.max > cash do qty = qty - 1 end
				-- (at what the listings ask, not the most you'd pay: the plan's own figures, a share of them for fewer)
				local gain = math.floor(x.profit * qty / math.max(x.qty, 1))
				if qty > 0 and gain < ns.FlipClicks() then small = (small or 0) + 1
				elseif qty > 0 then
					out[#out + 1] = { x = x, qty = qty, cost = math.floor((x.cost or x.max * x.qty) * qty / math.max(x.qty, 1)), profit = gain }
					cash = cash - qty * x.max
				end
			end
		end
	end
	return out, small
end

function ns.FlipSummary(cash)
	local f = ns.data and ns.data.plan and ns.data.plan.flips
	local profit, cost, n, holds = 0, 0, 0, 0
	for _, t in ipairs(ns.FlipsFor(cash)) do
		profit, cost, n = profit + t.profit, cost + t.cost, n + 1
		if t.x.hold then holds = holds + 1 end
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
		parts[#parts + 1] = "~" .. ns.MoneyAbout(o.gph) .. "/h"   -- ("~2g 74s 36c/h, est.": 2026-12-23, the advice review)
	elseif o.gold and o.gold > 0 then
		parts[#parts + 1] = "+" .. ns.MoneyAbout(o.gold)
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
-- (what you hold of its mats isn't bought: 2026-12-23, the advice review: Leatherworking to 125 left out for its ~67s of mats
-- with 4s in the purse and 126 of the Light Leather in the bags. A copy of the milestone, its capital what's left to buy)
local function leftToBuy(m, me)
	local own = 0
	if me == ns.PlayerName() then
		for _, x in ipairs(m.mats or {}) do own = own + math.min(have(x.item), x.qty or 0) * (x.price or 0) end
	end
	local more = me == ns.PlayerName() and ns.StretchNet(m) - (m.net or 0) or 0   -- (its recipes, at what they cost now)
	return (own > 0 or more ~= 0) and { skill = m.skill, net = m.net + more, crafts = m.crafts, capital = math.max(0, m.capital + more - own) } or m
end
-- The climb that pays back most of those that fit, and a second one. One whose mats don't fit goes by its next batch, as
-- its page does. { { prof, plan, milestone } } (2026-12-23, the advice review: it took whichever came first in the data,
-- "Level Cooking to 150", with Blacksmithing's +7g 86s and a batch of 2g 86s one page further on)
local CLIMBS, CLIMB_LEAST = 2, 3
local IN_HAND = 2000   -- (the most a climb's mats still take to buy to count as in hand: 20s)
function ns.ProfNextSteps(me, cash, coming)   -- (coming: what today's sales add to the gold you have a share of)
	local out = {}
	local share = me == ns.PlayerName() and ns.CraftShareNow and ns.CraftShareNow()
	if share then cash = math.min(cash, math.floor(((GetMoney and GetMoney() or 0) + (coming or 0)) * share)) end   -- (as its page: ns.ProfNext)
	local live = me == ns.PlayerName() and ns.LiveProfessions and ns.LiveProfessions() or {}
	for prof, pl in pairs(ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me] or {}) do
		-- (the first one above your skill now, not the data's first: 2026-12-22, the product review, "Level
		-- Blacksmithing to 50" at 80)
		local rank = (live[prof] and live[prof].rank) or pl.from or 0
		for _, m in ipairs(pl.milestones or {}) do
			if m.skill > rank then
				m = leftToBuy(m, me)
				local net = m.net
				if net <= 0 and m.capital > cash and me == ns.PlayerName() and ns.ProfNext then
					local ok, nx = pcall(ns.ProfNext, me, prof, pl, true)
					local last = ok and nx and nx.later and nx.steps and nx.steps[#nx.steps]
					-- (a batch of a point or two isn't the day's step: "Level Engineering to 143" at 142 of 300, 12s of mats, over
					-- everything else. 2026-12-23, the advice review)
					if last and (last.hi or 0) >= math.min(rank + CLIMB_LEAST, m.skill) then
						local crafts = {}
						for i, x in ipairs(nx.steps) do crafts[i] = { item = x.step.item, name = x.step.name, n = x.n } end
						m = { skill = last.hi, net = net, crafts = crafts, capital = nx.cost or 0 }
					end
				end
				if net <= 0 and m.capital <= cash then
					out[#out + 1] = { prof = prof, plan = pl, m = m }
				elseif net > 0 and me == ns.PlayerName() and ns.ProfNext then
					-- (one that doesn't pay for itself, with its mats in your bags: they're kept for it, so it's said. 2026-12-24,
					-- the play review: a bank mailed 72 Linen and 63 Wool Cloth "For First Aid 57 to 125", and the page of the one
					-- who took them out of the mailbox didn't have a word of First Aid)
					local ok, nx = pcall(ns.ProfNext, me, prof, pl, true, math.min(cash, IN_HAND))
					local last = ok and nx and nx.steps and nx.steps[#nx.steps]
					local own, buy = 0, 0   -- (most of them yours: three bandages' cloth for 18s isn't "you have the mats")
					for _, n in pairs(last and nx.reserved or {}) do own = own + n end
					for _, b in ipairs(last and nx.buys or {}) do buy = buy + (b.qty or 0) end
					if last and own > buy and (nx.cost or 0) <= math.min(cash, IN_HAND)
							and (last.hi or 0) >= math.min(rank + CLIMB_LEAST, m.skill) then
						local crafts = {}
						for i, x in ipairs(nx.steps) do crafts[i] = { item = x.step.item, name = x.step.name, n = x.n } end
						out[#out + 1] = { prof = prof, plan = pl, inHand = true, m = { skill = last.hi, net = net, crafts = crafts, capital = nx.cost or 0 } }
					end
				end
				break
			end
		end
	end
	table.sort(out, function(a, b) return a.m.net < b.m.net or (a.m.net == b.m.net and a.prof < b.prof) end)
	local pick, left, most = {}, cash, CLIMBS   -- (the second from what the first leaves; and one you have the mats of)
	for _, x in ipairs(out) do
		if x.inHand and most == CLIMBS then most = #pick + 1 end
		if #pick < most and x.m.capital <= left then pick[#pick + 1], left = x, left - x.m.capital end
	end
	return pick
end
function ns.ProfNextStep(me, cash)
	local x = ns.ProfNextSteps(me, cash)[1]
	if x then return x.prof, x.plan, x.m end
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
			add(string.format("  %sWhat it earns|r %s(a week, at most ten a day and a tenth of what the region buys):|r", WHITE, GREY))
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
	add(string.format("%s  gold %s + sellable goods %s, %s|r", GREY, ns.Money(g.gold), ns.Money(g.liquid), ns.CharactersLabel(g.owner)))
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
	if ns.RouteMeasured(g) and not (g.owner and g.owner ~= me) then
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
	if #p.post > 0 then stepLine("Collect your mail: " .. ns.CountWords(p.post)) end
	if #p.bank > 0 then stepLine("Take from the bank: " .. ns.CountWords(p.bank)) end
	if #p.make > 0 then stepLine((p.makeBought and "Make your mats: " or "Make from your own mats: ") .. ns.MakeWords(p)) end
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
			elseif e.bought == 0 then how = e.fed and "from what you craft above" or "using alt mats"
			else how = string.format("%d with bought mats", e.bought) end
			add(string.format("  %s%s|r  %s+%s|r a craft, make %s%d|r  %s(%s)|r", WHITE, c.name, GREEN, ns.Money(c.profit), WHITE, e.n, GREY, how))
		elseif e.skip then
			add(string.format("  %s%s  +%s a craft, skip: %s|r", GREY, c.name, ns.Money(c.profit), e.skip))
		else
			add(string.format("  %s%s  +%s a craft, not in budget (mats ~%s)|r", GREY, c.name, ns.Money(c.profit), ns.Money(e.fullCost)))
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
		add("\n" .. GOLD .. "AH flips|r " .. GREY .. string.format("(from the AH data %s; AH panel > Flip re-checks each price)",
			ns.Ago(f.at)) .. "|r")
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
	local vf = ns.VendorFlipList()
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
