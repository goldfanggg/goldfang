-- Goldfang core: saved data, session and gold tracking, gathering log, deposit log, slash commands.
-- Read-only observer: it never buys, posts, cancels, moves items or sends anything anywhere.
local addonName, ns = ...
-- (Goldfang Guide, the levelling guide's own addon, shares this namespace: its Link.lua. 2026-11-29, the split)
GoldfangNS = ns
-- the companion's files this version can't read, left out before anything uses them (Formats.lua, 2026-12-07)
if ns.CheckDataFormats then ns.CheckDataFormats() end

local GetMoney, GetTime, time, floor = GetMoney, GetTime, time, math.floor
local DB_VERSION = 1
local KEEP_SECONDS = 60 * 86400   -- the pipeline keeps long-term history; the addon keeps 60 days
local HEAVY_DAYS = 14              -- per-minute, loot-window and gathering rows (many per hour of play; 21 until the
                                   -- 2026-11-29 memory pass, the owner: "do the memory follow-up too")
-- ...and at most HEAVY_MAX of each (2026-11-27: 20,000 and 15,000, ~10 MB at the caps; the companion reads them hourly)
local HEAVY_MAX = 5000
-- (auction outcomes had no cap, only their 60 days: the newest this many, 50 a day over those days. The companion keeps
-- every one it has read, for the advice scorecard; the trophies count up to 100. 2026-12-22)
local OUTCOMES_MAX = 3000
-- ...but what the companion has already copied into its database (Data.lua's copied: each character's newest row of
-- each log it has) goes once it's COPIED_KEEP old: the week a guild goal and the bounty look back over stays
-- (2026-12-10, the owner: "do all" of the memory cuts; two weeks of each was ~1.4 MB on the owner's account)
local COPIED_KEEP = 8 * 86400
-- (a copied session past that stays SESSION_KEEP all the same, as a string of what the weekly card and your gold an hour
-- read, db.oldSessions: last week's card reaches back 14 days, your gold an hour too. 2026-12-22, the product review:
-- with the companion, the card lost the week's first days)
local SESSION_KEEP = 15 * 86400
-- live prices (the AH's cheapest, from price scans and Snipe): the last LIVE_DAYS, the LIVE_MAX most recent items.
-- Snipe auto-scan sees every item on the AH, so unpruned it reached 6,400 items (~1 MB) by 2026-11-16; the companion
-- keeps the full history in its database.
local LIVE_DAYS, LIVE_MAX = 7, 2500   -- (4,000 until the 2026-11-29 memory pass: ~690 KB over two rulesets)
-- Each is a string, "price:at" or "price:at:qty" (2026-11-21 memory pass, the owner: "do the live prices too": a table
-- each was ~220 bytes, 0.9 MB for 4,000). Read and write them with ns.Live and ns.SetLive; older saved data (a table
-- each) is turned into strings at login, and ns.Live still reads a table.
local function liveString(price, at, q)
	price, at = floor(tonumber(price) or 0), floor(tonumber(at) or 0)
	if price <= 0 or at <= 0 then return nil end
	q = tonumber(q)
	return q and string.format("%d:%d:%d", price, at, floor(q)) or string.format("%d:%d", price, at)
end

-- The activity log's rows, a string each (2026-11-27, the owner: "go ahead with the memory fixes"): a table each was
-- ~650 bytes, and 1,916 minutes and 1,158 loot windows were 1.8 MB of the 10.6 MB after login. Fields ";"-separated,
-- an empty one nil; a loot window's items and mobs "id:n,id:n". Older saved data, a table a row, is made strings at
-- login (below); ns.MinuteRow and ns.LootRow read either, as the companion's wowgold.ingest does
local function field(v) return v == nil and "" or tostring(v) end
local function idCounts(t)
	if type(t) ~= "table" then return "" end
	local out = {}
	for id, n in pairs(t) do out[#out + 1] = tostring(id) .. ":" .. tostring(n) end
	table.sort(out)
	return table.concat(out, ",")
end
local function splitRow(s)
	local out, i = {}, 0
	for f in (s .. ";"):gmatch("([^;]*);") do i = i + 1; out[i] = f end
	return out
end
local function num(v) return v and v ~= "" and tonumber(v) or nil end
local function text(v) return v and v ~= "" and v or nil end
local function countsOf(v)
	if not v or v == "" then return nil end
	local t = {}
	for id, n in v:gmatch("(%d+):([%d.]+)") do t[tonumber(id)] = tonumber(n) end
	return t
end
-- 2026-12-07 (dungeon runs: rested XP and group size apart from the game's rates): rx the rested XP used (the pool's
-- drop: the kills' bonus), g the group's size (1 solo), gi in an instance the members in it with you; added at the end,
-- empty when unknown, and the empty ones at the end left off (older readers ignore what's after their last field)
function ns.MinuteString(r)
	return (table.concat({ field(r.t), field(r.c), field(r.f), field(r.x), field(r.m), field(r.z), field(r.d), field(r.s),
		field(r.tp), field(r.sn), field(r.op), field(r.rx), field(r.g), field(r.gi) }, ";"):gsub(";+$", ""))
end
function ns.MinuteRow(r)
	if type(r) ~= "string" then return r end
	local f = splitRow(r)
	return { t = num(f[1]), c = text(f[2]), f = num(f[3]), x = num(f[4]), m = num(f[5]), z = text(f[6]), d = num(f[7]),
		s = num(f[8]), tp = num(f[9]), sn = num(f[10]), op = num(f[11]), rx = num(f[12]), g = num(f[13]), gi = num(f[14]) }
end
function ns.LootString(r)
	return table.concat({ field(r.t), field(r.c), field(r.k), field(r.coin), field(r.z), idCounts(r.items), idCounts(r.n) }, ";")
end
function ns.LootRow(r)
	if type(r) ~= "string" then return r end
	local f = splitRow(r)
	return { t = num(f[1]), c = text(f[2]), k = text(f[3]), coin = num(f[4]), z = text(f[5]), items = countsOf(f[6]) or {},
		n = countsOf(f[7]) }
end
-- a row's time, any list's (a session's start)
-- the rows the companion has copied (Data.lua's copied), once COPIED_KEEP old, and the scans it has but the newest
-- merchants' prices seen (Vendor.lua): a month's worth is all the companion's vendor price check uses
function ns.PruneMerchantSeen(db, now)
	if type(db.merchantSeen) ~= "table" then return end
	for id, v in pairs(db.merchantSeen) do
		local t = type(v) == "string" and tonumber(v:match("^[^:]*:[^:]*:(%d+)"))
		if not t or now - t > 30 * 86400 then db.merchantSeen[id] = nil end
	end
end

-- what vendors have (Vendor.lua): the VENDORS_KEPT you visited last, two months at most
local VENDORS_KEPT = 120
function ns.PruneVendorStock(db, now)
	if type(db.vendorStock) ~= "table" then return end
	local l = {}
	for npc, v in pairs(db.vendorStock) do
		local t = type(v) == "string" and tonumber(v:match("^(%d+):"))
		if t and now - t <= 60 * 86400 then l[#l + 1] = { npc, t } else db.vendorStock[npc] = nil end
	end
	table.sort(l, function(a, b) return a[2] > b[2] end)
	for i = VENDORS_KEPT + 1, #l do db.vendorStock[l[i][1]] = nil end
end

-- "start;stop;startMoney;stopMoney;fieldMoney;loot;ownMoney;char" (the name last: it has spaces)
local function oldString(s, log)
	local loot = s.lootWorth
	if not loot then   -- (guarded: this runs as the addon loads)
		local ok, v = pcall(ns.LootEarned, s.char, s.start, s.stop, log)
		loot = ok and math.floor(v) or 0
	end
	return string.format("%d;%d;%d;%d;%d;%d;%d;%s", s.start, s.stop or s.last or s.start, s.startMoney or 0,
		s.stopMoney or s.lastMoney or s.startMoney or 0, s.fieldMoney or 0, loot, s.ownMoney or 0, s.char)
end
function ns.OldSession(r)
	local start, stop, m0, m1, field, loot, own, char = tostring(r):match("^(%d+);(%d+);(%d+);(%d+);(%-?%d+);(%d+);(%-?%d+);(.*)$")
	if not start then return nil end
	return { start = tonumber(start), stop = tonumber(stop), startMoney = tonumber(m0), stopMoney = tonumber(m1),
		fieldMoney = tonumber(field), lootWorth = tonumber(loot), ownMoney = tonumber(own), char = char }
end

function ns.PruneCopied(db, now)
	if db.oldSessions then
		local out = {}
		for _, r in ipairs(db.oldSessions) do
			if (tonumber(tostring(r):match("^%d+")) or 0) >= (now or time()) - SESSION_KEEP then out[#out + 1] = r end
		end
		db.oldSessions = #out > 0 and out or nil
	end
	local cp = ns.data and ns.data.copied
	if type(cp) ~= "table" then return end
	local chars = type(cp.chars) == "table" and cp.chars or {}
	local cutoff = (now or time()) - COPIED_KEEP
	local function name(c) return c and (tostring(c):gsub(" %- .*$", "")) or nil end
	local function keep(list, key, who)
		if type(list) ~= "table" then return end
		local out = {}
		for _, r in ipairs(list) do
			local t = ns.RowTime(r) or 0
			local c = chars[name(who(r)) or ""]
			if not (t < cutoff and c and c[key] and t <= c[key]) then out[#out + 1] = r end
		end
		if #out == #list then return end
		for i = 1, #list do list[i] = nil end
		for i, r in ipairs(out) do list[i] = r end
	end
	local function field2(r) return type(r) == "string" and r:match("^[^;]*;([^;]*)") or (type(r) == "table" and r.c) or nil end
	-- (sessions, quest turn-ins and deposits too, 2026-12-11; an open session never: it's the one you're playing)
	local function charOf(r) return type(r) == "table" and (r.char or r.c) or nil end
	-- (sessions first: what a session looted is worked out from the loot log while it's still there)
	if type(db.sessions) == "table" then
		local out = {}
		for _, s in ipairs(db.sessions) do
			local c = type(s) == "table" and s.stop and chars[name(s.char) or ""]
			if c and c.s and s.start and s.start < cutoff and s.start <= c.s then
				-- (a moment's session with no money either way, a /reload's: nothing to keep)
				if s.start >= (now or time()) - SESSION_KEEP and (s.stop - s.start >= 60 or (s.fieldMoney or 0) ~= 0) then
					db.oldSessions = db.oldSessions or {}
					db.oldSessions[#db.oldSessions + 1] = oldString(s, db.loot or {})
				end
			else
				out[#out + 1] = s
			end
		end
		if #out ~= #db.sessions then
			for i = 1, math.max(#db.sessions, #out) do db.sessions[i] = out[i] end
		end
	end
	keep(db.minutes, "m", field2)
	keep(db.loot, "l", field2)
	keep(db.gathered, "g", function(r) return type(r) == "table" and r.char or nil end)
	keep(db.quests, "q", charOf)
	keep(db.deposits, "d", charOf)
	-- scans: the companion's has them; the newest stays (the AH panel's last look)
	if type(db.scans) == "table" and #db.scans > 1 and type(cp.scans) == "table" then
		local have = {}
		for _, t in ipairs(cp.scans) do have[t] = true end
		local newest, out = 0, {}
		for _, s in ipairs(db.scans) do newest = math.max(newest, s.t or 0) end
		for _, s in ipairs(db.scans) do if (s.t or 0) == newest or not have[s.t] then out[#out + 1] = s end end
		for i = 1, #db.scans do db.scans[i] = nil end
		for i, s in ipairs(out) do db.scans[i] = s end
	end
end

function ns.RowTime(r)
	if type(r) == "string" then return tonumber(r:match("^(%d+)")) end
	return type(r) == "table" and (r.start or r.t) or nil
end
local function liveParse(l)
	if type(l) == "string" then
		local p, at, q = l:match("^(%d+):(%d+):?(%d*)$")
		if p then return tonumber(p), tonumber(at), tonumber(q) end
	elseif type(l) == "table" then
		return tonumber(l.price), tonumber(l.at), tonumber(l.q)
	end
end

-- the AH prices seen on the ruleset you're on (2026-11-27: each ruleset has its own auction houses): db.live the Normal
-- ruleset's (as before the split), db.liveSets[ruleset] each other's, the other faction's too (ns.SettleHouse). make: create it if it isn't there
function ns.LiveTable(make)
	local db = ns.db
	if not db then return nil end
	local rs = ns.HouseKey and ns.HouseKey() or "Normal"
	if rs == "Normal" then
		if make then db.live = db.live or {} end
		return db.live
	end
	if make then
		db.liveSets = db.liveSets or {}
		db.liveSets[rs] = db.liveSets[rs] or {}
	end
	return db.liveSets and db.liveSets[rs]
end

-- the AH's cheapest we saw for an item: price, when (time()), how many were listed (price scans only); nil if none
function ns.Live(itemID)
	local live = ns.LiveTable()
	if not (live and itemID) then return nil end
	return liveParse(live[itemID])
end
function ns.SetLive(itemID, price, at, q)
	if not (itemID and ns.db) then return end
	local s = liveString(price, at or time(), q)
	if not s then return end
	ns.LiveTable(true)[itemID] = s
end

ns.events = CreateFrame("Frame")
ns.handlers = {}
ns.openInteractions = 0

-- ------------------------------------------------------------------------- the game's answers, kept a moment
-- (2026-12-05, the owner's profiler running round the Barrens at level 21 with a full log: Goldfang over 1 ms 155 times
-- in 30 s. The quest log, the quests you've done, the client's language and your name were asked of the game again and
-- again: in the dry run's three minutes 62,000 quest log calls, 41,000 done-quest checks, 33,000 language checks; a
-- guide pass alone asked ~4,800 done-quest questions.) ns.KeptKey(): the same value while nothing can have changed, so
-- what was asked can be kept under it: a quest event (the log, a quest taken, handed in or dropped, a level, a new zone),
-- KEEP_FRAMES frames or KEEP_SECS seconds starts a new one (the game flags a quest done a moment after it's handed in,
-- with no event). nil until a frame has been drawn (a test calling functions directly): then nothing's kept
local KEEP_FRAMES, KEEP_SECS = 30, 1
local keptKey, keptFrames, keptFrom, keptAt = nil, 0, 0, 0   -- (keptKey: nil till the first frame)
do
	local kf = CreateFrame("Frame")
	for _, e in ipairs({ "QUEST_LOG_UPDATE", "UNIT_QUEST_LOG_CHANGED", "QUEST_ACCEPTED", "QUEST_REMOVED", "QUEST_TURNED_IN",
		"QUEST_WATCH_UPDATE", "PLAYER_LEVEL_UP", "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "PLAYER_LOGIN" }) do
		pcall(kf.RegisterEvent, kf, e)
	end
	kf:SetScript("OnEvent", function() if keptKey then keptKey, keptFrom = keptKey + 1, keptFrames; ns.keptKey = keptKey end end)
	kf:SetScript("OnUpdate", function()   -- (the moment's end looked at once a frame: ns.KeptKey is asked thousands of times)
		keptFrames = keptFrames + 1
		local now = GetTime and GetTime() or 0
		if not keptKey or keptFrames - keptFrom >= KEEP_FRAMES or now - keptAt >= KEEP_SECS or now < keptAt then
			keptKey, keptFrom, keptAt = (keptKey or 0) + 1, keptFrames, now
			ns.keptKey = keptKey   -- (the same, as a field: the hottest callers read it without a call)
		end
	end)
end
function ns.KeptKey() return keptKey end
function ns.KeptChanged() if keptKey then keptKey, keptFrom = keptKey + 1, keptFrames; ns.keptKey = keptKey end end   -- (what the events don't tell)

-- ------------------------------------------------------------------------- helpers

-- "1,240" (the website and the companion write it so; the addon said 1240g, 2026-12-22)
function ns.Commas(n)
	if n < 1000 then return n end
	local s = string.format("%.0f", n)
	return (s:reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", ""))
end

function ns.Money(copper)
	if not copper then return "-" end
	copper = floor(copper + 0.5)
	local sign = ""
	if copper < 0 then sign, copper = "-", -copper end
	local g, s, c = floor(copper / 10000), floor(copper / 100) % 100, copper % 100
	if g > 0 then
		return string.format("%s%sg %02ds %02dc", sign, ns.Commas(g), s, c)
	elseif s > 0 then
		return string.format("%s%ds %02dc", sign, s, c)
	end
	return string.format("%s%dc", sign, c)
end

-- For the summary: gold amounts drop the copper ("9g 83s"); under 1g it's ns.Money.
function ns.MoneyShort(copper)
	if not copper then return "-" end
	if math.abs(copper) < 10000 then return ns.Money(copper) end
	local sign = copper < 0 and "-" or ""
	local s = floor(math.abs(copper) / 100 + 0.5)
	return string.format("%s%sg %02ds", sign, ns.Commas(floor(s / 100)), s % 100)
end

-- an estimate, in copper, to what it's worth saying: whole gold from 10g, 10 silver from 1g, a silver from 10s
-- ("about 12g 86s an hour" claimed more than any estimate knows; 2026-12-22, the product review)
function ns.RoundAbout(c)
	c = c or 0
	local by = c >= 100000 and 10000 or c >= 10000 and 1000 or c >= 1000 and 100 or 1
	return floor(c / by + 0.5) * by
end
function ns.MoneyAbout(c) return ns.MoneyApprox(ns.RoundAbout(c)) end

-- how long ago a time was: "just now" (under a minute, or a PC clock behind it), "12 min ago", "3h ago", "2d ago"; "a while
-- ago" for no time (2026-12-08: four ways, one in minutes only, "1440 min ago" for a day; two callers asked for this
-- one before it was here and always said "a while")
function ns.Ago(t)
	if not t then return "a while ago" end
	local s = time() - t
	if s < 60 then return "just now" end
	if s >= 86400 then return floor(s / 86400) .. "d ago" end
	if s >= 3600 then return floor(s / 3600) .. "h ago" end
	return floor(s / 60) .. " min ago"
end

-- "1g 20s", "50s", "75c", "2g", "0" -> copper (nil if unreadable)
function ns.ParseMoney(str)
	-- (the no-break spaces first: lower() and %s can change one of their bytes alone, by the machine's locale)
	str = (str or ""):gsub("\194\160", ""):gsub("\226\128[\137\175]", ""):lower():gsub("%s+", "")
	-- (thousands marks, "1,000g" or "1.000g": only before three digits, so "1.5g" stays unreadable)
	local n
	repeat str, n = str:gsub("([1-9]%d*)[,.](%d%d%d)%f[%D]", "%1%2") until n == 0
	if str == "" then return nil end
	if str:match("^%d+$") then return tonumber(str) * 10000 end   -- bare number = gold
	local total, matched = 0, false
	for n, unit in str:gmatch("(%d+)([gsc])") do
		matched = true
		total = total + tonumber(n) * (unit == "g" and 10000 or unit == "s" and 100 or 1)
	end
	if not matched or str:gsub("%d+[gsc]", "") ~= "" then return nil end
	return total
end

-- The game's item functions where the client has them (2026-12-06 in game, the owner: "this quest requires you to use the
-- item but the guide isn't telling me to or giving me an action button"; the Horn of Echeyakee. Forever's client has the
-- C_Item ones and not the old globals: GetItemSpell was nil, so no quest item ever had a use and the item button never
-- showed; as GetItemCooldown, 2026-11-28, Travel.lua). Looked up when called (tests and the client set them late)
function ns.ItemInfo(item)
	local f = C_Item and C_Item.GetItemInfo
	if f then return f(item) end
end
function ns.ItemSpell(item)
	local f = C_Item and C_Item.GetItemSpell
	if f then return f(item) end
end
function ns.ItemIcon(item)
	local f = C_Item and C_Item.GetItemIconByID
	if f then return f(item) end
end

-- An item's name: the pipeline's, else the game's (once the client has seen the item), else "item 1234".
function ns.ItemName(itemID)
	local d = ns.data
	local n = d and d.names and d.names[itemID]
	-- the pipeline's "item 1234" (an item Blizzard's API doesn't know) is no name: ask the game
	if n and not n:match("^item %d+$") then return n end
	local get = (C_Item and C_Item.GetItemNameByID) or (C_Item and C_Item.GetItemInfo)
	local ok = function(g) return type(g) == "string" and not (issecretvalue and issecretvalue(g)) and g ~= "" end
	local g = get and get(itemID)
	if ok(g) then return g end
	-- not loaded yet: ask the game for it, and show the name once it comes (2026-11-23: a new character's vendor sales
	-- read "item 4917" on Review; the game names any item, it just hadn't fetched that one)
	if C_Item and C_Item.RequestLoadItemDataByID and type(itemID) == "number" then
		pcall(C_Item.RequestLoadItemDataByID, itemID)
		ns.namesAsked = ns.namesAsked or {}
		ns.namesAsked[itemID] = true
		g = get(itemID)
		if ok(g) then return g end
	end
	return n or ("item " .. itemID)
end
-- a planned craft's name: the game's, else the plan's own till the game has it
function ns.CraftName(c)
	local n = ns.ItemName(c.item)
	return (type(n) ~= "string" or n:match("^item %d+$")) and c.name or n
end

-- a name asked for above has come: the windows on screen again (once, a moment later: items come in bursts)
do
	local nf, due = CreateFrame("Frame"), false
	pcall(nf.RegisterEvent, nf, "GET_ITEM_INFO_RECEIVED")
	pcall(nf.RegisterEvent, nf, "ITEM_DATA_LOAD_RESULT")
	nf:SetScript("OnEvent", function(_, _, itemID)
		if not (ns.namesAsked and itemID and ns.namesAsked[itemID]) then return end
		ns.namesAsked[itemID] = nil
		if due or not (C_Timer and C_Timer.After) then return end
		due = true
		C_Timer.After(0.5, function()
			due = false
			if GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown() and ns.RefreshDetails then pcall(ns.RefreshDetails) end
			-- (each does nothing while its panel is closed. 2026-12-24: the auction house, mail and vendor panels kept "item 3611")
			for _, k in ipairs({ "RefreshTracker", "RefreshAH", "RefreshMail", "RefreshVendor", "ProfCoachRefresh" }) do
				if ns[k] then pcall(ns[k]) end
			end
		end)
	end)
end

function ns.Print(msg)
	msg = tostring(msg)
	if ns.gfTaken then msg = msg:gsub("/gf%f[^%w]", "/goldfang") end   -- (another addon has /gf: ns.ClaimShortSlash)
	DEFAULT_CHAT_FRAME:AddMessage("|cffd4af37Goldfang|r: " .. msg)
end

-- On Forever, UnitName("player") returns the first name and the surname separately (as other
-- addons on Forever handle it); the full name ("Name Surname") is what every other data source uses.
local nameKept, nameKey, nameFn
function ns.PlayerName()
	local key = ns.KeptKey()   -- (asked hundreds of times a guide pass: kept a moment, ns.KeptKey)
	if key and key == nameKey and nameFn == UnitName then return nameKept end
	nameKept, nameKey, nameFn = ns.PlayerNameNow(), key, UnitName
	return nameKept
end
local nameSeen   -- (your name doesn't change: kept for a moment the game doesn't say it, as on a loading screen)
function ns.PlayerNameNow()
	local name, surname = UnitName("player")
	if type(name) ~= "string" then return nameSeen end
	if surname and surname ~= "" then
		local sep = Constants and Constants.CharacterNameSeparatorConsts
			and Constants.CharacterNameSeparatorConsts.CHARACTERNAME_SURNAME_SEPARATOR or " "
		name = name .. sep .. surname
	end
	nameSeen = name
	return name
end

-- The zone you're in, by name as the quest data spells it (English), from the map id, so a German or French client
-- logs and matches the same names (release plan section 1). Falls back to the game's own zone text.
local zoneByMap
function ns.CurrentZone()
	local get = C_Map and C_Map.GetBestMapForUnit
	local mid = get and get("player")
	local q = ns.qdb
	if mid and q and q.maps and q.zones then
		if not zoneByMap then
			zoneByMap = {}
			local areas = {}
			for area in pairs(q.maps) do areas[#areas + 1] = area end
			table.sort(areas)
			-- (the game's zone text picks between areas on one map only on an English client; elsewhere the lowest area
			-- id is kept, as it is on English for every map but the one you're on now; 2026-11-30)
			local real = GetRealZoneText and GetRealZoneText()
			for _, area in ipairs(areas) do
				local m, name = q.maps[area], q.zones[area]
				if name and (not zoneByMap[m] or name == real) then zoneByMap[m] = name end
			end
		end
		if zoneByMap[mid] then return zoneByMap[mid] end
	end
	return GetRealZoneText and GetRealZoneText() or nil
end

-- the unit's GUID as a plain string, or nil: in places (a dungeon, 2026-12-05 in game: Wailing Caverns) the game hands
-- addons a secret value, and indexing or matching one is an error ("attempt to index local 'guid' (a secret string
-- value)"). Every GUID read goes through this
function ns.SafeGUID(unit)
	local ok, g = pcall(UnitGUID or function() end, unit)
	if not ok or type(g) ~= "string" or (issecretvalue and issecretvalue(g)) then return nil end
	return g
end
-- the NPC (or object) id from a unit's GUID, and its kind ("Creature", "GameObject", ...), or nil
function ns.UnitNpcID(unit)
	local g = ns.SafeGUID(unit)
	if not g then return nil end
	local kind, id = g:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)")
	return tonumber(id), kind
end

function ns.CharKey()
	local realm = GetRealmName and GetRealmName() or ""
	return ns.PlayerName() .. " - " .. realm
end

-- (ns.Ruleset: Pack.lua, loaded first, as the generated files pick their ruleset's data with it)

-- the game's own record of the mode you're in (C_GameRules.GetCurrentGameModeRecordID), kept for diagnosis
function ns.GameModeID()
	local f = C_GameRules and C_GameRules.GetCurrentGameModeRecordID
	if type(f) ~= "function" then return nil end
	local ok, v = pcall(f)
	if ok and type(v) == "number" and not (issecretvalue and issecretvalue(v)) then return v end
	return nil
end

-- a saved character row's ruleset: as it said at login, else Normal for a row from before the field whose realm was the
-- old "... PvE" one; nil when neither says
function ns.RowRuleset(r)
	if type(r) ~= "table" then return nil end
	if type(r.ruleset) == "string" and r.ruleset ~= "" then return r.ruleset end
	if type(r.realm) == "string" and r.realm:find("PvE$") then return "Normal" end
	return nil
end

-- A character's ruleset ("Name Surname"): you're on yours; another's as its last login recorded it (GoldfangDB.chars,
-- keyed "Name - Realm", its newest row that says), else the companion's (plan.rulesets). An unknown one counts as Normal:
-- the owner's older characters predate the field, and each tags itself at its next login.
-- (kept for the moment, ns.keptKey: each looked through every saved character, and the Next box asks for each mail,
-- alt and bank line. 2026-12-09, the owner's saved state: ~10% of the box's redraw)
local rsKey, rsKept = nil, {}
local charRuleset
function ns.CharRuleset(name)
	local kk = ns.keptKey
	if kk then
		if kk ~= rsKey then rsKey, rsKept = kk, {} end
		local v = rsKept[name or false]
		if v then return v end
		v = charRuleset(name)
		rsKept[name or false] = v
		return v
	end
	return charRuleset(name)
end
charRuleset = function(name)
	if name ~= nil and name == ns.PlayerName() then return ns.Ruleset() or "Normal" end
	if type(name) ~= "string" then return "Normal" end
	local best, bestT
	local prefix = name .. " - "
	for key, r in pairs(ns.db and ns.db.chars or {}) do
		if type(key) == "string" and key:find(prefix, 1, true) == 1 then   -- (no new string a row: the Next box asks often)
			local rs = ns.RowRuleset(r)
			if rs and (not bestT or (r.t or 0) > bestT) then best, bestT = rs, r.t or 0 end
		end
	end
	if best then return best end
	local known = ns.data and ns.data.plan and ns.data.plan.rulesets
	return type(known) == "table" and known[name] or "Normal"
end

-- a character you deleted, forgotten in Settings > Bank and alts (GoldfangDB.gone: name -> when): the game never says one is
-- gone, and its last gold and bags counted for good. The companion leaves it out too (analytics.gone)
function ns.Gone(name) return ns.db and ns.db.gone and ns.db.gone[name] and true or false end
function ns.SetGone(name, on)
	if not ns.db or type(name) ~= "string" or name == ns.PlayerName() then return end
	ns.db.gone = ns.db.gone or {}
	ns.db.gone[name] = on and time() or nil
	if not next(ns.db.gone) then ns.db.gone = nil end
	local g = ns.GoalSetting and ns.GoalSetting()
	if on and g and g.character == name and ns.ResetGoal then ns.ResetGoal() end
	if ns.HeldChanged then ns.HeldChanged() end
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- up to when the companion has read your save: the end of the last session in it, any of your characters'. Not when it
-- wrote its file: that's also each hour's prices while you play, and what you'd sold since the save was then in neither
-- (2026-12-22, the product review). An older companion's file doesn't say: when it was written, as before
local readData, readKept
function ns.ReadUntil()
	if readData == ns.data and readKept then return readKept end
	local cp, last = ns.data and ns.data.copied, 0
	local chars = type(cp) == "table" and type(cp.chars) == "table" and cp.chars or {}
	for key in pairs(ns.db and ns.db.chars or {}) do   -- (this account's: another's save is another file)
		local c = type(key) == "string" and chars[key:match("^(.-) %- ") or key]
		if c and type(c.e) == "number" and c.e > last then last = c.e end
	end
	readData, readKept = ns.data, last > 0 and last or (ns.data and ns.data.generated) or 0
	return readKept
end

-- on the ruleset you're on (you always are), and not a character you've had forgotten
function ns.SameRuleset(name)
	if ns.Gone(name) then return false end
	return ns.CharRuleset(name) == (ns.Ruleset() or "Normal")
end

-- a {character = value} table with only this ruleset's characters (a new table; anything not keyed by a name is kept)
function ns.OnMyRuleset(t)
	local out = {}
	for k, v in pairs(t or {}) do
		if type(k) ~= "string" or ns.SameRuleset(k) then out[k] = v end
	end
	return out
end

local function On(event, fn)
	ns.handlers[event] = fn
	pcall(ns.events.RegisterEvent, ns.events, event)
end
ns.events:SetScript("OnEvent", function(_, event, ...)
	local fn = ns.handlers[event]
	if fn then fn(...) end
end)

-- ------------------------------------------------------------------------- saved variables

-- 2026-11-15: Ledgerwright became Goldfang. The game loads a save file only under its addon's own name, so the
-- pipeline copies Ledgerwright's into our Migrate.lua (ns.migrate); it's imported once, keeping anything Goldfang
-- logged before it arrived.
local function CarryOver()
	local old = ns.migrate
	ns.migrate = nil
	if type(old) ~= "table" or (GoldfangDB and GoldfangDB.migratedFrom) then return end
	for k, v in pairs(GoldfangDB or {}) do
		if type(v) == "table" and type(old[k]) == "table" and v[1] ~= nil then
			for _, x in ipairs(v) do table.insert(old[k], x) end
		elseif old[k] == nil then
			old[k] = v
		end
	end
	old.migratedFrom = { name = "Ledgerwright", at = time(), saved = ns.migrateAt }
	GoldfangDB = old
	ns.carriedOver = true
end

local function InitDB()
	CarryOver()
	GoldfangDB = GoldfangDB or {}
	local db = GoldfangDB
	db.version = db.version or DB_VERSION
	db.sessions = db.sessions or {}
	db.gathered = db.gathered or {}
	db.deposits = db.deposits or {}
	db.minutes = db.minutes or {}   -- activity log (Activity.lua): per-minute field time, XP and earned money
	db.quests = db.quests or {}     -- quest turn-ins with their XP and gold rewards
	db.loot = db.loot or {}         -- loot windows: fishing / node / mob, items and coin
	db.outcomes = db.outcomes or {} -- how your auctions ended, from the mailbox (Outcomes.lua)
	db.purchases = db.purchases or {} -- everything you bought, any window (Accounting.lua; did flips pay?)
	db.vendorSales = db.vendorSales or {} -- what you sold to vendors (Accounting.lua)
	db.settings = db.settings or {}
	if db.settings.tooltip == nil then db.settings.tooltip = true end
	db.settings.showOnLogin = nil   -- (gone: the window comes back as you left it)
	-- one goal per ruleset (2026-11-27, the owner: "yes, separate goal per ruleset", Settings.lua's ns.MyGoal): the one
	-- goal of before was set on the Normal characters, so it's Normal's, moved once (a newer one wins if both are there)
	local old = db.settings.goal
	if type(old) == "table" then
		db.settings.goals = type(db.settings.goals) == "table" and db.settings.goals or {}
		local cur = db.settings.goals.Normal
		if type(cur) ~= "table" or (old.at or 0) > (cur.at or 0) then db.settings.goals.Normal = old end
	end
	db.settings.goal = nil
	-- prune old rows, each list rebuilt in one pass (2026-11-15 review: removing from the front was quadratic, and a
	-- grinder's per-minute and loot rows reached many MB). The heavy two keep HEAVY_DAYS and at most HEAVY_MAX rows: the
	-- companion reads them hourly into its own history.
	local now = time()
	local function prune(list, keep, max)
		if not list then return end
		local cutoff, out = now - keep, {}
		for _, r in ipairs(list) do
			if (ns.RowTime(r) or 0) >= cutoff then out[#out + 1] = r end
		end
		local from = max and #out > max and (#out - max + 1) or 1
		for i = 1, #list do list[i] = nil end
		for i = from, #out do list[#list + 1] = out[i] end
	end
	for _, list in ipairs({ db.sessions, db.deposits, db.quests, db.purchases, db.vendorSales }) do
		prune(list, KEEP_SECONDS)
	end
	prune(db.outcomes, KEEP_SECONDS, OUTCOMES_MAX)
	-- (the gathering log too: only the companion reads it, ~430 KB at 60 days. 2026-11-29 memory pass)
	prune(db.gathered, HEAVY_DAYS * 86400, HEAVY_MAX)
	prune(db.minutes, HEAVY_DAYS * 86400, HEAVY_MAX)
	prune(db.loot, HEAVY_DAYS * 86400, HEAVY_MAX)
	ns.PruneCopied(db, now)
	ns.PruneMerchantSeen(db, now)
	ns.PruneVendorStock(db, now)
	ns.PruneMarket(db, now)
	ns.PruneGuild(db)
	-- (older saved data: a table a row, made strings: ns.MinuteString, ns.LootString)
	for i, r in ipairs(db.minutes) do if type(r) == "table" then db.minutes[i] = ns.MinuteString(r) end end
	for i, r in ipairs(db.loot) do if type(r) == "table" then db.loot[i] = ns.LootString(r) end end
	local function pruneLive(live)
		local cutoff, keep = now - LIVE_DAYS * 86400, {}
		for id, l in pairs(live) do
			local p, at, q = liveParse(l)
			if p and at and at >= cutoff then
				if type(l) ~= "string" then live[id] = liveString(p, at, q) end   -- older saved data: a table each
				keep[#keep + 1] = { id, at }
			else
				live[id] = nil
			end
		end
		if #keep > LIVE_MAX then
			table.sort(keep, function(x, y) return x[2] > y[2] end)
			for i = LIVE_MAX + 1, #keep do live[keep[i][1]] = nil end
		end
	end
	if type(db.live) == "table" then pruneLive(db.live) end
	if type(db.liveSets) == "table" then   -- (each other ruleset's)
		for _, live in pairs(db.liveSets) do if type(live) == "table" then pruneLive(live) end end
	end
	ns.db = db
end

-- ------------------------------------------------------------------------- sessions & gold

local function StartSession()
	local db = ns.db
	-- close a session left open by a crash / disconnect, using its last heartbeat
	for _, s in ipairs(db.sessions) do
		if not s.stop then
			s.stop, s.stopMoney, s.unclean = s.last or s.start, s.lastMoney or s.startMoney, true
			s.stopLevel, s.stopXP = s.lastLevel, s.lastXP
		end
	end
	local now = time()
	ns.session = { char = ns.CharKey(), start = now, startMoney = GetMoney(), last = now, lastMoney = GetMoney(),
		level = UnitLevel("player"), zone = ns.CurrentZone() or nil,
		startLevel = UnitLevel("player"), startXP = UnitXP("player"),
		lastLevel = UnitLevel("player"), lastXP = UnitXP("player") }
	table.insert(db.sessions, ns.session)
end

-- a game answer that may be secret (2026-12-05 in game: UnitIsAFK("player") came back a secret boolean, and "not" on
-- it is an error, as are comparing it and arithmetic): ns.Secret(v) says so; ns.Known(v) is the answer, or nil when it's
-- secret; ns.Readable(v) is true for a value there that isn't secret. One set for every file (2026-12-08: ~25 files
-- had their own copy, and some tested a value before asking whether it was secret); a file keeps a local alias
local function secret(v) return issecretvalue and issecretvalue(v) end
local function known(v)
	if issecretvalue and issecretvalue(v) then return nil end
	return v
end
ns.Secret, ns.Known = secret, known
function ns.Readable(v) return v ~= nil and not secret(v) end
-- the group, combat and instance answers, each guarded (2026-12-08: grouped() and the combat checks were guarded in
-- some files and not others). Grouped: a party, not a raid; InGroup: either
function ns.Grouped() return known(IsInGroup and IsInGroup()) and not known(IsInRaid and IsInRaid()) end
function ns.InGroup() return known(IsInGroup and IsInGroup()) end
-- in a fight: the game's lockdown or the player's own combat flag (each read on its own: "a or b" tests a)
function ns.InCombat()
	return known(InCombatLockdown and InCombatLockdown()) or known(UnitAffectingCombat and UnitAffectingCombat("player")) or false
end
-- the moment after a fight: SETTLE_SECS from its end, and while the loot window's open (2026-12-11, the owner: stutters
-- "when I init a fight or end a fight"; Goldfang Perf in game: the guide's work in single frames of 8-18 ms 0.1 and 1.1 s
-- after a fight, on top of the game's own combat-end work, the loot window and other addons'). The guide's pass and the
-- walking searches wait for it: one pass after the loot's in, not one before it and a redraw after
local SETTLE_SECS = 1.0
local fightEnded, looting = -100, false
local settle = CreateFrame and CreateFrame("Frame")
if settle then
	for _, e in ipairs({ "PLAYER_REGEN_ENABLED", "LOOT_OPENED", "LOOT_READY", "LOOT_CLOSED" }) do pcall(settle.RegisterEvent, settle, e) end
	settle:SetScript("OnEvent", function(_, event)
		if event == "PLAYER_REGEN_ENABLED" then fightEnded = GetTime and GetTime() or 0
		elseif event == "LOOT_CLOSED" then looting = false
		else looting = true end
	end)
end
function ns.Settling()
	if looting then return true end
	return ((GetTime and GetTime() or 0) - fightEnded) < SETTLE_SECS
end
-- party messages (party sync, its walked paths, the gold race): a sender's name without its realm ("Name-Realm"), and
-- whether it's you: your own messages come back to you, and Forever's names have surnames, so both your full name
-- (ns.PlayerName) and the game's first name count (2026-12-08: each file had its own copy of both)
function ns.ShortName(name) return type(name) == "string" and (name:match("^([^%-]+)") or name) or nil end
function ns.IsMe(who)
	if who == nil then return false end
	local mine = ns.PlayerName and ns.ShortName(ns.PlayerName()) or nil
	return who == mine or who == known(UnitName and UnitName("player"))
end
-- a character's side, "Alliance" or "Horde", as its last login recorded it (GoldfangDB.chars); nil when nobody has
-- (kept for the moment, as CharRuleset's: asked for each mail, alt and bank line)
local sidesKey, sides = nil, {}
local charFaction
function ns.CharFaction(name)
	local kk = ns.keptKey
	if not kk or kk ~= sidesKey then sidesKey, sides = kk, {} end
	local f = sides[name or false]
	if f == nil then f = charFaction(name) or false; sides[name or false] = f end
	return f or nil
end
charFaction = function(name)
	local f
	if name == ns.PlayerName() then f = known(UnitFactionGroup and UnitFactionGroup("player")) end
	if not f and type(name) == "string" then
		local prefix, best = name .. " - ", -1
		for key, r in pairs(ns.db and ns.db.chars or {}) do
			if type(key) == "string" and key:find(prefix, 1, true) == 1 and type(r) == "table" and r.faction and (r.t or 0) > best then
				f, best = r.faction, r.t or 0
			end
		end
	end
	return (f == "Alliance" or f == "Horde") and f or nil
end
-- two of your characters can mail each other: the same ruleset and the same side (Forever has no mail across factions;
-- 2026-12-22, the product review: "Mail 6 AH items" to a bank character of the other side). A side nobody has recorded
-- counts as the same, so data saved before loses nothing. from: you, unless said
function ns.CanMail(name, from)
	from = from or ns.PlayerName()
	if ns.Gone(name) or ns.CharRuleset(name) ~= ns.CharRuleset(from) then return false end
	local a, b = ns.CharFaction(name), ns.CharFaction(from)
	return not (a and b and a ~= b)
end

-- your side as the quest data spells it: "A", "H", or nil when the game won't say (2026-12-08: ~15 copies, most making
-- anything but the Alliance the Horde); a caller that wants a side whatever says so at the call (ns.Side() or "H")
-- (kept for the moment, ns.KeptKey: ~10 asks a frame, the guide's, the arrow's and the pins'. 2026-12-08)
local sideKey, sideKept = nil, nil
function ns.Side()
	local kk = ns.keptKey
	if kk and kk == sideKey then return sideKept end
	local f = known(UnitFactionGroup and UnitFactionGroup("player"))
	local s = (f == "Alliance" and "A") or (f == "Horde" and "H") or nil
	sideKey, sideKept = kk, s
	return s
end
-- the kind of instance you're in ("party", "raid", "pvp", "arena", ...; "instance" when the game won't say), nil outside
-- (kept till you zone, from the first frame on (ns.keptKey): the guide's tick, the map pins and the arrow ask every frame,
-- ~5% of the work running around; 2026-12-09, the owner on 0.29.57, "feeling a little lagg")
local instKept, instFresh = nil, false
do
	local f = CreateFrame("Frame")
	for _, e in ipairs({ "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "ZONE_CHANGED", "ZONE_CHANGED_INDOORS" }) do
		pcall(f.RegisterEvent, f, e)
	end
	f:SetScript("OnEvent", function() instFresh = false end)
end
local instanceKind
function ns.InstanceKind()
	if not ns.keptKey then return instanceKind() end
	if not instFresh then instKept, instFresh = instanceKind(), true end
	return instKept
end
instanceKind = function()
	if not IsInInstance then return nil end
	local ok, inside, kind = pcall(IsInInstance)
	if not ok or not known(inside) then return nil end
	if type(kind) ~= "string" or secret(kind) or kind == "none" then return "instance" end
	return kind
end
-- a raid, a battleground or an arena: no quests to route and nothing to plan there, so the guide's work-outs and the
-- crowd sampling stop, and the Next box keeps its heavier rows as they were (2026-12-09, the owner: "reduced usage
-- during raids")
function ns.InBigInstance()
	local k = ns.InstanceKind()
	return k == "raid" or k == "pvp" or k == "arena"
end
-- Time out in the world: not resting (cities and inns are rest areas) and not AFK where the client says so.
-- fieldSecs / fieldMoney measure what playing out in the world earns; marketMoney is AH, mail, bank and trade.
function ns.IsOutInWorld()
	return not known(IsResting and IsResting()) and not known(UnitIsAFK and UnitIsAFK("player"))
end

local lastTick
local function FieldTick()
	local s, now = ns.session, GetTime()
	if s and lastTick then
		if ns.IsOutInWorld() then s.fieldSecs = (s.fieldSecs or 0) + math.min(now - lastTick, 120) end   -- cap: no credit for a stall
	end
	lastTick = now
end

-- 2026-11-15: on Forever, GetMoney() reads 0 during PLAYER_LOGOUT and UnitLevel() can read a level lower (30 of 71
-- sessions ended "with 0 gold"). So the session keeps money, level and XP current as they change, and logout records
-- those last values rather than asking the game then.
local function NoteLive()
	local s = ns.session
	if not s then return end
	s.lastMoney = GetMoney()
	local lvl, xp = UnitLevel("player"), UnitXP("player")
	if type(lvl) == "number" and lvl >= (s.lastLevel or 0) then s.lastLevel, s.lastXP = lvl, xp end
end

local function Heartbeat()
	local s = ns.session
	if s then
		FieldTick()
		s.last = time()
		NoteLive()
	end
end

function ns.SessionStats()
	local s = ns.session
	if not s then return nil end
	local hours = math.max((time() - s.start) / 3600, 1 / 60)
	local delta = GetMoney() - s.startMoney - (s.ownMoney or 0)   -- (not moves to or from your own characters)
	return delta, delta / hours, time() - s.start
end

-- what the AH leaves you of a sale (its 5% cut; 2026-12-08: a bare 0.95 in ~15 places)
local AH_KEEP = 0.95
ns.AH_KEEP = AH_KEEP

-- the release's price snapshot (PricesShipped.lua, wowgold/pricesnapshot.py; 2026-12-13, the owner: the hour plan
-- without the companion): your region's auction prices as the price feed had them when this version was built. Used
-- only when there's no companion price file for you (ns.pricesAt unset), so a CurseForge-only player still has prices
-- for their bags, tooltips and "Got an hour?"; their own AH scans come first where fresh (ns.AHWorth). Built once, for
-- your region only (GetCurrentRegion: 1 the Americas, 3 Europe), then the snapshot's dropped
local SHIPPED_REGIONS, OWN_FRESH = { [1] = "us", [3] = "eu" }, 2 * 86400
function ns.UseShippedPrices()
	local snap = ns.pricesShipped
	-- (the companion's prices in: the snapshot isn't read, and it was kept all session, ~400 KB; 2026-12-23)
	if ns.pricesAt then ns.pricesShipped = nil end
	if type(snap) ~= "table" or ns.pricesAt then return false end
	local r = GetCurrentRegion and SHIPPED_REGIONS[GetCurrentRegion()]
	local build = r and snap[r]
	-- (the raid lockout's price pattern, kept for Gold.lua's ns.Lockout: 2026-12-15)
	ns.lockoutShipped = r and type(snap.lockout) == "table" and type(snap.lockout[r]) == "table" and snap.lockout[r] or nil
	ns.pricesShipped = nil
	if type(build) ~= "function" then return false end
	local ok, t = pcall(build)
	if not (ok and type(t) == "table") then return false end
	ns.prices, ns.pricesAt, ns.pricesSource, ns.pricesFeed = t, snap.at, "snapshot", true
	return true
end

-- one unit's worth on the AH, after the cut, where it really sells (minSold sales a day or more: 1 unless given), held to
-- a vendor's selling price (ns.WorthCap); not an item your posts of mostly come back unsold (xp). The companion's price
-- first, then the feed's or your own scans' (ns.PriceInfo). nil where it doesn't sell; and its sales a day.
-- (2026-12-08: the gold plan's, the bags' and the loot alert's each had their own copy)
function ns.AHWorth(id, minSold)
	minSold = minSold or 1
	local it = ns.data and ns.data.items and ns.data.items[id]
	if it and it.p and (it.s or 0) >= minSold and not it.xp then return ns.WorthCap(id, it.p) * AH_KEEP, it.s end
	local p = ns.PriceInfo and ns.PriceInfo(id)
	-- (no companion: your own scan of your auction house, OWN_FRESH old or newer, before the release's region snapshot)
	if ns.pricesSource == "snapshot" and ns.Live then
		local lp, at = ns.Live(id)
		if lp and lp > 0 and time() - (at or 0) <= OWN_FRESH and (not p or (p.spd or 0) >= minSold) then
			return ns.WorthCap(id, lp) * AH_KEEP, (p and p.spd) or minSold
		end
	end
	if p and p.price and (p.spd or 0) >= minSold and p.xp ~= 1 then return ns.WorthCap(id, p.price) * AH_KEEP, p.spd end
	return nil
end

-- What one looted item is worth, as the pipeline values loot (wowgold.activity.item_values): the AH price after the cut
-- where the item sells every day, else what a vendor pays; the better of the two. (The AH's held to a vendor's selling
-- price, as the pipeline's is: ns.WorthCap.) Kept apart from ns.AHWorth on purpose (2026-12-08): session earnings, the
-- last session and the brag line match what the companion counts for the same loot, which neither skips items that
-- expire unsold nor reads the price feed
function ns.LootValue(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local vendor = (ns.VendorPrice and ns.VendorPrice(itemID)) or 0
	local ah = (it and it.p and (it.s or 0) >= 1) and (ns.WorthCap and ns.WorthCap(itemID, it.p) or it.p) * AH_KEEP or 0
	return math.max(vendor, ah)
end

-- what char's loot from `from` to `to` (nil: now) sells for (ns.LootValue), copper. The log's rows go in as you loot, so
-- they're in time order: the look goes back from the newest, reads only a row's time till it's in the window, and stops
-- at the first older than it (2026-12-08: the session's earnings, the last session and the brag line each had their
-- own; the brag line decoded the whole log every time)
function ns.LootEarned(char, from, to, log)
	log = log or ns.db and ns.db.loot or {}   -- (log: before ns.db is set, at the pruning)
	local loot = 0
	for i = #log, 1, -1 do
		local t = ns.RowTime(log[i]) or 0
		if t < from then break end
		if not to or t <= to then
			local l = ns.LootRow(log[i])
			if l.c == char then
				for id, q in pairs(l.items or {}) do loot = loot + q * ns.LootValue(tonumber(id) or id) end
			end
		end
	end
	return loot
end

-- What this session earned out in the world (2026-11-14: "mail things to my bank ... tracked as profit from that
-- session"): coin and quest gold, plus what you looted at what it sells for, counted when you loot it. Mailing it to the
-- bank, or selling it later on another character, doesn't change it: that only turns loot into gold.
-- Returns earned, coin, loot (copper), and earned per hour.
function ns.SessionEarned()
	local s = ns.session
	if not s or not ns.db then return nil end
	local loot = ns.LootEarned(s.char, s.start)
	local coin = math.max(0, s.fieldMoney or 0)
	local hours = math.max((time() - s.start) / 3600, 1 / 60)
	return coin + loot, coin, loot, (coin + loot) / hours
end

-- ------------------------------------------------------------------------- gathering log
-- Counts of your gathered-mat items (list comes from the pipeline). A count that goes UP while no
-- mail/AH/bank/merchant/trade window is open is logged as gathered. Everything else just rebaselines.

local baseline = {}

local function GatheredItems()
	local d = ns.data
	return d and d.gathered or {}
end

local function CountBags(itemID)
	return C_Item.GetItemCount(itemID, false, false, false, false) or 0
end

function ns.Rebaseline()
	for _, id in ipairs(GatheredItems()) do
		baseline[id] = CountBags(id)
	end
end

function ns.OnBagsChanged()
	local now = time()
	local zone = ns.CurrentZone() or nil
	for _, id in ipairs(GatheredItems()) do
		local count = CountBags(id)
		local before = baseline[id]
		if before and count > before and ns.openInteractions == 0 then
			table.insert(ns.db.gathered, { t = now, char = ns.CharKey(), item = id, qty = count - before, zone = zone })
		end
		baseline[id] = count
	end
end

-- ------------------------------------------------------------------------- deposit log
-- When you create an auction (by any means, e.g. another addon's Post button), the next money drop within a
-- few seconds is the deposit. Logged with the auction ID; the pipeline matches it to the item.

local pendingAuction, pendingAt, moneyBefore   -- auction created, waiting for the money drop
local lastDrop, lastDropAt                     -- money drop, waiting for the auction-created event
local MATCH_WINDOW = 5

local function LogDeposit(auctionID, copper)
	table.insert(ns.db.deposits, { t = time(), char = ns.CharKey(), auctionID = auctionID, copper = copper })
end

local function OnAuctionCreated(auctionID)
	if lastDropAt and GetTime() - lastDropAt < MATCH_WINDOW then
		LogDeposit(auctionID, lastDrop)
		lastDrop, lastDropAt = nil, nil
	else
		pendingAuction, pendingAt = auctionID, GetTime()
	end
end

local MARKET = {}   -- interaction windows whose money is trading, not earning: filled below
local MERCHANT = Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType.Merchant
local openKinds = {}
-- money landing this soon after a trade, mailbox, AH or bank window closes is still that window's (2026-11-30, the
-- owner: "make sure we're not counting any gold that's earn't through trades or random mail"; "avoid goldbuyers
-- leading the board": a finished trade's gold can arrive just after its window closes, and would have read as earned)
local MARKET_GRACE = 5
local marketClosedAt = nil
local function AtMarket()
	for kind in pairs(openKinds) do
		if MARKET[kind] then return true end
	end
	return marketClosedAt ~= nil and GetTime() - marketClosedAt < MARKET_GRACE
end

-- Money between your own characters is a move, not earned or spent (2026-12-22, the product review: gold mailed over
-- from another of yours counted toward your goal, which already had it, and in your gold an hour; mailed to your bank,
-- it counted as lost). The mailbox's own calls say what's coming or going; the money change that matches is booked on
-- the session as ownMoney, signed. A sale's mail, a stranger's COD or gift: not yours, counted as before. (A trade is
-- never with one of your own: one account has one character on at a time)
local OWN_WAIT, POSTAGE_MAX = 30, 30 * 13   -- (seconds for the server's answer; 30c a mail and each attachment)
local ownDue = {}
function ns.OwnCharacter(who)
	who = known(who)
	if type(who) ~= "string" then return false end
	who = (who:match("^([^%-]+)") or who):lower()
	if who == (ns.PlayerName() or ""):lower() then return false end
	for key in pairs(ns.db and ns.db.chars or {}) do
		local n = type(key) == "string" and key:match("^(.-) %- ")
		if n and n:lower() == who then return true end
	end
	for n in pairs(ns.data and ns.data.plan and ns.data.plan.gold or {}) do
		if type(n) == "string" and n:lower() == who then return true end
	end
	return false
end
local function expectOwn(key, amount, slack, transit, sale)
	for _, d in ipairs(ownDue) do
		if d.key == key and d.amount == amount then d.t = GetTime() return end   -- (clicked twice)
	end
	ownDue[#ownDue + 1] = { key = key, amount = amount, slack = slack, t = GetTime(), transit = transit, sale = sale }
end
local function takeOwn(delta)
	for i = #ownDue, 1, -1 do
		if GetTime() - ownDue[i].t > OWN_WAIT then table.remove(ownDue, i) end
	end
	for i, d in ipairs(ownDue) do
		if delta <= d.amount and delta >= d.amount - d.slack then
			table.remove(ownDue, i)
			return d
		end
	end
end
-- sent, and its sender logged out since, before the companion's figures: in neither's gold there, so the goal counts it
-- as it arrives (ns.ownTransit, ns.GoalNow; 2026-12-22, the second review). Money mail lasts 30 days: days left says when
local function inTransit(sender, days)
	local made = ns.data and ns.data.generated and ns.ReadUntil()
	if not (made and known(days)) then return nil end
	local sent, prefix = time() - (30 - days) * 86400 - 60, (sender:match("^([^%-]+)") or sender):lower() .. " - "
	for _, s in ipairs(ns.db.sessions) do
		if s.stop and s.stop >= sent and s.stop <= made and (s.char or ""):lower():find(prefix, 1, true) == 1 then
			return true
		end
	end
end
local function mailTaken(index)
	local _, _, sender, _, money, cod, days = GetInboxHeaderInfo(index)
	money, cod = known(money) or 0, known(cod) or 0
	-- (an auction's gold: earned, but the goal had it among your goods already. ns.GoalNow)
	if money > 0 and GetInboxInvoiceInfo and known((GetInboxInvoiceInfo(index))) == "seller" then
		expectOwn("sale" .. index, money, 0, nil, true)
		return
	end
	if not ns.OwnCharacter(sender) then return end
	if cod > 0 then expectOwn("cod" .. index, -cod, 0)
	elseif money > 0 then expectOwn("take" .. index, money, 0, inTransit(sender, days)) end
end
local function mailSent(to)
	local money = known(GetSendMailMoney()) or 0
	if money > 0 and ns.OwnCharacter(to) then expectOwn("send", -money, POSTAGE_MAX) end
end
if hooksecurefunc then
	for _, call in ipairs({ "TakeInboxMoney", "TakeInboxItem", "AutoLootMailItem" }) do
		if _G[call] then hooksecurefunc(call, function(index) pcall(mailTaken, index) end) end
	end
	if SendMail and GetSendMailMoney then hooksecurefunc("SendMail", function(to) pcall(mailSent, to) end) end
end

local function OnMoney()
	local m = GetMoney()
	local s = ns.session
	if s then s.lastMoney = m end
	local delta = s and moneyBefore and m - moneyBefore or 0
	local own = delta ~= 0 and takeOwn(delta)
	if own and own.sale then
		s.saleMoney = (s.saleMoney or 0) + own.amount
	elseif own then
		s.ownMoney, delta = (s.ownMoney or 0) + own.amount, delta - own.amount   -- (postage is left)
		if own.transit then ns.ownTransit = (ns.ownTransit or 0) + own.amount end
	end
	if delta ~= 0 then
		if AtMarket() then
			s.marketMoney = (s.marketMoney or 0) + delta
		elseif MERCHANT and openKinds[MERCHANT] then
			-- vendor sales turn loot (already valued when looted) into gold; buys and repairs land here too
			s.vendorMoney = (s.vendorMoney or 0) + delta
		elseif delta < 0 then
			-- money spent out in the world (a trainer, a flight): spending, not a lower earning rate
			s.spentMoney = (s.spentMoney or 0) + delta
		else
			s.fieldMoney = (s.fieldMoney or 0) + delta   -- quest rewards, looted coin
			if ns.OnFieldMoney then ns.OnFieldMoney(delta) end
		end
	end
	if moneyBefore and m < moneyBefore then
		if pendingAt and GetTime() - pendingAt < MATCH_WINDOW then
			LogDeposit(pendingAuction, moneyBefore - m)
			pendingAuction, pendingAt = nil, nil
		else
			lastDrop, lastDropAt = moneyBefore - m, GetTime()
		end
	end
	moneyBefore = m
	Heartbeat()
	if ns.OnMoneyChangedUI then ns.OnMoneyChangedUI() end
end

-- ------------------------------------------------------------------------- interaction windows

local WATCHED = {}
local function WatchInteraction(name)
	local v = Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType[name]
	if v then WATCHED[v] = true end
end
for _, n in ipairs({ "MailInfo", "Auctioneer", "Banker", "CharacterBanker", "AccountBanker", "Merchant",
	"TradePartner", "GuildBanker", "VoidStorageBanker" }) do
	WatchInteraction(n)
	local v = Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType[n]
	if v and n ~= "Merchant" then MARKET[v] = true end   -- the merchant has its own bucket (vendorMoney)
end

-- ------------------------------------------------------------------------- our own Lua errors
-- Kept (the same error once, with a count) so Today can say "Goldfang error" and the pipeline log has it, instead of
-- you needing a screenshot. Only errors from Goldfang's own files; everything else goes on to the handler there was
-- before (the default one, or an error addon's), untouched.
local pendingErrors = {}   -- errors before ADDON_LOADED (ns.db isn't there yet)
function ns.NoteError(msg)
	if type(msg) ~= "string" or not msg:find("Goldfang", 1, true) then return end
	if not ns.db then
		if #pendingErrors < 20 then pendingErrors[#pendingErrors + 1] = msg end
		return
	end
	-- (a Lua error's own file and line first, "Plan.lua:1814: ...", without the folders; anything else whole, the
	-- folders shortened: 2026-12-01, a missing-file message was cut down to just "Bindings.xml")
	local m = msg:match("^Interface[\\/]AddOns[\\/]Goldfang[\\/](.-:%d+:.*)$")
		or msg:gsub("Interface[\\/]AddOns[\\/]", "")
	m = m:sub(1, 240)
	ns.db.errors = ns.db.errors or {}
	for _, e in ipairs(ns.db.errors) do
		if e.m == m then e.n, e.t = (e.n or 1) + 1, time(); return end
	end
	local meta = C_AddOns and C_AddOns.GetAddOnMetadata
	table.insert(ns.db.errors, { t = time(), m = m, n = 1, v = meta and meta(addonName, "Version") or nil })
	while #ns.db.errors > 20 do table.remove(ns.db.errors, 1) end
end

-- this version's errors in the last day: {m, n, t}; since: only those since then (Today: since you logged in or reloaded;
-- 2026-11-24 in game: an error already fixed kept showing all day, the version number unchanged between builds)
local loadedAt = time and time() or 0
function ns.RecentErrors(since)
	local out, meta = {}, C_AddOns and C_AddOns.GetAddOnMetadata
	local v = meta and meta(addonName, "Version") or nil
	for _, e in ipairs(ns.db and ns.db.errors or {}) do
		if time() - (e.t or 0) < 86400 and (not v or e.v == v) and (e.t or 0) >= (since or 0) then out[#out + 1] = e end
	end
	return out
end
function ns.ErrorsThisSession() return ns.RecentErrors(loadedAt) end

if geterrorhandler and seterrorhandler then
	local before = geterrorhandler()
	seterrorhandler(function(msg, ...)
		pcall(ns.NoteError, msg)
		if before then return before(msg, ...) end
	end)
end
-- !BugGrabber loads first and makes seterrorhandler a no-op; it announces each error it catches instead
if BugGrabber and EventRegistry and EventRegistry.RegisterCallback then
	EventRegistry:RegisterCallback("BugGrabber.BugGrabbed", function(_, id)
		local e = BugGrabber.GetErrorByID and BugGrabber:GetErrorByID(id)
		if e and e.message then pcall(ns.NoteError, e.message) end
	end, ns)
end

-- once the saved data exists: the errors queued before it, and BugGrabber's from this session (load-time errors)
local function FlushErrors()
	local q = pendingErrors
	pendingErrors = {}
	for _, m in ipairs(q) do pcall(ns.NoteError, m) end
	if BugGrabber and BugGrabber.GetDB and BugGrabber.GetSessionId then
		local ok, all = pcall(BugGrabber.GetDB, BugGrabber)
		local session = BugGrabber:GetSessionId()
		for _, e in ipairs(ok and all or {}) do
			if e.session == session and type(e.message) == "string" and not ns.seenGrabbed then
				pcall(ns.NoteError, e.message)
			end
		end
		ns.seenGrabbed = true
	end
end

-- ------------------------------------------------------------------------- events

On("ADDON_LOADED", function(name)
	if name ~= addonName then return end
	InitDB()
	FlushErrors()
	if ns.carriedOver then
		ns.Print("carried over your Ledgerwright data (goal, bank role, purchases, history). Untick Ledgerwright in the AddOns list.")
	end
	ns.events:UnregisterEvent("ADDON_LOADED")
end)

-- each character as the game says it is (release plan section 1: faction, realm and class from the game, not assumed)
local function NoteCharacter()
	ns.db.chars = ns.db.chars or {}
	if ns.db.gone then ns.db.gone[ns.PlayerName()] = nil end   -- (forgotten by mistake, or its name used again)
	local race = UnitRace and select(3, UnitRace("player")) or nil
	local class = UnitClass and select(2, UnitClass("player")) or nil
	ns.db.chars[ns.CharKey()] = { faction = UnitFactionGroup and UnitFactionGroup("player") or nil, race = race, class = class,
		realm = GetRealmName and GetRealmName() or nil, level = UnitLevel("player"), t = time(),
		region = GetCurrentRegion and ({ "us", "kr", "eu", "tw" })[GetCurrentRegion()] or nil,
		-- (2026-11-27: each ruleset is its own world, ns.Ruleset; the game's mode record too, for /gf check and diagnosis)
		ruleset = ns.Ruleset(), mode = ns.GameModeID() }
end

On("PLAYER_LOGIN", function()
	pcall(ns.ClaimShortSlash)
	if ns.PickRulesetSets then ns.PickRulesetSets(); ns.NoteOtherHouse() end
	if ns.UseShippedPrices then ns.UseShippedPrices() end   -- (no companion prices: the release's snapshot)   -- (Pack.lua: when the ruleset wasn't known as the files loaded)
	if ns.KeepYourPart then pcall(ns.KeepYourPart) end   -- (the quest data's other side and other classes: QuestDB.lua)
	pcall(NoteCharacter)
	if ns.SettleHouse then pcall(ns.SettleHouse) end   -- (whose auction house your scans are of: Pack.lua)
	StartSession()
	moneyBefore = GetMoney()
	ns.Rebaseline()
	C_Timer.NewTicker(60, ns.Timed and ns.Timed("Every minute: session", Heartbeat) or Heartbeat)
	if ns.OnLogin then ns.OnLogin() end
	-- the first login with the companion's data: one line saying it's connected (2026-12-15, the companion review: after
	-- setup nothing in the game said the companion had worked)
	if ns.db and not ns.db.companionSeen and ns.data and ns.data.plan and ns.data.generated then
		ns.db.companionSeen = time()
		-- (2026-12-19, the companion review: they update after you play, not every hour; a US clock, no leading zero)
		local h, m = tonumber(date("%H", ns.data.generated)), date("%M", ns.data.generated)
		ns.Print(string.format("the companion is connected: your realm's prices and your plan are from %d:%s %s. They " ..
			"update after you log out or /reload, and every 2 hours with the game closed.", (h + 11) % 12 + 1, m,
			h < 12 and "AM" or "PM"))
	end
	-- (Speed.lua: the passes timed by name from now on, and named frames as they come)
	local okW, W = pcall(ns.SpeedPart or error, "wrap")
	if okW and debugprofilestop then pcall(W.login) end
end)


On("PLAYER_LOGOUT", function()
	ns.loggingOut = true   -- (windows the game takes down now stay as they were: Details.lua's OnHide)
	if ns.FlushActivity then ns.FlushActivity() end   -- the partial minute and any loot still settling
	local okR, R = pcall(ns.SpeedPart or error, "replay")   -- your state for the speed check (Replay.lua)
	if okR then pcall(R.save) end
	local s = ns.session
	if s then
		FieldTick()
		s.stop = time()
		s.last, s.stopMoney = s.stop, s.lastMoney
		s.stopLevel, s.stopXP = s.lastLevel, s.lastXP
		local ok, loot = pcall(ns.LootEarned, s.char, s.start)   -- (for db.oldSessions, PruneCopied)
		if ok and loot > 0 then s.lootWorth = math.floor(loot) end
	end
end)
On("PLAYER_XP_UPDATE", function() NoteLive() end)
On("PLAYER_LEVEL_UP", function() if C_Timer then C_Timer.After(1, NoteLive) else NoteLive() end end)

On("PLAYER_MONEY", OnMoney)
On("BAG_UPDATE_DELAYED", function()
	ns.OnBagsChanged()
	if ns.OnBagsChangedUI then ns.OnBagsChangedUI() end
end)
On("AUCTION_HOUSE_AUCTION_CREATED", OnAuctionCreated)
On("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", function(kind)
	if WATCHED[kind] then ns.openInteractions = ns.openInteractions + 1; openKinds[kind] = true end
end)
On("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", function(kind)
	if WATCHED[kind] then
		if MARKET[kind] then marketClosedAt = GetTime() end
		openKinds[kind] = nil
		ns.openInteractions = math.max(0, ns.openInteractions - 1)
		if ns.openInteractions == 0 then ns.Rebaseline() end
	end
end)

-- ------------------------------------------------------------------------- scale (release plan 8c)
-- one size for Goldfang's own frames: the Next box, the arrow and its buttons, the two windows (Settings > Size, /gf scale)
local SCALED = { "GoldfangTracker", "GoldfangArrow", "GoldfangDetailsFrame", "GoldfangItemButton",
	"GoldfangTargetButton" }
ns.SCALES = { 0.8, 0.9, 1, 1.1, 1.25, 1.5 }
function ns.ApplyScale()
	local s = ns.db and ns.db.settings.scale or 1
	for _, name in ipairs(SCALED) do
		local f = _G[name]
		local secure = name:find("Button$") and InCombatLockdown and InCombatLockdown()   -- (secure buttons: out of combat)
		if f and f.SetScale and not secure and f:GetScale() ~= s then f:SetScale(s) end
	end
end
local scaleWatch, scaleAcc = CreateFrame("Frame"), 0
scaleWatch:SetScript("OnUpdate", function(_, dt)   -- (frames are made as they're first needed: a look each second)
	scaleAcc = scaleAcc + (dt or 0)
	if scaleAcc < 1 then return end
	scaleAcc = 0
	if ns.db then ns.ApplyScale() end
	if ns.SpeedLate then ns.SpeedLate() end   -- (Speed.lua: Goldfang's frames made since, timed too)
end)

function ns.SetScale(v)
	v = tonumber(v)
	if not v then return false end
	ns.db.settings.scale = math.max(0.6, math.min(1.6, v))
	ns.ApplyScale()
	return true
end

-- ------------------------------------------------------------------------- slash commands

SLASH_GOLDFANG1 = "/goldfang"
-- /gf too, at login, unless another addon has it (2026-12-21, the rival research: GatherForever registers /gf as well, and
-- with two owners the chat box gives it to whichever it reads last). With it taken, our chat lines say /goldfang instead
-- (ns.Print) and one line says so, once.
local function slashOwner(cmd)
	for name in pairs(SlashCmdList) do
		if name ~= "GOLDFANG" then
			local i, word = 1, _G["SLASH_" .. name .. "1"]
			while word do
				if type(word) == "string" and word:lower() == cmd then return name end
				i = i + 1
				word = _G["SLASH_" .. name .. i]
			end
		end
	end
end
function ns.ClaimShortSlash()
	ns.gfTaken = slashOwner("/gf") ~= nil
	if not ns.gfTaken then SLASH_GOLDFANG2 = "/gf" return end
	if ns.db and not ns.db.gfTakenSaid then
		ns.db.gfTakenSaid = true
		ns.Print("another addon also uses /gf, so Goldfang's command is /goldfang. The minimap button opens Goldfang too.")
	end
end
function ns.Slash() return ns.gfTaken and "/goldfang" or "/gf" end
-- the levelling guide's commands (Goldfang Guide, its own addon since 2026-11-29): without it, they say where it is
local GUIDE_CMDS = { guide = true, stay = true, steps = true, leaveout = true, unskip = true, path = true, dungeon = true,
	event = true, events = true, rep = true, group = true, dungeons = true, cleanup = true, catchup = true, skip = true, arrow = true }
SlashCmdList.GOLDFANG = function(msg)
	local raw = strtrim(msg or "")
	msg = raw:lower()
	if not ns.HasGuide and GUIDE_CMDS[msg:match("^(%S+)") or ""] then
		ns.Print("that's the leveling guide's: tick Goldfang Guide in the AddOns list (the AddOns button on the character " ..
			"screen) to use it.")
		return
	end
	if msg == "" then   -- (Details at Today, or closed if it's open: 2026-12-03, two layers)
		if ns.TogglePlan then ns.TogglePlan() end
	elseif msg == "tooltip" then
		ns.db.settings.tooltip = not ns.db.settings.tooltip
		ns.Print("tooltip lines " .. (ns.db.settings.tooltip and "on" or "off"))
	elseif msg:match("^reserve") then
		local v = ns.ParseMoney(msg:gsub("^reserve%s*", ""))
		if v then
			ns.db.settings.reserve = v
			ns.Print("keeping " .. ns.Money(v) .. " out of the craft budget")
			if ns.RefreshPlan then ns.RefreshPlan() end
		else
			ns.Print("reserve is " .. ns.Money(ns.Reserve and ns.Reserve() or 0) .. ". Set it with e.g. /gf reserve 50s or /gf reserve 1g")
		end
	elseif msg == "crowd" then
		if ns.CrowdDebug then ns.CrowdDebug() end
	elseif msg == "holds" then
		ns.db.settings.holds = not ns.HoldsOn()
		ns.Print(ns.HoldsOn() and "hold flips and gear snipes on: they can sit for days before they sell."
			or "hold flips and gear snipes paused (quick flips, trade-goods snipes and resets stay on).")
		if ns.AHInvalidate then ns.AHInvalidate("flip") end
		if ns.RefreshPlan then ns.RefreshPlan() end
	elseif msg == "train" then   -- what the guide thinks you could train, and what it last read from your trainer
		if ns.TrainReport then ns.TrainReport() end
	elseif msg == "check" then
		if ns.PrintSelfCheck then ns.PrintSelfCheck() end
	elseif msg == "hour" or msg:match("^hour%s+%d+") then   -- got an hour? (Gold.lua)
		if ns.HourPrint then ns.HourPrint(tonumber(msg:match("(%d+)")) or 60) end
	elseif msg == "watch" or msg:match("^watch%s") then   -- price alerts for an item (Gold.lua): a link or a name
		local arg = strtrim(raw:sub(6))
		local id = ns.ItemFromText and ns.ItemFromText(arg)
		if not id then
			local n = 0
			for _ in pairs(ns.Watched and ns.Watched() or {}) do n = n + 1 end
			ns.Print(string.format("/gf watch <item link or name>: Goldfang tells you when it's 20%%+ under its usual price " ..
				"(you watch %d; Details > Gold lists them).", n))
		else
			local on = ns.WatchToggle(id)
			ns.Print(((ns.ItemName and ns.ItemName(id)) or ("item " .. id)) .. (on and ": watching its price (Details > Gold)." or ": not watching it now."))
			if ns.RefreshDetails then ns.RefreshDetails() end
		end
	elseif msg == "new" or msg == "whatsnew" then   -- (Welcome.lua)
		if ns.WhatsNewOpen then ns.WhatsNewOpen(true) end
	elseif msg == "board" or msg:match("^board ") then   -- the leaderboard on goldfang.gg (Fun.lua)
		if ns.BoardCommand then ns.BoardCommand(raw:sub(7)) end
	elseif msg == "brag" then   -- your week, to copy into the Discord (Fun.lua)
		if ns.Brag then ns.Brag() end
	elseif msg == "tour" then   -- the first-time tour again (Fun.lua)
		if ns.Tour then ns.Tour() end
	elseif msg == "speed" or msg:match("^speed ") then   -- Goldfang's own slow moments (Speed.lua; Details > Settings > Help > Speed)
		if ns.SpeedPart then ns.SpeedPart("show").command(msg:sub(7)) end
	elseif msg == "trophies" then   -- (Fun.lua, 2026-11-30)
		if ns.ShowDetails then ns.ShowDetails("trophies") end
	elseif msg == "bounty" then
		local s = ns.BountyText and ns.BountyText()
		ns.Print(s and (s .. ".") or ("No bounty today (" .. ns.SettingPath("fun", "Daily bounty") .. ")."))
	elseif msg == "race" then
		local s = ns.RaceLine and ns.RaceLine()
		ns.Print(s and s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "") or "No gold race: it runs in a party where others have Goldfang.")
	elseif msg == "welcome" then
		if ns.WelcomeOpen then ns.WelcomeOpen() end
	elseif msg == "why" then   -- what the guide was thinking, saved for its author to play again (Goldfang_Guide's Why.lua)
		if ns.GuideWhy then ns.GuideWhy() else ns.Print("/gf why needs Goldfang Guide ticked in the AddOns list.") end
	elseif msg == "bug" or msg == "report" or msg == "idea" then   -- (Report.lua; not "route": that's Details' Route)
		if ns.ReportOpen then ns.ReportOpen(msg == "idea" and "idea" or "bug") end
	elseif msg == "scan" then   -- the AH price scan (Scan.lua), as the AH panel's "Scan prices" button
		local ok, why   -- (2026-11-24: "ns.ScanStart and ns.ScanStart()" kept only the first value: why was always nil)
		if ns.ScanStart then ok, why = ns.ScanStart() end
		ns.Print(ok and ("AH scan: " .. why .. ".") or ("Can't scan: " .. (why or "not loaded") .. "."))
	elseif msg == "bank" then
		local me = ns.PlayerName()
		local on = not (ns.IsBank and ns.IsBank(me))
		ns.SetBank(me, on)
		ns.Print(on and (me .. " is now a bank character: no leveling, questing or training steps for it. /gf bank again to undo.")
			or (me .. " is a normal character again."))
	elseif msg == "settings" or msg:match("^settings ") then
		-- the Settings, in the Details window (2026-11-27): /gf settings guide opens a category (its key or the start
		-- of its name: goal, guide, quests, money, characters, display)
		local want, cat = strtrim(msg:sub(10)):lower(), nil
		if want ~= "" then
			for _, c in ipairs(ns.SETTINGS or {}) do
				if not cat and (c.key == want or c.label:lower():sub(1, #want) == want) then cat = c.key end
			end
		end
		if ns.PlanTab then ns.PlanTab(cat and ("settings_" .. cat) or "settings") end
	elseif msg == "details" or msg == "summary" or msg == "today" or msg == "gold" or msg == "route" or msg == "market" or msg == "smithing" or msg == "crafting" or msg == "flips" or msg == "alts" or msg == "week" or msg == "stats" or msg == "quests" or msg == "plan" or msg == "characters" or msg == "review" then
		-- the window's tabs (details = Market, summary = Today, as before the tabs)
		local tab = msg == "details" and "market" or msg == "summary" and "today" or msg == "crafting" and "smithing" or msg
		if ns.PlanTab then ns.PlanTab(tab) end
	elseif msg == "reset" then
		ns.db.settings.window = nil
		if ns.db.settings.details then
			local d = ns.db.settings.details
			d.point, d.rel, d.x, d.y = nil, nil, nil, nil
		end
		ns.Print("window positions reset; /reload to apply")
	elseif msg == "ah" then
		ns.db.settings.ahPanel = ns.db.settings.ahPanel == false
		ns.Print("AH panel " .. (ns.db.settings.ahPanel and "opens with the auction house" or "off"))
	elseif msg == "vendor" then
		ns.db.settings.vendorPanel = ns.db.settings.vendorPanel == false
		ns.Print("vendor panel " .. (ns.db.settings.vendorPanel and "opens at merchants" or "off"))
	elseif msg:match("^maxprice") then
		local pct, range = ns.SetMaxPricePct(msg:gsub("^maxprice%s*", ""))   -- (one setter with Settings: Plan.lua)
		if pct then
			ns.Print(string.format("Buy tab max price = %d%% of the plan's price", pct))
		else
			ns.Print("usage: /gf maxprice 120  (percent of the plan's price, " .. range .. ")")
		end
	elseif msg == "guide" then   -- the levelling guide on or off
		ns.db.settings.guide = ns.db.settings.guide == false
		if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		ns.Print("Leveling guide " .. (ns.db.settings.guide ~= false and "on" or "off"))
	elseif msg == "guide reset" then   -- the steps you skipped, back
		if ns.GuideResetSkips then ns.GuideResetSkips() end
		-- (2026-11-22 review: quests left out on all your characters stay out, as you said Yes to them; it says where they
		-- come back)
		local out = ns.GuideLeftOutCount and ns.GuideLeftOutCount() or 0
		ns.Print("Guide: skipped steps are back." .. (out > 0 and string.format(
			" %d %s left out on all your characters (Details > Guide brings %s back).", out, out == 1 and "quest is" or "quests are",
			out == 1 and "it" or "them") or ""))
	elseif msg == "stay" then   -- keep the guide in this zone, or follow the route again
		if ns.GuideStay then ns.GuideStay() end
	elseif msg == "near" or msg:match("^near ") then   -- the arrow to the nearest repair, inn, trainer... (Services.lua)
		if ns.Near then ns.Near(msg:sub(6)) end
	elseif msg == "steps" then   -- the guide's full step list (Details > Guide)
		if ns.ShowDetails then ns.ShowDetails("guide") end
	elseif msg == "leaveout yes" or msg == "leaveout no" then   -- the guide's question after two skips (Guide.lua)
		if not (ns.GuideLeaveOut and ns.GuideLeaveOut(msg == "leaveout yes")) then ns.Print("Guide: nothing to answer.") end
	elseif msg == "learned" then   -- what Goldfang has learned from your play so far (Learn.lua)
		if ns.LearnReport then ns.LearnReport() end
	elseif msg == "unskip" then   -- bring back the last step you skipped
		local ok, why = true, nil
		if ns.GuideUnskip then ok, why = ns.GuideUnskip() end
		if not ok and not why then ns.Print("Guide: nothing skipped.") end   -- (why: it said so, a quest left out everywhere)
	elseif msg == "scale" or msg:match("^scale ") then   -- the size of Goldfang's frames (Settings > Size)
		-- 2026-11-22: an older "^scale" branch above caught this first and set only the window's own scale, which
		-- ns.ApplyScale then put back to Settings > Size within a second; that branch is gone
		if ns.SetScale(msg:match("^scale%s+(%S+)")) then
			ns.Print(string.format("Size: %d%%", math.floor(ns.db.settings.scale * 100 + 0.5)))
			if ns.RefreshPlan then ns.RefreshPlan() end
		else
			ns.Print(string.format("Size: %.2f (/gf scale 0.6 to 1.6)", ns.db.settings.scale or 1))
		end
	elseif msg == "path" or msg:match("^path ") then   -- the route: levelling or completionist
		-- (2026-11-25, the paths collapsed: Levelling or Completionist, and Mount money on top, /gf money; the old names
		-- still work: fast is Levelling, gold and balanced Levelling with Mount money on)
		local want = msg:match("^path%s+(%S+)")
		local map = { levelling = "levelling", leveling = "levelling", level = "levelling", all = "all",
			completionist = "all", complete = "all", fast = "levelling", gold = "levelling", balanced = "levelling",
			fastest = "levelling", every = "all" }   -- (Fastest and Every quest: the names shown since 2026-12-07)
		if want and ns.SetGuidePath and ns.SetGuidePath(map[want]) then
			if (want == "gold" or want == "balanced" or want == "fast") and ns.SetMountMoney then ns.SetMountMoney(want ~= "fast") end
			ns.Print("Guide: the " .. ns.GuidePathName() .. " route" .. (ns.MountMoney() and ", Mount money on." or "."))
		else
			ns.Print("Guide route: " .. (ns.GuidePathName and ns.GuidePathName() or "Fastest") .. " (/gf path fastest or every)")
		end
	elseif msg == "money" or msg:match("^money ") then   -- Mount money on or off (Settings > Mount money)
		local want = msg:match("^money%s+(%S+)")
		local on
		if want == "on" or want == "yes" then on = true elseif want == "off" or want == "no" then on = false
		elseif not want then on = not ns.MountMoney() end
		if on ~= nil and ns.SetMountMoney then
			ns.SetMountMoney(on)
			ns.Print("Mount money " .. (on and "on: farm stops when you're behind for the level 40 and 60 mounts, and the " ..
				"quests after 60 that pay well." or "off."))
		else
			ns.Print("Mount money: " .. (ns.MountMoney() and "on" or "off") .. " (/gf money on or off)")
		end
	elseif msg == "dungeon" or msg:match("^dungeon ") then   -- plan a dungeon run, or what's at its best now
		if ns.DungeonCommand then ns.DungeonCommand(msg:sub(9)) end
	elseif msg == "autoaccept" then   -- auto-accept quests on or off (Settings)
		ns.db.settings.autoAccept = not ns.db.settings.autoAccept
		ns.Print("Auto-accept quests: " .. (ns.db.settings.autoAccept and "on (hold Shift to stop it for one)" or "off"))
	elseif msg == "autoturnin" then   -- auto turn-in on or off (Settings)
		ns.db.settings.autoTurnIn = not ns.db.settings.autoTurnIn
		ns.Print("Auto hand-in quests: " .. (ns.db.settings.autoTurnIn and "on (a reward to choose waits for you; hold Shift to stop it for one)" or "off"))
	elseif msg == "event" or msg:match("^event ") or msg == "events" then   -- follow a world event's guide (Events.lua)
		if ns.EventCommand then ns.EventCommand(msg == "events" and "" or msg:sub(7)) end
	elseif msg == "class" or msg:match("^class ") then   -- your class quests first, or back to the route (Classes.lua)
		if ns.ClassCommand then ns.ClassCommand(msg:sub(7)) end
	elseif msg == "rep" or msg:match("^rep ") then   -- plan a faction's reputation quests
		if ns.RepCommand then ns.RepCommand(msg:sub(5)) end
	elseif msg == "xp" then   -- XP per hour, time to level, time per level
		if ns.PaceReport then ns.PaceReport() end
	elseif msg == "group" then   -- group and elite quests in the guide, or solo
		ns.db.settings.groupQuests = ns.db.settings.groupQuests == false
		if ns.db.settings.groupQuests then ns.db.groupChoice = nil end   -- (on again: each asked afresh)
		if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		ns.Print("Guide: group quests " .. (ns.db.settings.groupQuests ~= false and "in (asked once each)" or "out (solo)"))
	elseif msg == "goal60" or msg:match("^goal60 ") then   -- Mount money's target at 60
		local v = ns.ParseMoney and ns.ParseMoney(msg:match("^goal60%s+(.+)$") or "")
		if v and v > 0 and ns.SetGoal60(v) then
			ns.Print("Gold at 60: " .. ns.UI.PlainShort(v) .. " (Mount money aims for it).")
		else
			ns.Print("Gold at 60: " .. ns.UI.PlainShort(ns.db.settings.goal60 or 10000000) .. " (/gf goal60 1000g)")
		end
	elseif msg == "dungeons" then   -- dungeon quests in the route, or solo questing only
		ns.db.settings.dungeonQuests = ns.db.settings.dungeonQuests == false
		if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		ns.Print("Guide: dungeon quests " .. (ns.db.settings.dungeonQuests ~= false and "in your route" or "out (solo questing only)"))
	elseif msg == "cleanup" then   -- the quests in your log the guide won't use
		if ns.GuideCleanup then ns.GuideCleanup() end
	elseif msg == "catchup" then   -- starting from here: the catch-up card (Details > Guide > Catch up from here)
		if ns.CatchUpCommand then ns.CatchUpCommand() end
	elseif msg == "bags" then   -- the least valuable thing in your bags, in the Next box always or only when nearly full
		if ns.BagsToggle then ns.BagsToggle() end
	elseif msg == "skip" then   -- skip the guide's current step
		if ns.GuideSkip then ns.GuideSkip() end
	elseif msg == "arrow" then   -- the arrow on or off
		ns.db.settings.arrow = ns.db.settings.arrow == false
		if ns.GuideChanged then ns.GuideChanged() end
		ns.Print("Arrow " .. (ns.db.settings.arrow ~= false and "on" or "off"))
	elseif msg == "next" then   -- the Next box on or off
		ns.db.settings.questTracker = ns.db.settings.questTracker == false
		if ns.db.settings.questTracker then ns.db.settings.trackerCollapsed = nil end
		if ns.RefreshTracker then ns.RefreshTracker() end
		ns.Print("Guide box " .. (ns.db.settings.questTracker and "on" or "off: /gf next brings it back"))
	elseif msg == "session" then
		local delta, perHour, secs = ns.SessionStats()
		if delta then
			ns.Print(string.format("this session: %s in %d min (%s / hour)", ns.Money(delta), floor(secs / 60), ns.Money(perHour)))
		end
	else
		ns.Print("/gf - toggle the window · /gf today|plan|settings - the summary · /gf gold|route|quests|crafting|market|flips|characters|review - a Details section · /gf hour 60 - got an hour? a gold plan for it · /gf watch <item> - tell me when it's cheap · /gf check - does everything work on this client · /gf bug (or /gf idea) - report a bug, a route oddity or an idea · /gf new - what's new · /gf welcome - the welcome and its questions · /gf reserve 50s - gold to keep out of the budget · /gf bank - mark this character as a bank (no leveling steps) · /gf holds - hold flips and gear snipes on/off (off by default) · /gf guide - leveling guide on/off · /gf path fastest|every - the guide's route · /gf money on|off - mount money stops · /gf skip - skip the guide's step · /gf bags - the least valuable thing in your bags (click sells at a vendor, shift-click deletes) ·/gf stay - keep the guide in this zone · /gf arrow - arrow on/off · /gf next - Guide box on/off · /gf ah - AH panel on/off · /gf vendor - merchant panel on/off · /gf maxprice 120 - Buy tab max price, % of the plan's price · /gf scale 0.8 - size of the window, Guide box, arrow and buttons (or Ctrl+wheel) · /gf reset - reset window position · /gf session - gold this session · /gf learned - what Goldfang has learned from your play · /gf speed - Goldfang's slow moments (Details > Settings > Help > Speed) · /gf tooltip - toggle tooltip lines")
	end
end
