-- Goldfang Guide: "Starting from here", the catch-up card (2026-12-07, the owner: "consider a player that is a random
-- level say 46, they've been questing on their own and they just installed goldfang. Do we have a method to sync them
-- into the guide? For example, telling them to drop a set of quests, finishing up quests they already have before
-- aligning to the guide, clearing bag space, and anything else to make it so we're not trying to guide them while they
-- already have 30 quests in progress or ones that can be dropped?").
--
-- Who's asked: a character new to the guide (its first questions asked, or the welcome answered, here: ns.CatchUpNew),
-- once those are answered, above LEVEL with LOG_MANY quests in its log or UNUSED_MANY the guide won't use. Asked once in
-- the guide box (Start / Not now); never again once started, done or put off. A character the guide's followed from
-- low levels, or set up before this, isn't asked: Details > Guide's "Catch up from here" (and /gf catchup) any time.
--
-- The card: the guide box's top, a short checklist, four parts in order, each skippable, each passed by on its own when
-- there's nothing to do:
--   drop     the quests the guide won't use (ns.GuideUnneeded's, with its reasons; not its "log nearly full" pick, which
--            is a route quest): "Drop these N", a second click to confirm. Never one done whose hand-in is a few
--            minutes off: that's handed in (finish)
--   finish   quests done, and nearly done, whose finish (getting there by the travel clock, and what's left of it) is
--            FINISH_EACH or less, FINISH_LOOP in all: they lead the guide's steps, nearest first, then the route
--            (ns.CatchUpFirst, in the guide's pass after its own hand-ins rule)
--   bags     nearly full (ns.BagsNearlyFull): the nearest vendor; the guide box's bags row sells with a click there
--   travel   the flight paths in the route's next zones you haven't got: the guide stops for each as you pass it (the
--            travel steps' "Get the flight path"), no trips for them
-- then "You're caught up" a moment, and the route. Every rule is general: by the guide's own reasons, the travel clock
-- and your log, nothing from shared data.
-- Saved per character, ns.db.catchUp[name]: { s, at, part, fin, keep, res, doneAt, doneSeen }
--   s: "new" (new to the guide, not decided yet), "offer" (asked), "on", "done", "off" (Not now), "no" (nothing to do)
--
-- What it does is compiled when a character first needs it (ns.LaterFile, below; 2026-12-28, the memory budget): most
-- never catch up. Up here is only what the guide asks each pass, answered from the record.
local _, core = ...
local ns = core

local LEVEL = 10              -- a character new to the guide above this level may be asked
local CAUGHT_UP_FOR = 90      -- seconds "You're caught up" stays in the box

local function me() return ns.PlayerName and ns.PlayerName() or "?" end
local function now() return time and time() or 0 end

-- this character's record (make: one made if there's none)
local function rec(make)
	if not ns.db then return nil end
	local all = ns.db.catchUp
	if not all then
		if not make then return nil end
		all = {}
		ns.db.catchUp = all
	end
	local r = all[me()]
	if not r and make then
		r = {}
		all[me()] = r
	end
	return r
end

-- a character new to the guide (its first questions asked: GuideChoices.lua; or the welcome answered: Welcome.lua)
function ns.CatchUpNew()
	local r = rec(true)
	if r and r.s == nil then r.s, r.at = "new", now() end
end

ns.CatchUpRec = rec

-- the part you're on while catching up, or nil (Tracker.lua: no "Drop X" row while the card drops them)
function ns.CatchUpPart()
	local r = rec()
	return r and r.s == "on" and r.part or nil
end

-- while the finish part is on (Guide.lua: no new quest taken beside you meanwhile, GuideTakeNear)
function ns.CatchUpFinishing()
	local r = rec()
	return r ~= nil and r.s == "on" and r.part == "finish" and r.fin ~= nil
end

-- the question in the guide box (Tracker.lua's ns.NextQuestion), or nil: only for a character new to the guide
function ns.CatchUpQuestion()
	local r = rec()
	if not (r and (r.s == "new" or r.s == "offer")) then return nil end
	if not (ns.GuideOn and ns.GuideOn()) then return nil end
	if ns.GuideFirstAsk and ns.GuideFirstAsk() then return nil end   -- (its first questions first)
	if r.s == "new" and (UnitLevel and UnitLevel("player") or 1) <= LEVEL then
		r.s = "no"   -- (a character the guide takes from low levels: nothing to catch up, now or later)
		return nil
	end
	return ns.CatchUpAsk(r)
end

-- the guide box's top while catching up, and "You're caught up" for a moment after; nil otherwise
function ns.CatchUpCard()
	local r = rec()
	if not r then return nil end
	if r.s == "on" or r.s == "done" and r.doneAt and not r.doneSeen and now() - r.doneAt < CAUGHT_UP_FOR then
		return ns.CatchUpCardOf(r)
	end
end

-- in the guide's pass: the finish part's quests first (CatchUpLead, below)
function ns.CatchUpFirst(order, log, chosen, handinsHere)
	if not ns.CatchUpFinishing() then return order, handinsHere end
	return ns.CatchUpLead(rec(), order, log, chosen, handinsHere)
end

core.LaterFile("CatchUp", "CatchUpAsk CatchUpCardOf CatchUpLead CatchUpItems CatchUpCommand CatchUpStart CatchUpDismiss CatchUpSkip CatchUpStop CatchUpKeep CatchUpDrop CatchUpDropPending CatchUpPlan CatchUpProgress", [==[
local _, ns = ...
local GS = ns.GuideShared
local rec = ns.CatchUpRec

local LOG_MANY = 10           -- quests in its log: asked
local UNUSED_MANY = 5         -- or this many the guide won't use
local SETTLE = 30             -- seconds after it's first seen before "nothing to catch up" is decided (the log comes in after login)
local FINISH_EACH = 6 * 60    -- seconds: a quest is finished first when getting there and what's left of it take this or less
local FINISH_LOOP = 25 * 60   -- seconds: all of them together at most (the quickest first)
local NEAR_DONE = 0.5         -- share of its objectives done: nearly done
local QUEST_MINS = 5          -- minutes a quest takes when the data doesn't say (Guide.lua's legs count the same)
local ASK_FOR = 10            -- seconds "Yes, drop N" waits for the second click
local AHEAD_ZONES = 3         -- the route's next zones whose flight paths count
local PARTS = { "drop", "finish", "bags", "travel" }
local PART_AT = { drop = 1, finish = 2, bags = 3, travel = 4 }

local GREEN, GREY, WHITE, YELLOW = "|cff7fd17f", "|cff8d8b85", "|cffffffff", "|cffffd100"

local function me() return ns.PlayerName and ns.PlayerName() or "?" end
local function now() return time and time() or 0 end
local secret = ns.Secret

-- how far along a quest is: its objectives' share done (the counts, else "3/8" in the text)
local function progress(e)
	if ns.ReadyToHandIn(e) then return 1 end
	local objs = e.objectives or {}
	if #objs == 0 then return 0 end
	local sum = 0
	for _, o in ipairs(objs) do
		if o.done then
			sum = sum + 1
		else
			local have, need = o.have, o.need
			if not (type(have) == "number" and type(need) == "number") and type(o.text) == "string" and not secret(o.text) then
				local a, b = o.text:match("(%d+)%s*/%s*(%d+)")
				have, need = tonumber(a), tonumber(b)
			end
			if type(have) == "number" and type(need) == "number" and need > 0 and not secret(have) then
				sum = sum + math.min(1, have / need)
			end
		end
	end
	return sum / #objs
end
function ns.CatchUpProgress(e) return progress(e) end   -- (tests)

-- seconds to get to w by the travel clock (on foot or by a flight you know: Travel.lua); nil when it can't say
local function secsTo(w)
	if not w then return nil end
	if ns.TravelSecsTo then
		local s = ns.TravelSecsTo(w)
		if s then return s end
	end
	local y = ns.ArrowBearing and ns.ArrowBearing(w)
	if not y then return nil end
	return y / (ns.TravelPace and ns.TravelPace() or 7)
end

-- what there is to do, worked out from your log: { drop = { {e, why}, ... }, finish = { {e, ready, secs}, ... } }
-- (kept while your log, the map you're on, your level and what you've kept are as they were, and for KEEP_SECS: the
-- travel clock moves as you do)
local KEEP_SECS = 15
local planKept, planKey
local function plan(entries)
	entries = entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}
	local r = rec() or {}
	local keepN = 0
	for _ in pairs(r.keep or {}) do keepN = keepN + 1 end
	local key = table.concat({ #entries, tostring(ns.QuestLogVersion and ns.QuestLogVersion()),
		tostring(GS.myArea and GS.myArea()), tostring(UnitLevel and UnitLevel("player")), keepN,
		math.floor((GetTime and GetTime() or 0) / KEEP_SECS), tostring(GS.doneGen), tostring(GS.eventGen) }, "|")
	if planKept and planKey == key and ns.KeptKey and ns.KeptKey() ~= nil then return planKept end
	local unneeded = ns.GuideUnneeded and ns.GuideUnneeded(entries) or {}
	local unused = {}
	for _, u in ipairs(unneeded) do
		if not u.full then unused[u.e.id] = u end
	end
	local skipped = GS.skips and GS.skips() or {}
	-- finish first: done, or nearly done and not one the guide won't use; its finish FINISH_EACH or less
	local fin = {}
	for _, e in ipairs(entries) do
		local Q = ns.Quest and ns.Quest(e.id)
		local ready = ns.ReadyToHandIn(e)
		if Q and not e.failed and not skipped[e.id] and (ready or not unused[e.id]) then
			local p = ready and 1 or progress(e)
			if ready or (p >= NEAR_DONE and not (Q.escort or Q.timer)) then
				local w = ns.GuideWhere and ns.GuideWhere({ k = ready and "t" or "c", q = e.id }, e)
				local s = secsTo(w)
				if s then
					s = s + (ready and 0 or (Q.mins or QUEST_MINS) * 60 * (1 - p))
					if s <= FINISH_EACH then fin[#fin + 1] = { e = e, ready = ready, secs = s } end
				end
			end
		end
	end
	table.sort(fin, function(a, b)
		if a.secs ~= b.secs then return a.secs < b.secs end
		return a.e.id < b.e.id
	end)
	local finish, total, quick = {}, 0, {}
	for _, x in ipairs(fin) do
		if total + x.secs > FINISH_LOOP then break end
		total = total + x.secs
		finish[#finish + 1] = x
		quick[x.e.id] = true
	end
	-- drop: the guide's reasons, less the ones you keep and the ones quicker to hand in than to forget
	local drop = {}
	for _, u in ipairs(unneeded) do
		if not u.full and not (r.keep and r.keep[u.e.id]) and not quick[u.e.id] then drop[#drop + 1] = u end
	end
	planKept, planKey = { drop = drop, finish = finish }, key
	return planKept
end
function ns.CatchUpPlan() planKept = nil; return plan() end   -- (tests, /gf catchup)

-- the flight paths on the route's next zones you haven't got (Travel.lua)
local function flights()
	return ns.TravelFlightsAhead and ns.TravelFlightsAhead(AHEAD_ZONES) or {}
end

-- the quests of the finish part still in your log: { [q] = entry }, and how many
local function finishLeft(r, entries)
	local left, n = {}, 0
	if not r.fin then return left, 0 end
	entries = entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}
	for _, e in ipairs(entries) do
		if r.fin[e.id] then left[e.id] = e; n = n + 1 end
	end
	return left, n
end

-- whether a part has something to do now (finish: once begun, its own quests till they're gone)
local function needs(r, part)
	if part == "drop" then return #plan().drop > 0 end
	if part == "finish" then
		if r.part == "finish" and r.fin then return select(2, finishLeft(r)) > 0 end
		return #plan().finish > 0
	end
	if part == "bags" then return ns.BagsNearlyFull and ns.BagsNearlyFull() or false end
	if part == "travel" then return #flights() > 0 end
	return false
end

-- the guide's steps change with the finish part (CatchUpFirst): worked out again. clicked: at once (a choice you made),
-- else a frame at a time (a part passed by while the box is drawn: Guide.lua's GuideRedo)
local function routeChanged(clicked)
	if clicked then
		if ns.GuideDecided then ns.GuideDecided() end
		if ns.GuideChanged then ns.GuideChanged() end
	elseif ns.GuideRedo then
		ns.GuideRedo()
	end
end

-- on to the first part from i on with something to do (else caught up). Returns whether the guide's steps changed
local function advance(r, i)
	local was = r.part
	r.part = nil
	for k = i, #PARTS do
		local part = PARTS[k]
		if needs(r, part) then
			r.part = part
			if part == "finish" then
				r.fin = {}
				for _, x in ipairs(plan().finish) do r.fin[x.e.id] = true end
			end
			break
		end
		r.res = r.res or {}
		r.res[part] = r.res[part] or "none"
	end
	if not r.part then
		r.s, r.doneAt, r.doneSeen, r.fin = "done", now(), nil, nil
		if ns.Print then ns.Print("Starting from here: you're caught up. The guide takes it from here.") end
	end
	return (was == "finish") ~= (r.part == "finish")
end

-- the part you're on, done by now (the drop list empty, the finish quests gone, bags with room): the next one
local function sync(r, clicked)
	if not (r and r.s == "on" and r.part) then return end
	local part = r.part
	-- (the flight paths too, once the guide has its steps to say which are on your way: with none yet, after a /reload,
	-- there'd seem to be none to get. 2026-12-22, the product review: "0 flight paths on your way" stayed till "Got it")
	if part == "travel" then
		local todo = ns.GuideTodo and ns.GuideTodo()
		if not (todo and todo[1]) then return end
	end
	if not needs(r, part) then
		r.res = r.res or {}
		r.res[part] = r.res[part] or "done"
		if advance(r, PART_AT[part] + 1) then routeChanged(clicked) end
	end
end

-- ---------------------------------------------------------------- what you click

function ns.CatchUpStart()
	if not (ns.GuideOn and ns.GuideOn()) then
		if ns.Print then ns.Print("Starting from here needs the leveling guide on (" .. ns.SettingPath("guide", "Leveling guide") .. ").") end
		return false
	end
	local r = rec(true)
	r.s, r.part, r.fin, r.res, r.doneAt, r.doneSeen = "on", nil, nil, {}, nil, nil
	r.keep = r.keep or {}
	r.at = r.at or now()
	planKept = nil
	advance(r, 1)
	routeChanged(true)
	return true
end

-- Not now: never asked again (Details > Guide has it)
function ns.CatchUpDismiss()
	local r = rec(true)
	r.s = "off"
	if ns.Print then ns.Print("Starting from here: not now. Details > Guide > Catch up from here has it any time.") end
	if ns.GuideChanged then ns.GuideChanged() end
end

-- the part you're on: skipped, on to the next
function ns.CatchUpSkip()
	local r = rec()
	if not (r and r.s == "on" and r.part) then return end
	r.res = r.res or {}
	r.res[r.part] = "skipped"
	advance(r, PART_AT[r.part] + 1)
	routeChanged(true)
end

-- stop catching up altogether: the route as it is
function ns.CatchUpStop()
	local r = rec()
	if not (r and r.s == "on") then return end
	r.s, r.part, r.fin, r.doneAt, r.doneSeen = "done", nil, nil, nil, true
	routeChanged(true)
end

-- a quest kept out of the drop (Details > Guide), or back in
function ns.CatchUpKeep(q, keep)
	local r = rec(true)
	r.keep = r.keep or {}
	r.keep[q] = keep and true or nil
	planKept = nil
	if ns.RefreshTracker then ns.RefreshTracker() end
end

-- "Drop these N": the first click asks, a second within ASK_FOR drops them all (the game's abandon, one quest at a time
-- by its ID: Guide.lua's ns.AbandonNow, as the box's own Drop row). Not in a fight
local dropAskAt, dropNamed   -- (the quests the first click named: the second drops those, not what the list is by then)
function ns.CatchUpDropPending() return dropAskAt ~= nil and (now() - dropAskAt) <= ASK_FOR end
-- the named ones still in your log and not kept since
local function stillNamed()
	local keep, inLog, out = (rec() or {}).keep or {}, {}, {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do inLog[e.id] = true end
	for _, u in ipairs(dropNamed or {}) do
		if inLog[u.e.id] and not keep[u.e.id] then out[#out + 1] = u end
	end
	return out
end
function ns.CatchUpDrop()
	local pending = ns.CatchUpDropPending()
	local list = pending and stillNamed() or plan().drop
	if #list == 0 then return 0 end
	if not pending then
		dropAskAt, dropNamed = now(), {}
		for i, u in ipairs(list) do dropNamed[i] = u end
		if C_Timer and C_Timer.After then
			C_Timer.After(ASK_FOR + 0.5, function() if ns.RefreshTracker then pcall(ns.RefreshTracker) end end)
		end
		if ns.RefreshTracker then ns.RefreshTracker() end
		return 0
	end
	dropAskAt, dropNamed = nil, nil
	if InCombatLockdown and InCombatLockdown() then
		if ns.Print then ns.Print("Starting from here: dropping waits till you're out of combat. Click Drop again then.") end
		return 0
	end
	local n, names = 0, {}
	for _, u in ipairs(list) do
		if ns.AbandonNow and ns.AbandonNow(u.e.id) then
			n = n + 1
			names[#names + 1] = u.e.title or ("quest " .. u.e.id)
		end
	end
	if n > 0 and ns.Print then
		ns.Print(string.format("Starting from here: dropped %d %s: %s.", n, n == 1 and "quest" or "quests", table.concat(names, ", ")))
	end
	planKept = nil
	if ns.RefreshTracker then ns.RefreshTracker() end
	return n
end

-- ---------------------------------------------------------------- the offer and the card

-- the question, or nil. Decides a new character's first look: asked, or nothing to do
function ns.CatchUpAsk(r)
	local entries = ns.QuestLogEntries and ns.QuestLogEntries() or {}
	if r.s == "new" then
		if #entries >= LOG_MANY or #plan(entries).drop >= UNUSED_MANY then
			r.s = "offer"
		elseif now() - (r.at or 0) >= SETTLE then
			r.s = "no"
			return nil
		else
			return nil
		end
	end
	local p = plan(entries)
	local parts = {}
	if #p.drop > 0 then parts[#parts + 1] = string.format("drop the %d it won't use", #p.drop) end
	if #p.finish > 0 then parts[#parts + 1] = string.format("finish the %d close by", #p.finish) end
	if ns.BagsNearlyFull and ns.BagsNearlyFull() then parts[#parts + 1] = "make bag space" end
	parts[#parts + 1] = "then the route"
	return { kind = "catchup", title = string.format("Starting from here: sort out your %d quests first?", #entries),
		sub = "Goldfang can " .. table.concat(parts, ", ") .. ". Each part can be skipped. Not now: Details > Guide has it any time.",
		answers = { { text = "Start", onClick = function() ns.CatchUpStart() end },
			{ text = "Not now", onClick = function() ns.CatchUpDismiss() end } } }
end

-- the names of a list's first few, "A, B +3"
local function firstNames(list, n, get)
	local t = {}
	for i = 1, math.min(n, #list) do t[#t + 1] = get(list[i]) end
	local s = table.concat(t, ", ")
	if #list > n then s = s .. string.format(" +%d", #list - n) end
	return s
end

-- each part's line on the checklist, and the card's title, for the part you're on
local LABEL = { drop = "Drop what the guide won't use", finish = "Finish what's close", bags = "Bag space",
	travel = "Flight paths on your way" }

local function partLine(r, part, text)
	if r.part == part then return YELLOW .. "> " .. WHITE .. text .. "|r" end
	local res = r.res and r.res[part]
	if res == "done" then return GREEN .. LABEL[part] .. ": done|r" end
	if res == "skipped" then return GREY .. LABEL[part] .. ": skipped|r" end
	if res == "none" then return GREY .. LABEL[part] .. ": nothing to do|r" end
	return GREY .. LABEL[part] .. "|r"
end

-- the card: { title, lines, tip, buttons = { {text, onClick, tip}, ... } }; { done = true, title } for a moment once
-- you're caught up; nil otherwise. The guide box's top (Tracker.lua)
function ns.CatchUpCardOf(r)
	if r.s == "done" then
		return { done = true, title = "You're caught up: the guide takes it from here",
			tip = { "Starting from here", "Done. Details > Guide > Catch up from here does it again any time.", "Click: hide this" },
			onClick = function() r.doneSeen = true; if ns.RefreshTracker then ns.RefreshTracker() end end }
	end
	sync(r, false)
	if r.s ~= "on" or not r.part then return ns.CatchUpCard() end
	local part, title, current, tip, buttons = r.part, nil, nil, { "Starting from here" }, {}
	local skip = { text = "Skip", onClick = function() ns.CatchUpSkip() end, tip = { "Skip this part", "On to the next" } }
	if part == "drop" then
		local asked = ns.CatchUpDropPending()
		local list = asked and stillNamed() or plan().drop
		local n = #list
		title = string.format("Drop %d %s the guide won't use", n, n == 1 and "quest" or "quests")
		current = "Drop " .. firstNames(list, 2, function(u) return u.e.title or ("quest " .. u.e.id) end)
		for _, u in ipairs(list) do tip[#tip + 1] = (u.e.title or ("quest " .. u.e.id)) .. ": " .. u.why end
		tip[#tip + 1] = "Keep one: Details > Guide. Dropped quests can usually be taken again from whoever gave them."
		buttons[1] = { text = asked and string.format("Yes, drop %d", n) or string.format("Drop these %d", n),
			onClick = function() ns.CatchUpDrop() end,
			tip = { asked and "Click again to drop them" or "Drop them all", asked and "Leave it to keep them." or
				"A second click drops them from your quest log." } }
		buttons[2] = skip
	elseif part == "finish" then
		local left, n = finishLeft(r)
		local ready = 0
		for _, e in pairs(left) do if ns.ReadyToHandIn(e) then ready = ready + 1 end end
		title = string.format("Finish %d %s close by first", n, n == 1 and "quest" or "quests")
		current = ready == n and string.format("%d to hand in, nearest first", n)
			or string.format("%d to hand in, %d nearly done, nearest first", ready, n - ready)
		tip[#tip + 1] = "Quests done or nearly done, a few minutes away each: the guide's steps take them first, then the route."
		local qs = {}
		for q in pairs(left) do qs[#qs + 1] = q end
		table.sort(qs)
		for _, q in ipairs(qs) do
			local e = left[q]
			tip[#tip + 1] = (e.title or ("quest " .. e.id)) .. (ns.ReadyToHandIn(e) and ": hand it in"
				or string.format(": %d%% done", math.floor(progress(e) * 100 + 0.5)))
		end
		buttons[1] = skip
	elseif part == "bags" then
		local _, free = ns.BagsNearlyFull()
		title = string.format("Make bag space (%d %s free)", free or 0, free == 1 and "slot" or "slots")
		current = "Sell grays and the cheapest at the nearest vendor"
		tip[#tip + 1] = "The bags row in the guide box names the cheapest stack: at a vendor, a click sells it."
		buttons[1] = { text = "Nearest vendor", onClick = function() if ns.Near then ns.Near("vendor") end end,
			tip = { "Nearest vendor", "The arrow points there, then back to the guide." } }
		buttons[2] = skip
	else   -- travel
		local fms = flights()
		local n = #fms
		title = string.format("%d flight %s on your way", n, n == 1 and "path" or "paths")
		current = firstNames(fms, 2, function(fm) return ns.ZoneName(fm.area) or fm.name or "?" end) ..
			": picked up as you pass"
		tip[#tip + 1] = "The guide stops for each flight path as you pass it: no trips just for them."
		for _, fm in ipairs(fms) do tip[#tip + 1] = (fm.name or "?") .. ", " .. (ns.ZoneName(fm.area) or "?") end
		tip[#tip + 1] = "Have some already? Open any flight map once and Goldfang notices."
		buttons[1] = { text = "Got it", onClick = function()
			r.res = r.res or {}
			r.res.travel = "done"
			advance(r, PART_AT.travel + 1)
			routeChanged(true)
		end, tip = { "Got it", "On to the route" } }
	end
	local lines = {}
	for _, p in ipairs(PARTS) do lines[#lines + 1] = partLine(r, p, p == part and current or LABEL[p]) end
	return { part = part, title = "Starting from here: " .. title, lines = lines, tip = tip, buttons = buttons }
end

-- in the guide's pass (Guide.lua, after GuideHandinsFirst): the finish part's quests first, each one's hand-in (done) or
-- objectives (nearly done), the route's own step for it or one of its own, nearest first. The order, and how many lead
-- it within HANDIN_NEAR (travel goes after those, as GuideHandinsFirst's count)
function ns.CatchUpLead(r, order, log, chosen, handinsHere)
	local want, any = {}, false
	for q in pairs(r.fin) do
		local e = log[q]
		if e then want[q] = ns.ReadyToHandIn(e) and "t" or "c"; any = true end
	end
	if not any then return order, handinsHere end
	local block, rest, got = {}, {}, {}
	for _, t in ipairs(order) do
		local st = t.st
		if not t.special and st and want[st.q] == st.k and not got[st.q] then
			block[#block + 1] = t
			got[st.q] = true
		else
			rest[#rest + 1] = t
		end
	end
	local qs = {}
	for q in pairs(want) do if not got[q] then qs[#qs + 1] = q end end
	table.sort(qs)
	for _, q in ipairs(qs) do block[#block + 1] = { st = { k = want[q], q = q, leg = 0 }, i = 0, key = chosen and chosen.key } end
	local yards = {}
	for _, t in ipairs(block) do
		local _, _, w = ns.GuideText(t.st, log[t.st.q])
		t.where = t.where or w
		yards[t] = (t.where and ns.ArrowBearing and ns.ArrowBearing(t.where)) or math.huge
		t.catchUp = true
	end
	table.sort(block, function(a, b)
		if yards[a] ~= yards[b] then return yards[a] < yards[b] end
		return a.st.q < b.st.q
	end)
	local near = 0
	for _, t in ipairs(block) do
		if t.st.k == "t" and yards[t] <= (ns.HANDIN_NEAR or 150) then
			near = near + 1
			t.pullThr = math.max(t.pullThr or 0, ns.HANDIN_NEAR or 150)
		else
			break
		end
	end
	for _, t in ipairs(rest) do block[#block + 1] = t end
	return block, near
end

-- ---------------------------------------------------------------- Details > Guide

function ns.CatchUpItems(items, refresh)
	local r = rec()
	if r and r.s == "on" and r.part then
		local card = ns.CatchUpCard()
		items[#items + 1] = { header = "Starting from here" }
		if card and card.part then
			items[#items + 1] = { title = (card.title:gsub("^Starting from here: ", "")), sub = "Now: " .. ns.UI.Plain(card.lines[PART_AT[card.part]] or ""),
				pill = "now", pillStyle = "warn" }
		end
		if r.part == "drop" then
			for _, u in ipairs(plan().drop) do
				local q = u.e.id
				items[#items + 1] = { title = u.e.title or ("quest " .. q), sub = u.why, click = "Click: keep it.",
					onClick = function() ns.CatchUpKeep(q, true); refresh() end }
			end
			for q in pairs(r.keep or {}) do
				local Q = ns.Quest and ns.Quest(q)
				items[#items + 1] = { title = GREY .. (Q and Q.name or ("quest " .. q)) .. "|r", pill = "kept", pillStyle = "mute",
					click = "Click: drop it after all.", onClick = function() ns.CatchUpKeep(q, false); refresh() end }
			end
		end
		items[#items + 1] = { title = "Skip this part", sub = "On to the next", onClick = function() ns.CatchUpSkip(); refresh() end }
		items[#items + 1] = { title = "Stop catching up", sub = "Back to the route as it is",
			onClick = function() ns.CatchUpStop(); refresh() end }
		return
	end
	items[#items + 1] = { title = "Catch up from here", sub = "Drop the quests the guide won't use, finish what's close, " ..
		"bag space and flight paths, then the route", click = "Click: start.",
		onClick = function() ns.CatchUpStart(); refresh() end }
end

-- /gf catchup
function ns.CatchUpCommand()
	local r = rec()
	if r and r.s == "on" then
		local c = ns.CatchUpCard()
		if ns.Print and c then ns.Print((c.title or "") .. ". The guide box has its buttons; Details > Guide too.") end
		return
	end
	ns.CatchUpStart()
end
]==])
