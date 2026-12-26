"""The Goldfang companion (release plan section 7, 2026-11-15; the owner chose a tray app): one program for players
that does what the toolkit does with no Python, no Task Scheduler and no setup by hand.

  * a tray icon by the clock: Run now, Open the weekly report, Setup, Share my data (on/off), Quit;
  * the pipeline when the game saves (you log out, /reload or quit: its SavedVariables written), and every FALLBACK_H
    hours with the game closed for fresh prices, its log in <home>/work/pipeline.log;
  * the pipeline-down alerts (wowgold.watchdog) as the tray's own notifications;
  * a first-run setup: find World of Warcraft Forever, install Goldfang into it, prices from the price feed (your own Battle.net API keys only under Advanced), share
    data (off unless you tick it), start with Windows.
Data lives in %LOCALAPPDATA%\\Goldfang when packaged (WOWGOLD_HOME); the addon source, the Classic data and the test
client are inside the program (paths.resource_root).

    python -m wowgold.companion              # run it (the packaged GoldfangCompanion.exe does the same)
    python -m wowgold.companion --selftest D # check a build: resources, imports, a dry run; writes D/selftest.json
    python -m wowgold.companion --run-once [pipeline args]   # one pipeline run without the tray
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import net

APP = "Goldfang"
RUN_AT_MINUTE = 35
# When it runs (2026-12-19, the owner approved: "Companion runs when the game saves (logout or /reload) instead of
# hourly all day"). The game reads Goldfang's data only as it loads, and writes what you did only as you log out,
# /reload or quit: a run each hour all day did nothing new most hours. Now: SAVE_SETTLE seconds after the game's
# SavedVariables for Goldfang were written (the game's done writing), at most once each SAVE_GAP; with the game closed,
# every FALLBACK_H hours (the price feed, ready for your next login); looked at every TICK seconds
AFTER_ERROR = 10 * 60   # (seconds to the next try after something went wrong in the update loop)
SAVE_SETTLE, SAVE_GAP, FALLBACK_H, TICK = 20, 10 * 60, 2, 30   # (2 h: under the watchdog's STALE_H)


# said beside the sharing checkbox and when sharing is turned on (release plan section 4: contributors agree how their
# uploads are published; the server stamps the same licence on the published file, server.app.LICENSE)
SHARE_TERMS = ("What you share is combined with other players' data, and only the combined numbers are published, "
               "free for anyone to reuse under CC BY 4.0. No names. Details: PRIVACY.md.")


def home() -> Path:
    """The data folder: WOWGOLD_HOME if set, else %LOCALAPPDATA%\\Goldfang when packaged, else the project folder."""
    if os.environ.get("WOWGOLD_HOME"):
        return Path(os.environ["WOWGOLD_HOME"])
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP
        os.environ["WOWGOLD_HOME"] = str(base)
        return base
    from .paths import project_root
    return project_root()


# ---------------------------------------------------------------------------- settings (wowgold.toml in the home)
def read_settings(root: Path) -> dict:
    from . import settingsfile
    return settingsfile.read(root)


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    # a JSON string is a valid TOML basic string; the characters as they are (an emoji in a folder name became a JSON
    # surrogate pair, which TOML refuses, and the next save lost the settings; 2026-11-29)
    return json.dumps(str(v), ensure_ascii=False)


def write_settings(root: Path, s: dict) -> Path:
    """wowgold.toml: top-level keys first, then one [table] per dict (all the pipeline reads)."""
    root.mkdir(parents=True, exist_ok=True)
    lines = [f"{k} = {_toml_value(v)}" for k, v in s.items() if not isinstance(v, dict) and v is not None]
    for k, v in s.items():
        if isinstance(v, dict):
            lines += ["", f"[{k}]"] + [f"{kk} = {_toml_value(vv)}" for kk, vv in v.items() if vv is not None]
    from . import settingsfile
    return settingsfile.write(root, "# Goldfang companion settings (the setup writes this; edit it if you like)\n" + "\n".join(lines) + "\n")


def setup_done(root: Path) -> bool:
    return (root / "data" / "companion.json").is_file()


# ---------------------------------------------------------------------------- the work
# why a run failed, when it's something the player can put right: said by the window in place of "didn't finish"
FAULTS = {
    "disk": (("No space left", "WinError 112", "Errno 28", "database or disk is full", "not enough space"),
             "The drive Goldfang keeps its data on is full, so it couldn't update. Free up some space, then click "
             "Refresh now."),
    "database": (("database disk image is malformed", "file is not a database", "malformed database"),
                 "Goldfang's database is damaged and there's no backup to go back to, so it can't update. Quit Goldfang, move the files whose names start "
                 "with wowgold.sqlite out of the data folder inside its own folder (Settings opens it), then start "
                 "Goldfang again."),
    # (there may be a backup: it couldn't be put back just now)
    "restore": ((), "Goldfang's database is damaged, and its backup couldn't be put back: another program has the file open, "
                    "or the drive is full. Close Goldfang, make sure there's free space, then start it again and click "
                    "Refresh now."),
    # (2026-12-22: with Windows' protected folders on, or the game's folder read-only, every update "didn't finish")
    "refused": ((r"(PermissionError|WinError 5\b).*AddOns",),
                "Windows won't let Goldfang write in the game's AddOns folder, so the prices and plans in the game stay as "
                "they were. If Controlled folder access is on in Windows Security, allow GoldfangCompanion there. "
                "Otherwise check that the game's folder isn't read-only. Then click Refresh now."),
    "game": (("World of Warcraft Forever wasn't found",),
             "Goldfang can't find World of Warcraft Forever where it was. If you moved the game, pick its folder again in "
             "Settings."),
}
LAST_FAULT = ""   # the last run_pipeline's: a key of FAULTS, or ""


def fault_of(text: str) -> str:
    return next((k for k, (signs, _) in FAULTS.items() if any(re.search(s, text) for s in signs)), "")


def run_pipeline(root: Path, args: list | None = None, _again: bool = True) -> int:
    """One pipeline run, its output appended to work/pipeline.log (as tools/run_pipeline.pyw does). Never raises."""
    global LAST_FAULT
    LAST_FAULT, raised = "", ""
    log = root / "work" / "pipeline.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        if log.exists() and log.stat().st_size > 2_000_000:
            log.write_text(log.read_text(encoding="utf-8", errors="replace")[-1_000_000:], encoding="utf-8")
        with open(log, "a", encoding="utf-8") as fh, contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh):
            print(f"\n===== {dt.datetime.now():%Y-%m-%d %H:%M:%S} (companion) =====", flush=True)
            try:
                from . import pipeline
                code = pipeline.main(args or [])
            except SystemExit as e:   # argparse: --help exits 0 (code None), a bad argument 2
                code = 0 if e.code is None else int(e.code) if isinstance(e.code, int) else 1
            except Exception as e:  # noqa: BLE001  (the tray keeps going; the log has it)
                raised, code = f"{type(e).__name__}: {e}", 1
                traceback.print_exc()
    except Exception as e:  # noqa: BLE001  (the log itself couldn't be written: a full drive)
        raised, code = f"{raised}\n{type(e).__name__}: {e}", 1
        note_crash(root, *sys.exc_info(), "the update's log")
    if code:
        LAST_FAULT = fault_of(raised) or fault_of(_last_log(root))
        if LAST_FAULT == "database" and _again:
            used = recover_database(root)
            if used:
                return run_pipeline(root, args, _again=False)
            if used is None:
                LAST_FAULT = "restore"
    return code


def recover_database(root: Path) -> bool | None:
    """a damaged database put back from its newest sound backup (wowgold.backup.recover); False: none, or it isn't;
    None: there may be one, but it couldn't be put back (a full drive, a file in use)"""
    from . import backup as B
    from .pipeline import load_config
    try:
        cfg = load_config(root)
        used = B.recover(root / cfg["db_path"], root / cfg["backup_dir"])
    except Exception:  # noqa: BLE001  (the message says what to do by hand)
        note_crash(root, *sys.exc_info(), "putting the backup back")
        return None
    if used:
        with contextlib.suppress(OSError), open(root / "work" / "pipeline.log", "a", encoding="utf-8") as fh:
            print(f"backup: the database was damaged, so {used.name} was put back (the damaged one is kept beside it)", file=fh)
    return used is not None


def _last_log(root: Path) -> str:
    """the last run's own lines of the log, or "" """
    try:
        with open(root / "work" / "pipeline.log", "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 40_000))
            tail = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    return tail.rsplit("===== ", 1)[-1]


def check_alerts(root: Path) -> list[dict]:
    """The pipeline-down alerts (wowgold.watchdog) to show now; the watchdog's own state file keeps them from repeating."""
    from . import watchdog as W
    from .pipeline import load_config
    state_path = root / "work" / "watchdog.json"
    try:
        state = net.read_dict(state_path)
    except (OSError, ValueError):
        state = {}
    now = int(time.time())
    found = W.problems(root / load_config(root)["db_path"], now, own_prices=bool(os.environ.get("BLIZZARD_CLIENT_ID")))
    if now - int(state.get("lastCheck", 0)) > W.AWAKE_GAP_H * 3600:
        # (the PC was off: not news yet. One already said stays open, or "back to normal" came while it wasn't)
        found = [p for p in found if p["key"] not in ("stopped", "noah") or p["key"] in (state.get("open") or [])]
    say, state = W.decide(found, state, now)
    state["lastCheck"] = now
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return say


def saved_stamp(root: Path) -> float | None:
    """when the game last wrote Goldfang's SavedVariables (any account's), or None (no game folder, or never played)"""
    try:
        from .addon import addon_dir
        from .pipeline import load_config
        acc = addon_dir(load_config(root)).parents[2] / "WTF" / "Account"   # (AddOns/Goldfang: the game folder 3 up)
        return max((f.stat().st_mtime for f in acc.glob("*/SavedVariables/Goldfang.lua")), default=None)
    except Exception:  # noqa: BLE001  (no folder set yet: the fallback runs)
        return None


def run_due(now: float, last_run: float, stamp: float | None, seen: float | None) -> str | None:
    """why a run is due now ("save": the game saved since the last run began, and it's had SAVE_SETTLE seconds;
    "fallback": FALLBACK_H hours since the last run, or the clock was set back past it), or None"""
    if last_run - now > 300:
        return "fallback"
    if stamp is not None and stamp != seen and stamp > last_run and now - stamp >= SAVE_SETTLE and now - last_run >= SAVE_GAP:
        return "save"
    if now - last_run >= FALLBACK_H * 3600:
        return "fallback"
    return None


def seconds_to_next_run(now: dt.datetime | None = None) -> float:
    now = now or dt.datetime.now()
    nxt = now.replace(minute=RUN_AT_MINUTE, second=0, microsecond=0)
    if nxt <= now:
        nxt += dt.timedelta(hours=1)
    return (nxt - now).total_seconds()


def make_shortcut(lnk: Path, target: Path, args: str = "") -> None:
    """A Windows shortcut, through the shell's own Unicode interface (IShellLinkW). Raises OSError when it can't be made.
    2026-12-22: the scripting one (WScript.Shell) knows only the PC's own code page: for a user folder like C:\\Users\\Łukasz
    on an English Windows no shortcut was made, and nothing said so"""
    import ctypes
    from ctypes import wintypes as w
    ole = ctypes.OleDLL("ole32")   # (a failed call raises)
    guid = lambda s: (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)

    def call(obj, slot: int, *a, types=()):
        table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.c_ulong if slot == 2 else ctypes.HRESULT, ctypes.c_void_p, *types)(table[slot])(obj, *a)
    ole_init = ctypes.windll.ole32.CoInitialize(None)   # (0 or 1: ours to undo; else this thread has COM set up its own way)
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1,
                             guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(link))
        for slot, text in ((20, str(target)), (11, args), (9, str(Path(target).parent))):   # SetPath, SetArguments, SetWorkingDirectory
            call(link, slot, text, types=(w.LPCWSTR,))
        call(link, 0, guid("0000010B-0000-0000-C000-000000000046"), ctypes.byref(file), types=(ctypes.c_void_p, ctypes.c_void_p))
        call(file, 6, str(lnk), True, types=(w.LPCWSTR, w.BOOL))   # IPersistFile's Save
    finally:
        for o in (file, link):
            if o:
                call(o, 2)
        if ole_init in (0, 1):
            ctypes.windll.ole32.CoUninitialize()


def autostart(on: bool) -> Path | None:
    """A shortcut in your Startup folder (start with Windows)."""
    startup = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    lnk = startup / "Goldfang Companion.lnk"
    if not on:
        if lnk.exists():
            lnk.unlink()
        return None
    target = sys.executable if getattr(sys, "frozen", False) else sys.executable.replace("python.exe", "pythonw.exe")
    args = "--tray" if getattr(sys, "frozen", False) else "-m wowgold.companion --tray"   # (by the clock, no window)
    make_shortcut(lnk, Path(target), args)
    return lnk


def save_credentials(client_id: str, secret: str) -> None:
    """Your Battle.net API keys as your own Windows environment variables (never written into a file), for this
    program now and after a restart."""
    # (written to HKCU\Environment directly, not by setx, whose command line other programs can read while it runs:
    # 2026-12-20, the security review; Windows is told so new programs see them)
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as env:
        for k, v in (("BLIZZARD_CLIENT_ID", client_id), ("BLIZZARD_CLIENT_SECRET", secret)):
            if v:
                os.environ[k] = v
                winreg.SetValueEx(env, k, 0, winreg.REG_SZ, v)
    try:
        import ctypes
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 2000, None)
    except (AttributeError, OSError):
        pass


# ---------------------------------------------------------------------------- setup window (tkinter, part of Python)
def setup_window(root: Path) -> bool:
    """The first-run setup. Returns True when saved."""
    import tkinter as tk
    from tkinter import filedialog, ttk
    from .paths import find_forever_client
    s = read_settings(root)
    try:
        found = str(find_forever_client(s.get("install_dir")).parent)
    except Exception:  # noqa: BLE001
        found = s.get("install_dir") or ""
    w = tk.Tk()
    w.title("Goldfang setup")
    w.resizable(False, False)
    pad = {"padx": 10, "pady": 4}
    frm = ttk.Frame(w, padding=12)
    frm.grid()
    ttk.Label(frm, text="Goldfang companion", font=("Segoe UI", 13, "bold")).grid(column=0, row=0, columnspan=3, sticky="w")
    ttk.Label(frm, text="Runs in the background after you log out or reload in game, and keeps Goldfang's data fresh.").grid(column=0, row=1, columnspan=3, sticky="w")
    ttk.Label(frm, text="World of Warcraft folder:").grid(column=0, row=2, sticky="w", **pad)
    wow = tk.StringVar(value=found)
    ttk.Entry(frm, textvariable=wow, width=48).grid(column=1, row=2, **pad)
    ttk.Button(frm, text="Browse...", command=lambda: wow.set(filedialog.askdirectory() or wow.get())).grid(column=2, row=2, **pad)
    inst = tk.BooleanVar(value=True)
    ttk.Checkbutton(frm, text="Install or update the Goldfang addon there", variable=inst).grid(column=0, row=3, columnspan=3, sticky="w", **pad)
    # prices (2026-11-25, the owner: players won't make API keys): the price feed, Blizzard's AH data worked out by
    # Goldfang's author (wowgold.pricefeed), downloaded every hour; your own keys only under Advanced, for developers
    ttk.Label(frm, text="Prices: auction house data from Blizzard Entertainment, sent by Goldfang. Nothing to set up.",
              wraplength=520).grid(column=0, row=4, columnspan=2, sticky="w", **pad)
    cid, sec = tk.StringVar(value=os.environ.get("BLIZZARD_CLIENT_ID", "")), tk.StringVar()
    adv = ttk.Frame(frm)
    ttk.Label(adv, text="For developers: your own Battle.net API keys (not needed).").grid(column=0, row=0, columnspan=2, sticky="w")
    ttk.Label(adv, text="client id:").grid(column=0, row=1, sticky="e", **pad)
    ttk.Entry(adv, textvariable=cid, width=40).grid(column=1, row=1, **pad)
    ttk.Label(adv, text="secret:").grid(column=0, row=2, sticky="e", **pad)
    ttk.Entry(adv, textvariable=sec, width=40, show="*").grid(column=1, row=2, **pad)

    def advanced():
        if adv.winfo_ismapped():
            adv.grid_remove()
        else:
            adv.grid(column=0, row=5, columnspan=3, sticky="w")
    ttk.Button(frm, text="Advanced...", command=advanced).grid(column=2, row=4, **pad)
    share = tk.BooleanVar(value=bool((s.get("share") or {}).get("enabled")))
    ttk.Checkbutton(frm, text="Share my game data with the Goldfang shared database (no names; see 'Preview')",
                    variable=share).grid(column=0, row=6, columnspan=2, sticky="w", **pad)
    msg = tk.StringVar()
    # what to share, each on its own (2026-11-28, the owner: "a few sharing settings ... behind a share all toggle"):
    # folded under "What to share...", every kind on unless turned off
    from . import share as S
    on = S.parts_on(s.get("share"))
    kinds = ttk.Frame(frm)
    part_vars = {}
    for n, (k, (words, _)) in enumerate(S.PARTS.items()):
        part_vars[k] = tk.BooleanVar(value=k in on)
        ttk.Checkbutton(kinds, text=words, variable=part_vars[k]).grid(column=0, row=n, sticky="w", padx=(24, 6), pady=1)

    def what_to_share():
        if kinds.winfo_ismapped():
            kinds.grid_remove()
        else:
            kinds.grid(column=0, row=7, columnspan=3, sticky="w")

    def preview():
        try:
            from . import share as S
            from .db import connect
            from .pipeline import load_config
            con = connect(root / load_config(root)["db_path"])
            chosen = {k for k, v in part_vars.items() if v.get()}
            msg.set("An upload would hold: " + S.summary(S.bundle(con, S.state(root).get("last"), parts=chosen)))
        except Exception as e:  # noqa: BLE001
            msg.set(f"Nothing to preview yet ({type(e).__name__})")
    ttk.Button(frm, text="Preview", command=preview).grid(column=2, row=6, **pad)
    ttk.Button(frm, text="What to share...", command=what_to_share).grid(column=2, row=8, sticky="e", **pad)
    # (what contributors agree to: release plan section 4, the shared data's licence)
    ttk.Label(frm, text=SHARE_TERMS, wraplength=520, foreground="#555").grid(column=0, row=8, columnspan=2, sticky="w",
                                                                           padx=(24, 6))
    start = tk.BooleanVar(value=True)
    ttk.Checkbutton(frm, text="Start with Windows", variable=start).grid(column=0, row=9, columnspan=3, sticky="w", **pad)
    ttk.Label(frm, textvariable=msg, wraplength=520).grid(column=0, row=10, columnspan=3, sticky="w", **pad)
    saved = [False]

    def save():
        s["install_dir"] = wow.get().strip() or None
        sh = s.setdefault("share", {})
        sh["enabled"] = bool(share.get())
        for k, v in part_vars.items():
            sh[k] = bool(v.get())
        write_settings(root, s)
        if cid.get().strip() and sec.get().strip():
            save_credentials(cid.get().strip(), sec.get().strip())
        try:
            if inst.get():
                from .addon import install
                from .paths import discover
                from .pipeline import load_config
                cfg = load_config(root)
                where = install(root, cfg)
                note = "" if discover(cfg.get("install_dir"), cfg.get("account")).saved_variables.is_dir() else (
                    " Log in to the game once with Goldfang ticked in the AddOns list; the companion picks it up from there.")
                msg.set(f"Goldfang installed to {where}.{note}")
        except Exception as e:  # noqa: BLE001
            msg.set(f"Couldn't install the addon: {e}")
            return
        with contextlib.suppress(Exception):   # (setup goes on without it; Settings has the switch)
            autostart(bool(start.get()))
        (root / "data").mkdir(parents=True, exist_ok=True)
        (root / "data" / "companion.json").write_text(json.dumps({"setup": int(time.time())}), encoding="utf-8")
        saved[0] = True
        w.after(800, w.destroy)
    ttk.Button(frm, text="Save", command=save).grid(column=2, row=11, sticky="e", **pad)
    w.mainloop()
    return saved[0]


# ---------------------------------------------------------------------------- the tray
def icon_image():
    from PIL import Image
    from .paths import resource_root
    for p in (resource_root() / "addon" / "Goldfang" / "Assets" / "icon.png", resource_root() / "docs" / "goldfang-icon.png"):
        if p.is_file():
            return Image.open(p)
    return Image.new("RGB", (64, 64), (212, 175, 55))


class Tray:
    def __init__(self, root: Path):
        self.root, self.busy, self.last = root, threading.Lock(), "not run yet"
        self.stop = threading.Event()
        self.window, self.icon, self.quitting, self._looping = None, None, False, False
        self.updating = threading.Lock()
        self.began = 0.0   # (when the last run started, this session)
        self.checking = False   # (the busy lock is held by a price alert check, seconds: not an update)

    # -- with the window (run_app)
    def open_window(self, *_):
        if self.window:
            self.window.show()
            with contextlib.suppress(Exception):
                self.window.restore()

    def start_tray(self):
        import pystray
        menu = pystray.Menu(
            pystray.MenuItem("Open Goldfang", self.open_window, default=True),
            pystray.MenuItem("Refresh now", lambda *a: threading.Thread(target=self.run_now, daemon=True).start()),
            pystray.MenuItem("Show notifications", self.toggle_notifications, checked=self.notifications),
            pystray.MenuItem("Price alerts", self.toggle_alerts, checked=self.alerts_on),
            pystray.MenuItem("Quit", lambda *a: self.quit()))
        self.icon = pystray.Icon(APP, icon_image(), tray_tip(self.root), menu)
        threading.Thread(target=self.icon.run, daemon=True).start()

    def start_loop(self):
        if not self._looping:
            self._looping = True
            threading.Thread(target=self.loop, daemon=True).start()

    # -- updates (wowgold.updater, 2026-11-28)
    def maybe_update(self, force: bool = False):
        """a newer signed version: download it, check it, install it silently and end (the installer starts the new
        one). Off when the settings say auto_update = false (unless asked: force)"""
        from . import updater as UP
        if not getattr(sys, "frozen", False) and not force:
            return   # (from source: the owner's own copy, never replaced)
        if not force and read_settings(self.root).get("auto_update") is False:
            return
        if not self.updating.acquire(blocking=False):
            return
        stage = "check"
        try:
            st, cfg = UP.load_state(self.root), read_settings(self.root)
            seen = {"issued": st.get("issued") or 0, "issued_early": st.get("issued_early") or 0,
                    "issued_url": st.get("issued_url") or 0}
            # (Stable, or test builds too: Settings > Get test builds early, 2026-12-04)
            m = UP.check_track(_version(), early=cfg.get("update_track") == "early", url=cfg.get("update_url"), seen=seen)
            UP.save_state(self.root, issued=seen.get("issued") or 0, issued_early=seen.get("issued_early") or 0,
                          issued_url=seen.get("issued_url") or 0)   # (no older manifest after this one)
            if not m:
                UP.save_state(self.root, status="current", latest=_version())
                return
            # (2026-12-05, the review: an installer Windows or antivirus blocks failed the same way every hour, each time
            # downloading again and saying "Updating..."; after 3 tries at one version only Check for updates tries it)
            if not force and st.get("failed_version") == m["version"] and (st.get("fails") or 0) >= 3:
                UP.save_state(self.root, status="error", latest=m["version"])
                return
            stage = "download"
            UP.save_state(self.root, status="downloading", latest=m["version"], notes=str(m.get("notes") or "")[:2000])
            setup = UP.download(m, self.root / "work" / "updates")
            if not getattr(sys, "frozen", False):
                UP.save_state(self.root, status="downloaded", latest=m["version"])
                return   # (from source: never run an installer over it)
            # (2026-12-05, the review: an update could end the program in the middle of the hourly run, its upload sent
            # and not marked sent, so the same data went again; it waits for the run to finish, half an hour at most)
            if not self.busy.acquire(timeout=1800):
                UP.save_state(self.root, status="downloaded", latest=m["version"])
                return
            try:
                UP.save_state(self.root, status="installing", latest=m["version"])
                first = str(m.get("notes") or "").split("\n")[0]
                self.notify("Goldfang", f"Updating Goldfang to {m['version']}: back in a moment." + (f" New: {first}" if first else ""))
                release_instance()
                stage = "install"
                try:
                    UP.install(setup, sha256=m["sha256"])
                except Exception:
                    single_instance()   # (still running: one at a time again)
                    fails = (st.get("fails") or 0) + 1 if st.get("failed_version") == m["version"] else 1
                    UP.save_state(self.root, failed_version=m["version"], fails=fails)
                    raise
            except Exception:
                self.busy.release()
                raise
            self.quit()   # (the run lock stays taken: nothing starts before the program ends)
        except Exception as e:  # noqa: BLE001  (an update must never stop the companion)
            # (2026-12-22: a download that fails its check, or that antivirus takes away, came down whole again every
            # hour; counted with the failed installs. No connection or a full drive isn't: those put themselves right)
            if stage == "download" and (isinstance(e, ValueError) or getattr(e, "winerror", None) in (5, 225)):
                fails = (st.get("fails") or 0) + 1 if st.get("failed_version") == m["version"] else 1
                UP.save_state(self.root, failed_version=m["version"], fails=fails)
            UP.save_state(self.root, status="error", stage=stage, error=f"{type(e).__name__}: {e}"[:200])
        finally:
            with contextlib.suppress(RuntimeError):
                self.updating.release()

    def update_later(self, delay: float = 90):
        threading.Timer(delay, self.maybe_update).start()

    def sync_addon(self, updated: bool = False):
        """the addon this program carries into the game folder, when it's newer than the one there (after an update,
        and at each start: the owner chose the companion keeps the addon up to date)"""
        from . import updater as UP
        if not setup_done(self.root):
            return
        try:
            from .addon import addon_dir, install, write_status
            from .dataformat import toc_version
            from .pipeline import load_config
            cfg = load_config(self.root)
            have = toc_version(addon_dir(cfg)) or ""
            mine = _version()

            def say_version():   # (Status.lua names this companion now, not the one of its last run: Formats.lua)
                with contextlib.suppress(Exception):
                    write_status(cfg, None, self.root)
            # a newer addon (CurseForge's, or the owner's own) is never replaced by this older one's (2026-12-07): its
            # data stays (the hourly run keeps its route too, wowgold.dataformat), and this companion looks for its own
            # update now, not in 90 s
            if have and UP.newer(have, mine):
                say_version()
                sync_failed(self.root, None)
                threading.Thread(target=self.maybe_update, daemon=True).start()
                return
            if read_settings(self.root).get("auto_update") is False:
                say_version()
                return
            # (and this version's own quest data in the addon's shipped names, when they hold another's: 2026-12-03, the
            # owner's, the old companion's last hourly run wrote its data seconds before the update replaced it, and the
            # new one, seeing the addon already at its version, left it: the old dungeon guides for up to an hour. Since
            # 2026-12-07 the game falls back on the shipped data when the companion's is older)
            stale = shipped_stale(addon_dir(cfg))
            if have and not UP.newer(mine, have) and not stale:
                say_version()
                sync_failed(self.root, None)
                if updated:
                    self.notify("Goldfang", f"Goldfang updated to {mine}.")
                return
            before = toc_files(addon_dir(cfg).parent)
            install(self.root, cfg)
            say_version()
            if have and not UP.newer(mine, have):   # (only the data written again: nothing new to /reload for)
                sync_failed(self.root, None)
                return
            # (new files or a new addon folder load only when the game starts: /reload isn't enough; 2026-12-05, the
            # review: a 0.25 install updated with the game open has no Goldfang_Guide until a restart)
            if toc_files(addon_dir(cfg).parent) - before:
                self.notify("Goldfang", f"Goldfang updated to {mine}. Close the game and start it again to use it "
                                        "(it has new files, which /reload doesn't load).")
            else:
                self.notify("Goldfang", f"Goldfang updated to {mine}. In game, type /reload (or log in again) to use it.")
        except Exception as e:  # noqa: BLE001  (never stops the program: said in the window instead, status's problem)
            # (2026-12-05, the review: a game folder that moved or can't be written left the old addon there with nothing
            # said, and the hourly data went on into it)
            sync_failed(self.root, f"{type(e).__name__}: {e}")
            return
        sync_failed(self.root, None)

    def watch_show(self):
        """another start of the program (the Start menu while it's in the tray) asks this one to show its window"""
        flag = self.root / "work" / "show.flag"
        while not self.stop.wait(1.0):
            if flag.exists():
                with contextlib.suppress(OSError):
                    flag.unlink()
                self.open_window()

    def quit(self, from_window: bool = False):
        self.quitting = True
        self.stop.set()
        if self.icon:
            with contextlib.suppress(Exception):
                self.icon.stop()
        if self.window and not from_window:
            with contextlib.suppress(Exception):
                self.window.destroy()
        # (2026-11-28 in game, the owner: "quit doesnt work": Python waits for an update's worker threads before it lets
        # the program end, minutes on a first run. Its files are written to a temporary name and swapped in, and the
        # database is SQLite's: an update cut short is safe and runs again next hour, so Quit ends it now)
        threading.Timer(2.0, lambda: os._exit(0)).start()

    def run_now(self, *_):
        # (a price alert check has it for a few seconds: waited for, so Refresh now never does nothing)
        if not self.busy.acquire(timeout=60 if self.checking else 0):
            return
        self.began = time.time()   # (a save while it runs is newer than what it read: loop)
        try:
            with contextlib.suppress(Exception):
                if apply_share_choice(self.root) and getattr(self, "icon", None):
                    self.notify("Goldfang", "Sharing set as you chose in game. Thank you!")
            code = run_pipeline(self.root)
            self.last = f"{dt.datetime.now():%H:%M} {'ok' if code == 0 else 'failed: open Goldfang for the details'}"
            save_last_run(self.root, code == 0, LAST_FAULT if code else "")
            try:
                for p in check_alerts(self.root):
                    title, text = player_words(p)
                    self.notify(title, text)
            except Exception:  # noqa: BLE001  (a damaged database: the window already says why)
                note_crash(self.root, *sys.exc_info(), "alerts")
        finally:
            self.busy.release()
            threading.Thread(target=self.maybe_update, daemon=True).start()
            if getattr(self, "icon", None):
                with contextlib.suppress(Exception):
                    self.icon.title = tray_tip(self.root)

    def notify(self, title: str, text: str):
        # (none with "Show notifications" off: the window and the tray menu, settings' notifications = false; 2026-12-12,
        # the owner: "can we also add something to hide notifications from the companion app?". The window still shows
        # updates and problems)
        if not self.notifications():
            return
        with contextlib.suppress(Exception):
            self.icon.notify(text, title)

    def notifications(self, *_) -> bool:
        with contextlib.suppress(Exception):
            return read_settings(self.root).get("notifications") is not False
        return True

    def toggle_notifications(self, *_):
        s = read_settings(self.root)
        s["notifications"] = not self.notifications()
        write_settings(self.root, s)

    # -- price alerts (wowgold.alerts, 2026-12-21, the owner: "Go for it"): off until turned on, on the Alerts page
    def alerts_on(self, *_) -> bool:
        from . import alerts as AL
        return AL.options(read_settings(self.root))["on"]

    def toggle_alerts(self, *_):
        self.set_alerts("on", not self.alerts_on())

    def set_alerts(self, key: str, on: bool):
        """one of [alerts] on, cheap, undercut; turned on, it looks now"""
        from . import alerts as AL
        s = read_settings(self.root)
        a = s["alerts"] = {**AL.options(s), key: bool(on)}
        write_settings(self.root, s)
        if on and a["on"]:
            threading.Thread(target=self.check_prices, daemon=True, name="price alerts").start()

    def check_prices(self) -> bool:
        """one look for price alerts, unless the game is open or an update is running (then at the next tick)"""
        from . import alerts as AL
        s = read_settings(self.root)
        if not AL.options(s)["on"] or not setup_done(self.root) or AL.game_running() or not self.busy.acquire(blocking=False):
            return False
        self.checking = True
        try:
            AL.check(self.root, s, self.notify)
            return True
        except Exception:  # noqa: BLE001  (never stops the companion: the crash log has it, and it waits its half hour)
            note_crash(self.root, *sys.exc_info(), "price alerts")
            with contextlib.suppress(Exception):
                AL.keep(self.root, checked=int(time.time()), note="The last look for alerts didn't finish. Goldfang tries "
                                                                  "again in half an hour.")
            return False
        finally:
            self.checking = False
            self.busy.release()

    def loop(self):
        from . import alerts as AL
        # a first run now when the data is stale (just set up, or the PC was off), then when the game saves (run_due)
        seen, wait = saved_stamp(self.root), 0
        first = True
        while not self.stop.wait(wait):   # (told to stop already: Quit, or a test)
            wait = TICK
            try:
                if first:
                    first = False
                    if self.stale():
                        self.run_now()
                    continue
                log = self.root / "work" / "pipeline.log"
                last = self.began or (log.stat().st_mtime if log.exists() else 0.0)
                stamp = saved_stamp(self.root)
                if run_due(time.time(), last, stamp, seen):
                    seen = stamp
                    self.run_now()
                elif (stamp is None or stamp <= last or stamp > time.time() + 60) and AL.due(read_settings(self.root), self.root):
                    # (not between a save and the run that reads it: your auctions as they were before it, and one you
                    # had since reposted lower "undercut" the old one)
                    self.check_prices()
            except Exception:  # noqa: BLE001  (2026-12-22, the product review: one error, a full disk say, ended this
                # thread, and with it every update till the companion was started again, its icon still there)
                note_crash(self.root, *sys.exc_info(), "the update loop")
                wait = AFTER_ERROR

    def stale(self, minutes: int = 50) -> bool:
        log = self.root / "work" / "pipeline.log"
        # (one dated ahead: the clock was set back since)
        return not log.exists() or not -300 <= time.time() - log.stat().st_mtime <= minutes * 60

    def open_report(self, *_):
        reports = sorted((self.root / "reports").glob("weekly-*.html"))
        if reports:
            os.startfile(str(reports[-1]))    # noqa: S606  (opens it in your browser)
        else:
            self.notify("Goldfang", "No weekly report yet: it comes after the first run.")

    def toggle_share(self, *_):
        s = read_settings(self.root)
        sh = s.setdefault("share", {})
        sh["enabled"] = not sh.get("enabled")
        write_settings(self.root, s)
        self.notify("Goldfang", "Sharing your game data: " + ("on. " + SHARE_TERMS if sh["enabled"] else "off"))

    def sharing(self, *_):
        return bool((read_settings(self.root).get("share") or {}).get("enabled"))

    def toggle_part(self, part):
        """one kind of sharing on or off (share.PARTS), from the tray's "What to share" menu"""
        from . import share as S

        def go(*_):
            s = read_settings(self.root)
            sh = s.setdefault("share", {})
            sh[part] = part not in S.parts_on(sh)   # (on to off, off to on)
            write_settings(self.root, s)
            self.notify("Goldfang", f"{S.PARTS[part][0].split(':')[0]}: " + ("shared" if sh[part] else "not shared"))
        return go

    def part_on(self, part):
        from . import share as S
        return lambda *_: part in S.parts_on(read_settings(self.root).get("share"))

    def main(self):
        import pystray
        from . import share as S
        menu = pystray.Menu(
            pystray.MenuItem("Run now", lambda *a: threading.Thread(target=self.run_now, daemon=True).start(), default=True),
            pystray.MenuItem("Open the weekly report", self.open_report),
            pystray.MenuItem("Setup...", lambda *a: threading.Thread(target=setup_window, args=(self.root,), daemon=True).start()),
            pystray.MenuItem("Share my game data", self.toggle_share, checked=self.sharing),
            pystray.MenuItem("What to share", pystray.Menu(*[
                pystray.MenuItem(words.split(" (")[0], self.toggle_part(k), checked=self.part_on(k))
                for k, (words, _) in S.PARTS.items()])),
            pystray.MenuItem("Open the data folder", lambda *a: os.startfile(str(self.root))),   # noqa: S606
            pystray.MenuItem("Show notifications", self.toggle_notifications, checked=self.notifications),
            pystray.MenuItem("Quit", lambda *a: self.quit()))
        self.icon = pystray.Icon(APP, icon_image(), "Goldfang companion", menu)
        threading.Thread(target=self.loop, daemon=True).start()
        self.icon.run()


# ---------------------------------------------------------------------------- the window (2026-11-28)
# The owner: "it currently feels like a work in progress app ... improve the UI ... so it feels polished"; chose a window
# drawn like goldfang.gg (wowgold/ui/app.html through Windows' own web view, pywebview) and a short tray menu: Open
# Goldfang, Refresh now, Quit. The first run is three steps there; the old setup window stays for a PC without the web view.
def toc_files(addons: Path) -> set[str]:
    """the files Goldfang's addons load, as their .toc files list them: {"Goldfang/Core.lua", ...}"""
    out = set()
    for name in ("Goldfang", "Goldfang_Guide"):
        toc = addons / name / f"{name}.toc"
        try:
            lines = toc.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        out.add(f"{name}/")
        out |= {f"{name}/{ln.strip()}" for ln in lines if ln.strip() and not ln.lstrip().startswith("#")}
    return out


def shipped_stale(folder: Path) -> bool:
    """the addon's shipped quest data (QuestsShipped.lua, wowgold.dataformat) isn't the release's this companion
    carries: none there, or another version's. False when it carries none (run from source)"""
    from .dataformat import shipped_version
    from .paths import resource_root
    from .questdb import written_by
    rel = resource_root() / "release" / "Quests.lua"
    try:
        with open(rel, encoding="utf-8", errors="replace") as fh:
            want = written_by(fh.read(3000))
    except OSError:
        return False
    return shipped_version(folder) != want


def match_problem(root: Path) -> str:
    """the addon in the game isn't this companion's version (the last export's wowgold.dataformat.plan): one line for
    the window, "" when they match"""
    from .addon import load_match
    from .dataformat import words
    return words(load_match(root))


def match_note(root: Path) -> tuple[str, bool]:
    """(the line for the window, whether it's a problem). An addon newer than this companion while the plan and prices
    still reach it (a CurseForge beta file with a Stable companion) is a note, not a problem: it was a red warning
    for good on the Stable track, with nothing the player could do (2026-12-15, the companion review)"""
    from .addon import load_match
    from .dataformat import ADDON_NEWER, words
    m = load_match(root)
    w = words(m)
    if not w:
        return "", False
    if m.get("mismatch") == ADDON_NEWER and "data" in (m.get("write") or []):
        return (f"Your Goldfang addon ({m.get('addon')}) is newer than this companion ({m.get('companion')}). Prices and "
                "plans still reach the game, and the addon keeps the route it came with. Get beta builds to match it."), False
    return w, True


DONE_DAYS = 3   # the "Done" card stays this long after setup, or till it's closed


def done_words(root: Path, characters: int | None = None) -> str:
    """after setup, once the first update has finished: the one thing left to do in the game, till it's closed
    (2026-12-15, the companion review: setup ended on "log in to the game once", wrong with the game open, and a new
    addon folder needs the game started again, not a /reload)"""
    try:
        c = net.read_dict(root / "data" / "companion.json")
    except (OSError, ValueError):
        return ""
    at, lr = int(c.get("setup") or 0), last_run(root)
    if not at or c.get("done_seen") or time.time() - at > DONE_DAYS * 86400 or not lr.get("ok", False) \
            or int(lr.get("t") or 0) < at:
        return ""
    # (2026-12-19, the companion review: "Done: your first plan is ready" over a red "Log in to the game once" on a
    # fresh install: with no character read yet, the card says the one step left and there's no red line)
    if characters == 0:
        return ("One step left: start World of Warcraft (or close it and start it again if it's open), log in, and make sure "
                "Goldfang is ticked in the AddOns list. This window fills in after you log out or type /reload.")
    if c.get("fresh_addon"):
        return ("Your first plan is ready. Close World of Warcraft if it's open and start it again, because the game "
                "only finds a new addon when it starts. Then log in, and Goldfang's box shows your plan.")
    return ("Your first plan is ready. In the game, type /reload, or log in if it isn't running, and Goldfang's box "
            "shows your plan.")


def sync_failed(root: Path, error: str | None) -> None:
    """the addon couldn't be put in the game folder (error), or it could (None): work/addon-sync.json, said by status"""
    p = root / "work" / "addon-sync.json"
    with contextlib.suppress(OSError):
        if error is None:
            p.unlink(missing_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"t": int(time.time()), "error": error[:300]}), encoding="utf-8")


def plain_error(e: str) -> str:
    """what went wrong in words a player can act on (2026-12-19, the companion review: raw exception text, with folder
    paths holding the Windows user name)"""
    e = str(e or "")
    if "PermissionError" in e or "Access is denied" in e or "WinError 5" in e or "WinError 32" in e:
        return "Windows wouldn't let Goldfang write there. Close the game and try again, or pick another folder in Settings."
    if "No space left" in e or "WinError 112" in e:
        return "The drive is full. Free up some space and click Refresh now."
    if "FileNotFoundError" in e or "WinError 3" in e or "WinError 2" in e:
        return "The game folder has moved or gone. Pick it again in Settings."
    return "Click Refresh now to try again, or check the game folder in Settings."


def sync_problem(root: Path) -> str:
    try:
        e = net.read_dict(root / "work" / "addon-sync.json").get("error")
    except (OSError, ValueError):
        return ""
    return f"Couldn't update the Goldfang addon in your game folder. {plain_error(e)}" if e else ""


def unreadable_problem(root: Path) -> str:
    """a game file the last UNREADABLE_RUNS updates couldn't read (they end well, so nothing else says it)"""
    from .pipeline import UNREADABLE_RUNS, unreadable
    bad = [n for n, c in unreadable(root).items() if isinstance(c, int) and c >= UNREADABLE_RUNS]
    if not bad:
        return ""
    what = ("its saved file from the game, so your plan doesn't include your latest play"
            if {"Goldfang.lua", "Ledgerwright.lua"} & set(bad)
            else "another addon's saved file in your game folder, so some figures may be old")
    return (f"Goldfang can't read {what}. Log in to the game and log out again, then click Refresh now. "
            "If this stays, click Report this.")


def update_words(u: dict) -> str:
    """what went wrong with the companion's own update, by cause, and what to do; "" when nothing did. u: update.json"""
    from . import updater as UP
    latest, failed = str(u.get("latest") or ""), str(u.get("failed_version") or "")
    error, stage = str(u.get("error") or ""), str(u.get("stage") or "")
    gave_up = bool(failed) and failed == latest and (u.get("fails") or 0) >= 3 and UP.newer(failed, _version())
    if stage == "install" and failed and not UP.newer(failed, _version()):
        return ""   # (installed since, by hand say)
    if not gave_up and u.get("status") != "error":
        return ""
    version = latest or "the new version"
    get = "download it from goldfang.gg/download.html and run it yourself"
    full = any(s in error for s in FAULTS["disk"][0])
    blocked = stage == "install" and any(s in error for s in (
        "PermissionError", "Access is denied", "WinError 5]", "WinError 225", "WinError 1260", "WinError 4551", "virus"))
    if gave_up:
        why = " Windows or your antivirus is blocking the installer." if blocked else ""
        return f"Goldfang tried three times to install {version} and it didn't work, so it stopped trying.{why} To update, {get}."
    if full:
        return "The drive is full, so the update couldn't be saved. Free up some space, then click Check for updates."
    if blocked:
        return f"Windows or your antivirus wouldn't let the {version} installer run. To update, {get}."
    if stage == "install":
        return f"The {version} installer didn't finish. Goldfang tries again later, or you can {get}."
    if any(s in error for s in ("URLError", "HTTPError", "TimeoutError", "timed out", "Connection", "RemoteDisconnected",
                                "IncompleteRead", "SSL", "gaierror")):
        doing = f"download {version}" if stage == "download" else "check for updates"
        return f"Couldn't reach goldfang.gg to {doing}. Check your internet connection. Goldfang tries again later."
    if error.startswith(("ValueError", "JSONDecodeError")):
        return ("The update didn't pass Goldfang's safety check, so nothing was installed. Goldfang tries again later. "
                f"If this stays, {get}.")
    return f"The update didn't work. Goldfang tries again later. If this stays, {get}."


def settle_update(root: Path) -> None:
    """at the program's start: an installer that was started and didn't replace it is one failed try (2026-12-22: the
    program had already quit, nothing counted it, and each start ran the same installer again)"""
    from . import updater as UP
    try:
        st = UP.load_state(root)
        if st.get("status") != "installing":
            return
        v = str(st.get("latest") or "")
        if not UP.newer(v, _version()):
            UP.save_state(root, status="current", failed_version=None, fails=0)
            return
        fails = (st.get("fails") or 0) + 1 if st.get("failed_version") == v else 1
        UP.save_state(root, status="error", stage="install", failed_version=v, fails=fails,
                      error="the installer started and didn't finish")
    except Exception:  # noqa: BLE001  (never stops the program)
        note_crash(root, *sys.exc_info(), "update")


STALE_H = 6   # the status line turns amber with prices or the last update this many hours old


def status_line(st: dict) -> tuple[str, str]:
    """(level, words) for the window's status line and the tray: "bad" (a problem), "next" (setup's one step left),
    "wait" (no update yet), "stale" (prices or the last update STALE_H+ hours old), "ok". 2026-12-19, the companion
    review: it said "Prices and plans up to date" before any update and with prices a day old"""
    if st.get("problem"):
        return "bad", st["problem"]
    if st.get("characters") == 0 and st.get("setup"):
        return "next", "One step left: log in to the game once with Goldfang ticked in the AddOns list."
    if not st.get("last_run"):
        return "wait", "Getting your first prices and plan ready."
    age_h = max(st.get("prices_age") or 0, time.time() - st["last_run"]) / 3600
    if age_h >= STALE_H:
        return "stale", (f"Prices are {int(age_h)} hours old. Goldfang refreshes them after you play, "
                         "or click Refresh now.")
    return "ok", "Prices and your plan are up to date."


TIP_MAX = 127   # (Windows cuts a tray icon's tooltip at 127 characters)
WINDOW, WINDOW_MIN = (980, 680), (900, 640)   # (the window: wide, with a menu on the left; 2026-12-20 redesign)


def _coin(c) -> str:
    c = int(c or 0)
    return f"{c // 10000:,}g" if c >= 10000 else f"{c // 100}s"


def tray_tip(root: Path) -> str:
    """the tray icon's tooltip (2026-12-20, the companion review: it said only "Goldfang: last run 15:58 ok"): when the
    last update was, and your plan now as the window shows it (addon.plan_now): the best gold an hour, the flips waiting
    and the goal's gold to go. Lines are dropped from the end to fit Windows' limit"""
    lr = last_run(root)
    if not lr.get("t"):
        head = "Goldfang: getting your first prices and plan ready"
    elif not lr.get("ok", True):
        head = "Goldfang: the last update didn't finish. Open Goldfang to see why"
    else:
        head = "Goldfang: updated " + dt.datetime.fromtimestamp(lr["t"]).strftime("%I:%M %p").lstrip("0")
    lines = [head]
    try:
        p = net.read_dict(root / "work" / "plan_now.json")
    except Exception:  # noqa: BLE001  (none before the first update)
        p = None
    if isinstance(p, dict):
        b = p.get("best") or {}
        if b.get("gph"):
            title = str(b.get("title") or "")
            lines.append(f"Best now: {_coin(b['gph'])} an hour" + (f", {title[:48]}" if title else ""))
        if p.get("goal"):
            goal = str(p["goal"])[:40]
            lines.append(f"{goal}: you have the gold" if p.get("ready") else f"{goal}: {_coin(p.get('need'))} to go"
                         + (f", {_coin(p['short'])} short at your pace" if p.get("short") else ", on track" if p.get("level")
                            else f", about {round(p['hours'])} hours" if p.get("hours") and p["hours"] >= 1 else ""))
        if p.get("flips"):
            lines.append(f"{p['flips']} flip{'s' if p['flips'] != 1 else ''} waiting")
    while len(lines) > 1 and len("\n".join(lines)) > TIP_MAX:
        lines.pop()
    return "\n".join(lines)[:TIP_MAX]


_unsaved: dict = {}   # a run's result that couldn't be written (a full drive), kept while the program runs


def save_last_run(root: Path, ok: bool, fault: str = "") -> None:
    rec = {"t": int(time.time()), "ok": bool(ok), "note": run_note(root), "fault": fault}
    p = root / "work" / "companion-run.json"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rec), encoding="utf-8")
        _unsaved.pop(str(root), None)
    except OSError:   # (or the last good run stayed on show)
        _unsaved[str(root)] = rec


# what an update is doing, from the last line its log has (2026-11-29, the owner: a first run with a quest addon's data
# spent ~25 minutes building the levelling route with only "Updating..." to show for it)
STAGES = (("addon:", "Finishing up"), ("report:", "Building your guide and leveling route"),
          ("backup:", "Writing your weekly review"), ("prune:", "Saving a backup"), ("items:", "Tidying old data"),
          ("prices:", "Looking up item names"), ("api:", "Getting auction prices"), ("share:", "Getting auction prices"),
          ("reports:", "Sharing your data"), ("files (", "Reading your game's saved files"), ("=====", "Starting"))


def _route_ships() -> bool:
    """the companion carries the release's checked route (wowgold.release.ROUTE_FILE): it isn't planned here (its file
    only: read on every look at the window while it updates)"""
    from .paths import resource_root
    from .release import ROUTE_FILE
    return (resource_root() / "release" / ROUTE_FILE).is_file()


def stage_words(root: Path) -> str:
    """the update in a few words, while it runs"""
    try:
        with open(root / "work" / "pipeline.log", "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 20_000))
            tail = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    run = tail.rsplit("===== ", 1)
    lines = [l.strip() for l in ("===== " + run[-1] if len(run) > 1 else tail).splitlines() if l.strip()]
    for line in reversed(lines):
        for start, words in STAGES:
            if line.startswith(start):
                # (only when the route is planned here: the companion carries the release's, so a player's runs take
                # seconds, and the note sat on every hourly run. 2026-12-15, the companion review)
                if words.startswith("Building your guide") and not _route_ships() \
                        and not any((root / "work" / "route_cache").glob("route_*.json")):
                    words += " (the first time takes up to half an hour)"
                return words
    return ""


# the sharing answer given in game (Welcome.lua: GoldfangDB.shareChoice {choice, t}; 2026-11-29, the owner: "I want the
# new prompt to ask about sharing"): applied when it's newer than the last choice made here (share_chosen_at)
SHARE_CHOICES = {"levelling": {"enabled": True, "prices": False, "sales": False, "levelling": True, "loot": False, "errors": True},
                 "all": {"enabled": True, "prices": True, "sales": True, "levelling": True, "loot": True, "errors": True},
                 "none": {"enabled": False}}


SHARE_CHOICE_SLACK = 600   # seconds: an in-game answer's time may be this far ahead of the PC's clock


def apply_share_choice(root: Path, db: dict | None = None) -> str | None:
    """the in-game sharing answer into the settings, when it's the newest choice; returns it, or None"""
    s = read_settings(root)
    if db is None:
        try:
            from .luasv import load_savedvariables
            from .paths import discover
            sv = discover(s.get("install_dir"), s.get("account")).saved_variables / "Goldfang.lua"
            db = (load_savedvariables(sv) or {}).get("GoldfangDB") or {}
        except Exception:  # noqa: BLE001  (no game folder or saved file yet)
            return None
    c = db.get("shareChoice") if isinstance(db, dict) else None
    if not isinstance(c, dict) or c.get("choice") not in SHARE_CHOICES:
        return None
    try:
        at = int(c.get("t") or 0)
    except (TypeError, ValueError):
        return None
    s = read_settings(root)   # (again: reading the saved file takes a while, and a setting changed meanwhile was undone)
    # (not one dated ahead of now: 2026-12-02, the security review: any addon can write GoldfangDB, and an answer dated
    # in the year 2286 won over every choice made in the companion after it, so turning sharing off never stuck)
    if at > time.time() + SHARE_CHOICE_SLACK or at <= int(s.get("share_chosen_at") or 0):
        return None
    s.setdefault("share", {}).update(SHARE_CHOICES[c["choice"]])
    s["share_chosen_at"] = at
    write_settings(root, s)
    return c["choice"]


def chosen_here(s: dict) -> dict:
    """a sharing choice made in the companion: newer than any made in game before it"""
    s["share_chosen_at"] = int(time.time())
    return s


def run_note(root: Path) -> str:
    """what the last run couldn't do that a player should know, from its log: the Goldfang server out of reach (2026-11-29,
    the owner: a refused registration showed as "the last update didn't finish")"""
    last = _last_log(root)
    if "feed download skipped" in last:
        return "Couldn't get auction prices from the Goldfang server just now. It tries again on its next update."
    if "share: upload skipped" in last:
        return "Couldn't send your shared data to the Goldfang server just now. It tries again on its next update."
    return ""


def last_run(root: Path) -> dict:
    if str(root) in _unsaved:
        return _unsaved[str(root)]
    try:
        return net.read_dict(root / "work" / "companion-run.json")
    except (OSError, ValueError):
        return {}


def player_words(p: dict) -> tuple[str, str]:
    """a watchdog alert (written for the toolkit's own scheduled task) in a player's words"""
    key = str(p.get("key", ""))
    if key == "noah":
        return "Goldfang", "No new auction prices for a while. Goldfang keeps trying."
    if key.startswith("failing"):
        return "Goldfang", "Goldfang couldn't update its data. It keeps trying; the Discord can help if it doesn't clear."
    if key == "nodb":
        return "Goldfang", "Goldfang hasn't been able to set up its data yet."
    return "Goldfang", str(p.get("text", ""))[:200]


def folder_check(path: str) -> dict:
    """{ok, msg, path}: is this World of Warcraft Forever's folder (or one above it)?"""
    from .paths import find_forever_client
    if not (path or "").strip():
        return {"ok": False, "msg": "Pick the folder World of Warcraft is installed in.", "path": ""}
    try:
        client = find_forever_client(path.strip())
    except Exception:  # noqa: BLE001
        return {"ok": False, "msg": "World of Warcraft Forever isn't in that folder.", "path": path}
    return {"ok": True, "msg": "World of Warcraft Forever found.", "path": str(client.parent)}


def startup_on() -> bool:
    return (Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
            / "Goldfang Companion.lnk").exists()


def _version() -> str:
    from .paths import resource_root
    for toc in (resource_root() / "addon" / "Goldfang" / "Goldfang.toc",):
        try:
            m = re.search(r"^## Version:\s*(\S+)", toc.read_text(encoding="utf-8"), re.M)
            if m:
                return m.group(1)
        except OSError:
            pass
    return "?"


@contextlib.contextmanager
def read_db(root: Path):
    """the companion's database, read-only, closed after (2026-11-29: the window's status, every 4 s, opened it read-write
    and set up its tables each time, unclosed: an update writing then failed with "database table is locked")"""
    from .db import connect_ro
    from .pipeline import load_config
    path = (root / load_config(root)["db_path"]).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    con = connect_ro(path, timeout=2)
    try:
        yield con
    finally:
        con.close()


# your dashboard on goldfang.gg (2026-12-02, server/dash.py): the button shows once the site and server have it, the
# owner's say. 2026-12-03, for the beta (the owner: "Yes, testers get it"): on for everyone (GF_DASHBOARD=0 hides it);
# the page stays out of the site's links and search (build_site DASHBOARD_LINKED)
DASHBOARD = os.environ.get("GF_DASHBOARD") != "0"
SEEN_LINK = "seen-link.txt"   # (the same for a Battle.net account linked to yours: Api.seen_link)
SEEN_MOVE = "seen-move.txt"   # (and for this PC itself moved into another account: Api.seen_move)
SEEN_JOIN = "seen-join.txt"   # (the newest PC join this PC's home screen was shown: Api.seen_join)
SEEN_CLOSE = "seen-close.txt"   # (the window was closed to the tray once, and the player was told: first_close)
CLOSE_NOTE = "Goldfang is still running in the tray and updates after you play. Its icon there opens it again."


def first_close(root: Path, tray) -> bool:
    """the first time the window is closed to the tray after setup, a notification says it's still running there
    (2026-12-20, the companion review: closing it hid it with no word). True: told now"""
    flag = Path(root) / SEEN_CLOSE
    if flag.exists():
        return False
    with contextlib.suppress(OSError):
        flag.write_text("1", encoding="utf-8")
    tray.notify("Goldfang", CLOSE_NOTE)
    return True


def ours_only(fn):
    """a window action only for the companion's own page (2026-11-29, the security pass: pywebview hands its Api to any
    page the window shows, so a web page or file dropped onto it could have changed settings or installed the addon)"""
    import functools

    @functools.wraps(fn)
    def run(self, *a, **kw):
        if self._window is not None:
            import urllib.parse
            try:
                u = urllib.parse.urlparse(self._window.get_current_url() or "")
            except Exception:  # noqa: BLE001
                return None
            if u.hostname not in ("127.0.0.1", "localhost") or not u.path.endswith("/app.html"):
                return None
        return fn(self, *a, **kw)
    return run


SHORT = {"prices": "prices", "sales": "sales", "levelling": "leveling", "loot": "drops", "errors": "errors"}


class Api:
    """what the window's page calls (window.pywebview.api.*); each answer is plain data"""

    def __init__(self, root: Path, tray: "Tray"):
        self._root, self._tray, self._window = root, tray, None

    # -- reading
    def state(self) -> dict:
        from . import share as S
        root = self._root
        s = read_settings(root)
        sh = s.get("share") or {}
        busy = self._tray.busy.locked() and not self._tray.checking
        out = {"version": _version(), "setup": setup_done(root), "busy": busy, "stage": stage_words(root) if busy else "",
               "wow_dir": s.get("install_dir") or "", "startup": startup_on(),
               "share": bool(sh.get("enabled")), "parts_on": sorted(S.parts_on(sh)),
               "parts": [{"key": k, "label": words, "short": SHORT.get(k, k)} for k, (words, _) in S.PARTS.items()]}
        # (when something last got through: it said "On" for days while the server kept nothing. 2026-12-23)
        out["share_last"] = S.last_sent(root)
        if not out["wow_dir"]:   # (the usual places and Battle.net's own record: find_forever_client)
            try:
                from .paths import find_forever_client
                out["wow_dir"] = str(find_forever_client(None).parent)
            except Exception:  # noqa: BLE001
                pass
        out["wow_check"] = folder_check(out["wow_dir"]) if out["wow_dir"] else {
            "ok": False, "msg": "Couldn't find World of Warcraft Forever by itself: pick its folder.", "path": ""}
        out["account"] = None   # (which account's saved files are read: the one played last, unless one is set)
        with contextlib.suppress(Exception):
            from .paths import NO_ACCOUNT, discover
            from .pipeline import load_config
            fixed = load_config(root).get("account")
            fp = discover(out["wow_dir"] or None, fixed)
            ar = fp.client / "WTF" / "Account"
            n = sum(1 for p in ar.iterdir() if p.is_dir() and (p / "SavedVariables").is_dir()) if ar.is_dir() else 0
            if fp.account.name != NO_ACCOUNT:
                out["account"] = {"name": fp.account.name, "count": n, "fixed": bool(fixed)}
        lr = last_run(root)
        out["last_run"] = lr.get("t")
        out["problem"] = ((lr.get("note") or "") if lr.get("ok", True)
                          else "The last update didn't finish. Click Refresh now to try again, or Goldfang tries again "
                               "after you next play.")
        note, serious = match_note(root)
        out["problem"] = sync_problem(root) or unreadable_problem(root) or (note if serious else "") or out["problem"]
        if not lr.get("ok", True) and lr.get("fault") in FAULTS:
            out["problem"] = FAULTS[lr["fault"]][1]
        out["note"] = "" if serious else note
        # (the latest it comes: FALLBACK_H after the last; sooner when you log out or reload in game, run_due)
        out["next_run"] = int((lr.get("t") or time.time()) + FALLBACK_H * 3600) if lr.get("t") else None
        out["prices_age"], out["characters"] = None, None
        region = None
        try:
            with read_db(root) as con:
                out["characters"] = con.execute("SELECT COUNT(*) FROM addon_characters").fetchone()[0]
                region = (con.execute("SELECT region FROM addon_characters WHERE region IS NOT NULL LIMIT 1").fetchone()
                          or [None])[0]
            at = self._feed_at(region) if region else None
            if at:
                out["prices_age"] = max(0, int(time.time()) - at)
        except Exception:  # noqa: BLE001  (before the first run there's nothing to read)
            pass
        # (why there are none yet, under the tile: 2026-12-20, the companion review)
        out["prices_why"] = ("They come with the next update." if region else
                             "Log in to the game once so Goldfang knows your region.")
        out["done"] = done_words(root, out["characters"])
        out["status"], out["status_text"] = status_line(out)
        out["crash"] = last_crash(root)
        out["plan_now"] = None   # (addon.plan_now: written by each update)
        with contextlib.suppress(Exception):
            out["plan_now"] = net.read_dict(root / "work" / "plan_now.json")
        out["your_week"] = None   # (addon.your_week: written by each update, from this PC's own records)
        with contextlib.suppress(Exception):
            out["your_week"] = net.read_dict(root / "work" / "your_week.json")
        if out["your_week"] is None and not busy and not getattr(self, "_week_started", False):
            # (none written yet: a companion just updated, before its next update. 2026-12-19, the owner: "I dont see the
            # dashboards in the app". Worked out once now, from this PC's own records)
            self._week_started = True
            threading.Thread(target=_fill_week, args=(root,), daemon=True, name="your week").start()
        out["week_detail"] = None   # (report.write_weekly: the week's gold sources and best sellers, for Your week)
        with contextlib.suppress(Exception):
            d = net.read_dict(root / "work" / "week_detail.json")
            if isinstance(d, dict) and time.time() - float(d.get("at") or 0) < 8 * 86400:
                out["week_detail"] = {k: d.get(k) or [] for k in ("sources", "sellers")}
        out["reports_sent"] = len(S.state(root).get("reports_sent") or [])
        from . import updater as UP
        u = UP.load_state(root)
        out["auto_update"] = s.get("auto_update") is not False
        out["notifications"] = s.get("notifications") is not False
        from . import alerts as AL
        al = AL.load(root)   # (never the webhook's address, only the end of its number)
        out["alerts"] = {**AL.options(s), "discord": al.get("hook_end") or "", "gone": bool(al.get("gone")),
                         "checked": al.get("checked"), "watching": al.get("watching") or 0, "auctions": al.get("auctions") or 0,
                         "note": al.get("note") or "", "recent": al.get("recent") or []}
        out["alerts"]["playing"] = out["alerts"]["on"] and AL.game_running()   # (quiet while the game is open)
        out["early"] = s.get("update_track") == "early"
        # (the newest update's notes, 2026-12-04: What's new in it, shown under Check for updates)
        out["update"] = {"status": u.get("status") or "", "latest": u.get("latest") or "", "at": u.get("at"),
                         "problem": update_words(u),
                         "notes": [n for n in str(u.get("notes") or "").split("\n") if n.strip()][:12],
                         "checking": self._tray.updating.locked()}
        out["has_review"] = any((root / "reports").glob("weekly-*.html"))
        out["dashboard"] = DASHBOARD or s.get("dashboard") is True   # (settings.json "dashboard": true: the owner's try-out)
        return out

    def _feed_at(self, region: str) -> int | None:
        """when the downloaded price feed's prices are from (read once per new file: it's ~25 MB unpacked)"""
        f = self._root / "data" / f"prices-{region}.json.gz"
        try:
            key = (str(f), f.stat().st_mtime)
        except OSError:
            return None
        if getattr(self, "_feed_key", None) != key:
            from . import pricefeed
            self._feed_key, self._feed_at_v = key, int(pricefeed.load(region, self._root).get("at") or 0) or None
        return self._feed_at_v

    def check_folder(self, path: str) -> dict:
        return folder_check(path)

    def preview(self) -> str:
        from . import share as S
        try:
            from .db import connect
            from .pipeline import load_config
            sh = read_settings(self._root).get("share") or {}
            with read_db(self._root) as con:
                b = S.bundle(con, S.state(self._root).get("last"), parts=S.parts_on(sh))
            words = {"scans": "auction prices", "sales": "auction results", "quests": "quest rewards", "kills": "mob kills",
                     "drops": "drops", "nodes": "gathering", "rates": "time per zone", "errors": "error reports",
                     "pace": "kill pace", "questtimes": "quest times", "paths": "walked routes", "places": "places found",
                     "slow": "slow moments", "week": "weeks of gold an hour by level band", "doors": "doors found",
                     "mobs": "mob spots"}
            got = [f"{len(b.get(k) or [])} {w}" for k, w in words.items() if b.get(k)]
            if not got:
                return "Nothing to send yet: it builds up as you play."
            return ("The next upload would hold: " + ", ".join(got) + ".\nNever: names, accounts, chat, your gold total "
                    "or bags. Only combined numbers are published.")
        except Exception:  # noqa: BLE001
            return "Nothing to send yet: it builds up as you play."

    # -- the first run
    @ours_only
    def pick_folder(self) -> dict:
        import webview
        kind = getattr(webview, "FOLDER_DIALOG", None)
        if kind is None:
            kind = webview.FileDialog.FOLDER
        got = self._window.create_file_dialog(kind) if self._window else None
        if not got:
            return {"path": ""}
        r = folder_check(got[0] if isinstance(got, (list, tuple)) else str(got))
        r["path"] = r.get("path") or (got[0] if isinstance(got, (list, tuple)) else str(got))
        return r

    @ours_only
    def finish_setup(self, d: dict) -> dict:
        root = self._root
        chk = folder_check(str(d.get("wow") or ""))
        if not chk["ok"]:
            return chk
        from . import share as S
        s = read_settings(root)
        s["install_dir"] = chk["path"]
        sh = s.setdefault("share", {})
        sh["enabled"] = bool(d.get("share"))
        chosen = set(d.get("parts") or [])
        for k in S.PARTS:
            sh[k] = k in chosen
        write_settings(root, chosen_here(s))
        fresh = False   # (no Goldfang folder in the game before: the game has to start again to find it)
        if d.get("install", True):
            with contextlib.suppress(Exception):
                from .addon import addon_dir
                from .pipeline import load_config
                fresh = not addon_dir(load_config(root)).is_dir()
            r = self.install_addon()
            if not r["ok"]:
                return r
        with contextlib.suppress(Exception):
            autostart(bool(d.get("startup")))
        (root / "data").mkdir(parents=True, exist_ok=True)
        (root / "data" / "companion.json").write_text(json.dumps({"setup": int(time.time()), "fresh_addon": fresh}),
                                                      encoding="utf-8")
        self._tray.start_loop()
        return {"ok": True, "msg": ""}

    # -- the main window
    @ours_only
    def close_done(self) -> None:
        """the "Done" card closed"""
        p = self._root / "data" / "companion.json"
        try:
            c = net.read_dict(p)
            c["done_seen"] = int(time.time())
            p.write_text(json.dumps(c), encoding="utf-8")
        except (OSError, ValueError):
            pass

    @ours_only
    def run_now(self) -> bool:
        threading.Thread(target=self._tray.run_now, daemon=True).start()
        time.sleep(0.2)
        return True

    @ours_only
    def open_review(self) -> None:
        self._tray.open_report()

    @ours_only
    def set_share(self, on: bool) -> None:
        s = read_settings(self._root)
        s.setdefault("share", {})["enabled"] = bool(on)
        write_settings(self._root, chosen_here(s))

    @ours_only
    def set_part(self, part: str, on: bool) -> None:
        from . import share as S
        if part in S.PARTS:
            s = read_settings(self._root)
            s.setdefault("share", {})[part] = bool(on)
            write_settings(self._root, chosen_here(s))

    @ours_only
    def set_startup(self, on: bool) -> None:
        autostart(bool(on))

    @ours_only
    def set_folder(self, path: str) -> dict:
        r = folder_check(path)
        if r["ok"]:
            s = read_settings(self._root)
            s["install_dir"] = r["path"]
            write_settings(self._root, s)
            r["msg"] = "Saved. " + r["msg"]
        return r

    @ours_only
    def install_addon(self) -> dict:
        try:
            from .addon import addon_dir, install
            from .dataformat import toc_version
            from .pipeline import load_config
            from .updater import newer
            cfg = load_config(self._root)
            have, mine = toc_version(addon_dir(cfg)), _version()
            if have and newer(have, mine):   # (CurseForge's, newer: never put back to this older one; 2026-12-07)
                return {"ok": True, "msg": f"Your Goldfang addon ({have}) is newer than this companion's ({mine}), so it "
                                           "stays. Check for updates to update the companion."}
            where = install(self._root, cfg)
            return {"ok": True, "msg": f"Goldfang addon installed in {where.parent.name}\\{where.name}. /reload in game to use it."}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Couldn't install the addon there ({type(e).__name__}). Is the game folder right?"}

    @ours_only
    def set_auto_update(self, on: bool) -> None:
        s = read_settings(self._root)
        s["auto_update"] = bool(on)
        write_settings(self._root, s)

    @ours_only
    def set_notifications(self, on: bool) -> None:
        s = read_settings(self._root)
        s["notifications"] = bool(on)
        write_settings(self._root, s)

    # -- price alerts (wowgold.alerts)
    @ours_only
    def set_alerts(self, key: str, on: bool) -> None:
        if key in ("on", "cheap", "undercut"):
            self._tray.set_alerts(key, bool(on))

    @ours_only
    def set_webhook(self, url: str = "") -> dict:
        """your Discord channel's webhook saved, once a message has reached it; nothing given: taken out"""
        from . import alerts as AL
        url = str(url or "").strip()
        if not url:
            AL.set_webhook(self._root, None)
            return {"ok": True, "msg": "Removed. Alerts no longer go to Discord."}
        if not AL.webhook_ok(url):
            return {"ok": False, "msg": "That isn't a Discord webhook address. It starts with https://discord.com/api/webhooks/"}
        how = AL.send_discord(url, "Goldfang price alerts", "This channel is set up. Alerts from your companion show here.")
        if how == "gone":
            return {"ok": False, "msg": "Discord doesn't know that webhook. Copy its address again and paste all of it."}
        if how != "sent":
            return {"ok": False, "msg": "Discord didn't take the message just now. Try again in a minute."}
        if not AL.set_webhook(self._root, url):
            return {"ok": False, "msg": "Windows couldn't encrypt the address, so Goldfang didn't keep it."}
        return {"ok": True, "msg": "Saved. A message is in your channel now."}

    @ours_only
    def test_alert(self) -> dict:
        """one made-up alert, to where the real ones go"""
        from . import alerts as AL
        title, text = "Goldfang test alert", "Copper Ore is listed at 1s 10c, usually 1s 54c. This is only a test."
        shown = self._tray.notifications()
        self._tray.notify(title, text)
        url = AL.webhook(self._root)
        how = AL.send_discord(url, title, text) if url else ""
        said = (["a Windows notification"] if shown else []) + (["your Discord channel"] if how == "sent" else [])
        if how and how != "sent":
            return {"ok": False, "msg": "Couldn't send it to Discord." + (" The Windows notification was sent." if shown else "")}
        if not said:
            return {"ok": False, "msg": "There's nowhere to send alerts: Show notifications is off in Settings and no Discord "
                                        "channel is set."}
        return {"ok": True, "msg": "Sent as " + " and to ".join(said) + "." if shown else "Sent to your Discord channel."}

    @ours_only
    def set_early(self, on: bool) -> None:
        """test builds (2026-12-04, the owner: "they can self opt in but give a reasonable notification on what that
        means"; the window asks first). Turned off, this install keeps the build it has until Stable passes it"""
        s = read_settings(self._root)
        s["update_track"] = "early" if on else "stable"
        write_settings(self._root, s)
        if on:
            threading.Thread(target=self._tray.maybe_update, daemon=True).start()

    @ours_only
    def check_updates(self) -> None:
        threading.Thread(target=self._tray.maybe_update, kwargs={"force": True}, daemon=True).start()
        time.sleep(0.3)

    # -- Report a problem (2026-12-19, the owner: "yes do the report a problem button")
    def _report(self, what: str) -> dict:
        from . import share as S
        root, st = self._root, {}
        with contextlib.suppress(Exception):
            st = self.state()
        names = []
        with contextlib.suppress(Exception):
            with read_db(root) as con:
                names = S._names(con)
        with contextlib.suppress(Exception):   # (the game's account folders' names: a WoW account's own name)
            from .paths import discover
            ar = discover(st.get("wow_dir") or None).client / "WTF" / "Account"
            names += [p.name for p in ar.iterdir() if p.is_dir()]
        ctx = [f"companion {st.get('version') or _version()}, Windows {platform.release()}",
               f"status: {st.get('status') or '?'}: {st.get('status_text') or ''}",
               f"addon: {st.get('note') or 'matches'}", f"sharing: {'on' if st.get('share') else 'off'}",
               f"last update: {st.get('last_run') and dt.datetime.fromtimestamp(st['last_run']).isoformat(timespec='minutes')}"]
        with contextlib.suppress(Exception):
            from . import updater as UP
            u = UP.load_state(root)
            if u.get("status") == "error" or u.get("fails"):
                ctx.append(f"update: {u.get('status')} at {u.get('stage') or '?'}, version "
                           f"{u.get('failed_version') or u.get('latest') or '?'}, failed installs {u.get('fails') or 0}: "
                           f"{u.get('error') or ''}")
        crash = st.get("crash")
        if crash:
            ctx.append(f"crash: {crash.get('what')}")
        for name, n in (("pipeline.log", 45), ("crash.log", 25)):
            with contextlib.suppress(OSError):
                lines = (root / "work" / name).read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
                if lines:
                    ctx += [f"-- {name}"] + lines
        return S.problem_report(what, _version(), ctx, names)

    @ours_only
    def report_preview(self, what: str = "") -> dict:
        """what Send would send, every line of it"""
        r = self._report(str(what or "")[:2000])
        return {"text": "\n".join([r["what"], ""] + r["ctx"])}

    @ours_only
    def send_report(self, what: str = "") -> dict:
        from . import share as S
        import urllib.error
        r = self._report(str(what or "")[:2000])
        try:
            S.send_problem(r, self._root)
        except urllib.error.HTTPError as e:
            why = ("You've sent a lot of reports today. Try again tomorrow, or post it on Discord." if e.code == 429
                   else "Goldfang's server didn't take it. Copy the report below and post it on Discord.")
            return {"ok": False, "msg": why, "copy": "\n".join([r["what"], ""] + r["ctx"])}
        except Exception:  # noqa: BLE001
            return {"ok": False, "msg": "Couldn't reach Goldfang just now. Copy the report below and post it on Discord.",
                    "copy": "\n".join([r["what"], ""] + r["ctx"])}
        return {"ok": True, "msg": "Sent. Thank you: reports go straight to Goldfang's author."}

    # -- disk use (2026-12-19, the owner: "yes do ... disk cap")
    @ours_only
    def disk_use(self) -> dict:
        """{bytes, parts: {name: bytes}}: the data folder's size, measured when asked (Settings)"""
        parts = {}
        for name, rel in (("database", "data/wowgold.sqlite"), ("backups", "data/backups"), ("game file copies", "work/raw"),
                          ("price snapshots", "work/api"), ("updates", "work/updates")):
            parts[name] = _size(self._root / rel)
        total = _size(self._root)
        return {"bytes": total, "parts": parts}

    @ours_only
    def free_space(self) -> dict:
        """old copies, backups and installers removed now (as each update does), not waiting for the next update"""
        if not self._tray.busy.acquire(blocking=False):
            return {"ok": False, "msg": "An update is running. Try again when it's finished."}
        try:
            before = _size(self._root)
            free_up(self._root)
            freed = max(0, before - _size(self._root))
        finally:
            self._tray.busy.release()
        return {"ok": True, "msg": f"Freed {_mb(freed)}." if freed >= 1_000_000 else "Nothing more to free just now.",
                **self.disk_use()}

    @ours_only
    def open_data_folder(self) -> None:
        os.startfile(str(self._root))   # noqa: S606

    @ours_only
    def open_link(self, url: str) -> None:
        import urllib.parse
        u = urllib.parse.urlparse(str(url))
        # (only our own links, the host exactly: "https://goldfang.gg.evil.com" or "https://goldfang.gg@evil.com" not)
        if u.scheme == "https" and u.hostname in ("goldfang.gg", "discord.gg") and not u.username and not u.password:
            os.startfile(url)   # noqa: S606

    @ours_only
    def open_dashboard(self) -> dict:
        """your dashboard on goldfang.gg, logged in (share.dashboard_login): the page opened, and the code for a phone"""
        from . import share as S
        try:
            d = S.dashboard_login(self._root)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Couldn't reach Goldfang just now ({type(e).__name__}). Try again in a minute."}
        try:
            os.startfile(d["url"])   # noqa: S606  (our own page: share.DASHBOARD_PAGE)
        except OSError:   # (no default browser: the address to open by hand)
            return {"ok": True, "msg": f"Open {d['url']} in your browser. On your phone: goldfang.gg/me.html and the "
                                       f"code {d['short']} (10 minutes)."}
        return {"ok": True, "msg": f"Opened in your browser. On your phone: goldfang.gg/me.html and the code {d['short']} "
                                   "(10 minutes)."}

    # your account (2026-12-19, server/dash.py): a new PC keeps your dashboard and stats, by Battle.net or a move code
    @ours_only
    def account_status(self) -> dict:
        """{ok, bnet, pcs, id, joins, new_join, links, new_link, moved, new_move}: new_join, a PC that joined since the
        newest this PC was shown (seen_join); new_link, the same for a Battle.net account linked to yours (seen_link);
        new_move, for this PC itself joining another account (seen_move)"""
        from . import share as S
        try:
            a = {"ok": True, **S.account_status(self._root)}
        except Exception:  # noqa: BLE001
            return {"ok": False}
        a["new_join"] = bool(a["joins"]) and a["joins"][0]["t"] > self._seen(SEEN_JOIN)
        a["new_link"] = bool(a.get("links")) and a["links"][0]["t"] > self._seen(SEEN_LINK)
        a["new_move"] = bool(a.get("moved")) and a["moved"]["t"] > self._seen(SEEN_MOVE)
        return a

    def _seen(self, name: str) -> int:
        try:
            return int((Path(self._root) / name).read_text(encoding="utf-8").strip() or 0)
        except (OSError, ValueError):
            return 0

    def _saw(self, name: str, t) -> dict:
        try:
            t = int(t)
            if t > self._seen(name):
                (Path(self._root) / name).write_text(str(t), encoding="utf-8")
        except (OSError, ValueError, TypeError):
            return {"ok": False}
        return {"ok": True}

    @ours_only
    def seen_join(self, t) -> dict:
        """the home screen's Got it on "A PC joined your account": not shown again for that join"""
        return self._saw(SEEN_JOIN, t)

    @ours_only
    def seen_link(self, t) -> dict:
        """the same for "A Battle.net account was linked": by its Got it, or your own sign-in from this window"""
        return self._saw(SEEN_LINK, t)

    @ours_only
    def seen_move(self, t) -> dict:
        """the same for "This PC joined another account" """
        return self._saw(SEEN_MOVE, t)

    def _moved_myself(self) -> None:
        """this PC joined an account by a code typed here or a sign-in started here: nothing to be told about"""
        from . import share as S
        with contextlib.suppress(Exception):
            self._saw(SEEN_MOVE, S.account_status(self._root)["moved"]["t"])

    @ours_only
    def sign_in_bnet(self) -> dict:
        """Battle.net's sign-in opened in the browser (through Goldfang's server, share.bnet_sign_in)"""
        from . import share as S
        import urllib.error
        # (2026-12-19, the security review: the browser comes back here, to this PC, and this companion finishes it)
        old = getattr(self, "_bnet_catcher", None)
        if old:
            old.stop()
        try:
            catcher = S.BnetCatcher(self._root, on_done=lambda r: r.get("joined") and self._moved_myself()).start()
        except OSError:
            return {"ok": False, "msg": "Couldn't get ready to sign in on this PC. Try again in a minute."}
        self._bnet_catcher = catcher
        try:
            url = S.bnet_sign_in(self._root, port=catcher.port)
        except urllib.error.HTTPError as e:
            catcher.stop()
            if e.code == 503:
                return {"ok": False, "msg": "Signing in with Battle.net isn't ready on Goldfang's server yet. A move code "
                                            "works meanwhile."}
            if e.code == 429:
                return {"ok": False, "msg": "That's a lot of sign-ins in an hour. Try again later."}
            return {"ok": False, "msg": f"Couldn't start the sign-in just now ({e.code}). Try again in a minute."}
        except Exception:  # noqa: BLE001
            catcher.stop()
            return {"ok": False, "msg": "Couldn't reach Goldfang just now. Try again in a minute."}
        try:
            os.startfile(url)   # noqa: S606  (Goldfang's own server, checked by share.bnet_sign_in)
        except OSError:
            return {"ok": True, "msg": f"Open this in your browser to sign in: {url}"}
        return {"ok": True, "msg": "Battle.net's sign-in page opened in your browser. Sign in there, and this line "
                                   "updates when you're done."}

    @ours_only
    def move_code(self) -> dict:
        from . import share as S
        try:
            m = S.move_code(self._root)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Couldn't get a move code just now ({type(e).__name__}). Try again in a minute."}
        return {"ok": True, "code": m["code"], "msg": f"Your move code is {m['code']}. Type it into the companion on your "
                                                      f"other PC within {m['minutes']} minutes. It works once."}

    @ours_only
    def new_key(self) -> dict:
        """a new key for this install (share.rotate_token; 2026-12-20, the security review's L3): a copy of the old one
        stops working, and every dashboard login of the account ends. Same install and account, so nothing is lost"""
        from . import share as S
        try:
            unlinked = S.rotate_token(self._root)
        except Exception:  # noqa: BLE001
            return {"ok": False, "msg": "Couldn't reach Goldfang just now, so nothing changed. Try again in a minute."}
        return {"ok": True, "msg": "Done. This PC has a new key, and the old one no longer works anywhere. Every browser "
                                   "is logged out of your dashboard: open it again from here. If a PC you don't know is "
                                   "in your account, remove it in My dashboard under Your PCs."
                                   + (" Battle.net was unlinked, so sign in with it again if you use it." if unlinked else "")}

    @ours_only
    def move_here(self, code: str) -> dict:
        from . import share as S
        import urllib.error
        try:
            r = S.move_here(str(code or "")[:20], self._root)
        except urllib.error.HTTPError as e:
            if e.code == 403:
                return {"ok": False, "msg": "That code isn't right, or it's more than 30 minutes old. Make a new one on "
                                            "your other PC."}
            if e.code == 429:
                return {"ok": False, "msg": "Too many wrong codes. Try again in an hour."}
            return {"ok": False, "msg": f"Couldn't move just now ({e.code}). Try again in a minute."}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Couldn't reach Goldfang just now ({type(e).__name__}). Try again in a minute."}
        if not r["joined"]:
            return {"ok": True, "msg": "This PC was already in that account. Nothing changed."}
        self._moved_myself()
        return {"ok": True, "msg": "Done. This PC is now in the same account as your other PC, so your dashboard shows "
                                   "both and your stats carry on."}

    @ours_only
    def quit(self) -> None:
        self._tray.quit()


def dark_title_bar(title: str) -> None:
    """The window's title bar dark, as the page under it (Windows 10 20H1+ dark mode; Windows 11 the exact colour)"""
    if os.name != "nt":
        return
    import ctypes
    with contextlib.suppress(Exception):
        hwnd = 0
        for _ in range(40):   # (the window exists a moment after the loop starts)
            hwnd = ctypes.windll.user32.FindWindowW(None, title)
            if hwnd:
                break
            time.sleep(0.05)
        if not hwnd:
            return
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))            # dark mode
        caption, text = ctypes.c_int(0x00050507), ctypes.c_int(0x00D3E1E9)                  # COLORREF: 0x00BBGGRR
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))  # caption colour (Win 11)
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text), ctypes.sizeof(text))        # caption text (Win 11)


BRIDGE_INTERNAL = ("pywebviewMoveWindow", "pywebviewEventHandler", "pywebviewAsyncCallback")


def bridge_allowed(api, name) -> bool:
    """a call from the window's page that may reach Python: one of the Api's own public methods by its plain name, or one
    of pywebview's own (2026-12-02, the security review: pywebview walks a dotted name attribute by attribute, so a page
    in the window could call "_tray.quit" or "_window.gui.os.system", which no ours_only check stands in front of)"""
    if not isinstance(name, str) or name in BRIDGE_INTERNAL:
        return isinstance(name, str)
    if not name or "." in name or name.startswith("_") or not name.isidentifier():
        return False
    return callable(getattr(type(api), name, None))


def guard_bridge(api) -> None:
    """pywebview's js_bridge_call wrapped with bridge_allowed, where it's defined and where the window imports it"""
    import webview.util as U
    real = getattr(U.js_bridge_call, "_goldfang_real", U.js_bridge_call)

    def guarded(window, func_name, param, value_id):
        if not bridge_allowed(api, func_name):
            return None
        return real(window, func_name, param, value_id)
    guarded._goldfang_real = real
    U.js_bridge_call = guarded
    try:
        import webview.platforms.edgechromium as E
        E.js_bridge_call = guarded
    except Exception:  # noqa: BLE001  (another web view: util's is the one it calls)
        pass


def run_app(root: Path, show: bool, updated: bool = False) -> bool:
    """The window and the tray (pywebview's loop on this thread, the tray's on its own). False: no web view here (the
    old setup window and tray instead)."""
    try:
        import webview
    except Exception:  # noqa: BLE001
        return False
    from .paths import resource_root
    page = resource_root() / "wowgold" / "ui" / "app.html"
    if not page.is_file():
        page = Path(__file__).resolve().parent / "ui" / "app.html"
    tray = Tray(root)
    api = Api(root, tray)
    guard_bridge(api)
    first = not setup_done(root)
    # (2026-12-20, the owner: "not keen on having to scroll for everything": a wide window with a menu on the left and
    # pages that fit it, no smaller than 900 x 640)
    w = webview.create_window("Goldfang", url=str(page), js_api=api, width=WINDOW[0], height=WINDOW[1], resizable=True,
                              min_size=WINDOW_MIN,
                              hidden=not (show or first), background_color="#070505")
    api._window, tray.window = w, w

    def closing():
        if not setup_done(root) or tray.quitting:
            tray.quit(from_window=True)
            return True
        w.hide()   # (closed: it keeps running by the clock)
        first_close(root, tray)
        return False
    w.events.closing += closing

    def no_drops():
        """nothing dropped onto the window opens in it (WebView2's AllowExternalDrop; 2026-12-02, the security review: a
        file or link dropped on it was a way to load a page of someone else's into it)"""
        try:
            w.native.webview.AllowExternalDrop = False
        except Exception:  # noqa: BLE001  (an older WebView2 runtime: the bridge's guard still holds)
            pass
    w.events.loaded += no_drops

    def started():
        dark_title_bar("Goldfang")
        tray.start_tray()
        if setup_done(root):
            tray.start_loop()
            threading.Thread(target=tray.sync_addon, args=(updated,), daemon=True).start()
        tray.update_later()
        threading.Thread(target=tray.watch_show, daemon=True).start()
    try:
        webview.start(started, gui="edgechromium", private_mode=True)
    except Exception:  # noqa: BLE001  (no WebView2: the old windows)
        return False
    return True


MUTEX = "GoldfangCompanionRunning"   # (tools/companion.iss's AppMutex: the installer asks you to close it first)
_mutex = None
ALIVE_MUTEX = "GoldfangCompanionAlive"   # (held until the process ends: companion.iss's InitializeSetup waits for it)
_alive = None


APP_ID = "Goldfang.Companion"   # (tools/companion.iss gives its shortcuts the same AppUserModelID)


def app_identity() -> None:
    """Windows' name for this program: its notifications say "Goldfang Companion" with the Start menu shortcut's icon
    (2026-11-29, the owner: "logo is inverted colours": without one, Windows showed "GoldfangCompanion.exe" and an
    icon it had cached in negative)"""
    if os.name == "nt":
        with contextlib.suppress(Exception):
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)


def release_instance() -> None:
    """let go of the one-at-a-time mutex (the installer waits for it to go before replacing the program)"""
    global _mutex
    if _mutex and os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.CloseHandle(_mutex)
        _mutex = None


def single_instance() -> bool:
    """One companion at a time (2026-11-28): a named Windows mutex, held while it runs; False when one already is"""
    global _mutex
    if os.name != "nt":
        return True
    import ctypes
    k = ctypes.windll.kernel32
    _mutex = k.CreateMutexW(None, False, MUTEX)
    first = k.GetLastError() != 183   # (ERROR_ALREADY_EXISTS)
    global _alive
    if first and not _alive:
        # (2026-12-05, the review: an update lets go of MUTEX before it starts the installer, so setup didn't wait for
        # the program to end; this one goes only with the process: companion.iss waits for it in a silent install)
        _alive = k.CreateMutexW(None, False, ALIVE_MUTEX)
    return first


# ---------------------------------------------------------------------------- self-test (for the build)
def selftest(out: Path) -> dict:
    """Checks a build can find its resources, import everything and dry-run the bundled addon. Writes selftest.json."""
    from .paths import resource_root
    os.environ["WOWGOLD_HOME"] = str(out)
    res = {"frozen": bool(getattr(sys, "frozen", False)), "resources": str(resource_root()), "checks": {}}
    rr = resource_root()
    for name, p in (("addon", rr / "addon" / "Goldfang" / "Goldfang.toc"), ("guide", rr / "addon" / "Goldfang_Guide" / "Goldfang_Guide.toc"),
                    ("test client", rr / "tests" / "wow_mock.lua"),
                    ("events", rr / "wowgold" / "events.json"), ("licence", rr / "LICENSE"), ("credits", rr / "CREDITS.md")):
        res["checks"][name] = p.is_file()
    res["checks"]["classic dump"] = any((rr / "data" / "cmangos").glob("*.sql.gz"))
    res["checks"]["window page"] = (rr / "wowgold" / "ui" / "app.html").is_file()
    try:
        import lupa  # noqa: F401
        import pandas  # noqa: F401
        import pystray  # noqa: F401
        import webview  # noqa: F401  (the window)
        from . import updater as UP   # (its own updates: the signature check works in the build)
        res["checks"]["updates"] = len(__import__("base64").b64decode(UP.PUBLIC_KEY)) == 32 and not UP.verify({"sig": ""})
        from . import addon, analytics, db, dryrun, pipeline, share, watchdog  # noqa: F401
        con = db.connect(out / "data" / "wowgold.sqlite")
        res["checks"]["database"] = con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] > 10
        r = dryrun.run(dryrun.SRC, None, src=dryrun.SRC)
        res["checks"]["dry run"] = not r["errors"]
        res["dryrun_errors"] = r["errors"][:3]
        res["checks"]["events loaded"] = bool(analytics.load_events())
        # (the checked route every player follows, this planner's: 2026-12-02)
        from .release import shipped_route
        sr = shipped_route()
        res["checks"]["route"] = bool(sr) and all(f in sr["steps"] for f in ("H", "A"))
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"
        res["trace"] = traceback.format_exc()[-2000:]
    res["ok"] = all(res["checks"].values()) and "error" not in res
    out.mkdir(parents=True, exist_ok=True)
    (out / "selftest.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def _fill_week(root: Path) -> None:
    """work/your_week.json from this PC's own records, when no update has written it yet (no level-band comparison:
    that comes with the next update)"""
    with contextlib.suppress(Exception):
        from . import addon as W
        p = root / "work" / "your_week.json"
        if p.exists():
            return
        with read_db(root) as con:
            W.write_your_week(root, con, {})


# ---------------------------------------------------------------------------- disk use
def _size(p: Path) -> int:
    try:
        if p.is_file():
            return p.stat().st_size
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    except OSError:
        return 0


def _mb(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{max(1, round(n / 1e6))} MB"


def free_up(root: Path) -> None:
    """what each update prunes, now: game file copies past keep_raw_days, backups past keep_backups, price snapshots past
    keep_api_raw_days, and installers already installed (2026-12-19, the companion review: 4.9 GB here)"""
    from .pipeline import load_config, newest_copies, prune_snapshots
    from .backup import prune as prune_backups
    cfg = load_config(root)
    with contextlib.suppress(Exception):
        keep = set()   # (the copy in use of each file stays, however old; no database: none in use)
        with contextlib.suppress(FileNotFoundError), read_db(root) as con:
            keep = newest_copies(con)
        prune_snapshots(root / cfg["raw_dir"], int(cfg["keep_raw_days"]), keep)
    with contextlib.suppress(Exception):
        prune_snapshots(root / cfg["api_raw_dir"], int(cfg["keep_api_raw_days"]))
    with contextlib.suppress(Exception):
        prune_backups(root / cfg["backup_dir"], int(cfg["keep_backups"]))
    for p in (root / "work" / "updates").glob("GoldfangCompanionSetup-*.exe"):
        with contextlib.suppress(Exception):
            from .updater import newer
            if not newer(p.stem.split("-", 1)[1], _version()):   # (installed already, or older)
                p.unlink()


# ---------------------------------------------------------------------------- the crash log
# (2026-12-19, the owner approved a crash log for the companion): an error nothing caught, in the window's code, a
# background thread or at the start, written with its full traceback to work/crash.log in the data folder (kept on
# this PC, never sent; the newest CRASH_MAX bytes kept). The window says so for CRASH_DAYS after, with where the file is
CRASH_MAX, CRASH_DAYS = 200_000, 3


def note_crash(root: Path, exc_type, exc, tb, where: str = "") -> None:
    with contextlib.suppress(Exception):
        p = root / "work" / "crash.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        entry = f"== {dt.datetime.now().isoformat(timespec='seconds')} {_version()} {where}\n{text}\n"
        old = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        keep = old + entry
        if len(keep) > CRASH_MAX:
            keep = keep[-CRASH_MAX:]
            if "\n== " in keep:   # (cut at an entry's start, not mid-traceback)
                keep = keep[keep.index("\n== ") + 1:]
        p.write_text(keep, encoding="utf-8")


def install_crash_log(root: Path) -> None:
    before = sys.excepthook

    def hook(t, e, tb):
        note_crash(root, t, e, tb, "main")
        before(t, e, tb)
    sys.excepthook = hook
    threading.excepthook = lambda a: note_crash(root, a.exc_type, a.exc_value, a.exc_traceback,
                                                f"thread {getattr(a.thread, 'name', '?')}")


def last_crash(root: Path, now: float | None = None) -> dict | None:
    """{t, what} of the newest crash within CRASH_DAYS (what: the error's own line), or None"""
    try:
        text = (root / "work" / "crash.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    i = text.rfind("== ")
    if i < 0:
        return None
    head, _, body = text[i + 3:].partition("\n")
    try:
        t = dt.datetime.fromisoformat(head.split()[0]).timestamp()
    except (ValueError, IndexError):
        return None
    if (now or time.time()) - t > CRASH_DAYS * 86400:
        return None
    lines = [ln for ln in body.splitlines() if ln.strip()]
    return {"t": int(t), "what": (lines[-1] if lines else "")[:160]}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--selftest"]:
        r = selftest(Path(argv[1]) if len(argv) > 1 else Path.cwd() / "selftest")
        return 0 if r["ok"] else 1
    if argv[:1] == ["--run-once"]:   # one pipeline run, no tray (e.g. --run-once --steps files)
        root = home()
        root.mkdir(parents=True, exist_ok=True)
        return run_pipeline(root, argv[1:])
    root = home()
    root.mkdir(parents=True, exist_ok=True)
    install_crash_log(root)
    app_identity()
    if not single_instance():
        # (already running: ask it to show its window, unless this is the start-with-Windows one)
        if "--tray" not in argv:
            with contextlib.suppress(OSError):
                (root / "work").mkdir(parents=True, exist_ok=True)
                (root / "work" / "show.flag").write_text("1", encoding="utf-8")
        return 0
    settle_update(root)
    if "--classic" not in argv and run_app(root, show="--tray" not in argv, updated="--updated" in argv):
        os._exit(0)   # (closed: not waiting on an update's threads; Tray.quit)
    if not setup_done(root) and not setup_window(root):
        return 0
    Tray(root).main()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
