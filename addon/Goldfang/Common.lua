-- What the gold side and the levelling guide both use (2026-11-29, the owner: split Goldfang in two, "Some users may not
-- want the leveling guide but want all the gold info"; "go with the two part split"). Goldfang works without the
-- Goldfang Guide addon: where you are on the map, how far things are, your bags and gear, Mount money and its targets,
-- and the map sizes the companion measures with. The guide (Goldfang_Guide, its own folder) uses them too.
local _, ns = ...

local secret = ns.Secret

-- the guide's own functions stand in for these when it's loaded (Goldfang_Guide's Guide.lua sets ns.HasGuide)
ns.HasGuide = false
function ns.GuideOn() return false end

-- ---------------------------------------------------------------- a frame's work
-- Goldfang's big jobs share a frame (2026-12-07, Details > Speed in game and the speed check: the guide's pass, its share
-- of a frame, landed in the same frame as the map pins' rebuild or the Next box's redraw, ~10 ms together): each notes
-- what it took (ns.FrameNote, ms), and the next one in the same frame takes less or waits for the next frame
-- (ns.FrameUsed). A frame is the game's moment: GetTime() is the same all through one
local frameAt, frameUsed = nil, 0
function ns.FrameUsed()
	local now = GetTime and GetTime() or 0
	if now ~= frameAt then return 0 end
	return frameUsed
end
function ns.FrameNote(ms)
	local now = GetTime and GetTime() or 0
	if now ~= frameAt then frameAt, frameUsed = now, 0 end
	frameUsed = frameUsed + (ms or 0)
end
-- a big job that waited for a frame claims the next one, and the guide's pass leaves that frame to it (ns.FrameClaimed;
-- 2026-12-07, the speed check's stress run: the map pins waited out a long pass's frames, then rebuilt on top of its
-- share anyway, ~8 ms). A claim is for the first frame after the one it was made in, then it's gone
local claimMade, claimFor
function ns.FrameClaim()
	claimMade, claimFor = GetTime and GetTime() or 0, nil
end
function ns.FrameClaimed()
	if not claimMade then return false end
	local now = GetTime and GetTime() or 0
	if now == claimMade then return false end
	if claimFor == nil then claimFor = now end
	if now == claimFor then return true end
	claimMade, claimFor = nil, nil
	return false
end
-- a bag slot's item as C_Container.GetContainerItemInfo has it (nil: empty), kept for the moment (ns.KeptKey) till a bag
-- or a lock changes: the Next box's redraw went through your bags several times over (the restock line's free slots,
-- grays and food, the least worth stack, what's for the AH, the gold plan's sell list), a call and a new table a slot
-- each time; 2026-12-07, Details > Speed's "Next box". Not kept before the first frame (a test calling straight in).
-- Read only: the same table goes to every caller (selling, mailing and posting read the game's own)
local slotKept, slotKK, slotGen, slotAt = {}, nil, 0, -1
if CreateFrame then
	local bf = CreateFrame("Frame")
	-- (and a quest taken, handed in or dropped: a quest item's "isActive" changes with no bag event; ns.BagQuestItems)
	for _, e in ipairs({ "BAG_UPDATE", "BAG_UPDATE_DELAYED", "ITEM_LOCK_CHANGED", "QUEST_ACCEPTED", "QUEST_REMOVED",
		"QUEST_TURNED_IN" }) do pcall(bf.RegisterEvent, bf, e) end
	bf:SetScript("OnEvent", function() slotGen = slotGen + 1 end)
end
function ns.BagSlot(bag, slot)
	local f = C_Container and C_Container.GetContainerItemInfo
	if not f then return nil end
	local kk = ns.keptKey
	if not kk then return f(bag, slot) end
	if kk ~= slotKK or slotGen ~= slotAt then slotKept, slotKK, slotAt = {}, kk, slotGen end
	local k = bag * 1000 + slot
	local v = slotKept[k]
	if v == nil then
		v = f(bag, slot) or false
		slotKept[k] = v
	end
	return v or nil
end
-- the quest items in your bags as the game has them (C_Container.GetContainerItemQuestInfo): a slot each that holds a
-- quest item or one that starts a quest, { bag, slot, item, q (the quest it starts), active (that quest's taken),
-- questItem }. Looked at again only when a bag changes or a quest is taken, handed in or dropped (2026-12-08: the guide's
-- pass asked the game about every slot every pass; the speed note, /gf check and the replay each had their own look).
-- Not kept before the first frame (a test calling straight in). Read only: the same table goes to every caller
local bagQ, bagQAt = nil, -1
function ns.BagQuestItems()
	local C = C_Container
	if not (C and C.GetContainerNumSlots and C.GetContainerItemQuestInfo) then return {} end
	if bagQ and bagQAt == slotGen and ns.keptKey then return bagQ end
	local out, getID = {}, C.GetContainerItemID
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, C.GetContainerNumSlots(bag) or 0 do
			local info = C.GetContainerItemQuestInfo(bag, slot)
			if info and (info.isQuestItem or info.questID) then
				local id = getID and getID(bag, slot)
				if not id then local c = ns.BagSlot(bag, slot); id = c and c.itemID end
				out[#out + 1] = { bag = bag, slot = slot, item = id, q = info.questID,
					active = info.isActive, questItem = info.isQuestItem }
			end
		end
	end
	bagQ, bagQAt = out, slotGen
	return out
end

-- fn(...) with its time noted (no clock: as it is)
local clock = debugprofilestop
function ns.FrameTimed(fn, ...)
	if not clock then return fn(...) end
	local t0 = clock()
	local a, b = fn(...)
	ns.FrameNote(clock() - t0)
	return a, b
end

-- ---------------------------------------------------------------- where things are

-- world position of a map point (x, y in 0-1): continent, north, west (yards)
-- a map's world corners, from the game once (its (0, 0) and (1, 1)): a UI map is a rectangle on its continent, world x
-- running north with the map's y and world y west with its x, so any point on it is a sum, not a call. 2026-12-04, the
-- owner's profiler: the nearest vendor, inn or repairer was looked for among every spawn, two calls and a vector each.
-- (kept with the game's function they came from: a test that swaps it gets new corners)
local corners = {}
local function cornersOf(mapID)
	local fn = C_Map and C_Map.GetWorldPosFromMapPos
	local c = corners[mapID]
	if c and c.fn == fn then return c.ok and c or nil end
	c = { fn = fn }
	if fn and CreateVector2D then
		local ca, a = fn(mapID, CreateVector2D(0, 0))
		local _, b = fn(mapID, CreateVector2D(1, 1))
		if ca and a and b and a.x ~= b.x and a.y ~= b.y then
			c.ok, c.cont, c.an, c.aw, c.bn, c.bw = true, ca, a.x, a.y, b.x, b.y
		end
	end
	corners[mapID] = c
	return c.ok and c or nil
end
local function world(mapID, x, y)
	if not (C_Map and C_Map.GetWorldPosFromMapPos and CreateVector2D) then return nil end
	local c = mapID and cornersOf(mapID)
	if c then return c.cont, c.an + (c.bn - c.an) * y, c.aw + (c.bw - c.aw) * x end
	local cont, pos = C_Map.GetWorldPosFromMapPos(mapID, CreateVector2D(x, y))
	if cont and pos then return cont, pos.x, pos.y end
end
ns.WorldOf = world
-- (the play-through gives its maps their places after login: the corners and the services' places kept till then go)
function ns.WorldReset()
	corners = {}
	if ns.ServicePlacesReset then ns.ServicePlacesReset() end
end

-- a point's continent and world position ({area, x, y} or {map, x, y}); nil if the game can't place it
function ns.WorldPos(t)
	local tmap = t and (t.map or (ns.qdb and ns.qdb.maps and ns.qdb.maps[t.area]))
	if not tmap then return nil end
	return world(tmap, t.x / 100, t.y / 100)
end

-- a world point on a UI map: x, y in percent, or nil (another continent, or off the map by more than margin, a share of
-- its size). A map's world corners are kept once asked for (2026-12-03, the owner: the map's route line "sometimes its
-- just pieces or not at all": a city and its zone are two maps, and each drew only its own steps)
function ns.MapPosOfWorld(mapID, cont, wn, ww, margin)
	if not (mapID and cont and wn and ww) then return nil end
	local c = cornersOf(mapID)
	if not c or c.cont ~= cont then return nil end
	-- (world x runs north, world y west: the map's x is the west span, its y the north span)
	local x, y = (ww - c.aw) / (c.bw - c.aw), (wn - c.an) / (c.bn - c.an)
	margin = margin or 0
	if x < -margin or x > 1 + margin or y < -margin or y > 1 + margin then return nil end
	return x * 100, y * 100
end

-- your continent and world position
function ns.PlayerWorld()
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if not pos then return nil end
	return world(mapID, pos:GetXY())
end

-- yards between two points on one continent (nil across continents or off the map)
-- a spell's name by its id, nil when the game won't say (2026-12-01 in game: Forever's GetSpellInfo gives nothing,
-- "/dump GetSpellInfo(2687)" printed no value, so the class trainer was never recognised and no trainer list was kept;
-- the newer C_Spell calls first, the old one last)
function ns.SpellName(id)
	id = tonumber(id)
	if not id then return nil end
	if C_Spell and C_Spell.GetSpellName then
		local ok, n = pcall(C_Spell.GetSpellName, id)
		if ok and type(n) == "string" and n ~= "" then return n end
	end
	if C_Spell and C_Spell.GetSpellInfo then
		local ok, i = pcall(C_Spell.GetSpellInfo, id)
		if ok and type(i) == "table" and type(i.name) == "string" and i.name ~= "" then return i.name end
	end
	return nil
end

function ns.YardsBetween(a, b)
	if not (a and b) then return nil end
	local ca, na, wa = ns.WorldPos(a)
	local cb, nb, wb = ns.WorldPos(b)
	if not (ca and cb) or ca ~= cb then return nil end
	return math.sqrt((na - nb) ^ 2 + (wa - wb) ^ 2)
end

-- "120 yd", "2,450 yd" (the guide, travel, services and the Next box say distances the same way)
function ns.YardsText(y)
	local n = math.floor(y + 0.5)
	local s = tostring(n):reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", "")
	return s .. " yd"
end

-- about how long a walk of y yards takes at your pace (2026-12-07, the owner approved "time next to distance": "665 yd"
-- alone doesn't say whether the side thing fits first): "~40 s" under a minute, "~1 min 20 s" up to 1,000 yd, "~4 min"
-- past that. Rounded to 5 s, 10 s and a minute, so it changes as seldom as it can while you walk. pace: yards a second,
-- else the guide's (Travel.lua's ns.TravelPace: running, riding once you can), else a run's 7
local RUN_PACE = 7
function ns.WalkTimeText(y, pace)
	pace = pace or (ns.TravelPace and ns.TravelPace()) or RUN_PACE
	if type(y) ~= "number" or type(pace) ~= "number" or pace <= 0 then return nil end
	local secs = y / pace
	local five = math.max(5, math.floor(secs / 5 + 0.5) * 5)
	if five < 60 then return "~" .. five .. " s" end
	if y <= 1000 then
		local m = math.floor(secs / 60)
		local s = math.floor((secs - m * 60) / 10 + 0.5) * 10
		if s >= 60 then m, s = m + 1, 0 end
		return s > 0 and string.format("~%d min %d s", m, s) or string.format("~%d min", m)
	end
	return "~" .. math.floor(secs / 60 + 0.5) .. " min"
end

-- a UI map's size in yards { w, h }, or nil (cached)
local sizeCache = {}
function ns.MapYards(mapID)
	if sizeCache[mapID] == nil then
		sizeCache[mapID] = false
		if C_Map and C_Map.GetWorldPosFromMapPos and CreateVector2D then
			local _, a = C_Map.GetWorldPosFromMapPos(mapID, CreateVector2D(0, 0))
			local _, b = C_Map.GetWorldPosFromMapPos(mapID, CreateVector2D(1, 1))
			if a and b then
				-- world x runs north, world y runs west: the map's width is the y span, its height the x span
				sizeCache[mapID] = { w = math.abs(a.y - b.y), h = math.abs(a.x - b.x) }
			end
		end
	end
	return sizeCache[mapID] or nil
end

-- each quest map's size, yards, kept for the companion (GoldfangDB.mapYards: map -> "width,height"; 2026-11-24, the
-- owner: "fix hillsbrad too": the route took every zone as 1,200 yards across, and the game knows each one's size).
-- Once a map, at login
local function recordMapYards()
	if not (ns.db and ns.qdb and ns.qdb.maps) then return end
	ns.db.mapYards = ns.db.mapYards or {}
	for _, m in pairs(ns.qdb.maps) do
		if not ns.db.mapYards[m] then
			local s = ns.MapYards(m)
			if s and s.w > 0 and s.h > 0 then ns.db.mapYards[m] = string.format("%.1f,%.1f", s.w, s.h) end
		end
	end
end

-- the area a UI map is: several share one (the Barrens' map is also Razorfen Kraul's entrance, 2026-11-17: a level 13
-- at the Crossroads was sent to Thunder Bluff), so the one the guide's route has a leg on, else the lowest id
-- (kept per map while the quest data and the route's legs are the same ones: asked each time the guide looks where you
-- are, dozens of times a redraw, and each went through every leg and every map. 2026-12-06, the owner's profiler at 23)
-- (the two maps whose own zone hasn't the lowest id: Elwynn's has Northshire Valley, 9, and Stranglethorn's Zul'Gurub, 19.
-- 2026-12-27, the owner's farming log: a day in Stranglethorn kept as Zul'Gurub, and no quests to take shown there)
ns.MAP_ZONE = { [1429] = 12, [1434] = 33 }
local areaKept = {}
function ns.AreaOfMap(mapID)
	if not mapID then return nil end
	local legs = ns.GuideLegAreas and ns.GuideLegAreas() or false
	if areaKept.qdb ~= ns.qdb or areaKept.legs ~= legs or areaKept.maps ~= (ns.qdb and ns.qdb.maps) then
		areaKept = { qdb = ns.qdb, legs = legs, maps = ns.qdb and ns.qdb.maps }
	end
	local v = areaKept[mapID]
	if v ~= nil then return v or nil end
	v = ns.AreaOfMapNow(mapID)
	areaKept[mapID] = v or false
	return v
end
function ns.AreaOfMapNow(mapID)
	local own = ns.MAP_ZONE[mapID]
	if own and ns.qdb and ns.qdb.maps and ns.qdb.maps[own] == mapID then return own end
	local guided = {}
	for _, a in pairs(ns.GuideLegAreas and ns.GuideLegAreas() or {}) do guided[a] = true end
	local best
	for a, m in pairs(ns.qdb and ns.qdb.maps or {}) do
		if m == mapID and (not best or (guided[a] and not guided[best]) or (guided[a] == guided[best] and a < best)) then best = a end
	end
	return best
end

-- where you are: the quest database's area, and x, y (map percent), or nil
function ns.MyArea()
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	if not mapID then return nil end
	local area = ns.AreaOfMap(mapID)
	local pos = C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if pos then
		local x, y = pos:GetXY()
		return area, x * 100, y * 100
	end
	return area
end
ns.GuideMyArea = ns.MyArea   -- (the older name)

-- how many quests your log holds
function ns.QuestLogMax()
	local m = C_QuestLog and C_QuestLog.GetMaxNumQuestsCanAccept and C_QuestLog.GetMaxNumQuestsCanAccept()
	return (type(m) == "number" and m > 0) and m or (MAX_QUESTLOG_QUESTS or 20)
end

-- ---------------------------------------------------------------- bags and gear

local BAGS_AT = 4          -- free slots in your bags: time to sell (and the "least worth" row, Bags.lua)
local REPAIR_AT = 0.30     -- your most worn item at this share or under (broken too): time to repair
ns.BAGS_AT, ns.REPAIR_AT = BAGS_AT, REPAIR_AT

-- free slots in your bags (the backpack and bags; not a quiver, ammo pouch or a profession's bag), or nil when the game
-- won't say
function ns.BagsFree()
	local C = C_Container
	if not (C and C.GetContainerNumFreeSlots) then return nil end
	local free, any = 0, false
	for bag = 0, NUM_BAG_SLOTS or 4 do
		local n, family = C.GetContainerNumFreeSlots(bag)
		if type(n) == "number" and not secret(n) and (family == nil or family == 0) then
			free, any = free + n, true
		end
	end
	return any and free or nil
end

-- bags at BAGS_AT free slots or fewer: true, and the free slots
function ns.BagsNearlyFull()
	local f = ns.BagsFree()
	return f ~= nil and f <= BAGS_AT, f
end

-- gear worn down to REPAIR_AT or under (or broken): true, and the most worn item's share
function ns.RepairDue()
	local w = ns.WornShare and ns.WornShare() or 1
	return w <= REPAIR_AT, w
end

-- ---------------------------------------------------------------- Mount money

-- Mount money for this character (2026-11-25: the gold toggle on either route; 2026-11-29 a gold feature of its own,
-- with or without the guide): true on, false off, nil not answered yet
local function moneySaved()
	if ns.GuideMigratePaths then ns.GuideMigratePaths() end   -- (the guide's paths before 2026-11-25 carried it)
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local m = ns.db and ns.db.guideMoney
	if m == nil then return nil end
	return m[me]
end
ns.MountMoneySaved = moneySaved
-- on unless you've turned it off (2026-12-14, the owner: "make Mount money on by default"; the gold for your mount at 40
-- and 60 is the point of the app). Not for a bank character, which has no mount to save for
function ns.MountMoney()
	local s = moneySaved()
	if s == nil then
		local me = ns.PlayerName and ns.PlayerName()
		return not (me and ns.IsBank and ns.IsBank(me))
	end
	return s == true
end

-- Mount money on or off for this character (the first question, Settings, /gf money)
function ns.SetMountMoney(on)
	if not ns.db then return false end
	if ns.GuideMigratePaths then ns.GuideMigratePaths() end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideMoney = ns.db.guideMoney or {}
	ns.db.guideMoney[me] = on and true or false
	if ns.GuideRouteChanged then ns.GuideRouteChanged() end   -- (the guide's quests after 60 come and go with it)
	if ns.RefreshPlan then ns.RefreshPlan() end
	return true
end

-- mount money (2026-11-24, the owner: the gold path is "to help players get their level 40 and 60 mount money";
-- "1000g (Classic)" at 60): your goal's gold for the mount at 40 (Goldfang's goal, 100g by default) and
-- settings.goal60 (1,000g) at 60
-- A class whose class quests give the riding and mount at that level has no riding to save for there (2026-12-08:
-- Paladins and Warlocks, at 40 and 60; wowgold/goldmethods.py's CLASS_QUEST_RIDING says why, and CLASS_QUEST_RIDING_ON
-- turns it off, GoldMethods.lua's classRiding then empty).
function ns.ClassQuestRides(level)
	local cls = UnitClass and select(2, UnitClass("player"))
	local r = cls and ns.goldMethods and ns.goldMethods.classRiding and ns.goldMethods.classRiding[cls]
	return r ~= nil and r[level] == true
end

-- What this character's level 60 class mount's quest chain costs (GoldMethods.lua's classMount: the gold its quests and
-- vendors ask, and its materials at your auction house's prices): copper, its name ("Charger"), how many materials have
-- no price yet. nil for a class whose class quests don't give the mount.
function ns.ClassMountCost()
	if not ns.ClassQuestRides(60) then return nil end
	local cls = select(2, UnitClass("player"))
	local m = ns.goldMethods and ns.goldMethods.classMount and ns.goldMethods.classMount[cls]
	if not m then return nil end
	local total, missing = m.money or 0, 0
	for id, n in pairs(m.mats or {}) do
		local p = ns.Price and ns.Price(id)
		if p and p > 0 then total = total + n * p else missing = missing + 1 end
	end
	return math.floor(total), m.name, missing
end

-- (2026-12-08, the owner: "yes do both"): a Paladin's or Warlock's level 40 mount comes free from its class quest, so
-- there's no mount money at 40; at 60 it's the class mount quest chain's cost, not the riding's (ns.ClassMountCost).
-- what: the mount a class quest gives, for the words ("the Charger quest's costs").
-- whether you can ride (2026-12-06: riding at 40 costs 100 g with the first mount, so not every 40 rides; the
-- play-through and the route builder ride once the money covers it): from 40, once you've been seen mounted or the game
-- says you know a riding spell (Apprentice Riding and up), kept per character in the travel store. Can't tell: on foot
local RIDING_SPELLS = { 33388, 33389, 33391, 33392, 34090, 34091 }
function ns.CanRide()
	local lvl = UnitLevel and UnitLevel("player")
	if type(lvl) ~= "number" or lvl < 40 then return false end
	local who, all = ns.PlayerName and ns.PlayerName() or "?", ns.db and ns.db.travel
	local t = all and all[who]
	if t and t.rides then return true end
	local yes = IsMounted and IsMounted() == true
	for _, id in ipairs(RIDING_SPELLS) do yes = yes or IsPlayerSpell and IsPlayerSpell(id) == true end
	if yes and ns.db then
		ns.db.travel = all or {}
		t = t or { fp = {}, nodes = {} }
		ns.db.travel[who], t.rides = t, true
	end
	return yes or false
end

-- whether a character of yours has the epic mount's riding: the game says it knows the spell, or it's been seen riding at
-- full speed (14 yards a second; a first mount does 11.2). Kept with CanRide's. (2026-12-24, the play review: the epic
-- bought, 1,050g gone, and every screen asked for another 1,000g, for good)
local EPIC_SPELLS, EPIC_SPEED = { 33391, 33392, 34090, 34091 }, 13.5
function ns.HasEpic(who)
	local me = ns.PlayerName and ns.PlayerName() or "?"
	who = who or me
	local t = ns.db and ns.db.travel and ns.db.travel[who]
	if t and t.epic then return true end
	local lvl = UnitLevel and UnitLevel("player")
	if who ~= me or type(lvl) ~= "number" or lvl < 60 then return false end
	local yes = false
	for _, id in ipairs(EPIC_SPELLS) do yes = yes or IsPlayerSpell and IsPlayerSpell(id) == true end
	if not yes and IsMounted and IsMounted() == true and not (UnitOnTaxi and UnitOnTaxi("player")) and GetUnitSpeed then
		local ok, s = pcall(GetUnitSpeed, "player")
		yes = ok and type(s) == "number" and not (issecretvalue and issecretvalue(s)) and s >= EPIC_SPEED
	end
	if yes and ns.db then
		ns.db.travel = ns.db.travel or {}
		t = t or { fp = {}, nodes = {} }
		ns.db.travel[who], t.epic, t.rides = t, true, true
	end
	return yes
end
-- a goal for a mount its owner has bought: reached, whatever gold is left
function ns.GoalBought(g, me)
	-- (an item saved for: one more of it than you had then, ns.SaveFor. The companion's goal is known by its name)
	local own = ns.MyGoal and ns.MyGoal()
	if own and own.item and type(g) == "table" and g.name == own.name then return ns.HeldNow(own.item) > (own.had or 0) end
	if type(g) ~= "table" or not (g.classQuest or tostring(g.name or ""):lower():find("mount", 1, true)) then return false end
	if g.bought then return true end
	local who = g.owner or me or (ns.PlayerName and ns.PlayerName())
	if (g.goalLevel or 0) >= 60 then return ns.HasEpic(who) end
	local t = ns.db and ns.db.travel and ns.db.travel[who]
	return g.goalLevel == 40 and (t and t.rides or who == (ns.PlayerName and ns.PlayerName()) and ns.CanRide()) or false
end

-- 40 or over and still on foot: riding comes before the epic mount (2026-12-23, the advice review: a 40 with 60g was
-- told to save 1,046g for 60, never that 100g now buys the mount that makes the next twenty levels quicker). What it
-- costs and where your race learns it (a riding guide for Forever, 2026-12-23: by race id); nil once you ride, or when a class quest gives it
local RIDING_AT = { [1] = "Elwynn Forest 84.3, 64.9", [2] = "Orgrimmar 69.3, 13.2", [3] = "Dun Morogh 63.7, 50.1", [4] = "Darnassus 38.2, 15.9",
	[5] = "Tirisfal Glades 60.2, 52.5", [6] = "Mulgore 46.8, 61.9", [7] = "Dun Morogh 49.1, 48.2", [8] = "Durotar 55.3, 75.5" }
function ns.RidingDue()
	local lvl = UnitLevel and UnitLevel("player") or 1
	-- (one at 60 rides, near enough always: not seen mounted yet, it isn't told to buy riding)
	if lvl < 40 or lvl >= 60 or ns.ClassQuestRides(40) or ns.CanRide() then return nil end
	local m = ns.MountTargets()[1]
	return m and m.level == 40 and m.gold or 1000000, RIDING_AT[UnitRace and select(3, UnitRace("player")) or 0]
end

function ns.RidingWhere()
	local at = RIDING_AT[UnitRace and select(3, UnitRace("player")) or 0]
	return at and "the riding trainer is at " .. at or "see your riding trainer"
end

function ns.MountTargets()
	local g = ns.GoalSetting and ns.GoalSetting() or {}
	local out = {}
	if not ns.ClassQuestRides(40) then
		out[#out + 1] = { level = 40, gold = (g.level == 40 and g.gold) or 1000000 }
	end
	local cost, name = ns.ClassMountCost()
	if cost then
		out[#out + 1] = { level = 60, gold = cost, what = name }
	elseif not ns.ClassQuestRides(60) then
		out[#out + 1] = { level = 60, gold = (ns.db and ns.db.settings.goal60) or 10000000 }
	end
	return out
end

-- an item's worth for advice: v held to the price a vendor sells it at (GoldMethods.lua's caps: Black Lotus and Arcane
-- Crystal, 50g at the Black Market), so a gatherer is never told it's worth more than anyone pays. A price shown as a
-- price (the tooltip's Market line) stays the auction house's
function ns.WorthCap(id, v)
	local cap = ns.goldMethods and ns.goldMethods.caps and ns.goldMethods.caps[tonumber(id) or id]
	if cap and v and v > cap then return cap end
	return v
end

function ns.SetGoal60(copper)
	if not (ns.db and copper and copper > 0) then return false end
	ns.db.settings.goal60 = math.floor(copper)
	if ns.GuideDecided then ns.GuideDecided(); if ns.GuideChanged then ns.GuideChanged() end end
	if ns.RefreshPlan then ns.RefreshPlan() end
	return true
end

do
	local f = CreateFrame("Frame")
	pcall(f.RegisterEvent, f, "PLAYER_LOGIN")
	f:SetScript("OnEvent", function() pcall(recordMapYards) end)
end
