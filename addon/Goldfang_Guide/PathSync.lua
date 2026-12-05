-- Party sync of learned routes (2026-11-22, the owner approved "Party sync of learned routes"; party sync over addon
-- messages is allowed): in a group, Goldfang sends the party's Goldfang the routes you've walked on the map you're on
-- (your most-walked squares to squares, at most MAX_EDGES) and the ways out of caves and buildings you've used there,
-- and keeps what theirs sends, so everyone's arrow and map line can follow either (Paths.lua). Over the game's own
-- addon messages to your party only, as Party.lua does: nothing leaves the game. No names are kept with it, and what
-- you're sent is never passed on. What they send is kept apart from your own walking (GoldfangDB.paths.maps[map].pe,
-- .pd), capped, and goes first when there's too much; your own is never changed by it.
-- When: a few seconds after you reach another map, when someone joins the group, and every few minutes if your routes
-- there have changed; one message every SEND_GAP seconds, none in combat, never the same routes twice to the same group.
-- Settings: Party sync and Learn from your play (both on); either off: nothing sent, nothing kept.
--
-- Messages (prefix "Goldfang", PARTY):
--   "P1|<map>|e|<edges>"  6 base-36 characters each: 5 for square a * 81 + the step to square b ((dx + 4) * 9 + dy + 4,
--                         the squares at most 4 apart, a the lower), 1 for how often it was walked (1-35)
--   "P1|<map>|d|<exits>"  4 each: 3 for the square, 1 for how often it was used
local _, ns = ...

local PREFIX = "Goldfang"         -- Party.lua's (it reads only "G1|" messages)
local SEND_GAP = 2                -- seconds between two of these messages (with Party.lua's, under one a second)
local SETTLE = 5                  -- seconds on a new map (or after someone joins) before sending
local RESEND = 300                -- seconds: your routes here again, if they've changed
local MAX_EDGES = 300             -- sent per map: the most walked
local MAX_DOORS = 60              -- sent per map
local PER_MSG = { e = 40, d = 60 }   -- items per message (255 bytes at most)
local WIDTH = { e = 6, d = 4 }
local KEEP_EDGES = 20000          -- what your party sent, across all maps
local KEEP_MAP_EDGES = 4000       -- per map
local KEEP_DOORS = 2000           -- across all maps
local KEEP_MAP_DOORS = 200        -- per map
local TRIES = 3                   -- a message the game holds back is tried again this often
-- (2026-11-30, the second security pass: an edited copy in your party could fill your saved routes with made-up ones. So
-- one party member adds at most what Goldfang itself sends, per map and in all, each session)
local FROM_ONE = { e = MAX_EDGES, d = MAX_DOORS }   -- new items one party member may add on a map, a session
local FROM_ONE_ALL = { e = MAX_EDGES * 10, d = MAX_DOORS * 10 }   -- ...and across all maps
local added = {}                  -- who -> { [map .. kind] = n, [kind] = n }
-- (and kept PARTY_DAYS after anyone last sent any for a map, then gone: 2026-12-02, the security review, a party
-- member's made-up routes stayed in your saved file for good. m.pt: the day they last came, time() / 86400)
local PARTY_DAYS = 14
local function today() return math.floor((time and time() or 0) / 86400) end
function ns.PathSyncExpire(day)
	day = day or today()
	local gone = 0
	for _, m in pairs(ns.db and ns.db.paths and ns.db.paths.maps or {}) do
		if type(m) == "table" and (m.pe or m.pd) then
			if not m.pt then m.pt = day   -- (kept before there was a date: their days start now)
			elseif day - m.pt > PARTY_DAYS then m.pe, m.pd, m.pt = nil, nil, nil; gone = gone + 1 end
		end
	end
	return gone
end

local function on()
	local s = ns.db and ns.db.settings
	return s and s.partySync ~= false and s.learn ~= false
end
local function grouped() return IsInGroup and IsInGroup() and not (IsInRaid and IsInRaid()) end
local function fighting()
	return (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) or false
end
local function short(name) return type(name) == "string" and name:match("^([^%-]+)") or nil end
local function now() return GetTime and GetTime() or 0 end
local function curMap() return C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player") or nil end

-- ---------------------------------------------------------------- base 36

local DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
local function b36(n, w)
	local out = {}
	for i = w, 1, -1 do
		local d = n % 36
		out[i] = DIGITS:sub(d + 1, d + 1)
		n = math.floor(n / 36)
	end
	return table.concat(out)
end

-- ---------------------------------------------------------------- sending

-- the keys of {key = count}, the biggest counts first (then the lowest key), at most cap. The best cap are kept as it
-- goes (a heap with the worst of them on top), and only those are sorted (2026-11-22, reviewing the learning: sorting
-- every stretch on a map took 22 ms at 20000, on each map change, each join and every 5 minutes)
local function ranked(t, cap)
	local function worse(a, b) local x, y = t[a], t[b]; if x ~= y then return x < y end return a > b end
	local h, size = {}, 0
	if cap < 1 then return h end
	for k, n in pairs(t or {}) do
		if type(n) == "number" and n >= 1 then
			if size < cap then
				size = size + 1
				h[size] = k
				local i = size
				while i > 1 do
					local p = math.floor(i / 2)
					if not worse(h[i], h[p]) then break end
					h[i], h[p] = h[p], h[i]
					i = p
				end
			elseif worse(h[1], k) then   -- better than the worst kept: in its place
				h[1] = k
				local i = 1
				while true do
					local l, r, m = i * 2, i * 2 + 1, i
					if l <= size and worse(h[l], h[m]) then m = l end
					if r <= size and worse(h[r], h[m]) then m = r end
					if m == i then break end
					h[i], h[m] = h[m], h[i]
					i = m
				end
			end
		end
	end
	table.sort(h, function(a, b) return worse(b, a) end)
	return h
end
ns.PathSyncRanked = ranked   -- (tests)

local function pack(map, kind, tokens, out)
	for i = 1, #tokens, PER_MSG[kind] do
		out[#out + 1] = string.format("P1|%d|%s|%s", map, kind, table.concat(tokens, "", i, math.min(#tokens, i + PER_MSG[kind] - 1)))
	end
end

-- the messages for your own routes on a map ({} when there's nothing)
function ns.PathSyncMessages(map)
	local kit = ns.PathKit
	local m = kit and ns.db and ns.db.paths and ns.db.paths.maps and ns.db.paths.maps[map]
	if not m then return {} end
	local G, J = kit.grid, kit.jump
	local edges, doors = {}, {}
	for _, k in ipairs(ranked(m.e, MAX_EDGES)) do
		local a, b = kit.ends(k)
		local dx, dy = math.floor(b / G) - math.floor(a / G), b % G - a % G
		if math.abs(dx) <= J and math.abs(dy) <= J and a < G * G then
			edges[#edges + 1] = b36(a * 81 + (dx + 4) * 9 + dy + 4, 5) .. b36(math.min(m.e[k], 35), 1)
		end
	end
	for _, c in ipairs(ranked(m.d, MAX_DOORS)) do
		if c >= 0 and c < G * G then doors[#doors + 1] = b36(c, 3) .. b36(math.min(m.d[c], 35), 1) end
	end
	local out = {}
	pack(map, "e", edges, out)
	pack(map, "d", doors, out)
	return out
end

local queue = {}      -- { msg, tries }
local sentSig = {}    -- map -> what was last queued for this group (not the same twice)
local checkAt, lastCheck, lastSend, lastMap = nil, nil, -SEND_GAP, nil
local roster = {}     -- (in memory only: who's in the group, to know when someone joins)

local function reset() queue, sentSig, lastMap = {}, {}, nil end   -- (back in a group or on again: sent afresh)

local function check(t)
	checkAt, lastCheck = nil, t
	local map = curMap()
	if not map then return end
	local msgs = ns.PathSyncMessages(map)
	if #msgs == 0 then return end
	local sig = table.concat(msgs, "\n")
	if sentSig[map] == sig then return end
	sentSig[map] = sig
	queue = {}
	for _, msg in ipairs(msgs) do queue[#queue + 1] = { msg = msg, tries = 0 } end
end

function ns.PathSyncTick(t)
	t = t or now()
	if not (ns.db and on() and grouped()) then
		if #queue > 0 or next(sentSig) or lastMap then reset() end
		return
	end
	local map = curMap()
	if map ~= lastMap then lastMap = map; checkAt = t + SETTLE end
	if not checkAt and lastCheck and t - lastCheck >= RESEND then checkAt = t end
	if fighting() then return end
	if checkAt and t >= checkAt then check(t) end
	local q = queue[1]
	if not q or t - lastSend < SEND_GAP then return end
	lastSend = t
	local send = C_ChatInfo and C_ChatInfo.SendAddonMessage
	if not send then queue = {}; return end
	local ok, r = pcall(send, PREFIX, q.msg, "PARTY")
	-- held back by the game (false, or a result code other than 0): once more later, then let it go
	if ok and (r == false or (type(r) == "number" and r ~= 0)) and q.tries + 1 < TRIES then
		q.tries = q.tries + 1
	else
		table.remove(queue, 1)
	end
end

local function rosterChanged()
	if not grouped() then roster = {}; reset(); return end
	local seen, joined = {}, false
	for i = 1, 4 do
		local u = "party" .. i
		if not UnitExists or UnitExists(u) then
			local n = UnitName and UnitName(u)
			if n then
				seen[n] = true
				if not roster[n] then joined = true end
			end
		end
	end
	roster = seen
	if joined then sentSig = {}; checkAt = now() + SETTLE end   -- someone new: they get your routes here
end

-- ---------------------------------------------------------------- receiving

local peerEdges, peerDoors   -- counts across all maps (worked out when first needed)

local function counts()
	if peerEdges then return end
	peerEdges, peerDoors = 0, 0
	for _, m in pairs(ns.db.paths and ns.db.paths.maps or {}) do
		for _ in pairs(m.pe or {}) do peerEdges = peerEdges + 1 end
		for _ in pairs(m.pd or {}) do peerDoors = peerDoors + 1 end
	end
end

-- too many: the least walked go first, those on other maps before this one's
local function trim(keepMap)
	local all = {}
	for map, m in pairs(ns.db.paths.maps) do
		for k, n in pairs(m.pe or {}) do all[#all + 1] = { m = m, id = map, k = k, n = n, here = map == keepMap } end
	end
	table.sort(all, function(a, b) if a.here ~= b.here then return b.here end return a.n < b.n end)
	local drop = #all - math.floor(KEEP_EDGES * 0.9)
	local maps = {}
	for i = 1, drop do all[i].m.pe[all[i].k] = nil; maps[all[i].id] = true end
	peerEdges = #all - math.max(drop, 0)
	for map in pairs(maps) do if ns.PathChanged then ns.PathChanged(map) end end   -- (their graphs had those)
end

-- the same for ways out (2026-11-22, reviewing the learning: once 2000 were kept no more were ever taken)
local function trimDoors(keepMap)
	local all = {}
	for map, m in pairs(ns.db.paths.maps) do
		for k, n in pairs(m.pd or {}) do all[#all + 1] = { m = m, k = k, n = n, here = map == keepMap } end
	end
	table.sort(all, function(a, b)
		if a.here ~= b.here then return b.here end
		if a.n ~= b.n then return a.n < b.n end
		return a.k < b.k
	end)
	local drop = #all - math.floor(KEEP_DOORS * 0.9)
	for i = 1, drop do all[i].m.pd[all[i].k] = nil end
	peerDoors = #all - math.max(drop, 0)
end

-- a map's ways out full: the least used goes (then the lowest square), so a new one is taken
local function evictDoor(have)
	local worst
	for k, n in pairs(have) do
		if not worst or n < have[worst] or (n == have[worst] and k < worst) then worst = k end
	end
	if worst then have[worst] = nil; peerDoors = peerDoors - 1 end
end

local function size(t) local n = 0; for _ in pairs(t or {}) do n = n + 1 end; return n end

-- "P1|..." from a party member: checked hard (a bad one is dropped whole, never an error)
local function receive(msg, who)
	if #msg > 255 then return end
	local smap, kind, body = msg:match("^P1|(%d%d?%d?%d?%d?%d?)|([ed])|([0-9a-z]+)$")
	local map = tonumber(smap)
	local w = WIDTH[kind]
	if not (map and map >= 1 and w and #body % w == 0 and #body / w <= PER_MSG[kind]) then return end
	if C_Map and C_Map.GetMapInfo then
		local ok, info = pcall(C_Map.GetMapInfo, map)
		if ok and not info then return end   -- no such map
	end
	local kit = ns.PathKit
	if not kit then return end
	local G, J = kit.grid, kit.jump
	local items = {}
	for i = 1, #body, w do
		local v = tonumber(body:sub(i, i + w - 2), 36)
		local n = tonumber(body:sub(i + w - 1, i + w - 1), 36)
		if v and n and n >= 1 then
			if kind == "e" then
				local a, d = math.floor(v / 81), v % 81
				local dx, dy = math.floor(d / 9) - 4, d % 9 - 4
				local ax, ay = math.floor(a / G), a % G
				local bx, by = ax + dx, ay + dy
				if a < G * G and (dx ~= 0 or dy ~= 0) and math.abs(dx) <= J and math.abs(dy) <= J
					and bx >= 0 and by >= 0 and bx < G and by < G then
					items[#items + 1] = { kit.key(a, bx * G + by), n }
				end
			elseif v < G * G then
				items[#items + 1] = { v, n }
			end
		end
	end
	if #items == 0 then return end
	counts()
	local m = ns.db.paths and ns.db.paths.maps and ns.db.paths.maps[map]
	local own = kind == "e" and "e" or "d"
	local field = kind == "e" and "pe" or "pd"
	local have = m and m[field]
	local n = size(have)
	local changed = false
	local mine = added[who or "?"] or {}
	added[who or "?"] = mine
	local slot = map .. kind
	for _, it in ipairs(items) do
		local k, c = it[1], it[2]
		if not (m and m[own] and m[own][k]) then   -- you've walked it yourself: yours will do
			if have and have[k] then
				if c > have[k] then have[k] = c end   -- the most anyone's walked it, not added up (it's sent again)
				m.pt = today()   -- (still being walked: kept; 2026-12-05, the review: it went 14 days after the last new one)
			else
				-- (the sender's cap first: one past it makes no room either; 2026-12-01, the review)
				local capped = (mine[slot] or 0) >= FROM_ONE[kind] or (mine[kind] or 0) >= FROM_ONE_ALL[kind]
				if kind == "d" and not capped then   -- ways out full: room made, the least used going first
					if peerDoors >= KEEP_DOORS then trimDoors(map); n = size(have) end
					if have and n >= KEEP_MAP_DOORS then evictDoor(have); n = size(have) end
				end
				local full = capped or (kind == "e" and n >= KEEP_MAP_EDGES)
				if not full then
					mine[slot], mine[kind] = (mine[slot] or 0) + 1, (mine[kind] or 0) + 1
					m = m or kit.map(map)
					m[field] = m[field] or {}
					have = m[field]
					have[k] = c
					n = n + 1
					changed = true
					m.pt = today()
					if kind == "e" then peerEdges = peerEdges + 1 else peerDoors = peerDoors + 1 end
				end
			end
		end
	end
	if kind == "e" and peerEdges > KEEP_EDGES then trim(map) end
	if changed and ns.PathChanged then ns.PathChanged(map, kind) end
end

function ns.PathSyncReceive(prefix, msg, channel, sender)
	if prefix ~= PREFIX or type(msg) ~= "string" or msg:sub(1, 3) ~= "P1|" then return end
	if channel ~= "PARTY" or not (ns.db and on()) then return end   -- not a whisper from anyone else
	local who = short(sender)
	local mine = ns.PlayerName and short(ns.PlayerName()) or nil
	if not who or who == mine or (UnitName and who == UnitName("player")) then return end
	pcall(receive, msg, who)
end

pcall(function() if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then C_ChatInfo.RegisterAddonMessagePrefix(PREFIX) end end)

local f = CreateFrame("Frame")
for _, e in ipairs({ "CHAT_MSG_ADDON", "GROUP_ROSTER_UPDATE", "PLAYER_LOGIN" }) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function(_, event, ...)
	if not ns.db then return end
	if event == "PLAYER_LOGIN" then pcall(ns.PathSyncExpire); return end
	if event == "CHAT_MSG_ADDON" then return ns.PathSyncReceive(...) end
	rosterChanged()
end)
local acc = 0
f:SetScript("OnUpdate", function(_, dt)
	acc = acc + (dt or 0)
	if acc < 0.5 then return end
	acc = 0
	ns.PathSyncTick()
end)
ns.PathSyncFrame = f   -- (tests)
