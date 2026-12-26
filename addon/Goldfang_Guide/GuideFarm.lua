-- Goldfang Guide: mount money's farm stops and the gold the route's quests still pay, and grinding when the route
-- has nothing for your level. Split from Guide.lua 2026-12-05 (GuideRoute.lua says how).
local _, ns = ...
local GS = ns.GuideShared
-- (GuideRoute.lua's)
local RED_GAP, parse, myArea = GS.RED_GAP, GS.parse, GS.myArea

-- mount money (2026-11-24, the owner: the gold path is "to help players get their level 40 and 60 mount money"; "Farm
-- stops when behind"; "1000g (Classic)" at 60): your goal's gold for the mount at 40 (Goldfang's goal, 100g by
-- default) and settings.goal60 (1,000g) at 60. Since 2026-11-25 the Mount money toggle on either route (ns.MountMoney)
-- (ns.SetGoal60 and ns.MountTargets: Common.lua)

-- the gold the route's quests still to come pay (their money, rewards and their kills' loot: Quests.lua's gv) before you
-- reach a level (61: all of it); yours only (your race's starting zone, your class, spare quests that are on)
-- (each hand-in's quest, its level and its gold, once per route read: the Next box's mount line asked after every guide
-- pass, and each time this went through all the route's steps unpacking each quest, 528 of the 1,190 samples of a pass's
-- end in the dry run with the owner's data; 2026-12-04, the owner's profiler, Goldfang Guide spikes to 232 ms)
-- (2026-12-21, the owner: "find ways to optimize it again": one list, each hand-in packed in a number, (gold x 64 +
-- level) x Q_SPAN + quest, and only those that pay; was three lists of every hand-in, ~96 KB at login)
local Q_SPAN, LVL_SPAN, GOLD_MAX = 4194304, 64, 16777215   -- (quest ids under 2^22; gold under 2^24 copper, ~1,677g)
local goldFor, goldRows, goldSum
local function goldToCome(before)
	local S = parse()
	if goldFor ~= S then
		goldFor, goldRows = S, {}
		local seen = {}
		for i = 1, S.n do
			local kl = S.kq[i] % 8192
			local leg = math.floor(kl / 4)
			local q = math.floor(S.kq[i] / 8192)
			if kl % 4 == 2 and not seen[q]
				and not (GS.legRace[leg] and ns.RaceIn and not ns.RaceIn(GS.legRace[leg]))
				and not (GS.legClass[leg] and ns.ClassIn and not ns.ClassIn(GS.legClass[leg])) then
				seen[q] = true
				local Q = ns.Quest(q)
				local lvl, gv = ns.QuestLevelOf(q), Q and (Q.gv or Q.money) or 0
				if lvl and gv > 0 and q < Q_SPAN then
					goldRows[#goldRows + 1] = (math.min(math.floor(gv), GOLD_MAX) * LVL_SPAN + math.min(lvl, LVL_SPAN - 1)) * Q_SPAN + q
				end
			end
		end
		goldRows = ns.FitArray(goldRows)
	end
	-- (the sum kept while the quests you've done (GS.doneGen: a quest handed in, taken or dropped, Guide.lua), the spare
	-- quests on and the level are as they were: the Next box's mount line asks each redraw, and each time went through
	-- the route's ~1,000 hand-ins. 2026-12-06, the owner's profiler at 23, "getting stutters". Not kept until a frame's
	-- been drawn: ns.KeptKey)
	-- (the spare quests on by which they are, not by their table: a whole pass makes a new one, and the sum was worked
	-- out again in the Next box's redraw after every pass, ~1 ms; 2026-12-07, Details > Speed's "Next box")
	local spare = {}
	for q in pairs(GS.spareOn or {}) do spare[#spare + 1] = q end
	table.sort(spare)
	spare = table.concat(spare, ",")
	local key = ns.KeptKey and ns.KeptKey() and (tostring(GS.doneGen) .. ":" .. before) or nil
	if key and goldSum and goldSum.key == key and goldSum.spare == spare and goldSum.S == S then return goldSum.v end
	local sum = 0
	for k = 1, #goldRows do
		local v = goldRows[k]
		local q = v % Q_SPAN
		local rest = (v - q) / Q_SPAN
		local lvl = rest % LVL_SPAN
		if lvl < before and not (S.spare[q] and not GS.spareOn[q]) and not ns.QuestDone(q) then
			sum = sum + (rest - lvl) / LVL_SPAN
		end
	end
	goldSum = key and { key = key, spare = spare, S = S, v = sum } or nil
	return sum
end
ns.GuideGoldToCome = goldToCome   -- (Gold.lua: mount progress)

-- (ns.FarmFor, what to farm at a level: Gold.lua)

-- a farm stop when you're behind for your level 60 mount, at 60: the gold you have short of it. The special step, or nil.
-- money: Mount money on. (None for the level 40 mount since 2026-12-14, the owner: "go with option 1". With the stops
-- played, an hour of farming at 35-39 bought riding a level sooner at best, ~15 min of walking saved: 61 h on the eight
-- races' time to 60 as they were, 6 h with a stop only when the stops left closed the gap, 2.3 h with one at 39 alone.
-- Posting your loot is what gets you riding at 40: the Horde at 40, the Alliance at 42, 22.5 h quicker to 60)
-- (2026-11-25: was the Gold and Balanced paths)
-- (2026-11-29, the owner: "yes switch them, cap at an hour": how short you are is the companion's measured figure when it
-- has your goal (ns.MountProgress, the one the Gold page, Today and the Next box show), and a stop is about an hour of
-- farming: its clock starts when you're at the spot (FARM_NEAR), and it's done after FARM_SECS there or an hour's worth
-- of gold made, whichever comes first. One a level before 40; at 60, one a day)
local FARM_SECS, FARM_NEAR = 3600, 400
local money = ns.UI.PlainShort
local function farmDone()
	if not ns.db then return {} end
	ns.db.farmDone = ns.db.farmDone or {}
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.farmDone[me] = ns.db.farmDone[me] or {}
	return ns.db.farmDone[me]
end
function ns.FarmDue(level, money_on)
	if not money_on then return nil end
	local key = level >= 60 and ("farm60:" .. date("%Y-%m-%d")) or ("farm" .. level)
	if ns.travelSkip and ns.travelSkip["farm" .. level] then return nil end   -- (skipped: not again this level)
	if farmDone()[key] then return nil end
	local have = GetMoney and GetMoney() or 0
	for _, m in ipairs(ns.MountTargets()) do
		-- (from 60 only: 2026-12-14, the play-through with the stops played, ~4-5 h of each race's at 55-59, pure cost to
		-- the time to 60 for a mount bought after it)
		if m.level == 60 and level >= 60 then
			local mp = ns.MountProgress and ns.MountProgress()
			local short, bagsToo
			-- (its figure measured or not: "~32g short" here beside "~26g short" on the Gold tab. 2026-12-24)
			if mp and mp.plan and mp.level == m.level then short = mp.short
			else
				-- (what your bags would fetch on the auction house is yours too: posting it, not farming, closes most of
				-- the gap. 2026-12-14, the play-through: posted loot alone has the Horde riding at 40, the Alliance at 42)
				local _, bags = 0, 0
				if ns.BagsForAH then _, bags = ns.BagsForAH() end
				short, bagsToo = m.gold - have - (bags or 0) - goldToCome(61), (bags or 0) > 0
			end
			if short <= 0 then return nil end
			local f = (ns.MountFarm or ns.FarmFor)(level, true)
			if not (f and f.gph and f.gph > 0) then return nil end
			-- the hour's clock: from when you're at the spot (anywhere, if it has none), this session
			local s = ns.session
			local run = s and s.farmRun
			if s and not (run and run.key == key) then
				run = nil
				local area, x, y = myArea()
				local d = (f.x and area and x) and ns.YardsBetween
					and ns.YardsBetween({ area = area, x = x, y = y }, { area = f.area, x = f.x, y = f.y })
				if not f.x or (d and d <= FARM_NEAR) then
					run = { key = key, t = time(), earned = (ns.SessionEarned and ns.SessionEarned()) or 0 }
					s.farmRun = run
				end
			end
			local goal = math.min(short, f.gph)   -- an hour's worth (or what's short, if less)
			local made, secs = 0, 0
			if run then
				made = math.max(0, ((ns.SessionEarned and ns.SessionEarned()) or 0) - run.earned)
				secs = time() - run.t
				if secs >= FARM_SECS or made >= goal then
					farmDone()[key] = true
					if s then s.farmRun = nil end
					if ns.Print then
						ns.Print(string.format("farm stop done: +%s in %d min%s.", money(made), math.floor(secs / 60 + 0.5),
							short - made > 0 and string.format(" · still about %s short of your level %d mount", money(short - made), m.level)
								or ""))
					end
					return nil
				end
			end
			local hrs = short / f.gph
			local zone = ns.ZoneName and ns.ZoneName(f.area) or ""
			local verb = f.kind == "M" and "Mine " or f.kind == "H" and "Gather " or "Farm "
			local what = f.kind == "mob" and (f.name .. (f.skin and ", skinning them," or "")) or (f.name .. " in " .. zone)
			local left = math.max(1, math.floor((FARM_SECS - secs) / 60 + 0.5))
			return { title = verb .. what .. " for your mount" .. (goal < f.gph and "" or " (about an hour)"),
				sub = string.format("%s %.1f, %.1f", zone, f.x or 0, f.y or 0)
					.. (run and (made > 0 and string.format(" · %d min left · +%s of ~%s", left, money(made), money(goal))
						or string.format(" · %d min left · about %s to make", left, money(goal))) or ""),
				where = f.x and { area = f.area, x = f.x, y = f.y, who = f.kind == "mob" and f.name or nil,
					npc = f.kind == "mob" or nil } or nil,
				-- (2026-12-07, the text audit: ~40 words cut to the two that matter, the rest on another line)
				why = string.format("~%s short for your level %d mount%s · an hour here makes ~%s · %s here in all, a stop "
					.. "is about an hour, the next %s", money(short), m.level,
					bagsToo and " once your bags are sold" or "", money(f.gph),
					hrs >= 1 and string.format("~%.1f h", hrs) or string.format("~%d min", math.floor(hrs * 60 + 0.5)),
					level >= 60 and "tomorrow" or "at your next level"),
				skipKey = "farm" .. level }
		end
	end
	return nil
end
ns.FarmDoneReset = function() if ns.db then ns.db.farmDone = nil end; if ns.session then ns.session.farmRun = nil end end   -- (tests)

-- grinding when the route has nothing for your level: the level the next accept step opens at, and where to grind (the
-- companion's best mob farm for gold an hour if it has one, else the nearest mobs of your level on this map)
-- (held: the level the first quest held for a camp over you is offered again, GuideSteps: no grinding past it)
function ns.GrindDue(level, here, held)
	local S = parse()
	local next
	for i = 1, S.n do
		if S.kq[i] % 4 == 0 then   -- an accept
			local q = math.floor(S.kq[i] / 8192)
			local lvl = ns.QuestLevelOf(q)
			if lvl and lvl > level + RED_GAP and not ns.QuestDone(q) and (not next or lvl < next) then next = lvl end
		end
	end
	-- the route's quests all done short of 60: grind a level at a time (2026-11-25, the play-through: every race ran out
	-- of route at 56 and the guide went blank)
	local done = not next
	if done and level >= 60 then return nil end
	local target = done and level + 1 or next - RED_GAP
	if held and held > level and held < target then target, done = held, false end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local farm = ns.BestFarm and ns.BestFarm(me)
	local where, what
	if farm and farm.name then
		what = string.format("%s in %s, ~%s an hour", farm.name, farm.zone or "?", ns.MoneyAbout(farm.gph))
		local n = farm.npc and ns.QNpc(farm.npc)
		if n then
			for area, pts in pairs(n.spawns or {}) do where = where or { area = area, x = pts[1], y = pts[2], who = n.name, npc = true, whoId = n.id } end
		end
	elseif here then   -- the nearest mob of your level here (Quests.lua's hostile NPCs)
		local _, px, py = myArea()
		local bd
		for id in ns.Rows(ns.qdb and ns.qdb.npcs) do
			local n = ns.QNpc(id)
			if n and not n.f and n.min and n.min <= level + 1 and (n.max or n.min) >= level - 1 then
				local pts = n.spawns and n.spawns[here]
				for i = 1, pts and #pts - 1 or 0, 2 do
					local d = px and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or 0
					if not bd or d < bd then
						bd, where = d, { area = here, x = pts[i], y = pts[i + 1], who = n.name, npc = true, whoId = n.id }
						what = string.format("%s (level %d%s)", n.name, n.min, (n.max and n.max ~= n.min) and ("-" .. n.max) or "")
					end
				end
			end
		end
	end
	return { title = "Grind to level " .. target, where = where,
		sub = what and (what .. (where and string.format(" · %s %.1f, %.1f", ns.ZoneName(where.area) or "", where.x, where.y) or "")) or "",
		why = done and "the route's quests are done: grind (or run dungeons) to 60"
			or string.format("no quests on the route for your level: the next open at %d", target) }
end
