# Changelog

## 0.29.149 (2026-12-30)

### Changed
- Memory: the pages kept as text until you open them are held about a third smaller, and the Details window is now one of them

### Fixed
- Auction house: in 0.29.147 and 0.29.148, a search from Goldfang's window was never answered and stopped every search, the game's own included, until you logged out, and posts were refused. Those versions kept the auction, mailbox and merchant windows as text until first opened, and the game blocks auction and mail requests from code loaded that way. The three windows load normally again. (0.29.148's notes blamed the search's sort order, which wasn't the cause)
- Mailbox: sending mail from Goldfang's window, for the same reason
- Auction house: a search waits until the game has loaded the item, and asks for its listings the way the game's own window does

## 0.29.148 (2026-12-30)

### Added
- Professions: without the companion, the addon now plans the cheapest way to level each crafting profession, Cooking and First Aid itself: what to craft next, how many, what to buy, which recipes to learn and from whom, and what it all costs. It uses what you and your other characters hold first
- Professions: that plan goes by your own auction house scan when you have one from the last three days, and by your region's prices from the release until then. The page says which
- Auction house: the Buy tab lists the materials for your profession without the companion
- Professions: once you've scanned prices, the Crafting tab lists the recipes you know that sell for a profit, without the companion. It counts the lower of your scan's price and the region's, leaves out what seldom sells, and stops when the scan is two days old. Their materials go on the Buy tab too
- Professions: "Choosing a profession" compares what each profession costs to level from 1 to 300, and what it earns there, without the companion
- Guide: "As you go: keep" names the meat your Cooking plan uses that mobs in this zone drop, without the companion

### Changed
- The pages that need the companion no longer list profession plans, crafts to sell or the comparison of professions as things it adds

### Fixed
- Auction house: without the companion, the Post tab no longer offers materials your profession plan or your crafts to sell use
- Auction house: when the auction house stops answering, Goldfang says so and what to do, instead of waiting on "Checking 1 of 7" for good, and asks for nothing more
- Guide: looking up where a quest's mobs are and which camps are near is spread over several frames

## 0.29.147 (2026-12-29)

### Changed
- Guide: new leveling routes for both factions, with Group quests on or off, and a start of its own for every race. In our simulated play-throughs to 60 they're about 40 hours faster than the routes before with Group quests on, and 10 to 30 hours faster with them off. You can switch partway: the guide picks up the new route where it fits your level
- Guide: the steps come in the route's own order, step by step. The guide no longer picks a zone for you, takes quests from later on, or pulls hand-ins forward unless you're beside the NPC. Your trainer, vendors and the auction house still fit in on the way
- Guide: a trip to your trainer waits until you can pay for most of what's due
- Guide: quests your route doesn't have are no longer added because they're near you
- Guide: an item many mobs drop is looked for at the ones a level or two over you when the lower ones are much farther away, and things to buy are bought near you
- Arrow: it points straight at a step near you in a city, and over ground you've walked straight across before

- Gold: a craft to sell has to make a profit at the item's usual price over the last week, not only at today's. The step shows the profit you can expect beside each one
- Professions: meat you need for Cooking can be bought too. The step says what it costs on the auction house, and a click puts it on the Buy tab. Until now it only said to keep it as you go
- Memory: about 125 KB less after a login. The auction house, merchant and mailbox panels are read when they're first opened
- Travel: boats and zeppelins that can't be the quickest way are ruled out before their trips are worked out, and the working out pauses between them: at 60 with every flight path, no frame over 5 ms while running around (13 before)

### Fixed
- Guide: a quest that only leads to one on your route, but isn't on it, no longer hides that one. Whole chains never came up, like the one from Goblin Invaders on
- Guide: with your quest log full, the step that makes room comes before a quest you can't take

## 0.29.146 (2026-12-28)

### Changed
- Guide: a group quest is asked about before you're sent to it, also one an item starts or one already in your log. Until now only those you pick up from an NPC were
- Guide: The Giant in the Den (Arathi Highlands) stays off your route until you hold the Witherbark Mallet that calls its mob. The step then says to use the mallet, and what comes with it
- Guide: the question about a group quest says how its mob is called, when it isn't simply standing there
- Guide: when your quests in a zone come from three or more of the route's visits, the guide puts them in one round, if that saves 1,000 yards or more. In Arathi Highlands the line went from the west to the far east and back
- Guide: the mob buttons under the guide box are one line each again, as wide as the box, with the quest after the mob's name
- Memory: about 75 KB less without the companion. The companion's plan steps and the catch-up card are read when they're first needed

## 0.29.145 (2026-12-28)

### Changed
- Guide: a quest that asks for a standing with a faction comes once you can have it: the quests that give the standing go first, and the kills it still takes count as part of the quest
- Guide: a new Horde route from level 50 to 60 with Group quests on, faster for every Horde race in our simulated play-throughs

### Fixed
- Guide: the route in Desolace took quests from both centaur clans, the Gelkis and the Magram, though each one done for a clan costs you five times as much with the other. It keeps to one clan now, and once you've joined a clan the other one's quests aren't offered

## 0.29.144 (2026-12-28, came out in 0.29.145)

### Added
- Item tooltips: "You paid", the average you paid for each over the last 14 days, and what one brings over that at today's price after the auction house's cut
- Auction house panel and Details > Flips: a flip or snipe whose price few sales are behind says so ("Thin price: only about 12 sell a day"), up to the click that buys. Trade goods under 20 sales a day in your region, gear under 8
- Guide box: when everything left in the zone you're in is two or more levels over you and the route has three or more steps for your level elsewhere, a line offers that zone ("Do Arathi Highlands first"). Click it to go there; the route itself stays as it is

### Fixed
- Guide: Mountain of Bones and Proof of Concept (Desolace) were estimated at 90 minutes each, as if each of their 426 bones took a kill. One enemy or pile gives many bones, so they now show about 13 and 4 minutes

## 0.29.143 (2026-12-28)

### Added
- Guide: each mob button under the guide box names the quest the mob is for, in gold for the quest you're on. Pointing at it lists every quest that needs the mob

### Changed
- Memory: Details > Quests and /gf why are read when they're first used, and the pages kept as text lose their comments

### Fixed
- In Stranglethorn Vale and Elwynn Forest, when you'd logged in somewhere else first, the zone was taken for another on the same map (Zul'Gurub, Northshire Valley): no quests to take showed there, and the farming log had the wrong name

## 0.29.142 (2026-12-27)

### Added
- Gold tab: right-click an item in a step that sells to keep it. This character is never told to post it, vendor it or take it out of the bank to sell again; crafts still use it, and it goes under Put in the bank. Details > Gold lists what you keep, with an undo each
- Gold tab: right-click a step to skip it for 24 hours, as on Details > Gold
- Professions: a recipe still to learn is a step that names who teaches or sells it and where, and the arrow goes there first: to a trainer in a capital before the buying, to a trainer in a town without an auction house after it, to a vendor always before it, across the sea too
- Guide: a quest's items that are in your bank or mail are fetched from there, with the arrow and the Take out button, and only the rest is bought. A buy step also says when another of your characters has some

### Changed
- Leveling plans count only on recipes you can be sure to get. One that only drops or that vendors have a few at a time of is used when you know it, hold it, or your auction house has 10 or more; one taught only inside a dungeon, when you know it. Where nothing else gives points the plan stops, and names the recipe that would carry it on and where it's from
- Of two recipes that cost about the same, a plan takes the one learned in one of your cities
- Memory: Details > Settings, Gold, Trophies and Professions, and the typed commands, are read when they're first used
- Guide: when a zone has nothing left but quests that wait, only those of this visit are let through. The rest wait, and the route moves on
- Walking map: its links and the places' own ways are kept packed and read when a way needs them

### Fixed
- Guide: once an objective is done, its quest's next one isn't kept first when it's a long way off or over the sea. Any step over the sea has the way there before it, and the arrow says so in a sentence when there's no boat or zeppelin to suggest
- Guide: camps well over your level are gone round in every zone a way passes through, not only the one you're in
- Professions: a recipe with no trainer's fee was used with no word that it has to be learned (Goldthorn Tea)
- A recipe in your bank or bags reads "It's in your bank", not as one to buy
- Arrow: a wall too narrow for the walking map (its cells are 50 yards) between you and somebody close by. At 438 places the map now has the ways in that the ground has, up ramps and over bridges (Felgur Twocuts, Maurin Bonesplitter). Of the guide's 2,861 places, the arrow met a wall from several directions at 1,247; now at 747
- Arrow: no way over the ridge between Feralas and Shen'dralas, where there is none. The way goes by Desolace

## 0.29.141 (2026-12-26)

### Added
- Guide: a quest off the route is taken when its mobs are those of a quest you're doing, or live where you're doing it (at most 25 kills, its hand-in near its giver). Both show in the same step

### Changed
- Guide: a quest waits by the level of its mobs, no longer by its own level when that's higher. The question before you leave a zone goes by the mobs too
- Guide: an escort whose attackers the data doesn't have waits until you're within 2 levels of the quest, and no held escort is let through as the last quest in a zone
- Leveling routes: without the quests of givers who walk 3,000 yards or more (Bodyguard for Hire, Gizelton Caravan). The full route keeps them, with a note on when they're offered
- Play-through simulator: looking for a giver on a long round costs time, and an escort well over your level fails

### Fixed
- Guide: a held quest it had sent you to was held again when another quest opened
- Auto-accept: a follow-up quest is taken in the same talk as the hand-in
- Guide: a quest giver you've targeted who offers nothing is said to be there and not offering, no longer to be away

## 0.29.140

### Changed
- Arrow: on the guide box's Gold and Professions tabs it points to the first shown step that has a place: the auction house, bank, mailbox, a trainer, or a vendor who sells the step's supplies (the capitals' vendors). The Target button follows it. With no such step, and on the Leveling tab, it points to the guide's step

### Fixed
- Guide: nine quests whose item is used on a mob say how (The Burning of Spirits: the mob has to die while the gem channels), and a step of several quests shows the note of any of them, not only the first's
- Guide: a quest whose items many kinds of mob drop had its camps checked in one frame, ~26 ms the first time after each new version; now a share a frame
- Companion: Overview's plan, the tray icon's tooltip and Your week's comparison follow the character you last played out in the world. With characters on more than one ruleset they always showed the Normal one's

## 0.29.139 (2026-12-26)

### Added
- Guide box: a Professions tab with one profession's steps (buy, fetch, smelt, make, sell), its items as the Gold tab shows them. It stays up at the bank, at the auction house and in any profession window; icons at its top pick the profession, kept for each character
- Profession window panel: "Keep on screen" shows its steps in the guide box

### Changed
- Guide box: its tabs are icons down the left side. The profession window's panel stays away while the guide box shows the same profession
- Gold tab: the crafting climb's row opens the Professions tab

### Fixed
- Gold tab: once you've bought for a round of crafts, the round stays as it is till you've made it. Each earlier craft that sold while you shopped added its mats to the list again
- A profession's "Put in the bank" step leaves out what today's crafts to sell use
- Details > Settings > Help > Speed: a slow moment seen again under a newer version starts over, so an old one isn't listed as the new version's

## 0.29.138 (2026-12-26)

### Added
- Mob tooltips: what you've looted from that kind of mob, its worth each and its best drops with your own chances
- Item tooltips: your own drop chances with the count ("10% yours, 5 of 50"); few corpses are marked rough and rank lower
- Farm sessions: loot value and gold an hour, against your earlier sessions and what Goldfang said the farm pays. Time away, in cities and logged out is left out, and a session carries on after a relog
- Details > Your farming: the mobs you've looted, what each item came from, and your sessions, sortable, with details beside the list
- Settings > Goal > Save for an item: shift-click an item and its price is your goal
- Characters: what your characters own together, and a search for who has an item

### Changed
- Check, Report a problem, Review and Market are compiled when first opened (70 KB less from the login)

### Fixed
- The game's calendar loading a few seconds after a login made the guide work out its whole route in one frame (~0.3 s)
- The map pins' first look after a login or a new level read every quest in one frame (0.2-0.3 s); a few ms a frame now
- An error in a guide pass worked out over frames was reported twice

## 0.29.137 (2026-12-26)

### Changed
- The disenchant table and the companion's page previews are read when they're shown, not kept from the login (18 KB less)

### Fixed
- Off the planned way, the line on the map and the minimap ran back to where it had started, while the arrow pointed right

## 0.29.136 (2026-12-24)

### Changed
- The walking map is made from the game's latest build with every building in it: 506 of them, Blackrock Mountain among them, were read as nothing before
- Ways inside: through Blackrock Mountain between Searing Gorge and Burning Steppes, to the tomb in it, into Hive'Regal, up to Roguefeather Den and over the bridges to the Sacred Fire of Life
- The arrow aims at the next bend of its way, never past it, goes round camps and cliffs in one way, and stays on it over lifts, bridges and hairpins
- The arrow's yards are those you'll walk; they were about 9% too many, and jumped when a straight line turned into a way
- Zones, boats, zeppelins and flights are placed by the game's own tables
- The Horde's route, and the Alliance's with Group quests off, are planned again from level 50 on
- An opportunity to resell something whose price is falling counts two more days of the fall
- A plan you've begun keeps to buying or making a part, unless the other is a tenth cheaper
- A part you can make from what you hold is made, and bought only when that's a tenth cheaper
- Text in the panels and on the pages wraps instead of ending in dots, and lists say how many more there are
- About 50 KB less memory after login
- What a profession earns counts one transmute, the best: they share one cooldown in the game's own data. Learning another counts only what it brings over the best you know
- Flips: the Gold tab's step and the Flip tab use one rule, with your reserve left alone and the plan's own profit
- The guide says how many quests there are to take around you before a long trip
- At level 60 quests are sorted by their gold, not gold per XP, and zones no longer say "a level"
- Price movers are items still moving over the last 3 days
- The Buy tab without the companion points to Craftsman's Writs, which work without it

### Fixed
- The arrow led 4,680 yards round by the Barrens from Gloomrise to Muln Earthfury, 600 yards south: a line meant to keep routes off Mulgore's rim cut through the Skywatcher Plateau, which is new in Forever
- The roads into the Hinterlands from Hillsbrad and eight other passes were shut on the walking map, Mount Hyjal's valleys were cut off, and a ledge you can drop from hid the way up to it
- The arrow kept the way to the last person you asked for when the next one stood nearby, and stopped at the wall between them
- Partway through a mountain or a hive the arrow turned back round it
- The arrow pointed straight at the step, over any cliff, while its next way was searched, and all through a fight
- The arrow turned back to a way it had passed over once you were nearer
- A way round several rocks could be drawn over itself in loops
- The guide flew between Booty Bay and Duskwood several times running: a quest's flight is now for that quest until you've done something in its zone
- Mages were told to teleport to the city they stood in
- Crafts to sell, the mats to make for them and a bank trip went from the Gold tab once some of it was done, or after a /reload
- Mats bought for a craft were offered for sale, or counted for another recipe
- A vendor's list counted items a craft would have made, though the craft wasn't shown
- A craft with mats in your bags, and a climb whose mats you hold, weren't said when they paid little
- Mats another of your characters uses later were sold
- Letters you mailed by hand were asked for again
- The mount goal stayed after the mount was bought, had two shortfalls, and left out the spells due by then
- The vendor panel kept back mats of crafts you can't make, which the Gold tab said to sell there
- The Post tab said nothing was left when goods waited for gold for their deposit
- Goods for a vendor come first when they pay your deposits, and the bank or the mail when your bags are full
- Herbs and ore were suggested in the other side's lands, and fishing on another continent
- Item names that load late are filled in on every page
- The tooltip says why a vendor is best when the auction house pays more
- Mats that a craft and a climb both use were still offered for sale when you had bought enough for both, also the ore for bars that today's crafts take
- A letter from another character didn't cost its time for a craft that also buys mats
- A craft paid less on the page once its ore was in your bags
- The arrow's yards went from 750 to 936 where a straight line turned into a way
- Back at a spot you'd walked to minutes before, the arrow could take up the old way and point across a cliff
- The tooltip could say a price was rising and down 55% at once
- A product was listed twice in the crafting margins, and the mount's price read 521g in one place and 522g in another
- A poster was named as the giver of the quest of the same name

## 0.29.134 (2026-12-24)

### Changed
- Mats you bought to craft with are kept, and suggested for the bank, while a recipe within the next 50 skill points uses them; they're for sale again when that pays more than you paid, after the auction house's cut. At most 1g or a tenth of your gold is held back this way
- An item's tooltip says when it's kept because you bought it, what you paid and which skill it's for

### Fixed
- Mats you hold were counted for a profession's next batch and again for the crafts to sell, so making what both steps said left you short
- A craft whose auctions keep coming back unsold was still counted at the auction house's price, then sent to a vendor for less than its mats
- A profession's page said to sell mats that the Gold tab said to bank for a later step
- A recipe the game hadn't loaded yet showed as "item" and a number on the Buy tab
- The auction house, mail, vendor and profession panels weren't redrawn when the game loaded an item's name

## 0.29.133 (2026-12-23)

### Changed
- The Buy tab's price check looks up the recipes a crafting stretch buys on the auction house, and lists each with its price; a click searches for it in Browse
- A recipe's price also follows what you see when you search for it yourself

### Fixed
- Recipes bought on the auction house were counted at their estimated value, not the cheapest listing: 13s 94c for plans listed from 75s
- A crafting stretch kept the recipe price from the day it was set, and its profit with it
- A recipe already in your bags or bank was still a recipe to buy

## 0.29.132 (2026-12-23)

### Added
- Take out and Put in buttons on the Gold tab's two bank steps while the bank is open: move a step's items to your bags or your bank, splitting a stack when only part of it is needed
- Settings > Display > Items on the Gold tab: a step's items as icons, or as a list with each item's name and count

### Changed
- The Gold tab's craft step shows what to make as items, as the other steps do; its names ran out of the line
- Crafts to sell that together earn less than your time for them is worth are left out of the plan
- Rows in the guide box take two lines when their text needs them
- The dungeon that suits you now and an event that's on are rows of their own on the Gold tab; a click opens the Dungeons or Events page
- Settings show the whole description of each setting, on as many lines as it needs, and five of them are shorter

### Fixed
- Food, potions, campfire kits and other things you'd use that the plan had you craft to sell left the post step and the Post tab once they were made; they stay until they're sold
- The Gold tab said to post items you hadn't crafted yet: a craft whose items get posted is now its own step before the post step
- A row whose text is cut off with "...", in the guide box, in Details and its tables, or in the mail, vendor and auction house panels, shows all of it when you point at the row

## 0.29.131 (2026-12-23)

### Added
- The vendor panel offers what today's crafts on the Gold page need from a vendor, such as Salt and Simple Wood
- The mail panel splits a stack, so only what a character needs is sent

### Changed
- Quest levels, gold, XP, rewards and goals come from WoW Forever itself for 5,282 quests, in place of Classic's figures
- With Group quests off, the route from 20 to 60 is planned on those figures: 11 to 28 hours quicker to 60 over 14 characters played through on the test client
- The Gold tab shows a step's items as icons with counts, grouped by what they are for, in place of a paragraph
- Flips, snipes, resets and undercut auctions worth less than half a minute of your time are left alone, and the panel says so
- The Post tab shows the minimum it posts by, with a vendor's price and a gear version's own price counted
- 117 KB less memory on a new install

### Fixed
- The vendor panel offered vendor flips at whatever the vendor asked, even at a loss; the profit now goes by the price asked
- With less gold than a full stack costs, the vendor panel offered none of a mat; now as many as you can pay for
- The mail panel promised the same goods to two characters, and said goods in your bags were in the bank
- The mail panel's list for the auction house could hold goods a vendor pays more for, or that a climb or quest needs
- The Gold tab said to mail goods to your bank character with an auctioneer close by
- An item nobody else is selling, with no known price, said "cheapest is -, under your min"
- After a buy, the panel says to take the goods out of the mailbox before posting them

## 0.29.130 (2026-12-23)

### Added
- Craftsman's Writs that pay are one step on the Gold page, by the zones your route goes through
- A recipe worth learning is a step when its first week pays for it
- Spare gold goes to the character closest to its mount; what each character needs comes as one letter
- The Gold page says when a vendor's limited stock may be sold out
- When a recipe worth reselling costs more than you carry, another of your characters is asked to mail the gold, on both characters' lists
- A quest in your zone that raises a profession's cap is a step

### Changed
- The Gold page lists the best eight steps; the rest fold under "More"
- Mats kept for a profession's later steps: the plan says to bank them, right after a bank trip it already has, or once they'd free three bag slots
- One rule for vendor or auction house on every page, the vendor panel and tooltips: posting has to bring more than the quarter minute it takes
- Farms and gathering runs count what the auction house can take in a day, how many nodes are up, the sea between and your level
- A drop you cook or craft with costs the plan what it would sell for, not nothing
- What a climb still uses is kept off every sell list, with the reason said
- A profession short of its cap waits until you pass a trainer; one at its cap comes first
- An hour's plan leaves out farms, flips and crafts that bring less than the time they take
- Price movers lists only items with 1g or more changing hands a day
- Drop rates from Classic are scaled to what WoW Forever's mobs have really given players (cloth 85%, common drops 65%, green or better 20%), so farms are worth about a third less than before; real kills still replace them
- Vendor flips and "where to buy" go by what the vendors you've visited really have; Goldfang notes it when you open one
- Quest gold, XP, rewards and kill counts can come from WoW Forever's own quest data in place of Classic's (32 quests so far)

### Fixed
- The mount goal says it's reached when your characters have the gold between them, and one shortfall is used everywhere
- Mining and herb runs were picked by skill alone, in zones over your level
- The City of Dalaran was listed at 56-60 for the Alliance; now from 29, as for the Horde
- The quest data mixed node and creature numbers in places, so a vein's ore could be shown on a mob
- A climb's crafts were valued at a vendor's asking price when a vendor stocks them (Heavy Dynamite), so some Engineering plans promised gold they don't make
- A trainer's rank you can't pay for is no longer a step
- The raid week price pattern takes 310 KB less memory with the companion
- Flips too old to buy by say so, instead of "you've checked them"
- Farm rates, ranks, trainers and drop lists agree between the Gold page, the guide, tooltips and the companion window

## 0.29.129 (2026-12-22, came out in 0.29.130)

### Added
- The gold plan weighs buying a mat against buying what goes into it, for every mat you know how to make (bars, grinding stones, bolts), and takes the cheaper way. The Buy tab says what a bought mat is for, and Make your mats comes before the craft
- The price check looks up both the mat and what goes into it, and the choice goes by those prices. Leveling plans do the same, once it saves 5% or more, so a few copper don't change the list under you
- A fish you can catch at your skill says where on the Buy tab ("fish them instead"), as ore, herbs and leather say where to gather them

### Changed
- The gold plan no longer has you buy mats for crafts that would bring in very little in all: under 10c a level, twice that at the auction house. What you can make from your own mats stays
- "Mail to" yourself reads "Have your alts mail you mats", "Vendor instead" names the items with the real reason, and a profession step with nothing to buy says so
- Ore that sells for more than its bar is still weighed at the prices you check, but what you hold of it is never used up for the bar

### Fixed
- The gold plan bought Copper Bars and Coarse Grinding Stones when the ore or stone was cheaper and you knew how to make them: it only made a mat from what you already held
- A crafting stretch set in an earlier version could buy finished mats at twice the price of making them
- The Gold page said to post items a vendor pays as much for once the auction house's cut and deposit are off; the vendor panel already said to sell them
- Crafting mats on the Buy tab stay on it when the plans aren't loaded yet
- Coal was listed as something to fish for; what vendors sell is left out of the gathering advice
- A character no longer gets a letter of a few copper for a training fee: under 5s short isn't worth one
- "Level up" says where, for every character, instead of nothing at all

## 0.29.128 (2026-12-22)

### Added
- The Buy tab checks its prices first: one click looks up every mat on the list, and what the plan's crafts would sell, at the auction house. It only searches; each purchase is still your click
- The check prices the amount you need, not the cheapest listing. Crafts that don't pay at those prices drop out with their mats, others take their place, and the tab says what changed and why
- A crafting stretch's mat over your max, or not listed, shows as waiting, with where to gather it. When only part of what you need is within your max, that part is on the list
- A mat you skip on the Buy tab is left out of the gold plan for six hours, with the crafts that need it; a click on its row puts it back
- Collect your mail is a step of the crafting checklist and the Gold page when mats you bought are waiting there

### Changed
- The Gold page and the crafting checklist say "Check prices, then buy on the AH" until the prices are checked, and use the checked prices after that
- A whole-market Scan prices counts as the check

### Fixed
- A crafting stretch kept the prices of the day it was set, so its mats could read as over your max for up to a week; its recipes stay as set, its prices are today's
- The Gold page told you to buy mats you had just bought and not yet collected from the mail; the Buy tab did too after a /reload
- The Gold page says to take a craft's mats from the bank when they're there; it only said to craft
- One very cheap listing of something you craft no longer stops the plan from making it, once its listings are checked

## 0.29.127 (2026-12-22)

A review of the whole product: addon, companion, server, site and text.

### Added
- The companion works for a player with no other addon: gold, level, professions and what each character holds come from Goldfang's own saved data. Before, it gave no goal advice, showed 0 gold and made no crafting plans
- The Account page and the dashboard show a Battle.net account that was linked to yours, and say when this PC was moved into or out of an account
- The companion window follows Windows' contrast and reduced motion settings, and its charts have values a screen reader can say
- Forget a character you deleted (Settings, Bank and alts): its gold, bags and professions stop counting. Logging in on it brings it back
- Flips come with the price feed, so players without Battle.net keys of their own have them; there were none for them before
- Item names, kinds and levels come from the companion's own files for players without Battle.net keys: the raid list was empty for them, and advice could read "item 25054"

### Changed
- Spawn points take two characters a coordinate: about 245 KB less memory in game with live data. The companion still writes the older form for an addon that reads no newer one
- Big numbers in the addon have commas (1,240g, 17,122 XP), as on the site and in the companion; a dungeon or zone whose quests pay no gold no longer reads "0c"
- Hourly estimates are rounded: "about 13g an hour", not 12g 86s
- Each version of a piece of gear ("of the Bear", "of the Eagle") is posted, undercut and canceled by its own price
- Income from crafting is worked out per item sold, not per craft, in the profession comparison and the climb: a recipe that makes 200 at a time read up to 200 times too high
- What you paid for an item is kept per ruleset, as each has its own auction house
- The default goal counts only the gold of characters who can mail each other
- An update reads each saved file once: 16 s instead of 21 s on a large database

### Fixed
- With no other addon installed, Today says when to train your class's spells and what they cost; the companion didn't know your class
- A training step says where the nearest trainer who teaches that rank is; with no quest addon installed it named none
- Snipe finds trade goods for players on the price feed; every item was marked as gear, which it leaves out
- Flips and Snipe no longer miss a deal because the next listing is only slightly dearer
- A Craftsman's Writ you've bought stays listed until you hand it in, whatever the next one costs
- When two of your characters can make a craft, only one is mailed the materials; each was sent the whole lot
- A new player's goal counts what the route's quests pay until some play is measured; it said "on track" with 52s of 152g
- With no list of flips for your auction house, the Gold page says so instead of calling your prices too old
- The Plan page shows the goal for a character the companion hasn't planned yet, instead of "Nothing here yet"
- The companion's plan no longer comes out empty for a character with nothing to sell in its bags
- When a part of the plan can't be worked out, the rest is kept and the companion's log says which part failed
- The vendor panel no longer offers mats your crafting needs, or gear worth more, because the item sold badly before
- Once you reach the goal's level, the plan says to quest toward 60, not toward the level you already have
- The gold plan makes a craft's bars, bolts and stones from your own ore and cloth when that's cheaper than buying them
- Your goal keeps what you made before a /reload, where it dropped out until the companion's next prices were loaded
- Sales, buys and expired auctions from before an hourly price update count at once, not after your next session
- The Market page says when its prices are over three days old, and gives no advice to buy or sell by them
- A character of the other faction isn't offered flips and deals from an auction house it can't use, and the goal says which characters' gold it counts
- With characters of both factions, what you scan at one faction's auction house no longer replaces the other's prices
- The Dungeons page lists the dungeons for your level first; at 60 it opened with 17 you had outgrown
- Miners and herbalists are sent to train Expert from level 10 and Artisan from 25, not 20 and 35
- Your own character on the Characters page shows its level, gold and skills as they are now
- Once the companion's prices are over 3 days old, the gold plan stops saying what to buy and craft, and says why
- The Market page's raid notes read right after the raids have opened
- Before your first visit to an auction house, the companion gives you your region's prices; its empty price file hid the
  ones the addon came with
- The weekly report takes the mats off what a craft made, and has the week's last day in it
- Your week in the companion lists the best sellers of the last 7 days, as it does the gold; the list was empty every Monday
- Selling more of an item than you ever bought counts the rest as loot, not as a resale that cost nothing
- After you move to the other faction, your auction house is found again; prices stayed on the old one
- Saved game data cut short by a crash no longer keeps new prices out of the game
- The advice scorecard judges a flip by its own sales, not by the same item you farmed later, and counts only the characters on your ruleset
- An update whose download is cut off is tried again; three dropped connections made the companion stop trying that version
- When Windows keeps the companion out of the AddOns folder, or the game has moved, the window says so and what to do; it only said the update didn't finish
- The game is found by itself when its folder has accented letters
- "Start with Windows" works when your Windows user folder has characters from another language or a curly apostrophe; before, nothing happened and nothing said so
- After a power cut during an update, the companion updates again at once; it could refuse for up to 3 hours
- With no other addon installed, your crafts are planned from the recipes you know; there were none, and recipes you know were listed as worth learning
- "Don't smelt" shows only when the ore brings in more than the bar after the auction house cut on both
- How many to make is right for crafts that make many at a time, such as arrows
- The companion's "flips waiting" counts your flips; it always said 3
- Your week's auction gold and the sale prices you share leave out the deposit that comes back with a sale
- An update that never downloads correctly is tried three times, not every hour
- Gold figures: a deposit that comes back with a sale isn't income; flips see one price split over two auctions; raid stock-ups stay within what's listed; a drop is never worth less than a vendor pays; an item nothing sells of isn't worth its asking price; vendor prices are known without API keys
- Price alerts: no false undercut just after the game closes or from the other faction's auction house, and a find a message had no room for is named in the next one
- Craftsman's Writs: the most to pay stays safe once you own half of a pair, the bank counts, and a pair isn't listed when nobody sells one of the two
- Selling: a mail already sent is never offered again after another addon's error, a stack sold in parts counts once, and the vendor panel keeps what your crafting needs
- Money: your own gold in the mail counts toward the goal, moves between your characters aren't income, "1,000g" can be typed, and a Paladin's or Warlock's goal below 40 asks no mount gold
- Guide: a gray quest that a later one needs, or a class quest, is never offered to drop; Skip works on a failed quest; a click on a travel or training step opens the guide; no walked path is learned aboard a boat
- Screens: guild goals across the weekly reset, cooldowns of a dropped profession, "1 left" of five dungeon entries, and the Keep mats switch
- Companion: every button says so when it couldn't do its job; settings survive a power cut and a full disk; an upload whose answer was lost is sent once; a feed cut short never replaces the last good one
- Companion: a save file it can't read, a full drive and an update that didn't work are each said in plain words, with what to do; an installer that doesn't finish is tried three times, not forever
- Companion: a damaged database goes back to its newest good backup by itself, and a restored backup no longer takes in what was left of the damaged one. When the drive is full or a file is in use, it says so and keeps the newest backup for the next try
- Companion: one bad value in the addon's save file leaves out its own row; the read stopped there, so nothing after it came in
- Prices: an empty or cut-short answer from the auction house is skipped; it would have counted every listing as sold
- Quest rewards: the best one to sell counts the whole stack and what the auction house keeps
- Reputation: only quests your class and race can take are counted
- Map: deliveries, and quests an object gives or takes, have their pins; an objective you've finished leaves the map
- At 60 with Mount money off, a reputation or a dungeon you choose keeps the guide on; the click did nothing
- A quest an item in your bags starts is listed once, not twice
- Size: scans and bag counts over 30 days old are kept one a day, and the addon saves at most 3,000 auction results
- Server: the admin page opens only for the author's own Battle.net account
- Server: a new install's id must be of the kind companions make, so every PC in an account can be removed; a removed PC takes a Battle.net account it linked in the last 30 days with it
- The bars and crafts of a plan are listed in an order they can be made in
- AH panel, posting: it never offers to buy listings up to a price far over what the item sells for, never posts under what a vendor pays, and leaves your other characters' listings out of the competition
- AH panel, buying: a price that changes before you click is shown and checked again, Skip waits for a price that's on its way, and mats still in your mail aren't bought twice
- Your goal counts an auction's gold once when you collect it; it counted twice until the companion's next update
- "Got an hour?" plans your gold once: the mats for your crafts first, then flips from what's left
- A timed plan is judged by what you made out in the world; older auctions that sold meanwhile are named beside it
- A craft's profit is said for one craft, not "each", when it makes several
- Gold figures in the companion: loot from an hour in a city isn't the next minute's questing, a craft's profit has the deposits lost on unsold auctions off, canceled auctions count against a flip, and mats you bought are paid for once
- The advice's flips are the ones on the Flip tab, as many as really sell, and no longer said as gold an hour
- Sharing works for players with no other addon: an hour of play without a known level made the server refuse everything they sent
- The companion's Sharing page says when your data was last sent; it only said "On"
- One number out of range, such as a scanned price of 0, no longer refuses everything you shared that hour: the server leaves that row out
- A stack listed at under a copper each is scanned as 1 copper, not 0
- A first upload with weeks of scans fits: the newest 100,000 prices go
- A Hoard find made while the PC's clock was ahead no longer stops later finds from being sent
- A bug report the server won't take no longer holds up the ones after it
- Server: an upload it can't store is said in its log, and the admin page counts installs none of whose data was kept that day
- Server: stalled uploads no longer keep others out; a new key also ends unused move codes and links; a player's data can be deleted on request; a leaderboard name follows its player to a new PC
- Site: a skip link, one heading order, a visible keyboard ring, readable small text and larger tap targets

## 0.29.126 (2026-12-22, came out in 0.29.127)

### Added
- Craftsman's Writs on Details > Gold: the writs that cost less than their coin pouch is likely to pay, writ and item together at today's prices, by the zone they're handed in, best first. It leaves out the ones this character has done, and those above its level. A click points the arrow to who takes them
- The writs that pay can go on the AH panel's Buy tab: each writ and its item, by zone, with the most to pay for the pair to still make gold. A click searches the auction house for it, and you buy it there
- Goldfang measures the coin pouches you open, and counts them more with each one instead of its 70% estimate
- Gear and single items found by Snipe: a click searches the auction house for the item
- A Craftsman's Writ's tooltip says if this character has already done it, who takes it, what the item it asks for costs and what the pouch pays
- Mount Hyjal's Heavy Thorium Vein, Demonsage and Marefoil in the gathering advice and on their tooltips
- A price of your own on a watched item: Goldfang asks for one when you add the item, and a click on its row under Details > Gold changes it. The alert then comes at that price or less, in game and from the companion, instead of at 20% under the usual

### Changed
- Under Details > Gold, a watched item's row stops watching it with a right-click (it was a click)
- With the companion, prices, posting rules and gear version prices take about 30 KB less memory in game. Gear versions within 5% of each other now share a price (was 3%)

### Fixed
- Alchemy costs used the ingredients from before Blizzard's changes of December 11: the four big flasks take 20 of their main herb now (was 30), and 21 other elixirs and potions take fewer herbs or a cheaper vial
- Herb nodes were counted at half of what they give since Blizzard doubled herbs on December 17. Black Lotus, Demonsage, Marefoil, Grave Moss, Stranglekelp and Wintersbite are still counted as before, and high-level herbs now include their small chance of a Black Lotus

## 0.29.125 (2026-12-22, came out in 0.29.127)

### Added
- Price alerts in the companion, off until you turn them on (its Alerts page): a watched item listed at 80% of its usual price or less, or an auction of yours undercut, checked every half hour while the game is closed. They come as a Windows notification and, if you add a webhook, in your own Discord channel

## 0.29.124 (2026-12-22)

### Added
- "Say price in chat" under the window of a clicked item link: it puts the item's price, how many sell a day and how old the price is in your chat box, and you press Enter to send it. Details > Gold > "Say a price in chat" does it for an item you pick. Goldfang never posts anything itself

### Changed
- With the companion, gear version prices ("of the Bear", "of the Eagle") and posting rules take about 300 KB less memory in game. Versions within 3% of each other share a price

## 0.29.123 (2026-12-21)

### Added
- A bait guard on Flip and Snipe (with the companion's hourly prices): a listing counts as a bargain only when it's under what the item has been listed at for a quarter of the past week, so a price that keeps coming back is no longer offered as a rare find. On three weeks of hourly data that takes buys that would have lost money from 11% to 8% for trade goods and from 23% to 10% for everything else
- Snipe says when your own scans have already seen an item this cheap for 4 hours or more: most real price errors are gone within the hour
- Flip and Snipe say how old the prices behind them are. When the companion's prices are over a day old, Snipe asks for 40% or more under what an item sells for instead of 15%

### Changed
- Snipe without the companion suggests buying at most a tenth of a day's region-wide sales of an item, as it does with the companion (was half a day's), and holds Black Lotus and Arcane Crystal to the vendor's price

### Fixed
- With a cooldown craft ready, the chat could say so again every minute while you cast other spells
- A cooldown craft could show as weeks away after the PC was restarted, and a craft with a mat that has no price showed too high a worth
- Your characters' bank tabs weren't counted in the tooltip's holdings, and closing the bank could empty the count
- A recipe the game hadn't loaded yet was left out of "can craft it" until you opened the profession again
- The value of a sold stack counted one item instead of the stack
- One sale mail could clear several sales of the same item from Today, and a mail from another player with the same subject could too
- A sale the game announced twice was listed twice
- Opening a mailbox before its mail had loaded cleared the warning about mail that's about to expire
- The disenchant line could count an enchanter of yours on another ruleset

## 0.29.122 (2026-12-21)

### Added
- Item tooltips have a Best line for gear you could disenchant: the auction house after its 5% cut, the vendor's price and what disenchanting gives on average at the AH (the original game's disenchant table, by item level and quality), the best first. Also for an item a vendor pays more for than the AH. The vendor panel keeps a green that's worth more disenchanted when one of your characters is an enchanter
- Item tooltips say how many of the item each of your characters holds (bags and bank, as each was last seen) and which of them can craft it. Each character's bags are noted as they change, its bank when you open it, and its recipes in the profession window. Your characters on this ruleset only
- Cooldown crafts (the transmutes, Mooncloth, Forever's own transmute and the Salt Shaker) are tracked on every character from the game's own cooldown: Details > Characters lists them with when each is ready and what it's worth over its mats, Today has a line when one is ready, and the chat says each one once when it's ready again (Settings: Cooldowns ready). Crafts whose timers end together are shown as one
- A coin sound when the game says one of your auctions has sold (Settings: Sound when an auction sells), and Today lists the sales whose gold is on its way to your mail, with their value and when it should arrive
- At login, a chat line and a Today line when one of your characters has gold or items in its mail that expire within 3 days (Settings: Mail about to expire)

### Changed
- The bug report's "Added for us" line no longer names a slash command
- Lighter after login (a fresh install 7,148 KB, was 7,292 before this version's additions): the quest level and "done" answers the guide keeps during a pass are packed several quests to a number, the route's quest gold is one packed list of the quests that pay, and What's new keeps 0.29.100 onward (older lines are on goldfang.gg's changelog)

### Fixed
- Another addon on Forever also uses /gf, and with both installed the chat box gave it to whichever it read last. Goldfang now takes /gf only when no other addon has it; otherwise it keeps /goldfang, says so once, and its chat lines name /goldfang. The minimap button opens Goldfang either way

## 0.29.121 (2026-12-21)

### Changed
- At level 60 the route question (the guide box, Today and the welcome) says what each route does there: Fastest takes the quests that pay best for your time, toward your epic mount (or the best quests left, with Mount money off), and Every quest goes zone by zone, for reputation and finishing zones. Below 60 it reads as before
- With no goal set in Goldfang or the config, the companion's default goal follows the goal character's level as the addon's does since 0.29.120: riding at 40 below 40, the epic mount at 60 (your Gold at 60 setting) from 40. A goal you've set is kept

## 0.29.120 (2026-12-21)

### Fixed
- With no goal set, a character of 40 or over was offered "Mount at 40, 100g" (a level 60 with 600g; Plan then called the goal done while Mount money said 232g short of the epic mount). From level 40 the default goal is now "Epic mount at 60" at Mount money's gold for 60 (your Gold at 60 setting, or the class mount quest chain's cost); below 40 it's riding at 40 as before
- Plan's goal line at 60 counted the route's quest gold only up to level 60, so it said 400g to go beside Mount money's 232g short; it now counts the route's level 60 quests as Mount money does. A level 60 short of the epic mount is no longer told the farm "speeds up as you level"

## 0.29.119 (2026-12-21)

### Added
- The AH panel's Snipe tab works without the companion: the whole-AH scan flags listings at least 40% under your region's sale price from the prices your version came with, for items that sell 5 or more a day region-wide (the companion's 15% margin against your realm's prices stays when it's running). Commodities get the usual live check and buy clicks; other items are listed for you to check, as gear is. The tab says which prices it used and how old they are

### Fixed
- The Reputation page listed every faction in the quest data, 34 rows for a new character, Forever's own as "Faction 2827" and one as "0 quests left, 0 reputation". It now lists the factions with reputation still to gain and a name (the game's, or the addon's own list); a faction you've planned stays listed

## 0.29.118 (2026-12-20)

### Fixed
- The Post tab priced a version of gear worth more than the item (a random suffix: Pathfinder Footpads of the Bandit, 1g 02s against 24s 94c for all versions) at its own minimum: the minimum was scaled to the version (x4.1) but your posting rule's normal and max were not, so with nobody else selling it posted at 81s 63c, under the 35s normal scaled. The rule's normal and max now scale with the version like its minimum (alone: about 1g 43s; a dear listing capped at the version's max), and the Post tab shows the version's min, price and rule ("x4.1 for this version")

## 0.29.117 (2026-12-20)

### Fixed
- Today's plan priced the mats it buys at their value (the median of today's AH, the region's sale price and what sells, held to 1.5x the sale price), not what buying them costs: Copper Bar at 2s 55c with 3s 45c the cheapest on the PvP AH, so the plan picked crafts that only paid on paper and the AH Buy tab, at 120% of that, skipped their mats as over your max. Mats you buy are now costed at today's AH (analytics buy_price: the cheapest 15% listed now; the newest scan's cheapest for your own scans) in the craft list, the profession climbs and the mats sent to the game; what you hold and sell keeps its value. On the PvP house's prices of 2026-12-20, 129 of 528 crafts that paid no longer do

### Added
- The Gold tab's "Buy on the AH" step names a mat the Buy tab found over your max since ("1 over your max", wait or raise your max) and one well up on its usual value (25%+, "up 35% on its usual 2s 55c"), on hover

## 0.29.116 (2026-12-20)

### Changed
- Crafting Make steps count to a skill target: "Make Heavy Bronze Mace until 147 (about 6)", done when your skill gets there. The "about" is the average from each point's chance at the recipe's color (orange a point a craft, yellow less as it nears gray), from the yellow and gray levels the companion now sends with each step; past it, "1 more, a chance each time" and the mats of one more craft at a time. The skill-up header and the "with more gold" rows say the same
- A crafting stretch keeps the recipes it started with until you're past it: the batches your gold share buys all come from them, and the plan's "Changed:" note shows when the next stretch starts. It gives way after a week, or when a mat it buys on the AH has no price and you hold none
- The skill-up panel sits clear of the profession tabs down the window's right side (50 at least, past any of the window's frames that stick out)

### Added
- The AH Buy tab keeps a note of what it found each time it builds its list (saved data, buyLook), to look into a Buy tab left empty beside the Crafting tab's "on Buy tab"

## 0.29.115 (2026-12-20)

### Fixed
- Skill-up batch: crafts made at your rank came off only the Make step; the mats, the header ("mats for all N") and the Post step still counted the whole batch, so a mace made and posted was still listed to post. They now count what's left: the Make step says "(1 of 2 made)", the Post step lists the crafts still to make and the batch's made ones you still hold, the header says "mats for the last N"
- The Smelt step listed bars, not casts: "Bronze Bar x58" was 29 casts of Smelt Bronze. A recipe that makes more than one now gives its casts first ("Bronze Bar: 29 smelts, makes 58")

## 0.29.114 (2026-12-20)

### Fixed
- A quest started by an item whose drop needs an earlier quest was offered without it: the guide sent you to the Rustmaul Digsite to farm a Cracked Silithid Carapace (Parts of the Swarm) before The Swarm Grows, when it can't drop. The quest data keeps that quest in its summary's field 34; it's now read as one of the quests needed first (questdb.pre_lists), so the guide holds the step until it's done. 8 quests have it, all item-started. The full route's play-through is unchanged for all eight races

## 0.29.113 (2026-12-20)

### Added
- The companion's Your week page lists where your gold came from and your best sellers, from the weekly report (report.build detail, work/week_detail.json, shown while under 8 days old)

### Changed
- The companion window is redesigned: 980 x 680 (no smaller than 900 x 640) with a menu on the left and one page each for Overview, Your week, Sharing, Account, Updates, Settings and Help, each fitting the window; rounded cards, sentence-case labels and switches; the first-run steps restyled to match
- The Post tab names a post of gear sold in versions by the version in your bags ("Robust Girdle of Arcane Protection"), before and after its search, and its row's tooltip is that version's (AH.lua postName; UI rows take an itemLink)

### Fixed
- Items Blizzard's item API doesn't know took their name from the quest data, which names some random-suffix items after one version: item 15120 read "Robust Girdle of the Tiger" everywhere. The suffix now comes off for items sold in versions (your own snapshots or any house in the price feed), and the names are put right each update (base_names; 1,556 items on one player's data)

## 0.29.112 (2026-12-20): choosing a profession

### Added
- Details > Crafting, "Choosing a profession": every crafting profession, Cooking and First Aid from 1 to 300 on your house's prices, with the gold it needs along the way, what it costs once the products sell, what buying everything and vendoring would cost, the biggest buys and the best earner at the top (profplan.compare, kept 12 hours in prof_compare; open by itself for a character with no crafting profession)
- The companion carries its own copy of the recipe data tables (GPL-3.0-or-later, credited in CREDITS.md) and reads it when the addon they come from isn't installed

### Changed
- A profession climb can learn a recipe no trainer teaches by buying its recipe item, from a vendor (its price; not the other faction's vendor recipes) or on the AH (listed, or 0.5+ sold a day in the region); the step and the climb's recipe row say which and where
- A recipe on a cooldown over 10 minutes (transmutes, Mooncloth) isn't used to climb; as an earner its weekly count is capped by the cooldown

### Fixed
- Without one particular recipe addon installed, the companion had no recipe data: no profession climb, no skill-up panel, no vendor prices for crafting or vendor flips

## 0.29.111 (2026-12-20): a plan in the tray, a new key, built from the lock

### Added
- The tray icon's tooltip shows the last update's time and your plan now: the best gold an hour, the goal's gold to go and the flips waiting (companion.tray_tip, within Windows' 127 characters)
- Settings, Your account: "Get a new key" gives this PC a new token (share.rotate_token); a copy of the old one stops working and every dashboard login ends

### Changed
- Releases are built in .venv-build, made from requirements-build.lock with every file checked by hash (tools/build_env.py); the build refuses anything else, and publishing refuses an installer without its note (dist/build-env-<v>.json)
- First run: step 1 says what the companion does, Finish says "Installing the addon…" while it works, the folder note isn't red before the player acts, "Auction prices: none yet" says why (Api.state prices_why), and the first close to the tray says Goldfang is still running there (companion.first_close)
- The price feed check also judges each house, and each item seen in 5 or more houses, between feeds 6 hours apart or less (feed_shift ITEM_LIMIT 5x, ITEM_MIN_HOUSES, ITEM_HOURS; on the share server and in the companion); measured on 48 hours of the producer's hourly snapshots, US and EU, it holds back nothing real. A held feed is taken only when a newer feed agrees with it
- The share server forgets a PC not heard from in a year: every row it shared, its leaderboard name, then its account if empty (app.forget_gone; a blocked PC's id stays)

### Fixed
- Game text no longer says prices come in every hour (the companion runs after each play session since 0.29.105): the pages shown without the companion, its link window, the Gold page, Flips, crafting, Report a problem, and the tour's last page in all five translations
- A dashboard link (#c=) for another account than the one logged in asks first, naming that account's PCs
- A guild member's part of the guild goal counts up to 2 shares (was 10)
- A party member's gold race total can't rise faster than about 400g an hour (an edited copy could claim 99,999g)

## 0.29.110 (2026-12-20): safer accounts

### Added
- A PC that joins your account (a move code or Battle.net sign-in) is shown: a card on the companion's home screen once ("That was me" / "See my PCs"), a line in Settings, Your account, and a notice at the top of the dashboard, for 30 days (dash.account_joins, kept 90 days)

### Changed
- The admin page has its own login, made only by its own Battle.net sign-in and good for 4 hours (dash.ADMIN_SECS); a dashboard session, a phone's included, no longer opens it
- The dashboard makes a move code only within 10 minutes of logging in (dash.MOVE_FRESH_SECS); the companion makes them any time
- Each update manifest is signed for its track ("stable", "early"), and the companion refuses one served from the other track's file

### Fixed
- The share server unpacked an uploaded price feed (and the last and held ones) with no size cap: now 150 MB (_feed_json)
- The companion would unpack a price feed up to 300 MB: now 60 MB (pricefeed.FEED_UNPACKED)
- Download counts could be pushed up by one address: each address counts once a day per file (keyed hashes, today only)
- The Blizzard API keys were saved with setx, whose command line other programs can read: written to HKCU\Environment
- The sharing line was built with innerHTML: text nodes now

## 0.29.109 (2026-12-20): a readable weekly report, less download traffic

### Changed
- The weekly report: column names in plain words (report.COLUMNS), the price source named as Blizzard's auction house data, no route data for the author (Guide trouble spots), no exception text; opened from "Open the full weekly report" under Your week (the home screen's Weekly review button removed)
- The price feed: asked for at most every 30 minutes (pricefeed.FETCH_EVERY) and with the held feed's ETag; an unchanged feed is a 304 with no body (was 2.7 MB at every update)
- Walked paths shared: the 20,000 most walked (share.MAX_SHARED_PATHS); the share server keeps no more per install

### Fixed
- The weekly report counted down to a raid unlock already past ("Days to raid unlock -10")
- The weekly report's Newly profitable listed crafts at a loss at today's prices

### Server
- The nightly backup is gzip-compressed, 7 kept (was 14 uncompressed)

## 0.29.108 (2026-12-19): Report a problem in the companion, a disk cap

### Added
- Report a problem in the companion (Settings, and Report this beside a problem the window shows): the player's words with the companion's version, Windows version, what the window says and the newest pipeline.log and crash.log lines; character and game account names, folder paths, the Windows user name and e-mail addresses taken out (share.clean_error); every line shown before Send; sent to /v1/report as a report written in game; when it can't be sent, the text to post on Discord
- Settings shows the data folder's size by part, with Free up space now (companion.free_up: what each update prunes, now; not during an update)

### Changed
- The disk cap: copies of the game's saved files kept 7 days (was 30) and database backups 3 (was 7); a lower keep takes effect the same day (backup.prune); installers already installed are removed

### Fixed
- Your week was empty after the companion updated until its next update ran: it's worked out once when the window first looks
- Your week's chart left out loot picked up after midnight in a session that started the day before (share.days_earned, shared with the ranked days)

## 0.29.107 (2026-12-19): Your week in the companion, remove a PC, a safer Battle.net sign-in

### Added
- Your week on the companion's main screen (addon.your_week, work/your_week.json): gold earned out in the world (share.week_stats), hours, quests turned in, auction gold and each of the last 14 days' gold, from this PC's own records so it shows with sharing off; where your gold an hour sits in your level band only with 10+ players in it (COMPARE_SHOW_PLAYERS)
- Remove a PC from your account (the dashboard's Your PCs, asked twice; POST /v1/me/pcs): the PC moves to an account of its own and keeps working, the account's other dashboard sessions, logins and move codes end; never the last PC. The companion shows its own PC's id under Settings, Your account
- A price feed far off the last one is held back, on the share server (409, kept under held/ with why) and in the companion (data/prices-<region>.held.json.gz): prices 3 times off across auction houses, half the houses or 70% of the item prices gone; the next feed agreeing with the held one is taken, the author can force one (?force=1); the admin page shows it

### Changed
- Battle.net sign-in from the companion is finished by the companion on the same PC (security review, high): it listens on 127.0.0.1 (share.BnetCatcher), the server sends the browser there with a one-time claim, and only the install that started the sign-in can hand it in (/v1/bnet/claim). /v1/bnet/back checks the sign-in is the server's own before asking Blizzard. A 0.29.106 companion is told to update or use a move code
- The companion's status line comes from the facts (companion.status_line): waiting for the first update, amber with prices or the last update 6+ hours old, setup's one step left; the tray says the same on a failure
- The companion window: no slow moments line (the owner), the Characters tile gone, a 64 px header, resizable (no smaller than 500x640), times with their day and no leading zero, "Best way to make gold", hours of play in whole hours, the flips tile says where they are

### Fixed
- A fresh install's card said "Done: your first plan is ready" over a red "Log in to the game once": now the one step left, and no red line
- Errors showed exception text and folder paths with the Windows user name, and sent players to a Setup screen that no longer exists: plain words now (companion.plain_error)
- The sharing preview said gold is never sent: it counts every kind now (weeks of gold an hour by level band, doors, mob spots) and says no gold total
- Settings rebuilt its sharing boxes every 4 seconds (keyboard focus and clicks lost); text couldn't be selected (the move code, error lines); Get beta builds opened a box off screen; Back scrolled away; links weren't reachable by keyboard
- The in-game "connected" line and the player guide said prices update every hour
- The price feed's upload named urllib.error before importing it, so a region that failed raised UnboundLocalError

## 0.29.106 (2026-12-19): a new PC keeps your stats

### Added
- Sign in with Battle.net (the companion's Settings, Your account; the dashboard's login): Blizzard's authorization code flow through the share server (/v1/bnet/begin, /v1/bnet/go, /v1/bnet/back), the browser that started it marked by a 10-minute cookie. A Battle.net account already signed in brings a new PC's install into its account (dashboard and stats with it); the server keeps only a keyed hash of the account's number (dash.account_bnet), never the BattleTag or e-mail, and the access token is used once
- Move codes (/v1/move/start from the companion, /v1/me/move from the dashboard, /v1/move typed into the new PC's companion): 8 characters, once, 30 minutes, wrong ones counted with wrong login codes
- The dashboard logs in with Battle.net (once a companion has signed in with it) and makes move codes; it says whether the account has Battle.net
- server/deploy: bnet.conf reads the price feed's Blizzard client (/etc/goldfang/blizzard.env); its redirect URL is added in Blizzard's API Access tool

## 0.29.105 (2026-12-19): each version's price, updates after you play, quicker solo routes

### Added
- Each version's price: the snapshots keep each item's listings by version (its bonus ids, ah_variant_stats), the feed carries a version's 7-day median once seen 3 times (varFields, per-house vars), Prices.lua carries them (ns.priceVars), tooltips show This version first (or that the price is for all versions), and the Post tab searches, posts and floors gear by its own version (ns.VersionScale)
- The companion runs once the game saves (Goldfang.lua in any account's SavedVariables newer than the last run, after 20 s, at most every 10 minutes) and every 2 hours otherwise, not each hour all day
- Your plan now in the companion's window (addon.plan_now, work/plan_now.json): the best gold an hour the plan rates do or consider, flips waiting, and the gold and hours to the goal at your measured pace
- A crash log (work/crash.log, kept on the PC, the newest 200 KB): errors nothing caught, in the main thread or any other, with their tracebacks; the window says so for 3 days
- The share server can give an install a new token (/v1/token/rotate, share.rotate_token): the old one refused, every dashboard session and unused login of its account ended. No button yet: it comes with the Battle.net login (the owner, 2026-12-19: a real login, so a new PC keeps your stats)
- Daily download counts per goldfang.gg file (/v1/dl/<file>, dl_days: day, file, count only; --downloads); the site's buttons go through it once the server answers there
- The build server installs only hash-checked packages (requirements-build.lock, tools/lock_build.py) and an Inno Setup signed by its maker (security review M4)

### Changed
- The solo routes (group quests off) are the overnight route search's (work/opt/opt2.py: moved and joined zone visits, a few slow quests left out, kept only when no race of the side was slower): replayed on 0.29.105's data for all 56 race and class pairs, every one quicker to 60 (Alliance 0.1 to 2.7 h, mean 1.25 h; Horde 0.7 to 4.0 h, mean 2.62 h). The grouped routes stay: the search's were slower for 17 pairs

### Fixed
- The profession window read every recipe on each list update (TRADE_SKILL_LIST_UPDATE fires often while it's open): it reads once per open and on a real change, and asks only for recipes it doesn't know yet

## 0.29.104 (2026-12-18): no whole passes in a frame

### Fixed
- The guide's tick (its spawn watch), the map's question for the step's quest, the party message, the flight map's mark and the nearby check asked for the steps with GuideSteps, which works out a whole pass when the first one hasn't finished: 2 s after a login the tick did, 173 ms in one frame (Details > Speed, 0.29.102). They read the plan as it is (ns.GuidePlan); the pass's end redraws them
- The party message went out with no step while the guide's first pass was still on its way: it waits a moment for the plan now
- What's new counts a version's fixes (ns.WHATS_NEW[v].fixes) in the companion's release notes and the release post ("...and N fixes"), so a version of fixes alone publishes (tools/publish_companion.py, tools/release_post.py)

## 0.29.103 (2026-12-18): words for the way up, spawn points, quieter news

### Added
- The arrow says "a cliff is in the way" with the straight line's length when the way round is 3 or more times the line, 40 yards or more (Arrow.lua's WAY_UP_OVER, WAY_UP_MIN): under Lakota Windsong's cliff it said only "870 yd · the way around", pointing behind the owner, who took it for a bad path; it was the way up, by a bridge from the north
- A named mob at one of a few places: the Next box says how many places it spawns at and that the guide moves on from one it isn't at (Tracker.lua, GuideText.lua's where.spots), and the big map marks a step's places plainly when there are 6 or fewer (Pins.lua's SPOTS_PLAIN; was a faint 22% wash): the owner waited a long time at one of Rok'Alim the Pounder's spots

### Changed
- What's new opens only for a version with something new for players: a version's fixes are a count (ns.WHATS_NEW[v].fixes), told as "and N fixes", and a version of fixes alone opens nothing, its count carried to the next (the improvement plan's decision 3)
- Ranked, How you compare and the guild goal wait for a crowd (Fun.lua's SocialCrowd: 10 players in a level band of yours this week, or another Goldfang player in your guild's goal or party's race), or for Settings > Fun and friends > Show rankings before there's a crowd; counting goes on meanwhile. goldfang.gg's leaderboard leaves the nav and the companion's list (build_site.py's LEADERBOARD_LINKED), the page kept by its link (the improvement plan's decision 1)

### Fixed
- After every fight Goldfang ran about 28 frames of walking searches (Goldfang Perf: ~27 ms a fight's end, the biggest part of its work there): in the fight the arrow asked for your walked route from each square you crossed, a search each, and they waited for the fight's end. None is queued in a fight now, and one a place (Paths.lua's PathRoute)
- The quest item button and the target row asked for the guide's steps with GuideSteps, which ran a whole pass when the first hadn't finished: at login the bags' first update did, 215 ms in one frame (Details > Speed). They read the plan as it is (ns.GuidePlan); the pass's end updates them

## 0.29.102 (2026-12-18): the way up, by the walking map

### Fixed
- A walked route (Paths.lua's PathRoute) to a square the place snapped to, up to 3 squares off, was the way even where the place was on a mesa's top and the square at the cliff's foot: the owner under Darkcloud Pinnacle (Grimtotem Spying's Document Chest at 39.3, 41.5) had walked squares at 40.5-40.75, 42-43, the walked route to them was taken, and the arrow, the map and the minimap went straight up the cliff where the walking map's way up is 1,598 yards. Now a walked route counts only when the walking map lets you walk on from its end to the place (Walk.lua's WalkLineOpen), except indoors, where a cave's or a building's way in is the walked route's
- Of an objective's several places, the guide took the nearest in a straight line: Grimtotem Spying's chests 184 yards off (1,598 on foot), 397 (562) and 599 (783), the first taken. When the straight line to the nearest can't be walked, the nearest on foot is taken (GuideText.lua: Walk.lua's WalkFrom, kept per place you stand, 2-12 ms the first time)

### Changed
- The day's plan says when you've gold to spare (2g+) and no flip for it, and why: the AH data too old to buy from, or nothing on the AH cheap enough to resell; a click opens the AH panel's Snipe tab (the owner with 22g on his bank: "it still doesn't suggest any flips")

## 0.29.101 (2026-12-18): take what the loop needs, quicker routes

### Fixed
- The flight masters' quests (ns.qdb.fpq: the guide's guess at which flight paths you have before it has seen your flight map) were worked out before the zones' sizes were set (questdb.build: _fp_quests before set_zones), so a release built in a fresh process measured every zone at the default size, and the route check, a build in the same process before it, at the real ones: the check judged routes on another fpq than players got (0.29.100's old route on the shipped data: an Orc warrior 143.2 h to 60, not the checked 140.1). Now after set_zones: the release's data is the data the route was judged on
- Auto-accept took every route quest a giver offered that you could take, from anywhere later on the route, held ones too (GuideRoute.lua's GuideTakesNow read the whole todo). The owner's Tauren at 30 had 37 quests in the log and had dropped 17; Cyclonian went in 2,700 steps early. It now takes only the accepts among the guide's steps on show, a stop's with it, and your class quests; never one held for a camp over you (Guide.lua's GuidePlanTakes, GS.planStrict). The play-through models auto-accept (GF_AUTO_ACCEPT=1): it had cost 0.5-1.9 h to 60; now every race plays the guide's own plan (Human 138.9 -> 137.0 h, Night Elf 140.9 -> 139.5, Orc and Troll 140.1 -> 139.3, Scourge 140.2 -> 140.3)

### Changed
- The grouped leveling routes from a route search judged by the play-through (work/opt, 2026-12-18): 1,060 edits tried (a zone visit swapped, moved or brought next to the last one on its map, a quest left out), each kept only when its side's first race was 0.1 h or more quicker and none of its four warriors slower; 29 kept. Then played by every Forever race and class pair the play-through has, the Skyborne added (56): three Alliance edits slowed a hunter, a Night Elf priest or the Skyborne mage and were left out (Dustwallow Marsh two visits earlier, This Light of Mine and Stolen Saws left out). On the release's own build, all 56 pairs reach 60 sooner and 25 at the same time: warriors Human 137.0 -> 135.2 h, Dwarf and Gnome 137.8 -> 133.8, Night Elf 138.7 -> 137.0, Orc 140.1 -> 137.2, Undead 140.3 -> 137.1, Tauren 144.3 -> 140.6, Troll 140.5 -> 137.1, Skyborne 139.8 -> 136.9 (Horde) and 137.1 -> 135.4 (Alliance); the other classes 0.5-4.2 h quicker (Skyborne hunter 175.0 -> 170.8, Night Elf druid 159.2 -> 155.4). The solo routes are as before
- The play-through and the route check play the Skyborne, on both sides (10 races)
- A later round's accept at a town stop is taken only in a leg you're on now (Visit.lua's LATER_LOOP, ns.VisitTune); a later visit to the place takes its own. The "while you're here" giver step likewise (GuideOrder.lua's GuideNearbyStep)
- A route quest handed in well past where you'll be 60 isn't taken (GuideRoute.lua's GS.Past60): from the steps on show, the route's hand-ins still to do and their XP (QuestDB.lua's QuestXPOf), once a level; quests handed in within 300 steps of that point are kept, as the guide's order isn't the route's. Never at 60, nor on the completionist's path. Play-through (40-quest log): the Horde 0.1-0.2 h quicker with 25% fewer quests taken and never handed in (Orc 16 -> 12, Tauren 14 -> 11); the Alliance as before. Closer (no margin, or the XP x1.2) cut more but was 0.3-2.4 h slower

## 0.29.100 (2026-12-17): steady lines, the Horde's routes

### Fixed
- The big map's lines to the later steps moved as you walked (the owner, 2026-12-17): every step's spot, a camp's group or the nearest of a giver's spawns, was picked from where you stood. Each step after the first is now placed and worded from where the one before it ends (Guide.lua's chainSpots, s.mapWhere; Pins.lua draws it). The guide's own rules keep the spot from you: with the chained spots in them the play-through to 60 moved -3.3 to +4.9 h by race; as done, all eight races' hours are unchanged

### Changed
- The leveling routes from the route check, which now plays every race (8, not 4) and tries combined routes, the kept route to 40, 45, 50 or 55 and the rebuilt one after (routeguard.splice): the Horde's grouped and solo routes are the kept ones to 50 and the rebuilt ones after. Grouped to 60: Orc 142.5 -> 140.3 h, Undead 142.1 -> 140.5, Tauren 147.4 -> 144.4, Troll 142.5 -> 140.6; solo: Orc 159.3 -> 153.4, Undead 154.1 -> 149.1, Tauren 160.0 -> 154.6, Troll 159.6 -> 153.6; every race as quick to 25. The Alliance's routes play as before
- The route builder pays the class trainer before the mount (routetime.TRAIN_DUE, the nine classes' spells averaged; planner 53): it bought the mount at 40-42, the play-through at 45-49, so it planned 40-50 2.3-4.5 h quicker than it plays; now within 1 h

## 0.29.99 (2026-12-17): the way up

### Fixed
- A quest spot on a mesa's top or a ledge the walking map's cells can't reach was joined to the ground beside it by a guess, so the arrow walked straight up the cliff (Thousand Needles' Document Chest at 39.3,41.5: 470 yards "the way around" to the mesa's foot). The build now looks for each guess's way on the 4-yard quads, the models' floors (rope bridges, ramps) and the patrols' steps at their own heights (tools/terrain.py's fine_ways), ending on the main ground as the terrain has it; found, the link is that way and carries its line, which the arrow and the map follow (Walk.lua's vias, WalkData.lua's v). Only for ground a creature stands on at its height (Roguefeather Den's harpies are in a cave under their mesa: the guess stays). 43 of 160 guesses found; the chest is 1,477 yards up Darkcloud Pinnacle's path and over three bridges; WalkData.lua +2.5 KB

### Changed
- The leveling routes from the route check (2026-12-16): the Alliance's grouped route is new (Human 138.7 -> 137.0 h to 60, Night Elf 139.9 -> 138.7, Dwarf and Gnome 138.4 -> 137.8, every one as quick to 25); the Horde's grouped route and both solo routes stay. The check took a new Horde solo route (Orc 159.3 -> 154.2, Undead 154.1 -> 150.1, Troll 159.6 -> 154.2), but a Tauren, whom the check doesn't play, reached 25 an hour later on it (21.4 -> 22.4 h): set back to the old one under the never-slower rule
- Details > Class quests and Details > Dungeons read the guide's plan for their state, as the Next box does (Classes.lua, Dungeons.lua: ns.GuidePlan's modes; the guide review's stage 4): the Class quests page worked out "waiting for the next" by a rule of its own that missed class quests held for a camp, and the Dungeons page showed a planned run as "planned" while the plan had it waiting with only hand-ins left
- Each guide step carries the rule that put it where it is and its tier, first to last: urgent, at hand, your plan, detours, the route (GuideOrder.lua's GS.RuleOf, GS.TIER; the guide review's stage 6). A hand-in moved first says so ("ready to hand in, right here" or "on your way"), where it gave the zone's reason. Counted over the play-through (23 race and class pairs to 60, GF_RULES_OUT): the route placed 44% of the steps played, a near-you hold 21%, the town visit 17%, travel 6%; a plan of yours was among the next steps but not first in 0.4% (held to a step by you, travel to its own step, training at the trainer you stand by), so the tiers aren't forced on the order. The at-hand limits as a walk's time, farther once you ride, were 14 of 23 pairs slower to 60 (a Night Elf druid 1.2 h): they stay yards.

## 0.29.98 (2026-12-16): class quests first

### Fixed
- Another race's starting-zone quests weren't always left out: one rule now says whose a quest is (QuestDB.lua's NotYourStart: from another race's starting zone up to level 14, with no race of its own or a class quest), read by the class quests list, the route and what you can take. An Orc warrior's list had the Undead warrior's Agamand Heirlooms (the data has it for the whole side), and Zephras Isle's Skyborne quests were on the Orc and Human routes and theirs to take. A class quest the data marks for your race alone is yours wherever it's given (Call of Fire for a Tauren, in Durotar), and of a step's alternatives any that's yours keeps it. A class quest the data marks for the whole side is another race's when every quest before it in its chain is (Ironband's Compound after the Dwarf's and Gnome's Tormus Deepforge; the Orc and Troll warrior's Path of Defense was on an Undead warrior's list). A test over the shipped quest data checks every race and class on Forever, the Skyborne and the six new pairs included.
- The arrow pointed backwards on a way searched from somewhere else that passed by you (0.29.97 kept any way within 25 yards of you: in Thousand Needles, 2,030 yards "the way around" while the walk was 791): a way is kept only while you follow it, used in the last 20 seconds with less of it left than before, and searched again 150 yards from where it was found; a learned route found to a place is read along for a minute after (Arrow.lua ROUND_STALE, ROUND_BACK, ROUND_AGAIN; Paths.lua ROUTE_REUSE_FOR).

### Changed
- The walking map has drops you can walk off but not climb back (tools/terrain.py's drop_links, Walk.lua's "a>b" links): two neighbouring grounds 1.5 to 20 yards apart with steep ground between, no ridge to climb over and no water, a one-way way down, a fall past 14 yards weighed a little more. The owner in Thousand Needles: the arrow sent him 2,030 yards the way around for a lip "the drop wasn't far"; "small damage should be acceptable for a quicker route". Mulgore's north-east rim has none (DROP_WALLS, the owner: no way down there): Thunder Bluff to Hezrul stays by the gate. Kalimdor 493 drops, the Eastern Kingdoms 578; all 42 calibration ways as before.
- A learned-route graph keeps a walked square's one or two neighbours in a number, not a list each (Paths.lua's addNb): Thousand Needles' on a well-walked install, 2.0 MB -> 0.9 MB. A map you're not on builds none (Paths.lua's PathRoute): the world map open on where a flight lands built and kept that map's for the legs after it; they're drawn from the walking map, and a graph already built is still used. The speed check's stress session holds 150 KB less than 0.29.97's (it held 0.8 MB more). Which route you're on is worked out once a frame for the Quests list's route marks and sort (GuideRoute.lua's GuideRouteAt), not once a quest: the guide box's draw did 8-9% more work than 0.29.97's, now a little less.
- Class quests first is on by default and puts first the class quests that teach you a tool (Guide.lua's ns.ClassKey, ns.ClassKeyNow; the data's classKey from wowgold.killtime's key_quests and the quests before them in their chains, questdb.class_key): a hunter's pet, a warlock's voidwalker, a shaman's four totems save Air, a druid's bear form, a rogue's poisons, a warrior's Defensive Stance; the rest stay in the route's order. Only below 60 and while the quest isn't grey for you. The owner: "I expect most players will want it on by default". Every class quest first was 2 to 7 h slower to 60 for warlocks, paladins and the Alliance's warriors; this way, against off: shamans 3.4 to 5.2 h quicker, a Night Elf hunter 1.8, warlocks up to 0.9, a Night Elf druid 0.9, the rest the same but an Undead rogue 0.3 h slower and a Dwarf hunter 0.1. On by default it says nothing in the chat and shows no Waiting row; turned on by you (Details > Class quests) as before. Data older than this addon puts nothing first unless you turned it on.
- The play-through counts what class quests give (wowgold.killtime's KIT and CLASS_WEAPONS, tools/playthrough.py's Player.class_kit): a kill is slower without a tool no class quest you've handed in has taught (no pet before Taming the Beast: a hunter's kill at 12 29 s -> 50 s), and a class quest's weapon is yours till the greens of your level pass it (Verigan's Fist, the Whirlwind weapons). Each class's K was its whole kit from level 1, so a class quest cost its walk and fights and paid nothing back. GF_CLASS_KIT=0 plays as before; --class-first and --no-class-first set the guide's setting.
- Mount Hyjal's flight master is on the route builder's list for both sides (journey.FLIGHTS), and the zero difference at 60 is the game's 17 (GuideRoute.lua's zeroDiff; no XP at 60, so nothing changes). The builder's 400 yards a minute on foot stays: the game's 7 a second played 0.5 to 3.1 h slower to 60; the starting zone stays held to 12: 14 played the same but held a Human at 12 in Westfall to Elwynn (tests/test_shared_constants.py says why).
- While a plan you chose leads (a dungeon run, an event's or a reputation's quests, class quests first) a route accept is taken first only right beside you (GuideOrder.lua's GuideTakeNear, 40 yards), not 300 yards off (the guide review's stage 6): the run's own rule has quests you haven't taken wait till after it, and this one put them ahead of it anyway.
- Travel is worked out again for a timed quest put first (Guide.lua, the guide review's stage 5): its objectives went ahead of the route's next step after travel was worked out for that, so a timed quest 3,000 yards off had no flight, boat or hearth. Wider (for a step held first or kept for you) the play-through to 60 was slower for three races of four, so it's only for timed quests.
- Auto-accept reads the plan first (Guide.lua's ns.GuidePlanTakes: an accept of the quest among the steps the plan has you doing now, your class quests or those held for a camp), along the route only when the plan doesn't say; the same answers, without a walk along the whole route for each quest a giver offers (the guide review's stage 4).
- What a pass changes beyond its steps (a dungeon plan done, a run's leftovers done, class quests first turned off, its messages) happens once the pass is kept (Guide.lua's GS.Later, the guide review's stage 6): one dropped part way, its frames replaced by a newer pass, changed them for nothing.
- The guide publishes one plan each pass (Guide.lua's ns.GuidePlan: its steps and each plan you turned on with its state, leading, waiting or none now, and why; the guide review's stage 4). The Next box shows a plan that isn't leading as "Waiting: <plan> · <why>" (click twice to stop it), and Details > Events and Reputation say "waiting" when theirs is behind a dungeon run or has none of its quests open. An event or reputation plan behind a run looked forgotten: the box named only the run and the page said "following".
- The world map's guide line goes on across travel steps (Pins.lua's GuideMapPoints, GuideWay, the guide review's stage 5): a flight or a boat dashed from where you board to where it lands (Travel.lua's special.to; DASH_MAX 40 pieces from the same line pool), a hearth or a teleport on from where it lands with no line across (the hearth step now carries your inn as special.to), then the steps after on this map; a landing off the map heads over the edge and stops, one on another continent stops at the flight master as before. The minimap keeps to the leg from you.
- The daily route check plays each race with Mount money on, the game's default since 0.29.83 (wowgold/routeguard.py MONEY, playthrough_argv: the play-through's --money; the same 4 races and runs, so it takes about as long). It played with Mount money off, a player few are. `--no-money` on routeguard and tools/route_check.py plays it off as before, and the verdict records which.
- Tests check that the map's line from you goes where the arrow points, for each way the arrow can go: straight, a door out and in, a learned route, round a camp, a camp on a learned route and the way around on foot, from the first look and along a line the map keeps (tests/test_guide_agreement.py, the guide review's stage 1). No disagreement found: on a learned route the line cuts the bend's corner by under a square where the arrow aims at the bend itself.
- The travel and level numbers the route builder, the play-through and the addon each keep are held equal by tests/test_shared_constants.py (the guide review's stage 7, one time model): run, riding, flight and boat speeds and times, the hearth's and a teleport's cast, the long-trip and flight-master distances, the docks, the riding cost, the level gaps, the grey level, the zero difference and the starting zones. The journey and the play-through now take routetime's flight, boat and continent numbers instead of their own copies (the same values). Five disagreements are marked for the owner: guide.walk_min's 400 yd a minute against 7 yd a second, journey.LEVEL_AHEAD 3 against the guide's RED_GAP 5, Mount Hyjal's flight master missing from journey.FLIGHTS, the zero difference at 60 (17 against GuideRoute.lua's 16), and the starting zone held to level 12 against STARTER_MAX 14.
- Class quests first stays on when none is open at your level: the route till then, the Class quests page saying "on, the next at level N" (waiting), and back to class quests first when it opens. Off on its own only once you've done them all (it went off for good at the first level with none open).
- The Class quests list has every class quest of yours the route keeps, also those among its other steps: a Tauren shaman's Call of Earth, Fire and Water, a Night Elf priest's Elune's Grace (it read only the route's class legs).
- The Quests tab's "on it" mark and route sort, the quest log's order and the full log's drop pick read each quest's place on the route the guide follows for you (Goldfang_Guide's GuideRouteAt). They read an older route order shipped beside the route (707 of its quests on neither leveling route, 1,761 of the route's missing), which is no longer built or shipped (~18 KB less in memory).
- A choice you make (class quests first, a dungeon, event or reputation plan, a skip, the guide's settings, focus, stay) is worked out afresh at once: the town visit, the step a near-you rule put first and the town step the hearth was kept for go too (Guide.lua's GuideDecided, the guide review's stage 2), and a town visit stands aside for class quests first as it does for a run. Class quests first clicked in town waited behind the visit's stops until you walked away.
- The world map's and the minimap's line from you is the arrow's own way (Arrow.lua's ns.WayFromYou, the guide review's stage 3): its door, learned route, camp gone round or way around, then on to the step by the later legs' rules; straight where the arrow goes straight. The map had rules of its own for doors, learned routes and camps.
- A step on another continent can be a hearth away (Travel.lua): with your inn on that continent and the stone ready, the hearth (its cast and load, then on from the inn) is weighed against the crossing and your teleports, as one is on one continent, and taken when it saves a minute. Not when the crossing lands within 600 yards of the route's steps in the next hour (it's on the way), nor when the route has a better use for the stone before it's back (HearthBetterLater). The owner: a flight to Undercity and its zeppelin, then "Hearth to Freewind Post" as soon as Orgrimmar loaded: "why not just tell me to hearth? The stone works across continents". Played to 60: Orc 151.1 -> 150.3 h, Undead 147.4 -> 147.0, Human 141.8 -> 141.5, Night Elf 143.7 -> 143.5 (without the landing rule the Human was 0.8 h slower, hearthing from Darkshore past Menethil Harbor's steps).

## 0.29.97 (2026-12-15): your week on a card

### Changed
- The welcome asks only the route and Mount money (and sharing, with the companion), with the gathering advice under them: dungeon quests are asked in the guide box when the first one comes up (GuideDungeonAsk) and group quests one at a time as you come to them (GuideGroupAsk), as Skip already did. GuideFirstAsk asks the route, then Mount money. The engagement review: about ten choices stood between install and play.
- The first-time tour is two cards: the guide box, then Details with the AH panel, where to report a problem and (without it) the companion. Its words in German, French, Spanish, Russian and Portuguese, and the old cards' words out of Locale.lua.
- A first login no longer opens Details at Today by itself: the welcome, the tour and the first look are the setup, and Details was a fourth window over them. A fresh install's memory after login: 7,036 KB (was 7,300, the limit).
- The way from you is worked out once and followed, not searched again as you walk it (the speed check flagged questing in a camp; the owner: "wouldn't that fix reduce the amount of things happening if they all read from the same source"): the arrow keeps its terrain way while you're within 25 yards of it (Arrow.lua ROUND_ON, was a new search each 50-yard square every 2 seconds); a learned route found to a place serves every square along it, its rest from the point nearest you (Paths.lua ON_ROUTE, was a search per square, the arrow's and the map's alike); the map's leg from you is kept while you're on it and its step's spot moved under 20 yards (Pins.lua WAY_ON, WAY_TARGET); the minimap works out only the leg it draws; the arrow's search goes first in the shared queue (Walk.lua). The arrow's and the box's distance on a way round is what's left of it, shrinking as you walk, where it stood still for 50 yards at a time. Questing in a camp on its own in the test client: 587 ms of work, against 669 with the map's old rule.
- The walks to the nearest mailbox, inn, food and the like search only as far as they can matter: places nearest first, none whose straight line is already longer than the best walk found (a walk is never shorter), and no search past it (Services.lua; each kind searched on to its eighth nearest place, 3,000 yards and more, with the nearest a few hundred yards off), and worked out again after 250 yards or a quarter of the walk (was 100 or 15%); the travel clock's walks leave out flight masters whose straight line is past its cap (Travel.lua). Found by the speed check after the map's searches stopped: the queue they had crowded had held these back. Against 0.29.96 in the speed check: running around 35-42% less work, the levelling characters' totals 18-24% less, a new character's 44%, frames over 1 ms down by half.
- The guide box's tooltips have sections (UI.TipLines: a heading, a label and its value side by side, grey notes, the click last), and its two bottom hovers no longer repeat each other: the level bar's has your level, your goal's mount money (your gold, items to sell, what's needed, what the quests pay, what's short and what closes it) and your pace; the status line's has the gold steps by title (what's in them is on the Gold page), what's here now and your quests. The crowd line shows only when it's busy, and "Items:" and the other definitions are gone.

### Added
- A weekly card (Fun.lua's ns.WeekCheck, WeekShow, WeekSummary): on the first login after the weekly reset (the game's C_DateAndTime.GetSecondsUntilWeeklyReset, else Tuesday 15:00 UTC in the Americas and Wednesday 04:00 UTC in Europe), a framed card with last week on this ruleset's characters: gold earned out in the world (coin and loot), auction house sales, the best session, levels gained, timed gold plans that paid, the rarest Hoard find and new trophies. No name, Copy line, a Print Screen note. It waits for the welcome, What's new, the tour, another card or combat, and an empty week shows nothing. Details > Trophies > Last week's card shows it again; Details > Settings > Fun and friends > Weekly card turns it off. Level-ups are now logged with their time (GoldfangDB.levelsUp, the newest 120).
- Class farms measure your own rate without the companion (Gold.lua's ownRate): this character's minutes in the dungeon (Activity's minute rows, d = 1, the dungeon or one of its wings by name), the coin in them and the loot looted there, from half an hour. The companion's measured runs still come first. The row says "Your measured rate, over N visits, H h".
- The first look (Gold.lua's ns.FirstLook): the setup ends on a card with your gold, what your bags would fetch on the auction house (ns.BagsForAH) against what a vendor pays, and your next mount in gold and hours of play (ns.MountProgress, MountHoursWords). Once a character (GoldfangDB.firstLook), after the tour on your first character and straight after the welcome on the others; it shows with the fun cards off.
- Sells best today (the engagement review's raid-night ritual, measured): the price feed producer (wowgold.pricefeed.lockout) works out from every house's daily medians (feed_daily) which day of the lockout each item sells best on, each against that house's week, the median across 4+ houses, from the lockout raids opened in; an item's day is sent only when 2+ whole lockouts give it 10%+ on average and each 5%+. The feed's "lockout" goes to the companion's plan.lockout and the release's PricesShipped.lua (ns.lockoutShipped); the guide box's Gold tab names what you hold (bags and bank) on its day (Gold.lua's ns.LockoutRow), a click opens the Post tab at the auction house or Details > Market. The first lockout (Dec 8-14) had raid consumables highest 1-3 days after the reset and Dreamfoil the day before it: the review's "the day before" holds for herbs only.
- A card when your measured rate beats what players report (Gold.lua's ns.FarmBeatCheck), once a farm and character, after you leave the dungeon, with a chat line and a line to copy.

### Fixed
- Take all gold (and Take everything) left mails alike behind: five "Auction successful: Golden Rod" at one price were one mail to the run, tried twice, then passed over. Mails alike are now told apart by how many are left after a take, a take is judged only once the inbox has updated (or after 3 seconds), and a mail that won't come out is still passed over after two tries (Mail.lua).
- The map's route line (world map and minimap) ran on past where you leave the map: after a flight, a boat, a teleport or your hearth, and past a step it can't place (another continent), to later steps on this map (with class quests first, Fly to Orgrimmar for The Windwatcher drew a line to the route's Thousand Needles stop for after). It stops there now, so the map shows the guide's steps and no others (Pins.lua's GuideMapPoints).
- Details > Class quests left out your class quests the route plans with a dungeon's run (an objective only inside it: Brutal Armor's Vial of Phlogiston in Razorfen Kraul): they're listed in their place in the chain (after the quest they follow, else by level), marked with the dungeon, and a click opens Details > Dungeons (Guide.lua's ns.GuideClassQuests from the dungeons' steps).
- Details > Class quests listed another race's class quests from its starting zone (a Tauren warrior had The Warrior's Path, the Skyborne's on Zephras Isle): a class quest with no race in the data whose giver is in another race's starting zone is left out, and the route data puts that race on such a class leg (guide.py).
- The guide box's title ran under the gear and Details when it showed the gold box (no guide steps, as on a bank character): it stops at the gear in every layout now. A bank character's title has no mount goal (the account's goal isn't its own).

## 0.29.96 (2026-12-15): did the hour pay?

### Added
- "Did the hour pay?" (Gold.lua's ns.HourStart, HourFinish): Start this plan under the Gold page's plan keeps its figure (the steps that pay by the hour; posting, flips and crafts pay as they sell) and counts coin out in the world, loot at what it sells for and the mailbox's auction sales while it runs. When the time's up, you click Done or you log out (the card then waits for the next login), a card says what the plan said against what you made, with a line to copy, and GoldfangDB.hourRuns keeps the record ("7 of your last 9 plans paid"). A run under 5 minutes isn't counted. The guide box's Gold tab has a row while it runs.
- The level-up line compares the level with your usual (Pace.lua's ns.LevelUsual): the median of your whole levels in the same ten, on all your characters, each scaled by the XP its level takes (Classic's table, as wowgold.advisor's), from 3 of them. Faster, slower or about your usual, and "your quickest pace" with a card and the Better than ever trophy when it beats them all. Pace splits now note whether they were whole levels (begun at a level-up); older ones count but each character's lowest.
- A card that stays until you close it (Fun.lua's ns.FunCard, Close, x or Esc), with Copy line: for Hoard finds of 1 in 1,000 or rarer (641 of the 799), with what they're worth, and for a timed plan's result.
- The daily bounty is a row on the guide box's Gold tab, and under Leveling while it isn't done and there's room (else on the status line's hover). A new bounty kind, Finish a timed gold plan from the Gold page, where the plan has a farm.

## 0.29.95 (2026-12-15): the companion's first five minutes

### Added
- A Done card in the companion window once the first update after setup finishes (companion.done_words): /reload, or start the game again when the addon folder was new to it (finish_setup's fresh_addon), until closed or for 3 days.
- In the game, one chat line the first time the companion's data loads: it's connected, and the time its prices and plan are from (GoldfangDB.companionSeen).
- The companion finds the game on any fixed drive (the usual folders under each) and from Battle.net's own install record (product.db), and its Settings say which account's saved files it reads.
- The vendor price check (wowgold.vendorcheck): the addon writes down each merchant's prices as you open it (GoldfangDB.merchantSeen, a month kept), and the companion compares them with the recipe data's, taking out each visit's discount (reputation 5-20%, Bartering 10%, the one most of its items fit). A price that doesn't fit replaces the data's for everything (analytics.VENDOR_SEEN: flips, crafting plans, costs), and the Flips page lists the last two weeks' changes. Blizzard changed vendor prices without notes on 2026-12-07.

### Changed
- An addon newer than the companion whose plan and prices still go in (a CurseForge beta file with a Stable companion) is a grey note with a Get beta builds button, not a red warning for good (companion.match_note).
- The installer has no Welcome or Tasks page: Start with Windows is asked once, in the companion's setup. Its last page no longer says to log in once; it says the window will tell you what to do.
- "The first time takes up to half an hour" shows only when the route is planned on the PC, not on every hourly run.
- The player guide's setup steps, PRIVACY.md's menu names and the README's companion link are up to date.

### Fixed
- Mail errands (alts.plans) sent another character the mats this character's own plans need now: a character keeps its own next stretch's and crafts' mats, and only the rest is mailed (47 Linen Cloth to an alt's First Aid while this character's Tailoring needed 42).

## 0.29.94 (2026-12-15): what the companion is for

### Added
- The crafting plan's saving (profplan `usual`, ns.ProfSaving): the same climb with every material bought at your realm's prices, each point the recipe whose bought mats cost least, and the products vendored; Professions > Crafting shows the plan's cost against it when it saves 1g and a tenth or more.

### Changed
- Pages only the companion can fill (Market, Flips, Review, Characters, Professions > Crafting, and the AH's Buy, Flip and Snipe tabs) are a page each (ns.NeedsCompanion): what you'd see, why only the companion can work it out, worded as what you get, what works without it, and where to get it.

## 0.29.93 (2026-12-15): gold without the companion

### Added
- The Gold tab without the companion (ns.GoldTabRows): your mount money at its top with its bar (ns.MountGoalHead), how far it is in hours, what in your bags to post, Gather here, the best farm at 60 or with the guide off, a warning when the shipped prices are over 7 days old, and one line on what the companion adds.
- Your own pace (ns.GoldPace): the gold you kept an hour on this character over the last 14 days of sessions, from 2 hours played; the mount row turns it into hours of play.
- A Get the companion button in the welcome, and the companion row under the AH Buy, Flip and Snipe tabs, Professions' "Your climb" row and a Ranked row that can't play without it.
- What's new leaves out lines about companion-only features for players without it (ns.WHATS_NEW_COMPANION).

### Changed
- Item tooltips show the age of the region's shipped prices past 3 days ("region, 12 days ago").
- Today's prices row warns when the shipped prices are over 7 days old, and calls the figures rough past 30.
- The companion's pitch leads with profession climbs, flips and snipes, says what Goldfang uses without it, and links to download.html#companion; "small" is gone.
- Without the companion, the scan's chat line says what the scan did, and a quest's pay says only "Classic data".

### Fixed
- Item tooltips skipped your own AH scan for any item in the shipped price snapshot (Tooltip.lua), so a scan looked as if it did nothing.
- Ranked said "your first match is coming" forever for a player without the companion.

## 0.29.92 (2026-12-15): the Gold tab's goal, and a quicker plan while you shop

### Changed
- The Gold tab shows your goal and its bar at the top of the box; the title bar has only the tabs.
- On the Gold tab in a city or an inn, the gold plan is worked out again 2 s after your money or bags change (PLAN_SHOP), with its own redraw; elsewhere it waits PLAN_SOON as before.

### Fixed
- The Gold tab's goal ran under the gear in the title bar.
- A vendor buy stayed on the Gold tab for 10 s or more with the guide on.

## 0.29.91 (2026-12-15): a crafting plan you can follow, and room in your bags

### Added
- Crafting batches are set: the checklist's batch stays as first shown (crafts, counts, mats) till you've crafted past it, the gold share changes or 7 days pass (GoldfangDB.craftBatch); the next is worked out then.
- The companion's climb keeps the recipes its last plan chose unless another is 20% cheaper a point (profplan STICK, prof_plan_last), and the next batch says when one gave way ("Changed: ... instead of ...").
- Bag steps on the crafting checklist: at 4 free slots or under, "Not needed for the climb: sell it" first and "Put in the bank" for mats only later steps use; buy steps say when they won't fit.

### Changed
- Without the companion, the welcome's sharing choices are one sentence saying sharing needs it, and Start needs no pick.

### Fixed
- The buy list grew after you bought a batch: the share of your gold was worked out again at each look, and mats in your bags cost nothing.

## 0.29.90 (2026-12-14): the Gold tab, gold only

### Changed
- The guide box's Gold tab is gold only: no quest list, drops, questions, "Also here" or "As you go"; "No gold steps right now" when there are none.

### Fixed
- The guide box's rows overlapped when their text wrapped: a reused row was measured at the last one's width.
- The guide box's goal in the title bar ran over Details and the gear; it stops at Details now.

## 0.29.89 (2026-12-14): the right trainer, the real cheapest price, and your crafting mats kept

### Added
- Details > Settings > Money and AH > Keep mats for my professions (on): the Post tab and the sell lists keep every mat your climbs still need to their caps, and what those are made from (ns.CraftKeep); the Post tab lists them under "Kept for <profession>".

### Fixed
- A profession rank's trainer is one who teaches it: Karn Stonehoof's list stops at Journeyman, so Expert Blacksmithing is Saru Steelfury's (classic_prof_rank, import v22; "<profession> <rank>" services in Quests.lua). The trainer line, Train here, the guide's trainer stop and /gf near use them.
- The cheapest other listing counts stacks (an item's buyout is per unit): Golden Rods were posted at 34s 97c over stacks at 27s 50c.
- Only a stretch added to the Buy tab kept its mats off the Post tab.

## 0.29.88 (2026-12-14): the guide box's Leveling and Gold tabs

### Added
- The guide box has two tabs, Leveling and Gold (GoldfangDB.settings.boxTab, kept): Gold is the gold box with the guide on, your goal in its title and your crafting climb's next craft opening its list; a fight shows Leveling.

## 0.29.87 (2026-12-14): your crafting list beside you, the guide box always within reach

### Added
- The skill-up panel beside a profession window lists that profession's whole next stretch (Details > Crafting's checklist), and opens on its own from a guide box row while you're in a city or an inn (ns.ProfClimbRow, ns.ProfCoachOpen).
- The guide box's way back: while it's hidden, the minimap button's click brings it back (its tooltip says so), Details' title bar has a "Guide box" button, and Key Bindings has "Goldfang: show or hide the guide box"; its x and - say what they do.

### Changed
- The AH panel's Buy tab holds only what you added: your crafting climb's mats, and the gold plan's once you click Today's "Buy on the AH" step (ns.PlanBuyOn).
- The speed check measures a failing scene again at three load timings for both versions and compares each one's best (dryrun.run's shift): a moment's work swung by a guide pass with load-time work alone.

### Fixed
- The skill-up panel's text ran out of its box when the next craft's mats took three lines.
- The crafting countdown searched your plans on every spell cast; the climbs' recipes are read once per plan.

## 0.29.86 (2026-12-14): crafting you can follow: countdowns, waiting steps, fewer wasted crafts

### Added
- The crafting step you're on counts down as you craft (the game's cast of the step's recipe, GoldfangDB.crafted at your rank), and says "1 more" past its count.
- A mat the Buy tab skips as over your max (remembered 6 h, or until your scan sees it at your max) makes the steps that need it wait; the checklist says what to gather instead (ns.GatherHint: "mine Tin Veins instead (Thousand Needles)") and the rest are yours meanwhile ("from N" where your skill can't learn it yet).
- When buying a mat beats making it from what you hold (profplan's buyOver), the buy tooltip says why and a "Post your X" step follows; the Post tab lists it.
- Escape closes Details and the Report windows (UISpecialFrames); closed that way, Details stays closed at the next login.

### Changed
- Crafting climbs (wowgold.profplan): a point's profit counts once, not once a craft; each craft costs your time (CRAFT_EFFORT, 3c a level); AH resale counts at 85% (RESALE_SURE) when choosing. The owner's climb from 103: Copper Claymore and Copper Dagger x20 for a point each gone, 64 crafts to 150; from 88, 99 -> 89 crafts and ~0.7g less in mats.

## 0.29.85 (2026-12-14): mailboxes counted right, crafting within your mount money

### Added
- Goldfang's own mailbox record (GoldfangDB.mailbox): each character's mailbox as last opened, plus what's mailed to it since (Goldfang's sends and any other, through the game's SendMail); the companion counts mail from it (analytics.goldfang_mailboxes) over the inventory addon's, whose mail record on this client adds what's sent and never takes out what's collected (the owner's bank: 210 Coarse Stone listed in an empty mailbox).
- Crafting while saving for a mount (Details > Settings > Money and AH): with Mount money on and short, a climb spends a share of your gold at a time (a third by default; a quarter, half or all), and the checklist says so.

### Fixed
- A crafting climb used stock to make more of what you already held spare (the owner at 88: Coarse Grinding Stone x18 at 5% beside "sell 15 Coarse Grinding Stone").

## 0.29.84 (2026-12-14): post from your scan, Mining for riding at 40, less memory

### Added
- The play-through models gathering (GF_GATHER: Skinning, Mining, Herbalism; wowgold.gathersim from the Classic dump: skill needed and gained, node uses, failures, loot at AH prices, fees and tools). Eight races with loot posted: Mining from level 1 has the Alliance riding at 40 (42 without) for ~1.1 h more each to 60; the Horde rides at 40 with or without.
- Riding at 40: without a bank alt, the mount line and the Gold page say to post loot and suggest one (Details > Settings > Bank and alts), as a bank alt turns Mount money's auction house stops into mailbox stops.

### Changed
- The post list: an item a Scan prices saw in the last 15 minutes is ready at its price or held at once, with no search of its own.
- Gathering advice (welcome window, trainer stops): Mining, Skinning, Herbalism in the order they paid gathered along the route, and for the Alliance that Mining from level 1 is what gets riding at 40.
- Crafting climbs: a later step's mats are made first only while yellow or better and for the next stretch; the stock-first rule no longer takes points costing over 3x the best other way; such steps say "keep them" and stay off the sell lists. Recipes whose reference data starts orange at 1 start at their trainer's skill.
- Memory: only your side's and class's part of the quest data is kept after login; node zones and camp elites are read on first use. Fresh install 7,299 -> 7,033 KB.
- The level 40 mount's shortfall says to post loot, not farm (no farm stops before 60 since 0.29.83).

### Fixed
- Vendor flips: Moonglade counted as a level 1 zone (now 48; a druid's teleport from 10), and a bank character was sent across the world (now only vendors where it stands).
- Mail to the bank sent mats your own profession climb uses (the owner's Coarse Stone), and the bank was then told to mail them back.
- A character's "Mail X to Y" errands went by what it held at the companion's last look (the owner's bank, "Mail Coarse Stone x129", had none); now by its bags and bank, and the alts' counts in a climb say how old they are.

## 0.29.83 (2026-12-14): riding sooner from your loot, crafting from what you hold, the way round rocks

### Added
- The play-through prices kill loot worth posting at the auction house (GF_LOOT=ah; wowgold.killtime's loot_ah from the release's price snapshot: tradeable, sells at least once a day, the region's sale price less the cut) and plays Mount money's farm stops (GF_FARM=0 to skip). Eight races, warrior, to 60: 1169.0 -> 1146.5 h with loot posted; riding at 40 (Horde) and 42 (Alliance), was 47 and 48.

### Changed
- Mount money is on unless a character turned it off (not for a bank character); its quests after 60 join the route from level 40 (fresh-install memory).
- Mount money's farm stops: none for the level 40 mount, and for the level 60 one from 60 only; bag items worth posting count toward what's short. Played, the stops had cost 61 h on eight races' time to 60 and bought riding a level sooner at best.
- Got an hour?: the price scan comes with any auction house step (posting, flips, crafts), not only with something to post.
- Crafting plans (wowgold.profplan): the profession you level makes mats from what you hold (Rough Grinding Stone from Rough Stone), every smelt your Mining can do is kept for ore picked up later, and a mat the climb uses that your profession makes is made first, as a step, while it gives skill-ups (two passes; the addon's checklist nets them off its buy list). Stock those recipes use is no longer on the sell list.
- WalkData.lua's runs are written shorter ("~", "^" or "|" by the count's length): 82.6 -> 78.2 KB with the discs in; the fresh install 7,283 -> 7,290 KB.

### Fixed
- The arrow and the map's lines went straight into rocks too small for the walking map's 50-yard cells (2026-12-14, the owner in Thousand Needles at 36.6,46.4 heading for Motega Firemane: the mesa there is one of the game's models, the terrain under it flat). tools/terrain.py now reads the models' solid faces (tools/models.py solid_faces) and puts each rock standing in open ground in WalkData.lua as a disc (3,282 of them); Walk.lua's WalkLineOpen and the way drawn keep 2.5 yards clear of them and go round. On 18,000 random lines across 45 zones, lines through 13+ yards of a model's rock that the map called open: 844 of 1,024 -> 175. The walk's length (travel times, the planner's walk ratios, route timing) is unchanged.
- The owner's Blacksmithing at 36-38: 79 Rough Grinding Stones to buy with 160 Rough Stone held (and the stone on the sell list), Silver Bars to buy with Silver Ore mined after the companion's run, and daggers ahead of the grinding stones the climb needed.

## 0.29.82 (2026-12-14): other languages, every class, the addon on its own

### Added
- Non-English clients (deDE, frFR, esES/esMX, ruRU, ptBR): the guide's own words through ns.T/ns.TF (Locale.lua; machine translations awaiting a native speaker's check; on-screen labels such as Details and Report kept in English), and quest, item, NPC and zone names as the game gives them, learned per language in GoldfangDB.names (bounded). Only the client's language is built; English clients unchanged.
- Mage teleports in the travel clock (Travel.lua): a known teleport to your side's city with a Rune of Teleportation in the bags, weighed as the hearth is and against the boat. Play-through to 60: mages 1.0-5.4 h quicker each.
- A paladin's or warlock's level 40 mount quests come next once they can be taken (GuideOrder.lua MOUNT_QUESTS; wowgold.goldmethods CLASS_MOUNT_QUESTS_40 the twin): rides at 40, not 44; 0.7-3.3 h quicker each.

### Changed
- A route zone over the sea with 1-2 quests open waits while a zone on your side with 8+ open is within the route's next 200 steps (GuideOrder.lua thinFar). Eight races to 60: 1178.3 -> 1170.1 h (the Alliance quicker, the Horde the same); time to 25 the same.
- Without the companion: Today says the region prices came with Goldfang, the Gold page's hour plan explains an empty plan and asks for a scan only with something to post, Where gold pays lists gathering and farms at your level, Plan shows your goal and progress, the tour and welcome promise only what works, and the class quest list is your race's.
- Reputation, the gray quest range and group size on the newer calls (C_Reputation.GetFactionDataByID, UnitQuestTrivialLevelRange, GetNumGroupMembers).

### Fixed
- The trainer line sent the Alliance to the list's first trainer: Today.lua read a global `side` that was never set. Tests now fail on new globals and on lowercase names read as globals.
- The play-through never opened a flight map, so flight masters were never learned after town hand-ins (it over-counted about 9 h on eight races); a flight taken now counts as one seen.

## 0.29.81 (2026-12-13): no deprecated game calls

### Changed
- The old game calls kept as fallbacks behind the newer ones are gone (r/wowaddons' rule 1 audits releases with Ketho's WoW API extension, which flags them even where they never run): GetItemInfo, GetItemCount, GetItemSpell, GetItemIcon and GetItemCooldown (C_Item, C_Container), GetAddOnMetadata and IsAddOnLoaded (C_AddOns), PickupContainerItem (C_Container), GetSpellInfo and GetSpellSubtext (C_Spell), the Classic spellbook (C_SpellBook), IsSpellKnown (IsPlayerSpell), GetMerchantItemInfo (C_MerchantFrame), and the Classic quest log's GetQuestLogTitle, GetQuestLogLeaderBoard, GetQuestLogIndexByID, GetNumQuestLogEntries and quest timers (C_QuestLog). Forever's client has every newer one. tests/test_no_deprecated.py keeps them out.
- GitHub releases carry the companion's signed installer beside the addon's zip (tools/github_release.py; r/wowaddons' rule 2 takes links to GitHub, not goldfang.gg); 0.29.78's was added.

## 0.29.80 (2026-12-13): quest items from mobs at your level, less work after fights

### Fixed
- A quest item many mobs drop sent you to the nearest of them, whatever its level (2026-12-13 in game, the owner's level 29 warrior in the Shimmering Flats: Hardened Shells' Sparkleshell Borers of 32-33 among level 35 basilisks, "they're clearly too high level for me and the mobs in the area are too high", while the Sparkleshell Tortoises of 30-31 up the Flats drop the same shells). Now droppers at your level or under first, then up to 2 over (GuideText.lua's DROP_OVER, the hold's margin), then any (GuideWhere).
- A quest whose items drop from neutral beasts was never held for its mobs' level: the hold's fight level (GuideRoute.lua's fightLevel) passed over every mob marked no faction's enemy, as it does a friendly NPC to speak to. What drops a quest's items counts now, whatever its reaction. The play-through to 60 with both: Orc 151.6 h (+0.5), Human 145.2 h (+1.3). The route planner's twin (wowgold.camps.fight_level) left as it was: the route planned round the new holds was Human +5.5 h.
- Every fight's end worked the guide's steps out again (2026-12-13, the owner's Goldfang Perf: over each fight's last 3 s Goldfang Guide 69 ms and Goldfang 42 ms, the biggest addon share then: a guide pass, then the arrow's walk; "why are we re-planning after every fight?", "it should be fairly rare, only if something goes off plan or changes it"). Every frame in a fight marked a pass for after it, and the fight's end and its loot each asked for one. Now a pass comes when the plan can change: your log's quests, an objective or a quest done (QUEST_LOG_UPDATE's state, logState), an item that starts a quest or one a quest in your log needs first (guideBags), your level, where you are (MOVE_YARDS) and the rest as before. A kill or loot that only moves a count makes the steps' words again from your log and redraws (ns.GuideRetitle), no pass.

## 0.29.79 (2026-12-13): the spellbook read on Forever

### Fixed
- "Learn new spells at your class trainer" with nothing to learn, by every trainer (2026-12-13 in game, the owner's level 29 warrior by Undercity: "I've been to a trainer, and I have no skills to learn"; /gf train had every spell from 18 to 28 due, Execute and Revenge among them). Forever's spellbook is today's game's, read with C_SpellBook (GetNumSpellBookSkillLines, GetSpellBookSkillLineInfo, GetSpellBookItemName); the Classic calls gave nothing, so no spell on the recorded trainer list read as known. The newer calls first now, the Classic ones where they're missing; and a spellbook that can't be read is "can't tell" (ns.TrainBookRead): no spell on the recorded list is due then, and /gf train says so.

## 0.29.78 (2026-12-13): the arrow round a nearby cliff, prices without the companion

### Fixed
- The arrow pointed straight up a cliff at a step on a hilltop 66 yards away while the map's line went round it (2026-12-13 in game, a vial spot in Hillsbrad: "I cant scale this hill, I thought we fixed this?"): under 120 yards the arrow didn't look for a way round (ROUND_MIN). Now, from 15 yards, when the straight line crosses a cliff or ridge (Walk.lua's WalkLineOpen) it follows the same way round as the line; in the open, straight as before.
- In a town, a quest ready to hand in 150-600 yards off waited while the route's next step was over the sea (2026-12-13 in game, Undercity: Elixir of Agony ready at Faranell 245 yards off, sent out to the zeppelin for Orgrimmar, then to the trainer, then back for it: "wtf?"). A next step you can't walk to from here (Walk.lua's YardsBetween: none) counts as leaving, as a hearth or a flight did: hand-ins within LEAVE_NEAR (600) go first. The play-through to 60: the same (Orc 151.1 h, Human 143.9 h).
- The AH panel's post list skipped loot the companion hadn't seen yet (2026-12-13 in game: Recipe: Elixir of Shadow Power, priced in its tooltip, "why aren't these on my post tab?"): it read only the companion's items (Data.lua). An item not there now goes on it as the bags row judges it (Bags.lua's ns.BagsForAH: sells every day on the price file, clearly over a vendor's price, nothing of yours needs it), priced from the price file.

### Added
- Each release carries each region's auction prices as the price feed has them when it's built (PricesShipped.lua, wowgold/pricesnapshot.py: the region sale price and sold a day for the ~7,300 items a region sells 0.3 a day or more). Used only without the companion's own Prices.lua (Core.lua's ns.UseShippedPrices, by GetCurrentRegion: the Americas or Europe), so a player without the companion has prices for their bags, tooltips and "Got an hour?"; their own AH scans come first while two days old or newer (ns.AHWorth).
- "Got an hour?" without the companion: a first step, "Scan prices at the auction house", when your last scan is over two days old or there's none; and a line under the plan on what the companion adds (flips, crafts, your realm's prices every hour) with its link. An empty plan says "Nothing to plan for your level yet", not that the companion's data fills it in.

## 0.29.77 (2026-12-13): one bags row, saying how many slots are left

### Fixed
- The guide box said "Bags full" with slots left (it shows from 4 free), and beside it "Bags: 1 slot free: sell 2 grays at the next vendor": two rows for one thing (2026-12-13 in game). Now one: grays to sell and a slot free, the vendor line ("1 bag slot left: sell 2 grays at the next vendor", from 4 free); no grays, the cheapest stack with the slots left ("1 slot left: Rough Stone x7 · 53c · ..."); none free, "Bags full: ..." on the box whatever else is there. At a vendor the row's sell click stays.
- The vendor line counted a herb or soul bag's free slots as room for loot: it counts general bags only now, as the bags row did (ns.BagsFree).

## 0.29.76 (2026-12-12): the companion's link can be hidden, a trophy's icon

### Added
- "Don't show this again" in the companion's link window (ns.CopyWindow's new extra button): the "Get the Goldfang companion" row becomes one plain line, on all your characters (GoldfangDB.settings.companionPrompt = false); Details > Settings > Help > "Where to get the companion" brings it back (the owner: "is there a way to remove the row for someone that doesn't want it?").
- The companion's "Show notifications" (its window, under Start with Windows, and its tray menu; settings' notifications = false): off, none of its pop-ups (updates, sharing changes, problems); the window still shows them (the owner: "can we also add something to hide notifications from the companion app?").

### Fixed
- The "Better than ever" trophy drew as an empty square (2026-12-12 in game): INV_Misc_Trophy_03 is a later expansion's icon. It's Battle Shout's now; the ranked row's (INV_Misc_Trophy_02), the merchant career's (INV_Misc_Coin_17) and Today's goal-reached row's (Achievement_Quests_Completed_08) are Classic's too, and any icon the game doesn't have is drawn as a coin (UI.Icon, GetFileIDFromPath).
- Settings > Help's tour row said "in four steps" (five without the companion).

## 0.29.75 (2026-12-12): where to get the companion, from the game

### Added
- A "Get the Goldfang companion" row (ns.CompanionRow, AddonOnly.lua) on Today, Plan and each Details page that needs the companion, for a player without it (76 CurseForge downloads, no new companion since launch: the addon named the companion in a dozen places and said where to get it in none a player could click). Its click opens what the companion adds and goldfang.gg/download.html to copy (the game can't open a browser).
- The first-time tour's fifth card, for a player without the companion: what it adds and where the link is.

### Changed
- The copy window grows to fit its note (Report.lua's ns.CopyWindow).
- The play-through has a pace of its own (tools/playthrough.py: ns.XPPerHour from its own clock's last hour; GF_SIM_PACE=0 for none): what goes by your pace (a gray quest's worth) went by the route's. Human 144.2 to 143.9 h, Orc the same.
- Tried and left out: extras, quests off the route offered by their giver when they pay more than your own pace (Elixir of Pain at Tarren Mill). The play-through, at its own pace: Human +4 to +7 h, Orc +1 to +3.5 h, whatever the margin (1.1 to 2 times your pace) or the log's room (15 to 40): each took 18-40 more quests and 50-160k more yards; what a quest pays by its own minutes leaves out the walking and carrying it adds round the route.

## 0.29.74 (2026-12-12): no freeze at login, the arrow where two quests meet

### Fixed
- A freeze at login and /reload (the owner's Goldfang Perf and Details > Speed: PLAYER_LOGIN up to 207 ms, the box's first draw 230): the guide worked the whole route out in the login's frame, 97% of Goldfang's work there. Its first pass now runs a frame at a time (ns.GuideWarm), the Next box saying "Working out your route..." meanwhile; anything asking for the steps outright gets them at once, as before. The speed check's login: -48 to -76% in the login's frame.
- Camp holds (~40% of a first pass) are kept from one session to the next (GoldfangDB.holdKept), for the same quest data and Goldfang version.

- An item many mobs drop was sought at the nearest of them, though another quest of yours needs some of those mobs (2026-12-12 in game, the owner at Tarren Mill with Battle of Hillsbrad's peasants and Souvenirs of Death's skulls, which every human in Hillsbrad drops: the arrow went 785 yards back to a Syndicate Shadow Mage at Durnholde, "couldn't these have been done together?"). Now the mobs another open quest needs win, when they're no more than 1.5 times as far as the nearest (the play-through to 60: with no limit or 3 times, the Human +1.5 h; 1.5 times, the same as without).

### Changed
- A guide pass on its way is finished before the next begins (each 60 yards on the move and each of the guide's events began one afresh, the last one's work thrown away).
- The speed check's login takes the login's next frames, till the guide's first pass is done (wowgold/dryrun.py), every version alike.
- Tried and left out: the guide's pass at 2.5 ms a frame (not 4): worst frames -37%, but +23 to +35% work running around.

## 0.29.73 (2026-12-12): the arrow moves on from an empty spot, less searching after fights

### Fixed
- The arrow stayed at the nearer of a named mob's few spots when he was at another (2026-12-12 in game, the owner in Durnholde Keep at Jailor Eston's nearer spot of two, the jailor at the other: "telling me to go here but the jailor isnt here?"). A mob whose spots make no group is sent to the nearest spot not set aside, watched as a group is: 15 seconds there with it not in view and that spot's set aside for 5 minutes, the arrow on to the next (ns.SpawnSpot, where.spot).
- Walking searches after every fight (2026-12-12, the owner's Goldfang Perf in Hillsbrad: "Walking routes" ~120 slices of searching each fight's end, 119 of Goldfang's 135 ms). The nearest services' and the travel clock's walks were kept by the 100-yard square you were in and for 30 seconds, so a step over a square's edge, or the next fight, searched again; now kept while you're within 100 yards of where they were worked out: the services' for 5 minutes (or within 15% of the walk, a far one), the travel clock's for 30 seconds, from up to 4 starts a place (it asks from you, a dock and a flight master in one pass).

## 0.29.72 (2026-12-12): no detours round caves, gray quests as the game shows them

### Fixed
- The arrow and the map's line went round camps in caves under the ground as if they stood on the hill above (2026-12-12 in game, the owner at 28 in Hillsbrad, the way to Farmer Ray swinging north round "a level 31-32 camp", the Ferocious Yetis, all 17 spawns 44-123 yards under the hill: "the quest was just straight forwards, there's no reason to go in the cave"). tools/terrain.py underground reads Classic's spawn heights against the game's ground: 203 mobs with 3 in 4 or more of their spawns 10 yards or more under it (caves, mines, crypts) make underground camps (wowgold/underground_data.py; the camps' e field 2, 3 with elite), gone round only while you're inside. The guide's holds still count them; the planner walks over them too.
- A quest gray in the game was taken for a green one (2026-12-12 in game, the owner at 28 on Elixir of Suffering, level 22 by the data: "the quest was grey for me"; the guide's formula had 21 the highest gray). Gray is the game's own line (ns.QuestGreyLevel: UnitQuestTrivialLevelRange, else GetQuestGreenRange, else the formula), and a quest in your log goes by the level your log shows (ns.QuestLogLevel).
- A gray quest's objectives were kept whenever you were within 150 yards of them, however long they'd take (the owner 81 yards from Elixir of Suffering's camp, ~17 minutes for 144 XP: "got me killing grey mobs"). Right here counts only when what's left takes 2 minutes or less (ns.GuideLowQuick, by your log's counts).
- Quests whose XP the game cuts (6 or more levels under you) are judged as gray ones are: taken, and their objectives kept, while what they pay beats your pace. What a quest pays counts the quests after it in its chain (up to 3) and the kills that still give XP (ns.GuideKillXP), not its own hand-in alone: Elixir of Suffering's 180 XP with its follow-up's 1,750. The play-through to 60: Orc 154.2 -> 151.1 h, Human 144.1 -> 144.2.

## 0.29.71 (2026-12-12): the map, the box and the arrow agree; no training when there's nothing to learn

### Fixed
- The map's line from you ran to the first step on the map you were viewing, a later one, when the step you were on was off it (2026-12-12 in game, the owner in north Silverpine, Krusk at Tarren Mill the step, a line to the Sepulcher: "the map doesn't align with what the guide is telling me"). The line from you goes only to the step you're on: off the map but near, out over its edge the arrow's way, with no mark past the edge; far off, no line from you, the later steps' legs alone. The minimap's the same.
- "Learn new spells at your class trainer" with nothing to learn (2026-12-12 in game, the owner at 28 in Brill, the trainer with nothing till 30). A spell on the recorded trainer list read as unknown from the spellbook (a passive it doesn't list by that name); what's due that the trainer's window doesn't offer you is now passed over, by name and rank as well as by id, until the trainer offers it again. And a step the trainer put off (nothing to learn) doesn't come back near a trainer; that's for your own Skip.
- The guide box's place line gave the straight-line yards and time while the arrow gave its walk the way round (2026-12-12 in game, the owner at Shadowfang Keep: "728 yd · ~1 min 40 s" in the box, "1,000 yd · ~2 min 20 s the way around" on the arrow: "Is this right?"). The box takes the arrow's walk when the arrow goes a way round (ns.ArrowWalkYards), rounded as the arrow rounds.

## 0.29.70 (2026-12-12): less stutter after fights, routes that don't climb cliffs

### Fixed
- Stutter as a fight ends (the owner: "it's more when I init a fight or end a fight"; Goldfang Perf in game: Goldfang and the guide 221 ms of the addons' 373 ms in the 3 s after a fight, in single frames of 8-18 ms). The guide's pass waits for the moment after a fight (ns.Settling: 1 s after combat ends, and while the loot window's open), then one pass with the loot in.
- The guide box's redraw after a pass is three frames: the gold plan, bags row and restock line worked out first (ns.TrackerPrep), then the box and the arrow, then the item buttons, map pins, party and window. The box's own timed redraw works the bags row and restock line out a frame ahead too. On the owner's saved character over 10 kills: the worst frame after a kill 1,176k -> ~800k instructions, the box's redraws 15.6M -> 7.9M.
- Walking routes crossed ridges and cliff lines the game doesn't let you over (Ashenvale by Maestra's Post, Dun Morogh over the mountains into the Wetlands, Durotar's northern hills into Azshara): a cliff line's one-quad gaps at 50 degrees or steeper are closed; bridges are found on the ground as it is; ground along the ways players have walked stays open (Stonetalon's mountain road). The guide's leveling time on paper is ~2% longer for it, the shortcuts it took not being walkable.

- Training due came after a long trip out when the trainer was farther than the dock (2026-12-12, the owner at 28 in Orgrimmar: "guide sent me to a city but didn't say to train?", the zeppelin to Undercity first, the trainer ~600 yards off as the step after it, the map's line to the trainer). Before a flight, a boat or zeppelin or the hearth, training at a trainer within 1,000 yards goes first (GuideTrain.lua TRAIN_LEAVE).
- An item that starts a quest off the route was never a step (2026-12-11, the owner with the Befouled Water Globe from Tideress, a rare: "Why isn't this quest included"). One with nothing to do but hand it in, its NPC on the map you're on, is started too; its hand-in comes with that map's steps.
- A redraw due from a pass that ended before your quests changed is left to the next pass (once in a row): drawn, it worked a new log out cold in one frame.
- Walking searches for the nearest services and the travel clock asked within 75 yards and 30 seconds of the last one start from its spot (ns.WalkOrigin), so they share one kept search: with the box's redraw over three frames they were asked a cell apart, each a fresh search, and the speed check's camp did 40% more walking-search work. The box's timed redraw, when it waits for the guide, then just draws (not its three frames again).

### Changed
- Goldfang keeps each timed handler's running total (GoldfangSpeedTotals) for a developer's profiling addon.

## 0.29.69 (2026-12-11): one place for each thing, and clicks that open the right page

### Fixed
- Today's goal tile and goal row opened Where gold pays; they open Plan, where the goal has been since 0.29.67.
- Plan's quest table swapped the page for one quest's detail when clicked; Plan now has a line that opens Quest search, and one for the next crafting step.
- The raid step on Today opens Market's Raids tab (it opened whichever tab you used last). Click hints and two tooltips name today's pages (Details > Professions > Crafting, Details > Where gold pays, Details > Quest search).

### Changed
- The goal reads the same everywhere (guide box, Today, Plan, Gold): your gold of the target, counting what you've made since logging in, with the items you'd sell beside it (ns.GoalNow). Today and Plan showed gold and items as one figure from your last logout.
- The gold plan is on the Gold page: today's steps (Today has a line that opens it), the session plan, then "Best ways to make gold now" (was on Market).
- Gathering and farms are on Where gold pays: "Gathering that pays now", "Farms for your class" and "Worth gathering here" (were on Gold) and "Best gold for your time" (was on Market). Gold has a line that opens it.
- Where gold pays: "Your route" is "Zones by gold per level" and is left out while the guide is on; "Your zones" is "How busy your zones are", without the gold an hour (Review's "Which spot pays best" has it).
- Market: "Your items on the move" is on the Movers tab; the alts' mail for your crafts is on Professions > Crafting.
- Review: the Advice scorecard keeps its verdict for each kind of flip and opens Flips for the numbers; Gold's "Your sales" is AH sales only; Review's Gold section keeps the chart and links to Characters instead of listing each character's gold.
- Trophies has today's bounty and how you compare (were on Gold).
- The next profession trainer is on Professions' first tab only (it was on the Crafting tab too). The guide box's hover doesn't repeat its own dungeon, event and trainer rows.

## 0.29.68 (2026-12-11): fewer pages that say the same thing

### Changed
- Professions and Crafting are one page, Professions, with tabs: Your professions, Crafting, and Notes and margins (both showed your rank and the next trainer). Links, tips and /gf crafting open its Crafting tab.
- "Did it pay?" in one place: the resale results are on Flips ("Did your flips pay?"), no longer on Review's Advice too; Gold's is "Your sales".
- One name each: Gold's "Gathering that pays now", Review's "Gathering sessions", Market's "Your items on the move" (Characters keeps "What you hold").
- The Guide page shows the next three class steps and links to Class quests for the rest.
- Memory: the sessions, quest turn-ins and deposits the companion has copied go once a week old, as the logs do since 0.29.67 (~650 KB on the owner's account; the AH outcomes keep two months for two trophies, purchases two weeks for resale); a map's walked squares are packed again at logout only when you walked on it (0.29.67 packed every map read: 0.6 -> 3.5 ms at logout).
- The fresh install's memory budget is 7,300 KB (was 7,100).

## 0.29.67 (2026-12-11): lighter on memory, quests that need a crafted item, Plan and Where gold pays apart

### Added
- The guide asks once about a quest that needs an item only a profession makes (or the AH sells), also one step down a chain: Warsong Supplies needs Pixel's saw blades, which she gives for a Deadly Blunderbuss. Yes keeps it, no leaves it out; not asked when you hold the item, or for a profession's own quests (wowgold.questdb._crafted_needs: nothing drops, holds or sells it, not a quest item; 216 quests).

### Changed
- Plan is your goal and the way there (its tiles, what it's made of, the route, the best quests here, your next craft); Where gold pays is what each way of playing pays an hour (the best as tiles, your rates, questing by gold, mob farms). They showed the same.
- Memory: the logs the companion has copied (gathering, minutes, loot) go once a week old, and the scans it has but the newest (Data.lua's copied; ~1.4 MB on the owner's account); each map's walked squares are saved packed and unpacked only for the map you're on (~0.8 MB); the Hoard finds an item without unpacking every set (~240 KB); the Details tables and grids share one pool of rows and cells. What's new keeps the newest eight versions.

## 0.29.66 (2026-12-10): every Details page in the shape that fits it

### Changed
- Today: your gold, this session and your goal as tiles with the goal's bar, the guide's step as the page's one card, and each other character as one line (what it has to do) that opens Characters. 35 rows on the owner's account became 13.
- Characters: each character's professions as tiles; what you hold and your most valuable goods as tables.
- Flips: the results as tiles and a table; AH, hold and vendor flips as tables (item, buy, resells or where, a day, profit), sortable, the item's tooltip on hover.
- Quest search: each list a table (level, quest, from or where, XP, gold, on the route), sortable; a click opens the quest as before.
- Market: tabs (Now, Raids, Movers). Its flags split: training is each character's errand on Characters, the crafting notes (newly profitable, worth learning, don't smelt) a table on Crafting, rises and dips in what you hold stay under What you hold.
- Crafting: the crafting notes and the crafting margins (from Review) are here.
- Where gold pays: tiles and a bar for the goal, the route and your rates as tables, and an empty state that says what fills it, with a click to set your goal.
- Plan: the goal's tiles and bar first, and the five best quests here as a table.
- The Hoard: tiles (found, sets complete), and an open set as its bar and a grid of its items, lit once found, the item's tooltip on hover.
- What's new keeps the newest 12 versions' lines (the window shows nine; the rest is the changelog): a fresh install was 15 KB over its memory budget with the new pages.

## 0.29.65 (2026-12-10): Review and Trophies in new shapes

### Added
- Page shapes in the Details list (UI.lua, docs/ui-review-plan.md step 1): stat tiles with a line on what the page is for, sub-tabs, a table (columns, a header click sorts), a grid of icons (lit once you have it) and a progress bar.

### Changed
- Review: the week's gold, the best spot and what it paid as tiles at the top; its parts as tabs (Week, Selling, Ledger, Sessions, Advice), one at a time, the last one kept. It was 133 rows in one scroll.
- Trophies: tiles (trophies earned, career rank, Hoard finds), the career's bar to its next rank, personal bests as tiles, and the trophies as a grid of icons, lit once earned (hover for what it takes and when).
- Settings > Money and AH > Worth keeping says what it's for: Goldfang flags valuable loot in chat so you don't sell it to a vendor by accident.

## 0.29.64 (2026-12-10): Details and Settings regrouped, ways in to Details

### Added
- The guide box has a Gold button beside Details, opening the Gold page.
- Tips: once a session, a minute after login, a line in the guide box about a page of Details you haven't opened yet (Gold, Guide, Review, Trophies, Market, Hoard, Crafting, Goal); click opens it, right-click hides it, opening the page anywhere puts it away; at most 10 sessions; Settings > Help > Tips turns them off (Details.lua's ns.TipRow).
- Clicking the guide box's level and mount money bars opens the Gold page (your mount money), or the Guide page without it.

### Changed
- Details: the sidebar in groups under small gold headings (Gold, Leveling, You, Settings) instead of one list of 18; Route is now "Where gold pays" and Quests "Quest search". The Leveling group hides without Goldfang Guide.
- Settings: a Fun and friends page (daily bounty, trophy cards, gold race, party title, guild goals, leaderboard) out of Money and AH; Mount money and Gold at 60 on the Goal page; Money and AH in Money, Panels and Chat lines; Display in Guide box and Map. Every setting's description in whole sentences.
- Both tocs carry the Wago ID (X-Wago-ID) for the Wago app.

## 0.29.63 (2026-12-10): flight paths you have, ranked days past midnight

### Fixed
- The guide no longer asks you to get a flight path you most likely have: until Goldfang has seen one of your flight maps, a flight master you've finished a quest beside (given or handed in within 200 yards, Quests.lua's fpq) isn't asked for. Flights are still only planned on flight paths you've shown you have. (A first login at level 30 by Michael Garrett in Undercity was told to get his.)
- Ranked days: a session going past midnight UTC lost what it looted after midnight (counted on neither day); each character's loot now goes with the day its session started (share.day_stats).

## 0.29.62 (2026-12-10): the Hoard, guild goals

### Added
- The Hoard (docs/fun-design.md): a book of 799 treasures in 12 sets, from the Classic loot tables (tools/make_hoard.py -> HoardData.lua): world drops (blue and purple, bind when worn, weapons and armor, dropped by 20 or more creatures) by level band 10-19 to 50-60, and recipes mobs drop, by profession (Cooking, First Aid and Fishing together). Looting one collects it with a card; Details > Hoard shows each set, what's found and the odds of the rest. The loot log's earlier finds are collected quietly at first, 100 rows a frame while you stand still out of a fight (as the merchant career's history).
- Guild goals: one goal a week for your guild, the same in every member's game (from the week and the guild's name): earn gold out in the world, gather, or sell auctions, sized by how many members have Goldfang. Each member's part goes over the guild's addon messages ("W1|week|kind|amount"); a row on Details > Trophies, and a chat line when it's done. Settings > Money and AH > Guild goals turns it off both ways.
- Trophies: Treasure hunter (a treasure for the Hoard), Hoarder (a set done), All together (a weekly guild goal done).
- The Hoard's first finds: the companion adds each leaderboard character's new Hoard finds (from 2026-12-11) to its hourly leaderboard post; the server keeps each character's first of each item and serves the region's newest first finds (GET /v1/hoard). goldfang.gg's First finds part waits till the Hoard has players.
- PRIVACY.md: guild goals and the party title.
- Which spot pays best (the owner: "Do the store page and which spot pays best"): Details > Review lists each place you've played out in the world over the last 30 days (a zone, or a dungeon by name) and how you played it there, best gold an hour first, with the gold in hand (coin, quest rewards, loot a vendor pays most for) and the loot still to sell on the AH (at today's price after the cut); half an hour there or more, the best 8 (wowgold.review.spots, activity.item_sources). The review's parts share one reading of the minutes (the owner's data: ~4 s for the week and the spots, not ~7).

### Fixed
- The tour's wording (a player: the Details card "is weird"; the owner: "sometimes it's too short and snappy and it's not getting the point across"): the four cards in whole sentences that say what each thing is for ("got an hour" read as a typo, and it named Today), and the card grows to fit its text (it was 110 px whatever it held).
- The Hoard's book packed one string a set, unpacked the first time it's used (799 small tables at load put a fresh install at 7,101 KB, over its 7,100 KB budget; now 6,980 KB).

## 0.29.61 (2026-12-10): merchant career, titles to the party

### Added
- Merchant career (docs/fun-design.md): your account's lifetime rank from what it has earned out in the world (coin, and loot at what it sells for) and on the AH (each sale's money), never reset: Peddler, Hawker (100g), Trader (400g), Merchant (1,500g), Broker (4,000g), Magnate (10,000g), Trade Prince (25,000g). Details > Trophies shows it with how far to the next; a card when you go up. The first look counts the saved sessions, loot log and sales (GoldfangDB.career), quietly; after that each session's earnings and each sale count once. The loot log's part is counted 100 rows a frame while you stand still out of a fight (the speed check on the first build: Details > Trophies ~0.2 -> 10 ms the first time it opened; sliced, it still added to a walk); the dry run has no movement speed, so it never runs there.
- Your title to the party (the owner: shown to party members with Goldfang, opt-out): "T1|<title>|<ranked tier>" over the party's addon messages when the party changes or you go up, and a "Goldfang: Broker · Mithril II" line on a party member's tooltip. Only Goldfang's own titles and a tier-and-division shape are shown from another player. Settings > Money and AH > Show my title to the party turns it off both ways.

### Fixed
- A test still expected the raids ahead (Forever's opened 2026-12-09).

## 0.29.60 (2026-12-09): ranked seasons

### Added
- Ranked seasons (the owner: "ranks on goldfang.gg for the leaderboard like league of legends"; docs/fun-design.md, server/ranked.py). Each day (UTC) a leaderboard character plays half an hour or more out in the world is a match: its gold an hour (as How you compare counts it) against that day's players in its level band, one character an install, the band's plausibility cap and established installs only. The top half wins 18 to 32 Fang Points, the bottom half loses 14 to 24; 100 points a division, four divisions a tier: Copper, Bronze, Iron, Silver, Gold, Mithril, Thorium, Arcanite, and the best 25 of a region from Arcanite up are Goldfang. The first 5 matches of a season place you; Mithril and up lose 25 a day after 14 days without a match. A day settles 12 hours after it ends; fewer than 5 players in a band's day is no match. Seasons are three months; a preseason runs from 2026-12-10 until Season 1.
- The companion sends each leaderboard character's days (today and the 7 before: gold and hours out in the world, the level played) with its hourly leaderboard post, and keeps the server's answer: the game shows your rank on Details > Trophies, says each match's points at login, and a card when you're placed or go up a division.
- goldfang.gg's leaderboard page has a Ranked part (the season, the tier spread, the ladder); GET /v1/ranked.

## 0.29.59 (2026-12-09): personal bests, a line each level, more trophies, Share my week

### Added
- Personal bests (the owner: "yes do all of it", more for the fun side): your biggest sale (one auction's money), biggest jackpot, best session (coin and loot out in the world) and best gold an hour (from 30 minutes into a session), on all your characters. Beating one says so in chat and on a card, once a session a kind; the first of each, and the sales you'd had before, are noted quietly. Shown above the trophies on Details > Trophies (GoldfangDB.bests).
- A chat line at each level up: how long the level took (logged-in time, Pace.lua's split), what it paid out in the world (coin, and loot at what it sells for) and how often you died; only for a level Goldfang saw from its start (GoldfangDB.levelLog). Money from the hand-in that levels you counts for the level it finished.
- Eight trophies: On the road (10), Halfway there (30), Sixty, Not a scratch (a level from 20 on without dying), Paid to level (10g out in the world in one level), Journeyman and Artisan (150 and 300 in a profession), Better than ever (beat a personal best). Ones you'd already earned are caught up quietly with one line, as the first check was (GoldfangDB.trophyIds).
- Share my week on Details > Trophies: the week's line to copy, which was only /gf brag.

## 0.29.58 (2026-12-09): less per frame questing

### Fixed
- Less work a frame (the owner on 0.29.57, "feeling a little lagg"; Details > Speed: "Guide pass: ... to travel: start" 37.6 ms, "Map pins" 34.8 ms): the nearest flight master you haven't learned kept till you've gone 50 yd, learned one or 10 s have passed (each look asked of every flight master whether you know it, each of those going through them all again and the game's taxi and map calls); the travel planning pauses after the next step's place and after that look; whether you're in an instance kept till you zone (asked every frame by the guide's tick, the pins and the arrow); the minimap's pins and route line drawn again once a second while you stand still facing one way (five times a second before; compared by a counter of the pins' builds, not the list itself, which kept a rebuilt one alive: the speed check's memory after a session, 21.6 -> 19.6 MB). The dry run on the owner's saved state: questing in a camp 18.9 M -> 17.1 M instructions.

## 0.29.57 (2026-12-09): routes through Talondeep Path, no walls walked through, dungeon-only givers wait for the run

### Fixed
- The walking map finds tunnels (tools/terrain.py TUNNELS): model floors under the ground, a span of them under ground you can't walk with each end on the ground, joined as bridges are (the same savings and landing rules). The Talondeep Path among them: Sun Rock to Ashenvale 6,041 -> 2,919 yd (the owner: the line round by the Barrens, "thats not a path").
- Walls the terrain hasn't got (WALLS): Mor'shan Rampart west of its gate (the way into Ashenvale drawn through it into Silverwing Grove), and the southern Barrens' escarpment between Northwatch's coast and the high ground the road runs on (the owner: "this also isnt a route"; their walked steps go inland by the north). Calibration ways for each; the cells still walk 99.1% of the owner's walked steps on Kalimdor. The play-through to 60: Orc 147.1 -> 147.5 h (the false shortcuts gone), Human unchanged.
- A quest whose giver or hand-in is only inside a dungeon is that dungeon's (ns.DungeonOfQuest), taken with its run: an escort has no objectives to place, so Willix the Importer was a solo step at 26, "inside Razorfen Kraul" (the owner: "am I meant to be in the dungeon?"). About 40 quests a side: Deathstalkers in Shadowfang, the Platinum Discs, the Sunken Temple's chain, Blackrock Depths' and Spire's, the Dire Maul books. The play-through to 60 had them as solo steps: Orc 147.5 -> 150.1 h, Human 139.7 -> 140.1 h (902 and 1,001 quests handed in, 5 and 3 fewer).

### Added
- The CurseForge project's id in both tocs (X-Curse-Project-ID), for addon managers.

## 0.29.56 (2026-12-09): click a mail row to do that one, smoother questing, mount money says what's gold

### Changed
- Mount money leads with your gold (the owner: "why is this saying I have 40g", 10g of it in coin): the Next box's figure is your gold, the bar shows the items you'd sell as a shade of their own between your gold and what's to come, and the hover and Details > Gold say "10g gold + 34g in items to sell". What's short still counts the items.
- What your profession climbs will use isn't mount money (profplan's "uses", advisor.net_worth's reserved): that much of what your characters hold is left out, its worth said on the hover ("Not counted: ~6g of materials your profession climbs will use": the owner's 308 Copper Ore for smelting).

### Fixed
- The Next box's redraw lighter again (the owner on 0.29.54, "seeing stutters still": "Guide box" 141 times over 5 ms in 25 min, ~8 ms each, questing in Stonetalon): the session's grind read only from the loot added since (ns.SessionGrind decoded every row of the session each redraw); "train here" looked for again only once a trainer could be in reach (each profession with a rank due searched every trainer every 2 s; now not till you've walked as far as the nearest was past 60 yd, 30 s at most); the nodes worth gathering here kept for the zone, your skill and the prices (60 s at most); a character's ruleset kept for the moment (every saved character looked through for each mail, alt and bank line). The dry run on the owner's saved state: the box's redraws 16.9 M -> 14.2 M instructions, the worst frame 1.54 M -> 1.31 M.
- The guide's travel planning (flights, the hearth, the inn, items that start quests) stops for the frame between its parts when its share is spent: "Guide pass: hand-ins and quests near to travel" was up to 20 ms in one go.

### Added
- The mail panel's rows: a click does that row's mail, whatever's above it (ns.MailClick(pick); the owner: the gold and the AH items to send sat under mail to collect, with no bag space or saving it for near a bank). One mailbox action a click, the big button's checks (the same mail, never COD, your bags as they were); a row no longer on the list or not doable does nothing and the list is worked out again.

## 0.29.55 (2026-12-09): only dips that bounce are held, the Post tab shows what's held

### Fixed
- Only the dips that bounce are held off the AH (opportunities.dips; the owner: Sanguine Handwraps and four more held a day, "why are these not being suggested to be posted, when there's clearly profit?"). Backtested over 17 days of hourly snapshots, 44,181 dips: the next day's median was +0.0% for all of them, -1.0% for items selling under 1 a day and -5.0% where the price was already back at its 7-day median (a spike wearing off, as the Handwraps': 46% down in 2 days, 10% in 7, 3.9 sold a day). Now a dip also needs 5+ sold a day region-wide and 10%+ down over the week: +14.2% the next day (59% up 5%+; n 4,011). The tooltip's "hold a day", the raid prep and the alerts go by the same dips.
- A dip's hold only for a stack worth 1g or more (ns.DIP_HOLD_VALUE): under that the bounce is a few silver, not worth a second trip.
- The AH panel's Post tab lists what it holds back: "Held a day for the bounce" (how far it dipped, how long the hold has left; a click posts it anyway, ns.DipRelease) and "Kept for raid week". With nothing else to post it says so ("Nothing to post now: what's held is below"), not "Nothing left to do here".

## 0.29.54 (2026-12-09): less work in fights and raids

### Changed
- In a fight, or in a raid, a battleground or an arena (ns.InBigInstance), the Next box is drawn lighter (Tracker's keptRow): the step and its counts as they come; the restock, training, gathering, profession-drop, dungeon/event and drop-a-quest rows kept from the last full redraw; the gold plan not worked out. Drawn in full once the fight's over. A fight's redraw was ~5 ms on the owner's saved state (26, Stonetalon), two thirds of it in those rows.
- Map pin rebuilds and walking-route searches wait out a fight (the owner's Details > Speed: "Map pins" 35 ms and "Walking routes" 16 ms mid-fight); the pins also wait inside an instance, rebuilt as you leave.
- In a raid, a battleground or an arena the guide works nothing out (no quests to route there): once you're out, it does. Dungeons as before (their quests are worked out as they change).
- The crowd sampling (mobs and players near, every 10 s) stops in any instance: a raid's nameplates were looked through, and each sample redrew the Next box.

## 0.29.53 (2026-12-08): lighter guide box, deaths count, patrols aren't camps

### Fixed
- The Next box's redraw about a third lighter on a full log (the owner's Details > Speed at 26 in Stonetalon: "Guide box" 147 ms, "still feeling laggy"): the nearest merchant and repairer looked for only when there's something to sell or mend; each kind's nearest 16 places kept as you move, all looked through again only once one not kept could be nearer (ns.NearestService: the same nearest); your auction outcomes counted by item once per change (ns.SellStats looked through all of them for each item); the gold plan worked out again for money and bag changes at most every 10 s (it was after each loot); the dungeon advice kept till you level, take, drop or hand in a quest (30 s at most); your faction kept for the moment (~10 asks a frame). The dry run on the owner's saved state: worst frame 2.1 M -> 1.4 M instructions, the box's redraws 22.4 M -> 15.1 M.
- A Forever mob's path isn't a camp (camps.PATROL_MIN, PATROL_STEP): 20 or more spots each about 1% or less from the next are where one mob roams. Primordial Anomaly's 52 spots along the Charred Vale had made "Elite camp, level 25" under every harpy and the Gaea Dirt Mound there. 420 of Forever's 1,973 groups; Classic's own camps untouched. The play-through to 60, the same capture: Orc 147.1 -> 145.7 h, Human 139.7 -> 139.0 h (fewer false holds and ways round).
- US spelling in two companion lines players see: the raid prep's "Leveling mats" and a node plan's "passed while leveling".

### Added
- Deaths count: when you die, the mobs on you are noted (your target, else the step's mobs in view; PLAYER_DEAD, Danger.lua's DeathNote, per character). Two deaths to one kind of mob near your level hold its quests like a camp over you, till you're two levels past the last one: "Elemental War: come back at level 27 (you died to Burning Destroyer 2 times)". A zone with nothing else left doesn't release them (the owner, dead twice to Burning Destroyers, 26-27 and not elite, at 25: "they're too strong for my level").

## 0.29.52 (2026-12-08): smoother, summoned targets, gray quests by your pace

### Fixed
- Stutters (the owner's Details > Speed: "Guide: UPDATE_INVENTORY_DURABILITY" 155 ms on average, up to 225): with nothing worked out and nothing on show, a redo worked the whole route out in that frame; the first durability event after login only notes your gear now (the first pass sees it), and in a fight or on a flight it waits for a pass after it, as any event's does.
- A target an object summons is a step to use the object: "Use the Resonite Cask: Goggeroc appears", the arrow at the cask (the owner at Earthen Arise: "needed to click the stone and spawn goggeroc"). From the Classic data's scripts (questnotes.summon_objects, classic_summon, classicdb VERSION 21: 25 such mobs), shipped as the quest's 28th field with the objects' spawns.
- The arrow said "It's outside: head out the door" 5 yards from Goggeroc's spot in a cave: a spot you've walked indoors yourself (Paths.lua's indoor squares) counts as inside.
- The world map's route lines sat at frame level 1990, under a layer a restyled map (another addon's) puts between: the step's number showed, no line (the owner: "no lines"). Now 2019, just under the step marks.
- Bags full: the guide box's bags row ("Bags full: <the cheapest> · Shift-click deletes") stays on the box when no slot is free; it was in the hover list under As you go and Hand in (the owner, a grey he couldn't loot: "inventory full and no option to drop cheapest").

### Changed
- A gray quest from your log is kept while its hand-in's XP an hour beats your own pace (the XP per hour bar; the route's at your level until there is one), not a fixed 7 levels under you (GuideLowWorth, GuideLowPays). A step whose mobs give you no XP says why it's still on: "its mobs give no XP; the hand-in pays 1.2k XP (~8.7k an hour, your pace 5.9k)" (the owner at 25 on Blood Feeders, level 16 mobs: "why am I doing quests with mobs that give no exp?"). One copy of the game's XP cut (ns.QuestXPCut) and the route's pace (ns.RoutePace).

### Added
- Details > Speed names a guide pass's stretch that overran (more than 8 ms between two of its pause points, the game's own clock): "Guide pass: travel to the town visit" and the like, for the "Every frame: Guide #1" frames (~8 ms in 1,611 frames for a 4 ms share), which the speed check's count of Lua work doesn't show.

## 0.29.51 (2026-12-08): the zone you're on, by where you are

### Changed
- The zone you're working on stays yours over its border (GuideChooseZone: lastZone, GuideZoneStick): handing in Protect Kaya a step into the Barrens, the guide went to Heart of Isha Awak 3,400 yards off over Stonetalon's Resonite Crystals 1,171 yards off (the owner: "my next quest should be decided by where I am in the world not where I am in the zone"). It stays while its next step is within 1,500 yards and the map you're on has none under 60% of that distance; "still on <zone>: its next steps are nearer than this zone's". Measured on the play-through to 60: Orc and Human 144.5 h, as before (with no 1,500-yard limit it pulled you back to a zone's steps left for a later visit: +1.0 h and +2.5 h).

## 0.29.50 (2026-12-08): two reviews' fixes

### Fixed
- Dungeon entries: Scarlet Monastery's wings each count as an entry (one id, 189, four instances: SHARED with wings, as Dire Maul); "next free" with more than 5 counted is the entry that brings you under the limit (freeing), not the oldest; a reset message in another language matches Dire Maul by the instance's own name (c.l.n); the pickpocket lap's entries left found by instance id (db.instIds), any language.
- Pickpocketing: "your own laps" counts only solo minutes in Blackrock Depths since the lap was first offered (db.ppSince), not questing there before 58 or group runs; the "Pick Pocket first" hint's 90 s start when the guide box shows it (ns.PickpocketPlaced), not while it waits in the hover list; the hour plan gives the lap at most 16 min per entry left, the next best way the rest.
- Paladin/Warlock mount money under 60 said "the Warhorse quest's gold and materials": now "class training only"; the "Charger at 60"/"Dreadsteed at 60" goal's cost kept current (advisor.class_goal matched only names with "mount"); materials without a price are counted and said (classQuestUnpriced, Settings).
- Group size inside a dungeon: you found by your raid unit or "Name-Realm" in the roster; in a raid the fallback counts raid units, not party1-4.
- Companion: gather_nodes cached by database file and its node rows, not the connection (held up to 4 sqlite files open); a dungeon run's rested share at most half (a turn-in in minutes without rested XP sent it past 1); with_class_training guards a target of 0.
- A rogue 58+ saw the BRD lap twice in Details > Gold (its own section and the class farm row).
- The week's earnings (How you compare, the leaderboards: share.week_stats) took vendor sales off field money that never had them (the addon keeps a merchant window's money out of field money): the owner's week was 11% low, another character's 4%. Now as its note always said: field money, loot at its AH price after the cut, and a vendor sale only for loot the AH has no price for (greys, which were never counted).
- An escort under way comes first, as a timed quest's clock does (GuideClockFirst; and the "right here: do it on the way" pull doesn't go ahead of it): the owner escorting Kaya was sent 700 yards off to Boulderslide Ravine. And Protect Kaya wasn't known as an escort: its completion text says "Kaya Escorted", and only the whole word "escort" was matched. The words' stems now, and the objective text's "Escort ..." (questdb.ESCORT, ESCORT_OBJ): 11 more escorts on Forever's data, every one an escort (Stinky's Escape, Wandering Shay, Torek's Assault, Get Me Out of Here!...). The planner does escorts at once once taken: the routes pick this up at their next rebuild.
- Cooking's, First Aid's and Fishing's Expert books: every line names your side's vendor and its zone (Wulan, Desolace, for the Expert Cookbook; Old Man Heming, Stranglethorn Vale, for Expert Fishing), from the Classic vendor table shipped as services "Book<item>" (questdb RANK_BOOKS, ns.RankBookVendor); a click points the arrow there when it's on your continent. The Professions page's Fishing row pointed the arrow at the nearest fishing trainer, who can't teach Expert (the owner at Kah Mistrunner: "he cant train it").
- Profession plans use the reagents you hold first: each recipe was priced at what its reagents cost to buy, so Cooking at 75 said "Rainbow Fin Albacore x95, need 32 Raw Rainbow Fin Albacore" with 57 Longjaw Mud Snapper's fish in the bags. Held reagents cost what they'd sell for and are used up as the climb goes; buying wins only when it clearly saves (OWN_SAVE_SHARE, as for mats made from your stock). That case: 63 Albacore then 33 Longjaw, nothing bought.
- Profession plans: among recipes your stock covers and that are worth using (a point no dearer than the best other way, or not clearly so), the one that goes gray soonest goes first (the owner: Charred Wolf Meat and Roasted Boar Meat "should have been suggested first as they wouldnt give a skill up for much longer"). What the climb leaves unused is named to sell (the plan's `unused`, with its AH price after the cut or the vendor's): the skill-up panel's last line and Details > Crafting's "Not needed for the climb: sell it", less what the plan's steps still use (Stringy Wolf Meat at ~1s raw for a 25% recipe making 5c meat: sell it).
- Bug reports: Copy text only copies (it had saved the report to send when the tick was on, as it is by default); the button says Send when it will.
- AH: a flip, snipe, hold or reset checks your reserve again at the quote and at confirm (gold can change after the offer; it was checked only when the offer was made).
- AH price scan: a page the auction house never answers ends the scan after 45 s with what it read (it sat on "Scanning: first page..."); nothing read, no empty scan saved.
- Party sync off now also ignores what your party sends and lets go of what it had; Gold race in a party off ignores theirs too. PRIVACY.md describes Gold race in a party (on by default).
- Read-only database URIs from Path.as_uri() everywhere (watchdog, backup check, privacy check, dungeon_runs, the server's dashboard reads): a # or % in a folder name cut the path and read an empty database.
- gather_nodes kept by the Classic import's own marker (classic_meta "imported", written at each import), not the node rows' count and last rowid, which a re-import can end on again.
- The player guide's screenshots link from docs/ (../site/shots), the site strips that, and the addon package's README leaves them out (release.package_readme).
- A busy auction house's price scan saved every price in one frame (~11 ms for 30,000 listings read whole, ~7 ms by pages): now 1,500 items a frame (Scan.lua FINISH_BATCH, "Scanning: saving..."), worst ~3 ms; the scan's rows let go once saved.
- The first learned route on a well-walked map built its graph in one frame (~22 ms for ~13,000 stretches): past 2,000 stretches it's built a frame at a time like the rebuilds (Paths.lua FIRST_AT_ONCE), the straight line meanwhile.

### Changed (one copy each, 2026-12-08's sweep)
- Companion export ~6x quicker (306 s -> 50 s on the owner's data, same output): a run cache for current prices, price trends and the house history (analytics.run_cache: keyed on the connection, the globals and the database's state); price trends one vectorized function (opportunities.trends_of, pricefeed.trends too); the weekly report rebuilt once a day; export on the pipeline's connection.
- One Lua quoting (luapack.lua_str), one read-only open (db.connect_ro), one level-band and nodes-per-hour constant; dead code out (camps.own_lift, questdb._giv, routetime.gold_by_level/mount_hours/MOUNT_TARGETS, an unused skill-up chance helper, guide._starter_bands).
- One XP rule set for the planner and the play-through (routetime.kill_xp_at, hand_in_xp; the route unchanged, byte-identical play-through); one level-from-XP (advisor.level_of_xp); one "level now" across the three tables (advisor.levels); time to level without rested XP, through hours_rising, the same in the plan and the advice; one dungeon table (killtime.DUNGEONS) and one run split (dungeonruns.run_ids: Deadmines, Shadowfang Keep, Deadmines within 20 min is two runs).
- dungeon_worth breaks ties the same way every run (ns.qdb.drun changed on every build).
- Addon: one guarded set for values Forever hides (ns.Secret/Known/Grouped/InGroup/InCombat/InstanceKind; Party's forget() and Pickpocket's combat check could throw); /gf check's leftover quest items by the bags' rule (it could say to drop what the route needs soon); ns.AHWorth; the guide box's zone line compared in your client's language (ns.CurrentZone: on other clients it showed under every step); one ns.Side(); ns.LootEarned (the brag line no longer decodes the whole loot log); the bags' quest items scanned once per bag change (ns.BagQuestItems); ns.QuestMobSet; ns.NodeRow (NodesHere took a node count for an area id); one ns.Ago ("1d ago", not "1440 min ago"; the scan's and trainer's "a while" now real times), UI.PlainShort, ns.AH_KEEP; ns.ShortName/ns.IsMe for party messages; dead code out.

### Added
- Speed check: the stress character also runs a busy auction house's price scan both ways and the first route on a well-walked map (dryrun AH_SCAN, PATHS_SETUP/PATHS_FIRST; run(heavy=True)), each frame counted.

### Changed
- Wording: the guide box's entries row names the dungeon ("Blackrock Depths: 4 of 5 entries, next free in 12 min"); "per dungeon per hour"; US date order (Nov 20); class farm rows show the place, the last nerf on the hover; "Click: hide details"; pickpocket lines capitalized, "once per camp", "these mobs"; What's new lines for 0.29.49 clearer; README, PRIVACY (members inside a dungeon).

## 0.29.49 (2026-12-08): dungeon entries, pickpocketing, class farms, gathering by nodes up, class mounts

### Added
- Dungeon entry counter (Instances.lua): 5-player entries per dungeon per hour per character, saved and pruned; the same run within 30 min without a reset message counts once (run ids from GUIDs when readable); Dire Maul's wings count as one (SHARED); a guide box row from the 4th, chat at the 4th and 5th, Details > Gold, /gf check; "too many instances" recorded.
- Rogue pickpocketing (Pickpocket.lua): a Blackrock Depths lap for rogues 58+ who know Pick Pocket (reported 45-55g/h, 70-100 with bosses; sources in the data's comment), warnings, the hour plan; "Pick Pocket first: <mob>" while leveling for mobs with pickpocket loot (classic_pickpocket, ns.qdb.pp), once a camp.
- Farms for your class (goldmethods.py, GoldMethods.lua): player-reported level-60 farms with range, place, last nerf and risks; your measured rate once you've 0.5 h there; farms relying on broken pathing or bugged loot, or over 100g/h, left out by one rule (offered()).

### Changed
- Where to gather by nodes up at once: spawn shares times pool shares (cmangos PoolManager's rules: max_limit, chances, nested pools), the quest database's spots matched to the dump's; Forever-only spots by node averages. Mining 75-114 is sent to Tin, not Silver; Mithril Tanaris/Badlands, Iron Desolace/Thousand Needles. classicdb VERSION 20.
- Black Lotus and Arcane Crystal valued at most 50g in advice (the Black Market vendor); tooltips keep the market price.
- Paladin and Warlock mounts (researched 2026-12-08): no Mount money at 40 (the Warhorse and Felsteed quests cost nothing and need no riding; the Felsteed grants Apprentice Riding since the Nov 9 hotfix); at 60 the class mount quest chain's costs instead of the riding (Nov 25 hotfix: Journeyman Riding from Judgment and Redemption, Justice and Retribution, Dreadsteed of Xoroth). Charger: 362g of quest and vendor gold plus 6 Arcanite Bars, 40 Runecloth, 10 Arthas' Tears, Azerothian and Pristine Black Diamonds; Dreadsteed: 406g (Xorothian Stardust 150g, the ritual's Black Lodestone, J'eevee's Jar and Xorothian Glyphs 250g, a Shadowy Potion) plus 35 Black Dragonscale, 10 Elixirs of Shadow Power, 25 Dark Iron Ore, 6 Large Brilliant Shards, 3 Arcanite Bars; priced from your auction house (goldmethods.CLASS_MOUNT, derived from Classic's and Forever's quest data and tested against both; the Forsaken Charger chain checked to be the Alliance one's, same gold and materials).
- The companion's mount goal for them follows (advisor.class_goal): Mount at 40 is the class training only; a 60 mount goal is the chain's cost; "Charger at 60" / "Dreadsteed at 60" replace "Epic mount at 60" in the next-goal ideas.
- Herbs, ore, chests and fishing spots with object id 0 resolved (classicdb.object_entries); the walking map and walk ratios rebuilt with the new patrols (planner 52; routes kept).

## 0.29.48 (2026-12-07): lighter, spawns resolved, rested XP and group size

### Fixed
- Spawns with creature id 0 resolved everywhere the dump's spawns are read (classicdb.spawn_entries: creature_spawn_entry, spawn groups by Chance and MaxCount); open world +1,763 spawns (+3.4%), Redridge +26%, Blasted Lands +31%. Kill model re-derived (solo elite kills at 45-60 3-17 s quicker). Planner 51: the Horde's grouped route Orc 141.7 -> 140.6 h, Undead 138.9 -> 137.1 h; the Alliance and solo routes kept.
- GuideRoute: the ownDrop and passedOver caches were reset as globals when the route was read again.

### Changed
- Memory: a fresh install 7,434 -> 6,932 KB after login (route order packed, inGuide worked out from the steps, quest rows read a field at a time, NPC/object records at their own size, camp names as one sorted list, service places as 3 numbers, ns.FitArray); with saved data ~600 KB less. python -m wowgold.dryrun --memory.

### Added
- Each minute row records rested XP used (rx), group size (g) and, in instances, members inside (gi); XP rates leave rested XP out; wowgold/dungeonruns.py measures real runs (quest XP inside taken out: the owner's runs 1.15x the model's kill XP); shared rates rows carry the new fields (the server reads the first six as before).

## 0.29.47 (2026-12-07): one big job a frame, dungeon XP by the game's rules

### Fixed
- The worst stress frame 8.2 -> 4.8 ms: the map pins claim the next frame when they wait (ns.FrameClaim), the guide pass skips a claimed or busy frame (3 at most), the walk pump's time counted against the pass's share, replan checks the share every 120 orderings, camp holds sorted once per area and looked up by 1000-yard squares (DangerLift). Login 10-21% cheaper with saved data.
- Dungeon run XP by the game's rules: spawns with creature id 0 resolved (the Stockade 28 -> 105), each mob's XP at its own level, bosses' ExperienceMultiplier, triggers and friendly-to-all left out, rares not elite; FOREVER_DUNGEON_XP 0.45 -> 0.60 (Blizzard's 8 Nov hotfix, one secondary report). Play-through, dungeons on: Orc 149.1 -> 150.6 h (4 -> 5 runs), Human 144.2 -> 146.5 h.

## 0.29.46 (2026-12-07): the profession coach, the catch-up card

### Added
- Profession coach: Cooking and First Aid planned (profplan rank_list: trainer ranks, rank books, rank quests; drop_sources: meats from mobs 3 under to 8 over you at their vendor value, plan.keep); one profession's page (ns.ShowProfession: "Cooking 75/150", trainer/book/quest line, others folded); a panel beside the profession window (ProfCoach.lua: next recipe, mats for N, click selects it; Settings > Money and AH > Profession panel); guide box rows "proftrain" and "keep"; fishing zones by skill in Details > Professions.
- Own stock first: bags, bank, alts' mail (altStock) and what you can make from them (own: smelting your ore) before buying, unless buying saves 25% and 5s (OWN_SAVE_SHARE, OWN_SAVE_MIN); starting recipes count as known (free_spells), unscanned trainer recipes checked in game (IsPlayerSpell -> GoldfangDB.known -> known_from_game).
- Catch-up card ("Starting from here", CatchUp.lua): a character new to the guide above 10 with 10+ quests (or 5+ it won't use) is offered Drop (two-click, ns.AbandonNow), Finish first (done or half-done quests 6 min each, 25 min in all, by the travel clock), Bags, Flight paths, then the route. Details > Guide > Catch up from here and /gf catchup on any character.

## 0.29.45 (2026-12-07): the Guide box, quest stops by quest, map lines, the kill model

### Fixed
- AH window: the status text under the button has a fixed three lines ("Checking..." moved the buttons and list).
- Mail: sent with no body (a mail with text stays as a letter once emptied; the owner deleted each by hand).
- A skipped train step asks for your trainer by the straight line, every 3 s at most (by walk each pass, running around was 2x the work).
- A finished dungeon run with none of its quests in your log is looked at again only when the log changes.
- The guide box: whether a step's title names who it's at is kept, not worked out each redraw.
- Big map route lines: anchored to their own frame (their parent), not the canvas; none showed in 0.29.44. A map line error is noted (/gf check) instead of swallowed.
- A finished dungeon run is forgotten only once its quests are handed in (an empty or partial log read cleared it).
- The guide box: bodies wrap again after the card; combat read at login/reload; the loop strip stays at 4 parts with the next hub kept, parts after a hidden one hidden too.
- Dungeon worth: none at 60. /gf check: "1 kind". What's new names Details > Settings > Display.
- A skipped train step comes back within 200 yd of your class trainer once you've been away (TRAIN_BACK), ahead of leaving.
- Kill model: gear by the share of green quest rewards at your level (GAME["green"], GAME["white"]): quest gear is white until ~9; warrior kill at 7 23.6 -> 30.7 s, at 12 29.1 -> 34.0 s; unchanged from 20 (killtime.py). Planner 50.
- Shared kill pace filtered: gaps capped at 120 s, none with a hand-in, none in dungeons, levels per corpse; used only with 3+ characters behind a figure (killpace.py, killtime.MIN_CHARACTERS).

### Changed
- The Next box is the Guide box: its title and "guide box" in settings, chat, the welcome and docs.
- NPC stops verb first: "Hand in quest at X", "Accept 3 quests at X", "Hand in and accept at X", a line per quest ("Isha Awak · hand in") on the card; town visit stops the same. The place line doesn't repeat a name the step already says.
- The arrow: distance and walk time, then who on its own line, then the way (to the door, round a camp) small under it.
- Route and loop times say "of play, not counting breaks".
- journey.build: an experiment's GF_<NAME> wins over FACTION_SETTINGS.

### Added
- Addon/companion versions: data format stamps (wowgold/dataformat.py FORMAT, addon Formats.lua DATA_READS), the addon's own shipped quest data and route (QuestsShipped.lua, GuideDataShipped.lua), a companion never writing older data over a newer addon's, and one line in the guide box, Today, /gf check and chat when they don't match.

## 0.29.44 (2026-12-07): quicker routes, the new Next box

### Fixed
- Every process builds the same route: guide.build_steps sets the database's own zone sizes (the route guard, tools/route_time.py and the build's workers fell back to Classic sizes; the same code gave Horde grouped 140.3 h one way, 145.7 h the other).
- A later quest no longer pulls an under-25 quest the early selection left out into the early route (journey.early_keep; "Weapons of Choice" cost the Horde grouped route ~3 h).

### Changed
- Planner 49: per-faction early trim (Horde 0.5) and the Alliance's zone wait 0.3 (FACTION_SETTINGS); GF_SPLIT_LEVEL, GF_EARLY_TRIM, GF_EARLY_PULL for experiments.
- Route guard: the solo and grouped routes judged apart (SOLO_APART), the solo ways played too; a route 5 h or more sooner to 60 may reach 25 up to 15 min later (AT25_LEEWAY, AT25_GAIN). Route check, hours to 60 (to 25): Orc 142.5 (20.8) -> 141.0 (19.9), Undead 141.2 (19.9) -> 138.1 (18.9), Human 140.9 (18.9) -> 133.1 (17.7), Night Elf 141.7 (20.5) -> 134.9 (20.0); solo Orc 167.7 -> 157.2, Undead 164.3 -> 154.9, Human 162.4 -> 142.5, Night Elf 162.1 -> 142.5.
- Next box, UI step 2: objective checklist (counts right-aligned, finished ones folded), place line split left/right, loop strip (accept / loop / hand in / next) in place of the "then" line, XP spine with XP waiting in finished quests and the mount money row, one context-row priority order sharing 4 lines with the card, one palette; text and textures set only on change (redraw 0-13% cheaper).

### Added
- Settings > Display > "Fade the Next box in combat" (nextFade, on): the box fades to 40%, back on hover or while the item button pulses; the item and target buttons never fade.

## 0.29.43 (2026-12-07): fewer stutters, clearer steps, walk times, a 25x faster route build

### Fixed
- Events in play (flight path, hearth, town stops, durability, quest givers away/back, class trainer list, party messages) no longer work out the whole route inside the Next box redraw: ns.GuideRedo keeps the steps on show while a pass runs a frame at a time (the owner's Details > Speed: "Guide: showing the step" 47.7 ms, "Next box" 46.8 ms at a flight master).
- A guide pass stops for the frame between its stages and inside camp holds, neededLater and class-quest placing; its share of a frame is 4 ms, less when the frame is already busy (ns.FrameUsed) ("working out the steps" 25.8 ms, "Every frame: Guide #1" 26 ms).
- Speed check counts work inside coroutines (guide passes and walk searches went uncounted and their slicing clock stood still).
- Details > Guide words a step as the Next box does (no more "Do <quest>").
- Dungeon runs: a run is over once nothing of it is left inside (or to take for it), so the next dungeon is offered; its hand-ins wait where the route passes them. Replay snapshots carry db.dungeonLeft.
- The arrow sets its text, texture and color only when they change (2.00 -> 0.07 SetText calls a tick, 18% less work while walking).

### Changed
- Objectives worded by rule: no verb of ours when the objective starts with one ("Find Mankrik's Wife"), one count format "Name · 2/6", no count for one; a stop at one NPC names the NPC first ("Mahren Skyseer: hand in 1, accept 1"); coordinates one decimal everywhere; the 48-row text audit of 2026-12-07.
- Route choices shown as Fastest and Every quest (saved keys levelling/all unchanged; /gf path fastest|every, old words still work).
- DangerLift about 3x quicker (camps sorted by lift, the first camp that holds a spot wins); the arrow's walked route and the walked-graph rebuild run a frame at a time; one travel walk search waits at a time.
- Bag slots read once per moment (ns.BagSlot); restock, least-worth, AH and plan reuse that read; map pins scan this zone's quests first and wait for a free frame; cleanup maps kept by open objectives; mount gold kept by which spare quests are on.
- Dungeon runs offered by time, not by level window: a run's XP an hour (finding the group, inside, its givers, entrance and hand-ins) against the route's questing pace at your level, offered at 55% of it or more (routetime.DUNGEON_WORTH, shipped as ns.qdb.drun). Play-through, dungeons on: Orc 144.0 -> 144.7 h, Human 156.2 -> 145.8 h to 60; dungeons off unchanged.
- Route build about 25x faster (both sides 136 s, was ~1 h): improve's trials start where they part from the order they'd replace and stop past the best (journey._Trials, the same routes); the levelling ways and the four builds run in worker processes, each from its own copy (journey._ways, journey.builds; GF_BUILD_WORKERS; one in the packaged app). tools/route_time.py for timing runs (private).

### Added
- Walk time next to distance on the arrow and the Next box ("320 yd · ~40 s"); the arrow turns green in its last 40 yd.
- The restock/repair line is clickable: the arrow points to the nearest such vendor, then back to the guide.
- The quest item button pulses when you reach the spot where its item is used.
- The step's place line ends with a small icon for where the spot comes from (quest data, found by you, unknown, inside a dungeon); replaces the "(spot unknown: start here)" text on the card.

## 0.29.42 (2026-12-07): dungeon-only quest objectives

### Fixed
- A dungeon quest whose objectives are found only inside (Blueleaf Tubers) waits for its run: objects beside the giver no longer count as out in the world (GuideRoute.lua GS.objWhere, forRun(q, e)); 2026-12-06, the owner: the Next box sent him to Mebok Mizzyrix for tubers that grow in Razorfen Kraul.
- An objective found only inside a dungeon points at the entrance, "(inside <dungeon>)", not at the quest giver (GuideText.lua GuideWhere).
- Without a quest-log entry, objectives found at the giver (crate, manual, an item the giver hands you) no longer set the step's place.
- The Molten Core's quests are out of the completionist route (objectives only inside a raid).

### Changed
- guide.inside_objective / instance_quest: the one rule for an objective found only inside an instance, used by the dungeon guides, class quests, solo quests and the planner's raid pool.
- A step whose place isn't in the data still points at the giver, marked "(spot unknown: start here)" (ns.WhoWords).

## 0.29.41 (2026-12-07): the world map's route line, stutters after hand-ins and at flight masters, shorter loops

### Fixed
- The world map's route lines (and the current step's shaded spots) are drawn on a frame of Goldfang's on the map canvas, over the map's layers and under its marks (Pins.lua lineHost, level 1990): they were the canvas's own textures, under the map's tile frames, so none showed in game (2026-12-07, the owner: "big map still not working").
- Opening the flight map works the guide's steps out again only when it taught Goldfang a flight path or node it didn't have (Travel.lua's TAXIMAP_OPENED): every open threw the steps away and worked them all out at once (the owner at Devrak, Details > Speed: "Guide: TAXIMAP_OPENED" 48.1 ms).
- Speed.lua's once-a-second look for Goldfang frames made since load (ns.SpeedLate, Core.lua's scale watcher) stops at 1 ms and goes on from there a second later: after a hand-in other addons made hundreds of frames at once and one look walked them all (the owner's Details > Speed: "Every frame: Goldfang #4" 92.9 ms, 6 times).

### Changed
- Route builder improves each visit of the finished leveling route again after prune, spares and tail (journey.refine_visits, REFINE; in the route cache key and the guard's ways): 0.3-1.2 h quicker to 60 on a rebuild, 3k-26k yd less walked.
- publish_companion --protect changes a passphrase the key already has.

### Added
- Play-through GF_WALK_DUMP writes every walk (ours and the reference's) with kind, maps, straight/walked yards, seconds and positions.

## 0.29.40 (2026-12-06): smooth route lines, bridges, a truer leveling clock, slow moments shared

### Added
- Walking map bridges from the game's own models (tools/models.py, private: ADT MODF/MDDF placements, WMO/M2 collision floors): 63 links where a model's floor crosses water or a gorge between walkable ground at its height (Thandol Span 5,388 -> 210 yd; Lakeshire, Southfury, Westfall-Duskwood, Thunder Bluff and Thousand Needles bridges); a bridge only adds a way (177k NPC-to-NPC walks: none longer, none cut off); planner walk ratios rebuilt; 8 CALIBRATION ways.
- Slow moments shared under the error reports setting ("slow" upload kind: version, tag, worst ms, count, and at the worst only its level band, zone, fight, step kind, quests, quest items; names, folders, BattleTags and emails stripped, no times); server `slow` table (upsert per install/version/tag, 100 rows an upload, 2,000 an install, 90-day prune, never published); `server.app --slow [VERSION]` report, blocked installs left out.
- Play-through: `--group[=N]` grouped questing, `GF_KILL_CLASS=average`, and each report's hours and XP/h by band and where the hours go each ten levels (walk, travel, talk, kill, elite, gather, grind, dungeon).

### Changed
- Walking-map routes (arrow, map, minimap) are drawn through their bends with corners cut at most a cell, every piece checked cell by cell (ns.GridCross: walkable cells, open sides, WALLS, water only where the route swam); Pins.lua draws every bend; lines and the arrow measure from the nearest piece (ns.WalkNearestPiece).
- Walked-route lines (Paths.lua PathLine) straightened to stay within ~20 yd of walked squares and on walkable ground (ns.WalkLineClear), worked out once per route in its frame-sliced search (replaces the half-square simplification).
- Travel.lua rides only once you can (seen mounted, or a riding spell known; remembered per character), not from level 40 regardless.
- Speed.lua times frames Goldfang makes after load (a once-a-second walk of new frames: named Goldfang... or made on a Goldfang frame) and scripts set later on its frames; slow moments record your level; the coin shower frame is named GoldfangCoinShower.
- The level-40 mount is bought for 100 g once quest money, kill coin and vendor loot less training cover it (play-through and route builder; `GF_MOUNT=level` for the old rule).
- Dungeon runs timed from game data (routetime.dungeon_run: the dump's spawns, five players' damage, pull overhead, Forever's 45% mob XP, 15 min to find a group), each repeated run counted (`GF_DUNGEON_MIN` for the flat hour).
- The planner's Quest.nkills counts like the play-through: usual counts for quests with no data, gathers not kills.
- Dry run: `run(play=...)` is the one way to load a character's state (`state=` and replay.apply removed; PLAY_SETUP sets the client up before load; replay.play_of reads snapshots).

### Fixed
- Play-through and route builder: quests with no XP or counts in the data (Forever's own, half the 50-60 hand-ins) cost their level's usual work, the average count of each objective kind (named mobs one), not one kill an objective.
- Play-through and route builder: elites take the game's health, damage and double XP (killtime.GAME["elite"]); one is killed alone only if one fight leaves you standing, else with the smallest party that survives, found in 10 min and kept 30 min a zone, XP split by the group rule. 50-60 for a warrior: 53.6k -> 45k XP/h (the expert record's 44k).
- Kill time counts out-of-combat health and mana regeneration from spirit while you loot, search, eat and drink (killtime.REGEN_HP, REGEN_MP).
- An object to use or an item no mob drops costs one gather (GATHER_SECS), not two kills and their XP, in the play-through, its reference replay and routetime.

## 0.29.39 (2026-12-06): stutter fixes, Goldfang timing itself, map lines

### Changed
- The minimap draws only the leg from you to the step you're on, and a dot at the step after it (2026-12-06 in game, the owner: the later legs, cut at the minimap's edge, looked like stray lines, "do we need to show them?"); the world map keeps the whole way.
- With the guide on, the quest item button holds only an item for the step you're on or the next ones, not any quest in your log (2026-12-06 in game, the owner on Lost in Battle with the Snufflenose Command Stick on it, a Razorfen Kraul quest's: "it's not relevant to my quest"); with the guide off, your log's as before.

### Fixed
- Leftover quest items: the look through the quest data for whether a quest still uses an item (~1 ms an item: every bucket searched for its number) ran again on every QUEST_LOG_UPDATE, every kill, for every quest item in your bags (~13 ms for 15; 2026-12-06, the owner's profiler: "getting stutters", Goldfang over 10 ms 83 times). Now kept till you take, finish or drop a quest or level up, one new item looked up a frame at most, and only the rows with the number read (not every row of the bucket).
- The open world map's way is drawn again whenever the guide's steps change (Guide.lua's GuideChanged -> Pins.lua's ns.GuideMapStale, drawn on the ticker's next look). 2026-12-06 in game, the owner at Camp Taurajo with the world map open beside the quest log: "theres no line on the big map to my current mini map location but there's a later line". A hand-in or accept redrew the map at once (Pins' own quest events) with the steps on show, the guide's new ones came a second later from its pass (a frame at a time), and nothing drew the map again until you walked 0.3 of it or a walk search finished: it kept the old way, its leg from you to a step already done, while the minimap (drawn 5 times a second) had the new one.
- Walking map: Mulgore's rim is closed north, west and south; its one way out on foot is the gate east to the Barrens (the owner, the way from Camp Taurajo to Stonetalon drawn into Mulgore, north past Thunder Bluff and out its north-west corner: "goes through land you cant traverse"). The cells didn't leak there: the ground itself climbs ~170 yd behind Windfury Ridge at 39 degrees at most (and west into Desolace as gently), and the game's models (the ADTs' WMO and doodad placements, their collision faces steeper than MAX_SLOPE rasterized onto the quads) don't close it either. tools/terrain.py has WALLS for what the terrain can't show: lines in world yards with the report that found each, closing every cell side whose center-to-center step crosses one (after the patrols' overlay) and dropping gap links across one; Mulgore's runs round the rim outside every Mulgore quest spawn, none cut off or made longer, no Desolace or Stonetalon spawn cut off. Thunder Bluff's foot to the Charred Vale 2,585 -> 7,211 yd (by the gate), Windfury Ridge to Malaka'jin 974 -> 4,447, Palemane Rock to Ghost Walker Post 2,240 -> 7,991; these three are in CALIBRATION as "closed", and every way passes at 59. WalkData.lua 79 KB (108 sides closed, 63 cells nobody could reach any more taken out); walk ratios rebuilt. Play-through to 60 (release data, --camps --field --bags): Tauren warrior 130.7 -> 130.8 h, Orc warrior 130.3 -> 130.5 (the terrain walked 243k -> 247k yd: walks that went over the rim go round).
- Stutter while questing with a full log (2026-12-06, the owner's profiler at 23 round Camp Taurajo with ~15 quest items and a Wailing Caverns run planned: Goldfang Guide 141 frames over 10 ms in 15 minutes): the Next box's redraw after each guide pass, and the target row each second, worked everything out again. Speed check against 0.29.38, Tauren 23 in the Barrens: running around 123 -> 58 frames over 1 ms, worst 5.1 -> 3.6 ms, its work -37%; questing in a camp 91 -> 43, worst 4.3 -> 2.4 ms; the stress character running around 173 -> 104, worst 9.1 -> 4.9 ms (over the 8 ms limit before).
- GuideRoute.lua's neededLater (what quests to come need) is worked out again when a quest is handed in, taken or dropped, your level or the route changes, not on every QUEST_LOG_UPDATE, BAG_UPDATE_DELAYED, PLAYER_REGEN_ENABLED or PLAYER_CONTROL_GAINED (~17 ms after each kill, in the redraw and unsliced in the pass).
- The target row, the target button and "As you go" keep your log's mobs and their spawns on the map while the log's content is the same (Tracker.lua's ns.QuestLogVersion: quests, done, objectives); the nearest spawn within range and the spawns near you are found in the map squares round you (GS.nearestWithin, GS.spawnsNear), a list whose box is out of range passed over at once; nearest() looks only at your map's spawns when there are any.
- Paths.lua's SpawnGroup: each spawn list's groups worked out once (neighbours from a grid, biggest groups first, the look stopping when none can score more); it was every spawn against every other, for each candidate mob, each redraw. Learn.lua's LearnedSpawns kept while what you found is as it was.
- Kept until what they're made from changes: ns.AreaOfMap per map (every leg and map each look), DungeonSteps and ns.Dungeon, the planned run's/event's/reputation's quest set (inPlan), the route's gold to come (GuideFarm.lua, by quests done: GS.doneGen), the nearly-full log's prerequisites, GuideUnneeded's map of each quest's hand-in or objectives (per log, map, level, quests done and bags), each quest's items (Bags.lua), the Bags row's least worth item (till your bags or quests change), the Next box's gold plan (SummaryText: money, bags, data, else every 30 s), the log's route order before sorting it.
- Pins.lua: a quest log update that changed nothing in the log no longer rebuilds every pin (~5 ms, up to every 5 s).

### Added
- Speed check (tools/speedcheck.py, wowgold/dryrun.py): every levelling character's camp and run now carry quest items in the bags (class 12, GetContainerItemQuestInfo), items with a use (C_Item.GetItemSpell: the item button and the steps' use text), a few gray quests, and Dungeon quests on with the nearest dungeon's run planned; two new characters, "Tauren, The Barrens, level 23" (the owner's) and "stress: full log, everything on" (dryrun.STRESS: 40 quests with gray, finished, timed, escort and failed ones, bags full of usable quest items, every display option on, the world map open while fighting and looting). dryrun.run(play=...) takes a character's state (log, bags, settings; dryrun.play_state, PLAY_STATE); the camp's result says what it held. The test client's quest log now has item and object objectives too (a quest with no kill objective had none: ipairs stopped at the first missing kind). Detail runs (camp_detail) also give each heavy frame's code by where it was entered and each handler's work over all its calls.

### Added
- Replay your real state: at logout the addon keeps a small snapshot of each character in GoldfangDB.replay (Replay.lua: the quest log with objectives and counts, a line a quest; the bags as one string with quest-item and has-a-use flags; the settings that change what runs, the route, the planned dungeon run, group answers, level, zone, map, spot, log size, free slots; ~3-6 KB a character, the newest 8, none over 60 days; on this PC only). tools/speedcheck.py plays the newest 2 as characters of their own (wowgold.replay: `scenario(snap)` -> label and dryrun.run kwargs; dryrun.run(state=...) sets the test client's log, bags with quest items (GetContainerItemQuestInfo, class 12, item spells), map, spot and saved settings from it; the camp's log gets its progress), so what real play carries is measured (2026-12-06: a 13 ms spike the check missed, its characters had no quest items).
- Goldfang times itself in game (Speed.lua, loaded first): its frames' OnEvent and OnUpdate scripts (both addons, told apart by the order the game makes frames, EnumerateFrames, from each addon's first file to its last: Speed.lua to Replay.lua, Goldfang_Guide's SpeedMark.lua to SpeedEnd.lua; never a protected, forbidden or another addon's named frame), its minute tickers and the main passes by name at login (the guide's pass and redraw, the Next box, map pins, the item button, the arrow, bags, walking routes, the crowd count) are timed with debugprofilestop, one read either side (~20 Lua instructions a call in the test client). A call over 5 ms is noted in GoldfangDB.speed: tag (the event, the pass, the frame), worst, count, last seen, version, and for its worst 3 the zone, in a fight, the guide step's kind, log size and quest items in the bags; 40 tags at most (the mildest goes). Details > Settings > Help > Speed lists them worst first with a reset (a page with no sidebar button); /gf speed prints the top 5, /gf speed reset clears. Memory: only the timing stays compiled; wrapping, noting, the page and the snapshot are kept as minified text and compiled when used (ns.SpeedLater / ns.SpeedPart, a weak cache): fresh install after login 6,878 -> 6,898 KB (OWN_KB 6,900; ~45 KB compiled as plain files).
- Companion: the slow moments are read each run into addon_slow (wowgold.slowspots; replaced, so a reset in game clears them; slow_spots and slow_worst in the run log) and the window's home page shows the worst 3; `python -m wowgold.slowspots` lists them all. Not shared (the share server would need a new kind: a follow-up).

## 0.29.38 (2026-12-06): the quest item button, named mobs' routes, no way over ridges

### Fixed
- Walking map: no way over the ridge east of Red Rocks (the owner, Thunder Bluff to Hezrul Bloodmark drawn straight over it: "This TB to crossroads route is not possible"; in the gully at Mulgore 59.0, 27.6: "there's no path here"). tools/terrain.py now reads each terrain quad's inner height point and judges the steepest of its 4 triangles (was: the height step along the grid's two axes, outer points only, at 55; a slope across them read gentler than it is), and a 50-yard cell is the ground in it you can walk round within the cells beside it (PIECES on, AROUND 1; was any half-passable cell, so a cliff inside a cell joined the ground either side). MAX_SLOPE 59, the middle of 58-60 where every way in `terrain.py calibrate` holds (Red Rocks and Thunder Bluff to the Barrens, the Valley of Trials, the hills west of the Barrens closed; Thelsamar's and Coldridge's tunnels, Ironforge's road, Un'Goro's ramp open). Thunder Bluff's foot to Hezrul: 2,128 yd over the ridge -> 2,988 by Bloodhoof and Mulgore's gate. WalkData.lua 85 -> 79 KB; walk ratios rebuilt. Play-through to 60 (release data, --camps --field --bags): Tauren 132.2 -> 130.7 h, Orc 132.0 -> 130.6, Undead priest 128.1 -> 126.7, Human 125.3 -> 124.2, Night Elf 127.1 -> 126.2.
- The quest item button showed for no quest item: Forever's client has C_Item.GetItemSpell and not the old GetItemSpell global, so no item counted as usable (the Horn of Echeyakee, 2026-12-06 in game: "the guide isn't telling me to or giving me an action button"). Core.lua's ns.ItemInfo / ns.ItemSpell / ns.ItemIcon use the client's C_Item functions; the item button's icon, a hand-in item's name, reward sell values, the target row's service lookups and the error check's item names used the old globals too. The test client has only the C_Item ones now.
- A named mob with one spawn that walks a route now has it in the quest data, as quest givers do (questdb._classic_places): the arrow goes to the nearest point of the route and the map draws it, not the one spot it starts at (Hezrul Bloodmark walks a loop round the Lushwater Oasis, 2026-12-06 in game: "does this guy actually spawn here? I've been here a while"). 88 more NPCs with a route (Mor'Ladim, Gordo, the Defias and Galak Messengers), +12 KB.

## 0.29.37 (2026-12-06): quest log size, gray chains, leftover quest items

### Changed
- Dungeon quests wait for their run (the owner, at 33-37 quests for hours: "I don't really see why we'd have 40 quests unless the guide is not handing quests in early enough"): with Dungeon quests on, the route's dungeon quests are taken with the run (its pick-ups, once you plan it from the Next box or Details > Dungeons), not along the way and carried until a run that may never come. Auto-accept leaves them too. Play-through to 60 (warrior / Undead priest, --camps --field --bags --dungeons), before -> after: Tauren 135.5 -> 134.9 h, Orc 138.8 -> 135.4, Undead 135.4 -> 133.8, Human 141.1 -> 134.7, Night Elf 148.3 -> 137.0; quest log at most 46-47 -> 29-41, hours with 30+ in it ~50-56 -> 0-22, mean in the log ~25 -> 15-20. To 25 within -0.3/+0.6 h (the Tauren's +0.6: dungeon quests with no objectives in the data were free XP along the way). With Forever's 40 kept (GF_LOG_CAP=40), the old way couldn't take 37-60 of the route's accepts for the Horde and was 2.7-11 h slower. Unanswered, the route's first dungeon quest still asks. Most of the hours saved are dungeon runs the play-through no longer repeats (without the runs' hours, within -2.3/+2.4 h).
- Quests the route would carry 8+ levels from accept to hand-in are left out of the Leveling route (guide.LONG_CARRY 8, LONG_CARRY_TO "last"; the release and this PC's export; not the solo route, Group quests off: +0.3 to +2.4 h there, its log already small at a mean of 11-13; not Completionist): deliveries and chain hand-ins for zones 10-30 levels on (The Absent Minded Prospector taken at 21 and handed in at 46, Crushridge Bounty done at 34 and handed in at 57, The Defias Brotherhood 21 -> 42). The dungeons' quests and what they need first stay. 21 quests a side. Play-through to 60, 11 race/class pairs, no dungeons: -1.9 to +1.5 h (+0.3 on average), to 25 -0.8 to +0.5; the log's mean 15-19 -> 12-16, finished ones in it ~10 -> ~8, at most 35-40 -> 31-37, hours with 30+ 1-7 -> 0-5. With dungeons, without the runs' hours: -1.5 to +0.7 h.

### Fixed
- A gray quest in your log is no longer routed because the rest of its chain, all gray too, counted as quests to come (Winterhoof Cleansing, level 6, sent to at 23): only a chain that reaches a quest you'd still do keeps its first parts "needed later" (GuideRoute.lua's neededLater, by your level).
- A quest ready to hand in on a map the route goes back to is no longer offered for dropping while the log has room (off the route or gray: Thule Ravenclaw and Mura Runetotem done for the Silverpine Sepulcher, the route back in Silverpine at 24); it's handed in when you're there.

### Added
- Leftover quest items: a quest item no quest in your log, on the route soon, or still open to you (not gray) uses is suggested first in the Next box's Bags row ("No quest needs ...", shift-click twice deletes), shown even with room in your bags (Bags.lua's leftover: the item's number found in the quest rows, kept per item till your quests change).
- Play-through: the loop measures ("loops:" line, GF_LOOP_DUMP): hours with 35+ in the log, the log's mean and how many of it are finished (time weighted), hours from taken to done and from done to handed in, hand-ins an hour or more after done, hub returns.
- Guide: a loop gate (GuideRoute.lua's LOOP.on, off): an accept whose quest isn't done on this visit (done on another map, or its objectives held for your level) waits for the route's last visit to its giver's map before it's needed. Measured, not adopted: 1-5 h slower to 60 for 1-2 fewer quests in the log on average (see the notes in GuideRoute.lua); on top of the long-carry rule, only objectives held 2-3+ levels: +0.0 to +2.2 h for 0-1 fewer.
- Guide: back to the hub (GuideOrder.lua's HUB, off): 2+ finished quests handed in at one spot on this map, within 1,200-2,500 yd, go first when the detour is within as much. Measured, not adopted: +0.1 to +3.2 h to 60, the log the same (the play-through's GF_HUB=min,back,extra).

## 0.29.36 (2026-12-06): travel by time, dungeon trips

### Changed
- Travel is decided by time (the owner: "I think we should be calculating the travel time, and going off that"): each way to the next step is timed (walking on the ground at your pace, riding from 40; flying with the walk to the flight master and from where you land; your hearth and the walk from the inn, a flight on too; a zeppelin or boat) and the quickest is taken. No more 1,500 yd cut-off: a step under 300 yd is walked, and a way is only worked out on the ground when its best case could beat the walk. A flight must save a minute, as must the hearth (HEARTH_SAVES 0 -> 60, since it's now weighed for shorter trips); the choice shown still sticks unless another is a minute quicker. Escorts, flight paths you know and the inn rules still apply on top.
- The travel step's why lists each way's time, the one taken first: "Fly ~2 min (Omusa Thunderhorn → Thunder Bluff) · walk ~6 min · hearth on cooldown (~40 min)". When walking wins a comparison, the next step's why says so ("Walk ~4 min · fly ~3 min (...)").
- Flights you take are timed, takeoff to landing, and kept per flight (GoldfangDB.learn.fly, the last 5; the middle one is used). The game gives no flight times (its flight map lists points, hops and costs); an unflown flight is still its straight line at 30 yd/s plus 20 s.
- The inn rule's "you'll hearth back here" check uses the same clock (no 1,500 yd / 0.4-of-the-way gates; the hearth saves 2+ min).
- A hand-in close by comes before a flight or hearth the clock offers for a step nearer than 1,500 yd too (the owner: "hand it in ... and then hearth").
- Play-through reports flights taken. Played to 60 on one data snapshot (warrior, --camps --field --bags), before -> after: Tauren 130.2 -> 130.3 h, Orc 130.2 -> 130.7, Human 124.6 -> 125.0, Undead 129.1 -> 129.6 (to 25: 20.5 -> 20.8, 20.6 -> 20.3, 18.7 -> 18.6, 20.0 -> 19.9); flights 94/96/82/97 -> 89/93/74/93, hearths 17/20/18/19 -> 20/23/25/20. Variants (hearth only for 1,500+ yd, no riding pace, HEARTH_SAVES 180) all within the same ±0.5 h.
- Walking map builder: `tools/terrain.py build --pieces` (off) keeps each 50-yard cell to one piece of ground, so cliffs inside a cell can't join a plateau top to the ground below. Measured, it breaks ramps and tunnels (a cell holds one level), so the shipped map is unchanged.

### Fixed
- A dungeon quest with nothing in the data to kill, loot or use inside is done outside, where its step goes (the owner: The Glowing Shard, "Speak with someone in Ratchet", shown as "In Wailing Caverns": "location is ratchet not wailing caverns").
- Camp Taurajo to Thunder Bluff's trainer (the owner: "is walking to this trainer from camp taurajo genuinely faster than flying"): flights were only looked at for a step 1,500 yd away in a straight line, and weighed against that straight line, not the walk round the mesa and up the lift. Now any step is timed with the walk on the ground.
- The way drawn straight over the hills from the Barrens to Stonetalon (the owner: "there is no path here through that mountain"): the arrow and the map lines drew the straight line whenever the walk was under 1.25 times it, or the leg over 3,000 yd. Now a leg whose straight line crosses ground you can't walk (Walk.lua's WalkLineOpen) is drawn along the walk however little longer it is, for legs up to 6,000 yd.
- Flight masters and known flight paths are worked out once and kept until something changes (they were looked up on every guide pass).

### Fixed
- Dungeon runs and the quests you carry (the owner's Ragefire Chasm run, planned at 16 in the Barrens, sent him to Orgrimmar and Undercity at once, and ~20 Barrens quests waited ~8 hours of play): when a planned run's next step is in another zone, the objectives and hand-ins of the quests in your log in the zone you're in come first; the run follows, the zone's new quests after it. For two levels at most from when the run came up, then the run goes first as before.
- A planned run's step inside the dungeon gets travel to its entrance (a flight or a boat); it had none (9,500 yd on foot from Thunder Bluff to Ragefire Chasm in the play-through).
- A quest a planned run (or event or reputation plan) needs is never offered for dropping (a run's quest gone gray while the run waited was dropped and taken again, over and over).

### Added
- Play-through: --dungeons plans each dungeon the Next box offers once and runs it (GF_DUNGEON_MIN, GF_DUNGEON_UPTO); the quest log's most and hours with 30+ in it; GF_LOG_CAP=40 (Forever's log kept, off by default); GF_CARRY_DUMP; a check for two steps coming back by turns.
- Route: guide.long_carries / GF_LONG_CARRY (levels; off): quests the route takes that many levels before their next step left out of the shipped route. Measured, not adopted (see the notes in guide.py).

## 0.29.35 (2026-12-06): secret answers

### Fixed
- Secret answers about the player (2026-12-05 in game: "Goldfang/Core.lua:424: attempt to negate a secret boolean value" in IsOutInWorld, six times): AFK, resting, dead, in combat, on a taxi and grouped are read through known(): a secret answer is "can't tell", never an error (Core, Learn, Paths, Fun).

## 0.29.34 (2026-12-05): running around without the stutter

### Fixed
- A secret NPC id (in a dungeon, 2026-12-05 in Wailing Caverns: "Travel.lua:791: attempt to index local 'guid' (a secret string value)" on talking to an NPC): every GUID read goes through ns.SafeGUID / ns.UnitNpcID, a secret one reading as nothing (Travel, training, quest offers, learning).
- Stutter running around (the owner, level 21 in the Barrens with ~35 quests: "seems I'm still seeing lagg"; Goldfang over 1 ms 155 times in 30 s, peaks of 15 ms): the game's answers are kept a moment (Core.lua ns.KeptKey: a new moment on any quest event, every 30 frames or 1 s) for the quest log (ns.QuestLogEntries: each caller its own list), done quests (ns.QuestDone, ~4,800 asks a guide pass), quests in the log, the client's language and your name. In the dry run's three minutes running round: 62,000 -> 20,000 quest log calls, 41,000 -> 18,000 done-quest calls, 33,000 -> ~200 language calls.
- NPC, object and item records and quest levels are kept while their rows stand (a packed table's rows can't change; where you found an NPC is checked each time), the last 200 NPCs/objects, 300 items, 1,500 levels: the target button and the minimap's route decoded the same NPCs every second. The target button's names come from the row, without decoding the NPC.
- Walk searches (Walk.lua) take 0.7 ms a frame, not 2 ms: every frame with a search in it was over 1 ms (the same work, over more frames).
- The quests you could pick up (ns.ScanAvailableQuests) read only the quests around your level, kept per level, not every quest's row on each quest taken, handed in or new zone; ns.QuestEligible checks the quest's own level, class and race before asking the game. The dry run's worst frame running around at 60 (a hand-in's pins redraw) ~10.7 -> ~7.6 ms.
- Minimap (Goldfang Guide's Pins.lua): each pin's map is kept with it, the step's filter goes first and the loop stops at the 80 drawn; only the pins and route pieces shown last time are hidden (thousands of Hide calls a minute before).
- Dry run / speed check: a "running around" scene (three minutes at 30 frames a second with a full log, the Next box and minimap route, nameplates, mouseovers, the log's updates, a loot, two NPC stops); frames over ~1 ms counted and gated (25% and 10 more fails); the Barrens and Durotar placed where the game has them, so walk searches run in the dry run as in game; per-addon counts in detail (whose function ran, the game's calls by function).

## 0.29.33 (2026-12-05): timed and failed quests, absent givers, quest items kept

### Changed
- Memory: Prices.lua writes each posting rule's group and operation once (ns.postRuleNames), each row naming them by number, instead of in every row. On the owner's 8,323 rules: 428 -> 213 KB of file, ~210 KB less held in game after login (fresh install on the live data 7,675 -> 7,465 KB; with the owner's saved data 12,160 -> 11,950 KB). Every rule reads the same (ns.PostRule reads the older form too).
- Memory test: the fresh install's budget (OWN_KB) is measured on the repo's addon with release-data/'s quest data and the source stubs (6,713 KB, budget 7,400 -> 6,900), not the hourly-changing installed files. The installed files and the owner's saved data have loose bounds (LIVE_KB 8,500 with no saved data: 7,675 KB; REAL_KB 12,000 -> 14,000 with it: 12,160 KB, met by the saved data's growth alone), and every dry run's memory after login is listed at the end of the test run.

### Fixed
- Timed quests (the owner: Trial at the Field of Giants "is already failed before I was told to start it and there was no urgency given on it"): a timed quest running has its steps first, ahead of holds, visits and "near you" rules, with the time left in its title ("(20 min left!)"). A failed quest's steps give way to "Take <quest> again" at its giver; a failed escort is skipped, said once (its NPC takes a long while to come back).
- A quest giver who isn't there (the owner: "if the pickup isn't here it's not worth waiting for"): by the giver's spot 45 s without talking to them or taking the quest, their quests are set aside 10 minutes (30 for an escort's NPC), said once; talking to them brings them back.
- Items a quest on your route wants within 4 levels stay off the bag cleanup, the vendor list and the AH sell list (the owner, sent to hunt a Blood Shard after vendoring every one); the vendor list never checked quests before.
- Skip on "Make this inn your home" sticks (the inn rule's memo gave it back).
- The items-needed-soon list kept as flat number arrays (a table per route quest was ~160 KB at login).
- The plain-vs-packed dry run test's differences (row clicks 75 vs 73, the guide's step at the skip, the Next box's rows) were sliced searches pausing on the PC's own clock; both runs now use a clock that stands still (dryrun run(unsliced=True)), so every search ends in one go. Not a packing bug: nothing players see.

## 0.29.32 (2026-12-05): quests carried, escorts, the hearth, the stutter

### Fixed
- Quests carried (the owner, level 20 with 33-36 quests in his log: "I've been picking up a lot of quests and either not doing them or not handing them in"):
  - A quest whose objective is a place (a well to cleanse, an area to explore, where an escort ends) had no step between accept and hand-in, so nothing sent you there and its chain never opened (Winterhoof Cleansing, 14 h in the log). The data ships each one's place (ns.qdb.trig) and the guide gives it an objectives step there: 138 quests.
  - A finished quest's hand-in in or just outside a capital comes first when you're near (700 yd, at most 1,400 yd added): the play-through's Tauren carried A Recipe For Death from 12 to 45 past Undercity five times. About +0.2 h to 60 for Horde.
  - A camp's quests together (the owner: Tribes at War "can definitely be bundled with the 60 tusk quest"): before a camp is worked, a quest on the same mobs whose kills are open at your level is taken first if its giver adds at most 600 yd and the log has room; its objectives join the step. 170 route pairs.
  - A quest gone gray that still pays 60-80% of its XP (7 levels under you or fewer) stays routed and isn't offered for dropping; a skipped quest is offered for dropping.
- Escorts (the owner, walking Gilthares Firebough: "im on a patrol quest and it's asking me to hearth"): no hearth, flight or boat while an escort taken in the last 15 minutes is under way. An escort or a place quest isn't ready to hand in until the game says so (it read "Hand in" as soon as it was taken); a failed quest never is.
- Before a long trip, a finished quest's hand-in within 600 yd comes first (the owner: "hand it in at ratchet and then hearth"; "and you need to run back").
- Inns (the owner: "it needs to be a tactical usage"): "Make this inn your home" only at the inn you're at, when the route will leave and come back near it from 1,500+ yd away within 2 h and the hearth saves 2+ min with the stone ready; never before your current home has had its use while the route still goes near it. Play-through: binds never hearthed from 11 -> 3, hours to 60 within noise. Hearths to your home are counted on it.
- Stutter while questing (the owner's profiler at 20 in the Barrens with 36 quests in the log, the guide peaking at 77 ms and Goldfang at 34 ms: "the stutter seems to happen after I kill a mob or loot it"). Measured in the dry run's new camp (run(camp=True): the owner's log, ten kills, each with its target, fight, credit, XP, loot and bags), 0.29.31 before -> after:
  - Map and minimap lines: a walked route (Paths.lua's search) not worked out yet was searched at once, for each leg whose ends had moved: after a kill as the steps' spots moved, and every few yards. That was the worst frame (~5-8 ms a leg; 8 legs at once when every step moved). Now it's searched a frame at a time with the walking map's searches (ns.WalkLater, 2 ms a frame), the straight line meanwhile, drawn again once found. Its open list is two arrays, not a table per square, and a square's place is worked out once, not in every distance.
  - The guide's redraw when a pass ends (Next box, arrow, buttons) runs on the next frame, not on top of the pass's last share.
  - The pass after a fight waits a second, as after any other event, so the loot that follows is in the same pass: 23 passes -> 13 in ten kills.
  - The Next box's own redraw 2 s after money, bags or XP is skipped when the box was drawn since, and waits up to 2 s for the guide's: 44 redraws -> 23.
  - The target button and row are no longer rebuilt on each target change or raid mark (their macros don't depend on either since the star line above); a target change lights the row only.
  - Nearest vendor, repairer and mailbox: the walked answer kept for where you are is given before looking through every spawn (each loot changed your bags, so the restock line asked again).
  - NPCs and objects decoded once a redraw, not once per ask (ns.QBatch: nothing kept after, so no memory and nothing out of date); the nearest spot of a mob made once, not a table for each nearer one; a character's ruleset found without a new string per saved row.
  - Worst moment ~7.4 -> ~2.3 ms, the camp's work -19%, memory made for the collector 93 -> 61 MB over the ten kills (two minutes). The speed check against 0.29.30: questing in a camp -13% (Orc 19), -25% (Human 12), -7% (level 60), every other moment within its limits. A vein's tooltip costs ~0.05 ms, first look or not: not a cause.


### Added
- Speed check: each leveling character also quests in a camp with a full log (dryrun run(camp=True): up to 36 quests near your level, the zone's first, objectives as Forever writes them, ten kills with target, fight, credit, XP, loot, bags and a vein's tooltip; timers when due). Its work and its worst moment are checked as walking's are. run(camp_quests=[...]) plays a given log; camp_detail=True adds the cost by handler (Lua, game and widget calls, memory made, each one's heaviest call's functions).

- /gf check (Details > Settings > Help > Check everything works): quests ready to hand in, quests carried 5+ hours of play, quest items in your bags for no quest in your log.
- The play-through: kill time from game data by class (wowgold/killtime.py: mob health and damage by level from the bundled database, class stats and gear, eating and drinking), quests carried and finished ones kept by their hand-in, homes set and hearths taken from each. Routes built are unchanged.

## 0.29.31 (2026-12-05): from play

### Changed
- Minimap quest spots (the owner, in game: "The mini map dots is weird and confusing"): with the guide on, only the current step's quests show their spots, as small orange dots (7 px), not every quest in the log in the log's yellow marker beside the route's yellow step dots. Hand-ins and quests to pick up keep their icons; the world map keeps every quest's spots.

- Flights (the owner at Tal in Thunder Bluff: "This says fly to the barrens but there are multiple paths"; "other addons highlight or point to the right point on the map"): a flight step names its flight point as your flight map lists it ("Fly to Crossroads"; without the game's name, the zone and the flight master who lands you), and while the flight map is open a pulsing gold ring marks that flight point (the newer map's pins or the older one's buttons; its own frame over the pin).

### Fixed
- Target star (the owner: "targeting isnt adding the star anymore"): the target button left the star out of its macro while the target you had when it was made wore the star, and a macro can't change in a fight, so the next mob got none. The button, the target row and the bar macro now always clear the mark, then set the star.
- What's new says its version in the title; the label at the top right was drawn under the title bar.
- Inn (the owner: "I was just told to make my inn at camp taurajo, and now its saying cross roads with no useage of the stone in between"): the home was kept under the first area of several on its map (Camp Taurajo as 1717, not the Barrens' 17), so "your home is in this zone" never held and every inn in the zone was offered. The home's area is the guide's own for its map now, set right on every read for homes already kept that way.
## 0.29.30 (2026-12-04): the stutter

### Fixed
- Review of everything since 0.25 (the owner: "Do 1 and 2"; four reviews: the guide, the map and arrow, the gold side, the companion), each finding checked in the code first:
  - Guide: closing any trainer's window marked the profession training stop done and never suggested it again; now only that trainer (its NPC id) or, unknown, one that teaches professions. While a pass ran a frame at a time, the bags stopped keeping route quests' items, the cleanup could offer a quest the guide sends you to, and Held / Also here / class "now" blanked; they read the steps on show. A dungeon run's leftover hand-ins (gray or far) kept event and reputation plans off and called off the visit to their town. A town visit's stops and a special step within 40 yd (flight path, item to use, vendor) now take over from the held step, as does training before a long trip. Arriving in town, the visit's second ordering no longer repeated "In X: stop 1 of N" in the reason or left "(for later)" and early notes from the first. The hold's re-pass flag is reset when a pass is replaced or errors. Travel's stand-in walks are keyed by where they start (a dock's walk stood in for yours).
  - Map and arrow: the arrow's 20-a-second tick is protected (an error said once); a target's way searched from somewhere else over 20 s ago isn't followed while the new one is searched; a walk search that errors answers "nothing found" and says so once (its askers waited for ever); the leg from you is kept for 2 maps (the world map's and the minimap's threw each other's away); the minimap route follows Route on the map, not Minimap pins; a party's ways still being sent stay; a secret facing or XP isn't used.
  - Gold side: Mount money counts what you make or spend after login (the companion's figures are from your last logout); the Minimap button setting shows without Goldfang Guide; What's new shows every version since the one you last saw (newest first, 9 lines, then a pointer to the changelog), and Skip on the welcome marks it seen; the gather bounty only where gathers are counted; /gf reset centers Details again; a shift-clicked link goes only into a prompt that asks for one; the farm suggestion is kept 10 s (tooltips asked on every hover); the arrow to a node, trainer or corpse without Goldfang Guide says where in chat.
  - Companion: a Goldfang from before the guide's own folder (0.25, the companion's update of it off) gets its guide data in Quests.lua again (it was dropped); the dry run's rollback includes GuideData.lua; an update waits for the hourly run to finish, takes the one-at-a-time lock back if the installer fails, and stops retrying a version after 3 failures (Check for updates still can); a silent install waits for the old program to end (GoldfangCompanionAlive); the addon not put in the game folder is said in the window; share.json is written whole (a read mid-write made a new install id); a new install id still sends the old leaderboard ids as off; the dashboard button comes back if opening fails; an update that adds files says to restart the game, not /reload.
  - The rest of the review (the owner: "fix all"): the way-on-foot search keeps its heap in two arrays (a table per entry was thousands of tables a search for the collector); a quest-starting item in your bags or a profession learned makes the next pass a whole one (light passes left the step skipped for up to 2 minutes); Class quests first stays on while class quests are held for a camp over you; a quest handed in counts as done for 5 s before the game marks it, so its follow-up offered at once is auto-accepted; a try-out update address (update_url) keeps its own manifest issue time, so Stable's isn't refused after; the leaderboard name messages say A to Z letters (no accents). Checked, no change: an owned auction's buyout is per item (the owner's saved auctions against the price feed).
- Trainer window on Forever: its client gives a line as name, kind, icon, level (today's game), not Classic's name, rank, kind. Every list recorded there was keyed "Battle Shout|available": one row per spell and kind, its ranks lost, and "nothing to learn here" never seen. Read in either order now, the rank taken from the same spell's rank it needs first ("Holy Strike (Rank 1)": Rank 2). Rows recorded the old way are dropped in the addon and never kept or shipped by the companion (a part list stopped the full Classic one filling in: the play-through's Human warrior went 14 levels between trainer trips, now 5 at most). The play-through trains spells a list names without ids (it stopped at the first trainer).
- Stutter (the owner's profiler, Goldfang spiking while walking). Measured in the dry run with real map positions (dryrun.run(real_map=True)), 0.29.29 against this:
  - Minimap route: every leg was worked out again each second as you walked (the learned way's search and smoothing), about half of Goldfang's time. Legs between two steps are kept while the steps stay put; the leg from you is redone after 15 yd or when the next step changes.
  - Nearest vendor, repairer, mailbox, ammo and food: every spawn of a kind was placed with two map calls and sorted, for each kind, on each look. Now your position is read once, the spawns' world places are kept, and only the 8 nearest are kept in order. The restock line is kept 2 s while you're within 30 yd and your bags, money and gear haven't changed.
  - Map to world: a point's world position is a sum from the map's corners (asked of the game once a map), not a game call and a new vector each time.
  - Camps: an area not among the last 4 had the camp check read through every NPC in the quest data again. A one-off index from camp mob name to NPC ids replaces that scan (~280 KB). The guide's first pass at login: ~285 ms to ~145 ms.
  - Guide: each pass works out 8 steps, whoever asks, so the map and minimap read the cached steps and never start a pass of their own (a pass for the Next box's 3 left the map's 8 short, and the map made a whole pass in one frame every second). The "near you" rules look at the 8, as the play-through always has (limited to 3, a Human took 1.6 h longer to 60), so the game now matches what's measured. Gold-to-come is worked out once per route read.
  - Next box redraw: 8.3 ms to 1.9 ms; the redraw when a pass ends: 6.8 ms to 2.3 ms.
- One route for the arrow, the world map and the minimap (the owner: "why arent the minimap, main map, arrow, and route all not using the same path?"). ns.GuideWay works out each leg once, in the arrow's order: learned way and doors (Paths.lua), round camps well over you (Danger.lua, new for the lines), else on foot by the walking map. Legs are kept 30 s while their ends stay put. The leg from you is the arrow's own terrain search (ns.WayTerrain, split from Arrow.lua's terrainVia), so the world map no longer starts a second search for it; it is redone after 15 yd, or once that search lands. During a minute's walk with the map open: 1 walk search for the lines (shared with the arrow) instead of 6.
- Trim and consolidate (the owner: "Let's trim and optimize. Look for other methods like the pathing where the same processes can be consolidated"). Measured in the dry run with real map positions:
  - One walk search per spot (Walk.lua): the guide's travel times and the nearest vendor/repairer/mailbox/ammo/food each searched from you again. A search depends only on the cell it starts from, so it's kept (2 at most, 30 s after last asked) and carried on as far as each question needs. Answers identical to a fresh search (test against the old one on random questions). A minute's walk: the walk searches' frames 117 -> 22, their time ~320 -> ~48 ms. Its heap is two arrays and its done cells are marked in place (no table per entry, one table not two).
  - Camps (Danger.lua): the arrow's way round, the hold and the in-the-way list each kept a table per camp. Now each area is parsed once into arrays, the last 8 areas kept; a camp's table is made only when words or a hold's reason need it. The camp-name index holds a lone id as a number.
  - Sell list (Plan.lua SellFromBags): looked through every priced item (~15,000, unpacked) twice per guide pass to find what's in your bags; now it looks up what's in your bags. The tracker's summary after a guide pass: 11 -> 2 ms.
  - Nearest service places: only your continent's and your side's are kept (6 values each, not 7).
  - Decoded spawns kept: 500 (3,000 filled to ~0.9 MB at login).
  - Travel walk caches: they gained an entry every 100 yards for the session; past 128, expired ones go.
  - Memory after login (owner's data): 13,034 -> 11,671 KB; at level 60 13,828 -> 11,803 KB. After the dry run's whole session: 16,176 -> 13,729 KB (level 60: 16,750 -> 13,806).
- Dry run: real map positions are the default (run(real_map=True)); the memory tests now hold with them.
- Leveling route: a zone waits until most of what's left there is open (journey.ZONE_WAIT 0.4; the owner: "do 2", the 25-40 dig: Desolace crossed four or five times at 31-33 and come back to at 36). Its value counts half while the quests it has within 5 levels past what you can take are over 40% of what's left there for your level and those. Every way built and played to 60 (warrior), the best adopted (route_explore adopt): group Orc 121.6 -> 120.2 h, Undead 121.0 -> 119.5, Tauren 122.2 -> 120.7, Troll 121.6 -> 120.2, Human 118.1 -> 115.7, Night Elf 119.9 -> 118.4, Dwarf and Gnome 121.8 -> 115.7; solo Orc 154.8 -> 151.1, Human 146.5 -> 145.7. The Human's 25-40: 37.8 -> 33.0 h. The same build with the rule off peaks at 122.9 / 120.0 (group), so the gain is the rule's.
- Minimap route (the owner: "can the minimap be lines between dots and fewer dots? ... hard to see nodes for gathering"): thin lines cut at the minimap's edge and a dot only at each step, not a dot every few yards.

### Added
- Release tracks (the owner: "they can self opt in but give a reasonable notification on what that means"): Stable (latest.json, everyone, as before) and Early (early.json, test builds). Companion Settings > Get test builds early shows what that means (less testing, report on Discord, can turn off, keep your build until Stable catches up) before turning it on. Testers take whichever track is newer (updater.check_track; each track remembers its own newest manifest). publish_companion.py puts a build on Early, `--promote` moves Early's build to Stable (same file, signed again; never backwards), `--stable` does both at once, `--resign` re-signs both. The fixed download links follow Stable.
- Release notes with every update (the owner: "I see you're not providing notes with the releases"): publish_companion.py puts the version's What's new lines (ns.WHATS_NEW) in the signed manifest and refuses to publish without them, or with one over 90 characters (`--notes=` overrides). The companion keeps them and lists them under Check for updates ("What's new in 0.29.30:"), and the updating notice names the first.
- US English for everything players read (the owner: "I'm based in the US now please use US English"): leveling, canceled, gray, color, center, license and the like in the addon's screens and messages, What's new, the companion's window and share settings, the website and dashboard, the guides and docs. Internal names (the `levelling` route key, `grey` in code, database columns, the game's own text such as Blizzard's "Auction cancelled" mail subject) stay as they are; `/gf path leveling` already worked.
- The build server's committed release data lives in release-data/ (was release/: run from source, wowgold.addon installs resource_root()/release as the companion's packaged quest data, so the snapshot would have gone over the owner's own each run).
- Speed check (tools/speedcheck.py; the owner: "add the laggy build check"): this build's addon and the last published one played in the test client on today's data (Orc 19 Barrens, Human 12 Westfall, a new character, level 60; login, every view, a session's events, two minutes' walking with the minimap and with the map open). Work is counted in Lua instructions (dryrun run(count=True); the slicing clock runs on them too), so it's the same every run and on any PC. Fails on a play moment 20% and ~2 ms slower, a walking frame 25% and ~0.5 ms heavier or over ~8 ms, or memory 400 KB / 4% up. build_companion.py runs it (dist/speed-<v>.json); publish_companion.py won't publish a failed build, re-checks if the addon changed since, `--slower-ok` overrides; a publish makes that build the one to beat (tools/speed_baseline.json). 0.29.30 against 0.29.29: 42–54% less work in every case; 0.29.29 against 0.29.30 fails (91 problems, a map-open frame of 8.3 ms).
- Play-through: ns.WorldReset with its other resets once its maps get their places (the map corners and service places kept since login).
- Dry run: `real_map=True` places each map in its own box with CreateVector2D. By default every point is in one spot and nothing is placed, which is why these costs never showed there. With real positions, memory after login is ~13 MB with the owner's data, against a 12 MB budget measured without them.

## 0.29.29 (2026-12-04): the step holds while you walk

### Changed
- Guide: the step you're walking to holds (ns.GuideStepHold). The order is decided again only at a step's boundary: the step done or skipped, your quest log changed, a level, a new zone, or a decision of yours (GuideInvalidate; not the walking pass, GuideRefreshLater), or someone to talk to within 40 yd. The "near you" rules (a hand-in or a quest to take close by, the camp's shortest way round, an inn to make home) had re-ordered the steps every 60 yards walked. Played to 60 with the guide asked again a third and two thirds along each walk of 300+ yd: an Orc's step changed mid-walk 42 times before, 21 after; time to 60 unchanged.

### Added
- Play-through: GF_WALK_CHECK=1 ("changed mid-walk"), homes set and hearths used counted, and GF_TRAVEL_TUNE to compare the inn and hearth rules. Binding where the area's next hand-ins are, a least saving for the hearth and an hour's look-ahead were each measured slower (0.2 to 0.9 h to 60) and stay off; Travel.lua keeps them as options.

### Fixed
- Play-through: after its first bind the test client named both your inn and where you stood "here", so the guide took you as home everywhere and never asked again: one home in 1-60 (17 for an Orc once fixed).

## 0.29.28 (2026-12-04): two layers, your dashboard, a minimap button

### Added
- Minimap button (MinimapButton.lua): click for Details, right-click for Settings, drag round the edge; Settings > Display > Minimap button hides it. A plain button on the Minimap frame, so button bags gather it.
- Minimap: the guide's route as a trail of dots inside the minimap's circle (the world map's legs, cached a second; ns.DrawMiniRoute).
- Companion: **My dashboard** for everyone (companion.DASHBOARD on; GF_DASHBOARD=0 hides it): your numbers on goldfang.gg beside everyone's, as charts, with your history day by day and a map of where you've walked (server/dash.py, tools/dashboard.js).

### Fixed
- Dashboard: "Your auctions, the last 30 days" counted every sale ever (a sale's day is an epoch second; it was compared with a day number).

### Changed
- Windows: two layers. The Next box never steps aside; its Open is **Details** (at Today) with a gear for Settings. Today and Plan are Details' first pages (the goal card on Today); the middle window that opened in place of the box and folded back with "-" is gone. `/gf` opens or closes Details; an old open middle window opens Details at Today once.
- Travel: fly, hearth or walk is weighed on the same footing (both sides' walks worked out, else both straight lines), and the choice shown for a step's place sticks until another way is 60 s quicker or can't be done (ns.TravelPick, SWITCH_SECS). It flipped between "Fly to The Barrens" and "Hearth to The Crossroads" every few seconds at Orgrimmar's flight master.
- Map: a dark line under the route line, so it reads on light maps (gold on the Barrens' gold was invisible).
- Companion: "Update now" is **Refresh now** (Last/Next refresh), "Update the addon" is **Reinstall the addon** with a line saying what it does, the status reads "Prices and plans up to date"; "Check for updates" alone is about new versions.
- Docs: the player guide and the beta guide give the click for Check everything works and Report a bug (Details > Settings > Help) before the command.

## 0.29.27 (2026-12-03): less memory for the route

### Changed
- Guide: the route keeps no steps for another race's starting zone or another class's quests (every pass skipped them, a quarter of the route); the guide still knows their quests (inGuide, inClass, the first step's kind, the chains; acceptAt false where the first accept was one of them). Each step's quest, leg and kind are one number (kq: quest * 8192 + leg * 4 + kind), one array of 4,096 fewer. 83-84 KB less at login (dry run, fresh install: Orc 1 7,010 -> 6,927 KB, Human 30 7,308 -> 7,224, Orc 30 7,298 -> 7,214).

### Fixed
- Guide: the grind check (GrindDue) counted another class's quests as the next quest to wait for. Played to 60, Orc 123.7 h and Human 118.9 h, both unchanged step for step.

## 0.29.26 (2026-12-03): quest items you can't use yet, the map's route line

### Fixed
- Guide: an item in your bags that starts a quest is a "use it" step only once you can take the quest: its required level, the quests before it, your class and race (ns.QuestEligible), and no more than 5 levels over you (ns.GuideCanTake). Note Scrap (The Offering Stone, level 23, needs 20) was a step at 18, and the game wouldn't use it. Played to 60: Orc 123.7, Scourge 122.3, Human 118.9 (+0.2), Night Elf 120.5 h (+0.3), the play-through no longer starting such quests early.
- Map: the route line's legs go the way on foot where you haven't walked them: the walking map's way when it's 1.25 times the straight line or more and the leg is 120-3,000 yd, as the arrow's (Walk.lua's search a frame at a time, one leg after another, kept by the ends' 50-yard squares; the line straight till it's found, then drawn again). It was straight point to point while the arrow went round.
- Map: the next steps on another map are drawn where they fall on the one you're viewing (ns.MapPosOfWorld: a map's world corners), a city's on its zone's, the next zone's on a continent's; the line starts at you when you're anywhere on that map, a city in it too. Each map had drawn its own steps only, so the line was in pieces or missing.

## 0.29.25 (2026-12-03): quicker route

### Changed
- Guide: quests are offered up to 5 levels over you (RED_GAP 4 -> 5; the planner's copy in routetime too); their objectives still wait until their mobs are within 2 levels. Played to 60 (warrior): group Human 122.7 -> 118.7 h, Night Elf 122.2 -> 120.2, Orc 124.7 -> 123.7, Scourge 123.3 -> 122.3; solo Human 146.4 -> 145.4, Night Elf 145.4 -> 145.5, Orc 155.6 -> 153.7, Scourge 153.5 -> 151.1. The longest gap between trainer visits grows by about a level. 3, 6 and 7 were measured slower.
- Guide: a quest to take within 300 yd (was 150) comes before a step 600 yd or more off (TAKE_NEAR).

## 0.29.24 (2026-12-03): clicks, not commands

### Added
- Next box: a row for a plan leading the guide (a dungeon run, an event's guide, a reputation plan, class quests first): "<name> · click to stop", a second click within 10 s stops it ("Click again to end your <dungeon> run"), as Drop does.
- Next box: "Staying in <zone> · click to follow the route" while you've kept the guide in a zone; "Arrow: <who> · click for the guide again" while the arrow points at a trainer, vendor or node instead of the step.
- Next box: "<dungeon> is at its best now · click to plan the run" (not with Dungeon quests off) and "<event> is on · click to follow its guide", the context row's last choices (only when nothing else needs the row).
- Details > Professions: a rank ready to train is clickable: the arrow to the nearest trainer of it.
- `/gf dungeon` takes the usual short names: rfc, wc, dm/vc, sfk, bfd, stocks, gnomer, rfk, sm, rfd, ulda, zf, mara, st, brd, lbrs/ubrs, dme/dmw/dmn, scholo, strat.
- Details > Gold: "Watch an item" row: a box takes a name or a shift-clicked item (bags, chat link); the watch command's lookup moved to `ns.ItemFromText` for both.
- Details > Settings > Help (a new category; the Details window 540 -> 560 px tall for its sidebar entry): Report a bug or an idea, Check everything works, What's new, The tour, What Goldfang has learned.
- Details > Settings > Display: "Bags row always" (what `/gf bags` toggled).
- Details > Guide: "Find the nearest" (repair, innkeeper, flight master, your class trainer, mailbox, food and drink, bank, auction house): a click points the arrow there.
- Market: paused hold flips have a "Turn hold flips back on" row.

### Changed
- No commands in the Next box, the step reasons, the arrow's hover or the guide's Settings text: the reasons drop "(/gf dungeon stop)", "(/gf class stop)", "(/gf stay to follow the route)" and "(/gf cleanup)"; skip tooltips point at Details > Guide > Undo the last skip; the arrow's hover at Details > Settings > Display > Arrow; the Drop row says "(N more after it)". The gold side too: the budget line, AH and crafting texts say "your reserve" or point at Settings; the tour's Help card, the welcome and the first-login chat line point at Report and Settings > Help.

## 0.29.23 (2026-12-03): dungeon-only objectives, auto-accept by level

### Fixed
- Guide: with Dungeon quests on, a dungeon quest whose objectives come from nothing out in the world (a boss's drop: Arugal Must Die's Head of Arugal) waits for its dungeon's run, as one whose outside mobs are all elite already did. The route's step pointed at the quest giver, the only place it had; the run's step says "In <dungeon>" and points at the entrance.
- Auto-accept: takes a guide quest only when the guide has you take it now (an accept step of it on your path that's yours now, or in a dungeon run, event guide or reputation plan you follow; a quest the route has no accept step for as before). It took any quest on the route: Arugal Must Die (level 27) at 18, talking to its giver for the quests due there.

## 0.29.22 (2026-12-03): class quests list, class quests first

### Added
- Details > Class quests: your class's quests on the route in its order, each with its level and a state: done, now (a step of it is yours to do now), in log, at N (the level the guide offers it at: 2 under its level, 3 under below level 10, not under its required level) or later (an earlier part first); where to go for the ones not done.
- Class quests first (that page's toggle, or `/gf class`, `/gf class stop`; per character): every class quest step you can do now goes ahead of the route and of a planned dungeon run, the ones within 300 yd first, then in the route's order; a trainer right here stays ahead. It turns itself off once none is left for your level, and says so in chat. Reason shown: "your class quests first (/gf class stop)".

### Changed
- Memory: the service NPC lists (repair, food, flight masters and so on) are decoded with your side's and both sides' NPCs only, not the other side's (class trainers still all); the guide's route keeps each quest's first step kind only where it isn't the accept. A fresh install after login: 7,219 KB to 6,984 KB (the dry run's limit raised to 7,400 KB).

## 0.29.21 (2026-12-03): dungeon run leftovers

### Changed
- Dungeons: once a planned run's own part is done (no quest inside left to take or do), its remaining steps (hand-ins elsewhere) are placed as class-quest steps are: after a route step within 300 yd of the NPC, else with the route's steps in that zone, else after the place you're at, on another continent when the route goes there. They were all first, so after Ragefire Chasm a player in Tirisfal was sent back by zeppelin for three hand-ins. The run ends by itself once they're handed in; reason shown: "from your <dungeon> run, on your way".
- Dungeons: chain quests kept per dungeon guide cut from 12 to 8 each way (memory headroom; trims the level 60 dungeons, the Alliance Deadmines and Uldaman).

## 0.29.20 (2026-12-02): dungeon quest chains

### Fixed
- Dungeons: each dungeon guide includes the chains its quests are in: the quests before them (all of `pre`, the first of `pre1`) and after (`next`), up to 5 each way and the nearest 12, your side's, takeable by the top of the dungeon's levels and no more than 10 under its lowest, each follow-up at most 5 levels over the one before. Ragefire Chasm had Hidden Enemies' part inside but not Thrall's part and Lieutenant's Insignia before it (so it was never offered) nor the two hand-ins after.
- Dungeons: a chain quest's objectives outside the dungeon are steps of their own (`C` in the guide data): shown and pointed to where they are, not "In <dungeon>", and they don't make a quest count as a dungeon quest.

## 0.29.19 (2026-12-02): arrow, training, /gf why

### Added
- Guide: `/gf why` saves a snapshot of the guide's state (position, level, quest log with objective counts, completed quests, settings, skips, flight paths, hearth, spells to train, next 8 steps with reasons) to the saved file, last 5 kept; never sent.

### Changed
- Guide: training goes first when your class trainer is within 500 yd and the route's next step is at least 3x as far (or on another continent); the flight or boat out goes after it. Play-through to 26: one long trip back to a trainer instead of two, same longest gap (6 levels).
- Sharing: the install token is stored encrypted with Windows DPAPI; a plain one is sealed when first read.
- Party sync: party members' routes are dropped 14 days after they were last sent.
- Companion: the old save file's migration is parsed as data, never run as code.

### Fixed
- Arrow: walked-route points within 50 yd of you, or behind the one nearest you, count as reached; beside a route, the line from you may stray by your distance from it, so you walk on beside it rather than across to it.
- Bug reports: race and class were always blank (a Lua `and` kept only the first return value).

## 0.29.18 (2026-12-02): security review
Security review of the addon, companion, website and share server.

### Added
- Companion: a link to a personal dashboard on goldfang.gg (testers only; off for everyone else).

### Fixed
- Companion: the window's JS bridge answers only allow-listed calls from its own page; dropped files and links no longer open in it.
- Updater: the downloaded installer is re-hashed (SHA-256) just before it runs; an update manifest older than the last one seen is refused.
- Sharing: an in-game sharing choice can't be dated ahead to override the one made in the companion.
- Auctions: sale and expiry results are read only from auction-house mail, not player mail made to look like it.
- Target and item buttons: names put into their macros are reduced to one line and length-capped.

## 0.29.17 (2026-12-02): 10 to 15 hours quicker to 60
New leveling routes for both factions.

### Changed
- Route planner: kill XP computed at the mob's level vs the player's, as the game and the play-through do (was quest level for both, ~60% high), so routes no longer take under-level quests and run out at 59.
- Route planner: routes are planned and checked on the quest data shipped with the release (the data the in-game guide decides by).
- Route: play-through hours to 60: Orc 123.6 (was 138.1), Undead 124.1 (137.4), Human 124.5 (134.1), Night Elf 124.0 (135.4).
- Route: solo (Group quests off): Orc 157.7, Undead 157.0, Human 149.2, Night Elf 149.4 h; 4 to 10 h quicker.

### Fixed
- Next box: the "beside you" step and arriving-in-town ordering are applied on the first pass, so the first answer no longer changes a moment later.

## 0.29.16 (2026-12-02): no more stutter

### Changed
- Route planner: plans the leveling route slightly past level 60's XP so it doesn't run out at 59 (takes effect once the route check accepts such a route).

### Fixed
- Guide: next steps recomputed only for steps that can still change (3-7 ms), not from route step 1 on every quest kill and every 60 yd walked (0.25-0.5 s freeze from level 40).
- Guide: full passes (after a hand-in, accept or level-up) are spread over frames at a few ms each; the shown steps stay until the new ones are ready. Verified over two play-throughs (~4,100 steps).
- Guide: nearest trainer/vendor on foot and travel planning search the walking map a couple of ms per frame and refresh after 100 yd moved (was 25 yd; up to 130 ms at once).
- Next box: an on-the-way hand-in no longer jumps ahead of a next step that is itself a hand-in right beside you.
- Target button: names the nearest mobs your quests need within 300 yd, as the row under the Next box does (was quest-log order, map-wide; near ones could be left out).
- UI: What's new and Welcome windows raise to the front with a solid background (another addon's window drew through them).

## 0.29.15 (2026-12-02): Alliance route, unplanned objectives

### Changed
- Route: new Alliance route on the newest quest data: play-through 5 h quicker to 60 for Human, 3.5 h for Night Elf, ~9 h quicker solo (Night Elf reaches 25 slightly later).

### Fixed
- Route: objectives the route was planned without get a step just before the hand-in (Kits and Cats, Meet the Elders, 11 others); they and their follow-ups had stayed in the log (+7-10 h to 60).

## 0.29.14 (2026-12-02): WoW Forever's dungeons

### Added
- Dungeons: guides for Forever's own dungeons (Hall of Thanes, Ruins of Lordaeron, Excavation Site: Wetlands, City of Dalaran, the Drowned City, Krol'dok Stronghold, Alcaz Prison, Blackmaw Hold).
- Dungeons: each Forever dungeon guide has its entrance, best levels and quests in order (pick-ups, run, hand-ins).
- Dungeons: quest givers/hand-ins that stand only inside a dungeon (47 NPCs, 17 objects, Classic dungeons too) are placed at its entrance, "(inside Alcaz Prison)"; they were unplaced.

### Changed
- Selling rules: which items exist on Forever is taken from the quest data and the auction house only.

### Fixed
- Dungeons: Forever dungeon quests count as dungeon quests (were open-world; the Horde route, solo too, had A Lost Memento, which starts from a Blackmaw Hold drop); excluded when Dungeon quests is off.

## 0.29.13 (2026-12-02): one checked route for everyone

### Changed
- Route: every player follows the release's route (played through to 60, kept only if not slower); the companion no longer replans hourly when the quest-data addon is installed (5-9 h slower).
- Route: own quest times, drops and prices still go into the quest data built locally; only the route is fixed.
- Route: the list of quests not in Forever ships with the release, so they stay excluded whichever addons are installed.

### Fixed
- Updater: every update installs its quest data and route into the game (was first install only, leaving players without the quest-data addon on old quests and route).

## 0.29.12 (2026-12-02): the way round, quests really in the game

### Added
- Arrow: when the walk is at least 25% longer than the straight line (mountain, cliff, lake), points along the walk, says "the way round" and gives the walk's length; recomputed at most every 2 s.
- Guide: records who gives and takes each quest, and where, as you play (local only), to fill quests the data has no giver for.

### Changed
- Walking map: inhabited spots cut off from the land round them are joined where 200 yd or less away (lift tops, walkways, ramps); service NPCs off the main ground 18 -> 2 of 1,132.
- Route planner / Play-through: walking follows terrain (per-zone walk vs straight-line ratio over a lattice from the walking map); play-through hours to 60 rose ~9 h on every route.
- Route: the Completionist route is always the newest build (every placeable quest; no time comparison).

### Fixed
- Route: quests not in Forever excluded (the quest data's own Forever list: Classic Era, not Season of Discovery, plus placeholders): 2,632 quests, ~30 per side at 50-59 (Hinterlands, Feralas Missions).
- Route: quests with no starter in the data use the item the game's item table says starts them (554 items; The Old Key, Farholde Scouting Report, Memories of Rockard now placed).
- Route: an item found inside another item (Ship Schedules in a Pirate's Footlocker) is placed by what drops the container.

## 0.29.11 (2026-12-02): fights at your level, the real walk

### Changed
- Guide: objectives wait until you're within 2 levels of their mobs (count-weighted level of mobs near the quest level, or the quest level if higher); step says "come back at level N (its mobs are level N-M)".
- Guide: mob level for that excludes friendly talk-to NPCs and Forever's level 9999 ones (e.g. Harpy Raiders now at 14, not 12); quests can still be picked up early.
- Route planner / Play-through: fights at the mob's own level: fight and rest +20% per level over you (-5% under), occasional deaths from 3+ over, game XP for the level gap (was always a mob 1 level under).
- Walking map: built from Forever's terrain (too-steep ground is a wall, deep water a swim, open sea and lava excluded), joined by lifts and guard/escort paths (tunnels, bridges, streets).
- Guide: trainers and other services are the nearest on foot (from the Barrens' edge: Razor Hill, 1,944 yd walked, not Valley of Trials, 848 yd straight / 2,825 walked); walk vs fly decided on the walk.
- Route: new Alliance route (warrior play-through: Night Elf 118.2 -> 115.6 h, Human 117.5 -> 118.2 h; solo Human 141.3 -> 137.9 h, Night Elf 141.5 -> 138.7 h).
- Route: the Horde keeps its route (the new one was 5 h slower).

### Fixed
- Guide: Forever NPCs with no faction in the data, among a town's NPCs or giving/taking quests, are no longer flagged as hostile camps (135 warnings removed).

## 0.29.10 (2026-12-01): the new routes, for real

### Changed
- Route check: also plays the route with Group quests off; a slower solo route keeps the previous one.
- Route: new Horde route (Orc 114.4 -> 109.6 h, Undead 111.7 -> 108.7 h; solo Orc 159.7 -> 147.3 h, Undead 157.3 -> 144.0 h).
- Route: the Alliance keeps its route (new one slower: Human 106.9 -> 107.9 h, solo 131.7 -> 138.0 h).

### Fixed
- Companion: the route-planner version (part of the route cache key) wasn't bumped, so 0.29.9's routes never reached players; it is now, and the release build refuses a route from an older planner.
- Route: 0.29.4 to 0.29.9 had shipped the route checked on 28 November.
- Guide: "Get the flight path" now requires that path by name on the flight map, or its flight master talked to (was any path in the zone plus Forever's discovered flag; missed Ratchet after the Crossroads).

## 0.29.9 (2026-12-01): a solo route

### Added
- Route: a solo route planned without group and elite quests, used when Group quests is off (was the normal route minus those, so you ground from the mid 40s).
- Route: solo play-through: Tauren warrior 163.6 -> 152.0 h, Orc hunter 164.4 -> 153.7 h, Undead mage 164.5 -> 151.8 h; Group quests on unchanged.
- Route: quests started by an item an object holds (Chen's Empty Keg, The Admiral's Orders, Lonebrow's Journal; 32 quests) and their follow-ups; the step sends you to the object, then to use the item.
- Route: the Completionist route ends with a sweep of every quest its journey left (grayed capital quests, one-step trips, leftover starting-zone quests); quests on no route: Horde 219 -> 42, Alliance -> 53.

### Changed
- Route: a mob-dropped starting item isn't farmed for; if you hold one, the step says to use it.
- Route: 0.29.9 play-through, Group quests on: Horde 1.7-4.0 h quicker (Tauren warrior 116.7 -> 113.0, Orc hunter 117.2 -> 113.3, Undead mage 115.6 -> 113.9, Troll priest 116.0 -> 114.3).
- Route: 0.29.9 play-through: Alliance same to 0.9 h quicker; solo 11-13 h quicker than 0.29.8 on both sides (Human warrior 141.9 -> 129.2, Tauren warrior 163.6 -> 152.4).

## 0.29.8 (2026-12-01): elite items

### Changed
- Route: a quest whose item drops only from elites is an elite quest (asked before adding, excluded solo); 622 quests newly marked, mostly named elites and dungeon bosses (e.g. Ceasing Operations).
- Route: items handed over by a friendly NPC don't make a quest elite.

## 0.29.7 (2026-12-01): training

### Changed
- Guide: a class quest in a zone the route visits later waits until you're there (a level 10 warrior in Mulgore was sent 3,491 yd to the Barrens); 0.3-1.3 h quicker to 60 for most classes.

### Fixed
- Training: the step repeated after training: Forever gives no spell names by id (old GetSpellInfo), so the class trainer was never recognized; names now from newer APIs first, trainer also known by NPC.
- Training: once the trainer window shows nothing learnable, the step waits for a level with new spells.
- Arrow: near a pathing NPC it says "you're on the path they walk: follow it the way the arrow points" (was an unclear "follow it round the other way").
- Target buttons: follow the Next box immediately when it's moved (lagged ~1 s or until the next refresh).

## 0.29.6 (2026-12-01): target buttons

### Added
- Next box: target buttons for each mob/NPC your quests need within 120 yd (the step's first, then nearest); click targets it (with the star if Mark the guide's target is on); the targeted one is lit.
- Next box: target buttons update only out of combat (game restriction for secure buttons); toggle in Details > Settings > Quests and party > Target buttons.

### Changed
- Settings: Goal's Character and Characters list the current character and every one seen on the ruleset, not only those the companion has read.

## 0.29.5 (2026-12-01): quest notes

### Added
- Guide: quest notes under the Next box step for what objectives don't say: targets spawned by killing or using something (with odds, e.g. ~1 kill in 20), escorts, timed quests, items from objects.
- Guide: quest notes derived from the Classic server's open world data, in Goldfang's own words; ~290 quests have one.
- Bug reports: `/gf bug` has a fourth kind, Quest tip; tips become quest notes.
- Sharing: quests players get stuck on (sharing on) are listed for the author, to get notes next.
- `/gf check`: separates errors from this session and from earlier today (earlier in amber with the time); a missing-file error notes that a full game restart (after updating mid-game) clears it.

### Changed
- Guide: across quests, when one quest's target is a named mob and another quest's mobs surround it, the step goes to the named mob first and the rest are "on the way" (rule was per quest).

### Fixed
- Errors: the full error message is kept (only folders shortened); missing-file errors were cut to the file name.

## 0.29.4 (2026-12-01): no leftover files, real herb skills

### Fixed
- Updater: "Binding CLICK GoldfangItemButton:LeftButton ... loaded more than once": pre-0.27 files (old Bindings.xml) in the companion install were copied into Goldfang's folder.
- Updater: the installer clears old files before an update, and the addon is copied from each .toc's file list, so leftovers can't reach the game.
- Professions: herbs in Today's "pick herbs you pass" use the node's real skill (was guessed from item level: Briarthorn (70) at Herbalism 61); one source everywhere: Forever's figure, else Classic's.

## 0.29.3 (2026-12-01): security fixes

### Added
- Security: SECURITY.md describes how to report a security problem privately.

### Changed
- Addon: the AddOns list website link goes to goldfang.gg.

### Fixed
- Party sync: one party member can add no more saved routes than Goldfang sends (300 per map, 3,000 total, per session); data over the cap evicts nothing.
- Companion: the hourly addon check runs Lua in a tighter sandbox (no escape via the registry or bytecode).
- Leaderboards: character ids are keyed with a secret that never leaves the PC; old ids are removed on the next update.
- Website: the leaderboard page loads its script from a file (the CSP allows no inline scripts).
- Updater: the update manifest carries a signed expiry, so a stale copy can't be replayed to block updates.
- Server: installs from one network on the same day count once in shared numbers.
- Server: shared numbers weight each install by days shared and agreement with others (quest gold, prices); outliers get no weight; a shared number's daily movement is capped.

## 0.29.2 (2026-11-30): more in /gf check

### Added
- `/gf check`: reports the game language, which profession window's recipe tooltips have shown this session, and how many gold race messages the party has sent (no names).

## 0.29.1 (2026-11-30): fixes

### Fixed
- Professions: the crafting check works in the newer profession window, enchants included.
- Gold race: never counts you against yourself; a party becoming a raid pauses it instead of ending it; sends less often on joins and leaves.
- Tour: the last card's button reads Done.
- Daily bounty: a streak broken by a missed day shows 0; a session past midnight counts toward the new day's bounty.
- Daily bounty: posts made in quick succession all count for the "post" bounty.
- Trophies: opening Details > Trophies first no longer announces every trophy on the first check; "Saddled up" no longer recomputes the route on every loot.
- Guide: on non-English clients, count-first kill objectives ("1/4 Präriewolf getötet") are worded without the game's "slain" word.

## 0.29.0 (2026-11-30): leaderboards and more

### Added
- Leaderboards: on goldfang.gg, opt-in per character (`/gf board on`, Details > Settings > Money and AH): weekly world gold, gold/hour (3+ h), longest bounty streak, by region and level band.
- Leaderboards: only gold earned in the world counts (quests, loot), never trades, mail, AH or vendor sales of unlooted items; opting out removes you at the next companion update.
- Leaderboards: display names are filtered for links and adverts and reviewed before showing ("A player" until then).
- Gold page: your weekly gold/hour as a percentile of other players in your level band, from shared data.
- Prices: tooltips show the last 7 days' low, high and trend (rising, falling, steady).
- Professions: crafting check on recipe tooltips: mat cost vs sale price, or sell the mats instead.
- Localisation: the guide matches objectives by order and type, and professions are read by id, so German, French, Spanish and Russian clients work.
- `/gf brag`: the week in one line to copy into Discord.
- Tour: four short cards after the welcome window (`/gf tour`).

### Changed
- Gold tracking: money arriving within a few seconds of closing a trade, mailbox, AH or bank window counts as trading, not earned.
- Route planner: the companion's route builder uses the route checker's leveling times (riding from 40, kills slower as you level).

## 0.28.0 (2026-11-30): gold race, trophies, bounties

### Added
- Gold race: in a party with other Goldfang users, the Next box shows each member's world gold this session; chat names the winner when a party of 10+ min breaks up; party addon messages; `/gf race`.
- Trophies: 14 (gold milestones, first sales, profitable flip, good day, bounty streak and more); a card on earning one; Details > Trophies, `/gf trophies`; past achievements counted silently.
- Jackpot: looting an item worth at least max(1g, 10s x level) plays a coin shower and sound.
- Daily bounty: one small daily gold challenge (post, sell, gather or earn in the world) with a day streak; on the Gold page, at login and `/gf bounty`.
- Settings: Daily bounty and Gold race in a party (Money and AH); Trophies and jackpots (Display).

## 0.27.2 (2026-11-30): undercut alerts

### Added
- Auctions: undercut alerts: a login chat line naming undercut auctions and by how much ("Linen Cloth by 4c"); also listed in the Gold page's Selling section.
- Auctions: undercuts compare your listings (as last seen) with the cheapest seen since posting (own scans or hourly prices), only where reposting 1c under stays at or above your floor.
- Auctions: the Cancel tab cancels undercut auctions for reposting; Settings > Money and AH > Undercut alerts toggles the chat line.

## 0.27.1 (2026-11-29): guide data moved to the guide

### Changed
- Guide: guide-only data (route, danger camps, trainer lists, dungeon/event/reputation guides; ~400 KB of 2.2 MB) moved to Goldfang Guide's GuideData.lua; the companion writes both files each run.
- Performance: with Goldfang Guide disabled, Goldfang uses ~1.7 MB less after login (7.5 MB vs 9.2 MB).
- Mount money: a shortfall over 40 h shows the farm that opens near the mount's level and its time ("Easier later: from level 35 ...") instead of a huge number.
- XP pace: time to a level assumes XP/hour rising with level (a level 15: ~128 h to 40 -> ~81 h).
- Gathering: picks the current zone first when it has the node.
- Saved data: AH scans kept for the companion 12 -> 4, gathering log 60 -> 14 days, per-minute and loot logs 21 -> 14 days, live prices 4,000 -> 2,500 items per ruleset.

## 0.27.0 (2026-11-29): the guide as its own addon

### Added
- Guide: the leveling guide is a separate addon, Goldfang Guide (steps, arrow, map pins and route, travel and town visits, dungeon/event/reputation guides, item and target buttons, party sync).

### Changed
- Goldfang: gold features work with the guide disabled (Today, Gold page, AH/mail/vendor panels, Mount money, weekly review, quest tracker).
- Goldfang: with the guide disabled, Settings and the welcome show only what applies, guide commands say where it is, and `/gf check` reports whether it's loaded.
- Learning: play data is still recorded (and shared, if leveling sharing is on) without the guide.
- Updater: the companion installs both folders and removes old guide files from the Goldfang folder.

## 0.26.5 (2026-11-29): farms on your own side

### Fixed
- Mount money: farms picked by the Gold page, Got an hour? and farm stops exclude the other faction's starting and faction-only zones (a level 15 Troll was sent to Elwynn Forest).

## 0.26.4 (2026-11-29): spare update key

### Added
- Updater: the companion trusts a second, offline update-signing key alongside the first, so updates continue if the first is lost.

## 0.26.3 (2026-11-29): dungeon quests in the dungeon, mail tab

### Changed
- Route: with Dungeon quests on, a quest whose objectives are also in its dungeon and whose outside mobs are all elite camps waits for the run (picked up on the way, run suggested at its level).
- Route: examples: Deviate Hides, Smart Drinks, Power Stones, Collecting Memories, Researching the Corruption; quests with ordinary outside mobs (Blueleaf Tubers) stay on the route.
- Mail: the Mail panel switches to the Send Mail tab itself when a send needs it.

## 0.26.2 (2026-11-29): arrow to the objective, not the giver

### Fixed
- Arrow: a quest item named differently by the game and the quest data (Kolkar Leaders' "Kodobane's Head") pointed at the giver; it now points at the dropping mob.
- Arrow: in a multi-quest step the giver's spot is used only when no other quest has a location.
- Arrow: an item many mobs drop isn't sought at a one-off boss's spot (Centaur Bracers vs Warlord Krom'zar); points at the nearest common mob.

## 0.26.1 (2026-11-29): farm stops by the same figures

### Changed
- Mount money: farm stops use the companion's measured shortfall (training, holdings, real earnings), as the Gold page, Today and Next box do (were route quest gold only; could differ by 60g).
- Mount money: each farm stop is ~1 h: timed from arrival, ends after 1 h there or an hour's gold made, with a chat summary; the Next box shows minutes left.
- Mount money: one farm stop per level in the 5 levels before 40; one per day at 60.

## 0.26.0 (2026-11-29): gold first

### Added
- Today: leads with gold (guide on): gold, session earnings and gold/hour, mount money, next quick win (sellable bag items, a flip, a cheap wanted item); click opens Details > Gold.
- Loot: Worth keeping: one chat line for loot that sells well on the AH (at least 10s x level and 2x vendor price), so it isn't vendored.
- Gold: last session summary at login (duration, world earnings, AH/mail/trade totals, gold/hour); also on Details > Gold with the week's AH sales and flip results ("Did it pay?").
- Mail: with a bank character (`/gf bank` on it), a town visit's AH stop becomes a mailbox stop to mail AH goods to the bank; the Mail panel sends them.
- Professions: profession training as a town stop when a rank is due, or, without two professions, the best-paying gathering profession ahead; asked once.
- Mount money: vendor items and trainer spells show their effect ("Mount money 30g -> 26g of 100g").
- Prices: node tooltips say when the ore/herb is a raid mat before raids, up since raids opened, or just rose.
- Settings: Money and AH toggles for Worth keeping and Last session at login.

### Changed
- Mount money: the Gold page, Next box and Today use the companion's figures (training, holdings, real earnings) when it has your goal.
- Mount money: farm stops prefer zones on your route and your current zone.

## 0.25.0 (2026-11-29): gold while you level

### Added
- Gold page: Details > Gold (`/gf gold`): mount money (have, route quests remaining, shortfall, quickest fix), gathering that pays ahead, worth gathering here, best AH selling times, cheap now.
- Gold page: Got an hour? plans a 30 min-2 h session: post bags, affordable flips, planned crafts, then the best gold/hour; `/gf hour 30` prints it in chat.
- Mount money: town visits add an AH stop when bags hold enough to sell; the vendor stop says what to keep for the AH.
- Next box: status line shows mount money and, where you can gather, local node values.
- Prices: mining/herb node tooltips (world and minimap) show value at current prices and whether it's worth the stop; no arrow to nodes (the game doesn't expose node spawns).
- Welcome: names the best-paying gathering professions for your leveling zones (characters without two professions).
- Auctions: the Post tab posts no more than sells within the auction duration; shows when your AH sells most.
- Prices: alerts via `/gf watch <item>` and your crafting's next mats, when one is listed 20%+ under its usual price.

### Changed
- Sharing: Share everything is the recommended choice (sales and drops improve the gold advice).
- Mount money: farm stops never pick rare nodes (Silver, Gold, Truesilver veins).

## 0.24.4 (2026-11-29)

### Added
- Welcome: a window for new characters: overview, guide questions (route, mount money, dungeon and group quests) and sharing; Skip keeps current settings.
- What's new: a short list once per new version after login; `/gf new` reopens it.
- Sharing: the choice made in game (welcome or What's new) reaches the companion on its next update; the newest choice wins.
- Companion: shows progress while updating and when the first route build is slow.

## 0.24.3 (2026-11-29): security fixes

### Added
- Guide: hand-ins that need a quest item used first say so ("Use Symbol of Life on Deathguard Falgan, then hand in ..."); the item button holds it.

### Fixed
- Companion: the hourly self-check could be made to run a program via a crafted character name written by another addon; names are treated as text and checks can't touch files or programs.
- Party sync: incoming data sanitised (no color codes, textures, links), range-checked, redrawn at most once a second.
- Party sync: outgoing messages fit the game's size limit, so a full quest log no longer silences you.
- Bags: shift-click deletes a gray; better items need a second shift-click within 5 s, naming the item; items not yet loaded are never suggested.
- Mail: checks each item is still in its slot before attaching it.
- Bug reports: no party names; folder paths, Windows user name, BattleTags and email addresses stripped; time rounded to the hour.
- Companion: the window reads its database without blocking the hourly update ("database table is locked"), answers only its own page and opens only Goldfang links.
- Companion: web requests refuse redirects to another site or plain http, and oversized responses.
- Saved data: a character name with an accent, or a reserved word, can no longer corrupt the data file.

## 0.24.2 (2026-11-29)

### Fixed
- Companion: notifications show "Goldfang Companion" and the Goldfang icon (was the executable name and an inverted icon).
- Companion: the hourly update no longer fails on a truncated Blizzard API response for one item; that item is retried next run.

## 0.24.1 (2026-11-29)

### Changed
- Updater: the companion's first self-update; no other changes.

## 0.24.0 (2026-11-28): first beta
From two weeks of play on a new Horde character and a PvP-ruleset character.

### Added
- Bug reports: `/gf bug`, `/gf idea` or Details > Report attach version, location, guide steps, `/gf check` problems and recent errors (no names), shown first.
- Bug reports: sent via the companion (Send this) or given as text to paste in Discord.
- Guide: Skip button on the current step (right-click the step also skips).
- Guide: kill quests whose mobs share a place are done together; thinly spread ones are done "as you go" (a row shown while you're in the zone).
- Guide: "Buy <item>" with the vendor for quest items nothing drops.
- Guide: over-leveled (gray) quests on the Leveling route are offered for dropping.
- Guide: "Before you head out" (repair, sell grays, bag space, mail AH goods to the bank) and "Before you leave" by hearth/flight/boat (log objectives within ~250 yd first).
- Arrow: routes round camps of mobs 3+ levels over you, with an "elite camp" warning line; an escort starting beside one waits until you've leveled.
- Arrow: says when a step's NPC/object is in a cellar or upper floor ("take the stairs down"); pathing NPCs are met along their path, drawn on the world map.
- Bags: when bags fill, the least valuable item (any quality) is shown: click to sell at a vendor, shift-click to delete; quest items, possible upgrades, reagents, food and tools excluded.
- Training: class trainer lists are recorded when opened, so Train knows what's new on Forever; shared across characters of a class; the release ships the lists recorded so far.
- Training: placed where the route passes your trainer, first when you're already there; `/gf train` says what's due.
- Travel: talking to a flight master learns his path; an unlearned path is asked for, with the reason.
- Travel: flies you to the dock when sooner; takes the Undercity-Grom'gol zeppelin when quicker than going round.
- Target button: a "Goldfang Target" macro kept up to date for the step, for action bars (the button can't be clicked from a macro on Forever); also sets the gold star.
- UI: a "g" badge at the top-left of every Goldfang window (main, Details, Next box, AH, vendor, mail panels).
- Auctions: Scan prices shows progress ("Scanning: 40%") and reports if the AH closes before it finishes.
- Prices: no Battle.net keys needed: the companion gets every AH's prices hourly from Goldfang's price feed (US and EU), with region-wide sales.
- Prices: the feed carries each AH's history: weekly trend, two-day dips and rises, the week's low and high, pre-raid price.
- Companion: Windows installer (GoldfangCompanionSetup): no admin prompt, Start menu entry, start with Windows, uninstaller in Settings > Apps that asks before removing data.
- Companion: new window: 3-step first run (game folder, sharing, start with Windows), then status (last/next update, price age, characters, sharing), Update now, Weekly review, Settings.
- Sharing: per-kind settings under "Share my game data" (auction prices, auction outcomes, leveling, drops and gathering, error reports) in setup and tray; each on by default.
- Sharing: kill pace (typical seconds between kills per class and level band) is shared with leveling, for route timing.
- Sharing: learned play data is sent only when changed and stored server-side; quest times published once 3 players have done a quest.
- Sharing: the checkbox and tray say how data is published: aggregates only, CC BY 4.0, no names.
- Auctions: auction data credited to Blizzard Entertainment where it shows.

### Changed
- Next box: four rows with the guide on; the arrow reads "120 yd · who"; Today puts the guide first and folds gold and other characters.
- Guide: one NPC stop is one step (accepts and hand-ins together, three quests named, "+N more"); a step lists every objective at its spot with counts.
- Guide: away from home with town stops next and more outside after, nearer out-of-town stops come first when shorter, then hearth home.
- Guide: town visits in a fixed order; picks up town quests the route needs later; adds a vendor stop at 4 or fewer free bag slots or 30% or lower durability.
- Guide: a quest to take beside you comes before a long walk; nearby objectives first when the step is far; timed quests and escorts never taken ahead of a long walk.
- Arrow: indoors, points at the exit only when it's nearer than the target; never "the way in" for an NPC met outdoors.
- Route: excludes Legacy Rewards, Field of Honor weeklies, Craftsman's Writs, the Horde's Hillsbrad round trips at 27-30 and the Alliance's Ashenvale trip at 29.
- Route: no longer changes with AH prices; a new route replaces yours only once checked to be no slower.
- Quest times: the clock stops after 1 min with no moving, fighting, looting, casting or XP.
- UI: key bindings named "Goldfang: ..."; the button tooltip says where they are.
- UI: distances formatted consistently ("9,905 yd"); invisible quest markers named for the place ("Crown Guard Tower").
- Settings: moved into Details, by category, with a scroll bar.
- UI: windows restore as left ("Open at login" removed); Details reopens on its last section beside the main window after a reload; windows come to the front on click.
- `/gf check`: starts with Goldfang's version.
- Rulesets: Normal and PvP characters have separate goals, plans and AH prices; totals say whose characters they count.
- Raid prep: the list is raid consumables (flasks, protection potions, fire resistance mats, elixirs, raid buff foods) with dates spelled out; one raid buff food always listed.
- Raid prep: raid mats held off the AH Dec 2-8 unless still falling; Dec 9-23 each posted once 10% over its pre-raid price; the rest on the last day.
- Companion: tray menu reduced to Open Goldfang, Update now and Quit.

### Fixed
- Travel: "Hearth to ..." with the hearthstone on cooldown: Forever exposes the cooldown under a newer API, now read; last hearth time remembered.
- Guide: the Skip button opened the window instead of skipping.
- Guide: quest log cleanup could offer to drop a class quest the guide still needed.
- Buttons: dragging the target or item button in combat no longer raises a "protected function" error.
- Guide: a class quest every trainer gives pointed to the first trainer in the data, not the one in your zone.
- Training: "Nothing to train" at a trainer with new spells.
- Arrow: said an NPC was outside when you were both inside.
- Guide: sent you to hearth with quests still to do beside you.
- Companion: an auction listed twice in one hourly snapshot stopped that snapshot from saving.
- Companion: a run stopped part way (the scheduled task's 30 min limit) no longer blocks the next one.

## 0.23.0 (2026-11-16)
From the first in-game test.

### Added
- Guide: step-by-step leveling guide on Goldfang's own route (accept, objectives, hand in) at the top of the Next box with an on-screen arrow; follows the quest log; `/gf skip`.
- UI: one window on screen: the Next box opens into Today, Plan and Settings (Open, or `/gf`) and folds back; Details stays the large window.
- Auctions: Snipe builds a list: auto-scan continues and adds each deal (with a sound) to a list to buy or skip; gear finds persist across rescans.
- Guide: class quest chains (taming, totems, forms, pet, stances) when your level fits; trainer and hand-ins first, objectives in another zone after the current one.
- Guide: a class quest several trainers give is one step at the nearest; mutually exclusive chains never both offered; dungeon class quests excluded; a quest whose next part is done counts as done.
- Guide: the Skyborne start on Zephras Isle with their own steps (their quests were missing from the data).
- Arrow: death helper: as a ghost, points at your corpse (or the spirit healer when out of reach).
- Guide: quest log cleanup: the Next box shows log fullness and offers one-click drops (game confirms) for off-route and gray quests; `/gf cleanup`; accept steps warn on a full log.
- Professions: Details > Professions: rank and next training (Next box line when due), the node that still levels mining/herbalism and its best zones (click for arrow), skinnable beasts, crafting climb.
- Reputation: Details > Reputation (`/gf rep <faction>`): remaining quests and their value, repeatable turn-ins; a planned faction's quests done first while your level fits.
- Dungeons: Details > Dungeons (`/gf dungeon`): your side's quests per dungeon, best levels (by XP of takeable quests), a planned run (pick-ups, entrance, hand-ins); Next box flags one at its best.
- Party sync: party members' guide steps in the Next box; your step says when someone still needs the quest ("share it") or is on it; party addon messages only (Settings > Party sync).
- Travel: steps for a boat/zeppelin to another continent, learning a flight path you pass, "fly to" for far steps, "hearth to" (item button holds the hearthstone), "make this inn your home".
- Travel: flight paths learned from the flight map and home from when you set it; `/gf skip` passes on a travel step; Settings > Travel steps turns them off.
- Route: three paths per character (`/gf path gold|fast|completionist`): Gold (gold per level), Fast (XP/min; ~20% quicker to 60 for ~12% less gold), Completionist (every quest, continues at 60).
- Guide: quests whose objectives are in another zone or a dungeon get their own step.
- UI: Settings > Size (`/gf scale 1.2`) scales the Next box, arrow, buttons and windows together.
- Map: the route on the world map: the next steps as a numbered line from you, the current step's objective areas shaded (Settings > Route on the map).
- Guide: "Grind to level N" when the route has nothing for your level, at the best gold/hour mob farm (with the companion) or the nearest mobs of your level.
- Training: a Train step when your class trainer has new spells (with costs), after the current zone (first if 4 levels behind or the trainer is near); visiting clears it; `/gf skip` defers it.
- Guide: restock line when low on ammo (hunters) or food and drink with a vendor within 200 yd.
- Buttons: quest item and target buttons by the arrow, one press each, bindable (Key Bindings > AddOns > Goldfang); shift-drag to move.
- Guide: full step list (Details > Guide, `/gf steps`): next steps, current zone, class quests, zones left (click to go next), skipped steps (click to restore); `/gf unskip`.
- XP pace: XP/hour over the last hour played, time to next level and the last level's time in the Next box; `/gf xp` lists time per level.
- Guide: "While you're here": an objective of a carried quest within 100 yd, or a later route giver within 60 yd, shown in the Next box (and once in chat).
- Guide: group quests (elite mobs, or Classic's group flag) marked "(group quest)"; Settings > Group quests (`/gf group`) excludes them solo.
- Quests: reward choices show their sale value, best marked (vendor, or AH when it pays more); never picks for you.
- Travel: `/gf near`: arrow to the nearest repair, inn, flight master, bank, AH, mailbox, stable, food, ammo, reagents, poisons, class or profession trainer.
- Next box: its own minimize and close; `/gf next` brings it back.
- Prices: realm sales: the companion tells sold listings from expired or canceled ones hourly on your AH; busy items planned on realm and region sales.
- Prices: items that sell region-wide but mostly expire on your realm are flagged on tooltips and excluded from flips and Snipe; 2 weeks backfilled from saved snapshots.
- Prices: the realm-to-region sales scale is measured from your own AH each run, not a fixed number.
- Learning: Learn from your play (Settings; local only): walked paths, cave/building exits, quest mob spots, real NPC/object positions, quest durations, skips and stalls.
- Arrow: uses learned data: in a cave points at the exit, follows walked routes without big detours, aims where quest mobs mostly are, no "You're here" through a cave roof.
- Map: the route line follows walked paths (from inside a cave, out of its mouth first) and updates while the map is open.
- Arrow: givers/objects found indoors are reached via their entrance ("NN yd the way in", map line through the door); pointed at directly from inside the same building.
- Learning: the walked-route store keeps learning when full (least recently walked evicted); the weekly report lists the guide's trouble spots.
- Guide: a quest skipped twice (any character) asks "Leave it out from now on?"; Yes applies to all characters (listed in Details > Guide), No isn't asked again; `/gf leaveout yes|no`.
- Quest times: once done, your own time (median of last five, clamped to 0.25-4x the estimate) replaces the estimate in the guide and the companion's Fast path.
- Party sync: shares learned walked routes and exits with the party (kept separate, capped, never relayed); needs Party sync and Learn from your play.
- `/gf learned`: summary of learned data (routes, exits, party data, placed NPCs/objects, mob spots, quest times, skips, stalls) and whether learning is on.
- Guide: an "As you go" row for other log quests whose mobs are right around you; their own stop drops once they're done.
- Guide: escorts (~40, by "Escort ..."/"Protect ..." objectives) marked "(escort)", never taken early, done as soon as taken.
- Guide: dungeon quests in every path, asked once on first encounter; Settings > Dungeon quests, `/gf dungeons`.
- Route: the paths become a scale, Fast, Balanced, Gold, Completionist; Balanced and Gold target mount money (100g at 40, 1,000g at 60), weighing quests by XP and gold in farming time.
- Mount money: Balanced and Gold add a farm stop when you're behind and continue after 60 with quests that pay well enough.
- Route planner: the companion computes the best mob farm per level (Classic coin and drop rates at AH prices; on Forever; no own-faction NPCs, dungeons or battlegrounds).
- Settings: Gold at 60 row (default 1,000g); `/gf goal60 800g`.
- Route planner: gold routes count the goal character's gathering professions (skill assumed to keep pace with level).
- Mount money: farm stops include gathering and skinning: the best of mob farms (skinning counted) and gatherable mining/herb nodes near your level; node gold/hour = AH price at gathering-route pace.
- Arrow: the target button puts a gold star (raid mark) on the guide's mob via the game's target-marker command (direct marking is blocked on Forever); Settings > Mark the guide's mob.
- Guide: a quest-starting item in your bags (Dull Storm Orb) makes the first step "use it", with the item button; the route plans hand-in-only quests where their item drops.
- Guide: timed quests show their limit ("timed: 30 min", from the Classic world data); taken only if the estimate incl. the walk to hand-in fits 60% of it; never early; done at once.
- Route: of 29 timed quests, one (Mana Surges) is excluded.
- Guide: each group or elite quest asked once ("Do it?"), the answer applying to all characters; Settings > Group quests off excludes all, on asks afresh.
- Guide: with 3 or fewer free log slots, suggests a quest to drop (gray first, else the one furthest along the route; never a done or still-needed one).
- Route: plans for Forever's 40-quest log (was 20): a quest given here but done in another zone within ~6 levels is taken now, "Accept X (for later)", "do it in <zone>"; ~53 quests per path.
- Guide: for-later accepts warn "a group quest: bring help or leave it" or "level N: may be too hard for now"; objectives 3+ levels over say "level N: may be hard".
- Arrow: NPCs who walk a path: points at the nearest point of it ("<name> walks a path here: look along it"); Next box says "(walks a path)".
- Route: Forever's own quests (The Adventurer, The Great Outdoors, Camping 101) included at their camps; Camping 101 only for your professions.
- Next box: new leveling layout: goal with level, progress and bar; one iconed line per step; the current step as an amber card with who and live distance (coords and reason in tooltip).
- Next box: gold steps on one line (hover for all, click for Today); "Right now" on one line; quests folded under "Quests n/40"; restock and cleanup lines kept; guide off shows the gold plan.
- Arrow: kill steps go to the camp with most mobs per walk; a camp worked out (1 min, none in view, out of combat, enemy nameplates on) is set aside for 5 min.
- Buttons: the quest item button looks ahead (next steps' item, or any unfinished log quest's); with a use target, one click targets the nearest and uses it (out of combat; in combat, on your target).
- Publishing: the public repo build runs `python -m wowgold.publiccheck` and stops on names, emails, usernames, accounts, keys, or other addons named in player text or credited as a source.
- Guide: auto-accept (Settings, `/gf autoaccept`; off by default): takes on-guide quests (any with the guide off), never gray or repeatable ones.
- Guide: auto turn-in (Settings, `/gf autoturnin`; off by default): reward choices wait for you; nothing that costs gold is handed in.
- Events: guides (Details > Events, `/gf event <name>`) for Winter Veil, Hallow's End, Lunar Festival, Love is in the Air, Children's Week, Midsummer, Harvest Festival, Darkmoon Faire and more.
- Events: also the Stranglethorn fishing contest, Scourge Invasion and Ahn'Qiraj war effort; usual dates, "on now" from the game calendar; a followed event's quests come first, at 60 too.
- Route: two routes, Leveling (former Fast) and Completionist, with a Mount money toggle (Settings > Route / Mount money; `/gf path levelling|completionist`, `/gf money on|off`).
- Mount money: adds farm/gather stops when behind for the 40 and 60 mounts and, on Leveling, well-paying post-60 quests; new characters asked both questions at first login.

### Changed
- Guide: loops like a guide: picks up a camp's quests, hands talk-to quests straight back, objectives nearest first, hands in on the way, then follow-ups; max 16 open at once.
- Guide: quests well over your level wait for a later loop; hand-ins in another zone wait for the end of the zone.
- Guide: objectives at the same spot are one step ("kill the scouts · collect their badges"), arrow on the nearest.
- Route: reworked so each camp is done in one visit: givers at visited camps included if on the way or paying as well (incl. quests up to 5 levels under, still full XP).
- Route: chains continue, a needed quest gets its earlier part, the next part waits for the one before; far-above quests (event, world PvP takeable at 1) wait.
- Route: a map shared with a dungeon entrance still counts as the current zone.
- Guide: quests count as too low when the game grays them (gap widens with level), not at a flat 6 levels under.
- Guide: each race starts in its own starting zone; drop-started quests have no accept step; repeatable, profession and event quests excluded.
- Performance: over a third less memory (~4.4 MB less after login with full saved data): quest DB, prices, posting rules, item data, names, Snipe list and mob values packed many rows per string.
- Performance: other characters' plans, trainers and Stats data built on first use; seen AH prices saved compactly (converted at first login); unreadable lazy data reported in the error list.
- Quests: quests, the guide and trainers ship for both factions, so a new character of either faction has them from first login; trainers always your own side's.
- Quests: offered only to eligible classes, races and professions (missing marks filled from Classic data and class files); item-started quests shown once the item is held; unstartable ones hidden.
- Quests: another race's starting-zone quests show only when you're there; a present under a tree names the tree's location instead of "?".
- Setup: first run suggests a goal (Mount at 40): click to take, right-click to pick your own; Settings marks it as a suggestion.
- Settings: Max AH price is one setting with one range, 50-300%, in Settings and `/gf maxprice` (was 100-300 vs 50-500).
- UI: `/gf scale` and Ctrl+wheel set Settings > Size for everything; the window opens on the Next box at any size.
- Route: rebuilt as one journey: starting zone, then zone by zone, each in one sweep (a camp finished before moving on, returns only for chains); a continent's zones together before the boat/zeppelin.
- Route: Completionist is that journey with every quest; Gold/Fast are the same journey with the best-paying quests (gold or XP per minute incl. walk) plus enough to stay on level.
- Route: Fast also drops quests slower than grinding, and prefers a route that reaches 60 on quests over grinding the last level.
- Route: Durotar for Orc/Troll in one pass (valley, Sen'jin and islands, Razor Hill, north); the old route went out and back from Razor Hill ~12 times.
- Route: vs a well-known guide's route to 60 by Goldfang's estimates: ~90 h on Gold/Fast vs 120, about half the zone changes, no more walking per quest.
- Guide: follows the route's order (the rest of the current zone, then the next zone); no longer switches zone for slightly better pay.
- Route: excludes the other faction's leveling zones (a Horde route went to Westfall and Duskwood), the Duskwood Missions (repeatable) and quests with nowhere to start.
- Route: kill quests on the same mobs done together, kills counted once (the most any needs); Gold/Fast keep on-the-way quests (Plainstrider Menace, The Zhevra).
- Route: Desolace in three visits on Gold (was 6-8): a zone with much just over your level counts the return trip, so the route arrives when most is open.
- Route: Alliance goes from the starting zone via Stormwind to Westfall, then Loch Modan, Redridge, Darkshore, Ashenvale (had started in Loch Modan and gone back to Westfall twice).
- Route: back-to-back stays in the same zone merged into one step list.
- Guide: a ready hand-in that's under a 30% detour on the way to the next step is done first (was within 120 yd only).
- Guide: in a camp, a quest's own target (named mob, objects) among spread mobs goes first, the rest on the way in (Lieutenant Benedict in Tiragarde Keep).
- Route: walking timed by each zone's real size (was 1,200 yd for all; Hillsbrad ~4,850, Barrens ~10,000), measured in game at login for the companion, Classic sizes until then.
- Route: walking faster from 40 (mounted); Hillsbrad walks about as much per quest as other guides; reviewed times to 60 rise to ~110 h at real walking cost.
- Route: doing one quest of a set that opens another does the whole set (all three Un'Goro pylons and Making Sense of It).
- Route: each path built with several long-trip trim strengths (and none), each measured to 60 (+3 min per zone visit), the best kept (Human Fast had been 2 h slower).
- Route: Gold/Fast drop poorly paying quests needing a long walk of their own (fourth Elixir of Agony, A Host of Evil); chains lose only trailing parts; walking per quest -6%, 85 zone visits per race.
- Route: an escort giver's other quests are taken before setting off (Oasis with Tooga's escort).
- Route: Gold/Fast carry spare solo quests in visited zones, offered only after declining or skipping dungeon/group quests until that XP is made up (~90% -> 104-110% of the XP for 60).
- Guide: replans the next up to 6 objective stops in a zone as the shortest way to the next accept/hand-in; switches only when 10%+ shorter; never reorders timed quests or escorts.
- Guide: when the order changed, the Next box says "the shortest way round from where you are".
- Route: swimming counts ~1.5x slower over water you've swum in (~100 yd squares recorded locally).
- Route: nearby stops planned as one loop back to the camp (0.2-0.8% less walking on all six paths); far stops not pulled ahead of a camp's follow-ups.
- Guide: a step's giver who doesn't offer the quest (nothing to hand in first) is skipped with a chat note and retried after a level (Pa'zula's A Pain in the Neck needs Enchanting).
- Route: Fast tries its quest choice with less spare XP per level, and Gold's choice, keeping the quickest (Orc 107 h vs 111; ~4 h quicker than Gold).
- Guide: your level estimate counts kill XP from quests, not just hand-ins.
- Guide: a quest giver standing where you're doing objectives is talked to first (Sarkoth with the scorpids and cactus apples).
- Guide: a hand-in in the next town waits until the current area is done; a starting area's takeable quests are done there, not on a later visit.
- Guide: at an area's end, what's left there first, then hand-ins elsewhere nearest first, each with what it opens.
- Route: areas on one map flow on: carried hand-ins done as the route passes, the next area starts from where you are, chains continue (Valley of Trials, Sen'jin, then Razor Hill).
- Route: ~200 more quests per side: ~1,000 quests per side with no XP in the quest data are planned at their level's usual XP; camp quests also kept when they level as fast as the area.
- Route: quests left out at used camps 148 -> 70 (Horde), 124 -> 63 (Alliance); the rest are group/elite, dungeon chains, capital deliveries and other-zone quests.
- Route audit: `python -m wowgold.routeaudit` (same-map areas as one stretch): givers walked past, early exits and backtracks 90 -> 31 (Horde), 85 -> 42 (Alliance).
- Route audit: covers the Fast and Completionist paths; a capital counts as one area; Alliance Gold trips away 21 -> 12.
- Arrow: indoor walking is remembered, so an NPC in the same building (a trainer in the Den) is pointed at directly, and from outside via the way in.
- Training: the Train step lists spells your money covers, oldest first ("2 more for 2s once you have it"), and stays hidden while you can't afford any.
- Party sync: listens only to the party channel (a whisper from anyone was taken as a party step).
- Guide: As you go only for other quests' mobs within ~130 yd (was 200) and at least two spawn spots.
- Route: stalled steps count as slow as the stall (up to 4 h), so Fast puts them later or drops them.
- Quest times: the release keeps the estimates, and its drop rates are Classic's, never from your own looting.
- Guide: objectives 2+ levels over you wait for the end of the area.
- Guide: breadcrumbs are taken only when the route goes where they end, and carried until then; ones a later quest needs unchanged.
- Guide: auto-accept/turn-in: Shift held when you start talking, or at any point, stops them until you walk away.
- Mount money: existing characters migrate: Fast -> Leveling, Gold/Balanced -> Leveling with Mount money, Completionist asked about Mount money once.

### Fixed
- Setup: no longer asks for a goal the companion already plans; "Back to the default" shows the default goal.
- UI: no internal file names shown in game; tied quests in the Quests tab keep a stable order.
- Target button: only shown for something targetable (not a boat or dungeon entrance).
- Quests: reward marks appear once the game loads an item it didn't know.
- Today: always shows Goldfang's own errors, with or without the companion, and shows the guide without it.
- UI: other characters' cards show their actual goal, not always "mount".
- Guide: `/gf skip` on a grind step says why there's nothing to skip to.
- `/gf check`: knows Completionist keeps the guide on at 60, never shows a negative age, and explains no steps for a faction the companion hasn't seen.
- Guide: characters level 1-6 aren't offered quests with no level.
- Learning: a route search to a spot your walking never reached could loop forever and freeze the game; it now terminates, gives up early on over-long routes, and rebuilds only after new walking.
- Learning: looting one of several objects (or talking to one copy of an NPC) no longer hides the others; found places are merged with the data's, replacing it only where it had one place.
- Quest times: own times were applied twice (companion and in game); now once, in game.
- Guide: "left out" quests restored from Details > Guide return on every character; "Leave it out?" works with learning off.
- Learning: stalls count only while playing (not AFK, in a city or inn, or dead); the typical stall counts, not the longest.
- Quest times: a `/reload` keeps the timing of quests already accepted.
- Party sync: no longer checks the sender's name against the party (Forever names could fail it).
- Learning: nothing recorded while falling or on a boat/zeppelin; "the way out" picks the exit toward the step; a moment under an arch or in a tunnel isn't indoors.
- Learning: "the way out" stops once you're outside; party exits keep updating when the store is full.
- Guide: auto-accept takes only quests Goldfang opened from the giver's list or a page the NPC opens itself; clicked, shared, item-started and gray quests are left to you.
- Guide: auto-accept opens each quest once per visit and takes nothing with a full log, so the NPC's flight master, vendor or inn page isn't blocked.
- Training: a weapon master, pet or riding trainer no longer clears class spell tracking; spells labeled differently ("Passive") count as taught.
- Travel: a flight path counts as known only when the game says so, else Goldfang's own record.
- Events: the game calendar is loaded after login, so an event can show "on now".
- Raid prep: the hold before Dec 9 and "post now" in raid week follow today's date even if the companion ran days ago; the Next box says when prices predate raids.
- Guide: dropping a quest from the Next box is two clicks ("Drop", "Yes, drop"), with no game popup.
- Quests: the Quests tab no longer rescans every quest on each money/bag change while open (~7x less work); raid prep says "tomorrow", not "in 1 days".
- Training: with older quest data, only the class trainer's window counts as having trained.
- Professions: the Level up step's skinning loot fits your skill: item level = lowest level of the mobs it comes from, from Classic data (Brilliant Chromatic Scale was suggested at 27).
- Professions: skinning suggestions never list cloth (Classic data has Wool Cloth skinned from Sheep).
- Route: a breadcrumb you don't have no longer blocks its quest (Sergra Darkthorn held back Plainstrider Menace and The Zhevra for an Orc); one in your log is still handed in first.
- Arrow: as a ghost just after release it pointed at the spirit healer (corpse not yet placed); rechecks every 2 s and switches to the corpse.
- Guide: a quest with only a hand-in left (A Simmering Storm) counts as ready: its hand-in shows, never "Drop".
- Guide: an objective with no location in the data (The Binding's voidwalker) is placed at the hand-in.
- Learning: "Paths.lua failed: attempt to compare ... a secret number value": Forever's secret speed value now counts as unknown.
- Guide: a ready hand-in whose NPC is in town is the next step, on the route or not; off-route ones elsewhere are done with the zone; finished quests with a hand-in on your map never offered to drop.
- Travel: "Make this inn your home" never appeared (the inn's distance was lost); home is read from the game so your current inn isn't offered; `/gf scan` says why it can't start.
- Route: Crystals of Power: an item lying on the ground isn't a rare drop (read as 90 min and 173,600 XP of kills); quest kill XP capped to what fits in the quest's time.
- UI: item names the game hadn't loaded are requested and the window refreshes on arrival ("item 4917" on Review).
- Professions: read via the newer professions API when the old skills list is missing (a warlock with Skinning and Mining read none and was offered an enchanting quest).

## 0.22.0 (2026-11-15)
Fixes from a full pre-release review.

### Changed
- Setup: first run works with no saved data, no API keys (prices from own scans) and no quest addon; welcome line in chat; window opens on first login without the companion.
- UI: empty sections say what they need.
- Auctions: the AH panel without the companion posts bags at scanned prices; Buy, Flip and Snipe say what they need.
- Auctions: all posting, buying and flips go through Goldfang's AH panel; no step sends you to another addon; `/gf maxprice` sets the Buy tab's limit.
- Next box: starts in an easy-to-find spot and lists 6 quests ("+ N more"); the Mail panel is draggable; the vendor panel opens only when there's something to sell or buy.
- Trainers: Alliance trainers in your own capitals.
- Companion: weekly report shows the real realm, faction and price source and credits Blizzard; a failed step shows as failed; smaller download with third-party licenses included.
- Companion: Battle.net data leaves the database after 23 days, so no copy, backups included, is older than 30.
- Server: shared database hardened against bad uploads; sale prices sent to 3 significant figures, times to the hour; https only.

### Fixed
- Auctions: the price scan reads the full dump in small batches (no freeze), falls back to paging, and won't run during Snipe auto-scan.
- Auctions: Snipe's timer stops when auto-scan is off; hold warnings stay quiet during scans.
- Robustness: an event the client lacks can't stop a file loading; saved data trimmed of old detail; map pins and tracker update less often; only your own spell casts handled.

### Removed
- Auctions: the copy-a-search box and `/gf search`.

## 0.21.0 (2026-11-15)

### Added
- Companion: Windows tray app that refreshes Goldfang's data hourly, warns when something stops, and has a first-run setup; no Python or scheduled tasks needed.
- Sharing: opt-in shared database combining players' quest rewards, drops and prices; only numbers several players agree on are published (CC BY 4.0).
- Sharing: error reports, with names and paths removed.

## 0.20.0

### Added
- Auctions: Scan prices in the AH panel (`/gf scan`): every item's cheapest price and quantity, for tooltips and posting.

### Changed
- Goldfang: works without the companion: first-run setup; Today, Plan, Quests, Settings, Next box, mail, accounting, AH and vendor panels all standalone.
- Goldfang: other addons optional everywhere; Goldfang's own sale estimates when their data isn't there.

## 0.19.0

### Added
- Route: Goldfang's own leveling route, ranked by gold per level, in walking order (Details > Route, Quests sort).
- Data: both factions; trainers, vendors and mining zones from public data; region and AH detected automatically; zone names work on non-English clients.

## 0.18.x

### Added
- Review: advice scorecard (Details > Review): how Goldfang's calls turned out.
- Prices: calls follow the evidence: a 10%+ two-day dip tends to bounce (hold or buy); a 10%+ rise tends to fall back (sell into it, don't buy).
- Raid prep: raid-week watch: pre-raid prices, hold mats the week before, post what's up in raid week.

### Changed
- Performance: quest data uses a third less memory.

## 0.17.x

### Added
- `/gf check` self-check; next-goal ideas once a goal is reached.

### Changed
- UI: new layout: the Next box on screen, a summary (Today, Plan, Settings) and a Details window.

## 0.16.x and earlier

### Added
- Quests: quest database, tracker, map and minimap pins, drop tooltips.
- Gold: built-in prices, accounting, posting rules and mail.
- Auctions: AH panel (post, buy, flip, snipe); vendor panel; mail panel with take-all.
