-- Welcome and What's new (2026-11-29, the owner: "other addons have what's new pages ... And maybe a page for on first
-- run, explaining it a little and asking key settings questions"; on the mockups: "I want the new prompt to ask about
-- sharing so there's a chance more people will share ... But you can build it").
--
-- Welcome: a character's first login with the guide's first-login questions still unanswered: what Goldfang is and where
-- things are, then the route, mount money and sharing, in one place (dungeon and group quests are asked in the guide
-- box when the first one comes up, 2026-12-15, the engagement review: "about ten choices stand between install and
-- play"; the setup ends on a first look at your gold, Gold.lua's ns.FirstLook). Nothing is pre-ticked
-- for sharing, but Start needs an answer to it (a pre-ticked box isn't consent; a choice to make gets more yeses than a
-- box to tick). Skip leaves everything as it was: the Next box asks the guide's questions one at a time as before.
-- The sharing answer can't reach the companion's settings from here (an addon writes no files): it's kept in
-- GoldfangDB.shareChoice {choice, t}, and the companion applies it on its next run when it's newer than the last choice
-- made in the companion itself (wowgold.companion.apply_share_choice).
--
-- What's new: once per new version with something new for players (WHATS_NEW below has its lines; fixes = how many fixes,
-- told as a count), a few seconds after logging in, never in combat,
-- never over the welcome. /gf new brings it back. Until a sharing answer has been given anywhere, it asks once too.
local addonName, ns = ...

-- the lines for players, newest first; the version's own (Goldfang.toc) shows
ns.WHATS_NEW = {
	["0.29.149"] = {
		fixes = 2,
		"Searching, posting, canceling and buying from Goldfang's auction window work again",
		"Mail sent from Goldfang's mailbox window works again too",
	},
	["0.29.148"] = {
		fixes = 3,
		"The cheapest way to level a crafting profession is now planned without the companion too",
		"It says what to craft next, how many, what to buy and what it costs",
		"Scan prices at the auction house and the plan goes by what you'd pay there",
		"A scan also shows which recipes you know sell for a profit, without the companion",
		"You can compare what every profession costs to level from 1 to 300 without it too",
		"Without it, the guide also says which meat to keep for Cooking as you go",
	},
	["0.29.147"] = {
		"Every race has a new, much faster leveling route, with or without group quests",
		"The guide sticks to the route's order, so it changes its mind less as you play",
		"You can switch partway, and the guide picks up the new route at your level",
		"The arrow points straight at steps near you in a city",
		"Crafts to sell must make a profit at their usual price, and each one shows how much",
		fixes = 2,
	},
	["0.29.146"] = {
		"The buttons for mobs near you are smaller, with the quest beside the mob's name",
		"The guide asks before it sends you to any group quest, also one an item starts",
		"When quests pile up in a zone, the guide does them in one round, not back and forth",
	},
	["0.29.145"] = {
		"In Desolace the guide keeps to one centaur clan, the one you've joined if you have",
		"Quests that ask for a faction's standing come once you can have it",
		"Horde players who do group quests get a faster route from level 50 to 60",
		fixes = 1,
	},
	["0.29.144"] = {
		"Item tooltips say what you paid for an item and what it would make you now",
		"Flips and snipes warn you when few sales are behind the price",
		"The guide offers you another zone when all that's left in yours is above your level",
		fixes = 1,
	},
	["0.29.143"] = {
		"The buttons for mobs near you say which quest each mob is for",
		"Quests you can take show on the map again in Stranglethorn Vale and Elwynn Forest",
		fixes = 1,
	},
	["0.29.142"] = {
		"Right-click an item in the Gold tab to keep it, and you're no longer told to sell it",
		"Details > Gold lists the items you keep, and a click there lets one go again",
		"Right-click a step in the Gold tab to skip it for a day",
		"A recipe you need to learn says who teaches or sells it, and the arrow takes you there",
		"Profession plans leave out recipes that are hard to find, unless you already have them",
		"Quest items in your bank or mail are fetched from there before you're told to buy any",
		"The guide moves on when the quests left in a zone are meant for a later visit",
		"When your next step is across the sea, the way there now comes first",
		"The arrow leads you round to the way up when a quest giver stands on a ledge or mesa",
		fixes = 4,
	},
	["0.29.141"] = {
		"The guide keeps you on a quest it sent you to until it's done",
		"It goes by the level of a quest's mobs, so you do what's around you before you leave",
		"Quests that share mobs or a spot with one you're doing are taken and done together",
		"It no longer sends you after quest givers who wander a whole zone",
		"Escorts wait until you're close to their level, as their attackers can be tough",
		"One talk now hands in a quest and picks up the next one",
		fixes = 6,
	},
	["0.29.140"] = {
		"The arrow follows the guide box's tab: on Gold it leads to the vendor, bank or AH",
		"On Professions the arrow leads to what your profession's next step needs",
		"The guide causes fewer small freezes while you quest",
		"Quests where you use an item on a mob now tell you when and how to use it",
		fixes = 3,
	},
	["0.29.139"] = {
		"The guide box has icons down its left side: Leveling, Gold and Professions",
		"Professions shows one profession's steps, and they stay up at the bank or while smelting",
		"You pick which profession to follow with the icons at the top of its tab",
		"The profession window's panel has a button that keeps its steps on screen",
		"The Gold tab stops adding things to buy while you shop; sales go into the next round",
		fixes = 3,
	},
	["0.29.138"] = {
		"Hover a mob to see what you've looted from its kind and how often each thing dropped",
		"Item tooltips say which mobs gave it to you, and how sure that chance is",
		"Your farming is a new page in Details: time a farm and see what it pays you an hour",
		"You can save for an item: pick it under Goal in Settings and its price is your goal",
		"Characters shows what you own on all of them, and finds which one has an item",
		"The game no longer freezes for a moment a few seconds after you log in",
		fixes = 2,
	},
	["0.29.137"] = {
		"Leave the planned way and the line on the map now follows you, as the arrow already did",
		fixes = 1,
	},
	["0.29.136"] = {
		"The arrow follows the bends of the way, instead of pointing over a corner at a cliff",
		"The walking map was made again from the game's own files, with every building in it",
		"Walks through Blackrock Mountain and into the Hinterlands take the real road",
		"A flight you took for a quest stays for it, so the guide doesn't fly you back",
		"The Horde's route, and the Alliance's with Group quests off, are quicker from level 50",
		"Mages reach level 60 sooner: no more teleports to the city you're already in",
		"Crafts and bank trips you've begun stay on the Gold tab until they're done",
		"Mats you bought for a craft aren't put up for sale while the craft needs them",
		"Your mount's gold counts the spells you still have to buy, and letters you mailed count",
		"Parts are made from mats you hold, and bought only when that's clearly cheaper",
		"Transmutes share one cooldown, so only the best one counts in what your alchemy earns",
		"The Gold tab offers a flip only when the Flip tab does, and both leave your reserve alone",
		fixes = 85,
	},
	["0.29.134"] = {
		"Mats you bought are kept when a recipe you'll reach soon uses them, not put up for sale",
		"Mats you hold are counted once when your profession and a craft to sell both need them",
		"Crafts whose auctions keep coming back unsold are left out, unless a vendor pays enough",
		"The Buy tab shows a recipe's name, not its item number",
		fixes = 5,
	},
	["0.29.133"] = {
		"Recipes in your plan cost what they sell for on your auction house right now",
		"The price check on the Buy tab looks up the recipes you need as well as the mats",
		"Once you've bought a recipe, the plan tells you to learn it, not to buy it again",
		fixes = 3,
	},
	["0.29.132"] = {
		"Take out and Put in buttons at the bank move a Gold tab step's items for you",
		"What the plan has you craft to sell stays in the steps until it's sold, food included",
		"Crafting is its own step before posting, and shows each item you need to make",
		"Crafts that earn less than your time is worth are left out of the plan",
		"The Gold tab can list items by name instead of icons, under Settings and Display",
		"Text that ended in dots now fits, or shows in full when you point at it",
		"Click the dungeon or event that's on now to open its page",
		fixes = 3,
	},
	["0.29.131"] = {
		"Steps on the Gold tab show their items as icons, grouped by what each one is for",
		"Quest levels, gold, XP and goals come from Forever itself, for over 5,000 quests",
		"With Group quests off, the route to level 60 is about 11 to 28 hours faster",
		"The vendor panel offers what today's crafts need from that vendor",
		"The mail panel can split a stack, so you send only what a character needs",
		"Vendor flips go by what the vendor asks now, so none of them loses you gold",
		"Flips, snipes and undercut auctions that aren't worth your time are left alone",
		fixes = 7,
	},
	["0.29.130"] = {
		"The plan buys ore or stone to make a mat when that's cheaper than the finished mat",
		"The price check looks up both ways, so the choice goes by what things cost right now",
		"The Gold page shows your best eight steps, and the rest are one click away under More",
		"The plan says when to bank mats your professions use later, so they don't fill your bags",
		"Farm estimates are about a third lower, from what mobs on Forever really drop",
		"Farms and gathering runs are ones your level can reach, and count what the AH will take",
		"Spare gold goes to the character closest to its mount, in one letter instead of several",
		"A vendor or the auction house: every page and tooltip now gives the same answer",
		"The City of Dalaran is listed for Alliance players from level 29 instead of 56",
		fixes = 157,
	},
	["0.29.128"] = {
		"One click on the Buy tab checks what your plan's mats cost before you buy anything",
		"Crafts that don't pay at those prices drop out, and your gold goes to the ones that do",
		"Leveling mats are judged at today's prices, and dear ones say to gather them or wait",
		"The Gold page counts what's in your mail and leaves out mats you skip",
		"The Gold page says when a craft's mats are in your bank, so you take them out first",
		fixes = 4,
	},
	["0.29.127"] = {
		"The companion works with no other addon: your gold, professions and crafting plans too",
		"Each version of a piece of gear is priced, posted and canceled by itself",
		"The guide never suggests dropping a quest that a later quest needs",
		"Flips and Snipe work with the shared auction prices, and find more deals",
		"The gold plan uses your own ore and cloth for a craft when that beats buying bars or bolts",
		"The auction panel never posts under what a vendor pays, and Reset avoids bait prices",
		fixes = 76,
	},
	["0.29.126"] = {
		"The Gold page lists the Craftsman's Writs that pay more than they cost you",
		"A writ's tooltip says if you've already done it and who takes it",
		"Writs can go on the Buy tab, where a click searches the auction house for them",
		"You can set your own price on an item you watch, like 30g, and hear when it gets there",
		"Herbs and flasks are counted by Blizzard's December changes, and Mount Hyjal is in",
		fixes = 2,
	},
	["0.29.125"] = {
		"The companion can tell you when a watched item gets cheap or you're undercut",
		"Price alerts come as a Windows notification or in your own Discord channel",
	},
	["0.29.124"] = {
		"Click an item link in chat and Say price puts what it goes for in your chat box",
	},
	["0.29.123"] = {
		"Flip and Snipe leave out prices an item is often at: a bargain has to beat its usual low",
		"Snipe and Flip say how old their prices are, and Snipe asks for more off old ones",
		fixes = 9,
	},
	["0.29.122"] = {
		"Item tooltips say whether an item is worth more at auction, at a vendor or disenchanted",
		"Tooltips show how many of an item each of your characters holds, and who can craft it",
		"Transmutes, Mooncloth and other daily crafts are tracked on all your characters",
		"A coin sound when an auction sells, and Today shows the sales whose gold is on the way",
		"Goldfang warns you at login when gold or items in a character's mail are about to expire",
		fixes = 1,
	},
	["0.29.121"] = {
		"At level 60, the route question says what each route does once you're there",
		"The companion also suggests your epic mount at 60 from level 40, when no goal is set",
	},
	["0.29.120"] = {
		"From level 40, the suggested goal is your epic mount at 60, not riding at 40",
		"Plan and Mount money now agree on how much gold you still need at 60",
		fixes = 2,
	},
	["0.29.119"] = {
		"The AH panel's Snipe tab works without the companion, at your region's prices",
		"The Reputation page lists only the factions you can still gain, by name",
		fixes = 1,
	},
	["0.29.118"] = {
		"Gear with a valuable suffix posts at that version's price, not at your minimum",
		fixes = 1,
	},
	["0.29.117"] = {
		"The Gold tab prices craft mats at what they cost on your auction house today",
		"A buy step tells you when a mat is over your max price, or well above its usual price",
		fixes = 1,
	},
	["0.29.116"] = {
		"Make steps count to a skill, like until 147 (about 6), and end when you get there",
		"A crafting stretch keeps its recipes until you're past it, so the plan holds still",
		"The skill-up panel sits clear of the profession tabs",
	},
	-- (older versions' lines: site/whatsnew-older.json, goldfang.gg/changelog.html and CHANGELOG.md. The window shows
	-- the newest nine lines, so they never showed; 2026-12-10, a fresh install's memory: 70 KB of them. 2026-12-21,
	-- the owner: "find ways to optimize it again": 0.29.63 to 0.29.99 moved there, ~25 KB, and the companion-only lines
	-- they had. 2026-12-22: to 0.29.115)
}

-- (2026-11-29, the owner: "Yes on share everything recommendation": the auction feed shows what's listed, never what
-- sold, and Forever's own mobs have no drop rates anywhere; players' sales and loot are what fill those in)
-- (the words in the client's language where Locale.lua has them, 2026-12-13: ns.T)
local T, TF = ns.T, ns.TF
local SHARE = {
	{ key = "all", label = T("Share everything (recommended)"),
		hint = T("quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice") },
	{ key = "levelling", label = T("Share leveling data only"),
		hint = T("quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading") },
	{ key = "none", label = T("Don't share"), hint = T("nothing leaves your PC") },
}
local SHARE_WHY = T("Goldfang plans the route from how long quests really take and how fast mobs die, and its gold " ..
	"advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers " ..
	"combined from 3 or more players are published, never one player's, and never your name.")

local function version()
	local meta = C_AddOns and C_AddOns.GetAddOnMetadata
	return meta and meta(addonName, "Version") or "?"
end
local function me() return ns.PlayerName and ns.PlayerName() or "?" end
local function companion() return ns.data ~= nil end

-- the sharing answer, for the companion (GoldfangDB.shareChoice)
function ns.ShareChoose(choice)
	if not ns.db then return end
	ns.db.shareChoice = { choice = choice, t = time and time() or 0 }
end

-- ------------------------------------------------------------------ a window like Goldfang's others
local function window(name, title, w, h)
	local UI = ns.UI
	local f = CreateFrame("Frame", name, UIParent, "BackdropTemplate")
	f:SetSize(w, h)
	f:SetPoint("CENTER", 0, 80)
	f:SetFrameStrata("DIALOG")
	-- (in front of another addon's window there, as a whole, and its own background solid: 2026-12-02 in game, the
	-- owner, another addon's What's new over the same spot, both texts drawing through each other: "seems to do some
	-- weird break when overlayed with other addons"; Details.lua's fix of 2026-11-25)
	f:SetToplevel(true)
	f:SetScript("OnShow", function(self) self:Raise() end)
	f:SetMovable(true)
	f:SetClampedToScreen(true)
	f:EnableMouse(true)
	UI.Flat(f, { 0.06, 0.06, 0.07, 1 })
	f.bar = UI.TitleBar(f, title, nil, true)
	return f
end

local function text(parent, y, s, font, color)
	local fs = parent:CreateFontString(nil, "OVERLAY", font or "GameFontHighlightSmall")
	fs:SetPoint("TOPLEFT", 14, y)
	fs:SetPoint("TOPRIGHT", -14, y)
	fs:SetJustifyH("LEFT")
	fs:SetText(s)
	if color then fs:SetTextColor(color[1], color[2], color[3]) end
	return fs
end

-- the game's own radio button picture, on and off (a font may not have a dot character)
local RADIO = "|TInterface\\Buttons\\UI-RadioButton:12:12:0:0:64:16:%d:%d:0:16|t"
local RADIO_ON, RADIO_OFF = RADIO:format(16, 32), RADIO:format(0, 16)

-- a column of choices, one picked; returns a setter and its height
local function choices(parent, y, opts, picked, onPick)
	local UI = ns.UI
	local buttons, h = {}, 0
	local function show(key)
		for _, b in ipairs(buttons) do
			b:SetLabel((b.key == key and RADIO_ON or RADIO_OFF) .. " " .. b.text)
			b:SetActive(b.key == key)
		end
	end
	for i, o in ipairs(opts) do
		local b = UI.TextButton(parent, o.label, function(self) show(self.key); onPick(self.key) end, "GameFontHighlightSmall")
		b.key, b.text = o.key, o.label
		b:SetPoint("TOPLEFT", 16, y - (i - 1) * 18)
		if o.hint and b.SetScript then
			b:SetScript("OnEnter", function(self)
				if GameTooltip then GameTooltip:SetOwner(self, "ANCHOR_RIGHT"); GameTooltip:AddLine(o.hint, 1, 1, 1, true); GameTooltip:Show() end
			end)
			b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
		end
		buttons[#buttons + 1] = b
		h = h + 18
	end
	show(picked)
	return show, h, buttons
end

-- ------------------------------------------------------------------ Welcome
local welcome
function ns.WelcomeOpen()
	if not (ns.UI and ns.db) then return end
	local UI = ns.UI
	if not welcome then
		-- (the profession pick, for a character without two professions yet: its room made when the window's built)
		local nProfs = #(ns.MyProfessions and ns.MyProfessions() or {})
		local pick = nProfs < 2 and ns.GatherPickText and ns.GatherPickText() or nil
		-- (without Goldfang Guide, the levelling guide's own addon: no route, dungeon or group questions. 2026-11-29)
		local guided = ns.HasGuide
		local f = window("GoldfangWelcomeFrame", T("Welcome to Goldfang"), 460,
			(guided and 400 or 330) + (pick and 72 or 0) + ((ns.EnglishClient and not ns.EnglishClient()) and 50 or 0))
		welcome = f
		local intro = text(f, -34, T(guided and "Your next step is always in the guide box. Everything else is in " ..
			"Details. Spot a problem? Click Report at the top of Details." or "Your next gold steps are always in the guide box. " ..
			"Everything else is in Details. Spot a problem? Click Report at the top of Details."), "GameFontHighlightSmall",
			{ 0.82, 0.78, 0.70 })
		intro:SetWordWrap(true)
		-- (room for what it says: another language's words run longer than English, Locale.lua)
		local y = math.min(-78, -34 - math.ceil(intro:GetStringHeight() or 0) - 14)
		local function head(s) text(f, y, T(s), "GameFontNormalSmall", UI.GOLD); y = y - 16 end
		f.pick = {}
		local _, h
		if guided then
			head("Your route")
			-- (at 60, what each does there: GuideChoices.lua's ns.GuidePathHint, 2026-12-21)
			local at60 = UnitLevel and UnitLevel("player") >= 60 and ns.GuidePathHint
			_, h = choices(f, y, { { key = "levelling", label = at60 and ("Fastest: " .. ns.GuidePathHint("levelling"))
					or T("Fastest: the best quests for your time, to 60") },
				{ key = "all", label = at60 and ("Every quest: " .. ns.GuidePathHint("all")) or T("Every quest: zone by zone, on after 60") } },
				ns.GuidePath and ns.GuidePath() or "levelling", function(k) f.pick.path = k end)
			y = y - h - 8
		end
		head("Mount money")
		_, h = choices(f, y, guided and { { key = "yes", label = T("Add farm and AH stops when I'm short for my mount") },
			{ key = "no", label = T("The route alone") } } or { { key = "yes", label = T("Show my mount money and what I'm short") },
			{ key = "no", label = T("No thanks") } }, (ns.MountMoney and ns.MountMoney()) and "yes" or "no",
			function(k) f.pick.money = k end)
		y = y - h - 4
		-- which gathering professions pay most where you'll level (Gold.lua, 2026-11-29: "a profession pick in the welcome
		-- window"), for a character without two professions yet: advice, the trainer's yours to visit
		f.profs = text(f, y, pick or "", "GameFontHighlightSmall", { 0.72, 0.68, 0.60 })
		f.profs:SetWordWrap(true)
		y = y - (pick and 76 or 4)   -- (five lines: GatherPickText, 2026-12-14)
		-- (dungeon and group quests: the guide box asks when the first of each comes up, GuideChoices.lua)
		y = y - 6
		head("Help make Goldfang better?")
		local why = text(f, y, SHARE_WHY, "GameFontHighlightSmall", { 0.72, 0.68, 0.60 })
		f.shareWhy = why
		why:SetWordWrap(true)
		y = y - math.max(44, math.ceil(why:GetStringHeight() or 0) + 8)
		f.needsCompanion = text(f, y, "", "GameFontDisableSmall")
		-- (without it, a button to where it is: 2026-12-15, the addon-only review: the welcome named it with nothing to click)
		local get = UI.TextButton(f, T("Get the companion"), function() if ns.CompanionLink then ns.CompanionLink() end end,
			"GameFontHighlightSmall")
		get:SetPoint("TOPLEFT", f.needsCompanion, "TOPLEFT", 0, 2)
		f.getCompanion = get   -- (tests)
		y = y - (companion() and 0 or 14)
		local prior = ns.db.shareChoice and ns.db.shareChoice.choice
		f.pick.share = (prior and prior ~= "later") and prior or nil
		local _b
		f.shareSet, _b, f.shareButtons = choices(f, y, SHARE, f.pick.share, function(k) f.pick.share = k; f.shareNote:SetText("") end)
		y = y - 58
		f.shareNote = text(f, y, "", "GameFontNormalSmall", { 0.94, 0.58, 0.58 })
		why:SetWordWrap(true)
		local skip = UI.TextButton(f, T("Skip"), function()
			ns.db.welcomeDone = ns.db.welcomeDone or {}
			ns.db.welcomeDone[me()] = true
			ns.db.whatsNewSeen = version()   -- (a new player: nothing "new" next login; 2026-12-05, the review)
			f:Hide()
			if ns.TourDue then ns.TourDue() end   -- (the first-time tour, Fun.lua)
		end, "GameFontNormal")
		local start = UI.TextButton(f, T("Start"), function()
			-- (without the companion there's nothing to share yet: no pick asked; the companion asks once it's there)
			if not f.pick.share and companion() then
				f.shareNote:SetText(T("Pick one for sharing to start (you can change it any time)"))
				return
			end
			local p = f.pick
			if p.path and ns.SetGuidePath then ns.SetGuidePath(p.path) end
			if ns.SetMountMoney then ns.SetMountMoney((p.money or ((ns.MountMoney and ns.MountMoney()) and "yes" or "no")) == "yes") end
			ns.db.guideSetup = ns.db.guideSetup or {}
			-- (new to the guide, its questions answered here: "Starting from here" may be offered, Goldfang Guide's CatchUp.lua)
			if ns.db.guideSetup[me()] ~= true and ns.CatchUpNew then ns.CatchUpNew() end
			ns.db.guideSetup[me()] = true
			if p.share then ns.ShareChoose(p.share) end
			ns.db.welcomeDone = ns.db.welcomeDone or {}
			ns.db.welcomeDone[me()] = true
			ns.db.whatsNewSeen = version()   -- (the welcome stands in for this version's What's new)
			f:Hide()
			if ns.TourDue then ns.TourDue() end   -- (the first-time tour, Fun.lua)
			if ns.GuideDecided then ns.GuideDecided() end
			if ns.GuideChanged then ns.GuideChanged() end
			if ns.Print then
				ns.Print(T((p.share == "none" or not p.share) and "you're set. Details > Settings changes any of this." or
					(companion() and "you're set, and thank you for sharing: the companion picks it up on its next update." or
						"you're set, and thank you for sharing: it starts once the Goldfang companion is installed (goldfang.gg).")))
			end
		end, "GameFontNormal")
		start:SetPoint("BOTTOMRIGHT", -12, 10)
		f.startButton = start   -- (tests)
		skip:SetPoint("RIGHT", start, "LEFT", -10, 0)
		local later = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
		later:SetPoint("BOTTOMLEFT", 14, 14)
		later:SetText(T("All of it in Details > Settings later."))
	end
	-- (without the companion: one sentence in place of the choices, which would do nothing yet. 2026-12-14, the owner:
	-- "there's a step in the setup for the addon that asks about sharing, but this requires the companion, is that
	-- clear?"; the companion's What's new asks once it's installed)
	local on = companion()
	welcome.needsCompanion:SetText("")
	welcome.shareWhy:SetText(on and SHARE_WHY or T("Sharing needs the Goldfang companion, a small Windows app from goldfang.gg. " ..
		"It asks you about sharing once you install it."))
	for _, b in ipairs(welcome.shareButtons or {}) do b:SetShown(on) end
	if welcome.getCompanion then welcome.getCompanion:SetShown(not on and ns.CompanionLink ~= nil) end
	welcome:Show()
end

-- ------------------------------------------------------------------ What's new
local NEWS_LINES = 9   -- (what the window holds above the sharing question)
-- the lines about what only the companion does: not shown to a player without it (2026-12-15, the addon-only review:
-- every CurseForge update opened a list of features the player didn't have, which made the addon look broken)
ns.WHATS_NEW_COMPANION = {}
for _, l in ipairs({
	"Crafts to sell must make a profit at their usual price, and each one shows how much",
	"Profession plans leave out recipes that are hard to find, unless you already have them",
	"A recipe you need to learn says who teaches or sells it, and the arrow takes you there",
	"Crafts and bank trips you've begun stay on the Gold tab until they're done",
	"Mats you bought for a craft aren't put up for sale while the craft needs them",
	"Parts are made from mats you hold, and bought only when that's clearly cheaper",
	"Transmutes share one cooldown, so only the best one counts in what your alchemy earns",
	"The Gold tab offers a flip only when the Flip tab does, and both leave your reserve alone",
	"Mats you bought are kept when a recipe you'll reach soon uses them, not put up for sale",
	"Mats you hold are counted once when your profession and a craft to sell both need them",
	"Crafts whose auctions keep coming back unsold are left out, unless a vendor pays enough",
	"The Buy tab shows a recipe's name, not its item number",
	"Recipes in your plan cost what they sell for on your auction house right now",
	"The price check on the Buy tab looks up the recipes you need as well as the mats",
	"Once you've bought a recipe, the plan tells you to learn it, not to buy it again",
	"Take out and Put in buttons at the bank move a Gold tab step's items for you",
	"What the plan has you craft to sell stays in the steps until it's sold, food included",
	"Crafting is its own step before posting, and shows each item you need to make",
	"Crafts that earn less than your time is worth are left out of the plan",
	"The Gold page shows your best eight steps, and the rest are one click away under More",
	"The plan says when to bank mats your professions use later, so they don't fill your bags",
	"Spare gold goes to the character closest to its mount, in one letter instead of several",
	"The plan buys ore or stone to make a mat when that's cheaper than the finished mat",
	"The price check looks up both ways, so the choice goes by what things cost right now",
	"One click on the Buy tab checks what your plan's mats cost before you buy anything",
	"Crafts that don't pay at those prices drop out, and your gold goes to the ones that do",
	"Leveling mats are judged at today's prices, and dear ones say to gather them or wait",
	"The Gold page counts what's in your mail and leaves out mats you skip",
	"The Gold page says when a craft's mats are in your bank, so you take them out first",
	"The companion works with no other addon: your gold, professions and crafting plans too",
	"Flips and Snipe work with the shared auction prices, and find more deals",
	"The companion can tell you when a watched item gets cheap or you're undercut",
	"Price alerts come as a Windows notification or in your own Discord channel",
	"The companion also suggests your epic mount at 60 from level 40, when no goal is set",
}) do ns.WHATS_NEW_COMPANION[l] = true end
local function vparts(v)
	local t = {}
	for n in tostring(v or ""):gmatch("%d+") do t[#t + 1] = tonumber(n) end
	return t
end
local function vnewer(a, b)   -- a later than b, "0.29.10" after "0.29.9"
	local x, y = vparts(a), vparts(b)
	for i = 1, math.max(#x, #y) do
		if (x[i] or 0) ~= (y[i] or 0) then return (x[i] or 0) > (y[i] or 0) end
	end
	return false
end
ns.VersionNewer = vnewer   -- (tests)
-- every version's lines since the one you last saw, newest first (2026-12-05, the review: a Stable player going from
-- 0.25 to 0.29.30 saw 0.29.30's alone, and a version with no lines showed nothing)
function ns.WhatsNewLines(v, seen)
	local vs = {}
	for k in pairs(ns.WHATS_NEW) do
		if not vnewer(k, v) and (seen == nil and k == v or seen ~= nil and vnewer(k, seen)) then vs[#vs + 1] = k end
	end
	table.sort(vs, function(a, b) return vnewer(a, b) end)
	local out, more = {}, 0
	local own = not (ns.HasCompanion and ns.HasCompanion())
	local keep, fixes = {}, 0
	for _, k in ipairs(vs) do
		local ls = {}
		for _, l in ipairs(ns.WHATS_NEW[k]) do
			if not (own and ns.WHATS_NEW_COMPANION[l]) then ls[#ls + 1] = l end
		end
		-- (a version's fixes, a count, not lines: "and N fixes" under what's new, and a version of fixes alone opens
		-- nothing, its count carried to the next that has something new. 2026-12-18, the owner: "yes do the What's new
		-- change", the improvement plan's decision 3: a window for every version, most of them fixes)
		fixes = fixes + (tonumber(ns.WHATS_NEW[k].fixes) or 0)
		if #ls > 0 then keep[#keep + 1] = { k = k, ls = ls } end
	end
	for _, x in ipairs(keep) do
		local k, ls = x.k, x.ls
		if #keep > 1 and #out < NEWS_LINES - 1 then out[#out + 1] = "|cff9d9d9d" .. k .. "|r" end
		for _, l in ipairs(ls) do
			if #out < NEWS_LINES then out[#out + 1] = "|cffd9aa45-|r " .. l else more = more + 1 end
		end
	end
	if more > 0 then
		out[#out] = string.format("|cff9d9d9d...and %d more%s: goldfang.gg/changelog.html|r", more + 1,
			fixes > 0 and string.format(", and %d fix%s", fixes, fixes == 1 and "" or "es") or "")
	elseif #out > 0 and fixes > 0 then
		out[#out + 1] = string.format("|cff9d9d9d...and %d fix%s: goldfang.gg/changelog.html|r", fixes, fixes == 1 and "" or "es")
	end
	return out
end

local news
function ns.WhatsNewOpen(force)
	if not (ns.UI and ns.db) then return end
	local v = version()
	local lines = ns.WhatsNewLines(v, (not force) and ns.db.whatsNewSeen or nil)
	if #lines == 0 then
		if force and ns.Print then ns.Print("nothing new to show for " .. v .. ": the changelog is at goldfang.gg") end
		return
	end
	local UI = ns.UI
	if not news then
		news = window("GoldfangWhatsNewFrame", T("What's new"), 440, 300)
		news.body = text(news, -36, "", "GameFontHighlightSmall")
		news.body:SetSpacing(4)
		news.ask = text(news, -170, "", "GameFontHighlightSmall", { 0.82, 0.78, 0.70 })
		-- (under the lines, however many they wrap to)
		news.ask:ClearAllPoints()
		news.ask:SetPoint("TOPLEFT", news.body, "BOTTOMLEFT", 0, -12)
		news.ask:SetPoint("TOPRIGHT", news.body, "BOTTOMRIGHT", 0, -12)
		local function answered(choice, thanks)
			ns.ShareChoose(choice); news.ask:SetText(thanks or "")
			news.shareYes:Hide(); news.shareSome:Hide(); news.shareNo:Hide()
		end
		local THANKS = T("Thank you: the companion picks it up on its next update.")
		news.shareYes = UI.TextButton(news, T("Share everything"), function() answered("all", THANKS) end, "GameFontNormal")
		news.shareSome = UI.TextButton(news, T("Leveling only"), function() answered("levelling", THANKS) end, "GameFontNormal")
		news.shareNo = UI.TextButton(news, T("Not now"), function() answered("later") end, "GameFontNormal")
		news.shareYes:SetPoint("TOPLEFT", news.ask, "BOTTOMLEFT", -2, -10)
		news.shareSome:SetPoint("LEFT", news.shareYes, "RIGHT", 10, 0)
		news.shareNo:SetPoint("LEFT", news.shareSome, "RIGHT", 10, 0)
		local close = UI.TextButton(news, T("Close"), function() news:Hide() end, "GameFontNormal")
		close:SetPoint("BOTTOMRIGHT", -12, 10)
		local again = news:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
		again:SetPoint("BOTTOMLEFT", 14, 14)
		again:SetText(T("Details > Settings > Help shows this again"))
	end
	-- (the version in the title, 2026-12-05, the owner: "on this window we could add the version number? so it's clear?":
	-- a label at the top right was drawn under the title bar, so it never showed)
	news.bar.title:SetText(TF("What's new in {1}", v))
	news.body:SetText(table.concat(lines, "\n"))
	-- (sharing, asked once until there's an answer: players who never saw the welcome, with the companion)
	local ask = companion() and not ns.db.shareChoice
	news.ask:SetText(ask and (T("Help make Goldfang better?") .. " " .. SHARE_WHY) or "")
	news.shareYes:SetShown(ask)
	news.shareSome:SetShown(ask)
	news.shareNo:SetShown(ask)
	-- (as tall as its text: 36 above the lines, 44 for the bottom row, the question and its buttons between)
	local h = 36 + (news.body:GetStringHeight() or 0) + 44
	if ask then h = h + 12 + (news.ask:GetStringHeight() or 0) + 10 + UI.TITLE_H end
	news:SetHeight(math.max(300, math.ceil(h)))
	ns.db.whatsNewSeen = v
	news:Show()
end

-- ------------------------------------------------------------------ when
local function due()
	if not ns.db then return end
	if InCombatLockdown and InCombatLockdown() then return "combat" end
	ns.db.welcomeDone = ns.db.welcomeDone or {}
	-- (without Goldfang Guide: a character not yet asked about Mount money, not a bank. 2026-11-29, the split)
	local unasked = ns.HasGuide and (ns.GuideOn and ns.GuideOn() and ns.GuideFirstAsk and ns.GuideFirstAsk())
		or (not ns.HasGuide and ns.MountMoneySaved and ns.MountMoneySaved() == nil and not (ns.IsBank and ns.IsBank(me())))
	if not ns.db.welcomeDone[me()] and unasked then
		ns.WelcomeOpen()
		return
	end
	if ns.db.whatsNewSeen ~= version() and #ns.WhatsNewLines(version(), ns.db.whatsNewSeen) > 0 then ns.WhatsNewOpen() end
end
ns.WelcomeDue = due   -- (tests)

-- the other versions' lines are for someone who comes from an older one: else they go (2026-12-23, ~20 KB)
local function forget()
	local v, seen = version(), ns.db and ns.db.whatsNewSeen
	if not ns.db or not (seen == nil or seen == v) then return end
	local own, only = ns.WHATS_NEW[v], {}
	for _, l in ipairs(own or {}) do only[l] = ns.WHATS_NEW_COMPANION[l] end
	ns.WHATS_NEW, ns.WHATS_NEW_COMPANION = { [v] = own }, only
end
ns.WhatsNewForget = forget   -- (tests)

local f = CreateFrame("Frame")
pcall(f.RegisterEvent, f, "PLAYER_ENTERING_WORLD")
pcall(f.RegisterEvent, f, "PLAYER_REGEN_ENABLED")
local waiting = false
f:SetScript("OnEvent", function(_, event, isLogin, isReload)
	if event == "PLAYER_ENTERING_WORLD" then
		if not (isLogin or isReload) then return end   -- (not every loading screen)
		forget()
		if C_Timer and C_Timer.After then C_Timer.After(4, function() waiting = due() == "combat" end) end
	elseif event == "PLAYER_REGEN_ENABLED" and waiting then
		waiting = false
		due()
	end
end)
