"""Game facts from public sources (2026-11-15):
  * trainers   - profession and class trainers with a place, from Questie's Forever NPC data (npcFlags has the
                 trainer bit 16; the title, e.g. "Journeyman Leatherworker" or "Warrior Trainer", says which)
  * npcs       - any NPC's place (vendors for the vendor flips), from Questie spawns
  * class_training - what class trainers teach per level and the cost, from cmangos classic-db (GPLv3; Classic 1.12
                 prices). cmangos doesn't say which spells are optional, so every rank counts; a local guide reader
                 can add optional marks on a PC that has one
  * node_zones - where most of each gathering node are up at once (gather_nodes: Questie object spawns for where the
                 spots are, cmangos classic-db's spawn shares and pools for what each is up as and how often), with the
                 zone's typical level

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
    """{npc: {"map", "x", "y", "side", "name"}} for every NPC with a known spawn; side A, H or B (both)."""
    out = {}
    for npc, r in _npc_rows(addons).items():
        p = _place(addons, npc)
        if p:
            f = r.get(13)
            side = "B" if f == "AH" else (f if f in ("A", "H") else "B")
            out[npc] = {"map": p["map"], "x": p["x"], "y": p["y"], "side": side, "name": r.get(1) if isinstance(r.get(1), str) else None}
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
def node_spots(addons: str) -> dict:
    """{node name: {zone: [(x, y), ...]}}: the quest data's spots of every mining and herb node (gathering_ref.node_skills:
    Forever's own list where the game's data has it, 2026-12-01). A spot a node can become is listed under each node it
    can become (a Tin, Silver or Copper spot under all three): spots, not nodes (expected_nodes)"""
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
            pts = [(float(p[0]), float(p[1])) for p in pts if isinstance(p, list) and len(p) >= 2 and p[0] is not None
                   and p[1] is not None and p[0] >= 0] if isinstance(pts, list) else []
            if isinstance(zone, int) and pts:
                per.setdefault(zone, []).extend(pts)
    return out


# 2026-12-08 (the owner: where to gather counted spots, not nodes): Silver Vein had 2,032 spots to Tin's 1,518, Mithril's
# best zone read Arathi 331, Burning Steppes 246, Stranglethorn 179. What's there to gather is how many nodes are up at
# once: the Classic dump's (classicdb.node_spawns: each spawn's share as each node, its pools' cap). Combined so:
#   * where the spots are, and which zone each is in: the quest data's (Forever's). Each of its spots (the nodes it lists
#     at one place) is put in world yards by its zone's frame (questdb.zone_frames, from the NPCs both place once) and is
#     the nearest Classic spot of the same profession within MATCH_YARDS that no nearer one is (one each); what that spot
#     is up as, and how often, is the dump's (Redridge's Copper/Tin/Silver spots: Tin 2 times in 3, Silver 1 in 6). A
#     Classic spot no quest data spot is at isn't counted (not on Forever, as far as its data says). On 2026-12-08's data:
#     14,298 of the quest data's 15,666 spots are Classic ones (99% within 5 yards; 15, 30 or 50 yards changes no zone's
#     count by more than 0.5), 919 Classic spots (251 nodes up of 3,045) none of its
#   * a quest data spot with no Classic spot there (Forever's own: a new spot, a moved one, one Classic never has up, a
#     zone with no frame: Zephras Isle, Mount Hyjal) keeps the quest data's: each node listed there counts what a Classic
#     spot of that node has up on average (in its zone, with TYPICAL_MIN of them there; else over every zone: a Black Lotus
#     spot 0.05, a Copper one most of 1), a node Classic hasn't (Forever's own) what a Classic spot of its profession has,
#     shared alike between the Forever nodes listed there; and the spot no more than a Classic spot of its profession has
#     (a spot listed under six ores is one spot). No Classic data at all: 1 a spot, shared alike
MATCH_YARDS = 15.0    # a quest data spot this near a Classic spawn of the same profession is that spawn (99%: under 5)
TYPICAL_MIN = 5       # Classic spots matched in a zone for its own average spot (else the profession's over every zone)
SPOT_STACK = 3.0      # spawns this close (yards, on a grid) are one spot: a multinode spot's nodes stand on one place


def expected_nodes(spots: dict, classic, frames: dict, prof: dict, report: dict | None = None) -> dict:
    """{node name: {zone: [nodes up at once, x, y]}} (x, y: where they centre, by how many are up) from the quest data's
    spots {name: {zone: [(x, y), ...]}}, the dump's node spawns [(guid, name, map, world x, world y, up), ...]
    (classicdb.node_spawns), the zones' frames {zone: (map, (a, b), (c, d))} (x% = a * world y + b, y% = c * world x + d)
    and each node's profession {name: "M" | "H"}: the rule above. report (a dict): how many of each kind of spot"""
    places: dict = {}   # a Classic spot (map, profession, x, y) -> {name: up}
    for _g, name, m, wx, wy, up in classic:
        k = (int(m), prof.get(name), round(wx / SPOT_STACK), round(wy / SPOT_STACK))
        if k[1] and up > 0:
            per = places.setdefault(k, {})
            per[name] = per.get(name, 0.0) + up
    ours: dict = {}     # a quest data spot (zone, profession, x, y) -> [map, world x, world y, {names}, [(x%, y%), ...]]
    for name, per in spots.items():
        p = prof.get(name)
        if not p:
            continue
        for zone, pts in per.items():
            f = frames.get(zone)
            for x, y in pts:
                if f:
                    m, (a, b), (c, d) = f
                    wy, wx = (x - b) / a, (y - d) / c
                    k = (zone, p, round(wx / SPOT_STACK), round(wy / SPOT_STACK))
                else:   # (no frame: by its map spot)
                    m = wx = wy = None
                    k = (zone, p, round(x, 1), round(y, 1))
                q = ours.setdefault(k, [m, wx, wy, set(), []])
                q[3].add(name)
                q[4].append((x, y))
    # each quest data spot the nearest Classic spot of its profession within MATCH_YARDS that no nearer one has (one each:
    # where the two datas' spots differ, a zone with more spots in the quest data doesn't count a Classic spot twice)
    cell = MATCH_YARDS
    grid: dict = {}
    for k in places:
        m, p, x, y = k
        grid.setdefault((m, p, int(x * SPOT_STACK // cell), int(y * SPOT_STACK // cell)), []).append(k)
    pairs = []
    for qk, (m, wx, wy, _n, _p) in ours.items():
        if m is None:
            continue
        gx, gy = int(wx // cell), int(wy // cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for k in grid.get((m, qk[1], gx + dx, gy + dy), ()):
                    dd = ((k[2] * SPOT_STACK - wx) ** 2 + (k[3] * SPOT_STACK - wy) ** 2) ** 0.5
                    if dd <= MATCH_YARDS:
                        pairs.append((dd, qk, k))
    pairs.sort()
    match: dict = {}    # quest data spot -> Classic spot
    taken = set()
    for _d, qk, k in pairs:
        if qk not in match and k not in taken:
            match[qk] = k
            taken.add(k)
    acc: dict = {}      # name -> zone -> [up, up * x, up * y]

    def add(name, zone, up, x, y):
        a = acc.setdefault(name, {}).setdefault(zone, [0.0, 0.0, 0.0])
        a[0] += up
        a[1] += up * x
        a[2] += up * y
    seen: dict = {}     # (a node or a profession, zone) -> [nodes up at each Classic spot it's at]
    loose: dict = {}    # (zone, profession, x%, y%) -> {name}: the quest data's spots with no Classic spot there
    for qk, (_m, _wx, _wy, names, pts) in ours.items():
        zone, p = qk[0], qk[1]
        x, y = sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)
        k = match.get(qk)
        if k is None:
            loose[(zone, p, x, y)] = names
            continue
        for name, up in places[k].items():
            add(name, zone, up, x, y)
            seen.setdefault((name, zone), []).append(up)
            seen.setdefault((name, None), []).append(up)
        seen.setdefault((p, zone), []).append(sum(places[k].values()))
        seen.setdefault((p, None), []).append(sum(places[k].values()))

    def usual(what, zone):   # (what a Classic spot of a node or profession has up: in the zone, else everywhere; or None)
        ups = seen.get((what, zone)) or []
        ups = ups if len(ups) >= TYPICAL_MIN else seen.get((what, None)) or []
        return sum(ups) / len(ups) if ups else None
    for (zone, p, x, y), names in loose.items():
        spot = usual(p, zone) or 1.0
        new = [n for n in names if usual(n, zone) is None]   # (nodes Classic hasn't: Forever's own)
        w = {n: usual(n, zone) if n not in new else spot / len(new) for n in names}
        scale = min(1.0, spot / sum(w.values()))   # (a spot is one spot: no more up than a Classic spot has)
        for n in names:
            add(n, zone, w[n] * scale, x, y)
    if report is not None:
        report.update(spots=len(ours), matched=len(match), loose=len(loose), classic=len(places),
                      classic_unmatched=len(places) - len(taken),
                      classic_unmatched_up=round(sum(sum(v.values()) for k, v in places.items() if k not in taken), 1))
    return {name: {z: [round(a[0], 2), round(a[1] / a[0], 1), round(a[2] / a[0], 1)] for z, a in per.items() if a[0] > 0}
            for name, per in acc.items()}


def node_frames(con, addons: str) -> dict:
    """{zone: (map, (a, b), (c, d))}: each zone's map percent from world yards (questdb.zone_frames), fitted to the NPCs
    the quest data and Classic (classic_spawn1) both place once"""
    from .questdb import zone_frames
    try:
        one = {int(n): (int(m), float(x), float(y)) for n, m, x, y in con.execute("SELECT npc, map, x, y FROM classic_spawn1")}
    except Exception:  # noqa: BLE001  (no Classic import)
        return {}
    m = _meta(addons)
    pairs = []
    for nid in one.keys() & _npc_rows(addons).keys():
        sp = Q.zone_map(Q._row(m, f"X-Npc-{nid}-7"))
        if not isinstance(sp, dict):
            continue
        for area, pts in sp.items():
            if isinstance(area, int) and isinstance(pts, list) and len(pts) == 1 and isinstance(pts[0], list) \
                    and len(pts[0]) >= 2 and pts[0][0] is not None and pts[0][0] >= 0:
                pairs.append((area, pts[0][0], pts[0][1], *one[nid]))
    return zone_frames(pairs)


_GATHER: dict = {}


def gather_nodes(addons: str, con=None) -> dict:
    """{node name: {zone: [nodes up at once, x, y]}} for every mining and herb node (gathering_ref.node_skills), with
    where they centre in each zone (the profession guide's "go there"): expected_nodes, the quest data's spots and the
    Classic dump's (classic_node) through con; without the dump, each quest data spot a node, shared alike between the
    nodes it's listed under"""
    # (kept by the database's file and the Classic import it holds, not the connection: an lru_cache on con held up to
    # 4 connections open, their files locked on Windows (the review, 2026-12-08). Not by the rows' count and last rowid
    # either: a re-import deletes and inserts, and can end on the same two (the second review, same day). classic_meta's
    # "dump" names the dump and VERSION, "imported" when; a database without them (tests): never kept)
    key = None
    if con is not None:
        try:
            meta = dict(con.execute("SELECT k, v FROM classic_meta WHERE k IN ('dump', 'imported')").fetchall())
            if meta.get("dump"):   # (an import before "imported" was kept: any re-import from now on writes it)
                key = (addons, con.execute("PRAGMA database_list").fetchone()[2] or f"memory {id(con)}",
                       meta["dump"], meta.get("imported", ""))
        except Exception:  # noqa: BLE001  (no classic_meta yet)
            key = None
    else:
        key = (addons, None)
    if key is None:
        return _gather_nodes(addons, con)
    if key not in _GATHER:
        if len(_GATHER) >= 4:
            _GATHER.pop(next(iter(_GATHER)))
        _GATHER[key] = _gather_nodes(addons, con)
    return _GATHER[key]


def _gather_nodes(addons: str, con=None) -> dict:
    from .gathering_ref import node_skills, skillup_tables
    spots = node_spots(addons)
    prof = {n: p for n, (p, _s) in node_skills(skillup_tables(addons)).items()}
    classic, frames = [], {}
    if con is not None:
        try:
            classic = con.execute("SELECT guid, name, map, x, y, up FROM classic_node").fetchall()
        except Exception:  # noqa: BLE001  (an import before classicdb VERSION 19)
            classic = []
        frames = node_frames(con, addons) if classic else {}
    return expected_nodes(spots, classic, frames, prof)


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


def node_zones(con, addons: str | None, node: str, skill: int | None = None, faction: str | None = None,
               n: int = 5) -> list[tuple[str, int | None, float]]:
    """[(zone name, the level it starts at, nodes up at once), ...] to farm this node, most nodes first (gather_nodes):
    open-world zones whose level suits the node (node_level(skill) - 8 to + 3; all zones if none fit), outside the other
    faction's home zones"""
    if not addons or not Q.available(addons):
        return []
    from .mobfarm import INSTANCES
    zones = Q._zones(addons)
    lv_of = zone_levels(con, addons) if con is not None else {}
    enemy = HOME.get({"H": "A", "A": "H"}.get(faction or "", ""), set())
    per = {z: v[0] for z, v in gather_nodes(addons, con).get(node, {}).items()
           if zones.get(z) and zones[z] not in INSTANCES and zones[z] not in enemy}
    want = node_level(skill)
    if want and lv_of:
        fit = {z: v for z, v in per.items() if lv_of.get(z) and want - 8 <= lv_of[z] <= want + 3}
        per = fit or per
    return [(zones[z], lv_of.get(z), per[z]) for z in sorted(per, key=lambda z: -per[z])[:n]]


def node_zone(con, addons: str | None, node: str, skill: int | None = None, faction: str | None = None
              ) -> tuple[str | None, int | None]:
    """(zone name, its level) to farm this node: node_zones' first, or (None, None)"""
    best = node_zones(con, addons, node, skill, faction, 1)
    return (best[0][0], best[0][1]) if best else (None, None)
