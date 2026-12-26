"""Build a release package of Goldfang (release plan sections 6 and 8): the addon as anyone would install it, with the
data it can ship and nothing of yours.

    python -m wowgold.release            # dist/Goldfang/ and dist/Goldfang-<version>.zip, then a fresh-player dry run

What goes in:
  * the addon source, with placeholder Data.lua, Prices.lua, Quests.lua, Status.lua and Migrate.lua, and the guide's
    GuideData.lua (the PC companion writes those);
  * QuestsShipped.lua (and the guide's GuideDataShipped.lua) for both factions from Questie's Forever data (GPLv3),
    with Goldfang's own route order (the one the route guard played through and kept: checked_route), and each quest's
    gold valued at vendor and Classic rates only: Battle.net API prices can't be shipped (API terms), and your own
    turn-ins, quest times, characters and history never go in;
  * LICENSE (GPLv3) and CREDITS.md.
It refuses to finish if any of your characters' names turn up in the package.
"""
from __future__ import annotations

import re
import shutil
import sys
import zipfile
from pathlib import Path

from .paths import project_root

GENERATED_STUBS = ("Data.lua", "Prices.lua", "Quests.lua", "Status.lua", "Migrate.lua")
GUIDE_STUBS = ("GuideData.lua",)
# (2026-12-07: the quest data ships under names no companion writes, QuestsShipped.lua and GuideDataShipped.lua, so an
# older companion can't put its older route over this version's, and the game falls back on it when the companion's
# Quests.lua is older or can't be read: wowgold.dataformat)
AUTHORS = ("Vzi",)            # the name Goldfang is published under (2026-11-15, the owner's choice): allowed in the package
DROP_CLASSES = (7, 9, 15)     # trade goods, recipes, reagents/misc: the items whose drop sources tooltips list


def _version(src: Path) -> str:
    m = re.search(r"^## Version:\s*(\S+)", (src / "Goldfang.toc").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "0"


def checked_route(folder: Path | None = None) -> dict:
    """The levelling route the route guard judged (wowgold.routeguard): the one in the export's route cache, which the
    owner's game uses (2026-11-28, the owner: "Sure", after a release built its own route afresh, never played through,
    and an Undead's stuck at 16). Its steps are quest ids in order, nothing of anyone's own. Refuses without one"""
    import json
    folder = folder or project_root() / "work" / "route_cache"
    files = sorted(Path(folder).glob("route_*.json"), key=lambda f: f.stat().st_mtime)
    if not files:
        raise RuntimeError(f"no checked route in {folder}: run the companion (python -m wowgold.addon install) first")
    hit = json.loads(files[-1].read_text(encoding="utf-8"))
    steps = hit["steps"]
    # (built by this planner: 2026-12-01, 0.29.4 to 0.29.9 shipped the route checked on 11-28, the release's own route
    # changes, the solo route among them, never in it)
    from . import journey as JY
    if hit.get("jv") != JY.VERSION:
        raise RuntimeError(f"the checked route in {folder} was built by planner version {hit.get('jv', 'before 43')}, "
                           f"not {JY.VERSION}: run the companion (python -m wowgold.addon install) and let the route "
                           f"guard judge the new route first")
    missing = [f for f in ("H", "A") if f not in steps]
    if missing:
        raise RuntimeError(f"the checked route has no {'/'.join(missing)} route: run the companion for both factions first")
    return steps


ROUTE_FILE = "route.json"   # (dist/, and the companion's release/ folder)


def route_file(path: Path, route: dict, addons: str | None) -> Path:
    """the release's route for every player's companion (2026-12-02, the owner: "why would they rebuild the route, what's
    the benefit?"; then yes): a player with QuestieDB had their companion plan its own route every hour, unchecked, 5 to 9
    h slower to 60 than the checked one in the overnight builds. Its planner version, the steps, and the quests Questie's
    blacklist leaves out (a player with QuestieDB and no Questie has none)"""
    import json
    from . import journey as JY
    from . import questie as Q
    path.write_text(json.dumps({"jv": JY.VERSION, "steps": route, "notreal": sorted(Q.blacklist(addons))}),
                    encoding="utf-8")
    return path


def shipped_route(path: Path | None = None) -> dict | None:
    """the route the companion carries (route_file), or None: none carried (run from source), or a planner's other than
    this one's"""
    import json
    from . import journey as JY
    from .paths import resource_root
    path = path or resource_root() / "release" / ROUTE_FILE
    try:
        hit = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(hit, dict) or hit.get("jv") != JY.VERSION or not isinstance(hit.get("steps"), dict):
        return None
    return hit


def build_quests(con, addons: str, route: dict | None = None) -> str:
    """Quests.lua for both factions, valued without AH prices or anyone's own data, with the checked route
    (checked_route) unless one's given."""
    from . import classicdb as C
    from . import questdb as QD
    from . import questroute as QR
    C.ensure(con)
    v = QR.valuer(con, addons, {}, None)    # no AH values: rewards at vendor price, kill loot as coin
    drop_items = {int(r[0]) for r in con.execute(
        f"SELECT DISTINCT d.item FROM classic_drops d JOIN classic_items i ON i.item = d.item "
        f"WHERE i.class IN ({','.join('?' * len(DROP_CLASSES))}) OR i.quality >= 2", DROP_CLASSES)}
    db = QD.build(con, addons, drop_items, v.quest, factions=("H", "A"), own_times=False,
                  own_drops=False,   # (the estimates and Classic's drop rates, not your times or your looting)
                  own_trainers=True,   # (the class trainers' lists your games read: game facts, no names; 2026-11-28,
                                       # the owner said ship them: the Classic spell list is wrong for Forever)
                  route_steps=route if route is not None else checked_route())
    if not db:
        raise RuntimeError("no Questie data: QuestieDB must be installed in this PC's AddOns folder")
    need_guide(db)
    import time
    return QD.render(db, int(time.time()))


def need_guide(db: dict) -> None:
    """a release has a guide for both factions, or it isn't one"""
    without = [f for f in ("H", "A") if not any(k.split(".", 1)[0] == f and v for k, v in (db.get("steps") or {}).items())]
    if db.get("guide_error") or without:
        raise RuntimeError(f"no guide built for {' and '.join(without) or 'a faction'}: {db.get('guide_error') or 'no steps'}")


def your_names(con) -> set:
    """Your characters' names (and first names), to make sure none ship."""
    names = set()
    for sql in ("SELECT character FROM addon_characters", "SELECT DISTINCT character FROM addon_sessions",
                "SELECT DISTINCT character FROM character_played"):
        try:
            for (c,) in con.execute(sql):
                if c:
                    names.add(c)
                    names.add(c.split()[0])
        except Exception:  # noqa: BLE001
            pass
    return {n for n in names if len(n) >= 3}


def leaks(folder: Path, names: set) -> list[str]:
    out = []
    for f in folder.rglob("*"):
        if f.is_file() and f.suffix in (".lua", ".toc", ".md", ".txt", ".xml"):
            text = f.read_text(encoding="utf-8", errors="replace")
            for n in names:
                if re.search(r"\b" + re.escape(n) + r"\b", text):
                    out.append(f"{f.relative_to(folder)}: {n}")
    return out


def package_readme(root: Path) -> str:
    """The player guide as the package's README, its screenshots left out: they're the website's (2.9 MB), not the
    addon's, and a link to a file the package doesn't have is a broken picture (the 2026-12-08 review)."""
    guide = (root / "docs" / "player-guide.md").read_text(encoding="utf-8")
    return re.sub(r"(?m)^!\[[^\]]*\]\([^)\s]+\)[ \t]*\r?\n(?:[ \t]*\r?\n)?", "", guide)


def build(root: Path | None = None, out: Path | None = None, addons: str | None = None) -> dict:
    from .db import connect
    from .paths import discover
    from .pipeline import load_config
    root = root or project_root()
    cfg = load_config(root)
    src = root / "addon" / "Goldfang"
    out = out or root / "dist"
    pkg = out / "Goldfang"
    if pkg.exists():
        shutil.rmtree(pkg)
    shutil.copytree(src, pkg, ignore=shutil.ignore_patterns("*.tmp"))
    # the levelling guide, its own addon beside it (2026-11-29, the split)
    gpkg = out / "Goldfang_Guide"
    if gpkg.exists():
        shutil.rmtree(gpkg)
    shutil.copytree(root / "addon" / "Goldfang_Guide", gpkg, ignore=shutil.ignore_patterns("*.tmp"))
    for name in GENERATED_STUBS:   # the source's own placeholders, whatever a local install has
        shutil.copy2(src / name, pkg / name)
    for name in GUIDE_STUBS:
        shutil.copy2(root / "addon" / "Goldfang_Guide" / name, gpkg / name)
    addons = addons or str(discover(cfg.get("install_dir"), cfg.get("account")).addons)
    con = connect(root / cfg["db_path"])
    from .questdb import split_text
    route = checked_route()
    core, guide_part = split_text(build_quests(con, addons, route))
    # the route and the quests not in the game, for the companion to carry (route_file): a player whose companion
    # builds the quest data from their own QuestieDB follows this route too, not one planned on their PC unchecked
    route_file(out / ROUTE_FILE, route, addons)
    from .dataformat import SHIPPED, shipped_text
    (pkg / SHIPPED["quests"]).write_text(shipped_text(core, "quests"), encoding="utf-8")
    (gpkg / SHIPPED["guide"]).write_text(shipped_text(guide_part, "guide"), encoding="utf-8")   # (the guide's part)
    # each region's auction prices as the feed has them now, for a player without the companion (2026-12-13)
    from .pricesnapshot import build as price_snapshot
    snapshot = price_snapshot(pkg / "PricesShipped.lua", root)
    for f in ("LICENSE", "CREDITS.md", "PRIVACY.md", "CHANGELOG.md"):
        shutil.copy2(root / f, pkg / f)
    (pkg / "README.md").write_text(package_readme(root), encoding="utf-8")
    # a first name that's also an ordinary word ("Bank") isn't personal: skip any the public quest data has too
    public = (pkg / SHIPPED["quests"]).read_text(encoding="utf-8")
    names = {n for n in your_names(con) if " " in n or not re.search(r"\b" + re.escape(n) + r"\b", public)}
    names -= set(AUTHORS)   # the published author name is meant to be there
    bad = leaks(pkg, names) + leaks(gpkg, names)
    if bad:
        raise RuntimeError("your characters' names are in the package: " + "; ".join(bad[:10]))
    ver = _version(src)
    zpath = out / f"Goldfang-{ver}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for folder in (pkg, gpkg):
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, Path(folder.name) / f.relative_to(folder))
    return {"folder": pkg, "guide": gpkg, "zip": zpath, "version": ver, "size_kb": zpath.stat().st_size // 1024,
            "prices": snapshot}


def main(argv=None) -> int:
    r = build()
    print(f"Goldfang {r['version']}: {r['folder']}  ({r['zip'].name}, {r['size_kb']} KB)")
    from . import dryrun
    d = dryrun.run(r["folder"], None, src=r["folder"])     # a fresh player: no saved data, no companion
    quests = d["views"].get("quests", 0)
    print(f"fresh-player dry run: {len(d['errors'])} errors, quests view {quests} rows, memory {d['memory_kb']['after load']} KB")
    for e in d["errors"][:5]:
        print("  ", e.splitlines()[0][:200])
    return 1 if d["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
