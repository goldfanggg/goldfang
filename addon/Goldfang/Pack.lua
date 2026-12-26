-- Packed tables (2026-11-21 memory pass, the owner: "reduce memory so there's more headroom"). The big generated
-- tables (quests, NPCs, objects, items, drops, prices, posting rules: ~31,000 rows) each cost a table slot and a string
-- header per row, about as much again as the rows themselves. Packed, the rows sit ~24 to a string, bucketed by id
-- ("\n<id>=<row>\n<id>=<row>\n"), and a lookup finds its row in its bucket: half the memory (~1.8 MB less), ~1 us a
-- lookup. Loaded first (the generated files use it). Plain tables (older files, tests) work as before everywhere.
local _, ns = ...

local NL = "\n"
local find, sub, type, tonumber = string.find, string.sub, type, tonumber

-- Rulesets (2026-11-27, the owner on a new PvP-ruleset priest: Goldfang said "Mail 6 AH items to Bank Ember", a Normal
-- character, and pooled the Normal characters' gold toward the mount): on Forever one realm holds several rulesets
-- (Normal, PvP, RP, RP-PvP, Hardcore), each its own world: the game refuses mail between them ("You can't send mail to
-- that ruleset.") and each has its own auction houses. So only the characters on the ruleset you're on are listed or
-- used anywhere: Characters, mail, gold toward the goal, the bank character. GetRealmName() is "" there now, so the
-- ruleset comes from the game's rules (C_GameRules). "Normal" | "PvP" | "RP" | "RPPvP" | "Hardcore", nil without them.
function ns.Ruleset()
	local gr, rules = C_GameRules, Enum and Enum.GameRule
	if not (gr and type(gr.IsGameRuleActive) == "function" and rules) then return nil end
	local function on(key)
		if rules[key] == nil then return nil end
		local ok, v = pcall(gr.IsGameRuleActive, rules[key])
		if not ok or (issecretvalue and issecretvalue(v)) then return nil end
		return v and true or false
	end
	local pvp, rp, hc = on("PvPRuleset"), on("RPRuleset"), on("HardcoreRuleset")
	if hc == nil and type(gr.IsHardcoreActive) == "function" then
		local ok, v = pcall(gr.IsHardcoreActive)
		if ok and not (issecretvalue and issecretvalue(v)) then hc = v and true or false end
	end
	if pvp == nil and rp == nil and hc == nil then return nil end
	if hc then return "Hardcore" end
	if pvp and rp then return "RPPvP" end
	return pvp and "PvP" or rp and "RP" or "Normal"
end

-- Each ruleset's own prices and plan (2026-11-27, the owner: "now do the PvP auction house prices"): each ruleset has
-- its own auction houses, so the companion writes Data.lua and Prices.lua once per ruleset you have characters on, each
-- a function, and only the one for the ruleset you're on is built (the others are dropped unread: no memory). When the
-- game hasn't said the ruleset yet as the files load, Normal's goes in, the others are kept, and PLAYER_LOGIN picks
-- again (ns.PickRulesetSets, Core.lua). A ruleset with none of its own (a character the companion hasn't seen yet) has
-- no plan or prices until the companion's next run: another ruleset's would be another auction house's.
local pending, chosen = nil, {}
local function apply(kind, rs, build)
	local v = build and build() or nil
	chosen[kind] = rs
	if kind == "data" then
		ns.data = v
	else
		v = v or {}
		ns.prices, ns.pricesAt, ns.pricesSource, ns.pricesFeed = v.prices or {}, v.at, v.source, v.feed
		ns.pricesHouse, ns.priceVars = v.house, v.vars or {}
	end
	ns.dataRuleset = rs
end
-- kind: "data" (Data.lua's ns.data) | "prices" (Prices.lua's ns.prices, pricesAt, pricesSource, pricesFeed, pricesHouse)
-- whose totals these are: "all characters" with one ruleset, else "your PvP characters" (2026-11-27: the companion
-- counts each ruleset's characters only: its goal gold, Stats and the week's review)
-- (owner: the goal's character: with characters of the other faction, who can't mail it, "your Horde characters")
function ns.CharactersLabel(owner)
	local side = owner and ns.CharFaction(owner)
	for who in pairs(side and ns.data and ns.data.copied and ns.data.copied.chars or {}) do
		local s = ns.CharFaction(who)
		if s and s ~= side and ns.SameRuleset(who) and not ns.Gone(who) then
			return "your " .. ((side == "H" or side == "Horde") and "Horde" or "Alliance") .. " characters"
		end
	end
	local rs = ns.Ruleset() or ns.dataRuleset or "Normal"
	local plan = ns.data and ns.data.plan
	local others = plan and plan.rulesets and next(plan.rulesets) ~= nil
	if rs == "Normal" and not others then return "all characters" end
	return "your " .. rs .. " characters"
end

function ns.RulesetSet(kind, rs, build)
	-- (a file made for another version of the addon, one this version can't read: left out, Formats.lua)
	if ns.DataRejected and ns.DataRejected(kind) then return end
	local now = ns.Ruleset()
	if now then
		if rs == now then apply(kind, rs, build) end
		return
	end
	pending = pending or {}
	pending[kind] = pending[kind] or {}
	pending[kind][rs] = build
	if rs == "Normal" then apply(kind, rs, build) end
end
function ns.PickRulesetSets()
	local p = pending
	pending = nil
	if not p then return end
	local now = ns.Ruleset() or "Normal"
	for kind, sets in pairs(p) do
		if chosen[kind] ~= now then apply(kind, now, sets[now]) end
	end
end

-- An account with characters of both factions on one ruleset: the companion prices one auction house, and the other
-- faction's characters can't buy or sell there. For them no flips and no deals from it (Snipe goes by the region's sale
-- prices), and Today says whose prices these are (2026-12-22, the product review: a Human was told to buy a flip listed
-- at the Horde's). At login, once the game says your side
function ns.NoteOtherHouse()
	local plan, me = ns.data and ns.data.plan, ns.Side and ns.Side()
	if not (plan and plan.side and me) or plan.side == me then ns.otherHouse = nil return end
	ns.otherHouse = plan.side == "H" and "Horde" or "Alliance"
	plan.flips, plan.vendorFlips, plan.snipe = nil, nil, nil
end
-- Your own scans, by faction too: a ruleset's prices (ns.LiveTable) are of one auction house, the companion's plan's
-- (else your highest character's side), and what a character of the other side sees goes under "Normal:A", which the
-- companion leaves out (2026-12-22, the product review: each side's scan wrote over the other's prices, and was shared as
-- its house's). At login, once this character is noted
function ns.SettleHouse()
	local db, rs, me = ns.db, ns.Ruleset() or "Normal", ns.Side()
	ns.aside = nil
	if not (db and me) then return end
	local top, best = {}, me
	for key, r in pairs(db.chars or {}) do
		local name = type(key) == "string" and key:match("^(.-) %- ")
		local side = type(r) == "table" and ({ Horde = "H", Alliance = "A" })[r.faction or ""]
		if name and side and not ns.Gone(name) and ns.CharRuleset(name) == rs then
			top[side] = math.max(top[side] or 0, tonumber(r.level) or 0)
		end
	end
	db.ahSide = db.ahSide or { t = time() }   -- (t: a buy from before isn't told apart by side, ns.Bought)
	local was, plan = db.ahSide[rs], ns.data and ns.data.plan
	local H, A = top.H or -1, top.A or -1
	if H ~= A then best = H > A and "H" or "A" elseif was then best = was end
	if plan and plan.side and top[plan.side] then best = plan.side end
	if was and was ~= best then
		local sets = db.liveSets or {}
		db.liveSets = sets
		local old, new = rs .. ":" .. was, rs .. ":" .. best
		if rs == "Normal" then sets[old], db.live = db.live, sets[new] else sets[old], sets[rs] = sets[rs], sets[new] end
		sets[new] = nil
		-- (and what you paid and what's been cheap there, by the keys of ns.HouseKey)
		local base, b, c = rs == "Normal" and "" or rs .. ":", {}, db.snipeCheap or {}
		for k, v in pairs(db.bought or {}) do
			local id, plain = tostring(k):match("^" .. new .. ":(%d+)$"), tostring(k):match("^" .. base .. "(%d+)$")
			k = id and base .. id or plain and old .. ":" .. plain or k
			b[tonumber(k) or k] = v
		end
		c[old], c[rs], c[new] = c[rs], c[new], nil
		db.bought, db.snipeCheap = b, c
	end
	db.ahSide[rs] = best
	if best ~= me then ns.aside = ":" .. me end
end
-- the auction house you're at, as your scans are saved: the ruleset, and the side when it isn't the ruleset's own
function ns.HouseKey() return (ns.Ruleset and ns.Ruleset() or "Normal") .. (ns.aside or "") end
function ns.NoFlipsHere()
	return "Goldfang's flips are listed at the " .. ns.otherHouse .. " auction house, where this character can't buy. " ..
		"The Snipe tab looks through this one."
end

-- t[id] works as on a plain table (reads only); ns.Rows(t) goes through every row
function ns.Packed(buckets)
	local nb = #buckets
	if nb == 0 then return {} end
	return setmetatable({}, {
		packed = buckets,
		__index = function(_, id)
			if type(id) ~= "number" then return nil end
			local b = buckets[id % nb + 1]
			local key = NL .. id .. "="
			local s = find(b, key, 1, true)
			if not s then return nil end
			s = s + #key
			return sub(b, s, find(b, NL, s, true) - 1)
		end,
		__newindex = function() error("Goldfang: a packed table is read-only") end,
	})
end

-- a plain table of numbers by number (id -> n) as a packed one (2026-12-07 memory pass: Quests.lua's route order,
-- ns.qdb.guide, was ~1,600 rows a table slot each, ~80 KB; packed ~18 KB). t[id] then gives the number as a string
-- (tonumber it); ns.Rows goes through it. Anything else in it (a key or value not a whole number): t as it was
function ns.PackNumbers(t, per)
	if type(t) ~= "table" or getmetatable(t) then return t end
	local n = 0
	for k, v in pairs(t) do
		if type(k) ~= "number" or type(v) ~= "number" or k % 1 ~= 0 or v % 1 ~= 0 then return t end
		n = n + 1
	end
	if n == 0 then return t end
	local nb = math.ceil(n / (per or 24))
	local parts = {}
	for i = 1, nb do parts[i] = { NL } end
	for k, v in pairs(t) do
		local p = parts[k % nb + 1]
		p[#p + 1] = k .. "=" .. v .. NL
	end
	local buckets = {}
	for i = 1, nb do buckets[i] = table.concat(parts[i]) end
	return ns.Packed(buckets)
end

-- an array that's done growing, made again at its own size (2026-12-07 memory pass): Lua 5.1 grows an array by doubling,
-- so one of 2,935 numbers had room for 4,096 (64 KB, 47 at its size). t[1..n] only (anything else in it is left out):
-- a new table, so only for one nothing else holds yet. Small ones and very long ones (unpack's limit) as they are
local unpack = unpack
function ns.FitArray(t, n)
	n = n or #t
	if n <= 64 or n > 4000 then return t end
	return { unpack(t, 1, n) }
end

-- Packed records (Data.lua's items, Snipe rows and mob values): each row its fields TAB-joined in the order of `fields`, and t[id] gives back the
-- record as a table ({ p = 6, cb = "...", ns = true }), decoded when first read and kept while anything holds it (a
-- weak cache: the same table on every read, and they don't pile up). Read-only like ns.Packed.
function ns.PackedRecords(fields, buckets)
	local raw = ns.Packed(buckets)
	local rmt = getmetatable(raw)
	if not rmt then return {} end
	local cache = setmetatable({}, { __mode = "v" })
	local function decode(row)
		local r, i = {}, 0
		for v in (row .. "\t"):gmatch("([^\t]*)\t") do
			i = i + 1
			local f = fields[i]
			if f and v ~= "" then r[f] = (v == "true") or tonumber(v) or v end
		end
		return r
	end
	return setmetatable({}, {
		packed = rmt.packed,
		record = true,
		__index = function(_, id)
			local r = cache[id]
			if r then return r end
			local row = raw[id]
			if not row then return nil end
			r = decode(row)
			cache[id] = r
			return r
		end,
		__newindex = rmt.__newindex,
	})
end

-- Lazy tables (2026-11-21, the owner: "do the rest of Data.lua too"): some values kept as Lua source until something
-- first reads them, then built once and kept (later reads are plain). Data.lua's per-character sections (only the
-- character you're on is read at login), the trainers by profession and the Stats tab's data. `plain` holds the rest;
-- `name` (plan.profPlans) says which section in an error.
-- A section that won't build is reported once (the error handler: your error list, the error window) and reads as
-- missing; the same source would fail the same way, so it isn't tried again (2026-11-22: it used to be silent).
local loadstring, tostring = loadstring, tostring
function ns.Lazy(plain, srcs, name)
	local keys = {}
	for k in pairs(srcs) do keys[#keys + 1] = k end
	return setmetatable(plain, {
		lazy = keys,
		__index = function(t, k)
			local s = srcs[k]
			if not s then return nil end
			srcs[k] = nil
			local where = (name or "data") .. "." .. tostring(k)
			local f, e = loadstring(s, "=Goldfang " .. where)
			local ok, v = false, nil
			if f then ok, v = pcall(f, ns) else v = e end
			if not ok then
				local msg = "Goldfang: Data.lua's " .. where .. " wouldn't build: " .. tostring(v)
				local h = geterrorhandler and geterrorhandler()
				if h then pcall(h, msg) end
				return nil
			end
			rawset(t, k, v)
			return v
		end,
	})
end

-- for id, row in ns.Rows(t): every row of a table, packed, lazy or plain (pairs() sees nothing in a packed one, and
-- only what's been read of a lazy one); a packed record's row is its table
function ns.Rows(t)
	local mt = type(t) == "table" and getmetatable(t)
	if mt and mt.lazy then
		for _, k in ipairs(mt.lazy) do local _ = t[k] end
		return pairs(t)
	end
	local b = mt and mt.packed
	if not b then return pairs(t or {}) end
	local i, it = 0, nil
	return function()
		while true do
			if it then
				local id, row = it()
				if id then
					id = tonumber(id)
					return id, (mt.record and t[id] or row)
				end
			end
			i = i + 1
			if not b[i] then return nil end
			it = b[i]:gmatch("\n(%-?%d+)=([^\n]*)")
		end
	end
end

-- has it any rows (next() sees none in a packed table)
function ns.HasRows(t)
	local f, s, c = ns.Rows(t)
	return f(s, c) ~= nil
end
