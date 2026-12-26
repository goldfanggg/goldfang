-- Class quests (2026-12-03, the owner: a list of your class's quests, and "can we have the option to set them as
-- priority like we do with dungeon quests?": before Ragefire Chasm, without Defensive Stance yet and wanting to tank,
-- the warrior quests first). Details > Class quests lists your class's quests on the route in order and where you are
-- with each; "first" puts the key ones you can do now ahead of the route (Guide.lua's ns.ClassKey: those that teach a
-- tool, 2026-12-16) and goes off on its own once there's
-- none left for your level. /gf class, /gf class stop.
local _, ns = ...

local function me() return ns.PlayerName and ns.PlayerName() or "?" end

-- your class quests first, for this character: on unless you turned it off (2026-12-16, the owner: "I expect most
-- players will want it on by default ... class quests [should] increase leveling speed overall due to extra skills or
-- gear": the totems, the pet, the voidwalker, the stances and the quests' weapons. The setting is kept as false when off)
function ns.ClassFirst()
	if not ns.db then return false end
	local v = ns.db.classFirst and ns.db.classFirst[me()]
	return v ~= false
end

-- you turned it on yourself (not the default): its waiting row and its notes in the chat are for you then
function ns.ClassFirstChosen() return (ns.db and ns.db.classFirst and ns.db.classFirst[me()]) == true end

-- quiet: only the setting (the guide's own pass turning it off: no new pass from inside one)
function ns.SetClassFirst(on, quiet)
	if not ns.db then return end
	ns.db.classFirst = ns.db.classFirst or {}
	ns.db.classFirst[me()] = on and true or false
	if quiet then return end
	if ns.GuideDecided then ns.GuideDecided() end
	if ns.GuideChanged then ns.GuideChanged() end
end

-- Details > Class quests
function ns.ClassQuestItems()
	local level = UnitLevel and UnitLevel("player") or 1
	local list = ns.GuideClassQuests and ns.GuideClassQuests() or {}
	local on = ns.ClassFirst()
	local left = 0
	for _, x in ipairs(list) do if not x.done then left = left + 1 end end
	local items = { { header = "Class quests", note = left .. " of " .. #list .. " still to do, in the route's order" } }
	local refresh = function() if ns.RefreshDetails then ns.RefreshDetails() end end
	-- (on with none open now: waiting for the next, the route meanwhile. The plan's word on it, the pass's own
	-- (Guide.lua's GuideSteps, ns.GuidePlan's modes: the Next box reads the same): 2026-12-17, the guide review's stage
	-- 4, this page worked it out again by a rule of its own, without the class quests held for a camp)
	local waitAt = nil
	if on then
		local md, planned = nil, false
		for _, m in ipairs(ns.GuidePlan and ns.GuidePlan().modes or {}) do
			planned = true
			if m.kind == "class" then md = m end
		end
		if md then
			if md.state == "waiting" then waitAt = md.next end
		elseif not planned then   -- (no pass yet: worked out here as before)
			local open = false
			for _, x in ipairs(list) do if x.key and not x.done and (x.now or x.inLog or x.from <= level) then open = true; break end end
			if not open then waitAt = ns.ClassNext and ns.ClassNext(level) end
		end
	end
	items[#items + 1] = {
		title = waitAt and ("Class quests first: on, the next at level " .. waitAt) or on and "Class quests first: on" or "Do my class quests first",
		sub = waitAt and "None that teaches you something is open at your level, so you follow the route until the next one opens."
			or on and "Class quests that teach you a skill, a pet, a totem, a demon, a form, poisons or a stance come before the route as soon as they open. The rest stay in the route's order."
			or "Class quests that teach you a skill, a pet, a totem, a demon, a form, poisons or a stance come before the route as soon as they open.",
		pill = waitAt and "waiting" or on and "on" or nil, pillStyle = "warn", wrap = true,
		click = on and "Click: back to the route's order." or "Click: class quests first.",
		onClick = function() ns.SetClassFirst(not on); refresh() end,
	}
	if #list == 0 then
		items[#items + 1] = { text = "No class quests for your class on this route." }
		return items
	end
	for _, x in ipairs(list) do
		local pill, style
		if x.done then pill, style = "done", "mute"
		elseif x.now then pill, style = "now", "good"
		elseif x.inLog then pill, style = "in log", "good"
		elseif x.from > level then pill, style = "at " .. x.from, "mute"
		else pill, style = "later", "mute" end
		local sub = (x.lvl or 0) > 0 and "level " .. x.lvl or "any level"
		if x.dungeon then
			-- (a class quest the route leaves to a dungeon's run: its part is done inside, Details > Dungeons has the run)
			if not (x.done or x.inLog) then pill, style = "dungeon", "info" end
			items[#items + 1] = { title = ns.QuestPartName(x.q, x.name), sub = sub .. " · part of it is inside " .. x.dungeon, pill = pill, pillStyle = style,
				tip = string.format("Something this quest needs is only found inside %s, so the guide plans it with that " ..
					"dungeon's run.", x.dungeon), click = "Click: Details > Dungeons",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("dungeons") end end }
		else
			if not x.done then
				local _, s, w = ns.GuideText({ k = x.inLog and "c" or "a", q = x.q, leg = 0, cls = true }, nil)   -- (cls: the giver nearest you, as the guide's step)
				-- (not "Cyclonian | Auctioneer Gullem · for Cyclonian": the row's title is the quest)
				local own = " · " .. ns.TF("for {1}", x.name)
				local i, j = (s or ""):find(own, 1, true)
				if i then s = s:sub(1, i - 1) .. s:sub(j + 1) end
				if s and s ~= "" then sub = sub .. " · " .. s end
				-- (its giver's zone far over you: later, as the guide has it. 2026-12-23, the advice review)
				local at = x.now and w and ns.ZoneOver and ns.ZoneOver(w.area, level)
				if at then pill, style, sub = "at " .. at, "mute", sub .. " · too dangerous there yet" end
			end
			items[#items + 1] = { title = ns.QuestPartName(x.q, x.name), sub = sub, pill = pill, pillStyle = style }
		end
	end
	return items
end

-- /gf class: class quests first on or off; /gf class stop (or off): off; /gf class on (or first): on
function ns.ClassCommand(arg)
	arg = (arg or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
	local on
	if arg == "stop" or arg == "off" then on = false
	elseif arg == "on" or arg == "first" then on = true
	else on = not ns.ClassFirst() end
	ns.SetClassFirst(on)
	if ns.Print then
		ns.Print(on and "Class quests first: the ones that teach you something come before the route as soon as they open (/gf class stop)."
			or "Class quests first: off, back to the route's order.")
	end
end
