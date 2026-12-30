# Goldfang

**A gold planner for World of Warcraft Forever.**

Most gold addons show you prices. Goldfang tells you what to do with your time. Pick a goal (your level-40 mount, a
level, a profession rank) and it works out the fastest way there from everything you could be doing: questing,
grinding, gathering, crafting, or the auction house. Then it keeps score of how its advice turned out.

Goldfang comes in three parts:

| | What it gives you |
|---|---|
| **Goldfang** (the addon, works on its own) | the Gold page, the auction house panel and its price scan, the mail and vendor panels, the quest tracker, your ledger and price tooltips |
| **Goldfang Guide** (optional, same download) | the leveling guide; untick it to use a different guide |
| **The companion** (optional Windows app, recommended) | the planner: fresh prices every login, your next steps toward the goal, your route, crafting plans, market moves, flips, each character's errands and the weekly review; plus your dashboard and the leaderboards on goldfang.gg |

The companion runs in the background and refreshes the plan after you log out or reload in game. Goldfang works without it, but it does a lot
more with it. See [the companion](#the-companion-optional-windows) below.

GPLv3.

## Set a goal, get your next steps

- **The guide box** sits on screen while you play: your goal and how far along you are, and your next three steps,
  each with what it's worth. Click a step to act on it (an auction house step opens the right tab), or hover it for
  the reasoning.
- **Steps are ranked by gold for your time.** A quest that pays well for its XP, a mob worth farming, a craft that
  sells, a flip worth buying. Small stuff is folded away so the list stays short.
- **Change your mind any time** in Settings (in the Details window): the goal, how much gold to keep back, buying limits, which character is
  your bank.

## Leveling and questing

- **A leveling guide that pays**: its route is picked for the gold each level brings in, not just the XP. Step by
  step (accept these quests, do their objectives, hand them in), and every step says why it's next. It reads your
  quest log, so it picks up wherever you are, whatever you've already done. Starting midway with a full quest log?
  A short catch-up first: drop what the route won't use, finish what's nearly done, then join the route.
- **A quest database** for every zone, with quest givers, objectives and turn-ins on your map and minimap, and a
  quest tracker.
- **Quests ranked by the gold they pay for their XP**, so you know which ones are worth doing.
- **Goldfang's own leveling route**, zone by zone in walking order, chosen for gold per level rather than XP alone.
- **Is this grind worth it?** While you fight, the guide box says what the mobs in front of you are worth per hour,
  and how busy the spot is (how many mobs other players are tagging).

## Gathering and crafting

- **Where to gather** at your skill: the zone with the most nodes you can work, and what an hour there brings in.
- **Your profession climb**, step by step, for every crafting profession, Cooking and First Aid too: what to craft for each
  skill-up, what the materials cost, and when to visit the trainer. It uses what you already have first (your bank,
  your alts, ore you can smelt), and a small panel beside your profession window says what to make next.
- **Which profession to pick**: every profession side by side, what it costs to reach 300 on your auction house's prices
  and what it earns once you're there.
- **Craftsman's Writs** that are likely to pay more than they cost you, by the zone they're handed in.
- **Crafts that make money right now**, after the auction house cut, and only for things that actually sell.
- **A shopping list** for your next stretch, which the auction house and vendor panels can fill.

## At the auction house

The Goldfang panel opens next to the auction house, with one action per click:

- **Post**: lists your goods just under the cheapest other seller, never under your floor. It holds items whose price
  has just dipped, and tells you to post into a price spike.
- **Cancel**: your auctions that have been undercut, when reposting still beats your floor.
- **Buy**: your shopping list, within the price limits you set.
- **Flip**: items listed well under what they reliably sell for, after the cut and deposits (with the companion).
- **Snipe**: scans the whole auction house for price mistakes, and plays a sound when it finds one. Without the
  companion, it compares with your region's prices and asks for a bigger margin.
- **Scan prices**: every item's cheapest price, for tooltips and posting.
- **Say price**: click an item link in chat, and a button puts what it goes for in your chat box. You press Enter to
  send it.

Flips and snipes never spend your **reserve**, the gold you keep back for the goal.

## Mail, vendors and your other characters

- **Mail panel**: take all gold, take everything, and send your other characters the materials they need next.
- **Vendor panel**: sell junk, and anything worth more to a vendor than at the auction house; buy vendor-sold
  crafting materials.
- **Each character's errands**: trainers to visit, materials to mail, gold to pass to whoever needs it for training
  or for the goal.

## Prices you can trust

- **What things sell for**, not what they're listed at. Overpriced listings and market resets are ignored.
- **Price calls tested against real history**: a sharp two-day dip tends to bounce, so hold; a sharp rise tends to
  fall back, so sell into it.
- **Raid-week timing**: which materials to hold before raids open, and when to post them.
- **Tooltips** on every item: what it sells for, how fast, what you've seen it at, and what drops it.
- **A price of your own** on an item you watch: Goldfang tells you when it gets there.

## A weekly review that keeps score

- **Where your gold came from**: questing, gathering, crafting, selling, flips, each with its gold per hour.
- **Your ledger**: purchases, sales and auctions that expired, and what each resale actually made.
- **The advice scorecard**: how Goldfang's price calls and suggestions turned out, and a plain warning when there's
  too little data to judge.

## The companion (optional, Windows)

The **Goldfang companion** is a small Windows tray app. After each play session (and every 2 hours otherwise) it reads
your realm's auction house and your play history, works out the plan, and hands it to the addon (a `/reload` in game picks it up). It gives Goldfang:

- your next steps toward the goal, and your route with rates measured at your own pace;
- crafting plans, market moves, flips and snipes from your auction house's prices, brought in after each play session with no
  accounts or keys;
- each character's errands, and the weekly review with the advice scorecard;
- **your dashboard** on goldfang.gg: your gold, leveling and auctions over time, with a map of where you've been,
  beside everyone else's. Click **My dashboard** in the companion; there's nothing to sign up for;
- **price alerts** while you're away: a watched item is cheap or your auction was undercut, as a Windows notification
  or in your own Discord channel (off until you turn them on);
- **the leaderboards** on goldfang.gg, under a name you pick, if you put a character on them;
- one-click updates for itself and the addon (tick **Get beta builds** to get new versions first).

**Sharing makes Goldfang better for everyone, you included.** If you turn it on, the companion sends anonymous play
data (quest times, kill pace, drop rates, quest rewards, prices). Every player's routes are measured on that real play
and their prices come from it, so the more people share, the faster the routes and the sharper the numbers. It's off
unless you turn it on, and you choose what's shared.

## Install

1. Unzip `Goldfang-<version>.zip` into `World of Warcraft\_forever_\Interface\AddOns\` (you get `Goldfang` and
   `Goldfang_Guide` folders).
2. Start the game, tick Goldfang in the AddOns list, and log in. **Goldfang Guide**, listed under it, is the leveling
   guide: untick it to follow another guide and keep only the gold side.
3. Type `/gf check`: one line per feature, so you can see that everything works.

The **[player guide](docs/player-guide.md)** covers the first run, what's where, every command, and setting up the
companion. The companion, a Windows app that brings in your realm's prices after each play session and plans your goal, crafts to
sell and flips from them, is on [the download page](https://goldfang.gg/download.html#companion).

## Privacy

The addon makes no network connections, and everything it records stays in your own saved files. The companion keeps
its data on your PC and shares nothing unless you turn sharing on. Details in [PRIVACY.md](PRIVACY.md).

## Help and contributing

- **Questions and chat:** the [Goldfang Discord](https://discord.gg/FWYU4E5hZf).
- **Bugs:** [open an issue](https://github.com/goldfanggg/goldfang/issues/new/choose) and paste what `/gf check` says.
- **Code:** the [developer guide](docs/developer.md) covers the addon, the companion, the shared server and the tests.
- **What's new:** [CHANGELOG.md](CHANGELOG.md).

## Supporting Goldfang

Goldfang is free, and the addon never asks for money in the game. Running it does cost something: the server that fetches auction house prices every hour and publishes the
shared data. If you'd like to help:

- **Download it from CurseForge or Wago.** Both share their earnings with authors by downloads, and that alone covers
  most of the server.
- **Turn on sharing** in the companion. Your anonymous numbers make the prices, drop rates and gold-per-hour figures
  better for everyone.
- **Report bugs and ideas** on the Discord or GitHub.

## License

Goldfang is GPLv3 ([LICENSE](LICENSE)). It is built on public game data; the sources and their licenses are in
[CREDITS.md](CREDITS.md). Shared data published by the Goldfang server is CC BY 4.0.

World of Warcraft is a trademark of Blizzard Entertainment, Inc. Goldfang is not affiliated with Blizzard
Entertainment.
