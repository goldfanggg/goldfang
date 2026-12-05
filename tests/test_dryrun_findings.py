"""What the 2026-11-15 dry run found with real data: crafts flagged "Newly profitable" at a loss ("+-2s 24c each"),
and 3209 items named "item 2962" because Blizzard's API doesn't know them."""
import base64
import sqlite3

from wowgold import questie
from tests.test_addon_lua import load_addon


def _cbor_map(d: dict) -> bytes:
    out = bytes([0xa0 + len(d)])
    for k, v in d.items():
        out += bytes([k])                                          # small uint key
        b = v.encode()
        out += bytes([0x60 + len(b)]) + b                          # short text
    return out


def test_items_blizzard_does_not_know_are_named_from_questie(tmp_path):
    toc = tmp_path / questie.TOC
    toc.parent.mkdir(parents=True)
    toc.write_text("## X-Item-2962-S: " + base64.b64encode(_cbor_map({1: "Burnt Leather Breeches"})).decode() + "\n", encoding="utf-8")
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE items (item_id INTEGER PRIMARY KEY, name TEXT, status INTEGER)")
    con.executemany("INSERT INTO items VALUES (?,?,?)", [(2962, None, 404), (15248, None, 404), (2840, "Copper Bar", 200)])
    assert questie.fill_item_names(con, str(tmp_path)) == 1
    assert dict(con.execute("SELECT item_id, name FROM items")) == {2962: "Burnt Leather Breeches", 15248: None, 2840: "Copper Bar"}
    assert questie.fill_item_names(con, str(tmp_path)) == 0        # 15248: Questie doesn't know it either


def test_a_placeholder_name_gives_way_to_the_games_name():
    L, ns = load_addon(None, setup="C_Item.GetItemNameByID = function(id) if id == 2962 then return 'Burnt Leather Breeches' end end")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.data = L.eval("{ names = { [2962] = 'item 2962', [2840] = 'Copper Bar', [7] = 'item 7' } }")
    assert ns.ItemName(2962) == "Burnt Leather Breeches"
    assert ns.ItemName(2840) == "Copper Bar"
    assert ns.ItemName(7) == "item 7"


def test_newly_profitable_needs_todays_profit_too():
    import pandas as pd
    from wowgold import addon as W
    cm = pd.DataFrame([
        {"spell": 1, "name": "Heavy Weightstone", "profit": 107, "margin": 0.3, "mine": True, "learnable_by": ""},
        {"spell": 2, "name": "Dig Rat Stew", "profit": -224, "margin": -0.2, "mine": True, "learnable_by": ""},   # lost money today
        {"spell": 3, "name": "Longjaw Mud Snapper", "profit": 0.4, "margin": 0.1, "mine": True, "learnable_by": ""},  # +0c
        {"spell": 4, "name": "Golden Rod", "profit": 221, "margin": 0.2, "mine": False, "learnable_by": ""},     # nobody can make it
    ])
    assert [f.split("|r ")[1] for f in W.newly_profitable_flags(cm, {1, 2, 3, 4})] == ["Heavy Weightstone (+1s 07c each)"]
