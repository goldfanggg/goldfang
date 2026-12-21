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
    if path.suffix == ".gz":   # (the companion's own copy, data/skillup: bundled())
        import gzip
        text = gzip.decompress(path.read_bytes()).decode("utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    out = {}
    for m in _NS_RE.finditer(text):
        start = m.end()
        if text[start] != "{":
            continue
        out[m.group(1)] = parse_value(text[start:_table_end(text, start)])
    return out


# the companion's own copy of the tables (data/skillup, tools/update_skillup_data.py), read when the player hasn't
# installed SkillUpForever (2026-12-20: until then the profession climb, the skill-up panel, vendor prices and every
# profession's cost to level were empty for them, nearly every player). False: never (the tests' made-up folders)
USE_BUNDLED = True


def bundled() -> Path:
    from .paths import resource_root
    return resource_root() / "data" / "skillup"


@lru_cache(maxsize=4)
def load(addons_dir: str) -> dict[str, object]:
    """the tables from the player's installed SkillUpForever (Data/*.lua); without one, the companion's copy"""
    data_dir = Path(addons_dir) / "SkillUpForever" / "Data"
    files = sorted(data_dir.glob("*.lua"))
    if not files and USE_BUNDLED:
        files = sorted(bundled().glob("*.lua.gz"))
    tables: dict[str, object] = {}
    for f in files:
        tables.update(load_tables(f))
    _orange_from_trainer(tables)
    return tables


def _orange_from_trainer(tables: dict) -> None:
    """A recipe's thresholds start at 1 where the data has no orange start (723 of them, 418 trained at a higher
    skill): orange then starts where the trainer teaches it, as the game's bar shows (2026-12-14, the owner at
    Blacksmithing 84: Coarse Grinding Stone "it's never orange, I think your reference is wrong"; 1/50/70/90, taught at
    50: yellow from the start). The plan never crafted one below its trainer's skill, so only the colors said change"""
    th, fees = tables.get("Thresholds") or {}, tables.get("TrainerFees") or {}
    for k, v in list(_rows(th)):
        if not (isinstance(v, list) and len(v) == 4 and v[0] == 1):
            continue
        f = fees.get(k) if isinstance(fees, dict) else None
        if f is None and isinstance(fees, dict):
            f = fees.get(str(k)) if not isinstance(k, str) else fees.get(int(k)) if k.isdigit() else None
        if isinstance(f, list) and len(f) > 1 and isinstance(f[1], (int, float)) and f[1] > 1:
            th[k] = [min(int(f[1]), v[1]), v[1], v[2], v[3]]


def _rows(t):
    if isinstance(t, dict):
        return t.items()
    if isinstance(t, list):
        return enumerate(t, 1)
    return ()


def recipes(tables: dict) -> dict[int, dict]:
    """spell -> {skill_line, profession, reagents: [(item, qty)], output: (item, qty) | None, cooldown: seconds}"""
    out = {}
    for spell, r in _rows(tables.get("RecipeData", {})):
        if not isinstance(r, dict):
            continue
        reag = [(int(x["itemID"]), x.get("quantity", 1)) for x in (r.get("reagents") or []) if isinstance(x, dict)]
        o = r.get("output")
        out[int(spell)] = {"skill_line": r.get("skillLine"), "profession": SKILL_LINES.get(r.get("skillLine")),
                           "reagents": reag,
                           "output": (int(o["itemID"]), o.get("quantity", 1)) if isinstance(o, dict) else None,
                           "cooldown": int(r.get("cooldown") or 0)}
    return out
