-- XP pace (release plan 8c, 2026-11-17): XP per hour over your last hour played, the time to your next level at that
-- pace, and how long each level took (time logged in at that level). A line in the Next box, /gf xp for the splits.
-- Read-only: it reads your XP and level, nothing else.
local _, ns = ...

local WINDOW = 3600   -- seconds: XP per hour over the last hour you played
local samples = {}    -- { {t = GetTime(), xp = XP gained so far this session}, ... }
local gained, lastLevel, lastXP, lastMax = 0, nil, nil, nil

-- XP to go from each level to the next, 1 to 59 (Classic's: wowgold.advisor.XP_TO_NEXT, checked against Forever's own
-- at 1, 6, 11 and 26). Your usual time for a level is your other levels' pace scaled by it
local XP_TO_NEXT = {
	400, 900, 1400, 2100, 2800, 3600, 4500, 5400, 6500, 7600,
	8800, 10100, 11400, 12900, 14400, 16000, 17700, 19400, 21300, 23200,
	25200, 27300, 29400, 31700, 34000, 36400, 38900, 41400, 44300, 47400,
	50800, 54500, 58600, 62800, 67100, 71600, 76100, 80800, 85700, 90700,
	95800, 101000, 106300, 111800, 117500, 123200, 129100, 135100, 141200, 147500,
	153900, 160400, 167100, 173900, 180800, 187900, 195000, 202300, 209800,
}
ns.XP_TO_NEXT = XP_TO_NEXT

-- p.whole[level]: that split is a whole level, begun at a level-up (2026-12-15). p.up: the level you're on began at one.
-- Splits from before: all whole but each character's lowest, the one that may have begun part-way (at install, or
-- after leveling elsewhere)
local function wholeOf(p)
	if type(p.whole) == "table" then return p.whole end
	p.whole = {}
	local low
	for l in pairs(p.splits or {}) do if type(l) == "number" and (not low or l < low) then low = l end end
	for l in pairs(p.splits or {}) do if type(l) == "number" and l ~= low then p.whole[l] = true end end
	if p.level and (p.splits or {})[p.level - 1] then p.up = true end
	return p.whole
end

local function pace()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.pace = ns.db.pace or {}
	ns.db.pace[me] = ns.db.pace[me] or { splits = {}, whole = {} }
	local p = ns.db.pace[me]
	wholeOf(p)
	return p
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
-- time logged in at a level you've left (Fun.lua's level line), and whether it was a whole level
function ns.LevelTime(lvl)
	local p = pace()
	return p.splits[lvl], p.whole[lvl] == true
end

-- your usual time for level `lvl`: the median of your whole levels in the same ten (on all your characters, this one's
-- `lvl` left out), each as seconds per XP, times the XP `lvl` takes. USUAL_MIN of them or nil; under USUAL_SHORT
-- seconds isn't a level played. Returns usual seconds, the ten's first and last level, and the quickest seconds per XP
local USUAL_MIN, USUAL_SHORT = 3, 60
function ns.LevelUsual(lvl)
	local need = XP_TO_NEXT[lvl]
	if not (ns.db and need) then return nil end
	local band, mine = math.floor(lvl / 10), ns.PlayerName and ns.PlayerName() or "?"
	local rates = {}
	for who, p in pairs(ns.db.pace or {}) do
		if type(p) == "table" and type(p.splits) == "table" then
			local whole = wholeOf(p)
			for l, secs in pairs(p.splits) do
				if type(l) == "number" and math.floor(l / 10) == band and XP_TO_NEXT[l] and whole[l] and type(secs) == "number"
					and secs >= USUAL_SHORT and not (who == mine and l == lvl) then
					rates[#rates + 1] = secs / XP_TO_NEXT[l]
				end
			end
		end
	end
	if #rates < USUAL_MIN then return nil end
	table.sort(rates)
	local n = #rates
	local mid = n % 2 == 1 and rates[(n + 1) / 2] or (rates[n / 2] + rates[n / 2 + 1]) / 2
	return mid * need, math.max(1, band * 10), math.min(59, band * 10 + 9), rates[1]
end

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

-- the same as a tooltip's section (UI.TipLines): { {head}, {l, r}, ... } or nil
function ns.PaceRows()
	if not ns.db then return nil end
	local lvl = UnitLevel and UnitLevel("player") or 1
	if lvl >= 60 then return nil end
	local rate = ns.XPPerHour()
	if not rate or rate <= 0 then return nil end
	local left = (UnitXPMax and UnitXPMax("player") or 0) - (UnitXP and UnitXP("player") or 0)
	local last = pace().splits[lvl - 1]
	local rows = { { head = "Your pace" },
		{ l = "XP an hour", r = rate >= 1000 and string.format("%.1fk", rate / 1000) or tostring(math.floor(rate)) },
		{ l = string.format("Level %d in", lvl + 1), r = hm(left / rate * 3600) } }
	if last then rows[#rows + 1] = { l = string.format("Level %d took", lvl - 1), r = hm(last) } end
	return rows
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
		if p.level == was and (p.secs or 0) > 0 then
			p.splits[was] = p.secs
			p.whole[was] = p.up or nil
		end
		p.level, p.secs, p.up = was + 1, 0, true
	end
	if event == "PLAYER_LOGIN" then
		local lvl = UnitLevel and UnitLevel("player") or 1
		if p.level ~= lvl then p.level, p.secs, p.up = lvl, 0, nil end   -- (levelled elsewhere, or the first time)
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
