"""Write addon/Goldfang/TrainerData.lua: which trainers teach each profession recipe, by the recipe data tables CREDITS.md
names (data/skillup's Trainer table: each recipe's own list of trainers, so an Expert's recipe is never put down to a
Journeyman). Trainers.lua reads it to name the one to learn a recipe from.

    python tools/trainer_lists.py            (tools/update_skillup_data.py runs it too)

Rogues' poisons and recipes of no crafting profession are left out.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "addon" / "Goldfang" / "TrainerData.lua"


def lists(tables_: dict) -> dict[int, tuple[list[int], list[int]]]:
    """set number -> (trainers' NPC ids, recipe spells)"""
    from wowgold import skillup as SK
    recipes = SK.recipes(tables_)
    who = {int(k): sorted(int(n) for n in v) for k, v in SK._rows(tables_["TrainerSets"])}
    out: dict[int, tuple[list[int], list[int]]] = {}
    for spell, k in SK._rows(tables_["RecipeTrainerSets"]):
        r = recipes.get(int(spell))
        if r and r["skill_line"] in SK.SKILL_LINES and who.get(int(k)):
            out.setdefault(int(k), (who[int(k)], []))[1].append(int(spell))
    return {k: (n, sorted(s)) for k, (n, s) in sorted(out.items())}


def render(tables_: dict) -> str:
    rows = [f"{k}={','.join(map(str, n))}:{','.join(map(str, sp))};" for k, (n, sp) in lists(tables_).items()]
    return ("-- Which trainers teach each profession recipe: \"<set>=<trainer ids>:<recipe spells>;\", one a line, read by\n"
            "-- Trainers.lua. Generated: tools/trainer_lists.py. Don't edit.\n"
            "local _, ns = ...\nns.trainerData = [[\n" + "\n".join(rows) + "\n]]\n")


def tables() -> dict:
    """the repository's own copy, whatever's installed here"""
    from wowgold import skillup as SK
    out: dict = {}
    for f in sorted((ROOT / "data" / "skillup").glob("*.lua.gz")):
        out.update(SK.load_tables(f))
    return out


def main() -> int:
    OUT.write_text(render(tables()), encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
