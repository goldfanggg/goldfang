-- The plan as text, for a character the companion hasn't planned for (ns.SummaryText uses it then). Compiled when it's first
-- asked for (ns.LaterFile)
local _, core = ...
core.LaterFile("PlanText", "PlanText", [==[
local _, ns = ...
local P = ns.P
local WHITE, VERDICT, knows, have, GREY, GOLD, RED, GREEN, adviceFor, crafted, gatherLines, name, RANK_NAME = unpack(P.planText)
local function profPlanLines(me, add)
	local pp = ns.ProfPlans(me)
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
		if pl.stop then add("  " .. GREY .. ns.ClimbStop(pl) .. "|r") end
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
]==])
