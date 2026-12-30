-- Goldfang: the arrow goes round camps of mobs well over your level (2026-11-25, the owner: "shouldn't the pathing just
-- avoid those areas rather than have me walk through them?").
--
-- ns.qdb.camps (Quests.lua, wowgold.camps): per area, the camps of mobs that aren't friendly to your side, each a circle
-- with its levels. A camp is in the way when its lowest level is DANGER_OVER or more over yours (an elite counts
-- ELITE_PLUS more), the straight line to where the arrow's going passes within its edge plus PAD yards, and neither you
-- nor the target is in it (you're already there; or the step is in it, and the Next box says so). The arrow then points
-- at a spot past its side, the shorter way round; as you walk, it's worked out again (Paths.lua's ns.PathVia).
local _, ns = ...

local DANGER_OVER = 3   -- levels over you
local ELITE_PLUS = 3    -- an elite counts this many levels more
local PAD = 20          -- yards round a camp's edge: about how close a mob that much over you notices you
local CAMP_LEAST = 15    -- yards: a camp an end stands this near the middle of isn't gone round
local SIDE = 1.3        -- the spot to aim for: this far out from the camp's middle, in radii (plus PAD)
local DEPTH = 3         -- camps in a row: the spot past one checked against the next this many times

-- each area's camps, parsed once into arrays (2026-12-04, the owner: "trim and optimize ... where the same processes can
-- be consolidated": the arrow's way round, the hold and its in-the-way list each kept a table per camp of their own,
-- 1.5 MB after login): A.n camps, A.x[k], A.y[k], A.r[k] (map percent), A.lo, A.hi, A.e (elite), A.f (side), A.name;
-- once the map's size is known, A.w, A.h and A.X, A.Y, A.R (yards, the circle with PAD). A camp as a table ({x, y, r,
-- lo, hi, e, f, name}: the words, a hold's reason) is made when it's asked for, once (campRec). The last PARSED_KEEP
-- areas are kept (the guide's holds look at camps all over the world at login: every area's was ~1 MB at 60; parsing
-- one again is a pattern over a short string)
local PARSED_KEEP = 8
-- an area's camps packed (guide format 2, wowgold.camps.pack): "!" and "name,camps" for each mob, a camp nine characters.
-- mobs(raw): each mob's name and camps in turn; camp(p, k): the camp at character k: x, y, r, lowest and highest level,
-- e (1 elite, 2 underground, 3 both), its side ("", "A", "H")
local byte = string.byte
local SIDES, ANY_CODE, ANY_LEVEL = { [0] = "", "A", "H" }, 77, 9999
local function packedCamps(raw) return type(raw) == "string" and byte(raw) == 33 end
local function mobs(raw) return raw:sub(2):gmatch("([^,]+),([^,]+)") end
local function camp(p, k)
	local a, b, c, d, e, f, lo, hi, g = byte(p, k, k + 8)
	lo, hi, g = lo - 48, hi - 48, g - 48
	return ((a - 48) * 32 + b - 48) / 10, ((c - 48) * 32 + d - 48) / 10, ((e - 48) * 32 + f - 48) / 10,
		lo == ANY_CODE and ANY_LEVEL or lo, hi == ANY_CODE and ANY_LEVEL or hi, g % 4, SIDES[math.floor(g / 4)] or ""
end
-- (in the order the text has them, by place: x, y, r and on)
local function byPlace(a, b)
	for k = 1, 8 do if a[k] ~= b[k] then return a[k] < b[k] end end
	return false
end
local parsed, parsedOrder = {}, {}
local function campsOf(area)
	local A = parsed[area]
	if A then return A end
	parsedOrder[#parsedOrder + 1] = area
	if #parsedOrder > PARSED_KEEP then parsed[table.remove(parsedOrder, 1)] = nil end
	A = { n = 0, x = {}, y = {}, r = {}, lo = {}, hi = {}, e = {}, u = {}, f = {}, name = {}, rec = {} }
	local raw = ns.qdb and ns.qdb.camps and ns.qdb.camps[area]
	local n = 0
	if packedCamps(raw) then
		local list = {}
		for name, p in mobs(raw) do
			for k = 1, #p - 8, 9 do
				local x, y, r, lo, hi, e, f = camp(p, k)
				list[#list + 1] = { x, y, r, lo, hi, e, f, name }
			end
		end
		table.sort(list, byPlace)
		for k, c in ipairs(list) do
			local e = c[6]
			n = k
			A.x[k], A.y[k], A.r[k], A.lo[k], A.hi[k] = c[1], c[2], c[3], c[4], c[5]
			A.e[k], A.u[k], A.f[k], A.name[k] = e % 2 == 1, e >= 2, c[7], c[8]
		end
		raw = nil
	end
	for x, y, r, lo, hi, e, f, name in tostring(raw or ""):gmatch("([%d%.]+),([%d%.]+),([%d%.]+),(%d+),(%d+),(%d),(%a*),([^;]*)") do
		n = n + 1
		A.x[n], A.y[n], A.r[n], A.lo[n], A.hi[n] = tonumber(x), tonumber(y), tonumber(r), tonumber(lo), tonumber(hi)
		-- (e: 1 elite, 2 underground, 3 both; wowgold.camps)
		A.e[n], A.u[n], A.f[n], A.name[n] = e == "1" or e == "3", e == "2" or e == "3", f, name
	end
	A.n = n
	-- (each list at its own size: ns.FitArray)
	A.x, A.y, A.r, A.lo, A.hi = ns.FitArray(A.x, n), ns.FitArray(A.y, n), ns.FitArray(A.r, n), ns.FitArray(A.lo, n), ns.FitArray(A.hi, n)
	A.e, A.u, A.f, A.name = ns.FitArray(A.e, n), ns.FitArray(A.u, n), ns.FitArray(A.f, n), ns.FitArray(A.name, n)
	parsed[area] = A
	return A
end
local function campRec(A, k)
	local c = A.rec[k]
	if not c then
		c = { x = A.x[k], y = A.y[k], r = A.r[k], lo = A.lo[k], hi = A.hi[k], e = A.e[k], f = A.f[k], name = A.name[k] }
		A.rec[k] = c
	end
	return c
end

-- whether a mob of this name makes an elite camp in an area: true (elite), false (a camp, not elite), nil (no camp)
-- (each area's names read straight from its camps' text, the last ELITE_KEEP areas, not the area parsed whole: the guide
-- asks of every objective's mobs in each area they're in, all over the world, and each such area's camps were kept
-- parsed, ~40 KB apiece: Azshara's for a level 1 in Durotar; 2026-12-14 memory pass. The same answers, the same camps)
local ELITE_KEEP = 16
local eliteBy, eliteOrder = {}, {}
function ns.CampElite(area, name)
	local m = eliteBy[area]
	if not m then
		m = {}
		local raw = ns.qdb and ns.qdb.camps and ns.qdb.camps[area]
		if packedCamps(raw) then
			for nm, p in mobs(raw) do
				local elite = false
				for k = 9, #p, 9 do elite = elite or byte(p, k) % 2 == 1 end   -- (48 + e + 4 * side: odd is elite)
				m[nm] = elite
			end
			raw = nil
		end
		for e, nm in tostring(raw or ""):gmatch("[%d%.]+,[%d%.]+,[%d%.]+,%d+,%d+,(%d),%a*,([^;]*)") do
			if e == "1" or e == "3" then m[nm] = true elseif m[nm] == nil then m[nm] = false end
		end
		eliteOrder[#eliteOrder + 1] = area
		if #eliteOrder > ELITE_KEEP then eliteBy[table.remove(eliteOrder, 1)] = nil end
		eliteBy[area] = m
	end
	return m[name]
end

local function areaOfMap(map)
	return ns.AreaOfMap and ns.AreaOfMap(map) or nil
end

-- a map's size in yards (its corners in the world), cached
local sizes = {}
local function mapYards(map)
	local s = sizes[map]
	if s ~= nil then return s and s[1], s and s[2] end
	sizes[map] = false
	if not (C_Map and C_Map.GetWorldPosFromMapPos and CreateVector2D) then return nil end
	local c0, a = C_Map.GetWorldPosFromMapPos(map, CreateVector2D(0, 0))
	local c1, b = C_Map.GetWorldPosFromMapPos(map, CreateVector2D(1, 1))
	if not (c0 and a and c1 and b) then return nil end
	local w, h = math.abs(b.y - a.y), math.abs(b.x - a.x)   -- (world x runs north, y west)
	if w <= 0 or h <= 0 then return nil end
	sizes[map] = { w, h }
	return w, h
end

local mine = ns.Side

-- an area's camps with their places in yards on its map (w, h its size): A, or nil (no size)
local function withYards(A, w, h)
	if not (w and h) then return nil end
	if A.w ~= w or A.h ~= h then
		A.w, A.h, A.X, A.Y, A.R = w, h, {}, {}, {}
		for k = 1, A.n do
			A.X[k], A.Y[k], A.R[k] = A.x[k] * w / 100, A.y[k] * h / 100, A.r[k] * (w + h) / 200 + PAD
		end
		A.X, A.Y, A.R = ns.FitArray(A.X, A.n), ns.FitArray(A.Y, A.n), ns.FitArray(A.R, A.n)
	end
	return A
end

-- the camps in your way at your level on a map: { A = its area's camps, k, k, ... } (the camps' numbers)
local listed, listedN = {}, 0
-- (an underground camp, in a cave or a crypt under the ground there, only while you're inside too: out on the surface
-- you never meet it. 2026-12-12 in game, the owner at 28 in Hillsbrad, the way to Farmer Ray swinging north round the
-- Ferocious Yetis' cave under the hill: "the quest was just straight forwards, there's no reason to go in the cave")
local function dangers(map)
	local level = UnitLevel and UnitLevel("player") or 1
	local side = mine()
	local inside = IsIndoors and IsIndoors() and true or false
	local key = map .. ":" .. level .. ":" .. tostring(side) .. (inside and ":i" or "")
	if listed[key] then return listed[key] end
	listedN = listedN + 1
	if listedN > PARSED_KEEP then listed, listedN = {}, 1 end   -- (each map at each level: a few at a time)
	local out = {}
	local area = areaOfMap(map)
	local A = area and withYards(campsOf(area), mapYards(map))
	if A then
		out.A = A
		for k = 1, A.n do
			if A.f[k] ~= side and A.lo[k] + (A.e[k] and ELITE_PLUS or 0) >= level + DANGER_OVER and (inside or not A.u[k]) then
				out[#out + 1] = k
			end
		end
	end
	listed[key] = out
	return out
end

-- the first camp the line from a to b passes through (the nearest along it), skipping any a or b is in: its number
local function firstIn(list, ax, ay, bx, by)
	local dx, dy = bx - ax, by - ay
	local len2 = dx * dx + dy * dy
	if len2 <= 0 then return nil end
	local A = list.A
	local X, Y, R = A.X, A.Y, A.R
	local best, bt
	for _, k in ipairs(list) do
		local x, y, r2 = X[k], Y[k], R[k] * R[k]
		local inA = (x - ax) ^ 2 + (y - ay) ^ 2 <= r2
		local inB = (x - bx) ^ 2 + (y - by) ^ 2 <= r2
		if not (inA or inB) then
			local t = ((x - ax) * dx + (y - ay) * dy) / len2
			if t > 0 and t < 1 then
				local qx, qy = ax + t * dx, ay + t * dy
				if (x - qx) ^ 2 + (y - qy) ^ 2 < r2 and (not bt or t < bt) then best, bt = k, t end
			end
		end
	end
	return best
end

local function inAny(list, x, y)
	local A = list.A
	for _, k in ipairs(list) do if (A.X[k] - x) ^ 2 + (A.Y[k] - y) ^ 2 <= A.R[k] * A.R[k] then return true end end
	return false
end

-- where to head instead of straight from (px, py) to (tx, ty) on map (percent), to go round camps well over you:
-- { x, y (percent), camp = {name, lo, hi, e} } or nil (the way is clear, or there's no data)
function ns.DangerVia(map, px, py, tx, ty)
	local list = map and dangers(map)
	if not list or #list == 0 then return nil end
	local A = list.A
	local w, h = A.w, A.h
	local ax, ay, bx, by = px * w / 100, py * h / 100, tx * w / 100, ty * h / 100
	local d = firstIn(list, ax, ay, bx, by)
	if not d then return nil end
	local first = d
	local wx, wy
	for _ = 1, DEPTH do
		-- the two spots past its sides, square to the line; the one with the shorter way, and not in another camp
		local dx, dy = bx - ax, by - ay
		local len = math.sqrt(dx * dx + dy * dy)
		local nx, ny = -dy / len, dx / len
		local out = A.R[d] * SIDE + PAD
		local bxx, byy, bl
		for s = 1, -1, -2 do
			local cx, cy = A.X[d] + s * nx * out, A.Y[d] + s * ny * out
			local l = math.sqrt((cx - ax) ^ 2 + (cy - ay) ^ 2) + math.sqrt((bx - cx) ^ 2 + (by - cy) ^ 2)
			if inAny(list, cx, cy) then l = l * 4 end
			if not bl or l < bl then bxx, byy, bl = cx, cy, l end
		end
		wx, wy = bxx, byy
		-- another camp on the way to that spot: round that one first
		local nxt = firstIn(list, ax, ay, wx, wy)
		if not nxt or nxt == d then break end
		d, bx, by = nxt, wx, wy
	end
	return { x = wx * 100 / w, y = wy * 100 / h, camp = campRec(A, d or first) }
end

-- a map's list with its camps' places in the world, kept with it: list.c the continent, list.all { { n, w, r }, ... }
local function placed(list, m)
	if list.c == nil then
		local A = list.A
		local c, n, w
		if A then c, n, w = ns.WorldOf(m, 0, 0) end
		list.c, list.n, list.w, list.all = c or false, n, w, {}
		for i, k in ipairs(c and list or {}) do list.all[i] = { n - A.Y[k], w - A.X[k], A.R[k] } end
	end
	return list
end
-- the camps well over you between two world points on one continent (m1, m2: the maps they're on), for the walking map's
-- search: { { n, w, r }, ... }; and the first of them the straight line goes through (ns.CampAcross: its record). One an
-- end stands in is smaller by as much as that end is in it: the way comes out of it and goes no further in
-- (out: the search's list, given each map's whole list too, out.sets, whose cells Walk.lua marks once and keeps with it,
-- and what's smaller this time, out.less: { n, w, r, smaller r or nil })
-- (more: other maps the way goes through, moreMaps below)
local function campsBetween(cont, an, aw, bn, bw, m1, m2, each, out, more)
	for i = 1, 2 + (more and #more or 0) do
		local m
		if i == 1 then m = m1 elseif i == 2 then m = m2 else m = more[i - 2] end
		local list = m and not (i == 2 and m == m1) and dangers(m)
		if list and #list > 0 then
			local A = list.A
			if placed(list, m).c == cont then
				if out then
					out.sets[#out.sets + 1] = list.all
				end
				for _, k in ipairs(list) do
					local n, w, r = list.n - A.Y[k], list.w - A.X[k], A.R[k]
					local da, db = (n - an) ^ 2 + (w - aw) ^ 2, (n - bn) ^ 2 + (w - bw) ^ 2
					if da < r * r then r = math.sqrt(da) - 1 end
					if db < r * r and r > 0 then r = math.sqrt(db) - 1 end
					if out and (r < A.R[k] or r < CAMP_LEAST) then out.less[#out.less + 1] = { n, w, A.R[k], r >= CAMP_LEAST and r or nil } end
					if r >= CAMP_LEAST and each(n, w, r, A, k) then return end
				end
			end
		end
	end
end
local joined   -- (the lists after the first as one, its cells marked once: { from = { list, ... }, all }. Walk.lua takes two)
function ns.CampsOnWay(cont, an, aw, bn, bw, m1, m2, more)
	local out = { sets = {}, less = {} }
	campsBetween(cont, an, aw, bn, bw, m1, m2, function(n, w, r) out[#out + 1] = { n, w, r } end, out, more)
	local sets = out.sets
	if #sets > 2 then
		local same = joined and #joined.from == #sets - 1
		for i = 2, #sets do same = same and joined.from[i - 1] == sets[i] end
		if not same then
			joined = { from = {}, all = {} }
			for i = 2, #sets do
				joined.from[i - 1] = sets[i]
				for _, k in ipairs(sets[i]) do joined.all[#joined.all + 1] = k end
			end
		end
		out.sets = { sets[1], joined.all }
	end
	return out
end
-- the other maps whose camps well over you a way goes into (path: { { n, w }, ... }, world yards), with the ones known
-- already (more), or nil when there's no other. The way from one spot in Desolace to another was round Desolace's camps
-- and 2,500 yards through Feralas's, which nobody had looked at, as only your map and the step's were (2026-12-26 in
-- game, the owner, 34: "it suggests I go down into feralas and come back up into desolace from Shen'dralas")
-- frames: { map, continent, south, north, east, west, ... }: each map in the world, whole, with its neighbors' edges in it
local FRAME, EDGE = 6, 100   -- EDGE: yards past a map's own edge a camp of its may reach
local frames, framesFor
local function framed(Q)
	if framesFor == Q.camps then return frames end
	local fr = {}
	for a in pairs(Q.camps) do
		local m = Q.maps[a]
		local c, n0, w0 = ns.WorldOf(m, 0, 0)
		local _, n1, w1 = ns.WorldOf(m, 1, 1)
		if c and n1 then
			local k = #fr
			fr[k + 1], fr[k + 2], fr[k + 3], fr[k + 4], fr[k + 5], fr[k + 6] = m, c, n1 - EDGE, n0 + EDGE, w1 - EDGE, w0 + EDGE
		end
	end
	frames, framesFor = ns.FitArray(fr, #fr), Q.camps
	return frames
end
-- a map's camps from a level up (least) that aren't your side's, the box they lie in: { south, north, east, west }, or false
-- with none. Told the first time a way comes by the map: all fifty maps' at once were a fifth of the work of a walk (the
-- speed check, 2026-12-27)
local found, foundKey, foundFor = {}, nil, nil
local function boxAt(Q, side, m, least)
	local key = side .. least
	if foundKey ~= key or foundFor ~= Q.camps then found, foundKey, foundFor = {}, key, Q.camps end
	local all = found   -- (this level's to the end, over a pause)
	if all[m] ~= nil then return all[m] end
	local raw = Q.camps[areaOfMap(m)]
	local x0, x1, y0, y1 = 0, 100, 0, 100   -- (another format: looked at)
	if packedCamps(raw) then
		x0, x1, y0, y1 = 999, -999, 999, -999
		for _, p in mobs(raw) do
			if ns.WalkPause then ns.WalkPause(0) end
			for k = 1, #p - 8, 9 do
				-- (its level alone first: the rest is read of the few well over you)
				local l, g = byte(p, k + 6) - 48, (byte(p, k + 8) - 48) % 4
				if g < 2 and (l == ANY_CODE or l + g * ELITE_PLUS >= least) then
					local x, y, r, _, _, _, f = camp(p, k)
					if f ~= side then
						x0, x1, y0, y1 = math.min(x0, x - r), math.max(x1, x + r), math.min(y0, y - r), math.max(y1, y + r)
					end
				end
			end
		end
	end
	local _, n0, w0 = ns.WorldOf(m, 0, 0)
	local _, n1, w1 = ns.WorldOf(m, 1, 1)
	local dn, dw = (n1 - n0) / 100, (w1 - w0) / 100   -- (y runs south, x east)
	all[m] = x0 <= x1 and { n0 + dn * y1 - PAD, n0 + dn * y0 + PAD, w0 + dw * x1 - PAD, w0 + dw * x0 + PAD } or false
	return all[m]
end
-- how near a way's piece (a to b) comes to a point, squared
local function near2(a, b, n, w)
	local dn, dw = b[1] - a[1], b[2] - a[2]
	local len2 = dn * dn + dw * dw
	local t = len2 > 0 and math.max(0, math.min(1, ((n - a[1]) * dn + (w - a[2]) * dw) / len2)) or 0
	return (a[1] + dn * t - n) ^ 2 + (a[2] + dw * t - w) ^ 2
end
-- a map's camps from a level up, in the world: { n, w, r, ... }, straight from its text: parsed (dangers) only when a way
-- goes into one, as a level 1's in Durotar passes by all of the Barrens' (~70 KB)
local lines, linesN, linesKey = {}, 0, nil
local function campLine(Q, side, m, least)
	local key = side .. least
	if linesKey ~= key or linesN >= PARSED_KEEP and not lines[m] then lines, linesN, linesKey = {}, 0, key end
	local L = lines[m]
	if L then return L end
	L = {}
	local raw = Q.camps[areaOfMap(m)]
	if packedCamps(raw) then
		local _, n0, w0 = ns.WorldOf(m, 0, 0)
		local mw, mh = mapYards(m)
		for _, p in mobs(raw) do
			if ns.WalkPause then ns.WalkPause(0) end
			for k = 1, mw and #p - 8 or 0, 9 do
				local x, y, r, lo, _, e, f = camp(p, k)
				if f ~= side and e < 2 and lo + e * ELITE_PLUS >= least then
					L[#L + 1], L[#L + 2], L[#L + 3] = n0 - y * mh / 100, w0 - x * mw / 100, r * (mw + mh) / 200 + PAD
				end
			end
		end
	else
		for _, c in ipairs(placed(dangers(m), m).all) do for k = 1, 3 do L[#L + 1] = c[k] end end
	end
	L = ns.FitArray(L, #L)
	if linesKey == key and not lines[m] then lines[m], linesN = L, linesN + 1 end   -- (another level's meanwhile: a pause)
	return L
end
-- the box round a way: its south, north, east and west ends
local function boxOf(path)
	local s, n, e, w = math.huge, -math.huge, math.huge, -math.huge
	for _, p in ipairs(path) do
		local a, b = p[1], p[2]
		if a < s then s = a end
		if a > n then n = a end
		if b < e then e = b end
		if b > w then w = b end
	end
	return s, n, e, w
end
-- s, n, e, w: the way's own box (boxOf): a camp outside it, or a piece away from the camp's, isn't measured
local function goesIn(path, all, s, n, e, w)
	local a, z = path[1], path[#path]
	for i = 1, #all, 3 do
		local cn, cw, r = all[i], all[i + 1], all[i + 2]
		if cn + r > s and cn - r < n and cw + r > e and cw - r < w then
			if ns.WalkPause then ns.WalkPause(0) end   -- (a long way's points by a zone's camps: a share a frame, in a search)
			local r2, cs, cn1, ce, cw1 = r * r, cn - r, cn + r, cw - r, cw + r
			-- (not one an end stands in: you're there, or going there)
			if (cn - a[1]) ^ 2 + (cw - a[2]) ^ 2 > r2 and (cn - z[1]) ^ 2 + (cw - z[2]) ^ 2 > r2 then
				local p, pn, pw = a, a[1], a[2]
				for k = 2, #path do
					local q = path[k]
					local qn, qw = q[1], q[2]
					if (pn > cs or qn > cs) and (pn < cn1 or qn < cn1) and (pw > ce or qw > ce) and (pw < cw1 or qw < cw1)
						and near2(p, q, cn, cw) < r2 then return true end
					p, pn, pw = q, qn, qw
				end
			end
		end
	end
	return false
end
-- a piece of a way comes by a box
local function by(path, s, n, e, w)
	for k = 1, #path - 1 do
		local a, b = path[k], path[k + 1]
		if math.max(a[1], b[1]) > s and math.min(a[1], b[1]) < n and math.max(a[2], b[2]) > e and math.min(a[2], b[2]) < w then return true end
	end
	return false
end
-- soon: asked on a frame that draws (CampAcross): the first time, that work (a map's box and its list) is left to a search
-- of its own, and that map isn't counted till it's done (~1 ms in one frame with the map open: the speed check, 2026-12-27)
local function moreMaps(path, cont, m1, m2, more, soon)
	local Q, side = ns.qdb, mine()
	if not (Q and Q.camps and Q.maps) then return nil end
	local least = (UnitLevel and UnitLevel("player") or 1) + DANGER_OVER
	soon = soon and ns.WalkLater
	local key = side .. least
	local fr, out, want = framed(Q), nil, nil
	local south, north, east, west = boxOf(path)
	local function inside(s, n, e, w) return north > s and south < n and west > e and east < w and by(path, s, n, e, w) end
	for i = 1, #fr, FRAME do
		local m = fr[i]
		if fr[i + 1] == cont and m ~= m1 and m ~= m2 and inside(fr[i + 2], fr[i + 3], fr[i + 4], fr[i + 5]) then
			local had = false
			for _, x in ipairs(more or {}) do had = had or x == m end
			local told = foundKey == key and foundFor == Q.camps and found[m]
			if had then   -- (gone round already)
			elseif soon and (told == nil or foundKey ~= key or foundFor ~= Q.camps) then
				want = want or {}
				want[#want + 1] = m
			else
				local x = boxAt(Q, side, m, least)
				if x and inside(x[1], x[2], x[3], x[4]) then
					if soon and not (linesKey == key and lines[m]) then
						want = want or {}
						want[#want + 1] = m
					elseif goesIn(path, campLine(Q, side, m, least), south, north, east, west) then
						if not out then out = {}; for _, o in ipairs(more or {}) do out[#out + 1] = o end end
						out[#out + 1] = m
					end
				end
			end
		end
	end
	if want then
		ns.WalkLater("camp maps", function()
			for _, m in ipairs(want) do
				local x = boxAt(Q, side, m, least)
				if x and inside(x[1], x[2], x[3], x[4]) then campLine(Q, side, m, least) end
			end
		end)
	end
	return out
end
-- a way on foot (walk: Walk.lua's ns.WalkPath or WalkPathOut) round the camps well over you, in every map it goes
-- through: searched with your map's camps and the step's, and again with any other map's it went into, WAY_AGAIN times
-- at most. Its points and its length. (A search that ends at its limit leaves the way the last one found: 17,000 yards
-- from Orgrimmar to Mount Hyjal had none, and the arrow pointed straight there, 2026-12-27)
local WAY_AGAIN = 3
function ns.CampWay(walk, cont, an, aw, bn, bw, m1, m2)
	local more, last, lastLen
	for k = 0, WAY_AGAIN do
		local path, len = walk(cont, an, aw, bn, bw, true, ns.CampsOnWay(cont, an, aw, bn, bw, m1, m2, more))
		if not path then return last, lastLen end
		last, lastLen = path, len
		-- (no map given: indoors, no camps at all)
		local also = path and m1 and k < WAY_AGAIN and moreMaps(path, cont, m1, m2, more)
		if not also then return path, len end
		more = also
	end
end
function ns.CampAcross(cont, an, aw, bn, bw, m1, m2)
	local dn, dw = bn - an, bw - aw
	local len2 = dn * dn + dw * dw
	if len2 <= 0 then return nil end
	local got, bt, gA
	local function each(n, w, r, A, k)
		local t = ((n - an) * dn + (w - aw) * dw) / len2
		if t > 0 and t < 1 and (not bt or t < bt) and (an + dn * t - n) ^ 2 + (aw + dw * t - w) ^ 2 < r * r then got, gA, bt = k, A, t end
	end
	campsBetween(cont, an, aw, bn, bw, m1, m2, each)
	-- (none of theirs: another map's the line goes through)
	local also = not got and m1 and moreMaps({ { an, aw }, { bn, bw } }, cont, m1, m2, nil, true)
	if also then campsBetween(cont, an, aw, bn, bw, nil, nil, each, nil, also) end
	return got and campRec(gA, got) or nil
end

-- "the level 16-18 Sunscale Scytheclaw" (the arrow's words for a way round)
function ns.DangerWords(c)
	if not c then return "" end
	local lv = c.lo == c.hi and tostring(c.lo) or (c.lo .. "-" .. c.hi)
	-- (2026-12-07, the text audit: the words the arrow's warning line has, "Elite camp · level 18-19"; the mob's name is
	-- on the arrow's hover)
	return "around a level " .. lv .. (c.e and " elite camp" or " camp")
end

-- a target in a camp well over you (the step is there: no way round): its words, or nil
function ns.DangerAt(map, x, y)
	local list = map and dangers(map)
	if not list or #list == 0 then return nil end
	local A = list.A
	local bx, by = x * A.w / 100, y * A.h / 100
	for _, k in ipairs(list) do
		if (A.X[k] - bx) ^ 2 + (A.Y[k] - by) ^ 2 <= A.R[k] * A.R[k] then return campRec(A, k) end
	end
	return nil
end

-- ---------------------------------------------------------------- the guide's hold
-- 2026-11-27, the owner, on a level 6 Undead priest sent to Seeking Refuge: an escort (level 7) whose giver, Bareth
-- Dawnstone, stands on the edge of the Vile Fin camp, murlocs of 7 to 10. The route picks quests by their own level and
-- nothing looked at the mobs where they're done. Now a quest whose giver or objectives are in a camp well over you, by
-- the arrow's check (its lowest level, an elite ELITE_PLUS more, DANGER_OVER or more over you; HOLD_OVER for an escort,
-- which drags you through what's round it), is held until the level that's no longer so (Guide.lua's state).
-- "In the camp" is tighter than the arrow's circle: HOLD_MIN or more of the camp's mob's own spawns within HOLD_NEAR
-- yards (HOLD_NEAR_ESCORT for an escort) of the spot. A camp's circle reaches round all of a mob's spawns linked in a
-- chain, so a wide one covers fields with none in them (the circle alone held 560 of the Horde route's 1,491 quests:
-- Fields of Grief's pumpkins in the Vile Fin Minor Oracles' circle; 2026-11-27, the play-through: +58 to +78 h to 60,
-- every race). Guide.lua's HOLDS says which quests are held (as shipped, escorts). A mob
-- the quest data has no spawns for counts by its circle only when that's small (HOLD_NEAR across). Nor a mob over
-- HOLD_TOP (Forever's level 9999 NPCs) or HOLD_ODD over the quest (a town's NPCs the data gives no side: the level 55
-- Brackenwall Smashers by the givers of Brackenwall Village, a Horde town), nor a named mob (HOLD_POP), nor the other side's NPCs (the arrow goes round
-- their guards; for a hold they held Ratchet's quests for Isaac Pearson, an Alliance level 22 standing by the givers).
-- The quest's own objective mobs don't count against it while their camp's highest is no more than HOLD_BAND over the
-- quest's level: killing them is the quest, and the quest's level already gates it. Over that (a level 7 quest for
-- level 12 mobs' drops) they count as any camp does.
local HOLD_OVER = 2           -- levels over you: an escort's
local HOLD_BAND = 1           -- levels over the quest's own: its objective mobs up to this are the quest, not a danger
local HOLD_SHARE = 0.5        -- of an objective's spawns: this share of them in camps over you and it's held
local HOLD_NEAR, HOLD_NEAR_ESCORT = 60, 100   -- yards: a camp's mobs this near a spot...
local HOLD_MIN = 3            -- ...this many of their spawns (one or two: a wanderer)
local HOLD_POP = 5            -- a mob with fewer spawns than this on the map is a named one, not a camp
local HOLD_TOP = 63           -- levels: a camp over this isn't one (no mob is)
local HOLD_ODD = 10           -- levels over the quest's own: a camp this far over isn't what it's done among
local HOLD_AREAS = 4          -- areas whose mobs' spawns are kept (the hold is worked out once a quest)

-- an area's camps in yards (campsOf, withYards), or false (no camps, or no map size)
local function areaList(area)
	local map = ns.qdb and ns.qdb.maps and ns.qdb.maps[area]
	local A = map and campsOf(area)
	if not (A and A.n > 0) then return false end
	return withYards(A, mapYards(map)) or false
end

-- the spawns on an area of each camp's mob, in yards: { [name] = { x, y, x, y, ... } } (false: the quest data hasn't
-- that mob); the last HOLD_AREAS areas asked about
local mobPts, mobOrder = {}, {}
-- every camp's mob name -> its NPC ids, from one look through the quest data's NPCs (2026-12-04, the owner's stutter: each
-- area not among the last HOLD_AREAS looked through all of them again, and a route goes back and forth between areas:
-- three quarters of the guide's first pass at login). Kept as one sorted list of numbers, each a number made from the
-- name (nameKey) and the id (key * ID_SPAN + id), looked up by halves (idsOf): a table by name was ~155 KB, the names
-- kept only as its keys (2026-12-07 memory pass; an id past ID_SPAN goes in a table of its own, over). Two names with
-- one number share their ids; mobsOf takes an NPC only when its name is the camp's
local campList, campOver, campFor = nil, nil, nil
local ID_SPAN, KEY_MOD = 2097152, 4294967291
local byte = string.byte
local function nameKey(s)   -- (its length and first and last four letters: enough to tell nearly all apart)
	local n = #s
	local a, b, c, d = byte(s, 1, 4)
	local e, f, g, h = byte(s, n > 4 and n - 3 or 5, n)
	-- (two letters a step, so it stays a whole number a double holds exactly)
	local k = ((n * 257 + (a or 0)) * 257 + (b or 0)) % KEY_MOD
	k = ((k * 257 + (c or 0)) * 257 + (d or 0)) % KEY_MOD
	k = ((k * 257 + (e or 0)) * 257 + (f or 0)) % KEY_MOD
	return ((k * 257 + (g or 0)) * 257 + (h or 0)) % KEY_MOD
end
-- a camp a hold can look at (DangerLift's candidates): its mob's spawns are asked for (mobsOf). A name a holdable camp
-- has gets the same spawns whatever other camps have it
local function holdable(f, lo) return f == "" and lo ~= nil and lo <= HOLD_TOP end
local function campIds()
	if campList and campFor == ns.qdb then return campList, campOver end
	local list, over = {}, {}
	campList, campOver, campFor = list, over, ns.qdb
	local names = {}
	-- (the names straight from the camps' text: every area's camps parsed and kept was 1.5 MB). Only the camps a hold
	-- can look at (holdable: no side, not over HOLD_TOP); the others' mobs' spawns are never asked for (2026-12-07 memory
	-- pass)
	for _, raw in pairs(ns.qdb and ns.qdb.camps or {}) do
		if packedCamps(raw) then
			for name, p in mobs(raw) do
				for k = 1, names[name] and 0 or #p - 8, 9 do
					local _, _, _, lo, _, _, f = camp(p, k)
					if holdable(f, lo) then names[name] = true; break end
				end
			end
			raw = ""
		end
		for lo, f, name in tostring(raw):gmatch("[%d%.]+,[%d%.]+,[%d%.]+,(%d+),%d+,%d,(%a*),([^;]*)") do
			if holdable(f, tonumber(lo)) then names[name] = true end
		end
	end
	for id, row in ns.Rows(ns.qdb and ns.qdb.npcs or {}) do
		local nm = ns.QRowName and ns.QRowName(row)
		if nm and names[nm] then
			local key = nameKey(nm)
			if id >= 0 and id < ID_SPAN and id % 1 == 0 then
				list[#list + 1] = key * ID_SPAN + id
			else
				over[key] = over[key] or {}
				table.insert(over[key], id)
			end
		end
	end
	table.sort(list)
	list = ns.FitArray(list)
	campList = list
	return list, over
end
-- the NPC ids kept for a name's key (campIds), each passed to fn
local function idsOf(key, fn)
	local list, over = campIds()
	local lo, hi, from = 1, #list + 1, key * ID_SPAN
	while lo < hi do   -- (the first at or past the key's)
		local mid = math.floor((lo + hi) / 2)
		if list[mid] < from then lo = mid + 1 else hi = mid end
	end
	local to = from + ID_SPAN
	while list[lo] and list[lo] < to do
		fn(list[lo] - from)
		lo = lo + 1
	end
	for _, id in ipairs(over[key] or {}) do fn(id) end
end
local function mobsOf(area, A)
	local m = mobPts[area]
	if m then return m end
	m = {}
	local seen = {}
	local function add(nm, id)
		local n = ns.QNpc(id)
		local pts = n and n.name == nm and n.spawns and n.spawns[area]
		if pts then
			local t = m[nm] or {}
			m[nm] = t
			for i = 1, #pts - 1, 2 do t[#t + 1] = pts[i] * A.w / 100; t[#t + 1] = pts[i + 1] * A.h / 100 end
		end
	end
	for k = 1, A.n do
		local nm = A.name[k]
		if not seen[nm] and holdable(A.f[k], A.lo[k]) then
			seen[nm] = true
			idsOf(nameKey(nm), function(id) add(nm, id) end)
		end
	end
	mobOrder[#mobOrder + 1] = area
	if #mobOrder > HOLD_AREAS then mobPts[table.remove(mobOrder, 1)] = nil end
	mobPts[area] = m
	return m
end

-- is (x, y) (yards) in camp k, for the hold: HOLD_MIN of its mob's spawns within near yards
local function holdsIn(A, k, mobs, x, y, near)
	local cx, cy, R = A.X[k], A.Y[k], A.R[k]
	if (cx - x) ^ 2 + (cy - y) ^ 2 > (R + near) ^ 2 then return false end
	local pts = mobs[A.name[k]]
	if not pts then return R - PAD <= HOLD_NEAR and (cx - x) ^ 2 + (cy - y) ^ 2 <= R * R end
	if #pts < HOLD_POP * 2 then return false end
	local n, n2 = 0, near * near
	for i = 1, #pts - 1, 2 do
		if (pts[i] - x) ^ 2 + (pts[i + 1] - y) ^ 2 <= n2 then
			n = n + 1
			if n >= HOLD_MIN then return true end
		end
	end
	return false
end

-- an area's camps in the order DangerLift looks through them, the highest lift first (the lowest level, an elite's
-- ELITE_PLUS more), then by number: sorted once and kept with them (A.liftOrder; it was sorted again for each spawn list)
local function liftOrder(A)
	local order = A.liftOrder
	if order then return order end
	local top = {}
	order = {}
	for k = 1, A.n do order[k], top[k] = k, A.lo[k] + (A.e[k] and ELITE_PLUS or 0) end
	table.sort(order, function(a, b) if top[a] ~= top[b] then return top[a] > top[b] end return a < b end)
	A.liftOrder = order
	return order
end
-- an area's camps by the squares their reach (near yards round the circle, and a yard more: a spot on its edge is in)
-- crosses: { [square] = { k, ... } }, each square's in liftOrder's order, so a spot looks only through its own square's
-- and finds the camp a look through them all finds. Kept with the area's camps, per near (A.lift; new when its yards are)
local LIFT_CELL, LIFT_KEY, LIFT_GRID_PTS = 1000, 4096, 8   -- yards a square, the squares' key, spots from which it's used
local NONE = {}
local function liftCells(A, near)
	local L = A.lift
	if not L or L.X ~= A.X then L = { X = A.X }; A.lift = L end
	local cells = L[near]
	if cells then return cells end
	cells = {}
	local floor, X, Y = math.floor, A.X, A.Y
	for _, k in ipairs(liftOrder(A)) do
		local r = A.R[k] + near + 1
		for gx = floor((X[k] - r) / LIFT_CELL), floor((X[k] + r) / LIFT_CELL) do
			for gy = floor((Y[k] - r) / LIFT_CELL), floor((Y[k] + r) / LIFT_CELL) do
				local key = gx * LIFT_KEY + gy
				local l = cells[key]
				if not l then l = {}; cells[key] = l end
				l[#l + 1] = k
			end
		end
	end
	L[near] = cells
	return cells
end

-- a quest's giver or one of its objectives, its spawns ({ [area] = {x, y, x, y, ...} }): the level from which it's clear
-- of camps well over you, and the camp that holds it till then (0, nil: never held). escort: HOLD_OVER levels, not
-- DANGER_OVER. own: { [mob name] = true }, the quest's objective mobs, and qlvl its level (HOLD_BAND above). Works for
-- any level (the guide asks at yours): a spot in a camp whose lowest is lo (an elite's lo + ELITE_PLUS) is held while
-- lo >= your level + over, so until lo - over + 1. Several spawns: held while HOLD_SHARE of them are
function ns.DangerLift(spawns, escort, own, qlvl)
	local over = escort and HOLD_OVER or DANGER_OVER
	local near = escort and HOLD_NEAR_ESCORT or HOLD_NEAR
	local lifts = {}
	for area, pts in pairs(spawns or {}) do
		if ns.GuideSlice then ns.GuideSlice("holds: a zone's camps") end
		local A = areaList(area)
		local mobs = A and mobsOf(area, A)
		if ns.GuideSlice then ns.GuideSlice("holds: its spots") end
		-- (the camps that could hold a spot, the highest lift first, each with its circle and the hold's reach round it:
		-- a spot stops at the first that holds it, the camp a look through them all finds. Each spot looked through
		-- every camp, ~15 ms for a quest with spawns all over a map the first time its hold was asked; 2026-12-07, Details >
		-- Speed's "Guide: working out the steps")
		-- (the area's camps already in that order, liftOrder: the ones that could hold it taken in turn)
		local cand, lv, reach = {}, {}, {}
		if A then
			for _, k in ipairs(liftOrder(A)) do
				local lo, nm = A.lo[k], A.name[k]
				local l = lo + (A.e[k] and ELITE_PLUS or 0) - over + 1
				if l > 0 and A.f[k] == "" and lo <= HOLD_TOP and not (qlvl and lo >= qlvl + HOLD_ODD)
					and not (own and own[nm] and qlvl and A.hi[k] <= qlvl + HOLD_BAND) then
					cand[#cand + 1], lv[k], reach[k] = k, l, (A.R[k] + near) ^ 2
				end
			end
		end
		local X, Y, nc = A and A.X, A and A.Y, #cand
		-- (several spots: each looks only through the camps whose reach crosses its square, liftCells, the candidates among
		-- them in the same order, so the same camp's found. Every spot through every camp was ~1 ms a spawn list the first
		-- time a quest with spots all over a map was asked, three lists in one step of a pass; 2026-12-07, the speed
		-- check's stress run)
		local cells = A and nc > 0 and #pts >= LIFT_GRID_PTS * 2 and liftCells(A, near) or nil
		for i = 1, #pts - 1, 2 do
			-- (a share a frame here too, every ten spots: one quest's long list was ~3 ms in one go in the Barrens, 2026-12-29)
			if i % 20 == 19 and ns.GuideSlice then ns.GuideSlice("holds: spot by spot") end
			local best, bk = 0, nil
			if A then
				local x, y = pts[i] * A.w / 100, pts[i + 1] * A.h / 100
				if cells then
					local list = cells[math.floor(x / LIFT_CELL) * LIFT_KEY + math.floor(y / LIFT_CELL)] or NONE
					for c = 1, #list do
						local k = list[c]
						if lv[k] then   -- (a candidate)
							local dx, dy = X[k] - x, Y[k] - y
							if dx * dx + dy * dy <= reach[k] and holdsIn(A, k, mobs, x, y, near) then best, bk = lv[k], k; break end
						end
					end
				else
					for c = 1, nc do
						local k = cand[c]
						local dx, dy = X[k] - x, Y[k] - y
						if dx * dx + dy * dy <= reach[k] and holdsIn(A, k, mobs, x, y, near) then best, bk = lv[k], k; break end
					end
				end
			end
			lifts[#lifts + 1] = { best, bk and campRec(A, bk) }
		end
	end
	if #lifts == 0 then return 0, nil end
	table.sort(lifts, function(a, b) return a[1] > b[1] end)
	local l = lifts[math.max(1, math.ceil(#lifts * HOLD_SHARE))]
	return l[1], l[2]
end

-- ---------------------------------------------------------------- deaths (2026-12-08)
-- The owner, dead twice to Burning Destroyers at 25 (level 26-27, not elite: under the camp rule's DANGER_OVER):
-- "I've died twice to these, they're too strong for my level". When you die, the mobs that were on you are noted (your
-- target, else the step's mobs in view); DEATHS_HOLD deaths to one kind of mob near your level and its quests are held
-- like a camp over you, till you're DEATH_PLUS levels over the last one. Per character, kept in your saved data
local DEATHS_HOLD, DEATH_PLUS, DEATH_BAND = 2, 2, 1   -- deaths; levels on from the last; a death at most this far back counts
local function deathsOf()
	local db = ns.db
	if not db then return nil end
	if type(db.deaths) ~= "table" then db.deaths = {} end
	local k = ns.CharKey and ns.CharKey() or "?"
	if type(db.deaths[k]) ~= "table" then db.deaths[k] = {} end
	return db.deaths[k]
end
local function npcOf(unit)
	local g = ns.SafeGUID and ns.SafeGUID(unit)
	local id = g and tonumber(g:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)%-"))
	return id
end
-- the mobs on you as you died: { [npc] = true }
local function killers()
	local out = {}
	local t = npcOf("target")
	if t then out[t] = true; return out end
	local cur = ns.GuideStepsCached and ns.GuideStepsCached(1)[1]
	local q = cur and cur.st and cur.st.q
	local set = q and ns.QuestMobSet and ns.QuestMobSet(q)
	if set and ns.WantedInView then
		for npc in pairs(set) do if ns.WantedInView({ [npc] = true }) > 0 then out[npc] = true end end
	end
	return out
end
function ns.DeathNote(mobs, level)
	local D = deathsOf()
	if not D then return end
	level = level or (UnitLevel and UnitLevel("player")) or 1
	if ns.Known and not ns.Known(level) then return end
	for npc in pairs(mobs or killers()) do
		local d = D[npc]
		if type(d) ~= "table" or level > (d.lv or 0) + DEATH_BAND then d = { n = 0 } end   -- (one long ago: a fresh count)
		d.n, d.lv, d.t = (d.n or 0) + 1, level, time and time() or 0
		D[npc] = d
	end
	if ns.GuideHoldReset then ns.GuideHoldReset() end
	if ns.GuideRedo then ns.GuideRedo() end
end
-- a quest's mobs you've died to: the level it's held till and the record { name, lo, hi, died } (0, nil: none)
function ns.DeathLift(q)
	local D = ns.db and type(ns.db.deaths) == "table" and ns.db.deaths[ns.CharKey and ns.CharKey() or "?"]
	if type(D) ~= "table" then return 0, nil end
	local best, rec = 0, nil
	for npc in pairs(ns.QuestMobSet and ns.QuestMobSet(q) or {}) do
		local d = D[npc]
		if type(d) == "table" and (d.n or 0) >= DEATHS_HOLD then
			local lift = (d.lv or 0) + DEATH_PLUS
			if lift > best then
				local n = ns.QNpc and ns.QNpc(npc)
				best, rec = lift, { name = n and n.name or "these mobs", lo = n and n.min or 0, hi = n and (n.max or n.min) or 0,
					f = "", died = d.n }
			end
		end
	end
	return best, rec
end
local deathFrame = CreateFrame("Frame")
pcall(deathFrame.RegisterEvent, deathFrame, "PLAYER_DEAD")
deathFrame:SetScript("OnEvent", function() if ns.db then pcall(ns.DeathNote) end end)

-- "the Vile Fin Muckdweller camp, level 9-10" (a hold's words)
function ns.DangerCampWords(c)
	if not c then return "" end
	local lv = c.lo == c.hi and tostring(c.lo) or (c.lo .. "-" .. c.hi)
	return "the " .. (c.name or "mobs") .. (c.e and " elite" or "") .. " camp, level " .. lv
end

-- (tests)
ns.DangerReset = function()
	parsed, parsedOrder, listed, listedN, sizes, mobPts, mobOrder, campList = {}, {}, {}, 0, {}, {}, {}, nil
	eliteBy, eliteOrder = {}, {}
end
ns.DangerCampIds = function(name)   -- (tests: the NPC ids mobsOf takes for a camp's mob name, sorted)
	local out = {}
	idsOf(nameKey(name), function(id)
		local n = ns.QNpc(id)
		if n and n.name == name then out[#out + 1] = id end
	end)
	table.sort(out)
	return out
end
ns.DangerLiftSquare = function(yards)   -- (tests: DangerLift's squares this many yards, 0: none)
	LIFT_CELL, LIFT_GRID_PTS = yards > 0 and yards or LIFT_CELL, yards > 0 and 8 or math.huge
	for _, A in pairs(parsed) do A.lift = nil end
end
