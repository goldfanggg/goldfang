"""The speed check (2026-12-04, the owner: "Is there some form of test we can do to make sure we're not implementing a
build that is laggy?"; "add the laggy build check"): this build's addon against the last published one, on today's data.

Each is played in the test client (wowgold.dryrun, real map positions) as a few characters: login, every view, a play
session's events, two minutes' walking with the minimap and with the world map open, and (2026-12-05) questing in a camp
with a full quest log: ten kills, each with its target, fight, credit, XP, loot and bags, and a vein's tooltip; and (2026-12-05,
the owner's profiler: "seems I'm still seeing lagg") three minutes running round the zone with a full log, the Next box and the
minimap's route, nameplates, a mouseover, the log's updates, a loot and two NPC stops; and (2026-12-06, the owner's
profiler at 23 round Camp Taurajo, "getting stutters") quest items in the bags, items with a use (the item button), Dungeon
quests on with a run planned, as a Tauren at 23 in the Barrens, and a stress character with everything at once
(dryrun.STRESS: a full 40-quest log, every display option on, the world map open). The work each moment does is
counted in Lua instructions, so it's the same on any PC and any run (no timing noise), and both builds are measured on
the same data, so a slower build shows as slower and nothing else does. A build fails when:
  - a moment does 20% more work than before, and at least ~2 ms more (STEP_PCT, STEP_MIN_K)
  - the worst frame while walking is 25% heavier and ~0.5 ms more (FRAME_PCT, FRAME_MIN_K), or over ~8 ms (FRAME_MAX_K)
  - running around or questing in a camp has 25% more frames over ~1 ms, and BUSY_MIN more (BUSY_PCT: the addon
    profiler's "over 1 ms" count)
  - memory after login or after the session is up 400 KB or 4% (MEM_MIN_KB, MEM_PCT)

    python tools/speedcheck.py              # check this source against the last published build
    python tools/speedcheck.py --against=<commit>   # against another commit

tools/build_companion.py runs it after the self-test and writes dist/speed-<version>.json; tools/publish_companion.py
won't publish a build that failed it, or one whose addon changed since (it checks again), unless --slower-ok (a build
that's meant to do more: say why in the notes). Publishing records the build as the one to beat (BASELINE).
"""
from __future__ import annotations

import datetime
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wowgold import dryrun as D  # noqa: E402
from wowgold import replay as R  # noqa: E402

BASELINE = ROOT / "tools" / "speed_baseline.json"
DIST = ROOT / "dist"
STEP_PCT, STEP_MIN_K = 20, 200        # 200 thousand instructions: ~2 ms (dryrun.COUNT_PER_MS)
FRAME_PCT, FRAME_MIN_K, FRAME_MAX_K = 25, 50, 800
MEM_PCT, MEM_MIN_KB = 4, 400
BUSY_PCT, BUSY_MIN = 25, 10
SKIP, SKIP_MAX_K = "skip twice + leave out", 10000
# coverage sweeps, not play: every map's pins at once, a tooltip for all ~15,000 items, the saved data's size
NOT_GATED = ("SavedVariables", "pins on every mapped zone", "tooltip every item", "well-walked map (setup)",
             "skip to a quest (setup)")


def scenarios(sv: Path | None) -> dict[str, dict]:
    """your main (from the saved data, no names in code) as a few characters: both sides levelling, a new one, level 60"""
    main = list(D.runs_for(sv).values())[0]
    return {"Orc, The Barrens, level 19": dict(main, zone="The Barrens", level=19),
            "Human, Westfall, level 12": dict(main, zone="Westfall", level=12, race="Human"),
            "new character, Durotar": dict(main, zone="Durotar", level=1, new=True),
            "level 60": dict(main, level=60),
            # (2026-12-06, the owner's profiler at 23 round Camp Taurajo, "getting stutters": quest items in the bags,
            # the item button showing, Dungeon quests on with Wailing Caverns planned; the camp and the run have them all)
            "Tauren, The Barrens, level 23": dict(main, zone="The Barrens", level=23, race="Tauren"),
            # (the worst case, everything at once: dryrun.STRESS; and (2026-12-08, the review's guesses measured) a busy
            # auction house's price scan both ways and the first route on a well-walked map: dryrun.AH_SCAN)
            "stress: full log, everything on": dict(main, zone="The Barrens", level=23, race="Tauren", play=D.STRESS,
                                                    heavy=True)}


# (the login's frames each version gets at least, past the guide's first pass in either: a pass of 11 frames and one of 10
# had the memory read after and before the walking map loads, +700 KB for the same memory a frame later. 2026-12-26)
LOGIN_MIN = 20


def measure(src: Path, addon_dir: Path, sv: Path | None, only: set | None = None, shift: int = 0,
            zones: dict[str, dict] | None = None) -> dict:
    """{scenario: {work, worst, memory, errors}} for the addon source at src (its Goldfang folder). Each levelling
    character also quests in a camp with a full log (2026-12-05, the owner's profiler at 36 quests: "the stutter seems to
    happen after I kill a mob or loot it"; dryrun's CAMP): its work and its worst moment are checked as walking's are"""
    out = {}
    # (and your characters' real state as saved at logout, the newest few: wowgold.replay, 2026-12-06)
    for label, kw in {**scenarios(sv), **R.scenarios(sv)}.items():
        if only is not None and label not in only:
            continue
        r = D.run(addon_dir, sv, src=src, count=True, walk=True, camp=not kw.get("new"), around=not kw.get("new"),
                  shift=shift, login_min=LOGIN_MIN, zones=(zones or {}).get(label), **kw)
        out[label] = {"work": r["work_k"], "worst": r["worst_frame_k"], "busy": r.get("busy_frames", {}),
                      "memory": {k: r["memory_kb"][k] for k in ("after login", "after session")},
                      "zones": r.get("zones") or {},
                      "skip": (r.get("coverage") or {}).get("skip began on") or "",
                      "errors": [e.splitlines()[0][:200] for e in r["errors"]]}
    return out


def source_hash(root: Path = ROOT) -> str:
    """the addon's tracked files as they are on disk now: what a build ships"""
    names = subprocess.run(["git", "ls-files", "addon/Goldfang", "addon/Goldfang_Guide"], cwd=root, check=True,
                           capture_output=True, text=True).stdout.split()
    h = hashlib.sha256()
    for n in sorted(names):
        p = root / n
        if p.is_file():
            h.update(n.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def checkout(commit: str) -> Path:
    """that commit's addon source in a folder of its own; returns its Goldfang folder"""
    data = subprocess.run(["git", "archive", "--format=zip", commit, "addon/Goldfang", "addon/Goldfang_Guide"], cwd=ROOT,
                          check=True, capture_output=True).stdout
    where = Path(tempfile.mkdtemp(prefix="gfspeed"))
    zipfile.ZipFile(io.BytesIO(data)).extractall(where)
    return where / "addon" / "Goldfang"


def compare(old: dict, new: dict) -> list[str]:
    """what got slower or heavier, a line each (empty: it passes)"""
    bad = []
    for sc, n in new.items():
        o = old.get(sc)
        if n["errors"]:
            bad.append(f"{sc}: errors in the test client: {n['errors'][0]}")
        for label, w in n["worst"].items():
            if w > FRAME_MAX_K:
                bad.append(f"{sc}, {label}: a frame does ~{w / D.COUNT_PER_MS:.1f} ms of work (limit ~{FRAME_MAX_K / D.COUNT_PER_MS:.0f} ms)")
        if not o:
            continue
        for label, w in n["work"].items():
            was = o["work"].get(label)
            if label in NOT_GATED or was is None:
                continue
            # (another quest skipped isn't the same moment: how far its place is, the way there looked for, is most of it.
            # Then only that it isn't long, five presses in one. 2026-12-26: an escort now held put others first)
            if label == SKIP and n.get("skip") != o.get("skip"):
                if w > SKIP_MAX_K:
                    bad.append(f"{sc}, {label}: ~{w / D.COUNT_PER_MS:.1f} ms (limit ~{SKIP_MAX_K / D.COUNT_PER_MS:.0f} ms, on another quest than before)")
                continue
            if w - was >= STEP_MIN_K and w > was * (1 + STEP_PCT / 100):
                bad.append(f"{sc}, {label}: {pct(was, w)} work (~{was / D.COUNT_PER_MS:.1f} -> {w / D.COUNT_PER_MS:.1f} ms)")
        for label, w in n["worst"].items():
            was = o["worst"].get(label)
            if was is not None and w - was >= FRAME_MIN_K and w > was * (1 + FRAME_PCT / 100):
                bad.append(f"{sc}, {label}: worst frame {pct(was, w)} heavier (~{was / D.COUNT_PER_MS:.1f} -> {w / D.COUNT_PER_MS:.1f} ms)")
        for label, f in n.get("busy", {}).items():
            was = o.get("busy", {}).get(label)
            if was is not None and f - was >= BUSY_MIN and f > was * (1 + BUSY_PCT / 100):
                bad.append(f"{sc}, {label}: {f} frames over ~1 ms, {was} before")
        for label, kb in n["memory"].items():
            was = o["memory"].get(label)
            if was is not None and kb - was >= max(MEM_MIN_KB, was * MEM_PCT / 100):
                bad.append(f"{sc}, memory {label}: {was:,} -> {kb:,} KB")
    return bad


def pct(a: float, b: float) -> str:
    return f"{(b - a) / a * 100:+.0f}%" if a else "new"


def summary(old: dict | None, new: dict) -> list[str]:
    """the play moments that matter, before and after, ms at the test client's rate"""
    keys = ("ADDON_LOADED + PLAYER_LOGIN", "Next box x10", "walk, minimap", "walk, map open", "loot + bags", "quest turn-in", "zone change",
            "questing in a camp", "running around")
    lines = []
    for sc, n in new.items():
        o = (old or {}).get(sc)
        tot = sum(w for k, w in n["work"].items() if k not in NOT_GATED)
        parts = []
        for k in keys:
            if k in n["work"]:
                was = o["work"].get(k) if o else None
                parts.append(f"{k} {n['work'][k] / D.COUNT_PER_MS:.1f}" + (f" ({pct(was, n['work'][k])})" if was else ""))
        worst = max([w for k, w in n["worst"].items() if k.startswith("walk")] or [0])
        camp = n["worst"].get("questing in a camp")
        run = n["worst"].get("running around")
        busy = n.get("busy", {}).get("running around")
        otot = sum(w for k, w in o["work"].items() if k not in NOT_GATED) if o else None
        lines.append(f"{sc}: all {tot / D.COUNT_PER_MS:.0f} ms" + (f" ({pct(otot, tot)})" if otot else "")
                     + f", worst walking frame {worst / D.COUNT_PER_MS:.1f} ms"
                     + (f", worst moment in a camp {camp / D.COUNT_PER_MS:.1f} ms" if camp is not None else "")
                     + (f", running around: worst {run / D.COUNT_PER_MS:.1f} ms, {busy} frames over 1 ms" if run is not None else "")
                     + f", memory after login {n['memory']['after login']:,} KB")
        lines.append("    " + ", ".join(parts))
    return lines


def baseline() -> dict | None:
    return json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.is_file() else None


# a moment's work can swing by one of the guide's passes with the game's clock as the addon loads (dryrun.run's shift:
# 2026-12-14, questing in a camp read 691.6 or 839.7 ms in both 0.29.85 and 0.29.86 by the work a file did at load).
# A scene that fails on work, its worst frame or busy frames is measured again, both versions, at these shifts, and
# each version's best is compared: a real slowdown is slower whichever way the passes fall
SHIFTS = (2000, 20000, 200000)


def settle(old: dict, new: dict, old_src: Path, addon_dir: Path, sv: Path | None) -> list[str]:
    """the scenes failing on work, worst frame or busy frames, measured again at SHIFTS (both versions; each keeps
    its best); the scenes measured again. Where the guide goes to another zone than the last build's did, the last build is
    sent there too (dryrun.ZONES) and only that counts: walking to the next zone is more work than standing in this one,
    in any version, and the check is for slower code (2026-12-28)"""
    moved = {sc for sc in set(new) & set(old) if new[sc].get("zones") and old[sc].get("zones") and new[sc]["zones"] != old[sc]["zones"]}
    failing = {sc for sc in set(new) & set(old)
               if any(" work (" in line or "worst frame" in line or "frames over" in line or (sc in moved and "memory" in line)
                      for line in compare({sc: old[sc]}, {sc: new[sc]}))}
    for sc, m in (measure(old_src, addon_dir, sv, only=failing & moved, zones={sc: new[sc]["zones"] for sc in moved})
                  if failing & moved else {}).items():
        old[sc] = m if not m["errors"] else old[sc]
    for shift in SHIFTS if failing else ():
        went = {}
        for side, src in ((new, D.SRC), (old, old_src)):
            for sc, m in measure(src, addon_dir, sv, only=failing, shift=shift, zones=went).items():
                if side is new and sc in moved:
                    went[sc] = m.get("zones") or {}
                for key in ("work", "worst", "busy"):
                    for label, v in m.get(key, {}).items():
                        if label in side[sc].get(key, {}):
                            side[sc][key][label] = min(side[sc][key][label], v)
    return sorted(failing)


def check(against: str | None = None, verbose: bool = True) -> dict:
    """measure this source and the build to beat on today's data; {ok, problems, new, old, against, source}"""
    addon_dir, sv = D.discover()
    base = baseline()
    commit = against or (base or {}).get("commit")
    new = measure(D.SRC, addon_dir, sv)
    old, note = None, ""
    if commit:
        src = checkout(commit)
        try:
            old = measure(src, addon_dir, sv)
            if any(o["errors"] for o in old.values()):   # (the old code on today's data: its numbers from its publish)
                note = "the last build errors on today's data, so it's compared with its numbers from when it was published"
                old = (base or {}).get("measured")
            elif compare(old, new):
                again = settle(old, new, src, addon_dir, sv)
                if again:
                    note = f"measured again at {len(SHIFTS)} load timings, each version's best: {', '.join(again)}"
        finally:
            shutil.rmtree(src.parent.parent, ignore_errors=True)
    problems = compare(old or {}, new)
    out = {"ok": not problems, "problems": problems, "new": new, "old": old, "against": commit, "note": note,
           "source": source_hash(), "when": datetime.datetime.now().isoformat(timespec="seconds")}
    if verbose:
        print(f"speed check against {commit or '(nothing yet)'}" + (f" ({base['version']})" if base and commit == base.get("commit") else ""))
        if note:
            print("  " + note)
        for line in summary(old, new):
            print("  " + line)
        print("  PASSED" if not problems else "  FAILED:\n    " + "\n    ".join(problems))
    return out


def save(result: dict, version: str) -> Path:
    """dist/speed-<version>.json, which publishing reads"""
    DIST.mkdir(exist_ok=True)
    p = DIST / f"speed-{version}.json"
    p.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return p


def passed_for(version: str) -> tuple[bool, str]:
    """(ok, why) for publishing this version: its check passed and the addon hasn't changed since"""
    p = DIST / f"speed-{version}.json"
    if not p.is_file():
        return False, "not checked"
    r = json.loads(p.read_text(encoding="utf-8"))
    if r.get("source") != source_hash():
        return False, "the addon changed since it was checked"
    return bool(r.get("ok")), "; ".join(r.get("problems", [])[:5]) or "passed"


def record(version: str) -> None:
    """after a publish: this build is the one to beat (its commit, and what it measured, for when its code can't run)"""
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "addon"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    p = DIST / f"speed-{version}.json"
    measured = json.loads(p.read_text(encoding="utf-8"))["new"] if p.is_file() else None
    BASELINE.write_text(json.dumps({"version": version, "commit": head, "addon_uncommitted": bool(dirty),
                                    "published": datetime.date.today().isoformat(), "measured": measured}, indent=1),
                        encoding="utf-8")


def version() -> str:
    import re
    return re.search(r"^## Version:\s*(\S+)", (ROOT / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8"), re.M).group(1)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    against = next((a.split("=", 1)[1] for a in argv if a.startswith("--against=")), None)
    r = check(against)
    if not against:
        print("  saved:", save(r, version()))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
