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

local function scanRecipes()
	local T = C_TradeSkillUI
	if not (T and T.GetAllRecipeIDs and T.GetRecipeInfo and ns.db) then return end
	if (T.IsTradeSkillLinked and T.IsTradeSkillLinked()) or (T.IsTradeSkillGuild and T.IsTradeSkillGuild()) then return end   -- someone else's
	ns.db.known = ns.db.known or {}
	local key, changed = ns.CharKey(), false
	ns.db.known[key] = ns.db.known[key] or {}
	for _, id in ipairs(T.GetAllRecipeIDs() or {}) do
		local info = T.GetRecipeInfo(id)
		if info and info.learned and not ns.db.known[key][id] then ns.db.known[key][id], changed = true, true end
	end
	if changed and ns.RefreshPlan then ns.RefreshPlan() end
end

local recipeWatch = CreateFrame("Frame")
for _, e in ipairs({ "TRADE_SKILL_SHOW", "TRADE_SKILL_LIST_UPDATE" }) do pcall(recipeWatch.RegisterEvent, recipeWatch, e) end
recipeWatch:SetScript("OnEvent", function() pcall(scanRecipes) end)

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
	local function addMake(item, qty, prof)
		if not mk[item] then mk[item] = { item = item, qty = 0, prof = prof }; makes[#makes + 1] = mk[item] end
		mk[item].qty = mk[item].qty + qty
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
					addMake(item, crafts * (r.out or 1), way.prof)   -- after its inputs: smelt Tin Bar before Bronze Bar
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
function ns.ProfNext(me, prof, pl)
	local live = me == ns.PlayerName() and ns.LiveProfessions and ns.LiveProfessions()[prof]
	local rank = (live and live.rank) or pl.from or 0
	for _, m in ipairs(pl.milestones or {}) do
		if m.skill > rank and m.steps then
			local all = {}
			for _, s in ipairs(m.steps) do
				if s.to > rank then
					local n, lo = s.n, math.max(s.from, rank)
					if rank > s.from and s.to > s.from then n = math.ceil(s.n * (s.to - rank) / (s.to - s.from)) end
					all[#all + 1] = { step = s, n = n, lo = lo, hi = s.to }
				end
			end
			local full = craftBatch(m, all, pl)
			local cash = me == ns.PlayerName() and math.max(0, GetMoney() - ns.Reserve()) or nil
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
						if lo > 0 then now[#now + 1] = { step = x.step, n = lo, lo = x.lo, hi = reach } end
						later[#later + 1] = { step = x.step, n = x.n - lo, lo = lo > 0 and reach or x.lo, hi = x.hi }
						for j = i + 1, #all do later[#later + 1] = all[j] end
						break
					end
				end
			end
			local b = (#later > 0) and craftBatch(m, now, pl) or full
			b.rank, b.milestone, b.steps = rank, m, now
			if #later > 0 then b.later = { steps = later, more = full.cost - b.cost, cash = cash } end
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

-- The next stretch as one checklist, in the order you do it: buy (AH, vendor), take from the bank, make the bars,
-- craft, post. Every count is live (your bags, bank and skill), so a step drops off once it's done.
local function nextItems(items, me, prof, pl)
	local nx = ns.ProfNext(me, prof, pl)
	if not nx then return end
	local m = nx.milestone
	items[#items + 1] = { header = string.format("Next: %d to %d", nx.rank, m.skill),
		note = m.net <= 0 and ("pays for itself, +" .. ns.UI.Plain(ns.Money(-m.net))) or ("~" .. ns.UI.Plain(ns.Money(m.net)) .. " net cost") }
	items[#items + 1] = { text = GREY .. "Do these in order. Each step drops off once it's done.|r" }
	local k = 0
	local function step(row)
		k = k + 1
		row.title = k .. ". " .. row.title
		items[#items + 1] = row
	end
	local function money(c) return ns.UI.Plain(ns.Money(c or 0)) end

	-- 1. buy on the AH (one click puts them on the AH panel's Buy tab)
	local ah, ahTip, ahCost, vend, vendTip, vendCost = {}, {}, 0, {}, {}, 0
	for _, b in ipairs(nx.buys) do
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
	if #ah > 0 then
		local on = ns.CraftBuyOn(me, prof, m.skill)
		step({ icon = "Interface\\Icons\\INV_Misc_Coin_02", title = "Buy on the AH", sub = table.concat(ah, ", "),
			value = ns.UI.Coin(ahCost, true), pill = on and "on Buy tab" or "add to Buy tab", pillStyle = on and "good" or "info",
			tip = table.concat(ahTip, "\n") .. "\nThe cheapest way to get each mat, minus what you have.",
			click = on and "Click: take them off the AH panel's Buy tab." or "Click: put them on the AH panel's Buy tab (one click per buy there).",
			onClick = function() ns.SetCraftBuy(me, prof, (not on) and m.skill or nil) end })
	end
	-- 2. buy from a vendor
	if #vend > 0 then
		step({ icon = "Interface\\Icons\\INV_Misc_Bag_10", title = "Buy from a trade supplies vendor", sub = table.concat(vend, ", "),
			value = ns.UI.Coin(vendCost, true), pill = "vendor", pillStyle = "mute",
			tip = table.concat(vendTip, "\n") .. "\nAt a vendor that sells them, the Goldfang Vendor panel buys what's needed: one click each." })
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
		step({ icon = "Interface\\Icons\\INV_Letter_15", title = "Mail from your alts", sub = table.concat(t, ", "), pill = "mail", pillStyle = "mute",
			tip = table.concat(tip, "\n") .. "\nYours already: no need to buy them. Counts are from the companion's last look." })
	end
	-- 4. make the mats you make yourself (bars before what they go into)
	if #nx.makes > 0 then
		local t, by = {}, nil
		for _, x in ipairs(nx.makes) do
			t[#t + 1] = string.format("%s x%d", name(x.item), x.qty)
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
	-- 5. the crafts, in skill order
	local sellAH, sellV = {}, {}
	for _, x in ipairs(nx.steps) do
		local s = x.step
		local ah = math.min(x.n, s.ah or 0)
		local tip = { string.format("Each: %s.", reagentList(s.reagents)) }
		if (s.made or 1) > 1 then tip[#tip + 1] = string.format("Each craft makes %d.", s.made) end
		if ah > 0 then tip[#tip + 1] = string.format("The market takes ~%d in a week at ~%s each.", ah, money(s.sale)) end
		if ah < x.n then tip[#tip + 1] = string.format("The rest go to a vendor for %s each.", money(s.vendor)) end
		if learnFee(s) > 0 then tip[#tip + 1] = string.format("Learn the recipe at the %s trainer first (%s).", prof, money(s.learn)) end
		tip[#tip + 1] = "A craft doesn't always give a point: the count is an estimate."
		step({ item = s.item, showItem = true, title = string.format("Make %s x%d", name(s.item), x.n),
			sub = string.format("%s%d to %d · %s", learnFee(s) > 0 and ("Learn it (" .. money(s.learn) .. ") · ") or "",
				x.lo or math.max(s.from, nx.rank), x.hi or s.to, reagentList(s.reagents)),
			tip = table.concat(tip, "\n") })
		local made = x.n * (s.made or 1)
		if ah > 0 then sellAH[#sellAH + 1] = string.format("%s x%d", name(s.item), math.min(made, ah * (s.made or 1))) end
		if ah < x.n then sellV[#sellV + 1] = string.format("%s x%d", name(s.item), made - ah * (s.made or 1)) end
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
			items[#items + 1] = { item = s.item, showItem = true, dim = true, title = string.format("Make %s x%d", name(s.item), x.n),
				sub = string.format("%s%d to %d · %s", learnFee(s) > 0 and ("Learn it (" .. money(s.learn) .. ") · ") or "", x.lo, x.hi,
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

-- the trainer row for the next rank (Professions.lua's ns.ProfessionTrainerLine): a click points the arrow
local function trainerRow(items, prof, rank, max)
	local tl = ns.ProfessionTrainerLine and ns.ProfessionTrainerLine({ name = prof, rank = rank, max = max })
	if not tl then return end
	items[#items + 1] = { icon = RANK_ICON, title = tl.text, tip = tl.tip, onClick = tl.onClick,
		pill = tl.ready and "train" or nil, pillStyle = "warn",
		click = tl.onClick and (tl.tip and tl.tip:match("Click: [^\n]+$")) or nil }
end

local function smithingItems(me)
	local items = {}
	local pp = ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	local list, live = profOrder(me, pp)
	if #list == 0 then
		return { { text = me .. " has no crafting profession plan yet (the companion needs to have seen your recipes: open your profession window once)." } }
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
			items[#items + 1] = { icon = FOLD_SHUT, title = "Show " .. prof, sub = "its next steps, mats and trainer",
				click = "Click: show it", onClick = function() toggleFold(fp) end }
		elseif not pl then
			trainerRow(items, prof, rank, max)
			items[#items + 1] = { text = GREY .. "No plan for it yet: the Goldfang companion plans it on its next run (open its window once so it sees your recipes).|r" }
		else
			if i > 1 then
				local fp = prof
				items[#items + 1] = { icon = FOLD_OPEN, title = "Fold " .. prof, click = "Click: fold it", onClick = function() toggleFold(fp) end }
			end
			nextItems(items, me, prof, pl)
			trainerRow(items, prof, rank, max)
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
		local learn, learnCost = 0, 0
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
			end
		end
		if learn > 0 then
			items[#items + 1] = { title = string.format("%d recipes to learn on the way", learn), sub = "Included in the totals above",
				value = ns.UI.Coin(learnCost, true), icon = RANK_ICON }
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
	return items
end


P.RANK_ICON = RANK_ICON
P.smithingItems = smithingItems
