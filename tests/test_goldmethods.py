"""Gold methods by WoW Forever's rules (2026-12-08, reports/WoW Forever gold methods update.md, approved by the owner):
class farms as optional suggestions (reported, with the last nerf; your own measured rate instead where there is one),
Black Lotus and Arcane Crystal worth no more than the Black Market's 50g in advice, and Paladins' and Warlocks' mount
money: none at 40, and their class mount quest chain's costs at 60, as their class quests give the riding
(wowgold.goldmethods, GoldMethods.lua; 2026-12-08, the owner: "yes do both")."""
import sqlite3

import pandas as pd
import pytest

from wowgold import goldmethods as GM

LOTUS, CRYSTAL, COPPER_ORE = 13468, 12363, 2770


# ------------------------------------------------------------------------------------------------ the tables

def test_the_addons_copy_is_the_tables_as_they_are():
    assert GM.ADDON_FILE.read_text(encoding="utf-8") == GM.render_lua(), "run: python -m wowgold.goldmethods"
    toc = (GM.ADDON_FILE.parent / "Goldfang.toc").read_text(encoding="utf-8").splitlines()
    assert "GoldMethods.lua" in toc


def test_each_class_the_update_names_has_its_farm():
    got = {c: [f["key"] for f in GM.farms_for(c)] for c in
           ("ROGUE", "HUNTER", "DRUID", "WARLOCK", "PRIEST", "WARRIOR", "PALADIN", "MAGE")}
    assert got == {"ROGUE": ["rogue_brd"], "HUNTER": ["hunter_dmn"], "DRUID": ["druid_brd"], "WARLOCK": ["warlock_mara"],
                   "PRIEST": ["priest_mara"], "WARRIOR": ["warrior_kroldok"], "PALADIN": ["paladin_sm"], "MAGE": ["mage_dmn"]}
    hunter = next(f for f in GM.CLASS_FARMS if f["key"] == "hunter_dmn")
    assert "second player" in hunter["needs"] and GM.last_nerf(hunter) == hunter["nerf"]
    assert "players there for the kill" in hunter["nerf"][1]
    # (no nerf of its own: the dungeon entry cap of Nov 20 is its last)
    assert GM.last_nerf(next(f for f in GM.CLASS_FARMS if f["key"] == "druid_brd")) == GM.DUNGEON_CAP


def test_a_farm_that_pays_by_a_bug_or_past_the_outlier_line_is_never_offered():
    assert not GM.offered({"cls": "MAGE", "low": 40, "high": 60, "relies_on": "broken pathing"})
    assert not GM.offered({"cls": "MAGE", "low": 80, "high": GM.OUTLIER_GPH + 1})
    assert GM.offered({"cls": "MAGE", "low": 80, "high": GM.OUTLIER_GPH})
    left_out = {f["key"] for f in GM.CLASS_FARMS if not GM.offered(f)}
    assert left_out == {"mage_kroldok", "blackmaw"}
    lua = GM.render_lua()
    assert "mega-pull" not in lua and "Blackmaw" not in lua and "Dire Maul North hyenas" in lua


def test_the_class_quest_riding_is_paladins_and_warlocks_at_40_and_60(monkeypatch):
    assert GM.quest_rides("PALADIN") and GM.quest_rides("warlock", 60) and GM.quest_rides("PALADIN", 40)
    assert GM.quest_rides("WARLOCK", 40) and not GM.quest_rides("WARLOCK", 30)
    assert not GM.quest_rides("WARRIOR") and not GM.quest_rides("WARRIOR", 40) and not GM.quest_rides(None)
    from wowgold import nextgoals as NG
    ideas = lambda cls, price=None: {i["name"]: i for i in NG.ideas({"character": "A", "name": "Mount at 40"}, {}, {}, {}, 60, cls,  # noqa: E731
                                                                   price=price)}
    assert "Epic mount at 60" not in ideas("PALADIN") and "Epic mount at 60" in ideas("WARRIOR")
    assert "Charger at 60" in ideas("PALADIN") and "Dreadsteed at 60" in ideas("WARLOCK")
    assert ideas("PALADIN")["Charger at 60"]["gold"] == 3_620_000 and "5 materials not priced" in ideas("PALADIN")["Charger at 60"]["why"]
    priced = ideas("WARLOCK", lambda i: 10000)["Dreadsteed at 60"]                     # (1g each: 79 materials)
    assert priced["gold"] == 4_060_000 + 79 * 10000 and "not priced" not in priced["why"]
    monkeypatch.setattr(GM, "CLASS_QUEST_RIDING_ON", False)
    assert not GM.quest_rides("PALADIN") and "Epic mount at 60" in ideas("PALADIN") and "Charger at 60" not in ideas("PALADIN")
    assert "classRiding = {  }" in GM.render_lua() and "classMount = {  }" in GM.render_lua()


def test_the_class_mount_chains_are_classics_quest_data():
    """CLASS_MOUNT is what derive_class_mounts finds in the cmangos dump and Forever's quest database: the Charger's 11
    quests (150g + 150g + 50g and 20 Enriched Manna Biscuits at 60s from a vendor; Arcanite, Runecloth, Arthas' Tears
    and two diamonds), the Dreadsteed's 12 (Xorothian Stardust 150g, the ritual's tools 250g, a Shadowy Potion 6g;
    Black Dragonscale, Elixirs of Shadow Power, Dark Iron Ore, Large Brilliant Shards and Arcanite). What you loot on the
    way isn't bought: Stratholme Holy Water, Raging Beast's Blood."""
    from wowgold import classicdb as C
    from wowgold import questie as QZ
    from wowgold.paths import find_forever_client
    if not C.dump_path():
        pytest.skip("no cmangos dump")
    try:
        addons = str(find_forever_client() / "Interface" / "AddOns")
    except Exception:  # noqa: BLE001
        pytest.skip("no Forever client")
    if not QZ._meta(addons):
        pytest.skip("no Forever quest database")
    got = GM.derive_class_mounts(addons=addons)
    assert got == GM.CLASS_MOUNT
    assert 13180 not in got["PALADIN"]["mats"] and 18590 not in got["WARLOCK"]["mats"]
    # (without Forever's data the ritual's tools and the potion aren't seen: 250g + 6g less)
    assert GM.derive_class_mounts(addons="nowhere")["WARLOCK"]["money"] == 1_500_000


def test_the_class_mount_cost_is_its_gold_and_its_materials_at_your_prices():
    prices = {12360: 400_000, 14047: 5_000}
    cost, missing = GM.class_mount_cost("paladin", prices.get)
    assert cost == 3_620_000 + 6 * 400_000 + 40 * 5_000 and sorted(missing) == [8836, 12800, 18335]
    assert GM.class_mount_cost("WARRIOR", prices.get) is None


def test_a_paladins_mount_goal_is_free_at_40_and_the_charger_quest_at_60():
    from wowgold import advisor as V
    g40 = V.class_goal(dict(V.GOAL_DEFAULT), "PALADIN")
    assert g40["target"] == 0 and g40["class_quest"] == "Warhorse" and g40["name"] == "Mount at 40"
    assert V.class_goal(dict(V.GOAL_DEFAULT), "WARRIOR") == V.GOAL_DEFAULT
    g60 = V.class_goal({"name": "Epic mount at 60", "target": 10_000_000, "level": 60}, "WARLOCK")
    assert g60["target"] == 4_060_000 and g60["class_quest"] == "Dreadsteed"   # (no prices: the quests' own gold)
    assert V.class_goal({"name": "Level 60", "target": 100, "level": 60}, "WARLOCK")["target"] == 100   # (not a mount goal)
    # the next-goal idea named for the mount keeps its cost current too (the review, 2026-12-08)
    g = V.class_goal({"name": "Charger at 60", "target": 1, "level": 60}, "PALADIN")
    assert g["target"] == 3_620_000 and g["class_quest_unpriced"] == 5


def test_a_goal_of_nothing_is_reached(monkeypatch):
    from wowgold import advisor as V
    monkeypatch.setattr(V, "net_worth", lambda con, rs=None, reserved=None: {"gold": 50.0, "liquid_goods": 0.0, "total": 50.0})
    monkeypatch.setattr(V, "leveling", lambda con, char, lvl: {"level": 35})
    s = V.goal_status(None, "A", {"name": "Mount at 40", "target": 0, "level": 40})
    assert s["pct"] == 1.0 and s["remaining"] == 0


# ------------------------------------------------------------------------------------------------ the 50g cap

def test_advice_prices_are_held_to_the_vendor_cap_and_others_left_alone():
    assert GM.capped(LOTUS, 800_000) == 500_000 and GM.capped(LOTUS, 300_000) == 300_000
    assert GM.capped(COPPER_ORE, 800_000) == 800_000 and GM.capped(LOTUS, None) is None
    assert GM.capped_prices({LOTUS: 900_000, CRYSTAL: 200_000, COPPER_ORE: 900_000}) == \
        {LOTUS: 500_000, CRYSTAL: 200_000, COPPER_ORE: 900_000}
    p = pd.DataFrame({"item_id": [LOTUS, CRYSTAL, COPPER_ORE], "price": [900_000.0, 700_000.0, 900_000.0],
                      "DBRegionSaleAvg": [float("nan"), 650_000.0, 1.0], "name": ["Black Lotus", "Arcane Crystal", "Copper Ore"]})
    c = GM.cap_frame(p)
    assert list(c["price"]) == [500_000, 500_000, 900_000] and list(p["price"]) == [900_000, 700_000, 900_000]
    assert c["DBRegionSaleAvg"].isna().iloc[0] and list(c["DBRegionSaleAvg"])[1:] == [500_000, 1.0]
    by_index = GM.cap_frame(p.set_index("item_id"))
    assert by_index.loc[LOTUS, "price"] == 500_000


def test_loot_and_node_values_use_the_cap(monkeypatch):
    from wowgold import activity as ACT
    from wowgold import advisor as AD
    from wowgold import analytics as A
    frame = pd.DataFrame({"item_id": [LOTUS, COPPER_ORE], "price": [900_000.0, 100.0], "thin_market": [False, False],
                          "DBRegionSoldPerDay": [50.0, 50.0], "name": ["Black Lotus", "Copper Ore"]})
    monkeypatch.setattr(A, "current_prices", lambda con: frame.copy())
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {}))
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE items (item_id INT, status INT, sell_price INT, name TEXT)")
    v = ACT.item_values(con, None)
    assert v[LOTUS] == pytest.approx(500_000 * (1 - A.AH_CUT)) and v[COPPER_ORE] == pytest.approx(100 * (1 - A.AH_CUT))
    price, _, _, _ = AD._price_maps(con)
    assert price[LOTUS] == 500_000


# ------------------------------------------------------------------------------------------------ in game

pytest.importorskip("lupa.lua51")
from tests.test_addon_lua import load_addon  # noqa: E402
from tests.test_opportunities import DATA, SETUP  # noqa: E402


def _boot(cls="ROGUE", level=60):
    L, ns = load_addon(DATA, setup=SETUP + f"\nfunction UnitClass() return 'X', '{cls}', 1 end\nMOCK.level = {level}\n")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def _rows(ns, items):
    return [x for x in items.values()]


def test_paladins_and_warlocks_save_for_their_class_mount_quest_only():
    for cls, levels in (("PALADIN", [60]), ("WARLOCK", [60]), ("WARRIOR", [40, 60])):
        L, ns = _boot(cls, 30)
        assert [m.level for m in ns.MountTargets().values()] == levels, cls
    L, ns = _boot("PALADIN", 30)
    L.execute("local ns = ...; ns.data.items[12360] = { p = 400000, s = 5 }", ns)       # (Arcanite Bar at 40g)
    m = ns.MountTargets()[1]
    assert m.what == "Charger" and m.gold == 3620000 + 6 * 400000
    cost, name, missing = ns.ClassMountCost()
    assert cost == m.gold and name == "Charger" and missing == 4
    row = next(r for r in ns.SettingsItems("guide").values() if r.title == "Gold at 60")
    assert row.pill == "class quest" and "Journeyman Riding and the Charger at 60" in row.sub
    assert "the chain's gold and materials (~602g today, 4 materials not priced)" in row.sub
    assert row.click == "Click: set the target for your other characters."


def test_black_lotus_is_worth_no_more_than_the_vendors_50g_but_its_price_still_shows():
    L, ns = _boot()
    L.execute(f"local ns = ...; ns.data.items[{LOTUS}] = {{ p = 800000, s = 20 }}; ns.data.items[{COPPER_ORE}] = {{ p = 100, s = 50 }}", ns)
    assert ns.WorthCap(LOTUS, 800000) == 500000 and ns.WorthCap(COPPER_ORE, 800000) == 800000
    assert int(ns.NodeValue("Black Lotus")[0]) == 760000            # 50g x 0.95 x 1.6 herbs a node
    assert int(ns.LootValue(LOTUS)) == 475000
    lines = [(r[1], r[2]) for r in ns.TooltipLines(LOTUS).values()]
    assert lines[0][0] == "Market" and "80" in lines[0][1]          # (the AH's price, as it is)
    assert lines[1][0] == "Worth at most" and "50" in lines[1][1] and "a vendor sells it" in lines[1][1]
    assert not any(a == "Worth at most" for a, _ in [(r[1], r[2]) for r in ns.TooltipLines(COPPER_ORE).values()])


def test_details_gold_lists_your_classs_farms_as_reported_with_the_last_nerf():
    L, ns = _boot("HUNTER", 60)
    items = _rows(ns, ns.DetailItems("gold", ns.PlayerName(), 100000))
    i = next(k for k, x in enumerate(items) if x.header == "Farms for your class")
    assert "reported by players; your own rate once measured" in items[i].note
    f = items[i + 1]
    assert f.title == "Dire Maul North Tribute" and f.pill == "reported" and f.value == "~55-90g/h"
    assert "Last nerf: Dec 7" in f.tip and "last nerf" not in f.sub and "second player" in f.tip   # (the nerf on the hover: the row stays short)
    # click: what it needs and the risks, under it
    f.onClick()
    items = _rows(ns, ns.DetailItems("gold", ns.PlayerName(), 100000))
    i = next(k for k, x in enumerate(items) if x.header == "Farms for your class")
    assert items[i + 2].title.strip().startswith("Needs: Hunter 60")
    # another class's aren't yours; under 55 there are none yet
    L, ns = _boot("MAGE", 60)
    assert [f.title for f in ns.ClassFarms().values()] == ["Dire Maul North hyenas"]   # (not the mega-pulls)
    L, ns = _boot("HUNTER", 40)
    assert len(ns.ClassFarms()) == 0


def test_your_own_measured_rate_there_replaces_the_reported_one():
    L, ns = _boot("HUNTER", 60)
    L.execute("""local ns = ...
      ns.data.plan = ns.data.plan or {}
      ns.data.plan.advice = { [ns.PlayerName()] = { goal = { rates = {
        { mode = 'dungeon', label = 'Run dungeons', gph = 300000, source = 'measured',
          instances = { { zone = 'Dire Maul', hours = 2.5, runs = 9, gph = 610000, xph = 0 } } } } } } }""", ns)
    items = _rows(ns, ns.DetailItems("gold", ns.PlayerName(), 100000))
    f = items[next(k for k, x in enumerate(items) if x.header == "Farms for your class") + 1]
    assert f.pill == "measured" and f.value.startswith("~61") and "Your own runs: 9" in f.sub and "measured" in f.sub
    assert "players report ~55-90g/h" in f.sub
