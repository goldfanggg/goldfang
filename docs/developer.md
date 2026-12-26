# Goldfang: developer guide

How the toolkit behind Goldfang works: the Python pipeline (`wowgold/`), the addon (`addon/Goldfang`), the companion
app, the shared-database server (`server/`) and the tests. For players: [the player guide](player-guide.md).

## Ground rules

* Read-only on everything we don't own. TSM files, other addons and `WTF` are only **copied** into
  `work/raw/<timestamp>/` and parsed from there. Installed addons' data files (TSM, QuestieDB,
  SkillUpForever) are read in place and never written.
* The addon does no network I/O and no AH automation: every AH post, cancel and purchase is one click by you,
  in TSM or in Goldfang's AH panel (one click = one AH call; nothing runs on a timer, a loop or an event).
  The same goes for its merchant panel: one click sells one stack or buys one item.
  Data reaches it only through a Lua file the pipeline writes into the addon's own folder (loaded on
  `/reload`). The Python pipeline calls the Battle.net API itself. Other addons (TSM, Syndicator, Zygor, ...)
  are data sources for planning; Goldfang doesn't need any of them to act.
* Target client: Forever, Interface `16001`, build `1.60.1.70888`.

## Setup

```bash
python -m pip install -r requirements.txt
```

Python 3.13. The pipeline itself uses only the standard library; the dashboard and analytics need Streamlit,
which brings pandas and Altair with it.

For the API steps, set your Battle.net API client once as **user** environment variables (PowerShell),
then open a new terminal:

```powershell
[Environment]::SetEnvironmentVariable("BLIZZARD_CLIENT_ID", "your-client-id", "User")
```

```powershell
[Environment]::SetEnvironmentVariable("BLIZZARD_CLIENT_SECRET", "your-client-secret", "User")
```

Credentials are read from the environment only and never written to disk. Without them, the API steps
are skipped.

Optional `wowgold.toml` in the project root overrides the defaults in `wowgold/pipeline.py`
(`install_dir`, `account`, `db_path`, `keep_raw_days`, `[api] house_id = 114`, …).

## Run the pipeline

```bash
python -X utf8 -m wowgold.pipeline
```

Each run:
1. **files**: hashes the source files and, if they changed, copies them to `work/raw/<timestamp>/forever/`.
   It then ingests from the copy:
   * `AppData.lua`: TSM AppHelper market values, deduplicated by download time.
   * `TradeSkillMaster.lua`: accounting CSVs (sales, buys, expired, canceled, income, expense),
     deduplicated across runs including identical repeated rows; TSM gold log.
   * `DataStore*.lua`, `Syndicator.lua`: gold per character.
   * `AuctionatorInsights.lua`, `Auctionator.lua`: seed sales history (per-item aggregates, daily totals, your posts).
2. **api**: house 114 non-commodity and commodity snapshots, skipped when Blizzard hasn't refreshed
   them (about hourly). Stores per-item min, p10, median and market price, plus listings that vanished
   since the last snapshot (an estimate of sales). Raw dumps go to `work/api/raw/` (kept 14 days).
3. **items**: names and classes for new item IDs from `static-forever-us`.
4. **prune**: old snapshot copies (30 days) and API dumps (14 days).
5. **backup**: once a day, a checked, gzipped copy of the database in `data/backups/` (newest 7 kept,
   ~27 MB each; `keep_backups` in `wowgold.toml`). `python -m wowgold.backup` lists them, `now` makes one,
   `restore <file>` puts one back (stop the scheduled task first; the old file is kept as
   `wowgold.sqlite.before-restore`). The backups sit on the same disk: copy one elsewhere now and then.
6. **report**: refreshes this week's summary page. A report failure is logged but never fails the run.
7. **addon**: rewrites `AddOns/Goldfang/Data.lua` if the addon is installed.

Options: `--no-api`, `--steps files,api,items,prune,backup,report`, `--reingest` (re-run ingestion on the latest
copies, e.g. after a schema change). A lock file prevents overlapping runs.
The database is `data/wowgold.sqlite` (schema in `wowgold/db.py`).

**SavedVariables only update when you log out or `/reload`**, so log out (or `/reload`) before a run
if you want the latest TSM accounting.

### Schedule it (hourly)

**Installed 2026-11-11.** The Windows task **"WoWGold pipeline"** runs `C:\Python313\pythonw.exe tools\run_pipeline.pyw`:
* hourly at :35 (Blizzard's house dump updates around :22);
* only while you're logged in, with no console window;
* it catches up after sleep, has a 30-minute limit, and never overlaps a running pipeline.

Output is appended to `work\pipeline.log`. Credentials come from your user environment variables.

```powershell
Get-ScheduledTask -TaskName "WoWGold pipeline" | Get-ScheduledTaskInfo
```

```powershell
Unregister-ScheduledTask -TaskName "WoWGold pipeline" -Confirm:$false
```


### Pipeline-down alert

A second task, **WoWGold watchdog** (hourly at :55, `tools/watchdog.pyw` → `wowgold/watchdog.py`), shows a Windows
notification when the hourly run stops for 3+ hours, fails 3 runs in a row, gets no new AH data for 3+ hours, or
holds back new data because the dry run failed. Each problem is said once (again after 12 h) and "back to normal"
once. After sleep or a restart it waits a check before calling the pipeline stopped. Log: `work/watchdog.log`.

```bash
python -m wowgold.watchdog --test
```

Remove it with `schtasks /delete /tn "WoWGold watchdog" /f`.

## Dashboard and weekly report

```bash
python -m streamlit run dashboard/app.py
```

Most of it is also in game: Goldfang's **Stats** tab (`/gf stats`, from `wowgold/stats.py` → `plan.stats` in Data.lua)
shows the gold line, what each character holds, selling stats, price movers, crafting margins with their profit by day,
sessions, gathering and gold per /played hour. The TSM group audit stays here only.

The dashboard opens at http://localhost:8501. `.streamlit/config.toml` makes it reload when code in `wowgold/`
changes too, not only `dashboard/app.py`. If you see an `AttributeError` about a missing `analytics` function, the
server predates that code: stop it (Ctrl+C) and start it again.

It has these tabs:
* **Goal & advice:** goal progress (default: 100g by level 40), hours to that level from your XP pace, the gold/hour
  you need, and every way to make gold ranked for the goal with verdict, gold, gold/hour, capital and confidence:
  * sell spare stock;
  * mine or gather (with the next unlock);
  * training;
  * profession leveling as an investment (cost to cap, capital needed, what it unlocks);
  * flips from the current AH listings;
  * leveling.

  Set the goal in `wowgold.toml`:
  ```toml
  [goal]
  name = "Mount at 40"
  gold = "100g"
  level = 40
  character = "Tarn Ember"   # optional; defaults to your highest-level character
  ```
  It's one goal for the account: every character's gold and goods count toward it, and the goal character's
  level sets the timeline. Alts show it as "Mount at 40 (Tarn Ember)" and get their own steps (level up, gather,
  sell) without the level requirement. The same advice is at the top of Goldfang's plan window.
* **Overview:** net worth, profitable crafts, and today's flags (newly profitable recipes, demand spikes,
  falling prices on items you hold).
* **Crafting:** every Forever recipe priced live. Filter by known / learnable now / all, hide thin markets.
  A profit-history chart appears per recipe.
* **Market trends:** hourly price and estimated sales per item, and the biggest movers.
* **My sales:** realized profit (FIFO cost basis from purchases, else craft cost, else none), sell-through,
  expire and cancel rates, and posting-to-sale time.
* **Inventory & gold:** gold over time, gold tied up in inventory by character and location, and gold per /played hour.
* **Gathering:** value of your gathering mats per /played hour.
* **Groups:** TSM group audit (earning / opportunity / dead weight).
* **Time patterns:** hour-of-day and day-of-week patterns, shown after 7 and 14 days of data.

**Weekly summary:** `reports/weekly-<year>-W<week>.html` is a static page that the pipeline's `report` step
refreshes every run (`python -m wowgold.report` does it by hand). It covers gold and net worth, daily net
sales, best sellers, your top crafts, recipes worth learning, newly profitable recipes, price moves on items
you hold, demand spikes, and group opportunities.

### Analytics conventions (`wowgold/analytics.py`)

* **Prices** are the median of what's listed now and what actually sells: the API price (mean of the cheapest
  15% of listings), TSM's realm DBMinBuyout and the region DBRegionSaleAvg. TSM's listing averages (DBMarket,
  DBRegionMarketAvg) are not used since 2026-11-13: they count overpriced auctions that never sell, and in the
  falling launch market they sat far above sale prices (Runecloth: 18s 82c listed average, 8s 50c sold), which
  held items that should have posted and showed flips that would lose money. With fewer than three sources
  available, the lowest is used, so troll listings can't dominate. For items that sell daily the price is capped
  at 1.5x the region sale price (`analytics.RESET_CAP`): a market reset (someone buys out the cheap listings and
  relists high) makes the live price and the min buyout agree on a price nobody pays. Waylaid Crate: Journeyman
  Fabrics on 2026-11-13: listed at 84s, sold for ~17s 70c; Snipe bought crates at 50s as a "deal" before this.
* **Flips and snipes** count on reselling at the lower of the price and the region sale price, and skip items whose
  AH price is up 50%+ over the trend window (a likely reset). Anything you bought to resell that turns out to be
  worth less than you paid (you paid over 1.1x the price; a real deal is bought at ~83% at most) is "underwater": the never-under-cost floor is dropped so the
  Post tab sells it while the AH still pays more than normal, and its status line says so. The Post tab also lists
  everything you bought to resell in the last 14 days and still have, not just the plan's items.
* **Thin market** means fewer than 1 sold per day region-wide, or 2 or fewer listed on your AH.
* **TSM sale prices are already net of the 5% cut.** Craft revenue is market × 0.95.
* **Lost deposits** are estimated as `deposit_rate × vendor sell × quantity` for expired and canceled
  listings. TSM doesn't record deposits. Set `deposit_rate = 0.15` (the default) in `wowgold.toml` once
  you know Forever's real rate.
* **Est. sold** counts listings that vanished before reaching SHORT time left, plus partially bought
  commodity stacks. It **includes cancellations**, so treat it as an upper bound. TSM's region
  sold-per-day is the cross-check.
* **Learnable** uses the trainer requirement or the recipe item's requirement (SkillUpForever data), never
  the placeholder skill thresholds.

## Goldfang (companion addon)

Layout (0.17.0): a **Next box** on screen (goal, the next 3 steps, the grind/crowd lines, your quests), a
**summary** window (`/gf`: Today, Plan, Settings) and a **Details** window with a sidebar (Route, Quests, Crafting, Market,
Flips, Characters, Review). `/gf check` reports which features work on this client.

Named Ledgerwright until 2026-11-15 (0.15.0 renamed it: folder, `GoldfangDB`, `/gf`). The game only loads a save file under
its addon's own name, so each pipeline run writes the old `Ledgerwright.lua` (the pipeline's copy, never WTF itself) into
`AddOns/Goldfang/Migrate.lua`; Goldfang imports it once on first load and records `migratedFrom`, after which the file is a
stub. Both save files are ingested; their records are keyed, so nothing counts twice. Untick Ledgerwright in the AddOns list:
Goldfang's Today tab warns while it's still on.

Source is in `addon/Goldfang/` (Interface 16001). Install or update it, which copies only into
`<_forever_>\Interface\AddOns\Goldfang`:

```bash
python -X utf8 -m wowgold.addon install
```

**Restart the game client once after the first install**, because WoW only discovers new addon folders at
startup. After that, the pipeline's `addon` step rewrites `Data.lua` every run, and `/reload` in game picks
it up.

In game:
* `/gf` toggles the **Goldfang window** (0.10: flat dark panels, rows with item icons, values in coin icons,
  hover any row for the full why). Tabs:
  * **Today**: a goal card (gold and level progress bars, the route in one line, your auctions) and the numbered
    steps, one row each with a short title, one line under it, its value and an icon. Steps that happen at the AH
    open the AH panel's tab when you click them there (Post, Buy, Flip); the Blacksmithing step opens Smithing.
  * **Route**: your goal, the route's legs, and your measured rates (dungeon runs per instance).
  * **Market**: the ranked ways to make gold, your crafts budgeted against your gold, shopping list, mail from
    alts, gathering, other characters, and flags.
  * **Smithing**: the crafting profession plan (milestones, trainer ranks, what it earns).
  * **Flips**: did your flips pay, AH flips, vendor flips.

  0.10.1: steps worth under 10s (a craft for pennies, small flips) fold into one "Small stuff" step; the goal card
  shows this session's gold and gold per hour; vendor flips in zones above your level move under "Later"; the
  route's rates say "measured", "your pace" (your measured pace valued at a node you haven't mined yet) or
  "estimate"; when something you bought to resell sells or expires, a chat line says what it made against what you
  paid; and every Snipe scan refreshes the live AH price of every item on the AH (tooltips and holds use it).

  Right-click a step on Today to skip it: it stays hidden for 24 h, or until the step itself changes (other items or
  amounts); a "N steps skipped" row at the bottom brings them back. Mats from alts are only planned for when what
  you'd mail is worth 20s+ (`ns.MinMailValue`): one Copper Ore isn't worth logging on to another character for.

  `/gf today`, `/gf route`, `/gf market`, `/gf smithing` and `/gf flips` open a tab (`/gf details` = Market,
  `/gf summary` = Today). The AH and merchant panels use the same rows: icon, name and quantity, price, a status
  label (next, ready, posted, hold, undercut, deal, no deal), the next one highlighted, and the note on hover.
* **The window** remembers whether it was open, collapsed, where it was and its size, across `/reload` and
  logins. Drag the title bar to move it and the bottom-right corner to resize. The mouse wheel scrolls. Ctrl+wheel
  over it, `/gf scale 0.8` (0.6 to 1.6) and Settings > Size are one setting: the window, the Next box, the arrow and
  the guide's buttons all follow it. **-** collapses it to the title bar, which then shows
  your goal % and the next step; **+** expands it. `/gf reset` puts it back to the default position and size.
* Every item the plan says to post has a **min** price, its floor. The AH panel never posts under it; in TSM's
  Post Scan, post a row only if TSM's price is at least that much, otherwise keep the item. The floor is the highest of: 80% of the market price
  (`FLOOR_SHARE` in `wowgold/addon.py`), the vendor price grossed up for the 5% AH cut, and, for things you
  craft, break-even on the mats.
* **Deposits:** the post step only lists what your cash can cover in deposits (refunded when an auction sells,
  lost if it expires), choosing the most value per copper of deposit first; the rest shows as "Not yet" until
  sales bring cash in. Deposits are estimated at 20% of vendor price per post (a common assumption for
  24 h posts) until 3+ of your logged deposits match TSM posts; then the measured model is
  used: a rate and a minimum per auction (0.9.1; `addon.deposit_model`). Your 14 posts on 2026-11-13 paid 20% of
  the stack's vendor price, but never less than 1s, so a single median ratio (33%) overstated every deposit. At the auctioneer, commodity deposits come from the game (`C_AuctionHouse.CalculateCommodityDeposit`,
  with your TSM operations' duration). Profession tools and fishing poles are never suggested for selling.
* **Auction tracking:** Goldfang keeps its own list of your auctions, so posting doesn't make your goal
  total dip. It reads the full list whenever TSM or Syndicator fetch it at the AH (`OWNED_AUCTIONS_UPDATED`),
  records each new post from what just left your bags (`AUCTION_HOUSE_AUCTION_CREATED`; two posts too close
  together are left for the next full list rather than guessed), and follows "sold" / "expired" notices.
  Sold gold and returned items stay counted until you open your mail (sold entries for an hour, since the
  gold can take that long to arrive). The pipeline stores the list in `addon_auctions`; for tracked characters
  it's used instead of Syndicator's auction rows in inventory value, and it matches deposits to items by auction ID.
* **Route to the goal (data-driven):** Goldfang 0.6.0 logs what you do (`Activity.lua`; read-only listeners):
  * **Every minute:** seconds out in the world, XP gained, and money earned outside AH, mail, bank, trade and
    vendor windows.
  * **Quest turn-ins** (`QUEST_TURNED_IN`): XP and gold reward.
  * **Loot windows:** the kind (`IsFishingLoot` means fishing; `GetLootSourceInfo` means a node or a mob), the
    items that reached your bags, and the coin.

  `wowgold/activity.py` labels each minute as questing, grinding, fishing or gathering from the events around it,
  and measures each activity's gold/h and XP/h. Loot counts at AH value after the cut if the market is liquid,
  else vendor value; vendor sales aren't counted, since that loot was already valued. Each activity is measured
  over your latest 5 hours of it (`RECENT_HOURS`), so rates follow you as you level and change zones. An activity
  uses an estimate (marked `*` in game) until it has 30+ min of data. Mining keeps your measured pace (nodes/h,
  plus the mobs and coin on the way) but values each node at the best one you can mine now, so time spent on Tin
  doesn't stand in for Iron. Questing does the same with the nodes you pass (~10/h for you): the route assumes
  you quest where the best node you can mine is, and names the zone where that node spawns most (Iron: Arathi
  Highlands from level 30). The next tier after that (Mithril at Mining 175, Badlands from 35) is a later mining
  leg; the skill points it needs come from nodes you pass while leveling, and only the shortfall counts as
  mining time. A tier whose zone is above the goal level is left out. The route is the mix of activities that reaches
  the goal level *and* the gold target in the fewest hours (a two-constraint linear program; every single
  activity and pair is checked). An unlock such as Mining 125 for Iron is shown first and counted as time.
  The summary shows the route in one line; Details shows each leg's source and every rate.
  **Dungeons** (0.9.0): Goldfang marks minutes spent inside a dungeon or raid, and those are their own activity
  ("Run dungeons"), measured like the rest once you have 30+ min, with your runs per instance in Details (a run
  ends after 20 min away). Green-or-better drops count at what a vendor pays, since their AH prices are too thin to
  trust, so a dungeon rate is a floor; Details says how many there were.
* **The summary stays short** (0.8.1): the numbered steps, one line per post item, the best vendor flip, and
  the route. The explanations (how posting works, why not a profession yet, optional spells, the rates) are in
  Details.
* Vendor-bought items (e.g. Flint and Tinder) and profession tools are never suggested for selling: anyone can
  buy them from a vendor, so an AH listing above the vendor price rarely sells.
* **Plan line and "on track?":** under the goal, the summary states the strategy: level to the goal level and
  earn on the way (quests, loot, gathering), with the AH steps as the place you sell. Once Goldfang has
  measured 30+ min out in the world, it shows your rate and the projected gold at the goal level. If that's
  short, it also gives the hours of mining that cover the gap.
  * **Out in the world** means not resting (cities and inns are rest areas) and not AFK. Time in town doesn't
    count, and any gap between ticks over 2 min gets only 2 min of credit.
  * **Earned money** is any change while no AH, mail, bank or trade window is open: quest rewards, loot and
    vendor sales, minus repairs. Gathered items logged in the same sessions are added at market value after
    the AH cut. AH and mail money is tracked separately as market money.
* **Class training and trainers** (public data: cmangos classic-db and the installed QuestieDB; `wowgold/gamedata.py`):
  * **Class spells in the goal:** the goal adds the goal character's *required* class spells from the next
    level up to the goal level (Tarn, Warrior 27-40: ~13g 40s). The goal line shows the split, e.g.
    "100g for the mount + 13g 40s Warrior spells to 40 (optional ones: ~27g more)". Optional spells are shown
    but not added. Each character also gets "Next Warrior spells at level 30 (~2g 40s)", which becomes a
    "Train your Warrior spells" step once you reach that level.
  * **Trainer locations:** training steps say where to go, e.g. "at Thunder Bluff 44.2, 45.6". Goldfang
    picks a trainer in your current zone if there is one, else Orgrimmar, Thunder Bluff, then Undercity.
* **Live check:** when TSM's Post Scan (or you) searches the AH, the game fires
  `COMMODITY_SEARCH_RESULTS_UPDATED` / `ITEM_SEARCH_RESULTS_UPDATED`. Goldfang reads those results, notes
  the cheapest listing from another seller, marks the item **ok** or **HOLD** in the plan and tooltip, and
  warns in chat (at most once per item every 10 minutes) when it's under the floor. This part only listens;
  the searches are TSM's, yours, or the AH panel's.
* **AH panel** (`AH.lua`, 0.7.0): opens next to the auction house (`/gf ah` turns it off or on). Five tabs, and
  one big button that always says what its next click will do. Each click makes exactly one AH call
  (Blizzard only accepts posts, cancels and purchases from a hardware click; these calls work on
  Forever):
  * **Post:** the plan's post list, limited to what's in your bags. Click 1 searches the item; click 2 posts it
    at 1c under the cheapest listing by another seller (yours are ignored), never under the floor; with no
    other sellers, at the market price (or the floor if higher). Under the floor: **hold**, not posted.
    Commodities post the whole quantity in one click, gear one item per click. It checks the deposit against
    your gold first.
  * **Cancel:** "Load my auctions", then per item: search, then cancel (one auction per click) only the ones
    that someone undercut *and* that could be reposted above the floor. Canceling loses the deposit; the items
    come back by mail.
  * **Buy:** the AH part of the shopping list. Click 1 gets the game's price for the quantity; click 2 buys it
    only if the unit price is within your max (`/gf maxprice`, default 120% of the plan price) and you have the
    gold. Over the max: skipped and the quote released.
  * **Hold flips** (0.10.2, in the Flip tab after the flips): bought well under what an item sells for over time, to
    relist at that price and hold until it sells, even when cheaper listings sit in front of it now. Stricter than
    flips on everything else: 30%+ under the sale price after the cut and expected deposits, 50+ sold a day
    region-wide, a flat or rising price over the trend window (in a slide, holding sells for less), at most a tenth
    of a day's region sales. Bought ones are logged as "hold", so "Did your flips pay?" shows flips and hold flips
    side by side: the test of which earns more.
  * **Snipe** (0.9.0): price errors anywhere on the AH: listings far under what the item sells for. One click browses the whole
    AH (`SendBrowseQuery`: the cheapest listing of every item, cheapest first); each further page is one more click
    ("Load more of the AH"). Anything listed under its deal price (what it sells for, after the 5% cut and the
    deposits you'd expect to lose, with a 15% margin) and within your spare gold after `/gf reserve` is flagged. The
    prices come from the pipeline for every item that sells 5+ a day region-wide, isn't thin and isn't oversupplied,
    and isn't sold by a vendor (`opportunities.snipe_prices`).
    * The Buy tab's price check (0.29.128, CheckPrices.lua and `ns.CheckStart` in AH.lua): searches only, one every second or
      two from a click, for the mats on the list and what the plan's crafts sell. The listings are kept 6 hours in
      `GoldfangDB.checked[house]`; `ns.BuildPlan` weighs each craft at what its next mats cost there, and a crafting
      stretch's mat is bought as far as it stays within the max on average. The Buy tab asks again after 15 minutes.
    * Make or buy (0.29.129): `addon.makes_worth` puts how to make a mat, with what its inputs cost, on the plan's reagents
      (`own`; `keep` when the inputs sell for more than the mat). `ns.BuildPlan` takes the cheaper way for each craft, at the
      checked prices when there are any; `craftBatch` (Crafting.lua) does it for a stretch, from the mats' `buy` rows.
    * The bait guard (0.29.123): `opportunities.usual_lows` is the price each item's cheapest listing was at or under in
      25% of the week's hourly snapshots; flips and snipe prices hold the resale price so only a listing 5%+ under it
      clears the margin. AH.lua also keeps "first:last seen:lowest" per item at its deal price from your own scans
      (`GoldfangDB.snipeCheap[ruleset]`) and says so on a deal after 4 hours; it hides nothing. Prices over a day old
      need the 40% margin.
    * Trade goods (commodities): the next click searches the item live and applies the flip rule to its listings
      (resale capped 1c under the listings left after your buy, at most 10% of a day's region sales, never your own
      listings), then get the price and buy, and its min is raised to what you paid. No deal: it says why (for
      example "cheapest 7s, but more are listed at 7s 01c").
    * Gear and other single items are listed for you to check and buy in the AH's Browse tab, if they'd make 10s+
      after the cut, best first: one price per item can't tell a good random suffix from a bad one.
    * "Internal auction error." is the AH refusing a request that came too soon: the panel says so and frees the
      button; auto-scan waits 6 s, and spaces all its requests 2 s apart.
    * **Start auto-scan** (your choice, 2026-11-13): while it's on, the searches repeat by themselves:
      the browse, its pages, the live check of each candidate, and a fresh browse every 10 s once the
      whole AH is checked (when the AH's throttle allows). Searches only: a deal plays a sound and waits, and every
      purchase step stays one click. A candidate already found to be no deal isn't rechecked at the same price for
      5 minutes. It stops when you leave the Snipe tab or close the AH.
    * The panel grows with its text.
  * **Flip** (0.8.0): listings the pipeline found in the last hourly AH snapshot priced well under what they
    resell for (see Opportunities below). Same two clicks as Buy, with the flip's max price; the live price
    decides, so a listing someone already bought is simply skipped. Never spends the gold kept back with
    `/gf reserve`. After a buy (here or in the Buy tab), that item's min becomes at least what you paid, grossed up
    for the cut and the deposit, for 14 days, so the Post tab can't sell a flip at a loss.
  * **Skip** moves to the next item; **Refresh list** rebuilds the tab from your current bags and plan.
* **Merchant panel** (`Vendor.lua`, 0.8.0): opens next to a vendor (`/gf vendor` turns it off or on). One button,
  one action per click:
  * **Buy** anything this vendor sells that's a vendor flip (limited stock that resells on the AH), one at a time;
    its min is raised to what you paid.
  * **Sell** one stack per click of: junk (gray items), and unbound items a vendor pays more for than the AH nets
    you, either because your own auctions of it keep coming back or because the vendor price beats the AH price
    after the cut and the deposits you'd expect to lose. Never soulbound non-junk items, things you use (food,
    potions, tools), or reagents your plan crafts with. It only sells while the merchant window is open (the game
    would *use* the item otherwise) and re-checks the bag slot before each click. Mistakes are in the vendor's
    Buyback tab.
* **Profession coach** (`ProfCoach.lua`, `Professions.lua`, `Crafting.lua`; `wowgold/profplan.py`, 2026-12-07):
  Cooking and First Aid are planned like the crafting professions (their Expert rank is a book, Artisan a quest:
  `training[].how`). A mat you can make from what you or your alts hold gets `own` (its recipes and spells), used
  unless buying saves more than `OWN_SAVE_SHARE` of the stock's sale value and `OWN_SAVE_MIN`; the game checks an
  unconfirmed recipe with `IsPlayerSpell` and records it in `GoldfangDB.known`, which the companion reads
  (`addon.known_from_game`). Cooking meats that mobs near your level drop cost their vendor value (`drop`, and the
  plan's `keep` by zone for the guide box's "As you go: keep X"). `altStock` is what your alts hold of the mats
  ("Mail from your alts"). All additive: older addons ignore them. A small panel beside the profession window says
  the next recipe and the bag counts; a click selects it (`SelectTradeSkill` / `C_TradeSkillUI.OpenRecipe`).
* **Opportunities** (0.8.0, `wowgold/opportunities.py`; in the plan, the summary and the panels):
  * **What sells for you.** Every auction ends in a mail ("Auction successful / expired / canceled: X"), even
    ones that ended while you were offline. Goldfang lists the inbox headers when the mailbox opens
    (`Outcomes.lua`; it never opens, takes or deletes mail) and logs one outcome per mail. The pipeline counts
    sold / expired / canceled auctions per item from that log or TSM's accounting, whichever saw more. Once an
    item has 3+ of your own auctions, your sell rate replaces the region's (TSM `DBRegionSaleRate`):
    * the post list puts things that sell first (value x sell rate per copper of deposit) and marks slow ones
      "(slow: 1 of 4 sold)";
    * items that mostly come back and that a vendor pays more for move to a **Vendor instead** step (the merchant
      panel sells them);
    * the tooltip shows "Your auctions: 1 of 4 sold, 3 expired".
  * **AH flips.** From the latest hourly commodity snapshot: for items that sell 5+ a day region-wide (not thin,
    not oversupplied), buy the cheapest listings while each still makes 15% after the 5% cut and the expected
    deposits (the deposit times the expected expiries before a sale, from the sale rate). The resale price is the
    lower of the market price and 1c under the next listing left after your buys, since that's what you'd have to
    beat. At most 10% of a day's region-wide sales per item. Your own listings are skipped. The summary shows the
    ones your gold covers after deposits; Details lists them all.
  * **Vendor flips.** SkillUpForever's `LimitedStock` (vendor items with limited stock: recipes, patterns, some
    gear) against AH prices: buy price from SkillUp or the item API, profit after the cut and expected deposits,
    region sales 0.2+/day. Vendor locations come from Questie's NPC spawns (your faction or both). The summary only
    suggests vendors in zones up to 5 levels above you (Classic zone levels); Details lists the rest with "(level
    55+ zone)".
  * **Did your flips pay?** (0.9.1) Every purchase from the AH panel and the merchant panel is logged with why
    (plan, flip, snipe, reset, vendor). The pipeline matches the ones bought to resell, oldest first, to the sales
    of that item after them (mailbox log), up to the amount bought, net of the deposit that comes back with a sale;
    an expiry after a purchase loses its deposit (`opportunities.flip_results`, last 14 days). Details shows bought,
    sold, profit per source and anything that lost money; the summary adds one line once something has sold or
    expired. This is the check on the 15% deal rule: if flips lose, the rule is too loose.
  * **Price trends.** (0.9.1) The AH market price at the end of the last 7 days of hourly snapshots against the
    start (median of the first and last 12 h; needs a day of data). Down 10%+ is a slide, not a dip: the post min
    for that item drops from 80% to 50% of the market price, so it posts instead of waiting while the price keeps
    falling. The tooltip shows "AH price down 18% in 2 days: sell, don't hold" and the post list tags it.
  * **Buy the cheap ones instead of undercutting.** (0.9.1, Post tab) When a few cheap units sit under the rest,
    the Post tab offers to buy them first (get the price, buy) and then post everything 1c under the next listing,
    if that brings in 1s+ more than undercutting (or holding), every bought unit resells for 5%+ more than it cost
    after the cut, you'd buy no more than you're posting, and it fits your spare gold. Skip declines it for that item.
  * **Profession plan** (`wowgold/profplan.py`, Details "Blacksmithing plan"): your crafting profession as an
    investment. The cheapest path point by point (mats at what they sell for, your own ore included since using it
    means not selling it; each product resold at the AH only as many as ~10% of a week of region sales, the rest
    vendored), paying the trainer at each rank and stopping where your level does. Milestones (125, 150, 200, 225,
    250, 300) show the mats bought along the way and the net cost once the products sell. Then what it earns: every
    recipe with 5s+ profit at what its product sells for, with how many a week ~10% of the region's sales would be.
    The summary shows the next milestone when it pays for itself and its mats fit your gold. (The advisor's old
    estimate resold every product, so it planned 132 Bronze Shortswords for a market that buys a handful a day.)
  * **Best gathering zone.** Goldfang 0.8.0 logs the zone of every loot window and minute. Per profession and
    zone, the pipeline measures nodes per hour and gold per hour over your gathering time (older loot rows get
    the zone the gathering log noted for the same items). Details shows "You in Stonetalon Mountains: 30 nodes/h,
    ~26s/h (0.8 h measured)"; the summary names your best zone once it has 30+ minutes.
* **No other addon in game** (2026-11-16): Goldfang's own panels do the posting, buying and mail, so nothing in game
  sends you to another addon or names one (`tests/test_no_other_addon_names.py`). The old TSM link (`TSM.lua`:
  TSM's min vs your floor, ungrouped items, its crafting queue, and the "Copy TSM search" box) is gone. The pipeline
  still reads TSM's saved data when it's there (your Auctioning rules become Goldfang's post rules, `Prices.lua`),
  and reads TSM durations from the profile with the most groups among those your characters use (usually a published
  group set), not whichever character comes first in the file. The AH panel's post tooltip
  shows which of your rules prices the item (`ns.PostRuleNote`).
* `/gf maxprice 130` sets the Buy tab's max price (default 120% of the plan's price). `/gf reserve 50s` sets gold kept
  out of the craft budget.
* `/gf vendor` turns the merchant panel off or on.
* `/gf session` prints gold this session and gold/hour. `/gf tooltip` toggles the tooltip lines.
* The window comes back at login as you left it (open, or folded into the Next box).
* Item **tooltips** gain a Goldfang block: market price and region volume, "Post at least" (the
  floor, plus the live AH price if seen in the last 2 hours), your units sold and
  sell-through, how your auctions of it ended (and "vendor it" when the AH doesn't pay), your average net sale
  and realized margin, your craft profit, and any flag.

The addon logs to `GoldfangDB` (account-wide SavedVariables, 60 days kept), which the pipeline ingests:
* **sessions:** start and stop time and gold per character; crashes are closed using a 60-second heartbeat;
* **gathering:** increases in your gathered-mat items while no mail, AH, bank, merchant or trade window is open;
* **auctions:** your current auctions (see Auction tracking above);
* **outcomes:** how each auction ended, one row per auction mail (0.8.0);
* **activity:** minutes, quest turn-ins and loot windows, with their zone (0.8.0) for the best gathering zone;
* **deposits:** the money drop around `AUCTION_HOUSE_AUCTION_CREATED`, matched in the pipeline to TSM's
  post records, which calibrates `deposit_rate` (shown under My sales on the dashboard).

**Policy and taint:**
* No automation, input simulation or network. The only actions are the AH panel's and merchant panel's, and
  each is one call from one click of their button: `C_AuctionHouse.SendSearchQuery`, `PostCommodity` /
  `PostItem`, `CancelAuction`, `StartCommoditiesPurchase` / `ConfirmCommoditiesPurchase`, `QueryOwnedAuctions`,
  `C_Container.UseContainerItem` (selling, only with the merchant open) and `BuyMerchantItem`. Everything else
  only reads: tooltip data (`TooltipDataProcessor.AddTooltipPostCall`), AH search results, owned auctions, inbox
  headers and merchant items, all APIs that work on Forever. It hooks no Blizzard functions and touches no
  secure frames.
* Say price in chat (`SayPrice.lua`, 0.29.124) fills the chat box (`ChatFrameUtil.OpenChat`) and never sends: a test keeps
  `SendChatMessage` out of the addon. Its button is a frame of Goldfang's own under `ItemRefTooltip`.
* It guards tooltip data with `issecretvalue` for Midnight-era secret values.
* Every API it uses was checked against code that runs on Forever's 16001 client.

Tests run the real Lua files in Lua 5.1 against a mocked WoW API: `tests/test_addon_lua.py` with
`tests/wow_mock.lua`, via `lupa`.

## Overlay item lists for TSM

```bash
python -X utf8 -m wowgold.groups
```

Writes to `exports/`:
* `overlay_groups.md`: summary and item names.
* `tsm_shopping_searches.txt`: **recommended**. Paste a line into TSM Shopping and save it as a
  favorite. This moves no items.
* `tsm_overlay_import.txt`: one TSM group-import string. TSM keeps each item in only one group, so
  answering **Yes** to "Move N already grouped items?" takes those items out of their current groups.

## Data locations (this machine)

| What | Path |
|---|---|
| WoW install | `C:\Games\Battle.net\World of Warcraft` (registry `Uninstall\World of Warcraft`) |
| Forever client | `…\_forever_` (`.flavor.info` = `wowf`) |
| AppHelper market data | `…\_forever_\Interface\AddOns\TradeSkillMaster_AppHelper\AppData.lua` |
| Account SavedVariables | `…\_forever_\WTF\Account\<account>\SavedVariables\` |
| TSM Desktop app config/backups | `%APPDATA%\TradeSkillMaster\` |
| Working copies | `work/raw/<timestamp>/`, `work/api/` (git-ignored) |
| Database | `data/wowgold.sqlite` (git-ignored) |

The file formats are documented in [docs/data-formats.md](data-formats.md).

## Code

| Module | Purpose |
|---|---|
| `wowgold/luasv.py` | SavedVariables / Lua-table parser (handles AppHelper base-32 blobs) |
| `wowgold/apphelper.py` | Decodes `AppData.lua` into TSM price sources |
| `wowgold/paths.py` | Finds the Forever client and account (no hard-coded paths) |
| `wowgold/db.py` | SQLite schema |
| `wowgold/ingest.py` | SavedVariables / AppHelper ingestion with deduplication |
| `wowgold/bnet.py` | Battle.net API: auction snapshots, vanished-listing diff, item metadata |
| `wowgold/pipeline.py` | The runnable pipeline |
| `wowgold/skillup.py` | Reads SkillUpForever's Forever recipe, threshold and trainer tables |
| `wowgold/groups.py` | Overlay item lists and TSM exports |
| `wowgold/analytics.py` | Phase 2 metrics (prices, trends, crafting margins, profit, sell-through, inventory, gathering, group audit) |
| `wowgold/report.py` | Weekly static HTML summary |
| `dashboard/app.py` | Streamlit dashboard |
| `wowgold/addon.py` | Installs Goldfang and writes its `Data.lua` |
| `wowgold/activity.py` | Measures gold/h and XP/h per activity from Goldfang's log and plans the fastest route |
| `wowgold/profplan.py` | A crafting profession as an investment: realistic leveling cost and what it earns once there |
| `wowgold/opportunities.py` | Your sell rates, AH flips, vendor flips, best gathering zone (for the addon) |
| `addon/Goldfang/` | The companion addon. Plan.lua is the plan model; each view has its own file: Today, Route, Crafting, MarketView, Characters, Review, Settings, Window (the summary frame), Details, Tracker (Next box), QuestDB, Pins, Mail, AH, Vendor |
| `wowgold/scorecard.py` | Advice scorecard: resale by kind, posts vs market, falling/steady calls backtested against the base rate |
| `wowgold/watchdog.py` | Pipeline-down alert (its own scheduled task) |
| `wowgold/dryrun.py` | Dry run of the installed addon; the pipeline runs it after every export and keeps the last good data |
| `wowgold/raidprep.py` | Raid prep, and the raid-week watch: pre-raid baseline (median of the 7 days before Dec 9), hold week (not raid mats sliding 5%+ a day), sell weeks (Dec 9-23); raid buff foods (`BUFF_FOODS`) |
| `wowgold/questdb.py` | Builds Quests.lua (one TAB-separated string per row, split on lookup) |
| `wowgold/tsm_price.py` | TSM price-string tokenizer, parser and offline evaluator |
| `wowgold/forever_items.py` | "Does this item exist in Forever?" index (QuestieDB's items + AH data) |
| `wowgold/audit_tsm.py` | Audits a TSM profile against Forever |
| `tools/probe_bnet_forever.py` | One-off Battle.net API probe |

## Rerun the TSM profile audit

Copy fresh files first (the pipeline does this: see `work/raw/<latest>/forever/`), then:

```bash
python -X utf8 -m wowgold.audit_tsm --sv "work/raw/<latest>/forever/TradeSkillMaster.lua" --profile "<your profile>" --appdata "work/raw/<latest>/forever/AppData.lua" --addons "C:/Games/Battle.net/World of Warcraft/_forever_/Interface/AddOns" --out docs/audit
```

## Tests

```bash
python -m pytest -q
```

Tests marked "real fixture" use copies of real files in `tests/fixtures/` (git-ignored).

### The companion app (Windows)

```bash
python tools/build_companion.py
```

It needs the cmangos classic-db dump in `data/cmangos/` (`ClassicDB_*.sql.gz`, from github.com/cmangos/classic-db)
with that repository's `COPYRIGHT.md` and `LICENSE.md` beside it: they ship with the dump, and the build stops without them.

Builds `dist/GoldfangCompanion/GoldfangCompanion.exe` (and a zip): a tray app that runs the pipeline at :35 every hour,
shows the pipeline-down alerts as notifications, and has Run now, the weekly report, Setup, "Share my game data" and the
data folder in its menu. First run opens a setup: the WoW folder (found for you), install the addon, optional Battle.net
API keys (kept as your Windows environment variables), sharing (off unless ticked), start with Windows. Data lives in
`%LOCALAPPDATA%\Goldfang`. `GoldfangCompanion.exe --run-once [pipeline args]` runs once without the tray;
`--selftest <folder>` checks a build. Run from source: `python -m wowgold.companion`.

### Price alerts (`wowgold/alerts.py`)

Off until turned on (`[alerts]` in `wowgold.toml`: `on`, `cheap`, `undercut`). `Tray.loop` calls `check_prices` every
`alerts.EVERY` (30 min) while no `Wow.exe` runs: it fetches the price feed (an unchanged one comes back empty), compares
the watch list (`GoldfangDB.settings.watch`) and the active auctions with each auction house your characters use, and
says each thing once (`decide`). Items sold in versions are left out, since the cheapest listing is any version's. Item
names come from `GoldfangDB.itemNames` (`ns.KeepNames`), because a PC without API keys has none. State and the webhook
(encrypted with DPAPI) are in `data/alerts.json`. A Windows notification holds 255 characters and pystray drops a longer
one without an error, so `message` takes a limit. `python -m wowgold.alerts` prints what it would say and sends nothing.

### Shared database (local test server)

```bash
python -m server.app --port 8787
```

The server for players' uploads (`wowgold.share`): it publishes per-region data files (CC BY 4.0) with only what enough
players agree on. Sharing is off until `share.enabled = true` in `wowgold.toml` (or the companion's setup);
`python -m wowgold.share preview` shows what an upload would hold. It runs locally until a host is chosen.

### Public repository and the privacy check

`python tools/make_public_repo.py` builds `dist/goldfang-repo` and runs `wowgold.publiccheck` on it before committing;
any finding stops it. The private values (git name and email, Windows username, character names, account, keys) are
read from this machine when it runs, never written in the code. `python -m wowgold.publiccheck --strict --all
dist/goldfang-repo` also lists every other addon named in code and developer docs. Naming an addon the code reads or
checks for is fine there; a line saying Goldfang's work came from one ("was X's", "replaces X's", "the way X does",
"X-style", "built from") fails anywhere but CREDITS.md. The research and planning notes (`docs/release-plan.md`,
`docs/phase0-findings.md`) stay out of the public repository.

**Going public (once, agreed 2026-11-22):** the repository's first commits, made while it was private, name other
addons in the player docs. Before it's made public, build it fresh (`python tools/make_public_repo.py`, without
`--update`: one first commit), check it, and force-push that once in `dist/goldfang-repo`
(`git push --force origin main`). From then on, `--update` only.

### Release package

```bash
python -m wowgold.release
```

Builds `dist/Goldfang/` and `dist/Goldfang-<version>.zip`: the addon with Quests.lua for both factions (public quest data,
sources and licenses in CREDITS.md, valued without AH prices), placeholder data files, LICENSE and CREDITS.md. It stops if your characters' names
are anywhere in it, then dry-runs it as a brand-new player with no companion.

### Dry run with your real data

```bash
python -m wowgold.dryrun
```

Loads Goldfang the way the client does, with the installed data files and a copy of GoldfangDB (copied to
`work/dryrun/` first), as Tarn Ember without and with TSM and as Bank Ember. It opens every view, clicks every row, draws
pins on every mapped zone, hovers every priced item and fires a session's events (loot, mail, AH, merchant, quest
turn-in, level up). Then it plays the learning (2026-11-22): walking with the position moving, into a cave and out
with the map open, an NPC indoors, a quest accepted and handed in, the first quest step skipped twice and left out,
routes sent to the party and received back (a broken message and a stranger's whisper too), and `/gf learned`; the
coverage line counts what each did. It prints errors, rows whose text looks broken (nil, nan, "item 1234"), memory and the slowest
steps. `tests/test_dryrun.py` runs the same checks (skipped without a game install) with a 9 MB memory budget.

### How the leveling route is built

`wowgold/journey.py` (2026-11-23, rebuilt after the owner found the old route sending Durotar's walk out and back from
Razor Hill and the 30s across the sea and back by turns). `guide.build_steps` calls `journey.build` per faction; class
quests keep their own legs (`guide.class_legs`), appended after.

* **The pool** (`journey.pool_of`): every quest the side can take solo in the open world, with dungeon and group quests.
  It leaves out:
  * raids, and quests needing level 60;
  * quests whose giver stands only in the other side's home or leveling lands (`LANDS`);
  * unflagged repeatables (`POOL_OUT`);
  * quests with no giver and nothing to do.
* **Starting zones**: each race's, from its spawn, with its capital for hand-ins. The tokens are `z<map> r<races>`.
  The shared journey then starts where `SHARED_START` says (the Alliance's: Stormwind, for Westfall), else wherever
  pays best.
* **The journey** (`Journey.run`): one visit after another. The next visit is the map with the most XP per second,
  counting the trip there (`travel_sec`):
  * a zone's continent and rough position are in `GEO`; `ISLANDS` are a boat from either side;
  * every visit costs a little more (`VISIT_SEC`);
  * a hand-in's XP counts for a quarter, so hand-ins are batched;
  * a trip for one or two steps counts for a fifth;
  * zones on the continent you're on count `CONTINENT_STICK` times over.

  A zone with `AHEAD_MIN` quests or more in the `AHEAD_LEVELS` levels just past what you can take also counts the
  trip back you'd need (Desolace was visited six to eight times). When only far-off one-step trips are left, those
  quests are left out. Leaving a map drops objectives still too high
  for you unless the map has enough of that level left to come back for.
* **A visit** (`plan_visit`): built nearest first, with the quests you already have counting at `MINE_SHARE` of their
  distance. It's then improved:
  * moving a step or a run of up to 3 steps;
  * moving a whole quest's steps;
  * reversing a stretch of the walk.

  Each change is checked by `check` against the rules: a quest before its follow-up, your level (accepts up to
  `LEVEL_AHEAD` over you, objectives under `HARD_OVER`), the log (`LOG_CAP`), and timed quests and escorts at once. The
  cost is the walk, plus `HOLD_COST` for each step a finished quest waits, plus `GREY_COST` a level for a hand-in far
  under you. Objective spots are the busy squares of its mobs or objects; each step takes the one nearest where you are
  (`spot`).
* **The routes** (two since 2026-11-25; see *Two routes and Mount money* below):
  * *Completionist* is the journey with gray quests done while there, and goes on past 60.
  * *Leveling* (`select`) keeps, per level, the quests that pay best for their time, with the walk each adds in
    the completionist's journey. Its XP selection goes by XP a minute; its gold selection, one of the ways it tries,
    by gold a minute first, then XP a minute. Both keep quests until the level's XP is covered `BAND_MARGIN` times.
    Each quest's chain prerequisites come along. The XP selection also leaves out quests slower than grinding
    (`GRIND_SHARE`). The journey is then planned through them, stopping at 60.
* **Shared kills** (`Journey.share`): kill quests on the same mob within `SHARE_LEVELS` of each other count only
  their share of the kills (the most any of them needs, split between them) in their minutes and kill XP. This is
  worked out for each run's own set of quests, and `tools/route_bench.py` (on the owner's PC only) times both routes
  this way.
* **Breadcrumbs**: the quest before another in its chain (`next` in the data) is handed in first while it's in your
  log, and isn't needed otherwise. It isn't pulled in as a prerequisite.
* **The cache**: `questdb._cached_steps` keeps the built route in `work/route_cache/`, keyed on what it's built from
  and `journey.VERSION` (bump it when the journey changes). The export uses it; tests and the release build don't.
* **In game** (Guide.lua), the route's order is followed: what's left where you are, then the route's next zone
  (`JOURNEY`). The old "another zone pays 25% more" choice remains only for older quest data. Dungeon quests are
  asked about once (`ns.GuideDungeonAsk`, Settings > Dungeon quests, `/gf dungeons`); answered yes, the route's
  dungeon quests are taken with their run, once it's planned (GuideRoute.lua's `LOOP.dungeon = "run"`, 2026-12-06).
* **Long carries** (2026-12-06, the owner on loops): the release (and this PC's export) leaves out of the levelling
  route (not the solo one) the quests carried `guide.LONG_CARRY` (8) levels or more from accept to their last step (`long_carries`,
  `LONG_CARRY_TO = "last"`, `questdb._long_out_of`), not what a later route quest or a dungeon run needs. The loop gate
  (GuideRoute.lua's `LOOP.on`: an accept whose quest isn't done on this visit waits for the last visit to its giver's
  map) is off: 1-5 h slower to 60; so is the hub return (GuideOrder.lua's `HUB`: finished quests at one spot near you
  handed in before going on), +0.1 to +3.2 h. The play-through's `loops:` line (and `GF_LOOP_DUMP`) measures the log: its most,
  hours at 30+/35+, its mean and the finished quests in it, taken-to-done and done-to-handed-in hours, hub returns.
* **Long trips** (2026-11-24, `lone_trips`): after a gold or fast route is built, a kept quest whose own steps add
  more than `LONE_WALK` map % of walking is a trip of its own. It's judged together with the kept quests after it in
  its chain, up to `LONE_TAIL`. If together they pay under `LONE_SHARE` of the level's typical quest (XP a minute, with
  the walk at `SEC_PER_PCT`), they're left out and the route is built again, up to `LONE_ROUNDS` times. A quest that
  opens a longer chain stays.
  * Measured: walk per quest 17.3–17.4 on every race's gold path (it was 18.4–19.5), and 85 zone visits. Time to 60 is
    88–89 h, as before. Hillsbrad is 33 walk per quest (it was 40). Its Battle of Hillsbrad chain still goes from Tarren
    Mill to the fields and back for each part: the chain needs it.
* **Walking** (2026-11-24, the owner: "fix hillsbrad too"): `guide.walk_min(pct, zone, level)` turns map percent into
  minutes by the zone's own size (`zone_yards`): measured in game first, else `ZONE_YARDS` (Classic's), else
  `DEFAULT_YARDS` (Forever's own zones until measured). It's at `YD_PER_MIN` on foot and `MOUNT_YD_PER_MIN` from
  `MOUNT_LEVEL`. `journey.walk_sec` is the same in seconds. Quest minutes, gold/fast's walk cost, `lone_trips`
  (`LONE_MIN` of walking makes a trip) and `routetime.hours` use it.
  * Goldfang measures each quest map at login (Pins.lua `ns.RecordMapYards`: `GoldfangDB.mapYards`, map -> "w,h"
    yards). `ingest.ingest_map_yards` keeps them in `map_yards`, and `questdb.build` puts them in `db["yards"]` by
    zone name (`guide.set_zones`).
  * Before this, every zone was taken as 1,200 yards across (12 yards a map percent; Hillsbrad is ~40, the Barrens
    ~84), so walking read 3 to 8 times too cheap.
  * Results (time to 60 in the route review's own measure, which now counts walking at its real cost):

    | | Gold | Fast | Zone visits | Walk per quest |
    |---|---|---|---|---|
    | Horde | 110–112 h | 112–113 h | 106 / 112 | 16.2–16.8 |
    | Alliance | 108–109 h | 108–109 h | 100–104 | 17.4–17.5 |

    Hillsbrad on Orc gold: 16.5 a quest (it was 33).
* **Sets** (`finish_sets`): a quest that needs several others first, when one of them is kept, comes with all of them
  if they're within `SET_LEVELS` (the Un'Goro pylons and Making Sense of It). `lone_trips` never trims a set.
* **Variants** (`build`, `VARIANTS`): each gold or fast path is built with no trim and with `lone_trips` at bars
  0.6 to 1.0. Each is measured with `wowgold.routetime` (`walk_of` and `hours`, the measure the route bench uses) from
  the shared journey's start, and the quickest kept (zone visits aren't counted against a route: the owner, "it's
  about efficiency"). The planner is sensitive: a few
  quests more or less send it another way late on, 2 to 3 h either side, and no one bar is best for every faction and
  path. `JY_DEBUG=1` prints each variant.
  * Results (gold / fast, time to 60, zone visits, walk per quest):

    | Side | Gold | Fast |
    |---|---|---|
    | Horde | 90–91 h, 85 visits, 17.3–17.5 | 89–90 h, 88 visits, ~18 |
    | Alliance | 89–90 h, 95 visits, 16.8–16.9 | 88–89 h, 96 visits, 16.7–16.8 |

    These are about 2 h more than before only because the kill-XP fix took out Crystals of Power's phantom XP.
* **Gold and Balanced** (2026-11-24, the owner: the gold path is "to help players get their level 40 and 60 mount
  money"; a scale Fast · Balanced · Gold · Completionist):
  * `mobfarm.level_farms`: the best normal mob farms for each level and side (`FARM_LEVELS`, at least `FARM_SPAWNS`
    spawns, Classic coin and drop rates at auction estimates, `FARM_KPH` kills an hour), in `db["farms"]` and
    Quests.lua's `ns.qdb.farms`.
  * `journey.farm_rate`: copper an hour at a level's best farm.
  * `select(gold_worth=, farm_gpm=)`: a quest's worth is the time its XP saves at its level's usual XP a minute, plus
    `gold_worth` times its gold in farming time (`GOLD_WORTH`: Gold 1, Balanced 0.5). Kept when worth is more than its
    minutes, the level's XP still covered.
  * `routetime.mount_hours`: hours to 60 plus the farming the mounts still need (`MOUNT_TARGETS`, by
    `gold_by_level`). Gold and Balanced kept the variant with the least of that (removed 2026-12-08, unused since the
    paths collapsed). `hours(finish=True)` adds the rest at grinding pace when a route ends short of 60.
  * `after_sixty`: quests of `AFTER_LEVEL`+ left, paying `AFTER_SHARE` of the best farm's gold a minute, planned by
    their gold.
  * In game: GuideFarm.lua's `ns.FarmDue` (the last `FARM_WINDOW` levels before 40, and at 60: your money plus the route's
    quest gold still to come before the level, against `ns.MountTargets`; the farm is `ns.FarmFor(level)`). The guide
    stays on at 60 for Gold and Balanced. `settings.goal60` is the 60 target (1,000g).
  * Gathering and skinning in the farm stop (2026-11-24, the owner: "add gathering to the farm stops"):
    `gathering_ref.node_gph` (ores by the advisor's yields, herbs at `HERB_YIELD` a node, `NODES_PER_HOUR`) as
    `ns.qdb.nodeGph`; each zone's usual level as `ns.qdb.zoneLevel`; beasts' leather by level (`mobfarm.LEATHER`,
    `SKIN_YIELD`) as the farms' skinning field. `ns.FarmFor` picks the best you can do (`ns.MyProfessions`).
  * The goal character's gathering (2026-11-24, the owner: "yes do both"): `addon.goal_gathering` (its Mining,
    Herbalism, Skinning from DataStore's professions) goes to `questdb.build(gather=)` as `db["gather"]`;
    `journey.farm_rate` then takes the best of mob farms (with skinning), and nodes it can gather by then (skill
    `GATHER_PACE` a level) in a zone of about that level. The node values and zone levels are worked out before the
    route now. The route cache's key has them. Settings > Gold at 60 and `/gf goal60` set `settings.goal60`.
  * Measured (Orc, to both mounts): Balanced 108.8 h leveling + 119 h farming; Gold 112.3 + 119; Completionist
    131.5 + 123. Quests pay 15–18g by 40 on every path, so the mounts are mostly farming. Farms run 2g/h at 30,
    ~6g/h at 35–40 (Desolace's elementals), ~12g/h at 50; Small Thorium ~14g/h, most herbs under 2g/h on Forever's
    prices.
* **Fast** (2026-11-24, the owner: "make fast actually faster than gold"): `select` takes a `margin`. Fast is
  built from its selection at `FAST_MARGINS` (a level's XP covered 1.0, 1.2, 1.4 times) and gold's selection, each with
  `FAST_VARIANTS` trims, and the quickest kept. So it's never slower than gold. Orc: 106.8 h against gold's 110.5 h
  (margin 1.0 with the 0.7 trim won); Human 107.5 against 108.6.
* **Two routes and Mount money** (2026-11-25, the owner: "collapse the paths as you described"). Chosen from one set
  of ways, Fast, Balanced and Gold all picked the same route: quest gold differs by only a few gold between ways (about
  20g by 40, 100g by 60 on any), so the quickest route is within a few gold of the richest. Now:
  * `journey.build` makes `"levelling"` (Fast's choice: the XP selection at `LEVELLING_MARGINS` and the gold
    selection, each with `LEVELLING_TRIMS`, the early hold under `SPLIT_LEVEL`, with and without `level_tail`, the
    quickest kept), `"all"`, and `"money"`: `after_sixty` once, from where the leveling route ends.
  * `guide.build_steps` writes them per faction as `"H"`, `"H.all"` and `"H.money"` (`ROUTE_KEYS`; the money steps have
    no class legs).
  * In game: `ns.GuidePath()` is `"levelling"` or `"all"` (Settings > Route, `/gf path`), and `ns.MountMoney()` is the
    toggle (Settings > Mount money, `/gf money on|off`), both per character (`GoldfangDB.guidePath`, `guideMoney`).
    With Mount money on, GuideRoute.lua's `parse` adds `"H.money"` after the leveling route (not after the
    completionist's, which has those quests), `ns.FarmDue(level, money)` adds the farm stops, and the guide stays on
    at 60.
  * The first login asks "Leveling or Completionist?", "Help with mount money?", then the dungeon and group
    questions (`ns.GuideFirstAsk`). Saved paths from before are moved once (`guidePathV = 2`): fast to Leveling with
    Mount money off, gold and balanced to Leveling with it on, all stays Completionist with Mount money unanswered.
    A character set up before is asked only the Mount money question, and only if it has never been answered.
* **Gathered items** (`guide._drop_rate`): an item that's also picked up from objects counts as gathered unless it drops
  `GATHER_OVER` (10%) of the time or more. `kill_xp` is held to `MAX_QUEST_MIN` of kills.
* **An escort's giver**: when you take a timed or escort quest, what the same giver offers is taken before you set
  off (`actions`).
* **Spare quests** (2026-11-24): `select` also returns solo quests (not dungeon or group ones) worth `SPARE_MARGIN`
  times the XP of the kept dungeon and group quests, level by level. A level that has none to spare passes the
  shortfall on to the next. `fit_spares` slots each one into a visit the route already makes on its map: taken, done
  and handed in there, at the places that add least walking, after anything it needs first. One that adds more than
  `SPARE_WALK` is left out. The route's own steps keep their order, so a grouped player's route is unchanged.
  `steps_of` writes `s<quest>` before a spare's first step.
  * In game, `GuideSteps` goes down the route keeping what's owed. Each dungeon or group quest you've left out (and not
    done) adds its XP. Each spare after it is turned on while anything's owed, unless it's `SPARE_UNDER` levels or more
    under you, and takes its XP off. If nothing is left out, only spares you've done or have in your log count.
  * Measured with `work/routes/xp_solo.py` and the bench's `goldfang_walk(..., solo=True)`, which applies the game's
    rule: solo players reach 104–110% of 60's XP, grouped players 101–103%. Grouped Orc and Human gold are unchanged
    at 88 h and 89 h.

The old builder (`leg_map_steps`, `refine_legs`, `legs_by_level`) is no longer used by `build_steps`. It stays for its
tests until it's removed (`_starter_bands`, untested, went 2026-12-08).

On the owner's PC only (in `tools/make_public_repo.py` PRIVATE):
* `tools/route_bench.py <race> <path> [new]` measures the route against an installed guide's: walk per quest, visits,
  returns to a camp, and time to 60 (walk, quest minutes, trips).
* `tools/route_plot.py <race> <map> [path] [out] [new]` draws a zone's walk beside the guide's.

### Route audit

```bash
python -m wowgold.routeaudit        # both factions; or H / A
```

Builds the leveling guide from the installed quest data and checks each faction's route leg by leg
(`wowgold/routeaudit.py`, 2026-11-23): quests whose giver you walk past while doing objectives at the same spot but
take later ("passed"), hand-ins out of a leg's area before the rest of it ("away"), trips back to a camp for a quest
that was there to take the time before ("revisit"), and quests you could take at a camp the route uses that are in no
step ("left out"; dungeon, raid, class and profession quests are out by design). Legs one after another on the same
map are judged as one stretch, as the build runs them (`leg_map_steps(state=)`: hand-ins carried, the walk from where
the last leg ended). It prints the totals and the worst
legs with examples. Your level along the way is the build's own estimate: the XP of quests handed in and of the kills
their objectives take (`guide.kill_xp`). `tests/test_route_fixes.py` checks it on a small Valley of Trials.

## Battle.net API facts (verified 2026-11-11)

* Namespace `dynamic-forever-us`. Rulesets: 1 PvP, 2 Normal, 3 RP, 15 RP-PvP. All four list the same 15 houses.
* `GET /data/wow/ruleset/2/auctions/` (trailing slash required) lists the houses.
* **Your AH is house 114**: `/data/wow/ruleset/2/auctions/114` and `/data/wow/ruleset/2/auctions/114/commodities`.
* Item metadata: `/data/wow/item/{id}` in `static-forever-us`. About 44% of AH item IDs return 404 there.
