-- Details > Trophies, and the weekly card it shows again. Compiled when one is first opened (ns.LaterFile): 2026-12-27, the
-- memory budget
local _, core = ...
core.LaterFile("TrophyPage", "TrophyItems WeekRows WeekShow WeekShown", [==[
local _, ns = ...
local GOLD, WHITE, GREY = "|cffffd200", "|cffffffff", "|cff8d8b85"
local plain, sound = ns.UI.PlainShort, ns.FunSound
local WEEK = 7 * 86400
local WEEK_W, WEEK_PAD, WEEK_ROW = 380, 14, 18

-- Details > Trophies (2026-12-10, docs/ui-review-plan.md step 1: it was 31 rows of the same shape): the few numbers
-- at the top, the career with its bar, your personal bests as tiles, then every trophy as a grid of icons, lit once
-- earned (hover one for what it takes and when you earned it)
function ns.TrophyItems()
	local have, items = ns.Trophies(), {}
	local n = 0
	for _, t in ipairs(ns.TROPHIES) do if have[t.id] then n = n + 1 end end
	local career = ns.CareerRow()
	local found = 0
	for _ in pairs(type(ns.db and ns.db.hoard) == "table" and ns.db.hoard or {}) do found = found + 1 end
	items[#items + 1] = { lead = "Things to collect while you play, on all your characters.", tiles = {
		{ label = "Trophies", value = string.format("%d of %d", n, #ns.TROPHIES), tip = "Earned on any of your characters." },
		{ label = "Merchant career", value = career.rank or "", tip = career.tip },
		{ label = "Hoard", value = string.format("%d found", found), tip = "Rare world drops and recipes: Details > Hoard." },
	} }
	-- today's bounty and how you compare, with the ranking (the Gold page's until 2026-12-11, the cross-check: Gold and
	-- this page both ranked your gold an hour, and the tip said the bounty was here)
	local bounty = ns.BountyText and ns.BountyText()
	if bounty then
		items[#items + 1] = { title = "Today's bounty: " .. bounty:gsub("^Today's bounty: ", ""), sub = "A small gold challenge, new each day.",
			icon = "Interface\\Icons\\INV_Misc_Note_01" }
	end
	items[#items + 1] = ns.RankedRow()   -- (ranked seasons, 2026-12-09)
	local cmp = ns.CompareText and ns.CompareText()
	if cmp then
		items[#items + 1] = { title = cmp, sub = "How you compare this week, out in the world.", icon = "Interface\\Icons\\INV_Misc_Spyglass_02" }
	end
	items[#items + 1] = career   -- (merchant career, 2026-12-09)
	if career.progress then
		items[#items + 1] = { progress = career.progress, tip = career.tip }
	end
	local guildRow = ns.GuildRow and ns.GuildRow()   -- (guild goals, Guild.lua, 2026-12-10)
	if guildRow then items[#items + 1] = guildRow end
	-- (0.29.59: the week's line by a click, not only /gf brag; UI, not commands)
	items[#items + 1] = { title = "Share my week", sub = "Your week in one line: gold earned, sales, trophies and your streak",
		icon = "Interface\\Icons\\INV_Letter_15", click = "Click: copy it", onClick = function() ns.Brag() end }
	-- (the weekly card again, 2026-12-15: it shows once, at the first login after the reset. Whether last week had
	-- anything is what the login's look found, GoldfangDB.weekCard.had: the week's sums are counted on the click, not
	-- each time this page is drawn, which took the page from 0.3 to 7.6 ms)
	local wc = ns.db and ns.db.weekCard
	if wc and wc.had and wc.had == wc.shown then
		items[#items + 1] = { title = "Last week's card", sub = "Your last week on one card, made for a screenshot",
			icon = "Interface\\Icons\\INV_Misc_Coin_17", click = "Click: show it", onClick = function() ns.WeekShow() end }
	end
	local tiles = ns.BestTiles()
	if #tiles > 0 then
		items[#items + 1] = { header = "Personal bests", note = "on all your characters" }
		items[#items + 1] = { tiles = tiles }
	end
	items[#items + 1] = { header = "Trophies", note = string.format("%d of %d, on all your characters: hover one for what it takes", n, #ns.TROPHIES) }
	local grid = {}
	for _, t in ipairs(ns.TROPHIES) do
		local h = have[t.id]
		local when = h and ("Earned " .. (date and date("%d %b %Y", h.t) or "") ..
			(h.c and (", " .. h.c:match("^[^-]+"):gsub("%s+$", "")) or "")) or "Not earned yet"
		grid[#grid + 1] = { icon = t.icon, lit = h and true or false, tip = { t.title, t.what, when }, title = t.title }
	end
	items[#items + 1] = { grid = grid, size = 34 }
	return items
end

-- ---------------------------------------------------------------- the weekly card (Fun.lua has the week's sums)
local function span(secs)
	local m = math.floor((secs or 0) / 60 + 0.5)
	if m < 60 then return string.format("%d min", m) end
	return m % 60 == 0 and string.format("%d h", m / 60) or string.format("%d h %d min", math.floor(m / 60), m % 60)
end
local function oneIn(n)
	local s = tostring(math.floor(n)):reverse():gsub("(%d%d%d)", "%1,"):reverse()
	return "1 in " .. s:gsub("^,", "")
end
-- whole gold from 1g up, with commas ("1,240g"); under it silver and copper
local function wgold(c)
	c = c or 0
	if c < 10000 then return plain(c) end
	local s = tostring(math.floor(c / 10000 + 0.5)):reverse():gsub("(%d%d%d)", "%1,"):reverse()
	return (s:gsub("^,", "")) .. "g"
end
-- the card's rows { label, value } and its line to copy
function ns.WeekRows(x)
	local rows, bits = {}, {}
	if x.earned > 0 then
		rows[#rows + 1] = { "Earned out in the world", wgold(x.earned) }
		rows[#rows + 1] = { "   in coin and in loot", wgold(x.coin) .. " and " .. wgold(x.loot), dim = true }
		bits[#bits + 1] = "earned " .. wgold(x.earned) .. " out in the world"
	end
	if x.sales > 0 then
		rows[#rows + 1] = { "Auction house sales", string.format("%d for %s", x.sales, wgold(x.sold)) }
		bits[#bits + 1] = string.format("sold %d auction%s for %s", x.sales, x.sales == 1 and "" or "s", wgold(x.sold))
	end
	if x.best then
		rows[#rows + 1] = { "Best session", wgold(x.best.earned) .. " in " .. span(x.best.secs) }
		bits[#bits + 1] = "best session " .. wgold(x.best.earned)
	end
	if x.levels > 0 then
		rows[#rows + 1] = { "Levels gained", tostring(x.levels) }
		bits[#bits + 1] = string.format("%d level%s", x.levels, x.levels == 1 and "" or "s")
	end
	if x.plans > 0 then
		rows[#rows + 1] = { "Timed gold plans that paid", string.format("%d of %d", x.paid, x.plans) }
		bits[#bits + 1] = string.format("%d of %d gold plans paid", x.paid, x.plans)
	end
	local f = x.finds[1]
	if f then
		rows[#rows + 1] = { #x.finds == 1 and "Hoard find" or string.format("Hoard finds: %d, the rarest", #x.finds),
			string.format("%s (%s)", f.name, oneIn(f.odds)) }
		bits[#bits + 1] = string.format("found %s (%s)", f.name, oneIn(f.odds))
	end
	if #x.trophies > 0 then
		rows[#rows + 1] = { #x.trophies == 1 and "Trophy" or "Trophies", #x.trophies <= 2 and table.concat(x.trophies, ", ")
			or tostring(#x.trophies) }
		bits[#bits + 1] = string.format("%d troph%s", #x.trophies, #x.trophies == 1 and "y" or "ies")
	end
	local line = #bits > 0 and ("My week with Goldfang: " .. table.concat(bits, ", ") .. ". goldfang.gg") or nil
	return rows, line
end

local week
local function weekFrame()
	if week then return week end
	local UI = ns.UI
	local f = CreateFrame("Frame", "GoldfangWeekCard", UIParent, "BackdropTemplate")
	if UISpecialFrames then table.insert(UISpecialFrames, "GoldfangWeekCard") end
	f:SetSize(WEEK_W, 200)
	f:SetPoint("TOP", UIParent, "TOP", 0, -160)
	f:SetFrameStrata("DIALOG")
	f:SetMovable(true)
	f:SetClampedToScreen(true)
	f:EnableMouse(true)
	UI.Flat(f)
	f.bar = UI.TitleBar(f, "Goldfang", nil, true)
	local x = UI.TextButton(f, "x", function() f:Hide() end)
	x:SetPoint("TOPRIGHT", -2, -3)
	f.icon = f:CreateTexture(nil, "ARTWORK")
	f.icon:SetSize(40, 40)
	f.icon:SetPoint("TOPLEFT", WEEK_PAD, -(UI.TITLE_H + WEEK_PAD))
	f.icon:SetTexture(UI.Icon("Interface\\Icons\\INV_Misc_Coin_17"))
	f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
	f.title:SetPoint("TOPLEFT", f.icon, "TOPRIGHT", 10, -2)
	f.title:SetJustifyH("LEFT")
	f.dates = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	f.dates:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -4)
	f.dates:SetJustifyH("LEFT")
	f.rows = {}
	f.foot = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	f.foot:SetJustifyH("LEFT")
	f.close = UI.TextButton(f, "Close", function() f:Hide() end, "GameFontNormal")
	f.close:SetPoint("BOTTOMRIGHT", -8, 6)
	f.copy = UI.TextButton(f, "Copy line", function()
		if f.line and ns.CopyWindow then
			ns.CopyWindow("Copy line", "Press Ctrl+C to copy it, then paste it wherever you like (the Goldfang Discord " ..
				"has a channel for it). Print Screen saves the card as a picture.", f.line)
		end
	end, "GameFontNormal")
	f.copy:SetPoint("RIGHT", f.close, "LEFT", -6, 0)
	f:Hide()
	week = f
	return f
end

-- show the week that ended at the last weekly reset (or `x`, a WeekSummary); nil when it had nothing in it
function ns.WeekShow(x)
	if not x then
		local reset = ns.LastWeeklyReset()
		x = ns.WeekSummary(reset - WEEK, reset)
	end
	if not (x and x.any) then return nil end
	local f = weekFrame()
	local rows, line = ns.WeekRows(x)
	f.title:SetText(GOLD .. "Your week with Goldfang|r")
	f.dates:SetText(GREY .. date("%b %d", x.from) .. " to " .. date("%b %d", x.to - 1) ..
		(x.chars > 1 and string.format(", %d characters", x.chars) or "") .. "|r")
	local y = -(ns.UI.TITLE_H + WEEK_PAD + 40 + 12)
	for i, r in ipairs(rows) do
		local fr = f.rows[i]
		if not fr then
			fr = { l = f:CreateFontString(nil, "OVERLAY", "GameFontHighlight"), v = f:CreateFontString(nil, "OVERLAY", "GameFontNormal") }
			fr.l:SetJustifyH("LEFT")
			fr.v:SetJustifyH("RIGHT")
			f.rows[i] = fr
		end
		fr.l:ClearAllPoints()
		fr.l:SetPoint("TOPLEFT", WEEK_PAD, y)
		fr.v:ClearAllPoints()
		fr.v:SetPoint("TOPRIGHT", -WEEK_PAD, y)
		fr.l:SetText((r.dim and GREY or WHITE) .. r[1] .. "|r")
		fr.v:SetText((r.dim and GREY or GOLD) .. r[2] .. "|r")
		fr.l:Show(); fr.v:Show()
		y = y - WEEK_ROW
	end
	for i = #rows + 1, #f.rows do f.rows[i].l:Hide(); f.rows[i].v:Hide() end
	f.foot:ClearAllPoints()
	f.foot:SetPoint("TOPLEFT", WEEK_PAD, y - 8)
	f.foot:SetWidth(WEEK_W - WEEK_PAD * 2)
	f.foot:SetText(GREY .. "goldfang.gg  ·  Print Screen saves this card as a picture.|r")
	f.line, f.lines, f.rowsShown = line, rows, rows
	f.copy:SetShown(line ~= nil)
	f:SetHeight(-y + 8 + 14 + 34)
	f:Show()
	sound("coin")
	return f
end
function ns.WeekShown() return week ~= nil and week:IsShown() and week or nil end   -- (tests)
]==])
