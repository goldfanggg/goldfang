"""The companion's window (2026-11-28, the owner: "improve the UI ... so it feels polished"): wowgold/ui/app.html shown
by pywebview, wowgold/companion.Api answering it. These check the Api's answers and the page's promises; the window
itself is checked by eye (it needs Windows' web view)."""
import json
import re
from pathlib import Path

import pytest

from wowgold import companion as C

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    monkeypatch.setattr(C, "autostart", lambda on: None)
    return C.Api(tmp_path, C.Tray(tmp_path))


def _wow(tmp_path):
    wow = tmp_path / "World of Warcraft"
    (wow / "_forever_" / "Interface" / "AddOns").mkdir(parents=True)
    (wow / "_forever_" / "WTF").mkdir()
    from wowgold.paths import FOREVER_FLAVOR
    (wow / "_forever_" / ".flavor.info").write_text("x " + FOREVER_FLAVOR + " ")
    return wow


def test_before_setup_the_window_starts_the_first_run(api):
    s = api.state()
    assert s["setup"] is False and s["busy"] is False and s["last_run"] is None
    assert [p["key"] for p in s["parts"]] == ["prices", "sales", "levelling", "loot", "errors"]
    assert {p["short"] for p in s["parts"]} == {"prices", "sales", "leveling", "drops", "errors"}


def test_the_first_run_needs_the_game_folder(api, tmp_path):
    r = api.finish_setup({"wow": str(tmp_path / "nowhere"), "install": False})
    assert r["ok"] is False and not C.setup_done(tmp_path)


def test_finishing_the_first_run_saves_the_choices(api, tmp_path, monkeypatch):
    monkeypatch.setattr(C, "folder_check", lambda p: {"ok": True, "msg": "", "path": p})
    api._tray.start_loop = lambda: None
    r = api.finish_setup({"wow": "C:/Games/WoW", "install": False, "share": True, "parts": ["levelling", "errors"],
                          "startup": False})
    assert r["ok"] and C.setup_done(tmp_path)
    s = C.read_settings(tmp_path)
    assert s["install_dir"] == "C:/Games/WoW" and s["share"]["enabled"] is True
    assert s["share"]["levelling"] is True and s["share"]["prices"] is False
    st = api.state()
    assert st["setup"] and st["share"] and st["parts_on"] == ["errors", "levelling"]


def test_sharing_switches_from_the_window(api, tmp_path):
    api.set_share(True)
    api.set_part("prices", False)
    api.set_part("not a part", True)
    sh = C.read_settings(tmp_path)["share"]
    assert sh["enabled"] is True and sh["prices"] is False and "not a part" not in sh


def test_the_window_knows_when_something_last_got_through(api, tmp_path):
    """2026-12-23: it said "On" for days while the server kept nothing"""
    import json
    f = tmp_path / "data" / "share.json"
    assert api.state()["share_last"] is None
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({"install": "a" * 24, "last": {"scans": 100, "quests": 200}}), encoding="utf-8")
    assert api.state()["share_last"] == 200
    f.write_text(json.dumps({"install": "a" * 24, "last": [1]}), encoding="utf-8")
    assert api.state()["share_last"] is None


def test_a_failed_run_says_so_in_a_players_words(api, tmp_path):
    C.save_last_run(tmp_path, False)
    s = api.state()
    assert s["last_run"] and "didn't finish" in s["problem"]
    assert C.player_words({"key": "failing:x", "text": "Check the 'WoWGold pipeline' task"})[1].startswith("Goldfang couldn't")
    assert "Task Scheduler" not in json.dumps([C.player_words({"key": k}) for k in ("noah", "nodb", "failing:y")])


def test_only_goldfangs_own_links_open(api, monkeypatch):
    opened = []
    monkeypatch.setattr(C.os, "startfile", lambda u: opened.append(u), raising=False)
    api.open_link("https://goldfang.gg/privacy.html")
    api.open_link("https://discord.gg/FWYU4E5hZf")
    api.open_link("file:///C:/Windows/System32/calc.exe")
    api.open_link("https://evil.example")
    assert opened == ["https://goldfang.gg/privacy.html", "https://discord.gg/FWYU4E5hZf"]


def test_the_page_fetches_nothing_from_the_web_and_names_no_other_addon():
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    assert not re.search(r"""(src|href)=["']https?://""", page)          # (no scripts, fonts or images from the web)
    assert not re.search(r"\b(TSM|TradeSkillMaster|Questie|Auctionator|Zygor|RestedXP)\b", page, re.I)
    assert (ROOT / "wowgold" / "ui" / "logo-mark.webp").is_file()
    # every call the page makes is one the Api has
    calls = set(re.findall(r"api\(\)\.(\w+)\(", page))
    assert calls and all(hasattr(C.Api, c) for c in calls), calls - {c for c in calls if hasattr(C.Api, c)}


def test_the_folder_check_finds_forever(tmp_path):
    wow = _wow(tmp_path)
    r = C.folder_check(str(wow))
    assert r["ok"] and r["path"] == str(wow)
    assert C.folder_check(str(wow / "_forever_"))["path"] == str(wow)      # (the _forever_ folder itself picked)
    assert C.folder_check(str(tmp_path / "empty"))["ok"] is False
    assert C.folder_check("")["ok"] is False


def test_quit_ends_the_program_without_waiting_for_an_update(tmp_path, monkeypatch):
    # (2026-11-28, the owner: "quit doesnt work": it waited for a running update's threads)
    import threading
    ended = threading.Event()
    monkeypatch.setattr(C.os, "_exit", lambda code: ended.set())
    t = C.Tray(tmp_path)
    t.busy.acquire()                      # (an update running)
    t.quit()
    assert t.stop.is_set() and ended.wait(5)


def test_the_goldfang_server_out_of_reach_is_said_plainly(api, tmp_path):
    # (2026-11-29: a refused registration showed only as "the last update didn't finish")
    (tmp_path / "work").mkdir(exist_ok=True)
    (tmp_path / "work" / "pipeline.log").write_text(
        "\n===== 2026-11-29 00:35:00 (companion) =====\nshare: upload skipped (HTTPError: 429)\n"
        "prices: feed download skipped (HTTPError: HTTP Error 429: Too Many Requests)\n", encoding="utf-8")
    C.save_last_run(tmp_path, True)
    assert api.state()["problem"].startswith("Couldn't get auction prices from the Goldfang server")
    with open(tmp_path / "work" / "pipeline.log", "a", encoding="utf-8") as fh:
        fh.write("\n===== 2026-11-29 01:35:00 (companion) =====\nshare: sent (ok)\n")
    C.save_last_run(tmp_path, True)
    assert api.state()["problem"] == ""


def test_the_window_reads_the_database_without_locking_an_update(api, tmp_path):
    # (2026-11-29 in game: "Quest sections unavailable: OperationalError: database table is locked": the window's status
    # opened the database read-write every 4 s while an update wrote to it)
    from wowgold.db import connect
    from wowgold.pipeline import load_config
    con = connect(tmp_path / load_config(tmp_path)["db_path"])
    con.execute("INSERT INTO addon_characters (character, faction) VALUES ('Tarn Ember', 'Horde')")
    con.commit()
    con.execute("INSERT INTO addon_characters (character, faction) VALUES ('Bank Ember', 'Horde')")   # (an update mid-write)
    assert api.state()["characters"] == 1                # (the window reads what's committed, no error)
    con.execute("INSERT INTO addon_characters (character, faction) VALUES ('Third Ember', 'Horde')")
    con.commit()                                         # (and the update carries on writing and commits)
    assert api.state()["characters"] == 3


def test_window_actions_only_for_the_companions_own_page(api, tmp_path):
    # (2026-11-29, the security pass: a page dropped onto the window got the same Api)
    class W:
        url = "http://127.0.0.1:51234/app.html"
        def get_current_url(self): return self.url
    api._window = W()
    api.set_share(True)
    assert C.read_settings(tmp_path)["share"]["enabled"] is True
    api._window.url = "file:///C:/Users/x/Downloads/evil.html"
    api.set_share(False)
    assert C.read_settings(tmp_path)["share"]["enabled"] is True          # (refused)
    api._window.url = "https://goldfang.gg.evil.com/app.html"
    assert api.install_addon() is None


def test_while_updating_the_window_says_what_its_doing(api, tmp_path):
    # (2026-11-29: a first run spent ~25 minutes on the levelling route with only "Updating..." to show)
    (tmp_path / "work").mkdir(exist_ok=True)
    log = tmp_path / "work" / "pipeline.log"
    log.write_text("\n===== 2026-11-29 01:35:00 (companion) =====\nrun 3\nfiles (client X, account Y):\n  Goldfang.lua: unchanged\n",
                   encoding="utf-8")
    assert C.stage_words(tmp_path) == "Reading your game's saved files"
    with open(log, "a", encoding="utf-8") as fh:
        fh.write("prices: the PvP ruleset's auction house is 113\n")
    assert C.stage_words(tmp_path) == "Looking up item names"
    with open(log, "a", encoding="utf-8") as fh:
        fh.write("report: C:/x/weekly.html\n")
    assert C.stage_words(tmp_path).endswith("(the first time takes up to half an hour)")
    (tmp_path / "work" / "route_cache").mkdir()
    (tmp_path / "work" / "route_cache" / "route_abc.json").write_text("{}")
    assert C.stage_words(tmp_path) == "Building your guide and leveling route"
    api._tray.busy.acquire()
    assert api.state()["stage"] == "Building your guide and leveling route"


def test_notifications_can_be_turned_off(api, tmp_path):
    # (2026-12-12, the owner: "can we also add something to hide notifications from the companion app?")
    shown = []

    class Icon:
        def notify(self, text, title):
            shown.append(text)
    tray = api._tray
    tray.icon = Icon()
    assert api.state()["notifications"] is True
    tray.notify("Goldfang", "one")
    api.set_notifications(False)
    assert api.state()["notifications"] is False and tray.notifications() is False
    tray.notify("Goldfang", "two")
    tray.toggle_notifications()                 # (the tray menu's "Show notifications")
    tray.notify("Goldfang", "three")
    assert shown == ["one", "three"]
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    assert 'id="notify"' in page and "set_notifications" in page


# ------------------------------------------------------------- 2026-12-15, the companion review's first five minutes

def _setup_at(tmp_path, t, fresh, seen=None):
    (tmp_path / "data").mkdir(exist_ok=True)
    c = {"setup": t, "fresh_addon": fresh}
    if seen:
        c["done_seen"] = seen
    (tmp_path / "data" / "companion.json").write_text(json.dumps(c), encoding="utf-8")


def _ran(tmp_path, t, ok=True):
    (tmp_path / "work").mkdir(exist_ok=True)
    (tmp_path / "work" / "companion-run.json").write_text(json.dumps({"t": t, "ok": ok, "note": ""}), encoding="utf-8")


def test_after_setup_the_window_says_the_one_thing_left_to_do_in_the_game(api, tmp_path):
    import time
    now = int(time.time())
    _setup_at(tmp_path, now - 300, fresh=True)
    assert C.done_words(tmp_path) == ""                                    # (the first update hasn't finished)
    _ran(tmp_path, now - 60)
    w = api.state()["done"]
    assert w.startswith("Your first plan is ready. Close World of Warcraft if it's open and start it again")
    # (no character read yet: the one step left, not "ready" over a red line, 2026-12-19)
    assert C.done_words(tmp_path, 0).startswith("One step left: start World of Warcraft")
    _setup_at(tmp_path, now - 300, fresh=False)                             # (the addon was there: a /reload does)
    assert "type /reload" in C.done_words(tmp_path)
    api.close_done()
    assert api.state()["done"] == ""
    _setup_at(tmp_path, now - 4 * 86400, fresh=False)                       # (days on: not any more)
    assert C.done_words(tmp_path) == ""
    _setup_at(tmp_path, now - 300, fresh=False)
    _ran(tmp_path, now - 60, ok=False)                                      # (a failed run: not done)
    assert C.done_words(tmp_path) == ""


def test_setup_knows_when_the_addon_is_new_to_the_game(api, tmp_path, monkeypatch):
    wow = _wow(tmp_path)
    api._tray.start_loop = lambda: None
    monkeypatch.setattr(api, "install_addon", lambda: {"ok": True, "msg": ""})
    assert api.finish_setup({"wow": str(wow), "install": True, "startup": False})["ok"]
    assert json.loads((tmp_path / "data" / "companion.json").read_text())["fresh_addon"] is True
    (wow / "_forever_" / "Interface" / "AddOns" / "Goldfang").mkdir()
    assert api.finish_setup({"wow": str(wow), "install": True, "startup": False})["ok"]
    assert json.loads((tmp_path / "data" / "companion.json").read_text())["fresh_addon"] is False


def test_a_newer_addon_whose_data_still_goes_in_is_a_note_not_a_problem(api, tmp_path):
    (tmp_path / "work").mkdir(exist_ok=True)
    m = {"addon": "0.29.95", "companion": "0.29.94", "mismatch": "addon newer", "write": ["data", "prices"],
         "kept": {"quests": "newer", "guide": "newer"}}
    (tmp_path / "work" / "addon-match.json").write_text(json.dumps(m), encoding="utf-8")
    from wowgold.addon import MATCH_FILE
    (tmp_path / "work" / MATCH_FILE).write_text(json.dumps(m), encoding="utf-8")
    note, serious = C.match_note(tmp_path)
    assert not serious and "Prices and plans still reach the game" in note and note.endswith("Get beta builds to match it.")
    s = api.state()
    assert s["note"] == note and s["problem"] != note
    # its data refused too (a format it can't read): a problem, as before
    (tmp_path / "work" / MATCH_FILE).write_text(json.dumps({**m, "write": []}), encoding="utf-8")
    assert C.match_note(tmp_path)[1] is True
    # an older addon: a problem the player can fix
    (tmp_path / "work" / MATCH_FILE).write_text(json.dumps({**m, "mismatch": "addon older"}), encoding="utf-8")
    assert C.match_note(tmp_path)[1] is True


def test_the_half_hour_note_only_when_the_route_is_planned_here(tmp_path, monkeypatch):
    log = tmp_path / "work" / "pipeline.log"
    log.parent.mkdir(parents=True)
    log.write_text("\n===== 2026-12-15 01:35:00 (companion) =====\nreport: C:/x/weekly.html\n", encoding="utf-8")
    monkeypatch.setattr(C, "_route_ships", lambda: True)
    assert C.stage_words(tmp_path) == "Building your guide and leveling route"


def test_the_window_says_which_account_is_read(api, tmp_path, monkeypatch):
    wow = _wow(tmp_path)
    for name, age in (("111#1", 100), ("222#1", 10)):
        sv = wow / "_forever_" / "WTF" / "Account" / name / "SavedVariables"
        sv.mkdir(parents=True)
        import os
        import time
        os.utime(sv, (time.time() - age, time.time() - age))
    C.write_settings(tmp_path, {"install_dir": str(wow)})
    assert api.state()["account"] == {"name": "222#1", "count": 2, "fixed": False}


def test_the_game_is_found_from_battlenets_record_and_on_any_drive(tmp_path, monkeypatch):
    from wowgold import paths as P
    db = tmp_path / "product.db"
    db.write_bytes(b"\x0a\x12wow\x1a\x2bE:\\Spiele\\World of Warcraft\x00\x10stuff E:/Spiele/World of Warcraft")
    assert P._battlenet_dirs(db) == [Path(r"E:\Spiele\World of Warcraft")]
    wow = _wow(tmp_path)
    monkeypatch.setattr(P, "_registry_install_dirs", lambda: [])
    monkeypatch.setattr(P, "_battlenet_dirs", lambda path=None: [])
    monkeypatch.setattr(P, "_COMMON", [])
    monkeypatch.setattr(P, "_drives", lambda: [str(tmp_path) + "\\"])
    monkeypatch.setattr(P, "_UNDER_DRIVE", ("World of Warcraft",))
    assert P.find_forever_client(None) == wow / "_forever_"


def test_the_last_setup_page_and_the_installer_ask_once(tmp_path):
    html = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    assert "log in to the game once" not in html and 'id="donecard"' in html and 'id="matchget"' in html
    iss = (ROOT / "tools" / "companion.iss").read_text(encoding="utf-8")
    assert "DisableWelcomePage=yes" in iss and "\n[Tasks]" not in iss and "Tasks: startup" not in iss


def test_the_status_line_says_what_is_true_not_always_up_to_date():
    """2026-12-19, the companion review: "Prices and plans up to date" showed before any update and with prices a day
    old. Now: a problem, setup's one step left, waiting for the first update, amber when old, green when fresh"""
    import time
    now = time.time()
    assert C.status_line({"problem": "The drive is full."}) == ("bad", "The drive is full.")
    assert C.status_line({"setup": True, "characters": 0, "last_run": now})[0] == "next"
    assert C.status_line({"setup": True, "characters": 2, "last_run": None}) == ("wait", "Getting your first prices and plan ready.")
    lvl, words = C.status_line({"setup": True, "characters": 2, "last_run": now - 60, "prices_age": 26 * 3600})
    assert lvl == "stale" and words.startswith("Prices are 26 hours old")
    assert C.status_line({"setup": True, "characters": 2, "last_run": now - 8 * 3600, "prices_age": 600})[0] == "stale"
    assert C.status_line({"setup": True, "characters": 2, "last_run": now - 60, "prices_age": 1800})[0] == "ok"


def test_report_a_problem_shows_every_line_and_takes_out_names_and_folders(api, tmp_path, monkeypatch):
    """2026-12-19, the owner: "yes do the report a problem button": the player's words and the companion's own lines
    (version, what the window says, the newest log lines), sent only on Send, with character names, folder paths and the
    Windows user name taken out; a refusal gives the text to post on Discord"""
    from wowgold import share as S
    from wowgold.db import connect
    from wowgold.pipeline import load_config
    monkeypatch.setenv("USERNAME", "Jane Doe")
    con = connect(tmp_path / load_config(tmp_path)["db_path"])
    con.execute("INSERT INTO addon_characters (character, level, region) VALUES ('Tarn Ember', 34, 'us')")
    con.commit()
    con.close()
    (tmp_path / "work").mkdir(exist_ok=True)
    (tmp_path / "work" / "pipeline.log").write_text(
        "run started\nexport: Tarn Ember's plan written to C:\\Users\\Jane Doe\\Games\\WTF\\Account\\X\\Data.lua\n"
        "PermissionError: [WinError 5] Access is denied\n", encoding="utf-8")
    text = api.report_preview("Tarn's plan didn't show up")["text"]
    assert text.startswith("Companion: <character>'s plan didn't show up")
    assert "companion " in text and "-- pipeline.log" in text and "PermissionError" in text
    assert "Tarn" not in text and "Jane" not in text and "Users" not in text
    sent = []
    monkeypatch.setattr(S, "send_problem", lambda r, root=None, server=None: sent.append(r) or {"ok": True})
    assert api.send_report("it broke")["ok"] and sent[0]["kind"] == "bug" and len(sent[0]["ctx"]) <= 80
    import urllib.error

    def refused(*a, **k):
        raise urllib.error.HTTPError("u", 429, "x", {}, None)
    monkeypatch.setattr(S, "send_problem", refused)
    r = api.send_report("it broke")
    assert not r["ok"] and "Discord" in r["msg"] and r["copy"].startswith("Companion: it broke")
    # the server takes it as a report written in game
    from server.app import validate_report
    assert validate_report(sent[0])["what"].startswith("Companion: it broke")


def test_disk_space_keeps_a_week_of_copies_and_3_backups_and_frees_up_now(api, tmp_path):
    """2026-12-19, the owner: "yes do ... disk cap" (4.9 GB here): a week of the game files' copies, 3 backups, no
    installer already installed; Settings measures the folder and Free up space does it now"""
    import datetime as dt
    import os
    from wowgold import pipeline
    assert pipeline.DEFAULTS["keep_raw_days"] == 7 and pipeline.DEFAULTS["keep_backups"] == 3
    raw = tmp_path / "work" / "raw"
    for days in (1, 10):
        d = raw / (dt.datetime.now() - dt.timedelta(days=days)).strftime("%Y%m%d-%H%M%S")
        d.mkdir(parents=True)
        (d / "x.lua").write_bytes(b"x" * 1000)
    bk = tmp_path / "data" / "backups"
    bk.mkdir(parents=True)
    for i in range(6):
        (bk / f"wowgold-2026-12-{10 + i:02d}.sqlite.gz").write_bytes(b"y" * 1000)
    up = tmp_path / "work" / "updates"
    up.mkdir(parents=True)
    (up / "GoldfangCompanionSetup-0.0.1.exe").write_bytes(b"z" * 1000)
    (up / "GoldfangCompanionSetup-99.0.0.exe").write_bytes(b"z" * 1000)   # (a newer one, not installed yet: kept)
    before = api.disk_use()
    assert before["bytes"] >= 10_000 and before["parts"]["backups"] == 6000
    r = api.free_space()
    assert r["ok"] and r["parts"]["backups"] == 3000 and r["parts"]["game file copies"] == 1000
    assert sorted(p.name for p in up.iterdir()) == ["GoldfangCompanionSetup-99.0.0.exe"]
    assert len(os.listdir(raw)) == 1
    # an update running: not now
    api._tray.busy.acquire()
    try:
        assert not api.free_space()["ok"]
    finally:
        api._tray.busy.release()
    page = (Path(C.__file__).parent / "ui" / "app.html").read_text(encoding="utf-8")
    assert 'id="reportsend"' in page and 'id="freespace"' in page and 'id="reportthis"' in page


def test_your_week_is_worked_out_once_when_no_update_has_written_it(api, tmp_path, monkeypatch):
    """2026-12-19, the owner: "I dont see the dashboards in the app": a companion that just updated had no Your week
    till its next update. Now the window's first look works it out from this PC's own records"""
    from wowgold import addon as W
    calls = []
    monkeypatch.setattr(W, "write_your_week", lambda root, con, data: calls.append(root))
    from wowgold.db import connect
    from wowgold.pipeline import load_config
    connect(tmp_path / load_config(tmp_path)["db_path"]).close()      # (a database with play in it)
    import time
    api.state()
    for _ in range(50):
        if calls:
            break
        time.sleep(0.05)
    api.state()
    assert calls == [tmp_path]


def test_no_prices_yet_says_why(api):
    """(2026-12-20, the companion review: "none yet" gave no reason) before any character is known, log in once"""
    s = api.state()
    assert s["prices_age"] is None
    assert s["prices_why"] == "Log in to the game once so Goldfang knows your region."


def test_the_first_close_to_the_tray_is_told_once(tmp_path):
    said = []

    class T:
        def notify(self, title, text):
            said.append(text)
    assert C.first_close(tmp_path, T()) is True
    assert C.first_close(tmp_path, T()) is False
    assert said == [C.CLOSE_NOTE] and "still running in the tray" in said[0]


def test_finish_says_what_it_is_doing():
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    assert "Installing the addon…" in page and 'id="priceswhy"' in page
    assert "after every play session" in page


# ------------------------------------------------------------- 2026-12-20, the owner: "the companion app is behind in
# quality, UX, and UI ... I'm also not keen on having to scroll for everything"

def test_the_window_is_wide_with_a_menu_and_a_page_for_each_job():
    assert C.WINDOW[0] > C.WINDOW[1] and C.WINDOW_MIN[0] <= C.WINDOW[0] and C.WINDOW_MIN[1] <= C.WINDOW[1]
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    pages = re.findall(r'<button data-p="(\w+)"', page)
    assert pages == ["overview", "week", "alerts", "sharing", "account", "updates", "settings", "help"]
    assert all(f'<section id="{p}" class="page' in page for p in pages)
    # (the settings that were one long page are spread over the pages, every one still there)
    for i in ("share2", "parts2", "bnetin", "movecode", "movego", "newkey", "autoupdate", "early", "earlybox", "updnotes",
              "wow2", "reinstall", "startup2", "notify", "freespace", "datafolder", "quit", "reporttext", "reportsend"):
        assert f'id="{i}"' in page, i


def test_the_weekly_report_leaves_its_best_sellers_and_sources_for_the_window(tmp_path, monkeypatch):
    import datetime as dt
    import time
    from wowgold import analytics as A
    from wowgold import report as R
    from wowgold.db import connect
    monkeypatch.setattr(A, "USE_TSM", False)
    con = connect(tmp_path / "w.db")
    week = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    t = int(dt.datetime.combine(week, dt.time(0, 5)).timestamp())
    con.execute("INSERT INTO items (item_id, name, status) VALUES (2589, 'Linen Cloth', 200)")
    con.execute("INSERT INTO addon_outcomes (key, character, t, item_id, qty, result, money) VALUES ('k1', 'Tarn Ember', ?, 2589, 5, 'sold', 12345)", (t,))
    con.commit()
    detail = {}
    R.build(con, str(tmp_path), {}, week, detail)
    assert detail["sellers"] == [{"name": "Linen Cloth", "gold": 12345, "units": 5}]
    assert isinstance(detail["sources"], list)
    monkeypatch.setattr(R, "discover", lambda *a: type("P", (), {"addons": tmp_path})())
    R.write_weekly(tmp_path, {"db_path": "w.db", "install_dir": None, "account": None}, con=con)
    saved = json.loads((tmp_path / "work" / "week_detail.json").read_text(encoding="utf-8"))
    assert saved["sellers"][0]["name"] == "Linen Cloth" and abs(saved["at"] - time.time()) < 60


def test_the_window_shows_the_weeks_detail_only_while_it_is_fresh(api, tmp_path):
    import time
    (tmp_path / "work").mkdir(exist_ok=True)
    f = tmp_path / "work" / "week_detail.json"
    row = {"sources": [{"label": "Money picked up", "gold": 4000}], "sellers": [{"name": "Copper Bar", "gold": 900, "units": 3}]}
    f.write_text(json.dumps({"at": int(time.time()), **row}), encoding="utf-8")
    assert api.state()["week_detail"] == row
    f.write_text(json.dumps({"at": int(time.time()) - 9 * 86400, **row}), encoding="utf-8")
    assert api.state()["week_detail"] is None                    # (a report over a week old: not this week's)
    f.write_text("not json", encoding="utf-8")
    assert api.state()["week_detail"] is None


# ------------------------------------------------------------- 2026-12-22, the product review: a call that failed left its
# button greyed out for good ("Installing the addon..."), and a setting that wasn't saved said nothing

PAGE_JS = r"""
const els = {};
function el(id) {
  const c = new Set(), a = {};
  const e = { id, textContent: "", value: "", checked: false, disabled: false, style: {}, dataset: {}, children: [],
    get className() { return [...c].join(" "); }, set className(v) { c.clear(); String(v).split(" ").forEach(x => x && c.add(x)); },
    classList: { add: x => c.add(x), remove: x => c.delete(x), contains: x => c.has(x),
                 toggle: (x, on) => { on = on === undefined ? !c.has(x) : on; on ? c.add(x) : c.delete(x); } },
    addEventListener() {}, setAttribute(k, v) { a[k] = v; }, removeAttribute(k) { delete a[k]; }, attrs: a, focus() {}, scrollIntoView() {},
    append(...x) { e.children.push(...x); }, appendChild(x) { e.children.push(x); }, replaceChildren(...x) { e.children = x; },
    querySelectorAll: () => [], querySelector: () => el("q"), closest: () => el("c"), get firstChild() { return e.children[0]; } };
  return e;
}
const menu = ["overview", "settings", "help"].map(p => { const b = el("m" + p); b.dataset.p = p; return b; });
globalThis.document = { hidden: false, getElementById: id => els[id] = els[id] || el(id), createElement: () => el("new"),
  querySelector: q => els[q] = els[q] || el(q), querySelectorAll: q => q === "#menu button" ? menu : [], addEventListener() {} };
globalThis.window = globalThis; const heard = {}; globalThis.addEventListener = (k, f) => heard[k] = f; globalThis.setInterval = () => 0;
let stateFails = false;
const ST = { version: "1", setup: true, parts: [], parts_on: [], startup: true, wow_dir: "C:/x", status: "ok", wow_check: { ok: true } };
globalThis.pywebview = { api: new Proxy({}, { get: (_, k) => async () => {
  if (k === "state" && !stateFails) return ST;
  if (k === "check_folder") return { ok: true, msg: "" };
  throw new Error("boom"); } }) };
"""


def test_a_call_that_fails_says_so_and_gives_the_button_back(tmp_path):
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("needs node")
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    script = page[page.index("<script>") + 8:page.rindex("</script>")]
    check = """
(async () => {
  const out = {};
  stateFails = true; await refresh(); out.first = $("statustext").textContent; out.shown = view; stateFails = false; view = null;
  ST.setup = false; await refresh(); await $("next1").onclick(); $("next2").onclick(); await $("finish").onclick();
  out.finish = [$("finish").disabled, $("finishnote").textContent];
  ST.setup = true; view = null; await refresh(); go("settings");
  out.current = menu.filter(b => b.attrs["aria-current"]).map(b => b.dataset.p);
  $("startup2").checked = false; await $("startup2").onchange(); out.toast = $("toast").textContent; out.back = $("startup2").checked;
  await $("freespace").onclick(); out.free = $("freespace").disabled;
  $("toast").textContent = ""; await $("checkupd").onclick().catch(() => heard.unhandledrejection()); out.plain = $("toast").textContent;
  $("reporttext").value = "x"; await $("reportsend").onclick(); out.report = [$("reportsend").disabled, $("reportnote").textContent];
  console.log(JSON.stringify(out)); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
"""
    f = tmp_path / "page.js"
    f.write_text(PAGE_JS + script + check, encoding="utf-8")
    r = subprocess.run([node, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert "start it again" in got["first"] and got["shown"] == "overview"
    assert got["finish"][0] is False and "Something went wrong" in got["finish"][1]
    assert got["current"] == ["settings"]
    assert "couldn't save" in got["toast"] and got["back"] is True
    assert got["free"] is False
    assert "That didn't work" in got["plain"]   # (any other button)
    assert got["report"][0] is False and "wasn't sent" in got["report"][1]


def test_the_windows_small_text_is_readable_and_follows_windows_settings():
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    var = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", page))

    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    for ink in ("text", "muted", "faint", "gold", "ok", "warn", "bad"):   # (WCAG 2.2 AA: 4.5 to 1 for small text)
        for ground in ("bg", "rail", "card", "card-2"):
            a, b = sorted((lum(var[ink]), lum(var[ground])), reverse=True)
            assert (a + .05) / (b + .05) >= 4.5, (ink, ground)
    assert "prefers-reduced-motion" in page and "forced-colors: active" in page


def test_an_accented_game_folder_is_found_and_an_unreadable_one_doesnt_end_the_search(tmp_path, monkeypatch):
    from pathlib import Path
    from wowgold import paths as P
    db = tmp_path / "product.db"
    db.write_bytes("\x00\x12\x1eE:/Jeux d'\u00e9t\u00e9/World of Warcraft\x1a\x04enUS\x00".encode("utf-8"))
    assert P._battlenet_dirs(db) == [Path("E:\\Jeux d'\u00e9t\u00e9\\World of Warcraft")]
    shut, game = tmp_path / "shut", tmp_path / "game"
    shut.mkdir()
    (game / "_forever_").mkdir(parents=True)
    (game / "_forever_" / ".flavor.info").write_text("Product Flavor!STRING:0\nwowf\n", encoding="utf-8")
    real = Path.iterdir

    def iterdir(self):
        if self == shut:
            raise PermissionError(13, "Access is denied")
        return real(self)
    monkeypatch.setattr(Path, "iterdir", iterdir)
    monkeypatch.setattr(P, "_candidates", lambda: [shut, game])
    assert P.find_forever_client() == game / "_forever_"


@pytest.mark.parametrize("holds", ["[]", "3", '"x"', "null", "[{}]"])
def test_a_state_file_with_something_else_in_it_never_stops_the_window(tmp_path, holds, monkeypatch):
    """2026-12-22, the review: a list where a state file's fields belong left the window blank"""
    from wowgold import alerts, paths, share, updater
    monkeypatch.setattr(paths, "_candidates", lambda: [])
    monkeypatch.setattr(C, "_fill_week", lambda root: None)
    for f in ("work/plan_now", "work/your_week", "work/week_detail", "work/companion-run", "work/addon-sync", "work/update",
              "work/watchdog", "data/companion", "data/alerts", "data/house", "data/share"):
        (tmp_path / f"{f}.json").parent.mkdir(exist_ok=True)
        (tmp_path / f"{f}.json").write_text(holds, encoding="utf-8")
    s = C.Api(tmp_path, C.Tray(tmp_path)).state()
    assert s["plan_now"] is None and s["your_week"] is None and s["update"]["status"] == ""
    assert C.last_run(tmp_path) == {} and C.sync_problem(tmp_path) == "" and C.done_words(tmp_path, 1) == ""
    assert alerts.load(tmp_path) == {} and updater.load_state(tmp_path) == {}
    assert len(share.state(tmp_path)["install"]) == 24
    assert updater.save_state(tmp_path, status="x")["status"] == "x"
