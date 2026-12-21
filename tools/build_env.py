"""The locked Python that releases are built with (2026-12-20, the security review's M3: published installers were built
from this PC's own Python, where any package installed or upgraded for another reason would be bundled and signed).

    python tools/build_env.py            # makes .venv-build from requirements-build.lock (each file checked by hash)
    python tools/build_env.py --check    # says whether .venv-build matches the lock

.venv-build holds only the packages in requirements-build.lock, at their versions, installed with
`pip install --require-hashes --no-deps` (a file whose SHA-256 isn't in the lock is refused), as the build server does.
tools/build_companion.py builds in it (and makes it again when the lock changes), refuses to build when it holds
anything else, and notes the lock it was built with beside the installer; tools/publish_companion.py checks that note.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "requirements-build.lock"
VENV = ROOT / ".venv-build"
PY = VENV / "Scripts" / "python.exe"
STAMP = VENV / "goldfang-lock.sha256"   # (the lock the venv was made from)
ALLOWED = {"pip"}                       # (a new venv's own installer: not in the build)


def canon(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def lock_sha() -> str:
    return hashlib.sha256(LOCK.read_bytes()).hexdigest()


def pins(text: str | None = None) -> dict[str, str]:
    """{name: version} in the lock"""
    text = LOCK.read_text(encoding="utf-8") if text is None else text
    return {canon(m[1]): m[2] for m in re.finditer(r"^([A-Za-z0-9_.-]+)==(\S+)", text, re.M)}


def installed() -> dict[str, str]:
    """{name: version} of every distribution in the running Python"""
    from importlib import metadata
    out = {}
    for d in metadata.distributions():
        name = d.metadata["Name"]
        if name:
            out[canon(name)] = d.version
    return out


def problems(have: dict[str, str], want: dict[str, str], extras_ok: bool = False) -> list[str]:
    """what keeps `have` from being the locked build: a package missing, at another version, or not in the lock"""
    out = [f"{n} {have[n]} installed, {v} locked" if n in have else f"{n} {v} isn't installed"
           for n, v in sorted(want.items()) if have.get(n) != v]
    if not extras_ok:
        out += [f"{n} {have[n]} isn't in the lock" for n in sorted(set(have) - set(want) - ALLOWED)]
    return out


def inside() -> bool:
    """running in .venv-build"""
    try:
        return Path(sys.prefix).resolve() == VENV.resolve()
    except OSError:
        return False


def current() -> bool:
    """.venv-build exists and was made from the lock as it is now"""
    return PY.is_file() and STAMP.is_file() and STAMP.read_text(encoding="utf-8").strip() == lock_sha()


def make() -> None:
    """(re)make .venv-build from the lock, each file checked by its hash"""
    if sys.version_info[:2] != (3, 13):
        raise SystemExit(f"the build is Python 3.13 (this is {sys.version.split()[0]}): py -3.13 tools/build_env.py")
    print(f"making {VENV.name} from {LOCK.name} (each package checked by its hash)")
    subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], check=True, cwd=ROOT)
    subprocess.run([str(PY), "-m", "pip", "install", "--disable-pip-version-check", "--quiet",
                    "--require-hashes", "--no-deps", "-r", str(LOCK)], check=True, cwd=ROOT)
    bad = check_venv()
    if bad:
        raise SystemExit(f"{VENV.name} isn't the locked build: " + "; ".join(bad))
    STAMP.write_text(lock_sha() + "\n", encoding="utf-8")
    print(f"{VENV.name}: {len(pins())} packages, as locked")


def check_venv() -> list[str]:
    """problems() for .venv-build, asked of its own Python"""
    if not PY.is_file():
        return [f"{VENV.name} doesn't exist: python tools/build_env.py"]
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import build_env; "
            "print(json.dumps(build_env.installed()))")
    r = subprocess.run([str(PY), "-I", "-c", code, str(ROOT / "tools")], capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        return [f"{VENV.name}'s Python didn't answer: {r.stderr.strip()[-200:]}"]
    return problems(json.loads(r.stdout), pins())


def ensure() -> Path:
    """.venv-build's Python, made again first when the lock changed since it was made"""
    if not current():
        make()
    return PY


def note(path: Path) -> None:
    """beside the installer: the lock it was built with (publish_companion.locked_build reads it)"""
    path.write_text(json.dumps({"lock": lock_sha(), "python": sys.version.split()[0], "venv": inside()}), encoding="utf-8")


def built_locked(path: Path) -> str:
    """'' when the note says the build was made in .venv-build from the lock as it is now, else why not"""
    if not path.is_file():
        return f"{path.name} is missing: the installer wasn't built in the locked environment"
    try:
        n = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"{path.name} can't be read"
    if not n.get("venv"):
        return "the installer was built outside .venv-build"
    if n.get("lock") != lock_sha():
        return "requirements-build.lock changed after the installer was built"
    return ""


def main(argv: list[str]) -> int:
    if "--check" in argv:
        bad = check_venv()
        if not current() and not bad:
            bad = [f"{LOCK.name} changed after {VENV.name} was made"]
        print("\n".join(bad) if bad else f"{VENV.name}: as locked ({len(pins())} packages)")
        return 1 if bad else 0
    make()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
