-- Details > Market and Flips: market moves, flips and vendor flips, raid prep.
local _, ns = ...
local P = ns.P
local GREY, have, name, gatherLines, adviceFor, gain, stepClick, clickHint = P.GREY, P.have, P.name, P.gatherLines, P.adviceFor, P.gain, P.stepClick, P.clickHint
local PILL_VERDICT = { required = { "needed", "warn" }, ["do"] = { "do", "good" }, consider = { "consider", "info" }, ["not yet"] = { "not yet", "mute" } }

-- the auction data's source, credited where it shows (Blizzard's API terms, 2.13; release plan section 0): the
-- companion's prices come from Blizzard's API, your own keys or the price feed
function ns.BlizzardCredit(items)
	items[#items + 1] = { text = GREY .. "AH data: Blizzard Entertainment|r" }
end

-- the companion's ways to make gold, ranked for your goal: the Gold page's, with its session plan (Market's until
-- 2026-12-11, the cross-check: four "what should I do for gold now" lists)
function ns.BestWaysItems(items)
	local a = ns.data and ns.data.plan and adviceFor(ns.PlayerName())
	if not (a and a.options and #a.options > 0) then return end
	items[#items + 1] = { header = "Best ways to make gold now", note = "ranked for your goal" }
	for _, o in ipairs(a.options) do
		local v = PILL_VERDICT[o.verdict] or { o.verdict or "", "mute" }
		local first = (o.why or ""):match("^(.-%.)%s") or o.why
		items[#items + 1] = { title = o.title, sub = first, pill = v[1], pillStyle = v[2], value = ns.OptionValue(o) ~= "" and ns.OptionValue(o) or nil,
			tip = o.why, tipTitle = o.title }
	end
end

-- the gathering that pays most for your time, sold raw at today's prices: Where gold pays' (Market's until 2026-12-11)
function ns.BestGoldForTimeItems(me)
	local items, lines = {}, {}
	if gatherLines(me, function(s) lines[#lines + 1] = s end) or #lines > 0 then
		items[#items + 1] = { header = "Best gold for your time", note = "sell these raw at today's prices" }
		for _, s in ipairs(lines) do items[#items + 1] = { text = strtrim(s) } end
	end
	return items
end

local function marketItems(me, money)
	local items, a, p = {}, adviceFor(me), ns.BuildPlan(money, me, have)
	items[#items + 1] = { header = "Crafts for " .. me }
	if #p.crafts == 0 then items[#items + 1] = { text = me .. " knows no profitable crafts right now." } end
	for _, e in ipairs(p.crafts) do
		local c, sub, dim = e.c, nil, false
		if e.n > 0 then
			sub = string.format("Make %d", e.n)
		elseif e.skip then
			sub, dim = "Skip: " .. e.skip, true
		else
			sub, dim = string.format("Not in budget (mats ~%s per craft)", ns.UI.Plain(ns.Money(e.fullCost or 0))), true
		end
		items[#items + 1] = { item = c.item, title = c.name, sub = sub, value = gain(c.profit) .. " each", dim = dim, tip = sub }
	end
	items[#items + 1] = { header = "Shopping list", note = string.format("%s of your %s budget", ns.UI.Plain(ns.Money(p.spent or 0)),
		ns.UI.Plain(ns.Money(p.budget or 0))) }
	if #p.buy == 0 then items[#items + 1] = { text = "Nothing to buy." } end
	for _, b in ipairs(p.buy) do
		items[#items + 1] = { item = b.item, title = string.format("%s x%d", name(b.item), b.qty), sub = b.vendor and "From a vendor" or "On the AH",
			value = ns.UI.Coin(b.qty * (b.price or 0), true) }
	end
	if #p.mail > 0 then
		items[#items + 1] = { header = "Mail to " .. me .. " from alts" }
		for _, m in ipairs(p.mail) do
			items[#items + 1] = { item = m.item, title = string.format("%s x%d", name(m.item), m.qty), sub = "From " .. m.from }
		end
	end
	if #p.others > 0 then
		items[#items + 1] = { header = "Other characters", note = "log in to plan these" }
		local by = {}
		for _, c in ipairs(p.others) do
			local who = c.who or "?"
			by[who] = by[who] or {}
			if #by[who] < 3 then table.insert(by[who], string.format("%s +%s", c.name, ns.UI.Plain(ns.Money(c.profit)))) end
		end
		for who, list in pairs(by) do items[#items + 1] = { title = who, sub = table.concat(list, ", "), icon = "Interface\\Icons\\INV_Misc_GroupNeedMore" } end
	end
	ns.RaidPrepItems(items, a)
	-- the flags (2026-12-10, docs/ui-review-plan.md step 3): what you hold that rose or dipped stays here; training is
	-- each character's errand (Characters), and the crafting notes are on Crafting (ns.CraftNoteItems)
	local mine = {}
	for _, f in ipairs(ns.data.plan.flags or {}) do
		local plain = ns.UI.Plain(f)
		if not (plain:find("^Train now:") or ns.CraftNoteKind(plain)) then mine[#mine + 1] = f end
	end
	if #mine > 0 then
		items[#items + 1] = { header = "Your items on the move", note = "rises and dips worth acting on" }
		for _, f in ipairs(mine) do items[#items + 1] = { text = f } end
	end
	ns.BlizzardCredit(items)
	return items
end

local function flipsItems(me)
	local items, d = {}, ns.data
	-- vendor prices that changed, seen at merchants (wowgold.vendorcheck, 2026-12-15: Blizzard changes them without notes)
	local vc = d.plan.vendorChanged
	local function coin(c)   -- (5g, 2g 40s, 25s, 8s 50c, 90c: no zeros)
		local g, s, k = math.floor(c / 10000), math.floor(c / 100) % 100, c % 100
		if g > 0 then return s > 0 and string.format("%dg %ds", g, s) or (g .. "g") end
		if s > 0 then return k > 0 and string.format("%ds %dc", s, k) or (s .. "s") end
		return k .. "c"
	end
	if type(vc) == "table" and #vc > 0 then
		items[#items + 1] = { header = "Vendor prices that changed", note = "seen at merchants" }
		for _, x in ipairs(vc) do
			local up = (x.now or 0) > (x.was or 0)
			items[#items + 1] = { item = x.item, showItem = true, title = name(x.item),
				sub = string.format("A vendor now charges %s, %s from %s. Your flips and crafting plans use the new price.",
					coin(x.now or 0), up and "up" or "down", coin(x.was or 0)),
				pill = up and "up" or "down", pillStyle = up and "warn" or "good",
				tip = "Prices before any reputation discount. Goldfang reads them from merchants you open, so a change shows " ..
					"once you've visited one that sells it." }
		end
	end
	local fr = d.plan.flipResults
	items[#items + 1] = { header = "Did your flips pay?", note = string.format("last %d days", (fr and fr.days) or 14) }
	if fr and fr.bought and fr.bought > 0 then
		-- (tiles and a table since 2026-12-10, docs/ui-review-plan.md step 2)
		local settled = ((fr.sold or 0) + (fr.expired or 0)) > 0
		items[#items + 1] = { tiles = {
			{ label = "Bought", value = tostring(fr.bought), tip = string.format("Cost %s.", ns.UI.Plain(ns.Money(fr.cost or 0))) },
			{ label = "Sold", value = tostring(fr.sold or 0), tip = string.format("%d still to sell, %d expired.", fr.unsold or 0, fr.expired or 0) },
			{ label = "Profit", value = settled and gain(fr.profit or 0) or "waiting", tip = "After what you paid and the AH's cut." },
		} }
		local kinds = {}
		for k, v in pairs(fr.by or {}) do
			local done = (v.sold or 0) > 0 or (v.profit or 0) ~= 0
			kinds[#kinds + 1] = { cells = { k:sub(1, 1):upper() .. k:sub(2), tostring(v.bought or 0), tostring(v.sold or 0),
				done and gain(v.profit or 0) or "waiting" }, sort = { k, v.bought or 0, v.sold or 0, v.profit or 0 } }
		end
		table.sort(kinds, function(x, y) return x.sort[1] < y.sort[1] end)
		if #kinds > 0 then
			items[#items + 1] = { table = { cols = { { label = "Kind", w = 4 }, { label = "Bought", w = 2, right = true },
				{ label = "Sold", w = 2, right = true }, { label = "Profit", w = 3, right = true } }, rows = kinds } }
		end
		for _, x in ipairs(fr.items or {}) do
			if (x.profit or 0) < 0 then
				items[#items + 1] = { item = x.item, title = "Lost on " .. name(x.item), sub = string.format("Bought %d, sold %d", x.bought, x.sold), value = gain(x.profit) }
			end
		end
	else
		items[#items + 1] = { text = "Nothing bought to resell yet. Flip, Snipe and vendor-flip buys show here once they sell or expire." }
	end
	local f = d.plan.flips
	items[#items + 1] = { header = "AH flips", note = f and f.at and ("from the AH data at " .. date("%H:%M", f.at)) or nil }
	if not (f and f.list and #f.list > 0) then items[#items + 1] = { text = "None in the last AH data." } end
	-- an AH or hold flip as a table row: item, how many, buy under, resells, a day, profit
	local FLIP_COLS = { { label = "Item", w = 5 }, { label = "Qty", w = 1, right = true }, { label = "Buy under", w = 2, right = true },
		{ label = "Resells", w = 2, right = true }, { label = "A day", w = 1, right = true }, { label = "Profit", w = 2, right = true } }
	local function flipRow(x, dim, note)
		return { item = x.item, dim = dim, cells = { name(x.item), tostring(x.qty or 0), ns.UI.PlainShort(x.max or 0),
			ns.UI.PlainShort(x.sell or 0), tostring(x.spd or ""), gain(x.profit) },
			sort = { name(x.item), x.qty or 0, x.max or 0, x.sell or 0, tonumber(x.spd) or 0, x.profit or 0 },
			tip = { note, ns.UI.Plain(clickHint("flip") or "") }, onClick = function() stepClick("flip") end }
	end
	if f and f.list and #f.list > 0 then
		local rows = {}
		for _, x in ipairs(f.list) do rows[#rows + 1] = flipRow(x, false, "Buy under the price, resell at what it sells for.") end
		items[#items + 1] = { table = { cols = FLIP_COLS, rows = rows } }
	end
	if f and f.hold and #f.hold > 0 then
		local on = ns.HoldsOn()
		items[#items + 1] = { header = "Hold flips", note = on and "30%+ under what it sells for over time; may sit a while"
			or "paused" }
		if not on then
			items[#items + 1] = { title = "Turn hold flips back on", sub = "Paused, with gear snipes: they tie up gold for days. " ..
				"Quick flips, snipes of trade goods and resets are still on.", click = "Click: turn them on.",
				onClick = function()
					ns.db.settings.holds = true
					if ns.AHInvalidate then ns.AHInvalidate("flip") end
					if ns.RefreshDetails then ns.RefreshDetails() end
				end }
		end
		local rows = {}
		for _, x in ipairs(f.hold) do
			rows[#rows + 1] = flipRow(x, (not on) or ns.FlipChecked(x.item, x.max), on and "A hold flip: it may take a few days to sell." or "Paused.")
		end
		items[#items + 1] = { table = { cols = FLIP_COLS, rows = rows } }
	end
	local vf = d.plan.vendorFlips
	items[#items + 1] = { header = "Vendor flips", note = "limited stock: buy from the vendor, sell on the AH" }
	if not (vf and #vf > 0) then items[#items + 1] = { text = "None found." } end
	local reach, later = {}, {}
	for _, v in ipairs(vf or {}) do
		local where = ns.UI.Plain(ns.VendorFlipWhere(v) or "?")
		local far = where:find("%+ zone%)") ~= nil   -- "(level 55+ zone)": above your level for now
		local list = far and later or reach
		if #list < (far and 6 or 10) then
			list[#list + 1] = { item = v.item, dim = far, cells = { name(v.item), ns.UI.PlainShort(v.buy or 0), where,
				tostring(v.spd or ""), gain(v.profit) }, sort = { name(v.item), v.buy or 0, where, tonumber(v.spd) or 0, v.profit or 0 },
				tip = { "Buy it from the vendor, sell it on the AH.", "Where: " .. where } }
		end
	end
	local VF_COLS = { { label = "Item", w = 5 }, { label = "Buy", w = 2, right = true }, { label = "Where", w = 4 },
		{ label = "A day", w = 1, right = true }, { label = "Profit", w = 2, right = true } }
	if #reach > 0 then items[#items + 1] = { table = { cols = VF_COLS, rows = reach } } end
	if #later > 0 then
		items[#items + 1] = { header = "Later", note = "vendors in zones above your level" }
		items[#items + 1] = { table = { cols = VF_COLS, rows = later } }
	end
	ns.BlizzardCredit(items)
	return items
end

-- the crafting notes among the flags: "Newly profitable", "Worth learning", "Don't smelt" (Crafting's table)
local CRAFT_NOTES = { { "^Newly profitable: ", "newly profitable" }, { "^Worth learning: ", "worth learning" }, { "^Don't smelt: ", "don't smelt" } }
function ns.CraftNoteKind(plain)
	for _, k in ipairs(CRAFT_NOTES) do if plain:find(k[1]) then return k[2], k[1] end end
	return nil
end
-- Details > Crafting's notes as a table: the craft, what it makes each, the note; the most first
function ns.CraftNoteItems()
	local rows = {}
	for _, f in ipairs(ns.data and ns.data.plan and ns.data.plan.flags or {}) do
		local plain = ns.UI.Plain(f)
		local kind, pat = ns.CraftNoteKind(plain)
		if kind then
			local rest = plain:gsub(pat, "")
			local what, money, more = rest:match("^(.-) %(([+-]?[^,%)]-) each,? ?(.-)%)$")
			local c = money and ns.ParseMoney and ns.ParseMoney((money:gsub("^%+", ""))) or 0
			rows[#rows + 1] = { cells = { what or rest, money or "", kind .. ((more and more ~= "") and (" · " .. more) or "") },
				sort = { what or rest, c or 0, kind }, tip = { what or rest, plain } }
		end
	end
	if #rows == 0 then return {} end
	table.sort(rows, function(a, b) return (a.sort[2] or 0) > (b.sort[2] or 0) end)
	return { { header = "Crafting notes", note = "from today's prices: click a column to sort" },
		{ table = { cols = { { label = "Craft", w = 6 }, { label = "Each", w = 2, right = true }, { label = "Note", w = 5 } }, rows = rows } } }
end

-- Raid prep (wowgold.raidprep), on the Market tab: raid consumables to watch before raids open, with a verdict each.
-- 2026-11-15 the advice scorecard flipped "falling": a 10%+ drop has tended to bounce, so it's a dip to buy or hold
local RAID_PILL = { buy = { "stock up", "good" }, watch = { "watch", "mute" }, falling = { "dipped", "info" }, risen = { "risen: wait", "warn" } }
local SUPPLY_PILL = { sell = { "sell as you go", "warn" }, hold = { "dipped: hold", "info" }, watch = { "watch", "info" }, wait = { "wait", "mute" },
	risen = { "risen: sell", "good" } }
local SUPPLY_TIP = {
	risen = "Up 10%+ in 2 days. Rises like this have mostly fallen back the next day (the advice scorecard): sell what you have into it.",
	sell = "A leveling mat: sell what you gather as you go rather than holding it for raids.",
	hold = "Down 10%+ lately. Dips like this have bounced more often than not (the advice scorecard): hold what you have a day rather than sell into it.",
	watch = "Raid crafts use it. Steady for now: keep an eye on it as Dec 9 gets closer; the hourly snapshots will show any rise.",
	wait = "Fire resistance gear. Molten Core has no date on Forever, so the Classic fire rush isn't due yet: don't stock it with mount gold.",
}

-- a raid mat falling 5%+ a day over the week (wowgold.raidprep.slide) isn't held for raid week: holding it loses money
local function SLIDE_TIP(s)
	return string.format("Still falling, %d%% a day over the last week: Goldfang doesn't hold it for raid week (holding an item "
		.. "that keeps falling loses money), so it goes on the Post list as usual.", math.floor(s * 100 + 0.5))
end

function ns.RaidPrepItems(items, a)
	local r = ns.data and ns.data.plan and ns.data.plan.raid
	if not r then return end
	if not r.error and ns.RaidWatch then r = ns.RaidWatch() or r end   -- (the phase by the game's clock)
	if r.error then
		items[#items + 1] = { header = "Raid prep" }
		items[#items + 1] = { text = "|cffe06060Raid prep unavailable: " .. r.error .. "|r" }
		return
	end
	if not ((r.list and #r.list > 0) or (r.supply and #r.supply > 0)) then return end
	local ph = r.phase
	local PHASE_NOTE = { before = "raids open %s", week = "raids open %s: hold your raid mats for it",
		open = "raid week: post once they're up on their pre-raid price", after = "raid week is over" }
	local days = math.max(0, (ph and ph.days) or r.days or 0)
	local when = days == 1 and "tomorrow" or string.format("in %d days", days)
	items[#items + 1] = { header = "Raid prep", note = string.format(PHASE_NOTE[ph and ph.name or "before"] or "raids open %s", when) }
	if ph then
		-- the dates, one line each (2026-11-28: "stock X now, sell Y on these days")
		local opens, week = ph.opens or "Dec 9", (ph.holdFrom and ph.holdTo) and (ph.holdFrom .. " to " .. ph.holdTo) or "the week before"
		if ph.name == "before" or ph.name == "week" then
			local buys = 0
			for _, x in ipairs(r.list or {}) do if x.verdict == "buy" then buys = buys + 1 end end
			items[#items + 1] = { text = string.format("|cff8d8b85Until %s: buy what says \"stock up\"%s.|r", ph.buyBy or "Dec 7",
				buys > 0 and " below" or " (none today: nothing is cheap enough to stock yet)") }
			items[#items + 1] = { text = string.format("|cff8d8b85%s: Goldfang keeps your raid mats off the Post list, "
				.. "except any still falling 5%%+ a day (holding those loses money).|r", (week:gsub("^%l", string.upper))) }
		end
		if ph.name ~= "after" then
			items[#items + 1] = { text = string.format("|cff8d8b85From %s: post each once it's 10%%+ over its pre-raid price (its median AH price, %s%s). "
				.. "On %s, post what's left whatever the price.|r", opens, week, r.baseLocked and ", settled" or "; so far, this week's",
				ph.sellUntil or "Dec 23") }
		end
	end
	if r.noHistory then
		items[#items + 1] = { text = "|cffe0a040No price history for this auction house yet, only today's prices: "
			.. "no stock-up, dip or rise calls, and no pre-raid price.|r" }
	end
	for _, n in ipairs(r.notes or {}) do items[#items + 1] = { text = "|cff8d8b85" .. n .. "|r" } end
	-- what moved 15%+ against its pre-raid price
	if r.moves and #r.moves > 0 then
		items[#items + 1] = { header = "Moves", note = "against the pre-raid price" }
		for _, m in ipairs(r.moves) do
			local up = (m.move or 0) >= 0
			items[#items + 1] = { item = m.item, title = name(m.item), showItem = true,
				sub = string.format("now %s · pre-raid %s%s", ns.UI.Plain(ns.Money(m.now or 0)), ns.UI.Plain(ns.Money(m.base or 0)),
					m.held and string.format(" · you hold %d", m.held) or ""),
				pill = string.format("%+d%%", math.floor((m.move or 0) * 100 + 0.5)), pillStyle = up and "good" or "warn" }
		end
	end
	-- what you gather or make (2026-11-14 research): sell levelling mats as you go, watch raid mats (fire mats too,
	-- since 2026-11-28), wait on fire resistance gear
	if r.supply and #r.supply > 0 then
		items[#items + 1] = { header = "What you supply", note = "your mats, as raids get closer" }
		for _, x in ipairs(r.supply) do
			local v = SUPPLY_PILL[x.verdict] or { x.verdict or "", "mute" }
			local parts = { "Now " .. ns.UI.Plain(ns.Money(x.now or 0)) }
			if x.base and r.baseLocked then parts[#parts + 1] = string.format("%+d%% on pre-raid", math.floor((x.move or 0) * 100 + 0.5)) end
			if x.trend then parts[#parts + 1] = string.format("%+d%% this week", math.floor(x.trend * 100 + 0.5)) end
			if x.held then parts[#parts + 1] = string.format("you hold %d", x.held) end
			if x.slide and ph and ph.name == "week" then parts[#parts + 1] = "still falling: not held" end
			local tip = SUPPLY_TIP[x.verdict]
			if x.slide then tip = (tip and tip .. "\n" or "") .. SLIDE_TIP(x.slide) end
			items[#items + 1] = { item = x.item, title = name(x.item), sub = table.concat(parts, " · ") .. " · " .. (x.who or ""),
				pill = v[1], pillStyle = v[2], showItem = true, dim = x.verdict == "wait", tip = tip }
		end
	end
	if not (r.list and #r.list > 0) then return end
	items[#items + 1] = { header = "Raid consumables", note = "level 45+, the most traded" }
	local g = a and a.goal
	if g and (g.pct or 0) < 1 then
		items[#items + 1] = { text = "|cff8d8b85The mount comes first: stock up only with gold you won't need for it. " ..
			"Stock up = flat, or dipped (dips have tended to bounce), and well under what it sells for here; risen = up 10%+ in 2 days, "
			.. "and rises have mostly fallen back, so wait.|r" }
	end
	for _, x in ipairs(r.list) do
		local v = RAID_PILL[x.verdict] or { x.verdict or "", "mute" }
		local parts = { "Now " .. ns.UI.Plain(ns.Money(x.now or 0)) }
		if x.low and x.low < (x.now or 0) then parts[#parts + 1] = "low " .. ns.UI.Plain(ns.Money(x.low)) end
		if x.base and r.baseLocked then parts[#parts + 1] = string.format("%+d%% on pre-raid", math.floor((x.move or 0) * 100 + 0.5)) end
		parts[#parts + 1] = "sells ~" .. ns.UI.Plain(ns.Money(x.sale or 0))
		local tip = {}
		if x.trend then tip[#tip + 1] = string.format("AH price %+d%% over the last week of snapshots.", math.floor(x.trend * 100 + 0.5)) end
		tip[#tip + 1] = string.format("Sells ~%s here, ~%s a day (region-wide, or your auction house's lately if that's more).",
			ns.UI.Plain(ns.Money(x.sale or 0)), x.spd or 0)
		if x.high then tip[#tip + 1] = string.format("Range this week: %s to %s.", ns.UI.Plain(ns.Money(x.low or 0)), ns.UI.Plain(ns.Money(x.high))) end
		if x.make then
			tip[#tip + 1] = string.format("%s makes it from skill %s (%s: %d).", x.make.prof, x.make.skill or "?", x.make.who or "you", x.make.you or 0)
		end
		if x.base then
			tip[#tip + 1] = r.baseLocked and string.format("Pre-raid price %s (median of the 7 days before raids open).", ns.UI.Plain(ns.Money(x.base)))
				or string.format("Median of the last 7 days: %s (on Dec 9 the week before becomes its pre-raid price).", ns.UI.Plain(ns.Money(x.base)))
		end
		if x.sell == "now" then tip[#tip + 1] = "Raid week: up on its pre-raid price, post it now."
		elseif x.sell == "wait" then tip[#tip + 1] = "Raid week: not up on its pre-raid price yet, hold a few days." end
		if x.slide then tip[#tip + 1] = SLIDE_TIP(x.slide)
		elseif x.held then tip[#tip + 1] = string.format("You hold %d: keep them for raid week.", x.held) end
		if x.verdict == "buy" then
			tip[#tip + 1] = string.format("Stock up: buy %d for ~%s; at today's price that's +%s once they sell. A guess that " ..
				"raid demand holds the price, not a forecast.", x.qty or 0, ns.UI.Plain(ns.Money(x.cost or 0)), ns.UI.Plain(ns.Money(x.profit or 0)))
		end
		if x.dip then
			tip[#tip + 1] = "Dipped 10%+ lately: after drops like this the price has more often bounced than kept falling, so a dip is a time to buy, not to wait."
		end
		if x.rise then
			tip[#tip + 1] = string.format("Up %d%% in 2 days: rises like this have mostly fallen back the next day, so wait to buy; if you hold some, sell into it.",
				math.floor(x.rise * 100 + 0.5))
		end
		items[#items + 1] = { item = x.item, title = name(x.item) .. ((x.verdict == "buy" and x.qty) and (" x" .. x.qty) or ""),
			sub = table.concat(parts, " · ") .. (x.make and string.format(" · your %s at %s", x.make.prof, x.make.skill or "?") or "")
				.. (x.held and string.format(" · you hold %d", x.held) or "")
				.. ((x.slide and ph and ph.name == "week") and " · still falling: not held" or ""),
			value = x.verdict == "buy" and gain(x.profit) or nil, pill = v[1], pillStyle = v[2], showItem = true,
			tip = table.concat(tip, "\n") }
	end
end


P.flipsItems = flipsItems
P.marketItems = marketItems
