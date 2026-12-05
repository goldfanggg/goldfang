"""Read-only loader for SkillUpForever's generated data tables (GPL-3.0 addon, read locally).

Data/Recipes.lua    RecipeData[spell] = {skillLine, reagents{{itemID, quantity}}, output{itemID, quantity}}
                    RecipeScrolls, RankBooks, ItemSellPrices, RecipeNames, ProfessionSkillLines, ...
Data/Thresholds.lua Thresholds[skillLine?][spell] = {orange, yellow, green, grey}
Data/Trainer.lua    TrainerFees[spell] = {fee, required skill}; TrainerRanks[skillLine] = {{cap, fee, req skill, level}}
Data/Sources.lua    GatheredBy, NodeSkills, ...
Data/Vendor.lua     VendorPrices
Source: wago.tools DB2 for the Forever beta build 1.60.1.70862 (see each file's header).
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from .luasv import parse_value

_NS_RE = re.compile(r"^ns\.(\w+)\s*=\s*", re.M)

SKILL_LINES = {129: "First Aid", 164: "Blacksmithing", 165: "Leatherworking", 171: "Alchemy", 182: "Herbalism",
               185: "Cooking", 186: "Mining", 197: "Tailoring", 202: "Engineering", 333: "Enchanting",
               356: "Fishing", 393: "Skinning"}
RANK_NAMES = {75: "Apprentice", 150: "Journeyman", 225: "Expert", 300: "Artisan"}


def _table_end(text: str, start: int) -> int:
    """Index just past the '}' matching the '{' at text[start], skipping strings and comments."""
    depth, i, n = 0, start, len(text)
    while i < n:
        c = text[i]
        if c == "-" and text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unterminated table")


def load_tables(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    out = {}
    for m in _NS_RE.finditer(text):
        start = m.end()
        if text[start] != "{":
            continue
        out[m.group(1)] = parse_value(text[start:_table_end(text, start)])
    return out


@lru_cache(maxsize=4)
def load(addons_dir: str) -> dict[str, object]:
    data_dir = Path(addons_dir) / "SkillUpForever" / "Data"
    tables: dict[str, object] = {}
    for f in sorted(data_dir.glob("*.lua")):
        tables.update(load_tables(f))
    return tables


def _rows(t):
    if isinstance(t, dict):
        return t.items()
    if isinstance(t, list):
        return enumerate(t, 1)
    return ()


def recipes(tables: dict) -> dict[int, dict]:
    """spell -> {skill_line, profession, reagents: [(item, qty)], output: (item, qty) | None}"""
    out = {}
    for spell, r in _rows(tables.get("RecipeData", {})):
        if not isinstance(r, dict):
            continue
        reag = [(int(x["itemID"]), x.get("quantity", 1)) for x in (r.get("reagents") or []) if isinstance(x, dict)]
        o = r.get("output")
        out[int(spell)] = {"skill_line": r.get("skillLine"), "profession": SKILL_LINES.get(r.get("skillLine")),
                           "reagents": reag,
                           "output": (int(o["itemID"]), o.get("quantity", 1)) if isinstance(o, dict) else None}
    return out
