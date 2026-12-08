-- Learning from your play (2026-11-22, the owner: "I would like to use GF to gather data to make itself better"; picked:
-- where mobs really are, how long quests take, where NPCs and objects stand, steps you skip or redo). Recorded in
-- GoldfangDB.learn on your PC (the companion's sharing can include it once you turn sharing on), and used straight away:
--   mob    where you loot a mob, npc -> "area:x,y;..." (the last MOB_POINTS): the guide aims kill and collect steps there
--          (Paths.lua's spawn groups) once there are LEARNED_MIN on your map
--   npc    where an NPC stands when you talk to it (gossip, a quest, a vendor, a trainer, a flight master), npc ->
--          "area:x,y;area:x,y" (the last PLACE_KEEP, newest last; ":i" after one when you were indoors): one the data
--          has in one place (or none) is placed where you found it (Forever moved some); one the data has in several
--          keeps those and adds where you found it elsewhere; one found indoors is reached by its way in (Paths.lua)
--   obj    the same for an object you use or loot (a chest, a book, a present)
--   qmin   how long a quest took you, accept to hand-in in one login, quest -> "m,m,m" (the last QMIN_KEEP): the Fast
--          path's minutes. Only time you're playing counts (2026-11-25, the owner: "I'm not rushing when I play ... I spend
--          a lot of time doing nothing"): the clock stops after IDLE_SECS with no moving, fighting, looting, casting or XP,
--          as it does AFK, resting and dead (act: each character's playing seconds); yours count from QMIN_SAMPLES times
--   skip   how often you've skipped a quest's step (/gf skip), quest -> n
--   stuck  how long a step stayed first in the guide while you were playing, quest -> "m,m,m" (the last STALL_KEEP of
--          STUCK_MIN or more; the middle one counts): where the route needs work
--   login  when each character last logged in (a /reload keeps it): a quest's time runs within one login
-- Setting: Settings > Learn from your play (on), shared with Paths.lua's walking routes.
local _, ns = ...

local MOB_POINTS, LEARNED_MIN, QMIN_KEEP, STUCK_MIN, QMIN_MAX = 40, 3, 5, 10, 240
-- an NPC's or object's places (2026-11-22 review: one looted Abandoned Training Weapon was kept as its only place, and the
-- arrow and pins went to the one you'd emptied, not the other five): the last PLACE_KEEP, one within PLACE_SAME (percent
-- of the map) of a newer one dropped; one within PLACE_NEAR of a spawn the data has adds nothing
local PLACE_KEEP, PLACE_SAME, PLACE_NEAR = 10, 1, 2
local STALL_KEEP = 5
local IDLE_SECS = 60      -- seconds with nothing done: the clock stops
local QMIN_SAMPLES = 2    -- times of a quest before yours count (one slow go isn't how long it takes)
local LEARN_V = 2         -- quest times and stalls from before the idle rule are set aside (learn.qv)

local function on() return ns.db and ns.db.settings.learn ~= false end
local function me() return ns.PlayerName and ns.PlayerName() or "?" end
local function store()
	ns.db.learn = ns.db.learn or {}
	local l = ns.db.learn
	l.mob, l.npc, l.obj, l.qmin, l.skip, l.stuck, l.qa = l.mob or {}, l.npc or {}, l.obj or {}, l.qmin or {}, l.skip or {}, l.stuck or {}, l.qa or {}
	l.login = l.login or {}
	if l.qv ~= LEARN_V then   -- (times from before the idle rule: wall-clock, idling and all)
		l.qmin, l.stuck, l.qa, l.qv = {}, {}, {}, LEARN_V
	end
	l.act = l.act or {}
	-- (who gives and takes each quest, and where: "n<id>@area:x,y", "o<id>@...", "i<item>@..." (an item opened it), or
	-- "?@..." (accepted with no one: shared, or offered on its own). 2026-12-02, the overnight research: WoW Forever
	-- quests the quest data has no giver for; what the game shows you fills them in)
	l.qs, l.qf = l.qs or {}, l.qf or {}
	return l
end
ns.LearnStore = store   -- (tests)

-- where you are: area (the quest database's), x, y (percent, one decimal)
local function here()
	local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(map, "player")
	if not pos then return nil end
	local area = ns.AreaOfMap and ns.AreaOfMap(map)
	if not area then return nil end
	local x, y = pos:GetXY()
	return area, math.floor(x * 1000 + 0.5) / 10, math.floor(y * 1000 + 0.5) / 10
end

-- "Creature-0-1-2-3-<id>-..." / "GameObject-..." -> "n" or "o", id
local function fromGUID(guid)
	if type(guid) ~= "string" or (issecretvalue and issecretvalue(guid)) then return nil end
	local kind, id = guid:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)")
	if kind == "Creature" then return "n", tonumber(id) end
	if kind == "GameObject" then return "o", tonumber(id) end
end

-- "area:x,y;area:x,y" -> { {area, x, y, inside}, ... }, oldest first; a place from before the list (one "area:x,y", ":i"
-- after it when you were indoors) reads as a list of one
local function placePoints(raw)
	local out = {}
	if type(raw) ~= "string" then return out end
	for p in raw:gmatch("[^;]+") do
		local a, x, y, i = p:match("^(%d+):([%d.]+),([%d.]+)(:?i?)$")
		x, y = tonumber(x), tonumber(y)
		if a and x and y then out[#out + 1] = { tonumber(a), x, y, i == ":i" } end
	end
	return out
end
local function near(ax, ay, bx, by, d) return (ax - bx) ^ 2 + (ay - by) ^ 2 <= d * d end

-- where you are now, added to its places ("area:x,y", and ":i" when you were indoors: 2026-11-22, the owner: quest givers
-- inside buildings, the arrow should go to the door first; Paths.lua's ways in)
local function place(kind, id)
	local area, x, y = here()
	if not (area and id) then return end
	local inside = IsIndoors and IsIndoors() and true or false
	local t = store()[kind == "n" and "npc" or "obj"]
	local pts = placePoints(t[id])
	for i = #pts, 1, -1 do
		if pts[i][1] == area and near(pts[i][2], pts[i][3], x, y, PLACE_SAME) then table.remove(pts, i) end
	end
	pts[#pts + 1] = { area, x, y, inside }
	while #pts > PLACE_KEEP do table.remove(pts, 1) end
	local parts = {}
	for i, p in ipairs(pts) do parts[i] = string.format("%d:%g,%g%s", p[1], p[2], p[3], p[4] and ":i" or "") end
	t[id] = table.concat(parts, ";")
end

-- a mob you looted: where (its corpse is a step or two from you)
function ns.LearnMob(npc)
	if not (on() and npc) then return end
	local area, x, y = here()
	if not area then return end
	local l = store()
	local pts = {}
	for p in (l.mob[npc] or ""):gmatch("[^;]+") do pts[#pts + 1] = p end
	pts[#pts + 1] = string.format("%d:%g,%g", area, x, y)
	while #pts > MOB_POINTS do table.remove(pts, 1) end
	l.mob[npc] = table.concat(pts, ";")
end

-- where you've found a mob or thing on this area, as spawn points {x, y, x, y, ...} (LEARNED_MIN or more), else the data's
-- (each mob's, kept while what you found of it is as it was: the guide asks each redraw, and Paths.lua's spawn groups
-- are worked out once a list. 2026-12-06, the owner's profiler, "getting stutters")
local learnedKept = {}   -- mob id -> { raw, [area] = pts or false }
function ns.LearnedSpawns(thing, area)
	if not (thing and area) then return nil end
	local raw = thing.kind == "n" and ns.db and ns.db.learn and ns.db.learn.mob and ns.db.learn.mob[thing.id]
	if raw then
		local c = learnedKept[thing.id]
		if not c or c.raw ~= raw then c = { raw = raw }; learnedKept[thing.id] = c end
		local pts = c[area]
		if pts == nil then
			pts = {}
			for a, x, y in raw:gmatch("(%d+):([%d.]+),([%d.]+)") do
				if tonumber(a) == area then pts[#pts + 1] = tonumber(x); pts[#pts + 1] = tonumber(y) end
			end
			if #pts < LEARNED_MIN * 2 then pts = false end
			c[area] = pts
		end
		if pts then return pts end
	end
	return (thing.spawns or {})[area]
end

-- an NPC's or object's places as you found them: { [area] = {x, y, x, y, ...} } or nil, whether the newest was indoors,
-- and the newest { area, x, y } (QuestDB.lua's QNpc / QObject, by way of ns.LearnedSpawnsOf)
function ns.LearnedPlace(kind, id)
	local l = ns.db and ns.db.learn
	local raw = l and (kind == "n" and l.npc or l.obj)
	local pts = placePoints(raw and raw[id])
	if #pts == 0 then return nil end
	local out = {}
	for _, p in ipairs(pts) do
		local z = out[p[1]] or {}
		out[p[1]] = z
		z[#z + 1] = p[2]; z[#z + 1] = p[3]
	end
	local last = pts[#pts]
	return out, last[4], { last[1], last[2], last[3] }
end

-- an NPC's or object's spawns with where you found it (2026-11-22 review): the data's own when it has it in several
-- places, with each place you found it that isn't near one of them; where you found it when the data has it in one (or
-- none): Forever moved some, which is why the guide learns them. Returns spawns, inside (the newest place was indoors),
-- the newest place, and true when the spawns are all where you found it (the Next box's "found by players" icon)
function ns.LearnedSpawnsOf(kind, id, data)
	local at, inside, last = ns.LearnedPlace(kind, id)
	if not at then return data, nil, nil end
	local n = 0
	for _, pts in pairs(data or {}) do n = n + math.floor(#pts / 2) end
	if n <= 1 then return at, inside, last, true end
	local out = {}
	for z, pts in pairs(data) do   -- (a copy: the data's own are cached, QuestDB.lua)
		local c = {}
		for i, v in ipairs(pts) do c[i] = v end
		out[z] = c
	end
	for z, pts in pairs(at) do
		local have = data[z] or {}
		for i = 1, #pts - 1, 2 do
			local x, y, close = pts[i], pts[i + 1], false
			for j = 1, #have - 1, 2 do
				if near(have[j], have[j + 1], x, y, PLACE_NEAR) then close = true break end
			end
			if not close then
				out[z] = out[z] or {}
				local c = out[z]
				c[#c + 1] = x; c[#c + 1] = y
			end
		end
	end
	return out, inside, last
end

-- a list of minutes "m,m,m" (an old plain number: a list of one) -> the middle one (the lower of two), or nil; what isn't
-- a number is passed over (2026-11-22 review: a broken entry gave nil, and table.sort threw on it)
local function middle(raw, need)
	if type(raw) == "number" then raw = tostring(raw) end
	if type(raw) ~= "string" then return nil end
	local ms = {}
	for v in raw:gmatch("[^,]+") do
		local m = tonumber(v)
		if m and m == m and m >= 0 and m < math.huge then ms[#ms + 1] = m end
	end
	if #ms == 0 or #ms < (need or 1) then return nil end
	table.sort(ms)
	return ms[math.floor((#ms + 1) / 2)]
end

-- how long a quest takes you (minutes, the middle of the times kept), or nil
function ns.LearnedMinutes(q)
	return middle(ns.db and ns.db.learn and ns.db.learn.qmin and ns.db.learn.qmin[q], QMIN_SAMPLES)
end

-- how long its step usually stays first while you play (the middle of the stalls kept), or nil
function ns.LearnedStall(q)
	return middle(ns.db and ns.db.learn and ns.db.learn.stuck and ns.db.learn.stuck[q])
end

-- a quest's minutes for the guide: yours (LearnedMinutes) else the estimate, and never under how long its step usually
-- stays first (2026-11-22, the owner, on steps you get stuck on: "Lower its priority": the real stall time as its
-- minutes, so the route puts it later; nothing removed)
-- (the companion's rule, wowgold.guide.own_minutes, the same: yours held to a quarter..4x the estimate and never under
-- half a minute, as a time runs accept to hand-in and a hub's quests picked up together read as the whole hub's; with no
-- estimate (none, or 0) yours with only the half-minute floor; a stall up to QMIN_MAX. Quests.lua carries the estimate
-- alone and yours are put on here, once: 2026-11-22 review, the companion had put yours in Quests.lua too, and this held
-- them to the range again, a 16th..16x)
local OWN_LO, OWN_HI, OWN_FLOOR = 0.25, 4, 0.5
function ns.QuestMinutes(q, estimate)
	local m = ns.LearnedMinutes(q)
	if m and estimate and estimate > 0 then m = math.min(math.max(m, estimate * OWN_LO), estimate * OWN_HI) end
	if m then m = math.max(m, OWN_FLOOR) end
	m = m or estimate
	local st = ns.LearnedStall(q)
	if st then st = math.min(st, QMIN_MAX) end
	if st and (not m or st > m) then m = st end
	return m
end

function ns.LearnSkip(q)
	if not (on() and q) then return end
	local l = store()
	l.skip[q] = (l.skip[q] or 0) + 1
end

-- the guide's first step changed: how long the last one stayed first while you were playing (a stall, when it's long).
-- 2026-11-22, the owner, on how stalls were measured (the clock ran while you were away, at the auction house or running
-- back as a ghost, and the longest was kept for good): "pause the clock while you're AFK or in a city, and use the
-- typical stall rather than the longest". So the clock counts only while you're not AFK, not resting (cities and inns)
-- and not dead; each stall goes into the last STALL_KEEP, and the middle one counts (ns.LearnedStall)
-- a game answer that may be secret (2026-12-05 in game: UnitIsAFK("player") came back a secret boolean, and "not" on
-- it is an error): the answer, or nil when it's secret
local function known(v)
	if issecretvalue and issecretvalue(v) then return nil end
	return v
end
local first, active = nil, 0
local function away()
	return known(UnitIsAFK and UnitIsAFK("player")) or known(IsResting and IsResting()) or known(UnitIsDeadOrGhost and UnitIsDeadOrGhost("player"))
end
-- doing something: moving, fighting, looting, casting, gaining XP (IDLE_SECS above)
local lastBusy, lastX, lastY = nil, nil, nil
local function now() return GetTime and GetTime() or 0 end
function ns.LearnBusy() lastBusy = now() end
local function idle()
	local t = now()
	if known(UnitAffectingCombat and UnitAffectingCombat("player")) then lastBusy = t end
	local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(map, "player")
	if pos then
		local x, y = pos:GetXY()
		-- (the first place seen after a /reload isn't a move: 2026-11-26 review, it counted a minute of standing)
		if lastX and (x ~= lastX or y ~= lastY) then lastBusy = t end
		lastX, lastY = x, y
	end
	return not lastBusy or t - lastBusy > IDLE_SECS
end
function ns.LearnTick(secs)   -- (the frame below, every TICK seconds; tests)
	local playing = not idle() and not away()
	if not (playing and on() and ns.db) then return end
	if first then active = active + (secs or 0) end
	local l = store()
	l.act[me()] = (tonumber(l.act[me()]) or 0) + (secs or 0)
end
function ns.LearnFirst(q)
	if not on() then return end
	if first and first ~= q then
		local m = math.floor(active / 60)
		if m >= STUCK_MIN then
			local l = store()
			local raw = l.stuck[first]
			raw = type(raw) == "number" and tostring(raw) or type(raw) == "string" and raw or ""   -- (a plain number: before the list)
			local ms = {}
			for v in raw:gmatch("[^,]+") do if tonumber(v) then ms[#ms + 1] = v end end
			ms[#ms + 1] = tostring(m)
			while #ms > STALL_KEEP do table.remove(ms, 1) end
			l.stuck[first] = table.concat(ms, ",")
		end
	end
	if first ~= q then first, active = q, 0 end
end
-- (a frame's update, not C_Timer: a few seconds at a time is plenty)
local TICK = 5
local ticker, tickAcc = CreateFrame("Frame"), 0
ticker:SetScript("OnUpdate", function(_, elapsed)
	tickAcc = tickAcc + (elapsed or 0)
	if tickAcc < TICK then return end
	local secs = tickAcc
	tickAcc = 0
	ns.LearnTick(secs)
end)

-- /gf learned (2026-11-22, the owner, while testing: see that learning works): what Goldfang has learned so far
local function count(t)
	local n = 0
	for _ in pairs(t or {}) do n = n + 1 end
	return n
end
function ns.LearnStats()
	local l = ns.db and ns.db.learn or {}
	local out = { on = on() and true or false, npc = count(l.npc), obj = count(l.obj), inside = 0, mobs = count(l.mob),
		spots = 0, qmin = count(l.qmin), skip = count(l.skip), stuck = count(l.stuck),
		leftOut = count(ns.db and ns.db.guideLeftOut and ns.db.guideLeftOut.out) }
	for _, t in ipairs({ l.npc or {}, l.obj or {} }) do
		for _, raw in pairs(t) do
			if type(raw) == "string" and raw:sub(-2) == ":i" then out.inside = out.inside + 1 end
		end
	end
	for _, raw in pairs(l.mob or {}) do
		if type(raw) == "string" and raw ~= "" then out.spots = out.spots + select(2, raw:gsub(";", "")) + 1 end
	end
	return out
end

local function plural(n, one, many) return string.format("%d %s", n, n == 1 and one or (many or one .. "s")) end

function ns.LearnReport()
	local s = ns.LearnStats()
	local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local p = ns.PathStats and ns.PathStats(map) or { maps = 0, edges = 0, exits = 0, partyEdges = 0, partyExits = 0,
		here = 0, hereExits = 0, cap = 1 }
	ns.Print("Learn from your play: " .. (s.on and "on" or ("off (" .. ns.SettingPath("guide", "Learn from your play") .. " turns it on)")))
	ns.Print(string.format("Routes: %s walked (about 25 yards each) on %s (%d here), %s out of caves and buildings (%d here); the store is %d%% full.",
		plural(p.edges, "stretch", "stretches"), plural(p.maps, "map"), p.here, plural(p.exits, "way", "ways"), p.hereExits,
		math.floor(p.edges * 100 / math.max(p.cap, 1) + 0.5)))
	local party = ns.db and ns.db.settings.partySync ~= false
	ns.Print(string.format("From your party: %s and %s out%s.", plural(p.partyEdges, "stretch", "stretches"), plural(p.partyExits, "way", "ways"),
		party and "" or " (Party sync is off)"))
	ns.Print(string.format("Places: %s and %s where you found them (%d indoors), %s at %s.", plural(s.npc, "NPC"),
		plural(s.obj, "object"), s.inside, plural(s.mobs, "mob"), plural(s.spots, "spot")))
	ns.Print(string.format("Quest times: %s. Skipped: %s (%d left out). Stalled on: %s.", plural(s.qmin, "quest"),
		plural(s.skip, "quest"), s.leftOut, plural(s.stuck, "quest")))
end

-- when this character logged in: a quest's minutes count only accept to hand-in within one login. Kept in the saved data
-- (2026-11-22 review: it was the time this file loaded, so a /reload made every quest accepted before it look like
-- another login's, and its time was thrown away): set when you log in, kept through a /reload; with none kept, the first
-- time it's asked for counts as the login
local function loginAt()
	local l = store()
	local t = tonumber(l.login[me()])
	if not t then
		t = time and time() or 0
		l.login[me()] = t
	end
	return t
end

local offer   -- (the quest offer you're looking at: QUEST_DETAIL, for QUEST_ACCEPTED's giver)
local f = CreateFrame("Frame")
for _, e in ipairs({ "GOSSIP_SHOW", "QUEST_GREETING", "QUEST_DETAIL", "QUEST_PROGRESS", "QUEST_COMPLETE", "MERCHANT_SHOW",
	"TRAINER_SHOW", "TAXIMAP_OPENED", "BANKFRAME_OPENED", "LOOT_OPENED", "QUEST_ACCEPTED", "QUEST_TURNED_IN",
	"PLAYER_ENTERING_WORLD", "PLAYER_XP_UPDATE" }) do
	pcall(f.RegisterEvent, f, e)
end
-- (your casts only, where the client can: not every party member's and nameplate's, 2026-11-26 review)
if not (f.RegisterUnitEvent and pcall(f.RegisterUnitEvent, f, "UNIT_SPELLCAST_SUCCEEDED", "player")) then
	pcall(f.RegisterEvent, f, "UNIT_SPELLCAST_SUCCEEDED")
end
f:SetScript("OnEvent", function(_, event, a1, a2)
	-- (doing something: the quest clock runs, IDLE_SECS)
	if event == "PLAYER_XP_UPDATE" or event == "LOOT_OPENED" or event == "QUEST_ACCEPTED" or event == "QUEST_TURNED_IN"
		or (event == "UNIT_SPELLCAST_SUCCEEDED" and a1 == "player") then
		ns.LearnBusy()
		if event == "PLAYER_XP_UPDATE" or event == "UNIT_SPELLCAST_SUCCEEDED" then return end
	end
	if event == "PLAYER_ENTERING_WORLD" then   -- (isInitialLogin, isReloadingUi): a login, not a /reload or a loading screen
		if ns.db and (a1 or not tonumber(store().login[me()])) then store().login[me()] = time and time() or 0 end
		return
	end
	if not on() then return end
	if event == "LOOT_OPENED" then
		-- each slot's source: a mob (where it died) or an object (where it stands); once per source
		local seen = {}
		for slot = 1, (GetNumLootItems and GetNumLootItems() or 0) do
			local srcs = GetLootSourceInfo and { GetLootSourceInfo(slot) } or {}
			for i = 1, #srcs, 2 do
				local guid = srcs[i]
				if guid and not seen[guid] then
					seen[guid] = true
					local kind, id = fromGUID(guid)
					if kind == "n" then ns.LearnMob(id) elseif kind == "o" then place("o", id) end
				end
			end
		end
	elseif event == "QUEST_ACCEPTED" then
		local q = a2 or a1   -- (Classic: log index, quest id; later: quest id)
		if type(q) == "number" then
			local l = store()
			-- (its giver, once: the offer you were shown for it, else no one)
			if not l.qs[q] then
				local o = offer
				local area, x, y = here()
				if o and o.q == q then
					l.qs[q] = o.who .. (o.area and string.format("@%d:%.1f,%.1f", o.area, o.x, o.y) or "")
				elseif area then
					l.qs[q] = string.format("?@%d:%.1f,%.1f", area, x, y)
				end
			end
			offer = nil
			l.qa[me()] = l.qa[me()] or {}
			-- (your playing seconds so far: the time it takes is the playing time to its hand-in, IDLE_SECS)
			l.qa[me()][q] = string.format("A%d:%d", math.floor(tonumber(l.act[me()]) or 0), loginAt())
		end
	elseif event == "QUEST_TURNED_IN" then
		local q = a1
		local l = store()
		local mine = l.qa[me()]
		local raw = mine and mine[q]
		if raw then
			mine[q] = nil
			-- (one taken before the idle rule, "time:login", isn't counted. Your playing seconds carry over from one login
			-- to the next, so a quest done over two evenings counts its playing time: 2026-11-26 review, it was thrown
			-- away, and the times leaned to the short quests)
			local at = raw:match("^A(%d+):%d+$")
			local m = at and math.floor(((tonumber(l.act[me()]) or 0) - tonumber(at)) / 60 + 0.5)
			if m and m >= 0 and m <= QMIN_MAX then
				local ms = {}
				for v in (l.qmin[q] or ""):gmatch("[^,]+") do ms[#ms + 1] = v end
				ms[#ms + 1] = tostring(m)
				while #ms > QMIN_KEEP do table.remove(ms, 1) end
				l.qmin[q] = table.concat(ms, ",")
			end
		end
	else   -- talking to someone (or using something): where they stand
		local kind, id = fromGUID(UnitGUID and UnitGUID("npc"))
		if kind then place(kind, id) end
		-- (a quest offered: who by, for QUEST_ACCEPTED; a quest's hand-in: who takes it)
		local q = (event == "QUEST_DETAIL" or event == "QUEST_COMPLETE") and GetQuestID and GetQuestID() or nil
		if type(q) == "number" and q > 0 then
			local area, x, y = here()
			local who = (event == "QUEST_DETAIL" and type(a1) == "number" and a1 > 0 and ("i" .. a1))
				or (kind and (kind .. id)) or "?"
			if event == "QUEST_DETAIL" then
				offer = { q = q, who = who, area = area, x = x, y = y }
			else
				local l = store()
				if not l.qf[q] then l.qf[q] = who .. (area and string.format("@%d:%.1f,%.1f", area, x, y) or "") end
			end
		end
	end
end)

-- how long a flight took you, takeoff to landing (2026-12-05, the owner: "I think we should be calculating the travel time,
-- and going off that"): fly, "<flight master>><flight master>" (the game's NPC ids, where you took off and where you
-- landed) -> "s,s,s" (the last FLY_KEEP, seconds). Travel.lua times each flight and weighs a flight by the middle one;
-- one you haven't flown is its straight line at a flight's speed. Kept with the rest of what you've learned (sharing
-- can carry it with the rest)
local FLY_KEEP, FLY_MIN, FLY_MAX = 5, 10, 1800
local flyV = 0   -- (one more each flight kept: Travel.lua keeps each pair's seconds till it changes)
function ns.LearnFlyVersion() return flyV end
function ns.LearnFlightTime(from, to, secs)
	if not (on() and from and to and from ~= to and type(secs) == "number") then return end
	if secs < FLY_MIN or secs > FLY_MAX then return end
	local l = store()
	l.fly = l.fly or {}
	local key = from .. ">" .. to
	local ts = {}
	for v in (l.fly[key] or ""):gmatch("[^,]+") do ts[#ts + 1] = v end
	ts[#ts + 1] = tostring(math.floor(secs + 0.5))
	while #ts > FLY_KEEP do table.remove(ts, 1) end
	l.fly[key] = table.concat(ts, ",")
	flyV = flyV + 1
end
-- seconds the flight from one flight master to another takes, as you've flown it (the middle of your times), or nil
function ns.LearnedFlightTime(from, to)
	local fly = ns.db and ns.db.learn and ns.db.learn.fly
	local raw = fly and from and to and fly[from .. ">" .. to]
	if type(raw) ~= "string" then return nil end
	local ts = {}
	for v in raw:gmatch("[^,]+") do ts[#ts + 1] = tonumber(v) end
	if #ts == 0 then return nil end
	table.sort(ts)
	return ts[math.floor((#ts + 1) / 2)]
end
