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
local OTHER_RANKS = {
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
	{ base = 55, zones = { { 406, "Stonetalon Mountains" }, { 331, "Ashenvale" }, { 267, "Hillsbrad Foothills" }, { 11, "Wetlands" },
		{ 44, "Redridge Mountains" }, { 10, "Duskwood" } } },
	{ base = 130, zones = { { 400, "Thousand Needles" }, { 405, "Desolace" }, { 15, "Dustwallow Marsh" }, { 33, "Stranglethorn Vale" },
		{ 45, "Arathi Highlands" }, { 36, "Alterac Mountains" }, { 8, "Swamp of Sorrows" } } },
	{ base = 205, zones = { { 357, "Feralas" }, { 440, "Tanaris" }, { 490, "Un'Goro Crater" }, { 361, "Felwood" }, { 16, "Azshara" },
		{ 47, "The Hinterlands" }, { 28, "Western Plaguelands" } } },
	{ base = 330, zones = { { 618, "Winterspring" }, { 1377, "Silithus" }, { 139, "Eastern Plaguelands" }, { 46, "Burning Steppes" } } },
}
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
		return { text = string.format("%s%s: the %s, from %s", r.ready and string.format("Get %s now", r.name) or head, lvl,
				r.book or "book", who), ready = r.ready, due = r.due, item = r.item, yards = yards,
			tip = string.format("%s %s takes %s to %d: %s sells it (not the trainer). Read it to learn it.%s", r.name, prof,
				r.book or "a book", r.cap, v and string.format("%s%s", v.who or "a vendor", zone and (" in " .. zone) or "") or "a vendor",
				(v and yards) and "\nClick: the arrow to " .. (v.who or "the vendor") .. "." or (v and "\nIt's on another continent from here." or "")),
			onClick = (v and yards) and function()
				if ns.ArrowOverride then ns.ArrowOverride(v, v.who or "the vendor", "the " .. (r.book or "book"), "arrive") end
			end or nil }
	elseif r.how == "quest" then
		local q = r.quest
		return { text = string.format("%s%s: a quest", head, lvl), ready = r.ready, due = r.due,
			tip = string.format("%s %s (to %d) comes from a quest, from level %d.", r.name, prof, r.cap, r.level)
				.. (q and "\nClick: the quest's details." or ""),
			onClick = q and function() ns.questPick = q; if ns.ShowDetails then ns.ShowDetails("quests") end end or nil }
	end
	local kind = ns.RankTrainerKind(prof, r.name)
	local t, yards = nil, nil
	if ns.NearestService then t, yards = ns.NearestService(kind, true) end
	local where = t and string.format("%s, %s", t.who or "a trainer", (ns.ZoneName and ns.ZoneName(t.area)) or "") or "a trainer"
	return { text = string.format("%s%s: %s", head, lvl, where), ready = r.ready, due = r.due, yards = yards,
		tip = string.format("%s %s takes it to %d (from skill %d, level %d).%s", r.name, prof, r.cap, r.skill, r.level,
			t and string.format("\nClick: the arrow to the nearest trainer who teaches %s.", r.name) or ""),
		onClick = t and function()
			if ns.ArrowOverride then ns.ArrowOverride(t, t.who or "the trainer", r.name .. " " .. prof, "arrive")
			elseif ns.Near then ns.Near(prof:lower()) end
		end or nil }
end

-- Where to fish at your skill: { good = {base, zones}, next = {base, zones, at} } (zones: { {area, name}, ... }, your
-- side's starting zones only)
function ns.FishingSpots(rank)
	local side = mySide()
	local function zones(t)
		local out = {}
		for _, z in ipairs(t.zones) do
			if not z[3] or z[3] == side then out[#out + 1] = { area = z[1], name = (ns.ZoneName and ns.ZoneName(z[1])) or z[2] } end
		end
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
function ns.GatherNode(kind, rank)
	local best
	local pc = ns.PlayerWorld and ns.PlayerWorld()
	for name in pairs(ns.qdb and ns.qdb.nodes or {}) do
		local row = ns.NodeRow(name)   -- (QuestDB.lua)
		local skill = row.need
		if row.kind == kind and skill and skill <= rank and rank < skill + 50 then
			local t = { name = name, skill = skill, zones = {} }
			for _, z in ipairs(row.zones) do
				local c = { area = z.area, count = z.count, x = z.x, y = z.y }
				local w = ns.WorldPos and ns.WorldPos(c)
				if not pc or not w or w == pc then t.zones[#t.zones + 1] = c end
			end
			table.sort(t.zones, function(a, b) return a.count > b.count end)
			t.score = (t.zones[1] and t.zones[1].count or 0) * ((rank < skill + 25) and 2 or 1)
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
						sub = string.format("~%d up at once · gives skill to %d", z.count, node.skill + 50), click = "Click: the arrow to it.",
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
				return table.concat(n, ", ")
			end
			items[#items + 1] = { title = GREY .. "Fish in: " .. names(f.good) .. "|r", sub = "you land most casts there; every catch can give a point",
				tip = "Any water works. In these zones you land at least 3 casts in 4 at your skill: the more you land, the faster you climb." }
			if f.next then
				items[#items + 1] = { title = GREY .. string.format("From %d: %s|r", f.next.at, names(f.next)), sub = "better fish, worth more" }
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
	for _, p in ipairs(ns.MyProfessions()) do
		local due = ns.ProfessionRankDue(p)
		if due and due.ready then
			if due.how == "book" then
				local v = ns.RankBookVendor(due.item)
				local zone = v and ns.ZoneName and ns.ZoneName(v.area)
				return string.format("%sGet the %s%s: %s %s (%d/%d) (Details > Professions)|r", GREY, due.book or "book",
					v and string.format(" from %s%s", v.who or "a vendor", zone and (", " .. zone) or "") or "", due.name, p.name, p.rank, p.max)
			elseif due.how == "quest" then
				return string.format("%s%s %s (%d/%d) comes from a quest (Details > Professions)|r", GREY, due.name, p.name, p.rank, p.max)
			end
			return string.format("%sTrain %s %s (%d/%d) (Details > Professions)|r", GREY, due.name, p.name, p.rank, p.max)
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
				hereKept = { text = string.format("%s: train %s here", prof, r.name), prof = prof,
					tip = { string.format("%s: train %s here", prof, r.name), string.format("%s %d/%d: %s takes it to %d.", prof, p.rank, p.max,
						t.who or "the trainer", r.cap), "Click: the arrow to the trainer." },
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
