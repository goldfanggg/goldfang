-- Goldfang Guide: two watches: the items the route's quests will want soon (kept out of the bag cleanup, the vendor
-- and AH lists), and a quest giver who isn't there (their quests set aside a while: GuideOrder.lua's GuideClockFirst
-- reads it). Split from Guide.lua 2026-12-05 (GuideRoute.lua says how); its frame is made after Guide.lua's, as
-- before (both have the quest accepted event: the guide's own marks first)
local _, ns = ...
local GS = ns.GuideShared
-- (GuideRoute.lua's)
local parse = GS.parse

-- the items the route's quests will want soon: each quest on your route not done yet that you can take within SOON_LEVELS
-- of your level, its objective items and the items it needs first (2026-12-05 in game, the owner: the guide sent him to
-- hunt a Blood Shard after the bag cleanup had him vendor every one he'd collected: "if there's a quest item that I need
-- soon I shouldn't be vendoring them"). Kept a minute, or until your level changes
do
local SOON_LEVELS = 4
local soon, soonLvl, soonDirty = nil, nil, true
-- (the route's quests that want items, once per route, as flat arrays of numbers: wq the quest, the level it's open at
-- and where its items start in wit, packed; a table per quest cost ~160 KB, 2026-12-05, the memory check)
local wq, wit, wantsS
local LVL, AT = 128, 8192
local function want(n)   -- quest, level, its first and last item in wit
	local v = wq[n]
	local at = v % AT
	v = (v - at) / AT
	local nx = wq[n + 1]
	return (v - v % LVL) / LVL, v % LVL, at, (nx and nx % AT or #wit + 1) - 1
end
do
	local f = CreateFrame("Frame")
	pcall(f.RegisterEvent, f, "QUEST_TURNED_IN")
	f:SetScript("OnEvent", function() soonDirty = true end)
end
function ns.GuideSoonItems()
	local level = UnitLevel and UnitLevel("player") or 1
	local S = parse()
	if soon and soonLvl == level and not soonDirty and wantsS == S then return soon end
	if wantsS ~= S then
		wq, wit, wantsS = {}, {}, S
		local seen = {}
		for i = 1, (S and S.n or 0) do
			local q = math.floor(S.kq[i] / 8192)
			if not seen[q] then
				seen[q] = true
				local Q = ns.Quest(q)
				local o, nd = Q and Q.obj and Q.obj[3], Q and Q.need
				if (o and #o > 0) or (nd and #nd > 0) then
					wq[#wq + 1] = (q * LVL + math.min(Q.req or 1, LVL - 1)) * AT + #wit + 1
					for _, iid in ipairs(o or {}) do wit[#wit + 1] = iid end
					for _, iid in ipairs(nd or {}) do wit[#wit + 1] = iid end
				end
			end
		end
		-- (each at its own size, ns.FitArray: 471 quests and 619 items had room for 512 and 1,024; 2026-12-14 memory pass)
		wq, wit = ns.FitArray(wq), ns.FitArray(wit)
	end
	soon, soonLvl, soonDirty = {}, level, false
	for n = 1, #wq do
		local q, lvl, from, last = want(n)
		if lvl <= level + SOON_LEVELS and not (ns.QuestDone and ns.QuestDone(q)) then
			-- (item -> the first quest that wants it, as its place in wq; minus that when more than one does)
			for k = from, last do
				local v = soon[wit[k]]
				soon[wit[k]] = not v and n or math.abs(v) ~= n and -math.abs(v) or v
			end
		end
	end
	return soon
end
-- ...and which quests those are for one item (Bags.lua's ns.QuestKeep)
function ns.GuideSoonFor(item)
	local out = {}
	local first = ns.GuideSoonItems()[item]
	if not first then return out end
	if first > 0 then out[1] = (want(first)) return out end   -- (one quest, the most of them: no look through the route)
	for n = -first, #wq do
		local q, lvl, from, last = want(n)
		if lvl <= soonLvl + SOON_LEVELS and not (ns.QuestDone and ns.QuestDone(q)) then
			for k = from, last do
				if wit[k] == item then out[#out + 1] = q; break end
			end
		end
	end
	return out
end
end

-- ---------------------------------------------------------------- a quest giver who isn't there
-- 2026-12-05 in game, the owner, at Gilthares Firebough's spot with Gilthares gone: "I meant generally, if the pickup isn't
-- here it's not worth waiting for". An addon can't see who's standing by you, so: the step is a quest to take from an
-- NPC, you've been within GIVER_NEAR yards of where they stand for GIVER_WAIT seconds and haven't talked to them (the
-- game shows Goldfang every talk: gossip, a quest's text, a greeting) nor taken the quest. Then they're taken to be away
-- (dead, gone on a walk, an escort out with someone): their quests are set aside GIVER_AWAY seconds (GIVER_AWAY_ESCORT
-- for an escort's: a long respawn), said once, and come back after. Talking to them brings them back at once
-- (2026-12-26 in game, the owner with Cork Gizelton targeted: "this came up but it wasnt true, he is there, just doesn't
-- offer a quest", and with no quest to give he opens no window, so no talk is seen. So: one you've had targeted or under
-- the mouse there is said to be here and not offering. One whose window lists no quest: ns.GuideNotOffered, QuestDB.lua)
do
-- (one table for all of it: Guide.lua's main chunk was at Lua 5.1's 200 locals)
local G = { NEAR = 25, WAIT = 45, AWAY = 600, AWAY_ESCORT = 1800, SEEN_KEEP = 300, away = {}, seen = {}, tick = 0 }
function ns.GiverAway(npc)
	local u = npc and G.away[npc]
	return u ~= nil and (time and time() or 0) < u
end
function ns.GiverAwayAny() return next(G.away) ~= nil end
function ns.GiverCheck(now)
	now = now or (GetTime and GetTime() or 0)
	local st = ns.GuideOn and ns.GuideOn() and ns.GuideStepsCached and ns.GuideStepsCached(1)[1]
	local w = st and not st.special and st.st and st.st.k == "a" and st.where
	local npc = w and w.npc and w.whoId
	local y = npc and ns.ArrowBearing and ns.ArrowBearing(w)
	if not (y and y <= G.NEAR) or (G.seen[npc] and now - G.seen[npc] < G.SEEN_KEEP) then G.watch = nil; return end
	if not G.watch or G.watch.npc ~= npc then G.watch = { npc = npc, since = now } end
	if ns.UnitNpcID("target") == npc or ns.UnitNpcID("mouseover") == npc then G.watch.here = true end
	if now - G.watch.since < G.WAIT then return end
	local here = G.watch.here
	local escort = false
	for _, q in ipairs(st.quests or { st.st.q }) do
		local Q = ns.Quest(q)
		if Q and Q.escort then escort = true end
	end
	local secs = escort and G.AWAY_ESCORT or G.AWAY
	G.away[npc] = (time and time() or 0) + secs
	G.watch = nil
	if ns.Print and here then
		ns.Print(string.format("Guide: %s is here but isn't offering a quest right now, so their quests are set aside for %d minutes.",
			w.who or "the quest giver", secs / 60))
	elseif ns.Print then
		ns.Print(string.format("Guide: %s doesn't seem to be here, so their quests are set aside for %d minutes%s. Talk to them to bring them back.",
			w.who or "the quest giver", secs / 60, escort and " (an escort's NPC takes a long while to come back)" or ""))
	end
	ns.GuideRedo()   -- (a frame at a time, the steps on show meanwhile: Guide.lua)
end
G.frame = CreateFrame("Frame")
G.reg = function() for _, e in ipairs({ "GOSSIP_SHOW", "QUEST_DETAIL", "QUEST_GREETING", "QUEST_PROGRESS", "QUEST_ACCEPTED" }) do
	pcall(G.frame.RegisterEvent, G.frame, e) end end
G.reg()
G.frame:SetScript("OnEvent", function()
	local g = UnitGUID and UnitGUID("npc")
	local npc = type(g) == "string" and not (issecretvalue and issecretvalue(g)) and tonumber(g:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
	if npc then
		G.seen[npc] = GetTime and GetTime() or 0
		if G.away[npc] then G.away[npc] = nil; ns.GuideRedo() end
	end
	G.watch = nil
end)
G.frame:SetScript("OnUpdate", function(_, dt)
	G.tick = G.tick + (dt or 0)
	if G.tick < 1 then return end
	G.tick = 0
	pcall(ns.GiverCheck)
end)
end
