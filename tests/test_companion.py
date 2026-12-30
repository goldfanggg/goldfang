"""The tray companion (release plan section 7): settings, schedule and the build's self-test (the tray and the setup
window need a desktop and are checked by hand)."""
import datetime as dt

import pytest

from wowgold import companion as C
from wowgold import pipeline


def test_settings_round_trip_into_what_the_pipeline_reads(tmp_path):
    C.write_settings(tmp_path, {"install_dir": r"D:\Games\World of Warcraft", "share": {"enabled": True, "server": "http://x"}})
    s = C.read_settings(tmp_path)
    assert s["install_dir"] == r"D:\Games\World of Warcraft" and s["share"]["enabled"] is True
    cfg = pipeline.load_config(tmp_path)
    assert cfg["share"]["enabled"] is True and cfg["share"]["server"] == "http://x" and cfg["tsm"] == "auto"


def test_runs_at_35_past_each_hour():
    assert C.seconds_to_next_run(dt.datetime(2026, 11, 15, 10, 30)) == 300
    assert C.seconds_to_next_run(dt.datetime(2026, 11, 15, 10, 36)) == 59 * 60


def test_it_runs_once_the_game_has_saved_and_every_two_hours_with_the_game_closed():
    """2026-12-19, the owner approved: the companion runs when the game saves (log out, /reload, quit) instead of
    hourly all day: SAVE_SETTLE seconds after the save, at most once each SAVE_GAP; FALLBACK_H hours with no save"""
    t = 1_800_000_000
    last = t - 3600                                                    # (the last run, an hour ago)
    assert C.run_due(t, last, None, None) is None                      # (no save, not 2 hours yet)
    assert C.run_due(t, last, t - 5, None) is None                     # (saved 5 s ago: the game may still be writing)
    assert C.run_due(t, last, t - 30, None) == "save"
    assert C.run_due(t, last, t - 30, t - 30) is None                  # (that save was run for already)
    assert C.run_due(t, t - 120, t - 30, None) is None                 # (a run 2 minutes ago: wait for SAVE_GAP)
    assert C.run_due(t, t - 60, t - 3000, None) is None                # (a save before the last run: nothing new)
    assert C.run_due(t, t - 2 * 3600, None, None) == "fallback"
    assert C.FALLBACK_H * 3600 < __import__("wowgold.watchdog", fromlist=["x"]).STALE_H * 3600   # (no "isn't updating")


def test_the_game_save_is_read_from_every_accounts_saved_variables(tmp_path, monkeypatch):
    game = tmp_path / "World of Warcraft" / "_forever_"
    addon = game / "Interface" / "AddOns" / "Goldfang"
    addon.mkdir(parents=True)
    import wowgold.addon as W
    monkeypatch.setattr(W, "addon_dir", lambda cfg: addon)
    assert C.saved_stamp(tmp_path) is None
    for acc, t in (("111#1", 1_800_000_000), ("222#1", 1_800_000_500)):
        f = game / "WTF" / "Account" / acc / "SavedVariables" / "Goldfang.lua"
        f.parent.mkdir(parents=True)
        f.write_text("GoldfangDB = {}")
        import os
        os.utime(f, (t, t))
    assert C.saved_stamp(tmp_path) == 1_800_000_500


def test_selftest_finds_resources_and_dry_runs(tmp_path):
    r = C.selftest(tmp_path / "home")
    assert r["checks"]["addon"] and r["checks"]["test client"] and r["checks"]["events"] and r["checks"]["dry run"], r
    assert (tmp_path / "home" / "selftest.json").is_file()


def test_setup_window_and_tray_menu_build(tmp_path, monkeypatch):
    import tkinter as tk
    import pytest
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    monkeypatch.setattr(tk.Tk, "mainloop", lambda self: self.destroy())   # build it, then close at once
    assert C.setup_window(tmp_path) is False                              # nothing saved
    import pystray
    tray = C.Tray(tmp_path)
    tray.stop.set()                                                       # no hourly run from the test
    # ...nor the first one: it ran the whole companion in a background thread that outlived the tests and wrote to the
    # screen as Python shut down ("Fatal Python error: _enter_buffered_busy", 2026-11-28)
    tray.run_now = lambda *a, **k: None
    monkeypatch.setattr(pystray.Icon, "run", lambda self, *a, **k: None)
    tray.main()                                                           # icon and menu built, not shown
    assert tray.icon.menu is not None and tray.sharing() is False
    tray.toggle_share()
    assert tray.sharing() is True


def test_your_plan_now_names_the_best_gold_an_hour_the_flips_and_the_hours_to_the_goal(tmp_path):
    """2026-12-19, the owner approved: the companion's window shows your plan now (best gold an hour, flips waiting,
    mount in hours), from the data each update writes (addon.plan_now)"""
    from wowgold import addon as W
    data = {"plan": {"flips": {"at": 1, "list": [{"item": 1}, {"item": 2}], "hold": [{"item": 3}]}, "advice": {
        "Alt": {"goal": {"name": "Mount at 40", "owner": "Tarn", "target": 1_000_000, "total": 10, "rate": 0}},
        "Tarn": {"goal": {"name": "Mount at 40", "owner": "Tarn", "target": 1_000_000, "total": 400_000, "rate": 150_000},
                 "options": [{"title": "Mine copper", "gph": 120_000, "verdict": "do"},
                             {"title": "Raid farm", "gph": 900_000, "verdict": "not yet"},
                             {"title": "Skin wolves", "gph": 180_000, "verdict": "consider"}]}}}}
    p = W.plan_now(data)
    assert p["char"] == "Tarn" and p["need"] == 600_000 and p["hours"] == 4.0 and not p["ready"]
    assert p["best"] == {"title": "Skin wolves", "gph": 180_000} and p["flips"] == 2
    # (a mob farm that pays more, as the game's "Worth grinding" says; not one whose market is full)
    data["plan"]["mobFarms"] = {"Tarn": {"measured": [], "try": [
        {"name": "Winterfall Ursa", "zone": "Winterspring", "gph": 200_000}, {"name": "Boar", "gph": 900_000, "market": {"saturated": True}}]}}
    assert W.plan_now(data)["best"] == {"title": "Farm Winterfall Ursa in Winterspring", "gph": 200_000}
    del data["plan"]["mobFarms"]
    # (with the pace measured: what you'd have by the goal's level, as the game says it. 2026-12-23, "104g to go, about 123
    # hours", with level 40 ~47 hours off)
    data["plan"]["advice"]["Tarn"]["goal"].update(level=30, goalLevel=40, projected=900_000)
    p = W.plan_now(data)
    assert (p["need"], p["hours"], p["level"], p["short"]) == (600_000, None, 40, 100_000)
    data["plan"]["advice"]["Tarn"]["goal"]["total"] = 1_200_000
    assert W.plan_now(data)["ready"] and W.plan_now(data)["hours"] is None
    # (past 40 on foot: riding first, as the game says. 2026-12-23, "Epic mount at 60, 894g to go" beside "16g of 100g for riding")
    data["plan"]["advice"]["Tarn"]["goal"].update(name="Epic mount at 60", target=10_000_000, level=42, goalLevel=60, gold=160_000)
    p = W.plan_now(data, {"Tarn"})
    assert (p["goal"], p["need"], p["ready"]) == ("Riding and your first mount", 840_000, False)
    assert W.plan_now(data)["goal"] == "Epic mount at 60"
    # (the mount bought: nothing left to save for, whatever gold is left. 2026-12-24)
    data["plan"]["advice"]["Tarn"]["goal"]["bought"] = True
    assert (W.plan_now(data)["need"], W.plan_now(data)["bought"]) == (0, True)
    del data["plan"]["advice"]["Tarn"]["goal"]["bought"]
    assert W.plan_now({}) is None
    W.write_plan_now(tmp_path, data)
    assert '"Skin wolves"' in (tmp_path / "work" / "plan_now.json").read_text(encoding="utf-8")


def test_your_plan_now_is_the_character_you_last_played(tmp_path):
    """2026-12-26, the owner: "this shows my plan for my pve char and not my pvp char which I've been playing more recently":
    the window, the tray and Your week took the Normal ruleset's plan whenever there was one"""
    import sqlite3
    from wowgold import addon as W
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE addon_characters (character, ruleset, realm)")
    con.execute("CREATE TABLE addon_sessions (character, start, stop, field_seconds)")
    con.executemany("INSERT INTO addon_characters VALUES (?, ?, '')",
                    [("Tarn", "Normal"), ("Lira", "PvP"), ("Oro", "PvP"), ("Bank Ember", "Normal")])

    def adv(owner, gph):
        return {"goal": {"name": "Mount at 40", "owner": owner, "target": 1_000_000, "total": 0, "rate": 0},
                "options": [{"title": f"Pays {gph}", "gph": gph, "verdict": "do"}]}
    sets = {"Normal": {"plan": {"advice": {"Tarn": adv("Tarn", 5), "Bank Ember": adv("Tarn", 1)}}},
            "PvP": {"plan": {"advice": {"Lira": adv("Lira", 7), "Oro": adv("Lira", 3)}}}}
    assert W.playing_now(con, sets) == (sets["Normal"], None)                       # (no play recorded)
    con.execute("INSERT INTO addon_sessions VALUES ('Lira', 50, 60, NULL)")
    assert W.playing_now(con, sets) == (sets["PvP"], None)                          # (logged in, not out in the world)
    con.execute("INSERT INTO addon_sessions VALUES ('Tarn', 100, 900, 700)")
    assert W.playing_now(con, sets) == (sets["Normal"], "Tarn")
    con.execute("INSERT INTO addon_sessions VALUES ('Lira', 1000, 1900, 700)")
    con.execute("INSERT INTO addon_sessions VALUES ('Bank Ember', 2000, 2090, 5)")  # (a bank character's mail)
    con.execute("INSERT INTO addon_sessions VALUES ('Gone', 2100, 2900, 700)")      # (forgotten in game: in no plan)
    data, who = W.playing_now(con, sets)
    assert who == "Lira" and data is sets["PvP"]
    p = W.plan_now(data, (), who)
    assert (p["char"], p["goal"], p["best"]["gph"]) == ("Lira", "Mount at 40", 7)
    con.execute("INSERT INTO addon_sessions VALUES ('Oro', 3000, 3900, 700)")       # (another there: the goal is still Lira's)
    data, who = W.playing_now(con, sets)
    p = W.plan_now(data, (), who)
    assert (p["char"], p["goal"], p["best"]["gph"]) == ("Oro", "Mount at 40 for Lira", 3)


def test_an_error_nothing_caught_goes_in_the_crash_log_and_the_window_says_so(tmp_path):
    """2026-12-19, the owner approved a crash log: kept on this PC (work/crash.log), the newest CRASH_MAX bytes, and the
    window says so for CRASH_DAYS"""
    import sys, time
    assert C.last_crash(tmp_path) is None
    try:
        raise ValueError("the plan file is broken")
    except ValueError:
        C.note_crash(tmp_path, *sys.exc_info(), "thread run")
    log = (tmp_path / "work" / "crash.log").read_text(encoding="utf-8")
    assert log.startswith("== ") and "thread run" in log and "Traceback" in log
    c = C.last_crash(tmp_path)
    assert c["what"] == "ValueError: the plan file is broken" and abs(c["t"] - time.time()) < 5
    assert C.last_crash(tmp_path, now=time.time() + 4 * 86400) is None
    for _ in range(400):                                                   # (the newest kept, cut at an entry)
        C.note_crash(tmp_path, ValueError, ValueError("x" * 600), None, "main")
    log = (tmp_path / "work" / "crash.log").read_text(encoding="utf-8")
    assert len(log) <= C.CRASH_MAX and log.startswith("== ")


# ------------------------------------------------------------- 2026-12-22, the product review: settings that can't be lost,
# and an update loop one error doesn't end

def test_settings_survive_a_full_disk_an_emptied_file_and_a_bad_line(tmp_path, monkeypatch):
    import os
    from wowgold import settingsfile as F
    C.write_settings(tmp_path, {"install_dir": "D:\\WoW", "auto_update": False, "share": {"enabled": True}})
    s = C.read_settings(tmp_path)
    # the disk full while it's written: the file as it was
    real = os.fsync
    monkeypatch.setattr(F.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(OSError):
        C.write_settings(tmp_path, {**s, "notifications": False})
    monkeypatch.setattr(F.os, "fsync", real)
    assert C.read_settings(tmp_path) == s
    # emptied by a power cut (an older companion's way of writing it): the copy kept beside it
    C.write_settings(tmp_path, {**s, "notifications": False})
    for nothing in ("", "\0\0\0\0"):
        (tmp_path / "wowgold.toml").write_text(nothing)
        assert C.read_settings(tmp_path) == s
    # held for a moment by another program: read once it lets go, not taken for no settings at all
    C.write_settings(tmp_path, s)
    real_read, held = F.Path.read_text, [2]

    def busy(self, *a, **k):
        if self.name == "wowgold.toml" and held[0]:
            held[0] -= 1
            raise PermissionError(13, "in use")
        return real_read(self, *a, **k)
    monkeypatch.setattr(F.Path, "read_text", busy)
    assert C.read_settings(tmp_path) == s and held == [0]
    monkeypatch.setattr(F.Path, "read_text", real_read)
    # a path typed in by hand, and a line that says nothing: the rest still counts, for the updates too, and the next
    # save keeps it all, with the file as it was beside it
    (tmp_path / "wowgold.toml").write_text('install_dir = "C:\\Games\\World of Warcraft"\nauto_update = false\nnonsense\n\n[share]\nenabled = true\n')
    from wowgold.pipeline import load_config
    assert load_config(tmp_path)["install_dir"] == "C:\\Games\\World of Warcraft"
    s = C.read_settings(tmp_path)
    s["notifications"] = False
    C.write_settings(tmp_path, s)
    assert C.read_settings(tmp_path) == {"install_dir": "C:\\Games\\World of Warcraft", "auto_update": False, "notifications": False,
                                         "share": {"enabled": True}}
    assert "nonsense" in (tmp_path / "wowgold.toml.broken").read_text()
    C.write_settings(tmp_path, {"prices": {"houses": [114, 115]}})
    assert C.read_settings(tmp_path) == {"prices": {"houses": [114, 115]}}


def test_an_error_doesnt_end_the_updates(tmp_path, monkeypatch):
    import threading
    tray, runs = C.Tray(tmp_path), []
    monkeypatch.setattr(C, "TICK", 0.01)
    monkeypatch.setattr(C, "AFTER_ERROR", 0.01)
    monkeypatch.setattr(C, "saved_stamp", lambda root: None)

    def run():
        runs.append(1)
        if len(runs) >= 3:
            tray.stop.set()
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(tray, "run_now", run)
    t = threading.Thread(target=tray.loop, daemon=True)
    t.start()
    t.join(10)
    assert len(runs) == 3 and not t.is_alive()
    assert "No space left" in (tmp_path / "work" / "crash.log").read_text()


def test_no_alerts_between_a_save_and_the_run_that_reads_it(tmp_path, monkeypatch):
    """your auctions are as they were before the save till then: one you had since reposted lower "undercut" the old one"""
    import threading
    import time
    from wowgold import alerts as AL
    now, looks = time.time(), []
    monkeypatch.setattr(C, "TICK", 0.01)
    monkeypatch.setattr(AL, "due", lambda *a: True)
    for stamp, looked in ((now - 5, False), (now - 900, True)):         # (the last run began 5 minutes ago)
        tray = C.Tray(tmp_path)
        tray.began, ticks = now - 300, []
        monkeypatch.setattr(tray, "stale", lambda: False)
        monkeypatch.setattr(tray, "run_now", lambda: None)
        monkeypatch.setattr(tray, "check_prices", lambda: looks.append(1))

        def saved(root, s=stamp, tray=tray, ticks=ticks):
            ticks.append(1)
            if len(ticks) > 5:
                tray.stop.set()
            return s
        monkeypatch.setattr(C, "saved_stamp", saved)
        threading.Thread(target=tray.loop, daemon=True).start()
        assert tray.stop.wait(10)
        time.sleep(0.05)
        assert bool(looks) is looked


def test_a_save_during_a_run_and_a_clock_set_back_get_a_run(tmp_path):
    now = 1_800_000_000
    began, saved = now - 700, now - 660
    assert C.run_due(now, began, saved, saved - 5000) == "save"        # (saved after the run began reading)
    assert C.run_due(now, now + 86400, None, None) == "fallback"       # (the last run is "tomorrow")
    import os
    import time
    log = tmp_path / "work" / "pipeline.log"
    log.parent.mkdir()
    log.write_text("x")
    tray = C.Tray(tmp_path)
    assert tray.stale() is False
    os.utime(log, (time.time() + 86400,) * 2)
    assert tray.stale() is True


def test_no_alarm_about_prices_a_player_never_gets_from_blizzard(tmp_path, monkeypatch):
    """a player's companion has the price feed, never a snapshot of its own: "No new auction prices for a while", then
    "back to normal", came over and over"""
    import sqlite3
    import time
    from wowgold import watchdog as W
    now, db = int(time.time()), tmp_path / "x.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE runs(run_id INTEGER PRIMARY KEY, started_at INT, status TEXT, notes TEXT)")
    con.execute("CREATE TABLE ah_snapshots(fetched_at INT)")
    con.execute("INSERT INTO runs(started_at, status, notes) VALUES (?, 'ok', ?)", (now - 60, "{'files': 'ok'}"))
    con.commit()
    con.close()
    assert W.problems(db, now, own_prices=False) == []
    assert [p["key"] for p in W.problems(db, now)] == ["noah"]         # (a PC that fetches its own: still said)
