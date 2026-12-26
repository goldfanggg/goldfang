"""The companion's own updates (2026-11-28, the owner: "can we host it and have it auto update?"; chose: it installs
by itself, keeps the addon up to date too, and the update information is signed with a key only the owner's PC has).

Once an hour, after its update, the companion reads latest.json on goldfang.gg:
    {"version": "0.25.0", "url": "https://goldfang.gg/.../GoldfangCompanionSetup-0.25.0.exe", "sha256": "...",
     "size": 49000000, "notes": "...", "sig": "<Ed25519 signature, base64, of the rest as canonical JSON>"}
A newer version whose signature checks with PUBLIC_KEY (tools/publish_companion.py signs it with the private key) is
downloaded from goldfang.gg only, its SHA-256 checked, then run silently: the installer replaces the program and starts
it again (tools/companion.iss's [Run], --updated), and the new one puts its addon into the game folder. Anything wrong
(no signature, a bad one, another host, a different file) and nothing is installed.

2026-12-01, the second security pass: the manifest also carries "issued" and "expires" (signed with the rest;
MANIFEST_DAYS after it was made). One past its expiry, or without one, is refused: someone who took over the host
couldn't install anything, but could have served an old manifest for ever so companions stopped updating. Each release
signs a new one; `python tools/publish_companion.py --resign` refreshes it when there's been no release for a while.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import net

# the owner's update key (tools/publish_companion.py --keygen made it; the private half stays on their PC)
PUBLIC_KEY = "IrTJWwddaaYuMpixLtUJ1jbY/S6rmjc49v3I/R53S7A="
# the owner's backup key (tools/publish_companion.py --backup-key; kept off the PC): a manifest signed with it is
# trusted too, so losing the main key doesn't strand installed companions
BACKUP_KEYS: tuple = ("1zmjQskdmYXO0JC6azl0PB/jklnJWvpufURBdeg6irA=",)   # 2026-11-29, on the owner's external drive
MANIFEST_URL = "https://goldfang.gg/beta/RMShcObxOPxk/latest.json"
# test builds (2026-12-04, the owner: "they can self opt in but give a reasonable notification on what that means"): a
# player who ticks Settings > Get test builds early reads this too; everyone else reads MANIFEST_URL, the stable track
EARLY_URL = MANIFEST_URL.rsplit("/", 1)[0] + "/early.json"
HOSTS = ("goldfang.gg",)
MAX_SIZE = 300_000_000
UA = "GoldfangCompanion"


def canonical(m: dict) -> bytes:
    """the bytes the signature covers: everything but "sig", keys sorted, no spaces"""
    return json.dumps({k: v for k, v in m.items() if k != "sig"}, sort_keys=True, separators=(",", ":")).encode()


def verify(m: dict, public_key: str = None) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    for key in ([public_key] if public_key else [PUBLIC_KEY, *BACKUP_KEYS]):
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(base64.b64decode(m.get("sig") or ""), canonical(m))
            return True
        except (InvalidSignature, ValueError, TypeError):
            pass
    return False


def vtuple(v: str) -> tuple:
    out = []
    for part in str(v or "0").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out + [0] * (4 - len(out)))


def newer(latest: str, current: str) -> bool:
    return vtuple(latest) > vtuple(current)


def ours(url: str) -> bool:
    u = urllib.parse.urlparse(str(url))
    return u.scheme == "https" and u.hostname in HOSTS


def _get(url: str, timeout=60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    with net.urlopen(req, timeout=timeout) as r:
        return net.read(r, MAX_SIZE)   # (a dropped connection is a ConnectionError, never short data: 2026-12-22)


MANIFEST_DAYS = 90             # a manifest's life: each release (or --resign) signs a new one
CLOCK_SLACK = 2 * 86400        # a PC clock that's a day or two out doesn't stop updates


MAX_MANIFEST = 64_000         # bytes: a manifest is a few hundred


def check(current: str, url: str = MANIFEST_URL, fetch=_get, public_key: str = None, now: float | None = None,
          seen: dict | None = None, track: str | None = None) -> dict | None:
    """the signed manifest when it names a newer version, else None. seen: {"issued": the newest manifest's issue time
    seen before}, refused if this one's older, and set to this one's (2026-12-02, the security review: an old signed
    manifest, still in date, could be served to hold installs back from a fix)"""
    if not ours(url):
        return None
    data = fetch(url, 30)
    if len(data) > MAX_MANIFEST:
        raise ValueError("the update information is too big")
    m = json.loads(data)
    if not isinstance(m, dict) or not verify(m, public_key):
        raise ValueError("the update information isn't signed by Goldfang")
    exp = m.get("expires")
    if not isinstance(exp, int) or isinstance(exp, bool):
        raise ValueError("the update information has no expiry date (an old copy?)")
    if (time.time() if now is None else now) > exp + CLOCK_SLACK:
        raise ValueError("the update information has expired: if this lasts, tell the Goldfang Discord")
    if not (ours(m.get("url")) and isinstance(m.get("sha256"), str) and len(m["sha256"]) == 64):
        raise ValueError("the update information is malformed")
    # (the track it was signed for, when it names one: 2026-12-20, the security review, early.json served as latest.json
    # gave Stable players a test build. Manifests from before 0.29.110 name none)
    if track and "track" in m and m["track"] != track:
        raise ValueError("the update information is for the other release track")
    if seen is not None:
        issued = m.get("issued") if isinstance(m.get("issued"), int) and not isinstance(m.get("issued"), bool) else 0
        if issued < int(seen.get("issued") or 0):
            raise ValueError("the update information is older than one seen before")
        seen["issued"] = max(issued, int(seen.get("issued") or 0))
    return m if newer(m.get("version"), current) else None


def check_track(current: str, early: bool = False, url: str | None = None, fetch=_get, public_key: str = None,
                now: float | None = None, seen: dict | None = None) -> dict | None:
    """the update for this install's track: Stable reads latest.json; Early (test builds) reads early.json as well and
    takes whichever is newer, so a fix put straight on Stable reaches testers too. url: one file only (settings.json
    "update_url", the owner's try-outs). seen: each file's newest issue time seen ("issued", "issued_early"). Raises only
    when no file could be read"""
    seen = {} if seen is None else seen
    if url:
        # (its own issue time: 2026-12-05, the review, a try-out's newer manifest was kept as Stable's, so with update_url
        # taken out again latest.json read as "older than one seen before" until the next release)
        s = {"issued": seen.get("issued_url") or 0}
        m = check(current, url, fetch, public_key, now, s)
        seen["issued_url"] = s["issued"]
        return m
    files = [("issued", MANIFEST_URL, "stable")] + ([("issued_early", EARLY_URL, "early")] if early else [])
    best, errors = None, []
    for key, u, track in files:
        s = {"issued": seen.get(key) or 0}
        try:
            m = check(current, u, fetch, public_key, now, s, track)
        except Exception as e:  # noqa: BLE001  (one track's file missing or bad: the other's still counts)
            errors.append(e)
            continue
        seen[key] = s["issued"]
        if m and (best is None or newer(m.get("version"), best.get("version"))):
            best = m
    if len(errors) == len(files):
        raise errors[0]
    return best


def download(m: dict, folder: Path, fetch=_get) -> Path:
    """the installer, its SHA-256 checked against the signed manifest"""
    data = fetch(m["url"], 300)
    if len(data) > MAX_SIZE or (m.get("size") and len(data) != int(m["size"])):
        raise ValueError("the update isn't the size it should be")
    if hashlib.sha256(data).hexdigest() != m["sha256"].lower():
        raise ValueError("the update's fingerprint doesn't match")
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("GoldfangCompanionSetup-*.exe"):
        old.unlink(missing_ok=True)
    p = folder / f"GoldfangCompanionSetup-{m['version']}.exe"
    p.write_bytes(data)
    return p


def install(setup: Path, popen=subprocess.Popen, sha256: str | None = None) -> None:
    """run the installer silently, on its own: it waits for this program to close (its mutex), replaces it and starts
    the new one (--tray --updated). The caller ends this program straight after. sha256: checked again just before it
    runs (2026-12-02, the security review: the file sits in a folder this user can write between download and run)"""
    if sha256 is not None and hashlib.sha256(Path(setup).read_bytes()).hexdigest() != sha256.lower():
        raise ValueError("the update changed after it was downloaded")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    popen([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/NOCANCEL"],
          close_fds=True, creationflags=flags)


def state_path(root: Path) -> Path:
    return root / "work" / "update.json"


def save_state(root: Path, **kw) -> dict:
    p = state_path(root)
    try:
        s = net.read_dict(p)
    except (OSError, ValueError):
        s = {}
    s.update(kw, at=int(time.time()))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(s), encoding="utf-8")
    return s


def load_state(root: Path) -> dict:
    try:
        return net.read_dict(state_path(root))
    except (OSError, ValueError):
        return {}
