-- XP pace (release plan 8c, 2026-11-17): XP per hour over your last hour played, the time to your next level at that
-- pace, and how long each level took (time logged in at that level). A line in the Next box, /gf xp for the splits.
-- Read-only: it reads your XP and level, nothing else.
local _, ns = ...

local WINDOW = 3600   -- seconds: XP per hour over the last hour you played
local samples = {}    -- { {t = GetTime(), xp = XP gained so far this session}, ... }
local gained, lastLevel, lastXP, lastMax = 0, nil, nil, nil

local function pace()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.pace = ns.db.pace or {}
	ns.db.pace[me] = ns.db.pace[me] or { splits = {} }
	return ns.db.pace[me]
end

local function now() return GetTime and GetTime() or 0 end

-- XP gained since the last look (across a level-up too)
local function note()
	local lvl, xp, max = UnitLevel and UnitLevel("player"), UnitXP and UnitXP("player"), UnitXPMax and UnitXPMax("player")
	if type(xp) ~= "number" or type(lvl) ~= "number" then return end
	if lastLevel then
		if lvl == lastLevel then
			gained = gained + math.max(0, xp - lastXP)
		elseif lvl > lastLevel then
			gained = gained + math.max(0, (lastMax or lastXP) - lastXP) + xp
		end
	end
	lastLevel, lastXP, lastMax = lvl, xp, max
	samples[#samples + 1] = { t = now(), xp = gained }
	while #samples > 2 and samples[2].t < now() - WINDOW do table.remove(samples, 1) end   -- (keeps one before the hour)
end

-- XP per hour now (over the last hour, at least 5 minutes of it), or nil
function ns.XPPerHour()
	if #samples < 2 then return nil end
	local a, b = samples[1], samples[#samples]
	local secs = math.max(now() - a.t, b.t - a.t)
	if secs < 300 then return nil end
	return (b.xp - a.xp) / secs * 3600
end

local function hm(secs)
	secs = math.floor((secs or 0) + 0.5)
	local h, m = math.floor(secs / 3600), math.floor(secs % 3600 / 60)
	return h > 0 and string.format("%d h %02d m", h, m) or string.format("%d m", m)
end
ns.HoursMinutes = hm
function ns.LevelTime(lvl) return pace().splits[lvl] end   -- (time logged in at a level you've left: Fun.lua's level line)

-- "XP 5.4k/h · 31 in 1 h 10 m · 30 took 2 h 05 m", or nil until there's a pace to tell
function ns.PaceLine()
	if not ns.db then return nil end
	local lvl = UnitLevel and UnitLevel("player") or 1
	if lvl >= 60 then return nil end
	local rate = ns.XPPerHour()
	if not rate or rate <= 0 then return nil end
	local left = (UnitXPMax and UnitXPMax("player") or 0) - (UnitXP and UnitXP("player") or 0)
	local p = pace()
	local last = p.splits[lvl - 1]
	return string.format("XP %s/h · %d in %s%s", rate >= 1000 and string.format("%.1fk", rate / 1000) or tostring(math.floor(rate)),
		lvl + 1, hm(left / rate * 3600), last and (" · " .. (lvl - 1) .. " took " .. hm(last)) or "")
end

-- /gf xp: the pace and the levels so far
function ns.PaceReport()
	if not (ns.db and ns.Print) then return end
	local p = pace()
	ns.Print(ns.PaceLine() or "XP pace: play a few minutes first.")
	local lvl = UnitLevel and UnitLevel("player") or 1
	local out = {}
	for l = math.max(1, lvl - 10), lvl - 1 do
		if p.splits[l] then out[#out + 1] = l .. ": " .. hm(p.splits[l]) end
	end
	if #out > 0 then ns.Print("Time per level: " .. table.concat(out, ", ")) end
	ns.Print("At " .. lvl .. " so far: " .. hm(p.secs or 0))
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "PLAYER_XP_UPDATE", "PLAYER_LEVEL_UP" }) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function(_, event, newLevel)
	if not ns.db then return end
	local p = pace()
	if event == "PLAYER_LEVEL_UP" then   -- the split: time logged in at the level you've just left
		local was = (type(newLevel) == "number" and newLevel - 1) or ((UnitLevel and UnitLevel("player") or 1) - 1)
		if p.level == was and (p.secs or 0) > 0 then p.splits[was] = p.secs end
		p.level, p.secs = was + 1, 0
	end
	if event == "PLAYER_LOGIN" then
		local lvl = UnitLevel and UnitLevel("player") or 1
		if p.level ~= lvl then p.level, p.secs = lvl, 0 end   -- (levelled elsewhere, or the first time)
	end
	note()
end)
-- time logged in at this level (frame time, so being offline doesn't count)
local acc = 0
f:SetScript("OnUpdate", function(_, elapsed)
	acc = acc + (elapsed or 0)
	if acc < 5 or not ns.db then return end
	local p = pace()
	p.secs = (p.secs or 0) + acc
	acc = 0
end)
