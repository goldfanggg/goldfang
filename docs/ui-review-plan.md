# Details pages: review and plan (2026-12-10)

The owner, after the sidebar regroup: "a lot of the options have the exact same layout, and I'm not sure if it's always
the best way to display the data or the objective of what the tab is trying to achieve."

Every page is built from one component, the list row (icon, title, a "·"-joined sub line, a value, a pill), plus an
occasional bar chart. Read from the owner's own data (the dry run, 2026-12-10):

| Page | Rows | What it's for | What it looks like now |
|---|---|---|---|
| Today | 35 | what to do now | your gold, then 25 rows of other characters' errands |
| Plan | 6 | the way to your goal | the same quest list as Quest search's first part |
| Gold | 21 | make gold with the time you have | a hub of six small sections; works |
| Market | 97 | what the AH is doing | raid prep, 30 "Flags" (12 "Newly profitable: +12c each"), region-wide movers |
| Flips | 17 | buys to resell | a list where each row is really a table row |
| Crafting | 7 | what to make | mostly "no plan yet"; its margins live on Review |
| Where gold pays | 1 | your rates and farms | "No goal data yet" on a real install |
| Quest search | 39 | find a quest | rows packed with giver, coordinates, xp and gold in one line |
| Review | 133 | how your week went | 11 sections in one scroll: week, spots, scorecard, gold, selling, ledger, profit, margins, sessions, gathering, /played |
| Characters | 53 | each character's errands | the same errands Today shows, again |
| Trophies | 31 | collect things | 25 trophies as 25 list rows |
| Hoard | 799 items | collect things | 799 list rows |

## What's wrong, in general

1. **One shape for every job.** Summaries, tables, collections and to-do lists all look the same, so nothing stands
   out and every page reads as "a long list".
2. **No page says what it's for, or the one number that matters.** You have to read rows to find the point.
3. **Long pages with no way to jump.** Review is 133 rows; Market 97; the Hoard 799.
4. **The same thing in two places.** Today and Characters show the same errands; Plan and Quest search the same
   quests; crafting margins are on Review and Market, not Crafting.
5. **Sub lines carry tables.** "Buy 2g 00s · map 48.2, 40.1 · 4.5/day | +14g 95s" is four columns squeezed into text.
6. **Empty and stale states.** "No goal data yet" on a real install; a raid-week section after the raids opened.

## The plan: five new shapes, then each page uses the one that fits

New components (UI.lua), each with tests and the speed check:

- **Page header**: one sentence on what the page is for, and 2-4 stat tiles (a big number with a label).
- **Sub-tabs**: a row of tabs under the header, for pages with distinct parts (Review, Market).
- **Table**: aligned columns with a header row, a click to sort; numbers right-aligned.
- **Grid**: icon tiles in rows, earned or found lit, the rest dim; a progress bar per group.
- **Card**: a bordered box for the one thing to do now (Today's next step, Gold's plan).

Then, page by page:

| Page | New shape |
|---|---|
| Today | header tiles (gold now, session, mount money); the next step as a card; this character's errands; other characters as one line each ("Alt: 3 errands") that opens Characters |
| Plan | merged into Today's "toward your goal" part, or becomes the goal's route (zones, levels, gold on the way) and drops the quest list |
| Gold | header tiles (gold an hour now, mount money); "Got an hour?" as a card; the rest stays |
| Market | sub-tabs: Your items (risen, dipped, what you hold), Raid and events, Movers; "Newly profitable" and "Worth learning" move to Crafting; training moves to Characters |
| Flips | a table: item, buy, sell, profit, a day, where |
| Crafting | tiles (rank, next trainer); a margins table (from Review and Market); crafts for each character |
| Where gold pays | your rates as a table, the best spot first; a clear empty state that says what fills it |
| Quest search | the search box, then a table: level, quest, zone, xp, gold, on your route |
| Review | header tiles (this week's gold, best spot, gold an hour); sub-tabs: Week, Selling, Ledger, Sessions, Advice; charts kept |
| Characters | one card per character: level, gold, professions, errands |
| Trophies | header tile for the career with its progress bar; personal bests as tiles; trophies as a grid |
| Hoard | a progress bar per set; each set a grid of item icons, found ones lit, rarity on hover |

## Order

1. The components, used first on Review (the longest page) and Trophies (the clearest grid). Done in 0.29.65
   (tiles, tabs, table, grid, progress; the card comes with Today in step 2).
2. Today and Characters (the duplication), Flips and Quest search (tables). Done in 0.29.66.
3. Market, Crafting, Where gold pays (moving sections between them). Done in 0.29.66.
4. Hoard grid, Plan. Done in 0.29.66 (Plan kept as the brief of Where gold pays, with the goal's tiles first).

Each step is its own build, checked in game before the next.
