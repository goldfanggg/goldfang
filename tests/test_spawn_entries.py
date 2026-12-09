"""A spawn's creature (2026-12-07): a creature row whose id is 0 is one the game picks when it spawns, from
creature_spawn_entry or its spawn group; every reader of the dump's spawns resolves it the same way
(classicdb.spawn_entries). killtime had counted the Stockade's mobs as 28 of its 105, and 1,763 open-world spawns
(Westfall's coast murlocs, Stranglethorn's panthers and tigers, the Plaguelands' beasts) the same way."""
import pytest

from wowgold import classicdb as C
from wowgold import floors as F
from wowgold import killtime as KT
from wowgold import questnotes as N

SPAWN_COLS = {"creature": ["guid", "id", "map", "position_x", "position_y", "position_z", "MovementType"],
              "creature_spawn_entry": ["guid", "entry"],
              "spawn_group": ["Id", "Name", "Type", "MaxCount"],
              "spawn_group_spawn": ["Id", "Guid", "SlotId", "Chance"],
              "spawn_group_entry": ["Id", "Entry", "MinCount", "MaxCount", "Chance"]}


def _spawns():
    """guid 1: mob 10's own; 2: 11 or 12 (creature_spawn_entry); 3, 4: the group 50's (13 at 25%, 14 and 15 the rest
    alike); 5-7: Hogger's three spots, one up at once (group 51, MaxCount 1); 8: a gameobject group's guid (60) that's
    also a creature's, id 0 with nothing to pick: none; 9: id 0, nothing anywhere: none"""
    def row(g, e, m=0, x=0.0, y=0.0, z=0.0, mv=0):
        return [str(g), str(e), str(m), str(x), str(y), str(z), str(mv)]
    data = {"creature": [row(1, 10, x=5), row(2, 0, x=10), row(3, 0, x=20), row(4, 0, m=1, x=30),
                         row(5, 16, x=40), row(6, 16, x=41), row(7, 16, x=42), row(8, 0, x=50), row(9, 0, m=36, x=60)],
            "creature_spawn_entry": [["2", "11"], ["2", "12"]],
            "spawn_group": [["50", "camp", "0", "0"], ["51", "Hogger", "0", "1"], ["60", "Ore", "1", "1"]],
            "spawn_group_spawn": [["50", "3", "0", "0"], ["50", "4", "1", "0"], ["51", "5", "0", "0"],
                                  ["51", "6", "1", "0"], ["51", "7", "2", "0"], ["60", "8", "0", "0"]],
            "spawn_group_entry": [["50", "13", "0", "0", "25"], ["50", "14", "0", "0", "0"], ["50", "15", "0", "0", "0"],
                                  ["60", "2047", "0", "0", "0"]]}
    return data, dict(SPAWN_COLS)


def test_a_spawns_creatures_are_its_own_its_lists_or_its_groups():
    ent = C.spawn_entries(*_spawns())
    assert ent[1] == ((10, 1.0),)
    assert ent[2] == ((11, 0.5), (12, 0.5))                                  # (creature_spawn_entry: each as likely)
    assert dict(ent[3]) == pytest.approx({13: 0.25, 14: 0.375, 15: 0.375})   # (a Chance; the rest shared alike)
    assert ent[4] == ent[3]
    assert [w for _, w in ent[5]] == pytest.approx([1 / 3])                  # (one Hogger at a time over three spots)
    assert ent[8] == () and ent[9] == ()                                     # (a gameobject group's guid isn't one)


def test_counts_places_and_one_spawn_npcs_go_by_every_spawn():
    data, cols = _spawns()
    n = C.spawn_counts(data, cols, maps=(0, 1))
    assert n == pytest.approx({10: 1, 11: 0.5, 12: 0.5, 13: 0.5, 14: 0.75, 15: 0.75, 16: 1.0})
    assert C.spawn_counts(data, cols, maps=(0,)) == pytest.approx({10: 1, 11: 0.5, 12: 0.5, 13: 0.25, 14: 0.375,
                                                                     15: 0.375, 16: 1.0})
    places = C.spawn_places(data, cols, "position_x")
    assert sorted(float(x) for _, x in places[16]) == [40, 41, 42] and [(w, float(x)) for w, x in places[11]] == [(0.5, 10)]
    # one spawn, always it: 10; 11 and 12 share theirs; 13-16 have more than one
    assert C.spawn1(data, cols) == {10: (0, 5.0, 0.0)}


def test_the_import_keeps_the_one_spawn_npcs():
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.executescript(C.SCHEMA)
    C._places(con, *_spawns())
    assert con.execute("SELECT npc, map, x, y FROM classic_spawn1").fetchall() == [(10, 0, 5.0, 0.0)]


def test_without_its_spawn_tables_or_a_guid_a_row_is_its_own_id():
    data, cols = _spawns()
    bare = {"creature": data["creature"]}
    assert C.spawn_counts(bare, {"creature": cols["creature"]}) == {10: 1.0, 16: 3.0}
    ids = {"creature": [["10", "0"], ["0", "0"], ["10", "1"]]}
    assert C.spawn_counts(ids, {"creature": ["id", "map"]}, maps=(0,)) == {10: 1.0}


def test_an_npc_with_another_spawn_its_group_may_put_it_at_doesnt_walk_one_route():
    cols = {"creature": ["guid", "id", "map", "position_x", "position_y", "MovementType"],
            "creature_spawn_entry": ["guid", "entry"],
            "creature_movement": ["Id", "Point", "PositionX", "PositionY"],
            "creature_movement_template": ["Entry", "PathId", "Point", "PositionX", "PositionY"]}
    data = {"creature": [["1", "10", "0", "0", "0", "2"], ["2", "0", "0", "300", "0", "0"],   # 10, and 10 or 11 at guid 2
                         ["3", "12", "0", "0", "0", "2"]],
            "creature_spawn_entry": [["2", "10"], ["2", "11"]],
            "creature_movement": [["1", "1", "0", "0"], ["1", "2", "40", "0"], ["3", "1", "0", "0"], ["3", "2", "40", "0"]],
            "creature_movement_template": []}
    assert sorted(C.walks(data, cols)) == [12]


def test_floors_judge_an_npc_at_its_picked_spawns_and_the_ground_counts_them_once():
    cols = {"creature": ["guid", "id", "map", "position_x", "position_y", "position_z"],
            "creature_spawn_entry": ["guid", "entry"],
            "creature_template": ["Entry", "InhabitType"], "gameobject_template": ["entry", "type"]}
    data = {"creature": [["1", "10", "0", "1", "2", "3"], ["2", "0", "0", "4", "5", "6"]],
            "creature_spawn_entry": [["2", "11"], ["2", "12"], ["2", "12"]],   # (12 twice: two in three)
            "creature_template": [["10", "1"], ["11", "1"], ["12", "1"]], "gameobject_template": []}
    assert sorted((k, i, x) for k, i, _, x, *_ in F.all_spawns(data, cols)) == [("n", 10, 1.0), ("n", 11, 4.0),
                                                                                ("n", 12, 4.0)]
    assert sorted((k, i, x) for k, i, _, x, *_ in F.ground_points(data, cols)) == [("n", 10, 1.0), ("n", 12, 4.0)]


def test_a_giver_picked_by_its_spawn_is_one_that_stands_all_year():
    data = {"game_event": [["2", "Feast of Winter Veil"]], "game_event_quest": [],
            "creature": [["1", "500"], ["2", "0"]], "creature_spawn_entry": [["2", "500"], ["2", "501"]],
            "game_event_creature": [["1", "2"]],
            "creature_questrelation": [["500", "200"], ["501", "201"]],
            "gameobject": [], "game_event_gameobject": [], "gameobject_questrelation": []}
    cols = {"game_event": ["entry", "description"], "game_event_quest": ["quest", "event"], "creature": ["guid", "id"],
            "creature_spawn_entry": ["guid", "entry"], "game_event_creature": ["guid", "event"],
            "creature_questrelation": ["id", "quest"], "gameobject": ["guid", "id"],
            "game_event_gameobject": ["guid", "event"], "gameobject_questrelation": ["id", "quest"]}
    assert C.quest_events(data, cols) == set()   # (500 stands all year at guid 2 too)


def test_a_target_its_spawn_group_picks_has_a_spawn_of_its_own():
    data = {"creature_template": [["5000", "Grouped Mob"], ["5001", "Script Mob"]],
            "creature": [["1", "0"]], "creature_spawn_entry": [],
            "spawn_group_spawn": [["70", "1"]], "spawn_group_entry": [["70", "5000"]],
            "dbscripts_on_quest_start": [["903", "10", "5000"], ["904", "10", "5001"]],
            "quest_template": [["903", "0", "0", "5000", "0"], ["904", "0", "0", "5001", "0"]]}
    cols = {"creature_template": ["Entry", "Name"], "creature": ["guid", "id"], "creature_spawn_entry": ["guid", "entry"],
            "spawn_group_spawn": ["Id", "Guid"], "spawn_group_entry": ["Id", "Entry"],
            "dbscripts_on_quest_start": ["id", "command", "datalong"],
            "quest_template": ["entry", "LimitTime", "SrcItemId", "ReqCreatureOrGOId1", "ReqItemId1"]}
    out = N.derive(data, cols)
    assert 903 not in out          # (5000 is the group's: spawned, no "appears once you take the quest")
    assert out[904] == ["Script Mob appears once you take the quest."]


def _mob(e, lv, hp, rank="0"):
    return {"Entry": str(e), "MinLevel": str(lv), "MaxLevel": str(lv), "MinLevelHealth": str(hp),
            "MaxLevelHealth": str(hp), "MinMeleeDmg": "10", "MaxMeleeDmg": "10", "MeleeBaseAttackTime": "2000",
            "Armor": "100", "Rank": rank, "Civilian": "0", "NpcFlags": "0", "CreatureType": "1", "LootId": "0",
            "MinLootGold": "0", "MaxLootGold": "0"}


def test_the_kill_models_open_world_mob_counts_its_id_0_spawns():
    ct = list(_mob(1, 10, 0))
    mobs = [_mob(1, 10, 100), _mob(2, 10, 300)]
    # mob 1: one spawn of its own; mob 2: three id 0 spawns that are always it (creature_spawn_entry) and one in a
    # dungeon (map 36): the median is 2's
    spawns = [["1", "1", "0"], ["2", "0", "0"], ["3", "0", "1"], ["4", "0", "0"], ["5", "2", "36"]]
    data = {"creature_template": [[m[c] for c in ct] for m in mobs], "creature": spawns,
            "creature_spawn_entry": [["2", "2"], ["3", "2"], ["4", "2"]]}
    cols = {"creature_template": ct, "creature": ["guid", "id", "map"], "creature_spawn_entry": ["guid", "entry"]}
    assert KT.derive_tables(data, cols)["mob"][10][0] == 300.0
    data["creature_spawn_entry"] = []   # (without them: one each, the lower middle)
    assert KT.derive_tables(data, cols)["mob"][10][0] == 100.0


# ------------------------------------------------------------------------------- an object spawn's object, the same way

def _objects():
    """gameobject guids: 1 a chair of its own (50); 2 id 0, a Plaguebloom (60) by gameobject_spawn_entry; 3, 4 id 0 in
    the ore group 70 (Type 1, MaxCount 1: one of the two up), a Mithril Deposit (61) at 75%, a Truesilver Deposit (62)
    the rest; 5 id 0 whose guid is also in the creature group 80 (Type 0): not that group's; 6 id 0 in group 90, which
    has no spawn_group row: an object group isn't guessed, none"""
    def row(g, e, x=0.0, z=0.0):
        return [str(g), str(e), "0", str(x), "0", str(z)]
    data = {"gameobject": [row(1, 50, x=1), row(2, 0, x=2), row(3, 0, x=3), row(4, 0, x=4), row(5, 0, x=5),
                           row(6, 0, x=6)],
            "gameobject_spawn_entry": [["2", "60"]],
            "spawn_group": [["70", "ore", "1", "1"], ["80", "camp", "0", "0"]],
            "spawn_group_spawn": [["70", "3", "0", "0"], ["70", "4", "1", "0"], ["80", "5", "0", "0"], ["90", "6", "0", "0"]],
            "spawn_group_entry": [["70", "61", "0", "0", "75"], ["70", "62", "0", "0", "0"], ["80", "10", "0", "0", "0"],
                                  ["90", "63", "0", "0", "0"]],
            "gameobject_template": [["50", "7"], ["60", "3"], ["61", "3"], ["62", "3"], ["63", "3"]]}
    cols = {"gameobject": ["guid", "id", "map", "position_x", "position_y", "position_z"],
            "gameobject_spawn_entry": ["guid", "entry"], "gameobject_template": ["entry", "type"],
            **{t: SPAWN_COLS[t] for t in ("spawn_group", "spawn_group_spawn", "spawn_group_entry")}}
    return data, cols


def test_an_object_spawns_objects_are_its_own_its_list_or_its_object_groups():
    ent = C.object_entries(*_objects())
    assert ent[1] == ((50, 1.0),) and ent[2] == ((60, 1.0),)
    assert dict(ent[3]) == pytest.approx({61: 0.375, 62: 0.125})   # (75% / 25%, half the time up: 1 of 2)
    assert ent[4] == ent[3]
    assert ent[5] == () and ent[6] == ()   # (a creature group's guid isn't an object's; an unknown group: none)
    # and the creatures' own rule is unchanged: an object group's guid isn't a creature's
    data, cols = _spawns()
    data["spawn_group"].append(["70", "ore", "1", "1"])
    data["spawn_group_spawn"].append(["70", "9", "0", "0"])
    data["spawn_group_entry"].append(["70", "61", "0", "0", "0"])
    assert C.spawn_entries(data, cols)[9] == ()


def test_object_places_go_by_every_spawn_and_a_bare_table_by_its_ids():
    data, cols = _objects()
    places = C.spawn_places(data, cols, "position_x", kind="gameobject")
    assert sorted(float(x) for _, x in places[61]) == [3, 4] and [float(x) for _, x in places[60]] == [2]
    bare = {"gameobject": [["50", "0"], ["0", "0"]]}
    assert C.spawn_places(bare, {"gameobject": ["id", "map"]}, "map", kind="gameobject") == {50: [(1.0, "0")]}


def test_floors_judge_and_stand_on_an_objects_id_0_spawns():
    data, cols = _objects()
    assert sorted((k, i, x) for k, i, _, x, *_ in F.all_spawns(data, cols)) == [
        ("o", 50, 1.0), ("o", 60, 2.0), ("o", 61, 3.0), ("o", 61, 4.0), ("o", 62, 3.0), ("o", 62, 4.0)]
    # (the ground: each spot once, as the object it most often is)
    assert sorted((k, i, x) for k, i, _, x, *_ in F.ground_points(data, cols)) == [
        ("o", 50, 1.0), ("o", 60, 2.0), ("o", 61, 3.0), ("o", 61, 4.0)]


def test_an_object_giver_picked_by_its_spawn_counts_for_events():
    data = {"game_event": [["2", "Feast of Winter Veil"], ["3", "Noblegarden"]], "game_event_quest": [],
            "creature": [], "game_event_creature": [], "creature_questrelation": [],
            "gameobject": [["1", "700"], ["2", "0"], ["3", "0"]],
            "gameobject_spawn_entry": [["2", "700"], ["3", "701"]],
            "game_event_gameobject": [["1", "2"], ["3", "3"]],
            "gameobject_questrelation": [["700", "300"], ["701", "301"]]}
    cols = {"game_event": ["entry", "description"], "game_event_quest": ["quest", "event"], "creature": ["guid", "id"],
            "game_event_creature": ["guid", "event"], "creature_questrelation": ["id", "quest"],
            "gameobject": ["guid", "id"], "gameobject_spawn_entry": ["guid", "entry"],
            "game_event_gameobject": ["guid", "event"], "gameobject_questrelation": ["id", "quest"]}
    # 700 stands all year at guid 2 (no event's); 701's only spawn is an id 0 one Noblegarden adds
    assert C.quest_events(data, cols) == {(301, "Noblegarden")}


def test_the_walking_maps_lifts_take_an_id_0_spawns_lift(monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import terrain as T
    data = {"gameobject_template": [["80", "11", "Lift"]],
            "gameobject": [["1", "80", "1", "0", "0", "0"], ["2", "0", "1", "10", "0", "40"]],
            "gameobject_spawn_entry": [["2", "80"]]}
    cols = {"gameobject_template": ["entry", "type", "name"],
            "gameobject": ["guid", "id", "map", "position_x", "position_y", "position_z"],
            "gameobject_spawn_entry": ["guid", "entry"], **SPAWN_COLS}
    monkeypatch.setattr(C, "dump_path", lambda: "dump")
    monkeypatch.setattr(C, "_read", lambda path, tables: ({t: data.get(t, []) for t in tables}, cols))
    assert T.lifts() == {1: [((0.0, 0.0), (10.0, 0.0)), ((10.0, 0.0), (0.0, 0.0))]}
