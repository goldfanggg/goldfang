-- Details > Gold's rows, and the items this character keeps. Compiled when the page is first opened (ns.LaterFile):
-- 2026-12-27, the memory budget
local _, core = ...
core.LaterFile("GoldPage", "KeptRows GoldItems", [==[
local _, ns = ...
local GREY, WHITE = "|cff8d8b85", "|cffffffff"
local plain = ns.UI.PlainShort
local shortWords, roundGold, afterSpells = ns.MountShortWords, ns.RoundGold, ns.AfterSpells

-- today's page has this character's gold mailed to another's mount: said beside its own. (2026-12-23, the advice review:
-- "288g of 1,000g by level 60" under "Mail 270g to Ed Elm")
local function goldAway(sub, m)
	if m then m.away = nil end   -- (m is kept from page to page)
	local ap = ns.data and ns.data.plan and ns.data.plan.altPlans and ns.data.plan.altPlans[ns.PlayerName and ns.PlayerName() or "?"]
	for _, t in ipairs(ap and ap.todo or {}) do
		local x = t.kind == "gold" and t.goal and ns.AltErrandNow and ns.AltErrandNow(t)
		if x and x.to then
			-- (and short by that much more: "17g of it goes to Bo first" over the 22g short it was with it. 2026-12-23)
			if m and (m.short or 0) > 0 then m.away = x.value end
			return string.format("%s of it goes to %s first%s", roundGold(x.value), x.to, sub and (". " .. sub) or "")
		end
	end
	return sub
end
-- ---------------------------------------------------------------- Details > Gold
-- what this character keeps (ns.KeepItem), each let go of with a click
function ns.KeptRows(items)
	local list = {}
	for item in pairs(ns.db and ns.db.keptItems and ns.db.keptItems[ns.CharKey()] or {}) do
		list[#list + 1] = { item = item, name = ns.ItemName(item) or ("item " .. item) }
	end
	if #list == 0 then return end
	table.sort(list, function(a, b) return a.name < b.name or (a.name == b.name and a.item < b.item) end)
	items[#items + 1] = { header = "Kept items", note = "never in a step to sell; your crafts can still use them" }
	for _, x in ipairs(list) do
		local bags = C_Item.GetItemCount(x.item, false, false, false, false) or 0
		local bank = math.max(0, (C_Item.GetItemCount(x.item, true, false, true, true) or 0) - bags)
		items[#items + 1] = { title = x.name, item = x.item, sub = string.format("%d in your bags, %d in your bank", bags, bank), pill = "undo",
			pillStyle = "mute", click = "Click: stop keeping it, so it can be sold again", onClick = function() ns.KeepItem(x.item, false) end }
	end
end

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
	ns.KeptRows(items)
	items[#items + 1] = { header = "Got some time?", note = "a session of gold-making that fits your time" }
	local pick = {}
	for _, m in ipairs(HOUR_CHOICES) do
		pick[#pick + 1] = (m == p.mins and WHITE or GREY) .. (m < 60 and (m .. " min") or ((m / 60) .. " h")) .. "|r"
	end
	-- (in hours once it's past one: 2026-12-07, the text audit, "Got an hour? ... 120 minutes")
	local long = p.mins >= 60 and p.mins % 60 == 0 and (p.mins / 60) or nil
	-- (no "about 0c" when nothing in it pays: the time alone, and the empty plan says why below)
	local span = long and (long .. (long == 1 and " hour" or " hours")) or (p.mins .. " minutes")
	items[#items + 1] = { title = p.total > 0 and string.format("%s: about %s", span, ns.MoneyAbout(p.total)) or span,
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
			tip = s.gph and string.format("About %s an hour", ns.MoneyAbout(s.gph)) or nil, tipTitle = s.title }
	end
	for _, o in ipairs(p.others or {}) do
		items[#items + 1] = { title = "Or: " .. o.title, sub = o.sub, value = "~" .. ns.UI.Coin(ns.RoundAbout(o.gph), true) .. "/h", dim = true }
	end
	-- (what the companion adds to this plan, for a player without it: 2026-12-13)
	if not (ns.HasCompanion and ns.HasCompanion()) then
		items[#items + 1] = { text = GREY .. "With the Goldfang companion, this plan also has flips and your realm's " ..
			"prices, fresh after each play session.|r" }
		if ns.CompanionRow then items[#items + 1] = ns.CompanionRow() end
	end
	-- a rogue's pickpocket lap, and this hour's dungeon entries (Pickpocket.lua, Instances.lua)
	if ns.PickpocketItems then ns.PickpocketItems(items) end
	if ns.DungeonEntryItems then ns.DungeonEntryItems(items) end
	if ns.BestWaysItems then ns.BestWaysItems(items) end   -- (Market's until 2026-12-11)
	if ns.WritItems then ns.WritItems(items) end   -- (Craftsman's Writs that cost less than they pay: Writs.lua)
	-- mount money: not for a bank character (/gf bank)
	local bank = ns.IsBank and ns.IsBank(ns.PlayerName and ns.PlayerName())
	local m = not bank and ns.MountProgress() or nil
	if m then
		items[#items + 1] = { header = "Mount money", note = m.first and "your first mount" or "level " .. m.level .. (m.what and (m.level >= 60 and (" · the " .. m.what .. " quest chain")
			or " · class training only") or "") }
		items[#items + 1] = { title = m.first and string.format("%s of %s for riding", ns.MountHaveWords(m), roundGold(m.target))
				or string.format("%s of %s by level %d", ns.MountHaveWords(m), roundGold(m.target), m.level),
			sub = goldAway(m.between and string.format("Your characters have %s between them, with what you hold to sell. Have the others mail you theirs", roundGold(m.between))
				or (m.toCome or 0) > 0 and (m.measured and string.format("You'll earn ~%s more on the way, after training", roundGold(m.toCome))
				or string.format("The route's quests pay ~%s more on the way%s", roundGold(m.toCome), afterSpells(m))) or nil, m),
			pill = m.short > 0 and "short" or (m.first or m.between) and "ready" or "on track", pillStyle = m.short > 0 and "warn" or "good" }
		local w = m.short > 0 and shortWords(m) or nil
		if w then
			items[#items + 1] = { title = string.format("~%s short", roundGold(m.short + (m.away or 0))),
				sub = ns.MountDonor(m) .. ns.MountWrits(m) .. w .. (((ns.MountMoney and ns.MountMoney()) or not ns.HasGuide) and ""
					or (m.level == 60 and " · Mount money adds farm stops" or " · Mount money adds auction house stops")) }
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
	local crafting = ns.KeptForCrafting()
	if hours or keep or crafting or #under > 0 then
		items[#items + 1] = { header = "Selling" }
		for i = 1, math.min(#under, 5) do
			local u = under[i]
			items[#items + 1] = { title = string.format("Undercut: %s", (ns.ItemName and ns.ItemName(u.item)) or ("item " .. u.item)),
				sub = string.format("%d listed at %s, cheapest now %s · at the AH, the Cancel tab cancels to repost", u.n,
					plain(u.mine), plain(u.cheapest)), value = "-" .. plain(u.by), dim = false }
		end
		if keep then items[#items + 1] = { title = "For the AH in your bags", sub = keep } end
		if crafting then
			items[#items + 1] = { title = "Kept for your professions", sub = crafting, pill = "kept", pillStyle = "mute",
				click = "Click: Details > Settings > Money and AH, to sell them instead", onClick = function()
					if ns.ShowDetails then ns.ShowDetails("settings_money") end
				end }
		end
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
	items[#items + 1] = { header = "Cheap now", note = "what you want, 20%+ under its usual price or at your own" }
	if #alerts == 0 then
		items[#items + 1] = { text = GREY .. "Nothing you want is cheap right now.|r" }
	end
	for _, a in ipairs(alerts) do
		items[#items + 1] = { item = a.item, showItem = true, title = (ns.ItemName and ns.ItemName(a.item)) or ("item " .. a.item),
			sub = string.format("%s · %s", a.own and "your price is " .. plain(a.own) or "usually " .. plain(a.usual), a.why), value = ns.UI.Coin(a.now, true), pill = "cheap", pillStyle = "good" }
	end
	local w = {}
	for id in pairs(ns.db and ns.Watched() or {}) do w[#w + 1] = id end
	table.sort(w)
	for _, id in ipairs(w) do
		items[#items + 1] = { item = id, showItem = true, title = (ns.ItemName and ns.ItemName(id)) or ("item " .. id),
			sub = ns.WatchPrice(id) and string.format("on your watch list · tells you at %s or less", plain(ns.WatchPrice(id)))
				or "on your watch list · tells you at 20% under its usual price", dim = true,
			click = "Click: set your own price. Right-click: stop watching it.",
			onClick = function() ns.WatchPriceAsk(id) end,
			onRightClick = function() ns.WatchToggle(id); if ns.RefreshDetails then ns.RefreshDetails() end end }
	end
	items[#items + 1] = { title = "Watch an item", sub = "Goldfang tells you when it's 20% or more under its usual price, or at a price you set",
		icon = "Interface\\Icons\\INV_Misc_Spyglass_02", click = "Click: pick the item.",
		onClick = function() ns.WatchAsk() end }
	items[#items + 1] = { title = "Say a price in chat", sub = "for when someone asks: it goes in your chat box, and you press Enter to send it",
		icon = "Interface\\Icons\\INV_Letter_02", click = "Click: pick the item.",
		onClick = function() ns.SayPriceAsk() end }
	if ns.BlizzardCredit then ns.BlizzardCredit(items) end
	return items
end
]==])
