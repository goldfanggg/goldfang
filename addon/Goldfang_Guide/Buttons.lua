-- The guide's buttons (release plan 8c, 2026-11-17): use the step's quest item, and target the step's mob or NPC. Each is
-- a secure button (one press = one action by you, as any action bar button), with a key binding (Key Bindings >
-- AddOns > Goldfang; Bindings.xml). They only change out of combat (the game's rule for secure buttons); drag to move.
local _, ns = ...

BINDING_HEADER_GOLDFANG = "Goldfang"
-- (named "Goldfang: ..." in full: Forever's Key Bindings list every addon's keys under AddOns with no heading of their
-- own, 2026-11-25 in game, the owner: "the tooltip text is false?" when it said "AddOns > Goldfang")
_G["BINDING_NAME_CLICK GoldfangItemButton:LeftButton"] = "Goldfang: use the guide's quest item"
_G["BINDING_NAME_CLICK GoldfangTargetButton:LeftButton"] = "Goldfang: target the guide's mob or NPC"
_G["BINDING_NAME_CLICK GoldfangBoxButton:LeftButton"] = "Goldfang: show or hide the guide box"

local item, target
local pending = false
local MACRO_MAX = 255   -- characters of a button's macro the game runs
-- a name as it goes into a macro: one line, no conditional brackets or ';' (/targetexact reads those), 60 bytes at most
-- (2026-12-02, the security review: a name with a line break in it would have added its own macro lines)
-- the star on your target (Settings > Mark the guide's target): its mark cleared, then the star (marker 1), so it ends
-- starred whether or not the game takes a mark off when it's set twice, and whatever you had targeted when the macro was
-- made (2026-12-05; the "!1" the row and the bar macro had is gone with it)
local STAR = "\n/tm [@target,exists] 0\n/tm [@target,exists,nodead] 1"

local function macroName(n)
	n = tostring(n or ""):gsub("%c", " "):gsub("[%[%];]", "")
	return n:sub(1, 60)
end
ns.MacroName = macroName   -- (tests)

-- ---- the Target button as a macro for your action bars (2026-11-28, the owner: "yes build the self-updating macro").
-- A macro can't /click a button that runs a macro (the game's rule since 2024: no chaining), and an action bar holds only
-- spells, items and macros; so Goldfang keeps a character macro of its own with the same lines as the button and rewrites
-- it when they change (out of combat: the game's rule; after a fight otherwise). It's made only when you ask for it: a
-- right-click on the Target button makes it and puts it on your cursor to drop on a bar. One EditMacro a step, if that.
local TARGET_MACRO = "Goldfang Target"
local IDLE = "# Goldfang: nothing to target on this step"
local macroBody = IDLE   -- what the macro should say now (UpdateGuideButtons)
local function macroIndex()
	local i = GetMacroIndexByName and GetMacroIndexByName(TARGET_MACRO)
	return (type(i) == "number" and i > 0) and i or nil
end
-- the macro, if you've made it, says what the button does now (out of combat)
local function syncMacro()
	local i = macroIndex()
	if not i or not EditMacro then return end
	if InCombatLockdown and InCombatLockdown() then pending = true return end
	if GetMacroBody and GetMacroBody(i) == macroBody then return end
	EditMacro(i, TARGET_MACRO, nil, macroBody)
end
-- the right-click: made if it isn't, brought up to date, and on your cursor
function ns.MakeTargetMacro()
	if InCombatLockdown and InCombatLockdown() then
		if ns.Print then ns.Print("The Goldfang Target macro can be made once you're out of combat.") end
		return
	end
	if not (CreateMacro and PickupMacro) then return end
	local i = macroIndex()
	if not i then
		local ok, made = pcall(CreateMacro, TARGET_MACRO, "Ability_Hunter_SniperShot", macroBody, true)
		i = ok and type(made) == "number" and made > 0 and made or macroIndex()
		if not i then
			if ns.Print then ns.Print("Couldn't make the Goldfang Target macro: your character's macro slots may be full (/macro).") end
			return
		end
	end
	syncMacro()
	PickupMacro(i)
	if ns.Print then
		ns.Print("Goldfang Target macro on your cursor: drop it on an action bar. It follows the guide's steps (it changes after a fight, not during one).")
	end
end

-- "use it here" (2026-12-07, the owner approved; 2026-11-29 in game he'd missed the Symbol of Life on the button at
-- Deathguard Falgan): at the spot of a step with an item to use, the item button pulses. One glow and one animation the
-- game runs, played or stopped only when you arrive or leave (the arrow says so: ns.GuideItemCue) or the button's item
-- changes; nothing each frame. The glow is a texture, so it changes in a fight too (the button itself can't then)
local arrivedNow = false
local function cue()
	if not (item and item.glow) then return end
	local want = arrivedNow and item.forStep == true and item:IsShown() == true
	if want == (item.pulsing == true) then return end
	item.pulsing = want or nil
	if want then
		item.glow:SetAlpha(1)
		if item.pulse then item.pulse:Play() end
	else
		if item.pulse then item.pulse:Stop() end
		item.glow:SetAlpha(0)
	end
	-- (the Next box fades in a fight, but not at a "use it here" spot: its card says what to use; UI step 2)
	if ns.NextFadeUpdate then ns.NextFadeUpdate() end
end
function ns.GuideItemCue(on)
	arrivedNow = on == true
	cue()
end
ns.GuideItemPulsing = function() return item ~= nil and item.pulsing == true end   -- (tests)

local function pos(key)
	ns.db.settings.buttonPos = ns.db.settings.buttonPos or {}
	ns.db.settings.buttonPos[key] = ns.db.settings.buttonPos[key] or {}
	return ns.db.settings.buttonPos[key]
end

local function make(name, key, x, tip, bind)
	local b = CreateFrame("Button", name, UIParent, "SecureActionButtonTemplate")
	b.bindName = bind   -- (its name in Key Bindings, after "Goldfang: ")
	b:SetSize(36, 36)
	b:RegisterForClicks("AnyUp", "AnyDown")
	b:SetMovable(true)
	b:SetClampedToScreen(true)
	b:RegisterForDrag("LeftButton")
	-- (only a move that started is stopped, and never in combat: a secure button's StopMovingOrSizing is blocked then.
	-- 2026-11-28 in game: a drag on the target button mid-fight, with no move started, called it and the game reported
	-- "Goldfang tried to call the protected function". A move combat caught is stopped once the fight's over)
	local function stop()
		if not b.moving or (InCombatLockdown and InCombatLockdown()) then return end
		b.moving = nil
		b:StopMovingOrSizing()
		local p, _, rel, px, py = b:GetPoint(1)
		local s = pos(key)
		s.point, s.rel, s.x, s.y = p, rel, px, py
	end
	b.stopMove = stop
	b:SetScript("OnDragStart", function()
		if IsShiftKeyDown and IsShiftKeyDown() and not InCombatLockdown() then
			b.moving = true
			b:StartMoving()
		end
	end)
	b:SetScript("OnDragStop", stop)
	local s = pos(key)
	b:SetPoint(s.point or "TOP", UIParent, s.rel or "TOP", s.x or x, s.y or -150)
	b.icon = b:CreateTexture(nil, "ARTWORK")
	b.icon:SetAllPoints()
	b:SetScript("OnEnter", function()
		if not GameTooltip then return end
		GameTooltip:SetOwner(b, "ANCHOR_BOTTOM")
		GameTooltip:AddLine(b.label or tip, 1, 0.82, 0, true)
		-- (no macro: 2026-11-27 in game, the owner: "the tooltip says I can macro this, but it doesnt work". Since 2024 the
		-- game won't run a macro from a macro, and these buttons run one, a "/click" of them included)
		GameTooltip:AddLine(tip .. ". Bind a key: Key Bindings > AddOns > \"Goldfang: " .. (b.bindName or "") .. "\". Shift-drag to move.", 0.6, 0.6, 0.6, true)
		if b.rightTip then GameTooltip:AddLine(b.rightTip, 0.6, 0.6, 0.6, true) end
		GameTooltip:Show()
	end)
	b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
	b:Hide()
	return b
end

-- the quest item to use for a quest: one it gave you or asks for that's in your bags and has a use
function ns.GuideItemFor(q)
	local Q = q and ns.Quest(q)
	if not Q then return nil end
	local cands = { Q.src }
	for _, id in ipairs(Q.obj and Q.obj[3] or {}) do cands[#cands + 1] = id end
	-- (and one its hand-in needs used: the Symbol of Life brings Deathguard Falgan back, 2026-11-29; Guide.lua's useFirst)
	for _, id in ipairs(Q.need or {}) do cands[#cands + 1] = id end
	-- (and the item that starts it while it isn't in your log: a use starts the quest, though the item has no spell;
	-- 2026-12-01, Chen's Empty Keg)
	local starter = ns.GuideStartItem and ns.GuideStartItem(q)
	cands[#cands + 1] = ns.GuideSummonWith and ns.GuideSummonWith(q)   -- (and the one that calls its mob)
	if starter and ns.QuestInLog and ns.QuestInLog(q) then starter = nil end
	for _, id in pairs(cands) do
		local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(id)) or 0
		if id and have > 0 and (ns.ItemSpell(id) or id == starter) then return id end
	end
	if starter then
		local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(starter)) or 0
		if have > 0 then return starter end
	end
end

-- the NPC a quest's item is used on: its quest's first NPC objective (Lazy Peons: the Blackjack wakes a Lazy Peon),
-- for an item the quest gave you rather than one it asks you to collect; nil for others
-- (by the name the game shows for it, ns.NpcTargetName: on a client not in English one you haven't seen yet is nil, and
-- the button just uses the item; 2026-11-30)
local function usedOn(q, id)
	local Q = q and ns.Quest(q)
	-- (an item the hand-in needs: used on the one it's handed in to)
	for _, nid in ipairs(Q and Q.need or {}) do
		if nid == id then
			local f = Q.finish and Q.finish[1] and Q.finish[1][1]
			return f and ns.NpcTargetName and ns.NpcTargetName(f) or nil
		end
	end
	local npcs = Q and Q.obj and Q.obj[1]
	if not (npcs and npcs[1] and Q.src == id) then return nil end
	return ns.NpcTargetName and ns.NpcTargetName(npcs[1]) or nil
end

-- the item button's item, and who to use it on: the step's (a travel step's hearthstone; the step's quests), else the
-- next steps' (2026-11-23, the owner: the Blackjack for Lazy Peons was a "then" step, so no button); with the guide
-- off, any quest in your log that isn't done and has one to use. on: the guide is on (else only your log). Third: true
-- when it's for the step you're on, a quest's (its "use it here" pulse, ns.GuideItemCue)
function ns.GuideButtonItem(cur, on)
	if cur and cur.special and cur.special.item then return cur.special.item end
	local function from(q)
		local id = ns.GuideItemFor(q)
		if id then return id, usedOn(q, id) end
	end
	local steps = on and ns.GuidePlan and ns.GuidePlan().steps or {}   -- (the plan as it is, no pass: UpdateGuideButtons)
	for i, st in ipairs(steps) do
		if i > 3 then break end
		if not (st.special and st.special.item) then
			for _, q in ipairs(st.quests or { st.st and st.st.q }) do
				local id, who = from(q)
				if id then return id, who, i == 1 end
			end
		end
	end
	-- (your log's only with the guide off: 2026-12-06 in game, the owner, on Lost in Battle with the Snufflenose Command
	-- Stick on the button, a Razorfen Kraul quest's: "it's not relevant to my quest")
	if on then return nil end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		if not e.complete then
			local id, who = from(e.id)
			if id then return id, who end
		end
	end
end

-- set the buttons for the guide's current step (out of combat; in combat, once it ends)
function ns.UpdateGuideButtons()
	if not ns.db then return end
	if InCombatLockdown and InCombatLockdown() then pending = true return end
	pending = false
	if not item then
		item = make("GoldfangItemButton", "item", 60, "Uses the guide's quest item", "use the guide's quest item")
		local glow = item:CreateTexture(nil, "OVERLAY")
		glow:SetTexture("Interface\\Buttons\\UI-ActionButton-Border")
		glow:SetBlendMode("ADD")
		glow:SetVertexColor(1, 0.82, 0.2)
		glow:SetSize(66, 66)
		glow:SetPoint("CENTER", item, "CENTER", 0, 0)
		glow:SetAlpha(0)
		item.glow = glow
		if glow.CreateAnimationGroup then
			local ag = glow:CreateAnimationGroup()
			ag:SetLooping("BOUNCE")
			local a = ag:CreateAnimation("Alpha")
			if a then a:SetFromAlpha(1); a:SetToAlpha(0.25); a:SetDuration(0.6) end
			item.pulse = ag
		end
		target = make("GoldfangTargetButton", "target", 100, "Targets the guide's mob or NPC, else another mob your quests need here, and puts a star on it",
			"target the guide's mob or NPC")
		target.icon:SetTexture("Interface\\Icons\\Ability_Hunter_SniperShot")
		-- (the right-click runs nothing secure: it makes the macro for your bars, once, on the release)
		target:SetAttribute("type2", "")
		target.rightTip = "Right-click: a macro of it for your action bars, kept up to date."
		target:SetScript("PostClick", function(_, button, down)
			if button == "RightButton" and not down then ns.MakeTargetMacro() end
		end)
	end
	local enabled = ns.db.settings.guideButtons ~= false
	local on = enabled and ns.GuideOn and ns.GuideOn()
	-- (the plan as it stands, never a pass of its own: 2026-12-18, the owner's Details > Speed, "Quest item button" 215 ms
	-- at login, the bags' first update asking for the steps before the first pass had finished, so one ran whole in that
	-- frame. The pass's end updates the buttons: Guide.lua's changed)
	local plan = on and ns.GuidePlan and ns.GuidePlan()
	local leg = on and ns.TabLeg()   -- (the Professions tab's trip: its hearthstone, its flight master)
	local cur = leg or plan and plan.steps and plan.steps[1] or nil
	local id, onWho, mine
	if enabled then id, onWho, mine = ns.GuideButtonItem(cur, on) end
	item.forStep = (id and on and mine) and true or nil
	if id then
		local name = ns.ItemName and ns.ItemName(id) or "the quest item"
		if onWho then   -- out of combat, the nearest of them first (in combat, whoever you're fighting)
			item:SetAttribute("type", "macro")
			item:SetAttribute("macrotext", ("/targetexact [nocombat] " .. macroName(onWho) .. "\n/use item:" .. id):sub(1, MACRO_MAX))
			item.label = "Use " .. name .. " on " .. onWho
		else
			item:SetAttribute("type", "item")
			item:SetAttribute("item", "item:" .. id)
			item.label = "Use " .. name
		end
		item.icon:SetTexture(ns.ItemIcon(id))
		item:Show()
	else
		item:Hide()
	end
	cue()   -- (its item changed, or it's gone: the pulse goes with it)
	-- 2026-11-22: only an NPC (where.npc, Guide.lua's GuideWhere): it showed for any who, "the zeppelin to Undercity",
	-- "Ragefire Chasm entrance" or an object, where /targetexact finds nothing
	-- (2026-11-27: then your other quests' mobs on this map, ns.GuideTargetNames)
	local there = leg and leg.special.where or not leg and enabled and on and ns.TabStep()   -- (the Gold or Professions tab's: who its step is at)
	local names = (enabled and on and ns.GuideTargetNames) and ns.GuideTargetNames(there and { where = there } or cur) or {}
	if #names > 0 then
		target:SetAttribute("type", "macro")
		-- ...and a gold star on it when it's a mob to fight (2026-11-24, the owner: "can it put a marker on the mob?
		-- maybe a star for the gold theme?"; Settings > Mark the guide's target). The game's own /tm: on Forever SetRaidTarget
		-- is protected, and a /run of Goldfang's was blocked (ADDON_ACTION_FORBIDDEN, 2026-11-24 in game)
		-- (2026-11-25 in game, the owner: "it's also not marking the target when I click the target button": Devrak the
		-- flight master, a friendly NPC, had none; the star was for mobs alone, [harm]. Now the NPC you're sent to as well)
		-- (2026-12-05 in game, the owner: "targeting isnt adding the star anymore": the star's line was left out while the
		-- target you had when the macro was made wore the star, and a macro can't change in a fight, so the next mob you
		-- targeted got none. Now always the same line, STAR: the mark cleared, then the star)
		local mark = ns.db and ns.db.settings.guideMark ~= false and STAR or ""
		-- (a corpse isn't kept: the game's /targetexact takes the nearest of that name, dead or alive, and an addon can't
		-- choose; 2026-11-24 in game, the owner: "can the target thing not target dead mobs?")
		-- (each next name only while nothing's targeted: the step's first, then the rest in order)
		-- (no more than MACRO_MAX characters, the star's line in them: 2026-11-27 in game, the owner: "auto marker is not
		-- working anymore"; the game runs a button's macro to 255 characters, and five names pushed the star's line off)
		local text, used = "/cleartarget", 0
		for i = 1, #names do names[i] = macroName(names[i]) end
		for i, n in ipairs(names) do
			local add = "\n" .. (i == 1 and "/targetexact " or "/targetexact [noexists] ") .. n .. "\n/cleartarget [dead]"
			if #text + #add + #mark > MACRO_MAX then break end   -- (the first name too)
			text, used = text .. add, i
		end
		target:SetAttribute("macrotext", text .. mark)
		local keep = mark
		local mtext = "/cleartarget"
		for i = 1, used do
			mtext = mtext .. "\n" .. (i == 1 and "/targetexact " or "/targetexact [noexists] ") .. names[i] .. "\n/cleartarget [dead]"
		end
		macroBody = (#mtext + #keep <= MACRO_MAX) and (mtext .. keep) or mtext
		target.label = "Target " .. names[1] .. (used > 1 and string.format(" (or %d more your quests need here)", used - 1) or "")
		target:Show()
	else
		target:Hide()
		macroBody = IDLE
	end
	syncMacro()
end

-- ---- the target row (2026-12-01, the owner: "yes build the target buttons"): under the Next box, a button for each mob or
-- NPC your quests need within 120 yards (Guide.lua's GuideTargetRow), the step's first; a click targets that one (and
-- puts the star on it, as the Target button does). Secure buttons, so they change only out of combat; placed by the Next
-- box's screen position, not anchored to it (a secure frame anchored to the box would stop the box moving in a fight)
-- (one line each, as wide as the box, the quest after the mob's name: 2026-12-28 in game, the owner, on the second line
-- the quest had: "targets feel bulky now")
local ROW_W, ROW_H, ROW_GAP = 190, 20, 2   -- (ROW_W: at least)
local rowButtons = {}
local ICON = { mob = "Interface\\Icons\\Ability_DualWield", npc = "Interface\\GossipFrame\\AvailableQuestIcon" }

local function rowButton(i)
	local b = rowButtons[i]
	if b then return b end
	b = CreateFrame("Button", "GoldfangTargetRow" .. i, UIParent, "SecureActionButtonTemplate")
	b:SetSize(ROW_W, ROW_H)
	b:RegisterForClicks("AnyUp", "AnyDown")
	b:SetAttribute("type", "macro")
	b.bg = b:CreateTexture(nil, "BACKGROUND")
	b.bg:SetAllPoints()
	b.icon = b:CreateTexture(nil, "ARTWORK")
	b.icon:SetSize(ROW_H - 4, ROW_H - 4)
	b.icon:SetPoint("LEFT", 3, 0)
	b.text = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	b.text:SetPoint("LEFT", ROW_H + 5, 0)
	b.text:SetPoint("RIGHT", -44, 0)
	b.text:SetJustifyH("LEFT")
	b.text:SetWordWrap(false)
	b.dist = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	b.dist:SetPoint("RIGHT", -6, 0)
	b.dist:SetJustifyH("RIGHT")
	b:SetScript("OnEnter", function()
		if not GameTooltip then return end
		GameTooltip:SetOwner(b, "ANCHOR_RIGHT")
		GameTooltip:AddLine("Target " .. (b.who or ""), 1, 0.82, 0, true)
		for _, q in ipairs(b.quests or {}) do GameTooltip:AddLine(ns.TF("for {1}", q), 0.9, 0.9, 0.9, true) end
		GameTooltip:AddLine((b.kind == "npc" and "The NPC your step is for" or "A mob your quests need") .. ". Off: " ..
			(ns.SettingPath and ns.SettingPath("quests", "Target buttons") or "the Settings") .. ".", 0.6, 0.6, 0.6, true)
		GameTooltip:Show()
	end)
	b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
	b:Hide()
	rowButtons[i] = b
	return b
end

-- (your target lit: a texture's colour, allowed in a fight)
local function lightRow()
	local cur = UnitExists and UnitExists("target") and UnitName and UnitName("target") or nil
	for _, b in ipairs(rowButtons) do
		local on = b:IsShown() and cur and b.who == cur
		if b.bg.SetColorTexture then
			if on then b.bg:SetColorTexture(0.16, 0.42, 0.30, 0.95) else b.bg:SetColorTexture(0.05, 0.05, 0.07, 0.85) end
		end
		b.text:SetTextColor(on and 0.6 or (b.kind == "npc" and 1 or 0.9), on and 1 or (b.kind == "npc" and 0.82 or 0.9), on and 0.75 or (b.kind == "npc" and 0 or 0.9))
	end
end

function ns.UpdateTargetRow()
	if not ns.db then return end
	if InCombatLockdown and InCombatLockdown() then return end
	local s = ns.db.settings
	local box = _G.GoldfangTracker
	local on = s.guideTargetRow ~= false and s.guideButtons ~= false and ns.GuideOn and ns.GuideOn() and box and box:IsShown()
	local first = on and ns.GuidePlan and ns.GuidePlan().steps[1]   -- (the plan as it is, no pass of its own)
	local row = first and ns.GuideTargetRow and ns.GuideTargetRow(first) or {}
	local left, bottom, wide
	if #row > 0 and box.GetLeft and box:GetLeft() then
		local k = (box:GetEffectiveScale() or 1) / ((UIParent.GetEffectiveScale and UIParent:GetEffectiveScale()) or 1)
		left, bottom = box:GetLeft() * k, box:GetBottom() * k
		wide = math.max(ROW_W, (box:GetWidth() or 0) * k)
	end
	local mark = s.guideMark ~= false and STAR or ""
	local y = (bottom or 0) - ROW_GAP
	for i = 1, math.max(#row, #rowButtons) do
		local r, b = row[i], (row[i] or rowButtons[i]) and rowButton(i)
		if r and left then
			b.who, b.kind, b.quests = r.name, r.kind, r.quests
			b:SetAttribute("macrotext", "/cleartarget\n/targetexact " .. macroName(r.name) .. "\n/cleartarget [dead]" .. mark)
			b.icon:SetTexture(ICON[r.kind] or ICON.mob)
			-- (its quest after the name: the step's own in gold, another's gray; a long one is cut off, the tooltip has it)
			local q, more = r.quests and r.quests[1], r.quests and #r.quests - 1 or 0
			b.text:SetText(q and r.name .. (r.step and "  |cffffd100" or "  |cff999999") .. q .. (more > 0 and " +" .. more or "") .. "|r" or r.name)
			b.dist:SetText(ns.YardsText and ns.YardsText(r.yards) or "")
			b:SetWidth(wide)
			b:ClearAllPoints()
			b:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", left, y)
			y = y - ROW_H - ROW_GAP
			b:Show()
		elseif b then
			b.who = nil
			b:Hide()
		end
	end
	lightRow()
end

local rowTick = 0
local f = CreateFrame("Frame")
f:SetScript("OnUpdate", function(_, dt)   -- (as you move: once a second, out of combat)
	rowTick = rowTick + (dt or 0)
	if rowTick < 1 then return end
	rowTick = 0
	if not (InCombatLockdown and InCombatLockdown()) then pcall(ns.UpdateTargetRow) end
end)
pcall(f.RegisterEvent, f, "PLAYER_REGEN_ENABLED")
pcall(f.RegisterEvent, f, "BAG_UPDATE_DELAYED")
-- (the row's lit one. Not the buttons: their macros don't change with your target or its mark since the star's line is
-- always the same, 2026-12-05. They were rebuilt on each target change and each mark, the guide's target names worked out
-- again, the owner's profiler while questing in a camp: "the stutter seems to happen after I kill a mob or loot it")
pcall(f.RegisterEvent, f, "PLAYER_TARGET_CHANGED")
f:SetScript("OnEvent", function(_, event)
	if event == "PLAYER_TARGET_CHANGED" then pcall(lightRow); return end   -- (the row's lit one: in a fight too)
	if event == "PLAYER_REGEN_ENABLED" then   -- (a move combat caught: stopped now)
		for _, b in ipairs({ item, target }) do if b and b.moving and b.stopMove then b.stopMove() end end
		pcall(ns.UpdateTargetRow)
		if not pending then return end
	end
	pcall(ns.UpdateGuideButtons)
end)
