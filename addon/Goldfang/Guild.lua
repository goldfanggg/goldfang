-- Guild goals (2026-12-10, docs/fun-design.md: the owner chose all four bigger fun ideas): one goal a week for your
-- guild, picked the same by every member's Goldfang from the week and the guild's name: earn gold out in the world,
-- gather, or sell auctions, sized by how many members have Goldfang. Each sends its own part this week over the guild's
-- addon messages, "W1|<week>|<kind>|<amount>", when it changes (at most every GUILD_SEND seconds); each adds up the
-- latest from everyone. A row on Details > Trophies, and the guild called in chat when it's done (once a week).
-- Settings > Fun and friends > Guild goals turns it off both ways.
local _, ns = ...

local PREFIX = "Goldfang"
local GUILD_SEND = 300
local WEEK = 7 * 86400
local WEEK_START = 1767571200   -- 2026-01-05, a Monday 00:00 UTC: weeks counted from here
local ICON = "Interface\\Icons\\INV_Shirt_GuildTabard_01"
-- each kind: words, a member's share of the target, and what counts
local KINDS = {
	earn = { words = "Earn %s out in the world", share = 400000, coin = true },    -- 40g each
	gather = { words = "Gather %s times", share = 60 },
	sell = { words = "Sell %s auctions", share = 15 },
}
local ORDER = { "earn", "gather", "sell" }

local parts = {}        -- sender -> { amount, week, guild }
local lastSent, lastAmount = 0, nil

local known = ns.Known or function(v) return v end
local function setting(k) return not (ns.db and ns.db.settings[k] == false) end
local function now() return time() end
local function short(n) return ns.ShortName and ns.ShortName(n) or n end
local function plain(c) return ns.UI and ns.UI.PlainShort and ns.UI.PlainShort(c) or tostring(c) end

function ns.GuildWeek(t) return math.floor(((t or now()) - WEEK_START) / WEEK) end
local function weekStart(w) return WEEK_START + w * WEEK end

local function guildName()
	if not (IsInGuild and known(IsInGuild())) then return nil end
	local name = GetGuildInfo and known(GetGuildInfo("player"))
	return type(name) == "string" and name ~= "" and name or nil
end

local function hash(s)
	local h = 0
	for i = 1, #s do h = (h * 31 + s:byte(i)) % 1000003 end
	return h
end

-- this week's goal for a guild: the same in every member's game
function ns.GuildGoal(name, week)
	name, week = name or guildName(), week or ns.GuildWeek()
	if not name then return nil end
	local kind = ORDER[(hash(name) + week) % #ORDER + 1]
	return { kind = kind, week = week, def = KINDS[kind] }
end

-- your part this week, on all your characters
function ns.GuildMine(kind, week)
	if not ns.db then return 0 end
	local from = weekStart(week or ns.GuildWeek())
	local n = 0
	if kind == "earn" then
		for _, s in ipairs(ns.db.sessions or {}) do
			if type(s) == "table" and (s.start or 0) >= from then n = n + math.max(0, s.fieldMoney or 0) end
		end
		-- (loot at what it sells for, as the session's earnings: ns.LootEarned is per character)
		local seen = {}
		for _, s in ipairs(ns.db.sessions or {}) do
			if type(s) == "table" and (s.start or 0) >= from and s.char and not seen[s.char] then
				seen[s.char] = true
				n = n + (ns.LootEarned and ns.LootEarned(s.char, from) or 0)
			end
		end
	elseif kind == "gather" then
		for _, g in ipairs(ns.db.gathered or {}) do
			if type(g) == "table" and (g.t or 0) >= from then n = n + 1 end
		end
	elseif kind == "sell" then
		for _, o in ipairs(ns.db.outcomes or {}) do
			if type(o) == "table" and o.r == "sold" and (o.t or 0) >= from then n = n + 1 end
		end
	end
	return math.floor(n)
end

function ns.GuildSend(force)
	if not setting("guildGoals") then return end
	local g = ns.GuildGoal()
	if not g then return end
	local amount = ns.GuildMine(g.kind, g.week)
	local t = GetTime and GetTime() or now()
	if not force and (amount == lastAmount or t - lastSent < GUILD_SEND) then return end
	lastSent, lastAmount = t, amount
	local send = C_ChatInfo and C_ChatInfo.SendAddonMessage
	if send then pcall(send, PREFIX, string.format("W1|%d|%s|%d", g.week, g.kind, amount), "GUILD") end
end

function ns.GuildReceive(prefix, msg, channel, sender)
	if prefix ~= PREFIX or channel ~= "GUILD" or type(msg) ~= "string" or #msg > 40 then return end
	if not setting("guildGoals") then return end
	local week, kind, amount = msg:match("^W1|(%d+)|(%a+)|(%d+)$")
	local g = ns.GuildGoal()
	if not (week and g) or tonumber(week) ~= g.week or kind ~= g.kind then return end
	local who = short(sender)
	if not who or (ns.IsMe and ns.IsMe(who)) then return end
	-- (a part no bigger than one member could plausibly make in a week: two shares. 2026-12-20, the security review's
	-- L5: ten let one edited copy finish the goal alone for a guild of up to about nine)
	parts[who] = { amount = math.min(tonumber(amount), KINDS[kind].share * 2), week = g.week, guild = guildName() }
end

-- this week's goal with the guild's progress, or nil out of a guild
function ns.GuildProgress()
	local g = ns.GuildGoal()
	if not g then return nil end
	local mine = ns.GuildMine(g.kind, g.week)
	local members, total = 1, mine
	local guild = guildName()
	for who, p in pairs(parts) do
		-- (heard before the week turned, or in another guild: not this goal's, and maybe not even its kind)
		if p.week == g.week and p.guild == guild then members, total = members + 1, total + p.amount else parts[who] = nil end
	end
	local target = g.def.share * math.max(2, members)
	return { kind = g.kind, week = g.week, mine = mine, total = total, target = target, members = members,
		words = string.format(g.def.words, g.def.coin and plain(target) or tostring(target)) }
end

-- at login: only this week's and last week's "done" marks are ever looked at
function ns.PruneGuild(db)
	for week in pairs(db.guildDone or {}) do
		if type(week) ~= "number" or week < ns.GuildWeek() - 1 then db.guildDone[week] = nil end
	end
end

-- done this week: once, in chat and a card
function ns.GuildCheck()
	if not (ns.db and setting("guildGoals")) then return end
	local p = ns.GuildProgress()
	if not p or p.members < 2 or p.total < p.target then return end
	ns.db.guildDone = ns.db.guildDone or {}
	if ns.db.guildDone[p.week] then return end
	ns.db.guildDone[p.week] = true
	if ns.Print then ns.Print(string.format("guild goal done: %s. Your part: %s.", p.words, p.kind == "earn" and plain(p.mine) or p.mine)) end
	if ns.FunToast then ns.FunToast("Guild goal done!", p.words, ICON) end
	if ns.TrophyCheck then ns.TrophyCheck({ guild = true }) end
end

-- Details > Trophies' row
function ns.GuildRow()
	if not setting("guildGoals") then return nil end
	local p = ns.GuildProgress()
	-- (only with another member on Goldfang: a guild goal of one, "needs a second member", said nobody else uses it.
	-- 2026-12-18, the owner: "hide social features"; or with them asked for, Settings > Fun and friends)
	if not p or (p.members < 2 and not ns.db.settings.socialAlways) then return nil end
	local fmt = function(v) return p.kind == "earn" and plain(v) or tostring(v) end
	local sub
	if p.members < 2 then
		sub = "Needs a second guild member with Goldfang: each week's goal is the guild's together"
	else
		sub = string.format("%s of %s · %d with Goldfang · your part %s", fmt(math.min(p.total, p.target)), fmt(p.target), p.members, fmt(p.mine))
	end
	return { title = "Guild goal: " .. p.words, sub = sub, icon = ICON, dim = p.members < 2,
		pill = p.members >= 2 and string.format("%d%%", math.floor(math.min(1, p.total / p.target) * 100)) or nil,
		pillStyle = (p.total >= p.target and p.members >= 2) and "good" or nil,
		tip = "One goal a week for your guild, the same for every member with Goldfang. Each one's part goes over the guild's addon messages." }
end

local f = CreateFrame and CreateFrame("Frame")
if f then
	for _, e in ipairs({ "CHAT_MSG_ADDON", "PLAYER_GUILD_UPDATE", "PLAYER_ENTERING_WORLD" }) do pcall(f.RegisterEvent, f, e) end
	local due = nil
	f:SetScript("OnEvent", function(_, event, a1, a2, a3, a4)
		if not ns.db then return end
		if event == "CHAT_MSG_ADDON" then
			if type(a2) == "string" and a2:sub(1, 3) == "W1|" then ns.GuildReceive(a1, a2, a3, a4) end
			return
		end
		due = (GetTime and GetTime() or 0) + 15
	end)
	local acc = 0
	f:SetScript("OnUpdate", function(_, elapsed)
		acc = acc + (elapsed or 0)
		if acc < 30 then return end   -- (twice a minute is plenty: a week's goal)
		acc = 0
		if not ns.db then return end
		local t = GetTime and GetTime() or 0
		pcall(ns.GuildSend, due ~= nil and t >= due)
		if due and t >= due then due = nil end
		pcall(ns.GuildCheck)
	end)
end
