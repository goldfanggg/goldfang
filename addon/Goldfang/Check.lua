-- /gf check (2026-11-15): does each Goldfang feature have what it needs on this client, right now? The game
-- functions it calls, the data files and how old they are, and other addons that would double it up. Prints one line
-- per check in chat: ok, worth a look, or missing. Read-only: it only looks.
local addonName, ns = ...

local OK, WARN, BAD = "|cff5fbf5f+|r", "|cffffd200!|r", "|cffe06060x|r"

local function has(t, ...)
	for _, k in ipairs({ ... }) do
		if type(t) ~= "table" or t[k] == nil then return false end
		t = t[k]
	end
	return true
end
local function loaded(name)
	local f = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
	return f and f(name) and true or false
end
local function age(at)
	if not at then return nil end
	-- 2026-11-22: kept at 0: a PC clock behind the data's timestamp printed "-3 min old"
	local h = math.max(0, (time() - at) / 3600)
	if h < 1 / 60 then return "just now" end
	return h < 1 and string.format("%d min old", math.floor(h * 60)) or string.format("%.0f h old", h)
end

-- {status = OK/WARN/BAD, what, detail}
function ns.SelfCheck()
	local out = {}
	local function add(st, what, detail) out[#out + 1] = { st = st, what = what, detail = detail } end

	-- data files
	local d = ns.data
	if not d then add(BAD, "Companion data", "none yet: Goldfang works on its own; the Goldfang companion adds your plan")
	else add(((time() - (d.generated or 0)) > 3 * 3600) and WARN or OK, "Companion data", age(d.generated)) end
	local np = 0
	for _ in ns.Rows(ns.prices) do np = np + 1 end
	-- (whose auction house: 2026-11-27, each ruleset has its own; Pack.lua's ns.RulesetSet picked these)
	local rsNow = ns.Ruleset and ns.Ruleset() or "Normal"
	local whose = ""
	if rsNow ~= "Normal" then
		if ns.dataRuleset ~= rsNow then   -- (an older Data.lua of the Normal ruleset's alone, or none of this one's)
			whose = np > 0 and ", the Normal ruleset's: this one's come with the companion's next run"
				or ": none for this ruleset yet (the companion makes them after its next run)"
		elseif ns.pricesHouse then
			whose = ", this ruleset's auction house"
		else
			whose = ", the region's: open the auction house so Goldfang can tell which one is this ruleset's"
		end
	end
	add(np > 0 and (whose == "" or ns.pricesHouse) and OK or WARN, "Prices", np > 0 and (np .. " items, " .. (age(ns.pricesAt) or "?") .. whose)
		or ("empty: tooltips fall back to the plan's items" .. whose))
	local nq = 0
	for _ in ns.Rows(ns.qdb and ns.qdb.quests) do nq = nq + 1 end
	add(nq > 0 and OK or WARN, "Quest database", nq > 0 and (nq .. " quests, " .. (age(ns.qdbAt) or "?")) or "empty: reinstall Goldfang (the Quests tab, tracker and pins need this file)")
	local st = ns.status
	if st and st.problems and #st.problems > 0 then add(BAD, "Companion", st.problems[1]) end
	-- the ruleset you're on (2026-11-27: each is its own world, ns.Ruleset): only its characters are listed or used
	do
		local rs, mode = ns.Ruleset and ns.Ruleset(), ns.GameModeID and ns.GameModeID()
		local names = { RPPvP = "RP-PvP" }
		add(rs and OK or WARN, "Ruleset", rs and ((names[rs] or rs) .. (mode and (" (game mode " .. mode .. ")") or "")
			.. ": only this ruleset's characters for mail, gold, the goal and the bank")
			or "the game doesn't say: counted as Normal")
	end
	-- (2026-12-01, the play session: an error from before a restart kept the line red, with nothing to say it was old.
	-- Now this session's first; an earlier one says when, and a missing file says a restart clears it)
	local errs = ns.RecentErrors and ns.RecentErrors() or {}
	local now = ns.ErrorsThisSession and ns.ErrorsThisSession() or {}
	if #errs == 0 then
		add(OK, "Goldfang errors", "none today")
	elseif #now > 0 then
		local e = now[#now]
		add(BAD, "Goldfang errors", #now .. " since you logged in" .. (#errs > #now and (", " .. (#errs - #now) .. " earlier today") or "")
			.. ": " .. (e.m or "") .. ((e.n or 1) > 1 and (" (x" .. e.n .. ")") or ""))
	else
		local e = errs[#errs]
		local m = e.m or ""
		local file = m:find("%.xml") or m:lower():find("couldn't open") or not m:find(":%d+:")
		add(WARN, "Goldfang errors", #errs .. " earlier today (last at " .. date("%H:%M", e.t or 0) .. "), none since you logged in: "
			.. m .. (file and " (after an update, a full restart of the game clears a missing-file one)" or ""))
	end

	-- other addons
	if loaded("Ledgerwright") then add(BAD, "Ledgerwright", "still on: untick it (AddOns, All characters), or everything counts twice") end
	if loaded("Questie") then
		local s = ns.db and ns.db.settings or {}
		if s.questTracker ~= false or s.mapPins ~= false then
			add(WARN, "Quest addon", "another quest addon is on too: turn off its tracker and map icons, or Goldfang's (" .. ns.SettingPath("display") .. "), so you don't get two of each")
		end
	end
	-- the AH price scan (Scan.lua): one-call full dump if this client has it, else page by page
	-- the levelling guide: on with its step, or why it's off (2026-11-16: on a bank character it was just missing)
	do
		local me = ns.PlayerName and ns.PlayerName()
		local why = not ns.HasGuide and "Goldfang Guide isn't loaded: tick it in the AddOns list to use the levelling guide"
			or (ns.db and ns.db.settings.guide == false) and ("off (" .. ns.SettingPath("guide", "Levelling guide") .. " or /gf guide)")
			or (ns.IsBank and me and ns.IsBank(me)) and "off on a bank character (it doesn't level)"
			-- 2026-11-22: as ns.GuideOn: the Completionist route carries on at 60 (it said "off at level 60" there), and
			-- since 2026-11-25 Mount money on either route
			or ((UnitLevel and UnitLevel("player") or 1) >= 60 and not (ns.GuidePath and ns.GuidePath() == "all")
				and not (ns.MountMoney and ns.MountMoney())
				and not (ns.EventPlanned and ns.EventPlanned()))
				and "off at level 60 (it carries on with the Completionist route, /gf path completionist, or Mount money, /gf money on)"
			or not (ns.qdb and ns.qdb.steps and next(ns.qdb.steps)) and "no steps in the quest database: reinstall Goldfang"
		-- 2026-11-22: the quest data has both factions now (it was the account's only); one missing its steps is an old
		-- or broken file, not something to wait for (it said "nothing to do at your level here")
		if not why then
			local f = UnitFactionGroup and UnitFactionGroup("player")
			if (f == "Alliance" or f == "Horde") and not ns.qdb.steps[f == "Alliance" and "A" or "H"] then
				why = "no " .. f .. " steps in the quest database: reinstall Goldfang, or let the companion run once"
			end
		end
		local cur = not why and ns.GuideSteps and ns.GuideSteps(1)[1]
		add((why and ns.HasGuide) and WARN or OK, "Levelling guide", why or (cur and ("on: " .. (cur.title or "")) or "on: nothing to do at your level here"))
	end
	add(OK, "AH scan", (ns.ScanCanReplicate and ns.ScanCanReplicate()) and "full dump available (C_AuctionHouse.ReplicateItems)"
		or "page by page (no full dump on this client)")

	-- what each feature calls
	local AH = C_AuctionHouse
	add((has(AH, "ConfirmCommoditiesPurchase") and has(AH, "PlaceBid") and hooksecurefunc) and OK or BAD, "Accounting",
		"purchase hooks " .. ((has(AH, "ConfirmCommoditiesPurchase") and has(AH, "PlaceBid")) and "available" or "missing"))
	local mailOk = TakeInboxMoney and SendMail and ClickSendMailItemButton and GetInboxHeaderInfo
	add(mailOk and ((AutoLootMailItem and has(C_Mail, "IsCommandPending")) and OK or WARN) or BAD, "Mail panel",
		mailOk and ((AutoLootMailItem and "takes whole mails" or "takes one item per click (no AutoLootMailItem)")
			.. (has(C_Mail, "IsCommandPending") and "" or "; can't tell when the mailbox is busy")) or "mail functions missing")
	local modern = has(C_QuestLog, "GetInfo") and has(C_QuestLog, "GetQuestObjectives")
	local classic = GetQuestLogTitle and GetQuestLogLeaderBoard
	add((modern or classic) and OK or BAD, "Quest log", modern and "C_QuestLog" or classic and "classic quest log" or "can't read the quest log")
	add(has(C_QuestLog, "IsQuestFlaggedCompleted") and OK or WARN, "Done quests",
		has(C_QuestLog, "IsQuestFlaggedCompleted") and "known" or "can't tell which quests you've done: they'll show as available")
	local canvas = has(WorldMapFrame, "ScrollContainer", "Child")
	add(canvas and OK or BAD, "Map pins", canvas and "world map canvas found" or "the world map has no canvas Goldfang knows")
	local mm = has(C_Map, "GetBestMapForUnit") and has(C_Map, "GetPlayerMapPosition") and has(C_Map, "GetWorldPosFromMapPos")
	add(mm and (has(C_Minimap, "GetViewRadius") and OK or WARN) or BAD, "Minimap pins",
		mm and (has(C_Minimap, "GetViewRadius") and "positions and view radius available" or "no view radius: using the classic zoom sizes")
			or "can't place pins: map position functions missing")
	if mm then
		local mapID = C_Map.GetBestMapForUnit("player")
		local any = false
		for _, m in pairs(ns.qdb and ns.qdb.maps or {}) do if m == mapID then any = true; break end end
		local pos = mapID and C_Map.GetPlayerMapPosition(mapID, "player")
		add((any and pos) and OK or WARN, "Pins here", (any and pos) and ("this zone (map " .. tostring(mapID) .. ") has pins")
			or (not pos and "no position here (instance or city?)" or ("no quest data for map " .. tostring(mapID))))
	end
	-- 2026-11-30, for the play test: the game's language, which profession window's tooltips have fired, and how party
	-- messages name their sender (its shape only, never a name: /gf check goes into bug reports)
	do
		local loc = GetLocale and GetLocale() or "?"
		add(OK, "Game language", loc .. ((loc == "enUS" or loc == "enGB") and "" or ": quest objectives matched by their order and type"))
		local ch = ns.craftHooks
		if ch then
			local on, fired = {}, {}
			for k in pairs(ch.on) do on[#on + 1] = k end
			for k in pairs(ch.fired) do fired[#fired + 1] = k end
			table.sort(on); table.sort(fired)
			add(#on > 0 and OK or WARN, "Recipe tooltips", #on == 0 and "no profession tooltip hooks on this client"
				or ((#fired > 0 and ("fired: " .. table.concat(fired, ", ")) or "not used yet: open a profession and hover a recipe")
				.. " (hooks: " .. table.concat(on, ", ") .. ")"))
		end
		local rs = ns.raceSeen
		if rs and rs.n > 0 then
			add(OK, "Gold race", rs.n .. " party messages; sender has a realm: " .. (rs.realm and "yes" or "no")
				.. ", a space: " .. (rs.space and "yes" or "no") .. "; " .. rs.own .. " were yours (left out)")
		end
	end
	add((TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall) and OK or BAD, "Tooltips",
		(TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall) and "item tooltip hook available" or "can't add tooltip lines")
	return out
end

function ns.PrintSelfCheck()
	local list = ns.SelfCheck()
	local bad, warn = 0, 0
	-- (the version heads the list: bug reports quote it; 2026-11-28, for the beta testers)
	local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
	local v = meta and meta(addonName, "Version")
	ns.Print(v and ("check, version " .. v .. ":") or "check:")
	for _, c in ipairs(list) do
		if c.st == BAD then bad = bad + 1 elseif c.st == WARN then warn = warn + 1 end
		DEFAULT_CHAT_FRAME:AddMessage(string.format("  %s %s: %s", c.st, c.what, c.detail or ""))
	end
	ns.Print(string.format("%d ok, %d worth a look, %d missing", #list - bad - warn, warn, bad))
end
