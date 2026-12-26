-- Your own kills: what each kind of mob you looted gave you, kept for good and small, so a mob's and an item's tooltip
-- say what you got from it and how much to trust that (2026-12-26, the owner: "do them all"). The loot log's rows
-- (Activity.lua) go once the companion has them; this is a line a mob: GoldfangDB.myKills[npc] =
-- "looted;coin;last;item:times,item:times:how many,...". Works without the companion.
-- A corpse counts when you loot it: one with nothing on it opens no window, so the chances are of looted corpses.
local _, ns = ...

local GREY = "|cff8d8b85"
local KEPT = 400            -- mobs kept: the ones looted longest ago go first
local ROUGH, SOLID = 20, 100   -- looted corpses: under the first a chance is a rough guess, from the second it holds
local ROUGH_HITS, SOLID_HITS = 3, 10   -- (and the times it dropped: 1 in 200 is still a guess)
local gen = 0               -- (one more each loot: the item look-up below is made again)

local function read(s)
	if type(s) ~= "string" then return nil end
	local n, coin, last, rest = s:match("^(%d+);(%d+);(%d+);(.*)$")
	if not n then return nil end
	local r = { n = tonumber(n), coin = tonumber(coin), last = tonumber(last), items = {} }
	for id, hits, qty in rest:gmatch("(%d+):(%d+):?(%d*)") do
		r.items[tonumber(id)] = { tonumber(hits), tonumber(qty) or tonumber(hits) }
	end
	return r
end
local function write(r)
	local out = {}
	for id, v in pairs(r.items) do
		out[#out + 1] = id .. ":" .. v[1] .. (v[2] ~= v[1] and (":" .. v[2]) or "")
	end
	return string.format("%d;%d;%d;%s", r.n, r.coin, r.last, table.concat(out, ","))
end

-- one looted window (a row of the loot log): only one kind of mob in it, else whose drop it was isn't known
function ns.KillNote(row)
	local db = ns.db
	local npc, n = next(row.n or {})
	if not (db and db.myKills and row.k == "mob" and npc and n >= 1) or next(row.n, npc) ~= nil then return end
	local r = read(db.myKills[npc]) or { n = 0, coin = 0, last = 0, items = {} }
	r.n, r.coin, r.last = r.n + n, r.coin + (row.coin or 0), math.max(r.last, row.t or 0)
	for id, q in pairs(row.items or {}) do
		local v = r.items[id] or { 0, 0 }
		v[1], v[2] = v[1] + math.min(n, q), v[2] + q
		r.items[id] = v
	end
	db.myKills[npc] = write(r)
	gen = gen + 1
end

-- the first time: from the loot log as it is; and the ones past KEPT let go
function ns.KillsReady()
	local db = ns.db
	if not db then return end
	if type(db.myKills) ~= "table" then
		db.myKills = {}
		for _, s in ipairs(db.loot or {}) do ns.KillNote(ns.LootRow(s)) end
	end
	local l = {}
	for npc, s in pairs(db.myKills) do l[#l + 1] = { npc, type(s) == "string" and tonumber(s:match("^%d+;%d+;(%d+)")) or 0 } end
	if #l > KEPT then
		table.sort(l, function(a, b) return a[2] > b[2] end)
		for i = KEPT + 1, #l do db.myKills[l[i][1]] = nil end
	end
end

-- how sure a chance is, from the corpses looted and the times it dropped: "rough", "fair" or "solid"
function ns.HowSure(n, hits)
	if n < ROUGH or hits and hits < ROUGH_HITS then return "rough" end
	if n >= SOLID and (not hits or hits >= SOLID_HITS) then return "solid" end
	return "fair"
end

-- a mob's: { n = looted, coin = copper a kill, value = copper a kill all in, items = { { id, rate, hits, each, worth }, ... } }
-- the items that bring the most first
function ns.MyMob(npc)
	local r = read(ns.db and ns.db.myKills and ns.db.myKills[npc])
	if not r or r.n < 1 then return nil end
	local o = { n = r.n, coin = r.coin / r.n, last = r.last, items = {} }
	o.value = o.coin
	for id, v in pairs(r.items) do
		local each = ns.LootValue(id)
		local worth = v[2] / r.n * each
		o.value = o.value + worth
		o.items[#o.items + 1] = { id = id, rate = v[1] / r.n, hits = v[1], each = each, worth = worth }
	end
	table.sort(o.items, function(a, b)
		if a.worth ~= b.worth then return a.worth > b.worth end
		if a.hits ~= b.hits then return a.hits > b.hits end
		return a.id < b.id
	end)
	return o
end

-- the mobs that gave you an item: { { npc, n, hits, rate, sure }, ... }, best first: few corpses count for less (one
-- drop from three kills isn't better than thirty from a hundred)
local forItem, forGen, forList
function ns.MyDrops(item)
	if item == forItem and gen == forGen then return forList end
	local out, find = {}, "[;,]" .. item .. ":(%d+)"
	for npc, s in pairs(ns.db and ns.db.myKills or {}) do
		local hits = type(s) == "string" and tonumber(s:match("^%d+;%d+;%d+(;.*)$"):match(find))
		if hits then
			local n = tonumber(s:match("^%d+"))
			out[#out + 1] = { npc = npc, n = n, hits = hits, rate = hits / n, sure = ns.HowSure(n, hits), score = hits / (n + ROUGH / 2) }
		end
	end
	table.sort(out, function(a, b) if a.score ~= b.score then return a.score > b.score end return a.npc < b.npc end)
	forItem, forGen, forList = item, gen, out
	return out
end

-- a mob's tooltip: { {left, right}, ... }, nil when you've looted none
local ITEMS_SHOWN = 4
function ns.MobLines(npc)
	local m = ns.MyMob(npc)
	if not m then return nil end
	local lines = { { m.n .. " looted" .. GREY .. (m.n < ROUGH and ", so these are rough" or "") .. "|r",
		m.value >= 1 and "~" .. ns.Money(math.floor(m.value)) .. " each" or GREY .. "nothing that sells|r" } }
	for i = 1, math.min(ITEMS_SHOWN, #m.items) do
		local it = m.items[i]
		lines[#lines + 1] = { ns.ItemName(it.id) or ("item " .. it.id),
			string.format("%d%% %s(%d of %d)|r", math.max(1, math.floor(it.rate * 100 + 0.5)), GREY, it.hits, m.n) }
	end
	if #m.items > ITEMS_SHOWN then lines[#lines + 1] = { GREY .. (#m.items - ITEMS_SHOWN) .. " more|r", "" } end
	return lines
end
local function mobTooltip(tip, data)
	if not (ns.db and ns.db.settings.tooltip ~= false) then return end
	local guid = data and data.guid
	if ns.Secret(guid) or type(guid) ~= "string" then return end
	local npc = tonumber(guid:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
	local lines = npc and ns.MobLines(npc)
	if not lines then return end
	tip:AddLine("Goldfang", 0.85, 0.67, 0.27)
	for _, l in ipairs(lines) do tip:AddDoubleLine("  " .. l[1], l[2], 0.8, 0.8, 0.8, 1, 1, 1) end
end
ns.MobTooltip = mobTooltip   -- (tests)
if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType and Enum.TooltipDataType.Unit then
	TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Unit, function(tip, data) pcall(mobTooltip, tip, data) end)
end
