-- Paths (2026-11-22, the owner: "i guess thats why other addons draw the path to the next location not just dot and
-- arrow ... do all three? but also maybe we can learn from player data? I would like to use GF to gather data to make
-- itself better"). The game gives addons no way to work out a walking route (no terrain), so Goldfang learns them:
--   walking  as you move, the ~25-yard squares you walk between, per map (an undirected edge each, counted); never on a
--            flight, a boat, a zeppelin or a lift (you aren't moving yourself but your position is), a fall, or a jump
--            across the map (a hearth, a portal)
--   exits    where you walk out of a cave or building (the game's IsIndoors turning off after 1.5 seconds on): the way
--            out of that place
-- and uses them:
--   the arrow, while you're indoors and the step is outside: to the exit you've used near you on the way to it
--   the arrow, while you're outside and the step is indoors (an NPC or object you found indoors, Learn.lua): to the
--            exit you've used near the step on your side of it, the way in (2026-11-22, the owner: quest givers inside buildings, the
--            arrow should go to the door first); in the same building as it, straight at it
--   the arrow and the map's line: along a route you've walked, when one reaches the step without a big detour
--   spawn groups: a kill or collect step points at where its mobs (or things) mostly are, not one stray spawn point
-- Stored in GoldfangDB.paths (your PC only; the companion's sharing can include it once you turn sharing on).
-- Setting: Settings > Learn from your play (on; Learn.lua).
-- In a group with Party sync on, your party's Goldfang sends its own (PathSync.lua): kept apart (.pe, .pd), used with yours.
local _, ns = ...
local known = ns.Known   -- (a game answer, or nil when it's secret: Core.lua)

local GRID = 200          -- squares per map side (0.5% each: ~25 yards on a zone map)
local MAX_JUMP = 4        -- squares: a bigger step between samples is a hearth, a portal or a loading screen
local SAMPLE = 0.5        -- seconds between samples
local MAX_EDGES = 60000   -- across all maps: past it, the once-walked edges go first
local DOOR_NEAR = 6       -- map percent: an exit this close to you is the way out of where you are
local DETOUR = 1.6        -- a walked route is used when it's at most this many times the straight line
local MIN_ROUTE = 4       -- squares: under this the straight line will do
local MAX_EXPAND = 6000   -- route search: squares looked at, at most
local MAX_INDOOR = 3000   -- squares walked indoors kept per map
local BESIDE_YD = 15      -- yards: an NPC's spot counts the squares beside it as "walked indoors" only when they're this small
-- water (2026-11-23, the owner on the guide's order round Sen'jin: "yes do all of it", including that the islands are a
-- swim): the bigger squares you've swum in, per map, and what a stretch through them costs. Your PC only, not shared
local WATER_GRID = 50     -- squares per map side (2% each: ~100 yards), so a crossing swum once covers the strait
local SWIM_COST = 1.5     -- swimming is about two-thirds of running speed

local function on() return ns.db and ns.db.settings.learn ~= false end

-- Each map's walked squares are saved packed, one string "key:count,key:count,..." (m.es), and made a table (m.e) the
-- first time that map's are read: only the maps you're on are tables. Packed again at logout (2026-12-10, the owner:
-- "do all" of the memory cuts: 20,000 squares over 14 maps were ~0.8 MB as tables, all of them, all session)
local function unpackEdges(s)
	local t = {}
	for k, n in (s or ""):gmatch("(%d+):(%d+)") do t[tonumber(k)] = tonumber(n) end
	return t
end
local packedMap = { __index = function(m, k)
	if k ~= "e" then return nil end
	local e = unpackEdges(rawget(m, "es"))
	rawset(m, "e", e)
	return e
end }
local metaOn
local function store()
	ns.db.paths = ns.db.paths or { v = 1, maps = {} }
	local s = ns.db.paths
	if metaOn ~= s then
		metaOn = s
		for _, m in pairs(s.maps or {}) do if type(m) == "table" then setmetatable(m, packedMap) end end
	end
	return s
end
-- a map's walked squares, counted without unpacking it
local function edgesOf(m)
	local e = rawget(m, "e")
	if e then
		local n = 0
		for _ in pairs(e) do n = n + 1 end
		return n
	end
	local _, n = (rawget(m, "es") or ""):gsub(":", "")
	return n
end
-- pack every map that's a table again, as the game saves (PLAYER_LOGOUT)
-- (only a map you walked this session is packed again: one you only read keeps its string. 2026-12-11, 0.29.67's
-- speed check: packing every map read cost 3.5 ms at logout, from 0.6)
local walked = {}
function ns.PathsPack()
	local s = ns.db and ns.db.paths
	for id, m in pairs(s and s.maps or {}) do
		local e = type(m) == "table" and rawget(m, "e")
		if e and rawget(m, "es") and not walked[id] then
			rawset(m, "e", nil)   -- (as it was read)
		elseif e then
			local parts = {}
			for k, n in pairs(e) do parts[#parts + 1] = k .. ":" .. n end
			rawset(m, "es", table.concat(parts, ","))
			rawset(m, "e", nil)
		end
	end
end
local packer = CreateFrame and CreateFrame("Frame")
if packer then
	pcall(packer.RegisterEvent, packer, "PLAYER_LOGOUT")
	packer:SetScript("OnEvent", function() pcall(ns.PathsPack) end)
end
local function mapStore(map)
	local s = store()
	local m = s.maps[map]
	if not m then m = setmetatable({ e = {}, d = {} }, packedMap); s.maps[map] = m end
	return m
end

local function cellOf(x, y)   -- x, y in 0-1
	local cx, cy = math.floor(x * GRID), math.floor(y * GRID)
	if cx < 0 or cy < 0 or cx >= GRID or cy >= GRID then return nil end
	return cx * GRID + cy
end
local function cellXY(c) return math.floor(c / GRID), c % GRID end
local function cellPct(c)   -- its centre, map percent
	local cx, cy = cellXY(c)
	return (cx + 0.5) * 100 / GRID, (cy + 0.5) * 100 / GRID
end
local function edgeKey(a, b)
	if a > b then a, b = b, a end
	return a * GRID * GRID + b
end
local function edgeEnds(k)
	local n = GRID * GRID
	return math.floor(k / n), k % n
end
-- the keys of a, then those of b not in a: your own and what your party sent (.pe, .pd: PathSync.lua)
local function both(a, b)
	local t, k = a, nil
	return function()
		while true do
			k = next(t, k)
			if k == nil then
				if t ~= a or not b then return nil end
				t = b
			elseif t == a or a[k] == nil then
				return k
			end
		end
	end
end

-- ---------------------------------------------------------------- recording

local last   -- { map, cell, inside }
local edgeCount
local cache  -- PathVia's last answer (dropped when an exit is learned)
-- each map's walked graph has a version, moved only when a stretch is added or dropped (yours or your party's), so the
-- graph is built again only when it changed (2026-11-22, reviewing the learning: it was built again every minute
-- whether or not anything had, and its route searches dropped with it). Not exits: the graph hasn't got them (PathDoor
-- reads them as it goes), nor a stretch walked again: the graph has no counts. In memory only, as the graphs are.
local ver = {}
local function bump(map) ver[map] = (ver[map] or 0) + 1 end

local function countEdges()
	local n = 0
	for _, m in pairs(store().maps) do n = n + edgesOf(m) end
	return n
end

-- past MAX_EDGES: the edges walked once go first, down to 90% of it. When that isn't enough, every count halves and
-- the pass runs again (2026-11-22, measuring the learned data's cost: with every edge walked twice or more, a pass
-- freed nothing, so each new square you walked was dropped again at once, after a 3 ms scan of all 60000).
-- Only your own: what your party sent isn't counted in MAX_EDGES and PathSync.lua keeps it to its own cap (2026-11-22,
-- reviewing the learning: this used to drop all of it first, which freed nothing toward the cap and lost every route
-- your party had sent).
local function prune()
	edgeCount = edgeCount or countEdges()
	if edgeCount <= MAX_EDGES then return end
	edgeCount = countEdges()   -- (counted afresh: a count that's off could never reach the goal)
	local goal = MAX_EDGES * 0.9
	while edgeCount > 0 do
		for id, m in pairs(store().maps) do
			for k, n in pairs(m.e) do
				if n <= 1 then m.e[k] = nil; edgeCount = edgeCount - 1; bump(id); walked[id] = true end
				if edgeCount <= goal then return end
			end
		end
		for id, m in pairs(store().maps) do
			for k, n in pairs(m.e) do m.e[k] = math.floor(n / 2) end
			walked[id] = true
		end
	end
end

function ns.PathSample(map, x, y, inside, swim)
	if not (on() and map and x and y) then last = nil; return end
	local c = cellOf(x, y)
	if not c then last = nil; return end
	if last and last.map == map then
		if last.cell ~= c then
			local ax, ay = cellXY(last.cell)
			local bx, by = cellXY(c)
			if math.max(math.abs(ax - bx), math.abs(ay - by)) <= MAX_JUMP then
				local m = mapStore(map)
				local k = edgeKey(last.cell, c)
				if not m.e[k] then edgeCount = (edgeCount or countEdges()) + 1; bump(map) end
				m.e[k] = (m.e[k] or 0) + 1
				walked[map] = true
				if edgeCount and edgeCount > MAX_EDGES then prune() end
			end
		end
		-- walked out of a cave or a building: the square you're in now is its way out
		local ax, ay = cellXY(last.cell)
		local bx, by = cellXY(c)
		if last.inside and not inside and math.max(math.abs(ax - bx), math.abs(ay - by)) <= MAX_JUMP then
			local m = mapStore(map)
			m.d[c] = (m.d[c] or 0) + 1
			cache = nil
		end
	end
	-- a square you've walked indoors (2026-11-23 in game: inside the Den, the arrow said "the way out" for Nartok, who
	-- stands in it: nothing said so until you'd talked to Nartok). Kept per map, at most MAX_INDOOR squares.
	if inside then
		local m = mapStore(map)
		m.i = m.i or {}
		if not m.i[c] then
			m.ni = (m.ni or 0) + 1
			if m.ni <= MAX_INDOOR then m.i[c] = true; cache = nil end
		end
	end
	if swim then
		local m = mapStore(map)
		m.w = m.w or {}
		m.w[math.floor(x * WATER_GRID) * WATER_GRID + math.floor(y * WATER_GRID)] = true
	end
	last = { map = map, cell = c, inside = inside }
end

-- the walk from a to b (map percent), as a distance: the straight line, the part of it over water you've swum in at
-- SWIM_COST (the guide's re-plan, Guide.lua)
function ns.PathWalkCost(map, ax, ay, bx, by)
	local d = math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2)
	local m = map and ns.db and ns.db.paths and ns.db.paths.maps and ns.db.paths.maps[map]
	if not (m and m.w) or d == 0 then return d end
	local n = math.max(1, math.floor(d / (50 / WATER_GRID)))   -- a look every half square
	local wet = 0
	for i = 0, n - 1 do
		local t = (i + 0.5) / n
		local x, y = (ax + (bx - ax) * t) / 100, (ay + (by - ay) * t) / 100
		if m.w[math.floor(x * WATER_GRID) * WATER_GRID + math.floor(y * WATER_GRID)] then wet = wet + 1 end
	end
	return d + d * (wet / n) * (SWIM_COST - 1)
end

-- have you walked indoors at (or right beside: an NPC stands where you may not have) this spot? x, y in map percent
function ns.PathIndoorAt(map, x, y)
	local m = map and store().maps[map]
	if not (m and m.i and x and y) then return false end
	local c = cellOf(x / 100, y / 100)
	if not c then return false end
	local cx, cy = cellXY(c)
	-- (the squares beside it only where a square is small: in the Barrens one is ~50 yards, and the inn beside Gazrog
	-- counted as where he stands, 2026-11-25; BESIDE_YD)
	local size = ns.MapYards and ns.MapYards(map)   -- (Pins.lua: { w, h } yards)
	local r = (size and size.w and size.w / GRID > BESIDE_YD) and 0 or 1
	for dx = -r, r do
		for dy = -r, r do
			local nx, ny = cx + dx, cy + dy
			if nx >= 0 and ny >= 0 and nx < GRID and ny < GRID and m.i[nx * GRID + ny] then return true end
		end
	end
	return false
end

-- indoors, steadied (2026-11-22, reviewing the learning): tunnels, gates and overhangs turn the game's IsIndoors on for
-- a moment, and walking on out of one taught a "way out" in the open. You count as indoors after INDOOR_STEADY indoor
-- samples in a row (1.5 seconds), for learning exits and for the arrow (PathVia), and as outdoors at once.
local INDOOR_STEADY = 3
local indoorRun, steadyIn, sampledAt = 0, false, nil
local prev   -- the last sample's { map, x, y, still }: to tell a boat from walking

-- you aren't moving yourself (GetUnitSpeed is 0); nil when the game can't say
local function still()
	if not GetUnitSpeed then return nil end
	local ok, s = pcall(GetUnitSpeed, "player")
	-- (2026-11-24 in game: Forever gives a secret number here at times, and comparing one is an error: can't tell)
	if not ok or type(s) ~= "number" or (issecretvalue and issecretvalue(s)) then return nil end
	return s == 0
end

local function sampleNow()
	if not on() then return end
	if known(UnitOnTaxi and UnitOnTaxi("player")) or (known(UnitIsDeadOrGhost and UnitIsDeadOrGhost("player")) and not known(UnitIsGhost("player"))) then
		last, prev = nil, nil
		return
	end
	local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(map, "player")
	if not pos then last, prev = nil, nil; return end
	local x, y = pos:GetXY()
	if not (x and y) or (x == 0 and y == 0) then last, prev = nil, nil; return end   -- no position here (as Pins.lua)
	indoorRun = (IsIndoors and IsIndoors()) and indoorRun + 1 or 0
	steadyIn = indoorRun >= INDOOR_STEADY
	sampledAt = GetTime and GetTime() or 0
	-- (2026-11-22, reviewing the learning) a jump down a cliff isn't a way back up it (the stretches have no direction):
	-- nothing is learned while you're falling, and where you land doesn't join where you jumped from. And on a boat, a
	-- zeppelin or a lift you aren't moving yourself but your position is: not walking either. Both start afresh.
	local falling = known(IsFalling and IsFalling("player"))
	local st = still()
	if st == nil and GetUnitSpeed and prev and prev.map == map then st = prev.still end   -- (the game hides your speed at times: what it last said)
	local moved = prev and prev.map == map and math.max(math.abs(x - prev.x), math.abs(y - prev.y)) or 0
	local carried = st and (moved >= 1 / GRID or (prev and prev.still and moved >= 0.1 / GRID))
	prev = { map = map, x = x, y = y, still = st }
	if falling or carried then last = nil; return end
	ns.PathSample(map, x, y, steadyIn, IsSwimming and IsSwimming() or nil)
end

-- the sampler and the arrow run several times a second: an error is reported once (your error list, the error window),
-- not every tick (2026-11-22, reviewing the learning)
local failed = {}
function ns.PathReportOnce(where, err)
	if failed[where] then return end
	failed[where] = true
	local h = geterrorhandler and geterrorhandler()
	if h then pcall(h, "Goldfang: " .. where .. " failed: " .. tostring(err)) end
end

local sampler = CreateFrame("Frame")
local acc = 0
sampler:SetScript("OnUpdate", function(_, dt)
	acc = acc + (dt or 0)
	if acc < SAMPLE then return end
	acc = 0
	local ok, err = pcall(sampleNow)
	if not ok then last = nil; ns.PathReportOnce("learning where you walk (Paths.lua)", err) end
end)
ns.PathSampler = sampler   -- (tests)

-- indoors for the arrow: the sampler's steadied answer while it's running, else the game's own
local function indoors()
	local now = GetTime and GetTime() or 0
	if sampledAt and now - sampledAt <= 2 * SAMPLE + 0.5 then return steadyIn end
	return (IsIndoors and IsIndoors()) and true or false
end

-- ---------------------------------------------------------------- using them

-- the exit you've used near a point on this map (within DOOR_NEAR): { map, x, y } or nil. The nearest; or, given where
-- you're going (tx, ty), the one on the way: the least of to it and on from it (2026-11-22, reviewing the learning: a
-- building with a front and a back door sent you out of the nearer one, whichever side the step was on)
function ns.PathDoor(map, px, py, tx, ty)
	local m = map and store().maps[map]
	if not m then return nil end
	local best, bd
	for c in both(m.d, m.pd) do
		local x, y = cellPct(c)
		local d = math.sqrt((x - px) ^ 2 + (y - py) ^ 2)
		if d <= DOOR_NEAR then
			local score = (tx and ty) and d + math.sqrt((x - tx) ^ 2 + (y - ty) ^ 2) or d
			if not bd or score < bd then best, bd = { map = map, x = x, y = y }, score end
		end
	end
	return best
end

-- neighbours of a square in the walked graph: built once per map, again when it has changed (its version moved): a
-- minute after the last build for your own walking (what you just walked can wait), or once your party's messages
-- have stopped coming for PARTY_QUIET seconds (theirs come one every 2 seconds: a burst is one build, not one each)
local graphs, graphOrder, GRAPHS_KEPT = {}, {}, 2
local routes = {}   -- map -> { g, n, r = { "s:t" -> out | false } }: route searches kept as long as their map's graph
local REBUILD, PARTY_QUIET = 60, 3
local FIRST_AT_ONCE = 2000   -- walked stretches: a map's first graph with more is built a frame at a time
local bigAt = {}             -- map -> { v, big }: whether its first graph waits, by its version
local partyAt = {}  -- map -> when your party's routes there last changed
local builds = 0    -- (tests)
-- A square's neighbours (adj[square]): one is the square itself (a number under CELLS), two are packed in one number
-- (CELLS * (first + 1) + second), three or more a list. Most walked squares have one or two: a list each was ~2 MB for
-- a well-walked map (2026-12-16, the speed check's stress session: Thousand Needles' graph, kept as one of the two
-- maps used last); a square with none isn't in adj, so "adj[c]" still says whether it's been walked
local CELLS = GRID * GRID
local function addNb(adj, a, b)
	local v = adj[a]
	if v == nil then adj[a] = b
	elseif type(v) == "number" then
		if v < CELLS then adj[a] = CELLS * (v + 1) + b
		else adj[a] = { math.floor(v / CELLS) - 1, v % CELLS, b } end
	else v[#v + 1] = b end
end
-- (pause: a build a frame at a time, ns.WalkPause)
local function build(m, v, now, pause)
	local g, n = { at = now, ver = v, adj = {} }, 0
	local adj = g.adj
	for k in both(m.e, m.pe) do
		local a, b = edgeEnds(k)
		addNb(adj, a, b)
		addNb(adj, b, a)
		if pause then n = n + 1; pause(n) end
	end
	return g
end
local function keep(map, g)
	graphs[map] = g
	-- kept for the two maps used last (where you are, and the one open on the world map): ~355 KB each on a busy map
	-- (2026-11-22, measuring the learned data's cost: all 20 maps of a long session held 7 MB)
	if graphOrder[#graphOrder] ~= map then
		for i = #graphOrder, 1, -1 do if graphOrder[i] == map then table.remove(graphOrder, i) end end
		graphOrder[#graphOrder + 1] = map
		while #graphOrder > GRAPHS_KEPT do
			local old = table.remove(graphOrder, 1)
			graphs[old], routes[old] = nil, nil
		end
	end
end
local function graph(map)
	local m = store().maps[map]
	if not m then return nil end
	local g = graphs[map]
	local now = GetTime and GetTime() or 0
	local v = ver[map] or 0
	if g and g.ver == v then return g end
	local pa = partyAt[map]
	if g and now - g.at < REBUILD and not (pa and pa >= g.at and now - pa >= PARTY_QUIET) then return g end
	-- built again a frame at a time while the last one serves (ns.WalkLater; it's a minute behind what you walk anyway):
	-- at once it was ~5 ms each minute you walked a map you know well, in whatever asked first, most often the arrow;
	-- 2026-12-07, Details > Speed. (As it's built the version it was built for is kept: a stretch walked meanwhile is
	-- in the next one.) The first on a map too, past FIRST_AT_ONCE stretches (the 2026-12-08 speed check: ~13,000 at once
	-- were a 22 ms frame): until it's ready there's no learned route there, and the straight line serves, as on a map not
	-- walked yet; a map walked less is built at once (~3 ms at most)
	local big = g ~= nil
	if not g then
		-- (its first build under way: nothing to count again; counted once per map version, not on every ask)
		if ns.WalkBusy and ns.WalkBusy("graph:" .. map) then return nil end
		local seen = bigAt[map]
		if seen and seen.v == v then
			big = seen.big
		else
			local n = 0
			for _ in both(m.e, m.pe) do n = n + 1; if n > FIRST_AT_ONCE then big = true; break end end
			bigAt[map] = { v = v, big = big }
		end
	end
	if big and ns.WalkLater and ns.WalkPause then
		local job = "graph:" .. map
		if not ns.WalkBusy(job) then
			builds = builds + 1
			local first = g == nil
			ns.WalkLater(job, function() return build(m, v, now, ns.WalkPause) end, function(ng)
				if ng and (first or graphs[map]) then keep(map, ng) end
			end)
		end
		return g
	end
	builds = builds + 1
	g = build(m, v, now)
	keep(map, g)
	return g
end

local function dist(a, b)
	local ax, ay = cellXY(a)
	local bx, by = cellXY(b)
	return math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2)
end

-- the walked square nearest a point, within r squares
local function snap(g, c, r)
	if g.adj[c] then return c end
	local cx, cy = cellXY(c)
	local best, bd
	for dx = -r, r do
		for dy = -r, r do
			-- (on the map, all four sides: 2026-11-22, reviewing the learning: past the bottom edge it wrapped to the top
			-- of the next column)
			local nx, ny = cx + dx, cy + dy
			local n = nx * GRID + ny
			if nx >= 0 and ny >= 0 and nx < GRID and ny < GRID and g.adj[n] then
				local d = dx * dx + dy * dy
				if not bd or d < bd then best, bd = n, d end
			end
		end
	end
	return best
end

-- the open list: a binary heap of f values and cells, in two arrays (the map asks for up to 8 legs at once; a table per
-- entry was thousands of tables a search for the collector, as Walk.lua's was: 2026-12-05, the stutter)
local function push(hf, hc, f, c)
	local i = #hf + 1
	hf[i], hc[i] = f, c
	while i > 1 do
		local p = math.floor(i / 2)
		if hf[p] <= hf[i] then break end
		hf[p], hf[i] = hf[i], hf[p]
		hc[p], hc[i] = hc[i], hc[p]
		i = p
	end
end
local function pop(hf, hc)
	local n = #hf
	if n == 0 then return nil end
	local topf, topc = hf[1], hc[1]
	-- (not h[1], h[n] = h[n], nil: Lua sets those right to left, so the last one was put back and never left the
	-- list; a search that ran out of squares, a step you've walked near but never reached, looped for ever and froze
	-- the game. Found 2026-11-22, reviewing the learning.)
	local tailf, tailc = hf[n], hc[n]
	hf[n], hc[n] = nil, nil
	n = n - 1
	if n == 0 then return topc, topf end
	hf[1], hc[1] = tailf, tailc
	local i = 1
	while true do
		local l, r, m = i * 2, i * 2 + 1, i
		if l <= n and hf[l] < hf[m] then m = l end
		if r <= n and hf[r] < hf[m] then m = r end
		if m == i then break end
		hf[m], hf[i] = hf[i], hf[m]
		hc[m], hc[i] = hc[i], hc[m]
		i = m
	end
	return topc, topf
end

local ROUTE_KEEP = 200
local ON_ROUTE = 2      -- squares: this close to a route found to the same place, you're on it (its rest is your route)
local ROUTE_REUSE_FOR = 60   -- seconds: a route found to a place is read along like that this long after it was found
-- a route's line (below, walkedLine): worked out with its route, a frame at a time as it is, and kept as long as it is
local walkedLine
local smoothed = setmetatable({}, { __mode = "k" })   -- route (PathRoute's) -> its line
local ROUTE_REACH = 50   -- yards: a walked route's point this close to you is reached (the arrow aims past it)

-- for PathSync.lua: the grid, the store, and "this map's routes changed" (built again when next asked for)
ns.PathKit = { grid = GRID, jump = MAX_JUMP, map = mapStore, key = edgeKey, ends = edgeEnds }
-- what's been learned, for /gf learned (Learn.lua): squares walked between and ways out, yours and your party's, all
-- maps and this one
function ns.PathStats(map)
	local s = ns.db and ns.db.paths and store()
	local out = { maps = 0, edges = 0, exits = 0, partyEdges = 0, partyExits = 0, here = 0, hereExits = 0, cap = MAX_EDGES }
	for id, m in pairs(s and s.maps or {}) do
		local e, d = edgesOf(m), 0
		for _ in pairs(m.d or {}) do d = d + 1 end
		if e > 0 or d > 0 then out.maps = out.maps + 1 end
		out.edges, out.exits = out.edges + e, out.exits + d
		for _ in pairs(m.pe or {}) do out.partyEdges = out.partyEdges + 1 end
		for _ in pairs(m.pd or {}) do out.partyExits = out.partyExits + 1 end
		if id == map then out.here, out.hereExits = e, d end
	end
	return out
end

function ns.PathGraphsKept() return graphOrder end   -- (tests)
function ns.PathGraphBuilds() return builds end      -- (tests)
local expanded = 0
function ns.PathLastSearch() return expanded end     -- (tests: squares the last route search looked at)
-- your party's routes on a map changed (PathSync.lua; kind "d": only its ways out, which the graph hasn't got). The
-- graph is built again when next used, once their messages have stopped for a moment.
function ns.PathChanged(map, kind)
	if kind == "d" then cache = nil; return end
	bump(map)
	partyAt[map] = GetTime and GetTime() or 0
end

-- A* from square s to square t (MAX_EXPAND squares at most): the route's squares as map points, or nil; and how many
-- squares it looked at. It takes squares in order of f, the way so far plus the straight line on (never more than the
-- walk), so once f passes the longest route that would be used, any route still to be found is longer: it stops there
-- (2026-11-22, reviewing the learning: a step you've walked nowhere near looked at all MAX_EXPAND squares, 14 ms on a
-- busy map, every couple of seconds for the arrow and every second for the map line). Run by ns.WalkLater (a frame at
-- a time), it pauses when the frame's share is up (ns.WalkPause)
local function search(g, s, t, straight)
	local pause = ns.WalkPause
	local n = 0
	local limit = straight * DETOUR + 2
	local gs, from, hf, hc, closed = { [s] = 0 }, {}, {}, {}, {}
	local floor, sqrt = math.floor, math.sqrt
	local tx, ty = cellXY(t)
	push(hf, hc, dist(s, t), s)
	while true do
		local cur, f = pop(hf, hc)
		if not cur or f > limit then return nil, n end
		if cur == t then break end
		if not closed[cur] then
			closed[cur] = true
			n = n + 1
			if n > MAX_EXPAND then return nil, n end
			if pause then pause(n) end
			-- (dist() inline: the squares' places worked out once each, the same sums)
			local adj, gc = g.adj[cur], gs[cur]
			local cx, cy = floor(cur / GRID), cur % GRID
			local cnt, list = 0, nil   -- (adj: one neighbour, two packed, or a list: addNb)
			if type(adj) == "number" then cnt = adj < CELLS and 1 or 2 elseif adj then cnt, list = #adj, adj end
			for k = 1, cnt do
				local nb
				if list then nb = list[k] elseif cnt == 1 then nb = adj elseif k == 1 then nb = floor(adj / CELLS) - 1
				else nb = adj % CELLS end
				if not closed[nb] then
					local nx, ny = floor(nb / GRID), nb % GRID
					local ng = gc + sqrt((cx - nx) ^ 2 + (cy - ny) ^ 2)
					local had = gs[nb]
					if not had or ng < had then
						gs[nb], from[nb] = ng, cur
						push(hf, hc, ng + sqrt((nx - tx) ^ 2 + (ny - ty) ^ 2), nb)
					end
				end
			end
		end
	end
	if gs[t] > limit then return nil, n end   -- a long way round: maybe not the only way, so not this
	local cells = { t }
	while from[cells[1]] do table.insert(cells, 1, from[cells[1]]) end
	local out = {}
	for _, c in ipairs(cells) do local x, y = cellPct(c); out[#out + 1] = { x = x, y = y } end
	return out, n
end

-- a route along squares you've walked, from a point to a point on one map (percent): { {x, y}, ... } or nil.
-- later (the map's lines: a function, called once it's found): a route not worked out yet is searched a frame at a time
-- (ns.WalkLater) and this answers nil, true meanwhile (2026-12-05, the owner's profiler while questing in a camp: the
-- minimap's legs each searched at once when the steps moved, a kill or a few yards on, ~8 ms a leg in the dry run)
-- (whether the walking map lets you walk straight from a walked square, its centre, to a place on the map, x and y in
-- map percent: not when a cliff or a ridge is between them. Where there's no walking map, or the map has no place in
-- the world, it's taken to)
local function reachesFrom(map, c, x, y)
	if not (ns.WalkLineOpen and ns.WorldOf) then return true end
	local cx, cy = cellPct(c)
	local ca, an, aw = ns.WorldOf(map, cx / 100, cy / 100)
	local cb, bn, bw = ns.WorldOf(map, x / 100, y / 100)
	if not (ca and cb) or ca ~= cb then return true end
	return ns.WalkLineOpen(ca, an, aw, bn, bw) ~= false
end
function ns.PathReachReset() for _, rc in pairs(routes) do rc.reach = nil; rc.r, rc.n, rc.toT = {}, 0, nil end end   -- (tests)
function ns.PathRoute(map, fx, fy, tx, ty, later)
	-- (a map you're not on: its graph only if it's already built. The world map open on where a flight lands built
	-- and kept that map's for the legs after it, ~0.9 MB for a well-walked one, while you were elsewhere; 2026-12-16,
	-- the speed check's stress session. Its legs are drawn from the walking map instead, Pins.lua's wayLeg)
	if map and not graphs[map] then
		local here = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
		if here and here ~= map then return nil end
	end
	local g = map and graph(map)
	if not g then return nil end
	local s = cellOf(fx / 100, fy / 100)
	local t = cellOf(tx / 100, ty / 100)
	if not (s and t) then return nil end
	local straight = dist(s, t)
	if straight < MIN_ROUTE then return nil end
	local t0 = t
	s, t = snap(g, s, 2), snap(g, t, 3)
	if not (s and t) or s == t then return nil end
	-- (a walked square the place snapped to must reach it: not one at a cliff's foot under it. 2026-12-18 in game, the
	-- owner under Darkcloud Pinnacle, the Document Chest on its top: squares walked at the foot were within the snap,
	-- the walked route to them taken as the way, and the arrow, the map and the minimap went straight up the cliff,
	-- where the walking map's way up is 1,600 yards round by the bridges. The walking map's word on the last stretch,
	-- Walk.lua's WalkLineOpen: false, no walked route)
	-- (not indoors, where you've walked inside near it: a cave's or a building's way in is the walked route's, the
	-- walking map's line from outside crossing its walls)
	local rc = routes[map]
	if not rc or rc.g ~= g then rc = { g = g, n = 0, r = {} }; routes[map] = rc end
	-- (once for each square and the place's own square, kept with the map's routes: it was asked every look, the
	-- arrow's and each of the map's legs, 2026-12-18's speed check)
	if t ~= t0 then
		local tx0, ty0 = cellOf(tx / 100, ty / 100)   -- (the place's square: its centre stands for it)
		local rk = t .. ":" .. t0
		rc.reach = rc.reach or { n = 0 }
		local ok = rc.reach[rk]
		if ok == nil then
			ok = ns.PathIndoorAt(map, tx, ty) or reachesFrom(map, t, tx, ty)
			if rc.reach.n >= ROUTE_KEEP then rc.reach = { n = 0 } end
			rc.reach[rk], rc.reach.n = ok, rc.reach.n + 1
		end
		if not ok then return nil end
	end
	local key = s .. ":" .. t
	local hit = rc.r[key]
	if hit ~= nil then return hit or nil end
	-- on a route already found to the same place: what's left of it from its point nearest you, not a new search. The
	-- key is your square, so each square you walked into searched again, the arrow's and the map's leg from you alike,
	-- while you walked the route it had found (2026-12-15, the speed check: questing in a camp +32%; the owner: "wouldn't
	-- that fix reduce the amount of things happening if they all read from the same source rather than calculating
	-- multiple times?")
	local tail = rc.toT and rc.toT[t]
	-- (one searched lately: you're walking it. An old one from elsewhere could pass by you heading round, 2026-12-16)
	if tail and tail.at and (GetTime and GetTime() or 0) - tail.at > ROUTE_REUSE_FOR then tail = nil end
	if tail and tail.route and #tail.route >= 3 then
		local r, bi, bd = tail.route, nil, nil
		for i = 1, #r do
			local d = (r[i].x - fx) ^ 2 + (r[i].y - fy) ^ 2
			if not bd or d < bd then bi, bd = i, d end
		end
		if bd and bd <= (ON_ROUTE * 100 / GRID) ^ 2 and bi < #r - 1 then
			local sl = tail.sl[bi]
			if not sl then
				sl = {}
				for i = bi, #r do sl[#sl + 1] = r[i] end
				tail.sl[bi] = sl
			end
			return sl
		end
	end
	local function found(out)   -- (the newest route to each place: the next squares along it read from it)
		if not out then return end
		rc.toT = rc.toT or {}
		rc.toT[t] = { route = out, sl = {}, at = GetTime and GetTime() or 0 }
	end
	if later and ns.WalkLater and ns.WalkPause then
		-- (one search a place, from where you were when it began, and none queued in a fight: the searches wait for the
		-- fight's end, and the arrow asked from every square you crossed in it, a search each. 2026-12-18, the owner's
		-- Goldfang Perf: 28 frames of walking searches after every fight's end, ~27 ms each fight, the biggest part of
		-- Goldfang's there. Straight at it meanwhile, as while any search runs)
		if ns.InCombat and ns.InCombat() then return nil, true end
		local job = "path:" .. map .. ":" .. t
		if not ns.WalkBusy(job) then
			ns.WalkLater(job, function()
				local out, n = search(g, s, t, straight)
				if out and ns.PullLine then smoothed[out] = walkedLine(map, g, out, ns.WalkPause) end
				return out, n
			end, function(out, n)
				expanded = n or 0
				local kept = routes[map]
				if kept and kept.g == g then
					if kept.n >= ROUTE_KEEP then kept.r, kept.n, kept.toT = {}, 0, nil end   -- (full: started again, so it's kept)
					kept.n = kept.n + 1
					kept.r[key] = out or false
					if kept == rc then found(out) end
				end
				if type(later) == "function" then later() end
			end)
		end
		return nil, true
	end
	local out, n = search(g, s, t, straight)
	expanded = n
	if rc.n < ROUTE_KEEP then rc.n = rc.n + 1; rc.r[key] = out or false end
	found(out)
	return out
end

-- the map's line along a walked route, as it's walked (2026-12-06, the owner: the learned-path lines showed square
-- corners): the fewest points it bends at, each straight line between them kept to where you've walked, every point of
-- it within NEAR_SQUARE of a square you've walked, and over ground you can walk (the walking map, Walk.lua, where
-- there's one: no cliff, wall or ridge crossed, tools/terrain.py WALLS included); each bend's corner cut a little where
-- the cut keeps to the same (Walk.lua's ns.PullLine, as the walking map's own ways). Was: the fewest points within half
-- a square (Douglas-Peucker), which kept the grid's stair-steps and could cut over ground nobody walked
local CUT_SQUARES = 2      -- a bend's corner cut at most this many squares from it
local NEAR_SQUARE = 0.8    -- squares: how far a line's points can be from a walked square's center (~20 yards)
local function nearWalked(adj, sx, sy)   -- (a point in squares)
	local cx, cy = math.floor(sx), math.floor(sy)
	if cx >= 0 and cy >= 0 and cx < GRID and cy < GRID and adj[cx * GRID + cy] then return true end
	local r2 = NEAR_SQUARE * NEAR_SQUARE
	for dx = -1, 1 do
		for dy = -1, 1 do
			local x, y = cx + dx, cy + dy
			if (dx ~= 0 or dy ~= 0) and x >= 0 and y >= 0 and x < GRID and y < GRID and adj[x * GRID + y]
				and (x + 0.5 - sx) ^ 2 + (y + 0.5 - sy) ^ 2 <= r2 then return true end
		end
	end
	return false
end
walkedLine = function(map, g, pts, pause)
	local X, Y = {}, {}
	for i, p in ipairs(pts) do X[i], Y[i] = p.x * GRID / 100, p.y * GRID / 100 end
	local adj = g.adj
	-- (the walking map, where there's one for this map: a line in map percent is a line in world yards, Common.lua)
	local cont = ns.WorldOf and ns.WalkLineClear and ns.WorldOf(map, 0.5, 0.5)
	if cont and not (ns.WalkHasMap and ns.WalkHasMap(cont)) then cont = nil end
	local function open(x0, y0, x1, y1)
		local len = math.sqrt((x1 - x0) ^ 2 + (y1 - y0) ^ 2)
		local n = math.max(1, math.ceil(len * 8))   -- (a look each eighth of a square)
		for k = 0, n do
			if not nearWalked(adj, x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) then return false end
		end
		if cont then
			local _, an, aw = ns.WorldOf(map, x0 / GRID, y0 / GRID)
			local _, bn, bw = ns.WorldOf(map, x1 / GRID, y1 / GRID)
			if an and bn and not ns.WalkLineClear(cont, an, aw, bn, bw) then return false end
		end
		return true
	end
	local rx, ry = ns.PullLine(X, Y, open, CUT_SQUARES, pause)
	local out = {}
	for i = 1, #rx do out[i] = { x = rx[i] * 100 / GRID, y = ry[i] * 100 / GRID } end
	out[1], out[#out] = pts[1], pts[#pts]   -- (the ends exactly)
	return out
end

-- the map's line for one leg (2026-11-22, the owner: "yes draw the learned path on the map too"): the points from a
-- point to a point on one map (percent), along the route you've walked where there is one, the ends included:
-- { {x, y}, ... } (2 points: straight), and whether it follows a walked route
function ns.PathLine(map, fx, fy, tx, ty, later)
	local r, pending
	if on() then r, pending = ns.PathRoute(map, fx, fy, tx, ty, later) end
	if pending then return { { x = fx, y = fy }, { x = tx, y = ty } }, false, true end   -- (a third value only then)
	if not r or #r < 3 then return { { x = fx, y = fy }, { x = tx, y = ty } }, false end
	-- (the route's own line worked out once and kept with it: the map's leg from you is asked for again each few yards
	-- you go, the same route; 2026-12-06, the speed check: worked out each time, the minimap's walk did 60% more)
	local line = smoothed[r]
	if not line then
		local g = graph(map)
		line = (g and ns.PullLine) and walkedLine(map, g, r) or r
		smoothed[r] = line
	end
	-- (its ends are the squares nearest the two points, the points' own when they're walked: the points instead)
	local pts = { { x = fx, y = fy } }
	for i = 2, #line - 1 do pts[#pts + 1] = line[i] end
	pts[#pts + 1] = { x = tx, y = ty }
	return pts, true
end

-- two points (map percent) in the same building or cave, when both are indoors: this close
local function sameInside(ax, ay, bx, by) return math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2) <= DOOR_NEAR end

-- the map's line for one leg, by the ways out and in (2026-11-22, the owner: quest givers inside buildings, the arrow
-- should go to the door first): out of where a is by its learned way out (ain: a is indoors), along the walked route,
-- then in by the way in nearest b (bin: b is indoors); straight between two points in the same building.
-- { {x, y}, ... }, the ends included; and true while its walked route is still being searched (later: ns.PathRoute's)
function ns.PathLeg(map, ax, ay, ain, bx, by, bin, later)
	if ain and bin and sameInside(ax, ay, bx, by) then return { { x = ax, y = ay }, { x = bx, y = by } } end
	local pending
	local out = ain and ns.PathDoor(map, ax, ay, bx, by) or nil
	local into = bin and ns.PathDoor(map, bx, by, ax, ay) or nil
	local pts = { { x = ax, y = ay } }
	if out then pts[2] = out end
	local from = out or pts[1]
	local to = into or { x = bx, y = by }
	if not (from.x == to.x and from.y == to.y) then
		local line, _, wait = ns.PathLine(map, from.x, from.y, to.x, to.y, later)
		for i = 2, #line do pts[#pts + 1] = line[i] end
		pending = wait
	end
	if into then pts[#pts + 1] = { x = bx, y = by } end
	if pending then return pts, true end   -- (a second value only then)
	return pts
end

-- where the arrow should point on the way to a target ({area|map, x, y, inside}): the way out of where you are, the way
-- into where it is (inside: it stands indoors), or the next bend of a walked route; nil to point straight at it.
-- { map, x, y, kind = "door" | "route", into = true (the way in) }
function ns.PathVia(t)
	if not t then return nil end
	local learning = on()   -- (off: no ways in or out, no walked routes; camps are still gone round, Danger.lua)
	local now = GetTime and GetTime() or 0
	local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local youIn = indoors()
	-- the same answer for 2 seconds, while you're on the same map and still in (or out) (2026-11-22, reviewing the
	-- learning: it said "the way out" for up to 2 seconds after you'd stepped outside)
	if cache and cache.t == t and now - cache.at < 2 and cache.map == map and cache.inside == youIn then return cache.via end
	local via
	local searching, straightOn   -- (its walked route still being searched: below; it goes straight there)
	local pos = map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(map, "player")
	local tmap = t.map or (ns.qdb and ns.qdb.maps and ns.qdb.maps[t.area])
	if pos and tmap == map then
		local px, py = pos:GetXY()
		px, py = px * 100, py * 100
		-- (an NPC or object you found indoors: Learn.lua, via the guide's step; or an NPC where you've walked indoors:
		-- a trainer in the Den before you'd talked to them. Not a mob's spawn: one on the rock above a cave isn't in it)
		-- (not one you found outdoors there: t.outside, Guide.lua)
		local tin = learning and not t.outside and (t.inside or (t.npc and ns.PathIndoorAt(map, t.x, t.y))) or false
		if youIn and tin and sameInside(px, py, t.x, t.y) then   -- in the same building: straight at it
			cache = { t = t, at = now, map = map, inside = youIn }
			return nil
		end
		if youIn and learning then
			local d = ns.PathDoor(map, px, py, t.x, t.y)
			-- (only a way out nearer you than what you're after: one farther off means it's most likely in here with you,
			-- somewhere you haven't walked yet. 2026-11-27 in game, the owner: "arrow saying hes outside but hes inside",
			-- Jorin Croge 26 yd off in Bandarion Keep, "42 yd the way out")
			if d and (d.x - px) ^ 2 + (d.y - py) ^ 2 >= (t.x - px) ^ 2 + (t.y - py) ^ 2 then d = nil end
			if d then via = { map = map, x = d.x, y = d.y, kind = "door" } end
		elseif tin then
			local d = ns.PathDoor(map, t.x, t.y, px, py)
			if d then via = { map = map, x = d.x, y = d.y, kind = "door", into = true } end
		end
		if not via and learning then
			-- (a walked route not searched yet is searched a frame at a time, ns.PathRoute's later: straight at the step
			-- till it's found, a few frames, and asked again at the next look. Searched at once, it was ~13 ms in the
			-- frame a new step was shown, on top of the Next box's redraw; 2026-12-07, Details > Speed)
			local r
			r, searching = ns.PathRoute(map, px, py, t.x, t.y, true)
			if r and #r >= 3 then
				-- the route's points you've reached are behind you: the one nearest you and those before it, and any
				-- within ROUTE_REACH of you (2026-12-02 in game, the owner: "the arrow doesn't swap soon enough ... I'm
				-- close to it and kinda past it, I think the radius for me getting there needs to be bigger": by the
				-- road to the zeppelin it held "42 yd along your route" on the square where the walked route was joined,
				-- off to your side, though straight on was the way)
				local size = ns.MapYards and ns.MapYards(map)
				local sx = size and size.w > 0 and size.w / 100 or 50   -- (yards a map percent across and down)
				local sy = size and size.h > 0 and size.h / 100 or 50
				local function yd(p) return math.sqrt(((p.x - px) * sx) ^ 2 + ((p.y - py) * sy) ^ 2) end
				local first, near = 1, nil
				for i = 1, #r do
					local d = yd(r[i])
					if not near or d < near then first, near = i, d end
				end
				while first < #r and yd(r[first]) <= ROUTE_REACH do first = first + 1 end
				-- the farthest point the walked route reaches in a near-straight line from you (string-pulling), off
				-- the line by no more than half a square plus how far you are from the route: beside it, walking on
				-- beside it is as good as walking on it; it's a bend that's followed
				local slack = 100 / GRID + (near or 0) / ((sx + sy) / 2)
				local pick = r[first]
				for i = first + 1, #r do
					local ok = true
					local ax, ay, bx, by = px, py, r[i].x, r[i].y
					local len = math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2)
					for j = first, i - 1 do
						local cx, cy = r[j].x, r[j].y
						local off = len > 0 and math.abs((bx - ax) * (ay - cy) - (ax - cx) * (by - ay)) / len or 0
						if off > slack then ok = false; break end
					end
					if not ok then break end
					pick = r[i]
				end
				local last = r[#r]
				if not (pick.x == last.x and pick.y == last.y) then via = { map = map, x = pick.x, y = pick.y, kind = "route" }
				else straightOn = true end   -- (you've walked it, straight there: ns.PathStraight)
			end
		end
		-- outdoors, round a camp of mobs well over you on the way to the next point (Danger.lua; 2026-11-25, the owner:
		-- "shouldn't the pathing just avoid those areas rather than have me walk through them?")
		if not youIn and ns.DangerVia then
			local hx, hy = via and via.x or t.x, via and via.y or t.y
			-- (with a walking map its search goes round them, over ground you can walk: Arrow.lua's ns.WayTerrain. A route
			-- you've walked before that goes through one gives way to it)
			local mapped = ns.WayTerrain and ns.WalkHasMap and ns.WalkHasMap((ns.PlayerWorld())) and not (via and via.kind == "door")
			local d = (via or not mapped) and ns.DangerVia(map, px, py, hx, hy)
			if d and mapped then via = nil
			elseif d then via = { map = map, x = d.x, y = d.y, kind = "danger", camp = d.camp } end
		end
	end
	if searching then return via end   -- (not kept: asked again till the search is done)
	cache = { t = t, at = now, via = via, map = map, inside = youIn, straight = straightOn }
	return via
end
-- you've walked from here to t, straight there: no wall between, whatever the walking map says (Arrow.lua's WayTerrain)
function ns.PathStraight(t) return cache ~= nil and cache.t == t and cache.via == nil and cache.straight == true end

-- ---------------------------------------------------------------- spawn groups

local GROUP_R, GROUP_MIN = 4, 3   -- map percent, spawns: a group is this many within this of each other
local GROUP_D = 3                 -- map percent: a group this far off counts half as much as one where you stand
local ASIDE_QUIET, ASIDE_FOR = 60, 300   -- seconds: at a group with nothing to kill this long, it's set aside this long
local ASIDE_R = 2.5               -- map percent: groups centred this close to one set aside are set aside with it

-- groups set aside, worked out until their mobs respawn: { {area, x, y, until}, ... } (2026-11-23, the owner: "I'm
-- waiting on respawns as there arent many mobs"; "1 minute and 5 minutes is fine")
local aside = {}
local function isAside(area, x, y, now)
	for i = #aside, 1, -1 do
		local a = aside[i]
		if now >= a[4] then table.remove(aside, i)
		elseif a[1] == area and (a[2] - x) ^ 2 + (a[3] - y) ^ 2 <= ASIDE_R ^ 2 then return true end
	end
	return false
end
function ns.SpawnAside(area, x, y, secs)
	local now = GetTime and GetTime() or 0
	aside[#aside + 1] = { area, x, y, now + (secs or ASIDE_FOR) }
end

-- a mob whose spots here make no group (a named one at one of a few places: 2026-12-12 in game, the owner in the
-- building at Jailor Eston's nearer spot of two, the jailor at the other: "telling me to go here but the jailor isnt
-- here?"): the nearest spot not set aside (every one is: the nearest), { x, y }; watched as a group is (ns.SpawnWatch,
-- where.spot), SPOT_QUIET seconds at it with the mob not in view and it's set aside, the next one then
local SPOT_R, SPOT_QUIET = 1.5, 15   -- map percent round the spot that's "at it"; seconds there with nothing in view
function ns.SpawnSpot(pts, px, py, area)
	if not pts or #pts < 4 then return nil end
	local now = GetTime and GetTime() or 0
	local bi, bd, ai, ad
	for i = 1, #pts - 1, 2 do
		local d = px and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or 0
		if not ad or d < ad then ai, ad = i, d end
		if not (area and isAside(area, pts[i], pts[i + 1], now)) and (not bd or d < bd) then bi, bd = i, d end
	end
	local i = bi or ai
	return { x = pts[i], y = pts[i + 1] }
end

-- the group of spawn points on your map (x, y in percent) worth going to: the most spawns for the walk (n / (1 + d /
-- GROUP_D); 2026-11-23 in game: the arrow went to 3 Scorpid Worker spawns by the Den while the valley had 7),
-- passing over groups set aside (area: your map's) unless every one is; nil if no group (the nearest point instead).
-- For the objectives of a kill or collect step (2026-11-22 in game: Sting of the Scorpid pointed at one Scorpid Worker
-- spawn on the rock above the Den, 29 yards through the cave roof; the quest log's own hint was out in the valley)
-- (each spawn list's groups, where you are aside, worked out once: { cx, cy, n, ... } by the list. 2026-12-06, the
-- owner's profiler at 23 in the Barrens, "getting stutters": every spawn against every other, each guide redraw, for
-- each mob of the step, ~2 ms of each redraw with a few hundred spawns. Spawn lists aren't changed once made: QuestDB.lua's
-- are shared and read-only, Learn.lua's LearnedSpawns kept while what you found is as it was)
local groupsOf = setmetatable({}, { __mode = "k" })
local function groups(pts)
	local g = groupsOf[pts]
	if g and g.len == #pts then return g end
	g = { len = #pts }
	-- (each spawn's neighbours from the squares round it, GROUP_R across, summed in the list's order as before: a list of
	-- a few hundred was every spawn against every other)
	local grid = {}
	for i = 1, #pts - 1, 2 do
		local key = math.floor(pts[i] / GROUP_R) * 1000 + math.floor(pts[i + 1] / GROUP_R)
		local l = grid[key]
		if not l then l = {}; grid[key] = l end
		l[#l + 1] = i
	end
	-- (a share a frame in a guide pass, every ten spawns: a list of a few hundred was ~3 ms in one go; 2026-12-29)
	local pause, r2 = ns.GuideSlice, GROUP_R ^ 2
	local near = {}
	for i = 1, #pts - 1, 2 do
		if i % 20 == 19 and pause then pause("where its mobs mostly are") end
		local x, y = pts[i], pts[i + 1]
		local gx, gy = math.floor(x / GROUP_R), math.floor(y / GROUP_R)
		local m = 0
		for cx = gx - 1, gx + 1 do
			for cy = gy - 1, gy + 1 do
				local l = grid[cx * 1000 + cy]
				for t = 1, l and #l or 0 do
					local j = l[t]
					local dx, dy = pts[j] - x, pts[j + 1] - y
					if dx * dx + dy * dy <= r2 then m = m + 1; near[m] = j end
				end
			end
		end
		if m >= GROUP_MIN then
			for t = m + 1, #near do near[t] = nil end
			table.sort(near)
			local sx, sy = 0, 0
			for t = 1, m do sx, sy = sx + pts[near[t]], sy + pts[near[t] + 1] end
			local k = #g
			g[k + 1], g[k + 2], g[k + 3] = sx / m, sy / m, m
		end
	end
	-- (the groups biggest first, then in the list's order: a group can't score more than its spawns, so the look stops
	-- at the first smaller than the best so far)
	local order = {}
	g.x0, g.x1, g.y0, g.y1 = math.huge, -math.huge, math.huge, -math.huge   -- (the box round the groups' middles)
	for k = 1, #g, 3 do
		order[#order + 1] = k
		g.x0, g.x1, g.y0, g.y1 = math.min(g.x0, g[k]), math.max(g.x1, g[k]), math.min(g.y0, g[k + 1]), math.max(g.y1, g[k + 1])
	end
	table.sort(order, function(a, b) if g[a + 2] ~= g[b + 2] then return g[a + 2] > g[b + 2] end return a < b end)
	g.order = order
	groupsOf[pts] = g
	return g
end
function ns.SpawnGroup(pts, px, py, area)
	if not pts or #pts < 2 then return nil end
	local now = GetTime and GetTime() or 0
	local best, bs, any, as
	local g = groups(pts)
	-- (no group is nearer you than the box round them: none scores more than its spawns over that)
	local dbox = px and #g > 0 and math.sqrt(math.max(g.x0 - px, 0, px - g.x1) ^ 2 + math.max(g.y0 - py, 0, py - g.y1) ^ 2) or 0
	for _, k in ipairs(g.order) do
		local cx, cy, n = g[k], g[k + 1], g[k + 2]
		if bs and n / (1 + dbox / GROUP_D) < bs then break end
		local d = px and math.sqrt((cx - px) ^ 2 + (cy - py) ^ 2) or 0
		local score = n / (1 + d / GROUP_D)
		if not as or score > as or (score == as and k < any) then any, as = k, score end
		if not (area and isAside(area, cx, cy, now)) and (not bs or score > bs or (score == bs and k < best)) then best, bs = k, score end
	end
	local k = best or any
	return k and { x = g[k], y = g[k + 1], n = g[k + 2] } or nil
end

-- the watch (Guide.lua's tick, every few seconds): at the step's group (where.group) with none of its mobs (ids) to
-- kill in view for ASIDE_QUIET seconds, it's set aside; true when it was (the guide then looks again). Not in combat,
-- and only with enemy nameplates on (else nothing would ever be "in view")
local quiet
function ns.SpawnWatch(where, ids, px, py, now)
	now = now or (GetTime and GetTime() or 0)
	if not (where and where.group and ids and px) then quiet = nil; return false end
	local key = where.area .. ":" .. where.x .. "," .. where.y
	local r = where.spot and SPOT_R or GROUP_R
	local here = (where.x - px) ^ 2 + (where.y - py) ^ 2 <= r ^ 2
	local plates = not GetCVar or GetCVar("nameplateShowEnemies") ~= "0"
	local busy = known(UnitAffectingCombat and UnitAffectingCombat("player")) or (ns.WantedInView and ns.WantedInView(ids) > 0)
	if not here or not plates or busy then quiet = nil; return false end
	if not quiet or quiet.key ~= key then quiet = { key = key, since = now }; return false end
	if now - quiet.since < (where.spot and SPOT_QUIET or ASIDE_QUIET) then return false end
	quiet = nil
	ns.SpawnAside(where.area, where.x, where.y)
	return true
end
