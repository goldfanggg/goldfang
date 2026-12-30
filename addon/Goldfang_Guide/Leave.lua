-- Before you leave (2026-11-27 in game, the owner, a level 8 paladin at Bandarion Keep: "why is it telling me to hearth
-- when I have these quests nearby?"). The Next box said "Hearth to Gallows' End Tavern" for the route's next hand-ins
-- in Brill, with That Shadowvale Green Elixir in the log and its objectives right beside the keep: the route does them
-- much later, so a walk back out for them. Now, before a step that takes you away (a hearth, a flight, a boat or
-- zeppelin), the quests already in your log whose open objectives are near you, and that the route would otherwise
-- bring you back here for, come first. Not before a long walk off on foot: the play-through (2026-11-27, five
-- characters to 60) had it 0.2-0.3 h slower for four of them with the next step 600 or 1,500+ yards off (it took a
-- quest's objectives away from the step the route does them at with other quests'); before travel only, no slower for
-- any. A walk off already has its own: objectives within 250 yards go first when the step is 600 off (Guide.lua's
-- OBJ_WIDE)
-- Not: a timed quest, an escort or a group quest (as the guide already treats them), a quest done as you go (its mobs
-- are on the "As you go" row), one whose objectives are in a camp well over you (Danger.lua's hold check), nor one the
-- route comes back here for anyway with something else first. A town visit's stops still come first (Guide.lua only
-- asks this when there's no visit on).
local _, ns = ...

local LEAVE_NEAR = 250   -- yards: a log quest's open objectives this near you
local LEAVE_OVER = 2     -- levels: a quest at most this far over yours
local LEAVE_MAX = 4      -- quests at most
local LEAVE_SCAN = 60    -- route steps looked at for the route coming back here anyway
local GOING = { hearth = true, fly = true, boat = true }

-- order: the guide's steps as GuideSteps has them; nextT: its next step (the one travel was worked out for); tr: the
-- travel steps put before it; log: your quest log by id. Moves the steps it offers in front of the travel, marked
-- t.leaveFirst (the words for why: GuideLeaveWords)
function ns.GuideLeaveFirst(order, nextT, tr, log, level, here)
	if not (nextT and here and ns.ArrowBearing and ns.YardsBetween and ns.GuideText) then return end
	local k0 = nextT.key
	if k0 == "dungeon" or k0 == "event" or k0 == "rep" then return end
	-- leaving: a hearth, a flight, a crossing
	local how
	for _, s in ipairs(tr or {}) do
		if s.st and GOING[s.st.k] and s.special then how = s.special.title; break end
	end
	if not how then return end
	local at
	for k, t in ipairs(order) do if t == nextT then at = k; break end end
	if not at then return end
	-- the quests in your log with an objectives step later in the route, their objectives near you
	local picks, seen = {}, {}
	for k = at + 1, #order do
		local t = order[k]
		local st = t.st
		local q = st and st.q
		local e = q and log[q]
		if e and not t.special and st.k == "c" and not t.spread and not seen[q] and not ns.ReadyToHandIn(e) then
			seen[q] = true
			if ns.GuideSlice then ns.GuideSlice("Leave's camps") end   -- (a pass's share of the frame spent: on next frame. A camp's hold is
			-- worked out once a quest, the first time ~1 ms each: Guide.lua)
			local Q = ns.Quest(q)
			local lvl = ns.QuestLevelOf(q) or (Q and Q.lvl)
			-- (or its mobs aren't, whatever the quest's: the naga of 32 to 35 for a level 36 quest, 2026-12-26)
			local fair = lvl and (lvl <= level + LEAVE_OVER or next(ns.QuestMobSet(q)) and not ns.GuideHeldAt(q, "c", level))
			if Q and fair and not (Q.timer or Q.escort or Q.grp or Q.spread) then
				local _, _, w = ns.GuideText(st, e)
				w = t.where or w
				local y = w and w.area == here and ns.ArrowBearing(w)
				local camp = y and y <= LEAVE_NEAR and ns.GuideCampOf and ns.GuideCampOf(q)
				if y and y <= LEAVE_NEAR and not (camp and camp.o > level) then
					picks[#picks + 1] = { t = t, k = k, w = w, y = y }
				end
			end
		end
	end
	if #picks == 0 then return end
	-- ...that the route doesn't come back here for anyway: a step before theirs (not one of these) near them
	local mine, wh = {}, {}
	for _, p in ipairs(picks) do mine[p.t] = true end
	local kept = {}
	for _, p in ipairs(picks) do
		local back = false
		for k = at, math.min(p.k - 1, at + LEAVE_SCAN) do
			local u = order[k]
			if not mine[u] and not u.special and u.st then
				if wh[u] == nil then
					if ns.GuideSlice then ns.GuideSlice("Leave's camp holds") end
					local _, _, w = ns.GuideText(u.st, log[u.st.q])
					wh[u] = u.where or w or false
				end
				local d = wh[u] and wh[u].area == here and ns.YardsBetween(wh[u], p.w)
				if d and d <= LEAVE_NEAR then back = true; break end
			end
		end
		if not back then kept[#kept + 1] = p end
		if #kept >= LEAVE_MAX then break end
	end
	if #kept == 0 then return end
	-- in front of the travel, else of the next step; in the route's order among themselves
	table.sort(kept, function(a, b) return a.k < b.k end)
	for i = #kept, 1, -1 do table.remove(order, kept[i].k) end
	local pos
	for k, t in ipairs(order) do
		if t == nextT or t.key == "travel" then pos = k; break end
	end
	pos = pos or (#order + 1)
	for i, p in ipairs(kept) do
		p.t.leaveFirst, p.t.leaveYards, p.t.leaveHow = true, p.y, how
		p.t.pullThr = LEAVE_NEAR   -- (held first while you're near it: Visit.lua's hold)
		table.insert(order, pos + i - 1, p.t)
	end
end

-- the Next box's why for one: "before you hearth to Brill: That Shadowvale Green Elixir is 120 yd from you"
function ns.GuideLeaveWords(t)
	local Q = ns.Quest(t.st.q)
	local how = "before you " .. (t.leaveHow or "leave"):gsub("^%u", string.lower)
	return string.format("%s: %s is %s from you (or a trip back for it later)", how, Q and Q.name or "this quest",
		ns.YardsText and ns.YardsText(t.leaveYards or 0) or (math.floor((t.leaveYards or 0) + 0.5) .. " yd"))
end
