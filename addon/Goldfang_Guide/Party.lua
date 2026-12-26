-- Party sync (release plan 8c, 2026-11-17, the owner: "I use that with my fiance"): in a group, Goldfang tells the
-- party's Goldfang your guide step, level and quest log (quest IDs, done or not) over the game's own addon messages, and
-- shows theirs: who's on what, and on your step who still needs the quest or is still on it. Nothing leaves the game;
-- only your group gets it. Settings > Party sync turns it off.
local _, ns = ...

local PREFIX = "Goldfang"
local SEND_GAP = 3   -- seconds: at most one update this often
ns.party = {}        -- [name] = { k, q, level, title, log = {[quest] = complete}, at }

local function on() return ns.db and ns.db.settings.partySync ~= false end
local grouped = ns.Grouped   -- (guarded: a secret answer is no group; 2026-12-08)
local short = ns.ShortName   -- (Core.lua)

pcall(function() if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then C_ChatInfo.RegisterAddonMessagePrefix(PREFIX) end end)

-- text cut to n bytes without splitting a letter (a UTF-8 character's bytes kept whole)
local function cut(s, n)
	if #s <= n then return s end
	s = s:sub(1, n)
	local lead = s:find("[\192-\255][\128-\191]*$")   -- (the last character, if it's a multi-byte one)
	if lead then
		local b = s:byte(lead)
		local need = b >= 240 and 4 or b >= 224 and 3 or 2
		if #s - lead + 1 < need then s = s:sub(1, lead - 1) end
	end
	return s
end
ns.PartyCut = cut   -- (tests)

-- what another player sent, made safe to show: no escape codes (|c colours, |T pictures, |H links), no control
-- characters, 80 bytes at most (2026-11-29, the security pass: a party member's edited Goldfang could draw a picture
-- over your screen or fake lines in your Next box)
local function clean(s)
	s = tostring(s or ""):gsub("%c", " "):gsub("|", "/")
	return cut(s, 80)
end

local MAX_MSG = 250   -- bytes: the game takes 255 a message
local ROOM_FOR_ONE = 9   -- bytes: ",1234567c", the longest one more quest takes
-- "G1|k|quest|level|id,idc,...|title", within MAX_MSG: quests still open first, then done ones, as many as fit
-- (2026-11-29, the security pass: with Forever's 40-quest log the message grew past 255 and the game dropped it
-- silently, so the party stopped hearing from you past ~28 quests)
local function message()
	local cur = ns.GuidePlan and ns.GuidePlan().steps[1]   -- (the plan as it is, never a pass of its own: 2026-12-18's Details > Speed, a whole pass in one frame)
	local title = clean(cur and cur.title)
	local head = string.format("G1|%s|%d|%d|", cur and cur.st.k or "", cur and cur.st.q or 0, UnitLevel and UnitLevel("player") or 0)
	local open, done = {}, {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		if e.complete then done[#done + 1] = e.id .. "c" else open[#open + 1] = tostring(e.id) end
	end
	local room = MAX_MSG - #head - 1 - #title
	local log, used = {}, 0
	for _, list in ipairs({ open, done }) do
		for _, x in ipairs(list) do
			if used + #x + (used > 0 and 1 or 0) > room then break end
			used = used + #x + (used > 0 and 1 or 0)
			log[#log + 1] = x
		end
	end
	return head .. table.concat(log, ",") .. "|" .. title
end
ns.PartyMessage = message   -- (tests)

local due = nil
function ns.PartySend(now)
	if not (on() and grouped()) then return end
	if now then
		due = nil
		-- (no plan yet, the guide's pass still on its way: a moment on, not "no step" to your party)
		if ns.GuideOn and ns.GuideOn() and ns.GuidePlan and not ns.GuidePlan().steps[1] then
			due = (GetTime and GetTime() or 0) + SEND_GAP
			return
		end
		local send = C_ChatInfo and C_ChatInfo.SendAddonMessage
		if send then pcall(send, PREFIX, message(), "PARTY") end
	else
		due = due or ((GetTime and GetTime() or 0) + SEND_GAP)
	end
end

local refreshDue = false
function ns.PartyReceive(prefix, msg, channel, sender)
	if prefix ~= PREFIX or type(msg) ~= "string" then return end
	if not on() then return end   -- (off: nothing taken in either, the 2026-12-08 review)
	local who = short(sender)
	if not who or ns.IsMe(who) then return end   -- (your own, come back: Core.lua)
	-- (2026-11-22, checking the party route sync: a whisper from anyone was taken as a party member's step) your group's
	-- own channel only: what comes on it is from your group. Not UnitInParty(sender) as well (2026-11-22, reviewing the
	-- learning): nobody knows how Forever writes the sender's name here (names have surnames: ns.PlayerName), and a
	-- name it didn't know would have thrown away every real message without a word.
	if channel ~= "PARTY" then return end
	if #msg > 255 then return end
	local k, q, level, rawlog, title = msg:match("^G1|(%a*)|(%d+)|(%d+)|([%dc,]*)|(.*)$")
	if not k or #k > 8 then return end
	local now = GetTime and GetTime() or 0
	local old = ns.party[who]
	if old and old.raw == msg then old.at = now; return end   -- (the same again: nothing to redo)
	-- (what's in it kept in range: a level 1-60, quest ids of up to 7 digits, 60 quests)
	local log, n = {}, 0
	for id, c in rawlog:gmatch("(%d+)(c?)") do
		local qid = tonumber(id)
		if qid and qid > 0 and qid < 10000000 and n < 60 then log[qid] = c == "c"; n = n + 1 end
	end
	q, level = tonumber(q) or 0, tonumber(level) or 0
	if q >= 10000000 then q = 0 end
	level = math.max(0, math.min(60, level))
	-- (a message with no room for one more quest may have been cut short, message() above: a quest not in it may be in
	-- their log all the same. Told by its length, so it holds for every version's messages. 2026-12-22, the product review)
	local full = #msg > MAX_MSG - ROOM_FOR_ONE
	ns.party[who] = { k = k, q = q, level = level, title = clean(title), log = log, at = now, raw = msg, full = full or nil }
	-- (redrawn at most once a second, however many messages come: a burst from the party is one redraw)
	if not refreshDue then
		refreshDue = true
		local function redraw()
			refreshDue = false
			-- (a frame at a time, the steps on show meanwhile, the Next box redrawn at its end: Guide.lua's GuideRedo)
			if ns.GuideRedo then ns.GuideRedo() elseif ns.RefreshTracker then ns.RefreshTracker() end
		end
		if C_Timer and C_Timer.After then C_Timer.After(1, redraw) else redraw() end
	end
end

-- your step and the group: who still needs the quest, or is still on it (nil when everyone's with you). does: a stop
-- at one NPC's accepts and hand-ins (Guide.lua, 2026-11-25), each of its hand-ins counted
function ns.PartyNote(st, does)
	if not (on() and grouped() and st and st.q and st.q > 0) then return nil end
	local need, busy = {}, {}
	for who, p in pairs(ns.party) do
		local isBusy = false
		for _, s in ipairs(does or { st }) do
			local has, done = p.log[s.q] ~= nil, p.log[s.q]
			if s.k == "c" and not has and not p.full then need[#need + 1] = who end
			if s.k == "t" and has and not done then isBusy = true end
		end
		if isBusy then busy[#busy + 1] = who end
	end
	if #need > 0 then return table.concat(need, ", ") .. " hasn't got it: share it (quest log > Share)" end
	if #busy > 0 then return table.concat(busy, ", ") .. " is still on it" end
end

-- the Next box's lines: "Ayla (24): Accept Pacify the Centaur"
function ns.PartyLines()
	if not (on() and grouped()) then return nil end
	local out = {}
	for who, p in pairs(ns.party) do
		out[#out + 1] = string.format("%s (%d): %s", who, p.level or 0, p.title ~= "" and p.title or "no guide step")
	end
	table.sort(out)
	return #out > 0 and out or nil
end

-- the group changed: out of it, everyone's forgotten; in it, whoever isn't in it now. By first name (before a space
-- or a "-"), the party's own UnitName against the name their message came with (2026-11-22, reviewing the learning:
-- UnitInParty(name) has the same unknown name format as above, and without it everyone was forgotten). Without the
-- game's group calls (the tests' mock), nothing's forgotten.
local function first(name) return type(name) == "string" and name:match("^([^%s%-]+)") or nil end
local function forget()
	if not (IsInGroup and UnitName) then return end
	local g = IsInGroup()
	if ns.Secret(g) then return end   -- (the game won't say: nothing's forgotten; 2026-12-08)
	if not g then for who in pairs(ns.party) do ns.party[who] = nil end return end
	local here = {}
	for i = 1, 4 do
		local n = first((UnitName("party" .. i)))
		if n then here[n] = true end
	end
	for who in pairs(ns.party) do
		if not here[first(who) or ""] then ns.party[who] = nil end
	end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "CHAT_MSG_ADDON", "GROUP_ROSTER_UPDATE", "QUEST_LOG_UPDATE", "PLAYER_LEVEL_UP" }) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function(_, event, ...)
	if not ns.db then return end
	if event == "CHAT_MSG_ADDON" then return ns.PartyReceive(...) end
	if event == "GROUP_ROSTER_UPDATE" then forget() end   -- someone left: forget them; someone joined: tell them where you are
	ns.PartySend()
end)
f:SetScript("OnUpdate", function()
	if due and (GetTime and GetTime() or 0) >= due then ns.PartySend(true) end
end)
