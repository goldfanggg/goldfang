-- Goldfang's levelling guide (release plan 8b, 2026-11-16: "it needs to function in the same way with an onscreen
-- pointer to the next step and guided questing"). The steps come with the quest database (Quests.lua: ns.qdb.steps,
-- built by wowgold.guide from Goldfang's own gold-ranked route): per faction, "a<quest>" accept, "c<quest>" do its
-- objectives, "t<quest>" hand it in. Where you are in it comes from your quest log, so it follows you however you play:
-- the current step is the first one that isn't done and is for you now (your class and race, prerequisites done, not
-- too low for your level). The arrow (Arrow.lua) points at it; the Next box shows it with the two after it.
-- The guide's files (2026-12-05: Guide.lua, one file, was at Lua 5.1's 200 locals in its main chunk and its pass at
-- 60 upvalues): this one, the route as parsed, where you are and what each step is for you now (state); GuideText.lua
-- a step's words and place; GuideOrder.lua the rules that order the steps; Guide.lua the pass and its tick;
-- GuideChoices.lua your answers, skips and route; GuideFarm.lua farm and grind stops; GuideTrain.lua training;
-- GuideWatch.lua the items wanted soon and an absent giver (Goldfang_Guide.toc: in that order). What a file needs
-- of another's is on ns.GuideShared (GS): what's set once at load is copied to a local where it's used (the file
-- that has it loads first); what changes as you play (the route as parsed, the pass's memo) is read and written
-- there as GS.name
local _, ns = ...
ns.HasGuide = true   -- (Common.lua: the gold side works without it)
local GS = {}
ns.GuideShared = GS

-- a quest you haven't started is skipped once it's grey for you (ns.QuestGreyLevel: the game's own line)
local function grey(lvl, level) return lvl <= ns.QuestGreyLevel(level) end
-- levels over yours: a quest that far above isn't for you yet, whatever it lets you take it at (2026-11-17 with the real
-- data: world PvP and event quests at level 60 that you can take at 1 sent a level 13 to Silithus)
-- (2026-12-03, tools/route_explore.py: 5 played to 60 3.9 h quicker for the Human, 1.9 the Night Elf, 0.7 the Orc and
-- 0.6 the Scourge, solo 0.9 to 1.7 quicker but the Night Elf's 0.2 slower; 3 was 3.6 to 4.9 h slower, 6 and 7 slower
-- than 5. A quest taken early as you pass its giver; its objectives still wait for OWN_OVER)
local RED_GAP = 5   -- (red: 5 over)
-- a quest you could take now: the game would let you (ns.QuestEligible) and it's no more than RED_GAP over you. (On ns,
-- not a local: GuideSteps' pass was at Lua 5.1's 60 upvalues, 2026-12-03)
function ns.GuideCanTake(Q, level)
	if not (Q and ns.QuestEligible(Q, level)) then return false end
	local lvl = ns.QuestLevelOf(Q.id)
	return not (lvl and lvl > level + RED_GAP)
end

-- a class quest is offered from this many levels under its own; under level CLASS_LOW_UNDER, CLASS_AHEAD_LOW (2026-11-22
-- in game: Vile Familiars is level 4 and you can take it at 1, and a level 1 warlock walked past Ruzan: the first camp's
-- mobs are easy and it's the Imp)
local CLASS_AHEAD, CLASS_AHEAD_LOW, CLASS_LOW_UNDER = 2, 3, 10

GS.before = {}   -- quest -> the quests before it in its chain that the guide has (the data's "next in chain")
-- a set of quests, 50 to a number (~18 KB for the class legs' ~400)
local function questSet()
	local rows = {}
	return setmetatable({}, {
		__index = function(_, q)
			local v = rows[math.floor(q / 50)]
			return v and math.floor(v / 2 ^ (q % 50)) % 2 == 1 or nil
		end,
		__newindex = function(t, q)
			if not t[q] then local b = math.floor(q / 50); rows[b] = (rows[b] or 0) + 2 ^ (q % 50) end
		end })
end
-- whether the guide has a step for a quest: its first step is kept as you go down the route (steps.acceptAt for an
-- accept, steps.firstK for another kind), so a quest has one iff it has either (2026-12-07 memory pass: a table of its
-- own, inGuide, was ~80 KB)
function GS.InGuide(q)
	local S = GS.steps
	return S ~= nil and q ~= nil and (S.acceptAt[q] ~= nil or S.firstK[q] ~= nil)
end
-- for q in GS.EachInGuide(): every quest the guide has a step for (in no particular order)
function GS.EachInGuide()
	local S = GS.steps or { acceptAt = {}, firstK = {} }
	local a, f = S.acceptAt, S.firstK
	local k, second = nil, false
	return function()
		if not second then
			k = next(a, k)
			if k ~= nil then return k end
			second = true
		end
		repeat k = next(f, k) until k == nil or a[k] == nil
		return k
	end
end
GS.inClass = {}  -- quest -> true: it has a step in a class leg (state(): a class quest is never "low", grey or not)
GS.partCache = {}   -- quest -> its part in a chain of quests of one name, or false (chainPart, below)
-- (steps, legArea, legRace and legClass: GS.steps and so on, as the guide's other files read them)
local side   -- steps, side, legArea, legRace, legClass: parsed once per faction: { n, kq = {id * 8192 + leg * 4 + kind},
-- grp = {}, alts = {} } (kind 0 a, 1 c, 2 t; arrays, not a table per step: 2026-11-17, 3,400 steps cost 1.5 MB as
-- tables; the kind and leg in one number since the 2026-11-21 memory pass, the quest too since 2026-12-03's: one
-- array of 4,096 numbers fewer, 64 KB. Legs under 2,048: the completionist's route has 613), leg -> its map,
-- leg -> the races it's for (a starting zone: "r<race bits>" after its "z<map>"), leg -> the class it's for (a class
-- quest chain: "k<class bits>", 2026-11-17). "c<q>+<q>" is objectives in one spot (2026-11-17, as a guide
-- merges them: "kill the scouts and collect their notes"): a step per quest, sharing a grp, that the list shows as one.
-- "a<q>|<q>" is the same quest from several givers (Call of Fire from four trainers): one step, alts, the nearest offered

-- the route you follow, per character (Settings > Route, /gf path): "levelling" (the quickest to 60: Quests.lua's
-- steps "H"/"A") or "all" (completionist: every quest, "H.all"). 2026-11-25, the owner: "collapse the paths as you
-- described": the four paths Fast · Balanced · Gold · Completionist were three built routes, and chosen from one set
-- of candidate routes Fast, Balanced and Gold all picked the same one (quest gold differed by a few gold: the quickest
-- route is within a few gold of the richest). So two routes, and the gold is a toggle on top of either: Mount money
-- (ns.MountMoney), the farm stops when you're behind for the 40 and 60 mounts and, after 60, the quests that pay well
-- enough ("H.money", after the levelling route)
local PATH_NAMES = { levelling = "Fastest", all = "Every quest" }   -- (the names the player sees: 2026-12-07, the owner)
ns.GUIDE_PATHS = { "levelling", "all" }
-- the saved paths before 2026-11-25: Fast is Levelling with Mount money off; Gold and Balanced are Levelling with it on;
-- the completionist's stays, Mount money not answered yet (asked: ns.GuideFirstAsk)
local OLD_PATHS = { fast = { "levelling", false }, gold = { "levelling", true }, balanced = { "levelling", true } }
local function migratePaths()
	local db = ns.db
	if not db or db.guidePathV == 2 then return end
	db.guidePathV = 2
	for me, p in pairs(db.guidePath or {}) do
		local old = OLD_PATHS[p]
		if old then
			db.guidePath[me] = old[1]
			db.guideMoney = db.guideMoney or {}
			if db.guideMoney[me] == nil then db.guideMoney[me] = old[2] end
		elseif not PATH_NAMES[p] then
			db.guidePath[me] = nil   -- (nothing this version knows: asked again)
		end
	end
end
ns.GuideMigratePaths = migratePaths
function ns.GuidePath()
	migratePaths()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local p = ns.db and ns.db.guidePath and ns.db.guidePath[me]
	return PATH_NAMES[p or ""] and p or "levelling"
end
function ns.GuidePathName(p) return PATH_NAMES[p or ns.GuidePath()] end
-- Mount money for this character (Common.lua): true on, false off, nil not answered yet
local function moneySaved() return ns.MountMoneySaved() end

local KIND, KINDS = { a = 0, c = 1, t = 2 }, { [0] = "a", [1] = "c", [2] = "t" }

-- a quest whose objective is a place, no mob, object or item (ns.qdb.trig, the data's trigger: "Cleanse the Winterhoof
-- Water Well", "Explore the waters of the Forgotten Pools", where an escort ends): { area, x, y }, or nil. The route has
-- its accept and hand-in and nothing between, so parse() gives it an objectives step before its hand-in, and
-- ns.GuideWhere points there (2026-12-05 in game, the owner's Winterhoof Cleansing, taken at level 8 and still in his log
-- at 20: its hand-in waited for an objective no step sent him to; ~60 quests a side on the route are like it)
local trigOf
do
local trigCache, trigData = {}, nil
function trigOf(q)
	local t = ns.qdb and ns.qdb.trig
	if not t then return nil end
	if trigData ~= t then trigCache, trigData = {}, t end
	-- (a quest with none isn't kept: one look in the data's table says so, and the route's ~1,500 others kept as false
	-- were ~50 KB; 2026-12-07 memory pass)
	local raw = t[q]
	if raw == nil then return nil end
	local v = trigCache[q]
	if v == nil then
		local a, x, y = tostring(raw):match("^(%d+),([%d.]+),([%d.]+)$")
		v = a and { area = tonumber(a), x = tonumber(x), y = tonumber(y) } or false
		trigCache[q] = v
	end
	return v or nil
end
end
ns.GuideTrigOf = trigOf   -- (the play-through, tests)

-- (declared before parse(), which empties them when the route's read again: declared after it, parse() set two
-- globals and the real caches kept the old route's answers; 2026-12-07, the memory pass)
local ownDropCache, passedCache = {}, {}
local TAIL_FROM = 40   -- (the level from which Mount money's quests after 60 are on the route: parse, below)
local function parse()
	local path = ns.GuidePath()
	local s = ns.Side() or "H"
	local all = ns.qdb and ns.qdb.steps or {}
	local key = path == "all" and (s .. ".all") or s
	-- Group quests off: the levelling route planned without group and elite quests (2026-12-01, the owner: "yes build
	-- it"; the play-through, Group quests off: 11-12 h quicker to 60 than the levelling route with them left out)
	if path ~= "all" and ns.db and ns.db.settings.groupQuests == false and all[s .. ".solo"] then key = s .. ".solo" end
	if not all[key] then key = s end   -- (older quest data: one route)
	-- Mount money on: after the levelling route, the quests after 60 that pay well enough (the completionist's has them)
	-- (from TAIL_FROM: they count toward the level 60 mount, your goal from 40; before, they were steps a fresh character
	-- held for 59 levels. 2026-12-14: Mount money on by default took a fresh install's memory over its limit, 7,374 KB)
	local tail = path ~= "all" and ns.MountMoney() and (UnitLevel and UnitLevel("player") or 1) >= TAIL_FROM
		and all[s .. ".money"] or nil
	local id = key .. (tail and "+money" or "")
	if GS.steps and side == id then return GS.steps end
	side, GS.legArea, GS.legRace, GS.legClass, GS.before, GS.inClass = id, {}, {}, {}, {}, questSet()
	GS.partCache, ownDropCache, passedCache = {}, {}, {}   -- (chainPart, ownDrop, passedOver: by the data just read)
	-- (acceptAt: quest -> its accept step, for the part of a chain a hand-in opens at the same NPC: talkGroup, below)
	-- (itemStart: the route's quests an item starts, quest -> the item, read once here from each quest's row: the guide
	-- asks of every quest on the route each pass; 2026-12-07 memory pass, startItem)
	GS.steps = { n = 0, kq = {}, grp = {}, alts = {}, later = {}, doneIn = {}, spare = {}, acceptAt = {}, firstK = {},
		itemStart = {}, firstAt = {} }
	local seenK = {}   -- (quests with a step so far, this parse only)
	-- another race's starting zone and another class's quests: no steps kept (2026-12-03 memory pass, the owner: "yes go
	-- ahead"; a quarter of the route, every pass skipped them). What the guide knows of their quests stays as it was:
	-- GS.InGuide, inClass, firstK, the chains, and acceptAt false where the first accept was one of them (not yours)
	local drop = false
	-- (a leg in another race's starting zone: its quests that aren't yours there go too, QuestDB.lua's NotYourStart; a
	-- leg with no race in the data, Zephras Isle's class quests for a Tauren, 2026-12-16)
	local starts, foreign = ns.qdb and ns.qdb.starts or {}, false
	local function notMine(q)
		local Q = ns.Quest(q)
		return Q ~= nil and ns.NotYourStart ~= nil and ns.NotYourStart(Q)
	end
	local hasC = {}   -- (quests with an objectives step so far: a place objective's own goes before its hand-in, trigOf)
	local function add(k, q, leg, grp, alts)
		if not KIND[k] then return end   -- (a kind this version doesn't know: newer quest data)
		if k == "c" then for _, one in ipairs(alts or { q }) do hasC[one] = true end end
		if k == "t" and not alts and not hasC[q] and trigOf(q) then add("c", q, leg, nil, nil) end
		local i = false
		-- (of a step's alternatives, any that's yours keeps it: Durotar's Call of Earth step is the Orc's, the Tauren's
		-- and the Skyborne's, 2026-12-16)
		-- (and every class leg's: a class chain's leg begins where its first giver is, Undercity for Brill's Agamand
		-- Heirlooms, the Undead warrior's)
		local mine = drop or not (foreign or GS.legClass[leg])   -- (a leg already dropped: nothing to ask)
		if not mine then
			for _, one in ipairs(alts or { q }) do if not notMine(one) then mine = true; break end end
		end
		if not drop and mine then
			i = GS.steps.n + 1
			GS.steps.n, GS.steps.kq[i], GS.steps.grp[i], GS.steps.alts[i] = i, q * 8192 + leg * 4 + KIND[k], grp, alts
		end
		for _, one in ipairs(alts or { q }) do
			if GS.legClass[leg] then GS.inClass[one] = true end
			-- (yours, over one of another race's start read before it: false, not yours. 2026-12-29, each race its own start)
			if k == "a" and (GS.steps.acceptAt[one] == nil or (i and not GS.steps.acceptAt[one])) then GS.steps.acceptAt[one] = i end
			-- (a quest an item starts: startItemStep below. Kept only where it isn't the accept, as most are: acceptAt
			-- says the rest, 2026-12-03 memory pass, ~2,000 quests)
			if not seenK[one] then
				seenK[one] = true
				if k ~= "a" then GS.steps.firstK[one] = k; GS.steps.firstAt[one] = i or nil end   -- (GuideRouteAt)
				local si = ns.QuestStartItem(one)
				if si then GS.steps.itemStart[one] = si end   -- (only when there is one: a key set to nil takes a slot)
			elseif i and k ~= "a" and GS.steps.firstK[one] and not GS.steps.firstAt[one] then
				GS.steps.firstAt[one] = i
			end
		end
	end
	local raw = all[key]
	if tail then raw = (raw or "") .. " e1 " .. tail end   -- ("e": where the route itself ends, mainN below)
	local leg, grp = 1, 0
	local function chain(id)
		-- (its next quest read from its row, the quest not decoded: ns.QuestChainNext, 2026-12-07 memory pass)
		local nxt = ns.QuestChainNext(id)
		if nxt and nxt ~= id then
			-- (one quest before it: a number; several: a list. 2026-11-21 memory pass, a table each was ~150 KB)
			local b = GS.before[nxt]
			if not b then GS.before[nxt] = id
			elseif type(b) == "number" then GS.before[nxt] = { b, id }
			else b[#b + 1] = id end
		end
	end
	for k, q in (raw or ""):gmatch("(%a)([%d%+|]+)") do
		-- "p": an accept for later (2026-11-23, the owner: "cross zone quests can be picked up ... we can pick them up and
		-- then do them later"): taken here, done in a later leg of the route (doneIn: that leg's map, for the step's words)
		local later = k == "p"
		if later then k = "a" end
		if not drop and (k == "c" or k == "t") and not q:find("[|+]") and GS.steps.later[tonumber(q)] and not GS.steps.doneIn[tonumber(q)] then
			GS.steps.doneIn[tonumber(q)] = GS.legArea[leg]
		end
		if later and not drop then GS.steps.later[tonumber(q)] = true end
		if k == "o" then   -- a route made to be followed in its own order (ns.GuideInOrder); an older version passes over it
			GS.steps.ordered = true
		elseif k == "e" then
			GS.steps.mainN = GS.steps.n
		elseif k == "s" then   -- a spare quest (wowgold.journey.select): done only in place of quests you've left out
			GS.steps.spare[tonumber(q)] = true
		elseif k == "z" then   -- a new leg of the route, on this map
			leg = #GS.legArea + 1
			GS.legArea[leg] = tonumber(q)
			drop = false
			foreign = starts[GS.legArea[leg]] ~= nil and ns.RaceIn ~= nil and not ns.RaceIn(starts[GS.legArea[leg]])
		elseif k == "r" then
			GS.legRace[leg] = tonumber(q)
			drop = drop or (ns.RaceIn and not ns.RaceIn(GS.legRace[leg])) or false
		elseif k == "k" then
			GS.legClass[leg] = tonumber(q)
			drop = drop or (ns.ClassIn and not ns.ClassIn(GS.legClass[leg])) or false
		elseif q:find("|", 1, true) then   -- one step, any of these quests
			local alts = {}
			for one in q:gmatch("%d+") do
				alts[#alts + 1] = tonumber(one)
				if k == "a" then chain(tonumber(one)) end
			end
			add(k, alts[1], leg, nil, alts)
		else
			local many = q:find("+", 1, true) ~= nil
			if many then grp = grp + 1 end
			for one in q:gmatch("%d+") do
				add(k, tonumber(one), leg, many and grp or nil, nil)
				if k == "a" then chain(tonumber(one)) end
			end
		end
	end
	GS.steps.kq = ns.FitArray(GS.steps.kq, GS.steps.n)   -- (at its own size: a levelling route's ~3,700 steps had room for 4,096)
	return GS.steps
end

-- the area a UI map is (Common.lua's ns.AreaOfMap: the one the route has a leg on)
local function areaOf(mapID) return ns.AreaOfMap(mapID) end
-- the route's maps, leg by leg (Common.lua, Gold.lua's farms: the zones you're going through)
function ns.GuideLegAreas() parse(); return GS.legArea end
-- a quest's place on the route you follow (its first step's number), or nil: the guide doesn't take it, or it's another
-- race's or class's. The Quests tab's "on it" and its guide sort, the quest log's order and the full log's drop pick
-- read it (2026-12-16, the guide review: they read an older route order shipped beside the route, 707 of its quests on
-- neither levelling route, 1,761 of the route's missing)
local routeAtS, routeAtT   -- (parse()'s answer this frame: GuideRouteAt below)
function ns.GuideRouteAt(q)
	-- (the guide off, a new character before its first questions: no route read for this, ~340 KB. 2026-12-16's speed check)
	if not q or not (GS.steps or (ns.GuideOn and ns.GuideOn())) then return nil end
	-- (which route you're on worked out once a frame, not once a quest: the Quests list sorted by it asked for each
	-- comparison, and the guide box's draw did 9% more work than 0.29.97's; 2026-12-16, the speed check)
	local now = GetTime and GetTime() or 0
	local S = routeAtS
	if not (S and routeAtT == now and S == GS.steps) then S = parse(); routeAtS, routeAtT = S, now end
	return S and (S.acceptAt[q] or S.firstAt[q]) or nil
end

local function stays()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideStay = ns.db.guideStay or {}
	return ns.db.guideStay, me
end

-- /gf stay: keep the guide in the zone you're in (until it's done there, or you turn it off)
function ns.GuideStay()
	local t, me = stays()
	if t[me] then
		t[me] = nil
		if ns.Print then ns.Print("Guide: following the route again.") end
	else
		parse()
		local area = areaOf(C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
		t[me] = area
		if ns.Print then ns.Print("Guide: staying in " .. (area and ns.ZoneName(area) or "this zone") .. " (/gf stay again to follow the route).") end
	end
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
end

-- the zone you've kept the guide in (/gf stay, or picked in Details > Guide), or nil: the Next box's row
function ns.GuidePinned()
	local t, me = stays()
	return t[me]
end

-- quests you've said to leave out, on all your characters: quest -> when (2026-11-22, the owner, asked what the guide
-- should do with a quest skipped more than once: "Ask me in game"); quest -> true in keep: you said keep it, not asked
-- again; n: quest -> how many times it's been skipped, on any character (2026-11-22 review: the question counted Learn.lua's
-- skips, which stop when learning is off, and then it was never asked; counted here whatever that setting, and started
-- from Learn.lua's count for skips from before)
local function leftOut()
	ns.db.guideLeftOut = ns.db.guideLeftOut or { out = {}, keep = {} }
	local L = ns.db.guideLeftOut
	L.out, L.keep = L.out or {}, L.keep or {}
	if not L.n then
		L.n = {}
		for q, n in pairs(ns.db.learn and ns.db.learn.skip or {}) do
			if type(n) == "number" then L.n[q] = n end
		end
	end
	return L
end

local skipLook = { __index = function(_, q) return leftOut().out[q] end }   -- (a left-out quest reads as skipped)
local function skips()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideSkip = ns.db.guideSkip or {}
	local t = ns.db.guideSkip[me]
	if not t then t = {}; ns.db.guideSkip[me] = t end
	if getmetatable(t) ~= skipLook then setmetatable(t, skipLook) end
	return t
end

-- a quest skipped for you, once, with a line saying why (Details > Guide > Undo the last skip brings it back)
function ns.GuideSkipFor(q, why)
	local t = skips()
	if rawget(t, q) then return end
	t[q] = time and time() or 0
	if ns.GuideFailSkipped then ns.GuideFailSkipped(q) end   -- (its one caller is a failed escort, GuideOrder.lua)
	local Q = ns.Quest(q)
	if ns.Print then ns.Print("Guide: skipped " .. (Q and Q.name or ("quest " .. q)) .. ": " .. why .. ". Details > Guide > Undo last skip brings it back.") end
end

-- a skip made because the quest failed (an escort's, above; Skip on "Take X again") goes when you take the quest again,
-- or the old skip would keep the guide off it for good (2026-12-22, the product review). Kept with the skip's own time: a
-- skip made since is yours, and stays
local function failSkips()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideFailSkip = ns.db.guideFailSkip or {}
	ns.db.guideFailSkip[me] = ns.db.guideFailSkip[me] or {}
	return ns.db.guideFailSkip[me]
end
function ns.GuideFailSkipped(q)
	failSkips()[q] = rawget(skips(), q)
end
do
	local taken = CreateFrame("Frame")
	pcall(taken.RegisterEvent, taken, "QUEST_ACCEPTED")
	taken:SetScript("OnEvent", function(_, _, a1, a2)
		if not ns.db then return end
		local q = type(a2) == "number" and a2 or a1   -- (Classic: log index, quest id; later: quest id)
		if type(q) ~= "number" or (issecretvalue and issecretvalue(q)) then return end
		local marks = failSkips()
		local at = marks[q]
		if not at then return end
		marks[q] = nil
		local t = skips()
		if rawget(t, q) == at then
			rawset(t, q, nil)
			if ns.GuideDecided then ns.GuideDecided() end
		end
	end)
end

-- is this quest one of the guide's? (auto-accept takes only these while the guide is on: 2026-11-22, the owner: "it
-- should only pick up quests that are part of the guide"): a step on your path, or in the dungeon run, event guide or
-- reputation plan you follow; not one you've skipped (/gf skip)
-- (the plans' quests as a set, kept while the plans' step lists are the same ones: asked for each quest the guide looks
-- at; 2026-12-06, the owner's profiler at 23 with a dungeon run planned). true: a plan you follow; "left": only a dungeon
-- run that's over (ns.DungeonRunOver), for the hand-ins of its quests in your log
local planSet, planD, planE, planR, planL, planKey = {}, false, false, false, nil, nil
local function inPlan(q)
	-- (the plans you've chosen, as saved, and your side and the quest data: the same, the set's the same)
	local db, me = ns.db, ns.PlayerName and ns.PlayerName()
	local lk = ns.DungeonLeftKey and ns.DungeonLeftKey() or ""
	local key = db and me and table.concat({ tostring(db.dungeonPlan and db.dungeonPlan[me]), tostring(db.eventPlan and db.eventPlan[me]),
		tostring(db.repPlan and db.repPlan[me]), tostring(UnitFactionGroup and UnitFactionGroup("player")), tostring(ns.qdb), lk }, "|")
	if key and key == planKey then return planSet[q] end
	local d = ns.DungeonPlanned and ns.DungeonPlanned()
	local dl = d and ns.DungeonSteps(d.id) or false
	local e = ns.EventPlanned and ns.EventPlanned()
	local el = e and ns.EventSteps(e.id) or false
	local r = ns.RepPlanned and ns.RepPlanned()
	local rl = r and ns.RepSteps(r.id) or false
	if dl ~= planD or el ~= planE or rl ~= planR or lk ~= planL then
		planSet, planD, planE, planR, planL = {}, dl, el, rl, lk
		for _, ld in ipairs(ns.DungeonsLeft and ns.DungeonsLeft() or {}) do
			for _, st in ipairs(ns.DungeonSteps(ld.id)) do planSet[st.q] = "left" end
		end
		for _, list in ipairs({ dl or {}, el or {}, rl or {} }) do
			for _, st in ipairs(list) do planSet[st.q] = true end
		end
	end
	planKey = key
	return planSet[q]
end
function ns.GuideHas(q)
	if not q then return false end
	parse()
	if skips()[q] then return false end
	return GS.InGuide(q) or inPlan(q) ~= nil
end

-- ...and one the guide has you take now (auto-accept's: 2026-12-03 in game, the owner at level 18 with Arugal Must Die,
-- level 27, in the log: "its level 27 im level 18". It was on the route for 23 on, and talking to its giver for the
-- quests due there took it too): an accept step of it on your path that's yours now, or in a plan you follow. A
-- quest the route has no accept step for (an item starts it) as before
function ns.GuideTakesNow(q)
	if not ns.GuideHas(q) then   -- (off the route, but had from what you're killing anyway: Beside.lua)
		return not skips()[q] and ns.GuideBeside ~= nil and ns.GuideBeside(q) ~= nil
	end
	local p = inPlan(q)
	if p == true then return true end
	-- (a run that's over: its quests you carry are handed in, a new one of it isn't taken unless the route has it)
	if p == "left" and not GS.InGuide(q) then return false end
	-- (taken on a later visit, or with its dungeon's run: ns.GuideLoopFilter)
	if (GS.loopWait and GS.loopWait[q]) or (GS.dungeonWaits and GS.dungeonWaits(q, UnitLevel and UnitLevel("player") or 1)) then
		return false
	end
	-- (the plan's own answer first: an accept of it among the steps on show, else not now. With no plan, along the route)
	local p2 = ns.GuidePlanTakes and ns.GuidePlanTakes(q)
	if p2 ~= nil then return p2 end
	local anyA = false
	for _, s in ipairs(ns.GuideStepStates(q)) do
		local k, st = s:match("^(%a):(%a+)")
		if k == "a" then
			anyA = true
			if st == "todo" or st == "low" or st == "held" then return true end
		end
	end
	return not anyA
end

function ns.GuideOn()
	if not ns.db or ns.db.settings.guide == false then return false end
	local me = ns.PlayerName and ns.PlayerName()
	if ns.IsBank and me and ns.IsBank(me) then return false end            -- a bank character doesn't level
	-- (at 60 the guide is done, except the completionist's: ~600 quests are left when it gets there; and an event's
	-- guide you follow, Events.lua: most of their quests are for 60s)
	-- (with Mount money on it carries on after 60, for the epic mount's gold: 2026-11-24, the owner: "I would also expect
	-- gold to continue after level 60"; Gold and Balanced did, 2026-11-25 the toggle)
	local p = ns.GuidePath()
	return ((UnitLevel and UnitLevel("player") or 1) < 60 or p == "all" or ns.MountMoney()
		or (ns.EventPlanned and ns.EventPlanned() ~= nil)
		-- (and a reputation or a dungeon you chose: the click on its page did nothing at 60; 2026-12-22, a review)
		or (ns.db.repPlan and me and ns.db.repPlan[me] ~= nil) or (ns.DungeonPlanned and ns.DungeonPlanned() ~= nil)
		or (ns.DungeonHandinsLeft and ns.DungeonHandinsLeft()))
		and parse().n > 0
end

GS.completionist = false   -- (set per GuideSteps run: the "all" path)

-- spare quests (2026-11-24, the owner, on a player who skips dungeon and group quests coming up short of 60: "That
-- makes sense"): the route has solo quests that are done only in place of dungeon and group quests you've left out.
-- Going down the route, each quest you leave out (Dungeon quests off, Group quests off or "skip" for that one) adds its
-- XP to what's owed, and each spare quest after it is turned on while anything's owed, taking its XP off. A spare well
-- under your level stays off (the route's gone past it): the next one makes it up
GS.spareOn = {}   -- (per GuideSteps run: quest -> true)
local SPARE_UNDER = 2   -- levels: a spare quest this far under you or more isn't turned on

-- a quest an item starts, the item dropped by its own objectives' mobs (or one of its objectives itself): the item it
-- is, or false. Its objectives step is offered before it's in your log: killing them gets you the item (2026-11-25, the
-- play-through: The Offering Stone's Note Scrap from the Ravenclaws it's for, The Giant in the Den's Wristguards from
-- the Goliaths; the step waited for the quest to be in your log and nothing sent you to them, so they were passed over)
-- (kept for the quests an item starts only: the rest are told from their row, ns.QuestStartItem, and the route's ~1,000
-- others kept as false were ~40 KB; 2026-12-07 memory pass)
local startItem
local function ownDrop(q)
	if not startItem(q) then return false end
	local c = ownDropCache[q]
	if c ~= nil then return c end
	c = false
	local Q = ns.Quest(q)
	local st = Q and Q.start
	if st and not (st[1] and st[1][1]) and not (st[2] and st[2][1]) and st[3] and st[3][1] and Q.obj then
		local mobs = ns.QuestMobSet(q)
		for _, i in ipairs(Q.obj[3] or {}) do
			if i == st[3][1] then c = i end
		end
		local it = not c and ns.QItem(st[3][1])
		for _, n in ipairs(it and it.npcs or {}) do if mobs[n] then c = st[3][1]; break end end
	end
	ownDropCache[q] = c
	return c
end

-- the item that starts a quest with no giver, or nil (a route quest's as parse() read it, another's from its row:
-- ns.QuestStartItem; it was the quest decoded, each pass)
function startItem(q)
	local S = GS.steps
	if S then
		local si = S.itemStart[q]
		if si ~= nil then return si end
		if S.acceptAt[q] ~= nil or S.firstK[q] ~= nil then return nil end   -- (on the route: GS.InGuide, inline)
	end
	return ns.QuestStartItem(q)
end
ns.GuideStartItem = startItem
local function haveItem(id)
	return ((C_Item and C_Item.GetItemCount and C_Item.GetItemCount(id)) or 0) > 0
end
-- a quest an item starts, not in your log, on its first step in the route (the step to get the item, "a" where the
-- route takes it, wowgold.journey's Quest.objstart; else its objectives' or its hand-in's) when that item isn't one its own objectives' mobs drop (ownDrop's): the step gets you the item from an object
-- that holds it (a sure thing: not a mob's drop, often a rare one, which you're not sent to farm), or has you use it
-- once it's in your bags. The item, or nil. (2026-12-01 in game, the owner at Chen's Empty Keg, in a keg on the ground
-- in the Barrens: "why dont we pick this quest up?": nothing sent you to the item, and a hand-in step waited for a quest
-- not in your log)
local function startItemStep(st, e)
	if e or not (st and st.q and GS.steps and GS.InGuide(st.q) and (GS.steps.firstK[st.q] or "a") == st.k) then return nil end
	local id = startItem(st.q)
	if not id or ownDrop(st.q) then return nil end
	local it = ns.QItem(id)
	if haveItem(id) or (it and it.objects and #it.objects > 0) or (ns.QuestStock and select(2, ns.QuestStock(id, 1)) > 0) then return id end
end

-- a route quest you've passed over: grey now, not done and not in your log, and one you could have done (your class
-- and race, not ruled out by another you did; not a profession's, which the route doesn't count on: wowgold.journey's
-- select). Its XP is owed, as a left-out dungeon or group quest's is, and the
-- route's spare quests make it up (2026-11-25, the play-through: an Orc warlock on Fast passed over dozens of the
-- route's quests by 35 and ground 14 levels with the route's spare quests, there for that, all off). The quest, or nil
-- (each quest's XP and the quests it rules out, not the quest: 2026-11-27, the owner: "look into the 2 MB built at
-- login"; it held every decoded quest under your level, ~1.1 MB at 60, the quest cache's weak entries kept alive)
local function passedOver(q, level, log)
	local lvl = ns.QuestLevelOf(q)
	if not lvl or lvl > ns.QuestGreyLevel(level) or log[q] then return nil end
	local P = passedCache[q]
	if P == nil then
		local Q = ns.Quest(q)
		if Q and not (Q.skill or (Q.cls and Q.cls > 0 and ns.ClassIn and not ns.ClassIn(Q.cls))
			or (Q.races and Q.races > 0 and ns.RaceIn and not ns.RaceIn(Q.races))) then
			P = { xp = Q.gx or Q.xp or 0, excl = Q.excl }
		else
			P = false
		end
		passedCache[q] = P
	end
	if not P then return nil end
	for _, x in ipairs(P.excl or {}) do if ns.QuestDone(x) or log[x] then return nil end end
	return P
end

-- the quests a quest still to come on the route needs first: its prerequisites, the part before it in its chain
-- (worked out when asked, again after your quests change: the guide's events mark it)
local LOW_NEAR = 150   -- yards: a grey quest's objectives this near are still done (the levelling route), else left
-- ...or anywhere on the map you're on while its hand-in still pays well: LOW_PAYS levels under you at most, where the
-- game still gives 60% of its XP (80% at 6). Gray starts at 6 under from level 10 (7 from 20, 8 from 30), so a quest
-- taken a level before it turned gray was left and offered for dropping at 80% (2026-12-05 in game, the owner's Wild
-- Hearts, a level 11 quest in Silverpine taken at 16 and gone from his log by 17, its objectives on the map he was on)
do
local LOW_PAYS = 7
-- (2026-12-08 in game, the owner at 25 on Blood Feeders, a level 19 quest: "why am I doing quests with mobs that give no
-- exp?" Its hand-in, 1,160 XP for ~7-11 minutes, beat his ~5.9k an hour; at 26 its 870 wouldn't. So: kept while its
-- hand-in's XP a minute is at least your own pace (the XP per hour bar, ns.XPPerHour: the last hour, 5 minutes of it at
-- least), else the route's at your level (ns.RoutePace); with neither, LOW_PAYS levels as before)
-- (2026-12-12 in game, the owner at 28 on Elixir of Suffering, 180 XP, its follow-up 1,750: what it pays counts the
-- quests after it in its chain that need it (CHAIN_ON at most) and the kills that still give you XP, not its own
-- hand-in alone)
local CHAIN_ON = 3
-- a kill's XP at your level (the game's: a mob over you 5% more a level, 4 at most; one under you less by its share of
-- the zero difference; gray, none)
local function zeroDiff(l)
	return (l < 8 and 5) or (l < 10 and 6) or (l < 12 and 7) or (l < 16 and 8) or (l < 20 and 9) or (l < 30 and 11)
		or (l < 40 and 12) or (l < 45 and 13) or (l < 50 and 14) or (l < 55 and 15) or (l < 60 and 16) or 17   -- (17 at 60: the game's)
end
local function killXP(level, mob)
	if mob <= ns.GreyLevel(level) then return 0 end
	local base = level * 5 + 45
	if mob >= level then return base * (1 + 0.05 * math.min(mob - level, 4)) end
	return base * (1 - (level - mob) / zeroDiff(level))
end
-- the kills a quest's objectives take (a kill a mob or an item) and what they pay at your level, their mobs' middle
local function questKillXP(Q, level)
	local n = 0
	for _, list in ipairs({ Q.obj and Q.obj[1] or {}, Q.obj and Q.obj[3] or {} }) do
		for _, id in ipairs(list) do n = n + ((Q.counts and Q.counts[id]) or 1) end
	end
	if n == 0 then return 0 end
	local sum, k = 0, 0
	for nid in pairs(ns.QuestMobSet and ns.QuestMobSet(Q.id) or {}) do
		local m = ns.QNpc(nid)
		if m and m.min then
			sum, k = sum + killXP(level, ((m.min) + (m.max or m.min)) / 2), k + 1
		end
	end
	return k > 0 and n * sum / k or 0
end
ns.GuideKillXP = killXP   -- (tests)
-- what a gray quest pays: its hand-in at your level, the minutes it takes, that an hour and the pace it beat or not.
-- Its XP and minutes kept WORTH_FOR seconds a quest at a level (the guide's passes ask for each quest with its XP cut, each pass: the speed
-- check's stress camp +27% work without it, 2026-12-12)
local WORTH_FOR, worthKept, worthN = 30, {}, 0
local worthOf
function ns.GuideLowWorth(q, level)
	local now = GetTime and GetTime() or 0
	local k = worthKept[q]
	local base
	if k and k.level == level and now - k.at < WORTH_FOR then
		base = k.w
	else
		base = worthOf(q, level) or false
		if not k then
			worthN = worthN + 1
			if worthN > 400 then worthKept, worthN = {}, 1 end
		end
		worthKept[q] = { level = level, at = now, w = base }
	end
	if not base then return nil end
	-- (your pace each time: it moves as you play)
	local xp, mins = base.xp, base.mins
	local pace, own = ns.XPPerHour and ns.XPPerHour() or nil, true
	if not pace then pace, own = ns.RoutePace and ns.RoutePace(level) or nil, false end
	if not (mins and mins > 0 and pace and pace > 0) then return { xp = xp, lvl = base.lvl, mins = mins } end
	local perHour = xp / mins * 60
	return { xp = xp, lvl = base.lvl, mins = mins, perHour = perHour, pace = pace, own = own, pays = perHour >= pace }
end
worthOf = function(q, level)
	local lvl, Q = ns.QuestLevelOf(q), ns.Quest(q)
	if not (lvl and Q and Q.xp and Q.xp > 0 and ns.QuestXPCut) then return nil end
	local xp = ns.QuestXPCut(Q.xp, level, lvl) + questKillXP(Q, level)
	local mins = Q.mins
	-- (the quests after it that need it: their hand-ins and minutes too)
	local nq, seen = Q.nxt, { [q] = true }
	for _ = 1, CHAIN_ON do
		if not nq or seen[nq] or ns.QuestDone(nq) then break end
		seen[nq] = true
		local N, nl = ns.Quest(nq), ns.QuestLevelOf(nq)
		if not (N and nl and N.xp) then break end
		xp = xp + ns.QuestXPCut(N.xp, level, nl) + questKillXP(N, level)
		if mins and N.mins then mins = mins + N.mins end
		nq = N.nxt
	end
	return { xp = xp, lvl = lvl, mins = mins }
end
function ns.GuideLowPays(q, level)
	local w = ns.GuideLowWorth(q, level)
	if w and w.pays ~= nil then return w.pays end
	local lvl = ns.QuestLevelOf(q)
	return lvl ~= nil and level - lvl <= LOW_PAYS
end
-- the quest after it in its chain, still to do (its XP in what this one pays: GuideLowWorth), or nil
function ns.GuideChainNext(q)
	local Q = ns.Quest(q)
	local n = Q and Q.nxt
	return (n and n ~= q and not ns.QuestDone(n)) and n or nil
end
-- a quest whose objectives are right here doesn't pay its time unless what's left of it is quick: LOW_QUICK minutes
-- or less, its minutes by the share of its objectives still to do (your quest log's counts). 2026-12-12 in game, the
-- owner 81 yards from Elixir of Suffering's camp, about 17 minutes for 144 XP: "got me killing grey mobs"
local LOW_QUICK = 2
function ns.GuideLowQuick(q, e)
	local Q = ns.Quest(q)
	local mins = Q and Q.mins
	if not mins then return false end
	local have, need = 0, 0
	for _, o in ipairs(e and e.objectives or {}) do
		local n = type(o.need) == "number" and o.need or 1
		local h = o.done and n or (type(o.have) == "number" and math.min(o.have, n)) or 0
		have, need = have + h, need + n
	end
	local left = need > 0 and (1 - have / need) or 1
	return mins * left <= LOW_QUICK
end
-- the game cuts a quest's XP from this many levels under you (80%, then 60, 40, 20, 10): such a quest's objectives and
-- its taking are judged as a gray one's are (GuideLowPays), not only once it's gray
GS.CUT_FROM = 6
-- are a quest's mobs gray for you (no XP each kill)? true when every one it kills or loots from is at GreyLevel or under
function ns.QuestMobsGray(q, level)
	local any = false
	for nid in pairs(ns.QuestMobSet and ns.QuestMobSet(q) or {}) do
		local n = ns.QNpc(nid)
		local top = n and (n.max or n.min)
		if not top then return false end
		if top > ns.GreyLevel(level) then return false end
		any = true
	end
	return any
end
-- the step's words for a quest whose mobs give you no XP (a gray quest's, or a green one's over-leveled mobs):
-- "its mobs give no XP; the hand-in pays 1.2k XP (~8k an hour, your pace 5.9k)". nil when its mobs do give XP
function ns.GuideLowWords(q, level)
	if not ns.QuestMobsGray(q, level) then return nil end
	local w = ns.GuideLowWorth(q, level)
	if not w then return nil end
	local k = function(n) return n >= 1000 and string.format("%.1fk", n / 1000) or tostring(math.floor(n + 0.5)) end
	local s = string.format("its mobs give no XP; the hand-in pays %s XP", k(w.xp))
	if w.perHour then
		s = s .. string.format(" (~%s an hour, %s %s)", k(w.perHour), w.own and "your pace" or "the route's",
			k(w.pace))
	end
	return s
end
end
-- Only quests still to come you'd do count: a gray one the levelling route leaves (not a class quest, not the
-- completionist's) needs nothing first, and what it needs is needed only for another that counts (2026-12-06 in game,
-- the owner at 23 in Mulgore, sent to Winterhoof Cleansing, a level 6 quest: "a grey quest". Its chain, Thunderhorn
-- Totem to Thunderhorn's Report, levels 7-10, all gray, kept it "needed later")
local needCache, needLevel, needAll, needRoute = nil, nil, nil, nil
GS.needDirty = true   -- (the guide's events mark it: a quest handed in, taken or dropped, Guide.lua)
local function neededLater(level)
	level = level or (UnitLevel and UnitLevel("player")) or 1
	if needCache and not GS.needDirty and needLevel == level and needAll == GS.completionist and needRoute == GS.steps then
		return needCache
	end
	local function counts(id)
		if ns.QuestDone(id) then return false end
		if GS.completionist or GS.inClass[id] then return true end
		local lvl = ns.QuestLevelOf(id)
		return not (lvl and grey(lvl, level))
	end
	local out, work = {}, {}
	local function need(x)
		if not out[x] then out[x] = true; work[#work + 1] = x end
	end
	local function needsOf(id)
		local Q = ns.Quest(id)
		if Q then
			for _, x in ipairs(Q.pre or {}) do need(x) end
			for _, x in ipairs(Q.pre1 or {}) do need(x) end
		end
		local b = GS.before and GS.before[id]
		if type(b) == "number" then need(b) elseif b then for _, y in ipairs(b) do need(y) end end
	end
	-- (each of the route's quests looked at, ~10 ms in all after a quest's taken or handed in: in a guide pass, a share a
	-- frame, Guide.lua's GuideSlice; 2026-12-07, Details > Speed's "Guide: working out the steps")
	local slice = ns.GuideSlice
	for id in GS.EachInGuide() do
		if slice then slice() end
		if counts(id) then needsOf(id) end
	end
	-- (what a needed quest needs first is needed too, gray or not: the chain up to one that counts)
	while #work > 0 do
		local x = table.remove(work)
		if not ns.QuestDone(x) then needsOf(x) end
	end
	needCache, GS.needDirty, needLevel, needAll, needRoute = out, false, level, GS.completionist, GS.steps
	return out
end
ns.GuideNeededLater = neededLater   -- (tests)

-- a route quest whose objectives a dungeon has too, and whose mobs out in the world are all elite camps: with Dungeon
-- quests on, its objectives wait for that dungeon's run (2026-11-29 in game, the owner: Deviate Hides "is being offered
-- but its alot better to do this quest in the wailing caverns dungeon"; asked, "Elite outside only": Power Stones,
-- ordinary mobs outside, stays on the route). The accept stays where the route has it; the Next box
-- suggests the run at its level (ns.DungeonAdvice), and the hand-in comes back once it's done. Worked out once a quest.
-- One whose objectives come from nothing out in the world waits too (2026-12-03 in game, the owner at level 18, Arugal
-- Must Die's Head of Arugal from the dungeon's last boss: the route's step pointed at its giver, Dalar Dawnweaver, the
-- only place it had; "why is this pointing at the giver and not where the mob could be?")
-- 2026-12-06 in game, the owner at Ratchet on a Tauren warrior at 24, Blueleaf Tubers in his log: "Collect 6 Blueleaf
-- Tuber · Mebok Mizzyrix · 2 yd", "this quest is wrong I'm meant to go do something somewhere else". The tubers grow only
-- in Razorfen Kraul; its other objectives (the crate with holes and the manual beside Mebok) counted as "picked up out
-- there", so it never waited for the run, and the step fell back to its giver. Now each objective is judged on its own
-- (GS.objWhere), the ones at the quest's giver set aside (taken with the quest), and in your log only the open ones.
-- objWhere(Q): each objective's key (ns.ObjectiveTargets': "n<npc>", "o<object>", "i<item>") -> 2 found somewhere out in
-- the world, 1 only in elite camps out there (Danger.lua's ns.CampElite), 0 nowhere out there (inside a dungeon, or a
-- place the data hasn't); .at[key]: found only at the quest's giver (TOOL_PCT map percent: a crate or a manual beside
-- them, the stick they hand you, Q.src); .main: the keys not at the giver (all of them when every one is)
local TOOL_PCT = 1.5
local objWhereCache, objWhereData = {}, nil
function GS.objWhere(Q)
	if objWhereData ~= ns.qdb then objWhereCache, objWhereData = {}, ns.qdb end
	local W = objWhereCache[Q.id]
	if W then return W end
	W = { at = {}, main = {} }
	local gsp = {}
	for _, id in ipairs(Q.start and Q.start[1] or {}) do local n = ns.QNpc(id); if n and n.spawns then gsp[#gsp + 1] = n.spawns end end
	for _, id in ipairs(Q.start and Q.start[2] or {}) do local o = ns.QObject(id); if o and o.spawns then gsp[#gsp + 1] = o.spawns end end
	local function atGiver(sp)   -- every spot of sp beside one of the giver's (false with none)
		local any = false
		for area, pts in pairs(sp or {}) do
			for i = 1, #pts - 1, 2 do
				local ok = false
				for _, g in ipairs(gsp) do
					local gp = g[area]
					for j = 1, gp and #gp - 1 or 0, 2 do
						if (gp[j] - pts[i]) ^ 2 + (gp[j + 1] - pts[i + 1]) ^ 2 <= TOOL_PCT ^ 2 then ok = true; break end
					end
					if ok then break end
				end
				if not ok then return false end
				any = true
			end
		end
		return any
	end
	local function npcW(n)
		local w = 0
		for area in pairs(n and n.spawns or {}) do
			if not (ns.CampElite and ns.CampElite(area, n.name) == true) then return 2 end
			w = 1
		end
		return w
	end
	local function objW(o) return (o and o.spawns and next(o.spawns)) and 2 or 0 end
	local keys = {}
	for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do
		local n, k = ns.QNpc(nid), "n" .. nid
		W[k], W.at[k] = npcW(n), n and atGiver(n.spawns) or nil
		keys[#keys + 1] = k
	end
	for _, oid in ipairs(Q.obj and Q.obj[2] or {}) do
		local o, k = ns.QObject(oid), "o" .. oid
		W[k], W.at[k] = objW(o), o and atGiver(o.spawns) or nil
		keys[#keys + 1] = k
	end
	for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do
		local it, k = ns.QItem(iid), "i" .. iid
		local w, at, any = 0, true, false
		for _, nid in ipairs(it and it.npcs or {}) do
			local n = ns.QNpc(nid)
			w = math.max(w, npcW(n)); any = true
			if not (n and atGiver(n.spawns)) then at = false end
		end
		for _, oid in ipairs(it and it.objects or {}) do
			local o = ns.QObject(oid)
			w = math.max(w, objW(o)); any = true
			if not (o and atGiver(o.spawns)) then at = false end
		end
		if it and it.vendors and #it.vendors > 0 then w, at = 2, false end   -- (bought: GuideWhere's "Buy")
		W[k], W.at[k] = w, (iid == Q.src or (any and at)) or nil
		keys[#keys + 1] = k
	end
	for _, k in ipairs(keys) do if not W.at[k] then W.main[#W.main + 1] = k end end
	if #W.main == 0 then W.main = keys else W.split = #W.main < #keys or nil end   -- (split: some at the giver, some not)
	objWhereCache[Q.id] = W
	return W
end

-- a route quest whose objectives are done in its dungeon's run (Dungeons.lua's ns.DungeonOfQuest), not along the route:
-- none of them found out in the world (inside only: whatever Dungeon quests says, there's nowhere else to do it), or,
-- with Dungeon quests on, only in elite camps out there. e: the quest in your log (its open objectives are what's left);
-- without it, every objective not at the quest's giver (GS.objWhere). Worked out once a quest without e.
local forRunCache, forRunData = {}, nil
local function forRun(q, e)
	if not ns.DungeonOfQuest then return false end
	if forRunData ~= ns.qdb then forRunCache, forRunData = {}, ns.qdb end
	local best = not e and forRunCache[q] or nil
	if best == nil then
		local Q = ns.DungeonOfQuest(q) and ns.Quest(q)
		if not Q then
			best = 2
		else
			local W, keys = GS.objWhere(Q), nil
			if e and e.objectives and #e.objectives > 0 then
				keys = {}
				local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, e.objectives) or {}
				local told = true   -- (an open one Goldfang can't tell: the quest's objectives as without e)
				for i, o in ipairs(e.objectives) do
					if not o.done then
						if tg[i] then keys[#keys + 1] = tg[i].key else told = false end
					end
				end
				if #keys == 0 or not told then keys = W.main end
			else
				keys = W.main
			end
			best = #keys > 0 and 0 or 2
			for _, k in ipairs(keys) do best = math.max(best, W[k] or 2) end
		end
		if not e then forRunCache[q] = best end
	end
	if best == 0 then return true end
	local s = ns.db and ns.db.settings
	return best == 1 and s and s.dungeonQuests ~= false and ns.CampElite ~= nil or false
end
ns.GuideForRun = forRun   -- (tests)

-- a group quest whose mob comes only when you call it with an item you have to find first: { [quest] = item }. Nothing
-- of it is on the route until the item, or the one that starts the quest, is in your bags; then the guide asks
-- (GuideGroupAsk). 2026-12-28 in game, the owner sent to "Kill Witherbark Goliath", who only comes when a mallet the
-- cave's trolls drop is used on the gong there: "been in the cave for ages, where's this mob?"
local SUMMON_WITH = { [92707] = 216483 }
ns.GuideSummons = SUMMON_WITH   -- (its item come or gone works the steps out again: Guide.lua's guideBags)
function ns.GuideSummonWith(q) return SUMMON_WITH[q] end
local function soloOut(q, Q)   -- (a dungeon or group quest you've left out)
	local s = ns.db and ns.db.settings
	if not s then return false end
	local with = SUMMON_WITH[q]
	if with and not haveItem(with) and not (startItem(q) and haveItem(startItem(q))) then return true end
	if s.dungeonQuests == false and ns.DungeonOfQuest and ns.DungeonOfQuest(q) then return true end
	if Q and Q.grp and (s.groupQuests == false or (ns.db.groupChoice and ns.db.groupChoice[q] == "skip")) then return true end
	if Q and Q.craft and ns.db.craftChoice and ns.db.craftChoice[q] == "skip" then return true end   -- (GuideCraftAsk)
	return false
end

-- held for a camp well over you (2026-11-27, the owner, on a level 6 priest sent to Seeking Refuge, an escort whose
-- giver stands on the edge of the Vile Fin camp: "come back at level 8"). Danger.lua's ns.DangerLift, the arrow's own
-- check: per quest, the level its giver is clear from (g) and its objectives (o, the highest of them), with the camp
-- that holds each (gc, oc); worked out once (level apart, it's the data's). Not a group or elite quest (that's played
-- with a group: Settings > Group quests), nor a dungeon run's (st.dungeon, state below).
-- What's held, measured on the play-through to 60 (--camps --field, Orc, Undead, Human and Night Elf warriors and an
-- Undead priest, 2026-11-27): every quest so placed (escorts = false) is +5 to +26 h to 60 (+6 to +21 with the route
-- planned for it, journey.CAMP_HOLD), as ~100 quests a run are put off and gone back for or lost; escorts alone, done
-- last in the zone when it has nothing else left (release), -0.1 to +1.0 h, and +0.2 h at most to 25
local HOLDS = {
	escorts = true,   -- only escorts (the owner's case: an escort drags you through what's round its giver)
	behind = true,    -- (GuideSteps) one open now in a zone the route has left isn't gone back for
	release = 5,      -- levels: the zone you're in has nothing else left, a hold this near its end is lifted, if it's of
	                  -- this visit to the zone (Guide.lua; -1: none). 1 was +1.9 h to 60 on average, Orc +5.6 (2026-12-27)
}
ns.GuideHolds = HOLDS   -- (tests, the play-through's experiments)
local HOLD = true
local holdCache, holdFor = {}, nil   -- (for the quest data it was worked out from)
-- (kept from one session to the next, GoldfangDB.holdKept, for the same quest data and Goldfang version: a quest's hold
-- hangs on the data alone, and working them all out again was ~40% of the first pass after a login, 2026-12-12)
local function holdStore()
	if not ns.db then return {} end
	local meta = C_AddOns and C_AddOns.GetAddOnMetadata
	local stamp = tostring(ns.qdbAt) .. ":" .. tostring(ns.qdbGuideAt) .. ":"
		.. tostring(meta and meta("Goldfang_Guide", "Version") or "")
	local k = ns.db.holdKept
	if not (k and k.stamp == stamp and type(k.h) == "table") then
		k = { stamp = stamp, h = {} }
		ns.db.holdKept = k
	end
	return k.h
end
-- the level you fight at for a quest's objectives: its kill objectives' mobs and its items' droppers, each kind by how
-- many of it there are (a named one, under FIGHT_POP spawns, only when there's nothing else), at the middle of its
-- levels; and the lowest and highest of them, and the commonest's name. nil when it has no mobs to fight
-- (2026-12-01 in game, the owner, a level 12 sent to Harpy Raiders, a level 15 quest whose talons drop from harpies of
-- 14 to 18 all over one camp: "why am i being sent here at level 12?")
local FIGHT_POP = 5
local FIGHT_TOP = 63    -- levels: an NPC over this isn't a mob (Forever's 9999)
local FIGHT_NEAR = 3    -- levels over the quest's: a kind at most this far over it is one it's done on
local OWN_OVER = 2      -- levels: objectives whose fight is more than this over you wait (wowgold.journey: HARD_OVER - 1)
local function fightLevel(Q, q)
	local kinds = ns.QuestMobSet(q)
	local rows, common = {}, false
	-- (what drops its items is fought whatever its reaction: a neutral beast is marked as no faction's enemy, as a friendly
	-- NPC is. 2026-12-13 in game, the owner's level 29 warrior sent to Hardened Shells, its shells off Sparkleshell
	-- tortoises of 30 to 35, neutral, in the Shimmering Flats: "they're clearly too high level for me". Every one was
	-- passed over as a friendly NPC, so the quest had no fight level and was never held. With GuideText's droppers by level:
	-- the play-through to 60, Orc +0.5 h, Human +1.3 h; wowgold.camps' twin left as it was, see there)
	local drops = {}
	for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do
		local it = ns.QItem(iid)
		for _, nid in ipairs(it and it.npcs or {}) do drops[nid] = true end
	end
	for nid in pairs(kinds) do
		local n = ns.QNpc(nid)
		-- (not WoW Forever's level 9999: an NPC no mob is, an escort's or an event's; HOLD_TOP in Danger.lua)
		-- (and not a friendly one: an objective to speak to someone, Great Bear Spirit, Cairne for Exploring the Horde)
		if n and n.min and n.max and n.max <= FIGHT_TOP and (n.f == nil or n.f == "" or drops[nid]) then
			local count = 0
			for _, pts in pairs(n.spawns or {}) do count = count + math.floor(#pts / 2) end
			rows[#rows + 1] = { n = n, count = count }
		end
	end
	-- (the kinds you can fight at the quest's own level, FIGHT_NEAR over it at most: an item many mobs drop is had
	-- from those, not from the ones half a world away 20 levels up; none of them, and it's not held: the data's odd)
	local qlvl = Q.lvl or 0
	local near = {}
	for _, r in ipairs(rows) do if r.n.min <= qlvl + FIGHT_NEAR then near[#near + 1] = r end end
	rows = near
	for _, r in ipairs(rows) do if r.count >= FIGHT_POP then common = true end end
	local sum, w, lo, hi, top = 0, 0, nil, nil, nil
	for _, r in ipairs(rows) do
		if not common or r.count >= FIGHT_POP then
			local c = math.max(1, r.count)
			sum, w = sum + c * (r.n.min + math.min(r.n.max, r.n.min + 2)) / 2, w + c   -- (a spread of 2 at most: 16-60)
			lo, hi = math.min(lo or r.n.min, r.n.min), math.max(hi or r.n.max, r.n.max)
			if not top or c > top.count then top = { name = r.n.name, count = c } end
		end
	end
	if w == 0 then return nil end
	return sum / w, lo, hi, top.name
end

local function holdOf(q)
	if holdFor ~= ns.qdb then holdCache, holdFor = holdStore(), ns.qdb end
	local h = holdCache[q]
	if h ~= nil then return h end
	h = false
	local Q = HOLD and ns.DangerLift and ns.Quest(q)
	if Q and not Q.grp then
		-- (a share a frame in a guide pass: a quest whose items twenty kinds of mob drop was ~26 ms in one go the first time
		-- it was asked, after each new version: holdStore. 2026-12-26, the owner's Details > Speed, 30-40 ms in Desolace)
		local pause = ns.GuideSlice
		local qlvl = ns.QuestLevelOf(q) or Q.lvl
		-- (its own objective mobs, by name as the camps have them: killing them is the quest)
		local own, things = {}, {}
		for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do
			local n = ns.QNpc(nid)
			if n then own[n.name] = true; things[#things + 1] = n.spawns end
		end
		for _, oid in ipairs(Q.obj and Q.obj[2] or {}) do
			local o = ns.QObject(oid)
			if o then things[#things + 1] = o.spawns end
		end
		for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do   -- (an item: where it's found, all of it, one objective)
			local it = ns.QItem(iid)
			local all = {}
			for _, nid in ipairs(it and it.npcs or {}) do
				pause("holds: who drops it")
				local n = ns.QNpc(nid)
				if n then
					own[n.name] = true
					for a, pts in pairs(n.spawns or {}) do
						local t = all[a] or {}; all[a] = t
						for i = 1, #pts do t[#t + 1] = pts[i] end
					end
				end
			end
			for _, oid in ipairs(it and it.objects or {}) do
				local o = ns.QObject(oid)
				for a, pts in pairs(o and o.spawns or {}) do
					local t = all[a] or {}; all[a] = t
					for i = 1, #pts do t[#t + 1] = pts[i] end
				end
			end
			if next(all) then things[#things + 1] = all end
		end
		local s = Q.start
		local who = s and ((s[1] and s[1][1] and ns.QNpc(s[1][1])) or (s[2] and s[2][1] and ns.QObject(s[2][1])))
		local g, gc = 0, nil
		if who then g, gc = ns.DangerLift(who.spawns, Q.escort, own, qlvl) end
		local o, oc = 0, nil
		for _, sp in ipairs(things) do
			pause("holds: a camp")
			local l, c = ns.DangerLift(sp, Q.escort, own, qlvl)
			if l > o then o, oc = l, c end
		end
		-- (its own mobs: its objectives, not taking it, wait till you're within OWN_OVER of the level you'd fight at, or of
		-- the quest's, the higher; wowgold.journey's olvl)
		local own_, ownc = 0, nil
		pause("holds: its own mobs")
		local fl, flo, fhi, fname = fightLevel(Q, q)
		if fl then
			-- (by its mobs, not the quest's own level: 2026-12-26 in game, the owner, 33, among the Slitherblade naga of 32 to 35 for a
			-- level 36 quest, sent 2,380 yards off to take another: "trying to send me back a long way to pick up a quest
			-- before doing the quests where I am, doesn't make sense to me")
			-- (the play-through to 60, with the quests done alongside: all ten races quicker, 2.3 h; the quest's level capped at
			-- its highest mob's, 1.8 h)
			own_ = math.floor(fl) - OWN_OVER
			ownc = { name = fname, lo = flo, hi = fhi, f = "", own = true }
		elseif Q.escort and qlvl and not next(own) then
			-- (an escort whose attackers the data doesn't have goes by the quest's level, and isn't taken before: taking it
			-- starts it. 2026-12-26 in game, the owner, 33, on the level 38 Gizelton Caravan: "first pack of mobs that spawns
			-- was level 40", "failed the quest on the first pack". Neither route had held any of its 24 and 30 such escorts)
			own_ = qlvl - OWN_OVER
			ownc = { name = "", lo = qlvl, hi = qlvl, f = "", own = true, escort = true }
		end
		if g > 1 or o > 1 or own_ > 1 then h = { g = g, gc = gc, o = o, oc = oc, own = own_, ownc = ownc, escort = Q.escort } end
	end
	holdCache[q] = h
	return h
end
-- the step held at your level: the level it's offered again at, the camp, and "giver" or "objectives"; else nil
local function heldAt(st, level)
	if st.dungeon or (st.k ~= "a" and st.k ~= "c") then return nil end
	local h = holdOf(st.q)
	if not h then return nil end
	if not (HOLDS.escorts and not h.escort) then   -- (camps: escorts' only, as shipped)
		if st.k == "a" and h.g > level and h.g >= h.o then return h.g, h.gc, "giver" end
		if h.o > level and (st.k == "a" or h.o >= (h.own or 0)) then return h.o, h.oc, "objectives" end
	end
	-- (its own mobs over you: the objectives, every quest)
	if (st.k == "c" or h.ownc and h.ownc.escort) and (h.own or 0) > level then return h.own, h.ownc, "objectives" end
	return nil
end
-- (and the mobs you've died to twice: its steps held till you're past them, Danger.lua's DeathLift; 2026-12-08)
local campHeldAt = heldAt
-- (not one you've been sent to already: a held quest released as the last thing left in a zone, first in the box, was held
-- again as soon as another quest opened, half way there. 2026-12-26 in game, the owner, on the way to Rackmore's key:
-- "it dropped telling me to do the crawler quest completely". Kept while it's in your log: ns.GuideSentTo)
-- (set: "visit" for one released, within HOLDS.release of its hold, as one no longer so, by your deaths, is held again;
-- true for one done beside another, Beside.lua, which lifts no hold. The same day, the owner, 34, with only Ghost-o-plasm
-- Round Up left in Desolace, its spirits 38 and 39 and the route there for it 35 stops later: "at this point I feel I
-- should have been sent somewhere else already". One kept before by 0.29.141 has true too: held again)
function ns.GuideSentTo(q, set)
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local all = ns.db and ns.db.guideSent
	if set == nil then return all and all[me] and all[me][q] or false end
	if not ns.db then return end
	all = all or {}
	ns.db.guideSent = all
	all[me] = all[me] or {}
	all[me][q] = set or nil
end
heldAt = function(st, level)
	local l, c, at = campHeldAt(st, level)
	if l and not (st.k == "c" and l - level <= HOLDS.release and ns.GuideSentTo(st.q) == "visit") then return l, c, at end
	if st.dungeon or (st.k ~= "a" and st.k ~= "c") or not ns.DeathLift then return nil end
	local dl, dc = ns.DeathLift(st.q)
	if dl > level then return dl, dc, "objectives" end
	return nil
end
ns.GuideHeldAt = function(q, k, level)   -- (tests, the play-through's count)
	return heldAt({ k = k or "a", q = q }, level or (UnitLevel and UnitLevel("player") or 1))
end
ns.GuideHoldReset = function() holdCache, holdFor = {}, nil; if ns.db then ns.db.holdKept = nil end end   -- (tests: the camps changed)
ns.GuideCampOf = holdOf   -- (Leave.lua: objectives in a camp well over you aren't offered before you leave)

-- Past 60 (2026-12-17, the owner: "whats the benefit in picking up or doing a quest that we dont hand in", and "take
-- what's needed"): a route quest whose hand-in comes after where you'll be 60 isn't taken. Where that is: from the
-- steps you're on (front, the route's step), the hand-ins still to do in the route's order, each quest's XP, times
-- GS.p60mult for the kills along the way, till they cover the XP you still need to 60. The play-through: quests are
-- 68-71% of the XP to 60, and ~10% of the route's hand-ins aren't made, so a little over 1. Worked out once a level
-- (and when the route changes); never at 60 (Mount money's quests after it), nor on the completionist's path. A quest
-- in your log is kept, as are class quests and a dungeon run's
GS.p60mult, GS.p60margin = 1.0, 300
GS.past60, GS.p60key = nil, nil
function GS.Past60(front, level)
	local S = GS.steps
	GS.p60key = (S and S.n or 0) .. ":" .. level
	GS.past60 = nil
	if not (S and front and ns.XP_TO_NEXT and ns.QuestXPOf) or level >= 60 or GS.completionist or not GS.p60mult then return end
	local need = -((UnitXP and UnitXP("player")) or 0)
	for l = level, 59 do need = need + (ns.XP_TO_NEXT[l] or 0) end
	local kq, got, F = S.kq, 0, nil
	local before = {}   -- (quests handed in by F: not past it, whatever comes after)
	for i = front, S.n do
		local v = kq[i]
		if v % 4 == 2 then
			local q = (v - v % 8192) / 8192
			if not F then
				before[q] = true
				if not ns.QuestDone(q) then
					got = got + ns.QuestXPOf(q) * GS.p60mult
					if got >= need then F = i end
				end
			end
		end
	end
	if not F then return end
	local out, any = {}, false
	for i = F + 1, S.n do
		local v = kq[i]
		if v % 4 == 2 then
			local q = (v - v % 8192) / 8192
			if i <= F + GS.p60margin then before[q] = true   -- (near it: the guide's order isn't the route's, it may come first)
			elseif not before[q] and S.acceptAt[q] then out[q] = true; any = true end
		end
	end
	GS.past60 = any and out or nil
end
-- (after a pass: the steps on show give where you are on the route; again at a new level or route)
function GS.Past60Now(list, level)
	local S = GS.steps
	if not S or GS.p60key == (S.n .. ":" .. level) then return end
	local front
	for k = 1, math.min(#list, 3) do
		local t = list[k]
		if t.i and t.i > 0 and not t.special and not t.cls then front = math.min(front or t.i, t.i) end
	end
	if front then GS.Past60(front, level) end
end
ns.GuidePast60 = function(q) return GS.past60 ~= nil and GS.past60[q] == true end   -- (tests, the play-through)

-- a class quest that only sends you to the next one's giver (nothing to do for it, handed in to them), who's in the zone
-- you're in and gives that one anyway: straight to them. (2026-12-23, the advice review: a paladin of 40 in Stormwind
-- sent to Ironforge for the quest that sends you to Duthorian Rall in Stormwind, who gives the mount's)
-- (from the mount's level only: at 20 a warlock was 1.2 h slower to 60 for it, the errand being on the route's way)
local STRAIGHT_FROM = 38
local function straightOn(p, level)
	if level < STRAIGHT_FROM then return false end
	local P = ns.Quest(p)
	local N = P and P.nxt and P.nxt ~= p and ns.Quest(P.nxt)
	local to = N and N.start and N.start[1] and N.start[1][1]
	if not (to and P.finish and P.finish[1] and P.finish[1][1] == to) then return false end
	-- (only where the guide has that next one: else nothing's left to do there. A warrior of 23 in Ashenvale was flown to
	-- the Barrens for Speak with Ruga, which was gone from the list on landing, and flown back, five times: the play-through)
	if not (GS.steps and GS.steps.acceptAt and GS.steps.acceptAt[P.nxt]) then return false end
	for _, l in pairs(P.obj or {}) do if type(l) ~= "table" or next(l) ~= nil then return false end end
	local no = ns.db and ns.db.notOffered and ns.db.notOffered[ns.PlayerName and ns.PlayerName() or "?"]
	if no and no[P.nxt] and level <= no[P.nxt] then return false end   -- (not without it, then)
	local from = P.start and P.start[1] and P.start[1][1]
	local here = ns.MyArea and ns.MyArea()
	local tz = here and select(2, ns.QWhere(ns.QNpc(to)))
	local fz = tz == here and from and select(2, ns.QWhere(ns.QNpc(from)))
	return fz ~= nil and fz ~= false and fz ~= here and ns.QuestEligible(N, level) == true
end

-- is this step done, or not for you now? (log: your quest log by id)
local function state(st, log, level, skipped)
	local q = st.q
	if skipped[q] or ns.QuestDone(q) then return "done" end
	-- a spare quest not turned on (spareOn, above)
	if GS.steps and GS.steps.spare[q] and not GS.spareOn[q] and not log[q] and not st.dungeon then return "skip" end
	-- a dungeon quest when you've said you don't do them (ns.GuideDungeonAsk; Settings > Dungeon quests), not one of a
	-- run you planned
	if not st.dungeon and ns.db and ns.db.settings.dungeonQuests == false and ns.DungeonOfQuest and ns.DungeonOfQuest(q)
		and not log[q] then
		return "skip"
	end
	local e = log[q]
	if st.k == "a" and startItem(q) then   -- (no giver: the step to get the item that starts it, or use it)
		if e then return "done" end
		local Q, lvl = ns.Quest(q), ns.QuestLevelOf(q)
		if not st.dungeon and soloOut(q, Q) then return "skip" end
		if startItemStep(st, e) and Q and lvl and not grey(lvl, level) and lvl <= level + RED_GAP
			and ns.QuestEligible(Q, level) then
			return "todo"
		end
		return "skip"
	end
	if st.k == "a" then
		if e then return "done" end
		-- (handed in after where you'll be 60: GS.Past60, above)
		if GS.past60 and GS.past60[q] and not st.cls and not st.dungeon then return "skip" end
		local Q = ns.Quest(q)
		-- you're past it: the next in its chain is done or in your log (a breadcrumb to a quest you went straight to)
		if Q and Q.nxt and Q.nxt ~= q and (log[Q.nxt] or ns.QuestDone(Q.nxt)) then return "done" end
		local lvl = ns.QuestLevelOf(q)
		-- a class quest in a chain isn't too low: it leads to your abilities (a level 29 warrior can still start the
		-- chain to the Brutal Armor)
		-- (the completionist does even grey ones; so does a dungeon run you planned)
		local keep = (st.cls and (GS.before[q] or (Q and Q.nxt and Q.nxt ~= q))) or GS.completionist or st.dungeon
		-- (an event's quests are filed at 60 whatever they ask: the level you need is the game's, below)
		if lvl and ((grey(lvl, level) and not keep) or (not st.event and lvl > level + (st.cls and (level < CLASS_LOW_UNDER and CLASS_AHEAD_LOW or CLASS_AHEAD) or RED_GAP))) then return "skip" end
		-- (its XP cut and not paying its time, with the quests after it: not taken. GS.CUT_FROM, GuideLowPays)
		if lvl and not keep and not st.event and level - lvl >= GS.CUT_FROM and not ns.GuideLowPays(q, level) then
			return "skip"
		end
		if not (Q and ns.QuestEligible(Q, level)) then return "skip" end
		if st.cls and straightOn(q, level) then return "skip" end
		-- a group or elite quest when you play solo (Settings: Group quests off)
		if Q.grp and ns.db and ns.db.settings.groupQuests == false then return "skip" end
		-- (2026-11-23, the owner: "yes do all 4": asked once per group or elite quest, on all your characters)
		if Q.grp and ns.db and ns.db.groupChoice and ns.db.groupChoice[q] == "skip" then return "skip" end
		-- (2026-12-11: a crafted item it needs, and you said leave it out: GuideCraftAsk)
		if Q.craft and ns.db and ns.db.craftChoice and ns.db.craftChoice[q] == "skip" then return "skip" end
		-- its giver didn't offer it to you when you talked to them (ns.GuideNotOffered): passed over until you've gained a
		-- level since (2026-11-23 in game: Pa'zula's A Pain in the Neck, an enchanters' quest, for a warlock)
		local no = ns.db and ns.db.notOffered and ns.db.notOffered[ns.PlayerName and ns.PlayerName() or "?"]
		if no and no[q] and level <= no[q] then return "skip" end
		-- the quest before it in its chain comes first while you have it or can take it (2026-11-17: the second part of
		-- A Humble Task was offered beside the first: the data lists no prerequisite); skip that one and this is offered.
		-- One of them done is enough (Call of Fire from any of four trainers)
		local prev = GS.before[q]
		if type(prev) == "number" then prev = { prev } end
		for _, p in ipairs(prev or {}) do if ns.QuestDone(p) then prev = nil; break end end
		for _, p in ipairs(prev or {}) do
			if not skipped[p] and not (st.cls and straightOn(p, level)) then
				local P = ns.Quest(p)
				local pl = P and P.lvl
				-- (one you could take but the route doesn't have, nor asks of this one, isn't waited for: 2026-12-29, the
				-- play-through, Gathering Idols and the six quests from Goblin Invaders on never came, behind Ironband's
				-- Excavation and The Spirits of Stonetalon, which only lead to them)
				local on = GS.steps and GS.steps.acceptAt[p] and (not GS.steps.spare[p] or GS.spareOn[p])
				if log[p] or (on and P and ns.QuestEligible(P, level)
					and not (pl and ((grey(pl, level) and not st.cls) or pl > level + RED_GAP))) then
					return "skip"
				end
			end
		end
		-- (its giver or objectives in a camp well over you: held till you're clear of it, heldAt above)
		if heldAt(st, level) then return "held" end
		return "todo"
	end
	if not e then
		-- (an item quest whose item its own objectives' mobs drop: ownDrop, above)
		if (st.k == "c" and ownDrop(q) and (st.dungeon or not forRun(q))) or startItemStep(st, e) then
			local Q, lvl = ns.Quest(q), ns.QuestLevelOf(q)
			if not st.dungeon and soloOut(q, Q) then return "skip" end   -- (no giver to be asked at: left out here)
			if Q and lvl and not grey(lvl, level) and lvl <= level + RED_GAP and ns.QuestEligible(Q, level) then
				return heldAt(st, level) and "held" or "todo"
			end
		end
		return "skip"
	end
	local lvl = ns.QuestLevelOf(q)
	local low = lvl and grey(lvl, level)
	if st.k == "c" then
		if e.complete then return "done" end
		if not st.dungeon and forRun(q, e) then return "skip" end   -- (done in its dungeon's run: forRun above)
		-- (a group quest in your log you've said no to: its hand-in still comes, if you do it anyway)
		if not st.dungeon and ns.db and ns.db.groupChoice and ns.db.groupChoice[q] == "skip" then return "skip" end
	elseif not ns.ReadyToHandIn(e) then   -- t: its objectives step comes first
		return "skip"
	end
	-- (its XP cut, not gray yet, and not paying its time: its objectives as a gray one's, right here and quick only.
	-- GS.CUT_FROM; 2026-12-12, the owner: "do the gray quest fixes too")
	-- (the quests after it in its chain are in what it pays: GuideLowWorth)
	if not low and st.k == "c" and lvl and level - lvl >= GS.CUT_FROM and not st.cls and not GS.completionist
		and not ns.GuideLowPays(q, level) then
		low = true
	end
	if low and not st.cls and not GS.completionist then return "low" end
	-- (in your log, its objectives in a camp well over you: the rest first, back here when you're clear of it)
	if st.k == "c" and heldAt(st, level) then return "held" end
	return "todo"
end

-- loops (2026-12-06, the owner, at 33-37 quests for hours in the Barrens: "I think we should be doing loops for the most
-- part anyway, go to camp grab quests, make a loop to complete them, hand them in, grab next quests or move on. I don't
-- really see why we'd have 40 quests unless the guide is not handing quests in early enough"). The guide works a zone as
-- one, every visit the route makes to it together, so an accept the route has for a later visit, or one whose quest is
-- done on another map or at a level you're not at yet, was taken whenever its level allowed and carried for hours (the
-- play-through: ~10 of a mean 15-18 quests in the log were finished ones waiting, deliveries for zones 10-40 h on). An
-- accept whose next step (the quest's objectives or hand-in) isn't done on this visit (it's on another map, or its
-- objectives wait for your level) waits while the route comes back to its giver's map before that step: it's taken on
-- the last visit there before it's needed. The visit you're on is the earliest leg of the route on that map with a step
-- yours to do now (the accepts that can wait aside); a later visit counts when it has a step still to come that isn't
-- open now (else it's this one: the zone worked as one). map / held: the two kinds; levels: only a visit back this many
-- levels on (by its quests' levels) is waited for.
-- on = false: measured on the play-through to 60 (Tauren, Orc, Human warriors, Night Elf warrior, Undead priest; --camps
-- --field --bags), 1.2-4.9 h slower (both kinds), 1.4-3.4 (map), 0.6-4.6 (held), -0.1-3.1 (levels 5) for 0.3-2.5
-- fewer quests in the log on average and a peak 0-3 lower; with dungeons and the run rule below, 8-19 h slower. Carrying
-- pays in the play-through: quest mobs on your way are killed as you pass, and the quests you carry are done where the
-- route passes them (in one run 100,000 yd more walked with the gate, the same 1,007 quests handed in).
-- dungeon: "run" (the default), the route's dungeon quests are taken with their run (its pick-ups, once you've planned it:
-- Dungeons.lua), not along the way; a number, from that many levels before the dungeon's lowest level; nil, taken as the
-- route has them. 2026-12-06, the play-through with Dungeon quests on: carried 8-10 dungeon quests at a time, its log at
-- 44-47 and ~50 h with 30+; with "run" 29-41 and 0-22 h, 0.6-11 h quicker to 60 (the number, 0 or 2, was mixed)
local LOOP = { on = false, dungeon = "run", map = true, held = true, levels = 0, heldMin = 0 }
ns.GuideLoop = LOOP   -- (tests, the play-through's experiments)
GS.loopWait, GS.loopFront = {}, {}
-- (the loops' index of the route, made when first asked (the gate is off by default: nothing made at login): each
-- accept's next step, the quest's first objectives or hand-in after it; each leg's next leg on the same map; each leg's
-- first and last step)
local function loopIndex()
	local S = GS.steps
	if S.loop then return S.loop end
	local pend, nxt, legNext, lastAt, first, last = {}, {}, {}, {}, {}, {}
	for i = 1, S.n do
		local kq = S.kq[i]
		local kl = kq % 8192
		local q = (kq - kl) / 8192
		local L = math.floor(kl / 4)
		first[L] = first[L] or i
		last[L] = i
		if kl % 4 == 0 then
			if not S.alts[i] then pend[q] = i end
		elseif pend[q] then
			nxt[pend[q]], pend[q] = i, nil
		end
	end
	for L = #GS.legArea, 1, -1 do
		local A = GS.legArea[L]
		legNext[L], lastAt[A] = lastAt[A], L
	end
	S.loop = { nxt = nxt, legNext = legNext, first = first, last = last, lvl = {} }
	return S.loop
end
-- (a leg's level, about: the middle of its quests' levels, worked out when first asked; the route's own levels aren't in
-- the data. LOOP.levels: a visit back this many levels on or more is waited for, a sooner one isn't worth it, the quest
-- carried meanwhile and done as you pass)
local function legLevel(L)
	local X = loopIndex()
	local v = X.lvl[L]
	if v then return v end
	local S, lv = GS.steps, {}
	for i = X.first[L] or 1, X.last[L] or 0 do
		local kq = S.kq[i]
		local l = ns.QuestLevelOf((kq - kq % 8192) / 8192)
		if l and l > 0 then lv[#lv + 1] = l end
	end
	table.sort(lv)
	v = lv[math.floor((#lv + 1) / 2)] or 0
	X.lvl[L] = v
	return v
end
local function loopNext(st, i, level)   -- (the accept's next step's leg when it isn't done on this visit, and whether it's
	-- its objectives held for your level; else nil)
	local S = GS.steps
	local j = loopIndex().nxt[i]
	if not j then return nil end
	local Lj = math.floor(S.kq[j] % 8192 / 4)
	local A = GS.legArea[st.leg]
	if not A then return nil end
	if LOOP.held and GS.legArea[Lj] == A and S.kq[j] % 4 == 1 then
		local lift = heldAt({ k = "c", q = st.q }, level)
		if lift and lift - level >= LOOP.heldMin then return Lj, true end
	end
	if LOOP.map and GS.legArea[Lj] ~= A then return Lj, false end
	return nil
end
-- (a dungeon quest of the route that waits for its run: LOOP.dungeon. Dungeon quests answered yes only: unanswered, the
-- route's first one asks, GuideChoices.lua's GuideDungeonAsk)
function GS.dungeonWaits(q, level)
	if not (LOOP.dungeon and ns.db and ns.db.settings.dungeonQuests == true and ns.DungeonOfQuest) then return false end
	local id = ns.DungeonOfQuest(q)
	local d = id and ns.Dungeon and ns.Dungeon(id)
	if not d then return false end
	local run = ns.DungeonPlanned and ns.DungeonPlanned()
	return not (run and run.id == id) and (LOOP.dungeon == "run" or level < d.lo - LOOP.dungeon)
end
local function loopWaits(st, i, level, front, fut)
	if st.k ~= "a" or st.cls or st.dungeon or not i or i < 1 then return false end
	if GS.dungeonWaits(st.q, level) then return true end
	-- (a route followed in its own order takes each quest when it means to: 2026-12-29)
	if not LOOP.on or ns.GuideInOrder() then return false end
	local Lj, held = loopNext(st, i, level)
	if not Lj then return false end
	-- the visits to its giver's map after this one, before its next step: its objectives held, any (the route comes back
	-- for them); done on another map, one the route will make (a step in it still to come, not open now: a later visit
	-- whose steps are all open now is this one, the zone worked as one)
	local legNext = loopIndex().legNext
	local back = legNext[front[GS.legArea[st.leg]] or st.leg]
	while back and back <= Lj do
		if (held or fut[back]) and legLevel(back) >= level + LOOP.levels then return true end
		back = legNext[back]
	end
	return false
end
-- a step not open now that's still to come (GuideSteps marks its leg: a visit the route will make): an accept not open
-- yet (your level, the quest before it), or objectives held for your level of a quest in your log; not one gone for
-- good (done, a spare not on, a dungeon or group quest you've left out, gray)
function ns.GuideLoopFuture(st, s, level, log)
	local q = st.q
	if st.k == "c" then return s == "held" and log[q] ~= nil end
	if st.k ~= "a" or log[q] or (GS.steps and GS.steps.spare[q]) or ns.QuestDone(q) then return false end
	if soloOut(q, ns.Quest(q)) then return false end
	local lvl = ns.QuestLevelOf(q)
	return lvl ~= nil and lvl > ns.QuestGreyLevel(level)
end
-- the steps yours to do now (GuideSteps' todo) without the accepts that wait (GS.loopWait: quest -> true)
function ns.GuideLoopFilter(todo, level, fut)
	GS.loopWait, GS.loopFut = {}, fut
	if not (LOOP.on or LOOP.dungeon) or not GS.steps then return todo end
	local front, maybe = {}, {}
	for _, t in ipairs(todo) do
		local st = t.st
		if LOOP.on and st.k == "a" and not st.cls and not st.dungeon and t.i and t.i > 0 and loopNext(st, t.i, level) then
			maybe[t] = true
		else
			local A = GS.legArea[st.leg]
			if A and (not front[A] or st.leg < front[A]) then front[A] = st.leg end
		end
	end
	GS.loopFront = front
	local out = {}
	for _, t in ipairs(todo) do
		if (maybe[t] or LOOP.dungeon) and loopWaits(t.st, t.i, level, front, fut) then
			GS.loopWait[t.st.q] = true
		else
			out[#out + 1] = t
		end
	end
	return out
end
-- is a held step of a zone (area) of a later visit to it than the one you're on? A function of the step (GuideSteps' held):
-- there's work for you now in another zone between the last of the route's stops there you've handed anything in from and
-- its own (2026-12-26, the owner's Desolace at 34: stop 25 done, quests of 38 to 49 at stop 62 let go of)
function GS.LaterVisit(todo, area)
	local S, done, open = GS.steps, {}, {}   -- (legs)
	for i = 1, S and S.n or 0 do
		local kq = S.kq[i]
		local leg = math.floor(kq % 8192 / 4)
		if done[#done] ~= leg and GS.legArea[leg] == area and ns.QuestDone((kq - kq % 8192) / 8192) then done[#done + 1] = leg end
	end
	for _, t in ipairs(todo) do
		if t.key ~= area and t.i and t.i > 0 and not (t.lifted or t.low) then open[#open + 1] = t.st.leg end
	end
	return function(h)
		local at, leg = 0, h.st.leg
		for _, l in ipairs(done) do if l <= leg and l > at then at = l end end
		for _, l in ipairs(open) do if l > at and l < leg then return true end end
		return false
	end
end
-- (talkGroup's next part of a chain, opened by a hand-in at the same NPC: the same rule, by the last pass's visits)
function ns.GuideLoopWaits(st, i, level) return loopWaits(st, i, level, GS.loopFront or {}, GS.loopFut or {}) end

-- the same quest from several givers: the one in your log, else none if one's done, else the nearest you can take
local function resolve(st, log, level, skipped, here, px, py)
	if not st.alts then return st end
	local function as(q) return { k = st.k, q = q, leg = st.leg, cls = st.cls, all = st.alts } end
	for _, a in ipairs(st.alts) do if log[a] then return as(a) end end
	for _, a in ipairs(st.alts) do if skipped[a] or ns.QuestDone(a) then return as(a) end end
	if st.k ~= "a" then return as(st.alts[1]) end
	local best, bd
	for _, a in ipairs(st.alts) do
		local Q = ns.Quest(a)
		if Q and ns.QuestEligible(Q, level) then
			local w = ns.GuideWhere({ k = "a", q = a })
			local d = (w and here and w.area == here and px) and ((w.x - px) ^ 2 + (w.y - py) ^ 2) or 1e9
			if not bd or d < bd then best, bd = a, d end
		end
	end
	return as(best or st.alts[1])
end

-- how far another map is from yours, squared and past any distance on your own (1e9 and up): by the maps' middles in the
-- world, a whole continent more where you'd sail. (2026-12-29: everywhere else was as far as everywhere else, so with none
-- on your map the first in the data won: a Night Elf's spring water was in Stormwind, not in Darnassus next door)
local OTHER_LAND = 40000   -- yards
local offKept = {}
local function offMap(from, to)
	if not from or not to then return 1e9 end
	local key = from * 100000 + to
	local d = offKept[key]
	if d then return d end
	local maps = ns.qdb and ns.qdb.maps
	local a, b = maps and maps[from], maps and maps[to]
	if not (a and b and ns.WorldOf) then return 1e9 + OTHER_LAND * OTHER_LAND * 4 end
	local c1, n1, w1 = ns.WorldOf(a, 0.5, 0.5)
	local c2, n2, w2 = ns.WorldOf(b, 0.5, 0.5)
	if c1 and c1 == c2 then d = 1e9 + (n1 - n2) ^ 2 + (w1 - w2) ^ 2 else d = 1e9 + OTHER_LAND * OTHER_LAND * (c1 and c2 and 1 or 4) end
	if c1 and c2 then offKept[key] = d end   -- (the game doesn't say at once at login)
	return d
end

-- where a step happens: { area, x, y, who } (the nearest spawn on your map if there is one there)
local function nearest(x, myArea, px, py)
	local ba, bp, bi, bd   -- (the place made once, at the end: a table for each nearer one was most of what this made)
	-- (one with spawns on your map: only those, as any of them is nearer than any elsewhere. 2026-12-06, the owner's
	-- profiler at 23 in the Barrens: the target row and button went through every map's spawns of your log's mobs)
	local mine = myArea and x and x.spawns and x.spawns[myArea]
	if mine and #mine >= 2 then
		for i = 1, #mine - 1, 2 do
			local d = px and ((mine[i] - px) ^ 2 + (mine[i + 1] - py) ^ 2) or 0
			if not bd or d < bd then bi, bd = i, d end
		end
		return { area = myArea, x = mine[bi], y = mine[bi + 1] }
	end
	for area, pts in pairs(x and x.spawns or {}) do
		local off = area ~= myArea and offMap(myArea, area)
		for i = 1, #pts, 2 do
			local d = off or (px and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or 0)
			if not bd or d < bd then ba, bp, bi, bd = area, pts, i, d end
		end
	end
	return ba and { area = ba, x = bp[bi], y = bp[bi + 1] } or nil
end

-- the nearest spawn on your map when it's within yards of you, else nil (and nil for a thing with none on your map): the
-- same point nearest() gives, found among the spawns in the squares round you (each spawn list's squares worked out
-- once). The target row asks each second and the target button each redraw, for every mob of your log's quests: going
-- through every spawn of each was ~1.5 ms a time (2026-12-06, the owner's profiler at 23 in the Barrens, "getting
-- stutters"). Without the map's size, nearest()'s answer
local CELL = 3   -- map percent
local cellsOf = setmetatable({}, { __mode = "k" })
local function cells(pts)
	local c = cellsOf[pts]
	if c and c.len == #pts then return c end
	c = { len = #pts, x0 = math.huge, x1 = -math.huge, y0 = math.huge, y1 = -math.huge }   -- (and the box round them)
	for i = 1, #pts - 1, 2 do
		local x, y = pts[i], pts[i + 1]
		if x < c.x0 then c.x0 = x end
		if x > c.x1 then c.x1 = x end
		if y < c.y0 then c.y0 = y end
		if y > c.y1 then c.y1 = y end
		local k = math.floor(pts[i] / CELL) * 1000 + math.floor(pts[i + 1] / CELL)
		local l = c[k]
		if not l then l = {}; c[k] = l end
		l[#l + 1] = i
	end
	cellsOf[pts] = c
	return c
end
-- (a list's points within r of x, y: how many, up to most, and the nearest; the squares round it only, none at once
-- when its box is out of reach)
local function scan(pts, x, y, r, most)
	local c, n, bi, bd = cells(pts), 0, nil, nil
	if x < c.x0 - r or x > c.x1 + r or y < c.y0 - r or y > c.y1 + r then return 0 end
	for cx = math.floor((x - r) / CELL), math.floor((x + r) / CELL) do
		for cy = math.floor((y - r) / CELL), math.floor((y + r) / CELL) do
			local l = c[cx * 1000 + cy]
			for j = 1, l and #l or 0 do
				local i = l[j]
				local d = (pts[i] - x) ^ 2 + (pts[i + 1] - y) ^ 2
				if d <= r * r then
					n = n + 1
					if n == most then return n end
					if not bd or d < bd or (d == bd and i < bi) then bi, bd = i, d end
				end
			end
		end
	end
	return n, bi
end
local function nearestWithin(x, area, px, py, yards)
	local pts = area and px and x and x.spawns and x.spawns[area]
	if not (pts and #pts >= 2) then return nil end
	local map = ns.qdb and ns.qdb.maps and ns.qdb.maps[area]
	local size = map and ns.MapYards and ns.MapYards(map)
	if not (size and size.w > 0 and size.h > 0) then return nearest(x, area, px, py) end
	-- (a circle in map percent round you holding every spawn within yards of you: the nearest spawn of all, if it's
	-- within yards, is in it and is the nearest in it; none in it, none within yards)
	local _, bi = scan(pts, px, py, yards / math.min(size.w / 100, size.h / 100))
	return bi and { area = area, x = pts[bi], y = pts[bi + 1] } or nil
end

local function myArea()
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	if not mapID then return nil end
	parse()
	local area = areaOf(mapID)
	local pos = C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if pos then
		local x, y = pos:GetXY()
		return area, x * 100, y * 100
	end
	return area
end

-- the NPC (true) or object (false) that gives or takes a quest
-- (with myArea, several NPCs: the nearest one on your map, else the first. GuideWhere passes it for class quests, which
-- every trainer gives: 2026-11-28, the play-through, an Orc warrior in Razor Hill was sent to Thunder Bluff for Veteran
-- Uzzek, its first giver of four, with Tarshaw Jaggedscar 300 yards off, 12k yards there and on to the Barrens. For
-- every quest it moved the Human 0.2 h later to 60 and the Undead priest 0.1, the walks after taking other turns)
local function giver(group, myArea, px, py)
	if not group then return nil end
	local ids = group[1] or {}
	local best, bd
	if myArea and #ids > 1 then
		for _, id in ipairs(ids) do
			local n = ns.QNpc(id)
			local pts = n and (n.spawns or {})[myArea]
			for i = 1, pts and #pts or 0, 2 do
				local d = px and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or 0
				if not bd or d < bd then best, bd = n, d end
			end
		end
	end
	if best then return best, true end
	local n = ids[1] and ns.QNpc(ids[1])
	if n then return n, true end
	return group[2] and group[2][1] and ns.QObject(group[2][1]), false
end

-- (for the guide's other files: ns.GuideShared)
GS.grey, GS.RED_GAP, GS.CLASS_LOW_UNDER, GS.CLASS_AHEAD_LOW = grey, RED_GAP, CLASS_LOW_UNDER, CLASS_AHEAD_LOW
GS.CLASS_AHEAD, GS.PATH_NAMES, GS.migratePaths, GS.moneySaved = CLASS_AHEAD, PATH_NAMES, migratePaths, moneySaved
GS.KINDS, GS.trigOf, GS.parse, GS.stays, GS.leftOut, GS.skips = KINDS, trigOf, parse, stays, leftOut, skips
GS.SPARE_UNDER, GS.ownDrop, GS.startItem, GS.haveItem = SPARE_UNDER, ownDrop, startItem, haveItem
GS.startItemStep, GS.passedOver, GS.LOW_NEAR, GS.neededLater = startItemStep, passedOver, LOW_NEAR, neededLater
GS.soloOut, GS.HOLDS, GS.heldAt, GS.state, GS.resolve, GS.nearest = soloOut, HOLDS, heldAt, state, resolve, nearest
GS.myArea, GS.giver, GS.inPlan, GS.nearestWithin, GS.offMap = myArea, giver, inPlan, nearestWithin, offMap
-- how many of a spawn list's points are within r (map percent) of x, y, counting up to most (the squares round it only)
function GS.spawnsNear(pts, x, y, r, most) return (scan(pts, x, y, r, most)) end
