"""The share server's security pass, second round (2026-11-29): the address hash keyed from GOLDFANG_IP_SECRET, IPv6 by
its /64, quests from MIN_INSTALLS installs, summed figures one install can't make, scans dated ahead or long ago left
out, each install's stored rows capped, the disk guard, WAL and the lock (publish reads with it let go, a locked
database gives 503), and reports that can't break the parser."""
import gzip
import hashlib
import json
import sqlite3
import threading
import time
from http.server import ThreadingHTTPServer

import pytest

from server import app as A
from server.app import Store

SECRET = "test-only-address-key-not-a-real-one-0123"


def _bundle(**kw):
    b = {"v": 1, "region": "us", "house": 114, "to": 1, "scans": [], "sales": [], "quests": [], "kills": [], "drops": [],
         "nodes": [], "rates": []}
    b.update(kw)
    return gzip.compress(json.dumps(b).encode())


def _age(st, days=2):
    st.con.execute("UPDATE installs SET first = first - ?", (days * 86400,))
    # (and an upload on the day it was made: established installs have uploaded on MIN_UPLOAD_DAYS days, 2026-11-30)
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, 'us' FROM installs")
    st.con.commit()


# ------------------------------------------------------------------ the address hash (item 5)
def test_the_key_comes_from_the_environment_and_must_be_long_enough():
    assert A.ip_secret_from_env({"GOLDFANG_IP_SECRET": SECRET}) == SECRET
    assert A.ip_secret_from_env({"GOLDFANG_IP_SECRET": "short"}) is None
    assert A.ip_secret_from_env({}) is None


def test_the_server_wont_serve_without_the_key_and_never_prints_it(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GOLDFANG_IP_SECRET", raising=False)
    assert A.main(["--db", str(tmp_path / "s.sqlite"), "--port", "0"]) == 2
    assert "GOLDFANG_IP_SECRET" in capsys.readouterr().err
    monkeypatch.setenv("GOLDFANG_IP_SECRET", "tooShortToUse")
    assert A.main(["--db", str(tmp_path / "s.sqlite"), "--port", "0"]) == 2
    out = capsys.readouterr()
    assert "tooShortToUse" not in out.err + out.out
    # (the author's listings and the backup don't need it)
    monkeypatch.delenv("GOLDFANG_IP_SECRET", raising=False)
    assert A.main(["--db", str(tmp_path / "s.sqlite"), "--errors"]) == 0


def test_no_key_no_address_hash_stored(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    st.register("nokey1", ip="10.0.0.5")
    assert st.con.execute("SELECT ip_hash FROM installs WHERE install='nokey1'").fetchone()[0] is None
    assert not (tmp_path / "ip.secret").exists()                               # (no key file next to the data)


def test_the_hash_is_an_hmac_and_a_new_key_clears_the_old_hashes(tmp_path):
    import hmac
    p = tmp_path / "s.sqlite"
    st = Store(p, ip_secret=SECRET)
    st.register("k1", ip="10.0.0.5")
    h = st.con.execute("SELECT ip_hash FROM installs WHERE install='k1'").fetchone()[0]
    assert h == hmac.new(SECRET.encode(), b"ip:10.0.0.5", hashlib.sha256).hexdigest()
    assert h != hashlib.sha256(b"ip:10.0.0.5").hexdigest()
    st.con.close()
    st = Store(p)                                                              # (the nightly backup: no key, nothing cleared)
    assert st.con.execute("SELECT ip_hash FROM installs WHERE install='k1'").fetchone()[0] == h
    st.con.close()
    st = Store(p, ip_secret=SECRET)                                            # (the same key: kept)
    assert st.con.execute("SELECT ip_hash FROM installs WHERE install='k1'").fetchone()[0] == h
    st.con.close()
    st = Store(p, ip_secret=SECRET[::-1])                                      # (a new key: the old hashes mean nothing)
    assert st.con.execute("SELECT ip_hash FROM installs WHERE install='k1'").fetchone()[0] is None


def test_ipv6_counts_by_its_64(tmp_path):
    assert A.ip_group("2001:db8:1:2::1") == A.ip_group("2001:db8:1:2:ffff::9") == "2001:db8:1:2::/64"
    assert A.ip_group("2001:db8:1:3::1") != A.ip_group("2001:db8:1:2::1")
    assert A.ip_group("::ffff:203.0.113.9") == "203.0.113.9" and A.ip_group(" 203.0.113.9") == "203.0.113.9"
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    now = 1_800_000_000
    for k in range(A.NEW_INSTALLS_PER_IP_HOUR):                                # (a new address of the /64 each time)
        assert st.register(f"v6x{k}", now=now, ip=f"2001:db8:1:2::{k + 1:x}")[0] == 200
    assert st.register("v6over", now=now, ip="2001:db8:1:2:abcd::1")[0] == 429
    assert st.register("v6other", now=now, ip="2001:db8:1:3::1")[0] == 200


# ------------------------------------------------------------------ poisoning (item 1)
def test_a_quest_needs_min_installs_and_one_of_them_cant_move_it(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    st.accept("q0", "", _bundle(quests=[[4904, 1200, 2450, 25]]))
    st.accept("liar", "", _bundle(quests=[[4904, 999999, 9999999, 25]]))
    _age(st)
    assert "4904" not in st.published("us")["quests"]                         # (two: the average would be half the liar's)
    st.accept("q1", "", _bundle(quests=[[4904, 1200, 2450, 25]]))
    _age(st)
    assert st.published("us")["quests"]["4904"] == [1200, 2450, 2]   # (2026-12-01: the far-out one left out of the count)


def test_one_install_cant_make_a_summed_figure(tmp_path):
    assert A.fair_sum([5, 5, 5, 2000]) == 15 + 25 and A.fair_sum([0, 0, 500]) == A.FAIR_FLOOR and A.fair_sum([]) == 0
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"s{k}", "", _bundle(sales=[[0, 2772, 300, "s"]] * 5, nodes=[["Durotar", 2770, 40]]))
    st.accept("liar", "", _bundle(sales=[[0, 2772, 300, "s"]] * 2000, nodes=[["Durotar", 2770, 20000]]))
    _age(st)
    out = st.published("us")
    assert out["sales"]["2772"]["sold"] == 15 + 25                             # (was 2015)
    assert out["nodes"][0]["qty"] == 120 + 200                                 # (was 20120)


def test_a_scan_dated_ahead_or_long_ago_is_left_out_and_cant_blank_the_prices(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    now = int(time.time())
    hour = now // 3600 * 3600
    for k in range(3):
        st.accept(f"p{k}", "", _bundle(scans=[[hour, 2772, 300 + k, 10]]))
    ans = st.accept("liar", "", _bundle(scans=[[2 ** 31 - 1, 2772, 1, 10], [3600, 2772, 1, 10]]))
    assert ans[0] == 200                                                       # (taken: those rows left out)
    assert st.con.execute("SELECT COUNT(*) FROM scans WHERE install='liar'").fetchone()[0] == 0
    # one that got in some other way (an old server's): still not "the newest day"
    st.con.execute("INSERT INTO scans VALUES ('p0', 'us', 114, ?, 2772, 1, 1)", (2 ** 31 - 1,))
    st.con.commit()
    _age(st)
    assert st.published("us")["prices"]["114"]["2772"][0] == 301


def test_an_installs_stored_rows_are_capped(tmp_path, monkeypatch):
    monkeypatch.setitem(A.MAX_INSTALL_ROWS, "quests", 5)
    st = Store(tmp_path / "s.sqlite")
    status, ans = st.accept("big", "", _bundle(quests=[[q, 1, 1, 10] for q in range(1, 9)]))
    assert status == 200 and ans["full"] == ["quests"]
    status, ans = st.accept("big", ans["token"], _bundle(quests=[[q, 1, 1, 10] for q in range(100, 103)]))
    assert status == 200 and ans["full"] == ["quests"]
    assert st.con.execute("SELECT COUNT(*) FROM quests WHERE install='big'").fetchone()[0] == 5
    assert "full" not in st.accept("small", "", _bundle(quests=[[1, 1, 1, 10]]))[1]


# ------------------------------------------------------------------ overflow (item 3)
def test_out_of_range_and_odd_fields_are_refused(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    assert st.accept("h1", "", _bundle(house=2 ** 70))[0] == 400               # (was a 500 from sqlite)
    assert st.accept("h2", "", _bundle(house=-1))[0] == 400
    assert st.accept("e1", "", _bundle(errors=[["x.lua:1: boom", {"deep": [[[1]]]}, 1]]))[0] == 400
    assert st.accept("n1", "", json.dumps({"v": 1, "kills": [[4100, 1e400]]}).encode())[0] == 400   # (inf)
    assert st.accept("n2", "", json.dumps({"v": 1, "kills": [[4100, -5]]}).encode())[0] == 400
    assert st.accept("z1", "", _bundle(nodes=[["‮Durotar\x1b", 2770, 4]]))[0] == 200
    assert st.con.execute("SELECT zone FROM nodes WHERE install='z1'").fetchone()[0] == "Durotar"
    assert st.accept("z2", "", _bundle(nodes=[["​", 2770, 4]]))[0] == 400


def test_uploads_and_reports_wait_while_the_disk_is_short(tmp_path, monkeypatch):
    st = Store(tmp_path / "s.sqlite")
    tok = st.register("d1")[1]["token"]
    monkeypatch.setattr(A, "MIN_FREE_BYTES", 10 ** 30)
    assert st.accept("d1", tok, _bundle())[0] == 507
    assert st.report("d1", tok, json.dumps({"id": "r1", "t": 1, "kind": "bug", "what": "x"}).encode())[0] == 507
    assert st.con.execute("SELECT COUNT(*) FROM uploads").fetchone()[0] == 0


# ------------------------------------------------------------------ reports (item 4)
def test_a_report_that_nests_too_deep_or_says_nan_is_a_400(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = st.register("r1")[1]["token"]
    assert st.report("r1", tok, b"[" * 60_000)[0] == 400
    assert st.report("r1", tok, b'{"id": "a1", "t": NaN, "kind": "bug", "what": "x"}')[0] == 400


def test_the_discord_title_neutralises_the_version():
    m = A.discord_message({"id": "r1", "kind": "bug", "version": "[x](http://e)", "what": "hi", "install": "abc123"})
    assert "](" not in m["embeds"][0]["title"].replace("\\](", "")


# ------------------------------------------------------------------ locking (item 2)
def test_wal_lets_a_reader_and_a_writer_go_together(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "BUSY_MS", 300)
    p = tmp_path / "s.sqlite"
    st = Store(p)
    assert st.con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    reader = sqlite3.connect(str(p), isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM installs").fetchone()                 # (an open read: the backup, the listings)
    t0 = time.time()
    assert st.accept("w1", "", _bundle(quests=[[1, 1, 1, 10]]))[0] == 200
    assert time.time() - t0 < 0.3
    reader.close()


def test_publish_reads_with_the_lock_let_go(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"p{k}", "", _bundle(quests=[[4904, 1200, 2450, 25]]))
    _age(st)
    held = []
    real = st.published
    st.published = lambda region, now=None, con=None, prev=None: held.append(st.lock.locked()) or real(region, now, con, prev)
    st.publish(tmp_path / "pub")
    assert held == [False]
    assert json.loads(gzip.decompress((tmp_path / "pub" / "us.json.gz").read_bytes()))["quests"]["4904"][:2] == [1200, 2450]


def test_a_locked_database_gives_503_and_leaves_nothing_open(tmp_path, monkeypatch):
    import urllib.error
    import urllib.request
    monkeypatch.setattr(A, "BUSY_MS", 200)
    p = tmp_path / "s.sqlite"
    st = Store(p)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    hog = sqlite3.connect(str(p), isolation_level=None)
    try:
        hog.execute("BEGIN IMMEDIATE")                                         # (another writer holding sqlite's lock)
        req = urllib.request.Request(url + "/v1/register", data=b"", method="POST", headers={"X-Install": "lk1"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=10)
        assert e.value.code == 503
        assert not st.con.in_transaction                                       # (rolled back, nothing left for the next)
        hog.execute("ROLLBACK")
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.loads(r.read())["token"]
    finally:
        hog.close()
        srv.shutdown()


def test_a_slow_drip_body_cant_hold_a_slot(tmp_path, monkeypatch):
    import socket
    import urllib.error
    import urllib.request
    monkeypatch.setattr(A, "MAX_CONNECTIONS", 1)
    monkeypatch.setattr(A, "BODY_SECS", 1.0)
    monkeypatch.setattr(A, "SLOT_WAIT", 0.2)
    st = Store(tmp_path / "s.sqlite")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        s.sendall(b"POST /v1/upload HTTP/1.1\r\nHost: x\r\nX-Install: drip1\r\nContent-Length: 1000\r\n\r\n")
        t0 = time.time()
        time.sleep(0.3)
        # (2026-12-22: it doesn't take the only slot while it's read: someone else's request is answered)
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/report", data=b"{}", method="POST")
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=10)
        assert e.value.code == 403                                             # (not registered: the server's own answer)
        answer = b""
        while b"\r\n\r\n" not in answer and time.time() - t0 < 8:
            try:
                s.sendall(b"x")                                                # (a byte at a time, under the socket timeout)
                s.settimeout(0.2)
                answer += s.recv(4096)
            except socket.timeout:
                pass
            except OSError:
                break
        assert answer.startswith(b"HTTP/1.0 503") and time.time() - t0 < 5     # (cut off after BODY_SECS)
    finally:
        s.close()
        srv.shutdown()


def test_an_install_counts_once_it_has_uploaded_on_two_days(tmp_path):
    # 2026-11-30, the owner: "do all of them" (the open item: many addresses, made a day early, outvoting the few real
    # players): a day old isn't enough, it must have uploaded on MIN_UPLOAD_DAYS different days
    from server.app import Store
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"real{k}", "", _bundle(quests=[[4904, 1200, 2450, 25]]))
    _age(st)
    for k in range(5):                                                      # (a day old, but only ever uploaded once)
        st.accept(f"fake{k}", "", _bundle(quests=[[4904, 1, 99999, 25]]))
    st.con.execute("UPDATE installs SET first = first - 172800 WHERE install LIKE 'fake%'")
    st.con.execute("UPDATE uploads SET t = t - 172800 WHERE install LIKE 'fake%'")
    st.con.commit()
    assert st.published("us")["quests"]["4904"][:2] == [1200, 2450]


def test_installs_made_on_one_network_in_a_day_count_once_in_the_published_files(tmp_path):
    # (2026-12-01, the second security pass: with MIN_INSTALLS 3, three installs one person made could set a median)
    assert A.net_group("203.0.113.9") == A.net_group("203.0.113.200") == "203.0.113.0/24"
    assert A.net_group("2001:db8:1:2::1") == A.net_group("2001:db8:1:ffff::1") == "2001:db8:1::/48"
    assert A.net_group("::ffff:203.0.113.9") == "203.0.113.0/24"
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    for k, ip in enumerate(("203.0.113.5", "203.0.113.6", "203.0.113.7")):     # one person, one network
        st.accept(f"sock{k}", "", _bundle(quests=[[4904, 999999, 9999999, 25]]), ip=ip)
    _age(st)
    assert "4904" not in st.published("us")["quests"]                         # (one family: one install)
    fam = {r[0] for r in st.con.execute("SELECT family FROM installs")}
    assert fam == {"sock0"}                                                   # (the first one's id: no address)
    for k, ip in enumerate(("198.51.100.4", "192.0.2.8")):                    # two real players elsewhere
        st.accept(f"real{k}", "", _bundle(quests=[[4904, 1200, 2450, 25]]), ip=ip)
    _age(st)
    assert st.published("us")["quests"]["4904"] == [1200, 2450, 2]            # (the median is the real players')   # (2026-12-01: the far-out one left out of the count)
    # a day later the network's hash is gone (as the address's); a new install there is its own family
    assert st.con.execute("SELECT COUNT(*) FROM installs WHERE net_hash IS NOT NULL").fetchone()[0] == 5
    A.prune(st.con, int(time.time()) + 3 * 86400)
    assert st.con.execute("SELECT COUNT(*) FROM installs WHERE ip_hash IS NOT NULL OR net_hash IS NOT NULL").fetchone()[0] == 0
    # the leaderboard still counts each install (two players in one home both show)
    assert {"sock0", "sock1", "sock2"} <= A.established(st.con, int(time.time()))


def test_a_family_is_never_inherited_so_a_busy_network_does_not_chain(tmp_path):
    # (2026-12-01, the review: each install joined whoever came in the day before it, so a shared /24 chained for weeks)
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    day = 86400
    st.accept("a", "", _bundle(), ip="203.0.113.5")
    st.con.execute("UPDATE installs SET first = first - ? WHERE install='a'", (int(0.6 * day),))
    st.con.commit()
    st.accept("b", "", _bundle(), ip="203.0.113.6")                     # (within a's day: a's family)
    st.con.execute("UPDATE installs SET first = first - ? WHERE install IN ('a', 'b')", (int(0.6 * day),))
    st.con.commit()
    st.accept("c", "", _bundle(), ip="203.0.113.7")                     # (a is past a day, b only joined it: its own)
    fam = dict(st.con.execute("SELECT install, family FROM installs"))
    assert fam == {"a": "a", "b": "a", "c": "c"}


# ------------------------------------------------------------------ the 2026-12-15 review
def test_an_upload_that_expands_too_far_is_refused_before_it_is_parsed(tmp_path):
    """a small gzip that unpacks past MAX_INFLATED (8 MB) is a 400; it never reaches json.loads"""
    st = Store(tmp_path / "s.sqlite")
    bomb = gzip.compress(b"[" + b"1.5," * (A.MAX_INFLATED // 4 + 10) + b"1]")
    assert len(bomb) < 100_000
    status, ans = st.accept("bomb1", "", bomb)
    assert status == 400 and "ValueError" in ans["error"]


def test_only_parse_slots_uploads_are_unpacked_at_once_and_the_rest_get_503(tmp_path, monkeypatch):
    st = Store(tmp_path / "s.sqlite")
    monkeypatch.setattr(A, "SLOT_WAIT", 0.1)
    assert A.PARSE_SLOTS == 2
    for _ in range(A.PARSE_SLOTS):                       # (two big uploads being read)
        assert st._parsing.acquire(timeout=1)
    status, ans = st.accept("wait1", "", _bundle())
    assert status == 503 and "busy" in ans["error"]
    for _ in range(A.PARSE_SLOTS):
        st._parsing.release()
    token = st.con.execute("SELECT 1 FROM installs WHERE install='wait1'").fetchone()
    assert token is not None                              # (registered on the first try, as any upload)


# ------------------------------------------------------------------ days shared, outlasting the upload log (2026-12-22)
def test_an_install_left_alone_for_months_has_no_say(tmp_path):
    # (the review: any install older than the 90-day log counted in full, though it had never shared)
    st = Store(tmp_path / "s.sqlite")
    day, now = 86400, int(time.time())
    for k in range(3):
        tok = st.register(f"sleeper{k}", now=now - 120 * day)[1]["token"]
        assert st.accept(f"sleeper{k}", tok, _bundle(quests=[[4904, 999999, 9, 25]]), now=now)[0] == 200
        tok = st.register(f"real{k}", now=now - 5 * day)[1]["token"]
        for d in (2, 1, 0):
            st.accept(f"real{k}", tok, _bundle(quests=[[4904, 1200, 2450, 25]]), now=now - d * day)
    assert A.established(st.con, now) == {"real0", "real1", "real2"}
    assert st.published("us", now=now)["quests"]["4904"][:2] == [1200, 2450]


def test_days_shared_are_kept_when_the_log_is_pruned(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    day, now = 86400, int(time.time())
    st.register("tarnpc1", now=now - 100 * day)
    for d in (99, 98, 98, 97, 91, 90, 89, 3):
        st.con.execute("INSERT INTO uploads (install, t, bytes, region) VALUES ('tarnpc1', ?, 0, 'us')", (now - d * day,))
    st.con.commit()
    assert A.days_shared(st.con)["tarnpc1"] == 7
    for later in (0, 3600, 2 * day, 200 * day):                         # (pruned hourly, over the edge of a day, and all of it)
        A.prune(st.con, now + later)
        assert A.days_shared(st.con)["tarnpc1"] == 7
    assert "tarnpc1" in A.established(st.con, now + 200 * day)          # (a real player back after months still counts)


def test_a_database_from_before_gets_its_days_from_what_it_holds(tmp_path):
    """the server's own database as 0.29.124's made it (tables of its version, an install older than its log)"""
    p, day, now = tmp_path / "s.sqlite", 86400, int(time.time())
    con = sqlite3.connect(p)
    con.executescript("""
        CREATE TABLE installs (install TEXT PRIMARY KEY, token_hash TEXT NOT NULL, first INTEGER, last INTEGER, ip_hash TEXT,
                               net_hash TEXT, family TEXT);
        CREATE TABLE uploads (install TEXT, t INTEGER, bytes INTEGER, region TEXT, kind TEXT);
        CREATE TABLE history (install TEXT, day INTEGER, quests INTEGER, xp INTEGER, kills INTEGER, hours REAL, gold INTEGER,
                              week_earned INTEGER, week_hours REAL, band INTEGER, PRIMARY KEY (install, day)) WITHOUT ROWID;
        CREATE TABLE hoard_finds (install TEXT, cid TEXT, item INTEGER, t INTEGER, PRIMARY KEY (install, cid, item)) WITHOUT ROWID;
    """)
    con.execute("INSERT INTO installs VALUES ('longtime', ?, ?, ?, NULL, NULL, 'longtime')", (A._h("t1"), now - 120 * day, now))
    con.execute("INSERT INTO installs VALUES ('quiet', ?, ?, ?, NULL, NULL, 'quiet')", (A._h("t2"), now - 120 * day, now))
    con.execute("INSERT INTO installs VALUES ('recent', ?, ?, ?, NULL, NULL, 'recent')", (A._h("t3"), now - 20 * day, now))
    for d in (110, 105, 100, 95, 10):
        con.execute("INSERT INTO history (install, day) VALUES ('longtime', ?)", (now // day - d,))
    for i, d in (("longtime", 10), ("recent", 9), ("recent", 8), ("recent", 8)):
        con.execute("INSERT INTO uploads VALUES (?, ?, 0, 'us', NULL)", (i, now - d * day))
    con.commit()
    con.close()
    for _ in range(2):                                                    # (a restart doesn't add them again)
        st = Store(p)
        assert A.days_shared(st.con) == {"longtime": 5, "recent": 2}
        assert A.established(st.con, now) == {"longtime", "recent"}
        assert st.known("quiet", "t2")
        A.prune(st.con, now)
        st.con.close()
    # and the server from before still reads it: its inserts name their columns, or the tables kept their width
    con = sqlite3.connect(p)
    con.execute("INSERT INTO installs (install, token_hash, first, last, ip_hash, net_hash, family) VALUES ('n', 'x', 1, 1, NULL, NULL, 'n')")
    con.execute("INSERT OR IGNORE INTO hoard_finds VALUES ('n', 'c', 1, 1)")
    con.close()


def test_the_days_marks_go_when_the_day_is_over_even_on_a_quiet_one(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    now = 1_800_000_000 // 86400 * 86400 + 3600
    st.downloaded("Goldfang.zip", now=now, ip="203.0.113.9")
    st.feed_fetched("tarnpc1", now=now)
    count = lambda: [st.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("dl_seen", "feed_seen")]   # noqa: E731
    A.prune(st.con, now + 3600)
    assert count() == [1, 1]
    A.prune(st.con, now + 86400)
    assert count() == [0, 0]


# ------------------------------------------------------------------ the price feed's tag (2026-12-22)
def test_a_feed_replaced_while_one_is_sent_keeps_each_its_own_tag(tmp_path):
    now = int(time.time())
    feed = lambda at: gzip.compress(json.dumps({"v": 1, "at": at, "houses": {"1": {"items": {}}}}).encode())   # noqa: E731
    assert A.put_prices(tmp_path, "us", feed(now - 3600))[0] == 200
    old = A.get_prices(tmp_path, "us")
    assert A.put_prices(tmp_path, "us", feed(now))[0] == 200
    new = A.get_prices(tmp_path, "us")
    for body, tag in (old, new):
        assert tag == '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    assert old[1] != new[1]


# ------------------------------------------------------------------ slow bodies (2026-12-22)
def test_stalled_uploads_from_one_address_keep_no_one_else_out(tmp_path, monkeypatch):
    # (the review: 32 stalled uploads, no install needed, and every page and upload got 503 for two minutes)
    import socket
    import urllib.error
    import urllib.request
    monkeypatch.setattr(A, "MAX_CONNECTIONS", 2)
    monkeypatch.setattr(A, "MAX_OPEN_PER_IP", 3)
    monkeypatch.setattr(A, "SLOT_WAIT", 0.5)
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub", behind_proxy=True))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def ask(path, ip, data=None, install="tarnpc1"):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                     headers={"X-Forwarded-For": ip, "X-Install": install})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def stall(ip):
        s = socket.create_connection(("127.0.0.1", port), timeout=10)
        s.sendall(f"POST /v1/upload HTTP/1.1\r\nHost: x\r\nX-Install: drip1\r\nX-Forwarded-For: {ip}\r\n"
                  "Content-Length: 1000\r\n\r\n{".encode())
        return s
    held = [stall("203.0.113.9") for _ in range(6)]
    try:
        time.sleep(0.5)
        assert ask("/v1/board?region=us", "198.51.100.4") == 200
        assert ask("/v1/upload", "198.51.100.4", _bundle()) == 200
        assert ask("/v1/upload", "203.0.113.9", _bundle(), "lirapc1") == 503    # (that address has its share open)
        for s in held:
            s.close()
        time.sleep(0.5)
        assert ask("/v1/upload", "203.0.113.9", _bundle(), "lirapc1") == 200    # (and has it back once they end)
    finally:
        srv.shutdown()


def test_a_slow_but_honest_upload_gets_through(tmp_path, monkeypatch):
    import socket
    monkeypatch.setattr(A, "MAX_CONNECTIONS", 1)
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    body = _bundle(kills=[[4100, 20]])
    s = socket.create_connection(("127.0.0.1", srv.server_address[1]), timeout=10)
    try:
        s.sendall(f"POST /v1/upload HTTP/1.1\r\nHost: x\r\nX-Install: tarnpc1\r\nContent-Length: {len(body)}\r\n\r\n".encode())
        for k in range(0, len(body), 20):
            s.sendall(body[k:k + 20])
            time.sleep(0.05)
        assert s.recv(100).startswith(b"HTTP/1.0 200")
        assert st.con.execute("SELECT corpses FROM kills").fetchall() == [(20,)]
    finally:
        s.close()
        srv.shutdown()


def test_bodies_being_read_are_bounded_in_all(monkeypatch):
    monkeypatch.setattr(A, "MAX_READING", 100)
    monkeypatch.setattr(A, "MAX_READING_NEW", 50)
    monkeypatch.setattr(A, "MAX_READING_PER_IP", 70)
    b, x, y, new = A.Bodies(), ("x", True), ("y", True), ("x", False)
    assert b.enter(x) and b.add(x, 60) and not b.add(x, 20) and b.enter(y) and not b.add(y, 60)
    assert b.enter(new) and b.add(new, 50) and not b.add(new, 1) and b.add(y, 40)   # (without a token: its own allowance)
    b.leave(x, 60)
    assert b.add(y, 20) and set(b.open) == {y, new}
    b.leave(y, 60)
    b.leave(new, 50)
    assert b.open == {} and b.bytes == {}


def test_bodies_without_an_install_keep_no_registered_player_or_login_out(tmp_path, monkeypatch):
    # (2026-12-22, the second review: 13 of them, 2 addresses, no install, and every upload and login got 503)
    import socket
    import urllib.error
    import urllib.request
    monkeypatch.setattr(A, "MAX_READING", 20_000)
    monkeypatch.setattr(A, "MAX_READING_NEW", 5_000)
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    tok = st.register("tarnpc1")[1]["token"]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub", behind_proxy=True, admin_key="k"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, held = srv.server_address[1], []

    def ask(path, data, **headers):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers={
            "X-Forwarded-For": "198.51.100.4", **{k.replace("_", "-"): v for k, v in headers.items()}})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        for k in range(8):
            s = socket.create_connection(("127.0.0.1", port), timeout=10)
            s.sendall(f"POST /v1/upload HTTP/1.1\r\nHost: x\r\nX-Install: nobody\r\nX-Token: made-up\r\n"
                      f"X-Forwarded-For: 203.0.113.{k % 4}\r\nContent-Length: 4000\r\n\r\n".encode() + b"x" * 3000)
            held.append(s)
        time.sleep(0.5)
        assert ask("/v1/upload", b"x" * 3000, X_Install="nobody2") == 503    # (their allowance is full)
        assert ask("/v1/upload", _bundle(), X_Install="tarnpc1", X_Token=tok) == 200
        assert ask("/v1/report", b"x" * 4000, X_Install="tarnpc1", X_Token=tok) == 400   # (read: not a report)
        assert ask("/v1/login", json.dumps({"code": "a" * 30}).encode()) == 403          # (read: a wrong code)
        assert ask("/v1/prices/us", b"x" * 9000, X_Admin="k") == 400         # (the author's feed: not counted at all)
    finally:
        for s in held:
            s.close()
        srv.shutdown()


def test_a_report_with_half_a_character_is_stored(tmp_path):
    # (random input, 2026-12-22: sqlite can't store a lone surrogate, so the report got no answer and was sent for ever)
    st = Store(tmp_path / "s.sqlite")
    token = st.register("k1")[1]["token"]
    body = json.dumps({"id": "r1", "kind": "bug", "t": 5, "what": "The arrow\ud800 spins", "ctx": ["a\udfff"]}).encode()
    assert st.report("k1", token, body)[0] == 200
    assert st.reports(days=99999)[0]["what"] == "The arrow spins"
