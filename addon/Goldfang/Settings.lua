-- Settings, in the Details window's sidebar by category: goal, levelling guide, quests and party, money and AH,
-- characters, display.
local _, ns = ...
local P = ns.P
local name = P.name
-- ---------------------------------------------------------------- Settings (2026-11-14: "we don't have a settings page")
-- Everything you can set, in one place: the goal (what the whole plan works toward), money, buying, characters, display.
-- The goal is worked out by the pipeline, so a change is saved here, read from the save file on its next run, and in
-- use after a /reload; the rest apply at once.

-- ask for a value: text in a box, fn(text) on OK / Enter. Goldfang's own small dialog, not Blizzard's StaticPopup:
-- 0.12.1-0.15.3 re-assigned Blizzard's popup dialog table (a global), which taints it, and pressing
-- Escape while casting then failed with "Goldfang tried to call the protected function SpellStopCasting()" (2026-11-15).
local promptBox
function ns.Prompt(text, default, fn)
	if not promptBox then
		local UI = ns.UI
		promptBox = CreateFrame("Frame", "GoldfangPromptFrame", UIParent, "BackdropTemplate")
		promptBox:SetSize(360, 96)
		promptBox:SetPoint("CENTER", UIParent, "CENTER", 0, 160)
		promptBox:SetFrameStrata("DIALOG")
		promptBox:EnableMouse(true)
		UI.Flat(promptBox)
		local label = promptBox:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
		label:SetPoint("TOPLEFT", 12, -12)
		label:SetPoint("TOPRIGHT", -12, -12)
		label:SetJustifyH("LEFT")
		promptBox.label = label
		local edit = CreateFrame("EditBox", nil, promptBox, "InputBoxTemplate")
		edit:SetPoint("TOPLEFT", 18, -36)
		edit:SetPoint("TOPRIGHT", -14, -36)
		edit:SetHeight(24)
		edit:SetAutoFocus(false)
		promptBox.edit = edit
		local function accept()
			local f = promptBox.fn
			promptBox:Hide()
			if f then f(edit:GetText()) end
		end
		edit:SetScript("OnEnterPressed", accept)
		edit:SetScript("OnEscapePressed", function() promptBox:Hide() end)
		local ok = UI.TextButton(promptBox, ACCEPT or "OK", accept)
		ok:SetPoint("BOTTOMRIGHT", -84, 8)
		local cancel = UI.TextButton(promptBox, CANCEL or "Cancel", function() promptBox:Hide() end)
		cancel:SetPoint("BOTTOMRIGHT", -10, 8)
		promptBox:SetScript("OnHide", function() edit:ClearFocus() end)
		-- shift-click an item (bags, a link in chat) while it's open: its link goes in, as it would into chat
		if hooksecurefunc and ChatEdit_InsertLink then
			hooksecurefunc("ChatEdit_InsertLink", function(link)
				if promptBox:IsShown() and promptBox.links and edit:HasFocus() and type(link) == "string" then edit:SetText(link) end
			end)
		end
	end
	promptBox.fn = fn
	promptBox.links = type(text) == "string" and text:find("shift%-click") ~= nil   -- (2026-12-05: not into a gold or name prompt)
	promptBox.label:SetText(text or "")
	promptBox.edit:SetText(default or "")
	promptBox:Show()
	promptBox.edit:SetFocus()
	promptBox.edit:HighlightText()
end

-- One goal per ruleset (2026-11-27, the owner: "yes, separate goal per ruleset"): each ruleset is its own world
-- (ns.Ruleset), so a goal set on a PvP-ruleset character leaves the Normal characters' goal alone, and the other way
-- round. GoldfangDB.settings.goals[ruleset]; the one goal of before (settings.goal) became Normal's (Core.lua's InitDB).
local function myRuleset() return ns.Ruleset and ns.Ruleset() or "Normal" end

-- the goal set here for the ruleset you're on (nil: none set)
function ns.MyGoal()
	local goals = ns.db and ns.db.settings.goals
	return type(goals) == "table" and goals[myRuleset()] or nil
end

function ns.SetMyGoal(g)
	if not ns.db then return end
	ns.db.settings.goals = type(ns.db.settings.goals) == "table" and ns.db.settings.goals or {}
	ns.db.settings.goals[myRuleset()] = g
end

-- the goal in use (what this data was built for: your ruleset's, plan.goalSets), and the one you've set here (maybe
-- not in use yet). Data from before the split has the one goalSet, Normal's.
function ns.GoalInUse()
	local plan = ns.data and ns.data.plan
	if not plan then return {} end
	local rs = myRuleset()
	if type(plan.goalSets) == "table" then return plan.goalSets[rs] or {} end
	return rs == "Normal" and plan.goalSet or {}
end

-- what to aim for next on your ruleset (wowgold.nextgoals: plan.goalIdeasSets, else the one list, Normal's)
function ns.GoalIdeas()
	local plan = ns.data and ns.data.plan
	if not plan then return nil end
	local rs = myRuleset()
	if type(plan.goalIdeasSets) == "table" then return plan.goalIdeasSets[rs] end
	return rs == "Normal" and plan.goalIdeas or nil
end

-- the companion's default goal (wowgold.advisor.GOAL_DEFAULT)
local DEFAULT_GOAL = { name = "Mount at 40", gold = 1000000, level = 40 }
ns.DEFAULT_GOAL = DEFAULT_GOAL
-- The default goal for your level (2026-12-21, the addon-only review at 52 and 60: a level 60 with 600g was offered
-- "Mount at 40, 100g", and Plan then called the goal done while Mount money said 232g short of the epic mount; the
-- owner: "do what you can without me"): below 40, riding at 40; from 40, the epic mount at 60, Mount money's gold at
-- 60 (settings.goal60, or the class mount quest chain's cost: ns.MountTargets). The setup's suggestion (AddonOnly.lua)
local EPIC_LEVEL = 40
function ns.DefaultGoal()
	local level = UnitLevel and UnitLevel("player") or 1
	if level < EPIC_LEVEL then
		-- (a class quest gives the mount: no gold for it, only training, as the companion's class_goal)
		if ns.ClassQuestRides and ns.ClassQuestRides(40) then return { name = DEFAULT_GOAL.name, gold = 0, level = 40 } end
		return DEFAULT_GOAL
	end
	local cost = ns.ClassMountCost and ns.ClassMountCost()
	return { name = "Epic mount at 60", gold = cost or (ns.db and ns.db.settings.goal60) or 10000000, level = 60 }
end

-- The goal to show: the one set here; after "Back to the default", the default (until the companion's next run says
-- which goal it went back to, then that one); else the goal the companion planned for.
function ns.GoalSetting()
	local g = ns.MyGoal()
	if g and not g.reset then return g end
	local u = ns.GoalInUse()
	if not u.name or (g and g.reset and u.source == "game") then
		local d = ns.DefaultGoal()
		return { name = d.name, gold = d.gold, level = d.level, reset = g and g.reset }
	end
	return { name = u.name, character = u.character, gold = u.gold, level = u.level, reset = g and g.reset }
end

function ns.GoalPending()
	local g = ns.MyGoal()
	return g ~= nil and (g.at or 0) > (ns.GoalInUse().at or 0)
end

-- set one field of the goal: name (text), character (name), gold (copper), level (number or nil = no levelling)
function ns.SetGoalField(field, value)
	if not ns.db then return end
	local g = {}
	for k, v in pairs(ns.GoalSetting()) do g[k] = v end
	g.reset = nil   -- a goal set here again
	g[field] = value
	g.at = time()
	ns.SetMyGoal(g)
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- set the whole goal at once (a goal idea: wowgold.nextgoals)
function ns.SetGoal(i)
	if not (ns.db and i) then return end
	ns.SetMyGoal({ name = i.name, character = i.character, gold = i.gold, level = i.level or false, at = time() })
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- Save for an item (2026-12-26, the owner: "do them all"): an item by shift-click or name is the goal, its gold what it
-- costs now (seen in the last day, else the prices Goldfang has; none: you're asked). The companion plans for the gold
-- as for any goal; had = how many you had then, so one more of it is it bought (ns.GoalBought)
function ns.ItemCost(id) return ns.LivePrice(id) or ns.Price(id) end
function ns.HeldNow(id)
	local f = C_Item and C_Item.GetItemCount
	return f and tonumber(ns.Known(f(id, true))) or 0
end
function ns.SaveFor(id, price)
	if not (ns.db and id and price and price > 0) then return end
	local name = ns.ItemName(id) or ("item " .. id)
	ns.SetMyGoal({ name = name, character = ns.PlayerName(), gold = math.floor(price), level = false, item = id, had = ns.HeldNow(id), at = time() })
	ns.Print("Your goal is now " .. name .. ", at " .. ns.Money(math.floor(price)) .. ".")
	if ns.RefreshPlan then ns.RefreshPlan() end
	if ns.RefreshDetails then ns.RefreshDetails() end
end
function ns.SaveForAsk()
	ns.Prompt("Item to save for (type its name, or shift-click it in your bags or a chat link):", "", function(t)
		if (t or "") == "" then return end
		local id = ns.ItemFromText(t)
		if not id then return ns.Print("Goldfang doesn't know that item yet: shift-click it in your bags or a chat link.") end
		local price = ns.VariantPrice(id, t) or ns.ItemCost(id)
		if price then return ns.SaveFor(id, price) end
		ns.Prompt("Goldfang has no price for that item. What does it cost? (e.g. 30g)", "", function(p)
			local v = ns.ParseMoney(p)
			if v and v > 0 then ns.SaveFor(id, v) else ns.Print("Goldfang couldn't read that price, so your goal hasn't changed.") end
		end)
	end)
end

-- the goal in use is done: its gold reached and its character at its level
function ns.GoalReached(me)
	local adv = ns.data and ns.data.plan and ns.data.plan.advice
	local g
	for name, a in pairs(adv or {}) do
		-- (2026-11-27: your ruleset's goal; each ruleset's characters work toward their own, ns.Ruleset)
		if type(a) == "table" and a.goal and (a.goal.owner == name or name == me) and ns.SameRuleset(name) then g = g or a.goal end
	end
	if not g then return false end
	if ns.GoalBought(g, me) then return true end
	return (g.pct or 0) >= 1 and (not g.goalLevel or (g.level or 0) >= g.goalLevel)
end

function ns.ResetGoal()
	if not ns.db then return end
	ns.SetMyGoal({ at = time(), reset = true })   -- a goal without gold: the companion goes back to its own goal
	if ns.RefreshPlan then ns.RefreshPlan() end
end

local function characters()
	local seen, out = {}, {}
	for _, src in ipairs({ ns.data and ns.data.plan and ns.data.plan.gold or {}, ns.data and ns.data.plan and ns.data.plan.altPlans or {} }) do
		for name in pairs(src) do
			-- only your ruleset's (2026-11-27, ns.Ruleset: another ruleset's characters are another world's)
			if type(name) == "string" and not seen[name] and ns.SameRuleset(name) then seen[name] = true; out[#out + 1] = name end
		end
	end
	-- (and the one you're on, and every one Goldfang has seen here, the companion's plan or not: 2026-12-01 in game, the
	-- owner on a new character: "cant change my goal to my current char, the name doesn't show up". The plan only has
	-- characters the companion has read, after a /reload and its next run)
	local mine = ns.PlayerName and ns.PlayerName()
	if mine and not seen[mine] then seen[mine] = true; out[#out + 1] = mine end
	for key in pairs(ns.db and ns.db.chars or {}) do
		local name = type(key) == "string" and key:match("^(.-) %- ")
		if name and not seen[name] and ns.SameRuleset(name) then seen[name] = true; out[#out + 1] = name end
	end
	table.sort(out)
	return out
end

local function toggleRow(title, on, sub, fn)
	return { title = title, sub = sub, pill = on and "on" or "off", pillStyle = on and "good" or "mute",
		click = "Click: turn " .. (on and "off" or "on") .. ".", onClick = function() fn(); if ns.RefreshPlan then ns.RefreshPlan() end end }
end

-- The categories (2026-11-27, the owner: "I feel like 'settings' should be part of details" and "splitting these
-- settings into categories would make it clearer for users to find what they're after"): each is an entry under
-- Settings in the Details window's sidebar, each setting in one of them.
ns.SETTINGS = {
	{ key = "goal", label = "Goal" },
	{ key = "guide", label = "Leveling guide" },
	{ key = "quests", label = "Quests and party" },
	{ key = "money", label = "Money and AH" },
	{ key = "fun", label = "Fun and friends" },   -- (2026-12-10: the bounty, cards, party and guild rows, out of Money and AH)
	{ key = "characters", label = "Bank and alts" },   -- (the sidebar has a Characters page too: 2026-12-07)
	{ key = "display", label = "Display" },
	{ key = "help", label = "Help" },
}

function ns.SettingsLabel(cat)
	for _, c in ipairs(ns.SETTINGS) do if c.key == cat then return c.label end end
	return nil
end

-- where a setting is, for text that sends you to it: "Details > Settings > Display > Arrow"
function ns.SettingPath(cat, title)
	return "Details > Settings > " .. (ns.SettingsLabel(cat) or cat) .. (title and (" > " .. title) or "")
end

local goal60Row   -- (below: Goal's Mount money uses it)

-- Goal: what the whole plan works toward, and what to aim for next
local function goalItems(me)
	local items = {}
	local g, plain = ns.GoalSetting(), function(c) return ns.UI.Plain(ns.Money(c or 0)) end
	local pending = ns.GoalPending()
	local companion = ns.HasCompanion and ns.HasCompanion()
	items[#items + 1] = { header = "Goal", note = not companion and "saved"
		or (pending and "saved: in use after the companion's next run" or "in use") }
	if not companion then
		-- (2026-12-13, the addon-only review: it said "how far along" comes from the companion, while Plan and the Gold
		-- page show it without)
		items[#items + 1] = { text = "|cff8d8b85Plan and the Gold page show how far along you are and what the route's quests " ..
			"pay on the way. The Goldfang companion adds the steps to reach it, ranked by what pays you best.|r" }
	elseif pending then
		items[#items + 1] = { text = "|cffe0a040Saved. /reload now so the companion can read it; it plans for it from its next run " ..
			"(within the hour), then /reload again to see it.|r" }
	end
	-- 2026-11-22: with no goal set anywhere this is the default, so it says it's a suggestion (the setup offers it too)
	local suggested = not (ns.MyGoal() and ns.MyGoal().name) and not ns.GoalInUse().name
	items[#items + 1] = { title = "Name", sub = (g.name or ns.DefaultGoal().name) .. (suggested and ". This is a suggestion: change any part to make it your own." or ""),
		icon = "Interface\\Icons\\INV_Misc_Note_01", click = "Click: rename it.",
		onClick = function() ns.Prompt("Goal name (e.g. Epic mount at 60):", g.name or "", function(t)
			if t and t ~= "" then ns.SetGoalField("name", t) end end) end }
	-- (2026-11-27: a goal character on another ruleset isn't named here: this ruleset's highest-level one is the goal's,
	-- and only this ruleset's gold counts, ns.Ruleset)
	local goalChar = g.character and ns.SameRuleset(g.character) and g.character or nil
	items[#items + 1] = { title = "Character", sub = (goalChar or "your highest-level character") ..
		". Its level is the one that counts. Gold counts from your characters that can mail each other: the same ruleset and faction.", icon = "Interface\\Icons\\INV_Misc_GroupNeedMore",
		click = "Click: the next of your characters.", onClick = function()
			local list, cur, nxt = characters(), g.character, nil
			for i, n in ipairs(list) do if n == cur then nxt = list[i % #list + 1] end end
			ns.SetGoalField("character", nxt or list[1])
		end }
	items[#items + 1] = { title = "Gold", sub = plain(g.gold or ns.DefaultGoal().gold) .. ". Class training up to the level is added for you.",
		icon = "Interface\\Icons\\INV_Misc_Coin_02", click = "Click: set it (e.g. 1000g).",
		onClick = function() ns.Prompt("Gold to reach (e.g. 100g, 1000g, 50g 50s):", g.gold and ns.UI.PlainShort(g.gold) or "100g",
			function(t) local v = ns.ParseMoney(t); if v and v > 0 then ns.SetGoalField("gold", v) end end) end }
	local now = g.item and ns.ItemCost(g.item)
	if now and math.abs(now - (g.gold or 0)) >= (g.gold or 0) * 0.05 then
		items[#items + 1] = { title = "Its price has changed", sub = (ns.ItemName(g.item) or "It") .. " costs about " .. plain(now) .. " now.", item = g.item,
			click = "Click: use today's price.", onClick = function() ns.SetGoalField("gold", math.floor(now)) end }
	end
	items[#items + 1] = { title = "Save for an item", sub = "Shift-click an item or type its name, and what it costs becomes your goal.",
		icon = "Interface\\Icons\\INV_Misc_Gem_01", click = "Click: pick the item.", onClick = ns.SaveForAsk }
	items[#items + 1] = { title = "Level", sub = g.level and tostring(g.level) or "None: gold only, no leveling.",
		icon = "Interface\\Icons\\Spell_Holy_SurgeOfLight", click = "Click: set it (empty = gold only).",
		onClick = function() ns.Prompt("Level the character needs (empty for none):", g.level and tostring(g.level) or "", function(t)
			local v = tonumber(t)
			if t == "" then ns.SetGoalField("level", false)
			elseif v and v >= 1 and v <= 60 then ns.SetGoalField("level", math.floor(v))
			else ns.Print("The level must be from 1 to 60.") end
		end) end }
	if ns.MyGoal() and not ns.MyGoal().reset then
		local d = ns.DefaultGoal()
		items[#items + 1] = { title = "Back to the default", sub = string.format("%s: %s, level %d", d.name, plain(d.gold), d.level),
			dim = true,
			click = "Click: forget the goal set here.", onClick = function() ns.ResetGoal() end }
	end
	-- Mount money, here since 2026-12-10 (it was on the guide's page): the gold for riding, with or without the guide
	items[#items + 1] = { header = "Mount money" }
	items[#items + 1] = toggleRow("Mount money", ns.MountMoney and ns.MountMoney() or false, ns.HasGuide and
		("Goldfang keeps track of the gold you need for riding and a mount at 40 and 60. The guide adds a farming or " ..
		"gathering stop when you fall behind, and an auction house stop when your bags hold enough to sell. After 60 " ..
		"it picks the quests that pay well. This is set per character.")
		or ("Goldfang shows your mount money on Today and the Gold page, what the nodes here are worth, and what a " ..
		"vendor's or trainer's price does to it. This is set per character."),
		function() if ns.SetMountMoney then ns.SetMountMoney(not ns.MountMoney()) end end)
	items[#items + 1] = goal60Row(ns.db.settings, ns.HasGuide and " The guide's farm stops aim for it too." or nil)
	-- what to aim for next (wowgold.nextgoals): one click sets it
	local ideas = ns.GoalIdeas()
	if type(ideas) == "table" and #ideas > 0 then
		items[#items + 1] = { header = "Next goal ideas", note = ns.GoalReached(me) and "your goal is reached: pick the next" or "for when this one's done" }
		for _, i in ipairs(ideas) do
			items[#items + 1] = { title = i.name, sub = (i.why or "") .. (i.level and (" · level " .. i.level) or ""),
				value = ns.UI.Coin(i.gold or 0, true), icon = "Interface\\Icons\\INV_Misc_Map_01", click = "Click: make it your goal.",
				onClick = function() ns.SetGoal(i) end }
		end
	end
	return items
end

-- Mount money's target at 60 (2026-11-24, the owner: "1000g (Classic)", settable; "yes do both"). A Paladin's or
-- Warlock's class quest gives the riding and mount at 60 (ns.ClassQuestRides, 2026-12-08), so theirs is the quest's own
-- costs (ns.ClassMountCost): the row says so, and still sets the target for your other characters
function goal60Row(s, extra)
	local g60 = s.goal60 or 10000000
	local rides = ns.ClassQuestRides and ns.ClassQuestRides(60)
	local cost, name, missing
	if ns.ClassMountCost then cost, name, missing = ns.ClassMountCost() end
	local unpriced = tonumber(missing) or 0
	return { title = "Gold at 60", sub = rides and ("Your class quests give Journeyman Riding and the " .. (name or "class mount") ..
			" at 60, so Mount money aims for " .. (cost and string.format("the chain's gold and materials (~%s today%s).",
				ns.MoneyApprox and ns.MoneyApprox(cost) or ns.UI.PlainShort(cost),
				unpriced > 0 and string.format(", %d material%s not priced", unpriced, unpriced == 1 and "" or "s") or "")
				or "the chain's costs."))
			or ("Mount money aims for this at 60, for the epic mount (about 1,000g with riding in Classic)." .. (extra or "")),
		pill = rides and "class quest" or ns.UI.PlainShort(g60), pillStyle = rides and "info" or "good",
		click = rides and "Click: set the target for your other characters." or "Click: set it.", onClick = function()
			ns.Prompt("Gold to have at 60 (e.g. 1000g, 800g):", ns.UI.PlainShort(g60), function(t)
				local v = ns.ParseMoney(t)
				if v and v > 0 then ns.SetGoal60(v) end
			end)
		end }
end

-- Levelling guide: the guide itself, the route it takes and what goes in it
local function guideItems()
	local items, s = {}, ns.db.settings
	items[#items + 1] = { header = "Leveling guide" }
	-- (Goldfang Guide unticked in the AddOns list: what's left here is the gold side's. 2026-11-29, the split)
	if not ns.HasGuide then
		items[#items + 1] = { text = "|cff8d8b85The leveling guide is its own addon, Goldfang Guide, and it's turned off. To " ..
			"use it, tick it in the AddOns list (the AddOns button on the character screen). Everything on the gold side " ..
			"works without it. Mount money is on the Goal page.|r" }
		items[#items + 1] = toggleRow("Learn from your play", s.learn ~= false, "Goldfang learns where you walk, where you find " ..
			"mobs and NPCs, and how long quests take you. It's kept on your PC, and shared only if you share leveling data, " ..
			"whichever guide you follow.",
			function() s.learn = s.learn == false end)
		return items
	end
	items[#items + 1] = toggleRow("Leveling guide", s.guide ~= false, "Shows your next step at the top of the guide box: " ..
		"accept the quest, do its objectives and hand it in, following Goldfang's route.", function()
			s.guide = s.guide == false
			if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		end)
	-- the route and Mount money (2026-11-25, the owner: "collapse the paths as you described": Levelling or
	-- Completionist, and the gold a toggle on top of either; it was one Path, Fast · Balanced · Gold · Completionist)
	local path = ns.GuidePath and ns.GuidePath() or "levelling"
	items[#items + 1] = { title = "Route", sub = "Fastest takes the best quests for your time on the way to 60. Every " ..
		"quest goes zone by zone and carries on after 60. This is set per character.",
		pill = ns.GuidePathName and ns.GuidePathName(path) or path, pillStyle = "good",
		click = "Click: the other route.", onClick = function()
			local order, nxt = ns.GUIDE_PATHS or { "levelling", "all" }, nil
			for i, p in ipairs(order) do if p == path then nxt = order[i % #order + 1] end end
			nxt = nxt or "levelling"
			if ns.SetGuidePath then ns.SetGuidePath(nxt) end
			if ns.RefreshPlan then ns.RefreshPlan() end
		end }
	items[#items + 1] = toggleRow("Travel steps", s.guideTravel ~= false, "The guide tells you when to pick up and use " ..
		"flight paths, your hearthstone, boats and zeppelins, and which inn to make your home.", function()
			s.guideTravel = s.guideTravel == false
			if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		end)
	items[#items + 1] = toggleRow("Group quests", s.groupQuests ~= false, "When this is on, the guide asks once about each " ..
		"elite or group quest whether you'll do it. When it's off, they're left out and your route is planned for solo " ..
		"play. Turning it off and on again asks you again.", function()
			s.groupQuests = s.groupQuests == false
			if s.groupQuests then ns.db.groupChoice = nil end   -- (on again: asked afresh)
			if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		end)
	items[#items + 1] = toggleRow("Dungeon quests", s.dungeonQuests ~= false, "When this is on, quests done inside " ..
		"dungeons are part of your route, for when you have a group. When it's off, you quest solo. A new character is " ..
		"asked at first login, or the first time the guide reaches one.", function()
			s.dungeonQuests = s.dungeonQuests == false
			if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		end)
	-- 2026-11-22 (the owner: "I would like to use GF to gather data to make itself better"): Paths.lua, Learn.lua
	items[#items + 1] = toggleRow("Learn from your play", s.learn ~= false, "Goldfang learns where you walk, the ways out " ..
		"of caves, where you find mobs and NPCs, and how long quests take you, and the arrow and guide use it. It's kept " ..
		"on your PC. With Party sync on, your routes go to your group's Goldfang too.", function()
			s.learn = s.learn == false
		end)
	return items
end

-- Quests and party: what happens at quest givers, the target button, your group
local function questItems()
	local items, s = {}, ns.db.settings
	items[#items + 1] = { header = "Quests and party" }
	-- 2026-11-22 (the owner: "add auto accept as an option in settings"): off unless you turn it on (QuestDB.lua)
	items[#items + 1] = toggleRow("Auto-accept quests", s.autoAccept == true, "Accepts the quests a quest giver offers when " ..
		"you talk to them. While the guide is on, it only takes the guide's quests and leaves gray and repeatable ones for " ..
		"you to pick. Hold Shift to skip it once.", function()
			s.autoAccept = not s.autoAccept
		end)
	items[#items + 1] = toggleRow("Auto hand-in quests", s.autoTurnIn == true, "Hands in finished quests when you talk to " ..
		"the quest giver. If there's a reward to choose, or handing in costs gold, it waits for you. Hold Shift to skip it once.", function()
			s.autoTurnIn = not s.autoTurnIn
		end)
	if not ns.HasGuide then return items end   -- (the target button and party sync are the guide's)
	items[#items + 1] = toggleRow("Mark the guide's target", s.guideMark ~= false, "Puts a star over the mob or NPC that " ..
		"the target button targets.", function()
			s.guideMark = s.guideMark == false
			if ns.UpdateGuideButtons then pcall(ns.UpdateGuideButtons) end
		end)
	items[#items + 1] = toggleRow("Target buttons", s.guideTargetRow ~= false, "Shows a button under the guide box for each " ..
		"mob or NPC your quests need within 120 yards. Click one to target it.", function()
			s.guideTargetRow = s.guideTargetRow == false
			if ns.UpdateTargetRow then pcall(ns.UpdateTargetRow) end
		end)
	items[#items + 1] = toggleRow("Party sync", s.partySync ~= false, "In a group, your guide step and quests are shared " ..
		"with party members who have Goldfang, and theirs show in your guide box. With Learn from your play on, the routes " ..
		"you've walked are shared too, for the arrow and the map's line.", function()
			s.partySync = s.partySync == false
			-- (off: what your party's Goldfang sent is let go too)
			if s.partySync == false and type(ns.party) == "table" then for k in pairs(ns.party) do ns.party[k] = nil end end
			if ns.RefreshTracker then ns.RefreshTracker() end
		end)
	return items
end

-- Money and AH: what's kept back, what the AH panel may pay, the panels and tooltip lines, the chat lines
local function moneyItems()
	local items, s = {}, ns.db.settings
	local plain = function(c) return ns.UI.Plain(ns.Money(c or 0)) end
	items[#items + 1] = { header = "Money" }
	items[#items + 1] = { title = "Reserve", sub = plain(ns.Reserve()) .. " kept back. Goldfang never spends it on crafts, flips or materials.",
		icon = "Interface\\Icons\\INV_Misc_Bag_10", click = "Click: set it.",
		onClick = function() ns.Prompt("Gold to keep back (e.g. 10s, 1g):", ns.UI.PlainShort(ns.Reserve()), function(t)
			local v = ns.ParseMoney(t); if v then s.reserve = v; if ns.RefreshPlan then ns.RefreshPlan() end end end) end }
	-- (2026-12-14, the owner: "I have ten gold, which its saying to spend all of it on mats?")
	local SHARES = { { 1 / 4, "a quarter" }, { 1 / 3, "a third" }, { 1 / 2, "half" }, { 1, "all" } }
	local cur = ns.CraftShare()
	local label = "a third"
	for _, x in ipairs(SHARES) do if math.abs(x[1] - cur) < 0.01 then label = x[2] end end
	items[#items + 1] = { title = "Crafting while saving for a mount", sub = string.format("Your profession climb spends %s " ..
		"of your gold at a time while you save for your next mount, and the next batch once those sell.", label == "all" and
		"all" or label), icon = "Interface\\Icons\\INV_Misc_Coin_02", click = "Click: a quarter, a third, half or all.",
		onClick = function()
			local nextOne = SHARES[1]
			for i, x in ipairs(SHARES) do if math.abs(x[1] - cur) < 0.01 then nextOne = SHARES[i % #SHARES + 1] end end
			s.craftShare = nextOne[1]
			if ns.RefreshPlan then ns.RefreshPlan() end
			if ns.RefreshDetails then ns.RefreshDetails() end
		end }
	items[#items + 1] = toggleRow("Keep mats for my professions", ns.CraftKeepOn(), "The Post tab and the sell lists " ..
		"leave out what your profession climbs still need, and what those are made from; the plan says which to bank. Off: only the stretch you've " ..
		"added to the Buy tab.", function()
			if ns.CraftKeepOn() then s.keepCraftMats = false else s.keepCraftMats = nil end
			if ns.CraftKeepReset then ns.CraftKeepReset() end
			if ns.RefreshPlan then ns.RefreshPlan() end
			if ns.AHInvalidate then ns.AHInvalidate("post") end
		end)
	-- (the Buy tab and flips work from the companion's plan and hourly prices: said so without it, 2026-12-13)
	local needs = not (ns.HasCompanion and ns.HasCompanion()) and " It needs the Goldfang companion." or ""
	items[#items + 1] = { title = "Max AH price", sub = string.format("The Buy tab pays up to %d%% of the plan's price, a little more when a profession plan still pays for itself.", ns.MaxPricePct()) .. needs,
		icon = "Interface\\Icons\\INV_Misc_Coin_01", click = "Click: set it.",
		onClick = function()
			local range = ns.MAX_PRICE_RANGE[1] .. "-" .. ns.MAX_PRICE_RANGE[2]
			ns.Prompt("Max price, % of the plan's price (" .. range .. "):", tostring(ns.MaxPricePct()), function(t)
				if not ns.SetMaxPricePct(t) then ns.Print("Max AH price: a percent from " .. range .. ", e.g. 120") end
			end)
		end }
	items[#items + 1] = toggleRow("Hold flips and gear snipes", ns.HoldsOn(), "Shows buys that can take a few days to sell " ..
		"before they pay off." .. needs,
		function() s.holds = not ns.HoldsOn(); if ns.AHInvalidate then ns.AHInvalidate("flip") end end)
	items[#items + 1] = { header = "Panels" }
	items[#items + 1] = toggleRow("AH panel", s.ahPanel ~= false, "Opens beside the auction house.",
		function() s.ahPanel = s.ahPanel == false end)
	items[#items + 1] = toggleRow("Vendor panel", s.vendorPanel ~= false, "Opens beside merchants.",
		function() s.vendorPanel = s.vendorPanel == false end)
	items[#items + 1] = toggleRow("Mail panel", s.mailPanel ~= false, "Opens beside the mailbox, to collect and send one mail per click.",
		function() s.mailPanel = s.mailPanel == false end)
	-- (ProfCoach.lua, 2026-12-07)
	items[#items + 1] = toggleRow("Profession panel", s.profCoach ~= false, "Opens beside a profession window and shows what to make next.",
		function() s.profCoach = s.profCoach == false; if ns.ProfCoachRefresh then ns.ProfCoachRefresh() end end)
	items[#items + 1] = toggleRow("Tooltip lines", s.tooltip ~= false, "Adds prices, your sales and who dropped it to item tooltips, and what you've looted to a mob's.",
		function() s.tooltip = not (s.tooltip ~= false) end)
	-- (Gold.lua's chat lines, 2026-11-29)
	items[#items + 1] = { header = "Chat lines" }
	-- (2026-12-10, a reader of the store page: "flags valuable loot in chat so you don't accidentally sell it to a vendor")
	items[#items + 1] = toggleRow("Worth keeping", s.lootAlerts ~= false, "Goldfang flags valuable loot in chat, so you " ..
		"don't sell it to a vendor by accident.", function() s.lootAlerts = s.lootAlerts == false end)
	items[#items + 1] = toggleRow("Last session at login", s.lastSession ~= false, "A chat line at login on what your last " ..
		"session earned.", function() s.lastSession = s.lastSession == false end)
	-- (Gold.lua's undercut check, 2026-11-30)
	items[#items + 1] = toggleRow("Undercut alerts", s.undercutAlerts ~= false, "A chat line at login when someone has " ..
		"listed under your auctions, from your scans or the companion's hourly prices.",
		function() s.undercutAlerts = s.undercutAlerts == false end)
	-- (Sales.lua, 2026-12-21)
	items[#items + 1] = toggleRow("Sound when an auction sells", s.saleSound ~= false, "A coin sound when the game says " ..
		"one of your auctions has sold. Today shows the sales on the way until their gold reaches your mail.",
		function() s.saleSound = s.saleSound == false end)
	items[#items + 1] = toggleRow("Mail about to expire", s.mailExpiry ~= false, "A chat line at login when one of your " ..
		"characters has gold or items in its mail that expire within 3 days.",
		function() s.mailExpiry = s.mailExpiry == false end)
	-- (Cooldowns.lua, 2026-12-21)
	items[#items + 1] = toggleRow("Cooldowns ready", s.cooldownNotes ~= false, "A chat line when a transmute, Mooncloth " ..
		"or another craft you can make once a day or more is ready again, on any of your characters.",
		function() s.cooldownNotes = s.cooldownNotes == false end)
	return items
end

-- Fun and friends (2026-12-10, out of Money and AH: the owner, "just looks like a mass of options"): the bounty and
-- trophy cards, then what goes to your party, guild and goldfang.gg
local function funItems()
	local items, s = {}, ns.db.settings
	items[#items + 1] = { header = "Fun" }
	-- (Fun.lua, 2026-11-30)
	items[#items + 1] = toggleRow("Daily bounty", s.bounty ~= false, "A small gold challenge each day, with a streak to keep.",
		function() s.bounty = s.bounty == false end)
	items[#items + 1] = toggleRow("Weekly card", s.weekCard ~= false, "A card on your first login after the weekly " ..
		"reset, with last week's gold, sales, levels, Hoard finds and trophies.",
		function() s.weekCard = s.weekCard == false end)
	items[#items + 1] = toggleRow("Trophies and jackpots", s.fun ~= false, "A card on screen when you earn a trophy, finish " ..
		"a bounty or loot something worth a lot. Chat tells you either way.",
		function() s.fun = s.fun == false end)
	items[#items + 1] = { header = "With friends", note = "sent through the game's addon messages" }
	items[#items + 1] = toggleRow("Gold race in a party", s.goldRace ~= false, "In a party, each of you sees what the " ..
		"others have earned this session, and the guide box shows who's ahead.",
		function() s.goldRace = s.goldRace == false end)
	items[#items + 1] = toggleRow("Show my title to the party", s.partyTitle ~= false, "Party members with Goldfang see " ..
		"your merchant title and ranked tier on your tooltip, and you see theirs.",
		function() s.partyTitle = s.partyTitle == false end)
	items[#items + 1] = toggleRow("Guild goals", s.guildGoals ~= false, "One shared goal a week for your guild. Members " ..
		"with Goldfang see your part (gold earned, things gathered or auctions sold), and you see theirs.", function() s.guildGoals = s.guildGoals == false end)
	-- (ranked, How you compare and the guild goal, shown only once there's a crowd: Fun.lua's SocialCrowd, 2026-12-18)
	items[#items + 1] = toggleRow("Show rankings before there's a crowd", s.socialAlways == true, "Shows the rankings " ..
		"and the guild goal now, instead of once more players use Goldfang.", function() s.socialAlways = not s.socialAlways end)
	-- (the leaderboard on goldfang.gg, Fun.lua: opt in, per character, 2026-11-30)
	local board = ns.Board and ns.Board() or nil
	items[#items + 1] = toggleRow("Leaderboard on goldfang.gg", board and board.on or false, "Puts this character's " ..
		"weekly gold, gold an hour and bounty streak on goldfang.gg, under a name you pick. It needs the companion, and " ..
		"names are checked before they show.", function()
			local on = not (board and board.on)
			ns.SetBoard(on)
			if on and not (board and board.name) then
				ns.Prompt("Your leaderboard name (3 to 16 A to Z letters, numbers or spaces):", "", function(t)
					if t and t ~= "" then ns.SetBoardName(t) end
				end)
			end
		end)
	if board and board.on then
		items[#items + 1] = { title = "Leaderboard name", sub = (board.name or "None yet, so you show as \"A player\"") ..
			". Names are checked before they show.", click = "Click: change it.", onClick = function()
				ns.Prompt("Your leaderboard name (3 to 16 A to Z letters, numbers or spaces):", board.name or "", function(t)
					if t and t ~= "" then ns.SetBoardName(t) end
					if ns.RefreshDetails then ns.RefreshDetails() end
				end)
			end }
	end
	return items
end

-- Characters: which of yours are banks, and which you've deleted
local forgetting = false
local function characterItems()
	local items = {}
	items[#items + 1] = { header = "Bank and alts", note = "a bank character gets no leveling or training steps" }
	for _, name in ipairs(characters()) do
		local bank = ns.IsBank(name)
		items[#items + 1] = { title = name, sub = bank and "A bank." or "Plays and levels.", pill = bank and "bank" or "player",
			pillStyle = bank and "info" or "mute", click = "Click: make it " .. (bank and "a playing character." or "a bank."),
			onClick = function() ns.SetBank(name, not bank) end }
	end
	local me, others, gone = ns.PlayerName(), {}, {}
	for _, name in ipairs(characters()) do if name ~= me then others[#others + 1] = name end end
	for name in pairs(ns.db.gone or {}) do gone[#gone + 1] = name end
	table.sort(gone)
	if #others + #gone == 0 then return items end
	items[#items + 1] = { header = "Deleted characters" }
	if #others > 0 then
		items[#items + 1] = { title = "Forget a character", sub = "For one you've deleted. Goldfang stops counting its gold, bags and professions.",
			click = forgetting and "Click: close the list." or "Click: choose which one.", onClick = function()
				forgetting = not forgetting
				if ns.RefreshPlan then ns.RefreshPlan() end
			end }
	else
		forgetting = false
	end
	for _, name in ipairs(forgetting and others or {}) do
		items[#items + 1] = { title = name, sub = "Still counted.", pill = "forget", pillStyle = "mute",
			click = "Click: forget " .. name .. ". You can bring it back here.", onClick = function() ns.SetGone(name, true) end }
	end
	for _, name in ipairs(gone) do
		items[#items + 1] = { title = name, sub = "Forgotten. Logging in on it brings it back too.", pill = "bring back", pillStyle = "info",
			click = "Click: count " .. name .. " again.", onClick = function() ns.SetGone(name, false) end }
	end
	return items
end

-- Display: what's on screen and on the maps, and how big
local function displayItems()
	local items, s = {}, ns.db.settings
	items[#items + 1] = { header = "Guide box" }
	items[#items + 1] = toggleRow("Guide box", s.questTracker ~= false, "Your current step, what comes next, your level " ..
		"and your quest log, always on screen.",
		function() s.questTracker = s.questTracker == false; if ns.RefreshTracker then ns.RefreshTracker() end end)
	-- (2026-12-23, the owner: "some people will prefer the text name of the item than the icon")
	items[#items + 1] = { title = "Items on the Gold tab", sub = "Each step's items as icons with counts, or as a list with their names.",
		pill = s.goldList and "list" or "icons", pillStyle = "info", onClick = function()
			s.goldList = not s.goldList or nil
			if ns.RefreshTracker then ns.RefreshTracker() end
			if ns.RefreshPlan then ns.RefreshPlan() end
		end }
	items[#items + 1] = toggleRow("Fade the guide box in combat", s.nextFade ~= false, "The guide box fades while you fight " ..
		"and comes back when the fight ends or you point at it. It stays when the item button is glowing.",
		function() s.nextFade = s.nextFade == false; if ns.NextFadeUpdate then ns.NextFadeUpdate() end end)
	-- (the arrow and the map's lines and pins are the guide's: Goldfang Guide)
	local guided = ns.HasGuide
	items[#items + 1] = guided and toggleRow("Arrow", s.arrow ~= false, "An arrow on screen that points to the guide's step " ..
		"and shows how far away it is.",
		function() s.arrow = s.arrow == false; if ns.GuideChanged then ns.GuideChanged() end end) or nil
	items[#items + 1] = toggleRow("Bags row always", s.bagsRow == true, "Always shows the guide box's row for the least " ..
		"valuable thing in your bags, not only when your bags are nearly full. Click it to sell the item at a vendor.",
		function() s.bagsRow = not s.bagsRow or nil; if ns.RefreshTracker then ns.RefreshTracker() end end)
	local sc = s.scale or 1
	items[#items + 1] = { title = "Size", sub = "The size of the guide box, arrow, buttons and windows together. Hold Ctrl " ..
		"and use the mouse wheel over a window to pick any size.",
		pill = string.format("%d%%", math.floor(sc * 100 + 0.5)), pillStyle = "mute", click = "Click: the next size.",
		onClick = function()
			local nxt = ns.SCALES[1]
			for _, v in ipairs(ns.SCALES) do if v > sc + 0.001 then nxt = v break end end
			ns.SetScale(nxt)
			if ns.RefreshPlan then ns.RefreshPlan() end
		end }
	items[#items + 1] = toggleRow("Minimap button", not (s.minimapButton and s.minimapButton.hide), "Goldfang's icon on " ..
		"the edge of the minimap. Click it for Details, right-click it for Settings and drag it to move it.", function()
			if ns.SetMinimapButton then ns.SetMinimapButton(s.minimapButton and s.minimapButton.hide or false) end
		end)
	if not guided then return items end
	items[#items + 1] = { header = "Map" }
	items[#items + 1] = toggleRow("Route on the map", s.routeLines ~= false, "Draws the guide's next steps as a numbered " ..
		"line on the world map, along paths you've walked once Goldfang has learned them, and shades where the current " ..
		"step's objectives are.", function()
			s.routeLines = s.routeLines == false
			if ns.RefreshPins then ns.RefreshPins() end
		end)
	items[#items + 1] = toggleRow("Map pins", s.mapPins ~= false, "Shows quest givers, objectives and turn-ins on the world map.",
		function() s.mapPins = s.mapPins == false; if ns.RefreshPins then ns.RefreshPins() end end)
	items[#items + 1] = toggleRow("Minimap pins", s.minimapPins ~= false, "Shows the same pins around you on the minimap.",
		function() s.minimapPins = s.minimapPins == false; if ns.RefreshPins then ns.RefreshPins() end end)
	return items
end

-- Help (2026-12-03, the owner: "i dont expect many users to use commands at all the ui needs to be good and clear";
-- "do the gold side too"): what /gf bug, check, new, tour and learned did, as rows to click
local function helpItems()
	local items = { { header = "Help" } }
	items[#items + 1] = { title = "Report a bug or an idea", sub = "Tell us what went wrong or what would help. No names are sent.",
		icon = "Interface\\Icons\\INV_Misc_Note_01", click = "Click: the report form.",
		onClick = function() if ns.ReportOpen then ns.ReportOpen("bug") end end }
	items[#items + 1] = { title = "Check everything works", sub = "Tests every feature on this game client and puts the result in chat.",
		icon = "Interface\\Icons\\INV_Misc_Spyglass_02", click = "Click: run the check.",
		onClick = function() if ns.PrintSelfCheck then ns.PrintSelfCheck() end end }
	items[#items + 1] = { title = "What's new", sub = "The latest changes.", icon = "Interface\\Icons\\INV_Misc_Book_11",
		click = "Click: show them.", onClick = function() if ns.WhatsNewOpen then ns.WhatsNewOpen(true) end end }
	items[#items + 1] = { title = "The tour", sub = "Where everything is, step by step.", icon = "Interface\\Icons\\INV_Misc_Map_01",
		click = "Click: show it again.", onClick = function() if ns.Tour then ns.Tour() end end }
	items[#items + 1] = toggleRow("Tips", ns.TipsOn and ns.TipsOn() or false, "Once a session, a line in the guide box " ..
		"about a page of Details you haven't opened yet. Right-click a tip to hide it.",
		function() if ns.SetTips then ns.SetTips(not ns.TipsOn()) end end)
	-- (without the companion: the "Get the Goldfang companion" row, which its link window can hide; 2026-12-12)
	if ns.CompanionPromptOn and not (ns.HasCompanion and ns.HasCompanion()) then
		items[#items + 1] = toggleRow("Where to get the companion", ns.CompanionPromptOn(), "A row on Today, Plan and the " ..
			"pages that need the Goldfang companion, with the link to get it.",
			function() ns.SetCompanionPrompt(not ns.CompanionPromptOn()) end)
	end
	-- (Speed.lua, 2026-12-06: Goldfang times its own work; anything over 5 ms at a time is listed)
	items[#items + 1] = { title = "Speed: Goldfang's slow moments", sub = "Anything Goldfang took more than 5 ms to do, and when.",
		icon = "Interface\\Icons\\INV_Misc_PocketWatch_02", click = "Click: show them.",
		onClick = function() if ns.ShowDetails then ns.ShowDetails("speed") end end }
	if ns.LearnReport then
		items[#items + 1] = { title = "What Goldfang has learned", sub = "What Goldfang has learned from your play (paths, mobs and quest times), shown in chat.",
			icon = "Interface\\Icons\\INV_Misc_PocketWatch_01", click = "Click: show it.", onClick = function() ns.LearnReport() end }
	end
	return items
end

local BUILD = { goal = goalItems, guide = guideItems, quests = questItems, money = moneyItems, fun = funItems,
	characters = characterItems, display = displayItems, help = helpItems }

-- one category's rows (cat: a key of ns.SETTINGS), or every category's in order (nil)
local function settingsItems(me, cat)
	local items = {}
	for _, c in ipairs(ns.SETTINGS) do
		if not cat or c.key == cat then
			for _, d in ipairs(BUILD[c.key](me)) do
				if d.title then d.wrap = true end   -- (what a setting does, all of it: UI.lua's layoutRow, 2026-12-23)
				items[#items + 1] = d
			end
		end
	end
	return items
end

function ns.SettingsItems(cat, me)
	return settingsItems(me or (ns.PlayerName and ns.PlayerName()), cat)
end

P.settingsItems = settingsItems
