"""Classic drop rates as a starting guess (2026-11-14: the user chose them as a baseline, replaced by their own kills).

Source: the cmangos classic-db world database (github.com/cmangos/classic-db, GPL-3.0), patch 1.12: the original
game's loot tables as rebuilt by the cmangos project. It is NOT Forever: Forever reworked itemization, added items and
mobs, and may have changed rates. So every number from here is labelled a Classic estimate, and mobfarm blends it
with your own kills (PRIOR_KILLS of weight), so your data takes over as you farm.

Expected drops per kill from cmangos loot templates:
  * a row with groupid 0 drops with its chance (ChanceOrQuestChance %), count = the mean of mincount..maxcount;
  * rows sharing a groupid > 0 drop at most one item per kill: explicit chances as given, the rest of the group's 100%
    split equally among its zero-chance rows;
  * mincountOrRef < 0 points at a reference_loot_template entry, rolled maxcount times with the row's chance;
  * negative chances are quest drops (only for players on the quest): left out.
Imported once into data/wowgold.sqlite (classic_drops, classic_npc); the dump stays in data/cmangos/.
"""
from __future__ import annotations

import gzip
import re
from pathlib import Path

def _dump_dir() -> Path:
    from .paths import project_root, resource_root
    own = project_root() / "data" / "cmangos"      # a newer dump you downloaded wins over the packaged one
    return own if own.is_dir() and any(own.glob("*.sql.gz")) else resource_root() / "data" / "cmangos"


DUMP_DIR = _dump_dir()
MIN_PER_KILL = 0.0005     # drops rarer than 1 in 2000 aren't kept
VERSION = 16              # bump when the import changes (16: quest notes, wowgold.questnotes; 15: downstairs and upstairs, and the routes NPCs walk; 11: a quest's time limit, the guide's timed quests; 12: the
                          # lowest level of the mobs each skinned item comes from; 13, 14: cloth left out of it) (2: creature type; 3: quests; 4: items; 5: trainers, vendors;
                          # 6: quest type and suggested players, the guide's group quests; 7: a quest's classes and the
                          # profession skill it needs, for the quests the Forever data leaves unmarked; 8: the world event
                          # a quest belongs to, Details > Events; 9: the spell a trainer spell teaches, the guide's
                          # training step checks your spellbook; 10: its chain's first rank, a talent's or a quest's
                          # rank 1 that the trainer doesn't teach)
HORDE_RACES = 2 | 16 | 32 | 128   # orc, undead, tauren, troll (cmangos RequiredRaces bits)
XP_PER_MAX_MONEY = 1 / 0.6        # Classic quest XP = the money it pays at max level / 0.6 (checked against your log)

SCHEMA = """
CREATE TABLE IF NOT EXISTS classic_npc (npc INTEGER PRIMARY KEY, name TEXT, min INTEGER, max INTEGER, rank INTEGER, coin REAL,
                                        ctype INTEGER);
CREATE TABLE IF NOT EXISTS classic_drops (npc INTEGER NOT NULL, item INTEGER NOT NULL, per_kill REAL NOT NULL,
                                          PRIMARY KEY (npc, item)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS classic_meta (k TEXT PRIMARY KEY, v TEXT);
-- a skinned item and the lowest level of the mobs it's skinned from (2026-11-23: Brilliant Chromatic Scale, item level 1 in
-- the item data, was suggested to skinning 27)
CREATE TABLE IF NOT EXISTS classic_skin (item INTEGER PRIMARY KEY, level INTEGER NOT NULL);
-- quests: gold, XP, item rewards (JSON), what they make you kill and collect (JSON [[id, count]])
CREATE TABLE IF NOT EXISTS classic_quests (quest INTEGER PRIMARY KEY, title TEXT, level INTEGER, min INTEGER, races INTEGER,
                                           zone INTEGER, money INTEGER, xp INTEGER, choice TEXT, fixed TEXT, kills TEXT, items TEXT,
                                           qtype INTEGER, players INTEGER, classes INTEGER, skill INTEGER, skillv INTEGER,
                                           timer INTEGER);
-- quest items dropped by mobs (negative chances in the loot tables: only for players on the quest)
-- items: what a vendor pays, and whether it binds when picked up (bonding 1): quest reward gear that binds only vendors
CREATE TABLE IF NOT EXISTS classic_items (item INTEGER PRIMARY KEY, sell INTEGER, quality INTEGER, class INTEGER, bonding INTEGER);
CREATE TABLE IF NOT EXISTS classic_quest_drops (item INTEGER NOT NULL, npc INTEGER NOT NULL, chance REAL NOT NULL,
                                                PRIMARY KEY (item, npc)) WITHOUT ROWID;
-- 2026-11-15: what class trainers teach, at what level and cost (cmangos class 1 = warrior)
CREATE TABLE IF NOT EXISTS classic_trainer (cls INTEGER NOT NULL, spell INTEGER NOT NULL, cost INTEGER NOT NULL,
                                            level INTEGER NOT NULL, PRIMARY KEY (cls, spell)) WITHOUT ROWID;
-- what vendors sell; maxcount > 0 = limited stock, back every incrtime seconds
CREATE TABLE IF NOT EXISTS classic_vendor (npc INTEGER NOT NULL, item INTEGER NOT NULL, maxcount INTEGER, incrtime INTEGER,
                                           PRIMARY KEY (npc, item)) WITHOUT ROWID;
-- 2026-11-22 (Details > Events): the world event a quest belongs to, by cmangos' event name ("Feast of Winter Veil"): the
-- event's own list (game_event_quest), or its giver stands only while the event is on (game_event_creature/_gameobject)
-- 2026-11-22 (the guide's training step): the spell a class trainer's spell teaches you (its learn effect, 36), its
-- name and rank: Immolate's trainer spell 1374 teaches 348
CREATE TABLE IF NOT EXISTS classic_trainer_learn (spell INTEGER PRIMARY KEY, learn INTEGER NOT NULL, name TEXT, rank TEXT,
                                                  first INTEGER);
CREATE TABLE IF NOT EXISTS classic_quest_events (quest INTEGER NOT NULL, event TEXT NOT NULL, PRIMARY KEY (quest, event)) WITHOUT ROWID;
-- what a quest needs that its objectives don't say (wowgold.questnotes, 2026-12-01): one note a row, in order
CREATE TABLE IF NOT EXISTS classic_quest_notes (quest INTEGER NOT NULL, n INTEGER NOT NULL, note TEXT NOT NULL,
                                                PRIMARY KEY (quest, n)) WITHOUT ROWID;
-- 2026-11-27 (the guide's arrow): an NPC ("n") or object ("o") downstairs (-1: a cellar, a lower floor) or upstairs (1),
-- by its height against the ground round it (wowgold.floors), with its name (the quest data's must match)
CREATE TABLE IF NOT EXISTS classic_floor (kind TEXT NOT NULL, id INTEGER NOT NULL, floor INTEGER NOT NULL, name TEXT,
                                          PRIMARY KEY (kind, id)) WITHOUT ROWID;
-- 2026-11-27: an NPC with one spawn that walks a route (MovementType 2): where it stands and its route's points in
-- order, "x,y;x,y" in world yards (the arrow looks along it; questdb puts them on the map where the quest data has none)
CREATE TABLE IF NOT EXISTS classic_walk (npc INTEGER PRIMARY KEY, map INTEGER NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
                                         pts TEXT NOT NULL, name TEXT);
-- every NPC with one spawn: where it stands (questdb lines the quest data's map coordinates up with world yards by them)
CREATE TABLE IF NOT EXISTS classic_spawn1 (npc INTEGER PRIMARY KEY, map INTEGER NOT NULL, x REAL NOT NULL, y REAL NOT NULL);
"""


def _rows(values: str):
    """Tuples of a MySQL INSERT ... VALUES (...),(...); body: numbers and quoted strings with backslash escapes."""
    i, n = 0, len(values)
    while i < n:
        if values[i] != "(":
            i += 1
            continue
        i += 1
        row, cur, quoted = [], [], False
        while i < n:
            c = values[i]
            if quoted:
                if c == "\\" and i + 1 < n:
                    cur.append(values[i + 1]); i += 2; continue
                if c == "'":
                    if i + 1 < n and values[i + 1] == "'":
                        cur.append("'"); i += 2; continue
                    quoted = False; i += 1; continue
                cur.append(c); i += 1; continue
            if c == "'":
                quoted = True; i += 1; continue
            if c in ",)":
                row.append("".join(cur).strip())
                cur = []
                i += 1
                if c == ")":
                    break
                continue
            cur.append(c); i += 1
        yield row


def _read(path: Path, tables: set) -> tuple[dict, dict]:
    """{table: [rows]}, {table: [column names]} for the tables wanted."""
    cols, data, cur = {}, {t: [] for t in tables}, None
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"CREATE TABLE `(\w+)`", line)
            if m:
                cur = m.group(1) if m.group(1) in tables else None
                if cur:
                    cols[cur] = []
                continue
            if cur and line.lstrip().startswith("`"):
                cols[cur].append(line.strip().split("`")[1])
                continue
            if cur and line.startswith(")"):
                cur = None
                continue
            m = re.match(r"INSERT INTO `(\w+)`(?: \([^)]*\))? VALUES\s*(.*)", line)
            if m and m.group(1) in tables:
                data[m.group(1)].extend(_rows(m.group(2)))
    return data, cols


def _expected(entry: int, table: dict, refs: dict, depth: int = 0) -> dict:
    """{item: expected count per roll of this loot template}."""
    out = {}
    if depth > 4:
        return out
    groups = {}
    for r in table.get(entry, []):
        groups.setdefault(r[2], []).append(r)
    for gid, rows in groups.items():
        if gid == 0:
            probs = [(r, r[1]) for r in rows]
        else:
            explicit = [r for r in rows if r[1] > 0]
            equal = [r for r in rows if r[1] == 0]
            rest = max(0.0, 100.0 - sum(r[1] for r in explicit))
            probs = [(r, r[1]) for r in explicit] + [(r, rest / len(equal)) for r in equal] if equal else [(r, r[1]) for r in explicit]
        for (item, chance, _g, mincount, maxcount), p in probs:
            if p <= 0:
                continue   # a quest drop (negative chance) or nothing left in the group
            if mincount < 0:   # a reference: rolled maxcount times
                sub = _expected(-mincount, refs, refs, depth + 1)
                for i, q in sub.items():
                    out[i] = out.get(i, 0.0) + p / 100 * max(maxcount, 1) * q
            else:
                out[item] = out.get(item, 0.0) + p / 100 * (mincount + maxcount) / 2
    return out


from .questnotes import NOTE_TABLES, derive as derive_notes   # noqa: E402  (the quest notes, from the same read)


def dump_path() -> Path | None:
    files = sorted(DUMP_DIR.glob("ClassicDB_*.sql.gz")) if DUMP_DIR.exists() else []
    return files[-1] if files else None


def ensure(con) -> bool:
    """Import the dump once (or when a newer one is in data/cmangos). True if Classic data is available."""
    con.executescript(SCHEMA)
    path = dump_path()
    if not path:
        return con.execute("SELECT COUNT(*) FROM classic_drops").fetchone()[0] > 0
    have = con.execute("SELECT v FROM classic_meta WHERE k='dump'").fetchone()
    if have and have[0] == f"{path.name} v{VERSION}":
        return True
    con.execute("DROP TABLE IF EXISTS classic_npc")   # the import's own columns may have changed
    con.execute("DROP TABLE IF EXISTS classic_quests")
    con.execute("DROP TABLE IF EXISTS classic_trainer_learn")
    con.executescript(SCHEMA)
    data, cols = _read(path, {"creature_template", "creature_loot_template", "reference_loot_template", "quest_template",
                              "skinning_loot_template",
                              "item_template", "npc_trainer", "npc_trainer_template", "npc_vendor", "npc_vendor_template",
                              *EVENT_TABLES, "spell_chain", *PLACE_TABLES, *NOTE_TABLES})
    it = cols.get("item_template") or []
    ii = {c: it.index(c) for c in ("entry", "SellPrice", "Quality", "class", "bonding")} if it else {}
    con.execute("DELETE FROM classic_items")
    if ii:
        con.executemany("INSERT OR REPLACE INTO classic_items VALUES (?,?,?,?,?)",
                        [(int(r[ii["entry"]]), int(r[ii["SellPrice"]]), int(r[ii["Quality"]]), int(r[ii["class"]]), int(r[ii["bonding"]]))
                         for r in data["item_template"]])
    ct = cols["creature_template"]
    ix = {c: ct.index(c) for c in ("Entry", "Name", "MinLevel", "MaxLevel", "Rank", "MinLootGold", "MaxLootGold", "LootId",
                                   "CreatureType")}

    def loot(rows):
        t = {}
        for r in rows:
            # entry, item, chance, groupid, mincountOrRef, maxcount
            t.setdefault(int(r[0]), []).append((int(r[1]), float(r[2]), int(r[3]), int(r[4]), int(r[5])))
        return t
    creature, refs = loot(data["creature_loot_template"]), loot(data["reference_loot_template"])
    con.execute("DELETE FROM classic_npc")
    con.execute("DELETE FROM classic_drops")
    npcs, drops = [], []
    for r in data["creature_template"]:
        npc = int(r[ix["Entry"]])
        coin = (int(r[ix["MinLootGold"]]) + int(r[ix["MaxLootGold"]])) / 2
        npcs.append((npc, r[ix["Name"]], int(r[ix["MinLevel"]]), int(r[ix["MaxLevel"]]), int(r[ix["Rank"]]), coin,
                     int(r[ix["CreatureType"]])))
        lid = int(r[ix["LootId"]])
        if lid:
            for item, q in _expected(lid, creature, refs).items():
                if q >= MIN_PER_KILL:
                    drops.append((npc, item, round(q, 5)))
    con.executemany("INSERT OR REPLACE INTO classic_npc VALUES (?,?,?,?,?,?,?)", npcs)
    con.executemany("INSERT OR REPLACE INTO classic_drops VALUES (?,?,?)", drops)
    # quest items: who drops them, and how often (for players on the quest)
    by_loot = {}
    for r in data["creature_template"]:
        if int(r[ix["LootId"]]):
            by_loot.setdefault(int(r[ix["LootId"]]), []).append(int(r[ix["Entry"]]))
    qdrops = {}
    for entry, rows in creature.items():
        for item, chance, _g, mincount, _m in rows:
            if chance < 0 and mincount > 0:
                for npc in by_loot.get(entry, []):
                    qdrops[(item, npc)] = max(qdrops.get((item, npc), 0.0), -chance)
    # skinned items: the lowest level of the mobs that give each one
    skin_level = {}
    if "SkinningLootId" in ct and data.get("skinning_loot_template"):
        by_skin = {}
        for r in data["creature_template"]:
            sid = int(r[ct.index("SkinningLootId")])
            if sid:
                lv = int(r[ix["MinLevel"]])
                by_skin[sid] = min(by_skin.get(sid, lv), lv)
        # cloth isn't a skinning result, though Classic's table has one (Wool Cloth from Sheep; 2026-11-23)
        # (by name: 1.12 files all trade goods, leather and cloth alike, under subclass 0)
        cloth = set()
        if it and "name" in it:
            ni, ei = it.index("name"), it.index("entry")
            cloth = {int(r[ei]) for r in data["item_template"] if str(r[ni]).strip("'\"").lower().endswith("cloth")}
        for r in data["skinning_loot_template"]:
            entry, item = int(r[0]), int(r[1])
            if entry in by_skin and item > 0 and item not in cloth:
                skin_level[item] = min(skin_level.get(item, by_skin[entry]), by_skin[entry])
    con.execute("DELETE FROM classic_skin")
    con.executemany("INSERT OR REPLACE INTO classic_skin VALUES (?,?)", sorted(skin_level.items()))
    con.execute("DELETE FROM classic_quest_drops")
    con.executemany("INSERT INTO classic_quest_drops VALUES (?,?,?)", [(i, n, c) for (i, n), c in qdrops.items()])
    import json
    qt = cols.get("quest_template") or []
    qi = {c: qt.index(c) for c in qt}

    def pairs(r, ids, counts):
        out = []
        for a, b in zip(ids, counts):
            i, n = int(r[qi[a]]), int(r[qi[b]])
            if i > 0 and n > 0:
                out.append([i, n])
        return out
    quests = []
    for r in (data.get("quest_template") or []) if qi else []:
        mx = int(r[qi["RewMoneyMaxLevel"]])
        quests.append((int(r[qi["entry"]]), r[qi["Title"]], int(r[qi["QuestLevel"]]), int(r[qi["MinLevel"]]),
                       int(r[qi["RequiredRaces"]]), int(r[qi["ZoneOrSort"]]), max(0, int(r[qi["RewOrReqMoney"]])),
                       int(mx * XP_PER_MAX_MONEY) if mx > 0 else 0,
                       json.dumps(pairs(r, [f"RewChoiceItemId{k}" for k in range(1, 7)], [f"RewChoiceItemCount{k}" for k in range(1, 7)])),
                       json.dumps(pairs(r, [f"RewItemId{k}" for k in range(1, 5)], [f"RewItemCount{k}" for k in range(1, 5)])),
                       json.dumps(pairs(r, [f"ReqCreatureOrGOId{k}" for k in range(1, 5)], [f"ReqCreatureOrGOCount{k}" for k in range(1, 5)])),
                       json.dumps(pairs(r, [f"ReqItemId{k}" for k in range(1, 5)], [f"ReqItemCount{k}" for k in range(1, 5)])),
                       int(r[qi["Type"]]) if "Type" in qi else 0,   # 1 group (elite), 41 PvP, 62 raid, 81 dungeon
                       int(r[qi["SuggestedPlayers"]]) if "SuggestedPlayers" in qi else 0,
                       # RequiredClasses (bit 2^(class id - 1), 0 any) and RequiredSkill/Value (a profession and its rank)
                       *(int(r[qi[c]]) if c in qi else 0 for c in ("RequiredClasses", "RequiredSkill", "RequiredSkillValue")),
                       # the time limit in seconds (0: none), the guide's timed quests (2026-11-23)
                       int(r[qi["LimitTime"]]) if "LimitTime" in qi else 0))
    con.execute("DELETE FROM classic_quests")
    con.executemany("INSERT OR REPLACE INTO classic_quests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", quests)
    _trainers_vendors(con, data, cols)
    con.execute("DELETE FROM classic_quest_events")
    con.executemany("INSERT OR IGNORE INTO classic_quest_events VALUES (?,?)", sorted(quest_events(data, cols)))
    _places(con, data, cols)
    con.execute("DELETE FROM classic_quest_notes")
    con.executemany("INSERT OR REPLACE INTO classic_quest_notes VALUES (?,?,?)",
                    [(q, i, n) for q, ns in derive_notes(data, cols).items() for i, n in enumerate(ns)])
    con.execute("INSERT OR REPLACE INTO classic_meta VALUES ('dump', ?)", (f"{path.name} v{VERSION}",))
    con.commit()
    return True


PLACE_TABLES = ("gameobject_template", "creature_movement", "creature_movement_template")
WALK_MIN_YARDS = 15.0    # a route that spans less than this isn't walking anywhere (an NPC pacing by its stall)


def walks(data: dict, cols: dict) -> dict:
    """{npc: (map, x, y, [(x, y), ...])}: the NPCs with one spawn that walk a route (MovementType 2), where they stand
    and the route's points in order (the spawn's own waypoints, else its kind's), spanning WALK_MIN_YARDS or more"""
    def ix(table, *names):
        cs = cols.get(table) or []
        return [cs.index(n) for n in names] if all(n in cs for n in names) else None
    ci = ix("creature", "guid", "id", "map", "position_x", "position_y", "MovementType")
    if not ci:
        return {}
    spawns = {}
    for r in data.get("creature") or ():
        spawns.setdefault(int(r[ci[1]]), []).append(r)
    by_guid, by_entry = {}, {}
    mi = ix("creature_movement", "Id", "Point", "PositionX", "PositionY")
    for r in data.get("creature_movement") or () if mi else ():
        by_guid.setdefault(int(r[mi[0]]), []).append((int(r[mi[1]]), float(r[mi[2]]), float(r[mi[3]])))
    ti = ix("creature_movement_template", "Entry", "PathId", "Point", "PositionX", "PositionY")
    for r in data.get("creature_movement_template") or () if ti else ():
        if int(r[ti[1]]) == 0:   # (its usual route; other path ids are scripts': an escort's, an event's)
            by_entry.setdefault(int(r[ti[0]]), []).append((int(r[ti[2]]), float(r[ti[3]]), float(r[ti[4]])))
    out = {}
    for e, rows in spawns.items():
        if len(rows) != 1 or int(rows[0][ci[5]]) != 2:
            continue
        r = rows[0]
        pts = by_guid.get(int(r[ci[0]])) or by_entry.get(e)
        if not pts or len(pts) < 2:
            continue
        pts = [(x, y) for _, x, y in sorted(pts)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(max(xs) - min(xs), max(ys) - min(ys)) < WALK_MIN_YARDS:
            continue
        out[e] = (int(r[ci[2]]), float(r[ci[3]]), float(r[ci[4]]), pts)
    return out


def _places(con, data: dict, cols: dict) -> None:
    """classic_floor (wowgold.floors), classic_walk (walks) and classic_spawn1 from the dump"""
    from . import floors as F
    ct = cols.get("creature_template") or []
    names = {"n": {int(r[ct.index("Entry")]): r[ct.index("Name")] for r in data.get("creature_template") or ()} if "Name" in ct else {}}
    gt = cols.get("gameobject_template") or []
    names["o"] = {int(r[gt.index("entry")]): r[gt.index("name")] for r in data.get("gameobject_template") or ()} if "name" in gt else {}
    con.execute("DELETE FROM classic_floor")
    con.executemany("INSERT OR REPLACE INTO classic_floor VALUES (?,?,?,?)",
                    [(k, i, f, names.get(k, {}).get(i)) for (k, i), f in
                     sorted(F.floors(F.all_spawns(data, cols), F.ground_points(data, cols)).items())])
    con.execute("DELETE FROM classic_walk")
    con.executemany("INSERT OR REPLACE INTO classic_walk VALUES (?,?,?,?,?,?)",
                    [(e, m, x, y, ";".join(f"{a:.1f},{b:.1f}" for a, b in pts), names["n"].get(e))
                     for e, (m, x, y, pts) in sorted(walks(data, cols).items())])
    cs = cols.get("creature") or []
    one = {}
    if all(n in cs for n in ("id", "map", "position_x", "position_y")):
        i = [cs.index(n) for n in ("id", "map", "position_x", "position_y")]
        for r in data.get("creature") or ():
            one.setdefault(int(r[i[0]]), []).append((int(r[i[1]]), float(r[i[2]]), float(r[i[3]])))
    con.execute("DELETE FROM classic_spawn1")
    con.executemany("INSERT OR REPLACE INTO classic_spawn1 VALUES (?,?,?,?)",
                    [(e, *v[0]) for e, v in sorted(one.items()) if len(v) == 1])


EVENT_TABLES = ("game_event", "game_event_quest", "game_event_creature", "game_event_gameobject", "creature", "gameobject",
                "creature_questrelation", "gameobject_questrelation")


def quest_events(data: dict, cols: dict) -> set:
    """{(quest, event name)}: the quests on an event's own list, and those whose giver (NPC or object) only stands while an
    event is on (every spawn of it is one the event adds; a negative event in game_event_creature removes a spawn)."""
    def col(table, *names):
        cs = cols.get(table) or []
        if not all(n in cs for n in names):
            return []
        ii = [cs.index(n) for n in names]
        return [tuple(int(r[i]) if r[i].lstrip("-").isdigit() else r[i] for i in ii) for r in data.get(table) or []]
    name = {e: d for e, d in col("game_event", "entry", "description")}
    out = {(q, name[e]) for q, e in col("game_event_quest", "quest", "event") if e in name}
    for spawns, adds, givers in (("creature", "game_event_creature", "creature_questrelation"),
                                 ("gameobject", "game_event_gameobject", "gameobject_questrelation")):
        of = dict(col(spawns, "guid", "id"))
        added, always = {}, set()
        by_event = {}
        for g, e in col(adds, "guid", "event"):
            by_event.setdefault(g, set()).add(e)
        for g, i in of.items():
            evs = {e for e in by_event.get(g, ()) if e > 0}
            if evs:
                added.setdefault(i, set()).update(evs)
            else:
                always.add(i)
        for i, q in col(givers, "id", "quest"):
            if i not in always:
                out |= {(q, name[e]) for e in added.get(i, ()) if e in name}
    return out


def _trainers_vendors(con, data: dict, cols: dict) -> None:
    """classic_trainer: per class, each spell its class trainers teach (the cheapest listing), from npc_trainer rows on the
    trainer and on its TrainerTemplateId. classic_vendor: each vendor's items, its own and its VendorTemplateId's."""
    ct = cols["creature_template"]
    ix = {c: ct.index(c) for c in ("Entry", "TrainerType", "TrainerClass", "TrainerTemplateId", "VendorTemplateId") if c in ct}
    if len(ix) < 5:
        return

    def by_entry(table, fields):
        cs = cols.get(table) or []
        if not cs:
            return {}
        ii = [cs.index(f) for f in fields]
        out = {}
        for r in data.get(table) or []:
            out.setdefault(int(r[cs.index("entry")]), []).append(tuple(int(r[i]) for i in ii))
        return out
    tr = by_entry("npc_trainer", ("spell", "spellcost", "reqlevel"))
    trt = by_entry("npc_trainer_template", ("spell", "spellcost", "reqlevel"))
    vd = by_entry("npc_vendor", ("item", "maxcount", "incrtime"))
    vdt = by_entry("npc_vendor_template", ("item", "maxcount", "incrtime"))
    teach, sells = {}, {}
    for r in data["creature_template"]:
        npc = int(r[ix["Entry"]])
        cls = int(r[ix["TrainerClass"]])
        if int(r[ix["TrainerType"]]) == 0 and cls:            # a class trainer (type 0; 2 = profession trainers)
            for spell, cost, level in tr.get(npc, []) + trt.get(int(r[ix["TrainerTemplateId"]]), []):
                k = (cls, spell)
                if k not in teach or cost < teach[k][0]:
                    teach[k] = (cost, level)
        for item, mx, inc in vd.get(npc, []) + vdt.get(int(r[ix["VendorTemplateId"]]), []):
            sells[(npc, item)] = (mx, inc)
    con.execute("DELETE FROM classic_trainer")
    con.executemany("INSERT INTO classic_trainer VALUES (?,?,?,?)", [(c, s, v[0], v[1]) for (c, s), v in teach.items()])
    con.execute("DELETE FROM classic_vendor")
    con.executemany("INSERT INTO classic_vendor VALUES (?,?,?,?)", [(n, i, v[0], v[1]) for (n, i), v in sells.items()])
    con.execute("DELETE FROM classic_trainer_learn")
    path = dump_path()
    if path:
        sc = cols.get("spell_chain") or []
        first = {int(r[sc.index("spell_id")]): int(r[sc.index("first_spell")]) for r in data.get("spell_chain") or []} if sc else {}
        con.executemany("INSERT OR REPLACE INTO classic_trainer_learn VALUES (?,?,?,?,?)",
                        [(sp, *v, first.get(v[0]) or None) for sp, v in trainer_learns(path, {s for _, s in teach}).items()])


LEARN_SPELL = 36   # a spell effect: teaches the spell in EffectTriggerSpell


def trainer_learns(path: Path, spells: set) -> dict:
    """{trainer spell: (the spell it teaches, its name, its rank)} from spell_template, read row by row (it's ~22,000 rows
    of 150 columns: only the trainer spells and what they teach are kept)."""
    cols, want, out, names = [], set(spells), {}, {}
    rows = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        cur = False
        for line in f:
            if line.startswith("CREATE TABLE `spell_template`"):
                cur = True
                continue
            if cur and line.lstrip().startswith("`"):
                cols.append(line.strip().split("`")[1])
                continue
            if cur and line.startswith(")"):
                cur = False
                continue
            if line.startswith("INSERT INTO `spell_template`") and cols:
                ix = {c: cols.index(c) for c in ("Id", "SpellName", "Rank1", *(f"Effect{i}" for i in (1, 2, 3)),
                                                 *(f"EffectTriggerSpell{i}" for i in (1, 2, 3))) if c in cols}
                body = line.split("VALUES", 1)[1]
                for r in _rows(body):
                    try:
                        sid = int(r[ix["Id"]])
                    except (ValueError, IndexError, KeyError):
                        continue
                    rows[sid] = (r[ix["SpellName"]], r[ix["Rank1"]] if "Rank1" in ix else "",
                                 [(int(r[ix[f"Effect{i}"]]), int(r[ix[f"EffectTriggerSpell{i}"]])) for i in (1, 2, 3)
                                  if f"Effect{i}" in ix and f"EffectTriggerSpell{i}" in ix])
    for sp in want:
        r = rows.get(sp)
        if not r:
            continue
        learn = next((t for e, t in r[2] if e == LEARN_SPELL and t), None)
        if learn:
            name, rank = rows.get(learn, (r[0], r[1], []))[:2]
            out[sp] = (learn, name, rank)
    return out


SHARED_PRIOR = 20      # with other players' Forever kills (wowgold.share), Classic counts as this many kills of evidence


def rates(con, npc: int) -> dict:
    """{item: expected per kill} for one mob: the Classic estimate, blended with other players' Forever kills from the
    shared database when it has this mob ((shared x corpses + Classic x SHARED_PRIOR) / (corpses + SHARED_PRIOR))."""
    classic = {int(i): float(q) for i, q in con.execute("SELECT item, per_kill FROM classic_drops WHERE npc=?", (npc,))}
    from .share import CURRENT
    sh = (CURRENT.get("drops") or {}).get(str(npc))
    if not sh or not sh.get("corpses"):
        return classic
    n = float(sh["corpses"])
    items = {int(i): float(r) for i, r in (sh.get("items") or {}).items()}
    w = SHARED_PRIOR if classic else 0
    return {i: (items.get(i, 0.0) * n + classic.get(i, 0.0) * w) / (n + w) for i in set(items) | set(classic)
            if (items.get(i, 0.0) * n + classic.get(i, 0.0) * w) / (n + w) >= MIN_PER_KILL}


def coin(con, npc: int) -> float | None:
    r = con.execute("SELECT coin FROM classic_npc WHERE npc=?", (npc,)).fetchone()
    return float(r[0]) if r and r[0] else None
