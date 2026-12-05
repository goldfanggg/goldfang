# Goldfang: in-game test checklist

Updated 2026-11-28 for 0.24.0, the first beta: section 1d is everything new since 0.23.0. Sections 1b and 1c are
from earlier rounds; rows you've already passed there can be skipped.

## Before you start

- **This time only: quit the game and start it again.** New files were added since you last played (Events.lua, the guide's
  buttons, key bindings, party sync, Pack.lua and more). The game only loads new files when it starts.
- After that, `/reload` picks up a new install.
- Work top to bottom. The riskiest things come first. Skip a row that can't come up today.
- Play your main for most of it. A few rows say "your bank character".

## When something looks wrong

Send back:
- The red "Goldfang error: ..." line from the bottom of Today, copied exactly. `/gf check` shows it too.
- A line with "Data.lua's ... wouldn't build" comes from the memory work. Send it word for word.
- A screenshot when it looks wrong but there's no error.
- The section and row, which character, its level and zone.

## 1. Smoke test (about 5 minutes)

| Where | Try | Should happen |
|---|---|---|
| Login | Start the game | No error popup. No red "Goldfang error" line in chat |
| Check | `/gf check` | Every line `+` or `!`, none `x`. "Goldfang errors: none today". "Levelling guide: on: ..." with your step |
| Next box | Look at the screen | The "Next" box: your goal and %, the guide's steps one line each with an icon, then "Quests n/max". "Open", "-" and "x" in its title bar |
| Next box | Click "Open" | It opens in place into the Goldfang window: Today and Plan tabs; "Details" on the right. The "g" sits over the window's top-left corner, bigger than the title bar, with no square behind it; dragging the title bar still moves the window |
| Window | Click Today, Plan | Each one fills in. No blank page |
| Details | Click Details, then each entry under "Settings" in its sidebar (Goal, Levelling guide, Quests and party, Money and AH, Characters, Display) | Each one fills in with its own settings. A page longer than the window has a thin gold bar on the right: wheel and drag both scroll it; a page that fits has none |
| Window | Click "-" | It folds back into the Next box, in the same spot |
| Details | Open, then "Details" | "Goldfang Details" with 12 sections down the left |
| Details | Click every section once: Guide, Dungeons, Events, Reputation, Professions, Route, Quests, Crafting, Market, Flips, Characters, Review | Each shows rows, or one "Nothing here yet" line. No error |
| Arrow | Look near the top of the screen | A gold arrow, the distance in yards, the step, its zone and coordinates |
| Today | Scroll to the bottom of Today | No red "Goldfang error" line. The grey "Prices from HH:MM" line is there |

## 1b. Changed on 2026-11-22 (after this list was first written)

| Where | Try | Should happen |
|---|---|---|
| Quests | Details > Quests on Vzi | No other class's quests, no Alliance quests, no Darkmoon deck or other item-started quests unless the item is in your bags |
| Quests | Same list | A Blacksmithing or Mining quest only if you have the profession at its rank. Zones say a name, not "?" |
| Quests | An alt at level 1-14 | "Other zones" has no other race's starting-zone quests (they show when you stand in that zone) |
| Quests | Any level | No Winter Veil presents, Lunar Festival elders or other event quests in either list. Search "winter" still finds them |
| Tooltip | Hover Okra, Smooth Pebble or Incendicite Ore | "Mostly expires unsold on your realm" |
| AH | Snipe and Flips | None of those items |
| Size | Ctrl+mouse wheel over the window | The Details > Settings > Display > Size pill changes with it; the Next box, arrow and buttons resize too, not just the window |
| Window | At a Size other than 100%: Open, then "-" | The window opens and folds back in the same spot as the Next box (it drifted before) |
| Chat | `/gf maxprice 400`, then `/gf maxprice 150` | First: "usage: /gf maxprice 120 (percent of the plan's price, 50-300)". Then: "Buy tab max price = 150% ..." and Details > Settings > Money and AH shows 150% |
| Buttons | A guide step at an object (a chest, a present, a dock) | No crosshair target button. At an NPC or mob there is one |
| Guide | `/gf skip` on a "Grind to ..." step | "Guide: can't skip ...: no quests on your route open before then ..." (it said nothing before) |
| Rewards | Open a quest's reward window with an item you've never seen | The best-value mark appears a moment later (it was missing) |
| Check | `/gf check` | Ages say "just now" or "N min old", never "-3 min old" |
| Today | On Vzi | Your bank and alt lines name each one's own goal ("Name's Mount at 40"), not always "mount" |
| Trainer | On an Alliance alt, if you make one | "Train at your class trainer" points at an Alliance trainer, and it has quests and a guide straight away |
| Settings | Details > Settings > Goal, on a character with no goal yet | The Name row: "(suggested: set any part to pick your own)" |

## 1c. Changed on 2026-11-26 (needs the next install)

| Where | Try | Should happen |
|---|---|---|
| Window | Leave the window open on Today (or folded to the Next box); `/reload`, then log out and in | It comes back as you left it, not on Details |
| Arrow | A step for Gazrog at the Crossroads (he stands outside the inn) | Straight at him: no "the way in" |
| Buttons | A macro: `/click GoldfangTargetButton LeftButton 1` | Targets the guide's mob or NPC, as the button does |
| Travel | On a Horde character in Hillsbrad or Tirisfal with the next steps in Stranglethorn | "Take the zeppelin to Grom'gol" from Undercity's tower, "quicker than going overland"; once landed, the step goes |
| Travel | Next step on another continent, the dock far off and a flight path you know near it | "Fly to <zone>" first, "on the way to the zeppelin ..." (or boat); after landing, "Take the ..." at the dock |
| Learning | Stand still 5+ minutes with a quest in your log, then hand it in | `/gf learned`'s quest time for it counts only the minutes you were moving, fighting, looting or casting |

## 1d. New in 0.24.0 (2026-11-27 and 28)

| Where | Try | Should happen |
|---|---|---|
| Next box | A step on the guide | A **Skip** button on the step you're on; it skips (doesn't open the window). Right-click the step skips too |
| Next box | Stand at an NPC with several quests | One step: "Accept 3 quests from ..." naming three, then "+N more" |
| Next box | A kill quest whose mobs are spread over the zone | An "As you go" row while you're anywhere in the zone, not a trip of its own |
| Next box | Away from your home town, a hand-in ready in town and the next stop out of town nearer you (Agamand Mills: Brill's hand-in, Bandarion Keep next) | The nearer stop first, its why "on the way: then back to <inn>" or "nearer from here: then hearth to <inn>"; then the hearth home |
| Report | `/gf bug`, write a line, Save (companion on: Send ticked) | "report saved" in chat; after a /reload, the companion's next run logs "reports: 1 sent" and it shows in the Discord channel |
| Report | Report at the top of Details; Idea; Copy text | The copy box with the whole report highlighted, Ctrl+C copies it |
| Arrow | Walk toward a camp of mobs 3+ levels over you | The arrow goes round it; "elite camp" or the level on its own line under the distance |
| Guide | An escort whose giver stands among mobs well over you | Held ("come back at level N") until you've levelled; never offered as a step you'd die on |
| Town | Walk into a town with several stops | The stops one after another in a fixed order, not flipping between quests; a vendor stop when your bags have 4 or fewer free slots or your gear is at 30% or lower |
| Bags | Fill your bags | The least valuable item shows (any quality). At a vendor click sells it; shift-click deletes it (the game asks first for anything good). Quest items, gear that could be an upgrade, food and reagents never show |
| Guide | Before a hearth, flight or boat with quest objectives within ~250 yd | Those objectives come first |
| Guide | A quest needing an item a vendor sells (thread for a delivery) | "Buy <item>" with the vendor's name |
| Arrow | A quest NPC in a cellar or upstairs (the Brill inn's cellar) | "(downstairs)" or "(upstairs)" on the step, "take the stairs down" at the spot |
| Arrow | Inside a building, the NPC inside too | Points straight at them, not "the way out" |
| Guide | Over-level a zone on the Levelling route | The grey quests there are offered for dropping; a class quest the guide is still sending you to never is |
| Guide | A warrior class quest many trainers give | The trainer on your map, not one in another city |
| Training | Open your class trainer | `/gf train` says what's due and that the list came from your trainer; the Train step only shows when something new is due |
| Flight paths | Talk to a flight master | Learned; "Get the flight path" goes away and says why while it's there |
| Target macro | Right-click the target button | "Goldfang Target" macro on your cursor; put it on a bar. It changes with the step after a fight, puts a star on the mob |
| Buttons | Drag the target or item button during a fight | No "protected function" error. Shift-drag out of combat still moves it |
| Windows | Look at every Goldfang window (main, Details, Next box, AH, vendor, mail) | The big "g" over the top-left corner of each |
| Details | Settings | In Details by category, with a scroll bar on a long page |
| AH | Scan prices | The button shows "Scanning: 40%" and turns back when done; close the AH mid-scan: "scan stopped" |
| Rulesets | Log a PvP-ruleset character, then a Normal one | Each has its own goal, plan, characters list and auction prices; totals say whose characters they count |
| Market | The raid list (Details > Market) on either ruleset | Raid consumables with buy or sell calls (not all "watch"), the dates spelled out, and one buff food on the list |
| Route | `/gf steps` on a Horde character | No cloth donation quests ("A Donation of ...") on the route |

Outside the game (the companion):

| Where | Try | Should happen |
|---|---|---|
| Setup | Tray > Setup..., "What to share..." | Five settings (auction prices, how your auctions sold, levelling, drops and gathering, error reports), each ticked; Preview shows what they'd send |
| Tray | "What to share" menu | The same five, each with a tick; clicking one says "shared" or "not shared" |
| Sharing | Turn sharing on | The tray says how shared data is published (combined only, CC BY 4.0, no names) |

## 2. Packed data (the riskiest part)

Data.lua, Prices.lua and Quests.lua are now packed. Some parts load only when something first reads them. A part
that fails should show as a "Goldfang error", not as an empty view. So open each thing once, then check Today.

| Where | Try | Should happen |
|---|---|---|
| Review | Details > Review | "This week", "Advice scorecard", the "Gold" chart, "Selling", "Sessions", "Crafting margins". No "Review unavailable" |
| Review | Click a crafting margin | Its profit-by-day bars |
| Review | `/gf stats` | Opens Details > Review (the old Stats tab lives there now) |
| Market | Details > Market | The market rows, raid prep, then "Price movers" at the end |
| Characters | Details > Characters | Each other character's errands and gold, and "What you hold" |
| Today | Open Today | "Your other characters" near the end: a row per other character |
| Route | Details > Route | "Your route", your rates, "Questing by gold", "Mob farms" |
| Crafting | Details > Crafting | The climb, "Crafts for ..." and "Shopping list" |
| Bank | Log in on your bank character; open Today and Details > Characters | Its own lines load. No error |
| Tooltips | Hover 20+ items: bags, bank, AH, vendor | A "Goldfang" block: Market, Post at least, your sales, trend. "Drops from ..." with rates on mob drops. No lag |
| Names | Look at item names in Snipe, Crafting, Market, Mail | Real names everywhere, never "item 1234" |
| Quests | Details > Quests; click 5 quests | Each opens: objectives, where, hand-in, gold |
| Map | Open the world map in 2 or 3 zones | Quest pins show in each |
| Snipe | AH > Snipe > "Start auto-scan"; leave it 5 minutes | "Checked N items" keeps climbing. No error |
| Memory | `/run UpdateAddOnMemoryUsage() print(GetAddOnMemoryUsage("Goldfang"))` right after login | About 6,000 (KB). The dry run measured 5.8 MB. Under 10,000 is fine |
| Memory | Same command after all the rows above | Higher is normal. Send both numbers |
| Check | `/gf check` again | "Goldfang errors: none today" |

## 3. The one window and the Next box (0.23.0)

| Where | Try | Should happen |
|---|---|---|
| Next box | Click "-" | Just the title bar: "Next  your goal · N%". "+" brings it back |
| Next box | Click "x" | It hides. Chat: "Next box off: /gf next (or Details > Settings > Display > Next box) brings it back." `/gf next` does |
| Next box | `/gf`, then `/gf` again | The window opens where the box is, then folds back |
| Next box | Drag the box somewhere else; Open; fold back | It opens and folds back at the new spot |
| Next box | Read it top to bottom (guide on) | Your goal on the left, "level N · P%" on the right, a thin gold bar under them. The step you're on in an amber card with an edge, a bigger icon and "who · NN yd" under it; the next steps in grey, one line each, close together. A thin line, then "Gold: ..." and your XP pace as two tight lines. A thin line, then "Quests  n/max · X to hand in" with a + (folded, even if you'd opened it before this version) |
| Next box | Details > Settings > Display > Size at 60% and 160% | The box shrinks and grows whole: nothing overlaps, the card's edge and the dividers stay lined up |
| Next box | Hover the step you're on | Its tooltip: the step, "from who · zone x, y", "Why: ...", "Click: the quest's details" |
| Next box | Walk toward the step | The yards under it count down (every half second) |
| Next box | Hover the "Gold:" line, then click it | All the gold steps with their detail; the click opens Today |
| Next box | Hover the XP line | "Right now": grinding, how busy it is, a dungeon or event, your pace |
| Next box | Click "Quests n/max" | Your quests open under it (- folds them); stays that way after a /reload |
| Next box | Turn the guide off (`/gf guide`) | The gold steps numbered in full, "Right now" with its lines, your quests open, as before |
| Next box | Click a quest | Details > Quests opens at that quest |
| Next box | Click a numbered step | It does the step's action, or opens Today |
| Next box | Quest blocks (opened) | "[level] Title", objectives (green when done), "> where next" in yellow; "+ N more quests" past 6 |
| Login | Log out with the window open; log back in | It opens again |

## 4. The levelling guide and arrow

On your main, under level 60.

| Where | Try | Should happen |
|---|---|---|
| Next box | Look at the step you're on | "Accept X", "X: objective" or "Hand in X", with a ! / ? / sword / bag icon. Under it: "NPC · NN yd" (another continent: "NPC · zone") |
| Today | Open Today | "Levelling guide" at the top: 3 steps, the first with a "now" pill |
| Guide | Accept the quest it says | Within a second or two the step moves on and the arrow turns |
| Guide | Finish a quest's objectives | The step becomes "Hand in X"; then the next step |
| Guide | Two quests with objectives in one spot | One step: "kill the scouts · collect their badges". The arrow points at the nearest |
| Guide | A quest with several objectives in one camp (Disrupt the Attacks) | One step lists each: "Kill Razormane Water Seeker 1/8 · Kill Razormane Thornweaver 1/8 · Kill Razormane Hunter 0/3", the quest's name under it |
| Guide | A quest whose mobs are all over the zone (Raptor Thieves, Plainstrider Menace, The Zhevra in the Barrens) | No step sends you after them: "As you go: Loot Raptor Head 1/12" on the Next box anywhere in the zone; a step to finish it only once the rest of the zone is done |
| Arrow | Head for a step with a camp 3+ levels over you on the straight line | The arrow points past the camp's side: "N yd round the level 16-18 Sunscale Scytheclaw"; past it, it turns back to the step |
| Arrow | A step inside a camp 3+ levels over you | No way round: "among the level X-Y <mob>" after the yards |
| Guide | Is the order sensible? | Pick-ups at a camp together, nearest objectives first, hand-ins as you pass, then the follow-ups |
| Guide | Read the Why line | Something like "here in Zone: the best for your level right now" or "Zone pays N% more gold per level than here" |
| Arrow | Walk around | It turns smoothly. Yards count down. Under 10 yards: a green tick and "You're here" |
| Arrow | A step on another continent | Faded arrow, "on another continent" |
| Arrow | Hover it | Tooltip with "Why: ..." and "Drag to move" |
| Arrow | Drag it; `/reload` | It stays where you put it |
| Arrow | Go into a dungeon | The arrow hides |
| Skip | `/gf skip` | Chat: "Guide: skipped ...". The next step shows |
| Skip | `/gf unskip` | The skipped step comes back. With nothing skipped: "Guide: nothing skipped." |
| Stay | `/gf stay`, then again | "Guide: staying in Zone ..." and the Why says so. Again: "Guide: following the route again." |
| Details | `/gf steps` (Details > Guide) | "Next", "Class quests and training", "Zone: N steps left", "Skipped", "The route: N zones" |
| Details | Click a skipped quest | It comes back |
| Details | Click a zone under "The route" | The guide goes there next. "Follow the route again" appears; click it to undo |
| Class quests | Reach a level with a class quest | A step with "Why: your class quest" |
| Guide | `/gf guide`, then again | "Levelling guide off": guide lines and arrow go. Again: back |
| Arrow | `/gf arrow`, then again | The arrow hides, then comes back |
| Bank | On your bank character | No guide and no arrow. `/gf check`: "Levelling guide: off on a bank character" |

## 5. Levelling and Completionist routes, Mount money

| Where | Try | Should happen |
|---|---|---|
| New character | Log in with the guide on | The Next box asks "Levelling or Completionist?", then "Help with mount money?", then dungeon and group quests |
| Old character | Log in on a character that had Fast, Gold or Balanced | Not asked again. Fast is Levelling with Mount money off; Gold and Balanced are Levelling with it on |
| Old completionist | Log in on a character that had Completionist | Asked only "Help with mount money?" |
| Settings | Click the "Route" row | The pill goes Levelling > Completionist > Levelling. The steps change each time |
| Settings | Click the "Mount money" row | The pill goes on and off |
| Chat | `/gf path completionist`; then `/gf path` | "Guide: the Completionist route." Then it says the current route |
| Chat | `/gf money on`; then `/gf money off` | "Mount money on: ...", then "Mount money off." |
| Levelling | Read the Why lines | They talk about "XP per minute" with Mount money off, "gold per level" with it on |
| Mount money | Be short of 100g a few levels before 40 | A farm or gather step for your mount. With Mount money off, none |
| Completionist | Switch to it | Why: "completing Zone (completionist)". Grey, group and dungeon quests stay in |
| Per character | Change the route on one character; log in on another | The other keeps its own route and Mount money |
| Settings | Set your usual route back | Done |

## 6. Around the guide

| Where | Try | Should happen |
|---|---|---|
| Quest log | Get within 2 of a full log | The "Quests n/20" count turns red |
| Cleanup | Carry a quest the route doesn't use | Next box: "Drop Quest name" with "not on Goldfang's route" or "grey: no XP left in it, and it's elsewhere" |
| Cleanup | Click the Drop line | It turns red: "Yes, drop Quest name". Click again: the quest is dropped. Leave it 10 seconds: back to "Drop", the quest kept |
| Town visit | Walk into a town with 2+ hand-ins or accepts at different NPCs | Next box: "In <town>: 1 of N · then ..."; walking round town doesn't change the order; it counts down as you hand in and accept |
| Town visit | Same, bags at 4 free slots or fewer | A stop "Sell at <vendor>" in the list (with worn gear at a repairer: "Sell and repair at ...") |
| Town visit | Gear at 30% or less, town with a repairer | A stop "Repair at <vendor>"; a town without one: "Gear at N%: no repairer here, repair in the next town" (on the visit row's hover) |
| Town visit | Open and close the vendor's window | The vendor stop is gone for this visit |
| Town visit | A town where the route comes back later for a quest from someone there | Its accept is a stop of this visit ("(for later)" when the route marks it); its objectives don't come up until the route's later round |
| Cleanup | Levelling route, a grey quest in your log, its mobs away from you | The guide doesn't send you to it; Next box: "Drop <quest>", "over-levelled: grey now, the levelling route won't do it" |
| Bags | Bags at 4 free slots or fewer | Next box: "Bags full: <item> xN · <worth> · shift-click to delete"; hover says what's never suggested |
| Bags | Click the Bags row away from a vendor | Nothing happens but a chat line; shift-click deletes it (the game asks first for anything good) |
| Bags | Click the Bags row at a vendor | It's sold (Buyback has it) |
| Cleanup | `/gf cleanup` | "Quest log n/20: N the guide won't use ..." and the list. Or "the guide uses everything in it." |
| Full log | An accept step with a full log | Why: "your quest log is full: drop one first (/gf cleanup)" |
| Rewards | Hand in a quest with a reward choice | Each reward shows what it sells for. The best is green: "best · Xs" ("AH" when the AH pays more). Nothing is picked for you |
| Rewards | Same | Chat: "Rewards: [item] sells for the most, ..." |
| Group quests | An elite or group quest step | The name ends "(group quest)" or "(group of N)" |
| Auto-accept | Details > Settings > Quests and party > Auto-accept quests (or `/gf autoaccept`), then talk to a quest giver | The guide's quests are taken one after another; others (not on your guide, grey, repeatable) wait for you to click Accept. Off by default. With the guide off, any quest is taken |
| Learning | Walk out of a cave (the Valley of Trials den), go back in, and have a step outside | The arrow: "NN yd the way out", pointing at the mouth you used |
| Learning | Inside a cave, a kill step whose mobs are above you | Not "You're here": "outside: find the way out" |
| Learning | A kill step (Sting of the Scorpid) | The arrow points where the mobs mostly are, not a lone spawn |
| Learning | Walk somewhere round an obstacle, then have a step there later | The arrow: "NN yd along your route", following where you walked |
| Learning | After walking round something to a step, open the world map | The route line bends along where you walked, not straight across. Inside a cave: to its mouth first |
| Learning | Open the world map and walk on with it open | Within a second or so the route line starts from where you are now, not where you opened it |
| Learning | Talk to a quest giver inside a building (after walking out of it once), then go outside with its accept or hand-in step next | The arrow: "NN yd the way in", pointing at the door you used; the map's line goes through that door |
| Learning | Same, back inside the building | The arrow points straight at the giver (no "the way out") |
| Learning | Skip the same quest twice (`/gf skip`, `/gf unskip`, `/gf skip`) | The Next box asks "Leave ... out from now on?" with Yes / No; Yes: gone on an alt too, and in Details > Guide under "Left out" |
| Learning | In a party with another Goldfang, both with Learn from your play on, one of you has walked a route | A few seconds after grouping, the other's arrow and map line follow it. No chat spam, no errors |
| Learning | Talk to a quest giver, loot a few mobs, hand in a quest | Nothing to see yet: it's used next time (and `/reload` keeps it) |
| Learning | Loot one of several quest objects (Abandoned Training Weapons, or any "collect from objects" quest) | The arrow and pins move on to the others, not back to the one you emptied |
| Learning | Jump down a ledge, then have a step back up top | The arrow doesn't route you up the ledge you jumped down |
| Learning | Ride a boat or zeppelin, then `/gf learned` | The route count didn't jump by the length of the crossing |
| Learning | Accept a quest, `/reload`, hand it in | `/gf learned`'s quest times went up by one |
| Learning | Stand AFK or in a city for 15 minutes with a quest step first | Afterwards that quest doesn't count as slower (Levelling route unchanged) |
| Learning | `/gf learned` after a few minutes' play, then again after walking out of a cave, talking to someone indoors and handing in a quest | Each line's numbers go up: routes walked (and here), ways out, NPCs (indoors), quest times. In a party with Goldfang: "From your party" goes up too |
| Training | A new character at its class trainer (or any level with a spell you haven't learned) | "Train at your class trainer": the spells by name (Immolate, Battle Shout...) and the cost. Learn them: the step goes |
| Training | A talent or quest spell's next rank (Holy Nova, Searing Totem) without the talent or quest | Not asked for |
| Auto-accept | Hold Shift as you start talking to one, let go, click a quest | Nothing is taken for the whole visit: the quest page waits for your Accept |
| Auto-accept | With it on, click a quest Goldfang passed over (grey, not on the guide) | Its page waits for your Accept |
| Auto-accept | A party member shares a quest | It waits for your Accept |
| Auto-accept | Full quest log, talk to a flight master or innkeeper who also gives quests | Their own page (flights, inn) shows, no quest page opens |
| Auto turn-in | A reward to choose: close it, talk to the NPC again in the same visit | The NPC's page, not the same quest again |
| Quest item | Accept Lazy Peons, then do another step near the peons | The item button shows the Blackjack. Tooltip: "Use Foreman's Blackjack on Lazy Peon". Click it: the nearest Lazy Peon is targeted and woken (a peon that's already awake: "invalid target", try again) |
| Quest item | A quest whose item you use on the mob you're fighting | In combat the button uses it on your target, not the nearest one of that name |
| Training | A spell due that costs more than you have (6c, a 1s spell) | No Train step. Get the money: it comes back. Enough for some: "...; N more for Xs once you have it" |
| Guide | Talk to a step's giver who has no quest for you (Pa'zula without Enchanting) | Chat: "Pa'zula doesn't offer A Pain in the Neck to you yet ...": the guide moves on; after a level-up it's back to try again |
| As you go | Walk through another quest's mob area while on a different step | The Next box: "As you go: <objective>" with a sword icon |
| Route | A new Orc or Troll through Durotar | The valley finished before Sen'jin (Vile Familiars handed in there); Sen'jin, the islands and the coast; Razor Hill; the north; then Orgrimmar. No walk back south at the end |
| Route | Leave a zone with its quests done | "next on your route, <zone>": the route's next zone, not one that "pays more" |
| Dungeon quests | The first dungeon quest's accept step | The Next box: "Dungeon quests in your route?" Yes / No. No: those steps go, solo questing only. `/gf dungeons` and Details > Settings > Levelling guide > Dungeon quests change it |
| Hand-ins in town | Come back to a town with quests ready to hand in there | The hand-ins come first, nearest first, before the route sends you out; an off-route one (The Adventurer at Brakk) too, never "Drop" |
| Quest items | Loot an item that starts a quest (the Dull Storm Orb from a Dustwind Storm Witch) | First step: "Start A Simmering Storm: use Dull Storm Orb", item button on it; once taken, its hand-in with the zone's steps |
| Inn | Stand by an inn in a zone with 12+ route steps left, home elsewhere | "Make this inn your home"; not at your own inn |
| As you go | Quest at the Dustwind Savages with Threat from Below in your log | No "As you go: Naga Spinefin" (the naga are below the cliffs) |
| Target star | Click the target button on a mob or NPC step | The mob or NPC is targeted with a gold star on it (Details > Settings > Quests and party > Mark the guide's target) |
| Spare quests | Answer No to dungeon quests (or turn Group quests off), then carry on in the zone | Quests that weren't in the route before come up after that point, in zones you're already in, not behind you. Back to Yes: they go again (unless you've taken them) |
| Re-plan | Sen'jin with Legging It, Practical Prey and the Echo Isles quests to do: swim to the islands first | The island step comes first ("the shortest way round from where you are"), then the others; walking about doesn't flip the order |
| Re-plan | Swim somewhere, then a step across that water | The guide may prefer the stops on your side first (swimming counts as slower) |
| Escorts | An escort's accept step (Missing In Action, Protecting the Shipment) | "Accept X (escort)"; its steps straight after, before anything else |
| Level up | Today's Level up step on a low skinner | Only skinning loot for your skill (no Brilliant Chromatic Scale at 27) |
| Timed quests | A timed quest's accept step (MacKreel's Moonshine, Trial of the Lake, Tooga's Quest) | "Accept X (timed: N min)"; the next steps are its own, before anything else |
| Group quests | Reach the accept step of a group or elite quest | The Next box: "<name>: a group quest", "Made for N players, level L. Do it?" with Yes / No. No: it's gone from the guide. `/gf group` twice: asked again |
| Quest log | 37+ quests in your log | The Next box suggests one to drop: "your log is nearly full: grey..." or "...its turn comes furthest along the route". Never one that's complete |
| Hard objectives | An area with a quest 2+ levels over you | Its objectives come at the end of the area, after the rest |
| Arrow | A step for Lar Prowltusk (Thwarting Kolkar Aggression, by Sen'jin) | The arrow points at the nearest point of his path: "Lar Prowltusk walks a path here: look along it"; the Next box: "Lar Prowltusk (walks a path) · N yd" |
| Arrow | Walk around inside the Den, then get a step for Nartok (or any NPC inside) | The arrow points straight at them, not "the way out". From outside: "the way in" |
| Arrow | A kill step with a small camp by you and a bigger one further on (Scorpid Workers from the Den) | The arrow goes to the bigger camp |
| Arrow | Stay at a camp with nothing left to kill for a minute (enemy nameplates on) | The arrow moves to the next camp; 5 minutes later it can come back |
| Training | Open a weapon master's (or riding trainer's) window | The "Train at your class trainer" step stays if you have spells due |
| Auto turn-in | Details > Settings > Quests and party > Auto turn-in quests (or `/gf autoturnin`), then talk to the giver of a finished quest | It's handed in (Continue and Complete done for you) |
| Auto turn-in | A finished quest with rewards to choose from | The reward window waits for you; Goldfang's mark shows the best |
| Group quests | `/gf group` | "Guide: group quests out (solo)": they drop out. Again: back in |
| While you're here | Walk past a later objective (100 yd) or a later quest giver (60 yd) | Next box: "While you're here ..." with yards; chat once. It may wait for a quest update (a kill, an accept) |
| XP pace | Quest for 5+ minutes | The clock line: "XP 5.4k/h · 31 in 1 h 10 m · quiet here". After a level-up it adds "· 30 took ..." |
| XP pace | `/gf xp` | The pace, "Time per level: ...", "At N so far: ..." |
| Restock | Level 6+, under 5 food and drink, a food vendor within 200 yd | "Right now": "Restock: food and drink (N left) at Vendor, N yd" |
| Death | Die and release | The arrow points at "Your corpse": "run back to it: no resurrection sickness" |
| Death | Get back to life | The arrow goes back to the guide step |
| Near | `/gf near repair` | Chat: "Nearest somewhere to repair: NPC, Zone x, y (N yd)." The arrow points there |
| Near | Walk there | "Arrived: NPC." The arrow goes back to the guide |
| Near | `/gf near trainer`, `/gf near mining`, `/gf near flight`; then `/gf near` | Each points somewhere sensible. `/gf near` alone: "Arrow: back to the guide." |
| Training | Level up when your trainer has new spells | "Train at your class trainer": trainer, coordinates, "about Xs". Only from your next level-up on this build |
| Training | Open your class trainer | The step goes |
| Training | `/gf skip` on it | Put off until the next level with something new |
| Grind | If the route has nothing for your level | "Grind to level N" at a mob farm or nearby mobs. Why: "no quests on the route for your level ..." |
| Travel | Open any flight map once | Goldfang learns your flight paths (nothing to see) |
| Travel | On a fresh character, `/dump C_TaxiMap.GetTaxiNodesForMap(1411)` | Tell Claude whether the nodes have `isUndiscovered` (if not, Goldfang goes by the flight maps you open) |
| Travel | Pass a flight master you haven't used | "Get the flight path". It may wait for a quest update. Talk to them: the step goes |
| Travel | Next step far away, a known flight path near it | "Fly to Zone": arrow to your nearest flight master; "flying saves about N min" |
| Travel | Hearthstone ready, home near the next step | "Hearth to Inn". The item button is your hearthstone. No arrow |
| Travel | Next step on another continent | "Take the zeppelin to ..." (or boat): arrow to the dock |
| Travel | 12+ steps left in a zone, an inn close by | "Make this inn your home". Set it: the step goes |
| Travel | `/gf skip` on a travel step | It's passed until `/reload` |
| Travel | Details > Settings > Levelling guide > Travel steps off | No travel steps |

## 7. Buttons, key bindings and size

| Where | Try | Should happen |
|---|---|---|
| Item button | A step whose quest item is in your bags | A button right of the arrow. Hover: "Use Item". Click: uses it once |
| Target button | A step at an NPC or mob | A crosshair button. Hover: "Target Name". Click: targets it |
| Key bindings | Key Bindings > AddOns | "Goldfang: use the guide's quest item" and "Goldfang: target the guide's mob or NPC". Bind both |
| Key bindings | Press each key once | One use, one target. Not two |
| Combat | The step changes during a fight | The buttons update after combat. No error |
| Buttons | Shift-drag each; `/reload` | They stay where you put them |
| Size | Details > Settings > Display > Size | The pill goes 80% ... 150%. Next box, arrow, buttons and both windows resize together |
| Size | `/gf scale 1.2` | Everything at 120%. Tell me if only the big window changes, or it snaps back |

## 8. The map

| Where | Try | Should happen |
|---|---|---|
| World map | Open it where you're questing | Numbered gold circles for the next steps, a gold line from you through them |
| World map | Hover a circle | "Guide step N" and the step |
| World map | During an objectives step | Soft gold shading where its mobs or objects are |
| Settings | "Route on the map" off | Line and shading go. Pins stay |
| Pins | World map and minimap | ! givers, dots on objectives, ? turn-ins |
| Pins | Walk with minimap rotation on, then off | Minimap dots move the right way both times |
| Settings | "Map pins" and "Minimap pins" off | Each set of pins goes |

## 9. Party sync (needs a second player with Goldfang)

| Where | Try | Should happen |
|---|---|---|
| Next box | Group up | A "Party" block: "Name (level): their step" |
| Guide | Your objectives step for a quest they don't have | The Why adds "Name hasn't got it: share it (quest log > Share)". Share it: the note goes |
| Guide | Your hand-in step while they're still on it | "Name is still on it" |
| Group | Leave the group | The Party block goes |
| Settings | "Party sync" off | Their block goes; they stop seeing your step |
| Raid | Join a raid group | Nothing is shared (party only) |

## 10. Dungeons, reputation, professions

| Where | Try | Should happen |
|---|---|---|
| Dungeons | Details > Dungeons | A row each: "run at a-b (best c) · N quests · X XP · gold · zone x, y". Pills: now, at N, past |
| Next box | At a dungeon's best level | "Right now": "Dungeon now: Name (a-b), N quests · /gf dungeon name" |
| Chat | `/gf dungeon` | "At its best now: ..." or "No dungeon at its best for your level right now ..." |
| Dungeons | Click one (or `/gf dungeon name`) | "Dungeon run: Name. The guide takes you through ...". Pill "planned". Its pick-ups come first |
| Guide | During the run | "In Dungeon: Quest: objective"; the arrow to "Dungeon entrance". Why: "your Dungeon run (/gf dungeon stop)" |
| Chat | `/gf dungeon stop` | "Dungeon run: off." |
| Events | Details > Events | A row per event: "usually <dates> · N quests (n done) · N repeatable turn-ins". Late December: Winter Veil says "on now" (the calendar is loaded when you log in), else "around now" |
| Events | Click Feast of Winter Veil | Its quests below it ([level] name, From giver (zone x, y)), and "Follow the Feast of Winter Veil guide". Click a quest: its detail; "< Back" returns to Events |
| Quests | Details > Quests at any level | No Winter Veil presents or other event quests in "Available here" or "Other zones"; searching "winter" still finds them |
| Events | Follow it (or `/gf event winter veil`) | "Event guide: Feast of Winter Veil ...". Pill "following". The guide's first steps are its quests; why: "your Feast of Winter Veil guide (/gf event stop)" |
| Chat | `/gf event` | "On now: ..." / "Around now: ..." or "No event on now ..." |
| Chat | `/gf event stop` | "Event guide: off ..." The levelling guide is back |
| Next box | While the game's calendar shows an event | "Feast of Winter Veil is on · /gf event winter veil" (nothing if the calendar shows nothing: tell me) |
| Reputation | Details > Reputation | Factions with your standing, "N quests left · N reputation", repeatable turn-ins |
| Reputation | Click one (or `/gf rep name`) | "Reputation plan: Faction. The guide does its quests first ..." Pill "planned" |
| Guide | With a plan on | Its quests first. Why: "your Faction reputation plan (/gf rep stop)" |
| Chat | `/gf rep stop` | "Reputation plan: off ..." |
| Professions | Details > Professions | "Profession  rank/max"; "train X now (/gf near ...)" with a "train" pill when due |
| Professions | Mining or Herbalism rows | "Node: Zone", "N nodes · gives skill to N". Click: the arrow goes there |
| Professions | A skinner | "Skin what you kill: beasts up to level N" |
| Professions | A crafter | "Your climb": click opens Details > Crafting |
| Next box | A rank is due | "Right now": "Train Rank Profession (rank/max) · /gf near profession" |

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
| Tooltips | Hover an item after a scan | Market line "(N/day region)"; "here, est." when the region data is 3+ days old |
| Post | Post something that's been reset (price jumped) | It offers to post at the reset price |
| Post | An item covered by your imported posting rules | Its price follows the rule. The row names the group and rule |
| Post | Post 3 or more auctions | Lets the companion re-measure deposits after the Nov 17 AH change. Nothing to see in game |
| Ledger | Buy in the default AH window, then Details > Review | "Ledger" lists it, "since the companion's last run" |

## 12. Older features never tried in game

| Where | Try | Should happen |
|---|---|---|
| Vendor | Any vendor, with grey items in your bags | First button: sell the greys, one click each |
| Vendor | Joseph Moore, Undercity (Barbaric Bracers pattern) | "is sold out right now" if he has none |
| Vendor | A trade supplies vendor while Crafting lists Weak Flux | "Buy Weak Flux xN (for Blacksmithing)" |
| Vendor | Buy crafting mats with full bags | No purchase is logged for what didn't arrive |
| Crafting | Click "Buy on the AH" | Its pill reads "on Buy tab". AH > Buy lists the mats |
| Crafting | Learn a recipe, open the Blacksmithing window | "Learn it" drops off that craft |
| Crafting | With little gold | Only what you can afford is numbered. The rest is under "Then, with more gold" |
| Flips | `/gf holds` (off by default) | Hold flips and gear snipes come back |
| Market | Raid prep | Consumables with falling / stock up / watch |
| Market | Raid prep > What you supply | Iron and Heavy Stone "sell as you go", Mithril "watch", Elemental Fire and Small Flame Sac "watch" (fire mats are raid mats) |
| Market | Raid prep | "Newly profitable" lists only crafts that make 10c+ today. Each raid item's tooltip has its 7-day median |
| Mail | Take gold from a sold auction | Logged once, no duplicate |
| Mail | Mailbox on your bank character | "Goldfang Mail" panel: gold one mail per click; "Mail Item xN to your main" |
| Mail | "Take all gold", then "Take everything" | Gold only, mail after mail; then items too. COD mail is left. Click again ("Stop") to stop |
| Today | Play 10+ minutes, loot, mail it to the bank | "This session" counts the loot and doesn't drop when you mail it |
| Today | Kill 5+ of one mob | "Grinding X: ... a kill, ~N/h ...", with move / questing pays more / busy / keep going |
| Today | Somewhere busy, friendly player nameplates on | "Here now: N other players in view · ..." |
| Today | While questing | "Best quests here: ..." when a quest here beats your questing gold per XP |
| Review | Details > Review > This week | Resale and crafts show profit after cost. Selling loot is listed apart, already counted |
| Sessions | Log out and back in on your main; Review > Sessions | The last session shows real gold, not "end unknown" or a loss |
| Scorecard | Review > Advice scorecard | Flips, resets, snipes, holds with profit; posts against market; the falling/steady calls |
| Loot | Kill and loot with auto-loot on | Review and Route count them as mob kills, not "other" |
| Loot | On a skinner, skin a corpse | Logged as skinning, not a kill, even right after `/reload` |
| Errors | An error your error-catching addon shows | Today shows "Goldfang error" too |
| Tooltips | Turn your auction addon off; hover any item | Market, region sale, your AH, trend; "Drops from ..." with rates |
| Escape | Start a cast, press Escape | No "Goldfang tried to call SpellStopCasting" error |
| Quests | Details > Quests in a questing zone | "Available here" with givers and coordinates, most gold per XP first; "good gold" / "low gold" pills |
| Quests | Hover a quest row | The all-in breakdown |
| Quests | Click "Sorted: ..." | Switches to "Goldfang route order"; route quests marked "Goldfang route" |
| Route | Details > Route > Your route | Zones from your level by gold per level. Click one: Quests sorted by the route |
| Characters | Log in on each character once | The companion's next run knows their faction and region (nothing to see) |
| Status | Only if a companion run's dry run fails | Today: "addon: dry run FAILED (kept the last good data)". The game still has the last working data |
| Old name | Only if Ledgerwright (Goldfang's old name) is still ticked | Today: "Ledgerwright (Goldfang's old name) is still on" in red |

## 12b. Gold while levelling (0.25.0)

| Where | Try | Should happen |
|---|---|---|
| Details > Gold | Open it (`/gf gold`); click the time row | Got an hour? steps that add up to the time; 30 min / 1 h / 2 h cycles. Mount money, Gathering that pays, Cheap now |
| A town with an auctioneer | Mount money on, 2g+ of AH goods in your bags, arrive with quests to do there | "Post on the AH: about Xg" is one of the visit's stops; opening and closing the AH ticks it off |
| A vendor stop | Bags nearly full with cloth or ore that sells | The stop's hover says "keep for the AH: ..."; the Vendor panel lists them under "Keep for the AH" |
| A mining vein or herb | Mouse over it, and over its dot on the minimap | "Goldfang: Copper Vein: ~2s a node · worth the stop" (or the skill it needs) |
| Next box | Mount money on, in a zone with nodes you can gather | The context row (when nothing else needs it): "Gather here: ..."; the status line ends "· 38g/100g" |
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
| Mount money | Details > Gold and Today's goal line | The same figures in both |

## 12d. Farm stops (0.26.1)

| Where | Try | Should happen |
|---|---|---|
| Levels 35-39, Mount money on | Short for the mount on the Gold page | A farm stop "... for your mount (about an hour)"; its shortfall matches the Gold page |
| At the farm spot | Farm there | The Next box says "N min left · +X of ~Y"; after an hour (or an hour's worth made) a chat line "farm stop done: ..." and the guide moves on |
| Same level | /reload | No second farm stop until the next level |

## 12e. Dungeon-held quests and the mail tab (0.26.3)

| Where | Try | Should happen |
|---|---|---|
| The Barrens, Dungeon quests on | Take Deviate Hides from Nalpak | No "Loot 20 Deviate Hide" step outside; Wailing Caverns suggested at its level; planned (`/gf dungeon wc`), it's done inside |
| A mailbox, on the Inbox | Click the Mail panel's send | The mailbox switches to Send Mail and the mail goes in the same click |

## 12f. The guide, its own addon (0.27.0)

| Where | Try | Should happen |
|---|---|---|
| AddOns list | Character screen > AddOns | Goldfang, with Goldfang Guide under it, both ticked |
| Game, both ticked | Log in | Everything as before: the guide's step, the arrow, map pins |
| AddOns list | Untick Goldfang Guide, log in | No arrow, no guide step or map pins; the Next box has your gold steps; no errors |
| Guide unticked | Details | No Guide, Dungeons, Events or Reputation in the sidebar; Settings > Levelling guide says where the guide is |
| Guide unticked | `/gf path all`, `/gf check` | "that's the levelling guide's: tick Goldfang Guide..."; the check's guide line says it isn't loaded |
| Guide unticked | A new character | The welcome window asks Mount money and sharing only |

## 12g. Something fun (0.28.0)

| Where | Try | Should happen |
|---|---|---|
| Login after the update | Log in | One line "you've earned N trophies already" (no burst of cards); then today's bounty |
| Details > Trophies | Open it | 14 trophies, earned ones with the date and character |
| Looting | Loot something worth 1g+ (10s a level) | "Jackpot! ..." in chat, coins falling, a card at the top |
| Gold page | Open it | "Today's bounty" at the top with progress; finishing it gives a card and a chat line |
| A party with Goldfang on both | Earn some gold | "Race: You +... · <name> +..." row in the Next box; leaving the party after 10 min says who won |
| Settings | Money and AH, Display | Daily bounty, Gold race in a party, Trophies and jackpots switches |

## 12h. Leaderboards, compare, tooltips, languages (0.29.0)

| Where | Try | Should happen |
|---|---|---|
| Chat | `/gf board on`, then `/gf board name Tarn` | On, then "shows on goldfang.gg once it's been reviewed" |
| Chat | `/gf board name www.gold.com` | Refused: "no links or adverts" |
| goldfang.gg/leaderboard.html | After a companion update or two | You as "A player" until the name's approved |
| Gold page | With the companion's shared data | "How you compare" (only once 5+ players at your level share) |
| Any item tooltip | Hover an AH item | "7 days: low ... high ... rising/falling/steady" |
| A profession window | Hover a recipe | "Mats ~... sells ~... +... each" or "Sell the mats instead" |
| Chat | `/gf brag`, `/gf tour` | A copy box with your week; the four tour cards |
| A German or French client | Play a quest with two kill objectives | The arrow goes to the mob still to do |

## 13. On certain dates

| Where | Try | Should happen |
|---|---|---|
| Raid week | Dec 2-8, with Mithril or Thick Leather in your bags | Today: "Holding for raid week (opens Dec 9): ...". The Post step leaves them out. A raid mat falling 5%+ a day isn't held: "Still falling: not held, post as usual: ..." and it's on the Post step |
| Raid week | Dec 9-23 (post what's left on Dec 23) | Today: "Raids are open: post ..." for what's 10%+ over its pre-raid price; Market > Moves |
| Raid week | Dec 9 or later, without running the companion since Dec 8 | No "Holding for raid week"; "Raids are open, but the companion last ran before..." with the post / not up yet lines |

## 14. Outside the game

| Where | Try | Should happen |
|---|---|---|
| Companion | Unzip dist/GoldfangCompanion-*.zip; run GoldfangCompanion.exe | Setup window with the WoW folder filled in. Save installs the addon. A tray icon. "Run now" works |
| Sharing | `python -m wowgold.share preview` | Counts of what an upload would hold. Nothing is sent while sharing is off |

## Dropped from the last list

Seen working on 2026-11-16: login with no errors, the bank character's Today card, data carried over from the old
name. Replaced by 0.23.0: the old summary window and Next box rows, and Snipe stopping at each deal (now a list).
