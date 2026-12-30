-- Goldfang Guide: training: what your class trainer has for you, read from the trainer's window and your spellbook,
-- and the train step. Split from Guide.lua 2026-12-05 (GuideRoute.lua says how).
local _, ns = ...
local GS = ns.GuideShared

-- training goes where the route passes your trainer, as a class quest does (2026-11-27 in game, the owner: a level 2
-- priest halfway through the Deathknell zombies was sent back to train, with the hand-in beside the trainer anyway; it
-- went first whenever the trainer was within 600 yards): first only when you're at the trainer (TRAIN_HERE)
local TRAIN_HERE, TRAIN_BEHIND = 40, 4
-- yards: a trainer this near goes ahead of a long trip out (a flight, a boat or zeppelin, your hearth): Guide.lua's
-- travel. 2026-12-12 in game, the owner at 28 in Orgrimmar, six spells due, the trainer ~600 yards off: "guide sent me to a
-- city but didn't say to train?", the zeppelin to Undercity first and the trainer the step after it
local TRAIN_LEAVE = 1000
-- a Skip is "not now", not "not till next level": back when you're this near your class trainer again, ahead of
-- leaving (2026-12-07 in game, the owner, skipped while questing, then beside the warrior trainers at Thunder Bluff's
-- flight master: "I feel like it should tell me while I'm here to train?")
local TRAIN_BACK = 200
local BACK_EVERY, backAsked = 3, nil   -- (seconds: how often a skipped step looks for your trainer)

-- (...or first before a long trip: GuideOrder.lua's TRAIN_TRIP)
-- ...else when the route takes you near a trainer, or, TRAIN_BEHIND levels behind, after the place you're at (2026-11-27,
-- the play-through with training in it: first when behind sent an Undead priest 3,000 yards from the Barrens to
-- Orgrimmar mid-zone, once 24,000 from Stranglethorn to the Undercity; 96-104 h to 60. Waiting for the route alone,
-- 87-89 h but up to 15 levels untrained; after the place you're at, 89-94 h and 6 levels at most)

-- training: the levels your class trainer has something new (Quests.lua ns.qdb.train), and the level you last visited
-- one at (a trainer's spell ids are its "teach" spells, so the game can't say which you know: the visit is the record)
local function trainedTable()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.trained = ns.db.trained or {}
	return ns.db.trained, me
end

function ns.TrainedNow()   -- /gf skip on the train step: not until a level with something new
	local t, me = trainedTable()
	t[me] = UnitLevel and UnitLevel("player") or 1
	ns.db.trainSkip = ns.db.trainSkip or {}
	ns.db.trainSkip[me] = t[me]
	ns.db.trainAway = ns.db.trainAway or {}
	ns.db.trainAway[me] = nil   -- (back near a trainer only once you've been away from one: TRAIN_BACK)
	if ns.db.trainNoBack then ns.db.trainNoBack[me] = nil end   -- (your Skip: it does come back)
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
end

-- the spells your class trainer teaches that you could learn now and don't know (2026-11-22 in game: a level 3 warlock
-- at Nartok wasn't told to train Immolate: level 1 spells were left out, and the step went by the level Goldfang first
-- saw you). From Quests.lua's trainSpells ("level:copper:spell[:races]"), checked against your spellbook; a spell the
-- trainer showed you don't need (Forever's list differs) is passed over (ns.TrainerSeen). { {id, level, cost}, ... }
local function knows(id)
	if IsPlayerSpell then return IsPlayerSpell(id) end
	return true
end
local function trainList()
	local file = UnitClass and select(2, UnitClass("player"))
	return file and ns.qdb and ns.qdb.trainSpells and ns.qdb.trainSpells[file]
end
-- ---- your class trainer's own list, recorded (2026-11-27, the owner: "build the trainer list recording"; other addons
-- know what's due without the window open, and the Classic spell list in Quests.lua isn't Forever's: Holy Strike, Seal of
-- Fury). The window lists your class's spells for every level, with the level each needs: kept per class and race
-- (GoldfangDB.trainerLists["PALADIN:Human"] = { at, s = { ["Name|Rank 2"] = "level:cost[:u][:req;req]" } }), merged on
-- every visit, and checked against your spellbook by name and rank
local function trainerKey()
	local file = UnitClass and select(2, UnitClass("player"))
	local race = UnitRace and select(2, UnitRace("player"))
	return file and (file .. ":" .. (race or "?")) or nil
end
local book   -- { [name] = highest rank known (0: no rank) }, from the spellbook; nil until read (SPELLS_CHANGED clears it)
local function rankOf(sub)
	return tonumber(type(sub) == "string" and sub:match("(%d+)") or "") or 0
end
-- (2026-12-13 in game, the owner's level 29 warrior: "/gf train" had every spell from 18 to 28 due, Execute and Revenge
-- among them, and "Learn new spells at your class trainer" at every trainer. Forever's client is today's game's: its
-- spellbook is read with C_SpellBook, and the Classic calls gave nothing, so nothing read as known. The newer calls
-- first, the Classic ones where those are missing; a spellbook read as empty is "can't tell" (ns.TrainBookRead), never
-- "you know nothing")
local function readBook()
	local SB = C_SpellBook
	if SB and SB.GetNumSpellBookSkillLines and SB.GetSpellBookSkillLineInfo and SB.GetSpellBookItemName then
		local bank = (Enum and Enum.SpellBookSpellBank and Enum.SpellBookSpellBank.Player) or 0
		for t = 1, SB.GetNumSpellBookSkillLines() or 0 do
			local info = SB.GetSpellBookSkillLineInfo(t)
			local offset, count = info and info.itemIndexOffset or 0, info and info.numSpellBookItems or 0
			for i = offset + 1, offset + count do
				local name, sub = SB.GetSpellBookItemName(i, bank)
				if type(name) == "string" then book[name] = math.max(book[name] or 0, rankOf(sub)) end
			end
		end
	end
end
local function spellbook()
	if book then return book end
	book = {}
	pcall(readBook)
	return book
end
-- whether the spellbook could be read at all (a character always has Attack and more)
function ns.TrainBookRead() return next(spellbook()) ~= nil end
-- known: that name at that rank or a higher one (the spellbook can hide lower ranks)
local function knowsNamed(name, sub)
	local r = spellbook()[name]
	return r ~= nil and r >= rankOf(sub)
end
-- an ability the trainer says a spell needs ("Seal of Righteousness (Rank 1)", a talent): known?
local function knowsReq(req)
	local name, rank = req:match("^(.-)%s*%((.-)%)$")
	if not name then name, rank = req, "" end
	return knowsNamed(name, rank)
end
function ns.TrainerList()
	local key = trainerKey()
	return key and ns.db and ns.db.trainerLists and ns.db.trainerLists[key] or nil
end
-- (2026-11-28, the owner: a list one character recorded helps every character of that class and race.) The saved list
-- is the account's: another character of your class and race may have read it, and its "known" marks are that
-- character's (rec.who; a list from before the mark: yours)
-- (a trainer line's kinds: serviceInfo, below; a recorded row with one where its rank goes was read the wrong way round)
local SERVICE_KINDS = { available = true, unavailable = true, used = true, header = true }
local function mineRec(rec)
	return rec ~= nil and (rec.who == nil or rec.who == (ns.PlayerName and ns.PlayerName() or "?"))
end
-- ...and the list your characters' games read, from the companion (Quests.lua trainerLists: no "known" marks). Your
-- class and race's first, then the rest of your class from any race's (2026-11-28, the owner: "should be the same across
-- races"): a class trainer teaches the same spells to every race but a few race-only ones, which the Classic list marks;
-- those of other races are left out (a race-only spell Forever added and the Classic list hasn't can't be told apart)
local shippedCache
local function shippedList()
	local key = trainerKey()
	-- (its names are the spell names an English client showed, checked against your spellbook by name: on a client in
	-- another language every spell would read as one to train. There, your own trainer's list and the spell ids only;
	-- 2026-11-30)
	local all = key and ns.EnglishClient() and ns.qdb and ns.qdb.trainerLists
	if not all then return nil end
	if shippedCache and shippedCache.key == key and shippedCache.all == all then return shippedCache.list end
	local other = {}   -- (names of the Classic list's race-only spells your race can't learn)
	for e in (trainList() or ""):gmatch("[^,]+") do
		local id, races = e:match("^%d+:%d+:(%d+):?(%d*)")
		if races and races ~= "" and not ns.RaceIn(tonumber(races)) then
			local n = ns.SpellName(id)
			if n then other[n] = true end
		end
	end
	local cls = key:match("^(.-):")
	local list
	for k, rows in pairs(all) do
		if k == key then
			list = list or {}
			for sk, v in pairs(rows) do list[sk] = v end
		end
	end
	for k, rows in pairs(all) do
		if k ~= key and k:match("^(.-):") == cls then
			for sk, v in pairs(rows) do
				local name = sk:match("^(.-)|")
				if name and not other[name] then
					list = list or {}
					if list[sk] == nil then list[sk] = v end
				end
			end
		end
	end
	shippedCache = { key = key, all = all, list = list }
	return list
end
ns.TrainBookReset = function() book = nil end   -- (tests; SPELLS_CHANGED)
-- what you could learn by level upTo from the recorded lists (the saved one's rows over the companion's): { {name,
-- level, cost}, ... }, and the highest level they cover
local function missingRecorded(own, shipped, upTo, ignore)
	local out, top = {}, 0
	local canTell = ns.TrainBookRead()   -- (no spellbook read: a recorded spell can't be told known, so none is due)
	local function row(k, v, marks)
		local name, sub = k:match("^(.-)|(.*)$")
		local lv, c, rest = v:match("^(%d+):(%d+):?(.*)$")
		lv = tonumber(lv)
		if not (name and lv) or SERVICE_KINDS[sub] then return end   -- (a row read the wrong way round: serviceInfo)
		top = math.max(top, lv)
		-- ("u": the character who read it knew it; what it needs first follows, "u:a;b")
		local used = rest == "u" or rest:sub(1, 2) == "u:"
		local reqs = used and rest:sub(3) or rest
		local ok = canTell and lv <= upTo and not (used and marks) and not (ignore and ignore[k]) and not knowsNamed(name, sub)
		if ok then
			for r in reqs:gmatch("[^;]+") do
				-- (a lower rank of the same spell on the list comes with it: due too, or known)
				local rn = r:match("^(.-)%s*%(") or r
				if rn ~= name and not knowsReq(r) then ok = false; break end
			end
		end
		if ok then out[#out + 1] = { name = name, sub = sub, level = lv, cost = tonumber(c) } end
	end
	local mine = mineRec(own)
	local s = own and own.s or {}
	for k, v in pairs(s) do row(k, v, mine) end
	for k, v in pairs(shipped or {}) do
		if s[k] == nil then row(k, v, false) end
	end
	return out, top
end
function ns.TrainMissing(upTo)
	local raw = trainList()
	local rec, shipped = ns.TrainerList(), shippedList()
	if not raw and not rec and not shipped then return nil end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local ignore = ns.db and ns.db.trainIgnore and ns.db.trainIgnore[me] or {}
	local out, top = {}, -1
	-- your trainer's own list where it reaches; the Classic list only for levels past what it showed
	if rec or shipped then out, top = missingRecorded(rec, shipped, upTo, ignore) end
	for e in (raw or ""):gmatch("[^,]+") do
		-- (need: its first rank when the trainer doesn't teach that one, a talent's or a quest's: only if you have it)
		local lv, c, id, races, need = e:match("^(%d+):(%d+):(%d+):?(%d*):?(%d*)$")
		lv, id = tonumber(lv), tonumber(id)
		if lv and lv > top and lv <= upTo and (races == "" or ns.RaceIn(tonumber(races))) and (need == "" or knows(tonumber(need)))
			and not ignore[id] and not knows(id) then
			out[#out + 1] = { id = id, level = lv, cost = tonumber(c) }
		end
	end
	return out
end

-- a trainer window's line: its name, rank ("Rank 2", or "" when the game doesn't say) and kind ("available", "unavailable",
-- "used", "header"). Classic's client gives name, rank, kind; Forever's gives name, kind, icon, level as today's game does
-- (2026-12-05: every list recorded on Forever was keyed "Battle Shout|available", one row per spell and kind, its ranks
-- lost, and "nothing to learn here" never seen). There the rank is the one after the same spell's it needs first
local function serviceInfo(i)
	local name, a, b = GetTrainerServiceInfo(i)
	if not (type(a) == "string" and SERVICE_KINDS[a] and not SERVICE_KINDS[b]) then return name, a, b end
	if type(name) ~= "string" then return name, nil, a end
	local rank = 0
	for j = 1, (GetTrainerServiceNumAbilityReq and GetTrainerServiceNumAbilityReq(i)) or 0 do
		local r = GetTrainerServiceAbilityReq(i, j)
		local n, rk
		if type(r) == "string" then n, rk = r:match("^(.-)%s*%(%a+ (%d+)%)$") end
		if n == name and rk then rank = math.max(rank, tonumber(rk) + 1) end
	end
	return name, rank > 0 and ("Rank " .. rank) or "", a
end

-- your class trainer's window: what it lists as known ("used"), or doesn't list, is passed over from now on (Forever's
-- spells and ids may differ from Classic's); only the spells you could learn by now, and only when its list shows
-- what's available (the trainer window's filters)
function ns.TrainerSeen()
	if not (ns.db and GetNumTrainerServices and GetTrainerServiceInfo) then return end
	-- (whether its list shows what you can learn now: the window's filter. Not a reason to stop reading it: 2026-11-27
	-- in game, Forever's trainer window, the step stayed. What it says is recorded either way; only "nothing to learn"
	-- and passing over spells it doesn't list need the available ones shown)
	local showsAvailable = true
	if GetTrainerServiceTypeFilter then showsAvailable = GetTrainerServiceTypeFilter("available") and true or false end
	-- by name and rank, and by name alone (a rank the trainer labels differently, "Passive" or "Racial"): there, a
	-- rank still to learn counts over one you know (2026-11-23 review)
	local listed, rows = {}, {}
	for i = 1, GetNumTrainerServices() or 0 do
		local name, sub, kind = serviceInfo(i)
		if name and kind ~= "header" then
			listed[name .. "|" .. (sub or "")] = kind
			if listed[name] == nil or listed[name] == "used" then listed[name] = kind end
			local lv = GetTrainerServiceLevelReq and GetTrainerServiceLevelReq(i)
			if type(lv) == "number" then
				local reqs = {}
				for j = 1, (GetTrainerServiceNumAbilityReq and GetTrainerServiceNumAbilityReq(i)) or 0 do
					local r = GetTrainerServiceAbilityReq(i, j)
					if type(r) == "string" and r ~= "" then reqs[#reqs + 1] = r end
				end
				local c = GetTrainerServiceCost and GetTrainerServiceCost(i)
				-- (what it needs first even when you know it: the list helps your other characters too, 2026-11-28)
				rows[name .. "|" .. (sub or "")] = string.format("%d:%d%s%s", lv, type(c) == "number" and c or 0,
					kind == "used" and ":u" or "", #reqs > 0 and (":" .. table.concat(reqs, ";")) or "")
			end
		end
	end
	for k, v in pairs(rows) do
		local name, sub = k:match("^(.-)|(.*)$")
		if sub == "" and rows[name .. "|Rank 2"] then rows[name .. "|Rank 1"], rows[k] = v, nil end
	end
	-- a weapon master, pet or riding trainer opens the same window: unless it lists some of your class's spells,
	-- it says nothing about them (2026-11-23 review: every spell due was passed over for good)
	local raw, ours = trainList(), false
	for id in (raw or ""):gmatch("%d+:%d+:(%d+)") do
		local name = ns.SpellName(id)
		if name and listed[name] ~= nil then ours = true; break end
	end
	local nRows = 0
	for _ in pairs(rows) do nRows = nRows + 1 end
	ns.db.trainerRead = { at = time and time() or 0, n = GetNumTrainerServices() or 0, rows = nRows, ours = ours,
		here = ns.ClassTrainerHere and ns.ClassTrainerHere() or false, available = showsAvailable }   -- (/gf train)
	-- (or by who it is: one of your class's trainers by NPC id. 2026-12-01 in game: with no spell names from the game, no
	-- class trainer was ever "ours", and nothing it showed was kept)
	if not ours and ns.ClassTrainerNpc and ns.ClassTrainerNpc() then ours = true; ns.db.trainerRead.ours = true end
	if not ours then return end   -- (a weapon master beside your class trainer isn't it: its list is the test)
	-- kept: this visit's rows over the last ones (a filter can hide some: the rest stay as they were)
	local key = trainerKey()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	if key and next(rows) then
		ns.db.trainerLists = ns.db.trainerLists or {}
		local rec = ns.db.trainerLists[key] or { s = {} }
		for k in pairs(rec.s) do if SERVICE_KINDS[k:match("|(.*)$") or ""] then rec.s[k] = nil end end
		if not mineRec(rec) then   -- (another character's reading: the rows this visit doesn't give lose its "known" marks)
			for k, v in pairs(rec.s) do rec.s[k] = (v:gsub("^(%d+:%d+):u:?", "%1:"):gsub(":$", "")) end
		end
		for k, v in pairs(rows) do rec.s[k] = v end
		rec.at = time and time() or 0
		rec.who = me
		ns.db.trainerLists[key] = rec
		book = nil
	end
	-- nothing on its list you can learn now: nothing to train here until a level with something new, whatever the data
	-- says (2026-11-27 in game, the owner: a level 8 paladin at Hilda the Breaker, every spell listed needing level 10+,
	-- "nothing to train"; the step stayed)
	if not showsAvailable then return end
	-- what Goldfang has as due that the trainer doesn't offer you is passed over from now on, the Classic list's by id and
	-- the recorded list's by name and rank; back if the trainer offers it again. (2026-12-12 in game, the owner at 28 in
	-- Brill, the trainer with nothing till 30, told "Learn new spells at your class trainer": a spell of the recorded list
	-- read as unknown from the spellbook, a passive it doesn't list by that name. The trainer's window is the word on it)
	ns.db.trainIgnore = ns.db.trainIgnore or {}
	ns.db.trainIgnore[me] = ns.db.trainIgnore[me] or {}
	local ignore = ns.db.trainIgnore[me]
	for k, kind in pairs(listed) do
		if kind == "available" and k:find("|", 1, true) then ignore[k] = nil end
	end
	for _, m in ipairs(ns.TrainMissing(UnitLevel and UnitLevel("player") or 1) or {}) do
		if m.name then
			local key = m.name .. "|" .. (m.sub or "")
			local kind = listed[key]
			if kind == nil then kind = listed[m.name] end
			if kind ~= "available" then ignore[key] = true end
		else
			local name = m.id and ns.SpellName(m.id)   -- (the Classic list's: a recorded one is the trainer's own)
			local sub = C_Spell and C_Spell.GetSpellSubtext and C_Spell.GetSpellSubtext(m.id) or ""
			local kind = name and listed[name .. "|" .. sub]
			if name and kind == nil then kind = listed[name] end
			if name and (kind == nil or kind == "used") then ignore[m.id] = true end
		end
	end
	local any = false
	for k, kind in pairs(listed) do if kind == "available" and k:find("|", 1, true) then any = true; break end end
	if not any and next(listed) then
		ns.db.trainSkip = ns.db.trainSkip or {}
		ns.db.trainSkip[me] = UnitLevel and UnitLevel("player") or 1
		if ns.db.trainAway then ns.db.trainAway[me] = nil end
		-- (the trainer said nothing, not you: not back when you're near a trainer again, only at a level with something
		-- new; TRAIN_BACK is for your own Skip)
		ns.db.trainNoBack = ns.db.trainNoBack or {}
		ns.db.trainNoBack[me] = true
		return
	end
	if ns.db.trainNoBack then ns.db.trainNoBack[me] = nil end
end

-- /gf train: what's due by your level and where that comes from (your trainer's list, or the Classic one), and what
-- Goldfang read from your class trainer's window last time
function ns.TrainReport()
	if not (ns.db and ns.Print) then return end
	local level = UnitLevel and UnitLevel("player") or 1
	local rec, shipped = ns.TrainerList(), shippedList()
	-- (where the list came from: your own reading, another character's of your class and race on this account, or
	-- the companion's from your characters' games; past the levels it covers, the Classic list)
	local n, more, top = 0, 0, 0
	for _, v in pairs(rec and rec.s or {}) do n = n + 1; top = math.max(top, tonumber(v:match("^(%d+)")) or 0) end
	for k, v in pairs(shipped or {}) do
		if not (rec and rec.s and rec.s[k]) then more = more + 1; top = math.max(top, tonumber(v:match("^(%d+)")) or 0) end
	end
	local others = string.format("your other characters' trainer list (%s, %s)", UnitClass and UnitClass("player") or "?",
		UnitRace and UnitRace("player") or "?")
	local ago = rec and ns.Ago(rec.at)
	if rec and mineRec(rec) then
		ns.Print(string.format("Training: your trainer's list, %d spells, recorded %s%s.", n, ago,
			more > 0 and string.format("; %d more from %s", more, others) or ""))
	elseif rec then
		ns.Print(string.format("Training: %s, %d spells, recorded %s.", others, n + more, ago))
	elseif shipped then
		ns.Print(string.format("Training: %s, %d spells (open your class trainer once for your own).", others, more))
	else
		ns.Print("Training: no list from your trainer yet (open your class trainer once); going by the Classic list.")
	end
	if (rec or shipped) and top < 60 and trainList() then
		ns.Print(string.format("Past level %d: the Classic list.", top))
	end
	if (rec or shipped) and not ns.TrainBookRead() then
		ns.Print("Your spellbook couldn't be read, so no spell on the trainer's list is counted as due.")
	end
	local missing = ns.TrainMissing(level) or {}
	local names = {}
	for _, m in ipairs(missing) do
		names[#names + 1] = string.format("%s%s (%d)", m.name or (m.id and ns.SpellName(m.id)) or ("spell " .. tostring(m.id)),
			(m.sub and m.sub ~= "") and (" " .. m.sub) or "", m.level)
	end
	ns.Print(#names > 0 and ("Due by level " .. level .. ": " .. table.concat(names, ", ")) or ("Nothing due by level " .. level .. "."))
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local skip = ns.db.trainSkip and ns.db.trainSkip[me]
	if skip then ns.Print(string.format("Put off until a level past %d (Skip, or the trainer had nothing).", skip)) end
	local r = ns.db.trainerRead
	if r then
		ns.Print(string.format("Last trainer window: %s, %d lines, %d spells read, %s, available ones %s.",
			ns.Ago(r.at), r.n or 0, r.rows or 0, (r.ours or r.here) and "your class trainer" or "not taken for your class trainer",
			r.available and "shown" or "hidden by its filter"))
	else
		ns.Print("No trainer window read yet.")
	end
end

-- the train step when it's due: { title, sub, where, why, urgent } or nil. /gf skip puts it off until a level with
-- something new
local trainShort   -- copper: the cheapest spell due when you couldn't pay for any (PLAYER_MONEY looks again)
function ns.TrainDue()
	if not ns.db or ns.db.settings.guideTraining == false then return nil end
	local t, me = trainedTable()
	local level = UnitLevel and UnitLevel("player") or 1
	local file = UnitClass and select(2, UnitClass("player"))
	local missing = ns.TrainMissing(level)
	local cost, n, names, oldest = 0, 0, {}, level
	local skippedOnly = false
	local later, laterCost = 0, 0
	if missing then
		local skipped = ns.db.trainSkip and ns.db.trainSkip[me]
		local newer = false
		-- only what you can pay for (2026-11-23, the owner: "the skill costs 1 silver, i have 6 copper ... I think this
		-- can be calculated"): the oldest spells first while the money lasts; the rest wait (trainShort: the step
		-- comes back when your money reaches the cheapest)
		table.sort(missing, function(a, b)
			if a.level ~= b.level then return a.level < b.level end
			return (a.cost or 0) < (b.cost or 0)
		end)
		local money = GetMoney and GetMoney() or math.huge
		local cheapest
		for _, m in ipairs(missing) do
			if cost + (m.cost or 0) <= money then
				cost, n = cost + (m.cost or 0), n + 1
				oldest = math.min(oldest, m.level)
				if not skipped or m.level > skipped then newer = true end
				local name = m.name or (m.id and ns.SpellName(m.id))
				if name and #names < 3 then names[#names + 1] = name end
			else
				later, laterCost = later + 1, laterCost + (m.cost or 0)
				cheapest = math.min(cheapest or math.huge, m.cost or 0)
			end
		end
		trainShort = (n == 0 and cheapest) or nil
		if n == 0 then return nil end
		skippedOnly = not newer
	else   -- (older quest data: the levels a trainer has something new, since the level last seen)
		if t[me] == nil then t[me] = level end
		local raw = file and ns.qdb and ns.qdb.train and ns.qdb.train[file]
		if not raw then return nil end
		for lv, c in raw:gmatch("(%d+):(%d+)") do
			lv = tonumber(lv)
			if lv > t[me] and lv <= level then cost, n = cost + tonumber(c), n + 1; oldest = math.min(oldest, lv) end
		end
		if n == 0 then return nil end
	end
	-- (put off by the trainer itself, nothing to learn there: only at a level with something new, not near one again)
	if skippedOnly and ns.db.trainNoBack and ns.db.trainNoBack[me] then return nil end
	local kind = "Class" .. file:sub(1, 1) .. file:sub(2):lower()
	local where, yards = nil, nil
	-- (a skipped step asks how far your trainer is every few seconds, not every guide pass: asked each pass while
	-- running around, the speed check's work doubled; 2026-12-07, 0.29.45's build)
	local now = GetTime and GetTime() or 0
	if skippedOnly and backAsked and now - backAsked.at < BACK_EVERY and backAsked.kind == kind then
		where, yards = backAsked.where, backAsked.yards
	elseif ns.NearestService then
		where, yards = ns.NearestService(kind, skippedOnly)   -- (skipped: the straight line will do for "near")
		if skippedOnly then backAsked = { at = now, kind = kind, where = where, yards = yards } end
	end
	-- (skipped beside the trainer: not straight back; once you've been away and come near one again)
	local back = false
	if skippedOnly then
		ns.db.trainAway = ns.db.trainAway or {}
		if yards == nil or yards > TRAIN_BACK then ns.db.trainAway[me] = true end
		back = ns.db.trainAway[me] == true and yards ~= nil and yards <= TRAIN_BACK
		if not back then return nil end
	end
	local money = ns.UI and ns.UI.PlainShort(cost) or tostring(cost)
	local what = #names > 0 and (table.concat(names, ", ") .. (n > #names and string.format(" and %d more", n - #names) or ""))
		or (missing and string.format("%d new spell%s", n, n == 1 and "" or "s")) or string.format("new spells since level %d", t[me])
	local rest = later > 0 and string.format("; %d more for %s once you have it", later,
		ns.UI and ns.UI.PlainShort(laterCost) or tostring(laterCost)) or ""
	-- (none near: which one, over the sea. "your capital" alone didn't say who or where; 2026-12-23, the advice review)
	local far, sea
	if not where and ns.FarService then far, sea = ns.FarService(kind) end
	-- ("Learn", not "Train": "train" reads as grinding; 2026-12-07, the text audit)
	return { title = "Learn new spells at your class trainer", where = where,
		sub = where and string.format("%s · %s %.1f, %.1f", where.who or "", ns.ZoneName(where.area) or "", where.x, where.y)
			or far and string.format("%s · %s %.1f, %.1f%s", far.who or "", ns.ZoneName(far.area) or "", far.x, far.y, sea and ", across the sea" or "")
			or "your capital",
		why = string.format("%s, about %s%s (Skip: not now)", what, money, rest),
		here = yards ~= nil and (yards <= TRAIN_HERE or back), yards = yards,
		-- (worth a trip of its own: not while most of what's due waits for money, it's then the same way again for the
		-- next spell, and the next. 2026-12-29, the route review: four trips out of Dustwallow in two hours, two for one spell)
		behind = level - oldest >= TRAIN_BEHIND and n >= later,
		near = yards ~= nil and yards <= TRAIN_LEAVE }
end

-- is the trainer you're talking to one of your class's? (older quest data, with no spell list to tell by: a weapon
-- master's or riding trainer's window counted as training, 2026-11-23 review.) By its NPC id among your class's
-- trainers; when the data has none, or the game gives no id, yes
function ns.ClassTrainerHere()
	local file = UnitClass and select(2, UnitClass("player"))
	local list = file and ns.ServiceList and ns.ServiceList("Class" .. file:sub(1, 1) .. file:sub(2):lower()) or {}
	local npc = ns.UnitNpcID("npc")
	if #list == 0 or not npc then return true end
	for _, t in ipairs(list) do if t.id == npc then return true end end
	return false
end

-- ...strictly: the NPC you're talking to is on your class's trainer list (nil when there's no list or no id to go by)
function ns.ClassTrainerNpc()
	local file = UnitClass and select(2, UnitClass("player"))
	local list = file and ns.ServiceList and ns.ServiceList("Class" .. file:sub(1, 1) .. file:sub(2):lower()) or {}
	local npc = ns.UnitNpcID("npc")
	if #list == 0 or not npc then return nil end
	for _, t in ipairs(list) do if t.id == npc then return true end end
	return false
end

local trainWatch = CreateFrame("Frame")
pcall(trainWatch.RegisterEvent, trainWatch, "TRAINER_SHOW")
-- (and as its list fills in: the window can open before the trainer's spells arrive, and an empty list says nothing)
pcall(trainWatch.RegisterEvent, trainWatch, "TRAINER_UPDATE")
-- (a trainer's window opening, however the client says it: a frame from the interaction manager)
pcall(trainWatch.RegisterEvent, trainWatch, "PLAYER_INTERACTION_MANAGER_FRAME_SHOW")
pcall(trainWatch.RegisterEvent, trainWatch, "PLAYER_MONEY")
pcall(trainWatch.RegisterEvent, trainWatch, "SPELLS_CHANGED")   -- (your spellbook: read again when next needed)
pcall(trainWatch.RegisterEvent, trainWatch, "LEARNED_SPELL_IN_TAB")
trainWatch:SetScript("OnEvent", function(_, event, a1)   -- your class trainer's window (not a profession's)
	if event == "SPELLS_CHANGED" or event == "LEARNED_SPELL_IN_TAB" then book = nil; return end
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" then
		local kind = a1
		local trainer = Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType.Trainer or 7
		if kind ~= trainer then return end
	end
	if event == "PLAYER_MONEY" then   -- enough now for a spell you couldn't pay for: the step comes back
		if trainShort and GetMoney and GetMoney() >= trainShort then
			trainShort = nil
			-- (a whole pass, a frame at a time, the steps on show meanwhile: 2026-12-05, the speed check, a new character's
			-- first spell paid for at once was the whole route in one frame, 18 ms)
			GS.memo, GS.heldStep = nil, nil
			ns.GuideRefreshLater()
		end
		return
	end
	if not ns.db or (IsTradeskillTrainer and IsTradeskillTrainer()) then return end
	if trainList() then
		ns.TrainerSeen()
		ns.GuideRedo()   -- (a frame at a time, the steps on show meanwhile: Guide.lua)
	elseif ns.ClassTrainerHere() then
		ns.TrainedNow()   -- (older quest data: you've trained)
	end
end)
