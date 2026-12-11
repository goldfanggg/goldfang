-- Welcome and What's new (2026-11-29, the owner: "other addons have what's new pages ... And maybe a page for on first
-- run, explaining it a little and asking key settings questions"; on the mockups: "I want the new prompt to ask about
-- sharing so there's a chance more people will share ... But you can build it").
--
-- Welcome: a character's first login with the guide's first-login questions still unanswered: what Goldfang is and where
-- things are, then the route, mount money, dungeon and group quests, and sharing, in one place. Nothing is pre-ticked
-- for sharing, but Start needs an answer to it (a pre-ticked box isn't consent; a choice to make gets more yeses than a
-- box to tick). Skip leaves everything as it was: the Next box asks the guide's questions one at a time as before.
-- The sharing answer can't reach the companion's settings from here (an addon writes no files): it's kept in
-- GoldfangDB.shareChoice {choice, t}, and the companion applies it on its next run when it's newer than the last choice
-- made in the companion itself (wowgold.companion.apply_share_choice).
--
-- What's new: once per new version (WHATS_NEW below has its lines), a few seconds after logging in, never in combat,
-- never over the welcome. /gf new brings it back. Until a sharing answer has been given anywhere, it asks once too.
local addonName, ns = ...

-- the lines for players, newest first; the version's own (Goldfang.toc) shows
ns.WHATS_NEW = {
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
	["0.29.62"] = {
		"The Hoard: collect 799 world-drop treasures and recipes in 12 sets (Details > Hoard)",
		"Guild goals: one goal a week your whole guild works on together (Details > Trophies)",
		"3 new trophies: Treasure hunter, Hoarder and All together",
		"Which spot pays best: your gold an hour in each place you play (Details > Review)",
	},
	["0.29.61"] = {
		"Merchant career: a lifetime rank from Peddler to Trade Prince (Details > Trophies)",
		"Party members with Goldfang see your title and ranked tier on your tooltip",
	},
	["0.29.60"] = {
		"Ranked seasons: each day you play out in the world is a match against your level band",
		"Your rank on Details > Trophies, and a chat line when a match lands",
		"The preseason has started: put a character on the leaderboard to play",
	},
	["0.29.59"] = {
		"Personal bests: your biggest sale, jackpot, session and gold an hour (Details > Trophies)",
		"A chat line each level: how long it took, the gold it paid and your deaths",
		"8 new trophies for leveling, professions and beating a personal best",
		"Share my week: one click on Details > Trophies copies your week in one line",
	},
	["0.29.58"] = {
		"Smoother questing: less work each frame from the guide, the map pins and travel planning",
	},
	["0.29.57"] = {
		"Routes go through tunnels like Talondeep Path, and no longer through walls or cliffs",
		"Quests given inside a dungeon wait for your run there, not your solo route",
	},
	["0.29.56"] = {
		"Mount money shows your gold, with items to sell as their own part of the bar",
		"Smoother questing: the guide box and the route's travel planning do less per frame",
		"Mail panel: click any row to collect or send just that one",
	},
	["0.29.55"] = {
		"Items are held off the AH only when the price usually bounces back",
		"The Post tab shows what's held for a better price, with a click to post it anyway",
	},
	["0.29.54"] = {
		"Smoother fights: the guide's heavier work waits until the fight is over",
		"In raids and battlegrounds the leveling guide rests and uses almost nothing",
	},
	["0.29.53"] = {
		"Smoother questing: the guide box redraws with about a third less work",
		"Die twice to one kind of mob and its quests wait till you're 2 levels up",
		"A roaming elite's path no longer shows as an elite camp",
	},
	["0.29.52"] = {
		"Fewer stutters in fights and at login; Details > Speed now names the slow part",
		"Bags full: the drop-the-cheapest row stays on the guide box",
		"Mobs you summon say so: Use the Resonite Cask, Goggeroc appears",
		"Gray quests stay only while their hand-in beats your XP pace, and say why",
		"Route lines show on a restyled world map",
	},
	["0.29.51"] = {
		"Stepping over a zone's border no longer switches the guide to that zone's quests",
	},
	["0.29.50"] = {
		"Dungeon entries: Scarlet Monastery's wings each count, and the guide box names the dungeon",
		"Pickpocketing: your own rate counts only your solo laps",
		"Bug reports: Copy text only copies; Send is its own button",
		"Flips and snipes never spend the gold you keep back, even if your gold changed",
		"A price scan the auction house stops answering ends with what it has",
		"Party sync and Gold race off now ignore what your party sends too",
		"Profession plans use the materials you already hold before telling you to buy more",
		"Profession plans use stock that goes gray first, and say what to sell when it isn't needed",
		"Expert Cooking, First Aid and Fishing: the book's vendor named, the arrow to them",
		"An escort you're on stays the guide's step until it's done",
	},
	["0.29.49"] = {
		"Dungeon entry counter: entries used per dungeon this hour, and when the next is free",
		"Rogues 58+: a Blackrock Depths pickpocket lap in Details > Gold",
		"Rogues leveling: a quiet hint to Pick Pocket mobs that carry coin",
		"Farms for your class in Details > Gold, with player-reported rates",
		"Where to gather: zones ranked by how many nodes are up at once",
		"Black Lotus and Arcane Crystal: advice values them at most 50g, a vendor's price",
		"Paladins and Warlocks: no mount money at 40; at 60 it saves for the class mount chain",
	},
	["0.29.48"] = {
		"Lighter: about 500 KB less memory",
		"A slightly quicker Horde leveling route",
		"Rested XP and group size noted, for better dungeon and leveling advice",
	},
	["0.29.47"] = {
		"Smoother play: big jobs no longer land in the same frame",
		"Dungeon runs judged on each mob's real XP, bosses and all",
	},
	["0.29.46"] = {
		"Profession coach: click a profession for its own page and what to make next",
		"Cooking and First Aid get plans; meat from mobs on your route is kept as you go",
		"Plans use what you have first: your bank, your alts, ore you can smelt",
		"A small panel beside your profession window says what to craft next",
		"The guide box says when to train a profession nearby",
		"New characters with a full log get a short catch-up before the route",
	},
	["0.29.45"] = {
		"The Next box is now called Guide",
		"Quest stops say what to do first: \"Hand in quest at Darsok\", each quest on its own line",
		"The arrow on lines: distance and time, then who, then the way",
		"Route lines show on the big map again",
		"Skipped training comes back when you're next by your class trainer",
		"A line in the guide box when the addon and companion versions don't match",
		"Route times say they're time played, not counting breaks",
		"Goldfang's mails have no text, so they delete themselves once emptied",
		"The AH window no longer jumps when its status text changes",
	},
	["0.29.44"] = {
		"Quicker routes: 1 to 8 hours sooner to 60 in a group, 9 to 20 hours solo",
		"New Next box: each objective on its own line with its count, done ones folded",
		"A loop strip shows accept, loop, hand in and where you go next",
		"An XP bar shows the XP waiting in finished quests",
		"The Next box fades in combat (Details > Settings > Display to turn it off)",
	},
	["0.29.43"] = {
		"Fewer stutters at flight masters, town stops and while the guide works out steps",
		"The arrow and Next box show how long a walk takes; the arrow turns green as you arrive",
		"Clearer steps: no doubled words or counts, and the NPC's name first",
		"Routes are now called Fastest and Every quest (your choice is kept)",
		"Click the restock line and the arrow points to the nearest vendor",
		"The quest item button pulses when you reach the spot to use it",
		"Dungeons on: runs suggested only when worth the time, and the next once you're done",
	},
	["0.29.42"] = {
		"Dungeon quest steps point at the dungeon entrance, not back at the quest giver",
	},
	["0.29.41"] = {
		"The world map now shows the route line from you to your steps",
		"Fixed stutters after handing in a quest and at flight masters",
		"Leveling route: shorter loops in each zone, less running back and forth",
	},
	["0.29.40"] = {
		"Route lines on the map and minimap follow natural paths, not square steps",
		"The arrow and route lines cross bridges, like Thandol Span, instead of going around",
		"The guide counts on riding only once you can ride, not from level 40",
		"Slow moments go with error reports when you share them, so we can fix them",
		"Details > Settings > Help > Speed also times windows opened later, and shows your level",
	},
	["0.29.39"] = {
		"Less stutter while questing with a full log and quest items in your bags",
		"The minimap shows only the line to your current step",
		"The world map line updates as soon as your steps change",
		"The item button only shows items for the steps you're on",
		"Routes out of Mulgore go by its gate",
		"Details > Settings > Help > Speed lists any moment Goldfang took over 5 ms",
	},
	["0.29.38"] = {
		"Quest items you use, like the Horn of Echeyakee, get their button again",
		"Named mobs that walk a route, like Hezrul Bloodmark, are shown along it, not at one spot",
		"Walking routes no longer go over ridges you can't climb, like east of Red Rocks",
	},
	["0.29.37"] = {
		"Dungeon quests are picked up with the run, not carried for hours",
		"Fewer quests carried for many levels: a smaller quest log",
		"Gray quests whose chain is all gray are no longer routed",
		"Finished quests for places the route goes back to aren't offered for dropping",
		"Quest items no quest needs any more show in the Next box to delete",
	},
	["0.29.36"] = {
		"Travel by time: walk, fly or hearth, whichever is quicker, and the step says why",
		"Flights you take are timed, so later choices use real flight times",
		"Route lines go round mountains, not over them",
		"Dungeon trips wait until your quests here are done",
		"Dungeon quests done outside, like The Glowing Shard, point to the right place",
	},
	["0.29.35"] = {
		"Fixed an error some players saw while out in the world",
	},
	["0.29.34"] = {
		"Much less stutter while running around and questing",
		"Fixed an error when talking to NPCs in some dungeons",
	},
	["0.29.33"] = {
		"Timed quests come first, with the time left shown",
		"A failed quest says to take it again; a failed escort is skipped",
		"A quest giver who isn't there is set aside for a while, not waited for",
		"Items your next quests need are no longer on the sell lists",
		"Skip on the inn step sticks",
		"Lighter: the price data takes less memory",
	},
	["0.29.32"] = {
		"Less stutter after kills and loot while questing",
		"Quests for the same camp are picked up together before you start",
		"Quests that need you to reach a place now send you there",
		"Finished quests by a capital are handed in, not carried for hours",
		"No hearth or flight while you're escorting someone",
		"Close-by hand-ins come before you hearth or fly away",
		"Inns: bind only where your hearth will actually bring you back",
		"Details > Settings > Help > Check lists quests carried long and leftover items",
	},
	["0.29.31"] = {
		"The minimap shows quest spots for your current step only, as small orange dots",
		"The target button puts the star on every mob again",
		"Flights name the flight point, and your flight map marks where to go",
		"No more being asked to set your hearth again in the same zone",
		"What's new says which version it's for",
	},
	["0.29.30"] = {
		"Smoother play: the guide, minimap route and vendor finder do far less work as you move",
		"Lighter: Goldfang uses about 1.5 MB less memory",
		"The arrow, map and minimap follow the same route, round mob camps too",
		"The minimap route is thin lines now, so gathering nodes stay easy to see",
		"Quicker leveling route: zones done in one visit, 1.4 to 6 hours sooner to 60",
		"Mount money now counts what you earn while you play",
		"The guide now sends you to train whenever new spell ranks are due",
		"Try new versions first: tick Get beta builds in the companion's settings",
	},
	["0.29.29"] = {
		"Your next step stays put while you walk to it: no more turning back halfway",
	},
	["0.29.28"] = {
		"The Next box stays on screen: its Details button opens Today, Plan and the rest beside it",
		"A minimap button: click for Details, right-click for Settings",
		"The route shows on the minimap too, and the map's line has an outline to stand out",
		"Fly or hearth: the guide picks one and sticks with it",
		"The companion's My dashboard: your gold, leveling and auctions as charts on goldfang.gg",
	},
	["0.29.27"] = {
		"The guide uses less memory: it keeps only your race's and class's steps",
	},
	["0.29.26"] = {
		"An item that starts a quest waits in your bags until you can take the quest",
		"The map's route line follows the way on foot, as the arrow does",
		"The map's route line shows a city's steps on its zone's map, from where you are",
	},
	["0.29.25"] = {
		"A quicker route: quests up to 5 levels over you are picked up as you pass",
		"Quest givers within 300 yards are visited before a long walk, not after",
	},
	["0.29.24"] = {
		"The Next box suggests a dungeon at its best or an event that's on: click to plan it",
		"A dungeon run or other plan you're following: click its row twice to stop it",
		"Professions: click a rank that's ready to point the arrow at the nearest trainer",
		"Details > Gold: Watch an item, by name or shift-click, no command needed",
		"Details > Settings > Help: report a bug, check everything works, what's new, the tour",
		"Details > Guide: Find the nearest repair, inn, flight master, trainer and more",
	},
	["0.29.23"] = {
		"Dungeon quests whose targets are only inside wait for the dungeon run",
		"Auto-accept takes a guide quest only once the guide would have you take it",
	},
	["0.29.22"] = {
		"Details > Class quests: your class's quests in order, and where you are with each",
		"\"Do my class quests first\" (or /gf class) puts them ahead of the route",
	},
	["0.29.21"] = {
		"After a dungeon, its hand-ins come up where your route passes them, not as a trip back",
	},
	["0.29.20"] = {
		"Dungeon guides include the quests that unlock a dungeon's quests, and the hand-ins after",
	},
	["0.29.19"] = {
		"The arrow moves on past route points you've reached, not back to them",
		"Training comes first when a trainer is near and your next step is a long trip away",
		"/gf why saves what the guide was thinking, to send with a bug report",
		"Bug reports now include your race and class",
		"Your sharing key is stored encrypted on your PC",
	},
	["0.29.17"] = {
		"New routes for both sides, 10 to 15 hours quicker to 60: the planner now counts kill XP as the game gives it",
		"The Next box no longer changes its mind a moment after showing a step",
	},
	["0.29.16"] = {
		"No more stutter: the guide works out your next steps a little each frame, and only looks again at the steps that can still change",
		"A quest you finish early is handed in when its NPC is the next step, not after a trip elsewhere",
		"The Target button picks the nearest mobs your quests need",
		"The What's new and Welcome windows stay in front of other addons' windows",
	},
	["0.29.15"] = {
		"Alliance: a quicker route (3 to 5 hours to 60, about 9 solo)",
		"A quest the quest data now gives objectives (Kits and Cats, Meet the Elders in Mount Hyjal) gets a step to do them, so it isn't left in your log",
	},
	["0.29.14"] = {
		"WoW Forever's own dungeons have dungeon guides: the Hall of Thanes, Ruins of Lordaeron, Excavation Site: Wetlands, City of Dalaran, the Drowned City, Krol'dok Stronghold, Alcaz Prison and Blackmaw Hold",
		"Their quests count as dungeon quests, so they're left out when you don't do dungeons",
		"A quest giver who stands inside a dungeon is shown at its entrance, \"(inside Alcaz Prison)\"",
	},
	["0.29.13"] = {
		"Everyone follows the same leveling route, the one checked by playing it through to 60, whatever other addons you have",
		"Each update brings its quest data and route into the game (they were only put in on the first install)",
	},
	["0.29.12"] = {
		"The arrow goes the way round when a mountain, cliff or lake is in the way, and says so (\"the way round\"), with the whole walk's length",
		"Quests that aren't in WoW Forever are gone from the guide (the Hinterlands and other Missions among them)",
		"Quests that start from an item are found from the game's own data (The Old Key, Farholde Scouting Report, Memories of Rockard), and items in a container (Ship Schedules)",
		"Goldfang notes who gives and takes each quest as you play, to fill in the few the data doesn't have",
	},
	["0.29.11"] = {
		"A quest's objectives wait until you're within 2 levels of the mobs you'd fight for them (Harpy Raiders at 14, not 12); you can still pick it up early",
		"Trainers, flight masters and other services are chosen by the real walk, round mountains and up lifts (Razor Hill's trainer, not the Valley of Trials')",
		"Walk or fly is worked out on the real walk too: a trainer over the hills or up a mesa is a flight",
		"No more \"camp\" warnings for townsfolk (Thunder Bluff's)",
		"Alliance: a new route, quicker to 60 for most (about 3 hours with Group quests off)",
	},
	["0.29.10"] = {
		"Horde: the new route (about 3 to 5 hours quicker to 60, 12 to 13 with Group quests off), the solo route, items that start quests, and the fuller Completionist route",
		"A flight path you haven't got is asked for even when you know another in the same zone (Ratchet with the Crossroads)",
	},
	["0.29.9"] = {
		"Group quests off: your leveling route is now one planned for solo questing, not the usual one with the group quests taken out. About 11 hours quicker to 60",
		"Quests that start from an item you find on the ground (Chen's Empty Keg): the guide sends you to it, then has you use it from your item button",
		"The Completionist route now has the quests it used to miss: ones gone gray on the way, capital city quests, and starting zone deliveries (about 175 more for the Horde)",
	},
	["0.29.8"] = {
		"A quest whose item only elites drop is treated as an elite quest: asked before it's on your route, or left out when you play solo",
	},
	["0.29.7"] = {
		"Training: your class trainer is recognized again, so once it has nothing for you yet the guide stops sending you there",
		"A class quest in a zone your route reaches later waits until you're there, not a long trip now",
	},
	["0.29.6"] = {
		"Target buttons under the Next box: one for each mob or NPC your quests need within 120 yards, a click targets it",
		"Details > Settings > Goal can be set to the character you're on straight away",
	},
	["0.29.5"] = {
		"Quest notes under the step: when a target only appears after you kill something else, an escort, a timed quest, or a quest item that comes from objects",
		"/gf bug has a Quest tip: tell us what a quest needed that the guide didn't say",
		"In a camp shared by two quests, the arrow goes to the named mob first and you clear the rest on the way",
		"/gf check tells an error from this session apart from an older one",
	},
	["0.29.4"] = {
		"No more \"binding loaded more than once\" warning: files left over from before the guide had its own folder are cleared out",
		"Today's gathering suggestions use each herb's real skill (no more Briarthorn at Herbalism 61), the same figures as the node tooltips",
	},
	["0.29.3"] = {
		"Security fixes: a cap on the routes one party member can add, and the companion's checks run more tightly sandboxed",
	},
	["0.29.2"] = {
		"/gf check says your game's language, which profession window's recipe tooltips have shown, and what the gold race has heard from your party: handy for bug reports",
	},
	["0.29.1"] = {
		"Fixes for the gold race, the tour, the bounty streak and the crafting check, and recipe tooltips in the newer profession window",
	},
	["0.29.0"] = {
		"Leaderboards on goldfang.gg, if you opt in (/gf board on): gold earned, gold an hour and bounty streaks",
		"How you compare: your gold an hour against other Goldfang players at your level, on the Gold page",
		"Item tooltips show the last 7 days' low and high, and recipes say whether crafting pays",
		"Works on German, French, Spanish and Russian game clients; /gf brag and /gf tour",
	},
	["0.28.0"] = {
		"A gold race with your party: the Next box shows who's earned most this session, and chat says who won",
		"Trophies for gold milestones (Details > Trophies), and a jackpot when you loot something worth a lot",
		"A daily bounty: one small gold challenge a day, with a streak",
	},
	["0.27.2"] = {
		"Undercut alerts: when someone lists under your auctions, a line at login and on the Gold page says which and by how much",
	},
	["0.27.1"] = {
		"The leveling guide's part of the quest data is in Goldfang Guide now: unticked, Goldfang uses about 1.7 MB less",
		"Short for your mount early on? The Gold page says which farm near the mount's level closes it, and how long",
		"Time to a level now counts on your XP an hour rising as you level, and gathering picks the zone you're in first",
	},
	["0.27.0"] = {
		"The leveling guide is its own addon now, Goldfang Guide, listed under Goldfang in the AddOns list",
		"Untick it to follow another guide and keep all the gold side; what you play is still learned and shared",
	},
	["0.26.5"] = {
		"Farms for your gold are never in the other faction's land (a Troll was told to farm in Elwynn Forest)",
	},
	["0.26.4"] = {
		"The companion's updates can be signed with a second, spare key, so they keep coming if the first is ever lost",
	},
	["0.26.3"] = {
		"With Dungeon quests on, a quest whose mobs outside its dungeon are elites (Deviate Hides) is done in the dungeon's run",
		"The Mail panel's send switches the mailbox to its Send Mail tab itself",
	},
	["0.26.2"] = {
		"The arrow goes to the mobs for a quest whose item the game names differently, not to its giver",
	},
	["0.26.1"] = {
		"Farm stops for your mount go by the same shortfall as the Gold page, and each is about an hour",
	},
	["0.26.0"] = {
		"Today leads with your gold: this session, your mount money and the next quick win",
		"Loot that sells well on the AH says so, and your last session's earnings show when you log in",
		"With a bank character, town visits stop at the mailbox to send it your AH goods",
		"A profession rank due (or a gathering profession worth learning) is a stop when its trainer's in town",
		"Vendor items and trainer spells say what they do to your mount money; farm stops prefer zones on your route",
	},
	["0.25.0"] = {
		"Details > Gold: got an hour? A gold plan for your time, your mount money, gathering that pays, what's cheap now",
		"Mount money: an auction house stop in town when your bags hold enough to sell, and what to keep for it at vendors",
		"Mining and herb nodes say what they're worth on their tooltips, and the Next box what's worth gathering here",
		"Posting: no more than sells in an auction's time, and when your auction house sells most",
		"Price alerts: /gf watch <item>, and your crafting's mats, when they're 20% or more under their usual price",
	},
	["0.24.4"] = {
		"A welcome for new characters: the guide's questions and sharing, in one place",
		"Hand-ins that need an item used first say so, and the item's on your button",
		"Bags: anything better than gray asks for a second shift-click before it's deleted",
		"Party sync is safer and keeps working with a full quest log",
		"Found something? /gf bug sends it to us (no names)",
	},
}

-- (2026-11-29, the owner: "Yes on share everything recommendation": the auction feed shows what's listed, never what
-- sold, and Forever's own mobs have no drop rates anywhere; players' sales and loot are what fill those in)
local SHARE = {
	{ key = "all", label = "Share everything (recommended)",
		hint = "quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice" },
	{ key = "levelling", label = "Share leveling data only",
		hint = "quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading" },
	{ key = "none", label = "Don't share", hint = "nothing leaves your PC" },
}
local SHARE_WHY = "Goldfang plans the route from how long quests really take and how fast mobs die, and its gold " ..
	"advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers " ..
	"combined from 3 or more players are published, never one player's, and never your name."

local function version()
	local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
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
	return show, h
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
		local f = window("GoldfangWelcomeFrame", "Welcome to Goldfang", 460, (guided and 520 or 330) + (pick and 40 or 0))
		welcome = f
		text(f, -34, guided and "Your next step is always in the guide box. Everything else is in " ..
			"Details. Spot a problem? Report, at the top of Details." or "Your next gold steps are always in the guide box. Everything else is in " ..
			"Details. Spot a problem? Report, at the top of Details.", "GameFontHighlightSmall", { 0.82, 0.78, 0.70 })
		local y = -78
		local function head(s) text(f, y, s, "GameFontNormalSmall", UI.GOLD); y = y - 16 end
		f.pick = {}
		local _, h
		if guided then
			head("Your route")
			_, h = choices(f, y, { { key = "levelling", label = "Fastest: the best quests for your time, to 60" },
				{ key = "all", label = "Every quest: zone by zone, on after 60" } },
				ns.GuidePath and ns.GuidePath() or "levelling", function(k) f.pick.path = k end)
			y = y - h - 8
		end
		head("Mount money")
		_, h = choices(f, y, guided and { { key = "yes", label = "Add farm and AH stops when I'm short for my mount" },
			{ key = "no", label = "The route alone" } } or { { key = "yes", label = "Show my mount money and what I'm short" },
			{ key = "no", label = "No thanks" } }, (ns.MountMoney and ns.MountMoney()) and "yes" or "no",
			function(k) f.pick.money = k end)
		y = y - h - 4
		-- which gathering professions pay most where you'll level (Gold.lua, 2026-11-29: "a profession pick in the welcome
		-- window"), for a character without two professions yet: advice, the trainer's yours to visit
		f.profs = text(f, y, pick or "", "GameFontHighlightSmall", { 0.72, 0.68, 0.60 })
		f.profs:SetWordWrap(true)
		y = y - (pick and 44 or 4)
		if guided then
			head("Dungeon quests")
			_, h = choices(f, y, { { key = "yes", label = "Yes, I'll group for them" }, { key = "no", label = "No, solo only" } },
				ns.db.settings.dungeonQuests == false and "no" or "yes", function(k) f.pick.dungeons = k end)
			y = y - h - 8
			head("Group and elite quests")
			_, h = choices(f, y, { { key = "yes", label = "Ask me as I come to each one" }, { key = "no", label = "Leave them out" } },
				ns.db.settings.groupQuests == false and "no" or "yes", function(k) f.pick.group = k end)
			y = y - h - 10
		end
		head("Help make Goldfang better?")
		local why = text(f, y, SHARE_WHY, "GameFontHighlightSmall", { 0.72, 0.68, 0.60 })
		y = y - 44
		f.needsCompanion = text(f, y, "", "GameFontDisableSmall")
		y = y - (companion() and 0 or 14)
		local prior = ns.db.shareChoice and ns.db.shareChoice.choice
		f.pick.share = (prior and prior ~= "later") and prior or nil
		f.shareSet = choices(f, y, SHARE, f.pick.share, function(k) f.pick.share = k; f.shareNote:SetText("") end)
		y = y - 58
		f.shareNote = text(f, y, "", "GameFontNormalSmall", { 0.94, 0.58, 0.58 })
		why:SetWordWrap(true)
		local skip = UI.TextButton(f, "Skip", function()
			ns.db.welcomeDone = ns.db.welcomeDone or {}
			ns.db.welcomeDone[me()] = true
			ns.db.whatsNewSeen = version()   -- (a new player: nothing "new" next login; 2026-12-05, the review)
			f:Hide()
			if ns.TourDue then ns.TourDue() end   -- (the first-time tour, Fun.lua)
		end, "GameFontNormal")
		local start = UI.TextButton(f, "Start", function()
			if not f.pick.share then
				f.shareNote:SetText("Pick one for sharing to start (you can change it any time)")
				return
			end
			local p = f.pick
			if p.path and ns.SetGuidePath then ns.SetGuidePath(p.path) end
			if ns.SetMountMoney then ns.SetMountMoney((p.money or ((ns.MountMoney and ns.MountMoney()) and "yes" or "no")) == "yes") end
			if ns.GuideDungeonChoice then ns.GuideDungeonChoice((p.dungeons or (ns.db.settings.dungeonQuests == false and "no" or "yes")) == "yes") end
			if guided then ns.db.settings.groupQuests = (p.group or (ns.db.settings.groupQuests == false and "no" or "yes")) == "yes" end
			ns.db.guideSetup = ns.db.guideSetup or {}
			-- (new to the guide, its questions answered here: "Starting from here" may be offered, Goldfang Guide's CatchUp.lua)
			if ns.db.guideSetup[me()] ~= true and ns.CatchUpNew then ns.CatchUpNew() end
			ns.db.guideSetup[me()] = true
			ns.ShareChoose(p.share)
			ns.db.welcomeDone = ns.db.welcomeDone or {}
			ns.db.welcomeDone[me()] = true
			ns.db.whatsNewSeen = version()   -- (the welcome stands in for this version's What's new)
			f:Hide()
			if ns.TourDue then ns.TourDue() end   -- (the first-time tour, Fun.lua)
			if ns.GuideInvalidate then ns.GuideInvalidate() end
			if ns.GuideChanged then ns.GuideChanged() end
			if ns.Print then
				ns.Print(p.share == "none" and "you're set. Details > Settings changes any of this." or
					"you're set, and thank you for sharing" .. (companion() and ": the companion picks it up on its next update." or
						": it starts once the Goldfang companion is installed (goldfang.gg)."))
			end
		end, "GameFontNormal")
		start:SetPoint("BOTTOMRIGHT", -12, 10)
		skip:SetPoint("RIGHT", start, "LEFT", -10, 0)
		local later = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
		later:SetPoint("BOTTOMLEFT", 14, 14)
		later:SetText("All of it in Details > Settings later.")
	end
	welcome.needsCompanion:SetText(companion() and "" or "Sharing needs the Goldfang companion for Windows (goldfang.gg).")
	welcome:Show()
end

-- ------------------------------------------------------------------ What's new
local NEWS_LINES = 9   -- (what the window holds above the sharing question)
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
	for _, k in ipairs(vs) do
		local ls = ns.WHATS_NEW[k]
		if #vs > 1 and #out < NEWS_LINES - 1 then out[#out + 1] = "|cff9d9d9d" .. k .. "|r" end
		for _, l in ipairs(ls) do
			if #out < NEWS_LINES then out[#out + 1] = "|cffd9aa45-|r " .. l else more = more + 1 end
		end
	end
	if more > 0 then out[#out] = string.format("|cff9d9d9d...and %d more: goldfang.gg/changelog.html|r", more + 1) end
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
		news = window("GoldfangWhatsNewFrame", "What's new", 440, 300)
		news.body = text(news, -36, "", "GameFontHighlightSmall")
		news.body:SetSpacing(4)
		news.ask = text(news, -170, "", "GameFontHighlightSmall", { 0.82, 0.78, 0.70 })
		local function answered(choice, thanks)
			ns.ShareChoose(choice); news.ask:SetText(thanks or "")
			news.shareYes:Hide(); news.shareSome:Hide(); news.shareNo:Hide()
		end
		local THANKS = "Thank you: the companion picks it up on its next update."
		news.shareYes = UI.TextButton(news, "Share everything", function() answered("all", THANKS) end, "GameFontNormal")
		news.shareSome = UI.TextButton(news, "Leveling only", function() answered("levelling", THANKS) end, "GameFontNormal")
		news.shareNo = UI.TextButton(news, "Not now", function() answered("later") end, "GameFontNormal")
		news.shareYes:SetPoint("TOPLEFT", 12, -236)
		news.shareSome:SetPoint("LEFT", news.shareYes, "RIGHT", 10, 0)
		news.shareNo:SetPoint("LEFT", news.shareSome, "RIGHT", 10, 0)
		local close = UI.TextButton(news, "Close", function() news:Hide() end, "GameFontNormal")
		close:SetPoint("BOTTOMRIGHT", -12, 10)
		local again = news:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
		again:SetPoint("BOTTOMLEFT", 14, 14)
		again:SetText("Details > Settings > Help shows this again")
	end
	-- (the version in the title, 2026-12-05, the owner: "on this window we could add the version number? so it's clear?":
	-- a label at the top right was drawn under the title bar, so it never showed)
	news.bar.title:SetText("What's new in " .. v)
	news.body:SetText(table.concat(lines, "\n"))
	-- (sharing, asked once until there's an answer: players who never saw the welcome, with the companion)
	local ask = companion() and not ns.db.shareChoice
	news.ask:SetText(ask and ("Help make Goldfang better? " .. SHARE_WHY) or "")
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
