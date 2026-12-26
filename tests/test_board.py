"""How you compare and the opt-in leaderboards (2026-11-30, the owner: "make sure we're not counting any gold that's
earn't through trades or random mail"; "I want to avoid goldbuyers leading the board"): the server's name rules, review,
caps, established installs only, CORS, the compare percentiles; the companion's week (gold earned out in the world
only), board rows from GoldfangDB, the character ids, "off" sent once, where you are in the spread; the site's page."""
import gzip
import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from server import app as A
from server.app import Store
from wowgold import db as D
from wowgold import share

NOW = int(time.time())


def _age(st, days=2):
    """every install made a while ago, with an upload on that day (established: a day old, MIN_UPLOAD_DAYS days)"""
    st.con.execute("UPDATE installs SET first = first - ?", (days * 86400,))
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, NULL FROM installs")
    st.con.commit()
    st._board_cache.clear()


def _reg(st, install):
    return st.register(install)[1]["token"]


def _post(st, install, token, chars=(), off=(), now=None):
    return st.board_post(install, token, json.dumps({"chars": list(chars), "off": list(off)}).encode(), now=now)


def _row(cid, name="Big Tusk", level=40, earned=200_000, hours=4.0, streak=3, region="us"):
    return [cid, name, region, level, earned, hours, streak]


CID = "0123456789abcdef"


# ------------------------------------------------------------------ names
GOOD = ["Vzi", "Big Tusk", "Ore Hunter 2", "Goldfang Fan", "Grassy Knoll", "Scrapper", "Torpedo", "Therapist Joe"]
BAD = {"ab": "3 to 16", " x": "3 to 16", "a  b": "two spaces", "1abc": "3 to 16", "Way Too Long A Name": "3 to 16",
       "www shop": "link", "Discord Me": "link", "ttv streamer": "link", "YouTubeGuy": "link", "Shop dot com": "link",
       "Shop com": "link", "Shop gg": "link", "Name 12345": "digits", "Call 12 34": "digits",
       "Buy Gold": "advert", "G0ld Fast": "advert", "cheapgld": "advert", "Gold Delivery": "advert",
       "Fuckface": "not allowed", "Sh1thead": "not allowed", "Big Dick": "not allowed", "ok.name": "3 to 16"}


def test_name_rules_take_ordinary_names_and_refuse_adverts_links_and_slurs():
    for n in GOOD:
        assert A.name_problem(n) == "", n
    for n, why in BAD.items():
        assert why in A.name_problem(n), n
    assert A.name_problem(None) and A.name_problem(12)


def test_the_companion_checks_names_as_the_server_does():
    for n in GOOD + list(BAD) + ["Trim Me ", "Mix3d Case", "ASS hat", "grape", "Scunthorpe"]:
        assert bool(share.board_name_problem(n)) == bool(A.name_problem(n)), n
    assert share._SLURS == A.SLURS and share._WORD_SLURS == A.WORD_SLURS and share._LINK_WORDS == A.LINK_WORDS


# ------------------------------------------------------------------ the board: posting, review, display
def test_a_post_needs_a_registered_install_and_a_good_body(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    assert _post(st, "nobody1", "x", [_row(CID)])[0] == 403
    tok = _reg(st, "inst1")
    assert _post(st, "inst1", tok, [_row(CID)])[0] == 200
    s, ans = _post(st, "inst1", tok, [_row(CID, name="Buy Gold Fast")])
    assert s == 400 and "advert" in ans["error"]
    assert _post(st, "inst1", tok, [_row(f"{k:016x}") for k in range(21)])[0] == 400       # (20 characters at most)
    assert _post(st, "inst1", tok, [_row("NOTHEX")])[0] == 400
    assert _post(st, "inst1", tok, [_row(CID, level=61)])[0] == 400
    assert _post(st, "inst1", tok, [_row(CID, region="xx")])[0] == 400
    assert st.board_post("inst1", tok, b"{" * 40_000)[0] == 413
    assert st.board_post("inst1", tok, b"[[[[")[0] == 400
    # (each post is in the upload log, as a board post: it doesn't use up the share uploads' daily allowance)
    assert st.con.execute("SELECT COUNT(*) FROM uploads WHERE install='inst1' AND kind='board'").fetchone()[0] == 1


def test_names_show_only_once_approved_and_only_established_installs_appear(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = _reg(st, "inst1")
    s, ans = _post(st, "inst1", tok, [_row(CID, name="Big Tusk")])
    assert s == 200 and ans["names"] == {"Big Tusk": "pending"}
    assert st.boards("us")["boards"]["earned"]["all"] == []                  # (a new install: not on the boards)
    _age(st)
    assert st.boards("us")["boards"]["earned"]["all"] == [{"name": "A player", "level": 40, "value": 200_000}]
    st.review_names(["big tusk"], "ok")                                       # (any case)
    b = st.boards("us")
    assert b["boards"]["earned"]["all"][0]["name"] == "Big Tusk" and b["boards"]["earned"]["30-49"][0]["value"] == 200_000
    assert b["boards"]["gph"]["all"][0]["value"] == 50_000 and b["boards"]["streak"]["all"][0]["value"] == 3
    assert b["boards"]["earned"]["1-29"] == [] and st.boards("eu")["boards"]["earned"]["all"] == []
    st.review_names(["Big Tusk"], "rejected")
    assert st.boards("us")["boards"]["earned"]["all"][0]["name"] == "A player"
    text = json.dumps(st.boards("us"))
    assert "inst1" not in text and CID not in text and '"region"' not in text


def test_a_name_is_its_first_installs_and_new_names_and_places_are_capped(tmp_path):
    # (2026-11-30, the second security pass: "VZI" from another install showed as the approved "Vzi"; one install's 50
    # rows could fill a board; 20 new names a post could flood the review list)
    st = Store(tmp_path / "s.sqlite")
    t1, t2 = _reg(st, "inst1"), _reg(st, "inst2")
    assert _post(st, "inst1", t1, [_row(CID, name="Vzi", earned=100_000)])[1]["names"] == {"Vzi": "pending"}
    st.review_names(["Vzi"], "ok")
    s, ans = _post(st, "inst2", t2, [_row("fedcba9876543210", name="VZI", earned=900_000)])
    assert s == 200 and ans["names"] == {"VZI": "taken"}
    _age(st)
    top = st.boards("us")["boards"]["earned"]["all"]
    assert top[0] == {"name": "A player", "level": 40, "value": 900_000} and top[1]["name"] == "Vzi"
    # new names: MAX_NEW_NAMES_A_DAY a day, the rest "A player" with the reason
    rows = [_row(f"{i:016x}", name=f"Name Number {chr(65 + i)}") for i in range(7)]
    names = _post(st, "inst2", t2, rows)[1]["names"]
    assert list(names.values()).count("pending") == A.MAX_NEW_NAMES_A_DAY
    assert list(names.values()).count("too many new names today") == 7 - A.MAX_NEW_NAMES_A_DAY
    # places: BOARD_PER_INSTALL a board for one install
    st._board_cache.clear()
    top = st.boards("us")["boards"]["earned"]["all"]
    assert sum(1 for r in top if r["value"] != 100_000) == A.BOARD_PER_INSTALL
    # a name approved ahead is the first install's to use it
    st.review_names(["Grassy Knoll"], "ok")
    assert _post(st, "inst1", t1, [_row("1111111111111111", name="Grassy Knoll")])[1]["names"] == {"Grassy Knoll": "ok"}
    assert _post(st, "inst2", t2, [_row("2222222222222222", name="grassy knoll")])[1]["names"] == {"grassy knoll": "taken"}


def test_caps_leave_rows_out_and_list_them_and_gph_needs_3_hours(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = _reg(st, "inst1")
    rows = [_row("a" * 16, name="Low Greedy", level=20, earned=50 * 10000 * 2, hours=2.0),     # 50g/h at 20: over 15
            _row("b" * 16, name="Long Week", level=55, earned=10_000, hours=200.0),            # more hours than a week
            _row("c" * 16, name="Short Run", level=55, earned=50 * 10000, hours=2.0),          # fine, under 3 hours
            _row("d" * 16, name="Big Streak", level=30, earned=0, hours=0, streak=400)]        # older than the bounty
    assert _post(st, "inst1", tok, rows)[0] == 200
    _age(st)
    st.review_names(["Low Greedy", "Long Week", "Short Run", "Big Streak"], "ok")
    b = st.boards("us")["boards"]
    assert [r["name"] for r in b["earned"]["all"]] == ["Short Run"]
    assert b["gph"]["all"] == [] and [r["name"] for r in b["streak"]["all"]] == ["Short Run"]
    flagged = {r[0] for r in st.con.execute("SELECT name FROM board WHERE flagged = 1")}
    assert flagged == {"Low Greedy", "Long Week", "Big Streak"}
    assert {r["name"] for r in st.suspicious_rows()} == flagged


def test_off_removes_a_character_and_old_rows_drop_out(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = _reg(st, "inst1")
    _post(st, "inst1", tok, [_row(CID), _row("f" * 16, name="Other One")])
    _age(st)
    assert len(st.boards("us")["boards"]["earned"]["all"]) == 2
    assert _post(st, "inst1", tok, off=[CID])[0] == 200
    assert [r["name"] for r in st.boards("us")["boards"]["earned"]["all"]] == ["A player"]
    assert st.con.execute("SELECT COUNT(*) FROM board WHERE cid=?", (CID,)).fetchone()[0] == 0
    assert st.boards("us", NOW + 9 * 86400)["boards"]["earned"]["all"] == []    # (not updated in 8 days)
    A.prune(st.con, NOW + 31 * 86400)
    assert st.con.execute("SELECT COUNT(*) FROM board").fetchone()[0] == 0


def test_the_names_cli_lists_pending_and_suspicious_and_reviews(tmp_path, capsys):
    db = tmp_path / "s.sqlite"
    st = Store(db)
    tok = _reg(st, "inst1")
    _post(st, "inst1", tok, [_row(CID, name="Big Tusk"), _row("e" * 16, name="Big Tusk", level=12),
                             _row("a" * 16, name="Too Rich", level=20, earned=10 ** 7, hours=1.0)])
    st.con.close()
    assert A.main(["--db", str(db), "--names"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("Big Tusk\t") and out[0].endswith("\t2 characters") and out[1].startswith("Too Rich\t")
    assert "suspicious" in out and any(ln.startswith("Too Rich\tus\tlevel 20") for ln in out)
    assert A.main(["--db", str(db), "--approve", "Big Tusk"]) == 0
    assert A.main(["--db", str(db), "--reject", "Too Rich"]) == 0
    capsys.readouterr()
    assert A.main(["--db", str(db), "--names"]) == 0
    out = capsys.readouterr().out
    assert "Big Tusk" not in out and not out.startswith("Too Rich")


def test_the_board_is_served_with_cors_and_cached(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = _reg(st, "inst1")
    _post(st, "inst1", tok, [_row(CID)])
    _age(st)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        def get(path, origin=None):
            req = urllib.request.Request(base + path, headers={"Origin": origin} if origin else {})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, dict(r.headers), r.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()
        s, h, body = get("/v1/board?region=us", "https://goldfang.gg")
        assert s == 200 and h["Access-Control-Allow-Origin"] == "https://goldfang.gg"
        assert json.loads(body)["boards"]["earned"]["all"][0]["value"] == 200_000
        assert get("/v1/board?region=us", "http://localhost:8791")[1]["Access-Control-Allow-Origin"] == "http://localhost:8791"
        assert get("/v1/board?region=us", "https://evil.example")[1]["Access-Control-Allow-Origin"] == "https://goldfang.gg"
        assert get("/v1/board?region=zz")[0] == 400
        # (cached: a change shows after BOARD_CACHE_SECS, not at once)
        _post(st, "inst1", tok, off=[CID])
        assert json.loads(get("/v1/board?region=us")[2])["boards"]["earned"]["all"]
        # and posting over HTTP
        req = urllib.request.Request(base + "/v1/board", data=json.dumps({"chars": [_row("9" * 16)], "off": []}).encode(),
                                     method="POST", headers={"X-Install": "inst1", "X-Token": tok})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.loads(r.read())["ok"]
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ compare (the server's spread)
TOKENS: dict = {}


def _week_upload(st, install, rows, region="us", week=True):
    b = {"v": 1, "region": region, "house": 114, "to": 1, "scans": [], "sales": [], "quests": [], "kills": [], "drops": [],
         "nodes": [], "rates": []}
    if week:
        b["week"] = rows
    s, ans = st.accept(install, TOKENS.get((st.path, install), ""), gzip.compress(json.dumps(b).encode()))
    assert s == 200, ans
    if ans.get("token"):
        TOKENS[(st.path, install)] = ans["token"]
    return s, ans


def test_compare_is_published_per_band_from_enough_established_installs(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k in range(4):
        _week_upload(st, f"w{k}", [[35, (k + 1) * 10 * 10000 * 2, 2.0]])          # 10, 20, 30, 40 g/h at 35
    _week_upload(st, "cheat", [[35, 10 ** 9, 2.0]])                              # over the 30-49 cap: left out
    _age(st)
    assert "30-49" not in st.published("us")["compare"]                         # (4 installs: not enough)
    _week_upload(st, "w4", [[45, 35 * 10000 * 3, 3.0], [40, 30 * 10000, 0.5]])  # (an hour+ only: the second left out)
    _age(st)
    c = st.published("us")["compare"]
    assert c["30-49"] == [140_000, 200_000, 300_000, 350_000, 380_000, 5]
    assert "1-29" not in c and "50-60" not in c
    # the latest upload replaces the install's rows; one without "week" leaves them
    _week_upload(st, "w0", [])
    assert st.con.execute("SELECT COUNT(*) FROM week WHERE install='w0'").fetchone()[0] == 0
    _week_upload(st, "w1", None, week=False)
    assert st.con.execute("SELECT COUNT(*) FROM week WHERE install='w1'").fetchone()[0] == 1


# ------------------------------------------------------------------ the companion
def _con(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.execute("INSERT INTO addon_characters (character, level, region) VALUES ('Tarn Ember', 34, 'us')")
    con.execute("INSERT INTO addon_characters (character, level, region) VALUES ('Mira Vale', 12, 'us')")
    # two hours out in the world this week: 10g in the field, 50g from the auction house (market money: not counted)
    con.execute("INSERT INTO addon_sessions (character, start, stop, field_seconds, field_money, market_money) "
                "VALUES ('Tarn Ember', ?, ?, 7200, 100000, 500000)", (NOW - 86400, NOW - 80000))
    # a session last month: not this week
    con.execute("INSERT INTO addon_sessions (character, start, stop, field_seconds, field_money) "
                "VALUES ('Tarn Ember', ?, ?, 36000, 9000000)", (NOW - 30 * 86400, NOW - 29 * 86400))
    con.execute("INSERT INTO addon_sessions (character, start, stop, field_seconds, field_money) "
                "VALUES ('Mira Vale', ?, ?, 1200, 3000)", (NOW - 3600, NOW))
    for kind, item, qty in (("mob", 2589, 4), ("skin", 2318, 2), ("node", 2770, 1), ("fish", 6291, 3),
                            ("mob", 0, 999), ("mob", -1, 5), ("other", 2589, 50), ("mob", 3300, 6)):
        con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, ?, ?, ?)",
                    (NOW - 82000 + item % 97, kind, item, qty))
    # vendor sales: a grey looted (3300, no AH price: kept), a looted item with an AH price (already counted: out),
    # something bought or mailed (out)
    con.execute("INSERT INTO addon_vendor_sales VALUES ('Tarn Ember', ?, 3300, 6, 600)", (NOW - 81000,))
    con.execute("INSERT INTO addon_vendor_sales VALUES ('Tarn Ember', ?, 2589, 1, 2000)", (NOW - 81000,))
    con.execute("INSERT INTO addon_vendor_sales VALUES ('Tarn Ember', ?, 4306, 20, 30000)", (NOW - 81000,))
    con.commit()
    return con


PRICE = {2589: 100.0, 2318: 50.0, 2770: 1000.0, 6291: 10.0}   # (after the cut)


def test_week_stats_counts_the_field_and_loot_at_price_never_market_money(tmp_path):
    con = _con(tmp_path)
    w = share.week_stats(con, NOW, price=PRICE)
    loot = 4 * 100 + 2 * 50 + 1 * 1000 + 3 * 10
    # (+600: the looted grey sold to a vendor; the priced loot sold and the bought item sold: neither added nor taken off)
    assert w["Tarn Ember"] == {"earned": 100000 + loot + 600, "hours": 2.0, "level": 34, "region": "us"}
    assert w["Mira Vale"]["hours"] == pytest.approx(1 / 3)
    # the upload's rows: band, earned, hours, half an hour+, no names
    assert share.week_rows(w) == [[30, w["Tarn Ember"]["earned"], 2.0]]
    b = share.bundle(con, {})
    assert "Tarn" not in json.dumps(b["week"]) and len(b["week"]) == 1
    assert share.bundle(con, {}, parts={"levelling"})["week"] == []             # (under Drops and gathering)
    assert "week" in share.PARTS["loot"][1] and "an hour out in the world" in share.PARTS["loot"][0]


def test_compare_pct_interpolates_between_the_percentiles():
    p = [100, 200, 300, 400, 500, 12]
    assert share.compare_pct(300, p) == 50 and share.compare_pct(350, p) == 62
    assert share.compare_pct(100, p) == 10 and share.compare_pct(50, p) == 5
    assert share.compare_pct(0, p) == 1 and share.compare_pct(10 ** 9, p) == 99
    assert share.compare_pct(600, p) == 95                                      # (p90 + half the p50-p90 gap)
    stats = {"Tarn Ember": {"earned": 700_000, "hours": 2.0, "level": 34}, "Mira Vale": {"earned": 1, "hours": 0.3, "level": 12},
             "Old Hand": {"earned": 1, "hours": 5, "level": 58}}
    out = share.compare_plan(stats, {"30-49": [100_000, 200_000, 300_000, 400_000, 500_000, 7]})
    assert out == {"Tarn Ember": {"gph": 350_000, "earned": 700_000, "hours": 2.0, "band": "30-49", "pct": 62, "players": 7}}


def test_board_rows_from_goldfangdb_ids_and_streaks(tmp_path):
    import datetime as dt
    con = _con(tmp_path)
    today = dt.date(2026, 11, 30)
    db = {"board": {"Tarn Ember - Doomhowl": {"on": True, "name": " Big  Tusk ", "t": 1},
                    "Mira Vale - Doomhowl": {"on": False, "name": "Mira", "t": 1},
                    "Nobody Here - Doomhowl": {"on": True, "name": "Ghost", "t": 1},
                    "Bad Name - Doomhowl": {"on": True, "name": "buy gold now", "t": 1}},
          "bounty": {"Tarn Ember - Doomhowl": {"day": "2026-11-29", "streak": 6, "last": "2026-11-29", "done": True}}}
    stats = share.week_stats(con, NOW, price=PRICE)
    body, on, notes = share.board_payload(db, con, "inst1", ["feedfacefeedface"], NOW, stats=stats, today=today)
    cid = share.board_cid("inst1", "Tarn Ember")
    import hashlib
    assert cid == hashlib.sha256(b"inst1:Tarn Ember").hexdigest()[:16]
    # keyed (2026-11-30): another key, another id, and the plain hash can't be made from install and name alone
    keyed = share.board_payload(db, con, "inst1", [], NOW, stats=stats, today=today, cid_key="k1")[1]
    assert keyed != [cid] and keyed == [share.board_cid("inst1", "Tarn Ember", "k1")] != [share.board_cid("inst1", "Tarn Ember", "k2")]
    assert body["chars"] == [[cid, "Big Tusk", "us", 34, stats["Tarn Ember"]["earned"], 2.0, 6]]
    assert on == [cid] and body["off"] == ["feedfacefeedface"]
    assert any("Bad Name" in n and "advert" in n for n in notes) and any("Nobody Here" in n for n in notes)
    assert "Doomhowl" not in json.dumps(body)
    # the streak counts only if its last day was today or yesterday
    assert share.bounty_streak({"streak": 6, "last": "2026-11-28"}, today) == 0
    assert share.bounty_streak({"streak": 6, "last": "2026-11-30"}, today) == 6
    assert share.bounty_streak({"streak": "x", "last": "nope"}, today) == 0


def test_send_board_round_trip_and_off_once(tmp_path):
    con = _con(tmp_path)
    st = Store(tmp_path / "s.sqlite")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    server = f"http://127.0.0.1:{srv.server_address[1]}"
    root = tmp_path / "root"
    on = {"board": {"Tarn Ember - Doomhowl": {"on": True, "name": "Big Tusk", "t": 1}}}
    off = {"board": {"Tarn Ember - Doomhowl": {"on": False, "name": "Big Tusk", "t": 2}}}
    try:
        assert share.send_board(con, {}, server, root) == {"sent": 0, "off": 0, "notes": []}   # (nothing: no request)
        assert st.con.execute("SELECT COUNT(*) FROM installs").fetchone()[0] == 0
        r = share.send_board(con, on, server, root)
        assert r["sent"] == 1 and any("waiting to be reviewed" in n for n in r["notes"])
        install, key = share.state(root)["install"], share.state(root)["board_key"]
        assert st.con.execute("SELECT cid, name FROM board").fetchall() == [(share.board_cid(install, "Tarn Ember", key), "Big Tusk")]
        assert share.send_board(con, off, server, root)["off"] == 1
        assert st.con.execute("SELECT COUNT(*) FROM board").fetchone()[0] == 0
        n = st.con.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]
        assert share.send_board(con, off, server, root) == {"sent": 0, "off": 0, "notes": []}  # (off went once)
        assert st.con.execute("SELECT COUNT(*) FROM uploads").fetchone()[0] == n
        bad = {"board": {"Tarn Ember - Doomhowl": {"on": True, "name": "ok name", "t": 3}}}
        # (a name the server refuses: the reason comes back, nothing kept as sent)
        import unittest.mock as M
        with M.patch.object(share, "board_name_problem", return_value=""):
            r = share.send_board(con, {"board": {"Tarn Ember - Doomhowl": {"on": True, "name": "Shop com", "t": 3}}},
                                 server, root)
        assert r["sent"] == 0 and r["error"] == 400 and any("link" in n for n in r["notes"])
        assert share.state(root).get("board_on") == []
        assert share.send_board(con, bad, server, root)["sent"] == 1
    finally:
        srv.shutdown()


def test_the_addon_data_gets_compare_from_the_published_spread(tmp_path, monkeypatch):
    from wowgold import addon
    con = _con(tmp_path)
    monkeypatch.setattr(share, "_loot_prices", lambda c: PRICE)
    monkeypatch.setitem(share.CURRENT, "compare", {"30-49": [1000, 2000, 3000, 4000, 50000, 9]})
    got = addon._compare(con)
    assert set(got) == {"Tarn Ember"} and got["Tarn Ember"]["players"] == 9 and got["Tarn Ember"]["band"] == "30-49"
    assert addon._compare(con, keep=lambda c: c != "Tarn Ember") == {}
    monkeypatch.setitem(share.CURRENT, "compare", {})
    assert addon._compare(con) == {}


# ------------------------------------------------------------------ the site
def test_the_site_has_the_leaderboard_page(tmp_path):
    from tools import build_site as S
    out = S.build(tmp_path / "site")
    page = (out / "leaderboard.html").read_text(encoding="utf-8")
    # (built and kept by its link, out of the nav till there's a crowd: 2026-12-18, the owner, "hide social features")
    assert ('href="leaderboard.html"' in (out / "index.html").read_text(encoding="utf-8")) == S.LEADERBOARD_LINKED
    js = (out / "leaderboard.js").read_text(encoding="utf-8")   # (its own file: the CSP allows no inline script)
    assert 'src="leaderboard.js' in page
    assert "https://share.goldfang.gg" in js and "/v1/board?region=" in js
    assert "Only gold earned out in the world counts" in page and "No one yet this week." in page + js
    assert "innerHTML" not in js and "textContent" in js
    for label in ("Gold earned", "Gold per hour", "Bounty streak", "US", "EU", "1-29", "30-49", "50-60"):
        assert f">{label}</button>" in page
    assert 'id="leaderboards-off-unless-you-turn-them-on"' in (out / "privacy.html").read_text(encoding="utf-8")


def test_a_name_from_before_owners_goes_to_the_oldest_install_showing_it(tmp_path):
    # (2026-12-01, the review: names from before the owner column had none, so whoever posted next took them)
    st = Store(tmp_path / "s.sqlite")
    t1, t2 = _reg(st, "inst1"), _reg(st, "inst2")
    _post(st, "inst1", t1, [_row(CID, name="Vzi")])
    st.review_names(["Vzi"], "ok")
    st.con.execute("UPDATE installs SET first = first - 100 WHERE install='inst1'")
    st.con.execute("INSERT INTO board VALUES ('inst2','fedcba9876543210','us','VZI',40,1,1,0,?,0)", (int(time.time()),))
    st.con.execute("UPDATE names SET owner = NULL")                       # (as the live server had them)
    st.con.commit()
    st.con.close()
    st = Store(tmp_path / "s.sqlite")
    assert st.con.execute("SELECT owner FROM names WHERE name='Vzi'").fetchone()[0] == "inst1"
    assert _post(st, "inst2", t2, [_row("fedcba9876543210", name="VZI")])[1]["names"] == {"VZI": "taken"}


def test_one_network_s_installs_hold_the_places_of_one_on_the_boards(tmp_path):
    """2026-12-15, the security review: one PC making many installs couldn't fill the boards, the Hoard or ranked; like
    the published files, only the oldest install of a family counts there"""
    st = Store(tmp_path / "s.sqlite")
    for k in range(4):
        inst = f"same{k}"
        tok = _reg(st, inst)
        st.con.execute("UPDATE installs SET family='same0', first = first + ? WHERE install=?", (k, inst))
        st.con.commit()
        _post(st, inst, tok, [_row(f"{k:016x}", name=f"Tusk{k}", earned=200_000 + k)])
    other = _reg(st, "other")
    _post(st, "other", other, [_row("f" * 16, name="Other", earned=100_000)])
    _age(st)
    got = st.boards("us")["boards"]["earned"]["all"]
    assert [r["value"] for r in got] == [200_000, 100_000]          # (same0, the family's oldest, and the other one)


def test_your_week_in_the_companion_counts_this_pc_with_sharing_off_and_compares_only_a_crowd(tmp_path, monkeypatch):
    """2026-12-19, the owner: "yes build the Your week section": the companion's main screen shows the last 7 days from
    this PC's own records (so with sharing off too): gold out in the world as week_stats counts it, hours, quests turned
    in, auction gold, the last 14 days' gold, and where you sit in your level band only with a crowd behind it"""
    from wowgold import addon as W
    con = _con(tmp_path)
    monkeypatch.setattr(share, "_loot_prices", lambda c: PRICE)
    con.execute("INSERT INTO addon_quests (character, t, quest_id, xp, money) VALUES ('Tarn Ember', ?, 1, 10, 0)", (NOW - 7200,))
    con.execute("INSERT INTO addon_quests (character, t, quest_id, xp, money) VALUES ('Tarn Ember', ?, 2, 10, 0)", (NOW - 20 * 86400,))
    con.execute("INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES ('Tarn Ember', 'a', ?, 2589, 1, 'sold', 25000)", (NOW - 3600,))
    con.execute("INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES ('Tarn Ember', 'b', ?, 2589, 1, 'expired', 0)", (NOW - 3600,))
    con.commit()
    wk = share.week_stats(con, NOW, price=PRICE)
    y = W.your_week(con, {}, now=NOW)
    assert y["earned"] == int(sum(v["earned"] for v in wk.values())) and y["hours"] == round(2 + 1 / 3, 1)
    assert y["quests"] == 1 and y["auctions"] == 25000 and y["compare"] is None
    assert len(y["days"]) == 14 and y["days"][-1]["day"] == NOW // 86400 * 86400
    assert sum(d["earned"] for d in y["days"][-8:]) >= y["earned"] - 1   # (the week falls within the last 8 calendar days)
    # where you sit in your band: only with COMPARE_SHOW_PLAYERS+ players in it
    few = {"plan": {"compare": {"Tarn Ember": {"gph": 50000, "earned": 1, "hours": 2.0, "band": "30-49", "pct": 60, "players": 3}}}}
    assert W.your_week(con, few, now=NOW)["compare"] is None
    few["plan"]["compare"]["Tarn Ember"]["players"] = W.COMPARE_SHOW_PLAYERS
    assert W.your_week(con, few, now=NOW)["compare"] == {"char": "Tarn Ember", "band": "30-49", "pct": 60,
                                                        "players": W.COMPARE_SHOW_PLAYERS, "gph": 50000}
    # nothing played yet: no section
    empty = D.connect(tmp_path / "e.sqlite")
    assert W.your_week(empty, {}, now=NOW) is None
    W.write_your_week(tmp_path, con, {})
    assert '"quests": 1' in (tmp_path / "work" / "your_week.json").read_text(encoding="utf-8")


def test_your_name_comes_with_you_to_a_new_pc(tmp_path):
    """2026-12-22, the review: after a move the new PC's name was "someone else's" and its row "A player", with the old
    PC's row beside it for a week"""
    st = Store(tmp_path / "s.sqlite")
    t1 = _reg(st, "oldpc1")
    t2 = st.register("newpc1", now=NOW)[1]["token"]
    t3 = st.register("otherpc1", now=NOW)[1]["token"]
    st.con.execute("UPDATE installs SET first = ?", (NOW - 9 * 86400,))
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, NULL FROM installs")
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first + 86400, 0, NULL FROM installs")
    st.con.commit()

    def post(inst, tok, cid, at, name="Tarn Ash"):
        return _post(st, inst, tok, [_row(cid, name=name)], now=at)[1]["names"][name]
    shown = lambda: [r["name"] for r in st.boards("us", now=NOW + 900)["boards"]["earned"]["all"]]   # noqa: E731
    assert post("oldpc1", t1, "1" * 16, NOW) == "pending"
    st.review_names(["Tarn Ash"], "ok")
    code = st.move_start("oldpc1", t1, now=NOW)[1]["code"]
    assert st.move_join("newpc1", t2, json.dumps({"code": code}).encode(), now=NOW)[1]["joined"]
    assert post("newpc1", t2, "2" * 16, NOW + 60) == "ok"
    assert shown() == ["Tarn Ash"]                                       # (once, by its name)
    assert post("oldpc1", t1, "1" * 16, NOW + 120) == "ok" and shown() == ["Tarn Ash"]   # (both PCs in use)
    # the old PC taken out of the account (sold), both PCs in it for JOINS_DAYS: the name stays with the account, and isn't
    # the old PC's any more
    st.con.execute("UPDATE account_installs SET linked = ?", (NOW - 31 * 86400,))
    st.con.commit()
    sess = st.login(json.dumps({"code": st.login_start("newpc1", t2, now=NOW + 180)[1]["code"]}).encode(), now=NOW + 180)[1]
    assert st.remove_pc("Bearer " + sess["session"], b'{"pc": "oldpc1"}', now=NOW + 180)[0] == 200
    assert post("newpc1", t2, "2" * 16, NOW + 240) == "ok"
    assert post("oldpc1", t1, "1" * 16, NOW + 300) == "taken"
    # another account's PC still can't use it
    assert post("otherpc1", t3, "3" * 16, NOW + 360) == "taken"


def test_a_new_pc_not_counted_yet_doesnt_hide_the_old_ones_row(tmp_path):
    """2026-12-22, the second review: the newest of an account's two rows was chosen before the new PC's was left out, so
    moving took the player off the boards until it had shared on two days"""
    st = Store(tmp_path / "s.sqlite")
    t1 = st.register("oldpc1", now=NOW - 9 * 86400)[1]["token"]
    _age(st, 0)
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) VALUES ('oldpc1', ?, 0, NULL)", (NOW - 5 * 86400,))
    _post(st, "oldpc1", t1, [_row("1" * 16, name="Tarn Ash", earned=100_000)], now=NOW)
    st.review_names(["Tarn Ash"], "ok")
    t2 = st.register("newpc1", now=NOW)[1]["token"]                      # (made today)
    code = st.move_start("oldpc1", t1, now=NOW)[1]["code"]
    st.move_join("newpc1", t2, json.dumps({"code": code}).encode(), now=NOW)
    shown = lambda at: [(r["name"], r["value"]) for r in st.boards("us", now=at)["boards"]["earned"]["all"]]   # noqa: E731
    _post(st, "newpc1", t2, [_row("2" * 16, name="Tarn Ash", earned=150_000)], now=NOW + 60)
    assert shown(NOW + 90) == [("Tarn Ash", 100_000)]
    for d in (1, 2):
        _post(st, "newpc1", t2, [_row("2" * 16, name="Tarn Ash", earned=150_000)], now=NOW + d * 86400)
    assert shown(NOW + 2 * 86400 + 60) == [("Tarn Ash", 150_000)]        # (counted by now: the newest)
    # both made on one network the same day: one of them counts, and the other once the first one's row is gone
    st.con.execute("UPDATE installs SET family='oldpc1'")
    st.con.commit()
    assert shown(NOW + 2 * 86400 + 60) == [("Tarn Ash", 100_000)]
    assert shown(NOW + 9 * 86400) == [("Tarn Ash", 150_000)]


def test_a_pc_that_joined_cant_take_your_name_with_it(tmp_path):
    """2026-12-22, the second review: it could show your name, remove your PC, and the name was its own for good"""
    st = Store(tmp_path / "s.sqlite")
    t1, t2 = (st.register(i, now=NOW)[1]["token"] for i in ("minepc1", "joinpc1"))
    post = lambda i, t, cid, at, n="Tarn Ash": _post(st, i, t, [_row(cid, name=n)], now=at)[1]["names"][n]   # noqa: E731
    post("minepc1", t1, "1" * 16, NOW)
    st.review_names(["Tarn Ash"], "ok")
    code = st.move_start("minepc1", t1, now=NOW)[1]["code"]
    st.move_join("joinpc1", t2, json.dumps({"code": code}).encode(), now=NOW)
    assert post("joinpc1", t2, "2" * 16, NOW + 60) == "ok"
    assert st.con.execute("SELECT owner FROM names").fetchall() == [("minepc1",)]
    code = st.login_start("joinpc1", t2, now=NOW + 120)[1]["code"]
    sess = st.login(json.dumps({"code": code}).encode(), now=NOW + 120)[1]["session"]
    assert st.remove_pc("Bearer " + sess, b'{"pc": "minepc1"}', now=NOW + 120)[0] == 200
    assert post("minepc1", t1, "1" * 16, NOW + 180) == "ok"
    assert post("joinpc1", t2, "2" * 16, NOW + 240) == "taken"


def test_two_characters_with_names_of_their_own_both_show(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    t1 = _reg(st, "onepc1")
    st.login_start("onepc1", t1)                                     # (an account)
    assert _post(st, "onepc1", t1, [_row("1" * 16, name="Tarn Ash"), _row("2" * 16, name="Lira Dawn")], now=NOW)[0] == 200
    st.con.execute("UPDATE installs SET first = ?", (NOW - 9 * 86400,))
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) VALUES ('onepc1', ?, 0, NULL)", (NOW - 5 * 86400,))
    st.con.commit()
    assert len(st.boards("us", now=NOW + 60)["boards"]["earned"]["all"]) == 2


def test_a_deposit_handed_back_is_neither_the_weeks_gold_nor_a_shared_price(tmp_path, monkeypatch):
    """a sale's mail brings the deposit back with the takings: 2s 50c for a 1s 50c item (2026-12-22, the product review)"""
    from wowgold import addon as W, analytics as A
    con = _con(tmp_path)
    monkeypatch.setattr(W, "deposit_model", lambda c, a: (0.2, 100, "measured"))
    monkeypatch.setattr(A, "vendor_sells", lambda c, a=None: {2589: 200, 2592: 1000})
    con.executemany("INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES ('Tarn Ember', ?, ?, ?, ?, 'sold', ?)",
                    [("a", NOW - 3600, 2589, 1, 250), ("b", NOW - 3600, 2592, 4, 4800), ("c", NOW - 3600, 2589, 1, 60)])
    con.commit()
    assert W.your_week(con, {}, now=NOW)["auctions"] == 150 + 4000    # (1s at least, or 20% of 4 x 10s; never under nothing)
    got = sorted((r[1], r[2]) for r in share.bundle(con, now=NOW)["sales"] if r[3] == "s")
    assert got == [(2589, 0), (2589, 150), (2592, 1000)]
