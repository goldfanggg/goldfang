-- Goldfang quests (2026-11-15: the owner asked for quest help in the app): lookups over Goldfang's own quest
-- database (Quests.lua, built by the pipeline from public Forever quest data and Classic quest gold), and the Quests tab:
-- what's available where you are, any quest, NPC or item by name, and for a quest who gives it, where its mobs and
-- items are, where to hand it in and what it pays.
local _, ns = ...

local GREY, WHITE, GREEN, YELLOW, ORANGE, RED = "|cff8d8b85", "|cffffffff", "|cff5fbf5f", "|cffffd200", "|cffff8040", "|cffe06060"

local function has(mask, n) return mask and math.floor(mask / 2 ^ (n - 1)) % 2 == 1 end
local function db() return ns.qdb or { quests = {}, npcs = {}, objects = {}, items = {}, zones = {} } end
-- (a packed table's rows can't change while it's the same table, Pack.lua: its row isn't looked up again to check)
local packedT = setmetatable({}, { __mode = "k" })
local function isPacked(t)
	local v = packedT[t]
	if v == nil then
		local mt = getmetatable(t)
		v = mt ~= nil and mt.packed ~= nil
		packedT[t] = v
	end
	return v
end

-- Quests.lua keeps spawns as one string per NPC/object ("zone:x,y,x,y|zone:x,y") and a lone quest giver as a number,
-- to save memory; these turn them back into {zone = {x, y, ...}} and {{npcs}, {objects}, {items}}, once each.
-- kept (pins rebuild often), but bounded: past SPAWN_CACHE_MAX decoded rows it starts again (2026-11-15 review: a weak
-- cache was freed and rebuilt on every pin rebuild)
local SPAWN_CACHE_MAX = 500
local spawnCache, spawnCount = { n = {}, o = {} }, 0
-- {zone = {x, y, ...}} added to `out`: "zone!" with two characters a coordinate (questdb._sppack, quests format 2: a
-- third of the memory), or "zone:" as text
local function points(raw, out)
	for zone, how, list in raw:gmatch("(%d+)([:!])([^|]+)") do
		local pts = {}
		if how == "!" then
			for i = 1, #list - 1, 2 do
				local a, b = list:byte(i, i + 1)
				pts[#pts + 1] = ((a - 48) * 32 + b - 48) / 10
			end
		else
			for v in list:gmatch("[^,]+") do pts[#pts + 1] = tonumber(v) end
		end
		-- (a list grown one at a time holds up to twice the room it needs: kept at its size)
		out[tonumber(zone)] = #pts > 2 and #pts < 200 and { unpack(pts) } or pts
	end
	return out
end
local function spawns(kind, id, raw)
	if type(raw) ~= "string" then return raw end
	local c = spawnCache[kind][id]
	if c then return c end
	c = points(raw, {})
	spawnCount = spawnCount + 1
	if spawnCount > SPAWN_CACHE_MAX then spawnCache, spawnCount = { n = {}, o = {} }, 1 end
	spawnCache[kind][id] = c
	return c
end
local function givers(g)
	if type(g) == "number" then return { { g } } end
	return g
end

local function questFromTable(id, q)   -- a quest row as a table (older Quests.lua files)
	if not q then return nil end
	return { id = id, name = q[1], lvl = q[2], req = q[3], zone = q[4], start = givers(q[5]), finish = givers(q[6]), obj = q[7], pre = q[8],
		nxt = q[9], money = q[10], xp = q[11], counts = q[12], src = q[13], pre1 = q[14], cls = q[15], gv = q[16], gx = q[17],
		craft = q.craft }
end
-- NPCs, objects and items are one TAB-separated string each in Quests.lua (2026-11-15 memory pass: ~2.5 MB less than
-- a table per row); split here when looked up. Tables (older files, tests) pass through.
local function fields(raw)
	if type(raw) ~= "string" then return raw end
	local out, i = {}, 0
	for f in (raw .. "\t"):gmatch("([^\t]*)\t") do
		i = i + 1
		if f ~= "" then out[i] = f end
	end
	return out
end
-- "npc:obj,obj;npc:obj" -> { [npc] = { obj, ... } } (questdb.render's 28th field: what an object summons, 2026-12-08)
local function usesOf(s)
	if not s or s == "" then return nil end
	local out
	for npc, objs in s:gmatch("(%d+):([%d,]+)") do
		local l = {}
		for o in objs:gmatch("%d+") do l[#l + 1] = tonumber(o) end
		out = out or {}
		out[tonumber(npc)] = l
	end
	return out
end
local function ids(s)
	if type(s) ~= "string" then return s end
	local out = {}
	for v in s:gmatch("[^,]+") do out[#out + 1] = tonumber(v) end
	return #out > 0 and out or nil
end
-- a row's name without splitting it (search scans every row)
local function rowName(row)
	if type(row) == "string" then return row:match("^[^\t]*") end
	return row and row[1]
end
ns.QRowName = rowName

-- "n,n;o,o;i,i" -> {{npcs}, {objects}, {items}}
local function group(s)
	if type(s) ~= "string" then return s end
	local out, k = {}, 0
	for part in (s .. ";"):gmatch("([^;]*);") do
		k = k + 1
		out[k] = ids(part)
	end
	return out
end
local function countsOf(s)
	if type(s) ~= "string" then return s end
	local out
	for id, n in s:gmatch("(%d+)=(%d+)") do
		out = out or {}
		out[tonumber(id)] = tonumber(n)
	end
	return out
end
local N_ = tonumber
-- a quest's races: every race of a side is its letter (questdb.SIDE_RACES, quests format 3), else the bits
local SIDE_RACES = { A = 4294967373, H = 8589934770 }
local function racesOf(v) return v and (SIDE_RACES[v] or N_(v)) end

-- decoded quests, kept while something holds them (weak values: the collector takes the rest), for the data they were
-- read from (2026-11-27: a guide pass decoded the same quests over and over, ~45% of its ~32 ms). A quest's minutes
-- aren't kept: they change as you play (Learn.lua), so Q.mins is worked out when read
local qcache, qcacheFor = setmetatable({}, { __mode = "v" }), nil
local minsMeta = { __index = function(Q, k)
	if k == "mins" then
		local est = rawget(Q, "_est")
		return ns.QuestMinutes and ns.QuestMinutes(rawget(Q, "id"), est) or est
	end
end }
function ns.Quest(id)
	local quests = db().quests
	if quests ~= qcacheFor then qcache, qcacheFor = setmetatable({}, { __mode = "v" }), quests end
	local Q = qcache[id]
	if Q then return Q end
	local raw = quests[id]
	if type(raw) ~= "string" then return questFromTable(id, raw) end
	local q = fields(raw)
	Q = setmetatable({ id = id, name = q[1], lvl = N_(q[2]), req = N_(q[3]), zone = N_(q[4]), start = group(q[5]), finish = group(q[6]),
		obj = group(q[7]), pre = ids(q[8]), nxt = N_(q[9]), money = N_(q[10]), xp = N_(q[11]), counts = countsOf(q[12]),
		src = N_(q[13]), pre1 = ids(q[14]), cls = N_(q[15]), gv = N_(q[16]), gx = N_(q[17]), races = racesOf(q[18]),
		excl = ids(q[19]), grp = N_(q[20]), skill = N_(q[22] and q[22]:match("^%d+")),
		skillRank = N_(q[22] and q[22]:match(":(%d+)$")), ev = N_(q[23]), timer = N_(q[24]), escort = q[25] == "1" or nil,
		spread = q[26] == "1" or nil,   -- (its mobs spread over the zone: done as you go, Guide.lua)
		need = ids(q[27]),   -- (the items it needs in your bags before an objective can be done, Guide.lua)
		use = usesOf(q[28]),   -- (a target an object summons: { [npc] = { objects } }, Goldfang Guide's GuideWhere)
		craft = N_(q[29]),   -- (an item it needs that only a profession, or the AH, gives: wowgold.questdb._crafted_needs)
		_est = tonumber(q[21]) }, minsMeta)   -- (mins: Learn.lua's, yours, else this estimate; minsMeta above)
	qcache[id] = Q
	return Q
end
-- One field of a quest's row (Quests.lua's TAB-separated string), read without decoding the rest: nil when it's empty.
-- For what's asked of every quest on the route (2026-12-07 memory pass: the chains and the quests an item starts decoded
-- each of the route's quests in full three times at login, ~4,000 quests, and the decoded quests' cache, though weak,
-- kept room for all of them, ~80 KB). A table row (an older file, a test) is decoded as before
local find, sub, TAB = string.find, string.sub, "\t"
local function rowField(row, n)
	local s = 1
	for _ = 2, n do
		local t = find(row, TAB, s, true)
		if not t then return nil end
		s = t + 1
	end
	local e = find(row, TAB, s, true)
	local v = sub(row, s, (e or 0) - 1)
	if v == "" then return nil end
	return v
end
-- the next quest in its chain (ns.Quest(id).nxt), or nil
function ns.QuestChainNext(id)
	local raw = db().quests[id]
	if type(raw) ~= "string" then
		local Q = ns.Quest(id)
		return Q and Q.nxt
	end
	return N_(rowField(raw, 9))
end
-- the XP it gives (ns.Quest(id).gx, Forever's own, else .xp), read from its row, or 0 (the guide's past-60 rule asks of
-- each hand-in left on the route: GuideRoute.lua's GS.Past60)
function ns.QuestXPOf(id)
	local raw = db().quests[id]
	if type(raw) ~= "string" then
		local Q = ns.Quest(id)
		return Q and (Q.gx or Q.xp) or 0
	end
	return N_(rowField(raw, 17)) or N_(rowField(raw, 11)) or 0
end
-- its class and race masks (ns.Quest(id).cls, .races), read from its row (the class quests' list asks of each of the
-- route's steps: 2026-12-16)
function ns.QuestClassRaces(id)
	local raw = db().quests[id]
	if type(raw) ~= "string" then
		local Q = ns.Quest(id)
		return Q and Q.cls, Q and Q.races
	end
	return N_(rowField(raw, 15)), racesOf(rowField(raw, 18))
end
-- the first id in "n,n" (ids' first: the first that's a number), or nil
local function firstId(part)
	for v in part:gmatch("[^,]+") do
		local n = tonumber(v)
		if n then return n end
	end
	return nil
end
-- the item that starts a quest no NPC or object gives (from ns.Quest(id).start: no NPC, no object, an item), or nil
function ns.QuestStartItem(id)
	local raw = db().quests[id]
	if type(raw) ~= "string" then
		local Q = ns.Quest(id)
		local st = Q and Q.start
		if st and not (st[1] and st[1][1]) and not (st[2] and st[2][1]) and st[3] and st[3][1] then return st[3][1] end
		return nil
	end
	local f = rowField(raw, 5)
	if not f then return nil end
	local npcs, objects, items = f:match("^([^;]*);?([^;]*);?([^;]*)")
	if firstId(npcs) or firstId(objects) then return nil end
	return firstId(items)
end

-- a quest's level without splitting its row (the available-quests scan looks at every quest)
local function questLevel(raw)
	if type(raw) == "string" then return tonumber(raw:match("^[^\t]*\t([^\t]*)")) end
	return raw and raw[2]
end

-- a quest's level without decoding the rest of it (the guide checks hundreds of steps; kept for a packed table, whose
-- rows can't change: 2026-12-05, a guide pass asked for the same ones again each time)
local levels, levelsT, levelsN, LEVELS_MAX = {}, nil, 0, 1500
-- (kept packed, LV_PER quests to a number, each (level + 1) x 128^slot, 1 for none: a table by quest was 80 KB after
-- login, 2,048 slots for ~1,500 quests; the route's quests come in runs of ids. 2026-12-21, the owner: "find ways to
-- optimize it again")
local LV_PER, LV_P, floor = 7, {}, math.floor
for i = 0, LV_PER - 1 do LV_P[i] = 128 ^ i end
-- (the level your quest log shows for a quest you have, over the data's: Forever's can differ. Tracker.lua's
-- ns.QuestLogRead keeps them; 2026-12-12, "the quest was grey for me")
local logLevels = {}
function ns.QuestLogLevel(id, lvl)
	if type(id) == "number" and type(lvl) == "number" and lvl > 0 then logLevels[id] = lvl end
end
function ns.QuestLevelOf(id)
	local own = logLevels[id]
	if own then return own end
	local t = db().quests
	if not isPacked(t) then return questLevel(t[id]) end
	if t ~= levelsT then levels, levelsT, levelsN = {}, t, 0 end
	if type(id) ~= "number" or id < 0 or id % 1 ~= 0 then return questLevel(t[id]) end
	local slot = id % LV_PER
	local blk = (id - slot) / LV_PER
	local b = levels[blk] or 0
	local c = floor(b / LV_P[slot]) % 128
	local v
	if c > 0 then
		v = c > 1 and c - 1 or false
	else
		v = questLevel(t[id]) or false
		if not v or (v % 1 == 0 and v >= 0 and v < 126) then
			levelsN = levelsN + 1
			if levelsN > LEVELS_MAX then levels, levelsN, b = {}, 1, 0 end
			levels[blk] = b + (v and v + 1 or 1) * LV_P[slot]
		end
	end
	return v or nil
end

-- its spawns with where you found it (Learn.lua's ns.LearnedSpawnsOf: where you found it when the data has it in one
-- place, else the data's with yours added), whether the newest place you found it was indoors (inside: reached by its
-- way in, Paths.lua), and that place { area, x, y } (insideAt, when it was)
local function placed(kind, id, raw)
	local data = spawns(kind, id, raw)
	if not ns.LearnedSpawnsOf then return data end
	return ns.LearnedSpawnsOf(kind, id, data)
end
-- the path an NPC walks ("zone:x,y,x,y", in order: Quests.lua's 7th field), as {zone = {x, y, ...}}
local function pathOf(raw)
	if type(raw) ~= "string" or raw == "" then return nil end
	local out = points(raw, {})
	return next(out) and out or nil
end

-- whether a walked path goes round (2026-11-27): its last point leads back to its first in a step like its others.
-- Else it's walked up and down (the data keeps a there-and-back route's way out only)
function ns.PathLoops(pts)
	local n = pts and #pts or 0
	if n < 8 then return false end   -- (three points or fewer: there and back)
	local steps = {}
	for i = 1, n - 3, 2 do steps[#steps + 1] = math.sqrt((pts[i + 2] - pts[i]) ^ 2 + (pts[i + 3] - pts[i + 1]) ^ 2) end
	table.sort(steps)
	local mid = steps[math.floor((#steps + 1) / 2)]
	return math.sqrt((pts[1] - pts[n - 1]) ^ 2 + (pts[2] - pts[n]) ^ 2) <= math.max(2 * mid, 0.3)
end

-- the words for where it is up or down (Quests.lua's floor: "d" downstairs, "u" upstairs), short and for the hover
local FLOOR_WORDS = { d = { "downstairs", "Downstairs: in a cellar or a lower floor",
	"downstairs: take the stairs down" }, u = { "upstairs", "Upstairs: on a higher floor",
	"upstairs: take the stairs up" },
	-- (inside a dungeon, at its entrance: Quests.lua's "i", 2026-12-02; Forever's dungeons' givers and hand-ins)
	i = { "inside", "Inside the dungeon: the arrow goes to its entrance", "inside the dungeon: go in" } }
function ns.FloorWords(floor, which)
	local w = floor and FLOOR_WORDS[floor]
	w = w and w[which or 1]
	return w and ns.T(w) or nil
end

-- who a step's place is, as the arrow and the Next box say it: "Captured Scarlet Zealot (downstairs)", "Deathguard
-- Bartholomew (walks a path)". plain: in words alone, for where there's no icon (chat, the hover, your group): an
-- objective with no known spot says so, "(no exact spot: search near here)"; the Next box's card has its icon for that
-- (ns.WhereSure, 2026-12-07)
function ns.WhoWords(w, who, plain)
	who = who or (w and w.who ~= "" and w.who) or nil
	if not (who and w) then return who end
	if w.floor == "i" and w.dungeon then who = who .. " " .. ns.TF("(inside {1})", w.dungeon)
	elseif w.floor and FLOOR_WORDS[w.floor] then who = who .. " (" .. ns.FloorWords(w.floor, 1) .. ")" end
	if w.walks then who = who .. " " .. ns.T(w.route and w.route.loops and "(walks a loop)" or "(walks a path)") end
	-- (an objective the data has no place for: its giver or hand-in, said so; Guide's GuideWhere, 2026-12-06)
	if w.unknown and plain then who = who .. " " .. ns.T("(no exact spot: search near here)") end
	return who
end

-- NPCs and objects decoded once a redraw (ns.QBatch: 2026-12-05, the owner's profiler while questing in a camp: the Next
-- box, the buttons and the arrow each asked for your log's mobs again when the guide redrew, each a new table, its row
-- split and its path parsed). Read-only, as the spawns already were (they're shared). (All of them kept for the session
-- were ~170 KB at 60.)
-- And kept between redraws too, the last RECS_MAX of them (2026-12-05, the owner's profiler running round the Barrens:
-- the target button asked for its mobs every second, the minimap's route for its steps' NPCs, each decoded again): a
-- kept one is given while its row and where you found it (Learn.lua) are as they were, so it's never out of date
local batch, batchDepth = nil, 0
local RECS_MAX = 200
-- (kept as the record itself, kind -> id -> rec, with what it was made from once per kind: the data's table, packed or
-- not, and the saved data, recsFrom; where you found it (Learn.lua's, when there is one) and a plain table's row a
-- table of their own. A table per kept one saying so was ~60 KB after login; 2026-12-07 memory pass)
local recs, recsN = { n = {}, o = {} }, 0
local recsFrom = { n = {}, o = {} }   -- kind -> { t, db, packed }
local recsLearned, recsRaw = { n = {}, o = {} }, { n = {}, o = {} }
function ns.QBatch(fn, ...)
	batchDepth = batchDepth + 1
	if batchDepth == 1 then batch = { n = {}, o = {} } end
	local out = { pcall(fn, ...) }
	batchDepth = batchDepth - 1
	if batchDepth == 0 then batch = nil end
	if not out[1] then error(out[2], 0) end
	return unpack(out, 2, table.maxn(out))
end
local function learnedRaw(kind, id)
	local l = ns.db and ns.db.learn
	local t = l and (kind == "n" and l.npc or l.obj)
	return t and t[id] or false
end
local function keptRec(kind, id, t)
	local b = batch and batch[kind][id]
	if b then return b end
	local c = recs[kind][id]
	local from = c and recsFrom[kind]
	if c and from.t == t and from.db == ns.db and (recsLearned[kind][id] or false) == learnedRaw(kind, id)
		and (from.packed or recsRaw[kind][id] == t[id]) then
		if batch then batch[kind][id] = c end
		return c
	end
	return nil
end
local function keepRec(kind, id, t, raw, rec)
	if batch then batch[kind][id] = rec end
	if type(raw) == "string" then   -- (a table row, an older file's or a test's, may be changed in place: not kept)
		recsN = recsN + 1
		if recsN > RECS_MAX then
			recs, recsN = { n = {}, o = {} }, 1
			recsFrom, recsLearned, recsRaw = { n = {}, o = {} }, { n = {}, o = {} }, { n = {}, o = {} }
		end
		local from = recsFrom[kind]
		if from.t ~= t or from.db ~= ns.db then   -- (other data: the ones kept from the last can't be given again)
			from = { t = t, db = ns.db, packed = isPacked(t) }
			recsFrom[kind], recs[kind], recsLearned[kind], recsRaw[kind] = from, {}, {}, {}
		end
		recs[kind][id] = rec
		recsLearned[kind][id] = learnedRaw(kind, id) or nil
		recsRaw[kind][id] = (not from.packed) and raw or nil
	end
	return rec
end
function ns.QNpc(id)
	local t = db().npcs
	local c = keptRec("n", id, t)
	if c then return c end
	local raw = t[id]
	local n = fields(raw)
	if not n then return nil end
	-- (learned: its places are all where players found it, not the data's: the Next box's icon, ns.WhereSure, 2026-12-07)
	local sp, inside, last, learned = placed("n", id, n[6])
	-- (the fields most have in the table as it's made, the rest added when there: a table made with every field named
	-- has room for them all, set or not, twice the size; 2026-12-07 memory pass)
	local r = { id = id, kind = "n", name = n[1], min = tonumber(n[2]), max = tonumber(n[3]), zone = tonumber(n[4]), f = n[5],
		spawns = sp }
	-- (each set only when there is one: Lua 5.1 makes room for a key set to nil)
	if inside then r.inside = inside; if last then r.insideAt = last end end
	if inside == false and last then r.outsideAt = last end   -- (where you found it outdoors: Paths.lua's way in passes it over)
	if learned then r.learned = learned end
	local path = pathOf(n[7])
	if path then r.path = path end
	if n[8] then r.floor = n[8] end   -- ("d" downstairs, "u" upstairs, "i" inside its zone, a dungeon: Quests.lua's 8th field; Guide.lua's pt.floor)
	return keepRec("n", id, t, raw, r)
end
function ns.QObject(id)
	local t = db().objects
	local c = keptRec("o", id, t)
	if c then return c end
	local raw = t[id]
	local o = fields(raw)
	if not o then return nil end
	local sp, inside, last, learned = placed("o", id, o[3])
	local r = { id = id, kind = "o", name = o[1], zone = tonumber(o[2]), spawns = sp }   -- (as an NPC's)
	if inside then r.inside = inside; if last then r.insideAt = last end end
	if inside == false and last then r.outsideAt = last end
	if learned then r.learned = learned end
	if o[4] then r.floor = o[4] end
	return keepRec("o", id, t, raw, r)
end
local items, itemsT, itemsN, ITEMS_MAX = {}, nil, 0, 300   -- (kept for a packed table: its rows can't change)
function ns.QItem(id)
	local t = db().items
	local keep = isPacked(t)
	if keep then
		if t ~= itemsT then items, itemsT, itemsN = {}, t, 0 end
		local c = items[id]
		if c ~= nil then return c or nil end
	end
	local i = fields(t[id])
	-- (vendors: who sells one nothing drops, Quests.lua's 4th field)
	local rec = i and { id = id, name = i[1] or "", npcs = ids(i[2]), objects = ids(i[3]), vendors = ids(i[4]) } or nil
	if keep then
		itemsN = itemsN + 1
		if itemsN > ITEMS_MAX then items, itemsN = {}, 1 end
		items[id] = rec or false
	end
	return rec
end
-- a quest's mobs: its kill objectives' NPCs and the ones that drop its items, {[npc] = true} (empty: none), kept per
-- quest while the quest data's the same (2026-12-08: the guide's ordering kept it; the hold's fight level, the as-you-go
-- lines, pick pockets and the own-drop check made it again each time). Read only: the same table goes to every caller
local mobSets, mobSetsFor, mobSetsQ = {}, nil, nil
function ns.QuestMobSet(q)
	local d = ns.qdb
	local dq = d and d.quests
	if mobSetsFor ~= d or mobSetsQ ~= dq then mobSets, mobSetsFor, mobSetsQ = {}, d, dq end
	local m = mobSets[q]
	if m then return m end
	m = {}
	local Q = q and ns.Quest(q)
	for _, nid in ipairs(Q and Q.obj and Q.obj[1] or {}) do m[nid] = true end
	for _, iid in ipairs(Q and Q.obj and Q.obj[3] or {}) do
		local it = ns.QItem(iid)
		for _, nid in ipairs(it and it.npcs or {}) do m[nid] = true end
	end
	mobSets[q] = m
	return m
end
-- a gathering node's row in the quest data (Quests.lua's nodes, "M:175|zone:count:x,y;...": wowgold.questdb), read
-- once: { kind = "M"|"H", need = the skill, zones = { {area, count, x, y}, ... } } (kind and need nil where the row's odd),
-- nil for no such node. Kept by its row's text. Read only (2026-12-08: five places read the rows themselves; one
-- matched a zone's count as an area, so a node could be listed for a zone it isn't in)
-- (its zones read the first time they're asked for: most looks go by its kind and skill alone, and the profession
-- picks at login read every node's row, ~50 KB of zones a fresh character never looked at; 2026-12-14 memory pass)
local nodeRows = {}
local nodeZones = { __index = function(r, k)
	if k ~= "zones" then return nil end
	local zones = {}
	for z, n, x, y in (rawget(r, "raw"):match("^%a:%d+|(.*)$") or ""):gmatch("(%d+):(%d+):([%d.]+),([%d.]+)") do
		zones[#zones + 1] = { area = tonumber(z), count = tonumber(n), x = tonumber(x), y = tonumber(y) }
	end
	rawset(r, "zones", zones)
	return zones
end }
function ns.NodeRow(name)
	local raw = ns.qdb and ns.qdb.nodes and ns.qdb.nodes[name]
	if type(raw) ~= "string" then return nil end
	local r = nodeRows[name]
	if r and r.raw == raw then return r end
	local kind, need = raw:match("^(%a):(%d+)|")
	r = setmetatable({ raw = raw, kind = kind, need = tonumber(need) }, nodeZones)
	nodeRows[name] = r
	return r
end

-- your side's and your class's part of the quest data, the rest dropped at login (2026-12-14 memory pass, a fresh
-- install at 7,299 KB of its 7,300 KB budget): the guide's routes, reputations, dungeon and event runs and Gold's farms
-- are kept per side, the trainers' spells, costs and NPCs per class, and the other services list both sides' NPCs. Each
-- reader asks for yours only (ns.Side(), your class; ns.ServiceList passes the other side's over but for class
-- trainers), so ~190 KB were never read. Once the game says which you are; the next login or a /reload reads the files
-- again
local PART_EVERY = 0.1   -- seconds
local PART_BLOCKS = 8    -- of ~230: under half a millisecond at a time, done in ~3 seconds
function ns.KeepYourPart()
	local d, s = ns.qdb, ns.Side()
	if type(d) ~= "table" or not s then return end
	local other = s == "H" and "A" or "H"
	for _, k in ipairs({ "rep", "farms", "dsteps", "esteps", "dungeons", "drun" }) do
		if type(d[k]) == "table" then d[k][other] = nil end
	end
	if type(d.steps) == "table" then   -- ("A", "A.all", "A.solo", "A.money": each of a side's routes)
		for key in pairs(d.steps) do
			if key == other or (type(key) == "string" and key:sub(1, 2) == other .. ".") then d.steps[key] = nil end
		end
	end
	-- (the quests only the other side can take: who gives them, what comes before and after and what they pay isn't read.
	-- Their name, levels, class and side stay, so whatever passes them over still does, and what they want and who takes
	-- them, for one the data has on the wrong side and you hold. 2026-12-24)
	local mt = type(d.quests) == "table" and getmetatable(d.quests)
	if mt and type(mt.packed) == "table" then
		-- (fields 1-4, 6, 7, 12, 15 and the side, 18; a block at a time in the seconds after the login, PART_EVERY apart: all
		-- of it was 11 ms of the login's own frame, tools/speedcheck.py)
		local F = "[^\t\n]*"
		local T = F .. "\t"
		local row = "\n(" .. T .. T .. T .. F .. ")\t" .. T .. "(" .. T .. F .. ")\t" .. T:rep(4) .. "(" .. F .. ")\t" .. T:rep(2)
			.. "(" .. F .. ")\t" .. T:rep(2) .. other .. "%f[\t\n%z][^\n]*"
		local kept = "\n%1\t\t%2" .. ("\t"):rep(5) .. "%3\t\t\t%4\t\t\t" .. other
		local packed, i = mt.packed, 0
		local function part()
			for _ = 1, PART_BLOCKS do
				i = i + 1
				if not packed[i] then return end
				packed[i] = ("\n" .. packed[i]):gsub(row, kept):sub(2)
			end
			C_Timer.After(PART_EVERY, part)
		end
		if C_Timer and C_Timer.After then C_Timer.After(PART_EVERY, part) end
	end
	local file = UnitClass and select(2, UnitClass("player"))
	if type(file) ~= "string" or file == "" then file = nil end
	if file then
		for _, k in ipairs({ "trainSpells", "train" }) do
			local t = d[k]
			if type(t) == "table" and t[file] ~= nil then
				for c in pairs(t) do if c ~= file then t[c] = nil end end
			end
		end
	end
	-- (the services: the other side's NPCs out of each kind's string, as ns.ServiceList leaves them out; another class's
	-- trainers ("ClassMage") out too, yours ("ClassWarrior", Services.lua's className) and the pet trainers
	-- ("ClassHunter pets", /gf near pets) as they are)
	if type(d.svc) == "table" then
		local mine = file and ("Class" .. file:sub(1, 1) .. file:sub(2):lower())
		for kind, raw in pairs(d.svc) do
			if type(kind) == "string" and type(raw) == "string" then
				if kind:find("^Class%a+$") then
					if mine and kind ~= mine and d.svc[mine] ~= nil then d.svc[kind] = nil end
				elseif not kind:find("^Class") then
					local keep = {}
					for entry in raw:gmatch("[^#]+") do
						local f = entry:match("^%d+@([^@]*)@")
						if not (f and f ~= "" and not f:find(s, 1, true)) then keep[#keep + 1] = entry end
					end
					d.svc[kind] = table.concat(keep, "#")
				end
			end
		end
	end
end
-- ---- other languages (2026-11-30, the owner: "make Goldfang work on non-English clients": German, French, Spanish,
-- Russian). Quests.lua's names are English; the game's quest log, units, zones and professions are in the client's
-- language. So Goldfang goes by ids and by position where the game gives them, and by name only on an English client.
local englishKept, englishKey   -- (asked once a pin, an NPC, a step: kept a moment, ns.KeptKey)
function ns.EnglishClient()
	local key = ns.KeptKey and ns.KeptKey()
	if key and key == englishKey then return englishKept end
	local l = GetLocale and GetLocale()
	englishKept, englishKey = l == nil or l == "enUS" or l == "enGB", key
	return englishKept
end

-- which of the quest's mobs, objects or items each objective in your log is for: { [i] = { kind = "n"|"o"|"i", id,
-- key = kind .. id, name, drop } } (an objective it can't tell is left out). Two ways, and they must agree:
--   by name   the data's (English) name in the objective's text: an English client's way (a German log never has it)
--   by place  the log lists a quest's kills ("monster"), objects ("object") and items ("item") in the data's order of
--             each (the quest's own order, as the data keeps it): the k-th objective of a type is the k-th of that kind,
--             only when the log has as many of that type as the data has of the kind and each one's count (2/6's 6)
--             is the data's. A log without types (an older client) goes by place only for a quest of one kind, and
--             only on a client not in English.
-- An English client names first and places the rest; any other names only what placing left (a proper name, Barak
-- Kodobane, reads the same in every language). Either way an objective neither can tell has no target, and the guide
-- then takes all of the quest's candidates (GuideWhere's loose), never a wrong one.
local KIND_OF_TYPE, KIND_KEY = { monster = 1, object = 2, item = 3 }, { "n", "o", "i" }
local TARGET_CACHE_MAX = 300
local targetCache, targetCount = {}, 0
local function needOf(o)
	if type(o.need) == "number" then return o.need end
	local _, need = tostring(o.text or ""):match("(%d+)%s*/%s*(%d+)")
	return tonumber(need)
end
function ns.ObjectiveTargets(Q, objs)
	if not (Q and Q.obj and type(objs) == "table" and #objs > 0) then return {} end
	local parts = { tostring(Q.id) }
	for _, o in ipairs(objs) do parts[#parts + 1] = tostring(o.type or "") .. "\1" .. tostring(o.text or "") end
	-- (on a client not in English, by the names learned in its language too: worked out again once one's learned)
	local english = ns.EnglishClient()
	if not english and ns.LocalNamesVersion then parts[#parts + 1] = tostring(ns.LocalNamesVersion()) end
	local ck = table.concat(parts, "\2")
	if targetCache[ck] then return targetCache[ck] end
	local lists = { {}, {}, {} }
	for k = 1, 3 do
		for _, id in ipairs(Q.obj[k] or {}) do
			local x = (k == 1 and ns.QNpc(id)) or (k == 2 and ns.QObject(id)) or (k == 3 and ns.QItem(id)) or nil
			-- (lname: its name in the client's language once the game has said it, ns.LocalKnown: a German log's
			-- "Präriewolf getötet: 1/4" names the Prairie Wolf by it; 2026-12-13)
			lists[k][#lists[k] + 1] = { kind = KIND_KEY[k], id = id, key = KIND_KEY[k] .. id, name = x and x.name or "",
				lname = (not english and k ~= 2 and ns.LocalKnown) and ns.LocalKnown(KIND_KEY[k], id) or nil,
				drop = k == 3 and x and x.npcs and #x.npcs > 0 or nil }
		end
	end
	local out, taken = {}, {}
	local function names()
		for i, o in ipairs(objs) do
			if not out[i] then
				local text = tostring(o.text or "")
				local what = text:match("^%s*(.-)%s*:%s*%d+%s*/%s*%d+%s*$") or text:match("^%s*%d+%s*/%s*%d+%s+(.-)%s*$") or text
				local best, bl
				for k = 1, 3 do
					for _, t in ipairs(lists[k]) do
						if not taken[t.key] then
							-- (the name as it is first, then the longest name inside the text: "Vile Familiar Head" is the
							-- item, not the Vile Familiar. The data's English name, then the one in the client's language)
							local nm = t.name
							for _ = 1, t.lname and 2 or 1 do
								if nm ~= "" then
									local l = (nm == what and 1e6) or (text:find(nm, 1, true) and #nm) or nil
									if l and (not bl or l > bl) then best, bl = t, l end
								end
								nm = t.lname
							end
						end
					end
				end
				if best then out[i], taken[best.key] = best, true end
			end
		end
	end
	local function places()
		local typed, anyType = { {}, {}, {} }, false
		for i, o in ipairs(objs) do
			if o.type ~= nil then anyType = true end
			local k = KIND_OF_TYPE[o.type]
			if k then typed[k][#typed[k] + 1] = i end
		end
		if not anyType then
			-- (no types: a client not in English only, where names can't do it; on English the names are surer)
			if ns.EnglishClient() then return end
			local only
			for k = 1, 3 do
				if #lists[k] > 0 then
					if only then return end
					only = k
				end
			end
			if not only then return end
			for i = 1, #objs do typed[only][i] = i end
		end
		for k = 1, 3 do
			local idx, list = typed[k], lists[k]
			if #idx > 0 and #idx == #list then
				local ok = true
				for j, i in ipairs(idx) do
					local t, had = list[j], out[i]
					local want, need = Q.counts and Q.counts[t.id], needOf(objs[i])
					if (had and had ~= t) or (not had and taken[t.key]) or (want and need and want ~= need) then ok = false; break end
				end
				if ok then
					for j, i in ipairs(idx) do if not out[i] then out[i], taken[list[j].key] = list[j], true end end
				end
			end
		end
	end
	if english then names(); places() else places(); names() end
	targetCount = targetCount + 1
	if targetCount > TARGET_CACHE_MAX then targetCache, targetCount = {}, 1 end
	targetCache[ck] = out
	return out
end

-- the same by the objective's text: { [text] = target } for a quest log entry (the guide passes texts around)
function ns.ObjectiveTargetMap(Q, entry)
	local out = {}
	local objs = entry and entry.objectives
	for i, t in pairs(ns.ObjectiveTargets(Q, objs)) do
		local text = objs[i] and objs[i].text
		if text then out[text] = t end
	end
	return out
end

-- the mob's name in "Plainstrider slain: 2/6" in the client's language, from the game's own words for it
-- (QUEST_MONSTERS_KILLED, "%s slain: %d/%d"; a German client's "%s getötet: %d/%d"), or nil
local killedPattern
local function formatPattern(f)
	local out, pos = {}, 1
	while true do
		local s, e, tok = f:find("%%(%d*%$?[sd])", pos)
		if not s then break end
		out[#out + 1] = (f:sub(pos, s - 1):gsub("%p", "%%%0"))
		out[#out + 1] = tok:sub(-1) == "s" and "(.-)" or "%d+"
		pos = e + 1
	end
	out[#out + 1] = (f:sub(pos):gsub("%p", "%%%0"))
	return "^%s*" .. table.concat(out) .. "%s*$"
end
local killedSuffix = nil
function ns.KilledName(text)
	if killedPattern == nil then
		local f = QUEST_MONSTERS_KILLED
		killedPattern = (type(f) == "string" and f:find("%%%d*%$?s")) and formatPattern(f) or false
	end
	if not killedPattern or type(text) ~= "string" then return nil end
	local name = text:match(killedPattern)
	if name and name ~= "" then return name end
	-- (Forever writes objectives count-first, "0/8 Ebenenschreiter getötet": the count off the front and the format's
	-- own word after the name off the end; 2026-11-30 review)
	if killedSuffix == nil then
		local s = QUEST_MONSTERS_KILLED:match("%%%d*%$?s(.-):")
		killedSuffix = s and s:gsub("^%s+", ""):gsub("%s+$", "") or false
	end
	local rest = text:match("^%s*%d+%s*/%s*%d+%s+(.-)%s*$")
	if not rest or rest == "" then return nil end
	if killedSuffix and killedSuffix ~= "" and #rest > #killedSuffix and rest:sub(-#killedSuffix) == killedSuffix then
		rest = rest:sub(1, -#killedSuffix - 1):gsub("%s+$", "")
		return rest ~= "" and rest or nil
	end
	return nil
end

-- the name to target an NPC by (the target button's /targetexact, which goes by the name the game shows): the data's on
-- an English client; on another, the name the game showed you for that NPC id (Activity.lua notes it as you target or
-- mouse over units, or talk to them), else nil: no button rather than one that finds nothing
function ns.NpcTargetName(id)
	if not id then return nil end
	if ns.EnglishClient() then   -- (its row's name: the NPC isn't decoded for it, 2026-12-05)
		local c = recs.n[id]
		local t = db().npcs
		local from = recsFrom.n
		local n = (c and from.t == t and from.packed) and c.name or rowName(t[id])
		return n and n ~= "" and n or nil
	end
	return (ns.npcNames and ns.npcNames[id]) or (ns.db and ns.db.npcNames and ns.db.npcNames[id]) or nil
end

-- who drops an item: {npc, rate, source, npc, rate, source, ...} (Quests.lua D: one "npc,rate,src,..." string)
function ns.QDrops(itemID)
	local d = ns.qdb and ns.qdb.drops and ns.qdb.drops[itemID]
	if type(d) ~= "string" then return d end
	local out = {}
	for v in d:gmatch("[^,]+") do out[#out + 1] = tonumber(v) end
	return out
end
function ns.ZoneName(z) return z and db().zones[z] or nil end

-- quests handed in this last moment (QUEST_TURNED_IN, below): the game marks one completed a moment after, and a
-- follow-up offered at once read its quest before as not done, so the guide's auto-accept turned it down (2026-12-05,
-- the review). JUST_FOR seconds: a repeatable one isn't flagged at all, and is takeable again after
local justIn, JUST_FOR = {}, 5
local function nowS() return GetTime and GetTime() or 0 end
-- (the game's answers kept a moment, ns.KeptKey: a guide pass asks ~4,800 times, 2026-12-05)
-- (the answers packed, DONE_PER quests to a number, 2 bits each: 1 not done, 2 done. A table by quest was 80 KB after
-- login; 2026-12-21, the owner: "find ways to optimize it again")
local DONE_PER, DONE_P = 26, {}
for i = 0, DONE_PER - 1 do DONE_P[i] = 4 ^ i end
local doneKept, doneKey, doneFn, inLogKept, inLogKey, inLogFn = {}, nil, nil, {}, nil, nil
function ns.QuestDone(id)
	local f = C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted
	local slot = type(id) == "number" and id >= 0 and id % 1 == 0 and id % DONE_PER or nil
	if slot and doneKey and doneKey == ns.keptKey and f == doneFn then   -- (asked thousands of times a pass: the kept answer first)
		local b = doneKept[(id - slot) / DONE_PER]
		local c = b and floor(b / DONE_P[slot]) % 4 or 0
		if c == 2 then return true end
		if c == 1 then
			local t = justIn[id]
			return t ~= nil and nowS() - t < JUST_FOR
		end
	end
	if f then
		local key = slot and ns.KeptKey and ns.KeptKey()
		local v
		if key then
			if key ~= doneKey or f ~= doneFn then doneKept, doneKey, doneFn = {}, key, f end
			local blk = (id - slot) / DONE_PER
			local b = doneKept[blk] or 0
			local c = floor(b / DONE_P[slot]) % 4
			if c == 0 then
				v = f(id) and true or false
				doneKept[blk] = b + (v and 2 or 1) * DONE_P[slot]
			else
				v = c == 2
			end
		else
			v = f(id)
		end
		if v then return true end
	end
	local t = justIn[id]
	return t ~= nil and nowS() - t < JUST_FOR
end
function ns.QuestJustTurnedIn(id) justIn[id] = nowS() end
function ns.QuestInLog(id)
	local f = C_QuestLog and C_QuestLog.GetLogIndexForQuestID
	if not f then return false end
	if inLogKey and inLogKey == ns.keptKey and f == inLogFn then
		local v = inLogKept[id]
		if v ~= nil then return v end
	end
	local key = ns.KeptKey and ns.KeptKey()
	if not key then return f(id) ~= nil end
	if key ~= inLogKey or f ~= inLogFn then inLogKept, inLogKey, inLogFn = {}, key, f end
	local v = inLogKept[id]
	if v == nil then v = f(id) ~= nil; inLogKept[id] = v end
	return v
end

-- where something is: "Zone 51.5, 30.9" (the zone with most spawn points; preferring `zone` if it's there), or the zone
function ns.QWhere(x, zone)
	if not x then return nil end
	local best, n = nil, 0
	for z, pts in pairs(x.spawns or {}) do
		if z == zone then best, n = z, math.huge end
		if #pts > n then best, n = z, #pts end
	end
	if best then
		local pts = x.spawns[best]
		-- (the zone as the game names it, ns.ZoneShown: these are words to show)
		return string.format("%s %.1f, %.1f", ns.ZoneShown(best) or "?", pts[1], pts[2]), best, pts[1], pts[2]
	end
	return ns.ZoneShown(x.zone)
end

local myRace, myClass
local function me()
	if not myRace then
		-- (not "UnitRace and UnitRace(...)": an and-expression keeps only the first return value)
		local race, class
		if UnitRace then
			local _, file, id = UnitRace("player")
			race = id
			-- Skyborne (Forever's new race, both sides): the quest data's bit is 2^32 for the Alliance's, 2^33 for the
			-- Horde's, whatever id the client gives the race (2026-11-17)
			if file == "Skyborne" then
				race = ns.Side() == "A" and 33 or 34
			end
		end
		if UnitClass then class = select(3, UnitClass("player")) end
		myRace, myClass = race, class
	end
	return myRace, myClass
end
ns.MeReset = function() myRace, myClass = nil, nil end   -- (tests: another race or class)

-- the professions quests ask for, by skill line (the quest data's requiredSkill), as the skills list names them
local SKILL_LINES = { [129] = "First Aid", [164] = "Blacksmithing", [165] = "Leatherworking", [171] = "Alchemy", [182] = "Herbalism",
	[185] = "Cooking", [186] = "Mining", [197] = "Tailoring", [202] = "Engineering", [333] = "Enchanting", [356] = "Fishing",
	[393] = "Skinning" }
ns.SkillLineNames = SKILL_LINES   -- (Professions.lua: a profession by its skill line on any client language, 2026-11-30)
-- do you have the profession a quest needs, at its rank? (2026-11-22: quests for a profession were offered to everyone;
-- true when the game won't say or it's a skill Goldfang doesn't read)
local function hasSkill(line, rank)
	local name = SKILL_LINES[line]
	if not (name and ns.MyProfessions and ns.CanReadProfessions and ns.CanReadProfessions()) then return true end
	for _, p in ipairs(ns.MyProfessions()) do
		if p.name == name then return (p.rank or 0) >= (rank or 0) end
	end
	return false
end

-- could you pick it up now: your class, race and profession, prerequisites done, not done, not in your log, your level
function ns.QuestEligible(q, level)
	if not q then return false end
	-- (what the quest's own row says first, then what the game's asked: 2026-12-05, a scan at 60 asked the game about
	-- every other side's quest)
	if q.req and level and q.req > level then return false end
	local race, class = me()
	if q.cls and q.cls > 0 and class and not has(q.cls, class) then return false end
	-- the other faction's quests (an account with both has both in Quests.lua): race mask, bit = race id
	if q.races and q.races > 0 and race and not has(q.races, race) then return false end
	if ns.NotYourStart and ns.NotYourStart(q) then return false end   -- (below: it loads after)
	if ns.QuestDone(q.id) or ns.QuestInLog(q.id) then return false end
	if q.skill and not hasSkill(q.skill, q.skillRank) then return false end
	for _, p in ipairs(q.pre or {}) do if not ns.QuestDone(p) then return false end end
	-- one of the quests it rules out is done or in your log (another trainer's Call of Fire; the other race's chain)
	for _, x in ipairs(q.excl or {}) do if ns.QuestDone(x) or ns.QuestInLog(x) then return false end end
	if q.pre1 then
		local any = false
		for _, p in ipairs(q.pre1) do if ns.QuestDone(p) then any = true end end
		if not any then return false end
	end
	return true
end

-- the highest quest level that's grey (no XP) at your level: the game's own steps, wider as you level (7 under you at
-- 20, 11 at 50; 2026-11-17: the guide's flat 6 dropped quests that were still green)
function ns.GreyLevel(level)
	if level <= 5 then return 0 end
	if level <= 39 then return level - 5 - math.floor(level / 10) end
	if level <= 59 then return level - 1 - math.floor(level / 5) end
	return level - 9
end

-- ...a quest's, as the game itself draws it: its quest log colours a quest gray once it's more than the game's green
-- range under you (UnitQuestTrivialLevelRange), so the highest gray level is your level less
-- that range less one. At another level, GreyLevel moved by the same. GreyLevel alone without the game's number.
-- (2026-12-12 in game, the owner at 28 on Elixir of Suffering, level 22 by the data: "the quest was grey for me";
-- GreyLevel had 21 the highest gray, so the guide took it for a green one and kept its gray mobs' kills)
local greyFor, greyOff = nil, 0
function ns.QuestGreyLevel(level)
	local me = UnitLevel and UnitLevel("player")
	if type(me) ~= "number" then return ns.GreyLevel(level) end
	if greyFor ~= me then
		greyFor, greyOff = me, 0
		local r
		-- (the older GetQuestGreenRange is deprecated: 2026-12-13, the r/wowaddons code audit)
		if UnitQuestTrivialLevelRange then
			local ok, v = pcall(UnitQuestTrivialLevelRange, "player")
			if ok and type(v) == "number" and not (ns.Secret and ns.Secret(v)) then r = v end
		end
		if r then greyOff = (me - r - 1) - ns.GreyLevel(me) end
	end
	return ns.GreyLevel(level) + greyOff
end

-- is your race one of these (race bits, 2^(race id - 1))? (the guide's starting zones; true if the game won't say)
function ns.RaceIn(mask)
	local race = me()
	return not race or not mask or has(mask, race)
end

-- is your class one of these (class bits, 2^(class id - 1))? (the guide's class quests; true if the game won't say)
function ns.ClassIn(mask)
	local _, class = me()
	return not class or not mask or has(mask, class)
end

-- who gives a quest: its first NPC, else its first object (a chest, a book, a present under a tree)
local function giverOf(q)
	local s = q.start
	return s and ((s[1] and s[1][1] and ns.QNpc(s[1][1])) or (s[2] and s[2][1] and ns.QObject(s[2][1]))) or nil
end

-- the zone a quest is in: its own, else where its giver stands (2026-11-22: objects too; quests begun at one, as the
-- Winter Veil presents are, showed "?")
local VALLEY = { [9] = 12, [132] = 1, [154] = 85, [188] = 141, [220] = 215, [363] = 14 }
local function questZone(q)
	local own = q.zone and q.zone > 0 and ns.ZoneName(q.zone) and q.zone or nil
	-- (a starting valley: the zone round it, which is where the game says you are. A new orc's list was two quests of
	-- level 5 and 6, the ones beside it under "Other zones". 2026-12-23, the advice review)
	if own then return VALLEY[own] or own end
	local n = giverOf(q)
	if n then
		local _, z = ns.QWhere(n)
		return z or n.zone
	end
end

-- somewhere to pick it up: an NPC or object gives it, or it's begun by an item that's in your bags (2026-11-22: 381
-- quests begun by an item were offered to everyone, and ~170 that nothing in the data starts showed as "?"; the
-- item counts as there when the game won't say)
local function startOK(q)
	local s = q.start
	if not s then return false end
	if (s[1] and s[1][1]) or (s[2] and s[2][1]) then return true end
	if not (s[3] and s[3][1]) then return false end
	local count = C_Item and C_Item.GetItemCount
	if not count then return true end
	for _, item in ipairs(s[3]) do
		if (count(item) or 0) > 0 then return true end
	end
	return false
end

-- a low quest from another race's starting zone (the guide's starting zones, Quests.lua's starts): your faction may take
-- it, but it's not one to send you across the world for, so "Other zones" leaves it out (2026-11-22: an Orc at level 1
-- was shown Deathknell's and Camp Narache's quests); shown when you're there
local function otherRacesStart(q)
	local starts = db().starts
	if not starts or (q.lvl or 99) > (db().startMax or 14) then return false end
	-- where its giver stands (as the guide reads it), else the giver's zone or the quest's (no spawn points in the data)
	local g = giverOf(q)
	local mask
	for z in pairs(g and g.spawns or {}) do
		if starts[z] then mask = starts[z]; break end
	end
	if not (g and next(g.spawns or {})) then mask = (g and g.zone and starts[g.zone]) or (q.zone and starts[q.zone]) end
	return mask ~= nil and not ns.RaceIn(mask)
end
ns.OtherRacesStart = otherRacesStart   -- (the class quests' list too: Guide.lua's ns.GuideClassQuests)
-- ...and one that isn't yours for it: no races of its own, or a class quest (the data has a class chain's later quests
-- for the whole side, its first for the race whose starting zone it's in: Agamand Heirlooms in Brill, the Undead
-- warrior's, was on an Orc warrior's list). Where the quest names your race and isn't a class quest, it's yours to take
-- if you're there. The one rule for "whose quest is it" the class list, the route and QuestEligible read (2026-12-16, the
-- guide review: Zephras Isle's quests, Skyborne only in the game, had no race and were a Tauren's to take)
-- (a class quest's races said only when they're the whole side's: one for the Tauren alone, given in Durotar, is the
-- Tauren's. Call of Fire, 2026-12-16)
local SIDE_RACES = { H = { 2, 5, 6, 8 }, A = { 1, 3, 4, 7 } }
local function wholeSide(mask)
	for _, r in ipairs(SIDE_RACES[ns.Side and ns.Side() or "H"] or {}) do
		if not has(mask, r) then return false end
	end
	return true
end
-- the quests before one in its chain, as the guide's route has them (Goldfang_Guide's GS.before, read from the route's
-- accepts as it's parsed: the quests' rows read again for this were +30 ms at login, 2026-12-16's speed check), or nil
local function classBefore(q)
	local GS = ns.GuideShared
	local b = GS and GS.before and GS.before[q]
	return type(b) == "number" and { b } or b
end
local function notYours(q, depth)
	if not q then return false end
	local raceless = not (q.races and q.races > 0)
	if not raceless and not (q.cls and q.cls > 0 and wholeSide(q.races)) then return false end
	if otherRacesStart(q) then return true end
	-- (a class quest for the whole side whose chain begins with another race's: Ironband's Compound, given in Ironforge,
	-- after Tormus Deepforge, the Dwarf's and Gnome's; a Night Elf warrior's play-through did it. Yours if any quest
	-- before it is: chains your race's first quest leads into too)
	if not (q.cls and q.cls > 0) or (depth or 0) > 8 then return false end
	local before = classBefore(q.id)
	if not before then return false end
	for _, p in ipairs(before) do
		local P = ns.Quest(p)
		if P and not (P.races and P.races > 0 and not ns.RaceIn(P.races)) and not notYours(P, (depth or 0) + 1) then return false end
	end
	return true
end
function ns.NotYourStart(q) return notYours(q, 0) end

-- quests you could pick up: {here = in this zone, other = elsewhere around your level}, by level. The ones here are
-- cached (it looks at every quest; the map pins ask often): until a quest is accepted, turned in or abandoned, or you
-- change zone or level (2026-11-15 perf pass). The ones elsewhere only with withOther (the Quests tab), not kept
-- (2026-11-21 memory pass: they were ~300 KB held for one view). 2026-11-23 profile: with the Quests tab open, every
-- money or bag change scanned all quests again (most of the Next box's refresh time), so those are kept too while the
-- tab is in use: dropped with the others, and once nothing has asked for them for OTHER_KEEP seconds
local OTHER_KEEP = 60
local availCache, otherCache
function ns.InvalidateQuests() availCache, otherCache = nil, nil end
-- the ones here kept already (no look at all to make: the map pins)
function ns.AvailableKept(level, zoneName)
	return availCache ~= nil and availCache.key == tostring(level) .. "|" .. tostring(zoneName)
end
function ns.AvailableQuests(level, zoneName, withOther)
	local key = tostring(level) .. "|" .. tostring(zoneName)
	local now = GetTime and GetTime() or 0
	local fresh = availCache and availCache.key == key
	if withOther then
		if fresh and otherCache and otherCache.key == key and availCache.here == otherCache.here then
			otherCache.at = now
			return availCache.here, otherCache.other
		end
	else
		if otherCache and now - otherCache.at > OTHER_KEEP then otherCache = nil end
		if fresh then return availCache.here, {} end
	end
	local here, other = ns.ScanAvailableQuests(level, zoneName, not withOther)
	availCache = { key = key, here = here }
	otherCache = withOther and { key = key, here = here, other = other, at = now } or nil
	return here, other
end

-- the quests around a level (its 6 under to 5 over), in the data's order: kept for a packed table, whose rows can't
-- change, till your level does (2026-12-05: each quest taken, handed in or a new zone read every quest's row again,
-- the dry run's worst frames running around at 60)
local nearIds, nearT, nearLevel
-- (and the zone each is in, as it's asked: the map pins ask for this zone's only, and every quest around your level was
-- decoded and checked for you before its zone was looked at, ~10 ms at 60 after each quest taken or handed in;
-- 2026-12-07, Details > Speed's "Map pins" and the speed check)
local nearZone = {}
local nearAll = false   -- (every one's zone looked up: the next look at a zone's quests reads only that zone's)
local function questsNear(level)
	local t = db().quests
	if not isPacked(t) then return nil end
	if t ~= nearT or level ~= nearLevel then
		nearIds, nearT, nearLevel, nearZone, nearAll = {}, t, level, {}, false
		for id, raw in ns.Rows(t) do
			local lvl = questLevel(raw)
			if lvl and lvl >= level - 6 and lvl <= level + 5 then nearIds[#nearIds + 1] = id end
		end
	end
	return nearIds
end
-- those quests and their zones worked out a share of a frame at a time (ms; none: just whether they are), true once
-- they are: the map pins ask it each frame before a rebuild. The first look after a login or a new level read every quest's row in one frame, "Map
-- pins" 202-300 ms on three of the owner's logins (Details > Speed); 2026-12-26
local nearJob
function ns.QuestsNearReady(level, ms)
	local t = db().quests
	if not isPacked(t) or not debugprofilestop then return true end
	if t == nearT and level == nearLevel and nearAll then nearJob = nil; return true end
	if not ms then return false end
	if not (nearJob and nearJob.t == t and nearJob.level == level) then
		local job = { t = t, level = level, ends = 0 }
		job.co = coroutine.create(function()
			local ids, zones, n = {}, {}, 0
			local function rest()   -- (the clock read every few rows)
				n = n + 1
				if n % 20 == 0 and debugprofilestop() >= job.ends then coroutine.yield() end
			end
			for id, raw in ns.Rows(t) do
				local lvl = questLevel(raw)
				if lvl and lvl >= level - 6 and lvl <= level + 5 then ids[#ids + 1] = id end
				rest()
			end
			for _, id in ipairs(ids) do
				local q = ns.Quest(id)
				zones[id] = q and questZone(q) or false
				rest()
			end
			nearIds, nearT, nearLevel, nearZone, nearAll = ids, t, level, zones, true
		end)
		nearJob = job
	end
	nearJob.ends = debugprofilestop() + ms
	local ok = coroutine.resume(nearJob.co)
	if ok and coroutine.status(nearJob.co) ~= "dead" then return false end
	nearJob = nil   -- (done, or it failed: the look itself does it then)
	return true
end
function ns.ScanAvailableQuests(level, zoneName, hereOnly)
	local here, other = {}, {}
	local near = questsNear(level)   -- (the kept ones, else every row)
	local iter, state, init
	if near then iter, state, init = ipairs(near) else iter, state, init = ns.Rows(db().quests) end
	for a, b in iter, state, init do
		local id, raw = a, b
		if near then id, raw = b, nil end
		-- 2026-11-22: a quest without a level isn't "around your level" (read as 0, it showed as "[?] Rekindle | ?" to
		-- levels 1-6 only: the dry run's level 1 character)
		local lvl = near and level or questLevel(raw)
		-- (this zone's only: one elsewhere passed over before it's checked, its zone kept, nearZone above)
		if near and hereOnly then
			local z = nearZone[id]
			if z == nil then
				local q0 = ns.Quest(id)
				z = q0 and questZone(q0) or false
				nearZone[id] = z
			end
			if not (z and ns.ZoneName(z) == zoneName) then lvl = nil end
		end
		local q = lvl and lvl >= level - 6 and lvl <= level + 5 and ns.Quest(id)
		-- (2026-11-22: a world event's quests are its own guide's, Details > Events; they only open while it's on, and a
		-- few showed at every level: the Winter Veil presents)
		if q and not q.ev and ns.QuestEligible(q, level) and startOK(q) then
			local z = questZone(q)
			q.where = z
			if z and ns.ZoneName(z) == zoneName then here[#here + 1] = q
			elseif not hereOnly and not otherRacesStart(q) then other[#other + 1] = q end
		end
	end
	local by = function(a, b)
		if (a.lvl or 0) ~= (b.lvl or 0) then return (a.lvl or 0) < (b.lvl or 0) end
		if (a.money or 0) ~= (b.money or 0) then return (a.money or 0) > (b.money or 0) end
		return (a.id or 0) < (b.id or 0)   -- ties in one order, not the data's (2026-11-22)
	end
	table.sort(here, by)
	table.sort(other, by)
	if near and hereOnly then nearAll = true end
	return here, other
end

-- names containing `text` (case-insensitive): {quests, npcs, items}, at most `limit` each
function ns.QuestSearch(text, limit)
	limit = limit or 15
	local t = (text or ""):lower()
	local out = { quests = {}, npcs = {}, items = {} }
	if t == "" then return out end
	local num = tonumber(t)
	for kind, key in pairs({ quests = "quests", npcs = "npcs", items = "items" }) do
		for id, row in ns.Rows(db()[key]) do
			if #out[kind] >= limit then break end
			local nm = rowName(row)
			if (num and id == num) or (type(nm) == "string" and nm:lower():find(t, 1, true)) then out[kind][#out[kind] + 1] = id end
		end
		table.sort(out[kind])
	end
	return out
end

-- your questing gold per XP (the route's: Today's rate / your questing XP an hour), what a quest is measured against
function ns.QuestGoldRate(me)
	local p = ns.data and ns.data.plan
	local qr = p and p.questRoute and p.questRoute[me or ns.PlayerName()]
	local a = p and p.advice and p.advice[me or ns.PlayerName()]
	local gph
	for _, r in ipairs(a and a.goal and a.goal.rates or {}) do
		if (r.label or ""):find("^Quest") then gph = r.gph end
	end
	return (gph and qr and qr.xph and qr.xph > 0) and gph / qr.xph or nil
end

-- copper per XP a quest pays all in (quest gold, rewards at what they sell for, the loot of its kills), or nil
function ns.QuestGPX(q)
	if q.gv and q.gx and q.gx > 0 then return q.gv / q.gx end
	if q.money and q.xp and q.xp > 0 then return q.money / q.xp end
end

-- what the lists go by: gold per XP, as every quest takes you the same way to the goal level; at 60 the gold itself, as
-- XP is worth nothing there ("Greater Friend of the Library", 9s, before one of 8g. 2026-12-24, the play review)
local function atTop() return (UnitLevel and UnitLevel("player") or 1) >= 60 end
function ns.QuestPays(q)
	if atTop() then return q.gv or q.money end
	return ns.QuestGPX(q)
end
local function allPay(list)   -- ({ [quest] = what it pays }: once each, not for every pair a sort looks at)
	local out, top = {}, atTop()
	for _, q in ipairs(list) do out[q] = (top and (q.gv or q.money)) or (not top and ns.QuestGPX(q)) or -1 end
	return out
end

local function goldPill(q, rate)
	local g = ns.QuestGPX(q)
	if not (g and rate) then return nil end
	if g >= 1.2 * rate then return "good gold", "good" end
	if g < 0.5 * rate then return "low gold", "mute" end
end

local function levelColor(lvl, level)
	if not lvl or not level then return WHITE end
	local d = lvl - level
	return d >= 5 and RED or d >= 3 and ORANGE or d >= -2 and YELLOW or d >= -8 and GREEN or GREY
end

-- its place on the route the guide follows for you, or nil: the guide skips it (Goldfang_Guide's GuideRouteAt; nil with
-- the guide's addon turned off). 2026-12-16: it read an older route order shipped beside the route
function ns.GuideOrder(id)
	return ns.GuideRouteAt and ns.GuideRouteAt(id) or nil
end
-- (an older Quests.lua still has the order the route replaced: let it go, ~80 KB)
if ns.qdb then ns.qdb.guide = nil end

local function questRow(q, level, sub, rate)
	local gold = q.gv or q.money
	if ns.GuideOrder(q.id) then sub = (sub and (sub .. " · ") or "") .. "|cff5fbf5fGoldfang route|r" end
	local pill, style = goldPill(q, rate)
	local gpx = ns.QuestGPX(q)
	return { title = levelColor(q.lvl, level) .. "[" .. (q.lvl or "?") .. "]|r " .. q.name,
		sub = sub, value = gold and gold > 0 and ns.UI.Coin(gold, true) or nil,
		pill = pill or ((q.gx or q.xp) and ((q.gx or q.xp) .. " xp") or nil), pillStyle = style or "mute",
		icon = "Interface\\GossipFrame\\AvailableQuestIcon",
		tip = gpx and string.format("All in: %s for %s XP (%.1f copper per XP%s). Quest gold %s; the rest is rewards at what they sell for and the loot of the mobs it makes you kill.",
			ns.UI.Plain(ns.Money(gold or 0)), q.gx or q.xp or "?", gpx,
			rate and string.format("; your questing makes %.1f", rate) or "", ns.UI.Plain(ns.Money(q.money or 0))) or nil,
		onClick = function() ns.questPick = q.id; ns.RefreshPlan() end }
end

-- the quest lists as a table (2026-12-10, docs/ui-review-plan.md step 2: a row each packed level, giver, coordinates,
-- xp and gold into one line): level, quest, from or where, XP, gold, and whether Goldfang's route takes it. A click
-- opens its detail, as the rows did; a header click sorts
local QUEST_COLS = { { label = "Lvl", w = 1, right = true }, { label = "Quest", w = 6 }, { label = "From", w = 6 },
	{ label = "Kills", w = 1.5, right = true }, { label = "XP", w = 2, right = true }, { label = "Gold", w = 3, right = true }, { label = "Route", w = 2 } }
-- about how many mobs it has you kill: its XP and gold count theirs (2026-12-23, the advice review: "Pirate Hats Ahoy!, 57400
-- XP, 12g 82s" with nothing to say that's 200 pirates at a hat from every tenth). 45 + 5 x level a kill, as the data's
-- (wowgold.questroute.Valuer.kill); nil when it isn't known or there are none
function ns.QuestKills(q)
	if not (q and q.gx and q.xp and q.lvl and q.xp > 0 and q.gx > q.xp) then return nil end
	local n = (q.gx - q.xp) / (45 + 5 * q.lvl)
	if n < 1 then return nil end
	return n >= 20 and math.floor(n / 10 + 0.5) * 10 or math.floor(n + 0.5)
end
local function questTableRow(q, level, where, rate)
	local r = questRow(q, level, where, rate)
	local gold = q.gv or q.money
	local order = ns.GuideOrder(q.id)
	local pill = goldPill(q, rate)
	local tip = { q.name }
	if r.tip then tip[#tip + 1] = r.tip end
	local kills = ns.QuestKills(q)
	if kills then tip[#tip + 1] = string.format("About %d kills, going by what drops. The XP and gold here count them; handing it in is %d XP.", kills, q.xp) end
	if pill then tip[#tip + 1] = "This one: " .. pill end
	tip[#tip + 1] = "Click: who gives it, what it asks and where."
	return { cells = { levelColor(q.lvl, level) .. (q.lvl or "?") .. "|r", q.name, ns.UI.Plain(where or ""), kills and ("~" .. kills) or "", tostring(q.gx or q.xp or ""),
			(gold and gold > 0) and ns.UI.Coin(gold, true) or "", order and "|cff5fbf5fin route|r" or "" },
		sort = { q.lvl or 0, q.name or "", ns.UI.Plain(where or ""), kills or 0, q.gx or q.xp or 0, gold or 0, order or math.huge },
		tip = tip,
		onClick = r.onClick }
end
local function questTable(rows, from)
	local cols = {}
	for i, c in ipairs(QUEST_COLS) do cols[i] = c end
	cols[3] = { label = from or "From", w = 6 }
	return { table = { cols = cols, rows = rows } }
end

-- the best-paying quests you can pick up here: those paying 1.2x your questing gold per XP, best first
function ns.BestQuestsHere(me, n)
	local level = UnitLevel("player") or 1
	local zone = ns.CurrentZone() or ""
	local rate = ns.QuestGoldRate(me)
	if not rate then return {} end
	local here = ns.AvailableQuests(level, zone)
	local best = {}
	for _, q in ipairs(here) do
		local g = ns.QuestGPX(q)
		if g and g >= 1.2 * rate and (q.gv or q.money or 0) > 0 then best[#best + 1] = q end
	end
	local pays = allPay(best)
	table.sort(best, function(a, b)
		local ga, gb = pays[a], pays[b]
		if ga ~= gb then return ga > gb end
		return (a.id or 0) < (b.id or 0)
	end)
	while #best > (n or 3) do table.remove(best) end
	return best, rate
end

local function giverText(g)
	if not g then return nil end
	local n = g[1] and g[1][1] and ns.QNpc(g[1][1])
	if n then return n.name .. (ns.QWhere(n) and (" (" .. ns.QWhere(n) .. ")") or "") end
	local o = g[2] and g[2][1] and ns.QObject(g[2][1])
	if o then return o.name .. (ns.QWhere(o) and (" (" .. ns.QWhere(o) .. ")") or "") end
	local i = g[3] and g[3][1]
	if i then return (ns.QItem(i) and ns.QItem(i).name or ns.ItemName(i)) .. " (an item)" end
end

ns.GiverText = giverText

-- the detail of one quest (back: what "< Back" does; the Quests tab's list by default)
local function detailItems(items, id, level, back)
	local q = ns.Quest(id)
	if not q then   -- (one Forever has and the data doesn't: said so, with the way back; the page was empty)
		local ok, name = pcall(C_QuestLog and C_QuestLog.GetTitleForQuestID or type, id)
		items[#items + 1] = { header = ok and name ~= "number" and ns.Known(name) or ("Quest " .. tostring(id)) }
		items[#items + 1] = { title = "< Back", icon = "Interface\\Buttons\\UI-SpellbookIcon-PrevPage-Up",
			onClick = back or function() ns.questPick = nil; ns.RefreshPlan() end }
		items[#items + 1] = { text = GREY .. "Goldfang's quest data doesn't have this quest yet. Your quest log has its text.|r" }
		return
	end
	local ev = q.ev and ns.EventName and ns.EventName(q.ev)
	items[#items + 1] = { header = q.name, note = string.format("level %s%s%s%s", q.lvl or "?", q.req and (", from " .. q.req) or "",
		ns.QuestDone(id) and " · done" or ns.QuestInLog(id) and " · in your log" or "", ev and (" · " .. ev .. ": Details > Events") or "") }
	items[#items + 1] = { title = "< Back", icon = "Interface\\Buttons\\UI-SpellbookIcon-PrevPage-Up",
		onClick = back or function() ns.questPick = nil; ns.RefreshPlan() end }
	local start = giverText(q.start)
	if start then items[#items + 1] = { title = "Get it from " .. start, icon = "Interface\\GossipFrame\\AvailableQuestIcon" } end
	local zone = questZone(q)
	for _, nid in ipairs(q.obj and q.obj[1] or {}) do
		local n = ns.QNpc(nid)
		if n then
			local c = q.counts and q.counts[nid]
			items[#items + 1] = { title = string.format("Kill %s%s", c and (c .. " x ") or "", n.name),
				sub = string.format("level %s%s · %s", n.min or "?", (n.max and n.max ~= n.min) and ("-" .. n.max) or "", ns.QWhere(n, zone) or "?"),
				icon = "Interface\\Icons\\Ability_Warrior_Cleave" }
		end
	end
	for _, oid in ipairs(q.obj and q.obj[2] or {}) do
		local o = ns.QObject(oid)
		if o then items[#items + 1] = { title = "Use " .. o.name, sub = ns.QWhere(o, zone) or "?", icon = "Interface\\Icons\\INV_Misc_Gear_01" } end
	end
	for _, iid in ipairs(q.obj and q.obj[3] or {}) do
		local it = ns.QItem(iid)
		local c = q.counts and q.counts[iid]
		local from = {}
		for k, nid in ipairs(it and it.npcs or {}) do
			if k > 3 then from[#from + 1] = string.format("%d more", #it.npcs - 3); break end
			local n = ns.QNpc(nid)
			if n then from[#from + 1] = n.name .. (ns.QWhere(n, zone) and (" (" .. ns.QWhere(n, zone) .. ")") or "") end
		end
		for k, oid in ipairs(it and it.objects or {}) do
			if k > 2 then break end
			local o = ns.QObject(oid)
			if o then from[#from + 1] = o.name .. (ns.QWhere(o, zone) and (" (" .. ns.QWhere(o, zone) .. ")") or "") end
		end
		items[#items + 1] = { item = iid, title = string.format("Collect %s%s", c and (c .. " x ") or "", (it and it.name ~= "" and it.name) or ns.ItemName(iid)),
			sub = #from > 0 and ("From " .. table.concat(from, ", ")) or "Where: not in the data", showItem = true }
	end
	local fin = giverText(q.finish)
	if fin then items[#items + 1] = { title = "Hand in to " .. fin, icon = "Interface\\GossipFrame\\ActiveQuestIcon" } end
	if q.money or q.xp then
		items[#items + 1] = { title = "Pays", sub = (q.xp and (ns.Commas(q.xp) .. " XP") or "") .. ((ns.HasCompanion and ns.HasCompanion()) and " (Classic data; your own turn-ins replace it once the companion has seen them)" or " (Classic data)"),
			value = q.money and ns.UI.Coin(q.money, true) or nil, icon = "Interface\\Icons\\INV_Misc_Coin_01" }
	end
	if q.nxt and ns.Quest(q.nxt) then
		items[#items + 1] = questRow(ns.Quest(q.nxt), level, "Next in the chain")
	end
end

-- for Details > Events (Events.lua): a quest's detail with its own way back, and who gives it
ns.QuestDetail = detailItems
ns.QuestGiverText = giverText

-- the Quests tab
function ns.QuestItems(me)
	local items = {}
	if not ns.HasRows(db().quests) then
		return { { text = "No quest data yet: reinstall Goldfang (its Quests.lua holds the quest database), then /reload." } }
	end
	local level = UnitLevel("player") or 1
	if ns.questPick then
		detailItems(items, ns.questPick, level)
		return items
	end
	items[#items + 1] = { title = ns.questSearch and ("Search: \"" .. ns.questSearch .. "\"") or "Search quests, NPCs and items",
		sub = ns.questSearch and "Click to search again" or "By name or ID", icon = "Interface\\Icons\\INV_Misc_Spyglass_03",
		onClick = function()
			ns.Prompt("Search quests, NPCs and items:", ns.questSearch or "", function(t)
				t = strtrim and strtrim(t or "") or (t or "")
				ns.questSearch = t ~= "" and t or nil
				ns.RefreshPlan()
			end)
		end,
		onRightClick = function() ns.questSearch = nil; ns.RefreshPlan() end, tip = "Right-click to clear the search." }
	if ns.questSearch then
		local r = ns.QuestSearch(ns.questSearch)
		if #r.quests > 0 then
			items[#items + 1] = { header = "Quests" }
			local rows = {}
			for _, id in ipairs(r.quests) do
				local q = ns.Quest(id)
				local ev = q.ev and ns.EventName and ns.EventName(q.ev)
				rows[#rows + 1] = questTableRow(q, level, (ns.ZoneName(questZone(q)) or "?") .. (ev and (" · " .. ev) or "")
					.. (ns.QuestDone(id) and " · done" or ""), ns.QuestGoldRate(me))
			end
			items[#items + 1] = questTable(rows, "Where")
		end
		if #r.npcs > 0 then
			items[#items + 1] = { header = "NPCs" }
			for _, id in ipairs(r.npcs) do
				local n = ns.QNpc(id)
				items[#items + 1] = { title = n.name, sub = string.format("level %s · %s", n.min or "?", ns.QWhere(n) or "?"),
					icon = "Interface\\Icons\\INV_Misc_Head_Human_01" }
			end
		end
		if #r.items > 0 then
			items[#items + 1] = { header = "Items" }
			for _, id in ipairs(r.items) do
				local it = ns.QItem(id)
				local who = {}
				for k, nid in ipairs(it.npcs or {}) do
					if k > 3 then break end
					local n = ns.QNpc(nid)
					if n then who[#who + 1] = n.name end
				end
				items[#items + 1] = { item = id, title = it.name ~= "" and it.name or ns.ItemName(id), showItem = true,
					sub = #who > 0 and ("Dropped by " .. table.concat(who, ", ")) or "Not dropped by anything in the data" }
			end
		end
		if #r.quests + #r.npcs + #r.items == 0 then items[#items + 1] = { text = "Nothing matches." } end
		return items
	end
	local zone = ns.CurrentZone() or ""
	local here, other = ns.AvailableQuests(level, zone, true)
	local rate = ns.QuestGoldRate(me)
	-- the most gold first (ns.QuestPays)
	-- or in the guide's route order (Settings: the sort row below), quests the guide skips last
	local guideSort = ns.db and ns.db.settings.questSort == "guide"
	local function byGold(list)
		local out = {}
		for i, q in ipairs(list) do out[i] = q end
		local pays = allPay(out)
		table.sort(out, function(a, b)
			if guideSort then
				local oa, ob = ns.GuideOrder(a.id) or math.huge, ns.GuideOrder(b.id) or math.huge
				if oa ~= ob then return oa < ob end
			end
			local ga, gb = pays[a], pays[b]
			if ga ~= gb then return ga > gb end
			if (a.lvl or 0) ~= (b.lvl or 0) then return (a.lvl or 0) < (b.lvl or 0) end
			return (a.id or 0) < (b.id or 0)   -- ties in one order, not the data's (2026-11-22)
		end)
		return out
	end
	local gold = atTop() and "most gold first" or "most gold per XP first"
	local order = guideSort and "Goldfang route order" or gold
	items[#items + 1] = { title = "Sorted: " .. order, sub = "Click for " .. (guideSort and gold or "Goldfang route order"),
		icon = "Interface\\Icons\\INV_Misc_Map_01", onClick = function()
			ns.db.settings.questSort = guideSort and "gold" or "guide"
			ns.RefreshPlan()
		end }
	items[#items + 1] = { header = "Available here", note = (zone ~= "" and (zone .. ", ") or "") .. order }
	if #here == 0 then items[#items + 1] = { text = "Nothing you can pick up in this zone right now." } end
	local rows = {}
	for i, q in ipairs(byGold(here)) do
		if i > 25 then break end
		-- (the zone's in the header: every row's "Kebok (Stranglethorn Vale 27.0,..." was cut before its coordinates.
		-- 2026-12-24, the play review's pictures)
		local from = giverText(q.start) or "?"
		if zone ~= "" then
			local a, b = from:find("(" .. zone .. " ", 1, true)
			if a then from = from:sub(1, a) .. from:sub(b + 1) end
		end
		rows[#rows + 1] = questTableRow(q, level, from, rate)
	end
	if #rows > 0 then items[#items + 1] = questTable(rows, "From") end
	if #other > 0 then
		items[#items + 1] = { header = "Other zones for your level", note = order }
		rows = {}
		for i, q in ipairs(byGold(other)) do
			if i > 20 then break end
			rows[#rows + 1] = questTableRow(q, level, ns.ZoneName(q.where) or "?", rate)
		end
		items[#items + 1] = questTable(rows, "Where")
	end
	return items
end

-- Auto-accept and auto turn-in (2026-11-22, the owner: "add auto accept as an option in settings", then "add auto
-- turn-in too"; each off by default, Settings). When you talk to a quest giver, one step per window the game shows:
--   turn-in  a finished quest in its list is opened, its "Continue" page goes on, and it's handed in when there's no
--            reward to choose (with a choice the window waits for you; Goldfang's mark shows the best); never one that
--            costs gold to hand in
--   accept   a quest it offers is opened and accepted: while the guide is on, only the guide's, and only when it has you
--            take it now (ns.GuideTakesNow: 2026-11-22, the owner: "it should only pick up quests that are part of the
--            guide"; 2026-12-03, not a level 27 one at 18), else any; grey and repeatable ones
--            are left for you
-- Hand-ins come first (a follow-up opens once its quest is in).
-- One talk to an NPC is one visit (2026-11-23 review): Shift held when it starts, or pressed during it, stops both
-- until you walk away; each quest is opened once a visit (a full log or a reward to choose would open it again and
-- again, hiding the NPC's flight master or vendor page); a quest page is accepted only when Goldfang opened it from
-- the list, or the NPC opened it itself (a giver with one quest, a follow-up after a hand-in), never one you clicked,
-- one a party member shared or one an item started; nothing is accepted with a full log.
local visit = { t = nil }
local function now() return (GetTime and GetTime()) or (time and time()) or 0 end
local function npcGUID() return ns.SafeGUID("npc") end   -- (nil when the game hands a secret one)
local function visitFor(event)
	local g, t = npcGUID(), now()
	if visit.t == nil or visit.guid ~= g or (visit.closed and t - visit.closed > 1) then
		visit = { t = t, guid = g, paused = false, tried = {}, picked = {}, list = false }
	end
	visit.closed = nil
	if IsShiftKeyDown and IsShiftKeyDown() then visit.paused = true end
	return visit
end
local function auto(kind, v)
	local s = ns.db and ns.db.settings
	return s and s[kind] == true and not v.paused
end

local function logFull()   -- (the quests in it, headers left out: as the Next box counts them)
	local log = ns.QuestLogEntries and ns.QuestLogEntries()
	return log ~= nil and #log >= (ns.QuestLogMax and ns.QuestLogMax() or 20)
end

-- the quest id of the older list's quest i (QUEST_GREETING), where the client gives it (GetAvailableQuestInfo's 5th
-- value), else nil
local function availableID(i)
	if not GetAvailableQuestInfo then return nil end
	local ok, _, _, _, _, id = pcall(GetAvailableQuestInfo, i)
	return ok and type(id) == "number" and id > 0 and not (issecretvalue and issecretvalue(id)) and id or nil
end

-- is this a quest to take? (id, else the title: the older list gives names only. The data's titles are English: on a
-- client in another language a title alone is never the guide's, so it's left for you; 2026-11-30)
-- (the guide's, and one it has you take now: ns.GuideTakesNow, 2026-12-03; a level 27 dungeon quest went in at 18)
local function wanted(id, title)
	if not (ns.GuideOn and ns.GuideOn() and ns.GuideHas) then return true end   -- no guide (a bank, 60, off): any
	local takes = ns.GuideTakesNow or ns.GuideHas
	if id then return takes(id) end
	if type(title) ~= "string" or not ns.EnglishClient() then return false end
	for qid, row in ns.Rows(db().quests) do
		if rowName(row) == title and takes(qid) then return true end
	end
	return false
end
ns.AutoWanted = wanted   -- (tests)

-- a quest page the NPC opened itself: not grey for you (Goldfang's level for it), not a daily, not from a player
local function npcOpened(id, itemStart)
	if itemStart and itemStart ~= 0 then return false end
	if UnitIsPlayer and (UnitIsPlayer("npc") or UnitIsPlayer("questnpc")) then return false end   -- shared
	if (QuestIsDaily and QuestIsDaily()) or (QuestIsWeekly and QuestIsWeekly()) then return false end
	local lvl = id and ns.QuestLevelOf and ns.QuestLevelOf(id)
	local me = UnitLevel and UnitLevel("player") or 1
	if lvl and lvl > 0 and lvl <= ns.QuestGreyLevel(me) then return false end
	return true
end

-- what an NPC you talk to offers, for the guide (ns.GuideNotOffered: a step whose giver this is and who doesn't offer
-- its quest to you is passed over). Read-only: it only reads the window the game shows
local function seenOffers(event)
	if not ns.GuideNotOffered then return end
	local id, kind = ns.UnitNpcID("npc")
	local npc = kind == "Creature" and id or nil
	if not npc then return end
	local offered = {}
	if event == "GOSSIP_SHOW" and C_GossipInfo and C_GossipInfo.GetAvailableQuests then
		for _, q in ipairs(C_GossipInfo.GetAvailableQuests() or {}) do if q.questID then offered[q.questID] = true end end
		for _, q in ipairs(C_GossipInfo.GetActiveQuests and C_GossipInfo.GetActiveQuests() or {}) do
			if q.questID then offered[q.questID] = true end
			if q.isComplete then return end   -- (a hand-in here may open what you're after: judge after it)
		end
	elseif event == "QUEST_GREETING" and GetNumAvailableQuests and GetAvailableTitle then
		for i = 1, GetNumActiveQuests and GetNumActiveQuests() or 0 do
			if GetActiveTitle and select(2, GetActiveTitle(i)) then return end   -- (a hand-in first: as above)
		end
		-- (each by its id where the game gives it, else its title: the data's titles are English, so on a client in
		-- another language a list without ids says nothing, rather than every quest there "not offered"; 2026-11-30)
		for i = 1, GetNumAvailableQuests() or 0 do
			local id = availableID(i)
			if id then offered[id] = true
			elseif ns.EnglishClient() then offered["t:" .. tostring(GetAvailableTitle(i))] = true
			else return end
		end
	elseif event == "TRAINER_SHOW" or event == "MERCHANT_SHOW" then
		-- (straight to their trainer or shop window: nothing to offer you; a giver with a quest for you lists it first.
		-- Not a quest page you clicked: that shows one quest of several)
	else
		return
	end
	pcall(ns.GuideNotOffered, npc, offered)
end
local offerWatch = CreateFrame("Frame")
pcall(offerWatch.RegisterEvent, offerWatch, "TRAINER_SHOW")
pcall(offerWatch.RegisterEvent, offerWatch, "MERCHANT_SHOW")
offerWatch:SetScript("OnEvent", function(_, event) seenOffers(event) end)

local function autoEvent(event, arg1)
	if event == "GOSSIP_SHOW" or event == "QUEST_GREETING" then seenOffers(event) end
	if event == "GOSSIP_CLOSED" or event == "QUEST_FINISHED" then
		visit.closed = now()
		return
	end
	local v = visitFor(event)
	local accept, turnin = auto("autoAccept", v), auto("autoTurnIn", v)
	if event == "GOSSIP_SHOW" or event == "QUEST_GREETING" then v.list = true end
	if not (accept or turnin) then return end
	if event == "QUEST_DETAIL" then
		if not (accept and AcceptQuest) or logFull() then return end
		local id, title = GetQuestID and GetQuestID() or nil, GetTitleText and GetTitleText() or nil
		if id == 0 then id = nil end
		local key = id or ("t:" .. tostring(title))
		if v.picked[key] or v.picked["t:" .. tostring(title)]
			or (not v.list and not v.tried[key] and wanted(id, title) and npcOpened(id, arg1)) then
			v.tried[key] = true
			AcceptQuest()
		end
	elseif event == "QUEST_PROGRESS" then   -- the "Continue" page of a quest you're handing in
		if turnin and CompleteQuest and IsQuestCompletable and IsQuestCompletable() then CompleteQuest() end
	elseif event == "QUEST_COMPLETE" then   -- its reward page
		if not (turnin and GetQuestReward) then return end
		local choices = GetNumQuestChoices and GetNumQuestChoices() or 0
		local cost = GetQuestMoneyToGet and GetQuestMoneyToGet() or 0
		if choices <= 1 and (cost or 0) <= 0 then
			v.list = false   -- (a follow-up page the game opens next is the NPC's)
			GetQuestReward(choices)
		end
	elseif event == "GOSSIP_SHOW" then
		local G = C_GossipInfo
		if not G then return end
		if turnin and G.GetActiveQuests and G.SelectActiveQuest then
			for _, q in ipairs(G.GetActiveQuests() or {}) do
				if q.isComplete and q.questID and not v.tried["in" .. q.questID] then
					v.tried["in" .. q.questID] = true
					G.SelectActiveQuest(q.questID)
					return
				end
			end
		end
		if accept and not logFull() and G.GetAvailableQuests and G.SelectAvailableQuest then
			for _, q in ipairs(G.GetAvailableQuests() or {}) do
				if not q.isTrivial and not q.repeatable and not q.isRepeatable and q.questID and not v.tried[q.questID]
					and wanted(q.questID) then
					v.tried[q.questID], v.picked[q.questID] = true, true
					G.SelectAvailableQuest(q.questID)
					return
				end
			end
		end
	elseif event == "QUEST_GREETING" then   -- (the older quest list some givers use)
		if turnin and GetNumActiveQuests and GetActiveTitle and SelectActiveQuest then
			for i = 1, GetNumActiveQuests() or 0 do
				local title, done = GetActiveTitle(i)
				local key = "in:" .. tostring(title)
				if done and not v.tried[key] then
					v.tried[key] = true
					SelectActiveQuest(i)
					return
				end
			end
		end
		if accept and not logFull() and GetNumAvailableQuests and SelectAvailableQuest then
			for i = 1, GetNumAvailableQuests() or 0 do
				local trivial, _, repeatable = false, nil, false
				if GetAvailableQuestInfo then trivial, _, repeatable = GetAvailableQuestInfo(i) end
				local title = GetAvailableTitle and GetAvailableTitle(i)
				local key = "t:" .. tostring(title)
				if not trivial and not repeatable and not v.tried[key] and wanted(availableID(i), title) then
					v.tried[key], v.picked[key] = true, true
					SelectAvailableQuest(i)
					return
				end
			end
		end
	end
end
ns.AutoAcceptEvent = autoEvent   -- (tests)
ns.AutoVisitEnd = function() visit = { t = nil } end   -- (tests: walk away)

local af = CreateFrame("Frame")
for _, e in ipairs({ "QUEST_DETAIL", "QUEST_PROGRESS", "QUEST_COMPLETE", "GOSSIP_SHOW", "QUEST_GREETING",
	"GOSSIP_CLOSED", "QUEST_FINISHED" }) do
	pcall(af.RegisterEvent, af, e)
end
af:SetScript("OnEvent", function(_, event, a1) autoEvent(event, a1) end)

local qf = CreateFrame("Frame")
for _, e in ipairs({ "QUEST_ACCEPTED", "QUEST_TURNED_IN", "QUEST_REMOVED", "ZONE_CHANGED_NEW_AREA", "PLAYER_LEVEL_UP" }) do
	pcall(qf.RegisterEvent, qf, e)
end
qf:SetScript("OnEvent", function(_, event, a1)
	availCache, otherCache = nil, nil
	if event == "QUEST_TURNED_IN" and type(a1) == "number" and not (issecretvalue and issecretvalue(a1)) then
		ns.QuestJustTurnedIn(a1)
	end
	-- the game marks a quest completed a moment after QUEST_TURNED_IN: look again so its follow-up shows up
	if event == "QUEST_TURNED_IN" and C_Timer then
		C_Timer.After(2, function()
			availCache, otherCache = nil, nil
			if ns.KeptChanged then ns.KeptChanged() end
			-- (at the pins' next look, in a frame the guide's pass hasn't taken: ns.PinsStale; without the guide, now)
			if ns.PinsStale then ns.PinsStale() elseif ns.RefreshPins then pcall(ns.RefreshPins) end
		end)
	end
end)
