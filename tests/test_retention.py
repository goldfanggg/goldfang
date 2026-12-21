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
    st.con.execute("INSERT INTO account_bnet VALUES ('bnet-hash-test', ?, 0)", (acct,))
    st.con.commit()
    assert {"quests", "learn_mobs", "sales", "account_installs", "installs"} <= set(_rows(st, old))

    A.prune(st.con, NOW)
    assert _rows(st, old) == {}                                                   # (every table, the install too)
    assert st.con.execute("SELECT COUNT(*) FROM names WHERE name='Oldtimer'").fetchone()[0] == 0
    assert st.con.execute("SELECT COUNT(*) FROM accounts WHERE account=?", (acct,)).fetchone()[0] == 0
    assert st.con.execute("SELECT COUNT(*) FROM account_bnet").fetchone()[0] == 0
    assert {"quests", "learn_mobs", "sales", "account_installs", "installs"} <= set(_rows(st, new))   # (the other kept)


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
