-- The grind and crowd lines, and the best farm (the pages of Details > Route / Quests: RoutePages.lua).
local _, ns = ...
local P = ns.P
local GREY, name, adviceFor, gain = P.GREY, P.name, P.adviceFor, P.gain
-- Questing by gold (wowgold.questroute, 2026-11-14): guide sections around your level by gold per level gained, from
-- quest gold (Classic, matched your own turn-ins), item rewards and the mobs the quests make you kill.
-- Goldfang = our own legs (wowgold.questroute.build_legs); the other keys only when another levelling guide is on this PC
local SRC_PILL = { Goldfang = "Goldfang", Zygor = "your guide", RestedXP = "your guide", Zone = "quest data" }
function ns.SourceLabel(source) return SRC_PILL[source] or source end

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
