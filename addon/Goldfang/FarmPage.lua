-- Details > Your farming (2026-12-26): what you've looted from each kind of mob, which mobs gave each item, and your farm
-- sessions, a sorted table on the left and what you picked on the right. Compiled when it's first opened (ns.LaterFile)
local _, core = ...
core.LaterFile("FarmPage", "FarmItems", [==[
local _, ns = ...
local UI = ns.UI
local GREY = "|cff8d8b85"
local ROWS = 15
local SIDE = 0.40   -- (the right part's share of the width)
local SIDE_ITEMS = 8
local st = { tab = nil, pick = {}, page = {}, tables = {} }

local function num(v, d) return tonumber(v) or d end
local function money(c) return ns.MoneyShort(math.floor(c or 0)) end
local function mobName(npc)
	return ns.NpcTargetName(npc) or (ns.db.npcNames and ns.db.npcNames[npc]) or ("Mob " .. npc)
end
local function itemName(id) return ns.ItemName(id) or ("item " .. id) end
local function mins(s)
	local m = math.max(1, math.floor(s / 60 + 0.5))
	return m >= 60 and string.format("%dh %02dm", math.floor(m / 60), m % 60) or m .. " min"
end
local function place(npc)
	local q = ns.QNpc and ns.QNpc(npc)
	if not q then return nil end
	local where = ns.QWhere and ns.QWhere(q)
	local lvl = q.min and ("Level " .. q.min .. ((q.max or q.min) > q.min and "-" .. q.max or "")) or nil
	return lvl and where and lvl .. ", " .. where or lvl or where
end
local SURE = { rough = "A rough guess so far: under 20 looted.", fair = "A fair idea: 100 looted and more is solid.",
	solid = "Solid: 100 or more looted." }

local function redo() if ns.RefreshDetails then ns.RefreshDetails() end end

local function newSplit(parent)
	local f = CreateFrame("Frame", nil, parent)
	f.tbl = UI.TableParts.new(f)
	f.side = CreateFrame("Frame", nil, f)
	f.side.bg = f.side:CreateTexture(nil, "BACKGROUND")
	f.side.bg:SetAllPoints()
	f.side.bg:SetColorTexture(1, 1, 1, 0.05)
	f.side.icon = f.side:CreateTexture(nil, "ARTWORK")
	f.side.icon:SetSize(24, 24)
	f.side.icon:SetPoint("TOPLEFT", 10, -10)
	f.side.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
	f.side.title = f.side:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	f.side.title:SetJustifyH("LEFT")
	f.side.title:SetWordWrap(false)
	f.lines = {}
	f.prev = UI.TextButton(f, "< Back")
	f.next = UI.TextButton(f, "More >")
	f.of = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	f.of:SetTextColor(0.62, 0.62, 0.60)
	return f
end
local function layoutSplit(f, d, width, relayout, L)
	local sp = d.split
	local tw = math.floor(width * (1 - SIDE)) - 6
	f.tbl:ClearAllPoints()
	f.tbl:SetPoint("TOPLEFT", 0, 0)
	UI.TableParts.layout(f.tbl, sp, tw, relayout, L)
	f.tbl:Show()
	for i, b in ipairs(f.tbl.trows) do
		if not b.pick then
			b.pick = b:CreateTexture(nil, "BACKGROUND")
			b.pick:SetAllPoints()
			b.pick:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], 0.14)
		end
		b.pick:SetShown(sp.table.rows[i].key == sp.picked)
	end
	local s, side = f.side, sp.side
	local sw = width - tw - 18
	s:ClearAllPoints()
	s:SetPoint("TOPLEFT", tw + 10, 0)
	s.icon:SetShown(side.item ~= nil or side.icon ~= nil)
	if side.item then s.icon:SetTexture(UI.ItemIcon(side.item)) elseif side.icon then s.icon:SetTexture(UI.Icon(side.icon)) end
	s.title:ClearAllPoints()
	s.title:SetPoint("TOPLEFT", (side.item or side.icon) and 42 or 10, -15)
	s.title:SetPoint("RIGHT", s, "RIGHT", -8, 0)
	s.title:SetText(side.title or "")
	s.title:SetTextColor(1, 1, 1)
	local y = 42
	for i, l in ipairs(side.lines) do
		local r = f.lines[i]
		if not r then
			r = { l = s:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall"), r = s:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall") }
			r.l:SetJustifyH("LEFT")
			r.r:SetJustifyH("RIGHT")
			r.r:SetWordWrap(false)
			f.lines[i] = r
		end
		r.l:ClearAllPoints()
		r.r:ClearAllPoints()
		if l.gap then y = y + 6 end
		r.r:SetText(l[2] or "")
		r.r:SetPoint("TOPRIGHT", -10, -y)
		r.r:SetShown(l[2] ~= nil)
		local rw = l[2] and num(r.r:GetStringWidth(), 40) + 8 or 0
		r.l:SetWordWrap(l[2] == nil)
		r.l:SetPoint("TOPLEFT", 10, -y)
		r.l:SetWidth(math.max(40, sw - 20 - rw))
		r.l:SetText(l[1] or "")
		local c = l.head and UI.GOLD or l.dim and { 0.62, 0.62, 0.60 } or { 0.9, 0.9, 0.87 }
		r.l:SetTextColor(c[1], c[2], c[3])
		r.r:SetTextColor(0.9, 0.9, 0.87)
		r.l:Show()
		y = y + math.max(12, l[2] == nil and num(r.l:GetStringHeight(), 12) or 12) + 5
	end
	for i = #side.lines + 1, #f.lines do f.lines[i].l:Hide(); f.lines[i].r:Hide() end
	local th = num(f.tbl:GetHeight(), 0)
	local pages = math.max(1, math.ceil(sp.total / ROWS))
	f.prev:ClearAllPoints()
	f.next:ClearAllPoints()
	f.of:ClearAllPoints()
	f.prev:SetPoint("TOPLEFT", 6, -th - 4)
	f.next:SetPoint("TOPLEFT", sp.page > 1 and 60 or 6, -th - 4)
	f.of:SetPoint("LEFT", sp.page < pages and f.next or f.prev, "RIGHT", 10, 0)
	f.of:SetText(string.format("%d-%d of %d", sp.from, sp.to, sp.total))
	f.prev:SetScript("OnClick", function() sp.go(-1) end)
	f.next:SetScript("OnClick", function() sp.go(1) end)
	f.prev:SetShown(pages > 1 and sp.page > 1)
	f.next:SetShown(pages > 1 and sp.page < pages)
	f.of:SetShown(pages > 1)
	local h = math.max(th + (pages > 1 and 26 or 4), y + 8)
	s:SetSize(sw, h)
	s:Show()
	f:SetSize(width, h)
end
UI.SHAPES[#UI.SHAPES + 1] = { key = "split", new = newSplit, layout = layoutSplit }

-- a table a page of rows at a time, and the picked row's details beside it: `all` rows have key, cells, sort
local function split(tab, cols, all, sideOf)
	local t = st.tables[tab] or { sortBy = #cols, desc = true }
	st.tables[tab] = t
	table.sort(all, function(a, b)
		local ka, kb = a.sort[t.sortBy], b.sort[t.sortBy]
		if ka ~= kb then
			if t.desc then return ka > kb end
			return ka < kb
		end
		return a.key < b.key
	end)
	local pages = math.max(1, math.ceil(#all / ROWS))
	local page = math.min(st.page[tab] or 1, pages)
	local picked
	for _, r in ipairs(all) do if r.key == st.pick[tab] then picked = r.key end end
	picked = picked or all[(page - 1) * ROWS + 1].key
	local rows = {}
	for i = (page - 1) * ROWS + 1, math.min(#all, page * ROWS) do
		local r = all[i]
		r.onClick = function() st.pick[tab] = r.key; redo() end
		rows[#rows + 1] = r
	end
	-- (the whole list is sorted here and a page of it shown: a click on a heading comes back here)
	local shown = { cols = cols, rows = rows, sortBy = t.sortBy, desc = t.desc, onSort = function(i, right)
		if t.sortBy == i then t.desc = not t.desc else t.sortBy, t.desc = i, right or false end
		st.page[tab], st.pick[tab] = 1, nil
		redo()
	end }
	return { split = { table = shown, picked = picked, side = sideOf(picked), total = #all, page = page, from = (page - 1) * ROWS + 1,
		to = math.min(#all, page * ROWS), go = function(by) st.page[tab] = page + by; st.pick[tab] = nil; redo() end } }
end

local function dropLines(lines, m)
	for i = 1, math.min(SIDE_ITEMS, #m.items) do
		local it = m.items[i]
		lines[#lines + 1] = { itemName(it.id), string.format("%d%% %s%d|r", math.max(1, math.floor(it.rate * 100 + 0.5)), GREY, it.hits) }
	end
	if #m.items > SIDE_ITEMS then lines[#lines + 1] = { (#m.items - SIDE_ITEMS) .. " more", dim = true } end
end

local function mobSide(npc)
	local m = ns.MyMob(npc)
	local lines = {}
	local where = place(npc)
	if where then lines[#lines + 1] = { where, dim = true } end
	lines[#lines + 1] = { "Looted", tostring(m.n) }
	lines[#lines + 1] = { "Worth each", money(m.value) }
	if m.coin >= 1 then lines[#lines + 1] = { "Coin in that", money(m.coin) } end
	lines[#lines + 1] = { SURE[ns.HowSure(m.n)], dim = true }
	if #m.items > 0 then lines[#lines + 1] = { "What it dropped for you", head = true, gap = true } end
	dropLines(lines, m)
	return { title = mobName(npc), icon = "Interface\\Icons\\Ability_Warrior_Cleave", lines = lines }
end
local function mobs()
	local all = {}
	for npc in pairs(ns.db.myKills or {}) do
		local m = ns.MyMob(npc)
		if m then
			local name = mobName(npc)
			-- (one lucky kill isn't the best mob: the rough ones, dimmed, come after the rest by worth)
			local rough = ns.HowSure(m.n) == "rough"
			all[#all + 1] = { key = npc, cells = { name, tostring(m.n), money(m.value) }, sort = { name, m.n, m.value - (rough and 1e9 or 0) },
				dim = rough }
		end
	end
	if #all == 0 then return nil end
	return split("mobs", { { label = "Mob", w = 5 }, { label = "Looted", w = 2, right = true }, { label = "Each", w = 2.4, right = true } }, all, mobSide)
end

local function itemSide(id)
	local drops = ns.MyDrops(id)
	local lines = { { "Sells for", money(ns.LootValue(id)) }, { "Mobs that gave it to you", head = true, gap = true } }
	for i = 1, math.min(SIDE_ITEMS, #drops) do
		local d = drops[i]
		lines[#lines + 1] = { mobName(d.npc), string.format("%d%% %s%d of %d|r", math.max(1, math.floor(d.rate * 100 + 0.5)), GREY, d.hits, d.n) }
	end
	if #drops > SIDE_ITEMS then lines[#lines + 1] = { (#drops - SIDE_ITEMS) .. " more", dim = true } end
	if drops[1] and drops[1].sure == "rough" then lines[#lines + 1] = { "A rough guess so far: it takes more kills to tell.", dim = true } end
	return { title = itemName(id), item = id, lines = lines }
end
local function items()
	local got, all = {}, {}
	for npc in pairs(ns.db.myKills or {}) do
		for _, it in ipairs((ns.MyMob(npc) or { items = {} }).items) do got[it.id] = (got[it.id] or 0) + it.hits end
	end
	for id, n in pairs(got) do
		local name, v = itemName(id), ns.LootValue(id)
		all[#all + 1] = { key = id, cells = { name, tostring(n), money(v) }, sort = { name, n, v } }
	end
	if #all == 0 then return nil end
	return split("items", { { label = "Item", w = 5 }, { label = "Times", w = 2, right = true }, { label = "Sells for", w = 2.4, right = true } }, all, itemSide)
end

-- what a session's rate is against: your earlier ones, and what Goldfang said its farm pays
local function against(lines, rate, usual, here, said, npc)
	if usual then lines[#lines + 1] = { here and "Your usual here" or "Your usual", money(usual) .. "/h" } end
	if said then
		lines[#lines + 1] = { "Goldfang said", money(said) .. "/h" }
		if rate then
			local p = math.floor(rate / said * 100 + 0.5)
			lines[#lines + 1] = { string.format("%s paid %d%% of what Goldfang said.", npc and mobName(npc) or "It", p), dim = true }
		end
	end
end
local function sessions(log)
	if #log == 0 then return nil end
	local by, all = {}, {}
	for i, r in ipairs(log) do
		by[i] = r
		local rate = ns.FarmRate(r.value, r.secs) or 0
		all[i] = { key = i, cells = { date("%b %d", r.t) .. " " .. GREY .. r.zone .. "|r", mins(r.secs), rate > 0 and money(rate) .. "/h" or "-" },
			sort = { r.t, r.secs, rate } }
	end
	st.tables.sessions = st.tables.sessions or { sortBy = 1, desc = true }
	return split("sessions", { { label = "Session", w = 5 }, { label = "Time", w = 2, right = true }, { label = "An hour", w = 2.4, right = true } }, all, function(i)
		local r = by[i]
		local rate = ns.FarmRate(r.value, r.secs)
		local lines = { { r.char, dim = true }, { "Gold", money(r.value) }, { "Coin in that", money(r.coin) }, { "Mobs looted", tostring(r.n) } }
		if r.npc then lines[#lines + 1] = { "Mostly", mobName(r.npc) } end
		if rate then lines[#lines + 1] = { "An hour", money(rate) .. "/h" } end
		local usual, here = ns.FarmUsual(r.char, r.zone, r.t)
		against(lines, rate, usual, here, r.said, r.npc)
		if #r.items > 0 then lines[#lines + 1] = { "Worth most", head = true, gap = true } end
		for _, x in ipairs(r.items) do lines[#lines + 1] = { itemName(x[1]), "x" .. x[2] } end
		return { title = r.zone ~= "" and r.zone or "Farm session", icon = "Interface\\Icons\\INV_Misc_PocketWatch_01", lines = lines }
	end)
end

function ns.FarmItems()
	local out = {}
	local s, log = ns.FarmSession(), ns.FarmLog()
	local lead = "What your own kills and farm sessions brought. The chances are out of the corpses you've looted."
	if s then
		local secs, value = ns.FarmTime(), ns.FarmValue(s)
		local rate = ns.FarmRate(value, secs)
		local usual, here = ns.FarmUsual(ns.CharKey(), s.z)
		local npc, _, said = ns.FarmMain(s)
		out[1] = { lead = lead, tiles = {
			{ label = "This session", value = UI.Coin(math.floor(value), true), tip = "Coin, and what you looted at what it sells for." },
			{ label = "Gold an hour", value = rate and UI.Coin(math.floor(rate), true) .. "/h" or "-", tip = "It shows after two minutes." },
			{ label = here and "Your usual here" or "Your usual", value = usual and UI.Coin(math.floor(usual), true) .. "/h" or "-",
				tip = "The gold an hour of this character's earlier sessions." },
			{ label = "Time", value = mins(secs), tip = "Time away, in cities and inns and logged out isn't counted." },
		} }
		out[2] = { title = "Stop the farm session", card = true, icon = "Interface\\Icons\\INV_Misc_PocketWatch_01", click = "Click: stop it and keep it.",
			sub = (ns.FarmAway() and "The clock is stopped while you're away or in a city. " or "It's running, and carries on after a relog. ") ..
				(said and string.format("Goldfang says %s pays about %s an hour.", mobName(npc), UI.PlainShort(said)) or "Click to stop it and keep it."),
			onClick = ns.FarmStop }
	else
		local n, kinds, bv, bn = 0, 0, 0, nil
		for npc in pairs(ns.db.myKills or {}) do
			local m = ns.MyMob(npc)
			if m then
				n, kinds = n + m.n, kinds + 1
				if ns.HowSure(m.n) ~= "rough" and m.value > bv then bn, bv = npc, m.value end
			end
		end
		local last = log[1]
		local rate = last and ns.FarmRate(last.value, last.secs)
		out[1] = { lead = lead, tiles = {
			{ label = "Mobs looted", value = ns.Commas(n), tip = kinds .. " kinds of mob." },
			{ label = "Best mob", value = bn and mobName(bn) or "-", tip = bn and UI.Plain(money(bv)) .. " each, on average." or "It takes 20 looted of one kind to say." },
			{ label = "Last session", value = rate and UI.Coin(math.floor(rate), true) .. "/h" or "-", tip = last and last.zone or "You haven't stopped a farm session yet." },
		} }
		out[2] = { title = "Start a farm session", card = true, icon = "Interface\\Icons\\INV_Misc_PocketWatch_01", click = "Click: start it.",
			sub = "It adds up what you loot and what that is an hour, and compares it with your earlier sessions.", onClick = ns.FarmStart }
	end
	local parts = { mobs = mobs, items = items, sessions = function() return sessions(log) end }
	local tabs = { { key = "mobs", label = "Mobs" }, { key = "items", label = "Items" }, { key = "sessions", label = "Sessions" } }
	local active = st.tab or "mobs"
	out[#out + 1] = { tabs = tabs, active = active, onPick = function(k) st.tab = k; redo() end }
	out[#out + 1] = parts[active]() or { text = GREY .. (active == "sessions" and "No sessions yet. Start one above, farm a while, then stop it: it's kept here." or
		"Nothing here yet: loot some mobs and they show up here.") .. "|r" }
	return out
end
]==])
