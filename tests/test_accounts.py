"""A new PC keeps your stats (2026-12-19, the owner: "I think it's better to just do a login, what if they get a new pc but
want to keep their stats?"): signing in with Battle.net, or a move code from the old PC, brings the new PC's install into
the account it had. The server keeps a keyed hash of the Battle.net account's number, nothing else of it. Fictional
installs and accounts only; Blizzard is a stand-in (FakeBnet)"""
import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
from http.server import ThreadingHTTPServer

import pytest

from server import app as A
from server import dash as D
from server.app import Store

SECRET = "test-only-address-key-not-a-real-one-0123"


class FakeBnet(A.Bnet):
    """Blizzard's sign-in as the server sees it: a code stands for a Battle.net account (code "acct-7" -> id 7)"""

    def __init__(self):
        super().__init__("test-client", "test-secret", "http://127.0.0.1/v1/bnet/back")
        self.codes = []

    def account(self, code):
        self.codes.append(code)
        if not code.startswith("acct-"):
            raise RuntimeError("Blizzard said no")
        n = int(code[5:])
        return n, f"Tester{n}#1{n:03d}"


def _install(st, name):
    status, ans = st.register(name)
    assert status == 200
    return name, ans["token"]


PORT = b'{"port": 5555}'   # (where the companion listens for its browser coming back, on 127.0.0.1)


def _finish(st, state, bid, inst, tok, now=None):
    """Blizzard said yes for a companion's sign-in, the browser took the claim to the companion, which hands it in"""
    kind, ans = st.bnet_back(state, bid, now=now)
    assert kind == "claim" and ans["port"] == 5555
    status, got = st.bnet_claim(inst, tok, json.dumps({"claim": ans["claim"]}).encode(), now=now)
    assert status == 200
    return got


def _account(st, inst):
    return st.con.execute("SELECT account FROM account_installs WHERE install=?", (inst,)).fetchone()[0]


def test_a_battlenet_sign_in_on_a_new_pc_brings_its_stats(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    old, old_tok = _install(st, "oldpc1")
    new, new_tok = _install(st, "newpc1")
    assert st.account(old, "wrong")[0] == 403
    assert st.account(old, old_tok)[1] == {"ok": True, "bnet": False, "pcs": 1, "id": "oldpc1", "joins": [], "links": []}
    # the old PC signs in: its account gets the Battle.net link
    assert st.bnet_begin(old, old_tok, "https://share.example")[0] == 503   # (a companion from before: no port)
    status, ans = st.bnet_begin(old, old_tok, "https://share.example", PORT)
    assert status == 200 and ans["url"].startswith("https://share.example/v1/bnet/go?s=")
    state = ans["url"].split("s=", 1)[1]
    assert st.bnet_state_ok(state)
    assert _finish(st, state, 7, old, old_tok) == {"ok": True, "joined": False}
    assert st.bnet_back(state, 7)[0] == "expired"                      # (a state works once)
    assert st.account(old, old_tok)[1]["bnet"] is True
    # the new PC signs in with the same Battle.net account: it joins the old PC's account
    _, ans = st.bnet_begin(new, new_tok, "https://share.example", PORT)
    assert _finish(st, ans["url"].split("s=", 1)[1], 7, new, new_tok) == {"ok": True, "joined": True}
    assert _account(st, new) == _account(st, old)
    got = st.account(new, new_tok)[1]
    assert len(got.pop("links")) == 1                                  # (the old PC's sign-in linked it just now)
    assert got.pop("moved")["how"] == "bnet"                           # (and it joined just now itself)
    assert got == {"ok": True, "bnet": True, "pcs": 2, "id": "newpc1", "joins": []}   # (not itself)
    j, = st.account(old, old_tok)[1]["joins"]                          # (the old PC is told)
    assert j["id"] == "newpc1" and j["how"] == "bnet" and j["here"] is True
    # the new PC's empty account is gone; only a keyed hash of the Battle.net number is kept
    assert st.con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1
    (h, acct, by), = st.con.execute("SELECT bnet_hash, account, install FROM account_bnet").fetchall()
    assert by == new
    assert h == D.bnet_hash(7, st.ip_key) and len(h) == 64 and acct == _account(st, old)
    assert D.bnet_hash(7, b"another key") != h                          # (keyed: a copy of the database can't be read back)


def test_the_dashboard_logs_in_with_battlenet_once_a_companion_has(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, tok = _install(st, "pc1")
    status, ans = st.bnet_dash_start(ip="10.0.0.1")
    assert status == 200
    assert st.bnet_back(ans["state"], 9) == ("unknown", {})            # (no companion signed in with it yet)
    _, b = st.bnet_begin(inst, tok, "https://x", PORT)
    _finish(st, b["url"].split("s=", 1)[1], 9, inst, tok)
    _, ans = st.bnet_dash_start(ip="10.0.0.1")
    kind, got = st.bnet_back(ans["state"], 9)
    assert kind == "dash"
    status, sess = st.login(json.dumps({"code": got["code"]}).encode(), ip="10.0.0.1")   # (the page's usual swap)
    assert status == 200 and st.me("Bearer " + sess["session"], tmp_path / "pub")[1]["bnet"] is True


def test_sign_ins_are_limited_an_hour_and_run_out(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, tok = _install(st, "pc1")
    for _ in range(D.MAX_STATES_HOUR):
        assert st.bnet_begin(inst, tok, "https://x", PORT, now=1_000_000)[0] == 200
    assert st.bnet_begin(inst, tok, "https://x", PORT, now=1_000_000)[0] == 429
    for _ in range(D.MAX_STATES_HOUR):
        assert st.bnet_dash_start(ip="10.0.0.9", now=1_000_000)[0] == 200
    assert st.bnet_dash_start(ip="10.0.0.9", now=1_000_000)[0] == 429
    assert st.bnet_dash_start(ip="10.0.1.9", now=1_000_000)[0] == 200   # (another address)
    _, ans = st.bnet_begin(inst, tok, "https://x", PORT, now=1_010_000)
    state = ans["url"].split("s=", 1)[1]
    assert st.bnet_back(state, 5, now=1_010_000 + D.STATE_SECS + 1)[0] == "expired"


def test_a_sign_in_link_sent_to_someone_else_cant_join_the_senders_pc_to_their_account(tmp_path):
    """2026-12-19, the security review (high): someone starts a sign-in on their PC and sends you the link. Your browser
    signs in to Battle.net and comes back with a claim, but it takes it to the companion on your PC, not theirs: your
    companion is another install, so the claim is refused, and their PC never joins your account"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    you, you_tok = _install(st, "yourpc1")
    them, them_tok = _install(st, "theirpc1")
    _, ans = st.bnet_begin(you, you_tok, "https://x", PORT)
    _finish(st, ans["url"].split("s=", 1)[1], 7, you, you_tok)          # (you signed in with Battle.net before)
    _, ans = st.bnet_begin(them, them_tok, "https://x", PORT)           # (theirs, the link they send you)
    kind, got = st.bnet_back(ans["url"].split("s=", 1)[1], 7)           # (your browser, your Battle.net)
    assert kind == "claim"
    status, err = st.bnet_claim(you, you_tok, json.dumps({"claim": got["claim"]}).encode())   # (your companion has it)
    assert status == 403 and "another PC" in err["error"]
    assert st.account(you, you_tok)[1]["pcs"] == 1 and st.account(them, them_tok)[1]["pcs"] == 1
    assert st.bnet_claim(them, them_tok, json.dumps({"claim": got["claim"]}).encode())[0] == 404   # (used up)
    assert st.account(them, them_tok)[1]["bnet"] is False
    # a claim runs out, and only the install's own token hands one in
    _, ans = st.bnet_begin(you, you_tok, "https://x", PORT, now=2_000_000)
    _, got = st.bnet_back(ans["url"].split("s=", 1)[1], 7, now=2_000_000)
    assert st.bnet_claim(you, "wrong", json.dumps({"claim": got["claim"]}).encode(), now=2_000_000)[0] == 403
    assert st.bnet_claim(you, you_tok, json.dumps({"claim": got["claim"]}).encode(),
                         now=2_000_000 + D.CLAIM_SECS + 1)[0] == 404


def test_a_move_code_brings_a_new_pc_in_once(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    old, old_tok = _install(st, "oldpc2")
    new, new_tok = _install(st, "newpc2")
    assert st.move_start(old, "wrong")[0] == 403
    status, m = st.move_start(old, old_tok)
    assert status == 200 and len(m["code"]) == 9 and m["code"][4] == "-" and m["expires"] == D.MOVE_SECS
    typed = m["code"].replace("-", " ").lower()                        # (typed as people do)
    assert st.move_join(new, new_tok, json.dumps({"code": typed}).encode(), ip="10.0.0.2") == (200, {"ok": True, "joined": True})
    assert _account(st, new) == _account(st, old)
    assert st.move_join(new, new_tok, json.dumps({"code": typed}).encode(), ip="10.0.0.2")[0] == 403   # (once)
    # from the dashboard's session too, only while it's fresh (2026-12-20, the security review: a stolen session made
    # codes that joined the thief's PC for good)
    _, lg = st.login_start(old, old_tok, now=1_000_000)
    _, sess = st.login(json.dumps({"code": lg["code"]}).encode(), ip="10.0.0.3", now=1_000_000)
    assert st.move_start(auth="Bearer " + sess["session"], now=1_000_000 + D.MOVE_FRESH_SECS - 5)[0] == 200
    status, ans = st.move_start(auth="Bearer " + sess["session"], now=1_000_000 + D.MOVE_FRESH_SECS + 5)
    assert status == 403 and ans["fresh"] is False and "companion" in ans["error"]
    assert st.move_start(auth="Bearer " + "x" * 40)[0] == 401
    # an old code is refused; wrong ones are counted and then refused outright
    third, third_tok = _install(st, "thirdpc")
    _, m2 = st.move_start(old, old_tok, now=2_000_000)
    assert st.move_join(third, third_tok, json.dumps({"code": m2["code"]}).encode(), ip="10.0.0.4",
                        now=2_000_000 + D.MOVE_SECS + 1)[0] == 403
    for _ in range(D.MAX_FAILS_HOUR):
        st.move_join(third, third_tok, b'{"code":"AAAA-AAAA"}', ip="10.0.0.5", now=2_100_000)
    assert st.move_join(third, third_tok, b'{"code":"AAAA-AAAA"}', ip="10.0.0.5", now=2_100_000)[0] == 429
    # move codes an hour are limited
    for _ in range(D.MAX_MOVES_HOUR):
        st.move_start(new, new_tok, now=3_000_000)
    assert st.move_start(new, new_tok, now=3_000_000)[0] == 429


def _serve(st, bnet):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, st_pub(st), bnet=bnet))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def st_pub(st):
    from pathlib import Path
    return Path(st.path).parent / "pub"


def _get(port, path, cookie=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path, headers={"Cookie": cookie} if cookie else {})
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read().decode("utf-8", "replace")


def test_the_browser_that_starts_a_sign_in_is_the_one_it_comes_back_to(tmp_path, monkeypatch):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    fake = FakeBnet()
    srv, port = _serve(st, fake)
    base = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("GF_PUBLIC_BASE", base)
    from wowgold import share as S
    try:
        home = tmp_path / "pc"
        catcher = S.BnetCatcher(home, base, secs=60).start()          # (the companion listens on 127.0.0.1)
        url = S.bnet_sign_in(home, base, port=catcher.port)           # (the companion asks; its browser opens this)
        assert url.startswith(base + "/v1/bnet/go?s=")
        status, h, _ = _get(port, url[len(base):])
        assert status == 302 and h["Location"].startswith(A.BNET_AUTHORIZE + "?")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(h["Location"]).query)
        assert q["scope"] == ["openid"] and q["response_type"] == ["code"] and q["client_id"] == ["test-client"]
        state = q["state"][0]
        cookie = h["Set-Cookie"].split(";", 1)[0]
        assert "HttpOnly" in h["Set-Cookie"] and "SameSite=Lax" in h["Set-Cookie"]
        # a browser with no cookie can't finish it; Blizzard isn't even asked
        status, _, body = _get(port, f"/v1/bnet/back?code=acct-3&state={state}")
        assert status == 400 and "start in this browser" in body and not fake.codes
        # a made-up state with its own cookie (a script): refused before Blizzard is asked (the review's M)
        status, _, body = _get(port, "/v1/bnet/back?code=acct-3&state=" + "y" * 32, "gf_bnet=" + "y" * 32)
        assert status == 400 and not fake.codes
        # the browser that went: on to the companion on 127.0.0.1, which hands the claim in
        status, h, body = _get(port, f"/v1/bnet/back?code=acct-3&state={state}", cookie)
        assert status == 302 and "Max-Age=0" in h["Set-Cookie"]
        loc = urllib.parse.urlparse(h["Location"])
        assert (loc.scheme, loc.hostname, loc.port, loc.path) == ("http", "127.0.0.1", catcher.port, "/goldfang-bnet")
        status, h, body = _get(catcher.port, h["Location"].split(str(catcher.port), 1)[1])
        assert status == 200 and "Signed in" in body and h["Content-Security-Policy"].startswith("default-src 'none'")
        assert catcher.result == {"ok": True, "joined": False}
        got = S.account_status(home, base)
        assert got["bnet"] is True and got["pcs"] == 1 and len(got["id"]) == 8
        # cancelled at Blizzard: nothing changes
        status, _, body = _get(port, f"/v1/bnet/back?error=access_denied&state={state}", cookie)
        assert status == 200 and "cancelled" in body
        # the dashboard's: logged in on the page with a one-time code, never the session in the address
        status, h, _ = _get(port, "/v1/bnet/go?dash=1")
        st2 = urllib.parse.parse_qs(urllib.parse.urlparse(h["Location"]).query)["state"][0]
        status, h, _ = _get(port, f"/v1/bnet/back?code=acct-3&state={st2}", h["Set-Cookie"].split(";", 1)[0])
        assert status == 302 and h["Location"].startswith("https://goldfang.gg/me.html#c=")
        code = h["Location"].split("#c=", 1)[1]
        assert st.login(json.dumps({"code": code}).encode(), ip="10.0.0.1")[0] == 200
        # a sign-in link that ran out, or made up
        status, _, body = _get(port, "/v1/bnet/go?s=" + "x" * 32)
        assert status == 400 and "run out" in body
    finally:
        srv.shutdown()


def test_the_companion_makes_and_types_move_codes(tmp_path, monkeypatch):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    srv, port = _serve(st, None)
    base = f"http://127.0.0.1:{port}"
    from wowgold import share as S
    try:
        old, new = tmp_path / "old", tmp_path / "new"
        m = S.move_code(old, base)
        assert len(m["code"]) == 9 and m["minutes"] == 30
        assert S.move_here(m["code"].lower().replace("-", " "), new, base) == {"joined": True}
        assert S.account_status(new, base)["pcs"] == 2
        with pytest.raises(urllib.error.HTTPError) as e:
            S.move_here(m["code"], new, base)
        assert e.value.code == 403
        # no Battle.net on this server: said plainly
        with pytest.raises(urllib.error.HTTPError) as e:
            S.bnet_sign_in(old, base)
        assert e.value.code == 503
        status, _, body = _get(port, "/v1/bnet/go?dash=1")
        assert status == 503 and "set up on Goldfang" in body
    finally:
        srv.shutdown()


def test_the_server_reads_blizzards_client_from_its_environment():
    assert A.bnet_from_env({}) is None
    b = A.bnet_from_env({"BLIZZARD_CLIENT_ID": "id1", "BLIZZARD_CLIENT_SECRET": "s1"})
    assert b.redirect == "https://share.goldfang.gg/v1/bnet/back"
    u = urllib.parse.urlparse(b.authorize_url("st" * 12))
    assert (u.scheme, u.hostname, u.path) == ("https", "oauth.battle.net", "/authorize")
    assert A.BNET_TOKEN == "https://oauth.battle.net/token" and A.BNET_USERINFO == "https://oauth.battle.net/userinfo"


def test_the_companions_window_says_what_happened_in_whole_sentences(tmp_path, monkeypatch):
    """the window's Your account lines (Settings): each answer a sentence that says what to do next"""
    import urllib.error
    from wowgold import companion as C
    from wowgold import share as S
    api = C.Api.__new__(C.Api)
    api._window, api._root = None, tmp_path

    def http(code):
        def f(*a, **k):
            raise urllib.error.HTTPError("u", code, "x", {}, None)
        return f
    monkeypatch.setattr(S, "bnet_sign_in", http(503))
    assert "isn't ready" in api.sign_in_bnet()["msg"] and "move code" in api.sign_in_bnet()["msg"]
    monkeypatch.setattr(S, "move_here", http(403))
    assert "isn't right" in api.move_here("ABCD-EFGH")["msg"]
    monkeypatch.setattr(S, "move_here", http(429))
    assert "an hour" in api.move_here("ABCD-EFGH")["msg"]
    monkeypatch.setattr(S, "move_here", lambda code, root: {"joined": True})
    assert api.move_here("ABCD-EFGH")["ok"] is True
    monkeypatch.setattr(S, "move_code", lambda root: {"code": "ABCD-EFGH", "minutes": 30})
    r = api.move_code()
    assert r["code"] == "ABCD-EFGH" and "30 minutes" in r["msg"] and r["msg"].endswith(".")
    monkeypatch.setattr(S, "account_status", http(500))
    assert api.account_status() == {"ok": False}
    for name in ("account_status", "sign_in_bnet", "move_code", "move_here"):
        assert C.bridge_allowed(api, name), name


def test_a_pc_sold_or_lost_is_removed_from_the_account_and_other_browsers_are_logged_out(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    old, old_tok = _install(st, "oldpc0000001")
    new, new_tok = _install(st, "newpc0000002")
    _, m = st.move_start(old, old_tok)
    st.move_join(new, new_tok, json.dumps({"code": m["code"]}).encode(), ip="10.0.0.2")
    sess = []
    for inst, tok in ((old, old_tok), (new, new_tok)):
        _, lg = st.login_start(inst, tok)
        sess.append("Bearer " + st.login(json.dumps({"code": lg["code"]}).encode(), ip="10.0.0.3")[1]["session"])
    mine, other_browser = sess
    pcs = st.me(mine, tmp_path / "pub")[1]["pcs"]
    assert sorted(p["id"] for p in pcs) == ["newpc000", "oldpc000"]
    body = lambda pc: json.dumps({"pc": pc}).encode()   # noqa: E731
    assert st.remove_pc("Bearer " + "x" * 43, body("newpc000"))[0] == 401
    assert st.remove_pc(mine, body("newp"))[0] == 400
    assert st.remove_pc(mine, body("nobody00"))[0] == 404
    assert st.remove_pc(mine, body("newpc000")) == (200, {"ok": True, "removed": "newpc000", "pcs": 1})
    assert _account(st, new) != _account(st, old)                      # (it has an account of its own now)
    assert st.me(mine, tmp_path / "pub")[0] == 200                     # (the browser that removed it stays logged in)
    assert st.me(other_browser, tmp_path / "pub")[0] == 401            # (every other one is logged out)
    assert [p["id"] for p in st.me(mine, tmp_path / "pub")[1]["pcs"]] == ["oldpc000"]
    assert st.remove_pc(mine, body("oldpc000"))[0] == 400              # (never the last PC)
    assert st.account(new, new_tok)[1]["pcs"] == 1                     # (the removed PC still works, on its own)


def test_a_pc_that_joins_is_shown_on_the_dashboard_and_in_the_other_companions(tmp_path):
    """2026-12-20, the security review: a PC brought in with a move code or Battle.net was silent"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    old, old_tok = _install(st, "oldpc5")
    new, new_tok = _install(st, "newpc5")
    _, m = st.move_start(old, old_tok, now=4_000_000)
    assert st.move_join(new, new_tok, json.dumps({"code": m["code"]}).encode(), ip="10.0.0.2", now=4_000_100)[0] == 200
    j, = st.account(old, old_tok, now=4_000_200)[1]["joins"]
    assert j == {"id": "newpc5", "t": 4_000_100, "how": "move", "here": True}
    assert st.account(new, new_tok, now=4_000_200)[1]["joins"] == []    # (the PC that joined isn't told about itself)
    _, lg = st.login_start(old, old_tok, now=4_000_300)
    _, sess = st.login(json.dumps({"code": lg["code"]}).encode(), ip="10.0.0.3", now=4_000_300)
    status, d = st.me("Bearer " + sess["session"], st_pub(st), now=4_000_400)
    assert status == 200 and d["joins"] == [{"id": "newpc5", "t": 4_000_100, "how": "move", "here": True}]
    # removed, it's no longer in the companion's list; and after JOINS_DAYS nobody is told
    assert st.remove_pc("Bearer " + sess["session"], b'{"pc": "newpc5"}', now=4_000_500)[0] == 200
    assert st.account(old, old_tok, now=4_000_600)[1]["joins"] == []
    assert st.me("Bearer " + sess["session"], st_pub(st), now=4_000_600)[1]["joins"][0]["here"] is False
    later = 4_000_100 + D.JOINS_DAYS * 86400 + 1
    _, m = st.move_start(old, old_tok, now=later)
    third, third_tok = _install(st, "thirdpc5")
    st.move_join(third, third_tok, json.dumps({"code": m["code"]}).encode(), ip="10.0.0.2", now=later)
    assert [x["id"] for x in st.account(old, old_tok, now=later + 1)[1]["joins"]] == ["thirdpc5"]


def test_the_companion_shows_a_pc_that_joined_once_on_its_home_screen(tmp_path, monkeypatch):
    from wowgold import companion as C, share as S
    api = C.Api.__new__(C.Api)
    api._root, api._window = tmp_path, None
    got = {"bnet": False, "pcs": 2, "id": "oldpc6", "joins": [{"id": "newpc6", "t": 5_000_000, "how": "move"}]}
    monkeypatch.setattr(S, "account_status", lambda root=None: dict(got))
    a = api.account_status()
    assert a["ok"] and a["new_join"] is True
    assert api.seen_join(5_000_000) == {"ok": True}
    assert api.account_status()["new_join"] is False                   # (Got it: not shown again for that join)
    got["joins"] = [{"id": "third66", "t": 5_000_900, "how": "bnet"}] + got["joins"]
    assert api.account_status()["new_join"] is True                    # (a later one is)
    # (and a Battle.net account linked to yours, 2026-12-22: whoever has it can open your dashboard)
    assert api.account_status()["new_link"] is False
    got["links"] = [{"t": 5_001_000}]
    assert api.account_status()["new_link"] is True
    assert api.seen_link(5_001_000) == {"ok": True} and api.account_status()["new_link"] is False
    for ended in (True, False):
        monkeypatch.setattr(S, "rotate_token", lambda root=None, ended=ended: ended)
        assert ("Battle.net was unlinked" in api.new_key()["msg"]) is ended
    # (and this PC itself moved into another account, 2026-12-22; a code typed here isn't news)
    assert api.account_status()["new_move"] is False
    got["moved"] = {"t": 5_002_000, "how": "move"}
    assert api.account_status()["new_move"] is True
    assert api.seen_move(5_002_000) == {"ok": True} and api.account_status()["new_move"] is False
    got["moved"] = {"t": 5_003_000, "how": "move"}
    monkeypatch.setattr(S, "move_here", lambda code, root=None: {"joined": True})
    assert api.move_here("ABCD-EFGH")["ok"] and api.account_status()["new_move"] is False
    html = (C.Path(C.__file__).parent / "ui" / "app.html").read_text(encoding="utf-8")
    assert 'id="movecard"' in html and "seen_move(moveT)" in html and "moveWords(a)" in html
    assert 'id="joincard"' in html and 'id="joinline"' in html and "seen_join(joinT)" in html


def test_the_companion_reads_only_plain_join_rows(monkeypatch, tmp_path):
    from wowgold import share as S
    monkeypatch.setattr(S, "_account_call", lambda *a, **k: {"bnet": True, "pcs": 3, "id": "abc123", "joins": [
        {"id": "good1234", "t": 7, "how": "move"}, {"id": "<b>bad</b>", "t": 8, "how": "move"},
        {"id": "good5678", "t": "9", "how": "x"}, {"id": "good9999", "t": 10, "how": "evil"}]})
    a = S.account_status(tmp_path)
    assert a["joins"] == [{"id": "good1234", "t": 7, "how": "move"}, {"id": "good9999", "t": 10, "how": ""}]


def test_a_new_key_ends_what_a_copied_key_left_behind(tmp_path):
    """2026-12-22, the review: whoever held a copied key could link their own Battle.net account or make a move code,
    and both still opened the account after Get a new key"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, tok = _install(st, "tarnpc1")
    thief, thief_tok = _install(st, "otherpc1")

    def sign_in(bid, token, now=None):
        state = st.bnet_begin(inst, token, "http://x", PORT, now=now)[1]["url"].split("s=")[1]
        return _finish(st, state, bid, inst, token, now=now)
    sign_in(1, tok, now=6_000_000)
    sign_in(666, tok, now=6_000_100)
    # a link is told, newest first, in the companion and on the dashboard, for JOINS_DAYS
    assert st.account(inst, tok, now=6_000_200)[1]["links"] == [{"t": 6_000_100}, {"t": 6_000_000}]
    code = st.login_start(inst, tok, now=6_000_200)[1]["code"]
    sess = st.login(json.dumps({"code": code}).encode(), now=6_000_200)[1]["session"]
    assert len(st.me("Bearer " + sess, st_pub(st), now=6_000_200)[1]["links"]) == 2
    assert st.account(inst, tok, now=6_000_200 + D.JOINS_DAYS * 86400)[1]["links"] == []
    move = st.move_start(inst, tok, now=6_000_300)[1]["code"]
    under_way = st.bnet_begin(inst, tok, "http://x", PORT, now=6_000_300)[1]["url"].split("s=")[1]

    status, ans = st.rotate(inst, tok)
    assert status == 200 and ans["bnet"] is True
    assert st.move_join(thief, thief_tok, json.dumps({"code": move}).encode(), now=6_000_400)[0] == 403
    back = st.bnet_dash_start(ip="203.0.113.9", now=6_000_400)[1]["state"]
    assert st.bnet_back(back, 666, now=6_000_400)[0] == "unknown"
    assert st.bnet_back(under_way, 666, now=6_000_400)[0] == "expired"
    # the PC with the new key isn't locked out: same account, and signing in again links it as before
    now_acct = st.account(inst, ans["token"], now=6_000_400)[1]
    assert now_acct["bnet"] is False and now_acct["links"] == [] and now_acct["pcs"] == 1
    assert sign_in(1, ans["token"], now=6_000_500) == {"ok": True, "joined": False}
    assert st.account(inst, ans["token"], now=6_000_600)[1]["bnet"] is True
    assert st.rotate(thief, thief_tok)[1]["bnet"] is False               # (nothing linked: says so)


def test_a_pc_moved_with_a_copied_key_is_told_and_can_leave(tmp_path, monkeypatch):
    """2026-12-22, the review: whoever copied a PC's key could move it into their own account, and only their companion
    was told"""
    from wowgold import share as S
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    mine, tok = _install(st, "tarnpc3")
    thief, thief_tok = _install(st, "otherpc3")
    assert "moved" not in st.account(mine, tok, now=6_000_000)[1]
    code = st.move_start(thief, thief_tok, now=6_000_000)[1]["code"]
    assert st.move_join(mine, tok, json.dumps({"code": code}).encode(), now=6_000_100)[1]["joined"]
    tok = st.rotate(mine, tok)[1]["token"]
    got = st.account(mine, tok, now=6_000_200)[1]
    assert got["moved"] == {"t": 6_000_100, "how": "move"} and got["joins"] == []
    assert "moved" not in st.account(thief, thief_tok, now=6_000_200)[1]
    assert "moved" not in st.account(mine, tok, now=6_000_101 + D.JOINS_DAYS * 86400)[1]
    # the companion reads it, plain values only, and does without from a server from before
    for sent, want in ((got["moved"], got["moved"]), ({"t": 7, "how": "<b>"}, {"t": 7, "how": ""}), ({"t": "7"}, None), (None, None)):
        monkeypatch.setattr(S, "_account_call", lambda *a, sent=sent, **k: {"pcs": 2, "id": "tarnpc3", "moved": sent})
        assert S.account_status(tmp_path)["moved"] == want
    # and removed on the dashboard, as the companion says, this PC is out of that account
    lg = st.login_start(mine, tok, now=6_000_300)[1]
    sess = st.login(json.dumps({"code": lg["code"]}).encode(), now=6_000_300)[1]["session"]
    assert st.remove_pc("Bearer " + sess, b'{"pc": "tarnpc3"}', now=6_000_300)[0] == 200
    got = st.account(mine, tok, now=6_000_400)[1]
    assert got["pcs"] == 1 and got["moved"] == {"t": 6_000_300, "how": "out"}   # (told, also when whoever moved it took it out)


def test_a_moved_pc_takes_no_battlenet_link_into_the_other_account(tmp_path):
    """2026-12-22, the second review: it stayed with whoever moved the PC, and the player's next sign-in went to them"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    mine, tok = _install(st, "tarnpc4")
    thief, thief_tok = _install(st, "otherpc4")
    with st._writing() as c:
        c.execute("INSERT INTO account_bnet (bnet_hash, account, linked) VALUES ('h', ?, 5)", (D.account_of(c, mine, 5),))
    code = st.move_start(thief, thief_tok, now=6_000_000)[1]["code"]
    st.move_join(mine, tok, json.dumps({"code": code}).encode(), now=6_000_100)
    assert st.con.execute("SELECT COUNT(*) FROM account_bnet").fetchone()[0] == 0


@pytest.mark.real_ids
def test_a_new_installs_id_is_a_companions_and_no_look_alike(tmp_path):
    """2026-12-22, the second review: a PC that chose its id (short, in capitals, or alike another in the 8 characters shown)
    joined an account with a copied key and could be neither removed nor blocked"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    good = "0123456789abcdef01234567"
    assert st.register(good)[0] == 200
    for bad in ("abc", "ABCDEF0123456789ABCDEF01", "0123456789abcdef0123456g", "f" * 23, "f" * 25, "01234567ffffffffffffffff"):
        assert st.register(bad)[0] == (409 if bad.startswith("01234567f") else 400), bad   # (409: the companion takes another)
        assert st.accept(bad, "", b"{}")[0] == 400, bad
    assert st.con.execute("SELECT COUNT(*) FROM installs").fetchone()[0] == 1
    # the ids companions make are of that kind
    from wowgold import share
    assert A.INSTALL_RE.fullmatch(share.state(tmp_path)["install"])


def test_a_removed_pc_takes_the_battlenet_account_it_linked_with_it(tmp_path):
    """2026-12-22, the second review: whoever joined with a copied key linked a Battle.net account of their own; removed, they
    logged in with it and came back. The other way round, a PC moved into someone's account left its player's link there"""
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    now = int(time.time())
    mine, theirs, old = _install(st, "tarnpc000001")[0], _install(st, "otherpc00001")[0], _install(st, "oldlaptop001")[0]
    link = lambda inst, bid, t: D._bnet_link(st.con, inst, D.bnet_hash(bid, st.ip_key), t)   # noqa: E731
    acct = D.account_of(st.con, mine, now)
    link(mine, 7, now)
    for pc in (theirs, old):
        D._join(st.con, pc, acct, now, "move")
    link(theirs, 66, now)
    link(old, 8, now - 31 * 86400)                                       # (linked a month ago: every PC was told then)
    assert D.remove_pc(st.con, acct, theirs[:8], now)[0] == 200
    assert D.bnet_dashboard(st.con, 66, now, key=st.ip_key) is None
    assert D.remove_pc(st.con, acct, old[:8], now)[0] == 200
    left = {h for (h,) in st.con.execute("SELECT bnet_hash FROM account_bnet WHERE account=?", (acct,))}
    assert left == {D.bnet_hash(7, st.ip_key), D.bnet_hash(8, st.ip_key)}
    # a new PC that signed in with the same Battle.net account keeps it when the old one is removed
    D._join(st.con, theirs, acct, now, "move")
    link(theirs, 7, now)
    assert D.remove_pc(st.con, acct, mine[:8], now)[0] == 200
    assert D.bnet_dashboard(st.con, 7, now, key=st.ip_key)
