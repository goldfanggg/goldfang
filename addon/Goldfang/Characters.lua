-- Details > Characters: each character's errands (wowgold.alts).
-- Compiled when the page is first opened (ns.LaterFile): 2026-12-29, the memory budget
local _, core = ...
core.LaterFile("Characters", "P.altsItems P.charactersItems", [==[
local _, ns = ...
local P = ns.P
local gain, RANK_ICON = P.gain, P.RANK_ICON
-- Alts: what each character should do when you log in on it (wowgold.alts)
local function altsItems(me, skipMine)
	local items, ap = {}, ns.data.plan.altPlans
	if not ap then return { { text = "No alt plans yet: the Goldfang companion adds them on its next run." } } end
	if ap.error then return { { text = "|cffe06060Alt plans unavailable: " .. ap.error .. "|r" } } end
	local order = {}
	-- only the characters on your ruleset (2026-11-27, ns.Ruleset: another ruleset is another world)
	for char in pairs(ap) do
		if type(char) == "string" and ns.SameRuleset(char) then order[#order + 1] = char end
	end
	table.sort(order, function(x, y)
		if x == me or y == me then return x == me end
		return x < y
	end)
	for _, char in ipairs(order) do
		local c = ap[char]
		local profs, level, gold, ranks = {}, c.level, c.gold, c.profs or {}
		-- (the one you're on, as it is now: the companion's figures are its last session's. 2026-12-22, the product review)
		if char == (ns.PlayerName and ns.PlayerName()) then
			level, gold = UnitLevel and UnitLevel("player") or level, GetMoney and GetMoney() or gold
			local live = ns.LiveProfessions and ns.LiveProfessions() or {}
			if next(live) then
				ranks = {}
				for p, r in pairs(live) do ranks[p] = string.format("%d/%d", r.rank or 0, r.max) end
			end
		end
		for p, r in pairs(ranks) do profs[#profs + 1] = p .. " " .. r end
		table.sort(profs)
		items[#items + 1] = { header = char .. (char == me and " (you)" or ""), note = string.format("level %s", level or "?") ..
			(gold and (" · " .. ns.UI.PlainShort(gold)) or "") }   -- (no gold seen on it yet: not "0c")
		-- (its professions as tiles since 2026-12-10, docs/ui-review-plan.md step 2; past five, a line as before)
		if #profs > 0 and #profs <= 5 then
			local tiles = {}
			for _, p in ipairs(profs) do
				local prof, rank = p:match("^(.-) (%S+)$")
				tiles[#tiles + 1] = { label = prof or p, value = rank or "" }
			end
			items[#items + 1] = { tiles = tiles }
		elseif #profs > 0 then
			items[#items + 1] = { text = "|cff8d8b85" .. table.concat(profs, ", ") .. "|r" }
		end
		-- (yours: the Gold page's own steps, one list for one character. "Sell Copper Bar x40" here and "Copper Bar x8 for the
		-- crafts below" there; "Nothing to do here right now" beside four steps. 2026-12-23, the advice review)
		local steps = char == me and not skipMine and ns.summaryModel and #(ns.summaryModel.steps or {}) > 0 and P.todayItems and P.todayItems(me)
		for _, d in ipairs(steps or {}) do if d.num then items[#items + 1] = d end end
		local todo = ns.ErrandsOf and ns.ErrandsOf(char) or c.todo or {}
		-- (its auctions that have ended, first: what didn't sell waits in its mail. 2026-12-24, the play review)
		local ended, asked = {}, 0
		if not steps and ns.AuctionsEnded then ended, asked = ns.AuctionsEnded(char) end
		if asked < ns.MinuteWorth() then ended = {} end
		if #ended > 0 then
			local some = {}
			for i = 1, math.min(3, #ended) do some[i] = ended[i] end
			items[#items + 1] = { title = "Collect the mail", icon = "Interface\\Icons\\INV_Letter_15",
				sub = ns.CountWords(some) .. (#ended > 3 and string.format(" + %d more", #ended - 3) or "") .. ". These auctions have ended: "
					.. "what didn't sell is back." }
		end
		for _, t0 in ipairs(steps and {} or todo) do
			local t = t0
			if char == me and ns.AltErrandNow then t = ns.AltErrandNow(t0) end   -- (yours: as you hold them now)
			local row = t and { title = t.title, sub = t.sub, item = t.item, tipTitle = t.title }
			if not t then
				row = nil   -- (none left in your bags or bank)
			elseif t.kind == "train" and (ns.IsBank(char) or (t.prof and ns.TrainedSince(char, t.prof))) then
				row = nil   -- trained since the pipeline last saw this character
			elseif t.kind == "train" then
				local where = t.prof and ns.TrainerWhere(t.prof, t.title)
				row.icon, row.value = RANK_ICON, ns.UI.Coin(t.fee or 0, true)
				row.pill, row.pillStyle = t.urgent and "capped" or nil, "warn"
				row.tip = (t.sub or "") .. (where and ("\nTrainer: " .. where) or "")
			elseif t.kind == "mail" then
				row.value = ns.UI.Coin(t.value or 0, true)
				row.tip = string.format("%s: saves %s buying it. At a mailbox.", t.sub or "", ns.UI.Plain(ns.Money(t.value or 0)))
			elseif t.kind == "gold" then
				row.icon, row.value = "Interface\\Icons\\INV_Misc_Coin_01", ns.UI.Coin(t.value or 0, true)
			elseif t.kind == "sell" then
				row.value = gain(t.value)
				row.tip = "Nobody needs it, and it sells every day. After the 5% cut."
			end
			items[#items + 1] = row
		end
		if not steps and #todo == 0 and #ended == 0 then items[#items + 1] = { text = "Nothing to do here right now." } end
		if c.holds and #c.holds > 0 then   -- (what your others' climbs use later: why it isn't among the sells)
			local by, who = {}, {}
			for _, x in ipairs(c.holds) do
				local w = x.to:match("^(%S+)") .. "'s " .. x.prof
				if not by[w] then by[w] = {}; who[#who + 1] = w end
				table.insert(by[w], string.format("%s x%d", ns.ItemName(x.item) or "?", x.qty))
			end
			for _, w in ipairs(who) do
				items[#items + 1] = { text = string.format("|cff8d8b85Kept for %s later: %s.|r", w, table.concat(by[w], ", ")) }
			end
		end
		if c.trader then items[#items + 1] = { text = "|cff8d8b85Keeps its gold: it buys to resell (flips).|r" } end
	end
	return items
end


P.altsItems = altsItems
-- the page: every character's cooldowns (Cooldowns.lua, the addon's own: no companion needed), then the errands
P.charactersItems = function(me)
	local items = ns.CooldownItems and ns.CooldownItems() or {}
	for _, d in ipairs(altsItems(me)) do items[#items + 1] = d end
	return items
end
]==])
