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
