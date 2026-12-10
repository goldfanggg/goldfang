# The bigger fun features: design (2026-12-09)

The owner: "something bigger", then "all of these sound good, also thought about ranks on goldfang.gg for the
leaderboard like league of legends or something". Four features, one design, because they share what counts, how
cheating is stopped and what the game shows. Nothing here is built yet. The owner's choices (2026-12-09): WoW-metal tiers, three-month seasons, ranked on gold an
hour out in the world, rank and title shown to party members with Goldfang (a setting turns it off).

## 1. Ranked seasons on goldfang.gg (the owner's idea)

**How it plays.** Each day you play 30+ minutes on a character is a *match*. Your day's gold an hour out in the world
(coin and loot at what it sells for: what "How you compare" already measures) is set against the Goldfang players in
your level band and ruleset that day. Above the band's middle is a win, below a loss, and how far above or below sets
how many points: **+12 to +30 Fang Points** a win, **-10 to -25** a loss. 100 points moves you up a division.

**Tiers** (the owner chose WoW's metals, 2026-12-09):

| Tier | Divisions | Who's there (aimed at) |
|---|---|---|
| Copper | IV-I | where everyone starts their placement |
| Bronze | IV-I | |
| Iron | IV-I | |
| Silver | IV-I | about the middle |
| Gold | IV-I | top ~30% |
| Mithril | IV-I | top ~12% |
| Thorium | IV-I | top ~4% |
| Arcanite | IV-I | top ~1% |
| **Goldfang** | none, a ranked list | the top 25 of each region |

**Placement:** your first 5 matches of a season place you (bigger point swings), from your last season's rank, one
tier down. **Seasons:** three months (the owner's choice), ending with a season badge on your character in game and on goldfang.gg
("Season 1: Mithril II"), and a trophy for your best tier.

**Fair by level.** A match is only against your level band, so a level 20 can climb as fast as a 60: the ranks measure
how well you play for your level, not how long you've played. That also keeps the ladder open to new players.

**Cheating.** Matches come from the companion's shared play, so the server's existing rules apply: established
installs only, the plausibility caps (BAND_CAP), the trust weighting (days shared x agreement), at most one ranked
character per install a band. Mail, trade and AH money never count (field money and loot only). A day over the caps
is no match rather than a win. Points also decay after 14 days without a match, a division at most.

**What's built:**
- Server (`server/app.py`): matches from the daily history rows it already keeps, a `ranked` table (season, character,
  tier, division, points, placement left), `GET /v1/ranked?region=us` and the character's own rank in its plan data.
- goldfang.gg `leaderboard.html`: a Ranked tab: the Goldfang list, the tier spread (how many in each), your rank (via
  the dashboard login), filters by band and ruleset, past seasons.
- In game: your rank's emblem and points on Details > Trophies (and the Today card), "+18 Fang Points" after a match
  lands, a card on promotion. Needs the companion (it already does for the leaderboards).

## 2. Merchant career (in game, no server)

A lifetime rank for your account from everything you've earned out in the world and on the AH, never reset:
Peddler, Hawker, Trader, Merchant, Broker, Magnate, Trade Prince (each about 2.5x the last: Trade Prince at ~25,000g).
A bar to the next one on Details > Trophies, a card when you go up. (The owner: yes, shown to other Goldfang players
in your party, on your tooltip: "Goldfang: Broker, Mithril II". Off for anyone who turns sharing with the party off.)

## 3. The Hoard: a treasure collection (in game, data from the game files)

A book of things worth finding: world-drop blues and epics, rare recipes, valuable greys, rare reagents, grouped into
sets (each zone's treasures, "Recipes of Kalimdor", "Fortune in grey"). Looting one collects it (account-wide), with a
card the first time. Rarity comes from the game data's drop chances (good with no shared data), refined by how many
Goldfang players have found it once sharing has enough. Completing a set is a trophy. goldfang.gg gets a
"first finds" list (opt-in names, as the leaderboards). The pipeline builds the item lists, as it does the quest data.

## 4. Guild goals (in game, guild channel)

A weekly goal for your guild picked from what its Goldfang players do ("Earn 300g out in the world", "Gather 600
herbs", "Sell 100 auctions"), progress shared over the game's guild addon messages (as the party race does), a bar on
Details > Today, and the guild called in chat when it's done. A guild officer can pick the goal instead. Needs two or
more members with Goldfang, which is the point: it spreads by guild. Later: a guild board on goldfang.gg.

## Order

1. **Ranked seasons**: the owner's idea and the biggest draw (server, site and game; about three releases).
2. **Merchant career**: small, and its title goes beside the rank.
3. **The Hoard**: game data first, shared rarity later.
4. **Guild goals.**

Each ships to Early first, as everything does; the first ranked season starts once a few weeks of matches show the
points behave (a "preseason" with no badges until then).
