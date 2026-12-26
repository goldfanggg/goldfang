"""The shared database (release plan section 4): the client's bundle, the server's publishing rules, the round trip."""
import gzip
import json

from server.app import MIN_CORPSES, Store
from wowgold import db as D
from wowgold import share

SECRET = "test-only-address-key-not-a-real-one-0123"   # (GOLDFANG_IP_SECRET in a test: the per-address limits on)


def _bundle(region="us", house=114, quests=(), kills=(), drops=(), rates=(), scans=(), sales=()):
    return gzip.compress(json.dumps({"v": 1, "region": region, "house": house, "faction": "H", "to": 1, "scans": list(scans),
                                     "sales": list(sales), "quests": list(quests), "kills": list(kills), "drops": list(drops),
                                     "nodes": [], "rates": list(rates), "crowd": []}).encode())


def _age(st, days=2):
    """the installs made a while ago (what's published counts only installs a day old or more)"""
    st.con.execute("UPDATE installs SET first = first - ?", (days * 86400,))
    # (and an upload on the day it was made: established installs have uploaded on MIN_UPLOAD_DAYS days, 2026-11-30)
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, 'us' FROM installs")
    st.con.commit()


def test_one_install_cant_move_a_drop_rate_or_a_sale_price(tmp_path):
    # (2026-11-29, the security pass: drops and sales were raw totals, so one install's "10 million drops" moved them)
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"real{k}", "", _bundle(kills=[[4100, 20]], drops=[[4100, 2589, 10]], sales=[[0, 2772, 300, "s"]]))
    st.accept("liar", "", _bundle(kills=[[4100, 20]], drops=[[4100, 2589, 10_000_000]],
                                  sales=[[0, 2772, 9_000_000, "s"]] * 5))
    _age(st)
    out = st.published("us")
    assert out["drops"]["4100"]["items"]["2589"] == 0.5                     # (the median of 0.5, 0.5, 0.5 and 20)
    assert out["sales"]["2772"]["unit"] == 300


def test_new_installs_dont_count_for_a_day(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"real{k}", "", _bundle(quests=[[4904, 1200, 2450, 25]]))
    _age(st)
    for k in range(5):                                                      # (a burst of fresh ones, all lying)
        st.accept(f"new{k}", "", _bundle(quests=[[4904, 1, 99999, 25]]))
    assert st.published("us")["quests"]["4904"][:2] == [1200, 2450]


def test_a_malformed_upload_is_refused_whole(tmp_path):
    import zlib
    st = Store(tmp_path / "s.sqlite")
    assert st.accept("a1", "", bytes([31, 139]) + b"not gzip at all")[0] == 400                    # (corrupt gzip)
    assert st.accept("a2", "", ("[" * 100000 + "]" * 100000).encode())[0] == 400                    # (nested too deep)
    assert st.accept("a3", "", json.dumps({"v": 1, "region": "us", "quests": [[1, 2, 3, 4]]}).replace("2", "Infinity", 1).encode())[0] == 400
    assert st.accept("a4", "", json.dumps({"v": 1, "region": "us", "kills": [[2 ** 70, 5]]}).encode())[0] == 400
    assert st.con.execute("SELECT COUNT(*) FROM kills").fetchone()[0] == 0


def test_the_address_hash_is_keyed_and_cleared_after_a_day(tmp_path):
    import hashlib
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    st.register("ipk1", ip="10.0.0.5")
    h = st.con.execute("SELECT ip_hash FROM installs WHERE install='ipk1'").fetchone()[0]
    assert h and h != hashlib.sha256(b"ip:10.0.0.5").hexdigest()            # (not the plain hash anyone could reverse)
    from server.app import prune
    import time
    prune(st.con, int(time.time()) + 2 * 86400)
    assert st.con.execute("SELECT ip_hash FROM installs WHERE install='ipk1'").fetchone()[0] is None


def test_bundle_has_no_names(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.execute("INSERT INTO addon_quests VALUES ('Secret Name', 100, 4904, 2450, 1200)")
    con.execute("INSERT INTO character_xp (character, observed_at, level) VALUES ('Secret Name', 50, 29)")
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, npc) VALUES ('Secret Name', 100, 'mob', -1, 3, 4100)")
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, npc) VALUES ('Secret Name', 100, 'mob', 2589, 2, 4100)")
    con.execute("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone) VALUES ('Secret Name', 100, 60, 500, 30, 'The Barrens')")
    b = share.bundle(con, {})
    assert "Secret" not in json.dumps(b)
    assert b["quests"] == [[4904, 1200, 2450, 25]] and b["kills"] == [[4100, 3]] and b["drops"] == [[4100, 2589, 2]]
    assert b["rates"][0][:3] == ["The Barrens", None, "field"] or b["rates"][0][1] in (25, None)
    # what was sent isn't sent again
    s = share.mark_sent({"last": {}}, b)
    assert share.bundle(con, s["last"])["quests"] == []


def test_tokens_rates_and_size_are_enforced(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    status, ans = st.accept("abc123", "", _bundle())
    assert status == 200 and ans["token"]
    assert st.accept("abc123", "wrong", _bundle())[0] == 403            # the id is taken: its token is needed
    assert st.accept("abc123", ans["token"], _bundle())[0] == 200
    assert st.accept("bad id!", "", _bundle())[0] == 400
    assert st.accept("big1", "", b"x" * 6_000_000)[0] == 413


def test_publishes_only_what_enough_installs_agree_on(tmp_path):
    import time
    st = Store(tmp_path / "s.sqlite")
    hour = int(time.time()) // 3600 * 3600                                 # (scans older than the kept 30 days: left out)
    per = MIN_CORPSES // 3 + 1
    for k in range(3):
        st.accept(f"inst{k}", "", _bundle(quests=[[4904, 1200, 2450, 25]], kills=[[4100, per]], drops=[[4100, 2589, per // 2]],
                                          rates=[["The Barrens", 15, "field", 2.0, 20000 + k * 1000, 30000]],
                                          scans=[[hour, 2772, 290 + k, 40]], sales=[[0, 2772, 300, "s"]]))
    st.accept("lonely", "", _bundle(quests=[[777, 999999, 1, 30]], kills=[[9999, 500]]))   # one install: never published
    assert st.published("us")["quests"] == {}                              # (installs under a day old: nothing yet)
    _age(st)
    out = st.published("us")
    assert out["license"].startswith("CC BY 4.0")
    assert out["quests"]["4904"][:2] == [1200, 2450] and "777" not in out["quests"]
    assert "4100" in out["drops"] and "9999" not in out["drops"]
    assert abs(out["drops"]["4100"]["items"]["2589"] - (per // 2) / per) < 0.01
    assert out["rates"][0]["gph"] == 10500 and out["rates"][0]["installs"] == 3   # median of 10000/10500/11000 per hour
    assert out["prices"]["114"]["2772"] == [291, 40] and out["sales"]["2772"] == {"sold": 3, "expired": 0, "cancelled": 0, "unit": 300}
    assert out["contributors"] == 4 and "inst0" not in json.dumps(out)


def test_round_trip_over_http(tmp_path):
    import threading
    from http.server import ThreadingHTTPServer
    from server.app import handler
    st = Store(tmp_path / "s.sqlite")
    pub = tmp_path / "published"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(st, pub))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        con = D.connect(tmp_path / "c.sqlite")
        con.execute("INSERT INTO addon_quests VALUES ('A', 100, 4904, 2450, 1200)")
        root = tmp_path / "client"
        ans = share.upload(con, url, root)
        assert ans["ok"] and share.state(root)["token"]
        assert share.upload(con, url, root)["ok"]                       # second time: with the token, nothing new
        for k in (1, 2):                                                # (MIN_INSTALLS installs a quest)
            st.accept(f"other{k}", "", _bundle(region=None, quests=[[4904, 1200, 2450, 25]]))
        _age(st)
        st.publish(pub)
        share.download("us", url, root)
        assert share.published("us", root)["quests"]["4904"][:2] == [1200, 2450]
    finally:
        srv.shutdown()


def test_shared_drops_and_quests_are_used_over_classic(tmp_path):
    from wowgold import classicdb as C
    con = D.connect(tmp_path / "t.sqlite")
    con.executescript(C.SCHEMA)
    con.execute("INSERT INTO classic_drops VALUES (4100, 2589, 0.5)")
    assert C.rates(con, 4100) == {2589: 0.5 * C.FOREVER_CLOTH}
    share.CURRENT.clear()
    share.CURRENT.update({"drops": {"4100": {"corpses": 180, "items": {"2589": 0.2, "4306": 0.1}}}, "quests": {"4904": [1500, 2600, 3]}})
    try:
        r = C.rates(con, 4100)
        assert abs(r[2589] - (0.2 * 180 + 0.5 * C.FOREVER_CLOTH * 20) / 200) < 1e-9 and abs(r[4306] - 0.09) < 1e-9
    finally:
        share.CURRENT.clear()


def test_error_reports_are_grouped_for_the_author_and_never_published(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k in range(2):
        b = json.loads(gzip.decompress(_bundle()))
        b["errors"] = [["Plan.lua:12: attempt to index a nil value", "0.21.0", 3 + k]]
        st.accept(f"p{k}", "", gzip.compress(json.dumps(b).encode()))
    e = st.errors()
    assert e[0]["players"] == 2 and e[0]["times"] == 7 and e[0]["version"] == "0.21.0"
    assert "errors" not in st.published("us") and "nil value" not in json.dumps(st.published("us"))


def test_bundle_errors_lose_names_and_paths(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.execute("INSERT INTO addon_sessions (character, start) VALUES ('Secret Name', 1)")
    con.execute("INSERT INTO addon_errors VALUES (?, '0.21.0', 2, 100)",
                (r"C:\Games\WoW\_forever_\Interface\AddOns\Goldfang\Mail.lua:9: no Secret Name; C:\Users\me\x",))
    msg = share.bundle(con, {})["errors"][0][0]
    assert "Secret" not in msg and "Users" not in msg and msg.startswith("Goldfang") and "<character>" in msg


def test_hostile_uploads_are_refused_and_leave_nothing(tmp_path):
    """2026-11-15 review: a gzip bomb, malformed rows that half-committed and dodged the daily limit, fake installs."""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    bomb = gzip.compress(b"[" + b" " * 30_000_000 + b"]")                  # 30 MB of nothing, ~30 KB compressed
    assert st.accept("bomb1", "", bomb)[0] == 400
    bad = json.loads(gzip.decompress(_bundle(quests=[[4904, 1200, 2450, 25]])))
    bad["kills"] = [[4100, "lots"]]                                         # a string where a number goes
    status, ans = st.accept("bad1", "", gzip.compress(json.dumps(bad).encode()))
    assert status == 400 and st.con.execute("SELECT COUNT(*) FROM quests").fetchone()[0] == 0   # nothing of it kept
    assert st.con.execute("SELECT COUNT(*) FROM uploads WHERE install='bad1'").fetchone()[0] == 1  # but it counted
    bad["rates"] = [["Zone", 15, "x" * 500, 2.0, 1, 1]]
    assert st.accept("bad2", "", gzip.compress(json.dumps(bad).encode()))[0] == 400
    from server.app import NEW_INSTALLS_PER_IP, NEW_INSTALLS_PER_IP_HOUR
    now = 1_800_000_000
    for k in range(NEW_INSTALLS_PER_IP_HOUR):                               # one address: 10 new installs an hour
        assert st.accept(f"ipx{k}", "", _bundle(), now=now, ip="10.0.0.9")[0] == 200
    assert st.accept("ipxh", "", _bundle(), now=now, ip="10.0.0.9")[0] == 429
    assert st.accept("ipxo", "", _bundle(), now=now, ip="10.0.0.8")[0] == 200   # (another address: its own)
    k = NEW_INSTALLS_PER_IP_HOUR
    for hour in range(1, 10):                                               # ...and 30 a day
        for _ in range(NEW_INSTALLS_PER_IP_HOUR):
            if k >= NEW_INSTALLS_PER_IP:
                break
            assert st.accept(f"ipx{k}", "", _bundle(), now=now + hour * 3700, ip="10.0.0.9")[0] == 200
            k += 1
    assert st.accept("ipxd", "", _bundle(), now=now + 12 * 3700, ip="10.0.0.9")[0] == 429
    assert st.accept("ipxn", "", _bundle(), now=now + 86400 + 1, ip="10.0.0.9")[0] == 200   # (a day on)


def test_a_negative_length_is_refused_over_http(tmp_path):
    import http.client
    import threading
    from http.server import ThreadingHTTPServer
    from server.app import handler
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(Store(tmp_path / "s.sqlite"), tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        c.putrequest("POST", "/v1/upload")
        c.putheader("Content-Length", "-1")
        c.putheader("X-Install", "abc")
        c.endheaders()
        assert c.getresponse().status == 413
    finally:
        srv.shutdown()


def test_player_address_behind_the_web_server():
    from server.app import client_ip
    assert client_ip("127.0.0.1", "6.6.6.6, 203.0.113.9", True) == "203.0.113.9"   # the web server's entry, not the forged one
    assert client_ip("203.0.113.9", "6.6.6.6", True) == "203.0.113.9"             # not from the proxy: header ignored
    assert client_ip("127.0.0.1", "203.0.113.9", False) == "127.0.0.1"            # not behind a proxy: header ignored


def test_an_unknown_level_never_costs_the_upload(tmp_path, capsys):
    """2026-12-23, the live server: 3 of the 4 newest installs shared nothing for days. An hour out in the world with no
    level known couldn't be stored, and the whole upload failed, every hour; every field that may be empty is tried here"""
    st = Store(tmp_path / "s.sqlite")
    up = {"v": 1, "region": "us", "house": 114, "to": 1, "scans": [[int(__import__("time").time()), 2771, 5, None]],
          "sales": [[0, 2772, None, "e"]], "quests": [[783, None, None, None]], "errors": [["x", None, 1]],
          "rates": [["Durotar", None, "field", 0.5, 100, 900], ["Durotar", 5, "field", 1.0, 200, 900]],
          "slow": [[None, "X", 12.0, 1, None, None, None, None, None, None]],
          "learned": 1, "places": [["n", 5, 14, 40, 50, None]], "questtimes": [[783, None, None, None]]}
    assert st.accept("a1", "", json.dumps(up).encode())[0] == 200
    assert st.con.execute("SELECT zone, band, hours FROM rates").fetchall() == [("Durotar", 5, 1.0)]
    assert st.con.execute("SELECT COUNT(*) FROM quests").fetchone()[0] == 1
    def full(*a):                                               # (one that can't be stored is said in the log, without whose)
        raise __import__("sqlite3").IntegrityError("NOT NULL constraint failed: rates.band")
    st._history = full
    assert st.accept("a2", "", _bundle(kills=[[4100, 20]]))[0] == 500
    err = capsys.readouterr().err
    assert "upload not stored: IntegrityError: NOT NULL constraint failed: rates.band" in err and "a2" not in err


def test_the_upload_knows_your_level_without_another_addon(tmp_path):
    con = D.connect(tmp_path / "w.sqlite")
    con.executemany("INSERT INTO addon_sessions (character, start, stop, level, stop_level) VALUES (?,?,?,?,?)",
                    [("Tarn Ember", 1000, 5000, 11, 12), ("Oro Stone", 1000, None, None, None)])
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone) VALUES (?,?,?,?,?,?)",
                    [("Tarn Ember", 1060, 60, 100, 5, "Durotar"), ("Oro Stone", 1060, 60, 100, 5, "Durotar")])
    con.execute("INSERT INTO addon_quests (character, t, quest_id, xp, money) VALUES ('Tarn Ember', 2000, 783, 100, 40)")
    b = share.bundle(con)
    assert [r[:3] for r in b["rates"]] == [["Durotar", 10, "field"]] and b["quests"] == [[783, 40, 100, 10]]


def test_one_number_out_of_range_costs_its_row_not_the_upload(tmp_path):
    """2026-12-23: a price of 0 in one scan refused everything a player had sent, every hour; mostly wrong is still refused"""
    now = 1_800_000_000
    st = Store(tmp_path / "s.sqlite")
    up = {"v": 1, "region": "us", "house": 4, "scans": [[now, 2770, 0, 5], [now, 2771, 90, 5]], "kills": [[0, 3], [4100, 5], [4101, 6]],
          "quests": [[4904, 1200, 2450, 25], [4905, -10, 100, 25]], "errors": [["x.lua:1: boom", "0.29.1", 10 ** 8]],
          "rates": [["Durotar", 5, "field", 1.0, 10, -4], ["Durotar", 10, "field", 1.0, 10, 40]]}
    assert st.accept("a1", "", json.dumps(up).encode(), now=now)[0] == 200
    rows = lambda q: st.con.execute(q).fetchall()   # noqa: E731
    assert rows("SELECT item, min FROM scans") == [(2771, 90)] and rows("SELECT quest FROM quests") == [(4904,)]
    assert rows("SELECT npc FROM kills ORDER BY npc") == [(4100,), (4101,)] and rows("SELECT band FROM rates") == [(10,)]
    assert rows("SELECT n FROM errors") == [(10 ** 7,)]
    assert st.accept("a2", "", json.dumps(dict(up, kills=[[0, 3], [-1, 5], [4101, 6]])).encode(), now=now)[0] == 400
    assert st.accept("a5", "", json.dumps(dict(up, week=[[60, 2 * 10 ** 11, 3.0]])).encode(), now=now)[0] == 200   # (a very rich week)
    twice = dict(up, learned=1, questtimes=[[783, "1", 0, 0], [783, "2", 0, 0]], doors=[[1, 2, 3], [1, 2, 4]])
    assert st.accept("a3", "", json.dumps(twice).encode(), now=now)[0] == 200   # (the same quest listed twice: the later one)
    assert rows("SELECT minutes FROM learn_quests") == [("2",)]
    odd = dict(up, errors=[["x\ud800\x1b[2J.lua:1: boom", "0.\ud80029", 1]])   # (half a character, a terminal code)
    assert st.accept("a4", "", json.dumps(odd).encode(), now=now)[0] == 200
    assert rows("SELECT message, version FROM errors WHERE install='a4'") == [("x[2J.lua:1: boom", "0.29")]


def test_weeks_of_scans_fit_in_a_first_upload(tmp_path, monkeypatch):
    """a companion that had never got through sent every scan it had, more each hour, past what the server reads"""
    from wowgold import db as D
    from wowgold import share
    con = D.connect(tmp_path / "w.sqlite")
    from wowgold import analytics as A
    con.executemany("INSERT INTO addon_scans (t, item_id, min, qty, ruleset) VALUES (?,?,?,?,?)",
                    [(T, i, i % 7, 5, A.RULESET) for T in (3600 * 10, 3600 * 20) for i in range(1, 50)])
    monkeypatch.setattr(share, "MAX_SHARED_SCANS", 60)
    got = share.bundle(con)["scans"]
    assert len(got) == 60 and all(m > 0 for _, _, m, _ in got)        # (no price: nothing to send)
    assert sum(t == 3600 * 20 for t, *_ in got) == 42 and got[0][0] <= got[-1][0]


def test_a_level_gained_in_a_session_and_one_cut_off(tmp_path):
    from wowgold import db as D
    from wowgold import share
    con = D.connect(tmp_path / "w.sqlite")
    con.execute("INSERT INTO character_xp (character, observed_at, level) VALUES ('Tarn', 9000, 12)")
    con.executemany("INSERT INTO addon_sessions (character, start, stop, level, stop_level) VALUES ('Tarn',?,?,?,?)",
                    [(1000, 9000, 1, 12), (10000, 11000, 12, 1)])
    at = share._level_at(con)
    assert at("Tarn", 500) == 1 and at("Oro", 500) is None
    assert at("Tarn", 1500) == 1 and at("Tarn", 9500) == 12 and at("Tarn", 12000) == 12


def test_an_upload_given_up_isnt_one_sent(tmp_path):
    from wowgold import share
    share.save_state(dict(share.state(tmp_path), last={"scans": 500}), tmp_path)
    share._give_up({"to": 900}, tmp_path)
    assert share.last_sent(tmp_path) == 500 and share.state(tmp_path)["last"]["scans"] == 900
    (tmp_path / "b").mkdir()
    share.upload(None, "http://127.0.0.1:9", tmp_path / "b", parts=set())    # (every kind turned off: nothing went)
    assert share.last_sent(tmp_path / "b") is None
