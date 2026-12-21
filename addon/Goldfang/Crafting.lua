-- Details > Crafting: profession climbs, recipes to learn, what to craft and buy.
local _, ns = ...
local P = ns.P
local GREY, have, name, RANK_NAME, crafted, gain = P.GREY, P.have, P.name, P.RANK_NAME, P.crafted, P.gain
local RANK_ICON = "Interface\\Icons\\INV_Misc_Book_11"

-- each profession's own icon: the game's (GetProfessionInfo) when it's yours, else the usual one
local PROF_ICONS = { Blacksmithing = "Trade_BlackSmithing", Leatherworking = "Trade_LeatherWorking", Tailoring = "Trade_Tailoring",
	Alchemy = "Trade_Alchemy", Engineering = "Trade_Engineering", Enchanting = "Trade_Engraving", Mining = "Trade_Mining",
	Skinning = "INV_Misc_Pelt_Wolf_01", Herbalism = "Trade_Herbalism", Cooking = "INV_Misc_Food_15", ["First Aid"] = "Spell_Holy_SealOfSacrifice",
	Fishing = "Trade_Fishing" }
function ns.ProfIcon(prof)
	local live = ns.LiveProfessions and ns.LiveProfessions()[prof]
	if live and live.icon then return live.icon end
	return "Interface\\Icons\\" .. (PROF_ICONS[prof] or "INV_Misc_Note_01")
end

-- What the companion's plan saves you (2026-12-15): the same climb the usual way, every material bought and what you
-- make sold to a vendor (profplan's `usual`), against the plan's cost. Shown when it saves 1g and a tenth or more.
local SAVE_MIN = 10000
function ns.ProfSaving(pl)
	local usual, net, to = pl and pl.usual, pl and pl.net, pl and pl.to
	if type(usual) ~= "number" or type(net) ~= "number" or not to then return nil end
	local saved = usual - net
	if saved < SAVE_MIN or saved < 0.1 * math.abs(usual) then return nil end
	local function short(c) return c >= 10000 and (math.floor(c / 10000 + 0.5) .. "g") or ns.UI.PlainShort(c) end
	local mine = net > 0 and string.format("To %d, this plan costs about %s.", to, short(net))
		or string.format("To %d, this plan pays for itself and leaves you about %s ahead.", to, short(-net))
	local theirs = usual > 0 and string.format("Buying every material and vendoring what you make would cost about %s.", short(usual))
		or string.format("Buying every material and vendoring what you make would leave you only about %s ahead.", short(-usual))
	return { saved = saved, sub = mine .. " " .. theirs,
		tip = table.concat({ "What this plan saves you",
			"It's worked out from your realm's auction prices, which the companion updates after each play session.",
			"It sells what you make only as fast as the auction house buys it, and vendors the rest.",
			"It uses what you and your alts already hold, and keeps the drops you'll pick up on your way.",
			string.format("Both figures run from your skill now to %d, with the same trainer fees.", to) }, "\n") }
end

-- "What do I do now?": the next milestone as crafts in skill order and a shopping list (what you have, what to buy,
-- where), from your skill in the game right now so it keeps up as you level. Crafts' counts are estimates: a craft
-- doesn't always give a point.
local function reagentList(rs)
	local t = {}
	for _, r in ipairs(rs or {}) do t[#t + 1] = (r.qty or 1) > 1 and string.format("%s x%d", name(r.item), r.qty) or name(r.item) end
	return table.concat(t, ", ")
end

-- What a list of crafts needs: what you hold is used once across the list (bags and bank), first for the mats
-- themselves, then for what the short ones are made from (bars you've smelted before ore you'd still smelt). The rest is
-- to buy, each the cheapest way (the pipeline's route). cost = mats to buy + recipes to learn.
-- Recipes you know, read when a profession window opens (C_TradeSkillUI, as profession addons read them on Forever): the
-- pipeline only sees a recipe you learned after you log out, so "Learn it" would stay until then (2026-11-14).
function ns.RecipeKnown(spell)
	local k = spell and ns.db and ns.db.known and ns.db.known[ns.CharKey()]
	return k ~= nil and k[spell] == true
end

local function learnFee(s)
	return ((s.learn or 0) > 0 and not ns.RecipeKnown(s.spell)) and s.learn or 0
end

-- how a step's recipe is learned: (short, for a row's line; long, for its hover). At the trainer, or from its recipe
-- item bought from a vendor or on the AH (s.buy: the companion's plans use those since 2026-12-20)
function ns.LearnHow(s, prof)
	local fee = ns.UI.Plain(ns.Money(s.learn or 0))
	local b = s.buy
	if b then
		return string.format("Buy %s (%s) · ", b.name or "its recipe", fee),
			string.format("Buy %s %s first (%s), then learn it.", b.name or "its recipe", b.where == "ah" and "on the AH" or "from a vendor", fee)
	end
	return "Learn it (" .. fee .. ") · ", string.format("Learn the recipe at the %s trainer first (%s).", prof or "profession", fee)
end

-- Read once when the window opens, and again only when its list changes (2026-12-19, an outside player's speed
-- report: TRADE_SKILL_LIST_UPDATE at up to 37.5 ms, 81 times in Undercity. The window sends it on every filter, search
-- and craft, and each one read every recipe again): the reads after an event are put together into one SCAN_WAIT
-- later, a list of the same size as the last read is left alone, and a recipe already known isn't asked about again
local SCAN_WAIT = 0.3
local scanPending, scanCount = false, nil
local function scanRecipes()
	local T = C_TradeSkillUI
	if not (T and T.GetAllRecipeIDs and T.GetRecipeInfo and ns.db) then return end
	if (T.IsTradeSkillLinked and T.IsTradeSkillLinked()) or (T.IsTradeSkillGuild and T.IsTradeSkillGuild()) then return end   -- someone else's
	local ids = T.GetAllRecipeIDs() or {}
	if scanCount == #ids then return end
	scanCount = #ids
	ns.db.known = ns.db.known or {}
	local key, changed = ns.CharKey(), false
	ns.db.known[key] = ns.db.known[key] or {}
	local known = ns.db.known[key]
	for _, id in ipairs(ids) do
		if not known[id] then
			local info = T.GetRecipeInfo(id)
			if info and info.learned then known[id], changed = true, true end
		end
	end
	if changed and ns.RefreshPlan then ns.RefreshPlan() end
end

local function laterScan()
	if scanPending then return end
	scanPending = true
	local function run() scanPending = false; pcall(scanRecipes) end
	if C_Timer and C_Timer.After then C_Timer.After(SCAN_WAIT, run) else run() end
end

local recipeWatch = CreateFrame("Frame")
for _, e in ipairs({ "TRADE_SKILL_SHOW", "TRADE_SKILL_LIST_UPDATE", "TRADE_SKILL_CLOSE", "NEW_RECIPE_LEARNED" }) do
	pcall(recipeWatch.RegisterEvent, recipeWatch, e)
end
recipeWatch:SetScript("OnEvent", function(_, event)
	-- (a new window, or a recipe learned: read it all again)
	if event ~= "TRADE_SKILL_LIST_UPDATE" then scanCount = nil end
	if event ~= "TRADE_SKILL_CLOSE" then laterScan() end
end)
ns.RecipeScanReset = function() scanPending, scanCount = false, nil end   -- (tests)

-- Do you know a recipe? The profession window's scan (ns.RecipeKnown), else the game (IsPlayerSpell: Smelting has its
-- own window, which may never have been opened). A yes is kept in GoldfangDB.known, so the companion's next plan knows it
-- too (2026-12-07, the owner: "I have loads of copper ore in my bank. Why isn't it saying to use the materials I
-- already have")
function ns.KnowsRecipe(spell)
	if not spell then return false end
	if ns.RecipeKnown(spell) then return true end
	local ok, yes = false, false
	if IsPlayerSpell then ok, yes = pcall(IsPlayerSpell, spell) end
	if ok and yes == true then
		if ns.db then
			ns.db.known = ns.db.known or {}
			local key = ns.CharKey()
			ns.db.known[key] = ns.db.known[key] or {}
			ns.db.known[key][spell] = true
		end
		return true
	end
	return false
end

-- a mat's `own` way (the companion: you can make it from what you hold): usable when the game says you know each recipe
local function ownUsable(own)
	if not (own and own.recipes) then return false end
	if own.known ~= false then return true end
	for _, r in ipairs(own.recipes) do
		if not ns.KnowsRecipe(r.spell) then return false end
	end
	return true
end

-- pl: the plan (its altStock: what your alts on this realm hold, mailable; and the mats' `own` and `drop`). Older data
-- has neither: the list is as before
local function craftBatch(m, steps, pl)
	local need, order = {}, {}
	for _, x in ipairs(steps) do
		for _, r in ipairs(x.step.reagents or {}) do
			if not need[r.item] then need[r.item] = 0; order[#order + 1] = r.item end
			need[r.item] = need[r.item] + (r.qty or 1) * x.n
		end
	end
	-- (what the stretch's own steps make of its mats: not bought. 2026-12-14, the owner at Blacksmithing 38: the climb
	-- makes the Rough Grinding Stones its daggers and rods use, from your Rough Stone, for the skill-ups too)
	for _, x in ipairs(steps) do
		local out = x.step.item
		if out and need[out] then need[out] = math.max(0, need[out] - (x.n or 0) * (x.step.made or 1)) end
	end
	local info = {}
	for _, x in ipairs(m.mats or {}) do info[x.item] = x end
	local pool, taken, buys, border = {}, {}, {}, {}
	local altPool, mailed, morder = {}, {}, {}
	local altStock = pl and pl.altStock
	local me = ns.PlayerName()
	-- what you hold first (bags and bank), then your alts' (by mail)
	local function takeOwn(item, qty)
		if pool[item] == nil then pool[item] = have(item) end
		local n = math.min(pool[item], qty)
		if n > 0 then pool[item], taken[item] = pool[item] - n, (taken[item] or 0) + n end
		return n
	end
	local function takeAlt(item, qty)
		local held = altStock and altStock[item]
		if not held or qty <= 0 then return 0 end
		local got = 0
		altPool[item] = altPool[item] or {}
		local whos = {}
		for who in pairs(held) do whos[#whos + 1] = who end
		table.sort(whos)   -- (the same alts each time)
		for _, who in ipairs(whos) do
			local q = held[who]
			if who ~= me and got < qty then
				local left = (altPool[item][who] == nil) and q or altPool[item][who]
				local n = math.min(left, qty - got)
				if n > 0 then
					altPool[item][who] = left - n
					got = got + n
					local k = item .. ":" .. who
					if not mailed[k] then mailed[k] = { item = item, who = who, qty = 0 }; morder[#morder + 1] = mailed[k] end
					mailed[k].qty = mailed[k].qty + n
				end
			end
		end
		return got
	end
	local function take(item, qty)
		local n = takeOwn(item, qty)
		return n + takeAlt(item, qty - n)
	end
	-- how many of `item` what you hold makes (its recipe's inputs, theirs in turn), without taking any
	local function canMake(item, recipes, top)
		local n = 0
		if not top then
			if pool[item] == nil then pool[item] = have(item) end
			n = pool[item]
			for who, q in pairs(altStock and altStock[item] or {}) do
				if who ~= me then n = n + ((altPool[item] and altPool[item][who]) or q) end
			end
		end
		local r = recipes[item]
		if r and r.inputs and #r.inputs > 0 then
			local c
			for _, inp in ipairs(r.inputs) do
				local k = math.floor(canMake(inp.item, recipes) / (inp.qty or 1))
				c = c and math.min(c, k) or k
			end
			n = n + (c or 0) * (r.out or 1)
		end
		return n
	end
	local gathers = {}
	local function addBuy(item, qty, price, vendor)
		if qty <= 0 then return end
		local b = buys[item]
		if not b then b = { item = item, qty = 0, price = price, vendor = vendor }; buys[item] = b; border[#border + 1] = b end
		b.qty = b.qty + qty
	end
	local makes, mk = {}, {}
	local function addMake(item, qty, prof, crafts)
		if not mk[item] then mk[item] = { item = item, qty = 0, crafts = 0, prof = prof }; makes[#makes + 1] = mk[item] end
		mk[item].qty = mk[item].qty + qty
		mk[item].crafts = mk[item].crafts + (crafts or qty)
	end
	local mats = {}
	for _, item in ipairs(order) do
		local got = takeOwn(item, need[item])
		mats[#mats + 1] = { item = item, need = need[item], have = got, short = need[item] - got, info = info[item] or {} }
	end
	-- the rest from your alts, by mail (before making or buying any)
	for _, row in ipairs(mats) do
		if row.short > 0 then row.short = row.short - takeAlt(row.item, row.short) end
	end
	for _, row in ipairs(mats) do
		local x = row.info
		local way = (x.make and x.make.recipes and x.make) or (x.own and ownUsable(x.own) and x.own) or nil
		if row.short > 0 and way then
			local recipes, leaf = {}, {}
			for _, r in ipairs(way.recipes) do recipes[r.item] = r end
			for _, b in ipairs(way.buy or {}) do leaf[b.item] = b end
			local function resolve(item, qty, top)
				if not top then qty = qty - take(item, qty) end
				if qty <= 0 then return end
				local r = recipes[item]
				if r then
					local crafts = math.ceil(qty / (r.out or 1))
					for _, inp in ipairs(r.inputs or {}) do resolve(inp.item, (inp.qty or 1) * crafts) end
					addMake(item, crafts * (r.out or 1), way.prof, crafts)   -- after its inputs: smelt Tin Bar before Bronze Bar
				else
					local b = leaf[item] or {}
					addBuy(item, qty, b.price, b.vendor)
				end
			end
			if way == x.make then
				resolve(row.item, row.short, true)
			else
				-- use what you own first: make as many as your own ore (bars, ...) makes; buy the rest as they are
				local n = math.min(row.short, canMake(row.item, recipes, true))
				if n > 0 then resolve(row.item, n, true) end
				addBuy(row.item, row.short - n, x.price, x.vendor)
			end
		elseif row.short > 0 and x.drop and (x.drop.on or not x.price) then
			-- a drop from mobs on your way (Cooking's meats): keep them as you go, not a buy
			gathers[#gathers + 1] = { item = row.item, qty = row.short, drop = x.drop }
		elseif row.short > 0 then
			addBuy(row.item, row.short, x.price, x.vendor)
		end
	end
	local list, cost = {}, 0
	for _, b in ipairs(border) do
		list[#list + 1] = b
		cost = cost + b.qty * (b.price or 0)
	end
	for _, x in ipairs(steps) do cost = cost + learnFee(x.step) end
	-- what you'll use that's in the bank, not your bags: take it out before you craft
	local bank = {}
	for item, q in pairs(taken) do
		local b = q - math.min(q, C_Item.GetItemCount(item, false, false, false, false) or 0)
		if b > 0 then bank[#bank + 1] = { item = item, qty = b } end
	end
	table.sort(bank, function(a, b) return a.item < b.item end)
	table.sort(mats, function(a, b) return a.need > b.need end)
	return { mats = mats, buys = list, cost = cost, reserved = taken, makes = makes, bank = bank, mail = morder, gathers = gathers }
end

-- The next milestone's crafts from your skill now, cut to what your gold buys (2026-11-14: "fit it to my gold, but leave
-- a piece there ... so I know the next steps are blocked"). Crafts in skill order while their mats fit; then as many
-- of the next craft as fit; the rest goes in `later`, with what it needs on top. Products selling pays for the rest.
-- The batch you're on, kept as it was first shown till you've crafted past it: its crafts, how many, and its mats
-- (GoldfangDB.craftBatch[character][profession] = { skill, lo, hi, steps, mats, t, changed }). The next is worked out
-- once that one's done, from your gold then. (2026-12-14, the owner: "these instructions are changing all the time,
-- set a plan so I can follow it, I go buy everything on the buy list, collect it and then all of a sudden there's more
-- items on my buy list": the share of your gold was worked out again at each look, and once a batch's mats were in your
-- bags they cost nothing, so the next steps' came on; the hourly plan swapped recipes as prices moved)
local BATCH_DAYS = 7
local function batchStore(create)
	if not ns.db then return nil end
	if create then ns.db.craftBatch = ns.db.craftBatch or {} end
	local all = ns.db.craftBatch
	if not all then return nil end
	local key = ns.CharKey()
	if create then all[key] = all[key] or {} end
	return all[key]
end
local function deepCopy(t, depth)
	if type(t) ~= "table" or (depth or 0) > 8 then return t end
	local o = {}
	for k, v in pairs(t) do o[k] = deepCopy(v, (depth or 0) + 1) end
	return o
end
-- n of a step's crafts left at rank (its share of the points still to go)
local function stepLeft(x, rank)
	local n = x.n
	if rank > x.lo and x.hi > x.lo then n = math.ceil(x.n * (x.hi - rank) / (x.hi - x.lo)) end
	return n
end
-- the crafts a step's stretch takes on average from where you are: each point at its color's chance (orange every craft,
-- yellow less and less as it nears gray: the plan's yg, {yellow, gray}); without it, the plan's count by the share of
-- points left. 2026-12-20, the owner: "crafting is pretty bad ... its counts are well off"; "yes do the skill-target
-- counts": the step is done when your skill gets there, however many crafts that takes, and this is the "about"
local function expectLeft(x, rank)
	local s = x.step
	local yg = s and s.yg
	local hi = x.hi or (s and s.to) or rank
	if type(yg) ~= "table" or not (yg[1] and yg[2]) or yg[2] <= yg[1] or hi <= rank then return stepLeft(x, rank) end
	local sum = 0
	for k = math.max(x.lo or s.from or rank, rank), hi - 1 do
		local ch = k < yg[1] and 1 or (yg[2] - k) / (yg[2] - yg[1])
		if ch <= 0 then return stepLeft(x, rank) end
		sum = sum + 1 / ch
	end
	return math.max(1, math.ceil(sum - 1e-9))
end
ns.CraftExpectLeft = expectLeft   -- (tests)
-- the crafts of a step you've made at the rank you're on, the point not come yet: off its count, so off its mats and
-- what's left to post too (x.made; x.more: past its count, one more at a time). 2026-12-20, the owner on a batch of two
-- Heavy Bronze Maces, one made, banked and posted: "says make 1 then says post 2?"; only the Make step counted down
local function lessMade(x, rank)
	local s = x.step
	if not (s and s.spell and ns.CraftedNow and (x.lo or s.from or 0) <= rank and rank < (x.hi or s.to or 0)) then return x end
	local made = ns.CraftedNow(s.spell, rank)
	if made <= 0 then return x end
	x.made, x.more = made, made >= x.n or nil
	x.n = math.max(1, x.n - made)
	return x
end
-- The recipes of the stretch you're on, kept till you're past it (ns.db.craftLock[character][profession]): the
-- batches inside it come from these, whatever the hourly plan says since, so the plan doesn't change under you
-- (2026-12-20, the owner: "the plan changes randomly"; "yes do the ... locked recipes"). It gives way when you're past
-- it, a week on, or a mat it buys on the AH has no price any more and you hold none (it can't be bought)
local function lockStore(create)
	if not ns.db then return nil end
	if create then ns.db.craftLock = ns.db.craftLock or {} end
	local all = ns.db.craftLock
	if not all then return nil end
	local key = ns.CharKey()
	if create then all[key] = all[key] or {} end
	return all[key]
end
function ns.CraftLock(prof)   -- (tests)
	local t = lockStore(false)
	return t and t[prof]
end
function ns.CraftLockReset(prof)
	local t = lockStore(false)
	if t then t[prof] = nil end
end
local function lockBroken(lock, rank)
	for _, x in ipairs(lock.m and lock.m.mats or {}) do
		if x.price and not x.vendor and ns.Price and ns.Price(x.item) == nil and have(x.item) <= 0 then
			-- (only a mat a step still to do uses)
			for _, st in ipairs(lock.m.steps or {}) do
				if (st.to or 0) > rank then
					for _, r in ipairs(st.reagents or {}) do if r.item == x.item then return true end end
				end
			end
		end
	end
	return false
end
function ns.CraftBatchSaved(prof)   -- (the checklist's note, and tests)
	local t = batchStore(false)
	return t and t[prof]
end
function ns.CraftBatchReset(prof)
	local t = batchStore(false)
	if t then t[prof] = nil end
end

function ns.ProfNext(me, prof, pl)
	local live = me == ns.PlayerName() and ns.LiveProfessions and ns.LiveProfessions()[prof]
	local rank = (live and live.rank) or pl.from or 0
	local mine = me == ns.PlayerName()
	local saved = mine and ns.CraftBatchSaved(prof)
	-- (done, too old, or the share of your gold it was set with changed: Details > Settings > Money and AH)
	local shareNow = mine and ns.CraftShareNow and ns.CraftShareNow() or false
	if saved and (rank >= (saved.hi or 0) or rank < (saved.lo or 0) - 5 or time() - (saved.t or 0) > BATCH_DAYS * 86400
			or (saved.share or false) ~= shareNow) then
		ns.CraftBatchReset(prof)
		saved = nil
	end
	-- the stretch's recipes, as they were when you started it (lockStore above)
	local lock = mine and ns.CraftLock(prof)
	if lock and (rank >= (lock.skill or 0) or rank < (lock.from or 0) - 5 or time() - (lock.t or 0) > BATCH_DAYS * 86400
			or not (lock.m and lock.m.steps) or lockBroken(lock, rank)) then
		ns.CraftLockReset(prof)
		lock = nil
		if saved then ns.CraftBatchReset(prof); saved = nil end   -- (its batch was the lock's)
	end
	local milestones = pl.milestones or {}
	if lock then
		milestones = { lock.m }
		for _, m in ipairs(pl.milestones or {}) do if m.skill > lock.skill then milestones[#milestones + 1] = m end end
	end
	for _, m in ipairs(milestones) do
		if m.skill > rank and m.steps and saved then
			-- the batch you're on, as it was set
			local now = {}
			for _, x in ipairs(saved.steps or {}) do
				if x.hi > rank then
					local y = lessMade({ step = x.step, n = expectLeft(x, rank), lo = math.max(x.lo, rank), hi = x.hi }, rank)
					y.done = math.max(0, (x.n or 0) - y.n)   -- (made of it since the batch was set: theirs to post too)
					now[#now + 1] = y
				end
			end
			local b = craftBatch({ skill = saved.skill, mats = saved.mats }, now, pl)
			-- (the plan's steps past it: what comes after, with more gold)
			local later = {}
			for _, st in ipairs(m.steps) do
				if st.to > saved.hi then
					local x = { step = st, n = st.n, lo = st.from, hi = st.to }
					if saved.hi > st.from then
						x.lo = saved.hi
						-- (the step the batch cut: what was left of it then)
						local sp = saved.split
						x.n = (sp and sp.spell == st.spell and sp.n) or expectLeft({ step = st, n = st.n, lo = st.from, hi = st.to }, saved.hi)
					end
					later[#later + 1] = x
				end
			end
			b.rank, b.milestone, b.steps, b.fixed, b.changed = rank, m, now, true, saved.changed
			if #later > 0 then
				local all = {}
				for _, x in ipairs(now) do all[#all + 1] = x end
				for _, x in ipairs(later) do all[#all + 1] = x end
				local cash = math.max(0, GetMoney() - ns.Reserve())
				b.later = { steps = later, more = math.max(0, craftBatch(m, all, pl).cost - b.cost), cash = cash }
			end
			return b
		end
		if m.skill > rank and m.steps then
			local all = {}
			for _, s in ipairs(m.steps) do
				if s.to > rank then
					local lo = math.max(s.from, rank)
					local y = lessMade({ step = s, n = expectLeft({ step = s, n = s.n, lo = s.from, hi = s.to }, rank), lo = lo, hi = s.to }, rank)
					y.done = y.made
					all[#all + 1] = y
				end
			end
			local full = craftBatch(m, all, pl)
			local cash = me == ns.PlayerName() and math.max(0, GetMoney() - ns.Reserve()) or nil
			-- (while you save for your next mount, a share of your gold at a time: the rest once these sell.
			-- 2026-12-14, the owner with 10g of the 133g riding needs: "I have ten gold, which its saying to spend
			-- all of it on mats?")
			local share = cash and ns.CraftShareNow and ns.CraftShareNow()
			if share then cash = math.min(cash, math.floor(GetMoney() * share)) end
			local now, later = all, {}
			if cash and full.cost > cash then
				now = {}
				local function with(x)
					local t = {}
					for i, y in ipairs(now) do t[i] = y end
					t[#t + 1] = x
					return t
				end
				for i, x in ipairs(all) do
					if craftBatch(m, with(x), pl).cost <= cash then
						now[#now + 1] = x
					else
						-- as many of this one as fit (the most that does, by halving)
						local lo, hi = 0, x.n - 1
						while lo < hi do
							local mid = math.ceil((lo + hi) / 2)
							if craftBatch(m, with({ step = x.step, n = mid }), pl).cost <= cash then lo = mid else hi = mid - 1 end
						end
						local reach = x.lo + math.floor((x.hi - x.lo) * lo / x.n)
						if lo > 0 then now[#now + 1] = { step = x.step, n = lo, lo = x.lo, hi = reach, made = x.made, done = x.done } end
						later[#later + 1] = { step = x.step, n = x.n - lo, lo = lo > 0 and reach or x.lo, hi = x.hi }
						for j = i + 1, #all do later[#later + 1] = all[j] end
						break
					end
				end
			end
			local b = (#later > 0) and craftBatch(m, now, pl) or full
			b.rank, b.milestone, b.steps = rank, m, now
			if #later > 0 then b.later = { steps = later, more = full.cost - b.cost, cash = cash } end
			-- (set: kept as it is till you've crafted past it)
			if mine and #now > 0 then
				local hi = 0
				local steps = {}
				for _, x in ipairs(now) do
					hi = math.max(hi, x.hi or 0)
					-- (as set, the crafts you'd made at this rank in: they come off again each time it's read)
					steps[#steps + 1] = { step = deepCopy(x.step), n = x.n + (x.made or 0), lo = x.lo or rank, hi = x.hi or x.step.to }
				end
				-- (a new stretch: its recipes kept till you're past it, and what changed in the plan said once, now)
				local newLock = not lock
				if newLock then
					local lt = lockStore(true)
					if lt then lt[prof] = { skill = m.skill, from = rank, t = time(), m = deepCopy(m) } end
				end
				local t = batchStore(true)
				if t then
					local sp = later[1] and later[1].step.spell and later[1].lo > (later[1].step.from or 0)
						and { spell = later[1].step.spell, n = later[1].n } or nil
					t[prof] = { skill = m.skill, lo = rank, hi = hi, steps = steps, mats = deepCopy(m.mats or {}), t = time(),
						changed = newLock and pl.changed and deepCopy(pl.changed) or nil, share = shareNow, split = sp }
				end
				b.fixed, b.changed = true, newLock and pl.changed or nil
			end
			return b
		end
	end
end

-- Crafting mats you chose to put on the AH panel's Buy tab: per character, the profession and the milestone they're for.
-- They stay until you have them; once you pass that milestone they come off.
local function craftBuyFlags(create)
	if not ns.db then return nil end
	if create then ns.db.craftBuy = ns.db.craftBuy or {} end
	local all = ns.db.craftBuy
	if not all then return nil end
	local key = ns.CharKey()
	if create then all[key] = all[key] or {} end
	return all[key]
end

function ns.SetCraftBuy(me, prof, skill)
	local t = craftBuyFlags(true)
	if not t then return end
	t[prof] = skill
	if ns.AHInvalidate then ns.AHInvalidate("buy") end
	ns.RefreshPlan()
end

function ns.CraftBuyOn(me, prof, skill)
	local t = craftBuyFlags(false)
	return t ~= nil and t[prof] == skill
end

-- the next stretch of each profession you added
local function addedNext(me)
	local out, t = {}, craftBuyFlags(false)
	local pp = ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	for prof, skill in pairs(t or {}) do
		local nx = pp and pp[prof] and ns.ProfNext(me, prof, pp[prof])
		if nx and nx.milestone.skill == skill then
			out[#out + 1] = nx
		else
			t[prof] = nil   -- that milestone is done (or its plan is gone)
		end
	end
	return out
end

-- {item, qty, price} to buy on the AH for the professions you added
function ns.CraftBuys(me)
	local out = {}
	for _, nx in ipairs(addedNext(me)) do
		for _, b in ipairs(nx.buys) do
			if not b.vendor and b.price then out[#out + 1] = { item = b.item, qty = b.qty, price = b.price } end
		end
	end
	return out
end

-- {item = {qty, prof}}: vendor mats the next stretch of each of your professions still needs (the Vendor panel buys them)
function ns.CraftVendorNeeds(me)
	local out = {}
	for prof, pl in pairs(ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me] or {}) do
		local nx = ns.ProfNext(me, prof, pl)
		for _, b in ipairs(nx and nx.buys or {}) do
			if b.vendor and b.qty > 0 then out[b.item] = { qty = (out[b.item] and out[b.item].qty or 0) + b.qty, prof = prof } end
		end
	end
	return out
end

-- {item = qty} of what you hold that the professions you added will use: not for sale (2026-11-14: the Post tab
-- listed Copper and Tin Ore while the Crafting tab counted on them)
function ns.CraftReserved(me)
	local out = {}
	for _, nx in ipairs(addedNext(me)) do
		for item, q in pairs(nx.reserved or {}) do out[item] = (out[item] or 0) + q end
	end
	return out
end

-- the crafts you've made of a recipe at your profession's current rank: they count the step down until the point
-- comes (2026-12-14, the owner: "I made 3 daggers but it stays on my list, I'd expect this to remove one each time
-- it's done"; "yes do the countdown"). GoldfangDB.crafted[name][spell] = { r = rank, n = crafts at it }
local function craftedBook()
	if not ns.db then return {} end
	ns.db.crafted = ns.db.crafted or {}
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.crafted[me] = ns.db.crafted[me] or {}
	return ns.db.crafted[me]
end
-- what you hold that your climbs would rather sell than make a mat from (profplan's buyOver): { {item, qty}, ... }
-- (the Post tab lists them: AH.lua)
function ns.BuyOverHeld()
	local me = ns.PlayerName and ns.PlayerName()
	local out, seen = {}, {}
	for _, pl in pairs(me and ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me] or {}) do
		for _, m in ipairs(pl.milestones or {}) do
			for _, x in ipairs(m.mats or {}) do
				local o = x.buyOver
				local held = o and not seen[o.item] and C_Item.GetItemCount(o.item, false, false, true, true) or 0
				if held > 0 then seen[o.item] = true; out[#out + 1] = { item = o.item, qty = held } end
			end
		end
	end
	return out
end

-- the profession whose climb has this recipe, or nil. (The climbs' recipes, read once per plan: every spell you cast
-- comes here, each Heroic Strike in a fight; searching the plans each time was +21% work questing in a camp, the
-- speed check of 0.29.86's build)
local spellsOf, spellsFor = nil, nil
local function recipeProf(spell)
	local me = ns.PlayerName and ns.PlayerName()
	local plans = me and ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	if plans ~= spellsFor then
		spellsOf, spellsFor = {}, plans
		for prof, pl in pairs(plans or {}) do
			for _, m in ipairs(pl.milestones or {}) do
				for _, st in ipairs(m.steps or {}) do if st.spell then spellsOf[st.spell] = prof end end
			end
		end
	end
	return spellsOf[spell]
end
function ns.CraftedNow(spell, rank)
	local c = spell and craftedBook()[spell]
	return (c and c.r == rank) and c.n or 0
end
local function onCraft(spell)
	if type(spell) ~= "number" or (ns.Secret and ns.Secret(spell)) then return end
	local prof = recipeProf(spell)
	local live = prof and ns.LiveProfessions and ns.LiveProfessions()[prof]
	if not (live and live.rank) then return end
	local book = craftedBook()
	local c = book[spell]
	if c and c.r == live.rank then c.n = c.n + 1 else book[spell] = { r = live.rank, n = 1 } end
end
ns.CraftedNote = onCraft   -- (tests)
do
	local ev = CreateFrame("Frame")
	if not (ev.RegisterUnitEvent and pcall(ev.RegisterUnitEvent, ev, "UNIT_SPELLCAST_SUCCEEDED", "player")) then
		pcall(ev.RegisterEvent, ev, "UNIT_SPELLCAST_SUCCEEDED")
	end
	ev:SetScript("OnEvent", function(_, _, unit, _, spell) if unit == "player" then pcall(onCraft, spell) end end)
end

-- The next stretch as one checklist, in the order you do it: buy (AH, vendor), take from the bank, make the bars,
-- craft, post. Every count is live (your bags, bank and skill), so a step drops off once it's done.
local function nextItems(items, me, prof, pl)
	local nx = ns.ProfNext(me, prof, pl)
	if not nx then return end
	local m = nx.milestone
	items[#items + 1] = { header = string.format("Next: %d to %d", nx.rank, m.skill),
		note = m.net <= 0 and ("pays for itself, +" .. ns.UI.Plain(ns.Money(-m.net))) or ("~" .. ns.UI.Plain(ns.Money(m.net)) .. " net cost") }
	items[#items + 1] = { text = GREY .. (nx.fixed and "Do these in order. This batch stays as it is till you've made it, " ..
		"and each step drops off once it's done.|r" or "Do these in order. Each step drops off once it's done.|r") }
	-- (a recipe that gave way to a cheaper one: said why. 2026-12-14, the companion's prof plan "changed")
	local ch = nx.changed
	if ch and ch.to and ch.from then
		items[#items + 1] = { text = "|cffe0a040" .. (ch.pct and string.format("Changed: %s instead of %s, about %d%% cheaper a point " ..
			"at today's prices.", ch.to, ch.from, ch.pct) or string.format("Changed: %s instead of %s from %d: it costs less a point " ..
			"at today's prices.", ch.to, ch.from, ch.at or nx.rank)) .. "|r" }
	end
	-- (while you save for your next mount: said so, with the share; Plan.lua's CraftShareNow)
	local share = me == ns.PlayerName() and ns.CraftShareNow and ns.CraftShareNow()
	if share then
		items[#items + 1] = { text = GREY .. string.format("Saving for your mount: this batch is about %s of mats, a share of your " ..
			"gold. The next batch is set once it's made and sold. (Details > Settings > Money and AH)", ns.UI.Plain(ns.Money(nx.cost or 0))) .. "|r" }
	end
	-- (your bags: what's free, what the buys take. 2026-12-14, the owner: "it's not managing bag space very well while
	-- crafting"; "yes add the bag steps too")
	local free = me == ns.PlayerName() and ns.BagsFree and ns.BagsFree() or nil
	local tight = free ~= nil and free <= (ns.BAGS_AT or 4)
	local function stackOf(item)
		local st = C_Item and C_Item.GetItemMaxStackSizeByID and C_Item.GetItemMaxStackSizeByID(item)
		if not (type(st) == "number" and st > 0) and C_Item and C_Item.GetItemInfo then st = select(8, C_Item.GetItemInfo(item)) end
		return (type(st) == "number" and st > 0) and st or 20
	end
	local function fits(list)   -- (" · needs ~N bag slots, F free" when they won't fit)
		if not free then return "" end
		local slots = 0
		for _, b in ipairs(list) do slots = slots + math.ceil(b.qty / stackOf(b.item)) end
		return slots > free and string.format(" · |cffe0a040needs ~%d bag slots, %d free|r", slots, free) or ""
	end
	local k = 0
	local function step(row)
		k = k + 1
		row.title = k .. ". " .. row.title
		items[#items + 1] = row
	end
	local function money(c) return ns.UI.Plain(ns.Money(c or 0)) end

	local function sellSpare()
		-- 4c. what you hold that the climb doesn't use (2026-12-08, the owner: "now I have the meat but no use for it?"):
		-- worth more sold than the skill-ups it would give, or gray before the plan gets to it
		local spare = ns.ProfSpare and ns.ProfSpare(pl) or {}
		if #spare > 0 then
			local t, tip = {}, {}
			for _, u in ipairs(spare) do
				t[#t + 1] = string.format("%s x%d", name(u.item), u.qty)
				tip[#tip + 1] = u.text
			end
			step({ icon = "Interface\\Icons\\INV_Misc_Coin_02", title = "Not needed for the climb: sell it", sub = table.concat(t, ", "),
				pill = "sell", pillStyle = "mute",
				tip = table.concat(tip, "\n") .. "\nThe climb doesn't use these: worth more sold than the skill-ups they'd give, or gray before it gets to them." })
		end
	end
	-- 0. bags tight: sell what the climb doesn't use first, and bank what this batch doesn't (your later steps')
	if tight then
		sellSpare()
		local keep = ns.CraftKeep and (ns.CraftKeep(me)) or {}
		local put, freed = {}, 0
		for item in pairs(keep) do
			local bags = C_Item.GetItemCount(item, false, false, false, false) or 0
			local extra = bags - ((nx.reserved and nx.reserved[item]) or 0)
			local slots = extra > 0 and math.floor(extra / stackOf(item)) or 0
			if extra > 0 and (slots > 0 or extra == bags) then
				put[#put + 1] = { item = item, qty = extra, slots = math.max(1, slots) }
				freed = freed + math.max(1, slots)
			end
		end
		if #put > 0 then
			table.sort(put, function(a, b) return a.slots > b.slots or (a.slots == b.slots and name(a.item) < name(b.item)) end)
			local t = {}
			for i, x in ipairs(put) do if i <= 6 then t[#t + 1] = string.format("%s x%d", name(x.item), x.qty) end end
			step({ icon = "Interface\\Icons\\INV_Misc_Bag_08", title = "Put in the bank", sub = table.concat(t, ", "),
				pill = "bank", pillStyle = "mute",
				tip = string.format("Your bags have %d free slots. Your later steps use these, not this batch: banked, they free " ..
					"about %d slots. Take them out when their batch comes.", free, freed) })
		end
	end
	-- 1. buy on the AH (one click puts them on the AH panel's Buy tab)
	local ah, ahTip, ahCost, vend, vendTip, vendCost = {}, {}, 0, {}, {}, 0
	local ahList, vendList = {}, {}
	for _, b in ipairs(nx.buys) do
		if b.vendor then vendList[#vendList + 1] = b elseif b.price then ahList[#ahList + 1] = b end
		if b.vendor then
			vend[#vend + 1] = string.format("%s x%d", name(b.item), b.qty)
			vendTip[#vendTip + 1] = string.format("%s x%d at %s each", name(b.item), b.qty, money(b.price))
			vendCost = vendCost + b.qty * (b.price or 0)
		elseif b.price then
			ah[#ah + 1] = string.format("%s x%d", name(b.item), b.qty)
			ahTip[#ahTip + 1] = string.format("%s x%d, ~%s each", name(b.item), b.qty, money(b.price))
			ahCost = ahCost + b.qty * b.price
		end
	end
	-- (bought though you could make it from what you hold: why, and post what you hold instead. 2026-12-14, the owner:
	-- "Why does this say to buy silverbars when I have ore?"; wowgold.profplan's buyOver)
	local over = {}
	for _, x in ipairs(m.mats or {}) do
		local o = x.buyOver
		local held = o and C_Item.GetItemCount(o.item, true, false, true, true) or 0
		if o and held > 0 then
			ahTip[#ahTip + 1] = string.format("%s: cheaper to buy (~%s each) than to make from your %s, which sells for ~%s each.",
				name(x.item), money(x.price), name(o.item), money(o.each))
			over[#over + 1] = { item = o.item, qty = held, each = o.each, for_ = x.item }
		end
	end
	if #ah > 0 then
		local on = ns.CraftBuyOn(me, prof, m.skill)
		step({ icon = "Interface\\Icons\\INV_Misc_Coin_02", title = "Buy on the AH", sub = table.concat(ah, ", ") .. fits(ahList),
			value = ns.UI.Coin(ahCost, true), pill = on and "on Buy tab" or "add to Buy tab", pillStyle = on and "good" or "info",
			tip = table.concat(ahTip, "\n") .. "\nThe cheapest way to get each mat, minus what you have.",
			click = on and "Click: take them off the AH panel's Buy tab." or "Click: put them on the AH panel's Buy tab (one click per buy there).",
			onClick = function() ns.SetCraftBuy(me, prof, (not on) and m.skill or nil) end })
	end
	-- 2. buy from a vendor
	if #vend > 0 then
		step({ icon = "Interface\\Icons\\INV_Misc_Bag_10", title = "Buy from a trade supplies vendor", sub = table.concat(vend, ", ") .. fits(vendList),
			value = ns.UI.Coin(vendCost, true), pill = "vendor", pillStyle = "mute",
			tip = table.concat(vendTip, "\n") .. "\nAt a vendor that sells them, the Goldfang Vendor panel buys what's needed: one click each." })
	end
	-- 2b. what you hold that's worth more sold than made into a mat you buy
	for _, o in ipairs(over) do
		step({ icon = "Interface\\Icons\\INV_Misc_Coin_02", title = string.format("Post your %s x%d", name(o.item), o.qty),
			sub = string.format("Worth ~%s each on the AH: more than making %s from it", money(o.each), name(o.for_)),
			pill = "AH", pillStyle = "mute", tip = "The AH panel's Post tab lists it." })
	end
	-- 3. take from the bank
	if #nx.bank > 0 then
		local t = {}
		for _, b in ipairs(nx.bank) do t[#t + 1] = string.format("%s x%d", name(b.item), b.qty) end
		step({ icon = "Interface\\Icons\\INV_Misc_Bag_08", title = "Take from the bank", sub = table.concat(t, ", "), pill = "bank", pillStyle = "mute",
			tip = "You need these in your bags to craft with them." })
	end
	-- 3b. mail over what your alts hold (their bags and bank when the companion last saw them)
	if nx.mail and #nx.mail > 0 then
		local t, tip = {}, {}
		for _, x in ipairs(nx.mail) do
			t[#t + 1] = string.format("%s x%d (%s)", name(x.item), x.qty, x.who)
			tip[#tip + 1] = string.format("%s: %s x%d", x.who, name(x.item), x.qty)
		end
		-- (their counts are the companion's last look, not live: said so with their age. 2026-12-14, the owner: the bank
		-- had mailed its stone on, the line still had it there)
		local gen = ns.data and ns.data.generated
		local age = gen and time and math.max(0, math.floor((time() - gen) / 3600 + 0.5))
		step({ icon = "Interface\\Icons\\INV_Letter_15", title = "Mail from your alts" ..
			(age and (age < 1 and " (counts from the last hour)" or string.format(" (counts from %d h ago)", age)) or ""),
			sub = table.concat(t, ", "), pill = "mail", pillStyle = "mute",
			tip = table.concat(tip, "\n") .. "\nYours already: no need to buy them. Counts are from the companion's last look." })
	end
	-- 4. make the mats you make yourself (bars before what they go into)
	if #nx.makes > 0 then
		local t, by = {}, nil
		for _, x in ipairs(nx.makes) do
			-- (a recipe that makes more than one: the casts first, what the window counts. 2026-12-20, the owner on
			-- "Bronze Bar x58", 29 casts of Smelt Bronze: "Smelt 58 bronze bar? I cant")
			if (x.crafts or x.qty) < x.qty then
				t[#t + 1] = string.format("%s: %d %s, makes %d", name(x.item), x.crafts,
					x.prof == "Mining" and (x.crafts == 1 and "smelt" or "smelts") or (x.crafts == 1 and "craft" or "crafts"), x.qty)
			else
				t[#t + 1] = string.format("%s x%d", name(x.item), x.qty)
			end
			by = by or x.prof
		end
		step({ icon = ns.ProfIcon(by), title = by == "Mining" and "Smelt" or ("Make with your " .. by), sub = table.concat(t, ", then "),
			pill = by, pillStyle = "info", tip = "From what you have, or cheaper than buying them on the AH. In this order: each one uses the one before." })
	end
	-- 4b. what mobs on your way drop (Cooking's meats): keep it as you go instead of buying it
	if nx.gathers and #nx.gathers > 0 then
		local t, tip = {}, {}
		for _, g in ipairs(nx.gathers) do
			t[#t + 1] = string.format("%s x%d", name(g.item), g.qty)
			local where = {}
			for _, z in ipairs(g.drop.zones or {}) do where[#where + 1] = (ns.ZoneName and ns.ZoneName(z)) or tostring(z) end
			tip[#tip + 1] = string.format("%s: %s%s", name(g.item), table.concat(g.drop.mobs or {}, ", "),
				#where > 0 and (" (" .. table.concat(where, ", ") .. ")") or "")
		end
		step({ icon = "Interface\\Icons\\INV_Misc_Food_14", title = "Keep as you go", sub = table.concat(t, ", "), pill = "drops", pillStyle = "mute",
			tip = table.concat(tip, "\n") .. "\nMobs on your way drop these: keep them rather than sell them. The guide says so when they're around you." })
	end
	if not tight then sellSpare() end
	-- 5. the crafts, in skill order. A step whose mat is over your max on the AH (ns.Pricey), or made by a step that's
	-- waiting, waits; the others are yours to do meanwhile, if your skill can learn them yet (2026-12-14, the owner:
	-- "maybe I can do other things in my plan in the meantime? otherwise I feel stuck")
	local sellAH, sellV = {}, {}
	local waitOn, pricey = {}, {}
	for _, b in ipairs(nx.buys or {}) do
		local p = not b.vendor and ns.Pricey and ns.Pricey(b.item)
		if p then waitOn[b.item] = name(b.item); pricey[#pricey + 1] = { item = b.item, p = p } end
	end
	if #pricey > 0 then
		local parts = {}
		for _, x in ipairs(pricey) do
			local hint = ns.GatherHint and ns.GatherHint(x.item)
			parts[#parts + 1] = string.format("%s is over your max on the AH (%s; max %s)%s", name(x.item), money(x.p.u), money(x.p.m),
				hint and (": " .. hint .. ", or wait") or ": wait for it, or raise your max (Details > Settings > Money and AH)")
		end
		items[#items + 1] = { text = "|cffe0a040" .. table.concat(parts, ". ") .. ". Meanwhile, do the steps that aren't waiting.|r" }
	end
	for _, x in ipairs(nx.steps) do
		local s = x.step
		local waiting
		for _, r in ipairs(s.reagents or {}) do
			if waitOn[r.item] and C_Item.GetItemCount(r.item, true, false, true, true) < (r.qty or 1) * x.n then waiting = waitOn[r.item] end
		end
		if waiting and s.item then waitOn[s.item] = waitOn[s.item] or waiting end
		local notYet = #pricey > 0 and not waiting and (s.req or 0) > nx.rank
		local ah = math.min(x.n, s.ah or 0)
		local per = s.made or 1
		local tip = { string.format("Each: %s.", reagentList(s.reagents)) }
		if (s.made or 1) > 1 then tip[#tip + 1] = string.format("Each craft makes %d.", s.made) end
		if ah > 0 then tip[#tip + 1] = string.format("The market takes ~%d in a week at ~%s each.", ah, money(s.sale)) end
		if ah < x.n then tip[#tip + 1] = string.format("The rest go to a vendor for %s each.", money(s.vendor)) end
		if learnFee(s) > 0 then tip[#tip + 1] = select(2, ns.LearnHow(s, prof)) end
		tip[#tip + 1] = "A craft doesn't always give a point: the count is an estimate."
		-- (a mat your later steps use, made now while it gives skill-ups: said so, and kept, not sold. 2026-12-14, the
		-- owner: "Make Coarse Grinding Stone x54, 84 to 90: you think this is a wise move for 6 skills?")
		local later = math.min(x.n * (s.made or 1), s.later or 0)
		-- (the step you're on: less the crafts you've made at this rank, ProfNext's lessMade; past its count, one more at
		-- a time)
		local count, more = x.n, x.more
		if more then tip[#tip + 1] = "Your crafts so far haven't given the point yet: at this color it's a chance each time." end
		-- (to a skill: done when you get there, the count an "about": expectLeft. 2026-12-20, "yes do the skill-target
		-- counts")
		local upTo = x.hi or s.to
		step({ item = s.item, showItem = true, title = more and string.format("Make %s until %d: 1 more, a chance each time", name(s.item), upTo)
				or string.format("Make %s until %d (about %d%s)", name(s.item), upTo, count,
					x.made and string.format(" more, %d made", x.made) or ""),
			sub = string.format("%s%s%d to %d · %s%s", waiting and ("Waiting for " .. waiting .. " · ") or "",
				learnFee(s) > 0 and ns.LearnHow(s, prof) or "",
				x.lo or math.max(s.from, nx.rank), x.hi or s.to, reagentList(s.reagents),
				later > 0 and string.format(" · keep them: your later steps use %d", later) or ""),
			pill = waiting and "waiting" or (notYet and ("from " .. s.req)) or nil, pillStyle = (waiting or notYet) and "warn" or nil,
			tip = table.concat(tip, "\n") })
		-- what's left to sell: the crafts still to make, and the ones of this batch you've made and still hold (bags or
		-- bank); those you've posted or sold are done
		local held = 0
		if (x.done or 0) > 0 and s.item then
			held = math.min(x.done * per, C_Item.GetItemCount(s.item, true, false, true, true) or 0)
		end
		local made = math.max(0, x.n * per + held - later)
		local ahN = math.min(x.n + math.ceil(held / per), s.ah or 0) * per
		if ahN > 0 and made > 0 then sellAH[#sellAH + 1] = string.format("%s x%d", name(s.item), math.min(made, ahN)) end
		if made - ahN > 0 then sellV[#sellV + 1] = string.format("%s x%d", name(s.item), made - ahN) end
	end
	-- 6. sell what you made: that's what pays the mats back
	if #sellAH > 0 or #sellV > 0 then
		local parts = {}
		if #sellAH > 0 then parts[#parts + 1] = "AH: " .. table.concat(sellAH, ", ") end
		if #sellV > 0 then parts[#parts + 1] = "vendor: " .. table.concat(sellV, ", ") end
		step({ icon = "Interface\\Icons\\INV_Misc_Coin_01", title = #sellAH > 0 and "Post them on the AH" or "Sell them to a vendor",
			sub = table.concat(parts, " · "), tip = "Selling them is what pays the mats back (the AH panel's Post tab lists them)." })
	end
	-- the mats, checked against what you have
	local have_ = {}
	for _, x in ipairs(nx.mats) do
		have_[#have_ + 1] = string.format("%s %d/%d", name(x.item), math.min(x.have, x.need), x.need)
	end
	if #have_ > 0 then items[#items + 1] = { text = GREY .. "Mats you have: " .. table.concat(have_, " · ") .. "|r" } end
	-- the rest of the stretch, blocked until you have more gold (selling what you make above pays for it)
	local lt = nx.later
	if lt then
		items[#items + 1] = { header = "Then, with more gold", note = string.format("~%s more than your %s spare", money(lt.more), money(lt.cash)) }
		if #nx.steps == 0 then
			items[#items + 1] = { text = GREY .. "Nothing fits your gold yet: the first craft's mats cost more than you have spare (your reserve keeps some back).|r" }
		end
		for _, x in ipairs(lt.steps) do
			local s = x.step
			items[#items + 1] = { item = s.item, showItem = true, dim = true, title = string.format("Make %s until %d (about %d)", name(s.item), x.hi, x.n),
				sub = string.format("%s%d to %d · %s", learnFee(s) > 0 and ns.LearnHow(s, prof) or "", x.lo, x.hi,
					reagentList(s.reagents)), pill = "needs gold", pillStyle = "warn",
				tip = "Blocked: its mats need more gold than you have spare. Sell what you make above, then this moves up." }
		end
	end
end

-- One profession's page (2026-12-07, the owner: "If I click 'your climb' it sends me to this page with every
-- profession, it's not very user friendly at all"): the one you clicked (ns.ShowProfession), else the one whose window
-- is open, else your first crafting one, in full on top; the others one folded row each below it, a click unfolds one.
-- Cooking and First Aid are here too, and a profession the companion hasn't planned yet shows its rank and trainer.
local FOLD_OPEN, FOLD_SHUT = "Interface\\Buttons\\UI-MinusButton-Up", "Interface\\Buttons\\UI-PlusButton-Up"
local SECONDARY = { Cooking = true, ["First Aid"] = true }

local function profOrder(me, pp)
	local list, seen = {}, {}
	local live = (me == ns.PlayerName() and ns.LiveProfessions) and ns.LiveProfessions() or {}
	for prof in pairs(pp or {}) do list[#list + 1] = prof; seen[prof] = true end
	for prof in pairs(live) do
		if not seen[prof] and not (ns.GATHER_ONLY and ns.GATHER_ONLY[prof]) and ns.ProfessionKey and ns.ProfessionKey(prof) then
			list[#list + 1] = prof
			seen[prof] = true
		end
	end
	local focus = ns.craftFocus
	if not (focus and seen[focus]) then focus = ns.ProfCoachProf and ns.ProfCoachProf() end
	table.sort(list, function(a, b)
		if a == focus or b == focus then return a == focus end
		if (SECONDARY[a] or false) ~= (SECONDARY[b] or false) then return not SECONDARY[a] end
		return a < b
	end)
	return list, live
end

local function foldOpen(prof)
	return ns.db ~= nil and ns.db.settings.craftOpen ~= nil and ns.db.settings.craftOpen[prof] == true
end
local function toggleFold(prof)
	if not ns.db then return end
	ns.db.settings.craftOpen = ns.db.settings.craftOpen or {}
	ns.db.settings.craftOpen[prof] = not foldOpen(prof) or nil
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- (the trainer for the next rank is on Professions' first tab, "Your professions": it was on both tabs, 2026-12-11)

-- every profession side by side, 1 to 300 on your auction house's prices (plan.profCompare, profplan.compare,
-- 2026-12-20): which one to pick. Open by itself for a character with no crafting profession; folded after its own
-- climbs otherwise
local COMPARE_KEY = "_compare"
local function compareItems(items, mine, open)
	local pc = ns.data and ns.data.plan and ns.data.plan.profCompare
	local rows = pc and pc.rows
	if type(rows) ~= "table" or #rows == 0 then return end
	local plain = function(c) return ns.UI.Plain(ns.Money(c or 0)) end
	items[#items + 1] = { header = "Choosing a profession", note = "1 to 300 on your auction house's prices" }
	if not open then
		items[#items + 1] = { icon = FOLD_SHUT, title = "Compare every profession", sub = "what each costs to reach 300 and what it earns there",
			click = "Click: show it", onClick = function() toggleFold(COMPARE_KEY) end }
		return
	end
	if next(mine) then
		items[#items + 1] = { icon = FOLD_OPEN, title = "Fold the comparison", click = "Click: fold it", onClick = function() toggleFold(COMPARE_KEY) end }
	end
	for _, r in ipairs(rows) do
		local best = type(r.earn) == "table" and r.earn[1] or nil
		local tip = { string.format("To %d: about %s once what you make sells, with up to %s spent along the way.", r.to or 300,
			r.net <= 0 and ("a profit of " .. plain(-r.net)) or plain(r.net), plain(r.capital)) }
		if r.usual then tip[#tip + 1] = string.format("Buying every mat and selling everything you make to a vendor: about %s.", plain(r.usual)) end
		tip[#tip + 1] = string.format("That includes %s for trainer ranks and %s for recipes.", plain(r.train), plain(r.recipes))
		local buys = {}
		for _, m in ipairs(r.mats or {}) do buys[#buys + 1] = string.format("%s x%d", m.name or "?", m.qty or 0) end
		if #buys > 0 then tip[#tip + 1] = "The biggest buys: " .. table.concat(buys, ", ") .. "." end
		if best then
			tip[#tip + 1] = string.format("At the top it earns most from %s: %s each, about %s a week%s.", best.name or "?", plain(best.profit),
				best.per_week >= 10 and string.format("%d", best.per_week) or tostring(best.per_week),
				best.cooldown and string.format(" (one every %s)", best.cooldown >= 86400 and string.format("%d days", math.floor(best.cooldown / 86400 + 0.5))
					or string.format("%d hours", math.floor(best.cooldown / 3600 + 0.5))) or "")
		end
		if (r.to or 300) < 300 and r.stop then tip[#tip + 1] = string.format("It stops at %d: %s.", r.to, r.stop) end
		tip[#tip + 1] = string.format("Worked out %s from the prices then.", ns.Ago(pc.at))
		items[#items + 1] = { icon = ns.ProfIcon and ns.ProfIcon(r.prof) or nil, title = r.prof .. (mine[r.prof] and " (yours)" or ""),
			sub = string.format("Up to %s spent along the way · about %d crafts%s", plain(r.capital), r.crafts or 0,
				best and string.format(" · best earner at the top: %s, %s/wk", best.name or "?", plain(best.weekly)) or ""),
			value = gain(-(r.net or 0)), pill = (r.net or 0) <= 0 and "pays for itself" or nil, pillStyle = "good",
			tip = table.concat(tip, "\n") }
	end
	items[#items + 1] = { text = GREY .. "The figure on the right is what each one costs once you sell what you make at the market's pace. "
		.. "Herbalism, Mining and Skinning cost nothing to level: you earn as you gather.|r" }
end

local function smithingItems(me)
	local items = {}
	local pp = ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	local list, live = profOrder(me, pp)
	if #list == 0 then
		items[#items + 1] = { text = me .. " has no crafting profession plan yet (the companion needs to have seen your recipes: open your profession window once)." }
		compareItems(items, {}, true)
		return items
	end
	for i, prof in ipairs(list) do
		local pl = pp and pp[prof]
		local lv = live[prof]
		local rank = (lv and lv.rank) or (pl and pl.from) or 0
		local max = (lv and lv.max) or (pl and pl.capNow) or 0
		local open = i == 1 or foldOpen(prof)
		items[#items + 1] = { header = string.format("%s %d/%d", prof, rank, max), note = i == 1 and "your climb" or nil }
		if not open then
			local fp = prof
			items[#items + 1] = { icon = FOLD_SHUT, title = "Show " .. prof, sub = "its next steps and mats",
				click = "Click: show it", onClick = function() toggleFold(fp) end }
		elseif not pl then
			items[#items + 1] = { text = GREY .. "No plan for it yet: the Goldfang companion plans it on its next run (open its window once so it sees your recipes).|r" }
		else
			if i > 1 then
				local fp = prof
				items[#items + 1] = { icon = FOLD_OPEN, title = "Fold " .. prof, click = "Click: fold it", onClick = function() toggleFold(fp) end }
			end
			nextItems(items, me, prof, pl)
		end
		if open and pl then   -- (the whole climb: what's after the next stretch)
		items[#items + 1] = { header = "The whole climb", note = "mats bought as you go, products sold" }
		for _, m in ipairs(pl.milestones or {}) do
			items[#items + 1] = { title = "To " .. m.skill, sub = crafted(m.crafts), value = gain(-m.net),
				pill = m.net <= 0 and "pays for itself" or "costs", pillStyle = m.net <= 0 and "good" or "warn",
				tip = string.format("~%s of mats bought as you go; %s once the products sell.", ns.UI.Plain(ns.Money(m.capital)),
					m.net <= 0 and ("+" .. ns.UI.Plain(ns.Money(-m.net)) .. " overall") or ("~" .. ns.UI.Plain(ns.Money(m.net)) .. " net cost")),
				icon = ns.ProfIcon(prof) }
		end
		local sv = ns.ProfSaving and ns.ProfSaving(pl)
		if sv then
			items[#items + 1] = { title = "What this plan saves you", sub = sv.sub, value = ns.UI.Coin(sv.saved, true),
				pill = "saves", pillStyle = "good", tip = sv.tip, icon = "Interface\\Icons\\INV_Misc_Coin_02" }
		end
		local learn, learnCost, bought = 0, 0, {}
		for _, t in ipairs(pl.training or {}) do
			if t.cap then
				local v = t.how == "book" and ns.RankBookVendor and ns.RankBookVendor(t.item)
				local zone = v and ns.ZoneName and ns.ZoneName(v.area)
				local how = (t.how == "book" and string.format("The %s, from %s", t.itemName or "book",
						v and string.format("%s%s", v.who or "a vendor", zone and (", " .. zone) or "") or "a vendor"))
					or (t.how == "quest" and "A quest") or "At the trainer"
				local from = t.skill and string.format(", from skill %d", t.skill) or ""
				items[#items + 1] = { title = string.format("%s (to %d)", RANK_NAME[t.cap] or "Next rank", t.cap),
					sub = string.format("%s%s%s", how, from, (t.level or 0) > 0 and string.format(", level %d", t.level) or ""),
					value = (t.fee or 0) > 0 and ns.UI.Coin(t.fee, true) or nil, icon = RANK_ICON }
			else
				learn, learnCost = learn + 1, learnCost + (t.fee or 0)
				if t.buy then
					bought[#bought + 1] = string.format("%s, %s: %s", t.buy.name or t.recipe or "?", t.buy.where == "ah" and "on the AH" or "from a vendor",
						ns.UI.Plain(ns.Money(t.fee or 0)))
				end
			end
		end
		if learn > 0 then
			items[#items + 1] = { title = string.format(learn == 1 and "%d recipe to learn on the way" or "%d recipes to learn on the way", learn),
				sub = #bought > 0 and string.format("%d of them bought as recipe items · included in the totals above", #bought) or "Included in the totals above",
				value = ns.UI.Coin(learnCost, true), icon = RANK_ICON,
				tip = #bought > 0 and ("Recipes you buy:\n" .. table.concat(bought, "\n")) or nil }
		end
		if pl.stop then items[#items + 1] = { text = string.format("Stops at %d: %s.", pl.to or 0, pl.stop) } end
		local mats = {}
		for i, m in ipairs(pl.mats or {}) do
			if i > 5 then break end
			mats[#mats + 1] = string.format("%s x%d", m.name or "?", m.qty or 0)
		end
		if #mats > 0 then
			items[#items + 1] = { text = "Mats for the whole climb: " .. table.concat(mats, ", ") .. ". Mats you gather yourself save buying them, but they're mats you won't sell." }
		end
		if pl.earn and #pl.earn > 0 then
			items[#items + 1] = { header = "What it earns", note = "selling ~10% of the region's sales" }
			for _, e in ipairs(pl.earn) do
				local src = e.skill and e.skill > 1 and ("Skill " .. e.skill) or (e.source == "trainer" and "From the trainer" or "Recipe from a drop, quest or vendor")
				items[#items + 1] = { item = e.item, title = e.name or "?", sub = string.format("%s · %s each", src, ns.UI.Plain(ns.Money(e.profit))),
					value = gain(e.weekly) .. "/wk", pill = string.format("~%s/wk", e.per_week >= 10 and string.format("%d", e.per_week) or e.per_week),
					pillStyle = "info", showItem = true, tip = string.format("+%s each; the market takes ~%s a week at a 10%% share.",
						ns.UI.Plain(ns.Money(e.profit)), e.per_week) }
			end
		end
		end
	end
	local mine = {}
	for _, prof in ipairs(list) do mine[prof] = true end
	compareItems(items, mine, foldOpen(COMPARE_KEY))
	return items
end


P.RANK_ICON = RANK_ICON
P.smithingItems = smithingItems

-- one profession's next stretch as rows (the skill-up panel beside the profession window, ProfCoach.lua), or nil
function ns.CraftingStretchItems(prof)
	local me = ns.PlayerName and ns.PlayerName()
	local pl = me and ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	pl = pl and pl[prof]
	if not pl then return nil end
	local items = {}
	local ok = pcall(function() nextItems(items, me, prof, pl) end)
	return ok and #items > 0 and items or nil
end

-- What your crafting keeps out of the Post tab and the sell lists: every mat your climbs still need on the way to the
-- cap each is planned to, and what those are made from (each step's reagents, from where you are now), with the Buy
-- tab's stretch. {item = qty}, and {item = profession}. Off (Details > Settings > Money and AH > Keep mats for my
-- professions): the Buy tab's stretch only. (2026-12-14, the owner, his Gold Bars for Golden Rod x11 on the Post tab:
-- only a stretch added to the Buy tab was kept, "I'm always scared im going to sell something I need")
local KEEP_FOR = 5
local keepKept, keepProf, keepAt, keepWho = nil, nil, -1e9, nil
function ns.CraftKeepOn() return not (ns.db and ns.db.settings and ns.db.settings.keepCraftMats == false) end
function ns.CraftKeep(me)
	local now = GetTime and GetTime() or 0
	if keepKept and keepWho == me and now - keepAt < KEEP_FOR then return keepKept, keepProf end
	local out, prof = {}, {}
	for item, q in pairs(ns.CraftReserved and ns.CraftReserved(me) or {}) do out[item] = q end
	if ns.CraftKeepOn() then
		local live = ns.LiveProfessions and ns.LiveProfessions() or {}
		for p, pl in pairs(me and ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me] or {}) do
			local rank = (live[p] and live[p].rank) or pl.from or 0
			local need = {}
			for _, m in ipairs(pl.milestones or {}) do
				if (m.skill or 0) > rank then
					local per = {}
					for _, st in ipairs(m.steps or {}) do
						if (st.to or math.huge) > rank then
							for _, r in ipairs(st.reagents or {}) do
								per[r.item] = (per[r.item] or 0) + (st.n or 1) * (r.qty or 1)
							end
						end
					end
					for _, x in ipairs(m.mats or {}) do   -- (the stretch's mats, where its steps don't name as many)
						if (x.qty or 0) > (per[x.item] or 0) then per[x.item] = x.qty end
					end
					for item, q in pairs(per) do need[item] = (need[item] or 0) + q end
				end
			end
			for item, q in pairs(need) do
				if q > (out[item] or 0) then out[item] = q end
				prof[item] = prof[item] or p
			end
		end
	end
	keepKept, keepProf, keepAt, keepWho = out, prof, now, me
	return out, prof
end
function ns.CraftKeepReset() keepKept = nil end   -- (tests)
