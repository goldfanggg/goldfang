"""What an item is, for a player without Blizzard API keys (2026-12-22, wowgold.itemfacts): the items table was empty for
them, so the raid list was too, and advice named "item 25054"."""
import sqlite3
import time
from functools import lru_cache

import pytest

from wowgold import analytics as A
from wowgold import bnet
from wowgold import classicdb as C
from wowgold import itemfacts as F
from wowgold import skillup
from wowgold.db import SCHEMA

FACTS = [   # item, name, quality, class, subclass, level, req, stack, buy, sell (1.12's kinds)
    (13510, "Flask of the Titans", 1, 0, 3, 60, 50, 5, 20000, 5000),
    (9187, "Elixir of Greater Agility", 1, 0, 3, 48, 38, 5, 2400, 600),
    (6289, "Raw Longjaw Mud Snapper", 1, 0, 0, 15, 0, 20, 4, 1),
    (4304, "Thick Leather", 1, 7, 0, 40, 0, 20, 1200, 300),
]
TABLES = {
    "RecipeNames": {171: {"Elixir of the Phalanx": 77, "Transmute: Iron to Gold": 78}, 165: {"Made-up Belt": 79}},
    "RecipeData": {77: {"output": {"itemID": 250001}}, 78: {"output": {"itemID": 4304}}, 79: {"output": {"itemID": 250002}}},
    "ItemGear": {250001: [50, 0, 2, 0, -1, 0, 0, 1], 250002: [20, 4, 2, 6, -1, 0, 0]},
    "ItemSellPrices": {250002: 900},
    "RecipeScrolls": {79: [250003, 100], 80: [250004, 1]},
}


@pytest.fixture
def con(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)
    c.executescript(C.SCHEMA)
    c.executemany("INSERT INTO classic_item_facts VALUES (?,?,?,?,?,?,?,?,?,?)", FACTS)
    c.execute("INSERT INTO classic_meta VALUES ('dump','d v1')")
    monkeypatch.setattr(C, "ensure", lambda con: True)
    monkeypatch.setattr(skillup, "load", lru_cache(lambda addons: TABLES))   # (conftest clears its cache)
    return c


def _items(c):
    return {r[0]: r[1:] for r in c.execute("SELECT item_id, name, item_class, item_subclass, required_level, sell_price FROM items")}


def test_items_are_known_without_api_keys(con):
    assert F.fill(con, "x") == 7
    it = _items(con)
    assert it[13510] == ("Flask of the Titans", "Consumable", "Flasks", 50, 5000)
    assert it[9187][1:3] == ("Consumable", "Elixirs")
    assert it[6289][1:3] == ("Trade Goods", "Cooking")          # (as food it would never be listed above the vendor)
    assert it[4304][:3] == ("Thick Leather", "Trade Goods", "Leather")   # (not named after the transmute that makes it)
    assert it[250001] == ("Elixir of the Phalanx", "Consumable", "Elixirs", 50, None)   # new in Forever
    assert it[250002] == ("Made-up Belt", "Armor", "Leather", 20, 900)
    assert it[250003][:3] == ("Pattern: Made-up Belt", "Recipe", "Leatherworking")
    assert 250004 not in it                                      # (nothing to name it by)
    assert "Thick Leather" in set(A.item_names(con)["name"])
    assert F.fill(con, "x") == 0                                 # (once a version of the files)


def test_blizzards_own_facts_win(con):
    con.execute("INSERT INTO items(item_id, name, status, fetched_at) VALUES (4304, 'From the API', 200, ?)", (int(time.time()),))
    assert F.fill(con, "x") == 0
    assert list(_items(con)) == [4304]


def test_filled_facts_outlive_the_api_datas_age_limit(con):
    F.fill(con, "x")
    con.execute("INSERT INTO items(item_id, name, status, fetched_at) VALUES (5, 'Old', 200, 1000)")
    assert bnet.prune_api_data(con)["items"] == 1
    assert len(_items(con)) == 7


def test_the_classic_import_keeps_what_an_item_is():
    if not C.dump_path():
        pytest.skip("no Classic dump here")
    data, cols = C._read(C.dump_path(), {"item_template"})
    row = next(r for r in data["item_template"] if int(r[0]) == 159)
    ix = {c: i for i, c in enumerate(cols["item_template"])}
    assert row[ix["name"]] == "Refreshing Spring Water" and int(row[ix["BuyCount"]]) == 5   # (sold in fives: buy is for one)


def test_a_characters_class_is_known_from_goldfang_alone():
    from wowgold import addon as AD
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)
    c.executescript(C.SCHEMA)
    c.execute("INSERT INTO addon_characters (character, class, level, t) VALUES ('Tarn Ember', 'WARRIOR', 20, 5)")
    c.execute("INSERT INTO addon_characters (character, class, level, t) VALUES ('Lira Ember', NULL, 3, 5)")
    c.executemany("INSERT INTO classic_trainer (cls, spell, cost, level) VALUES (?,?,?,?)", [(1, 100, 500, 20), (1, 101, 900, 22)])
    assert AD.character_classes(c) == {"Tarn Ember": "WARRIOR"}
    assert AD.class_training_by_level(c, "x") == {"Tarn Ember": {"cls": "WARRIOR", "levels": {22: {"req": 900, "opt": 0}}}}
