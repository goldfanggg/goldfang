"""Copy the recipe data tables the companion reads (recipes, skill thresholds, trainer ranks and fees, vendor prices,
gathering locks) from an installed SkillUpForever into data/skillup, gzipped, with its licence and a note of the
version copied. The companion uses this copy when a player doesn't have that addon installed (wowgold.skillup.load):
before 2026-12-20 the profession climb, the skill-up panel and vendor prices were empty for them.

SkillUpForever is GPL-3.0-or-later, as Goldfang is (GPLv3); its tables are generated from the game's own data
(wago.tools DB2) and CMaNGOS classic-db (GPLv3). CREDITS.md credits it.

    python tools/update_skillup_data.py [--addons "<_forever_>/Interface/AddOns"]
"""
from __future__ import annotations

import argparse
import gzip
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "skillup"
TABLES = ("Recipes", "Thresholds", "Trainer", "Vendor", "Sources", "Tools")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--addons", help="the client's Interface/AddOns folder (default: found)")
    a = ap.parse_args(argv)
    if a.addons:
        addons = Path(a.addons)
    else:
        sys.path.insert(0, str(ROOT))
        from wowgold.paths import find_forever_client
        addons = find_forever_client() / "Interface" / "AddOns"
    src = addons / "SkillUpForever"
    toc = src / "SkillUpForever.toc"
    if not toc.is_file():
        print(f"no SkillUpForever in {addons}")
        return 1
    m = re.search(r"^## Version:\s*(\S+)", toc.read_text(encoding="utf-8", errors="replace"), re.M)
    version = m.group(1) if m else "unknown"
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.lua.gz"):
        old.unlink()
    for t in TABLES:
        f = src / "Data" / f"{t}.lua"
        if not f.is_file():
            print(f"missing {f}")
            return 1
        (OUT / f"{t}.lua.gz").write_bytes(gzip.compress(f.read_bytes(), compresslevel=9, mtime=0))
    shutil.copyfile(src / "LICENSE", OUT / "LICENSE")
    (OUT / "SOURCE.md").write_text(
        f"# Recipe data\n\nThe recipe data tables CREDITS.md names, version {version}, gzipped, GPL-3.0-or-later "
        "(LICENSE here). They are generated from WoW: Forever's own game data (wago.tools DB2) and CMaNGOS classic-db "
        "(GPLv3); each file's header names its sources and build.\n\n"
        "The companion reads a player's installed copy first and this one only when there is none.\n",
        encoding="utf-8", newline="\n")
    print(f"copied SkillUpForever {version}: {', '.join(TABLES)} -> {OUT.relative_to(ROOT)}")
    sys.path.insert(0, str(ROOT))
    from tools import craft_data, trainer_lists
    # (who teaches each recipe, and the recipes the addon plans a climb from on its own)
    return trainer_lists.main() or craft_data.main(["--addons", str(addons)])


if __name__ == "__main__":
    sys.exit(main())
