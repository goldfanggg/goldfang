-- What /goldfang and /gf do. Compiled when one is first typed (ns.LaterFile): 2026-12-27, the memory budget
local _, core = ...
core.LaterFile("Commands", "SlashCommand", [==[
local _, ns = ...
local floor = math.floor
-- the levelling guide's commands (Goldfang Guide, its own addon since 2026-11-29): without it, they say where it is
local GUIDE_CMDS = { guide = true, stay = true, steps = true, leaveout = true, unskip = true, path = true, dungeon = true,
	event = true, events = true, rep = true, group = true, dungeons = true, cleanup = true, catchup = true, skip = true, arrow = true }
function ns.SlashCommand(msg)
	local raw = strtrim(msg or "")
	msg = raw:lower()
	if not ns.HasGuide and GUIDE_CMDS[msg:match("^(%S+)") or ""] then
		ns.Print("that's the leveling guide's: tick Goldfang Guide in the AddOns list (the AddOns button on the character " ..
			"screen) to use it.")
		return
	end
	if msg == "" then   -- (Details at Today, or closed if it's open: 2026-12-03, two layers)
		if ns.TogglePlan then ns.TogglePlan() end
	elseif msg == "tooltip" then
		ns.db.settings.tooltip = not ns.db.settings.tooltip
		ns.Print("tooltip lines " .. (ns.db.settings.tooltip and "on" or "off"))
	elseif msg:match("^reserve") then
		local v = ns.ParseMoney(msg:gsub("^reserve%s*", ""))
		if v then
			ns.db.settings.reserve = v
			ns.Print("keeping " .. ns.Money(v) .. " out of the craft budget")
			if ns.RefreshPlan then ns.RefreshPlan() end
		else
			ns.Print("reserve is " .. ns.Money(ns.Reserve and ns.Reserve() or 0) .. ". Set it with e.g. /gf reserve 50s or /gf reserve 1g")
		end
	elseif msg == "crowd" then
		if ns.CrowdDebug then ns.CrowdDebug() end
	elseif msg == "holds" then
		ns.db.settings.holds = not ns.HoldsOn()
		ns.Print(ns.HoldsOn() and "hold flips and gear snipes on: they can sit for days before they sell."
			or "hold flips and gear snipes paused (quick flips, trade-goods snipes and resets stay on).")
		if ns.AHInvalidate then ns.AHInvalidate("flip") end
		if ns.RefreshPlan then ns.RefreshPlan() end
	elseif msg == "train" then   -- what the guide thinks you could train, and what it last read from your trainer
		if ns.TrainReport then ns.TrainReport() end
	elseif msg == "check" then
		if ns.PrintSelfCheck then ns.PrintSelfCheck() end
	elseif msg == "hour" or msg:match("^hour%s+%d+") then   -- got an hour? (Gold.lua)
		if ns.HourPrint then ns.HourPrint(tonumber(msg:match("(%d+)")) or 60) end
	elseif msg == "watch" or msg:match("^watch%s") then   -- price alerts for an item (Gold.lua): a link or a name
		local arg = strtrim(raw:sub(6))
		local id = ns.ItemFromText and ns.ItemFromText(arg)
		if not id then
			local n = 0
			for _ in pairs(ns.Watched and ns.Watched() or {}) do n = n + 1 end
			ns.Print(string.format("/gf watch <item link or name>: Goldfang tells you when it's 20%%+ under its usual price " ..
				"(you watch %d; Details > Gold lists them).", n))
		else
			local on = ns.WatchToggle(id)
			ns.Print(((ns.ItemName and ns.ItemName(id)) or ("item " .. id)) .. (on and ": watching its price (Details > Gold)." or ": not watching it now."))
			if ns.RefreshDetails then ns.RefreshDetails() end
		end
	elseif msg == "new" or msg == "whatsnew" then   -- (Welcome.lua)
		if ns.WhatsNewOpen then ns.WhatsNewOpen(true) end
	elseif msg == "board" or msg:match("^board ") then   -- the leaderboard on goldfang.gg (Fun.lua)
		if ns.BoardCommand then ns.BoardCommand(raw:sub(7)) end
	elseif msg == "brag" then   -- your week, to copy into the Discord (Fun.lua)
		if ns.Brag then ns.Brag() end
	elseif msg == "tour" then   -- the first-time tour again (Fun.lua)
		if ns.Tour then ns.Tour() end
	elseif msg == "speed" or msg:match("^speed ") then   -- Goldfang's own slow moments (Speed.lua; Details > Settings > Help > Speed)
		if ns.SpeedPart then ns.SpeedPart("show").command(msg:sub(7)) end
	elseif msg == "trophies" then   -- (Fun.lua, 2026-11-30)
		if ns.ShowDetails then ns.ShowDetails("trophies") end
	elseif msg == "bounty" then
		local s = ns.BountyText and ns.BountyText()
		ns.Print(s and (s .. ".") or ("No bounty today (" .. ns.SettingPath("fun", "Daily bounty") .. ")."))
	elseif msg == "race" then
		local s = ns.RaceLine and ns.RaceLine()
		ns.Print(s and s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "") or "No gold race: it runs in a party where others have Goldfang.")
	elseif msg == "welcome" then
		if ns.WelcomeOpen then ns.WelcomeOpen() end
	elseif msg == "why" then   -- what the guide was thinking, saved for its author to play again (Goldfang_Guide's Why.lua)
		if ns.GuideWhy then ns.GuideWhy() else ns.Print("/gf why needs Goldfang Guide ticked in the AddOns list.") end
	elseif msg == "bug" or msg == "report" or msg == "idea" then   -- (Report.lua; not "route": that's Details' Route)
		if ns.ReportOpen then ns.ReportOpen(msg == "idea" and "idea" or "bug") end
	elseif msg == "scan" then   -- the AH price scan (Scan.lua), as the AH panel's "Scan prices" button
		C_Timer.After(0, ns.ScanSay)   -- (not from here: this file is kept as text, and the game blocks AH requests from that)
	elseif msg == "bank" then
		local me = ns.PlayerName()
		local on = not (ns.IsBank and ns.IsBank(me))
		ns.SetBank(me, on)
		ns.Print(on and (me .. " is now a bank character: no leveling, questing or training steps for it. /gf bank again to undo.")
			or (me .. " is a normal character again."))
	elseif msg == "settings" or msg:match("^settings ") then
		-- the Settings, in the Details window (2026-11-27): /gf settings guide opens a category (its key or the start
		-- of its name: goal, guide, quests, money, characters, display)
		local want, cat = strtrim(msg:sub(10)):lower(), nil
		if want ~= "" then
			for _, c in ipairs(ns.SETTINGS or {}) do
				if not cat and (c.key == want or c.label:lower():sub(1, #want) == want) then cat = c.key end
			end
		end
		if ns.PlanTab then ns.PlanTab(cat and ("settings_" .. cat) or "settings") end
	elseif msg == "details" or msg == "summary" or msg == "today" or msg == "gold" or msg == "route" or msg == "market" or msg == "smithing" or msg == "crafting" or msg == "flips" or msg == "alts" or msg == "week" or msg == "stats" or msg == "quests" or msg == "plan" or msg == "characters" or msg == "review" then
		-- the window's tabs (details = Market, summary = Today, as before the tabs)
		local tab = msg == "details" and "market" or msg == "summary" and "today" or msg == "crafting" and "smithing" or msg
		if ns.PlanTab then ns.PlanTab(tab) end
	elseif msg == "reset" then
		ns.db.settings.window = nil
		if ns.db.settings.details then
			local d = ns.db.settings.details
			d.point, d.rel, d.x, d.y = nil, nil, nil, nil
		end
		ns.Print("window positions reset; /reload to apply")
	elseif msg == "ah" then
		ns.db.settings.ahPanel = ns.db.settings.ahPanel == false
		ns.Print("AH panel " .. (ns.db.settings.ahPanel and "opens with the auction house" or "off"))
	elseif msg == "vendor" then
		ns.db.settings.vendorPanel = ns.db.settings.vendorPanel == false
		ns.Print("vendor panel " .. (ns.db.settings.vendorPanel and "opens at merchants" or "off"))
	elseif msg:match("^maxprice") then
		local pct, range = ns.SetMaxPricePct(msg:gsub("^maxprice%s*", ""))   -- (one setter with Settings: Plan.lua)
		if pct then
			ns.Print(string.format("Buy tab max price = %d%% of the plan's price", pct))
		else
			ns.Print("usage: /gf maxprice 120  (percent of the plan's price, " .. range .. ")")
		end
	elseif msg == "guide" then   -- the levelling guide on or off
		ns.db.settings.guide = ns.db.settings.guide == false
		if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		ns.Print("Leveling guide " .. (ns.db.settings.guide ~= false and "on" or "off"))
	elseif msg == "guide reset" then   -- the steps you skipped, back
		if ns.GuideResetSkips then ns.GuideResetSkips() end
		-- (2026-11-22 review: quests left out on all your characters stay out, as you said Yes to them; it says where they
		-- come back)
		local out = ns.GuideLeftOutCount and ns.GuideLeftOutCount() or 0
		ns.Print("Guide: skipped steps are back." .. (out > 0 and string.format(
			" %d %s left out on all your characters (Details > Guide brings %s back).", out, out == 1 and "quest is" or "quests are",
			out == 1 and "it" or "them") or ""))
	elseif msg == "stay" then   -- keep the guide in this zone, or follow the route again
		if ns.GuideStay then ns.GuideStay() end
	elseif msg == "near" or msg:match("^near ") then   -- the arrow to the nearest repair, inn, trainer... (Services.lua)
		if ns.Near then ns.Near(msg:sub(6)) end
	elseif msg == "steps" then   -- the guide's full step list (Details > Guide)
		if ns.ShowDetails then ns.ShowDetails("guide") end
	elseif msg == "leaveout yes" or msg == "leaveout no" then   -- the guide's question after two skips (Guide.lua)
		if not (ns.GuideLeaveOut and ns.GuideLeaveOut(msg == "leaveout yes")) then ns.Print("Guide: nothing to answer.") end
	elseif msg == "learned" then   -- what Goldfang has learned from your play so far (Learn.lua)
		if ns.LearnReport then ns.LearnReport() end
	elseif msg == "unskip" then   -- bring back the last step you skipped
		local ok, why = true, nil
		if ns.GuideUnskip then ok, why = ns.GuideUnskip() end
		if not ok and not why then ns.Print("Guide: nothing skipped.") end   -- (why: it said so, a quest left out everywhere)
	elseif msg == "scale" or msg:match("^scale ") then   -- the size of Goldfang's frames (Settings > Size)
		-- 2026-11-22: an older "^scale" branch above caught this first and set only the window's own scale, which
		-- ns.ApplyScale then put back to Settings > Size within a second; that branch is gone
		if ns.SetScale(msg:match("^scale%s+(%S+)")) then
			ns.Print(string.format("Size: %d%%", math.floor(ns.db.settings.scale * 100 + 0.5)))
			if ns.RefreshPlan then ns.RefreshPlan() end
		else
			ns.Print(string.format("Size: %.2f (/gf scale 0.6 to 1.6)", ns.db.settings.scale or 1))
		end
	elseif msg == "path" or msg:match("^path ") then   -- the route: levelling or completionist
		-- (2026-11-25, the paths collapsed: Levelling or Completionist, and Mount money on top, /gf money; the old names
		-- still work: fast is Levelling, gold and balanced Levelling with Mount money on)
		local want = msg:match("^path%s+(%S+)")
		local map = { levelling = "levelling", leveling = "levelling", level = "levelling", all = "all",
			completionist = "all", complete = "all", fast = "levelling", gold = "levelling", balanced = "levelling",
			fastest = "levelling", every = "all" }   -- (Fastest and Every quest: the names shown since 2026-12-07)
		if want and ns.SetGuidePath and ns.SetGuidePath(map[want]) then
			if (want == "gold" or want == "balanced" or want == "fast") and ns.SetMountMoney then ns.SetMountMoney(want ~= "fast") end
			ns.Print("Guide: the " .. ns.GuidePathName() .. " route" .. (ns.MountMoney() and ", Mount money on." or "."))
		else
			ns.Print("Guide route: " .. (ns.GuidePathName and ns.GuidePathName() or "Fastest") .. " (/gf path fastest or every)")
		end
	elseif msg == "money" or msg:match("^money ") then   -- Mount money on or off (Settings > Mount money)
		local want = msg:match("^money%s+(%S+)")
		local on
		if want == "on" or want == "yes" then on = true elseif want == "off" or want == "no" then on = false
		elseif not want then on = not ns.MountMoney() end
		if on ~= nil and ns.SetMountMoney then
			ns.SetMountMoney(on)
			ns.Print("Mount money " .. (on and "on: farm stops when you're behind for the level 40 and 60 mounts, and the " ..
				"quests after 60 that pay well." or "off."))
		else
			ns.Print("Mount money: " .. (ns.MountMoney() and "on" or "off") .. " (/gf money on or off)")
		end
	elseif msg == "dungeon" or msg:match("^dungeon ") then   -- plan a dungeon run, or what's at its best now
		if ns.DungeonCommand then ns.DungeonCommand(msg:sub(9)) end
	elseif msg == "autoaccept" then   -- auto-accept quests on or off (Settings)
		ns.db.settings.autoAccept = not ns.db.settings.autoAccept
		ns.Print("Auto-accept quests: " .. (ns.db.settings.autoAccept and "on (hold Shift to stop it for one)" or "off"))
	elseif msg == "autoturnin" then   -- auto turn-in on or off (Settings)
		ns.db.settings.autoTurnIn = not ns.db.settings.autoTurnIn
		ns.Print("Auto hand-in quests: " .. (ns.db.settings.autoTurnIn and "on (a reward to choose waits for you; hold Shift to stop it for one)" or "off"))
	elseif msg == "event" or msg:match("^event ") or msg == "events" then   -- follow a world event's guide (Events.lua)
		if ns.EventCommand then ns.EventCommand(msg == "events" and "" or msg:sub(7)) end
	elseif msg == "class" or msg:match("^class ") then   -- your class quests first, or back to the route (Classes.lua)
		if ns.ClassCommand then ns.ClassCommand(msg:sub(7)) end
	elseif msg == "rep" or msg:match("^rep ") then   -- plan a faction's reputation quests
		if ns.RepCommand then ns.RepCommand(msg:sub(5)) end
	elseif msg == "xp" then   -- XP per hour, time to level, time per level
		if ns.PaceReport then ns.PaceReport() end
	elseif msg == "group" then   -- group and elite quests in the guide, or solo
		ns.db.settings.groupQuests = ns.db.settings.groupQuests == false
		if ns.db.settings.groupQuests then ns.db.groupChoice = nil end   -- (on again: each asked afresh)
		if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		ns.Print("Guide: group quests " .. (ns.db.settings.groupQuests ~= false and "in (asked once each)" or "out (solo)"))
	elseif msg == "goal60" or msg:match("^goal60 ") then   -- Mount money's target at 60
		local v = ns.ParseMoney and ns.ParseMoney(msg:match("^goal60%s+(.+)$") or "")
		if v and v > 0 and ns.SetGoal60(v) then
			ns.Print("Gold at 60: " .. ns.UI.PlainShort(v) .. " (Mount money aims for it).")
		else
			ns.Print("Gold at 60: " .. ns.UI.PlainShort(ns.db.settings.goal60 or 10000000) .. " (/gf goal60 1000g)")
		end
	elseif msg == "dungeons" then   -- dungeon quests in the route, or solo questing only
		ns.db.settings.dungeonQuests = ns.db.settings.dungeonQuests == false
		if ns.GuideDecided then ns.GuideDecided(); ns.GuideChanged() end
		ns.Print("Guide: dungeon quests " .. (ns.db.settings.dungeonQuests ~= false and "in your route" or "out (solo questing only)"))
	elseif msg == "cleanup" then   -- the quests in your log the guide won't use
		if ns.GuideCleanup then ns.GuideCleanup() end
	elseif msg == "catchup" then   -- starting from here: the catch-up card (Details > Guide > Catch up from here)
		if ns.CatchUpCommand then ns.CatchUpCommand() end
	elseif msg == "bags" then   -- the least valuable thing in your bags, in the Next box always or only when nearly full
		if ns.BagsToggle then ns.BagsToggle() end
	elseif msg == "skip" then   -- skip the guide's current step
		if ns.GuideSkip then ns.GuideSkip() end
	elseif msg == "arrow" then   -- the arrow on or off
		ns.db.settings.arrow = ns.db.settings.arrow == false
		if ns.GuideChanged then ns.GuideChanged() end
		ns.Print("Arrow " .. (ns.db.settings.arrow ~= false and "on" or "off"))
	elseif msg == "next" then   -- the Next box on or off
		ns.db.settings.questTracker = ns.db.settings.questTracker == false
		if ns.db.settings.questTracker then ns.db.settings.trackerCollapsed = nil end
		if ns.RefreshTracker then ns.RefreshTracker() end
		ns.Print("Guide box " .. (ns.db.settings.questTracker and "on" or "off: /gf next brings it back"))
	elseif msg == "session" then
		local delta, perHour, secs = ns.SessionStats()
		if delta then
			ns.Print(string.format("this session: %s in %d min (%s / hour)", ns.Money(delta), floor(secs / 60), ns.Money(perHour)))
		end
	else
		ns.Print("/gf - toggle the window · /gf today|plan|settings - the summary · /gf gold|route|quests|crafting|market|flips|characters|review - a Details section · /gf hour 60 - got an hour? a gold plan for it · /gf watch <item> - tell me when it's cheap · /gf check - does everything work on this client · /gf bug (or /gf idea) - report a bug, a route oddity or an idea · /gf new - what's new · /gf welcome - the welcome and its questions · /gf reserve 50s - gold to keep out of the budget · /gf bank - mark this character as a bank (no leveling steps) · /gf holds - hold flips and gear snipes on/off (off by default) · /gf guide - leveling guide on/off · /gf path fastest|every - the guide's route · /gf money on|off - mount money stops · /gf skip - skip the guide's step · /gf bags - the least valuable thing in your bags (click sells at a vendor, shift-click deletes) ·/gf stay - keep the guide in this zone · /gf arrow - arrow on/off · /gf next - Guide box on/off · /gf ah - AH panel on/off · /gf vendor - merchant panel on/off · /gf maxprice 120 - Buy tab max price, % of the plan's price · /gf scale 0.8 - size of the window, Guide box, arrow and buttons (or Ctrl+wheel) · /gf reset - reset window position · /gf session - gold this session · /gf learned - what Goldfang has learned from your play · /gf speed - Goldfang's slow moments (Details > Settings > Help > Speed) · /gf tooltip - toggle tooltip lines")
	end
end
]==])
