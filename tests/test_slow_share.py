"""Goldfang's slow moments, shared (2026-12-06): the addon times its own work (Speed.lua), the companion keeps the list
(wowgold.slowspots) and, with error reports shared, sends it each upload; the server keeps each install's per version
and tag for the Goldfang team (--slow), never published. Only a local share server here, never the live one."""
import gzip
import json
import threading
from http.server import ThreadingHTTPServer

from server import app as A
from server.app import Store, handler
from wowgold import db as D
from wowgold import share
from wowgold import slowspots as SL


def _con(tmp_path, speed):
    con = D.connect(tmp_path / "c.sqlite")
    con.execute("INSERT INTO addon_characters (character, class, level) VALUES ('Tarn Ember', 'WARRIOR', 21)")
    con.execute("INSERT INTO addon_sessions (character, start) VALUES ('Tarn Ember', 1)")
    SL.ingest(con, {"speed": {"tags": speed}})
    con.commit()
    return con


SPEED = {
    "QUEST_LOG_UPDATE": {"n": 83, "worst": 13.24, "last": 1795900100, "v": "0.29.40",
                         "w": [{"ms": 13.2, "t": 1795900100, "z": "The Barrens", "c": 1, "k": "c", "l": 36, "q": 15, "lv": 21},
                               {"ms": 9.0, "t": 1795800000, "z": "Mulgore", "lv": 12}]},
    "Every frame: GoldfangTracker (part)": {"n": 2, "worst": 6.1, "last": 1795900000, "v": "0.29.40",
                                            "w": [{"ms": 6.1, "t": 1795900000, "z": "Tarn's Hideout", "k": "a"}]},
    "Next box for Tarn": {"n": 1, "worst": 5.5, "last": 1795900000},
    "Bad\nTag": {"n": 1, "worst": 7.0, "last": 1795900000},
}


def test_the_upload_carries_the_slow_moments_without_names_or_times(tmp_path):
    con = _con(tmp_path, SPEED)
    rows = share.bundle(con, {})["slow"]
    by_tag = {r[1]: r for r in rows}
    # version, tag, worst, times, band, zone, in a fight, step kind, quests, quest items: the worst's context only
    assert by_tag["QUEST_LOG_UPDATE"] == ["0.29.40", "QUEST_LOG_UPDATE", 13.2, 83, 20, "The Barrens", 1, "c", 36, 15]
    assert rows[0][1] == "QUEST_LOG_UPDATE"                                   # (worst first)
    # a character's name: out of the tag, and a zone with one in it isn't sent
    part = by_tag["Every frame: GoldfangTracker (part)"]
    assert part[5] is None and part[7] == "a" and part[4] is None and part[6] == 0
    assert "Next box for <character>" in by_tag and not any("Tarn" in json.dumps(r) for r in rows)
    assert "Bad\nTag" not in by_tag                                           # (one the server wouldn't take: left out)
    text = json.dumps(rows)
    assert "1795900100" not in text and "1795800000" not in text and "Mulgore" not in text
    # under the error reports' setting: off, not sent; and the companion's preview names them
    assert share.bundle(con, {}, parts={"levelling", "loot"})["slow"] == []
    assert share.bundle(con, {}, parts={"errors"})["slow"]
    assert "slow" in share.summary(share.bundle(con, {}))
    # a database from before the list: nothing, and the upload still goes
    bare = D.connect(tmp_path / "bare.sqlite")
    assert share.bundle(bare, {})["slow"] == []


def test_the_client_and_server_agree_on_what_a_row_may_hold():
    assert SL.TAG_RE.pattern == A.SLOW_TAG_RE.pattern
    assert SL.VERSION_RE.pattern == A.SLOW_VERSION_RE.pattern and SL.KIND_RE.pattern == A.SLOW_KIND_RE.pattern
    assert SL.MAX_ROWS <= A.MAX_SLOW_ROWS


def _bundle(slow, **kw):
    b = {"v": 1, "region": "us", "house": 114, "to": 1, "scans": [], "sales": [], "quests": [], "kills": [], "drops": [],
         "nodes": [], "rates": [], "slow": slow}
    b.update(kw)
    return gzip.compress(json.dumps(b).encode())


ROW = ["0.29.40", "QUEST_LOG_UPDATE", 13.2, 83, 20, "The Barrens", 1, "c", 36, 15]


def test_the_server_keeps_each_installs_worst_and_lists_them_by_version_and_tag(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = {}
    for i, (worst, n) in enumerate(((13.2, 83), (8.0, 5), (20.5, 2))):
        status, ans = st.accept(f"install{i}", "", _bundle([["0.29.40", "QUEST_LOG_UPDATE", worst, n, 20 + i * 5, "The Barrens",
                                                         0, "c", 30, 4]]))
        assert status == 200, ans
        tok[i] = ans["token"]
    st.accept("old", "", _bundle([["0.29.39", "Next box", 30.0, 9, None, None, None, None, None, None]]))
    rows = st.slow_spots()
    assert [(r["version"], r["tag"]) for r in rows] == [("0.29.40", "QUEST_LOG_UPDATE"), ("0.29.39", "Next box")]
    q = rows[0]
    assert q["players"] == 3 and q["worst"] == 20.5 and q["median"] == 13.2 and q["times"] == 90
    assert q["doing"]["band"] == 30 and q["doing"]["zone"] == "The Barrens"
    assert [r["tag"] for r in st.slow_spots("0.29.39")] == ["Next box"]
    # the same install again: its most times and its worst kept, the worst's context with it
    st.accept("install0", tok[0], _bundle([["0.29.40", "QUEST_LOG_UPDATE", 9.0, 90, 25, "Durotar", 1, "t", 2, 0]]))
    st.accept("install0", tok[0], _bundle([["0.29.40", "QUEST_LOG_UPDATE", 15.0, 3, 25, "Durotar", 1, "t", 2, 0]]))
    mine = st.con.execute("SELECT worst, n, zone, kind FROM slow WHERE install='install0'").fetchone()
    assert mine == (15.0, 90, "Durotar", "t")
    # blocked (and its family): left out of the list
    assert st.block(["install2"], "made up") == ["install2"]
    q = st.slow_spots()[0]
    assert q["players"] == 2 and q["worst"] == 15.0
    # the report: a heading a version, worst first, what they were doing
    text = A.slow_report(st.slow_spots())
    assert text.splitlines()[0] == "0.29.40" and "QUEST_LOG_UPDATE" in text and "level 25-29, Durotar, in a fight" in text
    assert A.slow_report([]).startswith("No slow moments")
    # never published, and kept 90 days like the error log
    assert "QUEST_LOG_UPDATE" not in json.dumps(st.published("us"))
    A.prune(st.con, now=int(__import__("time").time()) + (A.KEEP_LOG_DAYS + 1) * 86400)
    assert st.con.execute("SELECT COUNT(*) FROM slow").fetchone()[0] == 0


def test_the_server_refuses_a_bad_slow_row_and_caps_them(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k, bad in enumerate((["0.29.40", "Tag\x1b[2J", 6.0, 1, None, None, None, None, None, None],     # (a terminal escape)
                ["0.29.40", "x" * 121, 6.0, 1, None, None, None, None, None, None],
                ["0.29.40;drop", "Tag", 6.0, 1, None, None, None, None, None, None],
                ["0.29.40", "Tag", 6.0, 1, 99, None, None, None, None, None],
                ["0.29.40", "Tag", -1, 1, None, None, None, None, None, None],
                ["0.29.40", "Tag", 6.0, 1, None, "", None, None, None, None],
                ["0.29.40", "Tag", 6.0, 1, None, None, None, "Not A Kind", None, None],
                ["0.29.40", "Tag", 6.0, 1])):
        status, ans = st.accept(f"bad{k}", "", _bundle([bad]))   # (each a new install: one refused still registers)
        assert status == 400, (bad, ans)
    assert st.accept("x2", "", _bundle([ROW] * (A.MAX_SLOW_ROWS + 1)))[0] == 400
    assert st.con.execute("SELECT COUNT(*) FROM slow").fetchone()[0] == 0
    # an install's stored rows are capped (MAX_INSTALL_ROWS): past it the upload's taken, the rest left out
    assert A.MAX_INSTALL_ROWS["slow"] >= 1000
    # an older companion (no "slow" in its upload) still uploads
    assert st.accept("x3", "", gzip.compress(json.dumps({"v": 1, "region": "us", "quests": []}).encode()))[0] == 200


def test_round_trip_to_a_local_server(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(st, tmp_path / "published"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        con = _con(tmp_path, SPEED)
        root = tmp_path / "client"
        assert share.upload(con, url, root)["ok"]
        rows = st.slow_spots()
        assert {r["tag"] for r in rows} == {"QUEST_LOG_UPDATE", "Every frame: GoldfangTracker (part)", "Next box for <character>"}
        assert "Tarn" not in json.dumps(st.con.execute("SELECT * FROM slow").fetchall())
        # sharing error reports turned off: none sent (what's there stays until it's 90 days old)
        (tmp_path / "b").mkdir()
        con2 = _con(tmp_path / "b", {"PLAYER_MONEY": {"n": 1, "worst": 9.0, "v": "0.29.40"}})
        assert share.upload(con2, url, root, parts={"levelling"})["ok"]
        assert "PLAYER_MONEY" not in {r["tag"] for r in st.slow_spots()}
        assert share.upload(con2, url, root, parts={"errors"})["ok"]
        assert "PLAYER_MONEY" in {r["tag"] for r in st.slow_spots()}
    finally:
        srv.shutdown()
