"""The admin dashboard (2026-12-19, the owner: "With the new logon process, would it make sense to have an admin dashboard
for some of these tasks?"): the regular check on one page for the author's account only, blocking an install (never the
author's own), a log of every change, and Log in with Battle.net back to the admin page. Fictional installs only"""
import gzip
import json
import time

from server import app as A
from server import dash as D
from server.app import Store

from tests.test_accounts import SECRET, FakeBnet, _get, _install, _serve


def _session(st, inst, token):
    """a dashboard session (the companion's My dashboard)"""
    _, ans = st.login_start(inst, token)
    return "Bearer " + st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9")[1]["session"]


def _admin(st, inst, token, bid, now=None, admin=True):
    """an admin session: the install's companion signed in with Battle.net account `bid` once, then the admin page's
    own Battle.net sign-in (as the HTTP test below goes through /v1/bnet/go?dash=admin)"""
    _, b = st.bnet_begin(inst, token, "http://x", b'{"port": 5555}', now=now)
    _, c = st.bnet_back(b["url"].split("s=", 1)[1], bid, now=now)
    assert st.bnet_claim(inst, token, json.dumps({"claim": c["claim"]}).encode(), now=now)[0] == 200
    _, s = st.bnet_dash_start(ip="10.0.0.9", now=now, admin=True)
    kind, ans = st.bnet_back(s["state"], bid, now=now)
    assert kind == "admin"
    status, sess = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9", now=now)
    assert status == 200 and bool(sess.get("admin")) is admin
    return "Bearer " + sess["session"], sess


def _feed(pub, region, at, vars_in=1):
    pub.mkdir(parents=True, exist_ok=True)
    houses = {str(h): {"items": {}, **({"vars": {"2": {"x": 1}}} if h < vars_in else {})} for h in range(3)}
    (pub / f"prices-{region}.json.gz").write_bytes(gzip.compress(json.dumps(
        {"v": 1, "at": at, "region": region, "houses": houses}).encode()))


def test_the_overview_is_for_the_author_only_and_reads_the_regular_check(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    other, other_token = _install(st, "playerpc0002")
    (mine, _), (theirs, _) = _admin(st, me, my_token, 11), _admin(st, other, other_token, 12)
    pub = tmp_path / "pub"
    now = int(time.time())
    _feed(pub, "us", now - 1800, vars_in=2)
    assert st.admin_overview("Bearer " + "x" * 43, pub)[0] == 401
    assert st.admin_overview(mine, pub)[0] == 403                      # (no author marked yet)
    st.add_admin("authorpc")
    assert st.admin_overview(mine, pub)[0] == 401                      # (a login from before it is over)
    (mine, _), (theirs, _) = _admin(st, me, my_token, 11), _admin(st, other, other_token, 12, admin=False)
    assert st.admin_overview(theirs, pub)[0] == 403
    # (2026-12-20, the security review: the author's dashboard session, a phone's for 30 days, isn't an admin one)
    assert st.admin_overview(_session(st, me, my_token), pub)[0] == 403
    assert st.admin_names(_session(st, me, my_token))[0] == 403
    status, d = st.admin_overview(mine, pub)
    assert status == 200
    assert d["installs"]["total"] == 2 and d["installs"]["new_7d"] == 2 and d["installs"]["accounts"] == 2
    assert d["installs"]["bnet"] == 2
    assert d["installs"]["lost_1d"] == 0                               # (what they sent was stored)
    with st.lock:
        st.con.execute("INSERT INTO uploads (install, t, bytes, region) VALUES ('playerpc2', ?, 99, NULL)", (now - 60,))
        st.con.commit()
    assert st.admin_overview(mine, pub)[1]["installs"]["lost_1d"] == 1
    assert {r["id"] for r in d["newest"]} == {"authorpc", "playerpc"}  # (first 8 characters only)
    us, = d["prices"]
    assert us["region"] == "us" and us["houses"] == 3 and us["houses_vars"] == 2 and us["vars"] == 2 and us["at"] == now - 1800
    assert d["reports"] == [] and d["errors"] == [] and d["blocked"] == []
    assert [x["action"] for x in d["log"]] == ["sign-in"]               # (the admin page is this Battle.net account's)
    # a report a player sent shows, as text, its install cut to 8 characters
    with st.lock:
        st.con.execute("INSERT INTO reports (install, id, t, received, kind, version, what, expected, ctx) VALUES "
                       "(?,?,?,?,?,?,?,?,?)", (other, "r1", now, now, "bug", "0.29.106", "<b>arrow</b> spins", "", '["zone 14"]'))
        st.con.commit()
    r, = st.admin_overview(mine, pub)[1]["reports"]
    assert r == {"install": "playerpc", "id": "r1", "t": now, "kind": "Bug", "version": "0.29.106",
                 "what": "<b>arrow</b> spins", "expected": "", "ctx": ["zone 14"]}


def test_blocking_from_the_admin_page_is_logged_and_never_the_authors_own(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    other, other_token = _install(st, "playerpc0002")
    theirs = _session(st, other, other_token)
    st.add_admin("authorpc")
    mine, _ = _admin(st, me, my_token, 11)
    body = lambda **k: json.dumps(k).encode()   # noqa: E731
    assert st.admin_block(theirs, body(id="authorpc", on=True))[0] == 403
    assert st.admin_block(_session(st, me, my_token), body(id="playerpc", on=True))[0] == 403   # (a dashboard session)
    assert st.admin_review(_session(st, me, my_token), body(name="Big Tusk", state="ok"))[0] == 403
    assert st.admin_block(mine, body(id="author", on=True))[0] == 400       # (too short)
    assert st.admin_block(mine, body(id="authorpc", on=True))[0] == 400     # (your own)
    assert st.admin_block(mine, body(id="nobody01", on=True))[0] == 404
    assert st.admin_block(mine, body(id="playerpc", on=True, why="made-up numbers")) == (200, {"ok": True, "done": ["playerpc"], "on": True})
    assert st.me(theirs, tmp_path / "pub")[0] == 401                         # (its sessions ended)
    d = st.admin_overview(mine, tmp_path / "pub")[1]
    assert d["blocked"][0]["id"] == "playerpc" and d["blocked"][0]["why"] == "made-up numbers"
    assert st.admin_block(mine, body(id="playerpc", on=False))[0] == 200
    log = st.admin_overview(mine, tmp_path / "pub")[1]["log"]
    assert [(x["action"], x["detail"]) for x in log if x["action"] != "sign-in"] == [("unblock", "playerpc"), ("block", "playerpc (made-up numbers)")]
    # a name decided is logged too
    st.board_post(me, my_token, json.dumps({"chars": [["0123456789abcdef", "Big Tusk", "us", 30, 120_000, 3.0, 2]]}).encode())
    assert st.admin_review(mine, body(name="Big Tusk", state="ok"))[0] == 200
    assert st.admin_overview(mine, tmp_path / "pub")[1]["log"][0]["detail"] == "Big Tusk: ok"


def test_log_in_with_battlenet_on_the_admin_page_comes_back_to_it(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    st.add_admin("authorpc")
    fake = FakeBnet()
    srv, port = _serve(st, fake)
    try:
        _, b = st.bnet_begin(me, my_token, "http://x", b'{"port": 5555}')
        _, c = st.bnet_back(b["url"].split("s=", 1)[1], 77)             # (the author's companion signed in once)
        assert st.bnet_claim(me, my_token, json.dumps({"claim": c["claim"]}).encode())[0] == 200
        status, h, _ = _get(port, "/v1/bnet/go?dash=admin")
        assert status == 302
        import urllib.parse
        state = urllib.parse.parse_qs(urllib.parse.urlparse(h["Location"]).query)["state"][0]
        status, h, _ = _get(port, f"/v1/bnet/back?code=acct-77&state={state}", h["Set-Cookie"].split(";", 1)[0])
        assert status == 302 and h["Location"].startswith(A.ADMIN_PAGE + "#c=")
        status, sess = st.login(json.dumps({"code": h["Location"].split("#c=", 1)[1]}).encode(), ip="10.0.0.1")
        assert status == 200 and st.admin_overview("Bearer " + sess["session"], tmp_path / "pub")[0] == 200
        # the admin page's sign-ins count with the dashboard's, by address
        for _ in range(D.MAX_STATES_HOUR):
            st.bnet_dash_start(ip="10.9.9.9", now=5_000_000, admin=True)
        assert st.bnet_dash_start(ip="10.9.9.9", now=5_000_000)[0] == 429
    finally:
        srv.shutdown()


def test_the_admin_pages_calls_are_allowed_from_the_site():
    assert "/v1/admin/overview" in A.DASH_PATHS and "/v1/admin/block" in A.DASH_PATHS


def test_an_admin_session_comes_only_from_the_admin_pages_sign_in_and_lasts_hours(tmp_path):
    """2026-12-20, the security review: owner rights rode on every 30-day dashboard session"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    st.add_admin("authorpc")
    t0 = 6_000_000
    mine, sess = _admin(st, me, my_token, 11, now=t0)
    assert sess["expires"] == D.ADMIN_SECS == 4 * 3600
    pub = tmp_path / "pub"
    assert st.admin_overview(mine, pub, now=t0 + D.ADMIN_SECS - 60)[0] == 200
    assert st.admin_overview(mine, pub, now=t0 + D.ADMIN_SECS + 60)[0] == 401        # (then log in again)
    # the dashboard's own Battle.net login (dash=1) is a dashboard session: it opens the dashboard, not the admin page
    _, s = st.bnet_dash_start(ip="10.0.0.9", now=t0)
    kind, ans = st.bnet_back(s["state"], 11, now=t0)
    assert kind == "dash"
    status, d = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9", now=t0)
    assert status == 200 and "admin" not in d and d["expires"] == D.SESSION_DAYS * 86400
    assert st.admin_overview("Bearer " + d["session"], pub, now=t0)[0] == 403
    assert st.me("Bearer " + d["session"], pub, now=t0)[0] == 200


def test_the_admin_page_keeps_its_own_login_apart_from_the_dashboards():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "tools" / "admin.js").read_text(encoding="utf-8")
    assert 'var KEY = "goldfang_admin_session"' in js and '"goldfang_session"' not in js.split("var KEY")[1].split("\n")[0]


def test_an_older_database_gets_the_admin_columns(tmp_path):
    import sqlite3
    p = tmp_path / "old.sqlite"
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE logins (code_hash TEXT PRIMARY KEY, short_hash TEXT, account TEXT NOT NULL, made INTEGER,"
                    " expires INTEGER) WITHOUT ROWID; CREATE TABLE sessions (sid_hash TEXT PRIMARY KEY, account TEXT NOT "
                    "NULL, created INTEGER, expires INTEGER) WITHOUT ROWID;"
                    "INSERT INTO sessions VALUES ('h', 'acct', 1, 9999999999);")
    c.commit()
    c.close()
    st = Store(p, ip_secret=SECRET)
    for t in ("logins", "sessions"):
        assert "admin" in {r[1] for r in st.con.execute(f"PRAGMA table_info({t})")}
    assert st.con.execute("SELECT admin FROM sessions WHERE sid_hash='h'").fetchone()[0] == 0   # (old ones: not admin)


def test_only_the_authors_own_battlenet_account_opens_the_admin_page(tmp_path):
    """2026-12-22, the review: whoever copied the author's companion key could link a Battle.net account of their own to
    it, or move the author's PC into their account, and sign in on the admin page"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    other, other_token = _install(st, "playerpc0002")
    st.add_admin("authorpc")
    pub = tmp_path / "pub"
    # (someone who signed in on the admin page before the author did has no use of it after)
    early, _ = _admin(st, other, other_token, 12)
    mine, _ = _admin(st, me, my_token, 11)
    assert st.admin_overview(mine, pub)[0] == 200 and st.admin_overview(early, pub)[0] == 401

    def signs_in(bid):
        _, s = st.bnet_dash_start(ip="10.0.0.9", admin=True)
        _, ans = st.bnet_back(s["state"], bid)
        status, sess = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9")
        return status, st.admin_overview("Bearer " + sess["session"], pub)[0], sess
    # another Battle.net account linked with the copied key: a dashboard session at most, and the log says so
    _, b = st.bnet_begin(me, my_token, "http://x", b'{"port": 5555}')
    _, c = st.bnet_back(b["url"].split("s=", 1)[1], 66)
    assert st.bnet_claim(me, my_token, json.dumps({"claim": c["claim"]}).encode())[0] == 200
    status, page, sess = signs_in(66)
    assert (status, page) == (200, 403) and "admin" not in sess
    assert [r[0] for r in st.con.execute("SELECT detail FROM admin_log")][1:] == ["refused: another Battle.net account"]
    # the author's PC moved into the other's account: theirs still doesn't open it, not after --admin either;
    # the author's own does again, signed in with on the author's PC
    with st.lock:
        D._join(st.con, me, D.account_of(st.con, other, 1), int(time.time()), "move")
        st.con.commit()
    assert signs_in(12)[1] == 403
    st.add_admin("authorpc")
    assert signs_in(12)[1] == 403
    mine, _ = _admin(st, me, my_token, 11)
    assert st.admin_overview(mine, pub)[0] == 200 and signs_in(12)[1] == 403


def test_marking_the_author_again_shuts_out_whoever_signed_in_first(tmp_path):
    """2026-12-22, the second review: with a copied key, someone could be the first to sign in on the admin page, and
    marking the author again left their admin login alive"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    pub = tmp_path / "pub"
    now = int(time.time())
    st.add_admin("authorpc")
    D._bnet_link(st.con, me, D.bnet_hash(11, st.ip_key), now - 900)       # (the author's, linked first, not signed in there yet)
    st.con.commit()
    thief, _ = _admin(st, me, my_token, 66)
    assert st.admin_overview(thief, pub)[0] == 200                         # (first come: why --admin is run once at the deploy)
    st.add_admin("authorpc")
    assert st.admin_overview(thief, pub)[0] == 401
    _admin(st, me, my_token, 66, admin=False)
    mine, _ = _admin(st, me, my_token, 11)
    assert st.admin_overview(mine, pub)[0] == 200
    # and a copied key's dashboard logins don't push the author's admin login out
    for n in range(D.MAX_SESSIONS + 3):
        D.login_start(st.con, me, now + n * 3600)
        _, a = D.login_start(st.con, me, now + n * 3600, key=st.ip_key)
        st.con.commit()
        assert st.login(json.dumps({"code": a["code"]}).encode(), now=now + n)[0] == 200
    assert st.admin_overview(mine, pub)[0] == 200
    assert st.con.execute("SELECT COUNT(*) FROM sessions WHERE admin=0").fetchone()[0] <= D.MAX_SESSIONS


def test_a_battlenet_account_linked_on_someone_elses_pc_never_opens_the_admin_page(tmp_path):
    """2026-12-22, the re-check: a PC that had joined with a copied key linked its own Battle.net account after the author's
    new key, before the author signed in again: --admin took that one"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    me, my_token = _install(st, "authorpc0001")
    thief, thief_token = _install(st, "otherpc00001")
    now = int(time.time())
    D._join(st.con, thief, D.account_of(st.con, me, now), now, "move")
    st.con.commit()
    theirs, _ = _admin(st, thief, thief_token, 66)                         # (no author marked yet: it opens nothing)
    st.add_admin("authorpc")
    assert st.con.execute("SELECT 1 FROM meta WHERE k=?", (D.ADMIN_BNET_KEY,)).fetchone() is None
    assert st.admin_overview(theirs, tmp_path / "pub")[0] == 401
    _admin(st, thief, thief_token, 66, admin=False)
    mine, _ = _admin(st, me, my_token, 11)
    assert st.admin_overview(mine, tmp_path / "pub")[0] == 200
