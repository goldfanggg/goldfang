"""The addon's zip to Wago Addons with each release (2026-12-09, the owner: "do both", Wago beside CurseForge while
CurseForge's first approval takes days). tools/publish_companion.py calls it beside tools/curseforge.py: a build to
Early (Beta) goes up as a beta release, one to Stable (--promote, --stable) as a stable release, for the game type
Forever. Wago keeps up to 6 releases with one label, so a promoted version goes up again as stable.

    python tools/wago.py --check            # the token and Forever's patch, nothing uploaded
    python tools/wago.py 0.29.57 stable     # one version's zip by hand (stable, beta or alpha)

The token is the owner's, made on addons.wago.io/account/apikeys and kept in their Windows user environment as
WAGO_TOKEN; read here, never printed or written anywhere. Without it the upload is skipped, said so. A zip whose privacy
check finds anything (wowgold.publiccheck) isn't uploaded. Each upload is noted in dist/wago-uploads.json, so a version's
release of a kind goes up once.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

API = "https://addons.wago.io/api"
PROJECT = "rNkg43Na"          # addons.wago.io/addons/goldfang (2026-12-09)
GAME = "forever"              # Wago's game type for WoW Forever
RECORD = ROOT / "dist" / "wago-uploads.json"
UA = "Goldfang-release"


def token() -> str | None:
    """the owner's WAGO_TOKEN: this process's environment, else their Windows user environment"""
    t = os.environ.get("WAGO_TOKEN")
    if t:
        return t.strip()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, "WAGO_TOKEN")[0]).strip() or None
    except (ImportError, OSError):
        return None


def forever_patches() -> list[str]:
    """the Forever patches Wago knows (GET /data/game, no token needed)"""
    req = urllib.request.Request(API + "/data/game", headers={"Accept": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        got = json.loads(r.read()).get("patches", {}).get(GAME) or []
    if not got:
        raise SystemExit(f"wago: no {GAME} patches listed")
    return list(got)


def _record() -> dict:
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def upload(v: str, kind: str, dry: bool = False) -> bool:
    """dist/Goldfang-<v>.zip to the project as a `kind` release ("stable", "beta", "alpha"); True once sent"""
    assert kind in ("stable", "beta", "alpha")
    import curseforge as CF
    zp = ROOT / "dist" / f"Goldfang-{v}.zip"
    if not zp.is_file():
        print(f"wago: {zp.name} isn't built: not uploaded")
        return False
    tok = token()
    if not tok:
        print("wago: no WAGO_TOKEN: not uploaded (python tools/wago.py --check)")
        return False
    rec = _record()
    if rec.get(v, {}).get(kind):
        print(f"wago: {v} is up as {kind} already")
        return False
    if not CF.private_ok(zp):
        raise SystemExit(f"wago: {zp.name} failed the privacy check: not uploaded")
    meta = {"label": v, "stability": kind, "changelog": CF.changelog(v),
            f"supported_{GAME}_patches": forever_patches()}
    if dry:
        print("wago (dry run): would upload", zp.name, json.dumps({k: meta[k] for k in meta if k != "changelog"}))
        return False
    body, ctype = CF._multipart({"metadata": json.dumps(meta)}, "file", zp)
    req = urllib.request.Request(f"{API}/projects/{PROJECT}/version", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/json",
                                          "Content-Type": ctype, "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"wago: {e.code} {e.read()[:300].decode('utf-8', 'replace')}") from None
    rec.setdefault(v, {})[kind] = True
    RECORD.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(f"wago: {v} uploaded as {kind}")
    return True


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--check" in argv:
        tok = token()
        print(f"token: {'found' if tok else 'missing (WAGO_TOKEN)'}; project {PROJECT}; {GAME} patches {forever_patches()}")
        return 0 if tok else 1
    if len(argv) >= 2:
        return 0 if upload(argv[0], argv[1], dry="--dry-run" in argv) or "--dry-run" in argv else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
