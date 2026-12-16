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
    assert w.startswith("Done: your first plan is ready. Close World of Warcraft if it's open and start it again")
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
