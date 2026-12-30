-- A town visit (2026-11-27, the owner: "I can be walking in a town and it can flip flop between different quests and
-- route for me to take. I think this should be more linear? ... you should know that I'm back in camp, all of these
-- quests exist, I need to pick up x out of y quests, route me to sell and repair, and send me back out questing"; and
-- "also repair when gear gets low"). The guide's steps are worked out again every 60 yards you move, and its "near
-- you" rules (hand-ins within 150 yards, a quest to take beside you, objectives right here) each pull a step first as
-- you cross their line, so in a town the first step changed as you walked round it.
--
-- Now, when you reach a place where the route's next accepts and hand-ins are (their NPCs within VISIT_R of each
-- other, one of them among the guide's first steps and within VISIT_ARRIVE of you), Goldfang fixes a visit: every
-- accept and hand-in the guide has there (as many accepts as your log has room for), your class trainer when training
-- is due, a flight path to learn or an inn to make home there, and a vendor stop when your bags are nearly full
-- (BAGS_AT free or fewer) or your gear is worn (REPAIR_AT: then only at a vendor that repairs). The stops are put in the
-- order that's the shortest walk from you through them all and on to where the guide goes next, once, as you arrive;
-- after that the list only shrinks as you do them. Walking round never changes it. A stop that turns up while you're
-- there (a hand-in now ready, a quest a hand-in opened, your bags filling) goes in where it adds the least walk, the
-- rest as they were. Once you're well away (VISIT_LEAVE) the visit ends; with every stop done the guide sends you out.
--
-- Outside a visit (ns.GuideHoldApply / ns.GuideHoldNote): a step a "near you" rule put first stays first until it's
-- done or you're HOLD times that rule's yards from it, so it doesn't flip on the road either.
local _, ns = ...

local VISIT_R = 150        -- yards: accepts and hand-ins this near each other are one place (a camp, a town)
local VISIT_SPAN = 250     -- yards: ...and no farther than this from the first of them (a town, not a chain over a zone)
local VISIT_LOOK = 4       -- the guide's first steps (not counting an item to use, a flight) looked at for one beside you
local VISIT_ARRIVE = 150   -- yards: you're at it
local VISIT_LEAVE = 300    -- yards from the place's middle (at least VISIT_R past its farthest stop): you've left
local VISIT_SCAN = 40      -- the guide's steps looked at for the place's other stops
local VISIT_PERM = 7       -- stops: up to this many, every order is tried; more, the nearest next and then swaps
local VISIT_GAIN = 0.9     -- the shortest way round only when it's this share of the guide's own order's walk or less
-- a route quest the guide takes on a later round, given by one of the visit's NPCs: taken now too (no walk back for it),
-- while your log keeps LATER_FREE free slots after the visit's own accepts; its objectives and hand-in keep their place
-- on the route (ns.VisitEarly: Guide.lua holds them until the route gets to where it would have taken it). 2026-11-27,
-- the owner: "I'd expect picking a quest up that you're next to doesn't cost too much time, but if you know the quest
-- does not align with the selected plan (levelling) then don't pick it up"
local LATER_FREE = 5
ns.LATER_FREE = LATER_FREE   -- (GuideTakeNear's too)
local LATER_ON = true
-- ...and only this loop's (2026-12-17, the owner: "we should establish the loops and take what's needed"): a later
-- accept whose route step is in a leg you're on now, the visit's own steps' legs (a later visit to this place is a later
-- loop: its quests are taken then). ns.VisitTune: the play-through's experiments
local LATER_LOOP = true
ns.VisitTune = { later = LATER_ON, loop = LATER_LOOP }
-- ...and at an NPC of the place that isn't one of its stops (a stop of its own, within VISIT_R of one): off. Measured
-- 2026-11-27 on the play-through (to 60, --camps --field --bags): 0.1-0.7 h slower for four of the five runs, the
-- extra pick-ups shifting when you travel (a hearth or zeppelin taken at another time); at the stops' own NPCs, no
-- race slower
local LATER_NEARBY = false
local BAGS_AT, REPAIR_AT = ns.BAGS_AT, ns.REPAIR_AT   -- (Common.lua)
local HOLD, HOLD_MORE = 2, 200   -- a step a "near you" rule put first stays first until you're this many times its yards
-- off (at most HOLD_MORE yards past them)...
local HOLD_JUMP = 200      -- ...or you've moved this far between two guide passes (a flight, your hearth, a boat)
-- the merchants a vendor stop can be at (Services.lua's MERCHANTS), and the steps of the guide's own that are stops too
local MERCHANTS = { "repair", "general", "food", "reagent", "ammo", "poison" }
local SPECIAL_STOPS = { train = true, getfp = true, home = true }


local secret = ns.Secret
local function dist(a, b) return ns.YardsBetween and a and b and ns.YardsBetween(a, b) or nil end

-- ---------------------------------------------------------------- bags and gear

-- (ns.BagsFree, ns.BagsNearlyFull, ns.RepairDue: Common.lua)

-- ---------------------------------------------------------------- where things are

local function mySide() return ns.Side() or "H" end

-- the vendors you can use within VISIT_R of one of pts (all on map area): { {who, area, x, y, repair}, ... }, nearest to
-- `from` first
local function merchantsAt(area, pts, from)
	local out, seen = {}, {}
	local map = ns.qdb and ns.qdb.maps and ns.qdb.maps[area]
	local s = mySide()
	for _, kind in ipairs(MERCHANTS) do
		for _, t in ipairs(ns.ServiceList and ns.ServiceList(kind) or {}) do
			if not t.f or t.f:find(s, 1, true) then
				for a, sp in pairs(t.spawns or {}) do
					if a == area or (map and ns.qdb.maps[a] == map) then
						for i = 1, #sp - 1, 2 do
							local p = { area = a, x = sp[i], y = sp[i + 1], who = t.name, npc = true, whoId = t.id, repair = kind == "repair" }
							local key = (t.id or t.name) .. ":" .. i
							for _, q in ipairs(pts) do
								local d = dist(p, q)
								if d and d <= VISIT_R then
									-- (one that repairs is listed once, as a repairer: the first kind it's under)
									if not seen[key] then seen[key] = true; p.d = dist(p, from) or 1e9; out[#out + 1] = p end
									break
								end
							end
						end
					end
				end
			end
		end
	end
	table.sort(out, function(a, b)
		if a.d ~= b.d then return a.d < b.d end
		return (a.who or "") < (b.who or "")
	end)
	return out
end

-- who a step is done with: one key per NPC or object (accepts and hand-ins there are one stop), else the step's own
local function nodeOf(t)
	if t.special then return "s:" .. tostring(t.st and t.st.k) end
	local Q = ns.Quest(t.st.q)
	local g = Q and ((t.st.k == "a" and Q.start) or (t.st.k == "t" and Q.finish))
	local n = g and g[1] and g[1][1]
	if n then return "n" .. n end
	local o = g and g[2] and g[2][1]
	if o then return "o" .. o end
	return t.st.k .. t.st.q
end

-- a step that can be a stop of a visit: "a", "t" or "s" (a special of the guide's own done in town), else nil.
-- Accepts of the zone you're doing (the guide's chosen zone) or your class's; hand-ins of any
local function stopKind(t, zoneKey)
	if t.special then return (SPECIAL_STOPS[t.st and t.st.k] and t.special.where) and "s" or nil end
	local k = t.st and t.st.k
	if not (k == "a" or k == "t") or not (t.st.q and t.st.q > 0) then return nil end
	if k == "a" and t.key ~= zoneKey and t.key ~= "class" then return nil end
	return k
end

local function whereOf(t, log)
	if t.special then return t.special.where end
	if t.where then return t.where end
	local _, _, w = ns.GuideText(t.st, log[t.st.q])
	return w
end

-- ---------------------------------------------------------------- the shortest way round

-- the order of pts (index list) that's the shortest walk from `from` through them all, and on to `to` if given; before:
-- { {i, j}, ... }, i must come before j (a hand-in that opens the next part of its chain at another stop). Also its walk
-- and the walk of the order given as keep (the guide's own, for VISIT_GAIN)
local function shortest(from, pts, to, before, keep)
	local n = #pts
	if n == 0 then return {}, 0, 0 end
	local f, e, d = {}, {}, {}
	for i = 1, n do
		f[i] = dist(from, pts[i]) or 1e6
		e[i] = to and (dist(pts[i], to) or 0) or 0
		d[i] = {}
		for j = 1, n do d[i][j] = (i == j) and 0 or (dist(pts[i], pts[j]) or 1e6) end
	end
	local function cost(p)
		local c = f[p[1]] + e[p[n]]
		for k = 2, n do c = c + d[p[k - 1]][p[k]] end
		return c
	end
	local pos = {}
	local function ok(p)
		if not before or #before == 0 then return true end
		for k = 1, n do pos[p[k]] = k end
		for _, b in ipairs(before) do if pos[b[1]] > pos[b[2]] then return false end end
		return true
	end
	local best, bc = nil, nil
	if n <= VISIT_PERM then   -- every order (Heap's algorithm)
		local a, c = {}, {}
		for i = 1, n do a[i], c[i] = i, 1 end
		local function try()
			local v = cost(a)
			if (not bc or v < bc - 1e-9) and ok(a) then
				bc, best = v, {}
				for k = 1, n do best[k] = a[k] end
			end
		end
		try()
		local i = 1
		while i <= n do
			if c[i] < i then
				local j = (i % 2 == 1) and 1 or c[i]
				a[j], a[i] = a[i], a[j]
				try()
				c[i] = c[i] + 1
				i = 1
			else
				c[i] = 1
				i = i + 1
			end
		end
	end
	if not best then
		-- many (or no order keeps every hand-in first): the nearest next each time among those free to go, then swap
		-- the ends of stretches while it gets shorter (2-opt) and keeps them
		local left, cur, p = {}, nil, {}
		for i = 1, n do left[i] = true end
		local function free(i)
			for _, b in ipairs(before or {}) do if b[2] == i and left[b[1]] then return false end end
			return true
		end
		for k = 1, n do
			local bi, bd
			for i = 1, n do
				if left[i] and free(i) then
					local v = cur and d[cur][i] or f[i]
					if not bd or v < bd then bi, bd = i, v end
				end
			end
			if not bi then for i = 1, n do if left[i] then bi = i; break end end end   -- (a loop of them: any)
			p[k], left[bi], cur = bi, nil, bi
		end
		local better = true
		while better do
			better = false
			local base = cost(p)
			for i = 1, n - 1 do
				for j = i + 1, n do
					local q = {}
					for k = 1, i - 1 do q[#q + 1] = p[k] end
					for k = j, i, -1 do q[#q + 1] = p[k] end
					for k = j + 1, n do q[#q + 1] = p[k] end
					local v = cost(q)
					if v < base - 1e-9 and ok(q) then p, base, better = q, v, true end
				end
			end
		end
		best, bc = p, cost(p)
	end
	return best, bc, keep and cost(keep) or nil
end

-- where a new stop goes in seq (node keys, still to do; pts[key] where each is): the place that adds the least walk
-- from `from` through them and on to `to`
local function insertAt(seq, pts, key, from, to)
	local p = pts[key]
	local best, bc = #seq + 1, nil
	for i = 1, #seq + 1 do
		local a = (i == 1) and from or pts[seq[i - 1]]
		local b = (i <= #seq) and pts[seq[i]] or to
		local c = (dist(a, p) or 1e6) + (b and (dist(p, b) or 0) or 0) - ((b and dist(a, b)) or 0)
		if not bc or c < bc - 1e-9 then best, bc = i, c end
	end
	table.insert(seq, best, key)
end

-- ---------------------------------------------------------------- the visit

local visit   -- the place you're at: { area, x, y, leave, name, seq, pts, seen, total, vendor, vendorDone, noRepair }
local info    -- the last pass's visit for the Next box (ns.VisitInfo)

local function placeName(area)
	local s = GetSubZoneText and GetSubZoneText()
	if type(s) == "string" and s ~= "" and not secret(s) then return s end
	return (ns.ZoneName and ns.ZoneName(area)) or "town"
end

local function vendorNeed()
	local full, free = ns.BagsNearlyFull()
	local worn, share = ns.RepairDue()
	return full, worn, free, share
end

-- the vendor stop for the place's points: a repairer when your gear needs it (none there: no stop for repairs, and
-- noRepair), else the nearest vendor. { where, repair } or nil
local function vendorFor(area, pts, me, full, worn)
	if not (full or worn) then return nil end
	local list = merchantsAt(area, pts, me)
	local rep
	for _, m in ipairs(list) do if m.repair then rep = m; break end end
	if worn and rep then return rep end
	if worn and not rep then
		if not full then return nil, true end
		return list[1], true
	end
	return list[1]
end

-- the later round's quests taken early: { [quest] = the route's leg it was to be taken in }, per character (saved)
local function earlyTable()
	if not ns.db then return nil end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideEarly = ns.db.guideEarly or {}
	ns.db.guideEarly[me] = ns.db.guideEarly[me] or {}
	return ns.db.guideEarly[me]
end
local function noteEarly(q, leg)
	local t = earlyTable()
	if t and q and leg and not t[q] then t[q] = leg end
end

-- the quests in your log taken early on a visit, { [quest] = leg }, or nil (Guide.lua keeps their objectives and
-- hand-in until the route gets there); done ones are forgotten
function ns.VisitEarly(log)
	local t = ns.db and ns.db.guideEarly and ns.db.guideEarly[ns.PlayerName and ns.PlayerName() or "?"]
	if not t then return nil end
	local out, any = {}, false
	for q, leg in pairs(t) do
		if ns.QuestDone(q) then t[q] = nil
		elseif log[q] then out[q] = leg; any = true end
	end
	return any and out or nil
end

-- ---------------------------------------------------------------- the auction house (Mount money)
-- An AH stop (2026-11-29, the owner, "work on all" of the gold-while-levelling ideas): with Mount money on, a visit to a
-- place with an auctioneer of yours adds a stop there when your bags hold enough that sells on the AH (Bags.lua's
-- BagsForAH, AH_STOP_MIN): the AH panel's Post tab has them when you open it. Done when the auction house closes.
local function ahStopMin(level) return math.max(3000, (level or 1) * 500) end   -- 30s, or 5s a level (50s at 10, 2g 50s at 50)
local function ahNeed()
	if not (ns.MountMoney and ns.MountMoney() and ns.BagsForAH) then return false end
	local _, total = ns.BagsForAH()
	return total >= ahStopMin(UnitLevel and UnitLevel("player") or 1), total
end
-- with a bank character of yours (/gf bank on it; 2026-11-29, the owner: "Do all" of "mail to your bank instead of an
-- AH stop"), the stop is a mailbox instead: the Mail panel sends them to the bank, which does the selling
local function goldStopKind()
	return (ns.BankCharacter and ns.BankCharacter()) and "mail" or "ah"
end
-- the nearest auctioneer (or mailbox) of yours within VISIT_SPAN of one of pts (on map area), or nil
local function auctioneerAt(area, pts, from, kind)
	local best, bd
	local map = ns.qdb and ns.qdb.maps and ns.qdb.maps[area]
	local s = mySide()
	kind = kind or goldStopKind()
	for _, t in ipairs(ns.ServiceList and ns.ServiceList(kind) or {}) do
		if not t.f or t.f:find(s, 1, true) then
			for a, sp in pairs(t.spawns or {}) do
				if a == area or (map and ns.qdb.maps[a] == map) then
					for i = 1, #sp - 1, 2 do
						local p = { area = a, x = sp[i], y = sp[i + 1], who = t.name, npc = kind ~= "mail" or nil, whoId = kind ~= "mail" and t.id or nil, kind = kind }
						for _, q in ipairs(pts) do
							local d = dist(p, q)
							if d and d <= VISIT_SPAN then
								local df = dist(p, from) or 1e9
								if not bd or df < bd then best, bd = p, df end
								break
							end
						end
					end
				end
			end
		end
	end
	return best
end
local function ahStep(a, head)
	local what = ns.BagsForAHText and ns.BagsForAHText() or ""
	local _, total = ns.BagsForAH()
	local worth = ns.UI and ns.UI.PlainShort(total or 0) or tostring(total)
	local bank = a.kind == "mail" and ns.BankCharacter and ns.BankCharacter()
	return { st = { k = "ah", q = 0 }, key = "ah", visit = true, special = {
		title = bank and string.format("Mail your AH goods to %s: about %s", bank, worth) or ("Post on the AH: about " .. worth),
		where = a, sub = string.format("%s · %s %.1f, %.1f", a.who or "", (ns.ZoneName and ns.ZoneName(a.area)) or "", a.x or 0, a.y or 0),
		why = head .. " · Mount money: " .. what .. (bank and (". Open the mailbox: Goldfang's Mail panel sends them to "
			.. bank .. ", who sells them") or ". Open the auction house: Goldfang's Post tab has them") } }
end

-- ---------------------------------------------------------------- profession training
-- A trainer stop (2026-11-29, "Do all" of "profession training in town visits"): a visit to a place with your
-- profession's trainer adds a stop there when a rank is due (at its cap, and the level for the next), or, for a
-- character without two professions yet, to learn the gathering one that pays most ahead (Gold.lua's GatherPick) the
-- first time you pass its trainer. Done when the trainer window closes; skipped, not again for that profession.
local function profAsked()
	if not ns.db then return {} end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.profAsked = ns.db.profAsked or {}
	ns.db.profAsked[me] = ns.db.profAsked[me] or {}
	return ns.db.profAsked[me]
end
-- what to train now: { prof, title, why } or nil
local function profWanted()
	if ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName()) then return nil end
	local mine = ns.MyProfessions and ns.MyProfessions() or {}
	for _, pr in ipairs(mine) do
		local due = ns.ProfessionRankDue and ns.ProfessionRankDue(pr)
		-- (a trainer's rank only: Cooking's, First Aid's and Fishing's Expert is a book, their Artisan a quest)
		if due and due.ready and (due.how or "trainer") == "trainer" and not profAsked()["rank:" .. pr.name .. ":" .. pr.max] then
			return { prof = pr.name, kind = ns.RankTrainerKind and ns.RankTrainerKind(pr.name, due.name) or pr.name,
				key = "rank:" .. pr.name .. ":" .. pr.max, title = string.format("Train %s %s", due.name, pr.name),
				why = string.format("%s %d/%d: the next rank lets it climb again", pr.name, pr.rank, pr.max) }
		end
	end
	local level = UnitLevel and UnitLevel("player") or 1
	if #mine < 2 and level >= 5 and ns.GatherPick then
		local have = {}
		for _, pr in ipairs(mine) do have[pr.name] = true end
		for _, g in ipairs(ns.GatherPick(level) or {}) do
			if not have[g.name] then
				if profAsked()["learn:" .. g.name] then return nil end
				return { prof = g.name, key = "learn:" .. g.name, title = "Learn " .. g.name,
					why = string.format("for gold while you level: ~%s an hour of %s in the levels ahead",
						ns.MoneyAbout(g.gph), g.what or g.name:lower()) }
			end
		end
	end
	return nil
end
local function profStep(a, head)
	local w = a.want
	return { st = { k = "proftrain", q = 0 }, key = "proftrain", visit = true, special = {
		title = w.title .. " at " .. (a.who or "the trainer"), where = a,
		sub = string.format("%s · %s %.1f, %.1f", a.who or "", (ns.ZoneName and ns.ZoneName(a.area)) or "", a.x or 0, a.y or 0),
		why = head .. " · " .. w.why } }
end

local function vendorStep(v, head)
	local full, worn, free, share = vendorNeed()
	local wornAny = (share or 1) < 1
	local fix = v.repair and (worn or wornAny)
	local sell = full or not fix
	local title = (sell and fix and "Sell and repair at ") or (fix and "Repair at ") or "Sell at "
	local bits = {}
	if full and free then bits[#bits + 1] = string.format("bags: %d slot%s free", free, free == 1 and "" or "s") end
	if (fix or worn) and share then bits[#bits + 1] = string.format("gear at %d%%", math.floor(share * 100 + 0.5)) end
	-- (sell here what a vendor pays more for; keep what the AH pays more for: Bags.lua, the Vendor panel lists both)
	local keep = sell and ns.BagsForAHText and ns.BagsForAHText()
	return { st = { k = "vendor", q = 0 }, key = "vendor", visit = true, special = {
		title = title .. (v.who or "the vendor"), where = v, repair = fix or nil,
		sub = string.format("%s · %s %.1f, %.1f", v.who or "", (ns.ZoneName and ns.ZoneName(v.area)) or "", v.x or 0, v.y or 0),
		why = head .. (#bits > 0 and (" · " .. table.concat(bits, ", ")) or "")
			.. (keep and (" · keep for the AH: " .. keep) or "") } }
end

-- the visit's stops ahead of the rest of order (in place); order.visit, and the Next box's ns.VisitInfo, say what it is.
-- zoneKey: the guide's chosen zone (its accepts are the ones taken here)
-- inOrder: a route followed in its own order (ns.GuideInOrder, 2026-12-29). Its stops are the steps it has next here, as it
-- has them; the visit only adds the vendor's, the auction house's and the trainer's where they're least out of the way
local function visitOrder(order, log, here, px, py, zoneKey, inOrder)
	info = nil
	if not (here and px and ns.YardsBetween and ns.ArrowBearing) then visit = nil; return nil end
	for i = 1, math.min(#order, 3) do   -- (a dungeon run, an event's or a reputation's quests: their own order)
		local k = order[i].key
		-- (a run's leftover hand-in isn't the run: 2026-12-05, the review, it called off the visit to its own town)
		-- (class quests first: your choice to go to them, 2026-12-16, the guide review)
		if (k == "dungeon" and not order[i].leftover) or k == "event" or k == "rep"
				or (k == "class" and ns.ClassFirsting and ns.ClassFirsting() and ns.ClassKeyNow and ns.ClassKeyNow(order[i].st.q)) then
			visit = nil; return nil   -- (a key one: class quests first puts only those ahead of the route, Guide.lua)
		end
	end
	local me = { area = here, x = px, y = py }
	if visit then   -- left the place: the next one is worked out afresh
		local d = visit.area == here and dist(me, visit)
		if not d or d > visit.leave then visit = nil end
	end
	-- the steps that could be stops here (up to VISIT_SCAN of them; your class trainer wherever it is in order)
	local cands = {}
	local function add(t, i)
		local kind = stopKind(t, zoneKey)
		local w = kind and whereOf(t, log)
		if w and w.area == here then cands[#cands + 1] = { t = t, i = i, kind = kind, w = w, node = nodeOf(t) } end
	end
	for i = 1, math.min(#order, VISIT_SCAN) do add(order[i], i) end
	for i = VISIT_SCAN + 1, #order do if order[i].key == "train" then add(order[i], i) end end
	if inOrder then   -- (up to its first step that isn't one here)
		local at, lead = {}, {}
		for _, c in ipairs(cands) do at[c.t] = c end
		for _, t in ipairs(order) do
			local c = at[t]
			if c and (not lead[1] or (dist(c.w, lead[1].w) or 1e9) <= VISIT_SPAN) then lead[#lead + 1] = c
			elseif not (t.st and t.st.k == "use") then break end
		end
		cands = lead
	end
	-- the accepts are the ones the guide takes here now: before its next step out (objectives); not the ones it leaves
	-- for a later round through the place (2026-11-27, the play-through: taking those too sent an Orc in the Valley of
	-- Trials round the camp a second time at level 2)
	local outAt = #order + 1
	for i, t in ipairs(order) do
		if not t.special and t.st and t.st.k ~= "a" and t.st.k ~= "t" then outAt = i; break end
	end
	-- (the later ones: taken only at one of the visit's stops, below)
	local later = {}
	do
		local kept, seen = {}, {}
		for _, c in ipairs(cands) do
			if c.kind ~= "a" or c.i < outAt then kept[#kept + 1] = c else later[#later + 1] = c end
			seen[c.t] = true
		end
		for i = VISIT_SCAN + 1, inOrder and 0 or #order do   -- (the rest of the route here: only at an NPC that's a stop, so no where)
			local t = order[i]
			if not seen[t] and stopKind(t, zoneKey) == "a" then later[#later + 1] = { t = t, i = i, kind = "a", node = nodeOf(t) } end
		end
		cands = kept
	end
	local full, worn = vendorNeed()
	local wantAH = ahNeed()
	local wantProf = profWanted()
	-- which of them are at the place: arriving, the place round a stop beside you among the guide's first steps (stops
	-- within VISIT_R of one another, within VISIT_SPAN of it); on a visit, within VISIT_R of its stops
	local inPlace, anchor
	if not visit then
		local lookEnd, looked = 0, 0
		for i, t in ipairs(order) do
			if not (t.special and not SPECIAL_STOPS[t.st and t.st.k]) then looked = looked + 1 end
			lookEnd = i
			if looked >= VISIT_LOOK then break end
		end
		for _, c in ipairs(cands) do
			if c.i <= lookEnd and c.kind ~= "s" then
				local y = ns.ArrowBearing(c.w)
				if y and y <= VISIT_ARRIVE then anchor = c; break end
			end
		end
		if not anchor then return nil end
		local inside, pts = { [anchor] = true }, { anchor.w }
		local grew = true
		while grew do
			grew = false
			for _, c in ipairs(cands) do
				if not inside[c] and (dist(c.w, anchor.w) or 1e9) <= VISIT_SPAN then
					for _, p in ipairs(pts) do
						if (dist(c.w, p) or 1e9) <= VISIT_R then inside[c] = true; pts[#pts + 1] = c.w; grew = true; break end
					end
				end
			end
		end
		inPlace = function(c) return inside[c] end
	else
		inPlace = function(c)
			if (dist(c.w, visit) or 1e9) > VISIT_SPAN then return false end
			if visit.pts[c.node] then return true end
			for _, p in pairs(visit.pts) do if (dist(c.w, p) or 1e9) <= VISIT_R then return true end end
			return false
		end
	end
	-- what's there now, by stop (accepts only as many as your log has room for)
	local nlog = 0
	for _ in pairs(log) do nlog = nlog + 1 end
	local room = (ns.QuestLogMax and ns.QuestLogMax() or 20) - nlog
	local present, members, firsts = {}, {}, {}
	for _, c in ipairs(cands) do
		if inPlace(c) then
			local ok = true
			if c.kind == "a" then
				if room > 0 then room = room - 1 else ok = false end
			end
			if ok then
				if not members[c.node] then members[c.node] = {}; firsts[#firsts + 1] = c.node end
				present[c.node] = c.w
				table.insert(members[c.node], c)
			end
		end
	end
	-- a later round's accepts at the place: at one of its stops (or, LATER_NEARBY, an NPC within VISIT_R of one), while
	-- the log keeps LATER_FREE free after the visit's own accepts
	local nowStops = #firsts
	if ns.VisitTune.later and not inOrder then
		local pts = {}
		for _, w in pairs(present) do pts[#pts + 1] = w end
		local legs = ns.VisitTune.loop and {} or nil   -- (the legs you're on: the visit's own steps', and the route's next)
		if legs then
			for _, c in ipairs(cands) do if c.t.st and c.t.st.leg then legs[c.t.st.leg] = true end end
			for i = 1, math.min(#order, 3) do local st = order[i].st; if st and st.leg and not order[i].special then legs[st.leg] = true end end
		end
		for _, c in ipairs(later) do
			if room - 1 < LATER_FREE then break end
			local ok = members[c.node] ~= nil and (not legs or legs[c.t.st.leg] == true)
			if not ok and LATER_NEARBY then
				c.w = c.w or whereOf(c.t, log)
				if c.w and c.w.area == here and (not visit or (dist(c.w, visit) or 1e9) <= VISIT_SPAN) then
					for _, q in ipairs(pts) do
						if (dist(c.w, q) or 1e9) <= VISIT_R then ok = true; break end
					end
				end
			end
			if ok then
				room = room - 1
				c.w = c.w or present[c.node]
				c.later = true
				c.t.st.forLater = true   -- ("(for later)" on the stop: Guide.lua's words)
				if not members[c.node] then members[c.node] = {}; firsts[#firsts + 1] = c.node; present[c.node] = c.w end
				table.insert(members[c.node], c)
			end
		end
	end
	if not visit then
		-- arriving: the stops in the shortest walk from you through them all and on to where the guide goes after
		local nodes = {}
		for _, key in ipairs(firsts) do nodes[key] = present[key] end
		local pts = {}
		for _, key in ipairs(firsts) do pts[#pts + 1] = nodes[key] end
		local v, noRepair = vendorFor(here, pts, me, full, worn)
		local keys = {}
		for _, key in ipairs(firsts) do keys[#keys + 1] = key end
		if v then nodes.vendor = v; keys[#keys + 1] = "vendor"; present.vendor = v end
		local ah = wantAH and auctioneerAt(here, pts, me) or nil
		if ah then nodes.ah = ah; keys[#keys + 1] = "ah"; present.ah = ah end
		local pt = wantProf and auctioneerAt(here, pts, me, wantProf.kind or wantProf.prof) or nil
		if pt then pt.want = wantProf; nodes.proftrain = pt; keys[#keys + 1] = "proftrain"; present.proftrain = pt end
		if nowStops + (v and 1 or 0) + (ah and 1 or 0) + (pt and 1 or 0) < 2 then return nil end   -- (one stop on its own: the guide as it was)
		local sx, sy = 0, 0
		for _, key in ipairs(keys) do sx, sy = sx + nodes[key].x, sy + nodes[key].y end
		local mid = { area = here, x = sx / #keys, y = sy / #keys }
		local far = 0
		for _, key in ipairs(keys) do far = math.max(far, dist(mid, nodes[key]) or 0) end
		local to
		local mine = {}
		for _, key in ipairs(firsts) do for _, c in ipairs(members[key]) do mine[c.t] = true end end
		for _, t in ipairs(order) do
			if not mine[t] and not t.special then to = whereOf(t, log); break end
		end
		local pl, at = {}, {}
		for k, key in ipairs(keys) do pl[k] = nodes[key]; at[key] = k end
		-- (a hand-in whose quest's next part is given at another stop here goes first: no walk back to it)
		local before = {}
		for _, key in ipairs(firsts) do
			for _, c in ipairs(members[key]) do
				local Q = c.kind == "t" and ns.Quest(c.t.st.q)
				local nx = Q and Q.nxt and Q.nxt ~= Q.id and ns.Quest(Q.nxt)
				local g = nx and nx.start
				local nk = g and ((g[1] and g[1][1] and ("n" .. g[1][1])) or (g[2] and g[2][1] and ("o" .. g[2][1])))
				if nk and at[nk] and nk ~= key then before[#before + 1] = { at[key], at[nk] } end
			end
		end
		-- the shortest way round, unless it's hardly shorter than the guide's own order (VISIT_GAIN: then that, fixed)
		local keep = {}
		for k = 1, #keys do keep[k] = k end
		local best, bc, kc = shortest(me, pl, to, before, keep)
		local okKeep = true
		for _, b in ipairs(before) do if b[1] > b[2] then okKeep = false end end
		if inOrder or (okKeep and kc and bc >= kc * VISIT_GAIN) then best = keep end
		local seq, seen = {}, {}
		for k, i in ipairs(best) do seq[k] = keys[i] end
		if inOrder then
			for k = #seq, #firsts + 1, -1 do seq[k] = nil end
			for k = #firsts + 1, #keys do insertAt(seq, nodes, keys[k], me, to) end
		end
		for _, key in ipairs(keys) do seen[key] = true end
		visit = { area = here, x = mid.x, y = mid.y, leave = math.max(VISIT_LEAVE, far + VISIT_R), name = placeName(here),
			seq = seq, pts = nodes, seen = seen, total = #keys, vendor = v, noRepair = noRepair or nil, to = to, ah = ah,
			proftrain = pt }
	else
		for key, w in pairs(present) do if not visit.pts[key] then visit.pts[key] = w end end
		-- the vendor: while your bags or gear still need it (and you haven't been to it this visit)
		if not visit.vendorDone and (full or worn) then
			if not visit.vendor then
				local pts = {}
				for _, p in pairs(visit.pts) do pts[#pts + 1] = p end
				local v, noRepair = vendorFor(here, pts, me, full, worn)
				visit.noRepair = noRepair or visit.noRepair
				if v then visit.vendor = v; visit.pts.vendor = v end
			end
			if visit.vendor then present.vendor = visit.vendor end
		end
		-- the auction house: while your bags hold enough for it (and you haven't been this visit)
		if not visit.ahDone and wantAH then
			if not visit.ah then
				local pts = {}
				for _, p in pairs(visit.pts) do pts[#pts + 1] = p end
				local a = auctioneerAt(here, pts, me)
				if a then visit.ah = a; visit.pts.ah = a end
			end
			if visit.ah then present.ah = visit.ah end
		end
		-- the trainer: while there's something to train (and you haven't been this visit)
		if not visit.profDone and wantProf then
			if not visit.proftrain then
				local pts = {}
				for _, p in pairs(visit.pts) do pts[#pts + 1] = p end
				local a = auctioneerAt(here, pts, me, wantProf.kind or wantProf.prof)
				if a then a.want = wantProf; visit.proftrain = a; visit.pts.proftrain = a end
			end
			if visit.proftrain then present.proftrain = visit.proftrain end
		end
	end
	-- the order fixed on arrival, less what's done; anything new where it adds the least walk
	local seq = {}
	for _, key in ipairs(visit.seq) do if present[key] then seq[#seq + 1] = key end end
	local new = {}
	for key in pairs(present) do if not visit.seen[key] then new[#new + 1] = key end end
	table.sort(new)
	for _, key in ipairs(new) do
		visit.seen[key] = true
		visit.total = visit.total + 1
		local after   -- (its place in the route's order: after the last stop here that comes before it)
		if inOrder and members[key] then
			local before = {}
			after = 0
			for _, k in ipairs(firsts) do if k == key then break end before[k] = true end
			for i, k in ipairs(seq) do if before[k] then after = i end end
		end
		if after then table.insert(seq, after + 1, key) else insertAt(seq, visit.pts, key, me, visit.to) end
	end
	visit.seq = seq
	local done = visit.total - #seq
	if #seq == 0 then   -- all done: out you go
		info = { name = visit.name, total = visit.total, done = done, finished = true, noRepair = visit.noRepair }
		return nil
	end
	-- the order: an item to use first (no walk), then the stops, then the rest as it was
	local front, moved = {}, {}
	local at = 1
	while order[at] and order[at].st and order[at].st.k == "use" do front[#front + 1] = order[at]; moved[order[at]] = true; at = at + 1 end
	local stops = {}
	for k, key in ipairs(seq) do
		local head = string.format("In %s: stop %d of %d", visit.name, done + k, visit.total)
		local stop = { key = key, who = visit.pts[key] and visit.pts[key].who, a = 0, t = 0 }
		if key == "vendor" then
			local vt = vendorStep(visit.vendor, head)
			front[#front + 1] = vt
			stop.what = vt.special.title
		elseif key == "proftrain" then
			local at = profStep(visit.proftrain, head)
			front[#front + 1] = at
			stop.what = at.special.title
		elseif key == "ah" then
			local at = ahStep(visit.ah, head)
			front[#front + 1] = at
			stop.what = at.special.title
		else
			local list = members[key]
			table.sort(list, function(a, b)   -- (hand-ins first, as the game has them; then the guide's order)
				if (a.kind == "t") ~= (b.kind == "t") then return a.kind == "t" end
				return a.i < b.i
			end)
			for _, c in ipairs(list) do
				if not moved[c.t] then
					moved[c.t] = true
					c.t.visit, c.t.visitHead = k, head
					if c.later then noteEarly(c.t.st.q, c.t.st.leg) end
					front[#front + 1] = c.t
					if c.kind == "a" then stop.a = stop.a + 1 elseif c.kind == "t" then stop.t = stop.t + 1 end
				end
			end
			if list[1].kind == "s" then
				stop.what = list[1].t.special.title
				-- (from its own words: the inn step's kept between passes, and "stop 1 of 7" went in front each time. 2026-12-23)
				local sp = list[1].t.special
				sp.why0 = sp.why0 or sp.why or ""
				sp.why = head .. " · " .. sp.why0
			end
		end
		stops[#stops + 1] = stop
	end
	local rest = {}
	for _, t in ipairs(order) do if not moved[t] then rest[#rest + 1] = t end end
	for i = 1, #front do order[i] = front[i] end
	for i = 1, #rest do order[#front + i] = rest[i] end
	for i = #front + #rest + 1, #order do order[i] = nil end
	info = { name = visit.name, at = done + 1, total = visit.total, done = done,
		head = string.format("In %s: %d of %d", visit.name, done + 1, visit.total), stops = stops, noRepair = visit.noRepair }
	order.visit = info
	return info
end

-- (arriving: the visit made, the order again as a visit, as the passes after will have it; 2026-12-02, the play-through,
-- arriving in Ironforge the first pass and the next ordered its stops differently)
function ns.VisitOrder(order, log, here, px, py, zoneKey, inOrder)
	local had = visit
	local orig, was = {}, {}
	for i = 1, #order do
		local t = order[i]
		orig[i] = t
		-- (what the first run writes on the steps, put back before the second: 2026-12-05, the review, "In X: stop 1 of N"
		-- twice over in the reason, and "(for later)" on steps the second run didn't take early)
		was[i] = { why = t.special and t.special.why, later = t.st and t.st.forLater }
	end
	local early = earlyTable()
	local earlyWas = {}
	for q, leg in pairs(early or {}) do earlyWas[q] = leg end
	local r = visitOrder(order, log, here, px, py, zoneKey, inOrder)
	if had or not visit then return r end
	for i = 1, #orig do
		local t = orig[i]
		t.visit, t.visitHead = nil, nil
		if t.special then t.special.why = was[i].why end
		if t.st then t.st.forLater = was[i].later end
		order[i] = t
	end
	if early then for q in pairs(early) do if earlyWas[q] == nil then early[q] = nil end end end
	for i = #orig + 1, #order do order[i] = nil end
	order.visit = nil
	return visitOrder(order, log, here, px, py, zoneKey, inOrder)
end

-- the visit you're on, as the last guide pass had it: { name, at, total, head, stops = { {key, who, a, t, what} },
-- finished, noRepair } or nil
function ns.VisitInfo() return info end

-- "Sell at" skipped (/gf skip, the Skip button): not again this visit
function ns.VisitSkipVendor()
	if visit then visit.vendorDone = true end
end
function ns.VisitSkipAH()   -- (the AH stop: likewise)
	if visit then visit.ahDone = true end
end
function ns.VisitSkipProf()   -- (the trainer stop: not again for this rank or profession)
	if visit then
		visit.profDone = true
		local w = visit.proftrain and visit.proftrain.want
		if w then profAsked()[w.key] = true end
	end
end

function ns.VisitReset() visit, info = nil, nil end   -- (tests)

-- a stop's words for the Next box's list: "Hand in and accept at Gorn", "Accept 2 quests at Gorn", as the guide's own
-- stops say it (GuideTalkText; 2026-12-07, the owner: the action first, then who)
function ns.VisitStopText(s)
	if s.what then return s.what end
	local who = s.who or "?"
	local function n(k, c) return c == 1 and (k .. " quest") or string.format("%s %d quests", k, c) end
	if s.t > 0 and s.a > 0 then return "Hand in and accept at " .. who end
	if s.t > 0 then return n("Hand in", s.t) .. " at " .. who end
	if s.a > 0 then return n("Accept", s.a) .. " at " .. who end
	return who
end

-- the merchant window closed during a visit: its vendor stop is done (you sold what you meant to)
-- (and your gear wearing down past REPAIR_AT, or mended: the guide again, for the vendor stop)
local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "MERCHANT_CLOSED", "UPDATE_INVENTORY_DURABILITY", "AUCTION_HOUSE_CLOSED", "MAIL_CLOSED", "TRAINER_CLOSED",
		"PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "TRAINER_SHOW" }) do
	pcall(f.RegisterEvent, f, e)
end
-- the trainer whose window is open: its NPC id and whether it teaches a profession (2026-12-05, the review: closing the
-- class trainer's window marked the profession's training stop done, and its profession never suggested again)
local trainerOpen
local function npcId()
	local ok, guid = pcall(UnitGUID, "npc")
	if not ok or type(guid) ~= "string" or (issecretvalue and issecretvalue(guid)) then return nil end
	return tonumber(guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))   -- (Creature-0-server-instance-zone-ID-spawn)
end
local wasWorn
f:SetScript("OnEvent", function(_, event, kind)
	if event == "UPDATE_INVENTORY_DURABILITY" then
		local worn = ns.RepairDue and ns.RepairDue() or false
		-- (the first after login only notes it: the first pass sees your gear anyway. It was a whole pass at once,
		-- 155-225 ms in Details > Speed, 2026-12-08)
		if wasWorn == nil then wasWorn = worn; return end
		if worn ~= wasWorn then
			wasWorn = worn
			if ns.db and ns.GuideRedo then ns.GuideRedo() end   -- (a frame at a time, the steps on show meanwhile: Guide.lua)
		end
		return
	end
	local T = Enum and Enum.PlayerInteractionType
	if event == "TRAINER_SHOW" or (event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" and T and kind == T.Trainer) then
		local trade
		if IsTradeskillTrainer then
			local ok, v = pcall(IsTradeskillTrainer)
			trade = ok and v and true or false
		end
		trainerOpen = { id = UnitGUID and npcId() or nil, trade = trade }
		return
	end
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" then return end
	local auction = event == "AUCTION_HOUSE_CLOSED" or (event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" and T and kind == T.Auctioneer)
	local mail = event == "MAIL_CLOSED" or (event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" and T and kind == T.MailInfo)
	local trainer = event == "TRAINER_CLOSED" or (event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" and T and kind == T.Trainer)
	if trainer then   -- (a trainer's window closed during a visit: the trainer stop is done, and not asked again)
		local was = trainerOpen
		trainerOpen = nil
		local pt = visit and visit.proftrain
		-- (the stop's own trainer, by id; else one that teaches professions; neither known: not this one)
		local this = pt and was and ((pt.whoId and was.id) and pt.whoId == was.id
			or (not (pt.whoId and was.id)) and was.trade == true)
		if this and not visit.profDone then
			visit.profDone = true
			local w = visit.proftrain.want
			if w then profAsked()[w.key] = true end
			if ns.GuideRedo then ns.GuideRedo() end
		end
		return
	end
	if auction or mail then   -- (the auction house or mailbox closed during a visit: its stop, if that's the one, is done)
		if visit and visit.ah and not visit.ahDone and (visit.ah.kind == "mail") == (mail and true or false) then
			visit.ahDone = true
			if ns.GuideRedo then ns.GuideRedo() end
		end
		return
	end
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		if not T or kind ~= T.Merchant then return end
	end
	if visit and visit.vendor and not visit.vendorDone then
		visit.vendorDone = true
		if ns.GuideRedo then ns.GuideRedo() end
	end
end)

-- ---------------------------------------------------------------- the hold on the road

local held   -- { k, q, thr, at }: the step a "near you" rule put first, and where you were (ns.PlayerWorld)

local function jumped(at)
	if not (at and ns.PlayerWorld) then return false end
	local c, n, w = ns.PlayerWorld()
	if not c then return false end
	return c ~= at[1] or (n - at[2]) ^ 2 + (w - at[3]) ^ 2 > HOLD_JUMP ^ 2
end
local function here()
	if not ns.PlayerWorld then return nil end
	local c, n, w = ns.PlayerWorld()
	return c and { c, n, w } or nil
end

-- before the guide's list is made: the held step back first (after an item to use) while it's still to do and you're
-- within HOLD times its rule's yards; else let go
function ns.GuideHoldApply(order, log)
	if not held then return end
	if order.visit or jumped(held.at) then held = nil; return end
	held.at = here() or held.at
	for i, t in ipairs(order) do
		if not t.special and t.st and t.st.k == held.k and t.st.q == held.q then
			local w = whereOf(t, log)
			local y = w and ns.ArrowBearing and ns.ArrowBearing(w)
			if not y or y > math.min(HOLD * held.thr, held.thr + HOLD_MORE) then held = nil; return end
			local at = 1
			while order[at] and order[at].st and order[at].st.k == "use" do at = at + 1 end
			if i > at then table.insert(order, at, table.remove(order, i)) end
			t.held = true
			t.heldWhy = held.why
			return
		end
	end
	held = nil   -- done, or not for you now
end

-- after it: the first step, and the yards of the rule that put it first (pull), held from now on; nil lets go
-- (true: a hold that wasn't there, so the pass that made it works its list out again with it, as the passes after
-- it will: 2026-12-02, the play-through, two passes in a row differed where a hold began)
function ns.GuideHoldNote(first)
	if not first or first.special or first.visit then held = nil; return false end
	if first.held then return false end
	if first.pull then
		local new = not (held and held.k == first.st.k and held.q == first.st.q)
		held = { k = first.st.k, q = first.st.q, thr = first.pull, at = here(), why = first.why }   -- (its reason too)
		return new
	end
	held = nil
	return false
end

function ns.GuideHoldReset() held = nil end   -- (tests)
ns.guideForgets = ns.guideForgets or {}
table.insert(ns.guideForgets, function() visit, info, held = nil, nil, nil end)   -- (a choice you made: Guide.lua's GuideDecided)
