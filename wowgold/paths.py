"""Locate the WoW Forever client and its data files without hard-coding paths.

Order: explicit config (wowgold.toml) > registry Uninstall entry > common install folders.
The Forever client folder is the sub-folder whose .flavor.info names flavor `wowf`.
"""
from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from pathlib import Path

try:
    import winreg  # type: ignore
except ImportError:  # non-Windows (tests)
    winreg = None

FOREVER_FLAVOR = "wowf"
_COMMON = [r"C:\Program Files (x86)\World of Warcraft", r"C:\Program Files\World of Warcraft",
           r"C:\Games\World of Warcraft", r"D:\World of Warcraft", r"D:\Games\World of Warcraft"]


def _registry_install_dirs() -> list[Path]:
    if winreg is None:
        return []
    out = []
    for root in (r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            name = winreg.QueryValueEx(sub, "DisplayName")[0]
                            if "World of Warcraft" in name:
                                loc = winreg.QueryValueEx(sub, "InstallLocation")[0]
                                if loc:
                                    out.append(Path(loc))
                    except OSError:
                        continue
        except OSError:
            continue
    return out


# the usual World of Warcraft folders under each drive (2026-12-15, the companion review: only C: and D: were looked at, so
# a game on E: or under Games\Battle.net meant picking the folder by hand)
_UNDER_DRIVE = ("World of Warcraft", r"Games\World of Warcraft", r"Games\Battle.net\World of Warcraft",
                r"Battle.net\World of Warcraft", r"Program Files (x86)\World of Warcraft", r"Program Files\World of Warcraft",
                r"Blizzard\World of Warcraft", r"Blizzard Games\World of Warcraft")


def _drives() -> list[str]:
    """the fixed drives' letters ("C:\\"), C first; [] off Windows"""
    if os.name != "nt":
        return []
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        kinds = ctypes.windll.kernel32.GetDriveTypeW
    except Exception:  # noqa: BLE001
        return []
    out = []
    for i in range(26):
        if mask & (1 << i):
            d = f"{chr(65 + i)}:\\"
            if kinds(d) == 3:   # (DRIVE_FIXED: not a CD, a network or a removable drive, which could hang or prompt)
                out.append(d)
    return sorted(out, key=lambda d: (d != "C:\\", d))


def _battlenet_dirs(path: Path | None = None) -> list[Path]:
    """the World of Warcraft folders Battle.net's own install record names (%ProgramData%\\Battle.net\\Agent\\product.db:
    a binary file with each game's folder in it as text)"""
    import re
    p = path or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Battle.net" / "Agent" / "product.db"
    try:
        data = p.read_bytes()[:4_000_000]
    except OSError:
        return []
    out = []
    for m in re.finditer(rb"[A-Za-z]:[/\\][^\x00-\x1f\x7f]{0,300}?World of Warcraft", data):   # (its text is UTF-8)
        d = Path(m.group().decode("utf-8", errors="replace").replace("/", "\\"))
        if d not in out:
            out.append(d)
    return out


def _candidates() -> list[Path]:
    return (_registry_install_dirs() + _battlenet_dirs() + [Path(p) for p in _COMMON]
            + [Path(d) / sub for d in _drives() for sub in _UNDER_DRIVE])


def _forever_in(base: Path) -> Path | None:
    own = base / ".flavor.info"   # the _forever_ folder itself was picked (the setup's Browse)
    if own.is_file() and FOREVER_FLAVOR in own.read_text(encoding="utf-8", errors="replace").split():
        return base
    for sub in base.iterdir():
        fi = sub / ".flavor.info"
        if fi.is_file() and FOREVER_FLAVOR in fi.read_text(encoding="utf-8", errors="replace").split():
            return sub
    return None


def find_forever_client(install_dir: str | Path | None = None) -> Path:
    candidates = [Path(install_dir)] if install_dir else _candidates()
    seen = set()
    for base in candidates:
        if base in seen or not base.is_dir():
            continue
        seen.add(base)
        with contextlib.suppress(OSError):   # (a folder Windows won't let you read: the other places are still looked in)
            got = _forever_in(base)
            if got:
                return got
    raise FileNotFoundError("World of Warcraft Forever wasn't found: pick your World of Warcraft folder (the one with "
                            "_forever_ in it) in the companion's Setup")


NO_ACCOUNT = "(none yet)"


@dataclass
class ForeverPaths:
    client: Path
    account: Path

    @property
    def saved_variables(self) -> Path:
        return self.account / "SavedVariables"

    @property
    def addons(self) -> Path:
        return self.client / "Interface" / "AddOns"

    @property
    def appdata(self) -> Path:
        return self.addons / "TradeSkillMaster_AppHelper" / "AppData.lua"

    def sv(self, name: str) -> Path:
        return self.saved_variables / name


def discover(install_dir: str | Path | None = None, account: str | None = None) -> ForeverPaths:
    client = find_forever_client(install_dir)
    acct_root = client / "WTF" / "Account"
    if account:
        acct = acct_root / account
    else:
        accts = [p for p in acct_root.iterdir() if p.is_dir() and (p / "SavedVariables").is_dir()
                 and p.name != "SavedVariables"] if acct_root.is_dir() else []
        # most recently written SavedVariables wins. None yet (the game hasn't been played with addons on this PC):
        # a placeholder account with no files, so installing the addon still works and the files step skips
        acct = max(accts, key=lambda p: (p / "SavedVariables").stat().st_mtime) if accts else acct_root / NO_ACCOUNT
    return ForeverPaths(client, acct)


def project_root() -> Path:
    """Where the data lives (the database, logs, settings): WOWGOLD_HOME, else the project folder. The packaged
    companion sets WOWGOLD_HOME to %LOCALAPPDATA%/Goldfang."""
    return Path(os.environ.get("WOWGOLD_HOME", Path(__file__).resolve().parent.parent))


def resource_root() -> Path:
    """Where the read-only files are (the addon source, the Classic dump, the test client): the project folder, or
    inside the packaged companion (PyInstaller's bundle folder)."""
    import sys
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
