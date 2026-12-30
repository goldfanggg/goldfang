-- Goldfang tooltip lines: your own stats for the item, from the pipeline's data file.
-- Uses the official TooltipDataProcessor post-call (supported on Forever); touches nothing else.
local _, ns = ...

local GOLD, GREY, GREEN, RED = "|cffd4af37", "|cff9d9d9d", "|cff40c040", "|cffe06060"

local function pct(x)
	return string.format("%d%%", math.floor(x * 100 + 0.5))
end

-- Every priced item (Prices.lua, 2026-11-15): Goldfang's own copy of your realm's AH and the realm and region
-- numbers, written by the pipeline, so prices work for any item without another addon loaded.
-- each item is one string "price,realm,sale,sold/day,listed,cheapest,trend,expires,low,high" (memory), split here when
-- asked; expires = 1: it sells region-wide but mostly runs out unsold on your realm (the companion's hourly snapshots).
-- low, high (2026-11-30, the owner: price history on item tooltips, "so a player can tell whether today's price is a
-- good one before buying or posting"): the lowest and highest AH market price over the last 7 days, as whole percents
-- of the price (smaller than copper), only where the companion has 3+ days of history; read here as copper (pi.low,
-- pi.high). An older Prices.lua has no such fields: nil.
local FIELDS = { "price", "realm", "sale", "spd", "listed", "min", "trend", "xp", "lop", "hip" }
function ns.PriceInfo(itemID)
	local p = ns.prices and ns.prices[itemID]
	if type(p) ~= "string" then return nil end
	local out, i = {}, 0
	for v in (p .. ","):gmatch("([^,]*),") do
		i = i + 1
		if FIELDS[i] and v ~= "" then out[FIELDS[i]] = tonumber(v) end
	end
	if out.price and out.lop and out.hip then
		out.low, out.high = math.floor(out.price * out.lop / 100 + 0.5), math.floor(out.price * out.hip / 100 + 0.5)
	end
	return out
end

-- Each version's price (2026-12-19, the owner on two tooltips: "why doesnt the tool tip ref the item, different versions
-- are worth different prices"): an item with random suffixes, "of the Bear" or "of the Eagle", is priced per version
-- where the companion has seen enough of it (Prices.lua's ns.priceVars, wowgold.addon.render_vars). A
-- version is the item link's bonus ids, sorted and joined by "," (Forever's links carry the same ids as the auction
-- data: item:14113::::::::17:1491:::1:12745 is bonus 12745)
function ns.VariantKey(link)
	if type(link) ~= "string" or (ns.Secret and ns.Secret(link)) then return nil end
	local s = link:match("item:([%-%d:]*)")
	if not s then return nil end
	local f = {}
	for v in (s .. ":"):gmatch("([^:]*):") do f[#f + 1] = v end
	local n = tonumber(f[13] or "")
	if not n or n < 1 then return nil end
	local ids = {}
	for i = 1, n do
		local b = tonumber(f[13 + i] or "")
		if b then ids[#ids + 1] = b end
	end
	if #ids == 0 then return nil end
	table.sort(ids)
	return table.concat(ids, ",")
end

-- a one-id version as the two characters the companion writes it in (wowgold.addon.var_key), nil when it's written in full
local CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
local function versionCode(key)
	local n = tonumber(key)
	n = n and n - 12000
	if not n or n < 0 or n >= 62 * 62 then return nil end
	local a, b = math.floor(n / 62) + 1, n % 62 + 1
	return CHARS:sub(a, a) .. CHARS:sub(b, b)
end

-- the price of the version a link is: price, or nil and true when the item has priced versions but not this one (too
-- few seen: the item's price is for all of them), or nil when the item has none
function ns.VariantPrice(itemID, link)
	local row = ns.priceVars and ns.priceVars[itemID]
	if type(row) ~= "string" then return nil end
	local key = ns.VariantKey(link)
	if key then
		-- ("481b=KdKe;65b=Kf": 4g 81s for two versions, 65s for one; or "12718=6500", written in full, as every one was
		-- before 0.29.124)
		local code = versionCode(key)
		for left, right in row:gmatch("([^;=]+)=([^;]+)") do
			if left == key then return tonumber(right) end
			local figures, zeros = left:match("^(%d%d?%d?)(%l?)$")
			if code and figures then
				for i = 1, #right - 1, 2 do
					if right:sub(i, i + 1) == code then
						return tonumber(figures) * 10 ^ (zeros ~= "" and zeros:byte() - 96 or 0)
					end
				end
			end
		end
	end
	return nil, true
end

-- a version's price against the item's (all versions): the Post tab's floor for gear goes with it (AH.lua). nil when
-- it's the item's price that counts (no versions, this one not priced, or no price for the item)
function ns.VersionScale(itemID, link)
	local v = link and ns.VariantPrice(itemID, link)
	if not v then return nil end
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local pi = ns.PriceInfo(itemID)
	local all = (it and it.p) or (pi and pi.price)
	if not all or all <= 0 then return nil end
	return v / all
end

-- the tooltip's line for it: "This version: 4g 20s (all versions 1g 10s)", or that the price is for all versions
local function variantLine(itemID, link, all)
	if not link then return nil end
	local m, others = ns.VariantPrice(itemID, link)
	if m then
		return { "This version", ns.Money(m) .. (all and (GREY .. "  (all versions " .. ns.Money(all) .. ")|r") or "") }
	elseif others then
		return { "This version", GREY .. "too few sold to price: the price is for all versions|r" }
	end
end

-- money to the nearest useful coin, for "about" figures: "1g 20s", "22s", "4s 50c", "75c" (the 7-day low and high are
-- whole percents of the price, and the craft check's figures are estimates: copper would read as false precision)
local function approx(c)
	c = math.floor((c or 0) + 0.5)
	local sign = c < 0 and "-" or ""
	c = math.abs(c)
	if c >= 1000000 then return sign .. ns.Commas(math.floor(c / 10000 + 0.5)) .. "g" end
	if c >= 10000 then
		local s = math.floor(c / 100 + 0.5)
		local g = math.floor(s / 100)
		return sign .. g .. "g" .. (s % 100 > 0 and (" " .. (s % 100) .. "s") or "")
	end
	if c >= 1000 then return sign .. math.floor(c / 100 + 0.5) .. "s" end
	if c >= 100 then return sign .. math.floor(c / 100) .. "s" .. (c % 100 > 0 and (" " .. (c % 100) .. "c") or "") end
	return sign .. c .. "c"
end
ns.MoneyApprox = approx

-- the 7-day low, high and which way it's going: "rising" / "falling" from Prices.lua's 7-day trend (written from 5% up
-- or down), else "steady". nil without 3+ days of history.
local STEADY = 0.05
function ns.PriceHistory(itemID)
	local pi = ns.PriceInfo(itemID)
	if not (pi and pi.low and pi.high) then return nil end
	local t = pi.trend or 0
	-- (today's price outside the week's: part of it. 2026-12-23, the advice review: "Market 78c ... 7 days low 1s 17c, steady")
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local p = it and it.p
	if p and p > 0 and p < pi.low * (1 - STEADY) then return p, pi.high, t < STEADY and "falling" or "rising", t <= -STEADY and t or nil end
	if p and p > pi.high * (1 + STEADY) then return pi.low, p, t > -STEADY and "rising" or "falling", t >= STEADY and t or nil end
	return pi.low, pi.high, (t >= STEADY and "rising") or (t <= -STEADY and "falling") or "steady", pi.trend
end
-- the tooltip's line: "7 days", "low 22s · high 31s · rising +12%"
-- (range: only the low and high, where the AH price line says which way it's going: "rising +114%" over "AH price down 55%
-- in 7 days", the plan's prices and the price file's from different hours. 2026-12-24, the play review)
function ns.HistoryLine(itemID, range)
	local lo, hi, dir, t = ns.PriceHistory(itemID)
	if not lo then return nil end
	if range then return { "7 days", "low " .. approx(lo) .. " · high " .. approx(hi) } end
	local col = (dir == "rising" and GREEN) or (dir == "falling" and RED) or GREY
	return { "7 days", "low " .. approx(lo) .. " · high " .. approx(hi) .. " · " .. col .. dir ..
		((dir ~= "steady" and t) and string.format(" %+d%%", math.floor(t * 100 + 0.5)) or "") .. "|r" }
end

-- the price Goldfang values an item at: the plan's (capped for resets, realm-checked) where it has one, else Prices.lua
function ns.Price(itemID)
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	if it and it.p then return it.p end
	local p = ns.prices and ns.prices[itemID]
	return type(p) == "string" and tonumber(p:match("^([^,]*)")) or nil
end

-- sells region-wide, but on your realm most of it runs out unsold (the plan's items: xp; any item: Prices.lua)
local EXPIRES = "Mostly expires unsold on your realm"

local function perDay(s)
	return s >= 10 and string.format("%d", s) or string.format("%.1f", s)
end

-- where the sale numbers come from (Prices.lua): the region data (an auction addon's, or "region": the price feed's over every
-- auction house, 2026-11-26), or Goldfang's own estimates from your auction house's snapshots (release plan section 5)
local function own() return ns.pricesSource == "goldfang" end
function ns.SaleWhere() return own() and "here, est." or "region" end
-- the region's prices this version came with, past AGE_SHOWN old: "region, 12 days ago" (2026-12-15, the addon-only
-- review: the tooltip said "Market 1s 91c (2842/day region)" with no date, and players post by it)
local AGE_SHOWN = 3 * 86400
local function saleWhere()
	if ns.pricesSource == "snapshot" and ns.pricesAt and time() - ns.pricesAt > AGE_SHOWN then
		return string.format("region, %d days ago", math.floor((time() - ns.pricesAt) / 86400))
	end
	return ns.SaleWhere()
end

-- the lines for an item only Prices.lua knows (not in the plan's data)
-- the line under Market when the AH asks more than a vendor sells it for (ns.WorthCap: Black Lotus, Arcane Crystal at the
-- Black Market's 50g; 2026-12-08, the gold methods update): Goldfang's advice values it at that, so the tooltip says so
local function capLine(itemID, price)
	local cap = price and ns.WorthCap and ns.WorthCap(itemID, price)
	if cap and cap < price then
		return { "Worth at most", ns.Money(cap) .. GREY .. "  (a vendor sells it for that)|r" }
	end
end

local function priceOnlyLines(pi, itemID)
	local lines = {}
	if pi.price then
		table.insert(lines, { "Market", ns.Money(pi.price) .. (pi.spd and (GREY .. "  (" .. perDay(pi.spd) .. "/day " .. saleWhere() .. ")|r") or "") })
		local c = capLine(itemID, pi.price)
		if c then table.insert(lines, c) end
	end
	if pi.sale and pi.sale ~= pi.price then
		table.insert(lines, { "Sells for", ns.Money(pi.sale) .. GREY .. (own() and "  (your AH, 7-day median)|r" or "  (region avg)|r") })
	end
	if pi.min or pi.listed then
		table.insert(lines, { "Your AH", (pi.min and ("from " .. ns.Money(pi.min)) or "") .. (pi.listed and (GREY .. "  " .. pi.listed .. " listed|r") or "") })
	end
	local hist = pi.low and ns.HistoryLine(itemID)   -- (it says the week's trend too)
	if hist then
		table.insert(lines, hist)
	elseif pi.trend then
		table.insert(lines, { "AH price", (pi.trend < 0 and RED or GREEN) .. string.format("%+d%% this week", math.floor(pi.trend * 100 + 0.5)) .. "|r" })
	end
	if pi.xp == 1 then
		table.insert(lines, { EXPIRES, "" })
	end
	return lines
end

-- Who drops it (Quests.lua: the public Forever quest data, with your own rate once you've looted enough of that mob, else
-- Classic's; 2026-11-15): up to 3 lines "Galak Scout (25-26, Thousand Needles)" "12%".
local DROP_LINES = 3
-- (your own first, from Kills.lua: "32% (24 of 75) yours", and "rough" of a few corpses; 2026-12-26. A rough one doesn't
-- replace the data's: only from ROUGH_OK looted)
local ROUGH_OK = 20
local function ownDrops(itemID, dr)
	local mine = ns.MyDrops and ns.MyDrops(itemID) or {}
	if #mine == 0 then return dr end
	local known, out = {}, {}
	for k = 1, #(dr or {}), 3 do known[dr[k]] = dr[k + 1] end
	local taken = {}
	for _, m in ipairs(mine) do
		if m.n >= ROUGH_OK or (known[m.npc] or -1) < 0 then
			taken[m.npc] = true
			out[#out + 1] = { m.npc, m.rate, m, m.score }
		end
	end
	for k = 1, #(dr or {}), 3 do
		if not taken[dr[k]] then out[#out + 1] = { dr[k], dr[k + 1], dr[k + 2], dr[k + 1], k } end
	end
	table.sort(out, function(a, b) if a[4] ~= b[4] then return a[4] > b[4] end return (a[5] or 0) < (b[5] or 0) end)
	local flat = {}
	for _, o in ipairs(out) do flat[#flat + 1] = o[1]; flat[#flat + 1] = o[2]; flat[#flat + 1] = o[3] end
	return flat
end
function ns.DropLines(itemID)
	local dr = ownDrops(itemID, ns.QDrops and ns.QDrops(itemID))
	if not dr then return nil end
	local lines = {}
	for k = 1, #dr, 3 do
		if #lines >= DROP_LINES then break end
		local n = ns.QNpc and ns.QNpc(dr[k])
		if n then
			local rate, src = dr[k + 1], dr[k + 2]
			local r = rate < 0 and (GREY .. "chance not known|r") or rate >= 1 and string.format("%.1f a kill", rate) or pct(rate)
			if type(src) == "table" then
				r = GREEN .. pct(rate) .. "|r" .. GREY .. string.format(" yours, %d of %d%s|r", src.hits, src.n, src.sure == "rough" and " (rough)" or "")
			elseif src == 1 then r = GREEN .. r .. "|r" .. GREY .. " yours|r" end
			local lv = n.min and ((n.max and n.max ~= n.min) and (n.min .. "-" .. n.max) or tostring(n.min)) or "?"
			local zone = ns.QWhere and select(2, ns.QWhere(n)) or n.zone
			lines[#lines + 1] = { (#lines == 0 and "Drops from " or "  ") .. n.name .. GREY .. " (" .. lv .. ((zone and ns.ZoneName(zone)) and (", " .. ns.ZoneName(zone)) or "") .. ")|r", r }
		end
	end
	return #lines > 0 and lines or nil
end

local function withDrops(lines, itemID)
	-- (what your characters hold and can craft, Holdings.lua, 2026-12-21: before who drops it)
	local hl = ns.HeldLines and ns.HeldLines(itemID)
	if hl then
		lines = lines or {}
		for _, l in ipairs(hl) do lines[#lines + 1] = l end
	end
	local ok, why = pcall(ns.KeptWhy, itemID)
	if ok and why then
		lines = lines or {}
		lines[#lines + 1] = { "Kept", why }
	end
	local dl = ns.DropLines(itemID)
	if not dl then return lines end
	lines = lines or {}
	for _, l in ipairs(dl) do lines[#lines + 1] = l end
	return lines
end

-- Pure function so it can be tested: returns a list of {left, right} lines for an item id (and its link: which version)
function ns.TooltipLines(itemID, link)
	local d = ns.data
	local it = d and d.items and d.items[itemID]
	if not it then
		local pi = ns.PriceInfo(itemID)
		-- your own AH scan (Scan.lua) first, whenever there's one and the companion's own look at your auction house
		-- (pi.min) isn't here: 2026-12-15, the addon-only review: for any item in the region snapshot the scan was
		-- skipped, so a scan looked as if it did nothing
		local lines = {}
		local price, at, q = ns.Live(itemID)
		if price and not (pi and pi.min) then
			lines[1] = { "Your AH", "from " .. ns.Money(price) .. GREY .. "  (" .. (q and (q .. " listed, ") or "") ..
				"your scan " .. ns.Ago(at) .. ")|r" }
		end
		local vl = variantLine(itemID, link, pi and pi.price)
		if vl then lines[#lines + 1] = vl end
		for _, l in ipairs(pi and priceOnlyLines(pi, itemID) or {}) do lines[#lines + 1] = l end
		lines[#lines + 1] = ns.PaidLine(itemID, ns.VariantPrice(itemID, link) or price or (pi and pi.price))
		-- (auction, vendor or disenchant: Disenchant.lua, 2026-12-21)
		local best = ns.VerdictLine and ns.VerdictLine(itemID, (pi and pi.price) or price)
		if best then lines[#lines + 1] = best end
		return withDrops(#lines > 0 and lines or nil, itemID)
	end
	local lines = {}
	local vl = variantLine(itemID, link, it.p)
	if vl then lines[#lines + 1] = vl end
	if it.p then
		local right = ns.Money(it.p)
		if it.s then right = right .. GREY .. string.format("  (%s/day %s)", perDay(it.s), ns.SaleWhere()) .. "|r" end
		table.insert(lines, { "Market", right })
		local c = capLine(itemID, it.p)
		if c then table.insert(lines, c) end
	end
	lines[#lines + 1] = ns.PaidLine(itemID, ns.VariantPrice(itemID, link) or (ns.LivePrice and ns.LivePrice(itemID)) or it.p)
	local best = ns.VerdictLine and ns.VerdictLine(itemID, it.p)   -- (Disenchant.lua, 2026-12-21)
	if best then table.insert(lines, best) end
	-- (the AH panel's own min, your posting rule's or what you paid when those are more: it said "at least 1s 20c, ok" of
	-- what the Post tab held at 2s 8c. 2026-12-23, the advice review)
	local fl = it.fl and (ns.Floor and ns.Floor(itemID) or it.fl)
	if fl then
		local right = ns.Money(fl)
		local live = ns.LivePrice and ns.LivePrice(itemID)
		if live then
			right = right .. GREY .. "  (AH " .. ns.Money(live) .. ")|r " .. (live >= fl and (GREEN .. "ok") or (RED .. "hold")) .. "|r"
		end
		table.insert(lines, { "Post at least", right })
	end
	if it.n and it.n > 0 then
		local right = string.format("%d sold", it.n)
		if it.st then right = right .. ", " .. pct(it.st) .. " sell-through" end
		table.insert(lines, { "You", right })
		if it.a then
			local avg = "avg " .. ns.Money(it.a)
			if it.m then avg = avg .. ", margin " .. ((it.m >= 0) and GREEN or RED) .. pct(it.m) .. "|r" end
			table.insert(lines, { " ", avg })
		end
	end
	-- how your own auctions of it ended (mailbox log / your AH addon's accounting), and what that means for posting it
	local tries, sold, expired = 0, 0, 0
	if ns.SellStats then tries, sold, expired = ns.SellStats(itemID) end
	if tries > 0 then
		local right = string.format("%d of %d sold", sold, tries) .. (expired > 0 and string.format(", %d expired", expired) or "")
		local verdict = ns.PostVerdict and ns.PostVerdict(itemID)
		if verdict == "vendor" then
			right = right .. " " .. RED .. "vendor it|r"
		elseif verdict == "slow" then
			right = right .. " " .. GREY .. "(slow)|r"
		end
		table.insert(lines, { "Your auctions", right })
	end
	local trend = ns.TrendText and ns.TrendText(itemID)
	local hist = ns.HistoryLine(itemID, trend ~= nil)   -- the 7-day low and high (Prices.lua), above the plan's trend and its advice
	if hist then table.insert(lines, hist) end
	-- (not "sell now" on what the Post tab keeps for your own climb. 2026-12-23, the advice review)
	local risen = ns.Risen and ns.Risen(itemID)
	local toVendor = best ~= nil and ns.ItemVerdict(itemID, it.p) == "vendor"
	local sell = risen and (toVendor and "a vendor pays about as much" or (ns.CraftKeep and (ns.CraftKeep(ns.PlayerName()) or {})[itemID] or 0) > 0 and "rises fall back" or "sell now, rises fall back")
	if trend then
		table.insert(lines, { "AH price", ((it.td or 0) < 0 and RED or GREEN) .. trend .. "|r" ..
			(ns.Falling(itemID) and (GREY .. ": " .. (toVendor and "a vendor pays about as much" or ns.DipWords(itemID)) .. "|r") or "") ..
			(risen and (GREY .. ((it.td or 0) < 0 and ", but up 10%+ in the last 2: " or ": ") .. sell .. "|r") or "") })
	elseif risen then
		table.insert(lines, { "AH price", GREEN .. string.format("up %d%% in 2 days", math.floor((it.rise or 0) * 100 + 0.5)) .. "|r" ..
			GREY .. ": " .. sell .. "|r" })
	end
	if it.cp and math.abs(it.cp) >= 0.5 then   -- (not "+0c each")
		local col = it.cp >= 0 and GREEN or RED
		table.insert(lines, { "Craft", col .. (it.cp >= 0 and "+" or "") .. ns.Money(it.cp) .. "|r each" .. (it.cb and (GREY .. " (" .. it.cb .. ")|r") or "") })
	end
	-- (nor "post now" on what's kept; nor what the AH price line above says already: 2026-12-23, "dipped, tends to bounce:
	-- hold a day" and "Dipped 10%+: tends to bounce, hold a day before selling" one over the other)
	local said = it.f and ((risen and it.f:find("^Up ")) or (trend and ns.Falling(itemID) and it.f:find("^Dipped")))
	if it.f and not trend and ns.Falling(itemID) and it.f:find("^Dipped") and not toVendor then
		table.insert(lines, { "AH price", GREY .. ns.DipWords(itemID) .. "|r" })
	elseif it.f and not said and not toVendor and not (sell == "rises fall back") then
		table.insert(lines, { it.f, "" })
	end
	if it.xp == 1 then
		table.insert(lines, { EXPIRES, "" })
	end
	return withDrops(lines, itemID)
end

local function OnTooltipSetItem(tooltip, data)
	if not (ns.db and ns.db.settings.tooltip) or not data then return end
	local id = data.id
	if id == nil or (issecretvalue and issecretvalue(id)) then return end
	-- (the link, for which version it is: the data's, else the tooltip's own)
	local link = data.hyperlink
	if type(link) ~= "string" and tooltip.GetItem then
		local ok, _, l = pcall(tooltip.GetItem, tooltip)
		link = ok and l or nil
	end
	if ns.SayPriceButton then ns.SayPriceButton(tooltip, id, link) end   -- (SayPrice.lua: a clicked link's window only)
	local lines = ns.TooltipLines(id, link)
	local writ = ns.WritLines and ns.WritLines(id)   -- (Writs.lua: a Craftsman's Writ only)
	if writ then
		for _, l in ipairs(lines or {}) do writ[#writ + 1] = l end
		lines = writ
	end
	if not lines or #lines == 0 then return end
	tooltip:AddLine(GOLD .. "Goldfang|r")
	for _, l in ipairs(lines) do
		if l[2] ~= "" then
			tooltip:AddDoubleLine("  " .. l[1], l[2], 0.8, 0.8, 0.8, 1, 1, 1)
		else
			tooltip:AddLine("  " .. l[1], 1, 0.82, 0)
		end
	end
	-- (the price feed, wowgold.pricefeed: Blizzard credited as the source of the data, as their API terms ask, 2.13;
	-- with an auction addon's data on too, 2026-11-26 review)
	if ns.pricesFeed then tooltip:AddLine("  AH data: Blizzard Entertainment", 0.55, 0.55, 0.52) end
end

if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
	TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, OnTooltipSetItem)
end

-- ---------------------------------------------------------------- craft check
-- On a recipe's tooltip in your profession window (2026-11-30, the owner: a crafting check on recipe tooltips): what its
-- mats cost at their price, what the result sells for (the AH's price after its 5% cut, or a vendor's if more) and the
-- difference, "Mats ~1g 20s · sells ~1g 85s · +65s each"; and "Sell the mats instead" when they'd sell for more than
-- the result. The reagents and counts are the game's (the trade skill and craft windows' own calls), read when the
-- tooltip shows; nothing when a price or a reagent can't be read. Tooltip lines only: it changes nothing.
local secret = ns.Secret
local AH_KEEP = ns.AH_KEEP   -- what the AH leaves you of a sale (its 5% cut: Core.lua)

-- what one of an item fetches when you sell it: the AH's price after the cut, or a vendor's if that's more
local function sellsFor(id)
	local p = ns.Price(id)
	local ah = (p and p > 0) and p * AH_KEEP or nil
	local v = ns.VendorPrice and ns.VendorPrice(id)
	if v and v > 0 and (not ah or v > ah) then return v end
	return ah
end

-- the lines for a recipe: result (an item id, or nil for one that makes no item, an enchant), made (how many a craft
-- makes, on average), mats ({ { id = , n = }, ... }). nil when a mat's price, or the result's, isn't known
function ns.CraftWords(result, made, mats)
	if type(mats) ~= "table" or #mats == 0 then return nil end
	local cost, matsSell = 0, 0
	for _, m in ipairs(mats) do
		local p = m.id and ns.Price(m.id)
		if not (p and p > 0 and m.n and m.n > 0) then return nil end
		cost = cost + p * m.n
		matsSell = matsSell + (sellsFor(m.id) or 0) * m.n
	end
	if not result then return { "Mats ~" .. approx(cost) .. GREY .. " (nothing to sell: it makes no item)|r" } end
	local unit = sellsFor(result)
	if not unit then return nil end
	made = (made and made > 0) and made or 1
	local value = unit * made
	local profit = value - cost
	local lines = { string.format("Mats ~%s · %s ~%s · %s%s%s|r %s", approx(cost),
		made == 1 and "sells" or string.format("%g sell for", made), approx(value), profit >= 0 and GREEN or RED,
		profit >= 0 and "+" or "-", approx(math.abs(profit)), made == 1 and "each" or "a craft") }
	if value < matsSell then
		lines[#lines + 1] = RED .. "Sell the mats instead: they're worth more than the result|r"
	end
	return lines
end

local function itemOf(link)
	if type(link) ~= "string" or secret(link) then return nil end
	return tonumber(link:match("item:(%d+)"))
end
local function call(name, ...)   -- (a call the client may not have, or may refuse: nothing)
	local f = _G[name]
	if type(f) ~= "function" then return nil end
	local ok, a, b, c, d = pcall(f, ...)
	if ok then return a, b, c, d end
end
local CALLS = {   -- the trade skill window's calls, and the craft window's (Enchanting)
	trade = { link = "GetTradeSkillItemLink", made = "GetTradeSkillNumMade", n = "GetTradeSkillNumReagents",
		info = "GetTradeSkillReagentInfo", rlink = "GetTradeSkillReagentItemLink" },
	craft = { link = "GetCraftItemLink", made = "GetCraftNumMade", n = "GetCraftNumReagents",
		info = "GetCraftReagentInfo", rlink = "GetCraftReagentItemLink" },
}

-- the lines for recipe `index` of the trade skill ("trade") or craft ("craft") window, read from the game
function ns.CraftCheck(kind, index)
	local c = CALLS[kind]
	if not c or type(index) ~= "number" or secret(index) then return nil end
	local n = call(c.n, index)
	if type(n) ~= "number" or secret(n) or n < 1 then return nil end
	local mats = {}
	for r = 1, n do
		local _, _, count = call(c.info, index, r)
		local id = itemOf((call(c.rlink, index, r)))
		if type(count) ~= "number" or secret(count) or not id then return nil end
		mats[#mats + 1] = { id = id, n = count }
	end
	local link = call(c.link, index)
	if type(link) ~= "string" or secret(link) then return nil end
	local result = itemOf(link)
	if not result and not link:find("enchant:") then return nil end   -- (neither an item nor an enchant: can't tell)
	local lo, hi = call(c.made, index)
	local made = 1
	if type(lo) == "number" and not secret(lo) and lo > 0 then
		made = (type(hi) == "number" and not secret(hi) and hi >= lo) and (lo + hi) / 2 or lo
	end
	return ns.CraftWords(result, made, mats)
end

-- the newer profession window (2026-11-30: Goldfang reads recipes through C_TradeSkillUI, so Forever may have it): a
-- recipe's tooltip goes through GameTooltip:SetRecipeResultItem(recipeID, ...), and its mats come from the recipe's
-- schematic. Nothing when the client hasn't these calls, or a reagent slot can be filled by several items (a choice)
function ns.CraftCheckRecipe(recipeID)
	local T = C_TradeSkillUI
	if type(recipeID) ~= "number" or secret(recipeID) or not (T and T.GetRecipeSchematic) then return nil end
	local ok, s = pcall(T.GetRecipeSchematic, recipeID, false)
	if not (ok and type(s) == "table") then return nil end
	local mats = {}
	for _, slot in ipairs(s.reagentSlotSchematics or {}) do
		local r = slot.reagents
		local required = slot.required ~= false and (slot.reagentType == nil or slot.reagentType == 1
			or (Enum and Enum.CraftingReagentType and slot.reagentType == Enum.CraftingReagentType.Basic))
		if required then
			if type(r) ~= "table" or #r ~= 1 or type(r[1].itemID) ~= "number" then return nil end
			local n = slot.quantityRequired
			if type(n) ~= "number" or secret(n) or n < 1 then return nil end
			mats[#mats + 1] = { id = r[1].itemID, n = n }
		end
	end
	if #mats == 0 then return nil end
	local result = type(s.outputItemID) == "number" and s.outputItemID or nil
	local lo, hi = s.quantityMin, s.quantityMax
	local made = (type(lo) == "number" and lo > 0) and ((type(hi) == "number" and hi >= lo) and (lo + hi) / 2 or lo) or 1
	local enchant = s.isEnchantingRecipe or (Enum and Enum.TradeskillRecipeType and s.recipeType == Enum.TradeskillRecipeType.Enchant)
	if not result and not enchant then return nil end
	return ns.CraftWords(result, made, mats)
end

-- (which hooks went on and which have fired: /gf check says, so a play test shows which window Forever has; 2026-11-30)
ns.craftHooks = { on = {}, fired = {} }
local function addCraftLines(tt, kind, index, reagent)
	ns.craftHooks.fired[kind] = true
	if reagent ~= nil and kind ~= "recipe" then return end   -- (a reagent's own tooltip; the newer call's 2nd is its reagents)
	if not (ns.db and ns.db.settings and ns.db.settings.tooltip ~= false) then return end
	local ok, lines
	if kind == "recipe" then ok, lines = pcall(ns.CraftCheckRecipe, index) else ok, lines = pcall(ns.CraftCheck, kind, index) end
	if not (ok and lines and tt and tt.AddLine) then return end
	for i, l in ipairs(lines) do tt:AddLine((i == 1 and (GOLD .. "Goldfang:|r ") or "  ") .. l, 0.8, 0.8, 0.8) end
	if tt.Show then tt:Show() end
end
if hooksecurefunc and GameTooltip then
	for _, h in ipairs({ { "SetTradeSkillItem", "trade" }, { "SetCraftItem", "craft" }, { "SetCraftSpell", "craft" },
		{ "SetRecipeResultItem", "recipe" } }) do
		-- (a client without the method: hooksecurefunc errors, and the pcall leaves it out)
		if pcall(hooksecurefunc, GameTooltip, h[1], function(tt, index, reagent) addCraftLines(tt, h[2], index, reagent) end) then
			ns.craftHooks.on[h[1]] = true
		end
	end
end
