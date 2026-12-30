-- One profession's page in Details, and the professions side by side. Compiled when it's first opened (ns.LaterFile):
-- 2026-12-27, the memory budget
local _, core = ...
core.LaterFile("ProfPage", "P.smithingItems", [==[
local _, ns = ...
local P = ns.P
local GREY, RANK_NAME, crafted, gain, RANK_ICON, profOrder, nextItems = P.GREY, P.RANK_NAME, P.crafted, P.gain, P.RANK_ICON, P.profOrder, P.nextItems
local FOLD_OPEN, FOLD_SHUT = "Interface\\Buttons\\UI-MinusButton-Up", "Interface\\Buttons\\UI-PlusButton-Up"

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
	-- (without the companion it's worked out here, once it's opened: CraftPlan.lua)
	local alone = not (ns.data and ns.data.plan) and ns.craftData ~= nil
	local pc = (open or not alone) and ns.ProfCompare() or nil
	local rows = pc and pc.rows
	if not alone and (type(rows) ~= "table" or #rows == 0) then return end
	local plain = function(c) return ns.UI.Plain(ns.Money(c or 0)) end
	items[#items + 1] = { header = "Choosing a profession", note = not alone and "1 to 300 on your auction house's prices" or not open and "1 to 300"
		or pc and pc.yours > pc.region and "1 to 300 at the prices of your own scans" or "1 to 300 at your region's prices" }
	if not open then
		items[#items + 1] = { icon = FOLD_SHUT, title = "Compare every profession", sub = "what each costs to reach 300 and what it earns there",
			click = "Click: show it", onClick = function() toggleFold(COMPARE_KEY) end }
		return
	end
	if next(mine) then
		items[#items + 1] = { icon = FOLD_OPEN, title = "Fold the comparison", click = "Click: fold it", onClick = function() toggleFold(COMPARE_KEY) end }
	end
	if not rows then
		items[#items + 1] = { text = GREY .. "Working out what each profession costs. It takes a few seconds.|r" }
		return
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
		if (r.to or 300) < 300 and r.stop then tip[#tip + 1] = ns.ClimbStop(r) end
		tip[#tip + 1] = string.format("Worked out %s from the prices then.", ns.Ago(pc.at))
		items[#items + 1] = { icon = ns.ProfIcon and ns.ProfIcon(r.prof) or nil, title = r.prof .. (mine[r.prof] and " (yours)" or ""),
			sub = string.format("Up to %s spent along the way · about %d crafts%s", plain(r.capital), r.crafts or 0,
				best and string.format(" · best earner at the top: %s, %s/wk", best.name or "?", plain(best.weekly)) or ""),
			value = gain(-(r.net or 0)), pill = (r.net or 0) <= 0 and "pays for itself" or nil, pillStyle = "good",
			tip = table.concat(tip, "\n") }
	end
	items[#items + 1] = { text = GREY .. "The figure on the right is what you end up with once you sell what you make at the market's pace: + is gold made, - is what it costs. "
		.. "Herbalism, Mining and Skinning cost nothing to level: you earn as you gather.|r" }
end

P.smithingItems = function(me)
	local items = {}
	local pp = ns.ProfPlans(me)
	local alone = not (ns.HasCompanion and ns.HasCompanion())
	local list, live = profOrder(me, pp)
	if #list == 0 then
		-- (a bank character with no profession was told to open a profession window: 2026-12-23, the advice review)
		local L = ns.LiveProfessions and me == (ns.PlayerName and ns.PlayerName()) and ns.LiveProfessions() or nil
		local gathers = L and next(L) ~= nil   -- (or gathering alone, which has no recipes to see)
		for p in pairs(L or {}) do if p ~= "Mining" and p ~= "Herbalism" and p ~= "Skinning" and p ~= "Fishing" then gathers = false end end
		items[#items + 1] = { text = me .. ((L and not next(L)) and " has no professions" .. ". The table below compares them, should you want one here."
			or gathers and " has gathering professions, which level for nothing as you gather. The table below compares the ones that craft."
			or " has no crafting profession plan yet (the companion needs to have seen your recipes: open your profession window once).") }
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
			items[#items + 1] = { text = GREY .. (alone and ns.CraftPlanWords(prof) or
				"No plan for it yet: the Goldfang companion plans it on its next run (open its window once so it sees your recipes).") .. "|r" }
		else
			if i > 1 then
				local fp = prof
				items[#items + 1] = { icon = FOLD_OPEN, title = "Fold " .. prof, click = "Click: fold it", onClick = function() toggleFold(fp) end }
			end
			local whose, how = ns.ProfPlanPrices(pl)
			if whose then items[#items + 1] = { text = GREY .. whose .. "." .. (how and " " .. how or "") .. "|r" } end
			nextItems(items, me, prof, pl)
		end
		if open and pl then   -- (the whole climb: what's after the next stretch)
		if #(pl.milestones or {}) > 0 then items[#items + 1] = { header = "The whole climb", note = "mats bought as you go, products sold" } end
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
		if pl.stop then items[#items + 1] = { text = ns.ClimbStop(pl) } end
		local mats = {}
		for i, m in ipairs(pl.mats or {}) do
			if i > 5 then break end
			mats[#mats + 1] = string.format("%s x%d", m.name or "?", m.qty or 0)
		end
		if #mats > 0 then
			items[#items + 1] = { text = "Mats for the whole climb: " .. table.concat(mats, ", ") .. ". Mats you gather yourself save buying them, but they're mats you won't sell." }
		end
		if pl.earn and #pl.earn > 0 then
			-- (its sale price is the lower of your AH's and the region's: Living Essence "3g 50s each" here, "+5g 88s" by today's
			-- price in Crafting margins. And transmutes share one cooldown, the game's own data: Arcanite's 37g, Living Essence's
			-- 25g and Essence of Water's 20g a week read as 82g. 2026-12-24, the play review)
			items[#items + 1] = { header = "What it earns", note = "a week, at most ten a day and a tenth of what the region buys, at the lower of your AH's price and the region's" }
			local first
			for _, e in ipairs(pl.earn) do
				local src = e.skill and e.skill > 1 and ("Skill " .. e.skill) or (e.source == "trainer" and "From the trainer" or "Recipe from a drop, quest or vendor")
				local instead = e.shared and first
				if e.shared and not first then first = e.name or "?" end
				items[#items + 1] = { item = e.item, title = e.name or "?", sub = string.format("%s · %s each%s", src, ns.UI.Plain(ns.Money(e.profit)),
						instead and " · instead of " .. instead or ""),
					value = (instead and "or " or "") .. gain(e.weekly) .. "/wk", pill = string.format("~%s/wk", e.per_week >= 10 and string.format("%d", e.per_week) or e.per_week),
					pillStyle = instead and "mute" or "info", showItem = true, tip = string.format("+%s each, and about %s a week.%s",
						ns.UI.Plain(ns.Money(e.profit)), e.per_week, e.shared and "\nTransmutes share one cooldown: making one puts off all the others." or "") }
			end
		end
		end
	end
	local mine = {}
	for _, prof in ipairs(list) do mine[prof] = true end
	compareItems(items, mine, foldOpen(COMPARE_KEY))
	return items
end
]==])
