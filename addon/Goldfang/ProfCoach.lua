-- The skill-up coach at the profession window (2026-12-07, the owner: "why when I'm trying to skill up my skills is
-- there no advice here? ... Can you come up with a way to make this better for a user and to guide them?"; "yes go
-- ahead with all four"). With a profession window open (Cooking, First Aid or a crafting one), Goldfang's own small
-- panel beside it says what to make next and how many your bags have the mats for:
--   "Next: Spiced Wolf Meat x5 (75 -> 80)" / "mats for 3, need 2 Lean Wolf Flank"
-- a click picks that recipe in the window (where the client lets an addon), and a line for the next rank when it's due
-- ("Expert at 125: Zamja, Orgrimmar", a click points the arrow). From the companion's plan for the profession (Crafting.lua's
-- ns.ProfNext, the same list as Details > Crafting); without one, the window's own colors: the orange or yellow recipe
-- you can make now. Hidden when there's nothing to say. It never changes the game's window: it sits beside it.
-- Also here: the guide box's "As you go: keep <meat>" (ns.ProfKeepHere), from the plan's drops by zone.
local _, ns = ...

local GREY, WHITE, GOLD = "|cff8d8b85", "|cffffffff", "|cffd9aa45"
local W, PAD = 340, 8
local LIST_MAX = 380   -- (the checklist's most height before it scrolls)
local panel
local open = nil   -- { prof, rank, max } while a profession window is open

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
local function readWindow(craft)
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

-- the profession whose window is open (Details > Crafting puts it on top), or nil
function ns.ProfCoachProf() return open and open.prof or nil end

-- how many of a step's crafts your bags have the mats for, and what's short for all n: (can, "2 Lean Wolf Flank, ...")
local function inBags(item) return C_Item.GetItemCount(item, false, false, false, false) or 0 end
local function craftable(step, n)
	local can, short = nil, {}
	for _, r in ipairs(step.reagents or {}) do
		local q, got = r.qty or 1, inBags(r.item)
		local k = math.floor(got / q)
		can = can and math.min(can, k) or k
		if got < q * n then short[#short + 1] = string.format("%d %s", q * n - got, ns.ItemName(r.item) or ("item " .. r.item)) end
	end
	return can or 0, #short > 0 and table.concat(short, ", ") or nil
end

-- the window's own pick, with no plan: the orange recipe you can make now, else a yellow one (a point each time,
-- most times). { title, sub, index | spell }
local DIFF = { optimal = 1, medium = 2 }
local function windowPick()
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

-- what you hold that the climb leaves unused (the plan's `unused`, 2026-12-08): { item, qty, text } for those still in
-- your bags, at most the plan's count. "Sell 20 Stringy Wolf Meat on the AH: ~96c each"
function ns.ProfSpare(pl, nx)
	local out = {}
	-- (what the plan's steps still use of it stays: the bags' count less that, at most the plan's spare)
	local use = {}
	for _, m in ipairs(pl and pl.milestones or {}) do
		for _, st in ipairs(m.steps or {}) do
			for _, r in ipairs(st.reagents or {}) do use[r.item] = (use[r.item] or 0) + (r.qty or 1) * (st.n or 0) end
		end
	end
	local today
	for _, u in ipairs(pl and pl.unused or {}) do
		-- (nx, ns.ProfNext's: what this batch makes its mats from stays too. 2026-12-23, the advice review: "sell Copper
		-- Bar x6" under "Smelt Copper Bar x11", for bronze)
		-- (nor what's kept, for a later step or as you bought it: "sell Heavy Stone x23" here, with the Gold tab's "Put in the
		-- bank: Heavy Stone x23. Your professions use them later". 2026-12-23)
		local kept = ns.CraftKeep and (ns.CraftKeep(ns.PlayerName()) or {})[u.item] or 0
		local n = math.min(u.qty or 0, (C_Item.GetItemCount(u.item, true, false, true, true) or 0) - kept, inBags(u.item) - math.max(use[u.item] or 0, nx and nx.reserved and nx.reserved[u.item] or 0))
		-- (nor what today's crafts to sell use: "Empty Vial x1: sell it" beside "Craft 10 Blackmouth Oil", ten vials. 2026-12-24)
		if n > 0 and ns.BuildPlan and GetMoney then
			today = today or ns.BuildPlan(GetMoney() or 0, ns.PlayerName())
			n = math.min(n, today.left and today.left(u.item) or n)
		end
		if n > 0 then
			local where = (u.ah and u.ah > 0) and string.format("on the AH: ~%s each", ns.UI.Plain(ns.MoneyShort(u.ah)))
				or (u.vendor and u.vendor > 0) and string.format("to a vendor: %s each", ns.UI.Plain(ns.MoneyShort(u.vendor))) or "or keep it"
			out[#out + 1] = { item = u.item, qty = n,
				text = string.format("Sell %d %s %s", n, ns.ItemName(u.item) or ("item " .. u.item), where) }
		end
	end
	return out
end

-- What the panel says for a profession at rank/max: { title, sub, spell, item, recipeName, trainer = {text, tip,
-- onClick} } or nil when there's nothing to advise
function ns.ProfCoachAdvice(prof, rank, max)
	local me = ns.PlayerName()
	local pp = ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	local pl = pp and pp[prof]
	local out, nx
	if pl and ns.ProfNext then
		local ok, r = pcall(ns.ProfNext, me, prof, pl)
		nx = ok and r or nil
		local x = nx and ((nx.steps and nx.steps[1]) or (nx.later and nx.later.steps and nx.later.steps[1]))
		if x then
			local s = x.step
			local can, short = craftable(s, x.n)
			out = { title = string.format("Next: %s until %d (about %d)", ns.ItemName(s.item) or "?", x.hi or s.to or rank, x.n),
				sub = (can >= x.n) and string.format(x.made and "mats for the last %d" or "mats for all %d", x.n)
					or (string.format("mats for %d", can) .. (short and (", need " .. short) or "")),
				spell = s.spell, item = s.item, recipeName = ns.ItemName(s.item),
				learn = (s.learn or 0) > 0 and not ns.RecipeKnown(s.spell) }
			if out.learn then
				local own = s.buy and s.buy.item and (C_Item.GetItemCount(s.buy.item, true, false, true, true) or 0) > 0
				out.sub = (own and string.format("learn %s first · ", s.buy.name or "its recipe") or s.buy and string.format("buy %s %s first · ", s.buy.name or "its recipe", s.buy.where == "ah" and "on the AH" or "from a vendor")
					or "learn it at the trainer first · ") .. out.sub
			end
		end
	end
	if not out and ns.windowOpen then out = windowPick() end
	-- (the stock the climb leaves unused: the panel's last line when there's no rank to train, else its hover)
	local spare = pl and ns.ProfSpare(pl, nx) or {}
	if #spare > 0 then
		out = out or {}
		out.spare = spare[1].text .. (#spare > 1 and string.format(" (+%d more: Details > Professions > Crafting)", #spare - 1) or "")
	end
	local tl = ns.ProfessionTrainerLine and ns.ProfessionTrainerLine({ name = prof, rank = rank, max = max })
	if tl and tl.due then
		out = out or {}
		out.trainer = tl
	end
	return out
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
		panel.closed = open and open.prof   -- (till that window closes: it's back the next time)
		panel:Hide()
	end)
	close:SetPoint("TOPRIGHT", -2, -1)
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
	if not (ns.db and open) or ns.db.settings.profCoach == false or (panel and panel.closed == open.prof) then
		if panel then panel:Hide() end
		return
	end
	local adv = ns.ProfCoachAdvice(open.prof, open.rank, open.max)
	if not (adv and (adv.title or adv.trainer or adv.spare)) then
		if panel then panel:Hide() end
		return
	end
	if not panel then Build() end
	panel.adv = adv
	panel.nextText, panel.subText = adv.title, adv.sub
	panel.t1:SetText(adv.title and (WHITE .. adv.title .. "|r") or (GREY .. open.prof .. ": nothing to make right now|r"))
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
	local items = ns.CraftingStretchItems and ns.CraftingStretchItems(open.prof)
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

-- the panel on its own, the profession window closed (the guide box's crafting row): your climb's list where you are
function ns.ProfCoachOpen(prof)
	local live = ns.LiveProfessions and ns.LiveProfessions()[prof]
	if not (prof and ns.db) then return end
	open = { prof = prof, rank = live and live.rank or 0, max = live and live.max or 0, standalone = true }
	if panel then panel.closed = nil end
	pcall(ns.ProfCoachRefresh)
end

-- the guide box's crafting row: in a city or an inn (where you craft and buy), your climb's next craft; a click opens
-- the panel with its list. { prof, text, tip, onClick } or nil
local climbKept, climbAt = {}, {}
local function climbRow(anywhere)
	if (not anywhere and not (IsResting and IsResting())) or ns.windowOpen then return nil end
	local me = ns.PlayerName and ns.PlayerName()
	local pp = me and ns.data and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me]
	-- (one at its cap waits for its trainer or book, which has a line of its own: "Cooking 150/150: Hot Lion Chops until
	-- 175". The next one you can work on, by name: the same one each time. 2026-12-24)
	local names = {}
	for prof in pairs(pp or {}) do names[#names + 1] = prof end
	table.sort(names)
	for _, prof in ipairs(names) do
		local live = ns.LiveProfessions and ns.LiveProfessions()[prof]
		if live and (live.max or 0) > 0 and (live.rank or 0) >= live.max then live = nil end
		local adv = live and ns.ProfCoachAdvice(prof, live.rank, live.max)
		if adv and adv.title then
			local p = prof
			return { prof = prof, text = string.format("%s %d/%d: %s", prof, live.rank, live.max, adv.title:gsub("^Next: ", "")),
				tip = { prof .. ": your climb", "Click: its list beside you, the buys, the crafts and what's left. It opens by " ..
					"the profession window too." },
				onClick = function() ns.ProfCoachOpen(p) end }
		end
	end
	return nil
end
-- (kept CLIMB_KEEP seconds: the guide box asks on every redraw)
local CLIMB_KEEP = 10
function ns.ProfClimbRow(anywhere)   -- (anywhere: the Gold tab's, not only in a city or an inn)
	local k = anywhere and "any" or "rest"
	local now = GetTime and GetTime() or 0
	if now - (climbAt[k] or -1e9) > CLIMB_KEEP then climbKept[k], climbAt[k] = climbRow(anywhere) or false, now end
	return climbKept[k] or nil
end

function ns.ProfCoachClick()
	if panel and panel.adv then ns.ProfCoachSelect(panel.adv) end
end

-- the window opening, filling, closing; your bags and skill changing while it's open (a moment later: the bags change
-- once per craft, and the window opens after its event)
local pending = false
local function later()
	if pending then return end
	pending = true
	local function run()
		pending = false
		if ns.windowOpen then
			local w = readWindow(ns.windowOpen == "craft")
			open = w
		elseif open and open.standalone then
			local live = ns.LiveProfessions and ns.LiveProfessions()[open.prof]
			if live then open.rank, open.max = live.rank, live.max end
		end
		pcall(ns.ProfCoachRefresh)
	end
	if C_Timer and C_Timer.After then C_Timer.After(0.2, run) else run() end
end

local watch = CreateFrame("Frame")
for _, e in ipairs({ "TRADE_SKILL_SHOW", "TRADE_SKILL_CLOSE", "TRADE_SKILL_UPDATE", "TRADE_SKILL_LIST_UPDATE", "CRAFT_SHOW",
	"CRAFT_CLOSE", "CRAFT_UPDATE", "BAG_UPDATE_DELAYED", "SKILL_LINES_CHANGED" }) do
	pcall(watch.RegisterEvent, watch, e)
end
watch:SetScript("OnEvent", function(_, event)
	if event == "TRADE_SKILL_SHOW" or event == "CRAFT_SHOW" then
		ns.windowOpen = event == "CRAFT_SHOW" and "craft" or "trade"
		if panel then panel.closed = nil end
		later()
	elseif event == "TRADE_SKILL_CLOSE" or event == "CRAFT_CLOSE" then
		ns.windowOpen, open = nil, nil
		if panel then panel.closed = nil; panel:Hide() end
	elseif ns.windowOpen or (open and open.standalone and panel and panel:IsShown()) then
		later()
	end
end)

-- ---------------------------------------------------------------- "As you go: keep <meat>"
-- The plans' drops on your way (profplan's `keep`: item, how many the climb uses, {area = mob names}), indexed by zone
-- once per data and character; the guide box asks with the zone you're in (no scans of mobs or bags each frame)
local keepIdx, keepFor, keepWho = nil, nil, nil
local function keepIndex(me)
	local d = ns.data
	if keepIdx and keepFor == d and keepWho == me then return keepIdx end
	keepIdx, keepFor, keepWho = {}, d, me
	local pp = d and d.plan and d.plan.profPlans and d.plan.profPlans[me]
	for prof, pl in pairs(pp or {}) do
		for _, k in ipairs(pl.keep or {}) do
			for area, mobs in pairs(k.zones or {}) do
				local a = tonumber(area)
				if a then
					keepIdx[a] = keepIdx[a] or {}
					table.insert(keepIdx[a], { item = k.item, need = k.need or 0, mobs = mobs, prof = prof })
				end
			end
		end
	end
	return keepIdx
end

local KEEP_FOR = 2   -- seconds the answer's kept: the box asks each redraw
local keptAt, keptRow = nil, nil
function ns.ProfKeepHere()
	local now = GetTime and GetTime() or 0
	if keptAt and now - keptAt < KEEP_FOR then return keptRow or nil end
	keptAt, keptRow = now, false
	if not (ns.data and ns.data.plan and ns.MyArea) then return nil end
	local area = ns.MyArea()
	local list = area and keepIndex(ns.PlayerName())[area]
	for _, k in ipairs(list or {}) do
		local held = C_Item.GetItemCount(k.item, true, false, true, true) or 0
		if held < k.need then
			local nm = ns.ItemName(k.item) or ("item " .. k.item)
			local mobs = table.concat(k.mobs or {}, ", ")
			keptRow = { text = string.format("As you go: keep %s (%s)", nm, k.prof), item = k.item, prof = k.prof,
				tip = { "As you go: keep " .. nm, string.format("%s drop it here. Your %s climb uses %d; you have %d.", mobs ~= "" and mobs or "Mobs",
					k.prof, k.need, held), "Click: " .. k.prof .. "'s page." },
				onClick = function() if ns.ShowProfession then ns.ShowProfession(k.prof) end end }
			return keptRow
		end
	end
	return nil
end
