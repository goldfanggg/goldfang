"""Goldfang's activity log: minute buckets, quest turn-ins and classified loot (in-game side)."""
from tests.test_addon_lua import load_addon

SETUP = """
MOCK.resting, MOCK.fishing, MOCK.source = false, false, nil
IsResting = function() return MOCK.resting end
IsFishingLoot = function() return MOCK.fishing end
GetLootSourceInfo = function() return MOCK.source end
MOCK.maxxp = 36400
UnitXPMax = function() return MOCK.maxxp end
C_Timer.After = function(_, fn) MOCK.after = fn end
"""


def test_minutes_quests_and_loot_are_logged():
    L, ns = load_addon(None, setup=SETUP)
    L.execute("""
        MOCK.gametime = 0; MOCK.money = 1000; MOCK.level = 26; MOCK.xp = 30000
        MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
        local tick = MOCK.tickers[#MOCK.tickers]                 -- Activity's minute ticker
        -- a quest turn-in: XP and gold
        MOCK.xp = 31000; MOCK.money = 1500; MOCK.fire('PLAYER_MONEY'); MOCK.fire('QUEST_TURNED_IN', 1234, 1000, 500)
        -- loot a mob: coin and a cloth
        MOCK.source = 'Creature-0-1-2-3-4-5'; MOCK.fire('LOOT_OPENED')
        MOCK.money = 1530; MOCK.fire('PLAYER_MONEY'); MOCK.counts[2589] = 2; MOCK.fire('LOOT_CLOSED'); MOCK.after()
        -- a fishing catch
        MOCK.fishing = true; MOCK.source = nil; MOCK.fire('LOOT_OPENED'); MOCK.counts[6303] = 1; MOCK.fire('LOOT_CLOSED'); MOCK.after()
        MOCK.fishing = false
        -- a mining node
        MOCK.source = 'GameObject-0-1-2-3-4-5'; MOCK.fire('LOOT_OPENED'); MOCK.counts[2771] = 2; MOCK.fire('LOOT_CLOSED'); MOCK.after()
        -- level up inside the next minute: 36400 max, 31000 -> level 27 with 600 XP
        MOCK.level = 27; MOCK.xp = 600
        MOCK.gametime = 60; tick()
        -- a minute in town: nothing earned, nothing logged
        MOCK.resting = true; MOCK.gametime = 120; tick()
    """)
    db = L.globals().GoldfangDB
    m = [ns.MinuteRow(x) for x in db.minutes.values()]   # (a string a row since 2026-11-27)
    assert len(m) == 1 and m[0].f == 60 and m[0].x == 1000 + 5400 + 600 and m[0].m == 530
    q = db.quests[1]
    assert (q.q, q.x, q.m) == (1234, 1000, 500)
    loot = [(x.k, dict(x["items"]), x.coin) for x in map(ns.LootRow, db.loot.values())]
    assert loot == [("mob", {2589: 2}, 30), ("fish", {6303: 1}, 0), ("node", {2771: 2}, 0)]


# ---------------------------------------------------------------- pipeline: classification, rates, route
import pytest  # noqa: E402

from wowgold import activity as Y  # noqa: E402
from tests.test_analytics import BAR, ORE, T0, con  # noqa: E402,F401


def _minutes(con, start, n, money=0, xp=0):  # noqa: F811
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', ?, 60, ?, ?)",
                    [(start + 60 * i, xp, money) for i in range(n)])


def test_minutes_are_labelled_by_what_happened_around_them(con):  # noqa: F811
    _minutes(con, T0, 40, money=100, xp=250)                 # 40 min questing...
    con.executemany("INSERT INTO addon_quests VALUES ('Tarn Ember', ?, ?, 1000, 500)", [(T0 + 600, 1), (T0 + 1800, 2)])
    _minutes(con, T0 + 6000, 30, money=0, xp=0)              # ...then 30 min fishing
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'fish', ?, 1)", [(T0 + 6000 + 60 * i, ORE) for i in range(30)])
    _minutes(con, T0 + 9000, 20, money=50, xp=400)            # ...then 20 min killing mobs, no quests
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'mob', ?, 1)", [(T0 + 9000 + 60 * i, BAR) for i in range(20)])
    con.execute("INSERT INTO apphelper_blocks VALUES (9,'AUCTIONDB_REGION_SALE','Forever-US',1,3,1)")   # ore trades: liquid
    con.execute("INSERT INTO apphelper_values VALUES (9, ?, 'DBRegionSoldPerDay', 30.0)", (f"i:{ORE}",))
    modes = Y.classify(con, "Tarn Ember")["mode"].value_counts().to_dict()
    assert modes == {"questing": 40, "fishing": 30, "grinding": 20}
    m = Y.measured(con, "Tarn Ember", None)
    assert m["questing"]["hours"] == pytest.approx(40 / 60) and m["questing"]["xph"] == pytest.approx(15000)
    assert m["questing"]["gph"] == pytest.approx(6000)       # 100c a minute
    ore = Y.item_values(con, None)[ORE]
    assert m["fishing"]["xph"] == 0 and ore > 0 and m["fishing"]["loot"] == pytest.approx(30 * ore)
    assert m["fishing"]["gph"] == pytest.approx(60 * ore)   # 30 catches in half an hour
    assert m["grinding"]["xph"] == pytest.approx(24000)


def test_route_takes_the_fewest_hours():
    rates = {"questing": {"xph": 15000, "gph": 9000, "label": "Quest", "source": "measured"},
             "fishing": {"xph": 0, "gph": 6000, "label": "Fish", "source": "estimate"},
             "gathering+": {"xph": 0, "gph": 31000, "label": "Mine Iron", "source": "estimate", "overhead": 0.3,
                            "unlock": "first get Mining 118 -> 125"},
             "grinding": {"xph": 10000, "gph": 4000, "label": "Grind mobs", "source": "estimate"}}
    r = Y.route(rates, xp_needed=795000, gold_needed=1_000_000)
    # quest to 40 (53 h, ~477k), Iron for the rest (~523k / 31k = ~16.9 h) + the 0.3 h unlock
    assert [s["label"] for s in r["segments"]] == ["Quest", "Mine Iron"]
    assert r["segments"][0]["hours"] == pytest.approx(53.0) and r["segments"][1]["hours"] == pytest.approx(523000 / 31000)
    assert r["hours"] == pytest.approx(53.0 + 523000 / 31000 + 0.3)
    assert r["segments"][1]["unlock"] == "first get Mining 118 -> 125"
    # if questing alone pays enough, that's the whole route
    r = Y.route(rates, xp_needed=795000, gold_needed=300000)
    assert [s["label"] for s in r["segments"]] == ["Quest"] and r["hours"] == pytest.approx(53.0)


def test_mining_measured_on_tin_is_valued_at_the_best_node_you_can_mine(con, monkeypatch):  # noqa: F811
    # 30 min of mining, 10 nodes (two ore each): the pace counts loot windows, the value counts the ore
    _minutes(con, T0, 30, money=20)
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'node', ?, 2)",
                    [(T0 + 180 * i, ORE) for i in range(10)])
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'node', ?, 1)",
                    [(T0 + 180 * i, BAR) for i in range(10)])      # same window as the ore: still one node each
    con.execute("INSERT INTO apphelper_blocks VALUES (9,'AUCTIONDB_REGION_SALE','Forever-US',1,3,1)")
    con.execute("INSERT INTO apphelper_values VALUES (9, ?, 'DBRegionSoldPerDay', 30.0)", (f"i:{ORE}",))
    m = Y.measured(con, "Tarn Ember", None)["gathering"]
    assert m["nodes"] == 10 and m["hours"] == pytest.approx(0.5)
    per_node = m["node_loot"] / 10
    # you can now mine a node worth more than what you measured on: same pace (20 nodes/h), the better value
    monkeypatch.setattr(Y, "measured", lambda *a: {"gathering": m})
    monkeypatch.setattr(Y, "estimates", lambda *a: {"gathering": {"xph": 0, "gph": 25 * 1000, "label": "Mine Iron",
                                                                   "node": "Iron Deposit", "node_value": per_node + 500}})
    r = Y.rates(con, "Tarn Ember", {}, "addons")["gathering"]
    assert r["gph"] == pytest.approx(m["gph"] + 20 * 500)
    assert r["source"].startswith("your pace over 0.5 h (20 nodes/h), valued as Iron Deposits")
    # measured on the best node already: the measurement stands
    monkeypatch.setattr(Y, "estimates", lambda *a: {"gathering": {"xph": 0, "gph": 1, "label": "Mine Tin", "node": "Tin Vein",
                                                                   "node_value": per_node}})
    r = Y.rates(con, "Tarn Ember", {}, "addons")["gathering"]
    assert r["gph"] == pytest.approx(m["gph"]) and r["source"] == "measured over 0.5 h"


def test_rates_come_from_your_latest_hours(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(Y, "RECENT_HOURS", 1.0)
    # 60 min of questing at low level (100c/min), then 60 min at a higher level (300c/min, more XP)
    _minutes(con, T0, 60, money=100, xp=200)
    _minutes(con, T0 + 4000, 60, money=300, xp=400)
    con.executemany("INSERT INTO addon_quests VALUES ('Tarn Ember', ?, ?, 1000, 500)",
                    [(T0 + 600 * i, i) for i in range(6)] + [(T0 + 4000 + 600 * i, 10 + i) for i in range(6)])
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'mob', ?, 1)",
                    [(T0 + 30, BAR)])                                   # old loot: not in the recent hour
    m = Y.measured(con, "Tarn Ember", None)["questing"]
    assert m["hours"] == pytest.approx(1.0) and m["gph"] == pytest.approx(18000) and m["xph"] == pytest.approx(24000)
    assert m["loot"] == 0
    monkeypatch.setattr(Y, "RECENT_HOURS", 5.0)                        # less than the window: everything counts
    m = Y.measured(con, "Tarn Ember", None)["questing"]
    assert m["hours"] == pytest.approx(2.0) and m["gph"] == pytest.approx(12000 + m["loot"] / 2)



def _tier_rates(monkeypatch, quest_nodes=20, quest_node_loot=20 * 300):
    """Measured: 2 h questing (10 nodes/h, Tin-valued) and 0.5 h mining (20 nodes/h); you can mine Iron, Mithril later."""
    meas = {"questing": {"hours": 2.0, "xp": 36000, "money": 10000, "loot": 10000, "gph": 10000, "xph": 18000,
                         "nodes": quest_nodes, "node_loot": quest_node_loot},
            "gathering": {"hours": 0.5, "xp": 5000, "money": 500, "loot": 7000, "gph": 15000, "xph": 10000,
                          "nodes": 10, "node_loot": 10 * 400}}
    est = {"questing": {"xph": 15000, "gph": 5000, "note": "estimate"},
           "gathering": {"xph": 0, "gph": 25 * 1100, "label": "Mine Iron", "node": "Iron Deposit", "node_value": 1100},
           "gathering++": {"xph": 0, "gph": 25 * 2200, "label": "Mine Mithril in Badlands", "node": "Mithril Deposit",
                           "node_value": 2200, "skill": 175, "points": 40, "level": 35, "zone": "Badlands"}}
    monkeypatch.setattr(Y, "measured", lambda *a: meas)
    monkeypatch.setattr(Y, "estimates", lambda *a: est)
    monkeypatch.setattr(Y, "node_zone", lambda con, addons, node, char=None: {"Iron Deposit": ("Arathi Highlands", 30)}.get(node, (None, None)))


def test_questing_nodes_are_valued_where_you_quest_next(monkeypatch):
    _tier_rates(monkeypatch)
    r = Y.rates(None, "Tarn Ember", {}, "addons")
    q = r["questing"]
    # 10 nodes/h measured at 3s each; questing among Iron Deposits makes each worth 11s: +80s/h
    assert q["gph"] == pytest.approx(10000 + 10 * (1100 - 300))
    assert q["label"] == "Quest in Iron zones" and q["zone"] == "Arathi Highlands" and q["level"] == 30
    # Mithril: your mining pace (20 nodes/h) at Mithril's value, and the mobs on the way (XP)
    m = r["gathering++"]
    assert m["gph"] == pytest.approx(15000 + 20 * (2200 - 400)) and m["xph"] == 10000 and m["skill"] == 175


def test_mithril_skill_comes_from_nodes_you_pass_while_levelling(monkeypatch):
    _tier_rates(monkeypatch)
    # 40 points = 50 nodes; levelling 180k XP at 18k/h passes 10 h x 10 nodes/h = 100 nodes: no extra mining time
    p = Y.plan_for(None, "Tarn Ember", {}, "addons", xp_needed=180000, gold_needed=500000, goal_level=40)
    assert p["rates"]["gathering++"]["overhead"] == 0
    assert "~50 more nodes, ~50 of them passed while leveling" in p["rates"]["gathering++"]["source"]
    segs = p["route"]["segments"]
    assert [s["label"] for s in segs] == ["Quest in Iron zones", "Mine Mithril in Badlands"]
    assert segs[0]["zone"] == "Arathi Highlands" and segs[1]["skill"] == 175
    # little levelling left: 18k XP passes 10 nodes, the other 40 are mining time at your 20 nodes/h
    p = Y.plan_for(None, "Tarn Ember", {}, "addons", xp_needed=18000, gold_needed=500000, goal_level=40)
    assert p["rates"]["gathering++"]["overhead"] == pytest.approx(40 / 20)
    # a goal below Mithril's zone level leaves it out
    p = Y.plan_for(None, "Tarn Ember", {}, "addons", xp_needed=180000, gold_needed=500000, goal_level=30)
    assert "gathering++" not in p["rates"]



def test_minutes_in_a_dungeon_are_marked():
    L, ns = load_addon(None, setup=SETUP + "MOCK.instance = false; IsInInstance = function() return MOCK.instance, MOCK.instance and 'party' or 'none' end")
    L.execute("""
        MOCK.gametime = 0; MOCK.money = 1000; MOCK.level = 30; MOCK.xp = 1000
        MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
        local tick = MOCK.tickers[#MOCK.tickers]
        MOCK.xp = 2000; MOCK.gametime = 60; tick()                    -- outside
        MOCK.instance = true; MOCK.xp = 3000; MOCK.gametime = 120; tick()   -- in a 5-man
    """)
    m = [ns.MinuteRow(x) for x in L.globals().GoldfangDB.minutes.values()]
    assert [x.d for x in m] == [None, 1]


def test_dungeon_runs_are_measured_per_instance(con):  # noqa: F811
    def dungeon(start, n, zone, money=200, xp=600):
        con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, dungeon) VALUES ('Tarn Ember', ?, 60, ?, ?, ?, 1)",
                        [(start + 60 * i, xp, money, zone) for i in range(n)])
    dungeon(T0, 40, "Scarlet Monastery")                     # run 1
    dungeon(T0 + 3600, 30, "Scarlet Monastery")              # run 2 (an hour later)
    dungeon(T0 + 9000, 20, "Razorfen Kraul", money=100)     # another instance
    _minutes(con, T0 + 2400, 3)                              # the walk out of run 1: dungeon time, not an instance
    con.execute("INSERT INTO items (item_id, name, quality, status) VALUES (9999, 'Green Sword', 'UNCOMMON', 200)")
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'mob', 9999, 1)", (T0 + 600,))
    modes = Y.classify(con, "Tarn Ember")["mode"].value_counts().to_dict()
    assert modes == {"dungeon": 93}
    m = Y.measured(con, "Tarn Ember", None)["dungeon"]
    assert m["hours"] == pytest.approx(93 / 60) and m["greens"] == 1
    sm, rfk = m["instances"]
    assert (sm["zone"], sm["runs"], sm["hours"]) == ("Scarlet Monastery", 2, pytest.approx(70 / 60))
    assert sm["xph"] == pytest.approx(36000) and rfk["zone"] == "Razorfen Kraul" and rfk["runs"] == 1
    r = Y.rates(con, "Tarn Ember", {}, None)["dungeon"]
    assert r["label"] == "Run dungeons (Scarlet Monastery most)"
    assert r["source"] == "measured over 1.6 h, 3 runs; 1 green+ drops at vendor value"


def test_a_profession_rank_missing_from_the_newest_datastore_copy_comes_from_an_earlier_one(con, tmp_path, monkeypatch):  # noqa: F811
    from wowgold import groups as G
    new, old, ds = tmp_path / "new.lua", tmp_path / "old.lua", tmp_path / "ds.lua"
    for f in (new, old, ds):
        f.write_text("x = 1", encoding="utf-8")
    con.execute("PRAGMA foreign_keys = OFF")
    con.executemany("INSERT INTO source_files (run_id, name, src_path, copy_path, mtime, size, sha256) VALUES (?, ?, '', ?, 0, 0, '')",
                    [(1, "DataStore_Crafts.lua", str(old)), (2, "DataStore_Crafts.lua", str(new)), (2, "DataStore.lua", str(ds))])
    ranks = {new: None, old: 133}
    monkeypatch.setattr(G, "learned_by_character", lambda d, c: {"Tarn Ember": {
        "Mining": {"rank": ranks[c], "max": 150 if ranks[c] else None, "spells": set()},
        "Blacksmithing": {"rank": 112, "max": 150, "spells": {1}}}})
    chars = G.characters(con)
    assert chars["Tarn Ember"]["Mining"]["rank"] == 133 and chars["Tarn Ember"]["Blacksmithing"]["rank"] == 112


def test_log_rows_are_strings_and_read_back_the_same_in_game_and_in_the_companion():
    # 2026-11-27, the owner: "go ahead with the memory fixes" (a table a row: ~650 bytes; 1.8 MB of the 10.6 MB after login)
    from wowgold import ingest
    L, ns = load_addon(None, setup=SETUP)
    m = {"t": 1795797038, "c": "Tarn Ember-Realm", "f": 58, "x": 1200, "m": -35, "z": "The Barrens", "s": 4, "tp": 2, "sn": 2}
    row = ns.MinuteString(L.table_from(m))
    assert isinstance(row, str) and len(row) < 80
    back = ns.MinuteRow(row)
    assert {k: back[k] for k in m} == m and back.d is None and back.op is None        # (spent money: negative)
    assert ingest.minute_row(row) == dict(m, d=None, op=None, rx=None, g=None, gi=None)
    loot = L.eval("function() return { t = 1795797040, c = 'Tarn Ember-Realm', k = 'mob', coin = 31, z = 'The Barrens', "
                  "items = { [2589] = 2, [4865] = 1 }, n = { [3103] = 1 } } end")()
    row = ns.LootString(loot)
    back = ns.LootRow(row)
    assert (back.k, back.coin, dict(back["items"]), dict(back.n)) == ("mob", 31, {2589: 2, 4865: 1}, {3103: 1})
    assert ingest.loot_row(row) == {"t": 1795797040, "c": "Tarn Ember-Realm", "k": "mob", "coin": 31, "z": "The Barrens",
                                    "items": {2589: 2, 4865: 1}, "n": {3103: 1}}
    assert ns.LootRow(ns.LootString(L.eval("function() return { t = 5, k = 'skin', items = {} } end")())).n is None
    assert ingest.minute_row({"t": 5}) == {"t": 5} and ingest.loot_row({"t": 5}) == {"t": 5}   # (older rows: tables)


def test_older_log_rows_are_made_strings_at_login():
    L, ns = load_addon(None, setup=SETUP)
    L.execute("""GoldfangDB = { minutes = { { t = MOCK.now - 60, c = 'Tarn Ember', f = 60, x = 10 } },
      loot = { { t = MOCK.now - 30, c = 'Tarn Ember', k = 'node', items = { [2771] = 2 }, coin = 0 } } }
      MOCK.fire('ADDON_LOADED', 'Goldfang')""")
    m, lt = L.execute("return GoldfangDB.minutes[1]"), L.execute("return GoldfangDB.loot[1]")
    assert isinstance(m, str) and isinstance(lt, str)
    assert ns.MinuteRow(m).x == 10 and dict(ns.LootRow(lt)["items"]) == {2771: 2}
