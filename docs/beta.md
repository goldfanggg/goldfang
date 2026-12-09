# Goldfang beta

The open beta (2026-12-03): anyone in the Goldfang Discord can try it. The source stays private until launch; the
downloads are in #beta-download.

## Who we'd like

As mixed as possible: Horde and Alliance, new characters and level 60s, US and EU, players who use other auction or
quest addons and players who don't, with the companion and without it. 5 to 10 regular testers is plenty; more is fine.

## What to install

- **With the companion (Windows):** run `GoldfangCompanionSetup.exe` from #beta-download. It's code-signed; while the
  signature is new Windows may still warn: **More info**, then **Run anyway**. Tick **Get beta builds** in its settings
  to get each new version first. Its setup finds World of Warcraft and installs the addon. Turn
  sharing on in its setup if you're happy to: that's how errors reach us, and it fills in your dashboard.
- **Addon only:** unzip `Goldfang.zip` into `World of Warcraft\_forever_\Interface\AddOns\`. You update it yourself
  from the same link.

The companion keeps itself and the addon up to date. After an update, `/reload` in game.

## What to try (a week of normal play)

1. After logging in: **Details > Settings > Help > Check everything works**. Lines marked `x` or `!` are worth a post
   in #bug-reports.
2. A new character: answer the welcome window's questions.
3. Leveling: follow the guide box and the arrow for an evening, and open the world map to see the route line. Try
   **Details > Class quests** and **Details > Dungeons**.
4. Auction house: **Scan prices**, hover a few items, post something from the Post tab.
5. Mailbox: **Take all gold**. A merchant: sell junk from the vendor panel.
6. With the companion: after a day, **Details > Route** and **Details > Review**, and **My dashboard** in the
   companion's window.

## What to report

- In game: **Details > Settings > Help > Report a bug or an idea**. It sends what went wrong with the game's state
  (never your name), and it lands in our private #bug-inbox.
- In Discord: #beta-feedback for how it felt, #bug-reports for bugs (its pinned post says what helps).
- With sharing on, Goldfang's own errors arrive by themselves: `python -m server.app --errors` lists them on the
  server, most players first.
- So do its slow moments (anything of Goldfang's over 5 ms at a time): `python -m server.app --slow` lists them by
  version and tag, worst first (`--slow 0.29.40` for one version).

## Done when

No new error for 3 days across testers, every tester's **Check everything works** all `+`, and each tester has used
the guide, the auction house and the mailbox at least once.
