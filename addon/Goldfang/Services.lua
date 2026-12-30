-- Services (release plan 8c, 2026-11-17): the nearest NPC that does something for you (repair, an inn, a flight master,
-- your class trainer, a mailbox...) from Quests.lua's ns.qdb.svc, and two times the arrow points somewhere other than
-- the guide's step: /gf near <what>, and the death helper (a ghost is pointed at its corpse, or at the spirit healer when
-- the corpse can't be reached from here). Read-only: it reads where you and they are, nothing else.
local _, ns = ...

-- what /gf near takes, and how it reads
local KINDS = {
	repair = { "repair", "somewhere to repair" }, inn = { "inn", "an innkeeper" }, innkeeper = { "inn", "an innkeeper" },
	flight = { "flight", "a flight master" }, fly = { "flight", "a flight master" }, bank = { "bank", "a banker" },
	ah = { "ah", "an auctioneer" }, auction = { "ah", "an auctioneer" }, stable = { "stable", "a stable master" },
	mail = { "mail", "a mailbox" }, mailbox = { "mail", "a mailbox" }, food = { "food", "food and drink" },
	drink = { "food", "food and drink" }, ammo = { "ammo", "arrows or bullets" }, reagent = { "reagent", "reagents" },
	reagents = { "reagent", "reagents" }, poison = { "poison", "poisons" }, general = { "general", "general goods" },
	vendor = { "general", "general goods" }, spirit = { "spirit", "the spirit healer" },
}
local PROFESSIONS = { "Alchemy", "Blacksmithing", "Enchanting", "Engineering", "Herbalism", "Leatherworking", "Mining",
	"Skinning", "Tailoring", "Cooking", "First Aid", "Fishing" }

local cache = {}
-- the NPCs (objects for mail) of a kind: { {id, f, name, spawns = {area = {x, y, ...}}}, ... } (Quests.lua keeps each
-- kind as one string, "id@friendly to@name@area:x,y,x,y|area:x,y#...", decoded the first time it's asked for). Your
-- side's and both sides' only, but for class trainers (2026-12-03 memory pass: the other side's were ~45% of the
-- ~330 KB decoded at login, and every use but the trainer check passed them over)
function ns.ServiceList(kind)
	if cache[kind] then return cache[kind] end
	local out = {}
	local side = ns.Side()
	if type(kind) == "string" and kind:find("^Class") then side = nil end
	-- (a recipe's own trainers, of its profession's: ns.RecipeKind, Trainers.lua)
	local prof, set = (type(kind) == "string" and kind or ""):match("^Recipe:([^:]+):(%d+)$")
	if prof then
		local ids = ns.RecipeTrainerIds(set)
		for _, thing in ipairs(ns.ServiceList(prof)) do if ids[thing.id] then out[#out + 1] = thing end end
		cache[kind] = out
		return out
	end
	local sells = type(kind) == "string" and kind:match("^supplies:(%a+)$")   -- (only who sells all of these: ns.SupplyKind)
	for entry in ((ns.qdb and ns.qdb.svc and ns.qdb.svc[sells and "supplies" or kind]) or ""):gmatch("[^#]+") do
		local id, f, name, raw = entry:match("^(%d+)@([^@]*)@([^@]*)@(.*)$")
		if id and side and f ~= "" and not f:find(side, 1, true) then id = nil end
		for c in (id and sells or ""):gmatch("%a") do if not f:find(c, 1, true) then id = nil end end
		if id then
			local spawns = {}
			for zone, pts in raw:gmatch("(%d+):([^|]+)") do
				local t = {}
				for v in pts:gmatch("[^,]+") do t[#t + 1] = tonumber(v) end
				spawns[tonumber(zone)] = t
			end
			out[#out + 1] = { id = tonumber(id), f = f ~= "" and f or nil, name = name, spawns = spawns }
		end
	end
	cache[kind] = out
	return out
end

local function mine() return ns.Side() or "H" end

-- the nearest of a kind you can use: { area, x, y, who }, yards (same continent only: the arrow's reach), or nil
-- the nearest on foot (2026-12-01 in game, the owner, at the Barrens' edge, sent to Frang in the Valley of Trials, 848
-- yards in a straight line over the mountains, 2,825 round them, Razor Hill's trainer 1,944: "this is dumb"): the
-- WALK_FEW nearest in a straight line on your continent, walked to at once (Walk.lua); one there's no way to on foot
-- counts as UNWALKED times its straight line; without a walking map, the straight line as before
local WALK_FEW, UNWALKED = 8, 2
-- yards moved, seconds: worked out again (2026-12-02: 25 and 10, the stutter; 100 yards till 2026-12-15, when the speed
-- check's camp measured each a whole new search, ~12,000 squares, for the nearest mailbox, inn and food 2 to 4 km off
-- every 100 yards you went round the camp, the owner: "this should be more efficient and less laggy". Which one's
-- nearest, and the walk there, hardly change in a few hundred yards of a far walk)
local WALK_AGAIN, WALK_FOR = 250, 300
-- (2026-12-12, the owner's Goldfang Perf in Hillsbrad: "Walking routes" ~120 slices of searching after every fight, the
-- eight kinds asked again each guide pass after one: the answer was kept by the 100-yard square you were in, so a step
-- over a square's edge in a fight searched again, and for 30 seconds, though it hangs on where you are alone. Now kept
-- while you're within WALK_AGAIN yards of where it was worked out, or WALK_SHARE of the walk when it's far, 5 minutes)
local WALK_SHARE = 0.25
local function walkKept(c, pc, px, py)
	if not (c and c.pc == pc and c.px) then return false end
	local d = math.sqrt((px - c.px) ^ 2 + (py - c.py) ^ 2)
	return d <= math.max(WALK_AGAIN, (c.by or 0) * WALK_SHARE) and (GetTime and GetTime() or 0) - c.at < WALK_FOR
end
local walkCache = {}   -- kind -> { at, cx, cy, best, by }
-- each kind's spawns you can use on your continent, where they are in the world, worked out once ({ north, west, which }
-- in turn, which: the thing's place in ns.ServiceList's list, the area and the spawn's number there, in one number:
-- placeOf; again on another continent, or if the game's map call isn't the one they came from: the tests swap it).
-- (Every continent's and both sides' were 424 KB after login: 2026-12-04, the owner: "trim and optimize"; the area, x,
-- y and thing of each in the list too were ~25 KB more, 2026-12-07 memory pass)
local PLACE = 3
local placed = {}
local AREAS, SPOTS = 262144, 4096   -- (an area id and a spawn's number under these: a which)
-- class trainers with little to teach: the starting areas' stop at level 6 (a hunter of 20 sent back to the Valley of
-- Trials), and those who teach a mage's portals alone. Classic's trainer lists (2026-12-23, the advice review)
local STARTER, PORTALS = {}, {}
for _, r in ipairs({ { 895, 895 }, { 911, 912 }, { 915, 916 }, { 925, 926 }, { 459, 460 }, { 2122, 2124 }, { 3059, 3062 },
	{ 3153, 3157 }, { 3593, 3597 }, { 198, 198 }, { 375, 375 }, { 837, 837 }, { 944, 944 }, { 2119, 2119 }, { 2126, 2126 },
	{ 3707, 3707 }, { 5884, 5884 } }) do for i = r[1], r[2] do STARTER[i] = true end end
for _, i in ipairs({ 2485, 2489, 2492, 4165, 5957, 5958 }) do PORTALS[i] = true end
-- a zone's level, for how dangerous it is: a capital has none (its quests' levels made Ironforge "60": a dwarf of 10 kept
-- from the class quest there as too dangerous, half an hour more to 60. 2026-12-23, the advice review's play-through)
local CAPITAL = { [1637] = true, [1638] = true, [1497] = true, [1519] = true, [1537] = true, [1657] = true }
-- (a place with an auction house and a bank of your side's: { area } or { map })
function ns.IsCapital(t)
	if t.area then return CAPITAL[t.area] == true end
	for area in pairs(CAPITAL) do if t.map and ns.qdb and ns.qdb.maps and ns.qdb.maps[area] == t.map then return true end end
	return false
end
function ns.ZoneLevel(area)
	local zl = area and not CAPITAL[area] and ns.qdb and ns.qdb.zoneLevel
	return zl and zl[area] or nil
end
local FAR_OVER = 10   -- levels over you from which a zone waits (a paladin of 10 sent to Duskwood)
-- the level to go to a zone from, when it's FAR_OVER over yours; else nil
-- (Moonglade is safe, and a druid teleports there from 10: Bear Form's quests waited till 45, 3 h more to 60 for a night
-- elf druid. 2026-12-23, the play-through on the shipped route)
local MOONGLADE = 493
function ns.ZoneOver(area, level)
	if area == MOONGLADE and UnitClass and select(2, UnitClass("player")) == "DRUID" then return nil end
	local z = ns.ZoneLevel(area)
	return z and z > level + FAR_OVER and z - FAR_OVER or nil
end
-- (no trainer in such a zone either: a shaman of 15 in Silverpine sent to the Swamp of Sorrows. 2026-12-23)
local function tooFar(kind, area)
	return kind:find("^%u") and ns.ZoneOver(area, UnitLevel and UnitLevel("player") or 60) ~= nil   -- (trainers have a capital)
end
local function teaches(kind, id)
	return not (kind:find("^Class") and (PORTALS[id] or STARTER[id] and (UnitLevel and UnitLevel("player") or 1) > 7))
end
local function placesOf(kind, cont, side)
	local fn = C_Map and C_Map.GetWorldPosFromMapPos
	local p = placed[kind]
	local old = UnitLevel and UnitLevel("player") or 1   -- (which trainers count goes by your level)
	if p and p.fn == fn and p.cont == cont and p.side == side and p.old == old then return p end
	local list = ns.ServiceList(kind)
	p = { fn = fn, cont = cont, side = side, list = list, old = old }
	for idx, thing in ipairs(list) do
		if (not thing.f or thing.f:find(side, 1, true)) and teaches(kind, thing.id) then
			for area, pts in pairs(thing.spawns) do
				for i = 1, tooFar(kind, area) and 0 or #pts - 1, 2 do
					local j = (i + 1) / 2
					if area >= 0 and area < AREAS and area % 1 == 0 and j < SPOTS then
						local c, n, w = ns.WorldPos({ area = area, x = pts[i], y = pts[i + 1] })
						if c == cont then
							local k = #p
							p[k + 1], p[k + 2], p[k + 3] = n, w, (idx * AREAS + area) * SPOTS + j
						end
					end
				end
			end
		end
	end
	-- (the list at its own size, ns.FitArray, with what it's for)
	local fit = ns.FitArray(p, #p)
	if fit ~= p then fit.fn, fit.cont, fit.side, fit.list, fit.old = fn, cont, side, list, old end
	placed[kind] = fit
	return fit
end
-- the place at k in placesOf's list: area, x, y, thing
local function placeOf(p, k)
	local which = p[k + 2]
	local j = which % SPOTS
	local rest = (which - j) / SPOTS
	local area = rest % AREAS
	local thing = p.list[(rest - area) / AREAS]
	local pts = thing.spawns[area]
	return area, pts[2 * j - 1], pts[2 * j], thing
end
-- one of a kind on another continent, when none you can use is on this one: your side's capital's first. (2026-12-23, the
-- advice review: a Horde engineer in Tirisfal told "visit the Engineering trainer for Expert", who's in Orgrimmar, and
-- not where)
function ns.FarService(kind, any)
	local side, best = mine(), nil
	for _, thing in ipairs(ns.ServiceList(kind)) do
		if (not thing.f or thing.f:find(side, 1, true)) and teaches(kind, thing.id) then
			for area, pts in pairs(thing.spawns) do
				if pts[2] and (any or not tooFar(kind, area)) and (not best or CAPITAL[area] and not CAPITAL[best.area]
					or (CAPITAL[area] == CAPITAL[best.area] and area < best.area)) then
					best = { area = area, x = pts[1], y = pts[2], who = thing.name }
				end
			end
		end
	end
	if not best and not any then return ns.FarService(kind, true) end   -- (none but in a zone far over you: there, then)
	-- (sea: it's known to be on another one; inside a dungeon the game doesn't say where you are)
	local pc = ns.PlayerWorld and ns.PlayerWorld()
	return best, best ~= nil and pc ~= nil and ns.WorldPos(best) ~= pc
end
local NEAR_KEEP = 16   -- each kind's nearest places kept (twice WALK_FEW: the nearest still among them after a walk)
local nearKept = {}    -- kind -> { p, n, w (where looked from), cut (yards to the nearest not kept), ks }
function ns.ServicePlacesReset() placed = {}; walkCache = {}; cache = {}; nearKept = {} end   -- (tests: the lists read again too)
-- straight: the nearest by the straight line only, no walk worked out (GuideTrain's skipped step, asked often)
function ns.NearestService(kind, straight)
	local side = mine()
	local cands = {}
	-- (2026-12-04, the owner's profiler: every spawn of a kind was placed with two map calls and sorted, each look,
	-- for each of the merchants, the repairer, the mailbox, ammo and food. Now: where you are once, the spawns' places
	-- kept (placesOf), and only the WALK_FEW nearest kept in order)
	local mc, mn, mw
	if ns.PlayerWorld then mc, mn, mw = ns.PlayerWorld() end
	-- (the walked answer kept for where you are, below: given before looking through every spawn again; the Next box
	-- asks after each loot, your bags changed, for the merchants, the repairer and the mailbox. 2026-12-05, the owner's
	-- profiler while questing in a camp)
	if mc and ns.WalkFrom and not straight then
		local c = walkCache[kind]
		if walkKept(c, mc, mn, mw) then return c.best, c.by end
	end
	if mc then
		local p = placesOf(kind, mc, side)
		-- (the NEAR_KEEP nearest places kept, with how far the nearest one not kept was: as you move, those kept are
		-- measured again, and all looked through again only once one not kept could be nearer than the last of them.
		-- Every place of the kind was gone through at each look, and the Next box looks for six kinds. 2026-12-08, the
		-- owner's Details > Speed, "Guide box" 147 ms in Stonetalon)
		local sqrt = math.sqrt
		local function measure(ks)
			for i = #cands, 1, -1 do cands[i] = nil end
			for _, k in ipairs(ks) do
				local dn, dw = p[k] - mn, p[k + 1] - mw
				local yards = sqrt(dn * dn + dw * dw)
				local n = #cands
				local full = n >= WALK_FEW
				if not full or yards < cands[n].yards then
					local at = full and n or n + 1
					while at > 1 and cands[at - 1].yards > yards do cands[at] = cands[at - 1]; at = at - 1 end
					cands[at] = { yards = yards, k = k }
				end
			end
		end
		local near = nearKept[kind]
		local fresh = not (near and near.p == p)
		if not fresh then
			measure(near.ks)
			local moved = sqrt((mn - near.n) ^ 2 + (mw - near.w) ^ 2)
			fresh = #cands > 0 and cands[#cands].yards > near.cut - moved
		end
		if fresh then
			local ks, d2s, cut = {}, {}, math.huge
			for k = 1, #p, PLACE do   -- (squared distances: no root for the far ones)
				local dn, dw = p[k] - mn, p[k + 1] - mw
				local d2 = dn * dn + dw * dw
				local n = #ks
				local full = n >= NEAR_KEEP
				if not full or d2 < d2s[n] then
					if full and d2s[n] < cut then cut = d2s[n] end   -- (the last one, pushed out)
					local at = full and n or n + 1
					while at > 1 and d2s[at - 1] > d2 do ks[at], d2s[at] = ks[at - 1], d2s[at - 1]; at = at - 1 end
					ks[at], d2s[at] = k, d2
				elseif d2 < cut then
					cut = d2
				end
			end
			nearKept[kind] = { p = p, n = mn, w = mw, cut = sqrt(cut), ks = ks }
			measure(ks)
		end
		for _, cand in ipairs(cands) do
			local area, x, y, thing = placeOf(p, cand.k)
			cand.t = { area = area, x = x, y = y, who = thing.name, npc = kind ~= "mail" or nil,
				whoId = kind ~= "mail" and thing.id or nil }   -- (2026-11-22: mailboxes aren't NPCs: no target button)
		end
	else
		for _, thing in ipairs(ns.ServiceList(kind)) do
			if not thing.f or thing.f:find(side, 1, true) then
				for area, pts in pairs(thing.spawns) do
					for i = 1, #pts - 1, 2 do
						local t = { area = area, x = pts[i], y = pts[i + 1] }
						local yards = ns.ArrowBearing and ns.ArrowBearing(t)
						if yards then
							t.who, t.npc, t.whoId = thing.name, kind ~= "mail" or nil, kind ~= "mail" and thing.id or nil
							cands[#cands + 1] = { t = t, yards = yards }
						end
					end
				end
			end
		end
		table.sort(cands, function(a, b) return a.yards < b.yards end)
	end
	if #cands == 0 then return nil end
	local pc, px, py
	if ns.PlayerWorld then pc, px, py = ns.PlayerWorld() end
	if straight or not (pc and ns.WalkFrom and #cands > 1) then return cands[1].t, cands[1].yards end
	-- (the same answer while you're within WALK_AGAIN yards of where it was worked out and for WALK_FOR seconds: the
	-- guide asks often, and a walk to a town far off hardly changes in a few yards; 25 yards and 10 seconds before,
	-- 2026-12-02: a search each time, the stutter)
	local now = GetTime and GetTime() or 0
	local c = walkCache[kind]
	if walkKept(c, pc, px, py) then return c.best, c.by end
	local few, targets = {}, {}
	for k = 1, math.min(WALK_FEW, #cands) do
		local tc, tx, ty = ns.WorldPos(cands[k].t)
		if tc == pc then
			few[#few + 1] = cands[k]
			targets[#targets + 1] = { tx, ty }
		end
	end
	local function settle(walked)
		local best, by = cands[1].t, cands[1].yards
		if walked then
			best, by = nil, nil
			for k, cand in ipairs(few) do
				local y = walked[k] or cand.yards * UNWALKED
				if not by or y < by then best, by = cand.t, y end
			end
			best, by = best or cands[1].t, by or cands[1].yards
		end
		walkCache[kind] = { at = now, pc = pc, px = px, py = py, best = best, by = by }
		return best, by
	end
	if #targets == 0 then return settle(nil) end
	local limit = math.min(8000, math.max(3000, cands[1].yards * 4))
	local sx, sy = px, py   -- (from where the last search near here started: one search shared, Walk.lua)
	if ns.WalkOrigin then sx, sy = ns.WalkOrigin(pc, px, py) end
	-- the nearest first, and none searched that can't beat the best walk so far: a walk is never shorter than the straight
	-- line, so a place whose straight line is already longer is out, and no search goes past the best walk found
	-- (2026-12-15, the speed check's camp: each kind's search carried on to its eighth nearest place, 3,000 yards and
	-- more, with the nearest a few hundred yards off; the owner: "this should be more efficient and less laggy")
	local function walkFew()
		local out, best = {}, nil
		for k, t in ipairs(targets) do
			if best and few[k].yards >= best then break end
			local r = ns.WalkFrom(pc, sx, sy, { t }, best and math.min(limit, best) or limit)
			if r == nil then return nil end   -- (no walking map here)
			if r[1] then
				out[k] = r[1]
				if not best or r[1] < best then best = r[1] end
			end
		end
		return out
	end
	if not ns.WalkLater then return settle(walkFew()) end
	-- (a frame at a time, Walk.lua: the last answer meanwhile, or the nearest in a straight line)
	ns.WalkLater("svc:" .. kind, walkFew, function(walked)
		settle(walked)   -- (the guide's next look has it: not worked out again for it, that's the dear part)
	end)
	if c then return c.best, c.by end
	return cands[1].t, cands[1].yards
end

-- the kind of vendor (ns.NearestService's) who sells these supplies, all of them if one does, else the first one's; nil when
-- the capitals' vendors of none are known (Quests.lua's svc.sup: "a:2678,2692;b:2880", items with the same vendors)
function ns.SupplyKind(items)
	local sup = ns.qdb and ns.qdb.svc and ns.qdb.svc.sup
	local all, one = "", nil
	for _, x in ipairs(sup and items or {}) do
		local c = sup:match("(%a):[%d,]*%f[%d]" .. x.item .. "%f[%D]")
		if c then
			one = one or "supplies:" .. c
			if not all:find(c, 1, true) then all = all .. c end
		end
	end
	if #all > 1 and #ns.ServiceList("supplies:" .. all) > 0 then return "supplies:" .. all end
	return one
end

-- Where the box's tab has the arrow point (2026-12-26, the owner on the Gold tab, the arrow on a flight master for the
-- leveling route: "can the arrow swap depending on tab?"): the first of its steps shown that has a place on this
-- continent. A step's `go`: a service, "supplies" (who sells its items) or "train:<profession>". { area, x, y, who }, its
-- name and the step; nil on the Leveling tab, and when no step has a place: the guide's step then
-- (what's learned: "train:<profession>", a recipe's trainers "Recipe:..." (Trainers.lua) or the place itself, `at`, its
-- vendor's. In another city or across the sea too, by the guide's ways to travel: the fourth is true, ns.TravelLeg, and
-- the fifth the step's row. 2026-12-26, the owner in Thunder Bluff, the arrow on the auctioneer by them with an Expert's
-- recipe to learn: "it should route me to org and the trainer")
local GO_STEPS = { gold = 3, prof = 6 }   -- (as many as the box shows)
local PLACES = { ah = "Auction house", bank = "Bank", mail = "Mailbox" }
function ns.TabStep()
	local tab = ns.db and ns.db.settings.boxTab
	if not (tab == "gold" or tab == "prof") or not (ns.GuideOn and ns.GuideOn()) then return nil end
	local steps = tab == "prof" and ns.profSteps or tab == "gold" and ns.summaryModel and ns.summaryModel.steps or nil
	local n = 0
	for _, st in ipairs(steps or {}) do
		local m = tab == "gold" and st.meta or st
		if m and m.title then n = n + 1 end
		if n > GO_STEPS[tab] then return nil end
		local kind, t, far = m and m.go, m and m.at, m and m.at ~= nil
		if kind == "supplies" then
			kind = ns.SupplyKind(m.groups and m.groups[1] and m.groups[1].items)
		elseif kind and kind:find("^train:") then
			local prof = kind:sub(7)
			local rank = ns.RankDueAtTrainer and ns.RankDueAtTrainer(prof)
			-- (one inside a dungeon has no place on a map: nobody else teaches it)
			kind = not (ns.InsideTrainer and ns.InsideTrainer(prof, rank)) and (ns.RankTrainerKind and ns.RankTrainerKind(prof, rank) or prof) or nil
			t, far = kind and (ns.NearestService(kind) or ns.FarService(kind)), true
		elseif kind and kind:find("^Recipe:") then
			t, far = ns.TrainerAt(kind), true
		end
		t = t or kind and not far and ns.NearestService(kind)
		if t then return t, PLACES[kind] or t.who, ((m.title or ""):gsub("^%d+%. ", "")), far, m end
	end
	return nil
end

-- the arrow pointing somewhere other than the guide: { t, title, why, clear = "arrive" }; nil gives it back to the guide
function ns.ArrowOverride(t, title, why, clear)
	local old = ns.arrowOverride
	ns.arrowOverride = t and { t = t, title = title, why = why, clear = clear } or nil
	if ns.GuideChanged then ns.GuideChanged() end
	-- (the arrow is Goldfang Guide's: without it, the place in chat; 2026-12-05, the review: the click did nothing)
	-- (a ghost's is pointed again every 2 seconds: said once)
	if t and not ns.HasGuide and ns.Print and not (clear == "alive" and old and old.title == title and old.t.x == t.x) then
		local zone = (t.area and ns.ZoneName and ns.ZoneName(t.area)) or t.zone or ""
		title = title or "There"
		if zone ~= "" and not title:find(zone, 1, true) then title = title .. ", " .. zone end
		ns.Print(string.format("%s: %.1f, %.1f (the arrow comes with Goldfang Guide)", title, tonumber(t.x) or 0, tonumber(t.y) or 0))
	end
end

local function className()
	local file = UnitClass and select(2, UnitClass("player"))
	return file and (file:sub(1, 1) .. file:sub(2):lower()) or nil
end

-- /gf near <what>: the arrow to the nearest one; /gf near on its own lists what it knows, or stops pointing
function ns.Near(what)
	what = (what or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
	if what == "" then
		if ns.arrowOverride then
			ns.ArrowOverride(nil)
			if ns.Print then ns.Print("Arrow: back to the guide.") end
			return
		end
		if ns.Print then
			ns.Print("/gf near repair, inn, flight, bank, ah, mail, stable, food, ammo, reagent, poison, general, trainer, " ..
				"or a profession (e.g. /gf near mining). /gf near again stops.")
		end
		return
	end
	local kind, label = nil, nil
	if KINDS[what] then
		kind, label = KINDS[what][1], KINDS[what][2]
	elseif what == "trainer" then
		local c = className()
		kind, label = c and ("Class" .. c), "your class trainer"
	elseif what == "pet trainer" or what == "pets" then
		kind, label = "ClassHunter pets", "a pet trainer"
	else
		for _, p in ipairs(PROFESSIONS) do
			if p:lower() == what or p:lower():sub(1, #what) == what then
				kind, label = p, "a " .. p:lower() .. " trainer"
				-- (your next rank due: a trainer who teaches it, ns.RankTrainerKind)
				local rank = ns.RankDueAtTrainer and ns.RankDueAtTrainer(p)
				if rank and ns.RankTrainerKind then kind = ns.RankTrainerKind(p, rank); label = "a trainer for " .. rank .. " " .. p end
			end
		end
	end
	if not kind then
		if ns.Print then ns.Print("Goldfang doesn't know \"" .. what .. "\": /gf near lists what it does.") end
		return
	end
	local t, yards = ns.NearestService(kind)
	if not t then
		if ns.Print then ns.Print("No " .. label .. " on this continent that Goldfang knows of.") end
		return
	end
	ns.ArrowOverride(t, (t.who or label), "the nearest " .. label, "arrive")
	if ns.Print then
		ns.Print(string.format("Nearest %s: %s, %s %.1f, %.1f (%s).", label, t.who or "?", ns.ZoneName(t.area) or "",
			t.x, t.y, ns.YardsText(yards)))
	end
end

-- restock (release plan 8c): low on ammo (a hunter) or food and drink with a vendor for it close by: a line in the Next
-- box, not a trip (the guide doesn't send you shopping)
local RESTOCK_NEAR = 200   -- yards
-- (what's in your bags kept till a bag changes: the food count and BagState below were each a look at every slot, three
-- a Next box redraw (RestockLine's key, then its line) and the box redrawn after every guide pass. Not kept before the
-- first frame (a test calling straight in: ns.KeptKey), nor while an item's info hasn't come from the game yet.
-- 2026-12-07, Details > Speed's "Next box")
local bagsGen, foodKept, stateKept = 0, nil, nil
do
	local bf = CreateFrame("Frame")
	for _, e in ipairs({ "BAG_UPDATE", "BAG_UPDATE_DELAYED" }) do pcall(bf.RegisterEvent, bf, e) end
	bf:SetScript("OnEvent", function() bagsGen = bagsGen + 1; foodKept, stateKept = nil, nil end)
end
local function keeping() return ns.KeptKey and ns.KeptKey() ~= nil end
local function foodCount()
	if not (C_Container and C_Container.GetContainerNumSlots) then return nil end
	if foodKept and foodKept.gen == bagsGen then return foodKept.n end
	local n, known = 0, true
	for bag = 0, 4 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = ns.BagSlot(bag, slot)   -- (kept for the moment: Common.lua)
			if info and info.itemID then
				local _, _, _, _, _, _, _, _, _, _, _, classID, subID = ns.ItemInfo(info.itemID)
				if classID == 0 and subID == 5 then n = n + (info.stackCount or 1) end   -- consumable: food & drink
				if classID == nil then known = false end
			end
		end
	end
	foodKept = known and keeping() and { gen = bagsGen, n = n } or nil
	return n
end

-- before you head out (2026-11-25 in game, the owner: "We should really be collecting what we can / what we intend to
-- do in each area before we head out. Maybe suggest selling Greys / managing bag space and repairs too? Can also suggest
-- mailing anything for the ah to the bank alt?"): with the vendor or mailbox close by, what's worth doing there. Only
-- suggestions, a line in the Next box: the selling is the merchant panel's (Vendor.lua), the mailing the mailbox
-- panel's (Mail.lua), one click each
local REPAIR_AT = 0.5      -- your most worn item under this: repair, when a repairer is close
local GREYS_MIN = 3        -- grey stacks: sell them, when a vendor is close (or bags getting full: BAGS_LOW)
local BAGS_LOW, BAGS_FULL = 4, 2   -- free bag slots: worth emptying at a vendor or mailbox; nearly full, anywhere
local BANK_MIN = 3         -- stacks for the AH: mail them to your bank character, when a mailbox is close
local MERCHANTS = { "repair", "general", "food", "reagent", "ammo", "poison" }

-- your most worn item: its durability as a share (1 when nothing wears)
function ns.WornShare()
	local worst = 1
	if not GetInventoryItemDurability then return worst end
	for slot = 1, 18 do
		local cur, max = GetInventoryItemDurability(slot)   -- (not "a and f()": that keeps only f's first value)
		if type(cur) == "number" and type(max) == "number" and max > 0 and cur / max < worst then worst = cur / max end
	end
	return worst
end

-- free bag slots, and your grey stacks with what a vendor pays for them
function ns.BagState()
	local free, greys, value = 0, 0, 0
	if not (C_Container and C_Container.GetContainerNumSlots and C_Container.GetContainerNumFreeSlots) then return nil end
	local k = stateKept
	if k and k.gen == bagsGen then return k.free, k.greys, k.value end   -- (kept till a bag changes: foodCount above)
	free = ns.BagsFree and ns.BagsFree() or 0   -- (general bags only, as the bags row counts: 2026-12-13)
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = ns.BagSlot(bag, slot)
			if info and info.quality == 0 and not info.hasNoValue and info.itemID then
				greys = greys + 1
				value = value + (ns.VendorPrice and ns.VendorPrice(info.itemID) or 0) * (info.stackCount or 1)
			end
		end
	end
	stateKept = keeping() and { gen = bagsGen, free = free, greys = greys, value = value } or nil
	return free, greys, value
end

-- your bank character (/gf bank): the one to mail AH items to, nil if you are it or have none. Only one on your
-- ruleset (2026-11-27 on the owner's PvP-ruleset priest: "Mail 6 AH items to Bank Ember", a Normal character: the game
-- refuses mail between rulesets, ns.Ruleset) and side (2026-12-22, the product review: ns.CanMail)
function ns.BankCharacter()
	local me = ns.PlayerName and ns.PlayerName()
	for name, role in pairs(ns.db and ns.db.roles or {}) do
		if role == "bank" and name ~= me and ns.CanMail(name) then return name end
	end
end

local function nearestMerchant()
	local best, by, bk
	for _, kind in ipairs(MERCHANTS) do
		local t, y = ns.NearestService(kind)
		if t and (not by or y < by) then best, by, bk = t, y, kind end
	end
	return best, by, bk
end

local function grays(n) return n == 1 and ns.TF("{1} gray", n) or ns.TF("{1} grays", n) end
local function slots(n) return n == 1 and ns.TF("{1} bag slot", n) or ns.TF("{1} bag slots", n) end

local function townLine()
	local free, greys, value = ns.BagState()
	local worn = ns.WornShare()
	-- (the nearest merchant and repairer looked for only when there's something to sell or mend: six searches through
	-- every spawn on the continent each time the Next box asked, nothing to do there or not. 2026-12-08, the owner's
	-- Details > Speed, "Guide box" 147 ms)
	local wantSell = free and greys and greys > 0 and (greys >= GREYS_MIN or free <= BAGS_LOW)
	local wantFix = worn < REPAIR_AT
	local m, my, mk, r, ry
	if wantSell then m, my, mk = nearestMerchant() end
	if wantFix then r, ry = ns.NearestService("repair") end
	local sell = wantSell and m and my <= RESTOCK_NEAR
	local fix = wantFix and r and ry <= RESTOCK_NEAR
	if fix and (sell or (greys > 0 and free and free <= BAGS_LOW)) then   -- (a repairer buys greys too)
		return ns.TF("Repair (gear at {1}%) and sell {2} ({3}) at {4}, {5} yd", math.floor(worn * 100), grays(greys),
			ns.UI.Plain(ns.Money(value)), r.who or "?", math.floor(ry + 0.5)), r, "repair"
	end
	if fix then
		return ns.TF("Repair (gear at {1}%) at {2}, {3} yd", math.floor(worn * 100), r.who or "?", math.floor(ry + 0.5)), r, "repair"
	end
	if sell then
		return ns.TF("Sell {1} ({2}) at {3}, {4} yd", grays(greys), ns.UI.Plain(ns.Money(value)), m.who or "?",
			math.floor(my + 0.5)) .. (free <= BAGS_LOW and ns.TF(": {1} free", slots(free)) or ""), m, mk
	end
	local bank = ns.BankCharacter()
	if bank and ns.ForTheAH then
		local stacks, net = ns.ForTheAH()
		local mb, mby = ns.NearestService("mail")
		if #stacks > 0 and (#stacks >= BANK_MIN or (free and free <= BAGS_LOW)) and mb and mby <= RESTOCK_NEAR then
			-- (an auctioneer about as near: the plan has you post things yourself, so not "mail them" as well. 2026-12-23,
			-- the owner's Gold tab said both, 35 yards from one. Looked for only here, with goods to mail: a search
			-- through the spawns, +30% work in a camp when it ran every time)
			local _, ahy = ns.NearestService("ah")
			local n = #stacks
			if not (ahy and ahy <= RESTOCK_NEAR) then return ns.TF("Mail {1} to {2} (~{3}) at the mailbox, {4} yd", n == 1 and ns.TF("{1} AH item", n) or ns.TF("{1} AH items", n),
				bank, ns.UI.Plain(ns.Money(net)), math.floor(mby + 0.5)), mb, "mail" end
		end
	end
	-- (grays to sell: said here; none, the bags row says it with the cheapest stack, Bags.lua. 2026-12-13, two rows at once)
	if free and ((greys > 0 and free <= BAGS_LOW) or (free <= BAGS_FULL and not (ns.BagsRow and ns.BagsRow()))) then
		return ns.TF("{1} left", slots(free)) .. (greys > 0 and ns.TF(": sell {1} at the next vendor", grays(greys)) or ""), nil
	end
end

-- (kept RESTOCK_FOR seconds while you're within RESTOCK_MOVE yards, your bags and money as they were: it looks for the
-- nearest merchant, repairer, mailbox, ammo and food among every spawn, and the Next box asked twice a redraw; 2026-12-04,
-- the owner's profiler, Goldfang spikes to 77 ms)
local RESTOCK_FOR, RESTOCK_MOVE = 2, 30
local restockKey, restockAt, restockA, restockB, restockC
local realRestock
function ns.RestockLine()
	if not ns.db or ns.db.settings.restock == false then return nil end
	local pc, px, py
	if ns.PlayerWorld then pc, px, py = ns.PlayerWorld() end
	-- (what it says can change with: where you are, your free slots, greys and their worth, your gear's wear, ammo and
	-- food; all cheap to read, the searches for the nearest of each kind the dear part)
	local free, greys, value = ns.BagState()
	local file = UnitClass and select(2, UnitClass("player"))
	local k = table.concat({ tostring(pc), px and math.floor(px / RESTOCK_MOVE) or "-", py and math.floor(py / RESTOCK_MOVE) or "-",
		tostring(free), tostring(greys), tostring(value), string.format("%.2f", ns.WornShare() or 1),
		file == "HUNTER" and GetInventoryItemCount and tostring(GetInventoryItemCount("player", 0) or 0) or "-",
		tostring(foodCount and foodCount() or "-"), tostring(ns.BankCharacter and ns.BankCharacter() or "-") }, "|")
	local now = GetTime and GetTime() or 0
	if k == restockKey and restockAt and now - restockAt < RESTOCK_FOR then
		if restockA == nil then return nil end
		return restockA, restockB, restockC
	end
	restockKey, restockAt = k, now
	restockA, restockB, restockC = realRestock()
	if restockA == nil then return nil end
	return restockA, restockB, restockC
end
realRestock = function()
	local tl, tt = townLine()
	if tl then return tl, tt end
	local file = UnitClass and select(2, UnitClass("player"))
	if file == "HUNTER" and GetInventoryItemCount then
		local ammo = GetInventoryItemCount("player", 0) or 0
		if ammo < 200 then
			local t, yards = ns.NearestService("ammo")
			if t and yards <= RESTOCK_NEAR then
				return ns.TF("Ammo low ({1}) · {2}, {3} yd", ammo, t.who or "?", math.floor(yards + 0.5)), t, "ammo"
			end
		end
	end
	local food = (UnitLevel and UnitLevel("player") or 1) >= 6 and foodCount()
	if food and food < 5 then
		local t, yards = ns.NearestService("food")
		if t and yards <= RESTOCK_NEAR then
			return ns.TF("Food low ({1}) · {2}, {3} yd", food, t.who or "?", math.floor(yards + 0.5)), t, "food"
		end
	end
end

-- the death helper: as a ghost, the arrow points at your corpse (the game knows where it is); if it isn't on this
-- continent, at the nearest spirit healer
local function corpse()
	if not (C_DeathInfo and C_DeathInfo.GetCorpseMapPosition and C_Map and C_Map.GetBestMapForUnit) then return nil end
	local map = C_Map.GetBestMapForUnit("player")
	while map do   -- your map, then the ones it sits in (the corpse can be in the next zone)
		local pos = C_DeathInfo.GetCorpseMapPosition(map)
		if pos then
			local x, y = pos:GetXY()
			if x and y and (x > 0 or y > 0) then return { map = map, x = x * 100, y = y * 100 } end
		end
		local info = C_Map.GetMapInfo and C_Map.GetMapInfo(map)
		map = info and info.parentMapID ~= 0 and info.parentMapID or nil
	end
end

function ns.DeathCheck()
	local ghost = UnitIsGhost and UnitIsGhost("player")
	if not ghost then
		if ns.arrowOverride and ns.arrowOverride.clear == "alive" then ns.ArrowOverride(nil) end
		return
	end
	local c = corpse()
	if c then
		ns.ArrowOverride(c, "Your corpse", "run back to it: no resurrection sickness", "alive")
	else
		local t = ns.NearestService("spirit")
		if t then
			ns.ArrowOverride(t, "Spirit Healer", "your corpse is out of reach from here: the spirit healer brings you back " ..
				"(with resurrection sickness)", "alive")
		end
	end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_ALIVE", "PLAYER_UNGHOST", "PLAYER_DEAD", "PLAYER_ENTERING_WORLD" }) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function()
	if ns.db then ns.DeathCheck() end
end)
-- (2026-11-24 in game, the owner: "my corpse is not out of reach": just after you release, the game doesn't know where
-- your corpse is yet, and the spirit healer stayed the answer. A ghost without the corpse is looked at again every
-- DEATH_RECHECK seconds until it's found)
local DEATH_RECHECK = 2
local since = 0
f:SetScript("OnUpdate", function(_, dt)
	since = since + (dt or 0)
	if since < DEATH_RECHECK then return end
	since = 0
	if ns.db and ns.arrowOverride and ns.arrowOverride.title == "Spirit Healer" and UnitIsGhost and UnitIsGhost("player") then
		ns.DeathCheck()
	end
end)
ns.DeathFrame = f   -- (tests)
