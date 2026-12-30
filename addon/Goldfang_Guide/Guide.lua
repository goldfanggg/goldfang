-- Goldfang Guide: the pass that works out the steps (ns.GuideSteps: the current step and the next few, a frame at a
-- time), what it found (the Next box, Details > Guide, Details > Class quests), the quest log cleanup, and the tick
-- that runs it again as your quests, level and place change. Split 2026-12-05: the route and each step's state are
-- GuideRoute.lua's, a step's words GuideText.lua's, the ordering rules GuideOrder.lua's (GuideRoute.lua says how).
local _, ns = ...
local runIdle = {}   -- dungeon run id -> the quest log version it had none of its quests in (GuideSteps)
local GS = ns.GuideShared
-- (GuideRoute.lua's)
local grey, CLASS_LOW_UNDER, CLASS_AHEAD_LOW = GS.grey, GS.CLASS_LOW_UNDER, GS.CLASS_AHEAD_LOW
local CLASS_AHEAD, KINDS, parse, stays, leftOut = GS.CLASS_AHEAD, GS.KINDS, GS.parse, GS.stays, GS.leftOut
local skips, SPARE_UNDER, startItem, haveItem = GS.skips, GS.SPARE_UNDER, GS.startItem, GS.haveItem
local passedOver, LOW_NEAR, neededLater, soloOut = GS.passedOver, GS.LOW_NEAR, GS.neededLater, GS.soloOut
local HOLDS, heldAt, state, resolve, myArea = GS.HOLDS, GS.heldAt, GS.state, GS.resolve, GS.myArea
-- (GuideText.lua's)
local talkGroup = GS.talkGroup
-- (GuideOrder.lua's)
local CLASS_HERE, replan, hearthFirst, sayHeld = GS.CLASS_HERE, GS.replan, GS.hearthFirst, GS.sayHeld

local questStarters   -- (below: the items in your bags that start a quest)

-- the current step and the next few: { {st, title, sub, where, quests}, ... } (cached until your quests or level change)
local cache
-- a pass a frame at a time (2026-12-02 in game, the owner: "the latest releases ... are making me stutter": a pass took
-- 100 ms at 20 and 570 at 55, a second after every kill for a quest and each 60 yards you went): the steps on show
-- (showing) stay till the new ones are worked out, PASS_MS a frame (ns.GuideRefreshLater, GuideTick)
local PASS_MS = 4   -- (5 before 2026-12-07: with the walk searches, the pins and the minimap in the same frame, ~9 ms.
-- 2.5 tried 2026-12-12, the owner's Goldfang Perf, ~6 slices of 4-5 ms after each fight: worst frames -37%, but +23 to
-- +35% work running around, the passes' leftovers spread over more frames; 3 the same work and no better frames)
local PASS_MIN = 1   -- ms: the least share a frame, whatever else took the frame (ns.FrameUsed: the pins, the Next box)
local showing, pass, slicing, sliceEnd
local holdAgain = false   -- (a pass working its list out again for a hold it began)
local clockMs = debugprofilestop or function() return os.clock() * 1000 end
-- the pass's share of this frame spent: on from here on the next frame (nothing outside a pass). Called between
-- GuideSteps' stages and in the work in them that can be long (Leave.lua's camps). 2026-12-07, Details > Speed in game,
-- "Guide: working out the steps" up to 26 ms a frame for a PASS_MS share: only the loop over the route's steps stopped
-- for the frame, and all that came after it (the order, travel, the town visit, each step's words) ran on in one go
-- where: the pause point ("Guide 497": file and line). A stretch between two of them over STRETCH_MS is noted in Details >
-- Speed as "Guide pass: <from> to <where>" (2026-12-08, the owner: "getting some stutters when killing mobs or looting
-- quest items"; "Every frame: Guide #1" ~8 ms in 1,611 frames, up to 47, a 4 ms share: which stretch, the game's own
-- clock, not the speed check's count of Lua work, which leaves out what the game's calls cost)
local STRETCH_MS = 8
local stretchAt, stretchFrom = nil, nil
local function stretch(where)
	local now = clockMs()
	if stretchAt and now - stretchAt > STRETCH_MS and ns.SpeedSlow then
		ns.SpeedSlow("Guide pass: " .. tostring(stretchFrom) .. " to " .. tostring(where), now - stretchAt)
	end
	stretchAt, stretchFrom = now, where
	return now
end
function ns.GuideSlice(where)
	if not slicing then return end
	if stretch(where or "?") > sliceEnd then coroutine.yield() end
end
-- pcall, in one go: a pass can't pause inside one (Lua 5.1: the pause is an error there, and the words or the check asked
-- for were lost), nor while something's swapped for the call (ns.GuideFrom's place, a quest taken as done; 2026-12-29)
local function whole(was, ...) slicing = was; return ... end
function ns.GuideWhole(fn, ...)
	local was = slicing
	slicing = false
	return whole(was, pcall(fn, ...))
end
-- (what the last whole pass found, for the light ones: GS.memo, below; GuideTrain.lua's trainer watch clears it too)
local MEMO_FOR = 120   -- seconds: a whole pass at least this often whatever happens
-- (keepStep: the walking pass's own, GuideRefreshLater; anything else, a skip, a setting, a plan, is a decision of yours
-- and the step you're walking to is decided again: GuideStepHold)
-- What a pass changes beyond its steps (a plan ended, class quests first turned off, a message in the chat) happens
-- once the pass is kept, not as it runs: one dropped part way through, its frames replaced by a newer one, changed them
-- for nothing (the guide review's stage 6, 2026-12-16). GS.Later(fn) inside a pass: queued till it's kept; outside: now
function GS.Later(fn)
	if GS.afterQ then GS.afterQ[#GS.afterQ + 1] = fn else fn() end
end
local function keptPass()
	local q = GS.afterQ
	GS.afterQ = nil
	for _, fn in ipairs(q or {}) do fn() end
end
function ns.GuideInvalidate(keepStep)
	cache, showing, pass, GS.memo, holdAgain, GS.classNext = nil, nil, nil, nil, false, nil
	if not keepStep then GS.heldStep = nil end
end
-- a choice you made (a click, a setting, a plan, a skip): what the guide holds on to between passes so the step
-- doesn't flip as you walk (a town visit, a step a near-you rule put first, the town step the hearth was kept for)
-- is worked out afresh too, so your choice is first at once. Each module adds its own (ns.guideForgets). 2026-12-15,
-- the owner: class quests first clicked in town waited behind the visit's stops (the guide review's stage 2)
function ns.GuideDecided()
	for _, fn in ipairs(ns.guideForgets or {}) do fn() end
	ns.GuideInvalidate()
end
ns.GuideMemo = function() return GS.memo end   -- (the play-through's check)
-- what you hold that decides steps beyond your log and level: the route's quest-starting items in your bags and your
-- professions with their skill (2026-12-05, the review: looting a quest's starting item or learning a profession left
-- its step skipped by light passes for up to MEMO_FOR)
function ns.GuideHeldSig(S)   -- (through ns: GuideSteps was at Lua 5.1's 60 upvalues)
	if not S.startItems then
		local l, seen = {}, {}
		for q in GS.EachInGuide() do
			local id = startItem(q)
			if id and not seen[id] then seen[id] = true; l[#l + 1] = id end
		end
		table.sort(l)
		S.startItems = l
	end
	local out = {}
	for _, id in ipairs(S.startItems) do if haveItem(id) then out[#out + 1] = id end end
	for _, pr in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do out[#out + 1] = tostring(pr.name) .. (pr.rank or 0) end
	return table.concat(out, ",")
end
ns.GuideParse = function() return parse() end   -- (the play-through's check)

-- where a step in the list ends, for the next step's spot (ns.GuideFrom): a flight, a boat, a hearth or a teleport where
-- it lands, else its place on the map
local function stepEnd(s)
	local to = s.special and s.special.to
	if type(to) == "table" and to.area and to.x then return to end
	return s.mapWhere or s.where
end
-- a step's words made again from your quest log (s.words: how the pass made them): ok, title, sub, where, lines
local function wordsOf(s, log)
	local w = s.words
	if w.kind == "talk" then return ns.GuideWhole(ns.GuideTalkText, w.group, log) end
	if w.kind == "group" then return ns.GuideWhole(ns.GuideGroupText, w.group, log) end
	return ns.GuideWhole(ns.GuideText, s.st, log[s.st.q])
end
-- whether a step's spot on the map and its words are chained from the step before it (chainSpots)
local function chained(s, k) return k > 1 and s.words and not s.special and not s.words.where end
-- each step after the first placed and worded from where the one before it ends, not from you (2026-12-17, the owner: "I
-- noticed map lines moving yesterday, it was on the big map": every step's spot, a camp's group, the nearest of a
-- giver's spawns, was picked from where you stood, so a later step's camp swapped as you walked, and its line and mark
-- on the big map with it). s.mapWhere: the big map's (Pins.lua) and the words'. The steps' order and every rule that
-- weighs a later step by how far it is from you (an objective beside you first, ns.GuideNearFirst) keep s.where, from
-- you: with the chained spots there, the play-through to 60 went from 4.9 h slower (Undead) to 3.3 h quicker (Tauren)
local function chainSpots(list, log)
	for k, s in ipairs(list) do
		s.mapWhere = nil
		if chained(s, k) then
			ns.GuideFrom(stepEnd(list[k - 1]))
			local ok, title, sub, wh, lines = wordsOf(s, log)
			ns.GuideFrom(nil)
			if ok and title then s.title, s.sub, s.lines = title, sub, lines end
			if ok and type(wh) == "table" then s.mapWhere = wh end
		end
	end
end

local function fromCache(c, n)
	if #c.list <= n then return c.list end
	local out = {}   -- (the map asks for more than the Next box shows)
	for i = 1, n do out[i] = c.list[i] end
	return out
end

function ns.GuideSteps(n)
	if not ns.GuideOn() then return {} end
	n = n or 3
	-- (asked outright while the first pass is still on its way (GuideWarm): worked out now, as before it, that pass
	-- dropped. Only the Next box's first draw waits for it, Tracker.lua)
	if showing and showing.warming and not slicing then showing, pass = nil, nil end
	if cache and cache.n >= n then return fromCache(cache, n) end
	if showing and not slicing and showing.n >= n then return fromCache(showing, n) end
	-- (8 at least, whoever asks: the map's and the minimap's route lines too. A pass for 3 cached 3, and their 8 found
	-- the cache short and made a whole pass at once, in one frame, every second: 2026-12-04, the owner's profiler,
	-- Goldfang Guide spikes of 100-230 ms. Callers still get what they asked for)
	local want = n
	n = math.max(n, 8)
	if not holdAgain then GS.afterQ = {} end
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = e end
	local level, skipped = UnitLevel and UnitLevel("player") or 1, skips()
	local here, hx, hy = myArea()
	local path = ns.GuidePath()
	GS.completionist = path == "all"
	-- every step that's yours to do now, and per leg of the route what's left in it: quests, gold and XP (all in); your
	-- class quests aside: here, a trainer or a hand-in elsewhere, objectives elsewhere
	local todo, legs, clsHere, clsAway, clsLater = {}, {}, {}, {}, {}
	local trainT   -- (the training step, when one's due: a long trip out waits for it when the trainer's near)
	local held, heldSeen = {}, {}   -- (steps held for a camp well over you, in the route's order: heldAt)
	-- (each zone's quests left, gold and XP: legs, from the steps in todo)
	local function addToLeg(lg, t)
		local st, key = t.st, t.key
		local L = lg[key]
		if not L then
			L = { key = key, area = GS.legArea[st.leg], quests = {}, n = 0, gold = 0, xp = 0, first = t.i }
			lg[key] = L
		end
		if GS.legRace[st.leg] then L.start = true end
		if not L.quests[st.q] then
			L.quests[st.q], L.n = true, L.n + 1
			local Q = ns.Quest(st.q)
			L.gold = L.gold + (Q and (Q.gv or Q.money) or 0)
			L.xp = L.xp + (Q and (Q.gx or Q.xp) or 0)
			L.mins = (L.mins or 0) + (Q and Q.mins or 5)
		end
	end
	local S, st0 = parse(), {}   -- (one scratch step; a step that stays in a list gets its own table)
	local owed, seen = 0, {}
	-- a light pass (2026-12-02, the owner: "I thought the guide was pre-determined? why does it need to do those look-ups if
	-- it's not relevant?"): when your level, your quest log's quests and the route are as they were at the last whole
	-- pass, only the steps it found could still change are looked at again (not done or left out; or their quest's in your
	-- log, they've givers to choose between by where you are, or they're low ones only offered near you), and what you're
	-- owed and the spare quests it turned on stand. Each kill for a quest and every 60 yards walked were a whole pass, the
	-- route from its first step: 500 ms at 40 and on. Anything else (a skip, a setting: ns.GuideInvalidate) a whole one
	local ids = {}
	for id in pairs(log) do ids[#ids + 1] = id end
	table.sort(ids)
	local fp = table.concat(ids, ",") .. "|" .. level .. "|" .. tostring(path) .. "|" .. tostring(ns.MountMoney and ns.MountMoney())
		.. "|" .. ns.GuideHeldSig(S)
	local now = GetTime and GetTime() or 0
	local light = GS.memo and GS.memo.S == S and GS.memo.fp == fp and now - GS.memo.at < MEMO_FOR and GS.memo or nil
	local rec = not light and { S = S, fp = fp, at = now, list = {}, fut = {}, on = S.ordered and ns.GuideRouteAtNew() or nil } or nil
	if light then owed, GS.spareOn = light.owed, light.spareOn else GS.spareOn = {} end
	local set = ns.db and ns.db.settings or {}
	local anyOut = set.dungeonQuests == false or set.groupQuests == false or (ns.db and ns.db.groupChoice and next(ns.db.groupChoice)) ~= nil
		or (ns.db and ns.db.craftChoice and next(ns.db.craftChoice)) ~= nil
	for j = 1, light and #light.list or S.n do
		local i = light and light.list[j] or j
		if slicing and j % 8 == 0 and clockMs() > sliceEnd then coroutine.yield() end
		local kq = S.kq[i]
		local kl = kq % 8192
		local leg = math.floor(kl / 4)
		st0.k, st0.q, st0.leg, st0.grp, st0.alts, st0.cls = KINDS[kl % 4], (kq - kl) / 8192, leg, S.grp[i], S.alts[i], GS.legClass[leg]
		local st, s = st0, nil
		-- another race's starting zone isn't yours, nor another class's quests
		if (GS.legRace[st.leg] and ns.RaceIn and not ns.RaceIn(GS.legRace[st.leg]))
			or (st.cls and ns.ClassIn and not ns.ClassIn(st.cls)) then
			s = "skip"
		else
			local q = st0.q
			if not light and not seen[q] then   -- (a quest's first step: what you've left out so far, and whether a spare is on)
				seen[q] = true
				local done = log[q] or ns.QuestDone(q)
				if S.spare[q] then
					local lvl = ns.QuestLevelOf(q) or 0
					if done or (owed > 0 and lvl > level - SPARE_UNDER) then
						local Q = ns.Quest(q)
						GS.spareOn[q] = true
						owed = owed - (Q and (Q.gx or Q.xp) or 0)
					end
				elseif not done then
					-- (left out: a dungeon or group quest you don't do, or a quest you've passed over, passedOver above)
					local Q = anyOut and ns.Quest(q)
					if Q and soloOut(q, Q) then
						owed = owed + (Q.gx or Q.xp or 0)
					else
						local P = passedOver(q, level, log)
						if P then owed = owed + P.xp end
					end
				end
			end
			st = resolve(st0, log, level, skipped, here, hx, hy)
			s = state(st, log, level, skipped)
		end
		if st == st0 and s ~= "skip" and s ~= "done" then
			st = { k = st0.k, q = st0.q, leg = st0.leg, grp = st0.grp, cls = st0.cls }
		end
		if s == "held" and not heldSeen[st.q] then   -- (a camp well over you: heldAt; on the Next box, GuideHeld)
			heldSeen[st.q] = true
			local lift, camp, at = heldAt(st, level)
			held[#held + 1] = { st = st, i = i, key = GS.legArea[st.leg] or ("leg" .. st.leg), lift = lift, camp = camp, at = at }
		end
		local where
		if st.cls and s == "todo" then
			local _, _, w = ns.GuideText(st, log[st.q])
			local t = { st = st, i = i, where = w, key = "class" }
			-- (right here: first; elsewhere on this map, or a trainer or hand-in anywhere: where the route passes it;
			-- objectives on another map: after this zone. CLASS_HERE above, 2026-11-25)
			-- (no distance, no position here: on your map is here, as before)
			local onMap = w and here and w.area == here
			local yards = onMap and ns.ArrowBearing and ns.ArrowBearing(w)
			if onMap and (not yards or yards <= CLASS_HERE) then t.near, t.pullThr = true, CLASS_HERE; clsHere[#clsHere + 1] = t
			elseif st.k ~= "c" or onMap then clsAway[#clsAway + 1] = t
			else clsLater[#clsLater + 1] = t end
			s = "class"
		end
		local wasLow = s == "low"
		if s == "low" then   -- a quest from your log well under your level: only if it's on the map you're on
			local _, _, w = ns.GuideText(st, log[st.q])
			where = w
			if not (w and here and w.area == here) then
				s = "skip"
			-- (needed later by the quest after it in its chain alone: that one's in what it pays, GuideLowWorth)
			elseif st.k == "c" and not (neededLater(level)[st.q] and not ns.GuideChainNext(st.q))
				and not ns.GuideLowPays(st.q, level) then
				-- (over-levelled, the levelling route: its objectives only when they're right here, LOW_NEAR; else the
				-- cleanup offers to drop it. 2026-11-27, the owner: "If we over-level an area and the quests are no longer
				-- optimal we can drop them (if plan is levelling)". Grey is where the route itself stops taking a quest:
				-- wowgold.journey's available(), Q.lvl > grey_level)
				-- (and right here only when what's left of it is quick: ns.GuideLowQuick, 2026-12-12)
				local y = ns.ArrowBearing and ns.ArrowBearing(w)
				if not (y and y <= LOW_NEAR and ns.GuideLowQuick(st.q, log[st.q])) then s = "skip" end
			end
		end
		-- (the steps a light pass looks at again)
		if rec and ((s ~= "done" and s ~= "skip") or wasLow or log[(kq - kl) / 8192] or S.alts[i]) then rec.list[#rec.list + 1] = i end
		if rec and rec.on then ns.GuideRouteAtStep(rec.on, i, s) end
		if rec and ns.GuideDebugStates then rec.all = rec.all or {}; rec.all[i] = s end   -- (the play-through's check)
		-- (a leg with a step still to come, not open now: a visit the route will make; ns.GuideLoopFilter)
		if rec and ns.GuideLoop.on and (s == "skip" or s == "held") and not rec.fut[st.leg] and ns.GuideLoopFuture(st, s, level, log) then rec.fut[st.leg] = true end
		if s == "todo" or s == "low" then
			-- a zone as a whole: every leg of the route on the same map counts together (the route can visit a zone twice)
			local key = GS.legArea[st.leg] or ("leg" .. st.leg)
			-- (lifted: an accept a camp over you held at a lower level, below)
			todo[#todo + 1] = { st = st, i = i, where = where, key = key, lifted = st.k == "a" and heldAt(st, 1) and true or nil,
				low = wasLow or nil }   -- (a gray quest from your log: its step says why it's still worth it, GuideLowWords)
		end
	end
	if rec then rec.owed, rec.spareOn, GS.memo = owed, GS.spareOn, rec end
	ns.GuideSlice("the route's steps")   -- (and between the stages after: GuideSlice above)
	-- a quest held for a camp over you and open now, in a zone the route has left (you've done the rest of it and gone on):
	-- taken when you're there, or when the route's back there anyway, not gone back for on its own (2026-11-27, the
	-- play-through: going back for them made 182 zone visits on the way to 60 into 264, +17 h). One the route has still
	-- to get to, or when nothing else is open, stays
	if HOLDS.behind then
		local firstI, solid = nil, {}
		for _, t in ipairs(todo) do
			if not t.lifted then
				solid[t.key] = true
				if not firstI or t.i < firstI then firstI = t.i end
			end
		end
		if firstI then
			local out = {}
			for _, t in ipairs(todo) do
				if not t.lifted or solid[t.key] or t.key == here or t.i > firstI then out[#out + 1] = t end
			end
			todo = out
		end
	end
	-- the zone you're in has nothing left but quests held for a camp over you: those within HOLDS.release levels of being
	-- clear of it, now, before the route moves on (their step says what's there). Those of this visit: one the route comes
	-- back to the zone for, after work elsewhere, waits for then (GS.LaterVisit)
	-- (and the zone you're on a flight or the hearth's trip to: ns.GuideTripFor)
	local there = ns.GuideTripFor and ns.GuideTripFor() or here
	if there and HOLDS.release >= 0 then
		local any = false
		for _, t in ipairs(todo) do if t.key == there then any = true; break end end
		if not any then
			local keep, later = {}, nil
			for _, h in ipairs(held) do
				-- (not one held for your deaths there: those mobs have already beaten you twice, 2026-12-08)
				-- (nor an escort to take: too soon it fails, and its giver is gone a long while. 2026-12-26, the owner's caravan)
				local Q = h.st.k == "a" and ns.Quest(h.st.q)
				local due = h.key == there and h.lift - level <= HOLDS.release and not (h.camp and h.camp.died) and not (Q and Q.escort)
				if due then later = later or GS.LaterVisit(todo, there) end
				if due and not later(h) then
					todo[#todo + 1] = { st = h.st, i = h.i, key = h.key, released = h }
				else
					keep[#keep + 1] = h
				end
			end
			held = keep
		end
	end
	-- a later round's quest taken early on a town visit (Visit.lua's ns.VisitEarly): its objectives and hand-in wait
	-- until the route gets to where it would have taken it (a step still to do in that place's earlier rounds holds
	-- them), so taking it was only a pick-up on the way, not a change of plan
	local early = ns.VisitEarly and ns.VisitEarly(log)
	if early then
		local front = {}   -- area -> the earliest leg with a step still to do there (not counting these)
		for _, t in ipairs(todo) do
			if not early[t.st.q] then
				local a = GS.legArea[t.st.leg] or t.st.leg
				if not front[a] or t.st.leg < front[a] then front[a] = t.st.leg end
			end
		end
		local kept = {}
		for _, t in ipairs(todo) do
			local at = early[t.st.q]
			local f0 = at and front[GS.legArea[t.st.leg] or t.st.leg]
			if not (at and t.st.k ~= "a" and f0 and f0 < at) then kept[#kept + 1] = t end
		end
		todo = kept   -- (what's left in each zone without them: they don't keep you in one)
	end
	-- loops: an accept whose quest isn't done on this visit waits for the route's last visit to its giver's map before
	-- it's needed (GuideRoute.lua's ns.GuideLoopFilter)
	todo = ns.GuideLoopFilter(todo, level, (rec or light).fut or {})
	-- each zone's quests left, gold and XP
	for _, t in ipairs(todo) do addToLeg(legs, t) end
	-- a quest whose mobs are spread over the zone (Q.spread: Raptor Thieves over the Barrens) is done as you go: its
	-- objectives step comes after everything else in its visit to the zone (its leg of the route: a zone visited twice,
	-- the Barrens at 12 and at 20, isn't held to the second), its mobs on the Next box's "As you go" row until then
	-- (2026-11-25 in game, the owner: "other guides just has this as a do this if you see them while doing other quests
	-- rather than running all over the barrens")
	do
		local last, any = {}, false
		for _, t in ipairs(todo) do
			local Q = t.st.k == "c" and log[t.st.q] and ns.Quest(t.st.q)
			t.spread = (Q and Q.spread) or nil
			if t.spread then any = true else last[t.st.leg] = t end
		end
		if any then
			local out, held, passed = {}, {}, {}
			for _, t in ipairs(todo) do
				local leg = t.st.leg
				if t.spread and last[leg] and not passed[leg] then
					held[leg] = held[leg] or {}
					table.insert(held[leg], t)
				else
					out[#out + 1] = t
					if last[leg] == t then
						passed[leg] = true
						for _, h in ipairs(held[leg] or {}) do out[#out + 1] = h end
					end
				end
			end
			todo = out
		end
	end
	ns.GuideSlice("held quests")
	-- training (release plan 8c): your class trainer has something new since you last saw one (ns.TrainDue)
	local train = ns.TrainDue and ns.TrainDue()
	if train then
		local t = { st = { k = "train", q = 0 }, key = "train", special = train, where = train.where, train = true }
		trainT = t
		-- (at the trainer: ahead of the class quests here too, 2026-11-27 in game, the owner at Dark Cleric Beryl: "it's not
		-- asking me to train"; Garments of Darkness's Deathguard Kel, 223 yards off, came first, and the accepts by you
		-- before that walk)
		if train.here then t.beforeTravel = true; table.insert(clsHere, 1, t)
		elseif not train.where and train.behind then clsHere[#clsHere + 1] = t
		elseif train.where then clsAway[#clsAway + 1] = t else clsLater[#clsLater + 1] = t end
	end
	-- nothing on the route for your level (2026-11-17, a guide's "grind to 12.4"): grind to where the next quests open
	if #todo == 0 then
		-- (only held quests left: grind to the first of them, not past it)
		local lift
		for _, h in ipairs(held) do if not lift or h.lift < lift then lift = h.lift end end
		local g = ns.GrindDue and ns.GrindDue(level, here, lift)
		if g then clsLater[#clsLater + 1] = { st = { k = "grind", q = 0 }, key = "grind", special = g } end
	end
	-- a farm stop for your mount, after what's left here (Mount money on, when you're behind: ns.FarmDue)
	local farmStop = ns.FarmDue and ns.FarmDue(level, ns.MountMoney())
	if farmStop then clsLater[#clsLater + 1] = { st = { k = "farm", q = 0 }, key = "farm", special = farmStop } end
	-- a dungeon run you planned (Dungeons.lua): its pick-ups, the dungeon, its hand-ins, before anything else
	local run, runTodo = ns.DungeonPlanned and ns.DungeonPlanned(), {}
	if run then
		local entrance = ns.DungeonEntrance(run)
		-- the run's own part: the dungeon's quests still to do inside, or to take, now or once the quests before them in
		-- their chains are done (Hidden Enemies' Lieutenant's Insignia in Durotar before Ragefire Chasm's part); for a run
		-- with nothing inside, any of its steps
		local steps, insideLeft, any = ns.DungeonSteps(run.id), false, false
		local waiting, prevOf, anyOpen = {}, {}, false   -- (quest -> a step of it, or of one before it in its chain, to do)
		for _, s in ipairs(steps) do
			local q, Q = s.q, ns.Quest(s.q)
			if Q and Q.nxt and Q.nxt ~= q then prevOf[Q.nxt] = prevOf[Q.nxt] or {}; prevOf[Q.nxt][q] = true end
			local ss = state({ k = s.k, q = q, leg = 0, dungeon = run.id }, log, level, skipped)
			local open, behind = ss == "todo" or ss == "low", false
			if not log[q] and not ns.QuestDone(q) then
				for _, p in ipairs(Q and Q.pre or {}) do if waiting[p] then behind = true end end
				for p in pairs(prevOf[q] or {}) do if waiting[p] then behind = true end end
			end
			waiting[q] = waiting[q] or open or behind
			anyOpen = anyOpen or open
			if s.k == "c" and not s.outside then
				any = true
				if not open and not log[q] and not ns.QuestDone(q) then
					local sa = state({ k = "a", q = q, leg = 0, dungeon = run.id }, log, level, skipped)
					open = sa == "todo" or sa == "low" or behind
				end
				if open then insideLeft = true; break end
			end
		end
		if not any then insideLeft = anyOpen end
		-- (nothing of that left: the run is over, the plan ends and what's left of it, hand-ins and the chains after it,
		-- goes with the runs over below, so the Next box can offer the next dungeon. 2026-12-07, the play-through:
		-- Zul'Farrak's chain hand-ins far off kept its plan from 47 to 60, no dungeon offered after it)
		if not insideLeft then
			-- (at once, not once the pass is kept: the runs over, below, are read straight after; and it's worked out from
			-- what's left inside, so a pass dropped part way would have it the same)
			ns.DungeonRunOver(run.id)
			run = nil
		end
		for _, s in ipairs(run and steps or {}) do
			local st = { k = s.k, q = s.q, leg = 0, dungeon = run.id }
			local ss = state(st, log, level, skipped)
			if ss == "todo" or ss == "low" then
				local t = { st = st, i = 0, key = "dungeon" }
				if s.k == "c" and not s.outside then   -- inside: the arrow to the entrance (outside: as the route's)
					local Q = ns.Quest(s.q)
					local open
					for _, o in ipairs(log[s.q] and log[s.q].objectives or {}) do if not o.done then open = o.text; break end end
					-- (the objective as an instruction, as the route's steps: 2026-11-25)
					local words = open and ns.GuideObjectiveWords(Q, open, Q and Q.name, log[s.q])
					t.special = { title = "In " .. run.name .. ": " .. (words or (Q and Q.name or "?")),
						sub = entrance and string.format("%s · %s %.1f, %.1f", entrance.who, ns.ZoneName(entrance.area) or "", entrance.x, entrance.y) or "",
						where = entrance, why = "your " .. run.name .. " run" }
				end
				runTodo[#runTodo + 1] = t
			end
		end
		if run and #runTodo == 0 then   -- done
			GS.Later(function() ns.db.dungeonPlan[ns.PlayerName and ns.PlayerName() or "?"] = nil end)
		end
	end
	-- the runs that are over (ns.DungeonRunOver): what's left of them, their quests in your log (hand-ins, objectives
	-- outside), goes where the route passes it, as a class quest's steps do (else when it's in their zone, else after the
	-- place you're at; on another continent, when the route takes you there): not a trip back now (2026-12-03 in game,
	-- the owner, in Tirisfal after Ragefire Chasm, sent back by zeppelin for three hand-ins in Thunder Bluff and Orgrimmar
	-- ahead of the route; /gf dungeon stop was the way out, "I dont like that as a process for users"). Not a quest of the
	-- run you've planned (its own), nor a step the route has open now (the route's), nor one with its part inside still to
	-- do (it waits for the dungeon's next run, which the Next box offers). A run's kept till all of its quests are handed in
	local runsLeft = ns.DungeonsLeft and ns.DungeonsLeft() or {}
	if #runsLeft > 0 then
		local own = {}
		for _, s in ipairs(run and ns.DungeonSteps(run.id) or {}) do own[s.q] = true end
		for _, t in ipairs(todo) do own[t.st.k .. t.st.q] = true end   -- (the route's own step for it: that one)
		-- (a run with none of its quests in your log is looked at again only once the log changes: kept till they're
		-- handed in, it was gone through every pass; 2026-12-07, the speed check)
		local logV = ns.QuestLogVersion and ns.QuestLogVersion()
		for _, d in ipairs(runsLeft) do
			local any = false
			if logV and runIdle[d.id] == logV then any = nil end
			for _, s in ipairs(any ~= nil and ns.DungeonSteps(d.id) or {}) do
				if log[s.q] and not own[s.q] then
					any = true
					local st = { k = s.k, q = s.q, leg = 0, dungeon = d.id }
					local ss = not own[s.k .. s.q] and not (s.k == "c" and not s.outside) and state(st, log, level, skipped)
					own[s.k .. s.q] = true   -- (a step two runs share: once)
					if ss == "todo" or ss == "low" then
						local _, _, w = ns.GuideText(st, log[s.q])
						local t = { st = st, i = 0, key = "dungeon", where = w, leftover = d }
						if w then clsAway[#clsAway + 1] = t else clsLater[#clsLater + 1] = t end
					end
				end
			end
			-- (forgotten only when each of its quests is handed in: a log read that's empty or partial, at login or with a
			-- zone collapsed, sees none of them and isn't proof; 2026-12-07, the review. A run whose quests were dropped
			-- stays, showing nothing, till it's planned again)
			if any == false and logV then runIdle[d.id] = logV end
			if any == false and ns.QuestDone then
				local all = true
				for _, s in ipairs(ns.DungeonSteps(d.id)) do if not ns.QuestDone(s.q) then all = false; break end end
				if all then local id = d.id; GS.Later(function() ns.DungeonLeftDone(id) end) end
			end
		end
	end
	-- (only hand-ins left, where the route passes them: the run no longer stands in the way of an event's or a
	-- reputation's quests; 2026-12-05, the review: a gray or far hand-in kept them off for hours)
	local running = run and #runTodo > 0
	-- an event's guide you follow (Events.lua): its quests you can take now, first (it stays on: they open only while
	-- the event is on, and the guide can't tell when that is)
	local evPlan = not running and ns.EventPlanned and ns.EventPlanned() or nil
	if evPlan then
		for _, s in ipairs(ns.EventSteps(evPlan.id)) do
			local st = { k = s.k, q = s.q, leg = 0, dungeon = true, event = true }
			local ss = state(st, log, level, skipped)
			if ss == "todo" or ss == "low" then runTodo[#runTodo + 1] = { st = st, i = 0, key = "event" } end
		end
	end
	-- a reputation plan (Reps.lua): its quests you can do now, first (it stays on for the ones that open later)
	local repPlan = not running and ns.RepPlanned and ns.RepPlanned() or nil
	if repPlan then
		for _, s in ipairs(ns.RepSteps(repPlan.id)) do
			local st = { k = s.k, q = s.q, leg = 0, dungeon = true }
			local ss = state(st, log, level, skipped)
			if ss == "todo" or ss == "low" then runTodo[#runTodo + 1] = { st = st, i = 0, key = "rep" } end
		end
	end
	-- each plan you turned on and what it's doing (GS.Modes, below: the Next box's plan row, the Events and Reputation
	-- pages)
	local nEvent, nRep = 0, 0
	for _, t in ipairs(runTodo) do
		if t.key == "event" then nEvent = nEvent + 1 elseif t.key == "rep" then nRep = nRep + 1 end
	end
	local modes = GS.Modes(run, running, nEvent, nRep, level)
	if #todo == 0 and #runTodo == 0 and #clsHere + #clsAway + #clsLater == 0 then
		cache = { n = n, list = {}, held = held, modes = modes }
		GS.planId = (GS.planId or 0) + 1
		keptPass()
		return {}
	end
	ns.GuideSlice("class training")
	-- the zone: where you are, unless another pays clearly more per level (or you've pinned this one: /gf stay)
	local name = function(L) return (L and L.area and ns.ZoneName(L.area)) or "the next zone" end
	local chosen, why, best = ns.GuideChooseZone(legs, todo, here, level, name, log)
	-- (a route followed in its own order: ns.GuideInOrder, GuideOrder.lua. Its next step's zone is the zone, and the rules
	-- below that make an order aren't asked)
	-- (never a grind while a quest is open, 2026-12-29: "Grind to level 32" at the start of 31 was over four hours of it, and
	-- going on to the route's later quests was as quick to 40 or quicker)
	local inOrder = todo[1] ~= nil and ns.GuideInOrder(legs)
	if inOrder then
		local at = ns.GuideRouteNow(GS.memo.on, level)
		ns.GuideRouteSort(todo, at, here, log)
		chosen, best = legs[todo[1].key], nil
		why = (chosen.area == here and "here in %s, on your route" or "next on your route, %s"):format(name(chosen))
	end
	-- your class quests when your level fits (2026-11-17, the owner: "work class quests into the route"): what's right
	-- here first, then the chosen zone's steps in route order with the other class steps where the route passes them
	-- (2026-11-25, CLASS_HERE above: they all went ahead of the zone before), objectives elsewhere after this zone, then
	-- the rest of the route
	local order = {}
	for _, t in ipairs(clsHere) do order[#order + 1] = t end
	for _, t in ipairs(todo) do if inOrder or t.key == chosen.key then order[#order + 1] = t end end
	local zoneEnd = #order
	for _, t in ipairs(clsLater) do order[#order + 1] = t end
	if best and best ~= chosen then   -- then the best zone for your level, then the rest of the route
		for _, t in ipairs(todo) do if t.key == best.key then order[#order + 1] = t end end
	end
	for _, t in ipairs(todo) do if not inOrder and t.key ~= chosen.key and not (best and t.key == best.key) then order[#order + 1] = t end end
	if #clsAway > 0 then
		order = ns.GuideClassPlaces(order, clsHere, clsAway, zoneEnd, log)
	end
	-- (a planned run first, but after the steps of the quests you carry here when it would take you away: GuideOrder.lua)
	local runAt = #runTodo > 0 and ns.GuideRunAfter(order, runTodo, log, here, run) or 0
	for i = #runTodo, 1, -1 do table.insert(order, runAt + 1, runTodo[i]) end
	-- your class quests first (Classes.lua: Details > Class quests, /gf class. 2026-12-03, the owner: Ragefire Chasm
	-- without Defensive Stance yet, "wanted to tank so I did my warrior quests first"): every one you can do now ahead of
	-- the route and of a planned run, the ones right here first, then the rest in the route's order (each chain's), a
	-- trainer right here before them; off on its own once there's none left for your level
	local clsFirst = ns.ClassFirsting()
	if clsFirst then
		local front, near, mine, rest = {}, {}, {}, {}
		for _, t in ipairs(order) do
			if t.key == "class" and ns.ClassKeyNow(t.st.q, level) then   -- (the key ones: the rest keep the route's order)
				if t.near then near[#near + 1] = t else mine[#mine + 1] = t end
			elseif t.train and t.beforeTravel then front[#front + 1] = t
			else rest[#rest + 1] = t end
		end
		-- (class quests held for a camp well over you aren't in the order but are still to come: 2026-12-05, the review,
		-- it went off with them pending)
		local heldCls = false
		for _, h in ipairs(held) do if h.st and h.st.cls and ns.ClassKeyNow(h.st.q, level) then heldCls = true; break end end
		-- none open now: the route meanwhile, the mode still on and waiting for the next (its level: ns.ClassNext), off on
		-- its own only once you've none left at all (2026-12-16, the guide review's stage 2: it went off for good at a
		-- level with none open, and a player who chose class quests first had it for one batch)
		if #near + #mine == 0 and not heldCls then
			clsFirst = false
			local nxt = ns.ClassNext and ns.ClassNext(level)
			-- (on by default since 2026-12-16: its notes in the chat only for a player who turned it on)
			local said = ns.ClassFirstChosen and ns.ClassFirstChosen()
			if not nxt then
				-- (off only when you'd turned it on: the default stays as it is, nothing to do for a class with no key
				-- quests, a mage's, or none left, and on for the next character's data that has some)
				if said then
					GS.Later(function()
						if ns.SetClassFirst then ns.SetClassFirst(false, true) end
						if ns.Print then ns.Print("Class quests first: you've done all your class quests on the route, back to the route.") end
					end)
				end
			elseif said and ns.classWaitSaid ~= level then
				GS.Later(function()
					if ns.classWaitSaid == level then return end
					ns.classWaitSaid = level
					if ns.Print then ns.Print("Class quests first: none open now, the next at level " .. nxt .. ". The route till then.") end
				end)
			end
		else
			table.sort(mine, function(a, b) return a.i < b.i end)
			local out = front
			for _, l in ipairs({ near, mine, rest }) do for _, t in ipairs(l) do out[#out + 1] = t end end
			order = out
		end
		for _, md in ipairs(modes) do
			if md.kind == "class" and not clsFirst then
				md.state, md.why = "waiting", md.next and ("none open now, the next at level " .. md.next) or nil
				md.quiet = not md.chosen   -- (the default's, not yours: no waiting row in the Next box)
			end
		end
	end
	if ns.GuideBesideSteps then ns.GuideBesideSteps(order, log, level, here, skipped) end   -- (Beside.lua)
	ns.GuideSlice("the zone's order")
	if not inOrder then
		replan(order, chosen, here, hx, hy, log)
		if GS.HEARTH_FIRST then hearthFirst(order, log) end
		order = ns.GuideCampTogether(order, log, level)   -- (a camp's quests together: above, through ns)
	end
	ns.GuideSlice("replan and camps")
	-- quests ready to hand in, their NPC on this map (2026-11-24 in game, the owner: "just went back to town and i have a
	-- bunch of quests that I could hand in but instead it sends me back out?"; and "the hand in for another quest is
	-- infront of me but you dont do it?", The Adventurer at Brakk, off the route): within HANDIN_NEAR yards they come
	-- first, nearest first, on the route or not; one off the route and farther goes with this zone's steps
	-- (ns.GuideHandinsFirst, GuideOrder.lua: through ns, GuideSteps was at Lua 5.1's 60 upvalues)
	local handinsHere
	order, handinsHere = ns.GuideHandinsFirst(order, log, skipped, here, chosen, inOrder)
	-- catching up ("Starting from here", CatchUp.lua): the quests you carry that are done or nearly done, close by, first
	order, handinsHere = ns.CatchUpFirst(order, log, chosen, handinsHere)
	-- a quest to take right beside you, before a step a walk away (2026-11-27, the play-through: 85-97 times on the way
	-- to 60 the step was 600+ yards off while a later one was within 150, most of them an accept: "Hand in Path of
	-- Defense" 2,135 yd off with Lost But Not Forgotten's giver 134 yd away, a walk back for it later). Not with your
	-- log full, nor indoors (a straight line goes through the cave roof)
	-- (not while catching up: finish what you carry before taking more, CatchUp.lua)
	if not ns.CatchUpFinishing() and not inOrder then ns.GuideTakeNear(order, handinsHere, log, here) end
	ns.GuideSlice("hand-ins and quests near")
	-- travel (Travel.lua): before the next step, what gets you there (a dock, a flight, your hearth, a flight path to
	-- learn on the way, an inn to make home before a long stretch here), after the hand-ins right here (2026-11-25, the
	-- play-through: "Make this inn your home" 153 yd off went ahead of The Adventurer's hand-in 94 yd away, travel was put
	-- in front after the hand-ins had been)
	local leaveNext, leaveTr   -- (the next step and its travel: Leave.lua, below)
	if ns.TravelSteps then
		local nextT
		-- (a planned run's step inside its dungeon too: its entrance is where you're going. 2026-12-05, the
		-- play-through: no flight was offered to Ragefire Chasm's entrance, a 9,500-yard walk from Thunder Bluff)
		for k, t in ipairs(order) do
			if k > handinsHere and (not t.special or (t.key == "dungeon" and t.special.where)) then nextT = t break end
		end
		local target
		if nextT and nextT.special then
			target = nextT.special.where
		elseif nextT then
			local _, _, w = ns.GuideText(nextT.st, log[nextT.st.q])
			target = nextT.where or w
		end
		ns.GuideSlice("travel: the next step's place")
		ns.guideOrder = order   -- (the route ahead, for the inn and the hearth: Travel.lua's upcoming)
		local tr = ns.TravelSteps(target, here, log)
		leaveNext, leaveTr = nextT, tr
		local left = 0
		if chosen.area and chosen.area == here then
			for _, t in ipairs(todo) do if t.key == chosen.key then left = left + 1 end end
		end
		ns.GuideSlice("travel: worked out")
		local home = ns.HomeStep and ns.HomeStep(left, here)
		if home then tr[#tr + 1] = home end
		ns.GuideSlice("travel: an inn")
		-- (after training that's first because the trainer's here or by you: the flight or boat out goes after it.
		-- 2026-12-02, the play-through: at Thunder Bluff's trainer, "Fly to Stonetalon" went first, and two levels on
		-- the guide sent you 4,900 yards back)
		local at = handinsHere
		while order[at + 1] and order[at + 1].beforeTravel do at = at + 1 end
		-- (and before a long trip out, a flight, a boat or zeppelin or your hearth, training due at a trainer a short way
		-- off, GuideTrain.lua's TRAIN_LEAVE: 2026-12-12 in game, the owner in Orgrimmar, the zeppelin to Undercity
		-- first and the trainer ~600 yards off after it, so the map's line went to the trainer and the box to the tower)
		local leaving = false
		for _, s in ipairs(tr) do
			local k = s.st and s.st.k
			if k == "fly" or k == "boat" or k == "hearth" or k == "teleport" then leaving = true end
		end
		if leaving and trainT and trainT.special and trainT.special.near and not trainT.beforeTravel then
			for i, t in ipairs(order) do
				if t == trainT then
					table.remove(order, i)
					if i <= at then at = at - 1 end
					break
				end
			end
			table.insert(order, at + 1, trainT)
			at = at + 1
		end
		for i = #tr, 1, -1 do table.insert(order, at + 1, tr[i]) end
	end
	-- an item in your bags that starts a quest you don't have: use it first (2026-11-24 in game, the owner: "do we have
	-- this item quest in there? or any item quests?": the Dull Storm Orb from a Dustwind Storm Witch starts A Simmering
	-- Storm, and the guide had no step for it). Grey ones aren't worth it; nor one the route doesn't have, which it would
	-- never send you to hand in (2026-11-25, the play-through: Crystal in the Mountains, off the Fast route, was started
	-- and carried, its hand-in never a step)
	-- Only one you can take now, as any accept step (2026-12-03 in game, the owner at level 18: "Start The Offering
	-- Stone: use Note Scrap", the quest level 23 needing 20 and the item too, so the game wouldn't take it): its
	-- required level, the quests before it, your class and race (ns.QuestEligible), and no more than RED_GAP over you.
	-- Till then it waits in your bags
	-- (2026-12-11 in game, the owner at 27 in Ashenvale with the Befouled Water Globe, from Tideress, a rare, so off the
	-- route: "Why isn't this quest included". One off the route with nothing to do but hand it in, its NPC on the map
	-- you're on, is started too: its hand-in comes with this map's steps, ns.GuideHandinsFirst, as any quest of yours
	-- there that's ready. Elsewhere, or with objectives first, it waits in your bags)
	ns.GuideSlice("items that start quests")
	for _, s in ipairs(questStarters(log)) do
		local lvl = ns.QuestLevelOf(s.q)
		local Q = ns.Quest(s.q)
		local handedInHere = false
		if not GS.InGuide(s.q) and Q and here then
			local o = Q.obj or {}
			local nothing = not ((o[1] and o[1][1]) or (o[2] and o[2][1]) or (o[3] and o[3][1]))
			if nothing then
				local _, _, w = ns.GuideText({ k = "t", q = s.q, leg = 0 }, nil)
				handedInHere = w ~= nil and w.area == here
			end
		end
		if not skipped[s.q] and (GS.InGuide(s.q) or handedInHere) and not (lvl and grey(lvl, level)) and ns.GuideCanTake(Q, level) then
			local item = ns.ItemInfo(s.item) or "the item"
			-- (in place of the route's own step for it, "Use ... to start ...": it was listed twice; 2026-12-22, a review)
			for i = #order, 1, -1 do
				local o = order[i]
				if o.st and o.st.q == s.q and not o.special and GS.startItemStep(o.st, nil) then table.remove(order, i) end
			end
			table.insert(order, 1, { st = { k = "use", q = s.q }, key = "use", special = {
				title = "Start " .. (Q and Q.name or "a quest") .. ": use " .. item,
				sub = "in your bags: it starts the quest", why = "an item you've picked up starts this quest",
				item = s.item } })
		end
	end
	ns.GuideSlice("travel")
	-- a town visit (Visit.lua, 2026-11-27): the stops where you are in the order fixed as you arrived, a vendor stop
	-- when your bags or gear need it; else a step a "near you" rule put first stays first while you're near it
	if ns.VisitOrder then ns.VisitOrder(order, log, here, hx, hy, chosen.key, inOrder) end
	ns.GuideSlice("the town visit")
	-- before you leave (Leave.lua, 2026-11-27): the objectives of quests in your log right by you, that the route would
	-- bring you back here for, ahead of a hearth, a flight or a crossing (not on a town visit: its stops)
	if ns.GuideLeaveFirst and not order.visit and not inOrder then
		ns.GuideLeaveFirst(order, leaveNext, leaveTr, log, level, here)
	end
	ns.GuideSlice("before you leave")
	if ns.GuideHoldApply and not inOrder then ns.GuideHoldApply(order, log) end
	if ns.GuideStepHold and not inOrder then ns.GuideStepHold(order, log, level, here) end
	ns.GuideRoomFirst(order, log, here)   -- (your log full: what makes room)
	order = ns.GuideClockFirst(order, log)   -- (a timed quest running first; a failed one to take again: through ns)
	-- travel for a timed quest put first (the guide review's stage 5, 2026-12-16): the travel above was worked out for
	-- the route's next step; a timed quest's objectives can come ahead of it (GuideClockFirst), and when they're a long
	-- trip away (ns.HEARTH_FAR) and ahead of the travel, the travel's worked out for them instead
	-- (the box showed "Fly to X" second, for a step that was no longer next)
	if ns.TravelSteps and leaveNext and leaveTr then
		local old = {}   -- (the travel worked out for the route's next step: replaced, not the inn's step beside it)
		for _, t in ipairs(leaveTr) do old[t] = true end
		local firstNow, firstAt, travelAt
		for k, t in ipairs(order) do
			if old[t] then travelAt = travelAt or k
			elseif not firstNow and t.key ~= "use" and t.key ~= "travel" and not t.beforeTravel then firstNow, firstAt = t, k end
		end
		-- (only a timed quest's: its clock runs, and the walk can lose it. For a step held first or kept for you the
		-- play-through to 60 was slower for three races of four, 2026-12-16: the route's own travel stands)
		-- (and one over the sea, whatever put it first: it can't be walked to, so the way there leads. 2026-12-27 in game,
		-- the owner in Orgrimmar: tusks in Stranglethorn first, the zeppelin after them: "this should show the route")
		local FQ = firstNow and firstNow.st and log[firstNow.st.q] and not firstNow.special and ns.Quest(firstNow.st.q)
		if firstNow and (firstNow ~= leaveNext or travelAt) and (not travelAt or firstAt < travelAt) then
			local w, far, why = ns.GuideStepAway(firstNow, log)
			if why == "on another continent" or (far and FQ and FQ.timer and far >= (ns.HEARTH_FAR or 1500)) then
				local tr2 = ns.TravelSteps(w, here, log)
				-- (no way over that we know: the other travel stays)
				for k = #order, 1, -1 do if (far or #tr2 > 0) and old[order[k]] then table.remove(order, k) end end
				for k, t in ipairs(order) do if t == firstNow then firstAt = k break end end
				for k = #tr2, 1, -1 do table.insert(order, firstAt, tr2[k]) end
			end
		end
	end
	local nlog = 0
	for _ in pairs(log) do nlog = nlog + 1 end
	local full = nlog >= ns.QuestLogMax()
	local list, at = {}, 1
	local listed = {}   -- (the accepts in order: talkGroup's next part of a chain isn't one of them)
	for _, t in ipairs(order) do if t.st and t.st.k == "a" and not t.special then listed[t.st.q] = true end end
	while at <= #order and #list < n do
		ns.GuideSlice("each step's words")
		local t = order[at]
		local group = { t }   -- objectives in one spot: the ones still to do, as one step
		while t.st.grp and order[at + #group] and order[at + #group].st.grp == t.st.grp do group[#group + 1] = order[at + #group] end
		local talk   -- accepts and hand-ins at one NPC, as one step (talkGroup, above)
		if #group == 1 then
			group = talkGroup(order, at, log, level, skipped, listed)
			at = at + group.took
			talk = #group > 1
			t = group[1]
		else
			at = at + #group
		end
		local title, sub, where, lines   -- (lines: several objectives, one a line on the Next box; else nil)
		local words   -- (how they were made: ns.GuideRetitle makes them again from your log, the plan as it is)
		GS.pickNow = #list == 0   -- (the first step's place: the nearest on foot, GuideText.lua; no other's)
		if t.special then
			title, sub, where = t.special.title, t.special.sub, t.special.where
		elseif talk then
			title, sub, where, lines = ns.GuideTalkText(group, log)
			words = { kind = "talk", group = group }
		elseif #group > 1 then
			title, sub, where, lines = ns.GuideGroupText(group, log)
			words = { kind = "group", group = group }
		else
			title, sub, where, lines = ns.GuideText(t.st, log[t.st.q])
			where = t.where or where
			words = { kind = "one", where = t.where }
		end
		local w
		-- (the next step walked when a flight or the hearth was weighed for it: the times, Travel.lua's clock)
		local tw = t == leaveNext and leaveTr and #leaveTr == 0 and ns.TravelWalkWhy and ns.TravelWalkWhy() or nil
		if t.special then
			w = t.special.why
		elseif t.st.k == "a" and #list == 0 and full then
			w = "your quest log is full: drop one first"
		elseif t.key == "dungeon" and t.leftover then
			w = "from your " .. (type(t.leftover) == "table" and t.leftover.name or "dungeon") .. " run, on your way"
		elseif t.key == "dungeon" then
			w = "your " .. (run and run.name or "dungeon") .. " run"
		elseif t.key == "event" then
			w = "your " .. (evPlan and evPlan.name or "event") .. " guide"
		elseif t.key == "rep" then
			w = "your " .. (repPlan and repPlan.name or "reputation") .. " reputation plan"
		elseif t.key == "class" and clsFirst then
			w = (#list == 0) and "your class quests first" or "then your class quest"
		elseif t.key == "class" then
			w = (#list == 0) and "your class quest" or "then your class quest"
		else
			w = (#list == 0 or list[#list].cls) and why or (t.key == chosen.key and ("then, in " .. name(chosen))
				or (best and t.key == best.key) and ("then " .. name(best) .. ", the best for your level") or "after that, on your route")
			if t.replanned and #list == 0 then w = (w and (w .. " · ") or "") .. "the shortest way round from where you are" end
			if t.placed == "handinHere" and #list == 0 then w = "ready to hand in, right here" end
			if t.placed == "handinWay" and #list == 0 then w = "ready to hand in, on your way" end
			if t.takeNear and #list == 0 then 
				w = (t.takeCount or 1) > 1 and string.format("right here: the first of %d to take before you head out", t.takeCount)
					or "right here: take it before you head out"
			end
			if t.campTake and #list == 0 then w = "take it first: its mobs are the ones you're about to fight" end
			if t.held and t.heldWhy and #list == 0 then w = t.heldWhy end   -- (held first: why it was put first)
			if t.hearthFirst and #list == 0 then w = t.hearthFirst end
			if t.leaveFirst and #list == 0 then w = ns.GuideLeaveWords(t) end
			-- (a hold lifted before the route moves on: HOLDS.release)
			if t.released and t.released.camp and not (where and (where.buy or where.take)) then w = "last here, careful: " .. ns.DangerCampWords(t.released.camp) end
			if t.visitHead then w = (#list == 0) and t.visitHead or ("then, " .. (t.visitHead:gsub("^In ", "in "))) end
			-- (a gray quest's objectives, kept: why, 2026-12-08 in game, the owner: "why am I doing quests with mobs that give
			-- no exp?")
			if t.st.k == "c" and #list == 0 and ns.GuideLowWords then w = ns.GuideLowWords(t.st.q, level) or w end
		end
		-- (2026-12-23, the advice review: a paladin of 40 wasn't told which of the class quests was the mount)
		if t.key == "class" and level >= 40 and level < 60 and t.st and GS.IsMountStep(t.st) then
			w = (#list == 0 and "your class quest" or "then your class quest") .. ": it gives you your mount, free"
		end
		if t.catchUp then   -- (starting from here: CatchUp.lua)
			w = (#list == 0) and "catching up: finish what you carry, nearest first, then the route" or "then, catching up"
		end
		if tw then w = (w and (w .. " · ") or "") .. tw end
		-- (a stop at one NPC: what's done there, in order, { st, ... }: Party.lua, the play-through)
		local does
		if talk then
			does = {}
			for _, g in ipairs(group) do does[#does + 1] = g.st end
		end
		if #list == 0 and not t.special then   -- your group: who still needs it, or is still on it (Party.lua)
			local note = ns.PartyNote and ns.PartyNote(t.st, does)
			if note then w = (w and (w .. " · ") or "") .. note end
		end
		local qs = {}
		for _, g in ipairs(group) do for _, q in ipairs(g.st.all or { g.st.q }) do qs[#qs + 1] = q end end
		-- (a plan you turned on that this step is from: the Next box's row says so, a click stops it. 2026-12-03, the
		-- owner: "i dont expect many users to use commands at all the ui needs to be good and clear")
		local plan
		-- (name: the row; stop: what a second click does)
		if t.key == "dungeon" and not t.leftover and run then
			plan = { kind = "dungeon", name = run.name .. " run", stop = "end your " .. run.name .. " run" }
		elseif t.key == "event" and evPlan then
			plan = { kind = "event", name = evPlan.name .. " guide", stop = "stop following " .. evPlan.name }
		elseif t.key == "rep" and repPlan then
			plan = { kind = "rep", name = repPlan.name .. " reputation plan", stop = "end your " .. repPlan.name .. " plan" }
		elseif t.key == "class" and clsFirst then
			plan = { kind = "class", name = "Class quests first", stop = "turn off class quests first" }
		end
		GS.pickNow = false
		local rule = GS.RuleOf(t, clsFirst)   -- (which rule placed it, and its tier: GuideOrder.lua)
		list[#list + 1] = { st = t.st, i = t.i, title = title, lines = lines, sub = sub, where = where, why = w, quests = qs, rule = rule, tier = GS.TIER[rule] or 5,
			cls = t.key == "class" or nil, special = t.special, does = does, spread = t.spread, released = t.released and true or nil,
			pull = t.pullThr, held = t.held, visit = t.visit, plan = plan, words = words }
	end
	ns.GuideSlice("the steps' list")
	-- objectives right beside you go first (2026-11-22 in game, the owner: "why doesn't it combo these quests? I'm next to
	-- a quest object on the way to the quest you have me do": standing at an Abandoned Training Weapon, the first step
	-- was a class quest 371 yards off and the weapons were the second): a shown objectives step with one within
	-- NEAR_OBJ yards, when the first step is farther (not ahead of a travel or other special step)
	-- (not indoors: a straight-line distance goes through the cave roof, 2026-11-22 in game)
	-- (nor on a town visit, nor ahead of a step held first: Visit.lua)
	if not inOrder then ns.GuideNearFirst(list, log) end
	-- (a held quest released and first in the box: yours till it's done, ns.GuideSentTo; one gone from your log forgotten)
	do
		local f = list[1]
		local q = f and f.released and f.st and f.st.k == "c" and log[f.st.q] and f.st.q
		if q and ns.GuideSentTo(q) ~= "visit" then GS.Later(function() ns.GuideSentTo(q, "visit") end) end
		local mine = ns.db and ns.db.guideSent and ns.db.guideSent[ns.PlayerName and ns.PlayerName() or "?"]
		if mine and next(log) then
			for id in pairs(mine) do if not log[id] then GS.Later(function() ns.GuideSentTo(id, false) end) end end
		end
	end
	-- (a hold begun here: the list again with it, as the next pass would have it, so the first answer is the one that
	-- stays; 2026-12-02, the play-through: the second pass merged a spot's objectives otherwise)
	if ns.GuideHoldNote and ns.GuideHoldNote(list[1]) and not holdAgain then
		holdAgain = true
		local out = ns.GuideSteps(n)
		holdAgain = false
		return fromCache({ list = out }, want)
	end
	ns.GuideSlice("objectives beside you")
	-- while you're here (release plan 8c): a later step right beside you, an objective of a quest you carry (within
	-- NEAR_OBJ yards) or a giver the route has you visit later (NEAR_GIVER), so you don't walk back for it
	local nearby = ns.GuideNearbyStep(list, order, log, here)
	chainSpots(list, log)   -- (the later steps' spots on the map and their words, the order settled)
	cache = { n = n, list = list, nearby = nearby, todo = todo, legs = legs, chosen = chosen, best = best,
		cls = { clsHere, clsAway, clsLater }, visit = order.visit, held = held, modes = modes }
	GS.planId = (GS.planId or 0) + 1
	if ns.GuideTripNote then ns.GuideTripNote(list[1], chosen.key, here) end
	GS.Past60Now(list, level)   -- (where you'll be 60: the next pass leaves out what's handed in after it)
	keptPass()
	sayHeld(held, chosen)
	return fromCache(cache, want)
end

-- the steps' words made again from your quest log, the plan as the last pass had it (2026-12-13, the owner, of a pass
-- after every fight: "I feel like it should be fairly rare, only if something goes off plan or changes it"): a kill or
-- a loot that moves a count, 3/9 to 4/9, changes no step, only its words. The where stays the pass's (the nearest of
-- the objective's mobs: the next pass, as you walk, MOVE_YARDS)
function ns.GuideRetitle()
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = e end
	for _, c in ipairs({ cache, showing }) do
		for k, s in ipairs(c and c.list or {}) do
			-- (the later steps from the step before them: chainSpots, below)
			if s.words and not chained(s, k) then
				local ok, title, sub, wh, lines = wordsOf(s, log)
				if ok and title then s.title, s.sub, s.lines = title, sub, lines end
				-- (the same NPC named as the game names it now, on a client not in English: Locale.lua, 2026-12-13)
				local sw = s.where
				if ok and type(wh) == "table" and type(sw) == "table" and sw.whoId and wh.whoId == sw.whoId then sw.who = wh.who end
			end
		end
		if c then chainSpots(c.list or {}, log) end
	end
end

-- the steps the last pass found, never a pass of its own (the map and the minimap, drawn often: a pass is the Next
-- box's, a frame at a time): {} until there's one
function ns.GuideStepsCached(n)
	if not ns.GuideOn() then return {} end
	local c = cache or showing
	-- (nothing worked out yet, a first look: the one pass. The stutter was a pass for every look: the cache short of 8)
	if not c then return ns.GuideSteps(n) end
	return fromCache(c, math.min(n or 3, c.n))
end
-- the steps yours to do now, as the last pass had them ({ {st, ...}, ... } or nil: Bags.lua, what quests still need)
-- (cache or showing: while a pass runs a frame at a time, the steps on show; 2026-12-05, the review: with cache alone,
-- mid-pass the bags stopped keeping route quests' items and the cleanup could offer a quest the guide sends you to)
function ns.GuideTodo() local c = cache or showing; return c and c.todo end
-- The plan as the last pass made it, the one thing every surface reads (the guide review's stage 4, 2026-12-16): id
-- (new with each pass kept), steps (GuideSteps' list), modes (each plan you turned on: { kind, name, state = "leading",
-- "waiting" or "none now", why, stop }). Never starts a pass
function ns.GuidePlan()
	local c = cache or showing
	return { id = GS.planId or 0, steps = c and c.list or {}, modes = c and c.modes or {} }
end
-- whether the plan has you take a quest now: an accept step of it among the steps you're doing now, your class quests
-- or the steps held for a camp (true), or nil when the plan doesn't say (auto-accept then looks along the route as
-- before: GuideRoute.lua's GuideTakesNow). The guide review's stage 4, 2026-12-16: auto-accept worked its answer out
-- again, step by step along the whole route, each time a giver offered a quest
-- Only the steps on show (2026-12-17, the owner's log at 30: 37 quests, auto-accept had taken every quest of the route a
-- giver you talked to had, Cyclonian 2,700 steps early, while "we should establish the loops and take what's needed"):
-- an accept among the plan's steps (a stop's accepts with it), your class quests; not one held for a camp over you, any other
-- quest of the route waits for the guide to list it (false). GS.planStrict false: the whole of what's yours to do now,
-- as before (the play-through's experiments)
GS.planStrict = true
function ns.GuidePlanTakes(q)
	local c = cache or showing
	if not (c and q) then return nil end
	local function one(st)
		if st and st.k == "a" then
			if st.q == q then return true end
			for _, a in ipairs(st.alts or {}) do if a == q then return true end end
		end
		return false
	end
	local function has(list)
		for _, t in ipairs(list or {}) do
			if one(t.st) then return true end
			for _, d in ipairs(t.does or {}) do if one(d) then return true end end
		end
		return false
	end
	if has(GS.planStrict and c.list or c.todo) or (not GS.planStrict and has(c.held)) then return true end   -- (held: waits, strict)
	for _, l in ipairs(c.cls or {}) do if has(l) then return true end end
	if GS.planStrict and c.list and #c.list > 0 then return false end
	return nil
end
-- the plans you turned on, what each is doing now (the pass: GuideSteps). running: a run with steps to do now
function GS.Modes(run, running, nEvent, nRep, level)
	local m = {}
	if run then
		m[#m + 1] = { kind = "dungeon", name = run.name .. " run", stop = "end your " .. run.name .. " run",
			state = running and "leading" or "waiting", why = not running and "only hand-ins left, where the route passes them" or nil }
	end
	local ev = ns.EventPlanned and ns.EventPlanned()
	if ev then
		m[#m + 1] = { kind = "event", name = ev.name .. " guide", stop = "stop following " .. ev.name,
			state = running and "waiting" or nEvent > 0 and "leading" or "none now",
			why = running and ("after your " .. run.name .. " run") or nEvent == 0 and "none of its quests is open to you now" or nil }
	end
	local rp = ns.RepPlanned and ns.RepPlanned()
	if rp then
		m[#m + 1] = { kind = "rep", name = rp.name .. " reputation plan", stop = "end your " .. rp.name .. " plan",
			state = running and "waiting" or nRep > 0 and "leading" or "none now",
			why = running and ("after your " .. run.name .. " run") or nRep == 0 and "none of its quests is open to you now" or nil }
	end
	if ns.ClassFirsting() then
		local nxt = ns.ClassNext and ns.ClassNext(level)
		m[#m + 1] = { kind = "class", name = "Class quests first", stop = "turn off class quests first", state = "leading", next = nxt,
			chosen = ns.ClassFirstChosen and ns.ClassFirstChosen() or false }
	end
	return m
end

-- the level your next class quest opens at (above level: none to do now), or nil: none left on the route. Worked out
-- once a level (class quests first, waiting: GuideSteps; the Class quests page)
-- a key class quest (Class quests first: the ones that teach a skill, a pet, a totem, a demon, a form, poisons or a
-- stance, or give a weapon, and the quests before them in their chains: the data's classKey, wowgold.killtime's
-- key_quests. 2026-12-16, the play-through: every class quest first was 2 to 7 h slower to 60 for warlocks, paladins and
-- Alliance warriors, their armor and side quests across the world; a shaman's totems early, 2.5 to 3 h quicker). Data
-- without the list (older than this addon): every class quest if you turned it on, none as the default
-- class quests first in force: on, and either the data has its key quests or you turned it on yourself (data older
-- than this addon with the default: nothing to put first, nothing worked out)
function ns.ClassFirsting()
	if not (ns.ClassFirst and ns.ClassFirst()) then return false end
	return (ns.qdb and ns.qdb.classKey) ~= nil or (ns.ClassFirstChosen ~= nil and ns.ClassFirstChosen())
end

function ns.ClassKey(q)
	local k = ns.qdb and ns.qdb.classKey
	if not k then return ns.ClassFirstChosen ~= nil and ns.ClassFirstChosen() end
	return q ~= nil and k[q] ~= nil
end

-- a key class quest that's for your levelling now: not grey for you and you're under 60 (2026-12-16: on by default,
-- it sent the speed check's level 60 and a level 23 back for a level 10 stance quest; class quests first is for the
-- levelling, and a quest gone grey is the route's to place)
function ns.ClassKeyNow(q, level)
	if not ns.ClassKey(q) then return false end
	level = level or (UnitLevel and UnitLevel("player")) or 1
	if level >= 60 then return false end
	local lvl = ns.QuestLevelOf(q)
	return not (lvl and grey(lvl, level))
end

function ns.ClassNext(level)
	local key = (level or 0) .. ":" .. (GS.doneGen or 0)
	local classNext = GS.classNext or {}
	GS.classNext = classNext
	if classNext.key == key then return classNext.v end
	local best
	local K = ns.qdb and ns.qdb.classKey
	if K then
		-- (the key quests only, a few dozen, not the whole route: on by default since 2026-12-16 this runs in most passes,
		-- and the route-wide list behind Details > Class quests made a skip 2 to 6 times the work in the speed check)
		-- (yours and the level each opens at, worked out once a route parse: the quests' rows read once, not each pass)
		parse()
		local list = GS.classKeyList
		if not (list and list.steps == GS.steps and list.K == K) then
			list = { steps = GS.steps, K = K }
			for q in pairs(K) do
				if GS.InGuide(q) then
					local Q = ns.Quest(q)
					if Q and not (Q.races and Q.races > 0 and ns.RaceIn and not ns.RaceIn(Q.races))
							and not (Q.cls and Q.cls > 0 and ns.ClassIn and not ns.ClassIn(Q.cls))
							and not (ns.NotYourStart and ns.NotYourStart(Q)) then
						local lvl, req = ns.QuestLevelOf(q) or 0, Q.req or 1
						local from = lvl
						for l = 1, 60 do
							if l >= req and lvl <= l + (l < CLASS_LOW_UNDER and CLASS_AHEAD_LOW or CLASS_AHEAD) then from = l; break end
						end
						list[#list + 1] = q * 64 + from   -- (one number each)
					end
				end
			end
			GS.classKeyList = list
		end
		for _, v in ipairs(list) do
			local q, from = math.floor(v / 64), v % 64
			if from > (level or 0) and (not best or from < best) and not ns.QuestDone(q)
					and not (ns.QuestInLog and ns.QuestInLog(q)) then best = from end
		end
	else
		for _, x in ipairs(ns.GuideClassQuests and ns.GuideClassQuests() or {}) do
			if x.key and not x.done and not x.inLog and x.from and x.from > (level or 0) and (not best or x.from < best) then best = x.from end
		end
	end
	classNext.key, classNext.v = key, best
	return best
end
-- your class's quests on the route, in its order (Details > Class quests, Classes.lua): { {q, name, lvl, from, done,
-- inLog, now}, ... }. from: the level the guide offers it at (state(): CLASS_AHEAD); now: a step of it is yours to do
-- now, as the last pass had it
function ns.GuideClassQuests()
	local S, out, seen = parse(), {}, {}
	local now = {}
	local c = cache or showing
	for _, b in ipairs(c and c.cls or {}) do
		for _, t in ipairs(b) do if t.key == "class" then now[t.st.q] = true end end
	end
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = true end
	local function oneBit(m) while m > 1 and m % 2 == 0 do m = m / 2 end return m == 1 end
	for i = 1, S.n do
		local leg = math.floor(S.kq[i] % 8192 / 4)
		local q = math.floor(S.kq[i] / 8192)
		-- (a class quest of yours the route has among its other steps, not on a class leg: a Tauren shaman's Call of
		-- Earth in Mulgore, a Night Elf priest's Elune's Grace. 2026-12-16, every race and class on the shipped data: the
		-- list read only the class legs)
		local ownCls = not GS.legClass[leg] and not seen[q] and ns.QuestClassRaces
		if ownCls then
			local c = ns.QuestClassRaces(q)
			ownCls = c and c > 0 and oneBit(c) and ns.ClassIn and ns.ClassIn(c)
		end
		-- (and your race's: 2026-12-13, the addon-only review, a new Human warrior's list had the dwarf's, the gnome's and
		-- the night elf's class quests, an Orc's the tauren's and the undead's; the race is on the quest or on its leg. Of a
		-- step's alternatives, the first that's your race's is the one listed)
		local Q
		if (ownCls or (GS.legClass[leg] and not (ns.ClassIn and not ns.ClassIn(GS.legClass[leg])))) and not seen[q]
			and not (GS.legRace[leg] and ns.RaceIn and not ns.RaceIn(GS.legRace[leg])) then
			-- (nor one from another race's starting zone: Forever's Skyborne class quests on Zephras Isle have no race in
			-- the data, and a Tauren warrior's list had The Warrior's Path there, 2026-12-15 the owner: "I assume that's
			-- a mistake, I'm a tauren")
			local function fits(a)
				local A = not Q and ns.Quest(a)
				if A and not (A.races and A.races > 0 and ns.RaceIn and not ns.RaceIn(A.races))
						and not (ns.NotYourStart and ns.NotYourStart(A)) then q, Q = a, A end
			end
			fits(q)
			for _, a in ipairs(S.alts[i] or {}) do fits(a) end
		end
		if Q then
			seen[q] = true
			for _, a in ipairs(S.alts[i] or { q }) do seen[a] = true end
			local lvl = ns.QuestLevelOf(q) or 0
			local req = Q and Q.req or 1
			local from = lvl
			for l = 1, 60 do
				if l >= req and lvl <= l + (l < CLASS_LOW_UNDER and CLASS_AHEAD_LOW or CLASS_AHEAD) then from = l; break end
			end
			local done, inLog, isNow, key = false, false, false, false
			for _, a in ipairs(S.alts[i] or { q }) do
				if ns.ClassKey(a) then key = true end
				if ns.QuestDone(a) then done = true end
				if log[a] then inLog = true end
				if now[a] then isNow = true end
				-- (of a quest each giver has a copy of, the one you have or the guide's on: this page said Innkeeper Pala in
				-- Thunder Bluff, the arrow Gennia Runetotem next door. 2026-12-24, the play review)
				if a ~= q and (log[a] or now[a] and not log[q]) and ns.Quest(a) then q, Q = a, ns.Quest(a) end
			end
			out[#out + 1] = { q = q, name = Q and Q.name or ("Quest " .. q), lvl = lvl, from = from, done = done,
				inLog = inLog, now = isNow, key = key }
		end
	end
	-- and the class quests the route leaves to a dungeon's run (an objective only inside it): yours too, in their place
	-- in the chain, with the dungeon (2026-12-15, the owner with Brutal Armor in the log, its Vial of Phlogiston from
	-- inside Razorfen Kraul: "i dont see this brutal armor quest in the warrior quests?")
	local extra = {}
	local side = (ns.Side and ns.Side()) or "H"
	for id, raw in pairs(ns.qdb and ns.qdb.dsteps and ns.qdb.dsteps[side] or {}) do
		for _, one in raw:gmatch("(%a)(%d+)") do
			local dq = tonumber(one)
			local Q = not seen[dq] and ns.Quest(dq)
			if Q and Q.cls and Q.cls > 0 and oneBit(Q.cls) and not (ns.ClassIn and not ns.ClassIn(Q.cls))
					and not (Q.races and Q.races > 0 and ns.RaceIn and not ns.RaceIn(Q.races))
					and not (Q.name or ""):find("^<") then
				seen[dq] = true
				local D = ns.Dungeon and ns.Dungeon(id)
				local lvl = ns.QuestLevelOf(dq) or 0
				extra[#extra + 1] = { q = dq, name = Q.name or ("Quest " .. dq), lvl = lvl, from = math.max(lvl, Q.req or 1),
					done = ns.QuestDone(dq) and true or false, inLog = log[dq] or false, now = false,
					dungeon = D and D.name or "a dungeon", dungeonId = id, pre = Q.pre, pre1 = Q.pre1 }
			end
		end
	end
	table.sort(extra, function(a, b) if a.lvl ~= b.lvl then return a.lvl < b.lvl end return a.q < b.q end)
	for _, x in ipairs(extra) do
		-- (after the quest it follows when that's listed, else before the first one of a higher level)
		local at
		for i, y in ipairs(out) do
			for _, p in ipairs(x.pre or {}) do if p == y.q then at = i + 1 end end
			for _, p in ipairs(x.pre1 or {}) do if p == y.q then at = i + 1 end end
		end
		if not at then
			at = #out + 1
			for i, y in ipairs(out) do if (y.lvl or 0) > x.lvl then at = i; break end end
		end
		x.pre, x.pre1 = nil, nil
		table.insert(out, at, x)
	end
	return out
end

-- each of a quest's steps on your path and what the guide makes of it now: { "a:todo", "t:skip", ... } (the
-- play-through's diagnosis of route quests it passed over, 2026-11-25)
function ns.GuideStepStates(q)
	local S, out = parse(), {}
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = e end
	local level, skipped = UnitLevel and UnitLevel("player") or 1, skips()
	for i = 1, S.n do
		local kl = S.kq[i] % 8192
		local leg = math.floor(kl / 4)
		local hit = math.floor(S.kq[i] / 8192) == q
		for _, a in ipairs(S.alts[i] or {}) do if a == q then hit = true end end
		if hit and not ((GS.legRace[leg] and ns.RaceIn and not ns.RaceIn(GS.legRace[leg])) or (GS.legClass[leg] and ns.ClassIn and not ns.ClassIn(GS.legClass[leg]))) then
			local st = resolve({ k = KINDS[kl % 4], q = math.floor(S.kq[i] / 8192), leg = leg, grp = S.grp[i], alts = S.alts[i], cls = GS.legClass[leg] },
				log, level, skipped)
			out[#out + 1] = st.k .. ":" .. state(st, log, level, skipped) .. (GS.spareOn[q] and "" or (S.spare[q] and ":spareoff" or ""))
		end
	end
	return out
end

-- items in your bags that start a quest you don't have yet: { {item, q}, ... } (the game says which: a quest item's
-- questID, and isActive once you have the quest)
questStarters = function(log)
	local out = {}
	for _, x in ipairs(ns.BagQuestItems()) do   -- (kept till a bag or a quest changes: Common.lua)
		local q = x.q
		if q and q > 0 and x.item and not x.active and not log[q] and not ns.QuestDone(q) then
			out[#out + 1] = { item = x.item, q = q }
		end
	end
	return out
end

-- quest log cleanup (release plan 8c, 2026-11-17): the quests in your log the guide won't use, { {entry, why}, ... }:
-- ones it has no step for, and grey ones (no XP left) whose objectives and hand-in aren't on the map you're on
-- (ns.QuestLogMax: Common.lua)

local LOG_NEAR_FULL = 3   -- free slots: from here on, the cleanup also suggests what to drop to make room

-- the quests the guide's last pass has you doing (cache.todo and the class lists): never offered for dropping as
-- over-levelled (2026-11-28: on a route that kept a grey class quest, Forged Steel at level 16, the guide sent you to its
-- objectives and the cleanup offered to drop it, so the play-through took it and dropped it 4,406 times)
local function sending()
	local out = {}
	local c = cache or showing
	if not c then return out end
	for _, t in ipairs(c.todo or {}) do if t.st and t.st.k ~= "a" then out[t.st.q] = true end end
	for _, list in ipairs(c.cls or {}) do
		for _, t in ipairs(list) do if t.st and t.st.k ~= "a" then out[t.st.q] = true end end
	end
	return out
end

-- the maps the guide's last pass still has steps on (cache.todo): the route goes back there
local function routeMaps()
	local out = {}
	local c = cache or showing
	for _, t in ipairs(c and c.todo or {}) do
		local a = t.st and GS.legArea[t.st.leg]
		if a then out[a] = true end
	end
	return out
end

local whereKept, whereKey, fullNeeds = {}, nil, nil
function ns.GuideUnneeded(entries)
	parse()
	local level = UnitLevel and UnitLevel("player") or 1
	local here = myArea()
	local out = {}
	entries = entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}
	local back = #entries < ns.QuestLogMax() - LOG_NEAR_FULL and routeMaps() or {}   -- (with room in the log)
	-- (the map each quest's hand-in or objectives are on, kept while your log, the map you're on, your level and the
	-- guide's events are as they were: which map doesn't change as you walk about it. Each redraw of the Next box looked
	-- each up again, ~1 ms; 2026-12-06, the owner's profiler at 23 in the Barrens, "getting stutters". Not kept until a
	-- frame's been drawn: ns.KeptKey)
	local kept = ns.KeptKey and ns.KeptKey() ~= nil
	-- (each quest's kept by which of its objectives are done, not by the log's version: that moved with every kill's
	-- count, and each quest's map was looked up again after every kill, ~2-3 ms with a full log; 2026-12-07, Details >
	-- Speed's "Next box". The map goes by the objectives still open, not by how far along they are)
	local wkey = table.concat({ tostring(here), level, tostring(GS.eventGen), tostring(GS.doneGen) }, "|")
	if wkey ~= whereKey or not kept then whereKept, whereKey = {}, wkey end
	local function areaOf(k, e)
		local sig = { k, e.id, e.complete and "+" or "-" }
		for _, o in ipairs(e.objectives or {}) do sig[#sig + 1] = o.done and "1" or "0" end
		local key = table.concat(sig)
		local v = whereKept[key]
		if v == nil then
			local w = ns.GuideWhere({ k = k, q = e.id }, e)
			v = w and w.area or false
			whereKept[key] = v
		end
		return v or nil
	end
	for _, e in ipairs(entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}) do
		local lvl = ns.QuestLevelOf(e.id) or e.level
		local wa = ns.ReadyToHandIn(e) and areaOf("t", e)
		if wa and here and wa == here then
			-- (never one ready to hand in on this map: 2026-11-24, The Adventurer, done, Brakk in front of you, read "Drop")
		elseif wa and back[wa] then
			-- (nor one ready to hand in on a map the route goes back to, with room in the log: handed in when you're
			-- there, on the route or not (GuideHandinsFirst). 2026-12-06 in game, the owner at 23 in the Barrens, with
			-- Thule Ravenclaw and Mura Runetotem done for the Silverpine Sepulcher, the route back in Silverpine at 24:
			-- "I have other grey and green quests, are they still valid?")
		elseif GS.inPlan(e.id) then
			-- (one a plan you follow has you do: a dungeon run's quest gone gray while the run waited is still the run's.
			-- 2026-12-05, the play-through: Rear Guard Patrol, a Ruins of Lordaeron run's, offered to drop at 23, dropped,
			-- and taken again for the run, over and over)
		elseif not GS.InGuide(e.id) then
			-- (nor one done beside a quest of the route's: Beside.lua)
			if not (ns.GuideSentTo(e.id) and ns.GuideBesideMate and ns.GuideBesideMate(e.id, level, entries)) then
				out[#out + 1] = { e = e, why = "not on Goldfang's route" }
			end
		elseif skips()[e.id] and not ns.ReadyToHandIn(e) then
			-- (one you skipped: the guide won't send you to it again, so it sat in the log; 2026-12-05 in game, the owner's
			-- Ceasing Operations, an elite group quest skipped at 10, still there at 20)
			out[#out + 1] = { e = e, why = "you skipped it: the guide won't send you to it" }
		elseif lvl and grey(lvl, level) and ns.GuidePath() ~= "all" then   -- (the completionist keeps them)
			local ga = areaOf(e.complete and "t" or "c", e)
			if neededLater(level)[e.id] or GS.inClass[e.id] or sending()[e.id] then
				-- (wherever it is, never one a quest to come needs, a class quest or one the guide sends you to: its giver
				-- isn't on the route again once it's gray, so dropped it was gone, and what follows it too. 2026-12-22, a review)
			elseif not (ga and here and ga == here) then
				out[#out + 1] = { e = e, why = "gray: no XP left in it, and it's elsewhere" }
			elseif not ns.ReadyToHandIn(e) and not ns.GuideLowPays(e.id, level) then
				-- (on this map too, once the guide no longer sends you to it: its objectives aren't right here, LOW_NEAR.
				-- 2026-11-27, the owner, as for the levelling route above)
				local w = ns.GuideWhere({ k = e.complete and "t" or "c", q = e.id }, e)   -- (where on it: how far you are)
				local y = w and ns.ArrowBearing and ns.ArrowBearing(w)
				if not (y and y <= LOW_NEAR) then
					out[#out + 1] = { e = e, why = "over-leveled: gray now, the Fastest route won't do it", over = true }
				end
			end
		end
	end
	-- the log nearly full (2026-11-23, the owner: "yes do all 4": suggest what to drop): grey ones first, then the one
	-- whose turn comes furthest along the route; never one that's done (hand it in), nor one a quest still to come needs
	if #out == 0 and #entries >= ns.QuestLogMax() - LOG_NEAR_FULL then
		-- (what the route's quests not done yet need first: kept while the route and the quests you've done are as they
		-- were, GS.doneGen. It went through every quest of the route, ~2,000 decoded, each redraw of the Next box with
		-- your log nearly full; 2026-12-06, the owner's stutter)
		local needed = fullNeeds and fullNeeds.S == GS.steps and fullNeeds.gen == GS.doneGen and kept and fullNeeds.set
		if not needed then
			needed = {}
			for id in GS.EachInGuide() do
				local Q = ns.Quest(id)
				if Q and not ns.QuestDone(id) then
					for _, p in ipairs(Q.pre or {}) do needed[p] = true end
					for _, p in ipairs(Q.pre1 or {}) do needed[p] = true end
				end
			end
			fullNeeds = { S = GS.steps, gen = GS.doneGen, set = needed }
		end
		local grey_, far, farAt = nil, nil, -1
		for _, e in ipairs(entries) do
			-- (nor a class quest or one the guide sends you to, as above: 2026-12-22, a review)
			if not e.complete and not needed[e.id] and not GS.inPlan(e.id) and not GS.inClass[e.id] and not sending()[e.id] then
				local lvl = ns.QuestLevelOf(e.id) or e.level
				if lvl and grey(lvl, level) then grey_ = grey_ or e end
				local at = ns.GuideOrder and ns.GuideOrder(e.id) or math.huge
				if at > farAt then far, farAt = e, at end
			end
		end
		if grey_ then
			out[#out + 1] = { e = grey_, why = "your log is nearly full: gray, no XP left in it", full = true }
		elseif far then
			-- (full: a pick to make room, not a quest the guide won't use; the catch-up card leaves these, CatchUp.lua)
			out[#out + 1] = { e = far, why = "your log is nearly full: its turn comes furthest along the route", full = true }
		end
	end
	return out
end

-- dropping a quest takes two clicks on the Next box (2026-11-23, the owner: "use the two-click confirm"; the game's
-- own "Abandon quest?" popup, shown from an addon, can taint Blizzard's later popups): the first asks ("Yes, drop
-- it"), the second within DROP_ASK seconds drops it; anything else, or waiting, keeps it
local DROP_ASK = 10
local dropAsk
function ns.DropPending(questID)
	return dropAsk ~= nil and dropAsk.id == questID and time and (time() - dropAsk.at) <= DROP_ASK or false
end
function ns.AbandonAsk(questID)
	if not questID then return end
	if not ns.DropPending(questID) then
		dropAsk = { id = questID, at = time and time() or 0 }
		if C_Timer and C_Timer.After then
			C_Timer.After(DROP_ASK + 0.5, function() if ns.RefreshTracker then pcall(ns.RefreshTracker) end end)
		end
	else
		dropAsk = nil
		ns.AbandonNow(questID)
	end
	if ns.RefreshTracker then ns.RefreshTracker() end
end
-- the game's abandon for one quest, by its ID (the selection is the game's: each call selects its own quest, so several
-- in a row drop each; the catch-up card's "Drop these N", CatchUp.lua). Whether the game had a way to
function ns.AbandonNow(questID)
	if not questID then return false end
	if C_QuestLog and C_QuestLog.SetSelectedQuest and C_QuestLog.SetAbandonQuest and C_QuestLog.AbandonQuest then
		C_QuestLog.SetSelectedQuest(questID)
		C_QuestLog.SetAbandonQuest()
		C_QuestLog.AbandonQuest()
		return true
	end
	return false
end

-- /gf cleanup: the list in chat
function ns.GuideCleanup()
	local list = ns.GuideUnneeded()
	if not ns.Print then return end
	local n = #(ns.QuestLogEntries and ns.QuestLogEntries() or {})
	if #list == 0 then
		ns.Print(string.format("Quest log %d/%d: the guide uses everything in it.", n, ns.QuestLogMax()))
		return
	end
	ns.Print(string.format("Quest log %d/%d: %d the guide won't use (click \"Drop\" in the guide box, then again to confirm):",
		n, ns.QuestLogMax(), #list))
	for _, u in ipairs(list) do ns.Print("  [" .. (u.e.level or "?") .. "] " .. (u.e.title or u.e.id) .. ": " .. u.why) end
end

-- Details > Guide (release plan 8c, the full step list): what's next, the zone you're in step by step (skipped ones to
-- bring back), and the route's zones in order (click one to go there); undo the last skip
local GREY, WHITE = "|cff8d8b85", "|cffffffff"

function ns.GuideItems()
	if not ns.GuideOn() then
		return { { title = "The leveling guide is off", sub = ns.SettingPath("guide", "Leveling guide") ..
			" (no guide at 60 or on a bank character)" } }
	end
	local list = ns.GuideSteps(3)
	local c = cache or showing or {}   -- (a pass on its way: the last one's zones stay. 2026-12-24: after a death the page lost them)
	local items = { { header = "Next" } }
	for i, l in ipairs(list) do
		-- (the why only when it says something, as the arrow's hover has it: the route's own order isn't news;
		-- 2026-12-07, the text audit)
		local why = ns.UsefulWhy and ns.UsefulWhy(l.why) or l.why
		items[#items + 1] = { title = l.title, sub = (l.sub or "") .. (why and ("  ·  " .. why) or ""),
			pill = i == 1 and "now" or nil, pillStyle = "warn" }
	end
	local near = c.nearby
	if near then
		items[#items + 1] = { title = "Also here: " .. (near.title or ""), sub = string.format("%s · %s", ns.YardsText(near.yards), near.sub or "") }
	end
	local refresh = function() if ns.RefreshDetails then ns.RefreshDetails() end end
	-- starting from here (CatchUp.lua): the catch-up card's parts, or a click to start it
	if ns.CatchUpItems then ns.CatchUpItems(items, refresh) end
	local ask = ns.GuideLeaveAsk()
	if ask then
		items[#items + 1] = { title = "Leave " .. ask.name .. " out from now on?", sub = string.format(
			"Skipped %d times. Yes: left out on all your characters", ask.skips),
			onClick = function() ns.GuideLeaveOut(true); refresh() end, click = "Click: yes, leave it out." }
		items[#items + 1] = { title = "Keep " .. ask.name, sub = "No: it stays in the guide, and isn't asked again",
			onClick = function() ns.GuideLeaveOut(false); refresh() end }
	end
	local pinned = stays()[ns.PlayerName and ns.PlayerName() or "?"]
	if pinned then
		items[#items + 1] = { title = "Follow the route again", sub = "You picked " .. (ns.ZoneName(pinned) or "a zone"),
			onClick = function() ns.GuideFocus(nil); refresh() end }
	end
	-- your class quests, then the zone you're doing, step by step
	local chosen = c.chosen
	local clsN = 0
	for _, b in ipairs(c.cls or {}) do clsN = clsN + #b end
	if clsN > 0 then
		-- (the next three, then Class quests has them all: 2026-12-11, the owner: "any other menu items very similar?")
		-- (one step, zone or quest said as one: 2026-12-13, the addon-only review, "1 steps left", "1 zones", "1 quests")
		items[#items + 1] = { header = "Class quests and training  " .. GREY .. clsN .. (clsN == 1 and " step|r" or " steps|r") }
		local shown = 0
		for _, b in ipairs(c.cls) do
			for _, t in ipairs(b) do
				if shown < 3 then
					local title, sub = (t.special and t.special.title), (t.special and t.special.sub)
					if not t.special then title, sub = ns.GuideText(t.st, nil) end
					items[#items + 1] = { title = title, sub = sub }
				end
				shown = shown + 1
			end
		end
		if clsN > 3 then
			items[#items + 1] = { title = GREY .. string.format("+ %d more on Class quests|r", clsN - 3), click = "Click: Details > Class quests.",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("classquests") end end }
		end
	end
	if chosen and chosen.area then
		local here = {}
		for _, t in ipairs(c.todo or {}) do if t.key == chosen.key then here[#here + 1] = t end end
		items[#items + 1] = { header = (ns.ZoneName(chosen.area) or "This zone") .. "  " .. GREY .. #here ..
			(#here == 1 and " step left|r" or " steps left|r") }
		for i, t in ipairs(here) do
			if i > 60 then
				items[#items + 1] = { title = GREY .. "+ " .. (#here - 60) .. " more|r" }
				break
			end
			local title, sub = ns.GuideText(t.st, nil)
			items[#items + 1] = { title = title, sub = sub }
		end
	end
	-- what you skipped, newest first (click one to bring it back)
	local sk = {}
	for q, v in pairs(skips()) do if v then sk[#sk + 1] = { q = q, at = type(v) == "number" and v or 0 } end end
	table.sort(sk, function(a, b) return a.at > b.at end)
	if #sk > 0 then
		items[#items + 1] = { header = "Skipped  " .. GREY .. #sk .. "|r" }
		-- (with what you skipped, not in the Next list, where it looked like a step to do: 2026-12-07, the text audit)
		items[#items + 1] = { title = "Undo last skip", sub = "Brings back the one you skipped last", click = "Click: bring it back.",
			onClick = function() ns.GuideUnskip(); refresh() end }
		for i, x in ipairs(sk) do
			if i > 30 then break end
			local Q, q = ns.Quest(x.q), x.q
			items[#items + 1] = { title = GREY .. (Q and Q.name or ("quest " .. q)) .. "|r",
				sub = Q and Q.zone and ns.ZoneName(Q.zone) or "", pill = "skipped", pillStyle = "mute",
				click = "Click: bring it back.", onClick = function() ns.GuideUnskip(q); refresh() end }
		end
	end
	-- left out on all your characters (you said yes after skipping it twice)
	local lo = {}
	for q, at in pairs(leftOut().out) do lo[#lo + 1] = { q = q, at = type(at) == "number" and at or 0 } end
	table.sort(lo, function(a, b) return a.at > b.at end)
	if #lo > 0 then
		items[#items + 1] = { header = "Left out on all your characters  " .. GREY .. #lo .. "|r" }
		for i, x in ipairs(lo) do
			if i > 30 then break end
			local Q, q = ns.Quest(x.q), x.q
			items[#items + 1] = { title = GREY .. (Q and Q.name or ("quest " .. q)) .. "|r",
				sub = Q and Q.zone and ns.ZoneName(Q.zone) or "", pill = "left out", pillStyle = "mute",
				click = "Click: bring it back.", onClick = function() ns.GuideLeaveOut(false, q); refresh() end }
		end
	end
	-- the route: each zone with what's left in it, in route order
	local zones = {}
	for _, L in pairs(c.legs or {}) do zones[#zones + 1] = L end
	table.sort(zones, function(a, b) return a.first < b.first end)
	if #zones > 0 then
		items[#items + 1] = { header = "The route  " .. GREY .. #zones .. (#zones == 1 and " zone|r" or " zones|r"),
			note = "the quests open to you now: more open as you level" }
		for _, L in ipairs(zones) do
			local mark = (chosen and L.key == chosen.key) and "now" or (c.best and L.key == c.best.key and "best") or nil
			items[#items + 1] = { title = (ns.ZoneName(L.area) or "?"), sub = string.format("%d %s%s", L.n, L.n == 1 and "quest" or "quests",
				L.gold > 0 and (" · " .. ns.UI.PlainShort(L.gold)) or ""), pill = mark, pillStyle = mark == "now" and "warn" or "good",
				click = "Click: go there next.", onClick = function() ns.GuideFocus(L.area); refresh() end }
		end
	end
	-- the nearest service: what /gf near did, a click each (2026-12-03, the owner: "i dont expect many users to use
	-- commands at all the ui needs to be good and clear"). The arrow goes there, and back to the guide once you are
	if ns.Near then
		items[#items + 1] = { header = "Find the nearest", note = "click: the arrow points there, then back to the guide" }
		for _, x in ipairs({ { "repair", "Repair" }, { "inn", "Innkeeper" }, { "flight", "Flight master" },
			{ "trainer", "Your class trainer" }, { "mail", "Mailbox" }, { "food", "Food and drink" }, { "bank", "Bank" },
			{ "ah", "Auction house" } }) do
			local kind = x[1]
			items[#items + 1] = { title = x[2], click = "Click: the arrow to the nearest.",
				onClick = function() ns.Near(kind); refresh() end }
		end
	end
	return items
end

-- the quests held for a camp well over you in the zone you're doing, in the route's order (nil if none): { { st, lift,
-- camp, at = "giver" | "objectives" }, ... } (GuideSteps; the Next box's "Held:" row, ns.GuideHeldWords). all: every
-- zone's (the play-through's count)
function ns.GuideHeld(all)
	if not ns.GuideOn() then return nil end
	ns.GuideSteps(3)
	local c = cache or showing
	local key = c and c.chosen and c.chosen.key
	local out = {}
	for _, h in ipairs(c and c.held or {}) do if all or h.key == key then out[#out + 1] = h end end
	return #out > 0 and out or nil
end

-- the zones with quests open to you now, { [area] = true }, or nil before the guide's first pass (Writs.lua)
function ns.GuideZonesLeft()
	local c = cache or showing
	if not (c and c.legs) then return nil end
	local out = {}
	for _, L in pairs(c.legs) do if L.area then out[L.area] = true end end
	return out
end

-- the step right beside you that isn't next (nil if none): { st, title, sub, where, yards }
function ns.GuideNearby()
	if not ns.GuideOn() then return nil end
	ns.GuideSteps(3)
	local c = cache or showing
	return c and c.nearby
end

-- an error in a guide pass (2026-11-25 review: the guide's update and this weren't caught, so one bad quest record
-- raised the same error every 3 s as you moved): reported once per message, to the error handler Core.lua records
-- through (Today's "Goldfang error", /gf check); the Next box and the arrow keep the last steps that worked
local guideErrors = {}
local function guideError(err)
	local m = tostring(err)
	if guideErrors[m] then return end
	guideErrors[m] = true
	local h = geterrorhandler and geterrorhandler()
	if h then pcall(h, m) elseif ns.NoteError then pcall(ns.NoteError, m) end
end

local function pointArrow(asItStands)
	local o = ns.arrowOverride   -- (your corpse, /gf near: Services.lua)
	if o then
		ns.ArrowTarget(o.t, o.title, o.why)
	else
		-- (the box on its Gold or Professions tab: that step's place, Services.lua)
		-- (one in another city: the flight, crossing or hearth there first, named with who it's for. Travel.lua)
		local t, title, step, far = ns.TabStep()
		local leg = far and ns.TravelLeg(t)
		if leg then return ns.ArrowTarget(leg.special.where, leg.special.title, step .. (title and (": " .. title) or "")) end
		if t then return ns.ArrowTarget(t, title, step) end
		-- (asItStands: from the box's redraw, never a pass of its own, ~70 ms in one frame. None yet: its end points it)
		local cur = (asItStands and ns.GuidePlan().steps or ns.GuideSteps(1))[1]
		ns.ArrowTarget(cur and cur.where, cur and cur.title, cur and cur.why)
		if ns.LearnFirst then ns.LearnFirst(cur and cur.st and cur.st.q ~= 0 and cur.st.q or nil) end   -- (stalls)
	end
end

-- (the box drawn on another tab, or its steps changed: Tracker.lua)
function ns.PointArrow()
	local was = ns.ArrowNow()
	local ok, err = pcall(pointArrow, true)
	if not ok then guideError(err) end
	if ns.ArrowNow() ~= was and ns.UpdateGuideButtons then pcall(ns.UpdateGuideButtons) end   -- (the Target button: who's there)
end

local changed
-- (each NPC decoded once for the whole redraw: ns.QBatch)
function ns.GuideChanged()
	if ns.QBatch then return ns.QBatch(changed) end
	return changed()
end
-- the box and the arrow (the redraw's first frame after a pass: changedBox; the rest the frame after, changedRest)
local function changedBox()
	if ns.RefreshTracker then
		local ok, err = pcall(ns.RefreshTracker)
		if not ok then guideError(err) end
	end
	if ns.ArrowTarget then
		local ok, err = pcall(pointArrow)
		if not ok then guideError(err) end
	end
end
local function changedRest()
	if ns.UpdateGuideButtons then pcall(ns.UpdateGuideButtons) end   -- the quest item and target buttons (Buttons.lua)
	if ns.GuideMapStale then ns.GuideMapStale() end                  -- the open world map's way, drawn again (Pins.lua)
	if ns.PartySend then ns.PartySend() end                          -- your group's Goldfang (Party.lua)
	-- the Next box opened out into the window shows the guide too (2026-11-22 in game: three Training Weapons looted, the
	-- window still said 2/6: only the folded box, hidden then, was redrawn)
	if GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown() and ns.RefreshPlan then   -- (Today shows the guide's step)
		ns.detailsKeep = true   -- (the gold plan as it is: Details.lua)
		pcall(ns.RefreshPlan)
		ns.detailsKeep = nil
	end
end
changed = function()
	changedBox()
	changedRest()
end

-- your quests changed, or your level: work the step out again (a second later: the log settles after an event)
local f = CreateFrame("Frame")
-- (out of combat and off a flight: one pass then, 2026-11-25, as passes wait while you fight or fly: GuideTick)
for _, e in ipairs({ "QUEST_ACCEPTED", "QUEST_TURNED_IN", "QUEST_REMOVED", "QUEST_LOG_UPDATE", "PLAYER_LEVEL_UP", "PLAYER_LOGIN",
	"ZONE_CHANGED_NEW_AREA", "LEARNED_SPELL_IN_TAB", "TRAINER_CLOSED", "BAG_UPDATE_DELAYED", "PLAYER_REGEN_ENABLED",
	"PLAYER_CONTROL_GAINED" }) do
	pcall(f.RegisterEvent, f, e)
end
local due   -- when to work it out again (no timer: the frame's update checks)
local anyEvents = 0   -- (each of the guide's events: a staged redraw dropped when one came between its frames)
-- (2026-11-22: once due, more events don't push it back: the log can update every moment while you loot and fight, and
-- the step waited for a quiet second that didn't come)
-- (what quests to come need, neededLater, goes by the quests you've done, your level and the route: worked out again when
-- a quest's handed in, taken or dropped, not on the log's updates of each kill and loot, the bags, a fight's end. 2026-12-06,
-- the owner's profiler at 23 in the Barrens, "getting stutters": ~17 ms of the Next box's redraw after each kill)
local COUNTS_FOR_NEED = { QUEST_LOG_UPDATE = false, BAG_UPDATE_DELAYED = false, PLAYER_REGEN_ENABLED = false,
	PLAYER_CONTROL_GAINED = false }
-- (a fight's end and the loot after it work the steps out again only when something the steps go by changed: 2026-12-13,
-- the owner's Goldfang Perf, every fight's end a guide pass and the arrow's walk worked out again, Goldfang Guide 69 ms
-- and Goldfang 42 ms over its 3 s, the biggest addon share then, after a mob no quest of yours needs too. A kill or loot
-- for a quest is QUEST_LOG_UPDATE's; the bags count when an item that starts a quest, or one a quest in your log needs
-- first, came or went, or a profession changed: ns.GuideHeldSig and the log's Q.need)
local logSig
local function logState()
	local parts = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		-- (failed too: a quest failing with no count moved retitled the old step and ran no pass. 2026-12-22, the product
		-- review)
		local p = tostring(e.id) .. (e.complete and "!" or ":") .. (e.failed and "x" or "")
		for _, o in ipairs(e.objectives or {}) do p = p .. (o.done and "1" or "0") end
		parts[#parts + 1] = p
	end
	table.sort(parts)
	return table.concat(parts, ",")
end
local bagsSig
local function guideBags()
	local parts = { ns.GuideHeldSig(parse()) }
	for q, iid in pairs(ns.GuideSummons) do if not ns.QuestDone(q) then parts[#parts + 1] = iid .. (haveItem(iid) and "+" or "-") end end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local Q = ns.Quest(e.id)
		for _, iid in ipairs(Q and Q.need or {}) do parts[#parts + 1] = iid .. (haveItem(iid) and "+" or "-") end
	end
	return table.concat(parts, ",")
end
f:SetScript("OnEvent", function(_, event)
	if event == "PLAYER_REGEN_ENABLED" then return end   -- (what came in the fight is due already: GuideTick)
	-- (your log's quests, each one's objectives done or not and whether it's complete: as they were, a count moved, and
	-- the steps' words only are made again, ns.GuideRetitleSoon; else a pass, as before)
	if event == "QUEST_LOG_UPDATE" or event == "PLAYER_LOGIN" or event == "QUEST_ACCEPTED" or event == "QUEST_REMOVED"
			or event == "QUEST_TURNED_IN" then
		local ok, sig = pcall(logState)
		if event == "QUEST_LOG_UPDATE" and ok and sig == logSig and logSig then
			if ns.GuideRetitleSoon then ns.GuideRetitleSoon() end
			return
		end
		logSig = ok and sig or nil
	end
	if event == "BAG_UPDATE_DELAYED" or event == "PLAYER_LOGIN" then
		local ok, sig = pcall(guideBags)
		if event == "BAG_UPDATE_DELAYED" and ok and sig == bagsSig then GS.eventGen = (GS.eventGen or 0) + 1; return end
		bagsSig = ok and sig or nil
	end
	anyEvents = anyEvents + 1
	if COUNTS_FOR_NEED[event] ~= false then GS.needDirty, GS.doneGen = true, (GS.doneGen or 0) + 1 end
	if COUNTS_FOR_NEED[event] ~= false or event == "BAG_UPDATE_DELAYED" then GS.eventGen = (GS.eventGen or 0) + 1 end   -- (GuideUnneeded's kept maps: a quest's, your bags')
	if ns.db and not due then due = (GetTime and GetTime() or 0) + 1 end
end)
-- as you move (2026-11-22 in game: the nearest objective and "right here" are where you are, and nothing redid them
-- between quest events): every MOVE_CHECK seconds, again once you're MOVE_YARDS from where it was last worked out
local MOVE_CHECK, MOVE_YARDS = 3, 60   -- (a guide pass costs tens of ms: on foot, about every 8 s)
local moveAt, lastPos = 0, nil
-- no passes on a flight or in a fight (2026-11-25 review: a pass is ~12 ms, every 3 s on a flight path at 30 yd/s and
-- a second after each loot in combat; at 60 fps that's a dropped frame): what came in waits, and one pass runs once
-- you've landed or the fight's over
local held
local movedAgain = false   -- (asked again while a pass was on its way: another once it's done, GuideRefreshLater)
local stage, stageGen
local skippedLast = false   -- (a pass's redraw left to the next one: GuidePassStep)
local changedGen   -- (the guide's events when the redraw due was asked for, anyEvents)
local changedDue   -- (a pass ended a frame at a time: its redraw on the next frame, GuidePassStep)
local retitleDue   -- (a count moved, nothing else: the steps' words made again and drawn, no pass; ns.GuideRetitle)
-- (once for the log's updates of a kill and its loot, which come several at a time: RETITLE_GAP on from the first, as a
-- pass's due waits for the log to settle; the speed check's camp, 34 box redraws for 10 kills without it)
local RETITLE_GAP = 1
-- (not while a pass is due or on its way: its own redraw has the words, made from the log as it is then)
function ns.GuideRetitleSoon()
	if due or pass then return end
	retitleDue = retitleDue or ((GetTime and GetTime() or 0) + RETITLE_GAP)
end
-- (that redraw in three frames: the box's dear parts worked out, ns.TrackerPrep; the box and the arrow; the buttons, the
-- map, your group and the window. 2026-12-11, Goldfang Perf in game: the whole redraw in one frame, 8-18 ms)
stage = nil
local redrawWaited = false   -- (and a frame more if that one was already taken: GuideTick)
local PASS_WAITS, passWaits = 3, 0   -- (a pass's share waits for a frame that isn't taken: GuideTick)
-- this frame's taken: another big job claimed it (the map pins, after waiting for one) or already took a whole share
local function frameTaken()
	return (ns.FrameClaimed and ns.FrameClaimed()) or (ns.FrameUsed and ns.FrameUsed() >= PASS_MS) or false
end
-- (nor in a raid, a battleground or an arena: no quests to route there; the pass once you're out, 2026-12-09)
local function busy()
	return ns.Known(UnitOnTaxi and UnitOnTaxi("player")) or ns.InCombat()   -- (guarded: Core.lua; 2026-12-08)
		or (ns.InBigInstance and ns.InBigInstance()) or (ns.Settling and ns.Settling()) or false
end
local settled = false   -- (held by the moment after a fight, ns.Settling: the pass at once once it's over, the loot in)
-- work the steps out again a frame at a time (the steps of now on show meanwhile); none on show: on the next look
function ns.GuideRefreshLater()
	-- (nothing worked out and nothing on show: at once, but not in a fight or on a flight, where it was a whole pass in
	-- one frame, 155-225 ms in Details > Speed: then a pass once it's over, as for any event)
	if not cache and not showing then
		if busy() then held = true; return end
		-- (a frame at a time then too, as after a login: GuideWarm. 2026-12-26)
		ns.GuideInvalidate(true)
		if not ns.GuideWarm() then ns.GuideChanged() end
		return
	end
	-- (a pass on its way: finished, then another, not thrown away and begun again. Each MOVE_YARDS on the move and each
	-- of the guide's events began one afresh, wasted work, 2026-12-12. GuideInvalidate still drops it at once)
	if pass then movedAgain = true; return end
	showing = cache or showing
	cache = nil
	holdAgain = false   -- (a pass replaced mid-way can't leave it on: 2026-12-05, the review)
	-- (its own spare quests and path while it runs: a pass between its frames sees the ones of the steps on show)
	pass = { co = coroutine.create(function() return ns.GuideSteps(showing.n) end), spare = GS.spareOn, comp = GS.completionist,
		events = anyEvents }
end
-- (a pass that's due, now rather than once the log has settled: QuestDB.lua's lookAgain)
function ns.GuideSoon() due = GetTime and GetTime() or 0 end
ns.GuideRefreshBusy = function() return pass ~= nil end   -- (tests)
-- the first pass after a login or /reload a frame at a time too, nothing on show meanwhile but "working out" (the Next
-- box's line, Tracker.lua): it was the whole route in the login's frame, 2026-12-12, the owner's Goldfang Perf and
-- Details > Speed, PLAYER_LOGIN up to 207 ms and the box's first draw 230. GuideTodo and the class list say nothing yet
-- (nil, as before anything was worked out), so nothing's dropped or kept by an empty list
function ns.GuideWarm()
	if cache or showing or pass or not ns.GuideOn() then return false end
	showing = { n = 8, list = {}, warming = true }
	pass = { co = coroutine.create(function() return ns.GuideSteps(8) end), spare = GS.spareOn, comp = GS.completionist,
		events = anyEvents }
	return true
end
function ns.GuideWarming() return cache == nil and showing ~= nil and showing.warming == true end
-- something that decides the steps changed as you play (a flight path learned, your hearth used, a town visit's stop
-- done, your gear worn out, a giver away or back, your group's steps): all of them worked out again, a whole pass as
-- GuideInvalidate has it, but a frame at a time with the steps of now on show meanwhile (GuideRefreshLater; none on show:
-- at once). keepStep: as GuideInvalidate's. A choice you click (a skip, a setting, a plan) is still worked out at once
-- (GuideInvalidate, then GuideChanged): the step you clicked away goes as you click. 2026-12-07, Details > Speed in game:
-- "Guide: showing the step" 47.7 ms and "Next box" 46.8, the whole route worked out inside the Next box's redraw
function ns.GuideRedo(keepStep)
	GS.memo, holdAgain = nil, false
	if not keepStep then GS.heldStep = nil end
	ns.GuideRefreshLater()
end
-- the guide will redraw the Next box in a moment (a pass running or due, out of a fight and off a flight): its own
-- timed redraw waits for it (Tracker.lua)
function ns.GuideRedrawSoon()
	-- (in a fight, on a flight or in a raid nothing's drawn till it's over; after a fight's end, held, it is: soon)
	if ns.Known(UnitOnTaxi and UnitOnTaxi("player")) or ns.InCombat() or (ns.InBigInstance and ns.InBigInstance()) then return false end
	return changedDue or pass ~= nil or due ~= nil or held == true or stage ~= nil
end
-- the pass's next share (ms: PASS_MS less what Goldfang's other big jobs took of this frame, ns.FrameUsed; tests:
-- math.huge)
function ns.GuidePassStep(ms)
	local p = pass
	if not p then return end
	local share = ms
	if not share then
		share = math.max(PASS_MIN, PASS_MS - (ns.FrameUsed and ns.FrameUsed() or 0))
	end
	local mySpare, myComp = GS.spareOn, GS.completionist
	GS.spareOn, GS.completionist = p.spare, p.comp
	local t0 = clockMs()
	slicing, sliceEnd = true, t0 + share
	stretchAt, stretchFrom = t0, stretchFrom and ("the next frame after " .. stretchFrom) or "the pass's start"
	local ok, err = coroutine.resume(p.co)
	slicing = false
	stretch("the end of its share")
	stretchAt = nil
	if not ms and ns.FrameNote then ns.FrameNote(clockMs() - t0) end
	p.spare, p.comp = GS.spareOn, GS.completionist
	if pass ~= p then return end   -- (invalidated meanwhile: dropped)
	if coroutine.status(p.co) ~= "dead" then
		GS.spareOn, GS.completionist = mySpare, myComp
		return
	end
	pass, showing = nil, nil
	-- (the bags and the log as this pass saw them: what a later change is told by, guideBags and logState)
	local okB, sigB = pcall(guideBags)
	if okB then bagsSig = sigB end
	local okL, sigL = pcall(logState)
	if okL and not movedAgain then logSig = sigL end
	if movedAgain then movedAgain = false; due = due or ((GetTime and GetTime() or 0)) end   -- (asked again meanwhile)
	if not ok then
		cache, holdAgain = nil, false
		error(err, 0)   -- (as it was said: this line's number put before it made it another error, reported again)
	end
	-- (the redraw it brings, the Next box, the arrow and the buttons, on the next frame: not on top of this frame's share of
	-- the pass. 2026-12-05, the owner's profiler while questing in a camp: the two together were the guide's biggest
	-- frame after a kill. Tests asking for a share (ms) get it at once)
	-- (your quests changed while it was worked out and the next pass is due: its redraw left to that one, once in a row.
	-- Drawn, the box worked the new log out cold in one frame: the speed check's camp, its log swapped in, ~7 M
	-- instructions; 2026-12-11)
	if not ms and p.events ~= anyEvents and due and not skippedLast then skippedLast = true; return end
	skippedLast = false
	if ms then ns.GuideChanged() else changedDue, changedGen = true, anyEvents end
end

function ns.GuideTick(now)
	now = now or (GetTime and GetTime() or 0)
	-- (a pass that ended last frame: GuidePassStep. Not in a frame the pins or the Next box already took, ns.FrameUsed)
	local timed = ns.FrameTimed or function(fn) return fn() end
	if stage == "box" then
		-- (your quests or bags changed since the frame before: dropped, the pass due for that change redraws it. Drawn,
		-- the box worked the new log out cold in one frame, ~7 M instructions in the speed check's camp)
		if anyEvents ~= stageGen then stage = nil; return end
		stage = "rest"
		timed(function() if ns.QBatch then ns.QBatch(changedBox) else changedBox() end end)
		return
	elseif stage == "rest" then
		stage = nil
		timed(function() if ns.QBatch then ns.QBatch(changedRest) else changedRest() end end)
		return
	end
	if changedDue then
		-- (a frame at most: then whatever the frame holds)
		if not redrawWaited and frameTaken() then redrawWaited = true; return end
		changedDue, redrawWaited = false, false
		-- (your quests changed since its pass ended and the next is due: that one redraws, as above)
		if changedGen ~= anyEvents and due and not skippedLast then skippedLast = true; return end
		if ns.TrackerPrep then
			stage, stageGen = "box", anyEvents
			timed(ns.TrackerPrep)
		else
			timed(ns.GuideChanged)
		end
		return
	end
	-- (a count moved: the words again and the redraw, once out of a fight and with no pass on its way, whose own redraw
	-- has them)
	if retitleDue and (due or pass) then retitleDue = nil end   -- (a pass came: its redraw has them)
	if retitleDue and now >= retitleDue and not busy() then
		retitleDue = false
		ns.GuideRetitle()
		changedDue, changedGen = true, anyEvents
		return
	end
	if busy() then
		-- (a pass once it's over only when something came in meanwhile: an event (due), not every fight)
		if due then held = true end
		settled = not ns.InCombat() and ns.Settling and ns.Settling() or settled
		return
	end
	-- (not in a fight or on a flight: the steps on show wait till then. Nor in a frame another big job claimed or already
	-- took a whole share of, ns.FrameClaimed, ns.FrameUsed: the next one, PASS_WAITS frames in a row at most)
	if pass then
		if passWaits < PASS_WAITS and frameTaken() then
			passWaits = passWaits + 1
		else
			passWaits = 0
			ns.GuidePassStep()
		end
	end
	if held then   -- (landed, or out of combat: a second on, as after any event, so the loot's bags and coin that follow
		-- a kill are in the same pass and not a second one: 2026-12-05, the owner's profiler while questing in a camp)
		-- (after a fight's settled, ns.Settling, the loot's in already: a moment on, 2026-12-11)
		held = nil
		if ns.db then due = now + (settled and 0.25 or 1) end
		settled = false
	end
	if due and now >= due then
		due = nil
		ns.GuideRefreshLater()
		return
	end
	if now < moveAt or not ns.db then return end
	moveAt = now + MOVE_CHECK
	if not (ns.PlayerWorld and ns.GuideOn and ns.GuideOn()) then return end
	-- the step's group of mobs worked out (nothing left to kill there for a minute): the next group (Paths.lua)
	local cur = ns.SpawnWatch and ns.GuidePlan().steps[1]   -- (the plan as it is, no pass of its own: 2026-12-18, a
	-- whole pass 2 s after login, 173 ms, the first one still on its way)
	local w = cur and cur.where
	if w and w.group and w.ids then
		local area, px, py = myArea()
		if area == w.area and ns.SpawnWatch(w, w.ids, px, py, now) then
			ns.GuideRefreshLater()
			return
		end
	end
	local c, n, w = ns.PlayerWorld()
	if not c then return end
	if lastPos and (c ~= lastPos[1] or (n - lastPos[2]) ^ 2 + (w - lastPos[3]) ^ 2 > MOVE_YARDS ^ 2) then
		lastPos = { c, n, w }
		-- (a pass on its way: finished, then one from where you are by then, not thrown away and begun again. Each
		-- MOVE_YARDS on the move began one afresh, and with the pass's share smaller it rarely got done: the speed
		-- check's level 60 running around +23% work, 2026-12-12)
		ns.GuideRefreshLater()
	elseif not lastPos then
		lastPos = { c, n, w }
	end
end
f:SetScript("OnUpdate", function()
	local ok, err = pcall(ns.GuideTick)
	if not ok then guideError(err) end
end)
