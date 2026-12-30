-- Goldfang Guide: the rules that order the steps a pass has found (Guide.lua's GuideSteps calls each, through ns):
-- the zone, your class quests, re-planning from where you are, the step you're walking to held, the hearth first,
-- hand-ins first, a camp's quests together, a quest to take beside you, objectives right here, a timed quest's clock
-- (a giver who isn't there: GuideWatch.lua). Split from Guide.lua 2026-12-05 (GuideRoute.lua says how).
local _, ns = ...
local GS = ns.GuideShared
-- (GuideRoute.lua's)
local stays, heldAt, myArea = GS.stays, GS.heldAt, GS.myArea

-- which zone to quest in (2026-11-16, the owner's choice: "value, with a travel margin"): stay where you are unless
-- another zone pays MARGIN more gold per level for what's left in it; a zone is only worth the trip with MIN_LEFT of a
-- level's XP left in it (never across the map for one quest)
local MARGIN, MIN_LEFT = 0.25, 0.3
-- the route is a journey (wowgold.journey, 2026-11-23): its own order of zones, not a choice between them as you go
-- (the "value, with a travel margin" choice above stays for older quest data, which is a set of zones to pick from)
local JOURNEY = true
local TRAVEL_MIN = 8   -- minutes: getting to another zone (the fast path's XP per minute)

local NEAR_OBJ, NEAR_GIVER = 100, 60   -- yards: "while you're here"
local MATE_NEAR = 400   -- yards: a quest sharing an objectives step, taken this near you, is taken before it's done
local HUB_NEAR = 150    -- yards: a quest to take this near you comes before objectives right beside you

-- (2026-11-25 review, the play-through: 120 left Kharanos's Frostmane Hold and Bitter Rivals at 140-150 yd, and Elwynn's
-- A Bundle of Trouble at 127, for a step 560 yd off: a town is bigger than 120 yards. 150, not the review's 200: the
-- play-through to 12 at 200 was ~1 min slower for the Dwarf and 1.5 for the Night Elf than at 150, same for the rest)
-- (the at-hand limits here and in Leave.lua as a walk's time, farther once you ride, Travel.lua's ns.TravelPace: tried
-- 2026-12-16, the guide review's stage 6, 14 of 23 race and class pairs slower to 60, a Night Elf druid 1.2 h, a Troll
-- hunter 0.7, 9 quicker by 0.5 h at most. They stay yards: what they weigh is the route's trip back, not your pace)
local HANDIN_NEAR = 150   -- yards: a quest ready to hand in this close comes first (you're in town)...
local HANDIN_DETOUR = 0.3 -- ...or farther, when stopping there on the way to the next step adds this share of that walk
ns.HANDIN_NEAR = HANDIN_NEAR   -- (the catch-up card's finish part counts its hand-ins as near the same: CatchUp.lua)

-- (TAKE_NEAR 150 -> 300, 2026-12-03: with RED_GAP 5, 0.1 to 0.4 h quicker to 60 for each of the four races; solo the same)
local TAKE_FAR, TAKE_NEAR, TAKE_SCAN = 600, 300, 40   -- yards, yards, steps: a quest to take this near first (GuideSteps)
-- ...and one right beside you before a shorter walk (2026-11-27, the play-through's "away and back": a giver within 40
-- yards while the guide sent you 200-300 off, and back for it after)
local TAKE_MID, TAKE_HERE = 150, 40
local OBJ_WIDE = 250   -- yards: objectives this near go first when the step is TAKE_FAR off (and 4 times as far)
-- your class quests (2026-11-25 review, the play-through: every class step on your map went first and every one elsewhere
-- next, so an Orc at Sen'jin was sent 2,300 yd to Skull Rock with the Sen'jin accepts 47 yd away, and a Human warrior
-- 1,738 yd to Goldshire with an accept 35 yd off): one within CLASS_HERE yards still comes first (2026-11-24, the owner:
-- the next warlock quest was right at the hand-in and the guide walked off), the rest go in just after the route's first
-- step within CLASS_PASS of them (else after the zone's steps): so never ahead of the step you're at
local CLASS_HERE, CLASS_PASS = 300, 300
local CLASS_SCAN = 40   -- route steps looked at for where it passes a class quest (each is a where worked out)
-- (...and one in a zone far over you waits, ns.ZoneOver: 2026-12-23, the advice review: a paladin of 10 in Dun Morogh sent
-- to Duskwood once done where they stood)
local CLASS_FAR_SCAN = 400   -- ...and for one in another zone, the route's steps until it gets there (2026-12-01)
-- ...but your class mount's quests at 40 (a paladin's Warhorse, a warlock's Felsteed: no gold and no riding needed, the
-- mount and its riding with them; wowgold.goldmethods' CLASS_MOUNT_QUESTS_40 the last of each, these the whole chains)
-- once you've done the place you're at, wherever they are: every level walked without one is a level at on-foot pace.
-- 2026-12-13, the classes' play-throughs: left for the route to pass them (CLASS_SCAN, CLASS_FAR_SCAN), the Felsteed
-- and the Tome of Nobility came at 44. Next instead, every one rides at 40: to 60, a Human paladin 146.6 -> 144.3 h, Dwarf
-- 146.9 -> 144.6, Forsaken 154.2 -> 153.5; a Human warlock 122.3 -> 119.0, Gnome 124.0 -> 120.8, Orc 126.7 -> 125.0,
-- Forsaken 124.2 -> 121.9 (15.8 h less in all)
-- (each step: the chain's last quest, the one that gives the mount; first only when your race can take that one. On
-- Forever a paladin is a Human, Dwarf or Forsaken (2026-12-14, the owner: no Tauren paladins), so the Alliance's is The
-- Tome of Nobility and the Horde's A Paladin's Steed, the Forsaken's alone)
local MOUNT_QUESTS = { [3631] = 4490, [4487] = 4490, [4488] = 4490, [4489] = 4490, [4490] = 4490,   -- Summon Felsteed
	[4485] = 1661, [4486] = 1661, [1661] = 1661,   -- The Tome of Nobility
	[97022] = 94971, [94971] = 94971 }   -- Report to Danitha, A Paladin's Steed
GS.MOUNT_QUESTS = MOUNT_QUESTS   -- (tests)
local function mountStep(st)
	local last = st and MOUNT_QUESTS[st.q]
	local Q = last and ns.Quest and ns.Quest(last)
	return Q ~= nil and not (Q.races and ns.RaceIn and not ns.RaceIn(Q.races))
end
GS.IsMountStep = mountStep   -- (Guide.lua: "it gives you your mount")

-- training before a long trip (where else training goes: GuideTrain.lua's TRAIN_HERE, TRAIN_BEHIND)
-- ...or first when the trainer's within TRAIN_TRIP yards and the route's next step is TRAIN_TRIP_X times as far or more (or
-- on another continent): a long trip's about to start, and the trainer's a small step aside from it (2026-12-02 in game,
-- the owner, a level 15 warrior in Orgrimmar with 8 spells due, the next step the zeppelin to the Undercity: "I've not
-- been to the trainer in a long time but im not far from a trainer, and it's not telling me to visit it". The route
-- passing the trainer was looked for from its first quest step on, in Tirisfal)
local TRAIN_TRIP, TRAIN_TRIP_X = 500, 3

-- re-planned from where you are (2026-11-23, the owner: "does it dynamically define the guide as we do the next step?",
-- then "yes do all of it"): the zone's next objective steps, up to REPLAN_MAX of them and up to its next accept or
-- hand-in, go in the order that's the shortest walk from you through them all and on to that next step, by the walking
-- cost (Paths.lua: over water you've swum in, slower). The route's own order stands until another is REPLAN_GAIN
-- shorter, and once changed the new order stands the same way (no flip-flopping as you move). Not for a timed quest or
-- an escort, nor objectives off the map you're on. The steps moved are marked (t.replanned) for the Next box
local REPLAN_MAX, REPLAN_GAIN = 6, 0.9
local PERM_SLICE = 120   -- orders tried between looks at the pass's share of the frame (replan)
local lastPlan   -- the step keys (route index) in the order last chosen
local function permute(n, f)   -- f(perm) for each order of 1..n (Heap's algorithm)
	local a, c = {}, {}
	for i = 1, n do a[i], c[i] = i, 1 end
	f(a)
	local i = 1
	while i <= n do
		if c[i] < i then
			local j = (i % 2 == 1) and 1 or c[i]
			a[j], a[i] = a[i], a[j]
			f(a)
			c[i] = c[i] + 1
			i = 1
		else
			c[i] = 1
			i = i + 1
		end
	end
end
local function nextStops(order, chosen, here, px, py, log)
	if not (chosen and here and px and chosen.area == here) then return end
	local s
	for i, t in ipairs(order) do if t.key == chosen.key and not t.special then s = i; break end end
	if not s then return end
	local mapID = ns.qdb and ns.qdb.maps and ns.qdb.maps[here]
	local units, at = {}, s
	-- (not a step done as you go: it stays last in the zone, t.spread)
	while order[at] and order[at].key == chosen.key and order[at].st.k == "c" and not order[at].special and not order[at].spread
		and #units < REPLAN_MAX do
		local t = order[at]
		local u = { t }
		while t.st.grp and order[at + #u] and order[at + #u].st.grp == t.st.grp do u[#u + 1] = order[at + #u] end
		at = at + #u
		local best, bd
		for _, m in ipairs(u) do
			local Q = ns.Quest(m.st.q)
			if Q and (Q.timer or Q.escort) then return end   -- (the clock's running: the route's order)
			local _, _, w = ns.GuideText(m.st, log[m.st.q])
			w = m.where or w
			if w and w.area == here then
				local d = (w.x - px) ^ 2 + (w.y - py) ^ 2
				if not bd or d < bd then best, bd = w, d end
			end
		end
		if not best then return end   -- (somewhere else: the route's order)
		u.x, u.y, u.key = best.x, best.y, t.i
		units[#units + 1] = u
	end
	local n = #units
	if n < 2 then return end
	local endW   -- the step after them (an accept or a hand-in here): the walk goes on to it
	local nt = order[at]
	if nt and nt.key == chosen.key and not nt.special then
		local _, _, w = ns.GuideText(nt.st, log[nt.st.q])
		w = nt.where or w
		if w and w.area == here then endW = w end
	end
	local function cost(ax, ay, bx, by)
		return ns.PathWalkCost and ns.PathWalkCost(mapID, ax, ay, bx, by) or math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2)
	end
	-- (a pass's share of the frame looked at between the walks and every PERM_SLICE orders tried: 6 steps are 720 orders,
	-- ~1.5 ms with the walks, and it ran in one go past the share; 2026-12-07, the speed check's stress run)
	local slice = ns.GuideSlice or function() end
	local from, to, d = {}, {}, {}
	for i, u in ipairs(units) do
		from[i] = cost(px, py, u.x, u.y)
		to[i] = endW and cost(u.x, u.y, endW.x, endW.y) or 0
		d[i] = {}
		for j, v in ipairs(units) do d[i][j] = i == j and 0 or cost(u.x, u.y, v.x, v.y) end
	end
	slice()
	local function walk(p)
		local c = from[p[1]] + to[p[n]]
		for k = 2, n do c = c + d[p[k - 1]][p[k]] end
		return c
	end
	-- the order kept: the last one chosen for those still to do (new ones after, as the route has them), else the route's
	local rank = {}
	for k, key in ipairs(lastPlan or {}) do rank[key] = k end
	local kept = {}
	for i = 1, n do kept[i] = i end
	table.sort(kept, function(a, b)
		local ra, rb = rank[units[a].key] or (1000 + a), rank[units[b].key] or (1000 + b)
		return ra < rb
	end)
	local keptCost, best, bestCost = walk(kept), nil, nil
	local tried = 0
	permute(n, function(p)
		tried = tried + 1
		if tried % PERM_SLICE == 0 then slice() end
		local c = walk(p)
		if not bestCost or c < bestCost then
			best, bestCost = {}, c
			for k = 1, n do best[k] = p[k] end
		end
	end)
	local use = (bestCost < keptCost * REPLAN_GAIN) and best or kept
	lastPlan = {}
	for k, i in ipairs(use) do lastPlan[k] = units[i].key end
	local moved = false
	for k, i in ipairs(use) do if i ~= k then moved = true end end
	if not moved then return end
	local out = {}
	for _, i in ipairs(use) do for _, t in ipairs(units[i]) do out[#out + 1] = t end end
	for k, t in ipairs(out) do order[s + k - 1] = t end
	for _, t in ipairs(units[use[1]]) do t.replanned = true end
end
-- a zone's whole round (2026-12-28 in game, the owner in the west of Arathi, the line going far east, back, east again:
-- "this routing is bad"). The rule above stops at the next quest to take, so what came after it, a hundred yards off,
-- waited till the far side of the zone was done. Here up to ROUND_MAX stops, quests to take among them, go in the
-- shortest order from you to where they're handed in. Only when your quests come from ROUND_LEGS of the route's visits
-- or more (skipped, left for later, picked up out of turn: an order nobody planned) and the order as it is walks
-- ROUND_SAVES yards too many and a share of it (ROUND_SHARE). Measured on the play-through to 60, ten races, group quests
-- on and off: for every zone it was 0.7 to 3.4 h slower, as the route's order is by more than the walk; from three visits
-- on it's the same time (-0.1 to +0.1 h), also for a player who leaves a third of the quests for later
local ROUND_MAX, ROUND_SCAN, SHARED, ROUND_LEGS = 9, 40, 200, 3
local ROUND_SAVES, ROUND_SHARE = 1000, 0.85
local roundPlan   -- { at = the round's zone, keys... }: the round last put in order, kept while its stops are left
-- the shortest order of 1..n by from/to/d (a cost each): `kept`, and the nearest next each time, both improved by turning
-- a stretch round or moving one stop, never one before a stop it has to follow (after[i] = { [j] = true }: i after j)
local function roundOrder(n, from, to, d, after, kept, slice)
	local function walk(p)
		local c = from[p[1]] + to[p[n]]
		for k = 2, n do c = c + d[p[k - 1]][p[k]] end
		return c
	end
	local function ok(p)
		if not next(after) then return true end
		local seen = {}
		for k = 1, n do
			for j in pairs(after[p[k]] or {}) do if not seen[j] then return false end end
			seen[p[k]] = true
		end
		return true
	end
	local near, left, cur = {}, {}, nil
	for i = 1, n do left[i] = true end
	for k = 1, n do
		local bi, bd
		for i = 1, n do
			local free = left[i]
			if free then for j in pairs(after[i] or {}) do if left[j] then free = false end end end
			local v = free and (cur and d[cur][i] or from[i])
			if v and (not bd or v < bd) then bi, bd = i, v end
		end
		if not bi then return kept, walk(kept) end
		near[k], left[bi], cur = bi, nil, bi
	end
	local best, bc
	for _, start in ipairs({ kept, near }) do
		local p = start
		if ok(p) then
			local base, better = walk(p), true
			while better do
				better = false
				slice()
				for i = 1, n do
					for j = 1, n do
						if i ~= j then
							local q = {}
							if i < j then   -- (i..j turned round)
								for k = 1, n do q[k] = (k < i or k > j) and p[k] or p[i + j - k] end
								local v = walk(q)
								if v < base - 1e-9 and ok(q) then p, base, better = q, v, true end
							end
							q = {}
							for k = 1, n do q[k] = p[k] end
							table.insert(q, j, table.remove(q, i))   -- (i moved to j)
							local v = walk(q)
							if v < base - 1e-9 and ok(q) then p, base, better = q, v, true end
						end
					end
				end
			end
			if not bc or base < bc then best, bc = p, base end
		end
	end
	return best or kept, bc or walk(kept)
end
local function wholeRound(order, chosen, here, px, py, log)
	if not (chosen and here and px and chosen.area == here) then return end
	local s
	for i, t in ipairs(order) do if t.key == chosen.key and not t.special then s = i; break end end
	if not s then return end
	-- (how many visits first, before any place is looked up: most zones end here)
	local seen, visits = {}, 0
	for i = s, math.min(#order, s + ROUND_SCAN - 1) do
		local st = order[i].st
		if order[i].key ~= chosen.key then break end
		if st and st.k == "c" and st.leg and not seen[st.leg] and log[st.q] then seen[st.leg] = true; visits = visits + 1 end
	end
	if visits < ROUND_LEGS then roundPlan = nil; return end
	local mapID = ns.qdb and ns.qdb.maps and ns.qdb.maps[here]
	local level = UnitLevel and UnitLevel("player") or 1
	local units, taken, at, open, endW = {}, {}, s, true, nil
	local function place(t)
		local _, _, w = ns.GuideText(t.st, log[t.st.q])
		w = t.where or w
		return w and w.area == here and w or nil
	end
	while order[at] and order[at].key == chosen.key and at < s + ROUND_SCAN and #units < ROUND_MAX do
		local t = order[at]
		local k = not t.special and t.st and t.st.k
		if k == "t" then endW = place(t); break end   -- (a hand-in: the round ends there)
		if k == "c" and not t.spread then
			local u = { t }
			while t.st.grp and order[at + #u] and order[at + #u].st and order[at + #u].st.grp == t.st.grp do u[#u + 1] = order[at + #u] end
			local best, bd
			local far = not open   -- (past a quest to take: only what's in your log)
			for _, m in ipairs(u) do
				local Q = ns.Quest(m.st.q)
				if Q and (Q.timer or Q.escort) then
					if open then return end   -- (the clock's running: the route's order)
					best = nil; far = "no"; break
				end
				if far == true and not log[m.st.q] then far = "no"; best = nil; break end
				local w = place(m)
				if w then
					local d = (w.x - px) ^ 2 + (w.y - py) ^ 2
					if not bd or d < bd then best, bd = w, d end
				end
			end
			if best then
				u.x, u.y, u.key = best.x, best.y, t.i
				units[#units + 1] = u
				for _, m in ipairs(u) do taken[m] = true end
			elseif open and far ~= "no" then
				return   -- (somewhere else: the route's order)
			end
			at = at + #u
		else
			if k == "a" then
				open = false
				local Q = ns.Quest(t.st.q)
				local w = Q and ns.GuideCanTake(Q, level) and place(t)
				if w then
					units[#units + 1] = { t, x = w.x, y = w.y, key = t.i, take = t.st.q }
					taken[t] = true
				end
			elseif not (k == "c") then
				open = false
			end
			at = at + 1
		end
	end
	local n = #units
	if n < 2 then return end
	-- (the same of the stops themselves)
	local legs, nl = {}, 0
	for _, u in ipairs(units) do
		for _, m in ipairs(u) do
			local l = m.st.leg
			if m.st.k == "c" and l and log[m.st.q] and not legs[l] then legs[l] = true; nl = nl + 1 end
		end
	end
	if nl < ROUND_LEGS then roundPlan = nil; return end
	-- no hand-in ahead yet: where most of the round's quests are handed in, on this map
	if not endW then
		local fin = {}
		for _, u in ipairs(units) do
			for _, m in ipairs(u) do
				local _, _, w = ns.GuideText({ k = "t", q = m.st.q, leg = 0 }, nil)
				if w and w.area == here then fin[#fin + 1] = w end
			end
		end
		local bd
		for _, a in ipairs(fin) do
			local sum = 0
			for _, b in ipairs(fin) do sum = sum + math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2) end
			if not bd or sum < bd then endW, bd = a, sum end
		end
	end
	-- (in yards: a map is half as wide again as it's high, so a percent across is more than one down)
	local mid = { area = here, x = 50, y = 50 }
	local kx, ky = ns.YardsBetween(mid, { area = here, x = 51, y = 50 }) or 1, ns.YardsBetween(mid, { area = here, x = 50, y = 51 }) or 1
	local function cost(ax, ay, bx, by)
		local flat, yd = math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2), math.sqrt(((ax - bx) * kx) ^ 2 + ((ay - by) * ky) ^ 2)
		if flat == 0 or not ns.PathWalkCost then return yd end
		return yd * ns.PathWalkCost(mapID, ax, ay, bx, by) / flat   -- (its share over water)
	end
	local slice = ns.GuideSlice or function() end
	local from, to, d, after = {}, {}, {}, {}
	for i, u in ipairs(units) do
		from[i] = cost(px, py, u.x, u.y)
		to[i] = endW and cost(u.x, u.y, endW.x, endW.y) or 0
		d[i] = {}
		for j, v in ipairs(units) do d[i][j] = i == j and 0 or cost(u.x, u.y, v.x, v.y) end
	end
	slice()
	-- (a quest to take whose objectives are right by another stop, that stop after it: both done in one go)
	for i, u in ipairs(units) do
		if u.take then
			local _, _, w = ns.GuideText({ k = "c", q = u.take, leg = 0 }, nil)
			if w and w.area == here then
				for j, v in ipairs(units) do
					if j > i and not v.take then
						local y = ns.YardsBetween(w, { area = here, x = v.x, y = v.y })
						if y and y <= SHARED then after[j] = after[j] or {}; after[j][i] = true end
					end
				end
			end
		end
	end
	-- the round last chosen stands while its stops are left; else the order as it is, unless it wastes a lot of walking
	local rank, left, asis = {}, 0, {}
	if roundPlan and roundPlan.at == chosen.key then for k, key in ipairs(roundPlan) do rank[key] = k end end
	for i = 1, n do asis[i] = i; if rank[units[i].key] then left = left + 1 end end
	local use
	if left >= 2 then
		table.sort(asis, function(a, b) return (rank[units[a].key] or (1000 + a)) < (rank[units[b].key] or (1000 + b)) end)
		use = asis
	end
	if not use then
		local function walk(p)
			local c = from[p[1]] + to[p[n]]
			for k = 2, n do c = c + d[p[k - 1]][p[k]] end
			return c
		end
		local best, bestCost = roundOrder(n, from, to, d, after, asis, slice)
		local was = walk(asis)
		if was - bestCost < ROUND_SAVES or bestCost > was * ROUND_SHARE then roundPlan = nil; return end
		use = best
	end
	roundPlan = { at = chosen.key }
	for k, i in ipairs(use) do roundPlan[k] = units[i].key end
	local out = {}
	for _, i in ipairs(use) do for _, t in ipairs(units[i]) do out[#out + 1] = t end end
	for i = s, at - 1 do if not taken[order[i]] then out[#out + 1] = order[i] end end
	for k, t in ipairs(out) do order[s + k - 1] = t end
	for _, t in ipairs(units[use[1]]) do t.replanned = true end
end
local function replan(order, chosen, here, px, py, log)
	nextStops(order, chosen, here, px, py, log)
	wholeRound(order, chosen, here, px, py, log)
end
ns.GuideReplanReset = function() lastPlan, roundPlan = nil, nil end   -- (tests)

-- the step you're walking to holds (2026-12-04, the owner: "I am seeing my next quest change a lot... I think the route
-- should be predetermined"; "I was just walking south for a while (around 2 mins) and then it just sent me running back
-- up to ratchet undoing all the running I'd done", then "your suggestion above makes sense"): the first step shown
-- stays first while you walk to it. The order is decided again only at a step's boundary: the step done or skipped
-- (gone from the list), your quest log changed (an accept, a hand-in, a quest dropped), a level, a new zone; or someone
-- to talk to HOLD_NEAR yards from you, right where you stand. The "near you" rules (a hand-in or a quest to take close
-- by, the camp's shortest way round) had re-ordered the steps every 60 yards walked
local HOLD_NEAR = 40
-- (... and it's the step you're walking to only while it's the same walk: with an objective of its quest just done and the
-- next one HOLD_MOVED yards off or more, or over the sea, the route decides again. 2026-12-27 in game, the owner in
-- Orgrimmar with Cyclonian's Liferoot just fetched: its tusks, in Stranglethorn, were held first, ahead of the zeppelin,
-- under an arrow that said only "on another continent": "this should show the route")
local HOLD_MOVED = 500
-- GS.heldStep: { id = the step's, fp = your log, level and zone when it was shown, done = its quest's objectives done }
local function stepId(t)
	if t.special then return "s:" .. tostring(t.special.skipKey or t.special.title) end
	return (t.st and (t.st.k .. ":" .. tostring(t.st.q))) or "?"
end
ns.GuideStepId = stepId
local function objectivesDone(t, log)
	local e, n = t.st and not t.special and log[t.st.q], 0
	for _, o in ipairs(e and e.objectives or {}) do if o.done then n = n + 1 end end
	return n
end
-- where a step is, and its yards from you (nil and why not: "on another continent")
function ns.GuideStepAway(t, log)
	local w = t.where or t.special and t.special.where
	if not w and t.st and not t.special then local _, _, ww = ns.GuideText(t.st, log[t.st.q]); w = ww end
	if not (w and ns.ArrowBearing) then return w end
	local y, _, why = ns.ArrowBearing(w)
	return w, y, why
end
function ns.GuideStepHold(order, log, level, here)
	local ids = {}
	for id in pairs(log) do ids[#ids + 1] = id end
	table.sort(ids)
	local fp = table.concat(ids, ",") .. "|" .. tostring(level) .. "|" .. tostring(here)
	local first = order[1]
	if not first then GS.heldStep = nil; return end
	-- (a town visit orders its own stops, and training before a long trip goes first: neither held back; 2026-12-05, the
	-- review: "In Crossroads: 1 of 4" showed over the step you'd been walking to)
	if GS.heldStep and GS.heldStep.fp == fp and stepId(first) ~= GS.heldStep.id and not order.visit and not first.beforeTravel then
		local at
		for i, t in ipairs(order) do if stepId(t) == GS.heldStep.id then at = i; break end end
		if at then
			local _, y, why = ns.GuideStepAway(order[at], log)
			if why == "on another continent" or (objectivesDone(order[at], log) ~= GS.heldStep.done and y and y >= HOLD_MOVED) then
				at = nil
			end
		end
		if at then
			local w = first.where or first.special and first.special.where
			if not w and first.st and not first.special then local _, _, ww = ns.GuideText(first.st, log[first.st.q]); w = ww end
			-- (only someone to talk to right by you: a hand-in or an accept. Not a kill or a loot because its mobs came
			-- near: they're on the "Also here" row, and taking over the step was the change as you walk again)
			-- (and a step of its own right here: a flight path, an item to use, a vendor: same 40 yards)
			local talk = first.st and (first.st.k == "a" or first.st.k == "t") and not first.special
				or (first.special and w and true)
			local y = talk and w and ns.ArrowBearing and ns.ArrowBearing(w)
			if not (y and y <= HOLD_NEAR) then
				-- (the held step with its spot's other objectives: one block)
				local g = order[at].st and order[at].st.grp
				local a, b = at, at
				if g then
					while a > 1 and order[a - 1].st and order[a - 1].st.grp == g do a = a - 1 end
					while order[b + 1] and order[b + 1].st and order[b + 1].st.grp == g do b = b + 1 end
				end
				local block = {}
				for i = b, a, -1 do table.insert(block, 1, table.remove(order, i)) end
				for i = #block, 1, -1 do table.insert(order, 1, block[i]) end
			end
		end
	end
	GS.heldStep = { id = stepId(order[1]), fp = fp, done = objectivesDone(order[1], log) }
end
ns.GuideStepHoldReset = function() GS.heldStep = nil end   -- (tests)

-- the far stop first, then home (2026-11-28 in game, the owner, a level 13 Undead paladin at Agamand Mills: sent 780 yd
-- to Brill for the one hand-in left there, then 1,780 yd back west to Bandarion Keep; the keep first and the hearth home
-- was shorter. The route had a batch of Brill stops there, done already on the route before it changed). When you're
-- away from your home town, the next stops are in it and the ones after them are out of it, the out-of-town ones first
-- when that's the shorter walk:
--   back     the route comes back to town after them (town, out, town): out first, then town. The way home is the same
--            walk (or hearth) either way, so the hearthstone needn't be ready
--   hearth   it doesn't come back: with your hearthstone ready, the stops by the first out-of-town one, then home by the
--            hearth (TravelSteps offers it: they're far from home), then on from home
-- Not for a stop the town's steps lead to (its accept is there, or a quest before it in its chain), nor when the town's
-- hand-ins would level you (what that opens could be out there)
GS.HEARTH_FIRST = true   -- (the play-through's experiments turn it off: GF_HEARTH_FIRST)
local HF_HOME, HF_AWAY, HF_CLUSTER, HF_SCAN, HF_GAIN = 400, 600, 300, 30, 300   -- yards, yards, yards, steps, yards
local HEARTH_YARDS = 30 * 7   -- (the hearth's cast and the load, as a walk)
local hfKeep   -- the town step it was last used for: kept while that's still the step (no flip-flop as you walk)
local function hearthFirst(order, log)
	if not (ns.HearthHome and ns.YardsBetween and ns.ArrowBearing) then return end
	local home, ready = ns.HearthHome()
	if not home then return end
	local away = ns.ArrowBearing(home)
	if not away or away < HF_AWAY then hfKeep = nil; return end
	-- the steps ahead and where each is (stopping at anything else: a dungeon run, an item to use)
	local W = {}
	for k = 1, math.min(#order, HF_SCAN) do
		local t = order[k]
		if t.special or (t.st and (t.st.dungeon or t.st.k == "use")) or not (t.st and t.st.q) then break end
		local _, _, w = ns.GuideText(t.st, log[t.st.q])
		w = t.where or w
		if not w then break end
		W[k] = w
	end
	local n = #W
	local function near(w) local y = ns.YardsBetween(w, home); return y and y <= HF_HOME end
	if n < 2 or not near(W[1]) then return end
	local h2 = 1   -- the town's steps: 1..h2
	while h2 < n and near(W[h2 + 1]) do h2 = h2 + 1 end
	if h2 == n then return end
	local town, xp = {}, 0
	for i = 1, h2 do
		local t = order[i]
		town[t.st.q] = true
		if t.st.k == "t" then local Q = ns.Quest(t.st.q); xp = xp + (Q and (Q.gx or Q.xp) or 0) end
	end
	local left = UnitXPMax and UnitXP and (UnitXPMax("player") - UnitXP("player"))
	if left and left > 0 and xp >= left then return end
	local function needsTown(q)
		if town[q] then return true end
		local Q = ns.Quest(q)
		for _, x in ipairs(Q and Q.pre or {}) do if town[x] then return true end end
		for _, x in ipairs(Q and Q.pre1 or {}) do if town[x] then return true end end
		local b = GS.before[q]
		if type(b) == "number" then b = { b } end
		for _, x in ipairs(b or {}) do if town[x] then return true end end
		return false
	end
	-- the out-of-town run (h2+1..o2), to the first step back in town
	local o2 = h2 + 1
	while o2 < n and not near(W[o2 + 1]) do o2 = o2 + 1 end
	local back = o2 < n
	local last = o2
	if not back then
		if not ready then return end
		last = h2 + 1   -- (the stops by the first one)
		while last < n do
			local d = ns.YardsBetween(W[last + 1], W[h2 + 1])
			if not (d and d <= HF_CLUSTER) then break end
			last = last + 1
		end
		if last == n then return end   -- (what comes after them isn't in sight)
	end
	for i = h2 + 1, last do if needsTown(order[i].st.q) then return end end
	local dTown, dOut = ns.ArrowBearing(W[1]), ns.ArrowBearing(W[h2 + 1])
	local townOut = ns.YardsBetween(W[h2], W[h2 + 1])
	if not (dTown and dOut and townOut) then return end
	-- (the route's way may hearth too: to town when it's FAR off, TravelSteps; once, an hour's cooldown)
	local FAR = ns.HEARTH_FAR or 1500
	local function hearthable(d) return ready and d and d >= FAR end
	local aUsed = hearthable(dTown)
	local a, b = (aUsed and HEARTH_YARDS or dTown) + townOut, dOut
	if back then
		-- (from the last out stop back to town: walked, or the hearth if it's FAR and still ready)
		local ret = ns.YardsBetween(W[o2], W[o2 + 1])
		if not ret then return end
		a = a + ((not aUsed and hearthable(ret)) and HEARTH_YARDS or ret)
		b = b + (hearthable(ret) and HEARTH_YARDS or ret)
	else
		local nx = W[last + 1]
		local an, bn, hy = ns.YardsBetween(W[last], nx), ns.YardsBetween(home, nx), ns.YardsBetween(W[last], home)
		if not (an and bn and hy and hy >= FAR) then return end
		a, b = a + an, b + HEARTH_YARDS + bn
	end
	local key = order[1].i or order[1].st.q
	if not (b + HF_GAIN < a or hfKeep == key) then return end
	hfKeep = key
	local moved = {}
	for i = h2 + 1, last do moved[#moved + 1] = order[i] end
	for i = 1, h2 do moved[#moved + 1] = order[i] end
	for i = 1, last do order[i] = moved[i] end
	local where = home.name or "town"
	order[1].hearthFirst = back and ("on the way: then back to " .. where .. ", as the route goes there after")
		or ("nearer from here: then hearth to " .. where)
end
ns.GuideHearthFirstSet = function(on) GS.HEARTH_FIRST = on; hfKeep = nil end   -- (tests, the play-through's experiments)
ns.guideForgets = ns.guideForgets or {}
table.insert(ns.guideForgets, function() hfKeep = nil end)   -- (a choice you made: Guide.lua's GuideDecided)

-- a held step's words (GuideSteps' held, heldAt): "Seeking Refuge: come back at level 8 (its giver is in the Vile Fin
-- Muckdweller camp, level 9-10)"; short: "Seeking Refuge at level 8 (Vile Fin Muckdweller camp, level 9-10)"
function ns.GuideHeldWords(h, short)
	local Q = h and h.st and ns.Quest(h.st.q)
	local name = Q and Q.name or "a quest"
	local camp = ns.DangerCampWords and ns.DangerCampWords(h.camp) or ""
	if h.camp and h.camp.died then   -- (you died to them twice: Danger.lua's DeathLift)
		if short then return string.format("%s at level %d (you died to %s %d times)", name, h.lift or 0, h.camp.name, h.camp.died) end
		return string.format("%s: come back at level %d (you died to %s %d times)", name, h.lift or 0, h.camp.name, h.camp.died)
	end
	if h.camp and h.camp.escort then   -- (an escort, its attackers unknown: by the quest's own level)
		return string.format(short and "%s at level %d (a level %d escort)" or "%s: come back at level %d (it's a level %d escort)",
			name, h.lift or 0, h.camp.lo)
	end
	if h.camp and h.camp.own then   -- (its own mobs over you, fightLevel: "its mobs are level 14-18")
		local lv = h.camp.lo == h.camp.hi and tostring(h.camp.lo) or (h.camp.lo .. "-" .. h.camp.hi)
		if short then return string.format("%s at level %d (its mobs: level %s)", name, h.lift or 0, lv) end
		return string.format("%s: come back at level %d (its mobs are level %s)", name, h.lift or 0, lv)
	end
	if short then return string.format("%s at level %d (%s)", name, h.lift or 0, (camp:gsub("^the ", ""))) end
	local where = h.at == "giver" and "its giver is in " or "its objectives are in "
	return string.format("%s: come back at level %d (%s%s%s)", name, h.lift or 0, where, camp,
		(Q and Q.escort) and "; an escort drags you through it" or "")
end

-- said in chat once a session, a quest held in the zone you're doing (the Next box has the first on its row: GuideHeld)
local saidHeld = {}
-- quests ready to hand in, their NPC on this map (2026-11-24 in game, the owner: "just went back to town and i have a
-- bunch of quests that I could hand in but instead it sends me back out?"; and "the hand in for another quest is
-- infront of me but you dont do it?", The Adventurer at Brakk, off the route): within HANDIN_NEAR yards they come
-- first, nearest first, on the route or not; one off the route and farther goes with this zone's steps.
-- In the town by you on another map (a capital from its zone): first too when it's within HANDIN_TOWN yards and going
-- there and on to the next step (there and back, with the next on another continent) adds no more than
-- HANDIN_TOWN_EXTRA (2026-12-05, the play-through's carry check, after the owner's "I've been picking up a lot of quests
-- and either not doing them or not handing them in": a Tauren's three deliveries to Undercity from Silverpine, done at
-- 12, were taken past the city at the zeppelin tower five times, 29 to 36, and handed in at 45, the route's own visit;
-- the rule above looked only at the map you were on. Bethor Iceshard is 640 yards from the tower).
-- Returns the order and how many of them are within HANDIN_NEAR (travel goes after those)
do
local HANDIN_TOWN, HANDIN_TOWN_EXTRA = 700, 1400
local LEAVE_NEAR = 600   -- yards: a hand-in this close is done before you hearth or fly off (you'd come back for it)
local HUB = { min = 0, spot = 60, back = 1500, extra = 1500 }   -- (back to the hub, below)
ns.GuideHub = HUB   -- (the play-through's experiments)
-- (the towns: the capitals' maps, the hand-in's or yours: Stormwind, Orgrimmar, Ironforge, Thunder Bluff, Darnassus,
-- Undercity)
-- yards: a route followed in its order: its own hand-ins only right beside you (2026-12-29, the owner: "go with the set
-- order then if thats cleaner, and better": pulled ahead within 80, or on the way, they were half of the steps played out of
-- the route's order and saved no time), one it doesn't have a little farther
local ORDER_HERE, ORDER_NEAR = 30, 80
local TOWN_MAPS = { [1453] = true, [1454] = true, [1455] = true, [1456] = true, [1457] = true, [1458] = true }
ns.GuideHandinTune = function(town, extra) HANDIN_TOWN, HANDIN_TOWN_EXTRA = town, extra or town end   -- (the play-through's experiments)
function ns.GuideHandinsFirst(order, log, skipped, here, chosen, inOrder)
	local handinsHere = 0
	local first, later, have, rest = {}, {}, {}, {}
	for _, t in ipairs(order) do if t.st and t.st.k == "t" and not t.special then have[t.st.q] = have[t.st.q] or t end end
	-- the next step that isn't a hand-in, and how far it is (2026-11-24 in game, the owner: "why is it not sending me
	-- to the hand-in again?": Misha Tor'kren 260 yards off, the step 1,280 yards the other side of her)
	-- (the guide's next step whatever it is, a hand-in too: 2026-12-02 in game, the owner by Vrang Wildgore, Vrang's
	-- Game to hand in to him 190 yards off and Bruised Pride and Lion Hides done early for him too, sent to the
	-- Crossroads for Fungal Spores first, 1,173 yards: on the way to the first step that wasn't a hand-in. "just did
	-- this quest and now its sending me away instead of handing it in?"; Bruised Pride's is with Vrang's Game then, as
	-- he's within HANDIN_NEAR once you're there)
	local nextW, nextY
	for _, t in ipairs(order) do
		if not t.special and t.st then
			local _, _, w = ns.GuideText(t.st, log[t.st.q])
			nextW = t.where or w
			nextY = nextW and ns.ArrowBearing and ns.ArrowBearing(nextW)
			break
		end
	end
	for q, e in pairs(log) do
		if ns.ReadyToHandIn(e) and not skipped[q] then
			local t = have[q] or { st = { k = "t", q = q, leg = 0 }, i = 0, key = chosen.key }
			local _, _, w = ns.GuideText(t.st, e)
			if w and here and w.area == here then
				t.where = t.where or w
				local yards = ns.ArrowBearing and ns.ArrowBearing(w)
				local on = nextY and yards and yards < nextY and ns.YardsBetween and ns.YardsBetween(w, nextW)
				-- (or, before a long trip (a hearth's or a flight's), one within LEAVE_NEAR: 2026-12-05 in game, the owner, the
				-- escort done at the foot of Ratchet's hill, hand-in up in Ratchet: "would make more sense to hand it in at
				-- ratchet and then hearth"; "and you need to run back")
				-- (or one Travel.lua's clock sent you off to by a flight or the hearth, nearer than that: ns.TravelLeaves)
				-- (or the next step can't be walked to from here at all, another continent's by zeppelin or boat: 2026-12-13 in
				-- game, the owner in Undercity with Elixir of Agony ready at Faranell 245 yards off, sent out to the zeppelin
				-- for Orgrimmar and back again: "just had me run out of undercity ... then swapped to hand in a quest at
				-- undercity... wtf?")
				local away = nextW and ns.YardsBetween and ns.YardsBetween(w, nextW) == nil
				-- (a route followed in its order hands these in itself, at its own time: before that only right beside you; one
				-- it has no hand-in for, or has passed, a little farther)
				local own = inOrder and have[q]
				local near = own and ORDER_HERE or HANDIN_NEAR
				local most = own and 0 or inOrder and ORDER_NEAR or math.huge
				local leaving = not own and nextY and ((ns.HEARTH_FAR and nextY >= ns.HEARTH_FAR) or (ns.TravelLeaves and ns.TravelLeaves(nextW))
					or away) and yards and yards <= LEAVE_NEAR
				if yards and (yards <= near or leaving or (on and not own and yards + on - nextY <= math.min(most, HANDIN_DETOUR * nextY))) then
					first[#first + 1] = { t = t, y = yards }
				else
					if not have[q] then later[#later + 1] = t end
					rest[#rest + 1] = t
				end
			elseif w and HANDIN_TOWN > 0 and ns.ArrowBearing and (TOWN_MAPS[ns.qdb.maps and ns.qdb.maps[w.area] or 0]
				or TOWN_MAPS[C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player") or 0]) then
				local yards = ns.ArrowBearing(w)
				if yards and yards <= HANDIN_TOWN then
					-- (there and on to the next step, less the walk to it; there and back with none on this continent)
					local on = nextY and ns.YardsBetween and ns.YardsBetween(w, nextW)
					local extra = on and (yards + on - nextY) or 2 * yards
					if extra <= HANDIN_TOWN_EXTRA and not (inOrder and have[q]) then
						t.where = t.where or w
						first[#first + 1] = { t = t, y = yards }
					end
				end
			end
		end
	end
	-- back to the hub (2026-12-06, the owner: "go to camp grab quests, make a loop to complete them, hand them in, grab
	-- next quests or move on"): HUB.min or more quests finished with their hand-ins at one spot on this map (within
	-- HUB.spot yards of each other), HUB.back yards from you at most, go first when going there before the next step
	-- adds HUB.extra yards at most. Off (HUB.min 0) unless measured worth it (the play-through's experiments: GF_HUB)
	if HUB.min > 0 and #rest > 0 and ns.ArrowBearing and ns.YardsBetween then
		local spots = {}
		for _, t in ipairs(rest) do
			local w = t.where
			local s
			for _, x in ipairs(spots) do if ns.YardsBetween(x.w, w) <= HUB.spot then s = x; break end end
			if not s then s = { w = w, ts = {} }; spots[#spots + 1] = s end
			s.ts[#s.ts + 1] = t
		end
		local moved = {}
		for _, s in ipairs(spots) do
			local y = ns.ArrowBearing(s.w)
			local on = nextW and ns.YardsBetween(s.w, nextW)
			if #s.ts >= HUB.min and y and y <= HUB.back and (not nextY or not on or y + on - nextY <= HUB.extra) then
				for _, t in ipairs(s.ts) do first[#first + 1] = { t = t, y = y }; moved[t] = true end
			end
		end
		if next(moved) then
			local keep = {}
			for _, t in ipairs(later) do if not moved[t] then keep[#keep + 1] = t end end
			later = keep
		end
	end
	if #first > 0 then
		table.sort(first, function(a, b) return a.y < b.y end)
		local moved, out = {}, {}
		for _, x in ipairs(first) do
			moved[x.t] = true; out[#out + 1] = x.t
			x.t.pullThr = math.max(HANDIN_NEAR, x.y)   -- (held first while you're near it: Visit.lua's hold)
			x.t.placed = x.y <= HANDIN_NEAR and "handinHere" or "handinWay"   -- (GS.RuleOf)
			if x.y <= HANDIN_NEAR then handinsHere = handinsHere + 1 end
		end
		for _, t in ipairs(order) do if not moved[t] then out[#out + 1] = t end end
		order = out
	end
	if #later > 0 then
		local at = 0
		for i, t in ipairs(order) do if t.key == chosen.key then at = i end end
		for j, t in ipairs(later) do table.insert(order, at + j, t) end
	end
	return order, handinsHere
end
end

-- a camp's quests together (2026-12-05 in game, the owner, done with Consumed by Hatred's 60 Bristleback tusks and sent
-- back to the same quilboar for Tribes at War: "this quest I'm doing now can definitely be bundled with the 60 tusk quest
-- I just completed"; the route took Tribes at War's accept from Mangletooth, by the camp, after the tusks' hand-in, as it
-- planned the tusks at 18 and Tribes at War's kills only from 19). Before the next objectives step of a quest in your
-- log, a quest of the same visit to the zone (the route's leg: a later round's waits for it, as Visit.lua's pickups do)
-- whose mobs are the same ones (its kills, or what drops its items) and whose objectives
-- you can do at your level now: its accept first, when its giver is no more than CAMP_TAKE yards out of the way; and
-- once it's in your log its objectives step next to this one, one step (their mobs killed together)
do
local CAMP_TAKE, CAMP_SCAN = 600, 60
-- (the route's zones only: not a dungeon run's, an event's or a reputation plan's steps, nor your class quests)
local CAMP_KEYS_OFF = { dungeon = true, event = true, rep = true, class = true }
local mobsOf = ns.QuestMobSet   -- (kept per quest: QuestDB.lua)
local function sameMobs(a, b)
	local mb = mobsOf(b)
	for nid in pairs(mobsOf(a)) do if mb[nid] then return true end end
	return false
end
function ns.GuideCampTogether(order, log, level)
	local fi
	for k, t in ipairs(order) do
		if not t.special and t.st and t.st.k == "c" and log[t.st.q] then fi = k; break end
		if not t.special and t.st and t.st.k == "t" then break end   -- (a hand-in first: not before the camp)
	end
	if not fi then return order end
	local t = order[fi]
	local A = t.st.q
	if not next(mobsOf(A)) or CAMP_KEYS_OFF[t.key] then return order end
	-- (room in your log for what it takes: none past it, as any accept)
	local room = ns.QuestLogMax and ns.QuestLogMax() or 40
	for _ in pairs(log) do room = room - 1 end
	local campW
	local take, join = {}, {}
	for k = fi + 1, math.min(#order, fi + CAMP_SCAN) do
		local u = order[k]
		local q = not u.special and u.st and u.st.q
		if q and q ~= A and u.key == t.key and not (t.st.grp and u.st.grp == t.st.grp) then
			if u.st.k == "c" and log[q] and not u.spread and sameMobs(A, q) then
				join[#join + 1] = k
			elseif u.st.k == "a" and u.st.leg == t.st.leg and room > 0 and not log[q] and not heldAt({ k = "c", q = q }, level) and sameMobs(A, q) then
				local Q = ns.Quest(q)
				if Q and not (Q.timer or Q.escort) and ns.ArrowBearing and ns.YardsBetween then
					if campW == nil then
						local _, _, w = ns.GuideText(t.st, log[A])
						campW = t.where or w or false
					end
					local _, _, gw = ns.GuideText(u.st, nil)
					local toG, toC = gw and ns.ArrowBearing(gw), campW and ns.ArrowBearing(campW)
					local gc = gw and campW and ns.YardsBetween(gw, campW)
					if toG and toC and gc and toG + gc - toC <= CAMP_TAKE then take[#take + 1] = k; u.campTake = true; room = room - 1 end
				end
			end
		end
	end
	if #take == 0 and #join == 0 then return order end
	local moved, out = {}, {}
	for _, k in ipairs(take) do moved[k] = true end
	for _, k in ipairs(join) do moved[k] = true end
	for k, u in ipairs(order) do
		if k == fi then
			for _, j in ipairs(take) do out[#out + 1] = order[j] end
			out[#out + 1] = u
			if #join > 0 then
				local g = t.st.grp or ("camp" .. A)
				t.st.grp = g
				-- (after the rest of its own step, the route's "c<q>+<q>")
				local n = fi + 1
				while order[n] and order[n].st and order[n].st.grp == g and not moved[n] do out[#out + 1] = order[n]; moved[n] = true; n = n + 1 end
				for _, j in ipairs(join) do order[j].st.grp = g; out[#out + 1] = order[j] end
			end
		elseif not moved[k] then
			out[#out + 1] = u
		end
	end
	return out
end
end

-- A route made to be followed in its own order (2026-12-29, the route review: "At each step, would a good player do this
-- next?"). The routes before were lists of quests by zone, and the rules here (the zone that pays best, the nearest next,
-- a camp's quests together, a town visit) made the order as you went. A route searched step by step has all that in its
-- order already, and each of those rules only took you out of it: 15-20 h more to 60 in the play-through, and more steps
-- that make no sense. Such a route says so ("o1", GuideRoute.lua's parse) and its steps come in its order, with what the
-- order can't know: what you've passed over, hand-ins right beside you
local ROUTE_BACK = 400     -- steps: open steps this far behind where you are on the route come last (another guide's leavings)
local ROUTE_PASSED = 5     -- steps: one passed by more than this, on another map than yours, waits till the route's there again
-- whether the route you're on is one: not with a zone of your own choosing (/gf stay, Details > Guide)
function ns.GuideInOrder(legs)
	local S = GS.steps
	if not (S and S.ordered) or ns.GuideOrderOff then return false end   -- (GuideOrderOff: the play-through's experiments)
	local pinned = stays()[ns.PlayerName and ns.PlayerName() or "?"]
	return not (pinned and legs and legs[pinned])
end
-- where you are on it: the step up to which the steps done most outnumber those not done (told each step as the pass goes
-- by it). Not the last one done, nor the last stretch of them: a quest of 40 handed in at 20, or a camp further on whose
-- quests your race's own start had you do already, doesn't put you there (2026-12-29, the play-through: 80 h ground). Nor
-- by the class quests at the route's end, or Mount money's after it
function ns.GuideRouteAtNew() return { sum = 0, top = 0, at = 1 } end
function ns.GuideRouteAtStep(P, i, s)
	local S = GS.steps
	local kq = S.kq[i]
	if (S.mainN and i > S.mainN) or GS.legClass[math.floor(kq % 8192 / 4)] or (s ~= "done" and S.spare[math.floor(kq / 8192)]) then return end
	P.sum = P.sum + (s == "done" and 1 or -1)
	if P.sum >= P.top and s == "done" then P.top, P.at = P.sum, i end
end
-- ... or, for someone who hasn't followed it so far (another guide's quests, or none), where it is for your level: what's
-- far before that isn't gone back for
local ROUTE_JOIN = 150   -- steps
function ns.GuideRouteNow(P, level)
	local at, place = P and P.at or 1, ns.GuideRoutePlace(level)
	return at < place - ROUTE_JOIN and place or at
end
-- the open steps in the route's order; the ones passed and gone from last
function ns.GuideRouteSort(todo, at, here, log)
	local rank = {}
	for _, t in ipairs(todo) do
		local r = 0
		if t.i < at - ROUTE_BACK then r = 2
		elseif here and t.i < at - ROUTE_PASSED then
			-- (2026-12-29, the play-through: a quest held for its camp, open two levels on, was a boat, a flight and back)
			local w = t.where
			if not w then local _; _, _, w = ns.GuideText(t.st, log[t.st.q]) end
			if w and w.area ~= here then r = 1 end
		end
		rank[t] = r
	end
	table.sort(todo, function(a, b)
		if rank[a] ~= rank[b] then return rank[a] < rank[b] end
		return a.i < b.i
	end)
end
-- (GuideSteps' ordering rules below, through ns: its pass was at Lua 5.1's 60 upvalues)
-- the zone (GuideSteps): where you are, unless another pays clearly more per level (or you've pinned this one: /gf
-- stay). legs: each zone's quests left, gold and XP; name: a zone's name for the words. The zone chosen, why, and the
-- best zone for your level (nil when it's the route's order that decides)
-- The zone you're working on stays yours over a zone's border (2026-12-08, the owner: handing in Protect Kaya a step
-- over the line into the Barrens, the guide went to Heart of Isha Awak, 3,400 yards off, over the Resonite Crystals
-- still to do in Stonetalon: "my next quest should be decided by where I am in the world not where I am in the zone").
-- The zone you were on last stays "here" while it has steps left, unless the map you're on has a step clearly nearer:
-- STICK_SHARE of the distance to your zone's nearest, over STICK_LOOK of each zone's next steps (yards in the world, on
-- your continent: ns.ArrowBearing). A zone border alone changes nothing
-- STICK_NEAR: only while your zone's next step is this near (a step over its border); farther, you've gone on (a
-- flight, the hearth, the route's next zone) and its steps left are for a later visit: the play-through to 60 with no
-- limit was Orc +1.0 h, Human +2.5 h, pulled back to them
local STICK_SHARE, STICK_LOOK, STICK_NEAR = 0.6, 12, 1500
local lastZone = nil   -- the zone you were working on: chosen the last pass while you stood in it (its key)
local function nearestOf(key, todo, log)
	local best, n = nil, 0
	for _, t in ipairs(todo) do
		if t.key == key then
			n = n + 1
			local w = t.where
			if not w and ns.GuideText then local _, _, ww = ns.GuideText(t.st, log and log[t.st.q]); w = ww end
			local y = w and ns.ArrowBearing and ns.ArrowBearing(w)
			if y and (not best or y < best) then best = y end
			if n >= STICK_LOOK then break end
		end
	end
	return best
end
-- The zone a flight, the hearth or a teleport was for, till you're in it (or TRIP_FOR seconds have gone by): it stays the
-- one you're working on however far the landing is, and a quest held for its camp but released there stays released
-- (Guide.lua). 2026-12-24, the play review: flown from Booty Bay to Duskwood for a quest in the north of Stranglethorn,
-- the guide, out of Stranglethorn, held the quest again and said "Fly to Booty Bay" for the boat to Desolace, and there
-- "Fly to Duskwood" again: five flights in a row, for 3 of 14 characters
local TRIP_FOR = 600
local trip   -- { key = the zone's, at = when the step was last shown }
function ns.GuideTripNote(first, key, here)
	local k = first and first.st and first.st.k
	if k == "fly" or k == "hearth" or k == "teleport" then trip = { key = key, at = GetTime() }
	elseif trip and trip.key == here then trip = nil end
end
function ns.GuideTripFor()
	if trip and GetTime() - trip.at > TRIP_FOR then trip = nil end
	return trip and trip.key
end
ns.GuideZoneStick = { share = STICK_SHARE, look = STICK_LOOK, near = STICK_NEAR, reset = function() lastZone, trip = nil, nil end }   -- (tests)

-- a zone over the sea with only THIN_QUESTS or fewer of its quests open isn't a crossing of its own while the route has a
-- zone on your side of the sea with THIN_ALT or more open within its next THIN_AHEAD steps: that zone first, and the
-- few over the sea are done when the route next crosses (still the route's first then, they're the first zone you go to
-- over there; with no such zone on your side, the crossing's made). 2026-12-13, the 40-60 dig: the guide took a boat
-- for a zone whose quests it had mostly done on a visit before (the route plans a visit for levels you reach sooner in
-- play), a Human's Booty Bay for Catelyn the Blade's two quests at 45, between Desolace and Feralas, and back. Played to
-- 60 (8 races, warrior), on three routes: 1178.3 -> 1169.0 h, 1194.1 -> 1187.6, 1178.4 -> 1175.9 (the Alliance 0.4-2.7
-- h quicker each, the Horde the same to 0.1 h); time to 25 the same. Tried: 3 and 4 (1174.1, the Horde up to 5 h
-- slower: a capital's hand-ins put off), 1 (1172.5), THIN_ALT 5, 10, 12 (1180.6, 1179.6, 1177.5), THIN_AHEAD 120, 400,
-- 1000 (1174.1 with 3, 1171.1, 1171.1); from level 40 only (3: 1180.8)
-- Nor is one you've outgrown, or your starting zone, with none of its quests in your log: someone who gets the guide at
-- 10 or 14 away from where their race begins, whose route starts with what's left there (2026-12-23, the advice review:
-- an undead of 14 in Orgrimmar sent by zeppelin to Tirisfal's quests of 8 to 12, with 22 open in the Barrens next door).
-- OUTGROWN: its open quests are this many levels under you, on average
local THIN_QUESTS, THIN_ALT, THIN_AHEAD, OUTGROWN = 2, 8, 200, 4
local function leftBehind(L, todo, log, level, start)
	local n, sum = 0, 0
	for _, t in ipairs(todo) do
		if t.key == L.key and t.st and t.st.q then
			if log and log[t.st.q] then return false end
			local Q = not start and ns.Quest and ns.Quest(t.st.q)
			if Q and Q.lvl then n, sum = n + 1, sum + Q.lvl end
		end
	end
	return start or n > 0 and sum / n <= (level or 0) - OUTGROWN
end
local function legPlace(t, log)
	local w = t.where
	if not w and ns.GuideText then
		local _, _, ww = ns.GuideText(t.st, log and log[t.st.q])
		w = ww
	end
	return w
end
local function thinFar(L, legs, todo, log, level, start)
	if not (L and L.area and ns.WorldPos and ns.PlayerWorld) then return nil end
	local mc = ns.PlayerWorld()
	local w, i0
	for _, t in ipairs(todo) do
		if t.key == L.key then
			w, i0 = legPlace(t, log), t.i
			if w then break end
		end
	end
	local lc = w and ns.WorldPos(w)
	if not (mc and lc and lc ~= mc and i0) then return nil end
	if L.n > THIN_QUESTS and not leftBehind(L, todo, log, level, start) then return nil end
	for _, t in ipairs(todo) do
		if t.i > i0 + THIN_AHEAD then break end
		local A = legs[t.key]
		if A and A ~= L and A.area and A.n >= THIN_ALT then
			local aw = legPlace(t, log)
			if aw and ns.WorldPos(aw) == mc then return A end
		end
	end
end
ns.GuideThinFar = { quests = THIN_QUESTS, alt = THIN_ALT, ahead = THIN_AHEAD }   -- (tests)

-- All that's left where you are is over your level, and the route has work for your level elsewhere: that zone, offered as
-- a row on the Next box (Tracker.lua; a click: ns.GuideFocus), the route's own choice left as it is. 2026-12-27 in game,
-- the owner, 36, flown to Grom'gol for quests of 38 to 41 with Arathi's six of 35 to 37 before them on the route: "I'm
-- level 36, there's no way this is efficient". (Left by itself instead: about the same to 60, some races slower)
-- Over: LEAVE_OVER levels or more over you, each step but the hand-ins; the zone: the one with the most steps
-- under that before the route's next step here (LEAVE_STEPS at least), else the first after it. { area, name } or nil
local LEAVE_OVER, LEAVE_STEPS = 2, 3
local function leaveOffer(chosen, todo, level, name)
	if not (chosen and chosen.area) then return nil end
	local function over(t)
		local Q = t.st and t.st.q and ns.Quest(t.st.q)
		local l = Q and (ns.QuestLevelOf(t.st.q) or Q.lvl)
		if not l then return nil end
		return l >= level + LEAVE_OVER
	end
	local from
	for _, t in ipairs(todo) do
		if t.key == chosen.key and t.st and t.st.k ~= "t" then
			if not over(t) then return nil end
			from = from or t.i
		end
	end
	if not from then return nil end
	local n, best = {}, nil
	for _, t in ipairs(todo) do
		if t.i and t.i > from and best then break end
		local a = t.st and t.st.leg and GS.legArea[t.st.leg]
		if a and a ~= chosen.area and t.i and t.i > 0 and not (t.lifted or t.low) and over(t) == false then
			n[a] = (n[a] or 0) + 1
			if n[a] >= LEAVE_STEPS and (not best or n[a] > n[best]) then best = a end
		end
	end
	return best and { area = best, name = name({ key = best, area = best }) } or nil
end
function ns.GuideLeaveOffer() return GS.leaveOffer end

-- Where the route is for your level, a step's index: the first stretch of PLACE_OF hand-ins whose quests are no more than
-- PLACE_LOW under you on average, from the first of them that isn't. What's before it was for lower levels. Halved down
-- to, as the levels rise along the route: reading every quest's row was 600 KB at a level 60's login (the speed check).
-- Kept till your level or the route changes
local PLACE_OF, PLACE_LOW, PLACE_BACK, BEHIND_LOW = 12, 3, 14, 4
local placeOf, placeN, placeLevel, placeAt
local function routePlace(level)
	local S = GS.steps
	if not (S and S.n and S.n > 0) then return 1 end
	if placeOf == S and placeN == S.n and placeLevel == level then return placeAt end
	local at, n = {}, 0   -- (the hand-ins' steps)
	for i = 1, S.n do
		local kl = S.kq[i] % 8192
		if kl % 4 == 2 then
			local leg = math.floor(kl / 4)
			if not GS.legClass[leg] and not (GS.legRace[leg] and ns.RaceIn and not ns.RaceIn(GS.legRace[leg])) then
				n = n + 1
				at[n] = i
			end
		end
	end
	local function lvl(k) return ns.QuestLevelOf(math.floor(S.kq[at[k]] / 8192)) or 0 end
	local lo, hi, place = 0, math.floor(n / PLACE_OF), 1   -- (stretches; hi: none, past its last quests, whatever's left of it)
	local all = hi
	local function there(w)
		local sum = 0
		for k = w * PLACE_OF + 1, (w + 1) * PLACE_OF do sum = sum + lvl(k) end
		return sum / PLACE_OF >= level - PLACE_LOW
	end
	while lo < hi do
		local mid = math.floor((lo + hi) / 2)
		if there(mid) then hi = mid else lo = mid + 1 end
	end
	-- (the levels dip as zones change: one a little before it may do as well)
	for w = math.max(0, lo - PLACE_BACK), lo - 1 do if there(w) then lo = w; break end end
	if lo < all then
		-- (from its first quest that isn't under that, or the end of the stretch before's)
		for k = math.max(1, (lo - 1) * PLACE_OF + PLACE_OF / 2 + 1), (lo + 1) * PLACE_OF do
			if lvl(k) >= level - PLACE_LOW then place = k > 1 and at[k - 1] + 1 or 1; break end
		end
	end
	placeOf, placeN, placeLevel, placeAt = S, S.n, level, place
	return place
end
ns.GuideRoutePlace = routePlace   -- (tests, the play-through)

-- What's left of a visit of the route's mostly done before you're there: LEFT_FEW steps or fewer, three in four of its steps those
-- of quests you've done, none of them a hand-in that's ready. No trip of its own: a later visit there takes it along.
-- 2026-12-29, the route review: a player who comes to the route in the middle went to eight zones in three hours for them
-- (half of its steps, not three in four: solo Horde ran out of quests, 3-5 h slower to 60)
local LEFT_FEW = 3
local function leftover(t, todo, log)
	local S, leg, n = GS.steps, t.st.leg, 0
	if not (S and S.n and leg and t.i) then return false end
	for _, o in ipairs(todo) do
		if o.st and o.st.leg == leg then
			local e = log[o.st.q]
			n = n + 1
			if n > LEFT_FEW or (o.st.k == "t" and e and e.complete) then return false end
		end
	end
	local size, done = 0, 0
	for d = -1, 1, 2 do
		local i = d < 0 and t.i or t.i + 1
		while i >= 1 and i <= S.n and math.floor((S.kq[i] % 8192) / 4) == leg do
			size = size + 1
			if ns.QuestDone(math.floor(S.kq[i] / 8192)) then done = done + 1 end
			i = i + d
		end
	end
	return done * 4 >= size * 3
end

function ns.GuideChooseZone(legs, todo, here, level, name, log)
	local xpMax = UnitXPMax and UnitXPMax("player") or 0
	if type(xpMax) ~= "number" then xpMax = 0 end
	local best, cur, start
	for _, L in pairs(legs) do
		if L.start and (not start or L.first < start.first) then start = L end
		-- what a zone is worth: gold per XP (a level) with Mount money on, else XP per minute (2026-11-25: Fast's, now
		-- the Levelling route's) counting getting there: TRAVEL_MIN for a zone you're not in, so one quick quest isn't a trip
		local byXp = not ns.MountMoney()
		if byXp then
			local m = (L.mins or 0) + ((here and L.area == here) and 0 or TRAVEL_MIN)
			L.rate = m > 0 and L.xp / m or 0
		else
			L.rate = L.xp > 0 and L.gold / L.xp or 0
		end
		if L.xp >= MIN_LEFT * xpMax and (not best or L.rate > best.rate or (L.rate == best.rate and L.first < best.first)) then
			best = L
		end
		if here and L.area == here and (not cur or L.first < cur.first) then cur = L end
	end
	-- (the zone you were on stays yours over a border: above)
	local prev, stuck = lastZone and legs[lastZone], false
	if prev and prev ~= cur and prev.area then
		local dPrev = nearestOf(prev.key, todo, log)
		local dHere = cur and nearestOf(cur.key, todo, log)
		if dPrev and (dPrev <= STICK_NEAR or ns.GuideTripFor() == prev.key) and not (dHere and dHere < STICK_SHARE * dPrev) then cur, stuck = prev, true end
	end
	local pinned = stays()[ns.PlayerName and ns.PlayerName() or "?"]
	local perLevel = function(L) return xpMax > 0 and ns.MoneyShort and ns.MoneyShort(L.rate * xpMax) or nil end
	local chosen, why
	local unit = not ns.MountMoney() and "XP per minute" or "gold per level"
	if GS.completionist and not (pinned and legs[pinned]) then   -- every quest: finish the zone you're in, then the route's next
		if cur then
			chosen, why = cur, "completing " .. name(cur) .. " (every quest)"
		elseif todo[1] then
			chosen = legs[todo[1].key]
			why = "next zone in level order, " .. name(chosen) .. " (every quest)"
		end
		best = nil
	elseif pinned and legs[pinned] then   -- /gf stay, or a zone picked in Details > Guide
		chosen = legs[pinned]
		why = (chosen == cur and "staying in " or "you picked ") .. name(chosen)   -- (the Next box's row: follow the route)
	-- your starting zone first, as a guide starts you (to 12, not 10: 2026-11-25, the play-through against the reference,
	-- hours to 25: a Troll shaman's Call of Fire ends at the Crossroads at 11 with Durotar unfinished, and "here in The
	-- Barrens" kept him there, the route's Silverpine passed over: Gold 17.6 to 16.3, Fast 18.4 to 17.5, the rest the same;
	-- 2026-12-16: 14, the builder's starting-zone quests' top, played the same to 60 for six races but held a Human at 12
	-- in Westfall to Elwynn, the speed check's skip 88% more work: 12 stays)
	elseif start and (start == cur or level < 12) then
		chosen, why = start, "your starting zone, " .. name(start)
		local alt = start ~= cur and thinFar(start, legs, todo, log, level, true)
		if alt then chosen, why = alt, "next on your route on this side of the sea, " .. name(alt) end
	elseif JOURNEY then
		-- the route is one journey (2026-11-23, wowgold.journey: the owner, "it should flow though the zones"): the zone of
		-- its next step for you. Not whatever's still open where you are: the route comes to a zone more than once, a few
		-- levels apart, and leaves work there on purpose. 2026-12-28, the route review: "what's here first" kept you in a
		-- zone on quests of 3 and more levels over you, 40% of the hours from 25 on (the owner, 34 in Desolace: "at this
		-- point I feel I should have been sent somewhere else already"); 9-11 h quicker to 50 with a route planned for it
		-- From where the route is for your level (routePlace): someone new to it at 30, or on the one before this, isn't sent
		-- back to its start, nor you for a quest missed ten levels ago; a hand-in still worth something aside
		if todo[1] then
			local place, first, last = routePlace(level), nil, nil
			local passed = {}   -- (visits looked at: true, only leftovers there)
			for _, t in ipairs(todo) do
				-- (a held one let go as the last thing left here, HOLDS.release: before you move on)
				if t.released then first = t; break end
				if not first and (t.i >= place or (t.st and t.st.k == "t" and (ns.QuestLevelOf(t.st.q) or 0) >= level - BEHIND_LOW)) then
					local leg = t.st and t.st.leg or 0
					local old = passed[leg]
					if old == nil then
						old = legs[t.key].area ~= here and leftover(t, todo, log)
						passed[leg], last = old, last or t
					end
					if not old then first = t end
				end
			end
			chosen = legs[(first or last or todo[1]).key]
			why = here and chosen.area == here and "here in " .. name(chosen) .. ", on your route" or "next on your route, " .. name(chosen)
		end
		best = nil
	elseif cur and (not best or best == cur or cur.rate >= best.rate * (1 - MARGIN)) then
		chosen = cur
		local more = (best and best ~= cur) and math.floor((best.rate / math.max(cur.rate, 1e-9) - 1) * 100 + 0.5) or 0
		why = more >= 5 and string.format("here in %s: %s pays only %d%% more, not worth the trip", name(cur), name(best), more)
			or ("here in " .. name(cur) .. ": the best for your level right now")
	elseif best then
		chosen = best
		if cur and cur.rate > 0 then
			why = string.format("%s pays %d%% more " .. unit .. " than here (%d %s left)", name(best),
				math.floor((best.rate / cur.rate - 1) * 100 + 0.5), best.n, best.n == 1 and "quest" or "quests")
		else
			local pl = ns.MountMoney() and perLevel(best) or nil
			why = string.format("best for your level: %s (%d quests%s)", name(best), best.n, pl and (", ~" .. pl .. " a level") or "")
		end
	elseif todo[1] then
		chosen = legs[todo[1].key]
		why = "next on your route, " .. name(chosen)
	end
	if chosen and not chosen.area then why = "next on your route" end   -- (older quest data: no zones marked in the route)
	chosen = chosen or { key = "none" }
	-- (kept: a zone chosen while you stood in it, or kept over a border just now; not one chosen from elsewhere, your
	-- starting zone's rule from the Barrens: that's no zone you were working on)
	GS.leaveOffer = not pinned and not GS.completionist and here and chosen.area == here and leaveOffer(chosen, todo, level, name) or nil
	lastZone = (chosen.key ~= "none" and ((here and chosen.area == here) or stuck)) and chosen.key or nil
	return chosen, why, best
end
-- your class quests not right here (GuideSteps' clsAway), placed in the order: where the route passes each, else after
-- the place you're at, or when the route takes you to its zone or continent; training before a long trip. zoneEnd: the
-- order's last step of the chosen zone. The order
function ns.GuideClassPlaces(order, clsHere, clsAway, zoneEnd, log)
	local after, tail, wh, far, now1 = {}, {}, {}, {}, {}
	-- (each step's place worked out as it's needed, ~3 ms over a long order: in a guide pass, its share of the frame
	-- spent, on from here next frame; Guide.lua's GuideSlice. 2026-12-07, the speed check)
	local slice = ns.GuideSlice or function() end
	for _, c in ipairs(clsAway) do
		local at, looked = nil, 0
		-- (training before a long trip, TRAIN_TRIP: the trainer near you, the route's next step far off)
		-- (the trainer's distance from where you are now: the nearest trainer's answer is kept a while, Services.lua)
		local ty = c.train and c.where and ns.ArrowBearing and ns.ArrowBearing(c.where)
		if ty and ty <= TRAIN_TRIP then
			for k = #clsHere + 1, #order do
				local u = order[k]
				if not u.special and u.key ~= "class" then
					if wh[u] == nil then
						slice()
						local _, _, w = ns.GuideText(u.st, log[u.st.q])
						wh[u] = u.where or w or false
					end
					if wh[u] then
						local yn, _, whyNot = ns.ArrowBearing(wh[u])
						if (yn and yn >= ty * TRAIN_TRIP_X) or (not yn and whyNot == "on another continent") then
							c.beforeTravel = true
							now1[#now1 + 1] = c
						end
					end
					break
				end
			end
		end
		local mount = not c.train and mountStep(c.st)
		if c.where and ns.YardsBetween and not mount then
			for k = #clsHere + 1, #order do
				local u = order[k]
				if not u.special and u.key ~= "class" then
					looked = looked + 1
					if looked > CLASS_SCAN then break end
					if wh[u] == nil then   -- (each step's place worked out once in this pass)
						slice()
						local _, _, w = ns.GuideText(u.st, log[u.st.q])
						wh[u] = u.where or w or false
					end
					local d = wh[u] and ns.YardsBetween(wh[u], c.where)
					if d and d <= CLASS_PASS then at = u; break end
				end
			end
		end
		-- in another zone the route goes to later: when it's there (by a step passing close, else its first step
		-- there), not a trip now. 2026-12-01 in game, the owner, a level 10 warrior in Mulgore sent 3,491 yards to
		-- Veteran Uzzek in the Barrens: "do I need to run there now? wouldn't it be better to get Thunder Bluff flight
		-- path". The route's Barrens steps were more than CLASS_SCAN steps on
		if not at and c.where and not c.train and not mount and c.where.area ~= myArea() then
			local first, inZone, looked2 = nil, 0, 0
			for k = #clsHere + 1, #order do
				local u = order[k]
				if not u.special and u.key ~= "class" then
					looked2 = looked2 + 1
					if looked2 > CLASS_FAR_SCAN then break end
					if wh[u] == nil then
						slice()
						local _, _, w = ns.GuideText(u.st, log[u.st.q])
						wh[u] = u.where or w or false
					end
					local w = wh[u]
					if w and w.area == c.where.area then
						first = first or u
						local d = ns.YardsBetween and ns.YardsBetween(w, c.where)
						if d and d <= CLASS_PASS then at = u; break end
						inZone = inZone + 1
						if inZone > CLASS_SCAN then break end
					end
				end
			end
			at = at or first
		end
		local over = c.where and not c.train and not mount and ns.ZoneOver(c.where.area, UnitLevel and UnitLevel("player") or 60)
		local _, _, why = nil, nil, nil
		if not at and c.where and ns.ArrowBearing then _, _, why = ns.ArrowBearing(c.where) end
		if now1[#now1] == c then
			-- (placed first, below)
		elseif at then
			after[at] = after[at] or {}
			table.insert(after[at], c)
		elseif mount then   -- (your mount: next, on this continent or not)
			now1[#now1 + 1] = c
		elseif c.train then   -- (behind: after this place; else when the route passes a trainer)
			if c.special.behind then tail[#tail + 1] = c else far[#far + 1] = c end
		elseif why == "on another continent" or over then
			-- (when the route takes you there: 2026-11-25, the play-through, a Troll shaman at 23 in the Barrens
			-- was sent by zeppelin to Alterac for Grant's Shield's accept and straight back)
			far[#far + 1] = c
		else
			tail[#tail + 1] = c
		end
	end
	-- the ones the route doesn't pass: once you've done the place you're at, not after the whole zone
	-- (2026-11-25: after the zone, a hunter's pet and a warlock's Voidwalker came past level 12; the owner wants
	-- class quests worked in, and the Voidwalker taken where it's offered)
	local hubEnd = #clsHere
	for k = #clsHere + 1, math.min(#order, zoneEnd) do
		local u = order[k]
		if u.special or u.key == "class" then break end
		if wh[u] == nil then
			local _, _, w = ns.GuideText(u.st, log[u.st.q])
			wh[u] = u.where or w or false
		end
		local d = wh[u] and ns.ArrowBearing and ns.ArrowBearing(wh[u])
		if not d or d > CLASS_HERE then break end
		hubEnd = k
	end
	zoneEnd = hubEnd
	local out, pending = {}, {}
	for k, t in ipairs(order) do
		out[#out + 1] = t
		for _, c in ipairs(after[t] or {}) do pending[#pending + 1] = c end
		-- (after the step and the rest of its spot's objectives: not in the middle of a "c<q>+<q>" step)
		local nx = order[k + 1]
		if not (t.st.grp and nx and nx.st.grp == t.st.grp) then
			for _, c in ipairs(pending) do out[#out + 1] = c end
			pending = {}
		end
		if k == zoneEnd then for _, c in ipairs(tail) do out[#out + 1] = c end end
	end
	for _, c in ipairs(pending) do out[#out + 1] = c end
	if zoneEnd == 0 then for i = #tail, 1, -1 do table.insert(out, 1, tail[i]) end end
	for _, c in ipairs(far) do out[#out + 1] = c end
	for i = #now1, 1, -1 do table.insert(out, #clsHere + 1, now1[i]) end
	order = out
	return order
end
-- a quest to take right beside you, before a step a walk away (GuideSteps, after the hand-ins first: handinsHere of
-- them); the order changed in place
function ns.GuideTakeNear(order, handinsHere, log, here)
	local first
	for k, t in ipairs(order) do if not t.special and k > handinsHere then first = k; break end end
	local nlog0 = 0
	for _ in pairs(log) do nlog0 = nlog0 + 1 end
	if first and ns.ArrowBearing and nlog0 < ns.QuestLogMax() and not (IsIndoors and IsIndoors()) then
		local t1 = order[first]
		local _, _, w1 = ns.GuideText(t1.st, log[t1.st.q])
		w1 = t1.where or w1
		local d1, _, why1 = nil, nil, nil
		if w1 then d1, _, why1 = ns.ArrowBearing(w1) end
		local reach = (((d1 and d1 >= TAKE_FAR) or why1 == "on another continent") and TAKE_NEAR)
			or (d1 and d1 >= TAKE_MID and TAKE_HERE) or nil
		-- (a plan you chose leading, a dungeon run, an event's or a reputation's quests, or your class quests first: only
		-- one right beside you, TAKE_HERE. 2026-12-16, the guide review's stage 6: the run's rule has the quests you
		-- haven't taken here wait till after it, GuideRunAfter, and this one then put a route accept 300 yards off ahead
		-- of the run, and of class quests first, anyway)
		local k1 = t1.key
		if reach and ((k1 == "dungeon" and not t1.leftover) or k1 == "event" or k1 == "rep"
				or (k1 == "class" and ns.ClassFirsting and ns.ClassFirsting() and ns.ClassKeyNow and ns.ClassKeyNow(t1.st.q))) then
			reach = math.min(reach, TAKE_HERE)
		end
		if reach then
			local pick, pd
			local function whereOf(t)
				local _, _, w = ns.GuideText(t.st, log[t.st.q])
				return t.where or w
			end
			local function takeable(t)   -- where it's taken, or nil: not one to take on the way out
				-- (not a timed or escort quest: taking it starts the clock, or the escort, and the step after is
				-- a walk away)
				local Q = not t.special and t.st.k == "a" and t.key ~= "class" and ns.Quest(t.st.q)
				-- (nor one of a later visit here with the log filling up: 2026-12-29, the route review: a second visit's 25
				-- quests taken on the first, the log at 40, and the next zone's quests couldn't be taken)
				if Q and t.st.leg and t1.st.leg and t.st.leg > t1.st.leg and nlog0 >= ns.QuestLogMax() - ns.LATER_FREE then return nil end
				local w = Q and not (Q.timer or Q.escort) and whereOf(t)
				return w and w.area == here and w or nil
			end
			local places = {}   -- (looked up once: for the count below too)
			for k = first + 1, math.min(#order, first + TAKE_SCAN) do
				local w = takeable(order[k])
				local y = w and ns.ArrowBearing(w)
				if w then places[#places + 1] = { t = order[k], w = w } end
				if y and y <= reach and (not pd or y < pd) then pick, pd = k, y end
			end
			if pick then
				local t = table.remove(order, pick)
				t.takeNear, t.pullThr = true, reach
				table.insert(order, first, t)
				-- (how many there are with those beside that one, and beside those: each comes up as the one before is taken. The
				-- list had one and then the class quest across the sea, with four more to take at the Sepulcher. Only counted:
				-- moved up with it, 14 characters came to 60 four hours later in all, auto-accept and the round of a town's
				-- stops going by the list. 2026-12-24, the play review)
				local from
				for _, p in ipairs(places) do
					p.c, p.n, p.x = ns.WorldPos(p.w)
					if p.t == t then from = p end
				end
				t.takeCount = 1
				while from and nlog0 + t.takeCount < ns.QuestLogMax() do
					local best, bd
					from.seen = true
					for _, p in ipairs(places) do
						local y = p.c and p.c == from.c and not p.seen and (p.n - from.n) ^ 2 + (p.x - from.x) ^ 2
						if y and y <= reach * reach and (not bd or y < bd) then best, bd = p, y end
					end
					from = best
					if best then t.takeCount = t.takeCount + 1 end
				end
			end
		end
	end
end
-- your quest log full: what makes room comes before a quest you can't take (a hand-in that's ready in this zone, else the
-- first objective here of a quest you have). The step was "Accept ...: your quest log is full" till you dropped one
-- (2026-12-29, the route review: 20 quests of Riverglades never taken that way, a grind of 30 hours at 58)
function ns.GuideRoomFirst(order, log, here)
	local t1, n = order[1], 0
	if not t1 or t1.special or t1.st.k ~= "a" or log[t1.st.q] then return end
	for _ in pairs(log) do n = n + 1 end
	if n < ns.QuestLogMax() then return end
	local work
	for k, t in ipairs(order) do
		local e = not t.special and t.st.k ~= "a" and log[t.st.q]
		if e and (t.st.k == "t" and e.complete or not work and t.st.k == "c" and not e.complete) then
			local _, _, w = ns.GuideText(t.st, e)
			w = t.where or w
			if w and w.area == here then
				work = k
				if t.st.k == "t" then break end
			end
		end
	end
	if work then table.insert(order, 1, table.remove(order, work)) end
end
-- objectives right beside you first (GuideSteps' list, changed in place)
function ns.GuideNearFirst(list, log)
	if #list > 1 and not list[1].special and not list[1].visit and not list[1].held and list[1].where and ns.ArrowBearing
		and not (IsIndoors and IsIndoors()) then
		local first = ns.ArrowBearing(list[1].where)
		local pick, py
		-- ...but not while a quest that shares its step (the route's "c<q>+<q>": their mobs mixed) is about to be taken
		-- near you (2026-11-25 in game, the owner, at the Crossroads: "you have me farming plainstriders without picking
		-- up the other quests when some of these mob groups overlap, I could be doing 3 quests at the same time"; the
		-- beaks were pulled ahead of Raptor Thieves' and Thork's accepts, the route's step for all three after them)
		local function waitsForMates(l, upto)
			local g = l.i and GS.steps.grp[l.i]
			if not g then return false end
			local mates, j = {}, l.i
			while j > 1 and GS.steps.grp[j - 1] == g do j = j - 1 end
			while GS.steps.grp[j] == g do mates[math.floor(GS.steps.kq[j] / 8192)] = true; j = j + 1 end
			for k = 1, upto - 1 do
				local e = list[k]
				for _, q in ipairs(e.quests or {}) do
					if mates[q] and not log[q] and e.where then
						local y = ns.ArrowBearing(e.where)
						if y and y <= MATE_NEAR then return true end
					end
				end
			end
			return false
		end
		-- ...nor ahead of a quest to take right here: what you'll do out there is taken before you head out (2026-11-25 in
		-- game, the owner: "We should really be collecting what we can / what we intend to do in each area before we
		-- head out")
		local takeHere = false
		local f1 = list[1]
		if first and first <= HUB_NEAR and (f1.st.k == "a" or f1.does) then
			for _, d in ipairs(f1.does or { f1.st }) do if d.k == "a" then takeHere = true end end
		end
		for i = 2, takeHere and 1 or #list do   -- (the pass's 8: what the play-through has always measured, 2026-12-04)
			local l = list[i]
			-- (not one done as you go: its step is for finishing it, after the rest of the zone)
			if l.st.k == "c" and not l.special and not l.spread and l.where and not waitsForMates(l, i) then
				local y = ns.ArrowBearing(l.where)
				if y and (y <= NEAR_OBJ or (first and first >= TAKE_FAR and y <= OBJ_WIDE and y < first / 4)) and (not first or y < first) and (not py or y < py) then pick, py = i, y end
			end
		end
		-- (not ahead of a timed quest running or an escort under way: ns.GuideClockFirst put it first)
		local f1q = not f1.special and f1.st.k == "c" and ns.Quest(f1.st.q)
		if pick and not (f1q and (f1q.timer or f1q.escort)) then
			local l = table.remove(list, pick)
			l.why = "right here: do it on the way"; l.rule, l.tier = "nearObj", GS.TIER.nearObj
			l.pull = (py <= NEAR_OBJ) and NEAR_OBJ or OBJ_WIDE
			table.insert(list, 1, l)
		end
	end
end
-- while you're here (GuideSteps): a later step right beside you, from the order, not one the list shows; or nil
function ns.GuideNearbyStep(list, order, log, here)
	local shown = {}   -- (the pass's 8: limited to the Next box's 3, a Human took 1.6 h longer to 60; 2026-12-04)
	for k = 1, #list do for _, q in ipairs(list[k].quests or {}) do shown[q] = true end end
	local nearby
	-- (a giver's quest only in a leg you're on now, the steps on show's: one for a later visit here is a later loop's,
	-- 2026-12-17, the owner: "establish the loops and take what's needed")
	local legs = {}
	for k = 1, #list do if list[k].st and list[k].st.leg and not list[k].special then legs[list[k].st.leg] = true end end
	for _, t in ipairs(order) do
		if not shown[t.st.q] and (t.st.k == "c" or (t.st.k == "a" and t.key == (here or "?") and legs[t.st.leg])) then
			local title, sub, w = ns.GuideText(t.st, log[t.st.q])
			local yards = w and ns.ArrowBearing and ns.ArrowBearing(w)
			if yards and yards <= (t.st.k == "c" and NEAR_OBJ or NEAR_GIVER) and (not nearby or yards < nearby.yards) then
				nearby = { st = t.st, title = title, sub = sub, where = w, yards = yards }
			end
		end
	end
	return nearby
end

local function sayHeld(held, chosen)
	if not (ns.Print and chosen and chosen.key) then return end
	for _, h in ipairs(held) do
		if h.key == chosen.key and not saidHeld[h.st.q] then
			saidHeld[h.st.q] = true
			ns.Print("Guide: holding " .. ns.GuideHeldWords(h) .. ".")
		end
	end
end

-- a quest in your log ready to hand in: done, or with nothing to do but the hand-in (2026-11-24 in game: A Simmering
-- Storm, "bring the orb to Rezlak", has no objectives and the game never calls it complete; it read "Drop")
-- seconds left on a timed quest in your log, or nil (the newer client's C_QuestLog.GetTimeAllowed: allowed, elapsed;
-- the older one's quest timers by log index)
function ns.QuestTimeLeft(q)
	local Q = C_QuestLog
	if Q and Q.GetTimeAllowed then
		local ok, total, elapsed = pcall(Q.GetTimeAllowed, q)
		if ok and type(total) == "number" and type(elapsed) == "number" and total > 0 then return math.max(0, total - elapsed) end
	end
	return nil
end

-- the clock (2026-12-05 in game, the owner: Trial at the Field of Giants "is already failed before I was told to start
-- it and there was no urgency given on it"): a timed quest in your log, running, has its steps first, ahead of every
-- "near you" rule, hold and visit (a hand-in right by you, HANDIN_NEAR, stays ahead: seconds). A failed quest's steps
-- give way to one: abandon it and take it again from its giver
function ns.GuideClockFirst(order, log)
	-- (a giver taken to be away, below: their quests to take set aside for now)
	if ns.GiverAwayAny and ns.GiverAwayAny() then
		local kept = {}
		for _, t in ipairs(order) do
			local w = t.where
			if not w and t.st and t.st.k == "a" and not t.special then local _, _, ww = ns.GuideText(t.st, nil); w = ww end
			if not (t.st and t.st.k == "a" and not t.special and w and w.whoId and ns.GiverAway(w.whoId)) then kept[#kept + 1] = t end
		end
		order = kept
	end
	local running, failed = {}, {}
	for q, e in pairs(log) do
		local Q = ns.Quest(q)
		-- (an escort failed: its NPC takes a long while to come back, so it's skipped, not sent back to; 2026-12-05 in
		-- game, the owner, Gilthares gone after Free From the Hold failed: "this quest should be a skip if the dude isn't
		-- here, the respawn is very very long")
		if e.failed and Q and Q.escort then
			ns.GuideSkipFor(q, "the escort failed and its NPC takes a long while to come back")
			failed[q] = false
		elseif e.failed then failed[q] = Q
		-- (a timed quest's clock, or an escort under way: its objectives first. 2026-12-08 in game, the owner escorting
		-- Kaya, the guide sending him 700 yards off to Boulderslide Ravine: "the quest guide is saying to go do something
		-- else again")
		elseif Q and (Q.timer or Q.escort) and not ns.ReadyToHandIn(e) then running[q] = true end
	end
	if not next(running) and not next(failed) then return order end
	local front, rest, keep = {}, {}, 0
	for k, t in ipairs(order) do   -- (hand-ins right by you, already first, stay first)
		if t.st and t.st.k == "t" and not t.special and k == keep + 1 and (t.pullThr or 0) <= HANDIN_NEAR and t.pullThr then
			keep = k
		end
	end
	for k, t in ipairs(order) do
		local q = t.st and t.st.q
		if k <= keep then front[#front + 1] = t
		elseif q and failed[q] ~= nil and not t.special then   -- (its own steps go: the one below stands for them, or none)
		elseif q and running[q] and not t.special and t.st.k ~= "a" then t.placed = "timed"; table.insert(front, keep + 1 + (#front - keep), t)
		else rest[#rest + 1] = t end
	end
	local skipped = GS.skips()
	for q, Q in pairs(failed) do
		-- (an escort: skipped above; one you skipped: no step to take it again, or Skip did nothing and the arrow stayed
		-- on it. 2026-12-22, the product review)
		if Q ~= false and not skipped[q] then
		local _, _, w = ns.GuideText({ k = "a", q = q }, nil)
		table.insert(front, keep + 1, { st = { k = "redo", q = q }, key = "redo", special = {
			title = ns.TF("Take {1} again", ns.LocalQuest(q, Q and Q.name or "the quest")),
			sub = (w and w.who) and ("abandon it, then " .. w.who) or "abandon it in your quest log, then take it again",
			where = w, why = "it failed" .. ((Q and Q.timer) and " (its time ran out)" or "")
				.. ": abandon it in your quest log and its giver gives it again" } })
		end
	end
	for _, t in ipairs(rest) do front[#front + 1] = t end
	return front
end

-- a planned dungeon run's steps come first, but not ahead of the quests you carry where you are when the run's next step
-- is somewhere else: their steps on this map (objectives, hand-ins) are moved to the front, in their order, and the run
-- goes after them; the quests you haven't taken here yet wait till after it. Returns how many went first (the run goes
-- in after them). 2026-12-05, the quest-carry investigation (the owner's level 13-20 Tauren warrior): his Ragefire Chasm
-- run, planned at 16 in the Barrens, sent him at once to Orgrimmar and Undercity for its pick-ups; Silverpine was next
-- door, and about 20 Barrens quests he carried waited ~8 hours of play.
-- For RUN_WAIT levels from when the run first would take you away (db.dungeonWait, per character and run), then the run
-- goes first as before (2026-12-05, the play-through: waiting with no end, a Zul'Farrak run waited from 45 to 60, every
-- zone having quests of yours in it). Measured on the play-through, dungeons on, runs to 30 (warriors; hours to 60,
-- quests carried 3+ h): Tauren 134.1 -> 132.3 h and 165 -> 145, Orc 134.1 -> 133.2 and 160 -> 143, Troll 133.4 -> 132.6
-- and 158 -> 145, Undead 136.6 -> 133.6 and 167 -> 152, Human 131.5 -> 129.0 and 150 -> 131, Night Elf 134.4 -> 133.4
-- and 153 -> 136, Dwarf and Gnome 131.2 -> 129.2 and 156 -> 129; to 25 the same or quicker, dungeon quests done the same
local RUN_WAIT = 2
function ns.GuideRunAfter(order, runTodo, log, here, run)
	local first = runTodo[1]
	if not (here and first and ns.GuideText and ns.db) then return 0 end
	local w = first.special and first.special.where or first.where
	if not w then
		local _, _, fw = ns.GuideText(first.st, log[first.st.q])
		w = fw
	end
	if w and w.area == here then return 0 end   -- (the run's next step is here: nothing left behind)
	local who, id = ns.PlayerName and ns.PlayerName() or "?", run and run.id or 0
	local level = UnitLevel and UnitLevel("player") or 1
	ns.db.dungeonWait = ns.db.dungeonWait or {}
	local W = ns.db.dungeonWait[who]
	if not (W and W.id == id) then
		W = { id = id, level = level }
		ns.db.dungeonWait[who] = W
	end
	if level - W.level >= RUN_WAIT then return 0 end
	local front, rest = {}, {}
	for _, t in ipairs(order) do
		local st, mine = t.st, false
		if st and st.q and log[st.q] and (st.k == "c" or st.k == "t") and not t.special then
			local _, _, tw = ns.GuideText(st, log[st.q])
			tw = t.where or tw
			mine = tw and tw.area == here or false
		end
		if mine then front[#front + 1] = t else rest[#rest + 1] = t end
	end
	if #front == 0 then return 0 end
	local n = #front
	for i, t in ipairs(rest) do front[n + i] = t end
	for i, t in ipairs(front) do order[i] = t end
	return n
end

function ns.ReadyToHandIn(e)
	if not e or e.failed then return false end   -- (a failed one is taken again, not handed in: 2026-12-05)
	if e.complete then return true end
	if not (type(e.objectives) == "table" and #e.objectives == 0) then return false end
	-- (and the data agrees it has nothing to do: not one whose objectives the game hasn't sent yet)
	local Q = ns.Quest and ns.Quest(e.id)
	local o = Q and Q.obj
	-- (nor an escort or a quest with a place to reach: nothing in the data to count, but done only when the game says;
	-- 2026-12-05 in game, Free From the Hold read "Hand in" while Gilthares was still being walked to Ratchet)
	if Q and (Q.escort or (ns.GuideTrigOf and ns.GuideTrigOf(e.id))) then return false end
	return Q ~= nil and not (o and ((o[1] and #o[1] > 0) or (o[2] and #o[2] > 0) or (o[3] and #o[3] > 0)))
end

-- which rule placed a step where it is, and its tier (the guide review's stage 6, 2026-12-16): the tiers, first to last,
-- are 1 urgent (a timed quest's clock, a failed one to take again, an item that starts a quest), 2 at hand (right here:
-- a hand-in, a quest to take, objectives beside you, a step you're held to), 3 your plan (class quests first, a dungeon
-- run, an event's or a reputation's quests), 4 detours (a hand-in on the way, before you leave, a town visit, the hearth
-- first, catching up, a camp's quests together, training, class quests where the route passes them), 5 the route. A
-- step's flags are set by the rule that moved it; the pass runs them in a fixed order, so a later rule's flag says who
-- moved it last (Guide.lua's GuideSteps, top to bottom): read latest first
GS.TIER = { timed = 1, redo = 1, startItem = 1,
	nearObj = 2, handinHere = 2, takeNear = 2, held = 2, trainHere = 2,
	classFirst = 3, dungeon = 3, event = 3, rep = 3,
	leaveFirst = 4, visit = 4, catchUp = 4, handinWay = 4, campTake = 4, hearthFirst = 4, release = 4, class = 4,
	train = 4, travel = 4, leftover = 4, grind = 4, farm = 4,
	replan = 5, route = 5 }
function GS.RuleOf(t, clsFirst)
	if t.placed == "timed" then return "timed" end
	if t.leaveFirst then return "leaveFirst" end
	if t.visitHead then return "visit" end
	if t.key == "use" then return "startItem" end
	if t.key == "redo" then return "redo" end
	if t.takeNear then return "takeNear" end
	if t.catchUp then return "catchUp" end
	if t.placed == "handinHere" or t.placed == "handinWay" then return t.placed end
	-- (held: kept first by Visit.lua's hold. One a rule above put first this pass names that rule; the hold only keeps it)
	if t.held then return "held" end
	if t.campTake then return "campTake" end
	if t.hearthFirst then return "hearthFirst" end
	if t.released then return "release" end
	if t.train then return t.beforeTravel and "trainHere" or "train" end
	if t.key == "travel" or (t.st and (t.st.k == "fly" or t.st.k == "boat" or t.st.k == "hearth" or t.st.k == "teleport")) then
		return "travel"
	end
	if t.key == "dungeon" then return t.leftover and "leftover" or "dungeon" end
	if t.key == "event" or t.key == "rep" or t.key == "grind" or t.key == "farm" then return t.key end
	if t.key == "class" then return (clsFirst and ns.ClassKeyNow and t.st and ns.ClassKeyNow(t.st.q, UnitLevel and UnitLevel("player") or 1)) and "classFirst" or "class" end
	if t.replanned then return "replan" end
	return "route"
end

-- (for the guide's other files: ns.GuideShared)
GS.CLASS_HERE, GS.replan, GS.hearthFirst, GS.sayHeld = CLASS_HERE, replan, hearthFirst, sayHeld
