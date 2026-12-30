-- The panel beside the profession window (ProfCoach.lua says what's on it): reading the open window, its own pick, picking
-- a recipe in it, and the panel itself. Compiled when a profession window first opens (ns.LaterFile): ~25 KB less for
-- everyone from the login. 2026-12-26
local _, core = ...
core.LaterFile("ProfPanel", "ProfReadWindow ProfWindowPick ProfCoachSelect ProfCoachRefresh ProfCoachClick", [==[
local _, ns = ...
local GREY, WHITE, GOLD = "|cff8d8b85", "|cffffffff", "|cffd9aa45"
local W, PAD = 340, 8
local LIST_MAX = 380   -- (the checklist's most height before it scrolls)
local PC = ns.ProfPC
local panel
local readable = ns.Readable

-- the window that's open: the newer Professions window, the classic trade skill one, or the craft one (Enchanting)
-- the gap at least, for tabs that aren't the window's own children (the profession tabs are ~40 wide)
local SIDE_GAP = 50
-- how far the window's shown children reach past its right edge (its side tabs), at most 120
local function sideClear(win)
	local right, most = win.GetRight and win:GetRight(), 0
	if not (right and win.GetChildren) then return 0 end
	local scale = win.GetEffectiveScale and win:GetEffectiveScale() or 1
	local function look(f, depth)
		if depth > 2 or not (f and f.IsShown and f:IsShown()) then return end
		local r = f.GetRight and f:GetRight()
		if r then
			local fs = f.GetEffectiveScale and f:GetEffectiveScale() or scale
			most = math.max(most, r * fs / scale - right)
		end
		if f.GetChildren then for _, c in ipairs({ f:GetChildren() }) do look(c, depth + 1) end end
	end
	for _, c in ipairs({ win:GetChildren() }) do look(c, 1) end
	return math.min(math.max(0, most), 120)
end

local function windowFrame()
	for _, n in ipairs({ "ProfessionsFrame", "TradeSkillFrame", "CraftFrame" }) do
		local f = _G[n]
		if f and f.IsShown and f:IsShown() then return f end
	end
	return nil
end

-- the open window's profession: Goldfang's English key, its rank and max, by whichever call the client has
function ns.ProfReadWindow(craft)
	local name, rank, max, line
	local T = C_TradeSkillUI
	if not craft and T and T.GetBaseProfessionInfo then
		local ok, info = pcall(T.GetBaseProfessionInfo)
		if ok and type(info) == "table" then
			name, rank, max, line = info.professionName, info.skillLevel, info.maxSkillLevel, info.professionID
		end
	end
	if not craft and not name and T and T.GetTradeSkillLine then
		local ok, a, b, c, d = pcall(T.GetTradeSkillLine)
		if ok then
			if type(a) == "number" then line, name, rank, max = a, b, c, d else name, rank, max = a, b, c end
		end
	end
	if not craft and not name and GetTradeSkillLine then
		local ok, a, b, c = pcall(GetTradeSkillLine)
		if ok then name, rank, max = a, b, c end
	end
	if craft and GetCraftDisplaySkillLine then
		local ok, a, b, c = pcall(GetCraftDisplaySkillLine)
		if ok then name, rank, max = a, b, c end
	end
	if not readable(name) then return nil end
	local key = ns.ProfessionKey and ns.ProfessionKey(name, readable(line) and line or nil)
	if not key then return nil end
	if not (readable(rank) and type(rank) == "number") then
		local live = ns.LiveProfessions and ns.LiveProfessions()[key]
		rank, max = live and live.rank, live and live.max
	end
	if type(rank) ~= "number" then return nil end
	return { prof = key, rank = rank, max = (readable(max) and type(max) == "number") and max or rank }
end

-- the window's own pick, with no plan: the orange recipe you can make now, else a yellow one (a point each time,
-- most times). { title, sub, index | spell }
local DIFF = { optimal = 1, medium = 2 }
function ns.ProfWindowPick()
	local best
	if GetNumTradeSkills and GetTradeSkillInfo then
		for i = 1, GetNumTradeSkills() or 0 do
			local nm, kind, avail = GetTradeSkillInfo(i)
			local d = DIFF[kind or ""]
			if d and readable(avail) and (avail or 0) > 0 and (not best or d < best.d) then
				best = { d = d, name = nm, avail = avail, index = i }
			end
		end
	end
	local T = C_TradeSkillUI
	if not best and T and T.GetAllRecipeIDs and T.GetRecipeInfo then
		local ok, ids = pcall(T.GetAllRecipeIDs)
		for _, id in ipairs(ok and ids or {}) do
			local info = T.GetRecipeInfo(id)
			local d = info and info.learned and (info.difficulty == 0 and 1 or info.difficulty == 1 and 2) or nil
			if d and (info.numAvailable or 0) > 0 and (not best or d < best.d) then
				best = { d = d, name = info.name, avail = info.numAvailable, spell = id }
			end
		end
	end
	if not best then return nil end
	return { title = string.format("Next: %s", best.name or "?"),
		sub = string.format("%s · mats for %d", best.d == 1 and "orange: a point each time" or "yellow: a point most times", best.avail),
		index = best.index, spell = best.spell, recipeName = best.name }
end

-- pick the recipe in the window: the classic window by its row (the item it makes, else its name); the newer one by its
-- spell (C_TradeSkillUI.OpenRecipe). Returns true when it found it
local function itemOfLink(link) return type(link) == "string" and tonumber(link:match("item:(%d+)")) or nil end
function ns.ProfCoachSelect(adv)
	if not adv then return false end
	local T = C_TradeSkillUI
	local function newer()
		return adv.spell and T and T.OpenRecipe and pcall(T.OpenRecipe, adv.spell) or false
	end
	if not (GetNumTradeSkills and GetTradeSkillInfo) or (ProfessionsFrame and ProfessionsFrame:IsShown()) then
		if newer() then return true end
	end
	if GetNumTradeSkills and GetTradeSkillInfo then
		for i = 1, GetNumTradeSkills() or 0 do
			local nm, kind = GetTradeSkillInfo(i)
			if kind ~= "header" and kind ~= "subheader" then
				local id = GetTradeSkillItemLink and itemOfLink(GetTradeSkillItemLink(i))
				if adv.index == i or (adv.item and id == adv.item) or (adv.recipeName and nm == adv.recipeName) then
					if TradeSkillFrame_SetSelection then pcall(TradeSkillFrame_SetSelection, i) elseif SelectTradeSkill then pcall(SelectTradeSkill, i) end
					if TradeSkillFrame_Update then pcall(TradeSkillFrame_Update) end
					return true
				end
			end
		end
	end
	if GetNumCrafts and GetCraftInfo and SelectCraft then   -- (the craft window: Enchanting on older clients)
		for i = 1, GetNumCrafts() or 0 do
			local nm, _, kind = GetCraftInfo(i)
			if kind ~= "header" and adv.recipeName and nm == adv.recipeName then
				if CraftFrame_SetSelection then pcall(CraftFrame_SetSelection, i) else pcall(SelectCraft, i) end
				if CraftFrame_Update then pcall(CraftFrame_Update) end
				return true
			end
		end
	end
	return newer()
end

local function Build()
	local UI = ns.UI
	panel = CreateFrame("Frame", "GoldfangProfCoachFrame", UIParent, "BackdropTemplate")
	PC.panel = panel
	panel:SetSize(W, 74)
	panel:SetFrameStrata("HIGH")
	panel:SetClampedToScreen(true)
	panel:EnableMouse(true)
	UI.Flat(panel)
	local head = panel:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	head:SetPoint("TOPLEFT", PAD, -6)
	head:SetText("Goldfang · skill-up")
	head:SetTextColor(UI.GOLD[1], UI.GOLD[2], UI.GOLD[3])
	local close = UI.TextButton(panel, "x", function()
		panel.closed = PC.open and PC.open.prof   -- (till that window closes: it's back the next time)
		panel:Hide()
	end)
	close:SetPoint("TOPRIGHT", -2, -1)
	-- (the same list in the guide box, where it stays with no window open: 2026-12-26, the owner: "if I go to the bank I
	-- have to keep opening the profession to see what's next")
	local keep = UI.TextButton(panel, "Keep on screen", function() if PC.open then ns.ShowProfTab(PC.open.prof) end end)
	keep:SetPoint("RIGHT", close, "LEFT", -2, 0)
	keep:HookScript("OnEnter", function(self)
		GameTooltip:SetOwner(self, "ANCHOR_TOP")
		GameTooltip:AddLine("Keep on screen", 1, 0.82, 0)
		GameTooltip:AddLine("Shows these steps in the guide box, on its Professions tab. They stay there when you close this window, " ..
			"go to the bank or open another profession.", 0.9, 0.9, 0.9, true)
		GameTooltip:Show()
	end)
	keep:HookScript("OnLeave", function() GameTooltip:Hide() end)
	panel.keep = keep
	-- the next craft: a click picks it in the window
	local nextB = CreateFrame("Button", nil, panel)
	nextB:SetPoint("TOPLEFT", PAD, -22)
	nextB:SetPoint("TOPRIGHT", -PAD, -22)
	nextB:SetHeight(30)
	local t1 = nextB:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	t1:SetPoint("TOPLEFT")
	t1:SetPoint("TOPRIGHT")
	t1:SetJustifyH("LEFT")
	t1:SetWordWrap(true)
	local t2 = nextB:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
	t2:SetPoint("TOPLEFT", t1, "BOTTOMLEFT", 0, -2)
	t2:SetPoint("RIGHT", nextB, "RIGHT")
	t2:SetJustifyH("LEFT")
	t2:SetWordWrap(true)
	nextB:SetScript("OnClick", function() ns.ProfCoachClick() end)
	nextB:SetScript("OnEnter", function(self)
		if not GameTooltip then return end
		GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
		GameTooltip:AddLine(panel.nextText or "")
		if panel.subText then GameTooltip:AddLine(panel.subText, 0.8, 0.8, 0.8, true) end
		if panel.sellText and panel.trainText then GameTooltip:AddLine(panel.sellText, 0.8, 0.8, 0.8, true) end
		GameTooltip:AddLine("Click: pick it in the window. The counts are your bags'.", 0.6, 0.6, 0.6, true)
		GameTooltip:Show()
	end)
	nextB:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
	panel.nextB, panel.t1, panel.t2 = nextB, t1, t2
	-- the next rank: a click points the arrow at the trainer (or opens the quest)
	local trainB = CreateFrame("Button", nil, panel)
	trainB:SetPoint("BOTTOMLEFT", PAD, 6)
	trainB:SetPoint("BOTTOMRIGHT", -PAD, 6)
	trainB:SetHeight(14)
	local t3 = trainB:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	t3:SetAllPoints()
	t3:SetJustifyH("LEFT")
	trainB:SetScript("OnClick", function() if panel.trainClick then panel.trainClick() end end)
	trainB:SetScript("OnEnter", function(self)
		if not (GameTooltip and panel.trainTip) then return end
		GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
		GameTooltip:AddLine(panel.trainTip, 1, 1, 1, true)
		GameTooltip:Show()
	end)
	trainB:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
	panel.trainB, panel.t3 = trainB, t3
	-- the whole next stretch under it, as Details > Professions > Crafting has it (2026-12-14, the owner: "the guide
	-- needs a professions tab or something so I dont have to open details everytime to see the list"; "yes build the
	-- panel version")
	local scroll, child = UI.ScrollArea(panel)
	scroll:SetPoint("TOPLEFT", PAD, -76)
	scroll:SetPoint("BOTTOMRIGHT", -2, 6)
	local host = CreateFrame("Frame", nil, child)
	host:SetPoint("TOPLEFT")
	host:SetPoint("RIGHT")
	panel.scroll, panel.child, panel.list = scroll, child, UI.List(host)
	panel:Hide()
end

-- draw it for the open window (or hide it): ns.ProfCoachRefresh() after the window, your bags or your skill change
function ns.ProfCoachRefresh()
	-- (nor beside the guide box's profession tab with the same list on it)
	if not (ns.db and PC.open) or ns.db.settings.profCoach == false or (ns.BoxProf and ns.BoxProf() == PC.open.prof) or (panel and panel.closed == PC.open.prof) then
		if panel then panel:Hide() end
		return
	end
	local adv = ns.ProfCoachAdvice(PC.open.prof, PC.open.rank, PC.open.max)
	if not (adv and (adv.title or adv.trainer or adv.spare)) then
		if panel then panel:Hide() end
		return
	end
	if not panel then Build() end
	panel.adv = adv
	panel.nextText, panel.subText = adv.title, adv.sub
	panel.t1:SetText(adv.title and (WHITE .. adv.title .. "|r") or (GREY .. PC.open.prof .. ": nothing to make right now|r"))
	panel.t2:SetText(adv.sub and (GREY .. adv.sub .. "|r") or "")
	local tl = adv.trainer
	panel.trainText, panel.trainTip, panel.trainClick = tl and tl.text, tl and tl.tip, tl and tl.onClick
	-- (the bottom line: the rank to train, else what to sell; with both, what to sell is in the hover)
	panel.sellText = adv.spare
	panel.t3:SetText(tl and (GOLD .. tl.text .. "|r") or adv.spare and (GREY .. adv.spare .. "|r") or "")
	if not tl and adv.spare then panel.trainTip, panel.trainClick = adv.spare .. ": the climb doesn't need it.", nil end
	local train = tl ~= nil or adv.spare ~= nil
	panel.trainB:SetShown(train)
	-- (each part as tall as its text, the next below it: the next craft's mats wrap to three lines and more, and ran out
	-- of the box at a fixed height; 2026-12-14, the owner: "box breaks")
	local textH = (panel.t1:GetStringHeight() or 12) + 2 + ((adv.sub and panel.t2:GetStringHeight()) or 0)
	panel.nextB:SetHeight(math.max(14, textH))
	local y = -22 - math.max(14, textH) - 6
	panel.trainB:ClearAllPoints()
	panel.trainB:SetPoint("TOPLEFT", PAD, y)
	panel.trainB:SetPoint("TOPRIGHT", -PAD, y)
	if train then y = y - 18 end
	local items = ns.CraftingStretchItems and ns.CraftingStretchItems(PC.open.prof)
	local h = 0
	if items then
		panel.child:SetWidth(W - PAD - 4)
		h = panel.list:Set(items) or 0
		panel.child:SetHeight(h)
		panel.scroll:ClearAllPoints()
		panel.scroll:SetPoint("TOPLEFT", PAD, y - 2)
		panel.scroll:SetPoint("BOTTOMRIGHT", -2, 6)
	end
	panel.scroll:SetShown(items ~= nil)
	panel:SetHeight(-y + (items and (math.min(h, LIST_MAX) + 10) or 6))
	panel:ClearAllPoints()
	local win = windowFrame()
	if win then
		-- (clear of what sticks out of the window's right side: the profession tabs down its edge. 2026-12-20, the
		-- owner: "can we make the panel sit further away from the skill tabs?")
		panel:SetPoint("TOPLEFT", win, "TOPRIGHT", math.max(sideClear(win) + 6, SIDE_GAP), 0)
	else
		panel:SetPoint("LEFT", UIParent, "CENTER", 220, 120)
	end
	panel:Show()
end

function ns.ProfCoachClick()
	if panel and panel.adv then ns.ProfCoachSelect(panel.adv) end
end
]==])
