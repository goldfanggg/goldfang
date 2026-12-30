-- The Today tab and the Next box's model: the next steps (ns.SummaryText), trainers, and the row helpers
-- the other views share (gain, step clicks).
local _, ns = ...
local P = ns.P
local LEND_DAYS = 2   -- how long the ask stays on the other character's list
local num, GREY, have, name, adviceFor = P.num, P.GREY, P.have, P.name, P.adviceFor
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

-- The default view: a goal line, a few numbered steps with what each earns, and one line of why.
-- The best MOST_STEPS steps first, in the order they're done, the rest after them (model.more: how many; the Gold page
-- folds those under "More"). (2026-12-23, the owner: "sure" to "the best eight steps and fold the rest under More"; the
-- longest lists had 12.) A trip to the auction house and the bank is one round: buying a craft's mats and making it aren't
-- pulled apart. A step without a gain counts as WORTH minutes of your time, by its key's first word
-- (the quest: the guide's box says it too)
local MOST_STEPS = 8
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
	return ns.PlanSteps(me, money)   -- (PlanSteps.lua)
end
P.planSteps = { ownerGoal, ageWords }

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
