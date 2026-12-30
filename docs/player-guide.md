# Goldfang

Goldfang is a gold planner for World of Warcraft Forever. It shows you the best way to make gold with the time you
have, puts your next steps on screen, and keeps track of what paid. It comes with a leveling guide, a quest tracker
and panels for the auction house, the mailbox and vendors. GPLv3.

> **New here?** Install it, answer the welcome window's few questions, then open the auction house once and click
> **Scan prices**. Your next steps are always in the guide box.

## Install

1. Unzip `Goldfang-<version>.zip` into `World of Warcraft\_forever_\Interface\AddOns\`. You get two folders,
   `Goldfang` and `Goldfang_Guide`.
2. Start the game, tick **Goldfang** in the AddOns list and log in.
3. Open **Details > Settings > Help > Check everything works** (or type `/gf check`). You get one line per feature:
   `+` works, `!` is worth a look, `x` is missing.

**Goldfang Guide** is listed under Goldfang. It's the leveling guide. If you'd rather use a different guide, untick
it: everything to do with gold keeps working.

## The companion (optional, Windows)

The companion is a Windows app that runs in the background, and we recommend it. Goldfang works without it, but it does
a lot more with it:

- **Fresh prices every login.** Your auction house's prices come in after you log out or reload, with no accounts or
  keys.
- **Your plans.** Your route with rates measured at your own pace, crafting, flips and snipes, each character's errands
  and the weekly review, refreshed after each play session.
- **Price alerts.** Turn them on under **Alerts** in the companion. While the game is closed, it tells you when an item
  you watch is 20% or more under its usual price or at the price you set for it, or when someone undercuts your auctions. Alerts come as a Windows
  notification, and in your own Discord channel if you paste its webhook there. To watch an item, click **Watch an item**
  under Details > Gold in the game.
- **Your dashboard.** Click **My dashboard** in the companion to see your gold, leveling and auctions over time on
  goldfang.gg, with a map of where you've been, beside everyone else's. There's nothing to sign up for. On a phone, type
  the code it shows.
- **The leaderboards.** Put a character on this week's goldfang.gg leaderboards (Details > Settings > Fun and friends);
  the companion sends it each time it runs.
- **Updates.** It keeps itself and the addon up to date. Tick **Get beta builds** to get each new version first.
- **Better for everyone.** With sharing on, your quest times, kill pace and prices go into everyone's routes and
  prices, yours included. You choose what's shared: [the privacy page](PRIVACY.md).

1. Log in to the game once with Goldfang on, so the companion has something to read.
2. Run `GoldfangCompanionSetup.exe`. It's code-signed, but while the signature is new Windows may still say "Windows
   protected your PC". Click **More info**, then **Run anyway**.
3. It finds your World of Warcraft folder by itself in most cases. If it doesn't, pick the folder (the one with
   `_forever_` in it). Click **Next**, choose what to share on the next page, then **Finish**.
4. After the first update, a minute or two, the window says the one thing left to do in the game: `/reload`, or start
   the game again if the addon was new to it. In the game, a line in chat says the companion is connected.
5. It sits by the clock. Right-click it to open its window or to **Refresh now** (new prices and plans now, instead of
   after you next log out or `/reload`). It also updates every 2 hours with the game closed. In the game, `/reload`
   after an update to see the new plan.

Prices need no setup. The companion downloads your realm's auction house prices after you log out or reload, and
every two hours while the game is closed. It works out your realm
from your own visits to the auction house, so open it in game once. Your own **Scan prices** in the AH panel adds to
them.

Its data is in `%LOCALAPPDATA%\Goldfang`. If something goes wrong, `work\pipeline.log` there is the first place to look.
Deleting the folder starts the companion over; your game files aren't touched.

## First run

A new character gets a welcome window. It asks which route you want and whether to help with mount money (and, with
the companion, whether to share data), and you can change any of them later in Settings. Dungeon and group quests are
asked in the guide box when the first one comes up. A two-card tour follows on your first character, and then a
card with your first look: your gold, what your bags would fetch on the auction house against a vendor, and how far
away your next mount is. Then open the auction house and click **Scan prices** in the Goldfang AH panel, so the
tooltips and post prices have something to go on.

## Where things are

| Where | What it's for |
|---|---|
| **Guide box** (on screen) | Your next step and the two after it, then your level, quest log and gold. Hover a line for more. **Skip** skips a step; **Open** opens the full window. |
| **Arrow** (on screen) | Points at the current step, with how far it is. Hover it for the step and why. Drag it to move it. |
| **Today** (`/gf`) | Your gold this session, your mount money and the next quick win, then your other characters' errands. |
| **Details** (top right of the window) | The big window: Gold, Guide, Dungeons, Class quests, Market, Flips, Review and more, with Settings at the bottom. |
| **AH panel** (at the auctioneer) | Post, Cancel, Buy, Flip and Snipe tabs, and **Scan prices**. Every click is one action. |
| **Mail panel** (at a mailbox) | Take all gold, take everything, and send what your other characters need. |
| **Vendor panel** (at a merchant) | Buy crafting materials, sell junk, and see what's worth keeping for the AH. |
| **Tooltips** | What an item sells for, how fast, what you've seen it at and who drops it. |
| **Map and minimap** | Quest givers, objectives and turn-ins (with Goldfang Guide). |

![The guide box: your next step and the two after it, on screen while you play](../site/shots/next-box.png)

## Making gold

**The Gold page** (Details > Gold, or `/gf gold`) is the place to start.

![Details: the best ways to make gold right now, ranked for your goal, with raid prep and what you supply](../site/shots/details.png)

- **Got an hour?** A plan for 30 minutes, an hour or two hours: post what's in your bags, work your flips, make your
  crafts, then spend the rest on the best farm or gathering for your level. `/gf hour 45` plans any length of time.
  Click **Start this plan** and Goldfang counts what you make while it runs: coin, loot and auction sales. When the time
  is up (or you click the row again), a card says what the plan said against what you made, and keeps a record of how
  many of your plans paid.
- **Mount money**: how much you need for your mount at 40 and at 60, how much you're short, and where to farm the rest.
  When the gap is big early on, it tells you which farm opens up nearer the mount's level and how long it takes there.
- **Gathering that pays**: which gathering profession earns most over the next levels, at today's prices.
- **Farms for your class**: from level 55, Details > Where gold pays lists the level 60 farms players report for your
  class, with what each needs and its risks. Once you've spent half an hour in that dungeon, it shows your own measured
  rate instead, and a card says so when your rate beats what players report.
- **Selling**: what's in your bags that's worth more on the AH than at a vendor, when your auction house is busiest,
  and any of your auctions that someone has undercut.
- **Did it pay?**: your auction sales this week and what your flips made.
- **Sells best today**: Goldfang measures, across your region's auction houses, which day of the week each item sells
  best on since raids opened. When two or more weeks agree and you hold some, the guide box's Gold tab names them on
  that day. Raid consumables have sold best in the first days after the weekly reset, and Dreamfoil the day before it.
- **Cheap now**: items you use or watch that are 20% or more under their usual price.

A few things happen without you asking:

- **Worth keeping**: a chat line when you loot something that sells well on the AH, so it doesn't end up at a vendor.
- **Last session**: a line at login with what your last session earned and how much that was an hour.
- **Undercut alerts**: a line at login when someone lists under your auctions. At the AH, the Cancel tab cancels them
  so you can repost. It leaves an auction up when the few listed under it sell within a day, and it never suggests going
  under your floor price.
- **Craftsman's Writs**: a writ is a quest you can buy at the auction house. It asks for one crafted item and pays a coin
  pouch and reputation, once a character. The Gold page lists the ones that cost less than they're likely to pay, writ and
  item together, by the zone you hand them in. It leaves out the ones you've done. Click a zone to point the arrow there.
  **Buy them at the auction house** puts each writ and its item on the AH panel's Buy tab, with the most to pay. A click
  there searches the auction house, and you buy it yourself. Pouches vary, so Goldfang starts by counting each at 70% of
  the most it can hold, and learns from the ones you open.
- **Price alerts**: Details > Gold > **Watch an item** (or `/gf watch <item>`) tells you when that item is cheap: 20% or
  more under its usual price, or at a price you set, like 30g. Click the item there to change the price, or right-click
  it to stop.

- **Sales, mail and daily crafts**: a coin sound when an auction sells, a warning at login when gold or items in a
  character's mail are about to expire, and a line when a daily craft like a transmute is ready again.

Every one of these but the writs has its own switch in Details > Settings > Money and AH. An item you watch stops with a right-click.

**For fun**:

- **Gold race**: in a party where others have Goldfang, the guide box shows who's earned most this session, and chat says
  who won when the party breaks up.
- **Trophies**: gold milestones, your first sales, a good day out and more, in Details > Trophies.
- **Jackpot**: coins rain down when you loot something worth a lot.
- **Daily bounty**: one small gold challenge a day, with a streak for days in a row. It has a row on the guide box's
  Gold tab, and under Leveling when there's room.
- **The Hoard**: rare world drops and recipes to collect, in Details > Hoard. A find of 1 in 1,000 or rarer gets a card
  that stays until you close it, with what it's worth and a line to copy.
- **Your pace**: when you level up, chat says how long the level took against your usual for those levels, on all
  your characters, and when it's your quickest pace there yet.
- **Weekly card**: on your first login after the weekly reset, a card shows your last week: gold earned out in the
  world, auction house sales, your best session, levels, timed gold plans, Hoard finds and trophies. It has no
  character name, Print Screen saves it as a picture, and Copy line gives it as one line. Details > Trophies > **Last
  week's card** shows it again, and Details > Settings > Fun and friends > **Weekly card** turns it off.
- **Brag card**: Details > Trophies > **Share my week** (or `/gf brag`) puts the last seven days in one line to copy.

**Leaderboards** on goldfang.gg are opt in, per character: Details > Settings > Fun and friends > **Leaderboard on
goldfang.gg**, then pick a name (3 to 16 letters, numbers or spaces), or `/gf board on`. They show this week's gold earned out in the world, gold an hour and bounty streaks. Only
gold earned out in the world counts, never trades, mail or the auction house. Names are reviewed before they show.
Turn it off there to come off. **How you compare** on the Gold page shows where your gold an hour sits among other
Goldfang players at your level.

**Say price in chat**: when someone asks what an item goes for, click its link and press the button under the item's
window. The price goes in your chat box, and you press Enter to send it. Details > Gold > **Say a price in chat** does the
same for an item you pick.

**Tooltips** show what an item sells for, its last 7 days' low and high, and on a recipe, whether crafting it pays. They
also say whether an item is worth more at auction, at a vendor or disenchanted, and which of your characters hold it.

![The AH panel: post, cancel, buy, flip and snipe, one click per action](../site/shots/ah-panel.png)

**The AH panel** posts no more than sells in an auction's time, never posts under your floor price, and holds your
stock through a price dip instead of selling cheap. **Buy** lists the mats of your gold plan and your crafting, once
you've added them there. Its first click checks what they cost at your auction house now, for the amount you need, and
keeps what's worth buying: crafts that no longer pay drop out, and a mat that costs too much says where to gather it.
Checking only searches, and each purchase is your own click. **Flip** lists items selling under their usual price. **Snipe**
scans the whole auction house for mistakes and keeps a list while you do other things.

**Your other characters** each get their own errands (what to train, what to mail and to whom). Mark a character as
your bank in Details > Settings > Characters (or `/gf bank` on it): banks don't level, and your AH goods get mailed to
them.

**Details > Review** has a weekly review: where your gold came from, your best gold per hour, and a scorecard of how
Goldfang's suggestions turned out (it says plainly when there's too little data to judge).

![The weekly review: where your gold came from, and how the advice worked out](../site/shots/review.png)

## The leveling guide

The leveling guide is its own addon, **Goldfang Guide**. Untick it in the AddOns list to follow another guide. Gold
features keep working, and what you play is still learned (and shared, if you share).

### How it works

The guide takes you step by step: accept these quests, do their objectives, hand them in. The current step is at the
top of the guide box and the arrow points at it. It reads your quest log, so it picks up wherever you are and skips what
you've done, quests too low for you, and quests for other classes or races.

The route is one journey from your starting zone to 60. It finishes a zone's quests for your level before moving on,
and stays on a continent until the other one clearly has more for you. In each camp it does the objectives in the
order that walks least. Objectives in the same place are one step. As you play, it re-plans the next few stops from
where you actually are.

![Details > Guide: each step in order, and where to go for it](../site/shots/guide.png)

There are two routes, set per character (Details > Settings > Leveling guide > Route, or `/gf path`):

| Route | What it is |
|---|---|
| **Fastest** | The quickest way to 60, judged by each quest's kills, drops and walking. It stops at 60. |
| **Every quest** | Every quest, zone by zone, dungeon and group quests included. It carries on at 60. |

Times Goldfang gives for the route, a loop or a level ("about 25 min", "~70 h") are **hours of play, not counting
breaks**: questing, fighting and travel. Time logged in but away, in town chatting or at the AH comes on top, so your
/played will read higher.

### Towns and travel

When you reach a town with things to do, the guide plans a **visit**: your hand-ins and pick-ups, your class trainer if
you have training due, and a vendor if your bags are nearly full or your gear needs repairing. They're put in the
shortest walk round, and the list only shrinks as you go ("In Brill: 2 of 5").

Between quests it adds the travel a guide would: the boat or zeppelin to another continent, flight paths to learn and
fly, your hearthstone, and an inn to make home before a long stretch somewhere.

When your bags are nearly full, the guide box shows the least valuable thing in them. At a vendor, a click sells it and
**shift-click deletes it**. It never suggests quest items, things your quests need, tools, reagents, food, bags or gear
you might wear.

### Mount money

**Mount money** (Settings > Goal, or `/gf money on`) adds gold to the guide. With it on:

- In the last few levels before 40, and at 60, the guide adds a farm stop when you're short for your mount. Each stop
  is about an hour.
- A town visit stops at the auction house (or the mailbox, if you have a bank character) when your bags hold enough to
  sell.
- The status line shows your mount money, for example "38g/100g".
- Vendor items and trainer spells say what they'd do to your mount money.

It aims for your goal's gold at 40 and 1,000g at 60. **Gold at 60**, under it in Settings, changes the 60 target
(or `/gf goal60 800g`).

### Questions it asks

- **Dungeon quests**: asked once, when the first dungeon quest comes up. Yes keeps them in (you'll want a group), No
  keeps the route to solo questing.
- **Group and elite quests**: asked one at a time, when the guide reaches each.
- **Skipped twice**: skip the same quest twice and it asks whether to leave it out for good.

If you leave dungeon or group quests out, the Fastest route makes up their XP with spare quests in the zones you're
already in.

### Starting from here

Installed Goldfang on a character that's been questing on its own? The first time the guide runs for a character
above level 10 with 10 or more quests in its log (or 5 or more it won't use), the guide box asks **Starting from here:
sort out your quests first?** Start, or Not now (it won't ask again). **Details > Guide > Catch up from here** starts it
any time, on any character.

It's a short checklist at the top of the guide box, one part at a time. Skip any part with its button:

1. **Drop** the quests the guide won't use, each with why (hover the card). Click **Drop these N**, then again to
   confirm. To keep one, click it in Details > Guide.
2. **Finish** what's done or nearly done and only a few minutes away. The guide takes those first, nearest first.
3. **Bag space**, if your bags are nearly full: **Nearest vendor** points the arrow there; the bags row sells with a
   click.
4. **Flight paths** on your way that you don't have yet. The guide stops for each one as you pass it, no extra trips.
   Already have some? Open any flight map once and Goldfang notices.

Then "You're caught up" and the normal guide.

### Dungeons, events, reputation and professions

- **Details > Dungeons** shows each dungeon's quests and the levels it's best at. Pick one (or `/gf dungeon wc`) and the
  guide takes you through the run. The guide box also suggests the dungeon at its best for your level: click it to plan
  the run. While a run (or an event's guide, a reputation plan or class quests first) leads the guide, the guide box
  has a row for it: click it twice to stop. With Dungeon quests on, quests whose mobs outside are elite wait for the run.
- **Details > Events** lists the world events and their quests. Follow one (`/gf event winter veil`) and the guide does
  its quests first.
- **Details > Class quests** lists your class's quests in order and where you are with each. "Do my class quests
  first" (or `/gf class`) puts every one you can do now before the route, say before a dungeon you want to tank. A
  class quest that needs something from inside a dungeon is listed with that dungeon, and the guide plans it with the
  dungeon's run (Details > Dungeons).
- **Details > Reputation** lists each faction's quests. Plan one (`/gf rep timbermaw`) and its quests come first.
- **Details > Professions** shows when each rank can be trained, and for mining and herbalism where to level.

### Leveling a profession

- **Click a profession** in Details > Professions (or its "Your climb" row) to open its own page: that profession on
  top, your others folded below. It shows your rank ("Cooking 75/150"), the next steps in order and the next rank:
  "Expert at 125: <trainer>, <zone>". Click that line and the arrow points at the trainer. Cooking's, First Aid's and
  Fishing's Expert rank is a book from a vendor, and their Artisan rank is a quest. The page says which.
- **With or without the companion.** The addon works the plan out itself a few seconds after you log in. It goes by your own
  auction house scan from the last three days, or by your region's prices from the release until you've scanned, and the
  page says which. With the companion, it goes by your realm's prices without a scan.
- **Crafts that sell.** Under your climbs, the Crafting tab lists the recipes you know that sell for a profit, how many to
  make and what to buy for them. Without the companion, it needs a price scan from the last two days.
- **Choosing a profession** compares what each one costs to level from 1 to 300 and what it earns at the top.
- **Cooking and First Aid** get a plan like the crafting professions: the cheapest recipe for each point.
- **What you own comes first.** Mats in your bags and bank are used before buying, and so is what you can make
  them from: copper ore you can smelt becomes "Take from the bank: Copper Ore x30", then "Smelt: Copper Bar x30".
  Your alts' mats come next ("Mail from your alts"). Goldfang only says to buy instead when it saves a clear amount
  (more than a quarter of what your own mats would sell for).
- **Meat from mobs on your way** can be kept or bought: "Buy on the AH, or keep as you go: Stringy Wolf Meat x5", with what buying it costs. Click the step to put it on the Buy tab. When the mobs that
  drop it are around you, the guide box says "As you go: keep Stringy Wolf Meat (Cooking)".
- **Beside the profession window**, a small Goldfang panel says what to make next and how many your bags have mats
  for: "Next: Spiced Wolf Meat x5 (75 -> 80)", "mats for 3, need 2 Stringy Wolf Meat". Click it to pick that recipe
  in the window. When a rank is due, the panel's last line says where to train it. With no plan yet, it picks the
  orange (or yellow) recipe you can make now. Its "x" hides it until you next open the window; Settings >
  Money and AH > Profession panel turns it off.
- **Near your trainer** with a rank due, the guide box says "Cooking: train Journeyman here". Click it for the arrow.
- **Fishing**: Details > Professions says where you land most casts at your skill, and where to go next.

### Other things it does

- **In a party**, each of you sees the other's step, and your step says when someone still needs the quest.
- **Two buttons** sit by the arrow: one uses the step's quest item, the other targets the step's mob or NPC. Bind keys
  to them in Key Bindings > AddOns. Shift-drag to move them.
- **When you die**, the arrow points back to your corpse, then returns to the guide.
- **Find the nearest** (Details > Guide) points the arrow at the nearest repair, inn, flight master, bank, auction
  house, mailbox, stable master, food, ammo, reagents, poisons or trainer (or `/gf near repair`).
- **Out-leveled quests** on the Fastest route are offered for dropping, one at a time, unless they're right where
  you are or a later quest needs them.

Bank characters don't get the guide.

## Commands

> Everything Goldfang does can be reached with clicks: the guide box, Details and its Settings. Commands are only
> shortcuts for those who like typing.

`/gf` and `/goldfang` both work. Text in angle brackets is yours to fill in.

**Windows and views**

| Command | What it does |
|---|---|
| `/gf` | Opens the full window, or folds it back into the guide box |
| `/gf today`, `/gf plan` | Today or Plan |
| `/gf gold`, `/gf route`, `/gf quests`, `/gf crafting`, `/gf market`, `/gf flips`, `/gf characters`, `/gf review` | That page of Details |
| `/gf settings`, `/gf settings <category>` | Settings, or one category of it (goal, guide, quests, money, characters, display) |
| `/gf next` | Guide box on or off |
| `/gf arrow` | Arrow on or off |
| `/gf scale <0.6-1.6>` | The size of Goldfang's frames |
| `/gf welcome`, `/gf new` | The welcome window, or What's new |

**Gold and the auction house**

| Command | What it does |
|---|---|
| `/gf hour <minutes>` | A gold plan for that much time |
| `/gf watch <item>` | Tells you when the item is 20%+ under its usual price (again to stop) |
| `/gf scan` | Scans AH prices (the AH must be open) |
| `/gf bank` | Marks this character as your bank |
| `/gf money on`, `/gf money off` | Mount money |
| `/gf goal60 <gold>` | Mount money's target at 60 |
| `/gf reserve <gold>` | Gold kept out of every budget |
| `/gf maxprice <percent>` | The most the Buy tab pays, as a percent of the plan's price |
| `/gf holds` | Flips and gear snipes that can take days to sell, on or off |
| `/gf bags` | The least valuable thing in your bags, always or only when they're nearly full |
| `/gf bounty` | Today's bounty |
| `/gf race` | The gold race with your party |
| `/gf trophies` | Your trophies |
| `/gf brag` | Your week in one line, to copy |
| `/gf board on`, `/gf board off`, `/gf board name <name>` | The leaderboard on goldfang.gg, for this character |
| `/gf ah`, `/gf vendor`, `/gf tooltip` | The AH panel, vendor panel or tooltip lines on or off |

**Leveling guide** (with Goldfang Guide)

| Command | What it does |
|---|---|
| `/gf guide` | The guide on or off |
| `/gf skip`, `/gf unskip` | Skip the current step, or bring back the last skip |
| `/gf guide reset` | Brings back every skipped step |
| `/gf steps` | The full step list |
| `/gf stay` | Keeps the guide in the zone you're in |
| `/gf path fastest`, `/gf path every` | The route |
| `/gf dungeons`, `/gf group` | Dungeon quests, or group and elite quests, in or out |
| `/gf dungeon <name>`, `/gf dungeon stop` | Plan a dungeon run, or stop |
| `/gf event <name>`, `/gf event stop` | Follow a world event's guide, or stop (`/gf event` says what's on) |
| `/gf class`, `/gf class stop` | Your class quests first, or back to the route |
| `/gf rep <faction>`, `/gf rep stop` | Plan a faction's quests, or stop |
| `/gf cleanup` | The quests in your log the guide won't use |
| `/gf catchup` | Starting from here: drop, finish, bag space, flight paths, then the route |
| `/gf near <what>` | The arrow to the nearest repair, inn, trainer, mailbox and so on (`/gf near` again stops) |

**Quests**

| Command | What it does |
|---|---|
| `/gf autoaccept` | Take the quests a giver offers when you talk to them (hold Shift to stop it once) |
| `/gf autoturnin` | Hand in finished quests when you talk to their giver (a reward choice waits for you) |

**Information and help**

| Command | What it does |
|---|---|
| `/gf check` | Checks every feature and says what's missing |
| `/gf xp` | XP per hour, time to the next level, and how long each level took |
| `/gf learned` | What Goldfang has learned from your play: routes walked, ways out of caves, quest times |
| `/gf crowd` | How busy the spot you're in is |
| `/gf bug`, `/gf idea` | Report a bug or an idea |
| `/gf why` | Save what the guide was thinking right now, to send with a bug report or screenshot (it stays on your PC) |
| `/gf tour` | The first-time tour again |

## Good to know

- **Other addons are optional.** If you use popular auction or quest addons, Goldfang can read their data too.
- **Prices** come from your own AH scans in game, and with the companion, your realm's prices, refreshed after each play session. Without the companion, the region's prices from your version's release fill the gaps.
- **Privacy**: the addon makes no internet connections. The companion shares nothing unless you turn sharing on. The
  details are on [the privacy page](PRIVACY.md).

## Help

**Report a bug or an idea in game**: Details > Settings > Help > **Report a bug or an idea**, or **Report** at the top
of the Details window (or `/gf bug`). Write what happened, and Goldfang adds what's needed to look into it: the version, where you are, your guide steps,
the check's problems and recent errors, with no names. You see all of it first. With the companion, tick
**Send this** and it goes on its next update. Without it, you get the text to paste into the Discord.

Questions and chat: the Goldfang Discord, https://discord.gg/FWYU4E5hZf. With a bug, paste what **Check everything
works** (Details > Settings > Help) says, and any error text. Bugs can also go to GitHub issues: https://github.com/goldfanggg/goldfang/issues

Goldfang is not affiliated with Blizzard Entertainment. Credits: [the credits page](CREDITS.md).
