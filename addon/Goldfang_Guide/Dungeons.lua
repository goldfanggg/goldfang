-- Dungeons (release plan 8c, 2026-11-17, the owner: "dungeon quest guides would be good too, I also think advice on when
-- to run them optimally"): each dungeon's quests for your side, the levels it's worth most at (the XP of its quests you
-- can take and that aren't grey yet), and a run the guide walks you through: pick-ups, the dungeon, hand-ins.
-- Details > Dungeons; /gf dungeon <name> plans one. From Quests.lua (ns.qdb.dungeons, ns.qdb.dsteps).
local _, ns = ...

local GREY = "|cff8d8b85"

local function side() return (UnitFactionGroup and UnitFactionGroup("player") == "Alliance") and "A" or "H" end
local function me() return ns.PlayerName and ns.PlayerName() or "?" end

local list
-- { {id, name, lo, hi, best, n, xp, gold, entrances = {{area, x, y}}}, ... } sorted by the level they're best at
function ns.DungeonList()
	local src = ns.qdb and ns.qdb.dungeons
	if list and list.side == side() and list.src == src then return list end
	list = { side = side(), src = src }
	for id, raw in pairs(ns.qdb and ns.qdb.dungeons and ns.qdb.dungeons[side()] or {}) do
		local name, lo, hi, best, n, xp, gold, ents = raw:match("^([^|]*)|(%d+)|(%d+)|(%d+)|(%d+)|(%d+)|(%d+)|(.*)$")
		if name then
			local e = {}
			for a, x, y in ents:gmatch("(%d+):([%d.]+),([%d.]+)") do e[#e + 1] = { area = tonumber(a), x = tonumber(x), y = tonumber(y) } end
			list[#list + 1] = { id = id, name = name, lo = tonumber(lo), hi = tonumber(hi), best = tonumber(best), n = tonumber(n),
				xp = tonumber(xp), gold = tonumber(gold), entrances = e }
		end
	end
	table.sort(list, function(a, b) return a.best < b.best end)
	return list
end

function ns.Dungeon(id)
	for _, d in ipairs(ns.DungeonList()) do if d.id == id then return d end end
end

-- the entrance nearest you
function ns.DungeonEntrance(d)
	local best, by
	for _, e in ipairs(d and d.entrances or {}) do
		local y = ns.ArrowBearing and ns.ArrowBearing(e)
		if not best or (y and (not by or y < by)) then best, by = e, y end
	end
	if best then best = { area = best.area, x = best.x, y = best.y, who = d.name .. " entrance" } end
	return best
end

-- the run's steps: { {k, q, outside}, ... } (Quests.lua's dsteps). "C": the objectives of a quest in the chain of one of
-- the dungeon's, done outside it (Hidden Enemies' Lieutenant's Insignia, in Durotar, before Ragefire Chasm's part:
-- 2026-12-02); not a dungeon quest (ns.DungeonOfQuest), shown as the route's own steps are
function ns.DungeonSteps(id)
	local out = {}
	local raw = ns.qdb and ns.qdb.dsteps and ns.qdb.dsteps[side()] and ns.qdb.dsteps[side()][id]
	for k, q in (raw or ""):gmatch("(%a)(%d+)") do
		if k == "C" then out[#out + 1] = { k = "c", q = tonumber(q), outside = true }
		else out[#out + 1] = { k = k, q = tonumber(q) } end
	end
	return out
end

-- the dungeon a quest's objectives are in (its id), or nil: the route has dungeon quests in it, and they're yours
-- only if you said so (2026-11-23, the owner: "all three routes should ask if dungeon and groups quests are included")
local inDungeon
function ns.DungeonOfQuest(q)
	local src = ns.qdb and ns.qdb.dsteps
	if not inDungeon or inDungeon.side ~= side() or inDungeon.src ~= src then
		inDungeon = { side = side(), src = src }
		for id, raw in pairs(ns.qdb and ns.qdb.dsteps and ns.qdb.dsteps[side()] or {}) do
			for k, one in raw:gmatch("(%a)(%d+)") do
				if k == "c" then inDungeon[tonumber(one)] = id end
			end
		end
	end
	return inDungeon[q]
end

-- the dungeon you've planned a run of (or nil)
function ns.DungeonPlanned()
	local id = ns.db and ns.db.dungeonPlan and ns.db.dungeonPlan[me()]
	return id and ns.Dungeon(id) or nil
end

function ns.PlanDungeon(id)
	ns.db.dungeonPlan = ns.db.dungeonPlan or {}
	ns.db.dungeonPlan[me()] = id
	if ns.GuideInvalidate then ns.GuideInvalidate() end
	if ns.GuideChanged then ns.GuideChanged() end
end

-- how much of a dungeon is still yours: its quests you haven't done (all if the game can't say)
local function left(d)
	local n = 0
	for _, s in ipairs(ns.DungeonSteps(d.id)) do
		if s.k == "t" and not (ns.QuestDone and ns.QuestDone(s.q)) then n = n + 1 end
	end
	return n
end

-- the dungeon at its best for your level now, with quests still to do (nil if none): for the Next box
function ns.DungeonAdvice(level)
	level = level or (UnitLevel and UnitLevel("player") or 1)
	if ns.DungeonPlanned() then return nil end
	local best
	for _, d in ipairs(ns.DungeonList()) do
		if level >= d.lo and level <= d.hi and left(d) > 0 and (not best or d.xp > best.xp) then best = d end
	end
	return best
end

local function money(c) return ns.UI and ns.UI.Plain(ns.MoneyShort(c or 0)) or tostring(c) end

-- Details > Dungeons
function ns.DungeonItems()
	local level = UnitLevel and UnitLevel("player") or 1
	local planned = ns.DungeonPlanned()
	local items = { { header = "Dungeons", note = "the levels each is worth most at: its quests' XP you can take and that aren't grey" } }
	local refresh = function() if ns.RefreshDetails then ns.RefreshDetails() end end
	for _, d in ipairs(ns.DungeonList()) do
		local now = level >= d.lo and level <= d.hi
		local e = d.entrances[1]
		local mark = (planned and planned.id == d.id) and "planned" or (now and "now") or (level < d.lo and ("at " .. d.lo)) or "past"
		items[#items + 1] = {
			title = d.name,
			sub = string.format("run at %d-%d (best %d) · %d %s · %s XP · %s%s", d.lo, d.hi, d.best, d.n, d.n == 1 and "quest" or "quests",
				ns.UI and ns.UI.Plain(tostring(d.xp)) or d.xp,
				money(d.gold), e and string.format(" · %s %.0f, %.0f", ns.ZoneName(e.area) or "", e.x, e.y) or ""),
			pill = mark, pillStyle = (mark == "planned" and "warn") or (mark == "now" and "good") or "mute",
			click = (planned and planned.id == d.id) and "Click: stop planning this run." or "Click: plan a run (the guide takes you through it).",
			onClick = function() ns.PlanDungeon((planned and planned.id == d.id) and nil or d.id); refresh() end,
		}
	end
	return items
end

-- the names players use (2026-12-03, the owner: "yes add the short names"; /gf dungeon sfk planned nothing): each to the
-- dungeon's name in the data. Any other: part of its name, or its initials
local SHORT = {
	rfc = "Ragefire Chasm", wc = "Wailing Caverns", dm = "The Deadmines", vc = "The Deadmines", sfk = "Shadowfang Keep",
	bfd = "Blackfathom Deeps", stocks = "The Stockade", gnomer = "Gnomeregan", rfk = "Razorfen Kraul",
	sm = "Scarlet Monastery", rfd = "Razorfen Downs", ulda = "Uldaman", uld = "Uldaman", zf = "Zul'Farrak",
	mara = "Maraudon", st = "The Temple of Atal'Hakkar", temple = "The Temple of Atal'Hakkar",
	sunken = "The Temple of Atal'Hakkar", brd = "Blackrock Depths", brs = "Blackrock Spire", lbrs = "Blackrock Spire",
	ubrs = "Blackrock Spire", dme = "Dire Maul", dmw = "Dire Maul", dmn = "Dire Maul", scholo = "Scholomance",
	strat = "Stratholme", strath = "Stratholme",
}

-- /gf dungeon <name>: plan a run; on its own: what's at its best now
function ns.DungeonCommand(arg)
	arg = (arg or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
	if arg == "" or arg == "stop" then
		if ns.DungeonPlanned() or arg == "stop" then
			ns.PlanDungeon(nil)
			if ns.Print then ns.Print("Dungeon run: off.") end
			return
		end
		local d = ns.DungeonAdvice()
		if ns.Print then
			ns.Print(d and string.format("At its best now: %s (%d-%d), %d quests, %d XP. /gf dungeon %s plans the run.", d.name, d.lo, d.hi,
				d.n, d.xp, d.name:lower()) or "No dungeon at its best for your level right now (Details > Dungeons lists them).")
		end
		return
	end
	local short = SHORT[arg] and SHORT[arg]:lower()
	for _, d in ipairs(ns.DungeonList()) do
		local n = d.name:lower()
		local initials = n:gsub("the ", ""):gsub("(%a)%a*%s*", "%1")
		if (short and n == short) or (not short and (n:find(arg, 1, true) or initials == arg)) then
			ns.PlanDungeon(d.id)
			if ns.Print then ns.Print("Dungeon run: " .. d.name .. ". The guide takes you through the pick-ups, the run and the hand-ins.") end
			return
		end
	end
	if ns.Print then ns.Print("No dungeon called \"" .. arg .. "\" (Details > Dungeons lists them).") end
end
