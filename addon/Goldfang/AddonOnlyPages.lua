-- Today, Plan and Details' pages for a player without the companion, and what each page that needs it would show.
-- Compiled when one is first opened (ns.LaterFile): 2026-12-27, the memory budget
local _, core = ...
core.LaterFile("AddonOnlyPages", "AddonOnlyToday AddonOnlyGoalRows AddonOnlyPlan NeedsCompanion AddonOnlyWhereGoldPays AddonOnlyCharacters AddonOnlyCrafting", [==[
local _, ns = ...
local GREY, WHITE = "|cff8d8b85", "|cffffffff"
local function rideWords(level) return "Your class quest gives the mount at " .. level .. ": you only need gold for class training" end
-- what each page that needs the companion would show, to end "This page shows ..." (2026-12-13, the addon-only review:
-- "flips and vendor flips found in the hourly AH data, from the companion's hourly AH data", and Where gold pays said
-- it showed "your leveling route", which the guide has without the companion)
local NEEDS = {
	route = "what each way of playing pays you an hour, timed from your own play",
	market = "what's rising and falling on your auction house, what to stock up on before raids, and what to sell",
	flips = "items listed under what they usually sell for, to buy and post again, and vendor items that sell for more " ..
		"on the auction house",
	characters = "each character's errands: materials to mail to another character, training that's due and gold to send",
	review = "your week in review, how Goldfang's advice worked out, and your gold over time",
	plan = "the plan for your goal",
}

-- Today without the companion: setup, what works here, and what the companion adds
-- 2026-11-22: with the levelling guide's rows and Goldfang's own errors, as Today with the companion (it had neither)
function ns.AddonOnlyToday(me)
	local items = {}
	for _, d in ipairs(ns.SetupItems(me)) do items[#items + 1] = d end
	for _, d in ipairs(ns.GuideTodayRows and ns.GuideTodayRows() or {}) do items[#items + 1] = d end
	-- (2026-11-25: Goldfang's own problems one line, Today.lua's ns.HealthItems)
	for _, d in ipairs(ns.HealthItems and ns.HealthItems(true, true) or {}) do items[#items + 1] = d end
	items[#items + 1] = { header = "Goldfang on its own", note = "what works without the companion" }
	local here = {}
	if ns.AvailableQuests then here = ns.AvailableQuests(UnitLevel("player") or 1, ns.CurrentZone and ns.CurrentZone() or "") end
	items[#items + 1] = { title = string.format("%s %s you can pick up here", #here == 0 and "No" or #here, #here == 1 and "quest" or "quests"),
		sub = #here > 0 and "Click to see them in Quest search, the best gold for your XP first, with who gives each and where."
			or "Click to see every quest around your level in Quest search.",
		icon = "Interface\\GossipFrame\\AvailableQuestIcon", onClick = function() ns.PlanTab("quests") end }
	-- (your next crafts, of the climb worked out in the game: CraftPlan.lua)
	local cl = ns.ProfClimbRow and ns.ProfClimbRow(true)
	if cl then
		items[#items + 1] = { title = cl.text, sub = "The cheapest way to level it. Click for what to buy and make.", icon = ns.ProfIcon(cl.prof),
			onClick = function() ns.ShowProfession(cl.prof) end }
	end
	items[#items + 1] = ns.AddonOnlyPricesRow()
	-- (2026-12-13: it named an "accounting" panel there isn't, and clicked nowhere. Not while the setup above has its
	-- own panels row: one row of each on the page)
	if ns.db and ns.db.settings.setupDone then
		items[#items + 1] = { title = "Panels at the mailbox, vendors and auction house",
			sub = "Take all collects your mail's gold, your junk sells to a vendor in one click, and you post at today's " ..
				"prices. Each click does one thing. Click to turn any of them off.",
			icon = "Interface\\Icons\\INV_Letter_15", onClick = function() ns.ShowSettings("money") end }
	end
	items[#items + 1] = ns.CompanionRow()
	items[#items + 1] = { text = GREY .. "Goldfang works without the companion. With it, you also get the plan for your goal, your route's " ..
		"gold per hour, market moves, flips and the week's review.|r" }
	return items
end

-- your goal as it stands without the companion (2026-12-13, the addon-only review: Plan said only that the plan for
-- your goal comes from the companion): this character's gold of it, the gold the route's quests pay on the way to its
-- level (Goldfang Guide's), and what's short. Another character's goal: whose it is (its gold isn't known here)
function ns.AddonOnlyGoalRows(items, me)
	local g = ns.GoalSetting and ns.GoalSetting()
	if not (g and g.name) then return end
	if g.gold == 0 and g.level and ns.ClassQuestRides and ns.ClassQuestRides(g.level) then
		items[#items + 1] = { header = "Your goal", note = g.name }
		items[#items + 1] = { text = GREY .. rideWords(g.level) .. ".|r" }
		return
	end
	if (g.gold or 0) <= 0 then return end
	-- (to the nearest gold from 1g, as the Gold page's mount money says it: "52g", not "51g 88s")
	local function plain(c) return c >= 10000 and (ns.Commas(math.floor(c / 10000 + 0.5)) .. "g") or ns.UI.PlainShort(c) end
	local suggested = not (ns.MyGoal and ns.MyGoal() and ns.MyGoal().name)
	items[#items + 1] = { header = "Your goal", note = g.name .. (suggested and " (suggested)" or "") }
	if g.character and g.character ~= me then
		items[#items + 1] = { title = string.format("%s for %s", plain(g.gold), g.character),
			sub = string.format("Log in on %s to see how far along it is. Click to change the goal.", g.character),
			icon = "Interface\\Icons\\INV_Misc_Map_01", onClick = function() ns.ShowSettings("goal") end }
		return
	end
	local have = GetMoney and GetMoney() or 0
	local level = UnitLevel and UnitLevel("player") or 1
	-- (a goal at 60 counts the route's level 60 quests too, as Mount money does: Gold.lua's ns.MountGoalHead. 2026-12-21,
	-- the addon-only review: Plan said 400g to go beside Mount money's 232g short)
	local to60 = g.level == 60
	-- (less the class spells on the way, as there)
	local toCome, spells = 0, 0
	if to60 or (g.level and level < g.level) then toCome, spells = ns.GoldToCome(to60 and 61 or g.level) end
	local short = math.max(0, g.gold - have - toCome)
	local sub
	if g.item and ns.GoalBought(g, me) then
		sub = "You have it. Pick what to save for next in Settings."
	elseif have >= g.gold then
		sub = g.item and "You have the gold for it: look for it at the auction house." or "You have the gold for it."
	elseif toCome > 0 then
		sub = string.format("The quests on your route pay about %s more%s%s. ", plain(toCome), spells > 0 and " after your spells" or "",
			to60 and "" or g.level and (" on the way to level " .. g.level) or " on the way") .. (short > 0 and string.format("That leaves about %s to make: " ..
			"the Gold page has ways to make it.", plain(short)) or "That's enough to reach it.")
	else
		sub = string.format("About %s to go: the Gold page has ways to make it.", plain(g.gold - have))
	end
	items[#items + 1] = { title = string.format("%s of %s%s", plain(have), plain(g.gold), g.level and (" by level " .. g.level) or ""),
		sub = sub .. " Click to open the Gold page, or right-click to change the goal.", icon = "Interface\\Icons\\INV_Misc_Coin_01",
		pill = have >= g.gold and "done" or short > 0 and "short" or "on track", pillStyle = short > 0 and "warn" or "good",
		onClick = function() ns.ShowDetails("gold") end, onRightClick = function() ns.ShowSettings("goal") end }
end

-- Plan without the companion: your goal, and the best quests here and around your level
function ns.AddonOnlyPlan(me)
	local items = {}
	ns.AddonOnlyGoalRows(items, me)
	items[#items + 1] = { header = "Questing here", note = "from Goldfang's quest database" }
	local level = UnitLevel("player") or 1
	local here = {}
	if ns.AvailableQuests then here = ns.AvailableQuests(level, ns.CurrentZone and ns.CurrentZone() or "") end
	for i, q in ipairs(here) do
		if i > 6 then break end
		items[#items + 1] = { title = string.format("[%d] %s", q.lvl or 0, q.name or "?"),
			sub = (q.gv or q.money) and string.format("%s all in", ns.UI.PlainShort(q.gv or q.money)) or nil,
			icon = "Interface\\GossipFrame\\AvailableQuestIcon",
			onClick = function() ns.questPick = q.id; ns.PlanTab("quests") end }
	end
	if #here == 0 then
		items[#items + 1] = { text = GREY .. "Nothing to pick up in this zone at your level. Quest search lists the quests " ..
			"for your level elsewhere.|r" }
	end
	items[#items + 1] = { text = GREY .. "With the Goldfang companion, Plan also has the steps to your goal, ranked by what " ..
		"pays you best, and your gold an hour from each way of playing.|r" }
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- a Details section that needs the companion: what it would show, in whole sentences
-- The pages only the companion can fill, each as a page of its own (2026-12-15, the owner: "a page that explains what
-- it would do but that it's only available when using the companion app and why that's the case, I want to be open
-- and honest but also very clear", and "it needs to be worded as a benefit for them, not just for us"): what you'd
-- see, why only the companion can work it out, and what works now. Each "why" is the page's real reason.
local COIN, CHART, BAG, NOTE = "Interface\\Icons\\INV_Misc_Coin_02", "Interface\\Icons\\INV_Misc_Note_02",
	"Interface\\Icons\\INV_Misc_Bag_10", "Interface\\Icons\\INV_Misc_Note_01"
-- (built when a page is opened, not kept: only someone without the companion sees one)
local function pages() return {
	flips = { title = "Flips",
		see = { { "Items listed under what they sell for", "To buy and post again, checked against what they really sell " ..
				"for on your realm, not just against other listings.", COIN },
			{ "Vendor items worth more at the auction house", "Things a vendor sells that go for more on your realm.", BAG },
			{ "Only what fits your gold", "Flips you can afford now, with new ones after each play session.", CHART } },
		why = "A flip is only a flip against what an item really sells for on your realm. The game shows an addon what's " ..
			"listed, not what sold, so that comes from the price history the companion keeps for you.",
		now = "Scan prices at the auction house works without it, and keeps your tooltips and posting prices current." },
	market = { title = "Market",
		see = { { "What's rising and falling", "Prices on your realm's auction house over the last days and weeks.", CHART },
			{ "What to stock up on before raid week", "Consumables that sell higher once raids open, and when to post them.", COIN },
			{ "What you hold that's worth selling", "Your goods that are up right now.", BAG } },
		why = "Rising and falling needs your realm's prices over days and weeks. The companion brings them in after each play session " ..
			"and keeps the history for you, so you don't have to scan every day.",
		now = "Scan prices at the auction house works without it, and keeps your tooltips and posting prices current." },
	review = { title = "Review",
		see = { { "Your week", "Where your gold came from and where it went.", CHART },
			{ "How the advice worked out", "What Goldfang suggested, and what it earned you.", COIN },
			{ "Your gold over time", "Your gold week by week, and what your goods are worth.", BAG } },
		why = "The review compares your whole week of play with your realm's prices over that week. The companion keeps " ..
			"both on your PC and works the review out after you log out." },
	characters = { title = "Characters",
		see = { { "Each character's errands", "Materials to mail to another character, training that's due, and gold to " ..
				"send.", BAG },
			{ "What each one holds", "Goods across your characters, valued at your realm's prices.", COIN } },
		why = "Errands come from the companion's plans for each of your characters: what each one's crafting needs and " ..
			"which of your other characters holds it." },
	route = { title = "Where gold pays",
		see = { { "What each way of playing pays you", "Questing, farming and crafting, an hour each, timed from your own " ..
			"play.", CHART } },
		why = "Your own rates come from your play over many sessions, priced at your realm's prices. The companion keeps " ..
			"both and works them out for you." },
	plan = { title = "Your plan",
		see = { { "A plan for your goal", "What to do next for your mount or your gold goal, from your realm's prices " ..
			"and your own pace.", COIN } },
		why = "The plan is worked out from your realm's prices this hour and your own play, which the companion keeps for you." },
	buy = { title = "Buy",
		see = { { "What to buy for the crafts that sell", "The materials for what makes a profit today, and what each should " ..
			"cost on your realm.", BAG } },
		why = "The companion brings in your realm's prices, so the list is there without a scan.",
		now = "With a crafting profession, the materials for its next stretch are listed here without it, and once you've " ..
			"clicked Scan prices, so are the ones for the crafts that sell." },
	snipe = { title = "Snipe",
		see = { { "Price errors to snipe", "Listings far under what the item really sells for on your " ..
			"realm.", COIN } },
		why = "A price error only shows against what an item usually sells for on your realm, which comes from the price " ..
			"history the companion keeps for you.",
		now = "Scan prices works without it, and keeps your tooltips and posting prices current." },
} end

function ns.NeedsCompanion(key)
	local pg = pages()[key == "flip" and "flips" or key]
	if not pg then
		return { { header = "Only with the Goldfang companion" },
			{ text = string.format("%sThis page shows %s. It's only available with the Goldfang companion, a Windows app " ..
				"that brings in your realm's prices after each play session.|r", GREY, NEEDS[key] or "the plan") }, ns.CompanionRow() }
	end
	local items = { { header = pg.title .. ": only with the companion" },
		{ lead = true, text = WHITE .. "This page is only available with the Goldfang companion, a Windows app that runs " ..
			"beside the game. Here's what it would show you.|r" } }
	for _, s in ipairs(pg.see) do
		items[#items + 1] = { title = s[1], sub = s[2], icon = s[3], dim = true }
	end
	items[#items + 1] = { header = "Why only with the companion" }
	items[#items + 1] = { text = pg.why }
	items[#items + 1] = { text = GREY .. "Addons can't go online, and heavy sums inside the game slow it down. The " ..
		"companion does both outside the game, so you get fresh prices after each play session without scanning, and plans that " ..
		"don't slow your game. Goldfang picks up its results when you log in. It shares nothing unless you turn sharing on.|r" }
	if pg.now then
		items[#items + 1] = { header = "Without it" }
		items[#items + 1] = { text = pg.now }
	end
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- The crafting page without the companion, under the climbs worked out in the game (CraftPlan.lua): the crafts that sell,
-- from there too, and what the companion adds
function ns.AddonOnlyCrafting(me, money)
	local items, crafts = {}, false
	for p in pairs(ns.LiveProfessions()) do crafts = crafts or (ns.craftData and ns.craftData.ranks[p]) ~= nil end
	local why = crafts and ns.CraftSellWords()
	if why then
		items = { { header = "Crafts that sell" }, { text = why } }
	elseif crafts then
		items = ns.CraftSellItems(me, money)
		items[1].note = "at the lower of your scan's price and the region's"
	end
	items[#items + 1] = { header = "With the Goldfang companion" }
	items[#items + 1] = { text = GREY .. "The companion brings in your auction house's own prices after each play session, so all of this " ..
		"stays up to date without scanning.|r" }
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- Where gold pays without the companion: the gathering and farms that pay at your level (they need only the quest data
-- and the auction prices this version came with), then what the companion adds. (2026-12-13, the addon-only review: the
-- Gold page's "Gathering and farms" row opened this page, and it said only that it needs the companion)
function ns.AddonOnlyWhereGoldPays(me)
	local items = ns.GatherItems and ns.GatherItems() or {}
	if #items == 0 then return ns.NeedsCompanion("route") end
	table.insert(items, 1, { lead = true, text = GREY .. "What gathering and farming pay at your level, at your region's " ..
		"auction prices.|r" })
	items[#items + 1] = { header = "With the Goldfang companion" }
	items[#items + 1] = { text = string.format("%sThis page also shows %s.|r", GREY, NEEDS.route) }
	items[#items + 1] = ns.CompanionRow()
	return items
end

-- Characters without the companion: where your characters are listed, then what the companion adds
function ns.AddonOnlyCharacters(me)
	local items = ns.OwnedItems and ns.OwnedItems() or {}
	-- (Cooldowns.lua: the game's own, no companion needed)
	for _, d in ipairs(ns.CooldownItems and ns.CooldownItems() or {}) do items[#items + 1] = d end
	items[#items + 1] = { title = "Your characters", sub = "Details > Settings > Bank and alts lists every character Goldfang " ..
		"has seen on this account. Click to open it and mark a bank character.", icon = "Interface\\Icons\\INV_Misc_Bag_10",
		onClick = function() ns.ShowSettings("characters") end }
	for _, d in ipairs(ns.NeedsCompanion("characters")) do items[#items + 1] = d end
	return items
end
]==])
