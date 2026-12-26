-- Goldfang activity log: the raw data the pipeline uses to measure what each way of playing earns
-- (questing, grinding, fishing, gathering, dungeons) in gold and XP per hour, and to plan the fastest route to your goal.
-- Read-only listeners: it never casts, loots, targets or clicks anything.
--   * every minute: seconds out in the world (not resting, not AFK), XP gained, money earned (not AH/mail/vendor)
--   * QUEST_TURNED_IN: quest ID with its XP and gold reward
--   * loot windows: what kind (IsFishingLoot = fishing; GetLootSourceInfo = game object (node) or creature),
--     the items that reached your bags, the coin and the zone (for your best gathering zone)
local _, ns = ...

local secret = ns.Secret
-- a value an addon may read (Midnight-era clients hide some unit values in combat as "secret")
local readable = ns.Readable

-- ---------------------------------------------------------------- XP as a running total

local lastLevel, lastXP, lastMax
local function XPGained()
	local lvl, xp, max = UnitLevel("player"), UnitXP("player"), UnitXPMax and UnitXPMax("player")
	if secret(xp) then return 0 end
	local gained = 0
	if lastLevel then
		if lvl == lastLevel then
			gained = math.max(0, xp - lastXP)
		elseif lvl > lastLevel then
			gained = math.max(0, (lastMax or lastXP) - lastXP) + xp   -- across a level-up
		end
	end
	lastLevel, lastXP, lastMax = lvl, xp, max
	return gained
end

-- rested XP (2026-12-07: a dungeon run's XP apart from the game's rates): the pool left (GetXPExhaustion, nil: none);
-- its drop over a minute is the bonus the minute's kills got, at most the XP gained. nil: not known (a secret value)
local lastRested
local function RestedUsed(xp)
	local r
	if GetXPExhaustion then
		r = GetXPExhaustion()
		if secret(r) then r = nil else r = tonumber(r) or 0 end
	end
	local used = (r and lastRested) and math.min(math.max(0, lastRested - r), xp or 0) or nil
	lastRested = r
	return used
end

-- the group: its size (1 solo), and in an instance how many of it are in there with you (the roster's zones; else
-- those the game shows you). nil: not known
local function GroupNow(inside)
	local n
	if GetNumGroupMembers then n = GetNumGroupMembers() end
	if not readable(n) or type(n) ~= "number" then return nil end
	n = math.max(1, n)
	if not inside or n == 1 then return n, inside and 1 or nil end
	local zones, mine, me = {}, nil, UnitName and UnitName("player")
	for i = 1, GetRaidRosterInfo and n or 0 do
		local name, _, _, _, _, _, z, online = GetRaidRosterInfo(i)
		if readable(name) and readable(z) then
			zones[#zones + 1] = (secret(online) or online ~= false) and z or false
			-- (you: by your unit in a raid, else by name; a roster name can carry the realm or a surname your
			-- UnitName doesn't, "Name-Realm": the review, 2026-12-08)
			local raid = IsInRaid and IsInRaid() and UnitIsUnit and UnitIsUnit("raid" .. i, "player")
			if (readable(raid) and raid) or name == me or (me and name:sub(1, #me + 1) == me .. "-") or (me and name:sub(1, #me + 1) == me .. " ") then
				mine = z
			end
		end
	end
	local here = 0
	if mine then
		for _, z in ipairs(zones) do if z == mine then here = here + 1 end end
		return n, math.max(1, here)
	end
	if not (UnitExists and UnitIsVisible) then return n, nil end
	-- (in a raid: the raid's units, you among them; else your party's four)
	local raid = IsInRaid and IsInRaid()
	raid = readable(raid) and raid
	here = raid and 0 or 1
	for i = 1, raid and 40 or 4 do
		local u = (raid and "raid" or "party") .. i
		local v = UnitExists(u) and UnitIsVisible(u)
		if readable(v) and v then here = here + 1 end
	end
	return n, here
end

-- ---------------------------------------------------------------- minute buckets

local bucket = { secs = 0, xp = 0, money = 0, seen = 0, tapped = 0, samples = 0 }
local live = {}   -- the last minute of samples: { t, seen, tapped } (the crowd meter on the Today card)
local lastTick

-- Crowding (2026-11-14: "find under populated areas where the gold income is higher as I'm not fighting for spawns"):
-- every 10 s out in the world, the living hostile mobs on your nameplates and how many someone else has tagged.
-- Read-only: it looks at the nameplates the game already shows (enemy nameplates must be on to count).
-- The nameplates on screen, as unit tokens ("nameplate3"), kept from NAME_PLATE_UNIT_ADDED / _REMOVED
-- (2026-11-14: with Platynator / EllesmereUI the frame lookup found nothing: "no hostile mobs in view" among
-- a camp of centaurs). C_NamePlate.GetNamePlates is only a fallback.
local plates = {}
local plateWatch = CreateFrame("Frame")
pcall(plateWatch.RegisterEvent, plateWatch, "NAME_PLATE_UNIT_ADDED")
pcall(plateWatch.RegisterEvent, plateWatch, "NAME_PLATE_UNIT_REMOVED")
plateWatch:SetScript("OnEvent", function(_, event, unit)
	if type(unit) ~= "string" then return end
	plates[unit] = event == "NAME_PLATE_UNIT_ADDED" or nil
end)

-- Other players near you (2026-11-14: "its very busy here and both mobs were tagged"): the players outside your group
-- whose nameplates are on screen (friendly player nameplates must be on to see your own faction). Not the combat log:
-- Forever is a restricted (Midnight-era) client and addons can't register COMBAT_LOG_EVENT_UNFILTERED there (DBM and
-- Platynator skip it too); 0.14.2 tried and that would stop this file loading.
local function otherPlayer(unit)
	if UnitExists and not UnitExists(unit) then return false end
	local player = UnitIsPlayer(unit)
	if not (readable(player) and player) then return false end
	local me = UnitIsUnit and UnitIsUnit(unit, "player")
	if not readable(me) or me then return false end
	local party, raid = UnitInParty and UnitInParty(unit), UnitInRaid and UnitInRaid(unit)
	if (readable(party) and party) or (readable(raid) and raid) then return false end
	return true
end

local function plateUnits()
	local out = {}
	for unit in pairs(plates) do out[#out + 1] = unit end
	if #out == 0 and C_NamePlate and C_NamePlate.GetNamePlates then
		for _, plate in ipairs(C_NamePlate.GetNamePlates() or {}) do
			local unit = plate.namePlateUnitToken or (plate.UnitFrame and plate.UnitFrame.unit)
			if unit then out[#out + 1] = unit end
		end
	end
	return out
end

-- one nameplate: is it a living hostile mob, and is it tagged by someone else (nil = the game won't say)?
local function plateInfo(unit)
	if UnitExists and not UnitExists(unit) then return false end
	local attack, player, dead = UnitCanAttack("player", unit), UnitIsPlayer(unit), UnitIsDead(unit)
	if not (readable(attack) and attack) then return false end
	if readable(player) and player then return false end
	if readable(dead) and dead then return false end
	local denied = UnitIsTapDenied and UnitIsTapDenied(unit)
	if not readable(denied) then return true, nil end
	return true, denied and true or false
end

-- how many living mobs you could tag are in view among these NPC ids ({[id] = true}): your nameplates and your target
-- (the guide's spawn groups: Paths.lua's ns.SpawnWatch sets a worked-out group aside)
function ns.WantedInView(ids)
	local n, seen = 0, {}
	local units = plateUnits()
	units[#units + 1] = "target"
	for _, unit in ipairs(units) do
		local g = UnitGUID and UnitGUID(unit)
		local id = type(g) == "string" and not secret(g) and tonumber(g:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
		if id and ids[id] and not seen[g] then
			seen[g] = true
			local mob, denied = plateInfo(unit)
			if mob and not denied then n = n + 1 end
		end
	end
	return n
end

function ns.SampleCrowd()
	if not (ns.IsOutInWorld and ns.IsOutInWorld()) then return end
	-- (not in a dungeon, raid or battleground: no one to share mobs with there, and a raid's 40 nameplates looked through
	-- every 10 s, each one redrawing the Next box. 2026-12-09)
	if ns.InstanceKind and ns.InstanceKind() then return end
	local seen, tapped, near = 0, 0, 0
	for _, unit in ipairs(plateUnits()) do
		local mob, denied = plateInfo(unit)
		if mob then
			seen = seen + 1
			if denied then tapped = tapped + 1 end
		elseif otherPlayer(unit) then
			near = near + 1
		end
	end
	bucket.seen, bucket.tapped, bucket.samples = bucket.seen + seen, bucket.tapped + tapped, bucket.samples + 1
	bucket.others = math.max(bucket.others or 0, near)
	table.insert(live, { t = time(), seen = seen, tapped = tapped, others = near, zone = ns.CurrentZone() or nil })
	while #live > 6 do table.remove(live, 1) end
	if ns.OnCrowdSample then ns.OnCrowdSample() end
end

-- Mob names by NPC id, as you target them, mouse over them, talk to them or their nameplates show (for naming what
-- you're grinding). On a client not in English they're kept (GoldfangDB.npcNames): the target button goes by the name
-- the game shows, and the data's are English (ns.NpcTargetName, 2026-11-30)
ns.npcNames = ns.npcNames or {}
local NPC_NAMES_MAX = 5000   -- (kept names: past this the list starts again)
local function noteName(unit)
	local g = UnitGUID and UnitGUID(unit)
	if type(g) ~= "string" or secret(g) then return end
	local kind, id = g:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)")
	local n = UnitName(unit)
	if kind == "Creature" and id and type(n) == "string" and not secret(n) then
		id = tonumber(id)
		ns.npcNames[id] = n
		if ns.db and ns.EnglishClient and not ns.EnglishClient() then
			local kept = ns.db.npcNames
			if type(kept) ~= "table" then kept = {}; ns.db.npcNames = kept; ns.db.npcNamesN = 0 end
			if kept[id] ~= n then
				if kept[id] == nil then ns.db.npcNamesN = (ns.db.npcNamesN or 0) + 1 end
				if ns.db.npcNamesN > NPC_NAMES_MAX then kept = { }; ns.db.npcNames = kept; ns.db.npcNamesN = 1 end
				kept[id] = n
				if ns.LocalNpcSeen then ns.LocalNpcSeen(id) end   -- (a step showing them in English: worded again)
			end
		end
	end
end
local names = CreateFrame("Frame")
pcall(names.RegisterEvent, names, "PLAYER_TARGET_CHANGED")
pcall(names.RegisterEvent, names, "NAME_PLATE_UNIT_ADDED")
pcall(names.RegisterEvent, names, "UPDATE_MOUSEOVER_UNIT")
pcall(names.RegisterEvent, names, "GOSSIP_SHOW")
pcall(names.RegisterEvent, names, "QUEST_DETAIL")
-- (every window an NPC opens names them: the guide's steps show who in the client's language, Locale.lua; 2026-12-13)
for _, e in ipairs({ "QUEST_GREETING", "QUEST_PROGRESS", "QUEST_COMPLETE", "MERCHANT_SHOW", "TRAINER_SHOW" }) do
	pcall(names.RegisterEvent, names, e)
end
local UNIT_OF = { PLAYER_TARGET_CHANGED = "target", UPDATE_MOUSEOVER_UNIT = "mouseover", GOSSIP_SHOW = "npc", QUEST_DETAIL = "npc",
	QUEST_GREETING = "npc", QUEST_PROGRESS = "npc", QUEST_COMPLETE = "npc", MERCHANT_SHOW = "npc", TRAINER_SHOW = "npc" }
names:SetScript("OnEvent", function(_, event, unit) pcall(noteName, UNIT_OF[event] or unit) end)

-- What you're grinding right now, from this session's loot (2026-11-14: "should I keep grinding where I am"): the mob of
-- your latest kills (in the last 5 minutes), its gold per kill (coin + loot at what it sells for; a Classic estimate
-- until you've looted GRIND_MIN of it) and your kills an hour on it. nil if you aren't killing anything.
local GRIND_MIN, GRIND_GAP = 5, 180
-- the session's loot looked through once, then only the rows added since (each row was decoded at every redraw of the
-- Next box, ~20% of it; 2026-12-09, the owner's saved state, "seeing stutters still"). Again from the session's start
-- when the session, the list or the prices change
local grind
local function grindRows(s)
	local loot = ns.db.loot
	local g = grind
	if not (g and g.s == s and g.start == s.start and g.char == s.char and g.loot == loot and g.data == ns.data
			and g.prices == ns.prices and g.n <= #loot and (g.n == 0 or loot[g.n] == g.lastRow)) then
		local from = #loot + 1
		for i = #loot, 1, -1 do
			if (ns.RowTime(loot[i]) or 0) < s.start then break end
			from = i
		end
		g = { s = s, start = s.start, char = s.char, loot = loot, data = ns.data, prices = ns.prices, n = from - 1, by = {} }
		grind = g
	end
	local by = g.by
	for i = g.n + 1, #loot do   -- (oldest first: each mob's times in order, the newest kill last)
		local l = ns.LootRow(loot[i])
		if (l.t or 0) >= s.start and l.c == s.char and l.k == "mob" and type(l.n) == "table" then
			local npc, count = next(l.n)
			if npc and next(l.n, npc) == nil then   -- one kind of mob in the window
				local m = by[npc]
				if not m then m = { npc = npc, corpses = 0, value = 0, times = {} }; by[npc] = m end
				m.corpses = m.corpses + count
				m.value = m.value + (l.coin or 0)
				for id, q in pairs(l.items or {}) do m.value = m.value + q * ns.LootValue(tonumber(id) or id) end
				m.times[#m.times + 1] = l.t
				g.last = l
			end
		end
	end
	g.n, g.lastRow = #loot, loot[#loot]
	return by, g.last
end
ns.SessionGrindReset = function() grind = nil end   -- (tests)
function ns.SessionGrind(ev, pace)
	local s = ns.session
	if not (s and ns.db and ns.db.loot) then return nil end
	local by, last = grindRows(s)
	if not last or time() - last.t > 300 then return nil end
	local npc = next(last.n)
	local m = by[npc]
	-- (a grind is a few of the same: one Broodmother Valraxx was "~89/h est. = ~3g 30s/h: keep going, it beats questing",
	-- and she's one named mob. 2026-12-24, the play review)
	if m.corpses < GRIND_MIN then return nil end
	local est = ev and ev[npc]   -- { k = copper per kill, n = name } (packed records: Pack.lua)
	local perKill, src
	if m.corpses >= GRIND_MIN then
		-- your kills, with the Classic estimate counting as 10 kills while there are few of yours
		local w = est and 10 or 0
		perKill, src = (m.value + (est and est.k or 0) * w) / (m.corpses + w), string.format("%d kills", m.corpses)
	elseif est then
		perKill, src = est.k, "Classic est."
	else
		perKill, src = m.value / m.corpses, string.format("%d kill%s", m.corpses, m.corpses == 1 and "" or "s")
	end
	-- your pace on it: runs of kills with gaps under GRIND_GAP seconds
	local n, secs, run = 0, 0, { m.times[1] }
	local function close()
		if #run >= GRIND_MIN then
			local span = run[#run] - run[1]
			n, secs = n + #run, secs + span + span / (#run - 1)
		end
	end
	for i = 2, #m.times do
		if m.times[i] - run[#run] <= GRIND_GAP then run[#run + 1] = m.times[i] else close(); run = { m.times[i] } end
	end
	close()
	local kph = (n >= GRIND_MIN and secs > 0) and (n * 3600 / secs) or pace or 30
	return { npc = npc, name = (est and est.n) or (ns.NpcTargetName and ns.NpcTargetName(npc)) or "these mobs", corpses = m.corpses, perKill = perKill,
		kph = kph, measuredPace = n >= GRIND_MIN, gph = perKill * kph, source = src }
end

-- /gf crowd: what the crowd meter sees right now, for checking it in game
function ns.CrowdDebug()
	local units = plateUnits()
	local mobs, tapped, hidden = 0, 0, 0
	for _, unit in ipairs(units) do
		local mob, denied = plateInfo(unit)
		if mob then
			mobs = mobs + 1
			if denied == nil then hidden = hidden + 1 elseif denied then tapped = tapped + 1 end
		end
	end
	local n = 0
	for _ in pairs(plates) do n = n + 1 end
	ns.Print(string.format("crowd: %d nameplates (%d from events, %d from the frame list), %d hostile mobs, %d tagged by others, " ..
		"%d with tagging hidden; out in the world: %s", #units, n, C_NamePlate and C_NamePlate.GetNamePlates and #(C_NamePlate.GetNamePlates() or {}) or 0,
		mobs, tapped, hidden, tostring(ns.IsOutInWorld and ns.IsOutInWorld())))
end

-- The area as it is right now, in YOUR copy of the zone (sharding makes realm-wide counts useless for spawns):
-- seen, tapped (summed over the samples of the last minute), samples; nil if too few or you've moved zone.
-- {seen, tapped (the latest sample: what's on screen now), others (players fighting nearby, last minute),
--  share (tagged share over the last minute's samples)} once there are 3 samples in this zone; else nil
function ns.LiveCrowd()
	local zone = ns.CurrentZone() or nil
	local seen, tapped, n, last = 0, 0, 0, nil
	for _, s in ipairs(live) do
		if time() - s.t <= 65 and s.zone == zone then seen, tapped, n, last = seen + s.seen, tapped + s.tapped, n + 1, s end
	end
	if n < 3 then return nil end
	return { seen = last.seen, tapped = last.tapped, others = ns.OthersNearby(), share = seen > 0 and tapped / seen or 0 }
end

-- the most other players in view in one sample over the last minute, in this zone
function ns.OthersNearby()
	local zone = ns.CurrentZone() or nil
	local most = 0
	for _, s in ipairs(live) do
		if time() - s.t <= 65 and s.zone == zone then most = math.max(most, s.others or 0) end
	end
	return most
end

function ns.OnFieldMoney(delta)   -- called by Core for money that isn't AH, mail, bank, trade or vendor
	bucket.money = bucket.money + delta
	if ns.LevelCoin then ns.LevelCoin(delta) end   -- (this level's coin: Fun.lua)
	if ns.HourCoin then ns.HourCoin(delta) end     -- (a timed gold plan's: Gold.lua)
end

local function Tick()
	local now = GetTime()
	if lastTick and ns.IsOutInWorld and ns.IsOutInWorld() then
		bucket.secs = bucket.secs + math.min(now - lastTick, 120)
	end
	lastTick = now
	bucket.xp = bucket.xp + XPGained()
	local rx = RestedUsed(bucket.xp)
	if ns.db and (bucket.secs > 0 or bucket.xp > 0 or bucket.money ~= 0) then
		-- d = 1: in a dungeon or raid (a 5-man run is its own way of earning; the zone is the instance's name)
		local kind = ns.InstanceKind()
		local d = (kind == "party" or kind == "raid") and 1 or nil
		local ok, g, gi = pcall(GroupNow, d)   -- (a unit value the game hides where it wasn't expected: not known, the minute kept)
		if not ok then g, gi = nil, nil end
		table.insert(ns.db.minutes, ns.MinuteString({ t = time(), c = ns.CharKey(), f = math.floor(bucket.secs + 0.5), x = bucket.xp, m = bucket.money,
			z = ns.CurrentZone() or nil, d = d,
			s = bucket.samples > 0 and bucket.seen or nil, tp = bucket.samples > 0 and bucket.tapped or nil,
			sn = bucket.samples > 0 and bucket.samples or nil, op = (bucket.others or 0) > 0 and bucket.others or nil,
			rx = rx, g = g, gi = gi }))
	end
	bucket = { secs = 0, xp = 0, money = 0, seen = 0, tapped = 0, samples = 0 }
end

-- ---------------------------------------------------------------- loot

local looting   -- { t, kind, bags, money } while a loot window is open / its items arrive

local function lootKind()
	if IsFishingLoot and IsFishingLoot() then return "fish" end
	if not GetLootSourceInfo then return "other" end
	local node, mob = false, false
	for slot = 1, math.max(1, GetNumLootItems and GetNumLootItems() or 1) do
		local src = { GetLootSourceInfo(slot) }
		for i = 1, #src, 2 do
			local g = src[i]
			if type(g) == "string" and not secret(g) then
				local kind = g:match("^(%a+)-")
				if kind == "GameObject" then node = true elseif kind == "Creature" or kind == "Vehicle" then mob = true end
			end
		end
	end
	if node then return "node" end
	if mob then return "mob" end
	return "other"
end

-- Which mobs this loot window is from (2026-11-14: mob farm suggestions need drop rates per mob, from your own kills):
-- {npcID = corpses} for each creature not looted before. A second window on a corpse you've looted is skinning.
local seenCorpse, seenCount = {}, 0
local function lootSources()
	local npcs, fresh, again = {}, 0, 0
	if not (GetNumLootItems and GetLootSourceInfo) then return npcs, fresh, again end
	local done = {}
	for slot = 1, GetNumLootItems() or 0 do
		local src = { GetLootSourceInfo(slot) }
		for i = 1, #src, 2 do
			local g = src[i]
			if type(g) == "string" and not secret(g) and not done[g] then
				done[g] = true
				local kind, id = g:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)")
				id = tonumber(id)
				if (kind == "Creature" or kind == "Vehicle") and id then
					if seenCorpse[g] then
						again = again + 1
					else
						seenCorpse[g], seenCount, fresh = time(), seenCount + 1, fresh + 1
						npcs[id] = (npcs[id] or 0) + 1
					end
				end
			end
		end
	end
	if seenCount > 400 then   -- corpses decay in minutes: forget old ones
		for g, t in pairs(seenCorpse) do
			if time() - t > 900 then seenCorpse[g], seenCount = nil, seenCount - 1 end
		end
	end
	return npcs, fresh, again
end

local lastSkin   -- GetTime() of your last Skinning cast
local function isSkinning(spellID)
	if not readable(spellID) then return false end
	local skin = ns.SpellName(8613)   -- Skinning (Apprentice); every rank has the same name (ns.SpellName: one way to name a spell)
	return skin ~= nil and ns.SpellName(spellID) == skin
end

local function Finish(which)
	if which and which ~= looting then return end   -- a later window is open: its own close finishes it
	local l = looting
	looting = nil
	if not l or not ns.db then return end
	local items, any = {}, false
	for id, q in pairs(ns.BagCounts and ns.BagCounts() or {}) do
		local d = q - (l.bags[id] or 0)
		if d > 0 then items[id], any = d, true end
	end
	local coin = math.max(0, GetMoney() - l.money)
	if any or coin > 0 or l.npcs then
		local row = { t = l.t, c = ns.CharKey(), k = l.kind, items = items, coin = coin, z = l.zone, n = l.npcs }
		table.insert(ns.db.loot, ns.LootString(row))
		if ns.KillNote then pcall(ns.KillNote, row) end   -- (your own drop chances: Kills.lua)
		if ns.FarmNote then pcall(ns.FarmNote, row) end   -- (a farm session running: Farm.lua)
		if any and ns.OnLooted then pcall(ns.OnLooted, items) end   -- (Gold.lua: "worth keeping")
	end
end

local function OnLootOpened()
	if looting and looting.open then
		-- LOOT_READY then LOOT_OPENED for the same window: only fill in what the first event couldn't read
		if looting.kind == "other" then
			looting.kind = lootKind()
			if looting.kind == "mob" and not looting.skinCast then
				local n, fresh, again = lootSources()
				if fresh > 0 then looting.npcs = n elseif again > 0 then looting.kind = "skin" end
			elseif looting.kind == "mob" then
				looting.kind = "skin"
			end
		end
		return
	end
	if looting then Finish() end   -- auto-loot can open the next window before the last one's items settled
	local kind, npcs = lootKind(), nil
	local skinCast = lastSkin ~= nil and GetTime() - lastSkin < 3
	if kind == "mob" and skinCast then
		lootSources()   -- note the corpse as seen
		kind = "skin"
	elseif kind == "mob" then
		local n, fresh, again = lootSources()
		if fresh > 0 then
			npcs = n
		elseif again > 0 then
			kind = "skin"   -- a corpse you've looted already: skinning (its leather isn't the mob's drop)
		end
	end
	looting = { t = time(), kind = kind, bags = ns.BagCounts and ns.BagCounts() or {}, money = GetMoney(), npcs = npcs,
		zone = ns.CurrentZone() or nil, open = true, skinCast = skinCast or nil }
end

local function OnLootClosed()
	local l = looting
	if l then
		l.open = nil
		C_Timer.After(0.5, function() Finish(l) end)   -- items reach the bags just after the window closes
	end
end

-- ---------------------------------------------------------------- events

local f = CreateFrame("Frame")
-- pcall: an event the client doesn't have would throw and stop this file loading
for _, e in ipairs({ "PLAYER_LOGIN", "QUEST_TURNED_IN", "LOOT_READY", "LOOT_OPENED", "LOOT_CLOSED" }) do
	pcall(f.RegisterEvent, f, e)
end
-- your own casts only (every unit's casts around you would wake this up in a city or a raid)
if f.RegisterUnitEvent then pcall(f.RegisterUnitEvent, f, "UNIT_SPELLCAST_SUCCEEDED", "player")
else pcall(f.RegisterEvent, f, "UNIT_SPELLCAST_SUCCEEDED") end
f:SetScript("OnEvent", function(_, event, ...)
	if event == "PLAYER_LOGIN" then
		if ns.KillsReady then pcall(ns.KillsReady) end
		XPGained(); RestedUsed()       -- baselines
		lastTick = GetTime()
		C_Timer.NewTicker(10, function()
			local ok, err = pcall(ns.SampleCrowd)
			if not ok and ns.NoteError then ns.NoteError(err) end
		end)
		C_Timer.NewTicker(60, ns.Timed and ns.Timed("Every minute: activity", Tick) or Tick)
	elseif not ns.db then
		return
	elseif event == "QUEST_TURNED_IN" then
		local id, xp, money = ...
		if id and not secret(id) then
			table.insert(ns.db.quests, { t = time(), c = ns.CharKey(), q = id, x = (not secret(xp)) and xp or nil,
				m = (not secret(money)) and money or nil })
		end
	elseif event == "LOOT_READY" or event == "LOOT_OPENED" then
		-- LOOT_READY comes first (before auto-loot empties the slots); the snapshot is taken on whichever arrives first
		OnLootOpened()
	elseif event == "UNIT_SPELLCAST_SUCCEEDED" then
		local unit, _, spellID = ...
		if unit == "player" and isSkinning(spellID) then lastSkin = GetTime() end
	elseif event == "LOOT_CLOSED" then
		OnLootClosed()
	end
end)

function ns.FlushActivity()   -- logout: write the partial minute
	Tick()
	Finish()
end
