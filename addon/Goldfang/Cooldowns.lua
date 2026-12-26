-- Money cooldowns across your characters (2026-12-21, the rival research's build list #3: most rival profession addons
-- track transmutes and Mooncloth on every alt and say when they're ready; Goldfang only showed "one every 2 days" on the
-- craft). Each character notes when its cooldown crafts are ready again (the game's own cooldown, read at login, after a
-- craft and with the profession window open); Details > Characters lists them for every character, Today has a line
-- when one is ready, and the chat says so once per cooldown. The worth is the craft's price over its mats.
-- The transmutes share one timer (Forever's own tables, read 2026-12-24: all in cooldown group 310, 47 hours for the bars
-- and 23 for the essences; tools/cooldowns.py): the game gives each the same end, and crafts that end together are one row.
local _, ns = ...

-- ns.Later(key, secs, fn): fn once, secs from now; asked again before then, still once (a burst of events: one read
-- after it). On a hidden frame's own clock, shown only while something waits, so the game's timer list stays as it was
-- (Cooldowns.lua, Holdings.lua and Sales.lua, 2026-12-21). ns.LaterNow: everything waiting, now (tests, logout)
local laterDue, laterFn = {}, {}
local laterFrame = CreateFrame("Frame")
laterFrame:Hide()
-- (what's due is listed first: a function may ask for another, and a table can't be added to while it's gone through. An
-- error goes to the error handler, so it's in your error list, and the rest still run)
local function runDue(all)
	local now, due = GetTime(), nil
	for k, at in pairs(laterDue) do
		if all or now >= at then
			due = due or {}
			due[#due + 1] = k
		end
	end
	for _, k in ipairs(due or {}) do
		local fn = laterFn[k]
		laterDue[k], laterFn[k] = nil, nil
		local ok, e = pcall(fn)
		local h = not ok and geterrorhandler and geterrorhandler()
		if h then pcall(h, e) end
	end
	if not next(laterDue) then laterFrame:Hide() end
end
laterFrame:SetScript("OnUpdate", function() runDue(false) end)
function ns.Later(key, secs, fn)
	if laterDue[key] then return end
	laterDue[key], laterFn[key] = GetTime() + secs, fn
	laterFrame:Show()
end
function ns.LaterNow() runDue(true) end

-- the game's recipe data for Forever (1.60.1): the crafts on a cooldown of 20 hours or more. out: what it makes;
-- mats: {item = count}; h: the cooldown in hours. "salt": the Salt Shaker, an item you use (3 days)
local CRAFTS = {
	[17187] = { out = 12360, mats = { [12359] = 1, [12363] = 1 }, h = 47, transmute = true },   -- Arcanite
	[17559] = { out = 7078, mats = { [7082] = 1 }, h = 23, transmute = true },
	[17560] = { out = 7076, mats = { [7078] = 1 }, h = 23, transmute = true },
	[17561] = { out = 7080, mats = { [7076] = 1 }, h = 23, transmute = true },
	[17562] = { out = 7082, mats = { [7080] = 1 }, h = 23, transmute = true },
	[17563] = { out = 7080, mats = { [12808] = 1 }, h = 23, transmute = true },
	[17564] = { out = 12808, mats = { [7080] = 1 }, h = 23, transmute = true },
	[17565] = { out = 7076, mats = { [12803] = 1 }, h = 23, transmute = true },
	[17566] = { out = 12803, mats = { [7076] = 1 }, h = 23, transmute = true },
	[1317279] = { out = 251290, mats = { [248819] = 1, [251291] = 1 }, h = 47, transmute = true },   -- (Forever's own)
	[18560] = { out = 14342, mats = { [14256] = 2 }, h = 95, prof = "Tailoring" },   -- Mooncloth
	salt = { item = 15846, out = 15409, mats = { [8150] = 1 }, h = 71, name = "Salt Shaker" },
}
-- (the game's names, when it hasn't given its own yet)
local NAMES = { [17187] = "Transmute: Arcanite", [17559] = "Transmute: Air to Fire", [17560] = "Transmute: Fire to Earth",
	[17561] = "Transmute: Earth to Water", [17562] = "Transmute: Water to Air", [17563] = "Transmute: Undeath to Water",
	[17564] = "Transmute: Water to Undeath", [17565] = "Transmute: Life to Earth", [17566] = "Transmute: Earth to Life",
	[18560] = "Mooncloth" }

local function spellName(spell)
	local c = CRAFTS[spell]
	if c and c.name then return c.name end
	local n = C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(spell)
	return n or NAMES[spell]
end

local function knows(spell)
	if type(spell) ~= "number" then return false end
	if ns.RecipeKnown and ns.RecipeKnown(spell) then return true end   -- (the profession window's list: Crafting.lua)
	local ok, yes = pcall(function()
		return (IsPlayerSpell and IsPlayerSpell(spell)) or (C_SpellBook and C_SpellBook.IsSpellKnown and C_SpellBook.IsSpellKnown(spell))
	end)
	return ok and yes and true or false
end

-- seconds left from the game's start and duration (0: ready); nil when it won't say (or it's a secret value, in a fight).
-- A start from before the PC was last started comes wrapped round, 2^32 ms ahead (2026-12-21, the review: these last
-- days, so a transmute said 49 days after a restart)
local function leftOf(start, dur)
	if start == nil or dur == nil or (ns.Secret and (ns.Secret(start) or ns.Secret(dur))) then return nil end
	if start == 0 or dur <= 2 then return 0 end   -- (the global cooldown isn't the craft's)
	local now = GetTime()
	if start > now + 60 then start = start - 4294967.296 end
	return math.max(0, start + dur - now)
end

local function spellLeft(spell)
	local t = C_Spell and C_Spell.GetSpellCooldown and C_Spell.GetSpellCooldown(spell)
	if type(t) ~= "table" then return nil end
	return leftOf(t.startTime, t.duration)
end

local function itemLeft(item)
	local f = C_Container and C_Container.GetItemCooldown
	if not f then return nil end
	local start, dur = f(item)
	return leftOf(start, dur)
end

local function count(item)
	local f = C_Item and C_Item.GetItemCount
	return f and (f(item, true) or 0) or 0
end

local function mine()
	if not ns.db then return nil end
	ns.db.cooldowns = ns.db.cooldowns or {}
	local key = ns.CharKey()
	ns.db.cooldowns[key] = ns.db.cooldowns[key] or {}
	return ns.db.cooldowns[key]
end

-- a craft's profession dropped. Nothing listed means the skills aren't loaded yet, unless the note of your professions
-- (Professions.lua) says this character has none of it either
local function droppedProfessions()
	local list, have = ns.MyProfessions and ns.MyProfessions() or {}, {}
	for _, p in ipairs(list) do have[p.name] = true end
	if #list == 0 then
		have = ns.db.profs and ns.db.profs[ns.CharKey()]
	end
	return function(c)
		local prof = c.transmute and "Alchemy" or c.prof
		return prof ~= nil and have ~= nil and not have[prof]
	end
end

-- this character's cooldowns now: the crafts it knows (or was seen to know in its profession window) and the Salt
-- Shaker if it carries one. known: spells the profession window listed this time
function ns.NoteCooldowns(known)
	local t = mine()
	if not t then return end
	local now = time()
	local dropped = droppedProfessions()
	for spell, c in pairs(CRAFTS) do
		local left
		if dropped(c) then
			t[spell] = nil
		elseif c.item then
			left = count(c.item) > 0 and itemLeft(c.item) or nil
		elseif t[spell] or knows(spell) or (known and known[spell]) then
			left = spellLeft(spell)
		end
		if known and known[spell] ~= nil and known[spell] ~= true then left = known[spell] end   -- (the window's own number)
		-- (one that's ready keeps the time it became ready: 2026-12-21, the review: each read put it at now, so with a
		-- craft ready every spell you cast made the chat say it again a minute later)
		if left and not (left == 0 and t[spell] and t[spell] <= now) then t[spell] = math.floor(now + left + 0.5) end
		if c.item and count(c.item) == 0 then t[spell] = nil end   -- (no shaker any more)
	end
	if not next(t) then ns.db.cooldowns[ns.CharKey()] = nil end
end

-- the profession window: the cooldown crafts it lists, with the game's seconds left. Forever's window is
-- C_TradeSkillUI's (recipe id = the craft's spell, as Crafting.lua reads it); the old list as a fallback
local function fromWindow()
	local T = C_TradeSkillUI
	if T and T.GetRecipeInfo and T.GetRecipeCooldown then
		if (T.IsTradeSkillLinked and T.IsTradeSkillLinked()) or (T.IsTradeSkillGuild and T.IsTradeSkillGuild()) then return end
		local known = {}
		for spell, c in pairs(CRAFTS) do
			local info = not c.item and T.GetRecipeInfo(spell)
			if info and info.learned then
				local left = T.GetRecipeCooldown(spell)
				known[spell] = (type(left) == "number" and left > 0) and left or 0
			end
		end
		if next(known) then ns.NoteCooldowns(known) end
		return
	end
	if not (GetNumTradeSkills and GetTradeSkillInfo) then return end
	local byName = {}
	for spell, c in pairs(CRAFTS) do
		if not c.item then
			local n = spellName(spell)
			if n then byName[n] = spell end
		end
	end
	local known = {}
	for i = 1, GetNumTradeSkills() or 0 do
		local name, kind = GetTradeSkillInfo(i)
		local spell = kind ~= "header" and name and byName[name]
		if spell then
			local left = GetTradeSkillCooldown and GetTradeSkillCooldown(i)
			known[spell] = (left and left > 0) and left or 0
		end
	end
	if next(known) then ns.NoteCooldowns(known) end
end

local function worth(c)
	local out = ns.Price and ns.Price(c.out)
	if not out then return nil end
	local mats = 0
	for item, q in pairs(c.mats or {}) do
		local p = ns.Price(item)
		if not p then return nil end   -- (a mat with no price: no guess at what's left over)
		mats = mats + p * q
	end
	return out - mats
end

local function charName(key) return (type(key) == "string" and key:match("^(.-) %- ")) or key end

local function sameWorld(key)
	if key == ns.CharKey() then return true end
	if ns.Gone(charName(key)) then return false end   -- (a character you deleted: its cooldowns were still called out)
	local r = ns.db and ns.db.chars and ns.db.chars[key]
	return not r or not ns.RowRuleset or (ns.RowRuleset(r) or "Normal") == (ns.Ruleset() or "Normal")
end

local function inWords(secs)
	if secs >= 86400 then
		local d, h = math.floor(secs / 86400), math.floor((secs % 86400) / 3600)
		return string.format("%d day%s%s", d, d == 1 and "" or "s", h > 0 and string.format(" %d hour%s", h, h == 1 and "" or "s") or "")
	end
	local h, m = math.floor(secs / 3600), math.floor((secs % 3600) / 60)
	if h > 0 then return string.format("%d hour%s%s", h, h == 1 and "" or "s", m > 0 and string.format(" %d min", m) or "") end
	return string.format("%d min", math.max(1, m))
end

-- every character's cooldowns, as rows: { char, key, names = {...}, best = name, value, readyAt, ready }. Crafts ending
-- together are one row (a shared timer); ready transmutes are one row too, named by the one that pays most
function ns.CooldownList()
	local out, now = {}, time()
	for key, t in pairs(ns.db and ns.db.cooldowns or {}) do
		if type(t) == "table" and sameWorld(key) then
			local groups = {}
			for spell, at in pairs(t) do
				local c = CRAFTS[spell]
				if c then
					local ready = at <= now
					local g
					for _, x in ipairs(groups) do
						if (ready and x.ready and c.transmute and x.transmute) or (not ready and not x.ready and math.abs(x.readyAt - at) <= 60) then
							g = x
							break
						end
					end
					if not g then
						g = { char = charName(key), key = key, names = {}, readyAt = at, ready = ready, transmute = c.transmute }
						groups[#groups + 1] = g
					end
					local v, n = worth(c), spellName(spell) or "a cooldown craft"
					g.names[#g.names + 1] = n
					g.readyAt = math.min(g.readyAt, at)
					if not g.best or (v or -1e12) > (g.value or -1e12) then g.best, g.value, g.item = n, v, c.out end
				end
			end
			for _, g in ipairs(groups) do
				table.sort(g.names)
				out[#out + 1] = g
			end
		end
	end
	table.sort(out, function(a, b)
		if a.ready ~= b.ready then return a.ready end
		if a.readyAt ~= b.readyAt then return a.readyAt < b.readyAt end
		return a.char .. a.best < b.char .. b.best
	end)
	return out
end

local function label(g)
	if #g.names > 1 and g.ready then
		return g.best .. string.format(" (or %d other transmute%s)", #g.names - 1, #g.names == 2 and "" or "s")
	end
	if #g.names > 1 then return g.best .. string.format(" (and %d more on the same timer)", #g.names - 1) end
	return g.best
end

-- Details > Characters: the cooldowns first, for every character
function ns.CooldownItems()
	local list = ns.CooldownList()
	if #list == 0 then return {} end
	local items = { { header = "Cooldowns", note = "crafts you can make once every day or more, on each character" } }
	local now = time()
	for _, g in ipairs(list) do
		local worthWords = (g.value and g.value > 0) and ("worth " .. ns.UI.PlainShort(g.value) .. " over its mats") or nil
		items[#items + 1] = { title = label(g) .. " · " .. g.char, item = g.item,
			sub = (g.ready and "Ready now" or ("Ready in " .. inWords(g.readyAt - now))) .. (worthWords and (" · " .. worthWords) or ""),
			value = (g.value and g.value > 0) and ns.UI.Coin(g.value, true) or nil,
			pill = g.ready and "ready" or nil, pillStyle = "good", dim = not g.ready,
			tip = table.concat(g.names, "\n") .. "\n\nGoldfang reads the game's own cooldown when you log in on " .. g.char ..
				", after a craft, and with the profession window open." }
	end
	return items
end

-- Today: one line when any is ready
function ns.CooldownTodayRow()
	local ready = {}
	for _, g in ipairs(ns.CooldownList()) do
		if g.ready then ready[#ready + 1] = g end
	end
	if #ready == 0 then return nil end
	local words, total = {}, 0
	for i, g in ipairs(ready) do
		if i <= 2 then words[#words + 1] = g.best .. " on " .. g.char end
		total = total + math.max(0, g.value or 0)
	end
	return { title = string.format("Cooldowns ready (%d)", #ready), icon = "Interface\\Icons\\INV_Misc_PocketWatch_01",
		sub = table.concat(words, " · ") .. (#ready > 2 and string.format(" · and %d more", #ready - 2) or ""), value = total > 0 and ns.UI.Coin(total, true) or nil,
		click = "Click: Details > Characters.", onClick = function() if ns.ShowDetails then ns.ShowDetails("characters") end end }
end

-- the chat says each ready cooldown once (a cooldown you leave for a week isn't said every login)
function ns.SayCooldowns()
	if not ns.db or ns.db.settings.cooldownNotes == false then return end
	ns.db.cooldownSaid = ns.db.cooldownSaid or {}
	local said, words = ns.db.cooldownSaid, {}
	for _, g in ipairs(ns.CooldownList()) do
		local k = g.key .. ":" .. (g.transmute and "transmute" or g.best)
		if g.ready and said[k] ~= g.readyAt then
			said[k] = g.readyAt
			words[#words + 1] = g.best .. " on " .. g.char
		end
	end
	if #words > 0 and ns.Print then
		ns.Print("ready again: " .. table.concat(words, ", ") .. ". Details > Characters lists every cooldown.")
	end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "TRADE_SKILL_SHOW", "TRADE_SKILL_UPDATE", "TRADE_SKILL_LIST_UPDATE", "UNIT_SPELLCAST_SUCCEEDED", "BAG_UPDATE_COOLDOWN" }) do
	pcall(f.RegisterEvent, f, e)
end
-- (not in a fight: nothing here can be crafted in one, and every spell you cast asks)
local function soon()
	if InCombatLockdown and InCombatLockdown() then return end
	ns.Later("cooldowns", 1, ns.NoteCooldowns)
end
f:SetScript("OnEvent", function(_, event, unit)
	if not ns.db then return end
	if event == "PLAYER_LOGIN" then
		pcall(ns.NoteCooldowns)
		ns.Later("cooldownsSay", 5, ns.SayCooldowns)
	elseif event:find("^TRADE_SKILL") then
		-- (the list sends this on every filter and craft: one read after them, as Crafting.lua does)
		ns.Later("cooldownsWindow", 0.5, fromWindow)
	elseif event == "UNIT_SPELLCAST_SUCCEEDED" then
		if unit == "player" then soon() end
	else
		soon()
	end
end)

-- (a cooldown that ends while you play: looked at once a minute, on this frame's own clock)
local waited = 0
f:SetScript("OnUpdate", function(_, elapsed)
	waited = waited + (elapsed or 0)
	if waited < 60 then return end
	waited = 0
	if ns.db and ns.db.cooldowns then pcall(ns.SayCooldowns) end
end)
