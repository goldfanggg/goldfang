-- Professions (release plan 8c, 2026-11-17, the owner: "expand the profession piece as needed"): each profession you
-- have, its rank and when the next can be trained, and how to level it: the node that still gives you skill and the
-- zones with most of it (mining, herbalism), the mobs you can skin, and for crafting the companion's climb at your prices
-- (Details > Crafting). Details > Professions; a Next box line when a rank is due. Read-only: it reads your skills.
local _, ns = ...

local GREY = "|cff8d8b85"
-- the trainer ranks: at the cap of one you train the next (from the level it needs)
local RANKS = { { cap = 75, name = "Journeyman", level = 10 }, { cap = 150, name = "Expert", level = 20 },
	{ cap = 225, name = "Artisan", level = 35 } }
local KNOWN = { Alchemy = true, Blacksmithing = true, Enchanting = true, Engineering = true, Herbalism = true,
	Leatherworking = true, Mining = true, Skinning = true, Tailoring = true, Cooking = true, ["First Aid"] = true, Fishing = true }

-- your professions: { {name, rank, max}, ... } (the skills list)
-- (2026-11-23 in game: a warlock with Skinning and Mining was sent to Pa'zula for an enchanters' quest: Goldfang read no
-- professions and took that as "can't tell". The skills list first, else the newer professions call (GetProfessions,
-- GetProfessionInfo) where the client has it instead)
local function readable(v) return v ~= nil and not (issecretvalue and issecretvalue(v)) end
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

-- the next rank to train: { name, level, ready } when you're at your cap (nil otherwise)
function ns.ProfessionRankDue(p)
	for _, r in ipairs(RANKS) do
		if p.max == r.cap and p.rank >= r.cap then
			return { name = r.name, level = r.level, ready = (UnitLevel and UnitLevel("player") or 1) >= r.level }
		end
	end
end

-- the gathering node that still levels you (orange or yellow: under 50 points past what it needs), and its zones on
-- your continent: { name, skill, zones = {{area, count, x, y}} }
function ns.GatherNode(kind, rank)
	local best
	for name, raw in pairs(ns.qdb and ns.qdb.nodes or {}) do
		local k, skill, zones = raw:match("^(%a):(%d+)|(.*)$")
		skill = tonumber(skill)
		if k == kind and skill and skill <= rank and rank < skill + 50 and (not best or skill > best.skill) then
			best = { name = name, skill = skill, raw = zones }
		end
	end
	if not best then return nil end
	best.zones = {}
	local pc = ns.PlayerWorld and ns.PlayerWorld()
	for z, n, x, y in best.raw:gmatch("(%d+):(%d+):([%d.]+),([%d.]+)") do
		local t = { area = tonumber(z), count = tonumber(n), x = tonumber(x), y = tonumber(y) }
		local c = ns.WorldPos and ns.WorldPos(t)
		if not pc or not c or c == pc then best.zones[#best.zones + 1] = t end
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
		local sub = due and (ready and string.format("train %s now", due.name)
			or string.format("%s at level %d", due.name, due.level)) or ""
		-- (a click: the arrow to the nearest trainer; 2026-12-03, the owner: the UI, not commands)
		local pname = p.name
		items[#items + 1] = { title = string.format("%s  %d/%d", p.name, p.rank, p.max), sub = sub,
			pill = ready and "train" or nil, pillStyle = "warn",
			click = ready and ("Click: the arrow to the nearest " .. pname:lower() .. " trainer.") or nil,
			onClick = ready and function() if ns.Near then ns.Near(pname:lower()) end end or nil }
		local kind = p.name == "Mining" and "M" or p.name == "Herbalism" and "H" or nil
		if kind then
			local node = ns.GatherNode(kind, p.rank)
			if node then
				for i, z in ipairs(node.zones) do
					if i > 3 then break end
					items[#items + 1] = { title = string.format("%s%s: %s|r", GREY, node.name, ns.ZoneName(z.area) or "?"),
						sub = string.format("%d nodes · gives skill to %d", z.count, node.skill + 50), click = "Click: the arrow to it.",
						onClick = function()
							if ns.ArrowOverride then ns.ArrowOverride({ area = z.area, x = z.x, y = z.y }, node.name .. ", " .. (ns.ZoneName(z.area) or ""),
								"where they're thickest", "arrive") end
						end }
				end
			end
		elseif p.name == "Skinning" then
			items[#items + 1] = { title = GREY .. "Skin what you kill|r", sub = string.format("beasts up to level %d", skinLevel(p.rank)) }
		elseif p.name ~= "Fishing" then
			items[#items + 1] = { title = GREY .. "Your climb|r", sub = (ns.data and ns.data.plan)
				and "Details > Crafting: the cheapest path at your prices" or "the Goldfang companion plans the cheapest path at your prices",
				onClick = function() if ns.data and ns.data.plan and ns.ShowDetails then ns.ShowDetails("crafting") end end }
		end
	end
	return items
end

-- for the Next box: a profession rank you can train now
function ns.ProfessionLine()
	for _, p in ipairs(ns.MyProfessions()) do
		local due = ns.ProfessionRankDue(p)
		if due and due.ready then
			return string.format("%sTrain %s %s (%d/%d) (Details > Professions)|r", GREY, due.name, p.name, p.rank, p.max)
		end
	end
end
