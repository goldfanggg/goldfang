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
function ns.TipSeen(key) tips().seen[key] = true end

-- the window is DetailsWindow.lua's, compiled when it's first opened: until then there's none to draw, close or be on
function ns.DetailsIs() return false end
function ns.SettingsShown() return false end
function ns.RefreshDetails() end
function ns.HideDetails() end

-- open again at login if it was open when you logged off or reloaded (2026-11-25 in game, the owner: "I think it should
-- hold the position and view that it had when I logged off /reloaded"), on the section you were on
function ns.RestoreDetails()
	local d = ns.db and ns.db.settings and ns.db.settings.details
	if d and d.shown then ns.ShowDetails() end
end

-- whichever window you (or a test) opened last: its rows
function GoldfangCurrentItems()
	return GoldfangDetailsFrame and GoldfangDetailsFrame.items
end
