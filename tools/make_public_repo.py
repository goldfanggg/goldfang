"""The public repository (release plan section 8): the tracked files at HEAD, minus what stays private, committed as
"Vzi". Your own repository and its history are never pushed.

    python tools/make_public_repo.py                      # a new repository, one first commit (dist/goldfang-repo)
    python tools/make_public_repo.py --update "message"   # the published one plus one new commit on top

--update clones github.com/goldfanggg/goldfang into dist/goldfang-repo, replaces its files with HEAD's and commits
them, so the public history only grows (a fresh first commit again would mean a force push, breaking everyone's
copy). Neither mode pushes: check the result, then `git push` in dist/goldfang-repo.
"""
from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# the commits' author: the owner's GitHub account's own no-reply address, so GitHub credits the account and no personal
# email is public (2026-12-17, the owner: "credit An0vi from the next release"; it showed only Claude as a contributor,
# the co-author line being the one address GitHub could link). To 0.29.97: noreply@goldfang.gg, on no account
AUTHOR = ("Vzi", "16352355+An0vi@users.noreply.github.com")
REMOTE = "https://github.com/goldfanggg/goldfang.git"
# kept out of the public repository: the rename script holds the real names it replaced; the guide addons' readers
# and their tests stay on the owner's PC (2026-11-22, the owner: "keep it on my PC only")
PRIVATE = {"tools/perf_report.py", "tools/rename_characters.py", "tools/pull_backups.py", "tests/test_pull_backups.py", "wowgold/zygor.py", "wowgold/guidehooks.py", "tests/test_zygor.py",
           "tests/test_guidehooks.py",
           # (the walking map's builders: they read the game's own files on the owner's PC; WalkData.lua, what they make,
           # ships. 2026-12-01)
           "tools/cave_ways.py",   # (the mobs on a cave's way in: the game's own files, 2026-12-27)
           "tools/casc.py", "tools/terrain.py", "tools/walk_ins.py", "tools/models.py", "tools/zone_maps.py", "tools/startitems.py",
           "tools/forever_quests.py", "tests/test_forever_quests.py",   # (reads the game's own files, 2026-12-23)
           "tools/route_check.py",   # (the route check: it plays the private play-through, 2026-12-02)
           "tools/why.py",           # (/gf why played again: it plays the private play-through, 2026-12-02)
           # (the route review's checks: they read other guides' runs, or judge by the private play-through, 2026-12-28)
           "tools/guide_compare.py", "tools/route_odd.py", "tools/route_judge.py", "tools/route_principles.py", "tools/route_proof.py",
           "tools/route_decisions.py", "tools/quest_care.py", "tools/crowd.json", "tests/test_route_odd.py", "tests/test_route_decisions.py",
           "tools/route_search.mjs", "tools/route_search_data.py", "tools/route_search_write.py", "tests/test_route_search.py", "tools/route_spares.py", "tests/test_route_spares.py",
           "tools/route_explore.py", # (route ways played through: the private play-through, 2026-12-03)
           "tools/route_time.py",    # (timing runs: the private play-through, 2026-12-07)
           "tools/dungeon_runs.py", "tests/test_dungeon_runs_tool.py",   # (the owner's own dungeon runs, 2026-12-07)
           # the owner's research and planning: which addons' data was looked at, licence notes, a profile audit
           # (2026-11-22, the owner: naming an addon you have installed is fine, "something that says I used this to
           # build my data is probably not great")
           "docs/release-plan.md", "docs/phase0-findings.md",
           # the Discord posts the owner pastes (2026-11-28)
           "docs/discord-posts.md",
           # the launch drafts: store page, Discord post, front-page copy, for the owner to review (2026-11-29)
           "docs/launch-drafts.md",
           # the launch checklist: the owner's steps to go public, the VPS's paths (2026-11-29)
           "docs/launch-checklist.md",
           # the advertising plan and the overnight release checks (2026-11-30): the owner's notes, not the project's
           "docs/advertising-plan.md", "docs/release-readiness.md",
           # the author's Discord bot tool (2026-11-28): runs on the VPS only
           "tools/discordbot.py", "tests/test_discordbot.py",
           # the release's Discord post (2026-11-30): the server's address
           "tools/release_post.py",
           # publishing the companion's updates (2026-11-28): the server's address, the key file's place
           "tools/publish_companion.py",
           "tools/deploy_site.py",   # (putting goldfang.gg live, 2026-12-10: the server's address)
           # the route research and its benchmarks (2026-11-23)
           "docs/route-redesign.md", "tools/route_bench.py", "tools/route_plot.py",
           "tools/playthrough.py", "tests/test_playthrough.py",
           # the price feed's region-figure research (2026-11-26)
           "tools/region_check.py",
           # the play and advice reviews' tools (2026-12-26): they read the game's own files on the owner's PC, or play the
           # private play-through; nothing in the app or its build uses them
           "tools/map_world.py", "tools/inside_ways.py", "tools/cooldowns.py", "tools/leg_check.py", "tools/screens.py",
           "tools/arrow_walk.py", "tools/advice_audit.py", "tools/advice_forward.py", "tools/panel_audit.py", "tools/play_climb.py",
           "tools/play_evening.py", "tools/play_goal.py", "tools/play_messy.py", "tools/play_steady.py", "tools/play_wants.py",
           "tools/route_play.py", "tests/test_mapworld.py", "tests/test_screens.py", "tests/test_arrow_walk.py",
           "tests/test_panel_check.py", "tests/test_play_evening.py", "tests/test_route_play.py", "tests/test_models.py",
           "tests/test_walk_ins.py"}
# also kept out: copies of real SavedVariables and TSM's data (tests skip without them), and TSM-profile material
PRIVATE_DIRS = ("tests/fixtures/", "docs/audit/", "exports/",
                "reports/", "research_notes/", ".claude/",   # the owner's own research and tool settings
                "dev/")   # (developer addons: dev/GoldfangPerf, 2026-12-11, never shipped)


def _rmtree(path: Path) -> None:
    import os
    import stat
    if path.exists():   # git marks its object files read-only: clear that so Windows lets them go
        shutil.rmtree(path, onexc=lambda f, p, _: (os.chmod(p, stat.S_IWRITE), f(p)))


def _git_env() -> dict:
    import os
    import time
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime())   # UTC: the commit doesn't show your timezone
    return {**os.environ, "GIT_AUTHOR_NAME": AUTHOR[0], "GIT_AUTHOR_EMAIL": AUTHOR[1], "GIT_COMMITTER_NAME": AUTHOR[0],
            "GIT_COMMITTER_EMAIL": AUTHOR[1], "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}


def _extract(dest: Path) -> None:
    tar = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        # (a folder's own entry has no trailing slash: "exports" too, or an empty exports/ is left in the copy)
        t.extractall(dest, members=[m for m in t.getmembers() if m.name not in PRIVATE
                                    and not (m.name + "/").startswith(PRIVATE_DIRS)], filter="data")


def main(argv) -> int:
    update = argv[:1] == ["--update"]
    message = argv[1] if update and len(argv) > 1 else None
    if update and not message:
        print('usage: make_public_repo.py --update "what changed"')
        return 2
    dest = ROOT / "dist" / "goldfang-repo" if update or not argv else Path(argv[0])
    _rmtree(dest)
    env = _git_env()
    run = lambda *a: subprocess.run(["git", *a], cwd=dest, check=True, capture_output=True, text=True, env=env)
    if update:
        subprocess.run(["git", "clone", "-q", REMOTE, str(dest)], check=True, env=env)
        run("rm", "-rq", "--ignore-unmatch", ".")      # every published file out; HEAD's back in below (deletions included)
    else:
        dest.mkdir(parents=True)
        run("init", "-q", "-b", "main")
        run("remote", "add", "origin", REMOTE)
    run("config", "user.name", AUTHOR[0])
    run("config", "user.email", AUTHOR[1])
    _extract(dest)
    # nothing of yours in it (2026-11-22, wowgold.publiccheck: names, email, username, account, keys; other addons'
    # names where players read): a finding stops the build here, before anything is committed
    sys.path.insert(0, str(ROOT))
    from wowgold import publiccheck
    found = publiccheck.check(dest)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(publiccheck.summary(found, dest))
    if found["errors"]:
        print("STOPPED: nothing was committed. Fix those in your repository, commit, and build again.")
        return 1
    run("add", "-A")
    if update and not run("status", "--porcelain").stdout.strip():
        print("nothing changed since the published version")
        return 0
    msg = message or "Goldfang: a gold planner for WoW Forever, its companion and shared database"
    run("commit", "-q", "-m", msg + "\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>")
    n = len(run("ls-files").stdout.splitlines())
    commits = run("log", "--format=%an <%ae>").stdout.splitlines()
    print(f"{dest}: {n} files, {len(commits)} commit(s), authors: {sorted(set(commits))}")
    if update:
        print(run("show", "--stat", "--format=%s", "HEAD").stdout[-1500:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
