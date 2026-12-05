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
