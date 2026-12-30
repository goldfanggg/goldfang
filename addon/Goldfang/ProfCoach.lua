-- The skill-up coach at the profession window (2026-12-07, the owner: "why when I'm trying to skill up my skills is
-- there no advice here? ... Can you come up with a way to make this better for a user and to guide them?"; "yes go
-- ahead with all four"). With a profession window open (Cooking, First Aid or a crafting one), Goldfang's own small
-- panel beside it says what to make next and how many your bags have the mats for:
--   "Next: Spiced Wolf Meat x5 (75 -> 80)" / "mats for 3, need 2 Lean Wolf Flank"
-- a click picks that recipe in the window (where the client lets an addon), and a line for the next rank when it's due
-- ("Expert at 125: Zamja, Orgrimmar", a click points the arrow). From the companion's plan for the profession (Crafting.lua's
-- ns.ProfNext, the same list as Details > Crafting); without one, the window's own colors: the orange or yellow recipe
-- you can make now. Hidden when there's nothing to say. It never changes the game's window: it sits beside it.
-- Also here: the guide box's "As you go: keep <meat>" (ns.ProfKeepHere), from the plan's drops by zone.
local _, ns = ...

local GREY, WHITE, GOLD = "|cff8d8b85", "|cffffffff", "|cffd9aa45"
-- open: { prof, rank, max } while a profession window is open; panel: the panel once made (ProfPanel.lua has the panel itself)
local PC = {}
ns.ProfPC = PC

-- the profession whose window is open (Details > Crafting puts it on top), or nil
function ns.ProfCoachProf() return PC.open and PC.open.prof or nil end

-- how many of a step's crafts your bags have the mats for, and what's short for all n: (can, "2 Lean Wolf Flank, ...")
local function inBags(item) return C_Item.GetItemCount(item, false, false, false, false) or 0 end
local function craftable(step, n)
	local can, short = nil, {}
	for _, r in ipairs(step.reagents or {}) do
		local q, got = r.qty or 1, inBags(r.item)
		local k = math.floor(got / q)
		can = can and math.min(can, k) or k
		if got < q * n then short[#short + 1] = string.format("%d %s", q * n - got, ns.ItemName(r.item) or ("item " .. r.item)) end
	end
	return can or 0, #short > 0 and table.concat(short, ", ") or nil
end

-- what you hold that the climb leaves unused (the plan's `unused`, 2026-12-08): { item, qty, text } for those still in
-- your bags, at most the plan's count. "Sell 20 Stringy Wolf Meat on the AH: ~96c each"
function ns.ProfSpare(pl, nx)
	local out = {}
	-- (what the plan's steps still use of it stays: the bags' count less that, at most the plan's spare)
	local use = {}
	for _, m in ipairs(pl and pl.milestones or {}) do
		for _, st in ipairs(m.steps or {}) do
			for _, r in ipairs(st.reagents or {}) do use[r.item] = (use[r.item] or 0) + (r.qty or 1) * (st.n or 0) end
		end
	end
	local today
	for _, u in ipairs(pl and pl.unused or {}) do
		-- (nx, ns.ProfNext's: what this batch makes its mats from stays too. 2026-12-23, the advice review: "sell Copper
		-- Bar x6" under "Smelt Copper Bar x11", for bronze)
		-- (nor what's kept, for a later step or as you bought it: "sell Heavy Stone x23" here, with the Gold tab's "Put in the
		-- bank: Heavy Stone x23. Your professions use them later". 2026-12-23)
		local kept = ns.CraftKeep and (ns.CraftKeep(ns.PlayerName()) or {})[u.item] or 0
		local n = math.min(u.qty or 0, (C_Item.GetItemCount(u.item, true, false, true, true) or 0) - kept, inBags(u.item) - math.max(use[u.item] or 0, nx and nx.reserved and nx.reserved[u.item] or 0))
		-- (nor what today's crafts to sell use: "Empty Vial x1: sell it" beside "Craft 10 Blackmouth Oil", ten vials. 2026-12-24)
		if n > 0 and ns.BuildPlan and GetMoney then
			today = today or ns.BuildPlan(GetMoney() or 0, ns.PlayerName())
			n = math.min(n, today.left and today.left(u.item) or n)
		end
		if n > 0 then
			local where = (u.ah and u.ah > 0) and string.format("on the AH: ~%s each", ns.UI.Plain(ns.MoneyShort(u.ah)))
				or (u.vendor and u.vendor > 0) and string.format("to a vendor: %s each", ns.UI.Plain(ns.MoneyShort(u.vendor))) or "or keep it"
			out[#out + 1] = { item = u.item, qty = n,
				text = string.format("Sell %d %s %s", n, ns.ItemName(u.item) or ("item " .. u.item), where) }
		end
	end
	return out
end

-- What the panel says for a profession at rank/max: { title, sub, spell, item, recipeName, trainer = {text, tip,
-- onClick} } or nil when there's nothing to advise
function ns.ProfCoachAdvice(prof, rank, max)
	local me = ns.PlayerName()
	local pp = ns.ProfPlans(me)
	local pl = pp and pp[prof]
	local out, nx
	if pl and ns.ProfNext then
		local ok, r = pcall(ns.ProfNext, me, prof, pl)
		nx = ok and r or nil
		local x = nx and ((nx.steps and nx.steps[1]) or (nx.later and nx.later.steps and nx.later.steps[1]))
		if x then
			local s = x.step
			local can, short = craftable(s, x.n)
			out = { title = string.format("Next: %s until %d (about %d)", ns.ItemName(s.item) or "?", x.hi or s.to or rank, x.n),
				sub = (can >= x.n) and string.format(x.made and "mats for the last %d" or "mats for all %d", x.n)
					or (string.format("mats for %d", can) .. (short and (", need " .. short) or "")),
				spell = s.spell, item = s.item, recipeName = ns.ItemName(s.item),
				learn = (s.learn or 0) > 0 and not ns.RecipeKnown(s.spell) }
			if out.learn then
				local own = s.buy and s.buy.item and (C_Item.GetItemCount(s.buy.item, true, false, true, true) or 0) > 0
				local from = not s.buy and ns.TrainerFrom(s, prof)
				out.sub = (own and string.format("learn %s first · ", s.buy.name or "its recipe") or s.buy and string.format("buy %s %s first · ", s.buy.name or "its recipe", ns.RecipeFrom(s.buy))
					or string.format("learn it %s first · ", from and ("from " .. from) or "at the trainer")) .. out.sub
			end
		end
	end
	if not out and ns.windowOpen then out = ns.ProfWindowPick() end
	-- (the stock the climb leaves unused: the panel's last line when there's no rank to train, else its hover)
	local spare = pl and ns.ProfSpare(pl, nx) or {}
	if #spare > 0 then
		out = out or {}
		out.spare = spare[1].text .. (#spare > 1 and string.format(" (+%d more: Details > Professions > Crafting)", #spare - 1) or "")
	end
	local tl = ns.ProfessionTrainerLine and ns.ProfessionTrainerLine({ name = prof, rank = rank, max = max })
	if tl and tl.due then
		out = out or {}
		out.trainer = tl
	end
	return out
end

-- the panel on its own, the profession window closed (the guide box's crafting row): your climb's list where you are
function ns.ProfCoachOpen(prof)
	local live = ns.LiveProfessions and ns.LiveProfessions()[prof]
	if not (prof and ns.db) then return end
	PC.open = { prof = prof, rank = live and live.rank or 0, max = live and live.max or 0, standalone = true }
	if PC.panel then PC.panel.closed = nil end
	pcall(ns.ProfCoachRefresh)
end

-- the guide box's crafting row: in a city or an inn (where you craft and buy), your climb's next craft; a click opens
-- the panel with its list. { prof, text, tip, onClick } or nil
local climbKept, climbAt = {}, {}
local function climbRow(anywhere)
	if (not anywhere and not (IsResting and IsResting())) or ns.windowOpen then return nil end
	local me = ns.PlayerName and ns.PlayerName()
	local pp = ns.ProfPlans(me)
	-- (one at its cap waits for its trainer or book, which has a line of its own: "Cooking 150/150: Hot Lion Chops until
	-- 175". The next one you can work on, by name: the same one each time. 2026-12-24)
	local names = {}
	for prof in pairs(pp or {}) do names[#names + 1] = prof end
	table.sort(names)
	for _, prof in ipairs(names) do
		local live = ns.LiveProfessions and ns.LiveProfessions()[prof]
		if live and (live.max or 0) > 0 and (live.rank or 0) >= live.max then live = nil end
		local adv = live and ns.ProfCoachAdvice(prof, live.rank, live.max)
		if adv and adv.title then
			local p = prof
			return { prof = prof, text = string.format("%s %d/%d: %s", prof, live.rank, live.max, adv.title:gsub("^Next: ", "")),
				tip = { prof .. ": your climb", "Click: its steps on this box's Professions tab: the buys, the crafts and what's left." },
				onClick = function() ns.ShowProfTab(p) end }
		end
	end
	return nil
end
-- (kept CLIMB_KEEP seconds: the guide box asks on every redraw)
local CLIMB_KEEP = 10
function ns.ProfClimbRow(anywhere)   -- (anywhere: the Gold tab's, not only in a city or an inn)
	local k = anywhere and "any" or "rest"
	local now = GetTime and GetTime() or 0
	if now - (climbAt[k] or -1e9) > CLIMB_KEEP then climbKept[k], climbAt[k] = climbRow(anywhere) or false, now end
	return climbKept[k] or nil
end

-- the window opening, filling, closing; your bags and skill changing while it's PC.open (a moment later: the bags change
-- once per craft, and the window opens after its event)
local pending = false
local function later()
	if pending then return end
	pending = true
	local function run()
		pending = false
		if ns.windowOpen then
			local w = ns.ProfReadWindow(ns.windowOpen == "craft")
			PC.open = w
		elseif PC.open and PC.open.standalone then
			local live = ns.LiveProfessions and ns.LiveProfessions()[PC.open.prof]
			if live then PC.open.rank, PC.open.max = live.rank, live.max end
		end
		pcall(ns.ProfCoachRefresh)
	end
	if C_Timer and C_Timer.After then C_Timer.After(0.2, run) else run() end
end

local watch = CreateFrame("Frame")
for _, e in ipairs({ "TRADE_SKILL_SHOW", "TRADE_SKILL_CLOSE", "TRADE_SKILL_UPDATE", "TRADE_SKILL_LIST_UPDATE", "CRAFT_SHOW",
	"CRAFT_CLOSE", "CRAFT_UPDATE", "BAG_UPDATE_DELAYED", "SKILL_LINES_CHANGED" }) do
	pcall(watch.RegisterEvent, watch, e)
end
watch:SetScript("OnEvent", function(_, event)
	if event == "TRADE_SKILL_SHOW" or event == "CRAFT_SHOW" then
		ns.windowOpen = event == "CRAFT_SHOW" and "craft" or "trade"
		if PC.panel then PC.panel.closed = nil end
		later()
	elseif event == "TRADE_SKILL_CLOSE" or event == "CRAFT_CLOSE" then
		ns.windowOpen, PC.open = nil, nil
		if PC.panel then PC.panel.closed = nil; PC.panel:Hide() end
	elseif ns.windowOpen or (PC.open and PC.open.standalone and PC.panel and PC.panel:IsShown()) then
		later()
	end
end)

-- ---------------------------------------------------------------- "As you go: keep <meat>"
-- The plans' drops on your way (profplan's `keep`: item, how many the climb uses, {area = mob names}), indexed by zone
-- once per data and character; the guide box asks with the zone you're in (no scans of mobs or bags each frame)
local keepIdx, keepFor, keepWho = nil, nil, nil
local function keepIndex(me)
	local d = ns.ProfPlans(me)   -- (a new table each time they're worked out)
	if keepIdx and keepFor == d and keepWho == me then return keepIdx end
	keepIdx, keepFor, keepWho = {}, d, me
	for prof, pl in pairs(d or {}) do
		for _, k in ipairs(pl.keep or {}) do
			for area, mobs in pairs(k.zones or {}) do
				local a = tonumber(area)
				if a then
					keepIdx[a] = keepIdx[a] or {}
					table.insert(keepIdx[a], { item = k.item, need = k.need or 0, mobs = mobs, prof = prof })
				end
			end
		end
	end
	return keepIdx
end

local KEEP_FOR = 2   -- seconds the answer's kept: the box asks each redraw
local keptAt, keptRow = nil, nil
function ns.ProfKeepHere()
	local now = GetTime and GetTime() or 0
	if keptAt and now - keptAt < KEEP_FOR then return keptRow or nil end
	keptAt, keptRow = now, false
	if not ns.MyArea then return nil end
	local area = ns.MyArea()
	local list = area and keepIndex(ns.PlayerName())[area]
	for _, k in ipairs(list or {}) do
		local held = C_Item.GetItemCount(k.item, true, false, true, true) or 0
		if held < k.need then
			local nm = ns.ItemName(k.item) or ("item " .. k.item)
			local mobs = table.concat(k.mobs or {}, ", ")
			keptRow = { text = string.format("As you go: keep %s (%s)", nm, k.prof), item = k.item, prof = k.prof,
				tip = { "As you go: keep " .. nm, string.format("%s drop it here. Your %s climb uses %d; you have %d.", mobs ~= "" and mobs or "Mobs",
					k.prof, k.need, held), "Click: " .. k.prof .. "'s page." },
				onClick = function() if ns.ShowProfession then ns.ShowProfession(k.prof) end end }
			return keptRow
		end
	end
	return nil
end
