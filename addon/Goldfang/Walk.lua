-- Where you can walk (2026-12-01, the owner, sent from the Barrens' edge to Frang in the Valley of Trials, 848 yards in a
-- straight line over the mountains and 2,404 on foot, Razor Hill's trainer 1,983 on foot: "this is dumb ... can you do
-- some research on paths that are possible?", then "I want to avoid odd routes being offered to users where we can,
-- what ever we can do without user data we should"). WalkData.lua (tools/terrain.py, from WoW Forever's own terrain):
-- per continent, 50-yard cells, each a character saying whether you can be there, whether its east and south sides
-- can be crossed, and whether it's water (a swim). The way between two points is the cheapest over those cells
-- (Dijkstra; diagonals where both ways round are open; a swim costs SWIM more), in yards.
-- Terrain only: a city's walls and lifts are models (Thunder Bluff's lifts: LINKS joins them).
local _, ns = ...

local ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
local SWIM = 1.5        -- a cell of water costs this many times a cell of ground
local NEAR_CELLS = 3    -- a point on a cell you can't be in: the nearest one you can within this many cells
local MAX_NODES = 60000 -- cells looked at, at most, in one search
-- a search a frame at a time (2026-12-02 in game, the owner: "the latest releases ... are making me stutter"; the
-- profiler had Goldfang and the guide at 360-380 ms a frame: a search to its limit took 130 ms in one go, and the
-- nearest-service and travel lookups ran one each time you'd gone 25 yards): ns.WalkLater's searches run BUDGET_MS a
-- frame (ns.WalkPump, on every frame while there are any), the answer when they're done. 2026-12-05, the owner's
-- profiler running round the Barrens: Goldfang over 1 ms 155 times in 30 s; a frame with a search in it was always 2 ms,
-- so the share is under 1 ms now (a search takes more frames, the same work in all)
local BUDGET_MS = 0.7
local CHECK_EVERY = 64   -- cells between looks at the clock
local clockMs = debugprofilestop or function() return os.clock() * 1000 end
local sliceEnd            -- (while ns.WalkPump runs one: when this frame's share is up; nil: a search all at once)
local function pause(seen)
	if sliceEnd and seen % CHECK_EVERY == 0 and clockMs() > sliceEnd then coroutine.yield() end
end
ns.WalkPause = pause   -- (other searches run by ns.WalkLater: Paths.lua's walked routes)

-- per character: can be there, east side open, south side open, water
local THERE, EAST, SOUTH, WET = {}, {}, {}, {}
for i = 1, #ALPHABET do
	local b, v = ALPHABET:byte(i), i - 1
	THERE[b] = v % 2 == 1
	EAST[b] = math.floor(v / 2) % 2 == 1
	SOUTH[b] = math.floor(v / 4) % 2 == 1
	WET[b] = math.floor(v / 8) % 2 == 1
end

local RUN_MARKS = { [("~"):byte()] = 1, [("^"):byte()] = 2, [("|"):byte()] = 3 }

-- ---------------------------------------------------------------- rocks on the ground
-- 2026-12-14 in game, the owner in Thousand Needles, the arrow and the map's line straight into a mesa: "path is not
-- going around this, more pathing issues is concerning". The mesa is one of the game's models (a rock on the terrain,
-- ~20 yards across at its foot), too small for the 50-yard cells: each rock standing in open ground is a disc
-- (tools/terrain.py model_discs, WalkData.lua's o), and the straight lines the arrow and the map take keep DISC_CLEAR
-- yards clear of them (WalkLineOpen, the way drawn). The walk itself (its length, the travel times) is the cells'
local DISC_CLEAR = 2.5   -- yards (tools/terrain.py DISC_CLEAR)
local DISC_REC = 6       -- bytes a disc: its cell (3), where in it from the north and the west edges (64ths), radius (half yards)
-- the discs as records in cell order (g.ds) and where each row's start (g.dr: 2 bytes a row, the row's first record)
local function readDiscs(g, o, idx)
	local recs, k, i, n = {}, 0, 1, 0
	while i <= #o do
		local d = 0
		repeat
			local v = idx[o:byte(i)]
			i = i + 1
			d = d * 32 + v % 32
		until v < 32
		k = k + d
		n = n + 1
		recs[n] = string.char(math.floor(k / 65536), math.floor(k / 256) % 256, k % 256,
			idx[o:byte(i)], idx[o:byte(i + 1)], idx[o:byte(i + 2)])
		i = i + 3
	end
	-- (row r's records start at the first whose cell is in row r or after: rows 0 to g.r, the last the end)
	local r, rows = 0, {}
	for j = 1, n + 1 do
		local row = j <= n and math.floor(((recs[j]:byte(1) * 256 + recs[j]:byte(2)) * 256 + recs[j]:byte(3)) / g.c) or g.r
		while r <= row and r <= g.r do
			rows[#rows + 1] = string.char(math.floor((j - 1) / 256), (j - 1) % 256)
			r = r + 1
		end
	end
	g.ds, g.dr = table.concat(recs), table.concat(rows)
end

-- the first disc (its centre north, west and radius in yards) the straight line from (ax, ay) to (bx, by) (world
-- yards) comes nearer than DISC_CLEAR to, or as near its middle as the nearer end already is, whichever is less (from
-- beside a rock a line may leave it, never go further in; strict: the clearance only, a point's own test); nil when
-- it's clear
local function discOn(g, ax, ay, bx, by, strict)
	local ds = g.ds
	if not ds or ds == "" then return nil end
	local cell, C, floor = g.cell, g.c, math.floor
	local r0, r1 = floor((g.n - math.max(ax, bx)) / cell) - 1, floor((g.n - math.min(ax, bx)) / cell) + 1
	local c0, c1 = floor((g.w - math.max(ay, by)) / cell) - 1, floor((g.w - math.min(ay, by)) / cell) + 1
	if r0 < 0 then r0 = 0 end
	if r1 > g.r - 1 then r1 = g.r - 1 end
	local dx, dy = bx - ax, by - ay
	local ll = dx * dx + dy * dy
	local dr = g.dr
	for r = r0, r1 do
		local h1, l1, h2, l2 = dr:byte(r * 2 + 1, r * 2 + 4)
		local from, to = h1 * 256 + l1, h2 * 256 + l2 - 1
		local lo, hi = r * C + c0, r * C + c1   -- (the cells looked at, as the records have them)
		if c0 < 0 then lo = r * C end
		while to - from > 4 do   -- (a long row: by halves to the first one there; the discs west of it were most of the work)
			local mid = floor((from + to) / 2)
			local k1, k2, k3 = ds:byte(mid * DISC_REC + 1, mid * DISC_REC + 3)
			if (k1 * 256 + k2) * 256 + k3 < lo then from = mid + 1 else break end
		end
		for j = from, to do
			local p = j * DISC_REC
			local k1, k2, k3, a, b, rr = ds:byte(p + 1, p + DISC_REC)
			local key = (k1 * 256 + k2) * 256 + k3
			if key > hi then break end
			if key >= lo then
				local col = key - r * C
				local x, y, rad = g.n - (r + (a + 0.5) / 64) * cell, g.w - (col + (b + 0.5) / 64) * cell, rr / 2
				local t = ll > 0 and ((x - ax) * dx + (y - ay) * dy) / ll or 0
				if t < 0 then t = 0 elseif t > 1 then t = 1 end
				local d = math.sqrt((ax + dx * t - x) ^ 2 + (ay + dy * t - y) ^ 2)
				local lim = rad + DISC_CLEAR
				if not strict then lim = math.min(lim, math.sqrt((ax - x) ^ 2 + (ay - y) ^ 2), math.sqrt((bx - x) ^ 2 + (by - y) ^ 2)) end
				if d < lim - 0.01 then return x, y, rad end
			end
		end
	end
	return nil
end

-- a cell's links (a lift, a gap, a drop, a way found) are numbers, the cell it goes to * LINK + its cost in tenths of a cell:
-- one link the number itself, more a list of them (2026-12-26: a table a link was 300 KB of the map's memory)
local LINK = 4096
local function addLink(links, a, b, cost)
	local v, was = b * LINK + cost, links[a]
	if not was then links[a] = v
	elseif type(was) == "number" then links[a] = { was, v }
	else was[#was + 1] = v end
end
-- where the line of the way between two cells starts in the map's text, by both (a * PAIR + b; less than 0: read from its
-- other end), read when it's walked (wayLine)
local PAIR = 1048576
local maps = {}   -- continent -> { n, w, r, c, cell, s } (s: one character a cell)
local function grid(cont)
	local g = maps[cont]
	if g ~= nil then return g or nil end
	local d = ns.walkData and ns.walkData[cont]
	if not d then maps[cont] = false; return nil end
	-- (runs of 4 or more: a mark, the character, and the count less 4 in base 64: "~" one character, "^" two, "|"
	-- three. 2026-12-14: "~" and three always before; tools/terrain.py encode)
	local idx = {}
	for i = 1, #ALPHABET do idx[ALPHABET:byte(i)] = i - 1 end
	local parts, i, s = {}, 1, d.d
	while i <= #s do
		local k = RUN_MARKS[s:byte(i)]
		if k then
			local n = 0
			for e = 1, k do n = n * 64 + idx[s:byte(i + 1 + e)] end
			parts[#parts + 1] = string.rep(s:sub(i + 1, i + 1), n + 4)
			i = i + 2 + k
		else
			local j = s:find("[~^|]", i) or (#s + 1)
			parts[#parts + 1] = s:sub(i, j - 1)
			i = j
		end
	end
	g = { n = d.n, w = d.w, r = d.r, c = d.c, cell = d.cell, s = table.concat(parts), links = {} }
	readDiscs(g, d.o or "", idx)
	-- the links: a lift's two ends, a gap the terrain can't show, a way found; or a drop you can walk off and not climb
	-- back (one way, 2026-12-15). tools/terrain.py encode_links
	local s, i = d.l or "", 1
	local function digits()   -- (a number of any size: base 32, 32 more on all its characters but the last)
		local v, c = 0, nil
		repeat
			c = idx[s:byte(i)]
			i = i + 1
			v = v * 32 + c % 32
		until c < 32
		return v
	end
	local a = 0
	while i <= #s do
		a = a + digits()
		local z = digits()
		local b, c = z % 2 == 1 and a - (z + 1) / 2 or a + z / 2, idx[s:byte(i)] * 64 + idx[s:byte(i + 1)]
		i = i + 2
		addLink(g.links, a, b, math.floor(c / 2))
		if c % 2 == 0 then addLink(g.links, b, a, math.floor(c / 2)) end
	end
	-- (2026-12-16: "a,b:" and its points, the way's line from a's end, each two numbers of three characters: half yards
	-- south of the map's north edge and west of its west edge. A link found on the quads and the models' floors, a
	-- mesa's top over its rope bridges: the way drawn follows it; tools/terrain.py fine_ways)
	g.via, g.v = {}, d.v or ""
	for a, b, at in g.v:gmatch("(%d+),(%d+):()") do
		a, b = tonumber(a), tonumber(b)
		g.via[a * PAIR + b], g.via[b * PAIR + a] = at, -at
	end
	-- (2026-12-26, the ways in: a place a wall stands before within its 50 yards has its cell to itself, and its ways from
	-- the cells round it, along the ground's own way in; tools/terrain.py ways_in, encode_ways)
	g.way, g.p = {}, d.p or ""
	s, i, a = g.p, 1, 1
	while i <= #s do
		a = a + digits()
		local at = i
		i = i + 3
		for _ = 1, idx[s:byte(at)] do
			local o = idx[s:byte(i)]
			local b = a + (math.floor(o / 7) - 3) * g.c + o % 7 - 3
			local cost = idx[s:byte(i + 1)] * 64 + idx[s:byte(i + 2)]
			addLink(g.links, a, b, cost)
			addLink(g.links, b, a, cost)
			local line = at * PAIR + i + 3
			g.way[a * PAIR + b], g.way[b * PAIR + a] = line, -line
			i = i + 4 + 2 * idx[s:byte(i + 3)]
		end
	end
	maps[cont] = g
	return g
end
ns.WalkGrid = grid   -- (tests)
-- is there a walking map for the continent (without reading it in)
function ns.WalkHasMap(cont) return ns.walkData ~= nil and ns.walkData[cont] ~= nil end

local function at(g, i) return g.s:byte(i) end

-- the line of the way from cell a to cell b, its points from a's end ({ { n, w }, ... }); nil: it has none
local function wayLine(g, a, b)
	local key = a * PAIR + b
	local v = g.via[key] or g.way[key]
	if not v then return nil end
	local p, back, pts = nil, v < 0, {}
	local function num(i) return ALPHABET:find(p:sub(i, i), 1, true) - 1 end
	if back then v, a = -v, b end
	if g.via[key] then
		p = g.v
		for k = v, (p:find(";", v, true) or #p + 1) - 6, 6 do
			pts[#pts + 1] = { g.n - (num(k) * 4096 + num(k + 1) * 64 + num(k + 2)) / 2,
				g.w - (num(k + 3) * 4096 + num(k + 4) * 64 + num(k + 5)) / 2 }
		end
	else   -- (its first point in the place's cell, in 64ths of it, then each from the last, 2 yards a step)
		p = g.p
		local first, i = math.floor(v / PAIR), v % PAIR
		local x = g.n - (math.floor((a - 1) / g.c) + (num(first + 1) + 0.5) / 64) * g.cell
		local y = g.w - ((a - 1) % g.c + (num(first + 2) + 0.5) / 64) * g.cell
		pts[1] = { x, y }
		for k = i + 1, i + 2 * num(i), 2 do
			x, y = x - (num(k) - 32) * 2, y - (num(k + 1) - 32) * 2
			pts[#pts + 1] = { x, y }
		end
	end
	if back then
		for k = 1, math.floor(#pts / 2) do pts[k], pts[#pts + 1 - k] = pts[#pts + 1 - k], pts[k] end
	end
	return pts
end

-- the cell index of a world point (north, west yards), or nil off the map
local function cellOf(g, wx, wy)
	local r, c = math.floor((g.n - wx) / g.cell), math.floor((g.w - wy) / g.cell)
	if r < 0 or c < 0 or r >= g.r or c >= g.c then return nil end
	return r * g.c + c + 1
end

-- the nearest cell you can be in, from a world point (a spot by a cliff or in a building lands on its cell's edge)
local function standOn(g, wx, wy)
	local i = cellOf(g, wx, wy)
	if not i then return nil end
	if THERE[at(g, i)] then return i end
	local r0, c0 = math.floor((i - 1) / g.c), (i - 1) % g.c
	local best, bd
	for dr = -NEAR_CELLS, NEAR_CELLS do
		for dc = -NEAR_CELLS, NEAR_CELLS do
			local r, c = r0 + dr, c0 + dc
			if r >= 0 and c >= 0 and r < g.r and c < g.c then
				local j = r * g.c + c + 1
				local d = dr * dr + dc * dc
				if THERE[at(g, j)] and (not bd or d < bd) then best, bd = j, d end
			end
		end
	end
	return best
end

-- a binary heap of { cost, cell }
local function push(h, cost, i)
	local n = #h + 1
	h[n] = { cost, i }
	while n > 1 do
		local p = math.floor(n / 2)
		if h[p][1] <= h[n][1] then break end
		h[p], h[n] = h[n], h[p]
		n = p
	end
end
local function pop(h)
	local top, n = h[1], #h
	h[1] = h[n]
	h[n] = nil
	n = n - 1
	local i = 1
	while true do
		local l, r, m = i * 2, i * 2 + 1, i
		if l <= n and h[l][1] < h[m][1] then m = l end
		if r <= n and h[r][1] < h[m][1] then m = r end
		if m == i then break end
		h[i], h[m] = h[m], h[i]
		i = m
	end
	return top
end

-- the cells next to cell i you can cross to (out), and the step's length in cells (cost); how many
local DIAG = math.sqrt(2)
local function around(g, i, out, cost)
	local C = g.c
	local c = (i - 1) % C
	local f = at(g, i)
	local n = 0
	local e = c + 1 < C and EAST[f]
	local w = c > 0 and EAST[at(g, i - 1)]
	local s = i + C <= g.r * C and SOUTH[f]
	local nn = i - C >= 1 and SOUTH[at(g, i - C)]
	if e then n = n + 1; out[n] = i + 1; cost[n] = 1 end
	if w then n = n + 1; out[n] = i - 1; cost[n] = 1 end
	if s then n = n + 1; out[n] = i + C; cost[n] = 1 end
	if nn then n = n + 1; out[n] = i - C; cost[n] = 1 end
	-- (a diagonal when both ways round it are open)
	if e and s and SOUTH[at(g, i + 1)] and EAST[at(g, i + C)] then n = n + 1; out[n] = i + C + 1; cost[n] = DIAG end
	if w and s and SOUTH[at(g, i - 1)] and EAST[at(g, i + C - 1)] then n = n + 1; out[n] = i + C - 1; cost[n] = DIAG end
	if e and nn and SOUTH[at(g, i - C + 1)] and EAST[at(g, i - C)] then n = n + 1; out[n] = i - C + 1; cost[n] = DIAG end
	if w and nn and SOUTH[at(g, i - C - 1)] and EAST[at(g, i - C - 1)] then n = n + 1; out[n] = i - C - 1; cost[n] = DIAG end
	local l = g.links[i]   -- (a lift, a gap)
	if l then
		for k = 1, type(l) == "table" and #l or 1 do
			local v = type(l) == "table" and l[k] or l
			n = n + 1
			out[n], cost[n] = math.floor(v / LINK), v % LINK / 10
		end
	end
	return n
end

-- one search from where you stand, shared (2026-12-04, the owner: "Look for other methods like the pathing where the
-- same processes can be consolidated"): the guide's travel times and the nearest vendor, repairer, mailbox, ammo and
-- food each searched from you again, the same cells round you each time (in the dry run, a minute's walk: 57 travel and
-- 50 service searches, the walk searches' 2 ms on half the frames). A search depends only on the cell you start on, so
-- it's kept and carried on as far as each question needs: the same answers, the cells round you looked at once.
-- FIELDS_KEPT of them, each dropped FIELD_FOR seconds after it was last asked (a long one holds a few MB)
local FIELDS_KEPT, FIELD_FOR = 2, 30
local fields = {}   -- newest first: { key, g, dist, hc, hi, seen, used }; dist[i] < 0: done, its cost is -1 - dist[i]
local function nowSecs() return GetTime and GetTime() or os.clock() end
-- (the heap as two arrays, costs and cells: no table per entry)
local function hpush(hc, hi, cost, i)
	local n = #hc + 1
	hc[n], hi[n] = cost, i
	while n > 1 do
		local p = math.floor(n / 2)
		if hc[p] <= hc[n] then break end
		hc[p], hc[n] = hc[n], hc[p]
		hi[p], hi[n] = hi[n], hi[p]
		n = p
	end
end
local function hpop(hc, hi)
	local n = #hc
	hc[1], hi[1] = hc[n], hi[n]
	hc[n], hi[n] = nil, nil
	n = n - 1
	local i = 1
	while true do
		local l, r, m = i * 2, i * 2 + 1, i
		if l <= n and hc[l] < hc[m] then m = l end
		if r <= n and hc[r] < hc[m] then m = r end
		if m == i then break end
		hc[i], hc[m] = hc[m], hc[i]
		hi[i], hi[m] = hi[m], hi[i]
		i = m
	end
end
local function fieldOf(cont, g, src)
	local key, now = cont .. ":" .. src, nowSecs()
	for k = #fields, 1, -1 do
		local f = fields[k]
		if f.key == key then
			if k > 1 then table.remove(fields, k); table.insert(fields, 1, f) end
			f.used = now
			return f
		end
		if now - f.used > FIELD_FOR then table.remove(fields, k) end
	end
	local f = { key = key, g = g, dist = { [src] = 0 }, hc = { 0 }, hi = { src }, seen = 0, used = now }
	table.insert(fields, 1, f)
	while #fields > FIELDS_KEPT do table.remove(fields) end
	return f
end
-- where a search from about here starts: the last one's spot when it was within ORIGIN_YARDS and FIELD_FOR seconds
-- ago (as long as its search is kept), so the nearest services' and the travel clock's searches share one kept search (fieldOf). 2026-12-12, the speed
-- check's camp: the Next box's redraw over three frames had them asked a few yards apart, each a search of its own (7
-- where it was 5), the walking searches 40% more work. Their answers are kept by 25 and 100 yard squares anyway
local ORIGIN_YARDS, ORIGINS_KEPT = 75, 2   -- (a cell and a half: the walking map's cells are 50 yards)
local origins = {}
function ns.WalkOrigin(cont, wx, wy)
	local now = nowSecs()
	for k = #origins, 1, -1 do
		local o = origins[k]
		if now - o.at > FIELD_FOR then
			table.remove(origins, k)
		elseif o.cont == cont and (o.x - wx) ^ 2 + (o.y - wy) ^ 2 <= ORIGIN_YARDS * ORIGIN_YARDS then
			return o.x, o.y
		end
	end
	table.insert(origins, 1, { cont = cont, x = wx, y = wy, at = now })
	while #origins > ORIGINS_KEPT do table.remove(origins) end
	return wx, wy
end
function ns.WalkFieldsDrop() fields = {} end
function ns.WalkOriginsDrop() origins = {} end   -- (tests)   -- (the play-through's resets; tests)
function ns.WalkFieldsKept() return #fields end   -- (tests)
-- the search carried on till cell j is reached or the next cell is past cap (cells): its cost in cells, or nil. In the
-- old search's order exactly (it stopped at the same cell for the same question): one cell's look round done before it
-- gives up its frame, so another question can carry the same search on meanwhile
local nb, nc = {}, {}
local function reach(f, j, cap)
	local dist = f.dist
	local dj = dist[j]
	if dj and dj < 0 then
		dj = -1 - dj
		return dj <= cap and dj or nil
	end
	local g, hc, hi = f.g, f.hc, f.hi
	while hc[1] and f.seen < MAX_NODES do
		local c, i = hc[1], hi[1]
		local di = dist[i]
		if di < 0 or c > di then
			hpop(hc, hi)   -- (done already, or an entry a shorter way has since bettered)
		else
			if c > cap then return nil end   -- (left on the heap: a question with a longer reach carries on from it)
			hpop(hc, hi)
			f.seen = f.seen + 1
			dist[i] = -1 - c
			local n = around(g, i, nb, nc)
			for k = 1, n do
				local nj = nb[k]
				local nd = c + nc[k] * (WET[at(g, nj)] and SWIM or 1)
				local dn = dist[nj]
				-- (one that's done is never bettered: every step costs something)
				if not dn or (dn >= 0 and nd < dn) then
					dist[nj] = nd
					hpush(hc, hi, nd, nj)
				end
			end
			if i == j then return c end
			pause(f.seen)
		end
	end
	return nil
end

-- yards on foot from a world point to each of targets ({ {x, y}, ... } world yards, one continent), as far as limit
-- yards: { [k] = yards } for the ones reached; nil when there's no walking map for the continent
function ns.WalkFrom(cont, wx, wy, targets, limit)
	local g = grid(cont)
	if not g then return nil end
	local src = standOn(g, wx, wy)
	if not src then return nil end
	local out = {}
	local cap = (limit or math.huge) / g.cell
	local f
	for k, t in ipairs(targets) do
		local j = standOn(g, t[1], t[2])
		if j then
			f = f or fieldOf(cont, g, src)
			local d = reach(f, j, cap)
			if d then out[k] = d * g.cell end
		end
	end
	return out
end

-- yards on foot from a world point to each of targets ({ {x, y}, ... } world yards, one continent), as far as limit
-- yards: { [k] = yards } for the ones reached; nil when there's no walking map for the continent
function ns.WalkFromFresh(cont, wx, wy, targets, limit)   -- (the search before it was shared: tests check they agree)
	local g = grid(cont)
	if not g then return nil end
	local src = standOn(g, wx, wy)
	if not src then return nil end
	local want, left = {}, 0
	for k, t in ipairs(targets) do
		local j = standOn(g, t[1], t[2])
		if j then
			want[j] = want[j] or {}
			table.insert(want[j], k)
			left = left + 1
		end
	end
	local out = {}
	if left == 0 then return out end
	local cap = (limit or math.huge) / g.cell
	local dist, h, nb, nc, seen = { [src] = 0 }, {}, {}, {}, 0
	push(h, 0, src)
	while #h > 0 and left > 0 and seen < MAX_NODES do
		local top = pop(h)
		local d, i = top[1], top[2]
		if d <= dist[i] then
			seen = seen + 1
			pause(seen)
			if d > cap then break end
			if want[i] then
				for _, k in ipairs(want[i]) do out[k] = d * g.cell; left = left - 1 end
				want[i] = nil
			end
			local n = around(g, i, nb, nc)
			for k = 1, n do
				local j = nb[k]
				local step = nc[k] * (WET[at(g, j)] and SWIM or 1)
				local nd = d + step
				if not dist[j] or nd < dist[j] then
					dist[j] = nd
					push(h, nd, j)
				end
			end
		end
	end
	return out
end

local smoothPath   -- (below: the way drawn as it's walked)

-- the way on foot from a world point to another (A*, Walk.lua's steps): the cells' centres in order from yours to the
-- target's, world yards { {n, w}, ... }, and its length in yards; nil when there's no map or no way within MAX_NODES.
-- smooth (the arrow's and the map's ways): the points it bends at, as it's walked, not every cell (smoothPath); the
-- length is the cells' still
-- camps: { { n, w, r }, ... }, camps of mobs well over you (ns.CampsOnWay): a cell in one costs CAMP_COST times as much,
-- so the way goes round it over ground you can walk, or through when that's the only way or far shorter. (2026-12-24, the
-- play review, the arrow followed look by look: the camps' way round was worked out on the straight line to the step, the
-- way round a cliff on the terrain, and the two took turns, 205 yd and 2,199 yd, one into the cliff and the other into
-- the camp; a level 3 couldn't get to Grull Hawkwind in the first village)
local CAMP_COST, CAMP_EDGE = 4, 15
-- (with camps to go round, what's left counts CAMP_GUESS times its straight line: the way at worst a little longer than
-- the shortest (0.2% over 600 walks of the play-throughs), for less ground looked at. Searched first without the
-- camps and again only when that way goes into one: more work, not less. 2026-12-24, tools/speedcheck.py)
local CAMP_GUESS = 1.4
-- how many camps each cell is in, by more in the table given
local function markCamp(g, into, n, w, r, by)
	-- (in cells: each row's stretch of the circle, the cells whose middles are in it)
	local cell = g.cell
	local y, x, R = (g.n - n) / cell - 0.5, (g.w - w) / cell - 0.5, (r + CAMP_EDGE) / cell
	for row = math.ceil(y - R), math.floor(y + R) do
		local half = math.sqrt(math.max(0, R * R - (row - y) ^ 2))
		local at = row * g.c + 1
		for i = at + math.ceil(x - half), at + math.floor(x + half) do into[i] = (into[i] or 0) + by end
	end
end
-- the cells in the camps of a search, as a function (nil: none). A map's camps are marked once and kept with its list
-- (camps.sets), and only the few an end stands in, smaller this time, are worked out again (camps.less): a new
-- character's 68 camps marked afresh each search were most of a search (tools/speedcheck.py)
local function hotCells(g, camps)
	if not (camps and camps[1]) then return nil end
	local marks = {}
	for i, set in ipairs(camps.sets or { camps }) do
		if set.hotG ~= g then
			local hot = {}
			for m, k in ipairs(set) do
				markCamp(g, hot, k[1], k[2], k[3], 1)
				pause(m * 64)
			end
			set.hot, set.hotG = hot, g
		end
		marks[i] = set.hot
	end
	local a, b, less = marks[1], marks[2], nil
	for _, k in ipairs(camps.less or {}) do
		less = less or {}
		markCamp(g, less, k[1], k[2], k[3], 1)
		if k[4] then markCamp(g, less, k[1], k[2], k[4], -1) end
	end
	return function(i) return (a[i] or 0) + (b and b[i] or 0) - (less and less[i] or 0) > 0 end
end
function ns.WalkPath(cont, wx, wy, tx, ty, smooth, camps)
	local g = grid(cont)
	if not g then return nil end
	local src, dst = standOn(g, wx, wy), standOn(g, tx, ty)
	if not (src and dst) then return nil end
	local C = g.c
	local hot = hotCells(g, camps)
	local dr, dc, by = math.floor((dst - 1) / C), (dst - 1) % C, hot and CAMP_GUESS or 1
	local function guess(i)   -- (the straight line in cells: never more than the way)
		local r, c = math.floor((i - 1) / C), (i - 1) % C
		return math.sqrt((r - dr) ^ 2 + (c - dc) ^ 2) * by
	end
	-- (the heap as two arrays, costs and cells, as reach's: 2026-12-05, the review, a table per entry made thousands of
	-- tables each search for the collector to clear)
	local dist, from, hc, hi, nb, nc, seen = { [src] = 0 }, {}, {}, {}, {}, {}, 0
	local far = { [src] = guess(src) }   -- (each cell's guess, worked out once)
	hpush(hc, hi, far[src], src)
	local found = false
	while hc[1] and seen < MAX_NODES do
		local f, i = hc[1], hi[1]
		hpop(hc, hi)
		local d = dist[i]
		-- (an entry a shorter way has since bettered: done with already)
		if f <= d + far[i] + 1e-9 then
		seen = seen + 1
		pause(seen)
		if i == dst then found = true; break end
		local n = around(g, i, nb, nc)
		for k = 1, n do
			local j = nb[k]
			local was, nd = dist[j], d + nc[k]
			-- (reached as short already, before water or a camp makes it longer: most of a cell's neighbors)
			if not was or nd < was then
				nd = d + nc[k] * (WET[at(g, j)] and SWIM or 1) * (hot and hot(j) and CAMP_COST or 1)
				if not was or nd < was then
					dist[j], from[j] = nd, i
					local h = far[j]
					if not h then h = guess(j); far[j] = h end
					hpush(hc, hi, nd + h, j)
				end
			end
		end
		end
	end
	if not found then return nil end
	local cells, i, len = {}, dst, dist[dst]
	while i do
		table.insert(cells, 1, i)
		local j = from[i]
		if hot and j and hot(i) then len = len - (dist[i] - dist[j]) * (1 - 1 / CAMP_COST) end   -- (its own yards)
		i = j
	end
	local out, fixed = {}, nil
	for k, c in ipairs(cells) do
		local r, col = math.floor((c - 1) / C), (c - 1) % C
		out[#out + 1] = { g.n - (r + 0.5) * g.cell, g.w - (col + 0.5) * g.cell }
		local nx = cells[k + 1]
		local v = nx and wayLine(g, c, nx)
		if v then   -- (a way up found on the quads and floors: its line, kept as it is)
			fixed = fixed or {}
			for _, p in ipairs(v) do out[#out + 1] = p; fixed[#out] = true end
		end
	end
	-- (the ends where you and the target are, not their cells' centres)
	out[1], out[#out] = { wx, wy }, { tx, ty }
	if smooth then
		-- (the camps the way's box touches: a line between two of its points goes through no other)
		local near
		if hot then
			local n0, n1, w0, w1 = math.huge, -math.huge, math.huge, -math.huge
			for _, p in ipairs(out) do n0, n1, w0, w1 = math.min(n0, p[1]), math.max(n1, p[1]), math.min(w0, p[2]), math.max(w1, p[2]) end
			for _, k in ipairs(camps) do
				local r = k[3]
				if k[1] + r > n0 and k[1] - r < n1 and k[2] + r > w0 and k[2] - r < w1 then near = near or {}; near[#near + 1] = k end
			end
		end
		out = smoothPath(g, out, fixed, near)
	end
	return out, len * g.cell
end

-- the way from where you stand, partway along a way inside a mountain or a hive perhaps (g.via): the map has only its
-- ends, and the ground over your head. Indoors, or with no way from here, along the line you're on to either end and on
-- from there too, the shortest. 2026-12-24, the play review: halfway through Blackrock Mountain the Burning Steppes were
-- 915 yards back round, not 211 on through
local INSIDE_ON = 15   -- yards from the line
-- (each line once, with the box it's in: { line, n0, n1, w0, w1 })
local function viaBoxes(g)
	if g.boxes then return g.boxes end
	g.boxes = {}
	for key, v in pairs(g.via) do
		if v > 0 then
			local line = wayLine(g, math.floor(key / PAIR), key % PAIR)
			local n0, n1, w0, w1 = math.huge, -math.huge, math.huge, -math.huge
			for _, p in ipairs(line) do n0, n1, w0, w1 = math.min(n0, p[1]), math.max(n1, p[1]), math.min(w0, p[2]), math.max(w1, p[2]) end
			g.boxes[#g.boxes + 1] = { line, n0 - INSIDE_ON, n1 + INSIDE_ON, w0 - INSIDE_ON, w1 + INSIDE_ON }
		end
	end
	return g.boxes
end
function ns.WalkPathOut(cont, wx, wy, tx, ty, smooth, camps)
	local best, len = ns.WalkPath(cont, wx, wy, tx, ty, smooth, camps)
	local g = grid(cont)
	if not g or best and not (IsIndoors and IsIndoors()) then return best, len end
	for _, box in ipairs(viaBoxes(g)) do
		if wx >= box[2] and wx <= box[3] and wy >= box[4] and wy <= box[5] then
			local line = box[1]
			local k0, x0, y0, d0
			for k = 1, #line - 1 do
				local p, q = line[k], line[k + 1]
				local dx, dy = q[1] - p[1], q[2] - p[2]
				local l2 = dx * dx + dy * dy
				local t = l2 > 0 and math.max(0, math.min(1, ((wx - p[1]) * dx + (wy - p[2]) * dy) / l2)) or 0
				local x, y = p[1] + dx * t, p[2] + dy * t
				local d = (x - wx) ^ 2 + (y - wy) ^ 2
				if d <= INSIDE_ON * INSIDE_ON and (not d0 or d < d0) then k0, x0, y0, d0 = k, x, y, d end
			end
			for dir = -1, k0 and 1 or -2, 2 do
				local out, y, px, py = { { wx, wy } }, math.sqrt(d0), x0, y0
				if d0 > 1 then out[2] = { x0, y0 } end
				for k = dir > 0 and k0 + 1 or k0, dir > 0 and #line or 1, dir do
					local p = line[k]
					y = y + math.sqrt((p[1] - px) ^ 2 + (p[2] - py) ^ 2)
					out[#out + 1], px, py = p, p[1], p[2]
				end
				if not len or y < len then
					local on, more = ns.WalkPath(cont, px, py, tx, ty, smooth, camps)
					if on and (not len or y + more < len) then
						for k = 2, #on do out[#out + 1] = on[k] end
						best, len = out, y + more
					end
				end
			end
		end
	end
	return best, len
end

-- can the straight line from one world point to another be walked, cell by cell (true), or does it cross a cell you
-- can't be in or a side you can't cross (false); nil with no walking map. 2026-12-05 in game, the owner, the way to
-- Stonetalon drawn straight west from the Barrens: "there is no path here through that mountain". The way round
-- (a canyon to the north) was only 1.1 times the line, so the line was drawn: a line over a ridge is drawn as the way
-- round now, however little longer that is (Arrow.lua, Pins.lua)
local function sideOpen(g, p, q)   -- (two cells side by side: the side between them open)
	local C = g.c
	if q == p + 1 then return EAST[at(g, p)] end
	if q == p - 1 then return EAST[at(g, q)] end
	if q == p + C then return SOUTH[at(g, p)] end
	if q == p - C then return SOUTH[at(g, q)] end
	return false
end
function ns.WalkLineOpen(cont, wx, wy, tx, ty)
	local g = grid(cont)
	if not g then return nil end
	local a, b = standOn(g, wx, wy), standOn(g, tx, ty)
	if not (a and b) then return false end
	local C = g.c
	local steps = math.max(1, math.ceil(math.sqrt((tx - wx) ^ 2 + (ty - wy) ^ 2) / (g.cell / 3)))
	local prev = a
	for k = 1, steps do
		local i = cellOf(g, wx + (tx - wx) * k / steps, wy + (ty - wy) * k / steps)
		if k == steps then i = b end
		if not i then return false end
		if i ~= prev then
			if not THERE[at(g, i)] then return false end
			local r0, c0 = math.floor((prev - 1) / C), (prev - 1) % C
			local r1, c1 = math.floor((i - 1) / C), (i - 1) % C
			local ok
			if math.abs(r1 - r0) + math.abs(c1 - c0) == 1 then
				ok = sideOpen(g, prev, i)
			elseif math.abs(r1 - r0) == 1 and math.abs(c1 - c0) == 1 then   -- (a corner: either way round it)
				local m1, m2 = r0 * C + c1 + 1, r1 * C + c0 + 1
				ok = (THERE[at(g, m1)] and sideOpen(g, prev, m1) and sideOpen(g, m1, i))
					or (THERE[at(g, m2)] and sideOpen(g, prev, m2) and sideOpen(g, m2, i))
			else
				ok = false   -- (a jump: a lift or a gap the line doesn't take)
			end
			if not ok then return false end
			prev = i
		end
	end
	if discOn(g, wx, wy, tx, ty) then return false end   -- (a rock in the way, too small for the cells)
	return true
end

-- ---------------------------------------------------------------- the way drawn as it's walked
-- (2026-12-06, the owner: the learned-path lines showed square corners, stair-steps from the grid's cells.) A way found
-- cell by cell zigzags on the grid where it's walked in a straight line, and turns square where it's walked round a
-- bend. Drawn and aimed along, it's the fewest points it bends at, each straight line between them checked on the grid
-- (string-pulling), and each bend's corner cut a little where the cut is open too: never over a cell you can't be in, a
-- side you can't cross (a wall, tools/terrain.py WALLS, closes the sides it crosses) or through water the way didn't
-- swim. The same rule for the walked routes (Paths.lua), on the squares you've walked.

-- the cells a straight line crosses, in order (cell coordinates as decimals, a cell 1 by 1): enter(r, c, dr, dc) for
-- each, with its step from the last (0, 0 the first; dr and dc both set: through a corner exactly), false to stop.
-- True when it went the whole way
function ns.GridCross(r0, c0, r1, c1, enter)
	local floor, abs, huge = math.floor, math.abs, math.huge
	local r, c, re, ce = floor(r0), floor(c0), floor(r1), floor(c1)
	if not enter(r, c, 0, 0) then return false end
	local dr, dc = r1 - r0, c1 - c0
	local sr, sc = dr > 0 and 1 or -1, dc > 0 and 1 or -1
	local tdr, tdc = dr ~= 0 and abs(1 / dr) or huge, dc ~= 0 and abs(1 / dc) or huge
	local tr = dr > 0 and (r + 1 - r0) * tdr or dr < 0 and (r0 - r) * tdr or huge
	local tc = dc > 0 and (c + 1 - c0) * tdc or dc < 0 and (c0 - c) * tdc or huge
	while r ~= re or c ~= ce do
		local mr, mc
		if r == re then mr, mc = 0, sc
		elseif c == ce then mr, mc = sr, 0
		elseif abs(tr - tc) < 1e-9 then mr, mc = sr, sc
		elseif tr < tc then mr, mc = sr, 0
		else mr, mc = 0, sc end
		if mr ~= 0 then r, tr = r + mr, tr + tdr end
		if mc ~= 0 then c, tc = c + mc, tc + tdc end
		if not enter(r, c, mr, mc) then return false end
	end
	return true
end

-- a line of points (X[k], Y[k]) as the fewest that keep to it: from each, the farthest point on that open(x0, y0, x1, y1,
-- i, j) says the straight line to is (twice as far each look, then back by halves: a few looks, not one a point); the
-- next point always (a step of the way itself: a lift, a gap). Then each bend's corner cut a quarter of its shorter
-- side, at most cut, where open says the cut is too (else half that, else the bend). Two arrays, the line's. wait
-- (ns.WalkPause, in a search run a frame at a time): a look at the frame's clock after each line looked along
function ns.PullLine(X, Y, open, cut, wait)
	local n = #X
	if n < 3 then return X, Y end
	if wait then
		local looks, look = 0, open
		open = function(...)
			local ok = look(...)
			looks = looks + 1
			wait(looks * CHECK_EVERY)   -- (each look: a line's a few hundred steps)
			return ok
		end
	end
	local floor, sqrt = math.floor, math.sqrt
	local ox, oy, oi, ok = { X[1] }, { Y[1] }, { 1 }, {}   -- (oi: where each is in X; ok[k]: from point k on is ground)
	local i = 1
	while i < n do
		local good, bad, seg, step = i + 1, nil, false, 2
		while true do
			local j = i + step
			if j >= n then j = n end
			if j <= good then break end
			if open(X[i], Y[i], X[j], Y[j], i, j) then good, seg = j, true else bad = j; break end
			if j == n then break end
			step = step * 2
		end
		while bad and bad - good > 1 do
			local mid = floor((good + bad) / 2)
			if open(X[i], Y[i], X[mid], Y[mid], i, mid) then good, seg = mid, true else bad = mid end
		end
		if not seg then seg = open(X[i], Y[i], X[good], Y[good], i, good) end
		ok[#ox] = seg
		ox[#ox + 1], oy[#oy + 1], oi[#oi + 1] = X[good], Y[good], good
		i = good
	end
	if not cut or cut <= 0 or #ox < 3 then return ox, oy end
	local rx, ry = { ox[1] }, { oy[1] }
	for m = 2, #ox - 1 do
		local ax, ay, bx, by, cx, cy = ox[m - 1], oy[m - 1], ox[m], oy[m], ox[m + 1], oy[m + 1]
		local l1, l2 = sqrt((ax - bx) ^ 2 + (ay - by) ^ 2), sqrt((cx - bx) ^ 2 + (cy - by) ^ 2)
		local d = math.min(l1, l2, 4 * cut) / 4
		local done = false
		if ok[m - 1] and ok[m] and d > 0 then
			for _ = 1, 2 do
				local p1x, p1y = bx + (ax - bx) * d / l1, by + (ay - by) * d / l1
				local p2x, p2y = bx + (cx - bx) * d / l2, by + (cy - by) * d / l2
				if open(p1x, p1y, p2x, p2y, oi[m - 1], oi[m + 1]) then
					rx[#rx + 1], ry[#ry + 1] = p1x, p1y
					rx[#rx + 1], ry[#ry + 1] = p2x, p2y
					done = true
					break
				end
				d = d / 2
			end
		end
		if not done then rx[#rx + 1], ry[#ry + 1] = bx, by end
	end
	rx[#rx + 1], ry[#ry + 1] = ox[#ox], oy[#oy]
	return rx, ry
end

-- a straight line on the walking map (cell coordinates): every cell it crosses one you can be in, every side it crosses
-- open, through a corner either way round (as WalkLineOpen, but every cell it touches); water only when wet's set
local lineG, lineWet, linePrev
local function walkEnter(r, c, dr, dc)
	local g = lineG
	if r < 0 or c < 0 or r >= g.r or c >= g.c then return false end
	local i = r * g.c + c + 1
	local f = at(g, i)
	if not THERE[f] or (WET[f] and not lineWet) then return false end
	local p = linePrev
	linePrev = i
	if dr == 0 and dc == 0 then return true end
	if dr == 0 or dc == 0 then return sideOpen(g, p, i) end
	local m1, m2 = p + dr * g.c, p + dc
	local f1, f2 = at(g, m1), at(g, m2)
	return (THERE[f1] and (lineWet or not WET[f1]) and sideOpen(g, p, m1) and sideOpen(g, m1, i))
		or (THERE[f2] and (lineWet or not WET[f2]) and sideOpen(g, p, m2) and sideOpen(g, m2, i)) or false
end
local CUT_CELLS = 1   -- a bend's corner cut at most this many cells from it
-- the way round the rocks' discs (2026-12-14): a point of the way inside one's clearance moved out from its middle,
-- and a line between two points that goes by one replaced by the way round it: from the first point along its tangent,
-- round the disc (a point each 60 degrees at most, ROUND_OUT times its clearance out so the lines between stay clear)
-- and along the tangent to the next point, the shorter way round whose points are all on cells you can be in (else
-- the line stays). DETOURS discs gone round at most, each way's lines looked at again for the next rock on
local DETOURS, ROUND_OUT = 24, 1.16
local function onGround(g, x, y)
	local i = cellOf(g, x, y)
	return i and THERE[at(g, i)]
end
local function roundDisc(g, px, py, qx, qy, cx, cy, rad)
	local R2 = (rad + DISC_CLEAR) * ROUND_OUT + 1
	local atan2, acos, pi = math.atan2, math.acos, math.pi
	local dp, dq = math.sqrt((px - cx) ^ 2 + (py - cy) ^ 2), math.sqrt((qx - cx) ^ 2 + (qy - cy) ^ 2)
	local fp, fq = atan2(py - cy, px - cx), atan2(qy - cy, qx - cx)
	local ap, aq = dp > R2 and acos(R2 / dp) or 0, dq > R2 and acos(R2 / dq) or 0
	local best
	for _, dir in ipairs({ 1, -1 }) do   -- (anticlockwise, clockwise)
		local a0, a1 = fp + dir * ap, fq - dir * aq
		local sweep = (a1 - a0) * dir
		sweep = sweep % (2 * pi)
		local n = math.max(1, math.ceil(sweep / (pi / 3)))
		local pts, ok = {}, true
		for k = 0, n do
			local t = a0 + dir * sweep * k / n
			local x, y = cx + R2 * math.cos(t), cy + R2 * math.sin(t)
			if not onGround(g, x, y) then ok = false; break end
			pts[#pts + 1] = { x, y }
		end
		if ok and (not best or sweep < best.sweep) then best = { sweep = sweep, pts = pts } end
	end
	return best and best.pts
end
-- the loops cut out of a way that crosses itself (2026-12-24, the play review: round one rock into the next one's
-- clearance, round that one and back: 135 of 7,563 ways drawn crossed themselves, one in the Darnassus gardens 116 times):
-- from the first line that's crossed, on along the last line that crosses it, from where they do. Every line left is a
-- part of one that was there. round: the lines (by their first point) that go round a rock, in order: of two that cross
-- one is such a line, so a line of the way itself is only held against those (nil: every line against every other)
local function untied(path, round)
	local out, n, i = { path[1] }, #path, 1
	local a = path[1]
	local isRound
	if round then
		isRound = {}
		for _, k in ipairs(round) do isRound[k] = true end
	end
	while i < n do
		local b, cut = path[i + 1], nil
		local bx, by = b[1] - a[1], b[2] - a[2]
		local list = isRound and not isRound[i] and round
		for m = list and #list or n - 1, list and 1 or i + 2, -1 do
			local j = list and list[m] or m
			if j < i + 2 then break end
			local c, d = path[j], path[j + 1]
			local dx, dy = d[1] - c[1], d[2] - c[2]
			local den = bx * dy - by * dx
			if den > 1e-6 or den < -1e-6 then
				local t = ((c[1] - a[1]) * dy - (c[2] - a[2]) * dx) / den
				local u = ((c[1] - a[1]) * by - (c[2] - a[2]) * bx) / den
				if t > 0 and t < 1 and u > 0 and u < 1 then
					cut = { a[1] + bx * t, a[2] + by * t }
					i = j
					break
				end
			end
		end
		if not cut then cut = b; i = i + 1 end
		out[#out + 1] = cut
		a = cut
	end
	return out
end
ns.WalkUntied = untied   -- (tests)
local function clearOfDiscs(g, path)
	local left = DETOURS
	local out, round = { path[1] }, {}
	local function go(p, q, depth)   -- (the line p to q, out to q's point: p is out's last)
		local cx, cy, rad = discOn(g, p[1], p[2], q[1], q[2])
		local pts = cx and left > 0 and depth < 4 and roundDisc(g, p[1], p[2], q[1], q[2], cx, cy, rad)
		if not pts then
			if depth > 0 then round[#round + 1] = #out end
			out[#out + 1] = q
			return
		end
		left = left - 1
		local last = p
		for _, m in ipairs(pts) do go(last, m, depth + 1); last = m end
		go(last, q, depth + 1)
	end
	for k = 2, #path do
		local q = path[k]
		if k < #path then   -- (a point inside a disc's clearance: out of it)
			local cx, cy, rad = discOn(g, q[1], q[2], q[1], q[2], true)
			if cx then
				local ux, uy = q[1] - cx, q[2] - cy
				local l = math.sqrt(ux * ux + uy * uy)
				local d = (rad + DISC_CLEAR) * ROUND_OUT + 1
				if l > 0.01 and onGround(g, cx + ux / l * d, cy + uy / l * d) then q = { cx + ux / l * d, cy + uy / l * d } end
			end
		end
		go(out[#out], q, 0)
	end
	return left < DETOURS and untied(out, round) or out
end
-- (camps: a line isn't pulled straight through one the way goes round)
local function throughCamp(camps, an, aw, bn, bw)
	local dn, dw = bn - an, bw - aw
	local len2 = dn * dn + dw * dw
	for _, k in ipairs(camps) do
		local t = len2 > 0 and ((k[1] - an) * dn + (k[2] - aw) * dw) / len2 or 0
		if t < 0 then t = 0 elseif t > 1 then t = 1 end
		if (an + dn * t - k[1]) ^ 2 + (aw + dw * t - k[2]) ^ 2 < k[3] * k[3] then return true end
	end
	return false
end
smoothPath = function(g, path, fixed, camps)
	if fixed then   -- (a way up's points kept: the stretches between them smoothed each on its own, their ends kept)
		local out, run = {}, { path[1] }
		for k = 2, #path do
			run[#run + 1] = path[k]
			if fixed[k] or k == #path then
				local s = #run >= 3 and smoothPath(g, run, nil, camps) or run
				for m = (#out == 0 and 1 or 2), #s do out[#out + 1] = s[m] end
				run = { path[k] }
			end
		end
		return out
	end
	if g.ds and g.ds ~= "" then path = clearOfDiscs(g, path) end
	local n, cell = #path, g.cell
	if n < 3 then return path end
	local X, Y, wet = {}, {}, { [0] = 0 }   -- (wet: cells of water on the way so far, by point)
	for k = 1, n do
		X[k], Y[k] = (g.n - path[k][1]) / cell, (g.w - path[k][2]) / cell
		local i = cellOf(g, path[k][1], path[k][2])
		wet[k] = wet[k - 1] + ((i and WET[at(g, i)]) and 1 or 0)
	end
	local function open(r0, c0, r1, c1, i, j)
		lineG, lineWet, linePrev = g, wet[j] - wet[i - 1] > 0, nil
		local ok = ns.GridCross(r0, c0, r1, c1, walkEnter)
		lineG = nil
		if not ok or discOn(g, g.n - r0 * cell, g.w - c0 * cell, g.n - r1 * cell, g.w - c1 * cell) then return false end
		return not (camps and throughCamp(camps, g.n - r0 * cell, g.w - c0 * cell, g.n - r1 * cell, g.w - c1 * cell))
	end
	local rx, ry = ns.PullLine(X, Y, open, CUT_CELLS, pause)
	local out = {}
	for k = 1, #rx do out[k] = { g.n - rx[k] * cell, g.w - ry[k] * cell } end
	out[1], out[#out] = path[1], path[n]   -- (the ends exactly)
	return out
end
-- the straight line from one world point to another over ground you can walk or swim, every cell it touches (the walked
-- routes' lines, Paths.lua); nil with no walking map
function ns.WalkLineClear(cont, wx, wy, tx, ty)
	local g = grid(cont)
	if not g then return nil end
	lineG, lineWet, linePrev = g, true, nil
	local ok = ns.GridCross((g.n - wx) / g.cell, (g.w - wy) / g.cell, (g.n - tx) / g.cell, (g.w - ty) / g.cell, walkEnter)
	lineG = nil
	return ok
end

-- the piece of a way ({ {n, w}, ... }) nearest a point: k for the line from its point k to k + 1; #path when the
-- nearest is its very end. (A smooth way's points are where it bends: the nearest point can be far behind you while
-- you're on the line to the next, so the line's what's measured, not its points)
function ns.WalkNearestPiece(path, pn, pw)
	local n = #path
	if n < 2 or not pn then return n end
	local bk, best, atEnd
	for k = 1, n - 1 do
		local a, b = path[k], path[k + 1]
		local dn, dw = b[1] - a[1], b[2] - a[2]
		local len2 = dn * dn + dw * dw
		local t = len2 > 0 and ((pn - a[1]) * dn + (pw - a[2]) * dw) / len2 or 0
		if t < 0 then t = 0 elseif t > 1 then t = 1 end
		local d = (a[1] + dn * t - pn) ^ 2 + (a[2] + dw * t - pw) ^ 2
		if not best or d < best then best, bk, atEnd = d, k, t >= 1 end
	end
	if atEnd and bk == n - 1 then return n end
	return bk
end

-- a search a frame at a time: run() (a function doing ns.WalkFrom or ns.WalkPath) runs BUDGET_MS each frame, done(its
-- answers) when it's finished. One search per key at a time (false: one's already running). The callers keep using
-- their last answer, or the straight line, meanwhile
local jobs, queue = {}, {}
-- first: ahead of the rest (the arrow's way, which you're following, before the map's lines; 2026-12-15, the pathing
-- review: one first-come queue, and the arrow waited behind the minimap's searches for legs it never drew)
function ns.WalkLater(key, run, done, first)
	if jobs[key] then return false end
	jobs[key] = { co = coroutine.create(run), done = done }
	if first then table.insert(queue, 1, key) else queue[#queue + 1] = key end
	return true
end
-- how far (yards) you are from a way ({ {n, w}, ... }): to its nearest piece
function ns.WalkOffPath(path, pn, pw)
	local best
	for k = 1, #path - 1 do
		local a, b = path[k], path[k + 1]
		local dn, dw = b[1] - a[1], b[2] - a[2]
		local len2 = dn * dn + dw * dw
		local t = len2 > 0 and ((pn - a[1]) * dn + (pw - a[2]) * dw) / len2 or 0
		if t < 0 then t = 0 elseif t > 1 then t = 1 end
		local d = (a[1] + dn * t - pn) ^ 2 + (a[2] + dw * t - pw) ^ 2
		if not best or d < best then best = d end
	end
	return best and math.sqrt(best) or math.huge
end
function ns.WalkBusy(key) return jobs[key] ~= nil end
-- run the searches waiting for ms milliseconds (BUDGET_MS; tests: math.huge, all of them to the end)
function ns.WalkPump(ms)
	local stop = clockMs() + (ms or BUDGET_MS)
	while queue[1] do
		local key = queue[1]
		local j = jobs[key]
		sliceEnd = stop
		local ok, a, b = coroutine.resume(j.co)
		sliceEnd = nil
		if coroutine.status(j.co) == "dead" then
			table.remove(queue, 1)
			jobs[key] = nil
			if j.done then
				if ok then j.done(a, b) else j.done(nil) end   -- (2026-12-05, the review: an error left its askers waiting)
			end
			if not ok and ns.PathReportOnce then ns.PathReportOnce("walk", a) end
		end
		if clockMs() >= stop then break end
	end
end
if CreateFrame then
	local pump = CreateFrame("Frame")
	pump:SetScript("OnUpdate", function()
		-- (its time noted as the frame's, ns.FrameNote: the guide's pass takes that much less of the frame)
		-- (not in a fight: the arrow keeps its last way meanwhile, and the searches go on once it's over. 2026-12-09, the
		-- owner's Details > Speed: "Walking routes" 16 ms mid-fight)
		if queue[1] and not (ns.InCombat and ns.InCombat()) then
			local t0 = clockMs()
			ns.WalkPump()
			if ns.FrameNote then ns.FrameNote(clockMs() - t0) end
		end
		-- (the kept searches go FIELD_FOR seconds after they were last asked, asked again or not)
		if fields[1] and nowSecs() - fields[1].used > FIELD_FOR then fields = {} end
	end)
end

