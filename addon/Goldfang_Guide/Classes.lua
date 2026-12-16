-- Class quests (2026-12-03, the owner: a list of your class's quests, and "can we have the option to set them as
-- priority like we do with dungeon quests?": before Ragefire Chasm, without Defensive Stance yet and wanting to tank,
-- the warrior quests first). Details > Class quests lists your class's quests on the route in order and where you are
-- with each; "first" puts every one you can do now ahead of the route (Guide.lua) and goes off on its own once there's
-- none left for your level. /gf class, /gf class stop.
local _, ns = ...

local function me() return ns.PlayerName and ns.PlayerName() or "?" end

-- your class quests first, for this character
function ns.ClassFirst() return (ns.db and ns.db.classFirst and ns.db.classFirst[me()]) and true or false end

-- quiet: only the setting (the guide's own pass turning it off: no new pass from inside one)
function ns.SetClassFirst(on, quiet)
	if not ns.db then return end
	ns.db.classFirst = ns.db.classFirst or {}
	ns.db.classFirst[me()] = on and true or nil
	if quiet then return end
	if ns.GuideInvalidate then ns.GuideInvalidate() end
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
	items[#items + 1] = {
		title = on and "Class quests first: on" or "Do my class quests first",
		sub = on and "Every class quest you can do now comes before the route, then it goes back to the route."
			or "Every class quest you can do now before the route (say, before a dungeon), then back to the route.",
		pill = on and "on" or nil, pillStyle = "warn",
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
		local sub = "level " .. x.lvl
		if x.dungeon then
			-- (a class quest the route leaves to a dungeon's run: its part is done inside, Details > Dungeons has the run)
			if not (x.done or x.inLog) then pill, style = "dungeon", "info" end
			items[#items + 1] = { title = x.name, sub = sub .. " · part of it is inside " .. x.dungeon, pill = pill, pillStyle = style,
				tip = string.format("Something this quest needs is only found inside %s, so the guide plans it with that " ..
					"dungeon's run.", x.dungeon), click = "Click: Details > Dungeons",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("dungeons") end end }
		else
			if not x.done then
				local _, s = ns.GuideText({ k = x.inLog and "c" or "a", q = x.q, leg = 0 }, nil)
				if s and s ~= "" then sub = sub .. " · " .. s end
			end
			items[#items + 1] = { title = x.name, sub = sub, pill = pill, pillStyle = style }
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
		ns.Print(on and "Class quests first: every class quest you can do now comes before the route (/gf class stop)."
			or "Class quests first: off, back to the route's order.")
	end
end
