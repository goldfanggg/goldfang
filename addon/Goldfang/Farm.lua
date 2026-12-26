-- Farm sessions (2026-12-26, the owner: "do them all"): start one, loot, stop. What it brought and what that is an hour,
-- against your earlier ones and against what Goldfang said the farm pays. One a character, kept in the save file, so a
-- /reload or a relog carries it on; time logged out, away (AFK) and in cities and inns isn't counted. Works without the
-- companion. The page (Your farming) is FarmPage.lua.
-- GoldfangDB.farms[char] = { t = started, last = seen last, secs, coin, n = mobs looted, items = {}, mobs = {}, z = zone,
-- said = { [npc] = copper an hour } }; done: GoldfangDB.farmLog, "t;char;zone;secs;coin;n;npc;said;value;item:count,..."
local _, ns = ...

local STALE = 4 * 3600    -- logged out for longer than this: that session was over
local SHORT = 60          -- stopped sooner than this, with nothing looted: not kept
local KEPT = 60           -- sessions kept
local ITEMS_KEPT = 8      -- (of each: its items worth most)
local since               -- the clock's running since (GetTime), nil while you're away

local function mine() return ns.db and ns.db.farms and ns.db.farms[ns.CharKey()] or nil end
ns.FarmSession = mine

local function settle()
	local s, now = mine(), GetTime()
	if s and since then s.secs = s.secs + math.max(0, now - since); s.last = time() end
	since = s and ns.IsOutInWorld() and now or nil
end

function ns.FarmTime()
	local s = mine()
	return s and s.secs + (since and math.max(0, GetTime() - since) or 0) or 0
end
function ns.FarmAway() return mine() ~= nil and since == nil end

function ns.FarmValue(s)
	local v = s.coin or 0
	for id, q in pairs(s.items or {}) do v = v + q * ns.LootValue(id) end
	return v
end

-- copper an hour, nil under two minutes of it (a first kill's 40g/h is nobody's rate)
function ns.FarmRate(value, secs)
	if secs < 120 then return nil end
	return value * 3600 / secs
end

-- what the companion's farms say a mob pays an hour, kept from its first kill: your own kills change what it says later
local function saidFor(npc)
	local mf = ns.data and ns.data.plan and ns.data.plan.mobFarms and ns.data.plan.mobFarms[ns.PlayerName()]
	for _, k in ipairs({ "measured", "try" }) do
		for _, x in ipairs(mf and mf[k] or {}) do if x.npc == npc then return x.gph end end
	end
end

local function redraw()
	if ns.RefreshDetails then ns.RefreshDetails() end
	if ns.RefreshTracker then ns.RefreshTracker() end
end

function ns.FarmStart()
	if not ns.db or mine() then return end
	ns.db.farms = ns.db.farms or {}
	ns.db.farms[ns.CharKey()] = { t = time(), last = time(), secs = 0, coin = 0, n = 0, items = {}, mobs = {}, said = {},
		z = ns.CurrentZone and ns.CurrentZone() or "" }
	settle()
	ns.Print("Farm session started. The clock stops by itself while you're away, in a city or logged out.")
	redraw()
end

-- a looted window (Activity.lua's row), of any kind: mobs, skins, nodes, fishing
function ns.FarmNote(row)
	local s = mine()
	if not s then return end
	settle()
	s.coin = s.coin + (row.coin or 0)
	if row.z and row.z ~= "" then s.z = row.z end
	for id, q in pairs(row.items or {}) do s.items[id] = (s.items[id] or 0) + q end
	for npc, n in pairs(row.k == "mob" and row.n or {}) do
		if not s.mobs[npc] then s.said[npc] = saidFor(npc) end
		s.mobs[npc], s.n = (s.mobs[npc] or 0) + n, s.n + n
	end
	if ns.DetailsIs and ns.DetailsIs("farming") then ns.RefreshDetails() end
end

-- the mob looted most, how many, and what was said of it
function ns.FarmMain(s)
	local npc, n
	for k, v in pairs(s.mobs or {}) do if not n or v > n or v == n and k < npc then npc, n = k, v end end
	return npc, n, npc and s.said and s.said[npc] or nil
end

local function keep(char, s)
	local list = {}
	for id, q in pairs(s.items) do list[#list + 1] = { id, q, q * ns.LootValue(id) } end
	table.sort(list, function(a, b) if a[3] ~= b[3] then return a[3] > b[3] end return a[1] < b[1] end)
	local items = {}
	for i = 1, math.min(ITEMS_KEPT, #list) do items[i] = list[i][1] .. ":" .. list[i][2] end
	local npc, _, said = ns.FarmMain(s)
	ns.db.farmLog = ns.db.farmLog or {}
	table.insert(ns.db.farmLog, string.format("%d;%s;%s;%d;%d;%d;%d;%d;%d;%s", s.t, char, (s.z or ""):gsub(";", ""), s.secs, s.coin,
		s.n, npc or 0, said or 0, ns.FarmValue(s), table.concat(items, ",")))
	while #ns.db.farmLog > KEPT do table.remove(ns.db.farmLog, 1) end
end

-- the sessions done, newest first: { { t, char, zone, secs, coin, n, npc, said, value, items = { {id, count}, ... } }, ... }
function ns.FarmLog()
	local out = {}
	for i = #(ns.db and ns.db.farmLog or {}), 1, -1 do
		local t, char, zone, secs, coin, n, npc, said, value, rest =
			ns.db.farmLog[i]:match("^(%d+);([^;]*);([^;]*);(%d+);(%d+);(%d+);(%d+);(%d+);(%d+);(.*)$")
		if t then
			local r = { t = tonumber(t), char = char, zone = zone, secs = tonumber(secs), coin = tonumber(coin), n = tonumber(n),
				npc = tonumber(npc), said = tonumber(said), value = tonumber(value), items = {} }
			if r.npc == 0 then r.npc = nil end
			if r.said == 0 then r.said = nil end
			for id, q in rest:gmatch("(%d+):(%d+)") do r.items[#r.items + 1] = { tonumber(id), tonumber(q) } end
			out[#out + 1] = r
		end
	end
	return out
end

-- this character's usual, copper an hour over its sessions before `t` (this zone's when it has any): rate, "here" or nil
function ns.FarmUsual(char, zone, t)
	local v, secs, hv, hs = 0, 0, 0, 0
	for _, r in ipairs(ns.FarmLog()) do
		if r.char == char and (not t or r.t < t) then
			v, secs = v + r.value, secs + r.secs
			if r.zone == zone then hv, hs = hv + r.value, hs + r.secs end
		end
	end
	if hs >= 300 then return hv * 3600 / hs, true end
	if secs >= 300 then return v * 3600 / secs, false end
end

function ns.FarmStop()
	local s = mine()
	if not s then return end
	settle()
	local char = ns.CharKey()
	local value = ns.FarmValue(s)
	ns.db.farms[char], since = nil, nil
	if s.secs < SHORT and s.n == 0 and value == 0 then
		ns.Print("Farm session stopped. Nothing was looted, so it isn't kept.")
	else
		local usual, here = ns.FarmUsual(char, s.z, s.t)
		local rate = ns.FarmRate(value, s.secs)
		keep(char, s)
		ns.Print("Farm session: " .. ns.Money(math.floor(value)) .. " in " .. math.max(1, math.floor(s.secs / 60 + 0.5)) .. " min" ..
			(rate and ", " .. ns.MoneyShort(math.floor(rate)) .. " an hour" or "") ..
			(rate and usual and " (usually " .. ns.MoneyShort(math.floor(usual)) .. (here and " here" or "") .. ")" or "") .. ".")
	end
	redraw()
end

-- the guide box's row while one runs: words, tip
function ns.FarmRow()
	local s = mine()
	if not s then return nil end
	local secs, value = ns.FarmTime(), ns.FarmValue(s)
	local rate = ns.FarmRate(value, secs)
	return string.format("Farming %d min: %s%s", math.floor(secs / 60), ns.UI.PlainShort(math.floor(value)),
		rate and " (" .. ns.UI.PlainShort(math.floor(rate)) .. "/h)" or ""),
		{ "Farm session", "What you've looted since you started, at what it sells for." ..
			(since and "" or " The clock is stopped while you're away or in a city."), "Click: open it, or stop it." }
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "PLAYER_FLAGS_CHANGED", "PLAYER_UPDATE_RESTING", "PLAYER_LOGOUT" }) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function(_, event)
	if not (ns.db and ns.db.farms) then return end
	if event == "PLAYER_LOGIN" then
		since = nil
		for char, s in pairs(ns.db.farms) do
			if type(s) ~= "table" or type(s.items) ~= "table" then ns.db.farms[char] = nil
			elseif time() - (s.last or 0) > STALE then
				if s.n > 0 or ns.FarmValue(s) > 0 then keep(char, s) end
				ns.db.farms[char] = nil
			end
		end
	end
	settle()
end)
