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
    _rank_levels(tables)
    return tables


# the character level a rank needs where the trainers' data has 0: gathering's Expert 10 and Artisan 25, a craft's 20 and 35
# (as Professions.lua's RANKS and GATHERING; 2026-12-23, the advice review: Artisan Tailoring and Herbalism at any level)
GATHERING_LINES = (182, 186, 393)
RANK_LEVELS = {True: {225: 10, 300: 25}, False: {225: 20, 300: 35}}


def _rank_levels(tables: dict) -> None:
    for line, rows in _rows(tables.get("TrainerRanks") or {}):
        least = RANK_LEVELS[int(line) in GATHERING_LINES]
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, list) and len(r) > 3 and not r[3]:
                r[3] = least.get(r[0], 0)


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


# Recipes Blizzard changed by hotfix (worldofwarcraft.blizzard.com/en-us/news/24315281, 11 December 2026): a hotfix isn't in
# the game files the tables are made from (1.60.1.71427, 15 December, still has the old counts). {spell: {item: (the count
# in the files, the count now)}}, and the vials swapped. Only a count still the old one is changed, so newer tables with it
# in, or changed again, are left alone
_IMBUED, _CRYSTAL = 18256, 8925
HOTFIX_SWAP = {1250787, 1250786, 1251747, 1251740, 1251734}   # (these take a Crystal Vial now, an Imbued Vial before)
HOTFIX_COUNTS = {
    17635: {8846: (30, 20), 13423: (10, 6)},      # Flask of the Titans: Gromsblood, Stonescale Oil
    17636: {13463: (30, 20), 13467: (10, 6)},     # Flask of Distilled Wisdom: Dreamfoil, Icecap
    17637: {13463: (30, 20), 13465: (10, 6)},     # Flask of Supreme Power: Dreamfoil, Mountain Silversage
    17638: {13467: (30, 20), 13465: (10, 6)},     # Flask of Chromatic Resistance: Icecap, Mountain Silversage
    1250790: {8839: (3, 2), 8836: (2, 1)},        # Greater Mageblood Elixir: Blindweed, Arthas' Tears
    1250778: {8838: (4, 2)},                      # Elixir of the Phalanx: Sungrass
    1250799: {8846: (3, 2)},                      # Elixir of Ferocity: Gromsblood
    1250777: {8846: (2, 1)},                      # Elixir of Cunning: Gromsblood
    1250800: {8846: (3, 2)},                      # Elixir of the Grizzly: Gromsblood
    1250797: {13463: (3, 2)},                     # Elixir of the Whale: Dreamfoil
    1250787: {13463: (4, 3)},                     # Elixir of Sages: Dreamfoil
    1250786: {13463: (4, 3)},                     # Elixir of the Owl: Dreamfoil
    11476: {8845: (3, 2)},                        # Elixir of Shadow Power: Ghost Mushroom
    17573: {13463: (3, 2)},                       # Greater Arcane Elixir: Dreamfoil
    1250792: {13464: (4, 3), 8838: (2, 1)},       # Elixir of Nature Power: Golden Sansam, Sungrass
    1250785: {13463: (2, 1)},                     # Elixir of Wicked Regeneration: Dreamfoil
    1250796: {8836: (3, 2)},                      # Elixir of Greater Spirit: Arthas' Tears
    1250782: {8836: (3, 2)},                      # Greater Cleric's Elixir: Arthas' Tears
    1250784: {8838: (4, 3)},                      # Elixir of Greater Fortitude: Sungrass
    1244421: {8846: (2, 1)},                      # Distilled Firewater: Gromsblood
    17580: {13463: (3, 2), 13467: (2, 1)},        # Major Mana Potion: Dreamfoil, Icecap
    17553: {8838: (2, 1), 8839: (2, 1)},          # Superior Mana Potion: Sungrass, Blindweed
    17552: {8846: (3, 2)},                        # Mighty Rage Potion: Gromsblood
    1251747: {13463: (3, 2)},                     # Major Mender's Potion: Dreamfoil
    1251740: {13466: (3, 2)},                     # Major Frenzy Potion: Plaguebloom
}


def hotfixed(spell: int, reagents: list) -> list:
    """a recipe's [(item, count)] as Blizzard's hotfixes left it (HOTFIX_COUNTS, HOTFIX_SWAP)"""
    change = HOTFIX_COUNTS.get(spell) or {}
    out = []
    for item, n in reagents:
        old, new = change.get(item, (None, None))
        if spell in HOTFIX_SWAP and item == _IMBUED:
            item = _CRYSTAL
        out.append((item, new if n == old else n))
    return out


# the crafts on one cooldown: making one puts off the others (Forever's own tables, cooldown group 310: tools/cooldowns.py,
# 2026-12-24). Iron to Gold and Mithril to Truesilver have an hour each of their own
TRANSMUTES = frozenset({17187, 17559, 17560, 17561, 17562, 17563, 17564, 17565, 17566, 25146, 1317279})


def recipes(tables: dict) -> dict[int, dict]:
    """spell -> {skill_line, profession, reagents: [(item, qty)], output: (item, qty) | None, cooldown: seconds}"""
    out = {}
    for spell, r in _rows(tables.get("RecipeData", {})):
        if not isinstance(r, dict):
            continue
        reag = [(int(x["itemID"]), x.get("quantity", 1)) for x in (r.get("reagents") or []) if isinstance(x, dict)]
        reag = hotfixed(int(spell), reag)
        o = r.get("output")
        out[int(spell)] = {"skill_line": r.get("skillLine"), "profession": SKILL_LINES.get(r.get("skillLine")),
                           "reagents": reag,
                           "output": (int(o["itemID"]), o.get("quantity", 1)) if isinstance(o, dict) else None,
                           "cooldown": int(r.get("cooldown") or 0)}
    return out
