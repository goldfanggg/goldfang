"""Rested XP and the group's size in the activity log (2026-12-07): the addon's minute rows, the companion's reading of
them, the XP rates without the rested bonus, the shared rates' added fields, and the dungeon-run measure."""
import gzip
import json

import pytest

from tests.test_addon_lua import load_addon
from wowgold import db as D
from wowgold import ingest

SETUP = """
MOCK.resting = false
IsResting = function() return MOCK.resting end
MOCK.maxxp = 36400
UnitXPMax = function() return MOCK.maxxp end
C_Timer.After = function(_, fn) MOCK.after = fn end
MOCK.rested, MOCK.group, MOCK.inside, MOCK.roster = nil, 0, false, {}
SECRET = {}
issecretvalue = function(v) return v == SECRET end
GetXPExhaustion = function() return MOCK.rested end
GetNumGroupMembers = function() return MOCK.group end
IsInInstance = function() if MOCK.inside then return true, "party" end return false, "none" end
GetRaidRosterInfo = function(i) local r = MOCK.roster[i]; if r then return r[1], 0, 1, 20, "Warrior", "WARRIOR", r[2], r[3] end end
UnitExists = function() return false end
UnitIsVisible = function() return false end
"""


def _ticks(L, script):
    L.execute("""
        MOCK.gametime = 0; MOCK.money = 1000; MOCK.level = 20; MOCK.xp = 1000
        MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
        tick = MOCK.tickers[#MOCK.tickers]
    """ + script)
    return [L.globals().GoldfangDB.minutes[i] for i in range(1, len(L.globals().GoldfangDB.minutes) + 1)]


# ---------------------------------------------------------------- the addon's rows

def test_new_fields_pack_after_the_old_ones_and_trailing_empties_are_left_off():
    L, ns = load_addon(None, setup=SETUP)
    full = {"t": 1796530521, "c": "Tarn Ember", "f": 60, "x": 900, "m": 12, "z": "Wailing Caverns", "d": 1, "s": 3, "tp": 1,
            "sn": 6, "op": 2, "rx": 400, "g": 5, "gi": 4}
    row = ns.MinuteString(L.table_from(full))
    assert row == "1796530521;Tarn Ember;60;900;12;Wailing Caverns;1;3;1;6;2;400;5;4"
    back = ns.MinuteRow(row)
    assert {k: back[k] for k in full} == full
    assert ingest.minute_row(row) == full
    # an older reader (11 fields) reads the first eleven as before
    old = ingest._fields(row, 11)
    assert old[:6] == ["1796530521", "Tarn Ember", "60", "900", "12", "Wailing Caverns"] and old[10] == "2"
    # solo, no rest used, out in the world: the unknown middle fields stay, the empty end goes
    solo = ns.MinuteString(L.table_from({"t": 5, "c": "Tarn Ember", "f": 60, "x": 100, "m": 0, "rx": 0, "g": 1}))
    assert solo == "5;Tarn Ember;60;100;0;;;;;;;0;1"
    assert ns.MinuteString(L.table_from({"t": 5, "c": "Tarn Ember", "f": 60, "x": 100, "m": 0})) == "5;Tarn Ember;60;100;0"
    # an older row (eleven fields, or fewer): the new ones read as not known
    r = ingest.minute_row("5;Tarn Ember;60;100;0;The Barrens;;;;;")
    assert (r["rx"], r["g"], r["gi"]) == (None, None, None)
    b = ns.MinuteRow("5;Tarn Ember;60;100;0")
    assert (b.rx, b.g, b.gi, b.x) == (None, None, None, 100)


def test_minutes_record_rested_xp_used_and_the_group():
    L, ns = load_addon(None, setup=SETUP)
    rows = _ticks(L, """
        MOCK.rested = 2000; MOCK.fire('PLAYER_LOGIN')                       -- (a second login: the baselines again)
        tick = MOCK.tickers[#MOCK.tickers]
        -- solo, rested: 600 XP gained, the pool down 300 (the kills' bonus)
        MOCK.xp = 1600; MOCK.rested = 1700; MOCK.gametime = 60; tick()
        -- in a party of 3 in a dungeon, two of them inside with you; the pool runs out (nil: none left)
        MOCK.group = 3; MOCK.inside = true
        MOCK.roster = { { "Tarn", "Wailing Caverns", true }, { "Ally", "Wailing Caverns", true }, { "Other", "The Barrens", true } }
        GetRealZoneText = function() return "Wailing Caverns" end
        MOCK.xp = 4000; MOCK.rested = nil; MOCK.gametime = 120; tick()
        -- resting in an inn: the pool grows, nothing used
        MOCK.inside = false; MOCK.group = 0; MOCK.xp = 4100; MOCK.rested = 900; MOCK.gametime = 180; tick()
    """)
    m = [ns.MinuteRow(x) for x in rows]
    assert [(x.x, x.rx, x.g, x.gi, x.d) for x in m] == [(600, 300, 1, None, None), (2400, 1700, 3, 2, 1), (100, 0, 1, None, None)]


def test_hidden_values_are_not_known_not_zero():
    L, ns = load_addon(None, setup=SETUP)
    rows = _ticks(L, """
        MOCK.rested = SECRET; MOCK.group = SECRET
        MOCK.xp = 1500; MOCK.gametime = 60; tick()
        -- the pool readable again: the first minute after has no baseline to measure against
        MOCK.rested = 500; MOCK.group = 2; MOCK.xp = 1700; MOCK.gametime = 120; tick()
        MOCK.rested = 400; MOCK.xp = 1900; MOCK.gametime = 180; tick()
        -- a roster whose zones are hidden: those the game shows you instead (none here: just you)
        MOCK.inside = true; MOCK.roster = { { "Tarn", SECRET, true }, { "Ally", SECRET, true } }
        MOCK.xp = 2000; MOCK.gametime = 240; tick()
    """)
    m = [ns.MinuteRow(x) for x in rows]
    assert [(x.rx, x.g, x.gi) for x in m] == [(None, None, None), (None, 2, None), (100, 2, None), (0, 2, 1)]


def test_a_group_api_that_throws_keeps_the_minute():
    L, ns = load_addon(None, setup=SETUP + "GetNumGroupMembers = function() error('a secret value') end")
    rows = _ticks(L, "MOCK.rested = 100; MOCK.xp = 1500; MOCK.gametime = 60; tick()")
    r = ns.MinuteRow(rows[0])
    assert (r.x, r.g, r.gi) == (500, None, None)


def test_no_api_no_fields():
    L, ns = load_addon(None, setup=SETUP + "GetXPExhaustion = nil; GetNumGroupMembers = nil")
    rows = _ticks(L, "MOCK.xp = 1500; MOCK.gametime = 60; tick()")
    r = ns.MinuteRow(rows[0])
    assert (r.x, r.rx, r.g) == (500, None, None)


# ---------------------------------------------------------------- the companion

def _sv(tmp_path, minutes, quests=()):
    sv = tmp_path / "Goldfang.lua"
    q = "".join(f'{{ t = {t}, c = "Tarn - Ember", q = {qid}, x = {x} }},' for t, qid, x in quests)
    sv.write_text("GoldfangDB = { minutes = { " + ",".join(json.dumps(m) for m in minutes) + " }, quests = { " + q + " } }",
                  encoding="utf-8")
    return sv


def test_ingest_reads_the_new_fields_and_older_rows(tmp_path):
    con = D.connect(tmp_path / "c.sqlite")
    sv = _sv(tmp_path, ["100;Tarn - Ember;60;500;0;Wailing Caverns;1;;;;;250;4;3", "160;Tarn - Ember;60;400;0;The Barrens",
                        "220;Tarn - Ember;60;300;0;The Barrens;;;;;;0;1"])
    ingest.ingest_addon(con, sv)
    rows = con.execute("SELECT t, xp, rested_xp, party, party_inside, dungeon FROM addon_minutes ORDER BY t").fetchall()
    assert rows == [(100, 500, 250, 4, 3, 1), (160, 400, None, None, None, 0), (220, 300, 0, 1, None, 0)]


def test_xp_rates_leave_the_rested_bonus_out(tmp_path):
    from wowgold import activity as Y
    con = D.connect(tmp_path / "c.sqlite")
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, rested_xp) VALUES ('Tarn', ?, 60, 400, 0, ?)",
                    [(1000 + 60 * i, 200 if i < 5 else None) for i in range(10)])
    m = Y.classify(con, "Tarn")
    assert list(m["xp"]) == [200] * 5 + [400] * 5


def test_shared_rates_carry_rested_and_group_and_the_server_takes_them(tmp_path):
    from wowgold import share
    con = D.connect(tmp_path / "c.sqlite")
    con.execute("INSERT INTO character_xp (character, observed_at, level) VALUES ('Tarn', 0, 22)")
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, dungeon, rested_xp, party, party_inside) "
                    "VALUES ('Tarn', ?, 1800, ?, 0, 'Wailing Caverns', 1, ?, ?, ?)",
                    [(100, 3000, 1000, 5, 4), (2000, 2000, 0, 3, 3), (4000, 1000, None, None, None)])
    b = share.bundle(con, {})
    (r,) = b["rates"]
    assert r[:3] == ["Wailing Caverns", 20, "dungeon"] and r[3] == 1.5 and r[5] == 6000
    assert r[6:] == [1000, 5000, 4.0, 3.5, 1.0]          # rested 1000 of 5000; (5 + 3) x 0.5 h; (4 + 3) x 0.5 h; 1 h known
    # the server as it is (it reads the first six of a row): the longer row is taken
    from server.app import Store
    st = Store(tmp_path / "s.sqlite")
    body = gzip.compress(json.dumps({"v": 1, "region": "us", "house": 114, "faction": "H", "to": 1, "scans": [], "sales": [],
                                     "quests": [], "kills": [], "drops": [], "nodes": [], "rates": b["rates"],
                                     "crowd": []}).encode())
    status, _ = st.accept("abc123", "", body)
    assert status == 200
    assert st.con.execute("SELECT zone, band, kind, hours, xp FROM rates").fetchall() == [("Wailing Caverns", 20, "dungeon", 1.5, 6000)]


# ---------------------------------------------------------------- the dungeon-run measure

def _run_db(tmp_path):
    con = D.connect(tmp_path / "c.sqlite")
    con.execute("INSERT INTO character_xp (character, observed_at, level) VALUES ('Tarn', 0, 22)")
    t0 = 1_796_530_000
    # a Wailing Caverns run: 60 minutes, 200 XP a minute from kills, a quest of 1800 inside; rested for the first
    # 20 minutes (100 of each 200), a party of 3 all inside
    rows = [(t0 + 60 * i, 200 + (1800 if i == 30 else 0), 100 if i < 20 else 0, 3, 3) for i in range(60)]
    # a Ragefire Chasm run, an older addon's: nothing recorded
    rows += [(t0 + 86400 + 60 * i, 300, None, None, None) for i in range(30)]
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, dungeon, rested_xp, party, party_inside) "
                    "VALUES ('Tarn', ?, 60, ?, 0, ?, 1, ?, ?, ?)",
                    [(t, x, "Wailing Caverns" if t < t0 + 86400 else "Ragefire Chasm", rx, g, gi) for t, x, rx, g, gi in rows])
    con.execute("INSERT INTO addon_quests VALUES ('Tarn', ?, 1491, 1800, 0)", (t0 + 60 * 30 - 5,))
    # out in the world between: not a run
    con.execute("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone) VALUES ('Tarn', ?, 60, 999, 0, 'The Barrens')",
                (t0 + 7200,))
    return con


def test_dungeon_runs_split_quests_rest_and_party(tmp_path):
    from wowgold import dungeonruns as DR
    from wowgold import killtime as KT
    from wowgold import routetime as RT
    con = _run_db(tmp_path)
    wc, rfc = DR.runs(con)
    assert (wc["zone"], wc["area"], wc["level"], wc["minutes"]) == ("Wailing Caverns", 718, 22, 60)
    assert wc["hours"] == pytest.approx(1.0) and wc["xp"] == 60 * 200 + 1800 and wc["quest_xp"] == 1800
    assert wc["kill_xph"] == pytest.approx(12000)
    assert wc["rested_share"] == pytest.approx(2000 / 12000) and wc["rested_cover"] == 1.0
    assert wc["party"] == pytest.approx(3) and wc["party_inside"] == pytest.approx(3)
    assert wc["base_xph"] == pytest.approx(10000)
    assert wc["norm_xph"] == pytest.approx(10000 * KT.xp_share(False, 5) / KT.xp_share(False, 3))
    secs, xp, _ = RT.dungeon_run(22, 718)
    assert wc["model_xph"] == pytest.approx(xp / secs * 3600)
    assert wc["ratio"] == pytest.approx(wc["norm_xph"] / wc["model_xph"])
    assert wc["raw_ratio"] == pytest.approx(12000 / wc["model_xph"])
    # the older run: XP and the raw ratio only
    assert rfc["zone"] == "Ragefire Chasm" and rfc["xph"] == pytest.approx(18000)
    assert rfc["rested_share"] is None and rfc["party"] is None and rfc["norm_xph"] is None and rfc["ratio"] is None
    assert rfc["raw_ratio"] is not None
    s = DR.summary([wc, rfc])
    assert s["runs"] == 2 and s["hours"] == pytest.approx(1.5) and s["ratio_runs"] == 1 and s["raw_runs"] == 2
    assert s["rested_share"] == pytest.approx(wc["rested_share"]) and s["ratio"] == pytest.approx(wc["ratio"])
    assert s["factor_if_speed_matched"] == pytest.approx(RT.FOREVER_DUNGEON_XP * wc["ratio"])
    assert DR.summary([]) == {"runs": 0, "hours": 0.0}


def test_runs_split_on_a_long_gap_and_another_dungeon(tmp_path):
    from wowgold import dungeonruns as DR
    from wowgold.activity import RUN_GAP
    con = D.connect(tmp_path / "c.sqlite")
    ts = [0, 60, 120, 120 + RUN_GAP + 60, 120 + RUN_GAP + 120]
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, dungeon) VALUES ('Tarn', ?, 60, 100, 0, ?, 1)",
                    [(10_000 + t, "The Deadmines") for t in ts] + [(10_000 + 130, "Shadowfang Keep")])
    rs = DR.runs(con, "Tarn", model=False)
    assert [(r["zone"], r["minutes"]) for r in rs] == [("The Deadmines", 3), ("Shadowfang Keep", 1), ("The Deadmines", 2)]
    assert DR.area_of("the deadmines") == 1581 and DR.area_of("Somewhere") is None


def test_the_dungeon_rates_count_runs_as_the_runs_are_split():
    # 2026-12-08: activity's rates split runs their own way, by zone first, so a run of the Deadmines, one of Shadowfang
    # Keep and the Deadmines again within RUN_GAP were one Deadmines run there and two in dungeonruns; one splitting now
    import pandas as pd
    from wowgold import activity as Y
    from wowgold import dungeonruns as DR
    zones = ["The Deadmines", "The Deadmines", "Shadowfang Keep", "The Deadmines", "The Deadmines"]
    ts = [0, 60, 120, 180, 180 + DR.RUN_GAP + 60]
    assert DR.run_ids([("Tarn", t, z) for t, z in zip(ts, zones)]) == [0, 0, 1, 2, 3]
    g = pd.DataFrame({"t": ts, "field_secs": 60, "xp": 100, "money": 0, "zone": zones, "dungeon": 1})
    assert {x["zone"]: x["runs"] for x in Y._instances(g, None)} == {"The Deadmines": 3, "Shadowfang Keep": 1}


def test_a_quest_given_only_inside_a_dungeon_is_that_dungeons():
    # (2026-12-09 in game, the owner at 26, solo: "Accept Willix the Importer (escort) · Willix the Importer (inside
    # Razorfen Kraul)", "am I meant to be in the dungeon?"): an escort has no objectives to place, so only its "c" step
    # was looked at; a quest whose giver or hand-in is only inside a dungeon is that dungeon's, taken with its run
    from tests.test_memory_pass import load
    for faction in ("Horde", "Alliance"):
        L, ns = load(faction)
        assert ns.DungeonOfQuest(1144) == 491                   # Willix the Importer: Razorfen Kraul
        assert ns.DungeonOfQuest(1221) == 491                   # (one done inside, as before)
    L, ns = load("Horde")
    assert ns.DungeonOfQuest(1531) is None and ns.DungeonOfQuest(1824) is None   # (accepted outside: the route's)
