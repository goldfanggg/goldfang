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
