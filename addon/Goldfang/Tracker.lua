-- Goldfang quest tracker (2026-11-15: the owner asked for quest help in the app): your quest log with each quest's
-- objectives and progress, what it pays (Quests.lua: Classic gold and XP), and where to go next: the mobs, items or
-- objects still to do, or who to hand it in to. Your current zone's quests first. Click a quest for its detail on the
-- Quests tab. Read-only: it reads the quest log and never changes it. Settings: Quest tracker.
local _, ns = ...

-- one palette for the box (2026-12-07, UI step 2): six roles, one color each, for every part of it (the card, the
-- context rows, the loop strip, the spine, the status line). No color by the kind of thing named (the step's icon says
-- that): in 250 px, more colors read as noise
local PAL = {
	now = { "ffd200", 1, 0.82, 0 },            -- the step you're on: what to do
	where = { "e8c070", 0.91, 0.75, 0.44 },    -- where it is, the loop's phase you're in, mount money; the card's amber
	text = { "ffffff", 1, 1, 1 },              -- the context rows' words
	muted = { "8d8b85", 0.55, 0.55, 0.52 },    -- later, labels, the status line
	done = { "5fbf5f", 0.37, 0.75, 0.37 },     -- done: objectives, the finished quests' XP waiting for its hand-ins
	warn = { "e06060", 0.88, 0.38, 0.38 },     -- needs you: the log nearly full, "click again"
	card = { "ffb326", 1, 0.70, 0.15 },        -- behind the step you're on (at 24%); its edge (at 55%) below
	edge = { "ffcc4d", 1, 0.80, 0.30 },
}
ns.NextPalette = PAL   -- (tests)
local function hex(k) return "|cff" .. PAL[k][1] end
local GREY, WHITE, GREEN, YELLOW, RED = hex("muted"), hex("text"), hex("done"), hex("now"), hex("warn")
local AMBER = hex("where")   -- the step you're on: its who and how far
local W, LINE, ICON = 250, 13, 16
local RAIL, RAIL_TOP = 28, 36   -- the tabs' strip at the box's left: how wide, and from where (under the corner mark)
local ICON_BIG, PAD, ROW_GAP, BAR = 18, 7, 2, 3             -- the step you're on: its icon and inner padding; one-line rows' gap
local CARD, EDGE = { PAL.card[2], PAL.card[3], PAL.card[4], 0.24 }, { PAL.edge[2], PAL.edge[3], PAL.edge[4], 0.55 }

local secret = ns.Secret

-- a font string's text, or a texture's file, set only when it changes (the box is redrawn after every guide pass; the
-- arrow does the same since 0.29.43)
local function setText(fs, s)
	s = s or ""
	if fs.gfText ~= s then fs.gfText = s; fs:SetText(s) end
end
local function setTexture(t, file)
	if t.gfFile ~= file then t.gfFile = file; t:SetTexture(file) end
end
-- how wide a font string's text is: the game's measure, else (a client that gives none) a rough one by its length
local function textWidth(fs, s, size)
	local w = fs and fs.GetStringWidth and fs:GetStringWidth()
	if type(w) == "number" and w > 0 then return w end
	local _, chars = ns.UI.Plain(s or ""):gsub("[^\128-\191]", "")   -- (letters, not bytes: "·" is two)
	local _, icons = (s or ""):gsub("|T", "")   -- (an icon in the text: its 12 px and a gap)
	return chars * (size or 10) * 0.46 + icons * 13
end

-- your quest log: {id, title, level, complete, objectives = {{text, done, type, have, need}}}, either API style the
-- client has (type, "monster", "item", "object" or another, and the counts: how an objective is matched to the quest's
-- mobs and items on a client in another language, ns.ObjectiveTargets; 2026-11-30)
-- (read again only when it may have changed: ns.KeptKey, Core.lua. 2026-12-05, the owner's profiler running round the
-- Barrens with 35 quests: the guide, the minimap's pins, the Next box and the buttons each read the whole log, ~3 times
-- a second, 105 calls to the game a time. Each caller gets its own list, the entries shared)
local logKept, logKey
local logSig, logVersion = nil, 0
-- the log's version: the same number while what's in it is the same (its quests, which are done, their objectives), for
-- what's worked out from your log and kept till it changes (2026-12-06, the owner's profiler at 23 in the Barrens: the
-- target row and button looked through every quest's mobs each second). Read after ns.QuestLogEntries
function ns.QuestLogVersion() return logVersion end
function ns.QuestLogEntries()
	local key = ns.KeptKey and ns.KeptKey()
	if key and key == logKey and logKept then
		local out = {}
		for i, e in ipairs(logKept) do out[i] = e end
		return out
	end
	local out = ns.QuestLogRead()
	-- (what it holds: a new version only when a quest, its being done or an objective changed, ns.QuestLogVersion)
	local sig = {}
	for _, e in ipairs(out) do
		sig[#sig + 1] = e.id .. (e.complete and "+" or "-")
		for _, o in ipairs(e.objectives) do
			local t = (type(o.have) == "number" and not secret(o.have) and o.have) or (type(o.text) == "string" and not secret(o.text) and o.text) or ""
			sig[#sig + 1] = (o.done and "1" or "0") .. t
		end
	end
	sig = table.concat(sig, "|")
	if sig ~= logSig then logSig, logVersion = sig, logVersion + 1 end
	logKept, logKey = nil, nil
	if key then
		logKept, logKey = {}, key
		for i, e in ipairs(out) do logKept[i] = e end
	end
	return out
end
function ns.QuestLogRead()
	local out = {}
	local Q = C_QuestLog
	local n = (Q and Q.GetNumQuestLogEntries and Q.GetNumQuestLogEntries()) or 0
	for i = 1, n do
		local id, title, level, header, complete, failed
		if Q and Q.GetInfo then
			local info = Q.GetInfo(i)
			if info then
				id, title, level, header = info.questID, info.title, info.level, info.isHeader
				complete = Q.IsComplete and id and Q.IsComplete(id) or false
				failed = Q.IsFailed and id and Q.IsFailed(id) or false
			end
		end
		if id and not header and not secret(id) then
			-- (the level the game shows: over the data's for gray and XP cuts, QuestDB.lua's ns.QuestLogLevel)
			if ns.QuestLogLevel and type(level) == "number" and not secret(level) then ns.QuestLogLevel(id, level) end
			local objs = {}
			if Q and Q.GetQuestObjectives then
				for _, o in ipairs(Q.GetQuestObjectives(id) or {}) do
					objs[#objs + 1] = { text = o.text, done = o.finished, type = type(o.type) == "string" and o.type or nil,
						have = type(o.numFulfilled) == "number" and o.numFulfilled or nil,
						need = type(o.numRequired) == "number" and o.numRequired or nil }
				end
			end
			out[#out + 1] = { id = id, title = title, level = level, complete = complete and true or false, objectives = objs,
				failed = (failed == true) or nil }
		end
	end
	return out
end

-- where to go next for a quest in your log: "Hand in: Thork (The Barrens 51.5, 30.9)", "Galak Scout: Thousand Needles 33, 39"
function ns.QuestNext(entry)
	local q = ns.Quest and ns.Quest(entry.id)
	-- (its time ran out, or its escort died: nothing out there counts for it any more; one the data doesn't have too)
	if entry.failed then return ns.T("Failed: abandon it and take it again"), nil end
	if not q then return nil, nil end
	if entry.complete then
		local n = q.finish and q.finish[1] and q.finish[1][1] and ns.QNpc(q.finish[1][1])
		local o = not n and q.finish and q.finish[2] and q.finish[2][1] and ns.QObject(q.finish[2][1])
		local who = n or o
		if who then
			local where, zone = ns.QWhere(who)
			-- (in the client's language once known, Locale.lua: a Next box's words, matched by nothing)
			local nm = n and ns.LocalNpc and ns.LocalNpc(n.id, n.name) or who.name
			return ns.TF("Hand in: {1}", nm) .. (where and (" (" .. where .. ")") or ""), zone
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
		if src then
			local fromN = src.kind == "n"
			cands[#cands + 1] = { name = it.name, spawns = src.spawns, zone = src.zone, from = src.name, key = "i" .. iid,
				shown = ns.LocalItem and ns.LocalItem(iid, it.name) or it.name,
				fromShown = fromN and ns.LocalNpc and ns.LocalNpc(src.id, src.name) or src.name }
		end
	end
	local pick = cands[1]
	for _, c in ipairs(cands) do
		if target and c.key == target.key then pick = c; break end
		if not target and c.name and open and open:find(c.name, 1, true) then pick = c; break end
	end
	if not pick then return nil, nil end
	local where, zone = ns.QWhere(pick, q.zone)
	local shown = pick.shown or (pick.key and pick.key:sub(1, 1) == "n" and ns.LocalNpc and ns.LocalNpc(pick.id, pick.name)) or pick.name
	return (pick.from and ns.TF("{1} for {2}", pick.fromShown or pick.from, shown) or shown) .. (where and (": " .. where) or ""), zone
end

local frame, blocks = nil, {}
local stale = false   -- (something changed since the box was last drawn: later(), below)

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
		ns.NextHover(true)   -- (faded in a fight: full again while you look)
		local tip = ns.UI.TipWithCut(self.tip, self.title)
		if not (tip and GameTooltip) then return end
		GameTooltip:SetOwner(self, "ANCHOR_LEFT")
		ns.UI.TipLines(tip)
		GameTooltip:Show()
	end)
	b:SetScript("OnLeave", function() ns.NextHover(false); if GameTooltip then GameTooltip:Hide() end end)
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
	local bar = UI.TitleBar(frame, "Guide", function()
		local p, _, rel, x, y = frame:GetPoint(1)
		ns.db.settings.tracker = { point = p, rel = rel, x = x, y = y }
		-- (the target buttons under it come along at once: 2026-12-01 in game, the owner: "when I move the window it
		-- disconnects". They're placed by the box's position, not anchored to it: Buttons.lua)
		if ns.UpdateTargetRow then pcall(ns.UpdateTargetRow) end
	end, true)
	frame.head = bar.title
	-- x: off; -: just the title bar. (The way back said where you'll look for it: the minimap button, Details' title bar,
	-- a key. 2026-12-14, the owner: "When i close the guide box theres no easy way to get it back without going to
	-- settings"; "yes build all four")
	local close = UI.TextButton(bar, "x", function()
		ns.db.settings.questTracker = false
		frame:Hide()
		if ns.Print then ns.Print("Guide box hidden. Click the Goldfang button on the minimap to bring it back.") end
		if ns.RefreshDetails then ns.RefreshDetails() end
	end)
	close:SetPoint("RIGHT", -2, 0)
	local function tipOn(b, title, text)
		b:SetScript("OnEnter", function(self)
			GameTooltip:SetOwner(self, "ANCHOR_TOP")
			GameTooltip:AddLine(title, 1, 0.82, 0)
			GameTooltip:AddLine(text, 0.9, 0.9, 0.9, true)
			GameTooltip:Show()
		end)
		b:SetScript("OnLeave", function() GameTooltip:Hide() end)
	end
	tipOn(close, "Hide the guide box", "Click the Goldfang button on the minimap to bring it back.")
	local mini = UI.TextButton(bar, ns.db.settings.trackerCollapsed and "+" or "-", function()
		ns.db.settings.trackerCollapsed = not ns.db.settings.trackerCollapsed
		ns.RefreshTracker()
	end)
	mini:SetPoint("RIGHT", close, "LEFT", -2, 0)
	tipOn(mini, "Fold the guide box", "Folds it to its title bar; click again to open it. To hide it, use the x.")
	frame.mini = mini
	-- the tabs, icons down the box's left side: the leveling guide, the gold one, and a profession's (2026-12-14, the
	-- owner: "Maybe the tab should be gold focused? the gold guide, and the leveling guide?"; 2026-12-26: "tabs on the left
	-- side for leveling/gold/profession (maybe icon based instead of full text)"). Kept as you left it; in a fight, Leveling
	local rail = CreateFrame("Frame", nil, frame, "BackdropTemplate")
	rail:SetWidth(RAIL)
	rail:SetPoint("TOPRIGHT", frame, "TOPLEFT", 1, -RAIL_TOP)
	rail:EnableMouse(true)
	UI.Flat(rail, { 0.05, 0.05, 0.06, 0.6 }, { 0.2, 0.2, 0.22, 0.6 })
	frame.rail = rail
	frame:SetClampRectInsets(-RAIL, 0, 13, 0)   -- (the tabs stay on the screen with the box)
	local function tab(key, label, text)
		local b = CreateFrame("Button", nil, rail)
		b:SetSize(RAIL - 2, RAIL - 2)
		b.icon = b:CreateTexture(nil, "ARTWORK")
		b.icon:SetSize(RAIL - 8, RAIL - 8)
		b.icon:SetPoint("CENTER", 1, 0)
		b.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
		b.line = b:CreateTexture(nil, "OVERLAY")
		b.line:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], 1)
		b.line:SetWidth(2)
		b.line:SetPoint("TOPLEFT")
		b.line:SetPoint("BOTTOMLEFT")
		function b:SetActive(on)
			self.line:SetShown(on)
			self.icon:SetAlpha(on and 1 or 0.45)
			if self.icon.SetDesaturated then self.icon:SetDesaturated(not on) end
		end
		b:SetScript("OnClick", function()
			ns.db.settings.boxTab = key
			ns.RefreshTracker()
			if ns.ProfPC and ns.ProfPC.open then pcall(ns.ProfCoachRefresh) end   -- (its panel, the same list: one or the other)
		end)
		tipOn(b, label, text)
		return b
	end
	frame.tabLevel = tab("level", "Leveling", "The guide's next steps and your quests. The arrow points to them.")
	frame.tabGold = tab("gold", "Gold", "Your gold steps: your mount money, what to post or mail, flips, your crafting climb " ..
		"and the best gold for your level. In a fight it's Leveling. The arrow points to the first step with a place to go.")
	setTexture(frame.tabLevel.icon, "Interface\\Icons\\INV_Misc_Map_01")
	setTexture(frame.tabGold.icon, "Interface\\Icons\\INV_Misc_Coin_01")
	frame.tabProf = tab("prof", "Professions", "One profession's steps, in order: what to buy, fetch, smelt and make. They stay here at the " ..
		"bank, at the auction house and in any profession window. Pick which profession at the top. The arrow points to the first step with a place to go.")
	frame.bar = bar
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
		local ok, left, right = pcall(ns.NextPlaceTexts, g)
		-- (set only when it changed: rounded yards and time change a few times a walk, 2026-12-07)
		if ok and left then setText(b.body, left); setText(b.dist, right) end
	end)
	frame:SetScript("OnEnter", function() ns.NextHover(true) end)
	frame:SetScript("OnLeave", function() ns.NextHover(false) end)
	local t = ns.db.settings.tracker
	-- default: left of where Blizzard's quest tracker sits (2026-11-15 review: it covered it); drag to move
	frame:SetPoint(t and t.point or "TOPRIGHT", UIParent, t and t.rel or "TOPRIGHT", t and t.x or -330, t and t.y or -240)
end

-- 2026-11-15 layout: this box is the on-screen "next steps" view. Your goal, the top 3 steps (as on Today), the grind
-- and crowd lines while you're killing things, then your quests. Settings: Next box.
local STEPS = 3
local QUESTS_SHOWN = 6

-- (since 2026-12-03 this box never steps aside for a window: the old middle window's corner and place calls went
-- 2026-12-08, unused)

-- opts: questID or onClick (a click), icon (a texture at the left), tip (lines for the tooltip: the first in gold), and
-- the row's shape:
--   card  the step you're on: a lit amber card with an edge, PAD inside, a bigger icon and font, a little space round it
--   row   a one-line row: the icon and its line centred together, ROW_GAP to the next (the later steps, gold, pace)
--   wrap  (with row) its line may take two
-- onRightClick (a right-click: the step you're on, skip), inset (px kept clear at its right: buttons), minH (at least
-- this tall), maxLines (with card or wrap: how many lines it may take, 2 if not given)
--   (neither: a block as before, a title and lines under it)
-- Returns the y the next one goes at.
-- a gold step's items under its title: an icon each with how many, as your bags and bank show them, a line for each group
-- behind its label ("For your crafts", "Sell on the AH"); hovering one shows the item. (2026-12-23, the owner on the bank
-- step's paragraph: "the layout of this isn't very user friendly")
local CELL, CELL_GAP, LABEL_W, CELL_ROWS = 20, 4, 88, 3
local BAR_H, BAR_GAP, BAR_MAX = 17, 2, 6   -- (as a list: a bar an item, this many a group, then "+5 more")
local function clearItems(b)
	if b.take then b.take:Hide() end
	if not b.itemsOn then return end
	b.itemsOn = nil
	for _, c in ipairs(b.cells) do c:Hide() end
	for _, l in ipairs(b.labels) do l:Hide() end
end
local function cell(b, i)
	local c = b.cells[i]
	if c then return c end
	c = CreateFrame("Button", nil, b)
	c:SetSize(CELL, CELL)
	c.icon = c:CreateTexture(nil, "ARTWORK")
	c.icon:SetPoint("LEFT")
	c.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
	c.count = c:CreateFontString(nil, "OVERLAY", "NumberFontNormalSmall")
	-- (the step's own click; the right button keeps an item it says to sell, or lets go of one you keep: ns.KeepItem)
	c:RegisterForClicks("LeftButtonUp", "RightButtonUp")
	c:SetScript("OnClick", function(self, button)
		if button ~= "RightButton" then return b:GetScript("OnClick")(b, "LeftButton") end
		if not self.keep then return end
		local on = self.keep == "keep"
		if on then ns.Print("Keeping " .. ns.ItemName(self.item) .. ": Goldfang won't say to sell it. Details > Gold lists what you keep.") end
		ns.KeepItem(self.item, on)
	end)
	c:SetScript("OnEnter", function(self)
		ns.NextHover(true)
		if not (GameTooltip and self.item) then return end
		GameTooltip:SetOwner(self, "ANCHOR_LEFT")
		if GameTooltip.SetItemByID then GameTooltip:SetItemByID(self.item) end
		GameTooltip:AddLine(string.format("%s: %d", self.what, self.qty), 1, 0.82, 0, true)
		if self.keep then
			GameTooltip:AddLine(self.keep == "keep" and "Right-click: keep it, and never be told to sell it" or "Right-click: stop keeping it", 0.55, 0.54, 0.52, true)
		end
		GameTooltip:Show()
	end)
	c:SetScript("OnLeave", function() ns.NextHover(false); if GameTooltip then GameTooltip:Hide() end end)
	b.cells[i] = c
	return c
end
local function label(b, i)
	local l = b.labels[i]
	if l then return l end
	l = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	l:SetJustifyH("LEFT")
	l:SetWordWrap(false)
	b.labels[i] = l
	return l
end
-- a cell as an icon with its count in the corner, or as a bar: a small icon, the item's name, the count at its right
-- (Settings > Display > Items on the Gold tab; 2026-12-23, the owner: "a small icon for the item and the text, even as
-- bars would be clear for users")
local function shapeCell(c, bar)
	if c.bar == bar then return end
	c.bar = bar
	c.count:ClearAllPoints()
	if bar and not c.name then
		c.bg = c:CreateTexture(nil, "BACKGROUND")
		c.bg:SetAllPoints()
		c.bg:SetColorTexture(1, 1, 1, 0.07)
		c.name = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		c.name:SetJustifyH("LEFT")
		c.name:SetWordWrap(false)
		c.name:SetPoint("LEFT", BAR_H + 5, 0)
		c.name:SetPoint("RIGHT", -34, 0)
	end
	if c.name then c.name:SetShown(bar); c.bg:SetShown(bar) end
	if bar then
		c:SetSize(W - 24, BAR_H)
		c.icon:SetSize(BAR_H, BAR_H)
		c.count:SetPoint("RIGHT", -5, 0)
	else
		c:SetSize(CELL, CELL)
		c.icon:SetSize(CELL, CELL)
		c.count:SetPoint("BOTTOMRIGHT", 2, -1)
	end
end

-- under block i, which placeBlock has just put down; returns the y under it all
local placeBars
local function placeItems(i, title, groups, note)
	local b = blocks[i]
	-- (what each craft should make is said beside it: as a list, whatever the setting. 2026-12-29, the owner: both)
	local asList = ns.db.settings.goldList == true or groups[1] ~= nil and groups[1].items[1] ~= nil and groups[1].items[1].gain ~= nil
	b.cells, b.labels, b.itemsOn = b.cells or {}, b.labels or {}, true
	local top, n, nl = b.h + 3, 0, 0
	if asList then top, n, nl = placeBars(b, title, groups, top) end
	for _, g in ipairs(asList and {} or groups) do
		local left = 8
		if g.label then
			nl = nl + 1
			local l = label(b, nl)
			l:ClearAllPoints()
			l:SetPoint("TOPLEFT", left, -(top + 4))
			l:SetWidth(LABEL_W - 4)
			setText(l, GREY .. g.label .. "|r")
			l:Show()
			left = left + LABEL_W
		end
		local across = math.max(1, math.floor((W - 16 - left + CELL_GAP) / (CELL + CELL_GAP)))
		local shown = math.min(#g.items, across * CELL_ROWS)
		if shown < #g.items then shown = shown - 1 end   -- (room for "+5")
		for k = 1, shown do
			local x = g.items[k]
			n = n + 1
			local c = cell(b, n)
			shapeCell(c, false)
			c.item, c.qty, c.what, c.keep = x.item, x.qty or 1, g.label or title, g.sell and "keep" or x.kept and "kept" or nil
			setTexture(c.icon, ns.UI.ItemIcon(x.item))
			setText(c.count, c.qty > 1 and tostring(c.qty) or "")
			c:ClearAllPoints()
			c:SetPoint("TOPLEFT", left + (k - 1) % across * (CELL + CELL_GAP), -(top + math.floor((k - 1) / across) * (CELL + CELL_GAP)))
			c:Show()
		end
		if shown < #g.items then
			nl = nl + 1
			local l = label(b, nl)
			l:ClearAllPoints()
			l:SetPoint("TOPLEFT", left + shown % across * (CELL + CELL_GAP), -(top + math.floor(shown / across) * (CELL + CELL_GAP) + 4))
			l:SetWidth(CELL + CELL_GAP)
			setText(l, GREY .. "+" .. (#g.items - shown) .. "|r")
			l:Show()
			shown = shown + 1
		end
		top = top + math.ceil(shown / across) * (CELL + CELL_GAP)
	end
	if note then
		nl = nl + 1
		local l = label(b, nl)
		l:ClearAllPoints()
		l:SetPoint("TOPLEFT", 8, -top)
		l:SetWidth(W - 24)
		setText(l, GREY .. note .. "|r")
		l:Show()
		top = top + LINE + 1
	end
	for k = n + 1, #b.cells do b.cells[k]:Hide() end
	for k = nl + 1, #b.labels do b.labels[k]:Hide() end
	b:SetHeight(top)
	b.h = top
	return b.top + top + 6
end

-- placeItems as a list: a line for each group's label, then a bar an item; returns the y under them and how many cells and
-- labels it used
placeBars = function(b, title, groups, top)
	local n, nl = 0, 0
	local function words(text)
		nl = nl + 1
		local l = label(b, nl)
		l:ClearAllPoints()
		l:SetPoint("TOPLEFT", 8, -(top + 1))
		l:SetWidth(W - 24)
		setText(l, GREY .. text .. "|r")
		l:Show()
		top = top + LINE + 3
	end
	for _, g in ipairs(groups) do
		if g.label then words(g.label) end
		local shown = #g.items <= BAR_MAX + 1 and #g.items or BAR_MAX   -- (never "+1 more": that one fits its line)
		for k = 1, shown do
			local x = g.items[k]
			n = n + 1
			local c = cell(b, n)
			shapeCell(c, true)
			c.item, c.qty, c.what, c.keep = x.item, x.qty or 1, g.label or title, g.sell and "keep" or x.kept and "kept" or nil
			setTexture(c.icon, ns.UI.ItemIcon(x.item))
			setText(c.name, (ns.ItemName(x.item)))
			setText(c.count, "x" .. c.qty .. ((x.gain or 0) >= 1 and "  +" .. ns.UI.PlainShort(x.gain) or ""))
			c.name:SetPoint("RIGHT", (x.gain or 0) >= 1 and -96 or -34, 0)
			c:ClearAllPoints()
			c:SetPoint("TOPLEFT", 8, -top)
			c:Show()
			top = top + BAR_H + BAR_GAP
		end
		if shown < #g.items then words("+" .. (#g.items - shown) .. " more: point at the step") end
		top = top + 2
	end
	return top, n, nl
end

-- the bank steps' buttons, at the bank: a step's items into your bags, or out of them (Holdings.lua's BankTake, BankPut)
local lastTake = {}
local MOVES = { take = { "Take out", "Taking..." }, put = { "Put in", "Putting in..." } }
local function placeTake(b, groups, way)
	if not (ns.BankOpen and ns.BankOpen()) then return end
	local t = b.take
	if not t then
		t = ns.UI.TextButton(b, "Take out", function()
			if ns.BankTaking() then return end
			-- (the plan as of now: drawn from one up to PLAN_SOON old, a second click could take what's in your bags already)
			local w = b.take.way
			lastTake[w] = nil
			ns.PlanAgain()
			if lastTake[w] then (w == "put" and ns.BankPut or ns.BankTake)(lastTake[w].items) end
		end)
		t:SetHeight(18)
		t:SetPoint("TOPRIGHT", -4, 2)
		local bg = t:CreateTexture(nil, "BACKGROUND")
		bg:SetAllPoints()
		bg:SetColorTexture(1, 0.82, 0, 0.14)
		b.take = t
	end
	lastTake[way], t.way = t, way
	t.items = {}
	for _, g in ipairs(groups) do
		for _, x in ipairs(g.items) do t.items[#t.items + 1] = x end
	end
	t:SetLabel(MOVES[way][ns.BankTaking() == way and 2 or 1])
	t:Show()
end

local function placeBlock(i, y, titleText, lines, opts)
	local b = block(i)
	clearItems(b)
	opts = opts or {}
	b.questID, b.onClick, b.tip, b.onRightClick = opts.questID, opts.onClick, opts.tip, opts.onRightClick
	local card = opts.card == true
	local isz = card and ICON_BIG or ICON
	local pad = card and PAD or 0
	if card then y = y + 3 end
	if b.bodyWrap ~= true then b.body:SetWordWrap(true); b.bodyWrap = true end   -- (the card turns it off: placeCard)
	b.icon:SetShown(opts.icon ~= nil)
	b.icon:SetSize(isz, isz)
	b.icon:ClearAllPoints()
	if opts.icon then setTexture(b.icon, opts.icon) end
	-- (a block that was the card: its checklist, done line and distance go)
	for _, r in ipairs(b.checks or {}) do
		if r.name then r.name:Hide() end
		r.count:Hide()
	end
	if b.doneLine then b.doneLine:Hide() end
	if b.dist then b.dist:Hide() end
	b.cardText, b.lines = nil, nil
	b.title:Show()
	b.hl:SetShown(card)
	for _, e in ipairs(b.edges) do e:SetShown(card) end
	b.title:SetFontObject(card and "GameFontNormal" or "GameFontNormalSmall")
	local lineH = card and LINE + 3 or LINE
	local indent = pad + (opts.icon and (isz + 5) or 0)
	-- the step you're on wraps to two lines (2026-11-25 review: one line in 250 px cut a long step's end off, and the end
	-- is its count, "0/8"); the other rows stay one line each, but a question the guide asks (wrap: 2026-11-25, its
	-- detail on hover now, the question itself has to be read whole)
	-- (a step of several objectives takes a line each: maxLines, 2026-11-27)
	-- (every row since 2026-12-23, the owner: "these end in ... but there's no way to show what the full text says", then
	-- "Big Bear Steak until 150 (ab...": two lines when it needs them. Not the status line: buttons stand at its right)
	local two = card or not opts.inset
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
	setText(b.title, titleText or "")
	-- (its width before it's measured: a reused row kept the last one's, and lines that wrap read as one. 2026-12-14,
	-- the owner's Gold tab, "gold tab breaks": its rows over one another)
	b.body:SetWidth(W - 16 - indent - pad - ((opts.icon or card) and 0 or 8))
	setText(b.body, table.concat(lines or {}, "\n"))
	local hasBody = lines ~= nil and #lines > 0
	b.body:SetShown(hasBody)
	local bodyH = hasBody and (b.body.GetStringHeight and b.body:GetStringHeight() or 0) or 0
	bodyH = hasBody and math.max(#lines * LINE, (type(bodyH) == "number" and bodyH) or 0) or 0
	local titleH = lineH
	if two then   -- (as tall as its text: one line or two, or a line for each it was given, up to maxLines)
		local _, breaks = (titleText or ""):gsub("\n", "")
		local sh = b.title.GetStringHeight and b.title:GetStringHeight()
		titleH = math.min(maxLines, breaks + 1) * lineH
		if type(sh) == "number" and sh > lineH then titleH = math.max(titleH, math.min(maxLines * lineH, sh + 3)) end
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
-- (for the profession tab, ProfBox.lua: the box's rows, a step's items under it and the bank step's button)
ns.BoxParts = { block = placeBlock, items = placeItems, take = function(i, groups, way) placeTake(blocks[i], groups, way) end,
	W = W, frame = function() return frame end }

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
	local pct, name = (goal and goal.headPct) or ns.headGoalPct, goal and goal.name   -- (headPct: the mount's, no companion)
	if goal and goal.right then
		h.right:SetText(GREY .. goal.right .. "|r")
	elseif pct then
		h.right:SetText(GREY .. string.format("level %d · %d%%", level, pct) .. "|r")
	else
		local xp, max = UnitXP and UnitXP("player") or 0, UnitXPMax and UnitXPMax("player") or 0
		pct = max > 0 and math.floor(xp / max * 100) or 0
		h.right:SetText(GREY .. string.format("%d%% to %d", pct, level + 1) .. "|r")
	end
	h.left:SetText(WHITE .. (name or string.format("Level %d", level)) .. "|r")
	-- (the goal whole, before your level: "Epic mount at 60: 500g / 1..." beside "level 60 · 50%". 2026-12-24, the play
	-- review's pictures)
	if name and not goal.right and #ns.UI.Plain(name) > 28 then h.right:SetText(GREY .. pct .. "%|r") end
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
	catchup = "Interface\\Icons\\INV_Scroll_03",   -- (starting from here: the catch-up card)
	held = "Interface\\Icons\\INV_Misc_PocketWatch_01",
	drop = "Interface\\Buttons\\UI-GroupLoot-Pass-Up",   -- (a quest to drop: the loop roll's pass)   -- (a quest held for a camp over you: later)
	open = "Interface\\Buttons\\UI-MinusButton-Up", closed = "Interface\\Buttons\\UI-PlusButton-Up",
}
ns.NextIcons = ICONS   -- (tests)

-- a guide step's icon: what you do there
function ns.NextStepIcon(g)
	local k = g and g.st and g.st.k
	local sp = g and g.special
	if sp then
		if sp.item and ns.ItemIcon(sp.item) then return ns.ItemIcon(sp.item) end
		return ICONS[k] or ICONS.map
	end
	if k == "c" then
		local w = g.where
		return (w and w.npc) and ICONS.kill or ICONS.collect
	end
	return ICONS[k] or ICONS.map
end

-- where the step is, for its second line: "who · 320 yd · ~40 s" (by the arrow; 2026-12-07, the owner approved time
-- next to distance), "who · here" once you're there, else "who · zone 62.4, 37.7" (coords: with its coordinates, one
-- decimal as everywhere), else its sub. The card's place line is the place, the yards and the time, and nothing else
-- (2026-12-07): the coordinates are on its hover
local HERE_YD = 10   -- yards: you're there (the arrow's tick)
-- (UI step 2: in two halves, who and the rest, ns.NextWhereParts; the card shows the rest at its right, never cut off)
function ns.NextWhereParts(g, coords)
	local w = g and (g.where or (g.special and g.special.where))
	if not w then return nil, (g and g.sub ~= "" and g.sub) or nil end
	local who = w.who and w.who ~= "" and w.who or nil
	-- (downstairs or upstairs, one that walks a path: Guide.lua's pt.floor and pt.walks, QuestDB.lua's words)
	if who and ns.WhoWords then who = ns.WhoWords(w, who) elseif who and w.walks then who = who .. " (walks a path)" end
	local parts = {}
	local yards = ns.ArrowBearing and ns.ArrowBearing(w)
	if type(yards) == "number" then
		if yards <= HERE_YD then
			parts[#parts + 1] = ns.T("here")
		else
			-- (the arrow's walk when it goes a way round: the same yards and time as the arrow, not the straight line)
			local walk, slow
			if ns.ArrowWalkYards then walk, slow = ns.ArrowWalkYards(w) end
			if walk and walk > yards then yards = walk end
			-- (rounded as the arrow rounds them, so the two read the same)
			if ns.ArrowRoundYards then yards = ns.ArrowRoundYards(yards) end
			parts[#parts + 1] = ns.YardsText(yards)
			local t = ns.WalkTimeText and ns.WalkTimeText(math.max(yards, slow or 0))
			if t then parts[#parts + 1] = t end
		end
	else
		local zone = w.area and ns.ZoneShown and ns.ZoneShown(w.area)
		local at = coords and type(w.x) == "number" and type(w.y) == "number" and string.format("%.1f, %.1f", w.x, w.y) or nil
		if zone then parts[#parts + 1] = zone .. (at and (" " .. at) or "") elseif at then parts[#parts + 1] = at end
	end
	if not who and #parts == 0 then return nil, (g.sub ~= "" and g.sub) or nil end
	return who, #parts > 0 and table.concat(parts, " · ") or nil
end
function ns.NextWhere(g, coords)
	local who, rest = ns.NextWhereParts(g, coords)
	if who and rest then return who .. " · " .. rest end
	return who or rest
end

-- how sure the guide is of a step's spot (2026-12-07, the owner approved, as a small icon): "data" the quest data's,
-- "learned" found by players (Learn.lua's spawns; GuideText.lua's pt.learned), "unknown" no known spot, so near its
-- giver (pt.unknown), "dungeon" inside a dungeon, the arrow at its entrance (pt.floor "i"). nil for a step that isn't
-- a quest's (travel, a trainer). Its icon (game art Classic has) and the one plain line its hover says
local SURE = {
	data = { "Interface\\Icons\\INV_Misc_Map_01", "Where it is: from the quest data." },
	learned = { "Interface\\Icons\\INV_Misc_GroupNeedMore", "Where it is: found by players, where it's been seen in play." },
	unknown = { "Interface\\Icons\\INV_Misc_QuestionMark", "No exact spot in our data yet: look around here. Your play helps fill this in." },
	dungeon = { "Interface\\Icons\\INV_Misc_Key_03", "Inside a dungeon: the arrow goes to its entrance." },
}
ns.NextSureIcons = SURE   -- (tests)
function ns.WhereSure(g)
	local w = g and not g.special and g.where
	if not w then return nil end
	if w.floor == "i" or w.dungeon then return "dungeon" end
	if w.unknown then return "unknown" end
	if w.learned then return "learned" end
	return "data"
end
-- the card's place line, as shown: ns.NextWhere's words in amber and the how-sure icon at its end
function ns.NextPlaceLine(g)
	local where = ns.NextWhere(g, true)
	if not where then return nil end
	local s = SURE[ns.WhereSure(g) or ""]
	return AMBER .. where .. "|r" .. (s and (" |T" .. s[1] .. ":12:12:0:0:64:64:5:59:5:59|t") or "")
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
			ns.UI.TipLines(self.tip)
			GameTooltip:Show()
		end)
		b:SetScript("OnLeave", function(self)
			if leave then leave(self) end
			if GameTooltip then GameTooltip:Hide() end
		end)
		b:SetScript("OnClick", function(self) if self.onClick then self.onClick() end end)   -- (once: it reads its onClick)
		btns[nBtn] = b
		frame._buttons = btns   -- (tests)
	end
	if b.text ~= label then b:SetLabel(label) end   -- (its text and width: only when it changes)
	b.text, b.tip, b.onClick = label, tip, onClick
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
	-- "Starting from here" (Goldfang Guide's CatchUp.lua, 2026-12-07): a character new to the guide with a full log, once
	if ns.CatchUpQuestion then
		local ok, q = pcall(ns.CatchUpQuestion)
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
			sub = string.format("%s, level %s.%s%s", gask.size and gask.size > 2 and ("Made for %d players"):format(gask.size)
				or "Elite or group", tostring(gask.lvl or "?"), gask.note and (" " .. gask.note) or "",
				gask.inLog and " It's in your log: if you leave it out, you can abandon it." or ""),
			answers = { { text = "Yes, with help", onClick = function() ns.GuideGroupChoice(true) end },
				{ text = "No, leave it out", onClick = function() ns.GuideGroupChoice(false) end } } }
	end
	local cask = ns.GuideCraftAsk and ns.GuideCraftAsk()   -- an item only a profession makes: asked once per quest
	if cask then
		local price = cask.price and cask.price > 0 and (" for about " .. ns.UI.PlainShort(cask.price)) or ""
		return { title = cask.name .. " needs a " .. cask.itemName .. ". Do it?",
			sub = "Nothing drops it and no vendor sells it: it's made by a profession (or fished). Buy one on the auction " ..
				"house" .. price .. ", or have someone make it. If you leave it out and it's in your log, you can abandon it.",
			answers = { { text = "Yes, I'll get one", onClick = function() ns.GuideCraftChoice(true) end },
				{ text = "No, leave it out", onClick = function() ns.GuideCraftChoice(false) end } } }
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

-- "Starting from here" (Goldfang Guide's CatchUp.lua): at the box's top while you catch up, the part you're on and a
-- line for each of the four, its buttons under it (as a question's); once you're caught up, a line for a moment.
-- Returns n and the y under it
local function placeCatchUp(n, y, c)
	n = n + 1
	if c.done then
		y = placeBlock(n, y, GREEN .. c.title .. "|r", nil, { icon = ICONS.catchup, row = true, tip = c.tip, onClick = c.onClick })
		frame.catchUpRow = blocks[n]   -- (tests)
		return n, y
	end
	y = placeBlock(n, y, YELLOW .. c.title .. "|r", c.lines, { icon = ICONS.catchup, wrap = true, tip = c.tip })
	frame.catchUpRow = blocks[n]   -- (tests)
	local x = 0
	for _, a in ipairs(c.buttons or {}) do
		local b, w = placeButton(a.text, x, y, a.onClick, a.tip)
		if x > 0 and x + w > W - 16 then   -- (no room left on this line: the next)
			x, y = 0, y + BTN_H
			b:ClearAllPoints()
			b:SetPoint("TOPLEFT", 0, -y)
		end
		x = x + w + 4
	end
	if c.buttons and #c.buttons > 0 then y = y + BTN_H + ROW_GAP end
	return n, y
end
local function catchUpCard()
	if not (ns.CatchUpCard and ns.GuideOn and ns.GuideOn()) then return nil end
	local ok, c = pcall(ns.CatchUpCard)
	return ok and type(c) == "table" and c.title and c or nil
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
	-- (each quest's place on the route once, not in each comparison of the sort: ~400 lookups a redraw with 35 quests)
	local order = {}
	for _, e in ipairs(log) do order[e] = ns.GuideOrder and ns.GuideOrder(e.id) or math.huge end
	table.sort(log, function(a, b)
		if a.here ~= b.here then return a.here end
		if a.complete ~= b.complete then return a.complete end
		-- then the way the guide's route takes them (Quests.lua), quests the guide skips after
		local oa, ob = order[a], order[b]
		if oa ~= ob then return oa < ob end
		return (a.level or 0) < (b.level or 0)
	end)
	return log, gold
end

local function openToday()
	if ns.ShowDetails then ns.ShowDetails("today") end
end

-- (a step that's no quest, a flight path or a trainer, has q 0: the guide's page, not an empty quest)
local function questDetail(q)
	return function()
		local quest = q and q > 0
		ns.questPick = quest and q or nil
		if ns.ShowDetails then ns.ShowDetails(quest and "quests" or "guide") end
	end
end

-- a dungeon at its best now, an event on now: worked out once a redraw (the context rows and the status line's hover
-- both ask; UI step 2). adviceNow is emptied at each redraw
local adviceNow = {}
local function dungeonAdvice()
	if adviceNow.dg == nil then adviceNow.dg = (ns.DungeonAdvice and ns.DungeonAdvice()) or false end
	return adviceNow.dg or nil
end
local function eventAdvice()
	if adviceNow.ev == nil then
		local ev, now = nil, nil
		if ns.EventAdvice then ev, now = ns.EventAdvice() end
		adviceNow.ev = { ev, now }
	end
	return adviceNow.ev[1], adviceNow.ev[2]
end

-- the lines "Right now" had: grinding, the crowd, a dungeon or event on now, a profession rank to train, your pace.
-- skip: the box's own rows by key ("dungeon", "event", "proftrain"), not said again on its hover (2026-12-11, the
-- cross-check)
local function liveLines(me, skip)
	local live = {}
	skip = skip or {}
	local grind = ns.GrindLine and ns.GrindLine(me)
	if grind then live[#live + 1] = grind end
	local crowd = ns.CrowdLine and ns.CrowdLine()
	-- (only when it's busy, or can't tell: "0 of 1 mobs tagged by others (quiet)" told you nothing, 2026-12-15)
	if crowd and not crowd:find("(quiet)", 1, true) then live[#live + 1] = crowd end
	local dg = not skip.dungeon and ns.DungeonAdvice and ns.GuideOn and ns.GuideOn() and dungeonAdvice()   -- a dungeon at its best now
	if dg then
		live[#live + 1] = string.format("%sDungeon now: %s (%d-%d), %d quests (Details > Dungeons)|r", GREY, dg.name, dg.lo, dg.hi, dg.n)
	end
	-- a world event on now by the game's calendar, with quests left (Events.lua; not on its usual dates alone: Forever
	-- may not run it then)
	local ev, evNow = nil, nil
	ev, evNow = eventAdvice()
	if ev and evNow == "on" and not skip.event then
		live[#live + 1] = string.format("%s%s is on (Details > Events)|r", GREY, ev.name)
	end
	local prof = not skip.proftrain and ns.ProfessionLine and ns.ProfessionLine()   -- a profession rank to train (Professions.lua)
	if prof then live[#live + 1] = prof end
	local pace = ns.PaceLine and ns.PaceLine()   -- XP per hour, the next level, the last one (Pace.lua)
	if pace then live[#live + 1] = GREY .. pace .. "|r" end
	return live
end

local NOW_ROWS = { dungeon = true, event = true }
local function nowRows()
	local out = {}
	local dg = ns.DungeonAdvice and ns.GuideOn and ns.GuideOn() and dungeonAdvice()
	if dg then
		out[1] = { text = string.format("%sDungeon now:|r %s%s (%d-%d), %d %s|r", GREY, WHITE, dg.name, dg.lo, dg.hi, dg.n, dg.n == 1 and "quest" or "quests"),
			tip = { dg.name .. " is at its best now", "Your level suits it and you have quests for it.", { click = "Click: the Dungeons page" } },
			onClick = function() if ns.ShowDetails then ns.ShowDetails("dungeons") end end }
	end
	local ev, evNow = eventAdvice()
	if ev and evNow == "on" then
		out[#out + 1] = { text = WHITE .. ev.name .. "|r" .. GREY .. " is on|r", tip = { ev.name .. " is on", { click = "Click: the Events page" } },
			onClick = function() if ns.ShowDetails then ns.ShowDetails("events") end end }
	end
	return out
end

-- the gold plan's first steps (Today's model): { "1. Post on the AH", ... }: each step's title, short; what's in it is
-- on the Gold page (2026-12-15, the owner: the hover was "a mass of text": a step listed every item it buys)
-- (whole: the hover wraps. It was cut at 52 characters with "...": 2026-12-24, the play review)
local function goldLines(model)
	local out = {}
	for i, st in ipairs(model.steps or {}) do
		if i > STEPS then break end
		local m = st.meta or {}
		local title, sub = m.title, m.sub
		if not title and ns.SplitStep then title, sub = ns.SplitStep(st.text) end
		if title and title ~= "" then
			out[#out + 1] = string.format("%d. %s", st.n or i, ns.UI.Plain(title))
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
			e.money > 0 and ("  " .. GREY .. ns.UI.PlainShort(e.money) .. "|r") or ""), lines, { questID = e.id })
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

local function planRows(ctx, g)
	local p = g and g.plan
	-- (a plan you turned on that isn't leading now: waiting for a run, none of its quests open, the next class quest a
	-- few levels on. 2026-12-16, the guide review's stage 4: the row said only the run, and an event or reputation plan
	-- behind it looked forgotten)
	if not p and ns.GuidePlan then
		for _, md in ipairs(ns.GuidePlan().modes or {}) do
			if md.state ~= "leading" and not md.quiet then
				local asked = stopPending(md.kind)
				local kind = md.kind
				ctx[#ctx + 1] = {
					text = asked and (RED .. "Click again|r " .. WHITE .. "to " .. (md.stop or ("stop " .. md.name)) .. "|r")
						or (GREY .. "Waiting: |r" .. WHITE .. md.name .. "|r" .. GREY .. (md.why and (" · " .. md.why) or "") .. "|r"),
					icon = kind == "class" and ICONS.train or ICONS.map,
					tip = { md.name, "You turned this on. " .. (md.why and (md.why:gsub("^%l", string.upper) .. ", so") or "For now")
						.. " the route comes first, and it leads again when it can.",
						asked and "Click again to stop it; leave it to keep it." or "Click, then click again: stop it." },
					onClick = function()
						if stopPending(kind) then stopAsk = nil; stopPlan(kind)
						else stopAsk = { kind = kind, at = time and time() or 0 } end
						if ns.RefreshTracker then ns.RefreshTracker() end
					end,
					plain = "Waiting: " .. md.name }
				break
			end
		end
	end
	if p then
		local asked = stopPending(p.kind)
		ctx[#ctx + 1] = {
			text = asked and (RED .. "Click again|r " .. WHITE .. "to " .. (p.stop or ("stop " .. p.name)) .. "|r")
				or (GREY .. "Following: |r" .. WHITE .. p.name .. "|r" .. GREY .. " · click to stop|r"),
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
	-- (all that's left here is over your level: GuideOrder.lua's leaveOffer)
	local lv = not pinned and ns.GuideLeaveOffer and ns.GuideLeaveOffer()
	if lv then
		ctx[#ctx + 1] = { text = YELLOW .. "Do " .. lv.name .. " first|r" .. GREY .. " · what's left here is above your level|r", icon = ICONS.map,
			tip = { "Do " .. lv.name .. " first", "Every quest left here is two or more levels above yours, and " .. lv.name ..
				" has quests for your level.", "Click: the guide goes there now. You can go back to the route with a click." },
			onClick = function() if ns.GuideFocus then ns.GuideFocus(lv.area) end end, plain = "Do " .. lv.name .. " first" }
	end
end

local function suggestRows(ctx)
	local refresh = function() if ns.RefreshTracker then ns.RefreshTracker() end end
	local dg = ns.db.settings.dungeonQuests ~= false and dungeonAdvice()
	if dg then
		ctx[#ctx + 1] = { text = WHITE .. dg.name .. "|r" .. GREY .. " is at its best now · click to plan the run|r", icon = ICONS.map,
			tip = { string.format("%s, levels %d-%d", dg.name, dg.lo, dg.hi),
				string.format("%d %s, %s XP", dg.n, dg.n == 1 and "quest" or "quests", ns.UI.Plain(tostring(dg.xp))),
				"Click: the guide takes you through its pick-ups, the run and the hand-ins. Details > Dungeons lists them all." },
			onClick = function() if ns.PlanDungeon then ns.PlanDungeon(dg.id) end; refresh() end,
			plain = string.format("Dungeon now: %s (%d-%d), %d quests (Details > Dungeons)", dg.name, dg.lo, dg.hi, dg.n) }
	end
	local ev, evNow = nil, nil
	ev, evNow = eventAdvice()
	if ev and evNow == "on" then
		ctx[#ctx + 1] = { text = WHITE .. ev.name .. "|r" .. GREY .. " is on · click to follow its guide|r", icon = ICONS.map,
			tip = { ev.name .. " is on", "Click: its quests come first while it's on. Details > Events lists them all." },
			onClick = function() if ns.PlanEvent then ns.PlanEvent(ev.id) end; refresh() end,
			plain = ev.name .. " is on (Details > Events)" }
	end
end

-- a step's title after "then": its verb in lower case, "then hand in Betrayal from Within" (2026-12-07, the text audit:
-- a capital letter mid-line); a title that starts with a name ("Gadrin: accept 3") as it is
local THEN_VERBS = {}
for w in ("Accept Hand Kill Loot Collect Use Get Buy Find Do Fly Take Make Learn Train Go Walk Hearth Ride Sell Repair " ..
	"Mail Grind Gather Run Leave Enter Head Wait Set Pick Speak Talk Bring Escort Explore Investigate Locate Search " ..
	"Protect Defend Return Deliver Place Burn Destroy Slay Retrieve Obtain Free Rescue Open Visit Farm Post Bind " ..
	"Board Catch Skin Mine Fish Cook Craft"):gmatch("%a+") do THEN_VERBS[w] = true end
local function thenWords(title)
	title = title or ""
	local first = title:match("^(%a+)")
	if first and THEN_VERBS[first] then return first:lower() .. title:sub(#first + 1) end
	return title
end
ns.NextThenWords = thenWords   -- (tests)

-- ---------------------------------------------------------------- UI step 2 (2026-12-07): the Next box as one design
-- The owner approved the UI plan (work/ui-ideas, "Go ahead with your suggestions"); step 2 is the box's layout:
--   the card      the step you're on: its objectives as a checklist ("Name · 2/6" with the count on the right, none for
--                 one), the finished ones folded into one "2 done" line, and its place line: who on the left, the
--                 distance and walk time on the right (they never get cut off), the how-sure icon at its end
--   context       the rows that matter now, in one priority order (CTX_ORDER); the card and the context rows share
--                 CARD_LINES lines, so a tall card leaves one row and a short one two: the box stays about one height
--   loop strip    where you are in the hub loop: Accept, Loop, Hand in, Next (the route is hub loops, 2026-12-06),
--                 the phase you're in lit; each part's steps on its hover. In place of the "then X · then Y" line
--   spine         this level's XP as a bar, the finished quests' XP waiting for their hand-ins after it, and the mount
--                 money (with Mount money on) under it, its figure in words; in place of the divider
--   status line   level, how far into it (+ what the hand-ins add), your quest log; Skip and Details
-- Time on the box comes from one place each: the card's place line says the WALK time (the yards the arrow measures,
-- at your pace: the same number as the arrow, live as you walk); the loop strip's hover says the STEP time (the
-- minutes the loop's quests take, learned from your play, else the route's estimate). Never both on one line: a walk
-- to the spot and the time the doing takes are different questions.
-- Combat: the box fades to FADE while you fight (Settings > Display > Fade the Next box in combat), back at full when
-- you hover it or when you're at a spot where the item button pulses ("use it here"): then the card is what you need.
-- The item and target buttons are their own frames and never fade.

local CARD_LINES = 4   -- lines the card and the context rows share
local CHECK = "|TInterface\\RaidFrame\\ReadyCheck-Ready:12:12|t"
local PLACE_SLACK = 12  -- px kept spare beside the place line's numbers (a digit more as you walk)

-- a line of the checklist: its words, its count ("2/6") and whether it's done; a line with no count, nil
local function checkParts(s)
	local name, have, need, rest = (s or ""):match("^(.-) · (%d+)/(%d+)(.*)$")
	if name then return name .. rest, have .. "/" .. need, tonumber(have) >= tonumber(need) end
	-- (a stop's quest, "Isha Awak · hand in": its name, what you do with it on the right; GuideTalkText)
	local q, what = (s or ""):match("^(.-) · (hand in)$")
	if not q then q, what = (s or ""):match("^(.-) · (accept)$") end
	if q then return q, what, false, true end
	return s or "", nil, false
end
ns.NextCheckParts = checkParts   -- (tests)

-- the step's quests' objectives: how many are done and how many in all (an objectives step only)
local function doneCount(g, byId)
	if g.special or not (g.st and g.st.k == "c") then return 0, 0 end
	local done, all, seen = 0, 0, {}
	for _, q in ipairs(g.quests or { g.st.q }) do
		local e = not seen[q] and byId[q]
		seen[q] = true
		for _, o in ipairs(e and e.objectives or {}) do
			all = all + 1
			if o.done then done = done + 1 end
		end
	end
	return done, all
end

-- the place line's two halves: who (left, may be cut short) and the distance with its walk time or the zone (right,
-- never cut), the how-sure icon at its end
-- does the step's title name who it's at? (kept by title and who: the box asks each redraw)
local namedKept = {}
local function titleNames(title, who)
	if not title then return false end
	local k = title .. "\0" .. who
	local v = namedKept[k]
	if v == nil then
		local plain = ns.UI and ns.UI.Plain and ns.UI.Plain(title) or title
		v = plain:find(who, 1, true) ~= nil
		if next(namedKept) and #title > 0 then
			local n = 0
			for _ in pairs(namedKept) do n = n + 1; if n > 64 then namedKept = {}; break end end
		end
		namedKept[k] = v
	end
	return v
end

local function placeTexts(g)
	local who, rest = ns.NextWhereParts(g, true)
	if not (who or rest) then return nil end
	local s = SURE[ns.WhereSure(g) or ""]
	local icon = s and (" |T" .. s[1] .. ":12:12:0:0:64:64:5:59:5:59|t") or ""
	local right = who and rest or nil
	-- (a step that starts with who it's at, "Mahren Skyseer: hand in 1, accept 1", doesn't say it again under itself:
	-- the zone there when it's another, else only the distance; 2026-12-07, the owner's screenshot)
	if who and right and titleNames(g.title, who) then
		local w = g.where or (g.special and g.special.where)
		local zone = w and w.area and ns.ZoneName and ns.ZoneName(w.area)
		-- (your zone as the quest database names it: GetZoneText() is the client's language, never a match off English;
		-- 2026-12-08)
		local here = ns.CurrentZone and ns.CurrentZone()
		-- (compared in English, shown as the game names it: Locale.lua's ns.ZoneShown)
		return (zone and zone ~= here) and (AMBER .. (ns.ZoneShown and ns.ZoneShown(w.area) or zone) .. "|r") or "",
			AMBER .. right .. "|r" .. icon
	end
	local left = who or rest
	return AMBER .. left .. "|r", (right and (AMBER .. right .. "|r") or "") .. icon
end
ns.NextPlaceTexts = placeTexts   -- (tests)

local function cardRow(b, i)
	b.checks = b.checks or {}
	local r = b.checks[i]
	if r then return r end
	r = {}
	if i > 1 then
		r.name = b:CreateFontString(nil, "OVERLAY", "GameFontNormal")
		r.name:SetJustifyH("LEFT")
		r.name:SetJustifyV("TOP")
	end
	r.count = b:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	r.count:SetJustifyH("RIGHT")
	r.count:SetWordWrap(false)
	b.checks[i] = r
	return r
end

-- the step you're on as a lit card (right-click: skip it). Returns n, the y under it, and the lines it took
local function placeCard(n, y, g, byId, opts)
	n = n + 1
	local b = block(n)
	clearItems(b)
	b.questID, b.onClick, b.tip, b.onRightClick = nil, opts.onClick, opts.tip, opts.onRightClick
	y = y + 3
	local pad, isz, lineH = PAD, ICON_BIG, LINE + 3
	b.icon:Show()
	b.icon:SetSize(isz, isz)
	b.icon:ClearAllPoints()
	b.icon:SetPoint("TOPLEFT", pad, -pad)
	setTexture(b.icon, ns.NextStepIcon(g))
	b.hl:Show()
	for _, e in ipairs(b.edges) do e:Show() end
	local indent = pad + isz + 5
	local tw = W - 16 - indent - pad
	-- the checklist: each objective a line (the one it goes for first), else the step's words
	local many = type(g.lines) == "table" and #g.lines > 1
	local items = many and g.lines or { g.title or "" }
	local top, lines, plain = pad + math.floor((isz - lineH) / 2), 0, {}
	b.checks = b.checks or {}
	for i, s in ipairs(items) do
		local r = cardRow(b, i)
		local fs = i == 1 and b.title or r.name
		local name, count, done, talk = checkParts(s)
		local more = many and i == #items and name:match("^%+%d+ more$") ~= nil
		local color = (more and GREY) or (done and GREEN) or (talk and WHITE) or YELLOW
		fs:SetFontObject("GameFontNormal")
		local maxL = many and 2 or 3   -- (one step's words: up to three lines, "Use X on Y, then hand in Z")
		fs:SetWordWrap(true)
		if fs.SetMaxLines then fs:SetMaxLines(maxL) end
		setText(fs, color .. name .. "|r")
		local cw = 0
		if count then
			setText(r.count, (talk and GREY or color) .. count .. "|r")
			cw = textWidth(r.count, count, 12) + 6
			r.count:ClearAllPoints()
			r.count:SetPoint("TOPRIGHT", -pad, -top)
			r.count:Show()
		else
			r.count:Hide()
		end
		fs:SetWidth(tw - cw)
		fs:ClearAllPoints()
		fs:SetPoint("TOPLEFT", indent, -top)
		fs:Show()
		local sh = fs.GetStringHeight and fs:GetStringHeight()
		local h = lineH
		if type(sh) == "number" then h = math.max(lineH, math.min(maxL * lineH, sh + 3)) end
		r.h, r.w, r.lines = h, tw - cw, math.floor(h / lineH + 0.5)
		top, lines = top + h, lines + r.lines
		plain[#plain + 1] = name .. (count and (" · " .. count) or "")
	end
	for i = #items + 1, #b.checks do
		local r = b.checks[i]
		if r.name then r.name:Hide() end
		r.count:Hide()
	end
	b.nChecks = #items
	-- the finished objectives, folded into one line
	local done, all = doneCount(g, byId)
	if not b.doneLine then
		b.doneLine = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		b.doneLine:SetJustifyH("LEFT")
	end
	if done > 0 and all > 1 then
		setText(b.doneLine, CHECK .. " " .. GREEN .. done .. " done|r")
		b.doneLine:ClearAllPoints()
		b.doneLine:SetPoint("TOPLEFT", indent, -top)
		b.doneLine:Show()
		top, lines = top + LINE, lines + 1
		plain[#plain + 1] = done .. " done"
	else
		b.doneLine:Hide()
	end
	-- the place line: who on the left, the distance and walk time on the right; on two lines when they don't fit
	if not b.dist then
		b.dist = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		b.dist:SetJustifyH("RIGHT")
		b.dist:SetWordWrap(false)
	end
	local left, right = placeTexts(g)
	b.body:SetWordWrap(false); b.bodyWrap = false
	if left then
		-- (measured with one anchor each: a width from the last layout would cap what the game measures)
		b.body:ClearAllPoints()
		b.dist:ClearAllPoints()
		b.body:SetPoint("TOPLEFT", indent, -(top + 1))
		setText(b.body, left)
		setText(b.dist, right)
		local lw = textWidth(b.body, left, 10)
		local rw = textWidth(b.dist, right, 10)
		local two = right ~= "" and lw + 6 + rw + PLACE_SLACK > tw
		if two then
			b.body:SetPoint("RIGHT", -pad, 0)
			b.dist:SetPoint("TOPRIGHT", -pad, -(top + 1 + LINE))
		else
			b.dist:SetPoint("TOPRIGHT", -pad, -(top + 1))
			b.body:SetPoint("RIGHT", b.dist, "LEFT", -6, 0)
		end
		b.body:Show()
		b.dist:Show()
		b.placeTwo = two
		top, lines = top + 1 + (two and 2 or 1) * LINE, lines + (two and 2 or 1)
		plain[#plain + 1] = ns.UI.Plain(left) .. ((right ~= "") and (" · " .. ns.UI.Plain(right)) or "")
	else
		b.body:Hide()
		b.dist:Hide()
	end
	b.cardText = table.concat(plain, "\n", 1, #items)   -- (tests: the checklist as words, "Name · 2/6" a line)
	local h = math.max(top, pad + isz) + pad
	b:SetHeight(h)
	b.top, b.h, b.iconSize, b.pad, b.lines = y, h, isz, pad, lines
	b:ClearAllPoints()
	b:SetPoint("TOPLEFT", 0, -y)
	b:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
	b:Show()
	return n, y + h + 7, lines
end

-- ---------------------------------------------------------------- the loop strip
-- the phase of a step in its hub loop: accept (at the hub), loop (out doing objectives), hand (back at a hub), travel
-- (fly, a boat, the hearth), town (a trainer, vendor, flight path, inn), grind
local PHASE = { a = "accept", t = "hand", c = "loop", use = "loop", redo = "loop", fly = "travel", boat = "travel",
	hearth = "travel", getfp = "town", home = "town", train = "town", proftrain = "town", vendor = "town", ah = "town",
	grind = "grind", farm = "grind" }
local PHASE_WORDS = { accept = "Accept", loop = "Loop", hand = "Hand in", town = "Town", grind = "Grind",
	fly = "Fly", boat = "Boat", hearth = "Hearth" }
local function phaseOf(g)
	if type(g.does) == "table" then   -- (a stop at one NPC: its hand-ins first)
		for _, st in ipairs(g.does) do if st.k == "t" then return "hand" end end
		return "accept"
	end
	return PHASE[g.st and g.st.k] or "loop"
end
-- how many a step counts for in its phase: quests accepted or handed in, else one
local function phaseCount(g, ph)
	if (ph == "accept" or ph == "hand") and type(g.does) == "table" then
		local k, c = ph == "accept" and "a" or "t", 0
		for _, st in ipairs(g.does) do if st.k == k then c = c + 1 end end
		return math.max(1, c)
	end
	if (ph == "accept" or ph == "hand") and type(g.quests) == "table" and #g.quests > 0 then return #g.quests end
	return 1
end
-- the next hub's name: its zone when it's another, else who's there
local function hubName(g, cur)
	if g.special then return thenWords(g.title or "") end
	local w, c = g.where, cur and cur.where
	local zone = w and w.area and ns.ZoneShown and ns.ZoneShown(w.area)
	if zone and zone ~= "" and not (c and c.area == w.area) then return zone end
	return (w and w.who and w.who ~= "") and w.who or thenWords(g.title or "")
end

-- the loop strip's parts from the steps on show (the step you're on first): { { phase, label, n, steps, icon } ... },
-- at most 4: the phase you're in and those after it, and once a hand-in's passed the next hub's first step, "Next: X"
function ns.NextLoop(steps)
	local segs = {}
	for _, g in ipairs(steps or {}) do
		local ph = phaseOf(g)
		local last = segs[#segs]
		if last and last.phase == ph and ph ~= "travel" then
			last.steps[#last.steps + 1] = g
			last.n = last.n + phaseCount(g, ph)
		elseif last and last.phase == "hand" then   -- (the loop's handed in: what comes next is the next hub)
			if #segs >= 4 then table.remove(segs, #segs - 1) end   -- (still 4: the one before the hand-in makes room)
			segs[#segs + 1] = { phase = "next", steps = { g }, n = 0, name = hubName(g, steps[1]), icon = ns.NextStepIcon(g) }
			break
		elseif #segs >= 4 then
			break
		else
			segs[#segs + 1] = { phase = ph, steps = { g }, n = phaseCount(g, ph), kind = g.st and g.st.k,
				icon = ns.NextStepIcon(g) }
		end
	end
	for _, s in ipairs(segs) do
		if s.phase == "next" then
			s.label = ns.TF("Next: {1}", s.name)
		elseif s.phase == "travel" then
			local t = s.kind == "boat" and s.steps[1] and s.steps[1].title
			s.label = ns.T(t and t:find("zeppelin", 1, true) and "Zeppelin" or PHASE_WORDS[s.kind] or "Travel")
		else
			s.label = ns.T(PHASE_WORDS[s.phase]) .. (s.n > 1 and (" " .. s.n) or "")
		end
	end
	return segs
end

-- ns.NextLoop's parts, kept while the steps are the same ones (a guide pass makes new ones): the box is redrawn on
-- money, XP and bag changes with the steps as they were
local loopKept, loopFor = nil, {}
function ns.NextLoopKept(steps)
	local same = loopKept ~= nil and #steps == #loopFor
	if same then
		for i = 1, #steps do if steps[i] ~= loopFor[i] then same = false; break end end
	end
	if not same then
		loopKept, loopFor = ns.NextLoop(steps), {}
		for i = 1, #steps do loopFor[i] = steps[i] end
	end
	return loopKept
end

-- the minutes this loop's quests take (its accepts, objectives and hand-ins up to the next hub): the step time, from
-- your play where Goldfang has it (Learn.lua), else the route's estimate (Q.mins)
local function loopMinutes(segs)
	local mins, seen = 0, {}
	for _, s in ipairs(segs) do
		if s.phase == "next" then break end
		for _, g in ipairs(s.steps) do
			for _, q in ipairs(g.quests or { g.st and g.st.q }) do
				if q and q > 0 and not seen[q] then
					seen[q] = true
					local Q = ns.Quest and ns.Quest(q)
					local m = Q and Q.mins
					if type(m) == "number" and m > 0 then mins = mins + m end
				end
			end
		end
	end
	return mins
end

local STRIP_H, CHIP_ICON, CHIP_GAP = 14, 12, 8
-- a part's hover, worked out when you point at it (the loop's minutes ask Learn.lua for each quest: not on every redraw)
local function chipTip(c)
	local s = c.seg
	if not s then return {} end
	local tip = { c.first and (s.label .. ": you're here") or s.label }
	for _, g in ipairs(s.steps) do
		tip[#tip + 1] = (g.title or "") .. ((g.sub and g.sub ~= "") and (": " .. g.sub) or "")
	end
	if c.first then
		local mins = loopMinutes(c.segs or {})
		if mins > 0 then
			tip[#tip + 1] = string.format("This loop: about %d min of play, not counting breaks (from your play where Goldfang has it)", math.floor(mins + 0.5))
		end
	end
	if c.onClick then tip[#tip + 1] = "Click: its quest's details" end
	if c.hidden then tip[#tip + 1] = "After that: " .. c.hidden end
	return tip
end
local function chip(i)
	local strip = frame.strip
	local c = strip.chips[i]
	if c then return c end
	c = CreateFrame("Button", nil, strip)
	c:SetHeight(STRIP_H)
	c.icon = c:CreateTexture(nil, "ARTWORK")
	c.icon:SetSize(CHIP_ICON, CHIP_ICON)
	c.icon:SetPoint("LEFT", 0, 0)
	c.label = c:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	c.label:SetJustifyH("LEFT")
	c.label:SetWordWrap(false)
	c.label:SetPoint("LEFT", CHIP_ICON + 3, 0)
	c.line = c:CreateTexture(nil, "BORDER")
	c.line:SetHeight(2)
	c.line:SetPoint("BOTTOMLEFT", 0, -2)
	c.line:SetPoint("BOTTOMRIGHT", 0, -2)
	c.line:SetColorTexture(PAL.where[2], PAL.where[3], PAL.where[4], 0.8)
	c.tipFor = chipTip
	c:SetScript("OnEnter", function(self)
		ns.NextHover(true)
		if not GameTooltip then return end
		GameTooltip:SetOwner(self, "ANCHOR_LEFT")
		ns.UI.TipLines(chipTip(self))
		GameTooltip:Show()
	end)
	c:SetScript("OnLeave", function() ns.NextHover(false); if GameTooltip then GameTooltip:Hide() end end)
	c:SetScript("OnClick", function(self) if self.onClick then self.onClick() end end)
	strip.chips[i] = c
	return c
end

-- the strip at y: its parts left to right, each whole or not at all (the next hub's name may be cut short, its hover
-- says it). Returns the y under it
local function placeStrip(y, segs)
	local strip = frame.strip
	if not strip then
		strip = CreateFrame("Frame", nil, frame.body)
		strip.chips = {}
		frame.strip = strip
	end
	-- (the same parts as at the last redraw, ns.NextLoopKept: laid out as they are)
	if strip.segs ~= segs then
		strip.segs = segs
		local avail = W - 16
		local x, shown, hidden = 0, 0, {}
		for i, s in ipairs(segs) do
			local first = s.steps[1]
			local q = first and first.st and first.st.q
			local c = chip(i)
			setTexture(c.icon, s.icon)
			local now = i == 1
			local text = (now and AMBER or GREY) .. s.label .. "|r"
			setText(c.label, text)
			c.label:SetWidth(0)
			local lw = textWidth(c.label, s.label, 10)
			local cw = CHIP_ICON + 3 + lw
			local room = avail - x
			if cw > room and s.phase == "next" and room >= 50 then   -- (the next hub's name, cut to fit)
				lw = room - CHIP_ICON - 3
				c.label:SetWidth(lw)
				cw = room
			end
			if cw > room or #hidden > 0 then   -- (after one that didn't fit, none: the parts stay in order)
				c:Hide()
				hidden[#hidden + 1] = s.label
			else
				c.seg, c.segs, c.first, c.hidden = s, segs, i == 1, nil   -- (its hover: chipTip, when you point at it)
				c.onClick = (q and q > 0) and questDetail(q) or nil
				c.line:SetShown(now)
				c.icon:SetDesaturated(not now)
				c:SetWidth(cw)
				c:ClearAllPoints()
				c:SetPoint("TOPLEFT", x, 0)
				c:Show()
				c.x, c.w = x, cw
				x = x + cw + CHIP_GAP
				shown = shown + 1
			end
		end
		for i = #segs + 1, #strip.chips do strip.chips[i]:Hide() end
		if #hidden > 0 and shown > 0 then   -- (what didn't fit, on the last one's hover)
			local last = strip.chips[shown]
			last.hidden = table.concat(hidden, ", ")
		end
		strip.shown = shown
	end
	if strip.top ~= y then
		strip:ClearAllPoints()
		strip:SetPoint("TOPLEFT", 0, -y)
		strip:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
		strip:SetHeight(STRIP_H)
		strip.top, strip.h = y, STRIP_H
	end
	strip:Show()
	return y + STRIP_H + 4
end

-- ---------------------------------------------------------------- the spine
-- a quest's XP share at your level (the game's rule: full up to 5 levels over it, then 80, 60, 40, 20%, then 10%)
local function questXPShare(level, qlvl)
	local d = level - (qlvl or level)
	if d <= 5 then return 1 elseif d == 6 then return 0.8 elseif d == 7 then return 0.6 elseif d == 8 then return 0.4
	elseif d == 9 then return 0.2 end
	return 0.1
end
-- the spine's figures: { level, pct (0-1 of this level), ghost (the finished quests' XP as a share of this level),
-- quests (how many), ding (their hand-ins level you) }. From the log the box already read; nothing per frame
function ns.NextSpine(log)
	local level = UnitLevel and UnitLevel("player") or 1
	local xp, max = UnitXP and UnitXP("player") or 0, UnitXPMax and UnitXPMax("player") or 0
	local ok = type(xp) == "number" and type(max) == "number" and max > 0 and not secret(xp)
	local pct = ok and math.min(1, xp / max) or 0
	local ghost, nq = 0, 0
	if ok and level < 60 then
		for _, e in ipairs(log or {}) do
			local Q = e.complete and ns.Quest and ns.Quest(e.id)
			if Q and type(Q.xp) == "number" and Q.xp > 0 then
				ghost, nq = ghost + Q.xp * questXPShare(level, Q.lvl), nq + 1
			end
		end
		ghost = ghost / max
	end
	return { level = level, pct = pct, ghost = ghost, quests = nq, ding = nq > 0 and pct + ghost >= 1, ok = ok }
end

local SPINE_BAR, MOUNT_BAR = 4, 3
local COIN = "Interface\\Icons\\INV_Misc_Coin_01"
local function setWidth(t, w)
	w = math.max(1, math.floor(w + 0.5))
	if t.gfW ~= w then t.gfW = w; t:SetWidth(w) end
end
local function bar(parent, layer, rgb, a)
	local t = parent:CreateTexture(nil, layer)
	t:SetColorTexture(rgb[2], rgb[3], rgb[4], a)
	return t
end

-- the spine at y: returns the y under it
local function placeSpine(y, sp, mline, tip, mount)
	local s = frame.spine
	local width = W - 16
	if not s then
		s = CreateFrame("Frame", nil, frame.body)
		s:EnableMouse(true)
		s.track = bar(s, "BACKGROUND", { "", 1, 1, 1 }, 0.10)
		s.track:SetHeight(SPINE_BAR)
		s.track:SetPoint("TOPLEFT", 0, 0)
		s.track:SetPoint("TOPRIGHT", 0, 0)
		s.fill = bar(s, "ARTWORK", PAL.now, 0.9)
		s.fill:SetHeight(SPINE_BAR)
		s.fill:SetPoint("TOPLEFT", 0, 0)
		s.ghost = bar(s, "ARTWORK", PAL.done, 0.55)
		s.ghost:SetHeight(SPINE_BAR)
		s.ghost:SetPoint("TOPLEFT", s.fill, "TOPRIGHT", 0, 0)
		s.coin = s:CreateTexture(nil, "ARTWORK")
		s.coin:SetSize(10, 10)
		s.coin:SetTexture(COIN)
		s.mtext = s:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		s.mtext:SetJustifyH("LEFT")
		s.mtext:SetWordWrap(false)
		s.mtrack = bar(s, "BACKGROUND", { "", 1, 1, 1 }, 0.10)
		s.mtrack:SetHeight(MOUNT_BAR)
		s.mfill = bar(s, "ARTWORK", PAL.where, 0.9)
		s.mfill:SetHeight(MOUNT_BAR)
		s.mghost = bar(s, "ARTWORK", PAL.where, 0.35)
		s.mghost:SetHeight(MOUNT_BAR)
		-- (the items you'd sell: between your gold and what's to come, a shade between; 2026-12-09, the owner: "why is
		-- this saying I have 40g", 10g of it gold)
		s.mgoods = bar(s, "ARTWORK", PAL.where, 0.6)
		s.mgoods:SetHeight(MOUNT_BAR)
		s:SetScript("OnEnter", function(self)
			ns.NextHover(true)
			if not (self.tip and GameTooltip) then return end
			GameTooltip:SetOwner(self, "ANCHOR_LEFT")
			ns.UI.TipLines(self.tip)
			GameTooltip:Show()
		end)
		s:SetScript("OnLeave", function() ns.NextHover(false); if GameTooltip then GameTooltip:Hide() end end)
		s:SetScript("OnMouseUp", function(self) if self.onClick then self.onClick() end end)
		frame.spine = s
	end
	s.tip = tip
	local ghost = math.min(1 - sp.pct, sp.ghost)
	setWidth(s.fill, width * sp.pct)
	s.ghost:SetShown(ghost > 0.005)
	if ghost > 0.005 then setWidth(s.ghost, width * ghost) end
	local h = SPINE_BAR
	local m = mline and mount or nil   -- (MountLine's figures: worked out once a redraw)
	s.coin:SetShown(m ~= nil)
	s.mtext:SetShown(m ~= nil)
	s.mtrack:SetShown(m ~= nil)
	s.mfill:SetShown(m ~= nil)
	s.mghost:SetShown(false)
	s.mgoods:SetShown(false)
	if m then
		local top = SPINE_BAR + 3
		s.coin:ClearAllPoints()
		s.coin:SetPoint("TOPLEFT", 0, -(top + 1))
		setText(s.mtext, AMBER .. mline .. "|r")
		s.mtext:ClearAllPoints()
		s.mtext:SetPoint("TOPLEFT", 13, -top)
		local tx = 13 + textWidth(s.mtext, mline, 10) + 6
		local bw = math.max(20, width - tx)
		s.mtrack:ClearAllPoints()
		s.mtrack:SetPoint("TOPLEFT", tx, -(top + 4))
		s.mtrack:SetWidth(bw)
		local t = m.target or 0
		local gold = t > 0 and math.min(1, (m.gold or m.have or 0) / t) or 0
		local goods = t > 0 and math.min(1 - gold, (m.goods or 0) / t) or 0
		local come = t > 0 and math.min(1 - gold - goods, (m.toCome or 0) / t) or 0
		s.mfill:ClearAllPoints()
		s.mfill:SetPoint("TOPLEFT", s.mtrack, "TOPLEFT", 0, 0)
		setWidth(s.mfill, bw * gold)
		local last = s.mfill
		if goods > 0.005 then
			s.mgoods:ClearAllPoints()
			s.mgoods:SetPoint("TOPLEFT", s.mfill, "TOPRIGHT", 0, 0)
			setWidth(s.mgoods, bw * goods)
			s.mgoods:Show()
			last = s.mgoods
		end
		if come > 0.005 then
			s.mghost:ClearAllPoints()
			s.mghost:SetPoint("TOPLEFT", last, "TOPRIGHT", 0, 0)
			setWidth(s.mghost, bw * come)
			s.mghost:Show()
		end
		h = top + LINE - 1
	end
	s:ClearAllPoints()
	s:SetPoint("TOPLEFT", 0, -(y + 3))
	s:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
	s:SetHeight(h)
	s.top, s.h, s.mount = y + 3, h, m ~= nil
	s:Show()
	return y + 3 + h + 4
end

-- ---------------------------------------------------------------- the context rows, in one priority order
-- (2026-12-07, UI step 2): the first ones there are show; the rest are on the status line's hover
--   question  the guide asks you something: it can't go on the right way till you answer (alone: it has buttons)
--   note      how this step gets done (the quest's own script)
--   plan      something you turned on leads the guide, or the arrow's sent elsewhere: click to stop
--   drop      your log is nearly full: the next accept would fail
--   visit     a town visit: the stops here in order
--   near      a later step right beside you: now, not on a walk back
--   asyougo   other quests' mobs around you
--   held      quests held for a camp over you
--   restock   low on food or ammo with a vendor close by: click, the arrow points there
--   proftrain a profession rank you can train, its trainer right here ("Cooking: train Journeyman here")
--   bags      bags nearly full (always, with Settings > Display > Bags row always)
--   over      a quest you've over-leveled the route no longer needs
--   repair    gear low and no repairer here
--   gather    mount money: nodes worth gathering here
--   keep      a profession's drop the mobs here have ("As you go: keep Lean Wolf Flank (Cooking)")
--   pickpocket  a rogue's: the step's mobs right here have pockets (Pickpocket.lua; once a camp)
--   goal      goal reached: pick the next
--   dungeon, event   a dungeon at its best, an event on: click to plan
--   versions  the companion and this addon at different versions (Formats.lua): always shown, click for Today
--   entries   the dungeon entry limit near (Instances.lua): "Blackrock Depths: 4 of 5 entries, next free in 12 min"; at the
--             limit it stays on the box
local CTX_ORDER = { "question", "note", "plan", "versions", "entries", "drop", "visit", "near", "asyougo", "held", "restock", "proftrain",
	"bags", "over", "repair", "farm", "gather", "keep", "pickpocket", "goal", "dungeon", "event" }
local CTX_RANK = {}
for i, k in ipairs(CTX_ORDER) do CTX_RANK[k] = i end
ns.NextContextOrder = CTX_ORDER   -- (tests)

-- a quest to drop as a context row: "Drop X", a click asks, a second drops it
local function dropRow(drop, key)
	local u = drop[1]
	local asked = ns.DropPending and ns.DropPending(u.e.id)
	local why = u.why .. (#drop > 1 and string.format(" (%d more after it)", #drop - 1) or "")
	return { key = key,
		text = asked and string.format("%sYes, drop|r %s%s|r", RED, WHITE, u.e.title or "?")
			or string.format("%sDrop|r %s%s|r", YELLOW, WHITE, u.e.title or "?"),
		icon = ICONS.drop,
		tip = { "Drop " .. (u.e.title or "?"), asked and "Click again to drop it from your quest log; leave it to keep it." or why },
		onClick = function() if ns.AbandonAsk then ns.AbandonAsk(u.e.id) end end,
		plain = string.format("Not needed in your log: %s (%s)%s", u.e.title or "?", u.why, #drop > 1 and string.format(", %d more", #drop - 1) or "") }
end

-- the companion and this addon at different versions (Formats.lua's ns.DataMismatch, 2026-12-07: the addon also comes
-- from CurseForge): one line, its why on hover, a click opens Details > Today, where it stays until they match
local function versionsRow()
	local mm, mtip = nil, nil
	if ns.DataMismatch then mm, mtip = ns.DataMismatch() end
	if not mm then return nil end
	local tip = { mm }
	for _, l in ipairs(mtip or {}) do tip[#tip + 1] = l end
	tip[#tip + 1] = "Click: Details > Today"
	return { key = "versions", text = YELLOW .. mm .. "|r", icon = ICONS.note, tip = tip, wrap = true, pinned = true,
		onClick = function() if ns.ShowDetails then ns.ShowDetails("today") end end, plain = mm }
end

-- the dungeon entry limit near (Instances.lua): from the 4th entry in an hour, on the box; at the limit, pinned
local function entriesRow()
	local r = ns.DungeonEntriesRow and ns.DungeonEntriesRow()
	if not r then return nil end
	return { key = "entries", text = r.text, icon = "Interface\\Icons\\INV_Misc_Key_03", tip = r.tip, plain = r.plain,
		wrap = true, pinned = r.full or nil }
end

-- in a fight, or in a raid, a battleground or an arena (ns.InBigInstance), the box is drawn lighter: the step and its
-- counts as they come, but the rows that look through your bags, the towns around you, your professions and the
-- dungeons (restock, training, gathering, a profession's drop, a dungeon or event, a quest to drop) kept as the last
-- redraw out of it had them, and the gold plan not worked out. Once it's over the box is drawn in full. (2026-12-09,
-- the owner: "reduced usage during raids"; a fight's redraws were ~5 ms, two thirds of it in those rows)
local quietNow, quietDrawn = false, false
local kept = {}   -- row kind -> the last full redraw's answer ({ n, ... })
local function pack(...) return { n = select("#", ...), ... } end
local function keptRow(key, fn, ...)
	local k = kept[key]
	if quietNow and k then return unpack(k, 1, k.n) end
	local r = pack(fn(...))
	kept[key] = r
	return unpack(r, 1, r.n)
end
local function quietNowIs()
	return (ns.InCombat and ns.InCombat()) or (ns.InBigInstance and ns.InBigInstance()) or false
end
ns.NextQuiet = function() return quietNow end   -- (tests)

local function contextRows(me, g, log, note, full)
	local ctx = {}
	-- (the route still being worked out: no question yet, they look at the steps; the versions' lines all the same)
	local q = not (g and g.warming) and ns.NextQuestion()
	if q then ctx[#ctx + 1] = { key = "question", question = q, plain = "The guide asks: " .. q.title } end
	local vr = versionsRow()
	if vr then ctx[#ctx + 1] = vr end
	local er = entriesRow()
	if er then ctx[#ctx + 1] = er end
	if g and g.warming then return ctx end
	-- a named mob at one of a few places: how many, and what the guide does (2026-12-18, the owner at Rok'Alim's spot:
	-- "didn't realize there's more than one spawn location ... there's nothing to suggest it")
	local sw = g and g.where
	if sw and sw.spot and (sw.spots or 0) >= 2 then
		local words = string.format("%s spawns at %d places, all marked on your map. Not here? Stay out of combat for a " ..
			"few seconds and the guide sends you to the next one.", sw.who or "It", sw.spots)
		ctx[#ctx + 1] = { key = "spots", text = WHITE .. "Spawn points: |r" .. GREY .. words .. "|r", icon = ICONS.note,
			wrap = true, tip = { "Spawn points", words }, plain = "Spawn points: " .. words }
	end
	if note then   -- (the step's quest note: it's how the step gets done)
		ctx[#ctx + 1] = { key = "note", text = WHITE .. "Note: |r" .. GREY .. note .. "|r", icon = ICONS.note, wrap = true,
			tip = { "Note", note, "From the Classic server's own data: Forever may differ." }, plain = "Note: " .. note }
	end
	local plans = {}
	planRows(plans, g)   -- (a plan leading the guide, the arrow sent elsewhere, a zone you're kept in: click to stop)
	for _, p in ipairs(plans) do p.key = "plan"; ctx[#ctx + 1] = p end
	-- a quest to drop: only when your log is nearly full (else on hover), or one you've over-leveled
	local drop = (ns.GuideOn and ns.GuideOn() and ns.GuideUnneeded) and keptRow("drop", ns.GuideUnneeded, log) or {}
	if ns.CatchUpPart and ns.CatchUpPart() == "drop" then drop = {} end   -- (the catch-up card drops them: CatchUp.lua)
	local over = {}
	for _, u in ipairs(drop) do if u.over then over[#over + 1] = u end end
	if #drop > 0 and full then
		ctx[#ctx + 1] = dropRow(drop, "drop")
	elseif #over > 0 then
		ctx[#ctx + 1] = dropRow(over, "over")
	elseif #drop > 0 then
		local r = dropRow(drop, "over")
		r.hoverOnly = true
		ctx[#ctx + 1] = r
	end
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
		ctx[#ctx + 1] = { key = "visit", text = text, icon = ICONS.visit, tip = vtip, plain = ns.UI.Plain(text) }
	end
	if vi and vi.noRepair and ns.RepairDue and ns.RepairDue() then
		local _, share = ns.RepairDue()
		local t = string.format("Gear at %d%%: no repairer here, repair in the next town", math.floor((share or 0) * 100 + 0.5))
		ctx[#ctx + 1] = { key = "repair", text = GREY .. t .. "|r", icon = ICONS.vendor, tip = { t }, plain = t }
	end
	local near = ns.GuideNearby and ns.GuideNearby()
	if near then   -- a later step right beside you: do it now, not on a walk back
		ctx[#ctx + 1] = { key = "near", text = WHITE .. "Also here: " .. (near.title or "") .. "|r" .. GREY
			.. " · " .. ns.YardsText(near.yards) .. "|r", icon = ICONS.near,
			tip = { "Also here: " .. (near.title or ""), near.sub or nil }, onClick = questDetail(near.st and near.st.q),
			plain = string.format("Also here: %s · %s", near.title or "", ns.YardsText(near.yards)) }
	end
	local go = ns.GuideAsYouGo and ns.GuideAsYouGo()
	if go then   -- kill objectives of other quests right around you: as you meet them (Guide.lua)
		local t = {}
		for _, x in ipairs(go) do t[#t + 1] = x.text end
		ctx[#ctx + 1] = { key = "asyougo", text = GREY .. "As you go: |r" .. WHITE .. table.concat(t, ", ") .. "|r", icon = ICONS.kill,
			tip = { "As you go", "Other quests' mobs are right around you: kill them as you meet them.", table.concat(t, "\n") },
			plain = "As you go: " .. table.concat(t, ", ") }
	end
	local held = ns.GuideHeld and ns.GuideHeld()
	if held then   -- quests here held for a camp of mobs well over you (Guide.lua's GuideHeld, 2026-11-27)
		local htip = { "Held for now", "Their giver or objectives are in a camp of mobs well over your level: the guide moves on and brings them back then." }
		for _, h in ipairs(held) do htip[#htip + 1] = ns.GuideHeldWords(h) end
		local first = ns.GuideHeldWords(held[1], true) .. (#held > 1 and string.format(" +%d more", #held - 1) or "")
		ctx[#ctx + 1] = { key = "held", text = GREY .. "Held: |r" .. WHITE .. first .. "|r", icon = ICONS.held, tip = htip,
			onClick = questDetail(held[1].st and held[1].st.q), plain = "Held: " .. first }
	end
	-- low on ammo or food with a vendor close by, gear to repair, grays to sell (Services.lua): a click points the arrow
	-- at the nearest one, then back to the guide once you're there (2026-12-07)
	local restock, _, rkind = nil, nil, nil
	if ns.RestockLine then restock, _, rkind = keptRow("restock", ns.RestockLine) end
	if restock then
		local rtip = { ns.UI.Plain(restock) }
		if rkind and ns.Near then rtip[#rtip + 1] = "Click: the arrow points there, then back to the guide." end
		ctx[#ctx + 1] = { key = "restock", text = restock, icon = ICONS.restock, tip = rtip, plain = ns.UI.Plain(restock),
			onClick = (rkind and ns.Near) and function() ns.Near(rkind) end or nil }
	end
	-- a profession rank you can train, its trainer right here (Professions.lua's ns.ProfTrainHere, 2026-12-07)
	local pt = ns.ProfTrainHere and keptRow("proftrain", ns.ProfTrainHere)
	if pt then
		ctx[#ctx + 1] = { key = "proftrain", text = WHITE .. pt.text .. "|r", icon = ns.ProfIcon and ns.ProfIcon(pt.prof) or ICONS.proftrain,
			tip = pt.tip, onClick = pt.onClick, plain = pt.text }
	end
	-- a tip for a newer player: one page of Details you haven't opened yet, once a session (Details.lua's ns.TipRow)
	local tip = ns.TipRow and not quietNowIs() and ns.TipRow()
	if tip then
		ctx[#ctx + 1] = { key = "tip", text = GREY .. "Tip: |r" .. WHITE .. tip.text .. "|r", icon = ICONS.note, wrap = true,
			tip = { "Tip", tip.text, "Click: open it.", "Right-click: hide this tip." }, onClick = tip.open,
			onRightClick = tip.hide, plain = "Tip: " .. tip.text }
	end
	-- your bags nearly full (or Bags row always): the least valuable stack, a click sells it at a vendor, shift-click
	-- deletes it (Bags.lua)
	local brow, btip, bx, bfull = nil, nil, nil, false
	if ns.BagsRow then brow, btip, bx, bfull = ns.BagsRow() end
	if brow then
		ctx[#ctx + 1] = { key = "bags", text = WHITE .. brow .. "|r", icon = ICONS.bags, tip = btip,
			onClick = function() if ns.BagsClick then ns.BagsClick(bx) end end, plain = brow,
			pinned = ns.db.settings.bagsRow == true or bfull == true }   -- (no slot free: always on the box)
	end
	-- a farm session running (Farm.lua): what it's brought, an hour
	local farm, ftip = nil, nil
	if ns.FarmRow then farm, ftip = keptRow("farm", ns.FarmRow) end
	if farm then
		ctx[#ctx + 1] = { key = "farm", text = WHITE .. farm .. "|r", icon = ICONS.pace, tip = ftip, plain = farm,
			onClick = function() ns.ShowDetails("farming") end }
	end
	-- Mount money: the nodes you can gather that are worth most here (Gold.lua)
	local gather, gl = nil, nil
	if ns.GatherHereLine then gather, gl = keptRow("gather", ns.GatherHereLine) end
	if gather then
		local gtip = { "Worth gathering here", "Each node's worth at today's prices. Your tracking shows which are up; " ..
			"their tooltips say if one's worth the stop." }
		for _, x in ipairs(gl or {}) do gtip[#gtip + 1] = ns.NodeWords(x.name) end
		ctx[#ctx + 1] = { key = "gather", text = GREY .. gather .. "|r", icon = ICONS.node, tip = gtip, plain = gather }
	end
	-- a profession's drop the mobs here have, still short for its climb (ProfCoach.lua's ns.ProfKeepHere: by zone)
	local kp = ns.ProfKeepHere and keptRow("keep", ns.ProfKeepHere)
	if kp then
		ctx[#ctx + 1] = { key = "keep", text = GREY .. kp.text .. "|r", icon = ns.ProfIcon and ns.ProfIcon(kp.prof) or ICONS.restock,
			tip = kp.tip, onClick = kp.onClick, plain = kp.text }
	end
	-- your crafting climb, in a city or an inn: a click opens its list (ProfCoach.lua's panel, 2026-12-14)
	local cl = ns.ProfClimbRow and keptRow("climb", ns.ProfClimbRow)
	if cl then
		ctx[#ctx + 1] = { key = "climb", text = GREY .. cl.text .. "|r", icon = ns.ProfIcon and ns.ProfIcon(cl.prof) or ICONS.restock,
			tip = cl.tip, onClick = cl.onClick, plain = cl.text }
	end
	-- a rogue's: the step's mobs right here have pockets (Pickpocket.lua)
	local pp = ns.PickpocketHere and ns.PickpocketHere(g)
	if pp then ctx[#ctx + 1] = { key = "pickpocket", text = pp.text, icon = pp.icon, tip = pp.tip, plain = pp.plain, camp = pp.camp } end
	if ns.GoalReached and ns.GoalReached(me) then   -- done: what's next (Settings: Next goal ideas)
		ctx[#ctx + 1] = { key = "goal", text = GREEN .. "Goal reached!|r " .. WHITE .. "Pick the next one|r", icon = ICONS.gold,
			tip = { "Goal reached: pick the next one", "Level 60, a crafting milestone, the epic mount... Click: " ..
				ns.SettingPath("goal") },
			onClick = function() if ns.ShowSettings then ns.ShowSettings("goal") end end,
			plain = "Goal reached: pick the next one (" .. ns.SettingPath("goal") .. ")" }
	end
	local sug = keptRow("suggest", function() local t = {}; suggestRows(t); return t end)   -- (a dungeon at its best, an event on)
	for i, s in ipairs(sug) do s.key = s.key or (i == 1 and "dungeon" or "event"); ctx[#ctx + 1] = s end
	-- today's bounty while it isn't done, last of all (not in CTX_ORDER): on the box when there's room, else on the
	-- status line's hover (Fun.lua's ns.BountyRow; 2026-12-15, the engagement review)
	local br = not quietNowIs() and ns.BountyRow and ns.BountyRow()
	if br and not br.done then
		ctx[#ctx + 1] = { key = "bounty", text = GREY .. br.text .. "|r", icon = ICONS.note, tip = br.tip, onClick = br.onClick,
			plain = br.text }
	end
	-- in CTX_ORDER (stable: rows of one kind keep their order)
	local ordered = true
	for i = 2, #ctx do
		if (CTX_RANK[ctx[i].key] or 99) < (CTX_RANK[ctx[i - 1].key] or 99) then ordered = false; break end
	end
	if ordered then return ctx end
	for i, c in ipairs(ctx) do c.at = i end
	table.sort(ctx, function(a, b)
		local ra, rb = CTX_RANK[a.key] or 99, CTX_RANK[b.key] or 99
		if ra ~= rb then return ra < rb end
		return a.at < b.at
	end)
	return ctx
end

local function guideBox(me, guide, log, gold, model, head, steps)
	local n, y = 0, 0
	frame.ctxRow, frame.bagsRow, frame.versionsRow, frame.catchUpRow = nil, nil, nil, nil
	frame.entriesRow, frame.pickpocketRow = nil, nil
	local more = {}   -- what didn't make the box: on the status line's hover
	local byId = {}
	for _, e in ipairs(log) do byId[e.id] = e end
	-- catching up: its card first, the guide's step under it (CatchUp.lua)
	local cu = catchUpCard()
	if cu then n, y = placeCatchUp(n, y, cu) end
	-- the step you're on (right-click: skip it)
	local g = guide[1]
	local tip = { g.title or "" }
	if g.sub and g.sub ~= "" then tip[#tip + 1] = g.sub end
	local sure = SURE[ns.WhereSure(g) or ""]   -- (the place line's icon, said on the hover)
	if sure then tip[#tip + 1] = sure[2] end
	if g.why then tip[#tip + 1] = "Why: " .. g.why end
	-- what the quest needs that its objectives don't say (wowgold.questnotes, from the Classic server's own scripts;
	-- 2026-12-01, the play session: Verog only comes when you kill Kolkar). Not on a hand-in: it's done by then
	-- (each quest of a step that's several at once: the first one's note on the box, all of them here. 2026-12-26: the
	-- Burning Gem's was the second quest's, under Sceptre of Light)
	local note
	local notes = g.st and g.st.k ~= "t" and ns.qdb and ns.qdb.notes
	for _, q in ipairs(notes and (g.quests or { g.st.q }) or {}) do
		if notes[q] then
			note = note or notes[q]
			tip[#tip + 1] = "Note: " .. notes[q]
		end
	end
	if g.st and g.st.q and g.st.q > 0 then tip[#tip + 1] = "Click: the quest's details" end
	tip[#tip + 1] = "Right-click (or Skip): skip this step. Details > Guide > Undo last skip brings it back"
	local cardLines
	n, y, cardLines = placeCard(n, y, g, byId, { tip = tip, onClick = questDetail(g.st and g.st.q),
		onRightClick = function() if ns.GuideSkip then ns.GuideSkip() end end })
	local card = blocks[n]
	-- (its item is in your bank: the bank steps' button)
	local held = g.where and g.where.take
	if held and held.take == "bank" then placeTake(card, { { items = { { item = held.id, qty = held.n } } } }, "take") end
	if card.body:IsShown() then frame.distBlock, frame.distStep = card, g else frame.distBlock = nil end
	-- the context rows: the first ones there are, in CTX_ORDER, as many as the card leaves room for
	local max = ns.QuestLogMax and ns.QuestLogMax() or 20
	local full = #log >= max - NEARLY_FULL
	local ctx = contextRows(me, g, log, note, full)
	local ctxKeys = {}
	for _, c in ipairs(ctx) do if c.key then ctxKeys[c.key] = true end end
	local budget = math.max(1, math.min(2, CARD_LINES - cardLines))
	local shown = 0
	for _, c in ipairs(ctx) do
		local fits = not c.hoverOnly and ((shown < budget and not (c.question and shown > 0)) or c.pinned)
		if fits and shown > 0 and ctx[1].question then fits = c.pinned == true end   -- (a question stands alone)
		if not fits then
			more[#more + 1] = c.plain
		elseif c.question then
			n, y = placeQuestion(n, y, c.question)
			shown = shown + 1
		else
			n = n + 1
			y = placeBlock(n, y, c.text, nil, { icon = c.icon, row = true, tip = c.tip, onClick = c.onClick,
				onRightClick = c.onRightClick, wrap = c.wrap, maxLines = c.wrap and 3 or nil })
			if c.key == "tip" then frame.tipRow = blocks[n] end   -- (tests)
			if shown == 0 then frame.ctxRow = blocks[n] end   -- (tests)
			if c.key == "bags" then frame.bagsRow = blocks[n] end   -- (tests)
			if c.key == "versions" then frame.versionsRow = blocks[n] end   -- (tests)
			if c.key == "entries" or c.key == "pickpocket" then frame[c.key .. "Row"] = blocks[n] end   -- (tests)
			if c.camp and ns.PickpocketPlaced then ns.PickpocketPlaced(c.camp) end
			shown = shown + 1
		end
	end
	-- the loop strip: where you are in the hub loop (in place of "then X · then Y")
	if guide[2] then
		y = placeStrip(y, ns.NextLoopKept(steps))
	elseif frame.strip then
		frame.strip:Hide()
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
	-- the spine and the status line: level, how far into it (and what your finished quests' hand-ins add), your log;
	-- Skip and Details at its right
	local sp = ns.NextSpine(log)
	local level, pct = sp.level, math.floor(sp.pct * 100)
	local ghostPct = math.floor(sp.ghost * 100 + 0.5)
	local listOpen = ns.db.settings.nextQuestsShown == true
	-- two hovers, each its own (2026-12-15, the owner: "can we structure these tooltips better so its not just a mass
	-- of text that no one will read", and "tool tip right above shows a lot of the same text"): the bar's has your
	-- level, your goal and its mount money and your pace; the status line's has what the bar's doesn't: the gold
	-- steps, what's here right now, your quests. Sections with their figures side by side (UI.TipLines)
	local handIn = (sp.quests > 0 and ghostPct > 0) and (sp.ding and string.format("Hand in your %d finished %s: that's level %d.",
			sp.quests, sp.quests == 1 and "quest" or "quests", level + 1)
		or string.format("Your %d finished %s add %d%% when you hand %s in.", sp.quests, sp.quests == 1 and "quest" or "quests",
			ghostPct, sp.quests == 1 and "it" or "them")) or nil
	local mline, mtip, mount = nil, nil, nil   -- Mount money: "38g/100g" and its figures (Gold.lua)
	if ns.MountLine then mline, mtip, mount = ns.MountLine() end
	local spineTip = { string.format("Level %d · %d%% of the way to %d", level, pct, level + 1) }
	if handIn then spineTip[#spineTip + 1] = { note = handIn } end
	-- (the goal, when it isn't the mount money below: that one heads its own section)
	if head and not mline then spineTip[#spineTip + 1] = { l = "Goal", r = head } end
	for _, l in ipairs(mtip or {}) do spineTip[#spineTip + 1] = l end
	for _, l in ipairs(ns.PaceRows and ns.PaceRows() or {}) do spineTip[#spineTip + 1] = l end
	-- (a click opens the page about it, 2026-12-10: the Gold page for your mount money, else the guide's)
	spineTip[#spineTip + 1] = { click = mline and "Click: your mount money on the Gold page" or "Click: the Guide page" }
	y = placeSpine(y, sp, mline, spineTip, mount)
	frame.spine.onClick = function() if ns.ShowDetails then ns.ShowDetails(mline and "gold" or "guide") end end
	local stip = { string.format("Level %d · %d%% · quests %d/%d", level, pct, #log, max) }
	if handIn then stip[#stip + 1] = { note = handIn } end
	local gl = goldLines(model)
	if #gl > 0 then
		stip[#stip + 1] = { head = "Gold steps", right = "Details > Gold" }
		for _, l in ipairs(gl) do stip[#stip + 1] = l end
	end
	-- what's here now, and the rows the box had no room for: "Label: what" side by side when it's short
	local now = {}
	for _, l in ipairs(liveLines(me, ctxKeys)) do now[#now + 1] = ns.UI.Plain(l) end
	for _, l in ipairs(more) do now[#now + 1] = ns.UI.Plain(l) end
	if #now > 0 then
		stip[#stip + 1] = { head = "Right now" }
		for _, l in ipairs(now) do
			local a, b = l:match("^([^:]+):%s*(.+)$")
			stip[#stip + 1] = (a and #a <= 22 and #b <= 46) and { l = a, r = b } or l
		end
	end
	stip[#stip + 1] = { head = "Your quests", right = string.format("%d/%d", #log, max) }
	stip[#stip + 1] = { l = "To hand in", r = ns.UI.PlainShort(gold) }
	stip[#stip + 1] = { click = listOpen and "Click: fold your quests" or "Click: your quests, with what's left and where to hand each in" }
	local _, wOpen = placeButton("Details", 0, y - 3, function() if ns.ShowDetails then ns.ShowDetails("today") end end,
		{ "Details", "Everything else in Goldfang: Today, your plan, the leveling guide's pages, your review, trophies and Settings." }, true)
	-- (2026-12-10, the owner: a new player "didn't seem to realize how much extra there was outside of the guide panel":
	-- the gold side gets its own door)
	local _, wGold = placeButton("Gold", wOpen + 2, y - 3, function() if ns.ShowDetails then ns.ShowDetails("gold") end end,
		{ "Gold", "The Gold page: today's gold steps, a plan for the time you have, your mount money and what to sell." }, true)
	wOpen = wOpen + wGold + 2
	local _, wSkip = placeButton("Skip", wOpen + 2, y - 3, function() if ns.GuideSkip then ns.GuideSkip() end end,
		{ "Skip " .. (g.title or "this step"), "Also: right-click the step. Details > Guide > Undo last skip brings it back" }, true)
	n = n + 1
	-- (2026-12-07, UI step 2: the mount figure moved to the spine, where it has a coin and room; "+12%" is what the
	-- finished quests' hand-ins add, green as done things are)
	y = placeBlock(n, y, string.format("%sL%d · %d%%%s%s · %s%d/%d|r", GREY, level, pct,
		ghostPct > 0 and (" " .. GREEN .. "+" .. ghostPct .. "%|r") or "", GREY, full and RED or GREY, #log, max), nil,
		{ row = true, tip = stip, inset = wOpen + wSkip + 8, minH = BTN_H - 4,
			onClick = function()
				ns.db.settings.nextQuestsShown = not (ns.db.settings.nextQuestsShown == true) or nil
				ns.RefreshTracker()
			end })
	frame.status = blocks[n]   -- (tests)
	if listOpen then n, y = placeQuests(n, y, log) end
	return n, y, 0
end

-- ---------------------------------------------------------------- the gold plan's box (the guide off)
-- A bank character, 60, the guide off: the box is the gold plan, as before (2026-11-15 layout): your goal reached, the
-- top 3 steps (as on Today), your group, "Right now" while you're killing things, then your quests.
-- (goldOnly: the Gold tab's, no quests, questions or what's around you: 2026-12-14, the owner, "quests shouldn't even
-- show?")
local function goldBox(me, log, gold, model, goldOnly, goal)
	local n, y = 0, 0
	-- (no companion: the Gold tab from the addon's own data, your mount money at its top: 2026-12-15, ns.GoldTabRows)
	local own = goldOnly and not (ns.HasCompanion and ns.HasCompanion())
	local ownHead = own and not goal and ns.MountGoalHead and ns.MountGoalHead()
	if ownHead then ownHead = { name = ownHead.name, headPct = ownHead.pct } end
	local mine = goldOnly and goal and ns.OwnMountFirst(goal)
	if mine then goal = { name = mine.name, headPct = mine.pct } end
	if goldOnly then y = ns.NextHeader(true, goal or ownHead or nil, y) + 4 end   -- (your goal and how far along, with its bar)
	frame.versionsRow, frame.bountyRow = nil, nil
	local vr = versionsRow()   -- (the companion and this addon at different versions: first)
	if vr then
		n = n + 1
		y = placeBlock(n, y, vr.text, nil, { icon = vr.icon, row = true, tip = vr.tip, onClick = vr.onClick, wrap = true, maxLines = 3 })
		frame.versionsRow = blocks[n]   -- (tests)
	end
	frame.entriesRow = nil
	local er = entriesRow()   -- (the dungeon entry limit near: a farm at 60 has the guide off)
	if er then
		n = n + 1
		y = placeBlock(n, y, er.text, nil, { icon = er.icon, row = true, tip = er.tip, wrap = true, maxLines = 2 })
		frame.entriesRow = blocks[n]   -- (tests)
	end
	if ns.GoalReached and ns.GoalReached(me) then   -- done: what's next (Settings: Next goal ideas)
		n = n + 1
		y = placeBlock(n, y, GREEN .. "Goal reached!|r " .. WHITE .. "Pick the next one|r", { GREY .. "Level 60, a crafting milestone, the epic mount...|r" },
			{ onClick = function() if ns.ShowSettings then ns.ShowSettings("goal") end end })
	end
	local q = not goldOnly and ns.NextQuestion()   -- (the guide on with no steps: still asked)
	if q then n, y = placeQuestion(n, y, q) end
	frame.catchUpRow = nil
	local cu = not goldOnly and catchUpCard()   -- (catching up with no steps: its card still, CatchUp.lua)
	if cu then n, y = placeCatchUp(n, y, cu) end
	local near = not goldOnly and ns.GuideNearby and ns.GuideNearby()
	if near then
		n = n + 1
		y = placeBlock(n, y, WHITE .. "Also here: " .. (near.title or "") .. "|r" .. GREY
			.. " · " .. ns.YardsText(near.yards) .. "|r", nil,
			{ icon = ICONS.near, row = true, tip = { "Also here: " .. (near.title or ""), near.sub or nil },
				onClick = questDetail(near.st and near.st.q) })
	end
	local go = not goldOnly and ns.GuideAsYouGo and ns.GuideAsYouGo()
	if go then
		local t = {}
		for _, x in ipairs(go) do t[#t + 1] = x.text end
		n = n + 1
		y = placeBlock(n, y, GREY .. "As you go: |r" .. WHITE .. table.concat(t, ", ") .. "|r", nil,
			{ icon = ICONS.kill, row = true, tip = { "As you go", "Other quests' mobs are right around you: kill them as you meet them." } })
	end
	for i, st in ipairs(model.steps or {}) do
		if i > STEPS then break end
		local m = st.meta or {}
		local title, sub = m.title, m.sub
		if not title and ns.SplitStep then title, sub = ns.SplitStep(st.text) end
		n = n + 1
		local tip = (m.groups or m.key) and { title } or nil
		local sells = false
		for _, g in ipairs(m.groups or {}) do
			sells = sells or g.sell
			if g.label then tip[#tip + 1] = { head = g.label } end
			for _, x in ipairs(g.items) do
				tip[#tip + 1] = { l = (ns.ItemName(x.item)), r = "x" .. (x.qty or 1) .. ((x.gain or 0) >= 1 and "  +" .. ns.Money(x.gain) or "") }
			end
		end
		if m.take then tip[#tip + 1] = { note = "At the bank, the Take out button here moves these to your bags." } end
		if m.put then tip[#tip + 1] = { note = "At the bank, the Put in button here moves these to your bank." } end
		if sells then tip[#tip + 1] = { note = "Right-click an item to keep it: Goldfang stops saying to sell it." } end
		if m.key then tip[#tip + 1] = { note = "Right-click here: skip this step for 24 h." } end
		y = placeBlock(n, y, string.format("%s%d.|r %s%s|r", YELLOW, st.n or i, WHITE, title or ""),
			sub and not m.groups and { GREY .. ns.UI.Plain(sub) .. "|r" } or nil,
			{ tip = tip, onClick = function()
				if m.action and ns.StepClick then return ns.StepClick(m.action) end
				openToday()
			end, onRightClick = m.key and function() ns.SkipStep(m.key); ns.PlanAgain() end or nil })
		if m.groups then y = placeItems(n, title, m.groups, m.note) end
		if (m.take or m.put) and m.groups then placeTake(blocks[n], m.groups, m.put and "put" or "take") end
	end
	-- (the companion's quiet line stays last, under the timed plan and the bounty)
	local quiet = {}
	if own and ns.GoldTabRows then
		for _, r in ipairs(ns.GoldTabRows()) do
			if r.quiet then
				quiet[#quiet + 1] = r
			else
				n = n + 1
				y = placeBlock(n, y, (r.warn and RED or WHITE) .. r.text .. "|r", nil,
					{ icon = r.icon, row = true, tip = r.tip, onClick = r.onClick, wrap = true, maxLines = r.wrap or 2 })
			end
		end
	end
	-- a timed gold plan running (Gold.lua), the raid lockout's best day to sell (Gold.lua) and today's bounty
	-- (Fun.lua): 2026-12-15, the engagement review
	for _, r in ipairs({ ns.HourBoxRow and ns.HourBoxRow() or false, goldOnly and ns.LockoutRow and ns.LockoutRow() or false,
			goldOnly and ns.BountyRow and ns.BountyRow() or false }) do
		if r then
			n = n + 1
			y = placeBlock(n, y, (r.done and GREY or WHITE) .. r.text .. "|r", nil, { icon = r.icon or ICONS.note, row = true,
				tip = r.tip, onClick = r.onClick, wrap = true, maxLines = 2 })
			if r.tip and r.tip[1] == "Today's bounty" then frame.bountyRow = blocks[n] end   -- (tests)
		end
	end
	for _, r in ipairs(quiet) do
		n = n + 1
		y = placeBlock(n, y, GREY .. r.text .. "|r", nil,
			{ icon = r.icon, row = true, tip = r.tip, onClick = r.onClick, wrap = true, maxLines = r.wrap or 2 })
	end
	-- your crafting climb's next craft, wherever you are: a click opens its list (ProfCoach.lua, 2026-12-14's Gold tab)
	local cl = ns.ProfClimbRow and ns.ProfClimbRow(true)
	if cl then
		n = n + 1
		y = placeBlock(n, y, GREY .. cl.text .. "|r", nil, { icon = ns.ProfIcon and ns.ProfIcon(cl.prof) or ICONS.restock, row = true,
			tip = cl.tip, onClick = cl.onClick })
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
	local live = liveLines(me, NOW_ROWS)
	local restock = ns.RestockLine and ns.RestockLine()   -- low on ammo or food with a vendor close by (Services.lua)
	if restock then table.insert(live, #live + ((ns.PaceLine and ns.PaceLine()) and 0 or 1), restock) end   -- (before the pace, as before)
	if #live > 0 then
		n = n + 1
		y = placeBlock(n, y, GREY .. "Right now|r", live)
	end
	-- (a dungeon at its best and an event on: rows a click opens the page of. They were lines that named the page to find)
	for _, r in ipairs(nowRows()) do
		n = n + 1
		y = placeBlock(n, y, r.text, nil, { icon = ICONS.map, row = true, tip = r.tip, onClick = r.onClick })
	end
	if goldOnly then
		if n == 0 then   -- (nothing for gold just now: said, not an empty box)
			n = n + 1
			y = placeBlock(n, y, GREY .. "No gold steps right now.|r", { GREY .. "Details > Today has your plan.|r" },
				{ onClick = openToday })
		end
		return n, y, 0
	end
	local max = ns.QuestLogMax and ns.QuestLogMax() or 20
	if #log > 0 then
		n = n + 1
		y = placeBlock(n, y, string.format("%sQuests  %s%d/%d|r%s · %s to hand in|r", GREY, #log >= max - NEARLY_FULL and RED or GREY, #log, max,
			GREY, ns.UI.PlainShort(gold)), nil)
	end
	local drop = (ns.GuideOn and ns.GuideOn() and ns.GuideUnneeded) and ns.GuideUnneeded(log) or {}
	if #drop > 0 then n, y = placeDrop(n, y, drop) end
	n, y = placeQuests(n, y, log)
	return n, y, 0
end

local refresh
local PLAN_AGAIN = 30   -- seconds
local planKey, planHeld, planAt, bagGen = nil, nil, 0, 0
-- (your money and bags change with each loot: the plan worked out again for them at most every PLAN_SOON seconds. It
-- was after each, ~0.5 M instructions with a long auction history; 2026-12-08, the owner's Details > Speed, "Guide box"
-- 147 ms questing in Stonetalon)
local PLAN_SOON = 10
-- (shopping: the Gold tab in a city or an inn, 2 s. 2026-12-14, the owner, Simple Wood bought at a vendor: "it updated
-- but it was slow")
local PLAN_SHOP = 2
local function planSoon()
	return (ns.db and (ns.db.settings.boxTab == "gold" or ns.db.settings.boxTab == "prof") and IsResting and IsResting()) and PLAN_SHOP or PLAN_SOON
end
local planWait = false
-- the gold plan's key: worked out again when it moves (refresh below); what you hold, apart
local function planKeyNow(me)
	local now = GetTime and GetTime() or 0
	return table.concat({ tostring(me), tostring(ns.data), tostring(ns.prices), tostring(ns.db.settings.reserve), tostring(ns.SummaryText),
		math.floor(now / PLAN_AGAIN) }, "|"), GetMoney() .. "|" .. bagGen
end
-- the plan due again: its key moved, or what you hold did and PLAN_SOON has passed since it was last worked out
local function planDue(me)
	local key, held = planKeyNow(me)
	local now = GetTime and GetTime() or 0
	return key ~= planKey or not ns.summaryModel or (held ~= planHeld and (now - planAt >= planSoon() or now < planAt)), key, held, now
end
-- what you hold read, the plan worked out from it and the box drawn, all now (the bank step's Take out button)
function ns.PlanAgain()
	if ns.NoteBank then ns.NoteBank(); ns.NoteBags() end
	planKey = nil
	ns.RefreshTracker()
end
-- (the open window drawn again after a guide pass takes the plan as it is: Details.lua, ns.detailsKeep)
function ns.PlanKept(me) return not planDue(me) end
-- the box's dear parts a frame ahead of its redraw (the guide's, after a pass: Guide.lua's stage): the gold plan when
-- it's due, the bags row and the restock line, each kept by its own (the plan: planKey; the bags: Bags.lua's kept least
-- worth; restock: Services.lua's RESTOCK_FOR). 2026-12-11, Goldfang Perf in game: the box's redraw after a fight 8-18 ms
-- in one frame, those three most of it
function ns.TrackerPrep()
	if not ns.db or ns.db.settings.questTracker == false or quietNowIs() then return end
	local me = ns.PlayerName and ns.PlayerName()
	if me and ns.data and ns.data.plan and ns.SummaryText then
		local due, key, held, now = planDue(me)
		if due then pcall(ns.SummaryText, me, GetMoney()); planKey, planHeld, planAt = key, held, now end
	end
	if ns.BagsRow then pcall(ns.BagsRow) end
	if ns.RestockLine then pcall(ns.RestockLine) end
end
-- the guide box hidden with its x (Settings > Display > Guide box off), and back: the minimap button, Details' title bar
-- and a key binding (2026-12-14). ns.GuideBoxHidden(), ns.ShowGuideBox(on)
function ns.GuideBoxHidden() return ns.db ~= nil and ns.db.settings.questTracker == false end
function ns.ShowGuideBox(on)
	if not ns.db then return end
	if on == nil then on = ns.GuideBoxHidden() end
	ns.db.settings.questTracker = on and true or false
	if ns.RefreshTracker then ns.RefreshTracker() end
	if ns.RefreshDetails then ns.RefreshDetails() end
end
do   -- (Key Bindings > AddOns > Goldfang: "show or hide the guide box", Goldfang_Guide's Bindings.xml)
	local b = CreateFrame("Button", "GoldfangBoxButton", UIParent)
	b:Hide()
	b:SetScript("OnClick", function() ns.ShowGuideBox() end)
end

-- a profession you craft with (the profession tab is there for it): looked at again when the skill book changes, or a
-- minute on
local profKnown, profAt, profFirst = nil, -1e9, nil
local function hasProf()
	local now = GetTime and GetTime() or 0
	if profKnown == nil or now - profAt > 60 or now < profAt then
		profKnown, profAt, profFirst = false, now, nil
		for p in pairs(ns.LiveProfessions and ns.LiveProfessions() or {}) do
			if ns.ProfessionKey and ns.ProfessionKey(p) and not (ns.GATHER_ONLY and ns.GATHER_ONLY[p]) then
				profKnown = true
				if p ~= "Cooking" and p ~= "First Aid" and (not profFirst or p < profFirst) then profFirst = p end
			end
		end
	end
	return profKnown
end
function ns.BoxProfsAgain() profKnown = nil end
-- the profession the box is showing, or nil; and the box turned to one's (the profession window's panel, the Gold tab's row)
function ns.BoxProf() return frame and frame:IsShown() and frame.profShown or nil end
function ns.ShowProfTab(prof)
	local s = ns.db.settings
	s.boxTab, s.trackerCollapsed, s.questTracker = "prof", false, true
	s.boxProf = s.boxProf or {}
	s.boxProf[ns.CharKey()] = prof or s.boxProf[ns.CharKey()]
	ns.BoxProfsAgain()
	ns.RefreshTracker()
	if ns.ProfPC and ns.ProfPC.open then pcall(ns.ProfCoachRefresh) end
end

local arrowTab, arrowSteps
function ns.RefreshTracker()   -- (each NPC decoded once for the whole redraw: ns.QBatch)
	if ns.QBatch then ns.QBatch(refresh) else refresh() end
	-- (the arrow goes to the tab's step, ns.TabStep: pointed again only when the tab or its steps changed. Which bank or
	-- vendor is nearest as you walk is the guide's own passes' to look at: at every redraw it was +18% in a camp)
	local tab = ns.db and ns.db.settings.boxTab
	local steps = tab == "gold" and ns.summaryModel or tab == "prof" and ns.profSteps or nil
	if tab ~= "gold" and tab ~= "prof" then tab = nil end
	if tab ~= arrowTab or steps ~= arrowSteps then
		arrowTab, arrowSteps = tab, steps
		if ns.PointArrow then ns.PointArrow() end
	end
end
refresh = function()
	if not ns.db then return end
	stale = false   -- (what changed before now is drawn: later()'s wait needn't draw it again)
	adviceNow = {}
	if ns.db.settings.questTracker == false then   -- (off)
		if frame then frame:Hide() end
		return
	end
	if not frame then Build() end
	quietNow = quietNowIs()
	quietDrawn = quietNow   -- (the last redraw lighter: one in full due once it's over)
	local me = ns.PlayerName()
	-- the goal and the next steps (the Today model)
	local companion = ns.data and ns.data.plan   -- without it (Goldfang on its own): just your quests
	-- (the gold plan worked out again when your money or bags change, new data comes, or every PLAN_AGAIN seconds: it was
	-- worked out at every redraw, ~1.4 ms, and the guide redraws the box after each of its passes, every few seconds on
	-- the move. 2026-12-06, the owner's profiler at 23 in the Barrens, "getting stutters")
	if companion and ns.SummaryText and not quietNow then
		local due, key, held, now = planDue(me)
		if due then
			pcall(ns.SummaryText, me, GetMoney()); planKey, planHeld, planAt = key, held, now
		elseif held ~= planHeld and not planWait and C_Timer and C_Timer.After
				and (not (ns.GuideOn and ns.GuideOn()) or ns.db.settings.boxTab == "gold" or ns.db.settings.boxTab == "prof") then   -- (the Gold tab: its own)
			-- (what you hold moved meanwhile: the box drawn again when the plan's due, should nothing else draw it; the
			-- gold box's only, the plan its steps: the guide's has it on the status line's hover, drawn again soon enough)
			planWait = true
			C_Timer.After(math.max(0.1, planSoon() - (now - planAt)), function()
				planWait = false
				local _, held2 = planKeyNow(me)
				if held2 ~= planHeld then ns.RefreshTracker() end   -- (not drawn since: the plan's still behind)
			end)
		end
	end
	-- "Mount at 40 · 21%": the goal you're working toward and how far along
	local adv = companion and ns.data.plan.advice and ns.data.plan.advice[me]
	local goal = adv and adv.goal
	local head = (goal and goal.name and (goal.name .. (ns.headGoal and (" · " .. ns.UI.Plain(ns.headGoal)) or "")))
		or (ns.headGoal and ns.UI.Plain(ns.headGoal)) or nil
	-- (a bank character has no mount to save for: the account's goal isn't its own, and Today says the bank's part.
	-- 2026-12-15, the owner on a bank: "the mount text in the header breaks")
	if ns.IsBank and ns.IsBank(me) then head = nil end
	local model = (companion and ns.summaryModel) or { steps = {} }
	-- the levelling guide (Guide.lua): the step you're on (the arrow points at it), then the two after it. With it, the
	-- guide's box; without, the gold plan's
	local warming = ns.GuideWarming and ns.GuideWarming()   -- (the first pass after login on its way: Guide.lua)
	local steps = (not warming and ns.GuideSteps and ns.GuideSteps(8)) or {}   -- (8: the loop strip's; a pass always has 8)
	local guide = {}
	for i = 1, math.min(3, #steps) do guide[i] = steps[i] end
	-- (the first pass after login still running, a frame at a time: a line saying so, the guide's box, not the gold one)
	if #guide == 0 and warming then
		guide[1] = { title = "Working out your route...", sub = "", why = "", warming = true }
	end
	local compact = #guide > 0
	-- (the Gold tab: the gold box with the guide on; never in a fight)
	local goldTab = compact and ns.db.settings.boxTab == "gold" and not quietNow
	local crafts = hasProf()
	local profTab = crafts and ns.db.settings.boxTab == "prof" and not quietNow
	local folded = ns.db.settings.trackerCollapsed
	-- (the tabs there are, one under the other; one alone isn't a choice. Laid out again only when they change)
	local p = crafts and (ns.db.settings.boxProf and ns.db.settings.boxProf[ns.CharKey()] or profFirst) or nil
	local key = (compact and 1 or 0) + (goldTab and 2 or 0) + (crafts and 4 or 0) + (profTab and 8 or 0) + (folded and 16 or 0)
	if frame.railKey ~= key or frame.railProf ~= p then
		frame.railKey, frame.railProf = key, p
		local at = 1
		for _, t in ipairs({ { frame.tabLevel, compact, compact and not goldTab and not profTab },
				{ frame.tabGold, true, goldTab or (not compact and not profTab) }, { frame.tabProf, crafts, profTab } }) do
			t[1]:SetShown(t[2])
			t[1]:SetActive(t[3] == true)
			if t[2] then
				t[1]:SetPoint("TOPLEFT", 1, -at)
				at = at + RAIL - 2
			end
		end
		if crafts then   -- (its icon: the profession you follow, else your first)
			setTexture(frame.tabProf.icon, p and ns.ProfIcon(p) or "Interface\\Icons\\Trade_BlackSmithing")
		end
		frame.rail:SetHeight(at + 1)
		frame.rail:SetShown(not folded and (compact or crafts))
	end
	-- (up to the gear, cut short there: 2026-12-14, it ran over Details and the gear)
	if not frame.headSet then
		frame.headSet = true
		frame.head:ClearAllPoints()
		frame.head:SetPoint("LEFT", frame.bar, "LEFT", ns.UI.MARK_W - 3, 0)
		frame.head:SetPoint("RIGHT", frame.gear, "LEFT", -6, 0)
		frame.head:SetWordWrap(false)
	end
	local log, gold = sortedLog()
	local max = ns.QuestLogMax and ns.QuestLogMax() or 20
	frame.questHead = #log > 0 and string.format("Quests  %d/%d · %s to hand in", #log, max, ns.UI.PlainShort(gold)) or nil
	-- with the guide on, the list is folded (the steps say what's next): a click opens it, and it stays as you left it.
	-- (2026-11-23: nextQuestsShown, a new key: the first version's nextQuestsOpen had it open for the owner)
	ns.db.settings.nextQuestsOpen = nil
	-- (the guide's box has your goal on its status line's hover; folded, the title bar says it)
	if compact or profTab then   -- (which one it is; your goal beside it folded, the Gold tab has it at its top)
		setText(frame.head, (profTab and "Professions" or goldTab and "Gold" or "Leveling") .. ((head and folded) and ("  " .. GREY .. head .. "|r") or ""))
	else
		setText(frame.head, head and ("Guide  " .. GREY .. head .. "|r") or "Guide")
	end
	local miniLabel = folded and "+" or "-"
	if frame.mini.gfLabel ~= miniLabel then frame.mini.gfLabel = miniLabel; frame.mini:SetLabel(miniLabel) end
	frame.openTop:SetShown(folded or not compact or goldTab or profTab)   -- (the guide's box has Open on its status line)
	ns.NextHeader(false)   -- (2026-11-25: the goal row went with the trimmed box; the goal is on the status line's hover)
	frame.distBlock, frame.distStep = nil, nil
	nBtn = 0
	local n, y, div = 0, 0, 0
	frame.profShown = nil
	if profTab and not folded then
		n, y = ns.ProfBoxDraw(me)
	elseif not folded then
		if compact and not goldTab then
			n, y, div = guideBox(me, guide, log, gold, model, head, steps)
		else
			n, y, div = goldBox(me, log, gold, model, goldTab, goal)
		end
	end
	for i = n + 1, #blocks do blocks[i]:Hide() end
	if frame.chips then frame.chips:SetShown(profTab and not folded and frame.chips.on == true) end
	if folded or not compact or goldTab or profTab then   -- (the loop strip and the spine are the guide's box's)
		if frame.strip then frame.strip:Hide() end
		if frame.spine then frame.spine:Hide() end
	end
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

local pending, waits = false, 0
local deferred = false   -- (the box's draw left to the guide's redraw once: due's draw)
-- at most every 2 s (money, bags, XP); not again if the box was drawn since the last of them, and up to 2 s more while
-- the guide is about to draw it (its pass a second after a kill or a loot ends with the box redrawn: two redraws a kill
-- for one change. 2026-12-05, the owner's profiler while questing in a camp)
local function due()
	if stale and waits < 2 and ns.GuideRedrawSoon and ns.GuideRedrawSoon() then
		waits = waits + 1
		C_Timer.After(1, due)
		return
	end
	pending, waits = false, 0
	if not stale then return end
	-- (the gold plan due: worked out in this frame, the box drawn in the next, each with its time noted: Common.lua)
	local timed = ns.FrameTimed or function(f) return f() end
	local shown = ns.db and ns.db.settings.questTracker ~= false
	local me = shown and not quietNowIs() and ns.data and ns.data.plan and ns.SummaryText and ns.PlayerName and ns.PlayerName()
	local planNow, key, held, now
	if me then planNow, key, held, now = planDue(me) end
	-- (and the bags row and the restock line a frame ahead of the box too, each kept by its own: 2026-12-11, Goldfang
	-- Perf in game, the box's redraw 8-18 ms in one frame. Three frames: the plan, those two, the box)
	local function warm()
		if ns.BagsRow then pcall(ns.BagsRow) end
		if ns.RestockLine then pcall(ns.RestockLine) end
	end
	-- (the box's draw a frame or two on: should something have changed meanwhile that the guide's working out, the
	-- guide's own redraw does it, worked out, and this one waits its turn again; the speed check's camp: the box drew a
	-- new log cold, ~7 M instructions in a frame)
	local function draw()
		if stale and not deferred and ns.GuideRedrawSoon and ns.GuideRedrawSoon() then
			deferred, pending = true, true
			-- (just the draw then, its parts worked out already: not the whole of due's frames again. 2026-12-12, the
			-- speed check's test client, a moment's timers 5 rounds deep: the Next box's redraw spilled into the loot's)
			C_Timer.After(2, function()
				pending = false
				if stale then draw() else deferred = false end
			end)
			return
		end
		deferred = false   -- (once: then drawn, the guide's or not)
		pcall(timed, ns.RefreshTracker)
	end
	if me and C_Timer and C_Timer.After and planNow then
		pcall(timed, ns.SummaryText, me, GetMoney())
		planKey, planHeld, planAt = key, held, now
		C_Timer.After(0, function() pcall(timed, warm); C_Timer.After(0, draw) end)
		return
	end
	if shown and C_Timer and C_Timer.After then
		pcall(timed, warm)
		C_Timer.After(0, draw)
		return
	end
	draw()
end
local function later()
	stale = true
	if pending then return end
	pending = true
	C_Timer.After(2, due)
end

-- in a fight the box fades to FADE (Settings > Display > Fade the Next box in combat, on unless you turn it off): full
-- again while you hover it, and while the item button pulses at a "use it here" spot, where the card is what you need.
-- Only the box: the item and target buttons are frames of their own and never fade (2026-12-07, UI step 2). An alpha,
-- set when one of those changes; no redraw
local FADE = 0.4
local inCombat, hovering = false, false
function ns.NextFadeUpdate()
	if not frame then return end
	local s = ns.db and ns.db.settings
	local fade = inCombat and not hovering and s ~= nil and s.nextFade ~= false
		and not (ns.GuideItemPulsing and ns.GuideItemPulsing())
	local a = fade and FADE or 1
	if frame.fadeAlpha ~= a then frame.fadeAlpha = a; frame:SetAlpha(a) end
end
function ns.NextHover(on)
	if on then hovering = true else hovering = (frame and frame.IsMouseOver and frame:IsMouseOver()) == true end
	if inCombat or frame and frame.fadeAlpha and frame.fadeAlpha < 1 then ns.NextFadeUpdate() end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "QUEST_LOG_UPDATE", "QUEST_ACCEPTED", "QUEST_REMOVED", "QUEST_TURNED_IN",
	"UNIT_QUEST_LOG_CHANGED", "ZONE_CHANGED_NEW_AREA", "PLAYER_MONEY", "BAG_UPDATE_DELAYED", "PLAYER_XP_UPDATE",
	"PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "SKILL_LINES_CHANGED" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event)
	if event == "PLAYER_REGEN_DISABLED" or event == "PLAYER_REGEN_ENABLED" then
		inCombat = event == "PLAYER_REGEN_DISABLED"
		ns.NextFadeUpdate()
		-- (drawn lighter in the fight: in full now, as after any change)
		if not inCombat and quietDrawn and ns.db and not quietNowIs() then quietDrawn = false; later() end
		return
	end
	if event == "SKILL_LINES_CHANGED" then   -- (a redraw only for the tab that shows it)
		ns.BoxProfsAgain()
		if not (ns.db and ns.db.settings.boxTab == "prof") then return end
	end
	if event == "BAG_UPDATE_DELAYED" then bagGen = bagGen + 1 end
	if not ns.db then return end
	if event == "PLAYER_LOGIN" then
		-- (a login or /reload in a fight: no REGEN event till it ends; 2026-12-07, the review)
		inCombat = ns.Known(InCombatLockdown and InCombatLockdown()) == true
		if ns.GuideWarm then pcall(ns.GuideWarm) end   -- (the guide's first pass a frame at a time: Guide.lua)
		pcall(ns.RefreshTracker)
		ns.NextFadeUpdate()
	else later() end
end)

-- the crowd meter samples every 10 s: the "Right now" lines follow it
local prevCrowd = ns.OnCrowdSample
ns.OnCrowdSample = function()
	if prevCrowd then prevCrowd() end
	if ns.db then later() end
end
