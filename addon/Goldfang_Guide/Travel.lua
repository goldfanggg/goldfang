-- Travel (release plan 8c, 2026-11-17): the steps a guide puts between quests to get you there. All of them are advice
-- and a place for the arrow; nothing is taken or clicked for you.
--   boat / zeppelin   the next step is on another continent: the dock that goes there (or one on this continent that
--                     gets you there sooner)
--   get a flight path a flight master of your side close by that you haven't talked to
--   fly               flying gets you to the next step a minute or more sooner than walking (the travel clock, below)
--   hearth            your hearthstone is ready and gets you there a minute or more sooner (the item button is your
--                     hearthstone)
--   home              the route will come back here from afar and the hearth will save time then: make this inn home
-- What you know is what the game showed Goldfang: the flight map each time you open it, your inn when you set it.
local _, ns = ...

local HEARTHSTONE = 6948
-- the travel clock (2026-12-05, the owner, after a day of travel complaints: "I think we should be calculating the travel
-- time, and going off that"; at Camp Taurajo's flight master, sent to walk round the mesa and up the lift to Thunder
-- Bluff's trainer: "is walking to this trainer from camp taurajo genuinely faster than flying"): every way to the next
-- step timed, and the quickest taken
--   walk     on the ground (Walk.lua: round mountains, up lifts), at your pace (riding once you can: canRide)
--   fly      to a flight master you know, the flight (as you've flown it, Learn.lua; else its straight line at FLY and
--            FLY_OVER for the takeoff and landing), on from where it lands; taken when it saves FLY_SAVES
--   hearth   the cast and the load, on from your inn (a flight on from there too); when it saves HEARTH_SAVES
--   boat     a zeppelin or boat with both docks on this continent: to its dock, the crossing, on from where it lands
-- No yards decide it: a step under TRIVIAL is walked, and a way is only worked out on the ground when its best case
-- (straight lines) could beat the walk's worst (MAX_RATIO times the straight line), so nothing is searched for a step
-- no flight, hearth or boat could help with (a new character's login). The rules stay on top: no travel while you
-- escort someone, flight paths you've shown you know, the inn's (homeForUse)
local TRIVIAL = 300         -- yards: a step this close is walked
local MAX_RATIO = 4         -- the most a walk is over its straight line (wowgold.walkratio's MAX_FACTOR)
local FLY_SAVES, FLY_OVER = 60, 20   -- seconds: a flight saves this much over walking to be taken; a takeoff and landing
local MOUNT_LEVEL, MOUNT_SPEED = 40, 1.6   -- (wowgold.routetime's: riding from 40 on Forever, bought, 60% faster)
local FAR = 1500            -- yards: a long trip, GuideOrder's (ns.HEARTH_FAR: a hand-in by you before one)
local FP_NEAR, INN_NEAR = 450, 300   -- yards: a flight master or innkeeper this close is "here"
local HOME_SAME = 4   -- map percent: your home within this of an inn is that inn
local RUN, FLY = 7, 23      -- yards a second on foot, on a flight
local HEARTH_SECS = 30      -- the hearthstone's cast and the load
local SWITCH_SECS = 60      -- seconds: how much quicker another way must be before a step's travel choice changes
local BOAT_SECS = 240       -- a zeppelin or boat: the wait and the crossing
local LAND_NEAR = 600       -- yards: a route step this close to where a crossing lands is on its way (the inn's BIND_NEAR)
-- the inn as a way to travel (2026-12-04, the owner: "if I'm questing in an area and the handins are at the inn there
-- lets set the hearth and use the stone when it would reasonably save me time and I have no expected use for it within
-- the next hour"): the hearth when it saves HEARTH_SAVES or more (TravelTune saves = n) and, with TravelTune ahead =
-- true, the route has no better use for it before the stone is back (HearthBetterLater, HUB_NEAR of home). Played to
-- 60 on 2026-12-04 those two were 0.2 h slower each; 2026-12-05 (homes saved under their zone's own area) neither
-- changed a thing for five races: every hearth taken saved over a minute. Home: homeForUse, below. HEARTH_SAVES 60 since
-- the travel clock (2026-12-05): the hearth is weighed for any step, not only one 1,500 yd off, so a minute, as a
-- flight's (FLY_SAVES) and a switch's (SWITCH_SECS)
local HUB_NEAR, HEARTH_SAVES, UPCOMING_STEPS = 250, 60, 40
local chosen                -- the travel choice last shown: { key = the step's place, kind = "hearth", "fly" or "walk" }
local leaving, leavingN, LEAVE_FOR = {}, 0, 600   -- places a flight or the hearth was shown for -> when (ns.TravelLeaves)
local function placeKey(w)   -- (a step's place, to the map percent: what a travel choice is remembered by)
	return string.format("%s:%d:%d", tostring(w.map or w.area), math.floor(w.x or 0), math.floor(w.y or 0))
end

-- the docks (public facts: the zone and where on its map), both ways; side H, A or B (anyone). Held to the game's own
-- list of where each boat stops (tools/map_world.py --boats, tests/test_mapworld.py). 2026-12-24, the play review: the two
-- at Menethil Harbor were the wrong way round, and Forever's own were missing: Stormwind's harbor, Southshore, the
-- Riverglades and Zephras Isle; Teldrassil's and Feathermoon's too, with no way on foot
local TRANSPORT = {
	{ side = "H", what = "the zeppelin to Undercity", from = { 14, 50.8, 13.6 }, to = { 85, 60.7, 58.8 } },
	{ side = "H", what = "the zeppelin to Orgrimmar", from = { 85, 60.7, 58.8 }, to = { 14, 50.8, 13.6 } },
	{ side = "H", what = "the zeppelin to Grom'gol", from = { 14, 50.6, 12.6 }, to = { 33, 31.6, 29.1 } },
	{ side = "H", what = "the zeppelin to Orgrimmar", from = { 33, 31.6, 29.1 }, to = { 14, 50.6, 12.6 } },
	{ side = "H", what = "the zeppelin to Grom'gol", from = { 85, 61.9, 59.0 }, to = { 33, 31.4, 29.5 } },
	{ side = "H", what = "the zeppelin to Undercity", from = { 33, 31.4, 29.5 }, to = { 85, 61.9, 59.0 } },
	{ side = "B", what = "the boat to Booty Bay", from = { 17, 63.7, 38.6 }, to = { 33, 25.9, 73.1 } },
	{ side = "B", what = "the boat to Ratchet", from = { 33, 25.9, 73.1 }, to = { 17, 63.7, 38.6 } },
	{ side = "A", what = "the boat to Theramore", from = { 11, 5.0, 63.4 }, to = { 15, 71.6, 56.4 } },
	{ side = "A", what = "the boat to Menethil Harbor", from = { 15, 71.6, 56.4 }, to = { 11, 5.0, 63.4 } },
	{ side = "A", what = "the boat to Auberdine", from = { 11, 4.6, 57.1 }, to = { 148, 32.4, 43.8 } },
	{ side = "A", what = "the boat to Menethil Harbor", from = { 148, 32.4, 43.8 }, to = { 11, 4.6, 57.1 } },
	{ side = "A", what = "the boat to Southshore", from = { 11, 4.6, 57.1 }, to = { 267, 50.7, 70.4 } },
	{ side = "A", what = "the boat to Auberdine", from = { 267, 50.7, 70.4 }, to = { 148, 32.4, 43.8 } },
	{ side = "A", what = "the boat to Auberdine", from = { 1519, 21.8, 56.9 }, to = { 148, 30.5, 40.9 } },
	{ side = "A", what = "the boat to Stormwind", from = { 148, 30.5, 40.9 }, to = { 1519, 21.8, 56.9 } },
	{ side = "A", what = "the boat to Auberdine", from = { 141, 54.9, 96.8 }, to = { 148, 33.2, 40.1 } },
	{ side = "A", what = "the boat to Teldrassil", from = { 148, 33.2, 40.1 }, to = { 141, 54.9, 96.8 } },
	{ side = "A", what = "the ferry to the Feralas shore", from = { 357, 31.0, 39.8 }, to = { 357, 43.3, 42.8 } },
	{ side = "A", what = "the ferry to Feathermoon Stronghold", from = { 357, 43.3, 42.8 }, to = { 357, 31.0, 39.8 } },
	{ side = "B", what = "the boat to the Riverglades", from = { 440, 68.6, 23.0 }, to = { 16591, 80.6, 54.6 } },
	{ side = "B", what = "the boat to Tanaris", from = { 16591, 80.6, 54.6 }, to = { 440, 68.6, 23.0 } },
	{ side = "A", what = "the skyship to Zephras Isle", from = { 36, 12.8, 51.2 }, to = { 16593, 65.8, 83.8 } },
	{ side = "A", what = "the skyship to Dalaran", from = { 16593, 65.8, 83.8 }, to = { 36, 12.8, 51.2 } },
	{ side = "H", what = "the airship to Zephras Isle", from = { 215, 34.3, 26.1 }, to = { 16593, 57.8, 81.0 } },
	{ side = "H", what = "the airship to Mulgore", from = { 16593, 57.8, 81.0 }, to = { 215, 34.3, 26.1 } },
}

local function side() return ns.Side() or "H" end   -- (the Horde's when the game won't say)
local NONE = {}   -- (an empty list, never written to)
local function pt(t) return { area = t[1], x = t[2], y = t[3] } end
-- a crossing's two docks as places and their continents, worked out once (the clock looks at the crossings on your
-- continent for every step): { from, to, fc, tc }, nil until the game can place them. Not to be changed by its callers
local docksAt = {}
local function dockOf(tr)
	local d = docksAt[tr]
	if d then return d end
	local from, to = pt(tr.from), pt(tr.to)
	local fc, tc = ns.WorldPos and ns.WorldPos(from), ns.WorldPos and ns.WorldPos(to)
	if not (fc and tc) then return nil end
	d = { from = from, to = to, fc = fc, tc = tc }
	docksAt[tr] = d
	return d
end
local function me() return ns.PlayerName and ns.PlayerName() or "?" end

local function store()
	ns.db.travel = ns.db.travel or {}
	local t = ns.db.travel[me()] or { fp = {}, nodes = {} }
	ns.db.travel[me()] = t
	return t
end

local between = ns.YardsBetween   -- (Common.lua)

local canRide = ns.CanRide   -- (Common.lua since 2026-12-23: the Gold page asks too)
ns.TravelCanRide = canRide   -- (tests)

-- yards a second you go on foot: running, riding once you can (the play-through's and the route builder's pace)
local function pace()
	return canRide() and RUN * MOUNT_SPEED or RUN
end
ns.TravelPace = pace   -- (tests)

-- your home (the inn you're bound to, as the game showed it), and whether your hearthstone is in your bags and ready
-- (Guide.lua's hearthFirst: the far stop first, then home)
-- seconds left on your hearthstone's cooldown (0: ready). The game's own answer: Forever's client has
-- C_Container.GetItemCooldown and C_Item.GetItemCooldown, not the old GetItemCooldown (2026-11-28 in game, the owner:
-- "Hearth to Gallows' End Tavern" with the stone at 37 minutes; Goldfang found no function and took it as ready). Else
-- when you last hearthed, as Goldfang saw it (the cast: UNIT_SPELLCAST_SUCCEEDED, below), an hour on
local HEARTH_SPELL, HEARTH_CD, GCD = 8690, 3600, 1.5
local function hearthLeft()
	local fn = (C_Container and C_Container.GetItemCooldown) or (C_Item and C_Item.GetItemCooldown)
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

-- your home's area, the guide's own for its map (ns.AreaOfMap, as "here" is): 2026-12-05 in game, the owner, bound at
-- Camp Taurajo, was told to bind at the Crossroads: the home was kept with the first area of several on the Barrens
-- map (1717, not 17), so "your home is in this zone" never held. Put right on every read, for homes kept that way
local function homeOf()
	local home = store().home
	if home and home.map and ns.AreaOfMap then
		local a = ns.AreaOfMap(home.map)
		if a then home.area = a end
	end
	return home
end
ns.HomeOf = homeOf   -- (tests)

function ns.HearthHome()
	local home = homeOf()
	if not (home and home.area) then return nil, false end
	local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(HEARTHSTONE) or 0) > 0
	return home, have and hearthLeft() == 0
end
ns.HEARTH_FAR = FAR   -- (a long trip, as GuideOrder's hand-ins before one take it)

-- the flight masters of your side ({id, name, area, x, y}), from the services table (worked out once: the list is the
-- same all session, and the guide asks on every pass; not to be changed by its callers)
local fmList, fmFrom, fmSide
local function flightMasters()
	local list, s = ns.ServiceList and ns.ServiceList("flight") or {}, side()
	if fmList and fmFrom == list and fmSide == s then return fmList end
	local out = {}
	for _, n in ipairs(list) do
		if not n.f or n.f:find(s, 1, true) then
			for area, pts in pairs(n.spawns) do
				if #pts >= 2 then out[#out + 1] = { id = n.id, name = n.name, area = area, x = pts[1], y = pts[2] } end
			end
		end
	end
	fmList, fmFrom, fmSide = out, list, s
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

-- you've quested by this flight master and Goldfang hasn't seen a flight map of yours yet: you most likely have his
-- flight path (2026-12-10, the owner's screenshot: a first login at level 30 by Michael Garrett in Undercity was told to
-- get the flight path; the game's word isn't trusted, above, and till a flight map opens Goldfang knows none of yours).
-- Only for asking you to get one: a flight is only planned on one you've shown you have
function ns.TravelQuestedBy(fm)
	local t = store()
	if next(t.nodes) ~= nil then return false end   -- (your flight map was seen: it says exactly)
	local list = fm and ns.qdb and ns.qdb.fpq and ns.qdb.fpq[fm.id]
	if not (list and ns.QuestDone) then return false end
	for id in list:gmatch("%d+") do
		if ns.QuestDone(tonumber(id)) then return true end
	end
	return false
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

-- the nearest flight master you haven't learned, kept till you've gone UNLEARNED_MOVE yards, learned one or UNLEARNED_FOR
-- seconds have passed: each look asked of every flight master whether you know it, each of those going through them
-- all again and the game's taxi and map calls, at the start of every guide pass's travel (2026-12-09, the owner's
-- Details > Speed on 0.29.56: "Guide pass: ... to travel: start" 37.6 ms in Ashenvale)
local UNLEARNED_MOVE, UNLEARNED_FOR = 50, 10
local unlearned
local function nearestUnlearned()
	local now = GetTime and GetTime() or 0
	local c, n, w
	if ns.PlayerWorld then c, n, w = ns.PlayerWorld() end
	local t = store()
	local learned = 0
	for _ in pairs(t.fp) do learned = learned + 1 end
	for _ in pairs(t.nodes) do learned = learned + 1 end
	local u = unlearned
	if u and c and u.c == c and u.learned == learned and now - u.at < UNLEARNED_FOR and now >= u.at
			and (n - u.n) ^ 2 + (w - u.w) ^ 2 < UNLEARNED_MOVE ^ 2 then
		return u.fm, u.fm and ns.ArrowBearing and ns.ArrowBearing(u.fm) or u.y   -- (the one kept, measured again)
	end
	local fm, y = nearestFM(nil, false, true)
	unlearned = c and { c = c, n = n, w = w, learned = learned, at = now, fm = fm, y = y } or nil
	return fm, y
end
ns.TravelUnlearnedReset = function() unlearned = nil end   -- (tests)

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
-- (one of these searches waiting at a time: a guide pass a frame at a time is begun again as you move on, and each began
-- one from where you were then, so they queued up behind each other, tens of ms of searching for places you'd left,
-- ahead of the arrow's and the map's; 2026-12-07, the speed check. The next pass asks from where you are by then)
local trvWaiting
local WALK_AGAIN, WALK_FOR = 100, 30
-- (kept while you're within WALK_AGAIN yards of where they were worked out: by the 100-yard square you were in before,
-- and 30 seconds, so a step over a square's edge in a fight searched again. 2026-12-12, the owner's Goldfang Perf,
-- "Walking routes" after every fight; Services.lua the same. Not a share of a long walk as there, nor 5 minutes: walks
-- kept from a kilometre off, or from minutes before, swung the clock's walk-or-fly and the guide planned again and
-- again, the speed check's level 60 +956% and the owner's Tauren at 28 +230%)
-- (the walks to the same places from a few starts, FROM_KEPT: the clock asks from you, a dock and a flight master in
-- one pass, and one kept answer a place had each start push out the last: a search every pass, the speed check's level
-- 60 +956%, 2026-12-12)
local FROM_KEPT = 4
-- the kept answer in list (each { at, px, py, v }) from within reach of (px, py) and not older than WALK_FOR, or nil
local function keptFrom(list, px, py, reach, now)
	for _, e in ipairs(list or {}) do
		if now - e[1] < WALK_FOR and math.sqrt((px - e[2]) ^ 2 + (py - e[3]) ^ 2) <= reach then return e[4] end
	end
	return nil
end
local function keepFrom(list, px, py, v, now)
	table.insert(list, 1, { now, px, py, v })
	while #list > FROM_KEPT do table.remove(list) end
end
-- (both had one more each time you'd gone 100 yards or the places changed, kept for the session: 2026-12-04, the owner:
-- "trim and optimize". Past WALK_KEEP, the walks older than WALK_FOR go, and lastTo starts again)
local WALK_KEEP = 128
local LAST_NEAR = 400   -- yards: last walks from within this of you stand in while yours are worked out
-- cap (yards, optional): no walk past it is worked out, one past it counts cap or UNWALKED times its line, whichever is
-- more. The clock passes the walk to the step itself: a leg longer than that can't make another way quicker, and a
-- search to the flight masters 8,000 yd round was kept after the session (2026-12-05, the speed check: +1.3 MB of the
-- walking map's kept searches)
local function walksFrom(p, points, cap)
	local out = {}
	for k, q in ipairs(points) do out[k] = between(p, q) end
	local pc, px, py
	if ns.WorldPos then pc, px, py = ns.WorldPos(p) end
	if not (pc and ns.WalkFrom) then return out, true end   -- (no walking map: the straight lines are the answer)
	local targets, idx, parts = {}, {}, { pc }
	for k, q in ipairs(points) do
		local qc, qx, qy = ns.WorldPos(q)
		-- (one whose straight line is past the cap is past it on foot too: what the search would have said, without the
		-- search spreading out to the cap for it. 2026-12-15, the speed check's camp: the flight masters across the
		-- continent searched for on each look; the owner: "this should be more efficient and less laggy")
		if cap and out[k] and out[k] > cap then
			out[k] = math.max(out[k] * UNWALKED, cap)
			parts[#parts + 1] = "-"
		elseif qc == pc and out[k] then
			targets[#targets + 1] = { qx, qy }; idx[#targets] = k
			parts[#parts + 1] = math.floor(qx / 25) .. "," .. math.floor(qy / 25)
		else
			parts[#parts + 1] = "-"
		end
	end
	-- (the same walks while you're within WALK_AGAIN yards, to the same places, for WALK_FOR seconds: the guide asks
	-- often; 25 yards and 15 seconds before, 2026-12-02: a search each time, the stutter)
	local to = table.concat(parts, ":")
	local key = pc .. ":" .. to .. (cap and (":" .. math.floor(cap / 100)) or "")
	-- (the last walks there from about here, LAST_NEAR: from the dock, not from you; 2026-12-05, the review: keyed by the
	-- places alone, a zeppelin's dock-to-step walk could stand in for yours to the same step)
	local near = math.floor(px / LAST_NEAR) .. ":" .. math.floor(py / LAST_NEAR) .. ":" .. to
	local now = GetTime and GetTime() or 0
	local far = 0
	for _, v in pairs(out) do if v and v > far then far = v end end
	local kept = keptFrom(walkCache[key], px, py, WALK_AGAIN, now)
	if kept then return kept, true end
	if #targets == 0 then return out, true end
	-- (8,000 yards at most: a walk longer than that is a flight anyway, and a search that far is slow)
	local limit = math.min(8000, math.max(4000, far * 3))
	if cap then limit = math.min(limit, cap) end
	local function settle(walked)
		local got = {}
		for k, v in pairs(out) do got[k] = v end
		if walked then
			for j, k in pairs(idx) do got[k] = walked[j] or math.max(got[k] * UNWALKED, cap or 0) end
		end
		if not walkCache[key] then
			walkN = walkN + 1
			if walkN > WALK_KEEP then
				for k, v in pairs(walkCache) do if now - v[1][1] >= WALK_FOR then walkCache[k] = nil; walkN = walkN - 1 end end
			end
			walkCache[key] = {}
		end
		keepFrom(walkCache[key], px, py, got, now)
		if not lastTo[near] then
			lastN = lastN + 1
			if lastN > WALK_KEEP then lastTo, lastN = {}, 1 end
		end
		lastTo[near] = got
		return got
	end
	local sx, sy = px, py   -- (from where the last search near here started: one search shared, Walk.lua)
	if ns.WalkOrigin then sx, sy = ns.WalkOrigin(pc, px, py) end
	if not ns.WalkLater then return settle(ns.WalkFrom(pc, sx, sy, targets, limit)), true end
	-- (a frame at a time, Walk.lua: the last walks to the same places meanwhile, or the straight lines)
	if not (trvWaiting and ns.WalkBusy and ns.WalkBusy(trvWaiting)) then
		trvWaiting = "trv:" .. key
		ns.WalkLater(trvWaiting, function() return ns.WalkFrom(pc, sx, sy, targets, limit) end, function(walked)
			settle(walked)   -- (the guide's next look has it: not worked out again for it, that's the dear part)
		end)
	end
	return lastTo[near] or out, false   -- (false: still being worked out; quickest says so)
end

-- the walk on the ground from p to one place q, yards, and whether it's in (false: being worked out). One directed
-- search to it (Walk.lua's WalkPath, the same cells and costs as WalkFrom's), nothing of it kept but the number
-- (2026-12-05, the speed check: the clock's first look at each step, a WalkFrom from you each time, kept a search's
-- field of up to 60,000 cells after the session, +1.3 MB). Past the same limit as walksFrom's, UNWALKED times the line
local oneY, oneN = {}, 0
local CAP_SLACK = 50   -- yards over the walk to the step a leg's search goes (the two searches add the same steps in another order)
local function walkTo(p, q)
	local straight = between(p, q)
	if not straight then return nil, true end
	local pc, px, py = ns.WorldPos(p)
	local qc, qx, qy = ns.WorldPos(q)
	-- (no walking map there: the straight line, as walksFrom)
	if not (pc and qc == pc and ns.WalkPath and ns.WalkHasMap and ns.WalkHasMap(pc)) then return straight, true end
	local f = math.floor
	-- (by the place, from where it was worked out: kept while you're within WALK_AGAIN yards of there
	-- of the walk, from a few starts: keptFrom)
	local key = pc .. ":" .. f(qx / 25) .. "," .. f(qy / 25)
	local now = GetTime and GetTime() or 0
	local kept = keptFrom(oneY[key], px, py, WALK_AGAIN, now)
	if kept then return kept, true end
	local limit = math.min(8000, math.max(4000, straight * 3))
	local function settle(_, len)
		local y = (len and len <= limit) and len or straight * UNWALKED
		if not oneY[key] then
			oneN = oneN + 1
			if oneN > WALK_KEEP then oneY, oneN = {}, 1 end
			oneY[key] = {}
		end
		keepFrom(oneY[key], px, py, y, now)
		return y
	end
	if not ns.WalkLater then return settle(ns.WalkPath(pc, px, py, qx, qy)), true end
	ns.WalkLater("trv1", function() return ns.WalkPath(pc, px, py, qx, qy) end, settle)   -- (one at a time)
	return nil, false
end

-- seconds the flight from one flight master to another takes: as you've flown it (Learn.lua: takeoff to landing, the
-- middle of your last few), else its straight line at FLY and FLY_OVER. The game gives no flight times (2026-12-05: on
-- Forever's client the flight map lists its points, their hops (TaxiGetNodeSlot) and costs, no times; the "Est. flight
-- time" some players see on its tooltip is another addon's own table), so a flight you've taken is timed (below)
-- (each pair's seconds kept, by the flight masters' own tables (flightMasters' list is the session's): the straight
-- line doesn't change, and your times only when Learn.lua's version of them does)
local pairSecs, pairV = setmetatable({}, { __mode = "k" }), nil
-- how long the flights are by the game's own flight paths (FlightData.lua, tools/map_world.py): seconds from flight master
-- a to b, stop by stop over the flight paths you know (flyKnown); false: no such flight for you yet; nil: not on the
-- chart. 2026-12-24, the play review: a flight had been its straight line at 30 yards a second, right for one hop and
-- 1.7 times too quick for one with stops, and any two you know were taken for joined
local chart, flyKnown, flyRows = nil, {}, {}
local function chartSecs(a, b)
	if not chart then
		chart = {}
		for f, t, s in (ns.flightLegs or ""):gmatch("(%d+)>(%d+)=(%d+)") do
			f = tonumber(f)
			chart[f] = chart[f] or {}
			chart[f][tonumber(t)] = tonumber(s)
		end
		ns.flightLegs = nil
	end
	if not (chart[a] and chart[b]) then return nil end
	local row = flyRows[a]
	if not row then
		row = { [a] = 0 }
		local done = {}
		while true do
			local at, best
			for id, s in pairs(row) do
				if not done[id] and (id == a or flyKnown[id]) and (not best or s < best) then at, best = id, s end
			end
			if not at then break end
			done[at] = true
			for id, s in pairs(chart[at] or NONE) do
				if not row[id] or best + s < row[id] then row[id] = best + s end
			end
		end
		flyRows[a] = row
	end
	return row[b] or false
end
-- (a flight master's row of them: asked for once, then read by the ones who go over every pair)
local function flightRow(f)
	local v = ns.LearnFlyVersion and ns.LearnFlyVersion() or 0
	if v ~= pairV then pairSecs, pairV = setmetatable({}, { __mode = "k" }), v end
	local row = pairSecs[f]
	if not row then row = {}; pairSecs[f] = row end
	return row
end
local function flightSecs(f, t)
	local row = flightRow(f)
	local s = row[t]
	if s == nil then
		s = ns.LearnedFlightTime and ns.LearnedFlightTime(f.id, t.id)
		if not s then
			local d = between(f, t)
			local by = d and chartSecs(f.id, t.id)
			if by == nil then by = d and d / FLY or false end
			s = by and by + FLY_OVER or false
		end
		row[t] = s
	end
	return s or nil
end
ns.TravelFlightSecs = flightSecs   -- (tests)

-- the quickest way from a to b on foot and by the flights you know: seconds, the first and last flight master (or
-- nil: on foot), whether the walks were all worked out (false: some still straight lines, being worked out), the walk
-- (seconds, on foot all the way), and the quickest flight's seconds and flight masters, quicker than the walk or not
-- (the step's why says both: 2026-12-05, "is walking ... genuinely faster than flying").
-- straight: straight lines only (2026-12-04, the owner: "these screenshots are about 3 seconds apart, why isn't it a
-- clear decision?": fly or hearth was decided with one side's walks in and the other's not, and flipped when they came)
-- spd: yards a second on foot (pace())
local function quickest(a, b, known, straight, spd, cap)
	if not between(a, b) then return nil end
	spd = spd or pace()
	-- (the walks: from a to b and to each flight master, from b to each: both ways the same)
	local pts = { b }
	for _, f in ipairs(known) do pts[#pts + 1] = f end
	local fromA, fromB, okA, okB
	if straight then
		fromA, fromB, okA, okB = {}, {}, true, true
		for k, q in ipairs(pts) do fromA[k] = between(a, q) end
		for k, q in ipairs(known) do fromB[k] = between(b, q) end
	else
		fromA, okA = walksFrom(a, pts, cap)
		fromB, okB = walksFrom(b, known, cap)
	end
	local walk = fromA[1]
	if not walk then return nil end
	local walkS = walk / spd
	local fly, ff, ft
	for i, f in ipairs(known) do
		local fa = fromA[i + 1]
		if fa and (not fly or fa / spd < fly) then
			local row, fas = flightRow(f), fa / spd
			for j = 1, #known do
				local tb, t = fromB[j], known[j]
				-- (the flight's time only when the walks alone don't lose already)
				if tb and t ~= f and (not fly or fas + tb / spd < fly) then
					local fs = row[t]
					if fs == nil then fs = flightSecs(f, t) end
					if fs then
						local s = fas + fs + tb / spd
						if not fly or s < fly then fly, ff, ft = s, f, t end
					end
				end
			end
		end
	end
	if fly and fly < walkS then return fly, ff, ft, okA and okB, walkS, fly, ff, ft end
	return walkS, nil, nil, okA and okB, walkS, fly, ff, ft
end
-- the quickest a flight from a to b could be: straight walks to the first flight master and from the last (a walk on
-- the ground is never shorter), the flight as flightSecs has it; nil with no two flight paths
-- (a flight master's place in the world, worked out once: fmPos; the distances from a and b to each, a's and b's place
-- worked out once a call)
local function fmPos(f)
	if f.wc == nil then
		local c, n, w = ns.WorldPos(f)
		f.wc, f.wn, f.ww = c or false, n, w
	end
	return f.wc, f.wn, f.ww
end
local floorFrom, floorTo = {}, {}   -- (flyFloor's, used again each call)
local function flyFloor(a, b, known, spd)
	local from, to = floorFrom, floorTo
	for k in pairs(from) do from[k] = nil end
	for k in pairs(to) do to[k] = nil end
	local ca, na, wa = ns.WorldPos(a)
	local cb, nb, wb = ns.WorldPos(b)
	for k, f in ipairs(known) do
		local c, n, w = fmPos(f)
		if c and c == ca then from[k] = math.sqrt((n - na) ^ 2 + (w - wa) ^ 2) end
		if c and c == cb then to[k] = math.sqrt((n - nb) ^ 2 + (w - wb) ^ 2) end
	end
	local best
	for i, f in ipairs(known) do
		if from[i] and (not best or from[i] / spd < best) then
			local row, fas = flightRow(f), from[i] / spd
			for j = 1, #known do
				local tb, t = to[j], known[j]
				if tb and t ~= f and (not best or fas + tb / spd < best) then
					local fs = row[t]
					if fs == nil then fs = flightSecs(f, t) end
					if fs then
						local s = fas + fs + tb / spd
						if not best or s < best then best = s end
					end
				end
			end
		end
	end
	return best
end
-- seconds from a to the nearest of the flight masters you know, the straight line: no flight starts or ends sooner (a dock's
-- kept: neither moves)
local function toFlight(a, known, spd)
	local best
	for _, f in ipairs(known) do
		local d = between(a, f)
		if d and (not best or d < best) then best = d end
	end
	return best and best / spd or math.huge
end
local dockFly, dockFlyFor = {}, nil
local function dockToFlight(p, known, spd)
	if dockFlyFor ~= known then dockFly, dockFlyFor = {}, known end
	local v = dockFly[p]
	if not v then v = toFlight(p, known, 1); dockFly[p] = v end
	return v / spd
end
-- where you are, as a point between() takes
local function myPoint()
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if not pos then return nil end
	local x, y = pos:GetXY()
	return { map = mapID, x = x * 100, y = y * 100 }
end
-- the flight masters whose flight paths you've shown you know (KnowsFlight, strict). One answer while nothing it reads has
-- changed: the flight paths you've learned, the game's flight points as last read (nodeCache) and the half minute
-- (2026-12-05: asked on every pass, and for steps nearer than 1,500 yd since the travel clock; each flight master's
-- flight path looked up each time)
-- (compared piece by piece, no string made: the guide asks on every pass)
local knownList, kFms, kNodes, kTaxi, kStore, kN, kAt
local function knownMasters()
	local t = store()
	local n = 0
	for _ in pairs(t.fp) do n = n + 1 end
	for _ in pairs(t.nodes) do n = n + 1 end
	local fms, at = flightMasters(), math.floor((GetTime and GetTime() or 0) / NODE_TTL)
	if knownList and kFms == fms and kNodes == nodeCache and kTaxi == C_TaxiMap and kStore == t and kN == n and kAt == at then
		return knownList
	end
	local out = {}
	local same = true
	for _, fm in ipairs(fms) do
		if ns.KnowsFlight(fm, true) then
			out[#out + 1] = fm
			same = same and flyKnown[fm.id] == true
		end
	end
	if not (same and knownList and #knownList == #out) then   -- (another one known: the flights worked out again)
		flyKnown, flyRows, pairSecs = {}, {}, setmetatable({}, { __mode = "k" })
		for _, fm in ipairs(out) do flyKnown[fm.id] = true end
	end
	knownList, kFms, kNodes, kTaxi, kStore, kN, kAt = out, fms, nodeCache, C_TaxiMap, t, n, at
	return out
end
ns.TravelKnown = knownMasters   -- (tests)

-- seconds from where you are to w by the travel clock: on foot or by a flight you know, straight lines (quickest's cheap
-- answer: no walk searched); nil on another continent or with no position. The catch-up card's finish part (CatchUp.lua)
function ns.TravelSecsTo(w)
	local p = w and myPoint()
	if not p then return nil end
	return (quickest(p, w, knownMasters(), true, pace()))
end

-- the flight masters of your side in the route's next zones (the guide's steps still to do, in the route's order) whose
-- flight path you haven't shown you know: { {id, name, area, x, y}, ... }. The guide stops for each as you pass it (Get
-- the flight path, TravelSteps); the catch-up card lists them (CatchUp.lua)
function ns.TravelFlightsAhead(zones)
	local seen, n = {}, 0
	for _, t in ipairs(ns.GuideTodo and ns.GuideTodo() or NONE) do
		local a = type(t.key) == "number" and t.key or nil
		if a and not seen[a] then
			if n >= (zones or 3) then break end
			seen[a], n = true, n + 1
		end
	end
	local out = {}
	if n == 0 then return out end
	for _, fm in ipairs(flightMasters()) do
		if seen[fm.area] and not ns.KnowsFlight(fm, true) then out[#out + 1] = fm end
	end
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
	local sub = where and string.format("%s%s %.1f, %.1f", where.who and (where.who .. " · ") or "", ns.ZoneName(where.area) or "",
		where.x, where.y) or ""
	return { st = { k = kind, q = 0 }, key = "travel", special = { title = title, sub = sub, where = where, why = why,
		item = item, skipKey = key } }
end

-- a flight from one flight master to another (nil when it's skipped)
-- (named by its flight point, as your flight map lists it: 2026-12-05 in game, the owner at Tal in Thunder Bluff: "This
-- says fly to the barrens but there are multiple paths": the Crossroads, Camp Taurajo and Ratchet. "Crossroads, The
-- Barrens" says "Fly to Crossroads"; without the game's name, the zone and the flight master who lands you)
local function flyStep(from, to, why)
	local _, node = gameKnows(to)
	node = type(node) == "string" and node ~= "" and node or nil
	local place = node and node:match("^(.-),") or node
	local title = place and ("Fly to " .. place)
		or ("Fly to " .. (ns.ZoneName(to.area) or "?") .. (to.name and (" (" .. to.name .. ")") or ""))
	local s = special("fly", "fly" .. to.id, title,
		{ area = from.area, x = from.x, y = from.y, who = from.name, npc = true, whoId = from.id }, why)
	if s then s.special.to = { area = to.area, x = to.x, y = to.y, who = to.name, node = node } end   -- (where it lands)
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
-- an escort under way: an escort quest in your log, not done and not failed (2026-12-05 in game, the owner, walking
-- Gilthares Firebough to Ratchet: "im on a patrol quest and it's asking me to hearth"; a hearth or a flight leaves them
-- and fails it)
-- (only one taken in the last ESCORT_SECS: an escort sat in the log unstarted, or from another day, isn't one you're
-- walking. Its start kept in the character's travel store, so a /reload mid-escort keeps it. The guide passes the log
-- it has read, so the log isn't read twice a pass)
local ESCORT_SECS = 15 * 60
function ns.EscortUnderWay(log)
	local es = store().escort
	if not (es and es.q and es.at and (time and time() or 0) - es.at <= ESCORT_SECS) then return nil end
	local e
	if log then e = log[es.q] else
		for _, x in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do if x.id == es.q then e = x end end
	end
	if e and not e.complete and not e.failed then return es.q end
	return nil
end
function ns.EscortStarted(q)
	local Q = q and ns.Quest and ns.Quest(q)
	if Q and Q.escort then store().escort = { q = q, at = time and time() or 0 } end
end
do
	local ef = CreateFrame("Frame")
	pcall(ef.RegisterEvent, ef, "QUEST_ACCEPTED")
	ef:SetScript("OnEvent", function(_, _, a1, a2)
		if not ns.db then return end
		local q = type(a2) == "number" and a2 or a1   -- (Classic: log index, quest id; later: quest id)
		if type(q) == "number" and not (issecretvalue and issecretvalue(q)) then ns.EscortStarted(q) end
	end)
end

-- the step's why: each way's time, the one taken first (2026-12-05, the owner: "is walking to this trainer from camp
-- taurajo genuinely faster than flying"), e.g. "Fly ~2 min (Omusa Thunderhorn → Thunder Bluff) · or walk ~6 min · hearth
-- on cooldown". c: { walk, fly, ff, ft, hearth (seconds), hearthNote (words in place of the hearth's time), teleport
-- (seconds), teleTo (where it lands), boat, boatWhat }
local function mins(secs) return "~" .. math.max(1, math.floor(secs / 60 + 0.5)) .. " min" end
local function landing(fm)   -- (where a flight master's flight lands you, as your flight map names it: "Thunder Bluff")
	local _, node = gameKnows(fm)
	local place = type(node) == "string" and node ~= "" and (node:match("^(.-),") or node) or nil
	return place or ns.ZoneName(fm.area) or fm.name or "?"
end
local function whyLine(pick, c)
	local parts = {}
	local function add(kind)
		if kind == "fly" and c.fly then
			parts[#parts + 1] = "fly " .. mins(c.fly) .. ((c.ff and c.ft) and (" (" .. (c.ff.name or "?") .. " → " .. landing(c.ft) .. ")") or "")
		elseif kind == "walk" and c.walk then
			parts[#parts + 1] = "walk " .. mins(c.walk)
		elseif kind == "hearth" and (c.hearth or c.hearthNote) then
			parts[#parts + 1] = c.hearth and ("hearth " .. mins(c.hearth)) or c.hearthNote
		elseif kind == "teleport" and c.teleport then
			parts[#parts + 1] = "teleport " .. mins(c.teleport) .. (c.teleTo and (" (to " .. c.teleTo .. ")") or "")
		elseif kind == "boat" and c.boat then   -- ("the zeppelin to Grom'gol": "zeppelin ~4 min (to Grom'gol)")
			local what, to = c.boatWhat:match("^the (%a+) to (.+)$")
			parts[#parts + 1] = (what or "boat") .. " " .. mins(c.boat) .. (to and (" (to " .. to .. ")") or "")
		end
	end
	add(pick)
	-- (a slower one only when the pick saves a minute or more on it: a near tie read as the guide being unsure; a quicker
	-- one not taken stays, it says why;
	-- 2026-12-07, the text audit. A reason one can't be used, "hearth on cooldown", stays)
	local won = c[pick]
	for _, k in ipairs({ "fly", "walk", "hearth", "teleport", "boat" }) do
		if k ~= pick then
			local secs = c[k]
			if not (won and secs and secs >= won and secs - won < 60) then
				-- ("or": 2026-12-22, the advice review: "Zeppelin ~15 min · walk ~51 min" read as both, one after the other)
				local before = #parts
				add(k)
				if secs and #parts > before then parts[#parts] = "or " .. parts[#parts] end
			end
		end
	end
	local line = table.concat(parts, " · ")
	return (line:gsub("^%l", string.upper))
end
ns.TravelWhyLine = whyLine   -- (tests)
local walkWhy   -- the last step's comparison when walking won it (ns.TravelWalkWhy: the step's own why says it)
local WHY_NEAR = 120
function ns.TravelWalkWhy() return walkWhy end

-- a flight toward p (a dock) when one you know gets you there FLY_SAVES sooner than walking: its step, or nil
local function flyToward(p, why)
	local y = p and ns.ArrowBearing and ns.ArrowBearing(p)
	local known = knownMasters()
	if not (y and y >= TRIVIAL and #known >= 2) then return nil end
	local spd, me = pace(), myPoint()
	local floor = me and flyFloor(me, p, known, spd)
	if not (floor and floor + FLY_SAVES < MAX_RATIO * y / spd) then return nil end
	local secs, f1, f2, _, walkS = quickest(me, p, known, nil, spd)
	if not (f1 and f2 and walkS - secs > FLY_SAVES) then return nil end
	return flyStep(f1, f2, whyLine("fly", { fly = secs, ff = f1, ft = f2, walk = walkS }) .. ", on the way to " .. why)
end

-- your class's own way home (2026-12-13, the classes' play-throughs: the route was only ever timed with a warrior, and a
-- mage walked and flew to Orgrimmar's trainer and zeppelins with Teleport: Orgrimmar in the spellbook): a teleport is
-- weighed as the hearth is, the cast and the load, then on from where it lands, and taken when it's the quickest way.
-- No cooldown (a Rune of Teleportation each, 10 silver: in your bags, or it isn't offered). Where each lands: the game's
-- spell target (cmangos spell_target_position, on the city's map by its NPCs). The game's: a mage learns Orgrimmar,
-- Undercity, Stormwind and Ironforge at 20, Thunder Bluff and Darnassus at 30 (the portal trainers); a druid Teleport:
-- Moonglade from the Moonglade quest at 10. Known is the spellbook's say (IsPlayerSpell), so no level is kept here.
-- Measured (the play-through to 60, the route as 0.29.81 built it): a Troll mage 137.0 -> 133.9 h, Human 134.2 -> 128.8,
-- Forsaken 136.4 -> 135.4, Gnome 134.3 -> 129.1 (14.8 h less in all; 34-47 teleports each); every other class the same
local TELE_RUNE, TELE_SECS = 17031, 30   -- (the reagent; the 10 s cast and the load, the hearth's 30)
local TELEPORTS = {
	{ spell = 3567, side = "H", rune = true, to = { 1637, 38.6, 86.0 }, name = "Orgrimmar" },
	{ spell = 3563, side = "H", rune = true, to = { 1497, 84.7, 16.3 }, name = "Undercity" },
	{ spell = 3566, side = "H", rune = true, to = { 1638, 22.4, 16.5 }, name = "Thunder Bluff" },
	{ spell = 3561, side = "A", rune = true, to = { 1519, 49.1, 87.0 }, name = "Stormwind" },
	{ spell = 3562, side = "A", rune = true, to = { 1537, 25.5, 8.4 }, name = "Ironforge" },
	{ spell = 3565, side = "A", rune = true, to = { 1657, 38.9, 81.4 }, name = "Darnassus" },
	{ spell = 18960, side = "B", to = { 493, 56.3, 32.5 }, name = "Moonglade" },
}
for _, tp in ipairs(TELEPORTS) do tp.pt = pt(tp.to); tp.pt.who = "Teleport: " .. tp.name end
ns.TELEPORTS = TELEPORTS   -- (tests, the play-through)
-- the teleports you can cast now: known, your side's, a rune in your bags where it takes one (a list not to be changed)
local tpOut = {}
local function teleports()
	if not IsPlayerSpell then return NONE end
	for k in pairs(tpOut) do tpOut[k] = nil end
	local runes, me
	-- (not one that lands about where you stand, nearer than what it has to save: from here the walk is the ground's, from
	-- a landing a straight line, so in Ironforge's halls it said "Teleport to Ironforge" at the very spot it lands, over
	-- and over. 2026-12-24, the play review)
	local function here(tp)
		if me == nil then me = myPoint() or false end
		local d = me and between(me, tp.pt)
		return d and d < (TELE_SECS + HEARTH_SAVES) * pace()
	end
	for _, tp in ipairs(TELEPORTS) do
		if (tp.side == "B" or tp.side == side()) and IsPlayerSpell(tp.spell) == true and not here(tp) then
			if tp.rune and runes == nil then
				runes = C_Item and C_Item.GetItemCount and C_Item.GetItemCount(TELE_RUNE) or 0
			end
			if not tp.rune or (runes or 0) > 0 then tpOut[#tpOut + 1] = tp end
		end
	end
	return tpOut
end
-- where your hearth lands you: your inn's spot (the map's line goes on from there; 2026-12-16, the guide review's stage 5,
-- flights on the map: a teleport's landing was known, the hearth's not)
local function homeTo(home)
	return home and home.x and { map = home.map, area = home.area, x = home.x, y = home.y, who = home.name } or nil
end
local function teleStep(tp, why)
	local s = special("teleport", "tele" .. tp.spell, "Teleport to " .. tp.name, nil, why)
	if s then
		s.special.to = tp.pt
		s.special.spell = tp.spell
	end
	return s
end

function ns.TravelSteps(target, here, log)
	local out = {}
	walkWhy = nil
	if not (ns.db and ns.db.settings.guideTravel ~= false) then return out end
	if ns.EscortUnderWay(log) then return out end   -- (no hearth, flight or boat while you're escorting someone)
	local yards = target and ns.ArrowBearing and ns.ArrowBearing(target)
	-- a flight master close by you haven't talked to (strict: the game's own say isn't trusted, 2026-11-24 in game, the
	-- owner: "make sure if i go to a camp with a flight path that we pick it up as a prio": the Crossroads was never
	-- offered, Forever calling every flight path discovered; once you've talked to one it isn't asked for again)
	local fm, fy = nearestUnlearned()
	if ns.GuideSlice then ns.GuideSlice("travel: a flight path to learn") end
	if fm and fy and fy <= FP_NEAR and not ns.TravelQuestedBy(fm) then
		local s = special("getfp", "fp" .. fm.id, "Get the flight path", { area = fm.area, x = fm.x, y = fm.y, who = fm.name, npc = true, whoId = fm.id },
			-- (2026-11-27: one you may have learned before Goldfang watched; any flight map lists the ones you know)
			"Talk to " .. fm.name .. ". Already have it? Open any flight map and Goldfang will notice.")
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
		-- (no crossing straight there: the one to where another goes on from. 2026-12-24: Zephras Isle, one ship out)
		if not best then
			for _, tr in ipairs(TRANSPORT) do
				local d = (tr.side == "B" or tr.side == side()) and dockOf(tr)
				local y = d and d.fc == pc and d.tc ~= pc and ns.ArrowBearing(d.from)
				if y then
					for _, on in ipairs(TRANSPORT) do
						local e = (on.side == "B" or on.side == side()) and dockOf(on)
						if e and e.fc == d.tc and e.tc == tc then
							local all = y + (between(d.to, e.from) or 0) + BOAT_SECS * RUN + (between(e.to, target) or 0)
							if not by or all < by then best, by = tr, all end
						end
					end
				end
			end
		end
		-- (your teleport to that continent, when it lands nearer than the crossing gets you, straight lines both: 2026-12-13)
		local spd0 = pace()
		local tBest, tBy
		for _, tp in ipairs(teleports()) do
			local b = between(tp.pt, target)
			if b and (not tBy or b < tBy) then tBest, tBy = tp, b end
		end
		-- your hearth, when your inn is on that continent: weighed as a teleport is, its cast and the load, then on from the
		-- inn (2026-12-15 in game, the owner: a flight to Undercity and its zeppelin, then "Hearth to Freewind Post" as soon
		-- as Orgrimmar loaded: "why not just tell me to hearth? The stone works across continents". Only the crossings and
		-- the teleports were weighed here, the hearth only on one continent). Ready now, as on one continent; a teleport
		-- that's as quick keeps the hearth for later, as there
		local T = ns.TravelTune or {}
		local saves = T.saves or HEARTH_SAVES
		local home = store().home
		local boatT = by and (BOAT_SECS + by / spd0)
		local teleT = tBest and (TELE_SECS + tBy / spd0)
		local hearthT
		if home and ((C_Item and C_Item.GetItemCount and C_Item.GetItemCount(HEARTHSTONE)) or 0) > 0 and hearthLeft() == 0
				and ns.WorldPos(home) == tc then
			local hb = between(home, target)
			if hb then hearthT = HEARTH_SECS + hb / spd0 end
		end
		-- (not when the crossing lands by the route's own steps within the hour: it's on the way, and the hearth would
		-- skip them for a trip back later; nor when the route has a better use for the stone before it's back, as on
		-- one continent. Played to 60 on 2026-12-15: a Human in Darkshore hearthed to Goldshire past Menethil Harbor's
		-- steps, 0.8 h slower, where the boat landed by them)
		local landsBy = false
		if hearthT and best and ns.GuideUpcoming then
			local to = pt(best.to)
			for _, u in ipairs(ns.GuideUpcoming(HEARTH_CD)) do
				local d = between(to, u.w)
				if d and d <= LAND_NEAR then landsBy = true; break end
			end
		end
		if hearthT and not landsBy and boatT and ns.HearthBetterLater
				and ns.HearthBetterLater(home, knownMasters(), boatT - hearthT) then
			hearthT = nil
		end
		if hearthT and not landsBy and (not boatT or hearthT + saves < boatT) and not (teleT and teleT + saves <= hearthT) then
			local s = special("hearth", "hearth", "Hearth to " .. (home.name or "your inn"), nil,
				whyLine("hearth", { hearth = hearthT, boat = boatT, boatWhat = best and best.what, teleport = teleT,
					teleTo = tBest and tBest.name }), HEARTHSTONE)
			if s then s.special.to = homeTo(home); out[#out + 1] = s; return out end
		end
		if tBest and (not by or TELE_SECS + tBy / spd0 + SWITCH_SECS < BOAT_SECS + by / spd0) then
			local s = teleStep(tBest, whyLine("teleport", { teleport = TELE_SECS + tBy / spd0, teleTo = tBest.name,
				boat = by and (BOAT_SECS + by / spd0), boatWhat = best and best.what }))
			if s then out[#out + 1] = s; return out end
		end
		if best then
			local from = pt(best.from)
			from.who = best.what
			-- a flight to the dock first when one you know gets you there sooner than walking (2026-11-26: the play-through,
			-- crossings landing at their docks, 1.2-3.9 h quicker to 60 for every race); skipped, the crossing itself
			-- (2026-11-26 review: a skipped flight hid the dock step too)
			local s = flyToward(from, best.what)
			if not s then   -- (a boat to that dock first: Teldrassil's to Auberdine, for the ship to Stormwind. 2026-12-24)
				local f = ns.TravelSteps(from, here, log)
				f = f and f[#f]
				if f and f.special and f.special.kind == "boat" then s = f end
			end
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
	if not yards or yards < TRIVIAL then return out end
	local spd = pace()
	-- (a guide pass's share of the frame spent: on from here next frame. 2026-12-09, the owner's Details > Speed:
	-- "Guide pass: hand-ins and quests near to travel" up to 20 ms, all of this in one go)
	if ns.GuideSlice then ns.GuideSlice("travel: start") end
	local known = knownMasters()
	local t = store()
	local home = t.home
	local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(HEARTHSTONE) or 0) > 0
	local left = have and hearthLeft() or nil
	local hy = home and between(home, target)
	local me = myPoint()
	if not me then return out end
	-- (the cheap filters: a way is worked out on the ground only when its best case beats the walk at its longest)
	local worst = MAX_RATIO * yards / spd
	local T = ns.TravelTune or {}   -- (the play-through's comparisons: GF_TRAVEL_TUNE)
	local minSaves = T.saves or HEARTH_SAVES
	local hearthMay = left == 0 and hy and HEARTH_SECS + hy / spd + minSaves < worst
	local floor = me and #known >= 2 and flyFloor(me, target, known, spd)
	local flyMay = floor and floor + FLY_SAVES < worst
	if ns.GuideSlice then ns.GuideSlice("travel: the flight floor") end
	local docks
	for _, tr in ipairs(TRANSPORT) do
		local d = (tr.side == "B" or tr.side == side()) and dockOf(tr)
		if d and d.fc == pc and d.tc == pc then
			local a, b = ns.ArrowBearing(d.from), between(d.to, target)
			if a and b and a / spd + BOAT_SECS + b / spd + 120 < worst then docks = docks or {}; docks[#docks + 1] = tr end
		end
	end
	docks = docks or NONE
	-- (your teleports, as the hearth: its cast and load and the straight line on from where it lands, 2026-12-13)
	local tps, teleMay = teleports(), nil
	for _, tp in ipairs(tps) do
		local b = between(tp.pt, target)
		if b and TELE_SECS + b / spd + minSaves < worst then teleMay = true; break end
	end
	if not (hearthMay or flyMay or docks[1] or teleMay) then return out end   -- (on foot: nothing else could be quicker)
	-- the walk itself on the ground first, one search to the step (the flight masters' only when a way could still beat
	-- it: 2026-12-05, the speed check, a level 60's every step 300+ yd off searched to every flight path known). While
	-- it's worked out, straight lines all round, and no other search started
	local w1, ok1 = walkTo(me, target)
	if ns.GuideSlice then ns.GuideSlice("travel: the walk") end
	local plain = not ok1 or nil
	local walkG = ok1 and w1 and w1 / spd
	if walkG then
		hearthMay = hearthMay and HEARTH_SECS + hy / spd + minSaves < walkG
		flyMay = flyMay and floor + FLY_SAVES < walkG
		if teleMay then
			teleMay = nil
			for _, tp in ipairs(tps) do
				local b = between(tp.pt, target)
				if b and TELE_SECS + b / spd + minSaves < walkG then teleMay = true; break end
			end
		end
		for k = #docks, 1, -1 do
			local d = dockOf(docks[k])
			local a, b = ns.ArrowBearing(d.from), between(d.to, target)
			if not (a and b and a / spd + BOAT_SECS + b / spd + 120 < walkG) then table.remove(docks, k) end
		end
		if not (hearthMay or flyMay or docks[1] or teleMay) then return out end
	end
	local legs = flyMay and known or NONE
	local homeLegs = #known >= 2 and known or NONE
	-- (no leg past the walk to the step itself is worked out: walksFrom's cap)
	local cap = w1 and (w1 + CAP_SLACK) or nil
	local secs, mine, theirs, ready, walkS, flyS, ff, ft = quickest(me, target, legs, plain, spd, cap)
	if ns.GuideSlice then ns.GuideSlice("travel: flying from here") end
	local fromHome, homeReady, _
	if hearthMay then fromHome, _, _, homeReady = quickest(home, target, homeLegs, plain, spd, cap) end
	if ns.GuideSlice then ns.GuideSlice("travel: from your hearth") end
	-- (the teleport whose landing gets you there soonest, on foot or by a flight from it. Picked by straight lines, then the
	-- way from its landing measured as yours is, on the ground: with a straight line from there and the ground from here,
	-- Stormwind said "Teleport to Ironforge" and Ironforge "Teleport to Stormwind", in turns. 2026-12-24, the play review)
	local tele, teleTp, teleReady
	local function teleWay(straight)
		tele, teleTp, teleReady = nil, nil, true
		for _, tp in ipairs(tps) do
			tp.secs = quickest(tp.pt, target, homeLegs, true, spd)
			tp.ground = straight or nil
		end
		for _ = 1, #tps + 1 do
			local at
			for _, tp in ipairs(tps) do
				if tp.secs and (not at or tp.secs < at.secs) then at = tp end
			end
			if not at then return end
			if at.ground then
				tele, teleTp = TELE_SECS + at.secs, at
				return
			end
			local s2, _, _, ok = quickest(at.pt, target, homeLegs, nil, spd, cap)
			if not ok then teleReady = false; return end
			at.secs, at.ground = s2, true
		end
	end
	if teleMay then teleWay(plain) end
	if ns.GuideSlice then ns.GuideSlice("travel: your teleports") end
	-- (both sides the same way, walks or straight lines: one worked out and the other not tipped it either way)
	if not ready or (hearthMay and homeReady == false) or teleReady == false then
		secs, mine, theirs, _, walkS, flyS, ff, ft = quickest(me, target, legs, true, spd)
		if hearthMay then fromHome = quickest(home, target, homeLegs, true, spd) end
		if teleMay then teleWay(true) end
	end
	local walkT = walkS or yards / spd
	secs = secs or walkT
	local hearth = hearthMay and fromHome and (HEARTH_SECS + fromHome) or nil
	local c = { walk = walkT, fly = flyS, ff = ff, ft = ft, teleport = tele, teleTo = teleTp and teleTp.name }
	if have and home and left and left > 0 then c.hearthNote = "hearth on cooldown (" .. mins(left) .. ")" end
	-- (the hearth only when it saves a real amount, and nothing in the next hour of the route is a better use of it)
	if hearth then
		c.hearth = hearth
		local saves = secs - hearth
		if saves < minSaves then
			hearth = nil
		elseif T.ahead == true and ns.HearthBetterLater(home, known, saves) then
			hearth, c.hearth, c.hearthNote = nil, nil, "hearth kept: a better use within the hour"
		end
	end
	-- a zeppelin or boat with both docks on this continent (the Horde's Undercity and Grom'gol): when it's quicker than
	-- walking or flying, the way to its dock first (a flight if that's quicker), then the crossing (2026-11-26: the
	-- play-through, an Orc, Troll or Tauren 0.8 h quicker to 60: Hillsbrad to Stranglethorn was 53 min on foot)
	if docks[1] then
		-- (against the hearth too: 2026-11-26 review, home at Grom'gol and the hearth ready, it said the zeppelin)
		local direct = math.min(secs, hearth or math.huge)
		local bestT, bestS
		local meFly, thereFly = toFlight(me, known, spd), toFlight(target, known, spd)
		for _, tr in ipairs(docks) do
			local d = dockOf(tr)
			-- (what's left for the ways to it and on, the least it must save taken off. One that can't, each on foot in a
			-- straight line or by a flight that took no time, isn't worked out, nor the way on once the way to it has taken it
			-- all: ten docks were most of a level 60's trip. And paused between them: 2 ms in one go on top of a full share
			-- was a frame of 5.7. 2026-12-29)
			local most = math.min(direct - 120, bestS or math.huge) - BOAT_SECS
			local a, b = between(me, d.from), between(d.to, target)
			local least = math.min(a and a / spd or math.huge, meFly + dockToFlight(d.from, known, spd))
				+ math.min(b and b / spd or math.huge, dockToFlight(d.to, known, spd) + thereFly)
			local fromS = least < most and quickest(me, d.from, known, plain, spd, cap)
			local toS = fromS and fromS < most and quickest(d.to, target, known, plain, spd, cap)
			if ns.GuideSlice then ns.GuideSlice("travel: a dock") end
			if toS and fromS + toS < most then bestT, bestS = tr, fromS + BOAT_SECS + toS end
		end
		if bestT then
			local from = pt(bestT.from)
			from.who = bestT.what
			c.boat, c.boatWhat = bestS, bestT.what
			local s = flyToward(from, bestT.what)
			if not s then
				s = special("boat", "boatc" .. bestT.what, "Take " .. bestT.what, from, whyLine("boat", c))
				if s then
					s.special.to = pt(bestT.to)
					local fy = ns.ArrowBearing and ns.ArrowBearing(from)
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
	-- 10,400 yd to Westfall, Thelsamar's flight master being 2,200 yd off; quickest, above). The walk on the ground, not
	-- the straight line (2026-12-05, Camp Taurajo to Thunder Bluff: round the mesa and up the lift)
	local flyT = mine and theirs and (walkT - secs > FLY_SAVES) and secs or nil
	local pick = (hearth and hearth < (flyT or walkT)) and "hearth" or flyT and "fly" or "walk"
	-- (a teleport when it saves what the hearth must on the quickest other way: the hearth kept for later)
	if tele and tele + minSaves <= math.min(hearth or math.huge, flyT or math.huge, walkT) then pick = "teleport" end
	-- the choice shown sticks for this step: the other way only once it's SWITCH_SECS quicker, or this one can't be done
	-- (2026-12-04: "Fly to The Barrens" and "Hearth to The Crossroads" three seconds apart at the flight master)
	-- (a teleport shown sticks as that city's, not as the next one's: landed in Ironforge, "Teleport to Stormwind" and back
	-- again. 2026-12-24, the play review)
	if chosen and chosen.kind == "teleport" and chosen.tp ~= teleTp then chosen = nil end
	pick = ns.TravelPick(placeKey(target), pick, { hearth = hearth, fly = flyT, walk = walkT, teleport = tele })
	chosen.tp = teleTp
	if pick == "teleport" then
		local s = teleStep(teleTp, whyLine("teleport", c))
		if s then out[#out + 1] = s end
		return out
	end
	if pick == "hearth" then
		local s = special("hearth", "hearth", "Hearth to " .. (home.name or "your inn"), nil, whyLine("hearth", c), HEARTHSTONE)
		if s then s.special.to = homeTo(home); out[#out + 1] = s end
		return out
	end
	if pick == "fly" then
		local s = flyStep(mine, theirs, whyLine("fly", c))
		if s then out[#out + 1] = s end
		return out
	end
	-- (said when another way came close: within WHY_NEAR seconds or half the walk; a hearth three times the walk isn't news)
	local alt = math.min(c.fly or math.huge, c.hearth or math.huge, c.boat or math.huge, c.teleport or math.huge)
	if alt < walkT + math.max(WHY_NEAR, walkT / 2) then walkWhy = whyLine("walk", c) end
	return out
end

-- seconds to a place by a boat or zeppelin, roughly (one on this continent too: Undercity to Grom'gol): straight lines to
-- the dock and on from where it lands; or by your hearth when it's ready and your inn is over there. nil: no way we know.
-- (Trainers.lua: which trainer or vendor is the quickest to get to)
function ns.TravelSeaSecs(w)
	local me, tc, pc = myPoint(), ns.WorldPos(w), ns.PlayerWorld and ns.PlayerWorld()
	if not (me and tc and pc) then return nil end
	local known, spd, best = knownMasters(), pace(), nil
	for _, tr in ipairs(TRANSPORT) do
		local d = (tr.side == "B" or tr.side == side()) and dockOf(tr)
		if d and d.fc == pc and d.tc == tc then
			local a, b = quickest(me, d.from, known, true, spd), quickest(d.to, w, known, true, spd)
			if a and b and (not best or a + BOAT_SECS + b < best) then best = a + BOAT_SECS + b end
		end
	end
	local home = store().home
	if home and hearthLeft() == 0 and ns.WorldPos(home) == tc then
		local b = quickest(home, w, known, true, spd)
		if b and (not best or HEARTH_SECS + b < best) then best = HEARTH_SECS + b end
	end
	return best
end

-- The way to a place the box's tab sends you to in another city (ns.TabStep's fourth): the guide's own travel for it, as
-- a step, { st, special }, or nil: on foot from here. Its choices are its own, so the leveling route's beside it aren't
-- upset (chosen, crossing), and it's worked out again every LEG_AGAIN seconds, not at each redraw; on a flight it stays
local LEG_AGAIN, WAYS = 4, { fly = true, boat = true, hearth = true, teleport = true }
local tab = {}
local function noSlice() end
function ns.TravelLeg(t)
	local key, now = placeKey(t), GetTime and GetTime() or 0
	if tab.key == key and (now - tab.at < LEG_AGAIN and now >= tab.at or UnitOnTaxi and UnitOnTaxi("player")) then return tab.leg end
	if tab.key ~= key then tab = { key = key } end
	tab.at = now
	local was = { chosen, crossing, walkWhy, ns.GuideSlice }
	chosen, crossing, ns.GuideSlice = tab.chosen, tab.crossing, noSlice   -- (never a guide pass's yield in here)
	local ok, steps = pcall(ns.TravelSteps, t)
	tab.chosen, tab.crossing = chosen, crossing
	chosen, crossing, walkWhy, ns.GuideSlice = was[1], was[2], was[3], was[4]
	if not ok then
		if ns.PathReportOnce then ns.PathReportOnce("the way to a trainer (Travel.lua)", steps) end
		steps = nil
	end
	local s = steps and steps[#steps]
	tab.leg = s and WAYS[s.st.k] and s or nil
	return tab.leg
end
-- the tab's travel step now, if it has one, and the tab's row it's for
function ns.TabLeg()
	local t, _, _, far, row = ns.TabStep()
	if t and far then return ns.TravelLeg(t), row end
end

-- the travel choice for a step's place: the one worked out now, unless another was shown for the same place, can still
-- be done, and this one isn't SWITCH_SECS quicker (cost: seconds each way takes, nil where it can't be done)
function ns.TravelPick(key, pick, cost)
	local was = chosen and chosen.key == key and chosen.kind or nil
	if was and was ~= pick and cost[was] and cost[pick] and cost[pick] > cost[was] - SWITCH_SECS then pick = was end
	chosen = { key = key, kind = pick }
	if pick ~= "walk" then
		if not leaving[key] then
			leavingN = leavingN + 1
			if leavingN > 32 then leaving, leavingN = {}, 1 end
		end
		leaving[key] = GetTime and GetTime() or 0
	end
	return pick
end
-- were you sent off to w by a flight or your hearth lately (LEAVE_FOR seconds)? GuideOrder's hand-ins close by come first
-- before such a trip (2026-12-05 in game, the owner: the hearth offered with a hand-in 200 yd off: "would make more
-- sense to hand it in ... and then hearth"); with the travel clock a flight or the hearth can be for a step nearer
-- than its 1,500 yd (HEARTH_FAR), so it asks this too. Remembered by the step's place: with the hand-in first, travel
-- is worked out for the hand-in, and the trip after it is still the one you're leaving on
function ns.TravelLeaves(w)
	local at = w and leaving[placeKey(w)]
	return at ~= nil and (GetTime and GetTime() or 0) - at <= LEAVE_FOR
end

-- the route ahead as places and when you'd reach them (seconds from now): Guide.lua leaves its order in ns.guideOrder
-- before it asks for travel. Walking at your pace between them, a quest's objectives its own minutes (or 5), a talk 10 s
local function upcoming(maxSecs, maxSteps)
	local out, secs, prev = {}, 0, myPoint()
	local spd = pace()
	for _, t in ipairs(ns.guideOrder or {}) do
		if #out >= (maxSteps or UPCOMING_STEPS) or secs > maxSecs then break end
		if not t.special and t.st and t.st.q and (t.st.k == "a" or t.st.k == "c" or t.st.k == "t") then
			local w = t.where
			-- (where the giver or the hand-in is, without the step's words: GuideText gives an objective step none, and
			-- its words were all the work; 2026-12-05, the inn's look ahead, the speed check)
			if not w and t.st.k ~= "c" and ns.GuideWhere then w = ns.GuideWhere(t.st, nil) end
			if w and w.x then
				local d = prev and between(prev, w)
				local Q = t.st.k == "c" and ns.Quest and ns.Quest(t.st.q)
				secs = secs + (d and d / spd or 0) + (t.st.k == "c" and ((Q and Q.mins or 5) * 60) or 10)
				out[#out + 1] = { k = t.st.k, w = w, at = secs }
				prev = w
			end
		end
	end
	return out
end
ns.GuideUpcoming = upcoming   -- (tests)

-- a better use for the hearth within the hour (its cooldown): a later step by home, come to from farther away, that it
-- would save more than SAVES_NOW plus HEARTH_SAVES on (the step after the next one on: the next is the one it's for now)
function ns.HearthBetterLater(home, known, savesNow)
	local ups = upcoming(HEARTH_CD)
	local spd = pace()
	for i = 2, #ups do
		local w, p = ups[i].w, ups[i - 1].w
		local hy = between(home, w)
		if hy and hy <= HUB_NEAR then
			local alt = quickest(p, w, known, true, spd) or ((between(p, w) or 0) / spd)
			if alt - (HEARTH_SECS + hy / spd) > savesNow + HEARTH_SAVES then return true end
		end
	end
	return false
end

-- an inn as a way back (2026-12-05 in game, the owner, bound at Camp Taurajo, then told the Crossroads, then flown to
-- Taurajo for one hand-in and told to bind there: "it needs to be a tactical usage"): the hearth's first use from a
-- place, along the route ahead (ups): a quest to take or hand in by it (BIND_NEAR), come to from TRIVIAL or more away,
-- that the hearth gets you to BIND_SAVES or more sooner than walking or flying would (and HEARTH_SAVES, as the hearth
-- step itself is offered: TravelSteps' clock), the stone ready by then (readyIn: seconds).
-- Seconds saved, and when (seconds from now: the step you'd hearth from)
-- Played to 60 (2026-12-05, warriors, the play-through): BIND_NEAR 250 missed the inns whose quest givers stand a little
-- off (Booty Bay, Hyjal); a trip's farthest step instead of the step before (the order changes as you go) bound more
-- and was hearthed from less; 2 h or 6 h ahead, a least saving of 0 or 2 min, all the same
local BIND_NEAR, BIND_SAVES, BIND_AHEAD, BIND_STEPS, BIND_LEFT = 600, 120, 2 * HEARTH_CD, 80, 8
local function hearthUse(p0, ups, known, readyIn, minSaves)
	local near = (ns.TravelTune or {}).bindNear or BIND_NEAR
	local spd = pace()
	local need = math.max(minSaves, HEARTH_SAVES)
	for i = 2, #ups do
		local u, w, p = ups[i], ups[i].w, ups[i - 1].w
		local hy = (u.k == "a" or u.k == "t") and ups[i - 1].at >= readyIn and between(p0, w)
		if hy and hy <= near then
			local far = between(p, w)
			local hearthT = HEARTH_SECS + hy / spd
			-- (the walk in a straight line is the most the other ways take here: under it by less than need, no hearth)
			if far and far >= TRIVIAL and far / spd - hearthT >= need then
				local saves = (quickest(p, w, known, true, spd) or far / spd) - hearthT
				if saves >= need then return saves, ups[i - 1].at end
			end
		end
	end
	return nil
end

-- is the inn your home already (by where the game put you when you bound)
local function isHome(home, inn)
	local imap = ns.qdb and ns.qdb.maps and ns.qdb.maps[inn.area]
	return home and home.map and home.map == imap and home.x and ((home.x - inn.x) ^ 2 + (home.y - inn.y) ^ 2) <= HOME_SAME ^ 2
end

-- make this inn your home only when the hearth back to it will be used (the default since 2026-12-05):
--   - you're at it (INN_NEAR): never a walk to another town's inn to bind
--   - the route ahead (BIND_AHEAD, BIND_STEPS) leaves it and comes back to quests by it from far off, and the hearth
--     then saves BIND_SAVES or more (hearthUse): the inn where your hand-ins are, not whichever one you pass
--   - your home's hearth comes first: not while the route has a use for it sooner, nor while it's never been used and
--     the route still has steps by it (HUB_NEAR); once you've left its area for good, it's free
-- (the play-through's comparisons, GF_TRAVEL_TUNE: bindNear, bindSaves, bindAhead, bindSteps; keep=use holds your home
-- only for a use the route has for it. The rule before, 12+ of the route's steps left here: the commit before this one)
local useMemo   -- { sig, step }
local function homeForUse(here, stepsLeftHere)
	-- (a trip out and back takes a few of the route's steps here, BIND_LEFT; and in the town you're bound to, nothing
	-- to look up: the inns' places are worked out once asked for, 27 KB, the memory test at a new character's login)
	if stepsLeftHere < BIND_LEFT then return nil end
	local bound = GetBindLocation and GetBindLocation()
	if bound and GetSubZoneText and bound == GetSubZoneText() then return nil end
	local inn, y
	if ns.NearestService then inn, y = ns.NearestService("inn") end
	if not (inn and y and y <= INN_NEAR and inn.area == here) then return nil end
	local home = homeOf()
	if isHome(home, inn) then return nil end
	-- (one answer while the route's next steps, the inn, your home and the stone are as they were: the guide asks on
	-- every pass; 2026-12-05, the speed check)
	local order = ns.guideOrder or {}
	local ready = hearthLeft()
	local sig = { tostring(inn.id), tostring(home), tostring(home and home.used), #order, math.floor(ready / 300) }
	for k = 1, math.min(#order, 6) do
		local t = order[k]
		local w = t.where
		sig[#sig + 1] = (t.st and ((t.st.k or "") .. (t.st.q or "")) or "-")
			.. (w and w.x and ("@" .. math.floor(w.x) .. "," .. math.floor(w.y or 0)) or "")
	end
	sig = table.concat(sig, ":")
	-- (a remembered step you've skipped since isn't given again: 2026-12-05 in game, the owner at Innkeeper Wiley: "Skipped
	-- making this inn my home... and it wont skip")
	if useMemo and useMemo.sig == sig then
		local s = useMemo.step
		if s and s.special and skipped(s.special.skipKey) then return nil end
		return s
	end
	local T = ns.TravelTune or {}
	local ups = upcoming(T.bindAhead or BIND_AHEAD, T.bindSteps or BIND_STEPS)
	local known = knownMasters()
	local minSaves = T.bindSaves or BIND_SAVES
	local step
	local saves, at = hearthUse(inn, ups, known, ready, minSaves)
	if saves then
		local hold = false
		if home and home.x then
			local hs, hat = hearthUse(home, ups, known, ready, minSaves)
			if hs and hat <= at then hold = true end   -- (home's use comes first)
			if not hold and not home.used and T.keep ~= "use" then
				for _, u in ipairs(ups) do
					local hy = between(home, u.w)
					if hy and hy <= HUB_NEAR then hold = true; break end   -- (not used yet, and the route's back by it)
				end
			end
		end
		if not hold then
			step = special("home", "home" .. here, "Make this inn your home", inn,
				string.format("You'll come back here later: hearthing saves ~%d min", math.floor(saves / 60 + 0.5)))
		end
	end
	useMemo = { sig = sig, step = step }
	return step
end

-- make this inn your home, when the hearth back to it will be used (homeForUse)
function ns.HomeStep(stepsLeftHere, here)
	if not (ns.db and ns.db.settings.guideTravel ~= false) or not here then return nil end
	return homeForUse(here, stepsLeftHere)
end

-- the guide's flight on your flight map, marked (2026-12-05 in game, the owner: "I know other addons highlight or point to
-- the right point on the map"): a gold ring round the flight point the step's flight lands at, while the map is open.
-- Both flight maps: the newer one's pins (FlightMapFrame, its node's name) and the older one's buttons (TaxiButtonN,
-- TaxiNodeName). Its own frame over the pin; nothing of the game's is changed
local flyMark
local function flyTarget()
	local st = ns.TabLeg() or ns.GuidePlan and ns.GuidePlan().steps[1]   -- (the plan as it is, never a pass of its own: 2026-12-18's Details > Speed, a whole pass in one frame)
	local sp = st and st.special
	return sp and st.st and st.st.k == "fly" and sp.to and sp.to.node or nil
end
local function markOn(pin)
	if not flyMark then
		flyMark = CreateFrame("Frame", "GoldfangFlyMark", UIParent)
		flyMark:SetSize(34, 34)
		flyMark:EnableMouse(false)
		local ring = flyMark:CreateTexture(nil, "OVERLAY")
		ring:SetAllPoints()
		ring:SetTexture("Interface\\CHARACTERFRAME\\TempPortraitAlphaMask")
		ring:SetVertexColor(1, 0.82, 0, 0.45)
		flyMark.ring = ring
		local label = flyMark:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		label:SetPoint("TOP", flyMark, "BOTTOM", 0, -1)
		label:SetText("Goldfang")
		flyMark.label = label
		if flyMark.CreateAnimationGroup then   -- (a slow pulse, to catch the eye)
			local ag = flyMark:CreateAnimationGroup()
			ag:SetLooping("BOUNCE")
			local a = ag:CreateAnimation("Alpha")
			if a then a:SetFromAlpha(1); a:SetToAlpha(0.35); a:SetDuration(0.7) end
			flyMark.pulse = ag
		end
	end
	flyMark:SetParent(pin:GetParent() or UIParent)
	flyMark:SetFrameStrata(pin.GetFrameStrata and pin:GetFrameStrata() or "HIGH")
	flyMark:SetFrameLevel((pin.GetFrameLevel and pin:GetFrameLevel() or 1) + 5)
	flyMark:ClearAllPoints()
	flyMark:SetPoint("CENTER", pin, "CENTER", 0, 0)
	flyMark:Show()
	if flyMark.pulse then flyMark.pulse:Play() end
	return true
end
function ns.MarkFlight()
	if flyMark then flyMark:Hide() end
	local node = flyTarget()
	if not node then return false end
	local fmf = _G.FlightMapFrame
	if fmf and fmf.EnumeratePinsByTemplate and fmf.IsShown and fmf:IsShown() then
		for pin in fmf:EnumeratePinsByTemplate("FlightMap_FlightPointPinTemplate") do
			local d = pin.taxiNodeData
			if d and d.name == node then return markOn(pin) end
		end
	end
	for i = 1, (NumTaxiNodes and NumTaxiNodes() or 0) do
		local b = _G["TaxiButton" .. i]
		if b and TaxiNodeName and TaxiNodeName(i) == node then return markOn(b) end
	end
	return false
end

-- a flight timed, takeoff to landing (2026-12-05: the game gives no flight times; Learn.lua keeps yours): where you took
-- off (the flight master whose flight map you opened), when (TakeTaxiNode: your click on the map), and where you landed
-- (the flight master by you when the game gives you control back)
local taxiFrom, flight
local function tookOff()
	if taxiFrom then flight = { from = taxiFrom, at = GetTime and GetTime() or 0 } end
end
if hooksecurefunc and TakeTaxiNode then pcall(hooksecurefunc, "TakeTaxiNode", tookOff) end
local function landed()
	if not flight or (UnitOnTaxi and UnitOnTaxi("player")) then return end
	local secs = (GetTime and GetTime() or 0) - flight.at
	local fm, y = nearestFM(myPoint(), nil)
	if fm and y and y <= FP_NEAR and fm.id ~= flight.from and ns.LearnFlightTime then ns.LearnFlightTime(flight.from, fm.id, secs) end
	flight = nil
end
ns.TravelTookOff, ns.TravelLanded = tookOff, landed   -- (tests)

-- what the game shows Goldfang: the flight map (known flight paths), your inn (where you set it)
local f = CreateFrame("Frame")
for _, e in ipairs({ "TAXIMAP_OPENED", "TAXIMAP_CLOSED", "GOSSIP_SHOW", "HEARTHSTONE_BOUND", "PLAYER_CONTROL_GAINED" }) do
	pcall(f.RegisterEvent, f, e)
end
pcall(f.RegisterUnitEvent or f.RegisterEvent, f, "UNIT_SPELLCAST_SUCCEEDED", "player")
f:SetScript("OnEvent", function(_, event, unit, _, spellID)
	if not ns.db then return end
	if event == "PLAYER_CONTROL_GAINED" then landed(); return end
	local t = store()
	if event == "TAXIMAP_CLOSED" then
		if flyMark then flyMark:Hide() end
		return
	end
	if event == "UNIT_SPELLCAST_SUCCEEDED" then   -- (your hearth: when, for hearthLeft above)
		if unit == "player" and spellID == HEARTH_SPELL then
			t.hearthAt = time and time() or nil
			if t.home then t.home.used = (t.home.used or 0) + 1 end   -- (its hearth has had its use: homeForUse)
			if ns.GuideRedo then ns.GuideRedo() end   -- (a frame at a time, the steps on show meanwhile: Guide.lua)
		end
		return
	end
	-- talking to a flight master teaches you his flight path: on Forever he says his piece first ("I need a ride."), and
	-- the flight map only opens if you ask (2026-11-25 in game, the owner, at Devrak in the Crossroads: "I picked up the
	-- flight path, but the addon still says I need to pick it up")
	if event == "GOSSIP_SHOW" then
		local id, kind = ns.UnitNpcID("npc")
		if kind ~= "Creature" then id = nil end
		local fm = false
		for _, o in ipairs(id and flightMasters() or {}) do if o.id == id then fm = true; break end end
		if not fm or t.fp[id] then return end
		nodeCache = {}
		ns.LearnFlight(id)
	elseif event == "TAXIMAP_OPENED" then
		nodeCache = {}   -- (talking to one teaches you it: ask the game again)
		local id = ns.UnitNpcID("npc")
		local new = id and not t.fp[id]
		ns.LearnFlight(id)
		taxiFrom = id
		for i = 1, (NumTaxiNodes and NumTaxiNodes() or 0) do
			local kind = TaxiNodeGetType and TaxiNodeGetType(i)
			local name = TaxiNodeName and TaxiNodeName(i)
			if name and (kind == "REACHABLE" or kind == "CURRENT") and not t.nodes[name] then
				t.nodes[name] = true
				new = true
			end
		end
		-- (the newer map lays its pins out after it opens: marked now, and again a moment later)
		pcall(ns.MarkFlight)
		if C_Timer and C_Timer.After then C_Timer.After(0.2, function() pcall(ns.MarkFlight) end) end
		-- the steps worked out again only when the flight map taught Goldfang something (2026-12-07 in game, the owner
		-- at Devrak: "stutter when talking to flightmaster", Details > Speed's "Guide: TAXIMAP_OPENED" 48.1 ms: every
		-- open threw the steps away and worked them all out again at once, with nothing new)
		if not new then return end
	else
		local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
		local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
		if pos then
			local x, y = pos:GetXY()
			t.home = { map = mapID, x = x * 100, y = y * 100, name = GetBindLocation and GetBindLocation() or nil }
			-- the area too (for "home is here"): the guide's own map lookup
			t.home.area = ns.AreaOfMap and ns.AreaOfMap(mapID) or nil
			if not t.home.area then
				for a, m in pairs(ns.qdb and ns.qdb.maps or {}) do if m == mapID then t.home.area = t.home.area or a end end
			end
		end
	end
	if ns.GuideRedo then ns.GuideRedo() end   -- (a frame at a time, the steps on show meanwhile: Guide.lua)
end)
