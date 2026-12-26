"""What an item is (its name, kind, level, vendor prices) for a player without Blizzard API keys of their own, nearly
every player. 2026-12-22, a whole update on a copy with only Goldfang installed: the items table is filled from Blizzard's
API, so theirs was empty. The raid list had nothing in it, drinks and tools a vendor sells were judged like any other
sale, and advice in a sentence read "Worth learning: item 25054" (the game names an item the addon asks it for by
number, not one inside a text).

Two sources that ship with the companion:
  * the Classic world database (classicdb's classic_item_facts): 3,686 of the 4,792 items listed on Forever, the name as
    Blizzard has it for 98% of them. Its kinds are 1.12's, put into Forever's here
  * the recipe tables (wowgold.skillup), made from Forever's own files: what each craft makes, its kind and level, and
    the recipe items, named as the game names them ("Pattern: Woolen Bag")
Blizzard's own rows always win: nothing is filled in once there are any, and these carry fetched_at 0, so a player who
adds keys has every one of them asked for."""
from __future__ import annotations

import re
import zlib

VERSION = 1
QUALITY = ("POOR", "COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "ARTIFACT")
# Forever's item kinds (Blizzard's item_class and item_subclass, as its API names them)
CLASSES = {0: "Consumable", 1: "Container", 2: "Weapon", 3: "Gem", 4: "Armor", 5: "Reagent", 6: "Projectile", 7: "Trade Goods",
           9: "Recipe", 11: "Quiver", 12: "Quest", 13: "Key", 15: "Miscellaneous"}
KINDS = {
    0: {0: "Explosives", 1: "Potions", 2: "Elixirs", 3: "Flasks", 4: "Scrolls", 5: "Food & Drink", 6: "Permanent", 7: "Bandages",
        8: "Other", 14: "Device"},
    1: {0: "Bag", 1: "Soul Bag", 2: "Herb Bag", 3: "Enchanting Bag", 11: "Reagent Bag"},
    2: {0: "Axe", 1: "Axe", 2: "Bow", 3: "Gun", 4: "Mace", 5: "Mace", 6: "Polearm", 7: "Sword", 8: "Sword", 10: "Staff",
        13: "Fist Weapon", 14: "Miscellaneous", 15: "Dagger", 16: "Thrown", 18: "Crossbow", 19: "Wand", 20: "Fishing Pole"},
    4: {0: "Miscellaneous", 1: "Cloth", 2: "Leather", 3: "Mail", 4: "Plate", 5: "Cosmetic", 6: "Shield", 7: "Libram", 8: "Idol",
        9: "Totem"},
    5: {0: "Reagent"},
    6: {2: "Arrow", 3: "Bullet"},
    7: {1: "Parts", 5: "Cloth", 6: "Leather", 7: "Metal & Stone", 8: "Cooking", 9: "Herb", 10: "Elemental", 11: "Other", 12: "Enchanting"},
    9: {0: "Book", 1: "Leatherworking", 2: "Tailoring", 3: "Engineering", 4: "Blacksmithing", 5: "Cooking", 6: "Alchemy", 7: "First Aid",
        8: "Enchanting", 9: "Fishing"},
    11: {2: "Quiver", 3: "Ammo Pouch"},
    12: {0: "Quest"}, 13: {0: "Key"},
    15: {0: "Junk", 1: "Reagent", 2: "Pet", 3: "Holiday", 4: "Other", 5: "Mount"},
}
# 1.12 put all of these under one kind; Forever sorts them, and so do their names
_TRADE = ((re.compile(r"\bBar$|\bOre$|\bStone$|Grinding Stone|^Thorium Widget"), 7),
          (re.compile(r"Cloth$|^Bolt of|^Mooncloth$|Silk$"), 5),
          (re.compile(r"Leather$|\bHide$|Scales?$|Leather Scraps$|Dragonscale"), 6),
          (re.compile(r"\bDust$|Essence$|\bShard$|\bRod$|Nexus Crystal"), 12),
          (re.compile(r"Meat|Flank|\bEggs?$|Spices?$|\bRibs?$|Haunch|\bLeg$|Raw |\bClam\b|Liver|Snout|Tenderloin|Shank|Flesh$"), 8))
_ELEMENTAL = re.compile(r"^(Elemental (Fire|Earth|Air|Water)|Essence of (Fire|Earth|Air|Water|Undeath)|Living Essence|Breath of Wind|"
                        r"Globe of Water|Heart of (Fire|the Wild)|Core of Earth|Ichor of Undeath)$")
_COATING = re.compile(r"(Sharpening Stone|Weightstone|\bOil)$")
SCROLL_WORD = {171: "Recipe", 185: "Recipe", 164: "Plans", 165: "Pattern", 197: "Pattern", 202: "Schematic", 333: "Formula", 129: "Manual"}
SCROLL_KIND = {171: 6, 185: 5, 164: 4, 165: 1, 197: 2, 202: 3, 333: 8, 129: 7}


def forever_kind(cls: int, sub: int, name: str, req: int = 0) -> tuple[int, int]:
    """(class, subclass) on Forever of an item 1.12 has as (cls, sub)"""
    if cls == 0:
        if sub in (2, 3):
            return 0, 2 if "Elixir" in name else 3 if name.startswith("Flask") else 1 if "Potion" in name else 5
        if name.startswith("Raw ") and "Truffle" not in name:
            return 7, 8   # (fish to cook, eaten raw in 1.12: as food it would never be listed above the vendor's price)
        return 0, {4: 4, 5: 7}.get(sub, 5)
    if cls == 5:
        return (7, 10) if _ELEMENTAL.match(name) else (15, 1)
    if cls == 7:
        if sub == 2:
            return 0, 0
        if sub == 3:
            return 0, 14
        if sub in (1, 9):
            return 7, sub
        if req and _COATING.search(name):
            return 0, 8
        return 7, next((k for rx, k in _TRADE if rx.search(name)), 11)
    return cls, sub


def _row(iid, name, quality, cls, sub, level, req, stack, buy, sell):
    return (iid, name, quality, CLASSES.get(cls), (KINDS.get(cls) or {}).get(sub), cls, sub, level, req, None,
            int(cls in (2, 4)), int((stack or 1) > 1), buy, sell, 200, 0)


def rows(con, tables: dict) -> dict[int, tuple]:
    """{item: its items row}: Classic's, then the recipe tables' word on what crafts make and what teaches them"""
    out = {}
    for iid, name, q, cls, sub, level, req, stack, buy, sell in con.execute(
            "SELECT item, name, quality, class, subclass, level, req, stack, buy, sell FROM classic_item_facts"):
        k, s = forever_kind(cls, sub, name, req)
        out[iid] = _row(iid, name, QUALITY[q] if 0 <= q < len(QUALITY) else None, k, s, level, req, stack, buy or None, sell or None)
    names = {int(spell): (n, int(line)) for line, per in (tables.get("RecipeNames") or {}).items()
             for n, spell in (per.items() if isinstance(per, dict) else ()) if spell}
    gear = {int(k): v for k, v in (tables.get("ItemGear") or {}).items() if isinstance(v, list) and len(v) > 2}
    sells = {int(k): v for k, v in (tables.get("ItemSellPrices") or {}).items()}
    for spell, r in (tables.get("RecipeData") or {}).items():
        made = r.get("output") if isinstance(r, dict) else None
        iid = made.get("itemID") if isinstance(made, dict) else None
        if not iid:
            continue
        old, g = out.get(iid), gear.get(iid)
        name = old[1] if old else (names.get(int(spell)) or (None,))[0]
        if not name or not (old or g):
            continue
        req, cls, sub = (g[0], g[1], g[2]) if g else (old[8], old[5], old[6])
        out[iid] = _row(iid, name, old[2] if old else None, cls, sub, old[7] if old else None, req, 2 if old and old[11] else 1,
                        old[12] if old else None, sells.get(iid) or (old[13] if old else None))
    for spell, v in (tables.get("RecipeScrolls") or {}).items():
        iid, (name, line) = (v[0] if isinstance(v, list) and v else None), names.get(int(spell), (None, None))
        if iid and iid not in out and name and line in SCROLL_WORD:
            out[iid] = _row(iid, f"{SCROLL_WORD[line]}: {name}", None, 9, SCROLL_KIND[line], None, None, 1, None, None)
    return out


def fill(con, addons: str | None) -> int:
    """Fill the items table where Blizzard's API never did; how many rows were written (0: nothing to do)"""
    from . import classicdb as C, skillup
    if con.execute("SELECT 1 FROM items WHERE status=200 AND fetched_at>0 LIMIT 1").fetchone():
        return 0
    if not C.ensure(con):
        return 0
    tables = skillup.load(str(addons)) if addons else {}
    dump = con.execute("SELECT v FROM classic_meta WHERE k='dump'").fetchone()
    # (the recipe tables' own print: newer ones, with the companion or the player's addon, fill it again)
    seen = zlib.crc32(repr([tables.get(k) for k in ("RecipeNames", "ItemGear", "ItemSellPrices", "RecipeScrolls")]).encode("utf-8"))
    mark = f"{VERSION} {dump and dump[0]} {seen}"
    had = con.execute("SELECT v FROM classic_meta WHERE k='itemfacts'").fetchone()
    if had and had[0] == mark and con.execute("SELECT 1 FROM items WHERE status=200 LIMIT 1").fetchone():
        return 0
    new = rows(con, tables)
    if not new:
        return 0
    con.execute("DELETE FROM items WHERE status=200")
    con.executemany(f"INSERT OR REPLACE INTO items VALUES ({','.join('?' * 16)})", new.values())
    con.execute("INSERT OR REPLACE INTO classic_meta VALUES ('itemfacts', ?)", (mark,))
    return len(new)
