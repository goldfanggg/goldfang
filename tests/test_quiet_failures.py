"""Failures a player never heard of, and what grew without end (2026-12-22 review): a save file that can't be read, an
installer that starts and fails, a full drive or damaged database, years of scans and bag snapshots."""
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from wowgold import companion as C
from wowgold import db as D
from wowgold import pipeline as P
from wowgold import updater as UP
from tests.test_addon_lua import load_addon


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    return C.Api(tmp_path, C.Tray(tmp_path))


class Paths:
    def __init__(self, folder):
        self.folder, self.appdata = folder, folder / "none.lua"

    def sv(self, name):
        return self.folder / name


def test_a_save_file_unread_three_runs_in_a_row_is_said(api, tmp_path):
    sv = tmp_path / "sv"
    sv.mkdir()
    con = D.connect(tmp_path / "data" / "wowgold.sqlite")

    def run(n, text):
        (sv / "Goldfang.lua").write_text(text, encoding="utf-8")
        con.execute("INSERT INTO runs(run_id, started_at) VALUES (?, 0)", (n,))
        P.note_unreadable(tmp_path, P.step_files(con, n, Paths(sv), tmp_path / "raw" / str(n), lambda m: None))
    cut = 'GoldfangDB = {\n["sessions"] = {\n{ ["start"] = 1, ["char"] = "A'
    for n in (1, 2):
        run(n, cut)
    assert C.unreadable_problem(tmp_path) == ""     # (one or two: the game may be writing it)
    run(3, cut)
    said = C.unreadable_problem(tmp_path)
    assert "can't read its saved file" in said
    C.save_last_run(tmp_path, True)
    st = api.state()
    assert st["status"] == "bad" and st["problem"] == said
    assert said[:60] in json.dumps(api.report_preview(""))
    run(4, "GoldfangDB = {}\n")
    assert C.unreadable_problem(tmp_path) == ""


def test_an_installer_that_starts_and_fails_is_tried_three_times(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(C, "release_instance", lambda: None)
    monkeypatch.setattr(C, "_version", lambda: "0.1.0")
    started = []
    monkeypatch.setattr(UP, "check_track", lambda *a, **k: {"version": "0.2.0", "sha256": "0" * 64, "notes": ""})
    monkeypatch.setattr(UP, "download", lambda m, folder: folder / "setup.exe")
    monkeypatch.setattr(UP, "install", lambda setup, **k: started.append(setup))
    for _ in range(5):                  # five starts of the program, still on the old version each time
        C.settle_update(tmp_path)
        tray = C.Tray(tmp_path)
        tray.quit = lambda *a, **k: None
        tray.notify = lambda *a: None
        tray.maybe_update()
    assert len(started) == 3
    words = C.update_words(UP.load_state(tmp_path))
    assert "three times" in words and "goldfang.gg/download.html" in words
    monkeypatch.setattr(C, "_version", lambda: "0.2.0")   # (installed by hand)
    assert C.update_words(UP.load_state(tmp_path)) == ""


def test_the_update_that_worked_is_not_a_failed_try(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_version", lambda: "0.2.0")
    UP.save_state(tmp_path, status="installing", latest="0.2.0", failed_version="0.2.0", fails=2)
    C.settle_update(tmp_path)
    s = UP.load_state(tmp_path)
    assert s["status"] == "current" and not s["fails"]


def test_a_failed_update_says_why_and_the_report_has_it_masked(api, tmp_path, monkeypatch):
    monkeypatch.setenv("USERNAME", "Janedoe")
    monkeypatch.setattr(C, "_version", lambda: "0.1.0")
    state = dict(status="error", latest="0.2.0")
    for stage, error, sign in (
            ("check", "URLError: <urlopen error getaddrinfo failed>", "internet"),
            ("download", "OSError: [Errno 28] No space left on device", "drive is full"),
            ("install", "PermissionError: [WinError 5] Access is denied: 'C:\\\\Users\\\\Janedoe\\\\x.exe'", "antivirus"),
            ("check", "ValueError: the update information isn't signed by Goldfang", "safety check")):
        assert sign in C.update_words({**state, "stage": stage, "error": error}), error
    UP.save_state(tmp_path, stage="install", error="PermissionError: C:\\Users\\Janedoe\\work\\x.exe", **state)
    text = api.report_preview("")["text"]
    assert "PermissionError" in text and "Janedoe" not in text
    assert api.state()["update"]["problem"]
    page = (Path(C.__file__).parent / "ui" / "app.html").read_text(encoding="utf-8")
    assert "Couldn't check just now" not in page and "updwhytext" in page and "u.problem" in page


def test_a_full_drive_is_said_and_the_old_good_status_does_not_stay(api, tmp_path, monkeypatch):
    C.save_last_run(tmp_path, True)

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    import builtins
    real_open, real_write = builtins.open, Path.write_text
    monkeypatch.setattr(C, "open", lambda p, *a, **k: full() if str(p).endswith("pipeline.log") else real_open(p, *a, **k),
                        raising=False)
    monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: full())
    monkeypatch.setattr(C, "check_alerts", lambda root: [])
    api._tray.maybe_update = lambda: None
    api._tray.run_now()
    monkeypatch.setattr(Path, "write_text", real_write)
    st = api.state()
    assert st["status"] == "bad" and "is full" in st["problem"]


def test_a_damaged_database_is_said(api, tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "wowgold.sqlite").write_bytes(b"not a database at all, " * 200)
    monkeypatch.setattr(P, "project_root", lambda: tmp_path)
    api._tray.maybe_update = lambda: None
    api._tray.run_now()
    st = api.state()
    assert st["status"] == "bad" and "database is damaged" in st["problem"]


def test_a_damaged_database_goes_back_to_its_newest_sound_backup(api, tmp_path, monkeypatch):
    # 2026-12-22, a review: the message had players start again empty, with days of backups beside it
    from wowgold import backup as B
    db, dest = tmp_path / "data" / "wowgold.sqlite", tmp_path / "data" / "backups"
    con = D.connect(db)
    con.execute("INSERT INTO runs(run_id, started_at) VALUES (77, 0)")
    con.commit()
    con.close()
    B.daily(db, dest, today=dt.date(2026, 12, 20))
    (dest / "wowgold-2026-12-21.sqlite.gz").write_bytes(b"cut short")
    db.write_bytes(b"not a database at all, " * 200)
    tries = []
    monkeypatch.setattr(P, "main", lambda a: tries.append(1) or int(not D.connect(db).execute("SELECT 1 FROM runs WHERE run_id=77").fetchone()))
    assert C.run_pipeline(tmp_path) == 0 and len(tries) == 2 and C.LAST_FAULT == ""
    assert db.with_name("wowgold.sqlite.before-restore").read_bytes().startswith(b"not a database")
    assert "wowgold-2026-12-20.sqlite.gz was put back" in (tmp_path / "work" / "pipeline.log").read_text(encoding="utf-8")
    # a sound database that only failed is never swapped for a backup
    assert B.recover(db, dest) is None


def _two_backups(tmp_path):
    from wowgold import backup as B
    db, dest = tmp_path / "data" / "wowgold.sqlite", tmp_path / "data" / "backups"
    for day, run in ((20, 77), (21, 78)):
        con = D.connect(db)
        con.execute("INSERT INTO runs(run_id, started_at) VALUES (?, 0)", (run,))
        con.commit()
        con.close()
        B.daily(db, dest, today=dt.date(2026, 12, day))
    db.write_bytes(b"not a database at all, " * 200)
    return B, db, dest


def test_a_full_drive_is_not_a_bad_backup(tmp_path, monkeypatch):
    # 2026-12-22, a review: any error took the next, older backup, and days of history went without a word
    B, db, dest = _two_backups(tmp_path)
    monkeypatch.setattr(P, "project_root", lambda: tmp_path)
    monkeypatch.setattr(P, "main", lambda a: D.connect(db) and 0)
    real, calls = B.shutil.copyfileobj, []

    def full(*a, **k):
        calls.append(1)
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(B.shutil, "copyfileobj", full)
    assert C.run_pipeline(tmp_path) != 0 and len(calls) == 1 and C.LAST_FAULT == "restore"
    assert "couldn't be put back" in C.FAULTS["restore"][1]
    assert db.read_bytes().startswith(b"not a database") and not db.with_name("wowgold.sqlite.restoring").exists()
    monkeypatch.setattr(B.shutil, "copyfileobj", real)
    assert C.run_pipeline(tmp_path) == 0 and C.LAST_FAULT == ""
    con = D.connect(db)
    assert con.execute("SELECT COUNT(*) FROM runs WHERE run_id=78").fetchone()[0] == 1   # (the newest one)
    con.close()


def test_a_backup_holding_no_database_is_passed_over(tmp_path):
    import gzip
    B, db, dest = _two_backups(tmp_path)
    (dest / "wowgold-2026-12-22.sqlite.gz").write_bytes(gzip.compress(b"well packed, but no database " * 300))
    assert B.recover(db, dest).name == "wowgold-2026-12-21.sqlite.gz"


def test_the_database_stays_when_the_backup_cant_take_its_place(tmp_path, monkeypatch):
    B, db, dest = _two_backups(tmp_path)
    real = type(db).replace

    def busy(self, to):
        if self.name.endswith(".restoring"):
            raise PermissionError(32, "in use")
        return real(self, to)
    monkeypatch.setattr(type(db), "replace", busy)
    with pytest.raises(PermissionError):
        B.recover(db, dest)
    assert db.read_bytes().startswith(b"not a database")


def test_history_over_30_days_keeps_one_a_day_and_loses_no_figure(tmp_path):
    con = D.connect(tmp_path / "db.sqlite")
    noon = int(dt.datetime.now().replace(hour=12, minute=0, second=0, microsecond=0).timestamp())
    for ago in (60, 45, 31, 5):
        for n in range(3):
            t = noon - ago * 86400 + n * 600
            con.execute("INSERT INTO addon_scans (t, item_id, min, qty) VALUES (?, 1, ?, 1)", (t, 100 + n))
            if n == 0:
                con.execute("INSERT INTO addon_scans (t, item_id, min, qty) VALUES (?, 2, 7, 1)", (t,))
            for who in ("A", "B"):
                con.execute("INSERT INTO inventory_snapshots VALUES (?,?,'bags',1,?)", (who, t, 10 * n + ago))
                con.execute("INSERT INTO inventory_snapshots VALUES (?,?,'bank',2,?)", (who, t, n + 1))
    con.commit()
    last = lambda: con.execute(
        "SELECT character, (observed_at + 43200) / 86400, location, item_id, quantity FROM inventory_snapshots WHERE "
        "(character, observed_at) IN (SELECT character, MAX(observed_at) FROM inventory_snapshots "
        "GROUP BY character, (observed_at - ?) / 86400) ORDER BY 1, 2, 3", (noon % 86400 - 43200,)).fetchall()
    before = last()
    assert D.thin_history(con, seconds=0) == {"scans": 0, "inventory": 0}     # (no time: the next run goes on)
    got = D.thin_history(con)
    assert got == {"scans": 3 * 2, "inventory": 3 * 2 * 2 * 2}
    assert last() == before
    rows = lambda ago, table, col: con.execute(f"SELECT COUNT(*) FROM {table} WHERE {col} >= ? AND {col} < ?",
                                               (noon - ago * 86400, noon - ago * 86400 + 3600)).fetchone()[0]
    assert rows(45, "addon_scans", "t") == 2 and rows(5, "addon_scans", "t") == 4   # (item 2's only one stays)
    assert rows(45, "inventory_snapshots", "observed_at") == 4 and rows(5, "inventory_snapshots", "observed_at") == 12
    assert con.execute("SELECT min FROM addon_scans WHERE item_id = 1 AND t < ?", (noon - 40 * 86400,)).fetchall() == [(102,), (102,)]
    assert D.thin_history(con) == {"scans": 0, "inventory": 0}


def test_auction_outcomes_are_capped_at_the_newest():
    L, ns = load_addon(None)
    L.execute("""GoldfangDB = { outcomes = {} }
      for i = 1, 4000 do GoldfangDB.outcomes[i] = { t = MOCK.now - 4000 + i, r = "sold" } end
      MOCK.fire('ADDON_LOADED', 'Goldfang')""")
    assert L.execute("return #GoldfangDB.outcomes") == 3000
    assert L.execute("return GoldfangDB.outcomes[3000].t - MOCK.now") == 0


def test_a_run_windows_keeps_out_of_the_addons_folder_says_so(tmp_path, monkeypatch):
    """with Windows' protected folders on, or the game's folder read-only, every update "didn't finish" with no word why
    (2026-12-22); a folder that moved the same"""
    from wowgold import companion as C
    from wowgold import pipeline

    def fails(e):
        def main(args):
            print(f"addon: FAILED ({type(e).__name__}: {e})")   # (as the run's own log has it)
            return 2
        return main
    for e, fault, words in (
            (PermissionError(13, "Permission denied", r"D:\WoW\_forever_\Interface\AddOns\Goldfang\Data.lua.tmp"), "refused", "Controlled folder access"),
            (FileNotFoundError("World of Warcraft Forever wasn't found: pick your World of Warcraft folder"), "game", "pick its folder again"),
            (PermissionError(13, "Permission denied", r"C:\Users\Tarn\AppData\Local\Goldfang\data\x"), "", ""),
            (OSError(28, "No space left on device"), "disk", "is full")):
        monkeypatch.setattr(pipeline, "main", fails(e))
        assert C.run_pipeline(tmp_path) == 2 and C.LAST_FAULT == fault, (e, C.LAST_FAULT)
        assert words in (C.FAULTS[fault][1] if fault else "")


@pytest.mark.parametrize("error,tries", [
    (ValueError("the update's fingerprint doesn't match"), 3),   # (came down whole again every hour)
    (PermissionError(13, "x", "setup.exe", 225), 3),             # (antivirus took it away)
    (TimeoutError("timed out"), 5), (OSError(28, "No space left on device"), 5)])   # (put themselves right)
def test_a_download_that_never_passes_stops_after_three(tmp_path, monkeypatch, error, tries):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(C, "_version", lambda: "0.1.0")
    monkeypatch.setattr(UP, "check_track", lambda *a, **k: {"version": "0.2.0", "sha256": "0" * 64, "notes": ""})
    got = []

    def download(m, folder):
        got.append(1)
        raise error
    monkeypatch.setattr(UP, "download", download)
    tray = C.Tray(tmp_path)
    for _ in range(5):
        tray.maybe_update()
    assert len(got) == tries
    assert ("three times" in C.update_words(UP.load_state(tmp_path))) == (tries == 3)
    tray.maybe_update(force=True)   # (Check for updates tries it all the same)
    assert len(got) == tries + 1
