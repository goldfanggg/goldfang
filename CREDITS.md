# Goldfang credits

Goldfang is free software under the GNU General Public License v3 (see `LICENSE`). It's free to download and use, as
Blizzard's UI Add-On Development Policy asks of every addon. The code is visible and not obfuscated.

## Data sources

| Source | What Goldfang uses | License |
|---|---|---|
| **Questie / QuestieDB** (Questie team and contributors) | Forever quests, NPCs, objects, items, spawn points, drop sources, zones, area-to-map ids, dungeon entrances, which items exist on Forever; Questie's list of quests not in the game | GPLv3 |
| **cmangos classic-db** (CMaNGOS project) | Classic 1.12 drop rates, quest gold and XP, class trainer costs, vendor stock (shown as Classic estimates); creature positions, guards' and escorts' walking routes and the lifts (for the walking map) | GPLv3; its COPYRIGHT.md (non-commercial use of Blizzard's game content) ships with the dump in the companion |
| **SkillUpForever** (cjber) | recipes, skill thresholds, trainer fees, vendor prices, limited-stock vendors; a copy of its data tables ships with the companion (`data/skillup`) for players who don't have it installed, and the addon carries the recipes, skill thresholds, fees and vendor prices from it in a packed form (`CraftData.lua`) to plan a profession without the companion | GPL-3.0-or-later |
| **WoW Forever's own game files** (Blizzard Entertainment), read on the developer's PC | terrain heights and water, made into a map of where you can walk (50-yard squares); which items start which quests; quests' gold, XP, rewards and how many they ask for | Facts derived from the game; none of its files ship |
| **Blizzard Battle.net API** | auction house snapshots and item data. Releases and goldfang.gg carry region prices worked out from them, and nothing is kept past 30 days | Blizzard Developer API Terms of Use |

Goldfang is not affiliated with Questie, CMaNGOS, TSM, Zygor, RestedXP or Blizzard Entertainment. The Questie name and
logo belong to the Questie team and aren't used here.

## Optional, read on your own PC only

If you have them installed, Goldfang reads (never ships) data from: TradeSkillMaster and its AppHelper (region prices,
posting rules, accounting), Auctionator, Syndicator, DataStore (inventories, gold, played time), Zygor Guides and
RestedXP (section names and optional class-spell marks, shown as "your guide"). Goldfang works without all of them.

World of Warcraft and Blizzard Entertainment are trademarks or registered trademarks of Blizzard Entertainment, Inc.
