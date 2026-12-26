-- Report a bug, a route oddity or an idea (2026-11-28, the owner: "maybe we could add a feedback/report bug feature?",
-- and chose: one box for all three; each report asks whether the companion sends it, whatever the share settings; the
-- Goldfang server keeps it and posts it to the author's Discord channel; without the companion, text to copy into the
-- Discord). The addon sends nothing itself: a report is kept in GoldfangDB.reports, written to disk when you log out or
-- /reload, and the companion's next run sends the ones ticked (wowgold.share.send_reports). What it adds for us is
-- shown before you save: the version, where you are, your guide steps, /gf check's problems, recent errors. No names.
-- /gf bug, /gf report, /gf idea; Details' title bar "Report".
local _, core = ...
core.LaterFile("Report", "ReportContext ReportText ReportSave ReportCopy CopyWindow ReportOpen", [==[
local addonName, ns = ...

local MAX_KEEP = 30   -- reports kept in the save file (the oldest go)
local DISCORD = "discord.gg/FWYU4E5hZf"
local KINDS = {
	{ key = "bug", label = "Bug", what = "What happened?", expected = "What did you expect?" },
	{ key = "route", label = "Route oddity", what = "What did the guide do?", expected = "What would you have done instead?" },
	{ key = "idea", label = "Idea", what = "Your idea", expected = nil },
	-- (2026-12-01, the owner: Verog only comes when you kill Kolkar, and nothing said so. A tip becomes the quest's note
	-- in the next release: wowgold.questnotes EXTRA)
	{ key = "note", label = "Quest tip", what = "What does this quest need that the guide didn't say?", expected = nil },
}
local KIND = {}
for _, k in ipairs(KINDS) do KIND[k.key] = k end

local function safe(v)
	if v == nil then return "?" end
	if issecretvalue and issecretvalue(v) then return "?" end
	return tostring(v)
end

-- s in at most n bytes, never part of a letter (a Russian report was cut mid-character)
local function cut(s, n)
	if #s <= n then return s end
	while n > 0 and s:byte(n + 1) >= 128 and s:byte(n + 1) < 192 do n = n - 1 end
	return s:sub(1, n)
end

local function version()
	local meta = C_AddOns and C_AddOns.GetAddOnMetadata
	return meta and meta(addonName, "Version") or "?"
end

-- what's added for us: lines of plain text, nothing that names you
function ns.ReportContext(kind)
	local out = {}
	local function add(s) out[#out + 1] = s end
	add("Goldfang " .. version() .. (ns.Ruleset and (" · ruleset " .. safe(ns.Ruleset())) or ""))
	-- (not "UnitClass and UnitClass(...)": an "and" keeps only the first of what it returns, so these were always empty)
	local cls, race
	if UnitClass then cls = select(2, UnitClass("player")) end
	if UnitRace then race = select(2, UnitRace("player")) end
	add(string.format("Level %s %s %s %s", safe(UnitLevel and UnitLevel("player")), safe(race), safe(cls),
		safe(UnitFactionGroup and UnitFactionGroup("player"))))
	local where = safe(GetRealZoneText and GetRealZoneText())
	local sub = GetSubZoneText and GetSubZoneText()
	if sub and sub ~= "" then where = where .. " / " .. safe(sub) end
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if pos then
		local ok, x, y = pcall(pos.GetXY, pos)
		if ok and type(x) == "number" and type(y) == "number" then
			where = where .. string.format(" (%.1f, %.1f, map %s)", x * 100, y * 100, safe(mapID))
		end
	end
	add("Where: " .. where)
	if ns.GuideOn and ns.GuideOn() then
		add("Guide: " .. safe(ns.GuidePathName and ns.GuidePathName()) .. " route, mount money "
			.. ((ns.MountMoney and ns.MountMoney()) and "on" or "off"))
		local ok, steps = pcall(ns.GuideSteps, kind == "route" and 6 or 3)
		if kind == "note" and ok and type(steps) == "table" and steps[1] and steps[1].st and steps[1].st.q then
			add("Quest: " .. tostring(steps[1].st.q))   -- (which quest the tip is for)
		end
		if ok and type(steps) == "table" then
			for i, st in ipairs(steps) do
				local line = (i == 1 and "Step now: " or ("Then: ")) .. safe(st.title)
				if st.sub and st.sub ~= "" then line = line .. " · " .. safe(st.sub) end
				if i == 1 and st.why and st.why ~= "" then line = line .. " (why: " .. safe(st.why) .. ")" end
				add(cut(line, 290))
			end
		end
	else
		add("Guide: off")
	end
	if ns.HearthHome then
		local home, ready = ns.HearthHome()
		if home then
			local left = ns.HearthLeft and ns.HearthLeft() or 0
			add("Hearth: " .. safe(home.name) .. ", " .. (ready and "ready" or string.format("%d min left", math.ceil(left / 60))))
		end
	end
	if ns.SelfCheck then
		local ok, list = pcall(ns.SelfCheck)
		for _, c in ipairs(ok and list or {}) do
			if not tostring(c.st):find("+", 1, true) then
				add(cut("Check: " .. tostring(c.st):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "") .. " " .. safe(c.what) .. ": "
					.. safe(c.detail), 290))
			end
		end
	end
	local errs = ns.RecentErrors and ns.RecentErrors() or {}
	for i = #errs, math.max(1, #errs - 2), -1 do
		local e = errs[i]
		add(cut(string.format("Error (x%d): %s", e.n or 1, (tostring(e.m or ""):gsub("\n", " "))), 290))
	end
	-- no one else's name either: your party's, which the guide's steps can carry ("Ayla hasn't got it: share it";
	-- 2026-11-29, the security pass). The companion takes your own characters' names out
	local others = {}
	for who in pairs(ns.party or {}) do others[#others + 1] = who end
	for i = 1, 4 do
		local n = UnitName and UnitName("party" .. i)
		if type(n) == "string" and not (issecretvalue and issecretvalue(n)) then others[#others + 1] = n end
	end
	for k, line in ipairs(out) do
		for _, n in ipairs(others) do
			local first = n:match("^([^%s%-]+)")
			-- (whole words only, any alphabet: "Al" is not in "Alliance")
			if first and #first >= 2 then
				line = line:gsub("%f[%w\128-\255]" .. first:gsub("%W", "%%%0") .. "%f[^%w\128-\255]", "<party member>")
			end
		end
		out[k] = line
	end
	return out
end

-- the whole report as text (to copy into the Discord, or what the companion sends)
function ns.ReportText(r)
	local k = KIND[r.kind] or KINDS[1]
	local lines = { "**" .. k.label .. "** (Goldfang " .. (r.v or version()) .. ")", r.what or "" }
	if r.expected and r.expected ~= "" then lines[#lines + 1] = (k.expected or "Expected") .. " " .. r.expected end
	lines[#lines + 1] = "```"
	for _, l in ipairs(r.ctx or {}) do lines[#lines + 1] = l end
	lines[#lines + 1] = "```"
	return table.concat(lines, "\n")
end

-- keep one: returns it
function ns.ReportSave(kind, what, expected, send)
	if not ns.db then return nil end
	ns.db.reports = type(ns.db.reports) == "table" and ns.db.reports or {}
	local r = {
		id = string.format("%x%05x", time and time() or 0, math.random(0, 0xFFFFF)),
		t = time and time() or 0, kind = KIND[kind] and kind or "bug", v = version(),
		what = cut(tostring(what or ""), 4000), expected = cut(tostring(expected or ""), 2000),
		ctx = ns.ReportContext(kind), send = send and true or false,
	}
	table.insert(ns.db.reports, r)
	while #ns.db.reports > MAX_KEEP do table.remove(ns.db.reports, 1) end
	return r
end

-- ------------------------------------------------------------------ the window
local frame, copyFrame

local function textBox(parent, height, maxLetters)
	local UI = ns.UI
	local holder = CreateFrame("Frame", nil, parent, "BackdropTemplate")
	holder:SetHeight(height)
	UI.Flat(holder, { 0.03, 0.03, 0.04, 1 })
	local sf = CreateFrame("ScrollFrame", nil, holder)
	sf:SetPoint("TOPLEFT", 6, -5)
	sf:SetPoint("BOTTOMRIGHT", -6, 5)
	local edit = CreateFrame("EditBox", nil, sf)
	edit:SetMultiLine(true)
	edit:SetAutoFocus(false)
	edit:SetFontObject(ChatFontNormal)
	edit:SetMaxLetters(maxLetters or 2000)
	edit:SetWidth(400)
	edit:SetHeight(height)
	sf:SetScrollChild(edit)
	edit:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
	edit:SetScript("OnCursorChanged", function(_, _, y, _, h)
		local top, view = sf:GetVerticalScroll(), sf:GetHeight()
		y = -y
		if y < top then sf:SetVerticalScroll(y) elseif y + h > top + view then sf:SetVerticalScroll(y + h - view) end
	end)
	sf:EnableMouseWheel(true)
	sf:SetScript("OnMouseWheel", function(_, d)
		local max = math.max(0, (edit:GetHeight() or 0) - (sf:GetHeight() or 0))
		sf:SetVerticalScroll(math.min(max, math.max(0, sf:GetVerticalScroll() - d * 20)))
	end)
	holder:EnableMouse(true)
	holder:SetScript("OnMouseDown", function() edit:SetFocus() end)
	holder.edit, holder.sf = edit, sf
	return holder
end

function ns.ReportCopy(r)
	local UI = ns.UI
	if not copyFrame then
		copyFrame = CreateFrame("Frame", "GoldfangReportCopyFrame", UIParent, "BackdropTemplate")
		if UISpecialFrames then table.insert(UISpecialFrames, "GoldfangReportCopyFrame") end
		copyFrame:SetSize(460, 300)
		copyFrame:SetPoint("CENTER", 0, 120)
		copyFrame:SetFrameStrata("DIALOG")
		copyFrame:SetMovable(true)
		copyFrame:SetClampedToScreen(true)
		copyFrame:EnableMouse(true)
		UI.Flat(copyFrame)
		UI.TitleBar(copyFrame, "Copy your report", nil, true)
		local close = UI.TextButton(copyFrame, "x", function() copyFrame:Hide() end)
		close:SetPoint("TOPRIGHT", -2, -3)
		local note = copyFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		note:SetPoint("TOPLEFT", 12, -32)
		note:SetPoint("TOPRIGHT", -12, -32)
		note:SetJustifyH("LEFT")
		note:SetText("Press Ctrl+C to copy it, then paste it in #bug-reports on the Goldfang Discord (" .. DISCORD .. ").")
		local box = textBox(copyFrame, 220, 6000)
		box:SetPoint("TOPLEFT", 10, -56)
		box:SetPoint("TOPRIGHT", -10, -56)
		copyFrame.box = box
	end
	local edit = copyFrame.box.edit
	edit:SetText(ns.ReportText(r))
	copyFrame:Show()
	edit:SetFocus()
	edit:HighlightText()
end

-- any text to copy (2026-11-30: the brag card, /gf brag): its own window, Report's box
local anyCopy
-- (extra: { label, onClick }, a button under the box that also closes the window; 2026-12-12, the companion link's
-- "Don't show this again")
function ns.CopyWindow(title, note, text, extra)
	local UI = ns.UI
	if not anyCopy then
		anyCopy = CreateFrame("Frame", "GoldfangCopyWindow", UIParent, "BackdropTemplate")
		if UISpecialFrames then table.insert(UISpecialFrames, "GoldfangCopyWindow") end
		anyCopy:SetSize(460, 200)
		anyCopy:SetPoint("CENTER", 0, 120)
		anyCopy:SetFrameStrata("DIALOG")
		anyCopy:SetMovable(true)
		anyCopy:SetClampedToScreen(true)
		anyCopy:EnableMouse(true)
		UI.Flat(anyCopy)
		anyCopy.titleBar = UI.TitleBar(anyCopy, title or "Copy", nil, true)
		local close = UI.TextButton(anyCopy, "x", function() anyCopy:Hide() end)
		close:SetPoint("TOPRIGHT", -2, -3)
		anyCopy.note = anyCopy:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		anyCopy.note:SetPoint("TOPLEFT", 12, -32)
		anyCopy.note:SetPoint("TOPRIGHT", -12, -32)
		anyCopy.note:SetJustifyH("LEFT")
		anyCopy.note:SetWordWrap(true)
		local box = textBox(anyCopy, 120, 2000)
		box:SetPoint("TOPLEFT", anyCopy.note, "BOTTOMLEFT", -2, -10)   -- (below the note, however long: 2026-12-12)
		box:SetPoint("TOPRIGHT", anyCopy.note, "BOTTOMRIGHT", 2, -10)
		anyCopy.box = box
		anyCopy.extra = UI.TextButton(anyCopy, "", function()
			local x = anyCopy.extraFn
			anyCopy:Hide()
			if x then x() end
		end, "GameFontNormalSmall")
		anyCopy.extra:SetPoint("TOPRIGHT", box, "BOTTOMRIGHT", 0, -6)
	end
	anyCopy.extraFn = extra and extra.onClick or nil
	if anyCopy.extra.SetLabel then anyCopy.extra:SetLabel(extra and extra.label or "") end
	anyCopy.extra:SetShown(extra ~= nil)
	if anyCopy.titleBar and anyCopy.titleBar.title then anyCopy.titleBar.title:SetText(title or "Copy") end
	anyCopy.note:SetText(note or "Press Ctrl+C to copy it.")
	anyCopy:SetHeight(32 + math.ceil(anyCopy.note:GetStringHeight() or 14) + 10 + 120 + 14 + (extra and 22 or 0))
	local edit = anyCopy.box.edit
	edit:SetText(text or "")
	anyCopy:Show()
	edit:SetFocus()
	edit:HighlightText()
end

local function companion() return ns.data ~= nil end

local function setKind(key)
	frame.kind = key
	local k = KIND[key]
	for kk, b in pairs(frame.kindButtons) do b:SetActive(kk == key) end
	frame.whatLabel:SetText(k.what)
	frame.expLabel:SetShown(k.expected ~= nil)
	frame.exp:SetShown(k.expected ~= nil)
	if k.expected then frame.expLabel:SetText(k.expected) end
end

local function build()
	local UI = ns.UI
	frame = CreateFrame("Frame", "GoldfangReportFrame", UIParent, "BackdropTemplate")
	if UISpecialFrames then table.insert(UISpecialFrames, "GoldfangReportFrame") end   -- (Escape closes it, 2026-12-14)
	frame:SetSize(460, 430)
	frame:SetPoint("CENTER", 0, 60)
	frame:SetFrameStrata("DIALOG")
	frame:SetMovable(true)
	frame:SetClampedToScreen(true)
	frame:EnableMouse(true)
	UI.Flat(frame)
	UI.TitleBar(frame, "Report to Goldfang", nil, true)
	local close = UI.TextButton(frame, "x", function() frame:Hide() end)
	close:SetPoint("TOPRIGHT", -2, -3)
	frame.kindButtons = {}
	local prev
	for _, k in ipairs(KINDS) do
		local b = UI.TextButton(frame, k.label, function() setKind(k.key) end, "GameFontNormal")
		if prev then b:SetPoint("LEFT", prev, "RIGHT", 6, 0) else b:SetPoint("TOPLEFT", 10, -32) end
		frame.kindButtons[k.key], prev = b, b
	end
	local function label(y)
		local fs = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		fs:SetPoint("TOPLEFT", 12, y)
		fs:SetTextColor(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3])
		return fs
	end
	frame.whatLabel = label(-62)
	frame.what = textBox(frame, 100, 2000)
	frame.what:SetPoint("TOPLEFT", 10, -78)
	frame.what:SetPoint("TOPRIGHT", -10, -78)
	frame.expLabel = label(-186)
	frame.exp = textBox(frame, 60, 1000)
	frame.exp:SetPoint("TOPLEFT", 10, -202)
	frame.exp:SetPoint("TOPRIGHT", -10, -202)
	local added = frame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	added:SetPoint("TOPLEFT", 12, -272)
	added:SetPoint("TOPRIGHT", -12, -272)
	added:SetJustifyH("LEFT")
	added:SetText("Added for us: the version, where you are, your level, class and race, your guide steps, the problems "
		.. "Goldfang's own check finds and its recent errors. No names. See all of it with Copy text.")
	frame.added = added
	local send = CreateFrame("CheckButton", nil, frame, "UICheckButtonTemplate")
	send:SetPoint("TOPLEFT", 8, -310)
	send:SetSize(24, 24)
	local sendText = frame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	sendText:SetPoint("LEFT", send, "RIGHT", 2, 0)
	sendText:SetPoint("RIGHT", frame, "RIGHT", -12, 0)
	sendText:SetJustifyH("LEFT")
	frame.send, frame.sendText = send, sendText
	local note = frame:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
	note:SetPoint("TOPLEFT", 12, -344)
	note:SetPoint("TOPRIGHT", -12, -344)
	note:SetJustifyH("LEFT")
	frame.note = note
	local function save(copy)
		local what = frame.what.edit:GetText() or ""
		if not what:find("%S") then
			ns.Print("write what happened first.")
			frame.what.edit:SetFocus()
			return
		end
		local k = KIND[frame.kind]
		-- (Copy text only copies: it keeps the report here, never sent. Only Send sends, ticked: the 2026-12-08 review,
		-- a copy had queued it to send with the tick on by default)
		local willSend = not copy and companion() and send:GetChecked() and true or false
		local r = ns.ReportSave(frame.kind, what, k.expected and frame.exp.edit:GetText() or "", willSend)
		if not r then return end
		frame:Hide()
		if willSend then
			ns.Print("report saved. The Goldfang companion sends it on its first run after you log out or /reload "
				.. "(that's when the game writes it to disk). Thank you!")
		else
			ns.Print("report saved. Paste it in #bug-reports on the Goldfang Discord (" .. DISCORD .. "). Thank you!")
		end
		if copy or not willSend then ns.ReportCopy(r) end
	end
	local saveB = UI.TextButton(frame, "Save", function() save(false) end, "GameFontNormal")
	frame.saveB = saveB
	-- (the button says what it does: Send with the companion and the tick on, else Save)
	send:SetScript("OnClick", function() if frame.saveLabel then frame.saveLabel() end end)
	frame.saveLabel = function()
		local s = companion() and send:GetChecked()
		saveB:SetLabel(s and "Send" or "Save")
	end
	saveB:SetPoint("BOTTOMRIGHT", -150, 10)
	local copyB = UI.TextButton(frame, "Copy text", function() save(true) end, "GameFontNormal")
	copyB:SetPoint("LEFT", saveB, "RIGHT", 8, 0)
	frame.copyB = copyB
	ns.reportFrame = frame   -- (tests)
	local cancel = UI.TextButton(frame, "Cancel", function() frame:Hide() end, "GameFontNormal")
	cancel:SetPoint("LEFT", copyB, "RIGHT", 8, 0)
end

function ns.ReportOpen(kind)
	if not ns.UI then return end
	if not frame then build() end
	frame.what.edit:SetText("")
	frame.exp.edit:SetText("")
	setKind(KIND[kind] and kind or "bug")
	if companion() then
		frame.send:Show(); frame.send:SetChecked(true)
		frame.sendText:SetText("Send this with the Goldfang companion (to the Goldfang team, on its next run, after you log out or /reload)")
		frame.note:SetText("Copy text keeps it here without sending: paste it in #bug-reports on the Goldfang Discord.")
	else
		frame.send:Hide(); frame.send:SetChecked(false)
		frame.sendText:SetText("No Goldfang companion on this PC: Save gives you the text to paste in #bug-reports on "
			.. "the Goldfang Discord (" .. DISCORD .. ").")
		frame.note:SetText("")
	end
	if frame.saveLabel then frame.saveLabel() end
	frame:Show()
	frame.what.edit:SetFocus()
end
]==])
