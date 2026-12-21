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
	["0.29.116"] = {
		"Make steps count to a skill, like until 147 (about 6), and end when you get there",
		"A crafting stretch keeps its recipes until you're past it, so the plan holds still",
		"The skill-up panel sits clear of the profession tabs",
	},
	["0.29.115"] = {
		"Crafts you've made come off the batch's mats and Post step, not just its Make step",
		"The Smelt step counts smelts, so Bronze Bars read as 29 smelts, makes 58",
		fixes = 2,
	},
	["0.29.114"] = {
		"The guide waits until an item can drop before sending you to farm the quest it starts",
	},
	["0.29.113"] = {
		"The Post tab now names the exact version of the gear in your bags that it will post",
		"The companion has a new look: a menu on the left and pages that fit without scrolling",
		"The companion's Your week shows where your gold came from and your best sellers",
		fixes = 1,
	},
	["0.29.112"] = {
		"Details > Crafting compares every profession: its cost to reach 300 and what it earns",
		"Profession plans now work without any other addon installed",
		"Profession plans can buy a recipe from a vendor or the AH when that's the cheaper way up",
		fixes = 1,
	},
	["0.29.111"] = {
		"Hover the tray icon to see your best gold an hour, flips waiting and your mount's progress",
		"Settings can give this PC a new key if you think someone copied its Goldfang files",
		"The companion's first run explains itself, and says why there are no prices yet",
		fixes = 5,
	},
	["0.29.110"] = {
		"The companion tells you when another PC joins your Goldfang account, so you can remove it",
		"Move codes from the website now need a fresh login, and the companion makes them any time",
		fixes = 5,
	},
	["0.29.109"] = {
		"The companion's weekly report is easier to read, and opens from Your week",
		"The companion downloads auction prices only when they have changed, using less data",
		fixes = 2,
	},
	["0.29.108"] = {
		"Report a problem from the companion's Settings, and see every line before it's sent",
		"The companion keeps a week of file copies and 3 backups, freeing gigabytes of space",
		"Settings shows how much space Goldfang uses, with a button to free up space now",
		fixes = 2,
	},
	["0.29.107"] = {
		"The companion's main screen now shows Your week: gold earned, hours, quests and a chart",
		"You can remove a PC from your account on your goldfang.gg dashboard",
		"The companion's status line now says when your prices are old, not always up to date",
		"Battle.net sign-in from the companion is safer: the companion on your PC finishes it",
		fixes = 6,
	},
	["0.29.106"] = {
		"Sign in with Battle.net in the companion's settings so a new PC keeps your stats",
		"No Battle.net? A move code from your old PC brings your stats to the new one",
		"Your dashboard on goldfang.gg can now log in with Battle.net on any device",
	},
	["0.29.105"] = {
		"Tooltips and the Post tab now price each version of an item, such as gear of the Bear",
		"The companion now updates after you log out or reload, so prices are fresh at login",
		"The companion's window now shows your plan: best gold an hour, flips and your goal",
		"With group quests off, the route reaches level 60 sooner for every race and class",
		fixes = 1,
	},
	["0.29.104"] = { fixes = 2 },
	["0.29.103"] = {
		"The arrow now says when a cliff is in the way, and how far it is in a straight line",
		"A rare mob with several spawn points now says how many, and each is marked on your map",
		"What's new now opens only when there's something new, with fixes shown as a count",
		"Rankings and the guild goal now wait until enough players use Goldfang",
		fixes = 2,
	},
	["0.29.102"] = {
		"The arrow and map lines no longer point up a cliff when the way up is round the mesa",
		"With several places to go, the guide now picks the closest on foot, not in a straight line",
		"Your daily plan now says when there are no safe flips, and points you to the Snipe tab",
	},
	["0.29.101"] = {
		"Both leveling routes reach level 60 sooner for every race and class, often 2 to 4 hours",
		"Skyborne characters are now part of every route test",
		"Auto-accept now takes only the quests the guide lists, not every quest a giver has",
		"The guide no longer takes a later visit's quests early from the same quest giver",
		"Near level 60, the guide skips quests you would only hand in after reaching 60",
	},
	["0.29.100"] = {
		"The big map's lines to your later steps no longer move around as you walk",
		"The Horde leveling route now reaches level 60 about 2 to 3 hours sooner",
		"Leveling solo as Horde, you now reach level 60 about 5 to 6 hours sooner",
	},
	["0.29.99"] = {
		"The arrow now finds the way up to quests on mesa tops and ledges, over bridges and ramps",
		"The Alliance leveling route reaches level 60 about an hour sooner",
		"A hand-in moved to the top of the guide now says why it's there",
		"Details > Class quests and Details > Dungeons now agree with the guide box",
	},
	["0.29.98"] = {
		"Class quests that teach you a tool, like a pet, a totem or bear form, now come first",
		"Your hearthstone works across continents, and the guide now says when that is quicker",
		"The map's line now follows the arrow, with flights drawn dashed to where they land",
		"The guide can take you down a short drop when it saves a long walk around",
		"The arrow no longer points back the way you came on a way it found earlier",
		"Quests from another race's starting zone stay off your route and your class list",
	},
	["0.29.97"] = {
		"Your first login after the weekly reset shows a card with your last week",
		"Class farms show your own measured rate after half an hour in the dungeon",
		"Setting up a new character takes one screen, and ends on your gold and your mount",
		"The Gold tab will say which of your raid items sell best that day, once two weeks agree",
		"The map's route line now stops where you fly or leave the map, as the guide does",
		"Class quests now lists the ones done inside a dungeon, with the dungeon named",
		"Take all gold now takes every gold mail, even many alike from the same sales",
	},
	["0.29.96"] = {
		"Start a gold plan on the Gold page, and a card shows whether it paid",
		"Leveling up now says how the level compared with your own usual pace",
		"Rare Hoard finds get a card that stays until you close it",
		"Today's bounty now has its own row in the guide box",
	},
	["0.29.95"] = {
		"Goldfang now notices when a vendor changes a price, and its flips and plans follow",
		"Mail errands no longer send away materials your own crafting still needs",
		"Setting up the companion is quicker, and its window says the one step left in the game",
	},
	["0.29.94"] = {
		"The crafting plan now shows how much gold it saves over buying every material",
		"Pages that need the companion now say what they'd show you and why",
		"The auction house's Buy, Flip and Snipe tabs explain what the companion finds there",
	},
	["0.29.93"] = {
		"Without the companion, the Gold tab now shows your mount money and what to post or gather",
		"After a couple of hours of play, the Gold tab says how many hours your mount is away",
		"Item tooltips now show your own price scan first, and how old the region's prices are",
		"When the prices Goldfang came with are over a week old, Today and the Gold tab say so",
		"The auction house's Buy, Flip and Snipe tabs link to the companion",
	},
	["0.29.92"] = {
		"The Gold tab shows your goal and its progress bar at the top of the box",
		"The Gold tab's goal no longer runs under the settings gear",
		"In a city or an inn, the Gold tab updates within seconds of buying or selling",
	},
	["0.29.91"] = {
		"Your crafting batch now stays the same until you've made it, so the buy list stops growing",
		"Your crafting plan keeps its recipes unless another is clearly cheaper, and says why",
		"When your bags are nearly full, the crafting list says what to sell and what to bank",
		"Without the companion, the welcome no longer asks a sharing question it can't use",
	},
	["0.29.90"] = {
		"The guide box's Gold tab now shows only your gold steps, no quests",
		"Rows in the guide box no longer overlap when their text wraps",
		"Your goal in the guide box's title bar no longer runs over the Details button",
	},
	["0.29.89"] = {
		"The Post tab keeps the mats your profession climbs still need, and lists what it kept",
		"Details > Settings > Money and AH > Keep mats for my professions turns that off",
		"Expert and Artisan training now sends you to a trainer who teaches that rank",
		"Post prices now undercut stacks on the AH too, not only single items",
	},
	["0.29.88"] = {
		"The guide box has two tabs now: Leveling, and Gold for your gold steps",
		"The Gold tab shows your goal, your gold steps and your crafting climb's next craft",
		"In a fight the guide box always shows Leveling",
	},
	["0.29.87"] = {
		"The skill-up panel beside a profession window now shows your whole crafting list",
		"In a city or an inn, the guide box has a row that opens your crafting list",
		"A hidden guide box comes back with a click on the Goldfang minimap button",
		"The AH Buy tab now holds only what you've added to it",
		"The skill-up panel no longer spills its text out of its box",
	},
	["0.29.86"] = {
		"A crafting step now counts down as you make each item, and says when one more is needed",
		"Steps waiting on a mat over your max say so, with what you can gather and do meanwhile",
		"Crafting plans explain when buying a mat beats making it from what you hold",
		"Crafting plans no longer ask for twenty crafts for a point when a better recipe exists",
		"Escape now closes the Details window and Goldfang's report windows",
	},
	["0.29.85"] = {
		"Goldfang now keeps its own record of each mailbox, so mail counts stay right",
		"While you save for a mount, crafting spends a third of your gold at a time",
		"Crafting plans no longer make more of a stone you already have spare",
	},
	["0.29.84"] = {
		"A fresh Scan prices now settles the post list, so posting is one click per item",
		"Vendor flips no longer send low levels to Moonglade or bank alts out of their city",
		"Mats your own crafting needs are no longer mailed to your bank alt",
		"A character's mail steps now go by what it holds, not what it held at the last update",
		"Without a bank alt, Goldfang suggests one to save trips to the auction house",
		"The gathering advice now puts Mining first, the one that gets the Alliance riding at 40",
		"Crafting plans no longer make dozens of green crafts for a few points",
		"Goldfang uses less memory, keeping only your own faction's quest data",
	},
	["0.29.83"] = {
		"The arrow and map lines now go around rocks and mesas the walking map used to miss",
		"Mount money is now on by default, and it has you post loot to afford riding sooner",
		"No more farm stops before level 40, and none for the epic mount until you reach 60",
		"Crafting plans now make the mats you need from what you hold instead of buying them",
		"Crafting plans make the mats your climb needs first, while they still give skill-ups",
		"Crafting plans no longer tell you to sell what they're about to use",
		"Got an hour? suggests a price scan whenever it has an auction house step for you",
	},
	["0.29.82"] = {
		"The guide now speaks German, French, Spanish, Russian and Portuguese on those clients",
		"On those clients, quests, items, NPCs and zones use the game's own names once seen",
		"Mages now take their city teleports when that's quicker than walking or flying",
		"Paladins and warlocks now go for their level 40 mount quest as soon as they can take it",
		"The guide no longer takes a boat for a quest or two while a full zone waits on your side",
		"Without the companion, Today, Plan and the Gold page now say what works and what pays",
		"Alliance players away from a trainer are now sent to one in an Alliance capital",
	},
	["0.29.81"] = {
		"Goldfang now uses only the game's current functions, with the old fallbacks taken out",
		"Each GitHub release now includes the companion's signed installer as well",
	},
	["0.29.80"] = {
		"For a quest item many mobs drop, the guide sends you to the ones at your level",
		"Quests whose items drop from neutral beasts now wait until you can fight them",
		"Less work after each fight: the guide only re-plans when something changes the plan",
	},
	["0.29.79"] = {
		"Goldfang now reads your spellbook on Forever, so it knows which spells you've learned",
		"No more trips to the class trainer when there's nothing new for you to learn there",
	},
	["0.29.78"] = {
		"The arrow goes round a cliff or hill even when the step is close, as the map's line does",
		"Without the companion, Goldfang now knows your region's auction prices out of the box",
		"Got an hour? suggests a quick AH scan first when your own prices are old",
		"Quests ready to hand in around town now come first before a zeppelin or boat trip",
		"New loot worth posting shows on the Post tab right away, before the companion runs",
	},
	["0.29.77"] = {
		"Bag warnings are one row that says how many slots are left, not Bags full",
		"Free bag slots no longer count herb or soul bags, which can't hold your loot",
	},
	["0.29.76"] = {
		"The Better than ever trophy shows its icon instead of an empty square",
		"Don't want the companion? Its link window has a Don't show this again button",
		"The companion app has a Show notifications setting to turn its pop-ups off",
	},
	["0.29.75"] = {
		"Without the companion, Today and Details now link to it and say what it adds",
		"The first-time tour has a card about the companion for players who don't have it yet",
	},
	["0.29.74"] = {
		"Logging in and /reload no longer freeze while the guide works out your route",
		"The arrow sends you where one mob counts for two of your quests, like Hillsbrad's peasants",
	},
	["0.29.73"] = {
		"When a named mob isn't at the spot you were sent to, the arrow moves on to his next one",
		"Less searching for walking routes after each fight, so fights end more smoothly",
	},
	["0.29.72"] = {
		"The arrow no longer goes around mobs that live in a cave under the hill you're crossing",
		"Gray quests are judged the way the game shows them in your quest log",
		"Quests that pay too little XP for their time are left out, even when you're right there",
	},
	["0.29.71"] = {
		"The map's line from you goes to the step you're on, even when it's just off the map",
		"The guide box shows the same walking distance and time as the arrow",
		"You're no longer sent to train when your class trainer has nothing new for you",
	},
	["0.29.70"] = {
		"Less stutter as a fight ends: the guide waits till you've looted, then updates once",
		"The guide box redraws over a few frames instead of all in one",
		"Walking routes no longer cross ridges and cliffs you can't climb, like Ashenvale's",
		"Steep mountain roads that players really walk stay open on the routes",
		"Training comes before a zeppelin, boat, flight or hearth when your trainer is close by",
		"A quest started by a rare's drop is a step when its hand-in is in the zone you're in",
	},
	["0.29.69"] = {
		"Your goal shows the same figure everywhere, counting what you've made since logging in",
		"Today's gold steps, the best ways to make gold and a session plan are on the Gold page",
		"Gathering and farms are on Where gold pays, and the daily bounty is on Trophies",
		"Clicking your goal on Today opens Plan, and Plan's quests open Quest search",
	},
	["0.29.68"] = {
		"Professions and Crafting are now one page, with tabs",
		"Fewer repeats: flip results live on Flips, and each heading has its own name",
		"The Guide page links to Class quests instead of listing every class step",
	},
	["0.29.67"] = {
		"The guide asks before quests that need a crafted item, like a gun you'd have to buy",
		"Plan shows the way to your goal; Where gold pays shows what each way of playing earns",
		"Goldfang uses less memory, most of all after long sessions",
	},
	["0.29.66"] = {
		"Today is shorter: your gold and goal at the top, one line for each other character",
		"Flips, Quest search and holdings are tables you can sort by clicking a column",
		"Market has tabs, and its crafting notes moved to the Crafting page",
		"The Hoard shows each set as a grid of items, lit as you find them",
	},
	["0.29.65"] = {
		"Review shows your week at a glance at the top, with its parts in tabs",
		"Trophies are now a wall of icons, lit as you earn them, with your career's progress bar",
	},
	["0.29.64"] = {
		"Details is easier to find your way around: pages grouped under Gold, Leveling and You",
		"Settings regrouped, with a new Fun and friends page and clearer descriptions",
		"A Gold button on the guide box opens the Gold page",
		"New players get a short tip each session pointing to a page worth a look",
	},
	["0.29.63"] = {
		"The guide no longer asks for flight paths you already have near where you've quested",
		"Ranked: a session that runs past midnight now keeps all the gold it made",
	},
	-- (older versions' lines: CHANGELOG.md and goldfang.gg/changelog.html. The window shows the newest nine lines,
	-- so they never showed; 2026-12-10, a fresh install's memory: 70 KB of them)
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
			_, h = choices(f, y, { { key = "levelling", label = T("Fastest: the best quests for your time, to 60") },
				{ key = "all", label = T("Every quest: zone by zone, on after 60") } },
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
	"Your crafting batch now stays the same until you've made it, so the buy list stops growing",
	"Your crafting plan keeps its recipes unless another is clearly cheaper, and says why",
	"When your bags are nearly full, the crafting list says what to sell and what to bank",
	"The Post tab keeps the mats your profession climbs still need, and lists what it kept",
	"Details > Settings > Money and AH > Keep mats for my professions turns that off",
	"The Gold tab shows your goal, your gold steps and your crafting climb's next craft",
	"The skill-up panel beside a profession window now shows your whole crafting list",
	"In a city or an inn, the guide box has a row that opens your crafting list",
	"The AH Buy tab now holds only what you've added to it",
	"A crafting step now counts down as you make each item, and says when one more is needed",
	"Steps waiting on a mat over your max say so, with what you can gather and do meanwhile",
	"Crafting plans explain when buying a mat beats making it from what you hold",
	"Crafting plans no longer ask for twenty crafts for a point when a better recipe exists",
	"While you save for a mount, crafting spends a third of your gold at a time",
	"Crafting plans no longer make more of a stone you already have spare",
	"Vendor flips no longer send low levels to Moonglade or bank alts out of their city",
	"Mats your own crafting needs are no longer mailed to your bank alt",
	"Crafting plans no longer make dozens of green crafts for a few points",
	"Crafting plans now make the mats you need from what you hold instead of buying them",
	"Crafting plans make the mats your climb needs first, while they still give skill-ups",
	"Crafting plans no longer tell you to sell what they're about to use",
	"The crafting plan now shows how much gold it saves over buying every material",
	"Goldfang now notices when a vendor changes a price, and its flips and plans follow",
	"Mail errands no longer send away materials your own crafting still needs",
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
		local function answered(choice, thanks)
			ns.ShareChoose(choice); news.ask:SetText(thanks or "")
			news.shareYes:Hide(); news.shareSome:Hide(); news.shareNo:Hide()
		end
		local THANKS = T("Thank you: the companion picks it up on its next update.")
		news.shareYes = UI.TextButton(news, T("Share everything"), function() answered("all", THANKS) end, "GameFontNormal")
		news.shareSome = UI.TextButton(news, T("Leveling only"), function() answered("levelling", THANKS) end, "GameFontNormal")
		news.shareNo = UI.TextButton(news, T("Not now"), function() answered("later") end, "GameFontNormal")
		news.shareYes:SetPoint("TOPLEFT", 12, -236)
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

local f = CreateFrame("Frame")
pcall(f.RegisterEvent, f, "PLAYER_ENTERING_WORLD")
pcall(f.RegisterEvent, f, "PLAYER_REGEN_ENABLED")
local waiting = false
f:SetScript("OnEvent", function(_, event, isLogin, isReload)
	if event == "PLAYER_ENTERING_WORLD" then
		if not (isLogin or isReload) then return end   -- (not every loading screen)
		if C_Timer and C_Timer.After then C_Timer.After(4, function() waiting = due() == "combat" end) end
	elseif event == "PLAYER_REGEN_ENABLED" and waiting then
		waiting = false
		due()
	end
end)
