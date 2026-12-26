"""Gathering while you level (wowgold.gathersim, the play-through's GF_GATHER, 2026-12-14): the game's rules, made-up
dump rows, and a made-up character skinning and gathering."""
import pytest

from wowgold import gathersim as GS


def test_skinning_a_mob_needs_the_games_three_bands():
    assert [GS.skin_need(lv) for lv in (1, 5, 10)] == [1, 1, 1]
    assert [GS.skin_need(lv) for lv in (11, 14, 20)] == [10, 40, 100]
    assert [GS.skin_need(lv) for lv in (21, 40, 60)] == [105, 200, 300]


def test_a_skill_point_comes_always_then_three_in_four_then_one_in_four_then_never():
    need = 100
    assert GS.gain_chance(100, need) == GS.gain_chance(124, need) == 1.0       # (orange)
    assert GS.gain_chance(125, need) == GS.gain_chance(149, need) == 0.75      # (yellow)
    assert GS.gain_chance(150, need) == GS.gain_chance(199, need) == 0.25      # (green)
    assert GS.gain_chance(200, need) == 0.0                                    # (gray)


def test_a_node_near_your_skill_fails_now_and_then_one_under_it_never_gathers():
    assert GS.fail_chance(64, 65) == 1.0
    assert GS.fail_chance(65, 65) == pytest.approx(25 / 63)                    # (a roll of 40 to 102: 40 to 64 fail)
    assert GS.fail_chance(80, 65) == pytest.approx(10 / 63)
    assert GS.fail_chance(90, 65) == GS.fail_chance(200, 65) == 0.0


def test_gf_gather_takes_two_professions_at_most_by_their_names():
    assert GS.parse("skinning, Mining") == ["Skinning", "Mining"]
    assert GS.parse("Mining+Herbalism") == ["Mining", "Herbalism"]
    assert GS.parse("") == [] and GS.parse(None) == []
    with pytest.raises(ValueError):
        GS.parse("Skinning,Mining,Herbalism")
    with pytest.raises(ValueError):
        GS.parse("Fishing")


def test_a_skin_and_a_node_are_worth_their_loot_at_the_better_of_the_vendor_and_the_auction_house():
    cols = {"creature_template": ["Entry", "MinLevel", "MaxLevel", "Rank", "SkinningLootId", "Civilian", "NpcFlags",
                                  "CreatureType", "LootId"],
            "skinning_loot_template": ["entry", "item", "ChanceOrQuestChance", "groupid", "mincountOrRef", "maxcount"],
            "item_template": ["entry", "SellPrice", "stackable", "class", "bonding", "name"],
            "gameobject_template": ["entry", "name", "type", "data1", "data4", "data5"],
            "gameobject_loot_template": ["entry", "item", "ChanceOrQuestChance", "groupid", "mincountOrRef", "maxcount"],
            "gameobject": ["guid", "id", "map", "spawntimesecsmin", "spawntimesecsmax"]}
    data = {"creature_template": [("1", "20", "22", "0", "7", "0", "0", "1", "0"),       # (a wolf: skinnable)
                                  ("2", "20", "20", "0", "0", "0", "0", "7", "0")],      # (a bandit: not)
            "skinning_loot_template": [("7", "2318", "100", "0", "1", "1"), ("7", "2934", "50", "0", "2", "2")],
            "item_template": [("2318", "15", "20", "7", "0", "Light Leather"), ("2934", "1", "20", "7", "0", "Scraps"),
                              ("2770", "5", "10", "7", "0", "Copper Ore"), ("2835", "2", "20", "7", "0", "Rough Stone")],
            "gameobject_template": [("1731", "Copper Vein", "3", "38", "2", "4")],
            "gameobject_loot_template": [("38", "2770", "100", "0", "1", "1"), ("38", "2835", "50", "0", "1", "1")],
            "gameobject": [("1", "1731", "0", "300", "700"), ("9", "1731", "0", "60", "60")]}
    prices = {2318: (100, 50.0), 2770: (60, 0.5)}           # (leather sells; ore seldom does: the vendor's for it)
    T = GS.derive_tables(data, cols, prices, nodes=[(1, "Copper Vein", 0, 10.0, 20.0, 0.5), (2, "Copper Vein", 30, 0, 0, 1)])
    assert T["npc"] == {1: [21.0, pytest.approx(100 * 0.95 + 0.5 * 2 * 1), pytest.approx(1 / 20 + 1 / 20)]}
    letter, skill, uses, copper, slots = T["kind"]["Copper Vein"]
    assert (letter, skill, uses) == ("M", 1, 3.0) and copper == pytest.approx(5 + 0.5 * 2)
    assert slots == pytest.approx(1 / 10 + 0.5 / 20)
    assert T["nodes"] == [[0, 10.0, 20.0, 0.5, "Copper Vein"]]     # (an instance's spawn left out)
    assert T["respawn"] == 500                                     # (the node spawns': 5 to 11 minutes, not another's)
    # a herb gives twice Classic's since Forever's hotfix of 2026-12-17, a scarce one the same as before
    data["gameobject_template"] = [("1617", "Silverleaf", "3", "39", "1", "1"), ("1628", "Grave Moss", "3", "39", "1", "1")]
    data["gameobject_loot_template"] = [("39", "2770", "100", "0", "1", "1")]
    kind = GS.derive_tables(data, cols, prices, nodes=[])["kind"]
    assert kind["Silverleaf"][3] == pytest.approx(10) and kind["Grave Moss"][3] == pytest.approx(5)


def _tables(**kw):
    T = {"npc": {"1": [21.0, 100.0, 0.1], "3": [40.0, 400.0, 0.1]},
         "level": {"30": [10.0, 20.0, 10 * 200.0, 1.0], "29": [0, 0, 0, 0], "31": [0, 0, 0, 0]},
         "kind": {"Copper Vein": ["M", 1, 3.0, 50.0, 0.1], "Iron Deposit": ["M", 125, 3.0, 600.0, 0.1],
                  "Peacebloom": ["H", 1, 1.0, 80.0, 0.05]},
         "nodes": [[0, 0.0, 30.0, 1.0, "Copper Vein"], [0, 500.0, 80.0, 1.0, "Copper Vein"],
                   [0, 1000.0, 10.0, 1.0, "Iron Deposit"], [0, 1500.0, 0.0, 1.0, "Peacebloom"]],
         "respawn": 600}
    T.update(kw)
    return T


def _gatherer(profs, skill=None, **kw):
    G = GS.Gatherer(profs, _tables(), free=1.0, detour=50.0, pace=False, **kw)
    G.train(1, 10 ** 6, False)
    for p, v in (skill or {}).items():
        G.skill[p] = v
        G.rank[p] = 3
    return G


def test_the_kills_of_skinnable_mobs_are_skinned_where_your_skill_reaches():
    G = _gatherer(["Skinning"], {"Skinning": 110.0})
    copper, secs, slots = G.skins(21, 10, {1: 6, 2: 4})            # (6 wolves, 4 bandits: 6 skins)
    assert copper == pytest.approx(600) and secs == pytest.approx(6 * GS.SKIN_SECS) and slots == pytest.approx(0.6)
    assert G.skill["Skinning"] == pytest.approx(116)               # (orange: a point each)
    assert G.skins(40, 5, {3: 5}) == (0.0, 0.0, 0.0)               # (a level 40 mob needs 200)
    copper, _s, _sl = G.skins(30, 10)                               # (no mobs known: the open world's at your level)
    assert copper == 0.0                                            # (level 30 mobs need 150)
    G.skill["Skinning"] = 150.0
    copper, _s, _sl = G.skins(30, 10)
    assert copper == pytest.approx(10 * 0.5 * 200)                  # (half of them skinnable, 2 s a skin)
    copper, _s, _sl = G.skins(21, 10, {1: 10}, group=2)             # (a party of two: your half)
    assert copper == pytest.approx(500)


def test_the_nodes_near_your_walk_are_gathered_once_until_they_come_back():
    G = _gatherer(["Mining"], {"Mining": 1.0})
    copper, secs, slots = G.walk(0, (-100.0, 0.0), (2000.0, 0.0), now=0.0, yps=7.0)
    # (the copper vein 30 yd off, mined three times; the one 80 yd off too far; the iron deposit needs 125)
    assert copper == pytest.approx(3 * 50) and slots == pytest.approx(0.3)
    fail = GS.fail_chance(1, 1)
    assert secs == pytest.approx(2 * 25 / 7.0 + 3 / (1 - fail) * GS.USE_SECS)
    assert G.skill["Mining"] == pytest.approx(4) and G.met["walk"] == pytest.approx(1)
    assert G.walk(0, (-100.0, 0.0), (2000.0, 0.0), now=0.0, yps=7.0)[0] == 0.0           # (just taken)
    assert G.walk(0, (-100.0, 0.0), (2000.0, 0.0), now=300.0, yps=7.0)[0] == pytest.approx(150 * 0.5)  # (half back)
    assert G.walk(1, (-100.0, 0.0), (2000.0, 0.0), now=9999.0, yps=7.0) == (0.0, 0.0, 0.0)  # (another continent)
    G.skill["Mining"] = 130.0
    assert G.walk(0, (900.0, 0.0), (1100.0, 0.0), now=0.0, yps=7.0)[0] == pytest.approx(3 * 600)
    H = GS.Gatherer(["Mining"], _tables(), free=0.5, detour=50.0, pace=False)          # (half taken by others first)
    H.train(1, 10 ** 6, False)
    assert H.walk(0, (-100.0, 0.0), (100.0, 0.0), now=0.0, yps=7.0)[0] == pytest.approx(75)
    assert H.walk(0, (1400.0, 0.0), (1600.0, 0.0), now=0.0, yps=7.0) == (0.0, 0.0, 0.0)   # (a herb: not a miner's)


def test_round_a_kill_step_the_nodes_are_met_as_your_search_sweeps_the_area():
    G = _gatherer(["Herbalism"], {"Herbalism": 1.0})
    share = 100 * 2 * 50.0 / (3.14159265 * GS.ROAM_R ** 2)
    copper, _s, _sl = G.roam(0, (1500.0, 100.0), 100, now=0.0, yps=7.0)
    assert copper == pytest.approx(80 * share, rel=1e-4) and G.met["roam"] == pytest.approx(share, rel=1e-4)
    copper, _s, _sl = G.roam(0, (1500.0, 100.0), 100000, now=10 ** 5, yps=7.0)
    assert copper == pytest.approx(80)                               # (searched all over: met once)


def test_the_ranks_are_bought_as_the_skill_needs_them_the_dear_one_once_you_ride():
    G = GS.Gatherer(["Mining"], _tables(), learn_at=5, pace=False)
    assert G.train(4, 10 ** 6, False) == (0.0, 0.0) and G.cap("Mining") == 0
    cost, secs = G.train(5, 10 ** 6, False)
    assert cost == 10 + GS.TOOLS["Mining"] and secs == GS.TRAIN_TRIP_SECS and G.cap("Mining") == 75 and G.skill["Mining"] == 1
    G.skill["Mining"] = 75.0
    assert G.train(9, 10 ** 6, False) == (0.0, 0.0)                  # (Journeyman: level 10)
    assert G.train(10, 400, False) == (0.0, 0.0)                     # (5 silver: not enough)
    assert G.train(10, 10 ** 6, False)[0] == 500 and G.cap("Mining") == 150
    G.skill["Mining"] = 225.0
    G.rank["Mining"] = 2
    assert G.train(40, 10 ** 6, False) == (0.0, 0.0)                 # (Artisan's 5 g: the riding first)
    assert G.train(40, 10 ** 6, True)[0] == 50000 and G.cap("Mining") == 300


def test_keeping_pace_the_skill_is_your_levels_at_least_up_to_the_cap():
    G = GS.Gatherer(["Skinning", "Mining"], _tables(), pace=True)
    G.train(1, 10 ** 6, False)
    G.train(14, 10 ** 6, False)
    assert G.skill["Skinning"] == 40 and G.skill["Mining"] == 20      # (a level 14 mob needs 40; a node (14 - 10) x 5)
    G.train(30, 10 ** 6, False)
    assert G.skill["Skinning"] == 75 and G.cap("Skinning") == 150     # (capped by Apprentice, then Journeyman bought)
    G.train(30, 10 ** 6, False)
    assert G.skill["Skinning"] == 150
