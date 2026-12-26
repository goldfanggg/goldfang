-- Details > Review: the week in review and the stats (wowgold.stats, wowgold.review).
local _, core = ...
core.LaterFile("Review", "ScorecardItems ReviewTab SetReviewTab ReviewPage P.statsItems P.weekItems", [==[
local _, ns = ...
local P = ns.P
local name, RED_C, gain = P.name, P.RED_C, P.gain
-- Stats (wowgold.stats; 2026-11-15: "there's a web based dashboard, can that be built in game?"): the dashboard's
-- tables and charts, precomputed by the pipeline. Gold over time, what you hold, selling, price movers, crafting
-- margins (click one for its profit by day), sessions, gathering and gold per /played hour.
local function statPct(x) return string.format("%+d%%", math.floor((x or 0) * 100 + 0.5)) end
local statShort = ns.UI.PlainShort
local function statCoin(c)
	if not c then return nil end
	return (c < 0 and RED_C or "") .. ns.UI.Coin(c, true) .. (c < 0 and "|r" or "")
end

local function statsItems(me)
	local st = ns.data.plan.stats
	if not st then return { { text = "No stats yet: the Goldfang companion adds them on its next run." } } end
	if st.error then return { { text = RED_C .. "Stats unavailable: " .. st.error .. "|r" } } end
	local items = {}
	local function failed(part, label)
		if type(part) == "table" and part.error then
			items[#items + 1] = { text = RED_C .. label .. " unavailable: " .. part.error .. "|r" }
			return true
		end
	end

	-- gold over time, all characters (this ruleset's: the companion builds each ruleset's Stats from its own)
	local g = st.gold or {}
	items[#items + 1] = { header = "Gold", note = ns.CharactersLabel() }
	if not failed(g, "Gold") then
		local s = g.series or {}
		if #s >= 2 then
			local vals, lo, hi = {}, s[1].c, s[1].c
			for i, p in ipairs(s) do vals[i] = p.c; lo, hi = math.min(lo, p.c), math.max(hi, p.c) end
			local first, last = s[1], s[#s]
			items[#items + 1] = { title = "Gold across your characters", chart = { kind = "line", values = vals, color = { 1, 0.82, 0.3 },
				top = statShort(hi), bottom = statShort(lo), left = date("%b %d", first.t), right = date("%b %d", last.t) },
				tip = string.format("%s on %s, %s on %s.", statShort(first.c), date("%b %d", first.t), statShort(last.c), date("%b %d %H:%M", last.t)) }
		end
		-- (each character's gold is on Characters, 2026-12-11, the cross-check: it was here as well)
		items[#items + 1] = { title = "Each character's gold", sub = "Details > Characters", icon = "Interface\\Icons\\INV_Misc_GroupNeedMore",
			click = "Click: Details > Characters.", onClick = function() if ns.ShowDetails then ns.ShowDetails("characters") end end }
	end

	-- what you hold
	local inv = st.inventory or {}
	local held = {}
	for _, c in ipairs(type(inv.chars) == "table" and inv.chars or {}) do
		if ns.SameRuleset(c.char) then held[#held + 1] = c end   -- (2026-11-27: your ruleset's characters, ns.Ruleset)
	end
	if not failed(inv, "Holdings") and #held > 0 then
		local total = 0
		for _, c in ipairs(held) do total = total + (c.v or 0) end
		items[#items + 1] = { header = "What you hold", note = statShort(total) .. " at what it sells for" }
		-- (a table since 2026-12-10, docs/ui-review-plan.md step 2: where each character's goods are, lined up)
		local function cell(v) return (v or 0) > 0 and statShort(v) or "-" end
		local rows = {}
		for _, c in ipairs(held) do
			rows[#rows + 1] = { cells = { c.char:match("^[^-]+"):gsub("%s+$", ""), cell(c.bags), cell(c.bank), cell(c.mail), cell(c.ah), statShort(c.v or 0) },
				sort = { c.char, c.bags or 0, c.bank or 0, c.mail or 0, c.ah or 0, c.v or 0 } }
		end
		items[#items + 1] = { table = { cols = { { label = "Character", w = 3 }, { label = "Bags", w = 2, right = true },
			{ label = "Bank", w = 2, right = true }, { label = "Mail", w = 2, right = true }, { label = "On the AH", w = 2, right = true },
			{ label = "All", w = 2, right = true } }, rows = rows } }
		if inv.top and #inv.top > 0 then
			local top = {}
			for _, x in ipairs(inv.top) do
				top[#top + 1] = { item = x.item, cells = { name(x.item), tostring(x.qty or 0), statShort(x.v or 0) },
					sort = { name(x.item), x.qty or 0, x.v or 0 } }
			end
			items[#items + 1] = { header = "Your most valuable goods", note = "on all your characters, at what they sell for" }
			items[#items + 1] = { table = { cols = { { label = "Item", w = 5 }, { label = "How many", w = 2, right = true },
				{ label = "Worth", w = 2, right = true } }, rows = top } }
		end
	end

	-- selling
	local sl = st.selling or {}
	if not failed(sl, "Selling") then
		items[#items + 1] = { header = "Selling", note = sl.hours and string.format("median %.1f h from post to sale (%d sales)", sl.hours, sl.sales or 0) or nil }
		for _, x in ipairs(sl.items or {}) do
			local r = x.rate or 0
			items[#items + 1] = { item = x.item, title = name(x.item), showItem = true,
				sub = string.format("sold %d · expired %d · canceled %d", x.sold or 0, x.exp or 0, x.can or 0),
				value = ns.UI.Coin(x.rev or 0, true), pill = string.format("%d%% sold", math.floor(r * 100 + 0.5)),
				pillStyle = r >= 0.6 and "good" or r >= 0.3 and "warn" or "bad" }
		end
		local any = false
		for _, k in ipairs({ { "by_hour", "By hour of day" }, { "by_dow", "By day of week" } }) do
			local v = sl[k[1]]
			if v and #v > 0 then
				any = true
				local labels = sl[k[1] .. "_labels"] or {}
				items[#items + 1] = { title = k[2] .. " (est. value sold on the AH)", chart = { kind = "bars", values = v, color = { 0.45, 0.62, 0.95 },
					left = labels[1], right = labels[#labels] }, tip = "When the AH sells the most: post just before the busy hours." }
			end
		end
		if not any then
			items[#items + 1] = { text = string.format("The best hour and day to post show after 7 days of AH snapshots (%.1f so far).", sl.span or 0) }
		end
	end

	-- the ledger: recent transactions (your AH addon's, then Goldfang's own, plus anything since the companion's last run) and profit
	local led = st.ledger or {}
	if not failed(led, "Ledger") then
		local recent = {}
		local since = ns.ReadUntil()
		local me = ns.CharKey and ns.CharKey() or ""
		for _, p in ipairs(ns.db and ns.db.purchases or {}) do
			if (p.t or 0) > since then recent[#recent + 1] = { t = p.t, k = (p.s == "vendor" or p.s == "merchant") and "vendor buy" or "buy", item = p.i, qty = p.q, unit = p.u, char = (p.c or ""):match("^(.-) %- ") , new = true } end
		end
		for _, v in ipairs(ns.db and ns.db.vendorSales or {}) do
			if (v.t or 0) > since then recent[#recent + 1] = { t = v.t, k = "vendor sale", item = v.i, qty = v.q, unit = math.floor(v.m / math.max(v.q or 1, 1)), char = (v.c or ""):match("^(.-) %- "), new = true } end
		end
		for _, x in ipairs(led.recent or {}) do recent[#recent + 1] = x end
		table.sort(recent, function(a, b) return (a.t or 0) > (b.t or 0) end)
		if #recent > 0 or led.total then
			local tot = led.total
			items[#items + 1] = { header = "Ledger", note = tot and string.format("last %d days: %s profit on %s takings", tot.days or 30,
				ns.UI.PlainShort(tot.profit or 0), ns.UI.PlainShort(tot.rev or 0)) or "recent transactions" }
			local KIND = { sale = { "sold", "good" }, buy = { "bought", "info" }, ["vendor sale"] = { "vendored", "mute" },
				["vendor buy"] = { "from vendor", "info" }, expired = { "expired", "warn" }, cancelled = { "canceled", "mute" } }
			for i, x in ipairs(recent) do
				if i > 15 then break end
				local k = KIND[x.k] or { x.k, "mute" }
				local total = x.unit and x.qty and x.unit * x.qty
				items[#items + 1] = { item = x.item, title = name(x.item) .. (x.qty and x.qty > 1 and (" x" .. x.qty) or ""), showItem = true,
					sub = date("%b %d %H:%M", x.t) .. (x.char and (" · " .. x.char) or "") .. (x.unit and (" · " .. statShort(x.unit) .. " each") or "")
						.. (x.new and " · since the companion's last run" or ""),
					value = total and statCoin((x.k == "buy" or x.k == "vendor buy") and -total or total) or nil, pill = k[1], pillStyle = k[2] }
			end
		end
		if led.best and #led.best > 0 then
			items[#items + 1] = { header = "Profit by item", note = "after what you paid; crafts at today's mat cost" }
			for _, set in ipairs({ led.best or {}, led.worst or {} }) do
				for _, x in ipairs(set) do
					items[#items + 1] = { item = x.item, title = name(x.item), showItem = true,
						sub = string.format("%d sold · %s takings · %s cost%s", x.units or 0, statShort(x.rev), statShort(x.cost),
							x.basis and (" · " .. x.basis) or ""), value = statCoin(x.profit) }
				end
			end
		end
	end

	-- price movers
	local mv = st.movers or {}
	if not failed(mv, "Movers") and ((mv.up and #mv.up > 0) or (mv.down and #mv.down > 0)) then
		items[#items + 1] = { header = "Price movers", note = "items selling 20+ a day region-wide" }
		for _, set in ipairs({ { mv.up or {}, "good" }, { mv.down or {}, "bad" } }) do
			for _, x in ipairs(set[1]) do
				items[#items + 1] = { item = x.item, title = name(x.item), showItem = true,
					sub = string.format("now %s · 1 day %s · 3 days %s · %d sold a day", statShort(x.now), statPct(x.d1), statPct(x.d3), x.spd or 0),
					pill = statPct(x.trend) .. "/day", pillStyle = set[2] }
			end
		end
	end

	-- crafting margins, with the picked craft's profit by day
	local mg = st.margins or {}
	if not failed(mg, "Crafting margins") and #mg > 0 then
		items[#items + 1] = { header = "Crafting margins", note = "crafts you know or can learn; click one for its profit by day" }
		local pick = ns.statsPick or mg[1].spell
		for _, x in ipairs(mg) do
			local sub = string.format("%s · costs %s · sells %s · %d sold a day", x.prof or "?", statShort(x.cost), statShort(x.net), x.spd or 0)
			if x.learn then sub = sub .. " · learnable" end
			items[#items + 1] = { item = x.item, title = name(x.item), sub = sub, value = statCoin(x.profit),
				pill = statPct(x.margin), pillStyle = (x.margin or 0) >= 0.3 and "good" or (x.margin or 0) > 0 and "warn" or "bad",
				selected = x.spell == pick, onClick = function() ns.statsPick = x.spell; ns.RefreshPlan() end,
				tip = x.learn and ("Not learned yet: " .. x.learn .. " can learn it.") or nil }
			if x.spell == pick and x.hist and #x.hist >= 2 then
				local lo, hi = 0, 0
				for _, v in ipairs(x.hist) do lo, hi = math.min(lo, v), math.max(hi, v) end
				items[#items + 1] = { title = name(x.item) .. ": profit per craft by day", chart = { kind = "bars", values = x.hist, signed = true,
					color = { 0.37, 0.75, 0.37 }, top = statShort(hi), bottom = lo < 0 and statShort(lo) or nil,
					left = string.format("%d days ago", #x.hist - 1), right = "today" } }
			end
		end
	end

	-- sessions, gathering, gold per /played hour
	local ses = st.sessions or {}
	if not failed(ses, "Sessions") then
		local list = ses.list or {}
		if #list > 0 then
			items[#items + 1] = { header = "Sessions", note = "gold per hour, newest first, without gold moved between your characters" }
			local vals = {}
			for i = #list, 1, -1 do if list[i].gph then vals[#vals + 1] = list[i].gph end end
			if #vals >= 2 then
				items[#items + 1] = { title = "Gold per hour by session (oldest left)", chart = { kind = "bars", values = vals, signed = true,
					color = { 1, 0.82, 0.3 }, left = "older", right = "latest" } }
			end
			for i, x in ipairs(list) do
				if i > 10 then break end
				items[#items + 1] = { title = x.char .. (x.zone and (" · " .. x.zone) or ""),
					sub = string.format("%s · %.1f h%s", date("%a %b %d %H:%M", x.t), x.h or 0, x.lvl and (" · level " .. x.lvl) or ""),
					value = statCoin(x.g), pill = x.gph and (statShort(x.gph) .. "/h") or "end unknown",
					pillStyle = not x.gph and "mute" or x.gph >= 0 and "good" or "bad",
					tip = not x.g and "The game read 0 gold as you logged out; it's filled in from your next login." or nil }
			end
		end
		if ses.gathering and #ses.gathering > 0 then
			items[#items + 1] = { header = "Gathering sessions", note = "per session, at what it sells for now" }
			for _, x in ipairs(ses.gathering) do
				items[#items + 1] = { item = x.top, title = x.char .. (x.zone and (" · " .. x.zone) or ""),
					sub = string.format("%s · %.1f h · %d %s%s", date("%b %d %H:%M", x.t), x.h or 0, x.n or 0, (x.n == 1) and "item" or "items", x.top and (", mostly " .. name(x.top)) or ""),
					value = ns.UI.Coin(x.v or 0, true), pill = x.vph and (statShort(x.vph) .. "/h") or nil, pillStyle = "info" }
			end
		end
		if ses.played and #ses.played > 0 then
			items[#items + 1] = { header = "Gold per /played hour", note = "between logouts, gold in the mail included" }
			for _, x in ipairs(ses.played) do
				items[#items + 1] = { title = x.char, sub = string.format("%.1f h played up to %s", x.h or 0, date("%b %d %H:%M", x.t)),
					value = statCoin(x.g), pill = x.gph and (statShort(x.gph) .. "/h") or nil,
					pillStyle = (x.gph or 0) >= 0 and "good" or "bad" }
			end
		end
	end
	if ns.BlizzardCredit then ns.BlizzardCredit(items) end   -- (item values at AH prices: release plan section 0)
	return items
end

-- Week: what earned what over the last 7 days, all characters (wowgold.review)
-- Advice scorecard (wowgold.scorecard; 2026-11-15: "which advice to trust"): resale by kind, posts by how far over the
-- market, the falling / steady price calls against how often any item fell, and the quest-gold model's own check.
local function pctOf(x) return x and string.format("%d%%", math.floor(x * 100 + 0.5)) or "?" end
function ns.ScorecardItems(me)
	local sc = ns.data and ns.data.plan and ns.data.plan.scorecard
	if type(sc) ~= "table" then return {} end
	local items, MIN = {}, sc.minSample or 10
	items[#items + 1] = { header = "Advice scorecard", note = "what happened after Goldfang's calls" }
	local function judge(n, good)
		if (n or 0) < MIN then return "too few", "mute" end
		return good and "trust it" or "doubt it", good and "good" or "warn"
	end
	-- resale
	local rs = sc.resale or {}
	if rs.error then items[#items + 1] = { text = "|cffe06060Resale check unavailable: " .. rs.error .. "|r" } end
	local LABEL = { flip = "Flips", hold = "Hold flips", snipe = "Snipes", reset = "Resets", vendor = "Vendor flips" }
	for _, k in ipairs({ "flip", "reset", "snipe", "hold", "vendor" }) do
		local v = rs.by and rs.by[k]
		if v and (v.bought or 0) > 0 then
			-- (the verdict only: what they bought, sold and made is on Flips, "Did your flips pay?"; 2026-12-11, the cross-check)
			local pill, style = judge(v.sold, (v.profit or 0) > 0)
			items[#items + 1] = { title = LABEL[k], sub = (v.sold or 0) < MIN and "Not enough sold yet to judge." or
					((v.profit or 0) > 0 and "They made money over the last 30 days." or "They lost money over the last 30 days."),
				pill = pill, pillStyle = style, icon = "Interface\\Icons\\INV_Misc_Coin_02", click = "Click: the numbers (Details > Flips).",
				onClick = function() if ns.ShowDetails then ns.ShowDetails("flips") end end }
		end
	end
	local ex = rs.expect
	if ex and (ex.n or 0) > 0 then
		local pill, style = judge(ex.n, (ex.ratio or 0) >= 0.9)
		items[#items + 1] = { title = "Resale vs what the panel expected", sub = string.format("sold at %s of the expected price (%d sold%s)",
			pctOf(ex.ratio), ex.n, (ex.waiting or 0) > 0 and string.format(", %d still to sell", ex.waiting) or ""), pill = pill, pillStyle = style }
	elseif ex then
		items[#items + 1] = { text = "|cff8d8b85Resale vs expected: buys from the AH panel record what it expected them to sell for, and this fills in as they sell.|r" }
	end
	-- posts
	local po = sc.posts or {}
	if po.error then items[#items + 1] = { text = "|cffe06060Post check unavailable: " .. po.error .. "|r" } end
	for _, b in ipairs(po.buckets or {}) do
		if (b.n or 0) > 0 then
			local done = (b.sold or 0) + (b.back or 0)
			items[#items + 1] = { title = "Posted " .. b.label, sub = string.format("%d post%s: %d sold, %d came back%s", b.n, b.n == 1 and "" or "s", b.sold or 0, b.back or 0,
				(b.pending or 0) > 0 and string.format(", %d still up", b.pending) or ""),
				pill = done >= MIN and (pctOf(b.rate) .. " sold") or "too few", pillStyle = done >= MIN and ((b.rate or 0) >= 0.5 and "good" or "warn") or "mute" }
		end
	end
	-- price calls
	local c = sc.calls or {}
	if c.error then items[#items + 1] = { text = "|cffe06060Price-call check unavailable: " .. c.error .. "|r" }
	elseif (c.anchors or 0) == 0 then
		items[#items + 1] = { text = (c.hoursNeeded or 0) > 0
			and string.format("|cff8d8b85Price calls: needs %d more hours of AH history.|r", c.hoursNeeded)
			or "|cff8d8b85Price calls: no AH price history yet (it builds up from the hourly prices).|r" }
	else
		local base = c.base or {}
		local f, st = c.falling or {}, c.steady or {}
		local fp, fs = judge(f.n, (f.rate or 0) > (base.roseRate or 1))
		items[#items + 1] = { title = "\"Dipped: hold, it bounces\" calls", sub = string.format("up or flat within %d h: %s of %d calls, vs %s for any item",
			c.horizon or 24, pctOf(f.rate), f.n or 0, pctOf(base.roseRate)), pill = fp, pillStyle = fs,
			tip = string.format("Backtest over %s days of hourly AH prices, %d items that sell %d+ a day. A call made on a %d h trend; "
				.. "worth something only if it beats how often any item rose or held.", c.days or "?", c.items or 0, 5, c.lookback or 48) }
		local sp, ss = judge(st.n, (st.rate or 0) > (base.heldRate or 1))
		items[#items + 1] = { title = "\"Flat: fine to hold\" calls", sub = string.format("held within 10%% over %d h: %s of %d calls, vs %s for any item",
			c.horizon or 24, pctOf(st.rate), st.n or 0, pctOf(base.heldRate)), pill = sp, pillStyle = ss }
		local rs = c.risen
		if rs then
			local rp, rst = judge(rs.n, (rs.rate or 0) > (base.fellRate or 1))
			items[#items + 1] = { title = "\"Risen: sell into it\" calls", sub = string.format("fell back within %d h: %s of %d calls, vs %s for any item",
				c.horizon or 24, pctOf(rs.rate), rs.n or 0, pctOf(base.fellRate)), pill = rp, pillStyle = rst }
		end
	end
	-- the quest-gold model (questroute.calibration)
	local qr = ns.data.plan.questRoute and ns.data.plan.questRoute[me or ns.PlayerName()]
	local cal = qr and qr.calibration
	if cal and cal.ratio then
		items[#items + 1] = { title = "Quest gold model", sub = string.format("you earned %s of what it predicted over %.1f h of questing (used as x%.2f)",
			pctOf(cal.ratio), cal.hours or 0, cal.factor or 1), pill = (cal.hours or 0) >= 10 and "calibrated" or "early", pillStyle = "info" }
	end
	return items
end

local function weekItems(me)
	local items, rv = {}, ns.data.plan.review
	if not rv then return { { text = "No review yet: the Goldfang companion adds it on its next run." } } end
	if rv.error then return { { text = "|cffe06060Review unavailable: " .. rv.error .. "|r" } } end
	items[#items + 1] = { header = "This week", note = string.format("last %d days, %s", rv.days or 7, ns.CharactersLabel()) }
	local per = {}
	for char, v in pairs(ns.OnMyRuleset(rv.chars)) do per[#per + 1] = string.format("%s %s%s", char:match("^(%S+)"), v >= 0 and "+" or "-", ns.UI.PlainShort(math.abs(v))) end
	table.sort(per)
	items[#items + 1] = { title = "Gold change", sub = #per > 0 and table.concat(per, ", ") or nil, value = math.abs(rv.change or 0) >= 1 and gain(rv.change) or "none",
		icon = "Interface\\Icons\\INV_Misc_Coin_02" }
	if rv.sources and #rv.sources > 0 then
		items[#items + 1] = { header = "Where it came from", note = "before spending" }
		local looted = false
		for _, s in ipairs(rv.sources) do
			if s.loot and not looted then
				-- the bank selling what another character looted: gold, but the time that earned it is above
				looted = true
				items[#items + 1] = { header = "Loot you sold", note = "already in the totals above" }
			end
			local sub
			if s.hours then
				sub = string.format("%.1f h%s", s.hours, s.gph and string.format(" · %s/h", ns.UI.PlainShort(s.gph)) or "")
			elseif s.n and s.profit then
				-- resale and crafts: profit after what you paid / the mats
				sub = string.format("%d sold for %s, cost %s", s.n, ns.UI.PlainShort(s.takings or 0), ns.UI.PlainShort(s.cost or 0))
			elseif s.n then
				sub = string.format("%d sold", s.n)
			end
			-- (not a way you spent a minute on for nothing: "Fishing 0.0 h, 0c")
			if not (s.hours and s.hours < 0.05 and (s.gold or 0) < 1) then items[#items + 1] = { title = s.label, sub = sub, value = s.profit and gain(s.gold or 0) or ns.UI.Coin(s.gold or 0, true),
				icon = s.hours and "Interface\\Icons\\INV_Misc_Map_01" or "Interface\\Icons\\INV_Misc_Bag_10",
				pill = (s.hours and s.hours < 0.5) and "little data" or nil, pillStyle = "mute", dim = s.loot or nil,
				tip = s.loot and "Loot turned into gold, on whichever character sold it. What you looted is counted in the time you looted it, at what it sells for, so this isn't added again." or nil } end
		end
	end
	-- which spot pays best (2026-12-10): each place and how you played it, gold an hour, the gold you have and what's
	-- still to sell on the AH (wowgold.review.spots)
	if rv.spots and #rv.spots > 0 then
		items[#items + 1] = { header = "Which spot pays best", note = string.format("last %d days, out in the world", rv.spotDays or 30) }
		-- (the best of those with an hour or more behind them: 2026-12-23, the advice review, "best" on 36 minutes' play)
		local best
		for i, s in ipairs(rv.spots) do if not best and (s.hours or 0) >= 1 then best = i end end
		for i, s in ipairs(rv.spots) do
			local have = (s.coin or 0) + (s.vendor or 0)
			local sub = string.format("%s · %.1f h · %s in hand%s", s.label or s.mode or "", s.hours or 0, ns.UI.PlainShort(have),
				(s.ah or 0) > 0 and (" · " .. ns.UI.PlainShort(s.ah) .. " to sell on the AH") or "")
			items[#items + 1] = { title = s.zone, sub = sub, value = ns.UI.Coin(s.gph or 0, true) .. "/h",
				icon = s.dungeon and "Interface\\Icons\\INV_Misc_Key_03" or "Interface\\Icons\\INV_Misc_Map_01",
				pill = i == best and #rv.spots > 1 and "best" or ((s.hours or 0) < 1 and "little data" or nil),
				pillStyle = i == best and #rv.spots > 1 and "good" or "mute",
				tip = "In hand: coin, quest rewards and loot a vendor pays most for. To sell: loot worth more on the AH, at today's price after the cut." }
		end
	end
	-- (the resale results are on Flips, "Did your flips pay?": 2026-12-11, the owner: "any other menu items very similar?")
	if rv.notes and #rv.notes > 0 then
		items[#items + 1] = { header = "In short" }
		for _, s in ipairs(rv.notes) do items[#items + 1] = { text = s } end
	end
	return items
end


P.statsItems = statsItems
P.weekItems = weekItems

-- ---------------------------------------------------------------- the page (2026-12-10, docs/ui-review-plan.md step 1)
-- The owner: "a lot of the options have the exact same layout": Review was 133 rows in one scroll, eleven sections.
-- Now its numbers that matter at the top (gold this week, the best spot and what it paid an hour), then its parts as
-- tabs, one shown at a time: Week, Selling, Ledger, Sessions, Advice. A section this doesn't know goes on Week, so
-- nothing is ever lost from the page.
local REVIEW_TABS = {
	{ key = "week", label = "Week" }, { key = "selling", label = "Selling" }, { key = "ledger", label = "Ledger" },
	{ key = "sessions", label = "Sessions" }, { key = "advice", label = "Advice" },
}
local REVIEW_TAB_OF = {
	["This week"] = "week", ["Where it came from"] = "week", ["Loot you sold"] = "week", ["Which spot pays best"] = "week",
	["In short"] = "week", ["Gold"] = "week",
	["Selling"] = "selling", ["By hour of day"] = "selling", ["Profit by item"] = "selling", ["Crafting margins"] = "selling",
	["Ledger"] = "ledger",
	["Sessions"] = "sessions", ["Gathering sessions"] = "sessions", ["Gold per /played hour"] = "sessions",
	["Did resale pay?"] = "advice", ["Advice scorecard"] = "advice",
}
local function reviewTabStore()
	ns.db.settings.details = ns.db.settings.details or {}
	return ns.db.settings.details
end
function ns.ReviewTab() return ns.db and reviewTabStore().reviewTab or "week" end
function ns.SetReviewTab(key)
	reviewTabStore().reviewTab = key
	if ns.RefreshDetails then ns.RefreshDetails() end
end

function ns.ReviewPage(all)
	local parts, order = {}, {}
	local cur = "week"
	for _, s in ipairs(ns.SplitSections(all)) do
		if s.header then cur = REVIEW_TAB_OF[s.header.header] or "week" end
		if #s.items > 0 then
			if not parts[cur] then parts[cur] = {}; order[#order + 1] = cur end
			for _, d in ipairs(s.items) do parts[cur][#parts[cur] + 1] = d end
		end
	end
	local tabs = {}
	for _, t in ipairs(REVIEW_TABS) do if parts[t.key] then tabs[#tabs + 1] = t end end
	local active = ns.ReviewTab()
	local every = active == "all"   -- (every part at once, no tabs: the tests read the whole page)
	if not every and not parts[active] then active = tabs[1] and tabs[1].key or "week" end
	local out = {}
	local rv = ns.data and ns.data.plan and ns.data.plan.review
	if rv and not rv.error then
		local best = rv.spots and rv.spots[1]
		out[#out + 1] = { lead = "How your week went, and which places and ways of playing paid you best.", tiles = {
			{ label = "Gold this week", value = gain(rv.change or 0), tip = "Every character's gold change over the last 7 days." },
			{ label = "Best spot", value = best and best.zone or "-", tip = best and (best.label or best.mode or "") or "Play a while out in the world first." },
			{ label = "It paid", value = best and (ns.UI.Coin(best.gph or 0, true) .. "/h") or "-", tip = "Gold an hour at your best spot, coin and loot together." },
		} }
	end
	if every then
		for _, k in ipairs(order) do for _, d in ipairs(parts[k]) do out[#out + 1] = d end end
		return out
	end
	if #tabs > 1 then out[#out + 1] = { tabs = tabs, active = active, onPick = ns.SetReviewTab } end
	for _, d in ipairs(parts[active] or {}) do out[#out + 1] = d end
	return out
end
]==])
