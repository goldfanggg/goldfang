-- The Hoard (2026-12-10, docs/fun-design.md: "a book of things worth finding", the owner chose all four bigger fun
-- ideas): the world-drop treasures and the recipes found in the wild (HoardData.lua, tools/make_hoard.py, Classic's
-- loot tables). Looting one collects it for your account, with a card the first time; Details > Hoard has the book,
-- a set at a time. The odds are Classic's ("1 in N" kills of the creatures that drop it). The first look collects
-- what your loot log already holds, quietly, with one line. GoldfangDB.hoard[item] = { t = when, c = who }
local _, ns = ...

local HOARD_ICON = "Interface\\Icons\\INV_Misc_Book_09"
-- a find this rare or rarer (1 in HOARD_RARE kills or more, 641 of the 799) gets a card that stays until you close it,
-- with what it's worth and a line to copy (2026-12-15, the engagement review: "a 1-in-2,000 find gets a card that
-- disappears within seconds"); a commoner one keeps the toast
local HOARD_RARE = 1000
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
-- each set's item ids as one string, ",id,id,...,", made the first time an item is looked up: "is this a Hoard item?"
-- is a find in it, and only that set is unpacked (2026-12-10, the owner: "do all" of the memory cuts: the first loot of
-- a session unpacked all 799 items into an index, ~240 KB held for the session)
for _, st in ipairs(ns.HOARD or {}) do setmetatable(st, lazy) end
local function idsOf(st)
	local ids = rawget(st, "ids")
	if ids then return ids end
	local list = {}
	local packed = rawget(st, "packed")
	if packed then
		for id in packed:gmatch("(%d+)%^%d+%^%d+%^[^~]+") do list[#list + 1] = id end
	else
		for _, e in ipairs(st.items) do list[#list + 1] = tostring(e[1]) end
	end
	ids = "," .. table.concat(list, ",") .. ","
	rawset(st, "ids", ids)
	return ids
end
-- the set and entry an item is in, or nil
local function lookup(id)
	local key = "," .. tostring(id) .. ","
	for si, st in ipairs(ns.HOARD or {}) do
		if idsOf(st):find(key, 1, true) then
			for _, e in ipairs(st.items) do if e[1] == tonumber(id) then return si, e end end
		end
	end
	return nil
end
ns.HoardLookup = lookup   -- (tests)

local function me() return ns.CharKey and ns.CharKey() or "?" end
local function now() return time() end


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
	local have, log = found(), ns.db.loot or {}
	local at = ns.db.hoardSeedAt or 1
	local stop = math.min(#log, at + SEED_STEP - 1)
	for i = at, stop do
		local l = ns.LootRow and ns.LootRow(log[i])
		for id in pairs(l and l.items or {}) do
			id = tonumber(id) or id
			if not have[id] and lookup(id) then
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

-- the card for a rare find: its odds, its worth (on the AH where it sells, else a vendor's), the set, and a line to copy
function ns.HoardCard(id, e, st, n, total)
	local ah = ns.AHWorth and ns.AHWorth(id, 0.1) or nil
	local vendor = ns.VendorPrice and ns.VendorPrice(id) or 0
	local worth = math.floor(math.max(ah or 0, vendor or 0))
	local plain = ns.UI.PlainShort
	local lines = { string.format("A %s find, by Classic's odds.", oneIn(e[3])) }
	if worth >= 100 then
		lines[#lines + 1] = string.format("Worth about %s %s.", plain(worth),
			(ah or 0) >= vendor and "on the auction house" or "at a vendor")
	end
	lines[#lines + 1] = string.format("%s: %d of %d found.", st.title, n, total)
	local line = string.format("Found %s, a %s drop, for my Goldfang Hoard (%s: %d of %d). goldfang.gg", e[2], oneIn(e[3]),
		st.title, n, total)
	local icon = ns.UI.ItemIcon and ns.UI.ItemIcon(id) or HOARD_ICON
	return ns.FunCard("Hoard: " .. e[2], lines, icon, line)
end

-- loot, as Gold.lua's ns.OnLooted has it ({ [item] = count })
function ns.HoardLoot(items)
	if not (ns.db and ns.HOARD) then return end
	local have = found()
	for id in pairs(items or {}) do
		id = tonumber(id) or id
		local si, e
		if not have[id] then si, e = lookup(id) end
		if si then
			have[id] = { t = now(), c = me() }
			local st = ns.HOARD[si]
			local n, total = setCount(st), #st.items
			if ns.Print then
				ns.Print(string.format("the Hoard: %s, %s (Classic's odds). %s: %d of %d.", e[2], oneIn(e[3]), st.title, n, total))
			end
			if e[3] >= HOARD_RARE and ns.FunCard then
				ns.HoardCard(id, e, st, n, total)
			elseif ns.FunToast then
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
	-- (2026-12-10, docs/ui-review-plan.md step 4: it was a list, 799 rows with every set open): the numbers that
	-- matter as tiles, each set with its bar, and an open set as a grid of its items, lit once found (hover one for the
	-- item, its odds and when you found it)
	local done = 0
	for _, st in ipairs(ns.HOARD) do if setCount(st) == #st.items then done = done + 1 end end
	items[#items + 1] = { lead = "Rare world drops and recipes to collect while you play, on all your characters. Loot one to add it.",
		tiles = {
			{ label = "Found", value = string.format("%d of %d", got, all) },
			{ label = "Sets complete", value = string.format("%d of %d", done, #ns.HOARD) },
			{ label = "Odds", value = "Classic's", tip = "The drop chances are Classic's own: Forever may differ." },
		} }
	items[#items + 1] = { header = "The Hoard", note = string.format("%d of %d found: click a set to see its items", got, all) }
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
			items[#items + 1] = { progress = #st.items > 0 and n / #st.items or 0 }
			local grid = {}
			for _, e in ipairs(st.items) do
				local h = have[e[1]]
				local tip = { oneIn(e[3]) .. ((e[4] or 0) > 0 and (" · level " .. e[4]) or "") }
				tip[#tip + 1] = h and ("Found " .. (date and date("%d %b %Y", h.t) or "") ..
					(h.c and (", " .. (h.c:match("^[^-]+") or ""):gsub("%s+$", "")) or "")) or "Not found yet"
				grid[#grid + 1] = { icon = ns.UI.ItemIcon and ns.UI.ItemIcon(e[1]) or nil, item = e[1], lit = h and true or false,
					tip = tip, title = e[2] }
			end
			items[#items + 1] = { grid = grid, size = 30 }
		end
	end
	return items
end
