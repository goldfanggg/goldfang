-- Goldfang on its own (release plan section 6, 2026-11-15): what the summary and Details show with no data from the PC
-- companion (no Data.lua), and the first-run setup every new player sees once. What works without the companion:
-- the quest database, tracker and map pins, mail, accounting, the AH panel and its price scan, vendor panel, and
-- price tooltips from your own scans. What doesn't (it needs the companion's hourly data): the plan, route,
-- market, flips, the week's review.
local _, ns = ...

local GREY = "|cff8d8b85"

function ns.HasCompanion() return ns.data ~= nil and ns.data.plan ~= nil end

-- where to get the companion, by clicking (2026-12-12: 76 CurseForge downloads and no new companion in a week; the
-- addon named the companion in a dozen places and said where to get it in none a player could click). One row for
-- the screens a player without it sees; its click opens the link to copy, since the game can't open a browser.
local COMPANION_URL = "https://goldfang.gg/download.html#companion"   -- (its own card on the page, 2026-12-15)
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
		"The Goldfang companion is a Windows app. After each play session it brings in your own auction house's prices, with no " ..
		"account or keys needed. From them it keeps your crafting plans up to date without a scan and finds flips listed " ..
		"under what they sell for and price errors to snipe, and from your own play it builds a plan for your goal and a " ..
		"weekly review. Without it, Goldfang uses the region's prices your version came with. Press Ctrl+C to copy the " ..
		"link, then open it in your web browser.", COMPANION_URL,
		{ label = "Don't show this again", onClick = function() ns.SetCompanionPrompt(false) end })
end
function ns.CompanionRow()
	if not ns.CompanionPromptOn() then
		return { text = GREY .. "Some pages need the Goldfang companion. Details > Settings > Help can show where to get it again.|r" }
	end
	return { title = "Get the Goldfang companion",
		sub = "A Windows app that brings in your auction house's prices after each play session, and from them what to flip " ..
			"for a profit and a plan for your goal. Click for the link.",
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
-- the shipped prices' age in words, for other files (AH.lua's Snipe line)
function ns.PricesAgeWords() return ns.pricesAt and daysAgo(ns.pricesAt) or nil end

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
	-- (past a week old, said plainly with what to do: they're only replaced when Goldfang updates. 2026-12-15, the
	-- addon-only review: nothing changed at 7, 30 or 90 days)
	if ns.pricesSource == "snapshot" and ns.pricesAt and time() - ns.pricesAt > 7 * 86400 then
		local d = math.floor((time() - ns.pricesAt) / 86400)
		return { title = string.format("Your region's auction prices are %d days old", d),
			sub = "They came with your version of Goldfang. Update Goldfang in the CurseForge app for new ones, or click Scan " ..
				"prices in Goldfang's panel at an auction house for your own realm's." ..
				(d > 30 and " Until then, the Gold page's figures are rough." or ""),
			icon = "Interface\\Icons\\INV_Misc_Coin_02", pill = "old", pillStyle = "warn" }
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

local function rideWords(level) return "Your class quest gives the mount at " .. level .. ": you only need gold for class training" end

-- the first-run setup (once; Settings has everything later): a goal, whether this is a bank character, the panels
function ns.SetupItems(me)
	if not ns.db or ns.db.settings.setupDone then return {} end
	local s = ns.db.settings
	local items = { { header = "Set up Goldfang", note = "once: change any of it later in Details > Settings" } }
	local goal = ns.GoalName(me)
	-- 2026-11-22 (the owner: "pick with suggestion"): with no goal, the companion's default is offered; one click takes
	-- it, right-click picks your own in Settings (Settings showed the default while this said only "Pick a goal")
	local sg = ns.DefaultGoal and ns.DefaultGoal() or ns.DEFAULT_GOAL
	items[#items + 1] = { title = goal and ("Your goal: " .. goal) or ("Pick a goal: " .. sg.name .. " suggested"),
		sub = goal and ("Click to change it in " .. ns.SettingPath("goal"))
			or ((sg.gold == 0 and rideWords(sg.level) or (ns.UI.PlainShort(sg.gold) .. " by level " .. sg.level)) ..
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
