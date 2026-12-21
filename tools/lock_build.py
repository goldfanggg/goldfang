"""The companion build's packages pinned by hash (2026-12-19, the security review's M4: the build server ran
`pip install -r requirements.txt`, the top-level packages pinned but not the ones they pull in, and nothing checked
by hash, so a replaced release of any of them would be built in and signed with the owner's name).

    python tools/lock_build.py           # writes requirements-build.lock
    python tools/lock_build.py --check   # exits 1 if the lock doesn't match requirements.txt and this PC's packages

Takes the build's packages from requirements.txt (not the tests' or the local dashboard's), follows what each needs on
Windows with Python 3.13 as installed on this PC (the versions the local builds use), and writes every one at its
version with the SHA-256 of each of its files on PyPI. The build server installs with
`pip install --require-hashes -r requirements-build.lock`: a file whose hash isn't listed is refused.
Run it again after changing a version in requirements.txt (and pip install the new version first).
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from importlib import metadata
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parent.parent
REQS, LOCK = ROOT / "requirements.txt", ROOT / "requirements-build.lock"
NOT_BUILD = {"pytest", "streamlit"}   # (the tests and the optional local dashboard: never in the companion)
ENV = {**default_environment(), "sys_platform": "win32", "platform_system": "Windows", "os_name": "nt",
       "python_version": "3.13", "implementation_name": "cpython", "platform_python_implementation": "CPython"}


def top_level() -> dict[str, str]:
    """{name: pinned version} of the build's packages in requirements.txt"""
    out = {}
    for line in REQS.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        m = re.fullmatch(r"([A-Za-z0-9_.-]+)==(\S+)", line)
        if m and canonicalize_name(m[1]) not in NOT_BUILD:
            out[canonicalize_name(m[1])] = m[2]
    return out


def closure(tops: dict[str, str]) -> dict[str, str]:
    """{name: installed version} of the build's packages and everything they need here (no extras)"""
    seen: dict[str, str] = {}
    todo = list(tops)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            raise SystemExit(f"{name} isn't installed here: pip install -r requirements.txt first")
        seen[name] = dist.version
        for r in dist.requires or []:
            req = Requirement(r)
            if req.marker and not req.marker.evaluate({**ENV, "extra": ""}):
                continue
            todo.append(canonicalize_name(req.name))
    bad = [f"{n} {seen[n]} installed, {v} in requirements.txt" for n, v in tops.items() if seen.get(n) != v]
    if bad:
        raise SystemExit("not the pinned versions: " + "; ".join(bad))
    return seen


def hashes(name: str, version: str) -> list[str]:
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "goldfang-lock"}), timeout=30) as r:
        files = json.load(r)["urls"]
    out = sorted({f["digests"]["sha256"] for f in files if f.get("digests", {}).get("sha256")})
    if not out:
        raise SystemExit(f"no files on PyPI for {name} {version}")
    return out


def render(pins: dict[str, str]) -> str:
    lines = ["# The companion build's packages, each file's SHA-256 (tools/lock_build.py writes this; don't edit by hand).",
             "# pip install --require-hashes -r requirements-build.lock", ""]
    for name in sorted(pins):
        hs = hashes(name, pins[name])
        lines.append(f"{name}=={pins[name]} \\")
        lines += [f"    --hash=sha256:{h}" + (" \\" if i < len(hs) - 1 else "") for i, h in enumerate(hs)]
    return "\n".join(lines) + "\n"


def pinned(text: str) -> dict[str, str]:
    return {canonicalize_name(m[1]): m[2] for m in re.finditer(r"^([A-Za-z0-9_.-]+)==(\S+)", text, re.M)}


def main(argv: list[str]) -> int:
    pins = closure(top_level())
    if "--check" in argv:
        have = pinned(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
        if have != pins:
            diff = sorted(set(have.items()) ^ set(pins.items()))
            print("requirements-build.lock is out of date (python tools/lock_build.py):", diff)
            return 1
        print(f"requirements-build.lock: {len(pins)} packages, up to date")
        return 0
    LOCK.write_text(render(pins), encoding="utf-8", newline="\n")
    print(f"requirements-build.lock: {len(pins)} packages")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
