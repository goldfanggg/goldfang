-- Reputation (release plan 8c, 2026-11-17): for each faction, the quests that give it (still to do, and what they're
-- worth) and the repeatable turn-ins; plan one and the guide does its quests first while your level fits.
-- Details > Reputation; /gf rep <name>. From Quests.lua's ns.qdb.rep (the quest data's reputation rewards).
local _, ns = ...

-- names when the game doesn't give one (a faction you haven't met yet)
local NAMES = { [21] = "Booty Bay", [47] = "Ironforge", [54] = "Gnomeregan Exiles", [59] = "Thorium Brotherhood",
	[67] = "Horde", [68] = "Undercity", [69] = "Darnassus", [72] = "Stormwind", [76] = "Orgrimmar", [81] = "Thunder Bluff",
	[87] = "Bloodsail Buccaneers", [92] = "Gelkis Clan Centaur", [93] = "Magram Clan Centaur", [169] = "Steamwheedle Cartel",
	[270] = "Zandalar Tribe", [349] = "Ravenholdt", [369] = "Gadgetzan", [469] = "Alliance", [470] = "Ratchet",
	[529] = "Argent Dawn", [530] = "Darkspear Trolls", [576] = "Timbermaw Hold", [577] = "Everlook", [609] = "Cenarion Circle",
	[729] = "Frostwolf Clan", [730] = "Stormpike Guard", [749] = "Hydraxian Waterlords", [809] = "Shen'dralar",
	[909] = "Darkmoon Faire", [910] = "Brood of Nozdormu", [2778] = "Windshapers", [2779] = "High Order",
	[2586] = "Azeroth Commerce Authority", [2587] = "Durotar Supply and Logistics" }
local function plural(n, word) return n .. " " .. word .. (n == 1 and "" or "s") end

local function side() return ns.Side() or "H" end   -- (the Horde's when the game won't say)
local function me() return ns.PlayerName and ns.PlayerName() or "?" end

-- a faction's name and your standing: name, standing label or nil, value into it, its size
function ns.RepStanding(id)
	-- (C_Reputation.GetFactionDataByID: Forever's client has the newer call; the older GetFactionInfoByID is
	-- deprecated, 2026-12-13, the r/wowaddons code audit)
	local d = C_Reputation and C_Reputation.GetFactionDataByID and C_Reputation.GetFactionDataByID(id)
	local name, standing, lo, hi, val
	if type(d) == "table" then
		name, standing, lo, hi, val = d.name, d.reaction, d.currentReactionThreshold, d.nextReactionThreshold, d.currentStanding
	end
	local label = standing and _G["FACTION_STANDING_LABEL" .. standing] or nil
	return name or NAMES[id] or ("Faction " .. id), label, (val and lo) and (val - lo) or nil, (hi and lo) and (hi - lo) or nil
end
-- the faction has a name to show: the game's, or NAMES
local function named(id)
	local d = C_Reputation and C_Reputation.GetFactionDataByID and C_Reputation.GetFactionDataByID(id)
	return (type(d) == "table" and d.name) or NAMES[id]
end

-- { {q, amount, repeat, few}, ... } for a faction (Quests.lua's order: by level)
function ns.RepQuests(id)
	local out = {}
	local raw = ns.qdb and ns.qdb.rep and ns.qdb.rep[side()] and ns.qdb.rep[side()][id]
	for q, r, x, amt in (raw or ""):gmatch("(%d+)(r?)(x?):(%d+)") do
		out[#out + 1] = { q = tonumber(q), amount = tonumber(amt), rep = r == "r", few = x == "x" }
	end
	return out
end

-- a quest of another class or race: never yours. Not the rest of QuestEligible: a chain's later parts still count
local mine = {}   -- (kept: your class and race don't change)
local function yours(q)
	if mine[q] == nil then
		if not ns.QuestClassRaces then return true end
		local cls, races = ns.QuestClassRaces(q)
		mine[q] = (not cls or cls == 0 or ns.ClassIn(cls)) and (not races or races == 0 or ns.RaceIn(races)) and true or false
	end
	return mine[q]
end

-- what's left: your quests not done, their reputation, and the repeatable turn-ins
local function left(id)
	local n, amount, repeats = 0, 0, 0
	for _, x in ipairs(ns.RepQuests(id)) do
		if not x.few or yours(x.q) then   -- (each quest looked up was 4 times the page's work: the data marks the few)
			if x.rep then repeats = repeats + 1
			elseif not (ns.QuestDone and ns.QuestDone(x.q)) then n, amount = n + 1, amount + x.amount end
		end
	end
	return n, amount, repeats
end

function ns.RepPlanned()
	local id = ns.db and ns.db.repPlan and ns.db.repPlan[me()]
	if not id then return nil end
	return { id = id, name = (ns.RepStanding(id)) }
end

function ns.PlanRep(id)
	ns.db.repPlan = ns.db.repPlan or {}
	ns.db.repPlan[me()] = id
	if ns.GuideDecided then ns.GuideDecided() end
	if ns.GuideChanged then ns.GuideChanged() end
end

-- the plan's steps: each quest still to do, accept (if someone gives it), its objectives (if any), hand in
function ns.RepSteps(id)
	local out = {}
	for _, x in ipairs(ns.RepQuests(id)) do
		if not x.rep and not (ns.QuestDone and ns.QuestDone(x.q)) then
			local Q = ns.Quest(x.q)
			if Q then
				if Q.start then out[#out + 1] = { k = "a", q = x.q } end
				local obj = Q.obj
				if obj and ((obj[1] and #obj[1] > 0) or (obj[2] and #obj[2] > 0) or (obj[3] and #obj[3] > 0)) then
					out[#out + 1] = { k = "c", q = x.q }
				end
				out[#out + 1] = { k = "t", q = x.q }
			end
		end
	end
	return out
end

-- Details > Reputation
function ns.RepItems()
	local planned = ns.RepPlanned()
	local rows = {}
	-- (only what has reputation left to give, and a faction with a name: the game's, or NAMES. 2026-12-20, the
	-- addon-only review: a level 1 saw 34 rows, Forever's own factions as "Faction 2827" and "Faction 630: 0 quests
	-- left, 0 reputation"; "yes do both fixes". Planned, it stays whatever)
	for id in pairs(ns.qdb and ns.qdb.rep and ns.qdb.rep[side()] or {}) do
		local n, amount, repeats = left(id)
		local worth = (n > 0 and amount > 0) or repeats > 0
		if (worth and named(id)) or (planned and planned.id == id) then
			rows[#rows + 1] = { id = id, n = n, amount = amount, repeats = repeats }
		end
	end
	table.sort(rows, function(a, b) return a.amount > b.amount end)
	local items = { { header = "Reputation", note = "the quests that give each, still to do; plan one and the guide does them first" } }
	local refresh = function() if ns.RefreshDetails then ns.RefreshDetails() end end
	-- (following, but behind a dungeon run or with none of its quests open: the plan says so, Guide.lua's GuidePlan)
	local waitWhy
	for _, md in ipairs(ns.GuidePlan and ns.GuidePlan().modes or {}) do
		if md.kind == "rep" and md.state ~= "leading" then waitWhy = md.why or "waiting" end
	end
	for _, r in ipairs(rows) do
		local name, label, into, size = ns.RepStanding(r.id)
		local on = planned and planned.id == r.id
		items[#items + 1] = {
			title = name,
			sub = string.format("%s%s left · %s reputation%s", label and (label .. (into and size and string.format(" %d/%d", into, size) or "") .. " · ") or "",
				plural(r.n, "quest"), ns.Commas(r.amount), r.repeats > 0 and (" · " .. plural(r.repeats, "repeatable turn-in")) or ""),
			pill = on and (waitWhy and "waiting" or "planned") or nil, pillStyle = "warn",
			tip = on and waitWhy and ("Planned, and waiting: " .. waitWhy .. ".") or nil,
			click = on and "Click: stop the plan." or "Click: plan it (the guide does its quests first while your level fits).",
			onClick = function() ns.PlanRep(not on and r.id or nil); refresh() end,
		}
	end
	return items
end

-- /gf rep <name>: plan it; /gf rep stop
function ns.RepCommand(arg)
	arg = (arg or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
	if arg == "" or arg == "stop" then
		ns.PlanRep(nil)
		if ns.Print then ns.Print("Reputation plan: off (Details > Reputation lists them).") end
		return
	end
	for id in pairs(ns.qdb and ns.qdb.rep and ns.qdb.rep[side()] or {}) do
		local name = (ns.RepStanding(id)):lower()
		if name:find(arg, 1, true) then
			ns.PlanRep(id)
			if ns.Print then ns.Print("Reputation plan: " .. ns.RepStanding(id) .. ". The guide does its quests first while your level fits.") end
			return
		end
	end
	if ns.Print then ns.Print("No faction called \"" .. arg .. "\" (Details > Reputation lists them).") end
end
