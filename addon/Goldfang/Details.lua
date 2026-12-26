-- Goldfang Details (2026-11-15 layout: "a bigger view that's the more detailed breakdown"): one window with a sidebar
-- of sections, each built from the same lists the old tabs had, regrouped. Since 2026-12-03 (the owner: "plan is
-- details as it's a more detailed version of Next"; "Yes, two layers") it's the only window: the Next box's Details
-- button opens it at Today, and Today and Plan are its first pages:
--   Today       your gold first (this session, mount money, the next quick win), your goal, your characters' errands
--   Plan        the route to your goal in brief, the best quests here, the next stretch of your crafting
--   Guide       the levelling guide step by step: next, this zone, the route's zones (Guide.lua)
--   Gold        got an hour?, your mount money, gathering that pays, selling, what's cheap now (Gold.lua, 2026-11-29)
--   Dungeons    each dungeon's quests and the levels it's worth most at; plan a run (Dungeons.lua)
--   Class quests your class's quests on the route and where you are with each; do them first (Classes.lua)
--   Events      each world event's quests and when it usually runs; follow its guide (Events.lua)
--   Reputation  each faction's quests still to do and its repeatable turn-ins; plan one (Reps.lua)
--   Professions your ranks, the next to train, where to level gathering (Professions.lua)
--   Route       your rates, questing by gold, mob farms, worth trying, your zones
--   Quests      available here and elsewhere, search, a quest's detail
--   Crafting    the whole climb and what it earns, plus crafts for each character and the shopping list (from Market)
--   Market      best ways to make gold now, best gold for your time, raid prep, flags, price movers (from Stats)
--   Flips       AH, hold and vendor flips, and did they pay
--   Characters  each character's errands, gold and what they hold
--   Review      this week, then the gold chart, ledger, profit, selling, sessions, gathering, crafting margins
-- and under them Settings, by category (Settings.lua's ns.SETTINGS: Goal, Levelling guide, Quests and party, Money and
-- AH, Characters, Display), each its own entry "settings_<key>" (2026-11-27, the owner: "I feel like 'settings' should
-- be part of details"; it was a tab of the main window)
local _, ns = ...

local W, H, SIDE, TITLE_H = 760, 600, 130, 24   -- (600: Today and Plan, then Settings > Help, in the sidebar; 2026-12-03)
local ROW, HEAD = 18, 22   -- (a sidebar button's height, a group heading's: all of it in 600 since the groups, 2026-12-10)

-- the sidebar, in groups under a small gold heading (2026-12-10, the owner: "just looks like a mass of options"; it was
-- one list of 18, the gold and leveling pages mixed): Today and Plan, then Gold, Leveling (the guide's pages, and the
-- quest search), You, then Settings. A group with nothing shown has no heading
local SECTIONS = {
	{ key = "today", label = "Today" },
	{ key = "plan", label = "Plan" },
	{ key = "gold", label = "Gold", group = "Gold" },
	{ key = "market", label = "Market", group = "Gold" },
	{ key = "flips", label = "Flips", group = "Gold" },
	-- (Professions has Crafting as a tab since 2026-12-11: they both showed your rank and the next trainer)
	{ key = "professions", label = "Professions", group = "Gold" },
	{ key = "route", label = "Where gold pays", group = "Gold" },   -- (your rates, questing by gold, mob farms: it was "Route")
	{ key = "farming", label = "Your farming", group = "Gold" },   -- (your kills, drops and farm sessions: FarmPage.lua, 2026-12-26)
	{ key = "guide", label = "Guide", guide = true, group = "Leveling" },
	{ key = "quests", label = "Quest search", group = "Leveling" },
	{ key = "dungeons", label = "Dungeons", guide = true, group = "Leveling" },
	{ key = "classquests", label = "Class quests", guide = true, group = "Leveling" },
	{ key = "events", label = "Events", guide = true, group = "Leveling" },
	{ key = "reputation", label = "Reputation", guide = true, group = "Leveling" },
	{ key = "review", label = "Review", group = "You" },
	{ key = "characters", label = "Characters", group = "You" },
	{ key = "trophies", label = "Trophies", group = "You" },
	{ key = "hoard", label = "Hoard", group = "You" },
	-- (Speed.lua: Goldfang's own slow moments, 2026-12-06; opened from Settings > Help, a button less at login)
	{ key = "speed", label = "Speed", hidden = true },
}

-- (guide: Goldfang Guide's, shown only when it's loaded. 2026-11-29, the split)
local function shown(sec) return not sec.hidden and (not sec.guide or ns.HasGuide) end
local GUIDE_ONLY = {}
for _, s in ipairs(SECTIONS) do if s.guide then GUIDE_ONLY[s.key] = true end end

-- (Market's sections shown on other pages: crafting's on Professions, other characters' on Characters; 2026-12-11,
-- the cross-check: the alts' mail for your crafts goes with the crafts)
local MARKET_ELSEWHERE = { "Crafts for", "Shopping list", "Mail to", "Other characters" }
-- Professions' parts as tabs (2026-12-11)
local PROF_TABS = { { key = "yours", label = "Your professions" }, { key = "crafting", label = "Crafting" },
	{ key = "notes", label = "Notes and margins" } }
-- Market's parts as tabs (2026-12-10, docs/ui-review-plan.md step 3: it was 97 rows in one scroll)
-- (Raids and Movers: Now's parts went to Gold, Where gold pays, Professions and Movers on 2026-12-11, the cross-check)
local MARKET_TABS = { { key = "raids", label = "Raids" }, { key = "movers", label = "Movers" } }
local MARKET_TAB_OF = { ["Raid prep"] = "raids", ["Moves"] = "raids", ["What you supply"] = "raids", ["Raid consumables"] = "raids",
	["Price movers"] = "movers", ["Your items on the move"] = "movers" }

-- a page whose parts are tabs, one shown at a time (Review's shape, Review.lua; Market): the sections in `all` go to
-- the tab their header names in tabOf, else the first tab; the tab picked is kept per page. "all" as the kept tab shows
-- every part at once (the tests read whole pages)
function ns.TabbedPage(key, all, tabs, tabOf, lead)
	local d = ns.db.settings.details or {}
	ns.db.settings.details = d
	d.tabs = d.tabs or {}
	local parts, order, cur = {}, {}, tabs[1].key
	for _, s in ipairs(ns.SplitSections(all)) do
		if s.header then cur = s.header.part or tabOf[s.header.header] or tabs[1].key end
		if #s.items > 0 then
			if not parts[cur] then parts[cur] = {}; order[#order + 1] = cur end
			for _, x in ipairs(s.items) do parts[cur][#parts[cur] + 1] = x end
		end
	end
	local shown = {}
	for _, t in ipairs(tabs) do if parts[t.key] then shown[#shown + 1] = t end end
	local active = d.tabs[key] or (shown[1] and shown[1].key)
	local out = {}
	if active == "all" then
		for _, k in ipairs(order) do for _, x in ipairs(parts[k]) do out[#out + 1] = x end end
		return out
	end
	if not parts[active] then active = shown[1] and shown[1].key end
	if lead then out[#out + 1] = { text = "|cff8d8b85" .. lead .. "|r", lead = true } end
	if #shown > 1 then
		out[#out + 1] = { tabs = shown, active = active, onPick = function(k)
			d.tabs[key] = k
			if ns.RefreshDetails then ns.RefreshDetails() end
		end }
	end
	for _, x in ipairs(active and parts[active] or {}) do out[#out + 1] = x end
	return out
end
local STATS_ELSEWHERE = { "What you hold", "Your most valuable goods", "Price movers", "Crafting margins" }

local function concat(...)
	local out = {}
	for _, list in ipairs({ ... }) do
		for _, d in ipairs(list or {}) do out[#out + 1] = d end
	end
	return out
end

-- a Settings category's key ("settings_goal": "goal"), or nil
local function settingsKey(key)
	return type(key) == "string" and key:match("^settings_(.+)") or nil
end

-- the items of one section
local function sectionItems(key, me, money)
	local cat = settingsKey(key)
	if cat then return ns.SettingsItems and ns.SettingsItems(cat, me) or {} end   -- (works without the companion)
	local B = ns.Builders or {}
	local function run(name) return B[name] and B[name](me, money) or {} end
	-- Today and Plan (Window.lua's builders; without the companion, what works on its own: AddonOnly.lua)
	if key == "today" or key == "plan" then
		if not (ns.data and ns.data.plan) then
			return key == "plan" and (ns.AddonOnlyPlan and ns.AddonOnlyPlan(me) or {}) or (ns.AddonOnlyToday and ns.AddonOnlyToday(me) or {})
		end
		-- (the model Today is built from. After a guide pass the guide box's own, worked out at most every few seconds: on
		-- the move with the window open it was made again each pass. 2026-12-23, the speed check)
		if ns.SummaryText and not (ns.detailsKeep and ns.PlanKept and ns.PlanKept(me)) then ns.SummaryText(me, money) end
		if key == "today" then return ns.P and ns.P.todayFull and ns.P.todayFull(me) or {} end
		return run("plan")
	end
	if key == "guide" then return ns.GuideItems and ns.GuideItems() or {} end   -- (works without the companion)
	if key == "dungeons" then return ns.DungeonItems and ns.DungeonItems() or {} end
	if key == "classquests" then return ns.ClassQuestItems and ns.ClassQuestItems() or {} end
	if key == "events" then return ns.EventItems and ns.EventItems() or {} end
	if key == "reputation" then return ns.RepItems and ns.RepItems() or {} end
	-- Professions (2026-12-11, the owner: "any other menu items very similar?": Professions and Crafting both showed your
	-- rank and the next trainer): your professions, then Crafting (the climb, what it earns, crafts for you, the shopping
	-- list) and Notes and margins, as tabs
	if key == "professions" then
		local function part(list, p, head)
			if list[1] and not list[1].header then table.insert(list, 1, { header = head }) end
			for _, d in ipairs(list) do if d.header then d.part = p end end
			return list
		end
		local yours = part(ns.ProfessionItems and ns.ProfessionItems() or {}, "yours", "Professions")
		local craft, notes = {}, {}
		if ns.data and ns.data.plan then
			local market, stats = run("market"), run("stats")
			craft = concat(run("smithing"), ns.PickSections(market, { "Crafts for", "Shopping list", "Mail to" }))
			notes = concat(ns.CraftNoteItems and ns.CraftNoteItems() or {}, ns.PickSections(stats, { "Crafting margins" }))
		else
			craft = ns.NeedsCompanion("crafting")
		end
		return ns.TabbedPage("professions", concat(yours, part(craft, "crafting", "Crafting"), part(notes, "notes", "Crafting notes")),
			PROF_TABS, {}, "Your professions: where to level them, what to make, and what it earns.")
	end
	if key == "gold" then
		-- (today's steps lead it since 2026-12-11: their model, when the guide box hasn't built it yet)
		if ns.data and ns.data.plan and ns.SummaryText and not ns.summaryModel then pcall(ns.SummaryText, me, money) end
		return ns.GoldItems and ns.GoldItems() or {}
	end
	if key == "farming" then return ns.FarmItems and ns.FarmItems() or {} end
	if key == "hoard" then return ns.HoardItems and ns.HoardItems() or {} end   -- (Hoard.lua, 2026-12-10)
	if key == "trophies" then return ns.TrophyItems and ns.TrophyItems() or {} end   -- (Fun.lua, 2026-11-30)   -- (Gold.lua; works without the companion)
	if key == "speed" then return ns.SpeedPart and ns.SpeedPart("show").items() or {} end   -- (Speed.lua, 2026-12-06)
	if not (ns.data and ns.data.plan) then   -- Goldfang on its own: the quest database works; the rest says what it needs
		if key == "quests" then return ns.QuestItems and ns.QuestItems(me) or {} end
		-- (what of these pages works on its own: Where gold pays' gathering and farms, where your characters are listed)
		if key == "route" and ns.AddonOnlyWhereGoldPays then return ns.AddonOnlyWhereGoldPays(me) end
		if key == "characters" and ns.AddonOnlyCharacters then return ns.AddonOnlyCharacters(me) end
		return ns.NeedsCompanion(key)
	end
	local pick = ns.PickSections
	if key == "route" then
		-- (the gathering and farms too, since 2026-12-11: they were on Gold and Market as well)
		return ns.WhereGoldPays(concat(run("route"), ns.GatherItems and ns.GatherItems() or {},
			ns.BestGoldForTimeItems and ns.BestGoldForTimeItems(me) or {}))
	end
	if key == "quests" then return ns.QuestItems and ns.QuestItems(me) or {} end
	if key == "flips" then return run("flips") end
	local market = (key == "market" or key == "characters") and run("market") or {}
	local stats = (key == "market" or key == "characters" or key == "review") and run("stats") or {}
	if key == "market" then
		-- market's own rows before its first header, then its sections, then the price movers
		local first = ns.SplitSections(market)[1]
		local all = concat(first and first.items or {}, pick(market, nil, MARKET_ELSEWHERE), pick(stats, { "Price movers" }))
		return ns.TabbedPage("market", all, MARKET_TABS, MARKET_TAB_OF,
			"What the auction house is doing, and what it means for what you hold.")
	elseif key == "characters" then
		return concat(ns.OwnedItems and ns.OwnedItems() or {}, run("alts"), pick(market, { "Other characters" }), pick(stats, { "What you hold", "Your most valuable goods" }))
	elseif key == "review" then
		local all = concat(run("week"), ns.ScorecardItems and ns.ScorecardItems(ns.PlayerName()) or {}, pick(stats, nil, STATS_ELSEWHERE))
		return ns.ReviewPage and ns.ReviewPage(all) or all   -- (tiles and tabs, 2026-12-10: Review.lua)
	end
	return {}
end

-- what an empty section says (a first run: no characters seen, no prices yet), instead of a blank page
local EMPTY = {
	market = "Nothing here yet: the Market fills in once the Goldfang companion has your auction house's prices.",
	characters = "Nothing here yet: log in on each of your characters once so Goldfang can see them.",
	crafting = "Nothing here yet: learn a crafting profession, then the companion works out what to make.",
	flips = "No flips yet: they need a few days of AH prices.",
	review = "Nothing to review yet: play a session or two first.",
	route = "No route yet: the companion builds it on its next run.",
}

function ns.DetailItems(key, me, money)
	local out = sectionItems(key, me, money)
	if #out == 0 then out = { { text = EMPTY[key] or "Nothing here yet." } } end
	return out
end

-- Where gold pays: what each way of playing pays you an hour (your rates, questing by gold, mob farms), the goal's
-- part being Plan's (2026-12-11, the owner: "plan and where gold pays seem very similar"); the best way as tiles
function ns.WhereGoldPays(route)
	local out, rest = {}, {}
	for i, s in ipairs(ns.SplitSections(route)) do
		local goal = (i == 1 and s.items[1] and (s.items[1].tiles or s.items[1].part == "goal")) or (s.header and s.header.part == "goal")
		if not goal then for _, d in ipairs(s.items) do rest[#rest + 1] = d end end
	end
	local a = ns.P and ns.P.adviceFor and ns.P.adviceFor(ns.PlayerName())
	local rates = a and a.goal and a.goal.rates
	if type(rates) == "table" and #rates > 0 then
		local best, measured = nil, 0
		for _, x in ipairs(rates) do
			if not best or (x.gph or 0) > (best.gph or 0) then best = x end
			if tostring(x.source or ""):find("^measured") then measured = measured + 1 end
		end
		out[#out + 1] = { lead = "What each way of playing pays you an hour, from your own play wherever it can.", tiles = {
			{ label = "Pays best", value = best.label or "?", tip = best.source },
			{ label = "Gold an hour", value = ns.UI.Coin(best.gph or 0, true) .. "/h" },
			{ label = "Measured", value = string.format("%d of %d", measured, #rates),
				tip = "Ways of playing timed from your own play; the rest are estimates until you've done 30 minutes or more of them." },
		} }
	end
	if #rest == 0 then return route end   -- (the empty state: what fills the page, and setting your goal)
	for _, d in ipairs(rest) do out[#out + 1] = d end
	return out
end

-- the section shown when none was picked: Today (it works on its own too)
local function defaultSection() return "today" end
local KNOWN = { crafting = true }   -- (crafting: Professions' Crafting tab, ns.ShowDetails)
for _, s in ipairs(SECTIONS) do KNOWN[s.key] = true end

local frame

local function settings()
	ns.db.settings.details = ns.db.settings.details or {}
	return ns.db.settings.details
end

local function Build()
	local UI = ns.UI
	frame = CreateFrame("Frame", "GoldfangDetailsFrame", UIParent, "BackdropTemplate")
	frame:SetSize(W, H)
	frame:SetFrameStrata("MEDIUM")
	frame:SetToplevel(true)   -- (in front when clicked, as a whole: the main window's rows drew through it, 2026-11-25)
	frame:SetMovable(true)
	frame:SetClampedToScreen(true)
	frame:EnableMouse(true)
	UI.Flat(frame)
	local s = settings()
	frame:SetPoint(s.point or "CENTER", UIParent, s.rel or "CENTER", s.x or 0, s.y or 0)
	local bar = UI.TitleBar(frame, "Goldfang Details", function()
		local p, _, rel, x, y = frame:GetPoint(1)
		local st = settings()
		st.point, st.rel, st.x, st.y = p, rel, x, y
	end, true)
	frame.title, frame.titleBar = bar.title, bar
	local close = UI.TextButton(bar, "x", function() settings().shown = nil; frame:Hide() end)
	close:SetPoint("RIGHT", -2, 0)
	frame.closeButton = close
	-- report a bug, a route oddity or an idea (Report.lua, 2026-11-28)
	local report = UI.TextButton(bar, "Report", function() if ns.ReportOpen then ns.ReportOpen("bug") end end)
	report:SetPoint("RIGHT", close, "LEFT", -6, 0)
	frame.reportButton = report
	-- the guide box back, while it's hidden (2026-12-14): shown by ns.RefreshDetails
	local box = UI.TextButton(bar, "Guide box", function() if ns.ShowGuideBox then ns.ShowGuideBox(true) end end)
	box:SetPoint("RIGHT", report, "LEFT", -6, 0)
	box:Hide()
	frame.boxButton = box

	-- the sidebar
	local side = CreateFrame("Frame", nil, frame)
	side:SetPoint("TOPLEFT", 1, -(TITLE_H + 1))
	side:SetPoint("BOTTOMLEFT", 1, 1)
	side:SetWidth(SIDE)
	local sbg = side:CreateTexture(nil, "BACKGROUND")
	sbg:SetAllPoints()
	sbg:SetColorTexture(0.09, 0.09, 0.10, 1)
	frame.buttons, frame.groupHeads = {}, {}
	local y = -8   -- (from the sidebar's top, down)
	-- a group's heading: gold, small, a faint rule above it
	local function heading(text)
		y = y - 6
		local head = side:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		head:SetPoint("TOPLEFT", 14, y - 4)
		head:SetText(text)
		head:SetTextColor(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3])
		local rule = side:CreateTexture(nil, "BORDER")
		rule:SetColorTexture(1, 1, 1, 0.08)
		rule:SetHeight(1)
		rule:SetPoint("TOPLEFT", 8, y)
		rule:SetPoint("RIGHT", side, "RIGHT", -8, 0)
		y = y - HEAD + 6
		frame.groupHeads[text] = head
		return head
	end
	local function button(key, label)
		local b = UI.TextButton(side, label, function() ns.ShowDetails(key) end)
		b:SetHeight(ROW)
		b:SetPoint("TOPLEFT", 8, y)
		y = y - ROW
		frame.buttons[key] = b
	end
	local group
	for _, sec in ipairs(SECTIONS) do
		if shown(sec) then
			if sec.group and sec.group ~= group then heading(sec.group) end
			group = sec.group
			button(sec.key, sec.label)
		end
	end
	-- Settings: a heading, then its categories
	frame.settingsHead = heading("Settings")
	for _, c in ipairs(ns.SETTINGS or {}) do button("settings_" .. c.key, c.label) end

	-- the content: Today's goal card at the top (Window.lua's), then the rows
	local scroll, child = UI.ScrollArea(frame)
	scroll:SetPoint("TOPLEFT", side, "TOPRIGHT", 4, -4)
	scroll:SetPoint("BOTTOMRIGHT", -2, 4)
	frame.body, frame.child = scroll, child
	if ns.BuildTodayCard then
		frame.card = ns.BuildTodayCard(child)
		frame.card:SetPoint("TOPLEFT")
		frame.card:SetPoint("TOPRIGHT")
		frame.card:Hide()
	end
	local host = CreateFrame("Frame", nil, child)
	host:SetPoint("TOPLEFT")
	host:SetPoint("RIGHT")
	frame.host, frame.list = host, UI.List(host)
	frame:Hide()
	-- (Escape closes it, as the game's own windows close: 2026-12-14, the owner, "I feel like pressing escape when this
	-- window is open should close it". Closed that way, as by its x, it doesn't open again at your next login; not when
	-- the game itself takes it down at a logout or /reload, which reopens it: ns.RestoreDetails)
	if UISpecialFrames then table.insert(UISpecialFrames, "GoldfangDetailsFrame") end
	frame:HookScript("OnHide", function() if ns.db and not ns.loggingOut then settings().shown = nil end end)
end

-- Tips (2026-12-10, the owner: a new player "didn't seem to realize how much extra there was outside of the guide
-- panel, maybe we need to feed users to those earlier on"): once a session, a minute after login, a line in the guide box
-- about one page you haven't opened yet. Opening the page (from it or anywhere) or right-clicking it puts that tip away;
-- after TIPS_MAX sessions with a tip, or with Settings > Help > Tips off, there are none
local TIPS_MAX, TIP_AFTER = 10, 60
local TIPS = {
	{ key = "gold", text = "Got an hour? The Gold page plans the best way to spend it." },
	{ key = "guide", text = "The Guide page lists every step in this zone and the route ahead.", guide = true },
	{ key = "review", text = "The Review page shows where your gold came from this week." },
	{ key = "trophies", text = "Trophies, a daily bounty and your merchant career are on the Trophies page." },
	{ key = "market", text = "The Market page shows which prices are moving and what to post before raid week.", companion = true },
	{ key = "hoard", text = "The Hoard has 799 rare treasures to collect while you play." },
	{ key = "professions", text = "The Professions page shows where to level them, what to make and what it earns." },
	{ key = "settings_goal", text = "Set your own gold goal on the Goal page, and Goldfang plans toward it." },
}
local tipAt, tipNow   -- (this session: when it was first asked, the tip it's showing)
local function tips()
	ns.db.tips = ns.db.tips or { seen = {}, n = 0 }
	ns.db.tips.seen = ns.db.tips.seen or {}
	return ns.db.tips
end
function ns.TipsOn() return ns.db ~= nil and not tips().off end
function ns.SetTips(on) tips().off = not on or nil; tipNow = nil end
function ns.TipRow()
	if not ns.db then return nil end
	local t = tips()
	if t.off then return nil end
	local now = GetTime and GetTime() or 0
	tipAt = tipAt or now
	if now - tipAt < TIP_AFTER then return nil end
	if tipNow and not t.seen[tipNow.key] then return tipNow end
	if tipNow or (t.n or 0) >= TIPS_MAX then return nil end   -- (one a session: this one's done)
	for _, x in ipairs(TIPS) do
		if not t.seen[x.key] and (not x.guide or ns.HasGuide) and (not x.companion or (ns.data and ns.data.plan)) then
			local key = x.key
			tipNow = { key = key, text = x.text,
				open = function() if ns.ShowDetails then ns.ShowDetails(key) end end,
				hide = function() tips().seen[key] = true; if ns.RefreshTracker then ns.RefreshTracker() end end }
			t.n = (t.n or 0) + 1
			return tipNow
		end
	end
	tipNow = false
	return nil
end
ns.TipsReset = function() tipAt, tipNow = nil, nil end   -- (tests)

function ns.DetailsIs(key)
	if key == "crafting" then key = "professions" end   -- (Professions' Crafting tab since 2026-12-11)
	return frame ~= nil and frame:IsShown() and (settings().section or defaultSection()) == key
end

function ns.RefreshDetails()
	if frame and frame.boxButton then frame.boxButton:SetShown(ns.GuideBoxHidden and ns.GuideBoxHidden() or false) end
	if not frame or not frame:IsShown() then return end
	local key = settings().section or defaultSection()
	for k, b in pairs(frame.buttons) do b:SetActive(k == key) end
	local me, money = ns.PlayerName(), GetMoney()
	local label = key
	for _, s in ipairs(SECTIONS) do if s.key == key then label = s.label end end
	local cat = settingsKey(key)
	if cat then label = "Settings: " .. (ns.SettingsLabel and ns.SettingsLabel(cat) or cat) end
	frame.title:SetText("Goldfang Details  |cff8d8b85" .. label .. "|r")
	frame.child:SetWidth(W - SIDE - 10)
	frame.host:SetWidth(W - SIDE - 10)
	frame.items = ns.DetailItems(key, me, money)
	-- Today's goal card (with the companion; Today.lua's fillCard hides it when the guide's on: the goal is a row then)
	local top = 0
	if frame.card then
		if key == "today" and ns.data and ns.data.plan and ns.P and ns.P.fillCard then top = ns.P.fillCard(me) else frame.card:Hide() end
	end
	frame.host:ClearAllPoints()
	frame.host:SetPoint("TOPLEFT", frame.child, "TOPLEFT", 0, -top)
	frame.host:SetPoint("RIGHT", frame.child, "RIGHT")
	local h = frame.list:Set(frame.items)
	frame.child:SetHeight(top + h)
end

-- open the Details window at a section (the last one if none is given)
function ns.ShowDetails(key)
	if not ns.db then return end
	if not frame then Build() end
	if key and not KNOWN[key] and not settingsKey(key) then key = "today" end   -- (an old or unknown page: Today)
	if key == "crafting" then   -- (Professions' Crafting tab since 2026-12-11)
		local d = settings()
		d.tabs = d.tabs or {}
		if d.tabs.professions ~= "all" then d.tabs.professions = "crafting" end
		key = "professions"
	end
	if settings().section == "crafting" then settings().section = "professions" end
	if not KNOWN[settings().section or ""] and not settingsKey(settings().section) then settings().section = nil end
	if key and GUIDE_ONLY[key] and not ns.HasGuide then key = "gold" end   -- (the guide's section, without the guide)
	if not ns.HasGuide and GUIDE_ONLY[settings().section or ""] then settings().section = "gold" end
	if key then
		if key ~= settings().section and frame.body then frame.body:SetVerticalScroll(0) end
		tips().seen[key] = true
		settings().section = key
		if settingsKey(key) then settings().settingsCat = settingsKey(key) end
	end
	ns.lastView = "details"
	settings().shown = true   -- (open again after a reload: ns.RestoreDetails)
	local first = not frame:IsShown()
	frame:Show()
	frame:Raise()
	if first then
		-- beside the Next box (it stays on screen: 2026-12-03), right or else left, while you haven't put this one
		-- somewhere yourself (2026-11-25 in game, the owner: "with 2 panels open they overlap")
		local m = GoldfangTracker
		if not settings().point and m and m:IsShown() and m:GetRight() and m:GetTop() then
			local ms, fs = m:GetEffectiveScale(), frame:GetEffectiveScale()
			local right, left, top = m:GetRight() * ms / fs, m:GetLeft() * ms / fs, m:GetTop() * ms / fs
			local x = right + 8
			if x + frame:GetWidth() > UIParent:GetWidth() * UIParent:GetEffectiveScale() / fs then
				x = math.max(0, left - 8 - frame:GetWidth())
			end
			frame:ClearAllPoints()
			frame:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", x, top)
		end
	end
	ns.RefreshDetails()
end

-- open the Settings (in the sidebar, under the sections) at a category: the one given, else the last you looked at,
-- else Goal. /gf settings, and everything that said "Settings" in the main window
function ns.ShowSettings(cat)
	if not ns.db then return end
	local valid = cat and ns.SettingsLabel and ns.SettingsLabel(cat)
	if not valid then
		cat = settings().settingsCat
		if not (cat and ns.SettingsLabel and ns.SettingsLabel(cat)) then cat = "goal" end
	end
	ns.ShowDetails("settings_" .. cat)
end

-- the Settings are showing (at cat, or at any category)
function ns.SettingsShown(cat)
	if not (frame and frame:IsShown()) then return false end
	local c = settingsKey(settings().section)
	return c ~= nil and (cat == nil or c == cat)
end

-- close it (the old way back to the Next box: ns.FoldNext)
function ns.HideDetails()
	if not frame then return end
	if ns.db then settings().shown = nil end
	frame:Hide()
end

-- open again at login if it was open when you logged off or reloaded (2026-11-25 in game, the owner: "I think it should
-- hold the position and view that it had when I logged off /reloaded"), on the section you were on
function ns.RestoreDetails()
	if ns.db and settings().shown then ns.ShowDetails() end
end

-- whichever window you (or a test) opened last: its rows
function GoldfangCurrentItems()
	return GoldfangDetailsFrame and GoldfangDetailsFrame.items
end
