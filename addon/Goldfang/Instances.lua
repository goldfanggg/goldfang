-- Dungeon entries (2026-12-08, the gold methods report's dungeon entry counter, approved by the owner): Forever lets you
-- enter each dungeon at most CAP times an hour. Goldfang counts your entries, per character and saved (a /reload or a
-- logout keeps them; an hour on they go), and from the WARN_AT'th the guide box says "Blackrock Depths: 4 of 5 entries,
-- 1 left" (at the limit, "next free in 12 min"), the entries' times on its hover; a chat line before the last one.
-- Read-only: it only listens.
local _, ns = ...

-- the limit: Blizzard's hotfixes of 20 Nov 2026, "Players can now reset and enter each dungeon a maximum of 5 times per
-- hour (was 10)" (Icy Veins, Timesaver, Wowhead; read 2026-12-07). Per character or per account: not said, so the hover
-- lists your other characters' entries too
local CAP, WINDOW, WARN_AT = 5, 3600, 4
-- dungeons that share one count, by the game's instance id (GetInstanceInfo's 8th) or a name starting with it: players
-- report Dire Maul East and North share one (ConquestCapped's solo farming guide, read 2026-12-07), West likely too.
-- wings: each wing is its own run, so going into another wing is an entry
-- Scarlet Monastery's four wings are four instances under one id (189): each wing its own run, so going from the Armory
-- into the Cathedral is an entry (the review, 2026-12-08; they're counted under one name, as Dire Maul's)
local SHARED = { { name = "Dire Maul", ids = { 429 }, wings = true }, { name = "Scarlet Monastery", ids = { 189 }, wings = true } }
local KINDS = { party = true }   -- (the game's instance type: dungeons; raids keep lockouts of their own)
-- back in the same dungeon this soon after you were last inside, with no reset seen: the same run (a death, a hearth
-- back), not an entry. (A guess at how long the game keeps an empty instance: it doesn't say)
local SAME_RUN = 1800
local TOO_MANY = "You have entered too many instances recently."   -- (the game's own words, if it has no string for them)
ns.DungeonCap = { cap = CAP, window = WINDOW, warnAt = WARN_AT, sameRun = SAME_RUN, shared = SHARED }   -- (tests)

local secret = ns.Secret
local function now() return time() end

-- your entries: { e = {"time:dungeon", ...}, l = the last run {k, t, u, reset}, hit = {"time:entries", ...} }
local function store(make)
	local db = ns.db
	if not db then return nil end
	if make and type(db.inst) ~= "table" then db.inst = {} end
	local all = db.inst
	if type(all) ~= "table" then return nil end
	local k = ns.CharKey()
	if make and type(all[k]) ~= "table" then all[k] = { e = {} } end
	return all[k], all, k
end
local function parse(s)
	local t, g = tostring(s):match("^(%d+):(.*)$")
	return tonumber(t), g
end
local function prune(c, at)
	local keep = {}
	for _, s in ipairs(c.e or {}) do
		local t = parse(s)
		if t and at - t < WINDOW then keep[#keep + 1] = s end
	end
	c.e = keep
	local hits = {}
	for _, s in ipairs(c.hit or {}) do
		local t = parse(s)
		if t and at - t < WINDOW then hits[#hits + 1] = s end
	end
	c.hit = #hits > 0 and hits or nil
end

-- the count a dungeon goes under: Dire Maul's wings one (SHARED), else its own name
local function groupOf(name, id)
	for _, s in ipairs(SHARED) do
		for _, i in ipairs(s.ids) do if id == i then return s.name, s.wings end end
		if name and name:sub(1, #s.name) == s.name then return s.name, s.wings end
	end
	return name, false
end
-- where you are, if it's a dungeon: its count's name, its run's key, the game's instance id
local function here()   -- count name, run key, instance id, the game's own name
	if not GetInstanceInfo then return nil end
	local ok, name, kind, _, _, _, _, _, id = pcall(GetInstanceInfo)
	if not ok or secret(kind) or not KINDS[kind] then return nil end
	if secret(name) or name == "" then name = nil end
	if secret(id) or type(id) ~= "number" then id = nil end
	if not name and GetRealZoneText then
		name = GetRealZoneText()
		if secret(name) or name == "" then name = nil end
	end
	local g, wings = groupOf(name, id)
	if not g then return nil end
	local key = g .. ":" .. tostring(id or "")
	if wings then   -- (the wing: the map you came in on)
		local m = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
		key = key .. ":" .. ((m and not secret(m)) and tostring(m) or "")
	end
	return g, key, id, name
end

-- {dungeon = {times...}} this hour, one character's
local function byDungeon(c, at)
	local out = {}
	for _, s in ipairs(c and c.e or {}) do
		local t, g = parse(s)
		if t and g and at - t < WINDOW then
			out[g] = out[g] or {}
			table.insert(out[g], t)
		end
	end
	for _, l in pairs(out) do table.sort(l) end
	return out
end
local function clock(t) return date("%H:%M", t) end
local function minsTo(t, at) return math.max(1, math.ceil((t + WINDOW - at) / 60)) end
-- the entry whose hour ends first and brings you under the limit: the oldest, or with more than CAP counted (a wing
-- missed, a reset not seen) the one that leaves CAP - 1 after it
local function freeing(list) return list[math.max(1, #list - CAP + 1)] end

local function say(g, list, at)
	local n = #list
	if n < WARN_AT or not ns.Print then return end
	local free = clock(freeing(list) + WINDOW)
	if n >= CAP then
		ns.Print(string.format("%s: entry %d of %d this hour. The next is free at %s.", g, n, CAP, free))
	else
		ns.Print(string.format("%s: entry %d of %d this hour. One more, then the next is free at %s.", g, n, CAP, free))
	end
end

-- ---------------------------------------------------------------- entering and leaving
local visit   -- this time inside: { g, k, t, counted, prev (the last run's id), uid, s (its entry), n (the game's name) }
local watch = CreateFrame("Frame")
local function watchIds(on)   -- (a creature's GUID tells the run apart, when the game shows it: only while it's wanted)
	for _, e in ipairs({ "NAME_PLATE_UNIT_ADDED", "PLAYER_TARGET_CHANGED", "UPDATE_MOUSEOVER_UNIT" }) do
		if on then pcall(watch.RegisterEvent, watch, e) else pcall(watch.UnregisterEvent, watch, e) end
	end
end
ns.instIdsSeen = nil   -- ("readable" or "secret": /gf check)

local function leave(c, at)
	-- (its run id: seen, else the last one's when it was taken for the same run)
	if visit then c.l = { k = visit.k, t = at, u = visit.uid or (not visit.counted and visit.prev) or nil, n = visit.n } end
	visit = nil
	watchIds(false)
end

-- how: "load" a loading screen (PLAYER_ENTERING_WORLD), "back" a /reload or a login (you're where you were), else a
-- zone change with no loading screen (still in the same instance, if any)
function ns.DungeonEntered(at, how)
	at = at or now()
	local g, k, id, name = here()
	if not g then
		if visit then leave(store(true), at) end
		return
	end
	local c = store(true)
	if not c then return end
	if visit and (visit.k == k or (how ~= "load" and visit.g == g)) then   -- (still inside: another part of it)
		if c.l then c.l.t = at end
		return
	end
	if visit then leave(c, at) end
	prune(c, at)
	local l = c.l
	-- (after a /reload or a login inside, the run you were in: a wing's map may be another floor of it by now)
	if how == "back" and l and l.k:sub(1, #g + 1) == g .. ":" then k = l.k end
	local same = l and l.k == k and at - (l.t or 0) <= SAME_RUN and not l.reset
	visit = { g = g, k = k, t = at, counted = not same, prev = l and l.u or nil, n = name }
	-- (the game's id to its count's name, any language: the pickpocket lap asks by id, ns.DungeonEntriesLeft)
	if id then
		if type(ns.db.instIds) ~= "table" then ns.db.instIds = {} end
		ns.db.instIds[id] = g
	end
	if not same then
		visit.s = at .. ":" .. g
		c.e[#c.e + 1] = visit.s
		say(g, byDungeon(c, at)[g], at)
	end
	c.l = { k = k, t = at, u = same and visit.prev or nil, n = name }
	watchIds(true)
	if ns.RefreshTracker then ns.RefreshTracker() end
end

-- a creature's GUID inside: "Creature-0-server-map-run-npc-spawn"; the run's id tells a new instance from the last
local function sawId(unit)
	if not visit or visit.uid then return end
	local g = ns.SafeGUID and ns.SafeGUID(unit)
	if not g then   -- (hidden here, as the game does in places: no use looking again this time in)
		if UnitExists and UnitExists(unit) then
			ns.instIdsSeen = ns.instIdsSeen or "secret"
			watchIds(false)
		end
		return
	end
	local u = g:match("^Creature%-%d+%-%d+%-%d+%-(%d+)%-")
	if not u or u == "0" then return end
	ns.instIdsSeen = "readable"
	local c = store(true)
	visit.uid = u
	if c.l then c.l.u = u end
	if visit.counted and visit.prev == u then   -- the same instance as before after all: not an entry
		for i = #c.e, 1, -1 do if c.e[i] == visit.s then table.remove(c.e, i); break end end
		visit.counted = false
	elseif not visit.counted and visit.prev and visit.prev ~= u then   -- a new one (your party leader reset it)
		visit.s = visit.t .. ":" .. visit.g
		c.e[#c.e + 1] = visit.s
		visit.counted = true
		say(visit.g, byDungeon(c, now())[visit.g], now())
	end
	watchIds(false)
	if ns.RefreshTracker then ns.RefreshTracker() end
end
watch:SetScript("OnEvent", function(_, event, unit)
	if event == "PLAYER_TARGET_CHANGED" then unit = "target" elseif event == "UPDATE_MOUSEOVER_UNIT" then unit = "mouseover" end
	if type(unit) == "string" then sawId(unit) end
end)

-- the game's own messages: a reset ("Blackrock Depths has been reset."), and too many entries
local resetPattern
local function resetName(msg)
	if not resetPattern then
		local s = (type(INSTANCE_RESET_SUCCESS) == "string" and INSTANCE_RESET_SUCCESS) or "%s has been reset."
		resetPattern = "^" .. s:gsub("[%(%)%.%+%-%*%?%[%]%^%$]", "%%%0"):gsub("%%s", "(.+)") .. "$"
	end
	return msg:match(resetPattern)
end
function ns.DungeonMessage(msg, at)
	if type(msg) ~= "string" or secret(msg) then return end
	at = at or now()
	local name = resetName(msg)
	if name then
		local c = store()
		local g = groupOf(name)
		-- (the game names the instance in your language: Dire Maul's is matched by the name it had when you went in)
		if c and c.l and (not g or c.l.n == name or c.l.k:sub(1, #g + 1) == g .. ":") then c.l.reset = true end
		return
	end
	local too = (type(TRANSFER_ABORT_TOO_MANY_INSTANCES) == "string" and TRANSFER_ABORT_TOO_MANY_INSTANCES) or TOO_MANY
	if msg == too or msg == TOO_MANY or msg:find("too many instances", 1, true) then
		local c = store(true)
		if not c then return end
		prune(c, at)
		c.hit = c.hit or {}
		c.hit[#c.hit + 1] = at .. ":" .. #c.e   -- (what Goldfang had counted then: does the game count as it does?)
		while #c.hit > 5 do table.remove(c.hit, 1) end
		if ns.RefreshTracker then ns.RefreshTracker() end
	end
end

local ev = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "ZONE_CHANGED", "ZONE_CHANGED_INDOORS", "CHAT_MSG_SYSTEM",
	"UI_ERROR_MESSAGE", "PLAYER_LOGOUT" }) do
	pcall(ev.RegisterEvent, ev, e)
end
-- at logout (and a /reload): the time you were last inside, for the same-run check; every character's hour pruned, a
-- character with nothing left in it gone
local function tidy(at)
	local c, all = store()
	if c and visit and c.l then c.l.t = at end
	for k, x in pairs(all or {}) do
		if type(x) ~= "table" then
			all[k] = nil
		else
			prune(x, at)
			if x.l and at - (x.l.t or 0) > SAME_RUN then x.l = nil end
			if #x.e == 0 and not x.l and not x.hit then all[k] = nil end
		end
	end
end

ev:SetScript("OnEvent", function(_, event, a1, a2)
	if not ns.db then return end
	if event == "CHAT_MSG_SYSTEM" then return ns.DungeonMessage(a1) end
	if event == "UI_ERROR_MESSAGE" then return ns.DungeonMessage(a2) end
	if event == "PLAYER_LOGOUT" then return tidy(now()) end
	if (event == "ZONE_CHANGED" or event == "ZONE_CHANGED_INDOORS") and not visit then return end
	local how = nil
	if event == "PLAYER_ENTERING_WORLD" then how = (a1 == true or a2 == true) and "back" or "load" end
	ns.DungeonEntered(nil, how)
end)

-- ---------------------------------------------------------------- what's shown
-- this character's busiest dungeon this hour: name, its entry times; and the game's "too many" this hour, if said
local function busiest(at)
	local c = store()
	local best, list = nil, nil
	for g, l in pairs(byDungeon(c, at)) do
		if not list or #l > #list or (#l == #list and g < best) then best, list = g, l end
	end
	return best, list, c
end

-- your other characters' entries this hour: { "Name: Dire Maul 2", ... }
local function others(at)
	local _, all, me = store()
	local out = {}
	for k, c in pairs(all or {}) do
		if k ~= me and type(c) == "table" then
			local parts = {}
			for g, l in pairs(byDungeon(c, at)) do parts[#parts + 1] = g .. " " .. #l end
			if #parts > 0 then
				table.sort(parts)
				out[#out + 1] = (k:match("^(.-) %- ") or k) .. ": " .. table.concat(parts, ", ")
			end
		end
	end
	table.sort(out)
	return out
end

-- the hover: every dungeon this hour with its times, when the next is free, the rule, your others
function ns.DungeonEntriesTip(at)
	at = at or now()
	local c = store()
	local tip = { "Dungeon entries this hour" }
	local names = {}
	local per = byDungeon(c, at)
	for g in pairs(per) do names[#names + 1] = g end
	table.sort(names)
	for _, g in ipairs(names) do
		local times = {}
		for _, t in ipairs(per[g]) do times[#times + 1] = clock(t) end
		tip[#tip + 1] = string.format("%s: %d of %d (%s)", g, #per[g], CAP, table.concat(times, ", "))
		if #per[g] >= WARN_AT then
			tip[#tip + 1] = string.format("  Next free at %s, in %d min", clock(freeing(per[g]) + WINDOW), minsTo(freeing(per[g]), at))
		end
	end
	if #names == 0 then tip[#tip + 1] = "None yet." end
	for _, s in ipairs(c and c.hit or {}) do
		local t = parse(s)
		if t and at - t < WINDOW then tip[#tip + 1] = clock(t) .. ": the game said you've entered too many dungeons recently." end
	end
	tip[#tip + 1] = string.format("Forever's limit: %d entries per dungeon per hour (hotfix, Nov 20). Dire Maul's and Scarlet Monastery's wings count as one dungeon each.", CAP)
	local o = others(at)
	if #o > 0 then
		tip[#tip + 1] = "Your other characters this hour:"
		for _, l in ipairs(o) do tip[#tip + 1] = "  " .. l end
		tip[#tip + 1] = "It's not known yet if the limit counts each character or your whole account."
	end
	return tip
end

-- the guide box's row: from the WARN_AT'th entry in one dungeon, or when the game has said too many this hour.
-- { text, plain, tip, full } or nil
function ns.DungeonEntriesRow(at)
	at = at or now()
	local g, list, c = busiest(at)
	local hit
	for _, s in ipairs(c and c.hit or {}) do
		local t = parse(s)
		if t and at - t < WINDOW then hit = t end
	end
	local n = list and #list or 0
	if n < WARN_AT and not hit then return nil end
	local plain
	if n >= WARN_AT and n < CAP and not hit then   -- (not "next free": one still is)
		plain = string.format("%s: %d of %d entries, %d left", g, n, CAP, CAP - n)
	elseif n >= WARN_AT then
		plain = string.format("%s: %d of %d entries, next free in %d min", g, n, CAP, minsTo(freeing(list), at))
	else   -- (the game said so before Goldfang counted that many: per account, or entries it didn't see. Your oldest
		-- entry this hour frees first, if any)
		local first = hit
		for _, l in pairs(byDungeon(c, at)) do first = math.min(first, l[1]) end
		plain = string.format("Dungeons: the game says too many, try again in %d min", minsTo(first, at))
	end
	local full = n >= CAP or hit ~= nil
	return { text = (full and "|cffe06060" or "|cffffd200") .. plain .. "|r", plain = plain, tip = ns.DungeonEntriesTip(at),
		full = full, dungeon = g }
end

-- entries left in a dungeon this hour (the gold plan: a pickpocket lap needs one)
-- (id: the game's instance id, for clients in other languages, whose names Goldfang learns as you go in)
function ns.DungeonEntriesLeft(name, at, id)
	at = at or now()
	local known = id and ns.db and type(ns.db.instIds) == "table" and ns.db.instIds[id]
	local l = byDungeon(store(), at)[known or groupOf(name, id) or ""]
	return CAP - (l and #l or 0)
end

-- Details > Gold: this hour's entries, any character's
function ns.DungeonEntryItems(items)
	local at = now()
	local per, o = byDungeon(store(), at), others(at)
	if not next(per) and #o == 0 then return end
	items[#items + 1] = { header = "Dungeon entries", note = string.format("%d per dungeon per hour", CAP) }
	local names = {}
	for g in pairs(per) do names[#names + 1] = g end
	table.sort(names)
	local tip = ns.DungeonEntriesTip(at)
	table.remove(tip, 1)
	tip = table.concat(tip, "\n")
	for _, g in ipairs(names) do
		local l = per[g]
		items[#items + 1] = { title = string.format("%s: %d of %d this hour", g, #l, CAP),
			sub = string.format("next free at %s, in %d min", clock(freeing(l) + WINDOW), minsTo(freeing(l), at)),
			pill = #l >= CAP and "full" or nil, pillStyle = "warn", tip = tip, tipTitle = "Dungeon entries this hour" }
	end
	for _, l in ipairs(o) do items[#items + 1] = { title = l, sub = "another character, this hour", dim = true } end
end

-- /gf check: can Goldfang tell a dungeon here, and what it's counted. ok, text
function ns.DungeonEntriesCheck()
	if not GetInstanceInfo then return false, "can't detect dungeons on this client" end
	local at = now()
	local parts = {}
	for g, l in pairs(byDungeon(store(), at)) do parts[#parts + 1] = g .. " " .. #l end
	table.sort(parts)
	local g, _, id = here()
	local s = (#parts > 0 and (table.concat(parts, ", ") .. " this hour") or "none this hour")
		.. string.format(" (limit %d per dungeon per hour)", CAP)
	if g then s = s .. "; here: " .. g .. ", instance id " .. (id and tostring(id) or "not given") end
	if ns.instIdsSeen then s = s .. "; run ids " .. ns.instIdsSeen end
	return true, s
end
