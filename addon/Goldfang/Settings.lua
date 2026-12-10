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
ns.DEFAULT_GOAL = DEFAULT_GOAL   -- the setup's suggestion (AddonOnly.lua)

-- The goal to show: the one set here; after "Back to the default", the default (until the companion's next run says
-- which goal it went back to, then that one); else the goal the companion planned for.
function ns.GoalSetting()
	local g = ns.MyGoal()
	if g and not g.reset then return g end
	local u = ns.GoalInUse()
	if not u.name or (g and g.reset and u.source == "game") then
		return { name = DEFAULT_GOAL.name, gold = DEFAULT_GOAL.gold, level = DEFAULT_GOAL.level, reset = g and g.reset }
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

-- the goal in use is done: its gold reached and its character at its level
function ns.GoalReached(me)
	local adv = ns.data and ns.data.plan and ns.data.plan.advice
	local g
	for name, a in pairs(adv or {}) do
		-- (2026-11-27: your ruleset's goal; each ruleset's characters work toward their own, ns.Ruleset)
		if type(a) == "table" and a.goal and (a.goal.owner == name or name == me) and ns.SameRuleset(name) then g = g or a.goal end
	end
	if not g then return false end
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

-- Goal: what the whole plan works toward, and what to aim for next
local function goalItems(me)
	local items = {}
	local g, plain = ns.GoalSetting(), function(c) return ns.UI.Plain(ns.Money(c or 0)) end
	local pending = ns.GoalPending()
	local companion = ns.HasCompanion and ns.HasCompanion()
	items[#items + 1] = { header = "Goal", note = not companion and "saved: the Goldfang companion plans toward it"
		or (pending and "saved: in use after the companion's next run" or "in use") }
	if not companion then
		items[#items + 1] = { text = "|cff8d8b85Without the companion Goldfang keeps your goal; the plan for it (steps, route, " ..
			"how far along) comes from the Goldfang companion on your PC.|r" }
	elseif pending then
		items[#items + 1] = { text = "|cffe0a040Saved. /reload now so the companion can read it; it plans for it from its next run " ..
			"(within the hour), then /reload again to see it.|r" }
	end
	-- 2026-11-22: with no goal set anywhere this is the default, so it says it's a suggestion (the setup offers it too)
	local suggested = not (ns.MyGoal() and ns.MyGoal().name) and not ns.GoalInUse().name
	items[#items + 1] = { title = "Name", sub = (g.name or DEFAULT_GOAL.name) .. (suggested and " (suggested: set any part to pick your own)" or ""),
		icon = "Interface\\Icons\\INV_Misc_Note_01", click = "Click: rename it.",
		onClick = function() ns.Prompt("Goal name (e.g. Epic mount at 60):", g.name or "", function(t)
			if t and t ~= "" then ns.SetGoalField("name", t) end end) end }
	-- (2026-11-27: a goal character on another ruleset isn't named here: this ruleset's highest-level one is the goal's,
	-- and only this ruleset's gold counts, ns.Ruleset)
	local goalChar = g.character and ns.SameRuleset(g.character) and g.character or nil
	items[#items + 1] = { title = "Character", sub = (goalChar or "your highest-level character") ..
		": whose level counts; every character's gold on this ruleset counts toward it", icon = "Interface\\Icons\\INV_Misc_GroupNeedMore",
		click = "Click: the next of your characters.", onClick = function()
			local list, cur, nxt = characters(), g.character, nil
			for i, n in ipairs(list) do if n == cur then nxt = list[i % #list + 1] end end
			ns.SetGoalField("character", nxt or list[1])
		end }
	items[#items + 1] = { title = "Gold", sub = plain(g.gold or DEFAULT_GOAL.gold) .. " (class training to the level is added for you)",
		icon = "Interface\\Icons\\INV_Misc_Coin_02", click = "Click: set it (e.g. 1000g).",
		onClick = function() ns.Prompt("Gold to reach (e.g. 100g, 1000g, 50g 50s):", g.gold and ns.UI.PlainShort(g.gold) or "100g",
			function(t) local v = ns.ParseMoney(t); if v and v > 0 then ns.SetGoalField("gold", v) end end) end }
	items[#items + 1] = { title = "Level", sub = g.level and tostring(g.level) or "none: gold only, no leveling",
		icon = "Interface\\Icons\\Spell_Holy_SurgeOfLight", click = "Click: set it (empty = gold only).",
		onClick = function() ns.Prompt("Level the character needs (empty for none):", g.level and tostring(g.level) or "", function(t)
			local v = tonumber(t)
			ns.SetGoalField("level", (v and v >= 1 and v <= 60) and math.floor(v) or false)
		end) end }
	if ns.MyGoal() and not ns.MyGoal().reset then
		items[#items + 1] = { title = "Back to the default", sub = string.format("%s: %s, level %d", DEFAULT_GOAL.name,
			plain(DEFAULT_GOAL.gold), DEFAULT_GOAL.level), dim = true,
			click = "Click: forget the goal set here.", onClick = function() ns.ResetGoal() end }
	end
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
local function goal60Row(s, extra)
	local g60 = s.goal60 or 10000000
	local rides = ns.ClassQuestRides and ns.ClassQuestRides(60)
	local cost, name, missing
	if ns.ClassMountCost then cost, name, missing = ns.ClassMountCost() end
	local unpriced = tonumber(missing) or 0
	return { title = "Gold at 60", sub = rides and ("Your class quests give Journeyman Riding and the " .. (name or "class mount") ..
			" at 60, so Mount money aims for " .. (cost and string.format("the chain's gold and materials (~%s today%s)",
				ns.MoneyApprox and ns.MoneyApprox(cost) or ns.UI.PlainShort(cost),
				unpriced > 0 and string.format(", %d material%s not priced", unpriced, unpriced == 1 and "" or "s") or "")
				or "the chain's costs"))
			or ("What Mount money aims for at 60, the epic mount (Classic: ~1,000g with riding)" .. (extra or "")),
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
		items[#items + 1] = { text = "|cff8d8b85The leveling guide is its own addon, Goldfang Guide, and it's off: tick it in " ..
			"the AddOns list (the AddOns button on the character screen) to use it. Everything gold works without it.|r" }
		items[#items + 1] = toggleRow("Mount money", ns.MountMoney and ns.MountMoney() or false, "Your mount money on Today " ..
			"and the Gold page, what nodes here are worth, and what a vendor's or trainer's price does to it (this character)",
			function() if ns.SetMountMoney then ns.SetMountMoney(not ns.MountMoney()) end end)
		items[#items + 1] = goal60Row(s)
		items[#items + 1] = toggleRow("Learn from your play", s.learn ~= false, "Where you walk, where you find mobs and NPCs, " ..
			"how long quests take you: kept on your PC, and shared if you share leveling data, whichever guide you follow",
			function() s.learn = s.learn == false end)
		return items
	end
	items[#items + 1] = toggleRow("Leveling guide", s.guide ~= false, "Step by step at the top of the guide box: accept, " ..
		"do the objectives, hand in, along Goldfang's route", function()
			s.guide = s.guide == false
			if ns.GuideInvalidate then ns.GuideInvalidate(); ns.GuideChanged() end
		end)
	-- the route and Mount money (2026-11-25, the owner: "collapse the paths as you described": Levelling or
	-- Completionist, and the gold a toggle on top of either; it was one Path, Fast · Balanced · Gold · Completionist)
	local path = ns.GuidePath and ns.GuidePath() or "levelling"
	items[#items + 1] = { title = "Route", sub = "Fastest: the best quests for your time, to 60 · Every quest: zone " ..
		"by zone, and on after 60 (this character)",
		pill = ns.GuidePathName and ns.GuidePathName(path) or path, pillStyle = "good",
		click = "Click: the other route.", onClick = function()
			local order, nxt = ns.GUIDE_PATHS or { "levelling", "all" }, nil
			for i, p in ipairs(order) do if p == path then nxt = order[i % #order + 1] end end
			nxt = nxt or "levelling"
			if ns.SetGuidePath then ns.SetGuidePath(nxt) end
			if ns.RefreshPlan then ns.RefreshPlan() end
		end }
	items[#items + 1] = toggleRow("Mount money", ns.MountMoney and ns.MountMoney() or false, "Farm or gather stops when " ..
		"you're behind for the level 40 and 60 mounts, an AH stop in town when your bags hold enough to sell, what nodes " ..
		"here are worth, and after 60 the quests that pay well (this character)",
		function() if ns.SetMountMoney then ns.SetMountMoney(not ns.MountMoney()) end end)
	items[#items + 1] = goal60Row(s, "; the farm stops go by it")
	items[#items + 1] = toggleRow("Travel steps", s.guideTravel ~= false, "Flight paths to learn and fly, your hearth, " ..
		"boats and zeppelins, an inn to make home", function()
			s.guideTravel = s.guideTravel == false
			if ns.GuideInvalidate then ns.GuideInvalidate(); ns.GuideChanged() end
		end)
	items[#items + 1] = toggleRow("Group quests", s.groupQuests ~= false, "Elite and group quests: on, the guide asks once " ..
		"for each whether you'll do it; off, they're left out and your route is one planned for solo questing. Turning it off and on asks again", function()
			s.groupQuests = s.groupQuests == false
			if s.groupQuests then ns.db.groupChoice = nil end   -- (on again: asked afresh)
			if ns.GuideInvalidate then ns.GuideInvalidate(); ns.GuideChanged() end
		end)
	items[#items + 1] = toggleRow("Dungeon quests", s.dungeonQuests ~= false, "Quests done in a dungeon: on, they're in your " ..
		"route (with a group); off, solo questing only. Asked on a new character's first login, or the first time the " ..
		"guide comes to one", function()
			s.dungeonQuests = s.dungeonQuests == false
			if ns.GuideInvalidate then ns.GuideInvalidate(); ns.GuideChanged() end
		end)
	-- 2026-11-22 (the owner: "I would like to use GF to gather data to make itself better"): Paths.lua, Learn.lua
	items[#items + 1] = toggleRow("Learn from your play", s.learn ~= false, "Where you walk and the ways out of caves, where " ..
		"you find mobs and NPCs, how long quests take you: the arrow and guide use it (kept on your PC; " ..
		"with Party sync on, your routes go to your group's Goldfang too)", function()
			s.learn = s.learn == false
		end)
	return items
end

-- Quests and party: what happens at quest givers, the target button, your group
local function questItems()
	local items, s = {}, ns.db.settings
	items[#items + 1] = { header = "Quests and party" }
	-- 2026-11-22 (the owner: "add auto accept as an option in settings"): off unless you turn it on (QuestDB.lua)
	items[#items + 1] = toggleRow("Auto-accept quests", s.autoAccept == true, "Takes the quests a quest giver offers when you " ..
		"talk to them: the guide's own while it's on (gray and repeatable ones you pick yourself); hold Shift to stop it for one", function()
			s.autoAccept = not s.autoAccept
		end)
	items[#items + 1] = toggleRow("Auto hand-in quests", s.autoTurnIn == true, "Hands in finished quests when you talk to " ..
		"their quest giver (a reward to choose waits for you; none that costs gold); hold Shift to stop it for one", function()
			s.autoTurnIn = not s.autoTurnIn
		end)
	if not ns.HasGuide then return items end   -- (the target button and party sync are the guide's)
	items[#items + 1] = toggleRow("Mark the guide's target", s.guideMark ~= false, "The target button puts a star on the " ..
		"mob or NPC it targets", function()
			s.guideMark = s.guideMark == false
			if ns.UpdateGuideButtons then pcall(ns.UpdateGuideButtons) end
		end)
	items[#items + 1] = toggleRow("Target buttons", s.guideTargetRow ~= false, "Under the guide box, a button for each " ..
		"mob or NPC your quests need within 120 yards: a click targets it", function()
			s.guideTargetRow = s.guideTargetRow == false
			if ns.UpdateTargetRow then pcall(ns.UpdateTargetRow) end
		end)
	items[#items + 1] = toggleRow("Party sync", s.partySync ~= false, "In a group, your guide step and quests go to the " ..
		"party's Goldfang (the game's addon messages) and theirs show in the guide box; with Learn from your play on, " ..
		"so do the routes you've walked, for the arrow and the map's line", function()
			s.partySync = s.partySync == false
			-- (off: what your party's Goldfang sent is let go too)
			if s.partySync == false and type(ns.party) == "table" then for k in pairs(ns.party) do ns.party[k] = nil end end
			if ns.RefreshTracker then ns.RefreshTracker() end
		end)
	return items
end

-- Money and AH: what's kept back, what the AH panel may pay, the panels and the tooltip lines
local function moneyItems()
	local items, s = {}, ns.db.settings
	local plain = function(c) return ns.UI.Plain(ns.Money(c or 0)) end
	items[#items + 1] = { header = "Money" }
	items[#items + 1] = { title = "Reserve", sub = "Kept out of every budget (crafts, flips, mats): " .. plain(ns.Reserve()),
		icon = "Interface\\Icons\\INV_Misc_Bag_10", click = "Click: set it.",
		onClick = function() ns.Prompt("Gold to keep back (e.g. 10s, 1g):", ns.UI.PlainShort(ns.Reserve()), function(t)
			local v = ns.ParseMoney(t); if v then s.reserve = v; if ns.RefreshPlan then ns.RefreshPlan() end end end) end }
	items[#items + 1] = { title = "Max AH price", sub = string.format("Buy tab: up to %d%% of the plan's price", ns.MaxPricePct()),
		icon = "Interface\\Icons\\INV_Misc_Coin_01", click = "Click: set it.",
		onClick = function()
			local range = ns.MAX_PRICE_RANGE[1] .. "-" .. ns.MAX_PRICE_RANGE[2]
			ns.Prompt("Max price, % of the plan's price (" .. range .. "):", tostring(ns.MaxPricePct()), function(t)
				if not ns.SetMaxPricePct(t) then ns.Print("Max AH price: a percent from " .. range .. ", e.g. 120") end
			end)
		end }
	items[#items + 1] = { header = "Buying" }
	items[#items + 1] = toggleRow("Hold flips and gear snipes", ns.HoldsOn(), "Buys that can sit for days before they sell",
		function() s.holds = not ns.HoldsOn(); if ns.AHInvalidate then ns.AHInvalidate("flip") end end)
	items[#items + 1] = { header = "Panels and tooltips" }
	items[#items + 1] = toggleRow("AH panel", s.ahPanel ~= false, "Opens beside the auction house",
		function() s.ahPanel = s.ahPanel == false end)
	items[#items + 1] = toggleRow("Vendor panel", s.vendorPanel ~= false, "Opens beside merchants",
		function() s.vendorPanel = s.vendorPanel == false end)
	items[#items + 1] = toggleRow("Mail panel", s.mailPanel ~= false, "Opens beside the mailbox: collect and send, one mail per click",
		function() s.mailPanel = s.mailPanel == false end)
	-- (ProfCoach.lua, 2026-12-07)
	items[#items + 1] = toggleRow("Profession panel", s.profCoach ~= false, "Opens beside a profession window: what to make next",
		function() s.profCoach = s.profCoach == false; if ns.ProfCoachRefresh then ns.ProfCoachRefresh() end end)
	items[#items + 1] = toggleRow("Tooltip lines", s.tooltip ~= false, "Market, post-at-least and your sales on item tooltips",
		function() s.tooltip = not (s.tooltip ~= false) end)
	-- (Gold.lua's chat lines, 2026-11-29)
	items[#items + 1] = toggleRow("Worth keeping", s.lootAlerts ~= false, "A chat line when you loot something that sells well on the AH",
		function() s.lootAlerts = s.lootAlerts == false end)
	items[#items + 1] = toggleRow("Last session at login", s.lastSession ~= false, "A chat line on what your last session earned",
		function() s.lastSession = s.lastSession == false end)
	-- (Fun.lua, 2026-11-30)
	items[#items + 1] = toggleRow("Daily bounty", s.bounty ~= false, "A small gold challenge each day, with a streak",
		function() s.bounty = s.bounty == false end)
	items[#items + 1] = toggleRow("Gold race in a party", s.goldRace ~= false, "In a party, what each of you earns this " ..
		"session goes to the others' Goldfang (the game's addon messages) and the guide box shows who's ahead",
		function() s.goldRace = s.goldRace == false end)
	items[#items + 1] = toggleRow("Guild goals", s.guildGoals ~= false, "One goal a week for your guild: your part " ..
		"this week (gold earned out in the world, times gathered or auctions sold) goes to guild members with Goldfang " ..
		"(the game's addon messages), and theirs to you", function() s.guildGoals = s.guildGoals == false end)
	items[#items + 1] = toggleRow("Show my title to the party", s.partyTitle ~= false, "Party members with Goldfang see " ..
		"your merchant title and ranked tier on your tooltip, and you see theirs (the game's addon messages)",
		function() s.partyTitle = s.partyTitle == false end)
	-- (the leaderboard on goldfang.gg, Fun.lua: opt in, per character, 2026-11-30)
	local board = ns.Board and ns.Board() or nil
	items[#items + 1] = toggleRow("Leaderboard on goldfang.gg", board and board.on or false, "This character's week " ..
		"(gold earned out in the world, gold an hour, bounty streak) on the site's leaderboard, under a name you pick. " ..
		"Needs the companion. Names are reviewed before they show", function()
			local on = not (board and board.on)
			ns.SetBoard(on)
			if on and not (board and board.name) then
				ns.Prompt("Your leaderboard name (3 to 16 A to Z letters, numbers or spaces):", "", function(t)
					if t and t ~= "" then ns.SetBoardName(t) end
				end)
			end
		end)
	if board and board.on then
		items[#items + 1] = { title = "Leaderboard name", sub = (board.name or "none yet: you show as \"A player\"") ..
			" · reviewed before it shows", click = "Click: change it.", onClick = function()
				ns.Prompt("Your leaderboard name (3 to 16 A to Z letters, numbers or spaces):", board.name or "", function(t)
					if t and t ~= "" then ns.SetBoardName(t) end
					if ns.RefreshDetails then ns.RefreshDetails() end
				end)
			end }
	end
	-- (Gold.lua's undercut check, 2026-11-30)
	items[#items + 1] = toggleRow("Undercut alerts", s.undercutAlerts ~= false, "A chat line at login when someone has " ..
		"listed under your auctions (from your scans or the companion's hourly prices)",
		function() s.undercutAlerts = s.undercutAlerts == false end)
	return items
end

-- Characters: which of yours are banks
local function characterItems()
	local items = {}
	items[#items + 1] = { header = "Bank and alts", note = "a bank never levels: no leveling or training steps" }
	for _, name in ipairs(characters()) do
		local bank = ns.IsBank(name)
		items[#items + 1] = { title = name, sub = bank and "Bank" or "Plays and levels", pill = bank and "bank" or "player",
			pillStyle = bank and "info" or "mute", click = "Click: make it " .. (bank and "a playing character." or "a bank."),
			onClick = function() ns.SetBank(name, not bank) end }
	end
	return items
end

-- Display: what's on screen and on the maps, and how big
local function displayItems()
	local items, s = {}, ns.db.settings
	items[#items + 1] = { header = "Display" }
	items[#items + 1] = toggleRow("Guide box", s.questTracker ~= false, "Your current step, what's next, and your level and quest log, always on screen",
		function() s.questTracker = s.questTracker == false; if ns.RefreshTracker then ns.RefreshTracker() end end)
	items[#items + 1] = toggleRow("Fade the guide box in combat", s.nextFade ~= false, "It fades while you fight and comes " ..
		"back when the fight ends or you point at it. Never at a spot where the item button glows",
		function() s.nextFade = s.nextFade == false; if ns.NextFadeUpdate then ns.NextFadeUpdate() end end)
	-- (the arrow and the map's lines and pins are the guide's: Goldfang Guide)
	local guided = ns.HasGuide
	items[#items + 1] = guided and toggleRow("Arrow", s.arrow ~= false, "On screen, pointing at the guide's step, with how far it is",
		function() s.arrow = s.arrow == false; if ns.GuideChanged then ns.GuideChanged() end end) or nil
	items[#items + 1] = toggleRow("Bags row always", s.bagsRow == true, "The guide box's row for the least valuable thing in " ..
		"your bags (click sells it at a vendor): always, not only when your bags are nearly full",
		function() s.bagsRow = not s.bagsRow or nil; if ns.RefreshTracker then ns.RefreshTracker() end end)
	items[#items + 1] = toggleRow("Trophies and jackpots", s.fun ~= false, "A card at the top of the screen when you earn " ..
		"a trophy, finish a bounty or loot something worth a lot (the chat line stays)",
		function() s.fun = s.fun == false end)
	local sc = s.scale or 1
	items[#items + 1] = { title = "Size", sub = "The guide box, arrow, buttons and windows together (Ctrl + mouse wheel over a window for any size)",
		pill = string.format("%d%%", math.floor(sc * 100 + 0.5)), pillStyle = "mute", click = "Click: the next size.",
		onClick = function()
			local nxt = ns.SCALES[1]
			for _, v in ipairs(ns.SCALES) do if v > sc + 0.001 then nxt = v break end end
			ns.SetScale(nxt)
			if ns.RefreshPlan then ns.RefreshPlan() end
		end }
	items[#items + 1] = toggleRow("Minimap button", not (s.minimapButton and s.minimapButton.hide), "Goldfang's icon on " ..
		"the minimap's edge: click for Details, right-click for Settings, drag to move it", function()
			if ns.SetMinimapButton then ns.SetMinimapButton(s.minimapButton and s.minimapButton.hide or false) end
		end)
	if not guided then return items end
	items[#items + 1] = toggleRow("Route on the map", s.routeLines ~= false, "The guide's next steps as a numbered line " ..
		"on the world map (along the ways you've walked, once Goldfang has learned them), and where the current step's " ..
		"objectives are, shaded", function()
			s.routeLines = s.routeLines == false
			if ns.RefreshPins then ns.RefreshPins() end
		end)
	items[#items + 1] = toggleRow("Map pins", s.mapPins ~= false, "Quest givers, objectives and turn-ins on the world map",
		function() s.mapPins = s.mapPins == false; if ns.RefreshPins then ns.RefreshPins() end end)
	items[#items + 1] = toggleRow("Minimap pins", s.minimapPins ~= false, "The same around you on the minimap",
		function() s.minimapPins = s.minimapPins == false; if ns.RefreshPins then ns.RefreshPins() end end)
	return items
end

-- Help (2026-12-03, the owner: "i dont expect many users to use commands at all the ui needs to be good and clear";
-- "do the gold side too"): what /gf bug, check, new, tour and learned did, as rows to click
local function helpItems()
	local items = { { header = "Help" } }
	items[#items + 1] = { title = "Report a bug or an idea", sub = "Tell us what went wrong, or what would help: no names sent",
		icon = "Interface\\Icons\\INV_Misc_Note_01", click = "Click: the report form.",
		onClick = function() if ns.ReportOpen then ns.ReportOpen("bug") end end }
	items[#items + 1] = { title = "Check everything works", sub = "Tests every feature on this game client; the result is in chat",
		icon = "Interface\\Icons\\INV_Misc_Spyglass_02", click = "Click: run the check.",
		onClick = function() if ns.PrintSelfCheck then ns.PrintSelfCheck() end end }
	items[#items + 1] = { title = "What's new", sub = "The latest changes", icon = "Interface\\Icons\\INV_Misc_Book_11",
		click = "Click: show them.", onClick = function() if ns.WhatsNewOpen then ns.WhatsNewOpen(true) end end }
	items[#items + 1] = { title = "The tour", sub = "Where things are, in four steps", icon = "Interface\\Icons\\INV_Misc_Map_01",
		click = "Click: show it again.", onClick = function() if ns.Tour then ns.Tour() end end }
	-- (Speed.lua, 2026-12-06: Goldfang times its own work; anything over 5 ms at a time is listed)
	items[#items + 1] = { title = "Speed: Goldfang's slow moments", sub = "Anything Goldfang took over 5 ms to do, and when",
		icon = "Interface\\Icons\\INV_Misc_PocketWatch_02", click = "Click: show them.",
		onClick = function() if ns.ShowDetails then ns.ShowDetails("speed") end end }
	if ns.LearnReport then
		items[#items + 1] = { title = "What Goldfang has learned", sub = "From your play: paths, mobs, quest times; the result is in chat",
			icon = "Interface\\Icons\\INV_Misc_PocketWatch_01", click = "Click: show it.", onClick = function() ns.LearnReport() end }
	end
	return items
end

local BUILD = { goal = goalItems, guide = guideItems, quests = questItems, money = moneyItems, characters = characterItems,
	display = displayItems, help = helpItems }

-- one category's rows (cat: a key of ns.SETTINGS), or every category's in order (nil)
local function settingsItems(me, cat)
	if cat then return BUILD[cat] and BUILD[cat](me) or {} end
	local items = {}
	for _, c in ipairs(ns.SETTINGS) do
		for _, d in ipairs(BUILD[c.key](me)) do items[#items + 1] = d end
	end
	return items
end

function ns.SettingsItems(cat, me)
	return settingsItems(me or (ns.PlayerName and ns.PlayerName()), cat)
end

P.settingsItems = settingsItems
