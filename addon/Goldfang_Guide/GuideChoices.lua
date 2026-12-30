-- Goldfang Guide: your answers and choices: a character's first questions (route, Mount money, dungeon and group
-- quests), the group and dungeon questions, givers that didn't offer a quest, skip and undo, leaving a quest out on
-- all your characters, the route you follow. Split from Guide.lua 2026-12-05 (GuideRoute.lua says how).
local _, ns = ...
local GS = ns.GuideShared
-- (GuideRoute.lua's)
local PATH_NAMES, migratePaths, moneySaved, stays = GS.PATH_NAMES, GS.migratePaths, GS.moneySaved, GS.stays
local leftOut, skips = GS.leftOut, GS.skips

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

-- (at its objectives too, when it was never asked: a quest an item starts has no accept, and one can be in your log
-- already. 2026-12-28 in game, the owner sent into a cave for The Giant in the Den without a word: "3 elites spawned I
-- had no chance". Not a dungeon's quests, which have their own question. note: what the quest needs that its objectives
-- don't say, how its mob is called and what comes with it)
function ns.GuideGroupAsk()
	if not (ns.db and ns.db.settings.groupQuests ~= false and ns.GuideSteps and ns.Quest) then return nil end
	local g = ns.GuideSteps(1)[1]
	local function ask(q)
		local Q = q and ns.Quest(q)
		if Q and Q.grp and not (ns.db.groupChoice and ns.db.groupChoice[q]) then
			return { q = q, name = Q.name or ("quest " .. q), size = Q.grp, lvl = Q.lvl, note = ns.qdb and ns.qdb.notes and ns.qdb.notes[q],
				inLog = ns.QuestInLog and ns.QuestInLog(q) and true or false }
		end
	end
	for _, st in ipairs(acceptsOf(g)) do
		local a = ask(st.q)
		if a then return a end
	end
	if g and g.st and g.st.k == "c" and not g.st.dungeon then
		for _, q in ipairs(g.quests or { g.st.q }) do
			local a = not (ns.DungeonOfQuest and ns.DungeonOfQuest(q)) and ask(q)
			if a then return a end
		end
	end
	return nil
end

-- a quest that needs an item only a profession makes, or the AH sells (2026-12-11 in game, the owner at Pixel: "I cant
-- do this quest because I dont have the gun": Warsong Supplies, her saw blades for a Deadly Blunderbuss): asked once
-- per quest, when a step of it is the one you're on and you don't hold the item. Not a profession's own quest (it
-- needs the skill: you make it). { q, name, item, itemName, price } or nil
function ns.GuideCraftAsk()
	if not (ns.db and ns.GuideSteps) then return nil end
	local g = ns.GuideSteps(1)[1]
	for _, st in ipairs(g and (g.does or (g.st and { g.st })) or {}) do
		local q = st.q
		local Q = q and ns.Quest and ns.Quest(q)
		if Q and Q.craft and not Q.skill and not (ns.db.craftChoice and ns.db.craftChoice[q])
				and not (((C_Item and C_Item.GetItemCount and C_Item.GetItemCount(Q.craft, true)) or 0) > 0) then
			return { q = q, name = Q.name or ("quest " .. q), item = Q.craft,
				itemName = ns.ItemName and ns.ItemName(Q.craft) or ("item " .. Q.craft), price = ns.Price and ns.Price(Q.craft) }
		end
	end
	return nil
end

-- your answer: true keeps it (you'll get the item), false leaves it out (on all your characters)
function ns.GuideCraftChoice(yes, q)
	local ask = q and { q = q } or ns.GuideCraftAsk()
	if not ask then return false end
	ns.db.craftChoice = ns.db.craftChoice or {}
	ns.db.craftChoice[ask.q] = yes and "do" or "skip"
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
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
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
end

-- a character's first questions (2026-11-25, the owner, "1/2/3/4/6 are good to go", approving "Ask Fast / Balanced /
-- Gold / Completionist, dungeons and group quests on a new character's first login (today it silently defaults to
-- Gold)"; the same day, the paths collapsed: "Levelling or Completionist?", then "Help with mount money?"): with the
-- guide on and no route saved for this character, the box asks for one, then Mount money (dungeon and group quests
-- are asked as they come up, since 2026-12-15). Until then the guide goes the
-- Levelling way, Mount money off. A character set up before (a route saved, or asked before) isn't asked again, except
-- Mount money when it's never been answered (a Completionist from before the toggle). guideSetup[me]: nil not looked at
-- yet, false being asked, true done. The question, or nil:
-- { kind, title, sub, answers = { { text, hint, choose = function }, ... } } (the Next box and Today show it)
-- (2026-12-07, the owner approved the names the player sees: "Fastest" and "Every quest", for Levelling and
-- Completionist; the keys, "levelling" and "all", and what's saved are as they were)
local FIRST_PATHS = {
	{ "levelling", "the best quests for your time, to 60" },
	{ "all", "zone by zone, and it keeps going after 60" },
}
-- At 60 (2026-12-21, the addon-only review past 40: a level 60 was asked "Fastest: ... to 60"; the owner: "yes do both
-- and build it"): what each route does once there's no leveling left. Fastest with Mount money on takes the quests
-- that pay, toward the epic mount; Every quest goes on zone by zone
local function pathHint(p)
	if not (UnitLevel and UnitLevel("player") >= 60) then return p[2] end
	if p[1] == "all" then return "zone by zone, for reputation and finishing zones" end
	return (ns.MountMoney and ns.MountMoney()) and "the quests that pay best for your time, toward your epic mount"
		or "the best quests left for your time"
end
ns.GuidePathHint = function(key) for _, p in ipairs(FIRST_PATHS) do if p[1] == key then return pathHint(p) end end end
local function moneyQuestion()
	return { kind = "money", title = "Help with mount money?",
		sub = "For this character. " .. ns.SettingPath("goal", "Mount money") .. " changes it.",
		answers = { { text = "Yes", hint = "adds farm and AH stops when you're behind for your mounts",
			choose = function() ns.SetMountMoney(true) end },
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
			if ns.CatchUpNew then ns.CatchUpNew() end   -- (new to the guide: "Starting from here" may be offered, CatchUp.lua)
			if ns.Print then
				ns.Print("Goldfang Guide: a few quick questions are waiting in the guide box. Until then it takes the " ..
					"fastest route.")
			end
		end
	end
	if S[me] == true then
		if money == nil then return moneyQuestion() end
		return nil
	end
	if not saved then
		local answers = {}
		for _, p in ipairs(FIRST_PATHS) do
			answers[#answers + 1] = { text = PATH_NAMES[p[1]], hint = pathHint(p), path = p[1],
				choose = function() ns.SetGuidePath(p[1]) end }
		end
		return { kind = "path", title = "Which route?", answers = answers,
			sub = "For this character. Change it any time: " .. ns.SettingPath("guide", "Route") .. "." }
	end
	if money == nil then return moneyQuestion() end
	-- (dungeon and group quests aren't asked here since 2026-12-15, the engagement review: the box asks when the first
	-- dungeon quest comes up, GuideDungeonAsk, and each group quest as you come to it, GuideGroupAsk)
	S[me] = true
	return nil
end

-- answer the first question (tests; /gf): its kind's answer by text ("levelling", "completionist", "yes")
function ns.GuideFirstAnswer(text)
	local ask = ns.GuideFirstAsk()
	if not ask then return false end
	text = tostring(text or ""):lower()
	for _, a in ipairs(ask.answers) do
		if a.text:lower() == text or a.path == text or ((text == "completionist" or text == "every") and a.path == "all")
			or ((text == "leveling" or text == "fastest") and a.path == "levelling") then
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
	ns.GuideDecided()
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
	ns.GuideDecided()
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
			"Answer Yes or No in the guide box.", Q and Q.name or ("quest " .. q), n))
	end
end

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
	ns.GuideDecided()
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
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
end

function ns.SetGuidePath(p)
	if not PATH_NAMES[p or ""] then return false end
	migratePaths()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	ns.db.guidePath = ns.db.guidePath or {}
	-- (Levelling kept as chosen, not as nil: 2026-11-25, a character with no route saved is asked for one,
	-- ns.GuideFirstAsk)
	ns.db.guidePath[me] = p
	GS.steps = nil   -- parse the route's steps
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
	return true
end

-- Mount money switched (Common.lua's ns.SetMountMoney): the quests after 60 come and go with it
function ns.GuideRouteChanged()
	GS.steps = nil
	ns.GuideInvalidate()
	if ns.GuideChanged then ns.GuideChanged() end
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
				"The Every quest route may have some (" .. ns.SettingPath("guide", "Route") .. "), or Details > Guide > Undo " ..
				"last skip brings back a quest you skipped.")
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
			if cur.st.k == "redo" and ns.GuideFailSkipped then ns.GuideFailSkipped(q) end   -- (gone when you take it again)
			local L = leftOut()   -- (before Learn.lua's count: a first look starts from it)
			L.n[q] = (L.n[q] or 0) + 1
			if ns.LearnSkip then ns.LearnSkip(q) end   -- (Learn.lua: steps often skipped)
			maybeAsk(q)
		end
	end
	ns.GuideDecided()
	if ns.Print then ns.Print("Guide: skipped " .. (cur.title or "") .. ".") end
	if ns.GuideChanged then ns.GuideChanged() end
end

function ns.GuideResetSkips()
	local me = ns.PlayerName and ns.PlayerName() or "?"
	if ns.db and ns.db.guideSkip then ns.db.guideSkip[me] = nil end
	ns.GuideDecided()
	if ns.GuideChanged then ns.GuideChanged() end
end
