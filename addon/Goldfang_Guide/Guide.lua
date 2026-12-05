-- Goldfang's levelling guide (release plan 8b, 2026-11-16: "it needs to function in the same way with an onscreen
-- pointer to the next step and guided questing"). The steps come with the quest database (Quests.lua: ns.qdb.steps,
-- built by wowgold.guide from Goldfang's own gold-ranked route): per faction, "a<quest>" accept, "c<quest>" do its
-- objectives, "t<quest>" hand it in. Where you are in it comes from your quest log, so it follows you however you play:
-- the current step is the first one that isn't done and is for you now (your class and race, prerequisites done, not
-- too low for your level). The arrow (Arrow.lua) points at it; the Next box shows it with the two after it.
local _, ns = ...
ns.HasGuide = true   -- (Common.lua: the gold side works without it)

-- a quest you haven't started is skipped once it's grey for you (ns.GreyLevel: the game's steps)
local function grey(lvl, level) return lvl <= ns.GreyLevel(level) end
-- levels over yours: a quest that far above isn't for you yet, whatever it lets you take it at (2026-11-17 with the real
-- data: world PvP and event quests at level 60 that you can take at 1 sent a level 13 to Silithus)
-- (2026-12-03, tools/route_explore.py: 5 played to 60 3.9 h quicker for the Human, 1.9 the Night Elf, 0.7 the Orc and
-- 0.6 the Scourge, solo 0.9 to 1.7 quicker but the Night Elf's 0.2 slower; 3 was 3.6 to 4.9 h slower, 6 and 7 slower
-- than 5. A quest taken early as you pass its giver; its objectives still wait for OWN_OVER)
local RED_GAP = 5   -- (red: 5 over)
-- a quest you could take now: the game would let you (ns.QuestEligible) and it's no more than RED_GAP over you. (On ns,
-- not a local: GuideSteps' pass is at Lua 5.1's 60 upvalues, 2026-12-03)
function ns.GuideCanTake(Q, level)
	if not (Q and ns.QuestEligible(Q, level)) then return false end
	local lvl = ns.QuestLevelOf(Q.id)
	return not (lvl and lvl > level + RED_GAP)
end
-- which zone to quest in (2026-11-16, the owner's choice: "value, with a travel margin"): stay where you are unless
-- another zone pays MARGIN more gold per level for what's left in it; a zone is only worth the trip with MIN_LEFT of a
-- level's XP left in it (never across the map for one quest)
local MARGIN, MIN_LEFT = 0.25, 0.3
-- the route is a journey (wowgold.journey, 2026-11-23): its own order of zones, not a choice between them as you go
-- (the "value, with a travel margin" choice above stays for older quest data, which is a set of zones to pick from)
local JOURNEY = true
local TRAVEL_MIN = 8   -- minutes: getting to another zone (the fast path's XP per minute)
-- a class quest is offered from this many levels under its own; under level CLASS_LOW_UNDER, CLASS_AHEAD_LOW (2026-11-22
-- in game: Vile Familiars is level 4 and you can take it at 1, and a level 1 warlock walked past Ruzan: the first camp's
-- mobs are easy and it's the Imp)
local CLASS_AHEAD, CLASS_AHEAD_LOW, CLASS_LOW_UNDER = 2, 3, 10
local NEAR_OBJ, NEAR_GIVER = 100, 60   -- yards: "while you're here"
local MATE_NEAR = 400   -- yards: a quest sharing an objectives step, taken this near you, is taken before it's done
local HUB_NEAR = 150    -- yards: a quest to take this near you comes before objectives right beside you
-- a camp's deepest target (GuideWhere): a quest's objective with this many spots or fewer (a named mob, a few objects)
-- within CAMP_PCT map percent of one with CAMP_SPREAD or more (mobs all over the camp) is gone for first
local CAMP_TARGET, CAMP_SPREAD, CAMP_PCT = 2, 6, 8
-- map %: a quest's other objectives this close to the step's spot are done here too, and the step lists them
-- (2026-11-25 in game, the owner: Disrupt the Attacks showed only its Water Seekers, the Thornweavers and Hunters in
-- the same camps; "if im going to an area with 5 quests in the same place it show me them so I can do them as I can")
local OBJ_HERE = 6
-- (2026-11-25 review, the play-through: 120 left Kharanos's Frostmane Hold and Bitter Rivals at 140-150 yd, and Elwynn's
-- A Bundle of Trouble at 127, for a step 560 yd off: a town is bigger than 120 yards. 150, not the review's 200: the
-- play-through to 12 at 200 was ~1 min slower for the Dwarf and 1.5 for the Night Elf than at 150, same for the rest)
local HANDIN_NEAR = 150   -- yards: a quest ready to hand in this close comes first (you're in town)...
local HANDIN_DETOUR = 0.3 -- ...or farther, when stopping there on the way to the next step adds this share of that walk
local TALK_NAMES = 3   -- quest names under a stop at one NPC, then "+N more" (GuideTalkText)
-- (TAKE_NEAR 150 -> 300, 2026-12-03: with RED_GAP 5, 0.1 to 0.4 h quicker to 60 for each of the four races; solo the same)
local TAKE_FAR, TAKE_NEAR, TAKE_SCAN = 600, 300, 40   -- yards, yards, steps: a quest to take this near first (GuideSteps)
-- ...and one right beside you before a shorter walk (2026-11-27, the play-through's "away and back": a giver within 40
-- yards while the guide sent you 200-300 off, and back for it after)
local TAKE_MID, TAKE_HERE = 150, 40
local OBJ_WIDE = 250   -- yards: objectives this near go first when the step is TAKE_FAR off (and 4 times as far)
-- your class quests (2026-11-25 review, the play-through: every class step on your map went first and every one elsewhere
-- next, so an Orc at Sen'jin was sent 2,300 yd to Skull Rock with the Sen'jin accepts 47 yd away, and a Human warrior
-- 1,738 yd to Goldshire with an accept 35 yd off): one within CLASS_HERE yards still comes first (2026-11-24, the owner:
-- the next warlock quest was right at the hand-in and the guide walked off), the rest go in just after the route's first
-- step within CLASS_PASS of them (else after the zone's steps): so never ahead of the step you're at
local CLASS_HERE, CLASS_PASS = 300, 300
local CLASS_SCAN = 40   -- route steps looked at for where it passes a class quest (each is a where worked out)
local CLASS_FAR_SCAN = 400   -- ...and for one in another zone, the route's steps until it gets there (2026-12-01)
-- training goes where the route passes your trainer, as a class quest does (2026-11-27 in game, the owner: a level 2
-- priest halfway through the Deathknell zombies was sent back to train, with the hand-in beside the trainer anyway; it
-- went first whenever the trainer was within 600 yards): first only when you're at the trainer (TRAIN_HERE)
local TRAIN_HERE, TRAIN_BEHIND = 40, 4
-- ...or first when the trainer's within TRAIN_TRIP yards and the route's next step is TRAIN_TRIP_X times as far or more (or
-- on another continent): a long trip's about to start, and the trainer's a small step aside from it (2026-12-02 in game,
-- the owner, a level 15 warrior in Orgrimmar with 8 spells due, the next step the zeppelin to the Undercity: "I've not
-- been to the trainer in a long time but im not far from a trainer, and it's not telling me to visit it". The route
-- passing the trainer was looked for from its first quest step on, in Tirisfal)
local TRAIN_TRIP, TRAIN_TRIP_X = 500, 3
-- ...else when the route takes you near a trainer, or, TRAIN_BEHIND levels behind, after the place you're at (2026-11-27,
-- the play-through with training in it: first when behind sent an Undead priest 3,000 yards from the Barrens to
-- Orgrimmar mid-zone, once 24,000 from Stranglethorn to the Undercity; 96-104 h to 60. Waiting for the route alone,
-- 87-89 h but up to 15 levels untrained; after the place you're at, 89-94 h and 6 levels at most)
local questStarters   -- (below: the items in your bags that start a quest)
local before = {}   -- quest -> the quests before it in its chain that the guide has (the data's "next in chain")
local inGuide = {}  -- quest -> true: the guide has a step for it
local inClass = {}  -- quest -> true: it has a step in a class leg (state(): a class quest is never "low", grey or not)
local partCache = {}   -- quest -> its part in a chain of quests of one name, or false (chainPart, below)
local steps, side, legArea, legRace, legClass   -- parsed once per faction: { n, kq = {id * 8192 + leg * 4 + kind},
-- grp = {}, alts = {} } (kind 0 a, 1 c, 2 t; arrays, not a table per step: 2026-11-17, 3,400 steps cost 1.5 MB as
-- tables; the kind and leg in one number since the 2026-11-21 memory pass, the quest too since 2026-12-03's: one
-- array of 4,096 numbers fewer, 64 KB. Legs under 2,048: the completionist's route has 613), leg -> its map,
-- leg -> the races it's for (a starting zone: "r<race bits>" after its "z<map>"), leg -> the class it's for (a class
-- quest chain: "k<class bits>", 2026-11-17). "c<q>+<q>" is objectives in one spot (2026-11-17, as a guide
-- merges them: "kill the scouts and collect their notes"): a step per quest, sharing a grp, that the list shows as one.
-- "a<q>|<q>" is the same quest from several givers (Call of Fire from four trainers): one step, alts, the nearest offered

-- the route you follow, per character (Settings > Route, /gf path): "levelling" (the quickest to 60: Quests.lua's
-- steps "H"/"A") or "all" (completionist: every quest, "H.all"). 2026-11-25, the owner: "collapse the paths as you
-- described": the four paths Fast · Balanced · Gold · Completionist were three built routes, and chosen from one set
-- of candidate routes Fast, Balanced and Gold all picked the same one (quest gold differed by a few gold: the quickest
-- route is within a few gold of the richest). So two routes, and the gold is a toggle on top of either: Mount money
-- (ns.MountMoney), the farm stops when you're behind for the 40 and 60 mounts and, after 60, the quests that pay well
-- enough ("H.money", after the levelling route)
local PATH_NAMES = { levelling = "Leveling", all = "Completionist" }
ns.GUIDE_PATHS = { "levelling", "all" }
-- the saved paths before 2026-11-25: Fast is Levelling with Mount money off; Gold and Balanced are Levelling with it on;
-- the completionist's stays, Mount money not answered yet (asked: ns.GuideFirstAsk)
local OLD_PATHS = { fast = { "levelling", false }, gold = { "levelling", true }, balanced = { "levelling", true } }
local function migratePaths()
	local db = ns.db
	if not db or db.guidePathV == 2 then return end
	db.guidePathV = 2
	for me, p in pairs(db.guidePath or {}) do
		local old = OLD_PATHS[p]
		if old then
			db.guidePath[me] = old[1]
			db.guideMoney = db.guideMoney or {}
			if db.guideMoney[me] == nil then db.guideMoney[me] = old[2] end
		elseif not PATH_NAMES[p] then
			db.guidePath[me] = nil   -- (nothing this version knows: asked again)
		end
	end
end
ns.GuideMigratePaths = migratePaths
function ns.GuidePath()
	migratePaths()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local p = ns.db and ns.db.guidePath and ns.db.guidePath[me]
	return PATH_NAMES[p or ""] and p or "levelling"
end
function ns.GuidePathName(p) return PATH_NAMES[p or ns.GuidePath()] end
-- Mount money for this character (Common.lua): true on, false off, nil not answered yet
local function moneySaved() return ns.MountMoneySaved() end

local KIND, KINDS = { a = 0, c = 1, t = 2 }, { [0] = "a", [1] = "c", [2] = "t" }
local function parse()
	local f = UnitFactionGroup and UnitFactionGroup("player")
	local path = ns.GuidePath()
	local s = (f == "Alliance" and "A" or "H")
	local all = ns.qdb and ns.qdb.steps or {}
	local key = path == "all" and (s .. ".all") or s
	-- Group quests off: the levelling route planned without group and elite quests (2026-12-01, the owner: "yes build
	-- it"; the play-through, Group quests off: 11-12 h quicker to 60 than the levelling route with them left out)
	if path ~= "all" and ns.db and ns.db.settings.groupQuests == false and all[s .. ".solo"] then key = s .. ".solo" end
	if not all[key] then key = s end   -- (older quest data: one route)
	-- Mount money on: after the levelling route, the quests after 60 that pay well enough (the completionist's has them)
	local tail = path ~= "all" and ns.MountMoney() and all[s .. ".money"] or nil
	local id = key .. (tail and "+money" or "")
	if steps and side == id then return steps end
	side, legArea, legRace, legClass, before, inGuide, inClass = id, {}, {}, {}, {}, {}, {}
	partCache, ownDropCache, passedCache = {}, {}, {}   -- (chainPart, ownDrop, passedOver: by the data just read)
	-- (acceptAt: quest -> its accept step, for the part of a chain a hand-in opens at the same NPC: talkGroup, below)
	steps = { n = 0, kq = {}, grp = {}, alts = {}, later = {}, doneIn = {}, spare = {}, acceptAt = {}, firstK = {} }
	local seenK = {}   -- (quests with a step so far, this parse only)
	-- another race's starting zone and another class's quests: no steps kept (2026-12-03 memory pass, the owner: "yes go
	-- ahead"; a quarter of the route, every pass skipped them). What the guide knows of their quests stays as it was:
	-- inGuide, inClass, firstK, the chains, and acceptAt false where the first accept was one of them (not yours)
	local drop = false
	local function add(k, q, leg, grp, alts)
		if not KIND[k] then return end   -- (a kind this version doesn't know: newer quest data)
		local i = false
		if not drop then
			i = steps.n + 1
			steps.n, steps.kq[i], steps.grp[i], steps.alts[i] = i, q * 8192 + leg * 4 + KIND[k], grp, alts
		end
		for _, one in ipairs(alts or { q }) do
			inGuide[one] = true
			if legClass[leg] then inClass[one] = true end
			if k == "a" and steps.acceptAt[one] == nil then steps.acceptAt[one] = i end
			-- (a quest an item starts: startItemStep below. Kept only where it isn't the accept, as most are: inGuide
			-- says the rest, 2026-12-03 memory pass, ~2,000 quests)
			if not seenK[one] then seenK[one] = true; if k ~= "a" then steps.firstK[one] = k end end
		end
	end
	local raw = all[key]
	if tail then raw = (raw or "") .. " " .. tail end
	local leg, grp = 1, 0
	local function chain(id)
		local Q = ns.Quest(id)
		if Q and Q.nxt and Q.nxt ~= Q.id then
			-- (one quest before it: a number; several: a list. 2026-11-21 memory pass, a table each was ~150 KB)
			local b = before[Q.nxt]
			if not b then before[Q.nxt] = Q.id
			elseif type(b) == "number" then before[Q.nxt] = { b, Q.id }
			else b[#b + 1] = Q.id end
		end
	end
	for k, q in (raw or ""):gmatch("(%a)([%d%+|]+)") do
		-- "p": an accept for later (2026-11-23, the owner: "cross zone quests can be picked up ... we can pick them up and
		-- then do them later"): taken here, done in a later leg of the route (doneIn: that leg's map, for the step's words)
		local later = k == "p"
		if later then k = "a" end
		if (k == "c" or k == "t") and not q:find("[|+]") and steps.later[tonumber(q)] and not steps.doneIn[tonumber(q)] then
			steps.doneIn[tonumber(q)] = legArea[leg]
		end
		if later then steps.later[tonumber(q)] = true end
		if k == "s" then   -- a spare quest (wowgold.journey.select): done only in place of quests you've left out
			steps.spare[tonumber(q)] = true
		elseif k == "z" then   -- a new leg of the route, on this map
			leg = #legArea + 1
			legArea[leg] = tonumber(q)
			drop = false
		elseif k == "r" then
			legRace[leg] = tonumber(q)
			drop = drop or (ns.RaceIn and not ns.RaceIn(legRace[leg])) or false
		elseif k == "k" then
			legClass[leg] = tonumber(q)
			drop = drop or (ns.ClassIn and not ns.ClassIn(legClass[leg])) or false
		elseif q:find("|", 1, true) then   -- one step, any of these quests
			local alts = {}
			for one in q:gmatch("%d+") do
				alts[#alts + 1] = tonumber(one)
				if k == "a" then chain(tonumber(one)) end
			end
			add(k, alts[1], leg, nil, alts)
		else
			local many = q:find("+", 1, true) ~= nil
			if many then grp = grp + 1 end
			for one in q:gmatch("%d+") do
				add(k, tonumber(one), leg, many and grp or nil, nil)
				if k == "a" then chain(tonumber(one)) end
			end
		end
	end
	return steps
end

-- the area a UI map is (Common.lua's ns.AreaOfMap: the one the route has a leg on)
local function areaOf(mapID) return ns.AreaOfMap(mapID) end
-- the route's maps, leg by leg (Common.lua, Gold.lua's farms: the zones you're going through)
function ns.GuideLegAreas() parse(); return legArea end

local function stays()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideStay = ns.db.guideStay or {}
	return ns.db.guideStay, me
end

-- /gf stay: keep the guide in the zone you're in (until it's done there, or you turn it off)
function ns.GuideStay()
	local t, me = stays()
	if t[me] then
		t[me] = nil
		if ns.Print then ns.Print("Guide: following the route again.") end
	else
		parse()
		local area = areaOf(C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
		t[me] = area
		if ns.Print then ns.Print("Guide: staying in " .. (area and ns.ZoneName(area) or "this zone") .. " (/gf stay again to follow the route).") end
	end
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
end

-- the zone you've kept the guide in (/gf stay, or picked in Details > Guide), or nil: the Next box's row
function ns.GuidePinned()
	local t, me = stays()
	return t[me]
end

-- quests you've said to leave out, on all your characters: quest -> when (2026-11-22, the owner, asked what the guide
-- should do with a quest skipped more than once: "Ask me in game"); quest -> true in keep: you said keep it, not asked
-- again; n: quest -> how many times it's been skipped, on any character (2026-11-22 review: the question counted Learn.lua's
-- skips, which stop when learning is off, and then it was never asked; counted here whatever that setting, and started
-- from Learn.lua's count for skips from before)
local function leftOut()
	ns.db.guideLeftOut = ns.db.guideLeftOut or { out = {}, keep = {} }
	local L = ns.db.guideLeftOut
	L.out, L.keep = L.out or {}, L.keep or {}
	if not L.n then
		L.n = {}
		for q, n in pairs(ns.db.learn and ns.db.learn.skip or {}) do
			if type(n) == "number" then L.n[q] = n end
		end
	end
	return L
end

local skipLook = { __index = function(_, q) return leftOut().out[q] end }   -- (a left-out quest reads as skipped)
local function skips()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guideSkip = ns.db.guideSkip or {}
	local t = ns.db.guideSkip[me]
	if not t then t = {}; ns.db.guideSkip[me] = t end
	if getmetatable(t) ~= skipLook then setmetatable(t, skipLook) end
	return t
end

local LEAVE_ASK_AT = 2   -- skips of one quest (any character: guideLeftOut.n) before the guide asks

-- a group or elite quest the guide has come to (an accept for it is the step you're on) that you haven't said yes or no
-- to: { q, name, size } (2026-11-23, the owner: "yes do all 4", from the review of how good guides handle hard quests:
-- ask once per group quest, with Settings > Group quests as the default: on asks, off leaves them all out)
-- the accepts of a step: its own, or each of a stop at one NPC's (g.does, 2026-11-25)
local function acceptsOf(g)
	local out = {}
	for _, st in ipairs(g and (g.does or (g.st and { g.st })) or {}) do if st.k == "a" then out[#out + 1] = st end end
	return out
end

function ns.GuideGroupAsk()
	if not (ns.db and ns.db.settings.groupQuests ~= false and ns.GuideSteps) then return nil end
	for _, st in ipairs(acceptsOf(ns.GuideSteps(1)[1])) do
		local q = st.q
		local Q = q and ns.Quest and ns.Quest(q)
		if Q and Q.grp and not (ns.db.groupChoice and ns.db.groupChoice[q]) then
			return { q = q, name = Q.name or ("quest " .. q), size = Q.grp, lvl = Q.lvl }
		end
	end
	return nil
end

-- dungeon quests in your route (2026-11-23, the owner: "all three routes should ask if dungeon and groups quests are
-- included"): asked once, the first time the step you're on is a dungeon quest's accept; on all your characters, and
-- Settings > Dungeon quests or /gf dungeons changes it. { q, name, dungeon } or nil
function ns.GuideDungeonAsk()
	if not (ns.db and ns.db.settings.dungeonQuests == nil and ns.GuideSteps and ns.DungeonOfQuest) then return nil end
	for _, st in ipairs(acceptsOf(ns.GuideSteps(1)[1])) do
		local q = not st.dungeon and st.q
		local d = q and ns.DungeonOfQuest(q)
		if d then
			local Q = ns.Quest and ns.Quest(q)
			local D = ns.Dungeon and ns.Dungeon(d)
			return { q = q, name = Q and Q.name or ("quest " .. q), dungeon = D and D.name or "a dungeon" }
		end
	end
	return nil
end

function ns.GuideDungeonChoice(yes)
	if not ns.db then return false end
	ns.db.settings.dungeonQuests = yes and true or false
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
end

-- a character's first questions (2026-11-25, the owner, "1/2/3/4/6 are good to go", approving "Ask Fast / Balanced /
-- Gold / Completionist, dungeons and group quests on a new character's first login (today it silently defaults to
-- Gold)"; the same day, the paths collapsed: "Levelling or Completionist?", then "Help with mount money?"): with the
-- guide on and no route saved for this character, the box asks for one, then Mount money, then "Dungeon quests?" and
-- "Group quests?" if they've not been answered (those two are for all your characters). Until then the guide goes the
-- Levelling way, Mount money off. A character set up before (a route saved, or asked before) isn't asked again, except
-- Mount money when it's never been answered (a Completionist from before the toggle). guideSetup[me]: nil not looked at
-- yet, false being asked, true done. The question, or nil:
-- { kind, title, sub, answers = { { text, hint, choose = function }, ... } } (the Next box and Today show it)
local FIRST_PATHS = {
	{ "levelling", "the quickest way to 60: the quests that pay best for their time" },
	{ "all", "every quest, zone by zone, and on after 60" },
}
local function moneyQuestion()
	return { kind = "money", title = "Help with mount money?",
		sub = "For this character. " .. ns.SettingPath("guide", "Mount money") .. " changes it.",
		answers = { { text = "Yes", hint = "farm or gather stops when you're behind for the level 40 and 60 mounts, an " ..
			"AH stop in town when your bags hold enough to sell, and after 60 the quests that pay well", choose = function() ns.SetMountMoney(true) end },
			{ text = "No", hint = "the route alone", choose = function() ns.SetMountMoney(false) end } } }
end
function ns.GuideFirstAsk()
	local me = ns.PlayerName and ns.PlayerName()
	if not (me and ns.db and ns.GuideOn and ns.GuideOn()) then return nil end
	ns.db.guideSetup = ns.db.guideSetup or {}
	migratePaths()
	local S, saved = ns.db.guideSetup, ns.db.guidePath and ns.db.guidePath[me]
	local money = moneySaved()
	if S[me] == nil then
		if saved then
			S[me] = true   -- (chosen before: not asked, but for Mount money if it's never been answered)
		else
			S[me] = false
			if ns.Print then
				ns.Print("Guide: Leveling or Completionist for this character, and help with mount money? Answer in " ..
					"the Next box. Until then it goes the Leveling way.")
			end
		end
	end
	if S[me] == true then
		if money == nil then return moneyQuestion() end
		return nil
	end
	local function after() if ns.GuideChanged then ns.GuideChanged() end end
	if not saved then
		local answers = {}
		for _, p in ipairs(FIRST_PATHS) do
			answers[#answers + 1] = { text = PATH_NAMES[p[1]], hint = p[2], path = p[1],
				choose = function() ns.SetGuidePath(p[1]) end }
		end
		return { kind = "path", title = "Leveling or Completionist?", answers = answers,
			sub = "For this character. Until you pick, the guide goes the Leveling way; /gf path or " ..
				ns.SettingPath("guide", "Route") .. " changes it." }
	end
	if money == nil then return moneyQuestion() end
	local s = ns.db.settings
	if s.dungeonQuests == nil then
		return { kind = "dungeons", title = "Dungeon quests?",
			sub = "Quests done inside a dungeon, with a group. For all your characters; " ..
				ns.SettingPath("guide", "Dungeon quests") .. " changes it.",
			answers = { { text = "Yes", hint = "include them", choose = function() ns.GuideDungeonChoice(true) end },
				{ text = "No", hint = "solo questing only", choose = function() ns.GuideDungeonChoice(false) end } } }
	end
	if s.groupQuests == nil then
		local function choose(yes)
			return function()
				s.groupQuests = yes
				ns.GuideInvalidate()
				after()
			end
		end
		return { kind = "group", title = "Group quests?",
			sub = "Elite quests made for a group. For all your characters; " .. ns.SettingPath("guide", "Group quests") ..
				" changes it.",
			answers = { { text = "Yes", hint = "keep them, asked once each as you come to one", choose = choose(true) },
				{ text = "No", hint = "leave them out: a route planned for solo questing", choose = choose(false) } } }
	end
	S[me] = true
	return nil
end

-- answer the first question (tests; /gf): its kind's answer by text ("levelling", "completionist", "yes")
function ns.GuideFirstAnswer(text)
	local ask = ns.GuideFirstAsk()
	if not ask then return false end
	text = tostring(text or ""):lower()
	for _, a in ipairs(ask.answers) do
		if a.text:lower() == text or a.path == text or (text == "completionist" and a.path == "all")
			or (text == "leveling" and a.path == "levelling") then
			a.choose()
			return true
		end
	end
	return false
end

-- the first-login question in the shape the Next box and Today ask any question (Tracker.lua's ns.NextQuestion: title,
-- sub, answers { text, onClick }), each answer's meaning on its hover line (2026-11-25: the two were built side by side)
function ns.GuideQuestion()
	local ask = ns.GuideFirstAsk()
	if not ask then return nil end
	local answers, hints = {}, {}
	for _, a in ipairs(ask.answers) do
		answers[#answers + 1] = { text = a.text, onClick = a.choose }
		if a.hint and a.hint ~= "" then hints[#hints + 1] = a.text .. ": " .. a.hint end
	end
	local sub = ask.sub or ""
	if #hints > 0 then sub = table.concat(hints, ". ") .. ". " .. sub end
	return { title = ask.title, sub = sub, answers = answers, kind = ask.kind }
end

-- your answer: true does it, false leaves it out (on all your characters; Settings > Group quests off and on asks again)
function ns.GuideGroupChoice(yes, q)
	local ask = q and { q = q } or ns.GuideGroupAsk()
	if not ask then return false end
	ns.db.groupChoice = ns.db.groupChoice or {}
	ns.db.groupChoice[ask.q] = yes and "do" or "skip"
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
end

-- you talked to an NPC (GOSSIP_SHOW / QUEST_GREETING): an accept step of the guide's whose giver this is, for a quest
-- they didn't offer you, is passed over until you've gained a level (the data can be wrong for Forever: a profession, a
-- level or a quest before it the data doesn't know). offered: { [questID] = true, ["t:" .. title] = true }
function ns.GuideNotOffered(npcID, offered)
	if not (ns.db and npcID and ns.GuideOn and ns.GuideOn()) then return end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local level = UnitLevel and UnitLevel("player") or 1
	local changed
	for _, g in ipairs(ns.GuideSteps(3) or {}) do
		for _, st in ipairs(acceptsOf(g)) do   -- (each of a stop's accepts: 2026-11-25)
			local Q = ns.Quest(st.q)
			local givers = Q and Q.start and Q.start[1] or {}
			local theirs = false
			for _, id in ipairs(givers) do if id == npcID then theirs = true end end
			-- (only one you could take by what Goldfang knows: its quests before it done, your level, class, race)
			if theirs and not (offered[st.q] or offered["t:" .. tostring(Q.name)]) and not ns.QuestInLog(st.q)
				and ns.QuestEligible(Q, level) then
				ns.db.notOffered = ns.db.notOffered or {}
				ns.db.notOffered[me] = ns.db.notOffered[me] or {}
				ns.db.notOffered[me][st.q] = level
				changed = true
				if ns.Print then
					ns.Print(string.format("Guide: %s doesn't offer %s to you yet (it may need a profession, a level or another quest first): " ..
						"passed over until you've gained a level.", g.where and g.where.who or "they", Q.name or "the quest"))
				end
			end
		end
	end
	if changed then
		ns.GuideInvalidate()
		if ns.GuideChanged then ns.GuideChanged() end
	end
end

-- the quest the guide is asking about ("Leave it out from now on?"), or nil
function ns.GuideLeaveAsk()
	local q = ns.db and ns.db.guideLeftOut and ns.db.guideLeftOut.ask
	if not q then return nil end
	local Q = ns.Quest and ns.Quest(q)
	return { q = q, name = Q and Q.name or ("quest " .. q), skips = leftOut().n[q] or LEAVE_ASK_AT }
end

-- your answer: true leaves it out on all your characters, false keeps it (and it isn't asked again); nil q: the one asked
function ns.GuideLeaveOut(yes, q)
	local L = leftOut()
	q = q or L.ask
	if not q then return false end
	if L.ask == q then L.ask = nil end
	local Q = ns.Quest and ns.Quest(q)
	local name = Q and Q.name or ("quest " .. q)
	if yes then
		L.out[q], L.keep[q] = time and time() or 1, nil
		if ns.Print then ns.Print("Guide: " .. name .. " is left out on all your characters (Details > Guide brings it back).") end
	else
		L.out[q], L.keep[q] = nil, true
		-- (2026-11-22 review: "bring it back" from Details > Guide cleared the left-out mark, but each character's own skip
		-- of it still hid it: brought back is back on every character)
		for _, t in pairs(ns.db.guideSkip or {}) do
			if type(t) == "table" then rawset(t, q, nil) end
		end
		if ns.Print then ns.Print("Guide: keeping " .. name .. ".") end
	end
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
end

-- skipped once more: ask, once, when it's been skipped LEAVE_ASK_AT times
local function maybeAsk(q)
	local L = leftOut()
	local n = L.n[q] or 0
	if n < LEAVE_ASK_AT or L.out[q] or L.keep[q] or L.ask then return end
	L.ask = q
	if ns.Print then
		local Q = ns.Quest and ns.Quest(q)
		ns.Print(string.format("Guide: you've skipped %s %d times. Leave it out from now on, on all your characters? " ..
			"Yes or No in the Next box (or /gf leaveout yes, /gf leaveout no).", Q and Q.name or ("quest " .. q), n))
	end
end

-- is this quest one of the guide's? (auto-accept takes only these while the guide is on: 2026-11-22, the owner: "it
-- should only pick up quests that are part of the guide"): a step on your path, or in the dungeon run, event guide or
-- reputation plan you follow; not one you've skipped (/gf skip)
local function inPlan(q)
	local plans = {}
	local d = ns.DungeonPlanned and ns.DungeonPlanned()
	if d then plans[#plans + 1] = ns.DungeonSteps(d.id) end
	local e = ns.EventPlanned and ns.EventPlanned()
	if e then plans[#plans + 1] = ns.EventSteps(e.id) end
	local r = ns.RepPlanned and ns.RepPlanned()
	if r then plans[#plans + 1] = ns.RepSteps(r.id) end
	for _, list in ipairs(plans) do
		for _, st in ipairs(list) do if st.q == q then return true end end
	end
	return false
end
function ns.GuideHas(q)
	if not q then return false end
	parse()
	if skips()[q] then return false end
	return inGuide[q] or inPlan(q)
end

-- ...and one the guide has you take now (auto-accept's: 2026-12-03 in game, the owner at level 18 with Arugal Must Die,
-- level 27, in the log: "its level 27 im level 18". It was on the route for 23 on, and talking to its giver for the
-- quests due there took it too): an accept step of it on your path that's yours now, or in a plan you follow. A
-- quest the route has no accept step for (an item starts it) as before
function ns.GuideTakesNow(q)
	if not ns.GuideHas(q) then return false end
	if inPlan(q) then return true end
	local anyA = false
	for _, s in ipairs(ns.GuideStepStates(q)) do
		local k, st = s:match("^(%a):(%a+)")
		if k == "a" then
			anyA = true
			if st == "todo" or st == "low" or st == "held" then return true end
		end
	end
	return not anyA
end

function ns.GuideOn()
	if not ns.db or ns.db.settings.guide == false then return false end
	local me = ns.PlayerName and ns.PlayerName()
	if ns.IsBank and me and ns.IsBank(me) then return false end            -- a bank character doesn't level
	-- (at 60 the guide is done, except the completionist's: ~600 quests are left when it gets there; and an event's
	-- guide you follow, Events.lua: most of their quests are for 60s)
	-- (with Mount money on it carries on after 60, for the epic mount's gold: 2026-11-24, the owner: "I would also expect
	-- gold to continue after level 60"; Gold and Balanced did, 2026-11-25 the toggle)
	local p = ns.GuidePath()
	return ((UnitLevel and UnitLevel("player") or 1) < 60 or p == "all" or ns.MountMoney()
		or (ns.EventPlanned and ns.EventPlanned() ~= nil))
		and parse().n > 0
end

local completionist = false   -- (set per GuideSteps run: the "all" path)

-- spare quests (2026-11-24, the owner, on a player who skips dungeon and group quests coming up short of 60: "That
-- makes sense"): the route has solo quests that are done only in place of dungeon and group quests you've left out.
-- Going down the route, each quest you leave out (Dungeon quests off, Group quests off or "skip" for that one) adds its
-- XP to what's owed, and each spare quest after it is turned on while anything's owed, taking its XP off. A spare well
-- under your level stays off (the route's gone past it): the next one makes it up
local spareOn = {}   -- (per GuideSteps run: quest -> true)
local SPARE_UNDER = 2   -- levels: a spare quest this far under you or more isn't turned on

-- a quest an item starts, the item dropped by its own objectives' mobs (or one of its objectives itself): the item it
-- is, or false. Its objectives step is offered before it's in your log: killing them gets you the item (2026-11-25, the
-- play-through: The Offering Stone's Note Scrap from the Ravenclaws it's for, The Giant in the Den's Wristguards from
-- the Goliaths; the step waited for the quest to be in your log and nothing sent you to them, so they were passed over)
local ownDropCache = {}
local function ownDrop(q)
	local c = ownDropCache[q]
	if c ~= nil then return c end
	c = false
	local Q = ns.Quest(q)
	local st = Q and Q.start
	if st and not (st[1] and st[1][1]) and not (st[2] and st[2][1]) and st[3] and st[3][1] and Q.obj then
		local mobs = {}
		for _, n in ipairs(Q.obj[1] or {}) do mobs[n] = true end
		for _, i in ipairs(Q.obj[3] or {}) do
			if i == st[3][1] then c = i end
			local it = ns.QItem(i)
			for _, n in ipairs(it and it.npcs or {}) do mobs[n] = true end
		end
		local it = not c and ns.QItem(st[3][1])
		for _, n in ipairs(it and it.npcs or {}) do if mobs[n] then c = st[3][1]; break end end
	end
	ownDropCache[q] = c
	return c
end

-- the item that starts a quest with no giver, or nil
local function startItem(q)
	local Q = ns.Quest(q)
	local st = Q and Q.start
	if st and not (st[1] and st[1][1]) and not (st[2] and st[2][1]) and st[3] and st[3][1] then return st[3][1] end
end
ns.GuideStartItem = startItem
local function haveItem(id)
	return ((C_Item and C_Item.GetItemCount and C_Item.GetItemCount(id)) or (GetItemCount and GetItemCount(id)) or 0) > 0
end
-- a quest an item starts, not in your log, on its first step in the route (the step to get the item, "a" where the
-- route takes it, wowgold.journey's Quest.objstart; else its objectives' or its hand-in's) when that item isn't one its own objectives' mobs drop (ownDrop's): the step gets you the item from an object
-- that holds it (a sure thing: not a mob's drop, often a rare one, which you're not sent to farm), or has you use it
-- once it's in your bags. The item, or nil. (2026-12-01 in game, the owner at Chen's Empty Keg, in a keg on the ground
-- in the Barrens: "why dont we pick this quest up?": nothing sent you to the item, and a hand-in step waited for a quest
-- not in your log)
local function startItemStep(st, e)
	if e or not (st and st.q and steps and inGuide[st.q] and (steps.firstK[st.q] or "a") == st.k) then return nil end
	local id = startItem(st.q)
	if not id or ownDrop(st.q) then return nil end
	local it = ns.QItem(id)
	if haveItem(id) or (it and it.objects and #it.objects > 0) then return id end
end
ns.GuideStartItemStep = startItemStep

-- a route quest you've passed over: grey now, not done and not in your log, and one you could have done (your class
-- and race, not ruled out by another you did; not a profession's, which the route doesn't count on: wowgold.journey's
-- select). Its XP is owed, as a left-out dungeon or group quest's is, and the
-- route's spare quests make it up (2026-11-25, the play-through: an Orc warlock on Fast passed over dozens of the
-- route's quests by 35 and ground 14 levels with the route's spare quests, there for that, all off). The quest, or nil
-- (each quest's XP and the quests it rules out, not the quest: 2026-11-27, the owner: "look into the 2 MB built at
-- login"; it held every decoded quest under your level, ~1.1 MB at 60, the quest cache's weak entries kept alive)
local passedCache = {}
local function passedOver(q, level, log)
	local lvl = ns.QuestLevelOf(q)
	if not lvl or lvl > ns.GreyLevel(level) or log[q] then return nil end
	local P = passedCache[q]
	if P == nil then
		local Q = ns.Quest(q)
		if Q and not (Q.skill or (Q.cls and Q.cls > 0 and ns.ClassIn and not ns.ClassIn(Q.cls))
			or (Q.races and Q.races > 0 and ns.RaceIn and not ns.RaceIn(Q.races))) then
			P = { xp = Q.gx or Q.xp or 0, excl = Q.excl }
		else
			P = false
		end
		passedCache[q] = P
	end
	if not P then return nil end
	for _, x in ipairs(P.excl or {}) do if ns.QuestDone(x) or log[x] then return nil end end
	return P
end

-- the quests a quest still to come on the route needs first: its prerequisites, the part before it in its chain
-- (worked out when asked, again after your quests change: the guide's events mark it)
local LOW_NEAR = 150   -- yards: a grey quest's objectives this near are still done (the levelling route), else left
local needCache, needDirty = nil, true
local function neededLater()
	if needCache and not needDirty then return needCache end
	local out = {}
	for id in pairs(inGuide or {}) do
		if not ns.QuestDone(id) then
			local Q = ns.Quest(id)
			if Q then
				for _, x in ipairs(Q.pre or {}) do out[x] = true end
				for _, x in ipairs(Q.pre1 or {}) do out[x] = true end
			end
		end
	end
	for x, b in pairs(before or {}) do
		if inGuide[x] and not ns.QuestDone(x) then
			if type(b) == "number" then out[b] = true else for _, y in ipairs(b) do out[y] = true end end
		end
	end
	needCache, needDirty = out, false
	return out
end
ns.GuideNeededLater = neededLater   -- (tests)

-- a route quest whose objectives a dungeon has too, and whose mobs out in the world are all elite camps: with Dungeon
-- quests on, its objectives wait for that dungeon's run (2026-11-29 in game, the owner: Deviate Hides "is being offered
-- but its alot better to do this quest in the wailing caverns dungeon"; asked, "Elite outside only": Power Stones and
-- Blueleaf Tubers, ordinary mobs outside, stay on the route). The accept stays where the route has it; the Next box
-- suggests the run at its level (ns.DungeonAdvice), and the hand-in comes back once it's done. Worked out once a quest.
-- One whose objectives come from nothing out in the world waits too (2026-12-03 in game, the owner at level 18, Arugal
-- Must Die's Head of Arugal from the dungeon's last boss: the route's step pointed at its giver, Dalar Dawnweaver, the
-- only place it had; "why is this pointing at the giver and not where the mob could be?")
local forRunCache, forRunData = {}, nil
local function forRun(q)
	local s = ns.db and ns.db.settings
	if not (s and s.dungeonQuests ~= false and ns.DungeonOfQuest and ns.CampElite) then return false end
	if forRunData ~= ns.qdb then forRunCache, forRunData = {}, ns.qdb end
	local v = forRunCache[q]
	if v ~= nil then return v end
	v = false
	local Q = ns.DungeonOfQuest(q) and ns.Quest(q)
	if Q then
		local srcs, picked = {}, false
		for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do srcs[#srcs + 1] = ns.QNpc(nid) end
		for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do
			local it = ns.QItem(iid)
			for _, nid in ipairs(it and it.npcs or {}) do srcs[#srcs + 1] = ns.QNpc(nid) end
			if it and it.objects and #it.objects > 0 then picked = true; break end   -- (picked up out there: not this)
		end
		if Q.obj and Q.obj[2] and #Q.obj[2] > 0 then picked = true end
		-- (every spawn out in the world an elite camp's, or no spawn out there at all: inside only)
		local all = true
		for _, n in pairs(srcs) do
			for area in pairs(n and n.spawns or {}) do
				if ns.CampElite(area, n.name) ~= true then all = false end
			end
		end
		v = not picked and all
	end
	forRunCache[q] = v
	return v
end
ns.GuideForRun = forRun   -- (tests)

local function soloOut(q, Q)   -- (a dungeon or group quest you've left out)
	local s = ns.db and ns.db.settings
	if not s then return false end
	if s.dungeonQuests == false and ns.DungeonOfQuest and ns.DungeonOfQuest(q) then return true end
	if Q and Q.grp and (s.groupQuests == false or (ns.db.groupChoice and ns.db.groupChoice[q] == "skip")) then return true end
	return false
end

-- held for a camp well over you (2026-11-27, the owner, on a level 6 priest sent to Seeking Refuge, an escort whose
-- giver stands on the edge of the Vile Fin camp: "come back at level 8"). Danger.lua's ns.DangerLift, the arrow's own
-- check: per quest, the level its giver is clear from (g) and its objectives (o, the highest of them), with the camp
-- that holds each (gc, oc); worked out once (level apart, it's the data's). Not a group or elite quest (that's played
-- with a group: Settings > Group quests), nor a dungeon run's (st.dungeon, state below).
-- What's held, measured on the play-through to 60 (--camps --field, Orc, Undead, Human and Night Elf warriors and an
-- Undead priest, 2026-11-27): every quest so placed (escorts = false) is +5 to +26 h to 60 (+6 to +21 with the route
-- planned for it, journey.CAMP_HOLD), as ~100 quests a run are put off and gone back for or lost; escorts alone, done
-- last in the zone when it has nothing else left (release), -0.1 to +1.0 h, and +0.2 h at most to 25
local HOLDS = {
	escorts = true,   -- only escorts (the owner's case: an escort drags you through what's round its giver)
	behind = true,    -- (GuideSteps) one open now in a zone the route has left isn't gone back for
	release = 99,     -- levels: the zone you're in has nothing else left, a hold this near its end is lifted (-1: none)
}
ns.GuideHolds = HOLDS   -- (tests, the play-through's experiments)
local HOLD = true
local holdCache, holdFor = {}, nil   -- (for the quest data it was worked out from)
-- the level you fight at for a quest's objectives: its kill objectives' mobs and its items' droppers, each kind by how
-- many of it there are (a named one, under FIGHT_POP spawns, only when there's nothing else), at the middle of its
-- levels; and the lowest and highest of them, and the commonest's name. nil when it has no mobs to fight
-- (2026-12-01 in game, the owner, a level 12 sent to Harpy Raiders, a level 15 quest whose talons drop from harpies of
-- 14 to 18 all over one camp: "why am i being sent here at level 12?")
local FIGHT_POP = 5
local FIGHT_TOP = 63    -- levels: an NPC over this isn't a mob (Forever's 9999)
local FIGHT_NEAR = 3    -- levels over the quest's: a kind at most this far over it is one it's done on
local OWN_OVER = 2      -- levels: objectives whose fight is more than this over you wait (wowgold.journey: HARD_OVER - 1)
local function fightLevel(Q)
	local kinds = {}
	for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do kinds[nid] = true end
	for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do
		local it = ns.QItem(iid)
		for _, nid in ipairs(it and it.npcs or {}) do kinds[nid] = true end
	end
	local rows, common = {}, false
	for nid in pairs(kinds) do
		local n = ns.QNpc(nid)
		-- (not WoW Forever's level 9999: an NPC no mob is, an escort's or an event's; HOLD_TOP in Danger.lua)
		-- (and not a friendly one: an objective to speak to someone, Great Bear Spirit, Cairne for Exploring the Horde)
		if n and n.min and n.max and n.max <= FIGHT_TOP and (n.f == nil or n.f == "") then
			local count = 0
			for _, pts in pairs(n.spawns or {}) do count = count + math.floor(#pts / 2) end
			rows[#rows + 1] = { n = n, count = count }
		end
	end
	-- (the kinds you can fight at the quest's own level, FIGHT_NEAR over it at most: an item many mobs drop is had
	-- from those, not from the ones half a world away 20 levels up; none of them, and it's not held: the data's odd)
	local qlvl = Q.lvl or 0
	local near = {}
	for _, r in ipairs(rows) do if r.n.min <= qlvl + FIGHT_NEAR then near[#near + 1] = r end end
	rows = near
	for _, r in ipairs(rows) do if r.count >= FIGHT_POP then common = true end end
	local sum, w, lo, hi, top = 0, 0, nil, nil, nil
	for _, r in ipairs(rows) do
		if not common or r.count >= FIGHT_POP then
			local c = math.max(1, r.count)
			sum, w = sum + c * (r.n.min + math.min(r.n.max, r.n.min + 2)) / 2, w + c   -- (a spread of 2 at most: 16-60)
			lo, hi = math.min(lo or r.n.min, r.n.min), math.max(hi or r.n.max, r.n.max)
			if not top or c > top.count then top = { name = r.n.name, count = c } end
		end
	end
	if w == 0 then return nil end
	return sum / w, lo, hi, top.name
end
ns.GuideFightLevel = fightLevel   -- (tests)

local function holdOf(q)
	if holdFor ~= ns.qdb then holdCache, holdFor = {}, ns.qdb end
	local h = holdCache[q]
	if h ~= nil then return h end
	h = false
	local Q = HOLD and ns.DangerLift and ns.Quest(q)
	if Q and not Q.grp then
		local qlvl = ns.QuestLevelOf(q) or Q.lvl
		-- (its own objective mobs, by name as the camps have them: killing them is the quest)
		local own, things = {}, {}
		for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do
			local n = ns.QNpc(nid)
			if n then own[n.name] = true; things[#things + 1] = n.spawns end
		end
		for _, oid in ipairs(Q.obj and Q.obj[2] or {}) do
			local o = ns.QObject(oid)
			if o then things[#things + 1] = o.spawns end
		end
		for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do   -- (an item: where it's found, all of it, one objective)
			local it = ns.QItem(iid)
			local all = {}
			for _, nid in ipairs(it and it.npcs or {}) do
				local n = ns.QNpc(nid)
				if n then
					own[n.name] = true
					for a, pts in pairs(n.spawns or {}) do
						local t = all[a] or {}; all[a] = t
						for i = 1, #pts do t[#t + 1] = pts[i] end
					end
				end
			end
			for _, oid in ipairs(it and it.objects or {}) do
				local o = ns.QObject(oid)
				for a, pts in pairs(o and o.spawns or {}) do
					local t = all[a] or {}; all[a] = t
					for i = 1, #pts do t[#t + 1] = pts[i] end
				end
			end
			if next(all) then things[#things + 1] = all end
		end
		local s = Q.start
		local who = s and ((s[1] and s[1][1] and ns.QNpc(s[1][1])) or (s[2] and s[2][1] and ns.QObject(s[2][1])))
		local g, gc = 0, nil
		if who then g, gc = ns.DangerLift(who.spawns, Q.escort, own, qlvl) end
		local o, oc = 0, nil
		for _, sp in ipairs(things) do
			local l, c = ns.DangerLift(sp, Q.escort, own, qlvl)
			if l > o then o, oc = l, c end
		end
		-- (its own mobs: its objectives, not taking it, wait till you're within OWN_OVER of the level you'd fight at, or of
		-- the quest's, the higher; wowgold.journey's olvl)
		local own_, ownc = 0, nil
		local fl, flo, fhi, fname = fightLevel(Q)
		if fl then
			own_ = math.max(qlvl or 0, math.floor(fl)) - OWN_OVER
			ownc = { name = fname, lo = flo, hi = fhi, f = "", own = true }
		end
		if g > 1 or o > 1 or own_ > 1 then h = { g = g, gc = gc, o = o, oc = oc, own = own_, ownc = ownc, escort = Q.escort } end
	end
	holdCache[q] = h
	return h
end
-- the step held at your level: the level it's offered again at, the camp, and "giver" or "objectives"; else nil
local function heldAt(st, level)
	if st.dungeon or (st.k ~= "a" and st.k ~= "c") then return nil end
	local h = holdOf(st.q)
	if not h then return nil end
	if not (HOLDS.escorts and not h.escort) then   -- (camps: escorts' only, as shipped)
		if st.k == "a" and h.g > level and h.g >= h.o then return h.g, h.gc, "giver" end
		if h.o > level and (st.k == "a" or h.o >= (h.own or 0)) then return h.o, h.oc, "objectives" end
	end
	-- (its own mobs over you: the objectives, every quest)
	if st.k == "c" and (h.own or 0) > level then return h.own, h.ownc, "objectives" end
	return nil
end
ns.GuideHeldAt = function(q, k, level)   -- (tests, the play-through's count)
	return heldAt({ k = k or "a", q = q }, level or (UnitLevel and UnitLevel("player") or 1))
end
ns.GuideHoldReset = function() holdCache = {} end   -- (tests: the camps changed)
ns.GuideCampOf = holdOf   -- (Leave.lua: objectives in a camp well over you aren't offered before you leave)

-- is this step done, or not for you now? (log: your quest log by id)
local function state(st, log, level, skipped)
	local q = st.q
	if skipped[q] or ns.QuestDone(q) then return "done" end
	-- a spare quest not turned on (spareOn, above)
	if steps and steps.spare[q] and not spareOn[q] and not log[q] and not st.dungeon then return "skip" end
	-- a dungeon quest when you've said you don't do them (ns.GuideDungeonAsk; Settings > Dungeon quests), not one of a
	-- run you planned
	if not st.dungeon and ns.db and ns.db.settings.dungeonQuests == false and ns.DungeonOfQuest and ns.DungeonOfQuest(q)
		and not log[q] then
		return "skip"
	end
	local e = log[q]
	if st.k == "a" and startItem(q) then   -- (no giver: the step to get the item that starts it, or use it)
		if e then return "done" end
		local Q, lvl = ns.Quest(q), ns.QuestLevelOf(q)
		if startItemStep(st, e) and Q and lvl and not grey(lvl, level) and lvl <= level + RED_GAP
			and ns.QuestEligible(Q, level) then
			return "todo"
		end
		return "skip"
	end
	if st.k == "a" then
		if e then return "done" end
		local Q = ns.Quest(q)
		-- you're past it: the next in its chain is done or in your log (a breadcrumb to a quest you went straight to)
		if Q and Q.nxt and Q.nxt ~= q and (log[Q.nxt] or ns.QuestDone(Q.nxt)) then return "done" end
		local lvl = ns.QuestLevelOf(q)
		-- a class quest in a chain isn't too low: it leads to your abilities (a level 29 warrior can still start the
		-- chain to the Brutal Armor)
		-- (the completionist does even grey ones; so does a dungeon run you planned)
		local keep = (st.cls and (before[q] or (Q and Q.nxt and Q.nxt ~= q))) or completionist or st.dungeon
		-- (an event's quests are filed at 60 whatever they ask: the level you need is the game's, below)
		if lvl and ((grey(lvl, level) and not keep) or (not st.event and lvl > level + (st.cls and (level < CLASS_LOW_UNDER and CLASS_AHEAD_LOW or CLASS_AHEAD) or RED_GAP))) then return "skip" end
		if not (Q and ns.QuestEligible(Q, level)) then return "skip" end
		-- a group or elite quest when you play solo (Settings: Group quests off)
		if Q.grp and ns.db and ns.db.settings.groupQuests == false then return "skip" end
		-- (2026-11-23, the owner: "yes do all 4": asked once per group or elite quest, on all your characters)
		if Q.grp and ns.db and ns.db.groupChoice and ns.db.groupChoice[q] == "skip" then return "skip" end
		-- its giver didn't offer it to you when you talked to them (ns.GuideNotOffered): passed over until you've gained a
		-- level since (2026-11-23 in game: Pa'zula's A Pain in the Neck, an enchanters' quest, for a warlock)
		local no = ns.db and ns.db.notOffered and ns.db.notOffered[ns.PlayerName and ns.PlayerName() or "?"]
		if no and no[q] and level <= no[q] then return "skip" end
		-- the quest before it in its chain comes first while you have it or can take it (2026-11-17: the second part of
		-- A Humble Task was offered beside the first: the data lists no prerequisite); skip that one and this is offered.
		-- One of them done is enough (Call of Fire from any of four trainers)
		local prev = before[q]
		if type(prev) == "number" then prev = { prev } end
		for _, p in ipairs(prev or {}) do if ns.QuestDone(p) then prev = nil; break end end
		for _, p in ipairs(prev or {}) do
			if not skipped[p] then
				local P = ns.Quest(p)
				local pl = P and P.lvl
				if log[p] or (P and ns.QuestEligible(P, level)
					and not (pl and ((grey(pl, level) and not st.cls) or pl > level + RED_GAP))) then
					return "skip"
				end
			end
		end
		-- (its giver or objectives in a camp well over you: held till you're clear of it, heldAt above)
		if heldAt(st, level) then return "held" end
		return "todo"
	end
	if not e then
		-- (an item quest whose item its own objectives' mobs drop: ownDrop, above)
		if (st.k == "c" and ownDrop(q) and (st.dungeon or not forRun(q))) or startItemStep(st, e) then
			local Q, lvl = ns.Quest(q), ns.QuestLevelOf(q)
			if Q and lvl and not grey(lvl, level) and lvl <= level + RED_GAP and ns.QuestEligible(Q, level) then
				return heldAt(st, level) and "held" or "todo"
			end
		end
		return "skip"
	end
	local lvl = ns.QuestLevelOf(q)
	local low = lvl and grey(lvl, level)
	if st.k == "c" then
		if e.complete then return "done" end
		if not st.dungeon and forRun(q) then return "skip" end   -- (done in its dungeon's run: forRun above)
	elseif not ns.ReadyToHandIn(e) then   -- t: its objectives step comes first
		return "skip"
	end
	if low and not st.cls and not completionist then return "low" end
	-- (in your log, its objectives in a camp well over you: the rest first, back here when you're clear of it)
	if st.k == "c" and heldAt(st, level) then return "held" end
	return "todo"
end

-- the same quest from several givers: the one in your log, else none if one's done, else the nearest you can take
local function resolve(st, log, level, skipped, here, px, py)
	if not st.alts then return st end
	local function as(q) return { k = st.k, q = q, leg = st.leg, cls = st.cls, all = st.alts } end
	for _, a in ipairs(st.alts) do if log[a] then return as(a) end end
	for _, a in ipairs(st.alts) do if skipped[a] or ns.QuestDone(a) then return as(a) end end
	if st.k ~= "a" then return as(st.alts[1]) end
	local best, bd
	for _, a in ipairs(st.alts) do
		local Q = ns.Quest(a)
		if Q and ns.QuestEligible(Q, level) then
			local w = ns.GuideWhere({ k = "a", q = a })
			local d = (w and here and w.area == here and px) and ((w.x - px) ^ 2 + (w.y - py) ^ 2) or 1e9
			if not bd or d < bd then best, bd = a, d end
		end
	end
	return as(best or st.alts[1])
end

-- where a step happens: { area, x, y, who } (the nearest spawn on your map if there is one there)
local function nearest(x, myArea, px, py)
	local best, bd
	for area, pts in pairs(x and x.spawns or {}) do
		for i = 1, #pts, 2 do
			local d = (area == myArea and px) and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or (area == myArea and 0 or 1e9)
			if not bd or d < bd then best, bd = { area = area, x = pts[i], y = pts[i + 1] }, d end
		end
	end
	return best
end

local function myArea()
	local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
	if not mapID then return nil end
	parse()
	local area = areaOf(mapID)
	local pos = C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
	if pos then
		local x, y = pos:GetXY()
		return area, x * 100, y * 100
	end
	return area
end

-- the NPC (true) or object (false) that gives or takes a quest
-- (with myArea, several NPCs: the nearest one on your map, else the first. GuideWhere passes it for class quests, which
-- every trainer gives: 2026-11-28, the play-through, an Orc warrior in Razor Hill was sent to Thunder Bluff for Veteran
-- Uzzek, its first giver of four, with Tarshaw Jaggedscar 300 yards off, 12k yards there and on to the Barrens. For
-- every quest it moved the Human 0.2 h later to 60 and the Undead priest 0.1, the walks after taking other turns)
local function giver(group, myArea, px, py)
	if not group then return nil end
	local ids = group[1] or {}
	local best, bd
	if myArea and #ids > 1 then
		for _, id in ipairs(ids) do
			local n = ns.QNpc(id)
			local pts = n and (n.spawns or {})[myArea]
			for i = 1, pts and #pts or 0, 2 do
				local d = px and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or 0
				if not bd or d < bd then best, bd = n, d end
			end
		end
	end
	if best then return best, true end
	local n = ids[1] and ns.QNpc(ids[1])
	if n then return n, true end
	return group[2] and group[2][1] and ns.QObject(group[2][1]), false
end

-- 2026-11-22: where.npc = true when who is an NPC (the target button's /targetexact only finds units; it was shown for
-- objects, "the zeppelin to Undercity" and dungeon entrances too). Set here, by the grind and train steps, and travel.
-- the item a quest needs in your bags before its objective can be done, when you haven't got it (Q.need: 2026-11-27 in
-- game, the owner: "this quest says to go to the grave but I need Samuels remains first", Marla's Last Wish). Only while
-- an open objective isn't one of its own mobs or items (the one the item is for, "Samuel's Remains Buried"), and only an
-- item the data says where to get: { id, name, npcs, objects } or nil
local function needFirst(Q, entry)
	if not (Q and Q.need and entry and not entry.complete) then return nil end
	local names = {}
	for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do local n = ns.QNpc(nid); if n and n.name ~= "" then names[#names + 1] = n.name end end
	for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do local it = ns.QItem(iid); if it and it.name ~= "" then names[#names + 1] = it.name end end
	local other = false
	-- (2026-11-30, other languages: the objective's mob or item by ns.ObjectiveTargets, else by name. On a client not in
	-- English one neither can tell goes by the log's type, a kill or an item being one of its own, and with no type it
	-- counts as one of its own: "get X first" only when Goldfang can tell)
	local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, entry.objectives) or {}
	for i, o in ipairs(entry.objectives or {}) do
		if not o.done then
			local t = tg[i]
			local mine = t ~= nil and t.kind ~= "o"
			if not mine then
				for _, nm in ipairs(names) do if (o.text or ""):find(nm, 1, true) then mine = true; break end end
			end
			if not mine and not t and not ns.EnglishClient() then
				mine = o.type == nil or o.type == "monster" or o.type == "item"
			end
			if not mine then other = true; break end
		end
	end
	if not other then return nil end
	for _, iid in ipairs(Q.need) do
		local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(iid)) or (GetItemCount and GetItemCount(iid)) or 0
		local it = have == 0 and ns.QItem(iid)
		if it and it.name ~= "" and ((it.npcs and #it.npcs > 0) or (it.objects and #it.objects > 0)) then return it end
	end
end
ns.GuideNeedFirst = needFirst

-- an item in your bags that the hand-in needs used first, by its name (2026-11-29 in game, the owner, at Deathguard
-- Falgan for A Lesson in Divinity: "I thought an alliance player had killed him and was waiting for him to respawn,
-- but i needed to use the quest item": he lies dead until the Symbol of Life brings him back; the step only said
-- "Hand in"). Q.need's items with a use; the item button holds it (Buttons.lua)
local function useFirst(q)
	local Q = q and ns.Quest(q)
	for _, iid in ipairs(Q and Q.need or {}) do
		local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(iid)) or (GetItemCount and GetItemCount(iid)) or 0
		if have > 0 and GetItemSpell and GetItemSpell(iid) then
			local it = ns.QItem and ns.QItem(iid)
			local nm = (it and it.name ~= "" and it.name) or (GetItemInfo and GetItemInfo(iid)) or "the quest item"
			return nm
		end
	end
end
ns.GuideUseFirst = useFirst

-- "Loot Samuel's Remains first" (from a mob) or "Get ... first" (found in something)
local function needWords(it, where)
	return ((where and where.npc) and "Loot " or "Get ") .. it.name .. " first"
end

function ns.GuideWhere(st, entry)
	local Q = ns.Quest(st.q)
	if not Q then return nil end
	local area, px, py = myArea()
	local who, pt, npc
	-- (a quest an item starts, the item not in your bags yet: where it comes from, startItemStep)
	local si = startItemStep(st, entry)
	local getItem = si and not haveItem(si) and ns.QItem(si) or nil
	if getItem then getItem = { id = getItem.id, name = getItem.name, objects = getItem.objects } end   -- (its objects)
	if st.k == "a" and not getItem then
		who, npc = giver(Q.start, st.cls and area, px, py)
		pt = nearest(who, area, px, py)
	elseif st.k == "t" and not getItem then
		who, npc = giver(Q.finish, st.cls and area, px, py)
		pt = nearest(who, area, px, py)
	else
		-- the open objectives' mobs, objects, or what drops their items: the nearest of them
		-- (each open objective's mob, object or item: ns.ObjectiveTargets, by place in the log and by name; 2026-11-30, a
		-- German client's log never has the data's English names, and every objective but the first lost its target)
		local open, openKeys = {}, {}
		local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, entry and entry.objectives) or {}
		for i, o in ipairs(entry and entry.objectives or {}) do
			if not o.done then
				open[#open + 1] = o.text or ""
				if tg[i] then openKeys[tg[i].key] = true end
			end
		end
		-- (loose: no open objective names any of them, as when the game calls the item something else than the data:
		-- 2026-11-29 in game, Kolkar Leaders' "Kodobane's Head" is the data's "Barak's Head"; the step pointed at the giver)
		local loose = false
		local function wanted(key, name)
			if loose or #open == 0 then return true end
			if key and openKeys[key] then return true end
			if not name then return true end
			for _, t in ipairs(open) do if t:find(name, 1, true) then return true end end
			return false
		end
		-- (goal: which objective a candidate is for: a camp's target, below; gname: that objective's name, the mob, object
		-- or item, for pt.here)
		local cands, isNpc, goal, gname, buy = {}, {}, {}, {}, {}
		local function npcCand(n, g, nm) cands[#cands + 1] = n; isNpc[#cands] = true; goal[#cands] = g; gname[#cands] = nm end
		-- (an item it needs first that you haven't got: where to get it, and nothing else of it yet, needFirst)
		local need = getItem or needFirst(Q, entry)
		if need then
			for _, nid in ipairs(need.npcs or {}) do local n = ns.QNpc(nid); if n then npcCand(n, "i" .. need.id, need.name) end end
			for _, oid in ipairs(need.objects or {}) do local o = ns.QObject(oid); if o then cands[#cands + 1] = o; goal[#cands] = "i" .. need.id; gname[#cands] = need.name end end
		end
		for pass = 1, 2 do
		if pass == 2 then loose = #cands == 0 and #open > 0 end
		if #cands == 0 and (pass == 1 or loose) then
		for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do local n = ns.QNpc(nid); if n and wanted("n" .. nid, n.name) then npcCand(n, "n" .. nid, n.name) end end
		for _, oid in ipairs(Q.obj and Q.obj[2] or {}) do local o = ns.QObject(oid); if o then cands[#cands + 1] = o; goal[#cands] = "o" .. oid; gname[#cands] = o.name end end
		for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do
			local it = ns.QItem(iid)
			if it and wanted("i" .. iid, it.name) then
				for _, nid in ipairs(it.npcs or {}) do local n = ns.QNpc(nid); if n then npcCand(n, "i" .. iid, it.name) end end
				for _, oid in ipairs(it.objects or {}) do local o = ns.QObject(oid); if o then cands[#cands + 1] = o; goal[#cands] = "i" .. iid; gname[#cands] = it.name end end
				-- (one nothing drops: a vendor of your faction's that sells it, "Buy Coarse Thread": 2026-11-28 in game)
				if #(it.npcs or {}) == 0 and #(it.objects or {}) == 0 then
					local mine = UnitFactionGroup and UnitFactionGroup("player") == "Alliance" and "A" or "H"
					for _, nid in ipairs(it.vendors or {}) do
						local n = ns.QNpc(nid)
						if n and type(n.f) == "string" and n.f:find(mine, 1, true) then
							npcCand(n, "i" .. iid, it.name); buy[#cands] = it.name
						end
					end
				end
			end
		end
		end
		end
		local bd
		local seen = {}   -- (each candidate's place, how far, how many of it here: the camp's deepest target, below)
		for i, c in ipairs(cands) do
			-- where they mostly are (Paths.lua's spawn groups; Learn.lua's where you found them), else the nearest spawn
			local p
			local pts = ns.LearnedSpawns and ns.LearnedSpawns(c, area) or (c.spawns or {})[area]
			local grp = ns.SpawnGroup and area and ns.SpawnGroup(pts, px, py, area)
			if grp then
				-- (a group of mobs: watched, and set aside once worked out: ns.SpawnWatch)
				p = { area = area, x = grp.x, y = grp.y, group = true, ids = isNpc[i] and c.id and { [c.id] = true } or nil }
			else
				p = nearest(c, area, px, py)
			end
			if p then
				local d = (p.area == area and px) and ((p.x - px) ^ 2 + (p.y - py) ^ 2) or 1e9
				if not bd or d < bd then pt, who, bd, npc = p, c, d, isNpc[i]; if pt then pt.buy, pt.goal = buy[i], goal[i] end end
				seen[#seen + 1] = { p = p, c = c, d = d, npc = isNpc[i], n = math.floor(#(pts or {}) / 2), g = goal[i], nm = gname[i], i = i }
			end
		end
		-- a camp with a target of its own (a named mob, a few objects) among mobs all over it: the deepest target first,
		-- the others killed on the way (2026-11-24 in game, the owner: "the guide should route me to the most difficult of
		-- them or the deepest one so I can kill the mobs on the way but yours is having me kill the mobs as the prio":
		-- Lieutenant Benedict in Tiragarde Keep, the sailors and marines on the way in)
		-- (counted per objective: an item that drops from many mobs isn't a target because one of them is rare; 2026-11-24,
		-- the play-through: A Solvent Spirit's eyes went 1,840 yards north to a Corrupted Surf Crawler's two spots)
		local spots = {}
		for _, s in ipairs(seen) do spots[s.g or s] = (spots[s.g or s] or 0) + s.n end
		-- not one of a few spawns when plenty of others drop the same thing (2026-11-29 in game: Centaur Bracers drop from
		-- every Kolkar, and Warlord Krom'zar, an event's boss with one spot by Regthar Deathgate, was the nearest)
		if who then
			local rare = function(s) return s.g and s.n <= CAMP_TARGET and spots[s.g] - s.n >= CAMP_SPREAD end
			local cur
			for _, s in ipairs(seen) do if s.c == who and s.p == pt then cur = s; break end end
			if cur and rare(cur) then
				local alt
				for _, s in ipairs(seen) do if not rare(s) and (not alt or s.d < alt.d) then alt = s end end
				if alt then pt, who, bd, npc = alt.p, alt.c, alt.d, alt.npc; pt.buy, pt.goal = buy[alt.i], alt.g end
			end
		end
		local spot, via = nil, {}
		for _, s in ipairs(seen) do
			if spots[s.g or s] >= CAMP_SPREAD then
				for _, o in ipairs(seen) do
					if (o.g or o) ~= (s.g or s) and spots[o.g or o] <= CAMP_TARGET and o.p.area == s.p.area
						and (o.p.x - s.p.x) ^ 2 + (o.p.y - s.p.y) ^ 2 <= CAMP_PCT ^ 2 then
						if not spot or o.d > spot.d then spot = o end
						via[#via + 1] = s.c.name
						break
					end
				end
			end
		end
		if spot then
			pt, who, npc = spot.p, spot.c, spot.npc
			pt.deep, pt.via, pt.goal = true, #via > 0 and via or nil, spot.g
		end
		-- (how many spawns its objective has here, for a camp across quests: ns.GuideGroupText, 2026-12-01)
		if pt and who then
			for _, s in ipairs(seen) do
				if s.c == who then pt.spread = spots[s.g or s]; break end
			end
		end
		-- the objectives done here: those whose mobs, objects or items are near the spot (ns.GuideOpenObjectives), by
		-- name (here) and by which objective each is for (hereKeys: a log in another language, 2026-11-30)
		if pt then
			local here, keys = {}, {}
			for _, s in ipairs(seen) do
				if s.p.area == pt.area and (s.p.x - pt.x) ^ 2 + (s.p.y - pt.y) ^ 2 <= OBJ_HERE ^ 2 then
					if s.nm and s.nm ~= "" then here[s.nm] = true end
					if s.g then keys[s.g] = true end
				end
			end
			pt.here, pt.hereKeys = here, keys
		end
		-- objectives nowhere in the data (a mob you summon: The Binding's voidwalker, at the circle by its giver; 2026-11-24
		-- in game, the owner: "the next warlock quest is right where the hand in is"): where it's handed in, else given
		if not pt then
			for _, g in ipairs({ Q.finish, Q.start }) do
				local w, isn = giver(g)
				local p = nearest(w, area, px, py)
				if p then pt, who, npc = p, w, isn; p.near = true; break end
			end
		end
		if pt then pt.objective = true end   -- (Arrow.lua: no "You're here" for it indoors)
	end
	-- (whoId: the NPC's id, for its name in the client's language on the target button: ns.NpcTargetName, 2026-11-30)
	if pt then pt.who, pt.npc, pt.whoId = who and who.name, (who and npc) or nil, (who and npc and who.id) or nil end
	-- an NPC that walks a path (2026-11-23 in game: Lar Prowltusk walks up and down by Sen'jin; the arrow pointed at
	-- the one spot the data has; the owner: "your wording needs to tell the user to look for the npc on the path"): the
	-- arrow points at the nearest point of the path, and says so (pt.walks: Arrow.lua, the Next box)
	-- 2026-11-27 (the owner, Deathguard Bartholomew by Brill): the route itself goes with the step (pt.route), so the
	-- arrow can go along it as you near it (Arrow.lua's ns.RouteAim) and the map can draw it (Pins.lua); a route that
	-- goes round (ns.PathLoops) closes back on its first point
	local path = pt and npc and who and who.path and who.path[pt.area]
	if path and #path >= 4 then
		local loops = ns.PathLoops and ns.PathLoops(path)
		local bx, by, bd = path[1], path[2], nil
		local qx, qy = px or path[1], py or path[2]
		local n = #path
		for i = 1, (loops and n - 1 or n - 3), 2 do
			local ax, ay, cx, cy = path[i], path[i + 1], path[(i + 1) % n + 1], path[(i + 2) % n + 1]
			local dx, dy = cx - ax, cy - ay
			local len = dx * dx + dy * dy
			local t = len > 0 and math.max(0, math.min(1, ((qx - ax) * dx + (qy - ay) * dy) / len)) or 0
			local x, y = ax + t * dx, ay + t * dy
			local d = (x - qx) ^ 2 + (y - qy) ^ 2
			if not bd or d < bd then bx, by, bd = x, y, d end
		end
		if area ~= pt.area or not px then bx, by = pt.x, pt.y end   -- (another map: its spot, until you're there)
		pt.x, pt.y, pt.walks = bx, by, true
		pt.route = { area = pt.area, pts = path, loops = loops or nil }
	end
	-- downstairs or upstairs from the ground round it (2026-11-27 in game, the owner couldn't find the Captured Scarlet
	-- Zealot: he's in the Brill inn's cellar): Arrow.lua and the Next box say so
	if pt and who and who.floor then pt.floor = who.floor end
	-- (inside a dungeon, the spot its entrance: which dungeon, for "Ilsa (inside Alcaz Prison)", 2026-12-02)
	if pt and who and who.floor == "i" then pt.dungeon = ns.ZoneName and ns.ZoneName(who.zone) or nil end
	-- found indoors (Learn.lua): the arrow and the map's line go by its way in (2026-11-22, the owner: quest givers inside
	-- buildings, the arrow should go to the door first)
	-- (2026-11-22 review: the place you found it indoors, the newest of the places kept, not just a spawn: an object in
	-- several places is indoors only at the one you found indoors)
	local at = pt and who and who.inside and who.insideAt
	if at and at[1] == pt.area and (at[2] - pt.x) ^ 2 + (at[3] - pt.y) ^ 2 <= 4 then pt.inside = true end
	-- found outdoors there: not indoors, whatever you've walked into nearby (2026-11-25, the owner: "510 yd the way in ·
	-- Gazrog", who stands outside the Crossroads inn, the inn you'd been in within the grid's reach of his spot)
	local out = pt and who and who.outsideAt
	if out and out[1] == pt.area and (out[2] - pt.x) ^ 2 + (out[3] - pt.y) ^ 2 <= 4 then pt.outside = true end
	return pt
end

-- where a step's objectives are, every spawn (the map shades them): { {area, x, y}, ... }; none for accept/hand-in
function ns.GuideAreas(step)
	local out = {}
	if not step or not step.st or step.st.k ~= "c" then return out end
	for _, q in ipairs(step.quests or { step.st.q }) do
		local Q = ns.Quest(q)
		local things = {}
		for _, nid in ipairs(Q and Q.obj and Q.obj[1] or {}) do things[#things + 1] = ns.QNpc(nid) end
		for _, oid in ipairs(Q and Q.obj and Q.obj[2] or {}) do things[#things + 1] = ns.QObject(oid) end
		for _, iid in ipairs(Q and Q.obj and Q.obj[3] or {}) do
			local it = ns.QItem(iid)
			for k, nid in ipairs(it and it.npcs or {}) do if k <= 3 then things[#things + 1] = ns.QNpc(nid) end end
			for k, oid in ipairs(it and it.objects or {}) do if k <= 2 then things[#things + 1] = ns.QObject(oid) end end
		end
		for _, t in ipairs(things) do
			for area, pts in pairs(t and t.spawns or {}) do
				for i = 1, #pts - 1, 2 do out[#out + 1] = { area = area, x = pts[i], y = pts[i + 1] } end
			end
		end
	end
	return out
end

-- a quest in a chain of quests of the same name: which part it is, or nil (2026-11-25 review, the play-through: "Accept
-- Sarkoth" twice in a row, "Accept Taming the Beast" three times, "Threat from Below" three times read as the guide stuck
-- on one step). By the chain the guide has (before) and the data's next in chain
local function chainPart(Q)
	if not (Q and Q.name and Q.id) then return nil end
	local c = partCache[Q.id]
	if c ~= nil then return c or nil end
	parse()
	local n, p, seen = 1, Q.id, { [Q.id] = true }
	while true do
		local b = before[p]
		local prev
		for _, x in ipairs(type(b) == "table" and b or { b }) do
			local X = ns.Quest(x)
			if X and X.name == Q.name then prev = x; break end
		end
		if not prev or seen[prev] then break end
		seen[prev], n, p = true, n + 1, prev
	end
	local N = Q.nxt and Q.nxt ~= Q.id and ns.Quest(Q.nxt)
	c = (n > 1 or (N and N.name == Q.name)) and n or false
	partCache[Q.id] = c
	return c or nil
end

-- a name's words for "is the quest's name news next to its objective": lower case, no 's or plural s, 4 letters or more
local function nameWords(s)
	local t = {}
	for w in tostring(s or ""):lower():gmatch("[%a']+") do
		w = w:gsub("'s$", ""):gsub("s$", "")
		if #w > 3 then t[w] = true end
	end
	return t
end

-- an objective as an instruction (2026-11-25 review: the quest log's words were shown, "Thazz'ril's Pick: Thazz'ril's
-- Pick: 0/1", "Vile Familiars: Vile Familiar Head: 0/6", no verb and the name twice): "Kill 10 Mottled Boar · 0/10",
-- "Loot 6 Vile Familiar Head · 2/6", "Use Sacred Fire". The verb from what the data says the objective is: its NPCs are
-- killed, its objects used, its items looted (a drop) or collected (from an object). label: the quest's name, added
-- when it says something the objective doesn't; countSep: what goes before "2/6" (" · ", or " " in a step of several)
-- target: the objective's mob, object or item when Goldfang can tell (ns.ObjectiveTargets), which says the verb on a
-- client in another language, where the names don't match the data's (2026-11-30)
local function objectiveWords(Q, text, label, countSep, short, target)
	if not text or text == "" then return nil end
	local what, have, need = text:match("^%s*(.-)%s*:%s*(%d+)%s*/%s*(%d+)%s*$")
	if not what then   -- (Forever puts the count first, "0/8 Razormane Water Seeker slain": 2026-11-25 in game it read
		-- "Kill 0/8 Razormane Water Seeker slain")
		have, need, what = text:match("^%s*(%d+)%s*/%s*(%d+)%s+(.-)%s*$")
	end
	local verb
	if what then
		-- (the game's own word for "slain" in another language: "Ebenenschreiter getötet: 2/6", ns.KilledName)
		local mob = what:match("^(.-) slain$") or (ns.KilledName and ns.KilledName(text))
		if mob then what, verb = mob, "Kill" end
	else
		what = text   -- (no count: the game's own words, often an instruction already)
	end
	if not verb and target then
		verb = (target.kind == "n" and "Kill") or (target.kind == "o" and "Use") or (target.drop and "Loot") or "Collect"
	end
	if not verb and Q and Q.obj then
		-- (the name as it is first, then a name inside the text: "Vile Familiar Head" is the item, not the Vile Familiar)
		for pass = 1, 2 do
			local function named(n)
				return n and n ~= "" and (n == what or (pass == 2 and what:find(n, 1, true) ~= nil))
			end
			for _, iid in ipairs(Q.obj[3] or {}) do
				local it = ns.QItem(iid)
				if it and named(it.name) then
					verb = (it.npcs and #it.npcs > 0) and "Loot" or "Collect"
					break
				end
			end
			if not verb then
				for _, nid in ipairs(Q.obj[1] or {}) do
					local n = ns.QNpc(nid)
					if n and named(n.name) then verb = "Kill"; break end
				end
			end
			if not verb then
				for _, oid in ipairs(Q.obj[2] or {}) do
					local o = ns.QObject(oid)
					if o and named(o.name) then verb = "Use"; break end
				end
			end
			if verb then break end
		end
	end
	need = tonumber(need)
	-- (short: several objectives in a row, "Kill Razormane Hunter 0/3", the count says how many)
	local words = verb and (verb .. " " .. ((need and need > 1 and not (short and have)) and (need .. " ") or "") .. what) or what
	if label and label ~= "" then
		local mine, news = nameWords(what), true
		for w in pairs(nameWords(label)) do if mine[w] then news = false; break end end
		if news then words = words .. " (" .. label .. ")" end
	end
	return words, (have and need) and string.format("%s%s/%d", countSep or " · ", have, need) or ""
end
ns.GuideObjectiveWords = function(Q, text, label, entry)   -- (the dungeon run's steps; tests)
	local tmap = entry and ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, entry) or {}
	local w, n = objectiveWords(Q, text, label, nil, nil, text and tmap[text])
	return w and (w .. n) or nil
end

-- each objective as an instruction with its count, joined: "Kill Razormane Water Seeker 1/8 · Kill Razormane Hunter 0/3",
-- and the same as a list, one a line (the Next box's step: stepLines below). tmap: { [text] = target }
local function objectivesWords(Q, opens, tmap)
	local parts = {}
	for _, o in ipairs(opens) do
		local w, c = objectiveWords(Q, o, nil, " ", true, tmap and tmap[o])
		if w then parts[#parts + 1] = w .. c end
	end
	return #parts > 0 and table.concat(parts, " · ") or nil, parts
end

-- a step of several objectives on the Next box: one a line, in the step's order (the first is the one it goes for),
-- at most STEP_LINES lines, the last "+N more" past that (2026-11-27, the owner, from a screenshot: "Loot Kreenig
-- Snarlsnout's Tusk 0/1 · Kill Razormane Geomancer 0/8 · K..." was cut off after two lines, the third objective lost).
-- The step's title stays the one line, " · " between them, for chat, the map, the hover and your group
local STEP_LINES = 4
local function stepLines(parts, tags)
	if #parts < 2 then return nil end
	local out = {}
	local keep = #parts > STEP_LINES and STEP_LINES - 1 or #parts
	for i = 1, keep do out[i] = parts[i] end
	if keep < #parts then out[#out + 1] = string.format("+%d more", #parts - keep) end
	if tags and tags ~= "" then out[keep] = out[keep] .. tags end
	return out
end
ns.GuideStepLines = stepLines   -- (tests)

-- the step's words: title and a line under it
-- a quest an item starts, on its first step (startItemStep): "Get Chen's Empty Keg (it starts Chen's Empty Keg)" where it
-- comes from, "Kill X for ..." from a mob, or "Use ...: it starts ..." once it's in your bags (the item button holds it)
local function startItemWords(si, where, qname, tags, place)
	local it = ns.QItem(si)
	local iname = it and it.name ~= "" and it.name or "the quest item"
	if haveItem(si) then
		return "Use " .. iname .. ": it starts " .. qname .. tags, "in your bags (it's on your item button)", where
	end
	local title = ((where and where.npc and where.who) and ("Kill " .. where.who .. " for " .. iname) or ("Get " .. iname))
		.. " (it starts " .. qname .. ")" .. tags
	return title, ((where and where.who) or "") .. (place and (" · " .. place) or ""), where
end

function ns.GuideText(st, entry)
	local Q = ns.Quest(st.q)
	local name = Q and Q.name or ("quest " .. st.q)
	local part = st.k ~= "c" and chainPart(Q)
	if part then name = name .. string.format(" (part %d)", part) end
	local tags = ""
	if Q and Q.grp and st.k ~= "t" then   -- (a group or elite quest: you may want company)
		tags = tags .. (Q.grp > 2 and string.format(" (group of %d)", Q.grp) or " (group quest)")
	end
	if Q and Q.timer and st.k ~= "t" then   -- (a timed quest: the route does it at once; 2026-11-23)
		tags = tags .. string.format(" (timed: %d min)", Q.timer)
	end
	if Q and Q.escort and st.k ~= "t" then   -- (an escort: started at its own step, stay with them; 2026-11-23)
		tags = tags .. " (escort)"
	end
	local label = Q and Q.name
	name = name .. tags
	local where = ns.GuideWhere(st, entry)
	local place = where and (ns.ZoneName(where.area) or "") ~= "" and string.format("%s %.1f, %.1f", ns.ZoneName(where.area), where.x, where.y) or nil
	if st.k == "a" then
		local si = startItemStep(st, entry)
		if si then return startItemWords(si, where, label or name, tags, place) end
		-- taken now for later: where it's done, and whether it may be too hard for you yet (2026-11-23, the owner: "give
		-- suggestion where they may be too hard")
		local S = parse()
		if S.later[st.q] or st.forLater then   -- (st.forLater: a later round's, picked up on a town visit, Visit.lua)
			local zone = S.doneIn[st.q] and ns.ZoneName(S.doneIn[st.q])
			local level = UnitLevel and UnitLevel("player") or 1
			local hard = Q and Q.grp and "a group quest: bring help or leave it"
				or (Q and Q.lvl and Q.lvl >= level + 5 and string.format("level %d: may be too hard for now", Q.lvl)) or nil
			return "Accept " .. name .. " (for later)", (where and where.who and ("from " .. where.who) or "")
				.. (zone and (" · do it in " .. zone) or "") .. (hard and (" · " .. hard) or ""), where
		end
		return "Accept " .. name, (where and where.who and ("from " .. where.who) or "") .. (place and (" · " .. place) or ""), where
	elseif st.k == "t" then
		local si = startItemStep(st, entry)
		if si then return startItemWords(si, where, label or name, tags, place) end
		local use = useFirst(st.q)
		if use then
			return string.format("Use %s on %s, then hand in %s", use, where and where.who or "them", name),
				"the item first (it's on your item button)" .. (place and (" · " .. place) or ""), where
		end
		return "Hand in " .. name, (where and where.who and ("to " .. where.who) or "") .. (place and (" · " .. place) or ""), where
	end
	local opens = ns.GuideOpenObjectives(entry, where)
	-- (objectives well over you: say so, 2026-11-23)
	local level = UnitLevel and UnitLevel("player") or 1
	local hard = Q and Q.lvl and not Q.grp and Q.lvl >= level + 3 and string.format(" · level %d: may be hard", Q.lvl) or ""
	-- (verb first, the count last: objectiveWords above; no objective to go by, the quest)
	local tmap = ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, entry) or {}
	local words, count = objectiveWords(Q, opens[1], label, nil, nil, opens[1] and tmap[opens[1]])
	local title = words and (words .. tags .. count) or ("Do " .. name)
	local whom = where and where.who or ""
	local lines   -- (several: one a line on the Next box, stepLines)
	if #opens > 1 then   -- (several here: each with its count, the quest's name under them in place of one mob's)
		local joined, parts = objectivesWords(Q, opens, tmap)
		if joined then
			title = joined .. tags
			lines = stepLines(parts, tags)
		end
		whom = label or name
	end
	local need = needFirst(Q, entry)
	if need then   -- (an item it needs first: that, from where it comes)
		title, lines, whom = needWords(need, where) .. tags, nil, (where and where.who or "") .. " · for " .. (label or name)
	elseif where and where.buy then   -- (an item a vendor sells and nothing drops: buy it)
		title, lines, whom = "Buy " .. where.buy .. tags, nil, (where.who or "a vendor") .. " · for " .. (label or name)
	end
	local item = not entry and ownDrop(st.q)
	if item then   -- (not in your log yet: what drops the item that starts it, ownDrop)
		local it = ns.QItem(item)
		title = (where and where.npc and where.who and ("Kill " .. where.who) or ("Do " .. name)) .. " for "
			.. (it and it.name ~= "" and it.name or "the item") .. " (it starts " .. (label or name) .. ")" .. tags
		lines = nil
	end
	local si = not item and startItemStep(st, entry)
	if si then return startItemWords(si, where, label or name, tags, place) end
	return title, whom .. (place and (" · " .. place) or "") .. hard
		.. ns.GuideOnTheWay(where), where, lines
end

-- the objective a step is for: the camp's deepest target's when it's gone for first, else the first not done; and
-- true when it's the deepest target's. That one by name, or by which objective the target is for (where.goal and
-- ns.ObjectiveTargets: a log in another language, 2026-11-30)
local function targetsOf(entry)
	local Q = entry and entry.id and ns.Quest(entry.id)
	return (Q and ns.ObjectiveTargets) and ns.ObjectiveTargets(Q, entry.objectives) or {}
end
function ns.GuideOpenObjective(entry, where)
	local first
	local tg = (where and where.deep and where.goal) and targetsOf(entry) or {}
	for i, o in ipairs(entry and entry.objectives or {}) do
		if not o.done then
			first = first or o.text
			if where and where.deep and o.text and ((where.who and o.text:find(where.who, 1, true))
				or (tg[i] and tg[i].key == where.goal)) then
				return o.text, true
			end
		end
	end
	return first, false
end

-- every open objective done at the step's spot: the one it goes for first (above), then the others whose mobs, objects
-- or items are there too (where.here by name, where.hereKeys by target), in the quest log's order. Objectives
-- somewhere else wait for the arrow to get there
function ns.GuideOpenObjectives(entry, where)
	local first = ns.GuideOpenObjective(entry, where)
	local out = { first }
	if not first then return out end
	local keys = where and where.hereKeys
	local tg = keys and targetsOf(entry) or {}
	for i, o in ipairs(entry and entry.objectives or {}) do
		if not o.done and o.text and o.text ~= first then
			local here = tg[i] and keys[tg[i].key]
			if not here then
				for nm in pairs(where and where.here or {}) do
					if o.text:find(nm, 1, true) then here = true; break end
				end
			end
			if here then out[#out + 1] = o.text end
		end
	end
	return out
end

-- " · on the way: <mobs>" for a camp's deepest target (GuideWhere's via), else ""
function ns.GuideOnTheWay(where)
	if not (where and where.via) then return "" end
	local seen, names = {}, {}
	for _, n in ipairs(where.via) do if not seen[n] then seen[n] = true; names[#names + 1] = n end end
	return " · on the way: " .. table.concat(names, ", ")
end

-- one step for objectives in one spot: each quest's next objective, where the nearest of them is
function ns.GuideGroupText(group, log)
	local area, px, py = myArea()
	-- (each quest's objective as an instruction with its count, "Kill Lieutenant Benedict 0/1 · Loot 8 Canvas Scraps 0/8",
	-- the quests' names under it: 2026-11-25 review, it was the log's "Lieutenant Benedict slain: 0/1 · Canvas Scraps: 0/8")
	local parts, each, names, best, bd = {}, {}, {}, nil, nil   -- (each: a quest's objectives, a list, for the lines)
	local ws = {}   -- (each quest's place: a camp across quests, below)
	for _, t in ipairs(group) do
		local entry = log[t.st.q]
		local Q = ns.Quest(t.st.q)
		local w = t.where or ns.GuideWhere(t.st, entry)
		local words, list = objectivesWords(Q, ns.GuideOpenObjectives(entry, w), ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, entry))
		local need = needFirst(Q, entry)
		if need then words = needWords(need, w); list = { words } end   -- (the item it needs first)
		parts[#parts + 1] = words or ("Do " .. ((Q and Q.name) or ("quest " .. t.st.q)))
		each[#each + 1] = words and list or { parts[#parts] }
		names[#names + 1] = Q and Q.name or ("quest " .. t.st.q)
		if w then
			-- (the nearest, but a camp's deepest target before anything: the rest are on the way to it)
			local dd = (w.area == area and px) and ((w.x - px) ^ 2 + (w.y - py) ^ 2) or 1e9
			if w.deep then dd = -1 / (dd + 1) end
			-- (a quest whose objectives aren't in the data points at its giver, w.near: only when none of the others
			-- has a place; 2026-11-29 in game, Regthar Deathgate 12 yd off beat the centaurs for Centaur Bracers)
			if w.near then dd = dd + 1e10 end
			if not bd or dd < bd then best, bd = w, dd end
			ws[#ws + 1] = w
		end
	end
	-- a camp across quests (2026-12-01 in game, the owner at Chief Sharptusk Thornmantle: "point to the chief and then
	-- kill the mobs as side quests ... kill that dude and then clean up any mobs on my way out"): one quest's target has
	-- a spawn or two, another's mobs are all round it. The rule in GuideWhere only saw one quest's objectives, so the
	-- step went to the nearest boar. The target first, the others on the way
	if best and not best.deep then
		local target, via
		for _, w in ipairs(ws) do
			if w.spread and w.spread <= CAMP_TARGET then
				local on = {}
				for _, o in ipairs(ws) do
					if o ~= w and o.spread and o.spread >= CAMP_SPREAD and o.area == w.area and o.who
						and (o.x - w.x) ^ 2 + (o.y - w.y) ^ 2 <= CAMP_PCT ^ 2 then
						on[#on + 1] = o.who
					end
				end
				if #on > 0 and (not target or ((w.x - (px or 0)) ^ 2 + (w.y - (py or 0)) ^ 2) > ((target.x - (px or 0)) ^ 2 + (target.y - (py or 0)) ^ 2)) then
					target, via = w, on
				end
			end
		end
		if target then
			best = {}
			for k, v in pairs(target) do best[k] = v end
			best.deep, best.via = true, via
		end
	end
	if best and best.deep then   -- (its objective first)
		for i, t in ipairs(group) do
			local o, isDeep = ns.GuideOpenObjective(log[t.st.q], best)   -- (by name or by target: 2026-11-30)
			if o and isDeep and i > 1 then
				table.insert(parts, 1, table.remove(parts, i))
				table.insert(each, 1, table.remove(each, i))
				break
			end
		end
	end
	local flat = {}   -- (every objective, one a line, in the same order)
	for _, l in ipairs(each) do for _, x in ipairs(l) do flat[#flat + 1] = x end end
	local place = best and (ns.ZoneName(best.area) or "") ~= "" and string.format("%s %.1f, %.1f", ns.ZoneName(best.area), best.x, best.y) or nil
	return table.concat(parts, " · "), table.concat(names, ", ") .. (place and (" · " .. place) or "") .. ns.GuideOnTheWay(best), best,
		stepLines(flat)
end

-- accepts and hand-ins at one NPC as one step (2026-11-25, the owner, "1/2/3/4/6 are good to go", approving "Group
-- accepts and hand-ins at one NPC into a single step ('Accept 3 quests from Gadrin')"): the route's next steps, one after
-- another, that are accepts or hand-ins at the same NPC (or object) go as one stop; hand-ins first, then accepts (as the
-- game has it: a hand-in can open the next part of its chain), and a next part that NPC gives and the route takes there
-- goes in too. Each finishes on its own as the game says; the step is there until they're all done. Not class quests
-- (they have their own place in the route), nor the travel, item and other steps of their own (t.special)

-- who gives (a) or takes (t) a quest: "n<npc>" or "o<object>", the one the step's where goes by (giver, above), or nil
local function talkKey(k, q)
	local Q = ns.Quest(q)
	local g = Q and ((k == "a" and Q.start) or (k == "t" and Q.finish))
	if not g then return nil end
	local n = g[1] and g[1][1]
	if n and ns.QNpc(n) then return "n" .. n end
	local o = g[2] and g[2][1]
	return (o and ns.QObject(o)) and ("o" .. o) or nil
end

local function talkable(t)
	return t and not t.special and t.key ~= "class" and t.st and not t.st.cls and not t.st.grp
		and (t.st.k == "a" or t.st.k == "t") and t.st.q and t.st.q > 0
		-- (not a step for the item that starts a quest: it goes where the item is, not to the hand-in's NPC; 2026-12-01,
		-- the play-through: Cortello's Riddle's went as a stop at its hand-in in the Swamp of Sorrows while the item was
		-- in Stranglethorn, and the guide flew between the two for ever)
		and not startItemStep(t.st, ns.QuestInLog and ns.QuestInLog(t.st.q))
end

-- the steps of order from at on that go as one stop with order[at] (talkGroup); { order[at] } if it's on its own.
-- The next part of a chain a hand-in opens there: its accept as the route has it, if the route takes it in this zone and
-- it's yours once that hand-in's done (the quest data's "next in chain")
local function talkGroup(order, at, log, level, skipped, listed)
	local t = order[at]
	local key = talkable(t) and talkKey(t.st.k, t.st.q)
	if not key then return { t, took = 1 } end
	local group, seen = { t }, { [t.st.k .. t.st.q] = true }
	local j = at + 1
	while talkable(order[j]) and talkKey(order[j].st.k, order[j].st.q) == key do
		local u = order[j]
		if not seen[u.st.k .. u.st.q] then seen[u.st.k .. u.st.q] = true; group[#group + 1] = u end
		j = j + 1
	end
	local took = j - at
	local ins, outs = {}, {}
	for _, g in ipairs(group) do if g.st.k == "t" then ins[#ins + 1] = g else outs[#outs + 1] = g end end
	-- (the hand-ins in the route's order: the ones ready nearby come sorted by how far, all as far, and their names
	-- shouldn't change places as you walk up)
	table.sort(ins, function(a, b)
		if (a.i or 0) ~= (b.i or 0) then return (a.i or 0) < (b.i or 0) end
		return a.st.q < b.st.q
	end)
	local S = parse()
	local opened = {}
	for _, h in ipairs(ins) do
		local H = ns.Quest(h.st.q)
		local x = H and H.nxt and H.nxt ~= H.id and H.nxt
		local i = x and S.acceptAt[x]
		if i and not seen["a" .. x] and not listed[x] and not log[x] and not skipped[x] and not ns.QuestDone(x)
			and talkKey("a", x) == key then
			local leg = math.floor(S.kq[i] % 8192 / 4)
			local where = ns.GuideWhere({ k = "a", q = x })
			if not legClass[leg] and not (legRace[leg] and ns.RaceIn and not ns.RaceIn(legRace[leg]))
				and where and legArea[leg] == where.area then
				local st = { k = "a", q = x, leg = leg }
				-- (yours once the hand-in's done: what the game says of it as if it were)
				local real, done = ns.QuestDone, h.st.q
				ns.QuestDone = function(q) return q == done or real(q) end
				local ok, s = pcall(state, st, log, level, skipped)
				ns.QuestDone = real
				if ok and s == "todo" then
					seen["a" .. x] = true
					opened[#opened + 1] = { st = st, i = i, key = t.key, where = where, opened = h.st.q }
				end
			end
		end
	end
	if #group + #opened == 1 then group.took = took; return group end
	local out = { took = took }   -- (took: how many of order it went over; the opened accepts aren't in it)
	for _, g in ipairs(ins) do out[#out + 1] = g end
	for _, g in ipairs(outs) do out[#out + 1] = g end
	for _, g in ipairs(opened) do out[#out + 1] = g end
	return out
end

-- a stop's words: "Accept 3 quests from Gadrin", "Hand in 2 quests to Gadrin", "Hand in 2 and accept 3 at Gadrin"; the
-- quests' names under it, hand-ins first, then where
function ns.GuideTalkText(group, log)
	local ins, outs, where = {}, {}, nil
	local S = parse()
	for _, g in ipairs(group) do
		local Q = ns.Quest(g.st.q)
		local name = Q and Q.name or ("quest " .. g.st.q)
		local part = chainPart(Q)
		if part then name = name .. string.format(" (part %d)", part) end
		if g.st.k == "a" and Q and Q.grp then name = name .. " (group quest)" end
		if g.st.k == "a" and (S.later[g.st.q] or g.st.forLater) then name = name .. " (for later)" end
		if g.st.k == "t" then ins[#ins + 1] = name else outs[#outs + 1] = name end
		where = where or g.where or ns.GuideWhere(g.st, log[g.st.q])
	end
	local who = where and where.who or "the quest giver"
	local use
	for _, g in ipairs(group) do if g.st.k == "t" then use = use or useFirst(g.st.q) end end
	local title
	if #ins == 0 then
		title = string.format("Accept %d quests from %s", #outs, who)
	elseif #outs == 0 then
		title = string.format("Hand in %d quests to %s", #ins, who)
	else
		title = string.format("Hand in %d and accept %d at %s", #ins, #outs, who)
	end
	if use then title = string.format("Use %s on %s, then %s", use, who, title:sub(1, 1):lower() .. title:sub(2)) end
	-- (TALK_NAMES of them, then "+N more": 2026-11-27, every text of a play-through: "Accept 14 quests from Field
	-- Captain Arunnel" had all 14 names under it, ~690 characters)
	local function list(t)
		if #t <= TALK_NAMES + 1 then return table.concat(t, ", ") end
		return table.concat(t, ", ", 1, TALK_NAMES) .. string.format(" +%d more", #t - TALK_NAMES)
	end
	local names = (#ins > 0 and #outs > 0) and ("hand in " .. list(ins) .. " · accept " .. list(outs))
		or list(#ins > 0 and ins or outs)
	local place = where and (ns.ZoneName(where.area) or "") ~= "" and string.format("%s %.1f, %.1f", ns.ZoneName(where.area), where.x, where.y) or nil
	return title, names .. (place and (" · " .. place) or ""), where
end

-- re-planned from where you are (2026-11-23, the owner: "does it dynamically define the guide as we do the next step?",
-- then "yes do all of it"): the zone's next objective steps, up to REPLAN_MAX of them and up to its next accept or
-- hand-in, go in the order that's the shortest walk from you through them all and on to that next step, by the walking
-- cost (Paths.lua: over water you've swum in, slower). The route's own order stands until another is REPLAN_GAIN
-- shorter, and once changed the new order stands the same way (no flip-flopping as you move). Not for a timed quest or
-- an escort, nor objectives off the map you're on. The steps moved are marked (t.replanned) for the Next box
local REPLAN_MAX, REPLAN_GAIN = 6, 0.9
local lastPlan   -- the step keys (route index) in the order last chosen
local function permute(n, f)   -- f(perm) for each order of 1..n (Heap's algorithm)
	local a, c = {}, {}
	for i = 1, n do a[i], c[i] = i, 1 end
	f(a)
	local i = 1
	while i <= n do
		if c[i] < i then
			local j = (i % 2 == 1) and 1 or c[i]
			a[j], a[i] = a[i], a[j]
			f(a)
			c[i] = c[i] + 1
			i = 1
		else
			c[i] = 1
			i = i + 1
		end
	end
end
local function replan(order, chosen, here, px, py, log)
	if not (chosen and here and px and chosen.area == here) then return end
	local s
	for i, t in ipairs(order) do if t.key == chosen.key and not t.special then s = i; break end end
	if not s then return end
	local mapID = ns.qdb and ns.qdb.maps and ns.qdb.maps[here]
	local units, at = {}, s
	-- (not a step done as you go: it stays last in the zone, t.spread)
	while order[at] and order[at].key == chosen.key and order[at].st.k == "c" and not order[at].special and not order[at].spread
		and #units < REPLAN_MAX do
		local t = order[at]
		local u = { t }
		while t.st.grp and order[at + #u] and order[at + #u].st.grp == t.st.grp do u[#u + 1] = order[at + #u] end
		at = at + #u
		local best, bd
		for _, m in ipairs(u) do
			local Q = ns.Quest(m.st.q)
			if Q and (Q.timer or Q.escort) then return end   -- (the clock's running: the route's order)
			local _, _, w = ns.GuideText(m.st, log[m.st.q])
			w = m.where or w
			if w and w.area == here then
				local d = (w.x - px) ^ 2 + (w.y - py) ^ 2
				if not bd or d < bd then best, bd = w, d end
			end
		end
		if not best then return end   -- (somewhere else: the route's order)
		u.x, u.y, u.key = best.x, best.y, t.i
		units[#units + 1] = u
	end
	local n = #units
	if n < 2 then return end
	local endW   -- the step after them (an accept or a hand-in here): the walk goes on to it
	local nt = order[at]
	if nt and nt.key == chosen.key and not nt.special then
		local _, _, w = ns.GuideText(nt.st, log[nt.st.q])
		w = nt.where or w
		if w and w.area == here then endW = w end
	end
	local function cost(ax, ay, bx, by)
		return ns.PathWalkCost and ns.PathWalkCost(mapID, ax, ay, bx, by) or math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2)
	end
	local from, to, d = {}, {}, {}
	for i, u in ipairs(units) do
		from[i] = cost(px, py, u.x, u.y)
		to[i] = endW and cost(u.x, u.y, endW.x, endW.y) or 0
		d[i] = {}
		for j, v in ipairs(units) do d[i][j] = i == j and 0 or cost(u.x, u.y, v.x, v.y) end
	end
	local function walk(p)
		local c = from[p[1]] + to[p[n]]
		for k = 2, n do c = c + d[p[k - 1]][p[k]] end
		return c
	end
	-- the order kept: the last one chosen for those still to do (new ones after, as the route has them), else the route's
	local rank = {}
	for k, key in ipairs(lastPlan or {}) do rank[key] = k end
	local kept = {}
	for i = 1, n do kept[i] = i end
	table.sort(kept, function(a, b)
		local ra, rb = rank[units[a].key] or (1000 + a), rank[units[b].key] or (1000 + b)
		return ra < rb
	end)
	local keptCost, best, bestCost = walk(kept), nil, nil
	permute(n, function(p)
		local c = walk(p)
		if not bestCost or c < bestCost then
			best, bestCost = {}, c
			for k = 1, n do best[k] = p[k] end
		end
	end)
	local use = (bestCost < keptCost * REPLAN_GAIN) and best or kept
	lastPlan = {}
	for k, i in ipairs(use) do lastPlan[k] = units[i].key end
	local moved = false
	for k, i in ipairs(use) do if i ~= k then moved = true end end
	if not moved then return end
	local out = {}
	for _, i in ipairs(use) do for _, t in ipairs(units[i]) do out[#out + 1] = t end end
	for k, t in ipairs(out) do order[s + k - 1] = t end
	for _, t in ipairs(units[use[1]]) do t.replanned = true end
end
ns.GuideReplanReset = function() lastPlan = nil end   -- (tests)

-- the step you're walking to holds (2026-12-04, the owner: "I am seeing my next quest change a lot... I think the route
-- should be predetermined"; "I was just walking south for a while (around 2 mins) and then it just sent me running back
-- up to ratchet undoing all the running I'd done", then "your suggestion above makes sense"): the first step shown
-- stays first while you walk to it. The order is decided again only at a step's boundary: the step done or skipped
-- (gone from the list), your quest log changed (an accept, a hand-in, a quest dropped), a level, a new zone; or someone
-- to talk to HOLD_NEAR yards from you, right where you stand. The "near you" rules (a hand-in or a quest to take close
-- by, the camp's shortest way round) had re-ordered the steps every 60 yards walked
local HOLD_NEAR = 40
local heldStep   -- { id = the step's, fp = your log, level and zone when it was shown }
local function stepId(t)
	if t.special then return "s:" .. tostring(t.special.skipKey or t.special.title) end
	return (t.st and (t.st.k .. ":" .. tostring(t.st.q))) or "?"
end
ns.GuideStepId = stepId
function ns.GuideStepHold(order, log, level, here)
	local ids = {}
	for id in pairs(log) do ids[#ids + 1] = id end
	table.sort(ids)
	local fp = table.concat(ids, ",") .. "|" .. tostring(level) .. "|" .. tostring(here)
	local first = order[1]
	if not first then heldStep = nil; return end
	-- (a town visit orders its own stops, and training before a long trip goes first: neither held back; 2026-12-05, the
	-- review: "In Crossroads: 1 of 4" showed over the step you'd been walking to)
	if heldStep and heldStep.fp == fp and stepId(first) ~= heldStep.id and not order.visit and not first.beforeTravel then
		local at
		for i, t in ipairs(order) do if stepId(t) == heldStep.id then at = i; break end end
		if at then
			local w = first.where or first.special and first.special.where
			if not w and first.st and not first.special then local _, _, ww = ns.GuideText(first.st, log[first.st.q]); w = ww end
			-- (only someone to talk to right by you: a hand-in or an accept. Not a kill or a loot because its mobs came
			-- near: they're on the "Also here" row, and taking over the step was the change as you walk again)
			-- (and a step of its own right here: a flight path, an item to use, a vendor: same 40 yards)
			local talk = first.st and (first.st.k == "a" or first.st.k == "t") and not first.special
				or (first.special and w and true)
			local y = talk and w and ns.ArrowBearing and ns.ArrowBearing(w)
			if not (y and y <= HOLD_NEAR) then
				-- (the held step with its spot's other objectives: one block)
				local g = order[at].st and order[at].st.grp
				local a, b = at, at
				if g then
					while a > 1 and order[a - 1].st and order[a - 1].st.grp == g do a = a - 1 end
					while order[b + 1] and order[b + 1].st and order[b + 1].st.grp == g do b = b + 1 end
				end
				local block = {}
				for i = b, a, -1 do table.insert(block, 1, table.remove(order, i)) end
				for i = #block, 1, -1 do table.insert(order, 1, block[i]) end
			end
		end
	end
	heldStep = { id = stepId(order[1]), fp = fp }
end
ns.GuideStepHoldReset = function() heldStep = nil end   -- (tests)

-- the far stop first, then home (2026-11-28 in game, the owner, a level 13 Undead paladin at Agamand Mills: sent 780 yd
-- to Brill for the one hand-in left there, then 1,780 yd back west to Bandarion Keep; the keep first and the hearth home
-- was shorter. The route had a batch of Brill stops there, done already on the route before it changed). When you're
-- away from your home town, the next stops are in it and the ones after them are out of it, the out-of-town ones first
-- when that's the shorter walk:
--   back     the route comes back to town after them (town, out, town): out first, then town. The way home is the same
--            walk (or hearth) either way, so the hearthstone needn't be ready
--   hearth   it doesn't come back: with your hearthstone ready, the stops by the first out-of-town one, then home by the
--            hearth (TravelSteps offers it: they're far from home), then on from home
-- Not for a stop the town's steps lead to (its accept is there, or a quest before it in its chain), nor when the town's
-- hand-ins would level you (what that opens could be out there)
local HEARTH_FIRST = true   -- (the play-through's experiments turn it off: GF_HEARTH_FIRST)
local HF_HOME, HF_AWAY, HF_CLUSTER, HF_SCAN, HF_GAIN = 400, 600, 300, 30, 300   -- yards, yards, yards, steps, yards
local HEARTH_YARDS = 30 * 7   -- (the hearth's cast and the load, as a walk)
local hfKeep   -- the town step it was last used for: kept while that's still the step (no flip-flop as you walk)
local function hearthFirst(order, log)
	if not (ns.HearthHome and ns.YardsBetween and ns.ArrowBearing) then return end
	local home, ready = ns.HearthHome()
	if not home then return end
	local away = ns.ArrowBearing(home)
	if not away or away < HF_AWAY then hfKeep = nil; return end
	-- the steps ahead and where each is (stopping at anything else: a dungeon run, an item to use)
	local W = {}
	for k = 1, math.min(#order, HF_SCAN) do
		local t = order[k]
		if t.special or (t.st and (t.st.dungeon or t.st.k == "use")) or not (t.st and t.st.q) then break end
		local _, _, w = ns.GuideText(t.st, log[t.st.q])
		w = t.where or w
		if not w then break end
		W[k] = w
	end
	local n = #W
	local function near(w) local y = ns.YardsBetween(w, home); return y and y <= HF_HOME end
	if n < 2 or not near(W[1]) then return end
	local h2 = 1   -- the town's steps: 1..h2
	while h2 < n and near(W[h2 + 1]) do h2 = h2 + 1 end
	if h2 == n then return end
	local town, xp = {}, 0
	for i = 1, h2 do
		local t = order[i]
		town[t.st.q] = true
		if t.st.k == "t" then local Q = ns.Quest(t.st.q); xp = xp + (Q and (Q.gx or Q.xp) or 0) end
	end
	local left = UnitXPMax and UnitXP and (UnitXPMax("player") - UnitXP("player"))
	if left and left > 0 and xp >= left then return end
	local function needsTown(q)
		if town[q] then return true end
		local Q = ns.Quest(q)
		for _, x in ipairs(Q and Q.pre or {}) do if town[x] then return true end end
		for _, x in ipairs(Q and Q.pre1 or {}) do if town[x] then return true end end
		local b = before[q]
		if type(b) == "number" then b = { b } end
		for _, x in ipairs(b or {}) do if town[x] then return true end end
		return false
	end
	-- the out-of-town run (h2+1..o2), to the first step back in town
	local o2 = h2 + 1
	while o2 < n and not near(W[o2 + 1]) do o2 = o2 + 1 end
	local back = o2 < n
	local last = o2
	if not back then
		if not ready then return end
		last = h2 + 1   -- (the stops by the first one)
		while last < n do
			local d = ns.YardsBetween(W[last + 1], W[h2 + 1])
			if not (d and d <= HF_CLUSTER) then break end
			last = last + 1
		end
		if last == n then return end   -- (what comes after them isn't in sight)
	end
	for i = h2 + 1, last do if needsTown(order[i].st.q) then return end end
	local dTown, dOut = ns.ArrowBearing(W[1]), ns.ArrowBearing(W[h2 + 1])
	local townOut = ns.YardsBetween(W[h2], W[h2 + 1])
	if not (dTown and dOut and townOut) then return end
	-- (the route's way may hearth too: to town when it's FAR off, TravelSteps; once, an hour's cooldown)
	local FAR = ns.HEARTH_FAR or 1500
	local function hearthable(d) return ready and d and d >= FAR end
	local aUsed = hearthable(dTown)
	local a, b = (aUsed and HEARTH_YARDS or dTown) + townOut, dOut
	if back then
		-- (from the last out stop back to town: walked, or the hearth if it's FAR and still ready)
		local ret = ns.YardsBetween(W[o2], W[o2 + 1])
		if not ret then return end
		a = a + ((not aUsed and hearthable(ret)) and HEARTH_YARDS or ret)
		b = b + (hearthable(ret) and HEARTH_YARDS or ret)
	else
		local nx = W[last + 1]
		local an, bn, hy = ns.YardsBetween(W[last], nx), ns.YardsBetween(home, nx), ns.YardsBetween(W[last], home)
		if not (an and bn and hy and hy >= FAR) then return end
		a, b = a + an, b + HEARTH_YARDS + bn
	end
	local key = order[1].i or order[1].st.q
	if not (b + HF_GAIN < a or hfKeep == key) then return end
	hfKeep = key
	local moved = {}
	for i = h2 + 1, last do moved[#moved + 1] = order[i] end
	for i = 1, h2 do moved[#moved + 1] = order[i] end
	for i = 1, last do order[i] = moved[i] end
	local where = home.name or "town"
	order[1].hearthFirst = back and ("on the way: then back to " .. where .. ", as the route goes there after")
		or ("nearer from here: then hearth to " .. where)
end
ns.GuideHearthFirst = hearthFirst   -- (tests)
ns.GuideHearthFirstSet = function(on) HEARTH_FIRST = on; hfKeep = nil end   -- (tests, the play-through's experiments)

-- a held step's words (GuideSteps' held, heldAt): "Seeking Refuge: come back at level 8 (its giver is in the Vile Fin
-- Muckdweller camp, level 9-10)"; short: "Seeking Refuge at level 8 (Vile Fin Muckdweller camp, level 9-10)"
function ns.GuideHeldWords(h, short)
	local Q = h and h.st and ns.Quest(h.st.q)
	local name = Q and Q.name or "a quest"
	local camp = ns.DangerCampWords and ns.DangerCampWords(h.camp) or ""
	if h.camp and h.camp.own then   -- (its own mobs over you, fightLevel: "its mobs are level 14-18")
		local lv = h.camp.lo == h.camp.hi and tostring(h.camp.lo) or (h.camp.lo .. "-" .. h.camp.hi)
		if short then return string.format("%s at level %d (its mobs: level %s)", name, h.lift or 0, lv) end
		return string.format("%s: come back at level %d (its mobs are level %s)", name, h.lift or 0, lv)
	end
	if short then return string.format("%s at level %d (%s)", name, h.lift or 0, (camp:gsub("^the ", ""))) end
	local where = h.at == "giver" and "its giver is in " or "its objectives are in "
	return string.format("%s: come back at level %d (%s%s%s)", name, h.lift or 0, where, camp,
		(Q and Q.escort) and "; an escort drags you through it" or "")
end

-- said in chat once a session, a quest held in the zone you're doing (the Next box has the first on its row: GuideHeld)
local saidHeld = {}
local function sayHeld(held, chosen)
	if not (ns.Print and chosen and chosen.key) then return end
	for _, h in ipairs(held) do
		if h.key == chosen.key and not saidHeld[h.st.q] then
			saidHeld[h.st.q] = true
			ns.Print("Guide: holding " .. ns.GuideHeldWords(h) .. ".")
		end
	end
end

-- the current step and the next few: { {st, title, sub, where, quests}, ... } (cached until your quests or level change)
local cache
-- a pass a frame at a time (2026-12-02 in game, the owner: "the latest releases ... are making me stutter": a pass took
-- 100 ms at 20 and 570 at 55, a second after every kill for a quest and each 60 yards you went): the steps on show
-- (showing) stay till the new ones are worked out, PASS_MS a frame (ns.GuideRefreshLater, GuideTick)
local PASS_MS = 5
local showing, pass, slicing, sliceEnd
local holdAgain = false   -- (a pass working its list out again for a hold it began)
local clockMs = debugprofilestop or function() return os.clock() * 1000 end
-- (what the last whole pass found, for the light ones: memo, below)
local memo
local MEMO_FOR = 120   -- seconds: a whole pass at least this often whatever happens
-- (keepStep: the walking pass's own, GuideRefreshLater; anything else, a skip, a setting, a plan, is a decision of yours
-- and the step you're walking to is decided again: GuideStepHold)
function ns.GuideInvalidate(keepStep)
	cache, showing, pass, memo, holdAgain = nil, nil, nil, nil, false
	if not keepStep then heldStep = nil end
end
ns.GuideMemo = function() return memo end   -- (the play-through's check)
-- what you hold that decides steps beyond your log and level: the route's quest-starting items in your bags and your
-- professions with their skill (2026-12-05, the review: looting a quest's starting item or learning a profession left
-- its step skipped by light passes for up to MEMO_FOR)
function ns.GuideHeldSig(S)   -- (through ns: GuideSteps is at Lua 5.1's 60 upvalues)
	if not S.startItems then
		local l, seen = {}, {}
		for q in pairs(inGuide or {}) do
			local id = startItem(q)
			if id and not seen[id] then seen[id] = true; l[#l + 1] = id end
		end
		table.sort(l)
		S.startItems = l
	end
	local out = {}
	for _, id in ipairs(S.startItems) do if haveItem(id) then out[#out + 1] = id end end
	for _, pr in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do out[#out + 1] = tostring(pr.name) .. (pr.rank or 0) end
	return table.concat(out, ",")
end
ns.GuideParse = function() return parse() end   -- (the play-through's check)

local function fromCache(c, n)
	if #c.list <= n then return c.list end
	local out = {}   -- (the map asks for more than the Next box shows)
	for i = 1, n do out[i] = c.list[i] end
	return out
end

function ns.GuideSteps(n)
	if not ns.GuideOn() then return {} end
	n = n or 3
	if cache and cache.n >= n then return fromCache(cache, n) end
	if showing and not slicing and showing.n >= n then return fromCache(showing, n) end
	-- (8 at least, whoever asks: the map's and the minimap's route lines too. A pass for 3 cached 3, and their 8 found
	-- the cache short and made a whole pass at once, in one frame, every second: 2026-12-04, the owner's profiler,
	-- Goldfang Guide spikes of 100-230 ms. Callers still get what they asked for)
	local want = n
	n = math.max(n, 8)
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = e end
	local level, skipped = UnitLevel and UnitLevel("player") or 1, skips()
	local here, hx, hy = myArea()
	local path = ns.GuidePath()
	completionist = path == "all"
	-- every step that's yours to do now, and per leg of the route what's left in it: quests, gold and XP (all in); your
	-- class quests aside: here, a trainer or a hand-in elsewhere, objectives elsewhere
	local todo, legs, clsHere, clsAway, clsLater = {}, {}, {}, {}, {}
	local held, heldSeen = {}, {}   -- (steps held for a camp well over you, in the route's order: heldAt)
	-- (each zone's quests left, gold and XP: legs, from the steps in todo)
	local function addToLeg(lg, t)
		local st, key = t.st, t.key
		local L = lg[key]
		if not L then
			L = { key = key, area = legArea[st.leg], quests = {}, n = 0, gold = 0, xp = 0, first = t.i }
			lg[key] = L
		end
		if legRace[st.leg] then L.start = true end
		if not L.quests[st.q] then
			L.quests[st.q], L.n = true, L.n + 1
			local Q = ns.Quest(st.q)
			L.gold = L.gold + (Q and (Q.gv or Q.money) or 0)
			L.xp = L.xp + (Q and (Q.gx or Q.xp) or 0)
			L.mins = (L.mins or 0) + (Q and Q.mins or 5)
		end
	end
	local S, st0 = parse(), {}   -- (one scratch step; a step that stays in a list gets its own table)
	local owed, seen = 0, {}
	-- a light pass (2026-12-02, the owner: "I thought the guide was pre-determined? why does it need to do those look-ups if
	-- it's not relevant?"): when your level, your quest log's quests and the route are as they were at the last whole
	-- pass, only the steps it found could still change are looked at again (not done or left out; or their quest's in your
	-- log, they've givers to choose between by where you are, or they're low ones only offered near you), and what you're
	-- owed and the spare quests it turned on stand. Each kill for a quest and every 60 yards walked were a whole pass, the
	-- route from its first step: 500 ms at 40 and on. Anything else (a skip, a setting: ns.GuideInvalidate) a whole one
	local ids = {}
	for id in pairs(log) do ids[#ids + 1] = id end
	table.sort(ids)
	local fp = table.concat(ids, ",") .. "|" .. level .. "|" .. tostring(path) .. "|" .. tostring(ns.MountMoney and ns.MountMoney())
		.. "|" .. ns.GuideHeldSig(S)
	local now = GetTime and GetTime() or 0
	local light = memo and memo.S == S and memo.fp == fp and now - memo.at < MEMO_FOR and memo or nil
	local rec = not light and { S = S, fp = fp, at = now, list = {} } or nil
	if light then owed, spareOn = light.owed, light.spareOn else spareOn = {} end
	local set = ns.db and ns.db.settings or {}
	local anyOut = set.dungeonQuests == false or set.groupQuests == false or (ns.db and ns.db.groupChoice and next(ns.db.groupChoice)) ~= nil
	for j = 1, light and #light.list or S.n do
		local i = light and light.list[j] or j
		if slicing and j % 8 == 0 and clockMs() > sliceEnd then coroutine.yield() end
		local kq = S.kq[i]
		local kl = kq % 8192
		local leg = math.floor(kl / 4)
		st0.k, st0.q, st0.leg, st0.grp, st0.alts, st0.cls = KINDS[kl % 4], (kq - kl) / 8192, leg, S.grp[i], S.alts[i], legClass[leg]
		local st, s = st0, nil
		-- another race's starting zone isn't yours, nor another class's quests
		if (legRace[st.leg] and ns.RaceIn and not ns.RaceIn(legRace[st.leg]))
			or (st.cls and ns.ClassIn and not ns.ClassIn(st.cls)) then
			s = "skip"
		else
			local q = st0.q
			if not light and not seen[q] then   -- (a quest's first step: what you've left out so far, and whether a spare is on)
				seen[q] = true
				local done = log[q] or ns.QuestDone(q)
				if S.spare[q] then
					local lvl = ns.QuestLevelOf(q) or 0
					if done or (owed > 0 and lvl > level - SPARE_UNDER) then
						local Q = ns.Quest(q)
						spareOn[q] = true
						owed = owed - (Q and (Q.gx or Q.xp) or 0)
					end
				elseif not done then
					-- (left out: a dungeon or group quest you don't do, or a quest you've passed over, passedOver above)
					local Q = anyOut and ns.Quest(q)
					if Q and soloOut(q, Q) then
						owed = owed + (Q.gx or Q.xp or 0)
					else
						local P = passedOver(q, level, log)
						if P then owed = owed + P.xp end
					end
				end
			end
			st = resolve(st0, log, level, skipped, here, hx, hy)
			s = state(st, log, level, skipped)
		end
		if st == st0 and s ~= "skip" and s ~= "done" then
			st = { k = st0.k, q = st0.q, leg = st0.leg, grp = st0.grp, cls = st0.cls }
		end
		if s == "held" and not heldSeen[st.q] then   -- (a camp well over you: heldAt; on the Next box, GuideHeld)
			heldSeen[st.q] = true
			local lift, camp, at = heldAt(st, level)
			held[#held + 1] = { st = st, i = i, key = legArea[st.leg] or ("leg" .. st.leg), lift = lift, camp = camp, at = at }
		end
		local where
		if st.cls and s == "todo" then
			local _, _, w = ns.GuideText(st, log[st.q])
			local t = { st = st, i = i, where = w, key = "class" }
			-- (right here: first; elsewhere on this map, or a trainer or hand-in anywhere: where the route passes it;
			-- objectives on another map: after this zone. CLASS_HERE above, 2026-11-25)
			-- (no distance, no position here: on your map is here, as before)
			local onMap = w and here and w.area == here
			local yards = onMap and ns.ArrowBearing and ns.ArrowBearing(w)
			if onMap and (not yards or yards <= CLASS_HERE) then t.near, t.pullThr = true, CLASS_HERE; clsHere[#clsHere + 1] = t
			elseif st.k ~= "c" or onMap then clsAway[#clsAway + 1] = t
			else clsLater[#clsLater + 1] = t end
			s = "class"
		end
		local wasLow = s == "low"
		if s == "low" then   -- a quest from your log well under your level: only if it's on the map you're on
			local _, _, w = ns.GuideText(st, log[st.q])
			where = w
			if not (w and here and w.area == here) then
				s = "skip"
			elseif st.k == "c" and not neededLater()[st.q] then
				-- (over-levelled, the levelling route: its objectives only when they're right here, LOW_NEAR; else the
				-- cleanup offers to drop it. 2026-11-27, the owner: "If we over-level an area and the quests are no longer
				-- optimal we can drop them (if plan is levelling)". Grey is where the route itself stops taking a quest:
				-- wowgold.journey's available(), Q.lvl > grey_level)
				local y = ns.ArrowBearing and ns.ArrowBearing(w)
				if not (y and y <= LOW_NEAR) then s = "skip" end
			end
		end
		-- (the steps a light pass looks at again)
		if rec and ((s ~= "done" and s ~= "skip") or wasLow or log[(kq - kl) / 8192] or S.alts[i]) then rec.list[#rec.list + 1] = i end
		if rec and ns.GuideDebugStates then rec.all = rec.all or {}; rec.all[i] = s end   -- (the play-through's check)
		if s == "todo" or s == "low" then
			-- a zone as a whole: every leg of the route on the same map counts together (the route can visit a zone twice)
			local key = legArea[st.leg] or ("leg" .. st.leg)
			-- (lifted: an accept a camp over you held at a lower level, below)
			todo[#todo + 1] = { st = st, i = i, where = where, key = key, lifted = st.k == "a" and heldAt(st, 1) and true or nil }
		end
	end
	if rec then rec.owed, rec.spareOn, memo = owed, spareOn, rec end
	-- a quest held for a camp over you and open now, in a zone the route has left (you've done the rest of it and gone on):
	-- taken when you're there, or when the route's back there anyway, not gone back for on its own (2026-11-27, the
	-- play-through: going back for them made 182 zone visits on the way to 60 into 264, +17 h). One the route has still
	-- to get to, or when nothing else is open, stays
	if HOLDS.behind then
		local firstI, solid = nil, {}
		for _, t in ipairs(todo) do
			if not t.lifted then
				solid[t.key] = true
				if not firstI or t.i < firstI then firstI = t.i end
			end
		end
		if firstI then
			local out = {}
			for _, t in ipairs(todo) do
				if not t.lifted or solid[t.key] or t.key == here or t.i > firstI then out[#out + 1] = t end
			end
			todo = out
		end
	end
	-- the zone you're in has nothing left but quests held for a camp over you: those within HOLDS.release levels of being
	-- clear of it, now, before the route moves on (their step says what's there)
	if here and HOLDS.release >= 0 then
		local any = false
		for _, t in ipairs(todo) do if t.key == here then any = true; break end end
		if not any then
			local keep = {}
			for _, h in ipairs(held) do
				if h.key == here and h.lift - level <= HOLDS.release then
					todo[#todo + 1] = { st = h.st, i = h.i, key = h.key, released = h }
				else
					keep[#keep + 1] = h
				end
			end
			held = keep
		end
	end
	-- a later round's quest taken early on a town visit (Visit.lua's ns.VisitEarly): its objectives and hand-in wait
	-- until the route gets to where it would have taken it (a step still to do in that place's earlier rounds holds
	-- them), so taking it was only a pick-up on the way, not a change of plan
	local early = ns.VisitEarly and ns.VisitEarly(log)
	if early then
		local front = {}   -- area -> the earliest leg with a step still to do there (not counting these)
		for _, t in ipairs(todo) do
			if not early[t.st.q] then
				local a = legArea[t.st.leg] or t.st.leg
				if not front[a] or t.st.leg < front[a] then front[a] = t.st.leg end
			end
		end
		local kept = {}
		for _, t in ipairs(todo) do
			local at = early[t.st.q]
			local f0 = at and front[legArea[t.st.leg] or t.st.leg]
			if not (at and t.st.k ~= "a" and f0 and f0 < at) then kept[#kept + 1] = t end
		end
		todo = kept   -- (what's left in each zone without them: they don't keep you in one)
	end
	-- each zone's quests left, gold and XP
	for _, t in ipairs(todo) do addToLeg(legs, t) end
	-- a quest whose mobs are spread over the zone (Q.spread: Raptor Thieves over the Barrens) is done as you go: its
	-- objectives step comes after everything else in its visit to the zone (its leg of the route: a zone visited twice,
	-- the Barrens at 12 and at 20, isn't held to the second), its mobs on the Next box's "As you go" row until then
	-- (2026-11-25 in game, the owner: "other guides just has this as a do this if you see them while doing other quests
	-- rather than running all over the barrens")
	do
		local last, any = {}, false
		for _, t in ipairs(todo) do
			local Q = t.st.k == "c" and log[t.st.q] and ns.Quest(t.st.q)
			t.spread = (Q and Q.spread) or nil
			if t.spread then any = true else last[t.st.leg] = t end
		end
		if any then
			local out, held, passed = {}, {}, {}
			for _, t in ipairs(todo) do
				local leg = t.st.leg
				if t.spread and last[leg] and not passed[leg] then
					held[leg] = held[leg] or {}
					table.insert(held[leg], t)
				else
					out[#out + 1] = t
					if last[leg] == t then
						passed[leg] = true
						for _, h in ipairs(held[leg] or {}) do out[#out + 1] = h end
					end
				end
			end
			todo = out
		end
	end
	-- training (release plan 8c): your class trainer has something new since you last saw one (ns.TrainDue)
	local train = ns.TrainDue and ns.TrainDue()
	if train then
		local t = { st = { k = "train", q = 0 }, key = "train", special = train, where = train.where, train = true }
		-- (at the trainer: ahead of the class quests here too, 2026-11-27 in game, the owner at Dark Cleric Beryl: "it's not
		-- asking me to train"; Garments of Darkness's Deathguard Kel, 223 yards off, came first, and the accepts by you
		-- before that walk)
		if train.here then t.beforeTravel = true; table.insert(clsHere, 1, t)
		elseif not train.where and train.behind then clsHere[#clsHere + 1] = t
		elseif train.where then clsAway[#clsAway + 1] = t else clsLater[#clsLater + 1] = t end
	end
	-- nothing on the route for your level (2026-11-17, a guide's "grind to 12.4"): grind to where the next quests open
	if #todo == 0 then
		-- (only held quests left: grind to the first of them, not past it)
		local lift
		for _, h in ipairs(held) do if not lift or h.lift < lift then lift = h.lift end end
		local g = ns.GrindDue and ns.GrindDue(level, here, lift)
		if g then clsLater[#clsLater + 1] = { st = { k = "grind", q = 0 }, key = "grind", special = g } end
	end
	-- a farm stop for your mount, after what's left here (Mount money on, when you're behind: ns.FarmDue)
	local farmStop = ns.FarmDue and ns.FarmDue(level, ns.MountMoney())
	if farmStop then clsLater[#clsLater + 1] = { st = { k = "farm", q = 0 }, key = "farm", special = farmStop } end
	-- a dungeon run you planned (Dungeons.lua): its pick-ups, the dungeon, its hand-ins, before anything else
	local run, runTodo = ns.DungeonPlanned and ns.DungeonPlanned(), {}
	if run then
		local entrance = ns.DungeonEntrance(run)
		-- once the dungeon's own part is done, what's left of the run (its hand-ins) goes where the route passes them, as a
		-- class quest's steps do (else when it's in their zone, else after the place you're at; on another continent, when
		-- the route takes you there): not a trip back now (2026-12-03 in game, the owner, in
		-- Tirisfal after Ragefire Chasm, sent back by zeppelin for three hand-ins in Thunder Bluff and Orgrimmar ahead of
		-- the route; /gf dungeon stop was the way out, "I dont like that as a process for users")
		local insideLeft, away = false, 0
		for _, s in ipairs(ns.DungeonSteps(run.id)) do
			if s.k == "c" and not s.outside then
				-- (one of the dungeon's own still to do, or still to take)
				local ss = state({ k = "c", q = s.q, leg = 0, dungeon = run.id }, log, level, skipped)
				if not (ss == "todo" or ss == "low") and not log[s.q] then
					ss = state({ k = "a", q = s.q, leg = 0, dungeon = run.id }, log, level, skipped)
				end
				if ss == "todo" or ss == "low" then insideLeft = true; break end
			end
		end
		for _, s in ipairs(ns.DungeonSteps(run.id)) do
			local st = { k = s.k, q = s.q, leg = 0, dungeon = run.id }
			local ss = state(st, log, level, skipped)
			local far
			if (ss == "todo" or ss == "low") and not insideLeft then
				local _, _, w = ns.GuideText(st, log[s.q])
				far = w
			end
			if far then
				away = away + 1
				clsAway[#clsAway + 1] = { st = st, i = 0, key = "dungeon", where = far, leftover = true }
			elseif ss == "todo" or ss == "low" then
				local t = { st = st, i = 0, key = "dungeon" }
				if s.k == "c" and not s.outside then   -- inside: the arrow to the entrance (outside: as the route's)
					local Q = ns.Quest(s.q)
					local open
					for _, o in ipairs(log[s.q] and log[s.q].objectives or {}) do if not o.done then open = o.text; break end end
					-- (the objective as an instruction, as the route's steps: 2026-11-25)
					local words = open and ns.GuideObjectiveWords(Q, open, Q and Q.name, log[s.q])
					t.special = { title = "In " .. run.name .. ": " .. (words or (Q and Q.name or "?")),
						sub = entrance and string.format("%s · %s %.0f, %.0f", entrance.who, ns.ZoneName(entrance.area) or "", entrance.x, entrance.y) or "",
						where = entrance, why = "your " .. run.name .. " run" }
				end
				runTodo[#runTodo + 1] = t
			end
		end
		if #runTodo == 0 and away == 0 then ns.db.dungeonPlan[ns.PlayerName and ns.PlayerName() or "?"] = nil end   -- done
	end
	-- (only hand-ins left, where the route passes them: the run no longer stands in the way of an event's or a
	-- reputation's quests; 2026-12-05, the review: a gray or far hand-in kept them off for hours)
	local running = run and #runTodo > 0
	-- an event's guide you follow (Events.lua): its quests you can take now, first (it stays on: they open only while
	-- the event is on, and the guide can't tell when that is)
	local evPlan = not running and ns.EventPlanned and ns.EventPlanned() or nil
	if evPlan then
		for _, s in ipairs(ns.EventSteps(evPlan.id)) do
			local st = { k = s.k, q = s.q, leg = 0, dungeon = true, event = true }
			local ss = state(st, log, level, skipped)
			if ss == "todo" or ss == "low" then runTodo[#runTodo + 1] = { st = st, i = 0, key = "event" } end
		end
	end
	-- a reputation plan (Reps.lua): its quests you can do now, first (it stays on for the ones that open later)
	local repPlan = not running and ns.RepPlanned and ns.RepPlanned() or nil
	if repPlan then
		for _, s in ipairs(ns.RepSteps(repPlan.id)) do
			local st = { k = s.k, q = s.q, leg = 0, dungeon = true }
			local ss = state(st, log, level, skipped)
			if ss == "todo" or ss == "low" then runTodo[#runTodo + 1] = { st = st, i = 0, key = "rep" } end
		end
	end
	if #todo == 0 and #runTodo == 0 and #clsHere + #clsAway + #clsLater == 0 then
		cache = { n = n, list = {}, held = held }
		return {}
	end
	-- the zone: where you are, unless another pays clearly more per level (or you've pinned this one: /gf stay)
	local xpMax = UnitXPMax and UnitXPMax("player") or 0
	if type(xpMax) ~= "number" then xpMax = 0 end
	local best, cur, start
	for _, L in pairs(legs) do
		if L.start and (not start or L.first < start.first) then start = L end
		-- what a zone is worth: gold per XP (a level) with Mount money on, else XP per minute (2026-11-25: Fast's, now
		-- the Levelling route's) counting getting there: TRAVEL_MIN for a zone you're not in, so one quick quest isn't a trip
		local byXp = not ns.MountMoney()
		if byXp then
			local m = (L.mins or 0) + ((here and L.area == here) and 0 or TRAVEL_MIN)
			L.rate = m > 0 and L.xp / m or 0
		else
			L.rate = L.xp > 0 and L.gold / L.xp or 0
		end
		if L.xp >= MIN_LEFT * xpMax and (not best or L.rate > best.rate or (L.rate == best.rate and L.first < best.first)) then
			best = L
		end
		if here and L.area == here and (not cur or L.first < cur.first) then cur = L end
	end
	local pinned = stays()[ns.PlayerName and ns.PlayerName() or "?"]
	local name = function(L) return (L and L.area and ns.ZoneName(L.area)) or "the next zone" end
	local perLevel = function(L) return xpMax > 0 and ns.MoneyShort and ns.MoneyShort(L.rate * xpMax) or nil end
	local chosen, why
	local unit = not ns.MountMoney() and "XP per minute" or "gold per level"
	if completionist and not (pinned and legs[pinned]) then   -- every quest: finish the zone you're in, then the route's next
		if cur then
			chosen, why = cur, "completing " .. name(cur) .. " (completionist)"
		elseif todo[1] then
			chosen = legs[todo[1].key]
			why = "next zone in level order, " .. name(chosen) .. " (completionist)"
		end
		best = nil
	elseif pinned and legs[pinned] then   -- /gf stay, or a zone picked in Details > Guide
		chosen = legs[pinned]
		why = (chosen == cur and "staying in " or "you picked ") .. name(chosen)   -- (the Next box's row: follow the route)
	-- your starting zone first, as a guide starts you (to 12, not 10: 2026-11-25, the play-through against the reference,
	-- hours to 25: a Troll shaman's Call of Fire ends at the Crossroads at 11 with Durotar unfinished, and "here in The
	-- Barrens" kept him there, the route's Silverpine passed over: Gold 17.6 to 16.3, Fast 18.4 to 17.5, the rest the same)
	elseif start and (start == cur or level < 12) then
		chosen, why = start, "your starting zone, " .. name(start)
	elseif JOURNEY then
		-- the route is one journey (2026-11-23, wowgold.journey: the owner, "it should flow though the zones"): what's
		-- left here first, then the route's next zone in its order; no switching to another zone that pays a bit more
		if cur then
			chosen, why = cur, "here in " .. name(cur) .. ", on your route"
		elseif todo[1] then
			chosen = legs[todo[1].key]
			why = "next on your route, " .. name(chosen)
		end
		best = nil
	elseif cur and (not best or best == cur or cur.rate >= best.rate * (1 - MARGIN)) then
		chosen = cur
		local more = (best and best ~= cur) and math.floor((best.rate / math.max(cur.rate, 1e-9) - 1) * 100 + 0.5) or 0
		why = more >= 5 and string.format("here in %s: %s pays only %d%% more, not worth the trip", name(cur), name(best), more)
			or ("here in " .. name(cur) .. ": the best for your level right now")
	elseif best then
		chosen = best
		if cur and cur.rate > 0 then
			why = string.format("%s pays %d%% more " .. unit .. " than here (%d %s left)", name(best),
				math.floor((best.rate / cur.rate - 1) * 100 + 0.5), best.n, best.n == 1 and "quest" or "quests")
		else
			local pl = ns.MountMoney() and perLevel(best) or nil
			why = string.format("best for your level: %s (%d quests%s)", name(best), best.n, pl and (", ~" .. pl .. " a level") or "")
		end
	elseif todo[1] then
		chosen = legs[todo[1].key]
		why = "next on your route, " .. name(chosen)
	end
	if chosen and not chosen.area then why = "next on your route" end   -- (older quest data: no zones marked in the route)
	chosen = chosen or { key = "none" }
	-- your class quests when your level fits (2026-11-17, the owner: "work class quests into the route"): what's right
	-- here first, then the chosen zone's steps in route order with the other class steps where the route passes them
	-- (2026-11-25, CLASS_HERE above: they all went ahead of the zone before), objectives elsewhere after this zone, then
	-- the rest of the route
	local order = {}
	for _, t in ipairs(clsHere) do order[#order + 1] = t end
	for _, t in ipairs(todo) do if t.key == chosen.key then order[#order + 1] = t end end
	local zoneEnd = #order
	for _, t in ipairs(clsLater) do order[#order + 1] = t end
	if best and best ~= chosen then   -- then the best zone for your level, then the rest of the route
		for _, t in ipairs(todo) do if t.key == best.key then order[#order + 1] = t end end
	end
	for _, t in ipairs(todo) do if t.key ~= chosen.key and not (best and t.key == best.key) then order[#order + 1] = t end end
	if #clsAway > 0 then
		local after, tail, wh, far, now1 = {}, {}, {}, {}, {}
		for _, c in ipairs(clsAway) do
			local at, looked = nil, 0
			-- (training before a long trip, TRAIN_TRIP: the trainer near you, the route's next step far off)
			-- (the trainer's distance from where you are now: the nearest trainer's answer is kept a while, Services.lua)
			local ty = c.train and c.where and ns.ArrowBearing and ns.ArrowBearing(c.where)
			if ty and ty <= TRAIN_TRIP then
				for k = #clsHere + 1, #order do
					local u = order[k]
					if not u.special and u.key ~= "class" then
						if wh[u] == nil then
							local _, _, w = ns.GuideText(u.st, log[u.st.q])
							wh[u] = u.where or w or false
						end
						if wh[u] then
							local yn, _, whyNot = ns.ArrowBearing(wh[u])
							if (yn and yn >= ty * TRAIN_TRIP_X) or (not yn and whyNot == "on another continent") then
								c.beforeTravel = true
								now1[#now1 + 1] = c
							end
						end
						break
					end
				end
			end
			if c.where and ns.YardsBetween then
				for k = #clsHere + 1, #order do
					local u = order[k]
					if not u.special and u.key ~= "class" then
						looked = looked + 1
						if looked > CLASS_SCAN then break end
						if wh[u] == nil then   -- (each step's place worked out once in this pass)
							local _, _, w = ns.GuideText(u.st, log[u.st.q])
							wh[u] = u.where or w or false
						end
						local d = wh[u] and ns.YardsBetween(wh[u], c.where)
						if d and d <= CLASS_PASS then at = u; break end
					end
				end
			end
			-- in another zone the route goes to later: when it's there (by a step passing close, else its first step
			-- there), not a trip now. 2026-12-01 in game, the owner, a level 10 warrior in Mulgore sent 3,491 yards to
			-- Veteran Uzzek in the Barrens: "do I need to run there now? wouldn't it be better to get Thunder Bluff flight
			-- path". The route's Barrens steps were more than CLASS_SCAN steps on
			if not at and c.where and not c.train and c.where.area ~= myArea() then
				local first, inZone, looked2 = nil, 0, 0
				for k = #clsHere + 1, #order do
					local u = order[k]
					if not u.special and u.key ~= "class" then
						looked2 = looked2 + 1
						if looked2 > CLASS_FAR_SCAN then break end
						if wh[u] == nil then
							local _, _, w = ns.GuideText(u.st, log[u.st.q])
							wh[u] = u.where or w or false
						end
						local w = wh[u]
						if w and w.area == c.where.area then
							first = first or u
							local d = ns.YardsBetween and ns.YardsBetween(w, c.where)
							if d and d <= CLASS_PASS then at = u; break end
							inZone = inZone + 1
							if inZone > CLASS_SCAN then break end
						end
					end
				end
				at = at or first
			end
			local _, _, why = nil, nil, nil
			if not at and c.where and ns.ArrowBearing then _, _, why = ns.ArrowBearing(c.where) end
			if now1[#now1] == c then
				-- (placed first, below)
			elseif at then
				after[at] = after[at] or {}
				table.insert(after[at], c)
			elseif c.train then   -- (behind: after this place; else when the route passes a trainer)
				if c.special.behind then tail[#tail + 1] = c else far[#far + 1] = c end
			elseif why == "on another continent" then
				-- (when the route takes you there: 2026-11-25, the play-through, a Troll shaman at 23 in the Barrens
				-- was sent by zeppelin to Alterac for Grant's Shield's accept and straight back)
				far[#far + 1] = c
			else
				tail[#tail + 1] = c
			end
		end
		-- the ones the route doesn't pass: once you've done the place you're at, not after the whole zone
		-- (2026-11-25: after the zone, a hunter's pet and a warlock's Voidwalker came past level 12; the owner wants
		-- class quests worked in, and the Voidwalker taken where it's offered)
		local hubEnd = #clsHere
		for k = #clsHere + 1, math.min(#order, zoneEnd) do
			local u = order[k]
			if u.special or u.key == "class" then break end
			if wh[u] == nil then
				local _, _, w = ns.GuideText(u.st, log[u.st.q])
				wh[u] = u.where or w or false
			end
			local d = wh[u] and ns.ArrowBearing and ns.ArrowBearing(wh[u])
			if not d or d > CLASS_HERE then break end
			hubEnd = k
		end
		zoneEnd = hubEnd
		local out, pending = {}, {}
		for k, t in ipairs(order) do
			out[#out + 1] = t
			for _, c in ipairs(after[t] or {}) do pending[#pending + 1] = c end
			-- (after the step and the rest of its spot's objectives: not in the middle of a "c<q>+<q>" step)
			local nx = order[k + 1]
			if not (t.st.grp and nx and nx.st.grp == t.st.grp) then
				for _, c in ipairs(pending) do out[#out + 1] = c end
				pending = {}
			end
			if k == zoneEnd then for _, c in ipairs(tail) do out[#out + 1] = c end end
		end
		for _, c in ipairs(pending) do out[#out + 1] = c end
		if zoneEnd == 0 then for i = #tail, 1, -1 do table.insert(out, 1, tail[i]) end end
		for _, c in ipairs(far) do out[#out + 1] = c end
		for i = #now1, 1, -1 do table.insert(out, #clsHere + 1, now1[i]) end
		order = out
	end
	for i = #runTodo, 1, -1 do table.insert(order, 1, runTodo[i]) end
	-- your class quests first (Classes.lua: Details > Class quests, /gf class. 2026-12-03, the owner: Ragefire Chasm
	-- without Defensive Stance yet, "wanted to tank so I did my warrior quests first"): every one you can do now ahead of
	-- the route and of a planned run, the ones right here first, then the rest in the route's order (each chain's), a
	-- trainer right here before them; off on its own once there's none left for your level
	local clsFirst = ns.ClassFirst and ns.ClassFirst()
	if clsFirst then
		local front, near, mine, rest = {}, {}, {}, {}
		for _, t in ipairs(order) do
			if t.key == "class" then
				if t.near then near[#near + 1] = t else mine[#mine + 1] = t end
			elseif t.train and t.beforeTravel then front[#front + 1] = t
			else rest[#rest + 1] = t end
		end
		-- (class quests held for a camp well over you aren't in the order but are still to come: 2026-12-05, the review,
		-- it went off with them pending)
		local heldCls = false
		for _, h in ipairs(held) do if h.st and h.st.cls then heldCls = true; break end end
		if #near + #mine == 0 and not heldCls then
			clsFirst = false
			if ns.SetClassFirst then ns.SetClassFirst(false, true) end
			if ns.Print then ns.Print("Class quests first: none left for your level now, back to the route.") end
		else
			table.sort(mine, function(a, b) return a.i < b.i end)
			local out = front
			for _, l in ipairs({ near, mine, rest }) do for _, t in ipairs(l) do out[#out + 1] = t end end
			order = out
		end
	end
	replan(order, chosen, here, hx, hy, log)
	if HEARTH_FIRST then hearthFirst(order, log) end
	-- quests ready to hand in, their NPC on this map (2026-11-24 in game, the owner: "just went back to town and i have a
	-- bunch of quests that I could hand in but instead it sends me back out?"; and "the hand in for another quest is
	-- infront of me but you dont do it?", The Adventurer at Brakk, off the route): within HANDIN_NEAR yards they come
	-- first, nearest first, on the route or not; one off the route and farther goes with this zone's steps
	local handinsHere = 0   -- (how many of them are within HANDIN_NEAR: travel goes after those, below)
	do
		local first, later, have = {}, {}, {}
		for _, t in ipairs(order) do if t.st and t.st.k == "t" and not t.special then have[t.st.q] = have[t.st.q] or t end end
		-- the next step that isn't a hand-in, and how far it is (2026-11-24 in game, the owner: "why is it not sending me
		-- to the hand-in again?": Misha Tor'kren 260 yards off, the step 1,280 yards the other side of her)
		-- (the guide's next step whatever it is, a hand-in too: 2026-12-02 in game, the owner by Vrang Wildgore, Vrang's
		-- Game to hand in to him 190 yards off and Bruised Pride and Lion Hides done early for him too, sent to the
		-- Crossroads for Fungal Spores first, 1,173 yards: on the way to the first step that wasn't a hand-in. "just did
		-- this quest and now its sending me away instead of handing it in?"; Bruised Pride's is with Vrang's Game then, as
		-- he's within HANDIN_NEAR once you're there)
		local nextW, nextY
		for _, t in ipairs(order) do
			if not t.special and t.st then
				local _, _, w = ns.GuideText(t.st, log[t.st.q])
				nextW = t.where or w
				nextY = nextW and ns.ArrowBearing and ns.ArrowBearing(nextW)
				break
			end
		end
		for q, e in pairs(log) do
			if ns.ReadyToHandIn(e) and not skipped[q] then
				local t = have[q] or { st = { k = "t", q = q, leg = 0 }, i = 0, key = chosen.key }
				local _, _, w = ns.GuideText(t.st, e)
				if w and here and w.area == here then
					t.where = t.where or w
					local yards = ns.ArrowBearing and ns.ArrowBearing(w)
					local on = nextY and yards and yards < nextY and ns.YardsBetween and ns.YardsBetween(w, nextW)
					if yards and (yards <= HANDIN_NEAR or (on and yards + on - nextY <= HANDIN_DETOUR * nextY)) then
						first[#first + 1] = { t = t, y = yards }
					elseif not have[q] then later[#later + 1] = t end
				end
			end
		end
		if #first > 0 then
			table.sort(first, function(a, b) return a.y < b.y end)
			local moved, out = {}, {}
			for _, x in ipairs(first) do
				moved[x.t] = true; out[#out + 1] = x.t
				x.t.pullThr = math.max(HANDIN_NEAR, x.y)   -- (held first while you're near it: Visit.lua's hold)
				if x.y <= HANDIN_NEAR then handinsHere = handinsHere + 1 end
			end
			for _, t in ipairs(order) do if not moved[t] then out[#out + 1] = t end end
			order = out
		end
		if #later > 0 then
			local at = 0
			for i, t in ipairs(order) do if t.key == chosen.key then at = i end end
			for j, t in ipairs(later) do table.insert(order, at + j, t) end
		end
	end
	-- a quest to take right beside you, before a step a walk away (2026-11-27, the play-through: 85-97 times on the way
	-- to 60 the step was 600+ yards off while a later one was within 150, most of them an accept: "Hand in Path of
	-- Defense" 2,135 yd off with Lost But Not Forgotten's giver 134 yd away, a walk back for it later). Not with your
	-- log full, nor indoors (a straight line goes through the cave roof)
	do
		local first
		for k, t in ipairs(order) do if not t.special and k > handinsHere then first = k; break end end
		local nlog0 = 0
		for _ in pairs(log) do nlog0 = nlog0 + 1 end
		if first and ns.ArrowBearing and nlog0 < ns.QuestLogMax() and not (IsIndoors and IsIndoors()) then
			local t1 = order[first]
			local _, _, w1 = ns.GuideText(t1.st, log[t1.st.q])
			w1 = t1.where or w1
			local d1, _, why1 = nil, nil, nil
			if w1 then d1, _, why1 = ns.ArrowBearing(w1) end
			local reach = (((d1 and d1 >= TAKE_FAR) or why1 == "on another continent") and TAKE_NEAR)
				or (d1 and d1 >= TAKE_MID and TAKE_HERE) or nil
			if reach then
				local pick, pd
				for k = first + 1, math.min(#order, first + TAKE_SCAN) do
					local t = order[k]
					-- (not a timed or escort quest: taking it starts the clock, or the escort, and the step after is
					-- a walk away)
					local Q = not t.special and t.st.k == "a" and t.key ~= "class" and ns.Quest(t.st.q)
					if Q and not (Q.timer or Q.escort) then
						local _, _, w = ns.GuideText(t.st, log[t.st.q])
						w = t.where or w
						local y = w and w.area == here and ns.ArrowBearing(w)
						if y and y <= reach and (not pd or y < pd) then pick, pd = k, y end
					end
				end
				if pick then
					local t = table.remove(order, pick)
					t.takeNear, t.pullThr = true, reach
					table.insert(order, first, t)
				end
			end
		end
	end
	-- travel (Travel.lua): before the next step, what gets you there (a dock, a flight, your hearth, a flight path to
	-- learn on the way, an inn to make home before a long stretch here), after the hand-ins right here (2026-11-25, the
	-- play-through: "Make this inn your home" 153 yd off went ahead of The Adventurer's hand-in 94 yd away, travel was put
	-- in front after the hand-ins had been)
	local leaveNext, leaveTr   -- (the next step and its travel: Leave.lua, below)
	if ns.TravelSteps then
		local nextT
		for k, t in ipairs(order) do if not t.special and k > handinsHere then nextT = t break end end
		local target
		if nextT then
			local _, _, w = ns.GuideText(nextT.st, log[nextT.st.q])
			target = nextT.where or w
		end
		ns.guideOrder = order   -- (the route ahead, for the inn and the hearth: Travel.lua's upcoming)
		local tr = ns.TravelSteps(target, here)
		leaveNext, leaveTr = nextT, tr
		local left = 0
		if chosen.area and chosen.area == here then
			for _, t in ipairs(todo) do if t.key == chosen.key then left = left + 1 end end
		end
		local home = ns.HomeStep and ns.HomeStep(left, here)
		if home then tr[#tr + 1] = home end
		-- (after training that's first because the trainer's here or by you: the flight or boat out goes after it.
		-- 2026-12-02, the play-through: at Thunder Bluff's trainer, "Fly to Stonetalon" went first, and two levels on
		-- the guide sent you 4,900 yards back)
		local at = handinsHere
		while order[at + 1] and order[at + 1].beforeTravel do at = at + 1 end
		for i = #tr, 1, -1 do table.insert(order, at + 1, tr[i]) end
	end
	-- an item in your bags that starts a quest you don't have: use it first (2026-11-24 in game, the owner: "do we have
	-- this item quest in there? or any item quests?": the Dull Storm Orb from a Dustwind Storm Witch starts A Simmering
	-- Storm, and the guide had no step for it). Grey ones aren't worth it; nor one the route doesn't have, which it would
	-- never send you to hand in (2026-11-25, the play-through: Crystal in the Mountains, off the Fast route, was started
	-- and carried, its hand-in never a step)
	-- Only one you can take now, as any accept step (2026-12-03 in game, the owner at level 18: "Start The Offering
	-- Stone: use Note Scrap", the quest level 23 needing 20 and the item too, so the game wouldn't take it): its
	-- required level, the quests before it, your class and race (ns.QuestEligible), and no more than RED_GAP over you.
	-- Till then it waits in your bags
	for _, s in ipairs(questStarters(log)) do
		local lvl = ns.QuestLevelOf(s.q)
		local Q = ns.Quest(s.q)
		if not skipped[s.q] and inGuide[s.q] and not (lvl and grey(lvl, level)) and ns.GuideCanTake(Q, level) then
			local item = GetItemInfo and GetItemInfo(s.item) or "the item"
			table.insert(order, 1, { st = { k = "use", q = s.q }, key = "use", special = {
				title = "Start " .. (Q and Q.name or "a quest") .. ": use " .. item,
				sub = "in your bags: it starts the quest", why = "an item you've picked up starts this quest",
				item = s.item } })
		end
	end
	-- a town visit (Visit.lua, 2026-11-27): the stops where you are in the order fixed as you arrived, a vendor stop
	-- when your bags or gear need it; else a step a "near you" rule put first stays first while you're near it
	if ns.VisitOrder then ns.VisitOrder(order, log, here, hx, hy, chosen.key) end
	-- before you leave (Leave.lua, 2026-11-27): the objectives of quests in your log right by you, that the route would
	-- bring you back here for, ahead of a hearth, a flight or a crossing (not on a town visit: its stops)
	if ns.GuideLeaveFirst and not order.visit then
		ns.GuideLeaveFirst(order, leaveNext, leaveTr, log, level, here)
	end
	if ns.GuideHoldApply then ns.GuideHoldApply(order, log) end
	if ns.GuideStepHold then ns.GuideStepHold(order, log, level, here) end
	local nlog = 0
	for _ in pairs(log) do nlog = nlog + 1 end
	local full = nlog >= ns.QuestLogMax()
	local list, at = {}, 1
	local listed = {}   -- (the accepts in order: talkGroup's next part of a chain isn't one of them)
	for _, t in ipairs(order) do if t.st and t.st.k == "a" and not t.special then listed[t.st.q] = true end end
	while at <= #order and #list < n do
		local t = order[at]
		local group = { t }   -- objectives in one spot: the ones still to do, as one step
		while t.st.grp and order[at + #group] and order[at + #group].st.grp == t.st.grp do group[#group + 1] = order[at + #group] end
		local talk   -- accepts and hand-ins at one NPC, as one step (talkGroup, above)
		if #group == 1 then
			group = talkGroup(order, at, log, level, skipped, listed)
			at = at + group.took
			talk = #group > 1
			t = group[1]
		else
			at = at + #group
		end
		local title, sub, where, lines   -- (lines: several objectives, one a line on the Next box; else nil)
		if t.special then
			title, sub, where = t.special.title, t.special.sub, t.special.where
		elseif talk then
			title, sub, where = ns.GuideTalkText(group, log)
		elseif #group > 1 then
			title, sub, where, lines = ns.GuideGroupText(group, log)
		else
			title, sub, where, lines = ns.GuideText(t.st, log[t.st.q])
			where = t.where or where
		end
		local w
		if t.special then
			w = t.special.why
		elseif t.st.k == "a" and #list == 0 and full then
			w = "your quest log is full: drop one first"
		elseif t.key == "dungeon" and t.leftover then
			w = "from your " .. (run and run.name or "dungeon") .. " run, on your way"
		elseif t.key == "dungeon" then
			w = "your " .. (run and run.name or "dungeon") .. " run"
		elseif t.key == "event" then
			w = "your " .. (evPlan and evPlan.name or "event") .. " guide"
		elseif t.key == "rep" then
			w = "your " .. (repPlan and repPlan.name or "reputation") .. " reputation plan"
		elseif t.key == "class" and clsFirst then
			w = (#list == 0) and "your class quests first" or "then your class quest"
		elseif t.key == "class" then
			w = (#list == 0) and "your class quest" or "then your class quest"
		else
			w = (#list == 0 or list[#list].cls) and why or (t.key == chosen.key and ("then, in " .. name(chosen))
				or (best and t.key == best.key) and ("then " .. name(best) .. ", the best for your level") or "after that, on your route")
			if t.replanned and #list == 0 then w = (w and (w .. " · ") or "") .. "the shortest way round from where you are" end
			if t.takeNear and #list == 0 then w = "right here: take it before you head out" end
			if t.held and t.heldWhy and #list == 0 then w = t.heldWhy end   -- (held first: why it was put first)
			if t.hearthFirst and #list == 0 then w = t.hearthFirst end
			if t.leaveFirst and #list == 0 then w = ns.GuideLeaveWords(t) end
			-- (a hold lifted before the route moves on: HOLDS.release)
			if t.released and t.released.camp then w = "last here, careful: " .. ns.DangerCampWords(t.released.camp) end
			if t.visitHead then w = (#list == 0) and t.visitHead or ("then, " .. (t.visitHead:gsub("^In ", "in "))) end
		end
		-- (a stop at one NPC: what's done there, in order, { st, ... }: Party.lua, the play-through)
		local does
		if talk then
			does = {}
			for _, g in ipairs(group) do does[#does + 1] = g.st end
		end
		if #list == 0 and not t.special then   -- your group: who still needs it, or is still on it (Party.lua)
			local note = ns.PartyNote and ns.PartyNote(t.st, does)
			if note then w = (w and (w .. " · ") or "") .. note end
		end
		local qs = {}
		for _, g in ipairs(group) do for _, q in ipairs(g.st.all or { g.st.q }) do qs[#qs + 1] = q end end
		-- (a plan you turned on that this step is from: the Next box's row says so, a click stops it. 2026-12-03, the
		-- owner: "i dont expect many users to use commands at all the ui needs to be good and clear")
		local plan
		-- (name: the row; stop: what a second click does)
		if t.key == "dungeon" and not t.leftover and run then
			plan = { kind = "dungeon", name = run.name .. " run", stop = "end your " .. run.name .. " run" }
		elseif t.key == "event" and evPlan then
			plan = { kind = "event", name = evPlan.name .. " guide", stop = "stop following " .. evPlan.name }
		elseif t.key == "rep" and repPlan then
			plan = { kind = "rep", name = repPlan.name .. " reputation plan", stop = "end your " .. repPlan.name .. " plan" }
		elseif t.key == "class" and clsFirst then
			plan = { kind = "class", name = "Class quests first", stop = "turn off class quests first" }
		end
		list[#list + 1] = { st = t.st, i = t.i, title = title, lines = lines, sub = sub, where = where, why = w, quests = qs,
			cls = t.key == "class" or nil, special = t.special, does = does, spread = t.spread,
			pull = t.pullThr, held = t.held, visit = t.visit, plan = plan }
	end
	-- objectives right beside you go first (2026-11-22 in game, the owner: "why doesn't it combo these quests? I'm next to
	-- a quest object on the way to the quest you have me do": standing at an Abandoned Training Weapon, the first step
	-- was a class quest 371 yards off and the weapons were the second): a shown objectives step with one within
	-- NEAR_OBJ yards, when the first step is farther (not ahead of a travel or other special step)
	-- (not indoors: a straight-line distance goes through the cave roof, 2026-11-22 in game)
	-- (nor on a town visit, nor ahead of a step held first: Visit.lua)
	if #list > 1 and not list[1].special and not list[1].visit and not list[1].held and list[1].where and ns.ArrowBearing
		and not (IsIndoors and IsIndoors()) then
		local first = ns.ArrowBearing(list[1].where)
		local pick, py
		-- ...but not while a quest that shares its step (the route's "c<q>+<q>": their mobs mixed) is about to be taken
		-- near you (2026-11-25 in game, the owner, at the Crossroads: "you have me farming plainstriders without picking
		-- up the other quests when some of these mob groups overlap, I could be doing 3 quests at the same time"; the
		-- beaks were pulled ahead of Raptor Thieves' and Thork's accepts, the route's step for all three after them)
		local function waitsForMates(l, upto)
			local g = l.i and steps.grp[l.i]
			if not g then return false end
			local mates, j = {}, l.i
			while j > 1 and steps.grp[j - 1] == g do j = j - 1 end
			while steps.grp[j] == g do mates[math.floor(steps.kq[j] / 8192)] = true; j = j + 1 end
			for k = 1, upto - 1 do
				local e = list[k]
				for _, q in ipairs(e.quests or {}) do
					if mates[q] and not log[q] and e.where then
						local y = ns.ArrowBearing(e.where)
						if y and y <= MATE_NEAR then return true end
					end
				end
			end
			return false
		end
		-- ...nor ahead of a quest to take right here: what you'll do out there is taken before you head out (2026-11-25 in
		-- game, the owner: "We should really be collecting what we can / what we intend to do in each area before we
		-- head out")
		local takeHere = false
		local f1 = list[1]
		if first and first <= HUB_NEAR and (f1.st.k == "a" or f1.does) then
			for _, d in ipairs(f1.does or { f1.st }) do if d.k == "a" then takeHere = true end end
		end
		for i = 2, takeHere and 1 or #list do   -- (the pass's 8: what the play-through has always measured, 2026-12-04)
			local l = list[i]
			-- (not one done as you go: its step is for finishing it, after the rest of the zone)
			if l.st.k == "c" and not l.special and not l.spread and l.where and not waitsForMates(l, i) then
				local y = ns.ArrowBearing(l.where)
				if y and (y <= NEAR_OBJ or (first and first >= TAKE_FAR and y <= OBJ_WIDE and y < first / 4)) and (not first or y < first) and (not py or y < py) then pick, py = i, y end
			end
		end
		if pick then
			local l = table.remove(list, pick)
			l.why = "right here: do it on the way"
			l.pull = (py <= NEAR_OBJ) and NEAR_OBJ or OBJ_WIDE
			table.insert(list, 1, l)
		end
	end
	-- (a hold begun here: the list again with it, as the next pass would have it, so the first answer is the one that
	-- stays; 2026-12-02, the play-through: the second pass merged a spot's objectives otherwise)
	if ns.GuideHoldNote and ns.GuideHoldNote(list[1]) and not holdAgain then
		holdAgain = true
		local out = ns.GuideSteps(n)
		holdAgain = false
		return fromCache({ list = out }, want)
	end
	-- while you're here (release plan 8c): a later step right beside you, an objective of a quest you carry (within
	-- NEAR_OBJ yards) or a giver the route has you visit later (NEAR_GIVER), so you don't walk back for it
	local shown = {}   -- (the pass's 8: limited to the Next box's 3, a Human took 1.6 h longer to 60; 2026-12-04)
	for k = 1, #list do for _, q in ipairs(list[k].quests or {}) do shown[q] = true end end
	local nearby
	for _, t in ipairs(order) do
		if not shown[t.st.q] and (t.st.k == "c" or (t.st.k == "a" and t.key == (here or "?"))) then
			local title, sub, w = ns.GuideText(t.st, log[t.st.q])
			local yards = w and ns.ArrowBearing and ns.ArrowBearing(w)
			if yards and yards <= (t.st.k == "c" and NEAR_OBJ or NEAR_GIVER) and (not nearby or yards < nearby.yards) then
				nearby = { st = t.st, title = title, sub = sub, where = w, yards = yards }
			end
		end
	end
	cache = { n = n, list = list, nearby = nearby, todo = todo, legs = legs, chosen = chosen, best = best,
		cls = { clsHere, clsAway, clsLater }, visit = order.visit, held = held }
	sayHeld(held, chosen)
	return fromCache(cache, want)
end

-- the steps the last pass found, never a pass of its own (the map and the minimap, drawn often: a pass is the Next
-- box's, a frame at a time): {} until there's one
function ns.GuideStepsCached(n)
	if not ns.GuideOn() then return {} end
	local c = cache or showing
	-- (nothing worked out yet, a first look: the one pass. The stutter was a pass for every look: the cache short of 8)
	if not c then return ns.GuideSteps(n) end
	return fromCache(c, math.min(n or 3, c.n))
end
-- the steps yours to do now, as the last pass had them ({ {st, ...}, ... } or nil: Bags.lua, what quests still need)
-- (cache or showing: while a pass runs a frame at a time, the steps on show; 2026-12-05, the review: with cache alone,
-- mid-pass the bags stopped keeping route quests' items and the cleanup could offer a quest the guide sends you to)
function ns.GuideTodo() local c = cache or showing; return c and c.todo end

-- your class's quests on the route, in its order (Details > Class quests, Classes.lua): { {q, name, lvl, from, done,
-- inLog, now}, ... }. from: the level the guide offers it at (state(): CLASS_AHEAD); now: a step of it is yours to do
-- now, as the last pass had it
function ns.GuideClassQuests()
	local S, out, seen = parse(), {}, {}
	local now = {}
	local c = cache or showing
	for _, b in ipairs(c and c.cls or {}) do
		for _, t in ipairs(b) do if t.key == "class" then now[t.st.q] = true end end
	end
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = true end
	for i = 1, S.n do
		local leg = math.floor(S.kq[i] % 8192 / 4)
		local q = math.floor(S.kq[i] / 8192)
		if legClass[leg] and not (ns.ClassIn and not ns.ClassIn(legClass[leg])) and not seen[q] then
			for _, a in ipairs(S.alts[i] or { q }) do seen[a] = true end
			local Q = ns.Quest(q)
			local lvl = ns.QuestLevelOf(q) or 0
			local req = Q and Q.req or 1
			local from = lvl
			for l = 1, 60 do
				if l >= req and lvl <= l + (l < CLASS_LOW_UNDER and CLASS_AHEAD_LOW or CLASS_AHEAD) then from = l; break end
			end
			local done, inLog, isNow = false, false, false
			for _, a in ipairs(S.alts[i] or { q }) do
				if ns.QuestDone(a) then done = true end
				if log[a] then inLog = true end
				if now[a] then isNow = true end
			end
			out[#out + 1] = { q = q, name = Q and Q.name or ("Quest " .. q), lvl = lvl, from = from, done = done,
				inLog = inLog, now = isNow }
		end
	end
	return out
end

-- each of a quest's steps on your path and what the guide makes of it now: { "a:todo", "t:skip", ... } (the
-- play-through's diagnosis of route quests it passed over, 2026-11-25)
function ns.GuideStepStates(q)
	local S, out = parse(), {}
	local log = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do log[e.id] = e end
	local level, skipped = UnitLevel and UnitLevel("player") or 1, skips()
	for i = 1, S.n do
		local kl = S.kq[i] % 8192
		local leg = math.floor(kl / 4)
		local hit = math.floor(S.kq[i] / 8192) == q
		for _, a in ipairs(S.alts[i] or {}) do if a == q then hit = true end end
		if hit and not ((legRace[leg] and ns.RaceIn and not ns.RaceIn(legRace[leg])) or (legClass[leg] and ns.ClassIn and not ns.ClassIn(legClass[leg]))) then
			local st = resolve({ k = KINDS[kl % 4], q = math.floor(S.kq[i] / 8192), leg = leg, grp = S.grp[i], alts = S.alts[i], cls = legClass[leg] },
				log, level, skipped)
			out[#out + 1] = st.k .. ":" .. state(st, log, level, skipped) .. (spareOn[q] and "" or (S.spare[q] and ":spareoff" or ""))
		end
	end
	return out
end

-- mount money (2026-11-24, the owner: the gold path is "to help players get their level 40 and 60 mount money"; "Farm
-- stops when behind"; "1000g (Classic)" at 60): your goal's gold for the mount at 40 (Goldfang's goal, 100g by
-- default) and settings.goal60 (1,000g) at 60. Since 2026-11-25 the Mount money toggle on either route (ns.MountMoney)
local FARM_WINDOW = 5   -- levels before 40: when farming for the mount pays (the best farms are near it); for 60, at 60
-- (ns.SetGoal60 and ns.MountTargets: Common.lua)

-- the gold the route's quests still to come pay (their money, rewards and their kills' loot: Quests.lua's gv) before you
-- reach a level (61: all of it); yours only (your race's starting zone, your class, spare quests that are on)
-- (each hand-in's quest, its level and its gold, once per route read: the Next box's mount line asked after every guide
-- pass, and each time this went through all the route's steps unpacking each quest, 528 of the 1,190 samples of a pass's
-- end in the dry run with the owner's data; 2026-12-04, the owner's profiler, Goldfang Guide spikes to 232 ms)
local goldFor, goldQ, goldLvl, goldGv
local function goldToCome(before)
	local S = parse()
	if goldFor ~= S then
		goldFor, goldQ, goldLvl, goldGv = S, {}, {}, {}
		local seen = {}
		for i = 1, S.n do
			local kl = S.kq[i] % 8192
			local leg = math.floor(kl / 4)
			local q = math.floor(S.kq[i] / 8192)
			if kl % 4 == 2 and not seen[q]
				and not (legRace[leg] and ns.RaceIn and not ns.RaceIn(legRace[leg]))
				and not (legClass[leg] and ns.ClassIn and not ns.ClassIn(legClass[leg])) then
				seen[q] = true
				local Q = ns.Quest(q)
				local k = #goldQ + 1
				goldQ[k], goldLvl[k], goldGv[k] = q, ns.QuestLevelOf(q) or false, Q and (Q.gv or Q.money) or 0
			end
		end
	end
	local sum = 0
	for k = 1, #goldQ do
		local q, lvl = goldQ[k], goldLvl[k]
		if lvl and lvl < before and goldGv[k] > 0 and not (S.spare[q] and not spareOn[q]) and not ns.QuestDone(q) then
			sum = sum + goldGv[k]
		end
	end
	return sum
end
ns.GuideGoldToCome = goldToCome   -- (Gold.lua: mount progress)

-- (ns.FarmFor, what to farm at a level: Gold.lua)

-- a farm stop when you're behind for a mount: the gold you have and the route's quests will pay by then short of it,
-- in the last FARM_WINDOW levels before 40, or at 60 for the epic one. The special step, or nil. money: Mount money on
-- (2026-11-25: was the Gold and Balanced paths)
-- (2026-11-29, the owner: "yes switch them, cap at an hour": how short you are is the companion's measured figure when it
-- has your goal (ns.MountProgress, the one the Gold page, Today and the Next box show), and a stop is about an hour of
-- farming: its clock starts when you're at the spot (FARM_NEAR), and it's done after FARM_SECS there or an hour's worth
-- of gold made, whichever comes first. One a level before 40; at 60, one a day)
local FARM_SECS, FARM_NEAR = 3600, 400
local function money(c) return ns.UI and ns.UI.Plain(ns.MoneyShort(c)) or tostring(c) end
local function farmDone()
	if not ns.db then return {} end
	ns.db.farmDone = ns.db.farmDone or {}
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.farmDone[me] = ns.db.farmDone[me] or {}
	return ns.db.farmDone[me]
end
function ns.FarmDue(level, money_on)
	if not money_on then return nil end
	local key = level >= 60 and ("farm60:" .. date("%Y-%m-%d")) or ("farm" .. level)
	if ns.travelSkip and ns.travelSkip["farm" .. level] then return nil end   -- (skipped: not again this level)
	if farmDone()[key] then return nil end
	local have = GetMoney and GetMoney() or 0
	for _, m in ipairs(ns.MountTargets()) do
		local due = (m.level == 60 and level >= 60) or (level < m.level and level >= m.level - FARM_WINDOW)
		if due then
			local mp = ns.MountProgress and ns.MountProgress()
			local short
			if mp and mp.measured and mp.level == m.level then short = mp.short
			else short = m.gold - have - goldToCome(m.level == 60 and 61 or m.level) end
			if short <= 0 then return nil end
			local f = ns.FarmFor(level)
			if not (f and f.gph and f.gph > 0) then return nil end
			-- the hour's clock: from when you're at the spot (anywhere, if it has none), this session
			local s = ns.session
			local run = s and s.farmRun
			if s and not (run and run.key == key) then
				run = nil
				local area, x, y = myArea()
				local d = (f.x and area and x) and ns.YardsBetween
					and ns.YardsBetween({ area = area, x = x, y = y }, { area = f.area, x = f.x, y = f.y })
				if not f.x or (d and d <= FARM_NEAR) then
					run = { key = key, t = time(), earned = (ns.SessionEarned and ns.SessionEarned()) or 0 }
					s.farmRun = run
				end
			end
			local goal = math.min(short, f.gph)   -- an hour's worth (or what's short, if less)
			local made, secs = 0, 0
			if run then
				made = math.max(0, ((ns.SessionEarned and ns.SessionEarned()) or 0) - run.earned)
				secs = time() - run.t
				if secs >= FARM_SECS or made >= goal then
					farmDone()[key] = true
					if s then s.farmRun = nil end
					if ns.Print then
						ns.Print(string.format("farm stop done: +%s in %d min%s.", money(made), math.floor(secs / 60 + 0.5),
							short - made > 0 and string.format(" · still about %s short of your level %d mount", money(short - made), m.level)
								or ""))
					end
					return nil
				end
			end
			local hrs = short / f.gph
			local zone = ns.ZoneName and ns.ZoneName(f.area) or ""
			local verb = f.kind == "M" and "Mine " or f.kind == "H" and "Gather " or "Farm "
			local what = f.kind == "mob" and (f.name .. (f.skin and ", skinning them," or "")) or (f.name .. " in " .. zone)
			local left = math.max(1, math.floor((FARM_SECS - secs) / 60 + 0.5))
			return { title = verb .. what .. " for your mount" .. (goal < f.gph and "" or " (about an hour)"),
				sub = string.format("%s %.0f, %.0f", zone, f.x or 0, f.y or 0)
					.. (run and string.format(" · %d min left · +%s of ~%s", left, money(made), money(goal)) or ""),
				where = f.x and { area = f.area, x = f.x, y = f.y, who = f.kind == "mob" and f.name or nil,
					npc = f.kind == "mob" or nil } or nil,
				why = string.format("%s short of your level %d mount: an hour here makes ~%s (%s in all at this pace; "
					.. "a stop is about an hour, the next comes %s)", money(short), m.level, money(f.gph),
					hrs >= 1 and string.format("~%.1f h", hrs) or string.format("~%d min", math.floor(hrs * 60 + 0.5)),
					level >= 60 and "tomorrow" or "at your next level"),
				skipKey = "farm" .. level }
		end
	end
	return nil
end
ns.FarmDoneReset = function() if ns.db then ns.db.farmDone = nil end; if ns.session then ns.session.farmRun = nil end end   -- (tests)

-- items in your bags that start a quest you don't have yet: { {item, q}, ... } (the game says which: a quest item's
-- questID, and isActive once you have the quest)
questStarters = function(log)
	local out = {}
	local C = C_Container
	if not (C and C.GetContainerNumSlots and C.GetContainerItemQuestInfo and C.GetContainerItemID) then return out end
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, C.GetContainerNumSlots(bag) or 0 do
			local info = C.GetContainerItemQuestInfo(bag, slot)
			local q = info and info.questID
			if q and q > 0 and not info.isActive and not log[q] and not ns.QuestDone(q) then
				out[#out + 1] = { item = C.GetContainerItemID(bag, slot), q = q }
			end
		end
	end
	return out
end

-- a quest in your log ready to hand in: done, or with nothing to do but the hand-in (2026-11-24 in game: A Simmering
-- Storm, "bring the orb to Rezlak", has no objectives and the game never calls it complete; it read "Drop")
function ns.ReadyToHandIn(e)
	if not e then return false end
	if e.complete then return true end
	if not (type(e.objectives) == "table" and #e.objectives == 0) then return false end
	-- (and the data agrees it has nothing to do: not one whose objectives the game hasn't sent yet)
	local Q = ns.Quest and ns.Quest(e.id)
	local o = Q and Q.obj
	return Q ~= nil and not (o and ((o[1] and #o[1] > 0) or (o[2] and #o[2] > 0) or (o[3] and #o[3] > 0)))
end

-- quest log cleanup (release plan 8c, 2026-11-17): the quests in your log the guide won't use, { {entry, why}, ... }:
-- ones it has no step for, and grey ones (no XP left) whose objectives and hand-in aren't on the map you're on
-- (ns.QuestLogMax: Common.lua)

local LOG_NEAR_FULL = 3   -- free slots: from here on, the cleanup also suggests what to drop to make room

-- the quests the guide's last pass has you doing (cache.todo and the class lists): never offered for dropping as
-- over-levelled (2026-11-28: on a route that kept a grey class quest, Forged Steel at level 16, the guide sent you to its
-- objectives and the cleanup offered to drop it, so the play-through took it and dropped it 4,406 times)
local function sending()
	local out = {}
	local c = cache or showing
	if not c then return out end
	for _, t in ipairs(c.todo or {}) do if t.st and t.st.k ~= "a" then out[t.st.q] = true end end
	for _, list in ipairs(c.cls or {}) do
		for _, t in ipairs(list) do if t.st and t.st.k ~= "a" then out[t.st.q] = true end end
	end
	return out
end

function ns.GuideUnneeded(entries)
	parse()
	local level = UnitLevel and UnitLevel("player") or 1
	local here = myArea()
	local out = {}
	entries = entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}
	for _, e in ipairs(entries or (ns.QuestLogEntries and ns.QuestLogEntries()) or {}) do
		local lvl = ns.QuestLevelOf(e.id) or e.level
		local w = ns.ReadyToHandIn(e) and ns.GuideWhere({ k = "t", q = e.id }, e)
		if w and here and w.area == here then
			-- (never one ready to hand in on this map: 2026-11-24, The Adventurer, done, Brakk in front of you, read "Drop")
		elseif not inGuide[e.id] then
			out[#out + 1] = { e = e, why = "not on Goldfang's route" }
		elseif lvl and grey(lvl, level) and ns.GuidePath() ~= "all" then   -- (the completionist keeps them)
			local w = ns.GuideWhere({ k = e.complete and "t" or "c", q = e.id }, e)
			if not (w and here and w.area == here) then
				out[#out + 1] = { e = e, why = "gray: no XP left in it, and it's elsewhere" }
			elseif not ns.ReadyToHandIn(e) and not neededLater()[e.id] and not inClass[e.id] and not sending()[e.id] then
				-- (on this map too, once the guide no longer sends you to it: its objectives aren't right here, LOW_NEAR;
				-- never one a quest to come needs. 2026-11-27, the owner, as for the levelling route above)
				local y = ns.ArrowBearing and ns.ArrowBearing(w)
				if not (y and y <= LOW_NEAR) then
					out[#out + 1] = { e = e, why = "over-leveled: gray now, the leveling route won't do it", over = true }
				end
			end
		end
	end
	-- the log nearly full (2026-11-23, the owner: "yes do all 4": suggest what to drop): grey ones first, then the one
	-- whose turn comes furthest along the route; never one that's done (hand it in), nor one a quest still to come needs
	if #out == 0 and #entries >= ns.QuestLogMax() - LOG_NEAR_FULL then
		local needed = {}
		for id in pairs(inGuide or {}) do
			local Q = ns.Quest(id)
			if Q and not ns.QuestDone(id) then
				for _, p in ipairs(Q.pre or {}) do needed[p] = true end
				for _, p in ipairs(Q.pre1 or {}) do needed[p] = true end
			end
		end
		local grey_, far, farAt = nil, nil, -1
		for _, e in ipairs(entries) do
			if not e.complete and not needed[e.id] then
				local lvl = ns.QuestLevelOf(e.id) or e.level
				if lvl and grey(lvl, level) then grey_ = grey_ or e end
				local at = ns.GuideOrder and ns.GuideOrder(e.id) or math.huge
				if at > farAt then far, farAt = e, at end
			end
		end
		if grey_ then
			out[#out + 1] = { e = grey_, why = "your log is nearly full: gray, no XP left in it" }
		elseif far then
			out[#out + 1] = { e = far, why = "your log is nearly full: its turn comes furthest along the route" }
		end
	end
	return out
end

-- dropping a quest takes two clicks on the Next box (2026-11-23, the owner: "use the two-click confirm"; the game's
-- own "Abandon quest?" popup, shown from an addon, can taint Blizzard's later popups): the first asks ("Yes, drop
-- it"), the second within DROP_ASK seconds drops it; anything else, or waiting, keeps it
local DROP_ASK = 10
local dropAsk
function ns.DropPending(questID)
	return dropAsk ~= nil and dropAsk.id == questID and time and (time() - dropAsk.at) <= DROP_ASK or false
end
function ns.AbandonAsk(questID)
	if not questID then return end
	if not ns.DropPending(questID) then
		dropAsk = { id = questID, at = time and time() or 0 }
		if C_Timer and C_Timer.After then
			C_Timer.After(DROP_ASK + 0.5, function() if ns.RefreshTracker then pcall(ns.RefreshTracker) end end)
		end
	else
		dropAsk = nil
		if C_QuestLog and C_QuestLog.SetSelectedQuest and C_QuestLog.SetAbandonQuest and C_QuestLog.AbandonQuest then
			C_QuestLog.SetSelectedQuest(questID)
			C_QuestLog.SetAbandonQuest()
			C_QuestLog.AbandonQuest()
		elseif GetQuestLogIndexByID and SelectQuestLogEntry and SetAbandonQuest and AbandonQuest then
			local i = GetQuestLogIndexByID(questID)
			if not i or i == 0 then return end
			SelectQuestLogEntry(i)
			SetAbandonQuest()
			AbandonQuest()
		end
	end
	if ns.RefreshTracker then ns.RefreshTracker() end
end

-- /gf cleanup: the list in chat
function ns.GuideCleanup()
	local list = ns.GuideUnneeded()
	if not ns.Print then return end
	local n = #(ns.QuestLogEntries and ns.QuestLogEntries() or {})
	if #list == 0 then
		ns.Print(string.format("Quest log %d/%d: the guide uses everything in it.", n, ns.QuestLogMax()))
		return
	end
	ns.Print(string.format("Quest log %d/%d: %d the guide won't use (click \"Drop\" in the Next box, then again to confirm):",
		n, ns.QuestLogMax(), #list))
	for _, u in ipairs(list) do ns.Print("  [" .. (u.e.level or "?") .. "] " .. (u.e.title or u.e.id) .. ": " .. u.why) end
end

-- Details > Guide (release plan 8c, the full step list): what's next, the zone you're in step by step (skipped ones to
-- bring back), and the route's zones in order (click one to go there); undo the last skip
local GREY, WHITE = "|cff8d8b85", "|cffffffff"

-- a quest left out on all your characters stays out (2026-11-22 review: unskipping one said yes and changed nothing): it
-- says so, and returns false, "left out"; the guide's question about a quest you bring back is dropped
function ns.GuideUnskip(q)
	local t, L = skips(), leftOut()
	local back = {}
	if q then
		rawset(t, q, nil)
		back[1] = q
	else   -- the last one skipped
		local last, at = nil, -1
		for k, v in pairs(t) do
			local n = type(v) == "number" and v or 0
			if n > at then last, at = k, n end
		end
		if not last then return false end
		local when = t[last]
		for k, v in pairs(t) do if v == when then back[#back + 1] = k end end   -- (a step in one spot was skipped as one)
		for _, k in ipairs(back) do t[k] = nil end
	end
	local out = {}
	for _, k in ipairs(back) do
		if L.ask == k then L.ask = nil end
		if L.out[k] then out[#out + 1] = k end
	end
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
	if #out == #back then
		if ns.Print then
			local Q = ns.Quest and ns.Quest(out[1])
			ns.Print("Guide: " .. (Q and Q.name or ("quest " .. out[1])) .. " is left out on all your characters (Details > Guide brings it back).")
		end
		return false, "left out"
	end
	return true
end

-- how many quests are left out on all your characters (/gf guide reset says so: it doesn't bring them back)
function ns.GuideLeftOutCount()
	local n = 0
	for _ in pairs(leftOut().out) do n = n + 1 end
	return n
end

function ns.GuideFocus(area)
	local t, me = stays()
	t[me] = area
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
end

function ns.GuideItems()
	if not ns.GuideOn() then
		return { { title = "The leveling guide is off", sub = ns.SettingPath("guide", "Leveling guide") ..
			" (no guide at 60 or on a bank character)" } }
	end
	local list = ns.GuideSteps(3)
	local c = cache or {}
	local items = { { header = "Next" } }
	for i, l in ipairs(list) do
		items[#items + 1] = { title = l.title, sub = (l.sub or "") .. (l.why and ("  ·  " .. l.why) or ""),
			pill = i == 1 and "now" or nil, pillStyle = "warn" }
	end
	local near = c.nearby
	if near then
		items[#items + 1] = { title = "While you're here: " .. (near.title or ""), sub = string.format("%s · %s", ns.YardsText(near.yards), near.sub or "") }
	end
	local refresh = function() if ns.RefreshDetails then ns.RefreshDetails() end end
	local ask = ns.GuideLeaveAsk()
	if ask then
		items[#items + 1] = { title = "Leave " .. ask.name .. " out from now on?", sub = string.format(
			"Skipped %d times. Yes: left out on all your characters", ask.skips),
			onClick = function() ns.GuideLeaveOut(true); refresh() end, click = "Click: yes, leave it out." }
		items[#items + 1] = { title = "Keep " .. ask.name, sub = "No: it stays in the guide, and isn't asked again",
			onClick = function() ns.GuideLeaveOut(false); refresh() end }
	end
	local undo = false
	for _, v in pairs(skips()) do if v then undo = true break end end
	if undo then
		items[#items + 1] = { title = "Undo the last skip", sub = "Brings back the last step you skipped",
			onClick = function() ns.GuideUnskip(); refresh() end }
	end
	local pinned = stays()[ns.PlayerName and ns.PlayerName() or "?"]
	if pinned then
		items[#items + 1] = { title = "Follow the route again", sub = "You picked " .. (ns.ZoneName(pinned) or "a zone"),
			onClick = function() ns.GuideFocus(nil); refresh() end }
	end
	-- your class quests, then the zone you're doing, step by step
	local chosen = c.chosen
	local clsN = 0
	for _, b in ipairs(c.cls or {}) do clsN = clsN + #b end
	if clsN > 0 then
		items[#items + 1] = { header = "Class quests and training  " .. GREY .. clsN .. " steps|r" }
		for _, b in ipairs(c.cls) do
			for _, t in ipairs(b) do
				local title, sub = (t.special and t.special.title), (t.special and t.special.sub)
				if not t.special then title, sub = ns.GuideText(t.st, nil) end
				items[#items + 1] = { title = title, sub = sub }
			end
		end
	end
	if chosen and chosen.area then
		local here = {}
		for _, t in ipairs(c.todo or {}) do if t.key == chosen.key then here[#here + 1] = t end end
		items[#items + 1] = { header = (ns.ZoneName(chosen.area) or "This zone") .. "  " .. GREY .. #here .. " steps left|r" }
		for i, t in ipairs(here) do
			if i > 60 then
				items[#items + 1] = { title = GREY .. "+ " .. (#here - 60) .. " more|r" }
				break
			end
			local title, sub = ns.GuideText(t.st, nil)
			items[#items + 1] = { title = title, sub = sub }
		end
	end
	-- what you skipped, newest first (click one to bring it back)
	local sk = {}
	for q, v in pairs(skips()) do if v then sk[#sk + 1] = { q = q, at = type(v) == "number" and v or 0 } end end
	table.sort(sk, function(a, b) return a.at > b.at end)
	if #sk > 0 then
		items[#items + 1] = { header = "Skipped  " .. GREY .. #sk .. "|r" }
		for i, x in ipairs(sk) do
			if i > 30 then break end
			local Q, q = ns.Quest(x.q), x.q
			items[#items + 1] = { title = GREY .. (Q and Q.name or ("quest " .. q)) .. "|r",
				sub = Q and Q.zone and ns.ZoneName(Q.zone) or "", pill = "skipped", pillStyle = "mute",
				click = "Click: bring it back.", onClick = function() ns.GuideUnskip(q); refresh() end }
		end
	end
	-- left out on all your characters (you said yes after skipping it twice)
	local lo = {}
	for q, at in pairs(leftOut().out) do lo[#lo + 1] = { q = q, at = type(at) == "number" and at or 0 } end
	table.sort(lo, function(a, b) return a.at > b.at end)
	if #lo > 0 then
		items[#items + 1] = { header = "Left out on all your characters  " .. GREY .. #lo .. "|r" }
		for i, x in ipairs(lo) do
			if i > 30 then break end
			local Q, q = ns.Quest(x.q), x.q
			items[#items + 1] = { title = GREY .. (Q and Q.name or ("quest " .. q)) .. "|r",
				sub = Q and Q.zone and ns.ZoneName(Q.zone) or "", pill = "left out", pillStyle = "mute",
				click = "Click: bring it back.", onClick = function() ns.GuideLeaveOut(false, q); refresh() end }
		end
	end
	-- the route: each zone with what's left in it, in route order
	local zones = {}
	for _, L in pairs(c.legs or {}) do zones[#zones + 1] = L end
	table.sort(zones, function(a, b) return a.first < b.first end)
	if #zones > 0 then
		items[#items + 1] = { header = "The route  " .. GREY .. #zones .. " zones|r" }
		for _, L in ipairs(zones) do
			local mark = (chosen and L.key == chosen.key) and "now" or (c.best and L.key == c.best.key and "best") or nil
			items[#items + 1] = { title = (ns.ZoneName(L.area) or "?"), sub = string.format("%d quests · %s", L.n,
				ns.UI and ns.UI.Plain(ns.MoneyShort(L.gold)) or tostring(L.gold)), pill = mark, pillStyle = mark == "now" and "warn" or "good",
				click = "Click: go there next.", onClick = function() ns.GuideFocus(L.area); refresh() end }
		end
	end
	-- the nearest service: what /gf near did, a click each (2026-12-03, the owner: "i dont expect many users to use
	-- commands at all the ui needs to be good and clear"). The arrow goes there, and back to the guide once you are
	if ns.Near then
		items[#items + 1] = { header = "Find the nearest", note = "click: the arrow points there, then back to the guide" }
		for _, x in ipairs({ { "repair", "Repair" }, { "inn", "Innkeeper" }, { "flight", "Flight master" },
			{ "trainer", "Your class trainer" }, { "mail", "Mailbox" }, { "food", "Food and drink" }, { "bank", "Bank" },
			{ "ah", "Auction house" } }) do
			local kind = x[1]
			items[#items + 1] = { title = x[2], click = "Click: the arrow to the nearest.",
				onClick = function() ns.Near(kind); refresh() end }
		end
	end
	return items
end

-- grinding when the route has nothing for your level: the level the next accept step opens at, and where to grind (the
-- companion's best mob farm for gold an hour if it has one, else the nearest mobs of your level on this map)
-- (held: the level the first quest held for a camp over you is offered again, GuideSteps: no grinding past it)
function ns.GrindDue(level, here, held)
	local S = parse()
	local next
	for i = 1, S.n do
		if S.kq[i] % 4 == 0 then   -- an accept
			local q = math.floor(S.kq[i] / 8192)
			local lvl = ns.QuestLevelOf(q)
			if lvl and lvl > level + RED_GAP and not ns.QuestDone(q) and (not next or lvl < next) then next = lvl end
		end
	end
	-- the route's quests all done short of 60: grind a level at a time (2026-11-25, the play-through: every race ran out
	-- of route at 56 and the guide went blank)
	local done = not next
	if done and level >= 60 then return nil end
	local target = done and level + 1 or next - RED_GAP
	if held and held > level and held < target then target, done = held, false end
	local me = ns.PlayerName and ns.PlayerName() or "?"
	local farm = ns.BestFarm and ns.BestFarm(me)
	local where, what
	if farm and farm.name then
		what = string.format("%s in %s, ~%s an hour", farm.name, farm.zone or "?", ns.UI and ns.UI.Plain(ns.MoneyShort(farm.gph or 0)) or "")
		local n = farm.npc and ns.QNpc(farm.npc)
		if n then
			for area, pts in pairs(n.spawns or {}) do where = where or { area = area, x = pts[1], y = pts[2], who = n.name, npc = true, whoId = n.id } end
		end
	elseif here then   -- the nearest mob of your level here (Quests.lua's hostile NPCs)
		local _, px, py = myArea()
		local bd
		for id in ns.Rows(ns.qdb and ns.qdb.npcs) do
			local n = ns.QNpc(id)
			if n and not n.f and n.min and n.min <= level + 1 and (n.max or n.min) >= level - 1 then
				local pts = n.spawns and n.spawns[here]
				for i = 1, pts and #pts - 1 or 0, 2 do
					local d = px and ((pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2) or 0
					if not bd or d < bd then
						bd, where = d, { area = here, x = pts[i], y = pts[i + 1], who = n.name, npc = true, whoId = n.id }
						what = string.format("%s (level %d%s)", n.name, n.min, (n.max and n.max ~= n.min) and ("-" .. n.max) or "")
					end
				end
			end
		end
	end
	return { title = "Grind to level " .. target, where = where,
		sub = what and (what .. (where and string.format(" · %s %.0f, %.0f", ns.ZoneName(where.area) or "", where.x, where.y) or "")) or "",
		why = done and "the route's quests are done: grind (or run dungeons) to 60"
			or string.format("no quests on the route for your level: the next open at %d", target) }
end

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
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
end

-- the spells your class trainer teaches that you could learn now and don't know (2026-11-22 in game: a level 3 warlock
-- at Nartok wasn't told to train Immolate: level 1 spells were left out, and the step went by the level Goldfang first
-- saw you). From Quests.lua's trainSpells ("level:copper:spell[:races]"), checked against your spellbook; a spell the
-- trainer showed you don't need (Forever's list differs) is passed over (ns.TrainerSeen). { {id, level, cost}, ... }
local function knows(id)
	if IsPlayerSpell then return IsPlayerSpell(id) end
	if IsSpellKnown then return IsSpellKnown(id) end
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
local function spellbook()
	if book then return book end
	book = {}
	if not (GetNumSpellTabs and GetSpellTabInfo and GetSpellBookItemName) then return book end
	for t = 1, GetNumSpellTabs() or 0 do
		local _, _, offset, count = GetSpellTabInfo(t)
		for i = (offset or 0) + 1, (offset or 0) + (count or 0) do
			local name, sub = GetSpellBookItemName(i, BOOKTYPE_SPELL or "spell")
			if name then book[name] = math.max(book[name] or 0, rankOf(sub)) end
		end
	end
	return book
end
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
local function missingRecorded(own, shipped, upTo)
	local out, top = {}, 0
	local function row(k, v, marks)
		local name, sub = k:match("^(.-)|(.*)$")
		local lv, c, rest = v:match("^(%d+):(%d+):?(.*)$")
		lv = tonumber(lv)
		if not (name and lv) or SERVICE_KINDS[sub] then return end   -- (a row read the wrong way round: serviceInfo)
		top = math.max(top, lv)
		-- ("u": the character who read it knew it; what it needs first follows, "u:a;b")
		local used = rest == "u" or rest:sub(1, 2) == "u:"
		local reqs = used and rest:sub(3) or rest
		local ok = lv <= upTo and not (used and marks) and not knowsNamed(name, sub)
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
	if rec or shipped then out, top = missingRecorded(rec, shipped, upTo) end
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
ns.TrainerServiceInfo = serviceInfo   -- (tests)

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
	local any = false
	for k, kind in pairs(listed) do if kind == "available" and k:find("|", 1, true) then any = true; break end end
	if not any and next(listed) then
		ns.db.trainSkip = ns.db.trainSkip or {}
		ns.db.trainSkip[me] = UnitLevel and UnitLevel("player") or 1
		return
	end
	ns.db.trainIgnore = ns.db.trainIgnore or {}
	ns.db.trainIgnore[me] = ns.db.trainIgnore[me] or {}
	for _, m in ipairs(ns.TrainMissing(UnitLevel and UnitLevel("player") or 1) or {}) do
		local name = m.id and ns.SpellName(m.id)   -- (the Classic list's: a recorded one is the trainer's own)
		local sub = GetSpellSubtext and GetSpellSubtext(m.id) or ""
		local kind = name and listed[name .. "|" .. sub]
		if name and kind == nil then kind = listed[name] end
		if name and (kind == nil or kind == "used") then ns.db.trainIgnore[me][m.id] = true end
	end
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
	local ago = rec and (ns.Ago and ns.Ago(rec.at) or "a while")
	if rec and mineRec(rec) then
		ns.Print(string.format("Training: your trainer's list, %d spells, recorded %s ago%s.", n, ago,
			more > 0 and string.format("; %d more from %s", more, others) or ""))
	elseif rec then
		ns.Print(string.format("Training: %s, %d spells, recorded %s ago.", others, n + more, ago))
	elseif shipped then
		ns.Print(string.format("Training: %s, %d spells (open your class trainer once for your own).", others, more))
	else
		ns.Print("Training: no list from your trainer yet (open your class trainer once); going by the Classic list.")
	end
	if (rec or shipped) and top < 60 and trainList() then
		ns.Print(string.format("Past level %d: the Classic list.", top))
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
		ns.Print(string.format("Last trainer window: %s ago, %d lines, %d spells read, %s, available ones %s.",
			ns.Ago and ns.Ago(r.at) or "?", r.n or 0, r.rows or 0, (r.ours or r.here) and "your class trainer" or "not taken for your class trainer",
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
		if n == 0 or not newer then return nil end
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
	local kind = "Class" .. file:sub(1, 1) .. file:sub(2):lower()
	local where, yards = nil, nil
	if ns.NearestService then where, yards = ns.NearestService(kind) end
	local money = ns.UI and ns.UI.Plain(ns.MoneyShort(cost)) or tostring(cost)
	local what = #names > 0 and (table.concat(names, ", ") .. (n > #names and string.format(" and %d more", n - #names) or ""))
		or (missing and string.format("%d new spell%s", n, n == 1 and "" or "s")) or string.format("new spells since level %d", t[me])
	local rest = later > 0 and string.format("; %d more for %s once you have it", later,
		ns.UI and ns.UI.Plain(ns.MoneyShort(laterCost)) or tostring(laterCost)) or ""
	return { title = "Train at your class trainer", where = where,
		sub = where and string.format("%s · %s %.0f, %.0f", where.who or "", ns.ZoneName(where.area) or "", where.x, where.y) or "your capital",
		why = string.format("%s, about %s%s (Skip: not now)", what, money, rest),
		here = yards ~= nil and yards <= TRAIN_HERE, behind = level - oldest >= TRAIN_BEHIND, yards = yards }
end

-- is the trainer you're talking to one of your class's? (older quest data, with no spell list to tell by: a weapon
-- master's or riding trainer's window counted as training, 2026-11-23 review.) By its NPC id among your class's
-- trainers; when the data has none, or the game gives no id, yes
function ns.ClassTrainerHere()
	local file = UnitClass and select(2, UnitClass("player"))
	local list = file and ns.ServiceList and ns.ServiceList("Class" .. file:sub(1, 1) .. file:sub(2):lower()) or {}
	local guid = UnitGUID and UnitGUID("npc")
	local npc = guid and tonumber(guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
	if #list == 0 or not npc then return true end
	for _, t in ipairs(list) do if t.id == npc then return true end end
	return false
end

-- ...strictly: the NPC you're talking to is on your class's trainer list (nil when there's no list or no id to go by)
function ns.ClassTrainerNpc()
	local file = UnitClass and select(2, UnitClass("player"))
	local list = file and ns.ServiceList and ns.ServiceList("Class" .. file:sub(1, 1) .. file:sub(2):lower()) or {}
	local guid = UnitGUID and UnitGUID("npc")
	local npc = guid and tonumber(guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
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
			memo, heldStep = nil, nil
			ns.GuideRefreshLater()
		end
		return
	end
	if not ns.db or (IsTradeskillTrainer and IsTradeskillTrainer()) then return end
	if trainList() then
		ns.TrainerSeen()
		ns.GuideInvalidate()
		if ns.GuideChanged then ns.GuideChanged() end
	elseif ns.ClassTrainerHere() then
		ns.TrainedNow()   -- (older quest data: you've trained)
	end
end)

function ns.SetGuidePath(p)
	if not PATH_NAMES[p or ""] then return false end
	migratePaths()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guidePath = ns.db.guidePath or {}
	-- (Levelling kept as chosen, not as nil: 2026-11-25, a character with no route saved is asked for one,
	-- ns.GuideFirstAsk)
	ns.db.guidePath[me] = p
	steps = nil   -- parse the route's steps
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
end

-- Mount money switched (Common.lua's ns.SetMountMoney): the quests after 60 come and go with it
function ns.GuideRouteChanged()
	steps = nil
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
end

-- "as you go" (2026-11-23, the owner: "yes do all 4", from the review of how good guides route: kill objectives in an
-- area you're passing through are done as you meet the mobs, not as a stop of their own): quests in your log, other
-- than the step you're on, with mobs to kill (or to loot their item from) within AS_YOU_GO of you. { {q, text}, ... } or
-- nil, at most 2. The guide's own stop for them goes by itself once their objectives are done
-- (2026-11-24 in game, the owner: "there's no naga in this area why is it saying that": 5% took in the Spitelash on the
-- coast below the Dustwind cliffs; now 3%, about 130 yards in Durotar, and two of their spots that close, not one stray)
local AS_YOU_GO, AS_YOU_GO_SPOTS = 3, 2   -- map percent, spawns
-- who the target button tries, in order (2026-11-27 in game, the owner: "can the target piece try to target anything
-- that we're currently questing for that exist in the area im in? ... if theres a scavenger or a skeleton it would target
-- either"): the step's NPC or mob first, then the mobs of your log's unfinished objectives that live on this map (a
-- kill's mob, a drop's mobs), an objective already done left out. At most TARGET_NAMES
local TARGET_NAMES = 5
local TARGET_NEAR = 300   -- yards: a mob further off isn't one to target from here
-- (2026-11-30, other languages: /targetexact goes by the name the game shows, so on a client not in English each NPC by
-- the name the game showed you for its id, ns.NpcTargetName, and one you haven't seen yet is left out; an NPC the
-- step has no id for, a trainer or a flight master, only on an English client)
function ns.GuideTargetNames(cur)
	local names, seen = {}, {}
	local function add(name)
		if name and name ~= "" and not seen[name] and #names < TARGET_NAMES then seen[name] = true; names[#names + 1] = name end
	end
	local english = ns.EnglishClient()
	if cur and cur.where and cur.where.npc then
		local w = cur.where
		add((w.whoId and ns.NpcTargetName(w.whoId)) or (english and w.who) or nil)
	end
	-- (the mobs your quests need, nearest first and within TARGET_NEAR yards, as the row under the Next box has them:
	-- 2026-12-02 in game, the owner at a Sprung Trap in the Barrens, the button "Target Southsea Brigand", the pirates
	-- by Ratchet, a quest higher in the log, with a Savannah Patriarch 23 yards off: "not the correct targets for the
	-- guide"; they were in the log's order, anywhere on the map, five at most, so the near ones could be left out)
	local area, px, py = myArea()
	if not area then return names end
	local me, near = { area = area, x = px, y = py }, {}
	local function add(name, p)
		if not name or name == "" or seen[name] or not (p and px) then return end
		local yd = ns.YardsBetween and ns.YardsBetween(me, p)
		if not yd or yd > TARGET_NEAR then return end
		seen[name] = true
		near[#near + 1] = { name = name, yards = yd }
	end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local Q = not e.complete and ns.Quest(e.id)
		if Q and Q.obj then
			local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, e.objectives) or {}
			local function done(key, word)   -- (the log's objective for it, or naming it, is finished)
				for i, o in ipairs(e.objectives or {}) do
					if o.done and ((tg[i] and tg[i].key == key) or (o.text and word and o.text:find(word, 1, true))) then return true end
				end
			end
			local function mob(nid, key, word)
				local n = ns.QNpc(nid)
				if n and n.spawns and n.spawns[area] and not done(key, word or n.name) then add(ns.NpcTargetName(nid), nearest(n, area, px, py)) end
			end
			for _, nid in ipairs(Q.obj[1] or {}) do mob(nid, "n" .. nid) end
			for _, iid in ipairs(Q.obj[3] or {}) do
				local it = ns.QItem and ns.QItem(iid)
				for _, nid in ipairs(it and it.npcs or {}) do mob(nid, "i" .. iid, it.name ~= "" and it.name or nil) end
			end
		end
	end
	table.sort(near, function(a, b) return a.yards < b.yards end)
	for _, r in ipairs(near) do if #names < TARGET_NAMES then names[#names + 1] = r.name end end
	return names
end

-- the target row under the Next box (2026-12-01, the owner: "yes build the target buttons"): the step's NPC or mob, then
-- the mobs your quests need, each within ROW_NEAR yards of you, nearest first after the step's: a button each, a click
-- targets that one. { {name, kind = "npc" | "mob", yards}, ... }, at most ROW_MAX
local ROW_NEAR, ROW_MAX = 120, 4
function ns.GuideTargetRow(cur)
	local out, seen = {}, {}
	local area, px, py = myArea()
	if not (area and px) then return out end
	local me = { area = area, x = px, y = py }
	local function add(name, kind, p)
		if not name or name == "" or seen[name] or not p then return end
		local yd = ns.YardsBetween(me, p)
		if not yd or yd > ROW_NEAR then return end
		seen[name] = true
		out[#out + 1] = { name = name, kind = kind, yards = yd }
	end
	local english = ns.EnglishClient()
	local first = 0
	if cur and cur.where and cur.where.npc then
		local w = cur.where
		local k = cur.st and cur.st.k
		add((w.whoId and ns.NpcTargetName(w.whoId)) or (english and w.who) or nil, (k == "a" or k == "t") and "npc" or "mob", w)
		first = #out
	end
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local Q = not e.complete and ns.Quest(e.id)
		if Q and Q.obj then
			local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, e.objectives) or {}
			local function done(key, word)
				for i, o in ipairs(e.objectives or {}) do
					if o.done and ((tg[i] and tg[i].key == key) or (o.text and word and o.text:find(word, 1, true))) then return true end
				end
			end
			local function mob(nid, key, word)
				local n = ns.QNpc(nid)
				if n and n.spawns and n.spawns[area] and not done(key, word or n.name) then
					add(ns.NpcTargetName(nid), "mob", nearest(n, area, px, py))
				end
			end
			for _, nid in ipairs(Q.obj[1] or {}) do mob(nid, "n" .. nid) end
			for _, iid in ipairs(Q.obj[3] or {}) do
				local it = ns.QItem and ns.QItem(iid)
				for _, nid in ipairs(it and it.npcs or {}) do mob(nid, "i" .. iid, it.name ~= "" and it.name or nil) end
			end
		end
	end
	-- (the step's first, the rest nearest first, ROW_MAX in all)
	local rest = {}
	for i = first + 1, #out do rest[#rest + 1] = out[i] end
	table.sort(rest, function(a, b) return a.yards < b.yards end)
	local row = {}
	for i = 1, first do row[#row + 1] = out[i] end
	for _, r in ipairs(rest) do if #row < ROW_MAX then row[#row + 1] = r end end
	return row
end

function ns.GuideAsYouGo()
	if not (ns.GuideOn and ns.GuideOn()) then return nil end
	local area, px, py = myArea()
	if not (area and px) then return nil end
	local cur = ns.GuideSteps(1)[1]
	local skip = {}
	if cur and cur.st then for _, q in ipairs(cur.quests or { cur.st.q }) do skip[q] = true end end
	local out = {}
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local Q = not e.complete and not skip[e.id] and ns.Quest(e.id)
		if Q and Q.obj then
			local ids = {}
			for _, nid in ipairs(Q.obj[1] or {}) do ids[#ids + 1] = nid end
			for _, iid in ipairs(Q.obj[3] or {}) do
				local it = ns.QItem and ns.QItem(iid)
				for _, nid in ipairs(it and it.npcs or {}) do ids[#ids + 1] = nid end
			end
			local close, onMap = 0, false
			for _, nid in ipairs(ids) do
				local n = ns.QNpc(nid)
				local pts = n and n.spawns and n.spawns[area]
				if pts and #pts > 0 then onMap = true end
				for i = 1, #(pts or {}) - 1, 2 do
					if (pts[i] - px) ^ 2 + (pts[i + 1] - py) ^ 2 <= AS_YOU_GO ^ 2 then close = close + 1 end
				end
				if close >= AS_YOU_GO_SPOTS then break end
			end
			-- (one whose mobs are spread over the zone: anywhere on their map, Q.spread)
			local near = close >= AS_YOU_GO_SPOTS or (Q.spread and onMap)
			if near then
				local open
				for _, o in ipairs(e.objectives or {}) do if not o.done then open = o.text; break end end
				-- (as an instruction, "Loot Zhevra Hooves 0/4": 2026-11-25 in game it was the log's "0/4 Zhevra Hooves")
				local tmap = ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, e) or {}
				local w, c = objectiveWords(Q, open, nil, " ", true, open and tmap[open])
				-- (mobs right beside you before one spread over the map: 2026-11-26 review, two spread quests in your log
				-- hid the ones at hand)
				out[#out + 1] = { q = e.id, text = w and (w .. c) or open or Q.name, close = close >= AS_YOU_GO_SPOTS }
			end
		end
	end
	table.sort(out, function(a, b) return (a.close and 1 or 0) > (b.close and 1 or 0) end)
	while #out > 2 do table.remove(out) end
	return #out > 0 and out or nil
end

-- the quests held for a camp well over you in the zone you're doing, in the route's order (nil if none): { { st, lift,
-- camp, at = "giver" | "objectives" }, ... } (GuideSteps; the Next box's "Held:" row, ns.GuideHeldWords). all: every
-- zone's (the play-through's count)
function ns.GuideHeld(all)
	if not ns.GuideOn() then return nil end
	ns.GuideSteps(3)
	local c = cache or showing
	local key = c and c.chosen and c.chosen.key
	local out = {}
	for _, h in ipairs(c and c.held or {}) do if all or h.key == key then out[#out + 1] = h end end
	return #out > 0 and out or nil
end

-- the step right beside you that isn't next (nil if none): { st, title, sub, where, yards }
function ns.GuideNearby()
	if not ns.GuideOn() then return nil end
	ns.GuideSteps(3)
	local c = cache or showing
	return c and c.nearby
end

-- skip the current step's quest for this character (it won't be suggested again; /gf guide reset brings them back)
function ns.GuideSkip()
	local cur = ns.GuideSteps(1)[1]
	if not cur then
		if ns.Print then ns.Print("Guide: no step to skip.") end
		return
	end
	local at = time and time() or 1
	if cur.st.k == "train" then   -- not now: until the next level with something new
		if ns.TrainedNow then ns.TrainedNow() end
	elseif cur.st.k == "grind" then
		-- 2026-11-22: it returned without a word. A grind step is there because nothing on the route is open at your
		-- level, so there's no step after it to skip to: say so
		if ns.Print then
			ns.Print("Guide: can't skip " .. (cur.title or "the grind") .. ": no quests on your route open before then. " ..
				"The Completionist route may have some (" .. ns.SettingPath("guide", "Route") .. "), or Details > Guide > Undo " ..
				"the last skip brings back a quest you skipped.")
		end
		return
	elseif cur.st.k == "vendor" then   -- a town visit's vendor stop (Visit.lua): not this visit
		if ns.VisitSkipVendor then ns.VisitSkipVendor() end
	elseif cur.st.k == "ah" then   -- a town visit's AH stop (Visit.lua): likewise
		if ns.VisitSkipAH then ns.VisitSkipAH() end
	elseif cur.st.k == "proftrain" then   -- a town visit's profession trainer stop (Visit.lua): not again for it
		if ns.VisitSkipProf then ns.VisitSkipProf() end
	elseif cur.special and cur.special.skipKey then   -- a travel step: not this time
		if ns.TravelSkip then ns.TravelSkip(cur.special.skipKey) end
	else
		for _, q in ipairs(cur.quests or { cur.st.q }) do
			skips()[q] = at   -- (a step in one spot: all of it; when, to undo)
			local L = leftOut()   -- (before Learn.lua's count: a first look starts from it)
			L.n[q] = (L.n[q] or 0) + 1
			if ns.LearnSkip then ns.LearnSkip(q) end   -- (Learn.lua: steps often skipped)
			maybeAsk(q)
		end
	end
	ns.GuideInvalidate()
	if ns.Print then ns.Print("Guide: skipped " .. (cur.title or "") .. ".") end
	if ns.GuideChanged then ns.GuideChanged() end
end

function ns.GuideResetSkips()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	if ns.db and ns.db.guideSkip then ns.db.guideSkip[me] = nil end
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
end

-- an error in a guide pass (2026-11-25 review: the guide's update and this weren't caught, so one bad quest record
-- raised the same error every 3 s as you moved): reported once per message, to the error handler Core.lua records
-- through (Today's "Goldfang error", /gf check); the Next box and the arrow keep the last steps that worked
local guideErrors = {}
local function guideError(err)
	local m = tostring(err)
	if guideErrors[m] then return end
	guideErrors[m] = true
	local h = geterrorhandler and geterrorhandler()
	if h then pcall(h, m) elseif ns.NoteError then pcall(ns.NoteError, m) end
end

local function pointArrow()
	local o = ns.arrowOverride   -- (your corpse, /gf near: Services.lua)
	if o then
		ns.ArrowTarget(o.t, o.title, o.why)
	else
		local cur = ns.GuideSteps(1)[1]
		ns.ArrowTarget(cur and cur.where, cur and cur.title, cur and cur.why)
		if ns.LearnFirst then ns.LearnFirst(cur and cur.st and cur.st.q ~= 0 and cur.st.q or nil) end   -- (stalls)
	end
end

function ns.GuideChanged()
	if ns.RefreshTracker then
		local ok, err = pcall(ns.RefreshTracker)
		if not ok then guideError(err) end
	end
	if ns.ArrowTarget then
		local ok, err = pcall(pointArrow)
		if not ok then guideError(err) end
	end
	if ns.UpdateGuideButtons then pcall(ns.UpdateGuideButtons) end   -- the quest item and target buttons (Buttons.lua)
	if ns.PartySend then ns.PartySend() end                          -- your group's Goldfang (Party.lua)
	-- the Next box opened out into the window shows the guide too (2026-11-22 in game: three Training Weapons looted, the
	-- window still said 2/6: only the folded box, hidden then, was redrawn)
	if GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown() and ns.RefreshPlan then pcall(ns.RefreshPlan) end   -- (Today shows the guide's step)
end

-- your quests changed, or your level: work the step out again (a second later: the log settles after an event)
local f = CreateFrame("Frame")
-- (out of combat and off a flight: one pass then, 2026-11-25, as passes wait while you fight or fly: GuideTick)
for _, e in ipairs({ "QUEST_ACCEPTED", "QUEST_TURNED_IN", "QUEST_REMOVED", "QUEST_LOG_UPDATE", "PLAYER_LEVEL_UP", "PLAYER_LOGIN",
	"ZONE_CHANGED_NEW_AREA", "LEARNED_SPELL_IN_TAB", "TRAINER_CLOSED", "BAG_UPDATE_DELAYED", "PLAYER_REGEN_ENABLED",
	"PLAYER_CONTROL_GAINED" }) do
	pcall(f.RegisterEvent, f, e)
end
local due   -- when to work it out again (no timer: the frame's update checks)
-- (2026-11-22: once due, more events don't push it back: the log can update every moment while you loot and fight, and
-- the step waited for a quiet second that didn't come)
f:SetScript("OnEvent", function()
	needDirty = true   -- (what quests to come need: neededLater)
	if ns.db and not due then due = (GetTime and GetTime() or 0) + 1 end
end)
-- as you move (2026-11-22 in game: the nearest objective and "right here" are where you are, and nothing redid them
-- between quest events): every MOVE_CHECK seconds, again once you're MOVE_YARDS from where it was last worked out
local MOVE_CHECK, MOVE_YARDS = 3, 60   -- (a guide pass costs tens of ms: on foot, about every 8 s)
local moveAt, lastPos = 0, nil
-- no passes on a flight or in a fight (2026-11-25 review: a pass is ~12 ms, every 3 s on a flight path at 30 yd/s and
-- a second after each loot in combat; at 60 fps that's a dropped frame): what came in waits, and one pass runs once
-- you've landed or the fight's over
local held
local function busy()
	return (UnitOnTaxi and UnitOnTaxi("player")) or (UnitAffectingCombat and UnitAffectingCombat("player"))
		or (InCombatLockdown and InCombatLockdown()) or false
end
-- work the steps out again a frame at a time (the steps of now on show meanwhile); none on show: on the next look
function ns.GuideRefreshLater()
	if not cache and not showing then ns.GuideInvalidate(true); ns.GuideChanged(); return end
	showing = cache or showing
	cache = nil
	holdAgain = false   -- (a pass replaced mid-way can't leave it on: 2026-12-05, the review)
	-- (its own spare quests and path while it runs: a pass between its frames sees the ones of the steps on show)
	pass = { co = coroutine.create(function() return ns.GuideSteps(showing.n) end), spare = spareOn, comp = completionist }
end
ns.GuideRefreshBusy = function() return pass ~= nil end   -- (tests)
-- the pass's next share (ms: PASS_MS; tests: math.huge)
function ns.GuidePassStep(ms)
	local p = pass
	if not p then return end
	local mySpare, myComp = spareOn, completionist
	spareOn, completionist = p.spare, p.comp
	slicing, sliceEnd = true, clockMs() + (ms or PASS_MS)
	local ok, err = coroutine.resume(p.co)
	slicing = false
	p.spare, p.comp = spareOn, completionist
	if pass ~= p then return end   -- (invalidated meanwhile: dropped)
	if coroutine.status(p.co) ~= "dead" then
		spareOn, completionist = mySpare, myComp
		return
	end
	pass, showing = nil, nil
	if not ok then
		cache, holdAgain = nil, false
		error(err)
	end
	ns.GuideChanged()
end

function ns.GuideTick(now)
	now = now or (GetTime and GetTime() or 0)
	if busy() then held = true; return end
	if pass then ns.GuidePassStep() end   -- (not in a fight or on a flight: the steps on show wait till then)
	if held then   -- (landed, or out of combat: now)
		held = nil
		if ns.db then due = now end
	end
	if due and now >= due then
		due = nil
		ns.GuideRefreshLater()
		return
	end
	if now < moveAt or not ns.db then return end
	moveAt = now + MOVE_CHECK
	if not (ns.PlayerWorld and ns.GuideOn and ns.GuideOn()) then return end
	-- the step's group of mobs worked out (nothing left to kill there for a minute): the next group (Paths.lua)
	local cur = ns.SpawnWatch and ns.GuideSteps(1)[1]
	local w = cur and cur.where
	if w and w.group and w.ids then
		local area, px, py = myArea()
		if area == w.area and ns.SpawnWatch(w, w.ids, px, py, now) then
			ns.GuideRefreshLater()
			return
		end
	end
	local c, n, w = ns.PlayerWorld()
	if not c then return end
	if lastPos and (c ~= lastPos[1] or (n - lastPos[2]) ^ 2 + (w - lastPos[3]) ^ 2 > MOVE_YARDS ^ 2) then
		lastPos = { c, n, w }
		ns.GuideRefreshLater()
	elseif not lastPos then
		lastPos = { c, n, w }
	end
end
f:SetScript("OnUpdate", function()
	local ok, err = pcall(ns.GuideTick)
	if not ok then guideError(err) end
end)
