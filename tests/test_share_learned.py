"""What Goldfang learned from a player's play, kept on the server (2026-11-28, the owner: "why wouldn't we just start
capturing the data on the server?", then "more than once a day"): the whole set goes when it has changed since the last
upload, the server keeps each install's latest, publishes quest minutes once MIN_INSTALLS players agree, and keeps the
walked squares, ways out and places without publishing them."""
import gzip
import json

from server.app import MIN_INSTALLS, Store
from wowgold import db as D
from wowgold import share


def _con(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.execute("INSERT INTO learn_paths VALUES (1411, 13684, 13884, 2)")
    con.execute("INSERT INTO learn_doors VALUES (1411, 16936, 7)")
    con.execute("INSERT INTO learn_mobs VALUES (3284, 17, 52.24, 11.6)")
    con.execute("INSERT INTO learn_places VALUES ('n', 4949, 1637, 32.1, 37.7, 1)")
    con.execute("INSERT INTO learn_quests VALUES (8, '27,16', NULL, NULL)")
    con.commit()
    return con


def test_the_learned_set_goes_only_when_it_changed_and_only_with_levelling_shared(tmp_path):
    con = _con(tmp_path)
    b = share.bundle(con, {})
    assert b["learned"] == 1 and b["paths"] == [[1411, 13684, 13884, 2]] and b["mobs"] == [[3284, 17, 52.0, 11.5]]
    h = b["_learned_hash"]
    same = share.bundle(con, {}, sent_learned=h)
    assert "learned" not in same and same["paths"] == [] and same["questtimes"] == []
    con.execute("INSERT INTO learn_quests VALUES (354, '181', NULL, NULL)")
    changed = share.bundle(con, {}, sent_learned=h)
    assert changed["learned"] == 1 and len(changed["questtimes"]) == 2
    off = share.bundle(con, {}, parts={"prices", "sales", "loot", "errors"})
    assert "learned" not in off and off["paths"] == [] and off["questtimes"] == []


def _up(paths=(), questtimes=(), learned=True):
    return gzip.compress(json.dumps({"v": 1, "region": "us", "house": 114, "to": 1, "learned": 1 if learned else 0,
                                     "paths": list(paths), "doors": [[1411, 16936, 7]], "mobs": [[3284, 17, 52.0, 11.5]],
                                     "places": [["n", 4949, 1637, 32.0, 37.5, 1]],
                                     "questtimes": list(questtimes)}).encode())


def test_the_server_keeps_each_installs_latest_set_and_publishes_only_quest_minutes(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tokens = {}
    for k in range(MIN_INSTALLS):
        status, ans = st.accept(f"inst{k}", "", _up(paths=[[1411, 1, 2, 1]], questtimes=[[8, f"{20 + k * 10},{20 + k * 10}", None, None]]))
        assert status == 200, ans
        tokens[k] = ans["token"]
    st.accept("lone", "", _up(questtimes=[[354, "181", None, None]]))
    st.con.execute("UPDATE installs SET first = first - 172800")   # (a day old, and uploaded on two days: counted)
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, 'us' FROM installs"); st.con.commit()
    out = st.published("us")
    assert out["questtimes"] == {"8": [30.0, 3]}                             # (354: one player, not published)
    assert "paths" not in out and "places" not in out and "inst0" not in json.dumps(out)
    c = st.con
    assert c.execute("SELECT COUNT(*) FROM learn_paths").fetchone()[0] == MIN_INSTALLS
    # the latest set replaces the install's own; an upload without it leaves it as it was
    assert st.accept("inst0", tokens[0], _up(paths=[[1411, 5, 6, 3], [1411, 6, 7, 1]], questtimes=[]))[0] == 200
    assert c.execute("SELECT COUNT(*) FROM learn_paths WHERE install='inst0'").fetchone()[0] == 2
    assert st.accept("inst0", tokens[0], _up(learned=False))[0] == 200
    assert c.execute("SELECT COUNT(*) FROM learn_paths WHERE install='inst0'").fetchone()[0] == 2
    # bad rows are refused, nothing kept
    assert st.accept("bad", "", _up(questtimes=[[8, "DROP TABLE", None, None]]))[0] == 400
    assert c.execute("SELECT COUNT(*) FROM learn_quests WHERE install='bad'").fetchone()[0] == 0


def test_each_install_keeps_its_most_walked_paths_and_backups_are_compressed(tmp_path, monkeypatch):
    """2026-12-19, the owner's disk projection ("yes do all three"): an install's walked stretches kept to
    MAX_INSTALL_PATHS, the most walked (the companion sends no more), and the nightly backup gzip-compressed"""
    import server.app as S
    monkeypatch.setattr(S, "MAX_INSTALL_PATHS", 3)
    st = Store(tmp_path / "s.sqlite")
    paths = [[1411, a, a + 1, n] for a, n in ((1, 2), (2, 9), (3, 1), (4, 7), (5, 5))]
    assert st.accept("inst0", "", _up(paths=paths))[0] == 200
    kept = sorted(r[0] for r in st.con.execute("SELECT n FROM learn_paths WHERE install='inst0'"))
    assert kept == [5, 7, 9]
    assert share.MAX_SHARED_PATHS == S.MAX_INSTALL_PATHS == 20_000 or share.MAX_SHARED_PATHS == 20_000
    st.con.close()
    out = tmp_path / "backups" / "server-20261219.sqlite.gz"
    out.parent.mkdir()
    S.main(["--db", str(tmp_path / "s.sqlite"), "--backup", str(out)])
    assert sorted(p.name for p in out.parent.iterdir()) == [out.name]
    raw = gzip.decompress(out.read_bytes())
    assert raw.startswith(b"SQLite format 3")
    import sqlite3
    copy = tmp_path / "restored.sqlite"
    copy.write_bytes(raw)
    assert sqlite3.connect(copy).execute("SELECT COUNT(*) FROM learn_paths").fetchone()[0] == 3
