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
import time
from pathlib import Path

def _dump_dir() -> Path:
    from .paths import project_root, resource_root
    own = project_root() / "data" / "cmangos"      # a newer dump you downloaded wins over the packaged one
    return own if own.is_dir() and any(own.glob("*.sql.gz")) else resource_root() / "data" / "cmangos"


DUMP_DIR = _dump_dir()
MIN_PER_KILL = 0.0005     # drops rarer than 1 in 2000 aren't kept
VERSION = 24              # bump when the import changes (24: no node's loot as a creature's, object_loot, and what each mob's skin gives, classic_skins; 23: what each item is, classic_item_facts; 22: the ranks each profession trainer teaches, classic_prof_rank; 21: what an object summons, classic_summon; 20: the NPCs with pickpocket loot, classic_pickpocket; 19: the gathering nodes and how often each is up, classic_node; 18: an id 0 spawn's objects too, object_entries; 17: an id 0 spawn's creatures, spawn_entries; 16: quest notes, wowgold.questnotes; 15: downstairs and upstairs, and the routes NPCs walk; 11: a quest's time limit, the guide's timed quests; 12: the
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
-- what one skin of a mob gives, on average (2026-12-23: a spider, which can't be skinned, was a farm to "kill and skin")
CREATE TABLE IF NOT EXISTS classic_skins (npc INTEGER NOT NULL, item INTEGER NOT NULL, per_skin REAL NOT NULL,
                                          PRIMARY KEY (npc, item)) WITHOUT ROWID;
-- quests: gold, XP, item rewards (JSON), what they make you kill and collect (JSON [[id, count]])
CREATE TABLE IF NOT EXISTS classic_quests (quest INTEGER PRIMARY KEY, title TEXT, level INTEGER, min INTEGER, races INTEGER,
                                           zone INTEGER, money INTEGER, xp INTEGER, choice TEXT, fixed TEXT, kills TEXT, items TEXT,
                                           qtype INTEGER, players INTEGER, classes INTEGER, skill INTEGER, skillv INTEGER,
                                           timer INTEGER);
-- quest items dropped by mobs (negative chances in the loot tables: only for players on the quest)
-- items: what a vendor pays, and whether it binds when picked up (bonding 1): quest reward gear that binds only vendors
CREATE TABLE IF NOT EXISTS classic_items (item INTEGER PRIMARY KEY, sell INTEGER, quality INTEGER, class INTEGER, bonding INTEGER);
-- 2026-12-22: name, kind, level and vendor prices, for players without Blizzard API keys (wowgold.itemfacts; buy: for one)
CREATE TABLE IF NOT EXISTS classic_item_facts (item INTEGER PRIMARY KEY, name TEXT, quality INTEGER, class INTEGER,
    subclass INTEGER, level INTEGER, req INTEGER, stack INTEGER, buy INTEGER, sell INTEGER);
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
-- the profession ranks each profession trainer teaches ("Expert", ...): a trainer's title isn't it (Karn Stonehoof,
-- "Expert Blacksmith", teaches up to Journeyman; 2026-12-14, the owner: "Karn doesn't teach expert")
CREATE TABLE IF NOT EXISTS classic_prof_rank (npc INTEGER NOT NULL, prof TEXT NOT NULL, rank TEXT NOT NULL,
                                              PRIMARY KEY (npc, prof, rank)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS classic_quest_events (quest INTEGER NOT NULL, event TEXT NOT NULL, PRIMARY KEY (quest, event)) WITHOUT ROWID;
-- what a quest needs that its objectives don't say (wowgold.questnotes, 2026-12-01): one note a row, in order
CREATE TABLE IF NOT EXISTS classic_quest_notes (quest INTEGER NOT NULL, n INTEGER NOT NULL, note TEXT NOT NULL,
                                                PRIMARY KEY (quest, n)) WITHOUT ROWID;
-- a creature with no spawn of its own that using an object summons (wowgold.questnotes.summon_objects, 2026-12-08):
-- Goggeroc by the Resonite Cask; the guide says use the object, and points at it
CREATE TABLE IF NOT EXISTS classic_summon (npc INTEGER NOT NULL, go INTEGER NOT NULL, PRIMARY KEY (npc, go)) WITHOUT ROWID;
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
-- 2026-12-08 (where to gather): each gathering node spawn (a vein's, a herb's) and the share of the time it's up as that
-- node (node_spawns: its object's share of the spawn times its pools'), where it stands in world yards
CREATE TABLE IF NOT EXISTS classic_node (guid INTEGER NOT NULL, name TEXT NOT NULL, map INTEGER NOT NULL, x REAL NOT NULL,
                                         y REAL NOT NULL, up REAL NOT NULL, PRIMARY KEY (guid, name)) WITHOUT ROWID;
-- 2026-12-08 (a rogue's "Pick Pocket first", Pickpocket.lua): the NPCs Classic gives pickpocket loot (PickpocketLootId)
CREATE TABLE IF NOT EXISTS classic_pickpocket (npc INTEGER PRIMARY KEY);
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


MIX_RATE, MIX_OBJECT = 0.1, 0.3   # object_loot: an item this often from the creature, and from the object of its number


def object_loot(data: dict, cols: dict) -> dict:
    """{number: {item}} what each node, herb or chest gives at least MIX_OBJECT of the time. In the dump a creature
    with the same number as one of these has its loot mixed in: "Sickly Refugee" (2054, a Tin Vein's number) dropped Tin
    Ore 99% of the time, a Dark Strand Cultist (3725) Silverleaf, and a hunter was sent to farm the first for ore
    (2026-12-23, the advice review)"""
    gt = cols.get("gameobject_template") or []
    if not {"entry", "type", "data1"} <= set(gt) or not data.get("gameobject_loot_template"):
        return {}
    e, t, lid = (gt.index(c) for c in ("entry", "type", "data1"))
    rows = {}
    for r in data["gameobject_loot_template"]:   # (entry, item, chance; its references aside)
        if len(r) > 4 and int(r[4]) > 0 and float(r[2]) >= 100 * MIX_OBJECT:
            rows.setdefault(int(r[0]), set()).add(int(r[1]))
    return {int(r[e]): rows[int(r[lid])] for r in data.get("gameobject_template", []) if int(r[t]) == 3 and int(r[lid]) in rows}


XP_ROUNDING = 0.02   # the game's own XP table is rounded: a quest it has at 970 paid 975, Classic's figure to the point


def forever_quests(con, rows: dict | None = None) -> int:
    """WoW Forever's own quest facts over Classic's in classic_quests (wowgold.forever_quests_data, read from the game by
    tools/forever_quests.py; 2026-12-23, the owner: "can we get the same kind of data but pulled from forever?": Battle of
    Hillsbrad takes 10, 8 and 4 kills, not 8, 4 and 2, and Stone Tokens pays 35s, not 30s). Who may take it stays as it
    was: the game's cache isn't read for that. A quest Classic hasn't is added with no zone, so what a quest pays is known
    and no list by zone or side has it. Once for each reading; how many quests were set."""
    import hashlib
    import json
    if rows is None:
        try:
            from .forever_quests_data import QUESTS as rows
        except ImportError:
            return 0
    key = hashlib.sha1(repr(sorted(rows.items())).encode()).hexdigest()[:16]
    if con.execute("SELECT 1 FROM classic_meta WHERE k='forever' AND v=?", (key,)).fetchone():
        return 0
    have = {int(q): (lv, xp) for q, lv, xp in con.execute("SELECT quest, level, xp FROM classic_quests")}
    for q, (level, mn, money, xp, choice, fixed, kills, items) in rows.items():
        lists = [json.dumps([list(p) for p in x]) for x in (choice, fixed, kills, items)]
        if q not in have:
            con.execute("INSERT INTO classic_quests (quest, title, level, min, races, zone, money, xp, choice, fixed, kills, items, "
                        "qtype, players, classes, skill, skillv, timer) VALUES (?,'',?,?,0,0,?,?,?,?,?,?,0,0,0,0,0,0)",
                        (q, level, mn, money, xp, *lists))
            continue
        old = have[q][1] or 0
        if abs(xp - old) <= XP_ROUNDING * old or level <= 0:   # (level -1: as high as yours; its XP isn't one number)
            xp = old
        # (what it asks for: only where the reading has some. An objective that's a place or a talk isn't in the lists)
        con.execute("UPDATE classic_quests SET level=?, min=?, money=?, xp=?, choice=?, fixed=? WHERE quest=?",
                    (level if level > 0 else have[q][0], mn, money, xp, lists[0], lists[1], q))
        if kills or items:
            con.execute("UPDATE classic_quests SET kills=?, items=? WHERE quest=?", (lists[2], lists[3], q))
    con.execute("INSERT OR REPLACE INTO classic_meta VALUES ('forever', ?)", (key,))
    con.commit()
    return len(rows)


def ensure(con) -> bool:
    """Import the dump once (or when a newer one is in data/cmangos), with Forever's own quest facts over it. True if
    Classic data is available."""
    ok = _ensure(con)
    if ok:
        forever_quests(con)
    return ok


def _ensure(con) -> bool:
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
                              *EVENT_TABLES, "spell_chain", *PLACE_TABLES, *NOTE_TABLES, *NODE_TABLES})
    it = cols.get("item_template") or []
    ii = {c: it.index(c) for c in ("entry", "SellPrice", "Quality", "class", "bonding")} if it else {}
    con.execute("DELETE FROM classic_items")
    if ii:
        con.executemany("INSERT OR REPLACE INTO classic_items VALUES (?,?,?,?,?)",
                        [(int(r[ii["entry"]]), int(r[ii["SellPrice"]]), int(r[ii["Quality"]]), int(r[ii["class"]]), int(r[ii["bonding"]]))
                         for r in data["item_template"]])
        fi = [it.index(c) for c in ("entry", "name", "Quality", "class", "subclass", "ItemLevel", "RequiredLevel", "stackable",
                                    "BuyPrice", "BuyCount", "SellPrice")]
        con.execute("DELETE FROM classic_item_facts")
        con.executemany("INSERT OR REPLACE INTO classic_item_facts VALUES (?,?,?,?,?,?,?,?,?,?)", (
            (n[0], name, *n[1:7], round(n[7] / max(n[8], 1)), n[9]) for name, n in (
                (r[fi[1]], [int(r[j]) for j in (fi[0], *fi[2:])]) for r in data["item_template"])))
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
    npcs, drops, mixed = [], [], object_loot(data, cols)
    for r in data["creature_template"]:
        npc = int(r[ix["Entry"]])
        coin = (int(r[ix["MinLootGold"]]) + int(r[ix["MaxLootGold"]])) / 2
        npcs.append((npc, r[ix["Name"]], int(r[ix["MinLevel"]]), int(r[ix["MaxLevel"]]), int(r[ix["Rank"]]), coin,
                     int(r[ix["CreatureType"]])))
        lid = int(r[ix["LootId"]])
        if lid:
            for item, q in _expected(lid, creature, refs).items():
                if q >= MIN_PER_KILL and not (q >= MIX_RATE and item in mixed.get(npc, ())):
                    drops.append((npc, item, round(q, 5)))
    con.executemany("INSERT OR REPLACE INTO classic_npc VALUES (?,?,?,?,?,?,?)", npcs)
    con.execute("DELETE FROM classic_pickpocket")
    if "PickpocketLootId" in ct:   # (VERSION 19)
        pi = ct.index("PickpocketLootId")
        con.executemany("INSERT OR REPLACE INTO classic_pickpocket VALUES (?)",
                        [(int(r[ix["Entry"]]),) for r in data["creature_template"] if int(r[pi] or 0)])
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
    # skinned items: the lowest level of the mobs that give each one, and what a skin of each mob gives
    skin_level = {}
    con.execute("DELETE FROM classic_skins")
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
        skins, table = {}, loot(data["skinning_loot_template"])
        for sid in by_skin:
            skins[sid] = {i: q for i, q in _expected(sid, table, refs).items() if i not in cloth and q >= MIN_PER_KILL}
        con.executemany("INSERT OR REPLACE INTO classic_skins VALUES (?,?,?)",
                        [(int(r[ix["Entry"]]), i, round(q, 4)) for r in data["creature_template"]
                         for i, q in skins.get(int(r[ct.index("SkinningLootId")]), {}).items()])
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
    con.execute("DELETE FROM classic_node")
    con.executemany("INSERT OR REPLACE INTO classic_node VALUES (?,?,?,?,?,?)", node_spawns(data, cols))
    con.execute("DELETE FROM classic_quest_notes")
    con.executemany("INSERT OR REPLACE INTO classic_quest_notes VALUES (?,?,?)",
                    [(q, i, n) for q, ns in derive_notes(data, cols).items() for i, n in enumerate(ns)])
    from .questnotes import summon_objects
    con.execute("DELETE FROM classic_summon")
    con.executemany("INSERT OR IGNORE INTO classic_summon VALUES (?,?)",
                    [(n, g) for n, gs in summon_objects(data, cols).items() for g in gs])
    con.execute("DELETE FROM classic_meta WHERE k='forever'")   # (a new import: Forever's facts go over it again)
    con.execute("INSERT OR REPLACE INTO classic_meta VALUES ('dump', ?)", (f"{path.name} v{VERSION}",))
    # (when: what's kept from this import knows it's this one, gamedata.gather_nodes)
    con.execute("INSERT OR REPLACE INTO classic_meta VALUES ('imported', ?)", (str(time.time_ns()),))
    con.commit()
    return True


# 2026-12-07: a spawn's creature. A creature row whose id is 0 has no creature of its own: the game picks one when it
# spawns, from creature_spawn_entry (that spawn's list, each as likely) or else from its spawn group's
# (spawn_group_spawn -> spawn_group_entry: the entries' Chance percents, the zero-chance ones sharing what's left equally,
# as a loot group's). A spawn group with a MaxCount under its spawns has only MaxCount of them up at once (Hogger's 6
# spots, 1 Hogger; a rare's), so each of its spawns stands MaxCount / spawns of the time, an own-id spawn's too. Every
# reader of the dump's creature spawns goes through spawn_entries (2026-12-07: killtime had counted the Stockade's mobs as
# 28 of its 105; 1,797 open-world spawns, 1,763 by their shares, 3%, were missing from its tables the same way). Spawn
# groups of gameobjects (spawn_group.Type 1) are left out: their Guid is a gameobject's (creature spawns sharing a guid
# with ore nodes in Silithus and Tanaris had come out as a Truesilver Deposit, an Iron Deposit).
# Gameobjects by the same rule (2026-12-07, object_entries: gameobject_spawn_entry and the Type 1 groups): 3,614 of the
# dump's 47,827 object spawns have id 0, every one resolved by one or the other (ore and herb nodes, chests and supply
# crates, fishing schools, quest objects: the Plaguelands' Plaguebloom, the Sunken Temple's Atal'ai Artifacts, Felwood's
# Warpwood Pods). Pools (pool_gameobject, pool_template.max_limit: how many of a pool's nodes are up at once): pool_up,
# 2026-12-08, for the gathering nodes (node_spawns); the other readers of objects want where they stand, not how many.
SPAWN_TABLES = ("creature", "creature_spawn_entry", "spawn_group", "spawn_group_spawn", "spawn_group_entry")
OBJECT_SPAWN_TABLES = ("gameobject", "gameobject_spawn_entry", "spawn_group", "spawn_group_spawn", "spawn_group_entry")
GROUP_OF_CREATURES = 0   # (spawn_group.Type: 0 creatures, 1 gameobjects)
GROUP_OF_OBJECTS = 1
# kind: (its spawn table, its spawn entry table, its spawn groups' Type, the Type a group with no spawn_group row is
# taken as: a creature group's, as before the table was read; never an object group's)
_SPAWN_KINDS = {"creature": ("creature", "creature_spawn_entry", GROUP_OF_CREATURES, GROUP_OF_CREATURES),
                "gameobject": ("gameobject", "gameobject_spawn_entry", GROUP_OF_OBJECTS, None)}


def spawn_entries(data: dict, cols: dict, kind: str = "creature") -> dict[int, tuple[tuple[int, float], ...]]:
    """{creature guid: ((creature entry, share), ...)} for every spawn in the dump's creature table: an own-id spawn its
    id; an id 0 spawn the creatures its creature_spawn_entry or spawn group picks from, each with its share; times the
    share of the time it's up when its spawn group caps how many are (MaxCount). A spawn that resolves to nothing: ().
    kind "gameobject": the same for the gameobject table (object_entries)."""
    table, listing, gtype, unknown = _SPAWN_KINDS[kind]

    def rows(t, *names):   # (a name ending "?" may be missing: 0)
        cs = cols.get(t) or []
        if not all(n.rstrip("?") in cs for n in names if not n.endswith("?")):
            return []
        ii = [cs.index(n.rstrip("?")) if n.rstrip("?") in cs else None for n in names]
        return [tuple(r[i] if i is not None else 0 for i in ii) for r in data.get(t) or ()]

    def num(v) -> int:
        try:
            return int(float(v or 0))
        except ValueError:
            return 0
    kinds = {num(i): (num(t), num(m)) for i, t, m in rows("spawn_group", "Id", "Type?", "MaxCount?")}
    own = {num(g): num(e) for g, e in rows(table, "guid", "id")}

    def of_kind(gid) -> bool:   # (a group of this kind's spawns: _SPAWN_KINDS)
        return kinds.get(gid, (unknown, 0))[0] == gtype
    group = {num(g): num(i) for i, g in rows("spawn_group_spawn", "Id", "Guid") if of_kind(num(i)) and num(g) in own}
    members: dict = {}
    for g, gid in group.items():
        members[gid] = members.get(gid, 0) + 1
    picks: dict = {}
    for i, e, c in rows("spawn_group_entry", "Id", "Entry", "Chance?"):
        if of_kind(num(i)):
            picks.setdefault(num(i), []).append((num(e), max(0, num(c))))
    listed: dict = {}
    for g, e in rows(listing, "guid", "entry"):
        listed.setdefault(num(g), []).append(num(e))

    def shares(es: list) -> tuple:   # [(entry, chance %)] -> ((entry, share), ...), the shares summing to 1
        fixed = sum(c for _, c in es)
        free = [e for e, c in es if not c]
        rest = max(0.0, 100.0 - fixed) / len(free) if free else 0.0
        got = [(e, float(c) if c else rest) for e, c in es]
        tot = sum(w for _, w in got)
        if tot <= 0:   # (every chance spent by the fixed ones, the free ones get none: share them all alike)
            got, tot = [(e, 1.0) for e, _ in es], float(len(es))
        out: dict = {}
        for e, w in got:
            if w > 0:
                out[e] = out.get(e, 0.0) + w / tot
        return tuple(out.items())
    group_picks = {gid: shares(es) for gid, es in picks.items()}
    out = {}
    for g, e in own.items():
        gid = group.get(g)
        if e:
            es = ((e, 1.0),)
        elif g in listed:
            es = shares([(x, 0) for x in listed[g]])
        else:
            es = group_picks.get(gid, ()) if gid is not None else ()
        cap = kinds.get(gid, (0, 0))[1] if gid is not None else 0
        up = min(1.0, cap / members[gid]) if cap > 0 else 1.0
        out[g] = tuple((x, w * up) for x, w in es) if up < 1.0 else es
    return out


def object_entries(data: dict, cols: dict) -> dict[int, tuple[tuple[int, float], ...]]:
    """{gameobject guid: ((object entry, share), ...)}: spawn_entries' rule for the dump's gameobject table (an id 0
    spawn's gameobject_spawn_entry list, else its spawn group's: Type 1)"""
    return spawn_entries(data, cols, "gameobject")


def creature_spawns(data: dict, cols: dict, kind: str = "creature"):
    """(creature row, ((entry, share), ...)) for each row of the dump's creature table, as spawn_entries resolves it (a
    table read without its guid column: each row its own id). kind "gameobject": the gameobject table's rows"""
    table = _SPAWN_KINDS[kind][0]
    cs = cols.get(table) or []
    if "guid" in cs:
        gi, ent = cs.index("guid"), spawn_entries(data, cols, kind)
        for r in data.get(table) or ():
            yield r, ent.get(int(r[gi]), ())
    elif "id" in cs:
        ii = cs.index("id")
        for r in data.get(table) or ():
            yield r, (((int(r[ii]), 1.0),) if int(r[ii]) else ())


def spawn_counts(data: dict, cols: dict, maps=None) -> dict[int, float]:
    """{creature entry: its spawns, each by its share (spawn_entries)}, on the maps given (instance map ids; None: all)"""
    cs = cols.get("creature") or []
    if maps is not None and "map" not in cs:
        return {}
    mi = cs.index("map") if "map" in cs else None
    want = None if maps is None else {int(m) for m in maps}
    out: dict = {}
    for r, es in creature_spawns(data, cols):
        if want is not None and int(r[mi]) not in want:
            continue
        for e, w in es:
            out[e] = out.get(e, 0.0) + w
    return out


def spawn_places(data: dict, cols: dict, *fields: str, kind: str = "creature") -> dict[int, list[tuple]]:
    """{creature entry: [(share, the spawn row's fields...), ...]}: every spawn each creature can stand at (an id 0
    spawn under each of its creatures, with its share), the creature table's columns asked for (all present, else {}).
    kind "gameobject": each object's, from the gameobject table"""
    cs = cols.get(_SPAWN_KINDS[kind][0]) or []
    if not all(n in cs for n in fields):
        return {}
    fi = [cs.index(n) for n in fields]
    out: dict = {}
    for r, es in creature_spawns(data, cols, kind):
        for e, w in es:
            out.setdefault(e, []).append((w, *(r[i] for i in fi)))
    return out


# 2026-12-08: pools, how many of a set of spawns are up at once. A pool (pool_template) has members, spawns
# (pool_gameobject by guid, pool_gameobject_template every spawn of an object) or other pools (pool_pool: a mother pool's
# members are pools), and max_limit of them are up at once. A gathering spot is a pool of the nodes it can become (the
# Hinterlands' "multinodes": Mithril, Truesilver or a Gold Vein at one spot, one up), and an area a mother pool of its spots,
# some of them up at once. Questie lists a spot under every node it can become, so counting its spots made rare nodes look
# common (Silver Vein 2,032 spots to Tin's 1,518); the share of the time each spawn is up as each node (node_spawns) is
# what's there to gather. cmangos' rule (mangos-classic Pools/PoolManager.cpp): a pool of max_limit 1 rolls 0-100 once
# against its members' chances (a member wins when the roll is under its chance; several do: one of them at random), none
# winning: one of its no-chance members at random, else one of the chanced ones; max_limit over 1 takes that many of its
# members at random, chances aside (cmangos keeps them for max_limit 1 pools only); max_limit 0 none (the column's note says
# "no limit", but SpawnObject spawns max_limit less those up: none). A pool id with no pool_template row, under the
# highest one, is a pool of max_limit 0 (cmangos' default): 4 of the Eastern Plaguelands' Plaguebloom pools (191 spawns),
# 3 Mithril and Truesilver ones, never up in Classic; on Forever the quest data has them, so they count as Forever's own
# spots there (gamedata.expected_nodes). One over the highest isn't a pool (cmangos skips the row: up as any other).
POOL_TABLES = ("pool_template", "pool_gameobject", "pool_gameobject_template", "pool_pool")
NODE_TABLES = ("gameobject", "gameobject_template", *OBJECT_SPAWN_TABLES, *POOL_TABLES)


def pick_shares(members: list, limit: int) -> dict:
    """{member: the share of the time it's up} for a pool's members [(member, chance %), ...] at max_limit `limit`
    (cmangos' rule above)"""
    if not members:
        return {}
    if limit != 1:
        up = 0.0 if limit <= 0 else min(1.0, limit / len(members))
        return {k: up for k, _ in members}
    chanced = [(k, min(100.0, float(c))) for k, c in members if c > 0]
    plain = [k for k, c in members if c <= 0]
    out = {k: 0.0 for k, _ in members}
    if not chanced:
        for k in plain:
            out[k] += 1.0 / len(plain)
        return out
    cuts = sorted({0.0, 100.0, *(c for _, c in chanced)})
    miss = 0.0
    for a, b in zip(cuts, cuts[1:]):   # (a roll from a to b: the members whose chance is b or more win, one at random)
        win = [k for k, c in chanced if c >= b]
        if win:
            for k in win:
                out[k] += (b - a) / 100.0 / len(win)
        else:
            miss += (b - a) / 100.0
    rest = plain or [k for k, _ in chanced]
    for k in rest:
        out[k] += miss / len(rest)
    return out


def pool_up(data: dict, cols: dict) -> dict[int, float]:
    """{gameobject guid: the share of the time its pools have it up}: its share in its pool (pick_shares) times its pool's
    share in the pool above it, and so on up (pool_pool). A spawn in no pool isn't listed (up all the time)"""
    def rows(t, *names):
        cs = cols.get(t) or []
        if not all(n in cs for n in names):
            return []
        ii = [cs.index(n) for n in names]
        return [tuple(r[i] for i in ii) for r in data.get(t) or ()]

    def num(v) -> float:
        try:
            return float(v or 0)
        except ValueError:
            return 0.0
    limit = {int(num(e)): int(num(m)) for e, m in rows("pool_template", "entry", "max_limit")}
    top = max(limit, default=-1)
    members: dict = {}
    for g, p, c in rows("pool_gameobject", "guid", "pool_entry", "chance"):
        if 0 <= int(num(p)) <= top:
            members.setdefault(int(num(p)), {})[("g", int(num(g)))] = num(c)
    listed = {k[1] for ms in members.values() for k in ms}
    by_id: dict = {}
    for g, e in rows("gameobject", "guid", "id"):
        by_id.setdefault(int(num(e)), []).append(int(num(g)))
    for e, p, c in rows("pool_gameobject_template", "id", "pool_entry", "chance"):
        if 0 <= int(num(p)) <= top:
            for g in by_id.get(int(num(e)), ()):
                if g not in listed:   # (a spawn's own pool_gameobject row comes first)
                    members.setdefault(int(num(p)), {})[("g", g)] = num(c)
    mother = {}
    for p, m, c in rows("pool_pool", "pool_id", "mother_pool", "chance"):
        p, m = int(num(p)), int(num(m))
        if 0 <= p <= top and 0 <= m <= top and p != m:
            members.setdefault(m, {})[("p", p)] = num(c)
            mother[p] = m
    within = {p: pick_shares(list(ms.items()), limit.get(p, 0)) for p, ms in members.items()}
    active: dict = {}

    def on(p, depth=0) -> float:   # (the share of the time pool p is up: its mother's share of it, and so on)
        if p not in active:
            m = mother.get(p)
            active[p] = 1.0 if m is None or depth > 8 else within[m].get(("p", p), 0.0) * on(m, depth + 1)
        return active[p]
    out = {}
    for p, sh in within.items():
        for (kind, g), w in sh.items():
            if kind == "g":
                out[g] = w * on(p)
    return out


def node_spawns(data: dict, cols: dict, names=None) -> list[tuple]:
    """[(guid, node name, map, world x, world y, up), ...]: every spawn of a gathering node (gathering_ref's node_skills
    and MINING_NODES, Classic's names, or the names given) and the share of the time it's up as that node: the node's share of the spawn
    (object_entries: an id 0 spawn's list, its spawn group's cap) times its pools' (pool_up). A multinode spot's three
    spawns, one up at a time, come to one node between them. Spawns never up (a pool of max_limit 0) are left out"""
    if names is None:
        from .gathering_ref import MINING_NODES, node_skills
        names = set(node_skills()) | set(MINING_NODES)
    gt = cols.get("gameobject_template") or []
    cs = cols.get("gameobject") or []
    if not all(c in gt for c in ("entry", "name")) or not all(c in cs for c in ("guid", "map", "position_x", "position_y")):
        return []
    ei, ni = gt.index("entry"), gt.index("name")
    node = {int(r[ei]): r[ni] for r in data.get("gameobject_template") or () if r[ni] in names}
    gi, mi, xi, yi = (cs.index(c) for c in ("guid", "map", "position_x", "position_y"))
    pooled = pool_up(data, cols)
    out: dict = {}
    for r, es in creature_spawns(data, cols, "gameobject"):
        g = int(r[gi])
        for e, w in es:
            if e in node:
                k = (g, node[e])
                up = w * pooled.get(g, 1.0) + (out[k][5] if k in out else 0.0)
                out[k] = (g, node[e], int(r[mi]), float(r[xi]), float(r[yi]), up)
    return [v for _, v in sorted(out.items()) if v[5] > 0]   # (one never up isn't a spawn to gather)


PLACE_TABLES = ("gameobject_template", "creature_movement", "creature_movement_template", *SPAWN_TABLES,
                *OBJECT_SPAWN_TABLES)
WALK_MIN_YARDS = 15.0    # a route that spans less than this isn't walking anywhere (an NPC pacing by its stall)


def walks(data: dict, cols: dict) -> dict:
    """{npc: (map, x, y, [(x, y), ...])}: the NPCs with one spawn that walk a route (MovementType 2), where they stand
    and the route's points in order (the spawn's own waypoints, else its kind's), spanning WALK_MIN_YARDS or more"""
    def ix(table, *names):
        cs = cols.get(table) or []
        return [cs.index(n) for n in names] if all(n in cs for n in names) else None
    # (each creature's spawns, its id 0 ones too (spawn_entries): one with another spawn the game may put it at isn't one
    # spawn; one whose only spawn is shared with other creatures isn't always there)
    spawns = spawn_places(data, cols, "guid", "map", "position_x", "position_y", "MovementType")
    if not spawns:
        return {}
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
        if len(rows) != 1 or rows[0][0] < 1.0 or int(rows[0][5]) != 2:
            continue
        _, guid, m, x, y, _ = rows[0]
        pts = by_guid.get(int(guid)) or by_entry.get(e)
        if not pts or len(pts) < 2:
            continue
        pts = [(x, y) for _, x, y in sorted(pts)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(max(xs) - min(xs), max(ys) - min(ys)) < WALK_MIN_YARDS:
            continue
        out[e] = (int(m), float(x), float(y), pts)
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
    con.execute("DELETE FROM classic_spawn1")
    con.executemany("INSERT OR REPLACE INTO classic_spawn1 VALUES (?,?,?,?)",
                    [(e, *v) for e, v in sorted(spawn1(data, cols).items())])


def spawn1(data: dict, cols: dict) -> dict:
    """{npc: (map, x, y)}: every NPC with one spawn, always it (an id 0 spawn the game may put it at counts as another;
    one shared with other creatures isn't its alone)"""
    return {e: (int(v[0][1]), float(v[0][2]), float(v[0][3]))
            for e, v in spawn_places(data, cols, "map", "position_x", "position_y").items()
            if len(v) == 1 and v[0][0] >= 1.0}


EVENT_TABLES = ("game_event", "game_event_quest", "game_event_creature", "game_event_gameobject", "creature", "gameobject",
                "creature_questrelation", "gameobject_questrelation", *SPAWN_TABLES, *OBJECT_SPAWN_TABLES)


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
        # (a spawn's creatures or objects: its id 0 ones' too, spawn_entries)
        of = {g: [e for e, _ in es] for g, es in spawn_entries(data, cols, spawns).items()}
        added, always = {}, set()
        by_event = {}
        for g, e in col(adds, "guid", "event"):
            by_event.setdefault(g, set()).add(e)
        for g, ids in of.items():
            evs = {e for e in by_event.get(g, ()) if e > 0}
            for i in ids:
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
    teach, sells, prof_sp = {}, {}, {}
    for r in data["creature_template"]:
        npc = int(r[ix["Entry"]])
        cls = int(r[ix["TrainerClass"]])
        if int(r[ix["TrainerType"]]) == 2:                     # a profession trainer: what it teaches, for its ranks
            prof_sp[npc] = {s for s, _, _ in tr.get(npc, []) + trt.get(int(r[ix["TrainerTemplateId"]]), [])}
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
    con.execute("DELETE FROM classic_prof_rank")
    path = dump_path()
    if path:
        learns = trainer_learns(path, {s for v in prof_sp.values() for s in v})
        rows = set()
        for npc, sps in prof_sp.items():
            for s in sps:
                v = learns.get(s)
                if v and v[2] in PROF_RANKS:
                    rows.add((npc, PROF_SPELL_NAMES.get(v[1], v[1]), v[2]))
        con.executemany("INSERT INTO classic_prof_rank VALUES (?,?,?)", sorted(rows))
        sc = cols.get("spell_chain") or []
        first = {int(r[sc.index("spell_id")]): int(r[sc.index("first_spell")]) for r in data.get("spell_chain") or []} if sc else {}
        con.executemany("INSERT OR REPLACE INTO classic_trainer_learn VALUES (?,?,?,?,?)",
                        [(sp, *v, first.get(v[0]) or None) for sp, v in trainer_learns(path, {s for _, s in teach}).items()])


PROF_RANKS = ("Apprentice", "Journeyman", "Expert", "Artisan")
PROF_SPELL_NAMES = {"Herb Gathering": "Herbalism"}   # (the rank spell's name: the profession's)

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


# how much of Classic's drops WoW Forever's mobs really give, by kind (2026-12-23, the owner: "a lot of our data was based
# on classic"): players' 2,976 shared kills of 326 mobs against what Classic's rates expect of them: cloth 745 of 882, grey,
# white and trade goods 0.62-0.70 of theirs, green or better 8 of 52. The two players with most of the kills say the same.
# Mobs under level 40 only, so a careful start, not a fact: real kills take a mob's place as they come (rates, below)
FOREVER_CLOTH, FOREVER_COMMON, FOREVER_GREEN = 0.85, 0.65, 0.2
CLOTH = frozenset({2589, 2592, 4306, 4338, 14047})   # Linen, Wool, Silk, Mageweave, Runecloth
QUEST_ITEM = 12   # (item class: only drops while you're on its quest, so nobody's kills say how often)
# (an item Classic hasn't facts for counts as common)
DROPS_NOW = f"""d.per_kill * CASE WHEN f.class = {QUEST_ITEM} THEN 1.0 WHEN d.item IN ({','.join(map(str, sorted(CLOTH)))}) THEN {FOREVER_CLOTH}
    WHEN f.quality >= 2 THEN {FOREVER_GREEN} ELSE {FOREVER_COMMON} END FROM classic_drops d LEFT JOIN classic_item_facts f ON f.item = d.item"""


def rates(con, npc: int) -> dict:
    """{item: expected per kill} for one mob: the Classic estimate at what Forever's mobs give of it (DROPS_NOW), blended
    with other players' Forever kills from the shared database when it has this mob ((shared x corpses + Classic x
    SHARED_PRIOR) / (corpses + SHARED_PRIOR))."""
    classic = {int(i): float(q) for i, q in con.execute(f"SELECT d.item, {DROPS_NOW} WHERE d.npc=?", (npc,))}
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
