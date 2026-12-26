"""A GitHub release on the public repository for a Stable version (2026-12-09, the owner: "do both", GitHub Releases
while CurseForge's first approval takes days): the version's What's new lines and the addon's zip, on the public
repository's commit for that version (make_public_repo.py --update, pushed, first). Addon managers that install from
GitHub find it there. The companion's signed installer goes on it too (2026-12-13, the owner, for r/wowaddons, whose
rule 2 takes links to CurseForge, Wago, WoWInterface and GitHub only, not goldfang.gg): a release made before that gets
it added when this is run for it again.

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


def notes(v: str, since: str | None = None) -> str:
    """the version's What's new lines (with --since=<last Stable>, every version's since, as the release post has
    them: a GitHub release is made on Stable), and its fixes as a count (2026-12-18)"""
    import release_post
    lines = release_post.since_notes(v, since) if since else release_post.player_notes(v, since)
    nfix = release_post.fixes_since(v, since)
    if nfix:
        lines = lines + [f"{'...and ' if lines else ''}{nfix} fix{'es' if nfix != 1 else ''}"]
    if not lines:
        raise SystemExit(f"no What's new lines for {v}")
    folder = "World of Warcraft" + chr(92) + "_forever_" + chr(92) + "Interface" + chr(92) + "AddOns" + chr(92)
    return ("\n".join(f"- {n}" for n in lines)
            + f"\n\nInstall: unzip into `{folder}` (you get `Goldfang` and `Goldfang_Guide`), or run the optional Goldfang "
              f"companion's installer (`GoldfangCompanionSetup-{v}.exe` below, for Windows, signed), which installs Goldfang "
              "and keeps it up to date, with your auction house's prices after each play session.\n\n"
              "Full details: https://goldfang.gg/changelog.html")


def gh(*args: str, check: bool = True) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check).stdout.strip()


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    v = argv[0]
    since = next((a.split("=", 1)[1] for a in argv if a.startswith("--since=")), None)
    zp = ROOT / "dist" / f"Goldfang-{v}.zip"
    if not zp.is_file():
        raise SystemExit(f"{zp.name} isn't in dist/")
    setup = ROOT / "dist" / f"GoldfangCompanionSetup-{v}.exe"
    if not setup.is_file():
        raise SystemExit(f"{setup.name} isn't in dist/")
    tag = f"v{v}"
    if gh("release", "view", tag, "--repo", REPO, "--json", "tagName", "--jq", ".tagName", check=False) == tag:
        have = gh("release", "view", tag, "--repo", REPO, "--json", "assets", "--jq", ".assets[].name").split()
        if setup.name in have:
            print(f"{tag} is released already, with the companion's installer")
        else:   # (released before the installer went on: added, and the notes say so)
            gh("release", "upload", tag, str(setup), "--repo", REPO)
            with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
                f.write(notes(v, since))
            gh("release", "edit", tag, "--repo", REPO, "--notes-file", f.name)
            print(f"{tag}: the companion's installer added")
        return 0
    head = gh("api", f"repos/{REPO}/commits/main", "--jq", ".commit.message")
    if not head.startswith((f"{v}:", f"Goldfang {v}:")):   # (2026-12-12: 0.29.75 was pushed as "Goldfang 0.29.75: ...")
        raise SystemExit(f"the public repository's newest commit isn't {v}'s (make_public_repo.py --update, push, first)")
    sha = gh("api", f"repos/{REPO}/commits/main", "--jq", ".sha")
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(notes(v, since))
    gh("release", "create", tag, str(zp), str(setup), "--repo", REPO, "--target", sha, "--title", f"Goldfang {v}", "--notes-file",
       f.name, "--latest")
    print("released:", gh("release", "view", tag, "--repo", REPO, "--json", "url", "--jq", ".url"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
