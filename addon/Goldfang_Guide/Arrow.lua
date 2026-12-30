-- Goldfang's arrow (release plan 8b): on screen, pointing at the guide's current step (Guide.lua), with how far it is.
-- It only reads where you are and which way you face (C_Map.GetPlayerMapPosition, GetPlayerFacing), as any waypoint
-- arrow does; it works across zones on the same continent. Drag it to move it; Settings > Arrow or /gf arrow hides it.
local _, ns = ...

local GREY, WHITE, GREEN, GOLD = "|cff8d8b85", "|cffffffff", "|cff5fbf5f", "|cffffd200"
local ARRIVED = 10     -- yards: close enough, the arrow turns into a tick
-- a 3D arrowhead on the ground ahead of you, seen from behind and above, at 64 headings (tools/make_arrow.py; 2026-11-16:
-- the flat arrow "looks like it's pointing upwards and not forwards"): 8 x 8 frames, frame k turned k/64 of a circle left
local ARROW = "Interface\\AddOns\\Goldfang\\Assets\\arrow.png"   -- (a PNG needs its extension)
local FRAMES, COLS = 64, 8
local TICK = "Interface\\RaidFrame\\ReadyCheck-Ready"
local NEAR = 40        -- yards: the arrow turns green, you're nearly there (2026-12-07, the owner approved)
local frame, target, label, why
local passedIn   -- the step whose way in you've reached (ArrowUpdate): straight at it from then on
-- what the arrow shows now: its texts, texture, frame of the sheet, alpha and color are set only when they change
-- (2026-12-07: ArrowUpdate runs 20 times a second and set both texts, the texture and its frame every time)
local shown = {}

local function settings()
	ns.db.settings.arrowPos = ns.db.settings.arrowPos or {}
	return ns.db.settings.arrowPos
end

local function build()
	frame = CreateFrame("Frame", "GoldfangArrow", UIParent)
	frame:SetSize(84, 84)
	frame:SetFrameStrata("MEDIUM")
	frame:SetMovable(true)
	frame:SetClampedToScreen(true)
	frame:EnableMouse(true)
	frame:RegisterForDrag("LeftButton")
	frame:SetScript("OnDragStart", function() frame:StartMoving() end)
	frame:SetScript("OnDragStop", function()
		frame:StopMovingOrSizing()
		local p, _, rel, x, y = frame:GetPoint(1)
		local s = settings()
		s.point, s.rel, s.x, s.y = p, rel, x, y
	end)
	local s = settings()
	frame:SetPoint(s.point or "TOP", UIParent, s.rel or "TOP", s.x or 0, s.y or -140)
	local arrow = frame:CreateTexture(nil, "ARTWORK")
	arrow:SetSize(76, 76)
	arrow:SetPoint("TOP", 0, 0)
	arrow:SetTexture(ARROW)
	frame.arrow = arrow
	-- under it: how far and who, "120 yd · Mottled Boar" (2026-11-25, the trimmed default, the owner: "1/2/3/4/6 are
	-- good to go": the step, its coordinates and why it's the step went to the hover); a second line only when there's
	-- no distance to give (where it is, then), you're inside and it isn't, or the step is in a camp well over you
	local dist = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
	dist:SetPoint("TOP", arrow, "BOTTOM", 0, -8)   -- clear of its point when it points back at you
	if dist.SetShadowOffset then dist:SetShadowOffset(1, -1) end
	dist:SetJustifyH("CENTER")
	if dist.SetSpacing then dist:SetSpacing(2) end
	frame.dist = dist
	local text = frame:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	text:SetPoint("TOP", dist, "BOTTOM", 0, -3)
	text:SetWidth(280)
	text:SetJustifyH("CENTER")
	if text.SetShadowOffset then text:SetShadowOffset(1, -1) end
	frame.text = text
	frame:SetScript("OnEnter", function()
		if not GameTooltip then return end
		GameTooltip:SetOwner(frame, "ANCHOR_BOTTOM")
		for i, l in ipairs(ns.ArrowTip()) do
			if i == 1 then GameTooltip:AddLine(l, 1, 0.82, 0, true)
			elseif l:find("^Drag") then GameTooltip:AddLine(l, 0.6, 0.6, 0.6, true)
			else GameTooltip:AddLine(l, 1, 1, 1, true) end
		end
		GameTooltip:Show()
	end)
	frame:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
	local acc = 0
	frame:SetScript("OnUpdate", function(_, dt)
		acc = acc + (dt or 0)
		if acc < 0.05 then return end
		acc = 0
		-- (20 times a second: an error once, not every tick; 2026-12-05, the review)
		local ok, err = pcall(ns.ArrowUpdate)
		if not ok and ns.PathReportOnce then ns.PathReportOnce("arrow", err) end
	end)
	frame:Hide()
end

-- world position of a map point (x, y in 0-1): continent, north, west (yards)
-- (Common.lua's, a sum from the map's corners: the arrow, the guide and the services ask this many times a frame,
-- 2026-12-04's profiler. Goldfang, which the guide needs, always has it: its fallback went 2026-12-08)
local function world(mapID, x, y) return ns.WorldOf(mapID, x, y) end

-- (ns.WorldPos, ns.PlayerWorld: Common.lua)

-- where you are relative to the target: yards, the angle to turn the arrow (radians), or nil and why not
function ns.ArrowBearing(t)
	if not (t and C_Map and C_Map.GetBestMapForUnit) then return nil, nil, "no step" end
	local tmap = t.map or (ns.qdb and ns.qdb.maps and ns.qdb.maps[t.area])   -- (map: a UI map's point, your corpse)
	local mapID = C_Map.GetBestMapForUnit("player")
	local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if not ((tmap or t.world) and pos) then return nil, nil, "no position here" end
	local pc, pn, pw = world(mapID, pos:GetXY())
	local tc, tn, tw
	if t.world then   -- (a point in world yards: the way round, terrainVia below)
		tc, tn, tw = t.world[1], t.world[2], t.world[3]
	else
		tc, tn, tw = world(tmap, t.x / 100, t.y / 100)
	end
	if not (pc and tc) then return nil, nil, "no position here" end
	if pc ~= tc then return nil, nil, "on another continent" end
	local dn, dw = tn - pn, tw - pw
	local yards = math.sqrt(dn * dn + dw * dw)
	local bearing = math.atan2(dw, dn)                       -- 0 north, counter-clockwise, as GetPlayerFacing
	local facing = GetPlayerFacing and GetPlayerFacing() or 0
	if issecretvalue and issecretvalue(facing) then facing = 0 end
	return yards, bearing - (facing or 0)
end

local yardsText = ns.YardsText   -- (Common.lua)

-- the way round on foot (2026-12-01, the owner: stage 3 of the walking map, "work on improvements"): when the walk to
-- the step is ROUND_OVER times its straight line or more (mountains, a cliff, a lake in the way: Walk.lua's map of WoW
-- Forever's own terrain) and it's over ROUND_MIN yards, the arrow points ROUND_LOOK yards along the way, not over the
-- hill. Worked out again when the step changes or you've moved ROUND_CELL yards, at most every ROUND_EVERY seconds
local ROUND_OVER, ROUND_MIN, ROUND_LOOK, ROUND_CELL, ROUND_EVERY = 1.25, 120, 150, 50, 2
-- (not for one ROUND_MAX yards off or more: a flight or a boat, the travel steps'; 3,000 before 2026-12-05, when a search
-- that far took 180 ms in one go (a frame at a time since): the Barrens to Sun Rock, 3,260 yd, was drawn straight over
-- the hills. And no way found isn't looked for again for ROUND_NONE seconds)
local ROUND_MAX, ROUND_NONE = 6000, 30
local GRID_OVER = 1.0824   -- eight directions only: at worst 1 / cos(22.5 degrees) of the straight line
local ROUND_SAME = 8    -- yards: a target farther than this from the one a way was searched for is another one
local CITY_NEAR, CITY_WIDE = 150, 1800   -- yards: this near in a city (a map this wide at most) the walking map has no say
local ROUND_NEAR = 15   -- yards: closer, straight at it whatever (ARRIVED is 10)
local WAY_UP_OVER, WAY_UP_MIN = 3, 40   -- the way round this many times the line or more, the line this long: "a cliff is in the way"
local ROUND_STALE = 20   -- seconds: a target's way older than this isn't followed while its new one's searched (2026-12-05)
-- yards: within this of a target's way you're on it, and it's followed as it is, not searched again (2026-12-15, the
-- owner on the speed check: "wouldn't that fix reduce the amount of things happening if they all read from the same
-- source rather than calculating multiple times?": a new search for each 50-yard square you crossed, every 2 seconds
-- in a camp, for the way you were already on)
local ROUND_ON = 25
local ROUND_BACK = 30   -- yards: what's left of a way you're on may grow this much (a bend), no more: else it's behind you
-- yards from where it was searched: kept till then, then searched again from you (the last one shown meanwhile): a
-- shortcut you took, down a drop, is somewhere the old way doesn't know
local ROUND_AGAIN = 150
local ROUND_BEND, ROUND_OFF = 10, 8   -- yards: at a bend, the next one's shown; this far off the way you're not on it
-- what's left of a way ({ {n, w}, ... }) from you, along it from its piece nearest you
-- the piece of a way you're on (c: its cache entry, c.k the last one): the nearest, but not one behind a wall. Where the
-- way turns back round a cliff, the piece on its far side is nearer than the one you're on, and the arrow turned into
-- the cliff (Azshara 31,41: back and forth 210 yards short, for good; 2026-12-24, tools/arrow_walk.py). And while
-- you're on your piece you stay on it, till its end: where the way doubles back over itself two pieces are as near
local function onPiece(a, b, pn, pw)   -- (the point of a line nearest you, and how far, squared)
	local dn, dw = b[1] - a[1], b[2] - a[2]
	local len2 = dn * dn + dw * dw
	local s = len2 > 0 and math.max(0, math.min(1, ((pn - a[1]) * dn + (pw - a[2]) * dw) / len2)) or 0
	local n, w = a[1] + dn * s, a[2] + dw * s
	return n, w, (n - pn) ^ 2 + (w - pw) ^ 2
end
-- (a wall between you and a point of the way? Asked again once you've moved LOOK_STEP yards: the arrow looks every frame,
-- and a line over the walking map at each was a third of a walk's work, tools/speedcheck.py)
local LOOK_STEP = 5
local function shut(c, slot, piece, pn, pw, n, w)
	if not ns.WalkLineOpen then return false end
	local s = c[slot]
	if not (s and s.piece == piece and (s.n - pn) ^ 2 + (s.w - pw) ^ 2 < LOOK_STEP * LOOK_STEP) then
		if not s then s = {}; c[slot] = s end
		s.piece, s.n, s.w, s.shut = piece, pn, pw, ns.WalkLineOpen(c.cont, pn, pw, n, w) == false
	end
	return s.shut
end
function ns.WayPiece(c, pn, pw)
	local path = c.path
	local bk = ns.WalkNearestPiece and ns.WalkNearestPiece(path, pn, pw)
	local was = c.k or 1
	if not bk or was >= #path then return bk end
	-- (at its end: the next, and the one after when that's as short)
	while was < #path and (path[was + 1][1] - pn) ^ 2 + (path[was + 1][2] - pw) ^ 2 <= ROUND_BEND * ROUND_BEND do was = was + 1 end
	if bk ~= was and was < #path then
		local _, _, off = onPiece(path[was], path[was + 1], pn, pw)
		-- (back to one you've done only when you've left the way)
		local near = bk > was and ROUND_OFF or ROUND_ON
		if off <= near * near then bk = was
		else
			local at = math.min(bk, #path - 1)
			local n, w = onPiece(path[at], path[at + 1], pn, pw)
			if shut(c, "side", at, pn, pw, n, w) then bk = was end
		end
	end
	c.k = bk
	return bk
end
-- (the yards a way of this length by the search and this one drawn is said to be: terrainVia)
local function said(len, geom, yards) return yards * math.max(1, (len or 0) / geom / GRID_OVER) end
local function drawn(path)
	local g = 0
	for k = 2, #path do g = g + math.sqrt((path[k][1] - path[k - 1][1]) ^ 2 + (path[k][2] - path[k - 1][2]) ^ 2) end
	return math.max(g, 1)
end
local function restOf(c, pn, pw)
	local path, bk = c.path, ns.WayPiece(c, pn, pw)
	if not bk then return nil end
	local rest, x, y = 0, pn, pw
	for k = bk + 1, #path do
		rest = rest + math.sqrt((path[k][1] - x) ^ 2 + (path[k][2] - y) ^ 2)
		x, y = path[k][1], path[k][2]
	end
	return rest
end
local roundCache, roundN, ROUND_KEEP = {}, 0, 16
-- the walk from you to a target, round what's in the way: the one search for it (2026-12-04, the owner: "why arent the
-- minimap, main map, arrow, and route all not using the same path?"): the arrow points along it and the map and minimap
-- draw it (Pins.lua's way from you). Its cache entry ({ path = { {n, w}, ... }, len, cont }) when the walk is ROUND_OVER
-- times the straight line or more, or the straight line can't be walked (blocked), else nil; and true while it's still
-- being worked out
function ns.WayTerrain(t)
	if not (t and ns.WalkPath and ns.PlayerWorld and ns.WorldPos) then return nil end
	local pc, pn, pw = ns.PlayerWorld()
	local tc, tn, tw = ns.WorldPos(t)
	if not (pc and tc) or pc ~= tc then return nil end
	local straight = math.sqrt((tn - pn) ^ 2 + (tw - pw) ^ 2)
	if straight > ROUND_MAX then return nil end
	-- (closer than ROUND_MIN: the way round only when the straight line crosses a cliff or a ridge, so the arrow and the
	-- map's line agree at any distance. 2026-12-13 in game, the owner 66 yards under a vial spot on a Hillsbrad hilltop,
	-- the arrow straight up the cliff and the line round it: "I cant scale this hill, I thought we fixed this?")
	-- (or a camp well over you)
	local m1, m2 = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player") or nil, t.map or (ns.qdb and ns.qdb.maps and ns.qdb.maps[t.area])
	if IsIndoors and IsIndoors() then m1, m2 = nil, nil end   -- (inside: no camp to go round, Paths.lua's too)
	-- (nor on the way round to it: the line opens and closes by the yard near a wall, and the arrow turned back and forth
	-- with it. 2026-12-24)
	local now = GetTime and GetTime() or 0
	-- (by the target's 50-yard square: a walked route's nearest point moves as you do, and a key to the yard ran the
	-- search several times a second)
	local key = string.format("%d:%d:%d", tc, math.floor(tn / ROUND_CELL), math.floor(tw / ROUND_CELL))
	-- (each target's way, the last ROUND_KEEP of them: back to one a moment later, its way's still there)
	local c = roundCache[key]
	-- (someone else in the same square: a way of their own, the last one's followed only while it's searched. 2026-12-24,
	-- the Undercity: the arrow kept the way to the last one asked for, and stood at the wall between them)
	local same = c and (c.toN - tn) ^ 2 + (c.toW - tw) ^ 2 <= ROUND_SAME * ROUND_SAME
	local on = c and c.path and c.used and now - c.used <= ROUND_STALE and ns.WalkOffPath and ns.WalkOffPath(c.path, pn, pw) or nil
	local following = on and c.blocked and on <= ROUND_ON
	if straight < ROUND_NEAR and not following then return nil end
	if straight < ROUND_MIN and not following and not (ns.WalkLineOpen and ns.WalkLineOpen(tc, pn, pw, tn, tw) == false)
			and not (ns.CampAcross and ns.CampAcross(tc, pn, pw, tn, tw, m1, m2)) then return nil end
	-- (a wall ahead now, though there was none from where the way was searched: followed for that from here on. 2026-12-24,
	-- Thunder Bluff's rises: the way and the line in turns, 99 and 137 yards, for good)
	if straight < ROUND_MIN and on and on <= ROUND_ON then c.blocked = true end
	-- (ground you've walked straight over, or a step near you in a city: no wall of the walking map's in between, only a camp
	-- to go round. 2026-12-28 in game, the owner 72 yards from an auctioneer up an open path in Thunder Bluff, the arrow
	-- behind them, "180 yd · the way around": "find the arrow pointing the wrong way a lot these days". Its squares are 50
	-- yards and a city's ways a few: against the owner's own walked ground it called 74% of the short straight stretches
	-- walked in the Undercity blocked, Orgrimmar's 45%, Thunder Bluff's 28%, no more often the real detours; tools/arrow_truth.py)
	local city = straight < CITY_NEAR and m1 and m1 == m2 and ns.MapYards and ns.MapYards(m1)
	if (city and city.w > 0 and city.w < CITY_WIDE or ns.PathStraight and ns.PathStraight(t))
			and not (ns.CampAcross and ns.CampAcross(tc, pn, pw, tn, tw, m1, m2)) then return nil end
	local cell = math.floor(pn / ROUND_CELL) .. ":" .. math.floor(pw / ROUND_CELL)
	-- (on it: within ROUND_ON of it, followed in the last ROUND_STALE seconds, and what's left of it no more than when
	-- last looked (ROUND_BACK for a bend): a way you're walking. 2026-12-16 in game, the owner in Thousand Needles, the
	-- arrow "pointing backwards" at 2,030 yards the way around, the walk from there 791: a way searched from elsewhere
	-- went past him heading round a mesa, and was kept for being near)
	local onIt = false
	if same and c.path and ns.WalkOffPath and now - (c.used or c.at) <= ROUND_STALE and c.fromN
			and (pn - c.fromN) ^ 2 + (pw - c.fromW) ^ 2 <= ROUND_AGAIN * ROUND_AGAIN and (on or ns.WalkOffPath(c.path, pn, pw)) <= ROUND_ON then
		local rest = restOf(c, pn, pw)
		onIt = rest ~= nil and rest <= (c.rest or c.len or math.huge) + ROUND_BACK
		if onIt then c.rest = rest end
	end
	local fresh = c and (now - c.at < ROUND_EVERY or same and (c.cell == cell or (not c.path and now - c.at < ROUND_NONE) or onIt))
	-- (searched from somewhere else, long ago: straight meanwhile. Not the way you're following: every ROUND_AGAIN yards
	-- the arrow turned straight at the step, over the cliff, till the new search was done, and all through a fight, when
	-- none runs. 2026-12-24, tools/arrow_walk.py with searches that end late: one walk in eight)
	if c and not fresh and not on and now - c.at > ROUND_STALE then c = nil end
	if not fresh then
		local function search()
			return ns.CampWay(ns.WalkPathOut or ns.WalkPath, tc, pn, pw, tn, tw, m1, m2)
		end
		local function keep(path, len)
			-- (on the way you were given and nearer by it, and the new one isn't clearly shorter, or there's none: halfway up a
			-- lift or over a bridge the map, seen from above, has you at its foot, and the way from there went all the way
			-- round, or back to the foot first. The one you're on stays; no nearer since the last look, the new one is taken.
			-- 2026-12-24, tools/arrow_walk.py)
			-- (both by the yards they're said to be: by the search's cells, 150 in the Undercity, drawn round its walls 511,
			-- it was taken for the 256 left of the one before)
			local old = roundCache[key]
			local geom = path and drawn(path) or nil
			-- (followed a moment ago, that is: a way there from minutes back, its end 21 yards off across a cliff in the Burning
			-- Steppes, was kept over the 3,194 yards there are to walk. 2026-12-24)
			if old and old.path and same and now - (old.used or 0) <= ROUND_STALE and ns.WalkOffPath and ns.WalkOffPath(old.path, pn, pw) <= ROUND_ON then
				local rest = restOf(old, pn, pw)
				if rest and rest < old.left - ROUND_BACK and (not len or said(len, geom, geom) > said(old.len, old.geom, rest) - ROUND_BACK) then
					old.at, old.cell, old.fromN, old.fromW = GetTime and GetTime() or 0, cell, pn, pw
					old.left, old.rest = rest, rest
					return old
				end
			end
			if roundN >= ROUND_KEEP then roundCache, roundN = {}, 0 end
			if not roundCache[key] then roundN = roundN + 1 end
			-- (the straight line crosses a ridge or a cliff: the way round however little longer, Walk.lua's WalkLineOpen)
			local blocked = path and ns.WalkLineOpen and ns.WalkLineOpen(tc, pn, pw, tn, tw) == false
			-- (camp: what the way goes round when the ground's open: the arrow says so)
			local camp = path and not blocked and ns.CampAcross and ns.CampAcross(tc, pn, pw, tn, tw, m1, m2) or nil
			roundCache[key] = { cell = cell, at = GetTime and GetTime() or 0, path = path, len = len, cont = tc,
				blocked = blocked or camp ~= nil, camp = camp, fromN = pn, fromW = pw, toN = tn, toW = tw,
				round = len ~= nil and len >= straight * ROUND_OVER }
			-- (geom: the drawn line's own length, a little shorter than the search's, or longer over a mesa's bridges; what's
			-- left of it is measured against it. Against the search's, a way up a mesa was never "still on it": searched
			-- again every ROUND_EVERY seconds, back to its foot each time)
			if path then roundCache[key].geom, roundCache[key].left, roundCache[key].rest = geom, geom, geom end
			if ns.WayFound then ns.WayFound() end   -- (the map draws it: Pins.lua)
			return roundCache[key]
		end
		if ns.WalkLater then
			-- (a frame at a time, Walk.lua, 2026-12-02, the stutter; one at a time, so never more than one search
			-- running however often the target changes: this target's last way meanwhile, else straight at it)
			-- (first in the queue: the way you're following, before the lines and the map's later legs)
			ns.WalkLater("arrow", search, keep, true)
			if not c then return nil, true end
		else
			c = keep(search())
		end
	end
	-- (a way round by its length against the line from where it was searched: against the line from here, shorter as you
	-- walk, every way was one sooner or later, and the arrow turned back to it. 2026-12-24, Ironforge: 441 yards for 410,
	-- then for 353)
	if not (c.path and c.len and (c.round or c.blocked)) then return nil end
	c.used = now
	return c
end

local function terrainVia(t)
	local c = ns.WayTerrain(t)
	if not c then return nil end
	local _, pn, pw = ns.PlayerWorld()
	local tc = c.cont
	-- (its next bend, or ROUND_LOOK along the straight to it: the way's points are where it bends, Walk.lua's smooth way,
	-- so the nearest point can be well behind you while you're on the line to the next. Never past a bend you haven't
	-- reached (ROUND_BEND yards): ROUND_LOOK along the way whatever its bends pointed over the corner the way goes round,
	-- into the cliff. 2026-12-24, the play review, each walk followed where the arrow points, tools/arrow_walk.py)
	local bk = ns.WayPiece(c, pn, pw)
	if not bk or bk >= #c.path then return nil end   -- (at its end: straight at it, not at yourself)
	local aimX, aimY
	-- (off the line, and what's between you and its next bend can't be walked: back to it first)
	local b = c.path[bk + 1]
	local ln, lw, off = onPiece(c.path[bk], b, pn, pw)
	if off > ROUND_OFF * ROUND_OFF and shut(c, "ahead", bk, pn, pw, b[1], b[2]) then
		aimX, aimY = ln, lw
	end
	-- (and what's left of the walk from you along it: the distance shrinks as you go, where c.len was the length from
	-- where the search began, which stood still for 50 yards at a time; the pathing review, 2026-12-15)
	local rest, rx, ry = 0, pn, pw
	for k = bk + 1, #c.path do
		local p = c.path[k]
		local d = math.sqrt((p[1] - pn) ^ 2 + (p[2] - pw) ^ 2)
		if not aimX then
			if d >= ROUND_LOOK then
				aimX, aimY = pn + (p[1] - pn) * ROUND_LOOK / d, pw + (p[2] - pw) * ROUND_LOOK / d
			elseif d >= ROUND_BEND or k == #c.path then
				aimX, aimY = p[1], p[2]
			end
		end
		rest = rest + math.sqrt((p[1] - rx) ^ 2 + (p[2] - ry) ^ 2)
		rx, ry = p[1], p[2]
	end
	-- (the drawn line's own yards. The search counts from cell to cell, up to GRID_OVER times what's walked: by its
	-- length the number jumped up by 150 yards and more when a line turned into the same line as a way, and the arrow
	-- said 9.5% more than was walked over 5,084 walks. 2026-12-24. Over that it's water, counted for the slower going:
	-- in slow, for the minutes, not the yards. "750 yd" on the line over it, then "936" with 736 to go, in the Wetlands)
	return { world = { tc, aimX, aimY }, kind = c.camp and "danger" or "terrain", camp = c.camp, total = rest,
		slow = said(c.len, c.geom, rest) }
end
ns.ArrowTerrainVia = terrainVia   -- (tests)

-- show the sheet's frame for this turn (radians, anticlockwise = left), or the whole of another texture
local function aim(turn)
	local a = (turn or 0) % (2 * math.pi)
	local k = math.floor(a / (2 * math.pi) * FRAMES + 0.5) % FRAMES
	if shown.tex ~= ARROW then frame.arrow:SetTexture(ARROW); shown.tex, shown.k = ARROW, nil end
	if k ~= shown.k then
		local col, row = k % COLS, math.floor(k / COLS)
		local rows = math.ceil(FRAMES / COLS)
		frame.arrow:SetTexCoord(col / COLS, (col + 1) / COLS, row / rows, (row + 1) / rows)
		shown.k = k
	end
	return k
end
local function tick()
	if shown.tex ~= TICK then
		frame.arrow:SetTexture(TICK)
		frame.arrow:SetTexCoord(0, 1, 0, 1)
		shown.tex, shown.k = TICK, nil
	end
end
local function setDist(s) if s ~= shown.dist then shown.dist = s; frame.dist:SetText(s) end end
local function setText(s) if s ~= shown.text then shown.text = s; frame.text:SetText(s) end end
local function setAlpha(a) if a ~= shown.alpha then shown.alpha = a; frame.arrow:SetAlpha(a) end end
-- green in the last NEAR yards: one color change as you cross it, not one a tick
local function setGreen(on)
	if on == shown.green then return end
	shown.green = on
	if on then frame.arrow:SetVertexColor(0.45, 1, 0.45) else frame.arrow:SetVertexColor(1, 1, 1) end
end
-- you're at the guide's step (the tick): Buttons.lua's item button pulses on a step with an item to use, told only when
-- it changes (2026-12-07, the owner approved "use it here"; never a tick)
local function setArrived(on)
	on = on == true
	if on == (shown.arrived == true) then return end
	shown.arrived = on
	if ns.GuideItemCue then pcall(ns.GuideItemCue, on) end
end

-- the yards the arrow shows, rounded so the text changes a few times a walk, not each tick: to the yard under 100, to
-- 5 under 1,000, to 10 past that
local function roundYards(y)
	if y < 100 then return math.floor(y + 0.5) end
	if y < 1000 then return math.floor(y / 5 + 0.5) * 5 end
	return math.floor(y / 10 + 0.5) * 10
end
ns.ArrowRoundYards = roundYards   -- (tests)
-- "320 yd · ~40 s" (2026-12-07, the owner approved time next to distance), at the guide's pace (Travel.lua's
-- ns.TravelPace), looked at again every PACE_EVERY seconds, not each tick
local PACE_EVERY = 5
local paceNow, paceAt
local function howFar(y)
	local now = GetTime and GetTime() or 0
	if not paceNow or not paceAt or now - paceAt > PACE_EVERY then
		paceNow, paceAt = ns.TravelPace and ns.TravelPace() or nil, now
	end
	local t = ns.WalkTimeText and ns.WalkTimeText(y, paceNow)
	return yardsText(y) .. (t and (" · " .. t) or "")
end
ns.ArrowHowFar = howFar   -- (tests)
ns.ArrowFrame = function(turn)   -- (for the tests: which frame a turn shows)
	local a = (turn or 0) % (2 * math.pi)
	return math.floor(a / (2 * math.pi) * FRAMES + 0.5) % FRAMES
end

local function place()
	if not target then return "" end
	local zone = target.area and ns.ZoneShown and ns.ZoneShown(target.area)   -- (as the game names it: words to show)
	return zone and string.format("%s %.1f, %.1f", zone, target.x, target.y) or ""
end

-- who or what it points at: the step's mob or NPC, else the step ("Your corpse", a /gf near service)
local function who()
	local w = target and target.who ~= "" and target.who or label
	-- (one that walks a path: look along it, 2026-11-23; downstairs or upstairs, 2026-11-27: QuestDB.lua's words)
	if w and target and ns.WhoWords then w = ns.WhoWords(target, w)
	elseif w and target and target.walks then w = w .. " (walks a path)" end   -- (look along it: on hover)
	return w
end

-- ---------------------------------------------------------------- an NPC that walks a route
-- 2026-11-27, the owner (Deathguard Bartholomew by Brill): the game shows an addon no NPC's place, so the arrow points at
-- the nearest point of the route they walk, and once you're on it, along it: round a loop the other way (you meet them
-- coming), up and down a path towards its far end and back
local ROUTE_NEAR = 30   -- yards from the route: on it, the arrow goes along it
local ROUTE_LOOK = 25   -- yards along the route ahead of you it points at
local ROUTE_END = 6     -- yards from a there-and-back route's end: turn round
local sweep = {}        -- a there-and-back route's way you're going (by its first point): 1 to its end, -1 back

-- where to look along the step's route (target.route: Guide.lua): a point {map, x, y, area}, whether you're on the route,
-- and how far it is from you (yards); nil when you're not on its map
function ns.RouteAim(t)
	local r = t and t.route
	local pts = r and r.pts
	local tmap = pts and ns.qdb and ns.qdb.maps and ns.qdb.maps[r.area]
	local size = tmap and ns.MapYards and ns.MapYards(tmap)
	local pos = size and C_Map and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(tmap, "player")
	if not (pos and size.w > 0 and size.h > 0 and #pts >= 4) then return nil end
	local px, py = pos:GetXY()
	if not (px and py) or (px == 0 and py == 0) then return nil end
	local sx, sy = size.w / 100, size.h / 100   -- (yards a map percent across and down)
	px, py = px * 100 * sx, py * 100 * sy
	local Y = r._y   -- (the route in yards, kept on it)
	if not Y or r._for ~= tmap then
		Y = {}
		for i = 1, #pts - 1, 2 do Y[#Y + 1] = pts[i] * sx; Y[#Y + 1] = pts[i + 1] * sy end
		r._y, r._for = Y, tmap
	end
	local m = #Y / 2
	local segs = r.loops and m or m - 1
	local best, bk, bx, by
	for k = 1, segs do
		local b = k % m + 1
		local ax, ay, cx, cy = Y[2 * k - 1], Y[2 * k], Y[2 * b - 1], Y[2 * b]
		local dx, dy = cx - ax, cy - ay
		local len = dx * dx + dy * dy
		local u = len > 0 and math.max(0, math.min(1, ((px - ax) * dx + (py - ay) * dy) / len)) or 0
		local x, y = ax + u * dx, ay + u * dy
		local d = (x - px) ^ 2 + (y - py) ^ 2
		if not best or d < best then best, bk, bx, by = d, k, x, y end
	end
	if not best then return nil end
	local on = best <= ROUTE_NEAR * ROUTE_NEAR
	if on then
		local function gap(i, j) return math.sqrt((Y[2 * i - 1] - Y[2 * j - 1]) ^ 2 + (Y[2 * i] - Y[2 * j]) ^ 2) end
		local dir = -1   -- (round a loop: against the way they walk it, the data's order)
		if not r.loops then
			-- up and down: on towards the end you're going to, turning at it (the far end, the first time)
			local toStart = math.sqrt((bx - Y[2 * bk - 1]) ^ 2 + (by - Y[2 * bk]) ^ 2)
			for k = 1, bk - 1 do toStart = toStart + gap(k, k + 1) end
			local toEnd = math.sqrt((bx - Y[2 * bk + 1]) ^ 2 + (by - Y[2 * bk + 2]) ^ 2)
			for k = bk + 1, m - 1 do toEnd = toEnd + gap(k, k + 1) end
			local key = r.area .. ":" .. pts[1] .. "," .. pts[2]
			dir = sweep[key] or (toEnd >= toStart and 1 or -1)
			if dir == 1 and toEnd <= ROUTE_END then dir = -1 elseif dir == -1 and toStart <= ROUTE_END then dir = 1 end
			sweep[key] = dir
		end
		local left, x, y = ROUTE_LOOK, bx, by
		local v = dir == 1 and (bk % m + 1) or bk   -- (the next point that way)
		for _ = 1, 2 * m + 2 do
			local vx, vy = Y[2 * v - 1], Y[2 * v]
			local d = math.sqrt((vx - x) ^ 2 + (vy - y) ^ 2)
			if d >= left then
				if d > 0 then x, y = x + (vx - x) * left / d, y + (vy - y) * left / d end
				break
			end
			x, y, left = vx, vy, left - d
			if not r.loops and ((dir == 1 and v == m) or (dir == -1 and v == 1)) then break end   -- (its end)
			v = dir == 1 and (v % m + 1) or (v == 1 and m or v - 1)
		end
		bx, by = x, y
	end
	return { map = tmap, area = r.area, x = bx / sx, y = by / sy }, on, math.sqrt(best)
end

-- the why, when it says something (2026-11-25, the owner: on hover, and only when it's useful: "your log is full",
-- "flying saves 4 min", not "here in Durotar, on your route"). The route's own order isn't news; the rest is kept.
-- Each part of an "a · b" why is judged on its own
local ROUTE_ORDER = { "^here in .+, on your route$", "^next on your route", "^your starting zone", "^then, in ",
	"^after that, on your route$", "^then .+, the best for your level$", "^staying in " }
function ns.UsefulWhy(s)
	if type(s) ~= "string" or s == "" then return nil end
	local keep = {}
	for part in (s .. " · "):gmatch("(.-) · ") do
		local news = part ~= ""
		for _, pat in ipairs(ROUTE_ORDER) do if part:find(pat) then news = false; break end end
		if news then keep[#keep + 1] = part end
	end
	return #keep > 0 and table.concat(keep, " · ") or nil
end

-- the arrow's hover: the step, who and where it is (coordinates), why (when it's useful), and how to move, skip or hide
function ns.ArrowTip()
	local t = { label or "Goldfang guide" }
	local w = target and target.who ~= "" and target.who or nil
	local at = place()
	if w and w ~= label then t[#t + 1] = w .. (at ~= "" and (" · " .. at) or "") elseif at ~= "" then t[#t + 1] = at end
	if target and target.floor and ns.FloorWords then t[#t + 1] = ns.FloorWords(target.floor, 2) end
	if target and target.walks then
		t[#t + 1] = (target.route and target.route.loops)
			and "Walks a loop: the arrow takes you against their direction, so you meet them sooner"
			or "Walks a path: the arrow takes you along it to the end and back, so you meet them"
	end
	if target and target.unknown then t[#t + 1] = "No exact spot in our data yet: look around here. Your play helps fill this in." end
	local camp = shown.camp
	if camp then
		t[#t + 1] = string.format("%s: level %s%s", camp.e and "Elite camp" or "Camp",
			camp.lo == camp.hi and camp.lo or (camp.lo .. "-" .. camp.hi), camp.name and (" " .. camp.name) or "")
	end
	local useful = ns.UsefulWhy(why)
	if useful then t[#t + 1] = "Why: " .. useful end
	t[#t + 1] = "Drag to move. Skip: the guide box's Skip, or right-click its step. Hide it: " ..
		(ns.SettingPath and ns.SettingPath("display", "Arrow") or "Details > Settings > Display > Arrow")
	return t
end

-- who the arrow names, worked out once a target (ns.WhoWords builds it): the target it was for, and the words
local nameFor, nameLabel, nameNow, tailNow
-- the camp the step is in (Danger.lua), looked at again when the target changes or every CAMP_EVERY seconds
local CAMP_EVERY = 5
local campFor, campAt, campNow

-- the walk the arrow shows when it goes a way round (a door, a camp, the terrain): the target it was for and its yards.
-- The guide box's place line says the same (2026-12-12 in game, the owner at Shadowfang Keep: the box "728 yd · ~1 min
-- 40 s", the straight line, under the arrow's "1,000 yd · ~2 min 20 s the way around": "Is this right?")
local walkFor, walkYards, walkSlow
-- (... and the yards its minutes are worked out from: more where you swim)
function ns.ArrowWalkYards(w)
	if not (w and walkFor and frame and frame:IsShown()) then return nil end
	if walkFor == w or (walkFor.x == w.x and walkFor.y == w.y and walkFor.area == w.area and walkFor.map == w.map) then
		return walkYards, walkSlow
	end
	return nil
end

-- the way from you to t, by the arrow's rules: the one decision the arrow follows and the map and minimap draw
-- (2026-12-16, the guide review's stage 3, the owner: "start the shared path builder"; the map's leg from you had rules
-- of its own for doors, learned routes and camps, and drew a straight line while the arrow went the way around).
-- Returns via (the next point to head for: { map, x, y, kind = "door" | "route" | "danger" | "terrain", into, camp,
-- world, total }, or nil: straight), aimAt (t, or a walked route's point), true when a way in was reached now (the
-- arrow then has done with it for this step), and true when you're on the walked route of one who walks it. Reads,
-- changes nothing
function ns.WayFromYou(t)
	if not t then return nil, t, false end
	-- on the way (Paths.lua): the way out of where you are, or the next bend of a route you've walked. This runs 20
	-- times a second: if that fails, straight at the step, and the error is reported once, not a popup every tick
	-- (2026-11-22, reviewing the learning)
	local via
	if ns.PathVia then
		local ok, v = pcall(ns.PathVia, t)
		if ok then via = v elseif ns.PathReportOnce then ns.PathReportOnce("the arrow's way (Paths.lua)", v) end
	end
	-- the way in only while it's on the way and not yet reached (2026-11-25 in game, the owner: "this arrow is pointing
	-- to the wrong place": Devrak at the Crossroads, out in the open beside the inn you'd been in, sent you 66 yd off to
	-- a door, and at it, still outside, "2 yd the way in" for good). A door no nearer the step than you are isn't its
	-- way in; one you've reached is done with for this step (you're in, or the step wasn't indoors after all)
	local reachedIn = false
	if via and via.kind == "door" and via.into then
		if passedIn == t then
			via = nil
		else
			local dv = ns.ArrowBearing(via)
			local dt = ns.ArrowBearing(t)
			local vc, vn, vw = ns.WorldPos(via)
			local tc, tn, tw = ns.WorldPos(t)
			local apart = vc and tc and vc == tc and math.sqrt((vn - tn) ^ 2 + (vw - tw) ^ 2) or nil
			if dv and dv <= ARRIVED then
				reachedIn, via = true, nil
			elseif apart and dt and apart > dt - ARRIVED then
				via = nil
			end
		end
	end
	-- one that walks a route: its nearest point, and along it once you're on it (ns.RouteAim; reported once if it fails)
	local aimAt, onRoute = t, false
	if not via and t.route then
		local ok, p, on = pcall(ns.RouteAim, t)
		if ok and p then aimAt, onRoute = p, on
		elseif not ok and ns.PathReportOnce then ns.PathReportOnce("the arrow along a walked route", p) end
	end
	-- (and round what's in the way on foot: terrainVia; not along a walked route you're on)
	if not via and not onRoute then
		local ok, v = pcall(terrainVia, aimAt)
		if ok then via = v elseif ns.PathReportOnce then ns.PathReportOnce("the arrow's way round (Walk.lua)", v) end
	end
	return via, aimAt, reachedIn, onRoute
end

function ns.ArrowUpdate()
	if not (frame and frame:IsShown()) then return end
	walkFor = nil
	local via, aimAt, reachedIn, onRoute = ns.WayFromYou(target)
	if reachedIn then passedIn = target end
	local yards, turn, whyNot = ns.ArrowBearing(via or aimAt)
	if nameFor ~= target or nameLabel ~= label then
		nameFor, nameLabel, nameNow = target, label, who()
		-- (who on a line of its own under the distance: on one line with it, the way and the time, it ran wide;
		-- 2026-12-07 in game, the owner: "this feels quite wide, would be better on multiple lines?")
		tailNow = nameNow and ("\n" .. WHITE .. nameNow .. "|r") or ""
	end
	local name, tail = nameNow, tailNow
	if via and yards then
		aim(turn)
		setAlpha(1)
		setGreen(false)
		setArrived(false)
		-- (the way in: a step found indoors, 2026-11-22, the owner: quest givers inside buildings, the arrow should go to
		-- the door first)
		-- (2026-12-07, the text audit: a short instruction after the yards, "66 yd · to the door"; "along your route" said
		-- how the arrow works, not anything to do)
		local how = via.kind == "door" and (via.into and "to the door" or "out the door")
			or (via.kind == "danger" and ns.DangerWords and ns.DangerWords(via.camp))
			or (via.kind == "terrain" and "the way around") or nil
		-- (the way round much longer than the line: a cliff or a mesa is in between, said so, 2026-12-18 in game, the owner
		-- 122 yards under Lakota Windsong's cliff, the arrow behind him "870 yd · the way around": "another bad path". It
		-- was the way up, by a bridge from the north; nothing said why it went back)
		if via.kind == "terrain" and via.total then
			local pc, pn, pw = ns.PlayerWorld()
			local tc, tn, tw = ns.WorldPos(aimAt)
			local line = pc and tc and pc == tc and pn and tn and math.sqrt((tn - pn) ^ 2 + (tw - pw) ^ 2) or nil
			if line and line >= WAY_UP_MIN and via.total >= WAY_UP_OVER * line then
				how = string.format("a cliff is in the way · %s in a line", yardsText(roundYards(line)))
			end
		end
		shown.camp = via.kind == "danger" and via.camp or nil
		-- (the whole walk: the way round's own length, else to the bend and on from it to the step)
		local total = via.total
		if not total then
			local vc, vn, vw = ns.WorldPos(via)
			local tc, tn, tw = ns.WorldPos(aimAt)
			total = (vc and tc and vc == tc) and (yards + math.sqrt((vn - tn) ^ 2 + (vw - tw) ^ 2)) or yards
		end
		walkFor, walkYards, walkSlow = target, total, via.slow or total
		local ry = roundYards(total)
		if ry ~= shown.ry or how ~= shown.how or tail ~= shown.tail or shown.mode ~= "via" then
			shown.ry, shown.how, shown.tail, shown.mode = ry, how, tail, "via"
			setDist(GOLD .. howFar(ry) .. "|r" .. tail)
		end
		setText(how and (GREY .. how .. "|r") or "")   -- (the way: under who, small)
		return
	end
	-- indoors, a kill or collect step isn't "here" by distance alone: it's through a wall or the roof (2026-11-22)
	-- (unless it's indoors too: found there, Learn.lua)
	-- (nor where you've walked indoors yourself: the cave you're standing in. 2026-12-08 in game, the owner 5 yards from
	-- Goggeroc's spot in a Boulderslide Ravine cave, told "It's outside: head out the door": a mob that's summoned there
	-- has no spawn to mark it inside, Paths.lua's indoor squares do)
	local inside = target and target.objective and not target.inside and IsIndoors and IsIndoors()
	if inside and ns.PathIndoorAt then
		local tmap = target.map or (ns.qdb and ns.qdb.maps and ns.qdb.maps[target.area])
		if tmap and target.x and target.y and ns.PathIndoorAt(tmap, target.x, target.y) then inside = false end
	end
	if not yards then
		aim(0)
		setAlpha(0.3)
		setGreen(false)
		setArrived(false)
		shown.mode, shown.camp = nil, nil
		-- (over the sea with no way there in the steps: you've skipped it, or none is known)
		if whyNot == "on another continent" then whyNot = "It's on another continent, and Goldfang\nhas no boat or zeppelin to suggest." end
		setDist(GREY .. (whyNot or "") .. "|r")
		local at = place()   -- (no distance: where it is, then)
		setText((name and (WHITE .. name .. "|r") or "") .. ((name and at ~= "") and (GREY .. " · |r") or "") .. GOLD .. at .. "|r")
		return
	end
	setAlpha(1)
	if not (yards > ARRIVED and not onRoute) then shown.mode = nil end   -- (the yards' line is set again when you go on)
	if onRoute then
		-- on the route: no "You're here" (they may be anywhere on it), the way along it
		aim(turn)
		setGreen(false)
		setArrived(false)
		setDist(GOLD .. "On their path|r" .. tail)
		-- (2026-12-01 in game, the owner: "follow what?": it's the path they walk, so it says so; the arrow points along it)
		setText(GREY .. "follow the arrow to meet them" .. "|r")
	elseif yards <= ARRIVED and inside then
		aim(turn)
		setGreen(false)
		setArrived(false)
		setDist(GREY .. "It's outside: head out the door|r")
		setText(name and (WHITE .. name .. "|r") or "")
	elseif yards <= ARRIVED then
		local o = ns.arrowOverride
		if o and o.t == target and o.clear == "arrive" then   -- /gf near: there, back to the guide
			if ns.Print then ns.Print("Arrived: " .. (label or "there") .. ".") end
			ns.ArrowOverride(nil)
			return
		end
		tick()
		setGreen(false)
		setArrived(not ns.arrowOverride)   -- (the guide's step, not a vendor the arrow was sent to)
		setDist(GREEN .. "You're here|r" .. tail)
		-- (over or under you: the stairs, 2026-11-27: the Brill inn's cellar is right under the bar)
		local fl = target and target.floor and ns.FloorWords and ns.FloorWords(target.floor, 3)
		setText(fl and (GOLD .. fl .. "|r") or "")
	else
		aim(turn)
		setGreen(yards <= NEAR)
		setArrived(false)
		-- (the step is in a camp well over you: no way round it, so say so, Danger.lua; on its own line under the
		-- distance, "Elite camp · level 18-19", the mob on hover: 2026-11-27, the owner, of "1,017 yd · Kreenig
		-- Snarlsnout · among the level 18-19 elite Razormane Berserker" on one line: "is a lot of text for one line";
		-- 2026-12-07, the text audit: one phrase for danger everywhere)
		local now = GetTime and GetTime() or 0
		if campFor ~= target or not campAt or now - campAt > CAMP_EVERY then
			local tmap = target and (target.map or (ns.qdb and ns.qdb.maps and ns.qdb.maps[target.area]))
			campFor, campAt, campNow = target, now, tmap and ns.DangerAt and ns.DangerAt(tmap, target.x, target.y) or nil
		end
		local camp = campNow
		shown.camp = camp
		local warn = camp and ("|cffff7f50" .. (camp.e and "Elite camp" or "Camp") .. " · level "
			.. (camp.lo == camp.hi and camp.lo or (camp.lo .. "-" .. camp.hi)) .. "|r")
			or (target and target.unknown and (GREY .. "No exact spot: search near here|r")) or ""
		local ry = roundYards(yards)
		if ry ~= shown.ry or tail ~= shown.tail or shown.mode ~= "go" then
			shown.ry, shown.tail, shown.mode = ry, tail, "go"
			setDist(GOLD .. howFar(ry) .. "|r" .. tail)
		end
		setText(warn)
		return
	end
	shown.camp = nil
end

-- point the arrow at a step: { area, x, y } in the quest database's zone and percent coordinates, or nil to hide it
-- where the arrow points now, and its title (the agreement tests: every surface names the same step)
function ns.ArrowNow() return target, label end
function ns.ArrowTarget(t, title, reason)
	if not ns.db then return end
	target, label, why = t, title, reason
	local on = t ~= nil and ns.db.settings.arrow ~= false and not ns.InstanceKind()
	if not on then
		if frame then frame:Hide() end
		setArrived(false)
		return
	end
	if not frame then build() end
	frame:Show()
	ns.ArrowUpdate()
end

function ns.ArrowShown() return frame ~= nil and frame:IsShown() end
