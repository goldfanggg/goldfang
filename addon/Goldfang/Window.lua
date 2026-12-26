-- Today and Plan, and the builders behind the views. 2026-12-03 (the owner: "I don't like that the transition from next
-- to plan is via 'open', and that from plan to get back to it you need to go via the minimize button... I feel like
-- plan is details as it's a more detailed version of Next"; then "Yes, two layers"): two layers now, the Next box
-- (Tracker.lua, always on screen) and the Details window (Details.lua), whose first pages are Today and Plan. This
-- window, opened in place of the Next box and folded back into it, is gone; everything that opened it opens Details.
local _, ns = ...
local P = ns.P
local num, have, name, splitStep, stepClick, todayFull, fillCard, routeItems, smithingItems, marketItems, flipsItems, altsItems, statsItems, weekItems = P.num, P.have, P.name, P.splitStep, P.stepClick, P.todayFull, P.fillCard, P.routeItems, P.smithingItems, P.marketItems, P.flipsItems, P.altsItems, P.statsItems, P.weekItems
local function win()
	ns.db.settings.window = ns.db.settings.window or {}
	return ns.db.settings.window
end

-- 2026-11-22: the window had a scale of its own (window.scale, from the old /gf scale and Ctrl+wheel) that
-- ns.ApplyScale reset to Settings > Size, and opening/folding at the Next box's corner converted with it, so the
-- window landed off the corner when Size wasn't 100%. One size now: Settings > Size (ns.db.settings.scale).
local function size()
	return ns.db.settings.scale or 1
end

function ns.SetPlanScale(v)   -- Ctrl+wheel over the window: Settings > Size, for everything
	ns.SetScale(v)
	return size()
end

-- the old tab names and where they live now (the Details window's sections)
local DETAIL = { gold = "gold", route = "route", quests = "quests", smithing = "crafting", crafting = "crafting", market = "market",
	flips = "flips", alts = "characters", characters = "characters", week = "review", stats = "review", review = "review" }

-- Settings: the Details window's Settings section (ns.ShowSettings), at a category with "settings_<key>"
local function settingsCat(which)
	if which == "settings" then return true, nil end
	local cat = type(which) == "string" and which:match("^settings_(.+)")
	return cat ~= nil, cat
end

function ns.PlanTabIs(which)
	local isSet, cat = settingsCat(which)
	if isSet then return ns.SettingsShown and ns.SettingsShown(cat) or false end
	return ns.DetailsIs and ns.DetailsIs(DETAIL[which] or which) or false
end

-- a view by its old name: Today and Plan are Details' first pages, the rest its sections, Settings its categories
function ns.PlanTab(which)
	local isSet, cat = settingsCat(which)
	ns.lastView = "details"
	if isSet then
		if ns.ShowSettings then ns.ShowSettings(cat) end
		return
	end
	if ns.ShowDetails then ns.ShowDetails(DETAIL[which] or ((which == "plan" or which == "today") and which) or "today") end
end

-- the goal card on the Today tab: gold and level progress, the route in one line
function ns.BuildTodayCard(parent)   -- (Details.lua puts it at the top of Today)
	local UI = ns.UI
	local c = CreateFrame("Frame", nil, parent)
	c:SetHeight(96)
	local name = c:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	name:SetPoint("TOPLEFT", 10, -8)
	local gold = c:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
	gold:SetPoint("TOPRIGHT", -10, -8)
	local bar = UI.ProgressBar(c, 8)
	bar:SetPoint("TOPLEFT", 10, -28)
	bar:SetPoint("TOPRIGHT", -10, -28)
	local lvl = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	lvl:SetPoint("TOPLEFT", 10, -42)
	lvl:SetTextColor(0.62, 0.62, 0.60)
	local right = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	right:SetPoint("TOPRIGHT", -10, -42)
	right:SetTextColor(0.62, 0.62, 0.60)
	local lbar = UI.ProgressBar(c, 5, { 0.50, 0.47, 0.87 })
	lbar:SetPoint("TOPLEFT", 10, -58)
	lbar:SetPoint("TOPRIGHT", -10, -58)
	local route = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	route:SetPoint("TOPLEFT", 10, -70)
	route:SetPoint("RIGHT", -10, 0)
	route:SetJustifyH("LEFT")
	route:SetWordWrap(true)
	local rule = c:CreateTexture(nil, "BORDER")
	rule:SetColorTexture(1, 1, 1, 0.06)
	rule:SetHeight(1)
	rule:SetPoint("BOTTOMLEFT", 6, 0)
	rule:SetPoint("BOTTOMRIGHT", -6, 0)
	c.name, c.gold, c.bar, c.lvl, c.right, c.lbar, c.route = name, gold, bar, lvl, right, lbar, route
	return c
end

-- sections of a builder's list: {header = d or nil, items = {...}} in order (rows before the first header: header nil)
function ns.SplitSections(items)
	local out, cur = {}, { items = {} }
	out[1] = cur
	for _, d in ipairs(items or {}) do
		if d.header then
			cur = { header = d, items = { d } }
			out[#out + 1] = cur
		else
			cur.items[#cur.items + 1] = d
		end
	end
	return out
end

-- the sections whose header starts with one of `names` (nil: every section, minus `except`), keeping `max` rows each
function ns.PickSections(items, names, except, max)
	local out = {}
	for _, s in ipairs(ns.SplitSections(items)) do
		local h = s.header and s.header.header or ""
		local function match(list)
			for _, n in ipairs(list or {}) do if h:sub(1, #n) == n then return true end end
			return false
		end
		if s.header and ((names and match(names)) or (not names and not match(except))) then
			local rows = 0
			for _, d in ipairs(s.items) do
				if d.header or d.text or d.chart then
					out[#out + 1] = d
				elseif not max or rows < max then
					rows = rows + 1
					out[#out + 1] = d
				end
			end
		end
	end
	return out
end

-- the Plan tab: the route to your goal in brief, the best quests here, the next stretch of your crafting
local function planItems(me, money)
	local items = {}
	local function add(list) for _, d in ipairs(list) do items[#items + 1] = d end end
	local route = routeItems(me)
	-- (2026-12-10, docs/ui-review-plan.md step 4: your goal's tiles and bar first, as on Where gold pays; the five best
	-- quests here, a table)
	-- (Plan is your goal and the way there; what each way of playing pays is Where gold pays: 2026-12-11, the owner:
	-- "plan and where gold pays seem very similar")
	for i, s in ipairs(ns.SplitSections(route)) do
		if (i == 1 and s.items[1] and s.items[1].tiles) or (s.header and s.header.part == "goal") then add(s.items) end
	end
	-- (a character the companion hasn't planned yet: your goal's own figures, as without it. 2026-12-22, the product
	-- review: a second character's Plan was "Nothing here yet.")
	local a = P.adviceFor(me)
	if not (a and a.goal) and ns.AddonOnlyGoalRows and not (ns.IsBank and ns.IsBank(me)) then
		ns.AddonOnlyGoalRows(items, me)
		items[#items + 1] = { text = "|cff8d8b85The Goldfang companion hasn't planned this character yet. It adds the steps " ..
			"after you've played it for a while and logged out.|r" }
	end
	-- the quests here and the next crafting step, a line each that opens their page (2026-12-11, the cross-check: Plan
	-- copied Quest search's top five, whose clicks then swapped the page for one quest's detail, and Professions' next
	-- crafting step)
	local links = {}
	if ns.QuestItems then
		local head, n, top = nil, 0, nil
		for _, d in ipairs(ns.PickSections(ns.QuestItems(me), { "Available here" })) do
			if d.header then head = d end
			if d.table then
				n = #d.table.rows
				local r = d.table.rows[1]
				top = r and r.cells and r.cells[2]
			end
		end
		if head and n > 0 then
			links[#links + 1] = { title = string.format("%d quest%s to pick up here", n, n == 1 and "" or "s"),
				sub = top and string.format("First: %s (%s)", ns.UI.Plain(tostring(top)), (head.note or ""):match("[^,]*$"):gsub("^%s+", "")) or head.note, icon = "Interface\\Icons\\INV_Misc_Note_02",
				click = "Click: Details > Quest search.", onClick = function()
					ns.questPick, ns.questSearch = nil, nil
					if ns.ShowDetails then ns.ShowDetails("quests") end
				end }
		end
	end
	for _, d in ipairs(ns.PickSections(smithingItems(me), { "Next:" })) do
		if d.header then
			links[#links + 1] = { title = (d.prof or "Crafting") .. d.header:gsub("^Next", " next"), sub = d.note,
				icon = "Interface\\Icons\\Trade_BlackSmithing", click = "Click: Details > Professions > Crafting.",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("crafting") end end }
			break
		end
	end
	if #links > 0 then
		items[#items + 1] = { header = "On the way", note = "each opens its own page" }
		add(links)
	end
	return items   -- (a page of Details now: the rest is in the sidebar beside it)
end

local BUILDERS = { route = routeItems, market = marketItems, smithing = smithingItems, flips = flipsItems, alts = P.charactersItems, week = weekItems,
	plan = planItems,
	stats = statsItems,
	quests = function(me) return ns.QuestItems and ns.QuestItems(me) or {} end }

-- anything that changed what the views show: Details draws again if it's open (Today and Plan are in it)
function ns.RefreshPlan()
	if ns.RefreshDetails then ns.RefreshDetails() end
end

-- the old ways in (the Next box's Open, /gf, links): Details, at Today unless a page is asked for
function ns.ExpandNext(tab)
	if not ns.db then return end
	if tab then ns.PlanTab(tab) elseif ns.ShowDetails then ns.ShowDetails("today") end
end

-- the old way out: Details closes (the Next box never left)
function ns.FoldNext()
	if ns.HideDetails then ns.HideDetails() end
end

function ns.TogglePlan()
	if GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown() then ns.FoldNext() else ns.ExpandNext() end
end

local pending = false
function ns.OnBagsChangedUI()
	if pending or not (GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown()) then return end
	pending = true
	C_Timer.After(1, function() pending = false; ns.RefreshPlan() end)
end

function ns.OnMoneyChangedUI()
	ns.OnBagsChangedUI()
end

-- reopen the window as you left it: open, or folded into the Next box (2026-11-25: "Open at login" is gone, it overrode
-- a folded window on every reload)
function ns.OnLogin()
	for _, s in ipairs(ns.DataHealth()) do DEFAULT_CHAT_FRAME:AddMessage("|cffd4af37Goldfang:|r " .. s) end
	-- the first login ever: say where things are and open Details once (2026-11-15 review: a new player only saw the
	-- Next box, with the setup hidden in a closed window)
	local first = ns.db and not ns.db.welcomed
	if first then
		ns.db.welcomed = time()
		DEFAULT_CHAT_FRAME:AddMessage("|cffd4af37Goldfang:|r welcome! The guide box on screen shows your next steps; its " ..
			"Details button opens the rest.")
	end
	-- the old middle window left open (before 2026-12-03): Details at Today instead, once
	local w = ns.db and ns.db.settings.window
	local was = w and w.shown
	if w then w.shown = nil end
	-- (not on a first login any more: the welcome, the two-card tour and the first look are the setup, and Details at
	-- Today was a fourth window over them, ~110 KB built before anyone asked. 2026-12-15, the engagement review's
	-- one-screen setup)
	if ns.db and was then
		ns.ShowDetails("today")
	elseif ns.RestoreDetails then
		ns.RestoreDetails()
	end
end

-- a rank trained (or a skill-up): redraw, so a "Train ..." step you just did drops off without a /reload
local skills = CreateFrame("Frame")
pcall(skills.RegisterEvent, skills, "SKILL_LINES_CHANGED")
skills:SetScript("OnEvent", function() if ns.OnBagsChangedUI then ns.OnBagsChangedUI() end end)

-- for Details.lua and the Next box (Tracker.lua)
ns.Builders = BUILDERS
ns.StepClick = stepClick
ns.SplitStep = splitStep
