-- The Today tab and the Next box's model: the next steps (ns.SummaryText), trainers, and the row helpers
-- the other views share (gain, step clicks).
local _, ns = ...
local P = ns.P
local LEARN_MINS = 20   -- a trip to a trainer or the auction house for a recipe, and learning it
local LEND_DAYS = 2   -- how long the ask stays on the other character's list
local LEND, LEND_MINS = 0.25, 30   -- (of an alt's gold at most, and minutes of yours a recipe to sell has to bring, to be mailed the gold)
local LEARN_MAKE = 70   -- a week's making of one thing by one player, ten a day, however many the market takes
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
-- hours as words: "12 min", "3.5 h", "40 days"
local function ageWords(hours)
	return hours < 1 and string.format("%d min", math.floor(hours * 60)) or hours < 48 and string.format("%.1f h", hours)
		or string.format("%d days", math.floor(hours / 24))
end
-- an advisor option that is a training step ("train:<character>:<profession>"), optionally for one character
-- Where to find a trainer: one of your side's in your current zone if there is one, else a capital.
-- kind: a profession ("Skinning") or "Class" .. class ("ClassWarrior"). 2026-11-22: the list has both factions'
-- trainers, each with the side it serves (t.side "H", "A" or "AH"; none in older data, which was your side's only).
local CAPITALS = {
	Horde = { 1454, 1456, 1458 },      -- Orgrimmar, Thunder Bluff, Undercity
	Alliance = { 1453, 1455, 1457 },   -- Stormwind, Ironforge, Darnassus
}
-- 2026-12-22: the addon's own list first (the services, Services.lua), the nearest who teaches the rank `text` names
-- ("Artisan Mining"): the companion's has every trainer of a profession whatever they teach, and with no quest addon
-- installed it had none at all, so nearly every player was told to train and never where
-- (the one trainer no zone's map has: 2026-12-23, the advice review, "Visit the Enchanting trainer for Artisan (5g)" and
-- not where)
local INSIDE = { ["Enchanting Artisan"] = "Uldaman, Badlands (Annora, inside the dungeon: bring a group)" }
function ns.InsideTrainer(prof, rank) return rank and INSIDE[prof .. " " .. rank] end
function ns.TrainerWhere(kind, text)
	local svc = ns.qdb and ns.qdb.svc
	if type(svc) == "table" and ns.NearestService then
		local rank = text and (text:match("Artisan") or text:match("Expert") or text:match("Journeyman"))
		-- (a rank no trainer teaches is a book or a quest: Cooking's Expert)
		if ns.InsideTrainer(kind, rank) then return ns.InsideTrainer(kind, rank) end
		if rank and svc[kind .. " Journeyman"] and not svc[kind .. " " .. rank] then return nil end
		local which = rank and svc[kind .. " " .. rank] and (kind .. " " .. rank) or kind
		local t = ns.NearestService(which, true)
		local sea
		if not t then t, sea = ns.FarService(which) end
		local zone = t and ns.ZoneName(t.area)
		if zone then return string.format("%s %.1f, %.1f%s", zone, t.x, t.y, sea and ", across the sea" or "") end
		-- (none near you teaches that rank: the companion's list doesn't say who teaches what)
		if rank and svc[kind .. " " .. rank] then return nil end
	end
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
	local where = prof and ns.TrainerWhere(prof, o.steps[1])
	return o.steps[1] .. (where and (GREY .. " at " .. where .. "|r") or "")
end

-- A bank character (/gf bank on it): it buys, sells and mails, and never levels, so no levelling, questing, gathering or
-- training steps for it (2026-11-14: "assign my bank as a bank so we know it's not going to level").
-- a "Mail X to Y" errand of yours as it stands now: the companion wrote it from what you held when it last saw you, so
-- it's checked against your bags and bank. None left: nil; fewer: the count you have (2026-12-14, the owner's bank told
-- to "Mail Coarse Stone x129 to Code Execution": "my bank doesn't have any stone", it was in the mail by then)
local GOLD_LETTER = 10000   -- (as wowgold.alts' GOLD_MIN)
-- a character's errands for the others: the companion's (altPlans), and the gold another of yours asked this one for
-- (db.lend, the "Have Ed Dell mail you 3g" step). Asked on one character, it has to be on the other's list too: you see it
-- when you log in there. (2026-12-23, the advice review)
function ns.ErrandsOf(who)
	local ap = ns.data and ns.data.plan and ns.data.plan.altPlans and ns.data.plan.altPlans[who]
	local todo, l = ap and ap.todo or {}, ns.db and ns.db.lend
	if not (l and l.from == who and l.to and time() - (l.at or 0) < LEND_DAYS * 86400) or ns.LendSent(l) then return todo end
	local out = { { kind = "gold", to = l.to, value = l.value, title = string.format("Mail %s to %s", ns.UI.Plain(ns.Money(l.value)), l.to),
		sub = string.format("For %s: a vendor sells it, and the AH pays more", name(l.item)) } }
	for _, t in ipairs(todo) do out[#out + 1] = t end
	return out
end
function ns.LendSent(l)
	local at = ns.db and ns.db.mailed and ns.db.mailed["alt:gold:0:" .. (l.to or "")]
	return at ~= nil and time() - at < 86400 or l.value ~= nil and ns.Mailed ~= nil and ns.Mailed(l.to, "gold") >= l.value
end
-- an errand less what you've mailed of it already (ns.Mailed): nil once it's all on its way
local function unsent(t)
	if not (t and (t.kind == "mail" or t.kind == "gold") and t.to and ns.Mailed) then return t end
	local gone = ns.Mailed(t.to, t.kind == "gold" and "gold" or t.item)
	if gone <= 0 then return t end
	local out = {}
	for k, v in pairs(t) do out[k] = v end
	if t.kind == "gold" then
		out.value = (t.value or 0) - gone
		if out.value < GOLD_LETTER then return nil end
		out.title = string.format("Mail %s to %s", ns.UI.Plain(ns.Money(out.value)), t.to)
		return out
	end
	out.qty = (t.qty or 1) - gone
	if out.qty <= 0 then return nil end
	out.value = math.floor((t.value or 0) * out.qty / (t.qty or 1))
	out.title = (t.title or ""):gsub(" x%d+ to ", " x" .. out.qty .. " to ", 1)
	return out
end
function ns.AltErrandNow(t)
	t = unsent(t)
	-- (to sell: what your climbs don't use, as the Post tab has it. 2026-12-23, the advice review: "Sell Mithril Ore x13" beside
	-- "Kept for Engineering: 17")
	if t and t.kind == "sell" and t.item and C_Item and C_Item.GetItemCount and ns.CraftKeep then
		local left = (C_Item.GetItemCount(t.item, true, false, true, true) or 0) - ((ns.CraftKeep(ns.PlayerName()) or {})[t.item] or 0)
		if left <= 0 then return nil end
		if left >= (t.qty or 1) then return t end
		local out = {}
		for k, v in pairs(t) do out[k] = v end
		out.qty, out.value = left, math.floor((t.value or 0) * left / t.qty)
		out.title = (t.title or ""):gsub(" x%d+$", " x" .. left, 1)
		return out
	end
	-- (gold toward the goal: less what today's steps have you buy, ns.goldSpoken. 2026-12-23, the advice review: "Mail 287g
	-- 80s to Ed Elm, keeps 20s here", under two steps that buy 19g of recipes and writs)
	if t and t.kind == "gold" and t.goal and (ns.goldSpoken or 0) > 0 then
		local give = (t.value or 0) - ns.goldSpoken
		if give < GOLD_LETTER then return nil end
		local out = {}
		for k, v in pairs(t) do out[k] = v end
		out.value, out.keep = give, (t.keep or 0) + ns.goldSpoken
		out.title = string.format("Mail %s to %s", ns.UI.Plain(ns.Money(give)), t.to or "?")
		out.sub = (t.sub or ""):gsub("keeps .- here", "keeps " .. ns.UI.Plain(ns.Money(out.keep)):gsub("%%", "%%%%") .. " here", 1)
		return out
	end
	if not (t and t.kind == "mail" and t.item and C_Item and C_Item.GetItemCount) then return t end
	local have = C_Item.GetItemCount(t.item, true, false, true, true) or 0
	-- (less what today's crafts use: "Craft 10 Basic Campfire Kit" and "Mail Simple Wood x10", of the same ten. 2026-12-23)
	have = have - (ns.craftsUse and ns.craftsUse(t.item) or 0)
	if have <= 0 then return nil end
	-- ("in the bank", where they were when the companion looked: not once they're in your bags. 2026-12-23, the panel check)
	local fetched = (t.sub or ""):find(" (in the bank)", 1, true) and (C_Item.GetItemCount(t.item) or 0) >= math.min(have, t.qty or 1)
	if have >= (t.qty or 1) and not fetched then return t end
	local out = {}
	for k, v in pairs(t) do out[k] = v end
	if fetched then out.sub = t.sub:gsub(" %(in the bank%)", "", 1) end
	if have < (t.qty or 1) then
		out.qty = have
		out.title = (t.title or ""):gsub(" x%d+ to ", " x" .. have .. " to ", 1)
	end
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
-- The best MOST_STEPS steps first, in the order they're done, the rest after them (model.more: how many; the Gold page
-- folds those under "More"). (2026-12-23, the owner: "sure" to "the best eight steps and fold the rest under More"; the
-- longest lists had 12.) A trip to the auction house and the bank is one round: buying a craft's mats and making it aren't
-- pulled apart. A step without a gain counts as WORTH minutes of your time, by its key's first word
-- (the quest: the guide's box says it too)
local MOST_STEPS, BANK_SLOTS = 8, 3
-- A bank step you've begun stays till it's done: whether it's worth the walk is asked before you go, not again of what's
-- left while you stand there. 2026-12-24, the play review: the first of five things taken out and the other four were gone
-- from the page, as they no longer paid for the trip by themselves (17 times over 32 characters' evenings).
-- Begun: something of the list as it was shown has gone the way it says, within BEGUN_SECS. way: "out" of the bank or "in"
-- (GoldfangDB.bankTrip[character][way]: a /reload on the way doesn't forget it)
local BEGUN_SECS = 15 * 60
local function inBags(item) return C_Item.GetItemCount(item, false, false, false, false) or 0 end
local function bankBegun(way)
	local t = ns.db and ns.db.bankTrip and ns.db.bankTrip[ns.CharKey()]
	local s, now = t and t[way], time()
	if not s then return false end
	for item, was in pairs(ns.BagsIn() and s.items or {}) do
		local n = inBags(item)
		if (n - was) * (way == "out" and 1 or -1) > 0 then s.at = now end
		s.items[item] = n
	end
	return s.at ~= nil and now - s.at < BEGUN_SECS
end
local function bankShown(way, ...)
	if not (ns.db and ns.BagsIn()) then return end
	ns.db.bankTrip = ns.db.bankTrip or {}
	local key = ns.CharKey()
	local t = ns.db.bankTrip[key] or {}
	ns.db.bankTrip[key] = t
	local s = { at = bankBegun(way) and t[way].at or nil, items = {} }
	for _, list in ipairs({ ... }) do
		for _, x in ipairs(list) do s.items[x.item] = inBags(x.item) end
	end
	t[way] = s
end
local ROUND = { vbuy = true, ahbuy = true, mail = true, post = true, bank = true, make = true, raid = true }
local FIRST = { oldplan = true, riding = true }   -- (always among them)
local WORTH = { train = 20, rank = 20, cap = 20, prof = 15, learn = 15, mobfarm = 30, run = 30, grind = 30, quests = 20, alt = 5,
	quest = 10, fund = 5, lend = 5, writs = 15, keep = 3, noflip = 0 }
function ns.BestSteps(model)
	model.more = nil
	local steps = model.steps
	if #steps <= MOST_STEPS then return end
	local minute, rank = ns.MinuteWorth and ns.MinuteWorth() or 0, {}
	for i, st in ipairs(steps) do
		local key = st.meta and st.meta.key
		key = tostring(type(key) == "table" and key[1] or key or "")
		local kind = key:match("^(%a+)") or ""
		local w = st.meta and (st.meta.gain or st.meta.worth) or (WORTH[kind] or 5) * minute   -- (worth: what a letter carries)
		if FIRST[kind] then w = math.huge elseif ROUND[kind] or key:find("^Craft ") then w = 1e12 end
		rank[i] = { i = i, w = w }
	end
	table.sort(rank, function(a, b) return a.w > b.w or (a.w == b.w and a.i < b.i) end)
	local best, list = {}, {}
	for k = 1, MOST_STEPS do best[rank[k].i] = true end
	for i, st in ipairs(steps) do if best[i] then list[#list + 1] = st end end
	for i, st in ipairs(steps) do if not best[i] then list[#list + 1] = st end end
	for i, st in ipairs(list) do st.n = i end
	model.steps, model.more = list, #list - MOST_STEPS
end

function ns.SummaryText(me, money)
	local d = ns.data
	ns.headGoalPct = nil
	if not d or not d.plan then return ns.PlanText(me, money) end
	me = me or ns.PlayerName()
	money = money or GetMoney()
	-- riding, once you have the gold: bought first, so nothing below spends it (Common.lua's ns.RidingDue)
	local ride, rideAt = nil, nil
	if me == ns.PlayerName() and not ns.IsBank(me) then ride, rideAt = ns.RidingDue() end
	if ride and (money < ride or ns.IsSkipped("riding")) then ride = nil end
	money = money - (ride or 0)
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
		elseif ns.RouteMeasured(g) then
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
	-- (more at a high level, whose minutes are worth more: 2026-12-22, a 60 with 500g sent to flip for 12s)
	local SMALL = math.max(1000, 100 * (UnitLevel and UnitLevel("player") or 1))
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
	local old = ns.PlanOld()
	if old then
		local sub = string.format("The Goldfang companion's last prices are %d days old, so there's nothing to buy, craft or flip here. " ..
			"Start the companion, then type /reload.", old)
		step(string.format("%sThe gold plan is out of date|r %s(%s)|r", WHITE, GREY, sub),
			{ title = "The gold plan is out of date", sub = sub, icon = "Interface\\Icons\\INV_Misc_Note_01", key = "oldplan" })
	end

	if ride then
		step(string.format("%sLearn riding and get your first mount|r %s(~%s%s)|r", WHITE, GREY, ns.Money(ride), rideAt and (", " .. rideAt) or ""),
			{ title = "Learn riding and get your first mount", sub = string.format("About %s%s. You travel 60%% faster from then on, so it comes before anything else.",
				ns.UI.PlainShort(ride), rideAt and (" at " .. rideAt) or " at your race's riding trainer"), cost = ride,
				icon = "Interface\\Icons\\Ability_Mount_RidingHorse", key = "riding" })
	end
	-- auctions of yours that have ended: before anything's bought, crafted or posted (ns.AuctionsEnded)
	local ended, asked = {}, 0
	if me == ns.PlayerName() and ns.AuctionsEnded then ended, asked = ns.AuctionsEnded() end
	if #ended > 0 and asked >= ns.MinuteWorth() then
		local some, ids = {}, {}
		for i, x in ipairs(ended) do
			if i <= 3 then some[i] = x end
			ids[i] = x.item .. "x" .. x.qty
		end
		local words = ns.CountWords(some) .. (#ended > 3 and string.format(" + %d more", #ended - 3) or "")
		local sub = words .. ". These auctions have ended: what didn't sell is back in your mail"
		step(string.format("%sCollect your mail:|r %s", WHITE, sub), { title = "Collect your mail", sub = sub .. ", to post again.",
			icon = "Interface\\Icons\\INV_Letter_15", key = "ended:" .. table.concat(ids, ","), groups = { { items = ended } },
			note = "Auctions that ended: what didn't sell is back" })
	end
	local putting = bankBegun("in")
	-- (and what your climbs use later, out of your bags: next when you're at the bank anyway and it frees two slots, else
	-- after what you post, once it frees BANK_SLOTS. 2026-12-23, the owner on mats kept for a far-off climb: "I think all,
	-- just say to bank them")
	local put, freed = {}, 0
	if me == ns.PlayerName() and not old and ns.BankLater then put, freed = ns.BankLater(p) end
	local function putIn(key)
		local puts, ids, bought = {}, {}, {}
		for i, x in ipairs(put) do
			if i <= 4 then puts[i] = { item = x.item, qty = x.qty } end
			ids[i] = x.item
			if ns.BoughtKept(x.item) and #bought < 3 then bought[#bought + 1] = name(x.item) end
		end
		table.sort(ids)
		local words = ns.CountWords(puts) .. (#put > 4 and string.format(" + %d more", #put - 4) or "")
		step(string.format("%sPut in the bank:|r %s", WHITE, words), { title = "Put in the bank",
			sub = string.format("%s. Your professions use them later; it frees %d bag slots.", words, freed) ..
				(#bought > 0 and string.format(" You bought %s to craft with, and selling now pays less than you paid.", table.concat(bought, ", ")) or ""),
			icon = "Interface\\Icons\\INV_Misc_Bag_08", key = key .. table.concat(ids, ","), groups = { { items = put } }, put = true,
			note = string.format("For your professions later. Frees %d bag slots", freed) })
		bankShown("in", put)
		freed = 0
	end
	-- with no room left for what you buy, take out or are sent, that's first (it was after all of them, folded under "More", in
	-- front of a purchase needing 6 slots with 0 free. 2026-12-24, the play review). It stays first till it's done
	local trip = ns.db and ns.db.bankTrip and ns.db.bankTrip[ns.CharKey()]
	local room = ns.BagsFree and ns.BagsFree()
	if freed >= (putting and 1 or 2) and (putting and trip and trip["in"].first or not putting and room and room <= 1) then
		putIn("bank:put:")
		trip = ns.db.bankTrip and ns.db.bankTrip[ns.CharKey()]
		if trip and trip["in"] then trip["in"].first = true end
	end
	-- name what to buy and where: vendor mats aren't in an AH search
	-- (groups: a step's items, each list with a short label when there are several: the box shows them as icons, Tracker.lua.
	-- 2026-12-23, the owner: "the layout of this isn't very user friendly, grab these from bank, and then a paragraph")
	local vendorBuy, ahBuy, vendorCost, ahCost, vendorItem, ahItem = {}, {}, 0, 0, nil, nil
	local vendorItems, ahItems = {}, {}
	for _, b in ipairs(p.buy) do
		local into = b.vendor and vendorItems or ahItems
		into[#into + 1] = { item = b.item, qty = b.qty }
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
				groups = { { items = vendorItems } },
				key = "vbuy:" .. table.concat(vendorBuy, ",") })
	end
	if #ahBuy > 0 then
		-- (priced at what they cost on the AH today, the companion's buy price; one well up on its usual value said so,
		-- and the ones the Buy tab found over your max since: waiting. 2026-12-20, the owner: "Why does this say to do
		-- this in the gold tab if it's not going to let me buy the mats?")
		local up, over = {}, {}
		for _, b in ipairs(p.buy) do
			if not b.vendor then
				if b.usual and b.price and b.usual > 0 then
					up[#up + 1] = string.format("%s is up %d%% on its usual %s", name(b.item),
						math.floor((b.price / b.usual - 1) * 100 + 0.5), ns.Money(b.usual))
				end
				if ns.Pricey and ns.Pricey(b.item) then over[#over + 1] = name(b.item) end
			end
		end
		local on = ns.PlanBuyOn and ns.PlanBuyOn()
		local tip = {}
		if #up > 0 then tip[#tip + 1] = table.concat(up, ". ") .. ": the crafts pay at today's price." end
		if #over > 0 then
			tip[#tip + 1] = string.format("Over your max on the AH just now: %s. Wait for it, or raise your max (%s).",
				table.concat(over, ", "), ns.SettingPath("money", "Max AH price"))
		end
		-- (an estimate till the Buy tab has checked them: 2026-12-23, the owner, "maybe give a plan but require a scan of
		-- items in the plan first and then adjust the plan as needed")
		local at = ns.CheckedAt(p.buy)
		tip[#tip + 1] = at and ("Prices checked at the auction house " .. ns.Ago(at) .. ".") or ns.CHECK_FIRST
		local title = at and "Buy on the AH" or "Check prices, then buy on the AH"
		step(string.format("%s%s:|r %s %s(~%s; Goldfang AH panel > Buy)|r",
			WHITE, title, table.concat(ahBuy, ", "), GREY, ns.Money(ahCost)),
			{ title = title, sub = table.concat(ahBuy, ", "), cost = ahCost, item = ahItem, action = "planbuy",
				groups = { { items = ahItems } },
				pill = (#over > 0 and string.format("%d over your max", #over)) or (on and "on Buy tab" or "add to Buy tab"),
				pillStyle = #over > 0 and "warn" or (on and "good" or "info"),
				extra = #tip > 0 and table.concat(tip, "\n") or nil,
				key = "ahbuy:" .. table.concat(ahBuy, ",") })
	end
	if #p.mail > 0 then
		local m, froms, by = {}, {}, {}
		for _, x in ipairs(p.mail) do
			m[#m + 1] = string.format("%s x%d from %s", name(x.item), x.qty, x.from)
			local g = by[x.from]
			if not g then g = { label = "From " .. x.from, items = {} }; by[x.from], froms[#froms + 1] = g, g end
			g.items[#g.items + 1] = { item = x.item, qty = x.qty }
		end
		step("Mail to " .. me .. ": " .. table.concat(m, ", "), { title = "Have your alts mail you mats", sub = table.concat(m, ", "), item = p.mail[1].item, groups = froms, key = "mail:" .. table.concat(m, ",") })
	end
	local crafts, craftProfit, usesBought, craftItem, craftMade, craftItems = {}, 0, false, nil, {}, {}
	for _, e in ipairs(p.crafts) do
		if e.n > 0 then
			crafts[#crafts + 1] = string.format("%d %s", e.n, ns.CraftName(e.c))
			craftProfit = craftProfit + e.n * (e.gain or e.c.profit or 0)
			craftItem = craftItem or e.c.item
			craftItems[#craftItems + 1] = { item = e.c.item, qty = e.n }
			if me == ns.PlayerName() and not old then ns.CraftToSell(e.c.spell, e.c.item, e.c.out, e.n) end
			craftMade[e.c.item] = true
			usesBought = usesBought or e.bought > 0
		end
	end
	if me == ns.PlayerName() and not old then ns.RoundShown(p) end
	-- what the crafts use that isn't in your bags yet: fetched before you craft
	if #p.post > 0 then
		local words = ns.CountWords(p.post)
		step(string.format("%sCollect your mail:|r %s", WHITE, words), { title = "Collect your mail", sub = words .. " for the crafts below.",
			icon = "Interface\\Icons\\INV_Letter_15", key = "post:" .. words, groups = { { items = p.post } }, note = "For your crafts" })
	end
	-- goods in the bank that would sell too: worth the walk to it (three minutes of yours), or you're off there already
	local idle, idleWorth, vend, vendWorth = {}, 0, {}, 0
	if me == ns.PlayerName() and not old then idle, idleWorth, vend, vendWorth = ns.BankToSell(p) end
	idleWorth = idleWorth + vendWorth
	local send, sendWorth = {}, 0   -- (and what your other characters wait for)
	if me == ns.PlayerName() and not old then send, sendWorth = ns.BankToMail(p) end
	local taking = bankBegun("out")
	if not taking and idleWorth + sendWorth < (#p.bank > 0 and 1 or 3) * ns.MinuteWorth() then idle, idleWorth, send, vend = {}, 0, {}, {} end
	if #p.bank > 0 or #idle > 0 or #send > 0 or #vend > 0 then
		local w = {}
		for i, x in ipairs(idle) do if i <= 4 then w[#w + 1] = string.format("%s x%d", name(x.item), x.qty) end end
		local sell = #idle > 0 and (table.concat(w, ", ") .. (#idle > 4 and string.format(" + %d more", #idle - 4) or "")) or nil
		local words = #p.bank > 0 and ns.CountWords(p.bank) or nil
		local sub = (words and (words .. " for the crafts below") or "") .. (words and sell and ". " or "") .. (sell and (sell .. " to post on the AH") or "")
		if #vend > 0 then
			local v = {}
			for i, x in ipairs(vend) do if i <= 3 then v[#v + 1] = { item = x.item, qty = x.qty } end end
			sub = sub .. (sub ~= "" and ". " or "") .. ns.CountWords(v) .. (#vend > 3 and string.format(" + %d more", #vend - 3) or "") .. " for a vendor"
		end
		if #send > 0 then sub = sub .. (sub ~= "" and ". " or "") .. ns.CountWords(send) .. " to mail" end
		local groups, all = {}, {}
		for _, g in ipairs({ { label = "For your crafts", items = p.bank }, { label = "Sell on the AH", items = idle },
				{ label = "Sell to a vendor", items = vend }, { label = "Mail", items = send } }) do
			if #g.items > 0 then groups[#groups + 1], all[#all + 1] = g, g.label .. ": " .. ns.CountWords(g.items) end
		end
		step(string.format("%sTake from the bank:|r %s", WHITE, sub), { title = "Take from the bank", sub = sub .. ".",
			groups = groups, take = me == ns.PlayerName() or nil, extra = (#idle > 4 or #vend > 3) and table.concat(all, "\n") or nil,
			gain = idleWorth > 0 and idleWorth or nil, icon = "Interface\\Icons\\INV_Misc_Bag_08", key = "bank:" .. (words or "") .. (sell or "") .. (#send > 0 and "mail" or "") .. (#vend > 0 and "vendor" or "") })
		bankShown("out", p.bank, idle, vend, send)
		if freed >= (putting and 1 or 2) then putIn("bank:put:") end
	end
	if #p.make > 0 then
		local words = ns.MakeWords(p)
		local title = p.makeBought and "Make your mats" or "Make from your own mats"
		step(string.format("%s%s:|r %s %s(cheaper than buying them)|r", WHITE, title, words, GREY),
			{ title = title, sub = words .. ". Cheaper than buying them.", item = p.make[1].item, groups = { { items = p.make } },
				note = "Cheaper than buying them",
				key = "make:" .. words })
	end
	-- what gets posted, and the flips, are worked out first: a craft whose products the post step sells is a step of its
	-- own just before it, however small (it rode along in the post step, "craft 6 Copper Bar first". 2026-12-23, the
	-- owner: "this says post without saying to craft it first": the box cut the line before its "first")
	local cash = math.max(0, money - (p.spent or 0))
	local now, later, deposits, hold, vendor, raidHold, dipHold = ns.PostQueue(p, cash)
	-- (short of deposits with goods for a vendor in hand: those first, what they bring pays deposits. A new player with 20c
	-- was told to post one of six dyes, then to sell 90c of herbs to a vendor, then to post the rest. 2026-12-24)
	local vendorFirst = false
	if #later > 0 and #vendor > 0 then
		local brings = 0
		for _, x in ipairs(vendor) do brings = brings + (ns.VendorPrice(x.item) or 0) * x.qty end
		if brings > 0 then
			now, later, deposits, hold, vendor, raidHold, dipHold = ns.PostQueue(p, cash + brings)
			vendorFirst, cash = true, cash + brings
		end
	end
	local spare = math.max(0, cash - deposits)
	local fn, fprofit, fcost, fat, fholds = ns.FlipSummary(math.max(0, spare - ns.Reserve()))   -- (as the Flip tab: never your reserve)
	local postsCraft = false
	for _, x in ipairs(now) do postsCraft = postsCraft or craftMade[x.item] == true end
	-- (a round you've begun: its last craft too, however small)
	local craftSmall = craftProfit < SMALL and not postsCraft and not (me == ns.PlayerName() and not old and ns.RoundGoing())
	-- (not shown: what it would make isn't a vendor's either. "Vendor instead: Elixir of Minor Force x8" with 2 in the bags,
	-- and again with none. 2026-12-24, the play review)
	for i = craftSmall and #vendor or 0, 1, -1 do
		local x = vendor[i]
		if x.made then
			x.value, x.qty = x.value * (x.qty - x.made) / x.qty, x.qty - x.made
			if x.qty <= 0 then table.remove(vendor, i) end
		end
	end
	if #crafts > 0 then
		step(string.format("Craft %s %s(%s+%s profit when sold)|r", table.concat(crafts, ", "), GREY,
			usesBought and "with the mats from above; " or "", ns.Money(craftProfit)),
			-- (its crafts as items under it, as the other steps': the names ran out of the box's line, 2026-12-23)
			{ small = craftSmall, title = "Craft to sell", sub = ns.UI.Plain(table.concat(crafts, ", "))
				.. (usesBought and ". With the mats from above; profit when sold" or ". Profit when sold"), gain = craftProfit, item = craftItem,
				groups = { { items = craftItems } }, note = usesBought and "With the mats from above. Profit when sold" or "Profit when sold" })
	end
	local function vendorStep()
		local v, names, back = {}, {}, false   -- (back: your own auctions of one keep coming back; else a vendor just pays as much)
		for _, x in ipairs(vendor) do
			local tries, sold = ns.SellStats(x.item)
			local each = ns.Money(ns.VendorPrice(x.item) or 0)
			names[#names + 1] = name(x.item) .. " x" .. x.qty
			back = back or ns.PostVerdict(x.item) == "vendor"
			v[#v + 1] = ns.PostVerdict(x.item) == "vendor"
				and string.format("%s x%d (%d of %d sold; vendor %s each)", name(x.item), x.qty, sold, tries, each)
				or string.format("%s x%d (vendor %s each)", name(x.item), x.qty, each)
		end
		step(string.format("%sVendor instead|r %s(%s; the merchant panel sells them):|r %s",
			WHITE, GREY, back and "your auctions of these keep coming back, or a vendor pays about as much" or "a vendor pays about as much as the AH", table.concat(v, ", ")),
			{ title = "Vendor instead", sub = table.concat(names, ", ") .. ". " .. (back and "Your auctions of these keep coming back, or a vendor pays about as much."
				or "A vendor pays about as much as the AH would after its cut and deposit.") .. (vendorFirst and " It pays the deposits below." or ""), item = vendor[1].item,
				groups = { { items = vendor } }, note = back and "Your auctions of these keep coming back" or "A vendor pays about as much as the AH" })
	end
	if vendorFirst and #vendor > 0 then vendorStep() end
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
		local from = (postsCraft and #idle > 0 and "With what you craft and take from the bank") or (postsCraft and "With what you craft above")
			or (#idle > 0 and "With what you took from the bank") or nil
		step(string.format("%sPost on the AH|r %s~%s|r %s(deposits ~%s; AH panel > Post):|r%s",
			WHITE, GREEN, ns.MoneyShort(total * ns.AH_KEEP), GREY,
			ns.MoneyShort(deposits), table.concat(list)),
			{ title = "Post on the AH", sub = table.concat(names, ", ") ..
				(#now > 4 and string.format(" + %d more", #now - 4) or "")
				-- ("Copper Ore x20 to post on the AH", and not a word of it here: it's in the list once it's in your bags. 2026-12-23)
				.. (from and (". " .. from) or ""),
				groups = { { items = now } }, note = from,
				gain = total * ns.AH_KEEP, item = now[1].item, action = "post", key = "post:" .. table.concat(names, ","),
				extra = string.format("Deposits ~%s, refunded when they sell.", ns.Money(deposits)) })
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
	if vendor and #vendor > 0 and not vendorFirst then vendorStep() end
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
			-- (not what the steps above post or fetch to sell already, nor what a climb of yours needs)
			local told = {}
			for _, t in ipairs({ idle, ns.SellFromBags(p) }) do for _, x in ipairs(t) do told[x.item] = true end end
			for _, x in ipairs(sell) do
				local qty = told[x.item] and x.sell == "now" and 0 or ns.SpareOf(x.item, p)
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
	-- (at the bank already, taking out: two slots are enough still, the last thing taken or not. 2026-12-24, the play review:
	-- the "put in" half went from the page with the last of the "take out" half)
	if freed >= (putting and 1 or taking and 2 or BANK_SLOTS) then putIn("keep:") end
	-- flips with what's left after deposits: small, fast ones from the hourly AH data, and limited-stock vendor items
	-- (not ones worth less than the minutes they take, to buy and post again: 12s to a 60 with 500g, 2026-12-22; "+3s 3c, 1
	-- listing" to the owner's 32 with 17g, 2026-12-23)
	if fn > 0 and fprofit >= ns.MinuteWorth() * (1 + fn / 2) then
		step(string.format("%sFlip on the AH|r %s+%s|r %s(%d listing%s for ~%s; AH panel > Flip)|r", WHITE, GREEN,
			ns.MoneyShort(fprofit), GREY, fn, fn > 1 and "s" or "", ns.MoneyShort(fcost)),
			{ title = "Flip on the AH", sub = string.format("%d listing%s for ~%s%s", fn, fn > 1 and "s" or "", ns.UI.PlainShort(fcost),
				(fholds or 0) > 0 and string.format(" (%d to hold)", fholds) or ""),
				gain = fprofit, action = "flip", icon = "Interface\\Icons\\INV_Misc_Coin_02", small = fprofit < SMALL, key = "flip" })
	end
	-- training first: a profession at its cap can't go up till it's trained (2026-12-22, the advice review: "Level
	-- Engineering to 250" two steps before "Train Engineering", at 225/225)
	local training, trainLater = {}, {}
	if a and a.options then
		for _, o in ipairs(a.options) do
			local prof = o.key and o.key:match("^train:[^:]+:(.+)$")
			if prof and isTrain(o, me) then training[prof] = true end
			if o.verdict == "do" and isTrain(o, me) and o.steps and o.steps[1] and not (prof and ns.TrainedSince(me, prof)) and not ns.IsBank(me) then
				local where = prof and ns.TrainerWhere(prof, o.steps[1])
				local sub = (o.steps[1]:match("^[^:]+:%s*(.*)$") or o.steps[1]):gsub("^%l", string.upper) .. (where and (" at " .. where) or "")
				-- (not at its cap and no trainer in this zone: when you pass one, after what pays. 2026-12-23, the advice review: at
				-- 218 of 225, "Visit the Tailoring trainer at Dustwallow Marsh, across the sea" was the first step of the day)
				local live = prof and me == ns.PlayerName() and ns.LiveProfessions and ns.LiveProfessions()[prof]
				local zone = ns.MyArea and ns.ZoneName and ns.MyArea() and ns.ZoneName(ns.MyArea())
				-- (nor one you can't pay for: "Train Tailoring", 5g, second of the day's steps for a 55 with 60s. At the cap it says
				-- what it takes, after what earns it; under it, nothing yet)
				local money = me == ns.PlayerName() and GetMoney and GetMoney()
				if money and (o.capital or 0) > money then
					if not live or not live.rank or live.rank >= (live.max or 0) then
						trainLater[#trainLater + 1] = { o, prof, string.format("It costs %s and you have %s. %s", ns.UI.PlainShort(o.capital), ns.UI.PlainShort(money), sub) }
					end
				elseif live and live.rank and live.max and live.rank < live.max and where and not (zone and where:find(zone, 1, true)) then
					trainLater[#trainLater + 1] = { o, prof, string.format("At %d of %d, so no trip for it yet. %s", live.rank, live.max, sub) }
				else
					step(trainStep(o), { key = o.key, title = prof and ("Train " .. prof) or nil, icon = "Interface\\Icons\\INV_Misc_Book_11", sub = sub })
				end
			end
		end
	end
	-- (and one the zone's own trainer can raise, near its cap: Skinning 200 of 225 beside the trainer who teaches Artisan,
	-- and the word of it two pages away. 2026-12-23, the advice review)
	local capped = {}
	local function capStep(prof, live, rank)
		step(string.format("%s%s|r %s(%s)|r", WHITE, rank.text, GREY, prof), { title = string.format("Raise %s's cap (%d/%d)", prof, live.rank, live.max),
			sub = rank.text .. (rank.needs and (". It asks for " .. rank.needs) or ""), icon = ns.ProfIcon(prof), action = "smithing",
			key = "cap:" .. prof .. live.max })
	end
	if me == ns.PlayerName() and not ns.IsBank(me) and ns.LiveProfessions and ns.ProfessionTrainerLine and ns.RankTrainerKind then
		local names = {}
		for prof in pairs(ns.LiveProfessions()) do names[#names + 1] = prof end
		table.sort(names)
		for _, prof in ipairs(names) do
			local live = ns.LiveProfessions()[prof]
			local info = not training[prof] and live.rank and live.max and live.max > 0 and { name = prof, rank = live.rank, max = live.max }
			local rk = info and ns.ProfessionRankInfo(info)
			local t = rk and rk.ready and not ns.InsideTrainer(prof, rk.name) and rk.how ~= "book" and rk.how ~= "quest" and ns.NearestService and ns.NearestService(ns.RankTrainerKind(prof, rk.name), true)
			local here = t and ns.MyArea and t.area == ns.MyArea()
			-- (or the quest that raises it, from someone in this zone: 225 of 225 in Tanaris, Cooking's quest there, and not a
			-- word of it here)
			local zone = rk and rk.how == "quest" and rk.ready and ns.MyArea and ns.ZoneName and ns.ZoneName(ns.MyArea() or 0)
			local line = zone and zone ~= "" and ns.ProfessionTrainerLine(info)
			if line and line.ready and line.text:sub(-#zone) == zone then capStep(prof, live, line); capped[prof] = true end
			-- (Journeyman's 4s 50c with 3s 92c in hand, at 53 of 75: no step; at the cap the advice has "Save for ...")
			if t and (ns.RankFee(prof, rk.cap) or 0) > (GetMoney and GetMoney() or 0) then t = nil end
			if t and (here or live.rank >= live.max) then
				training[prof] = true
				local where = string.format("%s, %s", t.who or "a trainer", ns.ZoneName and ns.ZoneName(t.area) or "")
				step(string.format("%sTrain %s %s|r %s(%s)|r", WHITE, rk.name, prof, GREY, where), { key = "rank:" .. prof .. live.max,
					title = string.format("Train %s %s", rk.name, prof), icon = "Interface\\Icons\\INV_Misc_Book_11", action = "train:" .. prof,
					sub = string.format("%s%s · you're at %d of %d, and it takes it to %d", where, here and " (this zone)" or "", live.rank, live.max, rk.cap) })
			end
		end
	end
	-- a profession step that pays for itself and fits your gold (wowgold.profplan; Details has the whole plan)
	-- (else one that today's sales will pay for, said so: 2026-12-23, 126 Light Leather in the bags and no word of them)
	local climbs = ns.ProfNextSteps(me, spare)
	local after = #climbs == 0
	if after then
		local soon = spare
		for _, x in ipairs(model.steps) do
			local k = x.meta.key
			if type(k) == "string" and (k:find("^post:") or k:find("^bank:")) then soon = soon + (x.meta.gain or 0) end
		end
		climbs = { ns.ProfNextSteps(me, soon, soon - spare)[1] }
	end
	for _, c in ipairs(old and {} or climbs) do
		local prof, m = c.prof, c.m
		-- (at the cap, with no trainer step above: the book or the quest that raises it comes first. 2026-12-23, the advice
		-- review: "Level Cooking to 250" at 225 of 225, with not a word of the quest)
		local live = me == ns.PlayerName() and ns.LiveProfessions and ns.LiveProfessions()[prof]
		local rank = live and not training[prof] and live.max and live.rank >= live.max and ns.ProfessionTrainerLine
			and ns.ProfessionTrainerLine({ name = prof, rank = live.rank, max = live.max })
		if rank and rank.ready and not capped[prof] then capStep(prof, live, rank) end
		if not rank and c.inHand then
			step(string.format("%sLevel %s to %d|r %s(you have the mats: %s; Details: %s plan)|r", WHITE, prof, m.skill, GREY, crafted(m.crafts), prof),
				{ title = string.format("Level %s to %d", prof, m.skill),
					sub = ((m.capital or 0) > 0 and string.format("You have most of its mats · ~%s to buy", ns.UI.PlainShort(m.capital))
						or "You have the mats · nothing to buy") .. " · click: what to make",
					pill = "mats in hand", pillStyle = "good", action = "smithing", icon = ns.ProfIcon(prof), key = "prof:" .. prof .. m.skill })
		elseif not rank then
		step(string.format("%sLevel %s to %d|r %s(~%s of mats as you go, pays for itself once sold: %s; Details: %s plan)|r", WHITE, prof,
			m.skill, GREY, ns.MoneyShort(m.capital), crafted(m.crafts), prof),
			{ title = string.format("Level %s to %d", prof, m.skill),
				sub = (m.capital or 0) > 0 and string.format("Pays for itself · ~%s of mats to buy%s · click: what to make and buy", ns.UI.PlainShort(m.capital),
						after and ", once the sales above come in" or "")
					or "Pays for itself · nothing to buy · click: what to make and gather",
				-- ("free" beside "~6g 45s of mats to buy": 2026-12-23, the advice review)
				pill = (m.capital or 0) > 0 and "pays back" or "free", pillStyle = "good", action = "smithing", icon = ns.ProfIcon(prof),
				key = "prof:" .. prof .. m.skill })
		end
	end
	-- a recipe that pays for itself within the week: one, the best (2026-12-23, the advice review: an alchemist of 60 with
	-- 650g and no word of Arcanite Bar, 7g to learn and ~40g a week)
	if not ns.IsBank(me) and not old then
		local top
		for prof, pl in pairs(d.plan.profPlans and d.plan.profPlans[me] or {}) do
			local live = me == ns.PlayerName() and ns.LiveProfessions and ns.LiveProfessions()[prof]
			local rank = live and live.rank or pl.from or 0
			-- (transmutes share one cooldown: what another brings over the best you know. 2026-12-24)
			local knows = 0
			for _, e in ipairs(pl.earn or {}) do
				if e.shared and (e.known or me == ns.PlayerName() and e.spell and ns.KnowsRecipe and ns.KnowsRecipe(e.spell)) then knows = math.max(knows, e.weekly or 0) end
			end
			for _, e in ipairs(pl.earn or {}) do
				local fee = e.buy and ns.RecipePrice(e.buy, e.buy.price) or e.fee
				if e.spell and not e.known and fee and fee > 0 and (e.skill or 999) <= rank and fee <= spare
						and not (me == ns.PlayerName() and ns.KnowsRecipe and ns.KnowsRecipe(e.spell)) then
					-- (as many as sell, as you'd make, and as your gold buys the mats for once: a flask recipe of 100g "earns
					-- 102g a week" with 1,300g of mats)
					-- (with a cooldown, one's sold before the next: your gold has to cover one, not the week's. 2026-12-23, the
					-- advice review: "~21g a week if you make one each time you can" was two of them, of one every 2 days)
					local afford = (e.cost or 0) > 0 and (spare - fee) / e.cost or math.huge
					if e.cooldown and afford >= 1 then afford = math.huge end
					local n = math.min(e.per_week or 0, LEARN_MAKE, afford)
					local week = math.floor(n * (e.profit or 0))
					local more = week - (e.shared and knows or 0)
					if more >= fee and (not top or more - fee > top.more - top.fee) then
						top = { e = e, fee = fee, prof = prof, week = week, more = more, n = n }
					end
				end
			end
		end
		if me == ns.PlayerName() then ns.recipeToLearn = nil end
		if top and top.more - top.fee >= ns.MinuteWorth() * LEARN_MINS then
			local e = top.e
			-- (the vendor's one is for that: not to buy and sell on too. 2026-12-23, ns.VendorFlipWaits)
			if me == ns.PlayerName() then ns.recipeToLearn = e.buy and e.buy.item end
			local from = e.buy and string.format("%s (%s, %s)", e.buy.name or "its recipe", ns.UI.PlainShort(top.fee), ns.RecipeFrom(e.buy))
				or string.format("the %s trainer (%s)", top.prof, ns.UI.PlainShort(top.fee))
			step(string.format("%sLearn %s|r %s(%s)|r", WHITE, e.name or name(e.item), GREY, from), { key = "learn:" .. e.spell,
				title = string.format("Learn %s", e.name or name(e.item)), action = "smithing", icon = ns.ProfIcon(top.prof),
				sub = string.format("%s. Makes about %s each after mats: ~%s a week if you make %s", (from:gsub("^%l", string.upper)), ns.UI.PlainShort(e.profit),
					-- (as many as it says: "31s each: ~3g 03s a week if you make 9" was 9.7 of them)
					ns.UI.PlainShort(e.cooldown and top.week or math.max(1, math.floor(top.n)) * (e.profit or 0)),
					e.cooldown and (e.cooldown > 86400 and string.format("one every %d days", math.floor(e.cooldown / 86400 + 0.5)) or "one a day")
						or string.format("%d", math.max(1, math.floor(top.n)))) })
		end
	end
	-- (what the climb above buys is spent: its mats, six recipes to flip and five writs came to more than the gold in hand.
	-- 2026-12-23, the advice review)
	if not after and not old then
		for _, c in ipairs(climbs) do spare = math.max(0, spare - (c.m.capital or 0)) end
	end
	-- the vendor flips your gold covers, all of them in one step (2026-12-22, the advice review: it named the best and left
	-- the rest to Details, 20g of recipes to a character 64g short of its mount)
	local vfl, vfSum, vfCost = {}, 0, 0
	for _, x in ipairs(ns.VendorFlips(spare)) do
		if vfCost + x.buy <= spare then vfl[#vfl + 1], vfSum, vfCost = x, vfSum + x.profit, vfCost + x.buy end
	end
	if #vfl > 1 and not old then
		local w = {}
		for i, x in ipairs(vfl) do
			local where = ns.VendorFlipWhere(x)
			if i <= 3 then
				w[#w + 1] = string.format("%s (%s, %s)", name(x.item), (ns.UI.Plain(where or ""):gsub(" [%d%.]+, [%d%.]+.*$", "")), ns.UI.PlainShort(x.buy))
			end
		end
		local sub = "When you pass by: " .. table.concat(w, ", ") .. (#vfl > 3 and string.format(" + %d more", #vfl - 3) or "") ..
			-- ("+90g", as if each vendor always had one: they stock one or two, and other players buy them too. 2026-12-23)
			". Vendors stock only one or two, so some may be sold out"
		step(string.format("%sVendor flips when you pass by:|r %s", WHITE, sub:gsub("^[^:]+: ", "")),
			{ title = string.format("%d vendor flips: buy there, sell on the AH", #vfl), sub = sub, gain = vfSum, item = vfl[1].item,
				action = "vendorflips", key = "vflip:" .. vfl[1].item .. ":" .. #vfl })
	elseif #vfl > 0 and not old then
		local x = vfl[1]
		local where = ns.VendorFlipWhere(x)
		step(string.format("%sVendor flip when you pass by:|r %s %s(%s, AH ~%s%s)|r", WHITE, name(x.item), GREY, ns.MoneyShort(x.buy),
			ns.MoneyShort(x.sell), where and ("; " .. where) or ""),
			{ title = "Vendor flip: " .. name(x.item), sub = string.format("When you pass by: %s · buy %s", ns.UI.Plain(where or ""), ns.UI.PlainShort(x.buy)),
				gain = x.profit, item = x.item, action = "vendorflips", key = "vflip:" .. x.item })
	end
	-- (one your gold doesn't cover, that pays for the letter many times over, with the gold on another of yours: 44s in hand
	-- next door to Un'Goro, a 2g 20s recipe there that sells for ~50g, and 48g on an alt. One letter: none beside another
	-- that sends as much. 2026-12-23, the advice review)
	if me == ns.PlayerName() and not old and not ns.IsBank(me) then
		local who, gold = nil, 0
		for c, g in pairs(d.plan.gold or {}) do
			if c ~= me and type(g) == "number" and g > gold and ns.CanMail(c) then who, gold = c, g end
		end
		local best
		for _, x in ipairs(who and ns.VendorFlips(math.floor(gold * LEND)) or {}) do
			if x.buy > spare - vfCost and x.profit >= x.buy and x.profit >= ns.MinuteWorth() * LEND_MINS and (not best or x.profit > best.profit) then best = x end
		end
		for c, x in pairs(best and d.plan.altPlans or {}) do
			for _, t in ipairs(c ~= me and x.todo or {}) do
				if t.kind == "gold" and t.to == me and (t.value or 0) >= best.buy then best = nil break end
			end
			if not best then break end
		end
		if best and ns.LendSent({ to = me }) then best = nil end   -- (on its way: it's in the mailbox)
		if not best and ns.db and ns.db.lend and ns.db.lend.to == me then ns.db.lend = nil end
		if best then
			local ask = math.ceil(best.buy / (best.buy < 10000 and 1000 or 10000)) * (best.buy < 10000 and 1000 or 10000)
			local where = ns.UI.Plain(ns.VendorFlipWhere(best) or "")
			if ns.db then ns.db.lend = { from = who, to = me, value = ask, item = best.item, at = time() } end
			step(string.format("%sMail %s from %s|r %sfor %s: %s there, AH ~%s|r", WHITE, ns.Money(ask), who, GREY, name(best.item), ns.MoneyShort(best.buy), ns.MoneyShort(best.sell)),
				{ title = string.format("Have %s mail you %s for %s", who, ns.UI.PlainShort(ask), name(best.item)), icon = "Interface\\Icons\\INV_Letter_15", item = best.item,
					sub = string.format("%s costs %s at %s and sells for about %s on the AH. Buy it when you pass by; the vendor may be sold out", name(best.item),
						ns.UI.PlainShort(best.buy), where, ns.UI.PlainShort(best.sell)), gain = best.profit, action = "vendorflips", key = "lend:" .. best.item })
		end
	end
	for _, x in ipairs(trainLater) do
		step(trainStep(x[1]), { key = x[1].key, title = string.format(x[3]:find("^It costs") and "Save for %s training" or "Train %s when you pass a trainer", x[2]), icon = "Interface\\Icons\\INV_Misc_Book_11", sub = x[3] })
	end
	local wr = me == ns.PlayerName() and not old and not ns.IsBank(me) and ns.WritsWorth and ns.WritsWorth(spare - vfCost)
	if wr then
		local w = {}
		for i, z in ipairs(wr.zones) do
			w[i] = string.format("%s (%d, +%s)", ns.ZoneName(z.area) or "?", z.n, ns.UI.PlainShort(z.gain))
		end
		local sub = string.format("Buy each writ and its item on the AH (~%s in all), then hand them in when you're there: %s%s", ns.UI.PlainShort(wr.cost),
			table.concat(w, ", "), wr.more > 0 and string.format(". %d more zone%s after that", wr.more, wr.more == 1 and "" or "s") or "")
		step(string.format("%sCraftsman's Writs:|r %s", WHITE, sub), { title = string.format("%d Craftsman's Writ%s to buy and hand in", wr.n, wr.n == 1 and "" or "s"),
			sub = sub, gain = wr.gain, icon = "Interface\\Icons\\INV_Misc_Note_02", action = "writs", key = "writs" })
	end
	if me == ns.PlayerName() then ns.goldSpoken, ns.craftsUse = vfCost + (wr and wr.cost or 0) + (p.spent or 0), p.uses end
	-- gold to spare and no flip for it: say why, and where the next one turns up (2026-12-18, the owner with 22g on his
	-- bank: "it still doesn't suggest any flips, wondering if there's a gap here". The AH had 2-3 listings under what
	-- they resell for; the plan said nothing at all)
	if fn == 0 and #vfl == 0 and spare >= IDLE_GOLD and not old then
		-- (no list at all is not an old one: 2026-12-22, the product review: a player whose prices come with none was told
		-- to log out and back in for it, every day)
		local none = not (d.plan.flips and d.plan.flips.at)
		local stale = not none and not ns.FlipsFresh()
		local sub = none and "Goldfang has no list of cheap listings for your auction house yet. The Snipe tab catches them " ..
			"as they appear." or stale and "Your AH data is too old to buy from. Log out and back in once the companion has run, " ..
			"or type /reload." or "Nothing on the AH is cheap enough to resell at a profit right now. The Snipe tab " ..
			"catches cheap listings as they appear."
		local title = none and "No flip list yet" or "No safe flips right now"
		step(string.format("%s%s|r %s(%s)|r", WHITE, title, GREY, sub),
			{ title = title, sub = sub, action = (not stale) and "snipe" or nil,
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
		for who, g in pairs(d.plan.gold or {}) do   -- (2026-11-27: a character who can mail you: ns.CanMail)
			if who ~= me and g > donorGold and ns.CanMail(who) then donor, donorGold = who, g end
		end
		local fund = math.min(donorGold - 30, math.ceil(all / 100) * 100)   -- whole silver; the sender pays 30c postage
		-- (one whose own page has it mail you more anyway: that letter. 2026-12-23, the advice review: "Have Till mail you 10s"
		-- here, "Mail 32g 15s to Ada" on Till's)
		local sent
		for who, x in pairs(d.plan.altPlans or {}) do
			for _, t in ipairs(who ~= me and x.todo or {}) do
				if t.kind == "gold" and t.to == me and (t.value or 0) >= math.max(need, sent or 0) and ns.CanMail(who) then
					donor, donorGold, sent = who, (d.plan.gold or {})[who] or t.value, t.value
				end
			end
		end
		fund = sent or fund
		if donor and fund >= need then
			step(string.format("%sMail %s from %s|r %s(has %s) to %s for deposits. It comes back as things sell.|r",
				WHITE, ns.Money(fund), donor, GREY, ns.Money(donorGold), me),
				{ title = string.format("Have %s mail you %s", donor, ns.UI.PlainShort(fund)), icon = "Interface\\Icons\\INV_Letter_15",
					sub = string.format(sent and "It's on %s's own list. It covers the auction house deposits on %s%s too." or
						"%sFor the auction house deposits on %s%s. It comes back as they sell.", sent and donor or "", table.concat(l, ", "),
						rest > 0 and string.format(" + %d more", rest) or ""), key = "fund:" .. donor })
			-- (the letter first of all: it's an hour on its way, and what's above may need it: "Train Mining, 45s" over it
			-- with 19s in hand. 2026-12-23, the advice review)
			local steps = model.steps
			if #steps > 1 and steps[#steps].meta.key == "fund:" .. donor then table.insert(steps, 1, table.remove(steps)) end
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
	-- (one step for each character you mail, whatever's in the letter: 2026-12-22, the advice review, a bank character
	-- with four steps to mail the same alt four things; what's worth little is small stuff)
	local letters, byTo = {}, {}
	for _, t0 in ipairs(ns.ErrandsOf(me)) do
		local t = t0
		if me == (ns.PlayerName and ns.PlayerName()) then t = ns.AltErrandNow(t0) end   -- (yours: as you hold them now)
		if t and (t.kind == "mail" or t.kind == "gold") and not (t.to and not ns.CanMail(t.to, me)) then   -- (ns.CanMail)
			local L = byTo[t.to or ""]
			if not L then L = { to = t.to, value = 0 }; byTo[t.to or ""] = L; letters[#letters + 1] = L end
			L[#L + 1] = t
			L.value = L.value + (t.kind == "gold" and SMALL or t.value or 0)   -- (gold is never small stuff)
		end
	end
	for _, L in ipairs(letters) do
		local t = L[1]
		local title, sub, key = t.title, t.sub, "alt:" .. t.kind .. ":" .. tostring(t.item or 0) .. ":" .. (t.to or "")
		if #L > 1 then
			local what, ids = {}, {}
			for _, x in ipairs(L) do
				what[#what + 1] = x.kind == "gold" and ns.UI.PlainShort(x.value or 0) or string.format("%s x%d", ns.UI.Plain(name(x.item)), x.qty or 1)
				ids[#ids + 1] = tostring(x.item or 0)
			end
			title, sub = string.format("Mail %d things to %s", #L, L.to or "?"), table.concat(what, ", ")
			key = "alt:letter:" .. (L.to or "") .. ":" .. table.concat(ids, ",")
		end
		step(string.format("%s%s|r %s(%s)|r", WHITE, title, GREY, sub or ""),
			{ key = key, title = title, sub = sub, item = t.item, small = L.value < SMALL, worth = L.value,
				icon = t.kind == "gold" and "Interface\\Icons\\INV_Misc_Coin_01" or nil })
	end
	if a and a.options then
		-- then: quest (the goal needs the level anyway), gathering as you go
		local goalLevel = (a.goal and a.goal.goalLevel) or 40
		local owner = not (a.goal and a.goal.owner) or a.goal.owner == me
		-- (past the goal's level it's on to 60, and nothing to quest for there. 2026-12-22, the product review: "Quest toward
		-- level 40" at 40 and at 60, or no step at all once the companion had run)
		local lvl = UnitLevel and UnitLevel("player") or a.goal and a.goal.level or 1
		local questing, toward = owner and lvl < 60, lvl < (tonumber(goalLevel) or 0) and goalLevel or 60
		-- (another character's goal or not: an alt read "Best now: Swamp of Sorrows" with its guide sending it elsewhere, 2026-12-23)
		local guided = lvl < 60 and me == ns.PlayerName() and ns.TodayOnGuide and ns.TodayOnGuide()
		local mines = false
		for _, o in ipairs(a.options) do
			if o.key == "mine" then mines = true end
		end
		local gather, gathered = {}, {}   -- (gathered: the items they give)
		local g = d.plan.gathering and d.plan.gathering[me]
		for _, prof in ipairs({ "Skinning", "Herbalism", "Fishing" }) do
			local items, prices, ids, byName = {}, {}, {}, {}
			for _, x in ipairs(g and g[prof] and g[prof].items or {}) do
				if x.can then ids[#ids + 1] = x.item; items[#items + 1] = name(x.item); prices[items[#items]], byName[items[#items]] = x.price, x.item end
			end
			-- (what grows, or is caught, where you are)
			local on, bare = #items > 0, false
			if on and me == ns.PlayerName() and prof == "Herbalism" and ns.GrowsHere then
				local here = ns.GrowsHere("H", g[prof].rank or 0, function(n) return prices[n] end)
				if here then items, on = here, #here > 0 end
			elseif on and me == ns.PlayerName() and prof == "Fishing" and ns.FishHere then
				local here = ns.FishHere(g[prof].rank, ids)
				on, items = here ~= false, {}
				for _, i in ipairs(here or {}) do items[#items + 1] = name(i) end
				bare = #items == 0
			end
			if on then
				local verb = prof == "Skinning" and "skin what you kill" or prof == "Herbalism" and "pick herbs you pass"
					or "fish when you're by water"
				if not bare then for i = 1, math.min(2, #items) do gathered[#gathered + 1] = byName[items[i]] end end
				gather[#gather + 1] = verb .. (bare and "" or string.format(" (%s)", table.concat(items, ", ", 1, math.min(2, #items))))
			end
		end
		local mg = g and g.Mining
		if mines or mg then
			local can, soon = {}, nil
			for _, nd in ipairs(mg and mg.nodes or {}) do
				if nd.can then can[#can + 1] = nd
				elseif not soon and nd.skill and mg.rank and nd.skill - mg.rank <= 15 then soon = nd end
			end
			local function best(n) local b = 0; for _, it in ipairs(n.items or {}) do b = math.max(b, it.price or 0) end; return b end
			table.sort(can, function(x, y) return best(x) > best(y) end)
			local names = {}
			for i = 1, math.min(2, #can) do names[#names + 1] = can[i].name end
			local prices = {}
			for _, nd in ipairs(can) do prices[nd.name] = best(nd) end
			local here, next
			if #names > 0 and me == ns.PlayerName() and ns.GrowsHere then here, next = ns.GrowsHere("M", mg.rank or 0, function(n) return prices[n] end) end
			if here then names, soon = { here[1], here[2] }, next end
			if here and #here == 0 then   -- (no ore of yours in this zone: nothing to say)
			elseif #names > 0 then
				for _, nd in ipairs(can) do
					if nd.name == names[1] or nd.name == names[2] then
						for i, it in ipairs(nd.items or {}) do if i == 1 then gathered[#gathered + 1] = it.item end end
					end
				end
				-- where: the route's zone for the nodes you quest among (the route's farming zone), else your best measured
				-- zone (0.5 h+ of gathering there)
				local zone = ""
				for _, sgm in ipairs(a.goal and a.goal.route and a.goal.route.segments or {}) do
					if sgm.mode == "questing" and sgm.zone and not guided then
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
						sub = string.format("About %s an hour · %s · %s a kill · %d kills an hour", ns.UI.PlainShort(farm.gph), farm.zone or "?",
							ns.UI.PlainShort(farm.perKill), math.floor((farm.kph or 0) + 0.5)),
						icon = "Interface\\Icons\\Ability_Warrior_Cleave", action = "route" })
			end
		end
		-- the best mob farm near your level, when it beats your questing gold an hour (wowgold.mobfarm; Route tab has the rest)
		local bf = not (farm and farm.gph) and ns.BestFarm and ns.BestFarm(me)
		local qgph = 0
		for _, r in ipairs(a and a.goal and a.goal.rates or {}) do
			if (r.label or ""):find("^Quest") then qgph = r.gph or 0 end
		end
		-- (or the best gathering run, when it pays more than that: 2026-12-23, the advice review: a 59 with Mining sent to grind
		-- for ~6g an hour, Thorium at ~20g, and the hour plan under it said so)
		local run = not (farm and farm.gph) and not ns.IsBank(me) and me == ns.PlayerName() and ns.FarmFor and ns.FarmFor(lvl)
		-- (a mob you'd skin too: at the rate the hour plan and Mount money say. 2026-12-23, the advice review: one farm at
		-- 11g 86s, 14g 54s and ~15g an hour on one page)
		-- (and where one across the sea pays little more, the one on this side, as the hour plan has it: "Worth grinding:
		-- Hippogryph, Feralas" over "Farm Ridge Stalker in Badlands". 2026-12-23)
		local pick = run and run.kind == "mob" and bf and ns.MountFarm and ns.MountFarm(lvl, true)
		if run and run.kind == "mob" and (run.gph > (bf and bf.gph or 0) or (pick and pick.npc == run.npc and pick.npc ~= bf.npc)) then
			local same = bf and bf.npc == run.npc and bf or {}
			bf = { npc = run.npc, name = run.name, gph = run.gph, zone = ns.ZoneName(run.area), min = same.min, max = same.max,
				perKill = same.perKill, source = same.source, skin = run.skin }
		end
		if run and (run.kind == "mob" or run.gph < math.max(bf and bf.gph or 0, 1.5 * qgph, 10000)) then run = nil end
		if run then
			local verb, zone = run.kind == "M" and "mining" or "gathering", run.area and ns.ZoneName(run.area) or "?"
			step(string.format("%sWorth %s: %s|r %s(%s: ~%s/h, estimate%s)|r", WHITE, verb, run.name, GREY, zone, ns.MoneyShort(run.gph),
				qgph > 0 and string.format("; questing ~%s/h", ns.MoneyShort(qgph)) or ""),
				{ key = "run:" .. run.name, title = string.format("Worth %s: %s", verb, run.name),
					sub = string.format("About %s an hour · %s · at %d %s an hour (estimate)", ns.UI.PlainShort(run.gph), zone, run.nodes or 25,
						run.kind == "M" and "veins" or "plants"),
					icon = run.kind == "M" and "Interface\\Icons\\Trade_Mining" or "Interface\\Icons\\Trade_Herbalism" })
		elseif bf and bf.gph and qgph > 0 and bf.gph >= 1.5 * qgph and not ns.IsBank(me) then
			local lv = bf.min and "level " .. ((bf.max and bf.max ~= bf.min) and (bf.min .. "-" .. bf.max) or tostring(bf.min))
			local kill = bf.skin and "kill and skin them" or bf.perKill and ns.UI.PlainShort(bf.perKill) .. " a kill"
			step(string.format("%sWorth grinding: %s|r %s(%s%s: ~%s/h at ~%d kills/h%s, %s; questing ~%s/h)|r", WHITE, bf.name,
				GREY, bf.zone or "?", lv and ", " .. lv or "", ns.MoneyShort(bf.gph), (mf and mf.pace) or 30, kill and ", " .. kill or "",
				bf.source or "estimate", ns.MoneyShort(qgph)),
				{ key = "grind:" .. bf.npc, title = "Worth grinding: " .. bf.name,
					-- (an hour's, in words: as the step's gain it read as what one go brings)
					sub = string.format("About %s an hour · %s%s%s (%s)", ns.UI.PlainShort(bf.gph), bf.zone or "?", lv and " · " .. lv or "",
						kill and " · " .. kill or "", bf.source or "estimate"),
					icon = "Interface\\Icons\\Ability_Warrior_Cleave", action = "route" })
		end
		-- the quests here that pay the most gold for their XP (Quests tab; 2026-11-15 "gold-ranked quests")
		local bq, brate = {}, nil
		if questing and not guided and not ns.IsBank(me) and ns.BestQuestsHere then   -- (the guide on: its quests)
			 bq, brate = ns.BestQuestsHere(me, 3) end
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
		if (questing or #gather > 0 or (not owner and lvl < 60)) and (questing or lvl < 60 or not run) and not ns.IsBank(me) then
			local verb = questing and ("quest toward level " .. toward) or ((owner or lvl >= 60) and "gather" or "level up")
			if n == 0 then verb = verb:sub(1, 1):upper() .. verb:sub(2) end
			local detail = table.concat(gather, "; ")
			local raw = #gather > 0 and ns.GatheredWords(me, gathered) or ""
			step(string.format("%s%s%s%s.", n > 0 and "Then " or "", verb,
				(questing and #gather > 0) and ", and " or (#gather > 0 and ": " or ""), detail) ..
				raw,
				{ key = "quest", title = verb:sub(1, 1):upper() .. verb:sub(2),
					sub = (function()
						-- (the guide on: its step, not another zone. 2026-12-22, the advice review: "Best now: Stranglethorn
						-- Vale" here while the guide sent you to the Barrens)
						-- (its first pass still on its way: not waited for here, 2026-12-23)
						local warming = guided and ns.GuideWarming and ns.GuideWarming()
						local g1 = guided and not warming and ns.GuideSteps(1)[1]
						if g1 or warming then
							return (g1 and ("Follow the guide: " .. ns.UI.Plain(g1.title or "") .. ". ") or "Follow the guide. ") ..
								(#gather > 0 and ((detail:sub(1, 1):upper() .. detail:sub(2)) .. "." .. raw) or "")
						end
						local nx = lvl < 60 and ns.NextQuestSection and ns.NextQuestSection(me)
						local where = nx and string.format("Best now: %s %d-%d (%s, %s a level). ", nx.name, nx.lo, nx.hi, ns.SourceLabel(nx.source),
							ns.UI.PlainShort(nx.perLevel)) or ""
						return (where .. (#gather > 0 and ((detail:sub(1, 1):upper() .. detail:sub(2)) .. "." .. raw) or "")):gsub("%s+$", "")
					end)(),
					action = guided and "guide" or questing and "route" or nil,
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
		local text = string.format("%sSmall stuff|r %s%s|r %s", WHITE, GREEN, total > 0 and ("+" .. ns.MoneyShort(total) .. " in all:") or "", table.concat(texts, "; "))
		out[smallSlot.out] = string.format("%s%d.|r %s", GOLD, smallSlot.n, text)
		local st = model.steps[smallSlot.step]
		st.text = text
		st.meta = { title = "Small stuff", sub = table.concat(titles, " · "), gain = total > 0 and total or nil, action = action,
			icon = "Interface\\Icons\\INV_Misc_Bag_10", key = keys }   -- right-click skips every step in it
		if smallSlot.n == 1 then ns.headline = text end
	end
	ns.BestSteps(model)
	if model.steps[1] then ns.headline = model.steps[1].text end
	if n == 0 then add(GREY .. "Nothing to do right now: go quest and gather.|r") end
	add("")
	if d.generated then
		local hours = math.max(0, (time() - d.generated) / 3600)
		add(string.format("%sPrices from %s (%s ago); /reload for newer. Details: why, and everything else.|r", GREY,
			date(hours < 24 and "%H:%M" or "%b %d", d.generated), ageWords(hours)))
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
	elseif action == "writs" then
		ns.SetWritBuy(not ns.WritBuyOn())
		if ns.RefreshDetails then ns.RefreshDetails() end
	elseif action:find("^train:") then   -- (the arrow to the trainer: Professions.lua)
		local prof = action:match("^train:(.+)$")
		local live = ns.LiveProfessions()[prof]
		local tl = live and ns.ProfessionTrainerLine({ name = prof, rank = live.rank, max = live.max })
		if tl and tl.onClick then tl.onClick() end
	elseif action == "smithing" then
		ns.PlanTab("smithing")
	elseif action == "vendorflips" then
		ns.PlanTab("flips")
	elseif action == "route" then
		ns.PlanTab("route")
	elseif action == "guide" then
		if ns.ShowDetails then ns.ShowDetails("guide") end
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
	if action == "writs" then
		return ns.WritBuyOn() and "Click: take them off the AH panel's Buy tab. Details > Gold has who takes each."
			or "Click: put them on the AH panel's Buy tab. Details > Gold has who takes each."
	end
	if action and action:find("^train:") then return "Click: the arrow to the trainer." end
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
		local h = (loadedAt - gen) / 3600
		add("companion", string.format("%sData was %s old when it loaded: the Goldfang companion hasn't updated it. Is it " ..
			"running? (its tray menu: Run now)|r", RED_, h < 48 and string.format("%.0f h", h) or ageWords(h)))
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
	for i, st in ipairs(model.steps) do
		local m = st.meta or {}
		local title, sub = m.title, m.sub
		if not title then title, sub = splitStep(st.text) end
		if model.more and i == #model.steps - model.more + 1 then
			local names = {}
			for k = i, #model.steps do
				local x = model.steps[k]
				names[#names + 1] = ns.UI.Plain(x.meta and x.meta.title or (splitStep(x.text)))
			end
			local row, open = foldRow("todayMoreOpen", string.format("More (%d)", model.more), table.concat(names, " · "))
			items[#items + 1] = row
			if not open then break end
		end
		local tip = ns.UI.Plain(st.text)
		for _, line in ipairs(st.notes) do tip = tip .. "\n" .. strtrim(ns.UI.Plain(line)) end
		if m.extra then tip = tip .. "\n" .. m.extra end
		-- (what a step says to do is there to read, all of it, not under the mouse: 2026-12-24, the play review)
		items[#items + 1] = { num = st.n, title = title, sub = sub, wrap = true, item = m.item, icon = m.icon or (not m.item and "Interface\\Icons\\INV_Misc_Note_01") or nil,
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
	if ns.otherHouse then
		items[#items + 1] = { text = string.format("These prices are from the %s auction house. This character uses another one, "
			.. "so take them as a guide: Goldfang lists no flips here.", ns.otherHouse) }
	end
	if model.generated then
		local hours = math.max(0, (time() - model.generated) / 3600)
		items[#items + 1] = { text = string.format("Prices from %s (%s ago). " .. (ns.PlanOld() and "Start the companion for newer ones" or "/reload loads newer ones")
			.. "; hover a step for the why.",
			date(hours < 24 and "%H:%M" or "%b %d", model.generated), ageWords(hours)) }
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
		onClick = function()
			local quest = (g.st.q or 0) > 0   -- (0: a flight path, a trainer)
			ns.questPick = quest and g.st.q or nil
			if ns.ShowDetails then ns.ShowDetails(quest and "quests" or "guide") end end,
		onRightClick = function() if ns.GuideSkip then ns.GuideSkip() end; re() end } }
	local q = ns.NextQuestion and ns.NextQuestion()   -- (Tracker.lua: the guide's questions, the box asks the same)
	if q then
		rows[#rows + 1] = { title = q.title, sub = q.sub, wrap = true, icon = "Interface\\GossipFrame\\AvailableQuestIcon", pill = "asks", pillStyle = "warn" }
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
	-- (its first pass still on its way: it's on, not asked for its steps, which worked the whole route out in the login's
	-- frame. 2026-12-23)
	if ns.GuideOn ~= nil and ns.GuideOn() and ns.GuideWarming and ns.GuideWarming() then return true end
	return ns.GuideOn ~= nil and ns.GuideOn() and ns.GuideSteps ~= nil and #ns.GuideSteps(1) > 0
end
ns.TodayOnGuide = onGuide   -- (tests)

-- the goal card's lines: the route (or what this character does for the goal) on the right and under it, then this
-- session, the AH, the crowd and grinding. right, route, extra lines
local function cardLines(me, g)
	local other = g.owner and g.owner ~= me
	local right, route
	local legs = {}
	for i, sgm in ipairs(ns.RouteMeasured(g) and g.route.segments or {}) do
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

-- the level to count from: yours now, not when the companion ran; another character's goal, theirs then
local function goalAt(g, other) return not other and UnitLevel and UnitLevel("player") or g.level or 0 end

-- what to do with what you gather on the way, items = { id, ... }: kept while a climb of yours still wants more of it than
-- you hold, else sold raw. 2026-12-24, the play review: "Mine every Tin Vein and Copper Vein you pass. Sell it raw." beside
-- "Kept for your professions: Tin Ore x28, Copper Ore x30", and a climb that buys Tin Ore
function ns.GatheredWords(me, items)
	local kept, seen, all, p = {}, {}, true, nil
	for _, i in ipairs(items or {}) do
		if not seen[i] then
			seen[i] = true
			local by = me == ns.PlayerName() and ns.CraftWantsMore and ns.CraftWantsMore(me, i)
			if by then
				kept[#kept + 1], p = ns.ItemName(i) or nil, p or by
			else
				all = false
			end
		end
	end
	if not p or #kept == 0 then return " Sell it raw." end
	if all then return " Keep it for " .. p .. "." end
	return string.format(" Keep the %s for %s and sell the rest raw.", table.concat(kept, " and "), p)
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
	elseif g.projected or not n.measured then
		pill, style = "on track", "good"
	end
	local right, route, extra = cardLines(me, g)
	local items = ns.GoalItemsWords and ns.GoalItemsWords(n)
	local tip = { string.format("%s%s (%d%%) · level %d of %d", goalWords(n), items and (" " .. items) or "",
		math.floor(n.pct * 100 + 0.5), goalAt(g, other), g.goalLevel or 0) }
	-- (a Paladin's or Warlock's mount goal: the class quest gives the mount, so the target is the training on the way, or
	-- at 60 the class mount quest's own costs; wowgold.advisor.class_goal, 2026-12-08)
	if g.classQuest then
		local n = g.classQuestUnpriced or 0
		tip[#tip + 1] = (g.goalLevel or 0) >= 60 and (string.format("Your class quests give the riding and the %s: this is the chain's gold and materials", g.classQuest)
				.. (n > 0 and string.format(" (%d material%s not priced yet)", n, n == 1 and "" or "s") or "") .. ".")
			or string.format("Your class quest gives the %s free: this is the class training on the way.", g.classQuest)
	end
	if n.short > 0 then
		tip[#tip + 1] = string.format(n.measured and "At what you earn now you'd be %s short at level %d%s."
			or "After your route's quests you'd be about %s short at level %d%s.", ns.UI.PlainShort(n.short),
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
	local alts = P.altsItems and P.altsItems(me, true) or {}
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
		-- (one never logged in with Goldfang, and nothing for it: no row, "Level ? · nothing to do" 2026-12-23)
		local blank = n == 0 and (c.note or ""):find("^[Ll]evel %?")
		local first = {}
		for i = 1, math.min(2, n) do first[i] = c.todo[i] end
		local sub = (c.note and (c.note:gsub("^%l", string.upper)) or "") ..
			(n > 0 and string.format(" · %d thing%s to do: %s%s", n, n == 1 and "" or "s", table.concat(first, ", "), n > 2 and string.format(" and %d more", n - 2) or "")
				or " · nothing to do")
		if not blank then rows[#rows + 1] = { title = c.name, sub = sub, icon = "Interface\\Icons\\INV_Misc_GroupNeedMore", dim = n == 0,
			tip = n > 0 and table.concat(c.todo, "\n") or nil, click = "Click: Details > Characters",
			onClick = function() if ns.ShowDetails then ns.ShowDetails("characters") end end } end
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
	if g and ns.OwnMountFirst(g) then g = nil end   -- (its own mount: the tile below)
	local bar
	if g then
		local other = g.owner and g.owner ~= me
		local n = goalNow(g, me)
		local pill
		if (ns.GoalReached and ns.GoalReached(me)) or n.pct >= 1 then pill = "Reached"
		elseif n.short > 0 then pill = ns.UI.PlainShort(n.short) .. " short" .. ns.ShortFrom(n)
		elseif g.projected or not n.measured then pill = "On track" end
		local row = goalRow(me)
		tiles[#tiles + 1] = { label = (g.name or "Goal") .. (other and (" (" .. g.owner .. ")") or ""),
			value = goalWords(n), tip = row and row.tip or nil,
			click = "Click: your goal's plan.", onClick = function() ns.PlanTab("plan") end }
		bar = { progress = n.pct, label = pill, right = (g.goalLevel and g.goalLevel > 0) and string.format(other and "%s: level %d of %d" or "%sLevel %d of %d",
				other and g.owner:match("^(%S+)") or "", goalAt(g, other), g.goalLevel) or nil,
			tip = row and row.tip or nil }
	else
		local m = ns.MountMoney and ns.MountMoney() and ns.MountProgress and ns.MountProgress()
		if m and (m.target or 0) > 0 then
			tiles[#tiles + 1] = { label = "Mount money", value = goalWords({ gold = m.gold or m.have or 0, target = m.target }),
				tip = (m.short or 0) > 0 and string.format("Short about %s%s.", ns.UI.PlainShort(m.short), ns.ShortFrom(m)) or "On track.",
				click = "Click: the Gold page.", onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end }
			bar = { progress = ((m.gold or m.have or 0) + (m.goods or 0)) / m.target,
				label = (m.short or 0) > 0 and (ns.UI.PlainShort(m.short) .. " short" .. ns.ShortFrom(m)) or "On track" }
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
				sub = #short > 0 and (table.concat(short, " · ") .. (#model.steps > 2 and string.format(" · and %d more", #model.steps - 2) or "")) or nil,
				icon = "Interface\\Icons\\INV_Misc_Coin_02", tip = table.concat(tip, "\n"), click = "Click: Details > Gold.",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end })
		end
	else
		one(reached)
		add(setup)
		add(ns.GuideTodayRows())
		add(todayItems(me))
	end
	one(ns.CooldownTodayRow and ns.CooldownTodayRow())   -- (Cooldowns.lua: one ready, on any character)
	add(ns.SalesTodayRows and ns.SalesTodayRows())   -- (Sales.lua: sales on the way, mail about to expire)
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
