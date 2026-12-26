-- Plan tab and Details > Route / Quests: the levelling route, quests by gold, mob farms, the grind and crowd lines.
local _, ns = ...
local P = ns.P
local GREY, name, adviceFor, gain = P.GREY, P.name, P.adviceFor, P.gain
local function routeItems(me)
	local items, a = {}, adviceFor(me)
	local g = a and a.goal
	if not g then
		-- (2026-12-10, docs/ui-review-plan.md step 3: it said "No goal data yet" and nothing else)
		return { { text = "This page shows the quickest way to your goal and what each way of playing pays you an hour. It " ..
				"fills in once the Goldfang companion has planned your goal, usually within the hour after you set one." },
			{ title = "Set your goal", sub = "Pick what you're saving for, and the level you want it by.", icon = "Interface\\Icons\\INV_Misc_Note_01",
				click = "Click: " .. ns.SettingPath("goal") .. ".", onClick = function() if ns.ShowSettings then ns.ShowSettings("goal") end end } }
	end
	-- (tiles since 2026-12-10: the goal's few numbers first)
	-- (the goal's part, part = "goal", is Plan's; the rest is Where gold pays: 2026-12-11, the owner: "plan and where
	-- gold pays seem very similar")
	-- (the figures: ns.GoalNow's, as on Today and in the guide box, 2026-12-11: your gold of the target, the items beside)
	local n = P.goalNow(g, me)
	local itemsW = ns.GoalItemsWords and ns.GoalItemsWords(n)
	items[#items + 1] = { part = "goal", lead = "How you get to your goal: the gold, the levels and the quickest route there.", tiles = {
		{ label = g.name or "Goal", value = P.goalWords(n),
			tip = string.format("Your gold %s%s, %s.", ns.UI.PlainShort(n.gold), itemsW and (", " .. itemsW) or "", ns.CharactersLabel(g.owner)) },
		{ label = "Done", value = math.floor(n.pct * 100 + 0.5) .. "%", tip = "Counting the items you'd sell." },
		{ label = "Play left", value = (g.route and g.route.hours and ns.RouteMeasured(g)) and string.format("~%d h", math.floor(g.route.hours + 0.5))
			or (g.hours and g.hours > 0) and string.format("~%d h", math.floor(g.hours + 0.5)) or "-",
			tip = "Hours of play, not counting breaks. Goldfang works it out once it has timed some of your play." },
	} }
	items[#items + 1] = { progress = n.pct }
	-- (on foot past 40: riding first, as the Gold page and the Next box have it. 2026-12-23, the advice review: a 40 with
	-- 60g read "Epic mount at 60: 6%" here and "60g of 100g" there)
	local ride, rideAt = nil, nil
	if me == ns.PlayerName() and (g.goalLevel or 0) > 40 then ride, rideAt = ns.RidingDue() end
	if ride then
		local have = GetMoney and GetMoney() or 0
		items[#items + 1] = { header = "First: riding, at 40", part = "goal" }
		items[#items + 1] = { title = have >= ride and "Buy riding and your mount now" or string.format("%s of %s", ns.UI.PlainShort(have), ns.UI.PlainShort(ride)),
			sub = (rideAt and ("Riding trainer: " .. rideAt .. ". ") or "") .. "Every level after goes quicker with a mount, so it comes before the goal below.",
			value = ns.UI.Coin(ride, true), pill = have >= ride and "now" or ns.UI.PlainShort(ride - have) .. " short", pillStyle = have >= ride and "good" or "warn",
			icon = "Interface\\Icons\\Ability_Mount_Raptor" }
	end
	items[#items + 1] = { header = (g.name or "Goal") .. ((g.owner and g.owner ~= me) and (" (" .. g.owner .. ")") or ""), part = "goal" }
	items[#items + 1] = { title = "Gold toward it", sub = string.format("Gold %s + goods you can sell %s, %s",
		ns.UI.PlainShort(n.gold), ns.UI.PlainShort(n.goods), ns.CharactersLabel(g.owner)), value = ns.UI.Coin(n.total, true),
		pill = math.floor(n.pct * 100 + 0.5) .. "%", pillStyle = "warn", icon = "Interface\\Icons\\INV_Misc_Coin_01" }
	if g.training and g.training > 0 then
		items[#items + 1] = { title = "Target", sub = string.format("%s + class spells %s%s", (g.mount or 0) > 0 and ("Mount " .. ns.UI.PlainShort(g.mount)) or "The mount is free, from a class quest",
			ns.UI.PlainShort(g.training), (g.trainingOptional or 0) > 0 and string.format(" (optional ones ~%s more)",
			ns.UI.PlainShort(g.trainingOptional)) or ""), value = ns.UI.Coin(g.target, true), icon = "Interface\\Icons\\Ability_Mount_Raptor" }
	end
	if g.hours and g.hours > 0 then
		items[#items + 1] = { title = string.format("Level %d to %d", g.level or 0, g.goalLevel or 0), sub = "At your pace so far, everything you do: " .. (g.xpSource or "an estimate"),
			pill = string.format("~%d h of play", math.floor(g.hours + 0.5)), pillStyle = "info", icon = "Interface\\Icons\\INV_Misc_Book_09",
			tip = "Hours of play, not counting breaks" }
	end
	if ns.RouteMeasured(g) then
		items[#items + 1] = { header = "Route", part = "goal", note = string.format("~%d h of play if you do only this, not counting breaks: the fewest from your data", math.floor((g.route.hours or 0) + 0.5)) }
		local rows = {}
		for i, sgm in ipairs(g.route.segments) do
			local label = sgm.label .. (sgm.skill and (" at Mining " .. sgm.skill) or "")
			rows[#rows + 1] = { cells = { tostring(i), label, string.format("~%d h", math.floor((sgm.hours or 0) + 0.5)), gain(sgm.gold) or "" },
				sort = { i, label, sgm.hours or 0, sgm.gold or 0 }, tip = sgm.source and { label, sgm.source } or nil }
		end
		items[#items + 1] = { table = { cols = { { label = "#", w = 1, right = true }, { label = "Step", w = 9 },
			{ label = "Time", w = 2, right = true }, { label = "Gold", w = 3, right = true } }, rows = rows } }
	elseif g.routeError then
		items[#items + 1] = { text = "|cffe06060Route unavailable: " .. g.routeError .. "|r" }
	end
	if g.rates and #g.rates > 0 then
		items[#items + 1] = { header = "Your rates", note = "estimates until you've done 30+ min of it" }
		local rows = {}
		for _, x in ipairs(g.rates) do
			-- measured = this activity, timed; your pace = your measured pace valued at a node you haven't mined yet
			local src = x.source or ""
			local label = src:find("^measured") and "measured" or src:find("^your pace") and "your pace" or "estimate"
			local tone = label == "measured" and "|cff5fbf5f" or label == "your pace" and "|cff6fa8dc" or "|cff8d8b85"
			rows[#rows + 1] = { cells = { x.label, ns.UI.Coin(x.gph or 0, true) .. "/h", tone .. label .. "|r" },
				sort = { x.label, x.gph or 0, label }, tip = { x.label, src } }
			for _, i in ipairs(x.instances or {}) do
				rows[#rows + 1] = { cells = { "   " .. i.zone, ns.UI.Coin(i.gph or 0, true) .. "/h", string.format("%d run%s", i.runs, i.runs == 1 and "" or "s") },
					sort = { x.label .. " " .. i.zone, i.gph or 0, "" },
					tip = { i.zone, string.format("%d run%s, %.1f h, %s XP an hour", i.runs, i.runs == 1 and "" or "s", i.hours, ns.Commas(i.xph or 0)) } }
			end
		end
		items[#items + 1] = { table = { cols = { { label = "Way of playing", w = 7 }, { label = "Gold an hour", w = 3, right = true },
			{ label = "From", w = 3 } }, rows = rows } }
	end
	ns.QuestRouteItems(items, me)
	ns.MobFarmItems(items, me)
	return items
end

-- Questing by gold (wowgold.questroute, 2026-11-14): guide sections around your level by gold per level gained, from
-- quest gold (Classic, matched your own turn-ins), item rewards and the mobs the quests make you kill.
-- Goldfang = our own legs (wowgold.questroute.build_legs); the other keys only when another levelling guide is on this PC
local SRC_PILL = { Goldfang = "Goldfang", Zygor = "your guide", RestedXP = "your guide", Zone = "quest data" }
function ns.SourceLabel(source) return SRC_PILL[source] or source end

-- the section for your level now (it covers your level, else the next one up): {section, its gold per level}
function ns.NextQuestSection(me)
	local qr = ns.data and ns.data.plan and ns.data.plan.questRoute and ns.data.plan.questRoute[me]
	if not (qr and qr.sections) then return nil end
	local lvl = UnitLevel("player") or 0
	local best
	for _, s in ipairs(qr.sections) do
		if s.source ~= "Zone" and s.perLevel and s.lo <= lvl + 1 and s.hi >= lvl then
			if not best or s.perLevel > best.perLevel then best = s end
		end
	end
	return best
end

function ns.QuestRouteItems(items, me)
	local qr = ns.data.plan.questRoute and ns.data.plan.questRoute[me]
	if not qr then return end
	-- 2026-11-22 in game: the bank character was shown a route from level 1
	if ns.IsBank and ns.IsBank(me) then
		items[#items + 1] = { text = "No questing route here: a bank character doesn't level." }
		return
	end
	local cal = qr.calibration
	-- (at 60 there are no more levels: "Silithus (60-60) | 71g 26s a level". 2026-12-24, the play review)
	local top = (UnitLevel and UnitLevel("player") or 1) >= 60
	local note = "zones and guide sections near your level, most gold " .. (top and "for the time first" or "per level first")
	if cal and cal.hours and cal.hours > 0 and cal.factor and cal.factor ~= 1 then
		-- 2026-11-14: quest + kill gold scaled by how the model did against what you earned in zones you've quested in
		note = note .. string.format("; scaled x%.2f to match your %.1f h of questing", cal.factor, cal.hours)
	end
	-- Goldfang's own route (wowgold.questroute.plan_route; 2026-11-15): from your level, the leg that pays the most
	-- gold per level each time, the quests you haven't done
	-- (2026-12-11, the cross-check: three "routes", Plan's, this one and the Guide's. Named for what it is, and left out
	-- while the guide is on: the guide's route is the one you follow then)
	local guiding = ns.TodayOnGuide and ns.TodayOnGuide()
	if qr.route and #qr.route > 0 and not guiding then
		items[#items + 1] = { header = "Zones by gold per level", note = "Goldfang's zone order for gold: Quest search's route order follows it" }
		for i, g in ipairs(qr.route) do
			items[#items + 1] = { num = i, title = string.format("%s (%d-%d)", g.zone or "?", g.lo or 0, g.hi or 0),
				sub = string.format("level %.1f to %.1f · %d quests · %s a level", g.startLevel or 0, g.endLevel or 0, g.quests or 0,
					ns.UI.PlainShort(g.perLevel or 0)),
				value = g.gph and (ns.UI.Coin(g.gph, true) .. "/h") or nil, pill = "Goldfang", pillStyle = "good",
				icon = "Interface\\Icons\\INV_Misc_Map_01",
				tip = string.format("%d quests you haven't done in %s, levels %d to %d: %s all in (quest gold, rewards at what they " ..
					"sell for, the loot of their kills), %s XP. Click: these quests, in walking order.", g.quests or 0, g.zone or "?",
					g.lo or 0, g.hi or 0, ns.UI.Plain(ns.Money(g.gold or 0)), g.xp or 0),
				onClick = function()
					if ns.db then ns.db.settings.questSort = "guide" end
					ns.questPick, ns.questSearch = nil, nil
					ns.PlanTab("quests")
				end }
		end
	end
	items[#items + 1] = { header = "Questing by gold", note = note }
	if qr.error then
		items[#items + 1] = { text = "|cffe06060Quest sections unavailable: " .. qr.error .. "|r" }
		return
	end
	for _, s in ipairs(qr.sections or {}) do
		local tip = s.source == "Goldfang" and string.format("%d quests you haven't done in this zone and level band. Per level " ..
			"gained: %s, all in (quest gold, rewards at what they sell for, kill loot at Classic rates).\nGold an hour assumes your " ..
			"questing pace (%s XP/h).", s.quests, ns.UI.Plain(ns.Money(s.perLevel or 0)), qr.xph or "?") or string.format("%d quests (%d you've done). Per level gained: %s.\nQuest gold %s, item rewards %s (bound gear at the vendor price), " ..
			"kills %s from ~%d kills the quests need (Classic drop rates).\nGold an hour assumes your questing pace (%s XP/h).",
			s.quests, s.own or 0, ns.UI.Plain(ns.Money(s.perLevel or 0)), ns.UI.Plain(ns.Money(s.questGold or 0)),
			ns.UI.Plain(ns.Money(s.rewardGold or 0)), ns.UI.Plain(ns.Money(s.killGold or 0)), s.kills or 0, qr.xph or "?")
		items[#items + 1] = { title = string.format("%s (%d-%d)", s.name, s.lo, s.hi),
			sub = (top and "" or ns.UI.PlainShort(s.perLevel or 0) .. " a level · ") .. string.format("%d quests · %d kills", s.quests, s.kills or 0),
			value = s.gph and (ns.UI.Coin(s.gph, true) .. "/h") or nil, pill = SRC_PILL[s.source] or s.source,
			pillStyle = s.source == "Zone" and "mute" or "info", dim = s.source == "Zone", icon = "Interface\\Icons\\INV_Misc_Note_01",
			tip = tip }
	end
end

-- Mob farms (wowgold.mobfarm, 2026-11-14): mobs you've farmed, with what they paid per kill and per hour at your pace,
-- and mobs near your level that drop trade goods worth trying (the public Forever quest data: what they drop, not how often).
local function dropList(drops, withRate)
	local t = {}
	for _, d in ipairs(drops or {}) do
		t[#t + 1] = withRate and string.format("%s %s%%", name(d.item), d.per100) or string.format("%s ~%s", name(d.item), ns.UI.Plain(ns.Money(d.value)))
	end
	return table.concat(t, ", ")
end

local function mobLevel(x)
	if not x.min then return "" end
	return (x.max and x.max ~= x.min) and string.format("%d-%d", x.min, x.max) or tostring(x.min)
end

-- The live crowd meter (2026-11-14, sharding: realm-wide /who counts can't say whether YOUR copy of a zone is busy):
-- the last minute of nameplate samples, as one line for the Today card. nil when there's nothing to say.
ns.CROWD_OTHERS = 3   -- this many other players fighting nearby in the last minute: busy

-- your questing gold an hour (the route's rate) and the best mob farm near your level: what a grind is measured against
local GRIND_VERDICT_LEVEL = 10   -- under it questing always wins: the rate alone (2026-11-22, the owner)

local function questRate(me)
	local a = ns.data and ns.data.plan and ns.data.plan.advice and ns.data.plan.advice[me]
	for _, r in ipairs(a and a.goal and a.goal.rates or {}) do
		if (r.label or ""):find("^Quest") then return r.gph end
	end
end

function ns.BestFarm(me)
	local mf = ns.data and ns.data.plan and ns.data.plan.mobFarms and ns.data.plan.mobFarms[me]
	local best
	for _, list in ipairs({ mf and mf.measured or {}, mf and mf.try or {} }) do
		for _, x in ipairs(list) do
			if x.gph and not (x.market and x.market.saturated) and (not best or x.gph > best.gph) then best = x end
		end
	end
	return best
end

-- "Grinding Galak Wrangler: 2s 05c a kill, ~45/h, ~92s/h (14 kills). Questing pays more (~1g 06s/h)."
function ns.GrindLine(me)
	local mf = ns.data and ns.data.plan and ns.data.plan.mobFarms and ns.data.plan.mobFarms[me]
	local g = ns.SessionGrind and ns.SessionGrind(mf and mf.ev, mf and mf.pace)
	if not g then return nil end
	local quest, best = questRate(me), ns.BestFarm(me)
	local verdict, good
	local c = ns.LiveCrowd and ns.LiveCrowd()
	local busy = c and (c.share >= 0.25 or c.others >= (ns.CROWD_OTHERS or 3))
	-- 2026-11-22, the owner (a level 2 warlock with Vile Familiars done said "keep going: it beats questing", with no
	-- questing rate to compare): a finished quest worth handing in first comes first (a class quest: the Imp; one that
	-- opens a follow-up); under GRIND_VERDICT_LEVEL, and with nothing to compare, the rate alone, no verdict
	local handIn
	for _, e in ipairs(ns.QuestLogEntries and ns.QuestLogEntries() or {}) do
		local Q = e.complete and ns.Quest and ns.Quest(e.id)
		if Q then
			local nxt = Q.nxt and Q.nxt ~= Q.id and ns.Quest(Q.nxt)
			if Q.cls then handIn = { q = Q, why = "your class quest" }; break end
			if nxt and not handIn then handIn = { q = Q, why = "it opens " .. nxt.name } end
		end
	end
	local level = UnitLevel and UnitLevel("player") or 60
	if handIn then
		verdict, good = string.format("hand in %s first: %s", handIn.q.name, handIn.why), false
	elseif level < GRIND_VERDICT_LEVEL then
		verdict = nil
	elseif best and best.npc ~= g.npc and best.gph >= 1.5 * g.gph then
		verdict, good = string.format("move: %s in %s pays ~%s/h", best.name, best.zone or "?", ns.UI.PlainShort(best.gph)), false
	elseif quest and quest > g.gph * 1.2 then
		verdict, good = string.format("questing pays more (~%s/h)", ns.UI.PlainShort(quest)), false
	elseif busy then
		verdict, good = "worth it, but busy: a quieter spot pays more", false
	elseif not quest then
		verdict = nil   -- (nothing to compare it with: the companion hasn't a questing rate for you yet)
	else
		verdict, good = "keep going: it beats questing", true
	end
	return string.format("|cff8d8b85Grinding|r %s|cff8d8b85: %s a kill, ~%d/h%s = ~%s/h (%s).|r", g.name,
		ns.UI.Plain(ns.Money(math.floor(g.perKill + 0.5))), math.floor(g.kph + 0.5), g.measuredPace and "" or " est.",
		ns.UI.PlainShort(g.gph), g.source) .. (verdict and (" " .. (good and "|cff5fbf5f" or "|cffe0a040") .. verdict .. "|r") or "")
end

function ns.CrowdLine()
	if not ns.LiveCrowd then return nil end
	local c = ns.LiveCrowd()
	if not c then return nil end
	-- it counts nameplates: with enemy nameplates off it sees nothing, which isn't the same as quiet
	local plates = GetCVar and GetCVar("nameplateShowEnemies")
	if c.seen == 0 and c.others == 0 and plates ~= nil and tostring(plates) == "0" then
		return "|cff8d8b85Here now: turn on enemy nameplates (V) to see how busy it is.|r"
	end
	local busy = c.share >= 0.25 or (c.seen > 0 and c.tapped / c.seen >= 0.5) or c.others >= ns.CROWD_OTHERS
	local parts = {}
	if c.others > 0 then parts[#parts + 1] = string.format("%d other player%s in view", c.others, c.others == 1 and "" or "s") end
	parts[#parts + 1] = c.seen > 0 and string.format("%d of %d mobs in view tagged by others", c.tapped, c.seen) or "no hostile mobs in view"
	return string.format("|cff8d8b85Here now:|r %s%s|r |cff8d8b85(%s)|r", busy and "|cffe0a040" or "|cff5fbf5f", table.concat(parts, " · "),
		busy and "busy: others are farming here" or "quiet")
end

-- refresh the card as samples come in (only while the window shows Today)
function ns.OnCrowdSample()
	if ns.PlanTabIs and ns.PlanTabIs("today") and ns.RefreshPlan then ns.RefreshPlan() end
end

-- the farm's main drop on the AH: is everyone farming it?
local function marketNote(m)
	if not m then return "" end
	-- ("Bristly Whisker +0%" said nothing: a real move only, in words. 2026-12-23, the advice review)
	local pct = m.trend and math.floor(m.trend * 100 + 0.5) or 0
	local t = (math.abs(pct) >= 5 or m.saturated and m.trend) and string.format("%s %s %d%%", name(m.item), pct < 0 and "down" or "up", math.abs(pct)) or nil
	if m.saturated then
		return " · |cffe0a040" .. (t or name(m.item)) .. (m.oversupplied and ", oversupplied" or "") .. "|r"
	end
	return t and (" · " .. t) or ""
end

local function marketTip(m)
	if not m then return "" end
	local s = string.format("\nOn the AH: %s%s%s.", name(m.item), m.listed and string.format(", %d listed", m.listed) or "",
		m.trend and string.format(", %+d%% over %d h", math.floor(m.trend * 100 + 0.5), m.hours or 0) or "")
	if m.saturated then s = s .. " Falling or oversupplied: lots of people farm it, so expect less than this." end
	return s
end

function ns.MobFarmItems(items, me)
	local mf = ns.data.plan.mobFarms and ns.data.plan.mobFarms[me]
	if not mf then return end
	items[#items + 1] = { header = "Mob farms", note = string.format("your kills on Forever; pace ~%d kills/h (%s)", mf.pace or 30,
		mf.paceSource or "estimate") }
	if mf.error then
		items[#items + 1] = { text = "|cffe06060Mob farms unavailable: " .. mf.error .. "|r" }
		return
	end
	for _, x in ipairs(mf.measured or {}) do
		local tip = string.format("%d corpses looted. Per corpse: %s (coin %s, items at what they sell for).\nDrops per 100 corpses: %s." ..
			"\nRates: %s (the Classic estimate counts as 20 kills; yours take over).", x.corpses, ns.UI.Plain(ns.Money(x.perKill)),
			ns.UI.Plain(ns.Money(x.coin or 0)), dropList(x.drops, true), x.source or "your kills")
		if x.kph then tip = tip .. string.format("\nYour pace: ~%d kills an hour when you farm it.", math.floor(x.kph + 0.5)) end
		items[#items + 1] = { title = string.format("%s (%s)", x.name, mobLevel(x)),
			sub = string.format("%s · %s a kill%s%s", x.zone or "?", ns.UI.Plain(ns.Money(x.perKill)),
				x.kph and string.format(" · %d kills/h", math.floor(x.kph + 0.5)) or "", ns.UI.Plain(marketNote(x.market))),
			value = x.gph and (ns.UI.Coin(x.gph, true) .. "/h") or nil, pill = (x.market and x.market.saturated) and "saturated" or "measured",
			pillStyle = (x.market and x.market.saturated) and "warn" or "good",
			icon = "Interface\\Icons\\Ability_Warrior_Cleave", tip = tip .. marketTip(x.market) }
	end
	if #(mf.measured or {}) == 0 then
		items[#items + 1] = { text = string.format("%sNothing measured yet: loot %d+ corpses of one mob and its gold per kill and per hour show here.|r",
			GREY, mf.minCorpses or 15) }
	end
	if mf.try and #mf.try > 0 then
		items[#items + 1] = { header = "Worth trying", note = "Classic drop rates as a guess; your kills replace them" }
		for _, x in ipairs(mf.try) do
			local est = x.perKill ~= nil
			local sat = x.market and x.market.saturated
			items[#items + 1] = { title = string.format("%s (%s)", x.name, mobLevel(x)),
				sub = string.format("%s · %s%s", x.zone or "?", est and (ns.UI.Plain(ns.Money(x.perKill)) .. " a kill · " .. dropList(x.drops, true))
					or ("drops " .. dropList(x.drops)), ns.UI.Plain(marketNote(x.market))),
				value = x.gph and (ns.UI.Coin(x.gph, true) .. "/h") or nil,
				pill = sat and "saturated" or (est and "Classic est." or "rate unknown"), pillStyle = sat and "warn" or "mute", dim = not est,
				icon = "Interface\\Icons\\INV_Misc_Map_01",
				tip = (est and "Classic drop rates (cmangos, patch 1.12) times what each drop sells for now, at your pace. Forever may differ: " ..
					"loot 15+ and your own numbers take over." or "A Forever mob: the quest data says it drops these, but not how often.") ..
					marketTip(x.market) .. "\nWhen you get there, the Today card's 'Here now' line says whether your copy of the zone is busy." }
		end
	end
	if mf.zones and #mf.zones > 0 then
		-- (how busy each was; the gold an hour you made there is Review's, "Which spot pays best": 2026-12-11, the cross-check)
		items[#items + 1] = { header = "How busy your zones are", note = "last 14 days, in your copy of each zone" }
		for _, z in ipairs(mf.zones) do
			local parts = { string.format("%.1f h", z.hours), ns.Commas(z.xph or 0) .. " XP/h" }
			if z.crowd then parts[#parts + 1] = string.format("%d%% tagged by others", math.floor(z.crowd * 100 + 0.5)) end
			if z.density then parts[#parts + 1] = string.format("~%s mobs in view", z.density) end
			if z.players then parts[#parts + 1] = string.format("~%s other players fighting nearby", z.players) end
			if z.pace then parts[#parts + 1] = string.format("your pace %d kills/h (usually %d)", math.floor(z.pace + 0.5), mf.pace or 30) end
			if not (z.crowd or z.density or z.players) then parts[#parts + 1] = "crowding not measured yet" end
			local slow = z.pace and mf.pace and z.pace < 0.7 * mf.pace
			local busy = z.busy or slow
			items[#items + 1] = { title = z.zone, sub = table.concat(parts, " · "),
				pill = (z.crowd or z.pace) and (busy and "contested" or "quiet") or nil,
				pillStyle = busy and "warn" or "good", icon = "Interface\\Icons\\INV_Misc_Map_01",
				tip = "What you made there: Details > Review, Which spot pays best.\nCrowding, in your copy " ..
					"of the zone: the share of hostile mobs on your nameplates someone else had tagged, how many were in view on " ..
					"average (few = farmed out), and your kill pace there against your usual (enemy nameplates must be on)." }
		end
	end
end


P.routeItems = routeItems
