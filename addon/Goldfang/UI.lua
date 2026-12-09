-- Goldfang UI kit: the shared look of the main window, the AH panel and the merchant panel. Flat dark panels, thin
-- borders, gold accents; rows with an item icon, a title and a short line under it, a value on the right in coin icons,
-- an optional status pill and a hover tooltip with the full "why". Display only: no game actions happen here.
local _, ns = ...

local UI = {}
ns.UI = UI

UI.TITLE_H = 24
UI.LOGO = "Interface\\AddOns\\Goldfang\\Assets\\icon.png"
-- the "g" alone on a transparent background (Assets/mark.png, 128x256, made by tools/make_mark.py from the icon's art)
UI.MARK = "Interface\\AddOns\\Goldfang\\Assets\\mark.png"
UI.MARK_W, UI.MARK_H = 23, 46   -- the big one, over a window's top-left corner (the texture is twice as tall as wide)
UI.GOLD = { 0.83, 0.69, 0.22 }
local BG, BORDER, BAR_BG = { 0.06, 0.06, 0.07, 0.92 }, { 0.24, 0.24, 0.26, 1 }, { 0.11, 0.11, 0.12, 1 }
local QUESTION = "Interface\\Icons\\INV_Misc_QuestionMark"

-- pill colours: background, text
UI.PILL = {
	good = { { 0.13, 0.20, 0.12, 1 }, { 0.60, 0.82, 0.54 } },
	warn = { { 0.23, 0.18, 0.07, 1 }, { 0.89, 0.76, 0.35 } },
	bad = { { 0.23, 0.12, 0.12, 1 }, { 0.94, 0.58, 0.58 } },
	info = { { 0.14, 0.14, 0.24, 1 }, { 0.70, 0.68, 0.93 } },
	mute = { { 0.15, 0.15, 0.16, 1 }, { 0.62, 0.62, 0.60 } },
}

local secret = ns.Secret
-- a number from a size getter, or d (the getters return nothing for frames that were never sized)
local function num(v, d) return type(v) == "number" and v or d end
UI.num = num

-- "14g 54s 82c" with the game's coin icons; short drops the copper on gold amounts and the zero parts
local GOLD_I, SILVER_I, COPPER_I = "|TInterface\\MoneyFrame\\UI-GoldIcon:0:0:1:0|t", "|TInterface\\MoneyFrame\\UI-SilverIcon:0:0:1:0|t",
	"|TInterface\\MoneyFrame\\UI-CopperIcon:0:0:1:0|t"
function UI.Coin(copper, short)
	if not copper then return "" end
	local neg = copper < 0
	copper = math.floor(math.abs(copper) + 0.5)
	local g, s, c = math.floor(copper / 10000), math.floor(copper / 100) % 100, copper % 100
	local parts = {}
	if g > 0 then parts[#parts + 1] = g .. GOLD_I end
	if s > 0 or (g > 0 and not short) then parts[#parts + 1] = s .. SILVER_I end
	if (c > 0 or (g == 0 and s == 0)) and not (short and g > 0) then parts[#parts + 1] = c .. COPPER_I end
	return (neg and "-" or "") .. table.concat(parts, " ")
end

function UI.ItemIcon(itemID)
	if not itemID then return QUESTION end
	local icon = C_Item and C_Item.GetItemIconByID and C_Item.GetItemIconByID(itemID)
	if not icon then icon = ns.ItemIcon(itemID) end
	return (icon and not secret(icon)) and icon or QUESTION
end

function UI.Flat(f, bg, border)
	f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
	local b, e = bg or BG, border or BORDER
	f:SetBackdropColor(b[1], b[2], b[3], b[4])
	f:SetBackdropBorderColor(e[1], e[2], e[3], e[4])
end

-- a text button for title bars and tabs; :SetActive(true) underlines it in gold
function UI.TextButton(parent, label, onClick, font)
	local b = CreateFrame("Button", nil, parent)
	b:SetHeight(UI.TITLE_H - 4)
	local fs = b:CreateFontString(nil, "OVERLAY", font or "GameFontNormalSmall")
	fs:SetPoint("CENTER")
	b.label = fs
	local line = b:CreateTexture(nil, "OVERLAY")
	line:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], 1)
	line:SetHeight(2)
	line:SetPoint("BOTTOMLEFT", 4, 0)
	line:SetPoint("BOTTOMRIGHT", -4, 0)
	line:Hide()
	b.line = line
	function b:SetLabel(t)
		fs:SetText(t)
		self:SetWidth(num(fs:GetStringWidth(), 30) + 14)
	end
	function b:SetActive(on)
		self.active = on
		line:SetShown(on)
		if on then fs:SetTextColor(1, 1, 1) else fs:SetTextColor(0.62, 0.62, 0.60) end
	end
	b:SetLabel(label)
	b:SetScript("OnClick", onClick)
	b:SetScript("OnEnter", function() fs:SetTextColor(1, 1, 1) end)
	b:SetScript("OnLeave", function()
		if b.active ~= nil and not b.active then fs:SetTextColor(0.62, 0.62, 0.60) elseif b.active == nil then fs:SetTextColor(1, 0.82, 0) end
	end)
	return b
end

-- a dark title bar across the top of `f`, draggable; returns it with .title. corner: the Goldfang "g" big, over the
-- window's top-left corner (every Goldfang window: main, Details, the Next box, the AH, Vendor and Mail panels); else a
-- small one in the bar.
-- 2026-11-27, the owner: "I don't like the square logo at the top ... pull the 'g' with a transparent background and
-- have it overlap the corner in a larger size".
function UI.TitleBar(f, title, onMoved, corner)
	local bar = CreateFrame("Frame", nil, f)
	bar:SetPoint("TOPLEFT", 1, -1)
	bar:SetPoint("TOPRIGHT", -1, -1)
	bar:SetHeight(UI.TITLE_H)
	bar:EnableMouse(true)
	bar:RegisterForDrag("LeftButton")
	bar:SetScript("OnDragStart", function() f:StartMoving() end)
	bar:SetScript("OnDragStop", function() f:StopMovingOrSizing(); if onMoved then onMoved() end end)
	local shade = bar:CreateTexture(nil, "BACKGROUND")
	shade:SetAllPoints()
	shade:SetColorTexture(BAR_BG[1], BAR_BG[2], BAR_BG[3], BAR_BG[4])
	local rule = bar:CreateTexture(nil, "BORDER")
	rule:SetColorTexture(BORDER[1], BORDER[2], BORDER[3], 1)
	rule:SetHeight(1)
	rule:SetPoint("BOTTOMLEFT")
	rule:SetPoint("BOTTOMRIGHT")
	local t = bar:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	if corner then
		-- on a frame of its own, above the window's border and bar; it takes no mouse, so the bar under it still drags
		-- and nothing under it is blocked. It sticks out past the top-left corner: the clamp to the screen counts it in.
		local holder = CreateFrame("Frame", nil, f)
		holder:SetSize(UI.MARK_W, UI.MARK_H)
		holder:SetPoint("TOPLEFT", f, "TOPLEFT", -7, 13)
		holder:SetFrameLevel(num(f:GetFrameLevel(), 1) + 20)
		local mark = holder:CreateTexture(nil, "OVERLAY")
		mark:SetTexture(UI.MARK)
		mark:SetAllPoints()
		bar.mark, bar.markFrame = mark, holder
		f:SetClampRectInsets(-7, 0, 13, 0)
		t:SetPoint("LEFT", bar, "LEFT", UI.MARK_W - 3, 0)
	else
		local icon = bar:CreateTexture(nil, "ARTWORK")
		icon:SetTexture(UI.MARK)
		icon:SetSize((UI.TITLE_H - 4) / 2, UI.TITLE_H - 4)
		icon:SetPoint("LEFT", 6, 0)
		bar.mark = icon
		t:SetPoint("LEFT", icon, "RIGHT", 4, 0)
	end
	t:SetJustifyH("LEFT")
	t:SetText(title)
	t:SetTextColor(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3])
	bar.title = t
	return bar
end

-- a horizontal bar, 0..1
function UI.ProgressBar(parent, height, color)
	local bg = CreateFrame("Frame", nil, parent)
	bg:SetHeight(height or 8)
	local back = bg:CreateTexture(nil, "BACKGROUND")
	back:SetAllPoints()
	back:SetColorTexture(0.16, 0.16, 0.18, 1)
	local fill = bg:CreateTexture(nil, "ARTWORK")
	fill:SetPoint("TOPLEFT")
	fill:SetPoint("BOTTOMLEFT")
	local c = color or UI.GOLD
	fill:SetColorTexture(c[1], c[2], c[3], 1)
	function bg:SetValue(v)
		v = math.max(0, math.min(1, v or 0))
		local w = num(self:GetWidth(), 0)
		fill:SetWidth(math.max(1, w * v))
		fill:SetShown(v > 0)
		self.value = v
	end
	bg:SetScript("OnSizeChanged", function(self) self:SetValue(self.value or 0) end)
	return bg
end

-- a scrolling area: mouse wheel scrolls; returns the scroll frame and its child (rows go in the child). A thin bar on
-- the right shows there's more and where you are (2026-11-27, the owner: "Settings does not have a visible scroll when
-- it has many more pages, so it's not clear that there is more"): its thumb is the share you can see, drag it to
-- scroll; hidden while everything fits. It follows the child's height (the lists set it) and the area's size.
local BAR_W, THUMB_MIN, THUMB_A = 5, 16, 0.5
function UI.ScrollArea(parent, onCtrlWheel)
	local scroll = CreateFrame("ScrollFrame", nil, parent)
	local child = CreateFrame("Frame", nil, scroll)
	child:SetSize(300, 10)
	scroll:SetScrollChild(child)
	local function range() return math.max(0, num(child:GetHeight(), 0) - num(scroll:GetHeight(), 0)) end

	local bar = CreateFrame("Slider", nil, scroll)
	bar:SetOrientation("VERTICAL")
	bar:SetWidth(BAR_W)
	bar:SetPoint("TOPRIGHT", scroll, "TOPRIGHT", -1, -2)
	bar:SetPoint("BOTTOMRIGHT", scroll, "BOTTOMRIGHT", -1, 2)
	bar:SetFrameLevel(num(scroll:GetFrameLevel(), 1) + 20)   -- over the rows
	bar:EnableMouse(true)
	local track = bar:CreateTexture(nil, "BACKGROUND")
	track:SetAllPoints()
	track:SetColorTexture(1, 1, 1, 0.06)
	local thumb = bar:CreateTexture(nil, "OVERLAY")
	thumb:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], THUMB_A)
	thumb:SetSize(BAR_W, 30)
	bar:SetThumbTexture(thumb)
	bar:SetMinMaxValues(0, 1)
	bar:SetValue(0)
	bar:Hide()
	bar.thumb = thumb
	scroll.bar = bar

	local syncing = false
	local function setBar(v)   -- the thumb to v, without scrolling again
		syncing = true
		bar:SetValue(v)
		syncing = false
	end
	function scroll:UpdateBar()
		local view, full, max = num(self:GetHeight(), 0), num(child:GetHeight(), 0), range()
		local cur = num(self:GetVerticalScroll(), 0)
		if cur > max then self:SetVerticalScroll(max); cur = max end   -- (shorter now: not scrolled past the end)
		if view <= 0 or max < 1 then bar:Hide(); return end
		local len = math.max(1, view - 4)
		thumb:SetHeight(math.max(THUMB_MIN, math.floor(len * view / full + 0.5)))
		syncing = true
		bar:SetMinMaxValues(0, max)
		syncing = false
		setBar(cur)
		bar:Show()
	end
	bar:SetScript("OnValueChanged", function(_, v)
		if syncing then return end
		scroll:SetVerticalScroll(math.max(0, math.min(range(), v or 0)))
	end)
	scroll:SetScript("OnVerticalScroll", function(_, offset) setBar(num(offset, 0)) end)
	scroll:SetScript("OnScrollRangeChanged", function(self) self:UpdateBar() end)
	-- the child's height is the content's: the bar follows it (UI.List sets it on every redraw)
	local setHeight = child.SetHeight
	child.SetHeight = function(self, h)
		setHeight(self, h)
		scroll:UpdateBar()
	end

	local function wheel(_, delta)
		if onCtrlWheel and IsControlKeyDown and IsControlKeyDown() then onCtrlWheel(delta); return end
		local max = math.max(range(), num(scroll:GetVerticalScrollRange(), 0))
		scroll:SetVerticalScroll(math.max(0, math.min(max, num(scroll:GetVerticalScroll(), 0) - delta * 40)))
	end
	scroll:EnableMouseWheel(true)
	scroll:SetScript("OnMouseWheel", wheel)
	bar:EnableMouseWheel(true)
	bar:SetScript("OnMouseWheel", wheel)
	bar:SetScript("OnEnter", function() thumb:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], 0.9) end)
	bar:SetScript("OnLeave", function() thumb:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], THUMB_A) end)
	scroll:SetScript("OnSizeChanged", function(self, w)
		if w then child:SetWidth(w) end
		self:UpdateBar()
	end)
	return scroll, child
end

-- ---------------------------------------------------------------- rows

local ROW_H, ROW_H2, HEAD_H = 24, 36, 22

local function rowTooltip(self)
	local d = self.data
	if not d or not (d.tip or d.link or d.item) then return end
	GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
	if d.item and d.showItem and GameTooltip.SetItemByID then
		GameTooltip:SetItemByID(d.item)
	else
		GameTooltip:AddLine(d.tipTitle or d.title or "", 1, 1, 1)
	end
	if d.tip and d.tip ~= "" then GameTooltip:AddLine(d.tip, 0.8, 0.8, 0.8, true) end
	if d.click then GameTooltip:AddLine(d.click, UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], true) end
	GameTooltip:Show()
end

local function newRow(parent)
	local r = CreateFrame("Button", nil, parent)
	r:SetHeight(ROW_H2)
	local sel = r:CreateTexture(nil, "BACKGROUND")
	sel:SetAllPoints()
	sel:SetColorTexture(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3], 0.12)
	sel:Hide()
	r.sel = sel
	local hl = r:CreateTexture(nil, "HIGHLIGHT")
	hl:SetAllPoints()
	hl:SetColorTexture(1, 1, 1, 0.05)
	local rule = r:CreateTexture(nil, "BORDER")
	rule:SetColorTexture(1, 1, 1, 0.05)
	rule:SetHeight(1)
	rule:SetPoint("BOTTOMLEFT", 6, 0)
	rule:SetPoint("BOTTOMRIGHT", -6, 0)
	r.rule = rule

	local num = r:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	num:SetPoint("LEFT", 8, 0)
	num:SetWidth(16)
	num:SetTextColor(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3])
	r.num = num
	local icon = r:CreateTexture(nil, "ARTWORK")
	icon:SetSize(20, 20)
	icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
	r.icon = icon

	local value = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	value:SetJustifyH("RIGHT")
	r.value = value
	local pillBg = r:CreateTexture(nil, "ARTWORK")
	local pill = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	r.pillBg, r.pill = pillBg, pill

	local title = r:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
	title:SetJustifyH("LEFT")
	title:SetWordWrap(false)
	r.titleFs = title
	local sub = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	sub:SetJustifyH("LEFT")
	sub:SetWordWrap(false)
	sub:SetTextColor(0.6, 0.6, 0.58)
	r.subFs = sub

	r:SetScript("OnEnter", rowTooltip)
	r:SetScript("OnLeave", function() GameTooltip:Hide() end)
	r:RegisterForClicks("LeftButtonUp", "RightButtonUp")
	r:SetScript("OnClick", function(self, button)
		local d = self.data
		if not d then return end
		if button == "RightButton" then
			if d.onRightClick then d.onRightClick(d) end
		elseif d.onClick then
			d.onClick(d)
		end
	end)
	return r
end

local function layoutRow(r, d)
	r.data = d
	local x = 8
	r.num:SetShown(d.num ~= nil)
	if d.num then r.num:SetText(d.num .. "."); x = x + 18 end
	r.icon:ClearAllPoints()
	r.icon:SetShown(d.icon ~= nil or d.item ~= nil)
	if d.icon or d.item then
		r.icon:SetTexture(d.icon or UI.ItemIcon(d.item))
		r.icon:SetPoint("LEFT", x, 0)
		r.icon:SetDesaturated(d.dim and true or false)
		x = x + 26
	end
	-- right side: pill, then value to its left
	local right = -8
	r.pill:ClearAllPoints()
	r.pillBg:ClearAllPoints()
	if d.pill then
		local style = UI.PILL[d.pillStyle or "mute"] or UI.PILL.mute
		r.pill:SetText(d.pill)
		r.pill:SetTextColor(style[2][1], style[2][2], style[2][3])
		r.pill:SetPoint("RIGHT", right - 6, 0)
		r.pillBg:SetColorTexture(style[1][1], style[1][2], style[1][3], style[1][4])
		r.pillBg:SetPoint("TOPLEFT", r.pill, "TOPLEFT", -6, 3)
		r.pillBg:SetPoint("BOTTOMRIGHT", r.pill, "BOTTOMRIGHT", 6, -3)
		r.pill:Show(); r.pillBg:Show()
		right = right - num(r.pill:GetStringWidth(), 30) - 20
	else
		r.pill:Hide(); r.pillBg:Hide()
	end
	r.value:ClearAllPoints()
	r.value:SetText(d.value or "")
	r.value:SetPoint("RIGHT", right, 0)
	local valueW = d.value and (num(r.value:GetStringWidth(), 40) + 10) or 0

	r.titleFs:ClearAllPoints()
	r.subFs:ClearAllPoints()
	r.titleFs:SetText(d.title or "")
	local sub = d.sub or ""
	if sub:match("^%l") then sub = sub:sub(1, 1):upper() .. sub:sub(2) end   -- sentence case, whatever the source wrote
	r.subFs:SetText(sub)
	local c = d.titleColor or (d.dim and { 0.6, 0.6, 0.58 }) or { 1, 1, 1 }
	r.titleFs:SetTextColor(c[1], c[2], c[3])
	if d.sub and d.sub ~= "" then
		r:SetHeight(ROW_H2)
		r.titleFs:SetPoint("TOPLEFT", x, -4)
		r.subFs:SetPoint("TOPLEFT", r.titleFs, "BOTTOMLEFT", 0, -2)
		r.subFs:SetPoint("RIGHT", r, "RIGHT", right - valueW, 0)
		r.subFs:Show()
	else
		r:SetHeight(ROW_H)
		r.titleFs:SetPoint("LEFT", x, 0)
		r.subFs:Hide()
	end
	r.titleFs:SetPoint("RIGHT", r, "RIGHT", right - valueW, 0)
	r.sel:SetShown(d.selected and true or false)
	r.rule:SetShown(not d.last)
end

-- a list of rows and headers stacked in `parent` (usually a ScrollArea child). :Set(items) lays them out; items are
-- { title, sub, value, item | icon, num, pill, pillStyle, tip, click, onClick, selected, dim } for rows,
-- { header = "text", note = "grey text" } for section headers, and { text = "a wrapped line" } for plain text.
-- ---------------------------------------------------------------- charts
-- A row that is a chart (the Stats tab, 2026-11-15): { chart = { kind = "line" | "bars", values = {...}, color = {r, g, b},
-- signed = true (bars under zero in red), height, top, bottom (y labels), left, right (x labels) }, title, tip }.
-- Lines are the client's Line objects; everything is pooled like the rows.
local CHART_H, PAD_X, PAD_B, PAD_T = 70, 10, 14, 14
local RED_BAR = { 0.85, 0.32, 0.30 }

local function chartTooltip(self)
	local d = self.data
	if not d or not (d.tip or d.title) then return end
	GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
	GameTooltip:AddLine(d.title or "", 1, 1, 1)
	if d.tip then GameTooltip:AddLine(d.tip, 0.8, 0.8, 0.8, true) end
	GameTooltip:Show()
end

local function newChart(parent)
	local c = CreateFrame("Frame", nil, parent)
	local bg = c:CreateTexture(nil, "BACKGROUND")
	bg:SetPoint("TOPLEFT", 6, -2)
	bg:SetPoint("BOTTOMRIGHT", -6, 2)
	bg:SetColorTexture(1, 1, 1, 0.03)
	c.zero = c:CreateTexture(nil, "BORDER")
	c.zero:SetColorTexture(1, 1, 1, 0.14)
	c.bars, c.lines, c.labels = {}, {}, {}
	for _, k in ipairs({ "top", "bottom", "left", "right" }) do
		local f = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		f:SetTextColor(0.55, 0.55, 0.53)
		c.labels[k] = f
	end
	c.labels.top:SetPoint("TOPLEFT", PAD_X, -3)
	c.labels.bottom:SetPoint("BOTTOMLEFT", PAD_X, PAD_B + 2)
	c.labels.left:SetPoint("BOTTOMLEFT", PAD_X, 1)
	c.labels.right:SetPoint("BOTTOMRIGHT", -PAD_X, 1)
	c:EnableMouse(true)
	c:SetScript("OnEnter", chartTooltip)
	c:SetScript("OnLeave", function() GameTooltip:Hide() end)
	return c
end

local function layoutChart(c, d, width)
	c.data = d
	local ch = d.chart
	local vals = ch.values or {}
	local n, H = #vals, ch.height or CHART_H
	local W = width - 2 * PAD_X
	c:SetSize(width, H + PAD_B + PAD_T)
	local lo, hi = 0, 0
	for _, v in ipairs(vals) do lo, hi = math.min(lo, v), math.max(hi, v) end
	if hi == lo then hi = lo + 1 end
	local function y(v) return PAD_B + (v - lo) / (hi - lo) * H end
	local col = ch.color or UI.GOLD
	c.zero:ClearAllPoints()
	c.zero:SetPoint("BOTTOMLEFT", PAD_X, y(0))
	c.zero:SetSize(W, 1)
	local nb, nl = 0, 0
	if ch.kind == "line" and n >= 2 then
		local px, py
		for i, v in ipairs(vals) do
			local x, yy = PAD_X + (i - 1) / (n - 1) * W, y(v)
			if px then
				nl = nl + 1
				local ln = c.lines[nl]
				if not ln then ln = c:CreateLine(nil, "ARTWORK"); c.lines[nl] = ln end
				ln:SetThickness(2)
				ln:SetColorTexture(col[1], col[2], col[3], 1)
				ln:SetStartPoint("BOTTOMLEFT", c, px, py)
				ln:SetEndPoint("BOTTOMLEFT", c, x, yy)
				ln:Show()
			end
			px, py = x, yy
		end
	else
		local bw = n > 0 and W / n or W
		for i, v in ipairs(vals) do
			nb = nb + 1
			local t = c.bars[nb]
			if not t then t = c:CreateTexture(nil, "ARTWORK"); c.bars[nb] = t end
			local a, b = y(0), y(v)
			local bc = (ch.signed and v < 0) and RED_BAR or col
			t:SetColorTexture(bc[1], bc[2], bc[3], 0.85)
			t:ClearAllPoints()
			t:SetPoint("BOTTOMLEFT", PAD_X + (i - 1) * bw + 1, math.min(a, b))
			t:SetSize(math.max(1, bw - 2), math.max(1, math.abs(b - a)))
			t:Show()
		end
	end
	for i = nb + 1, #c.bars do c.bars[i]:Hide() end
	for i = nl + 1, #c.lines do c.lines[i]:Hide() end
	for k, f in pairs(c.labels) do f:SetText(ch[k] or "") end
end

function UI.List(parent)
	local L = { rows = {}, heads = {}, texts = {}, charts = {}, parent = parent }
	function L:Set(items)
		local nr, nh, nt, nc, y = 0, 0, 0, 0, 0
		for i, d in ipairs(items or {}) do
			local f
			if d.header then
				nh = nh + 1
				f = self.heads[nh]
				if not f then
					f = parent:CreateFontString(nil, "OVERLAY", "GameFontNormal")
					f:SetJustifyH("LEFT")
					self.heads[nh] = f
				end
				f:SetText(d.header .. (d.note and ("  |cff8d8b85" .. d.note .. "|r") or ""))
				f:SetTextColor(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3])
				f:ClearAllPoints()
				y = y + (i > 1 and 10 or 2)
				f:SetPoint("TOPLEFT", 8, -y)
				f:SetPoint("RIGHT", parent, "RIGHT", -8, 0)
				f:Show()
				-- a note that wraps takes its lines (2026-11-25 in game: "Questing by gold ... scaled x0.78 to match your
				-- 7.8 h of questing" ran over the first row)
				y = y + math.max(HEAD_H - 4, num(f:GetStringHeight(), 0) + 4)
			elseif d.text then
				nt = nt + 1
				f = self.texts[nt]
				if not f then
					f = parent:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
					f:SetJustifyH("LEFT")
					f:SetSpacing(2)
					self.texts[nt] = f
				end
				f:ClearAllPoints()
				f:SetPoint("TOPLEFT", 10, -(y + 3))
				f:SetPoint("RIGHT", parent, "RIGHT", -10, 0)
				f:SetText(d.text)
				local c = d.color or { 0.62, 0.62, 0.60 }
				f:SetTextColor(c[1], c[2], c[3])
				f:Show()
				y = y + num(f:GetStringHeight(), 12) + 8
			elseif d.chart then
				nc = nc + 1
				f = self.charts[nc] or newChart(parent)
				self.charts[nc] = f
				layoutChart(f, d, num(parent:GetWidth(), 440))
				f:ClearAllPoints()
				f:SetPoint("TOPLEFT", 0, -(y + 2))
				f:Show()
				y = y + num(f:GetHeight(), CHART_H) + 6
			else
				nr = nr + 1
				f = self.rows[nr] or newRow(parent)
				self.rows[nr] = f
				local nxt = items[i + 1]
				d.last = (nxt == nil) or (nxt.header ~= nil) or (nxt.text ~= nil)
				layoutRow(f, d)
				f:ClearAllPoints()
				f:SetPoint("TOPLEFT", 0, -y)
				f:SetPoint("RIGHT", parent, "RIGHT", 0, 0)
				f:Show()
				y = y + (num(f:GetHeight(), ROW_H))
			end
		end
		for i = nr + 1, #self.rows do self.rows[i]:Hide() end
		for i = nh + 1, #self.heads do self.heads[i]:Hide() end
		for i = nt + 1, #self.texts do self.texts[i]:Hide() end
		for i = nc + 1, #self.charts do self.charts[i]:Hide() end
		self.height = y + 6
		parent:SetHeight(math.max(10, self.height))
		return self.height
	end
	return L
end

-- strip colour codes and textures: for tooltips and fallbacks built from formatted text
function UI.Plain(s)
	return ((s or ""):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", ""))
end

-- an amount of money short and plain: "12g 34s", "56s 78c", "-" for none (2026-12-08: six files had their own copy,
-- some reading none as 0, and ~50 calls spelled it out)
function UI.PlainShort(c) return UI.Plain(ns.MoneyShort(c)) end

-- the one big action button of a panel: flat, gold when it will do something, grey when there's nothing to do
function UI.ActionButton(parent, onClick)
	local b = CreateFrame("Button", nil, parent, "BackdropTemplate")
	b:SetHeight(28)
	local fs = b:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	fs:SetPoint("LEFT", 10, 0)
	fs:SetPoint("RIGHT", -10, 0)
	fs:SetWordWrap(false)
	b.text = fs
	local hl = b:CreateTexture(nil, "HIGHLIGHT")
	hl:SetAllPoints()
	hl:SetColorTexture(1, 1, 1, 0.07)
	function b:SetText(t) fs:SetText(t) end
	function b:SetUsable(on)
		self:SetEnabled(on)
		if on then
			UI.Flat(self, { 0.22, 0.17, 0.06, 1 }, { 0.62, 0.50, 0.18, 1 })
			fs:SetTextColor(1, 0.85, 0.35)
		else
			UI.Flat(self, { 0.12, 0.12, 0.13, 1 }, { 0.26, 0.26, 0.28, 1 })
			fs:SetTextColor(0.55, 0.55, 0.53)
		end
	end
	b:SetScript("OnClick", onClick)
	b:SetUsable(false)
	return b
end

-- a status label and pill style for a task step (AH and merchant panels)
local PILL_FOR = {
	ready = { "ready", "good" }, done = { "done", "good" }, ok = { "ok", "good" }, confirm = { "priced", "info" },
	hold = { "hold", "bad" }, cancel = { "undercut", "bad" }, pricey = { "skipped", "bad" }, skipped = { "skipped", "mute" },
	none = { "none", "mute" }, quote = { "deal", "good" },
}
function UI.StepPill(kind, step, current)
	local CURRENT = { scan = "next", quote = "next", ready = "ready", confirm = "priced", cancel = "undercut" }
	if current and CURRENT[step] then return CURRENT[step], "warn" end
	local p = PILL_FOR[step]
	if not p then return nil end
	if step == "done" then
		return kind == "post" and "posted" or kind == "cancel" and "canceled" or "bought", "good"
	end
	if step == "none" and kind == "snipe" then return "no deal", "mute" end
	if step == "quote" and kind ~= "snipe" then return nil end
	return p[1], p[2]
end
