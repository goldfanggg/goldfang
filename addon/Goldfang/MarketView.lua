-- Details > Market and Flips: market moves, flips and vendor flips, raid prep.
local _, core = ...
core.LaterFile("MarketView", "BlizzardCredit BestWaysItems BestGoldForTimeItems CraftNoteKind CraftNoteItems RaidPrepItems P.flipsItems P.marketItems CraftSellItems", [==[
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
local FLIP_MINS = 3
function ns.BestWaysItems(items)
	local a = ns.data and ns.data.plan and adviceFor(ns.PlayerName())
	if not (a and a.options and #a.options > 0) then return end
	items[#items + 1] = { header = "Best ways to make gold now", note = "ranked for your goal" }
	-- (a profession today's steps already level: what you hold is counted there. 2026-12-23, the advice review: "Level
	-- Tailoring to 75 · nothing to buy" above "Level Tailoring to 75 as an investment, ~99s of mats up front")
	local told = {}
	for _, s in ipairs(ns.summaryModel and ns.summaryModel.steps or {}) do
		local prof = tostring(s.meta and s.meta.key or ""):match("^prof:(%a[%a ]-)%d*$")
		if prof then told[prof] = true end
	end
	for _, o in ipairs(a.options) do
		-- (the goods to sell are the bank and post steps above, by what your crafts and other characters need today: the
		-- companion's count had the ore a climb smelts in it. 2026-12-23, the advice review)
		-- (nor flips that pay less than the few minutes they take: "best ways to make gold now: +11s 97c" to a level 60
		-- with 288g. They stay on the Flip tab. 2026-12-23, the advice review)
		local small = o.key == "flip" and (not o.gold or o.gold < FLIP_MINS * ns.MinuteWorth())
		if o.key ~= "sell" and not small and not told[tostring(o.key):match("^invest:(.+)$") or ""] then
		local v = PILL_VERDICT[o.verdict] or { o.verdict or "", "mute" }
		local first = (o.why or ""):match("^(.-%.)%s") or o.why
		items[#items + 1] = { title = o.title, sub = first, pill = v[1], pillStyle = v[2], value = ns.OptionValue(o) ~= "" and ns.OptionValue(o) or nil,
			tip = o.why, tipTitle = o.title }
		end
	end
	if not items[#items].title then items[#items] = nil end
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

-- the crafts to sell, their shopping list and mail, and your other characters' (also Professions > Crafting without the
-- companion: AddonOnlyPages.lua)
function ns.CraftSellItems(me, money)
	local items, p = {}, ns.BuildPlan(money, me, have)
	items[#items + 1] = { header = "Crafts for " .. me }
	local old = ns.PlanOld()
	if #p.crafts == 0 then items[#items + 1] = { text = old and string.format("The companion's prices are %d days old, too old to " ..
		"craft by. Start it, then type /reload.", old) or me .. " knows no profitable crafts right now." } end
	-- (your reserve covering all you have said "Not in budget (mats ~38c per craft)" and "0c of your 0c budget" to someone
	-- with 29g, and not why. 2026-12-24, the play review)
	local kept = (p.budget or 0) == 0 and (money or 0) > 0 and ns.Reserve() > 0
	for _, e in ipairs(p.crafts) do
		local c, sub, dim = e.c, nil, false
		if e.n > 0 then
			sub = string.format("Make %d", e.n)
		elseif e.skip then
			sub, dim = "Skip: " .. e.skip, true
		else
			sub, dim = string.format(kept and "Your reserve covers all your gold (mats ~%s per craft)" or "Not in budget (mats ~%s per craft)",
				ns.UI.Plain(ns.Money(e.fullCost or 0))), true
		end
		items[#items + 1] = { item = c.item, title = ns.CraftName(c), sub = sub, value = gain(math.floor((e.gain or c.profit or 0) + 0.5)) .. " a craft", dim = dim, tip = sub }
	end
	items[#items + 1] = { header = "Shopping list", note = kept and string.format("nothing, you keep %s back", ns.UI.Plain(ns.Money(ns.Reserve())))
		or string.format("%s of your %s budget", ns.UI.Plain(ns.Money(p.spent or 0)), ns.UI.Plain(ns.Money(p.budget or 0))) }
	if #p.buy == 0 then items[#items + 1] = { text = kept and string.format("All your gold is inside your reserve, so nothing is bought for these crafts. "
		.. "Change it in %s.", ns.SettingPath("money", "Reserve")) or "Nothing to buy for these crafts. What a climb needs is in its own steps." } end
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
		items[#items + 1] = { header = "Your others' crafts that pay", note = "log in to them to make these" }
		local by, order = {}, {}
		for _, c in ipairs(p.others) do
			local who = c.who or "?"
			if not by[who] then by[who], order[#order + 1] = {}, who end
			if #by[who] < 3 then table.insert(by[who], string.format("%s +%s", ns.CraftName(c), ns.UI.Plain(ns.Money(c.profit)))) end
		end
		for _, who in ipairs(order) do items[#items + 1] = { title = who, sub = table.concat(by[who], ", "), icon = "Interface\\Icons\\INV_Misc_GroupNeedMore" } end
	end
	return items
end

local function marketItems(me, money)
	local items, a = ns.CraftSellItems(me, money), adviceFor(me)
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
		if g > 0 then return s > 0 and string.format("%sg %ds", ns.Commas(g), s) or (ns.Commas(g) .. "g") end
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
	items[#items + 1] = { header = "AH flips", note = f and f.at and ("from the AH data " .. ns.Ago(f.at)) or nil }
	if not (f and f.list and #f.list > 0) then items[#items + 1] = { text = ns.otherHouse and ns.NoFlipsHere() or (f and f.at) and
		"None in the last AH data." or "No flips have come in yet. The companion looks for them once you've clicked Scan prices at your " ..
		"auction house. Snipe, on the auction house panel, looks through every listing now." } end
	-- an AH or hold flip as a table row: item, how many, buy under, resells, a day, profit
	local FLIP_COLS = { { label = "Item", w = 5 }, { label = "Qty", w = 1, right = true }, { label = "Buy under", w = 2, right = true },
		{ label = "Resells", w = 2, right = true }, { label = "A day", w = 1, right = true }, { label = "Profit", w = 2, right = true } }
	local function flipRow(x, dim, note)
		local thin = ns.ThinPrice(x.item, false, x.spd)
		if thin then note = note .. " " .. thin:sub(1, 1):upper() .. thin:sub(2) .. ", so it may sit or sell for less." end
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
	local vf = ns.VendorFlipList()
	items[#items + 1] = { header = "Vendor flips", note = "limited stock: buy from the vendor, sell on the AH" }
	if #vf == 0 then
		local old = ns.PlanOld()
		items[#items + 1] = { text = old and string.format("The companion's prices are %d days old: too old to buy by.", old) or "None found." }
	end
	local reach, later = {}, {}
	for _, v in ipairs(vf or {}) do
		local where = ns.UI.Plain(ns.VendorFlipWhere(v) or "?")
		local far = where:find("%+ zone%)") ~= nil   -- "(level 55+ zone)": above your level for now
		local list = far and later or reach
		if #list < (far and 6 or 10) then
			-- (its header says they're above your level: the level itself, "(55+)", so it fits)
			list[#list + 1] = { item = v.item, dim = far, cells = { name(v.item), ns.UI.PlainShort(v.buy or 0),
				(where:gsub("%(level (%d+%+) zone%)", "(%1)")),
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
			local what, money, more = rest:match("^(.-) %(([+-]?%d[%d,gsc ]-) each,? ?(.-)%)$")
			-- ("Silver Bar: Silver Ore sells for 2s more a bar. ...": the bar, and the rest as its note. 2026-12-24: all of it
			-- was the craft's name, cut at the column)
			if not what then
				local w, ore, less = rest:match("^(.-): (.-) sells for (.-) more a bar")
				if w then what, money, kind = w, "-" .. less, "don't smelt: " .. ore .. " pays more" end
			end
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
local SUPPLY_PILL = { sell = { "sell as you go", "warn" }, hold = { "down 2 days: hold", "info" }, watch = { "watch", "info" }, wait = { "wait", "mute" },
	risen = { "up 2 days: sell", "good" } }
local SUPPLY_TIP = {
	risen = "Up 10%+ in 2 days. Rises like this have mostly fallen back the next day (the advice scorecard): sell what you have into it.",
	sell = "A leveling mat: sell what you gather as you go rather than holding it for raids.",
	hold = "Down 10%+ lately. Dips like this have bounced more often than not (the advice scorecard): hold what you have a day rather than sell into it.",
	watch = "Raid crafts use it. Steady for now: keep an eye on it as Dec 9 gets closer; the hourly snapshots will show any rise.",
	watchOpen = "Raid crafts use it. Steady for now: the hourly snapshots will show any rise.",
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
		open = "raid week: post once they're up on their pre-raid price", after = "the raids are open, and their first weeks are over" }
	local days = math.max(0, (ph and ph.days) or r.days or 0)
	local when = days == 1 and "tomorrow" or string.format("in %d days", days)
	items[#items + 1] = { header = "Raid prep", note = string.format(PHASE_NOTE[ph and ph.name or "before"] or "raids open %s", when) }
	-- (back after weeks away: "Now 16s 98c, risen: sell" at three-week-old prices. 2026-12-22, the product review)
	local old = ns.PlanOld()
	if old then
		items[#items + 1] = { text = string.format("|cffe0a040These prices are %d days old: too old to buy or sell by. "
			.. "Start the companion, then type /reload.|r", old) }
	end
	local OLD = { "old price", "mute" }
	if ph then
		-- the dates, one line each (2026-11-28: "stock X now, sell Y on these days")
		local opens, week = ph.opens or "Dec 9", (ph.holdFrom and ph.holdTo) and (ph.holdFrom .. " to " .. ph.holdTo) or "the week before"
		if ph.name == "before" or ph.name == "week" then
			local buys = 0
			local saving = a and a.goal and (a.goal.pct or 0) < 1
			for _, x in ipairs(r.list or {}) do if x.verdict == "buy" then buys = buys + 1 end end
			items[#items + 1] = { text = string.format("|cff8d8b85Until %s: buy what says \"stock up\"%s.|r", ph.buyBy or "Dec 7",
				buys > 0 and (saving and ", once your mount is paid for" or " below") or " (none today: nothing is cheap enough to stock yet)") }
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
				sub = string.format((old and "then" or "now") .. " %s · pre-raid %s%s", ns.UI.Plain(ns.Money(m.now or 0)), ns.UI.Plain(ns.Money(m.base or 0)),
					m.held and string.format(" · you hold %d", m.held) or ""),
				pill = string.format("%+d%%", math.floor((m.move or 0) * 100 + 0.5)), pillStyle = up and "good" or "warn" }
		end
	end
	-- what you gather or make (2026-11-14 research): sell levelling mats as you go, watch raid mats (fire mats too,
	-- since 2026-11-28), wait on fire resistance gear
	if r.supply and #r.supply > 0 then
		local keep, keptFor = {}, {}
		if ns.CraftKeep then keep, keptFor = ns.CraftKeep(ns.PlayerName()) end
		items[#items + 1] = { header = "What you supply", note = "mats that raiders and crafters use" }
		for _, x in ipairs(r.supply) do
			local v = old and OLD or SUPPLY_PILL[x.verdict] or { x.verdict or "", "mute" }
			local parts = { (old and "Then " or "Now ") .. ns.UI.Plain(ns.Money(x.now or 0)) }
			if x.base and r.baseLocked then parts[#parts + 1] = string.format("%+d%% on pre-raid", math.floor((x.move or 0) * 100 + 0.5)) end
			if x.trend then parts[#parts + 1] = string.format("%+d%% this week", math.floor(x.trend * 100 + 0.5)) end
			if x.held then parts[#parts + 1] = string.format("you hold %d", x.held) end
			if x.slide and ph and ph.name == "week" then parts[#parts + 1] = "still falling: not held" end
			local tip = SUPPLY_TIP[x.verdict]
			if x.verdict == "watch" and ph and (ph.name == "open" or ph.name == "after") then tip = SUPPLY_TIP.watchOpen end
			if x.slide then tip = (tip and tip .. "\n" or "") .. SLIDE_TIP(x.slide) end
			-- (what a climb of yours keeps isn't one to sell: "risen: sell" beside the Post tab's "Kept for Blacksmithing: Iron
			-- Ore 29". 2026-12-24, the play review)
			if (x.held or 0) > 0 and keptFor and keptFor[x.item] and (keep[x.item] or 0) >= x.held and (v == SUPPLY_PILL.sell or v == SUPPLY_PILL.risen) then
				v, tip = { "kept", "mute" }, ns.ClimbWords(keptFor[x.item]) .. " still needs it."
			end
			items[#items + 1] = { item = x.item, title = name(x.item), sub = table.concat(parts, " · ") .. " · " .. (x.who or ""),
				pill = v[1], pillStyle = v[2], showItem = true, dim = x.verdict == "wait", tip = tip }
		end
	end
	if not (r.list and #r.list > 0) then return end
	items[#items + 1] = { header = "Raid consumables", note = "level 45+, the most traded" }
	local g = a and a.goal
	-- what you could spend on it: nothing while you save for the mount, else what's over your reserve ("Elixir of the
	-- Mongoose x222, stock up, +24g 70s": 85g of them, to a priest with 30g saving for a mount. 2026-12-24, the play review)
	local spare = (g and (g.pct or 0) < 1) and 0 or math.max(0, (GetMoney and GetMoney() or 0) - ns.Reserve())
	if g and (g.pct or 0) < 1 then
		items[#items + 1] = { text = "|cff8d8b85The mount comes first: stock up only with gold you won't need for it. " ..
			"Stock up = flat, or dipped (dips have tended to bounce), and well under what it sells for here; risen = up 10%+ in 2 days, "
			.. "and rises have mostly fallen back, so wait.|r" }
	end
	for _, x in ipairs(r.list) do
		local v = old and OLD or RAID_PILL[x.verdict] or { x.verdict or "", "mute" }
		local n = x.verdict == "buy" and math.min(x.qty or 0, (x.now or 0) > 0 and math.floor(spare / x.now) or 0) or 0
		if x.verdict == "buy" and n < 1 and not old then v = { "cheap now", "info" } end
		local parts = { (old and "Then " or "Now ") .. ns.UI.Plain(ns.Money(x.now or 0)) }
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
			tip[#tip + 1] = n < 1 and (g and (g.pct or 0) < 1 and "Cheap enough to stock up on, but your gold is for the mount first."
				or "Cheap enough to stock up on, but you have no gold over your reserve for it.")
				or string.format("Stock up: buy %d for ~%s; at today's price that's +%s once they sell. A guess that " ..
				"raid demand holds the price, not a forecast.", n, ns.UI.Plain(ns.Money(n * (x.now or 0))),
				ns.UI.Plain(ns.Money((x.profit or 0) * n / math.max(1, x.qty or 1))))
		end
		if x.dip then
			tip[#tip + 1] = "Dipped 10%+ lately: after drops like this the price has more often bounced than kept falling, so a dip is a time to buy, not to wait."
		end
		if x.rise then
			tip[#tip + 1] = string.format("Up %d%% in 2 days: rises like this have mostly fallen back the next day, so wait to buy; if you hold some, sell into it.",
				math.floor(x.rise * 100 + 0.5))
		end
		items[#items + 1] = { item = x.item, title = name(x.item) .. (n > 0 and (" x" .. n) or ""),
			sub = table.concat(parts, " · ") .. (x.make and string.format(" · made with %s %s", x.make.prof, x.make.skill or "?") or "")
				.. (x.held and string.format(" · you hold %d", x.held) or "")
				.. ((x.slide and ph and ph.name == "week") and " · still falling: not held" or ""),
			value = not old and n > 0 and gain((x.profit or 0) * n / math.max(1, x.qty or 1)) or nil, pill = v[1], pillStyle = v[2], showItem = true,
			tip = table.concat(tip, "\n") }
	end
end


P.flipsItems = flipsItems
P.marketItems = marketItems
]==])
