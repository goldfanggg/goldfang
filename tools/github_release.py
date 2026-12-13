"""A GitHub release on the public repository for a Stable version (2026-12-09, the owner: "do both", GitHub Releases
while CurseForge's first approval takes days): the version's What's new lines and the addon's zip, on the public
repository's commit for that version (make_public_repo.py --update, pushed, first). Addon managers that install from
GitHub find it there.

    python tools/github_release.py 0.29.57     # after the public repository's commit for it is pushed

Needs the gh command, signed in to the goldfanggg account. A version already released is left as it is.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
REPO = "goldfanggg/goldfang"


def notes(v: str) -> str:
    import release_post
    lines = release_post.player_notes(v)
    if not lines:
        raise SystemExit(f"no What's new lines for {v}")
    folder = "World of Warcraft" + chr(92) + "_forever_" + chr(92) + "Interface" + chr(92) + "AddOns" + chr(92)
    return ("\n".join(f"- {n}" for n in lines)
            + f"\n\nInstall: unzip into `{folder}` (you get `Goldfang` and `Goldfang_Guide`), or use the Goldfang "
              "companion from https://goldfang.gg/download.html, which installs and updates it for you.\n\n"
              "Full details: https://goldfang.gg/changelog.html")


def gh(*args: str, check: bool = True) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check).stdout.strip()


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    v = argv[0]
    zp = ROOT / "dist" / f"Goldfang-{v}.zip"
    if not zp.is_file():
        raise SystemExit(f"{zp.name} isn't in dist/")
    tag = f"v{v}"
    if gh("release", "view", tag, "--repo", REPO, "--json", "tagName", "--jq", ".tagName", check=False) == tag:
        print(f"{tag} is released already")
        return 0
    head = gh("api", f"repos/{REPO}/commits/main", "--jq", ".commit.message")
    if not head.startswith((f"{v}:", f"Goldfang {v}:")):   # (2026-12-12: 0.29.75 was pushed as "Goldfang 0.29.75: ...")
        raise SystemExit(f"the public repository's newest commit isn't {v}'s (make_public_repo.py --update, push, first)")
    sha = gh("api", f"repos/{REPO}/commits/main", "--jq", ".sha")
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(notes(v))
    gh("release", "create", tag, str(zp), "--repo", REPO, "--target", sha, "--title", f"Goldfang {v}", "--notes-file",
       f.name, "--latest")
    print("released:", gh("release", "view", tag, "--repo", REPO, "--json", "url", "--jq", ".url"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
