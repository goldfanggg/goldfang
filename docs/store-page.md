# Goldfang: the store page (CurseForge and Wago)

Live on both stores. Updated 2026-12-13: the companion section second, with its download link (the owner: "make this a more focused piece").

| Field | Value |
|---|---|
| Name | Goldfang – Gold Planner & Leveling Guide (both stores, 2026-12-13; CurseForge's its rule: no category or game name in the title, so not "for WoW Forever") |
| Summary | Got an hour? Goldfang plans the most gold for the time you have, then shows whether its advice paid, with mount money and an optional leveling guide in the same download. (both stores, 2026-12-13; CurseForge asks for one line) |
| Main category | Auction & Economy |
| Other categories | Quests & Leveling, Professions, Map & Minimap |
| Game version | WoW Forever (Interface 16001) |
| License | GPLv3 |
| Logo | `dist/store-images/logo-400x400.png` (from docs/goldfang-icon.png) |
| Screenshots | `dist/store-images/screenshot-0*.png` (1280x720, from the website's shots) |
| Links | Website https://goldfang.gg, Discord https://discord.gg/FWYU4E5hZf, source https://github.com/goldfanggg/goldfang (once public) |
| Description | docs/store-description.html (CurseForge: the editor's source view); docs/store-description.md (Wago's Markdown editor: click in it, Ctrl+A, then type or paste; made by `python tools/store_md.py docs/store-description.html docs/store-description.md`) |
| File | `dist/Goldfang-<version>.zip` (`python -m wowgold.release`): the `Goldfang` and `Goldfang_Guide` folders |

The companion isn't uploaded to the addon stores: it's a Windows program, so it goes on the website's Download page.
The description says where to get it.

---

**Goldfang** is a gold planner for World of Warcraft Forever. It shows you the best way to make gold with the time you
have, puts your next steps on screen, and keeps track of what actually paid.

**Get the most from Goldfang: the companion app**
Goldfang works on its own with your region's auction prices from when it was released. The Goldfang companion, a
small app for Windows, turns it into a planner:
- Your auction house's prices arrive after each play session, with no account or API keys needed, so tooltips, posting and flips are fresh when you log in.
- Your plan is built from your own play: the best gold an hour for your level, your mount money, a crafting plan at today's prices, and a weekly review of what actually paid.
- Flips and market moves (what's rising, what's falling, what to sell before raids) are found for you in the price data.
- It keeps Goldfang up to date by itself, and opens your dashboard on goldfang.gg with your gold and leveling over time.

**Download the companion: https://goldfang.gg/download.html**
Run the installer and choose your World of Warcraft folder if it asks. The companion then runs quietly in the tray and
updates itself. Sharing your play data is off unless you turn it on.

**Your gold, on screen**
- The guide box keeps your mount money on screen as you play: your gold, the items you'd sell, and what the route still pays on the way. With the leveling guide off, the box is your next gold steps instead.
- Details > Today: what this session has earned and the next quick win.
- Loot that sells well gets a chat line, so it doesn't end up at a vendor by mistake.
- Item tooltips show what an item sells for, how fast, and its last 7 days' low and high.

**The Gold page**
- **Got an hour?** plans a session that fits your time: post what's in your bags, work your flips, make your crafts,
  then the best farm or gathering for your level.
- **Mount money**: what you have, what you're short, and where to farm the rest. Paladins and Warlocks save for their
  class mount quest's gold and materials instead.
- **Farms for your class** at 60, with what players report and your own rate once you've run one. Rogues get a
  Blackrock Depths pickpocket lap from level 58.
- **Dungeon entries**: how many of the hour's five you've used, and when the next is free.
- **Gathering that pays** in the levels ahead, **when to sell**, **what's cheap now**, and **Did it pay?**
- **How you compare**: your gold an hour against other Goldfang players at your level.

**Professions**
- A skill-up plan for every crafting profession, and for Cooking and First Aid: what to make next, what it costs, and
  when to train.
- It uses what you already hold first (your bags, your bank, your other characters), and says what to sell when the
  climb doesn't need it.
- A small panel beside your profession window says what to craft next. Expert ranks that come from a book name the
  vendor who sells it.

**At the auction house, mailbox and vendors**
- Post, Cancel, Buy, Flip and Snipe tabs, and Scan prices. It won't post under your floor price, holds an item back a day when its price has dipped and usually bounces back, and posts no more than sells in an auction's time.
- Undercut alerts when someone lists under you.
- Mail: take all gold or everything, and send your other characters what they need. Vendors: sell junk, buy materials.
- Recipe tooltips say whether crafting pays, or whether to sell the mats instead.

**For fun**
- 22 trophies: gold milestones, your mount money, sales and flips, leveling and professions, and a week-long bounty streak.
- Personal bests: your biggest sale, jackpot, session and gold an hour, with a cheer when you beat one.
- A merchant career for your account, from Peddler to Trade Prince, and your title and ranked tier on your tooltip for party members with Goldfang.
- A jackpot (coin shower and all) when you loot something valuable.
- A daily bounty picked to fit you (post, sell, gather or earn), with a streak.
- A gold race with your party, the winner called in chat.
- A line each level: how long it took, what it paid and how often you died.
- Your week in one line to share: gold earned, sales, trophies and how you rank at your level.
- Opt-in leaderboards on goldfang.gg, under a name you pick.

**The leveling guide is optional**
Goldfang Guide comes in the same download: step by step along a route built from Forever's quests, picking up from
your quest log wherever you are. Town visits come in order, escorts and timed quests come first once they've started,
and a mob you have to summon says how. Dungeon, event and reputation guides too. Untick it in the AddOns list to keep
your usual guide; the gold side works the same.

**Privacy**
The addon makes no internet connections. Sharing from the companion is off unless you turn it on, and you choose what
to share. Exactly what's sent: https://goldfang.gg/privacy.html

Works on English, German, French, Spanish, Russian and Brazilian Portuguese game clients (the guide's steps and first screens translated; the rest in English). GPLv3. Not
affiliated with Blizzard Entertainment.

Help: in game, **Details > Settings > Help > Check everything works**. Questions and bugs: the Goldfang Discord,
https://discord.gg/FWYU4E5hZf
