-- The Hoard (2026-12-10, docs/fun-design.md: "a book of things worth finding", the owner chose all four bigger fun
-- ideas): the world-drop treasures and the recipes found in the wild (HoardData.lua, tools/make_hoard.py, Classic's
-- loot tables). Looting one collects it for your account, with a card the first time; Details > Hoard has the book,
-- a set at a time. The odds are Classic's ("1 in N" kills of the creatures that drop it). The first look collects
-- what your loot log already holds, quietly, with one line. GoldfangDB.hoard[item] = { t = when, c = who }
local _, ns = ...

local HOARD_ICON = "Interface\\Icons\\INV_Misc_Book_09"
local index        -- item -> { set index, entry }
local open = {}    -- set ids shown open on Details > Hoard

-- each set's items unpacked from HoardData.lua's string the first time st.items is read: { id, name, one in N, level }
local function unpack(st)
	local items = {}
	for id, n, lv, name in (rawget(st, "packed") or ""):gmatch("(%d+)%^(%d+)%^(%d+)%^([^~]+)") do
		items[#items + 1] = { tonumber(id), name, tonumber(n), tonumber(lv) }
	end
	return items
end
local lazy = { __index = function(st, k)
	if k ~= "items" then return nil end
	local items = unpack(st)
	rawset(st, "items", items)
	rawset(st, "packed", nil)
	return items
end }
for _, st in ipairs(ns.HOARD or {}) do setmetatable(st, lazy) end

local function me() return ns.CharKey and ns.CharKey() or "?" end
local function now() return time() end

local function buildIndex()
	if index then return index end
	index = {}
	for si, st in ipairs(ns.HOARD or {}) do
		for _, e in ipairs(st.items) do index[e[1]] = { si, e } end
	end
	return index
end
ns.HoardIndex = buildIndex   -- (tests)

local function found()
	ns.db.hoard = ns.db.hoard or {}
	return ns.db.hoard
end

-- how many of a set you have
local function setCount(st)
	local have, n = found(), 0
	for _, e in ipairs(st.items) do if have[e[1]] then n = n + 1 end end
	return n
end
ns.HoardSetCount = setCount

local function commas(n)
	local s = tostring(math.floor(n))
	local out = s:reverse():gsub("(%d%d%d)", "%1,"):reverse()
	return (out:gsub("^,", ""))
end
local function oneIn(n) return "1 in " .. commas(n) end

-- the first look: what the loot log already holds is yours, quietly, SEED_STEP rows a frame (the whole log at once
-- cost ~10 ms, as the merchant career's did on the 0.29.61 speed check). ns.db.hoardSeeded: true once done;
-- ns.db.hoardSeedAt: the next row meanwhile, hoardSeedN what it's found
local SEED_STEP = 100

local function seedStep()
	if not ns.db or ns.db.hoardSeeded then return false end
	local idx, have, log = buildIndex(), found(), ns.db.loot or {}
	local at = ns.db.hoardSeedAt or 1
	local stop = math.min(#log, at + SEED_STEP - 1)
	for i = at, stop do
		local l = ns.LootRow and ns.LootRow(log[i])
		for id in pairs(l and l.items or {}) do
			id = tonumber(id) or id
			if idx[id] and not have[id] then
				have[id] = { t = l.t or (ns.RowTime and ns.RowTime(log[i])) or now(), c = l.c }
				ns.db.hoardSeedN = (ns.db.hoardSeedN or 0) + 1
			end
		end
	end
	if stop < #log then
		ns.db.hoardSeedAt = stop + 1
		return true
	end
	ns.db.hoardSeeded, ns.db.hoardSeedAt = true, nil
	local n = ns.db.hoardSeedN or 0
	ns.db.hoardSeedN = nil
	if n > 0 and ns.Print then
		ns.Print(string.format("the Hoard: you'd found %d %s already. Details > Hoard has the book.", n, n == 1 and "treasure" or "treasures"))
	end
	return false
end
ns.HoardSeedStep = seedStep   -- (tests)

local seeder = CreateFrame and CreateFrame("Frame")
if seeder then
	seeder:SetScript("OnUpdate", function(self)
		-- (standing still out of a fight only, as the merchant career's count: Fun.lua's ns.CareerIdle)
		if not (ns.db and ns.CareerIdle and ns.CareerIdle()) then return end
		if not seedStep() and ns.db.hoardSeeded then self:SetScript("OnUpdate", nil) end
	end)
end

-- loot, as Gold.lua's ns.OnLooted has it ({ [item] = count })
function ns.HoardLoot(items)
	if not (ns.db and ns.HOARD) then return end
	local idx, have = buildIndex(), found()
	for id in pairs(items or {}) do
		id = tonumber(id) or id
		local hit = idx[id]
		if hit and not have[id] then
			have[id] = { t = now(), c = me() }
			local st, e = ns.HOARD[hit[1]], hit[2]
			local n, total = setCount(st), #st.items
			if ns.Print then
				ns.Print(string.format("the Hoard: %s, %s (Classic's odds). %s: %d of %d.", e[2], oneIn(e[3]), st.title, n, total))
			end
			if ns.FunToast then
				ns.FunToast("Hoard: " .. e[2], string.format("%s · %s: %d of %d", oneIn(e[3]), st.title, n, total), HOARD_ICON, "coin")
			end
			if ns.TrophyCheck then ns.TrophyCheck({ hoard = true, hoardSet = n == total }) end
		end
	end
end

-- Details > Hoard
function ns.HoardItems()
	local items = {}
	if not (ns.db and ns.HOARD) then return items end
	local have, all, got = found(), 0, 0
	for _, st in ipairs(ns.HOARD) do all = all + #st.items; got = got + setCount(st) end
	items[#items + 1] = { header = "The Hoard", note = string.format("%d of %d found, on all your characters", got, all) }
	items[#items + 1] = { title = "Treasures worth finding", icon = HOARD_ICON, dim = true,
		sub = "World drops that bind when worn, and recipes mobs drop. Loot one to collect it. The odds are Classic's: Forever may differ" }
	for _, st in ipairs(ns.HOARD) do
		local n = setCount(st)
		local isOpen = open[st.id]
		items[#items + 1] = { title = st.title, icon = HOARD_ICON, pill = string.format("%d of %d", n, #st.items),
			pillStyle = n == #st.items and "good" or nil, click = isOpen and "Click: fold it" or "Click: show the set",
			onClick = function()
				open[st.id] = not open[st.id] or nil
				if ns.RefreshDetails then ns.RefreshDetails() end
			end }
		if isOpen then
			for _, e in ipairs(st.items) do
				local h = have[e[1]]
				items[#items + 1] = { title = e[2], dim = not h, pill = h and "found" or nil, pillStyle = h and "good" or nil,
					sub = oneIn(e[3]) .. ((e[4] or 0) > 0 and (" · level " .. e[4]) or "") ..
						(h and (" · " .. (date and date("%d %b %Y", h.t) or "") .. (h.c and (", " .. (h.c:match("^[^-]+") or ""):gsub("%s+$", "")) or "")) or ""),
					item = e[1] }
			end
		end
	end
	return items
end
