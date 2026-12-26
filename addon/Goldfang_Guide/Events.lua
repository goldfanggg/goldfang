-- World events (2026-11-22, the owner on event quests: "listed as separate guides that you can select that opens a new
-- tab, something similar maybe?"): Winter Veil, Hallow's End, the Lunar Festival's elders, the Darkmoon Faire and the
-- rest. Their quests only open while the event is on, so the Quests lists and the levelling guide leave them out; each
-- event is a guide of its own instead: Details > Events lists them with when they usually run and your quests in each,
-- and following one has the guide take you through its quests before the rest (/gf event <name>; /gf event stop).
-- From Quests.lua (ns.qdb.events, ns.qdb.esteps: wowgold.events and guide.event_guides).
local _, ns = ...

local function side() return ns.Side() or "H" end   -- (the Horde's when the game won't say)
local function me() return ns.PlayerName and ns.PlayerName() or "?" end
local function refresh() if ns.RefreshDetails then ns.RefreshDetails() end end

local list
-- { {id, name, when, from, to, cal, steps = "a1 c1 t1 r2"}, ... } for your side, in calendar order
function ns.EventList()
	if list and list.side == side() then return list end
	list = { side = side() }
	local steps = ns.qdb and ns.qdb.esteps and ns.qdb.esteps[side()] or {}
	for id, raw in pairs(ns.qdb and ns.qdb.events or {}) do
		local name, when, from, to, cal = raw:match("^([^|]*)|([^|]*)|(%d*)|(%d*)|(.*)$")
		if name and steps[id] and steps[id] ~= "" then
			list[#list + 1] = { id = id, name = name, when = when, from = tonumber(from), to = tonumber(to), cal = cal, steps = steps[id] }
		end
	end
	table.sort(list, function(a, b) return a.id < b.id end)
	return list
end

function ns.Event(id)
	for _, e in ipairs(ns.EventList()) do if e.id == id then return e end end
end

-- an event's name, whether or not your side has quests in it (the Quests tab's detail and search)
function ns.EventName(id)
	local raw = ns.qdb and ns.qdb.events and ns.qdb.events[id]
	return raw and raw:match("^[^|]*") or nil
end

-- the guide's steps: { {k, q}, ... }, the repeatable turn-ins left out (the game never marks one done)
function ns.EventSteps(id)
	local out, e = {}, ns.Event(id)
	for k, q in (e and e.steps or ""):gmatch("(%a)(%d+)") do
		if k ~= "r" then out[#out + 1] = { k = k, q = tonumber(q) } end
	end
	return out
end

-- its quests, once each in the guide's order: { {q, rep}, ... }, the ones you can't take (your class) left out
function ns.EventQuests(id)
	local out, seen, e = {}, {}, ns.Event(id)
	for k, q in (e and e.steps or ""):gmatch("(%a)(%d+)") do
		q = tonumber(q)
		if (k == "t" or k == "r") and not seen[q] then
			seen[q] = true
			local Q = ns.Quest(q)
			if Q and ns.ClassIn(Q.cls) and ns.RaceIn(Q.races) then out[#out + 1] = { q = q, rep = k == "r" } end
		end
	end
	return out
end

-- the game's calendar: today's holidays, lowercase (pcall: Forever's client may not have it, or not loaded yet; an
-- empty answer isn't kept, so a calendar that loads later still counts)
local holidays, holidaysAt
local function todaysHolidays()
	local now = time and time() or 0
	if holidays and now - holidaysAt < 600 then return holidays end
	local out = {}
	local C, D = C_Calendar, C_DateAndTime
	if C and C.GetNumDayEvents and C.GetDayEvent and C.GetMonthInfo and D and D.GetCurrentCalendarTime then
		pcall(function()
			local t = D.GetCurrentCalendarTime()
			local shown = C.GetMonthInfo(0)   -- the month the calendar shows (offsets count from it)
			local off = (shown and shown.year and shown.month) and ((t.year - shown.year) * 12 + (t.month - shown.month)) or 0
			for i = 1, C.GetNumDayEvents(off, t.monthDay) or 0 do
				local e = C.GetDayEvent(off, t.monthDay, i)
				if e and e.calendarType == "HOLIDAY" and type(e.title) == "string" then out[#out + 1] = e.title:lower() end
			end
		end)
	end
	if #out > 0 then holidays, holidaysAt = out, now end
	return out
end

-- the calendar has nothing until it's loaded (2026-11-23 review: "on now" never showed unless you'd opened it): ask
-- the game for it once you're in the world, and look again when it answers
local cf = CreateFrame("Frame")
pcall(cf.RegisterEvent, cf, "PLAYER_ENTERING_WORLD")
pcall(cf.RegisterEvent, cf, "CALENDAR_UPDATE_EVENT_LIST")
local calendarAsked = false
cf:SetScript("OnEvent", function(_, event)
	if event == "PLAYER_ENTERING_WORLD" then
		if not calendarAsked and C_Calendar and C_Calendar.OpenCalendar then
			calendarAsked = true
			pcall(C_Calendar.OpenCalendar)
		end
	else
		-- (the steps worked out again only when today's holidays aren't what they were, and a frame at a time with the
		-- steps of now on show. It threw them away: the calendar answers a few seconds after a login, and the whole route
		-- was then worked out in one frame, 307-329 ms in the owner's Details > Speed on three logins; 2026-12-26)
		local was = holidays and table.concat(holidays, "|") or ""
		holidays = nil
		if table.concat(todaysHolidays(), "|") ~= was and ns.GuideRedo then ns.GuideRedo() end
	end
end)

-- is it on? "on" (the game's calendar says so), "around" (within its usual dates), or nil
-- (the calendar's holiday titles are in the client's language and e.cal is English: on a client in another language
-- it's "around" by the usual dates only, never "on"; 2026-11-30)
function ns.EventNow(e)
	if not e then return nil end
	for _, h in ipairs(todaysHolidays()) do
		if e.cal ~= "" and h:find(e.cal, 1, true) then return "on" end
	end
	if e.from and e.to and date then
		local d = tonumber(date("%m%d"))
		if (e.from <= e.to and d >= e.from and d <= e.to) or (e.from > e.to and (d >= e.from or d <= e.to)) then return "around" end
	end
	return nil
end

-- the event whose guide you follow (or nil)
function ns.EventPlanned()
	local id = ns.db and ns.db.eventPlan and ns.db.eventPlan[me()]
	return id and ns.Event(id) or nil
end

function ns.PlanEvent(id)
	ns.db.eventPlan = ns.db.eventPlan or {}
	ns.db.eventPlan[me()] = id
	if ns.GuideDecided then ns.GuideDecided() end
	if ns.GuideChanged then ns.GuideChanged() end
end

-- quests done and to do (repeatables apart)
local function progress(e)
	local done, n, reps = 0, 0, 0
	for _, x in ipairs(ns.EventQuests(e.id)) do
		if x.rep then reps = reps + 1
		else
			n = n + 1
			if ns.QuestDone(x.q) then done = done + 1 end
		end
	end
	return done, n, reps
end

-- an event on now (the calendar, else its usual dates) with quests left, that you're not following: for the Next box
function ns.EventAdvice()
	if ns.EventPlanned() then return nil end
	local around
	for _, e in ipairs(ns.EventList()) do
		local now = ns.EventNow(e)
		if now then
			local done, n = progress(e)
			if done < n then
				if now == "on" then return e, now end
				around = around or e
			end
		end
	end
	return around, around and "around" or nil
end

local open, pick   -- the event whose quests are shown, the quest whose detail is

-- Details > Events
function ns.EventItems()
	local level = UnitLevel and UnitLevel("player") or 1
	if pick then
		local items = {}
		ns.QuestDetail(items, pick, level, function() pick = nil; refresh() end)
		if #items > 0 then return items end
		pick = nil
	end
	local planned = ns.EventPlanned()
	-- (following, but behind a dungeon run or with none of its quests open: the plan says so, Guide.lua's GuidePlan)
	local waitWhy
	for _, md in ipairs(ns.GuidePlan and ns.GuidePlan().modes or {}) do
		if md.kind == "event" and md.state ~= "leading" then waitWhy = md.why or "waiting" end
	end
	local items = { { header = "Events", note = "each world event's quests: they open only while it's on, so the Quests lists leave them out" } }
	for _, e in ipairs(ns.EventList()) do
		local done, n, reps = progress(e)
		local now = ns.EventNow(e)
		local on = planned and planned.id == e.id
		local waiting = on and waitWhy
		items[#items + 1] = {
			title = e.name,
			-- (2026-11-22 in game: the fishing contest read "0 quests · 6 repeatable turn-ins")
			sub = "usually " .. e.when .. (n > 0 and string.format(" · %d %s%s", n, n == 1 and "quest" or "quests",
				done > 0 and string.format(" (%d done)", done) or "") or "")
				.. (reps > 0 and string.format(" · %d repeatable turn-in%s", reps, reps == 1 and "" or "s") or ""),
			pill = on and (waiting and "waiting" or "following") or (now == "on" and "on now") or (now == "around" and "around now") or nil,
			pillStyle = on and "warn" or (now == "on" and "good") or "mute",
			tip = waiting and ("Following, and waiting: " .. waitWhy .. ".") or nil,
			click = open == e.id and "Click: hide its quests." or "Click: its quests, and follow its guide.",
			onClick = function() open = (open ~= e.id) and e.id or nil; refresh() end,
		}
		if open == e.id then
			items[#items + 1] = {
				title = on and "Stop following this guide" or ("Follow the " .. e.name .. " guide"),
				sub = on and "back to the leveling guide" or "the guide takes you through its quests first, any level the game lets you take them",
				icon = on and "Interface\\Buttons\\UI-GroupLoot-Pass-Up" or "Interface\\GossipFrame\\AvailableQuestIcon",
				onClick = function() ns.PlanEvent(not on and e.id or nil); refresh() end,
			}
			for _, x in ipairs(ns.EventQuests(e.id)) do
				local q = ns.Quest(x.q)
				local state = ns.QuestDone(x.q) and "done" or ns.QuestInLog(x.q) and "in your log"
					or (q.req and q.req > level) and ("from " .. q.req) or nil
				items[#items + 1] = {
					title = "[" .. (q.lvl or "?") .. "] " .. q.name,
					sub = (x.rep and "repeatable · " or "") .. "From " .. (ns.QuestGiverText(q.start) or "?"),
					pill = state, pillStyle = state == "done" and "good" or "mute",
					icon = x.rep and "Interface\\GossipFrame\\DailyQuestIcon" or "Interface\\GossipFrame\\AvailableQuestIcon",
					click = "Click: who gives it, what it asks and where.",
					onClick = function() pick = x.q; refresh() end,
				}
			end
		end
	end
	if #items == 1 then items[#items + 1] = { text = "No event quests in the quest data: reinstall Goldfang, or let the companion run once." } end
	return items
end

-- /gf event <name>: follow its guide; /gf event stop; on its own: what's on now
function ns.EventCommand(arg)
	arg = (arg or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
	if arg == "stop" or (arg == "" and ns.EventPlanned()) then
		ns.PlanEvent(nil)
		if ns.Print then ns.Print("Event guide: off (Details > Events lists them).") end
		return
	end
	if arg == "" then
		local e, now = ns.EventAdvice()
		if ns.Print then
			ns.Print(e and string.format("%s: %s (usually %s). /gf event %s follows its guide.", now == "on" and "On now" or "Around now",
				e.name, e.when, e.name:lower()) or "No event on now that you have quests left in (Details > Events lists them).")
		end
		return
	end
	for _, e in ipairs(ns.EventList()) do
		if e.name:lower():find(arg, 1, true) then
			ns.PlanEvent(e.id)
			if ns.Print then
				ns.Print("Event guide: " .. e.name .. ". The guide takes you through its quests first" ..
					(ns.EventNow(e) and "." or string.format(" (usually %s: its quests open only then).", e.when)))
			end
			return
		end
	end
	if ns.Print then ns.Print("No event called \"" .. arg .. "\" (Details > Events lists them).") end
end
