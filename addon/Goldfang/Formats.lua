-- Which of the companion's files this addon can read (2026-12-07, the owner approved: Goldfang also comes from
-- CurseForge, so the addon and the companion can be at different versions). Each file the companion writes carries
-- its kind's data format and the companion's version as its first line (ns.dataFormat[kind], ns.dataBy[kind]; a file
-- without them is format 1, from a companion before 2026-12-07). Loaded before them (Goldfang.toc).
--   Data.lua, Prices.lua, Status.lua: one this addon can't read is dropped (Pack.lua's ns.RulesetSet as it loads,
--     ns.CheckDataFormats at the top of Core.lua for the rest), as if the companion hadn't run.
--   Quests.lua and Goldfang_Guide's GuideData.lua: QuestsShipped.lua and GuideDataShipped.lua load right after them,
--     with the quest data and route this version came with. They step aside (ns.UseCompanionQuests,
--     ns.UseCompanionGuide) when the companion's can be read and isn't older; else they're the data. No companion
--     writes those names, so an older one can't overwrite them, and the player always has this version's data.
-- One line in game says when the two don't match (ns.DataMismatch: the Next box, Details > Today, /gf check).
local addonName, ns = ...

-- The data formats this version reads, lowest to highest, per kind of file the companion writes. wowgold/dataformat.py
-- reads this table from the installed addon before it writes anything: keep its shape, one kind a line. When the
-- companion's format for a kind goes up (dataformat.FORMAT), raise the highest here in the same change, and keep the
-- lowest where it is for a while, so an older companion's files still load.
ns.DATA_READS = {
	data = { 1, 1 },     -- Data.lua
	prices = { 1, 1 },   -- Prices.lua
	quests = { 1, 1 },   -- Quests.lua
	guide = { 1, 1 },    -- Goldfang_Guide/GuideData.lua
	status = { 1, 1 },   -- Status.lua
}

local rejected = {}   -- kind -> "old" (made for an older addon than this) | "new" (for a newer one)
local memo, memoKey = nil, nil   -- (ns.DataMismatch's, worked out again after a check)
local function check(kind)
	local r = ns.DATA_READS[kind]
	local f = tonumber(ns.dataFormat and ns.dataFormat[kind]) or 1
	rejected[kind] = (r and f < r[1] and "old") or (r and f > r[2] and "new") or nil
	memoKey = nil
	return rejected[kind] == nil
end
-- the companion's file of this kind can't be read here (and is noted for ns.DataMismatch)
function ns.DataRejected(kind)
	return not check(kind)
end

-- "0.29.46" -> { 0, 29, 46, 0 }; nil when it has no digit (a test client's "dry")
local function vt(v)
	if type(v) ~= "string" or not v:find("%d") then return nil end
	local out = {}
	for part in (v .. "."):gmatch("([^.]*)%.") do out[#out + 1] = tonumber((part:gsub("%D", ""))) or 0 end
	while #out < 4 do out[#out + 1] = 0 end
	return out
end
local function newer(a, b)   -- a later than b (either unreadable: no)
	local x, y = vt(a), vt(b)
	if not (x and y) then return false end
	for i = 1, math.max(#x, #y) do
		local p, q = x[i] or 0, y[i] or 0
		if p ~= q then return p > q end
	end
	return false
end
ns.VersionNewer = newer

-- QuestsShipped.lua's first line: keep the companion's Quests.lua (true) or use this version's own (false: ns.qdb
-- cleared, and the shipped file goes on to build it). shippedBy: the version the shipped data is from, nil when the
-- file is the source's placeholder (no data of its own: a readable companion file is always better than none)
function ns.UseCompanionQuests(shippedBy)
	local has = ns.qdb ~= nil
	local ok = not has or check("quests")
	local by = ns.dataBy and ns.dataBy.quests
	if has and ok and not (shippedBy and (not by or newer(shippedBy, by))) then
		ns.qdbFrom = "companion"
		return true
	end
	if has and ok then ns.qdbOlder = by or "?" end   -- (an older companion's: this version's own instead)
	ns.qdb, ns.qdbAt = nil, nil
	ns.qdbFrom = shippedBy and "shipped" or nil
	return false
end

-- GuideDataShipped.lua's first line: keep the companion's GuideData.lua (true) when Goldfang's quest data is the
-- companion's too, from the same run, and this version reads its format; else the shipped guide part goes in
function ns.UseCompanionGuide()
	local ok = check("guide")
	return ns.qdbFrom == "companion" and ok and ns.qdbGuideAt ~= nil and ns.qdbGuideAt == ns.qdbAt
end

-- at the top of Core.lua, once the companion's files have loaded: the ones this version can't read dropped (Data.lua
-- and Prices.lua written as one ruleset's plain table; a ruleset set's were refused as they loaded)
function ns.CheckDataFormats()
	if not check("data") then ns.data = nil end
	if not check("prices") then
		ns.prices, ns.pricesAt, ns.pricesSource, ns.pricesFeed, ns.pricesHouse = {}, nil, nil, nil, nil
		ns.postRules, ns.postRuleNames = {}, nil
	end
	if not check("status") then ns.status = nil end
end

local FILES = { data = "Data.lua", prices = "Prices.lua", quests = "Quests.lua", guide = "GuideData.lua", status = "Status.lua" }
local OLDER = "Your companion is older than the addon: open it to update."
local NEWER = "The addon is older than your companion: update it (CurseForge or the companion)."
ns.MISMATCH_OLDER, ns.MISMATCH_NEWER = OLDER, NEWER   -- (tests)

-- One line when the companion and this addon aren't the same version, or a file of the companion's couldn't be read:
-- text, its tooltip lines, "old" (the companion is older) | "new" (it's newer); nil when they match or there's no
-- companion. The companion's version is the one its Status.lua names (it says it again as it updates itself or the
-- addon), not the data files', which wait for its next hourly run.
function ns.DataMismatch()
	local st = type(ns.status) == "table" and ns.status or nil
	if memoKey == (st or false) and memo then
		if memo[1] then return memo[1], memo[2], memo[3] end
		return nil
	end
	local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
	local av = meta and meta(addonName, "Version") or nil
	local cv = st and type(st.companion) == "string" and st.companion or nil
	local old, new = false, false
	if newer(av, cv) then old = true elseif newer(cv, av) then new = true end
	local bad = {}
	for kind, why in pairs(rejected) do
		if why == "old" then old = true else new = true end
		bad[#bad + 1] = FILES[kind] or kind
	end
	table.sort(bad)
	local text, tip, side = nil, {}, nil
	if old or new then
		side = old and "old" or "new"
		text = old and OLDER or NEWER
		tip[1] = string.format("Companion %s, addon %s.", cv or "(an older version)", av or "?")
		if old then
			tip[#tip + 1] = "Opening the companion lets it update itself (or click Check for updates in its window)."
			if ns.qdbFrom == "shipped" then
				tip[#tip + 1] = "Until then, your quests and leveling route are the ones that came with the addon."
			end
		else
			tip[#tip + 1] = "Until then, the companion leaves the addon's own quests and leveling route in place."
		end
		if #bad > 0 then
			tip[#tip + 1] = "Not read (made for " .. (old and "an older" or "a newer") .. " version): " .. table.concat(bad, ", ") .. "."
		end
	end
	memo, memoKey = { text, tip, side }, (st or false)
	if not text then return nil end
	return text, tip, side
end
