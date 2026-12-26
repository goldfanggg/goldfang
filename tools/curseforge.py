"""The addon's zip to CurseForge with each release (2026-12-09, the owner: "will our release process also push to
curseforge?", then "dont curseforge have a beta track?"). tools/publish_companion.py calls it: a build to Early (Beta)
goes up as a Beta file, one to Stable (--promote, --stable) as a Release file, so the CurseForge app's players get the
same two tracks the companion's do. CurseForge reviews each file before it's public.

    python tools/curseforge.py --check            # the token and the game version, nothing uploaded
    python tools/curseforge.py 0.29.57 beta       # one version's zip by hand (beta, release or alpha)

The token is the owner's, made on authors.curseforge.com (Author Settings > API Tokens) and kept in their Windows user
environment as CURSEFORGE_TOKEN; read here, never printed or written anywhere. Without it the upload is skipped, said so.
A zip whose privacy check finds anything (wowgold.publiccheck) isn't uploaded. Each upload is noted in
dist/curseforge-uploads.json, so a version's file of a kind goes up once.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.request
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

API = "https://wow.curseforge.com/api"
PROJECT = 1863799             # curseforge.com/wow/addons/goldfang (2026-12-09)
FLAVOR = 88568                # CurseForge's "WoW Forever" game version type
GAME_VERSION = "1.60.1"       # Forever's client (Interface 16001)
RECORD = ROOT / "dist" / "curseforge-uploads.json"
CHANGELOG_URL = "https://goldfang.gg/changelog.html"


def token() -> str | None:
    """the owner's CURSEFORGE_TOKEN: this process's environment, else their Windows user environment (set there after
    the terminal opened)"""
    t = os.environ.get("CURSEFORGE_TOKEN")
    if t:
        return t.strip()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, "CURSEFORGE_TOKEN")[0]).strip() or None
    except (ImportError, OSError):
        return None


def _get(path: str, tok: str):
    req = urllib.request.Request(API + path, headers={"X-Api-Token": tok, "User-Agent": "Goldfang-release"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def game_version_id(tok: str) -> int:
    """CurseForge's id for Forever's client version (GAME_VERSION under FLAVOR)"""
    got = [v for v in _get("/game/versions", tok) if v.get("gameVersionTypeID") == FLAVOR and v.get("name") == GAME_VERSION]
    if len(got) != 1:
        raise SystemExit(f"curseforge: no single {GAME_VERSION} under WoW Forever ({len(got)} found)")
    return int(got[0]["id"])


def changelog(v: str) -> str:
    """the version's What's new lines (as the companion and the Discord post have them), as Markdown"""
    import release_post
    lines, nfix = release_post.player_notes(v), release_post.fix_count(v)
    if nfix:   # (2026-12-22: a version of fixes only had no lines, so its upload stopped after the build was published)
        lines = lines + [f"{'...and ' if lines else ''}{nfix} fix{'es' if nfix != 1 else ''}"]
    if not lines:
        raise SystemExit(f"curseforge: no What's new lines for {v}")
    return "\n".join(f"- {n}" for n in lines) + f"\n\nFull details: {CHANGELOG_URL}"


def private_ok(zp: Path) -> bool:
    """the zip's own files pass the privacy check (no character names, no email, keys: wowgold.publiccheck)"""
    from wowgold import publiccheck as P
    with tempfile.TemporaryDirectory(prefix="gfcf") as d:
        with zipfile.ZipFile(zp) as z:
            z.extractall(d)
        found = P.check(Path(d))
        if found["errors"]:
            print(P.summary(found, Path(d)))
        return not found["errors"]


def _record() -> dict:
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _multipart(fields: dict, file_field: str, path: Path) -> tuple[bytes, str]:
    b = "----goldfang" + uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out += [f"--{b}\r\n".encode(), f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode(), v.encode("utf-8"),
                b"\r\n"]
    out += [f"--{b}\r\n".encode(),
            f'Content-Disposition: form-data; name="{file_field}"; filename="{path.name}"\r\n'.encode(),
            b"Content-Type: application/zip\r\n\r\n", path.read_bytes(), b"\r\n", f"--{b}--\r\n".encode()]
    return b"".join(out), f"multipart/form-data; boundary={b}"


def upload(v: str, kind: str, dry: bool = False) -> int | None:
    """dist/Goldfang-<v>.zip to the project as a `kind` file ("beta", "release", "alpha"). The file's id, or None when
    skipped (no token, already up, dry)"""
    assert kind in ("beta", "release", "alpha")
    zp = ROOT / "dist" / f"Goldfang-{v}.zip"
    if not zp.is_file():
        print(f"curseforge: {zp.name} isn't built: not uploaded")
        return None
    tok = token()
    if not tok:
        print("curseforge: no CURSEFORGE_TOKEN: not uploaded (python tools/curseforge.py --check)")
        return None
    rec = _record()
    if rec.get(v, {}).get(kind):
        print(f"curseforge: {v} is up as {kind} already (file {rec[v][kind]})")
        return None
    # (a Beta file promoted: CurseForge refuses the same zip again, "File is a duplicate of file #...", and its upload
    # API can't change a file's type: the Beta file is switched to Release on the author site. 2026-12-09, 0.29.57)
    if kind == "release" and rec.get(v, {}).get("beta"):
        fid = rec[v]["beta"]
        print(f"curseforge: {v} is there as a Beta file ({fid}): switch it to Release on "
              f"https://authors.curseforge.com/#/projects/{PROJECT}/files (open Goldfang {v}, Release type: Release)")
        rec[v]["release"] = f"switch beta {fid} to release by hand"
        RECORD.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        return None
    if not private_ok(zp):
        raise SystemExit(f"curseforge: {zp.name} failed the privacy check: not uploaded")
    meta = {"changelog": changelog(v), "changelogType": "markdown", "displayName": f"Goldfang {v}",
            "gameVersions": [game_version_id(tok)], "releaseType": kind}
    if dry:
        print("curseforge (dry run): would upload", zp.name, json.dumps({k: meta[k] for k in meta if k != "changelog"}))
        return None
    body, ctype = _multipart({"metadata": json.dumps(meta)}, "file", zp)
    req = urllib.request.Request(f"{API}/projects/{PROJECT}/upload-file", data=body, method="POST",
                                 headers={"X-Api-Token": tok, "Content-Type": ctype, "User-Agent": "Goldfang-release"})
    with urllib.request.urlopen(req, timeout=300) as r:
        fid = int(json.loads(r.read())["id"])
    rec.setdefault(v, {})[kind] = fid
    RECORD.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(f"curseforge: {v} uploaded as {kind} (file {fid}); CurseForge reviews it before it's public")
    return fid


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--check" in argv:
        tok = token()
        if not tok:
            print("no CURSEFORGE_TOKEN in this environment or your Windows user environment")
            return 1
        print(f"token: found; WoW Forever {GAME_VERSION}: game version id {game_version_id(tok)}; project {PROJECT}")
        return 0
    if len(argv) >= 2:
        return 0 if upload(argv[0], argv[1], dry="--dry-run" in argv) or "--dry-run" in argv else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
