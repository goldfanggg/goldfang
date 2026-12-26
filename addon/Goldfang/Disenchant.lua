-- What an item is best for: the auction house, a vendor or disenchanting (2026-12-21, the rival research's build list
-- #1: the item verdict with a disenchant value is in most of the winning Forever addons, and Goldfang priced the AH and
-- the vendor but not the enchanter). The tooltip's "Best" line compares the three, each as you'd get it: the AH after
-- its 5% cut, the vendor's price, and what disenchanting gives on average at the AH (its mats after the cut). The
-- vendor panel keeps a green worth more disenchanted when one of your characters is an enchanter.
local _, ns = ...

local GREY = "|cff8d8b85"
local CUT = ns.AH_KEEP or 0.95   -- (the AH's 5% cut: Core.lua)

-- Classic's disenchant table (warcraft.wiki.gg "Disenchanting tables", the rows to item level 65, which are the original
-- game's): { top item level, { {item, chance, average count}, ... } }. Counts are the average of the range (each count
-- as likely). Shards from greens and blues are always one.
-- (each table a string, "top item level:item,chance,count item,chance,count;", read when a tooltip asks: as tables they
-- took 16 KB from the login. The items: dusts 10940 Strange, 11083 Soul, 11137 Vision, 11176 Dream, 16204
-- Illusion; essences 10938/10939 Magic, 10998/11082 Astral, 11134/11135 Mystic, 11174/11175 Nether, 16202/16203 Eternal
-- (lesser/greater); shards 10978/11084 Glimmering, 11138/11139 Glowing, 11177/11178 Radiant, 14343/14344 Brilliant
-- (small/large), 20725 Nexus Crystal)
local ARMOR = "15:10940,0.8,1.5 10938,0.2,1.5;20:10940,0.75,2.5 10939,0.2,1.5 10978,0.05,1;25:10940,0.75,5 10998,0.15,1.5 10978,0.1,1;30:11083,0.75,1.5 11082,0.2,1.5 11084,0.05,1;35:11083,0.75,3.5 11134,0.2,1.5 11138,0.05,1;40:11137,0.75,1.5 11135,0.2,1.5 11139,0.05,1;45:11137,0.75,3.5 11174,0.2,1.5 11177,0.05,1;50:11176,0.75,1.5 11175,0.2,1.5 11178,0.05,1;55:11176,0.75,3.5 16202,0.2,1.5 14343,0.05,1;60:16204,0.75,1.5 16203,0.2,1.5 14344,0.05,1;65:16204,0.75,3.5 16203,0.2,2.5 14344,0.05,1;"
local WEAPON = "15:10940,0.2,1.5 10938,0.8,1.5;20:10940,0.2,2.5 10939,0.75,1.5 10978,0.05,1;25:10940,0.15,5 10998,0.75,1.5 10978,0.1,1;30:11083,0.2,1.5 11082,0.75,1.5 11084,0.05,1;35:11083,0.2,3.5 11134,0.75,1.5 11138,0.05,1;40:11137,0.2,1.5 11135,0.75,1.5 11139,0.05,1;45:11137,0.2,3.5 11174,0.75,1.5 11177,0.05,1;50:11176,0.2,1.5 11175,0.75,1.5 11178,0.05,1;55:11176,0.22,3.5 16202,0.75,1.5 14343,0.03,1;60:16204,0.22,1.5 16203,0.75,1.5 14344,0.03,1;65:16204,0.22,3.5 16203,0.75,2.5 14344,0.03,1;"
local RARE = "25:10978,1,1;30:11084,1,1;35:11138,1,1;40:11139,1,1;45:11177,1,1;50:11178,1,1;55:14343,1,1;65:14344,0.995,1 20725,0.005,1;"
local EPIC = "39:;45:11177,1,3;50:11178,1,3;55:14343,1,3;60:20725,1,1;88:20725,1,1.5;"
local ARMOR_CLASS, WEAPON_CLASS = 4, 2
local NOT_DE = { INVTYPE_BODY = true, INVTYPE_TABARD = true, [""] = true }   -- (shirts, tabards: no magic in them)

local function row(tbl, ilvl)
	for top, what in tbl:gmatch("(%d+):([^;]*);") do
		if ilvl <= tonumber(top) then
			local r = {}
			for item, chance, count in what:gmatch("(%d+),([%d%.]+),([%d%.]+)") do
				r[#r + 1] = { tonumber(item), tonumber(chance), tonumber(count) }
			end
			return #r > 0 and r or nil
		end
	end
end

-- what disenchanting an item gives: { {item, chance, count} }, or nil when it can't be disenchanted (or the game
-- hasn't its details yet)
function ns.DisenchantResults(item)
	if not ns.ItemInfo then return nil end
	local _, _, quality, ilvl, _, _, _, _, equipLoc, _, _, classID = ns.ItemInfo(item)
	if not (quality and ilvl and classID) or NOT_DE[equipLoc or ""] then return nil end
	if classID ~= ARMOR_CLASS and classID ~= WEAPON_CLASS then return nil end
	if quality == 2 then
		if ilvl < (classID == WEAPON_CLASS and 6 or 5) then return nil end
		return row(classID == WEAPON_CLASS and WEAPON or ARMOR, ilvl)
	elseif quality == 3 then
		return row(RARE, ilvl)
	elseif quality == 4 then
		return row(EPIC, ilvl)
	end
end

-- its average worth at the AH (the mats, after the cut); nil when a likely mat has no price
function ns.DisenchantValue(item)
	local res = ns.DisenchantResults(item)
	if not res then return nil end
	local v, priced = 0, 0
	for _, r in ipairs(res) do
		local p = ns.Price and ns.Price(r[1])
		if p then v, priced = v + p * r[2] * r[3], priced + r[2] end
	end
	if priced < 0.7 then return nil end   -- (the likely result unpriced: no guess)
	return math.floor(v * CUT)
end

-- one of your characters is an enchanter you can mail (noted at each login on it; ns.CanMail: the same ruleset and side)
function ns.HasEnchanter()
	for key, on in pairs(ns.db and ns.db.enchanters or {}) do
		if on and (key == ns.CharKey() or ns.CanMail(key:match("^(.-) %- ") or key)) then return true end
	end
	return false
end

-- the verdict: best ("auction" | "vendor" | "disenchant"), and each value (nil: not an option)
function ns.ItemVerdict(item, ahPrice)
	local _, _, _, _, _, _, _, _, _, _, sell, _, _, bind = ns.ItemInfo(item)
	-- (less the deposits lost to the tries that don't sell, ns.AHNet, and a vendor who pays as much is better: as the Gold
	-- page and the vendor panel have it. 2026-12-23, the advice review: "sell now" on gems that page sends to a vendor)
	local ah = (bind ~= 1 and ahPrice and ahPrice > 0) and math.floor(ns.AHNet and ns.AHNet(item, ahPrice) or ahPrice * CUT) or nil
	local vendor = (sell and sell > 0) and sell or nil
	local de = ns.DisenchantValue(item)
	local best, bestV
	-- (as many as are spare: 4 Raptor Eggs, 3 of them for today's cooking, are 1 to sell, as the Gold page counts them)
	local n = (ns.TradableBagCounts and ns.TradableBagCounts() or {})[item] or 1
	if n > 1 and ns.CraftKeep then n = math.max(1, n - ((ns.CraftKeep(ns.PlayerName()) or {})[item] or 0)) end
	for _, o in ipairs({ { "auction", ah }, { "disenchant", de }, { "vendor", vendor } }) do
		-- (the vendor against the AH by the one rule the pages have: ns.VendorIsBest)
		if o[2] and (not bestV or o[2] > bestV or o[1] == "vendor" and (o[2] >= bestV or best == "auction" and ns.VendorIsBest
				and ns.VendorIsBest(item, ahPrice, n))) then best, bestV = o[1], o[2] end
	end
	return best, { auction = ah, vendor = vendor, disenchant = de }
end

local WORD = { auction = "Auction", vendor = "Vendor", disenchant = "Disenchant" }

-- the tooltip's line, for an item you could disenchant (or one a vendor pays more for than the AH):
-- { "Best", "Disenchant ~3g 10s  (AH 2g 80s, vendor 1g)" }
function ns.VerdictLine(item, ahPrice)
	local best, v = ns.ItemVerdict(item, ahPrice)
	if not best then return nil end
	if not v.disenchant and not (best == "vendor" and v.auction) then return nil end   -- (nothing the other lines don't say)
	local others = {}
	for _, k in ipairs({ "auction", "disenchant", "vendor" }) do
		if k ~= best and v[k] then
			-- (more at the AH and still the vendor: said why. "Best: Vendor 60c (AH 6s 71c)" read as a mistake. 2026-12-24)
			others[#others + 1] = (k == "auction" and "AH" or k) .. " " .. ns.Money(v[k])
				.. (k == "auction" and best == "vendor" and v[k] > v[best] and ": not worth the posting" or "")
		end
	end
	return { "Best", WORD[best] .. " " .. (best == "disenchant" and "~" or "") .. ns.Money(v[best]) ..
		(#others > 0 and (GREY .. "  (" .. table.concat(others, ", ") .. ")|r") or "") }
end

local f = CreateFrame("Frame")
pcall(f.RegisterEvent, f, "PLAYER_LOGIN")
pcall(f.RegisterEvent, f, "SKILL_LINES_CHANGED")
f:SetScript("OnEvent", function()
	if not (ns.db and ns.LiveProfessions) then return end
	local ok, profs = pcall(ns.LiveProfessions)
	if not ok then return end
	ns.db.enchanters = ns.db.enchanters or {}
	ns.db.enchanters[ns.CharKey()] = profs.Enchanting and true or nil
end)
