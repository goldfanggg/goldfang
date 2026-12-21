-- Gold while levelling, and the Gold section (2026-11-29, the owner: "I'm a little worried we went too deep into the
-- leveling aspect. The point was to be gold focused ... levelling was a large part of reaching the gold goals, and
-- somewhat required to establish base gold to be able to use for flips or crafting materials"; then "please work on all
-- the other aspects" of the ideas: gold while levelling, a profession pick, a session planner, smarter selling, price
-- alerts). Here:
--   * what a mining or herb node is worth to you, at today's prices: on its tooltip (the world's and the minimap's), and
--     "Gather here" in the Next box with Mount money on. The arrow doesn't take you to nodes: the game doesn't tell an
--     addon whether a node is up (only your tracking's dots on the minimap show that), so the value is shown where you
--     see the node instead;
--   * your mount money: what you have, what the route's quests still pay before the mount, what's short and the
--     quickest way to close it (ns.MountProgress; the status line and Details > Gold);
--   * which gathering professions pay most where you're levelling (ns.GatherPick: the welcome and Details > Gold);
--   * price alerts: things you want (your crafting's mats, your watch list) listed well under their usual price;
--   * "Got an hour?": a plan for a session of gold-making (ns.HourPlan, /gf hour);
--   * when your auction house sells most (the companion's postHours) and posting no more than sells (AH.lua).
-- Read-only: it reads your bags, skills, money and Goldfang's data, and changes nothing.
local _, ns = ...

local GREY, WHITE, GOLD, GREEN = "|cff8d8b85", "|cffffffff", "|cffd9aa45", "|cff5fbf5f"

local plain = ns.UI.PlainShort
local function wholeGold(c)   -- "30g" from 1g up, else as plain (the status line has little room)
	c = c or 0
	return c >= 10000 and (math.floor(c / 10000) .. "g") or plain(c)
end
-- a goal's size in gold, to the nearest: "144g" (2026-12-07, the text audit: "29g 68s of 143g 70s" for a mount)
local function roundGold(c)
	c = c or 0
	return c >= 10000 and (math.floor(c / 10000 + 0.5) .. "g") or plain(c)
end
local secret = ns.Secret

-- ---------------------------------------------------------------- nodes
-- what each node yields (Classic's; wowgold.gathering_ref and advisor.NODE_YIELD): ores 2 a node, stones 0.6, gems
-- 0.04; a herb node 1.6 of its herb
local ORE, STONE, GEM = 2.0, 0.6, 0.04
local MINING = {
	["Copper Vein"] = { 2770, 2835, 774, 818, 1210 }, ["Tin Vein"] = { 2771, 2836, 1210, 1206, 1705, 1529 },
	["Silver Vein"] = { 2775, 1210, 1206, 1705 }, ["Iron Deposit"] = { 2772, 2838, 1529, 3864, 1705, 7909 },
	["Gold Vein"] = { 2776, 1529, 3864, 7909 }, ["Mithril Deposit"] = { 3858, 7912, 3864, 7909, 7910 },
	["Truesilver Deposit"] = { 7911, 7909, 7910, 12361 }, ["Small Thorium Vein"] = { 10620, 12365, 7910, 12361, 12799 },
	["Rich Thorium Vein"] = { 10620, 12365, 12361, 12799, 12800 }, ["Dark Iron Deposit"] = { 11370 },
}
local ORES = { [2770] = true, [2771] = true, [2775] = true, [2772] = true, [2776] = true, [3858] = true, [7911] = true,
	[10620] = true, [11370] = true }
local STONES = { [2835] = true, [2836] = true, [2838] = true, [7912] = true, [12365] = true }
local HERB_YIELD = 1.6
local HERBS = {
	Peacebloom = 2447, Silverleaf = 765, Earthroot = 2449, Mageroyal = 785, Briarthorn = 2450, Stranglekelp = 3820,
	Bruiseweed = 2453, ["Wild Steelbloom"] = 3355, ["Grave Moss"] = 3369, Kingsblood = 3356, Liferoot = 3357,
	Fadeleaf = 3818, Goldthorn = 3821, ["Khadgar's Whisker"] = 3358, Wintersbite = 3819, Firebloom = 4625,
	["Purple Lotus"] = 8831, ["Arthas' Tears"] = 8836, Sungrass = 8838, Blindweed = 8839, ["Ghost Mushroom"] = 8845,
	Gromsblood = 8846, ["Golden Sansam"] = 13464, Dreamfoil = 13463, ["Mountain Silversage"] = 13465,
	Plaguebloom = 13466, Icecap = 13467, ["Black Lotus"] = 13468,
}
-- the rare ones: they spawn in place of a common node, so nobody farms them (the gathering pick and the farm stops)
local RARE_NODES = { ["Silver Vein"] = true, ["Gold Vein"] = true, ["Truesilver Deposit"] = true, ["Black Lotus"] = true }
local NODES_PER_HOUR = 25   -- a gathering run's pace (wowgold.gathering_ref): the companion's nodeGph is a node x this
local STOP_SECS = 30        -- a node a little off your way: there, gather, back

-- one unit's worth on the AH where it sells (a sale a day or more), after the cut, else its vendor price (the AH's held
-- to a vendor's selling price: ns.WorthCap, Black Lotus at 50g)
local function unitWorth(id)
	return math.max(ns.AHWorth(id) or 0, (ns.VendorPrice and ns.VendorPrice(id)) or 0)
end

local function skills()
	local out = {}
	for _, p in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do out[p.name] = p.rank end
	return out
end

-- a mat you could gather yourself instead of buying it: { prof, node, need, area } for a node your Mining or Herbalism
-- reaches (in the zone you're in if it has one, else the zone with most of them around your level), { prof =
-- "Skinning", mobs = { lo, hi } } for leather, or nil (2026-12-14, the owner, Coarse Stone over his max on the AH with
-- Mining 131: "yes add that")
local LEATHER = { [2318] = { 10, 25 }, [2319] = { 20, 35 }, [4234] = { 30, 45 }, [4304] = { 40, 55 }, [8170] = { 50, 60 } }
function ns.GatherFor(item)
	local sk = skills()
	local level = UnitLevel and UnitLevel("player") or 1
	local here = ns.MyArea and ns.MyArea()
	local zl = ns.qdb and ns.qdb.zoneLevel or {}
	local best
	local function consider(prof, node)
		local row = ns.NodeRow and ns.NodeRow(node)
		local need = row and row.need or 1
		if not (sk[prof] and sk[prof] >= need) then return end
		local area, score = nil, -1
		for _, z in ipairs(row and row.zones or {}) do
			local zlv = zl[z.area]
			if z.area == here or not zlv or math.abs(zlv - level) <= 10 then
				local v = (z.area == here and 1e6 or 0) + (z.count or 0)
				if v > score then area, score = z.area, v end
			end
		end
		if not best or (area and not best.area) or (area and best.area and score > best.score) then
			best = { prof = prof, node = node, need = need, area = area, score = score }
		end
	end
	for node, ids in pairs(MINING) do
		for _, id in ipairs(ids) do if id == item then consider("Mining", node) end end
	end
	for node, id in pairs(HERBS) do if id == item then consider("Herbalism", node) end end
	local lv = LEATHER[item]
	if not best and lv and sk.Skinning and level >= lv[1] - 5 then best = { prof = "Skinning", mobs = lv } end
	return best
end
-- the same in words: "mine Tin Veins instead (Thousand Needles)", or nil. (Kept HINT_KEEP seconds an item: the
-- crafting checklist asks on each redraw, and with Details open on it in a fight that was +21% work questing in a camp,
-- 0.29.86's build's speed check)
local HINT_KEEP = 120
local hintKept, hintAt = {}, 0
local function gatherHint(item)
	local g = ns.GatherFor(item)
	if not g then return nil end
	if g.prof == "Skinning" then return string.format("skin beasts of level %d to %d instead", g.mobs[1], g.mobs[2]) end
	local zone = g.area and ns.ZoneName and ns.ZoneName(g.area)
	return string.format("%s %s instead%s", g.prof == "Mining" and "mine" or "gather",
		g.prof == "Mining" and (g.node .. "s") or g.node, (zone and zone ~= "") and (" (" .. zone .. ")") or "")
end
function ns.GatherHint(item)
	local now = GetTime and GetTime() or 0
	if now - hintAt > HINT_KEEP then hintKept, hintAt = {}, now end
	local v = hintKept[item]
	if v == nil then v = gatherHint(item) or false; hintKept[item] = v end
	return v or nil
end

-- a node's worth to you: copper a node, its profession ("Mining" or "Herbalism"), the skill it needs; nil if it isn't one
function ns.NodeValue(name)
	if type(name) ~= "string" then return nil end
	local row = ns.NodeRow(name)   -- (QuestDB.lua)
	local kind, need = row and row.kind, row and row.need
	local v = 0
	if MINING[name] then
		kind = "M"
		for _, id in ipairs(MINING[name]) do
			v = v + unitWorth(id) * (ORES[id] and ORE or STONES[id] and STONE or GEM)
		end
	elseif HERBS[name] then
		kind = "H"
		v = unitWorth(HERBS[name]) * HERB_YIELD
	elseif not row then
		return nil
	end
	if v <= 0 then   -- (no price for it: the companion's figure, from when the route was built)
		local gph = ns.qdb and ns.qdb.nodeGph and ns.qdb.nodeGph[name]
		v = gph and gph / NODES_PER_HOUR or 0
	end
	return math.floor(v + 0.5), kind == "M" and "Mining" or kind == "H" and "Herbalism" or nil, need
end

-- what your time is worth gathering while you level: the best farm's gold an hour at your level (Guide.lua's FarmFor),
-- else nil
local function timeWorth()
	local f = ns.FarmFor and ns.FarmFor(UnitLevel and UnitLevel("player") or 1)
	return f and f.gph or nil
end

-- the words for a node: "Tin Vein: ~35s a node · worth the stop", or the skill it needs; nil if it isn't one
function ns.NodeWords(name)
	local v, prof, need = ns.NodeValue(name)
	if not v then return nil end
	local have = prof and skills()[prof]
	local s = v > 0 and string.format("%s: ~%s a node", name, plain(v)) or (name .. ": no auction price for it yet")
	if not have then
		return s .. (prof and (" · with " .. prof) or "")
	elseif need and have < need then
		return s .. string.format(" · needs %s %d (you: %d)", prof, need, have)
	end
	local tw = timeWorth()
	if tw and tw > 0 then
		local cost = tw * STOP_SECS / 3600
		s = s .. (v >= cost * 2 and " · worth the stop" or v >= cost and " · worth it if it's close" or " · not worth a detour")
	end
	local move = ns.NodeMove and ns.NodeMove(name)
	if move then s = s .. " · " .. move end
	return s
end

-- what's happening to a node's main yield's price (2026-11-29, "raid prices in Gather here"): raids open and it's up on
-- its pre-raid price, a raid mat before raids open, or up 10%+ in two days (rises mostly fall back: sell soon); or nil
local function mainYield(name) return (MINING[name] and MINING[name][1]) or HERBS[name] end
function ns.NodeMove(name)
	local id = mainYield(name)
	if not id then return nil end
	local r = ns.RaidWatch and ns.RaidWatch()
	if r and r.phase then
		for _, key in ipairs({ "list", "supply" }) do
			for _, x in ipairs(r[key] or {}) do
				if x.item == id then
					if r.phase.name == "open" and (x.move or 0) >= 0.10 then
						return string.format("%s up %d%% since raids opened: sell it now", ns.ItemName and ns.ItemName(id) or "it",
							math.floor(x.move * 100 + 0.5))
					elseif r.phase.name == "before" or r.phase.name == "week" then
						return "a raid mat: keep some for when raids open"
					end
				end
			end
		end
	end
	local it = ns.data and ns.data.items and ns.data.items[id]
	if it and it.rise and it.rise >= 0.10 then
		return string.format("up %d%% in 2 days: sell soon, rises fall back", math.floor(it.rise * 100 + 0.5))
	end
	return nil
end


-- the nodes you can gather that this zone has most of, best first: { {name, value}, ... }
-- (kept for the zone, your Mining and Herbalism, the prices and NODES_FOR seconds: every node was read at each redraw
-- of the Next box, ~10% of it; 2026-12-09, the owner's saved state)
local NODES_FOR = 60
local nodesKey, nodesKept, nodesAt
function ns.NodesHere(area)
	area = area or (ns.GuideMyArea and ns.GuideMyArea())
	local out = {}
	if not area then return out end
	local sk = skills()
	local key = table.concat({ area, tostring(sk.Mining), tostring(sk.Herbalism), tostring(ns.prices), tostring(ns.data),
		tostring(ns.qdb) }, "|")
	local now = GetTime and GetTime() or 0
	if key == nodesKey and nodesAt and now - nodesAt < NODES_FOR and now >= nodesAt then
		for i, x in ipairs(nodesKept) do out[i] = x end
		return out
	end
	for name in pairs(ns.qdb and ns.qdb.nodes or {}) do
		local row = ns.NodeRow(name)
		local prof = row.kind == "M" and "Mining" or row.kind == "H" and "Herbalism" or nil
		if prof and sk[prof] and row.need and sk[prof] >= row.need then
			for _, z in ipairs(row.zones) do
				if z.area == area then
					local v = ns.NodeValue(name)
					if v and v > 0 then out[#out + 1] = { name = name, value = v } end
					break
				end
			end
		end
	end
	table.sort(out, function(a, b) return a.value > b.value end)
	nodesKey, nodesAt, nodesKept = key, now, {}
	for i, x in ipairs(out) do nodesKept[i] = x end
	return out
end

-- the Next box's "Gather here" (Mount money on): the nodes worth most here, or nil
function ns.GatherHereLine()
	if not (ns.MountMoney and ns.MountMoney()) then return nil end
	local here = ns.NodesHere()
	if #here == 0 then return nil end
	local t = {}
	for i, x in ipairs(here) do
		if i > 3 then break end
		t[#t + 1] = string.format("%s ~%s", x.name, plain(x.value))
	end
	return "Gather here: " .. table.concat(t, " · "), here
end

-- the node's line on its tooltip: the world's (mouse over a vein or herb) and the minimap's (your tracking's dots,
-- several names a line each). By the node's English name: the tooltip gives no id, so on a client in another language
-- it adds nothing (2026-11-30)
local adding = false
local function onTooltip(tt)
	if adding or not (tt and tt.NumLines and ns.qdb) then return end
	local seen, lines = {}, {}
	for i = 1, math.min(tt:NumLines() or 0, 6) do
		local fs = _G[(tt.GetName and tt:GetName() or "GameTooltip") .. "TextLeft" .. i]
		local s = fs and fs.GetText and fs:GetText()
		if type(s) == "string" and not secret(s) then
			for part in s:gmatch("[^\n]+") do
				local name = part:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("^%s+", ""):gsub("%s+$", "")
				if not seen[name] and (MINING[name] or HERBS[name]) then
					seen[name] = true
					local w = ns.NodeWords(name)
					if w then lines[#lines + 1] = w end
				end
			end
		end
	end
	if #lines == 0 then return end
	adding = true
	for _, l in ipairs(lines) do tt:AddLine("Goldfang: " .. l, 0.85, 0.67, 0.27) end
	tt:Show()
	adding = false
end
if GameTooltip and GameTooltip.HookScript then
	pcall(GameTooltip.HookScript, GameTooltip, "OnShow", onTooltip)
end
ns.NodeTooltip = onTooltip   -- (tests)

-- ---------------------------------------------------------------- your goal, now
-- the goal's figures as they stand now (2026-12-11, the cross-check: the goal showed in five places with up to three
-- numbers, gold and items in one, gold alone, from your last logout or live): the companion's, read at login, plus what
-- you've made or spent since (not for another character's goal: that's their gold); gold and the items you'd sell
-- apart. { total, gold, goods, target, pct, short } or nil. The guide box, Today, Plan and the Gold page all show this
function ns.GoalNow(g, me)
	if type(g) ~= "table" or not g.target then return nil end
	me = me or (ns.PlayerName and ns.PlayerName())
	local d = 0
	if not (g.owner and g.owner ~= me) and ns.session and ns.session.startMoney and GetMoney then
		d = (GetMoney() or 0) - ns.session.startMoney
	end
	local total = math.max(0, (g.total or 0) + d)
	local gold = math.max(0, (g.gold or g.total or 0) + d)
	return { total = total, gold = gold, goods = math.max(0, (g.total or 0) - (g.gold or g.total or 0)), target = g.target,
		pct = g.target > 0 and math.min(1, total / g.target) or 0, short = math.max(0, (g.short or 0) - d) }
end
-- "10g / 100g": your gold of the target, the way every place says it (the items beside it: ns.GoalItemsWords)
function ns.GoalWords(n)
	return string.format("%s / %s", wholeGold(n.gold), wholeGold(n.target))   -- (as the guide box's "9g/140g")
end
-- "+33g in items to sell", or nil under 10g of them
function ns.GoalItemsWords(n)
	return (n.goods or 0) >= 10000 and string.format("+%s in items to sell", roundGold(n.goods)) or nil
end

-- ---------------------------------------------------------------- mount money
-- your next mount's money: { level, target, have, toCome, short, farm, hours } or nil (both bought, or past them)
function ns.MountProgress()
	if not (ns.MountTargets and GetMoney) then return nil end
	local level = UnitLevel and UnitLevel("player") or 1
	local have = GetMoney() or 0
	-- the companion's goal for this character, when it's for the next mount: its figures (the training you'll need on
	-- the way counted in, what you hold to sell counted as yours, and what you'll have then from what you really earn),
	-- so the Gold page, the Next box and Today's goal line say the same (2026-11-29, the dry run: "22g/100g, on track"
	-- above "32g / 134g, 60g short")
	local me = ns.PlayerName and ns.PlayerName()
	local a = me and ns.data and ns.data.plan and ns.data.plan.advice and ns.data.plan.advice[me]
	local g = a and a.goal
	if g and g.goalLevel and g.target and g.total and level < g.goalLevel and not (g.owner and g.owner ~= me) then
		-- (what you've made or spent since logging in, on top: the companion's figures are from your last logout, and
		-- read once at login; 2026-12-05, the review: "Mount 22g/100g" all session while you earned 40g)
		-- (gold and the items you'd sell apart, 2026-12-09, the owner: "why is this saying I have 40g", 10g of it gold:
		-- have is both, for what's short; the numbers shown are your gold, the items beside them. kept: what your
		-- profession climbs will use, not counted. The figures: ns.GoalNow's, as everywhere the goal shows)
		local n = ns.GoalNow(g, me)
		local short = n.short
		local f = short > 0 and ns.FarmFor and ns.FarmFor(level) or nil
		return { level = g.goalLevel, target = g.target, have = n.total, gold = n.gold, goods = n.goods,
			kept = g.kept, what = g.classQuest,
			toCome = math.max(0, (g.projected or g.total) - g.total), short = short, farm = f, measured = true,
			hours = (f and f.gph and f.gph > 0) and short / f.gph or nil }
	end
	for _, m in ipairs(ns.MountTargets()) do
		if level < m.level or (m.level == 60 and have < m.gold) then
			local toCome = ns.GuideGoldToCome and ns.GuideGoldToCome(m.level == 60 and 61 or m.level) or 0
			local short = math.max(0, m.gold - have - toCome)
			local f = short > 0 and ns.FarmFor and ns.FarmFor(level) or nil
			return { level = m.level, target = m.gold, have = have, gold = have, goods = 0, toCome = toCome, short = short, farm = f, what = m.what,
				hours = (f and f.gph and f.gph > 0) and short / f.gph or nil }
		end
	end
	return nil
end

local function hoursText(h)
	if not h then return "" end
	return h >= 1 and string.format("%.1f h", h) or string.format("%d min", math.max(1, math.floor(h * 60 + 0.5)))
end

-- what's short, in words that don't read as "give up" (2026-11-29, the owner's screenshot: a level 15 was told "~264.1 h
-- of Earthroot"): today's best up to NOW_OK hours of it; past that, the farm that opens near the mount's level when it
-- pays LATER_BETTER times as much ("Easier later: from level 35, Whirlwind Stormwalker pays ~9g an hour, about 13 h of
-- it"); else today's, and that it speeds up as you level
local NOW_OK, LATER_BETTER = 40, 1.5
local function shortWords(m)
	-- (riding at 40: posting your loot, not farming. 2026-12-14, the play-through with loot posted and farm stops played:
	-- the Horde rides at 40 and the Alliance at 42 from loot alone, and an hour's farming bought riding a level sooner at
	-- best; the owner, "go with option 1": no farm stops before 60)
	if m.level ~= 60 then
		return "Post the loot that sells on the auction house instead of selling it to a vendor. That is what gets most "
			.. "players riding at 40."
	end
	local f, h = m.farm, m.hours
	if f and h and h <= NOW_OK then
		return string.format("~%s of %s at ~%s an hour", hoursText(h), f.name or "farming", plain(f.gph))
	end
	local level = UnitLevel and UnitLevel("player") or 1
	local at = m.level == 60 and 60 or math.max(level + 1, m.level - 5)
	local later = at > level and ns.FarmFor and ns.FarmFor(at) or nil
	if later and later.gph and later.gph > 0 and (not (f and f.gph) or later.gph >= f.gph * LATER_BETTER) then
		local zone = ns.ZoneName and ns.ZoneName(later.area) or ""
		return string.format("Easier later: from level %d, %s%s pays ~%s an hour, about %s of it", at, later.name or "farming",
			zone ~= "" and (" in " .. zone) or "", plain(later.gph), hoursText(m.short / later.gph))
	end
	if f and h then
		return string.format("~%s of %s at ~%s an hour; it speeds up as you level", hoursText(h), f.name or "farming", plain(f.gph))
	end
	return nil
end
ns.MountShortWords = shortWords   -- (tests)

-- the bank alt tip, while you save for riding at 40 and have no bank character of yours: { title, sub } or nil
-- (2026-12-14, the owner: "keep in mind we can also mail to a bank alt if it's set to save the AH trip", then "work on
-- the riding at 40 bank alt message": with one, Mount money's auction house stops are mailbox stops, Visit.lua)
function ns.MountBankTip(m)
	if not (m and m.level ~= 60 and not m.what and (m.short or 0) > 0) then return nil end
	local me = ns.PlayerName and ns.PlayerName()
	if (ns.IsBank and me and ns.IsBank(me)) or (ns.BankCharacter and ns.BankCharacter()) then return nil end
	return { title = "Save the trips to the auction house",
		sub = "Make one of your characters your bank alt. Goldfang then has you mail your loot to it from any mailbox, "
			.. "and the bank alt posts it." }
end

-- "38g/100g" for the status line, and its hover lines: a section (UI.TipLines) with the figures side by side and what
-- closes the gap under them (2026-12-15, the owner: "structure these tooltips better so its not just a mass of text")
function ns.MountLine()
	if not (ns.MountMoney and ns.MountMoney()) then return nil end
	local m = ns.MountProgress()
	if not m then return nil end
	local name = m.what and string.format("%s at %d", m.what, m.level)
		or (m.level >= 60 and "Epic mount at 60" or string.format("Riding at %d", m.level))
	local tip = { { head = "Mount money: " .. name, right = string.format("%d%%", math.floor(math.min(1, (m.have or 0) / m.target) * 100)) } }
	tip[#tip + 1] = { l = "Your gold", r = roundGold(m.gold or m.have) }
	if (m.goods or 0) > 0 then tip[#tip + 1] = { l = "Items to sell, all characters", r = roundGold(m.goods) } end
	tip[#tip + 1] = { l = string.format("Needed by level %d", m.level), r = roundGold(m.target) }
	if (m.toCome or 0) > 0 then
		tip[#tip + 1] = { l = m.measured and "You'll earn on the way" or "Quests on the way pay", r = "~" .. roundGold(m.toCome) }
	end
	if m.short > 0 then
		tip[#tip + 1] = { l = "Still short", r = "~" .. roundGold(m.short), warn = true }
		local w = shortWords(m)
		if w then tip[#tip + 1] = { note = w:sub(1, 1):upper() .. w:sub(2) .. (w:match("[%.!]$") and "" or ".") } end
		local bt = ns.MountBankTip(m)
		if bt then tip[#tip + 1] = { note = bt.title .. ": " .. bt.sub:sub(1, 1):lower() .. bt.sub:sub(2) } end
	else
		tip[#tip + 1] = { note = "On track: the quests to come cover the rest." }
	end
	if m.what then
		tip[#tip + 1] = { note = m.level >= 60 and string.format("The %s quest chain's gold and materials; it gives the riding.", m.what)
			or string.format("Class training only: your class quest gives the %s.", m.what) }
	end
	if (m.kept or 0) > 0 then
		tip[#tip + 1] = { note = string.format("Not counted: ~%s of materials your profession climbs will use.", roundGold(m.kept)) }
	end
	-- (and the figures: the Next box's spine draws them as a bar without working them out again, UI step 2)
	return string.format("%s/%s", wholeGold(m.gold or m.have), wholeGold(m.target)), tip, m
end
-- "10g gold + 33g in items to sell", or the gold alone
function ns.MountHaveWords(m)
	if (m.goods or 0) >= 10000 then
		return string.format("%s gold + %s in items to sell", roundGold(m.gold or m.have), roundGold(m.goods))
	end
	return roundGold(m.have)
end

-- ---------------------------------------------------------------- your own pace
-- your gold an hour on this character, from your own sessions (ns.db.sessions: money at the start and at the end, the
-- training, repairs and buys taken off, so it's the gold you really keep an hour): { gph, hours } or nil, under
-- PACE_MIN_H hours played in the last PACE_DAYS days, or nothing kept. (2026-12-15, the engagement review: players ask
-- "how long until my mount?", and Goldfang answered with how much gold they're short; hours are the honest unit.)
local PACE_DAYS, PACE_MIN_H = 14, 2
local paceAt, paceKept = -1000, nil
function ns.GoldPace()
	local now = GetTime and GetTime() or 0
	if now - paceAt < 60 then return paceKept end
	paceAt, paceKept = now, nil
	if not (ns.db and ns.db.sessions and ns.CharKey) then return nil end
	local me, since = ns.CharKey(), time() - PACE_DAYS * 86400
	local secs, net = 0, 0
	for _, s in ipairs(ns.db.sessions) do
		if type(s) == "table" and s.char == me and s.start and s.start >= since and s.startMoney then
			local stop = s.stop or s.last
			local money = s.stopMoney or s.lastMoney
			if stop and money and stop > s.start then
				secs, net = secs + (stop - s.start), net + (money - s.startMoney)
			end
		end
	end
	if secs < PACE_MIN_H * 3600 or net <= 0 then return nil end
	paceKept = { gph = net / (secs / 3600), hours = secs / 3600 }
	return paceKept
end

-- the mount you're saving for, as the Gold tab's head says it: { name, pct } or nil (Mount money off, or both bought)
local function mountName(m)
	if m.what then return string.format("%s at %d", m.what, m.level) end
	return m.level >= 60 and "Epic mount at 60" or string.format("Riding at %d", m.level)
end
function ns.MountGoalHead()
	if not (ns.MountMoney and ns.MountMoney()) then return nil end
	local m = ns.MountProgress()
	if not (m and m.target and m.target > 0) then return nil end
	return { name = string.format("%s: %s / %s", mountName(m), (m.have or 0) <= 0 and "0g" or wholeGold(m.have), wholeGold(m.target)),
		pct = math.floor(math.min(1, (m.have or 0) / m.target) * 100), m = m }
end

-- how long until you have it, in hours of your play: "About 14 hours of play at your pace." (your own gold an hour,
-- ns.GoldPace), else what closes the gap (shortWords), else that the quests cover it. One or two whole sentences.
-- (brief: without the quests' sentence, which the Gold tab puts on its row's hover: the box has two lines a row)
function ns.MountHoursWords(m, brief)
	m = m or ns.MountProgress()
	if not m then return nil end
	local need = math.max(0, (m.target or 0) - (m.have or 0))
	if need <= 0 then
		return string.format("You have the gold for it. Train it at level %d.", m.level)
	end
	local p = ns.GoldPace()
	if p and p.gph > 0 then
		local h = need / p.gph
		local hours = h >= 1.5 and string.format("about %d hours", math.floor(h + 0.5)) or
			h >= 0.75 and "about an hour" or "under an hour"
		return string.format("%s%s of play at your pace, which is %s an hour over your last %d hours on this character.",
			hours:sub(1, 1):upper(), hours:sub(2), roundGold(p.gph), math.floor(p.hours + 0.5))
	end
	if (m.short or 0) <= 0 then
		return string.format("The quests on your way to %d pay the rest.", m.level)
	end
	local quests = (not brief and (m.toCome or 0) >= 10000) and string.format("The quests on your route pay about %s of it on the way. ",
		roundGold(m.toCome)) or ""
	-- (at 60, the hours of the best farm for the rest, said whole: shortWords' is the status line's, short)
	local f = m.farm
	if m.level == 60 and f and m.hours and m.hours <= NOW_OK then
		local h = m.hours >= 1.5 and string.format("%d hours", math.floor(m.hours + 0.5)) or "an hour"
		if quests == "" then
			return string.format("About %s of farming %s at about %s an hour, after what your quests still pay.", h,
				f.name or "the best farm", plain(f.gph))
		end
		return string.format("%sThe rest is about %s of farming %s at about %s an hour.", quests, h,
			f.name or "the best farm", plain(f.gph))
	end
	local s = shortWords(m)
	if not s then return quests ~= "" and quests:sub(1, -2) or nil end
	s = s:sub(1, 1):upper() .. s:sub(2)
	return quests .. (s:match("[%.!]$") and s or (s .. "."))
end

-- ---------------------------------------------------------------- the Gold tab without the companion
-- What the guide box's Gold tab shows from the addon's own data when there's no companion (2026-12-15, the addon-only
-- review: the tab said "No gold steps right now. Details > Today has your plan." with a goal set, and Today has no plan
-- then; its hover promised mount money, what to post, flips and crafting): your mount in hours, what in your bags to
-- post, what's worth gathering here, the best gold an hour at 60, how old the prices are, and what the companion adds.
-- { {text, sub, icon, tip, onClick, warn}, ... } (Tracker.lua places them). Kept GOLD_TAB_KEEP seconds: the box redraws
-- every few seconds on the move.
local GOLD_TAB_KEEP, PRICES_OLD, PRICES_ROUGH = 10, 7 * 86400, 30 * 86400
local tabAt, tabKept = -1000, nil
function ns.GoldTabRowsReset() tabAt, paceAt = -1000, -1000 end
local ICON_BAGS, ICON_NODE, ICON_FARM, ICON_COIN, ICON_NOTE = "Interface\\Icons\\INV_Misc_Bag_08",
	"Interface\\Icons\\INV_Ore_Copper_01", "Interface\\Icons\\INV_Misc_Coin_02", "Interface\\Icons\\INV_Misc_Coin_01",
	"Interface\\Icons\\INV_Misc_Note_01"
local function openGold() if ns.ShowDetails then ns.ShowDetails("gold") end end
function ns.GoldTabRows()
	local now = GetTime and GetTime() or 0
	if tabKept and now - tabAt < GOLD_TAB_KEEP then return tabKept end
	local rows = {}
	local level = UnitLevel and UnitLevel("player") or 1
	-- your mount, in hours (its gold and bar are the tab's head: ns.MountGoalHead)
	local head = ns.MountGoalHead()
	local farmSaid = head and head.m.level == 60 and head.m.farm and not ns.GoldPace()   -- (the mount's row names it)
	if head then
		local w = ns.MountHoursWords(head.m, true)
		if w then
			local m = head.m
			rows[#rows + 1] = { text = w, icon = ICON_COIN, onClick = openGold, wrap = 3,
				tip = { mountName(m), string.format("You have %s of %s.", (m.have or 0) <= 0 and "no gold yet" or ns.MountHaveWords(m),
						roundGold(m.target)),
					(m.toCome or 0) >= 10000 and string.format("The quests on your route pay about %s more on the way.",
						roundGold(m.toCome)) or "Your route has no quest gold of note left before it.",
					ns.GoldPace() and "Your pace is the gold you kept an hour in your own play: what you earned, less training, "
						.. "repairs and buys." or "Once you've played a couple of hours, this says how many hours of your own play it is.",
					"Click: the Gold page" } }
		end
	end
	-- prices: how old the region's are, past a week (they're only replaced when Goldfang updates)
	local age = (ns.pricesSource == "snapshot" and ns.pricesAt) and (time() - ns.pricesAt) or nil
	local l = ns.LastScan and ns.LastScan()
	local scanned = l and l.t and time() - l.t <= PRICES_OLD
	if age and age > PRICES_OLD and not scanned then
		rows[#rows + 1] = { warn = true, icon = ICON_NOTE,
			text = string.format("Your prices are %d days old%s. Update Goldfang, or scan prices at an auction house.",
				math.floor(age / 86400), age > PRICES_ROUGH and ", so these figures are rough" or ""),
			tip = { "How old your prices are", "Goldfang comes with your region's auction prices from the day your version " ..
				"was built. Updating Goldfang brings new ones, and the AH panel's Scan prices reads your own realm's." } }
	end
	-- what's in your bags to post
	local bags = ns.BagsForAHText and ns.BagsForAHText(2)
	if bags then
		rows[#rows + 1] = { text = "Post on the auction house: " .. bags, icon = ICON_BAGS, onClick = openGold,
			tip = { "Worth posting", "These sell on the auction house for clearly more than a vendor pays, and nothing of yours " ..
				"needs them. Mail them to your bank character, or post them at the next auction house.", "Click: the Gold page" } }
	end
	-- what's worth gathering here (Mount money on, a gathering profession)
	local gh = ns.GatherHereLine and ns.GatherHereLine()
	if gh then
		rows[#rows + 1] = { text = gh, icon = ICON_NODE, tip = { "Gather here", "The nodes in this zone worth most to you at " ..
			"today's prices. Mouse over a node for its worth." } }
	end
	-- the best gold an hour: at 60, or with the guide off (before 60 the guide's quests pay best: 2026-12-14)
	if (level >= 60 or not (ns.GuideOn and ns.GuideOn())) and not farmSaid then
		local okP, p = pcall(ns.HourPlan, 60)
		for _, s in ipairs(okP and p and p.steps or {}) do
			if s.gph then
				rows[#rows + 1] = { text = string.format("%s, about %s an hour", s.title, plain(s.gph)), icon = ICON_FARM,
					onClick = openGold, tip = { s.title, (s.sub ~= "" and s.sub) or "The best gold an hour for your level.",
						"Click: the Gold page's plan for an hour" } }
				break
			end
		end
	end
	if #rows == 0 or (#rows == 1 and rows[1].warn) then
		rows[#rows + 1] = { text = ns.HourEmptyText and ns.HourEmptyText() or "Questing pays best at your level.", onClick = openGold,
			wrap = 3, tip = { "Gold", "Click: the Gold page" } }
	end
	-- what the companion adds, one quiet line (hidden with the link window's "Don't show this again")
	if ns.CompanionPromptOn and ns.CompanionPromptOn() and ns.CompanionLink then
		rows[#rows + 1] = { text = "The companion adds your realm's prices, crafting picks and flips, fresh after each play session.",
			quiet = true, onClick = ns.CompanionLink, tip = { "The Goldfang companion", "A Windows app. Click for the link." } }
	end
	tabAt, tabKept = now, rows
	return rows
end

-- ---------------------------------------------------------------- which gathering professions pay
-- Mining, Herbalism and Skinning ranked by what they'd earn an hour of gathering in the levels ahead (LOOK_AHEAD) at
-- today's prices: { {name, gph, what}, ... } best first; nil without the data
local LOOK_AHEAD = 15
local function nodeLevel(skill) return math.floor(skill / 5 + 10) end   -- (wowgold.gamedata.node_level)
-- skinning a beast of a level: Classic's skill for it
local function skinSkill(level)
	if level <= 10 then return 1 elseif level <= 20 then return (level - 10) * 10 end
	return level * 5
end
local ROUTE_GOLD = { Mining = 100, Skinning = 65, Herbalism = 25 }   -- (g to 60 gathered along the route: GatherPick)
function ns.GatherPick(level)
	if not (ns.qdb and ns.qdb.nodes) then return nil end
	level = level or (UnitLevel and UnitLevel("player") or 1)
	local best = { Mining = { 0 }, Herbalism = { 0 } }
	for name in pairs(ns.qdb.nodes) do
		local row = ns.NodeRow(name)
		local prof = row.kind == "M" and "Mining" or row.kind == "H" and "Herbalism" or nil
		local nl = row.need and nodeLevel(row.need)
		-- (the nodes of the zones you'll level in: from about your level to LOOK_AHEAD past it; rare ones aren't counted)
		if prof and nl >= level - 5 and nl <= level + LOOK_AHEAD and not RARE_NODES[name] then
			local v = ns.NodeValue(name) or 0
			if v * NODES_PER_HOUR > best[prof][1] then best[prof] = { v * NODES_PER_HOUR, name } end
		end
	end
	-- skinning: the most a beast farm's skins pay an hour at the levels ahead (Quests.lua's farms)
	local side = ns.Side() or "H"
	local per = ns.qdb.farms and ns.qdb.farms[side]
	local skin = { 0 }
	for lv = level, math.min(60, level + LOOK_AHEAD) do
		for entry in ((per and per[lv]) or ""):gmatch("[^|]+") do
			local name, s = entry:match("^%d+@([^@]*)@%d+@(%d+)@")
			if s and tonumber(s) > skin[1] then skin = { tonumber(s), name, lv } end
		end
	end
	local out = {}
	for _, p in ipairs({ "Mining", "Herbalism" }) do
		if best[p][1] > 0 then out[#out + 1] = { name = p, gph = math.floor(best[p][1]), what = best[p][2] } end
	end
	if skin[1] > 0 then out[#out + 1] = { name = "Skinning", gph = skin[1], what = skin[2] } end
	-- in the order they paid gathered along the route, not by an hour's farming at the best node (2026-12-14, the
	-- play-through with gathering, eight races to 60 with loot posted: Mining ~100g, Skinning ~65g, Herbalism ~25g, each
	-- for about an hour more to 60; Mining from level 1 the one that had the Alliance riding at 40, not 42)
	table.sort(out, function(a, b)
		local ga, gb = ROUTE_GOLD[a.name] or 0, ROUTE_GOLD[b.name] or 0
		if ga ~= gb then return ga > gb end
		return a.gph > b.gph
	end)
	return #out > 0 and out or nil
end

-- the advice in words: "For gold while you level: Mining (~4g an hour of Tin Vein) and Skinning (...)", or nil
function ns.GatherPickText(level)
	local pick = ns.GatherPick(level)
	if not pick then return nil end
	local t = {}
	for i, p in ipairs(pick) do
		if i > 2 then break end
		t[#t + 1] = string.format("%s (~%s an hour%s)", p.name, plain(p.gph), p.what and (" of " .. p.what) or "")
	end
	local names = {}
	for i, p in ipairs(pick) do if i <= 2 then names[#names + 1] = p.name end end
	local paid = {}
	for _, n in ipairs(names) do
		if ROUTE_GOLD[n] then paid[#paid + 1] = string.format("about %dg", ROUTE_GOLD[n]) end
	end
	local riding = (ns.Side and ns.Side() == "A" and pick[1].name == "Mining" and (level or 1) < 40)
		and " For the Alliance, Mining from level 1 is what gets you riding at 40." or ""
	return "For gold while you level: " .. table.concat(t, " and ") .. "." ..
		(#paid > 0 and string.format(" Gathered along your route, %s paid %s by 60 in our play-throughs.",
			#paid > 1 and "they" or "it", table.concat(paid, " and ")) or "") ..
		riding .. string.format(" Learn %s early, so your skill keeps up.", #names > 1 and "them" or "it")
end

-- ---------------------------------------------------------------- price alerts
-- the things you want (your crafting's next mats, your watch list) listed now at ALERT_UNDER of their usual price or
-- less: { {item, now, usual, why}, ... } biggest saving first. From the companion's prices while they're fresh
-- (ALERT_FRESH_H), and your own AH scans when newer.
local ALERT_UNDER, ALERT_FRESH_H = 0.80, 3
function ns.Watched()
	ns.db.settings.watch = ns.db.settings.watch or {}
	return ns.db.settings.watch
end
-- an item from what you typed or shift-clicked: a link, an id, or a name the game knows (it's seen it this session)
function ns.ItemFromText(text)
	text = strtrim and strtrim(text or "") or (text or "")
	local id = tonumber(text:match("item:(%d+)")) or tonumber(text:match("^(%d+)$"))
	if not id and text ~= "" then
		local get = C_Item and C_Item.GetItemInfo
		local link = get and select(2, get(text))
		id = type(link) == "string" and tonumber(link:match("item:(%d+)")) or nil
	end
	return id
end

-- watch one: asked for in a box (Details > Gold's "Watch an item"), a name or a shift-clicked item
function ns.WatchAsk()
	if not ns.Prompt then return end
	ns.Prompt("Item to watch (type its name, or shift-click it in your bags or chat):", "", function(t)
		local id = ns.ItemFromText(t)
		if not id then
			if ns.Print then ns.Print("Goldfang doesn't know that item yet: shift-click it in your bags or a chat link.") end
			return
		end
		if not ns.Watched()[id] then ns.WatchToggle(id) end
		if ns.Print then ns.Print(((ns.ItemName and ns.ItemName(id)) or ("item " .. id)) .. ": watching its price.") end
		if ns.RefreshDetails then ns.RefreshDetails() end
	end)
end

function ns.WatchToggle(item)
	if not (ns.db and item) then return nil end
	local w = ns.Watched()
	w[item] = (not w[item]) or nil
	return w[item] == true
end
local function wanted()
	local out = {}
	if ns.db then for id in pairs(ns.Watched()) do out[id] = "on your watch list" end end
	local me = ns.PlayerName and ns.PlayerName()
	local ok, buys = pcall(function() return ns.CraftBuys and ns.CraftBuys(me) end)
	for _, b in ipairs(ok and buys or {}) do out[b.item] = out[b.item] or "your crafting needs it" end
	return out
end
function ns.PriceAlerts()
	local out = {}
	local fresh = ns.data and ns.data.generated and time() - ns.data.generated < ALERT_FRESH_H * 3600
	for id, why in pairs(wanted()) do
		local p = ns.PriceInfo and ns.PriceInfo(id)
		local usual = p and (p.realm or p.price) or (ns.Price and ns.Price(id))
		local now = fresh and p and p.min or nil
		local live, at = nil, nil
		if ns.Live then live, at = ns.Live(id) end
		if live and at and time() - at < ALERT_FRESH_H * 3600 and (not ns.data or not ns.data.generated or at > ns.data.generated) then
			now = live
		end
		if now and usual and usual > 0 and now <= usual * ALERT_UNDER then
			out[#out + 1] = { item = id, now = now, usual = usual, why = why }
		end
	end
	table.sort(out, function(a, b) return (a.now / a.usual) < (b.now / b.usual) end)
	return out
end


-- ---------------------------------------------------------------- undercut
-- your auctions someone has listed under, from away from the AH (2026-11-30, the owner: "do all of them", the undercut
-- alerts): your listings as the AH last showed them (Auctions.lua: per character, a unit price each) against the
-- cheapest seen since you posted: your own price scans (ns.Live) or the companion's hourly snapshot of your AH
-- (Prices.lua's "cheapest", ns.pricesAt). Only where reposting 1c under would still be at or over your floor (the AH's
-- Cancel tab's rule), so it never says to sell cheap. { {item, n, mine, cheapest, by, at}, ... } most undercut first
-- (an owned auction's buyout is per item, a stack's too: 2026-12-05, checked against the owner's saved auctions, 38 Ruined
-- Leather Scraps at 12c and 37 of item 3241 at 497c, each house's market 13-32c and 267-527c an item)
function ns.Undercuts()
	if not (ns.db and ns.db.auctions and ns.CharKey) then return {} end
	local now, mine = time(), {}
	for _, a in pairs(ns.db.auctions[ns.CharKey()] or {}) do
		if type(a) == "table" and a.status == "active" and (not a.expires or a.expires > now) and a.item
			and type(a.buyout) == "number" and a.buyout > 0 then
			local m = mine[a.item]
			if not m then m = { item = a.item, n = 0, mine = a.buyout, posted = a.posted or a.t or 0 }; mine[a.item] = m end
			m.n = m.n + 1
			m.mine = math.min(m.mine, a.buyout)
			m.posted = math.max(m.posted, a.posted or a.t or 0)   -- (seen after the newest of them)
		end
	end
	local out = {}
	for item, m in pairs(mine) do
		local low, at
		local lp, lat = nil, nil
		if ns.Live then lp, lat = ns.Live(item) end
		if lp and lat and lat > m.posted then low, at = lp, lat end
		local pi = ns.PriceInfo and ns.PriceInfo(item)
		if pi and pi.min and ns.pricesAt and ns.pricesAt > m.posted and (not at or ns.pricesAt > at) then
			low, at = pi.min, ns.pricesAt
		end
		local floor = ns.Floor and ns.Floor(item)
		if low and low < m.mine and not (floor and low - 1 < floor) then
			out[#out + 1] = { item = item, n = m.n, mine = m.mine, cheapest = low, by = m.mine - low, at = at }
		end
	end
	table.sort(out, function(x, y) return x.by * x.n > y.by * y.n end)
	return out
end

function ns.UndercutText(max)
	local u = ns.Undercuts()
	if #u == 0 then return nil end
	local bits = {}
	for i = 1, math.min(#u, max or 3) do
		bits[#bits + 1] = string.format("%s by %s", (ns.ItemName and ns.ItemName(u[i].item)) or ("item " .. u[i].item), plain(u[i].by))
	end
	local n = 0
	for _, x in ipairs(u) do n = n + x.n end
	return string.format("%d of your auctions %s undercut: %s%s", n, n == 1 and "is" or "are", table.concat(bits, ", "),
		#u > (max or 3) and string.format(" +%d more", #u - (max or 3)) or ""), u
end

local function sayUndercuts()
	if not (ns.db and ns.Print) or ns.db.settings.undercutAlerts == false then return end
	local s = ns.UndercutText(3)
	if s then ns.Print(s .. ". At the AH, the Cancel tab cancels them so you can repost.") end
end
ns.SayUndercuts = sayUndercuts   -- (tests)

-- said once a day per item, a few seconds after you log in
local function sayAlerts()
	if not ns.db then return end
	ns.db.alertSaid = ns.db.alertSaid or {}
	local day = date and date("%Y-%m-%d") or "?"
	for _, a in ipairs(ns.PriceAlerts()) do
		if ns.db.alertSaid[a.item] ~= day then
			ns.db.alertSaid[a.item] = day
			if ns.Print then
				ns.Print(string.format("cheap now: %s at %s (usually %s; %s). The AH's Buy tab has your crafting's.",
					(ns.ItemName and ns.ItemName(a.item)) or ("item " .. a.item), plain(a.now), plain(a.usual), a.why))
			end
		end
	end
end
do
	local f = CreateFrame("Frame")
	pcall(f.RegisterEvent, f, "PLAYER_ENTERING_WORLD")
	f:SetScript("OnEvent", function(_, _, isLogin, isReload)
		if (isLogin or isReload) and C_Timer and C_Timer.After then
			C_Timer.After(8, function() pcall(sayAlerts); pcall(sayUndercuts) end)
		end
	end)
end
ns.SayPriceAlerts = sayAlerts   -- (tests)

-- ---------------------------------------------------------------- when your auction house sells
-- the hours of the day (yours) your auction house sells most, from the companion (plan.postHours: {from, to, share}),
-- as words, or nil
function ns.PostHoursText()
	local h = ns.data and ns.data.plan and ns.data.plan.postHours
	if not (h and h.from and h.to) then return nil end
	return string.format("Most sales here between %02d:00 and %02d:00 (%d%% of a day's)", h.from, h.to % 24,
		math.floor((h.share or 0) * 100 + 0.5))
end

-- how many of an item to post now: about what sells in an auction's time (its sold a day x the hours / 24, at least
-- one); the rest waits for those to sell. nil: no cap (no sales figure, or it sells plenty)
function ns.PostCap(item)
	local it = ns.data and ns.data.items and ns.data.items[item]
	local spd = it and it.s
	if not spd then
		local p = ns.PriceInfo and ns.PriceInfo(item)
		spd = p and p.spd
	end
	if not spd or spd <= 0 then return nil end
	local dep = ns.data and ns.data.plan and ns.data.plan.deposit
	local hours = ({ 12, 24, 48 })[(dep and dep.duration) or 2] or 24
	return math.max(1, math.ceil(spd * hours / 24)), spd
end

-- ---------------------------------------------------------------- got an hour?
-- a session of gold-making that fits `mins` minutes (default 60): first what's quick and pays now (posting what's in
-- your bags, the flips that fit your gold, the crafts your plan makes), then the rest of the time on the best gold an
-- hour there is for you (the companion's ranked ways, the best farm or gathering at your level). { steps = { {title, sub,
-- mins, gold} }, total, mins }
local POST_MINS, FLIP_MINS, CRAFT_MINS, SCAN_MINS, SCAN_OLD = 5, 10, 10, 3, 2 * 86400
local SUSTAINED = { mine = true, level = true }   -- the companion's ways (wowgold.advisor) that fill an hour
function ns.HourPlan(mins)
	mins = math.max(15, math.min(240, tonumber(mins) or 60))
	local left, steps, total = mins, {}, 0
	local function add(title, sub, m, gold, extra)
		m = math.min(m, left)
		if m <= 0 then return end
		left = left - m
		total = total + (gold or 0)
		local s = { title = title, sub = sub, mins = m, gold = gold }
		for k, v in pairs(extra or {}) do s[k] = v end
		steps[#steps + 1] = s
	end
	local list, value = {}, 0
	if ns.BagsForAH then list, value = ns.BagsForAH() end
	local cash = math.max(0, (GetMoney and GetMoney() or 0) - (ns.Reserve and ns.Reserve() or 0))
	local flipN, flipProfit = 0, 0
	if ns.FlipSummary then
		local n, profit = ns.FlipSummary(cash)
		if n and n > 0 and profit > 0 then flipN, flipProfit = n, profit end
	end
	local craftN, craftProfit = 0, 0
	if ns.BuildPlan then
		local ok, p = pcall(ns.BuildPlan, cash, ns.PlayerName(), function(i) return (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(i, true, false, true, true)) or 0 end)
		for _, e in ipairs(ok and p and p.crafts or {}) do
			if e.n and e.n > 0 and (e.c.profit or 0) > 0 then craftN, craftProfit = craftN + e.n, craftProfit + e.n * e.c.profit end
		end
	end
	-- (no companion: your own auction house's prices first, when your last scan is over SCAN_OLD old or there's none;
	-- the release's snapshot meanwhile. 2026-12-13: only when the hour has an auction house step, as the scan is for
	-- that: a new character with nothing to sell was sent to an auction house it can't reach yet, its hour "about 0c".
	-- 2026-12-14, the owner: "fix 2": posting, flips and crafts all use those prices, so any of them brings the scan)
	if (value > 0 or flipN > 0 or craftN > 0) and not (ns.HasCompanion and ns.HasCompanion()) then
		local l = ns.LastScan and ns.LastScan()
		if not (l and l.t and time() - l.t <= SCAN_OLD) then
			add("Scan prices at the auction house", "the AH panel's Scan prices: your realm's own prices for what you buy and sell",
				SCAN_MINS, 0, { where = "ah" })
		end
	end
	if value > 0 then
		local sell = 0
		for _, x in ipairs(list) do sell = sell + x.value * ((ns.SellRate and ns.SellRate(x.item)) or 0.6) end
		add("Post what's in your bags on the AH", (ns.BagsForAHText and ns.BagsForAHText()) or "", POST_MINS, math.floor(sell),
			{ where = "ah" })
	end
	if flipN > 0 then
		add(string.format("Work %d flip%s", flipN, flipN == 1 and "" or "s"), "AH panel > Flip: buy under the usual price, relist",
			FLIP_MINS, math.floor(flipProfit), { where = "flips" })
	end
	if craftN > 0 then
		add(string.format("Make %d craft%s and post them", craftN, craftN == 1 and "" or "s"), "Details > Professions > Crafting: what and with what",
			CRAFT_MINS, math.floor(craftProfit), { where = "crafting" })
	end
	-- the rest: the best gold an hour you have
	local level = UnitLevel and UnitLevel("player") or 1
	local cands = {}
	local a = ns.data and ns.data.plan and ns.data.plan.advice and ns.data.plan.advice[ns.PlayerName and ns.PlayerName() or "?"]
	for _, o in ipairs(a and a.options or {}) do
		-- (ways that last an hour: mining, levelling. Not a one-off: flips are the step above, selling stock, training)
		if SUSTAINED[o.key] and o.gph and o.gph > 0 and o.verdict ~= "not yet" and (o.capital or 0) <= cash then
			cands[#cands + 1] = { title = o.title, gph = o.gph, sub = (o.why or ""):match("^(.-%.)%s") or o.why }
		end
	end
	local f = ns.FarmFor and ns.FarmFor(level)
	if f and f.gph and f.gph > 0 then
		local zone = ns.ZoneName and ns.ZoneName(f.area) or ""
		local verb = f.kind == "M" and "Mine " or f.kind == "H" and "Gather " or "Farm "
		cands[#cands + 1] = { title = verb .. (f.name or "") .. (zone ~= "" and (" in " .. zone) or ""), gph = f.gph,
			sub = f.kind == "mob" and (f.skin and "kill and skin them" or "kill them for their drops") or "a gathering run" }
	end
	-- (a rogue's pickpocket lap at 58+, while this hour's entries there last: Pickpocket.lua)
	local pp = ns.PickpocketHour and ns.PickpocketHour()
	if pp then cands[#cands + 1] = pp end
	table.sort(cands, function(x, y) return x.gph > y.gph end)
	local best = cands[1]
	if best and left > 0 then
		local m = math.min(left, best.maxMins or left)
		add(best.title, best.sub or "", m, math.floor(best.gph * m / 60), { gph = best.gph })
		-- (a way with only so many minutes, the pickpocket lap's entries: the next best fills the rest)
		if left > 0 and cands[2] then
			add(cands[2].title, cands[2].sub or "", left, math.floor(cands[2].gph * left / 60), { gph = cands[2].gph })
			return { steps = steps, total = total, mins = mins, others = { cands[3], cands[4] } }
		end
	end
	return { steps = steps, total = total, mins = mins, others = { cands[2], cands[3] } }
end

-- what an empty hour plan says (a new character: nothing to sell, no farm or gathering that pays at its level yet): what
-- does pay now, and when the plan fills in, in whole sentences (2026-12-13, the addon-only review: "Nothing to plan for
-- your level yet" under "1 hour: about 0c" said neither)
function ns.HourEmptyText()
	local level = UnitLevel and UnitLevel("player") or 1
	local m = ns.MountProgress and ns.MountProgress()
	local quests = (m and (m.toCome or 0) >= 10000) and string.format(" The quests on your route pay about %s on the way to level %d.",
		roundGold(m.toCome), m.level) or ""
	return string.format("At level %d, questing pays best: %s.%s As you level, this plan adds the farms and gathering that " ..
		"pay, and anything in your bags worth posting on the auction house.", level,
		ns.HasGuide and "follow the guide box, and sell your loot to a vendor when your bags fill" or
		"pick up the quests around you, and sell your loot to a vendor when your bags fill", quests)
end

-- /gf hour [minutes]: the plan in chat
function ns.HourPrint(mins)
	local p = ns.HourPlan(mins)
	if not ns.Print then return end
	if #p.steps == 0 then
		ns.Print("Got an hour? " .. ns.HourEmptyText())
		return
	end
	ns.Print(string.format("Got %d minutes? About %s:", p.mins, plain(p.total)))
	for i, s in ipairs(p.steps) do
		ns.Print(string.format("  %d. %s (%d min, ~%s)%s", i, s.title, s.mins, plain(s.gold or 0),
			(s.sub and s.sub ~= "") and (": " .. s.sub) or ""))
	end
end

-- ---------------------------------------------------------------- did the hour pay?
-- (2026-12-15, the engagement review's first idea: the store and the creator test promise a check the game didn't show)
-- Start this plan, on the Gold page, keeps the plan's figure and counts what you make while it runs: coin out in the
-- world, loot at what it sells for (as the session's, ns.LootEarned) and the AH sales your mailbox brings in. When its
-- time is up, you click Done or you log out, a card says what the plan said against what you made, and keeps a record.
-- Posting, flips and crafts pay as they sell, so the figure to beat is the steps that pay by the hour (farming,
-- gathering). GoldfangDB.hourRun = { c, t, mins, est, later, coin }; hourRuns = { {t, c, mins, secs, est, made, paid} }
local HOUR_RUNS, HOUR_PAID, HOUR_SHORT = 30, 0.9, 300
local HOUR_ICON = "Interface\\Icons\\INV_Misc_PocketWatch_01"
function ns.HourRun()
	local r = ns.db and ns.db.hourRun
	if type(r) == "table" and ns.CharKey and r.c == ns.CharKey() then return r end
	return nil
end
function ns.HourStart(mins)
	if not (ns.db and ns.CharKey) then return nil end
	local p = ns.HourPlan(mins)
	local est, later = 0, 0
	for _, s in ipairs(p.steps) do
		if s.gph then est = est + (s.gold or 0) else later = later + (s.gold or 0) end
	end
	ns.db.hourRun = { c = ns.CharKey(), t = time(), mins = p.mins, est = est, later = later, coin = 0 }
	if ns.Print then
		ns.Print(string.format("the clock is running: %d minutes. Goldfang counts what you make, and when the time's up it " ..
			"shows whether the plan paid.", p.mins))
	end
	return ns.db.hourRun
end
-- money out in the world while it runs (Activity.lua's ns.OnFieldMoney: not the AH, mail, bank, trades or a vendor)
function ns.HourCoin(delta)
	local r = ns.HourRun()
	if r and type(delta) == "number" and delta > 0 and time() <= r.t + r.mins * 60 then r.coin = (r.coin or 0) + delta end
end
-- what a run has made by `stop` (now if nil): { coin, loot, sales, posted, made, secs }
function ns.HourMade(r, stop)
	stop = math.min(stop or time(), r.t + r.mins * 60)
	local loot = math.floor(ns.LootEarned and ns.LootEarned(r.c, r.t, stop) or 0)
	local sales = 0
	for _, o in ipairs(ns.db.outcomes or {}) do
		if type(o) == "table" and o.r == "sold" and o.c == r.c and (o.t or 0) >= r.t and (o.t or 0) <= stop then
			sales = sales + (o.m or 0)
		end
	end
	local posted = 0
	for _, a in pairs(ns.db.auctions and ns.db.auctions[r.c] or {}) do
		if type(a) == "table" and (a.posted or 0) >= r.t and (a.posted or 0) <= stop then posted = posted + 1 end
	end
	local coin = math.floor(r.coin or 0)
	return { coin = coin, loot = loot, sales = sales, posted = posted, made = coin + loot + sales, secs = math.max(0, stop - r.t) }
end
local function spanWords(mins)
	return mins >= 60 and mins % 60 == 0 and (mins == 60 and "hour" or ((mins / 60) .. " hours")) or (mins .. " minutes")
end
-- the record: "7 of your last 9 plans paid", or nil before the second
function ns.HourRecord()
	local runs = ns.db and ns.db.hourRuns or {}
	if #runs < 2 then return nil end
	local paid = 0
	for _, x in ipairs(runs) do if x.paid then paid = paid + 1 end end
	return string.format("%d of your last %d plans paid.", paid, #runs)
end
-- the card's words for a finished run: title, lines, the line to copy
function ns.HourWords(x)
	local span = spanWords(x.mins)
	local title = x.paid and string.format("Your %s paid", span) or string.format("Your %s came in under the plan", span)
	local made = {}
	if x.coin > 0 then made[#made + 1] = plain(x.coin) .. " in coin" end
	if x.loot > 0 then made[#made + 1] = plain(x.loot) .. " in loot" end
	if x.sales > 0 then made[#made + 1] = plain(x.sales) .. " in auction sales" end
	local how = #made > 0 and (": " .. table.concat(made, ", ", 1, math.max(1, #made - 1)) ..
		(#made > 1 and (" and " .. made[#made]) or "")) or ""
	local took = ns.HoursMinutes and ns.HoursMinutes(x.secs) or (math.floor(x.secs / 60) .. " m")
	local lines = {}
	lines[#lines + 1] = x.est > 0 and string.format("The plan said about %s out in the world. You made %s in %s%s.", plain(x.est),
		plain(x.made), took, how) or string.format("You made %s in %s%s.", plain(x.made), took, how)
	if x.posted > 0 then
		lines[#lines + 1] = (x.posted == 1 and "You posted 1 auction, which pays as it sells." or
			string.format("You posted %d auctions, which pay as they sell.", x.posted)) ..
			((x.later or 0) > 0 and string.format(" The plan put its posting, flips and crafts at about %s.", plain(x.later)) or "")
	elseif (x.later or 0) > 0 then
		lines[#lines + 1] = string.format("Posting, flips and crafts in the plan would add about %s as they sell.", plain(x.later))
	end
	local rec = ns.HourRecord()
	if rec then lines[#lines + 1] = rec end
	local line = x.est > 0 and string.format("My %s with Goldfang: the plan said %s, I made %s in %s. goldfang.gg", span,
		plain(x.est), plain(x.made), took) or string.format("My %s with Goldfang: I made %s in %s. goldfang.gg", span, plain(x.made), took)
	return title, lines, line
end
-- finish the run (time up, Done, or logout: `quiet` keeps the card for the next login). A run under HOUR_SHORT
-- seconds is stopped, not counted
function ns.HourFinish(quiet, stop)
	local r = ns.HourRun()
	if not r then return nil end
	ns.db.hourRun = nil
	local m = ns.HourMade(r, stop)
	if m.secs < HOUR_SHORT then
		if ns.Print and not quiet then ns.Print("the timed plan stopped before it really began, so it isn't counted.") end
		return nil
	end
	local paid = r.est > 0 and m.made >= r.est * HOUR_PAID or (r.est <= 0 and (m.made > 0 or m.posted > 0))
	local x = { t = r.t, c = r.c, mins = r.mins, secs = m.secs, est = r.est, later = r.later, made = m.made, paid = paid,
		coin = m.coin, loot = m.loot, sales = m.sales, posted = m.posted }
	ns.db.hourRuns = ns.db.hourRuns or {}
	table.insert(ns.db.hourRuns, { t = x.t, c = x.c, mins = x.mins, secs = x.secs, est = x.est, made = x.made, paid = paid or nil })
	while #ns.db.hourRuns > HOUR_RUNS do table.remove(ns.db.hourRuns, 1) end
	if quiet then
		ns.db.hourShow = x
	else
		ns.HourShow(x)
	end
	if ns.BountyCheck then pcall(ns.BountyCheck) end
	return x
end
function ns.HourShow(x)
	local title, lines, line = ns.HourWords(x)
	if ns.Print then ns.Print(title .. ". " .. lines[1]) end
	if ns.FunCard then ns.FunCard(title, lines, HOUR_ICON, line, true) end
end
-- time up: Fun.lua's OnUpdate asks, looked at every HOUR_LOOK seconds; at login, a run left from before is finished then
local HOUR_LOOK, hourLooked = 2, -1000
function ns.HourTick()
	local now = GetTime and GetTime() or 0
	if now - hourLooked < HOUR_LOOK then return end
	hourLooked = now
	local r = ns.db and ns.db.hourRun
	if type(r) == "table" and time() >= (r.t or 0) + (r.mins or 60) * 60 and ns.HourRun() then ns.HourFinish() end
end
do
	local f = CreateFrame("Frame")
	pcall(f.RegisterEvent, f, "PLAYER_LOGOUT")
	pcall(f.RegisterEvent, f, "PLAYER_ENTERING_WORLD")
	f:SetScript("OnEvent", function(_, event, isLogin)
		if not ns.db then return end
		if event == "PLAYER_LOGOUT" then
			if ns.HourRun() then pcall(ns.HourFinish, true) end
			return
		end
		if isLogin and C_Timer and C_Timer.After then
			C_Timer.After(8, function()
				local r = ns.HourRun()
				-- (a run the game closed on without a logout: what it made in its time, as far as the log has it)
				if r and time() >= r.t + r.mins * 60 then pcall(ns.HourFinish) end
				local x = ns.db.hourShow
				if type(x) == "table" and ns.CharKey and x.c == ns.CharKey() then
					ns.db.hourShow = nil
					pcall(ns.HourShow, x)
				end
			end)
		end
	end)
end
-- the guide box's Gold tab row while a timed plan runs (Tracker.lua): kept HOUR_BOX_KEEP seconds, the box redraws often
local HOUR_BOX_KEEP, hourBoxAt, hourBoxKept = 5, -1000, nil
function ns.HourBoxRow()
	local r = ns.HourRun()
	if not r then return nil end
	local t = GetTime and GetTime() or 0
	if hourBoxKept and hourBoxKept.r == r and t - hourBoxAt < HOUR_BOX_KEEP then return hourBoxKept end
	local m = ns.HourMade(r)
	local left = math.max(0, math.ceil((r.t + r.mins * 60 - time()) / 60))
	hourBoxAt = t
	hourBoxKept = { r = r, icon = HOUR_ICON, text = string.format("Timed plan: %s so far, %d min left", plain(m.made), left),
		tip = { "Your timed gold plan", r.est > 0 and string.format("The plan said about %s out in the world.", plain(r.est)) or nil,
			"Coin, loot and auction sales count. When the time's up, a card shows whether the plan paid.",
			"Click: the Gold page, to finish early" },
		onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end }
	return hourBoxKept
end

-- ---------------------------------------------------------------- the raid lockout's best day
-- a weekly reason to log in (2026-12-15, the engagement review's "weekly ritual for raid night", the owner: "build the
-- measured version"): on the day of the raid lockout an item has sold best, measured across your region's auction
-- houses over whole lockouts (wowgold.pricefeed.lockout: sent only when two or more agree), the guide box's Gold tab
-- says which of yours to post today. The companion's plan.lockout, else the release's (ns.lockoutShipped). Nothing
-- until the data says so: no guess about which day it is.
local DAY_NAMES = { [0] = "Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays" }
local LOCKOUT_ICON = "Interface\\Icons\\INV_Potion_97"
local LOCKOUT_KEEP = 30
-- { resetDay, weeks, items = { [item] = { best, lift, weeks } } } or nil
function ns.Lockout()
	local lo = ns.data and ns.data.plan and ns.data.plan.lockout
	if type(lo) == "table" and type(lo.items) == "table" then return lo end
	local s = ns.lockoutShipped
	if type(s) ~= "table" or type(s.i) ~= "table" then return nil end
	local items = {}
	for id, v in pairs(s.i) do items[id] = { best = v[1], lift = v[2], weeks = v[3] } end
	return { resetDay = s.r or 1, weeks = s.w or 0, items = items }
end
-- today's day of the lockout, 0 the reset's weekday (UTC days, as the measure counts them)
function ns.LockoutDay(lo)
	local u = date("!*t", time())
	local weekday = (u.wday + 5) % 7   -- (Monday 0, as Python counts)
	return (weekday - ((lo and lo.resetDay) or 1)) % 7
end
-- what you hold that sells best today: { {item, n, lift, weeks}, ... } most lift first
function ns.LockoutToday()
	local lo = ns.Lockout()
	if not lo then return {} end
	local today, out = ns.LockoutDay(lo), {}
	local count = C_Item and C_Item.GetItemCount
	for id, v in pairs(lo.items) do
		local n = (v.best == today and count) and (count(id, true) or 0) or 0
		if n > 0 then out[#out + 1] = { item = id, n = n, lift = v.lift or 0, weeks = v.weeks or 0 } end
	end
	table.sort(out, function(a, b) if a.lift ~= b.lift then return a.lift > b.lift end return a.item < b.item end)
	return out
end
local lockoutKept, lockoutAt = nil, -1000
function ns.LockoutRow()
	local t = GetTime and GetTime() or 0
	if lockoutKept ~= nil and t - lockoutAt < LOCKOUT_KEEP then return lockoutKept or nil end
	lockoutAt = t
	local list = ns.LockoutToday()
	if #list == 0 then lockoutKept = false; return nil end
	local lo = ns.Lockout()
	local names, tip = {}, { "The best day of the week to sell" }
	local weeks, lift = 0, 0
	for i, x in ipairs(list) do
		local name = (ns.ItemName and ns.ItemName(x.item)) or ("item " .. x.item)
		if i <= 2 then names[#names + 1] = string.format("%s x%d", name, x.n) end
		weeks, lift = math.max(weeks, x.weeks), math.max(lift, x.lift)
		tip[#tip + 1] = string.format("%s x%d: about %d%% over its usual price that week.", name, x.n, math.floor(x.lift * 100 + 0.5))
	end
	local day = DAY_NAMES[((lo.resetDay or 1) + ns.LockoutDay(lo)) % 7] or "today"
	table.insert(tip, 2, string.format("In each of the last %d weeks since raids opened, these sold best on %s across " ..
		"your region's auction houses, measured from their prices each day.", weeks, day))
	tip[#tip + 1] = "Click: your Post tab at the auction house, or raid prep on Details > Market."
	lockoutKept = { icon = LOCKOUT_ICON, tip = tip,
		text = "Sells best today: " .. table.concat(names, ", ") .. (#list > 2 and string.format(" and %d more", #list - 2) or ""),
		onClick = function()
			if ns.AHIsOpen and ns.AHIsOpen() and ns.AHTab then ns.AHTab("post")
			elseif ns.ShowDetails then ns.ShowDetails("market") end
		end }
	return lockoutKept
end
function ns.LockoutRowReset() lockoutKept, lockoutAt = nil, -1000 end   -- (tests)

-- the Gold page's rows under the plan: start it, how it's going, the record
function ns.HourRows(items, p)
	local r = ns.HourRun()
	if r then
		local m = ns.HourMade(r)
		local left = math.max(0, math.ceil((r.t + r.mins * 60 - time()) / 60))
		items[#items + 1] = { title = string.format("Running: %d of %d minutes, %s so far", math.min(r.mins, r.mins - left), r.mins, plain(m.made)),
			sub = (r.est > 0 and string.format("The plan said about %s out in the world. ", plain(r.est)) or "") ..
				"Click when you're done to see how it went.",
			icon = HOUR_ICON, pill = left .. " min left", pillStyle = "info", click = "Click: done, show how it went",
			onClick = function()
				ns.HourFinish()
				if ns.RefreshDetails then ns.RefreshDetails() end
			end }
	elseif p and #p.steps > 0 and p.total > 0 then
		items[#items + 1] = { title = "Start this plan", icon = HOUR_ICON,
			sub = "Goldfang counts what you make while it runs, then shows whether the plan paid.",
			click = "Click: start the clock", onClick = function()
				ns.HourStart(p.mins)
				if ns.RefreshDetails then ns.RefreshDetails() end
			end }
	end
	local rec = ns.HourRecord()
	if rec then items[#items + 1] = { text = GREY .. "Your timed plans: " .. rec:sub(1, 1):lower() .. rec:sub(2) .. "|r" } end
end

-- ---------------------------------------------------------------- the first look
-- the setup ends on your own numbers (2026-12-15, the engagement review: "a first look card closes the setup with three
-- numbers that work without the companion"): your gold, what your bags would fetch on the auction house against what a
-- vendor pays, and your next mount in gold and hours. A card once a character, after the welcome and the tour.
-- GoldfangDB.firstLook[character] = when it was shown
local LOOK_ICON = "Interface\\Icons\\INV_Misc_Bag_10"
local function lookGold(c)   -- (whole gold, else whole silver: "12g", "70s", "8c")
	c = c or 0
	if c <= 0 then return nil end
	if c >= 10000 then return roundGold(c) end
	return c >= 100 and (math.floor(c / 100 + 0.5) .. "s") or (math.floor(c) .. "c")
end
function ns.FirstLookLines()
	local lines = {}
	local have = lookGold(GetMoney and GetMoney() or 0)
	lines[#lines + 1] = have and ("You have " .. have .. ".") or "You have no gold yet: your first quests pay some."
	local list, total = {}, 0
	if ns.BagsForAH then list, total = ns.BagsForAH() end
	if list and #list > 0 and (total or 0) > 0 then
		local vendor = 0
		for _, x in ipairs(list) do vendor = vendor + ((ns.VendorPrice and ns.VendorPrice(x.item)) or 0) * (x.qty or 0) end
		lines[#lines + 1] = string.format("Your bags hold about %s of things to sell on the auction house, where a vendor " ..
			"would pay %s.", lookGold(total), lookGold(vendor) or "nothing")
	else
		lines[#lines + 1] = "Nothing in your bags sells for clearly more on the auction house than at a vendor yet."
	end
	local m = ns.MountProgress and ns.MountProgress()
	if m and m.target then
		local s = m.what and string.format("Your %s at level %d needs about %s.", m.what, m.level, roundGold(m.target))
			or string.format("Your next mount, at level %d, needs about %s.", m.level, roundGold(m.target))
		local h = ns.MountHoursWords and ns.MountHoursWords(m, true)
		lines[#lines + 1] = h and (s .. " " .. h) or s
	end
	return lines
end
function ns.FirstLook(force)
	if not ns.db then return nil end
	ns.db.firstLook = ns.db.firstLook or {}
	local me = ns.CharKey and ns.CharKey() or "?"
	if ns.db.firstLook[me] and not force then return nil end
	if ns.IsBank and ns.PlayerName and ns.IsBank(ns.PlayerName()) then return nil end   -- (a bank character: no mount)
	ns.db.firstLook[me] = time()
	local lines = ns.FirstLookLines()
	lines[#lines + 1] = "Details > Gold has your mount money, a gold plan for the time you have and what to sell."
	return ns.FunCard and ns.FunCard("Your first look", lines, LOOK_ICON, nil, true)
end

-- ---------------------------------------------------------------- class farms
-- Level 60 farms players report for your class (2026-12-08, the gold methods update, approved by the owner: optional
-- suggestions, "reported by players, not measured", with the last nerf; GoldMethods.lua, from wowgold/goldmethods.py,
-- which leaves out any that pay by broken pathing or bugged loot). Where you've run that dungeon yourself, your own
-- measured gold an hour there (the companion's dungeon runs, per instance) is shown instead, and says so.
local FARM_FIELDS = { "cls", "level", "low", "high", "zone", "title", "where", "needs", "nerf", "risk", "more" }
local FARM_SOON = 5            -- shown from this many levels before the farm's
local FARM_MEASURED_H = 0.5    -- your own hours in the dungeon before your rate is shown (wowgold.activity.MIN_HOURS)
local function farmRow(s)
	local f, i = {}, 0
	for v in (s .. "|"):gmatch("([^|]*)|") do
		i = i + 1
		local k = FARM_FIELDS[i]
		if k then f[k] = (k == "level" or k == "low" or k == "high") and tonumber(v) or v end
	end
	return f
end

-- the farms for a class (your own by default) at a level (yours): { {cls, level, low, high, zone, title, ...}, ... }
function ns.ClassFarms(cls, level)
	cls = cls or (UnitClass and select(2, UnitClass("player")))
	level = level or (UnitLevel and UnitLevel("player") or 1)
	local out = {}
	for _, s in ipairs(ns.goldMethods and ns.goldMethods.farms or {}) do
		local f = farmRow(s)
		if f.cls == cls and level >= (f.level or 60) - FARM_SOON then out[#out + 1] = f end
	end
	return out
end

-- a zone's name is the farm's (lower case), or one of its wings ("Dire Maul - North" for "dire maul")
local function farmZone(z, zone)
	if type(z) ~= "string" then return false end
	z = z:lower()
	return z == zone or z:sub(1, #zone + 1) == zone .. " "
end

-- your own rate there from Goldfang's own log, without the companion (2026-12-15, the engagement review: "label each
-- class farm your measured rate or reported range"; the companion's measured runs were the only source): the minutes
-- this character spent in that dungeon (Activity's minute rows, d = 1 and the dungeon's name), the coin in them, and
-- the loot looted there at what it sells for. Kept till either log grows. { gph, hours, visits } or nil
local OWN_GAP = 600    -- inside again this long after your last minute there: another visit
local ownKept = {}
local function ownRate(zone)
	local db = ns.db
	if not (db and ns.MinuteRow and ns.LootRow and ns.CharKey) then return nil end
	local mins, loot = db.minutes or {}, db.loot or {}
	local mine = ns.CharKey()
	local key = #mins .. ":" .. #loot .. ":" .. mine
	local k = ownKept[zone]
	if k and k.key == key then return k.r end
	local secs, money, visits, last = 0, 0, 0, nil
	for _, row in ipairs(mins) do
		-- (a cheap look first: only rows in a dungeon, ";1" after the zone, and this character's)
		if type(row) ~= "string" or (row:find(mine, 1, true) and row:lower():find(zone, 1, true)) then
			local m = ns.MinuteRow(row)
			if m and m.c == mine and m.d == 1 and farmZone(m.z, zone) then
				secs, money = secs + (m.f or 0), money + (m.m or 0)
				if not last or (m.t or 0) - last > OWN_GAP then visits = visits + 1 end
				last = m.t or last
			end
		end
	end
	local worth = 0
	if secs > 0 then
		for _, row in ipairs(loot) do
			if type(row) ~= "string" or (row:find(mine, 1, true) and row:lower():find(zone, 1, true)) then
				local l = ns.LootRow(row)
				if l and l.c == mine and farmZone(l.z, zone) then
					for id, q in pairs(l.items or {}) do worth = worth + q * ns.LootValue(tonumber(id) or id) end
				end
			end
		end
	end
	local hours = secs / 3600
	local made = math.max(0, money) + worth
	local r = (hours >= FARM_MEASURED_H and made > 0) and { gph = made / hours, hours = hours, visits = visits, own = true } or nil
	ownKept[zone] = { key = key, r = r }
	return r
end

-- your own rate in a dungeon (its zone, lower case): { gph, hours, runs } from the companion's measured dungeon runs,
-- else { gph, hours, visits, own = true } from Goldfang's own log (ownRate)
function ns.ClassFarmMeasured(zone)
	local me = ns.PlayerName and ns.PlayerName()
	local a = me and ns.data and ns.data.plan and ns.data.plan.advice and ns.data.plan.advice[me]
	for _, r in ipairs(a and a.goal and a.goal.rates or {}) do
		for _, i in ipairs(r.instances or {}) do
			if type(i.zone) == "string" and i.zone:lower() == zone and (i.hours or 0) >= FARM_MEASURED_H and (i.gph or 0) > 0 then
				return { gph = i.gph, hours = i.hours, runs = i.runs or 0 }
			end
		end
	end
	return ownRate(zone)
end

local farmOpen = {}
-- what a measured rate is over: "3 runs, 1.5 h" (the companion's runs) or "2 visits, 1.5 h" (Goldfang's own log)
local function farmSpan(m)
	local n, word = m.runs or m.visits or 0, m.runs and "run" or "visit"
	if n <= 0 then return string.format("%.1f h", m.hours) end
	return string.format("%d %s%s, %.1f h", n, word, n == 1 and "" or "s", m.hours)
end
local function range(f)
	return (f.low == f.high or not f.high) and string.format("%dg", f.low or 0) or string.format("%d-%dg", f.low, f.high)
end
function ns.ClassFarmItems(items)
	local farms = ns.ClassFarms()
	-- (a rogue's BRD lap has its own section, Pickpocket.lua's: not listed twice)
	if ns.PickpocketBRD and ns.PickpocketBRD() then
		for i = #farms, 1, -1 do if farms[i].zone == "blackrock depths" then table.remove(farms, i) end end
	end
	if #farms == 0 then return end
	items[#items + 1] = { header = "Farms for your class", note = "reported by players; your own rate after half an hour there" }
	for _, f in ipairs(farms) do
		local key = f.cls .. ":" .. f.title
		local m = ns.ClassFarmMeasured(f.zone)
		local said = string.format("Players report ~%s an hour", range(f))
		local lines = { f.where, "Needs: " .. f.needs, "Last nerf: " .. f.nerf, "Risk: " .. f.risk }
		if f.more ~= "" then lines[#lines + 1] = f.more end
		lines[#lines + 1] = m and string.format("Your measured rate: ~%s an hour over %s. %s.", plain(m.gph), farmSpan(m), said)
			or (said .. ". Goldfang measures your own rate once you've spent half an hour there")
		items[#items + 1] = { title = f.title,
			sub = m and string.format("Your measured rate, over %s · players report ~%s/h", farmSpan(m), range(f))
				or f.where,
			value = m and ("~" .. ns.UI.Coin(m.gph, true) .. "/h") or ("~" .. range(f) .. "/h"),
			pill = m and "measured" or "reported", pillStyle = m and "good" or "mute",
			tip = table.concat(lines, "\n"), tipTitle = f.title,
			click = farmOpen[key] and "Click: hide details" or "Click: what it needs and the risks", onClick = function()
				farmOpen[key] = not farmOpen[key]
				if ns.RefreshDetails then ns.RefreshDetails() end
			end }
		if farmOpen[key] then
			for i = 2, #lines do items[#items + 1] = { title = "   " .. lines[i], dim = true } end
		end
	end
end

-- your rate beat what players report (2026-12-15, the engagement review: "show a card when your rate beats the
-- reported one"): a card once a farm and character, when you're back out of the dungeon, with a line to copy; the chat
-- line shows either way. GoldfangDB.farmBeat["character|farm"] = the rate it was shown at
local FARM_ICON = "Interface\\Icons\\INV_Misc_Coin_02"
function ns.FarmBeatCheck()
	if not ns.db or (ns.InstanceKind and ns.InstanceKind()) then return nil end   -- (outside: after the run)
	ns.db.farmBeat = ns.db.farmBeat or {}
	local mine = ns.CharKey and ns.CharKey() or "?"
	for _, f in ipairs(ns.ClassFarms()) do
		local k = mine .. "|" .. f.title
		local m = not ns.db.farmBeat[k] and f.high and ns.ClassFarmMeasured(f.zone)
		if m and m.gph > f.high * 10000 then
			ns.db.farmBeat[k] = math.floor(m.gph)
			local said = string.format("Your %s runs make about %s an hour, more than the %s an hour players report.",
				f.title, roundGold(m.gph), range(f))
			if ns.Print then ns.Print(said) end
			if ns.FunCard then
				ns.FunCard("Your rate beats the reports", {
					string.format("Your %s runs make about %s an hour, measured over %s. Players report %s an hour.",
						f.title, roundGold(m.gph), farmSpan(m), range(f)),
					"Details > Where gold pays has the farm, what it needs and its risks." }, FARM_ICON,
					string.format("My %s runs make about %s an hour, measured by Goldfang (players report %s). goldfang.gg",
						f.title, roundGold(m.gph), range(f)))
			end
			return k
		end
	end
	return nil
end
do
	local ev = CreateFrame and CreateFrame("Frame")
	if ev then
		ev:RegisterEvent("PLAYER_ENTERING_WORLD")
		ev:SetScript("OnEvent", function()
			if C_Timer and C_Timer.After then C_Timer.After(5, function() pcall(ns.FarmBeatCheck) end) end
		end)
	end
end

-- ---------------------------------------------------------------- gathering and farms
-- which gathering pays, your class's farms and what's worth gathering here: Where gold pays' sections (the Gold page's
-- until 2026-12-11, the cross-check: gathering was on three pages). {} for a bank character (/gf bank)
function ns.GatherItems()
	local items = {}
	local bank = ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName())
	if bank then return items end
	local gp = ns.GatherPick()
	if gp then
		items[#items + 1] = { header = "Gathering that pays now", note = "the levels ahead, at today's prices" }
		local have = skills()
		for _, g in ipairs(gp) do
			items[#items + 1] = { title = g.name, sub = g.what and ("best: " .. g.what) or nil, value = "~" .. ns.UI.Coin(g.gph, true) .. "/h",
				pill = have[g.name] and "yours" or nil, pillStyle = "good" }
		end
	end
	ns.ClassFarmItems(items)
	local here = ns.NodesHere()
	if #here > 0 then
		items[#items + 1] = { header = "Worth gathering here" }
		for i, x in ipairs(here) do
			if i > 5 then break end
			items[#items + 1] = { title = x.name, sub = ns.NodeWords(x.name), value = ns.UI.Coin(x.value, true) }
		end
	end
	return items
end

-- ---------------------------------------------------------------- Details > Gold
local HOUR_CHOICES = { 30, 60, 120 }
function ns.GoldItems()
	local items = {}
	local mins = (ns.db and ns.db.settings.hourMins) or 60
	local p = ns.HourPlan(mins)
	-- the gold plan in one place (2026-12-11, the cross-check: Today's steps, this page's session, Market's best ways and
	-- Where gold pays each said what to do for gold, and none linked to the others): today's steps (Today has a line that
	-- opens this page), then a session that fits your time, then the ways ranked for your goal. The bounty and how you
	-- compare are on Trophies; gathering and farms on Where gold pays
	local steps = ns.data and ns.data.plan and ns.summaryModel and ns.P and ns.P.todayItems and ns.P.todayItems(ns.PlayerName()) or nil
	if steps and #(ns.summaryModel.steps or {}) > 0 then
		items[#items + 1] = { header = "Today's steps", note = "what to post, buy, craft and mail today" }
		for _, d in ipairs(steps) do items[#items + 1] = d end
	end
	items[#items + 1] = { header = "Got some time?", note = "a session of gold-making that fits your time" }
	local pick = {}
	for _, m in ipairs(HOUR_CHOICES) do
		pick[#pick + 1] = (m == p.mins and WHITE or GREY) .. (m < 60 and (m .. " min") or ((m / 60) .. " h")) .. "|r"
	end
	-- (in hours once it's past one: 2026-12-07, the text audit, "Got an hour? ... 120 minutes")
	local long = p.mins >= 60 and p.mins % 60 == 0 and (p.mins / 60) or nil
	-- (no "about 0c" when nothing in it pays: the time alone, and the empty plan says why below)
	local span = long and (long .. (long == 1 and " hour" or " hours")) or (p.mins .. " minutes")
	items[#items + 1] = { title = p.total > 0 and string.format("%s: about %s", span, plain(p.total)) or span,
		sub = table.concat(pick, "  ·  "),
		click = "Click: change the time", onClick = function()
			local nxt = HOUR_CHOICES[1]
			for i, m in ipairs(HOUR_CHOICES) do if m == p.mins then nxt = HOUR_CHOICES[i % #HOUR_CHOICES + 1] end end
			ns.db.settings.hourMins = nxt
			if ns.RefreshDetails then ns.RefreshDetails() end
		end }
	if #p.steps == 0 then
		items[#items + 1] = { text = ns.HourEmptyText() }
	end
	ns.HourRows(items, p)
	for i, s in ipairs(p.steps) do
		items[#items + 1] = { title = string.format("%d. %s", i, s.title), sub = string.format("%d min%s", s.mins,
			(s.sub and s.sub ~= "") and (" · " .. s.sub) or ""), value = s.gold and s.gold > 0 and ns.UI.Coin(s.gold, true) or nil,
			tip = s.gph and string.format("About %s an hour", plain(s.gph)) or nil, tipTitle = s.title }
	end
	for _, o in ipairs(p.others or {}) do
		items[#items + 1] = { title = "Or: " .. o.title, sub = o.sub, value = "~" .. ns.UI.Coin(o.gph, true) .. "/h", dim = true }
	end
	-- (what the companion adds to this plan, for a player without it: 2026-12-13)
	if not (ns.HasCompanion and ns.HasCompanion()) then
		items[#items + 1] = { text = GREY .. "With the Goldfang companion, this plan also has flips, crafts and your realm's " ..
			"prices, fresh after each play session.|r" }
		if ns.CompanionRow then items[#items + 1] = ns.CompanionRow() end
	end
	-- a rogue's pickpocket lap, and this hour's dungeon entries (Pickpocket.lua, Instances.lua)
	if ns.PickpocketItems then ns.PickpocketItems(items) end
	if ns.DungeonEntryItems then ns.DungeonEntryItems(items) end
	if ns.BestWaysItems then ns.BestWaysItems(items) end   -- (Market's until 2026-12-11)
	-- mount money: not for a bank character (/gf bank)
	local bank = ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName())
	local m = not bank and ns.MountProgress() or nil
	if m then
		items[#items + 1] = { header = "Mount money", note = "level " .. m.level .. (m.what and (m.level >= 60 and (" · the " .. m.what .. " quest chain")
			or " · class training only") or "") }
		items[#items + 1] = { title = string.format("%s of %s by level %d", ns.MountHaveWords(m), roundGold(m.target), m.level),
			sub = m.measured and string.format("You'll earn ~%s more on the way, after training", roundGold(m.toCome))
				or string.format("The route's quests pay ~%s more on the way", roundGold(m.toCome)),
			pill = m.short > 0 and "short" or "on track", pillStyle = m.short > 0 and "warn" or "good" }
		local w = m.short > 0 and shortWords(m) or nil
		if w then
			items[#items + 1] = { title = string.format("~%s short", roundGold(m.short)),
				sub = w .. (((ns.MountMoney and ns.MountMoney()) or not ns.HasGuide) and ""
					or (m.level == 60 and " · Mount money adds farm stops" or " · Mount money adds auction house stops")),
				value = ns.UI.Coin(m.short, true) }
		end
		local bt = ns.MountBankTip(m)
		if bt then
			items[#items + 1] = { title = bt.title, sub = bt.sub, pill = "bank alt", pillStyle = "info",
				click = "Click: Details > Settings > Bank and alts", onClick = function()
					if ns.ShowDetails then ns.ShowDetails("settings_characters") end
				end }
		end
		if not (ns.MountMoney and ns.MountMoney()) then
			items[#items + 1] = { title = "Mount money is off", sub = "Farm and AH stops, node values and this progress on the route",
				pill = "off", pillStyle = "mute", click = "Click: turn it on", onClick = function()
					if ns.SetMountMoney then ns.SetMountMoney(true) end
					if ns.RefreshDetails then ns.RefreshDetails() end
				end }
		end
	end
	-- gathering and farms: Where gold pays' (a line here)
	local gather = ns.GatherItems()
	if #gather > 0 then
		local heads = {}
		for _, d in ipairs(gather) do if d.header then heads[#heads + 1] = d.header end end
		items[#items + 1] = { title = "Gathering and farms", sub = table.concat(heads, " · "), icon = "Interface\\Icons\\INV_Pick_02",
			click = "Click: Details > Where gold pays.", onClick = function() if ns.ShowDetails then ns.ShowDetails("route") end end }
	end
	-- selling
	local hours = ns.PostHoursText()
	local keep = ns.BagsForAHText and ns.BagsForAHText(3)
	local under = ns.Undercuts()
	if hours or keep or #under > 0 then
		items[#items + 1] = { header = "Selling" }
		for i = 1, math.min(#under, 5) do
			local u = under[i]
			items[#items + 1] = { title = string.format("Undercut: %s", (ns.ItemName and ns.ItemName(u.item)) or ("item " .. u.item)),
				sub = string.format("%d listed at %s, cheapest now %s · at the AH, the Cancel tab cancels to repost", u.n,
					plain(u.mine), plain(u.cheapest)), value = "-" .. plain(u.by), dim = false }
		end
		if keep then items[#items + 1] = { title = "For the AH in your bags", sub = keep } end
		if hours then items[#items + 1] = { title = "When to post", sub = hours .. ": post then and more sells before it runs out" } end
	end
	-- did it pay?
	local w = ns.WeekPaid()
	-- (AH sales only: what your flips made is on Flips, "Did your flips pay?", 2026-12-11)
	if w.n > 0 then
		items[#items + 1] = { header = "Your sales", note = "this week, every character's" }
		items[#items + 1] = { title = string.format("AH sales this week: %d", w.n), sub = "every character's, from the mailbox",
			value = ns.UI.Coin(w.sold, true) }
	end
	local last = ns.LastSessionText()
	if last then items[#items + 1] = { title = "Your " .. last:gsub("%.$", "") } end
	-- price alerts and the watch list
	local alerts = ns.PriceAlerts()
	items[#items + 1] = { header = "Cheap now", note = "what you want, 20%+ under its usual price" }
	if #alerts == 0 then
		items[#items + 1] = { text = GREY .. "Nothing you want is cheap right now.|r" }
	end
	for _, a in ipairs(alerts) do
		items[#items + 1] = { item = a.item, showItem = true, title = (ns.ItemName and ns.ItemName(a.item)) or ("item " .. a.item),
			sub = string.format("usually %s · %s", plain(a.usual), a.why), value = ns.UI.Coin(a.now, true), pill = "cheap", pillStyle = "good" }
	end
	local w = {}
	for id in pairs(ns.db and ns.Watched() or {}) do w[#w + 1] = id end
	table.sort(w)
	for _, id in ipairs(w) do
		items[#items + 1] = { item = id, showItem = true, title = (ns.ItemName and ns.ItemName(id)) or ("item " .. id),
			sub = "on your watch list", dim = true, click = "Click: stop watching it",
			onClick = function() ns.WatchToggle(id); if ns.RefreshDetails then ns.RefreshDetails() end end }
	end
	items[#items + 1] = { title = "Watch an item", sub = "Goldfang tells you when it's 20% or more under its usual price",
		icon = "Interface\\Icons\\INV_Misc_Spyglass_02", click = "Click: pick the item.",
		onClick = function() ns.WatchAsk() end }
	if ns.BlizzardCredit then ns.BlizzardCredit(items) end
	return items
end

-- ---------------------------------------------------------------- worth keeping (loot)
-- something you've just looted that sells well on the AH (2026-11-29, "Do all" of "worth keeping when you loot"): a
-- pattern, a green, a stack of mats, worth LOOT_ALERT or more there and clearly more than a vendor pays. One chat line,
-- once a session per item, so it isn't sold to a vendor by mistake.
local LOOT_ALERT_MIN, LOOT_ALERT_LEVEL = 5000, 1000   -- 50s, or 10s a level (2g at 20)
local lootSaid = {}
-- (down to a sale every ten days on purpose: the line says when it sells slowly, "about N a week")
local LOOT_MIN_SOLD = 0.1
local function ahWorth(id) return ns.AHWorth(id, LOOT_MIN_SOLD) end
local jackpotSaid = {}
function ns.OnLooted(items)
	if not (ns.db and ns.Print) then return end
	if ns.HoardLoot then pcall(ns.HoardLoot, items) end   -- (the Hoard's book, Hoard.lua, 2026-12-10)
	local alerts = ns.db.settings.lootAlerts ~= false
	local level = UnitLevel and UnitLevel("player") or 1
	local floor = math.max(LOOT_ALERT_MIN, level * LOOT_ALERT_LEVEL)
	for id, q in pairs(items or {}) do
		id = tonumber(id) or id
		local unit, spd = ahWorth(id)
		local vendor = (ns.VendorPrice and ns.VendorPrice(id)) or 0
		-- (a jackpot, Fun.lua: worth a lot on the AH or at a vendor, once a session an item. 2026-11-30)
		local worth = math.max((unit or 0) * q, vendor * q)
		if ns.Jackpot and ns.JackpotWorth and not jackpotSaid[id] and worth >= ns.JackpotWorth(level) then
			jackpotSaid[id] = true
			local get = C_Item and C_Item.GetItemInfo
			local link = get and select(2, get(id))
			pcall(ns.Jackpot, (type(link) == "string" and link) or (ns.ItemName and ns.ItemName(id)) or ("item " .. id),
				math.floor(worth))
		end
		if alerts and unit and not lootSaid[id] and unit * q >= floor and unit >= vendor * 2 then
			lootSaid[id] = true
			local get = C_Item and C_Item.GetItemInfo
			local link = get and select(2, get(id))
			ns.Print(string.format("worth keeping: %s%s, ~%s on the AH%s%s.",
				(type(link) == "string" and link) or (ns.ItemName and ns.ItemName(id)) or ("item " .. id),
				q > 1 and (" x" .. q) or "", plain(math.floor(unit * q)),
				vendor > 0 and (" (a vendor pays " .. plain(vendor * q) .. ")") or "",
				(spd and spd < 1) and string.format("; it sells slowly, about %d a week", math.max(1, math.floor(spd * 7 + 0.5))) or ""))
		end
	end
end

-- ---------------------------------------------------------------- your last session
-- at login, a line on your last session on this character (2026-11-29, "Do all" of "a last-session summary at
-- login"): how long, what you earned out in the world (coin and loot at what it sells for), what the AH, mail and trades
-- came to, and an hour's worth. Sessions under LAST_MIN aren't worth a line.
local LAST_MIN = 600
function ns.LastSession()
	if not (ns.db and ns.db.sessions and ns.CharKey) then return nil end
	local me = ns.CharKey()
	for i = #ns.db.sessions, 1, -1 do
		local s = ns.db.sessions[i]
		if type(s) == "table" and s ~= ns.session and s.char == me and s.stop and s.start then
			local secs = s.stop - s.start
			if secs < LAST_MIN then return nil end
			local loot = ns.LootEarned(s.char, s.start, s.stop)
			local coin = math.max(0, s.fieldMoney or 0)
			loot = math.floor(loot)
			return { secs = secs, coin = coin, loot = loot, earned = coin + loot, market = s.marketMoney or 0,
				change = (s.stopMoney or s.lastMoney or s.startMoney or 0) - (s.startMoney or 0), stop = s.stop }
		end
	end
	return nil
end
function ns.LastSessionText()
	local l = ns.LastSession()
	if not l or (l.earned <= 0 and l.market == 0) then return nil end   -- (a session that earned nothing: no line)
	local bits = {}
	if l.earned > 0 then
		bits[#bits + 1] = string.format("earned +%s (coin %s, loot ~%s)", plain(l.earned), plain(l.coin), plain(l.loot))
	end
	if l.market ~= 0 then
		bits[#bits + 1] = string.format("AH, mail and trades %s%s", l.market >= 0 and "+" or "-", plain(math.abs(l.market)))
	end
	if l.earned > 0 then
		bits[#bits + 1] = string.format("~%s an hour", plain(math.floor(l.earned / math.max(l.secs / 3600, 1 / 60))))
	end
	return string.format("last session (%s): %s.", ns.HoursMinutes(l.secs), table.concat(bits, " · "))
end
do
	local f = CreateFrame("Frame")
	pcall(f.RegisterEvent, f, "PLAYER_ENTERING_WORLD")
	f:SetScript("OnEvent", function(_, _, isLogin)
		if isLogin and C_Timer and C_Timer.After then
			C_Timer.After(6, function()
				local ok, s = pcall(ns.LastSessionText)
				if ok and s and ns.Print and not (ns.db and ns.db.settings.lastSession == false) then ns.Print(s) end
			end)
		end
	end)
end

-- ---------------------------------------------------------------- gold first on Today
-- the row Today leads with (2026-11-29, "Do all" of "gold leads the Today screen"): your gold, this session's earnings
-- and their hour's worth, your mount money and the next quick win (what's for the AH in your bags, a flip, something
-- cheap you want). Click: Details > Gold
function ns.GoldCardRow(me)
	if not GetMoney then return nil end
	local title = "Gold: " .. plain(GetMoney() or 0)
	local earned, eph
	if ns.SessionEarned then
		local e, _, _, h = ns.SessionEarned()
		earned, eph = e, h
	end
	local secs = (ns.session and ns.session.start) and (time() - ns.session.start) or 0
	if earned and earned > 0 and secs >= 60 then
		title = title .. string.format(" · this session +%s (~%s/h)", plain(earned), plain(math.floor(eph or 0)))
	end
	local bits, tip = {}, { "Your gold", title }
	local bank = ns.IsBank and ns.IsBank(me)
	local m = (not bank and ns.MountMoney and ns.MountMoney()) and ns.MountProgress() or nil
	if m then
		bits[#bits + 1] = string.format("Mount %s/%s", wholeGold(m.gold or m.have), wholeGold(m.target))
			.. ((m.goods or 0) >= 10000 and string.format(" (+%s items)", wholeGold(m.goods)) or "")
		tip[#tip + 1] = m.short > 0 and string.format("Mount money: short about %s at your pace", plain(m.short))
			or "Mount money: on track"
	end
	local plan = ns.HourPlan and ns.HourPlan(60)
	local quick = plan and plan.steps[1]
	local alerts = ns.PriceAlerts and ns.PriceAlerts() or {}
	if quick and quick.where then
		bits[#bits + 1] = string.format("Next: %s (~%s)", (quick.title:gsub(" on the AH$", "")), plain(quick.gold or 0))
	elseif alerts[1] then
		bits[#bits + 1] = "Cheap now: " .. ((ns.ItemName and ns.ItemName(alerts[1].item)) or "?")
	end
	if plan and #plan.steps > 0 then
		tip[#tip + 1] = string.format("Got an hour? About %s:", plain(plan.total))
		for i, s in ipairs(plan.steps) do
			tip[#tip + 1] = string.format("%d. %s (%d min, ~%s)", i, s.title, s.mins, plain(s.gold or 0))
		end
	end
	local last = ns.LastSessionText and ns.LastSessionText()
	if last then tip[#tip + 1] = "Your " .. last end
	local bounty = ns.BountyText and ns.BountyText()
	if bounty then tip[#tip + 1] = bounty end
	return { title = title, titleColor = { 1, 0.82, 0 }, sub = #bits > 0 and table.concat(bits, " · ") or nil,
		icon = "Interface\\Icons\\INV_Misc_Coin_02", tip = table.concat(tip, "\n"), click = "Click: Details > Gold",
		goldCard = true, onClick = function() if ns.ShowDetails then ns.ShowDetails("gold") end end }
end

-- ---------------------------------------------------------------- what a purchase does to your mount
-- on a vendor's item and a trainer's spell (2026-11-29, "Do all" of "what a purchase does to your mount"): with Mount
-- money on, "Mount money 22g -> 18g of 100g (short ~26g)". Only for what costs SPEND_MIN of the target or more.
local SPEND_MIN = 0.01
function ns.SpendWords(cost)
	if not (cost and cost > 0 and ns.MountMoney and ns.MountMoney()) then return nil end
	local m = ns.MountProgress()
	if not m or cost < m.target * SPEND_MIN then return nil end
	local after = m.have - cost
	local short = math.max(0, m.target - after - m.toCome)
	local gold = m.gold or m.have
	return string.format("Mount money %s -> %s of %s%s", wholeGold(gold), wholeGold(math.max(0, gold - cost)), wholeGold(m.target),
		short > 0 and string.format(" (short ~%s)", plain(short)) or " (still on track)")
end
local function addSpend(tt, cost)
	local w = ns.SpendWords(cost)
	if w and tt and tt.AddLine then
		tt:AddLine("Goldfang: " .. w, 0.85, 0.67, 0.27)
		if tt.Show then tt:Show() end
	end
end
ns.SpendTooltip = addSpend   -- (tests)
if hooksecurefunc and GameTooltip then
	pcall(hooksecurefunc, GameTooltip, "SetMerchantItem", function(tt, i)
		local cost
		if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
			local info = C_MerchantFrame.GetItemInfo(i)
			cost = info and info.price
		end
		if type(cost) == "number" and not secret(cost) then addSpend(tt, cost) end
	end)
	pcall(hooksecurefunc, GameTooltip, "SetTrainerService", function(tt, i)
		local cost = GetTrainerServiceCost and GetTrainerServiceCost(i)
		if type(cost) == "number" and not secret(cost) then addSpend(tt, cost) end
	end)
end

-- ---------------------------------------------------------------- did it pay?
-- this week's selling and resale (2026-11-29, "Did Goldfang's advice pay?"): your auctions sold in WEEK (every
-- character, from the mailbox), and what your flips, snipes and resets made (the companion's flip results)
local WEEK = 7 * 86400
function ns.WeekPaid()
	local since, sold, n = time() - WEEK, 0, 0
	for _, o in ipairs(ns.db and ns.db.outcomes or {}) do
		if type(o) == "table" and (o.t or 0) >= since and o.r == "sold" then
			sold, n = sold + (o.m or 0), n + 1
		end
	end
	local fr = ns.data and ns.data.plan and ns.data.plan.flipResults
	return { sold = sold, n = n, flips = fr and fr.profit, flipsSold = fr and fr.sold, flipsBought = fr and fr.bought,
		flipDays = fr and fr.days }
end

-- ---------------------------------------------------------------- what to farm
-- (from the guide's Guide.lua, 2026-11-29: the split; the route's zones count when the guide is loaded)

-- what to farm at a level (2026-11-24, the owner: "add gathering to the farm stops"; and skinning): the best of the mob
-- farms for it (Quests.lua's farms, "npc@name@copper an hour@skinning's@area:x,y,..."; the skinning counted if you skin
-- and can skin them), and of the nodes your Mining or Herbalism can gather (nodeGph) in a zone of about your level or
-- under (zoneLevel). { kind = "mob"|"M"|"H", name, gph, area, x, y, npc, skin } or nil
local OFF_ROUTE = 0.6   -- a farm or node zone the route doesn't go through: this share of its worth
local farmFor, farmAt = {}, 0
function ns.FarmFor(level)
	-- (kept 10 s, by level and where you are: vendor and trainer tooltips ask on every hover; 2026-12-05, the review)
	local now = GetTime and GetTime() or 0
	local key = tostring(level) .. ":" .. tostring(C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
	for _, p in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do key = key .. ":" .. tostring(p.name) .. tostring(p.rank) end
	if now - farmAt > 10 then farmFor, farmAt = {}, now end
	if farmFor[key] == nil then farmFor[key] = ns.FarmForNow(level) or false end
	return farmFor[key] or nil
end
function ns.FarmForNow(level)
	local side = ns.Side() or "H"
	local per = ns.qdb and ns.qdb.farms and ns.qdb.farms[side]
	local skills = {}
	for _, p in ipairs(ns.MyProfessions and ns.MyProfessions() or {}) do skills[p.name] = p.rank end
	-- (on the way, 2026-11-29: "Do all" of "gathering-aware zones": the zones your route goes through, so a farm stop is
	-- where you're going anyway. A zone off it counts OFF_ROUTE of its gold an hour, and a node's zone is one of the
	-- route's when it has any of it: the farms said "Mine Iron Deposit in Wetlands", "Silver Vein in Westfall" for a Horde)
	local onRoute = {}
	for _, a in pairs(ns.GuideLegAreas and ns.GuideLegAreas() or {}) do onRoute[a] = true end
	local here = ns.MyArea()
	local HERE_FIRST = 2
	if here then onRoute[here] = true end
	local best
	local function score(t) return t.gph * ((t.area and onRoute[t.area]) and 1 or OFF_ROUTE) end
	local function offer(t) if t.gph and t.gph > 0 and (not best or score(t) > score(best)) then best = t end end
	for lv = math.min(level, 60), 1, -1 do
		local raw = per and per[lv]
		if raw then
			for entry in raw:gmatch("[^|]+") do
				local npc, name, gph, skin, area, pts = entry:match("^(%d+)@([^@]*)@(%d+)@(%d+)@(%d+):(.*)$")
				if npc then
					local x, y = pts:match("^([%d.]+),([%d.]+)")
					local skins = tonumber(skin) > 0 and (skills.Skinning or 0) >= skinSkill(lv)
					offer({ kind = "mob", npc = tonumber(npc), name = name, area = tonumber(area), x = tonumber(x),
						y = tonumber(y), skin = skins or nil, gph = tonumber(gph) + (skins and tonumber(skin) or 0) })
				end
			end
			break
		end
	end
	local zl = ns.qdb and ns.qdb.zoneLevel or {}
	for node in pairs(ns.qdb and ns.qdb.nodes or {}) do
		local row = ns.NodeRow(node)
		local prof = row.kind
		local have = prof == "M" and skills.Mining or prof == "H" and skills.Herbalism or nil
		local gph = ns.qdb.nodeGph and ns.qdb.nodeGph[node]
		-- (never a rare one: they spawn in place of a common node and can't be farmed. 2026-11-29, the gold plan's dry
		-- run: "Mine Silver Vein in Westfall")
		if have and gph and row.need and have >= row.need and not RARE_NODES[node] then
			local pick
			for _, zr in ipairs(row.zones) do
				local z, n = zr.area, zr.count
				local zlv = zl[z]
				-- (the zone you're in counts HERE_FIRST times: 2026-11-29, the owner's screenshot, "Gather Earthroot in
				-- Durotar" for a character in the Barrens, which has it too)
				local w = n * (onRoute[z] and 1 or OFF_ROUTE) * (z == here and HERE_FIRST or 1)
				if zlv and zlv <= level + 2 and zlv >= level - 15 and (not pick or w > pick.w) then
					pick = { area = z, n = n, w = w, x = zr.x, y = zr.y }
				end
			end
			if pick then
				offer({ kind = prof, name = node, gph = gph, area = pick.area, x = pick.x, y = pick.y })
			end
		end
	end
	return best
end
