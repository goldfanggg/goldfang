"""Build the Goldfang companion for Windows (release plan section 7): dist/GoldfangCompanion/GoldfangCompanion.exe and
dist/GoldfangCompanion-<version>.zip, then run the build's self-test and the speed check (tools/speedcheck.py).

    python tools/build_companion.py
    python tools/build_companion.py --ci     # on a build server (.github/workflows/build-companion.yml): the release's
                                             # quest data from release-data/ (committed), no speed check (it needs a game install)

The release's quest data, guide data and checked route (wowgold.release, from the addons installed on the owner's PC)
are copied into release-data/ by each local build and committed, so the build server builds the same thing from the
repository alone (2026-12-04: free code signing for open-source projects needs a build from the source).

Needs PyInstaller and pystray (pip install pyinstaller pystray). Bundles, read-only: the addon source, the Classic data
dump (cmangos classic-db, GPLv3), the addon test client (for the hourly dry run), the events file, LICENSE and CREDITS.md.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
NAME = "GoldfangCompanion"
EXCLUDE = ("pyarrow", "lxml", "setuptools", "pluggy", "pytest", "IPython", "matplotlib", "streamlit", "scipy")
# third-party code inside the build, whose licence texts ship in THIRD-PARTY-LICENSES.txt
DISTRIBUTIONS = ("pandas", "numpy", "lupa", "pystray", "pywebview", "pythonnet", "clr_loader", "proxy_tools", "bottle", "cryptography", "cffi", "pycparser", "pillow", "python-dateutil", "pytz", "tzdata", "six", "certifi",
                 "charset-normalizer", "markupsafe", "pyreadline3")


def third_party_licences(out: Path) -> Path:
    """Every bundled package's own licence files (from its installed metadata), Python's, and the Classic data's terms."""
    import importlib.metadata as md
    parts = ["Third-party software and data in the Goldfang companion. Goldfang itself: GPLv3 (LICENSE).\n"]
    py = Path(sys.base_prefix) / "LICENSE.txt"
    if py.is_file():
        parts.append(f"==== Python {sys.version.split()[0]} (PSF License) ====\n" + py.read_text(encoding="utf-8", errors="replace"))
    for d in DISTRIBUTIONS:
        try:
            dist = md.distribution(d)
        except md.PackageNotFoundError:
            continue
        for f in dist.files or []:
            if any(k in f.name.upper() for k in ("LICENSE", "COPYING", "NOTICE")):
                try:
                    parts.append(f"==== {dist.metadata['Name']} {dist.version}: {f} ====\n" + Path(f.locate()).read_text(encoding="utf-8", errors="replace"))
                except (OSError, UnicodeDecodeError):
                    pass
    cm = ROOT / "data" / "cmangos" / "COPYRIGHT.md"
    parts.append("==== CMaNGOS classic-db (data/cmangos) ====\nThe Classic 1.12 world database by the CMaNGOS project, "
                 "GPLv3 (data/cmangos/LICENSE.md). Source: https://github.com/cmangos/classic-db\nIts COPYRIGHT.md:\n\n"
                 + (cm.read_text(encoding="utf-8") if cm.is_file() else ""))
    src = ROOT / "data" / "skillup" / "SOURCE.md"
    parts.append("==== SkillUpForever's recipe data (data/skillup) ====\nGPL-3.0-or-later (data/skillup/LICENSE). "
                 "Source: https://github.com/cjber/skillup-forever\n" + (src.read_text(encoding="utf-8") if src.is_file() else ""))
    out.write_text("\n\n".join(parts), encoding="utf-8")
    return out


def version() -> str:
    m = re.search(r"^## Version:\s*(\S+)", (ROOT / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "0"


def icon(work: Path) -> Path:
    from PIL import Image
    ico = work / "goldfang.ico"
    Image.open(ROOT / "addon" / "Goldfang" / "Assets" / "icon.png").save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    return ico


RELEASE = ROOT / "release-data"   # (not "release": run from source, resource_root()/release is what wowgold.addon installs as packaged data)
# (the shipped quest data, as the CurseForge zip has it: QuestsShipped.lua and GuideDataShipped.lua since 2026-12-07,
# wowgold.dataformat; kept here under their old names, which wowgold.addon.install puts in the shipped names)
RELEASE_FILES = (("Goldfang/QuestsShipped.lua", "Quests.lua"), ("Goldfang_Guide/GuideDataShipped.lua", "GuideData.lua"),
                 ("route.json", "route.json"),
                 ("Goldfang/PricesShipped.lua", "PricesShipped.lua"))   # (the price snapshot, 2026-12-13)


def release_data(ci: bool = False) -> list:
    """the release's data files: built now by wowgold.release (from this PC's installed addons and route cache) and
    copied into release-data/ to be committed, or on a build server (ci) release-data/'s as committed"""
    if not ci:
        subprocess.run([sys.executable, "-m", "wowgold.release"], check=True, cwd=ROOT)
        RELEASE.mkdir(exist_ok=True)
        for src, name in RELEASE_FILES:
            shutil.copyfile(DIST / src, RELEASE / name)
        gone = lost_quests(RELEASE)
        if gone:
            raise SystemExit("the release's route lost quests on the way in: " + "; ".join(gone) + ": not built")
        # each race's starting area on this build's route, against the last release's (2026-12-23, the owner: "I'd check
        # the different races for the starting areas")
        if subprocess.run([sys.executable, str(ROOT / "tools" / "route_play.py"), str(RELEASE), "--starts"], cwd=ROOT).returncode:
            raise SystemExit("a race's starting area got worse (above): not built")
    out = [RELEASE / name for _, name in RELEASE_FILES]
    missing = [f.name for f in out if not f.is_file()]
    if missing:
        raise SystemExit(f"release-data/ has no {', '.join(missing)}: build once on the owner's PC and commit it")
    return out


LOST_MAX = 5   # (a quest or two whose standing the route doesn't get you is left out as it's written)


def lost_quests(folder: Path) -> list[str]:
    """a route followed in its own order ("o1"), as made (route.json) and as the game gets it (GuideData.lua): the quests
    missing, when there are more than LOST_MAX (2026-12-29: a rule for planned routes had cut 95 a side)"""
    made = json.loads((folder / "route.json").read_text(encoding="utf-8")).get("steps") or {}
    text = (folder / "GuideData.lua").read_text(encoding="utf-8")
    quests = lambda t: {q for w in t.split() if w[0] in "act" for q in re.findall(r"\d+", w)}
    out = []
    for key, steps in sorted(made.items()):
        if steps.startswith("o1 "):
            got = re.search(r'\["' + re.escape(key) + r'"\]="([^"]*)"', text)
            lost = quests(steps) - quests(got[1] if got else "")
            if len(lost) > LOST_MAX:
                out.append(f"{key} {len(lost)}")
    return out


def build(ci: bool = False) -> Path:
    work = Path(tempfile.mkdtemp(prefix="gfbuild"))
    sep = ";"   # PyInstaller's --add-data separator on Windows
    data = [(ROOT / "addon" / "Goldfang", "addon/Goldfang"), (ROOT / "addon" / "Goldfang_Guide", "addon/Goldfang_Guide"),
            (ROOT / "tests" / "wow_mock.lua", "tests"),
            (ROOT / "wowgold" / "events.json", "wowgold"), (ROOT / "LICENSE", "."), (ROOT / "CREDITS.md", "."),
            (ROOT / "docs" / "goldfang-icon.png", "docs"), (ROOT / "wowgold" / "ui", "wowgold/ui")]
    data += [(p, "data/cmangos") for p in (ROOT / "data" / "cmangos").glob("*.sql.gz")]
    # the recipe tables for players without SkillUpForever (wowgold.skillup.bundled), with their licence and source note
    skill = sorted((ROOT / "data" / "skillup").glob("*.lua.gz"))
    if len(skill) < 6 or not (ROOT / "data" / "skillup" / "LICENSE").is_file():
        raise SystemExit("data/skillup is incomplete: run tools/update_skillup_data.py")
    data += [(p, "data/skillup") for p in skill + [ROOT / "data" / "skillup" / f for f in ("LICENSE", "SOURCE.md")]]
    # its terms travel with the dump (cmangos classic-db: LICENSE.md, GPLv3, and COPYRIGHT.md)
    for f in ("COPYRIGHT.md", "LICENSE.md"):
        if not (ROOT / "data" / "cmangos" / f).is_file():
            raise SystemExit(f"data/cmangos/{f} is missing: it must ship with the Classic dump")
        data.append((ROOT / "data" / "cmangos" / f, "data/cmangos"))
    data.append((third_party_licences(work / "THIRD-PARTY-LICENSES.txt"), "."))
    data += [(ROOT / f, ".") for f in ("PRIVACY.md", "CHANGELOG.md")]
    # the release's full Quests.lua (built by wowgold.release first), for players without Questie; the guide's part
    # (2026-11-29) and the checked route for every player (2026-12-02)
    data += [(f, "release") for f in release_data(ci)]
    entry = work / "goldfang_companion.py"
    entry.write_text("import sys\nfrom wowgold.companion import main\nsys.exit(main())\n", encoding="utf-8")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", NAME,
           "--icon", str(icon(work)), "--distpath", str(DIST), "--workpath", str(work / "build"), "--specpath", str(work),
           "--paths", str(ROOT), "--collect-submodules", "wowgold", "--hidden-import", "pystray._win32",
           # the window (2026-11-28): pywebview through Windows' own web view (WebView2), by pythonnet
           "--collect-all", "webview", "--hidden-import", "clr",
           "--collect-binaries", "lupa"]
    # never imported (pandas pulls them in as optional): about 80 MB of the download (2026-11-15 review)
    for mod in EXCLUDE:
        cmd += ["--exclude-module", mod]
    for mod in ("wowgold.zygor", "wowgold.guidehooks"):   # the guide readers stay on the owner's PC (2026-11-22)
        cmd += ["--exclude-module", mod]
    for src, dst in data:
        cmd += ["--add-data", f"{src}{sep}{dst}"]
    cmd.append(str(entry))
    subprocess.run(cmd, check=True, cwd=ROOT)
    shutil.rmtree(work, ignore_errors=True)
    return DIST / NAME


# ------------------------------------------------------------------------------------------------- code signing
# 2026-12-04, a beta tester's Windows 11: Smart App Control blocked the installer ("we could not verify its publisher"),
# with no Run anyway. It lets a program run when every file in it is signed by a trusted certificate, so each .exe, .dll
# and .pyd the build ships is signed (those signed already, Python's and Microsoft's own, are left as they are), and the
# installer and its uninstaller. Microsoft's Artifact Signing (the owner is a US individual: eligible), by SignTool with
# its signing library. Set up in SIGN_CONFIG (outside the project, nothing secret in it):
#   {"endpoint": "https://eus.codesigning.azure.net", "account": "<signing account>", "profile": "<certificate profile>",
#    "signtool": "<SignTool.exe, 10.0.22621 or later>", "dlib": "<Azure.CodeSigning.Dlib.dll>"}
# and signed in as the owner (az login), whose Azure account has the profile's signer role. Not set up: the build is
# unsigned, as before, and says so.
SIGN_CONFIG = Path.home() / ".goldfang" / "signing.json"
TIMESTAMP = "http://timestamp.acs.microsoft.com"
PE = (".exe", ".dll", ".pyd")


def signing() -> dict | None:
    if not SIGN_CONFIG.is_file():
        return None
    c = json.loads(SIGN_CONFIG.read_text(encoding="utf-8"))
    missing = [k for k in ("endpoint", "account", "profile", "signtool", "dlib") if not c.get(k)]
    if missing:
        raise SystemExit(f"{SIGN_CONFIG}: missing {', '.join(missing)}")
    return c


def metadata(c: dict, work: Path) -> Path:
    m = work / "signing-metadata.json"
    m.write_text(json.dumps({"Endpoint": c["endpoint"], "CodeSigningAccountName": c["account"],
                             "CertificateProfileName": c["profile"]}), encoding="utf-8")
    return m


def sign_command(c: dict, work: Path) -> list:
    """SignTool's arguments up to the files: SHA-256, Microsoft's timestamp, the signing library"""
    return [c["signtool"], "sign", "/v", "/fd", "SHA256", "/tr", TIMESTAMP, "/td", "SHA256",
            "/dlib", c["dlib"], "/dmdf", str(metadata(c, work))]


def inno_command(args: list) -> str:
    """the signing command as Inno Setup's /S takes it: a double quote is $q there, and $f the file, put on the end"""
    return " ".join(f"$q{x}$q" if (" " in x or "\\" in x) else x for x in args) + " $f"


def signed(path: Path, signtool: str) -> bool:
    """a valid Authenticode signature that chains to a trusted root already"""
    r = subprocess.run([signtool, "verify", "/pa", "/q", str(path)], capture_output=True)
    return r.returncode == 0


def unsigned_in(folder: Path, signtool: str | None) -> list:
    files = sorted(f for f in folder.rglob("*") if f.is_file() and f.suffix.lower() in PE)
    return [f for f in files if not (signtool and signed(f, signtool))]


AZ_CLI = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft SDKs" / "Azure" / "CLI2" / "wbin"


def sign_env() -> dict:
    """the signing library signs in as you through the Azure CLI (az login): az on the PATH, even in a shell started
    before it was installed (2026-12-05)"""
    env = dict(os.environ)
    if not shutil.which("az") and (AZ_CLI / "az.cmd").is_file():
        env["PATH"] = str(AZ_CLI) + os.pathsep + env.get("PATH", "")
    return env


def sign(files: list, c: dict) -> None:
    """every file signed, 40 a call (SignTool takes a list); any failure stops the build"""
    work = Path(tempfile.mkdtemp(prefix="gfsign"))
    cmd = sign_command(c, work)
    env = sign_env()
    for i in range(0, len(files), 40):
        subprocess.run(cmd + [str(f) for f in files[i:i + 40]], check=True, env=env)
    shutil.rmtree(work, ignore_errors=True)


def sign_app(app: Path) -> int:
    """the app folder's programs signed (before the zip and the installer take them); how many. 0 when not set up"""
    c = signing()
    if not c:
        print(f"signing: not set up ({SIGN_CONFIG} missing): the build is unsigned, and Smart App Control will block it")
        return 0
    todo = unsigned_in(app, c["signtool"])
    sign(todo, c)
    left = unsigned_in(app, c["signtool"])
    if left:
        raise SystemExit(f"signing: {len(left)} files still unsigned, e.g. {left[0]}")
    print(f"signing: {len(todo)} files signed, every program file in the app is")
    return len(todo)


def selftest(app: Path) -> dict:
    out = Path(tempfile.mkdtemp(prefix="gfselftest"))
    subprocess.run([str(app / f"{NAME}.exe"), "--selftest", str(out)], timeout=300)
    return json.loads((out / "selftest.json").read_text(encoding="utf-8"))


def locked(ci: bool, argv: list) -> int | None:
    """build in the locked Python (2026-12-20, the security review's M3): on this PC, run again in .venv-build (made from
    requirements-build.lock, each file checked by hash; made again when the lock changes) and refuse to build when it
    holds anything else; on the build server, which installs from the lock itself, the locked versions must be there"""
    sys.path.insert(0, str(ROOT / "tools"))
    import build_env
    if not ci and not build_env.inside():
        py = build_env.ensure()
        print(f"building in {build_env.VENV.name} (the locked packages)")
        return subprocess.run([str(py), str(Path(__file__).resolve()), *argv], cwd=ROOT).returncode
    bad = build_env.problems(build_env.installed(), build_env.pins(), extras_ok=ci)
    if bad:
        raise SystemExit("not the locked build packages (python tools/build_env.py makes them again): " + "; ".join(bad))
    return None


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ci = "--ci" in argv
    again = locked(ci, argv)
    if again is not None:
        return again
    app = build(ci)
    sign_app(app)
    r = selftest(app)
    print("self-test:", "OK" if r.get("ok") else "FAILED", json.dumps(r.get("checks")), r.get("error", ""))
    if not r.get("ok"):
        print(r.get("trace", ""), r.get("dryrun_errors", ""))
        return 1
    z = DIST / f"{NAME}-{version()}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(app.rglob("*")):
            if f.is_file():
                zf.write(f, Path(NAME) / f.relative_to(app))
    size = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) // 1_000_000
    print(f"{app} ({size} MB) -> {z.name} ({z.stat().st_size // 1_000_000} MB)")
    setup = installer(app)
    if setup:
        print(f"installer: {setup.name} ({setup.stat().st_size // 1_000_000} MB)")
        import build_env
        build_env.note(DIST / f"build-env-{version()}.json")   # (publish_companion.py checks it)
    if ci:   # (the speed check plays the addon on a game install's data: the owner's PC, before publishing)
        return 0
    # the speed check (2026-12-04): this addon against the last published one; publishing won't take a build that failed
    sys.path.insert(0, str(ROOT / "tools"))
    import speedcheck
    sc = speedcheck.check()
    speedcheck.save(sc, version())
    return 0 if sc["ok"] else 1


def iscc() -> Path | None:
    """Inno Setup's compiler (winget install JRSoftware.InnoSetup), if it's on this PC"""
    import os
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        for sub in ("Programs/Inno Setup 6/ISCC.exe", "Inno Setup 6/ISCC.exe"):
            p = Path(base) / sub
            if base and p.is_file():
                return p
    return None


def installer(app: Path) -> Path | None:
    """dist/GoldfangCompanionSetup-<version>.exe (tools/companion.iss, 2026-11-28, the owner: "a proper installer"):
    the same folder, installed for you alone with a Start menu entry and an uninstaller. Skipped without Inno Setup."""
    exe = iscc()
    if not exe:
        print("installer: skipped (no Inno Setup: winget install JRSoftware.InnoSetup)")
        return None
    from PIL import Image
    work = Path(tempfile.mkdtemp(prefix="gfsetup"))
    art = Image.open(ROOT / "docs" / "goldfang-icon.png").convert("RGBA")
    # the wizard's pictures: the "g" on Goldfang's near-black, tall on the first and last pages, small on the others
    big = Image.new("RGB", (328, 628), (11, 8, 7))
    g = art.resize((260, 260), Image.LANCZOS)
    big.paste(g, ((328 - 260) // 2, 150), g)
    big.save(work / "big.bmp")
    small = Image.new("RGB", (110, 116), (11, 8, 7))
    s = art.resize((104, 104), Image.LANCZOS)
    small.paste(s, (3, 6), s)
    small.save(work / "small.bmp")
    out = DIST / f"{NAME}Setup-{version()}.exe"
    c = signing()
    signs = []
    if c:   # (Inno signs the installer and the uninstaller it writes with this command: $f is the file)
        cmd = inno_command(sign_command(c, work))
        signs = ["/DSign", f"/Sgfsign={cmd}"]
    subprocess.run([str(exe), "/Q", f"/DVersion={version()}", f"/DSrc={app}", f"/DOut={DIST}",
                    f"/DIcon={icon(work)}", f"/DSmall={work / 'small.bmp'}", f"/DBig={work / 'big.bmp'}", *signs,
                    str(ROOT / "tools" / "companion.iss")], check=True, cwd=ROOT, env=sign_env())
    if c and not signed(out, c["signtool"]):
        raise SystemExit(f"signing: {out.name} isn't signed")
    shutil.rmtree(work, ignore_errors=True)
    return out


if __name__ == "__main__":
    sys.exit(main())
