"""A kill's time by level and class, from the game's own numbers (2026-12-05).

Until now the play-through and the route builder took a kill's whole time (the fight, the rest after it, the loot and
finding the next) from a hand-drawn curve (routetime's KILL_PACE: 25 s at 1-5, 33 at 10-30, then 42, 55 and 62 at 40,
50 and 60), the same for every class, its high end drawn to bring 40-60 under the human benchmarks
(reports/Levelling time to 60 on Forever.md). This builds it from what a fight is made of instead:

    fight     = the mob's health / your damage a second against it
    downtime  = the health you lost eaten back, or the mana you spent drunk back, whichever takes longer (you eat and
                drink at once), at the food and water a vendor sells for your level; a bandage first when it's health
                you're waiting on
    kill      = fight + downtime + LOOT_SECS + routetime.SEARCH_SECS (finding the next)

Game data (GAME below, made by derive() from the cmangos classic-db world database bundled in data/cmangos, patch
1.12: Classic's, not Forever's, which reworked items and mobs but kept the levels, the curve and the classes):
  - the mob at your level: the median health, melee damage a second and armor of the open-world normal mobs of that
    level, each counted as often as it's spawned (creature_template, creature; a spawn its spawn group
    picks, by its share: classicdb.spawn_entries);
  - you: your class's base health and mana (player_classlevelstats) and base stats (player_levelstats, the average of
    the races that can be the class);
  - your gear: the median damage a second of the uncommon (green) weapons of each kind and the median armor of the
    green armor of each type in each of the eight armor slots, at the levels just under yours, and the median primary
    stat points on a green armor piece (item_template; items whose stats roll on drop are left out of that median).
The game's rules on top: 10 health a point of stamina past the first 20 and 15 mana a point of intellect; attack power
by class over 14 a second of extra weapon damage; armor's cut of physical damage A / (A + 400 + 85 * the attacker's
level); 2 armor a point of agility; plate for warriors and paladins and mail for hunters and shamans at 40; a talent
point a level from 10; spells not cut by armor. What isn't in the database (a spell's damage, food, water, bandages)
is the game's as written below, each with where from. What's judgement (a class's tools on top of its auto attack, how
much of a fight the mob is hitting you, which stats its gear has, what talents add, when each bandage comes) is beside
each constant, with the reason.

Natural health and mana regeneration between fights counts since 2026-12-06 (REGEN_HP, REGEN_MP). Checked against the
owner's own play (the companion's loot log, corpse to corpse under 4 min): a Tauren warrior at 15-19 a mean 38 s (median
27), at 20-24 46 s (median 36), walks between camps in it; the model's 30-37 s there sits between the two. Left out, on
purpose: a mage's Evocation, potions, deaths (routetime's death_secs adds those for mobs well over you), other players taking
your mobs, pulling two at once.

Gear from the quests (2026-12-07, the owner's play to 24 against the play-through: kills at 5-14 took ~1.4-1.6 times the
model's, at 15-24 about the model's; a Tauren warrior's loot log, an Undead paladin's, priest's and an Orc warlock's
at 5-9 the same way): the model gave you a green in every slot at your level from level 1, and nothing gives you that
early. What the quests give is in the dump: their gear rewards are white to level 9 (5% green), then green comes in
(30% of them at 10, 65% at 15, all from 20), and a white two-hander at 5 does 2.6 damage a second against a green's
7.1. So GAME["green"] is the share of the quests' gear rewards at your level that's green (their quest level, the
WINDOW under yours), and GAME["white"] the white weapons of each kind you can have (quest rewards, a vendor's; at
level 1 the starting kit's, item level 1-2): your weapon is the green's at that share and the white's for the rest, and
your gear's stats are the green's at that share (a white has none). White armor is within about a fifth of the green's
at 5-20 in the dump, so armor is left the green's. From 20 nothing moves (the share is 0.97+). Melee classes and
hunters move the most (a warrior's kill at 7 23.6 -> 30.7 s, at 12 29.1 -> 34.0); casters, whose damage is spells,
little. Against the owner's play after it (the model at the mobs he fought, routetime.kill_secs_at): a warrior 1.24
times the model at 5-9 (was 1.61), 1.21 at 10-14 (1.40), 1.04-1.08 at 15-24; a paladin 1.01 at 5-9 (1.27). Still off,
left for shared data (use_measured), not fitted: 1-4, now ~0.8 for the warrior and paladin (their starting weapons kill
quicker than the dump's level 1-4 mobs say they should); a priest at 5-9 ~1.45; a warlock ~1.45 at every level (one
character).

Measured pace wins: use_measured(rows) takes the published kill pace (the server's "pace": per class and 5-level band,
the mean seconds from one corpse looted to the next over enough players: wowgold.killpace), and a class and band it
has replaces the model's whole kill time there, once MIN_CHARACTERS characters (the server's rows: installs, each one
at least) are behind it; fewer, and the model stands. Nothing feeds it yet; the hook is for when there's enough shared
data.

Elites and groups (2026-12-06, making the play-through's clock honest from 40 to 60: group quests' elites had been
killed at a normal mob's time and pay, solo): an elite has GAME["elite"]'s times the health and the melee damage of a
normal mob of its level (the dump's elites against its normal mobs, about 2.4x and 5x from 40) and pays ELITE_XP times
the XP; in a group of n each kill's damage, the hits taken and the rest after are the party's, shared n ways, and the XP
is the game's group share (GROUP_BONUS). An elite you'd lose more than your health to in one fight isn't one you kill on
your own (survives). GAME["loot"]: a kill's coin and the vendor value of what it drops, by level (the mount's money);
GAME["loot_ah"] the same with each drop that sells on the auction house at the better of its vendor price and what
posting it nets (2026-12-14: how much sooner riding at 40 comes to a player who posts; use_loot("ah") reads it).
GAME["dungeon"]: each Classic dungeon's hostile spawns, their middle level, the elites' share, their health summed and
their XP weights by level (routetime.dungeon_run: a run's time and XP).

    kill_time(level, cls=None, elite=False, group=1) -> seconds; cls None: the average over the classes (the route
                                   builder's, whose route is the same for every class)
    parts(level, cls)           -> the pieces (fight, downtime, ...) for checking
    survives(level, cls, ...)   -> whether one fight leaves you standing
    loot(level)                 -> copper a kill of a normal mob of your level (use_loot("ah"): its drops posted)
    derive(dump_path, prices)   -> GAME from the dump and the release's price snapshot (python -m wowgold.killtime
                                   prints it)
"""
from __future__ import annotations

import functools
import statistics

LOOT_SECS = 3.0       # judgement: to the corpse and the loot window, autoloot (the corpse is beside you; skinning not counted)
SEARCH_SECS = 10.0    # (routetime's: finding the next one; it's held there and here alike)
KNOTS = (1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60)   # (GAME's levels; between them a straight line)
ELITE_XP = 2.0        # the game's (Classic 1.12): an elite pays twice a normal mob of its level
# the game's group XP (Classic 1.12): a kill's XP times this, shared among the party (by level; equal levels here)
GROUP_BONUS = {1: 1.0, 2: 1.0, 3: 1.166, 4: 1.3, 5: 1.4}

# A vendor's bread and water, the tier you can use at each level (Classic 1.12's item and spell data: Tough Hunk of
# Bread 61 health over 18 s at 1, Freshly Baked Bread 243/21 s at 5, Moist Cornbread 552/24 s at 15, Mulgore Spice Bread
# 874/27 s at 25, Soft Banana Bread 1392/30 s at 35, Homemade Cherry Pie 2148/30 s at 45; Refreshing Spring Water 151
# mana over 18 s, Ice Cold Milk 436/21, Melon Juice 835/24, Sweet Nectar 1344/27, Moonberry Juice 1992/30, Morning Glory
# Dew 2934/30, at the same levels; a mage's conjured water is the same tiers): (level, amount, seconds)
FOOD = ((1, 61, 18), (5, 243, 21), (15, 552, 24), (25, 874, 27), (35, 1392, 30), (45, 2148, 30))
WATER = ((1, 151, 18), (5, 436, 21), (15, 835, 24), (25, 1344, 27), (35, 1992, 30), (45, 2934, 30))

# A caster's damage and mana: the level's nuke, Fireball's ranks as the yardstick (Classic 1.12 spell data, the mean
# of each rank's damage range, its cast time and mana; the rank you'd have trained by the level): (level, damage,
# cast seconds, mana). Other casters' nukes are within a few percent of it rank for rank (Shadow Bolt, Lightning Bolt,
# Wrath, Smite and Mind Blast less); a class's K below says how its whole kit compares.
NUKE = ((1, 18, 1.5, 30), (6, 38, 2.0, 45), (12, 63, 2.5, 65), (18, 100, 3.0, 95), (24, 163, 3.5, 140),
        (30, 226, 3.5, 185), (36, 291, 3.5, 220), (42, 359, 3.5, 260), (48, 442, 3.5, 305), (54, 533, 3.5, 350),
        (60, 638, 3.5, 395))
HEAL_EFF = 1.5        # judgement: a heal gives about 1.5 times the health a mana that a nuke does damage (Classic's heals
                      # are the more mana-efficient: Flash of Light, Healing Wave, Lesser Heal against Fireball rank for rank)
GEAR_ITEMS = 10       # judgement: the pieces carrying stats while levelling: the eight armor slots, a cloak and one of
                      # neck and rings (the others come late or white); GAME's "stat" is the median on one green piece
PLATE_LEVEL = 40      # the game's: warriors and paladins learn plate, hunters and shamans mail, at 40
# Talents: a point a level from 10 (the game's), 51 by 60; judgement: a levelling build's damage talents are worth about
# TALENTS more damage by 60 for every class (Mortal Strike, Impale and the crit talents; Ignite and Fire Power; a hunter's
# pet talents; Shadowform and Shadow Weaving), in a straight line from none at 10
TALENTS = 0.30
# First Aid: an expert keeps it up, and a bandage heals in seconds what bread takes half a minute for; one a minute (the
# game's Recently Bandaged). The bandage for your level (Classic 1.12's: Linen 66 health over 6 s, Heavy Linen 114/7,
# Wool 161/7, Heavy Wool 301/8, Silk 400/8, Heavy Silk 640/8, Mageweave 800/8, Heavy Mageweave 1104/8, Runecloth 1360/8,
# Heavy Runecloth 2000/8), at the level the cloth you loot and your First Aid allow it (judgement: linen to about 15,
# wool to 25, silk to 35, mageweave to 45, runecloth after; the heavy one a few levels into each): (level, health, seconds)
BANDAGE = ((1, 66, 6), (8, 114, 7), (15, 161, 7), (21, 301, 8), (26, 400, 8), (31, 640, 8), (36, 800, 8),
           (41, 1104, 8), (46, 1360, 8), (52, 2000, 8))
BANDAGE_CD = 60.0

# Each class (judgement, the reasons beside each):
#   weapon  the green weapon kind its damage builds on: "2h", "1h" (dual-wielded: the off hand's half again, the game's,
#           and the dual-wield miss chance in K), "ranged", or None for a caster (NUKE)
#   ap      attack power (the game's formulas, 1.12): (per level, per strength, per agility); minus 20 for all
#   armor   its armor type before PLATE_LEVEL and from it
#   split   its gear's stat points as (strength, agility, stamina, intellect, spirit): what its players pick
#   K       its whole kit against its auto attack (melee and hunters) or against NUKE (casters): crits, abilities, a pet
#   expose  the share of a fight the mob is hitting you
#   spells  the share of a mob's health done with mana (damage spells, a hunter's shots and stings), at NUKE's damage a mana
#   heal    the share of the health it loses that it heals back with spells (at HEAL_EFF), the rest eaten
CLASSES = {
    # 2H; crits (about 10% by midgame with talents, double damage), Heroic Strike, Rend, Overpower, later Mortal Strike
    # or Bloodthirst, about a third on top of the white swings, less misses, dodges and glancing blows; no mana, no heal
    "WARRIOR": dict(weapon="2h", ap=(3, 2, 0), armor=("mail", "plate"), split=(0.40, 0.20, 0.40, 0, 0), K=1.30,
                    expose=1.0, spells=0.0, heal=0.0),
    # 2H; Seal of Righteousness or Command and Judgement on top; heals itself between pulls (Flash of Light)
    "PALADIN": dict(weapon="2h", ap=(3, 2, 0), armor=("mail", "plate"), split=(0.35, 0.05, 0.30, 0.20, 0.10), K=1.25,
                    expose=1.0, spells=0.15, heal=0.5),
    # 2H; Windfury, Flame and Earth Shock, later Stormstrike; heals itself (Healing Wave)
    "SHAMAN": dict(weapon="2h", ap=(2, 2, 0), armor=("leather", "mail"), split=(0.30, 0.05, 0.30, 0.25, 0.10), K=1.30,
                   expose=1.0, spells=0.30, heal=0.5),
    # two 1H: Sinister Strike, Eviscerate, Backstab on top, the dual-wield misses (19%, the game's) taken off; no heal
    "ROGUE": dict(weapon="1h", ap=(2, 1, 1), armor=("leather", "leather"), split=(0.15, 0.45, 0.40, 0, 0), K=1.20,
                  expose=1.0, spells=0.0, heal=0.0),
    # bow or gun (ranged attack power: 2 a level and 2 an agility, the game's); the pet does about as much as the auto
    # shot and holds the mob (it hits you for a tenth of the fight: the pull and a lost aggro); stings, Arcane Shot and
    # Mend Pet the mana
    "HUNTER": dict(weapon="ranged", ap=(2, 0, 2), armor=("leather", "mail"), split=(0, 0.50, 0.30, 0.15, 0.05), K=2.0,
                   expose=0.1, spells=0.25, heal=0.0),
    # cat form from 20 (feral damage set to a level's weapon in 1.12: the 2H's here; Predatory Strikes' attack power a
    # level); Claw, Rip, Ferocious Bite; heals itself between pulls (Regrowth, Rejuvenation)
    "DRUID": dict(weapon="2h", ap=(2, 2, 0), armor=("leather", "leather"), split=(0.30, 0.20, 0.30, 0.15, 0.05), K=1.20,
                  expose=1.0, spells=0.10, heal=0.5),
    # Fireball and Frostbolt are NUKE; the wand to finish (the 15% not with mana) and moving off for Frost Nova offset
    # the crits; the mob reaches you for half the fight
    "MAGE": dict(weapon=None, armor=("cloth", "cloth"), split=(0, 0, 0.30, 0.45, 0.25), K=1.0, expose=0.5, spells=0.85,
                 heal=0.0),
    # Shadow Bolt about NUKE's; Corruption, Curse of Agony and the voidwalker's hits on top, less the casting of the DoTs;
    # the voidwalker holds the mob (a quarter of the fight on you); Drain Life and Life Tap not counted
    "WARLOCK": dict(weapon=None, armor=("cloth", "cloth"), split=(0, 0, 0.40, 0.40, 0.20), K=1.10, expose=0.25,
                    spells=0.60, heal=0.0),
    # Mind Blast, Shadow Word: Pain, Smite and the wand: slower than a mage's nukes; Power Word: Shield takes some of the
    # hits; heals itself
    "PRIEST": dict(weapon=None, armor=("cloth", "cloth"), split=(0, 0, 0.30, 0.40, 0.30), K=0.85, expose=0.6,
                   spells=0.75, heal=0.5),
}

# The class quests' tools (2026-12-16, the owner: "I expect class quests to increase leveling speed overall due to extra
# skills or gear. Maybe this isn't picked up in the simulation": it wasn't; each class's K gave you its whole kit at
# every level, the quests that teach it done or not, so a class quest cost its walk and fights and paid nothing back).
# Each CLASSES K above is the kit of a player who does their class quests (the model was checked against the owner's
# play, who does them); a tool a class quest teaches, not yet had, takes its part off from the level the K counts it
# (at), up to the level something else replaces it (upto). The quests that teach each (any one of them) are the dump's
# quest_template rows whose RewSpell or RewSpellCast is the tool (Classic 1.12; Forever's own quests keep their ids):
#   k       its share of the kit's damage: K times k while you lack it
#   expose  the share of a fight the mob is hitting you while you lack it, in place of the class's
#   down    the rest after a kill times this while you lack it
# Judgement, each beside its tool. Left out: a warrior's Defensive Stance and a paladin's Redemption (no kill is quicker
# for them), a warlock's succubus and felhunter (levellers keep the voidwalker), a priest's racial spells (a few
# percent, one race each), a druid's Aquatic Form and Cure Poison, the quests' armor (Brutal, Fire Hardened: their
# armor's cut of the hits is small against the weapons')
KIT = {
    # the pet does about as much as the auto shot and holds the mob (K's 2.0 and expose's 0.1 are the pet's): without
    # one a hunter's damage is the auto shot and its shots, and the mob is on you, Raptor Strike and Wing Clip, most of
    # the fight. Taming the Beast (Tame Beast, 1579) at 10: a hunter has no pet before it
    "HUNTER": {"pet": dict(quests=(6082, 6085, 6088, 6102), at=1, k=0.55, expose=0.8)},
    # the voidwalker holds the mob (expose's 0.25 is its); the imp you start with doesn't: fear and the DoTs keep some
    # of the fight off you, and the hits you take push your casts back (about a seventh slower). The Binding (Summon
    # Voidwalker, 697) at 10
    "WARLOCK": {"voidwalker": dict(quests=(1471, 1504, 1689), at=1, k=0.85, expose=0.6)},
    "SHAMAN": {
        # Call of Earth (Stoneskin Totem, 8071) at 4: Strength of Earth's strength and Stoneskin's armor
        "earth": dict(quests=(1518, 1521), at=4, k=0.96),
        # Call of Fire (Searing Totem, 3599) at 10: a second source of fire damage for the whole fight
        "fire": dict(quests=(1527,), at=10, k=0.92),
        # Call of Water (Healing Stream Totem, 5394) at 20: Healing Stream, then Mana Spring, while you fight and rest
        "water": dict(quests=(96,), at=20, down=1.15),
        # Call of Air (Swift Wind, 8385) at 30: Grace of Air's agility (solo; Windfury Totem is the group's)
        "air": dict(quests=(1531, 1532), at=30, k=0.98),
    },
    # Body and Heart (Bear Form, 19179) at 10: a druid levels in bear form till Cat Form, trained at 20; without it
    # Wrath and a staff in caster form
    "DRUID": {"bear": dict(quests=(6001, 6002), at=10, upto=20, k=0.75)},
    # the poisons quest (Poisons, 2842) at 20: Instant Poison on both blades, about an eighth more damage
    "ROGUE": {"poisons": dict(quests=(2359, 2480), at=20, k=0.88)},
    "WARRIOR": {
        # The Affray (Path of the Berserker, 8616) at 30: Berserker Stance's crit, Whirlwind from 36
        "berserker": dict(quests=(1719,), at=30, k=0.97),
        # the Defensive Stance quests (Path of Defense, 8121) at 10: no kill is quicker for it, but a warrior who tanks
        # a dungeon needs it (2026-12-03, the owner: "wanted to tank so I did my warrior quests first")
        "defensive": dict(quests=(1498, 1665, 1678, 1683, 1819), at=10, key=True),
    },
}

# The class quests' weapons: a quest of one class whose reward is a weapon of the kind its K builds on (CLASSES'
# weapon), with its damage a second (the dump's item_template, (min + max) / 2 / speed): from the hand-in your weapon
# is the better of it and the model's (weapon_dps), so it counts till the greens of your level pass it. Only the ones
# better than the model's green at the quest's level are here (a warrior's level 10 one-handers, 7.6-7.8, and a rogue's
# Blade of Cunning, 6.8, aren't). Forever reworked items: these are Classic's numbers, as the rest of GAME is
CLASS_WEAPONS = {
    1806: ("PALADIN", "2h", 25.6),   # The Test of Righteousness: Verigan's Fist (quest level 22; a green 2H at 22: 16.7)
    1792: ("WARRIOR", "2h", 35.6),   # Whirlwind Weapon: its axe, sword or warhammer (40; a green 2H at 40: 33.7)
    8418: ("PALADIN", "2h", 44.8),   # Forging the Mightstone: Lightforged Blade (52)
    8413: ("SHAMAN", "2h", 45.0),    # Da Voodoo: Wildstaff (52)
}


# a tool worth going for as soon as its quest opens: one whose lack costs KEY_GAIN of your damage or more, or that holds
# the mob or cuts your rest (expose, down), or that's asked for (key: Defensive Stance, for tanking). 2026-12-16, the
# play-through: Berserker Stance (3%) first sent an Undead warrior from Undercity to the Barrens at 30, 2.4 h slower to 60
KEY_GAIN = 0.04


def key_tool(d: dict) -> bool:
    return bool(d.get("key")) or "expose" in d or "down" in d or 1 - d.get("k", 1.0) >= KEY_GAIN - 1e-9


def key_quests() -> set:
    """the class quests that teach a tool of KIT or give a weapon of CLASS_WEAPONS: the ones "Class quests first" puts
    ahead of the route (with the quests before them in their chains: questdb.render's classKey)"""
    out = {q for tools in KIT.values() for d in tools.values() if key_tool(d) for q in d["quests"]}
    return out


def kit_lack(cls: str | None, done) -> frozenset:
    """the class's tools (KIT) that none of the quests done (a set of quest ids) taught"""
    tools = KIT.get(str(cls or "").upper(), {})
    return frozenset(t for t, d in tools.items() if not any(q in done for q in d["quests"]))


def kit_weapon(cls: str | None, done) -> float:
    """the best class quest weapon handed in (CLASS_WEAPONS, your class's), its damage a second; none: 0"""
    c = str(cls or "").upper()
    return max([w[2] for q, w in CLASS_WEAPONS.items() if w[0] == c and q in done] or [0.0])


def _kit(cls: str, level: float, lack) -> tuple:
    """(k, expose or None, down) for the tools lacked at level (KIT)"""
    k, expose, down = 1.0, None, 1.0
    for t in lack or ():
        d = KIT.get(cls, {}).get(t)
        if not d or level < d["at"] or level >= d.get("upto", 99):
            continue
        k *= d.get("k", 1.0)
        down *= d.get("down", 1.0)
        if "expose" in d:
            expose = max(expose or 0.0, d["expose"])
    return k, expose, down


# The game's numbers by level (derive() from the cmangos dump, 2026-12-05; python -m wowgold.killtime prints them):
#   mob[L]            (health, melee damage a second, armor) of the median open-world normal mob of level L
#   weapon[kind][L]   a green weapon's damage a second at L ("2h", "1h", "ranged")
#   armor[type][L]    the eight armor slots' green armor summed at L ("cloth", "leather", "mail", "plate")
#   stat[L]           primary stat points on one green armor piece at L
#   base[CLASS][L]    (health, mana, strength, agility, stamina, intellect, spirit) with nothing on
GAME = {
    "mob": {1: (42, 1, 20), 5: (102, 3.5, 174), 10: (198, 7.5, 512), 15: (328, 12, 677), 20: (484, 16.2, 888),
        25: (713, 20.5, 1026), 30: (1050, 24.8, 1234), 35: (1403, 28, 1480), 40: (1828, 33.2, 2101),
        45: (2218, 41.5, 2725), 50: (2769, 47.5, 2999), 55: (3398, 53.2, 3271), 60: (4120, 59.5, 3791)},
    "weapon": {
        "1h": {1: 1.1, 5: 5.4, 10: 7.2, 15: 9, 20: 11.5, 25: 13.9, 30: 17.1, 35: 20.4, 40: 25.4, 45: 28.1, 50: 32.1,
            55: 34.6, 60: 37.5},
        "2h": {1: 1.4, 5: 7.1, 10: 9.1, 15: 12.5, 20: 15.1, 25: 19, 30: 22.9, 35: 25.6, 40: 33.7, 45: 37.3, 50: 40.4,
            55: 44.9, 60: 48.9},
        "ranged": {1: 0.8, 5: 4, 10: 5.2, 15: 7.4, 20: 9.2, 25: 10.9, 30: 13.1, 35: 15.9, 40: 20.2, 45: 22.6,
            50: 24.2, 55: 27.8, 60: 29.4},
    },
    "armor": {
        "cloth": {1: 0, 5: 36, 10: 111, 15: 134, 20: 154, 25: 204, 30: 263, 35: 291, 40: 324, 45: 360, 50: 395,
            55: 434, 60: 466},
        "leather": {1: 0, 5: 103, 10: 279, 15: 312, 20: 410, 25: 521, 30: 570, 35: 614, 40: 672, 45: 733, 50: 799,
            55: 868, 60: 919},
        "mail": {1: 48, 5: 243, 10: 572, 15: 682, 20: 879, 25: 946, 30: 1196, 35: 1280, 40: 1389, 45: 1505, 50: 1656,
            55: 1802, 60: 1918},
        "plate": {1: 0, 5: 0, 10: 0, 15: 0, 20: 0, 25: 0, 30: 192, 35: 0, 40: 2086, 45: 2674, 50: 2910, 55: 3192,
            60: 3524},
    },
    "stat": {1: 0.2, 5: 1, 10: 3, 15: 5, 20: 8, 25: 10, 30: 12, 35: 15, 40: 16, 45: 20, 50: 22, 55: 23, 60: 28},
    # (2026-12-07, the same derive():) green[L]: the share of the quests' gear rewards at L that's green or better;
    # white[kind][L]: a white weapon's damage a second at L (the quests' and vendors'; at 1 the starting kit's)
    "green": {1: 0.0, 5: 0.05, 10: 0.3, 15: 0.65, 20: 0.97, 25: 0.98, 30: 0.98, 35: 1.0, 40: 0.99, 45: 1.0, 50: 1.0,
              55: 1.0, 60: 0.99},
    "white": {
        "1h": {1: 0.8, 5: 2.0, 10: 3.8, 15: 5.4, 20: 8.5, 25: 11.3, 30: 12.2, 35: 16.9, 40: 17.6, 45: 24.1, 50: 25.8,
            55: 31.5, 60: 31.5},
        "2h": {1: 1.4, 5: 2.6, 10: 4.3, 15: 8.3, 20: 11.8, 25: 15.2, 30: 16.0, 35: 22.4, 40: 23.0, 45: 32.4, 50: 33.6,
            55: 33.6, 60: 33.6},
        "ranged": {1: 1.3, 5: 1.6, 10: 2.6, 15: 3.8, 20: 5.8, 25: 8.3, 30: 9.6, 35: 13.0, 40: 13.8, 45: 13.8, 50: 13.8,
            55: 13.8, 60: 13.8},
    },
    "base": {
        "WARRIOR": {1: (69, 0, 23.2, 19.5, 22.9, 18.5, 21.4), 5: (145, 0, 28.2, 22.5, 26.9, 18.6, 22.4),
            10: (240, 0, 33.2, 25.5, 31.9, 19.6, 24.4), 15: (338, 0, 40.2, 29.5, 37.9, 20.6, 25.4),
            20: (458, 0, 47.2, 34.5, 43.9, 20.6, 27.4), 25: (603, 0, 54.2, 38.5, 50.9, 21.6, 29.4),
            30: (773, 0, 62.2, 43.5, 57.9, 22.6, 31.4), 35: (968, 0, 70.2, 48.5, 64.9, 23.6, 33.4),
            40: (1198, 0, 79.2, 53.5, 72.9, 24.6, 35.4), 45: (1478, 0, 88.2, 59.5, 81.9, 25.8, 38.4),
            50: (1808, 0, 98.2, 65.5, 90.9, 26.8, 40.4), 55: (2188, 0, 109.2, 72.5, 100.9, 27.8, 43.5),
            60: (2618, 0, 120.2, 79.5, 110.9, 28.8, 46.5)},
        "PALADIN": {1: (83, 78, 23, 18, 23.5, 19.5, 21), 5: (145, 154, 27, 20, 27.5, 21.5, 24),
            10: (235, 280, 32, 23, 31.5, 24.5, 27), 15: (326, 430, 37, 26, 37.5, 28.5, 30),
            20: (436, 604, 43, 29, 42.5, 31.5, 34), 25: (571, 804, 49, 32, 48.5, 35.5, 38),
            30: (731, 1014, 56, 36, 54.5, 39.5, 42.5), 35: (916, 1224, 63, 40, 61.5, 43.5, 47.5),
            40: (1126, 1434, 71, 44, 68.5, 48.5, 52.5), 45: (1361, 1644, 79, 48, 75.5, 52.5, 57.5),
            50: (1621, 1854, 87, 53, 83.5, 58.5, 64), 55: (1906, 2064, 96, 58, 92.5, 63.5, 70),
            60: (2216, 2274, 106, 63, 101.5, 69.5, 76)},
        "HUNTER": {1: (70, 80, 21.6, 22, 22.4, 17.4, 22), 5: (138, 140, 23.6, 27, 25.4, 19.4, 24),
            10: (223, 262, 25.6, 33, 29.4, 22.4, 27), 15: (311, 417, 27.6, 40, 34.4, 25.4, 30),
            20: (421, 597, 30.6, 47, 39.4, 28.4, 34), 25: (556, 802, 32.6, 54, 44.4, 31.4, 38),
            30: (716, 1026, 35.6, 63, 49.4, 35.4, 41), 35: (901, 1251, 38.6, 71, 55.4, 39.4, 46),
            40: (1111, 1476, 41.6, 80, 62.4, 43.4, 50), 45: (1346, 1701, 44.6, 90, 68.4, 47.4, 55),
            50: (1606, 1926, 48.6, 101, 75.4, 52.4, 60), 55: (1891, 2151, 52.6, 112, 83.4, 57.4, 65),
            60: (2201, 2376, 56.6, 124, 91.4, 62.4, 71)},
        "ROGUE": {1: (62, 0, 20.6, 23.1, 21.7, 19, 21.1), 5: (130, 0, 23.6, 28.1, 24.7, 20.1, 22.3),
            10: (215, 0, 26.6, 35.1, 27.7, 21.1, 24.3), 15: (300, 0, 30.6, 42.1, 30.7, 22.1, 26.3),
            20: (399, 0, 34.4, 48.7, 34.6, 23, 28.1), 25: (525, 0, 39.6, 57.1, 38.7, 24.1, 31.3),
            30: (675, 0, 43.6, 66.1, 42.7, 25.1, 33.3), 35: (850, 0, 48.6, 75.1, 47.7, 26.3, 35.3),
            40: (1050, 0, 54.6, 84.1, 52.7, 28.3, 38.3), 45: (1275, 0, 60.6, 95.1, 57.7, 29.3, 41.4),
            50: (1525, 0, 66.6, 106.1, 63.7, 31.3, 44.4), 55: (1800, 0, 72.6, 117.1, 69.7, 32.3, 47.4),
            60: (2100, 0, 79.6, 130.1, 75.7, 34.3, 51.4)},
        "PRIEST": {1: (59, 139, 19.8, 20.2, 20.8, 20.6, 24.2), 5: (110, 301, 20.8, 21.2, 21.8, 25.6, 29.2),
            10: (185, 466, 21.8, 22.2, 23.8, 31.6, 35.2), 15: (260, 626, 22.8, 23.2, 25.8, 37.6, 42.4),
            20: (335, 826, 23.8, 25.2, 27.8, 44.6, 49.4), 25: (420, 1051, 24.8, 26.2, 30.8, 51.6, 56.4),
            30: (530, 1301, 25.8, 28.2, 32.8, 59.6, 65.6), 35: (665, 1570, 26.8, 30.2, 34.8, 67.6, 73.6),
            40: (825, 1840, 28.8, 31.2, 37.8, 76.6, 82.8), 45: (1010, 2125, 29.8, 33.2, 40.8, 86.6, 92.8),
            50: (1220, 2395, 31.8, 35.2, 43.8, 96.6, 104), 55: (1455, 2665, 32.8, 38.2, 46.8, 107.6, 115),
            60: (1715, 2935, 34.8, 40.2, 50.8, 118.6, 127.2)},
        "SHAMAN": {1: (74, 70, 24, 18, 22.7, 17, 24), 5: (142, 120, 27, 20, 25.7, 20, 28),
            10: (227, 255, 31, 22, 30.7, 24, 32), 15: (312, 415, 35, 24, 35.7, 29, 38),
            20: (407, 600, 40, 27, 40.7, 34, 43), 25: (527, 810, 44, 29, 46.7, 39, 49),
            30: (672, 1098, 49, 32, 51.7, 44, 55), 35: (842, 1290, 55, 35, 58.7, 50, 62),
            40: (1037, 1550, 61, 38, 64.7, 57, 69), 45: (1257, 1780, 67, 41, 72.7, 63, 76),
            50: (1502, 2025, 73, 45, 79.7, 70, 84), 55: (1772, 2285, 80, 49, 87.7, 78, 93),
            60: (2067, 2530, 88, 53, 96.7, 86, 102)},
        "MAGE": {1: (54, 176, 18.8, 20.8, 20.2, 23.8, 22), 5: (104, 327, 18.8, 21.8, 21.2, 27.8, 28.8),
            10: (180, 482, 19.8, 22.8, 23.2, 33.8, 34.8), 15: (254, 662, 20.8, 23.8, 24.2, 40.8, 40.8),
            20: (330, 871, 20.8, 24.8, 26.2, 48, 48), 25: (408, 1086, 21.8, 25.8, 28.2, 55, 55),
            30: (508, 1353, 22.8, 26.8, 30.2, 64, 63.2), 35: (632, 1597, 23.8, 27.8, 32.2, 72.2, 71.2),
            40: (782, 1852, 24.8, 29.8, 34.2, 81.2, 80.2), 45: (958, 2110, 25.8, 30.8, 37.2, 91.5, 90.5),
            50: (1158, 2366, 26.8, 32.8, 39.2, 102.5, 100.5), 55: (1382, 2624, 27.8, 33.8, 42.2, 113.8, 111.8),
            60: (1632, 2876, 28.8, 35.8, 45.2, 125.5, 123)},
        "WARLOCK": {1: (58, 102, 19.2, 19.5, 21.5, 21.5, 24), 5: (118, 234, 20.2, 20.5, 23.5, 25.8, 28.2),
            10: (193, 383, 22.2, 22.5, 26.5, 31, 34.2), 15: (268, 553, 23.2, 24.5, 29.5, 37, 40.2),
            20: (349, 748, 25.2, 26.5, 32.5, 43, 47.5), 25: (452, 972, 27.2, 29.5, 35.2, 50.2, 54.5),
            30: (582, 1217, 29.2, 31.5, 38.2, 57.2, 61.5), 35: (736, 1472, 31.2, 33.5, 42.2, 64.2, 69.8),
            40: (916, 1730, 33.2, 36.5, 46.2, 72.5, 77.8), 45: (1122, 1986, 36.2, 39.5, 50.2, 81.5, 87),
            50: (1352, 2244, 38.2, 42.5, 55.2, 90.8, 96.8), 55: (1602, 2499, 41.2, 45.5, 59.8, 100.8, 107.2),
            60: (1886, 2758, 44.2, 49.5, 65.2, 111, 118.2)},
        "DRUID": {1: (58, 36, 22, 20, 20.5, 19.5, 23), 5: (127, 156, 24, 22, 22.5, 23.5, 27),
            10: (212, 282, 27, 24, 25.5, 27.5, 32), 15: (297, 462, 30, 27, 29.5, 33.5, 38),
            20: (388, 652, 33, 30, 32.5, 38.5, 44), 25: (503, 866, 36, 33, 36.5, 44.5, 51),
            30: (643, 1092, 39, 36, 40.5, 50.5, 58), 35: (808, 1316, 43, 39, 44.5, 57.5, 65),
            40: (998, 1542, 47, 43, 49.5, 64.5, 73), 45: (1213, 1752, 51, 47, 53.5, 71.5, 82),
            50: (1453, 1976, 56, 51, 59.5, 79.5, 91), 55: (1718, 2202, 61, 55, 64.5, 88.5, 101),
            60: (2008, 2426, 66, 60, 70.5, 97.5, 111)},
    },
    # (2026-12-06, the same derive():) elite[L]: (health, melee damage a second) of the elites over the normal mobs.
    # Checked against the dump's HealthMultiplier and DamageMultiplier: they're in the template's figures already
    # (MinLevelHealth is creature_template_classlevelstats' health times HealthMultiplier for every mob; the melee
    # damage stands to the class-level formula times DamageMultiplier at the same median, 1.51, for normal mobs and
    # elites alike), so not applied again. The elites' damage is the template's: many carry their own, well over the
    # formula's (a level 43 Mosh'Ogg Mauler 269-346 a hit), which is where the ~5x comes from
    "elite": {1: (2.4, 5.43), 5: (2.4, 5.43), 10: (2.4, 5.43), 15: (2.75, 2.9), 20: (2.85, 3.61), 25: (2.62, 3.6),
              30: (2.44, 4.18), 35: (2.73, 5.89), 40: (2.39, 4.96), 45: (2.37, 5.65), 50: (2.4, 4.15), 55: (2.31, 5.48),
              60: (3.15, 5.76)},
    # loot[L]: copper a kill of a normal mob of level L, its coin and its drops at the vendor's price
    "loot": {1: 3, 5: 15, 10: 36, 15: 73, 20: 137, 25: 205, 30: 318, 35: 407, 40: 518, 45: 694, 50: 864, 55: 1087,
             60: 1126},
    # (2026-12-14, the same derive() with the release's US price snapshot:) loot_ah[L]: the same with each tradeable drop
    # that sells AH_SELLS_MIN a day at the better of its vendor price and its region sale price less the AH's cut
    "loot_ah": {1: 14, 5: 67, 10: 110, 15: 146, 20: 260, 25: 344, 30: 445, 35: 660, 40: 756, 45: 1043, 50: 1447,
                55: 2082, 60: 2210},
    # dungeon[area]: (hostile spawns, their middle level, the elites' share, their health summed, ((level, XP weight),
    # ...): the spawns at each level, an elite ELITE_XP of a normal mob, times its ExperienceMultiplier)
    "dungeon": {2437: (132, 14.0, 1.0, 116962,
                       ((13, 89), (14, 89), (15, 78), (16, 16))),
                718: (252, 19.5, 0.69, 252811,
                       ((17, 12), (18, 59.5), (19, 168.5), (20, 163), (21, 40))),
                1581: (198, 18.5, 0.62, 205826,
                       ((16, 2), (17, 38), (18, 89.5), (19, 122.5), (20, 81), (21, 4))),
                209: (129, 20.5, 0.99, 218994,
                       ((18, 24), (19, 39.5), (20, 53.5), (21, 48), (22, 19), (23, 16), (24, 42), (25, 27), (26, 6))),
                719: (215, 23.5, 1.0, 436190,
                       ((22, 55), (23, 123), (24, 99), (25, 80), (26, 65), (27, 24), (28, 4))),
                717: (105, 24.5, 1.0, 210554,
                       ((23, 42.83), (24, 87.67), (25, 48.17), (26, 47.33), (27, 4), (28, 4), (29, 4))),
                721: (399, 28.5, 0.62, 849664,
                       ((20, 1), (25, 62.28), (26, 57.28), (27, 47.11), (28, 121.67), (29, 143.67), (30, 62), (31,
                       32), (32, 74), (33, 48), (34, 4))),
                491: (189, 27.5, 0.99, 476740,
                       ((15, 2), (24, 17), (25, 57), (26, 44), (27, 49), (28, 61), (29, 33), (30, 55), (31, 42), (32,
                       20), (33, 8))),
                796: (331, 35.5, 0.86, 1074764,
                       ((25, 2), (30, 18), (31, 48.17), (32, 40.17), (33, 58.67), (34, 68.67), (35, 72.67), (36,
                       74.67), (37, 84), (38, 91), (39, 47), (40, 18), (42, 8))),
                722: (204, 37.5, 0.57, 553202,
                       ((34, 20), (35, 74), (36, 44), (37, 46.5), (38, 66.5), (39, 51), (40, 23), (41, 4))),
                1337: (319, 42.5, 0.48, 924450,
                       ((35, 23), (36, 34), (37, 42), (38, 45), (39, 35), (40, 20), (41, 3), (42, 28), (43, 56), (44,
                       113.5), (45, 71.5), (46, 8), (47, 4))),
                1176: (272, 45.0, 0.74, 1128559,
                       ((30, 1), (31, 1), (32, 1), (33, 1), (34, 1), (35, 1), (43, 19.67), (44, 136.5), (45, 196.33),
                       (46, 98.83), (47, 18.67), (48, 8))),
                2100: (538, 46.0, 0.55, 2333065,
                       ((42, 35.17), (43, 63.17), (44, 84.67), (45, 158.67), (46, 232), (47, 152), (48, 86.33), (49,
                       20), (50, 12), (51, 4))),
                1477: (338, 48.5, 0.62, 1558038,
                       ((40, 5), (45, 37.5), (46, 53.57), (47, 58.57), (48, 73.1), (49, 116.37), (50, 125.77), (51,
                       69), (52, 16), (53, 8), (54, 4), (55, 4))),
                1584: (1010, 53.5, 0.43, 4099835,
                       ((48, 4), (49, 87), (50, 171.33), (51, 147.33), (52, 200), (53, 166.67), (54, 319.17), (55,
                       275.5), (56, 84), (57, 16), (59, 4))),
                1583: (570, 57.5, 0.87, 5102790,
                       ((52, 5), (53, 11), (54, 105), (55, 156), (56, 143), (57, 152), (58, 143), (59, 152.5), (60,
                       138.5), (61, 59), (62, 18))),
                2557: (710, 57.5, 0.48, 3993475,
                       ((54, 157), (55, 93), (56, 134), (57, 196.33), (58, 217.83), (59, 168.83), (60, 96), (61, 4),
                       (62, 4))),
                2057: (298, 58.5, 0.62, 1946338,
                       ((57, 79.33), (58, 199.33), (59, 146.67), (60, 48.83), (61, 18.83), (62, 4))),
                2017: (463, 57.5, 0.73, 3258155,
                       ((55, 74), (56, 140.5), (57, 180), (58, 173), (59, 127.5), (60, 101), (61, 30), (62, 6)))},
}


def _between(table: dict, level: float) -> float:
    """table {level: value} read at level along straight lines between its levels, held past the ends"""
    ks = sorted(table)
    if level <= ks[0]:
        return table[ks[0]]
    for a, b in zip(ks, ks[1:]):
        if level <= b:
            return table[a] + (table[b] - table[a]) * (level - a) / (b - a)
    return table[ks[-1]]


def _tier(tiers, level):
    """the last of tiers ((level, ...), ...) you can use at level"""
    out = tiers[0]
    for t in tiers:
        if t[0] <= level:
            out = t
    return out


def _sta_hp(sta: float) -> float:
    """the game's: the first 20 stamina 1 health each, the rest 10"""
    return min(sta, 20) + max(sta - 20, 0) * 10


def _int_mana(it: float) -> float:
    """the game's: the first 20 intellect 1 mana each, the rest 15"""
    return min(it, 20) + max(it - 20, 0) * 15


def armor_cut(armor: float, attacker_level: float) -> float:
    """the share of a physical hit armor takes off (the game's, 1.12: A / (A + 400 + 85 * level), at most 75%)"""
    if armor <= 0:
        return 0.0
    return min(0.75, armor / (armor + 400 + 85 * attacker_level))


# Regeneration out of combat (2026-12-06; it had been left out as "a few seconds a kill", and with it a warrior's 20-40
# ran slower than every benchmark): the game's (1.12, as the server cores carry it: OCTRegenHPPerSpirit and
# OCTRegenMPPerSpirit), health and mana a 2-second tick from your spirit: (per spirit, plus). Mana regenerates only
# FIVE_SEC after your last cast (the five-second rule)
REGEN_HP = {"WARRIOR": (1.26, -22.6), "PALADIN": (0.25, 0.0), "HUNTER": (0.43, -5.5), "ROGUE": (0.84, -13.0),
            "PRIEST": (0.15, 1.4), "SHAMAN": (0.28, -3.6), "MAGE": (0.11, 1.0), "WARLOCK": (0.12, 1.5),
            "DRUID": (0.11, 1.0)}
REGEN_MP = {"PALADIN": (0.2, 15.0), "HUNTER": (0.2, 15.0), "PRIEST": (0.25, 12.5), "SHAMAN": (0.2, 17.0),
            "MAGE": (0.25, 12.5), "WARLOCK": (0.2, 15.0), "DRUID": (0.2, 15.0)}
FIVE_SEC = 5.0


def regen(cls: str, spirit: float, mana_class: bool = True) -> tuple:
    """(health, mana) a second out of combat for a class at its spirit (REGEN_HP, REGEN_MP; never under 0)"""
    a, b = REGEN_HP.get(cls.upper(), (0.0, 0.0))
    hp = max(0.0, a * spirit + b) / 2
    if not mana_class:
        return hp, 0.0
    a, b = REGEN_MP.get(cls.upper(), (0.0, 0.0))
    return hp, max(0.0, a * spirit + b) / 2


def elite_scale(level: float, game: dict | None = None) -> tuple:
    """(health, melee damage) of an elite of your level against a normal mob's (GAME["elite"]; none: 1, 1)"""
    e = (GAME if game is None else game).get("elite")
    if not e:
        return 1.0, 1.0
    lv = max(1.0, min(60.0, float(level)))
    return _between({k: v[0] for k, v in e.items()}, lv), _between({k: v[1] for k, v in e.items()}, lv)


def green_share(level: float, game: dict | None = None) -> float:
    """the share of your gear that's green at level: the quests' gear rewards at your level (GAME["green"]; none: all)"""
    t = (GAME if game is None else game).get("green")
    return max(0.0, min(1.0, _between(t, max(1.0, min(60.0, float(level)))))) if t else 1.0


def weapon_dps(kind: str, level: float, game: dict | None = None) -> float:
    """your weapon's damage a second at level: a green's (GAME["weapon"]) at green_share, a white's you can have
    (GAME["white"]: quest rewards, vendors, the starting kit) for the rest; no white table, the green's"""
    g = GAME if game is None else game
    lv = max(1.0, min(60.0, float(level)))
    green = _between(g["weapon"][kind], lv)
    whites = (g.get("white") or {}).get(kind)
    if not whites:
        return green
    s = green_share(lv, g)
    return s * green + (1 - s) * _between(whites, lv)


def xp_share(elite: bool = False, group: int = 1) -> float:
    """a kill's XP for you against a normal mob's solo: ELITE_XP for an elite, the game's group share in a party"""
    n = max(1, min(5, int(group)))
    return (ELITE_XP if elite else 1.0) * GROUP_BONUS[n] / n


def parts(level: float, cls: str, game: dict | None = None, elite: bool = False, group: int = 1,
          mob: float | None = None, lack=(), weapon: float = 0.0) -> dict:
    """the kill's pieces at level for a class (CLASSES' key): the mob, your health, damage a second, fight seconds, the
    health lost and the mana spent in it, the downtime, and the kill's whole time. elite: the mob an elite (elite_scale);
    group: in a party of that many like you, the fight and what it costs shared among them (the damage taken lands on
    one, but the party's heals, bandages and turns at holding it spread its rest: judgement); mob: the mob's own level
    (None: yours); lack: the class quests' tools you haven't (KIT); weapon: a class quest's weapon's damage a second
    (CLASS_WEAPONS), yours when it's better than the model's"""
    g = game or GAME
    c = CLASSES[cls.upper()]
    lv = max(1.0, min(60.0, float(level)))
    ml = lv if mob is None else max(1.0, min(63.0, float(mob)))
    n = max(1, min(5, int(group)))
    eh, ed = elite_scale(ml, g) if elite else (1.0, 1.0)
    hp_mob = _between({k: v[0] for k, v in g["mob"].items()}, ml) * eh
    dps_mob = _between({k: v[1] for k, v in g["mob"].items()}, ml) * ed
    arm_mob = _between({k: v[2] for k, v in g["mob"].items()}, ml)
    b = [_between({k: v[i] for k, v in g["base"][cls.upper()].items()}, lv) for i in range(7)]
    s = green_share(lv, g)
    gear = GEAR_ITEMS * _between(g["stat"], lv) * s     # (a white piece has no stats)
    st, ag, sta, it, sp = (b[2 + i] + gear * c["split"][i] for i in range(5))
    hp = b[0] + _sta_hp(sta) - _sta_hp(b[4])          # (base health holds the naked stamina's; the gear's on top)
    kind = c["armor"][1 if lv >= PLATE_LEVEL else 0]
    armor = _between(g["armor"][kind], lv) + 2 * ag
    nuke = _tier(NUKE, lv)
    dpm = nuke[1] / nuke[3]                             # (damage a mana, NUKE's rank)
    kk, kexpose, kdown = _kit(cls.upper(), lv, lack)
    expose = c["expose"] if kexpose is None else kexpose
    k = c["K"] * kk * (1 + TALENTS * min(1.0, max(0.0, (lv - 10) / 50)))
    if c["weapon"]:
        a = c["ap"]
        ap = max(0.0, a[0] * lv + a[1] * st + a[2] * ag - 20)
        # (dual-wielded: the off hand hits for half, its attack power's part too)
        white = (max(weapon_dps(c["weapon"], lv, g), weapon) + ap / 14) * (1.5 if c["weapon"] == "1h" else 1.0)
        dps = k * white * (1 - armor_cut(arm_mob, lv))
    else:
        dps = k * nuke[1] / nuke[2]
    fight = hp_mob / max(dps * n, 0.1)
    taken = expose * fight * dps_mob * (1 - armor_cut(armor, ml))   # (the fight's hits, on whoever holds it)
    lost = taken / n                                                     # (yours to make up: your share)
    mana = hp_mob / n * c["spells"] / dpm + lost * c["heal"] / (dpm * HEAL_EFF)
    food, water, band = _tier(FOOD, lv), _tier(WATER, lv), _tier(BANDAGE, lv)
    # (your own regeneration out of combat, the game's: it heals and fills you while you loot and find the next, and
    # on top of the bread and water while you sit; mana only FIVE_SEC after the last cast. 2026-12-06)
    hps, mps = regen(cls, sp, mana_class=b[1] > 0)
    free = LOOT_SECS + SEARCH_SECS
    rate = food[1] / food[2] + hps
    eaten = max(0.0, lost * (1 - c["heal"]) - hps * free)
    owed = max(0.0, mana - mps * max(0.0, free - FIVE_SEC))
    eat, drink = eaten / rate, owed / (water[1] / water[2] + mps)
    down = max(eat, drink) * kdown
    bandage = 0.0
    if eat > drink:   # (health is what you're waiting on: a bandage first, a kill's share of one a BANDAGE_CD)
        busy = fight + LOOT_SECS + SEARCH_SECS
        t = busy + down
        for _ in range(5):   # (the share depends on the kill's time, which depends on it: it settles in a few rounds)
            healed = min(eaten, band[1] * min(1.0, t / BANDAGE_CD))
            bandage = band[2] * healed / band[1]
            down = min(max(eat, drink), bandage + max((eaten - healed) / rate, drink)) * kdown
            t = busy + down
    return {"mob_hp": hp_mob, "hp": hp, "dps": dps, "fight": fight, "lost": lost, "mana": mana, "eat": eat,
            "drink": drink, "bandage": bandage, "down": down, "kill": fight + down + LOOT_SECS + SEARCH_SECS,
            "taken": taken, "survives": taken <= hp * n}


# measured pace (use_measured): {(CLASS, band): seconds}
MEASURED: dict = {}
BAND = 5
# a class and band's measured pace is used once this many characters are behind it (2026-12-07: one character's play,
# the owner's, read 4.5 h slow to 60 unfiltered; one player's habits aren't a class's pace). A row says how many in
# "chars" (wowgold.killpace's own, local) or "installs" (the server's: an install is at least one character)
MIN_CHARACTERS = 3


def use_measured(rows, field: str = "mean", min_characters: int | None = None) -> dict:
    """the published kill pace (rows of {"cls", "band", "mean", "median", "chars" or "installs", ...}: the server's
    "pace", or wowgold.killpace.measured's) in place of the model where it has a class and band with min_characters
    (MIN_CHARACTERS) behind it; a row that doesn't say how many isn't used; [] clears it. Returns MEASURED"""
    need = MIN_CHARACTERS if min_characters is None else min_characters
    MEASURED.clear()
    for r in rows or []:
        try:
            n = r.get("chars", r.get("installs"))
            if n is None or int(n) < need:
                continue
            MEASURED[(str(r["cls"]).upper(), int(r["band"]))] = float(r[field])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return MEASURED


def _measured(level, cls):
    if not MEASURED or not cls:
        return None
    return MEASURED.get((cls.upper(), int(level) // BAND * BAND))


def kill_time(level: float, cls: str | None = None, elite: bool = False, group: int = 1, kit=None) -> float:
    """a kill's whole time (seconds) at level for a class (None: the average over CLASSES); measured pace first (a
    normal mob's, solo: an elite's or a group's scaled from it as the model scales them, and by kit as the model has
    it). kit: (the tools lacked, a frozenset of KIT's; a class quest weapon's damage a second) for a class; None: the
    whole kit"""
    c = cls.upper() if cls and cls.upper() in CLASSES else None
    kit = _norm_kit(c, kit)
    m = _measured(level, cls)
    if m is not None:
        if elite or group != 1 or kit:
            return m * _model(float(level), c, elite, int(group), kit) / _model(float(level), c, False, 1)
        return m
    return _model(float(level), c, bool(elite), int(group), kit)


def _norm_kit(cls, kit):
    """kit as _model keeps it: None for a class's whole kit (or no class)"""
    if not cls or not kit:
        return None
    lack, weapon = frozenset(kit[0] or ()), float(kit[1] or 0.0)
    return (lack, weapon) if lack or weapon else None


@functools.lru_cache(maxsize=8192)
def _model(level: float, cls: str | None, elite: bool = False, group: int = 1, kit=None) -> float:
    """the model's kill time (GAME's), kept: the builder asks for the same levels thousands of times. A party's normal
    mobs go n at a time, each of you on your own one or all on one, the finding and the looting too: a kill takes the
    party a nth of yours alone (judgement: with only the fight shared, the party's kills one at a time, the finding
    and looting weren't, and a duo was slower than the kills alone explain); an elite you take on together (parts'
    group)"""
    if group > 1 and not elite:
        return _model(level, cls, False, 1, kit) / group
    if cls:
        lack, weapon = kit or ((), 0.0)
        return parts(level, cls, elite=elite, group=group, lack=lack, weapon=weapon)["kill"]
    return sum(parts(level, c, elite=elite, group=group)["kill"] for c in CLASSES) / len(CLASSES)


@functools.lru_cache(maxsize=8192)
def survives(level: float, cls: str | None = None, elite: bool = True, group: int = 1, mob: float | None = None,
             kit=None) -> bool:
    """one fight with a mob (an elite by default; of level mob, else yours) leaves you standing: the hits it takes are
    under your health (the party's, in a group); cls None: most classes do; kit as kill_time's"""
    if cls and cls.upper() in CLASSES:
        lack, weapon = _norm_kit(cls.upper(), kit) or ((), 0.0)
        return parts(level, cls, elite=elite, group=group, mob=mob, lack=lack, weapon=weapon)["survives"]
    return sum(parts(level, c, elite=elite, group=group, mob=mob)["survives"] for c in CLASSES) * 2 > len(CLASSES)


# the table loot() reads: "loot" (every drop vendored) or "loot_ah" (the ones that sell posted); use_loot sets it.
# 2026-12-14: the play-through's GF_LOOT=ah, to measure how much sooner a player who posts can buy riding at 40
LOOT_TABLES = {"vendor": "loot", "ah": "loot_ah"}
LOOT = "loot"


def use_loot(kind: str = "vendor") -> str:
    """loot() from here on reads the vendor table ("vendor") or the auction house one ("ah"); the table's key"""
    global LOOT
    LOOT = LOOT_TABLES[kind]
    return LOOT


def loot(level: float, game: dict | None = None) -> float:
    """copper a kill of a normal mob of your level brings: its coin and what it drops at a vendor's price (GAME["loot"],
    the dump's), or with use_loot("ah") the drops that sell posted (GAME["loot_ah"]; no such table: the vendor one;
    none: 0)"""
    g = GAME if game is None else game
    t = g.get(LOOT) or g.get("loot")
    return _between(t, max(1.0, min(60.0, float(level)))) if t else 0.0


# ---------------------------------------------------------------------------------------------- from the dump
SLOTS = {1: "head", 3: "shoulder", 5: "chest", 20: "chest", 6: "waist", 7: "legs", 8: "feet", 9: "wrist", 10: "hands"}
ARMOR_TYPES = {1: "cloth", 2: "leather", 3: "mail", 4: "plate"}
WEAPON_KINDS = {1: "2h", 5: "2h", 8: "2h", 6: "2h", 10: "2h", 0: "1h", 4: "1h", 7: "1h", 13: "1h", 15: "1h",
                2: "ranged", 3: "ranged", 18: "ranged"}   # (item_template subclass: axes, maces, swords, polearms, staves...)
CLASS_IDS = {"WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4, "PRIEST": 5, "SHAMAN": 7, "MAGE": 8, "WARLOCK": 9,
             "DRUID": 11}
WINDOW = 4            # levels under each knot whose items count toward it (a green has a required level a little under yours)
STAT_TYPES = ("3", "4", "5", "6", "7")   # (agility, strength, intellect, spirit, stamina)


def _median(xs):
    return float(statistics.median(xs)) if xs else 0.0


def _fill(tab: dict) -> dict:
    """a knot table's gaps (None) filled: the nearest knot below that has one, else the nearest above"""
    have = [k for k in KNOTS if tab.get(k) is not None]
    for k in KNOTS:
        if tab.get(k) is None and have:
            below = [j for j in have if j < k]
            tab[k] = tab[below[-1]] if below else tab[min(have, key=lambda j: abs(j - k))]
    return tab


# the quest's item rewards (quest_template): the choices and the items it always gives
REWARD_FIELDS = tuple(f"RewChoiceItemId{i}" for i in range(1, 7)) + tuple(f"RewItemId{i}" for i in range(1, 5))

# a drop posted on the auction house (GAME["loot_ah"], 2026-12-14): it nets the region's recent sale price less the
# house's cut (the game's 5%), and only if it can be traded (not bound on pickup, not a quest item: item_template's
# bonding 1, 4 or 5, class 12) and the region sells AH_SELLS_MIN or more a day (one that seldom sells you'd likely end up
# vendoring). The deposit (refunded on a sale) and the trips to the auction house aren't counted (judgement: posted in
# town between quests, a few minutes now and then)
AH_CUT = 0.05
AH_SELLS_MIN = 1.0
NO_TRADE_BONDING = (1, 4, 5)   # (bound on pickup, the two quest item bindings)
QUEST_CLASS = 12


def ah_worth(items, prices: dict) -> dict:
    """{item: copper one nets posted} for the dump's tradeable items that sell (prices: {item: (sale, sold a day)})"""
    out = {}
    for r in items:
        i = int(r["entry"])
        p = prices.get(i)
        if (not p or not p[0] or (p[1] or 0) < AH_SELLS_MIN or int(r.get("bonding") or 0) in NO_TRADE_BONDING
                or int(r.get("class") or 0) == QUEST_CLASS):
            continue
        out[i] = p[0] * (1 - AH_CUT)
    return out


def shipped_prices(path=None, region: str = "us") -> dict:
    """{item: (region sale price, region sold a day)} from the release's price snapshot (pricesnapshot.read)"""
    from .pricesnapshot import read
    return {i: (sale, spd) for i, (_price, sale, spd) in read(path, region).items() if sale}


def derive_tables(data: dict, cols: dict, prices: dict | None = None) -> dict:
    """GAME from the dump's tables ({table: rows}, {table: columns}: classicdb._read's); prices ({item: (region sale
    price, sold a day)}): GAME["loot_ah"] too"""
    def rows(t):
        c = cols.get(t) or []
        return (dict(zip(c, r)) for r in data.get(t) or [])
    from .classicdb import spawn_counts, spawn_entries
    # each creature's spawns in the open world (Eastern Kingdoms, Kalimdor), its id 0 ones too, each by its share
    # (classicdb.spawn_entries; 2026-12-07: 1,763 by their shares, Westfall's coast murlocs, Stranglethorn's panthers and
    # tigers, the Plaguelands' beasts, had been left out)
    spawns = spawn_counts(data, cols, maps=(0, 1))
    per = {}   # level -> [(health, dps, armor, spawns)]
    eper = {}  # (the same for the elites: rank 1)
    for r in rows("creature_template"):
        n = spawns.get(int(r["Entry"]), 0)
        lo, hi = int(r["MinLevel"]), int(r["MaxLevel"])
        if not n or r["Rank"] not in ("0", "1") or hi > 63 or int(r.get("Civilian") or 0) or int(r.get("NpcFlags") or 0):
            continue   # (spawned, normal or elite, not a civilian, a vendor or a quest giver)
        h0, h1 = float(r["MinLevelHealth"]), float(r["MaxLevelHealth"])
        dps = (float(r["MinMeleeDmg"]) + float(r["MaxMeleeDmg"])) / 2 / ((int(r["MeleeBaseAttackTime"]) or 2000) / 1000)
        for lv in range(lo, hi + 1):
            f = (lv - lo) / (hi - lo) if hi > lo else 0.0
            (per if r["Rank"] == "0" else eper).setdefault(lv, []).append((h0 + (h1 - h0) * f, dps, float(r["Armor"]), n))

    def wmedian(vals):   # (each value as often as its mob is spawned)
        vals = sorted(vals)
        total = sum(n for _, n in vals)
        acc = 0
        for v, n in vals:
            acc += n
            if acc * 2 >= total:
                return v
        return 0.0
    mob = {}
    for k in KNOTS:
        xs = per.get(k) or []
        mob[k] = tuple(round(wmedian([(x[i], x[3]) for x in xs]), 1) for i in range(3)) if xs else (0.0, 0.0, 0.0)
    # elites against the normal mobs: their health and melee damage over the normal's, each over the levels ELITE_WINDOW
    # either side of the knot (elites are a tenth as many: one level alone is thin)
    elite = {}
    for k in KNOTS:
        ns_ = [x for lv in range(k - ELITE_WINDOW, k + ELITE_WINDOW + 1) for x in per.get(lv) or []]
        es = [x for lv in range(k - ELITE_WINDOW, k + ELITE_WINDOW + 1) for x in eper.get(lv) or []]
        if ns_ and es:
            elite[k] = tuple(round(wmedian([(x[i], x[3]) for x in es]) / max(wmedian([(x[i], x[3]) for x in ns_]), 0.1), 2)
                             for i in range(2))
    for k in KNOTS:   # (a knot with none: the nearest knot's)
        if k not in elite and elite:
            elite[k] = elite[min(elite, key=lambda j: abs(j - k))]

    weapons: dict = {}
    armor: dict = {}
    stat: dict = {}
    # the quests' gear (2026-12-07): each reward's lowest quest level, and the vendors' items
    rewarded: dict = {}
    for r in rows("quest_template"):
        ql = int(r.get("QuestLevel") or 0)
        if ql > 0:
            for f in REWARD_FIELDS:
                i = int(r.get(f) or 0)
                if i:
                    rewarded[i] = min(rewarded.get(i, ql), ql)
    sold = {int(r["item"]) for r in rows("npc_vendor")}
    rewards: dict = {}   # quest level -> [green or better, ...] over its gear rewards
    whites: dict = {}    # kind -> item level -> [damage a second] of the white weapons the quests and vendors give
    kit: dict = {}       # kind -> [damage a second] of the white weapons of item level 1-2: what you start with
    for r in rows("item_template"):
        e, q = int(r["entry"]), int(r["Quality"] or 0)
        gear_kind = (WEAPON_KINDS.get(int(r["subclass"])) if r["class"] == "2" and int(r.get("delay") or 0) else
                     ARMOR_TYPES.get(int(r["subclass"])) if r["class"] == "4" and int(r.get("InventoryType") or 0) in SLOTS
                     else None)
        if gear_kind and e in rewarded:
            rewards.setdefault(rewarded[e], []).append(q >= 2)
        il = int(r.get("ItemLevel") or 0)
        if q == 1 and r["class"] == "2" and gear_kind in ("1h", "2h", "ranged") and il >= 1:
            dps = (float(r["dmg_min1"]) + float(r["dmg_max1"])) / 2 / (int(r["delay"]) / 1000)
            if dps > 0 and (e in rewarded or e in sold):
                whites.setdefault(gear_kind, {}).setdefault(il, []).append(dps)
            if dps > 0 and il <= 2:
                kit.setdefault(gear_kind, []).append(dps)
    for r in rows("item_template"):
        rl = int(r["RequiredLevel"] or 0)
        if r["Quality"] != "2" or rl <= 0:
            continue
        if r["class"] == "2" and int(r["delay"] or 0):
            kind = WEAPON_KINDS.get(int(r["subclass"]))
            if kind:
                weapons.setdefault(kind, {}).setdefault(rl, []).append(
                    (float(r["dmg_min1"]) + float(r["dmg_max1"])) / 2 / (int(r["delay"]) / 1000))
        elif r["class"] == "4" and int(r["InventoryType"]) in SLOTS and int(r["subclass"]) in ARMOR_TYPES:
            key = (ARMOR_TYPES[int(r["subclass"])], SLOTS[int(r["InventoryType"])])
            armor.setdefault(key, {}).setdefault(rl, []).append(float(r["armor"]))
            if (r.get("RandomProperty") or "0") == "0":
                stat.setdefault(rl, []).append(sum(float(r[f"stat_value{i}"]) for i in range(1, 11)
                                                   if r.get(f"stat_type{i}") in STAT_TYPES))

    def near(tab, k):
        return _median([x for lv in range(k - WINDOW, k + 1) for x in tab.get(lv, [])])
    out = {"mob": mob,
           "weapon": {kind: {k: round(near(tab, k), 1) for k in KNOTS} for kind, tab in sorted(weapons.items())},
           "armor": {t: {k: round(sum(near(armor.get((t, s), {}), k) for s in set(SLOTS.values())))
                         for k in KNOTS} for t in ARMOR_TYPES.values()},
           "stat": {k: round(near(stat, k), 1) for k in KNOTS}}
    # a knot with no green items under it (level 1): the next knot's, scaled by level (what you start with is white)
    for tab in [out["stat"]] + list(out["weapon"].values()):
        for k in KNOTS:
            if not tab[k]:
                nxt = next((tab[j] for j in KNOTS if j > k and tab[j]), 0.0)
                tab[k] = round(nxt * k / next(j for j in KNOTS if j > k and tab[j]), 1) if nxt else 0.0
    # the share of the quests' gear rewards that's green, at quest levels the WINDOW under each knot; and the white
    # weapons by item level the same way, at level 1 the starting kit's (a knot with none: the nearest knot's below,
    # else above)
    if rewards:
        out["green"] = {}
        for k in KNOTS:
            xs = [x for lv in range(k - WINDOW, k + 1) for x in rewards.get(lv, [])]
            out["green"][k] = round(sum(xs) / len(xs), 2) if xs else None
        _fill(out["green"])
    if whites:
        out["white"] = {}
        for kind, tab in sorted(whites.items()):
            out["white"][kind] = {k: (round(near(tab, k), 1) or None) for k in KNOTS}
            if kit.get(kind):
                out["white"][kind][1] = round(_median(kit[kind]), 1)
            _fill(out["white"][kind])
    base_hp = {(int(r["class"]), int(r["level"])): (float(r["basehp"]), float(r["basemana"]))
               for r in rows("player_classlevelstats")}
    stats: dict = {}
    for r in rows("player_levelstats"):
        stats.setdefault((int(r["class"]), int(r["level"])), []).append(
            tuple(float(r[k]) for k in ("str", "agi", "sta", "inte", "spi")))
    out["base"] = {}
    for name, cid in CLASS_IDS.items():
        out["base"][name] = {}
        for k in KNOTS:
            hp, mana = base_hp.get((cid, k), (0.0, 0.0))
            s = stats.get((cid, k)) or [(0.0,) * 5]
            avg = [sum(x[i] for x in s) / len(s) for i in range(5)]
            # (the game's: health and mana are the base plus stamina's and intellect's)
            out["base"][name][k] = (round(hp + _sta_hp(avg[2])), round(mana + _int_mana(avg[3]) if mana else 0),
                                    *(round(v, 1) for v in avg))
    if elite:
        out["elite"] = elite
    # a kill's loot (the mount's money): the coin and the expected drops at their vendor price (classicdb._expected, the
    # drop tables' groups and references as the companion reads them), the spawn-weighted mean of the open-world normal
    # mobs within a level of the knot, critters left out
    if data.get("creature_loot_template"):
        from .classicdb import _expected
        sell = {int(r["entry"]): float(r.get("SellPrice") or 0) for r in rows("item_template")}
        # (each drop at the better of the vendor's and the auction house's, for loot_ah)
        ah = {i: max(sell.get(i, 0.0), v) for i, v in ah_worth(rows("item_template"), prices or {}).items()}
        best = {**sell, **ah}

        def table(t):
            out_ = {}
            for r in data.get(t) or []:
                out_.setdefault(int(r[0]), []).append((int(r[1]), float(r[2]), int(r[3]), int(r[4]), int(r[5])))
            return out_
        cl, refs = table("creature_loot_template"), table("reference_loot_template")
        worth, worth_ah = {}, {}
        loot_, loot_ah = {}, {}
        for k in KNOTS:
            tot = tot_ah = w = 0.0
            for r in rows("creature_template"):
                n = spawns.get(int(r["Entry"]), 0)
                lo, hi = int(r["MinLevel"]), int(r["MaxLevel"])
                if (not n or r["Rank"] != "0" or int(r.get("Civilian") or 0) or int(r.get("NpcFlags") or 0)
                        or int(r.get("CreatureType") or 0) == 8 or not (lo <= k + 1 and hi >= k - 1)):
                    continue
                lid = int(r.get("LootId") or 0)
                if lid and lid not in worth:
                    drops = _expected(lid, cl, refs)
                    worth[lid] = sum(q * sell.get(i, 0.0) for i, q in drops.items())
                    worth_ah[lid] = sum(q * best.get(i, 0.0) for i, q in drops.items())
                coin = (int(r["MinLootGold"]) + int(r["MaxLootGold"])) / 2
                tot += n * (coin + (worth.get(lid, 0.0) if lid else 0.0))
                tot_ah += n * (coin + (worth_ah.get(lid, 0.0) if lid else 0.0))
                w += n
            loot_[k] = round(tot / w) if w else 0
            loot_ah[k] = round(tot_ah / w) if w else 0
        out["loot"] = loot_
        if ah:
            out["loot_ah"] = loot_ah
    # the dungeons (routetime.dungeon_run): each Classic one's hostile spawns inside (no civilians, vendors or critters),
    # their middle level, the share that's elite and their health summed; keyed by the dungeon's area (DUNGEON_MAPS)
    # 2026-12-07 (the owner's runs gave about twice the XP an hour the model did): a spawn with no creature of its own
    # (creature.id 0) is one of creature_spawn_entry's or its spawn group's creatures (spawn_group_spawn,
    # spawn_group_entry), by its share (the Stockade had 28 of its 105 counted, Zul'Farrak 129 of 276, the Sunken
    # Temple 157 of 338); triggers (not selectable or attackable) left out; and each spawn's XP weight by its own levels
    # (spread over its level range): ELITE_XP for an elite (the game's IsElite: ranks 1-3, a rare (4) isn't) times its
    # ExperienceMultiplier (the bosses' 2, none's 0), so a run's XP is the sum of each mob's at your level, not one
    # middle level's
    # (classicdb.spawn_entries since 2026-12-07, every reader's rule: an entry's Chance and a spawn group's MaxCount
    # count, and a gameobject group's guid isn't taken for a creature's)
    ent = spawn_entries(data, cols)
    inside: dict = {}
    for r in rows("creature"):
        inside.setdefault(int(r.get("map") or -1), []).append(ent.get(int(r.get("guid") or 0), ()))
    tmpl = {int(r["Entry"]): r for r in rows("creature_template")}
    dung = {}
    for area, m in DUNGEON_MAPS.items():
        mobs = []
        for es in inside.get(m, []):
            ok = [(tmpl[e], w) for e, w in es if e in tmpl and dungeon_mob(tmpl[e])]
            up, got = sum(w for _, w in es), sum(w for _, w in ok)
            if not ok or got < up / 2:   # (a spawn mostly of creatures that don't count: none)
                continue
            for r, w in ok:   # (one spawn: its creatures, each its part of it, times the share of the time it's up)
                mobs.append((r, w / got * up))
        if not mobs:
            continue
        n = sum(w for _, w in mobs)
        weights: dict = {}
        for r, w in mobs:
            lo, hi = int(r["MinLevel"]), int(r["MaxLevel"])
            x = w * (ELITE_XP if int(r["Rank"]) in ELITE_RANKS else 1.0) * float(r.get("ExperienceMultiplier") or 1.0)
            for lv in range(lo, hi + 1):
                weights[lv] = weights.get(lv, 0.0) + x / (hi - lo + 1)
        lvls = sorted(((int(r["MinLevel"]) + int(r["MaxLevel"])) / 2, w) for r, w in mobs)
        acc, mid = 0.0, lvls[-1][0]
        for lv, w in lvls:
            acc += w
            if acc * 2 >= n:
                mid = lv
                break
        dung[area] = (round(n), round(mid, 1),
                      round(sum(w for r, w in mobs if int(r["Rank"]) in ELITE_RANKS) / n, 2),
                      round(sum(w * (float(r["MinLevelHealth"]) + float(r["MaxLevelHealth"])) / 2 for r, w in mobs)),
                      tuple((lv, round(x, 2)) for lv, x in sorted(weights.items()) if x > 0))
    if dung:
        out["dungeon"] = dung
    return out


ELITE_RANKS = (1, 2, 3)   # the game's (cmangos' Creature::IsElite): elite, rare elite, boss; a rare (4) isn't
NOT_SELECTABLE, NOT_ATTACKABLE = 0x2000000, 0x2   # (UnitFlags: a trigger or a scripted bystander, nothing to kill)
FRIENDLY_FACTION = 35   # (the faction template friendly to everyone: Blackrock Depths' slaves and the like)


def dungeon_mob(r: dict) -> bool:
    """a creature_template row that's a mob to kill in a dungeon: not a civilian, vendor or quest giver, critter,
    trigger or friendly to all"""
    return not (int(r.get("Civilian") or 0) or int(r.get("NpcFlags") or 0) or int(r.get("CreatureType") or 0) == 8
                or int(r.get("UnitFlags") or 0) & (NOT_SELECTABLE | NOT_ATTACKABLE)
                or int(r.get("Faction") or 0) == FRIENDLY_FACTION)


# the Classic dungeons, one table (2026-12-08: dungeonruns.AREAS, DUNGEON_MAPS here, guide.CLASSIC_DUNGEONS and
# mobfarm.INSTANCES each listed them; all four are read from this): each one's area (Quests.lua's dungeon ids), its
# instance map (the game's map ids, the dump's creature.map) and the names the game's zone text gives it
DUNGEONS = ((2437, 389, ("Ragefire Chasm",)), (718, 43, ("Wailing Caverns",)),
            (1581, 36, ("The Deadmines", "Deadmines")), (209, 33, ("Shadowfang Keep",)),
            (719, 48, ("Blackfathom Deeps",)), (717, 34, ("The Stockade", "Stormwind Stockade")),
            (721, 90, ("Gnomeregan",)), (491, 47, ("Razorfen Kraul",)), (796, 189, ("Scarlet Monastery",)),
            (722, 129, ("Razorfen Downs",)), (1337, 70, ("Uldaman",)), (1176, 209, ("Zul'Farrak",)),
            (2100, 349, ("Maraudon",)), (1477, 109, ("Sunken Temple", "The Temple of Atal'Hakkar")),
            (1584, 230, ("Blackrock Depths",)),
            (1583, 229, ("Blackrock Spire", "Lower Blackrock Spire", "Upper Blackrock Spire")),
            (2557, 429, ("Dire Maul",)), (2057, 289, ("Scholomance",)), (2017, 329, ("Stratholme",)))
DUNGEON_MAPS = {area: m for area, m, _ in DUNGEONS}
ELITE_WINDOW = 2


def derive(path=None, prices: dict | None = None) -> dict:
    """GAME from the cmangos dump (classicdb.dump_path's when none given) and the release's price snapshot (its US
    prices, shipped_prices, when none given)"""
    from . import classicdb as C
    path = path or C.dump_path()
    prices = shipped_prices() if prices is None else prices
    data, cols = C._read(path, {"creature_template", "item_template", "player_classlevelstats", "player_levelstats",
                                "creature_loot_template", "reference_loot_template", "quest_template", "npc_vendor",
                                *C.SPAWN_TABLES})
    return derive_tables(data, cols, prices)


if __name__ == "__main__":   # (python -m wowgold.killtime [dump]: GAME, to paste below)
    import pprint
    import sys
    pprint.pprint(derive(sys.argv[1] if len(sys.argv) > 1 else None), width=118, sort_dicts=False)
