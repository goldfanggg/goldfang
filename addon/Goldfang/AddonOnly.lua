-- Goldfang on its own (release plan section 6, 2026-11-15): what the summary and Details show with no data from the PC
-- companion (no Data.lua), and the first-run setup every new player sees once. What works without the companion:
-- the quest database, tracker and map pins, mail, accounting, the AH panel and its price scan, vendor panel, and
-- price tooltips from your own scans. What doesn't (it needs the companion's hourly data): the plan, route, crafting,
-- market, flips, the week's review.
local _, ns = ...

local GREY, WHITE = "|cff8d8b85", "|cffffffff"
local NEEDS = {
	route = "your leveling route and gold per hour by activity",
	crafting = "what to craft and what it takes to level your professions",
	market = "what's rising and falling, raid prep, and what to sell",
	flips = "flips and vendor flips found in the hourly AH data",
	characters = "each character's errands (mail mats, train, send gold)",
	review = "the week in review, the advice scorecard and your stats",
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
				". Click: use it. Right-click: pick your own in " .. ns.SettingPath("goal")),
		icon = "Interface\\Icons\\INV_Misc_Map_01", pill = goal and "set" or "to do", pillStyle = goal and "good" or "warn",
		onClick = function()
			if goal then ns.ShowSettings("goal") else ns.SetGoal({ name = sg.name, gold = sg.gold, level = sg.level }) end
		end,
		onRightClick = function() ns.ShowSettings("goal") end }
	local bank = ns.IsBank and ns.IsBank(me)
	items[#items + 1] = { title = bank and (me .. " is a bank character") or ("Is " .. me .. " a bank character?"),
		sub = bank and "No leveling or questing steps for it. Click to undo" or "Click if it only holds and sells (no leveling, questing or training steps)",
		icon = "Interface\\Icons\\INV_Misc_Bag_10", pill = bank and "bank" or nil,
		onClick = function() ns.SetBank(me, not bank) end }
	items[#items + 1] = { title = "Panels at the auction house, mailbox and vendors",
		sub = "On: one click per action, never automatic. Turn any off in " .. ns.SettingPath("money"),
		icon = "Interface\\Icons\\INV_Letter_15", onClick = function() ns.ShowSettings("money") end }
	items[#items + 1] = { title = "Done", sub = "Hide this setup", icon = "Interface\\RaidFrame\\ReadyCheck-Ready", pill = "done", pillStyle = "good",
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
	items[#items + 1] = { header = "Goldfang on its own", note = "no data from the PC companion" }
	local here = {}
	if ns.AvailableQuests then here = ns.AvailableQuests(UnitLevel("player") or 1, ns.CurrentZone and ns.CurrentZone() or "") end
	items[#items + 1] = { title = string.format("%d quests you can pick up here", #here),
		sub = #here > 0 and "Most gold per XP first, with givers and where to go. Click: Quests" or "Click: every quest around your level",
		icon = "Interface\\GossipFrame\\AvailableQuestIcon", onClick = function() ns.PlanTab("quests") end }
	local n, age = liveCount(), scanAge()
	items[#items + 1] = { title = n > 0 and string.format("Prices for %d items from your AH visits", n) or "No AH prices yet",
		sub = (age and age > 86400 * 2) and "Your last scan is over 2 days old: open the AH and click Scan prices"
			or (n > 0 and "In tooltips and the AH panel's post prices" or "Open the auction house and click Scan prices (Goldfang AH panel)"),
		icon = "Interface\\Icons\\INV_Misc_Coin_02", pill = n == 0 and "to do" or nil, pillStyle = "warn" }
	items[#items + 1] = { title = "Mail, accounting, vendor and AH panels",
		sub = "Take all gold at the mailbox, what you bought and sold, junk to vendors, posting at today's prices",
		icon = "Interface\\Icons\\INV_Letter_15" }
	items[#items + 1] = ns.CompanionRow()
	items[#items + 1] = { text = GREY .. "Goldfang works without the companion. With it, you also get the plan for your goal, your route's " ..
		"gold per hour, crafting, market moves, flips and the week's review.|r" }
	return items
end

-- Plan without the companion: the best quests here and around your level
function ns.AddonOnlyPlan(me)
	local items = { { header = "Questing here", note = "from Goldfang's quest database" } }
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
	if #here == 0 then items[#items + 1] = { text = GREY .. "Nothing to pick up in this zone at your level: see Quests for elsewhere.|r" } end
	items[#items + 1] = { text = GREY .. "The plan for your goal and your route's gold per hour come from the Goldfang companion.|r" }
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- a Details section that needs the companion: what it would show, in one line
function ns.NeedsCompanion(key)
	return { { header = "Needs the Goldfang companion" },
		{ text = string.format("%sThis section shows %s, from the companion's hourly AH data and your history. Everything " ..
			"else in Goldfang works without it.|r", GREY, NEEDS[key] or "the plan") },
		ns.CompanionRow() }
end
