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
ns.BESTS = BESTS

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
	if l.level ~= was then return nil end
	l.stop = now()
	return l
end
function ns.LevelSay(l)
	if not (l and ns.db) then return end
	local loot = ns.LootEarned and ns.LootEarned(me(), l.start, l.stop) or 0
	local earned = (l.coin or 0) + (loot or 0)
	local took = ns.LevelTime and ns.LevelTime(l.level)
	local deaths = l.deaths or 0
	if l.whole and ns.Print then
		ns.Print(string.format("level %d done%s: %s out in the world, %s.", l.level,
			took and ns.HoursMinutes and (" in " .. ns.HoursMinutes(took)) or "", plain(earned),
			deaths == 0 and "no deaths" or deaths == 1 and "1 death" or (deaths .. " deaths")))
	end
	if ns.TrophyCheck then
		ns.TrophyCheck({ cleanLevel = l.whole and deaths == 0 and l.level >= 20, levelEarned = l.whole and earned or 0 })
	end
end

-- ---------------------------------------------------------------- ranked
-- your ranked season (2026-12-09, server/ranked.py; the companion's plan.ranked): each day you play half an hour or more
-- out in the world is a match against your level band. A row on Details > Trophies, and at login what changed since
-- you last looked: a match's Fang Points, placement done, a new division. GoldfangDB.rankSeen[character] = { season,
-- day, label, fp }
local RANK_ICON = "Interface\\Icons\\INV_Misc_Head_Dragon_01"
local LADDER_URL = "https://goldfang.gg/leaderboard.html#ranked"

function ns.RankedMine()
	local r = ns.data and ns.data.plan and ns.data.plan.ranked
	local mine = type(r) == "table" and ns.PlayerName and r[ns.PlayerName()]
	return type(mine) == "table" and mine or nil
end

local function rankWords(m)
	if m.label then return string.format("%s, %d pts", m.label, m.lp or 0) end
	return string.format("placement %d of %d", m.placement or 0, m.of or 5)
end
ns.RankWords = rankWords

function ns.RankedNews()
	local m = ns.RankedMine()
	if not (m and ns.db) then return end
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
}
local ORDER = { "post", "sell", "gather", "earn" }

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
	racers[who] = { earned = math.min(tonumber(earned), 1e9), secs = tonumber(secs), at = now() }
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
local checkDue, rosterDue, titleDue = nil, nil, nil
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
	if ns.db and (not ns.db.career or ns.db.career.lootAt) and ns.CareerIdle() then pcall(ns.CareerStep) end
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

-- ---------------------------------------------------------------- the first-time tour
-- four cards for a new player, after the welcome (2026-11-30): the Next box, Details, the AH panel and where to
-- get help. Once an account (GoldfangDB.tourDone); /gf tour shows it again. Whole sentences that say what each thing is
-- for (2026-12-10, the owner: "sometimes it's too short and snappy and it's not getting the point across"); the card
-- grows to fit its text.
local TOUR = {
	{ title = "The guide box", text = "This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings.",
		at = function() return GoldfangTracker end },
	-- (alone: the card's words for a player without the companion, so it names only what they have; 2026-12-13, the
	-- addon-only review: the tour promised a plan, a weekly review and AH flips that need the companion)
	{ title = "Details", text = "Details is where everything else lives: your plan, the Gold page (a gold plan for the time you have, your mount money and what to sell), the leveling guide's pages and your weekly review.",
		alone = "Details is where everything else lives: your goal, the Gold page (a gold plan for the time you have, your mount money and what to sell), the leveling guide's pages, quest search and your trophies." },
	{ title = "At the auction house", text = "When you open the auction house, Goldfang's panel opens beside it so you can post, buy, flip and snipe at today's prices. Each click does one thing, and nothing happens unless you click.",
		alone = "When you open the auction house, Goldfang's panel opens beside it so you can post at today's prices and scan the auction house for your realm's own prices. Each click does one thing, and nothing happens unless you click." },
	{ title = "Help", text = "If something looks wrong, click Report at the top of Details and tell us what happened. Details > Settings > Help has more help, and you can take this tour again from there." },
	-- (2026-12-12: for a player without the companion, where to get it; Details > Today has the link)
	{ title = "The Goldfang companion", text = "Goldfang works on its own. The Goldfang companion, a small Windows app from goldfang.gg, adds your auction house's prices every hour, a plan for your goal and a weekly review. Details > Today has a link to it.",
		only = function() return not (ns.HasCompanion and ns.HasCompanion()) end },
}
local tour
local cards = TOUR
local function tourShow(i)
	if i == 1 then   -- (the cards this player sees: the companion's only without it)
		cards = {}
		for _, c in ipairs(TOUR) do if not c.only or c.only() then cards[#cards + 1] = c end end
	end
	local step = cards[i]
	if not step then
		if tour then tour:Hide() end
		ns.db.tourDone = true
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
-- (after the welcome window, once an account)
function ns.TourDue()
	if ns.db and not ns.db.tourDone and C_Timer and C_Timer.After then C_Timer.After(1, function() tourShow(1) end) end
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
	local c = ns.data and ns.data.plan and ns.data.plan.compare
	local mine = c and ns.PlayerName and c[ns.PlayerName()]
	if type(mine) ~= "table" or not mine.gph or not mine.pct or not mine.band then return nil end
	local pct = math.max(1, math.min(99, math.floor(mine.pct + 0.5)))
	return string.format("%s an hour out in the world this week: more than %d%% of Goldfang players at level %s%s",
		plain(mine.gph), pct, mine.band, mine.players and string.format(" (%d players)", mine.players) or ""), mine
end
