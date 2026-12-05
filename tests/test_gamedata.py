"""Game facts from public data (wowgold.gamedata; release plan section 3)."""
from wowgold import classicdb as C
from wowgold import db as D
from wowgold import gamedata as G


def test_trainer_titles_name_the_class_or_profession():
    assert G.trainer_kind("Warrior Trainer") == "ClassWarrior"
    assert G.trainer_kind("Journeyman Leatherworker") == "Leatherworking"
    assert G.trainer_kind("Artisan Blacksmith") == "Blacksmithing"
    assert G.trainer_kind("Skinning Trainer") == "Skinning"
    assert G.trainer_kind("Pet Trainer") == "ClassHunter pets"
    assert G.trainer_kind("Engineering Supplies") == "Engineering"       # caller also checks the trainer flag
    assert G.trainer_kind("Innkeeper") is None and G.trainer_kind(None) is None


def test_class_training_from_cmangos_without_zygor(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.executescript(C.SCHEMA)
    con.executemany("INSERT INTO classic_trainer VALUES (?,?,?,?)", [(1, 100, 1000, 32), (1, 101, 2000, 32), (1, 102, 5000, 40),
                                                                     (8, 200, 900, 32)])
    t = G.class_training(con, None)
    assert sorted(t) == ["MAGE", "WARRIOR"] and sum(c for _, c, _ in t["WARRIOR"][32]) == 3000
    assert G.training_cost(con, None, "WARRIOR", 31, 40) == (8000, 0)       # every rank counts: no optional marks


def test_faction_comes_from_the_quests_you_did(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.executescript(C.SCHEMA)
    con.executemany("INSERT INTO classic_quests (quest, races) VALUES (?,?)", [(1, G.HORDE_RACES), (2, 0), (3, G.ALLIANCE_RACES)])
    con.executemany("INSERT INTO addon_quests (character, t, quest_id) VALUES (?,?,?)",
                    [("Orc Guy", 1, 1), ("Orc Guy", 2, 2), ("Human Gal", 3, 3), ("New Guy", 4, 2)])
    assert G.character_faction(con, "Orc Guy") == "H" and G.character_faction(con, "Human Gal") == "A"
    assert G.character_faction(con, "New Guy") is None
    assert G.account_faction(con, {"Orc Guy": {}, "Human Gal": {}}) == "B" and G.account_faction(con, {"Orc Guy": {}}) == "H"
