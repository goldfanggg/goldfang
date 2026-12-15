-- Details > Characters: each character's errands (wowgold.alts).
local _, ns = ...
local P = ns.P
local gain, RANK_ICON = P.gain, P.RANK_ICON
-- Alts: what each character should do when you log in on it (wowgold.alts)
local function altsItems(me)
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
		local profs = {}
		for p, r in pairs(c.profs or {}) do profs[#profs + 1] = p .. " " .. r end
		table.sort(profs)
		items[#items + 1] = { header = char .. (char == me and " (you)" or ""), note = string.format("level %s · %s", c.level or "?",
			ns.UI.PlainShort(c.gold or 0)) }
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
		for _, t0 in ipairs(c.todo or {}) do
			local t = t0
			if char == me and ns.AltErrandNow then t = ns.AltErrandNow(t0) end   -- (yours: as you hold them now)
			local row = t and { title = t.title, sub = t.sub, item = t.item, tipTitle = t.title }
			if not t then
				row = nil   -- (none left in your bags or bank)
			elseif t.kind == "train" and (ns.IsBank(char) or (t.prof and ns.TrainedSince(char, t.prof))) then
				row = nil   -- trained since the pipeline last saw this character
			elseif t.kind == "train" then
				local where = t.prof and ns.TrainerWhere(t.prof)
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
		if #(c.todo or {}) == 0 then items[#items + 1] = { text = "Nothing to do here right now." } end
		if c.trader then items[#items + 1] = { text = "|cff8d8b85Keeps its gold: it buys to resell (flips).|r" } end
	end
	return items
end


P.altsItems = altsItems
