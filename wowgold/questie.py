"""Questie's Forever database, read from the installed QuestieDB addon (read-only): which mobs drop which items on WoW
Forever, and each mob's name, levels, rank and zone. It has no drop rates; those come from your own kills
(wowgold.mobfarm).

QuestieDB 'baked mode' keeps its rows in its .toc file as metadata lines, `## X-<Entity>-<id>-<field>: <base64 CBOR>`
(see QuestieDB/src/read/baked.lua). Long values are split into numbered parts behind a `~N~` header. Field numbers
come from QuestieDB/src/meta/{item,npc}Meta.lua: item 1 name, 2 npcDrops; npc 1 name, 4 minLevel, 5 maxLevel,
6 rank, 9 zoneID. Zone names come from Questie's lookupZones.lua.
"""
from __future__ import annotations

import base64
import functools
import re
import struct
from pathlib import Path

TOC = "QuestieDB/QuestieDB_Forever.toc"
ZONES = "Questie/Localization/lookups/lookupZones.lua"


def cbor(data: bytes):
    """A small CBOR decoder: what QuestieDB stores (ints, floats, strings, arrays, maps)."""
    pos = 0

    def item():
        nonlocal pos
        b = data[pos]
        pos += 1
        major, info = b >> 5, b & 0x1F
        if info < 24:
            n = info
        elif info == 24:
            n = data[pos]; pos += 1
        elif info == 25:
            if major == 7:   # a half-precision float (QuestieDB stores spawn coordinates this way)
                v = struct.unpack(">e", data[pos:pos + 2])[0]; pos += 2
                return v
            n = struct.unpack(">H", data[pos:pos + 2])[0]; pos += 2
        elif info == 26:
            if major == 7:
                v = struct.unpack(">f", data[pos:pos + 4])[0]; pos += 4
                return v
            n = struct.unpack(">I", data[pos:pos + 4])[0]; pos += 4
        elif info == 27:
            if major == 7:
                v = struct.unpack(">d", data[pos:pos + 8])[0]; pos += 8
                return v
            n = struct.unpack(">Q", data[pos:pos + 8])[0]; pos += 8
        else:
            raise ValueError(f"unsupported CBOR item {b:#x}")
        if major == 0:
            return n
        if major == 1:
            return -1 - n
        if major in (2, 3):
            raw = data[pos:pos + n]
            pos += n
            return raw.decode("utf-8", "replace")   # QuestieDB keeps names as byte strings
        if major == 4:
            return [item() for _ in range(n)]
        if major == 5:
            out = {}
            for _ in range(n):
                k = item()
                out[k] = item()
            return out
        if major == 7:
            return {20: False, 21: True, 22: None}.get(n)
        if major == 6:
            return item()   # a tag: the value under it
        raise ValueError(f"unsupported CBOR major type {major}")

    return item()


@functools.lru_cache(maxsize=2)
def _meta(addons: str) -> dict:
    p = Path(addons) / TOC
    out = {}
    if not p.exists():
        return out
    with p.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith("## X-"):
                k, _, v = line[3:].partition(":")
                out[k.strip()] = v.strip()
    return out


def _stored(meta: dict, key: str) -> bytes | None:
    v = meta.get(key)
    if v is None:
        return None
    m = re.fullmatch(r"~(\d+)~", v)
    if m:
        v = "".join(meta.get(f"{key}-{i}", "") for i in range(1, int(m.group(1)) + 1))
    return base64.b64decode(v)


def _row(meta: dict, key: str):
    raw = _stored(meta, key)
    return cbor(raw) if raw else None


def zone_map(v):
    """A {zone: spawns} row as a dict. A map keyed 1..n comes back as a list (2026-11-22 in game: Dun Morogh is area 1,
    so every NPC, object and node there read as having no spawns): its i-th entry is zone i + 1."""
    if isinstance(v, list) and v and all(isinstance(p, list) for p in v):
        return {i + 1: p for i, p in enumerate(v)}
    return v


def available(addons: str | None) -> bool:
    return bool(addons) and bool(_meta(addons))


def drops(addons: str, item: int) -> list[int]:
    """NPC ids that drop this item on Forever (Questie's npcDrops)."""
    v = _row(_meta(addons), f"X-Item-{item}-2")
    return [int(x) for x in v] if isinstance(v, list) else []


@functools.lru_cache(maxsize=None)
def _zones(addons: str) -> dict[int, str]:
    p = Path(addons) / ZONES
    if not p.exists():
        return {}
    return {int(a): b for a, b in re.findall(r'\[(\d+)\]\s*=\s*"([^"]+)"', p.read_text(encoding="utf-8", errors="replace"))}


def npc(addons: str, npc_id: int) -> dict | None:
    """{name, min, max, rank, zone} for a mob, or None if Questie doesn't know it."""
    r = _row(_meta(addons), f"X-Npc-{npc_id}-S")
    if not isinstance(r, dict):
        return None
    zone_id = r.get(9)
    return {"name": r.get(1), "min": r.get(4), "max": r.get(5) or r.get(4), "rank": r.get(6) or 0,
            "zone": _zones(addons).get(int(zone_id)) if isinstance(zone_id, int) else None}


# a random suffix at the end of an item's name: "Robust Girdle of the Tiger", "Spiritchaser Staff of Holy Wrath"
_SUFFIX = re.compile(r"^(.+?) (of (?:the )?[A-Z][\w'-]*(?: [A-Z][\w'-]*)?)$")


def versioned_items(con, feed: dict | None = None) -> set[int]:
    """items sold in 2+ versions (random suffixes): in your own snapshots, or in any auction house of the price feed"""
    out: set[int] = set()
    try:
        out |= {r[0] for r in con.execute("SELECT item_id FROM ah_variant_stats GROUP BY item_id "
                                          "HAVING COUNT(DISTINCT variant) >= 2")}
    except Exception:  # noqa: BLE001  (a database from before ah_variant_stats)
        pass
    for h in ((feed or {}).get("houses") or {}).values():
        for i, vs in ((h or {}).get("vars") or {}).items():
            if isinstance(vs, dict) and len(vs) >= 2 and str(i).isdigit():
                out.add(int(i))
    return out


def base_names(names: dict[int, str], versioned: set[int]) -> dict[int, str]:
    """{item: name} without the random suffix Questie names some items with (2026-12-20, the owner: the Post tab said
    "Robust Girdle of the Tiger" for a Robust Girdle of Arcane Protection: item 15120 is a Robust Girdle, and Questie
    names it after one of its versions). Taken off items sold in versions only: a suffix alone would rename unique
    items too (Ring of Defense, Band of the Hierophant: tried on the owner's data and dropped)"""
    out = dict(names)
    for i, n in names.items():
        m = i in versioned and _SUFFIX.match(n)
        if m:
            out[i] = m.group(1)
    return out


def fill_item_names(con, addons: str | None, feed: dict | None = None) -> int:
    """Name the items Blizzard's static API returns 404 for (3209 on 2026-11-15, e.g. 2962 Burnt Leather Breeches)
    from Questie's item data (field 1 of X-Item-<id>-S), so plans say the name instead of "item 2962", without a
    random suffix (base_names). The API lookup stays 404; only the name is filled, and put right each run. Returns
    how many were named or renamed."""
    if not available(addons):
        return 0
    have = dict(con.execute("SELECT item_id, name FROM items WHERE status=404"))
    if not have:
        return 0
    meta = _meta(addons)
    names = {}
    for i in have:
        r = _row(meta, f"X-Item-{i}-S")
        name = r.get(1) if isinstance(r, dict) else None
        if isinstance(name, str) and name:
            names[i] = name
    want = base_names(names, versioned_items(con, feed))
    rows = [(n, i) for i, n in want.items() if have.get(i) != n]
    con.executemany("UPDATE items SET name=? WHERE item_id=? AND status=404", rows)
    return len(rows)


# ---------------------------------------------------------------------------------------------------------- not real
# Questie's own list of quests that aren't in the game (2026-12-02, the overnight research of the quests the route
# couldn't place: a third of them aren't in WoW Forever at all, Krol'dok No More! a duplicate, Look at the Size of It!
# Wrath's). Its conditions as Questie judges them on Forever: Era content (Modules/Expansions.lua's "[18] = 1, --
# WOW_PROJECT_CAMELOT (Forever) uses Era content"), IsForever, not Season of Discovery; HIDE_ON_MAP only hides a pin
BLACKLIST = "Questie/Database/Corrections/QuestieQuestBlacklist.lua"
_ERA = {"Era": 1, "Tbc": 2, "Wotlk": 3, "Cata": 4, "MoP": 5}


def _judge(expr: str, env: dict) -> bool:
    """a blacklist condition's value: names from env, numbers, comparisons, and/or/not, brackets; anything else raises
    (no eval: 2026-12-02 review)"""
    import ast
    import operator
    ops = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge}

    def val(n):
        if isinstance(n, ast.Expression):
            return val(n.body)
        if isinstance(n, ast.BoolOp):
            vs = [val(v) for v in n.values]
            return all(vs) if isinstance(n.op, ast.And) else any(vs)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not val(n.operand)
        if isinstance(n, ast.Compare):
            left = val(n.left)
            for op, right in zip(n.ops, n.comparators):
                r = val(right)
                if type(op) not in ops or not ops[type(op)](left, r):
                    return False
                left = r
            return True
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, bool)) and abs(int(n.value)) < 10 ** 6:
            return n.value
        raise ValueError(f"not judged: {ast.dump(n)[:60]}")
    return bool(val(ast.parse(expr, mode="eval")))


def blacklist(addons: str | None) -> set:
    """the quest ids Questie's blacklist holds true for WoW Forever; an entry it can't judge is left in the game"""
    import re
    p = Path(addons or "") / BLACKLIST
    if not addons or not p.is_file():
        return set()
    out = set()
    env = {"__builtins__": {}, "Current": _ERA["Era"], "HIDE_ON_MAP": False, "IsSoD": False, "IsForever": True,
           "IsTitanReforged": False, "IsChinaRegion": False, "TBC": 0, "true": True, "false": False}
    env.update(_ERA)
    text = p.read_text(encoding="utf-8", errors="replace")
    # (its Load table only: the others, LoadAutoBlacklistWotlk and LoadAutoBlacklistIsTitanReforged, Questie loads on
    # those games alone; 2026-12-02, read whole it took Attack on Camp Narache and The Stolen Tome off Forever)
    start = text.find("function QuestieQuestBlacklist:Load()")
    if start < 0:
        return set()
    end = text.find("\nfunction ", start + 1)
    text = text[start:end if end > 0 else len(text)]
    for m in re.finditer(r"^\s*\[(\d+)\]\s*=\s*(.+?),\s*(?:--.*)?$", text, re.M):
        expr = m.group(2).strip()
        expr = (expr.replace("Expansions.", "").replace("Questie.", "").replace("ContentPhases.activePhases.", "")
                .replace("~=", "!="))
        try:
            if _judge(expr, env):
                out.add(int(m.group(1)))
        except Exception:  # noqa: BLE001  (one it can't judge: kept)
            pass
    return out
