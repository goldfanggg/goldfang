-- Details > Quests: the quests you can take, the search, and one quest's detail (who gives it, what it asks and where).
-- Compiled when it's first opened (ns.LaterFile): 2026-12-27, the memory budget; it was in QuestDB.lua
local _, core = ...
core.LaterFile("QuestPage", "QuestItems QuestDetail GiverText", [==[
local _, ns = ...
local GREY, WHITE, GREEN, YELLOW, ORANGE, RED = "|cff8d8b85", "|cffffffff", "|cff5fbf5f", "|cffffd200", "|cffff8040", "|cffe06060"

local function goldPill(q, rate)
	local g = ns.QuestGPX(q)
	if not (g and rate) then return nil end
	if g >= 1.2 * rate then return "good gold", "good" end
	if g < 0.5 * rate then return "low gold", "mute" end
end

local function levelColor(lvl, level)
	if not lvl or not level then return WHITE end
	local d = lvl - level
	return d >= 5 and RED or d >= 3 and ORANGE or d >= -2 and YELLOW or d >= -8 and GREEN or GREY
end

local function questRow(q, level, sub, rate)
	local gold = q.gv or q.money
	if ns.GuideOrder(q.id) then sub = (sub and (sub .. " · ") or "") .. "|cff5fbf5fGoldfang route|r" end
	local pill, style = goldPill(q, rate)
	local gpx = ns.QuestGPX(q)
	return { title = levelColor(q.lvl, level) .. "[" .. (q.lvl or "?") .. "]|r " .. q.name,
		sub = sub, value = gold and gold > 0 and ns.UI.Coin(gold, true) or nil,
		pill = pill or ((q.gx or q.xp) and ((q.gx or q.xp) .. " xp") or nil), pillStyle = style or "mute",
		icon = "Interface\\GossipFrame\\AvailableQuestIcon",
		tip = gpx and string.format("All in: %s for %s XP (%.1f copper per XP%s). Quest gold %s; the rest is rewards at what they sell for and the loot of the mobs it makes you kill.",
			ns.UI.Plain(ns.Money(gold or 0)), q.gx or q.xp or "?", gpx,
			rate and string.format("; your questing makes %.1f", rate) or "", ns.UI.Plain(ns.Money(q.money or 0))) or nil,
		onClick = function() ns.questPick = q.id; ns.RefreshPlan() end }
end

-- the quest lists as a table (2026-12-10, docs/ui-review-plan.md step 2: a row each packed level, giver, coordinates,
-- xp and gold into one line): level, quest, from or where, XP, gold, and whether Goldfang's route takes it. A click
-- opens its detail, as the rows did; a header click sorts
local QUEST_COLS = { { label = "Lvl", w = 1, right = true }, { label = "Quest", w = 6 }, { label = "From", w = 6 },
	{ label = "Kills", w = 1.5, right = true }, { label = "XP", w = 2, right = true }, { label = "Gold", w = 3, right = true }, { label = "Route", w = 2 } }
local function questTableRow(q, level, where, rate)
	local r = questRow(q, level, where, rate)
	local gold = q.gv or q.money
	local order = ns.GuideOrder(q.id)
	local pill = goldPill(q, rate)
	local tip = { q.name }
	if r.tip then tip[#tip + 1] = r.tip end
	local kills = ns.QuestKills(q)
	if kills then tip[#tip + 1] = string.format("About %d kills, going by what drops. The XP and gold here count them; handing it in is %d XP.", kills, q.xp) end
	if pill then tip[#tip + 1] = "This one: " .. pill end
	tip[#tip + 1] = "Click: who gives it, what it asks and where."
	return { cells = { levelColor(q.lvl, level) .. (q.lvl or "?") .. "|r", q.name, ns.UI.Plain(where or ""), kills and ("~" .. kills) or "", tostring(q.gx or q.xp or ""),
			(gold and gold > 0) and ns.UI.Coin(gold, true) or "", order and "|cff5fbf5fin route|r" or "" },
		sort = { q.lvl or 0, q.name or "", ns.UI.Plain(where or ""), kills or 0, q.gx or q.xp or 0, gold or 0, order or math.huge },
		tip = tip,
		onClick = r.onClick }
end
local function questTable(rows, from)
	local cols = {}
	for i, c in ipairs(QUEST_COLS) do cols[i] = c end
	cols[3] = { label = from or "From", w = 6 }
	return { table = { cols = cols, rows = rows } }
end

-- who gives a quest (or takes it), with where
function ns.GiverText(g)
	if not g then return nil end
	local n = g[1] and g[1][1] and ns.QNpc(g[1][1])
	if n then return n.name .. (ns.QWhere(n) and (" (" .. ns.QWhere(n) .. ")") or "") end
	local o = g[2] and g[2][1] and ns.QObject(g[2][1])
	if o then return o.name .. (ns.QWhere(o) and (" (" .. ns.QWhere(o) .. ")") or "") end
	local i = g[3] and g[3][1]
	if i then return (ns.QItem(i) and ns.QItem(i).name or ns.ItemName(i)) .. " (an item)" end
end

local giverText = ns.GiverText

-- the detail of one quest (back: what "< Back" does; the Quests tab's list by default), for Details > Events too
function ns.QuestDetail(items, id, level, back)
	local q = ns.Quest(id)
	if not q then   -- (one Forever has and the data doesn't: said so, with the way back; the page was empty)
		local ok, name = pcall(C_QuestLog and C_QuestLog.GetTitleForQuestID or type, id)
		items[#items + 1] = { header = ok and name ~= "number" and ns.Known(name) or ("Quest " .. tostring(id)) }
		items[#items + 1] = { title = "< Back", icon = "Interface\\Buttons\\UI-SpellbookIcon-PrevPage-Up",
			onClick = back or function() ns.questPick = nil; ns.RefreshPlan() end }
		items[#items + 1] = { text = GREY .. "Goldfang's quest data doesn't have this quest yet. Your quest log has its text.|r" }
		return
	end
	local ev = q.ev and ns.EventName and ns.EventName(q.ev)
	items[#items + 1] = { header = q.name, note = string.format("level %s%s%s%s", q.lvl or "?", q.req and (", from " .. q.req) or "",
		ns.QuestDone(id) and " · done" or ns.QuestInLog(id) and " · in your log" or "", ev and (" · " .. ev .. ": Details > Events") or "") }
	items[#items + 1] = { title = "< Back", icon = "Interface\\Buttons\\UI-SpellbookIcon-PrevPage-Up",
		onClick = back or function() ns.questPick = nil; ns.RefreshPlan() end }
	local start = giverText(q.start)
	if start then items[#items + 1] = { title = "Get it from " .. start, icon = "Interface\\GossipFrame\\AvailableQuestIcon" } end
	local zone = ns.QuestZoneOf(q)
	for _, nid in ipairs(q.obj and q.obj[1] or {}) do
		local n = ns.QNpc(nid)
		if n then
			local c = q.counts and q.counts[nid]
			items[#items + 1] = { title = string.format("Kill %s%s", c and (c .. " x ") or "", n.name),
				sub = string.format("level %s%s · %s", n.min or "?", (n.max and n.max ~= n.min) and ("-" .. n.max) or "", ns.QWhere(n, zone) or "?"),
				icon = "Interface\\Icons\\Ability_Warrior_Cleave" }
		end
	end
	for _, oid in ipairs(q.obj and q.obj[2] or {}) do
		local o = ns.QObject(oid)
		if o then items[#items + 1] = { title = "Use " .. o.name, sub = ns.QWhere(o, zone) or "?", icon = "Interface\\Icons\\INV_Misc_Gear_01" } end
	end
	for _, iid in ipairs(q.obj and q.obj[3] or {}) do
		local it = ns.QItem(iid)
		local c = q.counts and q.counts[iid]
		local from = {}
		for k, nid in ipairs(it and it.npcs or {}) do
			if k > 3 then from[#from + 1] = string.format("%d more", #it.npcs - 3); break end
			local n = ns.QNpc(nid)
			if n then from[#from + 1] = n.name .. (ns.QWhere(n, zone) and (" (" .. ns.QWhere(n, zone) .. ")") or "") end
		end
		for k, oid in ipairs(it and it.objects or {}) do
			if k > 2 then break end
			local o = ns.QObject(oid)
			if o then from[#from + 1] = o.name .. (ns.QWhere(o, zone) and (" (" .. ns.QWhere(o, zone) .. ")") or "") end
		end
		items[#items + 1] = { item = iid, title = string.format("Collect %s%s", c and (c .. " x ") or "", (it and it.name ~= "" and it.name) or ns.ItemName(iid)),
			sub = #from > 0 and ("From " .. table.concat(from, ", ")) or "Where: not in the data", showItem = true }
	end
	local fin = giverText(q.finish)
	if fin then items[#items + 1] = { title = "Hand in to " .. fin, icon = "Interface\\GossipFrame\\ActiveQuestIcon" } end
	if q.money or q.xp then
		items[#items + 1] = { title = "Pays", sub = (q.xp and (ns.Commas(q.xp) .. " XP") or "") .. ((ns.HasCompanion and ns.HasCompanion()) and " (Classic data; your own turn-ins replace it once the companion has seen them)" or " (Classic data)"),
			value = q.money and ns.UI.Coin(q.money, true) or nil, icon = "Interface\\Icons\\INV_Misc_Coin_01" }
	end
	if q.nxt and ns.Quest(q.nxt) then
		items[#items + 1] = questRow(ns.Quest(q.nxt), level, "Next in the chain")
	end
end

-- the Quests tab
function ns.QuestItems(me)
	local items = {}
	if not ns.HasRows((ns.qdb or {}).quests) then
		return { { text = "No quest data yet: reinstall Goldfang (its Quests.lua holds the quest database), then /reload." } }
	end
	local level = UnitLevel("player") or 1
	if ns.questPick then
		ns.QuestDetail(items, ns.questPick, level)
		return items
	end
	items[#items + 1] = { title = ns.questSearch and ("Search: \"" .. ns.questSearch .. "\"") or "Search quests, NPCs and items",
		sub = ns.questSearch and "Click to search again" or "By name or ID", icon = "Interface\\Icons\\INV_Misc_Spyglass_03",
		onClick = function()
			ns.Prompt("Search quests, NPCs and items:", ns.questSearch or "", function(t)
				t = strtrim and strtrim(t or "") or (t or "")
				ns.questSearch = t ~= "" and t or nil
				ns.RefreshPlan()
			end)
		end,
		onRightClick = function() ns.questSearch = nil; ns.RefreshPlan() end, tip = "Right-click to clear the search." }
	if ns.questSearch then
		local r = ns.QuestSearch(ns.questSearch)
		if #r.quests > 0 then
			items[#items + 1] = { header = "Quests" }
			local rows = {}
			for _, id in ipairs(r.quests) do
				local q = ns.Quest(id)
				local ev = q.ev and ns.EventName and ns.EventName(q.ev)
				rows[#rows + 1] = questTableRow(q, level, (ns.ZoneName(ns.QuestZoneOf(q)) or "?") .. (ev and (" · " .. ev) or "")
					.. (ns.QuestDone(id) and " · done" or ""), ns.QuestGoldRate(me))
			end
			items[#items + 1] = questTable(rows, "Where")
		end
		if #r.npcs > 0 then
			items[#items + 1] = { header = "NPCs" }
			for _, id in ipairs(r.npcs) do
				local n = ns.QNpc(id)
				items[#items + 1] = { title = n.name, sub = string.format("level %s · %s", n.min or "?", ns.QWhere(n) or "?"),
					icon = "Interface\\Icons\\INV_Misc_Head_Human_01" }
			end
		end
		if #r.items > 0 then
			items[#items + 1] = { header = "Items" }
			for _, id in ipairs(r.items) do
				local it = ns.QItem(id)
				local who = {}
				for k, nid in ipairs(it.npcs or {}) do
					if k > 3 then break end
					local n = ns.QNpc(nid)
					if n then who[#who + 1] = n.name end
				end
				items[#items + 1] = { item = id, title = it.name ~= "" and it.name or ns.ItemName(id), showItem = true,
					sub = #who > 0 and ("Dropped by " .. table.concat(who, ", ")) or "Not dropped by anything in the data" }
			end
		end
		if #r.quests + #r.npcs + #r.items == 0 then items[#items + 1] = { text = "Nothing matches." } end
		return items
	end
	local zone = ns.CurrentZone() or ""
	local here, other = ns.AvailableQuests(level, zone, true)
	local rate = ns.QuestGoldRate(me)
	-- the most gold first (ns.QuestPays)
	-- or in the guide's route order (Settings: the sort row below), quests the guide skips last
	local guideSort = ns.db and ns.db.settings.questSort == "guide"
	local function byGold(list)
		local out = {}
		for i, q in ipairs(list) do out[i] = q end
		local pays = ns.QuestAllPay(out)
		table.sort(out, function(a, b)
			if guideSort then
				local oa, ob = ns.GuideOrder(a.id) or math.huge, ns.GuideOrder(b.id) or math.huge
				if oa ~= ob then return oa < ob end
			end
			local ga, gb = pays[a], pays[b]
			if ga ~= gb then return ga > gb end
			if (a.lvl or 0) ~= (b.lvl or 0) then return (a.lvl or 0) < (b.lvl or 0) end
			return (a.id or 0) < (b.id or 0)   -- ties in one order, not the data's (2026-11-22)
		end)
		return out
	end
	local gold = ns.QuestAtTop() and "most gold first" or "most gold per XP first"
	local order = guideSort and "Goldfang route order" or gold
	items[#items + 1] = { title = "Sorted: " .. order, sub = "Click for " .. (guideSort and gold or "Goldfang route order"),
		icon = "Interface\\Icons\\INV_Misc_Map_01", onClick = function()
			ns.db.settings.questSort = guideSort and "gold" or "guide"
			ns.RefreshPlan()
		end }
	items[#items + 1] = { header = "Available here", note = (zone ~= "" and (zone .. ", ") or "") .. order }
	if #here == 0 then items[#items + 1] = { text = "Nothing you can pick up in this zone right now." } end
	local rows = {}
	for i, q in ipairs(byGold(here)) do
		if i > 25 then break end
		-- (the zone's in the header: every row's "Kebok (Stranglethorn Vale 27.0,..." was cut before its coordinates.
		-- 2026-12-24, the play review's pictures)
		local from = giverText(q.start) or "?"
		if zone ~= "" then
			local a, b = from:find("(" .. zone .. " ", 1, true)
			if a then from = from:sub(1, a) .. from:sub(b + 1) end
		end
		rows[#rows + 1] = questTableRow(q, level, from, rate)
	end
	if #rows > 0 then items[#items + 1] = questTable(rows, "From") end
	if #other > 0 then
		items[#items + 1] = { header = "Other zones for your level", note = order }
		rows = {}
		for i, q in ipairs(byGold(other)) do
			if i > 20 then break end
			rows[#rows + 1] = questTableRow(q, level, ns.ZoneName(q.where) or "?", rate)
		end
		items[#items + 1] = questTable(rows, "Where")
	end
	return items
end
]==])
