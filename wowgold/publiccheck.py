"""Nothing of yours in the public repository (2026-11-22, the owner: nothing public until it's ready; before it is,
the published copy must hold no real character names, no owner's name, no account ids, no email, no Windows username,
and no other addon's name except in CREDITS.md).

    python -m wowgold.publiccheck [path]     # default dist/goldfang-repo; exit 1 with file:line findings
    python -m wowgold.publiccheck --strict   # every other addon's name outside CREDITS.md fails too, code included

The private values are never written down here: they're read when it runs, from this PC:
  * the owner's name and email: `git config user.name` / `user.email` (and their parts);
  * the Windows username: USERNAME / USERPROFILE / HOME;
  * character names: the companion's database (release.your_names), the SavedVariables copies in work/ ("Name - Realm"),
    and the private rename script's list of the real names it replaced (tools/rename_characters.py, never published);
  * account ids: the WTF account folder in the database's source_files paths, and wowgold.toml's `account`;
  * secrets: the Battle.net API keys (BLIZZARD_CLIENT_ID / _SECRET) and the shared database's install id and token.
"Vzi" (the published author, release.AUTHORS) is allowed. Findings show the category, never the value itself.

Other addons' names come from CREDITS.md (its bold sources, the "not affiliated with" list and the optional addons
it reads), the SavedVariables files the pipeline copies (pipeline.SOURCES) and the addons Goldfang checks for in game.
Outside CREDITS.md they fail in the player-facing files (README, PRIVACY, the player guide, the store page, the site,
the .toc); elsewhere (code that reads those addons' files, developer docs, tests) they're counted as warnings, and
fail with --strict. Anywhere outside CREDITS.md, a line that names one as where Goldfang's work came from ("was X's",
"replaces X's", "the way X does", "X-style", "built from") fails even without --strict (2026-11-22, the owner:
naming an addon you have installed is fine, "something that says I used this to build my data is probably not
great")."""
from __future__ import annotations

import ast
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

from .paths import project_root

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "dist" / "goldfang-repo"
ALLOWED_FILE = "CREDITS.md"   # the licences require the sources named; nowhere else
# what players read: an addon's name here fails even without --strict
PLAYER_FACING = ("README.md", "PRIVACY.md", "CHANGELOG.md", "docs/player-guide.md", "docs/store-page.md",
                 "docs/store-description.html", "docs/beta.md", "site/", "addon/Goldfang/Goldfang.toc",
                 "addon/Goldfang_Guide/Goldfang_Guide.toc")
# words CREDITS.md uses that aren't another addon (Goldfang itself, Blizzard and its trademarks, licences)
NOT_ADDONS = {"goldfang", "ledgerwright", "blizzard", "entertainment", "battle.net", "api", "world", "warcraft", "wow",
              "inc", "gplv3", "gpl", "mit", "pc", "goldfang.gg", "lua", "appdata",
              "cmangos", "classic-db"}   # (a database project, not an addon)
MIN_LEN = 3
# a line saying Goldfang's work came from another addon (with that addon's name on the same line)
PROVENANCE = re.compile(
    r"\bwas\s+[\w.-]+'s\b|\breplac(?:es|ed|ing)\s+[\w.-]+'s\b|\bthe way\s+[\w.-]+\b|\bas\s+[\w.-]+(?:'s\s+\w+)?\s+"
    r"(?:does|would|says)\b|[\w.-]+-style\b|\bbuild anything\b|\bderived\b|\bcopied from\b|\btaken from\b|"
    r"\bbuilt (?:on|from)\b|\bbuilds on\b|\binspired by\b|\bmatched\s+[\w.-]+'s\b|\bsame outputs as\b|"
    r"\bpull the existing data\b|\blike\s+[\w.-]+'s\b", re.I)


# ---------------------------------------------------------------------------- private values, read at run time

def _git(key: str, cwd: Path = ROOT) -> str:
    try:
        r = subprocess.run(["git", "config", "--get", key], cwd=cwd, capture_output=True, text=True, timeout=10)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _homes() -> list[Path]:
    """Where the local data may be: this checkout, WOWGOLD_HOME, and the main checkout when this is a git worktree."""
    out = [ROOT, project_root()]
    try:
        r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT,
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            out.append(Path(r.stdout.strip()).parent)
    except (OSError, subprocess.SubprocessError):
        pass
    seen, uniq = set(), []
    for p in out:
        k = str(p.resolve()).lower()
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq


NAME_REALM = re.compile(r'"([A-Z][^\W\d_]{1,11}) - [^"\n]{2,40}"')   # UnitFullName-style "Name - Realm" in saved data
ACCOUNT_DIR = re.compile(r"[\\/]WTF[\\/]Account[\\/]([^\\/]+)[\\/]", re.I)


def _db_values(db: Path, found: dict) -> None:
    from .release import your_names
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error:
        return
    try:
        for n in your_names(con):
            found["character"].add(n)
        for sql in ("SELECT DISTINCT character FROM character_xp", "SELECT DISTINCT character FROM gold_log",
                    "SELECT DISTINCT character FROM gold_observations"):
            try:
                for (c,) in con.execute(sql):
                    if c:
                        found["character"].add(str(c).split()[0])
            except sqlite3.Error:
                pass
        try:
            for (p,) in con.execute("SELECT DISTINCT src_path FROM source_files"):
                m = ACCOUNT_DIR.search(str(p))
                if m and m.group(1) != "SavedVariables":
                    found["account id"].add(m.group(1))
        except sqlite3.Error:
            pass
    finally:
        con.close()


def _rename_script_names(path: Path) -> set:
    """The real names tools/rename_characters.py replaced (its FULL and FIRST dicts' keys), read without running it."""
    out = set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return out
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and any(
                isinstance(t, ast.Name) and t.id in ("FULL", "FIRST") for t in node.targets):
            for k in node.value.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    out.add(k.value)
                    out.add(k.value.split()[0])
    return out


def private_values(homes: list[Path] | None = None, env=None, git=_git) -> dict[str, set]:
    """{category: values} from this PC (see the module docstring). homes, env and git are for the tests."""
    env = os.environ if env is None else env
    found = {k: set() for k in ("owner name", "email", "windows username", "character", "account id", "secret")}
    name = git("user.name")
    if name:
        found["owner name"].add(name)
        found["owner name"].update(p for p in re.split(r"[\s._-]+", name) if len(p) >= 4)
    email = git("user.email")
    if email and "noreply" not in email:
        found["email"].add(email)
        local = email.split("@", 1)[0]
        if len(local) >= 4:
            found["email"].add(local)
    for v in (env.get("USERNAME"), env.get("USER")):
        if v:
            found["windows username"].add(v)
    for v in (env.get("USERPROFILE"), env.get("HOME")):
        if v:
            found["windows username"].add(Path(v).name)
    for k in ("BLIZZARD_CLIENT_ID", "BLIZZARD_CLIENT_SECRET"):
        if env.get(k):
            found["secret"].add(env[k])
    for home in (homes if homes is not None else _homes()):
        db = home / "data" / "wowgold.sqlite"
        if db.is_file():
            _db_values(db, found)
        for sv in [*(home / "work" / "dryrun").glob("*.lua"), *(home / "work" / "sv").glob("*.lua")]:
            try:
                text = sv.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            found["character"].update(NAME_REALM.findall(text))
        script = home / "tools" / "rename_characters.py"
        if script.is_file():
            found["character"].update(_rename_script_names(script))
        share = home / "data" / "share.json"
        if share.is_file():
            try:
                s = json.loads(share.read_text(encoding="utf-8"))
                found["secret"].update(str(s[k]) for k in ("install", "token") if s.get(k))
            except (OSError, ValueError):
                pass
        toml = home / "wowgold.toml"
        if toml.is_file():
            try:
                import tomllib
                acct = tomllib.loads(toml.read_text(encoding="utf-8")).get("account")
                if acct:
                    found["account id"].add(str(acct))
            except (OSError, ValueError):
                pass
    from .release import AUTHORS
    allowed = {a.lower() for a in AUTHORS}
    return {k: {v for v in vs if len(v) >= MIN_LEN and v.lower() not in allowed} for k, vs in found.items()}


# ---------------------------------------------------------------------------- other addons' names

def credits_names(text: str) -> set:
    """The third-party names CREDITS.md gives: its bold sources (split at "/"), the "not affiliated with" list and the
    optional addons it reads, minus Goldfang, Blizzard and the like."""
    out = set()
    for b in re.findall(r"\*\*([^*]+)\*\*", text):
        for part in b.split("/"):
            part = re.sub(r"\(.*?\)", "", part).strip()
            if part:
                out.add(part.split()[0])
    for m in re.finditer(r"not affiliated with ([^.]+)\.", text, re.I):
        out.update(w.split()[0] for w in re.split(r",\s*|\s+or\s+|\s+and\s+", m.group(1)) if w.strip())
    for m in re.finditer(r"data from:\s*([^.]+)\.", text, re.I | re.S):
        body = re.sub(r"\([^)]*\)", "", m.group(1))
        for w in re.split(r",\s*|\s+and\s+(?:its\s+)?", body):
            w = w.strip()
            if w:
                out.add(w.split()[0])
    out = {re.sub(r"[^\w.-]", "", w) for w in out}
    return {w for w in out if len(w) >= MIN_LEN and w.lower() not in NOT_ADDONS}


def code_names(root: Path = ROOT) -> set:
    """Addon names the code itself keeps: the SavedVariables the pipeline copies, the addons Goldfang checks for."""
    out = set()
    try:
        from .pipeline import SOURCES
        for name, _ in SOURCES:
            out.add(name.rsplit(".", 1)[0].split("_")[0])
    except Exception:  # noqa: BLE001  (the pipeline's imports aren't needed for the check)
        pass
    for f in (root / "addon").glob("Goldfang*/*.lua"):
        out.update(re.findall(r'\bloaded\(\s*"(\w+)"', f.read_text(encoding="utf-8", errors="replace")))
    # the in-game guard's list (tests/test_no_other_addon_names.py: the names in its re.compile patterns)
    guard = root / "tests" / "test_no_other_addon_names.py"
    if guard.is_file():
        for line in guard.read_text(encoding="utf-8").splitlines():
            if "re.compile(" in line:
                for lit in re.findall(r'r"([^"]*)"', line):
                    out.update(re.findall(r"(?<![\\A-Za-z])([A-Z][A-Za-z0-9]{2,})", lit))
    return {w for w in out if len(w) >= MIN_LEN and w.lower() not in NOT_ADDONS}


def addon_names(root: Path) -> set:
    credits = root / ALLOWED_FILE
    names = credits_names(credits.read_text(encoding="utf-8")) if credits.is_file() else set()
    return names | code_names(root if (root / "addon").is_dir() else ROOT)


# ---------------------------------------------------------------------------- the scan

def _pattern(values, flags=re.I):
    vals = sorted({v for v in values if v}, key=len, reverse=True)
    if not vals:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(v) for v in vals) + r")(?![A-Za-z0-9])", flags)


def _files(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.relative_to(root).parts:
            yield p


GAME_DATA = ("Quests.lua", "GuideData.lua",   # (generated from the game's quest data: NPC, quest and item names;
             "QuestsShipped.lua", "GuideDataShipped.lua")   # the release's copies under these since 2026-12-07)


def scan(root: Path, private: dict[str, set], addons: set, strict: bool = False) -> dict[str, list[str]]:
    """{"errors": [...], "warnings": [...]}, each "file:line: [category] the line, the value masked"."""
    errors, warnings, notes = [], [], []
    files = []
    for f in _files(root):
        raw = f.read_bytes()
        binary = b"\0" in raw[:4096]
        # binary (images): only its readable runs (metadata), so compressed bytes can't match by chance
        text = "\n".join(re.findall(r"[\x20-\x7e]{6,}", raw.decode("latin-1"))) if binary else raw.decode("utf-8", errors="replace")
        files.append((f.relative_to(root).as_posix(), binary, text))
    # a character's first name that's also an ordinary word ("Bank", written in lower case somewhere) isn't personal on
    # its own: the full name still is (release.py's rule)
    chars = set(private.get("character") or ())
    ordinary = {v for v in chars if " " not in v and any(
        re.search(r"(?<![A-Za-z0-9])" + re.escape(v.lower()) + r"(?![A-Za-z0-9])", t) for _, b, t in files if not b)}
    if ordinary:
        notes.append(f"{len(ordinary)} character first name(s) skipped on their own: also an ordinary word in the files")
    pats = {}
    for cat, vals in private.items():
        # character names as written (capitalised), the rest in any case
        p = _pattern(set(vals) - ordinary if cat == "character" else vals, 0 if cat == "character" else re.I)
        if p:
            pats[cat] = p
    addon_pat = _pattern(addons)
    # in the game's own data (GAME_DATA: the quest database the release writes from the quest data), a first or last name
    # alone is an NPC's or a quest's (2026-11-28: a Classic NPC with the owner's first name): there only the whole name counts
    data_pats = dict(pats)
    whole = {v for v in private.get("owner name") or () if " " in v.strip()}
    if "owner name" in data_pats:
        wp = _pattern(whole, re.I) if whole else None
        if wp:
            data_pats["owner name"] = wp
        else:
            data_pats.pop("owner name")

    def mask(line: str) -> str:
        for cat, p in pats.items():
            line = p.sub(f"<{cat}>", line)
        return line.strip()[:160]

    for rel, binary, text in files:
        for cat, p in pats.items():
            if p.search(rel):
                errors.append(f"{p.sub(f'<{cat}>', rel)}: [{cat}] in the file's path")
        if binary:
            for cat, p in pats.items():
                if p.search(text):
                    errors.append(f"{rel}: [{cat}] in the file's bytes")
            continue
        player = rel.startswith(PLAYER_FACING)
        line_pats = data_pats if rel.split("/")[-1] in GAME_DATA else pats
        for n, line in enumerate(text.splitlines(), 1):
            for cat, p in line_pats.items():
                if p.search(line):
                    errors.append(f"{rel}:{n}: [{cat}] {mask(line)}")
            # the .toc's load order (OptionalDeps): read by the client, never shown
            if rel.endswith(".toc") and re.match(r"##\s*(Optional|Required)?Dep", line, re.I):
                continue
            if addon_pat and rel != ALLOWED_FILE:
                m = addon_pat.search(line)
                if m and PROVENANCE.search(line):
                    errors.append(f"{rel}:{n}: [built from another addon: {m.group(0)}] {mask(line)}")
                elif m:
                    entry = f"{rel}:{n}: [other addon: {m.group(0)}] {mask(line)}"
                    (errors if player or strict else warnings).append(entry)
    if (root / ".git").exists():
        # the history too: authors, committers, messages and every earlier version of a file (--update builds on the
        # published history, so a name that was there once stays there)
        for what, args in (("a commit's author, committer or message", ["--format=%an <%ae> %cn <%ce>%n%B"]),
                           ("an earlier version of a file", ["-p", "--format="])):
            try:
                log = subprocess.run(["git", "log", "--all", *args], cwd=root, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=120).stdout
            except (OSError, subprocess.SubprocessError):
                log = ""
            # (each earlier version by its file: the game's data as above, where a first name alone is an NPC's.
            # 2026-12-04: release/Quests.lua, committed for the build server, has the Classic NPC with the owner's
            # first name, and the history stopped every update)
            parts = re.split(r"(?m)^(?=diff --git )", log) if args[0] == "-p" else [log]
            for part in parts:
                head = re.match(r"diff --git a/(\S+)", part)
                use = data_pats if head and head.group(1).split("/")[-1] in GAME_DATA else pats
                for cat, p in use.items():
                    if p.search(part) and f".git: [{cat}] in {what}" not in errors:
                        errors.append(f".git: [{cat}] in {what}")
    return {"errors": errors, "warnings": warnings, "notes": notes}


def check(root: Path, strict: bool = False, private=None) -> dict[str, list[str]]:
    private = private_values() if private is None else private
    return scan(root, private, addon_names(root), strict)


def summary(r: dict, root: Path, private: dict | None = None, all_warnings: bool = False) -> str:
    lines = [f"public check of {root}:"]
    if private is not None:
        lines.append("  private values read from this PC: " + ", ".join(f"{k} {len(v)}" for k, v in private.items()))
    lines += [f"  note: {n}" for n in r.get("notes", ())]
    if r["errors"]:
        lines.append(f"  {len(r['errors'])} problem(s):")
        lines += [f"    {e}" for e in r["errors"]]
    if r["warnings"]:
        by_file = {}
        for w in r["warnings"]:
            by_file[w.split(":", 1)[0]] = by_file.get(w.split(":", 1)[0], 0) + 1
        lines.append(f"  {len(r['warnings'])} other addon name(s) outside the player-facing files, in {len(by_file)} file(s)"
                     " (code that reads their files, developer docs, tests; --strict fails on them):")
        if all_warnings:
            lines += [f"    {w}" for w in r["warnings"]]
        else:
            lines += [f"    {f}: {n}" for f, n in sorted(by_file.items(), key=lambda kv: -kv[1])[:25]]
            if len(by_file) > 25:
                lines.append(f"    ... and {len(by_file) - 25} more file(s) (--all lists every line)")
    if not r["errors"]:
        lines.append("  ok: nothing private, and no other addon named where players read")
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    strict, all_w = "--strict" in argv, "--all" in argv
    args = [a for a in argv if not a.startswith("--")]
    root = Path(args[0]) if args else DEFAULT
    if not root.is_dir():
        print(f"{root}: not found (build it first: python tools/make_public_repo.py)")
        return 2
    private = private_values()
    r = check(root, strict, private)
    if hasattr(sys.stdout, "reconfigure"):   # a line with a character the Windows console lacks ("≤") mustn't stop it
        sys.stdout.reconfigure(errors="replace")
    print(summary(r, root, private, all_w))
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
