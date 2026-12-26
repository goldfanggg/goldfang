"""Goldfang and Goldfang Guide (2026-11-29, the owner: "Some users may not want the leveling guide but want all the gold
info"; "go with the two part split"): the gold side works on its own, and the guide joins it when it's ticked."""
from pathlib import Path

from tests.test_addon_lua import GUIDE_FILES, load_addon
from tests.test_opportunities import DATA, SETUP


def boot(guide):
    L, ns = load_addon(DATA, setup=SETUP, guide=guide)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_the_guide_links_its_files_to_goldfangs_namespace():
    L, ns = boot(True)
    assert ns.HasGuide is True and ns.GuideSteps is not None and ns.ArrowBearing is not None
    assert L.eval("function(a) return rawequal(GoldfangNS, a) end")(ns)   # (Core.lua: Link.lua's way in)
    assert GUIDE_FILES[0] == "Link.lua"


def test_without_the_guide_the_gold_side_works_and_says_where_the_guide_is():
    L, ns = boot(False)
    assert ns.HasGuide is False and not ns.GuideOn() and ns.GuideSteps is None
    # Mount money and its targets, the farms, where you are: Common.lua and Gold.lua
    assert ns.SetMountMoney(True) and ns.MountMoney()
    assert [m.level for m in ns.MountTargets().values()] == [40, 60]
    ns.SetGoal60(8000000)
    assert ns.MountTargets()[2].gold == 8000000
    assert ns.YardsText(2450) == "2,450 yd" and ns.QuestLogMax() >= 20
    # Settings: the guide's category says where it is, and keeps what's still the gold side's
    rows = [r.title or r.text or r.header for r in ns.SettingsItems("guide").values()]
    assert any("Goldfang Guide" in (r or "") and "AddOns" in (r or "") for r in rows)
    assert "Learn from your play" in rows and "Mount money" not in rows   # (Mount money: the Goal page, 2026-12-10)
    goal = [r.title for r in ns.SettingsItems("goal").values() if r.title]
    assert "Mount money" in goal and "Gold at 60" in goal
    assert "Route" not in rows and "Dungeon quests" not in rows
    quests = [r.title for r in ns.SettingsItems("quests").values()]
    assert "Auto-accept quests" in quests and "Party sync" not in quests
    display = [r.title for r in ns.SettingsItems("display").values()]
    assert "Guide box" in display and "Arrow" not in display and "Map pins" not in display
    # the guide's commands say where it is
    L.execute("MOCK.chat = {}")
    L.execute("SlashCmdList.GOLDFANG('path all')")
    assert any("Goldfang Guide" in line for line in L.execute("return MOCK.chat").values())
    # the Details window opens on Gold for a guide section
    ns.ShowDetails("guide")
    assert ns.DetailsIs("gold")


def test_without_the_guide_a_new_character_is_welcomed_about_mount_money():
    L, ns = boot(False)
    assert ns.MountMoneySaved() is None
    ns.WelcomeDue()
    assert L.execute("return GoldfangWelcomeFrame and GoldfangWelcomeFrame:IsShown()")


def test_both_tocs_name_the_same_game_versions():
    # 2026-12-22: 1.60.2 is on the test realm; an addon that names only 1.60.1 reads "out of date" the day it goes live
    root = Path(__file__).resolve().parents[1] / "addon"
    first = [(root / n / f"{n}.toc").read_text(encoding="utf-8").splitlines()[0] for n in ("Goldfang", "Goldfang_Guide")]
    assert first[0] == first[1] == "## Interface: 16001, 16002"


def test_the_guides_toc_groups_it_under_goldfang():
    toc = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang_Guide" / "Goldfang_Guide.toc").read_text(encoding="utf-8")
    assert "## Group: Goldfang" in toc and "## Dependencies: Goldfang" in toc and "## Interface: 16001, 16002" in toc


def test_the_guides_part_of_the_quest_data_is_its_own_file_and_loads_back_the_same():
    # 2026-11-29, the owner: "do the memory follow-up too": the route's steps, the camps, the trainers' lists and the
    # dungeon, event and reputation guides in Goldfang Guide's GuideData.lua; the rest in Goldfang's Quests.lua
    from wowgold import questdb as QD
    from tests.test_quests import DB
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, camps={400: "33.5,39.5,3.0,25,26,1,,Galak Scout"},
              reps={"H": {576: "100:25"}}, nodes={"Iron Deposit": "M:125|400:30:55,55"}, zoneLevel={400: 35})
    core, guide = QD.render_parts(db, 123)
    assert "ns.qdb.steps" not in core and "ns.qdb.camps" not in core and "ns.qdb.rep" not in core
    assert "ns.qdb.steps" in guide and "ns.qdb.camps" in guide and "ns.qdb.nodes" not in guide and "ns.qdb.quests" not in guide
    assert "ns.qdb.nodes" in core and "Pacify the Centaur" in core
    L, ns = load_addon(None, guide=False)
    L.eval("loadstring")(core, "@Quests.lua")("Goldfang", ns)
    gns = L.table()
    L.eval("loadstring")((Path(__file__).resolve().parents[1] / "addon" / "Goldfang_Guide" / "Link.lua").read_text(encoding="utf-8"),
                         "@Link.lua")("Goldfang_Guide", gns)
    L.eval("loadstring")(guide, "@GuideData.lua")("Goldfang_Guide", gns)
    assert ns.qdb.steps.H == "z400 a100 c100 t100" and ns.qdb.camps[400].startswith("!Galak Scout,") and ns.qdb.rep.H[576] == "100:25"
    assert ns.qdb.nodes["Iron Deposit"] and ns.qdbGuideAt == 123
    # (Goldfang alone: none of the guide's)
    L2, ns2 = load_addon(None, guide=False)
    L2.eval("loadstring")(core, "@Quests.lua")("Goldfang", ns2)
    assert ns2.qdb.steps is None and ns2.qdb.nodes["Iron Deposit"]
