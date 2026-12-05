# The release's data

What the companion bundles for players and the build server builds from (`python tools/build_companion.py --ci`):

- `Quests.lua`: the quest data for both factions, from Questie's WoW Forever data (GPLv3), with Goldfang's route order
- `GuideData.lua`: the levelling guide's part of it
- `route.json`: the levelling route the route check played through to 60

Each local build (`python tools/build_companion.py`) remakes them with `python -m wowgold.release` and copies them here,
to be committed with the version. Nothing of anyone's own is in them (the release refuses to finish if a character's
name turns up).
