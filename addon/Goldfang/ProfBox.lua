-- The guide box's Professions tab (2026-12-26, the owner: "blacksmithing will say to create copper bars, but then when I
-- swap to the smelting tab I can no longer see how many bars I need or what else I need to smelt. Or if I go to the bank
-- I have to keep opening the profession to see what's next"): the profession you pick at its top, how far along it is,
-- and its next steps, the same list as Details > Professions and the profession window's panel (Crafting.lua's
-- ns.CraftingStretchItems), each step's items as the Gold tab shows them. It stays wherever you go; each step drops off
-- once it's done. Compiled when it's first shown (ns.LaterFile): most play is on the other two tabs.
local _, core = ...
core.LaterFile("ProfBox", "ProfBoxDraw", [==[
local _, ns = ...
local B = ns.BoxParts
local PAL = ns.NextPalette
local function hex(k) return "|cff" .. PAL[k][1] end
local GREY, WHITE, YELLOW, AMBER = hex("muted"), hex("text"), hex("now"), hex("where")
local CHIP, CHIP_GAP = 22, 6
local MOST, TALL = 6, 400   -- steps shown at most, and no new one from this far down (two are always shown)
local KEEP = 10             -- seconds the list's kept while nothing you hold changes

-- the profession picked on this character: yours, else the first you craft with
local function picked(list)
	local saved = ns.db.settings.boxProf and ns.db.settings.boxProf[ns.CharKey()]
	for _, p in ipairs(list) do if p == saved then return p end end
	return list[1]
end

-- the professions as icons in a row, the picked one lit; none with a single one
local function chips(list, live, prof, y)
	local frame = B.frame()
	local c = frame.chips
	if not c then
		c = CreateFrame("Frame", nil, frame.body)
		c:SetHeight(CHIP)
		c.b = {}
		frame.chips = c
	end
	c.on = #list > 1
	if not c.on then return y end
	c:ClearAllPoints()
	c:SetPoint("TOPLEFT", 0, -y)
	c:SetPoint("RIGHT", frame.body, "RIGHT", -4, 0)
	for i, p in ipairs(list) do
		local b = c.b[i]
		if not b then
			b = CreateFrame("Button", nil, c)
			b:SetSize(CHIP, CHIP)
			b:SetPoint("LEFT", (i - 1) * (CHIP + CHIP_GAP), 0)
			b.icon = b:CreateTexture(nil, "ARTWORK")
			b.icon:SetPoint("TOPLEFT", 1, 0)
			b.icon:SetPoint("BOTTOMRIGHT", -1, 3)
			b.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
			b.line = b:CreateTexture(nil, "OVERLAY")
			b.line:SetColorTexture(ns.UI.GOLD[1], ns.UI.GOLD[2], ns.UI.GOLD[3], 1)
			b.line:SetHeight(2)
			b.line:SetPoint("BOTTOMLEFT")
			b.line:SetPoint("BOTTOMRIGHT")
			b:SetScript("OnClick", function(self) ns.ShowProfTab(self.prof) end)
			b:SetScript("OnEnter", function(self)
				ns.NextHover(true)
				if not GameTooltip then return end
				GameTooltip:SetOwner(self, "ANCHOR_TOP")
				ns.UI.TipLines({ self.words, "Click: follow this one." })
				GameTooltip:Show()
			end)
			b:SetScript("OnLeave", function() ns.NextHover(false); if GameTooltip then GameTooltip:Hide() end end)
			c.b[i] = b
		end
		b.prof, b.words = p, string.format("%s %d/%d", p, live[p].rank or 0, live[p].max or 0)
		b.icon:SetTexture(ns.ProfIcon(p))
		b.icon:SetAlpha(p == prof and 1 or 0.45)
		if b.icon.SetDesaturated then b.icon:SetDesaturated(p ~= prof) end
		b.line:SetShown(p == prof)
		b:Show()
	end
	for i = #list + 1, #c.b do c.b[i]:Hide() end
	c:Show()
	return y + CHIP + 8
end

-- the steps, worked out again when what you hold, your gold or your skill changes, or KEEP seconds on
local kept, keptKey, keptAt, bags = nil, nil, 0, 0
local watch = CreateFrame("Frame")
for _, e in ipairs({ "BAG_UPDATE_DELAYED", "PLAYERBANKSLOTS_CHANGED", "BANKFRAME_OPENED", "BANKFRAME_CLOSED", "MAIL_INBOX_UPDATE" }) do
	pcall(watch.RegisterEvent, watch, e)
end
watch:SetScript("OnEvent", function() bags = bags + 1 end)
local function stepsOf(prof, live)
	local now = GetTime and GetTime() or 0
	local key = table.concat({ prof, live.rank or 0, live.max or 0, GetMoney() or 0, bags, tostring(ns.data), tostring(ns.ProfPlans(ns.PlayerName())), tostring(ns.prices),
		tostring(ns.BankTaking and ns.BankTaking()), ns.recipesNew or 0 }, "|")
	if key ~= keptKey or now - keptAt > KEEP or now < keptAt then
		kept, keptKey, keptAt = { items = ns.CraftingStretchItems(prof), adv = ns.ProfCoachAdvice(prof, live.rank or 0, live.max or 0) }, key, now
	end
	return kept.items, kept.adv
end

local function tipOf(r)
	local tip = { ((r.title or ""):gsub("^%d+%. ", "")) }
	if r.groups and r.sub then tip[#tip + 1] = ns.UI.Plain(r.sub) end
	if r.tip then tip[#tip + 1] = r.tip end
	if r.take then tip[#tip + 1] = { note = "At the bank, the Take out button here moves these to your bags." } end
	if r.put then tip[#tip + 1] = { note = "At the bank, the Put in button here moves these to your bank." } end
	if r.pick then tip[#tip + 1] = { click = ns.windowOpen and "Click: pick it in the window." or "With the profession's window open, a click picks it there." }
	elseif r.click then tip[#tip + 1] = { click = r.click } end
	return tip
end

function ns.ProfBoxDraw(me)
	local list, live = ns.CraftProfs()
	local frame = B.frame()
	local prof = picked(list)
	local n, y = 0, 0
	if not prof then
		if frame.chips then frame.chips.on = false end
		return 1, B.block(1, y, GREY .. "No crafting profession on this character yet.|r")
	end
	frame.profShown = prof
	local lv = live[prof]
	y = chips(list, live, prof, y)
	local cap = lv.max or 0
	y = ns.NextHeader(true, { name = prof, headPct = cap > 0 and math.floor((lv.rank or 0) / cap * 100) or 0,
		right = string.format("%d/%d", lv.rank or 0, cap) }, y) + 2
	local items, adv = stepsOf(prof, lv)
	ns.profSteps = items   -- (where the arrow points: ns.TabStep)
	local function line(text, tip, onClick, icon)
		n = n + 1
		y = B.block(n, y, text, nil, { row = true, tip = tip, onClick = onClick, icon = icon, maxLines = 4 })
	end
	local more = function() ns.ShowProfession(prof) end
	-- the next rank to train, unless the list says it itself (at your cap)
	local tl = adv and adv.trainer
	local first = items and items[2] and items[3] and (items[3].pill == "cap" or items[2].pill == "cap")
	if tl and not first then
		line(WHITE .. tl.text .. "|r", { "Your next rank", tl.tip }, tl.onClick, "Interface\\Icons\\INV_Misc_Book_11")
		y = y + 2
	end
	-- (its step in another city: the flight, crossing or hearth that starts the trip, over who it's to)
	local leg, legRow
	if ns.TabLeg then leg, legRow = ns.TabLeg() end
	local shown, left = 0, 0
	-- (at the end of the climb: the recipe that would carry it on, in words; no step for it)
	local pl = ns.ProfPlans(me)
	pl = pl and pl[prof]
	local stops = pl and pl.carry and (lv.rank or 0) >= (pl.to or 0) and ns.ClimbStop(pl) or nil
	for _, r in ipairs(items or {}) do
		if r.title then
			if shown >= MOST or (shown >= 2 and y > TALL) then
				left = left + 1
			else
				shown = shown + 1
				local num, title = r.title:match("^(%d+%.) (.*)$")
				local words = (num and (YELLOW .. num .. "|r ") or "") .. (r.dim and GREY or WHITE) .. (title or r.title) .. "|r"
				local note = r.note
				if r.groups and (r.value or r.click) then
					note = (r.value and ns.UI.Plain(r.value) ~= "" and ("About " .. r.value) or "")
					if r.click then note = note .. (note ~= "" and " · " or "") .. (r.pillStyle == "good" and "on the Buy tab" or "click: add to Buy tab") end
				end
				n = n + 1
				local pick = r.pick
				local under = not r.groups and r.sub and { GREY .. r.sub .. "|r" } or nil
				if leg and r == legRow and under then
					table.insert(under, 1, AMBER .. leg.special.title .. "|r" .. ((leg.special.sub or "") ~= "" and GREY .. " · " .. leg.special.sub .. "|r" or ""))
				end
				y = B.block(n, y, words, under, { tip = tipOf(r), maxLines = 3,
					onClick = pick and function() if ns.windowOpen then ns.ProfCoachSelect(pick) else more() end end or r.onClick or more })
				if r.groups then
					y = B.items(n, title or r.title, r.groups, note)
					if r.take or r.put then B.take(n, r.groups, r.put and "put" or "take") end
				end
			end
		elseif left == 0 and r.text and not r.quiet then
			line(r.text, { prof, ns.UI.Plain(r.text) }, more)
			y = y + 4
		elseif left == 0 and r.header and r.header:find("^Then") then
			line(GREY .. r.header .. (r.note and (": " .. r.note) or "") .. "|r", nil, more)
		end
	end
	if left > 0 then
		line(GREY .. string.format("+%d more %s|r", left, left == 1 and "step" or "steps"), { "The whole list", "Click: " .. prof .. "'s page." }, more)
	elseif shown == 0 then
		if adv and adv.title then
			line(WHITE .. adv.title .. "|r", { adv.title, adv.sub and ns.UI.Plain(adv.sub) or nil }, more)
			if adv.sub then line(GREY .. adv.sub .. "|r", nil, more) end
		elseif stops then
			line(GREY .. stops .. "|r", nil, more)
		elseif cap > 0 and (lv.rank or 0) >= cap or ns.HasCompanion and ns.HasCompanion() then
			line(GREY .. (cap > 0 and (lv.rank or 0) >= cap and "You're at your cap for now." or "No crafts to do for this one right now.") .. "|r", nil, more)
		else
			line(GREY .. (pl and "No crafts to do for this one right now." or ns.CraftPlanWords(prof)) .. "|r", nil, more)
		end
	end
	return n, y
end
]==])
