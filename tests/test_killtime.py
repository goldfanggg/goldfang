"""A kill's time from the game's numbers (wowgold.killtime, 2026-12-05): made-up mobs, gear and classes, then the
model's shape on the real tables."""
import pytest

from wowgold import killtime as KT
from wowgold import routetime as RT


# ------------------------------------------------------------------------------------------------ made-up game
def _flat_game(hp=1000.0, mob_dps=10.0, mob_armor=0.0, weapon=20.0, armor=0.0, stat=0.0, base=(500, 0, 0, 0, 0, 0, 0)):
    """the same numbers at every level"""
    at = lambda v: {k: v for k in KT.KNOTS}
    return {"mob": at((hp, mob_dps, mob_armor)), "weapon": {k: at(weapon) for k in ("1h", "2h", "ranged")},
            "armor": {k: at(armor) for k in ("cloth", "leather", "mail", "plate")}, "stat": at(stat),
            "base": {c: at(base) for c in KT.CLASSES}}


def test_a_fight_is_the_mobs_health_over_your_damage_and_the_rest_eats_back_what_it_cost(monkeypatch):
    # a made-up warrior at 10 (no talents yet): a 20-dps two-hander, attack power 3 a level - 20 = 10 (no strength),
    # a 1000-health mob with no armor hitting for 10 a second, no armor on you
    monkeypatch.setattr(KT, "BANDAGE", ((1, 1, 1000),))   # (a useless bandage: the bread alone)
    g = _flat_game()
    p = KT.parts(10, "WARRIOR", g)
    dps = 1.30 * (20 + 10 / 14)
    assert abs(p["dps"] - dps) < 1e-9
    assert abs(p["fight"] - 1000 / dps) < 1e-9
    assert abs(p["lost"] - p["fight"] * 10) < 1e-9                      # (in its face the whole fight)
    food = KT._tier(KT.FOOD, 10)                                         # (Freshly Baked Bread: 243 over 21 s)
    assert food == (5, 243, 21)
    assert abs(p["down"] - p["lost"] / (243 / 21)) < 1e-9 and p["drink"] == 0
    assert abs(p["kill"] - (p["fight"] + p["down"] + KT.LOOT_SECS + KT.SEARCH_SECS)) < 1e-9


def test_armor_cuts_physical_damage_but_not_spells():
    assert KT.armor_cut(0, 30) == 0
    assert abs(KT.armor_cut(1000, 10) - 1000 / (1000 + 400 + 850)) < 1e-12
    assert KT.armor_cut(10 ** 7, 1) == 0.75                              # (the game's cap)
    soft, hard = _flat_game(), _flat_game(mob_armor=3000.0)
    assert KT.parts(30, "WARRIOR", hard)["fight"] > KT.parts(30, "WARRIOR", soft)["fight"]
    assert KT.parts(30, "MAGE", hard)["fight"] == KT.parts(30, "MAGE", soft)["fight"]
    # and your own armor cuts what you lose
    assert KT.parts(30, "WARRIOR", _flat_game(armor=2000.0))["lost"] < KT.parts(30, "WARRIOR", soft)["lost"]


def test_a_casters_rest_is_drinking_and_a_pets_class_barely_eats():
    g = _flat_game()
    mage = KT.parts(30, "MAGE", g)
    assert mage["drink"] > mage["eat"] and mage["down"] == mage["drink"]
    nuke = KT._tier(KT.NUKE, 30)
    assert abs(mage["mana"] - 1000 * 0.85 / (nuke[1] / nuke[3])) < 1e-9
    hunter, warrior = KT.parts(30, "HUNTER", g), KT.parts(30, "WARRIOR", g)
    assert hunter["lost"] < warrior["lost"] / 5                          # (the pet holds it)


def test_a_bandage_comes_first_when_its_health_youre_waiting_on():
    g = _flat_game(mob_dps=30.0)
    with_band = KT.parts(40, "WARRIOR", g)
    assert with_band["bandage"] > 0 and with_band["down"] < with_band["eat"]
    band = KT._tier(KT.BANDAGE, 40)
    # (at most one a BANDAGE_CD: a kill shorter than a minute gets its share of one)
    share = min(1.0, with_band["kill"] / KT.BANDAGE_CD)
    assert with_band["bandage"] <= band[2] * share + 0.05


def test_talents_add_damage_from_10_to_60():
    g = _flat_game()
    at10, at35, at60 = (KT.parts(lv, "MAGE", g)["dps"] / (KT._tier(KT.NUKE, lv)[1] / KT._tier(KT.NUKE, lv)[2])
                        for lv in (10, 35, 60))
    assert abs(at10 - 1.0) < 1e-9 and abs(at35 - (1 + KT.TALENTS / 2)) < 1e-9 and abs(at60 - (1 + KT.TALENTS)) < 1e-9


def test_gear_stats_go_to_the_classes_own_stats():
    bare, geared = _flat_game(), _flat_game(stat=10.0)
    # (a warrior's gear strength is attack power; a mage's isn't)
    assert KT.parts(30, "WARRIOR", geared)["dps"] > KT.parts(30, "WARRIOR", bare)["dps"]
    assert KT.parts(30, "MAGE", geared)["dps"] == KT.parts(30, "MAGE", bare)["dps"]
    assert KT.parts(30, "MAGE", geared)["hp"] > KT.parts(30, "MAGE", bare)["hp"]   # (stamina)


def test_before_the_quests_give_greens_your_weapon_is_a_white_and_your_gear_has_no_stats():
    # (2026-12-07: the owner's kills at 5-14 took ~1.5 times the model's, which had a green in every slot from level 1)
    g = dict(_flat_game(weapon=20.0, stat=10.0), white={k: {j: 5.0 for j in KT.KNOTS} for k in ("1h", "2h", "ranged")},
             green={j: 0.0 for j in KT.KNOTS})
    allgreen = dict(g, green={j: 1.0 for j in KT.KNOTS})
    half = dict(g, green={j: 0.5 for j in KT.KNOTS})
    assert KT.weapon_dps("2h", 10, g) == 5.0 and KT.weapon_dps("2h", 10, allgreen) == 20.0
    assert KT.weapon_dps("2h", 10, half) == 12.5                       # (half the quests' gear green: half way)
    assert KT.weapon_dps("2h", 10, _flat_game()) == 20.0               # (no white table: the green's, as before)
    white, green = KT.parts(10, "WARRIOR", g), KT.parts(10, "WARRIOR", allgreen)
    assert white["dps"] < green["dps"] and white["hp"] < green["hp"]   # (a weaker weapon, and no stamina from gear)
    assert white["kill"] > green["kill"]
    # a caster's damage is its spells': only its gear's stats move
    assert KT.parts(10, "MAGE", g)["dps"] == KT.parts(10, "MAGE", allgreen)["dps"]
    assert KT.parts(10, "MAGE", g)["hp"] < KT.parts(10, "MAGE", allgreen)["hp"]


def test_the_quests_gear_is_white_to_9_and_green_from_20():
    # (the real tables: the dump's quest rewards)
    assert KT.green_share(5) < 0.1 and 0.2 < KT.green_share(10) < 0.5 and KT.green_share(20) > 0.95
    for kind in ("1h", "2h", "ranged"):
        assert KT.weapon_dps(kind, 7) < 0.6 * KT._between(KT.GAME["weapon"][kind], 7)
        for lv in (20, 30, 45, 60):
            assert abs(KT.weapon_dps(kind, lv) / KT._between(KT.GAME["weapon"][kind], lv) - 1) < 0.02, (kind, lv)
    # a melee class's kill at 5-14 slower than with greens from 1, from 20 the same
    flat = dict(KT.GAME)
    flat.pop("green")
    for lv in (7, 12):
        assert KT.parts(lv, "WARRIOR")["kill"] > 1.1 * KT.parts(lv, "WARRIOR", flat)["kill"]
    for lv in (25, 40, 60):
        assert abs(KT.parts(lv, "WARRIOR")["kill"] / KT.parts(lv, "WARRIOR", flat)["kill"] - 1) < 0.02


# ------------------------------------------------------------------------------------------------ from the dump
def _table(cols, *rows):
    return [[str(r.get(c, 0)) for c in cols] for r in rows]


def test_derive_takes_the_spawned_normal_mobs_and_the_green_gear():
    ct = ["Entry", "MinLevel", "MaxLevel", "Rank", "Civilian", "NpcFlags", "MinLevelHealth", "MaxLevelHealth",
          "MinMeleeDmg", "MaxMeleeDmg", "MeleeBaseAttackTime", "Armor"]
    mobs = _table(ct,
                  dict(Entry=1, MinLevel=10, MaxLevel=10, MinLevelHealth=200, MaxLevelHealth=200, MinMeleeDmg=10,
                       MaxMeleeDmg=20, MeleeBaseAttackTime=2000, Armor=500),
                  dict(Entry=2, MinLevel=9, MaxLevel=11, MinLevelHealth=100, MaxLevelHealth=300, MinMeleeDmg=4,
                       MaxMeleeDmg=4, MeleeBaseAttackTime=1000, Armor=100),
                  dict(Entry=3, MinLevel=10, MaxLevel=10, Rank=1, MinLevelHealth=9999, MaxLevelHealth=9999),   # (elite)
                  dict(Entry=4, MinLevel=10, MaxLevel=10, NpcFlags=2, MinLevelHealth=9999, MaxLevelHealth=9999),  # (a quest giver)
                  dict(Entry=5, MinLevel=10, MaxLevel=10, MinLevelHealth=9999, MaxLevelHealth=9999))   # (never spawned)
    spawns = _table(["id", "map"], *([dict(id=1, map=0)] * 3 + [dict(id=2, map=1)] * 2 + [dict(id=3, map=0),
                                     dict(id=4, map=0), dict(id=5, map=571)]))
    it = ["entry", "class", "subclass", "Quality", "RequiredLevel", "InventoryType", "delay", "dmg_min1", "dmg_max1",
          "armor", "RandomProperty"] + [f"stat_{k}{i}" for i in range(1, 11) for k in ("type", "value")]
    items = _table(it,
                   dict(entry=10, **{"class": 2}, subclass=1, Quality=2, RequiredLevel=8, delay=3000, dmg_min1=20,
                        dmg_max1=40),                                                   # (a 2H axe: 10 dps)
                   dict(entry=11, **{"class": 2}, subclass=1, Quality=1, RequiredLevel=8, delay=3000, dmg_min1=90,
                        dmg_max1=90),                                                   # (white: not counted)
                   dict(entry=12, **{"class": 4}, subclass=3, Quality=2, RequiredLevel=9, InventoryType=5, armor=150,
                        stat_type1=4, stat_value1=3, stat_type2=7, stat_value2=2),      # (a mail chest, 5 stat points)
                   dict(entry=13, **{"class": 4}, subclass=3, Quality=2, RequiredLevel=10, InventoryType=7, armor=120,
                        RandomProperty=5, stat_type1=4, stat_value1=50))                # (mail legs; its stats roll)
    pcs = _table(["class", "level", "basehp", "basemana"], dict(**{"class": 1}, level=10, basehp=200, basemana=0))
    pls = _table(["race", "class", "level", "str", "agi", "sta", "inte", "spi"],
                 dict(race=1, **{"class": 1}, level=10, str=30, agi=20, sta=30, inte=20, spi=20),
                 dict(race=2, **{"class": 1}, level=10, str=34, agi=20, sta=34, inte=20, spi=20))
    g = KT.derive_tables(
        {"creature_template": mobs, "creature": spawns, "item_template": items, "player_classlevelstats": pcs,
         "player_levelstats": pls},
        {"creature_template": ct, "creature": ["id", "map"], "item_template": it,
         "player_classlevelstats": ["class", "level", "basehp", "basemana"],
         "player_levelstats": ["race", "class", "level", "str", "agi", "sta", "inte", "spi"]})
    # level 10: mob 1 (200 health, 7.5 dps, 500 armor) spawned 3 times, mob 2 at the middle of its range (200, 4, 100)
    # twice; the elite, the quest giver and the unspawned left out: the spawn-weighted medians
    assert g["mob"][10] == (200.0, 7.5, 500.0)
    assert g["weapon"]["2h"][10] == 10.0
    assert g["armor"]["mail"][10] == 270                                  # (chest and legs summed, the slots' medians)
    assert g["stat"][10] == 5.0                                           # (the rolled piece left out)
    # (base health: the class's plus the average race's stamina, 32: 20 + 12 * 10)
    assert g["base"]["WARRIOR"][10][0] == 200 + 20 + 120 and g["base"]["WARRIOR"][10][2] == 32.0
    assert "green" not in g and "white" not in g                       # (no quests or vendors: none)


def test_derive_takes_the_quests_gear_rewards_and_the_white_weapons_you_can_have():
    it = ["entry", "class", "subclass", "Quality", "RequiredLevel", "ItemLevel", "InventoryType", "delay", "dmg_min1",
          "dmg_max1", "armor", "RandomProperty"]
    items = _table(it,
                   dict(entry=1, **{"class": 2}, subclass=1, Quality=1, ItemLevel=8, delay=2000, dmg_min1=4, dmg_max1=8),
                   dict(entry=2, **{"class": 2}, subclass=1, Quality=1, ItemLevel=9, delay=2000, dmg_min1=6, dmg_max1=10),
                   dict(entry=3, **{"class": 2}, subclass=1, Quality=2, RequiredLevel=8, ItemLevel=10, delay=2000,
                        dmg_min1=10, dmg_max1=14),
                   dict(entry=4, **{"class": 4}, subclass=2, Quality=2, ItemLevel=10, InventoryType=5, armor=50),
                   dict(entry=5, **{"class": 2}, subclass=1, Quality=1, ItemLevel=9, delay=2000, dmg_min1=90,
                        dmg_max1=90),                                   # (a white no quest or vendor gives)
                   dict(entry=6, **{"class": 2}, subclass=1, Quality=1, ItemLevel=2, delay=3000, dmg_min1=3,
                        dmg_max1=3))                                    # (the starting kit: item level 2)
    qt = ["entry", "QuestLevel"] + list(KT.REWARD_FIELDS)
    quests = _table(qt, dict(entry=100, QuestLevel=8, RewChoiceItemId1=1, RewChoiceItemId2=3),
                    dict(entry=101, QuestLevel=9, RewItemId1=4), dict(entry=102, QuestLevel=9, RewItemId1=2))
    g = KT.derive_tables({"item_template": items, "quest_template": quests, "npc_vendor": []},
                         {"item_template": it, "quest_template": qt, "npc_vendor": ["entry", "item"]})
    # level 10's window (6-10): four gear rewards, two of them green; the whites the quests give, 3 and 4 a second
    assert g["green"][10] == 0.5 and g["green"][60] == 0.5               # (a knot with none: the nearest's below)
    assert g["white"]["2h"][10] == 3.5 and g["white"]["2h"][1] == 1.0    # (at 1, the starting kit's)


# ------------------------------------------------------------------------------------------------ the real tables
def test_a_kill_takes_longer_as_you_level_for_every_class():
    for c in KT.CLASSES:
        secs = [KT.kill_time(lv, c) for lv in range(1, 61)]
        assert secs[-1] > 1.8 * secs[0], c
        # (food, water and bandage tiers make dips at the levels they come: a caster's kill holds about level from 35 to
        # 55, Morning Glory Dew at 45 drinking half as much again as Moonberry Juice; each ten levels' average rises,
        # and level for level ten on for those who don't drink, from 12: the quests' greens coming in from 10 to 20 make a
        # hunter's kill, its bow most of its damage, about as quick at 18-21 as at 8-11, 2026-12-07)
        bands = [sum(secs[i:i + 10]) for i in range(0, 60, 10)]
        assert bands == sorted(bands) and len(set(bands)) == 6, c
        if KT.CLASSES[c]["spells"] < 0.5:
            assert all(secs[i + 10] > secs[i] for i in range(11, 50)), c
        assert all(15 < s < 130 for s in secs), c


def test_classes_differ_where_the_game_says_they_do():
    # hunters and warlocks (a pet holds the mob) are quicker than warriors from the 20s, warriors rest on bread and
    # bandages, casters on water
    for lv in (30, 45, 59):
        w, h, lock = (KT.kill_time(lv, c) for c in ("WARRIOR", "HUNTER", "WARLOCK"))
        assert h < w and lock < w, lv
    assert KT.parts(50, "WARRIOR")["eat"] > KT.parts(50, "HUNTER")["eat"] * 5
    assert KT.parts(50, "MAGE")["down"] == KT.parts(50, "MAGE")["drink"]


def test_the_average_class_is_the_builders_and_routetime_goes_by_the_model():
    for lv in (5, 25, 45, 60):
        avg = sum(KT.kill_time(lv, c) for c in KT.CLASSES) / len(KT.CLASSES)
        assert abs(KT.kill_time(lv) - avg) < 1e-9
        assert RT.kill_time(lv) == KT.kill_time(lv) and RT.kill_time(lv, cls="ROGUE") == KT.kill_time(lv, "ROGUE")
    assert RT.kill_time(None) == RT.KILL_SECS
    assert RT.kill_time(50, RT.KILL_PACE) == 55                           # (the old curve, by its points)
    assert RT.SEARCH_SECS == KT.SEARCH_SECS


def test_measured_pace_needs_enough_characters_behind_it():
    # (2026-12-07: one character's play isn't a class's pace; a row that doesn't say how many isn't used)
    try:
        rows = [{"cls": "WARRIOR", "band": 10, "mean": 45.0, "median": 40.0, "chars": 1},
                {"cls": "WARRIOR", "band": 20, "mean": 36.0, "median": 31.0, "chars": KT.MIN_CHARACTERS},
                {"cls": "MAGE", "band": 20, "mean": 30.0, "median": 28.0, "installs": KT.MIN_CHARACTERS},
                {"cls": "ROGUE", "band": 20, "mean": 30.0, "median": 28.0}]
        assert KT.use_measured(rows) == {("WARRIOR", 20): 36.0, ("MAGE", 20): 30.0}
        assert KT.kill_time(12, "WARRIOR") == KT.parts(12, "WARRIOR")["kill"]          # (one character: the model)
        assert KT.use_measured(rows, min_characters=1)[("WARRIOR", 10)] == 45.0
    finally:
        KT.use_measured([])


def test_measured_pace_wins_where_it_has_the_class_and_band():
    try:
        rows = [{"cls": "warrior", "band": 40, "kills": 500, "installs": 4, "mean": 71.0, "median": 60.0},
                {"cls": "MAGE", "band": 5}]                                # (no figure: skipped)
        assert KT.use_measured(rows) == {("WARRIOR", 40): 71.0}
        assert KT.kill_time(42, "WARRIOR") == 71.0 and RT.kill_time(44, cls="WARRIOR") == 71.0
        assert KT.kill_time(45, "WARRIOR") == KT.parts(45, "WARRIOR")["kill"]       # (another band: the model)
        assert KT.kill_time(42, "HUNTER") == KT.parts(42, "HUNTER")["kill"]          # (another class)
        assert KT.kill_time(42) != 71.0                                              # (the builder's average: the model)
        KT.use_measured(rows, field="median")
        assert KT.kill_time(40, "WARRIOR") == 60.0
    finally:
        KT.use_measured([])
    assert KT.MEASURED == {}


@pytest.mark.skipif(KT.__dict__.get("GAME") is None, reason="no table")
def test_the_tables_have_every_knot():
    for part in ("mob", "stat"):
        assert sorted(KT.GAME[part]) == list(KT.KNOTS)
    for kind in ("1h", "2h", "ranged"):
        assert sorted(KT.GAME["weapon"][kind]) == list(KT.KNOTS)
    assert set(KT.GAME["base"]) == set(KT.CLASSES) == set(KT.CLASS_IDS)
    assert sorted(KT.GAME["elite"]) == sorted(KT.GAME["loot"]) == list(KT.KNOTS)


# ------------------------------------------------------------------------------------------------ elites and groups
def test_an_elite_has_the_games_health_and_damage_over_a_normal_mob_and_pays_double():
    # (2026-12-06: group quests' elites had been killed at a normal mob's time and pay)
    g = dict(_flat_game(), elite={k: (2.5, 5.0) for k in KT.KNOTS})
    normal, elite = KT.parts(30, "WARRIOR", g), KT.parts(30, "WARRIOR", g, elite=True)
    assert abs(elite["mob_hp"] - 2.5 * normal["mob_hp"]) < 1e-9 and abs(elite["fight"] - 2.5 * normal["fight"]) < 1e-9
    assert abs(elite["taken"] - 2.5 * 5.0 * normal["taken"]) < 1e-6        # (twice and a half as long, five times as hard)
    assert KT.xp_share(True) == KT.ELITE_XP == 2.0 and KT.xp_share() == 1.0


def test_in_a_group_the_fight_and_its_cost_are_shared_and_the_xp_split_as_the_game_splits_it():
    g = _flat_game()
    solo, duo, five = (KT.parts(30, "MAGE", g, group=n) for n in (1, 2, 5))
    # (a fifth as long, so a fifth of the hits, and those shared five ways)
    assert abs(duo["fight"] - solo["fight"] / 2) < 1e-9 and abs(five["lost"] - solo["lost"] / 25) < 1e-9
    assert duo["kill"] < solo["kill"]
    assert KT.xp_share(group=2) == 0.5 and abs(KT.xp_share(group=5) - 1.4 / 5) < 1e-12   # (the game's group bonus)
    assert abs(KT.xp_share(True, 3) - 2 * 1.166 / 3) < 1e-12


def test_an_elite_of_your_level_kills_a_warrior_alone_but_not_a_hunter_or_a_group():
    # (the real tables: an elite hits about five times as hard; a pet holds it for a hunter)
    for lv in (30, 45, 55):
        assert not KT.survives(lv, "WARRIOR") and KT.survives(lv, "HUNTER") and KT.survives(lv, "WARRIOR", group=3)
        under = KT.parts(lv, "WARRIOR", elite=True, mob=lv - 10)              # (one well under you: less of a fight)
        assert under["taken"] < KT.parts(lv, "WARRIOR", elite=True)["taken"] / 2
        assert KT.kill_time(lv, "WARRIOR", elite=True) > 3 * KT.kill_time(lv, "WARRIOR")
        assert KT.kill_time(lv, "WARRIOR", group=2) < KT.kill_time(lv, "WARRIOR")


def test_a_kills_loot_and_the_dungeons_come_from_the_game_data():
    assert KT.loot(10) < KT.loot(30) < KT.loot(50)                            # (coin and vendor value, rising)
    assert abs(KT.loot(50) - KT.GAME["loot"][50]) < 1e-9 and KT.loot(50, {}) == 0
    assert set(KT.GAME["dungeon"]) == set(KT.DUNGEON_MAPS)
    for spawns, lvl, elite, health, weights in KT.GAME["dungeon"].values():
        assert spawns > 20 and 10 < lvl < 61 and 0 < elite <= 1 and health > spawns * 200
        # (each spawn's XP weight: 1 a normal mob, ELITE_XP an elite, a boss twice that; spread over its levels)
        assert spawns * 0.9 < sum(w for _, w in weights) <= spawns * KT.ELITE_XP * 2
        assert all(5 < lv <= 63 for lv, _ in weights)
    # (2026-12-07: the spawns whose creature their spawn group picks, missed before: the Stockade had 28 of them counted)
    assert KT.GAME["dungeon"][717][0] > 100 and KT.GAME["dungeon"][1176][0] > 250


def test_derive_counts_a_dungeons_mobs_by_the_games_xp_rules():
    # (2026-12-07, the owner's runs gave twice the model's XP an hour): a dungeon's spawns with their creature chosen by
    # the spawn (creature_spawn_entry: each of its creatures a part) or its spawn group; an elite ELITE_XP a normal's, a
    # boss's ExperienceMultiplier on top, a rare (rank 4) not elite (the game's IsElite); triggers and civilians out
    ct = ["Entry", "MinLevel", "MaxLevel", "Rank", "Civilian", "NpcFlags", "MinLevelHealth", "MaxLevelHealth",
          "MinMeleeDmg", "MaxMeleeDmg", "MeleeBaseAttackTime", "Armor", "ExperienceMultiplier", "UnitFlags", "CreatureType"]
    mob = dict(MinLevelHealth=500, MaxLevelHealth=500, MinMeleeDmg=10, MaxMeleeDmg=10, MeleeBaseAttackTime=2000,
               ExperienceMultiplier=1)
    mobs = _table(ct, dict(mob, Entry=1, MinLevel=14, MaxLevel=14),                        # normal
                  dict(mob, Entry=2, MinLevel=14, MaxLevel=15, Rank=1),                     # elite, two levels
                  dict(mob, Entry=3, MinLevel=16, MaxLevel=16, Rank=1, ExperienceMultiplier=2),   # a boss
                  dict(mob, Entry=4, MinLevel=14, MaxLevel=14, Rank=4),                     # a rare: not elite
                  dict(mob, Entry=5, MinLevel=14, MaxLevel=14, UnitFlags=KT.NOT_SELECTABLE),  # a trigger
                  dict(mob, Entry=6, MinLevel=14, MaxLevel=14, Civilian=1))
    m = KT.DUNGEON_MAPS[2437]
    sc = ["guid", "id", "map"]
    spawns = _table(sc, *(dict(guid=g, id=e, map=m) for g, e in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6))),
                    dict(guid=7, id=0, map=m), dict(guid=8, id=0, map=m), dict(guid=9, id=0, map=m))
    data = {"creature_template": mobs, "creature": spawns,
            "creature_spawn_entry": _table(["guid", "entry"], dict(guid=7, entry=1), dict(guid=7, entry=2)),
            "spawn_group_spawn": _table(["Id", "Guid"], dict(Id=50, Guid=8)),
            "spawn_group_entry": _table(["Id", "Entry"], dict(Id=50, Entry=2))}
    cols = {"creature_template": ct, "creature": sc, "creature_spawn_entry": ["guid", "entry"],
            "spawn_group_spawn": ["Id", "Guid"], "spawn_group_entry": ["Id", "Entry"]}
    spawned, mid, elite, health, weights = KT.derive_tables(data, cols)["dungeon"][2437]
    # (6: the normal, the elite, the boss, the rare, guid 7 (half normal, half elite), guid 8 (the group's elite);
    # guid 9 has no creature, the trigger and the civilian don't count)
    assert spawned == 6 and health == 6 * 500 and elite == round(3.5 / 6, 2)
    w = dict(weights)
    assert w[14] == pytest.approx(1 + 1 + 0.5 + (0.5 * 2 + 2 * 2) / 2)   # (normal, rare, half of 7, the elites' 14)
    assert w[15] == pytest.approx((0.5 * 2 + 2 * 2) / 2) and w[16] == pytest.approx(2 * 2)


def test_derive_finds_the_elites_over_the_normal_mobs():
    ct = ["Entry", "MinLevel", "MaxLevel", "Rank", "Civilian", "NpcFlags", "MinLevelHealth", "MaxLevelHealth",
          "MinMeleeDmg", "MaxMeleeDmg", "MeleeBaseAttackTime", "Armor"]
    mobs = _table(ct, dict(Entry=1, MinLevel=10, MaxLevel=10, MinLevelHealth=200, MaxLevelHealth=200, MinMeleeDmg=10,
                           MaxMeleeDmg=10, MeleeBaseAttackTime=2000),
                  dict(Entry=3, MinLevel=10, MaxLevel=10, Rank=1, MinLevelHealth=500, MaxLevelHealth=500, MinMeleeDmg=50,
                       MaxMeleeDmg=50, MeleeBaseAttackTime=2000))
    spawns = _table(["id", "map"], dict(id=1, map=0), dict(id=3, map=1))
    g = KT.derive_tables({"creature_template": mobs, "creature": spawns},
                         {"creature_template": ct, "creature": ["id", "map"]})
    assert g["elite"][10] == (2.5, 5.0) and g["elite"][1] == g["elite"][10]   # (a knot with none: the nearest's)


def test_your_own_regeneration_shortens_the_rest():
    # (2026-12-06: the game's out-of-combat regeneration from spirit, left out before; a warrior's 1.26 a spirit - 22.6
    # a 2-second tick, a mage's mana a quarter of its spirit + 12.5, only after the five-second rule)
    assert KT.regen("WARRIOR", 40) == ((1.26 * 40 - 22.6) / 2, 0.0) and KT.regen("WARRIOR", 10) == (0.0, 0.0)
    assert KT.regen("MAGE", 60) == ((0.11 * 60 + 1.0) / 2, (60 / 4 + 12.5) / 2)
    spirited = _flat_game(base=(500, 0, 0, 0, 0, 0, 60))
    assert KT.parts(30, "WARRIOR", spirited)["down"] < KT.parts(30, "WARRIOR", _flat_game())["down"]


# ------------------------------------------------------------------------------------------------ the drops posted
def test_posting_the_drops_that_sell_brings_more_than_vendoring_them():
    # (2026-12-14, GAME["loot_ah"]: the release's US price snapshot less the AH's cut, each drop at the better of the two)
    assert sorted(KT.GAME["loot_ah"]) == list(KT.KNOTS)
    assert all(KT.GAME["loot_ah"][k] >= KT.GAME["loot"][k] for k in KT.KNOTS)
    assert any(KT.GAME["loot_ah"][k] > KT.GAME["loot"][k] * 1.2 for k in (20, 25, 30, 35, 40))
    try:
        assert KT.use_loot("ah") == "loot_ah" and abs(KT.loot(40) - KT.GAME["loot_ah"][40]) < 1e-9
        assert KT.loot(40, {"loot": {k: 7 for k in KT.KNOTS}}) == 7      # (a game with no AH table: the vendor one)
    finally:
        KT.use_loot("vendor")
    assert abs(KT.loot(40) - KT.GAME["loot"][40]) < 1e-9


def test_derive_posts_only_the_tradeable_drops_that_sell():
    ct = ["Entry", "MinLevel", "MaxLevel", "Rank", "Civilian", "NpcFlags", "MinLevelHealth", "MaxLevelHealth",
          "MinMeleeDmg", "MaxMeleeDmg", "MeleeBaseAttackTime", "Armor", "LootId", "MinLootGold", "MaxLootGold"]
    mobs = _table(ct, dict(Entry=1, MinLevel=30, MaxLevel=30, MinLevelHealth=1000, MaxLevelHealth=1000, MinMeleeDmg=20,
                           MaxMeleeDmg=20, MeleeBaseAttackTime=2000, LootId=1, MinLootGold=40, MaxLootGold=60))
    spawns = _table(["id", "map"], dict(id=1, map=0))
    it = ["entry", "class", "subclass", "Quality", "RequiredLevel", "ItemLevel", "InventoryType", "SellPrice",
          "bonding"]
    items = _table(it, dict(entry=100, **{"class": 7}, SellPrice=10),               # (cloth: sells, 200 posted)
                   dict(entry=101, **{"class": 2}, SellPrice=50, bonding=1),        # (bound on pickup)
                   dict(entry=102, **{"class": 12}, SellPrice=0, bonding=4),        # (a quest item)
                   dict(entry=103, **{"class": 7}, SellPrice=10),                   # (seldom sells: vendored)
                   dict(entry=104, **{"class": 7}, SellPrice=300))                  # (the vendor pays more)
    drops = [[1, i, 50, 0, 1, 1] for i in (100, 101, 102, 103, 104)]                # (each half the kills, one of it)
    prices = {100: (200, 50.0), 101: (5000, 9.0), 102: (900, 9.0), 103: (5000, 0.5), 104: (100, 9.0)}
    data = {"creature_template": mobs, "creature": spawns, "item_template": items, "creature_loot_template": drops,
            "reference_loot_template": []}
    cols = {"creature_template": ct, "creature": ["id", "map"], "item_template": it}
    g = KT.derive_tables(data, cols, prices)
    vendor = 50 + 0.5 * (10 + 50 + 0 + 10 + 300)
    assert g["loot"][30] == round(vendor)
    assert g["loot_ah"][30] == round(vendor + 0.5 * (200 * (1 - KT.AH_CUT) - 10))   # (only the cloth posted)
    assert "loot_ah" not in KT.derive_tables(data, cols)                          # (no prices: no AH table)


def test_the_shipped_snapshot_reads_back_as_written(tmp_path):
    from wowgold import pricesnapshot as PS
    f = tmp_path / "PricesShipped.lua"
    f.write_text(PS.HEADER + "local _, ns = ...\nns.pricesShipped = {\n\tat = 1,\n"
                 + f"\tus = function() return {PS.packed({2589: '120,,120,8.0', 2592: '500,,,0.5'})} end,\n"
                 + f"\teu = function() return {PS.packed({2589: '90,,90,6.0'})} end,\n}}\n", encoding="utf-8")
    assert PS.read(f) == {2589: (120, 120, 8.0), 2592: (500, None, 0.5)}
    assert PS.read(f, "eu") == {2589: (90, 90, 6.0)} and PS.read(f, "kr") == {} and PS.read(tmp_path / "no") == {}
    assert KT.shipped_prices(f) == {2589: (120, 8.0)}                            # (a sale price only)


# ------------------------------------------------------------------------------------------------ the class quests' kit
def test_a_tool_no_class_quest_has_taught_you_slows_your_kills():
    # 2026-12-16, the owner: class quests "increase leveling speed overall due to extra skills or gear. Maybe this isn't
    # picked up in the simulation": the K of each class is the kit with its class quests done; without them it's less
    none = lambda cls: (KT.kit_lack(cls, set()), 0.0)
    assert KT.kill_time(12, "HUNTER", kit=none("HUNTER")) > 1.5 * KT.kill_time(12, "HUNTER")      # (no pet)
    assert KT.kill_time(12, "WARLOCK", kit=none("WARLOCK")) > KT.kill_time(12, "WARLOCK")         # (the imp only)
    assert KT.kill_time(25, "SHAMAN", kit=none("SHAMAN")) > KT.kill_time(25, "SHAMAN")            # (no totems)
    # a tool counts only from the level it's had at: Call of Water at 20, a druid's bear form 10 to 20
    assert KT.kill_time(15, "SHAMAN", kit=(frozenset({"water"}), 0.0)) == KT.kill_time(15, "SHAMAN")
    assert KT.kill_time(15, "DRUID", kit=none("DRUID")) > KT.kill_time(15, "DRUID")
    assert KT.kill_time(25, "DRUID", kit=none("DRUID")) == KT.kill_time(25, "DRUID")              # (Cat Form, trained)
    # handed in, the tool's yours: the quests that teach it, any one of them
    assert KT.kit_lack("HUNTER", {6082}) == frozenset() and KT.kit_lack("HUNTER", {6083}) == frozenset({"pet"})
    assert KT.kit_lack("MAGE", set()) == frozenset()                                              # (none of a mage's)
    # no kit given: the whole kit, as the route builder has it (the classes' average)
    assert KT.kill_time(12, "HUNTER", kit=None) == KT.kill_time(12, "HUNTER", kit=(frozenset(), 0.0))
    assert KT.kill_time(12, None, kit=none("HUNTER")) == KT.kill_time(12)


def test_a_class_quest_weapon_counts_till_the_greens_pass_it():
    assert KT.kit_weapon("PALADIN", {1806}) == 25.6 and KT.kit_weapon("PALADIN", set()) == 0.0
    assert KT.kit_weapon("WARRIOR", {1806}) == 0.0                                                # (not a warrior's)
    fist = (frozenset(), KT.kit_weapon("PALADIN", {1806}))
    assert KT.kill_time(22, "PALADIN", kit=fist) < 0.9 * KT.kill_time(22, "PALADIN")             # (Verigan's Fist)
    assert KT.kill_time(40, "PALADIN", kit=fist) == KT.kill_time(40, "PALADIN")                  # (a green's better by 40)
    # and a weapon is a melee class's: a mage's kill isn't its staff's
    assert KT.kill_time(22, "MAGE", kit=(frozenset(), 40.0)) == KT.kill_time(22, "MAGE")


def test_routetime_passes_the_kit_on():
    lack = (KT.kit_lack("HUNTER", set()), 0.0)
    assert RT.kill_time(12, None, "HUNTER", kit=lack) == KT.kill_time(12, "HUNTER", kit=lack)
    assert RT.kill_time(12, RT.KILL_PACE, "HUNTER", kit=lack) > RT.kill_time(12, RT.KILL_PACE, "HUNTER")


def test_the_key_class_quests_are_the_tools_worth_the_trip():
    # 2026-12-16, the play-through: every class quest first was 2 to 7 h slower to 60 for warlocks, paladins and the
    # Alliance's warriors; the tools that matter first (a pet, the voidwalker, the totems, bear form, poisons), each
    # class equal or quicker (a shaman 3.4 to 5.2 h), Berserker Stance's 3% and the weapons left to the route's order
    key = KT.key_quests()
    assert {6082, 1471, 1518, 1527, 96, 6001, 2480, 1498} <= key            # (pet, voidwalker, totems, bear, poisons, stance)
    assert 1719 not in key and 1531 not in key                               # (Berserker Stance 3%, Grace of Air 2%)
    assert not set(KT.CLASS_WEAPONS) & key                                   # (the weapons: the route's order)
    assert KT.key_tool(dict(k=0.96)) and not KT.key_tool(dict(k=0.97)) and KT.key_tool(dict(expose=0.6))


def test_the_key_class_quests_ship_with_the_quests_before_them():
    from wowgold import questdb as QD
    quests = {6083: {"next": 6082}, 6082: {"pre1": [6083]}, 6081: {"pre1": [6082]},        # (Taming the Beast's chain)
              100: {}, 96: {"pre1": [100]}, 5: {"pre": [-3]}}
    assert QD.class_key(quests) == {6083, 6082, 100, 96}                     # (not after it, nor an unknown quest)
