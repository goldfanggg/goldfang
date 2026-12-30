-- Who teaches a recipe, and the step that says to learn it (2026-12-26, the owner at Blacksmithing 175 beside Karn
-- Stonehoof, a Journeyman, "Learn it (1s 20c)" for Solid Sharpening Stone: "how do I learn it?"). Each recipe's own
-- trainers (TrainerData.lua), your side's, where they stand (Quests.lua's places for the profession). A recipe whose
-- trainers aren't known, or stand nowhere we know, says the rank a trainer needs at least, never a person guessed.
-- Compiled when a page first needs it (ns.LaterFile).
local _, core = ...
core.LaterFile("Trainers", "RecipeTrainerIds RecipeKind TrainerAt TrainerFrom RecipeVendor RecipeFrom ClimbStop LearnHow LearnStep", [==[
local _, ns = ...

-- the NPC ids of a set of trainers, by its number
local ids = {}
function ns.RecipeTrainerIds(set)
	if not ids[set] then
		local t = {}
		local list = (ns.trainerData or ""):match("\n" .. set .. "=([%d,]+):")
		for id in (list or ""):gmatch("%d+") do t[tonumber(id)] = true end
		ids[set] = t
	end
	return ids[set]
end

-- the kind of service (ns.ServiceList's) a recipe's trainers are: "Recipe:Blacksmithing:18"; nil when they aren't known,
-- or none of your side's has a place
local kinds = {}
function ns.RecipeKind(spell, prof)
	if not (spell and prof) then return nil end
	if kinds[spell] == nil then
		local set = (ns.trainerData or ""):match("\n(%d+)=[%d,]+:[%d,]*%f[%d]" .. spell .. "%f[%D]")
		kinds[spell] = set or false
	end
	local kind = kinds[spell] and ("Recipe:" .. prof .. ":" .. kinds[spell])
	return kind and #ns.ServiceList(kind) > 0 and kind or nil
end

-- the one of them to go to: { area, x, y, who }. The nearest on this continent; one across the sea when there's none
-- here, or when a crossing or your hearth gets you there sooner than the way overland (an Undercity blacksmith: the
-- zeppelin to Orgrimmar, not Booty Bay)
local FAR, SOONER = 3000, 120   -- (yards from which it's looked at; seconds it must save)
-- (seconds to a place, over land or by a boat, zeppelin or your hearth: the quicker. nil: no way we know)
local function secsTo(w)
	if not ns.TravelSecsTo then return nil end
	local here = ns.PlayerWorld and ns.PlayerWorld()
	local land = here and ns.WorldPos(w) == here and ns.TravelSecsTo(w) or nil
	local sea = ns.TravelSeaSecs(w)
	return land and sea and math.min(land, sea) or land or sea
end
function ns.TrainerAt(kind)
	local t, yards = ns.NearestService(kind)
	if t and (yards or 0) < FAR then return t end
	local far, sea = ns.FarService(kind)
	if not t then return far end
	if far and sea then
		local here, over = secsTo(t), secsTo(far)
		if here and over and over + SOONER < here then return far end
	end
	return t
end

-- who a step's recipe is learned from, in words: "Saru Steelfury in Orgrimmar", and their place; or "a Blacksmithing
-- trainer of Expert rank or higher": the rank you need to have the skill it takes
local RANKS = { { 75, "Apprentice" }, { 150, "Journeyman" }, { 225, "Expert" }, { 300, "Artisan" } }
function ns.TrainerFrom(s, prof)
	local kind = ns.RecipeKind(s.spell, prof)
	local t = kind and ns.TrainerAt(kind)
	local zone = t and ns.ZoneName and ns.ZoneName(t.area)
	if t and t.who and zone then return t.who .. " in " .. zone, t, kind end
	for _, r in ipairs(s.req and RANKS or {}) do
		if s.req <= r[1] then
			return string.format("a%s %s trainer%s", (prof or ""):find("^[AE]") and "n" or "", prof or "profession",
				r[1] > 75 and (" of " .. r[2] .. " rank or higher") or "")
		end
	end
	return nil
end

-- who sells at a place, and to which side: the companion's word (p.who), else whoever the quest data has standing there
local sellers = {}
local function sellerAt(p)
	local spot = string.format("%g,%g", p.x, p.y)
	local key = p.map .. ":" .. spot
	if sellers[key] == nil then
		local found = false
		for _, list in pairs(ns.qdb and ns.qdb.svc or {}) do
			local i = list:find(":" .. spot, 1, true)
			while i and not found do
				local entry, area = list:sub(math.max(1, i - 200), i - 1):match("([^#]*)$"), nil
				area = tonumber(entry:match("(%d+)$"))
				local f, who = entry:match("^%d+@([^@]*)@([^@]*)@")
				local after = list:sub(i + 1 + #spot, i + 1 + #spot)
				if who and not after:find("[%d.]") and ns.qdb.maps and ns.qdb.maps[area] == p.map then found = { who = who, f = f, area = area } end
				i = list:find(":" .. spot, i + 1, true)
			end
			if found then break end
		end
		sellers[key] = found
	end
	return sellers[key] or nil
end

-- the vendor to buy a recipe item from: { map, area, x, y, lvl, who }. One your side can use, your level reaches and
-- that's the quickest to get to, over the sea too; the one picked stays while you're on your way, unless another is
-- SOONER by two minutes. nil: no place known. (2026-12-26, the owner, 185 Blacksmithing, "Buy Plans: Massive Iron Axe
-- (44s 00c)" with the arrow on an auctioneer: "where do I learn this plan?")
local picked = {}
function ns.RecipeVendor(b)
	local side, list = ns.Side and ns.Side(), {}
	for _, p in ipairs(b.places or {}) do
		local s = sellerAt(p)
		if not (s and side and s.f ~= "" and not s.f:find(side, 1, true)) then
			list[#list + 1] = { map = p.map, x = p.x, y = p.y, lvl = p.lvl, area = s and s.area, who = p.who or s and s.who }
		end
	end
	local best, bestSecs
	for _, w in ipairs(list) do
		if ns.PlaceReachable(w) then
			local secs = (secsTo(w) or 36000) - (picked[b.item] == w.x and SOONER or 0)
			if not best or secs < bestSecs then best, bestSecs = w, secs end
		end
	end
	picked[b.item or 0] = best and best.x
	return best or list[1]
end

-- how a step's recipe is learned: (short, for a row's line; long, for its hover). At the trainer, or from its recipe
-- item bought from a vendor or on the AH (s.buy: the companion's plans use those since 2026-12-20)
-- ("on the AH", "from Vharr, Stranglethorn Vale 32.4, 27.9", or "from the vendor at ..." when it's not known who)
function ns.RecipeFrom(b, w)
	if b.where == "ah" then return "on the AH" end
	w = w or ns.RecipeVendor(b)
	local at = w and ns.VendorFlipWhere({ where = { w } })
	return at and (w.who and ("from " .. w.who .. ", " .. at) or ("from the vendor at " .. at)) or "from a vendor"
end
local function money(c) return ns.UI.Plain(ns.Money(c or 0)) end
-- where a climb stops, in words (pl: a profession's plan, or its row in the comparison). Past there only a recipe you
-- can't count on getting would go on: named, with where it's from, and never a step (2026-12-26, the owner, sent for one
-- of a vendor's plans it has one at a time of: "I don think the guide should route to rare plans")
function ns.ClimbStop(pl)
	local c, to = pl.carry, pl.to or 0
	if not c then return string.format("Stops at %d: %s.", to, pl.stop or "") end
	local from
	if c.where == "inside" then from = string.format("%s teaches it, inside a dungeon", c.who or "Its only trainer")
	elseif c.where == "ah" then from = string.format("It drops from mobs, so you'd have to find one or buy it on the AH when someone lists it (about %s)", money(c.fee))
	else from = string.format("You can buy it %s for %s, but only a few are sold at a time", ns.RecipeFrom(c), money(c.fee)) end
	return string.format("Stops at %d: no recipe you can be sure to get gives points past it. %s would take you to %d. %s.", to,
		c.name or ("The recipe for " .. (c.makes or "another craft")), c.to or 300, from)
end
function ns.LearnHow(s, prof)
	local fee = money(ns.LearnFee(s))
	local b = s.buy
	if b and ns.RecipeHeld(s) then
		local at = (C_Item.GetItemCount(b.item) or 0) > 0 and "bags" or "bank"
		return "Learn it: it's in your " .. at .. " · ", string.format("%s is in your %s: use it to learn the recipe.", b.name or "Its recipe", at)
	elseif b then
		local from = ns.RecipeFrom(b)
		return string.format("Buy %s %s (%s) · ", b.name or "its recipe", from, fee),
			string.format("Buy %s %s first (%s), then learn it.", b.name or "its recipe", from, fee)
	end
	local from, t = ns.TrainerFrom(s, prof)
	return "Learn it " .. (from and ("from " .. from .. " ") or "") .. "(" .. fee .. ") · ",
		string.format("Learn the recipe from %s%s first (%s).", from or ("the " .. (prof or "profession") .. " trainer"),
			t and string.format(" %.1f, %.1f", t.x, t.y) or "", fee)
end

-- A step of its own for the recipe the batch's first craft still needs, so the arrow has somewhere to go (2026-12-26, the
-- owner in Thunder Bluff, the arrow on the auctioneer beside them: "it should route me to org and the trainer"):
-- the row, whether it goes before the buying, and the crafts it has the recipes for. A trainer's in a capital comes
-- first, as there's an auction house and a bank there to do the rest at; in a town without one, the mats are bought
-- first, where you are. A vendor's always comes first: it can be a long way off, and the mats are no use without it.
-- nil: nothing to learn, or not yet (its skill, or a mat that has to wait)
function ns.LearnStep(nx, prof, waits)
	local x1
	for _, x in ipairs(nx.steps or {}) do
		if not waits(x) and (x.step.req or 0) <= nx.rank then x1 = x; break end
	end
	local s = x1 and x1.step
	if not (s and ns.ToLearn(s)) then return nil end
	local name = ns.ItemName(s.item) or s.name or "the recipe"
	local fee = money(ns.LearnFee(s))
	local b, taught = s.buy, { [s] = true }
	local row = { icon = "Interface\\Icons\\INV_Misc_Book_11", title = "Learn " .. name, pill = "learn", pillStyle = "warn",
		tip = select(2, ns.LearnHow(s, prof)) }
	if b then
		local what = b.name or "its recipe"
		if ns.RecipeHeld(s) then
			local bags = (C_Item.GetItemCount(b.item) or 0) > 0
			row.sub = (bags and "It's in your bags: use " or "It's in your bank: take out and use ") .. what
			row.go = not bags and "bank" or nil
			return row, true, taught
		end
		row.title, row.pill, row.pillStyle = "Buy " .. what, b.where == "ah" and "AH" or "vendor", "mute"
		if b.where == "ah" then
			row.go, row.sub = "ah", string.format("%s on the AH, then use it to learn %s", fee, name)
			return row, true, taught
		end
		local w = ns.RecipeVendor(b)
		row.at = w and { map = w.map, area = w.area, x = w.x, y = w.y, who = w.who or ("The vendor with " .. what) } or nil
		row.sub = string.format("%s %s, then use it to learn %s", fee, ns.RecipeFrom(b, w), name)
		if #(nx.buys or {}) > 0 then
			row.tip = row.tip .. (b.open and "\nGet it before the mats, so you don't hold mats you can't use yet."
				or "\nGet it before the mats: a vendor may have only one, and be out of it.")
		end
		return row, w ~= nil, taught
	end
	local from, t, kind = ns.TrainerFrom(s, prof)
	-- (the batch's others they teach that your skill's enough for: one trip)
	local more = {}
	for _, x in ipairs(kind and nx.steps or {}) do
		local o = x.step
		if o ~= s and not o.buy and ns.ToLearn(o) and (o.req or 0) <= nx.rank and ns.RecipeKind(o.spell, prof) == kind then
			taught[o] = true
			more[#more + 1] = string.format("%s (%s)", ns.ItemName(o.item) or o.name or "?", money(ns.LearnFee(o)))
		end
	end
	if #more > 0 then
		row.title = string.format("Learn %s and %d more", name, #more)
		row.tip = row.tip .. "\nLearn there too: " .. table.concat(more, ", ") .. "."
	end
	row.go = kind
	row.sub = (t and string.format("%s, %s %.1f, %.1f", t.who, ns.ZoneName(t.area), t.x, t.y)
		or from and ("From " .. from) or ("From the " .. prof .. " trainer")) .. " · " .. fee
	local capital = t ~= nil and ns.IsCapital(t)
	if capital and #(nx.buys or {}) > 0 then
		row.tip = row.tip .. "\n" .. ns.ZoneName(t.area) .. " has an auction house and a bank, so learn it first and get the mats there."
	end
	return row, capital, taught
end
]==])
