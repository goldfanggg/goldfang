"""Build the Forever "overlay" item lists and export them for TSM.

Outputs (exports/):
  overlay_groups.md            human summary: groups, counts, item names, caveats
  tsm_overlay_import.txt       ONE TSM group-import string (group:Path,i:1,i:2,group:...)
  tsm_shopping_searches.txt    one TSM shopping search per group ("i:1;i:2;...") - moves nothing

TSM allows an item in only one group per profile. Importing the group string asks
"Move N already grouped items?": Yes pulls them out of their current groups (and those groups'
operations); No leaves your groups untouched and the overlay only gets ungrouped items.
The shopping searches avoid that trade-off entirely.
"""
from __future__ import annotations

import argparse
import collections
import sqlite3
from pathlib import Path

from . import skillup
from .db import connect
from .luasv import load_savedvariables
from .paths import discover, project_root

ROOT = "Forever Overlay"
TIERS = [(75, "1 Apprentice (1-75)"), (150, "2 Journeyman (75-150)"), (225, "3 Expert (150-225)"), (10**9, "4 Artisan (225-300)")]
CRAFTING = {164: "Blacksmithing", 165: "Leatherworking", 197: "Tailoring", 171: "Alchemy", 202: "Engineering",
            333: "Enchanting", 185: "Cooking", 129: "First Aid", 186: "Mining"}
GATHERING = {186: "Mining", 393: "Skinning", 182: "Herbalism", 356: "Fishing"}
RAID_SUBCLASSES = {"Potions", "Elixirs", "Flasks", "Food & Drink", "Scrolls", "Other", "Permanent", "Item Enhancement"}
RAID_MIN_LEVEL = 45


def learned_by_character(datastore: Path, crafts: Path) -> dict[str, dict]:
    """{character: {profession_name: {"rank": cur, "max": max, "spells": set(learned recipe spells)}}}
    DataStore_Crafts packs each recipe as (spell << 7) | flags; flag bit 2 = learned."""
    ids = (load_savedvariables(datastore).get("DataStore_CharacterIDs") or {}).get("Set") or {}
    chars = load_savedvariables(crafts).get("DataStore_Crafts_Characters") or []
    out = {}
    for key, idx in ids.items():
        c = chars[idx - 1] if isinstance(chars, list) and idx <= len(chars) else (chars.get(idx) if isinstance(chars, dict) else None)
        if not isinstance(c, dict):
            continue
        profs = c.get("Professions") or []
        ranks = c.get("Ranks") or []
        per = {}
        for j, p in enumerate(profs if isinstance(profs, list) else [profs[k] for k in sorted(profs)]):
            if not isinstance(p, dict):
                continue
            r = ranks[j] if isinstance(ranks, list) and j < len(ranks) else (ranks.get(j + 1) if isinstance(ranks, dict) else None)
            spells = set()
            for vals in (p.get("Crafts") or {}).values():
                for v in (vals if isinstance(vals, list) else vals.values()):
                    if isinstance(v, int) and (v >> 2) & 1:
                        spells.add(v >> 7)
            per[p.get("Name")] = {"rank": (r & 0xFFFF) if r else None, "max": (r >> 16) if r else None, "spells": spells}
        out[key.split(".", 2)[-1]] = per
    return out


FALLBACK_COPIES = 30   # earlier DataStore_Crafts.lua copies to look back through for a missing rank


def characters(con: sqlite3.Connection) -> dict[str, dict]:
    """each character's professions {name: {rank, max, spells}}: DataStore's (from_datastore), with Goldfang's own record
    (GoldfangDB.profs, ingest.own_characters) for whoever or whatever isn't in it, and the higher rank of the two. The
    recipes known come from addon.with_known"""
    chars = from_datastore(con)
    try:
        rows = con.execute("SELECT character, profession, rank, max FROM addon_professions").fetchall()
    except sqlite3.OperationalError:   # (a database from before the table, opened read-only)
        rows = []
    for c, prof, rank, cap in rows:
        have = chars.setdefault(c, {}).setdefault(prof, {"rank": None, "max": None, "spells": set()})
        if have.get("rank") is None or rank > have["rank"]:
            have["rank"], have["max"] = rank, max(cap, have.get("max") or 0)
    return chars


def from_datastore(con: sqlite3.Connection) -> dict[str, dict]:
    """learned_by_character from the newest DataStore copies, with any profession whose rank is missing there taken
    from the most recent earlier copy that has it. DataStore sometimes saves a profession without its rank (seen
    2026-11-13: Tarn Ember's Mining came through as None, and the route lost Iron and Mithril)."""
    rows = [Path(r[0]) for r in con.execute(
        "SELECT copy_path FROM source_files WHERE name='DataStore_Crafts.lua' ORDER BY run_id DESC LIMIT ?", (FALLBACK_COPIES,))]
    ds = con.execute("SELECT copy_path FROM source_files WHERE name='DataStore.lua' ORDER BY run_id DESC LIMIT 1").fetchone()
    rows = [r for r in rows if r.exists()]
    if not ds or not Path(ds[0]).exists() or not rows:
        return {}
    ds = Path(ds[0])
    chars = learned_by_character(ds, rows[0])
    missing = [(c, prof) for c, per in chars.items() for prof, v in per.items() if v.get("rank") is None]
    for older in rows[1:]:
        if not missing:
            break
        try:
            prev = learned_by_character(ds, older)
        except Exception:  # noqa: BLE001  (an unreadable old copy is skipped)
            continue
        still = []
        for c, prof in missing:
            v = (prev.get(c) or {}).get(prof)
            if v and v.get("rank") is not None:
                chars[c][prof] = {**v, "spells": chars[c][prof]["spells"] or v["spells"]}
            else:
                still.append((c, prof))
        missing = still
    return chars


def tier_name(yellow: int) -> str:
    for cap, name in TIERS:
        if yellow < cap:
            return name
    return TIERS[-1][1]


def build(con: sqlite3.Connection, addons: Path, datastore: Path, crafts: Path) -> tuple[dict, dict, dict]:
    T = skillup.load(str(addons))
    recipes = skillup.recipes(T)
    thresholds = T.get("Thresholds", {})
    gathered_by = {int(k): v for k, v in (T.get("GatheredBy") or {}).items()}
    vendor = {int(k) for k in (T.get("VendorPrices") or {})}
    chars = learned_by_character(datastore, crafts)
    meta = {r[0]: r[1:] for r in con.execute(
        "SELECT item_id, name, item_class, item_subclass, level, required_level FROM items WHERE status=200")}
    on_ah = {r[0] for r in con.execute(
        "SELECT DISTINCT item_id FROM ah_item_stats WHERE snapshot_id IN (SELECT MAX(snapshot_id) FROM ah_snapshots GROUP BY kind)")}

    groups: dict[str, set[int]] = collections.defaultdict(set)
    my_profs = {name for per in chars.values() for name in per}

    # 1. My gathered mats
    for item, line in gathered_by.items():
        prof = GATHERING.get(line)
        if prof and prof in my_profs:
            groups[f"1 My Gathered Mats`{prof}"].add(item)

    # 2. My crafts (outputs of recipes any of my characters has learned)
    for char, per in chars.items():
        for prof, info in per.items():
            for spell in info["spells"]:
                r = recipes.get(spell)
                if r and r["output"]:
                    groups[f"2 My Crafts`{prof}"].add(r["output"][0])

    # 3. Raid consumables (Dec 9 raids): level >= 45 consumables that are crafted or traded
    crafted_outputs = {r["output"][0] for r in recipes.values() if r["output"]}
    for iid, (name, cls, sub, lvl, req) in meta.items():
        if cls == "Consumable" and sub in RAID_SUBCLASSES and max(lvl or 0, req or 0) >= RAID_MIN_LEVEL \
                and (iid in crafted_outputs or iid in on_ah):
            groups[f"3 Raid Consumables`{sub}"].add(iid)

    # 4. Leveling mats by profession and rank tier (reagents, minus vendor-sold ones)
    for spell, r in recipes.items():
        prof = CRAFTING.get(r["skill_line"])
        th = thresholds.get(spell)
        if not prof or not th:
            continue
        yellow = th[1] if isinstance(th, list) else th.get(2)
        for item, _qty in r["reagents"]:
            if item not in vendor:
                groups[f"4 Leveling Mats`{prof}`{tier_name(yellow)}"].add(item)
    return groups, chars, {"meta": meta, "on_ah": on_ah, "recipes": recipes}


PRIORITY = ["2 My Crafts", "1 My Gathered Mats", "3 Raid Consumables", "4 Leveling Mats"]


def assign_unique(groups: dict[str, set[int]]) -> dict[str, list[int]]:
    """TSM needs each item in exactly one group: earlier PRIORITY wins, then lowest tier/alpha."""
    owner: dict[int, str] = {}
    for top in PRIORITY:
        for g in sorted(k for k in groups if k.startswith(top)):
            for i in sorted(groups[g]):
                owner.setdefault(i, g)
    out = collections.defaultdict(list)
    for i, g in owner.items():
        out[g].append(i)
    return {g: sorted(v) for g, v in sorted(out.items())}


def tsm_import_string(unique: dict[str, list[int]]) -> str:
    parts = []
    for g, items in unique.items():
        parts.append("group:" + f"{ROOT}`{g}".replace(",", "``"))
        parts.extend(f"i:{i}" for i in items)
    return ",".join(parts)


def write_exports(out_dir: Path, groups, unique, chars, ctx) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "tsm_overlay_import.txt").write_text(tsm_import_string(unique) + "\n", encoding="utf-8")
    with open(out_dir / "tsm_shopping_searches.txt", "w", encoding="utf-8") as fh:
        for g, items in sorted(groups.items()):
            fh.write(f"# {ROOT} > {g.replace('`', ' > ')} ({len(items)} items)\n{';'.join(f'i:{i}' for i in sorted(items))}\n\n")
    meta, on_ah = ctx["meta"], ctx["on_ah"]
    lines = [f"# {ROOT}: item lists", "",
             "Generated by `python -m wowgold.groups`. Sources: SkillUpForever data (recipes, gathered-by, thresholds),",
             "DataStore_Crafts (recipes your characters learned), Battle.net item metadata, house-114 listings.", "",
             "## Your characters' professions", ""]
    for char, per in chars.items():
        if per:
            lines.append(f"* **{char}**: " + ", ".join(f"{p} {i['rank']}/{i['max']} ({len(i['spells'])} recipes)" for p, i in per.items()))
    lines += ["", "## Groups", "", "| Group | Items | On AH now | In TSM import (unique) |", "|---|---|---|---|"]
    for g in sorted(groups):
        lines.append(f"| {g.replace('`', ' › ')} | {len(groups[g])} | {len(groups[g] & on_ah)} | {len(unique.get(g, []))} |")
    lines += ["", "## How to use", "",
              "* **Shopping searches (recommended, changes nothing):** TSM → Shopping → paste a line from",
              "  `tsm_shopping_searches.txt` into the search box → save it as a favourite.",
              "* **Groups:** TSM → Groups → Import → paste `tsm_overlay_import.txt`. TSM will ask",
              "  *\"Move N already grouped items?\"*: **Yes** pulls those items out of their current groups, along with",
              "  those groups' posting operations, unless you assign operations to the overlay groups. **No** keeps your",
              "  groups intact, and the overlay only receives items not already in a group.",
              "* In the group import, each item appears once (priority: My Crafts > Gathered > Raid > Leveling);",
              "  the shopping searches list every relevant item per group.",
              "* Tiers come from each recipe's yellow skill threshold (<75 Apprentice, <150 Journeyman, <225 Expert, else Artisan).",
              "* Raid consumables need item metadata, so items Blizzard's static API returns 404 for are missing.", ""]
    for g in sorted(groups):
        names = [meta.get(i, (f'i:{i}',))[0] or f"i:{i}" for i in sorted(groups[g])]
        lines.append(f"<details><summary>{g.replace('`', ' › ')} ({len(names)})</summary>\n\n{', '.join(names)}\n\n</details>\n")
    (out_dir / "overlay_groups.md").write_text("\n".join(lines), encoding="utf-8")


def latest_copy(con, name: str) -> Path | None:
    r = con.execute("SELECT copy_path FROM source_files WHERE name=? ORDER BY run_id DESC LIMIT 1", (name,)).fetchone()
    return Path(r[0]) if r and Path(r[0]).exists() else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Export Forever overlay item lists for TSM")
    ap.add_argument("--out", type=Path, default=project_root() / "exports")
    a = ap.parse_args(argv)
    from .pipeline import load_config
    cfg = load_config(project_root())
    con = connect(project_root() / cfg["db_path"])
    paths = discover(cfg["install_dir"], cfg["account"])
    ds, crafts = latest_copy(con, "DataStore.lua"), latest_copy(con, "DataStore_Crafts.lua")
    if not ds or not crafts:
        raise SystemExit("No copied DataStore.lua / DataStore_Crafts.lua yet. Run `python -m wowgold.pipeline` first.")
    groups, chars, ctx = build(con, paths.addons, ds, crafts)
    unique = assign_unique(groups)
    write_exports(a.out, groups, unique, chars, ctx)
    for g in sorted(groups):
        print(f"{len(groups[g]):5d}  {g.replace('`', ' > ')}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
