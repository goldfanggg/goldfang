-- Goldfang map and minimap pins (2026-11-15: the owner asked for quest help in the app), from Goldfang's own quest
-- database (Quests.lua): where your open objectives are (mobs, objects, item drops), who to hand finished quests in to,
-- and quest givers you can pick up from where you are. Pins are plain frames over the world map's canvas and on the
-- minimap; nothing of Blizzard's is replaced or written. Settings: Map pins, Minimap pins.
local _, ns = ...

local ICON = {
	avail = "Interface\\GossipFrame\\AvailableQuestIcon",
	turnin = "Interface\\GossipFrame\\ActiveQuestIcon",
	obj = "Interface\\COMMON\\Indicator-Yellow",
}
local SIZE = { avail = 14, turnin = 14, obj = 10 }
-- minimap diameter in yards by zoom level (as the client draws it)
local OUTDOOR = { [0] = 466 + 2 / 3, 400, 333 + 1 / 3, 266 + 2 / 3, 200, 133 + 1 / 3 }
local INDOOR = { [0] = 300, 240, 180, 120, 80, 50 }

local pins = {}        -- {area, x, y, kind, title, sub}
local dirty = true
-- (the quest log's version the pins were built from, and whether anything but the log's updates asked for a rebuild:
-- a log update that changed nothing in it builds nothing. 2026-12-06, the owner's profiler at 23 in the Barrens,
-- "getting stutters": every quest log update rebuilt every pin, ~5 ms, at most every REBUILD_GAP)
local builtVersion, otherDirty = nil, true

local function uiMap(area) return ns.qdb and ns.qdb.maps and ns.qdb.maps[area] end

local function add(out, kind, x, title, sub, zoneHint)
	for area, pts in pairs(x and x.spawns or {}) do
		if not zoneHint or area == zoneHint or kind ~= "obj" then
			for k = 1, #pts, 2 do
				out[#out + 1] = { area = area, x = pts[k], y = pts[k + 1], kind = kind, title = title, sub = sub }
			end
		end
	end
end

-- who or what gives a quest or takes it: its first NPC, else its first object (a wanted poster, a grave)
local function whoOf(s) return s and ((s[1] and s[1][1] and ns.QNpc(s[1][1])) or (s[2] and s[2][1] and ns.QObject(s[2][1]))) or nil end

-- every pin to draw, from your quest log and what you can pick up here
function ns.BuildPins()
	local out = {}
	if not (ns.qdb and ns.Quest) then return out end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local q = ns.Quest(e.id)
		local from = #out
		if q then
			-- (a delivery too: nothing to do, so the game never calls it complete. 2026-12-22, a review)
			if e.complete or (ns.ReadyToHandIn and ns.ReadyToHandIn(e)) then
				local n = whoOf(q.finish)
				add(out, "turnin", n, e.title, "Hand in to " .. (n and n.name or "?"))
			else
				-- (each open objective's mob or item by place in the log or by name, ns.ObjectiveTargets: a German log's
				-- names are never the data's, and a quest with one objective done lost every pin; 2026-11-30)
				local open, openKeys, doneKeys = {}, {}, {}
				local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(q, e.objectives) or {}
				-- (an open objective it can't tell on a client not in English: every pin of the quest, never too few)
				local unknown, english = false, ns.EnglishClient()
				for i, o in ipairs(e.objectives) do
					if not o.done then
						open[#open + 1] = o.text or ""
						if tg[i] then openKeys[tg[i].key] = true elseif not english then unknown = true end
					elseif tg[i] then doneKeys[tg[i].key] = true end
				end
				local function wanted(key, name)
					if #open == 0 then return false end
					if openKeys[key] then return true end
					for _, t in ipairs(open) do if name and t:find(name, 1, true) then return true end end
					return #e.objectives == 0
				end
				for _, nid in ipairs(q.obj and q.obj[1] or {}) do
					local n = ns.QNpc(nid)
					if n and (wanted("n" .. nid, n.name) or #open == #e.objectives or unknown) then add(out, "obj", n, e.title, n.name) end
				end
				for _, oid in ipairs(q.obj and q.obj[2] or {}) do
					local o = ns.QObject(oid)
					if o and not doneKeys["o" .. oid] then add(out, "obj", o, e.title, o.name) end
				end
				for _, iid in ipairs(q.obj and q.obj[3] or {}) do
					local it = ns.QItem(iid)
					if it and (wanted("i" .. iid, it.name) or #open == #e.objectives or unknown) then
						for k, nid in ipairs(it.npcs or {}) do
							if k > 3 then break end
							local n = ns.QNpc(nid)
							if n then add(out, "obj", n, e.title, (it.name or "?") .. " from " .. n.name) end
						end
						for k, oid in ipairs(it.objects or {}) do
							if k > 2 then break end
							local o = ns.QObject(oid)
							if o then add(out, "obj", o, e.title, (it.name or "?") .. " from " .. o.name) end
						end
					end
				end
			end
		end
		for i = from + 1, #out do out[i].q = e.id end   -- (whose pin: the minimap shows the current step's alone)
	end
	local zone = ns.CurrentZone() or ""
	local here = ns.AvailableQuests and ns.AvailableQuests(UnitLevel("player") or 1, zone) or {}
	for _, q in ipairs(here) do
		local n = whoOf(q.start)
		if n then add(out, "avail", n, q.name, "From " .. n.name .. string.format(" (level %s)", q.lvl or "?")) end
	end
	return out
end

local function tip(self)
	local p = self.pin
	if not p then return end
	GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
	GameTooltip:AddLine(p.title or "", 1, 0.82, 0)
	if p.sub then GameTooltip:AddLine(p.sub, 0.9, 0.9, 0.9, true) end
	GameTooltip:Show()
end

local function newPin(parent, pool)
	local f = CreateFrame("Frame", nil, parent)
	f.tex = f:CreateTexture(nil, "OVERLAY")
	f.tex:SetAllPoints()
	f:EnableMouse(true)
	f:SetScript("OnEnter", tip)
	f:SetScript("OnLeave", function() GameTooltip:Hide() end)
	pool[#pool + 1] = f
	return f
end

-- the minimap's quest spots (2026-12-05 in game, the owner: "The mini map dots is weird and confusing": every quest's
-- spots in the log's yellow, beside the route's yellow dots): a small orange dot, the current step's quests alone
local MINI_OBJ, MINI_OBJ_SIZE = "Interface\\CHARACTERFRAME\\TempPortraitAlphaMask", 7
local MINI_OBJ_COLOR = { 1, 0.5, 0.12, 0.9 }

local function place(f, p, size, mini)
	f.pin = p
	if mini and p.kind == "obj" then
		f.tex:SetTexture(MINI_OBJ)
		f.tex:SetVertexColor(MINI_OBJ_COLOR[1], MINI_OBJ_COLOR[2], MINI_OBJ_COLOR[3], MINI_OBJ_COLOR[4])
		size = MINI_OBJ_SIZE
	else
		f.tex:SetTexture(ICON[p.kind])
		f.tex:SetVertexColor(1, 1, 1, 1)
	end
	f:SetSize(size, size)
	f:SetFrameLevel((p.kind == "obj" and 2000) or 2010)
	f:Show()
end

-- ---------------------------------------------------------------- the guide on the world map (release plan 8c)
-- the route ahead as a line from you through the next steps, numbered, and the current step's objective spawns shaded
-- (where to quest, not just a dot)
local ROUTE_STEPS = 8
local MAX_SEGMENTS = 300   -- line pieces on the map, at most (a walked leg is a few to a few dozen)
local SHADE = "Interface\\CHARACTERFRAME\\TempPortraitAlphaMask"   -- a soft white disc
local SPOTS_PLAIN = 6   -- a step's objective places this few or fewer (a named mob's, a few chests): marked plainly
local lines, marks, shades, unders = {}, {}, {}, {}

-- the next steps on this map: its own, and (2026-12-03, the owner: "sometimes its just pieces or not at all") any on
-- another map that falls inside it, where it is on this one (a city's on its zone, the next zone's on a continent)
-- (the step you're on off this map, within OFF_MAP of its size past an edge: there too, off = true, so the line from you
-- heads for it, the arrow's way, out over the edge. 2026-12-12 in game, the owner in north Silverpine, the step Krusk at
-- Tarren Mill in Hillsbrad, off the Silverpine map: the line from you ran to the first step on it, one at the Sepulcher
-- for after, while the guide and the arrow walked you to Krusk: "the map doesn't align with what the guide is telling me")
local OFF_MAP = 1
-- (the way stops where you leave this map: at the first step it can't place on it, and after a flight, a boat, a
-- teleport or your hearth, where you leave the ground. 2026-12-15 in game, the owner with class quests first: the guide
-- said Fly to Orgrimmar for The Windwatcher in Alterac, and the map's line ran from the flight master to the route's
-- Thousand Needles stop for after it, the steps in the Eastern Kingdoms between left out: "Create the route, all guides
-- and maps follow that guide")
local LEAVES = { fly = true, boat = true, teleport = true, hearth = true }
-- (2026-12-16, the guide review's stage 5, flights on the map: the map showed the line stopping at the flight master,
-- the rest of the journey left out. Now a flight or a boat goes on as a dashed line from where you board to where it
-- lands (Travel.lua's special.to), a hearth or a teleport goes on from where it lands with no line across, and the steps
-- after are drawn on from there while they're on this map. A landing off this map: a flight's or a boat's dashed line
-- heads out over the edge to it, OFF_MAP as the step you're on, and the way stops there, as it does where the game
-- can't place it or it's on another continent)
local RIDES = { fly = true, boat = true }
local function landingOn(mapID, to, margin)
	if (to.map or uiMap(to.area)) == mapID then return to.x, to.y end
	if ns.WorldPos and ns.MapPosOfWorld then
		local c, wn, ww = ns.WorldPos(to)
		if c then return ns.MapPosOfWorld(mapID, c, wn, ww, margin) end
	end
	return nil
end
function ns.GuideMapPoints(mapID)
	local out = {}
	if not (ns.GuideStepsCached and ns.GuideOn and ns.GuideOn()) then return out end
	for i, s in ipairs(ns.GuideStepsCached(ROUTE_STEPS)) do   -- (never a pass of its own: 2026-12-04, the stutter)
		local w = s.mapWhere or s.where   -- (a later step's from the step before it: Guide.lua's chainSpots)
		local k = s.st and s.st.k
		local to = LEAVES[k] and s.special and s.special.to or nil
		if w then
			local x, y, off = nil, nil, nil
			if (w.map or uiMap(w.area)) == mapID then
				x, y = w.x, w.y
			elseif ns.WorldPos and ns.MapPosOfWorld then
				local c, wn, ww = ns.WorldPos(w)
				if c then x, y = ns.MapPosOfWorld(mapID, c, wn, ww, i == 1 and OFF_MAP or nil) end
				off = x and (x < 0 or x > 100 or y < 0 or y > 100) or nil
			end
			if not x then break end   -- (it's somewhere else first: the steps after it come after that)
			out[#out + 1] = { n = i, x = x, y = y, title = s.title, inside = (w.map or uiMap(w.area)) == mapID and w.inside or nil,
				where = w, off = off }
			if off then break end
		end
		if LEAVES[k] then
			-- (where it lands: land = no step mark there; ride = the dashed line to it from where you board)
			local ride = RIDES[k] and w and true or nil
			local lx, ly = nil, nil
			if to and to.x then lx, ly = landingOn(mapID, to, ride and OFF_MAP or nil) end
			if not lx then break end
			local loff = (lx < 0 or lx > 100 or ly < 0 or ly > 100) or nil
			out[#out + 1] = { n = i, x = lx, y = ly, title = s.title, where = to, land = true, ride = ride, off = loff }
			if loff then break end
		end
	end
	return out
end

-- where you are on this map (percent), or nil: the game's own, else your world position on it (in a city, its zone's
-- map; 2026-12-03: the line started at a step, not at you)
local function youAt(mapID)
	local pos = mapID and C_Map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if pos then
		local x, y = pos:GetXY()
		if x and y and (x > 0 or y > 0) then return x * 100, y * 100 end
	end
	if ns.PlayerWorld and ns.MapPosOfWorld then
		local c, wn, ww = ns.PlayerWorld()
		if c then return ns.MapPosOfWorld(mapID, c, wn, ww) end
	end
	return nil
end

-- a leg on foot, as the arrow goes (2026-12-03, the owner: "they are also point to point but the arrow is pointing to a
-- path, shouldn't these lines follow that path?"): where you haven't walked it (Paths.lua's learned way), the walking
-- map's (Walk.lua: WoW Forever's own terrain) when the walk is WALK_OVER times the straight line or more, as the arrow's
-- (Arrow.lua's ROUND_OVER). Worked out a frame at a time, one leg after another (the line straight till it's done, then
-- drawn again); kept by the leg's ends. The line, or nil (straight), and true while it's being worked out
-- (and when the straight line can't be walked, a ridge or a cliff across it, however little longer the way round is:
-- Walk.lua's WalkLineOpen, 2026-12-05; WALK_MAX was 3,000, the Barrens to Sun Rock drawn straight over the hills)
-- (kept by its ends' WALK_CELL-yard squares: 50 before 2026-12-24, and in a city two people in one square, a wall between
-- them, had one line for both, as the arrow did)
local WALK_OVER, WALK_MIN, WALK_MAX, WALK_CELL, WALK_KEEP = 1.25, 120, 6000, 10, 64
local walkLegs, walkN, walkStale = {}, 0, false
local function walkLeg(mapID, a, b)
	if not (ns.WalkPath and ns.WalkLater and ns.WalkBusy and ns.WorldOf and ns.MapPosOfWorld) then return nil end
	local ca, an, aw = ns.WorldOf(mapID, a.x / 100, a.y / 100)
	local cb, bn, bw = ns.WorldOf(mapID, b.x / 100, b.y / 100)
	if not (ca and cb) or ca ~= cb then return nil end
	local straight = math.sqrt((an - bn) ^ 2 + (aw - bw) ^ 2)
	local camp = ns.CampAcross and ns.CampAcross(ca, an, aw, bn, bw, mapID) or nil
	if straight < WALK_MIN and not camp or straight > WALK_MAX then return nil end
	local f = math.floor
	local key = string.format("%d:%d:%d:%d:%d:%d", ca, f(an / WALK_CELL), f(aw / WALK_CELL), f(bn / WALK_CELL), f(bw / WALK_CELL),
		UnitLevel and UnitLevel("player") or 0)   -- (the camps well over you: by your level)
	local c = walkLegs[key]
	if c == nil then
		if not ns.WalkBusy("map") then
			ns.WalkLater("map", function()
				return ns.CampWay(ns.WalkPath, ca, an, aw, bn, bw, mapID)
			end, function(path, len)
				if walkN >= WALK_KEEP then walkLegs, walkN = {}, 0 end
				walkN = walkN + 1
				local blocked = camp or path and ns.CampAcross and ns.CampAcross(ca, an, aw, bn, bw, mapID) or path and ns.WalkLineOpen and ns.WalkLineOpen(ca, an, aw, bn, bw) == false
				walkLegs[key] = (path and len and (len >= straight * WALK_OVER or blocked)) and path or false
				walkStale = true   -- (drawn again with it: the ticker below)
			end)
		end
		return nil, true
	end
	if not c then return nil end
	-- (every point: they're where the way bends, Walk.lua's smooth way; one left out would cut its corner. Was every
	-- cell, one in WALK_POINTS of them drawn)
	local out = { { x = a.x, y = a.y } }
	for i = 2, #c - 1 do
		local x, y = ns.MapPosOfWorld(mapID, ca, c[i][1], c[i][2], 0.5)
		if x then out[#out + 1] = { x = x, y = y } end
	end
	out[#out + 1] = { x = b.x, y = b.y }
	return out
end
local found = 0   -- (how many of the arrow's searches from you have finished)
ns.WayFound = function() walkStale = true; found = found + 1 end   -- (the arrow's search from you found its way: Arrow.lua)
-- the guide's steps changed (Guide.lua's GuideChanged: a pass ended, a skip, a setting): the open world map's way is
-- drawn again with them. 2026-12-06 in game, the owner at Camp Taurajo, the world map open beside the quest log: "theres
-- no line on the big map to my current mini map location but there's a later line". A hand-in or an accept redrew the
-- map at once (its own quest events, below), with the steps on show while the guide worked the new ones out a second
-- later, a frame at a time; nothing drew it again when they came (only walking on 0.3 of the map or a walk found), so
-- it kept the old way, its leg from you to a step already done, while the minimap (drawn a few times a second) had the
-- new one
local stepsStale = false
ns.GuideMapStale = function() stepsStale = true end

-- ---------------------------------------------------------------- the way: one for the map, the minimap and the arrow
-- (2026-12-04, the owner: "why arent the minimap, main map, arrow, and route all not using the same path? surely they
-- dont need to draw so much?": the map, the minimap and the arrow each worked out the way from you, on their own clocks,
-- and the lines went through camps the arrow went round). Each leg is worked out once, in the arrow's order (the learned
-- way and the ways in and out, Paths.lua; round a camp well over you, Danger.lua; else on foot by the walking map,
-- Walk.lua), kept WAY_FOR seconds while its ends stay put, and both maps draw it; the leg from you is the arrow's own
-- search (ns.WayTerrain), worked out again once you've gone WAY_MOVE yards or the next step moved
local WAY_MOVE, WAY_KEEP, WAY_FOR, CAMPS_ROUND = 15, 48, 30, 3
local legKeep, legN = {}, 0
-- mapID -> { line, yx, yy, first, at, pending, found }: the leg from you; a straight one while the arrow's search is
-- running is kept till it finishes (WAY_WAIT seconds at most; 2026-12-04, measuring: a long search ran for a few dozen
-- frames, and the leg was worked out again each of them)
local yourLeg = {}
local WAY_WAIT = 1
-- a straight leg outdoors round any camp well over you on it, as the arrow goes: { a, round..., b } or nil
local function roundCamps(mapID, a, b)
	if not ns.DangerVia then return nil end
	local out, from = { a }, a
	for _ = 1, CAMPS_ROUND do
		local d = ns.DangerVia(mapID, from.x, from.y, b.x, b.y)
		if not d or (math.abs(d.x - from.x) < 0.05 and math.abs(d.y - from.y) < 0.05) then break end
		from = { x = d.x, y = d.y }
		out[#out + 1] = from
	end
	if #out == 1 then return nil end
	out[#out + 1] = b
	return out
end
-- a leg between two points on the map (percent; ain: a is indoors): the line, and true while it's being worked out
-- (a walked route not searched yet: searched a frame at a time, the straight line meanwhile, and drawn again once it's
-- found, ns.WayFound; 2026-12-05, the owner's profiler while questing: each leg searched at once when the steps moved)
local function wayLeg(mapID, a, b, ain)
	local line, searching
	if ns.PathLeg then line, searching = ns.PathLeg(mapID, a.x, a.y, ain, b.x, b.y, b.inside, ns.WayFound) end
	line = line or { { x = a.x, y = a.y }, b }
	if searching then return line, true end
	if #line > 2 or ain or b.inside then return line, false end
	local cont = ns.WorldOf and ns.WorldOf(mapID, a.x / 100, a.y / 100)
	local round = not (cont and ns.WalkHasMap and ns.WalkHasMap(cont)) and roundCamps(mapID, line[1], b)
	if round then return round, false end   -- (with a walking map, its search goes round the camps: walkLeg)
	local walk, pending = walkLeg(mapID, a, b)
	return walk or line, pending
end
local function keptLeg(mapID, a, b)
	local now = GetTime and GetTime() or 0
	local key = string.format("%d:%.2f:%.2f:%s:%.2f:%.2f:%s:%d", mapID, a.x, a.y, a.inside and "i" or "", b.x, b.y,
		b.inside and "i" or "", UnitLevel and UnitLevel("player") or 0)   -- (the camps well over you: by your level)
	local k = legKeep[key]
	if k and now - k.at < WAY_FOR then return k.line, false end
	local line, pending = wayLeg(mapID, a, b, a.inside)
	if not pending then
		if not k then
			if legN >= WAY_KEEP then legKeep, legN = {}, 0 end
			legN = legN + 1
		end
		legKeep[key] = { line = line, at = now }
	end
	return line, pending
end
-- the arrow's walk from you (world yards) on this map, from where it passes nearest you (its piece nearest you: the
-- way's points are where it bends, Walk.lua's smooth way, so one can be far off while you're on the line between)
local function terrainLine(mapID, c, you, p)
	local _, pn, pw = ns.PlayerWorld()
	local path = c.path
	local bk = ns.WayPiece and ns.WayPiece(c, pn, pw) or 1
	local out = { you }
	for i = bk + 1, #path - 1 do   -- (every bend, as walkLeg's)
		local x, y = ns.MapPosOfWorld(mapID, c.cont, path[i][1], path[i][2], 0.5)
		if x then out[#out + 1] = { x = x, y = y } end
	end
	out[#out + 1] = { x = p.x, y = p.y }
	return out
end
-- a point of any map (the arrow's are on the map you're on) on this one, percent, or nil
local function onThisMap(mapID, pt)
	if pt.map == mapID or (not pt.map and pt.area and uiMap(pt.area) == mapID) then return pt.x, pt.y end
	if pt.world and ns.MapPosOfWorld then return ns.MapPosOfWorld(mapID, pt.world[1], pt.world[2], pt.world[3], 0.5) end
	if ns.WorldPos and ns.MapPosOfWorld then
		local c, n, w = ns.WorldPos(pt)
		if c then return ns.MapPosOfWorld(mapID, c, n, w, 0.5) end
	end
	return nil
end
-- the leg from you: the arrow's own way (Arrow.lua's ns.WayFromYou), drawn (2026-12-16, the guide review's stage 3,
-- the owner: "start the shared path builder"). The map worked out its own: doors and learned routes by rules of its
-- own (indoors, the learning setting, a door farther than the step), camps on a straight line only, then the terrain;
-- so it drew a straight line while the arrow went the way around, and a learned route through a camp the arrow went
-- round. Now: the arrow's door, learned route, camp or way around, and on from there to the step by the later legs'
-- rules (keptLeg); straight where the arrow goes straight
-- (returns the line; true while it's being worked out; and true when it's the arrow's walk round)
local function arrowLeg(mapID, yx, yy, p)
	local you = { x = yx, y = yy }
	local via, aimAt = ns.WayFromYou(p.where)
	local kind = via and via.kind
	if kind and via.world then   -- (the walking map's: round a cliff, or a camp)
		local c = ns.WayTerrain and ns.WayTerrain(aimAt)
		if c then return terrainLine(mapID, c, you, p), false, true end
	elseif kind == "route" and ns.PathLine and (via.map == mapID) then
		local line, _, searching = ns.PathLine(mapID, yx, yy, p.x, p.y, ns.WayFound)
		return line, searching == true
	elseif kind then   -- (a door out or in, a camp gone round, or a learned route on another map: to it, then on)
		local vx, vy = onThisMap(mapID, via)
		if vx then
			local v = { x = vx, y = vy, inside = (kind == "door" and via.into) and true or nil }
			local rest, pending = keptLeg(mapID, v, p)
			local out = { you }
			for i = 1, #rest do out[#out + 1] = rest[i] end
			return out, pending
		end
	end
	-- straight, as the arrow: by a walked route's point when it aims at one; and while the arrow's way round is still
	-- being searched, drawn again once it's found
	-- (one who walks a route: to the point of it the arrow aims at, their route drawn on its own)
	if aimAt and aimAt ~= p.where then
		local ax, ay = onThisMap(mapID, aimAt)
		if ax then return { you, { x = ax, y = ay } }, false end
	end
	local out = { you, { x = p.x, y = p.y } }
	local pending = false
	if ns.WayTerrain and aimAt then
		local c, wait = ns.WayTerrain(aimAt)
		-- (found since the arrow looked, a moment ago: its way, as the arrow's next look will have it)
		if c and aimAt == p.where then return terrainLine(mapID, c, you, p), false, true end
		pending = wait == true
	end
	return out, pending
end
local function fromYou(mapID, yx, yy, p)
	if ns.WayFromYou and p.where then return arrowLeg(mapID, yx, yy, p) end
	local you = { x = yx, y = yy }
	local ain = IsIndoors and IsIndoors() or false
	local line, searching
	if ns.PathLeg then line, searching = ns.PathLeg(mapID, yx, yy, ain, p.x, p.y, p.inside, ns.WayFound) end
	line = line or { you, { x = p.x, y = p.y } }
	if searching then return line, true end
	if #line > 2 or ain or p.inside then return line, false end
	local round = roundCamps(mapID, line[1], p)
	if round then return round, false end
	local c, pending = nil, false
	if p.where and ns.WayTerrain and ns.MapPosOfWorld then c, pending = ns.WayTerrain(p.where) end
	if c then return terrainLine(mapID, c, line[1], p), false, true end
	return line, pending
end

-- the way on this map: its legs ({ {x, y}, ... }, map percent), the one from you first when you're on it (way.fromYou),
-- and the steps (way.pts). The world map and the minimap both draw this
-- (first: the leg from you alone, the minimap's: it draws only that, and asked for the later legs' searches too; the
-- pathing review, 2026-12-15)
-- how far you are (yards) from a line on the map (percent points), and the piece of it nearest you
local WAY_ON = 25   -- yards: within this of the leg from you, you're on it and it's kept, not worked out again
local WAY_TARGET = 20   -- yards: the step's spot moved less than this is the same target
local function offLine(line, yx, yy, size)
	local best, bk
	for k = 1, #line - 1 do
		local ax, ay = line[k].x / 100 * size.w, line[k].y / 100 * size.h
		local bx, by = line[k + 1].x / 100 * size.w, line[k + 1].y / 100 * size.h
		local px, py = yx / 100 * size.w, yy / 100 * size.h
		local dx, dy = bx - ax, by - ay
		local len2 = dx * dx + dy * dy
		local t = len2 > 0 and ((px - ax) * dx + (py - ay) * dy) / len2 or 0
		if t < 0 then t = 0 elseif t > 1 then t = 1 end
		local d = (ax + dx * t - px) ^ 2 + (ay + dy * t - py) ^ 2
		if not best or d < best then best, bk = d, k end
	end
	return best and math.sqrt(best) or math.huge, bk
end
-- the leg into a point: a flight's or a boat's straight and dashed (way.dashed), none into where a hearth or a teleport
-- lands (an empty line: way[k] stays in step with the points), else on foot as keptLeg works it out
-- (2026-12-16, the guide review's stage 5: the map's line stopped at the flight master)
local NO_LEG = {}
local function legTo(mapID, a, b)
	if b.land then
		if b.ride then return { { x = a.x, y = a.y }, { x = b.x, y = b.y }, dashed = true } end
		return NO_LEG
	end
	return keptLeg(mapID, a, b)
end
function ns.GuideWay(mapID, onlyFirst)
	local pts = ns.GuideMapPoints(mapID)
	local way = { pts = pts }
	local yx, yy = youAt(mapID)
	-- (from you only to the step you're on: never past it to a later one that happens to be on this map, as if it were
	-- next; the step you're on too far off it, the later steps' legs alone)
	-- (nor to where your hearth or teleport lands when that's the step you're on: you cast it where you are)
	if yx and pts[1] and pts[1].n == 1 and not pts[1].land then
		local first = string.format("%.2f:%.2f", pts[1].x, pts[1].y)
		local old, size = yourLeg[mapID], ns.MapYards and ns.MapYards(mapID)
		local now = GetTime and GetTime() or 0
		-- (the same step's spot moved a few yards, a camp's nearest spawn as you walk round it, is the same target: its
		-- line's end moved to it. Matched to the hundredth of a percent, each small move worked the leg out again)
		local same = old and size and (old.first == first or (old.tx and old.n == pts[1].n
			and math.sqrt(((pts[1].x - old.tx) / 100 * size.w) ^ 2 + ((pts[1].y - old.ty) / 100 * size.h) ^ 2) <= WAY_TARGET))
		if same and old.first ~= first and old.line and #old.line >= 2 then
			local e = old.line[#old.line]
			e.x, e.y = pts[1].x, pts[1].y
		end
		local moved = same and math.sqrt(((yx - old.yx) / 100 * size.w) ^ 2 + ((yy - old.yy) / 100 * size.h) ^ 2)
		local line
		-- (or it's the arrow's walk, and the arrow has a new one)
		local waiting = old and ((old.pending or old.walk) and old.found ~= found or old.pending and now - old.at >= WAY_WAIT)
		-- (still on it, however far you've come along it: kept, from where you are, the part behind you dropped. It was
		-- worked out again every WAY_MOVE yards, a learned-route search from each square you walked through, while you
		-- were on the line it had drawn: 2026-12-15, the owner on the speed check, "wouldn't that fix reduce the amount of
		-- things happening if they all read from the same source rather than calculating multiple times?")
		-- (on the line as it was worked out, old.way: against the one drawn, whose first point is moved to you as you go,
		-- you were on it wherever you went. 2026-12-24 in game, the owner swimming up Desolace's coast, "routing sucks
		-- here": 2,683 yards drawn by way of Shadowprey, where the line began, and the arrow at 610)
		local off, bk = math.huge, nil
		if moved and moved >= WAY_MOVE and not waiting and old.way and #old.way >= 2 then
			off, bk = offLine(old.way, yx, yy, size)
		end
		if moved and moved < WAY_MOVE and not waiting then
			line = old.line
			line[1].x, line[1].y = yx, yy   -- (from where you are now)
		elseif off <= WAY_ON then
			line = { { x = yx, y = yy } }
			for k = bk + 1, #old.way do line[#line + 1] = old.way[k] end
			old.line, old.yx, old.yy = line, yx, yy
		else
			local was = found
			local pending, walk
			line, pending, walk = fromYou(mapID, yx, yy, pts[1])
			local worked = { { x = yx, y = yy } }
			for k = 2, #line do worked[k] = line[k] end
			if not old then   -- (2 maps at most: the world map's and the minimap's; 2026-12-05, the review: it kept 1)
				local n = 0
				for _ in pairs(yourLeg) do n = n + 1 end
				if n >= 2 then for m in pairs(yourLeg) do if m ~= mapID then yourLeg[m] = nil end end end
			end
			yourLeg[mapID] = { line = line, way = worked, walk = walk, yx = yx, yy = yy, first = first, at = now, pending = pending, found = was,
				tx = pts[1].x, ty = pts[1].y, n = pts[1].n }
		end
		way.fromYou = line
		way[1] = line
	end
	if not onlyFirst then
		for i = 2, #pts do way[#way + 1] = legTo(mapID, pts[i - 1], pts[i]) end
	end
	return way
end
function ns.GuideWayReset() legKeep, legN, yourLeg = {}, 0, {} end   -- (tests)

-- the lines' own frame on the map (2026-12-07 in game, the owner: "big map still not working", the step marks on the
-- Barrens map and not a line between them): the lines were the map canvas's own textures, and the world map's tiles
-- and layers are frames on that canvas, drawn over its textures, so they hid every line (the minimap, which draws its
-- picture itself, showed them). A frame of ours on the canvas, over the map's layers and under Goldfang's marks and pins
-- (2000+), holds them. Kept by canvas here, never written into the game's frame (a Blizzard table written to is tainted)
-- (2019, just under the marks: at 1990 a map restyled by another addon, a layer of its own between, hid the lines while
-- the marks at 2020 showed; 2026-12-08 in game, the owner: "no lines", the step's "5" on the map. Anything over them now
-- would be over the marks too)
local LINE_LEVEL = 2019
local lineHosts = setmetatable({}, { __mode = "k" })
local function lineHost(canvas)
	if not (canvas and canvas.CreateLine) then return nil end
	local host = lineHosts[canvas]
	if not host then
		host = CreateFrame("Frame", nil, canvas)
		host:SetAllPoints(canvas)
		lineHosts[canvas] = host
	end
	host:SetFrameLevel(LINE_LEVEL)
	host:Show()
	return host
end
ns.GuideLineHost = lineHost   -- (tests)

local DASH_PX, DASH_ON, DASH_MAX = 16, 0.55, 40
-- each line's ends and look as last set, so a redraw sets only what's new: the map open, the way is drawn again each
-- second as you walk, and only its first line moves with you (2026-12-23, the speed check)
local lineX, lineY, lineX2, lineY2, lineLook, lineHost_ = {}, {}, {}, {}, {}, nil
-- (and the legs past the first, drawn before it so they keep their places among the lines: one that's the same as last
-- time, all before it being so too, is left as it is, not gone through piece by piece)
local areasOf, areasVer, areasKept = nil, nil, {}
local legsDrawn, legsW, legsH, legsScale = {}, nil, nil, nil
local function drawGuide(canvas, mapID, w, h, scale)
	local nl, nm, ns_ = 0, 0, 0
	local segAt
	local host = lineHost(canvas)
	if host ~= lineHost_ then lineLook, lineHost_, legsDrawn = {}, host, {} end
	if w ~= legsW or h ~= legsH or scale ~= legsScale then legsDrawn, legsW, legsH, legsScale = {}, w, h, scale end
	local legsN, most = 0, MAX_SEGMENTS
	if ns.db.settings.routeLines ~= false and mapID then
		-- the way (ns.GuideWay, as the minimap and the arrow): from you, if you're on this map (or in a city on it)
		local way = ns.GuideWay(mapID)
		local pts = way.pts
		local function seg(a, b, alpha, walk)
			return segAt(a.x, a.y, b.x, b.y, alpha, walk)
		end
		segAt = function(ax, ay, bx, by, alpha, walk)
			if nl >= most then return end
			nl = nl + 1
			local ln, un = lines[nl], unders[nl]
			if not ln then
				-- a dark line under each (2026-12-04, the owner: "no path lines" on the Barrens, gold on its gold): the
				-- line reads on any map
				un = host:CreateLine(nil, "OVERLAY", nil, 5)
				ln = host:CreateLine(nil, "OVERLAY", nil, 6)
				lines[nl], unders[nl] = ln, un
			end
			local t = (walk and 2 or 3) * scale
			local x1, y1, x2, y2 = ax / 100 * w, -ay / 100 * h, bx / 100 * w, -by / 100 * h
			local look = (walk and -1 or 1) * (t * 100 + alpha)
			if lineLook[nl] ~= look then
				lineLook[nl], lineX[nl] = look, nil
				ln:SetThickness(t)
				un:SetThickness(t + 3 * scale)
				if walk then ln:SetColorTexture(0.45, 0.8, 1, alpha) else ln:SetColorTexture(1, 0.82, 0, alpha) end
				un:SetColorTexture(0.05, 0.03, 0.01, 0.75 * alpha)
			end
			if lineX[nl] ~= x1 or lineY[nl] ~= y1 or lineX2[nl] ~= x2 or lineY2[nl] ~= y2 then
				lineX[nl], lineY[nl], lineX2[nl], lineY2[nl] = x1, y1, x2, y2
				-- (anchored to the lines' own frame, their parent, which covers the canvas: anchored to the canvas, a
				-- line of another frame's, the big map showed none; 2026-12-07 in game, 0.29.44: "lines dont show on
				-- big map", the minimap's, anchored to their parent, fine)
				ln:SetStartPoint("TOPLEFT", host, x1, y1)
				ln:SetEndPoint("TOPLEFT", host, x2, y2)
				un:SetStartPoint("TOPLEFT", host, x1, y1)
				un:SetEndPoint("TOPLEFT", host, x2, y2)
			end
			ln:Show()
			un:Show()
		end
		-- a flight's or a boat's leg, dashed (2026-12-16, the guide review's stage 5, flights on the map): dashes about
		-- DASH_PX apart, DASH_ON of each lit, the first at where you board and the last at where it lands; DASH_MAX at
		-- most however long the flight, from the same line pool as the rest (MAX_SEGMENTS), so a long one costs no more
		-- than a walked leg
		local function dashes(a, b, alpha)
			local dx, dy = (b.x - a.x) / 100 * w, (b.y - a.y) / 100 * h
			local len = math.sqrt(dx * dx + dy * dy)
			local n = math.floor(len / (DASH_PX * scale) + 0.5)
			if n > DASH_MAX then n = DASH_MAX end
			if n < 2 then return seg(a, b, alpha) end
			local step = 1 / (n - 1 + DASH_ON)
			for k = 0, n - 1 do
				local t0, t1 = k * step, (k + DASH_ON) * step
				segAt(a.x + (b.x - a.x) * t0, a.y + (b.y - a.y) * t0, a.x + (b.x - a.x) * t1, a.y + (b.y - a.y) * t1, alpha)
			end
		end
		-- (each leg as ns.GuideWay works it out: the learned way, the ways in and out of buildings, round camps well over
		-- you, else on foot by the walking map; 2026-11-22, the owner: "yes draw the learned path on the map too")
		local fromYou = way.fromYou ~= nil
		local function drawLeg(line, alpha)
			if line.dashed then return dashes(line[1], line[2], alpha) end
			for i = 2, #line do seg(line[i - 1], line[i], alpha) end
		end
		if host then
			local yours = fromYou and way[1] or nil
			most = math.max(0, MAX_SEGMENTS - (yours and not yours.dashed and #yours - 1 or yours and DASH_MAX or 0))
			local same = true
			for leg = 2, #pts do
				local line = fromYou and way[leg] or way[leg - 1]
				if line and #line > 1 then
					legsN = legsN + 1
					same = same and legsDrawn[legsN] == line
					if same then
						nl = nl + #line - 1
					else
						local before = nl
						drawLeg(line, 0.55)
						legsDrawn[legsN] = not line.dashed and nl - before == #line - 1 and line or false
					end
				end
			end
			most = MAX_SEGMENTS
			if yours then drawLeg(yours, 0.9) end
		end
		for _, p in ipairs(pts) do
			-- (off the map: its line heads there, no mark out past the edge; nor where a flight, a boat, a hearth or a
			-- teleport lands: it's no step of its own)
			if not p.off and not p.land then
				nm = nm + 1
				local m = marks[nm]
				if not m then
					m = CreateFrame("Frame", nil, canvas)
					m.tex = m:CreateTexture(nil, "OVERLAY")
					m.tex:SetAllPoints()
					m.tex:SetTexture(SHADE)
					m.tex:SetVertexColor(0.15, 0.12, 0.05, 0.85)
					m.text = m:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
					m.text:SetPoint("CENTER")
					m:EnableMouse(true)
					m:SetScript("OnEnter", function(self)
						GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
						GameTooltip:AddLine("Guide step " .. (self.n or ""), 1, 0.82, 0)
						GameTooltip:AddLine(self.title or "", 0.9, 0.9, 0.9, true)
						GameTooltip:Show()
					end)
					m:SetScript("OnLeave", function() GameTooltip:Hide() end)
					marks[nm] = m
				end
				if m.n ~= p.n then m.text:SetText("|cffffd200" .. p.n .. "|r") end
				m.n, m.title = p.n, p.title
				local x, y = p.x / 100 * w, -p.y / 100 * h
				if m.x ~= x or m.y ~= y or m.scale ~= scale or m.canvas ~= canvas then
					m.x, m.y, m.scale, m.canvas = x, y, scale, canvas
					m:SetSize(18 * scale, 18 * scale)
					m:ClearAllPoints()
					m:SetPoint("CENTER", canvas, "TOPLEFT", x, y)
				end
				m:SetFrameLevel(2020)
				m:Show()
			end
		end
		-- the current step's objective spawns, shaded
		local first = ns.GuideStepsCached(1)[1]
		-- (a named mob's few places marked plainly, not a faint wash: 2026-12-18, the owner, "the highlights aren't really
		-- too visible against the map")
		-- (worked out again when the step or your log changes, not each second as you walk)
		if ns.QuestLogEntries then ns.QuestLogEntries() end   -- (read again if it's due: then the version's today's)
		local ver = ns.QuestLogVersion and ns.QuestLogVersion() or nil
		if first ~= areasOf or ver ~= areasVer or not ver then areasOf, areasVer, areasKept = first, ver, first and ns.GuideAreas and ns.GuideAreas(first) or {} end
		local areas = areasKept
		local few = #areas > 0 and #areas <= SPOTS_PLAIN
		for _, a in ipairs(areas) do
			if uiMap(a.area) == mapID and ns_ < 120 then
				ns_ = ns_ + 1
				local t = shades[ns_]
				if not t then
					t = (host or canvas):CreateTexture(nil, "ARTWORK")   -- (on the lines' frame: the map's layers hid the canvas's own)
					t:SetTexture(SHADE)
					shades[ns_] = t
				end
				if few then
					t:SetVertexColor(1, 0.55, 0.1, 0.75)
					t:SetSize(24 * scale, 24 * scale)
				else
					t:SetVertexColor(1, 0.82, 0, 0.22)
					t:SetSize(34 * scale, 34 * scale)
				end
				t:ClearAllPoints()
				t:SetPoint("CENTER", canvas, "TOPLEFT", a.x / 100 * w, -a.y / 100 * h)
				t:Show()
			end
		end
		-- the route the current step's NPC walks, in blue (2026-11-27, the owner: Deathguard Bartholomew by Brill; Guide.lua's
		-- where.route): where to look for them, round to its start when it goes round
		local wr = first and first.where and first.where.route
		local wp = wr and wr.pts
		if wp and #wp >= 4 and uiMap(wr.area) == mapID and host then
			local m = math.floor(#wp / 2)
			for k = 1, (wr.loops and m or m - 1) do
				local j = k % m + 1
				seg({ x = wp[2 * k - 1], y = wp[2 * k] }, { x = wp[2 * j - 1], y = wp[2 * j] }, 0.8, true)
			end
		end
	end
	for i = #legsDrawn, legsN + 1, -1 do legsDrawn[i] = nil end   -- (theirs are hidden, or another's now)
	for i = nl + 1, #lines do lines[i]:Hide(); unders[i]:Hide() end
	for i = nm + 1, #marks do marks[i]:Hide() end
	for i = ns_ + 1, #shades do shades[i]:Hide() end
	return nl, nm, ns_
end
ns.DrawGuideMap = drawGuide

-- ---------------------------------------------------------------- world map
local worldPool, worldShown, lastMap, lastScale = {}, 0, nil, nil

-- 2026-11-22, the owner: "the map line goes stale while the map is open": while it's shown, the guide's line alone
-- (not the pins) is drawn again about once a second when you've moved more than GUIDE_MOVE percent on that map
local GUIDE_GAP, GUIDE_MOVE = 1, 0.3
local guideAt, guideX, guideY = 0, nil, nil
local function youOn(mapID) return youAt(mapID) end
local function redrawGuide(canvas, mapID)
	guideAt = GetTime and GetTime() or 0
	guideX, guideY = youOn(mapID)
	local ok, err = pcall(drawGuide, canvas, mapID, canvas:GetWidth(), canvas:GetHeight(),
		1 / math.max(0.2, (canvas:GetEffectiveScale() / UIParent:GetEffectiveScale())))
	-- (an error here left the big map without its line and said nothing: /gf check and Today's problems line show it)
	if not ok and ns.NoteError then ns.NoteError("map line: " .. tostring(err)) end
end
-- (the ticker: has it been a second, and have you moved on the map shown?) true when it drew the line again
local function guideTick(canvas, mapID)
	local now = GetTime and GetTime() or 0
	if now - guideAt < GUIDE_GAP then return false end
	guideAt = now
	local x, y = youOn(mapID)
	if not x then return false end
	if guideX and math.sqrt((x - guideX) ^ 2 + (y - guideY) ^ 2) <= GUIDE_MOVE then return false end
	redrawGuide(canvas, mapID)
	return true
end

local function drawWorld()
	local W = WorldMapFrame
	local canvas = W and W.ScrollContainer and W.ScrollContainer.Child
	if not (canvas and W:IsShown()) then
		lastMap = nil   -- drawn again when it opens (2026-11-15 review: reopening showed the old pins)
		return
	end
	local mapID = W.GetMapID and W:GetMapID()
	local n = 0
	if ns.db.settings.mapPins ~= false and mapID then
		local w, h = canvas:GetWidth(), canvas:GetHeight()
		local scale = 1 / math.max(0.2, (canvas:GetEffectiveScale() / UIParent:GetEffectiveScale()))
		for _, p in ipairs(pins) do
			if uiMap(p.area) == mapID and n < 400 then
				n = n + 1
				local f = worldPool[n] or newPin(canvas, worldPool)
				place(f, p, (SIZE[p.kind] or 10) * 1.6 * scale)
				f:ClearAllPoints()
				f:SetPoint("CENTER", canvas, "TOPLEFT", p.x / 100 * w, -p.y / 100 * h)
			end
		end
	end
	for i = n + 1, #worldPool do worldPool[i]:Hide() end
	worldShown, lastMap = n, mapID
	redrawGuide(canvas, mapID)
end

-- ---------------------------------------------------------------- minimap
local miniPool, miniShown = {}, math.huge   -- (miniShown: pins shown last time, the ones to hide)
local mapYards = ns.MapYards   -- (Common.lua; it also keeps each map's size for the companion)

-- the route on the minimap too (2026-12-04, the owner: "no path lines", the minimap with them asked for, "yes do all
-- four"): the world map's way (ns.GuideWay), its leg from you, as thin lines cut at the round minimap's edge, a dot at
-- the step and one at the step after it (2026-12-06: only that leg)
-- (2026-12-04, the owner: "can the minimap be lines between dots and fewer dots? It looked like a lot before, hard to
-- see nodes for gathering": it was a dot every few yards)
local MINI_LINES = 60   -- line pieces at most
local miniLines, miniDots = {}, {}
local function miniLine(M, i)
	local l = miniLines[i]
	if not l then
		l = { under = M:CreateLine(nil, "OVERLAY", nil, 5), line = M:CreateLine(nil, "OVERLAY", nil, 6) }
		l.under:SetColorTexture(0.05, 0.03, 0.01, 0.55); l.under:SetThickness(3.5)
		l.line:SetColorTexture(1, 0.82, 0, 0.85); l.line:SetThickness(1.5)
		miniLines[i] = l
	end
	return l
end
local function miniDot(M, i)
	local d = miniDots[i]
	if not d then
		d = { under = M:CreateTexture(nil, "OVERLAY", nil, 5), dot = M:CreateTexture(nil, "OVERLAY", nil, 6) }
		d.under:SetTexture(SHADE); d.under:SetVertexColor(0.05, 0.03, 0.01, 0.8); d.under:SetSize(9, 9)
		d.dot:SetTexture(SHADE); d.dot:SetVertexColor(1, 0.82, 0, 0.95); d.dot:SetSize(6, 6)
		miniDots[i] = d
	end
	return d
end
-- the part of a to b (yards from you) inside the circle of r2 (its radius squared): its ends, or nil
local function inCircle(ax, ay, bx, by, r2)
	local vx, vy = bx - ax, by - ay
	local a2 = vx * vx + vy * vy
	if a2 == 0 then return nil end
	local b = ax * vx + ay * vy
	local disc = b * b - a2 * (ax * ax + ay * ay - r2)
	if disc <= 0 then return nil end
	local sq = math.sqrt(disc)
	local t0, t1 = math.max(0, (-b - sq) / a2), math.min(1, (-b + sq) / a2)
	if t0 >= t1 then return nil end
	return ax + vx * t0, ay + vy * t0, ax + vx * t1, ay + vy * t1
end
local shownL, shownD = math.huge, math.huge   -- (how many were shown last time: only those hidden, not every piece)
local function hideMini(nl, nd)
	for i = nl + 1, math.min(shownL, #miniLines) do miniLines[i].under:Hide(); miniLines[i].line:Hide() end
	for i = nd + 1, math.min(shownD, #miniDots) do miniDots[i].under:Hide(); miniDots[i].dot:Hide() end
	shownL, shownD = nl, nd
end
-- px, py where you are (0-1), size the map's yards, radius the minimap's in yards, half its pixels: line pieces and dots
local function drawMiniRoute(M, mapID, px, py, size, radius, half, rotate, s, c)
	local nl, nd = 0, 0
	if ns.db.settings.routeLines ~= false and ns.GuideMapPoints and M.CreateLine then
		local r2 = (radius * 0.9) ^ 2
		local k = half / radius
		local function spot(x, y)   -- (yards east and south of you: where on the minimap)
			if rotate then x, y = x * c - y * s, x * s + y * c end
			return x * k, -y * k
		end
		-- only the leg from you to the step you're on, and a dot at the step after it (2026-12-06 in game, the owner: the
		-- later legs cut by the minimap's edge looked like stray lines, "do we need to show them?"; the world map keeps
		-- the whole way)
		local way = ns.GuideWay(mapID, true)
		for _, line in ipairs(way.fromYou and { way.fromYou } or {}) do
			local bx, by
			for i = 2, #line do
				local ax, ay = (line[i - 1].x / 100 - px) * size.w, (line[i - 1].y / 100 - py) * size.h
				bx, by = (line[i].x / 100 - px) * size.w, (line[i].y / 100 - py) * size.h
				local x0, y0, x1, y1 = inCircle(ax, ay, bx, by, r2)
				if x0 and nl < MINI_LINES then
					nl = nl + 1
					local l = miniLine(M, nl)
					local sx, sy = spot(x0, y0)
					local ex, ey = spot(x1, y1)
					l.under:SetStartPoint("CENTER", M, sx, sy); l.under:SetEndPoint("CENTER", M, ex, ey); l.under:Show()
					l.line:SetStartPoint("CENTER", M, sx, sy); l.line:SetEndPoint("CENTER", M, ex, ey); l.line:Show()
				end
			end
			-- (the step at the leg's end)
			if bx and bx * bx + by * by < r2 then
				nd = nd + 1
				local d = miniDot(M, nd)
				local ox, oy = spot(bx, by)
				d.under:ClearAllPoints(); d.under:SetPoint("CENTER", M, "CENTER", ox, oy); d.under:Show()
				d.dot:ClearAllPoints(); d.dot:SetPoint("CENTER", M, "CENTER", ox, oy); d.dot:Show()
			end
		end
		-- (not where a flight or a hearth lands: the minimap keeps to the leg from you and the step after it; 2026-12-16,
		-- the guide review's stage 5 drew the world map's journey on past the flight master)
		local nxt = way.fromYou and way.pts and way.pts[2]
		if nxt and not nxt.land then
			local bx, by = (nxt.x / 100 - px) * size.w, (nxt.y / 100 - py) * size.h
			if bx * bx + by * by < r2 then
				nd = nd + 1
				local d = miniDot(M, nd)
				local ox, oy = spot(bx, by)
				d.under:ClearAllPoints(); d.under:SetPoint("CENTER", M, "CENTER", ox, oy); d.under:Show()
				d.dot:ClearAllPoints(); d.dot:SetPoint("CENTER", M, "CENTER", ox, oy); d.dot:Show()
			end
		end
	end
	hideMini(nl, nd)
	return nl, nd
end
ns.DrawMiniRoute = drawMiniRoute   -- (tests)

-- the current step's quests, a set (looked up at most once a second: the minimap redraws a few times a second)
local stepQ, stepQAt = {}, -1
local function currentStepQuests()
	local now = GetTime and GetTime() or 0
	if now - stepQAt < 1 and stepQAt >= 0 then return stepQ end
	stepQAt = now
	local was
	was, stepQ = stepQ, {}
	local st = ns.GuideOn and ns.GuideOn() and ns.GuidePlan and ns.GuidePlan().steps[1]   -- (the plan as it is, never a pass of its own: 2026-12-18's Details > Speed, a whole pass in one frame)
	if st then
		for _, q in ipairs(st.quests or { st.st and st.st.q }) do stepQ[q] = true end
	end
	-- (the same table while they're the same quests: pinsNear below goes by it)
	local same = true
	for q in pairs(stepQ) do same = same and was[q] end
	for q in pairs(was) do same = same and stepQ[q] end
	if same then stepQ = was end
	return stepQ
end
ns.MiniStepQuests = function() stepQAt = -1; return currentStepQuests() end   -- (tests)

local MINI_AGAIN = 1
local miniKey, miniAt = {}, 0
local pinsGen = 0   -- (each build of the pins: compared, not the list itself, which kept a rebuilt one alive, ~1 MB)
-- the pins that can show on this map's minimap (the step's quests alone, with the guide on), picked again when the pins,
-- the map or the step's quests change: every pin of every map was gone through five times a second on the move
-- (2026-12-23, the speed check)
local near, nearGen, nearMap, nearOnly = {}, nil, nil, nil
local function pinsNear(mapID, only)
	if nearGen == pinsGen and nearMap == mapID and nearOnly == only then return near end
	near, nearGen, nearMap, nearOnly = {}, pinsGen, mapID, only
	-- (each pin's map kept with it: 2026-12-05, the owner's profiler, every pin's looked up five times a second)
	for _, p in ipairs(pins) do
		local pm = p.map
		if pm == nil then pm = uiMap(p.area) or false; p.map = pm end
		if pm == mapID and (p.kind ~= "obj" or not only or only[p.q]) then near[#near + 1] = p end
	end
	return near
end
local function drawMinimap()
	local n, routed = 0, false
	local M = Minimap
	local pinsOn = ns.db.settings.minimapPins ~= false   -- (the route line is its own setting: 2026-12-05, the review)
	if M and (pinsOn or ns.db.settings.routeLines ~= false) and not ns.InstanceKind() and C_Map
			and C_Map.GetBestMapForUnit then
		local mapID = C_Map.GetBestMapForUnit("player")
		local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
		local size = mapID and mapYards(mapID)
		if pos and size and size.w > 0 then
			local px, py = pos:GetXY()
			local zoom = M.GetZoom and M:GetZoom() or 0
			-- the client's own view radius where it has one (as HereBeDragons uses), else the classic zoom table
			local radius = C_Minimap and C_Minimap.GetViewRadius and C_Minimap.GetViewRadius()
			if not radius or radius <= 0 then radius = ((IsIndoors and IsIndoors()) and INDOOR or OUTDOOR)[zoom] / 2 end
			local half = M:GetWidth() / 2
			local rotate = GetCVar and GetCVar("rotateMinimap") == "1"
				and not (C_Minimap and C_Minimap.IsRotateMinimapIgnored and C_Minimap.IsRotateMinimapIgnored())
			local facing = rotate and GetPlayerFacing and GetPlayerFacing() or 0
			if issecretvalue and issecretvalue(facing) then facing = 0 end
			local s, c = math.sin(facing), math.cos(facing)
			-- (as drawn while you stand still, facing the same way at the same zoom, for MINI_AGAIN seconds: it was drawn
			-- five times a second whatever, ~16% of the work questing in a camp with the route line; 2026-12-09)
			-- (compared as numbers, no string or table made: one five times a second was ~1 MB more after a session, the
			-- speed check's memory; a step that changes shows at the next MINI_AGAIN)
			local now = GetTime and GetTime() or 0
			local fx, fy, ff = math.floor(px * 20000), math.floor(py * 20000), math.floor(facing * 50)
			local k = miniKey
			if k.map == mapID and k.x == fx and k.y == fy and k.f == ff and k.zoom == zoom and k.radius == radius
					and k.gen == pinsGen and now - miniAt < MINI_AGAIN and now >= miniAt then
				return
			end
			k.map, k.x, k.y, k.f, k.zoom, k.radius, k.gen, miniAt = mapID, fx, fy, ff, zoom, radius, pinsGen, now
			-- (with the guide on, a quest's spots only while it's the step you're on; without it, every quest's)
			local only = ns.GuideOn and ns.GuideOn() and currentStepQuests()
			for _, p in ipairs(pinsOn and pinsNear(mapID, only) or {}) do   -- (past 80 nothing's drawn)
				if n >= 80 then break end
				local dx = (p.x / 100 - px) * size.w        -- yards east
				local dy = (p.y / 100 - py) * size.h        -- yards south
				if rotate then dx, dy = dx * c - dy * s, dx * s + dy * c end
				if dx * dx + dy * dy < radius * radius then
					n = n + 1
					local f = miniPool[n] or newPin(M, miniPool)
					if f.pin == p then f:Show() else place(f, p, SIZE[p.kind] or 10, true) end   -- (its look as it was)
					f:ClearAllPoints()
					f:SetPoint("CENTER", M, "CENTER", dx / radius * half, -dy / radius * half)
				end
			end
			drawMiniRoute(M, mapID, px, py, size, radius, half, rotate, s, c)
			routed = true
		end
	end
	for i = n + 1, math.min(miniShown, #miniPool) do miniPool[i]:Hide() end
	miniShown = n
	if not routed then hideMini(0, 0) end
end

function ns.RefreshPins()
	if not ns.db then return end
	pins = ns.BuildPins()
	pinsGen = pinsGen + 1
	dirty, otherDirty = false, false
	builtVersion = ns.QuestLogVersion and ns.QuestLogVersion()
	drawWorld()
	drawMinimap()
end

-- redraw: the world map when you open it or change map; the minimap a few times a second as you move
local ticker = CreateFrame("Frame")
local acc, lastBuild = 0, 0
local REBUILD_GAP, urgent = 5, true
local FRAME_BUSY = 2   -- ms of this frame Goldfang's other big jobs took: the rebuild waits a frame
local waited = 0
-- the quests around your level read ahead of a rebuild, NEAR_MS of a frame at a time (ns.QuestsNearReady: after a login
-- or a new level), not in a fight nor in a frame Goldfang's other big jobs took. True once they are
local NEAR_MS, nearing = 3, false
local function nearStep()
	local level = UnitLevel("player") or 1
	if not ns.QuestsNearReady or ns.QuestsNearReady(level) or ns.AvailableKept(level, ns.CurrentZone() or "") then return true end
	if ns.InCombat() or ns.FrameUsed and ns.FrameUsed() >= FRAME_BUSY then return false end
	local ok, ready = pcall(ns.FrameTimed or function(f, ...) return f(...) end, ns.QuestsNearReady, level, NEAR_MS)
	return not ok or ready ~= false
end
ticker:SetScript("OnUpdate", function(_, elapsed)
	if not ns.db then return end
	if nearing then nearing = not nearStep() end
	acc = acc + elapsed
	if acc < 0.2 then return end
	acc = 0
	-- kill credit (QUEST_LOG_UPDATE) waits REBUILD_GAP; accepting, turning in or zoning redraws at once (2026-11-15 review:
	-- a rebuild every second while questing)
	-- (not in a fight or inside an instance: the pins as they were till it's over or you're out, where a zone change
	-- rebuilds them. 2026-12-09, the owner's Details > Speed: "Map pins" 35 ms mid-fight)
	if dirty and not nearing and (urgent or GetTime() - lastBuild >= REBUILD_GAP) and not ns.InCombat()
			and not ns.InstanceKind() then
		-- (not in a frame Goldfang's other big jobs already took, the guide's pass or the Next box: the next one,
		-- ns.FrameUsed. 2026-12-07, the speed check: the pins and a pass's share in one frame, ~11 ms)
		-- (three frames at most: then whatever the frame holds. Each wait claims the next frame, which the guide's pass
		-- leaves to the rebuild, ns.FrameClaim: it had waited out a long pass's frames and then rebuilt on top of its share
		-- anyway, ~8 ms; 2026-12-07, the speed check's stress run)
		if waited < 3 and ns.FrameUsed and ns.FrameUsed() >= FRAME_BUSY then
			waited, acc = waited + 1, 0.2
			if ns.FrameClaim then ns.FrameClaim() end
			return
		end
		if not nearStep() then nearing = true; return end   -- (the pins as they were till it's done)
		waited, urgent = 0, false
		lastBuild = GetTime()
		if not otherDirty and builtVersion and ns.QuestLogEntries and ns.QuestLogVersion then
			ns.QuestLogEntries()
			if ns.QuestLogVersion() == builtVersion then dirty = false end   -- (the log as it was: the pins are too)
		end
		if dirty then pcall(ns.FrameTimed or function(f) return f() end, ns.RefreshPins); return end
	end
	local W = WorldMapFrame
	if W and W:IsShown() then
		local canvas = W.ScrollContainer and W.ScrollContainer.Child
		local sc = canvas and canvas.GetEffectiveScale and canvas:GetEffectiveScale()
		if (W.GetMapID and W:GetMapID() ~= lastMap) or sc ~= lastScale then lastScale = sc; pcall(drawWorld)   -- new map, or zoomed
		elseif canvas and lastMap and (walkStale or stepsStale) then   -- a leg's walk found, or the guide's steps changed
			walkStale, stepsStale = false, false
			pcall(redrawGuide, canvas, lastMap)
		elseif canvas and lastMap then pcall(guideTick, canvas, lastMap) end                              -- you've walked on
	elseif lastMap then
		lastMap = nil
	end
	pcall(drawMinimap)
end)
ns.PinsTicker = ticker   -- (tests)

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "QUEST_LOG_UPDATE", "QUEST_ACCEPTED", "QUEST_REMOVED", "QUEST_TURNED_IN",
	"ZONE_CHANGED_NEW_AREA", "PLAYER_LEVEL_UP" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event)
	dirty = true
	if event ~= "QUEST_LOG_UPDATE" then urgent, otherDirty = true, true end
end)
-- built again at the ticker's next look, as after a quest's taken (QuestDB.lua: the game flags a quest done a moment
-- after it's handed in)
function ns.PinsStale() dirty, urgent, otherDirty = true, true, true end
