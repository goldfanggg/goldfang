-- Pickpocketing for rogues (2026-12-08, the gold methods report, approved by the owner):
--   * at 58+, a Blackrock Depths pickpocket lap as a gold method: Details > Gold (the route, its rates, what to watch
--     for) and the "Got some time?" plan (/gf hour), within the dungeon entry limit (Instances.lua);
--   * while leveling, a quiet "Pick Pocket" row on the guide box when the step's mobs right by you have pockets (Quests.lua's
--     pp: the mobs Classic gives pickpocket loot, wowgold.questdb), once a camp, out of combat, Pick Pocket known.
-- Read-only: it names mobs and places; you do the stealing.
local _, ns = ...

local PICK_POCKET = 921   -- (the spell, every rank)
-- The BRD lap's figures are reported, not measured (ConquestCapped's pickpocket farming guide, 26 Nov-7 Dec; Elyxir's BRD
-- rogue guide, 2 Dec; read 2026-12-07): pickpocketing alone at 58-60 with Master of Deception 3/3, 45-55g an hour
-- (Elyxir ~45); with Pyromancer Loregrain, Plugger Spazzring and the Relic Coffers at 60, 70-100g; about 80% of it coin
-- (a 16 min lap: ~10g coin, ~2g items); pockets refill in 8-10 min, so laps of 12-20 min fit 3-5 entries an hour. Your
-- own laps replace the figures once there are OWN_MINS of them (Activity.lua's minutes in the dungeon)
local BRD = { name = "Blackrock Depths", id = 230, level = 58, lo = 45, hi = 55, bossLo = 70, bossHi = 100, coin = 80 }
local OWN_MINS = 30
local LAP_MINS = 16   -- (a lap's length, the guides': 12-20 min)
-- the lap: the mob names are Classic's (the cmangos world data: the dwarves there with pickpocket loot), the order the
-- guides'. Inside a dungeon the game hides your position, so the places are named, not pointed at
local STEPS = {
	{ "Get there", "Blackrock Mountain, between Searing Gorge and Burning Steppes" },
	{ "Stealth in, Pick Pocket the guards", "Anvilrage Guardsmen, Footmen and Wardens on the way to the Detention Block" },
	{ "The Ring of Law's stands", "Arena Spectators" },
	{ "Shadowforge City", "Shadowforge Peasants and Citizens" },
	{ "The Grim Guzzler", "Grim, Guzzling and Hammered Patrons" },
	{ "Optional, at 60: the bosses", "Plugger Spazzring at the bar, Pyromancer Loregrain, the Relic Coffers" },
	{ "Out and reset", "Pockets refill in 8-10 min: a 12-20 min lap, 3-5 entries an hour" },
}
local WATCH = {
	"Bloodhounds see through stealth: go round them.",
	"Fireguards (fire elementals) break stealth: keep clear.",
	"A death costs most of the hour: 40-60g instead of 70-100g with the bosses.",
	"Poisons and Blinding Powder are bind-on-pickup for now (Nov 25): keep them.",
	"Heavy Junkboxes need Lockpicking 250; they're worth a few silver.",
}

local secret = ns.Secret
function ns.IsRogue()
	if not UnitClass then return false end
	local _, cls = UnitClass("player")
	return cls == "ROGUE"
end
function ns.KnowsPickPocket()
	local f = IsPlayerSpell or IsSpellKnown
	if not f then return false end
	local ok, v = pcall(f, PICK_POCKET)
	return ok and v == true
end
local gold = ns.UI.PlainShort

-- your own laps in the dungeon: copper an hour and minutes, from the activity log (kept 60 s). Only laps: solo minutes
-- there (g, the group's size, 1) since you could run it (since, set the first time the lap is offered: level 58 and
-- Pick Pocket known), not questing there before 58 or a group run (the review, 2026-12-08)
local own, ownAt = nil, -999
local function measured(since)
	local t = GetTime and GetTime() or 0
	if t - ownAt < 60 then return own end
	ownAt, own = t, nil
	local me, secs, money = ns.CharKey(), 0, 0
	for _, r in ipairs(ns.db and ns.db.minutes or {}) do
		if type(r) ~= "string" or r:find(BRD.name, 1, true) then   -- (only the dungeon's rows decoded)
			local m = ns.MinuteRow(r)
			if m and m.c == me and m.z == BRD.name and m.d and m.g == 1 and (m.t or 0) >= since then
				secs, money = secs + (m.f or 60), money + (m.m or 0)
			end
		end
	end
	if secs >= OWN_MINS * 60 then own = { gph = money * 3600 / secs, mins = math.floor(secs / 60) } end
	return own
end

-- the lap, for a rogue of BRD.level who knows Pick Pocket: { gph (copper, what the plan counts), own, left (entries) }
function ns.PickpocketBRD()
	local lv = UnitLevel and UnitLevel("player") or 1
	if secret(lv) or lv < BRD.level or not ns.IsRogue() or not ns.KnowsPickPocket() then return nil end
	local since = 0
	if ns.db then
		if type(ns.db.ppSince) ~= "table" then ns.db.ppSince = {} end
		local k = ns.CharKey()
		ns.db.ppSince[k] = ns.db.ppSince[k] or time()
		since = ns.db.ppSince[k]
	end
	local m = measured(since)
	return { gph = m and m.gph or BRD.lo * 10000, own = m,
		left = ns.DungeonEntriesLeft and ns.DungeonEntriesLeft(BRD.name, nil, BRD.id) or 5 }
end

-- the "Got some time?" plan's candidate: none when this hour's entries there are used up
function ns.PickpocketHour()
	local p = ns.PickpocketBRD()
	if not p or p.left <= 0 then return nil end
	-- (maxMins: a lap an entry, LAP_MINS each; an hour plan doesn't promise more laps than the entries left)
	return { title = "Pick pockets in " .. BRD.name, gph = p.gph, maxMins = p.left * LAP_MINS,
		sub = p.own and string.format("Your own laps: %s an hour", gold(p.gph))
			or string.format("Reported %d-%dg an hour; Details > Gold has the lap", BRD.lo, BRD.hi) }
end

-- the entrance (Goldfang Guide's dungeon data, your side's): { area, x, y, who } or nil
local function entrance()
	if not (ns.DungeonList and ns.DungeonEntrance) then return nil end
	for _, d in ipairs(ns.DungeonList()) do
		if d.name == BRD.name then return ns.DungeonEntrance(d) end
	end
	return nil
end

-- Details > Gold: the lap
function ns.PickpocketItems(items)
	local p = ns.PickpocketBRD()
	if not p then return end
	local rate = p.own and string.format("Your own laps: %s an hour over %d min", gold(p.gph), p.own.mins)
		or string.format("Reported %d-%dg an hour, %d-%dg with the bosses", BRD.lo, BRD.hi, BRD.bossLo, BRD.bossHi)
	items[#items + 1] = { header = "Pick pockets in " .. BRD.name, note = "rogues " .. BRD.level .. "+" }
	items[#items + 1] = { title = rate, sub = string.format("about %d%% of it coin · %d of 5 entries left this hour", BRD.coin, math.max(0, p.left)),
		value = "~" .. ns.UI.Coin(p.gph, true) .. "/h", icon = "Interface\\Icons\\INV_Misc_Bag_11",
		tip = "From player guides (Nov 26-Dec 7), with Master of Deception 3/3; the bosses at 60. Not measured "
			.. "by Goldfang: once you've run it for " .. OWN_MINS .. " minutes, your own rate shows here.",
		tipTitle = "Pickpocketing in " .. BRD.name,
		pill = p.left <= 0 and "full" or nil, pillStyle = "warn" }
	local e = entrance()
	for i, s in ipairs(STEPS) do
		local it = { title = string.format("%d. %s", i, s[1]), sub = s[2] }
		if i == 1 and e then
			local zone = ns.ZoneName and ns.ZoneName(e.area)
			it.sub = string.format("%s%s, %.1f, %.1f", s[2]:match("^[^,]+"), zone and (" in " .. zone) or "", e.x, e.y)
			it.click = "Click: the arrow points there."
			it.onClick = function()
				if ns.ArrowOverride then ns.ArrowOverride(e, BRD.name .. " entrance", "the pickpocket lap", "arrive") end
			end
		end
		items[#items + 1] = it
	end
	for _, w in ipairs(WATCH) do items[#items + 1] = { title = w, dim = true } end
end

-- ---------------------------------------------------------------- while leveling: "Pick Pocket them first"
local SHOW_SECS = 90   -- a camp's row shows this long, once (or till you Pick Pocket)
local shown, done = {}, {}
local ppSet, ppFrom
local function pockets()
	local raw = ns.qdb and ns.qdb.pp
	if raw ~= ppFrom then
		ppFrom, ppSet = raw, nil
		if type(raw) == "string" and raw ~= "" then
			ppSet = {}
			for id in raw:gmatch("%d+") do ppSet[tonumber(id)] = true end
		end
	end
	return ppSet
end
ns.PickpocketSet = pockets   -- (tests)

-- the step's mobs with pockets: {[npc] = true}, a key for the camp, and their names
local function stepPockets(g, set)
	local q = g and g.st and g.st.k == "c" and g.st.q
	local Q = q and ns.Quest and ns.Quest(q)
	if not (Q and Q.obj) then return nil end
	local ids, list = {}, {}
	for id in pairs(ns.QuestMobSet(q)) do   -- (kept per quest: QuestDB.lua)
		if set[id] then ids[id] = true; list[#list + 1] = id end
	end
	if #list == 0 then return nil end
	table.sort(list)
	return ids, table.concat(list, ","), list
end

-- the guide box's row for the step g: { text, plain, tip, icon } or nil
function ns.PickpocketHere(g)
	if not ns.IsRogue() then return nil end
	local set = pockets()
	if not set or not ns.KnowsPickPocket() then return nil end
	if ns.InCombat() then return nil end   -- (2026-12-08: it tested the answer before asking whether it was secret)
	local ids, key, list = stepPockets(g, set)
	if not ids or done[key] then return nil end
	local at = GetTime and GetTime() or 0
	if shown[key] and at - shown[key] > SHOW_SECS then done[key] = true; return nil end
	if not (ns.WantedInView and ns.WantedInView(ids) > 0) then return nil end
	local n = ns.QNpc and ns.QNpc(list[1])
	local who = n and n.name and (n.name .. (#list > 1 and " and others" or "")) or "these mobs"
	local plain = "Pick Pocket first: " .. who
	return { camp = key, text = "|cffffd200Pick Pocket|r first: " .. who, plain = plain, icon = "Interface\\Icons\\INV_Misc_Bag_11",
		tip = { "Pick Pocket first", "These mobs carry coin and items: Pick Pocket them from stealth before the fight.",
			"Shown once per camp." } }
end

-- the guide box put the row on screen: its SHOW_SECS start then, not while it waited in the hover list (the review,
-- 2026-12-08: it ranks low, and was used up unseen)
function ns.PickpocketPlaced(camp)
	if camp then shown[camp] = shown[camp] or (GetTime and GetTime() or 0) end
end

-- Pick Pocket cast: the camps shown so far are done
local cast = CreateFrame("Frame")
pcall(cast.RegisterUnitEvent or cast.RegisterEvent, cast, "UNIT_SPELLCAST_SUCCEEDED", "player")
cast:SetScript("OnEvent", function(_, _, unit, _, spell)
	if unit ~= "player" or secret(spell) or spell ~= PICK_POCKET then return end
	for k in pairs(shown) do done[k] = true end
end)
