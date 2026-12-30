# Goldfang: in-game test checklist

**Testing 0.29.44: start with section 15 (the new Guide box).** Every row in sections 1-14 was checked against 0.29.44
on 2026-12-07: rows that changed were rewritten, rows that no longer apply are listed at the end. If a row and the
game still disagree, tell me which row; where a row and section 15 disagree, section 15 is right.

## Before you start

- After an update, `/reload` picks up the new version. If an update adds files, the companion says to restart the game
  instead: do that.
- Work top to bottom. The riskiest things come first. Skip a row that can't come up today.
- Play your main for most of it. A few rows say "your bank character" or "an alt".

## When something looks wrong

Send back:
- At the end of Details > Today, a red "N Goldfang problem(s) · click for details" line: click it and copy the
  "Goldfang error: ..." lines exactly. `/gf check` shows the newest one too.
- A line with "Data.lua's ... wouldn't build" comes from the memory work. Send it word for word.
- A screenshot when it looks wrong but there's no error.
- The section and row, which character, its level and zone.
- Report, at the top of Details, sends all of this with your words (no names).

## Changed since 0.29.30

| Where | Try | Should happen |
|---|---|---|
| Arrow | Walk toward any step | Under the arrow: "320 yd · ~40 s · <who>". The time counts down with the yards. In the last 40 yd the arrow turns green; under 10 yd it's a tick and "You're here" |
| Route names | Details > Settings > Leveling guide > Route | The pill says "Fastest" or "Every quest" (your old choice is kept). `/gf path fastest` and `/gf path every` work; the old words (leveling, completionist) still do |
| Restock | Low on food and drink (under 5, level 6+) near a food vendor, or grays to sell near a vendor | A context row: "Food low (3) · <vendor>, N yd" or "Sell 4 grays (...) at <vendor>, N yd". Click it: the arrow points at the nearest such vendor and the box says "Arrow: <vendor> · click for the guide again". Once you're there, "Arrived: <vendor>." and the arrow goes back to the guide |
| Item button | A step with a quest item to use at a spot (Lazy Peons, Symbol of Life) | Walk to the spot: once the arrow says "You're here", the item button glows and pulses. It stops when you walk off |
| How-sure icon | The card's place line, on different steps | A small icon at the end: a map (quest data), a group of people (found by players), a question mark (no exact spot: look around), a key (inside a dungeon: the arrow goes to its entrance). The card's hover says which in words. No "(spot unknown: start here)" text any more |
| Dungeons | Dungeon quests on, at a dungeon's levels | "<Dungeon> is at its best now · click to plan the run" only when the run is worth the time against questing at your level. Once nothing of a run is left inside, the next dungeon can be offered; its leftover hand-ins wait where the route passes them |
| Dungeons | Dungeon quests on, near the giver of a dungeon quest (no run planned) | The guide doesn't send you to take it. Plan the run (the row above, or Details > Dungeons): its pick-ups come first. An objective found only inside points at the entrance, "(inside <dungeon>)" |
| Stutter | Play an hour: flight masters, town visits, hand-ins, a full log | No hitches. Details > Settings > Help > Speed lists anything over 5 ms; "Guide" and "Guide box" entries should be rare. `/gf speed` prints the top 5 |

## New in 0.29.145

| Where | Try | Should happen |
|---|---|---|
| Centaur clans | In Desolace, Friendly with one clan (Gelkis or Magram) | The guide, the map pins and auto-accept leave the other clan's quests alone |
| A standing | A quest with a line like "Gelkis Clan Centaur (Honored)" in your log | The step points at the other clan's centaurs, whose kills give the standing |

## New in 0.29.144

| Where | Try | Should happen |
|---|---|---|
| You paid | Point at something you bought at the auction house in the last two weeks | "You paid" with the average each, and what one brings over that after the cut |
| Thin price | A flip or snipe that few people buy | "Thin price: only about N sell a day" in red, still there when you're about to click Buy |
| Another zone | Stand in a zone where every step left is 2+ levels over you | The guide box says "Do <zone> first · what's left here is above your level". Click it: the guide goes to that zone. Click a zone under Details > Guide > The route to change it |

## 1. Smoke test (about 5 minutes)

| Where | Try | Should happen |
|---|---|---|
| Login | Start the game | No error popup. No red "Goldfang error" line in chat |
| Check | `/gf check` (or Details > Settings > Help > Check everything works) | "check, version 0.29.44:" first. Every line `+` or `!`, none `x`. "Goldfang errors: none today". "Leveling guide: on: <your step>". "Quest log: n/40 quests". `!` lines like "Quests to hand in" or "Quest items left over" are worth a look, not errors |
| Guide box | Look at the screen | The "Next" box: a gear, "-" and "x" in its title bar. Then the step card, the loop strip, a thin XP bar and the status line ("L24 · 64% +7% · 25/40") with Skip and Details. Section 15 has the detail |
| Details | Click "Details" on the status line | "Goldfang Details" opens beside the guide box at Today; the box stays on screen. The "g" sits over the window's top-left corner, bigger than the title bar, with no square behind it. Dragging the title bar moves it. "Report" and "x" at the top right |
| Details | Click Today, then Plan, in the sidebar | Each one fills in. No blank page |
| Settings | Click the gear on the guide box, then each entry under "Settings" in the sidebar (Goal, Leveling guide, Quests and party, Money and AH, Bank and alts, Display, Help) | Each one fills in with its own settings. A page longer than the window has a thin gold bar on the right: wheel and drag both scroll it; a page that fits has none |
| Details | Look at the sidebar | 17 sections: Today, Plan, Guide, Gold, Dungeons, Class quests, Events, Reputation, Professions, Route, Quests, Crafting, Market, Flips, Characters, Review, Trophies. Then "Settings" |
| Details | Click every section once | Each shows rows, or one line saying why it's empty ("Nothing here yet", "No flips yet: ..."). No error |
| Arrow | Look near the top of the screen | A gold arrow. Under it "N yd · ~N s · <who>". Hover: the step, then "<who> · <zone> x, y" |
| Today | Scroll to the end of Details > Today | No red "Goldfang problem" line. Click "Gold today (N)" to unfold it: its last line is "Prices from HH:MM (N min ago). /reload loads newer ones; ..." |

## 1b. Changed on 2026-11-22 (after this list was first written)

| Where | Try | Should happen |
|---|---|---|
| Quests | Details > Quests on your main | No other class's quests, no Alliance quests, no Darkmoon deck or other item-started quests unless the item is in your bags |
| Quests | Same list | A Blacksmithing or Mining quest only if you have the profession at its rank. Zones say a name, not "?" |
| Quests | An alt at level 1-14 | "Other zones" has no other race's starting-zone quests (they show when you stand in that zone) |
| Quests | Any level | No Winter Veil presents, Lunar Festival elders or other event quests in either list. Search "winter" still finds them |
| Tooltip | Hover Okra, Smooth Pebble or Incendicite Ore | "Mostly expires unsold on your realm" |
| AH | Snipe and Flips | None of those items |
| Size | Ctrl+mouse wheel over the Details window | The Details > Settings > Display > Size pill changes with it; the guide box, arrow and buttons resize too, not just the window |
| Chat | `/gf maxprice 400`, then `/gf maxprice 150` | First: "usage: /gf maxprice 120  (percent of the plan's price, 50-300)". Then: "Buy tab max price = 150% of the plan's price", and Details > Settings > Money and AH > Max AH price says "Buy tab: up to 150% of the plan's price" |
| Buttons | A guide step at an object (a chest, a present, a dock) | The target button never targets the object. It shows only if mobs your quests need are within about 300 yd, and then targets them |
| Guide | `/gf skip` on a "Grind to level N" step | "Guide: can't skip Grind to level N: no quests on your route open before then. The Every quest route may have some (...)" |
| Rewards | Open a quest's reward window with an item you've never seen | The best-value mark appears a moment later (it was missing) |
| Check | `/gf check` | Ages say "just now" or "N min old", never "-3 min old" |
| Today | Details > Today: unfold "Your other characters (N)" | Each bank and alt line names that one's own goal ("Name's Mount at 40"), not always "mount" |
| Trainer | On an Alliance alt, if you make one | "Learn new spells at your class trainer" points at an Alliance trainer, and it has quests and a guide straight away |
| Settings | Details > Settings > Goal, on a character with no goal yet | The Name row: "(suggested: set any part to pick your own)" |

## 1c. Changed on 2026-11-26 (needs the next install)

| Where | Try | Should happen |
|---|---|---|
| Windows | Leave Details open on a page, and the guide box folded with "-"; `/reload`, then log out and in | Each comes back as you left it: Details on the same page, the box folded |
| Arrow | A step for Gazrog at the Crossroads (he stands outside the inn) | Straight at him: no "to the door" |
| Travel | On a Horde character in Hillsbrad or Tirisfal with the next steps in Stranglethorn | "Take the zeppelin to Grom'gol" from Undercity's tower when it's quicker. Hover: "Why: Zeppelin ~N min (to Grom'gol) · or walk ~N min". Once landed, the step goes |
| Travel | Next step on another continent, the dock far off and a flight path you know near it | "Fly to <flight point>" first. Hover: "Why: Fly ~N min (<flight master> → <place>) · or walk ~N min, on the way to the zeppelin to ..." (or boat). After landing, "Take the ..." at the dock |
| Learning | Stand still 5+ minutes with a quest in your log, then hand it in | `/gf learned`'s quest time for it counts only the minutes you were moving, fighting, looting or casting |

## 1d. New in 0.24.0 (2026-11-27 and 28)

| Where | Try | Should happen |
|---|---|---|
| Guide box | A step on the guide | "Skip" on the status line skips the step (it doesn't open anything). Right-click the card skips too. Chat: "Guide: skipped <step>." |
| Guide box | Stand at an NPC with several quests | One step with the NPC first: "Gadrin: hand in 1, accept 2" (or "accept 3"). The quests' names are on the card's hover |
| Guide box | Away from your home town, a hand-in ready in town and the next stop out of town nearer you (Agamand Mills: Brill's hand-in, Bandarion Keep next) | The nearer stop first. Hover: "Why: on the way: then back to <inn>" or "nearer from here: then hearth to <inn>". Then the hearth home |
| Report | `/gf bug`, write a line, Save ("Send this with the Goldfang companion" ticked) | "report saved" in chat. After a /reload, the companion's next run logs "reports: 1 sent" and it shows in the Discord channel |
| Report | Report at the top of Details; Idea; Copy text | The copy box with the whole report highlighted, Ctrl+C copies it |
| Guide | An escort whose giver stands among mobs well over you | Not offered. A context row "Held: <quest> at level N (...)"; chat "Guide: holding <quest>: come back at level N (...)" once |
| Guide | Before a hearth, flight or boat with quest objectives within ~250 yd | Those objectives come first |
| Guide | A quest needing an item a vendor sells (thread for a delivery) | "Buy <item>", with the vendor as who and "for <quest>" |
| Arrow | A quest NPC in a cellar or upstairs (the Brill inn's cellar) | "(downstairs)" or "(upstairs)" after who; at the spot, "downstairs: take the stairs down" under "You're here" |
| Arrow | Inside a building, the NPC inside too | Points straight at them, not "out the door" |
| Guide | A warrior class quest many trainers give | The trainer on your map, not one in another city |
| Training | Open your class trainer, then `/gf train` | "Training: your trainer's list, N spells, recorded ... ago." and "Due by level N: ..." (or "Nothing due by level N."). The trainer step only shows when something new is due |
| Target macro | Right-click the target button | "Goldfang Target macro on your cursor: drop it on an action bar. ..." Put it on a bar. It changes with the step after a fight and puts a star on the mob |
| Buttons | Drag the target or item button during a fight | No "protected function" error. Shift-drag out of combat still moves it |
| Windows | Look at every Goldfang window (Details, Guide box, AH, vendor, mail, Welcome) | The big "g" over the top-left corner of each |
| AH | Scan prices | The button shows "Scanning: 40%" and turns back when done; close the AH mid-scan: "scan stopped" |
| Rulesets | Log a PvP-ruleset character, then a Normal one | Each has its own goal, plan, characters list and auction prices; totals say whose characters they count |
| Market | The raid list (Details > Market) on either ruleset | Raid consumables with buy or sell calls (not all "watch"), the dates spelled out, and one buff food on the list |
| Route | Details > Guide on a Horde character | No cloth donation quests ("A Donation of ...") on the route |

Outside the game (the companion):

| Where | Try | Should happen |
|---|---|---|
| Sharing | Companion window > Settings > Sharing | "Share my game data", then five kinds (auction prices, how your auctions sold, leveling, drops and gathering, error reports and slow moments), each ticked. "See what would be sent" shows what they'd send |
| Sharing | Turn sharing on | A note says how shared data is published: combined only, CC BY 4.0, no names |

## 2. Packed data (the riskiest part)

Data.lua, Prices.lua and Quests.lua are packed. Some parts load only when something first reads them. A part that
fails should show as a "Goldfang error", not as an empty view. So open each thing once, then check Today.

| Where | Try | Should happen |
|---|---|---|
| Review | Details > Review | "This week", "Advice scorecard", the "Gold" chart, "Selling", "Sessions", "Crafting margins". No "Review unavailable" |
| Review | Click a crafting margin | Its profit-by-day bars |
| Review | `/gf stats` | Opens Details > Review (the old Stats tab lives there now) |
| Market | Details > Market | The market rows, raid prep, then "Price movers" at the end |
| Characters | Details > Characters | Each other character's errands and gold, and "What you hold" |
| Today | Open Details > Today | "Your other characters (N)" near the end, folded; click it: a row per other character |
| Route | Details > Route | "Your route", your rates, "Questing by gold", "Mob farms" |
| Crafting | Details > Crafting | The climb, "Crafts for ..." and "Shopping list" |
| Bank | Log in on your bank character; open Today and Details > Characters | Its own lines load. No error |
| Tooltips | Hover 20+ items: bags, bank, AH, vendor | A "Goldfang" block: Market, Post at least, your sales, trend. "Drops from ..." with rates on mob drops. No lag |
| Names | Look at item names in Snipe, Crafting, Market, Mail | Real names everywhere, never "item 1234" |
| Quests | Details > Quests; click 5 quests | Each opens: objectives, where, hand-in, gold |
| Map | Open the world map in 2 or 3 zones | Quest pins show in each |
| Snipe | AH > Snipe > "Start auto-scan"; leave it 5 minutes | "Checked N items" keeps climbing. No error |
| Memory | `/run UpdateAddOnMemoryUsage() print(GetAddOnMemoryUsage("Goldfang"))` right after login | About 12,000 (KB) on your main with its saved data (a fresh install is about 7,000). Send the number |
| Memory | Same command after all the rows above | Higher is normal. Send both numbers |
| Check | `/gf check` again | "Goldfang errors: none today" |

## 3. The guide box and the Details window

| Where | Try | Should happen |
|---|---|---|
| Guide box | Click "-" | Just the title bar: "Next  <your goal> · N%" (just "Next" without a goal), with the gear, "Details", "+" and "x". "+" brings the box back |
| Guide box | Click "x" | It hides. Chat: "Guide box hidden. Bring it back: Details > Settings > Display > Guide box (or /gf next)." `/gf next` brings it back ("Guide box on") |
| Details | `/gf`, then `/gf` again | Details opens at Today beside the box; the second `/gf` closes it. The box stays on screen both times |
| Guide box | Drag the box by its title bar; `/reload` | It stays where you put it, and the target buttons under it move with it. Details (until you move it yourself) opens beside the box, right or else left |
| Guide box | `/gf scale 0.6`, then `/gf scale 1.6`, then `/gf scale 1` | "Size: 60%", "Size: 160%". The box shrinks and grows whole: nothing overlaps, the card's edge stays lined up |
| Guide box | Hover the step card | Its tooltip: the step, where it is, the how-sure line, "Why: ...", "Note: ..." on some quests, "Click: the quest's details", "Right-click (or Skip): skip this step. Details > Guide > Undo last skip brings it back" |
| Guide box | Hover the status line | "Level N · P% of the way to N+1", what your finished quests add, "Goal: ...", your mount money (if on), "Gold steps (Details > Today):", "Right now:" (grinding, the crowd, a profession rank, your pace), rows that didn't fit on the box, "Quests n/40 · X to hand in" |
| Guide box | Click the status line | Your quests open under it; click again folds them. It stays as you left it after a /reload |
| Guide box | Turn the guide off (`/gf guide`) | The gold steps numbered in full, "Right now" with its lines, "Quests n/40 · X to hand in", your quests open, as before |
| Guide box | Click a quest | Details > Quests opens at that quest |
| Guide box | Click a numbered step | It does the step's action, or opens Today |
| Guide box | Quest blocks (opened) | "[level] Title", objectives (green when done), "> where next" in yellow; "+ N more quests" past 6 |

## 4. The leveling guide and arrow

On your main, under level 60.

| Where | Try | Should happen |
|---|---|---|
| Guide box | Look at the step you're on | "Accept X", an objective as an order with its count ("Loot Zhevra Hooves · 2/4" on the card as name and "2/4"), or "Hand in X". The icon: ! for accept, ? for hand in, a sword for mobs, a bag for items |
| Today | Open Details > Today | "Gold: ..." first. Then the guide's step with a "now" pill and "then ..." under it. Right-click it skips |
| Guide | Accept the quest it says | Within a second or two the step moves on and the arrow turns |
| Guide | Finish a quest's objectives | The step becomes "Hand in X"; then the next step |
| Guide | Two quests with objectives in one spot | One step, each objective on its own line with its count. The arrow points at the nearest. The quests' names are on the hover |
| Guide | A quest whose mobs are all over the zone (Raptor Thieves, Plainstrider Menace, The Zhevra in the Barrens) | No step sends you after them: a context row "As you go: Loot Raptor Head · 1/12" anywhere on that map; a step to finish it only once the rest of the zone is done |
| Arrow | Head for a step with a camp 3+ levels over you on the straight line | The arrow points past the camp's side: "N yd · ~N s · around a level 16-18 camp". Hover names the mob. Past it, it turns back to the step |
| Arrow | A step inside a camp 3+ levels over you | No way round: a line under the distance, "Camp · level X-Y" or "Elite camp · level X-Y" |
| Guide | Is the order sensible? | Pick-ups at a camp together, nearest objectives first, hand-ins as you pass, then the follow-ups |
| Guide | Hover the step card and read its "Why:" | Something like "here in <zone>, on your route", "next on your route, <zone>", "your quest log is full: drop one first", "right here: take it before you head out", or the travel times. The arrow's hover leaves out the plain route-order ones |
| Arrow | Walk around | It turns smoothly. Yards and the walk time count down. Within 40 yd it turns green; under 10 yd a tick and "You're here" |
| Arrow | A step on another continent | Faded arrow, "on another continent" |
| Arrow | Hover it | The step, "<who> · <zone> x, y", "Why: ..." only when it says something, then "Drag to move. Skip: the guide box's Skip, or right-click its step. Hide it: Details > Settings > Display > Arrow" |
| Arrow | Drag it; `/reload` | It stays where you put it |
| Arrow | Go into a dungeon | The arrow hides |
| Skip | `/gf skip` | Chat: "Guide: skipped ...". The next step shows |
| Skip | `/gf unskip` (or Details > Guide > Undo last skip) | The skipped step comes back. With nothing skipped: "Guide: nothing skipped." |
| Stay | `/gf stay`, then again | "Guide: staying in <zone> (/gf stay again to follow the route)." and a context row "Staying in <zone> · click to follow the route". Again (or click the row): "Guide: following the route again." |
| Details | `/gf steps` (Details > Guide) | "Next", "Class quests and training N steps", "<zone> N steps left", "Skipped N" with "Undo last skip", "The route N zones", "Find the nearest" |
| Details | Click a skipped quest | It comes back |
| Details | Click a zone under "The route" | The guide goes there next. "Follow the route again" appears; click it to undo |
| Class quests | Reach a level with a class quest | A step with "Why: your class quest" |
| Guide | `/gf guide`, then again | "Leveling guide off": guide lines and arrow go. Again: "Leveling guide on" |
| Arrow | `/gf arrow`, then again | "Arrow off": it hides. Again: "Arrow on" |
| Bank | On your bank character | No guide and no arrow. `/gf check`: "Leveling guide: off on a bank character (it doesn't level)" |

## 5. Fastest and Every quest routes, Mount money

| Where | Try | Should happen |
|---|---|---|
| New character | Log in with the guide on | "Welcome to Goldfang" opens: Your route (Fastest / Every quest), Mount money, Dungeon quests, Group and elite quests, sharing; Start or Skip. After Skip, the guide box asks "Which route?" (Fastest / Every quest), then "Help with mount money?", "Dungeon quests?" and "Group quests?" |
| Settings | Click the "Route" row | The pill goes Fastest > Every quest > Fastest. The steps change each time |
| Settings | Click the "Mount money" row | The pill goes on and off |
| Chat | `/gf path every`; then `/gf path` | "Guide: the Every quest route." Then "Guide route: Every quest (/gf path fastest or every)" |
| Chat | `/gf money on`; then `/gf money off` | "Mount money on: ...", then "Mount money off." |
| Mount money | Be short for your mount in the 5 levels before 40 | A farm or gather step: "Mine <ore> in <zone> for your mount (about an hour)" or "Farm <mob> ...". With Mount money off, none |
| Every quest | Switch to it | Hover: "Why: completing <zone> (every quest)". Gray quests stay in and are never offered for dropping |
| Per character | Change the route on one character; log in on another | The other keeps its own route and Mount money |
| Settings | Set your usual route back | Done |

## 6. Around the guide

| Where | Try | Should happen |
|---|---|---|
| Quest log | Get within 2 of a full log (38/40) | The count on the status line turns red |
| Cleanup | Carry a quest the route doesn't use, log not nearly full | On the status line's hover: "Not needed in your log: <quest> (not on Goldfang's route)" (or "you skipped it: ...", or "gray: no XP left in it, and it's elsewhere") |
| Cleanup | Click a "Drop <quest>" row | It turns red: "Yes, drop <quest>". Click again: the quest is dropped. Leave it 10 seconds: back to "Drop", the quest kept |
| Town visit | Walk into a town with 2+ hand-ins or accepts at different NPCs | A context row: "In <town>: 1 of N · then <NPC>: hand in 1 · ..."; walking round town doesn't change the order; it counts down as you hand in and accept |
| Town visit | Same, bags at 4 free slots or fewer | A stop "Sell at <vendor>" in the list (with worn gear at a repairer: "Sell and repair at ...") |
| Town visit | Gear at 30% or less | In a town with a repairer: a stop "Repair at <vendor>". Without one: a context row "Gear at N%: no repairer here, repair in the next town" |
| Town visit | Open and close the vendor's window | The vendor stop is gone for this visit |
| Town visit | A town where the route comes back later for a quest from someone there | Its accept is a stop of this visit ("(for later)" when the route marks it); its objectives don't come up until the route's later round |
| Cleanup | Fastest route, a gray quest in your log, its mobs away from you | The guide doesn't send you to it; a row "Drop <quest>", hover "over-leveled: gray now, the Fastest route won't do it". A class quest the guide still sends you to is never offered |
| Bags | Bags at 4 free slots or fewer | A context row: "Bags full: <item> xN · <worth> · Shift-click twice deletes" ("Shift-click deletes" for a gray). Its hover says what's never suggested |
| Bags | Click the Bags row away from a vendor | Nothing happens but a chat line: "Bags: <item> xN. At a vendor a click sells it; shift-click deletes it." |
| Bags | Click the Bags row at a vendor | It's sold (Buyback has it) |
| Cleanup | `/gf cleanup` | "Quest log n/40: N the guide won't use (click "Drop" in the guide box, then again to confirm):" and the list. Or "Quest log n/40: the guide uses everything in it." |
| Full log | An accept step with a full log | Hover: "Why: your quest log is full: drop one first" |
| Rewards | Hand in a quest with a reward choice | Each reward shows what it sells for. The best is green: "best · Xs" ("AH" when the AH pays more). Nothing is picked for you |
| Rewards | Same | Chat: "Rewards: [item] sells for the most, ..." |
| Group quests | An elite or group quest step | The name ends "(group quest)" or "(group of N)" |
| Auto-accept | Details > Settings > Quests and party > Auto-accept quests (or `/gf autoaccept`), then talk to a quest giver | Only the guide's quests it has you take now are taken; others (not on your guide, gray, repeatable, a dungeon quest with no run planned) wait for you to click Accept. Off by default. With the guide off, any quest is taken |
| Learning | Walk out of a cave (the Valley of Trials den), go back in, and have a step outside | The arrow: "N yd · ~N s · out the door", pointing at the mouth you used |
| Learning | Inside a cave, a kill step whose mobs are above you | Not "You're here": "It's outside: head out the door" |
| Learning | A kill step (Sting of the Scorpid) | The arrow points where the mobs mostly are, not a lone spawn |
| Learning | Walk somewhere round an obstacle, then have a step there later | The arrow follows where you walked (just "N yd · ~N s · <who>", no extra words) |
| Learning | After walking round something to a step, open the world map | The route line bends along where you walked, not straight across. Inside a cave: to its mouth first |
| Learning | Open the world map and walk on with it open | Within a second or so the route line starts from where you are now, not where you opened it |
| Learning | Talk to a quest giver inside a building (after walking out of it once), then go outside with its accept or hand-in step next | The arrow: "N yd · ~N s · to the door", pointing at the door you used; the map's line goes through that door |
| Learning | Same, back inside the building | The arrow points straight at the giver (no "out the door") |
| Learning | Skip the same quest twice (`/gf skip`, `/gf unskip`, `/gf skip`) | The guide box asks "Leave <quest> out from now on?" with "Yes, leave it out" / "No, keep it". Yes: gone on an alt too, and in Details > Guide under "Left out on all your characters" |
| Learning | In a party with another Goldfang, both with Learn from your play on, one of you has walked a route | A few seconds after grouping, the other's arrow and map line follow it. No chat spam, no errors |
| Learning | Talk to a quest giver, loot a few mobs, hand in a quest | Nothing to see yet: it's used next time (and `/reload` keeps it) |
| Learning | Loot one of several quest objects (Abandoned Training Weapons, or any "collect from objects" quest) | The arrow and pins move on to the others, not back to the one you emptied |
| Learning | Jump down a ledge, then have a step back up top | The arrow doesn't route you up the ledge you jumped down |
| Learning | Ride a boat or zeppelin, then `/gf learned` | The route count didn't jump by the length of the crossing |
| Learning | Accept a quest, `/reload`, hand it in | `/gf learned`'s quest times went up by one |
| Learning | Stand AFK or in a city for 15 minutes with a quest step first | Afterwards that quest doesn't count as slower (Fastest route unchanged) |
| Learning | `/gf learned` after a few minutes' play, then again after walking out of a cave, talking to someone indoors and handing in a quest | Each line's numbers go up: routes walked (and here), ways out, NPCs (indoors), quest times. In a party with Goldfang: "From your party" goes up too |
| Training | A level with a spell you haven't learned (or a new character at its trainer) | "Learn new spells at your class trainer", the trainer as who. Hover: "Why: Battle Shout, Rend and 1 more, about 1s (Skip: not now)". Learn them: the step goes. Only on your next level-up after an update |
| Training | A talent or quest spell's next rank (Holy Nova, Searing Totem) without the talent or quest | Not asked for |
| Auto-accept | Hold Shift as you start talking to one, let go, click a quest | Nothing is taken for the whole visit: the quest page waits for your Accept |
| Auto-accept | With it on, click a quest Goldfang passed over (gray, not on the guide) | Its page waits for your Accept |
| Auto-accept | A party member shares a quest | It waits for your Accept |
| Auto-accept | Full quest log, talk to a flight master or innkeeper who also gives quests | Their own page (flights, inn) shows, no quest page opens |
| Auto turn-in | A reward to choose: close it, talk to the NPC again in the same visit | The NPC's page, not the same quest again |
| Quest item | Accept Lazy Peons, then do another step near the peons | The item button shows the Blackjack. Tooltip: "Use Foreman's Blackjack on Lazy Peon". Click it: the nearest Lazy Peon is targeted and woken (a peon that's already awake: "invalid target", try again) |
| Quest item | A quest whose item you use on the mob you're fighting | In combat the button uses it on your target, not the nearest one of that name |
| Training | A spell due that costs more than you have (6c, a 1s spell) | No trainer step. Get the money: it comes back. Enough for some: "...; N more for Xs once you have it" on the hover |
| Guide | Talk to a step's giver who has no quest for you (Pa'zula without Enchanting) | Chat: "Guide: Pa'zula doesn't offer A Pain in the Neck to you yet (it may need a profession, a level or another quest first): passed over until you've gained a level." The guide moves on; after a level-up it's back |
| As you go | Walk through another quest's mob area while on a different step | A context row "As you go: <objective · count>" with a sword icon |
| Route | Leave a zone with its quests done | Hover: "Why: next on your route, <zone>": the route's next zone, not one that "pays more" |
| Dungeon quests | The first dungeon quest's accept step, if you never answered (Welcome skipped) | The guide box: "Dungeon quests in your route?" with "Yes, include them" / "No, solo questing only". No: those steps go, solo questing only. `/gf dungeons` and Details > Settings > Leveling guide > Dungeon quests change it |
| Hand-ins in town | Come back to a town with quests ready to hand in there | The hand-ins come first, nearest first, before the route sends you out; an off-route one (The Adventurer at Brakk) too, never "Drop" |
| Quest items | Loot an item that starts a quest (the Dull Storm Orb from a Dustwind Storm Witch) | Once you can take the quest (level, quests before it): first step "Start A Simmering Storm: use Dull Storm Orb", item button on it; once taken, its hand-in with the zone's steps |
| Inn | Near the inn of an area the route leaves and comes back to | "Make this inn your home" only at the inn you're at, and only when the hearth will save 2+ minutes on the way back within 2 hours. Never while your current home still has a use. Skip on it sticks |
| As you go | Quest at the Dustwind Savages with Threat from Below in your log | No "As you go: Naga Spinefin" (the naga are below the cliffs) |
| Target star | Click the target button on a mob or NPC step | The mob or NPC is targeted with a gold star on it (Details > Settings > Quests and party > Mark the guide's target) |
| Spare quests | Answer No to dungeon quests (or turn Group quests off), then carry on in the zone | Quests that weren't in the route before come up after that point, in zones you're already in, not behind you. Back to Yes: they go again (unless you've taken them) |
| Re-plan | Sen'jin with Legging It, Practical Prey and the Echo Isles quests to do: swim to the islands first | The island step comes first (hover: "the shortest way round from where you are"), then the others; walking about doesn't flip the order |
| Re-plan | Swim somewhere, then a step across that water | The guide may prefer the stops on your side first (swimming counts as slower) |
| Escorts | An escort's accept step (Missing In Action, Protecting the Shipment) | "Accept X (escort)"; its steps straight after, before anything else. For 15 minutes after taking it, no hearth, flight or boat step |
| Timed quests | A timed quest's accept step (MacKreel's Moonshine, Trial of the Lake, Tooga's Quest) | "Accept X (timed: N min)"; the next steps are its own, before anything else, with "(N min left!)" while it runs. If it fails: "Take X again" at its giver |
| Group quests | Reach the accept step of a group or elite quest | The guide box: "<name>: a group quest. Do it?" with "Yes, with help" / "No, leave it out". Hover: "Made for N players, level L." No: it's gone from the guide. `/gf group` twice: asked again |
| Quest log | 38+ quests in your log (of 40) | A "Drop <quest>" row: "your log is nearly full: gray, no XP left in it" or "...its turn comes furthest along the route". Never one that's complete. At 37 it's on the status line's hover |
| Held | A quest whose mobs or giver are 3+ levels over you | Not a step yet. A context row "Held: <quest> at level N (its mobs: level X-Y)"; hover lists the rest. It comes back at that level |
| Arrow | A step for Lar Prowltusk (Thwarting Kolkar Aggression, by Sen'jin) | The arrow points at the nearest point of his path. The card: "Lar Prowltusk (walks a path)" (or "(walks a loop)"). On his path: "On their path" and "follow the arrow to meet them" |
| Arrow | Walk around inside the Den, then get a step for Nartok (or any NPC inside) | The arrow points straight at them, not "out the door". From outside: "N yd · ~N s · to the door" |
| Arrow | A kill step with a small camp by you and a bigger one further on (Scorpid Workers from the Den) | The arrow goes to the bigger camp |
| Arrow | Stay at a camp with nothing left to kill for a minute (enemy nameplates on) | The arrow moves to the next camp; 5 minutes later it can come back |
| Training | Open a weapon master's (or riding trainer's) window | "Learn new spells at your class trainer" stays if you have spells due |
| Auto turn-in | Details > Settings > Quests and party > Auto hand-in quests (or `/gf autoturnin`), then talk to the giver of a finished quest | It's handed in (Continue and Complete done for you) |
| Auto turn-in | A finished quest with rewards to choose from | The reward window waits for you; Goldfang's mark shows the best |
| Group quests | `/gf group` | "Guide: group quests out (solo)": they drop out. Again: "Guide: group quests in (asked once each)" |
| Also here | Walk past a later step's spot | A context row "Also here: <step> · N yd". Click it: that quest's details |
| XP pace | Quest for 5+ minutes, then hover the XP bar (or the status line) | "XP 5.4k/h · 25 in 1 h 10 m". After a level-up it adds "· 24 took ..." |
| XP pace | `/gf xp` | The pace, "Time per level: ...", "At N so far: ..." |
| Death | Die and release | The arrow points at "Your corpse"; hover: "Why: run back to it: no resurrection sickness" |
| Death | Get back to life | The arrow goes back to the guide step |
| Near | `/gf near repair` (or Details > Guide > Find the nearest > Repair) | Chat: "Nearest somewhere to repair: <NPC>, <zone> x, y (N yd)." The arrow points there; the guide box: "Arrow: <NPC> · click for the guide again" |
| Near | Walk there | "Arrived: <NPC>." The arrow goes back to the guide |
| Near | `/gf near trainer`, `/gf near mining`, `/gf near flight`; then `/gf near` | Each points somewhere sensible. `/gf near` alone: "Arrow: back to the guide." |
| Training | Open your class trainer | The step goes |
| Training | `/gf skip` on it | Put off until the next level with something new |
| Grind | If the route has nothing for your level | "Grind to level N" at a mob farm or nearby mobs. Why: "no quests on the route for your level: the next open at N" |
| Travel | Open any flight map once | Goldfang learns your flight paths (nothing to see) |
| Travel | Pass a flight master you haven't used | "Get the flight path". Hover: "Why: Talk to <name>. Already have it? Open any flight map and Goldfang will notice." Talk to them: the step goes |
| Travel | Next step far away, a known flight path near it | "Fly to <flight point>" (as your flight map names it, "Fly to Crossroads"): the arrow at your nearest flight master. Hover: "Why: Fly ~2 min (<flight master> → <place>) · or walk ~6 min". With the flight map open, a pulsing gold ring marks that point |
| Travel | Hearthstone ready, home near the next step | "Hearth to <inn>". Hover: "Why: Hearth ~N min · or walk ~N min". The item button is your hearthstone. No arrow |
| Travel | Next step on another continent | "Take the zeppelin to ..." (or boat): the arrow to the dock. Hover: "Why: your next step is on another continent" |
| Travel | `/gf skip` on a travel step | It's passed until `/reload` |
| Travel | Details > Settings > Leveling guide > Travel steps off | No travel steps |

## 7. Buttons, key bindings and size

| Where | Try | Should happen |
|---|---|---|
| Item button | A step (this one or the next two) whose quest item is in your bags | A button right of the arrow. Hover: "Use <item>" (or "Use <item> on <mob>"). Click: uses it once. An item for some other quest in your log doesn't show |
| Target button | A step at an NPC or mob | A crosshair button. Hover: "Target <name>" (or "... (or N more your quests need here)"). Click: targets it |
| Target buttons | Stand within 120 yd of mobs your quests need | Under the guide box, a button per mob or NPC (up to 4), the step's first, with yards. A mob has its quest under its name, gold for the step's quest; pointing at it lists them all. Click: targets that one, the star on it. Details > Settings > Quests and party > Target buttons turns them off |
| Key bindings | Key Bindings > AddOns | "Goldfang: use the guide's quest item" and "Goldfang: target the guide's mob or NPC". Bind both |
| Key bindings | Press each key once | One use, one target. Not two |
| Combat | The step changes during a fight | The buttons update after combat. No error |
| Buttons | Shift-drag each; `/reload` | They stay where you put them |
| Size | Details > Settings > Display > Size | The pill goes 80% ... 150%. Guide box, arrow, buttons and the windows resize together |
| Size | `/gf scale 1.2` | "Size: 120%". Everything at 120%. Tell me if only the window changes, or it snaps back |

## 8. The map

| Where | Try | Should happen |
|---|---|---|
| World map | Open it where you're questing | Numbered gold circles for the next steps, a gold line (with a dark line under it) from you through them. The minimap draws only the leg from you to the step you're on, and a dot at the step after it |
| World map | Hover a circle | "Guide step N" and the step |
| World map | During an objectives step | Soft gold shading where its mobs or objects are |
| Settings | Details > Settings > Display > Route on the map, off | The lines and shading go, on the world map and the minimap. Pins stay |
| Pins | World map, then minimap | World map: ! givers, dots on objectives, ? turn-ins for every quest. Minimap (guide on): only the current step's quests' spots, as small orange dots; givers and turn-ins keep their icons |
| Pins | Walk with minimap rotation on, then off | Minimap dots move the right way both times |
| Settings | "Map pins" and "Minimap pins" off | Each set of pins goes |

## 9. Party sync (needs a second player with Goldfang)

| Where | Try | Should happen |
|---|---|---|
| Guide box | Group up | A row "Party: <name> (<level>): <their step>" |
| Guide | Your objectives step for a quest they don't have | The Why adds "Name hasn't got it: share it (quest log > Share)". Share it: the note goes |
| Guide | Your hand-in step while they're still on it | "Name is still on it" |
| Group | Leave the group | The Party row goes |
| Settings | "Party sync" off | Their row goes; they stop seeing your step |
| Raid | Join a raid group | Nothing is shared (party only) |

## 10. Dungeons, reputation, professions

| Where | Try | Should happen |
|---|---|---|
| Dungeons | Details > Dungeons | A row each: "run at a-b (best c) · N quests · X XP · gold · zone x, y". Pills: now, at N, past, planned |
| Guide box | At a dungeon's levels, Dungeon quests on | A context row "<Dungeon> is at its best now · click to plan the run" when the run is worth the time. Click it: the run is planned |
| Chat | `/gf dungeon` | "At its best now: ..." or "No dungeon at its best for your level right now (Details > Dungeons lists them)." |
| Dungeons | Click one (or `/gf dungeon name`) | "Dungeon run: <name>. The guide takes you through the pick-ups, the run and the hand-ins." Pill "planned". Its pick-ups come first |
| Guide | During the run | "In <dungeon>: <objective>"; the arrow to the entrance. Hover: "Why: your <dungeon> run". A row "Following: <dungeon> run · click to stop"; click, then "Click again to end your <dungeon> run" |
| Chat | `/gf dungeon stop` | "Dungeon run: off." |
| Events | Details > Events | A row per event: "usually <dates> · N quests (n done) · N repeatable turn-ins". Late December: Winter Veil has an "on now" pill (the calendar is loaded when you log in), else "around now" |
| Events | Click Feast of Winter Veil | Its quests below it ([level] name, From giver (zone x, y)), and "Follow the Feast of Winter Veil guide". Click a quest: its detail; "< Back" returns to Events |
| Events | Follow it (or `/gf event winter veil`) | "Event guide: Feast of Winter Veil. The guide takes you through its quests first ...". Pill "following". The guide's first steps are its quests; hover: "Why: your Feast of Winter Veil guide". A row "Following: Feast of Winter Veil guide · click to stop" |
| Chat | `/gf event` | "On now: ..." / "Around now: ..." or "No event on now that you have quests left in ..." |
| Chat | `/gf event stop` | "Event guide: off (Details > Events lists them)." The leveling guide is back |
| Guide box | While the game's calendar shows an event | A context row "<event> is on · click to follow its guide" when nothing else needs the room (nothing if the calendar shows nothing: tell me) |
| Reputation | Details > Reputation | Factions with your standing, "N quests left · N reputation", repeatable turn-ins |
| Reputation | Click one (or `/gf rep name`) | "Reputation plan: <faction>. The guide does its quests first while your level fits." Pill "planned" |
| Guide | With a plan on | Its quests first. Hover: "Why: your <faction> reputation plan". A row "Following: <faction> reputation plan · click to stop" |
| Chat | `/gf rep stop` | "Reputation plan: off (Details > Reputation lists them)." |
| Professions | Details > Professions | "<Profession>  rank/max"; "train <rank> now" with a "train" pill when due. Click it: the arrow to the nearest trainer of it |
| Professions | Mining or Herbalism rows | "Node: Zone", "~N up at once · gives skill to N" (the node with most up where you are, an orange one counting twice). Click: the arrow goes there |
| Professions | A skinner | "Skin what you kill": "beasts up to level N" |
| Professions | A crafter | "Your climb": click opens Details > Crafting |
| Guide box | A rank is due | On the status line's hover, under "Right now:": "Train <rank> <profession> (rank/max) (Details > Professions)" |

## 11. Auction house

| Where | Try | Should happen |
|---|---|---|
| Snipe | "Start auto-scan"; do something else for 10 minutes | It keeps scanning. Each deal plays a sound and joins "Deals found (N to buy or skip)", with "found N min ago" |
| Snipe | Click a deal | The top button: "Get a price for Item xN (max ...)". Then "Buy Item xN for ...". Auto-scan waits: "waiting while you buy Item" |
| Snipe | Click a deal, then leave it 45+ seconds | The scan carries on. The deal says "the price you got has expired: get it again" |
| Snipe | "Skip" on a deal | It's marked skipped. The rest stay |
| Snipe | Gear finds | Under "Gear and single items". They stay across rescans |
| Snipe | Leave the Snipe tab, or close the AH | Auto-scan stops |
| Scan | "Scan prices" (or `/gf scan`) | "AH scan done: N items priced". It won't start while auto-scan runs |
| Tooltips | Hover an item after a scan | Market line "(N/day region)", or "(N/day here, est.)" when the prices are Goldfang's own estimates |
| Post | Post something that's been reset (price jumped) | It offers to post at the reset price |
| Post | An item covered by your imported posting rules | Its price follows the rule. The row names the group and rule |
| Ledger | Buy in the default AH window, then Details > Review | "Ledger" lists it, "since the companion's last run" |

## 12. Older features never tried in game

| Where | Try | Should happen |
|---|---|---|
| Vendor | Any vendor, with gray items in your bags | The Goldfang vendor panel's button: "Sell <item> xN for ...", one click each (a planned buy comes first) |
| Vendor | Joseph Moore, Undercity (Barbaric Bracers pattern) | "is sold out right now" if he has none |
| Vendor | A trade supplies vendor while Crafting lists Weak Flux | "Buy Weak Flux xN for ... (for Blacksmithing)" |
| Vendor | Buy crafting mats with full bags | No purchase is logged for what didn't arrive |
| Crafting | Click "Check prices, then buy on the AH" | Its pill reads "on Buy tab". AH > Buy lists the mats as "not checked" |
| Buy | A planned craft needs bars or grinding stones you can make, and the ore or stone is cheaper | The ore or stone is on the list, "To make ..., cheaper than buying it". The Gold page has "Make your mats" before the craft |
| Buy | AH > Buy, click "Check prices for N items" | It counts through them, a second or two each, and buys nothing. Then the list has what's worth buying, dear leveling mats read "wait", and what changed is on top |
| Buy | After the check, open the Gold page | Its buy step reads "Buy on the AH" with the same items, and its tip says when the prices were checked |
| Buy | Skip a mat, then click its "skipped" row | Skip: it leaves the Gold page too. Click: it's back |
| Gold page | A planned craft's mats in the bank, none in your bags | A step before the craft: "Take from the bank", with the counts. It goes once they're in your bags |
| Buy | Buy a mat, /reload before opening a mailbox | It isn't on the Buy tab or the Gold page again. Crafting has "Collect your mail" |
| Crafting | Learn a recipe, open the Blacksmithing window | "Learn it" drops off that craft |
| Crafting | With little gold | Only what you can afford is numbered. The rest is under "Then, with more gold" |
| Flips | `/gf holds` (off by default) | "hold flips and gear snipes on: ..." and they come back |
| Market | Raid prep | Raid consumables with pills: "stock up", "dipped", "watch", "risen: wait" |
| Market | Raid prep > What you supply | Iron and Heavy Stone "sell as you go", Mithril "watch", Elemental Fire and Small Flame Sac "watch" (fire mats are raid mats) |
| Market | Hover a raid item | Its 7-day median ("Median of the last 7 days: ...") or, from Dec 9, its pre-raid price |
| Mail | Take gold from a sold auction | Logged once, no duplicate |
| Mail | Mailbox on your bank character | "Goldfang Mail" panel: gold one mail per click; "Mail <item> xN to <your main>" |
| Mail | "Take all gold", then "Take everything" | Gold only, mail after mail; then items too. COD mail is left. Click again ("Stop") to stop |
| Today | Play 10+ minutes, loot, mail it to the bank | Today's first row "Gold: ... · this session +... (~.../h)" counts the loot and doesn't drop when you mail it |
| Grinding | Kill 5+ of one mob | On the status line's hover, under "Right now:": "Grinding X: ... a kill, ~N/h ..." with move / questing pays more / busy / keep going |
| Crowd | Somewhere busy, friendly player nameplates on | Same hover: "Here now: N other players in view · ..." |
| Today | While questing, unfold "Gold today (N)" | "Best quests here: ..." when a quest here beats your questing gold per XP |
| Review | Details > Review > This week | Resale and crafts show profit after cost. Selling loot is listed apart, already counted |
| Sessions | Log out and back in on your main; Review > Sessions | The last session shows real gold, not "end unknown" or a loss |
| Scorecard | Review > Advice scorecard | Flips, resets, snipes, holds with profit; posts against market; the falling/steady calls |
| Loot | Kill and loot with auto-loot on | Review and Route count them as mob kills, not "other" |
| Loot | On a skinner, skin a corpse | Logged as skinning, not a kill, even right after `/reload` |
| Errors | An error your error-catching addon shows | Today's end shows "1 Goldfang problem · click for details" too |
| Tooltips | Turn your auction addon off; hover any item | Market, region sale, your AH, trend; "Drops from ..." with rates |
| Escape | Start a cast, press Escape | No "Goldfang tried to call SpellStopCasting" error |
| Quests | Details > Quests in a questing zone | "Available here" with givers and coordinates, most gold per XP first; "good gold" / "low gold" pills |
| Quests | Hover a quest row | The all-in breakdown |
| Quests | Click "Sorted: ..." | Switches to "Goldfang route order"; route quests marked "Goldfang route" |
| Route | Details > Route > Your route | Zones from your level by gold per level. Click one: Quests sorted by the route |
| Status | Only if a companion run's dry run fails | In Today's "Gold today (N)": "Companion problem (run at HH:MM): dry run FAILED (...)". The game still has the last working data |

## 12b. Gold while leveling (0.25.0)

| Where | Try | Should happen |
|---|---|---|
| Details > Gold | Open it (`/gf gold`); click the time row | Got an hour? steps that add up to the time; 30 min / 1 h / 2 h cycles. Mount money, Gathering that pays, Cheap now |
| A town with an auctioneer | Mount money on, 2g+ of AH goods in your bags, arrive with quests to do there | "Post on the AH: about Xg" is one of the visit's stops; opening and closing the AH ticks it off |
| A vendor stop | Bags nearly full with cloth or ore that sells | The stop's hover says "keep for the AH: ..."; the Vendor panel lists them under "Keep for the AH" |
| A mining vein or herb | Mouse over it, and over its dot on the minimap | "Goldfang: Copper Vein: ~2s a node · worth the stop" (or the skill it needs) |
| Guide box | Mount money on, in a zone with nodes you can gather | A context row (when nothing else needs the room): "Gather here: <node> ~Xs · ..." |
| AH Post tab | 40 of something that sells ~5 a day | "posting 5 of 40: about 5 sell a day here, the rest once these have"; "Most sales here between ..." under the list |
| Price alerts | `/gf watch <item link>` on something listed cheap; /reload | "cheap now: X at ... (usually ...)" once that day; Details > Gold > Cheap now |
| Welcome | A new character with no professions (`/gf welcome`) | "For gold while you level: Mining (...) and ..." under Mount money |

## 12c. Gold first (0.26.0)

| Where | Try | Should happen |
|---|---|---|
| Today | Open it with the guide on | First row "Gold: ... · this session +... (~.../h)", under it "Mount 32g/134g · Next: ..."; a click opens Details > Gold |
| Looting | Loot a pattern, a green or a stack worth 10s a level or more | One chat line "worth keeping: ... ~Xg on the AH (a vendor pays ...)"; not again for it this session |
| Login | Log in after a session of 10+ minutes | "last session (1 h 30 min): earned +... · ~... an hour" |
| A town, with a bank character | Mount money on, AH goods in your bags, a mailbox in town | "Mail your AH goods to <bank>: about Xg" is a stop; closing the mailbox ticks it off |
| A town with your trainer | At a profession's cap (75/75) at level 10+ | "Train Journeyman <profession> at <trainer>" is a stop; closing the trainer ticks it off, not asked again |
| A vendor or trainer | Mount money on; hover an item or spell costing 1g+ | "Goldfang: Mount money 30g -> 26g of 100g (...)" |
| Mount money | Details > Gold, Today's first row and the guide box's mount bar | The same figures in all three |

## 12d. Farm stops (0.26.1)

| Where | Try | Should happen |
|---|---|---|
| Levels 35-39, Mount money on | Short for the mount on the Gold page | A farm stop "... for your mount (about an hour)"; its shortfall matches the Gold page |
| At the farm spot | Farm there, hovering the step now and then | The hover says "N min left · +X of ~Y"; after an hour (or an hour's worth made) a chat line "farm stop done: ..." and the guide moves on |
| Same level | /reload | No second farm stop until the next level |

## 12e. Dungeon-held quests and the mail tab (0.26.3)

| Where | Try | Should happen |
|---|---|---|
| The Barrens, Dungeon quests on | Walk past Nalpak with no run planned | No step to take Deviate Hides, no "Loot 20 Deviate Hide" step outside. Plan Wailing Caverns (its row, or `/gf dungeon wc`): its pick-ups, Deviate Hides among them, come first, and the hides are done inside |
| A mailbox, on the Inbox | Click the Mail panel's send | The mailbox switches to Send Mail and the mail goes in the same click |

## 12f. The guide, its own addon (0.27.0)

| Where | Try | Should happen |
|---|---|---|
| AddOns list | Character screen > AddOns | Goldfang, with Goldfang Guide under it, both ticked |
| Game, both ticked | Log in | Everything as before: the guide's step, the arrow, map pins |
| AddOns list | Untick Goldfang Guide, log in | No arrow, no guide step or map pins; the guide box has your gold steps; no errors |
| Guide unticked | Details | No Guide, Dungeons, Class quests, Events or Reputation in the sidebar; Settings > Leveling guide says the guide is its own addon and it's off |
| Guide unticked | `/gf path all`, `/gf check` | "that's the leveling guide's: tick Goldfang Guide in the AddOns list ..."; the check's guide line says it isn't loaded |
| Guide unticked | A new character | The welcome window asks Mount money and sharing only |

## 12g. Something fun (0.28.0)

| Where | Try | Should happen |
|---|---|---|
| Details > Trophies | Open it | 14 trophies, earned ones with the date and character |
| Looting | Loot something worth 1g+ (10s a level) | "Jackpot! ..." in chat, coins falling, a card at the top |
| Gold page | Open it | "Today's bounty" at the top with progress; finishing it gives a card and a chat line |
| A party with Goldfang on both | Earn some gold | "Race: You +... · <name> +..." row in the guide box; leaving the party after 10 min says who won |
| Settings | Money and AH, Display | Daily bounty, Gold race in a party, Trophies and jackpots switches |

## 12h. Leaderboards, compare, tooltips, languages (0.29.0)

| Where | Try | Should happen |
|---|---|---|
| Chat | `/gf board on`, then `/gf board name Tarn` | On, then "shows on goldfang.gg once it's been reviewed" |
| Chat | `/gf board name www.gold.com` | Refused: "no links or adverts" |
| goldfang.gg/leaderboard.html | After a companion update or two | You as "A player" until the name's approved |
| Gold page | With the companion's shared data | "How you compare" (only once 5+ players at your level share) |
| Any item tooltip | Hover an AH item | "7 days: low ... · high ... · rising/falling/steady" |
| A profession window | Hover a recipe | "Mats ~... sells ~... +... each" or "Sell the mats instead" |
| Chat | `/gf brag`, `/gf tour` | A copy box with your week; the four tour cards |
| A German or French client | Play a quest with two kill objectives | The arrow goes to the mob still to do |

## 13. On certain dates

These lines are Today's gold plan: with the guide on, unfold "Gold today (N)" to see them.

| Where | Try | Should happen |
|---|---|---|
| Raid week | Dec 2-8, with Mithril or Thick Leather in your bags | Today: "Holding for raid week (opens Dec 9): ...". The Post step leaves them out. A raid mat falling 5%+ a day isn't held: "Still falling: not held, post as usual: ..." and it's on the Post step |
| Raid week | Dec 9-23 (post what's left on Dec 23) | Today: "Raids are open: post ..." for what's 10%+ over its pre-raid price; Market > Moves |
| Raid week | Dec 9 or later, without running the companion since Dec 8 | No "Holding for raid week"; "Raids are open, but the companion last ran before..." with the post / not up yet lines |

## 14. Outside the game

| Where | Try | Should happen |
|---|---|---|
| Companion | Run GoldfangCompanionSetup (from goldfang.gg, or dist/) | No Smart App Control block (it's signed). The window's 3 steps: World of Warcraft folder, sharing, start with Windows. Finish installs the addon. A tray icon with Open Goldfang, Refresh now, Quit. "Refresh now" works |
| Sharing | Companion > Settings > "See what would be sent" (or `python -m wowgold.share preview`) | Counts of what an upload would hold. Nothing is sent while sharing is off |

## 15. The guide box, redesigned (UI step 2, 2026-12-07)

The step card, the context rows, the loop strip and the XP spine. The tests drew 20 kinds of step with a font
estimate; only the game shows the real font widths and icons, so these rows are what to look at. A screenshot of any
line that ends in "..." helps.

| Where | Try | Should happen |
|---|---|---|
| Card | A step with one count (Loot Blueleaf Tuber 2/6) | The name on the left in gold, "2/6" on the right edge of the card. A long name wraps under itself; the count never gets cut off |
| Card | A step with several objectives | One line each, count on the right. A finished one turns green; once one's done a small green check line says "1 done" |
| Card | The line under the step | Who on the left in amber; "320 yd · ~45 s" and the small how-sure icon on the right. If the name is long, the distance moves to its own line instead of being cut off. From 0.29.45: when the step already starts with the NPC's name, it isn't repeated here |
| Card | Walk toward the step | Only the distance and time change, every half second; nothing jumps |
| Card | The longest kind: "Use Symbol of Life on Deathguard Falgan, then hand in A Lesson in Divinity" (or any 3-line step) | All three lines show, no "..." |
| Loop strip | Under the context rows | Small icons with "Accept 2", "Loop 3", "Hand in 2", "Next: <zone or NPC>". The one you're on is amber with a line under it; the rest gray. The icons are the game's quest and step icons (check they're not green squares) |
| Loop strip | Hover each part, then click one | The hover lists its steps; the first part also says "This loop: about N min of questing". The click opens that quest's details |
| Spine | Just over the status line | A thin gold XP bar. With finished quests in your log, a green piece after it; at the status line "+N%" in green |
| Spine | Finish quests worth a level, then hover the bar | "Hand in your N finished quests: that's level X" |
| Spine | Mount money on (Settings > Leveling guide) | A coin, "29g/144g" in amber and a thin amber bar beside it. The mount figure is no longer on the status line |
| Context rows | A one-line step with "Also here" and "As you go" both showing | Both rows show. On a tall step (a checklist) only the first; the other is on the status line's hover |
| Context rows | Bags nearly full in town with grays to sell | "Sell N gray..." shows; the bags row moves to the hover. Settings > Display > Bags row always keeps it on the box |
| Context rows | Log nearly full with a quest the route doesn't need | "Drop <quest>" one line; hover says why; click, then click again drops it |
| Combat | Pull a mob | The box fades to about 40%. Pointing at it brings it back while you hover. The item and target buttons never fade |
| Combat | A "use it here" step: fight at the spot while the item button glows | The box stays at full while the button glows |
| Combat | Settings > Display > Fade the guide box in combat, off | No fading |
| Colors | Look at the whole box | Gold for the step, amber for where, white for the context rows, gray for later things, green for done, red only for warnings. Nothing else |
| Speed | Details > Settings > Help > Speed after an hour of play | No new "Guide box" entries over 5 ms |

## 16. Catch-up card ("Starting from here", 2026-12-07)

Best on a character above 10 that's never had the guide, with 10+ quests (or a test: Details > Guide > Catch up from
here on any character). Dropping quests is the game's own abandon, run by Goldfang: only the game shows whether it
takes them all from one click.

| Where | Try | Should happen |
|---|---|---|
| Guide box | Log in a character above 10, new to the guide, 10+ quests; answer its first questions | "Starting from here: sort out your N quests first?" with Start and Not now. Hover: what it'd do |
| Guide box | Not now; then /reload and log out and in | Never asked again. Details > Guide still has "Catch up from here" |
| Guide box | Start | A card at the top: "Starting from here: Drop N quests the guide won't use", four lines under it, Drop these N and Skip |
| Card | Hover it | Each quest to drop with why. No quest in it that the guide sends you to |
| Card | Click Drop these N, wait 10 s | It goes back to "Drop these N"; nothing dropped |
| Card | Click Drop these N, then Yes, drop N | All N gone from the quest log in one go, chat lists them. If only one goes per click, note it: the card then still works one click at a time |
| Card | Try the drop in combat | Chat: dropping waits till you're out of combat. Nothing dropped |
| Details > Guide | While on the drop part, click a quest | "kept": the card's count drops by one and that quest stays |
| Card | After the drop | "Finish N quests close by first": the guide's steps are those quests' hand-ins and objectives, nearest first, each saying "catching up". No new quests taken on the way |
| Card | Hand them in | The card moves on by itself: Bag space (only if nearly full), Flight paths (only if the route's next zones have ones you lack), then "You're caught up" for a moment |
| Card | Bag space, Nearest vendor | The arrow points at the nearest vendor; the bags row sells with a click there |
| Card | Flight paths, then fly past one | Lists them by zone; the guide's own "Get the flight path" shows when you're by one. Got it ends the card |
| Card | Skip on each part | Next part; the line says "skipped". Skip on Finish: the guide's steps go back to the route's order at once |
| Level 1 | A brand-new character | Never asked, even later with a full log |

## 17. Profession coach

The tests can't open the game's profession window, pick a recipe in it or see where the panel sits, so these rows are
what to look at. A screenshot of the panel beside the window helps.

| Where | Try | Should happen |
|---|---|---|
| Professions | Details > Professions, click Cooking (or any crafting profession) | Details > Crafting opens with that profession on top: "Cooking 75/150", then its next steps. Your other professions are below, one "Show <profession>" row each; a click unfolds one |
| Professions | Same page, "Your climb" under a crafting profession | Opens the same page for that profession |
| Trainer line | A profession 50+ under its cap of 75 (or 125+ of 150) | A line "Journeyman at 50: <trainer>, <zone>", or "Train Journeyman now: ..." once you can. Click it: the arrow points at the trainer |
| Trainer line | Cooking or First Aid at 125+/150 | "Get Expert now: the Expert Cookbook, from a vendor" (First Aid: the Expert First Aid book). At 225: "Artisan at 225: a quest" |
| Own mats | A miner with copper ore in the bank and a Blacksmithing plan that needs copper bars | Steps say "Take from the bank: Copper Ore xN" then "Smelt: Copper Bar xN"; only bars your ore doesn't cover are bought |
| Own mats | Smelt Tin known but never opened the smelting window | Tin ore in your bags is smelted too (the game tells Goldfang you know it). After the companion's next run the plan has it as well |
| Alts | An alt holds the ore (seen by the companion) | "Mail from your alts: Copper Ore xN (<alt>)" before any buying |
| Cooking | A Cooking plan whose meat drops from mobs near your level | "Keep as you go: <meat> xN" (hover: which mobs, which zones), not a buy |
| Panel | Open Cooking (or First Aid, or a crafting profession) | A small Goldfang panel sits beside the window's top right, not over it: "Next: <recipe> xN (75 -> 80)" and "mats for 3, need 2 <mat>". Nothing in the game's own window moves or changes |
| Panel | Click the panel's "Next" line | That recipe is picked in the window (selected and shown on the right). Note whether it works in the Cooking, First Aid and Blacksmithing windows |
| Panel | Craft one | The "mats for" count goes down by one within a moment |
| Panel | A rank due | The panel's bottom line says where to train it; click it, the arrow points there |
| Panel | Click its "x" | It hides; it's back next time you open the window |
| Panel | A profession with no plan (no companion) | It suggests the orange (else yellow) recipe you can make now, or doesn't show at all |
| Panel | Enchanting (its own window on some clients) | The panel shows beside it, or doesn't show; no error either way |
| Guide box | Stand by your Cooking trainer with Journeyman due | A row "Cooking: train Journeyman here". Click: the arrow to the trainer |
| Guide box | Quest where the Cooking plan's meat drops, while short of it | A gray row "As you go: keep <meat> (Cooking)" when there's room for it; else on the status line's hover |
| Speed | Craft 20 in a row with the panel open | No hitch; Details > Settings > Help > Speed has no "ProfCoach" entry over 5 ms |

## 18. Dungeon entries and pickpocketing (2026-12-08)

The tests can't tell what Forever's client gives addons inside a dungeon. `/gf check`'s "Dungeon entries" line says
what Goldfang saw: send it from inside a dungeon.

| Where | Try | Should happen |
|---|---|---|
| /gf check | Inside any dungeon | "Dungeon entries: <dungeon> 1 this hour (limit 5 a dungeon an hour); here: <dungeon>, instance id <number>". "not given" or no "here" part means the game hid it: send the line |
| /gf check | Inside, after targeting a mob | The line ends "run ids readable" or "run ids secret". Either is fine; send which |
| Counting | Enter a dungeon, leave, reset it (right-click your portrait: Reset all instances), enter again | 2 entries (Details > Gold, "Dungeon entries"). Die and run back in without a reset: still 2 |
| Counting | A 4th entry in one dungeon within the hour | Chat: "<dungeon>: entry 4 of 5 this hour. One more, then wait till <time>." The Next box: "Dungeons: 4 of 5 this hour, next free in N min"; its hover lists the times |
| Counting | `/reload` inside, and log out and back in inside | The count doesn't go up |
| Dire Maul | Enter East, then North | One "Dire Maul" count of 2. If the game lets you in more than 5 times an hour across wings, say so |
| The limit | If the game ever says "You have entered too many instances recently" | The Next box: "Dungeons: the game says too many, try again in N min". Note what Goldfang had counted then (Details > Gold) and whether another character of yours had been in |
| Rogue, leveling | A rogue with Pick Pocket, on a step to kill humanoids (after the companion's next run) | Near them, out of combat, a row "Pick Pocket first: <mob>"; it goes after a Pick Pocket or 90 s, and doesn't come back for that camp |
| Rogue, 58+ | Details > Gold | "Pick pockets in Blackrock Depths": the reported rate, 7 steps, the warnings. "1. Get there" click points the arrow at the entrance |

## Dropped from the last list

Seen working on 2026-11-16: login with no errors, the bank character's Today card, data carried over from the old
name. Replaced by 0.23.0: the old summary window and Guide box rows, and Snipe stopping at each deal (now a list).

Dropped when the list was checked against 0.29.44 (2026-12-07):
- Before you start: "This time only: quit the game and start it again" (done long ago).
- 1: Window "-" folds back into the guide box (the middle window is gone since 0.29.28; Details closes with its "x").
- 1b: At a Size other than 100%, Open then "-" lands in the same spot (no window opens in place of the box any more).
- 1c: A macro `/click GoldfangTargetButton LeftButton 1` (the game won't run a button's macro from a macro; use the right-click "Goldfang Target" macro, section 1d).
- 1d: "As you go" row (same as section 4's).
- 1d: The arrow round a camp 3+ levels over you (same as section 4's two camp rows).
- 1d: Town visit with several stops and a vendor stop (same as section 6's town visit rows).
- 1d: Fill your bags (merged into section 6's Bags rows).
- 1d: Over-level a zone on the Fastest route (same as section 6's gray quest cleanup row).
- 1d: Talk to a flight master to learn the path (same as section 6's "Get the flight path" row).
- 1d: Details > Settings by category with a scroll bar (same as the smoke test's Settings row).
- 1d: The companion tray's "What to share" menu (the tray has only Open Goldfang, Refresh now and Quit now).
- 3: Read the guide box top to bottom (section 15 has the new layout).
- 3: Walk toward the step, yards count down (section 15's "Card: Walk toward the step").
- 3: Hover the XP line for "Right now" (merged into the status line hover row; the pace is on the XP bar, section 15).
- 3: Log out with the window open, log back in (same as section 1c's first row).
- 4: Disrupt the Attacks, each objective on one line with counts (section 15's "A step with several objectives").
- 5: An old character with Fast, Gold or Balanced (one-time move of old route names).
- 5: An old Completionist character asked only about Mount money (one-time).
- 5: Fastest's Why lines talk of "XP per minute" or "gold per level" (the route is one journey now; section 4's Why row).
- 6: A new Orc or Troll's order through Durotar (the routes were rebuilt since, planner 49; the play-through judges them).
- 6: Today's "Level up" step on a low skinner (there's no such step now).
- 6: Training on level-up, trainer, coordinates, "about Xs" (merged into the first Training row).
- 6: `/dump C_TaxiMap.GetTaxiNodesForMap(1411)` (answered: Forever marks every flight path discovered, so Goldfang goes by the flight maps you open).
- 6: "Make this inn your home" with 12+ steps left (merged into the Inn row; the rule changed in 0.29.32).
- 10: Details > Quests leaves out event quests (same as section 1b's row).
- 11: Post 3 or more auctions for the deposit re-measure (one-time, after the Nov 17 AH change).
- 12: Log in on each character once so the companion knows its faction (nothing to see; done).
- 12: "Ledgerwright (Goldfang's old name) is still on" (only if the old addon is ticked; long gone).
- 12g: The first login after 0.28.0, "you've earned N trophies already" (one-time).
