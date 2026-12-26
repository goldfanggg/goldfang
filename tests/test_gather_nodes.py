"""Where to gather by nodes up at once, not spots (2026-12-08, the owner). The quest data lists a spot under every node it
can become, so rare nodes looked common (Silver Vein 2,032 spots to Tin's 1,518; Mithril's best zone Arathi). The
Classic dump says what each spot is up as and how often (classicdb.pick_shares, pool_up, node_spawns: spawn shares and
pools, nested ones too); gamedata.expected_nodes puts that on the quest data's spots."""
import sqlite3

import pytest

from wowgold import classicdb as C
from wowgold import gamedata as G

# ------------------------------------------------------------------------------------------------- one pool's members


def test_a_max_limit_1_pool_rolls_its_chances_then_its_plain_members():
    # Redridge's multinode spot: Copper 33.3, Silver 33.3, Tin no chance. A roll under 33.3: Copper or Silver, one at
    # random; else Tin
    s = C.pick_shares([("copper", 33.3333), ("silver", 33.3333), ("tin", 0)], 1)
    assert s == pytest.approx({"copper": 1 / 6, "silver": 1 / 6, "tin": 2 / 3}, abs=1e-4)
    # different chances: a roll under 10 either (half each), 10 to 50 the 50's only
    s = C.pick_shares([("a", 10), ("b", 50), ("c", 0)], 1)
    assert s == pytest.approx({"a": 0.05, "b": 0.05 + 0.40, "c": 0.5})


def test_chances_under_100_with_no_plain_member_fall_back_to_a_chanced_one():
    # the Hinterlands' spots: Mithril, Truesilver, Gold 14.29 each, nothing else: no roll wins 6 times in 7 and cmangos
    # takes one of them (the first of a shuffle): a third each, the spot never empty
    s = C.pick_shares([("mithril", 14.2857), ("truesilver", 14.2857), ("gold", 14.2857)], 1)
    assert s == pytest.approx({"mithril": 1 / 3, "truesilver": 1 / 3, "gold": 1 / 3})
    assert sum(C.pick_shares([("copper", 33.3333)], 1).values()) == pytest.approx(1.0)   # (Westfall's: always Copper)


def test_max_limit_over_1_takes_that_many_at_random_chances_aside_and_0_none():
    assert C.pick_shares([("a", 0), ("b", 0), ("c", 0), ("d", 0)], 1) == pytest.approx({k: 0.25 for k in "abcd"})
    assert C.pick_shares([("a", 50), ("b", 0), ("c", 0), ("d", 0)], 2) == pytest.approx({k: 0.5 for k in "abcd"})
    assert C.pick_shares([("a", 0), ("b", 0)], 5) == {"a": 1.0, "b": 1.0}
    assert C.pick_shares([("a", 0), ("b", 0)], 0) == {"a": 0.0, "b": 0.0}
    assert C.pick_shares([], 1) == {}


# ------------------------------------------------------------------------------------------------- pools of pools

POOL_COLS = {"gameobject": ["guid", "id", "map", "position_x", "position_y"],
             "gameobject_template": ["entry", "type", "name"],
             "gameobject_spawn_entry": ["guid", "entry"],
             "pool_template": ["entry", "max_limit", "description"],
             "pool_gameobject": ["guid", "pool_entry", "chance", "description"],
             "pool_gameobject_template": ["id", "pool_entry", "chance", "description"],
             "pool_pool": ["pool_id", "mother_pool", "chance", "description"]}


def _pools():
    """An area (mother pool 100, max_limit 2) of four spots (pools 1-4, max_limit 1 each): spot 1 Tin (guid 11, no
    chance) or Silver (12, 20%), spots 2-4 Tin alone (21, 31, 41). Guid 50: a Copper in no pool. Guid 60: a Silver in
    pool 7, which has no pool_template row (under the highest: max_limit 0, never up). Guid 70: in pool 900, over the
    highest pool id (not a pool: up as any other). Guids 80, 81: Peacebloom, both in pool 5 (max_limit 1) by
    pool_gameobject_template. Guid 90: id 0, Tin or Copper (gameobject_spawn_entry), in spot pool 6 of mother 101
    (max_limit 1, two spots: 6 at 25%, 8 the rest)"""
    def go(g, e, x=0.0, y=0.0):
        return [str(g), str(e), "0", str(x), str(y)]
    data = {"gameobject": [go(11, 1732, 10), go(12, 1733, 10), go(21, 1732, 100), go(31, 1732, 200), go(41, 1732, 300),
                           go(50, 1731, 400), go(60, 1733, 500), go(70, 1733, 600), go(80, 1618, 700),
                           go(81, 1618, 800), go(90, 0, 900), go(91, 1732, 1000)],
            "gameobject_template": [["1731", "3", "Copper Vein"], ["1732", "3", "Tin Vein"], ["1733", "3", "Silver Vein"],
                                    ["1618", "3", "Peacebloom"], ["9999", "3", "Battered Chest"]],
            "gameobject_spawn_entry": [["90", "1732"], ["90", "1731"]],
            "pool_template": [["100", "2", "area"], ["101", "1", "area 2"], *[[str(p), "1", f"spot {p}"]
                                                                              for p in (1, 2, 3, 4, 5, 6, 8)]],
            "pool_gameobject": [["11", "1", "0", ""], ["12", "1", "20", ""], ["21", "2", "0", ""], ["31", "3", "0", ""],
                                ["41", "4", "0", ""], ["60", "7", "0", ""], ["70", "900", "0", ""], ["90", "6", "0", ""],
                                ["91", "8", "0", ""]],
            "pool_gameobject_template": [["1618", "5", "0", ""]],
            "pool_pool": [["1", "100", "0", ""], ["2", "100", "0", ""], ["3", "100", "0", ""], ["4", "100", "0", ""],
                          ["6", "101", "25", ""], ["8", "101", "0", ""]]}
    return data, dict(POOL_COLS)


def test_a_spawns_share_is_its_share_in_its_pool_times_its_pools_in_the_pool_above():
    up = C.pool_up(*_pools())
    # two of the four spots up: each spot half the time; spot 1 Silver 20% of that, Tin 80%
    assert up[11] == pytest.approx(0.5 * 0.8) and up[12] == pytest.approx(0.5 * 0.2)
    assert up[21] == up[31] == up[41] == pytest.approx(0.5)
    assert 50 not in up and 70 not in up       # (no pool; a pool id over the highest isn't one)
    assert up[60] == 0.0                         # (a pool with no pool_template row: max_limit 0, never up)
    assert up[80] == up[81] == pytest.approx(0.5)   # (by its object: pool_gameobject_template)
    assert up[90] == pytest.approx(0.25) and up[91] == pytest.approx(0.75)   # (the mother's chances: 25%, the rest)


def test_node_spawns_are_each_spawns_nodes_by_their_share_and_never_up_ones_left_out():
    rows = {(g, n): up for g, n, _m, _x, _y, up in C.node_spawns(*_pools())}
    assert rows[(11, "Tin Vein")] == pytest.approx(0.4) and rows[(12, "Silver Vein")] == pytest.approx(0.1)
    assert rows[(50, "Copper Vein")] == 1.0 and rows[(70, "Silver Vein")] == 1.0
    assert (60, "Silver Vein") not in rows       # (never up)
    # (id 0: Tin or Copper, half each, its spot up a quarter of the time)
    assert rows[(90, "Tin Vein")] == pytest.approx(0.125) and rows[(90, "Copper Vein")] == pytest.approx(0.125)
    assert all(n != "Battered Chest" for _g, n in rows)
    # the area's Tin: 0.4 + 3 x 0.5 + 0.125 + 0.75; its Silver 0.1 + 1 (guid 70): 5 spawns listing Tin, 3 Silver
    tin = sum(v for (g, n), v in rows.items() if n == "Tin Vein")
    assert tin == pytest.approx(0.4 + 1.5 + 0.125 + 0.75)


def test_the_import_writes_the_nodes():
    con = sqlite3.connect(":memory:")
    con.executescript(C.SCHEMA)
    con.executemany("INSERT INTO classic_node VALUES (?,?,?,?,?,?)", C.node_spawns(*_pools()))
    assert con.execute("SELECT up FROM classic_node WHERE guid=12 AND name='Silver Vein'").fetchone()[0] == pytest.approx(0.1)
    assert set(C.NODE_TABLES) >= {"pool_template", "pool_gameobject", "pool_gameobject_template", "pool_pool",
                                  "gameobject_spawn_entry", "gameobject_template"}


# ------------------------------------------------------------------------------------------------- on Forever's spots

# a zone's frame: x% = -0.1 * world y + 50, y% = -0.1 * world x + 50 (world (0, 0) is the map's middle; 10 yards a percent)
FRAMES = {10: (0, (-0.1, 50.0), (-0.1, 50.0)), 20: (0, (-0.1, 50.0), (-0.1, 0.0))}
PROF = {"Tin Vein": "M", "Silver Vein": "M", "Copper Vein": "M", "Mithril Deposit": "M", "Peacebloom": "H",
        "New Ore": "M"}


def at(zone, wx, wy):
    """a world spot's map percent in a zone (FRAMES)"""
    _m, (a, b), (c, d) = FRAMES[zone]
    return (a * wy + b, c * wx + d)


def test_a_spot_listed_under_every_node_it_can_become_counts_as_the_dump_says():
    # zone 10: ten spots the quest data lists under both Tin and Silver; the dump: Tin 5 times in 6, Silver 1 in 6, one of
    # them up at a time (0.5 each), so 10 x 0.5: 4.17 Tin, 0.83 Silver up at once, not 10 Silver and 10 Tin
    classic, pts = [], []
    for i in range(10):
        wx, wy = 20.0 * i, 0.0
        classic += [(i * 2, "Tin Vein", 0, wx, wy, 0.5 * 5 / 6), (i * 2 + 1, "Silver Vein", 0, wx, wy, 0.5 / 6)]
        pts.append(at(10, wx + 1, wy))   # (the quest data a yard off)
    spots = {"Tin Vein": {10: list(pts)}, "Silver Vein": {10: list(pts)}}
    rep = {}
    out = G.expected_nodes(spots, classic, FRAMES, PROF, rep)
    assert out["Tin Vein"][10][0] == pytest.approx(10 * 0.5 * 5 / 6, abs=0.01)
    assert out["Silver Vein"][10][0] == pytest.approx(10 * 0.5 / 6, abs=0.01)
    assert rep["matched"] == 10 and rep["loose"] == 0 and rep["classic_unmatched"] == 0


def test_the_dump_decides_what_a_spot_is_and_a_classic_spot_forever_hasnt_isnt_counted():
    # the quest data lists Mithril at a spot the dump has as Iron only: none of it Mithril. A Classic Tin spot no quest data
    # spot is at: not counted
    classic = [(1, "Tin Vein", 0, 0.0, 0.0, 1.0), (2, "Tin Vein", 0, 500.0, 0.0, 1.0)]
    spots = {"Tin Vein": {10: [at(10, 0, 0)]}, "Mithril Deposit": {10: [at(10, 0, 0)]}}
    out = G.expected_nodes(spots, classic, FRAMES, PROF)
    assert out["Tin Vein"][10][0] == 1.0 and "Mithril Deposit" not in out


def test_each_classic_spot_is_one_quest_data_spots_and_the_zone_is_the_quest_datas():
    # two quest data spots 4 and 9 yards from one Classic spot: the nearer has it, the other is Forever's own (loose); a
    # spot in zone 20 that's also within zone 10's map: zone 20's
    classic = [(1, "Copper Vein", 0, 0.0, 0.0, 1.0)] + [(10 + i, "Copper Vein", 0, 0.0, 1000.0 + 50 * i, 0.6)
                                                         for i in range(6)]
    spots = {"Copper Vein": {10: [at(10, 4, 0), at(10, 9, 0)] + [at(10, 0, 1000 + 50 * i) for i in range(6)]}}
    rep = {}
    out = G.expected_nodes(spots, classic, FRAMES, PROF, rep)
    assert rep["matched"] == 7 and rep["loose"] == 1
    # the loose one counts what a Copper spot has up in zone 10 on average: (1 + 6 x 0.6) / 7
    assert out["Copper Vein"][10][0] == pytest.approx(1 + 6 * 0.6 + (1 + 6 * 0.6) / 7, abs=0.01)
    out = G.expected_nodes({"Copper Vein": {20: [at(20, 0, 0)]}}, classic, FRAMES, PROF)
    assert list(out["Copper Vein"]) == [20]


def test_forevers_own_spots_keep_the_quest_datas_at_a_classic_spots_worth():
    # zone 10 has Classic Tin/Silver spots (1 up each: Tin 0.9, Silver 0.1). A Forever-only spot listing Tin and Silver:
    # Tin 0.9, Silver 0.1 (their averages); one listing six ores is one spot, no more than a Classic spot's 1; a Forever
    # ore Classic hasn't: a Classic spot's worth; a zone with no frame (30): the same, by the averages over every zone
    classic = []
    for i in range(6):
        classic += [(i * 2, "Tin Vein", 0, 30.0 * i, 0.0, 0.9), (i * 2 + 1, "Silver Vein", 0, 30.0 * i, 0.0, 0.1)]
    base = [at(10, 30.0 * i, 0.0) for i in range(6)]
    far = at(10, 0.0, 400.0)
    spots = {"Tin Vein": {10: base + [far], 30: [(5.0, 5.0)]}, "Silver Vein": {10: base + [far]}}
    out = G.expected_nodes(spots, classic, FRAMES, PROF)
    assert out["Tin Vein"][10][0] == pytest.approx(6 * 0.9 + 0.9) and out["Silver Vein"][10][0] == pytest.approx(0.7)
    assert out["Tin Vein"][30][0] == pytest.approx(0.9)   # (no frame: Tin's average spot over every zone)
    many = {n: {10: base + [far]} for n in ("Tin Vein", "Silver Vein", "Copper Vein", "Mithril Deposit")}
    out = G.expected_nodes(many, classic, FRAMES, PROF)
    loose = sum(out[n][10][0] for n in many) - 6 * 1.0
    assert loose == pytest.approx(1.0)   # (four ores listed, Copper and Mithril new to the dump: still one spot's worth)
    out = G.expected_nodes({"New Ore": {10: [far]}}, classic, FRAMES, PROF)
    assert out["New Ore"][10][0] == pytest.approx(1.0)


def test_without_the_dump_a_spot_is_one_node_shared_alike():
    spots = {"Tin Vein": {10: [(1.0, 1.0), (2.0, 2.0)]}, "Silver Vein": {10: [(1.0, 1.0)]}}
    out = G.expected_nodes(spots, [], {}, PROF)
    assert out["Tin Vein"][10][0] == pytest.approx(1.5) and out["Silver Vein"][10][0] == pytest.approx(0.5)


def test_herbs_and_ores_are_matched_within_their_profession():
    classic = [(1, "Peacebloom", 0, 0.0, 0.0, 0.3)]
    out = G.expected_nodes({"Tin Vein": {10: [at(10, 0, 0)]}}, classic, FRAMES, PROF)
    assert out["Tin Vein"][10][0] == 1.0     # (loose: the herb there isn't its spot; no Classic ore at all: 1)


# ------------------------------------------------------------------------------------------------- the advice


def test_the_advice_goes_where_most_are_up_not_where_most_spots_are_listed(monkeypatch):
    # zone 10: 300 spots listed as Silver, the dump's Silver 1 in 20 of them (15 up); zone 20: 60 Silver spots, half the time
    # up (30). By spots: zone 10; by nodes up: zone 20
    from wowgold import questie as Q
    out = {"Silver Vein": {10: [15.0, 50, 50], 20: [30.0, 40, 40]}, "Tin Vein": {10: [285.0, 50, 50]}}
    monkeypatch.setattr(G, "gather_nodes", lambda addons, con=None: out)
    monkeypatch.setattr(Q, "available", lambda addons: True)
    monkeypatch.setattr(Q, "_zones", lambda addons: {10: "Arathi Highlands", 20: "Ashenvale"})
    assert G.node_zone(None, "addons", "Silver Vein") == ("Ashenvale", None)
    assert [(z, n) for z, _l, n in G.node_zones(None, "addons", "Silver Vein")] == [("Ashenvale", 30.0),
                                                                                    ("Arathi Highlands", 15.0)]
    assert G.node_zones(None, "addons", "Silver Vein", faction="H", n=1)[0][0] == "Ashenvale"


def test_the_quest_data_writes_nodes_up_at_once_as_whole_numbers():
    # (Quests.lua's nodes: "M:75|zone:count:x,y;...", most up first; the addon reads whole numbers; a rare one at least 1)
    from wowgold import questdb as QD
    per = {10: [0.3, 50.0, 50.0], 20: [9.4, 40.0, 40.5]}
    assert QD.node_row("M", 75, per) == "M:75|20:9:40,40.5;10:1:50,50"
    many = {z: [float(z), 1.0, 1.0] for z in range(1, 10)}
    assert QD.node_row("H", 1, many).count(";") == QD.NODE_ZONES - 1 and QD.node_row("H", 1, many).startswith("H:1|9:9:")
    few = {z: [z / 4, 1.0, 1.0] for z in range(1, 10)}
    assert QD.node_row("H", 1, few).count(";") == QD.NODE_ZONES - 1 and QD.node_row("H", 1, few).endswith("|3,2")


def test_gather_nodes_are_read_again_after_a_new_import(monkeypatch):
    # (the 2026-12-08 review: kept by row count and last rowid, a re-import ending on the same two gave the old answer)
    import sqlite3
    from wowgold import gamedata as G
    calls = []
    monkeypatch.setattr(G, "_gather_nodes", lambda addons, con: calls.append(1) or {"n": len(calls)})
    G._GATHER.clear()
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE classic_meta (k TEXT PRIMARY KEY, v TEXT)")
    con.execute("INSERT INTO classic_meta VALUES ('dump', 'x.sql.gz v20'), ('imported', '1')")
    assert G.gather_nodes("A", con) == G.gather_nodes("A", con) == {"n": 1}   # (kept)
    con.execute("UPDATE classic_meta SET v='2' WHERE k='imported'")             # (imported again)
    assert G.gather_nodes("A", con) == {"n": 2}
    bare = sqlite3.connect(":memory:")                                         # (no import marker: never kept)
    G.gather_nodes("A", bare); G.gather_nodes("A", bare)
    assert len(calls) == 4
    G._GATHER.clear()
