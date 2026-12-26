-- Dungeons (release plan 8c, 2026-11-17, the owner: "dungeon quest guides would be good too, I also think advice on when
-- to run them optimally"): each dungeon's quests for your side, the levels it's worth most at (the XP of its quests you
-- can take and that aren't grey yet), and a run the guide walks you through: pick-ups, the dungeon, hand-ins.
-- Details > Dungeons; /gf dungeon <name> plans one. From Quests.lua (ns.qdb.dungeons, ns.qdb.dsteps).
local _, ns = ...

local GREY = "|cff8d8b85"

local function side() return ns.Side() or "H" end   -- (the Horde's when the game won't say)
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
	local l = ns.DungeonList()
	if not l.byId then
		l.byId = {}
		for _, d in ipairs(l) do l.byId[d.id] = l.byId[d.id] or d end
	end
	return l.byId[id]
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
-- (kept while the quest data and your side are as they were: the guide asks for the planned run's for each quest it
-- looks at, ns.GuideHas, and each redraw; 2026-12-06, the owner's profiler at 23 with Wailing Caverns planned. The list
-- is shared: read it, don't change it)
local stepsKept = {}
function ns.DungeonSteps(id)
	local raw = ns.qdb and ns.qdb.dsteps and ns.qdb.dsteps[side()] and ns.qdb.dsteps[side()][id]
	local c = stepsKept[id]
	if c and c.raw == raw and c.qdb == ns.qdb then return c.out end
	local out = {}
	stepsKept[id] = { raw = raw, qdb = ns.qdb, out = out }
	for k, q in (raw or ""):gmatch("(%a)(%d+)") do
		if k == "C" then out[#out + 1] = { k = "c", q = tonumber(q), outside = true }
		else
			-- (a dungeon quest with nothing to kill, loot or use in the data is done outside it: talk to someone, reach a
			-- place. 2026-12-06 in game, the owner: The Glowing Shard, dropped in Wailing Caverns, "Speak with someone in
			-- Ratchet": "location is ratchet not wailing caverns". Its step goes where the route's would)
			local qn = tonumber(q)
			local Q = k == "c" and ns.Quest and ns.Quest(qn)
			local o = Q and Q.obj
			local targets = o and ((o[1] and #o[1] > 0) or (o[2] and #o[2] > 0) or (o[3] and #o[3] > 0))
			out[#out + 1] = { k = k, q = qn, outside = (Q and not targets) or nil }
		end
	end
	return out
end

-- the dungeon a quest's objectives are in (its id), or nil: the route has dungeon quests in it, and they're yours
-- only if you said so (2026-11-23, the owner: "all three routes should ask if dungeon and groups quests are included")
-- Also a quest whose giver (or hand-in) is only inside the dungeon (every one of them: Quests.lua's floor "i"), its
-- accept or hand-in a step of the run: an escort or an event has no objectives to find, no "c" step (2026-12-09 in game,
-- the owner at 26, solo: "Accept Willix the Importer (escort) · Willix the Importer (inside Razorfen Kraul)", "am I
-- meant to be in the dungeon?")
local inDungeon
local function onlyInside(who)   -- (a quest's start or finish: { npcs, objects }) every one of them inside a dungeon
	local any = false
	for _, id in ipairs(who and who[1] or {}) do
		local n = ns.QNpc and ns.QNpc(id)
		if not (n and n.floor == "i") then return false end
		any = true
	end
	for _, id in ipairs(who and who[2] or {}) do
		local o = ns.QObject and ns.QObject(id)
		if not (o and o.floor == "i") then return false end
		any = true
	end
	return any
end
function ns.DungeonOfQuest(q)
	local src = ns.qdb and ns.qdb.dsteps
	if not inDungeon or inDungeon.side ~= side() or inDungeon.src ~= src then
		inDungeon = { side = side(), src = src }
		local ends = {}
		for id, raw in pairs(ns.qdb and ns.qdb.dsteps and ns.qdb.dsteps[side()] or {}) do
			for k, one in raw:gmatch("(%a)(%d+)") do
				if k == "c" then inDungeon[tonumber(one)] = id
				elseif k == "a" or k == "t" then ends[#ends + 1] = { k, tonumber(one), id } end
			end
		end
		for _, e in ipairs(ends) do
			local k, qq, id = e[1], e[2], e[3]
			if not inDungeon[qq] then
				local Q = ns.Quest and ns.Quest(qq)
				if Q and onlyInside(k == "a" and Q.start or Q.finish) then inDungeon[qq] = id end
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

-- runs that are over, their quests' hand-ins still to do (db.dungeonLeft, per character: { [id] = true }). A run is over
-- once nothing of it is left to do inside (Guide.lua): the plan ends there, so the Next box can offer the next dungeon,
-- and the quests of it still in your log are handed in where the route passes their givers. 2026-12-07, the
-- play-through: an Orc warrior's Zul'Farrak run, planned at 45, stayed planned to 60 for its chain's far hand-ins (The
-- Ancient Egg, The God Hakkar, The Lost Tablets of Mosh'aru), and no dungeon after it was offered: 6 runs, not 12
local leftKey, leftFor = nil, nil
local function leftSet(make)
	if not ns.db then return nil end
	if make and not ns.db.dungeonLeft then ns.db.dungeonLeft = {} end
	local L = ns.db.dungeonLeft
	if make and not L[me()] then L[me()] = {} end
	return L and L[me()]
end
-- the runs over with hand-ins left, as dungeons (in a fixed order)
function ns.DungeonsLeft()
	local out = {}
	for id in pairs(leftSet() or {}) do
		local d = ns.Dungeon(id)
		if d then out[#out + 1] = d end
	end
	table.sort(out, function(a, b) return tostring(a.id) < tostring(b.id) end)
	return out
end
-- a run that's over with a quest of it still in your log: at 60 the guide stays on for its hand-in (GuideOn)
function ns.DungeonHandinsLeft()
	for _, d in ipairs(ns.DungeonsLeft()) do
		for _, s in ipairs(ns.DungeonSteps(d.id) or {}) do if ns.QuestInLog(s.q) then return true end end
	end
	return false
end
-- (the same string while the set is the same: GuideRoute.lua's plan set is kept by it)
function ns.DungeonLeftKey()
	local s = leftSet()
	if not s then return "" end
	if s ~= leftFor or leftKey == nil then
		local ids = {}
		for id in pairs(s) do ids[#ids + 1] = tostring(id) end
		table.sort(ids)
		leftKey, leftFor = table.concat(ids, ","), s
	end
	return leftKey
end
-- the planned run is over: the plan ends, its quests still in your log kept for their hand-ins
function ns.DungeonRunOver(id)
	if ns.db.dungeonPlan then ns.db.dungeonPlan[me()] = nil end
	leftSet(true)[id] = true
	leftKey = nil
end
-- none of a finished run's quests left in your log
function ns.DungeonLeftDone(id)
	local s = leftSet()
	if s and s[id] then s[id] = nil; leftKey = nil end
end

function ns.PlanDungeon(id)
	ns.db.dungeonPlan = ns.db.dungeonPlan or {}
	ns.db.dungeonPlan[me()] = id
	-- (planned again: its quests are the run's, not leftovers)
	if id then ns.DungeonLeftDone(id) end
	if ns.db.dungeonWait then ns.db.dungeonWait[me()] = nil end   -- (a new plan waits afresh: GuideOrder.lua's GuideRunAfter)
	if ns.GuideDecided then ns.GuideDecided() end
	if ns.GuideChanged then ns.GuideChanged() end
end

-- how much of a dungeon is still yours: its quests with something to do inside that you haven't done (all if the game
-- can't say). Not one finished in your log with only its hand-in left (a run over, ns.DungeonRunOver: the dungeon isn't
-- offered again for its hand-ins). log: your quest log by id
local function left(d, log)
	local n, inside, hands = 0, false, 0
	for _, s in ipairs(ns.DungeonSteps(d.id)) do
		local done = ns.QuestDone and ns.QuestDone(s.q)
		if s.k == "c" and not s.outside then
			inside = true
			if not done and not (log[s.q] and log[s.q].complete) then n = n + 1 end
		elseif s.k == "t" and not done then
			hands = hands + 1
		end
	end
	return inside and n or hands   -- (nothing inside: its hand-ins, as before)
end

-- a run's worth (2026-12-07, the coordinator: "decided by time, not a level cap"): the play-through's Orc warrior was
-- offered Blackrock Depths at 57 and Blackrock Spire at 59 and ran them, 8 h slower to 60 than questing on. A run is
-- offered when its XP an hour beats the route's questing at your level. Its XP: its quests inside you have left and
-- can take now (in your log, or not gray, not over RED_GAP above you and ns.QuestEligible), at your level (the
-- game's cut for one 6 or more under you), and its mobs' for the share of the dungeon those quests are, no more than
-- you still need to the level cap; its time: finding the group, that share of a whole run, and the way round it (its
-- givers, the entrance, its hand-ins) from where the route has you then. The whole run's time and mob XP at each
-- level, the way, the least share a run is, finding the group, the XP to the cap and the route's XP an hour come with
-- the data (ns.qdb.drun: wowgold.routetime's dungeon_worth, the companion's model); without them, every run's offered
-- as before. Measured on the play-through to 60 (warrior, dungeons on): Orc 152.0 -> 143.6 h, Human 154.0 -> 139.1 h
local RED_GAP = 5   -- (GuideRoute.lua's: how far over you a quest's offered)
local worthKept = {}
local function worthData()
	local R = ns.qdb and ns.qdb.drun
	local S = R and R[side()]
	if not S then return nil end
	local c = worthKept[side()]
	if c and c.src == S then return c end
	c = { src = S, find = tonumber(R.find) or 0, share = tonumber(R.share) or 0, worth = tonumber(R.worth) or 1, pace = {}, runs = {},
		tomax = {} }
	worthKept[side()] = c
	for lv, v in (S.pace or ""):gmatch("(%d+):(%d+)") do c.pace[tonumber(lv)] = tonumber(v) end
	for lv, v in (R.tomax or ""):gmatch("(%d+):(%d+)") do c.tomax[tonumber(lv)] = tonumber(v) end
	return c
end
local function runOf(c, id)
	local r = c.runs[id]
	if r == nil then
		r = false
		local raw = c.src[id]
		if raw then
			r = {}
			for lv, secs, xp, way in raw:gmatch("(%d+):(%d+):(%d+):?(%d*)") do
				r[tonumber(lv)] = { tonumber(secs), tonumber(xp), tonumber(way) or 0 }
			end
		end
		c.runs[id] = r
	end
	return r or nil
end
local function nearest(t, level)   -- (the level's own, else the nearest the data has)
	if t[level] then return t[level] end
	for d = 1, 60 do
		local v = t[level - d] or t[level + d]
		if v then return v end
	end
end
-- a quest's XP handed in at your level: the game's cut (routetime.hand_in_xp); one copy, the gray-quest rule's too
-- (GuideRoute.lua's GuideLowPays, 2026-12-08)
local function cut(xp, level, lvl)
	local d = level - lvl
	return xp * ((d <= 5 and 1) or (d == 6 and 0.8) or (d == 7 and 0.6) or (d == 8 and 0.4) or (d == 9 and 0.2) or 0.1)
end
ns.QuestXPCut = cut
-- the route's XP an hour at a level (the release's drun pace: routetime's questing pace), or nil without the data
function ns.RoutePace(level)
	local c = worthData()
	return c and nearest(c.pace, level) or nil
end
-- XP an hour of a run of d at your level, and the bar it must reach there: the route's XP an hour times the data's
-- worth (routetime.DUNGEON_WORTH: a run offered at that share of questing's pace or more). nil without the numbers
function ns.DungeonWorth(d, level, log)
	local c = worthData()
	local run = c and runOf(c, d.id)
	local at, pace = run and nearest(run, level), c and nearest(c.pace, level)
	if not (at and pace) then return nil end
	if level >= 60 then return 0, pace * c.worth end   -- (no XP at 60: no run's worth it for XP; 2026-12-07, the review)
	local qxp, n, seen = 0, 0, {}
	for _, s in ipairs(ns.DungeonSteps(d.id)) do
		if s.k == "c" and not s.outside and not seen[s.q] and not ns.QuestDone(s.q) and not (log[s.q] and log[s.q].complete) then
			seen[s.q] = true
			local Q = ns.Quest(s.q)
			local lvl = ns.QuestLevelOf(s.q) or (Q and Q.lvl)
			if Q and lvl and (log[s.q] or (lvl > ns.QuestGreyLevel(level) and lvl <= level + RED_GAP and ns.QuestEligible(Q, level))) then
				qxp, n = qxp + cut(Q.gx or Q.xp or 0, level, lvl), n + 1
			end
		end
	end
	pace = pace * c.worth   -- (the bar: DUNGEON_WORTH of the route's pace)
	if n == 0 then return 0, pace end
	local share = math.max(c.share, math.min(1, n / math.max(d.n or 1, 1)))
	local secs = c.find + at[1] * share + at[3]
	local xp = qxp + at[2] * share
	local cap = c.tomax[level]
	if cap and level == (UnitLevel and UnitLevel("player")) then
		local into = UnitXP and UnitXP("player")   -- (the XP you have into this level; a secret value: none)
		if type(into) == "number" and not (issecretvalue and issecretvalue(into)) then cap = cap - into end
	end
	if cap and xp > cap then xp = math.max(cap, 0) end
	return xp / secs * 3600, pace
end

-- the dungeon at its best for your level now, with quests still to do and worth its time (nil if none): for the Next
-- box. The best: the most XP an hour (with the numbers), else the most XP
-- (kept till you level, take, drop or hand in a quest, or ADVICE_FOR seconds: it was worked out at every Next box
-- redraw, each dungeon's quests looked through, ~0.2 M instructions. 2026-12-08, the owner's Details > Speed, "Guide
-- box" 147 ms in Stonetalon. Not before the first frame: a test calling straight in)
local ADVICE_FOR = 30
local adviceGen, adviceKept = 0, nil
do
	local f = CreateFrame("Frame")
	for _, e in ipairs({ "QUEST_ACCEPTED", "QUEST_REMOVED", "QUEST_TURNED_IN", "PLAYER_LEVEL_UP" }) do pcall(f.RegisterEvent, f, e) end
	f:SetScript("OnEvent", function() adviceGen = adviceGen + 1 end)
end
local realAdvice
function ns.DungeonAdvice(level)
	level = level or (UnitLevel and UnitLevel("player") or 1)
	if ns.DungeonPlanned() then return nil end
	local now = GetTime and GetTime() or 0
	local key = level .. "|" .. adviceGen .. "|" .. tostring(ns.qdb) .. "|" .. tostring(ns.data)
	local k = adviceKept
	if ns.keptKey and k and k.key == key and now >= k.at and now - k.at < ADVICE_FOR then return k.d or nil end
	local d = realAdvice(level)
	adviceKept = ns.keptKey and { key = key, at = now, d = d or false } or nil
	return d
end
realAdvice = function(level)
	local log
	local best, bestRate
	for _, d in ipairs(ns.DungeonList()) do
		if level >= d.lo and level <= d.hi then
			if not log then
				log = {}
				for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = e end
			end
			if left(d, log) > 0 then
				local rate, pace = ns.DungeonWorth(d, level, log)
				if not rate then
					if not bestRate and (not best or d.xp > best.xp) then best = d end
				elseif rate >= pace and (not bestRate or rate > bestRate) then
					best, bestRate = d, rate
				end
			end
		end
	end
	return best
end

local money = ns.UI.PlainShort

-- Details > Dungeons
function ns.DungeonItems()
	local level = UnitLevel and UnitLevel("player") or 1
	local planned = ns.DungeonPlanned()
	local items = { { header = "Dungeons", note = level < 60 and "the levels each is worth most at: its quests' XP you can take and that aren't gray"
		or "the quests in each and what they pay" } }
	local refresh = function() if ns.RefreshDetails then ns.RefreshDetails() end end
	-- (the planned run's state, the plan's word: leading, or waiting with only hand-ins left where the route passes
	-- them. 2026-12-17, the guide review's stage 4: the Next box said so and this page only "planned")
	local runMode
	for _, m in ipairs(ns.GuidePlan and ns.GuidePlan().modes or {}) do if m.kind == "dungeon" then runMode = m end end
	-- (the past ones after the rest: at 60 the page opened with 17 of them; 2026-12-22, the product review)
	local list, past = {}, {}
	for _, d in ipairs(ns.DungeonList()) do
		local t = level > d.hi and not (planned and planned.id == d.id) and past or list
		t[#t + 1] = d
	end
	for _, d in ipairs(past) do list[#list + 1] = d end
	for _, d in ipairs(list) do
		local now = level >= d.lo and level <= d.hi
		local e = d.entrances[1]
		local mine = planned and planned.id == d.id
		local waiting = mine and runMode and runMode.state == "waiting"
		local mark = (waiting and "waiting") or (mine and "planned") or (now and "now") or (level < d.lo and ("at " .. d.lo)) or "past"
		items[#items + 1] = {
			title = d.name,
			sub = string.format("run at %d-%d (best %d) · %d %s%s%s%s%s", d.lo, d.hi, d.best, d.n, d.n == 1 and "quest" or "quests",
				level < 60 and (" · " .. ns.Commas(d.xp) .. " XP") or "", (d.gold or 0) > 0 and (" · " .. money(d.gold)) or "", e and string.format(" · %s %.1f, %.1f", ns.ZoneName(e.area) or "", e.x, e.y) or "",
				waiting and runMode.why and (" · planned: " .. runMode.why) or ""),
			pill = mark, pillStyle = ((mark == "planned" or mark == "waiting") and "warn") or (mark == "now" and "good") or "mute",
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
