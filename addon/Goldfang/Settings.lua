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
