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
-- frame (ns.WalkPump, on every frame while there are any), the answer when they're done
local BUDGET_MS = 2
local CHECK_EVERY = 128   -- cells between looks at the clock
local clockMs = debugprofilestop or function() return os.clock() * 1000 end
local sliceEnd            -- (while ns.WalkPump runs one: when this frame's share is up; nil: a search all at once)
local function pause(seen)
	if sliceEnd and seen % CHECK_EVERY == 0 and clockMs() > sliceEnd then coroutine.yield() end
end

-- per character: can be there, east side open, south side open, water
local THERE, EAST, SOUTH, WET = {}, {}, {}, {}
for i = 1, #ALPHABET do
	local b, v = ALPHABET:byte(i), i - 1
	THERE[b] = v % 2 == 1
	EAST[b] = math.floor(v / 2) % 2 == 1
	SOUTH[b] = math.floor(v / 4) % 2 == 1
	WET[b] = math.floor(v / 8) % 2 == 1
end

local maps = {}   -- continent -> { n, w, r, c, cell, s } (s: one character a cell)
local function grid(cont)
	local g = maps[cont]
	if g ~= nil then return g or nil end
	local d = ns.walkData and ns.walkData[cont]
	if not d then maps[cont] = false; return nil end
	-- (runs of 4 or more: "~" + the character + the count in 3 characters of base 64)
	local idx = {}
	for i = 1, #ALPHABET do idx[ALPHABET:byte(i)] = i - 1 end
	local parts, i, s = {}, 1, d.d
	while i <= #s do
		local ch = s:sub(i, i)
		if ch == "~" then
			local n = idx[s:byte(i + 2)] * 4096 + idx[s:byte(i + 3)] * 64 + idx[s:byte(i + 4)]
			parts[#parts + 1] = string.rep(s:sub(i + 1, i + 1), n)
			i = i + 5
		else
			local j = s:find("~", i, true) or (#s + 1)
			parts[#parts + 1] = s:sub(i, j - 1)
			i = j
		end
	end
	g = { n = d.n, w = d.w, r = d.r, c = d.c, cell = d.cell, s = table.concat(parts), links = {}, link = d.link or 3 }
	-- (a lift's two ends, both ways, "a,b", at the lift's cost; or "a,b,cost": a gap the terrain can't show, tools/terrain.py)
	for entry in (d.l or ""):gmatch("[^;]+") do
		local a, b, c = entry:match("^(%d+),(%d+),?([%d%.]*)$")
		a, b = tonumber(a), tonumber(b)
		if a and b then
			c = tonumber(c) or g.link
			g.links[a] = g.links[a] or {}
			g.links[b] = g.links[b] or {}
			table.insert(g.links[a], { b, c })
			table.insert(g.links[b], { a, c })
		end
	end
	maps[cont] = g
	return g
end
ns.WalkGrid = grid   -- (tests)

local function at(g, i) return g.s:byte(i) end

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
	for _, l in ipairs(g.links[i] or {}) do n = n + 1; out[n] = l[1]; cost[n] = l[2] end   -- (a lift, a gap)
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
function ns.WalkFieldsDrop() fields = {} end   -- (the play-through's resets; tests)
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

-- the way on foot from a world point to another (A*, Walk.lua's steps): the cells' centres in order from yours to the
-- target's, world yards { {n, w}, ... }, and its length in yards; nil when there's no map or no way within MAX_NODES
function ns.WalkPath(cont, wx, wy, tx, ty)
	local g = grid(cont)
	if not g then return nil end
	local src, dst = standOn(g, wx, wy), standOn(g, tx, ty)
	if not (src and dst) then return nil end
	local C = g.c
	local dr, dc = math.floor((dst - 1) / C), (dst - 1) % C
	local function guess(i)   -- (the straight line in cells: never more than the way)
		local r, c = math.floor((i - 1) / C), (i - 1) % C
		return math.sqrt((r - dr) ^ 2 + (c - dc) ^ 2)
	end
	-- (the heap as two arrays, costs and cells, as reach's: 2026-12-05, the review, a table per entry made thousands of
	-- tables each search for the collector to clear)
	local dist, from, hc, hi, nb, nc, seen = { [src] = 0 }, {}, {}, {}, {}, {}, 0
	hpush(hc, hi, guess(src), src)
	local found = false
	while hc[1] and seen < MAX_NODES do
		local f, i = hc[1], hi[1]
		hpop(hc, hi)
		local d = dist[i]
		-- (an entry a shorter way has since bettered: done with already)
		if f <= d + guess(i) + 1e-9 then
		seen = seen + 1
		pause(seen)
		if i == dst then found = true; break end
		local n = around(g, i, nb, nc)
		for k = 1, n do
			local j = nb[k]
			local nd = d + nc[k] * (WET[at(g, j)] and SWIM or 1)
			if not dist[j] or nd < dist[j] then
				dist[j], from[j] = nd, i
				hpush(hc, hi, nd + guess(j), j)
			end
		end
		end
	end
	if not found then return nil end
	local cells, i = {}, dst
	while i do table.insert(cells, 1, i); i = from[i] end
	local out = {}
	for k, c in ipairs(cells) do
		local r, col = math.floor((c - 1) / C), (c - 1) % C
		out[k] = { g.n - (r + 0.5) * g.cell, g.w - (col + 0.5) * g.cell }
	end
	-- (the ends where you and the target are, not their cells' centres)
	out[1], out[#out] = { wx, wy }, { tx, ty }
	return out, dist[dst] * g.cell
end

-- yards on foot between two points ({area, x, y} or {map, x, y}), nil when it can't be told (another continent, no
-- walking map, or no way within limit)
function ns.WalkYards(a, b, limit)
	if not ns.WorldPos then return nil end
	local ca, xa, ya = ns.WorldPos(a)
	local cb, xb, yb = ns.WorldPos(b)
	if not (ca and cb) or ca ~= cb then return nil end
	local r = ns.WalkFrom(ca, xa, ya, { { xb, yb } }, limit)
	return r and r[1] or nil
end

-- a search a frame at a time: run() (a function doing ns.WalkFrom or ns.WalkPath) runs BUDGET_MS each frame, done(its
-- answers) when it's finished. One search per key at a time (false: one's already running). The callers keep using
-- their last answer, or the straight line, meanwhile
local jobs, queue = {}, {}
function ns.WalkLater(key, run, done)
	if jobs[key] then return false end
	jobs[key] = { co = coroutine.create(run), done = done }
	queue[#queue + 1] = key
	return true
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
		if queue[1] then ns.WalkPump() end
		-- (the kept searches go FIELD_FOR seconds after they were last asked, asked again or not)
		if fields[1] and nowSecs() - fields[1].used > FIELD_FOR then fields = {} end
	end)
end

