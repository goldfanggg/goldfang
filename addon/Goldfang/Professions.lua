-- Professions (release plan 8c, 2026-11-17, the owner: "expand the profession piece as needed"): each profession you
-- have, its rank and when the next can be trained, and how to level it: the node that still gives you skill and the
-- zones with most of it (mining, herbalism), the mobs you can skin, and for crafting the companion's climb at your prices
-- (Details > Crafting). Details > Professions; a Next box line when a rank is due. Read-only: it reads your skills.
local _, ns = ...

local GREY = "|cff8d8b85"
-- the trainer ranks: at the cap of one you train the next (from the level it needs); skill: the rank you can train it
-- from (2026-12-07, the skill-up coach: Journeyman from 50, Expert from 125, Artisan from 200, as the trainers' data has)
local RANKS = { { cap = 75, name = "Journeyman", level = 10, skill = 50 }, { cap = 150, name = "Expert", level = 20, skill = 125 },
	{ cap = 225, name = "Artisan", level = 35, skill = 200 } }
-- Cooking's, First Aid's and Fishing's Expert is a book from a vendor, their Artisan a quest (the recipe data's
-- RankBooks, RankQuests): the trainer only teaches Journeyman
-- (gathering asks for less: 10 for Expert, 25 for Artisan, on Forever as in Classic; Skinning's Artisan 35 in the
-- trainers' data. 2026-12-22, the product review: a miner of 25 at 225 was told to wait for 35, and gathered on
-- without skill-ups)
-- (its Journeyman at any level: 2026-12-23, the advice review: "Train Herbalism" on the Gold page of a level 8, "Journeyman
-- at level 10" on this one)
local ANY = { level = 0 }
local GATHERING = { [75] = ANY, [150] = { level = 10 }, [225] = { level = 25 } }
local OTHER_RANKS = {
	Mining = GATHERING, Herbalism = GATHERING, Skinning = { [75] = ANY, [150] = { level = 10 } },
	Cooking = { [150] = { how = "book", item = 16072, book = "Expert Cookbook", level = 0 },
		[225] = { how = "quest", quest = { A = 6610, H = 6610 }, level = 35, skill = 225 } },
	["First Aid"] = { [75] = { how = "trainer", level = 0 }, [150] = { how = "book", item = 16084, book = "Expert First Aid - Under Wraps", level = 0 },
		[225] = { how = "quest", quest = { A = 6624, H = 6622 }, level = 35, skill = 225 } },
	Fishing = { [75] = { how = "trainer", level = 0 }, [150] = { how = "book", item = 16083, book = "Expert Fishing - The Bass and You", level = 20 },
		[225] = { how = "quest", quest = { A = 6607, H = 6607 }, level = 35, skill = 225 } },
}
-- where to fish: each zone's fishing level (Classic's, the cmangos world database's skill_fishing_base_level). You catch
-- a fish on (your skill - the zone's + 5)% of casts once you're at the zone's level, every cast from 95 over it.
-- side: the starting zones of one side
local FISH = {
	{ base = -70, zones = { { 14, "Durotar", "H" }, { 215, "Mulgore", "H" }, { 85, "Tirisfal Glades", "H" }, { 12, "Elwynn Forest", "A" },
		{ 1, "Dun Morogh", "A" }, { 141, "Teldrassil", "A" } } },
	{ base = -20, zones = { { 17, "The Barrens", "H" }, { 130, "Silverpine Forest", "H" }, { 40, "Westfall", "A" }, { 38, "Loch Modan", "A" },
		{ 148, "Darkshore", "A" } } },
	{ base = 55, zones = { { 406, "Stonetalon Mountains" }, { 331, "Ashenvale" }, { 267, "Hillsbrad Foothills" }, { 11, "Wetlands", "A" },
		{ 44, "Redridge Mountains", "A" }, { 10, "Duskwood", "A" } } },
	{ base = 130, zones = { { 400, "Thousand Needles" }, { 405, "Desolace" }, { 15, "Dustwallow Marsh" }, { 33, "Stranglethorn Vale" },
		{ 45, "Arathi Highlands" }, { 36, "Alterac Mountains" }, { 8, "Swamp of Sorrows" } } },
	{ base = 205, zones = { { 357, "Feralas" }, { 440, "Tanaris" }, { 490, "Un'Goro Crater" }, { 361, "Felwood" }, { 16, "Azshara" },
		{ 47, "The Hinterlands" }, { 28, "Western Plaguelands" } } },
	{ base = 330, zones = { { 618, "Winterspring" }, { 1377, "Silithus" }, { 139, "Eastern Plaguelands" }, { 46, "Burning Steppes" } } },
}
-- which zones have a fish (Classic's, the cmangos world database's fishing tables; Forever's own fishing can differ), for
-- the ones cooks buy: a capital's or a starting zone's side's only
local CITIES = { { 1638, "Thunder Bluff", "H" }, { 1637, "Orgrimmar", "H" }, { 1497, "Undercity", "H" }, { 1519, "Stormwind City", "A" },
	{ 1537, "Ironforge", "A" }, { 1657, "Darnassus", "A" } }
local LOW, MID = " 1638 1637 1497 1519 1537 1657 215 85 12 1 141 130 ", " 8 15 33 45 36 400 405 357 "
local CATCH = { [6289] = LOW .. "406 331 267 11 44 10 ", [6291] = " 1638 1637 1497 1519 1537 1657 215 12 1 141 40 ",
	[6308] = " 1638 1637 1497 1519 1537 1657 40 406 331 267 11 44 10" .. MID, [6303] = " 14 17 148 ", [6317] = " 38 ",
	[6361] = " 17 148 ", [6358] = " 17 148 16 28 47 361 490 ", [8365] = MID .. "16 28 47 361 490 ", [6359] = " 440 ", [6362] = " 440 ",
	[13754] = " 440 ", [13760] = " 16 28 47 361 490 139 618 46 1377 ", [13889] = " 139 618 46 1377 " }
local FISH_SAID = 3    -- zones named on the row, your continent's first; the rest on its hover
local FISH_GOOD = 75   -- a zone's worth fishing at when you land this % of casts
-- professions with nothing to craft (their page is this one): the rest open their own page on Details > Crafting
local GATHER_ONLY = { Herbalism = true, Mining = true, Skinning = true, Fishing = true }
ns.GATHER_ONLY = GATHER_ONLY
local KNOWN = { Alchemy = true, Blacksmithing = true, Enchanting = true, Engineering = true, Herbalism = true,
	Leatherworking = true, Mining = true, Skinning = true, Tailoring = true, Cooking = true, ["First Aid"] = true, Fishing = true }

-- your professions: { {name, rank, max}, ... } (the skills list)
-- (2026-11-23 in game: a warlock with Skinning and Mining was sent to Pa'zula for an enchanters' quest: Goldfang read no
-- professions and took that as "can't tell". The skills list first, else the newer professions call (GetProfessions,
-- GetProfessionInfo) where the client has it instead)
local readable = ns.Readable
-- a profession's English name, Goldfang's key for it everywhere (the companion's plans, Quests.lua's trainers, the
-- gathering and crafting pages): by its skill line, GetProfessionInfo's 7th value, on any client language; else the
-- game's name when it's the English one (2026-11-30: a German client's "Bergbau" and "Kürschnerei" were no profession
-- at all, so a German miner and skinner was told to learn a gathering profession and offered no profession quests)
function ns.ProfessionKey(name, skillLine)
	local by = readable(skillLine) and ns.SkillLineNames and ns.SkillLineNames[skillLine]
	if by then return by end
	if readable(name) and KNOWN[name] then return name end
	return nil
end
function ns.MyProfessions()
	local out, seen = {}, {}
	-- (the skills list gives names only: an English client's. Elsewhere it reads none, and the professions call below,
	-- which gives the skill line, does it)
	for i = 1, (GetNumSkillLines and GetNumSkillLines() or 0) do
		local name, header, _, rank, _, _, max = GetSkillLineInfo(i)
		if readable(name) and not header and KNOWN[name] and readable(rank) and rank and not seen[name] then
			seen[name] = true
			out[#out + 1] = { name = name, rank = rank, max = max or rank }
		end
	end
	if #out == 0 and GetProfessions and GetProfessionInfo then
		-- (every slot: a character without a first profession has nil there and its cooking further on, which ipairs
		-- never reached)
		local list = { GetProfessions() }
		for i = 1, select("#", GetProfessions()) do
			local idx = list[i]
			if idx then
				local gameName, _, rank, max, _, _, line = GetProfessionInfo(idx)
				local name = ns.ProfessionKey(gameName, line)
				if name and readable(rank) and rank and not seen[name] then
					seen[name] = true
					out[#out + 1] = { name = name, rank = rank, max = max or rank }
				end
			end
		end
	end
	return out
end

-- each character's professions and ranks, kept for the companion's plans (GoldfangDB.profs["Name - Realm"] = { t,
-- [English name] = { rank, max } }; 2026-12-22, the product review: they came only from another addon's saved data, so a
-- player without it got no crafting plans). As you come into the world and as you leave (when the game saves); nothing read
-- (not loaded yet) changes nothing, unless they were read this session and a skill change left none: all dropped
local read
function ns.NoteProfessions(changed)
	if not ns.db then return end
	local list = ns.MyProfessions()
	if #list == 0 and not (changed and read) then return end
	read = read or #list > 0
	local row = { t = time and time() or 0 }
	for _, p in ipairs(list) do row[p.name] = { p.rank, p.max } end
	ns.db.profs = ns.db.profs or {}
	ns.db.profs[ns.CharKey()] = row
end
do
	local f = CreateFrame("Frame")
	for _, e in ipairs({ "PLAYER_ENTERING_WORLD", "PLAYER_LOGOUT", "SKILL_LINES_CHANGED" }) do pcall(f.RegisterEvent, f, e) end
	f:SetScript("OnEvent", function(_, e) pcall(ns.NoteProfessions, e == "SKILL_LINES_CHANGED") end)
end

-- can Goldfang read your professions on this client at all? (else a quest's profession can't be checked: QuestDB.lua)
function ns.CanReadProfessions()
	return (GetNumSkillLines ~= nil and GetSkillLineInfo ~= nil) or (GetProfessions ~= nil and GetProfessionInfo ~= nil)
end

local function mySide() return ns.Side() or "H" end

-- the next rank of a profession {name, rank, max}: { name, cap (the new one), skill (trainable from), level, how
-- ("trainer", "book", "quest"), book, item, quest, due (your skill is there), ready (and your level) }, or nil at the top
function ns.ProfessionRankInfo(p)
	if not (p and p.max and p.rank) then return nil end
	for _, r in ipairs(RANKS) do
		if p.max == r.cap then
			local o = OTHER_RANKS[p.name] and OTHER_RANKS[p.name][r.cap]
			local level = (o and o.level) or r.level
			local skill = (o and o.skill) or r.skill
			local due = p.rank >= skill
			return { name = r.name, cap = r.cap + 75, skill = skill, level = level, how = o and o.how or "trainer",
				book = o and o.book, item = o and o.item, quest = o and o.quest and o.quest[mySide()],
				due = due, ready = due and (UnitLevel and UnitLevel("player") or 1) >= level }
		end
	end
end

-- the next rank to train: { name, level, ready, how, ... } when you're at your cap (nil otherwise)
function ns.ProfessionRankDue(p)
	if not (p and p.max and p.rank and p.rank >= p.max) then return nil end
	local info = ns.ProfessionRankInfo(p)
	if not info then return nil end
	info.ready = (UnitLevel and UnitLevel("player") or 1) >= info.level
	return info
end

-- who sells a rank's book, your side's (Quests.lua's svc "Book<item>", the Classic vendor table; 2026-12-08, the owner
-- sent to the fishing trainer for Expert Fishing, "he cant train it"; "what vendor?"): the nearest on your continent
-- (yards: the arrow can point there), else the first one there is. { who, area, x, y }, yards or nil
function ns.RankBookVendor(item)
	if not item then return nil end
	local t, yards = nil, nil
	if ns.NearestService then t, yards = ns.NearestService("Book" .. item, true) end
	if t then return t, yards end
	local v = ns.ServiceList and ns.ServiceList("Book" .. item)[1]
	for area, pts in pairs(v and v.spawns or {}) do
		return { who = v.name, area = area, x = pts[1], y = pts[2] }, nil
	end
	return nil
end

-- the service kind for a profession's trainers that teach a rank: "Blacksmithing Expert" (Quests.lua's, where not
-- all of its trainers teach it, your side's), else the profession's. 2026-12-14, the owner sent to Karn Stonehoof in
-- Thunder Bluff, the nearest blacksmith, for Expert Blacksmithing: "Karn doesn't teach expert"
function ns.RankTrainerKind(prof, rank)
	local kind = rank and (prof .. " " .. rank)
	if kind and ns.ServiceList and #ns.ServiceList(kind) > 0 then return kind end
	return prof
end
-- the rank you can train next, at a trainer, for a profession of yours (nil: none due, or a book's or a quest's)
function ns.RankDueAtTrainer(prof)
	for _, p in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do
		if p.name == prof then
			local d = ns.ProfessionRankInfo(p)   -- (due from its skill: Expert at 125, before the cap)
			return d and d.due and (d.how or "trainer") == "trainer" and d.name or nil
		end
	end
end

-- The coach's line for the next rank: "Expert at 125: Zamja, Orgrimmar", or "Train Expert now: ..." once you can;
-- a book's and a quest's say what to get. { text, tip, onClick, ready, due } or nil (at the top, or a cap the data
-- doesn't know). A click points the arrow at the nearest trainer, or opens the quest
-- what a trainer asks for a rank, from your plans (the climb's training, or the advice to train it); nil: not known
function ns.RankFee(prof, cap)
	local plan, me = ns.data and ns.data.plan, ns.PlayerName and ns.PlayerName() or "?"
	local pl = plan and plan.profPlans and plan.profPlans[me] and plan.profPlans[me][prof]
	for _, t in ipairs(type(pl) == "table" and pl.training or {}) do if t.cap == cap and not t.how and t.fee then return t.fee end end
	local a = plan and plan.advice and plan.advice[me]
	for _, o in ipairs(a and a.options or {}) do if o.key == "train:" .. me .. ":" .. prof then return o.capital end end
end
function ns.ProfessionTrainerLine(p)
	local r = ns.ProfessionRankInfo(p)
	if not r then return nil end
	local head = r.ready and string.format("Train %s now", r.name) or string.format("%s at %d", r.name, r.skill)
	local lvl = (not r.ready and r.due and r.level > (UnitLevel and UnitLevel("player") or 1))
		and string.format(" (level %d)", r.level) or ""
	local prof = p.name
	if r.how == "book" then
		local v, yards = ns.RankBookVendor(r.item)
		local zone = v and ns.ZoneName and ns.ZoneName(v.area)
		local who = v and string.format("%s%s", v.who or "a vendor", zone and (", " .. zone) or "") or "a vendor"
		return { text = string.format("%s%s: the book%s, from %s", r.ready and string.format("Get %s now", r.name) or head, lvl,
				r.book and (' "' .. r.book .. '"') or "", who), ready = r.ready, due = r.due, item = r.item, yards = yards,
			tip = string.format("%s %s takes %s to %d: %s sells it (not the trainer). Read it to learn it.%s", r.name, prof,
				r.book or "a book", r.cap, v and string.format("%s%s", v.who or "a vendor", zone and (" in " .. zone) or "") or "a vendor",
				(v and yards) and "\nClick: the arrow to " .. (v.who or "the vendor") .. "." or (v and "\nIt's on another continent from here." or "")),
			onClick = (v and yards) and function()
				if ns.ArrowOverride then ns.ArrowOverride(v, v.who or "the vendor", "the " .. (r.book or "book"), "arrive") end
			end or nil }
	elseif r.how == "quest" then
		local q = r.quest
		-- (which quest, who gives it and what it asks for: "Artisan: a quest" left you to look it up. 2026-12-23)
		local Q = q and ns.Quest and ns.Quest(q)
		local from = Q and ns.GiverText and ns.GiverText(Q.start)
		from = from and ns.UI.Plain(from):gsub(" [%d%.]+, [%d%.]+", ""):gsub(" %((.-)%)$", ", %1")
		local items = {}
		for _, i in ipairs(Q and Q.obj and Q.obj[3] or {}) do
			local n = Q.counts and Q.counts[i]
			items[#items + 1] = (ns.QItem and ns.QItem(i) and ns.QItem(i).name or ns.ItemName(i)) .. ((n or 1) > 1 and (" x" .. n) or "")
		end
		items = #items > 0 and table.concat(items, ", ") or nil
		return { text = Q and Q.name and string.format("%s%s: the quest %s%s", r.ready and string.format("Get %s now", r.name) or head, lvl, Q.name,
				from and (", from " .. from) or "") or string.format("%s%s: a quest", head, lvl), ready = r.ready, due = r.due, needs = items,
			tip = string.format("%s %s (to %d) comes from a quest, from level %d.", r.name, prof, r.cap, r.level)
				.. (items and ("\nIt asks for: " .. items .. ".") or "") .. (q and "\nClick: the quest's details." or ""),
			onClick = q and function() ns.questPick = q; if ns.ShowDetails then ns.ShowDetails("quests") end end or nil }
	end
	-- ("Train Artisan now", 5g, to a 55 with 60s: 2026-12-23)
	local fee = r.ready and ns.RankFee(prof, r.cap) or 0
	local short = fee > (GetMoney and GetMoney() or 0)
	if short then head = string.format("%s once you have %s", r.name, ns.UI.PlainShort(fee)) end
	-- (2026-12-23, the advice review: "Train Artisan now: Mot Dawnstrider, Thunder Bluff", who teaches Journeyman)
	local inside = ns.InsideTrainer and ns.InsideTrainer(prof, r.name)
	if inside then return { text = head .. lvl .. ": " .. inside, ready = r.ready, due = r.due, short = short } end
	local kind = ns.RankTrainerKind(prof, r.name)
	local t, yards = nil, nil
	if ns.NearestService then t, yards = ns.NearestService(kind, true) end
	local at, sea = t, nil
	if not t and ns.FarService then at, sea = ns.FarService(kind) end
	local where = at and string.format("%s, %s%s", at.who or "a trainer", (ns.ZoneName and ns.ZoneName(at.area)) or "",
		sea and " (across the sea)" or "") or "a trainer"
	return { text = string.format("%s%s: %s", head, lvl, where), ready = r.ready, due = r.due, yards = yards, short = short,
		tip = string.format("%s %s takes it to %d (from skill %d, level %d).%s", r.name, prof, r.cap, r.skill, r.level,
			t and string.format("\nClick: the arrow to the nearest trainer who teaches %s.", r.name) or ""),
		onClick = t and function()
			if ns.ArrowOverride then ns.ArrowOverride(t, t.who or "the trainer", r.name .. " " .. prof, "arrive")
			elseif ns.Near then ns.Near(prof:lower()) end
		end or nil }
end

-- where to catch a fish you'd otherwise buy, at your skill: "Thunder Bluff, Mulgore" (the zone you're in first, then the
-- easiest), or nil. 2026-12-22, the owner: "it was telling me to buy 10 longjaw mudsnappers which takes about 5 mins of
-- fishing in the pond next to where I'm standing in Thunderbluff"
function ns.FishFor(item, rank)
	local where = CATCH[item]
	if not (where and rank) then return nil end
	local side, here = mySide(), ns.MyArea and ns.MyArea()
	local out = {}
	local function add(z, base)
		if not where:find(" " .. z[1] .. " ", 1, true) or z[3] and z[3] ~= side or rank - base + 5 < FISH_GOOD then return end
		table.insert(out, z[1] == here and 1 or #out + 1, (ns.ZoneName and ns.ZoneName(z[1])) or z[2])
	end
	for _, z in ipairs(CITIES) do add(z, -20) end
	for _, t in ipairs(FISH) do for _, z in ipairs(t.zones) do add(z, t.base) end end
	return out[1] and table.concat(out, ", ", 1, math.min(2, #out)) or nil
end

-- of the fish `items` (item ids, dearest first), the ones caught in the zone you're in; false where your skill lands under
-- half your casts there. (2026-12-23, the advice review: Deviate Fish, the Barrens' own, named to anyone who fishes, in
-- Desolace and Winterspring alike)
function ns.FishHere(rank, items)
	local here, out = ns.MyArea and ns.MyArea(), {}
	for _, t in ipairs(FISH) do
		for _, z in ipairs(t.zones) do if z[1] == here and (rank or 0) - t.base + 5 < 50 then return false end end
	end
	for _, i in ipairs(items) do
		if here and CATCH[i] and CATCH[i]:find(" " .. here .. " ", 1, true) then out[#out + 1] = i end
	end
	return out
end

-- the herbs ("H") or veins ("M") you can take that grow in the zone you're in, the ones worth most as you go first (their
-- price, `price(name)`, by how many are up at once): { name, ... }, and the next one here you need up to 15 points more
-- for ({ name, skill }); nil where nothing's known to grow (a capital). 2026-12-23, the advice review: "Mine every Tin
-- Vein and Silver Vein you pass" to a level 51 in the Searing Gorge, which has neither
function ns.GrowsHere(kind, rank, price)
	local here, any, out, soon = ns.MyArea and ns.MyArea(), false, {}, nil
	if not here then return nil end
	local pat, other = "%f[%d]" .. here .. ":(%d+):", "|.*|[%d,]*%f[%d]" .. here .. "%f[%D]"   -- (its best zones, the rest)
	for name in pairs(ns.qdb and ns.qdb.nodes or {}) do
		local row = ns.NodeRow(name)
		local n = row and (tonumber(row.raw:match("|(.*)$"):match(pat)) or row.raw:find(other) and 1)   -- (not row.zones: they'd all be kept)
		if n and n > 0 then
			any = true
			if row.kind == kind and row.need <= rank then out[#out + 1] = { name = name, v = n * (price(name) or 0), need = row.need }
			elseif row.kind == kind and row.need <= rank + 15 and (not soon or row.need < soon.skill) then soon = { name = name, skill = row.need } end
		end
	end
	if not any then return nil end
	table.sort(out, function(a, b)
		if a.v ~= b.v then return a.v > b.v elseif a.need ~= b.need then return a.need > b.need end
		return a.name < b.name
	end)
	for i, t in ipairs(out) do out[i] = t.name end
	return out, soon
end

-- Where to fish at your skill: { good = {base, zones}, next = {base, zones, at} } (zones: { {area, name}, ... }, your
-- side's starting zones only)
function ns.FishingSpots(rank)
	local side = mySide()
	local pc = ns.PlayerWorld and ns.PlayerWorld()
	local function zones(t)
		local out = {}
		for _, z in ipairs(t.zones) do
			if not z[3] or z[3] == side then
				local c = ns.WorldPos and ns.WorldPos({ area = z[1], x = 50, y = 50 })
				out[#out + 1] = { area = z[1], name = (ns.ZoneName and ns.ZoneName(z[1])) or z[2], n = #out + ((pc and c and c ~= pc) and 100 or 0) }
			end
		end
		table.sort(out, function(a, b) return a.n < b.n end)   -- (your continent's first)
		return out
	end
	local good, nxt
	for _, t in ipairs(FISH) do
		if (rank or 0) - t.base + 5 >= FISH_GOOD then good = t elseif not nxt then nxt = t end
	end
	good = good or FISH[1]
	return { good = { base = good.base, zones = zones(good) },
		next = nxt and { base = nxt.base, at = nxt.base + FISH_GOOD - 5, zones = zones(nxt) } or nil }
end

-- open one profession's page (Details > Crafting, that profession on top, the others folded below it)
function ns.ShowProfession(prof)
	ns.craftFocus = prof
	if ns.ShowDetails then ns.ShowDetails("crafting") end
	if ns.RefreshPlan then ns.RefreshPlan() end
end

-- the gathering node that still levels you (orange or yellow: under 50 points past what it needs), and its zones on
-- your continent: { name, skill, zones = {{area, count, x, y}} }
-- (2026-12-08: the one with most up at once in its best zone there, an orange one, under 25 points past it, counting
-- twice a yellow one; it was the highest that still levels you: Silver Vein at Mining 75-114, up at about 1 in 6 of its
-- spots. The counts are nodes up at once since 2026-12-08, wowgold.gamedata.gather_nodes)
-- (the zones only the other side levels in: no herbs or ore to go for there, its guards are. 2026-12-24, the play review: a
-- Tauren of 10 sent to Teldrassil for Mageroyal. As the companion's THEIR_LAND, wowgold/questdb.py)
local THEIRS = { H = " 1 12 38 40 141 148 ", A = " 14 85 130 215 " }
function ns.GatherNode(kind, rank)
	local best
	local theirs = THEIRS[mySide()] or ""
	local pc = ns.PlayerWorld and ns.PlayerWorld()
	-- (the zone you're in counts twice, one well over your level a fifth: 2026-12-23, the advice review: a dwarf of 10 in
	-- Dun Morogh sent to Westfall for copper first)
	local here, level, zl = ns.MyArea and ns.MyArea(), UnitLevel and UnitLevel("player") or 60, ns.qdb and ns.qdb.zoneLevel or {}
	local function worth(z) return z.count * (z.area == here and 2 or 1) * ((zl[z.area] or 0) > level + 5 and 0.2 or 1) end
	for name in pairs(ns.qdb and ns.qdb.nodes or {}) do
		local row = ns.NodeRow(name)   -- (QuestDB.lua)
		local skill = row.need
		-- (one that still gives a point now and then, where none does better: a miner of 227 had no word of where to go)
		if row.kind == kind and skill and skill <= rank and rank < skill + 100 then
			local t = { name = name, skill = skill, zones = {} }
			for _, z in ipairs(row.zones) do
				local c = { area = z.area, count = z.count, x = z.x, y = z.y }
				local w = ns.WorldPos and ns.WorldPos(c)
				if (not pc or not w or w == pc) and not theirs:find(" " .. z.area .. " ", 1, true) then t.zones[#t.zones + 1] = c end
			end
			table.sort(t.zones, function(a, b)
				local x, y = worth(a), worth(b)
				return x > y or (x == y and a.area < b.area)
			end)
			t.score = (t.zones[1] and worth(t.zones[1]) or 0) * ((rank < skill + 25) and 2 or rank < skill + 50 and 1 or 0.05)
			if not best or t.score > best.score or (t.score == best.score and skill > best.skill) then best = t end
		end
	end
	return best
end

-- the highest level a mob you can skin is (Classic: skill / 10 + 10 under 100, skill / 5 from there)
local function skinLevel(rank) return rank < 100 and math.floor(rank / 10) + 10 or math.floor(rank / 5) end

-- Details > Professions
function ns.ProfessionItems()
	local items = { { header = "Professions", note = "your ranks, when the next is due, and where to level them" } }
	local mine = ns.MyProfessions()
	if #mine == 0 then
		items[#items + 1] = { title = "No professions yet", sub = "Learn one from a profession trainer: every capital has them" }
		return items
	end
	for _, p in ipairs(mine) do
		local due = ns.ProfessionRankDue(p)
		local ready = due and due.ready
		local sub = due and (ready and string.format(due.how == "book" and "get %s now" or due.how == "quest" and "%s: a quest"
			or "train %s now", due.name) or string.format("%s at level %d", due.name, due.level)) or ""
		-- (a click: the arrow to the nearest trainer; 2026-12-03, the owner: the UI, not commands). A profession you craft
		-- with opens its own page (2026-12-07, the owner: "If I click 'your climb' it sends me to this page with every
		-- profession, it's not very user friendly at all")
		local pname = p.name
		local gather = GATHER_ONLY[pname]
		local row = { title = string.format("%s  %d/%d", p.name, p.rank, p.max), sub = sub,
			pill = ready and "train" or nil, pillStyle = "warn",
			click = ready and gather and ("Click: the arrow to the nearest " .. pname:lower() .. " trainer.") or nil,
			onClick = ready and gather and function() if ns.Near then ns.Near(pname:lower()) end end or nil }
		-- (a rank that's a book or a quest: its own click, never the trainer's; 2026-12-08, Fishing's Expert)
		if ready and gather and due.how ~= "trainer" then
			local tl = ns.ProfessionTrainerLine(p)
			row.click = tl and tl.onClick and (tl.tip and tl.tip:match("Click: [^\n]+$")) or nil
			row.onClick = tl and tl.onClick or nil
		end
		if not gather then
			row.click = "Click: its own page, the next steps, mats and trainer."
			row.onClick = function() ns.ShowProfession(pname) end
		end
		items[#items + 1] = row
		-- the next rank: who trains it and where (a click: the arrow), or the book or quest it comes from
		local tl = ns.ProfessionTrainerLine(p)
		if tl and (not gather or not ready) then
			items[#items + 1] = { title = GREY .. tl.text .. "|r", tip = tl.tip, onClick = tl.onClick,
				pill = tl.ready and "train" or nil, pillStyle = "warn",
				click = tl.onClick and (tl.tip and tl.tip:match("Click: [^\n]+$") or "Click: the arrow to it.") or nil }
		end
		local kind = p.name == "Mining" and "M" or p.name == "Herbalism" and "H" or nil
		if kind then
			local node = ns.GatherNode(kind, p.rank)
			if node then
				for i, z in ipairs(node.zones) do
					if i > 3 then break end
					items[#items + 1] = { title = string.format("%s%s: %s|r", GREY, node.name, ns.ZoneName(z.area) or "?"),
						-- (at the highest cap there is, no more skill to be had: "good for skill to 335" at 300. 2026-12-23)
						sub = p.rank >= 300 and string.format("~%d up at once", z.count) or string.format(p.rank < node.skill + 50 and "~%d up at once · good for skill to %d, then slower to %d" or
							"~%d up at once · slow for skill past %d, none from %d", z.count, node.skill + 50, node.skill + 100), click = "Click: the arrow to it.",
						onClick = function()
							if ns.ArrowOverride then ns.ArrowOverride({ area = z.area, x = z.x, y = z.y }, node.name .. ", " .. (ns.ZoneName(z.area) or ""),
								"where they're thickest", "arrive") end
						end }
				end
			end
		elseif p.name == "Skinning" then
			items[#items + 1] = { title = GREY .. "Skin what you kill|r", sub = string.format("beasts up to level %d", skinLevel(p.rank)) }
		elseif p.name == "Fishing" then
			-- where you land most casts, and the zones a few points on (2026-12-07, the skill-up coach)
			local f = ns.FishingSpots(p.rank)
			local function names(t)
				local n = {}
				for _, z in ipairs(t.zones) do n[#n + 1] = z.name end
				return table.concat(n, ", ", 1, math.min(#n, FISH_SAID)), #n > FISH_SAID and ("Also " .. table.concat(n, ", ", FISH_SAID + 1) .. ".") or nil
			end
			local where, also = names(f.good)
			items[#items + 1] = { title = GREY .. "Fish in: " .. where .. "|r", sub = "you land most casts there; every catch can give a point",
				tip = "Any water works. In these zones you land at least 3 casts in 4 at your skill: the more you land, the faster you climb."
					.. (also and (" " .. also) or "") }
			if f.next then
				where, also = names(f.next)
				items[#items + 1] = { title = GREY .. string.format("From %d: %s|r", f.next.at, where), sub = "better fish, worth more", tip = also }
			end
		else
			items[#items + 1] = { title = GREY .. "Your climb|r", sub = (ns.data and ns.data.plan)
				and "the next steps at your prices and what you have" or "the Goldfang companion plans the cheapest path at your prices",
				click = "Click: this profession's page.", onClick = function() ns.ShowProfession(pname) end }
			-- (and where to get it, by clicking: 2026-12-15, the addon-only review)
			if not (ns.data and ns.data.plan) and ns.CompanionRow and ns.CompanionPromptOn and ns.CompanionPromptOn() then
				items[#items + 1] = ns.CompanionRow()
			end
		end
	end
	return items
end

-- for the Next box: a profession rank you can train now (a book or a quest says so)
function ns.ProfessionLine()
	if ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName()) then return nil end
	for _, p in ipairs(ns.MyProfessions()) do
		local due = ns.ProfessionRankDue(p)
		if due and due.ready then
			if due.how == "book" then
				local v = ns.RankBookVendor(due.item)
				local zone = v and ns.ZoneName and ns.ZoneName(v.area)
				local book = '"' .. (due.book or due.name) .. '"'
				local line = v and ns.TF("Get the book {1} from {2}: {3} {4} ({5}/{6})", book, (v.who or ns.T("a vendor")) ..
					(zone and (", " .. zone) or ""), due.name, p.name, p.rank, p.max)
					or ns.TF("Get the book {1}: {2} {3} ({4}/{5})", book, due.name, p.name, p.rank, p.max)
				return GREY .. line .. " (Details > Professions)|r"
			elseif due.how == "quest" then
				return GREY .. ns.TF("{1} {2} ({3}/{4}) comes from a quest", due.name, p.name, p.rank, p.max) .. " (Details > Professions)|r"
			end
			return GREY .. ns.TF("Train {1} {2} ({3}/{4})", due.name, p.name, p.rank, p.max) .. " (Details > Professions)|r"
		end
	end
end

-- The guide box's "Cooking: train Journeyman here": a rank you can train now from a trainer of yours close by (the
-- straight line, PROF_HERE yards). { text, tip, onClick } or nil. Kept a few seconds: the box asks each redraw
-- (with none in reach, kept till you've walked as far as the nearest was past PROF_HERE, HERE_LONG at most: each look
-- searched every trainer of each profession with a rank due, ~17% of the box's redraw. 2026-12-09, the owner's saved
-- state, three professions due)
local PROF_HERE, HERE_FOR, HERE_LONG = 60, 2, 30
local hereKept, hereAt, hereFar = nil, nil, nil
function ns.ProfTrainHere()
	local now = GetTime and GetTime() or 0
	if hereAt and now - hereAt < HERE_FOR then return hereKept or nil end
	if hereFar and now - hereAt < HERE_LONG and ns.PlayerWorld then
		local c, n, w = ns.PlayerWorld()
		if c and c == hereFar.c and (n - hereFar.n) ^ 2 + (w - hereFar.w) ^ 2 < hereFar.yards ^ 2 then return nil end
	end
	hereAt, hereKept, hereFar = now, false, nil
	local nearest = math.huge
	if ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName()) then return nil end
	for _, p in ipairs(ns.MyProfessions()) do
		local r = ns.ProfessionRankInfo(p)
		if r and r.ready and r.how == "trainer" and ns.NearestService then
			local t, yards = ns.NearestService(ns.RankTrainerKind(p.name, r.name), true)
			if yards and yards < nearest then nearest = yards end
			if t and yards and yards <= PROF_HERE then
				local prof = p.name
				local text = ns.TF("{1}: train {2} here", prof, r.name)
				hereKept = { text = text, prof = prof,
					tip = { text, ns.TF("{1} {2}/{3}: {4} takes it to {5}.", prof, p.rank, p.max, t.who or ns.T("the trainer"), r.cap),
						ns.T("Click: the arrow to the trainer.") },
					onClick = function() if ns.Near then ns.Near(prof:lower()) end end }
				return hereKept
			end
		end
	end
	-- (none in reach: no look again till you could be, or HERE_LONG; a rank coming due waits that long at most)
	local c, n, w
	if ns.PlayerWorld then c, n, w = ns.PlayerWorld() end
	if c then hereFar = { c = c, n = n, w = w, yards = nearest - PROF_HERE } end
	return nil
end
