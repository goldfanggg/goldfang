"""Game facts from public sources (2026-11-15):
  * trainers   - profession and class trainers with a place, from Questie's Forever NPC data (npcFlags has the
                 trainer bit 16; the title, e.g. "Journeyman Leatherworker" or "Warrior Trainer", says which)
  * npcs       - any NPC's place (vendors for the vendor flips), from Questie spawns
  * class_training - what class trainers teach per level and the cost, from cmangos classic-db (GPLv3; Classic 1.12
                 prices). cmangos doesn't say which spells are optional, so every rank counts; a local guide reader
                 can add optional marks on a PC that has one
  * node_zones - where each mining node spawns most, from Questie object spawns, with the zone's typical level

Sources and licences: CREDITS.md. Quest and NPC data is read from the player's own QuestieDB install.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import questie as Q

TRAINER_FLAG = 16
CLASSES = ("Warrior", "Paladin", "Hunter", "Rogue", "Priest", "Shaman", "Mage", "Warlock", "Druid")
def datastore_classes(datastore_path, characters_path) -> dict:
    """{"Tarn Ember": "WARRIOR"} from DataStore's BaseInfo (copies of its save files; was in wowgold.zygor, 2026-11-22)."""
    from .luasv import load_savedvariables
    ids = load_savedvariables(datastore_path).get("DataStore_CharacterIDs", {})
    info = load_savedvariables(characters_path).get("DataStore_Characters_Info", [])
    out = {}
    for key, idx in (ids.get("Set") or {}).items():
        row = info[idx - 1] if isinstance(info, list) and idx <= len(info) else (info.get(idx) if isinstance(info, dict) else None)
        if row and isinstance(row.get("BaseInfo"), int):
            cls = CLASS_IDS.get((row["BaseInfo"] >> 7) & 0xF)
            if cls:
                out[key.split(".", 2)[-1]] = cls
    return out


CLASS_IDS = {1: "WARRIOR", 2: "PALADIN", 3: "HUNTER", 4: "ROGUE", 5: "PRIEST", 7: "SHAMAN", 8: "MAGE", 9: "WARLOCK", 11: "DRUID"}
# words in a trainer's title -> the profession it teaches (first match wins: "Skinning Trainer", "Expert Blacksmith")
PROFESSION_WORDS = (("Blacksmith", "Blacksmithing"), ("Leatherwork", "Leatherworking"), ("Tailor", "Tailoring"),
                    ("Alchemist", "Alchemy"), ("Alchemy", "Alchemy"), ("Enchant", "Enchanting"), ("Engineer", "Engineering"),
                    ("Herbalis", "Herbalism"), ("Miner", "Mining"), ("Mining", "Mining"), ("Skinner", "Skinning"),
                    ("Skinning", "Skinning"), ("Fisherman", "Fishing"), ("Fishing", "Fishing"), ("Cook", "Cooking"),
                    ("Chef", "Cooking"), ("First Aid", "First Aid"), ("Physician", "First Aid"), ("Doctor", "First Aid"),
                    ("Surgeon", "First Aid"))
NPC_S = re.compile(r"X-Npc-(\d+)-S$")
OBJ_S = re.compile(r"X-Object-(\d+)-S$")


def _meta(addons: str | None) -> dict:
    return Q._meta(addons) if addons and Q.available(addons) else {}


@lru_cache(maxsize=2)
def _npc_rows(addons: str) -> dict:
    """{npc: {1 name, 4/5 levels, 9 zone, 13 friendly-to, 14 title, 15 npcFlags}} for every NPC Questie knows."""
    m = _meta(addons)
    out = {}
    for k in m:
        g = NPC_S.match(k)
        if g:
            r = Q._row(m, k)
            if isinstance(r, dict):
                out[int(g.group(1))] = r
    return out


@lru_cache(maxsize=2)
def _maps(addons: str) -> dict:
    from .questdb import _ui_maps
    return _ui_maps(addons)


def _place(addons: str, npc: int) -> dict | None:
    """The NPC's first spawn as {map (UI map id), x, y}."""
    sp = Q.zone_map(Q._row(_meta(addons), f"X-Npc-{npc}-7"))
    if not isinstance(sp, dict):
        return None
    maps = _maps(addons)
    for zone, pts in sp.items():
        if isinstance(zone, int) and isinstance(pts, list) and pts and isinstance(pts[0], list) and len(pts[0]) >= 2 \
                and maps.get(zone) and pts[0][0] is not None and pts[0][0] >= 0:
            return {"map": maps[zone], "x": round(float(pts[0][0]), 2), "y": round(float(pts[0][1]), 2), "area": zone}
    return None


# services (2026-11-17, the levelling guide's death helper, "nearest", training, restock and travel): Questie's Classic
# npcFlags bits, and vendors by their title
SERVICE_FLAGS = {"flight": 8, "spirit": 32, "inn": 128, "bank": 256, "ah": 4096, "stable": 8192, "repair": 16384}
VENDOR_FLAG = 4
VENDOR_WORDS = {"food": ("Innkeeper", "Butcher", "Bartender", "Barmaid", "Food", "Baker", "Fruit", "Meat Vendor", "Chef"),
                "ammo": ("Bowyer", "Gunsmith", "Arrow", "Ammunition", "Bullet"),
                "reagent": ("Reagent",), "poison": ("Poison",),
                "general": ("General Goods", "General Supplies", "Trade Supplies", "Tradesman")}


def service_kinds(title: str | None, flags: int) -> list[str]:
    """The services an NPC gives: "repair", "inn", "food", "ClassWarrior", "Blacksmithing", ..."""
    out = [k for k, bit in SERVICE_FLAGS.items() if flags & bit]
    if flags & VENDOR_FLAG and title:
        out += [k for k, words in VENDOR_WORDS.items() if any(w in title for w in words) and "Suppl" not in title
                or (k == "general" and any(w in title for w in words))]
    if flags & TRAINER_FLAG:
        kind = trainer_kind(title)
        if kind:
            out.append(kind)
    return sorted(set(out))


@lru_cache(maxsize=2)
def services(addons: str) -> dict:
    """{kind: [npc, ...]} for every NPC that gives a service (see service_kinds), both factions (the game checks)."""
    out = {}
    for npc, r in _npc_rows(addons).items():
        for k in service_kinds(r.get(14), int(r.get(15) or 0)):
            out.setdefault(k, []).append(npc)
    return {k: sorted(v) for k, v in out.items()}


@lru_cache(maxsize=2)
def mailboxes(addons: str) -> list[int]:
    """Every mailbox object Questie knows."""
    m = _meta(addons)
    out = []
    for k in m:
        g = OBJ_S.match(k)
        if g:
            r = Q._row(m, k)
            if isinstance(r, dict) and r.get(1) == "Mailbox":
                out.append(int(g.group(1)))
    return sorted(out)


@lru_cache(maxsize=2)
def dungeons(addons: str) -> dict:
    """{area: {"name", "alt": [area...], "entrances": [(area, x, y), ...]}} from QuestieDB's Forever dungeon table
    (support/Forever/Zones/dungeons.lua: GPLv3, read from the player's own install), every instance it lists."""
    import re as _re
    from pathlib import Path as _P
    path = _P(addons) / "QuestieDB" / "support" / "Forever" / "Zones" / "dungeons.lua"
    if not path.exists():
        return {}
    out = {}
    row = _re.compile(r'\[(\d+)\]\s*=\s*\{"([^"]+)",(\{[\d,\s]*\}|nil),(\d+),\{(.*)\}\},?')
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = row.search(line)
        if not m:
            continue
        alt = [int(x) for x in _re.findall(r"\d+", m.group(3))] if m.group(3) != "nil" else []
        ents = [(int(a), float(x), float(y)) for a, x, y in _re.findall(r"\{(\d+),\s*([\d.]+),\s*([\d.]+)\}", m.group(5))]
        out[int(m.group(1))] = {"name": m.group(2), "alt": alt, "entrances": ents}
    return out


def trainer_kind(title: str | None) -> str | None:
    """"Warrior Trainer" -> "ClassWarrior", "Journeyman Leatherworker" -> "Leatherworking", else None."""
    if not title:
        return None
    for c in CLASSES:
        if title.startswith(c + " Trainer"):
            return "Class" + c
    if title.startswith("Pet Trainer"):
        return "ClassHunter pets"
    for word, prof in PROFESSION_WORDS:
        if word in title:
            return prof
    return None


def _side_ok(friendly, faction: str) -> bool:
    if faction == "B":
        return True
    return isinstance(friendly, str) and faction in friendly


@lru_cache(maxsize=4)
def trainers(addons: str, faction: str = "H") -> dict:
    """{"Skinning": [{"npc", "map", "x", "y"}...], "ClassWarrior": [...]} for one faction ("H", "A"; "B" = both)."""
    out = {}
    for npc, r in _npc_rows(addons).items():
        if not (int(r.get(15) or 0) & TRAINER_FLAG) or not _side_ok(r.get(13), faction):
            continue
        kind = trainer_kind(r.get(14))
        p = kind and _place(addons, npc)
        if p:
            out.setdefault(kind, []).append({"npc": npc, "map": p["map"], "x": p["x"], "y": p["y"],
                                             "side": r.get(13) if isinstance(r.get(13), str) else None})
    return out


@lru_cache(maxsize=2)
def npcs(addons: str) -> dict:
    """{npc: {"map", "x", "y", "side"}} for every NPC with a known spawn; side A, H or B (both)."""
    out = {}
    for npc, r in _npc_rows(addons).items():
        p = _place(addons, npc)
        if p:
            f = r.get(13)
            side = "B" if f == "AH" else (f if f in ("A", "H") else "B")
            out[npc] = {"map": p["map"], "x": p["x"], "y": p["y"], "side": side}
    return out


def class_training(con, addons: str | None) -> dict:
    """{"WARRIOR": {level: [(spell_id, copper, optional), ...]}}. A local guide reader's when there is one (its
    optional marks), else every rank from cmangos (none optional)."""
    try:
        from . import zygor
        z = zygor.class_training(addons) if addons else {}
    except ImportError:
        z = {}
    if z:
        return z
    out = {}
    try:
        rows = con.execute("SELECT cls, spell, cost, level FROM classic_trainer").fetchall()
    except Exception:  # noqa: BLE001  (no Classic import yet)
        rows = []
    for cls, spell, cost, level in rows:
        name = CLASS_IDS.get(int(cls))
        if name:
            out.setdefault(name, {}).setdefault(int(level), []).append((int(spell), int(cost), False))
    return out


def training_cost(con, addons: str | None, cls: str, from_level: int, to_level: int) -> tuple[int, int]:
    """(required, optional) copper for class spells learned at levels from_level..to_level inclusive."""
    req = opt = 0
    for lvl, row in class_training(con, addons).get(cls, {}).items():
        if from_level <= lvl <= to_level:
            for _, cost, optional in row:
                if optional:
                    opt += cost
                else:
                    req += cost
    return req, opt


@lru_cache(maxsize=2)
def node_spawns(addons: str) -> dict:
    """{node name: {area id: spawn count}} for gathering nodes ("Tin Vein", "Iron Deposit", ...)."""
    from .gathering_ref import MINING_NODES
    m = _meta(addons)
    out = {}
    for k in m:
        g = OBJ_S.match(k)
        if not g:
            continue
        r = Q._row(m, k)
        name = r.get(1) if isinstance(r, dict) else None
        if name not in MINING_NODES:
            continue
        sp = Q.zone_map(Q._row(m, f"X-Object-{g.group(1)}-4"))
        if isinstance(sp, dict):
            per = out.setdefault(name, {})
            for zone, pts in sp.items():
                if isinstance(zone, int) and isinstance(pts, list):
                    per[zone] = per.get(zone, 0) + len(pts)
    return out


@lru_cache(maxsize=2)
def gather_nodes(addons: str) -> dict:
    """{node name: {zone: [count, x, y]}} for every mining and herb node (gathering_ref.node_skills), with where its
    spawns centre in each zone (the profession guide's "go there"). The nodes are gathering_ref.node_skills' (Forever's
    own list where the game's data has it, 2026-12-01)."""
    from .gathering_ref import node_skills, skillup_tables
    known = node_skills(skillup_tables(addons))
    m = _meta(addons)
    out = {}
    for k in m:
        g = OBJ_S.match(k)
        if not g:
            continue
        r = Q._row(m, k)
        name = r.get(1) if isinstance(r, dict) else None
        if name not in known:
            continue
        sp = Q.zone_map(Q._row(m, f"X-Object-{g.group(1)}-4"))
        if not isinstance(sp, dict):
            continue
        per = out.setdefault(name, {})
        for zone, pts in sp.items():
            pts = [p for p in pts if isinstance(p, list) and len(p) >= 2 and p[0] is not None and p[0] >= 0] if isinstance(pts, list) else []
            if isinstance(zone, int) and pts:
                n, sx, sy = per.get(zone, [0, 0.0, 0.0])
                per[zone] = [n + len(pts), sx + sum(p[0] for p in pts), sy + sum(p[1] for p in pts)]
    return {name: {z: [n, round(sx / n, 1), round(sy / n, 1)] for z, (n, sx, sy) in per.items()} for name, per in out.items()}


def node_level(skill: int | None) -> int | None:
    """The character level a node's zones are usually for, from the skill it needs (Tin 65 -> 23, Iron 125 -> 35,
    Mithril 175 -> 45, Thorium 245 -> 59): skill / 5 + 10."""
    return int(skill / 5 + 10) if skill else None


def zone_levels(con, addons: str | None) -> dict:
    """{area id: the level a zone starts at}: its 20th-percentile quest level (Classic quest data). Arathi Highlands
    30."""
    out = {}
    try:
        rows = con.execute("SELECT zone, level FROM classic_quests WHERE zone > 0 AND level > 0").fetchall()
    except Exception:  # noqa: BLE001
        return out
    by = {}
    for z, lv in rows:
        by.setdefault(int(z), []).append(int(lv))
    for z, lvs in by.items():
        lvs.sort()
        out[z] = lvs[len(lvs) // 5]
    return out


# each faction's home zones (guards and towns of the other side): not where the other faction farms
HOME = {"H": {"Durotar", "Mulgore", "Tirisfal Glades", "Silverpine Forest", "The Barrens", "Orgrimmar", "Thunder Bluff",
              "Undercity"},
        "A": {"Elwynn Forest", "Westfall", "Redridge Mountains", "Duskwood", "Loch Modan", "Dun Morogh", "Teldrassil",
              "Darkshore", "Wetlands", "Stormwind City", "Ironforge", "Darnassus"}}
HORDE_RACES, ALLIANCE_RACES = 2 | 16 | 32 | 128, 1 | 4 | 8 | 64
# Skyborne (Forever's new race, both sides; starts on Zephras Isle): its own bit per faction, as the quest data has it
SKYBORNE = {"A": 1 << 32, "H": 1 << 33}


def character_faction(con, char: str) -> str | None:
    """"H" or "A": Goldfang's record of the character, else the quests it has turned in (any one race-limited to a
    faction says which)."""
    try:
        row = con.execute("SELECT faction FROM addon_characters WHERE character=?", (char,)).fetchone()
        if row and row[0] in ("H", "A"):
            return row[0]
    except Exception:  # noqa: BLE001  (older database)
        pass
    try:
        h = a = 0
        for (races,) in con.execute("SELECT q.races FROM addon_quests t JOIN classic_quests q ON q.quest = t.quest_id "
                                    "WHERE t.character=? AND q.races > 0", (char,)):
            h += bool(races & HORDE_RACES) and not races & ALLIANCE_RACES
            a += bool(races & ALLIANCE_RACES) and not races & HORDE_RACES
        return "H" if h > a else "A" if a > h else None
    except Exception:  # noqa: BLE001
        return None


def account_faction(con, chars) -> str:
    """"H" or "A" when all your characters are one faction, else "B" (both, or not known yet)."""
    sides = {character_faction(con, c) for c in (chars or {})} - {None}
    return sides.pop() if len(sides) == 1 else "B"


def node_zone(con, addons: str | None, node: str, skill: int | None = None, faction: str | None = None
              ) -> tuple[str | None, int | None]:
    """(zone name, its level) to farm this node: the zone with most spawns among open-world zones whose level suits
    the node (starting from node_level(skill) - 8 to + 3; all zones if none fit), outside the other faction's home zones, and the
    level that zone starts at."""
    if not addons or not Q.available(addons):
        return None, None
    from .mobfarm import INSTANCES
    zones = Q._zones(addons)
    lv_of = zone_levels(con, addons) if con is not None else {}
    enemy = HOME.get({"H": "A", "A": "H"}.get(faction or "", ""), set())
    per = {z: n for z, n in node_spawns(addons).get(node, {}).items()
           if zones.get(z) and zones[z] not in INSTANCES and zones[z] not in enemy}
    want = node_level(skill)
    if want and lv_of:
        fit = {z: n for z, n in per.items() if lv_of.get(z) and want - 8 <= lv_of[z] <= want + 3}
        per = fit or per
    if not per:
        return None, None
    best = max(per, key=per.get)
    return zones[best], lv_of.get(best)
