"""What the share server keeps, and for how long (2026-12-20, the security review's L2: what an install shared was kept
for good): an install not heard from in a year goes, with every row it shared and its leaderboard name, and then an
account left with no installs. A blocked install's id stays. Fictional installs only."""
import time
from pathlib import Path

from server import app as A
from server import dash as D
from server.app import Store

NOW = int(time.time())
YEAR = A.KEEP_GONE_DAYS * 86400


def _install(st, name, t):
    status, ans = st.register(name, now=t)
    assert status == 200
    st.con.execute("UPDATE installs SET first=?, last=? WHERE install=?", (t, t, name))
    return name


def _rows(st, install):
    """{table: rows} for every table with an install column"""
    out = {}
    for (t,) in st.con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        if "install" in {r[1] for r in st.con.execute(f"PRAGMA table_info({t})")}:
            n = st.con.execute(f"SELECT COUNT(*) FROM {t} WHERE install=?", (install,)).fetchone()[0]
            if n:
                out[t] = n
    return out


def test_an_install_gone_a_year_is_forgotten_with_its_account(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    old = _install(st, "oldpc0000000001", NOW - YEAR - 86400)
    new = _install(st, "newpc0000000001", NOW - 86400)
    for i in (old, new):
        st.con.execute("INSERT INTO quests (install, region, quest, money, xp, band) VALUES (?, 'us', 1, 5, 100, 10)", (i,))
        st.con.execute("INSERT INTO learn_mobs (install, region, npc, area, x, y) VALUES (?, 'us', 3, 12, 0.5, 0.5)", (i,))
        st.con.execute("INSERT INTO sales (install, region, day, item, unit, result, n) VALUES (?, 'us', 1, 2589, 10, 'sold', 1)", (i,))
        D.account_of(st.con, i, NOW)
    st.con.execute("INSERT INTO names (name, state, first_seen, owner) VALUES ('Oldtimer', 'approved', 0, ?)", (old,))
    acct = st.con.execute("SELECT account FROM account_installs WHERE install=?", (old,)).fetchone()[0]
    st.con.execute("INSERT INTO account_bnet (bnet_hash, account, linked) VALUES ('bnet-hash-test', ?, 0)", (acct,))
    st.con.commit()
    assert {"quests", "learn_mobs", "sales", "account_installs", "installs"} <= set(_rows(st, old))

    A.prune(st.con, NOW)
    assert _rows(st, old) == {}                                                   # (every table, the install too)
    assert st.con.execute("SELECT COUNT(*) FROM names WHERE name='Oldtimer'").fetchone()[0] == 0
    assert st.con.execute("SELECT COUNT(*) FROM accounts WHERE account=?", (acct,)).fetchone()[0] == 0
    assert st.con.execute("SELECT COUNT(*) FROM account_bnet").fetchone()[0] == 0
    assert {"quests", "learn_mobs", "sales", "account_installs", "installs"} <= set(_rows(st, new))   # (the other kept)


def test_a_battlenet_link_made_on_a_pc_long_gone_stays_with_its_account(tmp_path):
    """2026-12-22, the review: the link notes which PC made it, and went with that PC while its player played on another"""
    st = Store(tmp_path / "s.sqlite")
    old = _install(st, "oldpc0000000003", NOW - YEAR - 86400)
    new = _install(st, "newpc0000000003", NOW - 86400)
    acct = D.account_of(st.con, old, NOW)
    D._join(st.con, new, acct, NOW, "move")
    st.con.execute("INSERT INTO account_bnet (bnet_hash, account, linked, install) VALUES ('h', ?, 0, ?)", (acct, old))
    st.con.commit()
    A.prune(st.con, NOW)
    assert _rows(st, old) == {}
    assert st.con.execute("SELECT account, install FROM account_bnet").fetchall() == [(acct, "")]


def test_a_blocked_install_stays_blocked(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    old = _install(st, "oldpc0000000002", NOW - YEAR - 86400)
    st.con.execute("INSERT INTO blocked (install, t, why) VALUES (?, ?, 'test')", (old, NOW))
    st.con.commit()
    A.prune(st.con, NOW)
    assert _rows(st, old) == {"blocked": 1}


def test_privacy_says_so():
    text = (Path(__file__).resolve().parents[1] / "PRIVACY.md").read_text(encoding="utf-8")
    assert "hasn't heard from a PC's companion in a year" in text and "admin" in text.lower()
    # (2026-12-22, the review: what it says beside the numbers the code has)
    from wowgold import share
    flat = " ".join(text.split())
    assert f"After {share.PENDING_DAYS} days it tries once more" in flat
    assert f"deletes those numbers after {A.KEEP_UPLOAD_IDS_DAYS} days" in text
    assert f"a Battle.net account it linked in the last {D.JOINS_DAYS} days" in flat
    deploy = Path(__file__).resolve().parents[1] / "server" / "deploy" / "goldfang-backup.service"
    assert "-mtime +6 -delete" in deploy.read_text(encoding="utf-8") and "in a backup for up to 8 days" in text


def test_a_companion_that_only_fetches_prices_is_still_heard_from(tmp_path):
    """2026-12-22, the review: only uploads and leaderboard posts counted, so one with sharing off was forgotten"""
    st = Store(tmp_path / "s.sqlite")
    token = st.register("tarnpc0000001", now=NOW)[1]["token"]
    st.con.execute("UPDATE installs SET first=?, last=?", (NOW - YEAR - 9 * 86400, NOW - YEAR - 9 * 86400))
    st.con.commit()
    assert not st.known("tarnpc0000001", "wrong")                                 # (someone else's try isn't it)
    assert st.con.execute("SELECT last FROM installs").fetchone()[0] < NOW - YEAR
    assert st.known("tarnpc0000001", token)
    A.prune(st.con, NOW)
    assert st.known("tarnpc0000001", token)


# ------------------------------------------------------------------ a player asks (2026-12-22, PRIVACY.md's promise)
def _two_pcs(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for name in ("tarnpc0000001", "tarnpc0000002", "lirapc0000001"):
        _install(st, name, NOW - 5 * 86400)
        st.con.execute("INSERT INTO quests (install, region, quest, money, xp, band) VALUES (?, 'us', 1, 5, 100, 10)", (name,))
        st.con.execute("INSERT INTO hoard_late VALUES (?, 'c', 935, 1)", (name,))
        st.con.execute("INSERT INTO upload_ids VALUES (?, 'x', 1)", (name,))
        D.account_of(st.con, name, NOW)
    st.con.execute("UPDATE installs SET family='tarnpc0000001'")                  # (all made on one network)
    st.con.execute("UPDATE account_installs SET account=(SELECT account FROM account_installs WHERE install='tarnpc0000001') "
                   "WHERE install='tarnpc0000002'")
    st.con.execute("INSERT INTO names (name, state, first_seen, owner) VALUES ('Tarn Ash', 'ok', 0, 'tarnpc0000001')")
    st.con.commit()
    return st


def test_forget_shows_first_and_deletes_only_when_told(tmp_path):
    st = _two_pcs(tmp_path)
    dump = lambda: "\n".join(st.con.iterdump())   # noqa: E731
    before = dump()
    got = st.forget("tarnpc0000001")
    assert got["installs"] == ["tarnpc0000001"] and got["rows"]["quests"] == 1 and got["rows"]["names"] == 1
    assert dump() == before                                                       # (a dry run)
    assert st.forget("tarnpc") is None and st.forget("tarn") is None and st.forget("%%%%%%") is None   # (one install only)
    assert st.forget("tarnpc0000001", really=True) == got
    assert _rows(st, "tarnpc0000001") == {} and "tarnpc0000001" not in dump()     # (not even as a family's name)
    assert {"quests", "installs", "account_installs"} <= set(_rows(st, "tarnpc0000002"))
    assert {f for (f,) in st.con.execute("SELECT family FROM installs")} in ({"tarnpc0000002"}, {"lirapc0000001"})


def test_forget_account_takes_every_pc_of_it_and_no_other(tmp_path, capsys):
    st = _two_pcs(tmp_path)
    st.con.close()
    db = ["--db", str(tmp_path / "s.sqlite")]
    assert A.main([*db, "--forget-account", "tarnpc0000002"]) == 0
    out = capsys.readouterr().out
    assert "Would delete 2 installs" in out and "Nothing was changed" in out and "tarnpc0000001" not in out
    assert A.main([*db, "--forget-account", "tarnpc0000002", "--yes"]) == 0
    assert A.main([*db, "--forget", "tarnpc0000002", "--yes"]) == 1               # (gone)
    st = Store(tmp_path / "s.sqlite")
    assert [i for (i,) in st.con.execute("SELECT install FROM installs")] == ["lirapc0000001"]
    assert st.con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1


def test_forgetting_a_blocked_install_leaves_its_family_blocked(tmp_path):
    """2026-12-22, the second review: what was left of the family got a new name, and the block no longer covered it"""
    for gone in ("tarnpc0000001", "tarnpc0000002"):                               # (the family's first, or another)
        (tmp_path / gone).mkdir()
        st = _two_pcs(tmp_path / gone)
        everyone = {"tarnpc0000001", "tarnpc0000002", "lirapc0000001"}
        assert st.block([gone], why="test") == [gone] and A.left_out(st.con) == everyone
        assert st.forget(gone, really=True)["installs"] == [gone]
        assert A.left_out(st.con) == everyone
        left = sorted(everyone - {gone})
        st.forget(left[1], really=True)                                           # (and through another going)
        assert left[0] in A.left_out(st.con)
        assert st.block([gone], on=False) == [gone] and A.left_out(st.con) == set()   # (one unblock lets all back in)
        # by itself, after a year idle
        st.con.execute("DELETE FROM installs")
        for name, t in ((gone, NOW - YEAR - 86400), (left[0], NOW)):
            _install(st, name, t)
        st.con.execute("UPDATE installs SET family=?", (gone,))
        st.block([gone])
        A.prune(st.con, NOW)
        assert A.left_out(st.con) == {gone, left[0]}


def test_forget_leaves_a_name_another_pc_of_the_account_shows(tmp_path):
    """2026-12-22, the second review: an approved name still in use was deleted, and waited for the owner again"""
    st = _two_pcs(tmp_path)
    st.con.execute("INSERT INTO names (name, state, first_seen, owner) VALUES ('Lira Dawn', 'pending', 0, 'tarnpc0000001')")
    st.con.execute("INSERT INTO names (name, state, first_seen, owner) VALUES ('Oro Vale', 'ok', 0, 'tarnpc0000001')")
    row = "INSERT INTO board (install, cid, region, name, level, earned, hours, streak, t, flagged) VALUES (?,?,'us',?,40,1,1,0,?,0)"
    for i, cid, name in (("tarnpc0000002", "a", "Tarn Ash"), ("tarnpc0000002", "b", "Lira Dawn"), ("lirapc0000001", "c", "Oro Vale")):
        st.con.execute(row, (i, cid, name, NOW))
    st.con.commit()
    st.forget("tarnpc0000001", really=True)
    assert sorted(st.con.execute("SELECT name, state, owner FROM names").fetchall()) == [
        ("Lira Dawn", "pending", "tarnpc0000002"), ("Tarn Ash", "ok", "tarnpc0000002")]   # (another account's row: no claim)


def test_the_admin_log_forgets_the_names_and_ids_deleted(tmp_path):
    """2026-12-22, the second review: it kept both for a year after the player asked"""
    st = _two_pcs(tmp_path)
    for action, detail in (("name", "Tarn Ash: ok"), ("name", "Tarn Ashes: ok"), ("block", "tarnpc00 (x)"), ("block", "lirapc00 (x)")):
        D.admin_note(st.con, "acct", action, detail, NOW)
    st.block(["lirapc0000001"])
    st.forget("tarnpc0000001", account=True, really=True)
    st.forget("lirapc0000001", really=True)
    assert [d for (d,) in st.con.execute("SELECT detail FROM admin_log ORDER BY rowid")] == [
        "(deleted)", "Tarn Ashes: ok", "(deleted)", "lirapc00 (x)"]              # (a blocked one's id stays, as its block)


def test_forget_refuses_the_authors_own_and_no_id_stays_an_admin(tmp_path, capsys):
    """2026-12-22, the second review: the id stayed in the admins, so whoever registered it opened the admin page"""
    st = _two_pcs(tmp_path)
    assert st.add_admin("tarnpc0000001") == "tarnpc0000001"
    db = ["--db", str(tmp_path / "s.sqlite")]
    assert A.main([*db, "--forget", "tarnpc0000001", "--yes"]) == 1
    assert "your own installs" in capsys.readouterr().out
    assert A.main([*db, "--forget-account", "tarnpc0000002", "--yes"]) == 1       # (the same account)
    assert st.con.execute("SELECT COUNT(*) FROM installs").fetchone()[0] == 3
    # and one that goes by itself, a year idle, is no admin any more
    st.con.execute("UPDATE installs SET first=?, last=? WHERE install='tarnpc0000001'", (NOW - YEAR - 9 * 86400,) * 2)
    st.con.commit()
    A.prune(st.con, NOW)
    assert D.admin_installs(st.con) == []
