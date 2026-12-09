-- Your real state, kept for the speed check to play (2026-12-06, the owner: "is there a way we can pre-emptively do
-- something to detect that it will stutter?" -> "yes do all three"; the speed check had missed a 13 ms spike that real
-- play had, as its characters carried no quest items). At logout a small picture of where this character is goes into
-- GoldfangDB.replay[character]: the quest log (each quest's id, done or failed, level, title, objectives with their
-- counts), the bags (each item's count, whether it's a quest item, whether it has a use), the settings that change what
-- runs (the guide, its route, dungeon and group quests, the planned dungeon run, what's on show), level, zone, map and
-- spot, and the log's size. Only the latest a character, a few KB; MAX_CHARS characters, none older than KEEP_DAYS.
-- It stays on this PC (nothing shares it): tools/speedcheck.py plays each of the newest in the test client
-- (wowgold.replay), so whatever real play has gets measured before a build ships.
-- (text till logout, compiled then: Speed.lua's ns.SpeedLater; Core.lua's logout runs it)
local _, ns = ...

ns.SpeedLater("replay", [==[
local ns = ...
local R = {}
local addonName = "Goldfang"
local MAX_CHARS, KEEP_DAYS, MAX_GROUP = 8, 60, 200
-- the settings that change what runs (account-wide; plain values only)
local SETTINGS = { "guide", "dungeonQuests", "groupQuests", "arrow", "questTracker", "trackerCollapsed", "routeLines",
	"mapPins", "minimapPins", "guideButtons", "bagsRow", "autoAccept", "autoTurnIn", "partySync", "guideTravel",
	"guideTraining", "learn" }

local secret = ns.Secret
local function plain(v) if type(v) == "string" and not secret(v) then return v end end
local function num(v) if type(v) == "number" and not secret(v) then return v end end

-- the log: a line a quest, "id;flag;level;title;have/need/done:type:text;..." (flag: 1 done, -1 failed, 0; a string a
-- quest: the saved file writes each array entry on a line of its own, numbered, and that doubled the size)
local function clean(s) return ((plain(s) or ""):gsub(";", ",")) end
local function questLog()
	local out = {}
	local read = ns.QuestLogRead or ns.QuestLogEntries
	for _, e in ipairs(read and read() or {}) do
		local id = num(e.id)
		if id then
			local q = { id, e.failed and -1 or e.complete and 1 or 0, num(e.level) or 0, clean(e.title) }
			for _, o in ipairs(e.objectives or {}) do
				q[#q + 1] = string.format("%s/%s/%d:%s:%s", num(o.have) or "", num(o.need) or "", o.done and 1 or 0,
					clean(o.type), clean(o.text))
			end
			out[#out + 1] = table.concat(q, ";")
		end
	end
	return out
end

-- the bags: "id:count:flags,..." a kind of item each (flags: 1 a quest item, 2 it has a use); the free slots
local function bags()
	local C = C_Container
	if not (C and C.GetContainerNumSlots and C.GetContainerItemInfo) then return "", nil end
	local count, flags, order = {}, {}, {}
	local quest = {}   -- (the quest items: Common.lua's look, kept till a bag changes)
	for _, x in ipairs(ns.BagQuestItems and ns.BagQuestItems() or {}) do if x.item then quest[x.item] = true end end
	for bag = 0, 4 do
		for slot = 1, C.GetContainerNumSlots(bag) or 0 do
			local info = C.GetContainerItemInfo(bag, slot)
			local id = info and num(info.itemID)
			if id then
				if not count[id] then
					count[id], order[#order + 1] = 0, id
					local f = 0
					if quest[id] then f = f + 1 end
					if ns.ItemSpell and ns.ItemSpell(id) then f = f + 2 end
					flags[id] = f
				end
				count[id] = count[id] + (num(info.stackCount) or 1)
			end
		end
	end
	local out = {}
	for _, id in ipairs(order) do out[#out + 1] = id .. ":" .. count[id] .. ":" .. flags[id] end
	local free = 0
	if C.GetContainerNumFreeSlots then
		for bag = 0, 4 do free = free + (num((C.GetContainerNumFreeSlots(bag))) or 0) end
	end
	return table.concat(out, ","), free
end

function R.snapshot()
	local db = ns.db
	if not db then return nil end
	local me = ns.PlayerName and ns.PlayerName()
	local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
	local s = { t = time(), v = meta and meta(addonName, "Version") or nil }
	-- (at logout the game can read a level lower: the session's last, as Core.lua's logout does)
	s.level = (ns.session and num(ns.session.lastLevel)) or num(UnitLevel and UnitLevel("player"))
	s.race = UnitRace and plain(select(2, UnitRace("player")))
	s.zone = GetRealZoneText and plain(GetRealZoneText())
	s.map = C_Map and C_Map.GetBestMapForUnit and num(C_Map.GetBestMapForUnit("player"))
	if s.map and C_Map.GetPlayerMapPosition then
		local ok, p = pcall(C_Map.GetPlayerMapPosition, s.map, "player")
		local x, y
		if ok and p then
			if p.GetXY then x, y = p:GetXY() else x, y = p.x, p.y end
		end
		x, y = num(x), num(y)
		if x and y then s.x, s.y = math.floor(x * 1000 + 0.5) / 10, math.floor(y * 1000 + 0.5) / 10 end
	end
	local Q = C_QuestLog
	s.cap = Q and Q.GetMaxNumQuestsCanAccept and num(Q.GetMaxNumQuestsCanAccept())
	s.log = questLog()
	s.bags, s.free = bags()
	local set = {}
	for _, k in ipairs(SETTINGS) do
		local v = db.settings and db.settings[k]
		local t = type(v)
		if t == "boolean" or t == "number" or t == "string" then set[k] = v end
	end
	s.set = set
	if me then
		s.path = db.guidePath and plain(db.guidePath[me])
		s.money = db.guideMoney and db.guideMoney[me]
		s.dungeon = db.dungeonPlan and db.dungeonPlan[me]
		-- (the runs that are over with hand-ins left, Dungeons.lua's ns.DungeonRunOver: their ids)
		local left = type(db.dungeonLeft) == "table" and db.dungeonLeft[me]
		if type(left) == "table" then
			local ids = {}
			for id, on in pairs(left) do if num(id) and on then ids[#ids + 1] = id end end
			table.sort(ids)
			if #ids > 0 then s.dungeonLeft = ids end
		end
	end
	if type(db.groupChoice) == "table" then
		local g, n = {}, 0
		for q, v in pairs(db.groupChoice) do
			if n >= MAX_GROUP then break end
			if type(q) == "number" and type(v) == "string" then g[q], n = v, n + 1 end
		end
		s.group = g
	end
	return s
end

-- kept: the latest a character, the newest MAX_CHARS, none older than KEEP_DAYS
function R.save()
	local db = ns.db
	if not db or not ns.CharKey then return end
	local s = R.snapshot()
	if not s then return end
	db.replay = type(db.replay) == "table" and db.replay or {}
	db.replay[ns.CharKey()] = s
	local keys, cutoff = {}, time() - KEEP_DAYS * 86400
	for k, r in pairs(db.replay) do
		if type(r) ~= "table" or (r.t or 0) < cutoff then db.replay[k] = nil else keys[#keys + 1] = k end
	end
	table.sort(keys, function(a, b) return (db.replay[a].t or 0) > (db.replay[b].t or 0) end)
	for i = MAX_CHARS + 1, #keys do db.replay[keys[i]] = nil end
end
return R
]==])

-- Goldfang's frames end here (Speed.lua: Goldfang's last file; keep it last in Goldfang.toc)
ns.SpeedPart("wrap").mark("Goldfang end")
