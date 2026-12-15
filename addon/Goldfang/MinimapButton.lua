-- The minimap button (2026-12-04, the owner: "Minimap icon?", with every other addon's in a button bag): Goldfang's icon
-- on the minimap's edge. Click: Details (at Today), or closed if it's open; right-click: Settings; drag: round the
-- edge. Settings > Display > Minimap button hides it. A plain button on the Minimap frame, so button-bag addons that
-- gather the minimap's buttons gather it too; no library needed.
local _, ns = ...

local ICON = "Interface\\AddOns\\Goldfang\\Assets\\icon.png"
local EDGE = 10   -- px out from the minimap's edge to the button's centre
local btn

local function store()
	ns.db.settings.minimapButton = ns.db.settings.minimapButton or {}
	return ns.db.settings.minimapButton
end

local function place()
	if not (btn and Minimap) then return end
	local a = math.rad(store().angle or 200)
	local r = (Minimap:GetWidth() or 140) / 2 + EDGE
	btn:ClearAllPoints()
	btn:SetPoint("CENTER", Minimap, "CENTER", math.cos(a) * r, math.sin(a) * r)
end

-- where the cursor is, as an angle round the minimap's centre (degrees)
local function cursorAngle()
	local mx, my = Minimap:GetCenter()
	local px, py = GetCursorPosition()
	local s = Minimap:GetEffectiveScale()
	if not (mx and px and s and s > 0) then return nil end
	return math.deg(math.atan2(py / s - my, px / s - mx))
end

local function build()
	if btn or not Minimap then return end
	btn = CreateFrame("Button", "GoldfangMinimapButton", Minimap)
	btn:SetSize(31, 31)
	btn:SetFrameStrata("MEDIUM")
	btn:SetFrameLevel(8)
	btn:RegisterForClicks("LeftButtonUp", "RightButtonUp")
	btn:RegisterForDrag("LeftButton")
	btn:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
	local bg = btn:CreateTexture(nil, "BACKGROUND")
	bg:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
	bg:SetSize(20, 20)
	bg:SetPoint("TOPLEFT", 7, -5)
	local icon = btn:CreateTexture(nil, "ARTWORK")
	icon:SetTexture(ICON)
	icon:SetSize(18, 18)
	icon:SetPoint("TOPLEFT", 7, -6)
	btn.icon = icon
	local ring = btn:CreateTexture(nil, "OVERLAY")
	ring:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
	ring:SetSize(53, 53)
	ring:SetPoint("TOPLEFT")
	btn:SetScript("OnClick", function(_, button)
		if button == "RightButton" then
			if ns.ShowSettings then ns.ShowSettings() end
		elseif ns.GuideBoxHidden and ns.GuideBoxHidden() then   -- (the guide box back first, 2026-12-14)
			ns.ShowGuideBox(true)
		elseif ns.TogglePlan then
			ns.TogglePlan()
		end
	end)
	btn:SetScript("OnDragStart", function(self)
		self:SetScript("OnUpdate", function()
			local a = cursorAngle()
			if a then store().angle = a; place() end
		end)
	end)
	btn:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
	btn:SetScript("OnEnter", function(self)
		GameTooltip:SetOwner(self, "ANCHOR_LEFT")
		GameTooltip:AddLine("Goldfang", 1, 0.82, 0)
		if ns.GuideBoxHidden and ns.GuideBoxHidden() then
			GameTooltip:AddLine("Click: bring back the guide box", 0.9, 0.9, 0.9)
		else
			GameTooltip:AddLine("Click: Details (Today, Plan and the rest)", 0.9, 0.9, 0.9)
		end
		GameTooltip:AddLine("Right-click: Settings", 0.9, 0.9, 0.9)
		GameTooltip:AddLine("Drag: move it around the minimap", 0.6, 0.6, 0.6)
		GameTooltip:Show()
	end)
	btn:SetScript("OnLeave", function() GameTooltip:Hide() end)
	place()
end

-- shown unless Settings > Display > Minimap button is off
function ns.RefreshMinimapButton()
	if not ns.db then return end
	if store().hide then
		if btn then btn:Hide() end
		return
	end
	build()
	if btn then place(); btn:Show() end
end

function ns.SetMinimapButton(on)
	if not ns.db then return end
	store().hide = not on or nil
	ns.RefreshMinimapButton()
end

local f = CreateFrame("Frame")
pcall(f.RegisterEvent, f, "PLAYER_LOGIN")
f:SetScript("OnEvent", function() pcall(ns.RefreshMinimapButton) end)
