-- The fun bits (2026-11-30, the owner: "I was thinking of trying to add something fun into the addon too"; picked "1, 2,
-- 3, 4"): a gold race with your party, gold trophies, a jackpot when you loot something worth a lot, and a daily
-- bounty with a streak. None of it does anything for you: it watches what you do and cheers. The race goes over the
-- game's own addon messages to your party (as party sync does); nothing else leaves the game.
local _, ns = ...
local known = ns.Known   -- (a game answer, or nil when it's secret: Core.lua)

local GOLD, WHITE, GREY = "|cffffd200", "|cffffffff", "|cff8d8b85"
local plain = ns.UI.PlainShort
local function setting(k) return not (ns.db and ns.db.settings[k] == false) end
local function me() return ns.CharKey and ns.CharKey() or "?" end
local function now() return time() end

-- ---------------------------------------------------------------- the toast
-- a small card at the top of the screen for a few seconds: a trophy, a bounty done, a jackpot (Settings > Display >
-- Trophies and jackpots turns them off; the chat line stays)
local TOAST_SECS, FADE_SECS = 4, 1
local toast
local function toastFrame()
	if toast then return toast end
	local f = CreateFrame("Frame", "GoldfangToast", UIParent)
	f:SetSize(330, 58)
	f:SetPoint("TOP", UIParent, "TOP", 0, -150)
	f:SetFrameStrata("HIGH")
	local bg = f:CreateTexture(nil, "BACKGROUND")
	bg:SetAllPoints()
	bg:SetColorTexture(0.06, 0.05, 0.04, 0.92)
	local edge = f:CreateTexture(nil, "BORDER")
	edge:SetPoint("TOPLEFT", 0, 0)
	edge:SetPoint("TOPRIGHT", 0, 0)
	edge:SetHeight(2)
	edge:SetColorTexture(0.85, 0.67, 0.27, 1)
	f.icon = f:CreateTexture(nil, "ARTWORK")
	f.icon:SetSize(38, 38)
	f.icon:SetPoint("LEFT", 10, 0)
	f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	f.title:SetPoint("TOPLEFT", f.icon, "TOPRIGHT", 10, -2)
	f.title:SetJustifyH("LEFT")
	f.text = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	f.text:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -4)
	f.text:SetWidth(260)
	f.text:SetJustifyH("LEFT")
	f.text:SetWordWrap(true)
	f:SetScript("OnUpdate", function(self, el)
		self.age = (self.age or 0) + (el or 0)
		if self.age > TOAST_SECS + FADE_SECS then
			self:Hide()
		elseif self.age > TOAST_SECS then
			self:SetAlpha(1 - (self.age - TOAST_SECS) / FADE_SECS)
		end
	end)
	f:Hide()
	toast = f
	return f
end

local function sound(kind)
	if not PlaySound then return end
	local S = SOUNDKIT or {}
	local id = kind == "coin" and (S.LOOT_WINDOW_COIN_SOUND or 120) or (S.IG_QUEST_LIST_COMPLETE or 878)
	pcall(PlaySound, id)
end

function ns.FunToast(title, text, icon, kind)
	if not setting("fun") then return end
	local f = toastFrame()
	f.icon:SetTexture(ns.UI.Icon(icon))
	f.title:SetText(GOLD .. (title or "") .. "|r")
	f.text:SetText(WHITE .. (text or "") .. "|r")
	f.age = 0
	f:SetAlpha(1)
	f:Show()
	sound(kind)
end

-- ---------------------------------------------------------------- the card that stays
-- for what's worth a screenshot (2026-12-15, the engagement review: a 1 in 5,000 Hoard find's toast was gone in four
-- seconds): a rare find, how a timed gold plan went. It stays until you close it (Close, x or Esc), and Copy line opens
-- a line to paste. `always`: shown with Settings > Display > Trophies and jackpots off too (a result, not a cheer)
local CARD_W, CARD_PAD = 340, 12
local card
local function cardFrame()
	if card then return card end
	local UI = ns.UI
	local f = CreateFrame("Frame", "GoldfangCard", UIParent, "BackdropTemplate")
	if UISpecialFrames then table.insert(UISpecialFrames, "GoldfangCard") end
	f:SetSize(CARD_W, 140)
	f:SetPoint("TOP", UIParent, "TOP", 0, -210)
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
	f.icon:SetPoint("TOPLEFT", CARD_PAD, -(UI.TITLE_H + CARD_PAD))
	f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	f.title:SetPoint("TOPLEFT", f.icon, "TOPRIGHT", 10, -2)
	f.title:SetWidth(CARD_W - 40 - CARD_PAD * 2 - 10)
	f.title:SetJustifyH("LEFT")
	f.title:SetWordWrap(true)
	f.text = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	f.text:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -6)
	f.text:SetWidth(CARD_W - 40 - CARD_PAD * 2 - 10)
	f.text:SetJustifyH("LEFT")
	f.text:SetWordWrap(true)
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
	card = f
	return f
end
local function height(fs)
	local ok, h = pcall(fs.GetStringHeight, fs)
	return (ok and type(h) == "number") and h or 14
end
function ns.FunCard(title, lines, icon, line, always)
	if not (always or setting("fun")) then return nil end
	local f = cardFrame()
	f.icon:SetTexture(ns.UI.Icon(icon))
	f.title:SetText(GOLD .. (title or "") .. "|r")
	f.text:SetText(WHITE .. table.concat(lines or {}, "\n") .. "|r")
	f.line, f.lines = line, lines
	f.copy:SetShown(line ~= nil)
	f:SetHeight(math.max(110, ns.UI.TITLE_H + CARD_PAD + height(f.title) + 6 + height(f.text) + 34))
	f:Show()
	sound("coin")
	return f
end
function ns.FunCardShown() return card ~= nil and card:IsShown() and card or nil end   -- (tests)

-- ---------------------------------------------------------------- the jackpot
-- a coin shower when you loot something worth JACKPOT_MIN or JACKPOT_LEVEL a level, whichever's more, on the AH or at a
-- vendor (Gold.lua's ns.OnLooted calls it)
local JACKPOT_MIN, JACKPOT_LEVEL = 10000, 1000   -- 1g, or 10s a level (6g at 60)
local COINS, SHOWER_SECS = 10, 1.6
local shower
local function coinShower()
	if not shower then
		shower = CreateFrame("Frame", "GoldfangCoinShower", UIParent)   -- (named: Speed.lua times it)
		shower:SetSize(300, 220)
		shower:SetPoint("TOP", UIParent, "TOP", 0, -120)
		shower:SetFrameStrata("HIGH")
		shower.coins = {}
		for i = 1, COINS do
			local c = shower:CreateTexture(nil, "ARTWORK")
			c:SetSize(20, 20)
			c:SetTexture("Interface\\Icons\\INV_Misc_Coin_01")
			shower.coins[i] = c
		end
		shower:SetScript("OnUpdate", function(self, el)
			self.age = (self.age or 0) + (el or 0)
			if self.age > SHOWER_SECS then self:Hide(); return end
			for i, c in ipairs(self.coins) do
				local x = ((i * 37) % 260) - 130
				local delay = (i % 5) * 0.12
				local t = math.max(0, self.age - delay)
				c:ClearAllPoints()
				c:SetPoint("TOP", self, "TOP", x, -t * t * 160)
				c:SetAlpha(math.max(0, 1 - t / SHOWER_SECS))
			end
		end)
	end
	shower.age = 0
	shower:Show()
end

function ns.JackpotWorth(level)
	return math.max(JACKPOT_MIN, (level or 1) * JACKPOT_LEVEL)
end

function ns.Jackpot(name, worth)
	if ns.BestOffer then ns.BestOffer("jackpot", worth or 0) end
	if ns.Print then ns.Print(string.format("Jackpot! %s, ~%s.", name or "something good", plain(worth))) end
	if setting("fun") then coinShower() end
	ns.FunToast("Jackpot!", string.format("%s, worth about %s", name or "Something good", plain(worth)),
		"Interface\\Icons\\INV_Misc_Coin_04", "coin")
	if ns.TrophyCheck then ns.TrophyCheck({ jackpot = true }) end
end

-- ---------------------------------------------------------------- trophies
-- account-wide, each once: GoldfangDB.trophies[id] = { t = when, c = who }. The checks run at login, as your gold
-- changes, after a session's earnings, and when a bounty, a race or a jackpot says so (ctx)
local function sold()
	local n = 0
	for _, o in ipairs(ns.db and ns.db.outcomes or {}) do if type(o) == "table" and o.r == "sold" then n = n + 1 end end
	return n
end
local function money() return GetMoney and GetMoney() or 0 end
local function sessionEarned()
	local e = ns.SessionEarned and ns.SessionEarned()
	return e or 0
end
ns.TROPHIES = {
	{ id = "pocket", title = "Pocket change", what = "Have 10g on one character", icon = "Interface\\Icons\\INV_Misc_Coin_03",
		check = function() return money() >= 100000 end },
	{ id = "hundred", title = "A hundred gold", what = "Have 100g on one character", icon = "Interface\\Icons\\INV_Misc_Coin_02",
		check = function() return money() >= 1000000 end },
	{ id = "thousand", title = "A thousand gold", what = "Have 1,000g on one character", icon = "Interface\\Icons\\INV_Misc_Coin_01",
		check = function() return money() >= 10000000 end },
	{ id = "mount", title = "Saddled up", what = "Have your next mount's money", icon = "Interface\\Icons\\Ability_Mount_RidingHorse",
		check = function()
			-- (gold in hand against the next mount's target: not MountProgress, which walks the route and the farms, and
			-- this runs after every loot; 2026-11-30 review)
			local level = UnitLevel and UnitLevel("player") or 1
			for _, m in ipairs(ns.MountTargets and ns.MountTargets() or {}) do
				if level < m.level or m.level == 60 then return money() >= m.gold end
			end
			return false
		end },
	{ id = "sale", title = "Open for business", what = "Sell something on the AH", icon = "Interface\\Icons\\INV_Misc_Bag_10",
		check = function() return sold() >= 1 end },
	{ id = "sales10", title = "Market regular", what = "Sell 10 auctions within two months", icon = "Interface\\Icons\\INV_Misc_Bag_10_Blue",
		check = function() return sold() >= 10 end },
	{ id = "sales100", title = "Market stall", what = "Sell 100 auctions within two months", icon = "Interface\\Icons\\INV_Misc_Bag_10_Green",
		check = function() return sold() >= 100 end },
	{ id = "flip", title = "Flipper", what = "Resell a flip at a profit", icon = "Interface\\Icons\\INV_Misc_Note_02",
		check = function()
			local fr = ns.data and ns.data.plan and ns.data.plan.flipResults
			return fr ~= nil and (fr.sold or 0) >= 1 and (fr.profit or 0) > 0
		end },
	{ id = "jackpot", title = "Jackpot", what = "Loot something worth a lot", icon = "Interface\\Icons\\INV_Misc_Coin_04",
		check = function(ctx) return ctx and ctx.jackpot end },
	{ id = "day1", title = "Good day out", what = "Earn 1g out in the world in one session", icon = "Interface\\Icons\\INV_Misc_Map_01",
		check = function() return sessionEarned() >= 10000 end },
	{ id = "day10", title = "Great day out", what = "Earn 10g out in the world in one session", icon = "Interface\\Icons\\INV_Misc_Map02",
		check = function() return sessionEarned() >= 100000 end },
	{ id = "bounty", title = "Bounty hunter", what = "Finish a daily bounty", icon = "Interface\\Icons\\INV_Misc_Note_01",
		check = function(ctx) return ctx and ctx.bounty ~= nil end },
	{ id = "streak7", title = "Seven for seven", what = "Finish the daily bounty seven days running", icon = "Interface\\Icons\\INV_Misc_Note_03",
		check = function(ctx) return ctx and (ctx.bounty or 0) >= 7 end },
	{ id = "race", title = "Gold rush", what = "Win a gold race with your party", icon = "Interface\\Icons\\INV_Misc_Horn_01",
		check = function(ctx) return ctx and ctx.raceWon end },
	-- (0.29.59, 2026-12-09, the owner: "yes do all of it": leveling, profession and personal-best trophies. `added`: new
	-- since the first trophies, so what a player had already done is theirs quietly, not a burst of cards)
	{ id = "lvl10", title = "On the road", what = "Reach level 10", icon = "Interface\\Icons\\INV_Misc_Map_01", added = true,
		check = function() return (UnitLevel and UnitLevel("player") or 1) >= 10 end },
	{ id = "lvl30", title = "Halfway there", what = "Reach level 30", icon = "Interface\\Icons\\INV_Misc_Map02", added = true,
		check = function() return (UnitLevel and UnitLevel("player") or 1) >= 30 end },
	{ id = "lvl60", title = "Sixty", what = "Reach level 60", icon = "Interface\\Icons\\INV_Misc_Head_Dragon_01", added = true,
		check = function() return (UnitLevel and UnitLevel("player") or 1) >= 60 end },
	{ id = "clean", title = "Not a scratch", what = "Gain a level from 20 on without dying", added = true,
		icon = "Interface\\Icons\\Spell_Holy_Renew", check = function(ctx) return ctx and ctx.cleanLevel end },
	{ id = "paidlevel", title = "Paid to level", what = "Earn 10g out in the world in one level", added = true,
		icon = "Interface\\Icons\\INV_Misc_Coin_05", check = function(ctx) return ctx and (ctx.levelEarned or 0) >= 100000 end },
	{ id = "prof150", title = "Journeyman", what = "Reach 150 in a profession", added = true,
		icon = "Interface\\Icons\\Trade_BlackSmithing", check = function() return ns.BestProfession() >= 150 end },
	{ id = "prof300", title = "Artisan", what = "Reach 300 in a profession", added = true,
		icon = "Interface\\Icons\\Trade_Engineering", check = function() return ns.BestProfession() >= 300 end },
	{ id = "best", title = "Better than ever", what = "Beat one of your personal bests", added = true,
		icon = "Interface\\Icons\\Ability_Warrior_BattleShout", check = function(ctx) return ctx and ctx.best end },
	-- (the Hoard, Hoard.lua, 2026-12-10)
	{ id = "hoard1", title = "Treasure hunter", what = "Find a treasure for the Hoard", added = true,
		icon = "Interface\\Icons\\INV_Misc_Book_09", check = function(ctx)
			return (ctx and ctx.hoard) or (ns.db and ns.db.hoard and next(ns.db.hoard) ~= nil) end },
	{ id = "guild", title = "All together", what = "Finish a weekly guild goal", added = true,
		icon = "Interface\\Icons\\INV_Shirt_GuildTabard_01", check = function(ctx) return ctx and ctx.guild end },
	{ id = "hoardset", title = "Hoarder", what = "Complete a set in the Hoard", added = true,
		icon = "Interface\\Icons\\INV_Misc_Bag_EnchantedRunecloth", check = function(ctx) return ctx and ctx.hoardSet end },
}

-- your highest profession rank (0 with none, or none readable)
function ns.BestProfession()
	local best = 0
	for _, p in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do
		if type(p.rank) == "number" and p.rank > best then best = p.rank end
	end
	return best
end

function ns.Trophies()
	ns.db.trophies = ns.db.trophies or {}
	return ns.db.trophies
end

function ns.TrophyCheck(ctx)
	if not ns.db then return end
	-- (the first check ever: what you'd already done is yours, quietly, with one line; no burst of cards)
	-- (its own flag: opening Details > Trophies first makes the table, 2026-11-30 review)
	local first = not ns.db.trophiesSeeded
	ns.db.trophiesSeeded = true
	-- (which trophies this account has been checked for: one added since is caught up quietly, like the first check.
	-- Before 0.29.59 there was no list: the first trophies were all checked already)
	if not ns.db.trophyIds then
		ns.db.trophyIds = {}
		for _, t in ipairs(ns.TROPHIES) do if not t.added then ns.db.trophyIds[t.id] = true end end
	end
	local known = ns.db.trophyIds
	local have, quiet = ns.Trophies(), 0
	for _, t in ipairs(ns.TROPHIES) do
		local catchUp = first or not known[t.id]
		known[t.id] = true
		if not have[t.id] then
			local ok, got = pcall(t.check, ctx)
			if ok and got then
				have[t.id] = { t = now(), c = me() }
				if catchUp then
					quiet = quiet + 1
				else
					if ns.Print then ns.Print(string.format("trophy: %s (%s%s).", t.title, t.what:sub(1, 1):lower(), t.what:sub(2))) end
					ns.FunToast("Trophy: " .. t.title, t.what, t.icon)
				end
			end
		end
	end
	if quiet > 0 and ns.Print then
		ns.Print(string.format("you've earned %d trophies already. Details > Trophies has them, and the ones to go.", quiet))
	end
end

-- Details > Trophies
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

-- ---------------------------------------------------------------- personal bests
-- your records, on all your characters (0.29.59, 2026-12-09, the owner: "yes do all of it"): the biggest sale, the
-- biggest jackpot, the best session and the best gold an hour. Beating one says so (chat, and a card) once a session a
-- kind; it keeps rising quietly after. The first of each, and what you'd done before 0.29.59, are noted quietly.
-- GoldfangDB.bests[kind] = { v = copper, t = when, c = who }
local BESTS = {
	{ kind = "sale", title = "Biggest sale", icon = "Interface\\Icons\\INV_Misc_Bag_10" },
	{ kind = "jackpot", title = "Biggest jackpot", icon = "Interface\\Icons\\INV_Misc_Coin_04" },
	{ kind = "session", title = "Best session", icon = "Interface\\Icons\\INV_Misc_Map_01" },
	{ kind = "hour", title = "Best gold an hour", icon = "Interface\\Icons\\INV_Misc_PocketWatch_01" },
}
local BEST_HOUR_AFTER = 1800   -- seconds into a session before its gold an hour counts (a lucky first minute isn't a rate)
local saidThisSession = {}

local function bests()
	ns.db.bests = ns.db.bests or {}
	return ns.db.bests
end
local function bestWords(kind, v) return kind == "hour" and (plain(v) .. " an hour") or plain(v) end

function ns.BestOffer(kind, v, quiet)
	if not ns.db or type(v) ~= "number" or v <= 0 then return false end
	local all = bests()
	local old = all[kind]
	if old and (old.v or 0) >= v then return false end
	all[kind] = { v = math.floor(v), t = now(), c = me() }
	if not old or quiet or saidThisSession[kind] then return true end
	saidThisSession[kind] = true
	local title, icon = kind, nil
	for _, b in ipairs(BESTS) do if b.kind == kind then title, icon = b.title, b.icon end end
	if ns.Print then
		ns.Print(string.format("personal best: %s, %s (was %s).", title:lower(), bestWords(kind, v), bestWords(kind, old.v)))
	end
	ns.FunToast("Personal best!", title .. ": " .. bestWords(kind, v), icon, "coin")
	if ns.TrophyCheck then ns.TrophyCheck({ best = true }) end
	return true
end

-- the sales since the last look, and this session (after money, mail and bags settle: Fun's OnUpdate)
function ns.BestCheck()
	if not ns.db then return end
	local from = ns.db.bestsSales
	local quiet, newest = from == nil, from or 0
	for _, o in ipairs(ns.db.outcomes or {}) do
		if type(o) == "table" and o.r == "sold" and (o.t or 0) > (from or -1) then
			if o.m then ns.BestOffer("sale", o.m, quiet) end
			if (o.t or 0) > newest then newest = o.t end
		end
	end
	ns.db.bestsSales = newest
	local s = ns.session
	if s and s.start and ns.SessionEarned then
		local total, _, _, perHour = ns.SessionEarned()
		if total then ns.BestOffer("session", total) end
		if perHour and now() - s.start >= BEST_HOUR_AFTER then ns.BestOffer("hour", perHour) end
	end
end

-- Details > Trophies: the records, above the trophies
function ns.BestItems()
	local out = {}
	if not ns.db then return out end
	local all = bests()
	if not next(all) then return out end
	out[#out + 1] = { header = "Personal bests", note = "on all your characters" }
	for _, b in ipairs(BESTS) do
		local r = all[b.kind]
		if r then
			local who = r.c and r.c:match("^[^-]+")
			out[#out + 1] = { title = b.title .. ": " .. bestWords(b.kind, r.v), icon = b.icon,
				sub = (date and date("%d %b %Y", r.t) or "") .. (who and (", " .. who:gsub("%s+$", "")) or "") }
		end
	end
	return out
end

-- your personal bests as tiles (the Trophies page): the record and when, on all your characters
function ns.BestTiles()
	local out = {}
	if not ns.db then return out end
	local all = bests()
	for _, b in ipairs(BESTS) do
		local r = all[b.kind]
		if r then
			local who = r.c and r.c:match("^[^-]+")
			out[#out + 1] = { label = b.title, value = bestWords(b.kind, r.v),
				tip = (date and date("%d %b %Y", r.t) or "") .. (who and (", " .. who:gsub("%s+$", "")) or "") }
		end
	end
	return out
end

-- ---------------------------------------------------------------- each level
-- a chat line as you level up (0.29.59): how long the level took, what it paid out in the world (coin, and loot at what
-- it sells for) and how often you died. Leveling trophies read it. GoldfangDB.levelLog[character] = { level, start,
-- coin, deaths, whole }: `whole` when it began at a level up (not part-way, at install or after leveling elsewhere)
local function levelLog()
	ns.db.levelLog = ns.db.levelLog or {}
	local lvl = UnitLevel and UnitLevel("player") or 1
	local l = ns.db.levelLog[me()]
	-- (one level up on: the level-up's own event rolls it over. Money from the hand-in that levels you can come first)
	if not l or (l.level ~= lvl and l.level + 1 ~= lvl) then
		l = { level = lvl, start = now(), coin = 0, deaths = 0 }
		ns.db.levelLog[me()] = l
	end
	return l
end
function ns.LevelCoin(delta)
	if ns.db and type(delta) == "number" and delta > 0 then
		local l = levelLog()
		l.coin = (l.coin or 0) + delta
	end
end
function ns.LevelDied()
	if ns.db then
		local l = levelLog()
		l.deaths = (l.deaths or 0) + 1
	end
end
-- at the level-up's event: the level just done (nil when Goldfang didn't see all of it), and a new one begun
function ns.LevelUp(newLevel)
	if not ns.db then return nil end
	local was = type(newLevel) == "number" and newLevel - 1 or nil
	local l = levelLog()
	was = was or l.level
	ns.db.levelLog[me()] = { level = was + 1, start = now(), coin = 0, deaths = 0, whole = true }
	-- (each level up's time, for the weekly card's levels: GoldfangDB.levelsUp = { {t, c, l}, ... }, the newest LEVELS_KEPT)
	ns.db.levelsUp = ns.db.levelsUp or {}
	table.insert(ns.db.levelsUp, { t = now(), c = me(), l = was + 1 })
	while #ns.db.levelsUp > 120 do table.remove(ns.db.levelsUp, 1) end
	if l.level ~= was then return nil end
	l.stop = now()
	return l
end
-- against your own usual (2026-12-15, the engagement review: players judge a guide on wasted time, and nobody has
-- measured ordinary players, so you're compared only with yourself): your other whole levels in the same ten, each
-- scaled by the XP its level takes (Pace.lua's ns.LevelUsual). Within USUAL_NEAR of it is "about your usual"; quicker
-- than any of them for its XP is your quickest pace there yet, with a card
local USUAL_NEAR = 0.1
local function usualWords(lvl, took)
	local usual, from, to, best = nil, nil, nil, nil
	if ns.LevelUsual then usual, from, to, best = ns.LevelUsual(lvl) end
	if not (usual and took and ns.HoursMinutes) then return "", nil end
	local band = string.format("at levels %d to %d", from, to)
	local words
	if took < usual * (1 - USUAL_NEAR) then
		words = string.format(", faster than your usual %s %s", ns.HoursMinutes(usual), band)
	elseif took > usual * (1 + USUAL_NEAR) then
		words = string.format(" (your usual %s is %s)", band, ns.HoursMinutes(usual))
	else
		words = string.format(", about your usual %s", band)
	end
	local need = ns.XP_TO_NEXT and ns.XP_TO_NEXT[lvl]
	local quickest = best and need and took / need < best and band or nil
	return words, quickest
end
function ns.LevelSay(l)
	if not (l and ns.db) then return end
	local loot = ns.LootEarned and ns.LootEarned(me(), l.start, l.stop) or 0
	local earned = (l.coin or 0) + (loot or 0)
	local took, whole = nil, nil
	if ns.LevelTime then took, whole = ns.LevelTime(l.level) end
	local deaths = l.deaths or 0
	local quickest = nil
	if l.whole and ns.Print then
		local vs = ""
		if whole then vs, quickest = usualWords(l.level, took) end
		ns.Print(string.format("level %d done%s%s: %s out in the world, %s.%s", l.level,
			took and ns.HoursMinutes and (" in " .. ns.HoursMinutes(took)) or "", vs, plain(earned),
			deaths == 0 and "no deaths" or deaths == 1 and "1 death" or (deaths .. " deaths"),
			quickest and (" Your quickest pace " .. quickest .. " yet.") or ""))
		if quickest then
			ns.FunToast("Personal best!", string.format("Quickest pace %s: level %d in %s", quickest, l.level,
				ns.HoursMinutes(took)), "Interface\\Icons\\Ability_Rogue_Sprint", "coin")
		end
	end
	if ns.TrophyCheck then
		ns.TrophyCheck({ cleanLevel = l.whole and deaths == 0 and l.level >= 20, levelEarned = l.whole and earned or 0,
			best = quickest ~= nil or nil })
	end
end

-- ---------------------------------------------------------------- ranked
-- your ranked season (2026-12-09, server/ranked.py; the companion's plan.ranked): each day you play half an hour or more
-- out in the world is a match against your level band. A row on Details > Trophies, and at login what changed since
-- you last looked: a match's Fang Points, placement done, a new division. GoldfangDB.rankSeen[character] = { season,
-- day, label, fp }
local RANK_ICON = "Interface\\Icons\\INV_Misc_Head_Dragon_01"
local LADDER_URL = "https://goldfang.gg/leaderboard.html#ranked"

-- a crowd to compare with (2026-12-18, the owner: "hide social features", the improvement plan's decision 1: a ladder,
-- a ranking or a guild goal of one says nobody uses Goldfang). Shown once there is one: this week's spread has
-- CROWD_MIN players at a level band of yours, or another Goldfang player is in your guild's goal or your party's race;
-- or you've asked for them (Settings > Fun and friends). Counting carries on meanwhile, a preseason
local CROWD_MIN = 10
function ns.SocialCrowd()
	local s = ns.db and ns.db.settings
	if s and s.socialAlways then return true end
	local c = ns.data and ns.data.plan and ns.data.plan.compare
	for _, m in pairs(type(c) == "table" and c or {}) do
		if type(m) == "table" and (tonumber(m.players) or 0) >= CROWD_MIN then return true end
	end
	local g = ns.GuildProgress and ns.GuildProgress()
	if g and (g.members or 0) >= 2 then return true end
	if ns.RaceStandings and #ns.RaceStandings() >= 2 then return true end
	return false
end

function ns.RankedMine()
	local r = ns.data and ns.data.plan and ns.data.plan.ranked
	local mine = type(r) == "table" and ns.PlayerName and r[ns.PlayerName()]
	return type(mine) == "table" and mine or nil
end

local function rankWords(m)
	if m.label then return string.format("%s, %d pts", m.label, m.lp or 0) end
	return string.format("placement %d of %d", m.placement or 0, m.of or 5)
end

function ns.RankedNews()
	local m = ns.RankedMine()
	if not (m and ns.db) or not ns.SocialCrowd() then return end
	ns.db.rankSeen = ns.db.rankSeen or {}
	local key, last = me(), type(m.last) == "table" and m.last or {}
	local seen = ns.db.rankSeen[key]
	ns.db.rankSeen[key] = { season = m.season, day = last.day, label = m.label, fp = m.fp }
	if not seen or seen.season ~= m.season or not last.day or seen.day == last.day then return end
	if m.label and not seen.label then
		if ns.Print then ns.Print(string.format("ranked: placed in %s.", m.label)) end
		ns.FunToast("Placed: " .. m.label, (m.season or "Ranked") .. ": your first five matches are done", RANK_ICON)
	elseif m.label then
		local d = tonumber(last.delta) or 0
		if ns.Print then
			ns.Print(string.format("ranked match: %s%d Fang Points (%s).", d >= 0 and "+" or "", d, rankWords(m)))
		end
		if seen.label ~= m.label and (m.fp or 0) > (seen.fp or 0) then
			ns.FunToast("Ranked: " .. m.label, "Up a division. Keep it going.", RANK_ICON)
		end
	elseif ns.Print then
		ns.Print(string.format("ranked: %s played.", rankWords(m)))
	end
end

-- Details > Trophies' ranked row: your standing, else how to start
function ns.RankedRow()
	if not ns.SocialCrowd() then return nil end   -- (a preseason, till there's a crowd: SocialCrowd)
	local m = ns.RankedMine()
	local open = function()
		if ns.CopyWindow then ns.CopyWindow("Ranked ladder", "Press Ctrl+C to copy the link, then open it in your browser.", LADDER_URL) end
	end
	if m then
		local last = type(m.last) == "table" and m.last or {}
		local bits = { m.season or "Ranked", string.format("%d matches, %d won", m.matches or 0, m.wins or 0) }
		if m.label and last.delta then bits[#bits + 1] = string.format("last %s%d", last.delta >= 0 and "+" or "", last.delta) end
		return { title = "Ranked: " .. rankWords(m), sub = table.concat(bits, " · "), icon = RANK_ICON,
			click = "Click: the ladder on goldfang.gg", onClick = open,
			tip = "Each day you play half an hour or more out in the world is a match: your gold an hour against your level band's. The top half wins Fang Points; 100 is a division." }
	end
	local b = ns.Board and ns.Board()
	-- (on, but no companion to send the matches: said so, with where to get it, not "coming" forever. 2026-12-15, the
	-- addon-only review)
	if b and b.on and not (ns.HasCompanion and ns.HasCompanion()) and ns.CompanionLink then
		return { title = "Ranked: your matches need the Goldfang companion", icon = RANK_ICON, dim = true,
			sub = "The companion sends each day's play to the ladder. Without it no match is played.",
			click = "Click: where to get the companion", onClick = ns.CompanionLink }
	end
	if b and b.on then
		return { title = "Ranked: your first match is coming", icon = RANK_ICON, dim = true,
			sub = "Play half an hour or more out in the world; the companion sends it, and the day's match shows the day after",
			click = "Click: the ladder on goldfang.gg", onClick = open }
	end
	-- (whole sentences, and that the companion sends the matches, for a player without it: 2026-12-13)
	return { title = "Ranked seasons", icon = RANK_ICON, dim = true,
		sub = "Put this character on the goldfang.gg leaderboard to play. Each day you spend out in the world is a match" ..
			((ns.HasCompanion and ns.HasCompanion()) and "." or ", and the Goldfang companion sends it to the site."),
		click = "Click: the leaderboard setting", onClick = function() if ns.ShowSettings then ns.ShowSettings("fun") end end }
end

-- ---------------------------------------------------------------- the daily bounty
-- one small challenge a day per character, from what you do (2026-11-30): post things on the AH, sell some, gather,
-- or earn some coin out in the world. Which one is picked by the day, from the ones that fit you; finishing it on
-- consecutive days is a streak. GoldfangDB.bounty[character] = { day, kind, target, done, streak, last }
local function today() return date and date("%Y-%m-%d", now()) or "?" end
local function dayStart()
	local t = date and date("*t", now()) or nil
	if not t then return now() - 86400 end
	return time({ year = t.year, month = t.month, day = t.day, hour = 0, min = 0, sec = 0 })
end
local GATHER = { Mining = true, Herbalism = true, Skinning = true }
local function gathers()
	for _, p in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do if GATHER[p.name] then return true end end
	return false
end
local function level() return UnitLevel and UnitLevel("player") or 1 end

local KINDS = {
	post = { fits = function()
			local _, v = 0, 0
			if ns.BagsForAH then _, v = ns.BagsForAH() end
			return (v or 0) > 0
		end, target = function() return 3 end,
		words = function(n) return string.format("Post %d things on the AH", n) end,
		progress = function()
			local n, from = 0, dayStart()
			for _, a in pairs(ns.db.auctions and ns.db.auctions[me()] or {}) do
				if type(a) == "table" and (a.posted or 0) >= from then n = n + 1 end
			end
			return n
		end },
	sell = { fits = function() return sold() >= 1 end, target = function() return 3 end,
		words = function(n) return string.format("Sell %d auctions", n) end,
		progress = function()
			local n, from = 0, dayStart()
			for _, o in ipairs(ns.db.outcomes or {}) do
				if type(o) == "table" and o.r == "sold" and (o.t or 0) >= from then n = n + 1 end
			end
			return n
		end },
	gather = { fits = function() return gathers() and ns.data and type(ns.data.gathered) == "table" and next(ns.data.gathered) ~= nil end,
		target = function() return 20 end,
		words = function(n) return string.format("Gather %d times", n) end,
		progress = function()
			local n, from = 0, dayStart()
			for _, g in ipairs(ns.db.gathered or {}) do
				if type(g) == "table" and (g.t or 0) >= from and g.char == me() then n = n + 1 end
			end
			return n
		end },
	earn = { fits = function() return true end, target = function() return math.max(2000, level() * 500) end,
		words = function(n) return string.format("Earn %s out in the world", plain(n)) end,
		progress = function()
			local n, from = 0, dayStart()
			for _, s in ipairs(ns.db.sessions or {}) do
				if type(s) == "table" and s.char == me() and (s.start or 0) >= from and s ~= ns.session then
					n = n + math.max(0, s.fieldMoney or 0)
				end
			end
			-- (this session: all of it when it began today, else what it's earned since the day's bounty began; 2026-11-30
			-- review, a session past midnight counted nothing for the new day)
			local s = ns.session
			if s then
				local b = ns.db.bounty and ns.db.bounty[me()]
				if (s.start or 0) >= from then n = n + math.max(0, s.fieldMoney or 0)
				elseif b and b.money0 then n = n + math.max(0, (s.fieldMoney or 0) - b.money0) end
			end
			return n
		end },
	-- (2026-12-15, the engagement review: a bounty any character can finish that ties to "Did the hour pay?", Gold.lua's
	-- timed plan. Only where the plan has something that pays by the hour)
	hour = { fits = function()
			local ok, p = pcall(ns.HourPlan, 60)
			for _, s in ipairs(ok and p and p.steps or {}) do if s.gph then return true end end
			return false
		end, target = function() return 1 end,
		words = function() return "Finish a timed gold plan from the Gold page" end,
		progress = function()
			local n, from = 0, dayStart()
			for _, x in ipairs(ns.db.hourRuns or {}) do
				if type(x) == "table" and x.c == me() and (x.t or 0) + (x.secs or 0) >= from then n = n + 1 end
			end
			return n
		end },
}
local ORDER = { "post", "sell", "gather", "earn", "hour" }

local function hash(s)
	local h = 0
	for i = 1, #s do h = (h * 31 + s:byte(i)) % 1000003 end
	return h
end

function ns.Bounty()
	if not (ns.db and setting("bounty")) then return nil end
	if ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName()) then return nil end
	ns.db.bounty = ns.db.bounty or {}
	local b = ns.db.bounty[me()]
	local day = today()
	if not b or b.day ~= day then
		local fit = {}
		for _, k in ipairs(ORDER) do
			local ok, yes = pcall(KINDS[k].fits)
			if ok and yes then fit[#fit + 1] = k end
		end
		local kind = fit[hash(day .. me()) % #fit + 1]
		local prev = b or {}
		local yesterday = date and date("%Y-%m-%d", now() - 86400) or "?"
		-- (a streak broken by a missed day shows 0, not the old count; 2026-11-30 review)
		b = { day = day, kind = kind, target = KINDS[kind].target(), done = false,
			streak = (prev.last == yesterday or prev.last == day) and (prev.streak or 0) or 0, last = prev.last,
			money0 = ns.session and (ns.session.fieldMoney or 0) or 0 }
		ns.db.bounty[me()] = b
	end
	return b
end

function ns.BountyProgress()
	local b = ns.Bounty()
	if not b then return nil end
	local ok, n = pcall(KINDS[b.kind].progress)
	return b, ok and n or 0
end

function ns.BountyText()
	local b, n = ns.BountyProgress()
	if not b then return nil end
	local streak = (b.streak or 0) > 1 and string.format(" · streak %d days", b.streak) or ""
	if b.done then   -- ("Done: earn 1g 10s out in the world", 2026-12-07, the text audit)
		local w = KINDS[b.kind].words(b.target)
		return string.format("Today's bounty: Done: %s%s", w:sub(1, 1):lower() .. w:sub(2), streak)
	end
	local shown = b.kind == "earn" and string.format("%s of %s", plain(math.min(n, b.target)), plain(b.target))
		or string.format("%d/%d", math.min(n, b.target), b.target)
	return string.format("Today's bounty: %s (%s)%s", KINDS[b.kind].words(b.target), shown, streak)
end

-- the bounty as a row in the guide box (2026-12-15, the engagement review: a streak said only in a login chat line breaks
-- without you noticing): the Gold tab always, Leveling while it isn't done and there's room (Tracker.lua). Worked out
-- every BOUNTY_KEEP seconds: the box redraws every few
local BOUNTY_KEEP, bountyAt, bountyKept = 10, -1000, nil
function ns.BountyRow()
	local t = GetTime and GetTime() or 0
	if t - bountyAt < BOUNTY_KEEP then return bountyKept end
	bountyAt, bountyKept = t, nil
	local b = ns.Bounty()
	local text = b and ns.BountyText()
	if text then
		bountyKept = { text = text, done = b.done == true, tip = { "Today's bounty",
			"A small gold challenge each day that fits what this character does. Finishing it on days in a row builds a streak.",
			"You can turn it off in " .. (ns.SettingPath and ns.SettingPath("fun", "Daily bounty") or "Settings") .. "." },
			onClick = b.kind == "hour" and function() if ns.ShowDetails then ns.ShowDetails("gold") end end or nil }
	end
	return bountyKept
end
function ns.BountyRowReset() bountyAt = -1000 end   -- (tests)

function ns.BountyCheck()
	local b, n = ns.BountyProgress()
	if not b or b.done or n < b.target then return end
	b.done = true
	local yesterday = date and date("%Y-%m-%d", now() - 86400) or "?"
	b.streak = (b.last == yesterday) and (b.streak or 0) + 1 or 1
	b.last = b.day
	if ns.Print then
		ns.Print(string.format("bounty done: %s.%s", KINDS[b.kind].words(b.target),
			b.streak > 1 and string.format(" Streak: %d days.", b.streak) or ""))
	end
	bountyAt = -1000   -- (the row says so now)
	ns.FunToast("Bounty done!", KINDS[b.kind].words(b.target) .. (b.streak > 1 and string.format(" · %d days running", b.streak) or ""),
		"Interface\\Icons\\INV_Misc_Note_01")
	ns.TrophyCheck({ bounty = b.streak })
end

-- ---------------------------------------------------------------- the gold race
-- in a party, each Goldfang sends what its session has earned out in the world (coin and loot at what it sells for,
-- ns.SessionEarned) every RACE_SEND seconds over the party's addon messages, "R1|<copper>|<seconds played>", and shows
-- the standings in the Next box. When the party breaks up after RACE_MIN of racing, chat says who won. Settings >
-- Fun and friends > Gold race in a party
local PREFIX = "Goldfang"
local RACE_SEND, RACE_STALE, RACE_MIN = 60, 300, 600
-- (what a racer can plausibly have earned, 2026-12-20, the security review's L5: an edited copy sent "R1|999999999|60"
-- and won. Their first number at most RACE_RATE an hour of the session they say they've played, up to RACE_FIRST, and
-- after that it rises at most RACE_RATE an hour of real time since we first heard them; RACE_SPARE for a lucky drop)
local RACE_RATE, RACE_FIRST, RACE_SPARE = 4000000, 4 * 3600, 1000000   -- (400g an hour, 4 hours, 100g)
local racers, raceSince, lastSent = {}, nil, 0
pcall(function() if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then C_ChatInfo.RegisterAddonMessagePrefix(PREFIX) end end)

local grouped = ns.Grouped
local inGroup = ns.InGroup   -- (a raid too: the race pauses, it doesn't end)
local short = ns.ShortName   -- (Core.lua)

function ns.RaceSend(force)
	if not (setting("goldRace") and grouped()) then return end
	local t = GetTime and GetTime() or now()
	if not force and t - lastSent < RACE_SEND then return end
	lastSent = t
	local send = C_ChatInfo and C_ChatInfo.SendAddonMessage
	local secs = ns.session and ns.session.start and (now() - ns.session.start) or 0
	if send then pcall(send, PREFIX, string.format("R1|%d|%d", math.floor(sessionEarned()), secs), "PARTY") end
end

function ns.RaceReceive(prefix, msg, channel, sender)
	if prefix ~= PREFIX or channel ~= "PARTY" or type(msg) ~= "string" or #msg > 40 then return end
	if not setting("goldRace") then return end   -- (off: nothing taken in either, as Party sync; 2026-12-08)
	local earned, secs = msg:match("^R1|(%d+)|(%d+)$")
	if not earned then return end
	local who = short(sender)
	-- (the sender's shape, never the name, for /gf check: a play test shows how Forever writes it; 2026-11-30)
	local seen = ns.raceSeen or { n = 0, own = 0 }
	ns.raceSeen = seen
	seen.n = seen.n + 1
	if type(sender) == "string" then seen.realm, seen.space = sender:find("-", 1, true) ~= nil, sender:find(" ", 1, true) ~= nil end
	-- (your own messages come back: Forever's names have surnames, ns.IsMe; 2026-11-30 review)
	local own = ns.IsMe(who)
	if own then seen.own = seen.own + 1 end
	if not who or own then return end
	earned, secs = tonumber(earned), tonumber(secs)
	local was = racers[who]
	local first = was and was.first or math.min(earned, RACE_RATE * math.min(secs, RACE_FIRST) / 3600 + RACE_SPARE)
	local since = was and was.since or now()
	local most = first + RACE_RATE * (now() - since) / 3600 + RACE_SPARE
	racers[who] = { earned = math.floor(math.min(earned, most, 1e9)), secs = secs, at = now(), first = first, since = since }
	raceSince = raceSince or now()
end

local function standings()
	local list = { { who = "You", earned = sessionEarned(), you = true } }
	for who, r in pairs(racers) do
		if now() - r.at <= RACE_STALE then list[#list + 1] = { who = who, earned = r.earned, secs = r.secs } end
	end
	table.sort(list, function(a, b) return a.earned > b.earned end)
	return list
end
ns.RaceStandings = standings   -- (tests)

-- the Next box's row: "Race: You +3g 20s · Bran +2g 85s", or nil out of a race
function ns.RaceLine()
	if not (setting("goldRace") and grouped()) then return nil end
	local list = standings()
	if #list < 2 then return nil end
	local bits, tip = {}, { "Gold race", "What each of you has earned out in the world this session (coin and loot)" }
	for i, r in ipairs(list) do
		bits[#bits + 1] = (i == 1 and GOLD or WHITE) .. r.who .. " +" .. plain(r.earned) .. "|r"
		tip[#tip + 1] = string.format("%d. %s +%s", i, r.who, plain(r.earned))
	end
	return GREY .. "Race: |r" .. table.concat(bits, GREY .. " · |r"), tip
end

local function raceOver()
	if not raceSince or now() - raceSince < RACE_MIN then racers, raceSince = {}, nil; return end
	local list = {}
	for _, r in ipairs(standings()) do list[#list + 1] = r end
	racers, raceSince = {}, nil
	if #list < 2 or not ns.Print then return end
	local first = list[1]
	local others = {}
	for i = 2, #list do others[#others + 1] = list[i].who .. " +" .. plain(list[i].earned) end
	if first.you then
		ns.Print(string.format("gold race over: you won with +%s (%s).", plain(first.earned), table.concat(others, ", ")))
		ns.TrophyCheck({ raceWon = true })
	else
		ns.Print(string.format("gold race over: %s won with +%s (you +%s).", first.who, plain(first.earned),
			plain(sessionEarned())))
	end
end
ns.RaceOver = raceOver   -- (tests)

-- ---------------------------------------------------------------- when
local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_ENTERING_WORLD", "PLAYER_MONEY", "CHAT_MSG_ADDON", "GROUP_ROSTER_UPDATE", "MAIL_CLOSED",
	"BAG_UPDATE_DELAYED", "PLAYER_LEVEL_UP", "PLAYER_DEAD" }) do
	pcall(f.RegisterEvent, f, e)
end
local checkDue, rosterDue, titleDue, weekDue = nil, nil, nil, nil
f:SetScript("OnEvent", function(_, event, a1, a2, a3, a4)
	if not ns.db then return end
	if event == "CHAT_MSG_ADDON" then
		if type(a2) == "string" and a2:sub(1, 3) == "T1|" then return ns.TitleReceive(a1, a2, a3, a4) end
		return ns.RaceReceive(a1, a2, a3, a4)
	end
	if event == "PLAYER_DEAD" then return ns.LevelDied() end
	if event == "PLAYER_LEVEL_UP" then
		-- (a moment later: Pace.lua's split for the level you've left is written on the same event)
		local done = ns.LevelUp(a1)
		if C_Timer and C_Timer.After then C_Timer.After(1, function() ns.LevelSay(done) end) else ns.LevelSay(done) end
		return
	end
	if event == "GROUP_ROSTER_UPDATE" then
		-- (out of any group: the race is over; a raid pauses it. And one send a few seconds after the changes settle:
		-- the event fires often, and the prefix is shared with party sync; 2026-11-30 review)
		if not inGroup() then raceOver() elseif grouped() then rosterDue = (GetTime and GetTime() or 0) + 3 end
		if grouped() then titleDue = (GetTime and GetTime() or 0) + 4 end
		return
	end
	if event == "PLAYER_ENTERING_WORLD" then
		if a1 or a2 then weekDue = (GetTime and GetTime() or 0) + 12 end   -- (the weekly card, after the login's lines)
		if (a1 or a2) and C_Timer and C_Timer.After then
			C_Timer.After(10, function()
				pcall(ns.RankedNews)
				pcall(ns.TrophyCheck)
				local s = setting("bounty") and ns.BountyText and ns.BountyText()
				if s and ns.Print then ns.Print(s .. ".") end
			end)
		end
		return
	end
	checkDue = checkDue or ((GetTime and GetTime() or 0) + 3)   -- (money, mail, bags: checked a moment later, once)
end)
f:SetScript("OnUpdate", function()
	local t = GetTime and GetTime() or 0
	if ns.db and ns.db.hourRun and ns.HourTick then ns.HourTick() end   -- (a timed gold plan's time up: Gold.lua)
	if ns.db and (not ns.db.career or ns.db.career.lootAt) and ns.CareerIdle() then pcall(ns.CareerStep) end
	if weekDue and t >= weekDue then
		local ok, r = pcall(ns.WeekCheck)
		weekDue = (ok and r == false) and t + 15 or nil   -- (the welcome or What's new is up, or combat: a moment later)
	end
	if titleDue and t >= titleDue then
		titleDue = nil
		pcall(ns.TitleSend, true)
	end
	if checkDue and t >= checkDue then
		checkDue = nil
		pcall(ns.CareerCheck)
		pcall(ns.BestCheck)
		pcall(ns.TrophyCheck)
		pcall(ns.BountyCheck)
	end
	if rosterDue and t >= rosterDue then
		rosterDue = nil
		ns.RaceSend(true)
	elseif grouped() then
		ns.RaceSend()
	end
end)


-- ---------------------------------------------------------------- merchant career
-- a lifetime rank for your account (2026-12-09, docs/fun-design.md: the owner chose all four "bigger" ideas): everything
-- earned out in the world (coin, and loot at what it sells for) and on the AH (each sale's money), never reset.
-- GoldfangDB.career = { earned, sales, counted = { [session] = what of it is counted }, rank }. The first look counts
-- what the saved sessions, loot and sales already hold, quietly
ns.CAREER = {
	{ title = "Peddler", at = 0 },
	{ title = "Hawker", at = 1000000 },          -- 100g
	{ title = "Trader", at = 4000000 },          -- 400g
	{ title = "Merchant", at = 15000000 },       -- 1,500g
	{ title = "Broker", at = 40000000 },         -- 4,000g
	{ title = "Magnate", at = 100000000 },       -- 10,000g
	{ title = "Trade Prince", at = 250000000 },  -- 25,000g
}
local CAREER_ICON = "Interface\\Icons\\INV_Misc_Coin_05"

local function sessionKey(s) return s and s.start and (tostring(s.char or "?") .. "@" .. tostring(s.start)) or nil end

-- (the loot log's worth is counted CAREER_STEP rows a frame, not in one go: the whole log at once was ~10 ms the first
-- time Details > Trophies opened, the speed check on 0.29.61. Until it's done the total leaves the older loot out, and
-- no rank card shows. c.lootAt: the next row; nil when done. This session's loot is its counter's, not the log's)
local CAREER_STEP = 100

-- standing still out of a fight: when the history's count runs (the 0.29.61 speed check: even sliced, it added to a
-- walk's work). nil from the game (a secret speed) is "not now"
local function idle()
	if ns.InCombat and ns.InCombat() then return false end
	if not GetUnitSpeed then return false end
	local ok, s = pcall(GetUnitSpeed, "player")
	if not ok or type(s) ~= "number" or (issecretvalue and issecretvalue(s)) then return false end
	return s == 0
end
ns.CareerIdle = idle

local function career()
	if ns.db.career then return ns.db.career end
	local c = { earned = 0, sales = 0, counted = {}, lootAt = 1, lootBefore = ns.session and ns.session.start or time() }
	for _, s in ipairs(ns.db.sessions or {}) do
		if type(s) == "table" and s ~= ns.session then c.earned = c.earned + math.max(0, s.fieldMoney or 0) end
	end
	c.salesTo = 0
	for _, o in ipairs(ns.db.outcomes or {}) do
		if type(o) == "table" and o.r == "sold" then
			c.sales = c.sales + (o.m or 0)
			if (o.t or 0) > c.salesTo then c.salesTo = o.t end
		end
	end
	-- (this session: counted by its own counter from nothing, coin and loot alike: CareerCheck)
	local k = sessionKey(ns.session)
	if k then c.counted[k] = 0 end
	c.earned, c.sales = math.floor(c.earned), math.floor(c.sales)
	ns.db.career = c
	return c
end

-- this session's new earnings (coin and loot) onto the career, each once
local function countSession(c)
	local k = sessionKey(ns.session)
	if k and ns.SessionEarned then
		local total = ns.SessionEarned() or 0
		local was = c.counted[k] or 0
		if total > was then c.earned, c.counted[k] = c.earned + math.floor(total - was), total end
	end
end

-- a slice of the loot log's worth (Fun's OnUpdate, each frame till done): true while there's more
function ns.CareerStep()
	if not ns.db then return false end
	local c = career()
	if not c.lootAt then return false end
	local log = ns.db.loot or {}
	local stop = math.min(#log, c.lootAt + CAREER_STEP - 1)
	for i = c.lootAt, stop do
		local row = log[i]
		local t = ns.RowTime and ns.RowTime(row) or 0
		if t < c.lootBefore then
			local l = ns.LootRow and ns.LootRow(row)
			if l then
				for id, q in pairs(l.items or {}) do c.earned = c.earned + math.floor((q or 0) * (ns.LootValue(tonumber(id) or id) or 0)) end
			end
		end
	end
	if stop >= #log then
		c.lootAt = nil
		countSession(c)   -- (this session so far is history too: no card for it)
		c.rank = select(1, ns.CareerRank(c.earned + c.sales))   -- (where the count lands: no card for the history)
		return false
	end
	c.lootAt = stop + 1
	return true
end

function ns.CareerTotal()
	if not ns.db then return 0 end
	local c = career()
	return (c.earned or 0) + (c.sales or 0)
end

-- the rank for a total: (index, its entry, the next's entry or nil)
function ns.CareerRank(total)
	local i = 1
	for k, r in ipairs(ns.CAREER) do if total >= r.at then i = k end end
	return i, ns.CAREER[i], ns.CAREER[i + 1]
end

function ns.CareerTitle()
	local _, r = ns.CareerRank(ns.CareerTotal())
	return r.title
end

-- after money, mail and bags settle (Fun's OnUpdate): this session's new earnings and the new sales, then a card on a
-- new rank
function ns.CareerCheck()
	if not ns.db then return end
	local c = career()
	local k = sessionKey(ns.session)
	countSession(c)
	local newest = c.salesTo or 0
	for _, o in ipairs(ns.db.outcomes or {}) do
		if type(o) == "table" and o.r == "sold" and (o.t or 0) > (c.salesTo or 0) then
			c.sales = c.sales + (o.m or 0)
			if (o.t or 0) > newest then newest = o.t end
		end
	end
	c.salesTo = newest
	-- (only this session's key and the last few kept: the rest were counted)
	local n = 0
	for key in pairs(c.counted) do n = n + 1; if n > 20 and key ~= k then c.counted[key] = nil end end
	local i, r = ns.CareerRank(c.earned + c.sales)
	if c.lootAt then return end   -- (still counting the history: no card, CareerStep sets the rank it lands on)
	if c.rank and i > c.rank then
		if ns.Print then ns.Print(string.format("merchant career: you're a %s now.", r.title)) end
		ns.FunToast(r.title, "Your merchant career: " .. plain(r.at) .. " earned in the world and on the AH", CAREER_ICON)
		if ns.TitleSend then ns.TitleSend(true) end
	end
	c.rank = i
end

-- Details > Trophies' career row: the title, the total and the way to the next
function ns.CareerRow()
	local total = ns.CareerTotal()
	local i, r, nextR = ns.CareerRank(total)
	local sub
	if nextR then
		sub = string.format("%s earned in the world and on the AH · %s to %s", plain(total), plain(nextR.at - total), nextR.title)
	else
		sub = plain(total) .. " earned in the world and on the AH · the top rank"
	end
	local share = nextR and math.min(1, (total - r.at) / (nextR.at - r.at)) or nil
	return { title = "Merchant career: " .. r.title, sub = sub, icon = CAREER_ICON, rank = r.title, progress = share,
		pill = share and string.format("%d%%", math.floor(share * 100)) or nil,
		tip = "Your account's lifetime rank, never reset: Peddler, Hawker, Trader, Merchant, Broker, Magnate, Trade Prince." }
end

-- ---------------------------------------------------------------- your title to the party
-- party members with Goldfang see your merchant title and ranked tier on your tooltip (2026-12-09, the owner: "yes,
-- opt-out"): "T1|<title>|<rank>" over the party's addon messages when the party changes or you go up. Settings > Money
-- and AH > Show my title to the party turns it off, both ways
local TITLE_SEND = 120
local titles, titleSent = {}, 0
local KNOWN_TITLES = {}
for _, r in ipairs(ns.CAREER) do KNOWN_TITLES[r.title] = true end

function ns.TitleSend(force)
	if not (setting("partyTitle") and grouped()) then return end
	local t = GetTime and GetTime() or now()
	if not force and t - titleSent < TITLE_SEND then return end
	titleSent = t
	local m = ns.RankedMine and ns.RankedMine()
	local rank = m and m.label or ""
	local send = C_ChatInfo and C_ChatInfo.SendAddonMessage
	if send then pcall(send, PREFIX, string.format("T1|%s|%s", ns.CareerTitle(), rank), "PARTY") end
end

function ns.TitleReceive(prefix, msg, channel, sender)
	if prefix ~= PREFIX or channel ~= "PARTY" or type(msg) ~= "string" or #msg > 60 then return end
	if not setting("partyTitle") then return end
	local title, rank = msg:match("^T1|([^|]+)|([^|]*)$")
	if not title or not KNOWN_TITLES[title] then return end
	-- (a ranked label only in its own shape: a tier and a division, nothing else shown from another player)
	if rank ~= "" and not rank:match("^%a+ I?[IV]+$") then rank = "" end
	local who = short(sender)
	if not who or ns.IsMe(who) then return end
	titles[who] = { title = title, rank = rank ~= "" and rank or nil, at = now() }
end

function ns.PartyTitle(name)
	local t = name and titles[short(name)]
	return t
end

local function unitTooltip(tip)
	if not (tip and tip.GetUnit and setting("partyTitle")) then return end
	local _, unit = tip:GetUnit()
	if not unit or not (UnitInParty and known(UnitInParty(unit))) then return end
	local name = known(UnitName and UnitName(unit))
	local t = name and titles[short(name)]
	if not t then return end
	tip:AddLine("Goldfang: " .. t.title .. (t.rank and (" · " .. t.rank) or ""), 0.85, 0.67, 0.27)
end
if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType and Enum.TooltipDataType.Unit then
	TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Unit, function(tip) pcall(unitTooltip, tip) end)
end
ns.UnitTitleTooltip = unitTooltip   -- (tests)

-- ---------------------------------------------------------------- the brag card
-- your week in one line to paste into the Discord (2026-11-30, the owner: "do all of them"): what you earned out in the
-- world (coin and loot at what it sells for), your AH sales, trophies and bounty streak. No character name: you add
-- that if you want to
local WEEK = 7 * 86400
function ns.BragText()
	if not ns.db then return nil end
	local from, mine = now() - WEEK, me()
	local coin, loot = 0, 0
	for _, s in ipairs(ns.db.sessions or {}) do
		if type(s) == "table" and s.char == mine and (s.start or 0) >= from then coin = coin + math.max(0, s.fieldMoney or 0) end
	end
	loot = ns.LootEarned(mine, from)
	local bits = { string.format("earned %s out in the world", plain(math.floor(coin + loot))) }
	local w = ns.WeekPaid and ns.WeekPaid()
	if w and w.n > 0 then bits[#bits + 1] = string.format("sold %d auctions for %s", w.n, plain(w.sold)) end
	local n = 0
	for _ in pairs(ns.db.trophies or {}) do n = n + 1 end
	if n > 0 then bits[#bits + 1] = string.format("%d of %d trophies", n, #ns.TROPHIES) end
	local b = ns.db.bounty and ns.db.bounty[mine]
	if b and (b.streak or 0) > 1 then bits[#bits + 1] = string.format("a %d-day bounty streak", b.streak) end
	local _, cmp = nil, nil
	if ns.CompareText then _, cmp = ns.CompareText() end
	if cmp then bits[#bits + 1] = string.format("ahead of %d%% of players at my level", math.max(1, math.min(99, math.floor(cmp.pct + 0.5)))) end
	return "My week with Goldfang: " .. table.concat(bits, ", ") .. ". goldfang.gg"
end

function ns.Brag()
	local s = ns.BragText()
	if not s then return end
	if ns.CopyWindow then
		ns.CopyWindow("Your week", "Press Ctrl+C to copy it, then paste it wherever you like (the Goldfang Discord has a channel for it).", s)
	elseif ns.Print then
		ns.Print(s)
	end
end

-- ---------------------------------------------------------------- the weekly card
-- your last week on one framed card, made for a screenshot (2026-12-15, the engagement review: "the brag is one line in
-- a copy box, behind Trophies"; real in-game windows carried the best posts). On the first login after the weekly
-- reset: what your characters earned out in the world, auction house sales, your best session, levels, timed gold
-- plans, Hoard finds and trophies, with a line to copy and no name on it. Your characters on this ruleset; only when
-- the week had something in it. Details > Trophies shows it again. GoldfangDB.weekCard = { shown = the reset it was
-- shown for }
local WEEK_W, WEEK_PAD, WEEK_ROW = 380, 14, 18
-- the weekly reset the game says (C_DateAndTime), else Tuesday 15:00 UTC in the Americas and Wednesday 04:00 UTC in
-- Europe (Blizzard's usual times; the game's own answer is used whenever it gives one)
function ns.LastWeeklyReset()
	local t = now()
	local get = C_DateAndTime and C_DateAndTime.GetSecondsUntilWeeklyReset
	local ok, s = false, nil
	if get then ok, s = pcall(get) end
	if ok and type(s) == "number" and s > 0 and s <= WEEK then return t + math.floor(s) - WEEK end
	local eu = GetCurrentRegion and GetCurrentRegion() == 3
	local wday, hour = eu and 4 or 3, eu and 4 or 15
	local u = date("!*t", t)
	local reset = t - (u.hour * 3600 + u.min * 60 + u.sec) - ((u.wday - wday) % 7) * 86400 + hour * 3600
	if reset > t then reset = reset - WEEK end
	return reset
end

local function ourChar(c)
	if type(c) ~= "string" then return false end
	return not ns.SameRuleset or ns.SameRuleset((c:gsub(" %- .*$", "")))
end
-- the week from `from` to `to`: { coin, loot, sold, sales, best = {earned, secs}, levels, plans, paid, finds = {...},
-- trophies = {...}, chars } (copper; the Hoard's finds rarest first; the trophies' titles)
local weekKept, weekKey, weekAt = nil, nil, -1000
function ns.WeekSummary(from, to)
	local db = ns.db
	if not db then return nil end
	-- (kept a minute for the same week and logs: Details > Trophies asks each time it's drawn)
	local key = table.concat({ from, to, #(db.sessions or {}), #(db.loot or {}), #(db.outcomes or {}), #(db.hourRuns or {}),
		#(db.levelsUp or {}), #(db.oldSessions or {}) }, ":")
	local t = GetTime and GetTime() or 0
	if weekKept and key == weekKey and t - weekAt < 60 then return weekKept end
	weekKept, weekKey, weekAt = ns.WeekSummaryNow(from, to), key, t
	return weekKept
end
function ns.WeekSummaryNow(from, to)
	local db = ns.db
	local x = { from = from, to = to, coin = 0, loot = 0, sold = 0, sales = 0, levels = 0, plans = 0, paid = 0,
		finds = {}, trophies = {}, chars = 0 }
	local seen = {}
	-- old: one of db.oldSessions (the copied ones, their loot worked out as they went there: Core.lua's PruneCopied)
	local function add(s, old)
		local st = type(s) == "table" and s.start or 0
		if st >= from and st < to and ourChar(s.char) then
			local coin = math.max(0, s.fieldMoney or 0)
			local loot = old and s.lootWorth or ns.LootEarned(s.char, st, math.min(s.stop or to, to))
			x.coin, x.loot = x.coin + coin, x.loot + loot
			local secs = math.max(0, math.min(s.stop or to, to) - st)
			if coin + loot > 0 and (not x.best or coin + loot > x.best.earned) then x.best = { earned = coin + loot, secs = secs } end
			if not seen[s.char] then seen[s.char], x.chars = true, x.chars + 1 end
		end
	end
	for _, s in ipairs(db.sessions or {}) do add(s) end
	for _, r in ipairs(db.oldSessions or {}) do add(ns.OldSession(r), true) end
	for _, o in ipairs(db.outcomes or {}) do
		if type(o) == "table" and o.r == "sold" and (o.t or 0) >= from and (o.t or 0) < to and (not o.c or ourChar(o.c)) then
			x.sold, x.sales = x.sold + (o.m or 0), x.sales + 1
		end
	end
	for _, l in ipairs(db.levelsUp or {}) do
		if (l.t or 0) >= from and (l.t or 0) < to and ourChar(l.c) then x.levels = x.levels + 1 end
	end
	for _, r in ipairs(db.hourRuns or {}) do
		if (r.t or 0) >= from and (r.t or 0) < to and ourChar(r.c) then
			x.plans = x.plans + 1
			if r.paid then x.paid = x.paid + 1 end
		end
	end
	for id, h in pairs(type(db.hoard) == "table" and db.hoard or {}) do
		if type(h) == "table" and (h.t or 0) >= from and (h.t or 0) < to and ns.HoardLookup then
			local _, e = ns.HoardLookup(id)
			if e then x.finds[#x.finds + 1] = { id = e[1], name = e[2], odds = e[3] or 0 } end
		end
	end
	table.sort(x.finds, function(a, b) if a.odds ~= b.odds then return a.odds > b.odds end return a.id < b.id end)
	local byId = {}
	for _, t in ipairs(ns.TROPHIES or {}) do byId[t.id] = t end
	for id, h in pairs(db.trophies or {}) do
		local t = byId[id]
		if t and type(h) == "table" and (h.t or 0) >= from and (h.t or 0) < to then x.trophies[#x.trophies + 1] = t.title end
	end
	table.sort(x.trophies)
	x.earned = x.coin + x.loot
	x.any = x.earned > 0 or x.sales > 0 or x.levels > 0 or x.plans > 0 or #x.finds > 0 or #x.trophies > 0
	return x
end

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

-- at login: the week just ended, once (not over the welcome, What's new, the tour or another card, nor in combat:
-- tried again a moment later)
function ns.WeekCheck()
	if not ns.db then return nil end
	local reset = ns.LastWeeklyReset()
	ns.db.weekCard = ns.db.weekCard or {}
	if (ns.db.weekCard.shown or 0) >= reset then return nil end
	local busy = (InCombatLockdown and InCombatLockdown())
	for _, name in ipairs({ "GoldfangWelcomeFrame", "GoldfangWhatsNewFrame", "GoldfangTour", "GoldfangCard" }) do
		local w = _G[name]
		if w and w.IsShown and w:IsShown() then busy = true end
	end
	if busy then return false end
	ns.db.weekCard.shown = reset
	local x = ns.WeekSummary(reset - WEEK, reset)
	ns.db.weekCard.had = (x and x.any) and reset or nil
	if not ns.db.weekCard.had or (ns.db.settings or {}).weekCard == false then return nil end   -- (nil, not false: false is "try again")
	return ns.WeekShow(x) and true or nil
end

-- ---------------------------------------------------------------- the first-time tour
-- two cards for a new player, after the welcome (2026-11-30; four till 2026-12-15, the engagement review: "the tour
-- drops to two cards"): the guide box, then Details, the AH panel and where to report a problem (and the companion,
-- without it). Then the first look (Gold.lua's ns.FirstLook). Once an account (GoldfangDB.tourDone); /gf tour shows it
-- again. Whole sentences that say what each thing is for (2026-12-10, the owner: "sometimes it's too short and snappy
-- and it's not getting the point across"); the card grows to fit its text.
local TOUR = {
	{ title = "The guide box", text = "This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings.",
		at = function() return GoldfangTracker end },
	-- (alone: the card's words for a player without the companion, so it names only what they have, and where the
	-- companion is; 2026-12-13, the addon-only review)
	{ title = "Details", text = "Details holds everything else: your plan, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. If something looks wrong, click Report at the top of Details.",
		alone = "Details holds everything else: your goal, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. The Goldfang companion, a small Windows app linked on Details > Today, brings in your auction house's prices after each play session. If something looks wrong, click Report at the top of Details." },
}
local tour
local cards = TOUR
local function tourShow(i)
	if i == 1 then   -- (the cards this player sees: any with only= that says no are left out)
		cards = {}
		for _, c in ipairs(TOUR) do if not c.only or c.only() then cards[#cards + 1] = c end end
	end
	local step = cards[i]
	if not step then
		if tour then tour:Hide() end
		ns.db.tourDone = true
		if ns.FirstLook then ns.FirstLook() end   -- (the setup ends on your numbers; once a character)
		return
	end
	local UI = ns.UI
	if not tour then
		tour = CreateFrame("Frame", "GoldfangTour", UIParent, "BackdropTemplate")
		tour:SetSize(340, 110)
		tour:SetFrameStrata("DIALOG")
		tour:SetClampedToScreen(true)
		UI.Flat(tour)
		tour.title = tour:CreateFontString(nil, "OVERLAY", "GameFontNormal")
		tour.title:SetPoint("TOPLEFT", 12, -10)
		tour.text = tour:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		tour.text:SetPoint("TOPLEFT", 12, -30)
		tour.text:SetWidth(316)
		tour.text:SetJustifyH("LEFT")
		tour.text:SetWordWrap(true)
		tour.count = tour:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
		tour.count:SetPoint("BOTTOMLEFT", 12, 10)
		tour.next = UI.TextButton(tour, ns.T("Next"), function() tourShow((tour.i or 1) + 1) end, "GameFontNormal")
		tour.next:SetPoint("BOTTOMRIGHT", -12, 8)
		tour.skip = UI.TextButton(tour, ns.T("Skip"), function() tourShow(#cards + 1) end, "GameFontNormalSmall")
		tour.skip:SetPoint("RIGHT", tour.next, "LEFT", -14, 0)
	end
	tour.i = i
	-- (in the client's language where Locale.lua has it, 2026-12-13)
	tour.title:SetText(GOLD .. ns.T(step.title) .. "|r")
	tour.text:SetText(ns.T((step.alone and not (ns.HasCompanion and ns.HasCompanion())) and step.alone or step.text))
	tour.count:SetText(ns.TF("{1} of {2}", i, #cards))
	tour:SetHeight(math.max(110, 30 + math.ceil(tour.text:GetStringHeight() or 0) + 40))   -- (the text, then the buttons' row)
	tour.next.text = ns.T(i == #cards and "Done" or "Next")
	if tour.next.SetLabel then tour.next:SetLabel(tour.next.text) end   -- (UI.TextButton's own label; 2026-11-30 review)
	tour:ClearAllPoints()
	local at = step.at and step.at()
	if at and at.IsShown and at:IsShown() then
		tour:SetPoint("TOPLEFT", at, "TOPRIGHT", 12, 0)
	else
		tour:SetPoint("CENTER", UIParent, "CENTER", 0, 120)
	end
	tour:Show()
end
function ns.Tour() tourShow(1) end
-- (after the welcome window: the tour once an account, then the first look once a character)
function ns.TourDue()
	if not (ns.db and C_Timer and C_Timer.After) then return end
	if not ns.db.tourDone then
		C_Timer.After(1, function() tourShow(1) end)
	elseif ns.FirstLook then
		C_Timer.After(1, function() ns.FirstLook() end)
	end
end

-- ---------------------------------------------------------------- the leaderboard (opt in) and how you compare
-- 2026-11-30, the owner: "Opt in leaderboards on the site maybe?"; picked gold earned, gold per hour and bounty streak,
-- a name the player picks, region and level bands; "can nicknames be filtered through you before they're posted? I
-- dont want advertisements"; "avoid goldbuyers leading the board". Per character: GoldfangDB.board[CharKey] =
-- { on, name, t }. The companion sends it (only for characters that are on, sharing or not); the Goldfang server
-- shows a name only once it's been reviewed ("A player" till then), and counts only gold earned out in the world.
local NAME_MIN, NAME_MAX = 3, 16
local ADVERT = { "www", "http", ".com", ".net", ".org", ".gg", ".io", "dotcom", "discord", "twitch", "ttv", "youtube" }
local SELLING = { "buy", "sell", "cheap", "shop", "store", "fast", "deliver", "boost" }
function ns.BoardNameProblem(name)
	name = type(name) == "string" and name:gsub("^%s+", ""):gsub("%s+$", "") or ""
	if #name < NAME_MIN or #name > NAME_MAX then return string.format("%d to %d characters: A to Z letters, numbers or spaces", NAME_MIN, NAME_MAX) end
	if not name:match("^%a[%w ]*$") or name:find("  ", 1, true) then return "A to Z letters (no accents), numbers and single spaces only, starting with a letter" end
	local low = name:lower()
	for _, w in ipairs(ADVERT) do if low:find(w, 1, true) then return "no links or adverts" end end
	if low:find("%d%d%d%d") then return "no long numbers" end
	if low:find("g[o0]?ld") then
		for _, w in ipairs(SELLING) do if low:find(w, 1, true) then return "no adverts" end end
	end
	return nil
end

local function boardOf()
	ns.db.board = ns.db.board or {}
	return ns.db.board, me()
end

function ns.Board()
	if not ns.db then return nil end
	local b, k = boardOf()
	return b[k]
end

function ns.SetBoardName(name)
	local why = ns.BoardNameProblem(name)
	if why then
		if ns.Print then ns.Print("leaderboard name: " .. why .. ".") end
		return false
	end
	local b, k = boardOf()
	b[k] = b[k] or {}
	b[k].name, b[k].t = name:gsub("^%s+", ""):gsub("%s+$", ""), now()
	if ns.Print then
		ns.Print(string.format("leaderboard name: %s. It shows on goldfang.gg once it's been reviewed (\"A player\" till then).", b[k].name))
	end
	return true
end

function ns.SetBoard(on)
	local b, k = boardOf()
	b[k] = b[k] or {}
	b[k].on, b[k].t = on and true or false, now()
	if ns.Print then
		if on and not b[k].name then
			ns.Print("leaderboard on for this character. Pick a name: /gf board name <name> (till then you show as \"A player\").")
		elseif on then
			ns.Print("leaderboard on for this character, as " .. b[k].name .. ". The companion sends it on its next update.")
		else
			ns.Print("leaderboard off for this character: you leave it on the companion's next update.")
		end
	end
end

function ns.BoardCommand(arg)
	arg = (arg or ""):gsub("^%s+", "")
	local word, rest = arg:match("^(%S*)%s*(.*)$")
	word = (word or ""):lower()
	if word == "on" then ns.SetBoard(true)
	elseif word == "off" then ns.SetBoard(false)
	elseif word == "name" then
		if rest == "" then
			if ns.Print then ns.Print("usage: /gf board name <name> (3 to 16 A to Z letters, numbers or spaces)") end
		else
			ns.SetBoardName(rest)
		end
	else
		local b = ns.Board()
		if ns.Print then
			ns.Print(string.format("leaderboard: %s%s. /gf board on, /gf board off, /gf board name <name>. The board is at goldfang.gg.",
				(b and b.on) and "on" or "off", (b and b.name) and (", as " .. b.name) or ""))
		end
	end
end

-- how you compare (the companion's plan.compare: your gold an hour out in the world this week against other Goldfang
-- players' at your level, from the shared data): the words, or nil
function ns.CompareText()
	if not ns.SocialCrowd() then return nil end   -- (one or two others to beat isn't a ranking: SocialCrowd)
	local c = ns.data and ns.data.plan and ns.data.plan.compare
	local mine = c and ns.PlayerName and c[ns.PlayerName()]
	if type(mine) ~= "table" or not mine.gph or not mine.pct or not mine.band then return nil end
	local pct = math.max(1, math.min(99, math.floor(mine.pct + 0.5)))
	return string.format("%s an hour out in the world this week: more than %d%% of Goldfang players at level %s%s",
		plain(mine.gph), pct, mine.band, mine.players and string.format(" (%d players)", mine.players) or ""), mine
end
