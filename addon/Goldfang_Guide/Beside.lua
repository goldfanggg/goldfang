-- Quests done beside the ones you're on (2026-12-26 in game, the owner, offered The Corrupter by Maurin Bonesplitter, its
-- scalp off the Hatefury Shadowstalkers Hate the Hatefury has you kill: "why dont I pick this up?"; Carved Centaur Totems,
-- off the Kolkar round Khan Dez'hepah, the day before). The route plans each quest by its own cost, and can't know what a
-- random drop has opened for you. So a quest off the route that someone you talk to offers is taken when all it needs
-- is had from mobs you're killing for a quest in your log, or that live right where you're going for one; then it's done
-- in that quest's step, and handed in as any quest of your log is (ns.GuideHandinsFirst).
local _, ns = ...
local GS = ns.GuideShared

local SPOT = 100        -- yards: its mobs this near where you're going for the other quest are there too
local SPAWNS = 3        -- of its mobs there, at least (one that's alone counts as itself)
local KILLS = 25        -- kills it takes past what you're there for, at most
local KINDS = 6         -- kinds of mob that drop an item, looked for on the map; of more, only the other quest's own count
local RATE = 0.35       -- a drop rate the data doesn't know
local BACK = 250        -- yards: whoever takes it, from its giver
local STAY = 250        -- yards: its step once the other quest's done, while its mobs are this near you
GS.BESIDE = true        -- (the play-through's experiments turn it off)

-- yards a map percent, across and down, of an area
local scale = {}
local function yards(a)
	local s = scale[a]
	if not s then
		local o = { area = a, x = 50, y = 50 }
		s = { ns.YardsBetween(o, { area = a, x = 51, y = 50 }) or 0, ns.YardsBetween(o, { area = a, x = 50, y = 51 }) or 0 }
		scale[a] = s
	end
	return s[1], s[2]
end
-- where a quest's objectives are, a kind's first few: { area = { x, y, x, y, ..., box = { west, east, north, south } } }, in
-- yards, the box SPOT wider. The last one asked for is kept: a pass asks of one quest after the other
local spotsOf, spotsFor
local function spots(q)
	if spotsFor == q then return spotsOf end
	local out = {}
	local Q = ns.Quest(q)
	local function add(sp)
		for a, pts in pairs(sp or {}) do
			local kx, ky = yards(a)
			local t = out[a] or { box = { math.huge, -math.huge, math.huge, -math.huge } }
			out[a] = t
			local b = t.box
			for i = 1, math.min(#pts, 24), 2 do
				local x, y = pts[i] * kx, pts[i + 1] * ky
				t[#t + 1] = x; t[#t + 1] = y
				b[1], b[2] = math.min(b[1], x - SPOT), math.max(b[2], x + SPOT)
				b[3], b[4] = math.min(b[3], y - SPOT), math.max(b[4], y + SPOT)
			end
		end
	end
	for id in pairs(ns.QuestMobSet(q)) do ns.GuideSlice("quests beside yours"); local n = ns.QNpc(id); add(n and n.spawns) end
	for _, id in ipairs(Q and Q.obj and Q.obj[2] or {}) do local o = ns.QObject(id); add(o and o.spawns) end
	spotsOf, spotsFor = out, q
	return out
end
-- a mob you'd meet on quest b's objectives: one of its own, or SPAWNS of its kind right by them
-- (near: look on the map too, not only at whose they are)
local function there(id, b, near_)
	if ns.QuestMobSet(b)[id] then return true end
	if not near_ then return false end
	local at = spots(b)
	local n = ns.QNpc(id)
	local near, all = 0, 0
	for a, pts in pairs(n and n.spawns or {}) do
		local t = at[a]
		all = all + #pts / 2
		if t then
			local kx, ky = yards(a)
			local b = t.box
			for i = 1, #pts, 2 do
				local x, y = pts[i] * kx, pts[i + 1] * ky
				if x >= b[1] and x <= b[2] and y >= b[3] and y <= b[4] then
					for k = 1, #t, 2 do
						local dx, dy = t[k] - x, t[k + 1] - y
						if dx * dx + dy * dy <= SPOT * SPOT then near = near + 1; break end
					end
					if near >= SPAWNS then return true end
				end
			end
		end
	end
	return all > 0 and near == all
end
-- quest q done beside quest b: every objective of it from mobs there, in KILLS kills at most
local kept, keptFor = {}, nil
function ns.GuideBesideOf(q, b)
	if keptFor ~= ns.qdb then kept, keptFor, spotsFor = {}, ns.qdb, nil end
	local key = q * 200000 + b
	if kept[key] ~= nil then return kept[key] end
	ns.GuideSlice("quests beside yours")   -- (in a guide pass: a share a frame)
	local Q = ns.Quest(q)
	local o, c = Q and Q.obj or {}, Q and Q.counts or {}
	local ok, kills = #(o[2] or {}) == 0 and #(o[1] or {}) + #(o[3] or {}) > 0, 0
	-- (of another zone's quest only the mobs they share: the map's looked at for the zone's own)
	local B = ns.Quest(b)
	local map = Q and B and Q.zone == B.zone
	for _, id in ipairs(ok and o[1] or {}) do
		if not there(id, b, map) then ok = false; break end
		kills = kills + (c[id] or 1)
	end
	for _, iid in ipairs(ok and o[3] or {}) do
		local rate, it = 0, ns.QItem(iid)
		local kinds, d = it and it.npcs or {}, nil
		for _, id in ipairs(kinds) do
			ns.GuideSlice("quests beside yours")
			if there(id, b, map and #kinds <= KINDS) then
				d = d or ns.QDrops(iid) or {}
				-- (its own rate; one the data doesn't name, the best it has for the item. 2026-12-29, the play-through: the
				-- pages of Stranglethorn's chapters, 1-4 in a hundred from the few trolls named, were taken for 35 from the rest,
				-- an hour or more each)
				local r, most = -1, -1
				for i = 1, #d, 3 do
					if d[i] == id then r = d[i + 1] end
					most = math.max(most, d[i + 1] or -1)
				end
				rate = math.max(rate, r > 0 and r or most > 0 and most or RATE)
			end
		end
		if rate == 0 then ok = false; break end
		kills = kills + (c[iid] or 1) / rate
	end
	kept[key] = ok and kills <= KILLS
	return kept[key]
end
local function ownKind(Q)   -- (not one with a clock, a group, a walk with someone, or your class's: the route's own)
	return Q and not (Q.grp or Q.timer or Q.escort or Q.ev or Q.craft or Q.need or (Q.cls and Q.cls > 0)) and not (Q.start and Q.start[3] and #Q.start[3] > 0)
end
-- the quest of the route in your log that quest q goes with, or nil (entries: your log's, when they're read already)
local function gray(q, level) local l = ns.QuestLevelOf(q); return l and l <= ns.QuestGreyLevel(level) end
-- are its mobs ones you can fight? (they're the other quest's, which isn't held, or right by them: only their level and your
-- deaths to them are asked, not every camp round them as ns.GuideHeldAt does)
local OVER = 2          -- levels over you, as the route's holds
local function fair(q, level)
	if ns.DeathLift and ns.DeathLift(q) > level then return false end
	for id in pairs(ns.QuestMobSet(q)) do
		local n = ns.QNpc(id)
		if n and (n.min or 0) <= level + OVER then return true end
	end
	return false
end
-- could it be done beside another at this level? (kept: a pass asks it of every quest of your log off the route)
local fits, fitsAt, fitsFor = {}, nil, nil
local function fit(q, level)
	if fitsAt ~= level or fitsFor ~= ns.qdb then fits, fitsAt, fitsFor = {}, level, ns.qdb end
	local f = fits[q]
	if f == nil then
		f = ownKind(ns.Quest(q)) and next(ns.QuestMobSet(q)) and not gray(q, level) and true or false
		fits[q] = f
	end
	return f
end
function ns.GuideBesideMate(q, level, entries)
	if not GS.BESIDE or not fit(q, level) or not fair(q, level) then return nil end
	for _, e in ipairs(entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}) do
		local id = e.id
		-- (held last, of one that goes with it: it looks at every camp round its mobs, and this can run outside a guide pass)
		if id ~= q and not e.complete and GS.InGuide(id) and ns.GuideBesideOf(q, id) and not ns.GuideHeldAt(id, "c", level) then return id end
	end
	return nil
end
-- a quest off the route worth taking from who you're talking to: the quest it goes with, or nil
function ns.GuideBeside(q)
	if ns.GuideInOrder() then return nil end   -- (a route followed in its own order: nothing it doesn't have. 2026-12-29)
	local Q = GS.BESIDE and q and not GS.InGuide(q) and ns.Quest(q)
	local level = UnitLevel and UnitLevel("player") or 1
	if not (ownKind(Q) and ns.GuideCanTake(Q, level)) then return nil end
	-- (whoever takes it, by who gives it: no trip of its own to hand it in)
	local s, f = ns.QNpc(Q.start and Q.start[1] and Q.start[1][1]), ns.QNpc(Q.finish and Q.finish[1] and Q.finish[1][1])
	if not (s and f) then return nil end
	if s ~= f then
		local function place(n) for a, p in pairs(n.spawns or {}) do return { area = a, x = p[1], y = p[2] } end end
		local y = ns.YardsBetween(place(s), place(f))
		if not y or y > BACK then return nil end
	end
	local mate = ns.GuideBesideMate(q, level)
	return mate
end
-- GuideSteps: the quests off the route in your log whose mobs are where a step has you go, in that step; one whose other
-- quest is done, while its mobs are by you
function ns.GuideBesideSteps(order, log, level, here, skipped)
	if not GS.BESIDE then return end
	local ids, open = {}, {}
	for q, e in pairs(log) do
		if not e.complete and not e.failed and not skipped[q] and not GS.InGuide(q) and fit(q, level) then open[q] = e end
	end
	if not next(open) then return end
	local mates = {}   -- (the places in order of what you're doing for a quest in your log)
	for k, t in ipairs(order) do
		if t.st and not t.special then
			open[t.st.q] = nil   -- (a step of its own already)
			if t.st.k == "c" and log[t.st.q] then mates[#mates + 1] = k end
		end
	end
	for q in pairs(open) do ids[#ids + 1] = q end
	table.sort(ids)
	-- (one of the route's after the other, all of yours against it: where its mobs are is worked out once)
	local at = {}
	for _, k in ipairs(mates) do
		for _, q in ipairs(ids) do
			if at[q] == nil and ns.GuideBesideOf(q, order[k].st.q) then at[q] = fair(q, level) and order[k] end
		end
	end
	for k = #order, 1, -1 do
		local t = order[k]
		for n = #ids, 1, -1 do
			local q = ids[n]
			if at[q] == t then
				t.st.grp = t.st.grp or ("beside" .. t.st.q)
				if not ns.GuideSentTo(q) then GS.Later(function() ns.GuideSentTo(q, true) end) end
				table.insert(order, k + 1, { st = { k = "c", q = q, leg = t.st.leg, grp = t.st.grp }, i = t.i, key = t.key, beside = true })
			end
		end
	end
	for _, q in ipairs(ids) do
		if at[q] == nil and order[1] and here and ns.GuideSentTo(q) then   -- (one it was done beside: not any quest near you)
			local _, _, w = ns.GuideText({ k = "c", q = q }, open[q])
			local y = w and w.area == here and ns.ArrowBearing and ns.ArrowBearing(w)
			if y and y <= STAY and not order[1].special then
				table.insert(order, 1, { st = { k = "c", q = q, leg = order[1].st.leg }, i = order[1].i, key = order[1].key, beside = true })
			end
		end
	end
end
