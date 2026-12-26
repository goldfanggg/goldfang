"""A gathering node's skill has one source: gathering_ref.node_skills (2026-12-01, the owner: "shouldn't things like that
always pull from the same source?" The plan guessed herbs from their item level and listed Briarthorn, 70, at
Herbalism 61, while the in-game tooltip had it right)."""
import re
from pathlib import Path

from wowgold import gathering_ref as GR

ROOT = Path(__file__).resolve().parents[1]


def test_herbs_need_their_nodes_skill():
    h = GR.herb_skills()
    assert h[2450] == 70 and h[785] == 50 and h[2449] == 15 and h[3820] == 85      # Briarthorn, Mageroyal, Earthroot, Stranglekelp
    assert h[2452] == 50                                                         # Swiftthistle: from Mageroyal too


def test_forevers_own_figure_wins_and_its_extra_nodes_count():
    T = {"NodeSkills": {"Mageroyal": [182, 55], "Ooze Covered Iron Deposit": [186, 155], "Odd": "x"}}
    n = GR.node_skills(T)
    assert n["Mageroyal"] == ("H", 55) and n["Ooze Covered Iron Deposit"] == ("M", 155) and "Odd" not in n
    assert GR.herb_skills(T)[785] == 55 and n["Briarthorn"] == ("H", 70)       # (Classic's where Forever says nothing)
    assert GR.node_skills(None) == GR.node_skills({}) == GR.GATHER_NODES


def test_nothing_reads_node_skills_another_way():
    for p in (ROOT / "wowgold").glob("*.py"):
        if p.name in ("gathering_ref.py", "skillup.py"):
            continue
        code = "\n".join(l for l in p.read_text(encoding="utf-8").splitlines() if not l.strip().startswith(("#", '"')))
        assert "NodeSkills" not in code, f"{p.name} reads Forever's node skills itself: use gathering_ref.node_skills"
        assert "GATHER_NODES" not in code, f"{p.name} reads Classic's node skills itself: use gathering_ref.node_skills"


def test_the_herb_tables_agree_with_the_addons():
    lua = (ROOT / "addon" / "Goldfang" / "Gold.lua").read_text(encoding="utf-8")
    block = lua[lua.index("local HERBS = {"):lua.index("}", lua.index("local HERBS = {"))]
    addon = {(a or b): int(i) for a, b, i in re.findall(r'(?:\["([^"]+)"\]|(\w[\w\']*))\s*=\s*(\d+)', block)}
    assert addon and all(GR.HERB_NODES[n][0] == i for n, i in addon.items())
    assert set(addon) == set(GR.HERB_NODES)


def test_node_skills_by_language_are_read():
    """2026-12-22: the game's data came to list its nodes a language each, and none of them was read: Mount Hyjal's Heavy
    Thorium Vein and Demonsage weren't in the addon"""
    T = {"NodeSkills": {"deDE": {"Magusk\u00f6nigskraut": [182, 50]}, "enUS": {"Mageroyal": [182, 55], "Ooze Covered Gold Vein": [186, 155]}}}
    n = GR.node_skills(T)
    assert n["Mageroyal"] == ("H", 55) and n["Ooze Covered Gold Vein"] == ("M", 155)
    assert "enUS" not in n and "Magusk\u00f6nigskraut" not in n
    assert GR.has_yield("Heavy Thorium Vein") and GR.has_yield("Demonsage") and not GR.has_yield("Ooze Covered Gold Vein")


def test_a_herb_node_gives_twice_as_many_but_for_the_scarce_ones():
    """Forever's hotfix of 2026-12-17, and the chance of a Black Lotus from the high-level herbs"""
    price = {2447: 100.0, 13463: 4000.0, 13468: 100000.0, 248821: 16000.0, 3369: 1000.0}
    assert round(GR.herb_value("Peacebloom", price)) == round(100 * 3.2 * .95)
    assert round(GR.herb_value("Grave Moss", price)) == round(1000 * 1.6 * .95)
    assert round(GR.herb_value("Dreamfoil", price)) == round((4000 * 3.2 + 2000) * .95)
    assert round(GR.herb_value("Demonsage", price)) == round((16000 * 1.6 + 2000) * .95)
    assert GR.herb_value("Icecap", {}) == 0 and GR.herb_value("Icecap", {13467: float("nan")}) == 0
    assert GR.herb_value("Copper Vein", price) == 0


def test_the_addon_counts_herbs_the_same_way():
    lua = (ROOT / "addon" / "Goldfang" / "Gold.lua").read_text(encoding="utf-8")

    def names(table):
        at = lua.index(f"local {table} = {{")
        return {a or b for a, b in re.findall(r'(?:\["([^"]+)"\]|(\w+)) = true', lua[at:lua.index("}", at)])}
    assert names("ONCE") == GR.HERBS_NOT_DOUBLED and names("LOTUS") == GR.LOTUS_NODES
    assert f"HERB_YIELD, HERB_TIMES = {GR.HERB_YIELD:g}, {GR.HERB_TIMES:g}" in lua
    assert f"BLACK_LOTUS, LOTUS_CHANCE = {GR.BLACK_LOTUS}, {GR.LOTUS_CHANCE:g}" in lua
    assert GR.LOTUS_NODES | GR.HERBS_NOT_DOUBLED <= set(GR.HERB_NODES)
