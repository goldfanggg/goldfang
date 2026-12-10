"""The Hoard's book (2026-12-10, docs/fun-design.md: "a book of things worth finding", the owner chose all four bigger
fun ideas): the world-drop treasures and the recipes found in the wild, from the Classic loot tables (wowgold.classicdb's
dump, cmangos classic-db, GPL-3.0), written to addon/Goldfang/HoardData.lua.

    python tools/make_hoard.py           # writes addon/Goldfang/HoardData.lua
    python tools/make_hoard.py --check   # prints the sets' sizes, writes nothing

What's in it:
  * Treasures by level (10-19 ... 50-60): blue and purple weapons and armor that bind when equipped and drop from at
    least WORLD_MOBS different creatures (the game's world-drop pools), by the level they need.
  * Recipes in the wild, one set a profession: recipe items mobs drop.
Each item: its name, how rarely it drops (the middle chance across the creatures that drop it, "1 in N" kills), and
its level. It's Classic's data, not Forever's: Forever kept the item ids but may have changed a drop, so the book says
the odds are Classic's. Good with no shared data (memory: good-without-user-data); shared finds can refine it later.
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from wowgold import classicdb as C  # noqa: E402

OUT = ROOT / "addon" / "Goldfang" / "HoardData.lua"
WORLD_MOBS = 20          # different creatures an item drops from, to be a world drop
MIN_LEVEL = 10           # treasures from this level (below it the pools hold little worth collecting)
BANDS = ((10, 19), (20, 29), (30, 39), (40, 49), (50, 60))
PROFESSIONS = {1: "Leatherworking", 2: "Tailoring", 3: "Engineering", 4: "Blacksmithing", 5: "Cooking", 6: "Alchemy",
               7: "First Aid", 8: "Enchanting", 9: "Fishing"}
SMALL = (5, 7, 9)        # Cooking, First Aid, Fishing: few recipes drop, one set for the three
TABLES = {"item_template", "creature_template", "creature_loot_template", "reference_loot_template"}


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def build(path: Path | None = None) -> dict:
    """{"sets": [{"id", "title", "items": [[item, name, one_in, level]]}]} from the dump"""
    path = path or C.dump_path()
    if not path:
        raise SystemExit("no Classic dump in data/cmangos")
    data, cols = C._read(path, TABLES)

    def table(name, *fields):
        ix = [cols[name].index(f) for f in fields]
        return [[r[i] for i in ix] for r in data[name] if len(r) == len(cols[name])]

    items = {}
    for entry, name, quality, cls, sub, bonding, ilvl, req in table(
            "item_template", "entry", "name", "Quality", "class", "subclass", "bonding", "ItemLevel", "RequiredLevel"):
        items[int(entry)] = {"name": name, "q": int(_num(quality)), "class": int(_num(cls)), "sub": int(_num(sub)),
                             "bonding": int(_num(bonding)), "ilvl": int(_num(ilvl)), "req": int(_num(req))}

    def loot(name):
        out = {}
        for entry, item, chance, gid, minc, maxc in table(name, "entry", "item", "ChanceOrQuestChance", "groupid",
                                                          "mincountOrRef", "maxcount"):
            out.setdefault(int(entry), []).append((int(item), _num(chance), int(_num(gid)), int(_num(minc)), int(_num(maxc))))
        return out

    creature_loot, refs = loot("creature_loot_template"), loot("reference_loot_template")
    per = {}   # item -> [per-kill chance, one a creature]
    for _entry, lootid, lo, hi in table("creature_template", "Entry", "LootId", "MinLevel", "MaxLevel"):
        lid = int(_num(lootid))
        if not lid or lid not in creature_loot:
            continue
        for item, q in C._expected(lid, creature_loot, refs).items():
            if q > 0:
                per.setdefault(item, []).append(q)

    def one_in(item):
        return max(1, round(1 / statistics.median(per[item])))

    sets = []
    for lo, hi in BANDS:
        got = [i for i, v in items.items()
               if i in per and len(per[i]) >= WORLD_MOBS and v["q"] in (3, 4) and v["bonding"] == 2 and v["class"] in (2, 4)
               and lo <= max(v["req"], MIN_LEVEL) <= hi]
        got.sort(key=lambda i: (items[i]["req"], items[i]["name"]))
        sets.append({"id": f"world{lo}", "title": f"Treasures of level {lo} to {hi}",
                     "items": [[i, items[i]["name"], one_in(i), items[i]["req"]] for i in got]})
    # (recipes by profession; the few for Cooking, First Aid and Fishing as one set. A recipe's level: its item level,
    # roughly the skill it's found at, since recipes need no character level)
    groups = [((k,), f"{p} recipes in the wild") for k, p in PROFESSIONS.items() if k not in SMALL] +         [(SMALL, "Cooking, First Aid and Fishing recipes in the wild")]
    for subs, title in groups:
        got = [i for i, v in items.items() if i in per and v["class"] == 9 and v["sub"] in subs and v["q"] >= 1]
        got.sort(key=lambda i: (items[i]["ilvl"], items[i]["name"]))
        if got:
            sets.append({"id": "recipes" + "-".join(map(str, subs)), "title": title,
                         "items": [[i, items[i]["name"], one_in(i), 0] for i in got]})
    return {"sets": sets}


def lua(book: dict) -> str:
    def s(x):
        return '"' + str(x).replace("\\", "\\\\").replace('"', '\\"') + '"'
    out = ["-- The Hoard's book: generated by tools/make_hoard.py from the Classic loot tables (cmangos classic-db, GPL-3.0).",
           "-- Don't edit: run the tool. Each set's items packed in one string, \"id^one in N kills (Classic's odds)^level",
           "-- needed^name\" joined by ~; Hoard.lua unpacks a set's into st.items the first time they're used (the fresh",
           "-- install's memory: 799 small tables at load were ~100 KB, tests/test_dryrun.py FRESH_KB).",
           "local _, ns = ...", "ns.HOARD = {"]
    for st in book["sets"]:
        for i, name, n, lv in st["items"]:
            assert "^" not in name and "~" not in name, name
        packed = "~".join(f"{i}^{n}^{lv}^{name}" for i, name, n, lv in st["items"])
        out.append(f"\t{{ id = {s(st['id'])}, title = {s(st['title'])}, packed = {s(packed)} }},")
    out.append("}")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    book = build()
    for st in book["sets"]:
        print(f"{st['title']}: {len(st['items'])}")
    if "--check" not in argv:
        OUT.write_text(lua(book), encoding="utf-8", newline="\n")
        print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
