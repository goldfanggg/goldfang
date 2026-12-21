"""The tray companion (release plan section 7): settings, schedule and the build's self-test (the tray and the setup
window need a desktop and are checked by hand)."""
import datetime as dt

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
    data = {"plan": {"flips": [{"item": 1}, {"item": 2}], "advice": {
        "Alt": {"goal": {"name": "Mount at 40", "owner": "Tarn", "target": 1_000_000, "total": 10, "rate": 0}},
        "Tarn": {"goal": {"name": "Mount at 40", "owner": "Tarn", "target": 1_000_000, "total": 400_000, "rate": 150_000},
                 "options": [{"title": "Mine copper", "gph": 120_000, "verdict": "do"},
                             {"title": "Raid farm", "gph": 900_000, "verdict": "not yet"},
                             {"title": "Skin wolves", "gph": 180_000, "verdict": "consider"}]}}}}
    p = W.plan_now(data)
    assert p["char"] == "Tarn" and p["need"] == 600_000 and p["hours"] == 4.0 and not p["ready"]
    assert p["best"] == {"title": "Skin wolves", "gph": 180_000} and p["flips"] == 2
    data["plan"]["advice"]["Tarn"]["goal"]["total"] = 1_200_000
    assert W.plan_now(data)["ready"] and W.plan_now(data)["hours"] is None
    assert W.plan_now({}) is None
    W.write_plan_now(tmp_path, data)
    assert '"Skin wolves"' in (tmp_path / "work" / "plan_now.json").read_text(encoding="utf-8")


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
