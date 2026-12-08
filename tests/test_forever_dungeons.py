"""WoW Forever's own dungeons (2026-12-02: the owner updated QuestieDB to 1.1.9, which has every Forever dungeon's
entrance). Their quests are dungeon quests, they have dungeon guides, and a quest giver or hand-in who stands only
inside a dungeon is at its entrance, "inside <dungeon>" (48 of the 100 quests the route couldn't place had their giver
or start item inside one)."""
import pytest

from wowgold import gamedata as GD
from wowgold import guide as G
from wowgold import mobfarm as MF
from wowgold import questdb as QD
from tests.test_quests import DB


def test_forevers_dungeons_are_instances_with_dungeon_guides():
    # (2026-12-02: none were, so the Horde route, solo too, had A Lost Memento, whose item drops inside Blackmaw Hold)
    assert {"Blackmaw Hold", "Alcaz Prison", "Ruins of Lordaeron", "The Hall of Thanes"} <= MF.INSTANCES
    assert 16554 in G.FOREVER_DUNGEONS and 16620 in G.FOREVER_DUNGEONS
    quests = {1: {"name": "A Lost Memento", "zone": 16554, "lvl": 55, "req": 47, "obj": {}, "start": {}}}
    db = {"quests": quests, "zones": {16554: "Blackmaw Hold"}, "npcs": {}, "objects": {}}
    assert 1 not in G.guide_quests(db, "H") and 1 in G.guide_quests(db, "H", dungeons=True)


def _row(table):
    return lambda k: table.get(k)


def test_a_giver_inside_a_dungeon_is_at_its_entrance(monkeypatch):
    monkeypatch.setattr(GD, "dungeons", lambda addons: {
        16620: {"name": "Alcaz Prison", "alt": [], "entrances": [(15, 75.27, 14.09)]},
        718: {"name": "Wailing Caverns", "alt": [], "entrances": [(17, 46.0, 36.0), (17, 46.5, 36.5)]}})
    raw = {"X-Npc-5-7": {16620: [[-1, -1]]},          # Ilsa, inside Alcaz Prison: gives quest 1
           "X-Npc-6-7": {718: [[-1, -1]]},            # a Wailing Caverns mob a quest has you kill: not moved
           "X-Npc-7-7": {33: [[-1, -1]]},             # somewhere not a dungeon: nowhere still
           "X-Object-8-4": {718: [[-1, -1]]}}         # a chest inside that takes quest 2 in
    quests = {1: {"start": {"n": [5, 7]}, "finish": {"n": [5]}}, 2: {"start": {"n": [7]}, "finish": {"o": [8]}}}
    npcs = {5: {"name": "Ilsa", "zone": 16620, "spawns": {}}, 6: {"name": "Deviate Ravager", "zone": 718, "spawns": {}},
            7: {"name": "Nobody", "zone": 33, "spawns": {}}}
    objects = {8: {"name": "Chest", "zone": 718, "spawns": {}}}
    assert QD._inside_dungeons(_row(raw), quests, npcs, objects, {6}, "addons") == 2
    assert npcs[5]["spawns"] == {15: [(75.27, 14.09)]} and npcs[5]["fl"] == "in" and npcs[5]["zone"] == 16620
    assert objects[8]["spawns"] == {17: [(46.0, 36.0), (46.5, 36.5)]} and objects[8]["fl"] == "in"
    assert npcs[6]["spawns"] == {} and npcs[7]["spawns"] == {}
    # (one the data has somewhere outdoors keeps its own spot)
    npcs[5] = {"name": "Ilsa", "zone": 16620, "spawns": {15: [(70.0, 20.0)]}}
    QD._inside_dungeons(_row(raw), quests, npcs, objects, {6}, "addons")
    assert npcs[5]["spawns"] == {15: [(70.0, 20.0)]} and "fl" not in npcs[5]


def test_quests_lua_says_inside():
    npcs = {**DB["npcs"], 10: {**DB["npcs"][10], "fl": "in"}}
    out = QD.render(dict(DB, npcs=npcs), 0)
    assert "10=Cliffwatcher Longhorn\t30\t30\t400\tH\t400:45.7,50.7\t\ti\\n" in out


lupa = pytest.importorskip("lupa.lua51")


def test_the_guide_says_which_dungeon_they_are_inside():
    from tests.test_floors_walks import _arrow, _boot
    L, ns = _boot({"fl": "in", "zone": 17})          # (the test data's zone 17: "The Barrens")
    dist, _ = _arrow(L, ns, 0.40, 0.45)
    assert dist.endswith("\nCliffwatcher Longhorn (inside The Barrens)")
    step = ns.GuideSteps(1)[1]
    assert step.where.floor == "i" and "Cliffwatcher Longhorn (inside The Barrens)" in ns.NextWhere(step)
    assert "Inside the dungeon: the arrow goes to its entrance" in list(ns.ArrowTip().values())
    dist, text = _arrow(L, ns, 0.457, 0.507)
    assert dist.startswith("You're here") and text == "inside the dungeon: go in"
