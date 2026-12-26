# Goldfang privacy

What Goldfang records, what stays on your PC, and what's sent if you choose to share.

> **In short.** The addon never goes online. The companion shares nothing unless you turn sharing on, and then only
> the kinds you pick, anonymous and combined with other players'. Character names, account names, chat, friends and
> how much gold you have are never sent. A report you write leaves your PC only if you tick **Send this**.

## The addon

Goldfang makes **no network connections** (an addon can't). Everything it records stays in your own
`WTF\Account\...\SavedVariables\Goldfang.lua`: your sessions, quests turned in, loot, auction results, purchases,
AH prices you saw, and its own error messages. Delete that file to start over.

**Learning from your play** (Details > Settings > Leveling guide > Learn from your play, on): to point you the right way, Goldfang notes which
~25-yard squares of each map you walk between (counts only, no times or order), where you walk out of caves and
buildings, where you loot mobs, where NPCs and objects stand when you talk to them (and whether that was indoors),
how long your quests take, and
which guide steps you skip or stall on. It's kept in the same file and used by Goldfang on your PC.

**Vendors**: when you open a vendor, Goldfang notes what it sells, its prices and how many it had of limited stock. The
companion uses it for vendor flips and prices. It stays on your PC.

**Speed**: Goldfang times its own work and notes any moment it took over 5 ms (what it was, how long, and the zone, your level, whether you were in a fight, the guide step's kind and how many quests and quest items you had then); Details > Settings > Help > Speed lists them. At logout it also keeps a small picture of each character's quest log, bags, settings and spot, so Goldfang's speed check can play it. Both stay in the same file on your PC. The companion shows the slow moments, and sends them with error reports when you share those (below); the picture is never sent.

**Party sync**: in a party, Goldfang tells your party members' Goldfang your leveling guide step, your level and the
quest IDs in your log (done or not), over the game's own addon messages, so each of you sees where the other is. Only
your party gets it, nothing is stored, and nothing leaves the game. Details > Settings > Quests and party > Party sync turns it off,
for what you send and what you take in.

**Gold race in a party**: in a party, Goldfang tells your party members' Goldfang how much gold you've earned this
session and how long the session has run, over the game's own addon messages, so the guide box can show who's ahead.
Only your party gets it, nothing is stored, and nothing leaves the game. It's on unless you turn it off: Details >
Settings > Fun and friends > Gold race in a party.

**Your title to the party**: in a party, Goldfang tells your party members' Goldfang your merchant career title and,
if you play ranked, your tier (for example "Broker, Mithril II"), shown on your tooltip to them. Only your party gets
it, nothing is stored, and nothing leaves the game. Details > Settings > Fun and friends > Show my title to the party.

**Guild goals**: in a guild, Goldfang tells your guild members' Goldfang your part of this week's guild goal (one
number: gold earned out in the world, times gathered, or auctions sold this week). Only your guild gets it, it's kept
only while the game is running, and nothing leaves the game. Details > Settings > Fun and friends > Guild goals.

With Learn from your play on as well, Party sync also sends your party members' Goldfang, only within your party, the
walking routes you've learned on the map you're on (squares about 25 yards across, and how often you walked between
them) and the ways out of caves and buildings you've used there. No names, positions over time, or anything else.
Routes your party sends you are kept on your PC without their names, capped, and never sent on. Your quest times and
stalls shape the guide built on your PC only; they're never in the published addon package.

## The companion (optional, Windows)

The companion reads your game's saved files on your PC (Goldfang's, and those of a few popular auction, bag and
character addons if you use them) into a database in `%LOCALAPPDATA%\Goldfang`. It never changes those files.

**Prices** (the price feed): each time it updates (after you log out of the game or reload, and every two hours
while the game is closed), the companion downloads auction house prices for your region from the Goldfang
server. They're worked out by Goldfang's author from Blizzard's World of Warcraft API. Your own auction house's prices are
only for Goldfang's users, so the server asks for a token first. Figures for a whole region also come with each version of the
addon, and anyone can see them on goldfang.gg's price page. To get one, the companion sends a random install id
(the one in `share.json`) and nothing else, whether sharing is on or off. The feed is never older than 30 days, and the
companion deletes a copy older than that. The server counts how many installs fetch the feed each day, and how
many of those shared in the last two days. To count each install once, it keeps a scrambled mark of each one that
fetched today, made with a secret key only the server has, and deletes those marks the next day. After that only
the day's two numbers are left.

**Price alerts** (off until you turn them on, on the companion's Alerts page): your PC compares the items you watch and
your auctions with the prices it downloaded. What you watch and sell isn't sent to Goldfang for this. If you add a Discord webhook,
your PC sends each alert straight to that Discord channel: the item, its price, the usual price or your own, how many of your auctions were undercut, and which auction house when you have more than one.
The webhook's address is encrypted for your Windows user, stays on your PC, and is deleted when you click **Remove**.
Goldfang also checks whether World of Warcraft is open, so it can stay quiet while you play.

**Battle.net API** (only if you're a developer who added your own API keys): it downloads your realm's auction
house itself each time it updates, instead of the price feed.
Blizzard's terms allow keeping that data for at most 30 days, so the companion deletes it from its database
after 23 days (its 3 daily backups then never hold any older than 30) and its weekly reports after 30. Your keys
are kept as your own Windows environment variables, never in a file.

## Reports you write (only the ones you send)

**Report a bug or an idea** (Details > Settings > Help, **Report** at the top of the Details window, or `/gf bug`) is
a box for a bug, a route oddity or an idea. Goldfang adds what's
needed to look into it and shows you all of it before you save: the version, the zone and where on its map, your level,
class, race and faction, your guide steps, `/gf check`'s problems and Goldfang's recent errors. Never a character name:
the companion takes your characters' names and any folder paths out of everything in it, your own words included.

The report is kept in your saved files. It leaves your PC only if you tick **Send this with the Goldfang companion**
(on by default when the companion is there, whatever your share settings): the companion sends it once to the Goldfang
server, which keeps it for the Goldfang team for a year and posts it to the team's channel on the Goldfang Discord.
Reports are never published. Without the companion, nothing is sent: you get the text to paste in the Discord yourself.

**Report a problem in the companion** (its Help page, or **Report this** beside a problem it shows) works the same way:
the box for your words, then **See what's sent** shows every line before you click **Send**. It adds the companion's
version, your Windows version, what its window says, and the newest lines of its own logs (`work\pipeline.log` and
`work\crash.log`), with your characters' and game accounts' names, folder paths, your Windows user name and any e-mail
address taken out. It's sent only when you click **Send**, whatever your share settings, and kept as a report written
in game is. If it can't be sent, you get the text to post on the Discord yourself.

## Sharing (off unless you turn it on)

With "Share my game data" on, the companion sends what's new to the Goldfang shared database each time it updates. **What to
share** (in the companion's setup, or Companion window > Sharing) has a setting for each kind, so you can share some and not others:
your leveling data but not how you make gold, for example. Each is on until you turn it off, and nothing is sent with
"Share my game data" off. A kind you turn on later starts from then: nothing it recorded while it was off is sent. The
exceptions are kill pace and what Goldfang learned from your play. Those are totals without dates, so they also hold
what was recorded before. When you turn on "Share my game data" itself, the first upload also holds what Goldfang
recorded before that.
Every upload, whatever's ticked, also says which region it's from (US or EU), your auction house's id and your faction
(Horde or Alliance), so its numbers are put with the right players'.

| Setting | What it sends |
|---|---|
| Auction prices you scan | AH prices you scanned (hour, item, cheapest price, quantity) and your auction house's id |
| How your auctions sold | how your auctions ended (day, item, price to 3 figures, sold / expired / canceled) |
| Leveling | quests: id, gold, XP, your level band (5 levels); time out in the world per zone and level band, gold and XP (and how much of it was rested XP, your group's size and, in dungeons, how many of the group were inside); kill pace: per class and level band, how many kills and the typical seconds from one to the next; what Goldfang learned from your play: squares walked between (counts, no times or order), ways out of caves, where mobs were looted and NPCs stood (to half a percent of the map), quest minutes, skips and stalls |
| Drops and gathering | mobs you looted: corpses and what dropped; gathering: zone, item, count; how you compare: for each character, its level band and the last 7 days' gold earned out in the world and hours |
| Error reports and slow moments | Goldfang's own error messages, with names and folder paths removed; Goldfang's slow moments: the version, what was slow, the worst time and how many times, and at the worst only your level band (5 levels), the zone, whether you were in a fight, the guide step's kind, and how many quests and quest items you had. No times, and any of your characters' names taken out. Kept for the Goldfang team, never published |

What Goldfang learned from your play goes as a whole set, and only when it has changed since the last upload (after
you've played). The server keeps only your latest set. Of it, only quest minutes are published: the typical time a quest
takes, once at least 3 players have done it. The walked squares, ways out and places are kept but not published until
Goldfang has a use for everyone's; if that changes, this page will say so first.

### How you compare

Goldfang can show how an hour out in the world pays for you next to other players at your level. For that, Drops and
gathering also sends, for each character with half an hour or more out in the world in the last 7 days: its level band
(5 levels), the gold it earned out in the world in those 7 days, and the hours. Nothing else: no name, zone or times.
Gold from trades, mail, the auction house and the bank isn't counted. The server keeps only your latest figures and
publishes, for each level band (1-29, 30-49, 50-60), the spread of everyone's gold per hour, once at least 5 players
are in it. Never one player's figure.

Never sent, whatever you turn on: character names, account names, Battle.net ids, anything from the Battle.net API,
your gold, bags or bank, chat, friends or guild, and exact times (hours or days only).

Times are sent to the hour (scans, the upload itself) or the day (sales). Each install has a random id (no link to you)
so its uploads can be combined; the server keeps the address it came from only as a keyed hash (meaningless without
the server's own secret), to limit new ids and reports, and deletes it once it's a day old (the check runs hourly).
Each upload also carries a random number of its own. If the server's answer gets lost, the companion keeps that upload
on your PC and sends the same one again at its next updates, and the number lets the server count it once. After 7 days
it tries once more and then deletes the upload (after 28 days, without trying). If you turn a kind of sharing off, or all of it, the companion takes that
out of the kept upload the next time it updates. The server deletes those numbers after 30 days. Ids made from the same network on
the same day are noted as one group (a random label, with no address in it), so one person's several installs count
once in the combined numbers.
How much an install's numbers count grows with the days it has shared on, and with how well its quest gold and
auction prices agree with everyone else's. Numbers that look made up count for nothing, and the server's owner can
leave an install out entirely. This is worked out from what's already shared; nothing more is collected for it.
It only talks over an encrypted connection (https).

The server publishes only combined numbers that **at least 3 players sent**, never one player's data, and never install
ids. A price or a quest's gold far from what the others sent is left out, so of three players, two who agree can be
enough. Auction prices are published **per auction house**
(the median cheapest price several players saw there), because prices differ between auction houses: that tells
people what a realm's prices are, not who scanned them. The server keeps scans 30 days and its upload logs, error reports and slow moments
about 90 days. The published data is free to reuse under **CC BY 4.0** (credit: Goldfang contributors).

What a PC shared is kept only while the PC is in use. Once the server hasn't heard from a PC's companion in a year, it
deletes everything that PC shared and the leaderboard name it used, and then its account if no PC is left in it. To
know that, it notes when it last heard from each PC: at each upload and leaderboard update, and otherwise at most once a
day, whether sharing is on or off (getting prices counts). If a leaderboard name is in use on another PC in the same
account, it stays with that PC. If
the server's owner left a PC out of everything shared, its random id and the reason are kept, so it stays left out.
The server's admin page keeps a log of what the owner did there (approving names, leaving a PC out), with the PC ids it
acted on, for a year. When a PC or a name is deleted, the log keeps what was done but not to
which one, except for a PC that was left out.

The server's database is backed up every night, and each backup is deleted after a week. So anything this page says is
deleted can still be in a backup for up to 8 days after that. Backups are only for repairing the server.

Sharing can also be chosen in game, in the welcome window or What's new: the answer is kept in Goldfang's saved file
and the companion applies it on its next update. Whichever choice is newest, in game or in the companion, is the one
that counts. Nothing is ticked for you.

You can see exactly what would be sent first: **See what would be sent** under Companion window > Sharing. Turn sharing, or any one kind of it, off there any time. To have what you sent removed from the server, ask on the Goldfang
Discord (https://discord.gg/FWYU4E5hZf) or GitHub with your install id (in `%LOCALAPPDATA%\Goldfang\data\share.json`).
Send the id in a private message, and turn sharing off first, or your companion shares again. The team
then deletes everything the server holds for that PC, or for every PC in your account if you ask for that, and the
reports you sent from the team's Discord channel. Three things stay: combined numbers already published, which don't name
you; a leaderboard name another PC in your account still uses; and, if the server's owner left that PC out of everything
shared, its id and the reason.

## Leaderboards (off unless you turn them on)

The leaderboards on goldfang.gg are weekly and opt-in, one character at a time: you turn a character on in game and
pick the name it shows as. It doesn't have to be the character's name. It's separate from sharing: the companion sends
it whether "Share my game data" is on or off, and only for the characters you turned on. Without the companion,
nothing is sent.

For each character you turned on, the companion sends with each update: the name you picked, the character's
level and region, the gold it earned out in the world in the last 7 days (quests and loot; never trades, mail, the
auction house or the bank) and the hours, and its daily bounty streak. For ranked seasons it also sends the same two
figures (gold earned out in the world and hours) for each of today and the 7 days before, with the level played that
day. With it goes an id made from your install id and the character, so the server can update the same row; it holds
no character name, realm or account.

What shows publicly: the name, the level and the number on each board. Every name is reviewed by the Goldfang team
before it shows; until then, and if it's turned down, the row shows as "A player". Names that look like links or
adverts aren't taken at all. Figures that look impossible are left off the boards. Turn a character off in game and
the companion removes it at its next update. A row that isn't updated for 8 days drops off the boards, and the server
deletes it after 30.

Ranked seasons use the same opt-in. Each day a character plays half an hour or more out in the world is a match against
the other ranked characters in its level band that day; what shows publicly is the name, the level, the rank (tier,
division and points) and how many matches it has won. The daily figures themselves are never published. The server
keeps them 30 days, and each match's result a year (your rank's history). Turning a character off deletes its days.

## Your dashboard (only when you open it)

Your dashboard on goldfang.gg shows what your companion shares (see Sharing, above), beside everyone's figures: your gold
and XP an hour, your kill pace, your quest times, your kills, loot and gathering, your auctions, your characters on the
leaderboard if you put them on it, the reports you've sent, and a map of where you've walked (the walked routes Learning
shares). It reads what the server already holds for your install, with one addition: to show your numbers over time,
the server keeps a row a day of your install's totals (quests done and their XP, kills, hours and gold out in the world,
the last 7 days' gold and hours, and your highest level band). Only your own dashboard reads it, it's never published,
and each day's row is deleted after a year.

Logging in takes no password and no e-mail. **My dashboard** in the companion asks the server for a one-time login with
your install's token and opens the page with it, or shows a short code to type on a phone. A code works once, within 10
minutes. The page swaps it for a session that keeps you logged in on that browser for 30 days; the session is kept in
that browser only, and **Log out** ends it. The server keeps only a hash of each code and session (never the code or
session itself), which install it's for, and when it ends; codes and sessions are deleted once they're out of date.
To stop guessing, the server counts wrong codes from an address for an hour, by the same keyed hash of the address as
sharing uses, and then forgets it.

The page itself loads nothing from anyone else: the names of quests, items and mobs, and the zone maps (drawn from
Goldfang's own walking map), come from goldfang.gg.

## A new PC: Battle.net sign-in and move codes (only if you use them)

Your dashboard and stats belong to an account on Goldfang's server, made of your installs. Two optional ways bring a new
PC's install into the same account, so you keep them.

**Sign in with Battle.net** (the companion's Account page, or the dashboard's login) uses Blizzard's own sign-in page:
Goldfang never sees your Battle.net e-mail or password. Blizzard tells Goldfang's server your Battle.net account's number
and BattleTag. The server keeps only a keyed hash of the number (so the number can't be read back from a copy of the
database) and which Goldfang account it signs in to. Your BattleTag isn't kept. The sign-in asks Blizzard for nothing
else, and the access token Blizzard gives for it is used once and thrown away. When you sign in from the companion, your
browser comes back to the companion on your own PC (an address only your PC can reach), and the companion finishes the
sign-in itself, so a sign-in link someone sends you can't sign your Battle.net account in to their Goldfang. A small
cookie also marks the browser that started a sign-in, for up to 10 minutes.

**A move code** is made by the companion on your old PC, or by your dashboard within 10 minutes of logging in, and typed
once into the companion on the new PC within 30 minutes. The server keeps only a hash of it until it's used or runs out.
Wrong codes count against the same hourly limit as wrong login codes.

When a PC joins your account either way, the server notes which PC joined, when and how, for 90 days, so your dashboard
and every companion in the account, that PC's own included, can tell you for 30 days. If it wasn't you, remove that PC on
your dashboard. If your own PC was put in an account you don't know, get a new key first, then remove your PC there. The server
also keeps when a Battle.net account was linked to yours and on which of your PCs, for as long as it's linked, so it can
tell you about that too. Removing a PC also unlinks a Battle.net account it linked in the last 30 days.

If you think someone copied your PC's Goldfang files, **Get a new key** on the companion's Account page gives your PC a new
key. The old key stops working, every browser is logged out of your dashboard, unused move codes stop working, and
Battle.net is unlinked from your account, so sign in with Battle.net again afterward if you use it. Your data and stats
stay. A PC that already joined your account stays in it until you remove it on your dashboard.

## The website

goldfang.gg keeps no log of its visitors. To know how many people download Goldfang, its download buttons first go to
the Goldfang server, which adds one to that file's count for the day and sends your browser on to the file. Only the
day, the file's name and the count are kept for good: nothing about you or your browser. So the same download isn't
counted twice in a day, a keyed hash of your address and the file's name is kept until the day ends (in UTC), then
deleted within a few hours.
