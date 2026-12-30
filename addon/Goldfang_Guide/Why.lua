-- /gf why: what the guide was thinking, saved (2026-12-02, the owner: "do the security items then the /gf why snapshot").
-- A screenshot shows what the guide said; this keeps what it said it from: where you were, your level, your quest log
-- with each objective's count, every quest you've done, your guide settings and skips, and the guide's next steps with
-- why each is there. On the owner's PC a private tool (tools/why.py) plays that moment again in the play-through and
-- shows what the guide decides and why, so a fix can be checked against the moment itself (the Vrang Wildgore case,
-- 2026-12-02, had to be worked out from the route alone: the quest log isn't kept anywhere).
-- Kept in your saved file only (GoldfangDB.why, the last KEEP), never sent anywhere; written to disk when you /reload or
-- log out, as the game writes saved files.
-- Compiled when it's first typed (ns.LaterFile): 2026-12-27, the memory budget
local _, core = ...
core.LaterFile("Why", "GuideWhy", [==[
local _, ns = ...

local KEEP = 5
local STEPS = 8

local function str(v) return v ~= nil and tostring(v) or nil end

-- every quest on the routes you've done, as "id,id,..." (the game asked quest by quest; the quest data's table is packed
-- and can't be walked, so the ids come from the routes' steps, every one of them)
local function doneQuests()
	local f = C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted
	if not (f and ns.qdb and type(ns.qdb.steps) == "table") then return "" end
	local seen, ids = {}, {}
	for _, route in pairs(ns.qdb.steps) do
		if type(route) == "string" then
			for tok in route:gmatch("%S+") do
				if tok:match("^[acts][%d+|]+$") then
					for n in tok:gmatch("%d+") do
						local id = tonumber(n)
						if id and not seen[id] then
							seen[id] = true
							local ok, yes = pcall(f, id)
							if ok and yes then ids[#ids + 1] = id end
						end
					end
				end
			end
		end
	end
	table.sort(ids)
	return table.concat(ids, ",")
end

local function copyScalars(t)
	local out = {}
	for k, v in pairs(t or {}) do
		local tv = type(v)
		if (type(k) == "string" or type(k) == "number") and (tv == "string" or tv == "number" or tv == "boolean") then
			out[k] = v
		end
	end
	return out
end

function ns.GuideWhy()
	if not ns.db then return nil end
	local meta = C_AddOns and C_AddOns.GetAddOnMetadata
	local s = { t = time and time() or 0, v = meta and meta("Goldfang", "Version") or nil }
	s.char = ns.CharKey and ns.CharKey() or nil
	s.me = ns.PlayerName and ns.PlayerName() or nil   -- (the guide's own lists are kept by this name)
	s.level = UnitLevel and UnitLevel("player") or nil
	s.xp, s.xpmax = UnitXP and UnitXP("player") or nil, UnitXPMax and UnitXPMax("player") or nil
	if issecretvalue and (issecretvalue(s.xp) or issecretvalue(s.xpmax)) then s.xp, s.xpmax = nil, nil end
	-- (not "UnitRace and UnitRace(...)": an "and" keeps only the first of what it returns, the race's name)
	local race, cls
	if UnitRace then race = select(2, UnitRace("player")) end
	if UnitClass then cls = select(2, UnitClass("player")) end
	s.race, s.class = str(race), str(cls)
	s.faction = UnitFactionGroup and str(UnitFactionGroup("player")) or nil
	s.map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player") or nil
	local pos = s.map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(s.map, "player")
	if pos then
		local ok, x, y = pcall(pos.GetXY, pos)
		if ok and type(x) == "number" then s.x, s.y = x * 100, y * 100 end
	end
	s.zone = GetRealZoneText and str(GetRealZoneText()) or nil
	s.indoors = IsIndoors and IsIndoors() or nil
	-- your quest log, each objective's text and whether it's done
	s.log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local objs = {}
		for _, o in ipairs(e.objectives or {}) do objs[#objs + 1] = { text = str(o.text), done = o.done and true or nil } end
		s.log[#s.log + 1] = { id = e.id, title = str(e.title), complete = e.complete and true or nil, objs = objs }
	end
	s.done = doneQuests()
	-- the guide's settings, skips and answers
	s.settings = copyScalars(ns.db.settings)
	s.path = ns.GuidePath and str(ns.GuidePath()) or nil
	local me = ns.PlayerName and ns.PlayerName() or "?"
	s.skips = copyScalars(ns.db.guideSkip and ns.db.guideSkip[me])
	s.groupChoice = copyScalars(ns.db.groupChoice)
	s.leftOut = copyScalars(ns.db.guideLeftOut and ns.db.guideLeftOut.out)
	-- your flight paths and where your hearthstone's set (Travel.lua's store), and the spells still to train: the
	-- guide's flight-path and trainer steps go by them
	local tr = ns.db.travel and ns.db.travel[me]
	if type(tr) == "table" then
		s.travel = { fp = copyScalars(tr.fp), nodes = copyScalars(tr.nodes), home = type(tr.home) == "table" and copyScalars(tr.home) or nil }
	end
	s.train = {}
	local okt, miss = pcall(function() return ns.TrainMissing and ns.TrainMissing(s.level or 1) end)
	for _, m in ipairs(okt and type(miss) == "table" and miss or {}) do
		s.train[#s.train + 1] = { id = m.id, level = m.level, cost = m.cost }
	end
	s.trainKnown = not (okt and miss == nil)   -- (false: the guide had no training list to go by)
	-- what the guide showed, and why
	s.steps = {}
	local ok, steps = pcall(ns.GuideSteps, STEPS)
	for _, st in ipairs(ok and type(steps) == "table" and steps or {}) do
		local w = st.where
		s.steps[#s.steps + 1] = { k = st.st and str(st.st.k), q = st.st and st.st.q, title = str(st.title), sub = str(st.sub),
			why = str(st.why), area = w and w.area, x = w and w.x, y = w and w.y }
	end
	s.held = {}
	local okh, held = pcall(function() return ns.GuideHeld and ns.GuideHeld(true) end)
	for _, h in ipairs(okh and type(held) == "table" and held or {}) do
		s.held[#s.held + 1] = { q = h.st and h.st.q, k = h.st and str(h.st.k), lift = h.lift }
	end
	ns.db.why = ns.db.why or {}
	table.insert(ns.db.why, s)
	while #ns.db.why > KEEP do table.remove(ns.db.why, 1) end
	if ns.Print then
		ns.Print(string.format("Saved what the guide was thinking (%d step%s, %d quest%s in your log). It's written when you "
			.. "/reload or log out; it stays on your PC.", #s.steps, #s.steps == 1 and "" or "s", #s.log, #s.log == 1 and "" or "s"))
	end
	return s
end
]==])
