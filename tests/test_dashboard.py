"""Your dashboard on goldfang.gg (2026-12-02, the owner: "a login process on the site and add dashboards for users based on
their data"; then "yes go with your recommendations"): no password and no e-mail. The companion, holding its install's
token, asks for a one-time login; the site swaps it (or its short code, typed on a phone) for a 30-day session; the
dashboard is what the account's installs share, beside everyone's published medians."""
import gzip
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from server import app as A
from server import dash as D
from server.app import Store

SECRET = "test-only-address-key-not-a-real-one-0123"


def _bundle(**kw):
    b = {"v": 1, "region": "us", "house": 114, "to": 1, "scans": [], "sales": [], "quests": [], "kills": [], "drops": [],
         "nodes": [], "rates": []}
    b.update(kw)
    return gzip.compress(json.dumps(b).encode())


def _install(st, name="inst1"):
    status, ans = st.register(name)
    assert status == 200
    return name, ans["token"]


def test_a_login_from_the_companion_becomes_a_session_once(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    assert st.login_start(inst, "wrong")[0] == 403                     # (only the install holding the token)
    status, ans = st.login_start(inst, token)
    assert status == 200 and len(ans["code"]) > 30 and len(ans["short"]) == 9 and ans["short"][4] == "-"
    status, got = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.1")
    assert status == 200 and got["session"]
    assert st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.1")[0] == 403   # (once)
    # the short code, typed on a phone with a space and in small letters
    _, ans2 = st.login_start(inst, token)
    typed = ans2["short"].replace("-", " ").lower()
    status, got2 = st.login(json.dumps({"short": typed}).encode(), ip="10.0.0.2")
    assert status == 200 and got2["session"] != got["session"]
    # the session reads the dashboard; a made-up one doesn't
    assert st.me("Bearer " + got["session"], tmp_path / "pub")[0] == 200
    assert st.me("Bearer " + "x" * 43, tmp_path / "pub")[0] == 401
    st.logout("Bearer " + got["session"])
    assert st.me("Bearer " + got["session"], tmp_path / "pub")[0] == 401
    # only hashes are kept
    rows = st.con.execute("SELECT * FROM sessions").fetchall() + st.con.execute("SELECT * FROM logins").fetchall()
    assert not any(got2["session"] in str(r) or ans2["code"] in str(r) for r in rows)


def test_an_old_code_and_guessing_are_refused(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    now = int(time.time())
    _, ans = st.login_start(inst, token, now=now - D.LOGIN_SECS - 5)
    assert st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.3")[0] == 403    # (over 10 minutes old)
    for _ in range(D.MAX_FAILS_HOUR):
        assert st.login(json.dumps({"short": "AAAA-AAAA"}).encode(), ip="10.0.0.4")[0] == 403
    _, ans = st.login_start(inst, token)
    assert st.login(json.dumps({"short": ans["short"]}).encode(), ip="10.0.0.4")[0] == 429   # (that address: an hour off)
    assert st.login(json.dumps({"short": ans["short"]}).encode(), ip="10.9.0.4")[0] == 200   # (another: fine)
    assert st.login(b"not json", ip="10.9.0.5")[0] == 400


def test_the_dashboard_is_what_you_share_beside_everyone(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    day = int(time.time()) // 86400
    body = _bundle(rates=[["The Barrens", 15, "field", 2.0, 30000, 40000]],
                   # (a day as the companion sends it: the epoch second it began; one sale 40 days ago, past the list)
                   sales=[[day * 86400, 2589, 120, "s"], [day * 86400, 2589, 120, "s"], [day * 86400, 2589, None, "e"],
                          [(day - 40) * 86400, 2589, 999, "s"]],
                   pace=[["WARRIOR", 15, 200, 24.0, 22.0]],
                   week=[[15, 50000, 4.0]], learned=True, questtimes=[[871, "10,12,14", 0, 0], [872, "16", 0, 0]])
    assert st.accept(inst, token, body, ip="10.0.0.9")[0] == 200
    pub = tmp_path / "pub"
    pub.mkdir()
    (pub / "us.json.gz").write_bytes(gzip.compress(json.dumps({
        "rates": [{"zone": "The Barrens", "band": 15, "kind": "field", "gph": 12000, "xph": 18000, "hours": 40, "installs": 6}],
        "pace": [{"cls": "WARRIOR", "band": 15, "kills": 9000, "median": 25.0, "installs": 7}],
        "questtimes": {"871": [8.0, 5], "872": [20.0, 6]}, "compare": {"1-29": [5000, 8000, 11000, 15000, 22000, 9]},
        "contributors": 12}).encode()))
    _, ans = st.login_start(inst, token)
    _, s = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9")
    status, me = st.me("Bearer " + s["session"], pub)
    assert status == 200 and me["region"] == "us" and me["contributors"] == 12
    r = me["rates"][0]
    assert (r["zone"], r["gph"], r["xph"], r["everyone"]["gph"]) == ("The Barrens", 15000, 20000, 12000)
    assert me["pace"][0]["everyone"]["median"] == 25.0
    assert me["week"][0]["gph"] == 12500 and me["compare"]["1-29"][2] == 11000
    assert me["quests"]["timed"] == 2 and me["quests"]["quickest"][0]["quest"] == 872 and me["quests"]["slowest"][0]["quest"] == 871   # (16 against 20; 12 against 8)
    assert me["sales"]["total"] == {"sold": 2, "expired": 1, "cancelled": 0, "gold": 240}
    assert me["sales"]["all"] == [[2589, 2, 1, 0, 240]]   # (every item, for the spreadsheet file)
    assert me["shared"]["gold"] and me["shared"]["auctions"] and not me["shared"]["prices"]
    assert inst not in json.dumps({k: v for k, v in me.items() if k != "pcs"})   # (no install id on the page,
    # but the list of your PCs: an id's first 8 characters only, to remove one, 2026-12-19)
    assert [p["id"] for p in me["pcs"]] == [inst[:8]]


def test_the_charts_history_and_map_of_where_you_walked(tmp_path):
    # 2026-12-03, the owner: "Dashboard is very weak ... even just more visuals to represent the data"; "All three"
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    now = int(time.time())
    day = now // 86400
    body = _bundle(rates=[["The Barrens", 15, "field", 2.0, 30000, 40000], ["Wailing Caverns", 15, "dungeon", 1.0, 5000, 9000]],
                   quests=[[871, 500, 1200, 12], [872, 0, 900, 17], [873, 100, 300, 27]],
                   kills=[[3050, 12], [3051, 30]], drops=[[3050, 2589, 7]], nodes=[["The Barrens", 2770, 9]],
                   sales=[[day * 86400, 2589, 120, "s"], [(day - 1) * 86400, 2589, None, "c"]],
                   week=[[15, 50000, 4.0]], learned=True, paths=[[1413, 100, 101, 3], [1413, 101, 302, 1], [1411, 5, 6, 2]],
                   questtimes=[[871, "10", 0, 0], [872, "40", 0, 0]])
    assert st.accept(inst, token, body, now=now, ip="10.0.0.9")[0] == 200
    # a second upload the same day replaces that day's row; one the next day adds a row
    assert st.accept(inst, token, _bundle(kills=[[3050, 3]]), now=now + 60, ip="10.0.0.9")[0] == 200
    assert st.accept(inst, token, _bundle(kills=[[3050, 5]]), now=now + 86400, ip="10.0.0.9")[0] == 200
    pub = tmp_path / "pub"
    pub.mkdir()
    (pub / "us.json.gz").write_bytes(gzip.compress(json.dumps({"questtimes": {"871": [20.0, 5], "872": [20.0, 6]}}).encode()))
    _, ans = st.login_start(inst, token)
    _, s = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9")
    auth = "Bearer " + s["session"]
    status, me = st.me(auth, pub, now=now + 86400)
    assert status == 200
    assert me["totals"] == {"hours": 3.0, "gold": 35000, "xp": 49000, "quests": 3, "quest_xp": 2400, "quest_gold": 600, "kills": 50}
    assert [k["kind"] for k in me["kinds"]] == ["field", "dungeon"]
    assert me["quests"]["by_band"] == [{"band": 10, "n": 1, "xp": 1200, "gold": 500}, {"band": 15, "n": 1, "xp": 900, "gold": 0},
                                       {"band": 25, "n": 1, "xp": 300, "gold": 100}]
    assert me["quests"]["ratio_steps"]["n"] == [0, 1, 0, 0, 0, 0, 1]          # (half the time; twice as long)
    assert me["kills"][0] == {"npc": 3051, "n": 30} and me["kills"][1]["n"] == 20
    assert me["drops"] == [{"item": 2589, "n": 7}] and me["nodes"] == [{"zone": "The Barrens", "item": 2770, "n": 9}]
    assert [(d["day"], d["gold"], d["cancelled"]) for d in me["sales"]["by_day"]] == [(day - 1, 0, 1), (day, 120, 0)]
    assert [(h["day"], h["kills"], h["quests"]) for h in me["history"]] == [(day, 45, 3), (day + 1, 50, 3)]
    assert me["history"][0]["week_earned"] == 50000 and me["history"][0]["band"] == 15
    assert me["walked"] == [{"map": 1413, "stretches": 2, "times": 4}, {"map": 1411, "stretches": 1, "times": 2}]
    status, p = st.me_paths(auth, 1413)
    assert status == 200 and p["grid"] == 200 and p["edges"] == [[100, 101, 3], [101, 302, 1]]
    assert st.me_paths("Bearer " + "x" * 43, 1413)[0] == 401
    # the history is kept a year
    A.prune(st.con, now + 400 * 86400)
    assert st.con.execute("SELECT COUNT(*) FROM history").fetchone()[0] == 0


def test_the_site_calls_it_across_origins(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    inst, token = _install(st)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        req = urllib.request.Request(url + "/v1/me", method="OPTIONS", headers={"Origin": "https://goldfang.gg"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.status == 204 and "Authorization" in r.headers["Access-Control-Allow-Headers"]
            assert r.headers["Access-Control-Allow-Origin"] == "https://goldfang.gg"
        req = urllib.request.Request(url + "/v1/login/start", data=b"", method="POST",
                                     headers={"X-Install": inst, "X-Token": token})
        with urllib.request.urlopen(req, timeout=10) as r:
            code = json.loads(r.read())["code"]
        req = urllib.request.Request(url + "/v1/login", data=json.dumps({"code": code}).encode(), method="POST",
                                     headers={"Origin": "https://goldfang.gg", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            session = json.loads(r.read())["session"]
        req = urllib.request.Request(url + "/v1/me", headers={"Authorization": "Bearer " + session})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.loads(r.read())["ok"] and r.headers["Cache-Control"] == "no-store"
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(url + "/v1/me"), timeout=10)
        assert e.value.code == 401
    finally:
        srv.shutdown()


def test_the_companion_opens_the_dashboard_logged_in(tmp_path):
    # share.dashboard_login: registered if need be, then a one-time login; the site's page swaps the code in its link
    from wowgold import share as S
    st = Store(tmp_path / "s.sqlite")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        d = S.dashboard_login(tmp_path / "home", server=url)
        assert d["url"].startswith("https://goldfang.gg/me.html#c=") and len(d["short"]) == 9
        code = d["url"].split("#c=", 1)[1]
        assert st.login(json.dumps({"code": code}).encode())[0] == 200
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ the security review's fixes (2026-12-02)

def test_a_link_code_still_works_on_an_address_others_have_locked():
    # (someone else on your address, a shared one, used up the wrong-code allowance: the companion's link still works;
    # typed short codes don't, past the limit, or there'd be no limit on guessing them)
    st = Store(tmp := __import__("pathlib").Path(__import__("tempfile").mkdtemp()) / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    for _ in range(D.MAX_FAILS_HOUR):
        st.login(json.dumps({"short": "AAAA-AAAA"}).encode(), ip="10.0.0.4")
    _, ans = st.login_start(inst, token)
    assert st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.4")[0] == 200


def test_the_network_counts_too_and_logins_an_hour_count_used_ones(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    # (a whole /48's /64s: many addresses, one network)
    for i in range(D.MAX_FAILS_NET_HOUR):
        assert st.login(json.dumps({"short": "AAAA-AAAA"}).encode(), ip=f"2001:db8:0:{i:x}::1")[0] == 403
    assert st.login(json.dumps({"short": "AAAA-AAAA"}).encode(), ip="2001:db8:0:ffff::1")[0] == 429
    inst, token = _install(st, "inst2")
    for _ in range(D.MAX_LOGINS_HOUR):
        _, ans = st.login_start(inst, token)
        st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.7.0.1")   # (each used at once)
    assert st.login_start(inst, token)[0] == 429


def test_the_new_session_is_kept_at_the_cap_and_hashes_are_keyed(tmp_path):
    import hashlib
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    now = int(time.time())
    st.con.execute("DELETE FROM login_log")
    for i in range(D.MAX_SESSIONS + 5):     # (all in the same second)
        _, ans = st.login_start(inst, token, now=now)
        st.con.execute("DELETE FROM login_log")
        s, got = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.8.0.1", now=now)
        assert s == 200 and st.me("Bearer " + got["session"], tmp_path / "pub", now=now)[0] == 200
    assert st.con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == D.MAX_SESSIONS
    plain = hashlib.sha256(got["session"].encode()).hexdigest()
    assert not st.con.execute("SELECT 1 FROM sessions WHERE sid_hash=?", (plain,)).fetchone()   # (keyed, not plain)


def test_a_blocked_install_is_logged_out_and_me_reads_without_the_lock(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st, "abcdef123")
    _, ans = st.login_start(inst, token)
    _, got = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.9.9.9")
    with st.lock:   # (an upload holding the lock: the dashboard still answers)
        assert st.me("Bearer " + got["session"], tmp_path / "pub")[0] == 200
    st.block(["abcdef"])
    assert st.me("Bearer " + got["session"], tmp_path / "pub")[0] == 401


def test_the_address_is_the_web_servers_however_it_passes_the_header_on():
    import email.message
    m = email.message.Message()
    m["X-Forwarded-For"] = "6.6.6.6"            # (the client's forged line)
    m["X-Forwarded-For"] = "203.0.113.7"        # (the web server's own line)
    assert A.client_ip("127.0.0.1", A._forwarded(m), True) == "203.0.113.7"
    m2 = email.message.Message()
    m2["X-Forwarded-For"] = "6.6.6.6, 203.0.113.7"   # (appended to the client's)
    assert A.client_ip("127.0.0.1", A._forwarded(m2), True) == "203.0.113.7"


def test_the_window_bridge_takes_only_the_apis_own_methods():
    # 2026-12-02, the security review: pywebview walks "a.b.c" with getattr, so a page in the window could call
    # "_tray.quit" or "_window.gui.os.system" past every ours_only check
    from wowgold import companion as C
    import webview.util as U
    api = C.Api.__new__(C.Api)
    for bad in ("_tray.quit", "_window.gui.os.system", "_root", "state.__class__", "__init__", "", None, "a-b"):
        assert not C.bridge_allowed(api, bad), bad
    for good in ("state", "open_dashboard", "quit", "pywebviewMoveWindow"):
        assert C.bridge_allowed(api, good), good
    calls = []
    real = U.js_bridge_call
    import webview.platforms.edgechromium as E
    real_e = E.js_bridge_call
    try:
        U.js_bridge_call = lambda *a: calls.append(a[1])
        C.guard_bridge(api)
        U.js_bridge_call(None, "_tray.quit", None, "1")
        U.js_bridge_call(None, "state", None, "2")
        assert calls == ["state"]
    finally:
        U.js_bridge_call, E.js_bridge_call = real, real_e


def test_the_install_token_is_kept_encrypted_on_windows(tmp_path):
    # 2026-12-02, the security review: the token, now also the key to the dashboard's login, was plain text in share.json
    import os
    from wowgold import share as S
    S.save_state({"install": "abc123", "token": "secret-token-value", "last": {}}, tmp_path)
    raw = (tmp_path / "data" / "share.json").read_text(encoding="utf-8")
    if os.name == "nt":
        assert "secret-token-value" not in raw and "token_dp" in raw
    assert S.state(tmp_path)["token"] == "secret-token-value"
    # (a plain one from before is read, and sealed at once)
    (tmp_path / "data" / "share.json").write_text('{"install": "abc123", "token": "old-plain", "last": {}}', encoding="utf-8")
    assert S.state(tmp_path)["token"] == "old-plain"
    if os.name == "nt":
        assert "old-plain" not in (tmp_path / "data" / "share.json").read_text(encoding="utf-8")


def _session(st, inst, token):
    _, ans = st.login_start(inst, token)
    return "Bearer " + st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9")[1]["session"]


def test_the_admin_page_shows_names_to_the_author_only_and_a_click_decides_one(tmp_path):
    # (2026-12-11, the owner: "can we add an admin dashboard to the site where I can skim through and click accept?")
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorinstall1")
    other, other_token = _install(st, "someoneelse01")
    # (admin sessions come from the admin page's own Battle.net sign-in: 2026-12-20, the security review)
    from tests.test_admin import _admin
    (mine, _), (theirs, _) = _admin(st, me, my_token, 21), _admin(st, other, other_token, 22)
    assert st.board_post(other, other_token, json.dumps({"chars": [["0123456789abcdef", "Big Tusk", "us", 30, 120_000, 3.0, 2]]}).encode())[0] == 200
    assert st.admin_names("Bearer " + "x" * 43)[0] == 401
    assert st.admin_names(mine)[0] == 403                     # (no admin yet: no one)
    assert st.add_admin("author") == "authorinstall1"
    assert st.add_admin("xyz") is None and st.add_admin("nosuchinstall") is None
    (mine, _), (theirs, _) = _admin(st, me, my_token, 21), _admin(st, other, other_token, 22, admin=False)
    assert st.admin_names(theirs)[0] == 403                   # (only the marked install's account)
    assert st.admin_names(_session(st, me, my_token))[0] == 403   # (the author's dashboard login isn't an admin one)
    status, got = st.admin_names(mine)
    assert status == 200 and [n["name"] for n in got["pending"]] == ["Big Tusk"] and got["decided"] == []
    assert got["pending"][0]["chars"][0]["level"] == 30
    # deciding: only the author, only a known name, only the three states
    body = json.dumps({"name": "big tusk", "state": "ok"}).encode()
    assert st.admin_review(theirs, body)[0] == 403
    assert st.admin_review(mine, json.dumps({"name": "Nobody", "state": "ok"}).encode())[0] == 404
    assert st.admin_review(mine, json.dumps({"name": "Big Tusk", "state": "shown"}).encode())[0] == 400
    assert st.admin_review(mine, b"not json")[0] == 400
    assert st.admin_review(mine, body)[0] == 200
    status, got = st.admin_names(mine)
    assert got["pending"] == [] and [(n["name"], n["state"]) for n in got["decided"]] == [("Big Tusk", "ok")]
    assert st.admin_review(mine, json.dumps({"name": "Big Tusk", "state": "pending"}).encode())[0] == 200
    assert [n["name"] for n in st.admin_names(mine)[1]["pending"]] == ["Big Tusk"]


def test_the_admin_page_is_called_across_origins(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        req = urllib.request.Request(url + "/v1/admin/names", method="OPTIONS", headers={"Origin": "https://goldfang.gg"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.status == 204 and "Authorization" in r.headers["Access-Control-Allow-Headers"]
        for req in (urllib.request.Request(url + "/v1/admin/names"),
                    urllib.request.Request(url + "/v1/admin/names", data=b"{}", method="POST")):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req, timeout=10)
            assert e.value.code == 401
    finally:
        srv.shutdown()


def test_log_out_everywhere_gives_a_new_token_and_ends_every_session_and_unused_login(tmp_path, monkeypatch):
    """2026-12-19, the security review's L3 (a stolen token never ran out): the companion's Log out everywhere gives the
    install a new token; the old one stops working, and every session and unused login of the account ends. The same
    install, so what it shared stays"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    _, ans = st.login_start(inst, token)
    _, got = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.1")
    _, waiting = st.login_start(inst, token)                           # (asked for, not used yet)
    assert st.rotate(inst, "wrong")[0] == 403
    status, r = st.rotate(inst, token)
    assert status == 200 and r["token"] != token and len(r["token"]) == 32
    assert not st.known(inst, token) and st.known(inst, r["token"])
    assert st.me("Bearer " + got["session"], tmp_path / "pub")[0] == 401
    assert st.login(json.dumps({"code": waiting["code"]}).encode(), ip="10.0.0.1")[0] == 403
    assert st.login_start(inst, token)[0] == 403 and st.login_start(inst, r["token"])[0] == 200
    # the companion's side, against this server: the new token replaces the kept one; a failure keeps the old one
    from wowgold import share as S
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        monkeypatch.setattr(S, "_safe_server", lambda s: s)
        home = tmp_path / "pc"
        S.save_state({"install": inst, "token": r["token"], "last": {}}, home)
        S.rotate_token(home, url)
        kept = S.state(home)["token"]
        assert kept != r["token"] and st.known(inst, kept)
        S.save_state({"install": inst, "token": "0" * 32, "last": {}}, home)
        with pytest.raises(urllib.error.HTTPError):
            S.rotate_token(home, url)
        assert S.state(home)["token"] == "0" * 32 and st.known(inst, kept)
    finally:
        srv.shutdown()
