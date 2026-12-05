-- Goldfang quest tracker (2026-11-15: the owner asked for quest help in the app): your quest log with each quest's
-- objectives and progress, what it pays (Quests.lua: Classic gold and XP), and where to go next: the mobs, items or
-- objects still to do, or who to hand it in to. Your current zone's quests first. Click a quest for its detail on the
-- Quests tab. Read-only: it reads the quest log and never changes it. Settings: Quest tracker.
local _, ns = ...

local GREY, WHITE, GREEN, YELLOW, RED = "|cff8d8b85", "|cffffffff", "|cff5fbf5f", "|cffffd200", "|cffe06060"
local AMBER = "|cffe8c070"   -- the step you're on: its who and how far
local W, LINE, ICON = 250, 13, 16
local ICON_BIG, PAD, ROW_GAP, BAR = 18, 7, 2, 3             -- the step you're on: its icon and inner padding; one-line rows' gap
local CARD, EDGE = { 1, 0.70, 0.15, 0.24 }, { 1, 0.80, 0.30, 0.55 }   -- warm amber: the card and its edge

local function secret(v) return issecretvalue and issecretvalue(v) end

-- your quest log: {id, title, level, complete, objectives = {{text, done, type, have, need}}}, either API style the
-- client has (type, "monster", "item", "object" or another, and the counts: how an objective is matched to the quest's
-- mobs and items on a client in another language, ns.ObjectiveTargets; 2026-11-30)
function ns.QuestLogEntries()
	local out = {}
	local Q = C_QuestLog
	local n = (Q and Q.GetNumQuestLogEntries and Q.GetNumQuestLogEntries()) or (GetNumQuestLogEntries and GetNumQuestLogEntries()) or 0
	for i = 1, n do
		local id, title, level, header, complete
		if Q and Q.GetInfo then
			local info = Q.GetInfo(i)
			if info then
				id, title, level, header = info.questID, info.title, info.level, info.isHeader
				complete = Q.IsComplete and id and Q.IsComplete(id) or false
			end
		elseif GetQuestLogTitle then
			local t, lvl, _, isHeader, _, isComplete, _, qid = GetQuestLogTitle(i)
			id, title, level, header, complete = qid, t, lvl, isHeader, isComplete == 1 or isComplete == true
		end
		if id and not header and not secret(id) then
			local objs = {}
			if Q and Q.GetQuestObjectives then
				for _, o in ipairs(Q.GetQuestObjectives(id) or {}) do
					objs[#objs + 1] = { text = o.text, done = o.finished, type = type(o.type) == "string" and o.type or nil,
						have = type(o.numFulfilled) == "number" and o.numFulfilled or nil,
						need = type(o.numRequired) == "number" and o.numRequired or nil }
				end
			elseif GetNumQuestLeaderBoards and GetQuestLogLeaderBoard then
				for j = 1, GetNumQuestLeaderBoards(i) or 0 do
					local text, kind, done = GetQuestLogLeaderBoard(j, i)
					objs[#objs + 1] = { text = text, done = done and true or false, type = type(kind) == "string" and kind or nil }
				end
			end
			out[#out + 1] = { id = id, title = title, level = level, complete = complete and true or false, objectives = objs }
		end
	end
	return out
end

-- where to go next for a quest in your log: "Hand in: Thork (The Barrens 51.5, 30.9)", "Galak Scout: Thousand Needles 33, 39"
function ns.QuestNext(entry)
	local q = ns.Quest and ns.Quest(entry.id)
	if not q then return nil, nil end
	if entry.complete then
		local n = q.finish and q.finish[1] and q.finish[1][1] and ns.QNpc(q.finish[1][1])
		local o = not n and q.finish and q.finish[2] and q.finish[2][1] and ns.QObject(q.finish[2][1])
		local who = n or o
		if who then
			local where, zone = ns.QWhere(who)
			return "Hand in: " .. who.name .. (where and (" (" .. where .. ")") or ""), zone
		end
		return nil, nil
	end
	-- the first objective not done: match it to a mob, item or object (ns.ObjectiveTargets: by place, else by name in
	-- its text, so a German log's finds its mob too: 2026-11-30)
	local open, openAt
	for i, o in ipairs(entry.objectives) do
		if not o.done then open, openAt = o.text or "", i; break end
	end
	local target = openAt and ns.ObjectiveTargets and ns.ObjectiveTargets(q, entry.objectives)[openAt]
	local cands = {}
	for _, nid in ipairs(q.obj and q.obj[1] or {}) do local n = ns.QNpc(nid); if n then n.key = "n" .. nid; cands[#cands + 1] = n end end
	for _, oid in ipairs(q.obj and q.obj[2] or {}) do local o = ns.QObject(oid); if o then o.key = "o" .. oid; cands[#cands + 1] = o end end
	for _, iid in ipairs(q.obj and q.obj[3] or {}) do
		local it = ns.QItem(iid)
		local src = it and ((it.npcs and it.npcs[1] and ns.QNpc(it.npcs[1])) or (it.objects and it.objects[1] and ns.QObject(it.objects[1])))
		if src then cands[#cands + 1] = { name = it.name, spawns = src.spawns, zone = src.zone, from = src.name, key = "i" .. iid } end
	end
	local pick = cands[1]
	for _, c in ipairs(cands) do
		if target and c.key == target.key then pick = c; break end
		if not target and c.name and open and open:find(c.name, 1, true) then pick = c; break end
	end
	if not pick then return nil, nil end
	local where, zone = ns.QWhere(pick, q.zone)
	return (pick.from and (pick.from .. " for " .. pick.name) or pick.name) .. (where and (": " .. where) or ""), zone
end

local frame, blocks = nil, {}

local function block(i)
	local b = blocks[i]
	if b then return b end
	b = CreateFrame("Button", nil, frame.body)
	b:SetWidth(W - 12)
	-- (2026-11-23, the owner: "I dont like that this is like a block of text": an icon per line, the step you're on
	-- a lit card in a bigger font, the detail on hover; then "it still feels very flat": a real card, with an edge)
	local hl = b:CreateTexture(nil, "BACKGROUND")
	hl:SetAllPoints()
	hl:SetColorTexture(CARD[1], CARD[2], CARD[3], CARD[4])
	hl:Hide()
	local edges = {}
	for k, pts in ipairs({ { "TOPLEFT", "TOPRIGHT" }, { "BOTTOMLEFT", "BOTTOMRIGHT" }, { "TOPLEFT", "BOTTOMLEFT" },
		{ "TOPRIGHT", "BOTTOMRIGHT" } }) do
		local e = b:CreateTexture(nil, "BORDER")
		e:SetColorTexture(EDGE[1], EDGE[2], EDGE[3], EDGE[4])
		e:SetPoint(pts[1], 0, 0)
		e:SetPoint(pts[2], 0, 0)
		if k <= 2 then e:SetHeight(1) else e:SetWidth(1) end
		e:Hide()
		edges[k] = e
	end
	b.edges = edges
	local icon = b:CreateTexture(nil, "ARTWORK")
	icon:SetSize(ICON, ICON)
	icon:SetPoint("TOPLEFT", 0, 0)
	icon:Hide()
	local title = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	title:SetJustifyH("LEFT")
	title:SetJustifyV("TOP")
	title:SetWordWrap(false)   -- (the step you're on: two lines, placeBlock)
	local body = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	body:SetJustifyH("LEFT")
	body:SetSpacing(1)
	b.title, b.body, b.icon, b.hl = title, body, icon, hl
	b:SetScript("OnEnter", function(self)
		if not (self.tip and GameTooltip) then return end
		GameTooltip:SetOwner(self, "ANCHOR_LEFT")
		for k, l in ipairs(self.tip) do
			if k == 1 then GameTooltip:AddLine(l, 1, 0.82, 0, true) else GameTooltip:AddLine(l, 0.85, 0.85, 0.85, true) end
		end
		GameTooltip:Show()
	end)
	b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
	-- right-click: the step you're on skips it (2026-11-25, the owner on a Skip button and right-click to skip: "1/2/3/4/6
	-- are good to go"); any other row ignores it, as before (a button took left clicks only)
	b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
	b:SetScript("OnClick", function(self, button)
		if button == "RightButton" then
			if self.onRightClick then self.onRightClick() end
			return
		end
		if self.onClick then return self.onClick() end
		if not self.questID then return end
		ns.questPick = self.questID
		if ns.PlanTab then ns.PlanTab("quests") end
	end)
	blocks[i] = b
	return b
end

local function Build()
	local UI = ns.UI
	frame = CreateFrame("Frame", "GoldfangTracker", UIParent, "BackdropTemplate")
	frame:SetSize(W, 60)
	frame:SetFrameStrata("LOW")
	frame:SetClampedToScreen(true)
	frame:SetMovable(true)
	frame:EnableMouse(true)
	UI.Flat(frame, { 0.05, 0.05, 0.06, 0.6 }, { 0.2, 0.2, 0.22, 0.6 })
	-- (the big "g" over its corner like the main and Details windows: 2026-11-27, the owner, "next doesn't follow the
	-- overlay like the other windows")
	local bar = UI.TitleBar(frame, "Next", function()
		local p, _, rel, x, y = frame:GetPoint(1)
		ns.db.settings.tracker = { point = p, rel = rel, x = x, y = y }
		-- (the target buttons under it come along at once: 2026-12-01 in game, the owner: "when I move the window it
		-- disconnects". They're placed by the box's position, not anchored to it: Buttons.lua)
		if ns.UpdateTargetRow then pcall(ns.UpdateTargetRow) end
	end, true)
	frame.head = bar.title
	-- x: off (/gf next or Settings brings it back); -: just the title bar
	local close = UI.TextButton(bar, "x", function()
		ns.db.settings.questTracker = false
		frame:Hide()
		if ns.Print then ns.Print("Next box off: /gf next (or " .. ns.SettingPath("display", "Next box") .. ") brings it back.") end
	end)
	close:SetPoint("RIGHT", -2, 0)
	local mini = UI.TextButton(bar, ns.db.settings.trackerCollapsed and "+" or "-", function()
		ns.db.settings.trackerCollapsed = not ns.db.settings.trackerCollapsed
		ns.RefreshTracker()
	end)
	mini:SetPoint("RIGHT", close, "LEFT", -2, 0)
	frame.mini = mini
	-- Details: the window with the rest, Today first (2026-12-03, two layers: this box stays on screen beside it)
	local open = UI.TextButton(bar, "Details", function() if ns.ShowDetails then ns.ShowDetails("today") end end)
	open:SetPoint("RIGHT", mini, "LEFT", -4, 0)
	frame.openTop = open   -- (with the guide's status line showing, its Details is the one: RefreshTracker)
	-- the Settings, set apart from the pages (2026-12-03, the owner: "In Details, set apart"): a gear
	local gear = CreateFrame("Button", nil, bar)
	gear:SetSize(14, 14)
	gear:SetPoint("RIGHT", open, "LEFT", -6, 0)
	gear:SetNormalTexture("Interface\\Buttons\\UI-OptionsButton")
	gear:SetHighlightTexture("Interface\\Buttons\\UI-OptionsButton")
	gear:SetScript("OnClick", function() if ns.ShowSettings then ns.ShowSettings() end end)
	gear:SetScript("OnEnter", function(self)
		GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
		GameTooltip:SetText("Settings", 1, 0.82, 0)
		GameTooltip:Show()
	end)
	gear:SetScript("OnLeave", function() GameTooltip:Hide() end)
	frame.gear = gear
	bar.title:SetPoint("RIGHT", gear, "LEFT", -6, 0)
	bar.title:SetWordWrap(false)
	local body = CreateFrame("Frame", nil, frame)
	body:SetPoint("TOPLEFT", 8, -(UI.TITLE_H + 4))
	body:SetPoint("RIGHT", -4, 0)
	body:SetHeight(10)
	frame.body = body
	-- the step you're on: its distance kept live as you walk (every half second)
	local acc = 0
	frame:SetScript("OnUpdate", function(_, dt)
		acc = acc + (dt or 0)
		if acc < 0.5 then return end
		acc = 0
		local b, g = frame.distBlock, frame.distStep
		if not (b and g and b:IsShown()) then return end
		local ok, where = pcall(ns.NextWhere, g, true)
		if ok and where then b.body:SetText(AMBER .. where .. "|r") end
	end)
	local t = ns.db.settings.tracker
	-- default: left of where Blizzard's quest tracker sits (2026-11-15 review: it covered it); drag to move
	frame:SetPoint(t and t.point or "TOPRIGHT", UIParent, t and t.rel or "TOPRIGHT", t and t.x or -330, t and t.y or -240)
end

-- 2026-11-15 layout: this box is the on-screen "next steps" view. Your goal, the top 3 steps (as on Today), the grind
-- and crowd lines while you're killing things, then your quests. Settings: Next box.
local STEPS = 3
local QUESTS_SHOWN = 6

-- (the old middle window opened in place of this box; since 2026-12-03 this box never steps aside for a window)
function ns.NextExpanded()
	return false
end

-- the box's top-left corner on screen, and putting it at one (the full window opens and folds back at the same place)
-- 2026-11-22: both in UIParent's units. They were in the box's own (scaled by Settings > Size), while the window
-- converted with a scale of its own, so at a Size other than 100% the window and the box landed off each other.
function ns.NextCorner()
	if not frame then return nil end
	local l, t = frame:GetLeft(), frame:GetTop()
	if type(l) ~= "number" or type(t) ~= "number" then return nil end
	local s = frame:GetScale() or 1
	return l * s, t * s
end

function ns.PlaceNext(left, top)
	if not ns.db then return end
	if type(left) == "number" and type(top) == "number" then
		local s = ns.db.settings.scale or 1   -- (the box is kept at Size: ns.ApplyScale)
		left, top = left / s, top / s
		ns.db.settings.tracker = { point = "TOPLEFT", rel = "BOTTOMLEFT", x = left, y = top }
		if frame then
			frame:ClearAllPoints()
			frame:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", left, top)
		end
	end
	ns.db.settings.questTracker = true
	ns.db.settings.trackerCollapsed = nil
	ns.RefreshTracker()
end

-- opts: questID or onClick (a click), icon (a texture at the left), tip (lines for the tooltip: the first in gold), and
-- the row's shape:
--   card  the step you're on: a lit amber card with an edge, PAD inside, a bigger icon and font, a little space round it
--   row   a one-line row: the icon and its line centred together, ROW_GAP to the next (the later steps, gold, pace)
--   wrap  (with row) its line may take two
-- onRightClick (a right-click: the step you're on, skip), inset (px kept clear at its right: buttons), minH (at least
-- this tall), maxLines (with card or wrap: how many lines it may take, 2 if not given)
--   (neither: a block as before, a title and lines under it)
-- Returns the y the next one goes at.
local function placeBlock(i, y, titleText, lines, opts)
	local b = block(i)
	opts = opts or {}
	b.questID, b.onClick, b.tip, b.onRightClick = opts.questID, opts.onClick, opts.tip, opts.onRightClick
	local card = opts.card == true
	local isz = card and ICON_BIG or ICON
	local pad = card and PAD or 0
	if card then y = y + 3 end
	b.icon:SetShown(opts.icon ~= nil)
	b.icon:SetSize(isz, isz)
	b.icon:ClearAllPoints()
	if opts.icon then b.icon:SetTexture(opts.icon) end
	b.hl:SetShown(card)
	for _, e in ipairs(b.edges) do e:SetShown(card) end
	b.title:SetFontObject(card and "GameFontNormal" or "GameFontNormalSmall")
	local lineH = card and LINE + 3 or LINE
	local indent = pad + (opts.icon and (isz + 5) or 0)
	-- the step you're on wraps to two lines (2026-11-25 review: one line in 250 px cut a long step's end off, and the end
	-- is its count, "0/8"); the other rows stay one line each, but a question the guide asks (wrap: 2026-11-25, its
	-- detail on hover now, the question itself has to be read whole)
	-- (a step of several objectives takes a line each: maxLines, 2026-11-27)
	local two = card or opts.wrap == true
	local maxLines = two and (opts.maxLines or 2) or 1
	b.title:SetWordWrap(two)
	if b.title.SetMaxLines then b.title:SetMaxLines(maxLines) end
	if two then b.title:SetWidth(W - 16 - indent - pad - (opts.inset or 0)) end
	-- the title's line centred on the icon (the icon is taller than the text)
	local titleTop = pad + ((opts.icon and isz > lineH) and math.floor((isz - lineH) / 2) or 0)
	b.title:ClearAllPoints()
	b.title:SetPoint("TOPLEFT", indent, -titleTop)
	b.title:SetPoint("TOPRIGHT", -(pad + (opts.inset or 0)), -titleTop)   -- (inset: room for buttons at its right)
	if opts.icon then b.icon:SetPoint("TOPLEFT", pad, -pad) end
	b.body:ClearAllPoints()
	b.body:SetPoint("TOPLEFT", b.title, "BOTTOMLEFT", (opts.icon or card) and 0 or 8, -2)
	b.body:SetPoint("RIGHT", -pad, 0)
	b.title:SetText(titleText or "")
	b.body:SetText(table.concat(lines or {}, "\n"))
	local hasBody = lines ~= nil and #lines > 0
	b.body:SetShown(hasBody)
	local bodyH = hasBody and (b.body.GetStringHeight and b.body:GetStringHeight() or 0) or 0
	bodyH = hasBody and math.max(#lines * LINE, (type(bodyH) == "number" and bodyH) or 0) or 0
	local titleH = lineH
	if two then   -- (as tall as its text: one line or two, or a line for each it was given, up to maxLines)
		local _, breaks = (titleText or ""):gsub("\n", "")
		local sh = b.title.GetStringHeight and b.title:GetStringHeight()
		titleH = math.min(maxLines, breaks + 1) * lineH
		if type(sh) == "number" then titleH = math.max(titleH, math.min(maxLines * lineH, sh + 3)) end
	end
	local h = titleTop + titleH + (hasBody and (2 + bodyH) or 0)
	if opts.icon then h = math.max(h, pad + isz) end
	h = h + pad
	if not card then h = math.max(h, LINE + 2, opts.minH or 0) end
	b:SetHeight(h)
	b.top, b.h, b.iconSize, b.pad = y, h, isz, pad   -- (where it went: the tests check nothing overlaps)
	b:ClearAllPoints()
	b:SetPoint("TOPLEFT", 0, -y)
	b:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
	b:Show()
	return y + h + (card and 7 or opts.row and ROW_GAP or 6)
end

-- the goal row at the top of the compact layout: "Mount at 40" on the left, "level 6 · 12%" on the right, and a thin
-- bar of how far along under them (without a goal from the companion: this level's XP). show false hides it.
-- Returns the y under it.
function ns.NextHeader(show, goal, y)
	y = y or 0
	if not frame then return y end
	local h = frame.goalRow
	if not h then
		h = CreateFrame("Frame", nil, frame.body)
		h.right = h:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		h.right:SetPoint("TOPRIGHT", 0, -2)
		h.right:SetJustifyH("RIGHT")
		h.left = h:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
		h.left:SetPoint("TOPLEFT", 0, 0)
		h.left:SetPoint("RIGHT", h.right, "LEFT", -6, 0)
		h.left:SetJustifyH("LEFT")
		h.left:SetWordWrap(false)
		h.track = h:CreateTexture(nil, "BACKGROUND")
		h.track:SetColorTexture(1, 1, 1, 0.10)
		h.track:SetHeight(BAR)
		h.track:SetPoint("TOPLEFT", 0, -(LINE + 6))
		h.track:SetPoint("TOPRIGHT", 0, -(LINE + 6))
		h.fill = h:CreateTexture(nil, "ARTWORK")
		h.fill:SetColorTexture(1, 0.82, 0, 0.9)
		h.fill:SetHeight(BAR)
		h.fill:SetPoint("TOPLEFT", h.track, "TOPLEFT", 0, 0)
		frame.goalRow = h
	end
	if not show then h:Hide(); return y end
	local level = UnitLevel and UnitLevel("player") or 1
	local pct, name = ns.headGoalPct, goal and goal.name
	if pct then
		h.right:SetText(GREY .. string.format("level %d · %d%%", level, pct) .. "|r")
	else
		local xp, max = UnitXP and UnitXP("player") or 0, UnitXPMax and UnitXPMax("player") or 0
		pct = max > 0 and math.floor(xp / max * 100) or 0
		h.right:SetText(GREY .. string.format("%d%% to %d", pct, level + 1) .. "|r")
	end
	h.left:SetText(WHITE .. (name or string.format("Level %d", level)) .. "|r")
	h.pct = math.min(100, math.max(0, pct))
	local tw = h.track:GetWidth()
	local width = (type(tw) == "number" and tw > 0) and tw or (W - 16)
	h.fill:SetWidth(math.max(1, width * h.pct / 100))
	h:ClearAllPoints()
	h:SetPoint("TOPLEFT", 0, -y)
	h:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
	h:SetHeight(LINE + 6 + BAR)
	h.top, h.h = y, LINE + 6 + BAR
	h:Show()
	return y + LINE + 6 + BAR + 6
end

-- a thin line between sections (the guide; gold and pace; your quests): returns the y under it
local dividers = {}
local function placeDivider(k, y)
	local d = dividers[k]
	if not d then
		d = frame.body:CreateTexture(nil, "ARTWORK")
		d:SetColorTexture(1, 1, 1, 0.12)
		d:SetHeight(1)
		dividers[k] = d
		frame._dividers = dividers   -- (tests)
	end
	d.top = y + 3
	d:ClearAllPoints()
	d:SetPoint("TOPLEFT", 0, -(y + 3))
	d:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
	d:Show()
	return y + 8
end

-- ---------------------------------------------------------------- the compact layout (with the guide on)
-- 2026-11-23, the owner on the Next box: "I dont like that this is like a block of text". One line per step with an
-- icon for what it is, the step you're on lit with who and how far, the gold steps and "Right now" one line each (the
-- rest in their tooltips), the quest list folded. With the guide off (a bank character, 60) the box is the gold plan,
-- as before.
local ICONS = {
	note = "Interface\\Icons\\INV_Misc_Note_01",
	a = "Interface\\GossipFrame\\AvailableQuestIcon", t = "Interface\\GossipFrame\\ActiveQuestIcon",
	r = "Interface\\GossipFrame\\ActiveQuestIcon", train = "Interface\\Icons\\INV_Misc_Book_11",
	grind = "Interface\\Icons\\Ability_DualWield", getfp = "Interface\\Icons\\Ability_Mount_Wyvern_01",
	fly = "Interface\\Icons\\Ability_Mount_Wyvern_01", boat = "Interface\\Icons\\INV_Misc_Map_02",
	hearth = "Interface\\Icons\\INV_Misc_Rune_01", home = "Interface\\Icons\\INV_Misc_Rune_01",
	kill = "Interface\\Icons\\INV_Sword_04", collect = "Interface\\Icons\\INV_Misc_Bag_09",
	map = "Interface\\Icons\\INV_Misc_Map_01", gold = "Interface\\Icons\\INV_Misc_Coin_01",
	pace = "Interface\\Icons\\INV_Misc_PocketWatch_01", restock = "Interface\\Icons\\INV_Misc_Food_15",
	near = "Interface\\Icons\\INV_Misc_Spyglass_02", use = "Interface\\GossipFrame\\AvailableQuestIcon",
	farm = "Interface\\Icons\\INV_Misc_Coin_02", vendor = "Interface\\GossipFrame\\VendorGossipIcon",
	bags = "Interface\\Icons\\INV_Misc_Bag_08", visit = "Interface\\Icons\\INV_Misc_Map_02",
	ah = "Interface\\Icons\\INV_Misc_Coin_01", node = "Interface\\Icons\\INV_Ore_Copper_01",
	proftrain = "Interface\\Icons\\Trade_Mining",
	held = "Interface\\Icons\\INV_Misc_PocketWatch_01",   -- (a quest held for a camp over you: later)
	open = "Interface\\Buttons\\UI-MinusButton-Up", closed = "Interface\\Buttons\\UI-PlusButton-Up",
}
ns.NextIcons = ICONS   -- (tests)

-- a guide step's icon: what you do there
function ns.NextStepIcon(g)
	local k = g and g.st and g.st.k
	local sp = g and g.special
	if sp then
		if sp.item and GetItemIcon and GetItemIcon(sp.item) then return GetItemIcon(sp.item) end
		return ICONS[k] or ICONS.map
	end
	if k == "c" then
		local w = g.where
		return (w and w.npc) and ICONS.kill or ICONS.collect
	end
	return ICONS[k] or ICONS.map
end

-- where the step is, for its second line: "who · 35 yd" (by the arrow), else "who · zone", else its sub. coords: its
-- coordinates too, "Kolkar Crag · 120 yd · 52, 41" (2026-11-25, the trimmed box: place, yards, coordinates; the arrow
-- has only the yards and who now)
function ns.NextWhere(g, coords)
	local w = g and (g.where or (g.special and g.special.where))
	if not w then return (g and g.sub ~= "" and g.sub) or nil end
	local who = w.who and w.who ~= "" and w.who or nil
	-- (downstairs or upstairs, one that walks a path: Guide.lua's pt.floor and pt.walks, QuestDB.lua's words)
	if who and ns.WhoWords then who = ns.WhoWords(w, who) elseif who and w.walks then who = who .. " (walks a path)" end
	local at = coords and type(w.x) == "number" and type(w.y) == "number" and string.format("%.0f, %.0f", w.x, w.y) or nil
	local parts = { who }
	local yards = ns.ArrowBearing and ns.ArrowBearing(w)
	if type(yards) == "number" then
		parts[#parts + 1] = ns.YardsText(yards)
	else
		local zone = w.area and ns.ZoneName and ns.ZoneName(w.area)
		if zone then parts[#parts + 1] = zone .. (at and (" " .. at) or ""); at = nil end
	end
	if #parts == 0 then return (g.sub ~= "" and g.sub) or nil end
	if at then parts[#parts + 1] = at end
	return table.concat(parts, " · ")
end

-- a gold step in a few words: "Mail 2s 00c from Bank Ember to Tarn Ember", "post 22 items"
function ns.NextGoldShort(title, sub)
	local t = ns.UI and ns.UI.Plain and ns.UI.Plain(title or "") or (title or "")
	t = t:gsub("%s*%b()", ""):gsub("^Then%s+", ""):gsub("%.%.%.$", ""):gsub("%s+$", "")
	if #t <= 12 and sub then
		local n = 0
		for c in tostring(sub):gmatch("x(%d+)") do n = n + tonumber(c) end
		if n > 0 then t = string.format("%s %d item%s", t, n, n == 1 and "" or "s") end
	end
	return t
end

-- small text buttons in the box (Skip, Open, a question's answers), pooled like the rows: one at x, y in the body (right:
-- x from its right edge). Returns the button and its width
local BTN_H = 20
local btns, nBtn = {}, 0
local function placeButton(label, x, y, onClick, tip, right)
	nBtn = nBtn + 1
	local b = btns[nBtn]
	if not b then
		b = ns.UI.TextButton(frame.body, label)
		local enter, leave = b:GetScript("OnEnter"), b:GetScript("OnLeave")
		b:SetScript("OnEnter", function(self)
			if enter then enter(self) end
			if not (self.tip and GameTooltip) then return end
			GameTooltip:SetOwner(self, "ANCHOR_LEFT")
			for k, l in ipairs(self.tip) do
				if k == 1 then GameTooltip:AddLine(l, 1, 0.82, 0, true) else GameTooltip:AddLine(l, 0.85, 0.85, 0.85, true) end
			end
			GameTooltip:Show()
		end)
		b:SetScript("OnLeave", function(self)
			if leave then leave(self) end
			if GameTooltip then GameTooltip:Hide() end
		end)
		btns[nBtn] = b
		frame._buttons = btns   -- (tests)
	end
	b:SetLabel(label)
	b.text, b.tip, b.onClick = label, tip, onClick
	b:SetScript("OnClick", function(self) if self.onClick then self.onClick() end end)
	b:ClearAllPoints()
	if right then b:SetPoint("TOPRIGHT", frame.body, "TOPRIGHT", -x, -y) else b:SetPoint("TOPLEFT", x, -y) end
	-- above the rows: a clickable row under it (the status line folds your quests open) was made after it and took the
	-- click (2026-11-27 in game, the owner: "the skip button doesn't work when i press it, it just opens up")
	b:SetFrameLevel((frame.body:GetFrameLevel() or 1) + 10)
	b:Show()
	local w = b:GetWidth()
	return b, (type(w) == "number" and w > 0) and w or 44
end

-- the question the guide is asking, if any: { title, sub, answers = { { text, onClick }, ... } }. Its own (Guide.lua):
-- leave a quest you've skipped twice out, a group quest, dungeon quests in your route; first any it puts up as
-- ns.GuideQuestion() in that shape (2026-11-25: its first-login questions). With the guide on only (2026-11-22 review:
-- the box asked with the guide off). The Next box and Today both ask it
function ns.NextQuestion()
	if not (ns.GuideOn and ns.GuideOn()) then return nil end
	if ns.GuideQuestion then
		local ok, q = pcall(ns.GuideQuestion)
		if ok and type(q) == "table" and q.title and type(q.answers) == "table" and #q.answers > 0 then return q end
	end
	local ask = ns.GuideLeaveAsk and ns.GuideLeaveAsk()   -- skipped twice (2026-11-22, the owner: "Ask me in game")
	if ask then
		return { title = "Leave " .. ask.name .. " out from now on?",
			sub = string.format("Skipped %d times. Yes: left out on all your characters.", ask.skips),
			answers = { { text = "Yes, leave it out", onClick = function() ns.GuideLeaveOut(true) end },
				{ text = "No, keep it", onClick = function() ns.GuideLeaveOut(false) end } } }
	end
	local gask = ns.GuideGroupAsk and ns.GuideGroupAsk()   -- a group or elite quest: asked once per quest
	if gask then
		return { title = gask.name .. ": a group quest. Do it?",
			sub = string.format("%s, level %s.", gask.size and gask.size > 2 and ("Made for %d players"):format(gask.size)
				or "Elite or group", tostring(gask.lvl or "?")),
			answers = { { text = "Yes, with help", onClick = function() ns.GuideGroupChoice(true) end },
				{ text = "No, leave it out", onClick = function() ns.GuideGroupChoice(false) end } } }
	end
	local dask = ns.GuideDungeonAsk and ns.GuideDungeonAsk()   -- dungeon quests in your route: asked once
	if dask then
		return { title = "Dungeon quests in your route?",
			sub = dask.name .. " is done in " .. dask.dungeon .. ". Yes: the route has its dungeons' quests (with a group). "
				.. ns.SettingPath("guide", "Dungeon quests") .. " changes it.",
			answers = { { text = "Yes, include them", onClick = function() ns.GuideDungeonChoice(true) end },
				{ text = "No, solo questing only", onClick = function() ns.GuideDungeonChoice(false) end } } }
	end
end

-- a question in the box: its line (two if it needs them; the detail on hover), and its answers under it as buttons,
-- left to right (another line if they don't fit). Returns n and the y under it
local function placeQuestion(n, y, q)
	n = n + 1
	y = placeBlock(n, y, YELLOW .. q.title .. "|r", nil, { row = true, wrap = true, tip = { q.title, q.sub } })
	local x = 0
	for _, a in ipairs(q.answers) do
		local b, w = placeButton(a.text or a.label or "?", x, y, a.onClick, { a.text or a.label or "", q.title })
		if x > 0 and x + w > W - 16 then   -- (no room left on this line: the next)
			x, y = 0, y + BTN_H
			b:ClearAllPoints()
			b:SetPoint("TOPLEFT", 0, -y)
		end
		x = x + w + 4
	end
	return n, y + BTN_H + ROW_GAP
end

-- your quest log for the box: each with what it pays and whether it's here, in the order to show them (here first,
-- then done, then the guide's route order); and what they pay in all
local function sortedLog()
	local log = ns.QuestLogEntries()
	local zone = ns.CurrentZone() or ""
	local gold = 0
	for _, e in ipairs(log) do
		local q = ns.Quest and ns.Quest(e.id)
		e.money = q and (q.gv or q.money) or 0   -- all in: quest gold, rewards at what they sell for, its kills' loot
		e.here = q and ns.ZoneName and ns.ZoneName(q.zone) == zone or false
		gold = gold + e.money
	end
	table.sort(log, function(a, b)
		if a.here ~= b.here then return a.here end
		if a.complete ~= b.complete then return a.complete end
		-- then the way the guide's route takes them (Quests.lua), quests the guide skips after
		local oa, ob = ns.GuideOrder and ns.GuideOrder(a.id) or math.huge, ns.GuideOrder and ns.GuideOrder(b.id) or math.huge
		if oa ~= ob then return oa < ob end
		return (a.level or 0) < (b.level or 0)
	end)
	return log, gold
end

local function openToday()
	if ns.ShowDetails then ns.ShowDetails("today") end
end

local function questDetail(q)
	return function()
		ns.questPick = q
		if ns.ShowDetails then ns.ShowDetails("quests") end
	end
end

-- the lines "Right now" had: grinding, the crowd, a dungeon or event on now, a profession rank to train, your pace
local function liveLines(me)
	local live = {}
	local grind = ns.GrindLine and ns.GrindLine(me)
	if grind then live[#live + 1] = grind end
	local crowd = ns.CrowdLine and ns.CrowdLine()
	if crowd then live[#live + 1] = crowd end
	local dg = ns.DungeonAdvice and ns.GuideOn and ns.GuideOn() and ns.DungeonAdvice()   -- a dungeon at its best now
	if dg then
		live[#live + 1] = string.format("%sDungeon now: %s (%d-%d), %d quests (Details > Dungeons)|r", GREY, dg.name, dg.lo, dg.hi, dg.n)
	end
	-- a world event on now by the game's calendar, with quests left (Events.lua; not on its usual dates alone: Forever
	-- may not run it then)
	local ev, evNow = nil, nil
	if ns.EventAdvice then ev, evNow = ns.EventAdvice() end
	if ev and evNow == "on" then
		live[#live + 1] = string.format("%s%s is on (Details > Events)|r", GREY, ev.name)
	end
	local prof = ns.ProfessionLine and ns.ProfessionLine()   -- a profession rank to train (Professions.lua)
	if prof then live[#live + 1] = prof end
	local pace = ns.PaceLine and ns.PaceLine()   -- XP per hour, the next level, the last one (Pace.lua)
	if pace then live[#live + 1] = GREY .. pace .. "|r" end
	return live
end

-- the gold plan's first steps (Today's model): { "1. Post on the AH: ...", ... }
local function goldLines(model)
	local out = {}
	for i, st in ipairs(model.steps or {}) do
		if i > STEPS then break end
		local m = st.meta or {}
		local title, sub = m.title, m.sub
		if not title and ns.SplitStep then title, sub = ns.SplitStep(st.text) end
		if title and title ~= "" then
			out[#out + 1] = string.format("%d. %s%s", st.n or i, ns.UI.Plain(title), sub and (": " .. ns.UI.Plain(sub)) or "")
		end
	end
	return out
end

-- quest log cleanup: what the guide won't use, one at a time; a click asks, a second click drops it (ns.AbandonAsk)
local function placeDrop(n, y, drop)
	local u = drop[1]
	n = n + 1
	local asked = ns.DropPending and ns.DropPending(u.e.id)
	y = placeBlock(n, y, asked and string.format("%sYes, drop|r %s%s|r", RED, WHITE, u.e.title or "?")
			or string.format("%sDrop|r %s%s|r", YELLOW, WHITE, u.e.title or "?"),
		{ asked and (GREY .. "Click again to drop it from your quest log; leave it to keep it.|r")
			or (GREY .. u.why .. (#drop > 1 and string.format(" (%d more after it)", #drop - 1) or "") .. "|r") },
		{ onClick = function() if ns.AbandonAsk then ns.AbandonAsk(u.e.id) end end })
	return n, y
end

-- your quests, each with its objectives and where to go next (the rest one line: it never runs off the screen)
local function placeQuests(n, y, log)
	local maxH = (UIParent.GetHeight and UIParent:GetHeight() or 768) * 0.6
	for qi, e in ipairs(log) do
		if qi > QUESTS_SHOWN or y > maxH then
			n = n + 1
			y = placeBlock(n, y, string.format("%s+ %d more quests|r", GREY, #log - qi + 1), nil, { onClick = function()
				if ns.PlanTab then ns.PlanTab("quests") end
			end })
			break
		end
		local lines = {}
		for _, o in ipairs(e.objectives) do
			lines[#lines + 1] = (o.done and GREEN or GREY) .. (o.text or "") .. "|r"
		end
		local nxt = ns.QuestNext(e)
		if nxt then lines[#lines + 1] = YELLOW .. "> " .. nxt .. "|r" end
		n = n + 1
		y = placeBlock(n, y, string.format("%s[%s]|r %s%s|r%s", e.complete and GREEN or YELLOW, e.level or "?", WHITE, e.title or "?",
			e.money > 0 and ("  " .. GREY .. ns.UI.Plain(ns.MoneyShort(e.money)) .. "|r") or ""), lines, { questID = e.id })
	end
	return n, y
end

-- ---------------------------------------------------------------- the guide's box (with the guide on)
-- 2026-11-25, the trimmed default (the owner: "1/2/3/4/6 are good to go"; work/night/guide_screen_proposal.html): it
-- could show about 14 rows, now four. The step you're on with where it is (place, yards, coordinates); one row of
-- context (a question the guide is asking, a step or objective right here, restocking when you're low); "then X · then
-- Y"; and a status line (level, how far into it, your quest log) with Skip and Open. Your goal, the gold steps, pace,
-- the crowd and whatever else didn't make the context row are on the status line's hover, a click on it shows your
-- quests, and Open has Today; your group's steps show only in a group, "Drop X" only when your log is nearly full.
-- (Before: 2026-11-23, the owner: "I dont like that this is like a block of text": one line per step with an icon, the
-- step you're on lit; that card stays.)
local NEARLY_FULL = 2   -- quests short of the log's limit: the count in red, and the Drop row

-- what you turned on, and what's worth turning on, as rows you click (2026-12-03, the owner: "i dont expect many users to
-- use commands at all the ui needs to be good and clear"; "make them all clickable" ... "make sure the UI is clean and
-- has good usability"). A plan leading the guide (a dungeon run, an event's guide, a reputation plan, class quests
-- first) stops with two clicks, as Drop does; a dungeon at its best or an event on now is planned with one, the
-- lowest of the row's (right-click stays the step's skip alone: 2026-11-25)
local STOP_ASK = 10   -- seconds the "Click again" waits
local stopAsk
local function stopPending(kind) return stopAsk ~= nil and stopAsk.kind == kind and time and (time() - stopAsk.at) <= STOP_ASK end
local function stopPlan(kind)
	if kind == "dungeon" and ns.PlanDungeon then ns.PlanDungeon(nil)
	elseif kind == "event" and ns.PlanEvent then ns.PlanEvent(nil)
	elseif kind == "rep" and ns.PlanRep then ns.PlanRep(nil)
	elseif kind == "class" and ns.SetClassFirst then ns.SetClassFirst(false) end
end
ns.NextStopPending = stopPending   -- (tests)

local function planRows(ctx, g)
	local p = g and g.plan
	if p then
		local asked = stopPending(p.kind)
		ctx[#ctx + 1] = {
			text = asked and (RED .. "Click again|r " .. WHITE .. "to " .. (p.stop or ("stop " .. p.name)) .. "|r")
				or (WHITE .. p.name .. "|r" .. GREY .. " · click to stop|r"),
			icon = p.kind == "class" and ICONS.train or ICONS.map,
			tip = { p.name, "You turned this on: its steps come before the route's.",
				asked and "Click again to stop it; leave it to keep it." or "Click, then click again: stop it and go back to the route." },
			onClick = function()
				if stopPending(p.kind) then
					stopAsk = nil
					stopPlan(p.kind)
				else
					stopAsk = { kind = p.kind, at = time and time() or 0 }
					if C_Timer and C_Timer.After then
						C_Timer.After(STOP_ASK + 0.5, function() if ns.RefreshTracker then pcall(ns.RefreshTracker) end end)
					end
				end
				if ns.RefreshTracker then ns.RefreshTracker() end
			end,
			plain = "Following: " .. p.name }
	end
	-- the arrow sent somewhere else (a trainer, a vendor, where ore's thickest: Details > Professions, /gf near): back to the
	-- guide with a click (it goes back by itself once you're there). Not a ghost's: that one goes when you're alive
	local o = ns.arrowOverride
	if o and o.clear == "arrive" then
		local what = (o.title and o.title ~= "") and o.title or "somewhere else"
		local atip = { "The arrow points at " .. what }
		if o.why and o.why ~= "" then atip[#atip + 1] = o.why end
		atip[#atip + 1] = "It goes back to the guide once you're there. Click: back to the guide now."
		ctx[#ctx + 1] = { text = WHITE .. "Arrow: " .. what .. "|r" .. GREY .. " · click for the guide again|r", icon = ICONS.near,
			tip = atip, onClick = function() if ns.ArrowOverride then ns.ArrowOverride(nil) end end,
			plain = "Arrow: " .. what }
	end
	local pinned = ns.GuidePinned and ns.GuidePinned()
	if pinned then
		local zone = ns.ZoneName and ns.ZoneName(pinned) or "this zone"
		ctx[#ctx + 1] = { text = WHITE .. "Staying in " .. zone .. "|r" .. GREY .. " · click to follow the route|r", icon = ICONS.map,
			tip = { "Staying in " .. zone, "You kept the guide in this zone.", "Click: follow the route again." },
			onClick = function() if ns.GuideFocus then ns.GuideFocus(nil) end end, plain = "Staying in " .. zone }
	end
end

local function suggestRows(ctx)
	local refresh = function() if ns.RefreshTracker then ns.RefreshTracker() end end
	local dg = ns.db.settings.dungeonQuests ~= false and ns.DungeonAdvice and ns.DungeonAdvice()
	if dg then
		ctx[#ctx + 1] = { text = WHITE .. dg.name .. "|r" .. GREY .. " is at its best now · click to plan the run|r", icon = ICONS.map,
			tip = { string.format("%s, levels %d-%d", dg.name, dg.lo, dg.hi),
				string.format("%d %s, %s XP", dg.n, dg.n == 1 and "quest" or "quests", ns.UI.Plain(tostring(dg.xp))),
				"Click: the guide takes you through its pick-ups, the run and the hand-ins. Details > Dungeons lists them all." },
			onClick = function() if ns.PlanDungeon then ns.PlanDungeon(dg.id) end; refresh() end,
			plain = string.format("Dungeon now: %s (%d-%d), %d quests (Details > Dungeons)", dg.name, dg.lo, dg.hi, dg.n) }
	end
	local ev, evNow = nil, nil
	if ns.EventAdvice then ev, evNow = ns.EventAdvice() end
	if ev and evNow == "on" then
		ctx[#ctx + 1] = { text = WHITE .. ev.name .. "|r" .. GREY .. " is on · click to follow its guide|r", icon = ICONS.map,
			tip = { ev.name .. " is on", "Click: its quests come first while it's on. Details > Events lists them all." },
			onClick = function() if ns.PlanEvent then ns.PlanEvent(ev.id) end; refresh() end,
			plain = ev.name .. " is on (Details > Events)" }
	end
end

local function guideBox(me, guide, log, gold, model, head)
	local n, y, div = 0, 0, 0
	frame.ctxRow = nil
	local more = {}   -- what didn't make the box: on the status line's hover
	-- the step you're on (right-click: skip it)
	local g = guide[1]
	local where = ns.NextWhere(g, true)
	local tip = { g.title or "" }
	if g.sub and g.sub ~= "" then tip[#tip + 1] = g.sub end
	if g.why then tip[#tip + 1] = "Why: " .. g.why end
	-- what the quest needs that its objectives don't say (wowgold.questnotes, from the Classic server's own scripts;
	-- 2026-12-01, the play session: Verog only comes when you kill Kolkar). Not on a hand-in: it's done by then
	local note = g.st and g.st.k ~= "t" and g.st.q and ns.qdb and ns.qdb.notes and ns.qdb.notes[g.st.q] or nil
	if note then tip[#tip + 1] = "Note: " .. note end
	if g.st and g.st.q and g.st.q > 0 then tip[#tip + 1] = "Click: the quest's details" end
	tip[#tip + 1] = "Right-click (or Skip): skip this step. Details > Guide > Undo the last skip brings it back"
	n = n + 1
	-- (several objectives: one a line, the one it goes for first, Guide.lua's stepLines; a spare line in case one
	-- wraps. 2026-11-27, the owner, from a screenshot: the third of "Loot ... · Kill ... · K..." was cut off)
	local many = type(g.lines) == "table" and #g.lines > 1
	y = placeBlock(n, y, YELLOW .. (many and table.concat(g.lines, "\n") or g.title or "") .. "|r", where and { AMBER .. where .. "|r" } or nil,
		{ icon = ns.NextStepIcon(g), card = true, tip = tip, onClick = questDetail(g.st and g.st.q),
			maxLines = many and (#g.lines + 1) or nil,
			onRightClick = function() if ns.GuideSkip then ns.GuideSkip() end end })
	if where then frame.distBlock, frame.distStep = blocks[n], g end
	-- one row of context: the first of these there is
	local ctx = {}
	local q = ns.NextQuestion()
	if q then ctx[#ctx + 1] = { question = q, plain = "The guide asks: " .. q.title } end
	if note then   -- (the step's quest note, before anything else: it's how the step gets done)
		ctx[#ctx + 1] = { text = WHITE .. "Note: |r" .. GREY .. note .. "|r", icon = ICONS.note, wrap = true,
			tip = { "Note", note, "From the Classic server's own data: Forever may differ." }, plain = "Note: " .. note }
	end
	planRows(ctx, g)   -- (a plan leading the guide, a zone you're kept in: click to stop)
	-- a town visit (Visit.lua): where you are in it, the stops after this one
	local vi = ns.VisitInfo and ns.VisitInfo()
	if vi and vi.stops then
		local later, vtip = {}, { vi.head, "Your stops here, the shortest way round from where you came in. They stay in " ..
			"this order as you walk; once they're done the guide sends you back out." }
		for i, s in ipairs(vi.stops) do
			if i > 1 then later[#later + 1] = ns.VisitStopText(s) end
			vtip[#vtip + 1] = string.format("%d. %s", vi.done + i, ns.VisitStopText(s))
		end
		if vi.noRepair then vtip[#vtip + 1] = "No vendor here repairs: repair in the next town that has one." end
		local text = WHITE .. vi.head .. "|r" .. (#later > 0 and (GREY .. " · then " .. table.concat(later, " · ") .. "|r") or "")
		ctx[#ctx + 1] = { text = text, icon = ICONS.visit, tip = vtip, plain = ns.UI.Plain(text) }
	end
	if vi and vi.noRepair and ns.RepairDue and ns.RepairDue() then
		local _, share = ns.RepairDue()
		local t = string.format("Gear at %d%%: no repairer here, repair in the next town", math.floor((share or 0) * 100 + 0.5))
		ctx[#ctx + 1] = { text = GREY .. t .. "|r", icon = ICONS.vendor, tip = { t }, plain = t }
	end
	local near = ns.GuideNearby and ns.GuideNearby()
	if near then   -- a later step right beside you: do it now, not on a walk back
		ctx[#ctx + 1] = { text = WHITE .. "Also here: " .. (near.title or "") .. "|r" .. GREY
			.. " · " .. ns.YardsText(near.yards) .. "|r", icon = ICONS.near,
			tip = { "While you're here: " .. (near.title or ""), near.sub or nil }, onClick = questDetail(near.st and near.st.q),
			plain = string.format("While you're here: %s · %s", near.title or "", ns.YardsText(near.yards)) }
		-- (not said in chat as well: 2026-11-25 review, each new one was printed on top of this row)
	end
	local go = ns.GuideAsYouGo and ns.GuideAsYouGo()
	if go then   -- kill objectives of other quests right around you: as you meet them (Guide.lua)
		local t = {}
		for _, x in ipairs(go) do t[#t + 1] = x.text end
		ctx[#ctx + 1] = { text = GREY .. "As you go: |r" .. WHITE .. table.concat(t, " · ") .. "|r", icon = ICONS.kill,
			tip = { "As you go", "Other quests' mobs are right around you: kill them as you meet them.", table.concat(t, "\n") },
			plain = "As you go: " .. table.concat(t, " · ") }
	end
	-- quests here held for a camp of mobs well over you, back when you're clear of it (Guide.lua's GuideHeld, 2026-11-27)
	local held = ns.GuideHeld and ns.GuideHeld()
	if held then
		local htip = { "Held for now", "Their giver or objectives are in a camp of mobs well over your level: the guide moves on and brings them back then." }
		for _, h in ipairs(held) do htip[#htip + 1] = ns.GuideHeldWords(h) end
		local first = ns.GuideHeldWords(held[1], true) .. (#held > 1 and string.format(" +%d more", #held - 1) or "")
		ctx[#ctx + 1] = { text = GREY .. "Held: |r" .. WHITE .. first .. "|r", icon = ICONS.held, tip = htip,
			onClick = questDetail(held[1].st and held[1].st.q), plain = "Held: " .. first }
	end
	local restock = ns.RestockLine and ns.RestockLine()   -- low on ammo or food with a vendor close by (Services.lua)
	if restock then
		ctx[#ctx + 1] = { text = restock, icon = ICONS.restock, tip = { ns.UI.Plain(restock) }, plain = ns.UI.Plain(restock) }
	end
	-- Mount money: the nodes you can gather that are worth most here (Gold.lua), when nothing else needs the row
	local gather, gl = nil, nil
	if ns.GatherHereLine then gather, gl = ns.GatherHereLine() end
	if gather then
		local gtip = { "Worth gathering here", "Each node's worth at today's prices. Your tracking shows which are up; " ..
			"their tooltips say if one's worth the stop." }
		for _, x in ipairs(gl or {}) do gtip[#gtip + 1] = ns.NodeWords(x.name) end
		ctx[#ctx + 1] = { text = GREY .. gather .. "|r", icon = ICONS.node, tip = gtip, plain = gather }
	end
	if ns.GoalReached and ns.GoalReached(me) then   -- done: what's next (Settings: Next goal ideas)
		ctx[#ctx + 1] = { text = GREEN .. "Goal reached!|r " .. WHITE .. "Pick the next one|r", icon = ICONS.gold,
			tip = { "Goal reached: pick the next one", "Level 60, a crafting milestone, the epic mount... Click: " ..
				ns.SettingPath("goal") },
			onClick = function() if ns.ShowSettings then ns.ShowSettings("goal") end end,
			plain = "Goal reached: pick the next one (" .. ns.SettingPath("goal") .. ")" }
	end
	suggestRows(ctx)   -- (last: a dungeon at its best, an event on, when nothing else needs the row)
	for i, c in ipairs(ctx) do
		if i > 1 then
			more[#more + 1] = c.plain
		elseif c.question then
			n, y = placeQuestion(n, y, c.question)
		else
			n = n + 1
			y = placeBlock(n, y, c.text, nil, { icon = c.icon, row = true, tip = c.tip, onClick = c.onClick,
				wrap = c.wrap, maxLines = c.wrap and 3 or nil })
			frame.ctxRow = blocks[n]   -- (tests)
		end
	end
	-- your bags nearly full (or /gf bags): the least valuable stack, a click sells it at a vendor, shift-click deletes it
	-- (Bags.lua)
	local brow, btip, bx = nil, nil, nil
	if ns.BagsRow then brow, btip, bx = ns.BagsRow() end
	if brow then
		n = n + 1
		y = placeBlock(n, y, WHITE .. brow .. "|r", nil, { icon = ICONS.bags, row = true, tip = btip,
			onClick = function() if ns.BagsClick then ns.BagsClick(bx) end end })
		frame.bagsRow = blocks[n]   -- (tests)
	else
		frame.bagsRow = nil
	end
	-- then, then: muted, one line (each with its detail on hover)
	if guide[2] then
		local t, ttip = {}, { "Then" }
		for gi = 2, #guide do
			local s = guide[gi]
			t[#t + 1] = "then " .. (s.title or "")
			ttip[#ttip + 1] = (s.title or "") .. ((s.sub and s.sub ~= "") and (": " .. s.sub) or "")
		end
		ttip[#ttip + 1] = "Click: the next one's quest details"
		n = n + 1
		y = placeBlock(n, y, GREY .. table.concat(t, " · ") .. "|r", nil,
			{ row = true, tip = ttip, onClick = questDetail(guide[2].st and guide[2].st.q) })
	end
	-- your group's steps (Party.lua: only in a group)
	local party = ns.PartyLines and ns.PartyLines()
	if party then
		local ptip = { "Your group" }
		for _, l in ipairs(party) do ptip[#ptip + 1] = l end
		n = n + 1
		y = placeBlock(n, y, GREY .. "Party: |r" .. WHITE .. table.concat(party, " · ") .. "|r", nil, { row = true, tip = ptip })
	end
	-- the gold race with your party (Fun.lua, 2026-11-30)
	local race, rtip = nil, nil
	if ns.RaceLine then race, rtip = ns.RaceLine() end
	if race then
		n = n + 1
		y = placeBlock(n, y, race, nil, { row = true, tip = rtip })
	end
	-- a quest to drop: only when your log is nearly full (else on hover)
	local max = ns.QuestLogMax and ns.QuestLogMax() or 20
	local full = #log >= max - NEARLY_FULL
	local drop = (ns.GuideOn and ns.GuideOn() and ns.GuideUnneeded) and ns.GuideUnneeded(log) or {}
	-- (or one you've over-levelled that the levelling route no longer sends you to: 2026-11-27, the owner, "If we
	-- over-level an area and the quests are no longer optimal we can drop them")
	local over = {}
	for _, u in ipairs(drop) do if u.over then over[#over + 1] = u end end
	if #drop > 0 and full then
		n, y = placeDrop(n, y, drop)
	elseif #over > 0 then
		n, y = placeDrop(n, y, over)
	elseif #drop > 0 then
		more[#more + 1] = string.format("Not needed in your log: %s (%s)%s", drop[1].e.title or "?", drop[1].why,
			#drop > 1 and string.format(", %d more", #drop - 1) or "")
	end
	-- the status line: level, how far into it, your quest log; Skip and Open at its right
	div = div + 1
	y = placeDivider(div, y)
	local level = UnitLevel and UnitLevel("player") or 1
	local xp, xpMax = UnitXP and UnitXP("player") or 0, UnitXPMax and UnitXPMax("player") or 0
	local pct = (type(xp) == "number" and type(xpMax) == "number" and xpMax > 0) and math.floor(xp / xpMax * 100) or 0
	local listOpen = ns.db.settings.nextQuestsShown == true
	local stip = { string.format("Level %d · %d%% of the way to %d", level, pct, level + 1) }
	if head then stip[#stip + 1] = "Goal: " .. head end
	local mline, mtip = nil, nil   -- Mount money: "38g/100g" (Gold.lua)
	if ns.MountLine then mline, mtip = ns.MountLine() end
	for _, l in ipairs(mtip or {}) do stip[#stip + 1] = l end
	local gl = goldLines(model)
	if #gl > 0 then
		stip[#stip + 1] = "Gold steps (Details > Today):"
		for _, l in ipairs(gl) do stip[#stip + 1] = "  " .. l end
	end
	local live = liveLines(me)
	if #live > 0 then
		stip[#stip + 1] = "Right now:"
		for _, l in ipairs(live) do stip[#stip + 1] = "  " .. ns.UI.Plain(l) end
	end
	for _, l in ipairs(more) do stip[#stip + 1] = l end
	stip[#stip + 1] = string.format("Quests %d/%d · %s to hand in", #log, max, ns.UI.Plain(ns.MoneyShort(gold)))
	stip[#stip + 1] = listOpen and "Click: fold your quests" or "Click: your quests, each with what's left and where to hand it in"
	local _, wOpen = placeButton("Details", 0, y - 3, function() if ns.ShowDetails then ns.ShowDetails("today") end end,
		{ "Details", "Today, Plan and the rest: your goal, the gold steps, the guide's pages and your Settings" }, true)
	local _, wSkip = placeButton("Skip", wOpen + 2, y - 3, function() if ns.GuideSkip then ns.GuideSkip() end end,
		{ "Skip " .. (g.title or "this step"), "Also: right-click the step. Details > Guide > Undo the last skip brings it back" }, true)
	n = n + 1
	y = placeBlock(n, y, string.format("%sL%d · %d%% · Quests %s%d/%d|r%s", GREY, level, pct, full and RED or GREY, #log, max,
		mline and (GREY .. " · |cffd9aa45" .. mline .. "|r") or ""), nil,
		{ row = true, tip = stip, inset = wOpen + wSkip + 8, minH = BTN_H - 4,
			onClick = function()
				ns.db.settings.nextQuestsShown = not (ns.db.settings.nextQuestsShown == true) or nil
				ns.RefreshTracker()
			end })
	frame.status = blocks[n]   -- (tests)
	if listOpen then n, y = placeQuests(n, y, log) end
	return n, y, div
end

-- ---------------------------------------------------------------- the gold plan's box (the guide off)
-- A bank character, 60, the guide off: the box is the gold plan, as before (2026-11-15 layout): your goal reached, the
-- top 3 steps (as on Today), your group, "Right now" while you're killing things, then your quests.
local function goldBox(me, log, gold, model)
	local n, y = 0, 0
	if ns.GoalReached and ns.GoalReached(me) then   -- done: what's next (Settings: Next goal ideas)
		n = n + 1
		y = placeBlock(n, y, GREEN .. "Goal reached!|r " .. WHITE .. "Pick the next one|r", { GREY .. "Level 60, a crafting milestone, the epic mount...|r" },
			{ onClick = function() if ns.ShowSettings then ns.ShowSettings("goal") end end })
	end
	local q = ns.NextQuestion()   -- (the guide on with no steps: still asked)
	if q then n, y = placeQuestion(n, y, q) end
	local near = ns.GuideNearby and ns.GuideNearby()
	if near then
		n = n + 1
		y = placeBlock(n, y, WHITE .. "While you're here: " .. (near.title or "") .. "|r" .. GREY
			.. " · " .. ns.YardsText(near.yards) .. "|r", nil,
			{ icon = ICONS.near, row = true, tip = { "While you're here: " .. (near.title or ""), near.sub or nil },
				onClick = questDetail(near.st and near.st.q) })
	end
	local go = ns.GuideAsYouGo and ns.GuideAsYouGo()
	if go then
		local t = {}
		for _, x in ipairs(go) do t[#t + 1] = x.text end
		n = n + 1
		y = placeBlock(n, y, GREY .. "As you go: |r" .. WHITE .. table.concat(t, " · ") .. "|r", nil,
			{ icon = ICONS.kill, row = true, tip = { "As you go", "Other quests' mobs are right around you: kill them as you meet them." } })
	end
	for i, st in ipairs(model.steps or {}) do
		if i > STEPS then break end
		local m = st.meta or {}
		local title, sub = m.title, m.sub
		if not title and ns.SplitStep then title, sub = ns.SplitStep(st.text) end
		n = n + 1
		y = placeBlock(n, y, string.format("%s%d.|r %s%s|r", YELLOW, st.n or i, WHITE, title or ""),
			sub and { GREY .. ns.UI.Plain(sub) .. "|r" } or nil,
			{ onClick = function()
				if m.action and ns.StepClick then return ns.StepClick(m.action) end
				openToday()
			end })
	end
	local party = ns.PartyLines and ns.PartyLines()   -- your group's steps (Party.lua)
	if party then
		n = n + 1
		y = placeBlock(n, y, GREY .. "Party|r", (function() local t = {} for _, l in ipairs(party) do t[#t + 1] = GREY .. l .. "|r" end return t end)())
	end
	-- the gold race with your party (Fun.lua, 2026-11-30)
	local race, rtip = nil, nil
	if ns.RaceLine then race, rtip = ns.RaceLine() end
	if race then
		n = n + 1
		y = placeBlock(n, y, race, nil, { row = true, tip = rtip })
	end
	-- while you're killing things: is it worth it, and is it busy here
	local live = liveLines(me)
	local restock = ns.RestockLine and ns.RestockLine()   -- low on ammo or food with a vendor close by (Services.lua)
	if restock then table.insert(live, #live + ((ns.PaceLine and ns.PaceLine()) and 0 or 1), restock) end   -- (before the pace, as before)
	if #live > 0 then
		n = n + 1
		y = placeBlock(n, y, GREY .. "Right now|r", live)
	end
	local max = ns.QuestLogMax and ns.QuestLogMax() or 20
	if #log > 0 then
		n = n + 1
		y = placeBlock(n, y, string.format("%sQuests  %s%d/%d|r%s · %s to hand in|r", GREY, #log >= max - NEARLY_FULL and RED or GREY, #log, max,
			GREY, ns.UI.Plain(ns.MoneyShort(gold))), nil)
	end
	local drop = (ns.GuideOn and ns.GuideOn() and ns.GuideUnneeded) and ns.GuideUnneeded(log) or {}
	if #drop > 0 then n, y = placeDrop(n, y, drop) end
	n, y = placeQuests(n, y, log)
	return n, y, 0
end

function ns.RefreshTracker()
	if not ns.db then return end
	if ns.db.settings.questTracker == false or ns.NextExpanded() then   -- off, or open as the full window
		if frame then frame:Hide() end
		return
	end
	if not frame then Build() end
	local me = ns.PlayerName()
	-- the goal and the next steps (the Today model)
	local companion = ns.data and ns.data.plan   -- without it (Goldfang on its own): just your quests
	if companion and ns.SummaryText then pcall(ns.SummaryText, me, GetMoney()) end
	-- "Mount at 40 · 21%": the goal you're working toward and how far along
	local adv = companion and ns.data.plan.advice and ns.data.plan.advice[me]
	local goal = adv and adv.goal
	local head = (goal and goal.name and (goal.name .. (ns.headGoal and (" · " .. ns.UI.Plain(ns.headGoal)) or "")))
		or (ns.headGoal and ns.UI.Plain(ns.headGoal)) or nil
	local model = (companion and ns.summaryModel) or { steps = {} }
	-- the levelling guide (Guide.lua): the step you're on (the arrow points at it), then the two after it. With it, the
	-- guide's box; without, the gold plan's
	local guide = ns.GuideSteps and ns.GuideSteps(3) or {}
	local compact = #guide > 0
	local log, gold = sortedLog()
	local max = ns.QuestLogMax and ns.QuestLogMax() or 20
	frame.questHead = #log > 0 and string.format("Quests  %d/%d · %s to hand in", #log, max, ns.UI.Plain(ns.MoneyShort(gold))) or nil
	-- with the guide on, the list is folded (the steps say what's next): a click opens it, and it stays as you left it.
	-- (2026-11-23: nextQuestsShown, a new key: the first version's nextQuestsOpen had it open for the owner)
	ns.db.settings.nextQuestsOpen = nil
	local folded = ns.db.settings.trackerCollapsed
	-- (the guide's box has your goal on its status line's hover; folded, the title bar says it)
	frame.head:SetText((head and not (compact and not folded)) and ("Next  " .. GREY .. head .. "|r") or "Next")
	frame.mini:SetLabel(folded and "+" or "-")
	frame.openTop:SetShown(folded or not compact)   -- (the guide's box has Open on its status line)
	ns.NextHeader(false)   -- (2026-11-25: the goal row went with the trimmed box; the goal is on the status line's hover)
	frame.distBlock, frame.distStep = nil, nil
	nBtn = 0
	local n, y, div = 0, 0, 0
	if not folded then
		if compact then
			n, y, div = guideBox(me, guide, log, gold, model, head)
		else
			n, y, div = goldBox(me, log, gold, model)
		end
	end
	for i = n + 1, #blocks do blocks[i]:Hide() end
	for k = div + 1, #dividers do dividers[k]:Hide() end
	for k = nBtn + 1, #btns do btns[k]:Hide() end
	if folded then   -- minimised: the title bar only (your goal and how far along)
		frame.body:SetHeight(10)
		frame:SetHeight(ns.UI.TITLE_H + 2)
		frame:Show()
		return
	end
	frame.body:SetHeight(math.max(10, y))
	frame:SetHeight(ns.UI.TITLE_H + 10 + y)
	frame:Show()
end

local pending = false
local function later()
	if pending then return end
	pending = true
	C_Timer.After(2, function() pending = false; pcall(ns.RefreshTracker) end)   -- at most every 2 s (money, bags, XP)
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "QUEST_LOG_UPDATE", "QUEST_ACCEPTED", "QUEST_REMOVED", "QUEST_TURNED_IN",
	"UNIT_QUEST_LOG_CHANGED", "ZONE_CHANGED_NEW_AREA", "PLAYER_MONEY", "BAG_UPDATE_DELAYED", "PLAYER_XP_UPDATE" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event)
	if not ns.db then return end
	if event == "PLAYER_LOGIN" then pcall(ns.RefreshTracker) else later() end
end)

-- the crowd meter samples every 10 s: the "Right now" lines follow it
local prevCrowd = ns.OnCrowdSample
ns.OnCrowdSample = function()
	if prevCrowd then prevCrowd() end
	if ns.db then later() end
end
