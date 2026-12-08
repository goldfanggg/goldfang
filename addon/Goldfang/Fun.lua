-- The fun bits (2026-11-30, the owner: "I was thinking of trying to add something fun into the addon too"; picked "1, 2,
-- 3, 4"): a gold race with your party, gold trophies, a jackpot when you loot something worth a lot, and a daily
-- bounty with a streak. None of it does anything for you: it watches what you do and cheers. The race goes over the
-- game's own addon messages to your party (as party sync does); nothing else leaves the game.
local _, ns = ...
-- a game answer that may be secret (2026-12-05 in game: UnitIsAFK("player") came back a secret boolean, and "not" on
-- it is an error): the answer, or nil when it's secret
local function known(v)
	if issecretvalue and issecretvalue(v) then return nil end
	return v
end

local GOLD, WHITE, GREY = "|cffffd200", "|cffffffff", "|cff8d8b85"
local function plain(c) return ns.UI and ns.UI.Plain and ns.UI.Plain(ns.MoneyShort(c or 0)) or tostring(c) end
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
	f.icon:SetTexture(icon or "Interface\\Icons\\INV_Misc_Coin_02")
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
}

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
	local have, quiet = ns.Trophies(), 0
	for _, t in ipairs(ns.TROPHIES) do
		if not have[t.id] then
			local ok, got = pcall(t.check, ctx)
			if ok and got then
				have[t.id] = { t = now(), c = me() }
				if first then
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
function ns.TrophyItems()
	local have, items = ns.Trophies(), {}
	local n = 0
	for _, t in ipairs(ns.TROPHIES) do if have[t.id] then n = n + 1 end end
	items[#items + 1] = { header = "Trophies", note = string.format("%d of %d, on all your characters", n, #ns.TROPHIES) }
	for _, t in ipairs(ns.TROPHIES) do
		local h = have[t.id]
		items[#items + 1] = { title = t.title, sub = t.what .. (h and (" · " .. (date and date("%d %b %Y", h.t) or "") ..
			(h.c and (", " .. h.c:match("^[^-]+"):gsub("%s+$", "")) or "")) or ""), icon = t.icon, dim = not h,
			pill = h and "earned" or nil, pillStyle = h and "good" or nil }
	end
	return items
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
-- Money and AH > Gold race in a party
local PREFIX = "Goldfang"
local RACE_SEND, RACE_STALE, RACE_MIN = 60, 300, 600
local racers, raceSince, lastSent = {}, nil, 0
pcall(function() if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then C_ChatInfo.RegisterAddonMessagePrefix(PREFIX) end end)

local function grouped() return known(IsInGroup and IsInGroup()) and not known(IsInRaid and IsInRaid()) end
local function inGroup() return known(IsInGroup and IsInGroup()) end   -- (a raid too: the race pauses, it doesn't end)
local function short(name) return type(name) == "string" and (name:match("^([^%-]+)") or name) or nil end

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
	local earned, secs = msg:match("^R1|(%d+)|(%d+)$")
	if not earned then return end
	local who = short(sender)
	-- (your own messages come back: Forever's names have surnames, so as Party.lua: 2026-11-30 review)
	local mine = ns.PlayerName and short(ns.PlayerName()) or nil
	-- (the sender's shape, never the name, for /gf check: a play test shows how Forever writes it; 2026-11-30)
	local seen = ns.raceSeen or { n = 0, own = 0 }
	ns.raceSeen = seen
	seen.n = seen.n + 1
	if type(sender) == "string" then seen.realm, seen.space = sender:find("-", 1, true) ~= nil, sender:find(" ", 1, true) ~= nil end
	if who and (who == mine or who == (UnitName and UnitName("player"))) then seen.own = seen.own + 1 end
	if not who or who == mine or who == (UnitName and UnitName("player")) then return end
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
	"BAG_UPDATE_DELAYED" }) do
	pcall(f.RegisterEvent, f, e)
end
local checkDue, rosterDue = nil, nil
f:SetScript("OnEvent", function(_, event, a1, a2, a3, a4)
	if not ns.db then return end
	if event == "CHAT_MSG_ADDON" then return ns.RaceReceive(a1, a2, a3, a4) end
	if event == "GROUP_ROSTER_UPDATE" then
		-- (out of any group: the race is over; a raid pauses it. And one send a few seconds after the changes settle:
		-- the event fires often, and the prefix is shared with party sync; 2026-11-30 review)
		if not inGroup() then raceOver() elseif grouped() then rosterDue = (GetTime and GetTime() or 0) + 3 end
		return
	end
	if event == "PLAYER_ENTERING_WORLD" then
		if (a1 or a2) and C_Timer and C_Timer.After then
			C_Timer.After(10, function()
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
	if checkDue and t >= checkDue then
		checkDue = nil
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
	for _, raw in ipairs(ns.db.loot or {}) do
		local l = ns.LootRow and ns.LootRow(raw)
		if l and (l.t or 0) >= from and l.c == mine then
			for id, q in pairs(l.items or {}) do loot = loot + q * ((ns.LootValue and ns.LootValue(tonumber(id) or id)) or 0) end
		end
	end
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
-- four short cards for a new player, after the welcome (2026-11-30): the Next box, Details, the AH panel and where to
-- get help. Once an account (GoldfangDB.tourDone); /gf tour shows it again
local TOUR = {
	{ title = "The guide box", text = "Your next steps are here while you play. Hover any line for more; Details opens the rest, and the gear the Settings.",
		at = function() return GoldfangTracker end },
	{ title = "Details", text = "Details has the rest: Today and Plan first, then the Gold page (got an hour, mount money, selling), the guide's pages and the weekly review." },
	{ title = "At the auction house", text = "Goldfang's panel opens beside the AH: post, buy, flip and snipe. Every click is one action, and you make each one." },
	{ title = "Help", text = "Something looks wrong? Report, at the top of Details. Details > Settings > Help has the rest, and this tour again." },
}
local tour
local function tourShow(i)
	local step = TOUR[i]
	if not step then
		if tour then tour:Hide() end
		ns.db.tourDone = true
		return
	end
	local UI = ns.UI
	if not tour then
		tour = CreateFrame("Frame", "GoldfangTour", UIParent, "BackdropTemplate")
		tour:SetSize(300, 110)
		tour:SetFrameStrata("DIALOG")
		tour:SetClampedToScreen(true)
		UI.Flat(tour)
		tour.title = tour:CreateFontString(nil, "OVERLAY", "GameFontNormal")
		tour.title:SetPoint("TOPLEFT", 12, -10)
		tour.text = tour:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		tour.text:SetPoint("TOPLEFT", 12, -30)
		tour.text:SetWidth(276)
		tour.text:SetJustifyH("LEFT")
		tour.text:SetWordWrap(true)
		tour.count = tour:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
		tour.count:SetPoint("BOTTOMLEFT", 12, 10)
		tour.next = UI.TextButton(tour, "Next", function() tourShow((tour.i or 1) + 1) end, "GameFontNormal")
		tour.next:SetPoint("BOTTOMRIGHT", -12, 8)
		tour.skip = UI.TextButton(tour, "Skip", function() tourShow(#TOUR + 1) end, "GameFontNormalSmall")
		tour.skip:SetPoint("RIGHT", tour.next, "LEFT", -14, 0)
	end
	tour.i = i
	tour.title:SetText(GOLD .. step.title .. "|r")
	tour.text:SetText(step.text)
	tour.count:SetText(string.format("%d of %d", i, #TOUR))
	tour.next.text = i == #TOUR and "Done" or "Next"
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
