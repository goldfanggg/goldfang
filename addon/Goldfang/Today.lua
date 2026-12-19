-- The Today tab and the Next box's model: the next steps (ns.SummaryText), trainers, and the row helpers
-- the other views share (gain, step clicks).
local _, ns = ...
local P = ns.P
local num, GOLD, GREY, GREEN, RED, WHITE, have, name, adviceFor, crafted = P.num, P.GOLD, P.GREY, P.GREEN, P.RED, P.WHITE, P.have, P.name, P.adviceFor, P.crafted
-- 2026-11-22: another character's goal by its own name ("Tarn's Mount at 40"): the bank and alt lines always said
-- "Tarn's mount", whatever the goal was (it's settable)
-- the goal's figures now and how they read (Gold.lua's ns.GoalNow and ns.GoalWords: the same everywhere, 2026-12-11)
local function goalNow(g, me)
	return (ns.GoalNow and ns.GoalNow(g, me)) or { total = g.total or 0, gold = g.gold or g.total or 0, goods = 0,
		target = g.target or 0, pct = g.pct or 0, short = g.short or 0 }
end
local function goalWords(n)
	return ns.GoalWords and ns.GoalWords(n) or (ns.UI.PlainShort(n.gold or 0) .. " / " .. ns.UI.PlainShort(n.target or 0))
end
P.goalNow, P.goalWords = goalNow, goalWords

local function ownerGoal(g)
	return (g.owner:match("^(%S+)") or g.owner) .. "'s " .. (g.name or "goal")
end
-- an advisor option that is a training step ("train:<character>:<profession>"), optionally for one character
-- Where to find a trainer: one of your side's in your current zone if there is one, else a capital.
-- kind: a profession ("Skinning") or "Class" .. class ("ClassWarrior"). 2026-11-22: the list has both factions'
-- trainers, each with the side it serves (t.side "H", "A" or "AH"; none in older data, which was your side's only).
local CAPITALS = {
	Horde = { 1454, 1456, 1458 },      -- Orgrimmar, Thunder Bluff, Undercity
	Alliance = { 1453, 1455, 1457 },   -- Stormwind, Ironforge, Darnassus
}
function ns.TrainerWhere(kind)
	local all = ns.data and ns.data.trainers and ns.data.trainers[kind]
	if not all or #all == 0 then return nil end
	local mine = ns.Side()
	local list = {}
	for _, t in ipairs(all) do
		if not (mine and t.side) or t.side:find(mine, 1, true) then list[#list + 1] = t end
	end
	if #list == 0 then return nil end
	local here = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pick
	for _, t in ipairs(list) do if t.map == here then pick = t; break end end
	-- (your side's capitals. 2026-12-13, the undefined-globals check: this read a global `side` that's never set, so
	-- every character was looked up in the Horde's capitals and the Alliance got the list's first trainer)
	for _, cap in ipairs(mine == "A" and CAPITALS.Alliance or CAPITALS.Horde) do
		if pick then break end
		for _, t in ipairs(list) do if t.map == cap then pick = t; break end end
	end
	pick = pick or list[1]
	local info = C_Map and C_Map.GetMapInfo and C_Map.GetMapInfo(pick.map)
	return string.format("%s %.1f, %.1f", (info and info.name) or ("map " .. pick.map), pick.x, pick.y)
end

-- Your professions now, from the game (GetProfessions / GetProfessionInfo, as profession addons read them on Forever):
-- {name = {rank, max}}. The pipeline only sees a new rank after you log out, so a rank you just trained is checked here.
-- (by English name on any client: the skill line it gives, ns.ProfessionKey; 2026-11-30, other languages)
function ns.LiveProfessions()
	local out = {}
	if not (GetProfessions and GetProfessionInfo) then return out end
	local list = { GetProfessions() }
	for i = 1, select("#", GetProfessions()) do
		local index = list[i]
		if index then
			local gameName, icon, rank, maxRank, _, _, line = GetProfessionInfo(index)
			local name = type(gameName) == "string" and ((ns.ProfessionKey and ns.ProfessionKey(gameName, line)) or gameName)
			if name and type(maxRank) == "number" then out[name] = { rank = rank, max = maxRank, icon = icon } end
		end
	end
	return out
end

-- Trained past what the pipeline knows? (its cap for `me` comes from the alt plans: "rank/max")
function ns.TrainedSince(me, prof)
	if me ~= ns.PlayerName() then return false end
	local live = ns.LiveProfessions()[prof]
	local ap = ns.data and ns.data.plan and ns.data.plan.altPlans and ns.data.plan.altPlans[me]
	local known = ap and ap.profs and ap.profs[prof]
	local cap = known and tonumber(tostring(known):match("/(%d+)$"))
	return (live and cap and live.max > cap) and true or false
end

local function trainStep(o)
	local prof = o.key and o.key:match("^train:[^:]+:(.+)$")
	local where = prof and ns.TrainerWhere(prof)
	return o.steps[1] .. (where and (GREY .. " at " .. where .. "|r") or "")
end

-- A bank character (/gf bank on it): it buys, sells and mails, and never levels, so no levelling, questing, gathering or
-- training steps for it (2026-11-14: "assign my bank as a bank so we know it's not going to level").
-- a "Mail X to Y" errand of yours as it stands now: the companion wrote it from what you held when it last saw you, so
-- it's checked against your bags and bank. None left: nil; fewer: the count you have (2026-12-14, the owner's bank told
-- to "Mail Coarse Stone x129 to Code Execution": "my bank doesn't have any stone", it was in the mail by then)
function ns.AltErrandNow(t)
	if not (t and t.kind == "mail" and t.item and C_Item and C_Item.GetItemCount) then return t end
	local have = C_Item.GetItemCount(t.item, true, false, true, true) or 0
	if have <= 0 then return nil end
	if have >= (t.qty or 1) then return t end
	local out = {}
	for k, v in pairs(t) do out[k] = v end
	out.qty = have
	out.title = (t.title or ""):gsub(" x%d+ to ", " x" .. have .. " to ", 1)
	return out
end

function ns.IsBank(name)
	return ns.db ~= nil and ns.db.roles ~= nil and ns.db.roles[name] == "bank"
end

function ns.SetBank(name, on)
	if not ns.db then return end
	ns.db.roles = ns.db.roles or {}
	ns.db.roles[name] = on and "bank" or nil
	if ns.RefreshPlan then ns.RefreshPlan() end
end

local function isTrain(o, who)
	local prefix = "train:" .. (who and (who .. ":") or "")
	return o.key ~= nil and o.key:sub(1, #prefix) == prefix
end

-- The default view: a goal line, a few numbered steps with what each earns, and one line of why.
function ns.SummaryText(me, money)
	local d = ns.data
	ns.headGoalPct = nil
	if not d or not d.plan then return ns.PlanText(me, money) end
	me = me or ns.PlayerName()
	money = money or GetMoney()
	local p, out = ns.BuildPlan(money, me, have), {}
	-- the same plan as data for the window's rows (ns.summaryModel): each step's text plus short fields (title, sub,
	-- value, item, action), and the indented lines under it as notes
	local model = { steps = {}, notes = {} }
	ns.summaryModel = model
	local function add(s)
		out[#out + 1] = s
		local last = model.steps[#model.steps]
		if s ~= "" and last and ns.UI.Plain(s):match("^%s%s") then
			last.notes[#last.notes + 1] = s
		elseif s ~= "" and last then
			model.notes[#model.notes + 1] = s
		end
	end
	local a = adviceFor(me)
	if a and a.goal then
		local g = a.goal
		local other = g.owner and g.owner ~= me
		local n = goalNow(g, me)
		local itemsW = ns.GoalItemsWords and ns.GoalItemsWords(n)
		add(string.format("%s%s%s:|r %s%s|r  %s(%s%d%%, %slevel %d of %d)|r", GOLD, g.name or "Goal",
			other and (" (" .. g.owner .. ")") or "", WHITE, goalWords(n), GREY, itemsW and (itemsW .. "; ") or "",
			math.floor(n.pct * 100 + 0.5), other and (g.owner:match("^(%S+)") .. " ") or "", g.level or 0, g.goalLevel or 0))
		ns.headGoalPct = math.floor(n.pct * 100 + 0.5)
		if g.training and g.training > 0 then
			local cls = (g.cls or ""):sub(1, 1) .. (g.cls or ""):sub(2):lower()
			add(string.format("%s%s for the mount + %s %s spells to %d|r", GREY, ns.MoneyShort(g.mount or 0), ns.MoneyShort(g.training), cls,
				g.goalLevel or 0))
		end
	end
	-- the strategy in one or two lines: what earns the gold, where this screen fits, and whether you're on track
	if a and a.goal then
		local g = a.goal
		if g.owner and g.owner ~= me and ns.IsBank(me) then
			add(string.format("%sPlan: %s. Here (your bank): buy, sell and post at the AH; no leveling.|r", GREY, ownerGoal(g)))
		elseif g.owner and g.owner ~= me then
			add(string.format("%sPlan: %s. Here: level and gather, sell at the AH, and mail spare gold to %s.|r",
				GREY, ownerGoal(g), g.owner:match("^(%S+)")))
		elseif g.route and g.route.segments and #g.route.segments > 0 then
			-- the fastest route to the goal level and gold, from your measured rates, in one line (sources and rates: Details)
			local legs = {}
			for i, sgm in ipairs(g.route.segments) do
				legs[#legs + 1] = string.format("%s%s%s ~%d h %s(+%s)|r", i > 1 and "then " or "", sgm.label,
					sgm.skill and (" at Mining " .. sgm.skill) or "", math.floor((sgm.hours or 0) + 0.5), GREY, ns.MoneyShort(sgm.gold or 0))
			end
			add(string.format("%sRoute (~%d h of play):|r %s%s|r", GOLD, math.floor((g.route.hours or 0) + 0.5), WHITE,
				table.concat(legs, WHITE .. ", ")))
		else
			-- no route yet (pipeline hasn't run with the activity data, or it failed: say so): the general strategy
			if g.routeError then
				add(string.format("%sRoute unavailable (companion error: %s). The generic plan:|r", RED, g.routeError))
			end
			add(string.format("%sPlan: level to %d and earn on the way (quests, loot, gathering). Sell at the AH when you pass one; " ..
				"the AH steps below are that.|r", GREY, g.goalLevel or 40))
			if g.needGph then
				add(string.format("%sNeeded: ~%s per hour played.|r", GREY, ns.Money(g.needGph)))
			end
		end
	end
	local nAuc, aucValue = 0, 0
	if ns.AuctionTotals then nAuc, aucValue = ns.AuctionTotals() end
	if nAuc > 0 then
		add(string.format("%sOn the AH or in your mail: %d auction%s, ~%s|r", GREY, nAuc, nAuc == 1 and "" or "s", ns.Money(aucValue * ns.AH_KEEP)))
	end
	add("")
	local n = 0
	-- steps worth under SMALL (a craft for pennies, a few small flips) fold into one "Small stuff" step, which keeps
	-- the place of the first of them (a craft comes before the post that sells it)
	local SMALL = 1000
	local IDLE_GOLD = 20000   -- (2g spare: worth saying there's no flip for it)
	local small, smallSlot = {}, nil
	local function step(s, meta)
		-- skipped by you (right-click in the window): left out until it changes or 24 h pass
		local key = (meta and meta.key) or ns.UI.Plain(s):sub(1, 60)
		if ns.IsSkipped(key) then
			model.skipped = (model.skipped or 0) + 1
			return
		end
		meta = meta or {}
		meta.key = key
		if meta and meta.small then
			small[#small + 1] = { text = s, meta = meta }
			if smallSlot then return end
		end
		n = n + 1
		if n == 1 then ns.headline = s end
		out[#out + 1] = string.format("%s%d.|r %s", GOLD, n, s)
		model.steps[#model.steps + 1] = { n = n, text = s, meta = meta or {}, notes = {} }
		if meta and meta.small then smallSlot = { out = #out, step = #model.steps, n = n } end
	end
	ns.headline = "Nothing to do right now: go quest and gather."

	-- name what to buy and where: vendor mats aren't in an AH search
	local vendorBuy, ahBuy, vendorCost, ahCost, vendorItem, ahItem = {}, {}, 0, 0, nil, nil
	for _, b in ipairs(p.buy) do
		local line = string.format("%s x%d", name(b.item), b.qty)
		if b.vendor then
			vendorBuy[#vendorBuy + 1], vendorCost, vendorItem = line, vendorCost + b.qty * (b.price or 0), vendorItem or b.item
		else
			ahBuy[#ahBuy + 1], ahCost, ahItem = line, ahCost + b.qty * (b.price or 0), ahItem or b.item
		end
	end
	if #vendorBuy > 0 then
		step(string.format("%sBuy from a trade supplies vendor:|r %s %s(~%s)|r", WHITE, table.concat(vendorBuy, ", "), GREY, ns.Money(vendorCost)),
			{ title = "Buy from a trade supplies vendor", sub = table.concat(vendorBuy, ", "), cost = vendorCost, item = vendorItem,
				key = "vbuy:" .. table.concat(vendorBuy, ",") })
	end
	if #ahBuy > 0 then
		step(string.format("%sBuy on the AH:|r %s %s(~%s; Goldfang AH panel > Buy)|r",
			WHITE, table.concat(ahBuy, ", "), GREY, ns.Money(ahCost)),
			{ title = "Buy on the AH", sub = table.concat(ahBuy, ", "), cost = ahCost, item = ahItem, action = "planbuy",
				pill = (ns.PlanBuyOn and ns.PlanBuyOn()) and "on Buy tab" or "add to Buy tab",
				pillStyle = (ns.PlanBuyOn and ns.PlanBuyOn()) and "good" or "info",
				key = "ahbuy:" .. table.concat(ahBuy, ",") })
	end
	if #p.mail > 0 then
		local m = {}
		for _, x in ipairs(p.mail) do m[#m + 1] = string.format("%s x%d from %s", name(x.item), x.qty, x.from) end
		step("Mail to " .. me .. ": " .. table.concat(m, ", "), { title = "Mail to " .. me, sub = table.concat(m, ", "), item = p.mail[1].item, key = "mail:" .. table.concat(m, ",") })
	end
	local crafts, craftProfit, usesBought, craftItem, craftMade = {}, 0, false, nil, {}
	for _, e in ipairs(p.crafts) do
		if e.n > 0 then
			crafts[#crafts + 1] = string.format("%d %s", e.n, e.c.name)
			craftProfit = craftProfit + e.n * (e.c.profit or 0)
			craftItem = craftItem or e.c.item
			craftMade[e.c.item] = true
			usesBought = usesBought or e.bought > 0
		end
	end
	-- what gets posted, and the flips, are worked out first: a small craft whose products the post step sells goes
	-- into that step ("craft 6 Copper Bar first") instead of a step of its own
	local cash = math.max(0, money - (p.spent or 0))
	local now, later, deposits, hold, vendor, raidHold, dipHold = ns.PostQueue(p, cash)
	local spare = math.max(0, cash - deposits)
	local fn, fprofit, fcost, fat, fholds = ns.FlipSummary(spare)
	local postsCraft = false
	for _, x in ipairs(now) do postsCraft = postsCraft or craftMade[x.item] == true end
	local craftFirst = nil   -- set: the craft rides along in the post step
	if #crafts > 0 and craftProfit < SMALL and postsCraft and not (fn > 0 and fprofit < SMALL) then
		craftFirst = { text = "Craft " .. ns.UI.Plain(table.concat(crafts, ", ")), gain = craftProfit }
	elseif #crafts > 0 then
		step(string.format("Craft %s %s(%s+%s profit when sold)|r", table.concat(crafts, ", "), GREY,
			usesBought and "with the mats from above; " or "", ns.Money(craftProfit)),
			{ small = craftProfit < SMALL, title = "Craft " .. ns.UI.Plain(table.concat(crafts, ", ")),
				sub = usesBought and "With the mats from above; profit when sold" or "Profit when sold", gain = craftProfit, item = craftItem })
	end
	local list, total = {}, 0
	for i, x in ipairs(now) do
		total = total + x.value
		if i <= 6 then
			local tag = ns.FloorTag and ns.FloorTag(x.item) or ""
			local slow = ""
			if ns.Falling and ns.Falling(x.item) then   -- held a day already and still down: post it now
				slow = string.format("  %s(AH price %s, held a day: post it)|r", GREY, ns.TrendText(x.item))
			elseif ns.Risen and ns.Risen(x.item) then   -- up 10%+ in 2 days: sell into it before it falls back
				slow = string.format("  %s(up %d%% in 2 days: post it now, rises have mostly fallen back)|r", GREY,
					math.floor((ns.data.items[x.item].rise or 0) * 100 + 0.5))
			end
			if x.slow then
				local tries, sold = ns.SellStats(x.item)
				slow = string.format("  %s(slow: %d of %d sold)|r", GREY, sold, tries) .. slow
			end
			list[#list + 1] = string.format("\n     %s%s x%d|r%s%s%s", WHITE, name(x.item), x.qty, tag ~= "" and ("  " .. tag) or "", slow, "")
		end
	end
	if #now > 6 then list[#list + 1] = string.format("\n     %s...and %d smaller ones (Details)|r", GREY, #now - 6) end
	if #now > 0 then
		local names = {}
		for i, x in ipairs(now) do if i <= 4 then names[#names + 1] = string.format("%s x%d", name(x.item), x.qty) end end
		local first = craftFirst and string.format("%s first (+%s profit when sold)", craftFirst.text, ns.UI.Plain(ns.Money(craftFirst.gain)))
		step(string.format("%sPost on the AH|r %s~%s|r %s(%sdeposits ~%s; AH panel > Post):|r%s",
			WHITE, GREEN, ns.MoneyShort(total * ns.AH_KEEP), GREY, first and (first:sub(1, 1):lower() .. first:sub(2) .. "; ") or "",
			ns.MoneyShort(deposits), table.concat(list)),
			{ title = "Post on the AH", sub = (craftFirst and (craftFirst.text .. " first · ") or "") .. table.concat(names, ", ") ..
				(#now > 4 and string.format(" + %d more", #now - 4) or ""),
				gain = total * ns.AH_KEEP, item = now[1].item, action = "post", key = "post:" .. table.concat(names, ","),
				extra = (first and (first .. ". ") or "") .. string.format("Deposits ~%s, refunded when they sell.", ns.Money(deposits)) })
	end
	if hold and #hold > 0 then
		local h = {}
		for _, x in ipairs(hold) do h[#h + 1] = string.format("%s x%d", name(x.item), x.qty) end
		-- under the post step when there is one; on its own (not indented) when there's nothing to post
		add(string.format("%s%s (the AH is under your min): %s.|r", GREY, #now > 0 and "     Holding" or "Not posting yet",
			table.concat(h, ", ")))
	end
	if dipHold and #dipHold > 0 then
		local h = {}
		for _, x in ipairs(dipHold) do h[#h + 1] = string.format("%s x%d (%s)", name(x.item), x.qty, ns.TrendText(x.item) or "dipped") end
		add(string.format("%sHolding a day, dipped (prices like this have bounced more often than not): %s.|r", GREY, table.concat(h, ", ")))
	end
	if vendor and #vendor > 0 then
		local v = {}
		for _, x in ipairs(vendor) do
			local tries, sold = ns.SellStats(x.item)
			v[#v + 1] = string.format("%s x%d (%d of %d sold; vendor %s each)", name(x.item), x.qty, sold, tries,
				ns.Money(ns.VendorPrice(x.item) or 0))
		end
		step(string.format("%sVendor instead|r %s(your auctions of these keep coming back; the merchant panel sells them):|r %s",
			WHITE, GREY, table.concat(v, ", ")),
			{ title = "Vendor instead", sub = "Your auctions of these keep coming back", item = vendor[1].item })
	end
	-- raid-week watch (wowgold.raidprep.annotate; Dec 9): hold raid mats the week before, post them in raid week once
	-- they're up on their pre-raid price, and stock up by the buy-by date once your goal is done
	local rw = ns.RaidWatch and ns.RaidWatch()
	if rw then
		local ph = rw.phase
		if raidHold and #raidHold > 0 then
			local h = {}
			for _, x in ipairs(raidHold) do h[#h + 1] = string.format("%s x%d", name(x.item), x.qty) end
			add(string.format("%sHolding for raid week (opens %s): %s.|r", GREY, ph.opens or "Dec 9", table.concat(h, ", ")))
		end
		-- raid mats still falling 5%+ a day aren't held (holding one loses what it falls): they're on the Post list
		-- as usual, and this says why (wowgold.raidprep.slide)
		if ph.name == "week" and rw.notHeld and #rw.notHeld > 0 then
			local slid, f = {}, {}
			for _, key in ipairs({ "list", "supply" }) do
				for _, x in ipairs(rw[key] or {}) do if x.slide then slid[x.item] = x.slide end end
			end
			for _, i in ipairs(rw.notHeld) do
				if have(i) > 0 and slid[i] then
					f[#f + 1] = string.format("%s (%d%% a day)", name(i), math.floor(slid[i] * 100 + 0.5))
				end
			end
			if #f > 0 then
				add(string.format("%sStill falling: not held, post as usual: %s.|r", GREY, table.concat(f, ", ")))
			end
		end
		if ph.name == "open" then
			if rw.stale then
				add(string.format("%sRaids are open, but the companion last ran before: these moves are on its older prices (run it for today's).|r", GREY))
			end
			local sell, waiting = {}, {}
			for _, x in ipairs(rw.list or {}) do if x.sell then sell[#sell + 1] = x end end
			for _, x in ipairs(rw.supply or {}) do if x.sell then sell[#sell + 1] = x end end
			local posts, value, first = {}, 0, nil
			for _, x in ipairs(sell) do
				local qty = have(x.item)
				if qty > 0 then
					local up = string.format("%+d%%", math.floor((x.move or 0) * 100 + 0.5))
					if x.sell == "now" then
						posts[#posts + 1] = string.format("%s x%d (%s on pre-raid)", name(x.item), qty, up)
						value = value + qty * (x.now or 0)
						first = first or x.item
					else
						waiting[#waiting + 1] = string.format("%s %s", name(x.item), up)
					end
				end
			end
			if #posts > 0 then
				step(string.format("%sRaids are open: post|r %s", WHITE, table.concat(posts, ", ")),
					{ key = "raid:sell:" .. table.concat(posts, ","), title = "Raids are open: post your raid mats",
						sub = table.concat(posts, ", "), gain = value * ns.AH_KEEP, item = first, action = "post" })
			end
			if #waiting > 0 then
				add(string.format("%s     Not up yet, holding: %s (posting from %s whatever the price).|r", GREY,
					table.concat(waiting, ", "), ph.sellUntil or "Dec 23"))
			end
		elseif (ph.name == "week" or ph.name == "before") and ns.GoalReached and ns.GoalReached(me) then
			local buys, cost, profit = {}, 0, 0
			for _, x in ipairs(rw.list or {}) do
				if x.verdict == "buy" and x.qty then
					buys[#buys + 1] = string.format("%s x%d", name(x.item), x.qty)
					cost, profit = cost + (x.cost or 0), profit + (x.profit or 0)
				end
			end
			if #buys > 0 then
				step(string.format("%sStock up for raids by %s:|r %s %s(~%s, ~+%s in raid week)|r", WHITE, ph.buyBy or "Dec 7",
					table.concat(buys, ", "), GREY, ns.MoneyShort(cost), ns.MoneyShort(profit)),
					{ key = "raid:buy", title = "Stock up for raids by " .. (ph.buyBy or "Dec 7"), sub = table.concat(buys, ", "),
						gain = profit, action = "raid" })
			end
		end
	end
	-- did your flips pay? one line once something you bought to resell has sold or expired
	local fr = d.plan.flipResults
	if fr and fr.bought and fr.bought > 0 and ((fr.sold or 0) > 0 or (fr.expired or 0) > 0) then
		add(string.format("%s     Your flips and snipes (%d days): %s%s%s|r %s(%d of %d sold%s; Details)|r", GREY, fr.days or 14,
			(fr.profit or 0) >= 0 and GREEN or RED, (fr.profit or 0) >= 0 and "+" or "", ns.MoneyShort(fr.profit or 0), GREY,
			fr.sold or 0, fr.bought, (fr.expired or 0) > 0 and string.format(", %d expired", fr.expired) or ""))
	end
	-- flips with what's left after deposits: small, fast ones from the hourly AH data, and limited-stock vendor items
	if fn > 0 then
		step(string.format("%sFlip on the AH|r %s+%s|r %s(%d listing%s for ~%s; AH panel > Flip)|r", WHITE, GREEN,
			ns.MoneyShort(fprofit), GREY, fn, fn > 1 and "s" or "", ns.MoneyShort(fcost)),
			{ title = "Flip on the AH", sub = string.format("%d listing%s for ~%s%s", fn, fn > 1 and "s" or "", ns.UI.PlainShort(fcost),
				(fholds or 0) > 0 and string.format(" (%d to hold)", fholds) or ""),
				gain = fprofit, action = "flip", icon = "Interface\\Icons\\INV_Misc_Coin_02", small = fprofit < SMALL, key = "flip" })
	end
	-- a profession step that pays for itself and fits your gold (wowgold.profplan; Details has the whole plan)
	local prof, _, m = ns.ProfNextStep(me, spare)
	if prof then
		step(string.format("%sLevel %s to %d|r %s(~%s of mats as you go, pays for itself once sold: %s; Details: %s plan)|r", WHITE, prof,
			m.skill, GREY, ns.MoneyShort(m.capital), crafted(m.crafts), prof),
			{ title = string.format("Level %s to %d", prof, m.skill),
				sub = string.format("Pays for itself · ~%s of mats · click: what to make and buy", ns.UI.PlainShort(m.capital)),
				pill = "free", pillStyle = "good", action = "smithing", icon = ns.ProfIcon(prof),
				key = "prof:" .. prof .. m.skill })
	end
	-- the best vendor flip only; Details lists the rest
	local vfl = ns.VendorFlips(spare)
	if #vfl > 0 then
		local x = vfl[1]
		local where = ns.VendorFlipWhere(x)
		step(string.format("%sVendor flip when you pass by:|r %s %s(%s, AH ~%s%s)|r", WHITE, name(x.item), GREY, ns.MoneyShort(x.buy),
			ns.MoneyShort(x.sell), where and ("; " .. where) or ""),
			{ title = "Vendor flip: " .. name(x.item), sub = ns.UI.Plain(where or "") .. string.format(" · buy %s", ns.UI.PlainShort(x.buy)),
				gain = x.profit, item = x.item, action = "vendorflips", key = "vflip:" .. x.item })
	end
	-- gold to spare and no flip for it: say why, and where the next one turns up (2026-12-18, the owner with 22g on his
	-- bank: "it still doesn't suggest any flips, wondering if there's a gap here". The AH had 2-3 listings under what
	-- they resell for; the plan said nothing at all)
	if fn == 0 and #vfl == 0 and spare >= IDLE_GOLD then
		local stale = not ns.FlipsFresh()
		local sub = stale and "Your AH data is too old to buy from. Log out and back in once the companion has run, " ..
			"or type /reload." or "Nothing on the AH is cheap enough to resell at a profit right now. The Snipe tab " ..
			"catches cheap listings as they appear."
		step(string.format("%sNo safe flips right now|r %s(%s)|r", WHITE, GREY, sub),
			{ title = "No safe flips right now", sub = sub, action = (not stale) and "snipe" or nil,
				icon = "Interface\\Icons\\INV_Misc_Coin_02", small = true, key = "noflip" })
	end
	if #later > 0 then
		-- `later` is in best-value-per-deposit order: show the next batch and what it costs, then the rest
		local l, need, rest = {}, 0, 0
		for i, x in ipairs(later) do
			if i <= 4 then
				need = need + x.deposit
				l[#l + 1] = string.format("%s x%d", name(x.item), x.qty)
			else
				rest = rest + 1
			end
		end
		-- an alt with gold can fund the deposits now instead of waiting for sales
		local all = 0
		for _, x in ipairs(later) do all = all + x.deposit end
		local donor, donorGold = nil, 0
		for who, g in pairs(d.plan.gold or {}) do   -- (2026-11-27: a character on your ruleset: ns.Ruleset)
			if who ~= me and g > donorGold and ns.SameRuleset(who) then donor, donorGold = who, g end
		end
		local fund = math.min(donorGold - 30, math.ceil(all / 100) * 100)   -- whole silver; the sender pays 30c postage
		if donor and fund >= need then
			step(string.format("%sMail %s from %s|r %s(has %s) to %s for deposits. It comes back as things sell.|r",
				WHITE, ns.Money(fund), donor, GREY, ns.Money(donorGold), me))
			local s = string.format("%sThen post:|r %s%s", WHITE, table.concat(l, ", "),
				rest > 0 and string.format(" %s+ %d more (Details)|r", GREY, rest) or "")
			if #now > 0 then add("     " .. s) else step(s) end
		else
			local s = string.format("%sNext, when you have ~%s for deposits:|r %s%s %s(they come back as things sell)|r",
				WHITE, ns.Money(need), table.concat(l, ", "),
				rest > 0 and string.format(" %s+ %d more (Details)|r", GREY, rest) or "", GREY)
			if #now > 0 then add("     " .. s) else step(s) end
		end
	end
	-- this character's errands for the others (wowgold.alts): mats another character levels with, spare gold
	local ap = d.plan.altPlans and d.plan.altPlans[me]
	for _, t0 in ipairs(ap and ap.todo or {}) do
		local t = t0
		if me == (ns.PlayerName and ns.PlayerName()) then t = ns.AltErrandNow(t0) end   -- (yours: as you hold them now)
		if t and (t.kind == "mail" or t.kind == "gold") and not (t.to and not ns.SameRuleset(t.to)) then   -- (2026-11-27: ns.Ruleset)
			step(string.format("%s%s|r %s(%s)|r", WHITE, t.title, GREY, t.sub or ""),
				{ key = "alt:" .. t.kind .. ":" .. tostring(t.item or 0) .. ":" .. (t.to or ""), title = t.title, sub = t.sub,
					item = t.item, icon = t.kind == "gold" and "Interface\\Icons\\INV_Misc_Coin_01" or nil })
		end
	end
	if a and a.options then
		for _, o in ipairs(a.options) do
			local prof = o.key and o.key:match("^train:[^:]+:(.+)$")
			if o.verdict == "do" and isTrain(o, me) and o.steps and o.steps[1] and not (prof and ns.TrainedSince(me, prof)) and not ns.IsBank(me) then
				local where = prof and ns.TrainerWhere(prof)
				step(trainStep(o), { key = o.key, title = prof and ("Train " .. prof) or nil, icon = "Interface\\Icons\\INV_Misc_Book_11",
					sub = (o.steps[1]:match("^[^:]+:%s*(.*)$") or o.steps[1]):gsub("^%l", string.upper) .. (where and (" at " .. where) or "") })
			end
		end
		-- then: quest (the goal needs the level anyway), gathering as you go
		local goalLevel = (a.goal and a.goal.goalLevel) or 40
		local owner = not (a.goal and a.goal.owner) or a.goal.owner == me
		local questing = owner and (a.goal and a.goal.level or 0) < goalLevel
		local mines = false
		for _, o in ipairs(a.options) do
			if o.key == "mine" then mines = true end
		end
		local gather = {}
		local g = d.plan.gathering and d.plan.gathering[me]
		for _, prof in ipairs({ "Skinning", "Herbalism", "Fishing" }) do
			local items = {}
			for _, x in ipairs(g and g[prof] and g[prof].items or {}) do
				if x.can and #items < 2 then items[#items + 1] = name(x.item) end
			end
			if #items > 0 then
				local verb = prof == "Skinning" and "skin what you kill" or prof == "Herbalism" and "pick herbs you pass"
					or "fish when you're by water"
				gather[#gather + 1] = string.format("%s (%s)", verb, table.concat(items, ", "))
			end
		end
		local mg = g and g.Mining
		if mines or mg then
			local can, soon = {}, nil
			for _, nd in ipairs(mg and mg.nodes or {}) do
				if nd.can then can[#can + 1] = nd
				elseif not soon and nd.skill and mg.rank and nd.skill - mg.rank <= 15 then soon = nd end
			end
			table.sort(can, function(x, y)
				local function best(n) local b = 0; for _, it in ipairs(n.items or {}) do b = math.max(b, it.price or 0) end; return b end
				return best(x) > best(y)
			end)
			local names = {}
			for i = 1, math.min(2, #can) do names[#names + 1] = can[i].name end
			if #names > 0 then
				-- where: the route's zone for the nodes you quest among (the route's farming zone), else your best measured
				-- zone (0.5 h+ of gathering there)
				local zone = ""
				for _, sgm in ipairs(a.goal and a.goal.route and a.goal.route.segments or {}) do
					if sgm.mode == "questing" and sgm.zone then
						zone = string.format(" (for %s, quest in %s from level %d)", (sgm.label or ""):match("Quest in (%S+) zones") or "these",
							sgm.zone, sgm.level or 0)
					end
				end
				local bz = ns.GatherZones(me, "Mining")[1]
				if zone == "" and bz and bz.hours >= 0.5 then
					zone = string.format("; best for you so far: %s, %.0f nodes/h", bz.zone, bz.nph)
				end
				table.insert(gather, 1, string.format("mine every %s you pass%s%s", table.concat(names, " and "),
					soon and string.format(" (%ss from Mining %d)", soon.name, soon.skill) or "", zone))
			else
				table.insert(gather, 1, "mine every vein you pass")
			end
		end
		-- a mob you've farmed that pays clearly more than your best measured way of earning (wowgold.mobfarm)
		local mf = d.plan.mobFarms and d.plan.mobFarms[me]
		local farm = mf and mf.measured and mf.measured[1]
		if farm and farm.gph and not ns.IsBank(me) then
			local base = 0
			for _, r in ipairs(a and a.goal and a.goal.rates or {}) do
				if (r.source or ""):find("^measured") then base = math.max(base, r.gph or 0) end
			end
			if base > 0 and farm.gph >= 1.5 * base then
				step(string.format("%sFarm %s in %s|r %s(~%s/h at your pace, %s a kill, from %d of your kills; your best otherwise ~%s/h)|r",
					WHITE, farm.name, farm.zone or "?", GREY, ns.MoneyShort(farm.gph), ns.MoneyShort(farm.perKill), farm.corpses,
					ns.MoneyShort(base)),
					{ key = "mobfarm:" .. farm.npc, title = "Farm " .. farm.name,
						sub = string.format("%s · %s a kill · %d kills/h", farm.zone or "?", ns.UI.PlainShort(farm.perKill),
							math.floor((farm.kph or 0) + 0.5)),
						gain = farm.gph, icon = "Interface\\Icons\\Ability_Warrior_Cleave", action = "route" })
			end
		end
		-- the best mob farm near your level, when it beats your questing gold an hour (wowgold.mobfarm; Route tab has the rest)
		local bf = not (farm and farm.gph) and ns.BestFarm and ns.BestFarm(me)
		local qgph = 0
		for _, r in ipairs(a and a.goal and a.goal.rates or {}) do
			if (r.label or ""):find("^Quest") then qgph = r.gph or 0 end
		end
		if bf and bf.gph and qgph > 0 and bf.gph >= 1.5 * qgph and not ns.IsBank(me) then
			local lv = bf.min and ((bf.max and bf.max ~= bf.min) and (bf.min .. "-" .. bf.max) or tostring(bf.min)) or "?"
			step(string.format("%sWorth grinding: %s|r %s(%s, level %s: ~%s/h at ~%d kills/h, %s a kill, %s; questing ~%s/h)|r", WHITE, bf.name,
				GREY, bf.zone or "?", lv, ns.MoneyShort(bf.gph), (mf and mf.pace) or 30, ns.MoneyShort(bf.perKill or 0),
				bf.source or "estimate", ns.MoneyShort(qgph)),
				{ key = "grind:" .. bf.npc, title = "Worth grinding: " .. bf.name,
					sub = string.format("%s · level %s · %s a kill (%s)", bf.zone or "?", lv, ns.UI.PlainShort(bf.perKill or 0),
						bf.source or "estimate"),
					gain = bf.gph, icon = "Interface\\Icons\\Ability_Warrior_Cleave", action = "route" })
		end
		-- the quests here that pay the most gold for their XP (Quests tab; 2026-11-15 "gold-ranked quests")
		local bq, brate = {}, nil
		if questing and not ns.IsBank(me) and ns.BestQuestsHere then bq, brate = ns.BestQuestsHere(me, 3) end
		if #bq > 0 then
			local names, gold = {}, 0
			for _, q in ipairs(bq) do names[#names + 1] = q.name; gold = gold + (q.gv or q.money or 0) end
			step(string.format("%sBest quests here:|r %s %s(~%s all in; more gold per XP than your questing)|r", WHITE, table.concat(names, ", "),
				GREY, ns.MoneyShort(gold)),
				{ key = "quests:best:" .. table.concat(names, ","), title = "Best quests here", sub = table.concat(names, ", "),
					gain = gold, icon = "Interface\\GossipFrame\\AvailableQuestIcon", action = "quests" })
		end
		-- the route's unlock (e.g. Mining 125 for Iron) is the first thing to do out in the world
		for _, sgm in ipairs(a.goal and a.goal.route and a.goal.route.segments or {}) do
			if sgm.unlock then step(sgm.unlock) end
		end
		if (questing or #gather > 0 or not owner) and not ns.IsBank(me) then
			local verb = questing and ("quest toward level " .. goalLevel) or (owner and "gather" or "level up")
			if n == 0 then verb = verb:sub(1, 1):upper() .. verb:sub(2) end
			local detail = table.concat(gather, "; ")
			step(string.format("%s%s%s%s.", n > 0 and "Then " or "", verb,
				(questing and #gather > 0) and ", and " or (#gather > 0 and ": " or ""), detail) ..
				(#gather > 0 and " Sell it raw." or ""),
				{ key = "quest", title = verb:sub(1, 1):upper() .. verb:sub(2),
					sub = (function()
						local nx = questing and ns.NextQuestSection and ns.NextQuestSection(me)
						local where = nx and string.format("Best now: %s %d-%d (%s, %s a level). ", nx.name, nx.lo, nx.hi, ns.SourceLabel(nx.source),
							ns.UI.PlainShort(nx.perLevel)) or ""
						return (where .. (#gather > 0 and ((detail:sub(1, 1):upper() .. detail:sub(2)) .. ". Sell it raw.") or "")):gsub("%s+$", "")
					end)(),
					action = questing and "route" or nil,
					icon = questing and "Interface\\Icons\\INV_Misc_Map_01" or "Interface\\Icons\\Trade_Mining" })
		end
		local ct = not ns.IsBank(me) and d.plan.classTraining and d.plan.classTraining[me]
		if ct then
			local lvl, due, nextLvl, dueCost, nextCost = UnitLevel("player") or 0, nil, nil, 0, 0
			for L, c in pairs(ct.levels or {}) do
				if L <= lvl and c.req > 0 then due = math.max(due or 0, L); dueCost = dueCost + c.req end
				if L > lvl and c.req > 0 and (not nextLvl or L < nextLvl) then nextLvl, nextCost = L, c.req end
			end
			local cls = ct.cls:sub(1, 1) .. ct.cls:sub(2):lower()
			local where = ns.TrainerWhere("Class" .. cls)
			if due then
				step(string.format("Train your %s spells (~%s)%s", cls, ns.Money(dueCost), where and (GREY .. " at " .. where .. "|r") or ""))
			elseif nextLvl then
				add(string.format("%s     Next %s spells at level %d (~%s)%s|r", GREY, cls, nextLvl, ns.Money(nextCost),
					where and ("; trainer: " .. where) or ""))
			end
		end
		-- other characters' to-dos: one line, so they don't read as things to do here
		local elsewhere = {}
		for _, o in ipairs(a.options) do
			local who = o.key and o.key:match("^train:([^:]+):")
			if o.verdict == "do" and isTrain(o) and not isTrain(o, me) and o.steps and o.steps[1] and not (who and ns.IsBank(who))
					and not (who and not ns.SameRuleset(who)) then   -- (2026-11-27: your ruleset's only, ns.Ruleset)
				elsewhere[#elsewhere + 1] = trainStep(o)
			end
		end
		if #elsewhere > 0 then add(GREY .. "     On other characters: " .. table.concat(elsewhere, "; ") .. "|r") end
		-- why not invest in a profession yet: in Details ("Best ways to make gold now")
	end
	-- the small steps, folded into the place of the first one (one on its own stays as it was)
	if smallSlot and #small > 1 then
		local total, texts, titles, action, keys = 0, {}, {}, nil, {}
		for _, x in ipairs(small) do
			keys[#keys + 1] = x.meta.key
			total = total + (x.meta.gain or 0)
			texts[#texts + 1] = x.text
			titles[#titles + 1] = x.meta.title
			action = action or x.meta.action
		end
		local text = string.format("%sSmall stuff|r %s+%s in all:|r %s", WHITE, GREEN, ns.MoneyShort(total), table.concat(texts, "; "))
		out[smallSlot.out] = string.format("%s%d.|r %s", GOLD, smallSlot.n, text)
		local st = model.steps[smallSlot.step]
		st.text = text
		st.meta = { title = "Small stuff", sub = table.concat(titles, " · "), gain = total, action = action,
			icon = "Interface\\Icons\\INV_Misc_Bag_10", key = keys }   -- right-click skips every step in it
		if smallSlot.n == 1 then ns.headline = text end
	end
	if n == 0 then add(GREY .. "Nothing to do right now: go quest and gather.|r") end
	add("")
	if d.generated then
		local hours = math.max(0, (time() - d.generated) / 3600)
		add(string.format("%sPrices from %s (%s ago); /reload for newer. Details: why, and everything else.|r", GREY,
			date("%H:%M", d.generated), hours < 1 and string.format("%d min", math.floor(hours * 60)) or string.format("%.1f h", hours)))
	end
	ns.headGoal = ns.headGoalPct and (ns.headGoalPct .. "%") or nil
	model.auctions, model.auctionValue = nAuc, aucValue * ns.AH_KEEP
	model.generated = d.generated
	return table.concat(out, "\n")
end

-- ---------------------------------------------------------------- the tabs' rows (ns.UI.List items)

local GREEN_C, RED_C = "|cff5fbf5f", "|cffe06060"
local AH_TABS = { post = "Post", buy = "Buy", flip = "Flip", snipe = "Snipe" }

local function gain(c) return c and (((c >= 0) and GREEN_C .. "+" or RED_C) .. ns.UI.Coin(c, true) .. "|r") or nil end

-- a step without short fields: title up to the first ":" or " (", the rest as the line under it
local function splitStep(s)
	local plain = ns.UI.Plain(s):gsub("\n.*", "")
	local title, rest = plain:match("^(.-):%s*(.*)$")
	if not title or #title > 48 then title, rest = plain:match("^(.-)%s%((.*)%)%.?$") end
	if not title or #title > 60 then return plain, nil end
	return title, rest
end

local function stepClick(action)
	if not action then return end
	if AH_TABS[action] then
		if ns.AHIsOpen and ns.AHIsOpen() then
			ns.ShowAH()
			ns.AHTab(action)
		else
			DEFAULT_CHAT_FRAME:AddMessage("|cffd4af37Goldfang:|r open the auction house first, then click the step again.")
		end
	elseif action == "planbuy" then   -- (the gold plan's mats onto the Buy tab, or off: 2026-12-14)
		if ns.SetPlanBuy then ns.SetPlanBuy(not ns.PlanBuyOn()) end
		if ns.RefreshDetails then ns.RefreshDetails() end
	elseif action == "smithing" then
		ns.PlanTab("smithing")
	elseif action == "vendorflips" then
		ns.PlanTab("flips")
	elseif action == "route" then
		ns.PlanTab("route")
	elseif action == "quests" then
		ns.questPick, ns.questSearch = nil, nil
		ns.PlanTab("quests")
	elseif action == "raid" then   -- (Market's Raids tab, 2026-12-11: it opened whichever tab you'd used last)
		local d = ns.db.settings.details or {}
		ns.db.settings.details = d
		d.tabs = d.tabs or {}
		if d.tabs.market ~= "all" then d.tabs.market = "raids" end
		ns.PlanTab("market")
	end
end

local function clickHint(action)
	if AH_TABS[action] then return "Click at the auction house: opens the AH panel's " .. AH_TABS[action] .. " tab." end
	if action == "planbuy" then
		return (ns.PlanBuyOn and ns.PlanBuyOn()) and "Click: take them off the AH panel's Buy tab."
			or "Click: put them on the AH panel's Buy tab. Only what you add goes there."
	end
	if action == "smithing" then return "Click: the whole plan (Details > Professions > Crafting)." end
	if action == "vendorflips" then return "Click: every vendor flip (Details > Flips)." end
	if action == "route" then return "Click: every mob farm and your rates (Details > Where gold pays)." end
	if action == "quests" then return "Click: every quest you can pick up, most gold first (Details > Quest search)." end
	if action == "raid" then return "Click: raid prep, with each item's pre-raid price (Details > Market > Raids)." end
end

-- Is the pipeline's data current? Status.lua (written after every run) names a failed step; otherwise data that was
-- already STALE_HOURS old when it loaded means the pipeline isn't running. Measured at load, not now: data you loaded
-- at login ages as you play, and /reload fixes that, so that's the grey footer, not a warning.
local STALE_HOURS = 3
local loadedAt = time()

-- each line with its kind (2026-11-25, the trimmed Today): "problem", Goldfang's own (its errors, its old name still on:
-- things to fix in the game), or "companion" (a failed run, data old when it loaded: the gold plan is on older data)
local function health()
	local out, RED_ = {}, "|cffe06060"
	local function add(kind, text) out[#out + 1] = { kind = kind, text = text } end
	-- the old name still running alongside: both log every session, loot and sale
	local loaded = C_AddOns and C_AddOns.IsAddOnLoaded
	if loaded and loaded("Ledgerwright") then
		add("problem", RED_ .. "Ledgerwright (Goldfang's old name) is still on: untick it in the AddOns list, or everything counts twice.|r")
	end
	local st = ns.status
	local problem = st and st.problems and #st.problems > 0
	if problem then
		for _, p in ipairs(st.problems) do
			add("companion", string.format("%sCompanion problem (run at %s): %s|r", RED_, date("%H:%M", st.at or 0), p))
		end
		add("companion", RED_ .. "Until it's fixed, the plan uses data from the last run that worked. Details: the companion's log (tray menu, Open the data folder, work/pipeline.log).|r")
	end
	-- the addon's own errors (ns.NoteError): this version, last 24 h. 2026-11-22: always, a companion problem too (it
	-- returned before these, so a companion problem hid Goldfang's own errors)
	for i, e in ipairs(ns.ErrorsThisSession and ns.ErrorsThisSession() or {}) do
		if i > 3 then break end
		add("problem", string.format("%sGoldfang error%s: %s|r", RED_, (e.n or 1) > 1 and string.format(" (x%d)", e.n) or "", e.m))
	end
	-- the companion and this addon at different versions (Formats.lua, 2026-12-07: the addon also comes from CurseForge)
	local mm, mtip = nil, nil
	if ns.DataMismatch then mm, mtip = ns.DataMismatch() end
	if mm then
		out[#out + 1] = { kind = "versions", text = "|cffffd200" .. mm .. "|r", tip = mtip }
	end
	local gen = ns.data and ns.data.generated
	if not problem and gen and (loadedAt - gen) / 3600 >= STALE_HOURS then   -- (a problem already says why it's old)
		add("companion", string.format("%sData was %.0f h old when it loaded: the Goldfang companion hasn't updated it. Is it " ..
			"running? (its tray menu: Run now)|r", RED_, (loadedAt - gen) / 3600))
	end
	return out
end

function ns.DataHealth()
	local out = {}
	for _, h in ipairs(health()) do out[#out + 1] = h.text end
	return out
end

-- a folding row (2026-11-25, the trimmed Today: the owner, "1/2/3/4/6 are good to go"): "+ Gold today (3)", a click
-- unfolds it and it stays as you left it (Settings key `key`). Returns the row and whether it's open
local FOLD_OPEN, FOLD_SHUT = "Interface\\Buttons\\UI-MinusButton-Up", "Interface\\Buttons\\UI-PlusButton-Up"
local function toggle(key)
	if not ns.db then return end
	ns.db.settings[key] = not (ns.db.settings[key] == true) or nil
	if ns.RefreshPlan then ns.RefreshPlan() end
end
local function foldRow(key, title, sub, tip)
	local open = ns.db ~= nil and ns.db.settings[key] == true
	return { title = title, sub = sub, icon = open and FOLD_OPEN or FOLD_SHUT, tip = tip, fold = key,
		click = open and "Click: fold it" or "Click: show it", onClick = function() toggle(key) end }, open
end

-- Goldfang's health for a list. problems: its own problems as one line, "1 Goldfang problem · click for details", never
-- the raw error text on screen (2026-11-25); a click unfolds them, and they're on hover. companion: the companion's lines,
-- as they were (they say why the gold plan's numbers are old: with the gold plan, wherever it is)
function ns.HealthItems(companion, problems)
	local items, probs, plain = {}, {}, {}
	for _, h in ipairs(health()) do
		if h.kind == "problem" then
			probs[#probs + 1] = h.text
			plain[#plain + 1] = ns.UI.Plain(h.text)
		elseif h.kind == "versions" then
			-- (with Goldfang's own problems, on every Today: one row, its why on hover)
			if problems then
				items[#items + 1] = { title = ns.UI.Plain(h.text), titleColor = { 1, 0.82, 0 },
					icon = "Interface\\Icons\\INV_Misc_Note_01", tip = table.concat(h.tip or {}, "\n") }
			end
		elseif companion then
			items[#items + 1] = { text = h.text }
		end
	end
	if problems and #probs > 0 then
		local row, open = foldRow("todayProblemsOpen", string.format("%d Goldfang problem%s · click for details", #probs,
			#probs == 1 and "" or "s"), nil, table.concat(plain, "\n"))
		row.titleColor, row.problems = { 0.88, 0.38, 0.38 }, #probs
		items[#items + 1] = row
		if open then for _, p in ipairs(probs) do items[#items + 1] = { text = p } end end
	end
	return items
end

-- the gold plan's rows, with the companion's health (Goldfang's own problems: todayFull, last)
local function todayItems(me)
	local items, model = {}, ns.summaryModel or { steps = {}, notes = {} }
	for _, st in ipairs(model.steps) do
		local m = st.meta or {}
		local title, sub = m.title, m.sub
		if not title then title, sub = splitStep(st.text) end
		local tip = ns.UI.Plain(st.text)
		for _, line in ipairs(st.notes) do tip = tip .. "\n" .. strtrim(ns.UI.Plain(line)) end
		if m.extra then tip = tip .. "\n" .. m.extra end
		items[#items + 1] = { num = st.n, title = title, sub = sub, item = m.item, icon = m.icon or (not m.item and "Interface\\Icons\\INV_Misc_Note_01") or nil,
			value = m.gain and gain(m.gain) or (m.cost and ns.UI.Coin(m.cost, true)) or nil, pill = m.pill, pillStyle = m.pillStyle,
			tip = tip, tipTitle = title, click = (clickHint(m.action) and (clickHint(m.action) .. "\n") or "") .. "Right-click: skip this step for 24 h.",
			onClick = m.action and function() stepClick(m.action) end or nil,
			onRightClick = m.key and function() ns.SkipStep(m.key) end or nil }
	end
	if #model.steps == 0 then items[#items + 1] = { text = "Nothing to do right now: go quest and gather." } end
	if (model.skipped or 0) > 0 then
		items[#items + 1] = { title = string.format("%d step%s skipped", model.skipped, model.skipped == 1 and "" or "s"),
			sub = "Click to show them again", icon = "Interface\\Icons\\INV_Misc_PocketWatch_01", dim = true,
			onClick = function() ns.UnskipSteps() end }
	end
	for _, line in ipairs(model.notes) do
		if not ns.UI.Plain(line):find("^%s*Prices from") then items[#items + 1] = { text = strtrim(line) } end
	end
	for _, d in ipairs(ns.HealthItems(true, false)) do items[#items + 1] = d end
	if model.generated then
		local hours = math.max(0, (time() - model.generated) / 3600)
		items[#items + 1] = { text = string.format("Prices from %s (%s ago). /reload loads newer ones; hover a step for the why.",
			date("%H:%M", model.generated), hours < 1 and string.format("%d min", math.floor(hours * 60)) or string.format("%.1f h", hours)) }
	end
	return items
end

-- the levelling guide (Guide.lua) on Today: the step the arrow points at, "then ..." under it, its detail on hover
-- (right-click skips it, as on the Next box); then the question the guide is asking, if any, and its answers. {} with
-- no steps. 2026-11-22: also on Today without the companion (AddonOnly.lua), which had none. 2026-11-25 (the trimmed
-- Today): one row, not a header and three
function ns.GuideTodayRows()
	local guide = ns.GuideSteps and ns.GuideSteps(3) or {}
	if #guide == 0 then return {} end
	local re = function() if ns.RefreshPlan then ns.RefreshPlan() end end
	local g = guide[1]
	local thens, tip = {}, {}
	if g.sub and g.sub ~= "" then tip[#tip + 1] = g.sub end
	if g.why then tip[#tip + 1] = "Why: " .. g.why end
	for gi = 2, #guide do
		local s = guide[gi]
		thens[#thens + 1] = "then " .. (s.title or "")
		tip[#tip + 1] = "Then: " .. (s.title or "") .. ((s.sub and s.sub ~= "") and (" (" .. s.sub .. ")") or "")
	end
	local icon = g.st.k == "a" and "Interface\\GossipFrame\\AvailableQuestIcon" or g.st.k == "t" and "Interface\\GossipFrame\\ActiveQuestIcon"
		or "Interface\\Icons\\INV_Misc_Map_01"
	local rows = { { title = g.title, sub = #thens > 0 and table.concat(thens, " · ") or g.sub, icon = icon, pill = "now", pillStyle = "good",
		tip = table.concat(tip, "\n"), guide = true,
		click = "Click: the quest's detail (who, where, what it pays).\nRight-click: skip this step (Details > Guide > Undo last skip brings it back).",
		onClick = function() ns.questPick = g.st.q; if ns.ShowDetails then ns.ShowDetails("quests") end end,
		onRightClick = function() if ns.GuideSkip then ns.GuideSkip() end; re() end } }
	local q = ns.NextQuestion and ns.NextQuestion()   -- (Tracker.lua: the guide's questions, the box asks the same)
	if q then
		rows[#rows + 1] = { title = q.title, sub = q.sub, icon = "Interface\\GossipFrame\\AvailableQuestIcon", pill = "asks", pillStyle = "warn" }
		for i, a in ipairs(q.answers) do
			rows[#rows + 1] = { title = a.text or a.label, pill = i == 1 and "yes" or (i == 2 and #q.answers == 2) and "no" or nil,
				pillStyle = i == 1 and "good" or nil, click = "Click: " .. (a.text or a.label or "this answer") .. ".",
				onClick = function() a.onClick(); re() end }
		end
	end
	return rows
end

-- is the guide on for you, with a step? (then Today leads with it and folds the gold)
local function onGuide()
	return ns.GuideOn ~= nil and ns.GuideOn() and ns.GuideSteps ~= nil and #ns.GuideSteps(1) > 0
end
ns.TodayOnGuide = onGuide   -- (tests)

-- the goal card's lines: the route (or what this character does for the goal) on the right and under it, then this
-- session, the AH, the crowd and grinding. right, route, extra lines
local function cardLines(me, g)
	local other = g.owner and g.owner ~= me
	local right, route
	local legs = {}
	for i, sgm in ipairs(g.route and g.route.segments or {}) do
		legs[#legs + 1] = string.format("%s%s ~%dh |cff8d8b85(+%s)|r", sgm.label, sgm.skill and (" at Mining " .. sgm.skill) or "",
			math.floor((sgm.hours or 0) + 0.5), ns.UI.PlainShort(sgm.gold or 0))
	end
	if #legs > 0 then
		right, route = string.format("Route ~%d h of play", math.floor((g.route.hours or 0) + 0.5)), table.concat(legs, "  |cffd4af37>|r  ")
	elseif other and ns.IsBank(me) then
		right, route = "", string.format("Your bank: buy, sell and post at the AH for %s. No leveling here.", ownerGoal(g))
	elseif other then
		right, route = "", string.format("%s: level and gather here, and mail spare gold to %s.", ownerGoal(g), g.owner:match("^(%S+)"))
	else
		right = g.needGph and ("~" .. ns.UI.PlainShort(g.needGph) .. "/h needed") or ""
		route = g.routeError and ("|cffe06060Route unavailable: " .. g.routeError .. "|r") or "Level and earn on the way; sell at the AH."
	end
	local extra = {}
	local delta, perHour, secs
	if ns.SessionStats then delta, perHour, secs = ns.SessionStats() end
	local earned, coin, loot, eph
	if ns.SessionEarned then earned, coin, loot, eph = ns.SessionEarned() end
	if earned and earned > 0 and (secs or 0) >= 60 then
		-- what you earned out here, loot included at what it sells for (mailed to the bank or not); your gold change after
		extra[#extra + 1] = string.format("|cff8d8b85This session:|r %s+%s|r |cff8d8b85(~%s/h: coin %s + loot ~%s; gold %s%s)|r",
			GREEN_C, ns.UI.Coin(earned, true), ns.UI.PlainShort(eph or 0), ns.UI.PlainShort(coin or 0),
			ns.UI.PlainShort(loot or 0), (delta or 0) >= 0 and "+" or "-", ns.UI.PlainShort(math.abs(delta or 0)))
	elseif delta and delta ~= 0 and (secs or 0) >= 60 then
		extra[#extra + 1] = string.format("|cff8d8b85This session:|r %s%s%s|r |cff8d8b85(~%s/h)|r",
			delta >= 0 and GREEN_C or RED_C, delta >= 0 and "+" or "-", ns.UI.Coin(math.abs(delta), true),
			((perHour or 0) < 0 and "-" or "") .. ns.UI.PlainShort(math.abs(perHour or 0)))
	end
	local model = ns.summaryModel
	if model and (model.auctions or 0) > 0 then
		extra[#extra + 1] = string.format("|cff8d8b85On the AH or in your mail: %d auction%s, ~%s|r", model.auctions,
			model.auctions == 1 and "" or "s", ns.UI.PlainShort(model.auctionValue or 0))
	end
	local crowd = ns.CrowdLine and ns.CrowdLine()
	if crowd then extra[#extra + 1] = crowd end
	local grind = ns.GrindLine and ns.GrindLine(me)
	if grind then extra[#extra + 1] = grind end
	return right, route, extra
end

-- your goal in one line, "Mount at 40: 34g / 100g" with "on track" (or how short it'll be at your pace) beside it; the
-- card's detail on hover (2026-11-25, the trimmed Today, for a character the guide is on)
local function goalRow(me)
	local a = adviceFor(me)
	local g = a and a.goal
	if not g then return nil end
	local other = g.owner and g.owner ~= me
	local n = goalNow(g, me)
	local pill, style
	if (ns.GoalReached and ns.GoalReached(me)) or n.pct >= 1 then
		pill, style = "reached", "good"
	elseif n.short > 0 then   -- (the companion's projection: the gold at the goal level at what you earn now)
		pill, style = ns.UI.PlainShort(n.short) .. " short", "warn"
	elseif g.projected then
		pill, style = "on track", "good"
	end
	local right, route, extra = cardLines(me, g)
	local items = ns.GoalItemsWords and ns.GoalItemsWords(n)
	local tip = { string.format("%s%s (%d%%) · level %d of %d", goalWords(n), items and (" " .. items) or "",
		math.floor(n.pct * 100 + 0.5), g.level or 0, g.goalLevel or 0) }
	-- (a Paladin's or Warlock's mount goal: the class quest gives the mount, so the target is the training on the way, or
	-- at 60 the class mount quest's own costs; wowgold.advisor.class_goal, 2026-12-08)
	if g.classQuest then
		local n = g.classQuestUnpriced or 0
		tip[#tip + 1] = (g.goalLevel or 0) >= 60 and (string.format("Your class quests give the riding and the %s: this is the chain's gold and materials", g.classQuest)
				.. (n > 0 and string.format(" (%d material%s not priced yet)", n, n == 1 and "" or "s") or "") .. ".")
			or string.format("Your class quest gives the %s free: this is the class training on the way.", g.classQuest)
	end
	if n.short > 0 then
		tip[#tip + 1] = string.format("At what you earn now you'd be %s short at level %d%s.", ns.UI.PlainShort(n.short),
			g.goalLevel or 0, (g.topupHours or 0) > 0 and string.format(" (~%.1f h of farming covers it)", g.topupHours) or "")
	end
	if right and right ~= "" then tip[#tip + 1] = ns.UI.Plain(right) end
	if route and route ~= "" then tip[#tip + 1] = ns.UI.Plain(route) end
	for _, l in ipairs(extra) do tip[#tip + 1] = ns.UI.Plain(l) end
	return { title = string.format("%s%s: %s", g.name or "Goal", other and (" (" .. g.owner .. ")") or "", goalWords(n)),
		titleColor = { 1, 0.82, 0 }, sub = items,
		icon = "Interface\\Icons\\INV_Misc_Coin_01", pill = pill, pillStyle = style, tip = table.concat(tip, "\n"), goal = true,
		click = "Click: your goal's plan (Details > Plan).", onClick = function() ns.PlanTab("plan") end }
end

-- your other characters' errands (the old Alts tab, without you): their rows, their names, and one line each
-- (2026-12-10, docs/ui-review-plan.md step 2: Today showed every alt's errands, the same rows as Characters; now a line
-- each, "level 11 · 4s 45c · 2 things to do: Train Leatherworking, Sell Raw Brilliant Smallfish", a click to Characters)
local function otherCharacters(me)
	local alts = P.altsItems and P.altsItems(me) or {}
	local mine, keep, names, lines, cur = false, {}, {}, {}, nil
	for _, d in ipairs(alts) do
		if d.header then
			mine = d.header:find("(you)", 1, true) ~= nil
			cur = nil
			if not mine then
				names[#names + 1] = d.header
				cur = { name = d.header, note = d.note, todo = {} }
				lines[#lines + 1] = cur
			end
		end
		if not mine and not d.text then keep[#keep + 1] = d end
		if cur and not d.header and not d.text and d.title then cur.todo[#cur.todo + 1] = ns.UI.Plain(d.title) end
	end
	local rows = {}
	for _, c in ipairs(lines) do
		local n = #c.todo
		local first = {}
		for i = 1, math.min(2, n) do first[i] = c.todo[i] end
		local sub = (c.note and (c.note:gsub("^%l", string.upper)) or "") ..
			(n > 0 and string.format(" · %d thing%s to do: %s%s", n, n == 1 and "" or "s", table.concat(first, ", "), n > 2 and " ..." or "")
				or " · nothing to do")
		rows[#rows + 1] = { title = c.name, sub = sub, icon = "Interface\\Icons\\INV_Misc_GroupNeedMore", dim = n == 0,
			tip = n > 0 and table.concat(c.todo, "\n") or nil, click = "Click: Details > Characters",
			onClick = function() if ns.ShowDetails then ns.ShowDetails("characters") end end }
	end
	return keep, names, rows
end

-- the top of Today (2026-12-10, step 2): your gold, this session and your goal as tiles, the goal's bar under them.
-- nil when there's nothing to show (no money read yet)
local function todayTop(me)
	if not GetMoney then return nil end
	local gold = ns.GoldCardRow and ns.GoldCardRow(me)
	local tiles = { { label = "Your gold", value = ns.UI.Coin(GetMoney() or 0, true), tip = gold and gold.tip or nil,
		click = "Click: the Gold page.", onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end } }
	local earned, eph
	if ns.SessionEarned then
		local e, _, _, h = ns.SessionEarned()
		earned, eph = e, h
	end
	local secs = (ns.session and ns.session.start) and (time() - ns.session.start) or 0
	tiles[#tiles + 1] = { label = "This session", value = (earned and earned > 0 and secs >= 60) and ("+" .. ns.UI.Coin(earned, true)) or "-",
		color = (earned and earned > 0) and { 0.37, 0.75, 0.37 } or nil,
		tip = (earned and earned > 0) and string.format("Coin and loot at what it sells for, about %s an hour.", ns.UI.PlainShort(math.floor(eph or 0)))
			or "What you earn out in the world this session: coin, and loot at what it sells for." }
	local a = adviceFor(me)
	local g = a and a.goal
	local bar
	if g then
		local other = g.owner and g.owner ~= me
		local n = goalNow(g, me)
		local pill
		if (ns.GoalReached and ns.GoalReached(me)) or n.pct >= 1 then pill = "Reached"
		elseif n.short > 0 then pill = ns.UI.PlainShort(n.short) .. " short at your pace"
		elseif g.projected then pill = "On track" end
		local row = goalRow(me)
		tiles[#tiles + 1] = { label = (g.name or "Goal") .. (other and (" (" .. g.owner .. ")") or ""),
			value = goalWords(n), tip = row and row.tip or nil,
			click = "Click: your goal's plan.", onClick = function() ns.PlanTab("plan") end }
		bar = { progress = n.pct, label = pill, right = (g.goalLevel and g.goalLevel > 0) and string.format("Level %d of %d", g.level or 0, g.goalLevel) or nil,
			tip = row and row.tip or nil }
	else
		local m = ns.MountMoney and ns.MountMoney() and ns.MountProgress and ns.MountProgress()
		if m and (m.target or 0) > 0 then
			tiles[#tiles + 1] = { label = "Mount money", value = goalWords({ gold = m.gold or m.have or 0, target = m.target }),
				tip = (m.short or 0) > 0 and string.format("Short about %s at your pace.", ns.UI.PlainShort(m.short)) or "On track.",
				click = "Click: the Gold page.", onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end }
			bar = { progress = ((m.gold or m.have or 0) + (m.goods or 0)) / m.target,
				label = (m.short or 0) > 0 and (ns.UI.PlainShort(m.short) .. " short at your pace") or "On track" }
		end
	end
	return { tiles = tiles }, bar
end

-- Today in full. 2026-11-25, the trimmed default (the owner: "1/2/3/4/6 are good to go";
-- work/night/guide_screen_proposal.html). For a character the guide is on: the guide's step first with "then ..." under
-- it, your goal in one line, everything gold folded under "Gold today (N)", your other characters under "Your other
-- characters (N)", Goldfang's own problems as one line. For the others, the gold plan as before (the card, the steps),
-- tidied the same way: the other characters folded and the problems one line.
local function todayFull(me)
	local items = {}
	local function add(list) for _, d in ipairs(list or {}) do items[#items + 1] = d end end
	local function one(d) if d then items[#items + 1] = d end end
	local reached = ns.GoalReached and ns.GoalReached(me) and { title = "Goal reached: pick the next one",
		sub = "Level 60, your next crafting milestone, the epic mount... (" .. ns.SettingPath("goal") .. ")",
		icon = "Interface\\Icons\\INV_Misc_Book_09", pill = "done", pillStyle = "good",
		onClick = function() ns.ShowSettings("goal") end } or nil
	-- the first-run setup (AddonOnly.lua) until it's done or you've set a goal
	local setup = ns.SetupItems and not (ns.GoalName and ns.GoalName(me)) and ns.SetupItems(me) or {}
	local keep, names, altRows = otherCharacters(me)
	if onGuide() then
		-- (gold first, 2026-11-29, the owner: "Do all" of "gold leads the Today screen": your gold, this session and your
		-- goal, as tiles since 2026-12-10, then the guide's step as the one card on the page)
		local top, bar = todayTop(me)
		if top then
			one(top)
			one(bar)
		else
			one(ns.GoldCardRow and ns.GoldCardRow(me))
		end
		local steps = ns.GuideTodayRows()
		if steps[1] then steps[1].card = true end
		add(steps)
		if not top then one(goalRow(me)) end
		one(reached)
		add(setup)
		local model = ns.summaryModel or { steps = {} }
		local short, tip = {}, {}
		for i, st in ipairs(model.steps) do
			local m = st.meta or {}
			local title = m.title and ns.UI.Plain(m.title) or splitStep(st.text)
			if i <= 2 then short[#short + 1] = title end
			tip[#tip + 1] = string.format("%d. %s", st.n or i, title)
		end
		tip[#tip + 1] = "What to post, buy, craft and mail today, with the companion's notes."
		-- (a line that opens the Gold page, where today's steps are with the rest of the gold plan: 2026-12-11, the
		-- cross-check, four "what should I do for gold now" lists that could disagree. It folded open here)
		if #model.steps > 0 then
			one({ title = string.format("Gold today (%d)", #model.steps),
				sub = #short > 0 and (table.concat(short, " · ") .. (#model.steps > 2 and " ..." or "")) or nil,
				icon = "Interface\\Icons\\INV_Misc_Coin_02", tip = table.concat(tip, "\n"), click = "Click: Details > Gold.",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end })
		end
	else
		one(reached)
		add(setup)
		add(ns.GuideTodayRows())
		add(todayItems(me))
	end
	if #altRows > 0 then
		items[#items + 1] = { header = "Your other characters", note = "what each should do when you log in on it" }
		add(altRows)
	end
	add(ns.HealthItems(false, true))   -- (Goldfang's own problems: one line, last)
	return items
end

local function fillCard(me)
	local c, a = GoldfangDetailsFrame and GoldfangDetailsFrame.card, adviceFor(me)
	if not c then return 0 end
	local g = a and a.goal
	-- (2026-11-25: for a character the guide is on, the goal is one row of the list, the card's lines on its hover)
	if not g or onGuide() then c:Hide(); return 0 end
	c:Show()
	local other = g.owner and g.owner ~= me
	c.name:SetText((g.name or "Goal") .. (other and (" (" .. g.owner .. ")") or ""))
	local n = goalNow(g, me)
	local items = ns.GoalItemsWords and ns.GoalItemsWords(n)
	c.gold:SetText(goalWords(n) .. (items and ("  |cff8d8b85" .. items .. "|r") or ""))
	c.bar:SetValue(n.pct)
	c.lvl:SetText(string.format("Level %d of %d", g.level or 0, g.goalLevel or 0))
	c.lbar:SetValue((g.level or 0) / math.max(1, g.goalLevel or 1))
	local right, route, extra = cardLines(me, g)
	c.right:SetText(right)
	c.route:SetText(route .. ((#extra > 0) and ("\n" .. table.concat(extra, "\n")) or ""))
	c:SetHeight(76 + num(c.route:GetStringHeight(), 12))
	return num(c:GetHeight(), 90)
end


P.RED_C = RED_C
P.clickHint = clickHint
P.fillCard = fillCard
P.gain = gain
P.splitStep = splitStep
P.stepClick = stepClick
P.todayFull = todayFull
P.todayItems = todayItems
