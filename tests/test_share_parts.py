"""What to share, each kind on its own (2026-11-28, the owner: "a few sharing settings, for things like AH prices and
leveling data, but tuck them behind a share all toggle ... a user using the AH may not want to share how they make
gold, but they may be willing to share questing/leveling data"), and kill pace, a new kind under Levelling ("yes build
step 2": the play-through's kill time by class, once enough players share it)."""
import gzip
import json

from server.app import MIN_INSTALLS, MIN_PACE_KILLS, Store
from wowgold import db as D
from wowgold import killpace as K
from wowgold import share


def _con(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.execute("INSERT INTO addon_characters (character, class, level) VALUES ('Tarn Ember', 'WARRIOR', 12)")
    con.execute("INSERT INTO addon_sessions (character, start, stop, start_level) VALUES ('Tarn Ember', 0, 100000, 12)")
    # a corpse every 40 s (two items off one of them, the same second), a 10-minute break, then 30 s apart
    t = 1000
    for k in range(15):
        con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, npc) VALUES ('Tarn Ember', ?, 'mob', -1, 1, 3)", (t,))
        if k == 3:
            con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, npc) VALUES ('Tarn Ember', ?, 'mob', 2589, 1, 3)", (t,))
        t += 40
    t += 600
    for k in range(5):
        con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, npc) VALUES ('Tarn Ember', ?, 'mob', -1, 1, 3)", (t,))
        t += 30
    con.execute("INSERT INTO addon_quests VALUES ('Tarn Ember', 100, 4904, 2450, 1200)")
    con.execute("INSERT INTO addon_scans (t, item_id, min, qty, ruleset) VALUES (100, 2772, 300, 4, 'Normal')")
    con.commit()
    return con


def test_kill_pace_is_by_class_and_band_without_breaks_or_a_corpses_second_item(tmp_path):
    con = _con(tmp_path)
    g = K.gaps(con)
    assert list(g) == [("WARRIOR", 10)]
    assert sorted(g[("WARRIOR", 10)]) == [30] * 4 + [40] * 14             # (the break and the second item left out)
    [row] = K.rows(con)
    assert row[:3] == ["WARRIOR", 10, 18] and row[4] == 40.0
    assert "Tarn" not in json.dumps(K.rows(con))


def test_each_kind_is_shared_only_when_its_setting_is_on(tmp_path):
    con = _con(tmp_path)
    assert share.parts_on({}) == set(share.PARTS)                         # (all on unless turned off)
    everything = share.bundle(con, {})
    assert everything["pace"] and everything["quests"] and everything["scans"]
    no_ah = share.bundle(con, {}, parts=share.parts_on({"prices": False, "sales": False}))
    assert no_ah["scans"] == [] and no_ah["sales"] == [] and no_ah["quests"] and no_ah["pace"]
    only_levelling = share.bundle(con, {}, parts={"levelling"})
    assert only_levelling["quests"] and only_levelling["pace"] and only_levelling["scans"] == [] and only_levelling["errors"] == []
    # every kind is under one setting, and the settings' words are what the companion shows
    kinds = [k for _, (_, ks) in share.PARTS.items() for k in ks]
    assert len(kinds) == len(set(kinds)) and {"scans", "sales", "quests", "pace", "kills", "errors"} <= set(kinds)
    # nothing on: nothing sent, not even a request
    assert share.upload(con, "https://example.invalid", tmp_path, parts=set())["skipped"]


def test_a_kind_turned_off_isnt_sent_later_when_turned_on(tmp_path):
    con = _con(tmp_path)
    b = share.bundle(con, {}, parts={"levelling"})
    s = share.mark_sent({"last": {}}, b)
    later = share.bundle(con, s["last"], parts=set(share.PARTS))
    assert later["scans"] == [] and later["quests"] == []


def _pace_bundle(cls, band, kills, mean, median):
    return gzip.compress(json.dumps({"v": 1, "region": "us", "house": 114, "to": 1, "scans": [], "sales": [], "quests": [],
                                     "kills": [], "drops": [], "nodes": [], "rates": [],
                                     "pace": [[cls, band, kills, mean, median]]}).encode())


def test_the_server_publishes_kill_pace_once_enough_players_agree(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tokens = {}
    for k in range(MIN_INSTALLS):
        status, ans = st.accept(f"inst{k}", "", _pace_bundle("WARRIOR", 30, MIN_PACE_KILLS + k, 40.0 + k * 10, 30.0 + k))
        assert status == 200, ans
        tokens[k] = ans["token"]
    st.accept("few", "", _pace_bundle("WARRIOR", 30, MIN_PACE_KILLS - 1, 200.0, 200.0))   # too few kills: not counted
    st.accept("lone", "", _pace_bundle("HUNTER", 30, 500, 20.0, 18.0))                    # one player: not published
    st.con.execute("UPDATE installs SET first = first - 172800")   # (a day old, and uploaded on two days: counted)
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, 'us' FROM installs"); st.con.commit()
    out = st.published("us")
    assert out["pace"] == [{"cls": "WARRIOR", "band": 30, "kills": 3 * MIN_PACE_KILLS + 3, "installs": 3,
                            "mean": 50.0, "median": 31.0}]
    # the latest figures replace an install's own; a class that isn't one is refused
    assert st.accept("inst0", tokens[0], _pace_bundle("WARRIOR", 30, 99, 80.0, 32.0))[0] == 200
    again = st.published("us")["pace"][0]
    assert again["kills"] == 99 + 2 * MIN_PACE_KILLS + 3 and again["mean"] == 60.0 and again["median"] == 32.0
    assert st.accept("bad", "", _pace_bundle("PIRATE", 30, 99, 60.0, 32.0))[0] == 400
    assert "inst0" not in json.dumps(st.published("us"))
