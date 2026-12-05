-- Travel (release plan 8c, 2026-11-17): the steps a guide puts between quests to get you there. All of them are advice
-- and a place for the arrow; nothing is taken or clicked for you.
--   boat / zeppelin   the next step is on another continent: the dock that goes there
--   get a flight path a flight master of your side close by that you haven't talked to
--   fly               the next step is far and a flight path you know is near it
--   hearth            your hearthstone is ready and home is near the next step (the item button is your hearthstone)
--   home              you're about to quest here a while: make this inn your home
-- What you know is what the game showed Goldfang: the flight map each time you open it, your inn when you set it.
local _, ns = ...

local HEARTHSTONE = 6948
local FAR = 1500            -- yards: a step this far away is worth flying or hearthing to
local FP_NEAR, INN_NEAR = 450, 300   -- yards: a flight master or innkeeper this close is "here"
local HOME_SAME = 4   -- map percent: your home within this of an inn is that inn
local RUN, FLY = 7, 30      -- yards a second on foot, on a flight
local HEARTH_SECS = 30      -- the hearthstone's cast and the load
local SWITCH_SECS = 60      -- seconds: how much quicker another way must be before a step's travel choice changes
-- the inn as a way to travel (2026-12-04, the owner: "if I'm questing in an area and the handins are at the inn there
-- lets set the hearth and use the stone when it would reasonably save me time and I have no expected use for it within
-- the next hour"): home where HUB_MIN or more of the area's next hand-ins are within HUB_NEAR of an inn; the hearth
-- when it saves HEARTH_SAVES or more and the route has no better use for it before the stone is back
-- Played to 60 (2026-12-04, the play-through's homes and hearths counted, GF_TRAVEL_TUNE): the hand-in town for home
-- cost 0.9 h (Orc) and 0.2 h (Human), binding half as often; a 2-minute least saving and the hour's look-ahead 0.2 h
-- each. So home stays where 12+ of the route's steps are left in the area and the hearth whenever it's quicker (the
-- defaults below); the others stay for comparing (TravelTune hub = true, saves = n, ahead = true)
local HUB_NEAR, HUB_MIN, HEARTH_SAVES, UPCOMING_STEPS = 250, 2, 0, 40
local chosen                -- the travel choice last shown: { key = the step's place, kind = "hearth", "fly" or "walk" }

-- the docks (public facts: the zone and where on its map), both ways; side H, A or B (anyone)
local TRANSPORT = {
	{ side = "H", what = "the zeppelin to Undercity", from = { 14, 50.8, 13.6 }, to = { 85, 60.7, 58.8 } },
	{ side = "H", what = "the zeppelin to Orgrimmar", from = { 85, 60.7, 58.8 }, to = { 14, 50.8, 13.6 } },
	{ side = "H", what = "the zeppelin to Grom'gol", from = { 14, 50.6, 12.6 }, to = { 33, 31.6, 29.1 } },
	{ side = "H", what = "the zeppelin to Orgrimmar", from = { 33, 31.6, 29.1 }, to = { 14, 50.6, 12.6 } },
	{ side = "H", what = "the zeppelin to Grom'gol", from = { 85, 61.9, 59.0 }, to = { 33, 31.4, 29.5 } },
	{ side = "H", what = "the zeppelin to Undercity", from = { 33, 31.4, 29.5 }, to = { 85, 61.9, 59.0 } },
	{ side = "B", what = "the boat to Booty Bay", from = { 17, 63.7, 38.6 }, to = { 33, 25.9, 73.1 } },
	{ side = "B", what = "the boat to Ratchet", from = { 33, 25.9, 73.1 }, to = { 17, 63.7, 38.6 } },
	{ side = "A", what = "the boat to Theramore", from = { 11, 4.6, 57.1 }, to = { 15, 71.6, 56.4 } },
	{ side = "A", what = "the boat to Menethil Harbor", from = { 15, 71.6, 56.4 }, to = { 11, 4.6, 57.1 } },
	{ side = "A", what = "the boat to Auberdine", from = { 11, 5.0, 63.4 }, to = { 148, 32.4, 43.8 } },
	{ side = "A", what = "the boat to Menethil Harbor", from = { 148, 32.4, 43.8 }, to = { 11, 5.0, 63.4 } },
}

local function side() return (UnitFactionGroup and UnitFactionGroup("player") == "Alliance") and "A" or "H" end
local function pt(t) return { area = t[1], x = t[2], y = t[3] } end
local function me() return ns.PlayerName and ns.PlayerName() or "?" end

local function store()
	ns.db.travel = ns.db.travel or {}
	local t = ns.db.travel[me()] or { fp = {}, nodes = {} }
	ns.db.travel[me()] = t
	return t
end

local between = ns.YardsBetween   -- (Common.lua)

-- your home (the inn you're bound to, as the game showed it), and whether your hearthstone is in your bags and ready
-- (Guide.lua's hearthFirst: the far stop first, then home)
-- seconds left on your hearthstone's cooldown (0: ready). The game's own answer: Forever's client has
-- C_Container.GetItemCooldown and C_Item.GetItemCooldown, not the old GetItemCooldown (2026-11-28 in game, the owner:
-- "Hearth to Gallows' End Tavern" with the stone at 37 minutes; Goldfang found no function and took it as ready). Else
-- when you last hearthed, as Goldfang saw it (the cast: UNIT_SPELLCAST_SUCCEEDED, below), an hour on
local HEARTH_SPELL, HEARTH_CD, GCD = 8690, 3600, 1.5
local function hearthLeft()
	local fn = (C_Container and C_Container.GetItemCooldown) or (C_Item and C_Item.GetItemCooldown) or GetItemCooldown
	if fn then
		local ok, start, dur = pcall(fn, HEARTHSTONE)
		if ok and type(start) == "number" and type(dur) == "number" then
			if dur <= GCD or start <= 0 then return 0 end   -- (ready, or only the global cooldown)
			return math.max(0, start + dur - (GetTime and GetTime() or start))
		end
	end
	local at = store().hearthAt
	return at and math.max(0, at + HEARTH_CD - (time and time() or 0)) or 0
end
ns.HearthLeft = hearthLeft

function ns.HearthHome()
	local home = store().home
	if not (home and home.area) then return nil, false end
	local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(HEARTHSTONE) or 0) > 0
	return home, have and hearthLeft() == 0
end
ns.HEARTH_FAR = FAR   -- (a step this far from you is what the hearth is offered for: TravelSteps below)

-- the flight masters of your side ({id, name, area, x, y}), from the services table
local function flightMasters()
	local out, s = {}, side()
	for _, n in ipairs(ns.ServiceList and ns.ServiceList("flight") or {}) do
		if not n.f or n.f:find(s, 1, true) then
			for area, pts in pairs(n.spawns) do
				if #pts >= 2 then out[#out + 1] = { id = n.id, name = n.name, area = area, x = pts[1], y = pts[2] } end
			end
		end
	end
	return out
end

-- the game's own word on a flight master's flight point: true (you know it), false (undiscovered), nil (it won't say).
-- 2026-11-22 in game: a warrior who learned Freewind Post before Goldfang watched the flight map was told to get it.
-- C_TaxiMap.GetTaxiNodesForMap lists a map's flight points with isUndiscovered, no flight map open needed; the one
-- within NODE_NEAR (map percent) of the flight master is his. Read at most once every NODE_TTL seconds per map.
local NODE_NEAR, NODE_TTL = 3, 30
local nodeCache = {}
local function gameKnows(fm)
	local get = C_TaxiMap and C_TaxiMap.GetTaxiNodesForMap
	local mapID = ns.qdb and ns.qdb.maps and ns.qdb.maps[fm.area]
	if not (get and mapID) then return nil end
	local now = GetTime and GetTime() or 0
	local c = nodeCache[mapID]
	if not c or now - c.at > NODE_TTL then
		local ok, nodes = pcall(get, mapID)
		c = { at = now, nodes = ok and type(nodes) == "table" and nodes or {} }
		nodeCache[mapID] = c
	end
	local best, bd
	for _, n in ipairs(c.nodes) do
		local p = n.position
		local x, y = p and (p.x or (p.GetXY and select(1, p:GetXY()))), p and (p.y or (p.GetXY and select(2, p:GetXY())))
		if x and y then
			local d = math.sqrt((x * 100 - fm.x) ^ 2 + (y * 100 - fm.y) ^ 2)
			if d <= NODE_NEAR and (not bd or d < bd) then best, bd = n, d end
		end
	end
	-- only when the game says (2026-11-23 review: a client without the field would read every flight path as known)
	-- (and the flight point's name, as your flight map lists it: KnowsFlight goes by that one, not the zone)
	if not best or type(best.isUndiscovered) ~= "boolean" then return nil, best and best.name end
	return not best.isUndiscovered, best.name
end

-- do you know this flight master's flight path? (the game says so, you opened the map there, or the map listed one in
-- its zone)
-- strict: only what you've shown (a flight master you talked to, a flight map you opened listing it), never the game's
-- isUndiscovered alone (2026-11-24 in game, the owner: "guide is suggesting me to fly to the barrens but I have not
-- unlocked it on this character": Forever's flag read discovered for the Crossroads; a flight you can't take is worse
-- than a flight path not asked for)
-- you know this flight master's flight path (talking to one teaches you it)
function ns.LearnFlight(id)
	if id then store().fp[id] = true end
end

function ns.KnowsFlight(fm, strict)
	local t = store()
	if t.fp[fm.id] then return true end
	local game, node = gameKnows(fm)
	if game == false then return false end
	if game ~= nil and not strict then return game end
	-- this flight point on your flight map, by its own name ("Ratchet, The Barrens"): 2026-12-01 in game, the owner at
	-- Bragok in Ratchet: "why am i not told to grab this flightpath?": the zone's other flight point (the Crossroads)
	-- on your map counted for all three in the Barrens, with Forever's flag calling Ratchet discovered
	if type(node) == "string" and node ~= "" then return t.nodes[node] == true end
	local zone = ns.ZoneName and ns.ZoneName(fm.area)
	if not zone then return false end
	-- (the flight map's names are in the client's language: the zone's name as the game says it too, its map's name;
	-- 2026-11-30, a German flight map's "Das Wegekreuz, Brachland" never has "The Barrens")
	local mapID = ns.qdb and ns.qdb.maps and ns.qdb.maps[fm.area]
	local info = not ns.EnglishClient() and mapID and C_Map and C_Map.GetMapInfo and C_Map.GetMapInfo(mapID)
	local gameZone = info and type(info.name) == "string" and info.name ~= "" and info.name or nil
	local known, here = 0, 0
	for name in pairs(t.nodes) do
		if name:find(zone, 1, true) or (gameZone and name:find(gameZone, 1, true)) then known = known + 1 end
	end
	for _, o in ipairs(flightMasters()) do if o.area == fm.area then here = here + 1 end end
	-- (no flight point's name from the game: every one in the zone on your flight map. 2026-11-27 in game, the owner
	-- at Nyse, Freewind Post: "why is this saying to get the flightpath again": learned before Goldfang watched; your
	-- flight map lists it by name, above)
	return here > 0 and known >= here
end

local function nearestFM(p, known, strict)
	local best, by
	for _, fm in ipairs(flightMasters()) do
		if (known == nil or ns.KnowsFlight(fm, strict) == known) then
			local y = p and between(fm, p) or (ns.ArrowBearing and ns.ArrowBearing(fm))
			if y and (not by or y < by) then best, by = fm, y end
		end
	end
	return best, by
end

-- the quickest way from a to b on one continent with the flight paths you know: seconds, and the flight (from, to) or
-- nil when walking is quicker (2026-11-25, the play-through against the reference, hours to 25: the fly step took the
-- flight master nearest you and the one nearest the step, each within half the way, so an Orc in Splintertree walked
-- 13,700 yd to Freewind Post, Camp Taurajo's being a little over half; and any known pair is looked at, not only the
-- nearest two)
-- the walks on foot from p to each of points (Walk.lua, round mountains, up lifts), else the straight line; a point there's
-- no way to on foot counts UNWALKED times its straight line. 2026-12-01 in game, the owner in the Barrens, sent 2,218 yards
-- in a straight line to Thunder Bluff's trainer over the hills and up the mesa: "does it expect me to walk all the way
-- there? or go to crossroads and fly?": flying looked slower than that straight line
local UNWALKED = 2
local walkCache, walkN = {}, 0
local lastTo, lastN = {}, 0   -- (the places -> the walks there last worked out, from wherever)
local WALK_AGAIN, WALK_FOR = 100, 30
-- (both had one more each time you'd gone 100 yards or the places changed, kept for the session: 2026-12-04, the owner:
-- "trim and optimize". Past WALK_KEEP, the walks older than WALK_FOR go, and lastTo starts again)
local WALK_KEEP = 128
local LAST_NEAR = 400   -- yards: last walks from within this of you stand in while yours are worked out
local function walksFrom(p, points)
	local out = {}
	for k, q in ipairs(points) do out[k] = between(p, q) end
	local pc, px, py
	if ns.WorldPos then pc, px, py = ns.WorldPos(p) end
	if not (pc and ns.WalkFrom) then return out end
	local targets, idx, parts = {}, {}, { pc }
	for k, q in ipairs(points) do
		local qc, qx, qy = ns.WorldPos(q)
		if qc == pc and out[k] then
			targets[#targets + 1] = { qx, qy }; idx[#targets] = k
			parts[#parts + 1] = math.floor(qx / 25) .. "," .. math.floor(qy / 25)
		else
			parts[#parts + 1] = "-"
		end
	end
	-- (the same walks while you're within WALK_AGAIN yards, to the same places, for WALK_FOR seconds: the guide asks
	-- often; 25 yards and 15 seconds before, 2026-12-02: a search each time, the stutter)
	local to = table.concat(parts, ":")
	local key = math.floor(px / WALK_AGAIN) .. ":" .. math.floor(py / WALK_AGAIN) .. ":" .. to
	-- (the last walks there from about here, LAST_NEAR: from the dock, not from you; 2026-12-05, the review: keyed by the
	-- places alone, a zeppelin's dock-to-step walk could stand in for yours to the same step)
	local near = math.floor(px / LAST_NEAR) .. ":" .. math.floor(py / LAST_NEAR) .. ":" .. to
	local now = GetTime and GetTime() or 0
	local c = walkCache[key]
	if c and now - c.at < WALK_FOR then return c.out, true end
	if #targets == 0 then return out, true end
	local far = 0
	for _, v in pairs(out) do if v and v > far then far = v end end
	-- (8,000 yards at most: a walk longer than that is a flight anyway, and a search that far is slow)
	local limit = math.min(8000, math.max(4000, far * 3))
	local function settle(walked)
		local got = {}
		for k, v in pairs(out) do got[k] = v end
		if walked then
			for j, k in pairs(idx) do got[k] = walked[j] or (got[k] * UNWALKED) end
		end
		if not walkCache[key] then
			walkN = walkN + 1
			if walkN > WALK_KEEP then
				for k, v in pairs(walkCache) do if now - v.at >= WALK_FOR then walkCache[k] = nil; walkN = walkN - 1 end end
			end
		end
		walkCache[key] = { at = now, out = got }
		if not lastTo[near] then
			lastN = lastN + 1
			if lastN > WALK_KEEP then lastTo, lastN = {}, 1 end
		end
		lastTo[near] = got
		return got
	end
	if not ns.WalkLater then return settle(ns.WalkFrom(pc, px, py, targets, limit)), true end
	-- (a frame at a time, Walk.lua: the last walks to the same places meanwhile, or the straight lines)
	ns.WalkLater("trv:" .. key, function() return ns.WalkFrom(pc, px, py, targets, limit) end, function(walked)
		settle(walked)   -- (the guide's next look has it: not worked out again for it, that's the dear part)
	end)
	return lastTo[near] or out, false   -- (false: still being worked out; quickest says so)
end

-- the quickest way from a to b on foot and by the flights you know: seconds, the first and last flight master (or
-- nil: on foot), and whether the walks were all worked out (false: some still straight lines, being worked out).
-- straight: straight lines only (2026-12-04, the owner: "these screenshots are about 3 seconds apart, why isn't it a
-- clear decision?": fly or hearth was decided with one side's walks in and the other's not, and flipped when they came)
local function quickest(a, b, known, straight)
	if not between(a, b) then return nil end
	-- (the walks: from a to b and to each flight master, from b to each: both ways the same)
	local pts = { b }
	for _, f in ipairs(known) do pts[#pts + 1] = f end
	local fromA, fromB, okA, okB
	if straight then
		fromA, fromB, okA, okB = {}, {}, true, true
		for k, q in ipairs(pts) do fromA[k] = between(a, q) end
		for k, q in ipairs(known) do fromB[k] = between(b, q) end
	else
		fromA, okA = walksFrom(a, pts)
		fromB, okB = walksFrom(b, known)
	end
	local walk = fromA[1]
	if not walk then return nil end
	local best, bf, bt = walk / RUN, nil, nil
	for i, f in ipairs(known) do
		local fa = fromA[i + 1]
		if fa and fa / RUN < best then
			for j, t in ipairs(known) do
				if t ~= f then
					local tb, ft = fromB[j], between(f, t)
					if tb and ft then
						local s = fa / RUN + ft / FLY + 20 + tb / RUN
						if s < best then best, bf, bt = s, f, t end
					end
				end
			end
		end
	end
	return best, bf, bt, okA and okB
end
-- where you are, as a point between() takes
local function myPoint()
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if not pos then return nil end
	local x, y = pos:GetXY()
	return { map = mapID, x = x * 100, y = y * 100 }
end
local function knownMasters()
	local out = {}
	for _, fm in ipairs(flightMasters()) do if ns.KnowsFlight(fm, true) then out[#out + 1] = fm end end
	return out
end

local function skipped(key)
	ns.travelSkip = ns.travelSkip or {}
	return ns.travelSkip[key]
end
function ns.TravelSkip(key)
	ns.travelSkip = ns.travelSkip or {}
	if key then ns.travelSkip[key] = true end
end

local function special(kind, key, title, where, why, item)
	if skipped(key) then return nil end
	local sub = where and string.format("%s%s %.0f, %.0f", where.who and (where.who .. " · ") or "", ns.ZoneName(where.area) or "",
		where.x, where.y) or ""
	return { st = { k = kind, q = 0 }, key = "travel", special = { title = title, sub = sub, where = where, why = why,
		item = item, skipKey = key } }
end

-- a flight from one flight master to another (nil when it's skipped)
local function flyStep(from, to, why)
	local s = special("fly", "fly" .. to.id, "Fly to " .. (ns.ZoneName(to.area) or to.name),
		{ area = from.area, x = from.x, y = from.y, who = from.name, npc = true, whoId = from.id }, why)
	if s then s.special.to = { area = to.area, x = to.x, y = to.y, who = to.name } end   -- (where it lands)
	return s
end

-- a crossing within one continent you're taking (you stood at its dock): no other travel step until you've landed or
-- RIDE_SECS after you left the dock, or the guide's next step is another (2026-11-26 review: worked out afresh from
-- over the sea, the step pointed back at the tower behind you, then offered a flight or the hearth in mid-air; the
-- guide only holds still on a flight. And a step that moved on mustn't keep its flights held back)
local DOCK_NEAR, AT_DOCK, LANDED, RIDE_SECS = 60, 150, 300, 240
local crossing   -- { tr, at, target }
local function riding(target)
	if not crossing then return nil end
	local t0 = crossing.target
	if not (target and t0 and target.area == t0.area and math.abs(target.x - t0.x) < 0.5 and math.abs(target.y - t0.y) < 0.5) then
		crossing = nil
		return nil
	end
	local now = GetTime and GetTime() or 0
	local fy = ns.ArrowBearing and ns.ArrowBearing(pt(crossing.tr.from))
	local land = ns.ArrowBearing and ns.ArrowBearing(pt(crossing.tr.to))
	if fy and fy <= AT_DOCK then crossing.at = now end           -- (still waiting for it)
	if now - crossing.at > RIDE_SECS or (land and land <= LANDED) then crossing = nil; return nil end
	return crossing.tr, fy and fy <= AT_DOCK
end

-- the travel steps to put before the guide's next step (target: where it is), first one first; {} if none
function ns.TravelSteps(target, here)
	local out = {}
	if not (ns.db and ns.db.settings.guideTravel ~= false) then return out end
	local yards = target and ns.ArrowBearing and ns.ArrowBearing(target)
	-- a flight master close by you haven't talked to (strict: the game's own say isn't trusted, 2026-11-24 in game, the
	-- owner: "make sure if i go to a camp with a flight path that we pick it up as a prio": the Crossroads was never
	-- offered, Forever calling every flight path discovered; once you've talked to one it isn't asked for again)
	local fm, fy = nearestFM(nil, false, true)
	if fm and fy and fy <= FP_NEAR then
		local s = special("getfp", "fp" .. fm.id, "Get the flight path", { area = fm.area, x = fm.x, y = fm.y, who = fm.name, npc = true, whoId = fm.id },
			-- (2026-11-27: one you may have learned before Goldfang watched; any flight map lists the ones you know)
			"talk to " .. fm.name .. ", or open any flight map: Goldfang hasn't seen this flight path on "
				.. (ns.PlayerName and ns.PlayerName() or "this character") .. " yet")
		if s then out[#out + 1] = s end
	end
	if not target then return out end
	local tc = ns.WorldPos and ns.WorldPos(target)
	local pc = ns.PlayerWorld and ns.PlayerWorld()
	if tc and pc and tc ~= pc then   -- another continent: the dock
		-- the way there in all: to the dock, and from where it lands to the step (2026-11-22 in game: a class quest in
		-- Tirisfal got the Ratchet boat to Booty Bay, the nearer dock, not the zeppelin that lands in Tirisfal)
		-- (2026-11-25 a flight to the dock first measured slower, but the play-through then put you over the sea from
		-- wherever you were; with crossings landing at their docks (2026-11-26) it's quicker for every race: below)
		local best, by
		for _, tr in ipairs(TRANSPORT) do
			if tr.side == "B" or tr.side == side() then
				local from, to = pt(tr.from), pt(tr.to)
				local fc = ns.WorldPos(from)
				local toc = ns.WorldPos(to)
				local y = ns.ArrowBearing(from)
				if y then y = y + (between(to, target) or 0) end
				if fc == pc and toc == tc and y and (not by or y < by) then best, by = tr, y end
			end
		end
		if best then
			local from = pt(best.from)
			from.who = best.what
			-- a flight to the dock first when one you know gets you there sooner than walking (2026-11-26: the play-through,
			-- crossings landing at their docks, 1.2-3.9 h quicker to 60 for every race); skipped, the crossing itself
			-- (2026-11-26 review: a skipped flight hid the dock step too)
			local fy = ns.ArrowBearing and ns.ArrowBearing(from)
			local _, f1, f2 = quickest(myPoint(), from, knownMasters())
			local s = f1 and f2 and fy and fy >= FAR and flyStep(f1, f2, "on the way to " .. best.what) or nil
			if not s then
				s = special("boat", "boat" .. best.what, "Take " .. best.what, from, "your next step is on another continent")
				if s then s.special.to = pt(best.to) end
			end
			if s then out[#out + 1] = s end
		end
		return out
	end
	do
		local tr, waiting = riding(target)
		if tr then
			if waiting then   -- (at the dock: the step stays)
				local from = pt(tr.from)
				from.who = tr.what
				local s = special("boat", "boatc" .. tr.what, "Take " .. tr.what, from, "quicker than going overland")
				if s then s.special.to = pt(tr.to); out[#out + 1] = s end
			end
			return out
		end
	end
	if not yards or yards < FAR then return out end
	local known = knownMasters()
	local me = myPoint()
	local secs, mine, theirs, ready = quickest(me, target, known)
	-- hearth: ready, and home is much nearer the step than you are (below: when it's quicker than the flight, or than
	-- the crossing within this continent; from home, a flight on if it's quicker: 2026-11-25, the play-through: a hearth
	-- to Goldshire, then 3,000 yd on foot to Lakeshire)
	local t = store()
	local home = t.home
	local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(HEARTHSTONE) or 0) > 0
	local hy = home and between(home, target)
	local fromHome, _, _, homeReady
	if hy then fromHome, _, _, homeReady = quickest(home, target, known) end
	-- (both sides the same way, walks or straight lines: one worked out and the other not tipped it either way)
	if not ready or (hy and homeReady == false) then
		secs, mine, theirs = quickest(me, target, known, true)
		if hy then fromHome = quickest(home, target, known, true) end
	end
	local hs = hy and (HEARTH_SECS + (fromHome or hy / RUN))
	local hearth = have and hearthLeft() == 0 and hy and hy < yards * 0.4 and hs or nil
	-- (only when it saves a real amount, and nothing in the next hour of the route is a better use of the stone)
	if hearth then
		local T = ns.TravelTune or {}   -- (the play-through's comparisons: GF_TRAVEL_TUNE)
		local saves = math.min(secs or yards / RUN, yards / RUN) - hearth
		if saves < (T.saves or HEARTH_SAVES) or (T.ahead == true and ns.HearthBetterLater(home, known, saves)) then hearth = nil end
	end
	-- a zeppelin or boat with both docks on this continent (the Horde's Undercity and Grom'gol): when it's quicker than
	-- walking or flying, the way to its dock first (a flight if that's quicker), then the crossing (2026-11-26: the
	-- play-through, an Orc, Troll or Tauren 0.8 h quicker to 60: Hillsbrad to Stranglethorn was 53 min on foot)
	do
		-- (against the hearth too: 2026-11-26 review, home at Grom'gol and the hearth ready, it said the zeppelin)
		local direct = math.min(secs or yards / RUN, hearth or math.huge)
		local bestT, bestS
		for _, tr in ipairs(TRANSPORT) do
			if tr.side == "B" or tr.side == side() then
				local from, to = pt(tr.from), pt(tr.to)
				if ns.WorldPos(from) == pc and ns.WorldPos(to) == pc then
					local fromS = quickest(myPoint(), from, known)
					local toS = quickest(to, target, known)
					if fromS and toS then
						local s = fromS + 240 + toS
						if s < direct - 120 and (not bestS or s < bestS) then bestT, bestS = tr, s end
					end
				end
			end
		end
		if bestT then
			local from = pt(bestT.from)
			from.who = bestT.what
			local fy = ns.ArrowBearing and ns.ArrowBearing(from)
			local _, f1, f2 = quickest(myPoint(), from, known)
			local s = f1 and f2 and fy and fy >= FAR and flyStep(f1, f2, "on the way to " .. bestT.what) or nil
			if not s then
				s = special("boat", "boatc" .. bestT.what, "Take " .. bestT.what, from, "quicker than going overland")
				if s then
					s.special.to = pt(bestT.to)
					if fy and fy <= DOCK_NEAR then
						crossing = { tr = bestT, at = GetTime and GetTime() or 0, target = { area = target.area, x = target.x, y = target.y } }
					end
				end
			end
			if s then out[#out + 1] = s; return out end
		end
	end
	-- fly: the flight paths you know that get you there soonest, walk to the first and from the last included
	-- (your flight master needn't be near you: 2026-11-25, the play-through: a Human in the east of Loch Modan walked
	-- 10,400 yd to Westfall, Thelsamar's flight master being 2,200 yd off; quickest, above)
	local walkT = yards / RUN
	local flyT = mine and theirs and (walkT - secs > 60) and secs or nil
	local pick = (hearth and hearth < (secs or walkT)) and "hearth" or flyT and "fly" or "walk"
	-- the choice shown sticks for this step: the other way only once it's SWITCH_SECS quicker, or this one can't be done
	-- (2026-12-04: "Fly to The Barrens" and "Hearth to The Crossroads" three seconds apart at the flight master)
	local tkey = string.format("%s:%d:%d", tostring(target.map or target.area), math.floor(target.x or 0), math.floor(target.y or 0))
	pick = ns.TravelPick(tkey, pick, { hearth = hearth, fly = flyT, walk = walkT })
	if pick == "hearth" then
		local s = special("hearth", "hearth", "Hearth to " .. (home.name or "your inn"), nil,
			string.format("your next step is %s away; home is %s from it", ns.YardsText(yards), ns.YardsText(hy)), HEARTHSTONE)
		if s then out[#out + 1] = s end
		return out
	end
	if pick == "fly" then
		local saves = walkT - secs
		do
			local s = flyStep(mine, theirs,
				string.format("your next step is %s away: flying saves about %d min", ns.YardsText(yards), math.floor(saves / 60 + 0.5)))
			if s then out[#out + 1] = s end
		end
	end
	return out
end

-- the travel choice for a step's place: the one worked out now, unless another was shown for the same place, can still
-- be done, and this one isn't SWITCH_SECS quicker (cost: seconds each way takes, nil where it can't be done)
function ns.TravelPick(key, pick, cost)
	local was = chosen and chosen.key == key and chosen.kind or nil
	if was and was ~= pick and cost[was] and cost[pick] and cost[pick] > cost[was] - SWITCH_SECS then pick = was end
	chosen = { key = key, kind = pick }
	return pick
end

-- the route ahead as places and when you'd reach them (seconds from now): Guide.lua leaves its order in ns.guideOrder
-- before it asks for travel. Walking at RUN between them, a quest's objectives its own minutes (or 5), a talk 10 s
local function upcoming(maxSecs)
	local out, secs, prev = {}, 0, myPoint()
	for _, t in ipairs(ns.guideOrder or {}) do
		if #out >= UPCOMING_STEPS or secs > maxSecs then break end
		if not t.special and t.st and t.st.q and (t.st.k == "a" or t.st.k == "c" or t.st.k == "t") then
			local w = t.where
			if not w and ns.GuideText then local _, _, ww = ns.GuideText(t.st, nil); w = ww end
			if w and w.x then
				local d = prev and between(prev, w)
				local Q = t.st.k == "c" and ns.Quest and ns.Quest(t.st.q)
				secs = secs + (d and d / RUN or 0) + (t.st.k == "c" and ((Q and Q.mins or 5) * 60) or 10)
				out[#out + 1] = { k = t.st.k, w = w, at = secs }
				prev = w
			end
		end
	end
	return out
end
ns.GuideUpcoming = upcoming   -- (tests)

-- the inn where this area's next hand-ins are: the one with the most of them within HUB_NEAR (HUB_MIN at least)
local function hubInn(here)
	if not (here and ns.ServiceList) then return nil end
	local hands = {}
	for _, u in ipairs(upcoming(HEARTH_CD)) do
		if u.w.area ~= here then break end   -- (this area's stretch of the route)
		if u.k == "t" then hands[#hands + 1] = u.w end
	end
	if #hands < HUB_MIN then return nil end
	local best, bn
	for _, inn in ipairs(ns.ServiceList("inn")) do
		local pts = inn.spawns and inn.spawns[here]
		if pts and pts[1] then
			local p = { area = here, x = pts[1], y = pts[2], who = inn.name, npc = true, whoId = inn.id }
			local n = 0
			for _, h in ipairs(hands) do
				local y = between(p, h)
				if y and y <= HUB_NEAR then n = n + 1 end
			end
			if n >= HUB_MIN and (not bn or n > bn) then best, bn = p, n end
		end
	end
	return best, bn
end
ns.GuideHubInn = hubInn   -- (tests)

-- a better use for the hearth within the hour (its cooldown): a later step by home, come to from farther away, that it
-- would save more than SAVES_NOW plus HEARTH_SAVES on (the step after the next one on: the next is the one it's for now)
function ns.HearthBetterLater(home, known, savesNow)
	local ups = upcoming(HEARTH_CD)
	for i = 2, #ups do
		local w, p = ups[i].w, ups[i - 1].w
		local hy = between(home, w)
		if hy and hy <= HUB_NEAR then
			local alt = quickest(p, w, known, true) or ((between(p, w) or 0) / RUN)
			if alt - (HEARTH_SECS + hy / RUN) > savesNow + HEARTH_SAVES then return true end
		end
	end
	return false
end

-- the rule before 2026-12-04: an inn by you with 12 or more of the route's steps left in this area (the play-through's
-- comparison, GF_TRAVEL_TUNE hub=0)
local function homeByStepsLeft(stepsLeftHere, here)
	if stepsLeftHere < 12 then return nil end
	local home = store().home
	if home and home.area == here then return nil end
	-- (not "never another inn on your home's map": played to 60 that bound half as often and was 0.4 h slower for an
	-- Orc, the hearths those binds gave being used; 2026-12-04. The walk back to an inn is what the step hold stops)
	local bound = GetBindLocation and GetBindLocation()
	if bound and GetSubZoneText and bound == GetSubZoneText() then return nil end
	local inn, y
	if ns.NearestService then inn, y = ns.NearestService("inn") end
	local imap = inn and ns.qdb and ns.qdb.maps and ns.qdb.maps[inn.area]
	if home and inn and home.map and home.map == imap and home.x and ((home.x - inn.x) ^ 2 + (home.y - inn.y) ^ 2) <= HOME_SAME ^ 2 then
		return nil
	end
	if not (inn and y and y <= INN_NEAR and inn.area == here) then return nil end
	return special("home", "home" .. here, "Make this inn your home", inn,
		string.format("%d steps left here: hearth back after a trip", stepsLeftHere))
end

-- make this inn your home: the area's next hand-ins are here (hubInn), and you're here (never a walk back to it)
function ns.HomeStep(stepsLeftHere, here)
	if not (ns.db and ns.db.settings.guideTravel ~= false) or not here then return nil end
	if (ns.TravelTune or {}).hub ~= true then return homeByStepsLeft(stepsLeftHere, here) end
	local inn, n = hubInn(here)
	if not inn then return nil end
	local y = ns.ArrowBearing and ns.ArrowBearing(inn)
	if not (y and y <= INN_NEAR) then return nil end
	local home = store().home
	local imap = ns.qdb and ns.qdb.maps and ns.qdb.maps[inn.area]
	if home and home.map and home.map == imap and home.x and ((home.x - inn.x) ^ 2 + (home.y - inn.y) ^ 2) <= HOME_SAME ^ 2 then
		return nil
	end
	-- (your home's name from the game: the inn you're at is in the town you're bound to)
	local bound = GetBindLocation and GetBindLocation()
	if bound and GetSubZoneText and bound == GetSubZoneText() then return nil end
	return special("home", "home" .. here, "Make this inn your home", inn,
		string.format("%d of your next hand-ins are here: your hearth brings you back to them", n))
end

-- what the game shows Goldfang: the flight map (known flight paths), your inn (where you set it)
local f = CreateFrame("Frame")
for _, e in ipairs({ "TAXIMAP_OPENED", "GOSSIP_SHOW", "HEARTHSTONE_BOUND" }) do pcall(f.RegisterEvent, f, e) end
pcall(f.RegisterUnitEvent or f.RegisterEvent, f, "UNIT_SPELLCAST_SUCCEEDED", "player")
f:SetScript("OnEvent", function(_, event, unit, _, spellID)
	if not ns.db then return end
	local t = store()
	if event == "UNIT_SPELLCAST_SUCCEEDED" then   -- (your hearth: when, for hearthLeft above)
		if unit == "player" and spellID == HEARTH_SPELL then
			t.hearthAt = time and time() or nil
			if ns.GuideInvalidate then ns.GuideInvalidate(); ns.GuideChanged() end
		end
		return
	end
	-- talking to a flight master teaches you his flight path: on Forever he says his piece first ("I need a ride."), and
	-- the flight map only opens if you ask (2026-11-25 in game, the owner, at Devrak in the Crossroads: "I picked up the
	-- flight path, but the addon still says I need to pick it up")
	if event == "GOSSIP_SHOW" then
		local guid = UnitGUID and UnitGUID("npc")
		local id = guid and tonumber(guid:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
		local fm = false
		for _, o in ipairs(id and flightMasters() or {}) do if o.id == id then fm = true; break end end
		if not fm or t.fp[id] then return end
		nodeCache = {}
		ns.LearnFlight(id)
	elseif event == "TAXIMAP_OPENED" then
		nodeCache = {}   -- (talking to one teaches you it: ask the game again)
		local guid = UnitGUID and UnitGUID("npc")
		local id = guid and tonumber(guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
		ns.LearnFlight(id)
		for i = 1, (NumTaxiNodes and NumTaxiNodes() or 0) do
			local kind = TaxiNodeGetType and TaxiNodeGetType(i)
			local name = TaxiNodeName and TaxiNodeName(i)
			if name and (kind == "REACHABLE" or kind == "CURRENT") then t.nodes[name] = true end
		end
	else
		local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
		local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
		if pos then
			local x, y = pos:GetXY()
			t.home = { map = mapID, x = x * 100, y = y * 100, name = GetBindLocation and GetBindLocation() or nil }
			-- the area too (for "home is here"): the guide's own map lookup
			for a, m in pairs(ns.qdb and ns.qdb.maps or {}) do if m == mapID then t.home.area = t.home.area or a end end
		end
	end
	if ns.GuideInvalidate then ns.GuideInvalidate(); ns.GuideChanged() end
end)
