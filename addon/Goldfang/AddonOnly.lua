-- Goldfang on its own (release plan section 6, 2026-11-15): what the summary and Details show with no data from the PC
-- companion (no Data.lua), and the first-run setup every new player sees once. What works without the companion:
-- the quest database, tracker and map pins, mail, accounting, the AH panel and its price scan, vendor panel, and
-- price tooltips from your own scans. What doesn't (it needs the companion's hourly data): the plan, route, crafting,
-- market, flips, the week's review.
local _, ns = ...

local GREY, WHITE = "|cff8d8b85", "|cffffffff"
-- what each page that needs the companion would show, to end "This page shows ..." (2026-12-13, the addon-only review:
-- "flips and vendor flips found in the hourly AH data, from the companion's hourly AH data", and Where gold pays said
-- it showed "your leveling route", which the guide has without the companion)
local NEEDS = {
	route = "what each way of playing pays you an hour, timed from your own play",
	crafting = "what to craft for a profit, and what each step of leveling your professions costs",
	market = "what's rising and falling on your auction house, what to stock up on before raids, and what to sell",
	flips = "items listed under what they usually sell for, to buy and post again, and vendor items that sell for more " ..
		"on the auction house",
	characters = "each character's errands: materials to mail to another character, training that's due and gold to send",
	review = "your week in review, how Goldfang's advice worked out, and your gold over time",
	plan = "the plan for your goal",
}

function ns.HasCompanion() return ns.data ~= nil and ns.data.plan ~= nil end

-- where to get the companion, by clicking (2026-12-12: 76 CurseForge downloads and no new companion in a week; the
-- addon named the companion in a dozen places and said where to get it in none a player could click). One row for
-- the screens a player without it sees; its click opens the link to copy, since the game can't open a browser.
local COMPANION_URL = "https://goldfang.gg/download.html"
-- (a player who doesn't want it hides the row: the link window's "Don't show this again", on all their characters;
-- Details > Settings > Help brings it back. 2026-12-12, the owner: "is there a way to remove the row for someone that
-- doesn't want it?")
function ns.CompanionPromptOn() return not (ns.db and ns.db.settings.companionPrompt == false) end
function ns.SetCompanionPrompt(on)
	if on then ns.db.settings.companionPrompt = nil else ns.db.settings.companionPrompt = false end
	if ns.RefreshPlan then ns.RefreshPlan() end
	if ns.RefreshDetails then ns.RefreshDetails() end
end
function ns.CompanionLink()
	if not ns.CopyWindow then return end
	ns.CopyWindow("The Goldfang companion",
		"The Goldfang companion is a small Windows app. Every hour it brings in your auction house's prices, with no " ..
		"account or keys needed, and from your own play it builds a plan for your goal, your gold per hour by activity, " ..
		"flips and a weekly review. It keeps Goldfang up to date too. Press Ctrl+C to copy the link, then open it in " ..
		"your web browser.", COMPANION_URL,
		{ label = "Don't show this again", onClick = function() ns.SetCompanionPrompt(false) end })
end
function ns.CompanionRow()
	if not ns.CompanionPromptOn() then
		return { text = GREY .. "Some pages need the Goldfang companion. Details > Settings > Help can show where to get it again.|r" }
	end
	return { title = "Get the Goldfang companion",
		sub = "A small Windows app that adds your auction house's prices every hour, a plan for your goal and a weekly " ..
			"review. Click for the link.",
		icon = "Interface\\Icons\\INV_Misc_Note_01", pill = "optional", onClick = ns.CompanionLink }
end

local function scanAge()
	local l = ns.LastScan and ns.LastScan()   -- (your ruleset's auction house: 2026-11-27)
	return l and l.t and (time() - l.t) or nil
end
local function liveCount()
	local n = 0
	for _ in pairs(ns.LiveTable and ns.LiveTable() or {}) do n = n + 1 end
	return n
end
-- "today", "yesterday", "5 days ago"
local function daysAgo(t)
	local d = math.max(0, math.floor((time() - (t or time())) / 86400))
	return d == 0 and "today" or d == 1 and "yesterday" or (d .. " days ago")
end

-- the auction prices Goldfang has without the companion, as a Today row: your own scans, else the region's prices this
-- version came with (Core.lua's ns.UseShippedPrices), else none yet. (2026-12-13, the addon-only review: a fresh
-- install said "No AH prices yet" while its tooltips showed the region's prices)
function ns.AddonOnlyPricesRow()
	local n, age = liveCount(), scanAge()
	if n > 0 then
		return { title = string.format("Prices for %d items from your own auction house scans", n),
			sub = (age and age > 86400 * 2) and "Your last scan is over 2 days old. Open the auction house and click Scan " ..
				"prices in Goldfang's panel to bring them up to date." or "They're in your item tooltips and the AH panel's post prices.",
			icon = "Interface\\Icons\\INV_Misc_Coin_02" }
	end
	if ns.pricesSource == "snapshot" then
		return { title = "Your region's auction prices came with Goldfang",
			sub = string.format("They're from %s, and they're in your item tooltips, your bags' worth and the Gold page. At an " ..
				"auction house, click Scan prices in Goldfang's panel for your own realm's prices.", daysAgo(ns.pricesAt)),
			icon = "Interface\\Icons\\INV_Misc_Coin_02" }
	end
	return { title = "No auction prices yet", sub = "At an auction house, click Scan prices in Goldfang's panel. Your realm's " ..
		"prices then show in item tooltips and the AH panel.", icon = "Interface\\Icons\\INV_Misc_Coin_02", pill = "to do",
		pillStyle = "warn" }
end

-- The goal's name: picked in Settings, else the one the companion's plan works toward (its config), else nil.
-- (2026-11-16 in game: the setup said "Pick a goal: to do" under a plan for "Mount at 40", set in the companion.)
function ns.GoalName(me)
	local g = ns.MyGoal and ns.MyGoal()   -- (2026-11-27: your ruleset's, Settings.lua)
	if g and g.name then return g.name end
	local a = ns.P and ns.P.adviceFor and ns.P.adviceFor(me)
	return a and a.goal and a.goal.name or nil
end

-- the first-run setup (once; Settings has everything later): a goal, whether this is a bank character, the panels
function ns.SetupItems(me)
	if not ns.db or ns.db.settings.setupDone then return {} end
	local s = ns.db.settings
	local items = { { header = "Set up Goldfang", note = "once: change any of it later in Details > Settings" } }
	local goal = ns.GoalName(me)
	-- 2026-11-22 (the owner: "pick with suggestion"): with no goal, the companion's default is offered; one click takes
	-- it, right-click picks your own in Settings (Settings showed the default while this said only "Pick a goal")
	local sg = ns.DEFAULT_GOAL
	items[#items + 1] = { title = goal and ("Your goal: " .. goal) or ("Pick a goal: " .. sg.name .. " suggested"),
		sub = goal and ("Click to change it in " .. ns.SettingPath("goal"))
			or (((ns.ClassQuestRides and ns.ClassQuestRides(sg.level)) and ("Your class quest gives the mount at " .. sg.level ..
				": you only need gold for class training") or (ns.UI.PlainShort(sg.gold) .. " by level " .. sg.level)) ..
				". Click to use it, or right-click to pick your own in " .. ns.SettingPath("goal") .. "."),
		icon = "Interface\\Icons\\INV_Misc_Map_01", pill = goal and "set" or "to do", pillStyle = goal and "good" or "warn",
		onClick = function()
			if goal then ns.ShowSettings("goal") else ns.SetGoal({ name = sg.name, gold = sg.gold, level = sg.level }) end
		end,
		onRightClick = function() ns.ShowSettings("goal") end }
	local bank = ns.IsBank and ns.IsBank(me)
	items[#items + 1] = { title = bank and (me .. " is a bank character") or ("Is " .. me .. " a bank character?"),
		-- (whole sentences, 2026-12-13, the addon-only review: the setup is the first thing a new player reads)
		sub = bank and "It gets no leveling, questing or training steps. Click to undo." or "Click if this character only " ..
			"holds and sells things. A bank character gets no leveling, questing or training steps.",
		icon = "Interface\\Icons\\INV_Misc_Bag_10", pill = bank and "bank" or nil,
		onClick = function() ns.SetBank(me, not bank) end }
	items[#items + 1] = { title = "Panels at the auction house, mailbox and vendors",
		sub = "They're on, and each click on them does one thing: nothing happens on its own. Click to turn any of them " ..
			"off in " .. ns.SettingPath("money") .. ".",
		icon = "Interface\\Icons\\INV_Letter_15", onClick = function() ns.ShowSettings("money") end }
	items[#items + 1] = { title = "Done", sub = "Click to hide this setup. All of it is in Details > Settings later.",
		icon = "Interface\\RaidFrame\\ReadyCheck-Ready", pill = "done", pillStyle = "good",
		onClick = function()
			s.setupDone = true
			if ns.RefreshPlan then ns.RefreshPlan() end
		end }
	return items
end

-- Today without the companion: setup, what works here, and what the companion adds
-- 2026-11-22: with the levelling guide's rows and Goldfang's own errors, as Today with the companion (it had neither)
function ns.AddonOnlyToday(me)
	local items = {}
	for _, d in ipairs(ns.SetupItems(me)) do items[#items + 1] = d end
	for _, d in ipairs(ns.GuideTodayRows and ns.GuideTodayRows() or {}) do items[#items + 1] = d end
	-- (2026-11-25: Goldfang's own problems one line, Today.lua's ns.HealthItems)
	for _, d in ipairs(ns.HealthItems and ns.HealthItems(true, true) or {}) do items[#items + 1] = d end
	items[#items + 1] = { header = "Goldfang on its own", note = "what works without the companion" }
	local here = {}
	if ns.AvailableQuests then here = ns.AvailableQuests(UnitLevel("player") or 1, ns.CurrentZone and ns.CurrentZone() or "") end
	items[#items + 1] = { title = string.format("%d %s you can pick up here", #here, #here == 1 and "quest" or "quests"),
		sub = #here > 0 and "Click to see them in Quest search, the best gold for your XP first, with who gives each and where."
			or "Click to see every quest around your level in Quest search.",
		icon = "Interface\\GossipFrame\\AvailableQuestIcon", onClick = function() ns.PlanTab("quests") end }
	items[#items + 1] = ns.AddonOnlyPricesRow()
	-- (2026-12-13: it named an "accounting" panel there isn't, and clicked nowhere. Not while the setup above has its
	-- own panels row: one row of each on the page)
	if ns.db and ns.db.settings.setupDone then
		items[#items + 1] = { title = "Panels at the mailbox, vendors and auction house",
			sub = "Take all collects your mail's gold, your junk sells to a vendor in one click, and you post at today's " ..
				"prices. Each click does one thing. Click to turn any of them off.",
			icon = "Interface\\Icons\\INV_Letter_15", onClick = function() ns.ShowSettings("money") end }
	end
	items[#items + 1] = ns.CompanionRow()
	items[#items + 1] = { text = GREY .. "Goldfang works without the companion. With it, you also get the plan for your goal, your route's " ..
		"gold per hour, crafting, market moves, flips and the week's review.|r" }
	return items
end

-- your goal as it stands without the companion (2026-12-13, the addon-only review: Plan said only that the plan for
-- your goal comes from the companion): this character's gold of it, the gold the route's quests pay on the way to its
-- level (Goldfang Guide's), and what's short. Another character's goal: whose it is (its gold isn't known here)
function ns.AddonOnlyGoalRows(items, me)
	local g = ns.GoalSetting and ns.GoalSetting()
	if not (g and g.name and (g.gold or 0) > 0) then return end
	-- (to the nearest gold from 1g, as the Gold page's mount money says it: "52g", not "51g 88s")
	local function plain(c) return c >= 10000 and (math.floor(c / 10000 + 0.5) .. "g") or ns.UI.PlainShort(c) end
	local suggested = not (ns.MyGoal and ns.MyGoal() and ns.MyGoal().name)
	items[#items + 1] = { header = "Your goal", note = g.name .. (suggested and " (suggested)" or "") }
	if g.character and g.character ~= me then
		items[#items + 1] = { title = string.format("%s for %s", plain(g.gold), g.character),
			sub = string.format("Log in on %s to see how far along it is. Click to change the goal.", g.character),
			icon = "Interface\\Icons\\INV_Misc_Map_01", onClick = function() ns.ShowSettings("goal") end }
		return
	end
	local have = GetMoney and GetMoney() or 0
	local level = UnitLevel and UnitLevel("player") or 1
	local toCome = (g.level and level < g.level and ns.GuideGoldToCome) and ns.GuideGoldToCome(g.level) or 0
	local short = math.max(0, g.gold - have - toCome)
	local sub
	if have >= g.gold then
		sub = "You have the gold for it."
	elseif toCome > 0 then
		sub = string.format("The quests on your route pay about %s more on the way%s. ", plain(toCome),
			g.level and (" to level " .. g.level) or "") .. (short > 0 and string.format("That leaves about %s to make: " ..
			"the Gold page has ways to make it.", plain(short)) or "That's enough to reach it.")
	else
		sub = string.format("About %s to go: the Gold page has ways to make it.", plain(g.gold - have))
	end
	items[#items + 1] = { title = string.format("%s of %s%s", plain(have), plain(g.gold), g.level and (" by level " .. g.level) or ""),
		sub = sub .. " Click to open the Gold page, or right-click to change the goal.", icon = "Interface\\Icons\\INV_Misc_Coin_01",
		pill = have >= g.gold and "done" or short > 0 and "short" or "on track", pillStyle = short > 0 and "warn" or "good",
		onClick = function() ns.ShowDetails("gold") end, onRightClick = function() ns.ShowSettings("goal") end }
end

-- Plan without the companion: your goal, and the best quests here and around your level
function ns.AddonOnlyPlan(me)
	local items = {}
	ns.AddonOnlyGoalRows(items, me)
	items[#items + 1] = { header = "Questing here", note = "from Goldfang's quest database" }
	local level = UnitLevel("player") or 1
	local here = {}
	if ns.AvailableQuests then here = ns.AvailableQuests(level, ns.CurrentZone and ns.CurrentZone() or "") end
	for i, q in ipairs(here) do
		if i > 6 then break end
		items[#items + 1] = { title = string.format("[%d] %s", q.lvl or 0, q.name or "?"),
			sub = (q.gv or q.money) and string.format("%s all in", ns.UI.PlainShort(q.gv or q.money)) or nil,
			icon = "Interface\\GossipFrame\\AvailableQuestIcon",
			onClick = function() ns.questPick = q.id; ns.PlanTab("quests") end }
	end
	if #here == 0 then
		items[#items + 1] = { text = GREY .. "Nothing to pick up in this zone at your level. Quest search lists the quests " ..
			"for your level elsewhere.|r" }
	end
	items[#items + 1] = { text = GREY .. "With the Goldfang companion, Plan also has the steps to your goal, ranked by what " ..
		"pays you best, and your gold an hour from each way of playing.|r" }
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- a Details section that needs the companion: what it would show, in whole sentences
function ns.NeedsCompanion(key)
	return { { header = "Needs the Goldfang companion" },
		{ text = string.format("%sThis page shows %s. The Goldfang companion works it out every hour from your auction " ..
			"house's prices and your own play. Everything else in Goldfang works without it.|r", GREY, NEEDS[key] or "the plan") },
		ns.CompanionRow() }
end

-- Where gold pays without the companion: the gathering and farms that pay at your level (they need only the quest data
-- and the auction prices this version came with), then what the companion adds. (2026-12-13, the addon-only review: the
-- Gold page's "Gathering and farms" row opened this page, and it said only that it needs the companion)
function ns.AddonOnlyWhereGoldPays(me)
	local items = ns.GatherItems and ns.GatherItems() or {}
	if #items == 0 then return ns.NeedsCompanion("route") end
	table.insert(items, 1, { lead = true, text = GREY .. "What gathering and farming pay at your level, at your region's " ..
		"auction prices.|r" })
	items[#items + 1] = { header = "With the Goldfang companion" }
	items[#items + 1] = { text = string.format("%sThis page also shows %s.|r", GREY, NEEDS.route) }
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- Characters without the companion: where your characters are listed, then what the companion adds
function ns.AddonOnlyCharacters(me)
	local items = { { title = "Your characters", sub = "Details > Settings > Bank and alts lists every character Goldfang " ..
		"has seen on this account. Click to open it and mark a bank character.", icon = "Interface\\Icons\\INV_Misc_Bag_10",
		onClick = function() ns.ShowSettings("characters") end } }
	for _, d in ipairs(ns.NeedsCompanion("characters")) do items[#items + 1] = d end
	return items
end
