"""Reports a player writes in game (2026-11-28, the owner: "maybe we could add a feedback/report bug feature?"): the
addon keeps them (Report.lua), the companion reads them from the save file and sends the ones ticked, once, without
names (wowgold.share.send_reports), the server keeps them for the author and posts each to the author's Discord
channel (server.app: /v1/report, a webhook)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from server.app import Store, discord_message, handler, validate_report
from wowgold import db as D
from wowgold import share


def _report(**kw):
    return dict({"id": "abc123", "t": 100, "kind": "bug", "version": "0.24.0", "what": "the arrow points the wrong way",
                 "expected": "", "ctx": ["Where: Durotar"]}, **kw)


def _registered(st):
    status, ans = st.register("inst1")
    assert status == 200
    return ans["token"]


def test_the_server_keeps_a_report_once_from_a_registered_install(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = _registered(st)
    body = json.dumps(_report()).encode()
    assert st.report("inst1", "wrong", body)[0] == 403
    assert st.report("stranger", "", body)[0] == 403
    status, ans, new = st.report("inst1", tok, body)
    assert status == 200 and new["what"] == "the arrow points the wrong way" and new["install"] == "inst1"
    status, ans, new = st.report("inst1", tok, body)            # (its answer lost, sent again: kept once)
    assert status == 200 and ans.get("seen") and new is None
    assert [r["id"] for r in st.reports()] == ["abc123"]


def test_bad_reports_and_too_many_are_refused(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok = _registered(st)
    for bad in (_report(kind="spam"), _report(what=""), _report(id="no id!"), _report(ctx="x"), ["a list"]):
        assert st.report("inst1", tok, json.dumps(bad).encode())[0] == 400
    for i in range(10):
        assert st.report("inst1", tok, json.dumps(_report(id=f"r{i}")).encode())[0] == 200
    assert st.report("inst1", tok, json.dumps(_report(id="r10")).encode())[0] == 429
    assert st.report("inst1", tok, b"x" * 70_000)[0] == 413


def test_a_players_words_are_cut_and_cleaned():
    r = validate_report(_report(what="x" * 5000 + "\x07", expected="y" * 3000, ctx=["z" * 900] * 3))
    assert len(r["what"]) == 2000 and len(r["expected"]) == 1000 and all(len(c) == 300 for c in r["ctx"])
    assert validate_report(_report(what="a\nb\x00c"))["what"] == "a\nbc"


def test_the_discord_message_pings_nobody():
    m = discord_message(dict(validate_report(_report(what="@everyone look", ctx=["```break out```"])), install="inst1abc"))
    assert m["allowed_mentions"] == {"parse": []}
    e = m["embeds"][0]
    assert e["title"] == "Bug · Goldfang 0.24.0" and e["description"].startswith("@everyone look")
    assert e["fields"][0]["value"].count("```") == 2              # (the details can't close their own code block)
    assert "inst1a" in e["footer"]["text"] and "inst1abc" not in e["footer"]["text"]


class _Hook(BaseHTTPRequestHandler):
    got = []

    def do_POST(self):
        _Hook.got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass


def _serve(h):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def test_the_companion_sends_the_ticked_ones_once_without_names(tmp_path):
    hook, hook_url = _serve(_Hook)
    _Hook.got = []
    st = Store(tmp_path / "s.sqlite")
    srv, url = _serve(handler(st, tmp_path / "pub", webhook=hook_url + "/hook"))
    try:
        con = D.connect(tmp_path / "c.sqlite")
        con.execute("INSERT INTO addon_characters (character, faction) VALUES ('Tarn Ember', 'Horde')")
        con.execute("INSERT INTO addon_reports VALUES ('r1', 100, 'route', '0.24.0', 'Tarn was sent to Brill and back', "
                    "'', ?, 1)", (json.dumps(["Where: C:\\Users\\someone\\Games\\x"]),))
        con.execute("INSERT INTO addon_reports VALUES ('r2', 101, 'idea', '0.24.0', 'not ticked', '', '[]', 0)")
        root = tmp_path / "client"
        assert share.send_reports(con, url, root) == {"sent": 1, "left": 0}
        got = st.reports()
        assert [r["id"] for r in got] == ["r1"]
        assert got[0]["what"] == "<character> was sent to Brill and back" and "someone" not in json.dumps(got)
        assert share.send_reports(con, url, root) == {"sent": 0, "left": 0}      # (once)
        for _ in range(50):
            if _Hook.got:
                break
            threading.Event().wait(0.05)
        assert _Hook.got and _Hook.got[0]["embeds"][0]["title"] == "Route oddity · Goldfang 0.24.0"
    finally:
        srv.shutdown()
        hook.shutdown()


def test_nothing_to_send_contacts_nobody(tmp_path):
    con = D.connect(tmp_path / "c.sqlite")
    assert share.send_reports(con, "https://nowhere.invalid", tmp_path / "client") == {"sent": 0, "left": 0}


def test_the_save_file_reports_are_read(tmp_path):
    from wowgold.ingest import ingest_addon
    sv = tmp_path / "Goldfang.lua"
    sv.write_text("""GoldfangDB = {
      ["reports"] = { { ["id"] = "68ab12f3", ["t"] = 1795900000, ["kind"] = "bug", ["v"] = "0.24.0",
        ["what"] = "It said hearth", ["expected"] = "", ["ctx"] = { "Where: Tirisfal Glades", "Hearth: Gallows' End, ready" },
        ["send"] = true },
        { ["id"] = "bad id", ["what"] = "x" } },
    }""", encoding="utf-8")
    con = D.connect(tmp_path / "c.sqlite")
    ingest_addon(con, sv)
    rows = con.execute("SELECT id, kind, what, ctx, send FROM addon_reports").fetchall()
    assert rows == [("68ab12f3", "bug", "It said hearth", json.dumps(["Where: Tirisfal Glades", "Hearth: Gallows' End, ready"]), 1)]


# ------------------------------------------------------------------ in game (Report.lua)
lupa = pytest.importorskip("lupa.lua51")


def _addon():
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    from tests.test_guide import SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_a_report_keeps_what_you_wrote_and_what_goldfang_adds_without_your_name():
    L, ns = _addon()
    ns.ReportOpen("route")                       # (the window builds and opens)
    r = ns.ReportSave("route", "it sent me to town and back", "the keep first", True)
    assert r.kind == "route" and r.send is True and r.what == "it sent me to town and back"
    ctx = list(r.ctx.values())
    assert ctx[0].startswith("Goldfang ") and any(c.startswith("Where: ") for c in ctx)
    assert not any(ns.PlayerName().split(" - ")[0] in c for c in ctx)
    text = ns.ReportText(r)
    assert text.startswith("**Route oddity**") and "What would you have done instead? the keep first" in text
    db = L.eval("GoldfangDB")
    assert db.reports[1].id == r.id and str(r.id).isalnum()


def test_copy_text_only_copies_and_send_is_its_own_button():
    # (the 2026-12-08 review: Copy text queued the report to send, the tick being on by default)
    L, ns = _addon()
    ns.ReportOpen("bug")
    f = ns.reportFrame
    companion = bool(f.send.IsShown(f.send))
    assert companion   # (the test data is the companion's: the Send tick is offered)
    f.what.edit.SetText(f.what.edit, "the arrow spun")
    f.copyB.GetScript(f.copyB, "OnClick")(f.copyB)
    db = L.eval("GoldfangDB")
    assert db.reports[1].what == "the arrow spun" and db.reports[1].send is False
    if companion:
        assert f.saveB.label.GetText(f.saveB.label) == "Send"
        f.send.SetChecked(f.send, False)
        f.send.GetScript(f.send, "OnClick")(f.send)
        assert f.saveB.label.GetText(f.saveB.label) == "Save"


def test_only_the_last_30_are_kept():
    L, ns = _addon()
    for i in range(35):
        ns.ReportSave("idea", f"idea {i}", "", False)
    reports = L.eval("GoldfangDB").reports
    assert len(reports) == 30 and reports[1].what == "idea 5"


def test_the_slash_command_opens_it():
    L, ns = _addon()
    L.execute("SlashCmdList['GOLDFANG']('bug')")
    assert L.eval("GoldfangReportFrame and GoldfangReportFrame:IsShown()")


def test_a_report_names_no_party_member():
    L, ns = _addon()
    L.execute("local ns = ...; ns.party = { Ayla = { log = {}, title = 'x' } }", ns)
    L.execute("UnitName = function(u) if u == 'party1' then return 'Ayla' end return 'Tarn', 'Realm' end")
    L.execute("local ns = ...; local orig = ns.GuideSteps; ns.GuideSteps = function(n) return { { title = 'Accept X', sub = '', why = [[Ayla hasn't got it: share it]] } } end", ns)
    L.execute("local ns = ...; ns.GuideOn = function() return true end", ns)
    ctx = list(ns.ReportContext("bug").values())
    assert not any("Ayla" in c for c in ctx) and any("<party member>" in c for c in ctx)
    # your race and class (an "and" kept only the first of what the game returns: they were always empty)
    lv = next(c for c in ctx if c.startswith("Level "))
    assert "nil" not in lv and "?" not in lv.split()[2:4], lv


def test_discord_gets_at_most_its_hourly_cap_and_one_note_for_the_rest():
    # (2026-11-29, the security pass: one address's installs could post hundreds a day)
    import time
    from server import app as A
    posted = []
    q = A.DiscordQueue("https://x", post=lambda url, body: posted.append(body) or 0.0)
    for i in range(A.DISCORD_PER_HOUR + 5):
        q.add(dict(validate_report(_report(id=f"r{i}")), install="inst1abc", received=1))
    for _ in range(100):
        if len(posted) >= A.DISCORD_PER_HOUR and q.held:
            break
        time.sleep(0.05)
    assert len(posted) == A.DISCORD_PER_HOUR and q.held == 5


def test_reports_from_one_address_are_capped(tmp_path):
    from server.app import MAX_REPORTS_PER_IP_DAY
    st = Store(tmp_path / "s.sqlite", ip_secret="test-only-address-key-not-a-real-one-0123")
    toks = [st.register(f"ipr{k}", ip="10.9.9.9")[1]["token"] for k in range(3)]
    sent = 0
    for k in range(3):
        for i in range(10):
            s = st.report(f"ipr{k}", toks[k], json.dumps(_report(id=f"x{k}y{i}")).encode(), ip="10.9.9.9")[0]
            sent += s == 200
    assert sent == MAX_REPORTS_PER_IP_DAY


def test_a_report_cant_hide_a_link_or_move_your_terminal():
    from server.app import safe_text
    m = discord_message(dict(validate_report(_report(what="[goldfang.gg/update](https://evil.example) now")),
                             install="inst1abc", received=1))
    assert "](" not in m["embeds"][0]["description"].replace(chr(92) + "](", "")
    assert safe_text("a\x1b[8mhidden\x9b‮b​c\nd") == "a[8mhiddenbc\nd"


def test_a_report_cuts_between_letters_and_masks_whole_names_only():
    L, ns = _addon()
    r = ns.ReportSave("bug", "a" + "ж" * 1500, "", False)
    assert r.what == "a" + "ж" * 1500
    assert ns.ReportSave("bug", "a" + "ж" * 2500, "", False).what == "a" + "ж" * 1999
    L.execute("UnitName = function(u) if u == 'party1' then return 'Al' end return 'Tarn', 'Ember' end")
    L.execute("local ns = ...; ns.GuideOn = function() return true end; ns.GuideSteps = function() "
              "return { { title = 'Alliance: Al hasnt got it', sub = '' } } end", ns)
    ctx = list(ns.ReportContext("bug").values())
    assert any("Alliance: <party member> hasnt" in c for c in ctx), ctx


def test_a_report_the_server_wont_take_holds_up_no_other(tmp_path, monkeypatch):
    """2026-12-23: one too big (413) stopped every later one, each run; and Russian took three times the room, escaped"""
    import urllib.error
    con = D.connect(tmp_path / "c.sqlite")
    for i, what in ((1, "big"), (2, "\u041a\u0430\u0440\u0442\u0430 " * 90)):
        con.execute("INSERT INTO addon_reports VALUES (?, ?, 'bug', '0.29.0', ?, '', '[]', 1)", (f"r{i}", i, what))
    sent = []

    def ask(req, timeout=0):
        sent.append(req.data)
        if b'"r1"' in req.data:
            raise urllib.error.HTTPError(req.full_url, 413, "too big", {}, None)
        return __import__("contextlib").nullcontext(__import__("io").BytesIO(b'{"ok": true}'))
    monkeypatch.setattr(share, "credentials", lambda *a: ("a" * 24, "tok"))
    monkeypatch.setattr(share.net, "urlopen", ask)
    monkeypatch.setattr(share.net, "read", lambda r, n: r.read())
    assert share.send_reports(con, "http://127.0.0.1:9", tmp_path / "c")["sent"] == 1
    assert len(sent) == 2 and "\u041a\u0430\u0440\u0442\u0430".encode() in sent[1]
    share.send_reports(con, "http://127.0.0.1:9", tmp_path / "c")
    assert len(sent) == 2                                             # (neither again)
