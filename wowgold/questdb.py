"""Goldfang's own quest database (2026-11-15): Forever's quests, NPCs, objects and items read from the QuestieDB addon
installed on this PC (read-only; wowgold.questie; sources and licences in CREDITS.md) plus Classic quest
gold and XP (wowgold.classicdb), and written to AddOns/Goldfang/Quests.lua so lookups, drop info, the tracker and map
pins work without Questie loaded.

Horde-available quests (race mask 0 or any Horde race), and only the NPCs, objects and items they mention. Spawn
points are rounded to 0.1 and capped per zone; zones keep Questie's area IDs (names from its lookupZones.lua).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import classicdb as C
from . import questie as Q

HORDE = C.HORDE_RACES
UIMAP = "QuestieDB/support/Forever/Zones/areaIdToUiMapId.lua"   # Questie's area ID -> UI map ID (for map pins)


def _walkratio_stamp() -> str:
    """the walk ratios' fingerprint (wowgold.walkratio_data), '' without them"""
    import hashlib
    try:
        from . import walkratio_data as D
    except ImportError:
        return ""
    return hashlib.sha1(repr((D.LATTICE, sorted(D.ZONES.items()), sorted(D.MAPS.items()), sorted(getattr(D, "FAR", {}).items()))).encode()).hexdigest()[:16]


def _start_items() -> dict:
    """{quest: [items that start it]} from the game's own item table (wowgold.startitems_data), {} without it"""
    try:
        from .startitems_data import STARTS
    except ImportError:
        return {}
    out = {}
    for i, q in STARTS.items():
        out.setdefault(q, []).append(i)
    return out


_START_ITEMS = _start_items()


def _ui_maps(addons: str) -> dict[int, int]:
    """{area id: ui map id} from Questie's Forever zone table: the base mapping, then its overrides."""
    path = Path(addons) / UIMAP
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    out = {}
    for name in ("areaIdToUiMapId", "areaIdToUiMapIdOverride"):
        m = re.search(rf"ZoneDB\.private\.{name}\s*=\s*\[\[return \{{(.*?)\}}\]\]", text, re.S)
        if m:
            for a, u in re.findall(r"\[(\d+)\]\s*=\s*(\d+)", m.group(1)):
                out[int(a)] = int(u)
    return out
MAX_SPAWNS = 12            # per NPC or object per zone (map pins: enough to show where they are)
HOSTILE_MAX_SPAWNS = 20    # mobs to kill: a few more, they're spread out


def _ids(meta, kind):
    pat = re.compile(rf"^X-{kind}-(\d+)-S$")
    return sorted(int(m.group(1)) for k in meta if (m := pat.match(k)))


def _givers(v):
    """Questie questgivers: [npcs, objects, items] (missing tail = none), or a map of only those that are there: {3: [items]}
    is a quest started by an item (2026-11-22: read as no giver at all, so 381 such quests were offered to anyone)."""
    if isinstance(v, dict):
        v = [v.get(1), v.get(2), v.get(3)]
    v = v if isinstance(v, list) else []
    get = lambda i: [int(x) for x in (v[i] if len(v) > i and isinstance(v[i], list) else []) if isinstance(x, int)]
    return {"n": get(0), "o": get(1), "i": get(2)}


# a quest filed under a class's quests (the data's negative zone, a quest sort) is for that class: the class bit for the
# few with no class mask in either source (6 of Forever's own: Skyborne druid and shaman quests, a mage's)
SORT_CLASS = {-81: 1, -141: 2, -261: 4, -162: 8, -262: 16, -82: 64, -161: 128, -61: 256, -263: 1024}


def _classic_races(mask) -> int:
    """Classic's RequiredRaces as a limit in the Forever data's bits, or 0 for any race: the eight Classic races (Classic
    leaves later races' bits in some masks), plus Skyborne's bit for a faction whose every race it allows."""
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    m = int(mask or 0) & 255
    if not m or m == 255:
        return 0
    for f, side in (("H", HORDE_RACES), ("A", ALLIANCE_RACES)):
        if m & side == side:
            m |= SKYBORNE[f]
    return m


def _skill(v, classic=(0, 0)) -> tuple | None:
    """The profession a quest needs, (skill line id, rank): the Forever data's requiredSkill, else Classic's, else None."""
    if isinstance(v, dict):
        v = [v.get(1), v.get(2)]
    if isinstance(v, list) and len(v) >= 2 and isinstance(v[0], int) and v[0] > 0:
        return int(v[0]), int(v[1] or 0)
    sk, val = classic
    return (int(sk), int(val or 0)) if sk else None


ELITE_RANKS = (1, 2, 3)   # Questie's rank: elite, rare elite, boss


def _is_elite(srow, nid) -> bool:
    return srow(f"X-Npc-{nid}-S").get(6) in ELITE_RANKS


def _elite_item(row, srow, iid) -> bool:
    """An item you can only get from elites: mobs drop it, all of them elite and hostile, and no object holds it. (A
    friendly NPC who hands it over is no fight: The Test of Righteousness's Bailor Stonehand, an elite townsman)"""
    drops = [int(x) for x in (row(f"X-Item-{iid}-2") or []) if isinstance(x, int)]
    if not drops or [x for x in (row(f"X-Item-{iid}-3") or []) if isinstance(x, int)]:
        return False
    return all(_is_elite(srow, n) and not srow(f"X-Npc-{n}-S").get(13) for n in drops)


def _objectives(v):
    """{kind: [ids]}: 1 creatures, 2 objects, 3 items (Questie's order)."""
    if isinstance(v, list):   # a plain list is positional: creatures, objects, items
        v = {i + 1: x for i, x in enumerate(v)}
    out = {}
    for k, name in ((1, "n"), (2, "o"), (3, "i")):
        rows = v.get(k) if isinstance(v, dict) else None
        ids = [int(r[0]) for r in (rows or []) if isinstance(r, list) and r and isinstance(r[0], int)]
        if ids:
            out[name] = ids
    return out


def _inside_dungeons(row, quests: dict, npcs: dict, objects: dict, hostile: set, addons) -> int:
    """a quest giver or hand-in that stands only inside a dungeon: at the dungeon's entrances, its floor "in" (Quests.lua
    "i": the guide says "inside <dungeon>"), its zone the dungeon's. The quest data keeps such a one as the dungeon's zone
    at -1, -1, which _spawns leaves out (2026-12-02, the research of the quests the route couldn't place: 48 of 100 had
    their giver or start item inside a dungeon; QuestieDB 1.1.9 has every Forever dungeon's entrance). Not a mob you kill:
    the dungeon runs send you inside for those. How many were placed"""
    from .gamedata import dungeons as dungeon_table
    try:
        table = dungeon_table(addons)
    except Exception:  # noqa: BLE001  (no table: none placed)
        return 0
    of = {}
    for did, d in table.items():
        if d.get("entrances"):
            for a in (did, *d.get("alt", [])):
                of.setdefault(a, (did, d))
    talk = set()
    for q in quests.values():
        for part in ("start", "finish"):
            g = q.get(part) or {}
            talk |= {("n", n) for n in g.get("n") or []} | {("o", o) for o in g.get("o") or []}
    placed = 0
    for kind, coll, key in (("n", npcs, "X-Npc-{}-7"), ("o", objects, "X-Object-{}-4")):
        for i, x in coll.items():
            if x["spawns"] or (kind, i) not in talk or (kind == "n" and i in hostile):
                continue
            raw = Q.zone_map(row(key.format(i)))
            inst = [z for z in raw if isinstance(z, int) and z in of] if isinstance(raw, dict) else []
            if not inst:
                continue
            did, d = of[inst[0]]
            sp = {}
            for a, ex, ey in d["entrances"]:
                sp.setdefault(a, []).append((ex, ey))
            x["spawns"], x["fl"], x["zone"] = sp, "in", did
            placed += 1
    return placed


def _spawns(v, cap):
    out = {}
    v = Q.zone_map(v)   # (2026-11-22: Dun Morogh, area 1, read as a list: no Coldridge Valley in the dwarf and gnome start)
    if isinstance(v, dict):
        for zone, pts in v.items():
            if not isinstance(zone, int) or not isinstance(pts, list):
                continue
            xy = []
            seen = set()
            for p in pts:
                if isinstance(p, list) and len(p) >= 2 and all(isinstance(c, (int, float)) for c in p[:2]) and p[0] >= 0:
                    k = (round(p[0], 1), round(p[1], 1))
                    if k not in seen:
                        seen.add(k)
                        xy.append(k)
            if xy:
                step = max(1, len(xy) // cap)
                out[zone] = xy[::step][:cap]
    return out


# an NPC that walks a path (2026-11-23 in game: the arrow pointed at Lar Prowltusk's one recorded spot while he walked
# up and down beside Sen'jin; "your wording needs to tell the user to look for the npc on the path"): its path, for the
# quest givers and hand-ins that have one, from the data's waypoints; only one that goes PATH_MIN or more (map percent)
PATH_MIN = 1.0
PATH_MAX_POINTS = 16


def _path(v) -> dict:
    """{zone: [(x, y), ...]}: an NPC's patrol, one path per zone, its points in order (back-and-forth repeats out),
    at most PATH_MAX_POINTS; {} for one that stands still (or barely moves)."""
    out = {}
    v = Q.zone_map(v)
    if not isinstance(v, dict):
        return out
    for zone, paths in v.items():
        if not (isinstance(zone, int) and isinstance(paths, list) and paths):
            continue
        first = paths[0] if isinstance(paths[0], list) and paths[0] and isinstance(paths[0][0], list) else paths
        pts, seen = [], set()
        for p in first:
            if isinstance(p, list) and len(p) >= 2 and all(isinstance(c, (int, float)) for c in p[:2]) and p[0] >= 0:
                k = (round(p[0], 1), round(p[1], 1))
                if k not in seen:
                    seen.add(k)
                    pts.append(k)
        if len(pts) < 2:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(max(xs) - min(xs), max(ys) - min(ys)) < PATH_MIN:
            continue
        step = max(1, -(-len(pts) // PATH_MAX_POINTS))
        out[zone] = pts[::step]
    return out


FRAME_MIN_PAIRS = 8     # NPCs in a zone in both datas, one spawn each, to line its map up with world yards
FRAME_FIT = 0.5         # map percent: a pair farther off the fitted line than this is set aside (moved on Forever)
WALK_SAME_SPOT = 1.0    # map percent: Classic's spawn, put on the map, this near the quest data's (else not the same walk)


def _line(pairs):
    """(slope, offset) of the least-squares line through [(world, percent)], or None"""
    n = len(pairs)
    if n < 2:
        return None
    mx, my = sum(p[0] for p in pairs) / n, sum(p[1] for p in pairs) / n
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    if sxx <= 0:
        return None
    a = sum((p[0] - mx) * (p[1] - my) for p in pairs) / sxx
    return a, my - a * mx


def _median_line(pairs):
    """(slope, offset) through [(world, percent)] by the median of the slopes between pairs of them (Theil-Sen: one
    NPC Forever moved doesn't tilt it), or None; at most 200 of them, spread through the list"""
    pts = pairs[:: max(1, len(pairs) // 200)]
    slopes = sorted((q[1] - p[1]) / (q[0] - p[0]) for i, p in enumerate(pts) for q in pts[i + 1:] if q[0] != p[0])
    if not slopes:
        return None
    a = slopes[len(slopes) // 2]
    offs = sorted(p[1] - a * p[0] for p in pts)
    return a, offs[len(offs) // 2]


# the other side's own land: no farm there (2026-11-29, the owner's screenshot: a level 15 Troll's Gold page said "Farm
# Kobold Vermin in Elwynn Forest"). Their starting zones and the zones only they level in
THEIR_LAND = {"A": {"Elwynn Forest", "Dun Morogh", "Teldrassil", "Stormwind City", "Ironforge", "Darnassus", "Westfall",
                    "Loch Modan", "Darkshore"},
              "H": {"Durotar", "Mulgore", "Tirisfal Glades", "Orgrimmar", "Thunder Bluff", "Undercity", "Silverpine Forest"}}


def theirs_out(per: dict, faction: str, zone_names: dict) -> dict:
    """level_farms' {level: [farm, ...]} without the farms in the other side's land (THEIR_LAND)"""
    other = THEIR_LAND["A" if faction == "H" else "H"]
    out = {}
    for lv, farms in per.items():
        keep = [x for x in farms if zone_names.get(x.get("area")) not in other and zone_names.get(x.get("zone")) not in other]
        if keep:
            out[lv] = keep
    return out


NODE_ZONES = 6   # a gathering node's zones in Quests.lua, most up first
NODE_UP = 4      # ...and any other with this many up: enough for a run in it


def node_row(prof: str, skill: int, per: dict) -> str:
    """A gathering node's row in Quests.lua's nodes: "M:175|zone:count:x,y;...", its NODE_ZONES zones with most up at once
    first (gamedata.gather_nodes {zone: [up, x, y]}; 2026-12-08: was its spots, a spot counted under every node it can
    become), and the others with NODE_UP (2026-12-23, the advice review: a level 21 in Stonetalon, 8 tin veins up, sent over the
    sea to Silverpine: Stonetalon was seventh); whole numbers, at least 1, as the addon reads them. Then its other zones by number alone, "|44,331": the
    addon says what grows where you are (2026-12-23, Professions.lua's ns.GrowsHere)"""
    by = sorted(per.items(), key=lambda kv: -kv[1][0])
    keep = max(NODE_ZONES, sum(n >= NODE_UP for _, (n, _x, _y) in by))
    rest = ",".join(str(z) for z, (n, _x, _y) in by[keep:] if n >= 0.5)
    return f"{prof}:{skill}|" + ";".join(f"{z}:{max(1, round(n))}:{x:g},{y:g}" for z, (n, x, y) in by[:keep]) + (f"|{rest}" if rest else "")


def zone_frames(pairs) -> dict:
    """{zone: (map, (a, b), (c, d))}: each zone's map percent from Classic's world yards, x% = a * world y + b and
    y% = c * world x + d (the game's maps: x across runs against world y, y down against world x), fitted to pairs
    [(zone, x%, y%, map, world x, world y)] (NPCs with one spawn in both): a median fit first, then least squares over
    the pairs near it. Only zones with FRAME_MIN_PAIRS left and both slopes negative (a map, not a mix-up)"""
    by = {}
    for z, px, py, m, wx, wy in pairs:
        by.setdefault(z, []).append((px, py, m, wx, wy))
    out = {}
    for z, rows in by.items():
        maps = {}
        for r in rows:
            maps[r[2]] = maps.get(r[2], 0) + 1
        m = max(maps, key=maps.get)
        rows = [r for r in rows if r[2] == m]
        fx = _median_line([(r[4], r[0]) for r in rows])
        fy = _median_line([(r[3], r[1]) for r in rows])
        if not (fx and fy):
            continue
        keep = [r for r in rows if abs(fx[0] * r[4] + fx[1] - r[0]) <= FRAME_FIT and abs(fy[0] * r[3] + fy[1] - r[1]) <= FRAME_FIT]
        if len(keep) < FRAME_MIN_PAIRS:
            continue
        fx = _line([(r[4], r[0]) for r in keep])
        fy = _line([(r[3], r[1]) for r in keep])
        if fx and fy and fx[0] < 0 and fy[0] < 0:
            out[z] = (m, fx, fy)
    return out


def pickpocket(con, npcs: dict, hostile: set) -> list[int]:
    """The quest data's mobs a rogue can Pick Pocket (2026-12-08, the gold methods report: "pickpocket here" while
    leveling, Pickpocket.lua): those Classic gives pickpocket loot (classicdb VERSION 19). Classic's: Forever may differ"""
    try:
        have = {int(n) for (n,) in con.execute("SELECT npc FROM classic_pickpocket")}
    except Exception:  # noqa: BLE001  (an import before VERSION 19: none, and no hint)
        return []
    return sorted(n for n in hostile if n in npcs and n in have)


def _classic_places(con, npcs: dict, objects: dict, npc_names: dict, obj_names: dict, hostile: set) -> None:
    """Classic's (classicdb VERSION 15) on the NPCs and objects of the quest database: "fl" -1 downstairs, 1 upstairs
    (where Classic's name is the quest data's: the same NPC), and "path" for a quest giver or hand-in that walks a route
    the quest data has none for, or a mob with one spawn that does (a named one: Hezrul Bloodmark), Classic's route put on
    the zone's map (zone_frames)"""
    try:
        fl = {(k, int(i)): (int(f), n) for k, i, f, n in con.execute("SELECT kind, id, floor, name FROM classic_floor")}
    except Exception:  # noqa: BLE001  (an import before VERSION 15: no floors)
        fl = {}
    for kind, things, names in (("n", npcs, npc_names), ("o", objects, obj_names)):
        for i, x in things.items():
            f = fl.get((kind, i))
            if f and f[1] and f[1] == names.get(i):
                x["fl"] = f[0]
    try:
        walk = {int(n): (int(m), float(x), float(y), pts) for n, m, x, y, pts in
                con.execute("SELECT npc, map, x, y, pts FROM classic_walk")}
        one = {int(n): (int(m), float(x), float(y)) for n, m, x, y in con.execute("SELECT npc, map, x, y FROM classic_spawn1")}
    except Exception:  # noqa: BLE001
        return
    # (hostile ones too: a named mob with one spawn walks a route as a giver does, 2026-12-06 in game, the owner waiting
    # at Hezrul Bloodmark's spot by the Lushwater Oasis: "does this guy actually spawn here? I've been here a while";
    # he walks a loop round the oasis. A mob with more spawns has no single route: left out below)
    want = [n for n in walk if n in npcs and not npcs[n].get("path")]
    if not want:
        return
    pairs = []
    for nid, x in npcs.items():
        sp = x.get("spawns") or {}
        if nid in one and len(sp) == 1:
            (z, pts), = sp.items()
            if len(pts) == 1:
                pairs.append((z, pts[0][0], pts[0][1], *one[nid]))
    frames = zone_frames(pairs)
    for nid in want:
        sp = npcs[nid].get("spawns") or {}
        if len(sp) != 1:
            continue
        (z, at), = sp.items()
        m, wx, wy, raw = walk[nid]
        fr = frames.get(z)
        if not fr or fr[0] != m or len(at) != 1:
            continue
        _, (a, b), (c, d) = fr
        put = lambda X, Y: (round(a * Y + b, 1), round(c * X + d, 1))
        sx, sy = put(wx, wy)
        if abs(sx - at[0][0]) > WALK_SAME_SPOT or abs(sy - at[0][1]) > WALK_SAME_SPOT:
            continue   # (Forever has it somewhere else: not Classic's walk)
        route = []
        for p in raw.split(";"):
            X, Y = (float(v) for v in p.split(","))
            route.append(list(put(X, Y)))
        if all(0 <= px <= 100 and 0 <= py <= 100 for px, py in route):
            path = _path({z: [route]})
            if path:
                npcs[nid]["path"] = path


# an escort: its completion text, by the words' stems ("Kaya Escorted to Camp Aparaje": the whole word "escort" missed it;
# 2026-12-08, the owner escorting Kaya while the guide sent him to Boulderslide Ravine), or its objective text's
# "Escort ..." (ESCORT_OBJ: only that word there, the others are common in kill quests' texts). Measured on Forever's
# quest data: 11 more, every one an escort (Protect Kaya, Stinky's Escape, Wandering Shay, Torek's Assault...)
ESCORT = __import__("re").compile(r"\b(escort\w*|protect\w*|defend\w*|lead|rescue\w*|free[ds]?|help .* escape|safely|must reach)\b", 2)
ESCORT_OBJ = __import__("re").compile(r"\bescort\w*\b", 2)


def _trigger_text(v) -> str:
    """A quest's completion text (the data's trigger: an escort, an event or a place to find), else ""."""
    return v[0] if isinstance(v, list) and v and isinstance(v[0], str) else ""


def _trigger_place(v) -> tuple | None:
    """A quest's trigger place (its completion text's zone and first point: ["Cleanse the Winterhoof Water Well",
    {215: [[51.76, 68.43]]}]) as (zone, x, y), or None (none, or inside a dungeon: the data's -1, -1)."""
    if not (isinstance(v, list) and len(v) > 1 and isinstance(v[1], dict)):
        return None
    for zone, pts in v[1].items():
        for p in pts if isinstance(pts, list) else []:
            if isinstance(p, list) and len(p) >= 2 and all(isinstance(c, (int, float)) for c in p[:2]) \
                    and 0 <= p[0] <= 100 and 0 <= p[1] <= 100 and isinstance(zone, int):
                return (zone, round(float(p[0]), 1), round(float(p[1]), 1))
    return None


DROP_SOURCES = 4          # mobs per item in the drop tooltip
DROP_SHOWN = 3            # ...of which the tooltip shows this many (Tooltip.lua's DROP_LINES): no more shipped than that
DROP_SPAWNS, DROP_LEAST = 5, 0.005   # a mob you can hunt spawns at this many places; a chance that reads "0%" says nothing


def farm_first(rated: list, srow, spawns) -> list:
    """an item's drop sources for its tooltip, [(chance, npc, source)] best first: the mobs you can hunt, then the rest (a
    named one, an elite), none friendly to a side and none at "0%". (2026-12-23, the advice review: "Gold Ore: drops from
    Hahk'Zor 1%, Lady Szallah 0%, Smoldar 0%", three rares, and Heavy Stone's first was in no zone a player farms)"""
    def hunt(npc):
        s = srow(f"X-Npc-{npc}-S")
        return not s.get(6) and spawns(npc) >= DROP_SPAWNS
    some = [r for r in rated if (r[0] < 0 or r[0] >= DROP_LEAST) and not srow(f"X-Npc-{r[1]}-S").get(13)]
    return sorted(some, key=lambda r: (r[2] != 1, r[0] < 0, not hunt(r[1]), -r[0]) if r[0] >= 0 else (True, True, not hunt(r[1]), 0))
OWN_MIN_CORPSES = 15      # your own rate replaces Classic's from this many corpses of that mob


def _drop_rates(con) -> tuple[dict, dict]:
    """({item: {npc: per kill}} from Classic at what Forever's mobs give of it (classicdb.DROPS_NOW), {item: {npc: (per
    kill, corpses)}} from your own looting)."""
    classic, own = {}, {}
    try:
        for npc, item, per in con.execute(f"SELECT d.npc, d.item, {C.DROPS_NOW} WHERE d.per_kill > 0"):
            classic.setdefault(int(item), {})[int(npc)] = float(per)
    except Exception:  # noqa: BLE001
        pass
    try:
        corpses = dict(con.execute("SELECT npc, SUM(qty) FROM addon_loot WHERE item_id=-1 AND npc IS NOT NULL GROUP BY npc"))
        for npc, item, qty in con.execute("SELECT npc, item_id, SUM(qty) FROM addon_loot WHERE kind='mob' AND npc IS NOT NULL "
                                          "AND item_id > 0 GROUP BY npc, item_id"):
            n = corpses.get(npc) or 0
            if n >= OWN_MIN_CORPSES:
                own.setdefault(int(item), {})[int(npc)] = (qty / n, int(n))
    except Exception:  # noqa: BLE001
        pass
    return classic, own


# an invisible kill-credit marker's name, as the arrow, the Next box and the pins show it (2026-11-27, the play-through:
# "<TXT>Crown Guard Capture Quest Doodad" for the Eastern Plaguelands' towers at 58, "Silithus Dust Turnin Quest Doodad")
_SHOWN = ((re.compile(r"^<TXT>\s*"), ""), (re.compile(r"^\[DN[DT]\]\s*(Kill Credit:\s*)?"), ""),
          (re.compile(r"\s*\(DN[DT]\)$"), ""), (re.compile(r" Capture Quest Doodad$"), " Tower"),
          (re.compile(r"^Silithus Dust Turnin Quest Doodad( Horde)?$"), "Silithus Dust turn-in"),
          (re.compile(r" (Quest )?Doodad$"), ""))


def shown_name(name):
    """The name as a player should see it: a credit marker's tags and "Quest Doodad" taken off (other names as they are)"""
    if not isinstance(name, str):
        return name
    out = name
    for pat, rep in _SHOWN:
        out = pat.sub(rep, out)
    return out.strip() or name


def route_order(quests: dict, npcs: dict, factions=("H",)) -> dict[int, int]:
    """{quest: its place in Goldfang's route} (Goldfang's own order): the route from level 1
    (wowgold.questroute.plan_route over this database's quests, valued all in), and within each leg the quests by
    walking order: from the busiest giver, the nearest next giver each time, prerequisites before what they unlock.
    Both factions on an account with both (their quests don't overlap; a shared one keeps its earlier place)."""
    out = {}
    for f in factions:
        n = 0
        for leg in route_legs(quests, npcs, f):
            for qid in leg["quests"]:
                n += 1
                out[qid] = min(out.get(qid, n), n)
    return out


def route_legs(quests: dict, npcs: dict, faction: str = "H") -> list[dict]:
    """Goldfang's route for one faction as legs, [{zone, quests in walking order}, ...] from level 1 to 60 (the guide,
    wowgold.guide, builds its steps from these)."""
    from .advisor import XP_TO_NEXT
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    from .questroute import build_legs, plan_route
    xp_level = lambda lv: XP_TO_NEXT.get(lv, XP_TO_NEXT[max(XP_TO_NEXT)])
    mask = {"H": HORDE_RACES, "A": ALLIANCE_RACES}[faction] | SKYBORNE[faction]
    rows = [(qid, q["lvl"], q["zone"], q.get("gv") or q.get("money") or 0, q.get("gx") or q.get("xp") or q.get("xpe") or 0)
            for qid, q in quests.items()
            if isinstance(q.get("zone"), int) and q["zone"] > 0 and (not q.get("races") or q["races"] & mask)
            and not q.get("ev")]   # (an event's quests: its own guide, wowgold.events)
    return [{"zone": g["zone"], "quests": _walk(g["quests"], g["zone"], quests, npcs), "start": g.get("startLevel")}
            for g in plan_route(build_legs(rows, xp_level), 1, 60, xp_level)]


def _walk(qids: list, zone: int, quests: dict, npcs: dict, begin: tuple | None = None) -> list:
    """A leg's quests in walking order (see route_order): from `begin` (map percent: where a starting area puts you),
    else the busiest giver."""
    pos = {}
    for q in qids:
        n = (quests[q].get("start") or {}).get("n") or []
        sp = npcs.get(n[0], {}).get("spawns", {}) if n else {}
        pts = sp.get(zone) or next(iter(sp.values()), None)
        pos[q] = tuple(pts[0]) if pts else None
    placed = [q for q in qids if pos[q]]
    order = []
    if placed:
        from collections import Counter
        hub = begin or Counter(pos[q] for q in placed).most_common(1)[0][0]
        cur, left = hub, sorted(placed, key=lambda q: quests[q].get("lvl") or 0)
        while left:
            nxt = min(left, key=lambda q: (pos[q][0] - cur[0]) ** 2 + (pos[q][1] - cur[1]) ** 2)
            order.append(nxt)
            left.remove(nxt)
            cur = pos[nxt]
    order += sorted((q for q in qids if not pos[q]), key=lambda q: quests[q].get("lvl") or 0)
    # prerequisites first: a quest moves to just after the last of its prerequisites in this leg
    for _ in range(len(order)):
        moved = False
        for i, q in enumerate(order):
            pre = [p for p in (quests[q].get("pre") or []) + (quests[q].get("pre1") or []) if p in order]
            last = max((order.index(p) for p in pre), default=-1)
            if last > i:
                order.insert(last + 1, order.pop(i))
                moved = True
                break
        if not moved:
            break
    return order


# a priest's racial spells: only these races learn them (race bits, 2^(race id - 1): Human 1, Dwarf 4, Night Elf 8,
# Undead 16, Troll 128); Classic's trainers list them for everyone
RACIAL_SPELLS = {"Desperate Prayer": 1 | 4, "Feedback": 1, "Fear Ward": 4, "Elune's Grace": 8, "Starshards": 8,
                 "Shadowguard": 128, "Hex of Weakness": 128, "Touch of Weakness": 16, "Devouring Plague": 16}

# reputation only the other side can earn (2026-11-22 in game: a Horde character's Reputation listed "Faction 2586", the
# Azeroth Commerce Authority, beside Durotar Supply and Logistics, 2587: Forever's shipping quests list both): the
# cities, the battleground factions and those two
HORDE_ONLY = {67, 68, 76, 81, 530, 510, 729, 889, 2587}
ALLIANCE_ONLY = {47, 54, 69, 72, 469, 471, 509, 730, 890, 2586}
OTHER_SIDE_FACTIONS = {"H": ALLIANCE_ONLY, "A": HORDE_ONLY}


def _long_out(route: str, db: dict, keep=()) -> set:
    """the quests a route carries guide.LONG_CARRY levels or more from its accept to its last step (guide.long_carries,
    LONG_CARRY_TO): out; not keep's (the dungeons' quests and what they need first: _dungeon_quests)"""
    from .guide import LONG_CARRY, LONG_CARRY_TO, long_carries
    return long_carries(route, db.get("quests") or {}, LONG_CARRY, LONG_CARRY_TO, keep) if LONG_CARRY else set()


def in_order(route: str) -> bool:
    """a route made by search, followed step by step (GuideOrder.lua's GuideInOrder): not trimmed nor planned over here"""
    return str(route or "").startswith("o1 ")


def _long_out_of(key: str, route: str, db: dict, dungeons: dict) -> set:
    """_long_out for the levelling route ("H"), the side's dungeon quests kept; none for the solo route ("H.solo":
    measured 2026-12-06, +0.3 to +2.4 h to 60 with Group quests off, its log already small, mean 11-13), the
    completionist's ("H.all") or the quests after 60 ("H.money"). None for a route followed in its own order ("o1"): it has
    a start for each race, so a quest two races share is taken in one's and handed in in another's, far down the list. It
    lost 95 quests a side, most of them a race's first levels (2026-12-29, the build's starting-area check)"""
    if key != key[:1] or in_order(route):
        return set()
    return _long_out(route, db, _dungeon_quests((dungeons or {}).get(key[0]), db))


def _dungeon_quests(dungeons: dict | None, db: dict) -> set:
    """the quests of one side's dungeon runs (guide.dungeon_guides' steps: the chains before and after them too) and the
    quests each needs first (pre, pre1): a long carry of the route that's one of these stays (a run needs it)"""
    out = set()
    for d in (dungeons or {}).values():
        for st in d.get("steps") or []:
            if st[1:].isdigit():
                out.add(int(st[1:]))
    quests = db.get("quests") or {}
    for q in list(out):
        x = quests.get(q) or {}
        out |= set(x.get("pre") or []) | set(x.get("pre1") or [])
    return out


def write_route(folder, key: str, data: dict) -> None:
    """folder/route_<key>.json, the one route kept: written aside and moved into place, the others deleted only then
    (a crash part way had left none, or half of one, and the next export built a route nothing had judged)"""
    import json
    import os
    from pathlib import Path
    path = Path(folder) / f"route_{key}.json"
    tmp = path.with_name(path.name + ".tmp")   # (not *.json: never taken for a route)
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)
    for old in path.parent.glob("route_*.json"):
        if old.name != path.name:
            old.unlink()


def _cached_steps(db: dict, factions, folder) -> dict:
    """guide.build_steps, kept in folder by what it's built from (2026-11-23: the journey takes about a minute for both
    sides, and the export runs often while the quest data and your quest times rarely change). Each quest's planning
    minutes are set either way (build_steps does it as it goes; the export writes them)."""
    import hashlib
    import json
    from pathlib import Path
    from . import journey as JY
    from .guide import build_steps
    # (not the auction house's figures: the quests' gv, the farms' and the nodes' gold an hour. 2026-11-26: they move every
    # run, so the route was built again every hour, and with LEVELLING_GOLD "live" it came out another way each time:
    # 4.6 h apart to 60 for the Human 3 h apart, the guide's steps changing between one evening and the next. Now it's
    # built again when the quests, the code, its settings or your own quest times change, with the prices of then)
    keep = ("name", "lvl", "req", "zone", "start", "finish", "obj", "pre", "pre1", "next", "xp", "gx", "gs", "money",
            "counts", "races", "cls", "excl", "grp", "repeat", "ev", "timer", "escort", "skill", "spread")
    from . import guide as G
    # (the planner's settings too: an experiment's build, work/sim, with others mustn't be taken for the real one)
    src = {"v": JY.VERSION, "f": list(factions), "learned": db.get("learned") or {},
           "set": repr((sorted(JY.AREA_PLAN_ZONES.items()), JY.LEVELLING_TRIMS, JY.LEVELLING_MARGINS, G.PATHS,
                        JY.AREA_PLAN, JY.EXITS, JY.AREA_MOVES, JY.CARRY_COST, JY.AREA_OVERHEAD,
                        G.LEARNED_SAMPLES, G.LEARNED_RANGE, sorted(JY.LEVELLING_OUT), JY.LEVELLING_GOLD,
                        JY.SPLIT_LEVEL, JY.EARLY_TRIM, JY.GOLD_WORTH, G.NOT_LEVELLING.pattern, JY.TWO_OPT, JY.STOP_MARGIN,
                        JY.KXP_BY_PHYSICS, JY.REFINE,
                        sorted((f, sorted(v.items())) for f, v in JY.FACTION_SETTINGS.items()))),
           "q": {str(q): {k: x.get(k) for k in keep} for q, x in sorted((db.get("quests") or {}).items())},
           "n": {str(n): x.get("spawns") for n, x in sorted((db.get("npcs") or {}).items())},
           "o": {str(o): x.get("spawns") for o, x in sorted((db.get("objects") or {}).items())},
           "i": {str(i): [x.get("n"), x.get("o")] for i, x in sorted((db.get("items") or {}).items())},
           "z": {str(z): n for z, n in sorted((db.get("zones") or {}).items())},
           # (each zone's measured size: the walking times go by them; your goal character's gathering)
           "y": {str(k): v for k, v in sorted((db.get("yards") or {}).items())},
           "g": list(db.get("gather") or []),
           # (the camps the walk goes round: journey.DETOUR)
           "camps": {str(k): v for k, v in sorted((db.get("camps") or {}).items())}, "detour": JY.DETOUR,
           # (the flight masters: routetime's trips go by them)
           "fl": db.get("flights") or [],
           # (the walk over the terrain, wowgold.walkratio_data: new tables, a new route; 2026-12-02 review)
           "wr": _walkratio_stamp()}
    key = hashlib.sha1(json.dumps(src, sort_keys=True, default=str).encode()).hexdigest()[:20]
    folder = Path(folder)
    path = folder / f"route_{key}.json"
    if path.is_file():
        try:
            hit = json.loads(path.read_text(encoding="utf-8"))
            for q, (est, mins, kxp) in hit["mins"].items():
                x = (db.get("quests") or {}).get(int(q))
                if x is not None:
                    x["est"], x["mins"], x["kxp"] = est, mins, kxp
            return hit["steps"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    # the route of before, while the new one is judged in the background (wowgold.routeguard, 2026-11-27, the owner:
    # "only replace the route if it's not slower"): its steps less what guide.NOT_LEVELLING leaves out now, each quest's
    # minutes from the data of now. Without the play-through to judge by, or a route of before: built now, as it was
    from . import routeguard as RG
    prev = sorted(folder.glob("route_*.json"), key=lambda f: f.stat().st_mtime)[-1:] if folder.is_dir() else []
    if prev and RG.available():
        try:
            kept = json.loads(prev[0].read_text(encoding="utf-8"))["steps"]
            if all(f in kept for f in factions):
                from .guide import plan_minutes
                plan_minutes(db)
                kept = kept_steps(kept, db)
                if any(in_order(kept.get(f)) for f in factions):   # (searched, not planned: nothing to judge it against)
                    return kept
                # (db: what the route is built from, as here; Quests.lua's database is another dict, build's return)
                db["_route_pending"] = {"key": key, "folder": str(folder), "factions": list(factions), "old": kept, "db": db}
                return kept
        except (OSError, ValueError, KeyError, TypeError):
            pass
    steps = build_steps(db, factions)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        mins = {str(q): (x.get("est"), x.get("mins"), x.get("kxp")) for q, x in (db.get("quests") or {}).items()}
        write_route(folder, key, {"steps": steps, "mins": mins, "jv": JY.VERSION})
    except OSError:
        pass
    return steps


def kept_steps(steps: dict, db: dict, gone: set = frozenset()) -> dict:
    """a route of before on the data of now: less what guide.NOT_LEVELLING leaves out and the quests whose standing it
    doesn't get you (wowgold.standings.out_of_reach), its objectives as they are now"""
    from .guide import NOT_LEVELLING, drop_quests, fill_objectives, roaming_quests
    from .standings import out_of_reach
    roams = roaming_quests(db)
    out = {q for q, x in (db.get("quests") or {}).items() if NOT_LEVELLING.match(str(x.get("name") or ""))} | gone
    quests = db.get("quests") or {}
    return {k: fill_objectives(drop_quests(v, (out if k.endswith(".all") else out | roams) | out_of_reach(v, k, quests)), quests)
            for k, v in steps.items()}


HOME_CLASS_LEVEL = 10   # class quests up to this required level are your race's own, where the data says any race


def _home_class_quests(db: dict) -> None:
    """A class quest marked for a whole side, at the start of the game, given in a race's starting zone or capital:
    that race's (and the rest of its chain, given elsewhere). 2026-11-25, the play-through: a Night Elf hunter was sent
    by boat to Elwynn for Forever's Human hunter Taming the Beast, a Dwarf warrior to Stormwind and then Darnassus and
    Darkshore for the Human and the Night Elf level 10 warrior quests: the data marks them for any Alliance race, and
    each race's first warrior quest opens all three cities' chains, where guides keep you to your own."""
    from .gamedata import ALLIANCE_RACES, HORDE_RACES
    from .guide import STARTERS
    from .journey import START_CAPITAL
    zones, npcs, objects, quests = db.get("zones") or {}, db.get("npcs") or {}, db.get("objects") or {}, db.get("quests") or {}
    home = {}   # zone id -> the races at home there
    for side in STARTERS.values():
        for zname, races in side.items():
            for n in (zname, START_CAPITAL.get(zname)):
                for z, zn in zones.items():
                    if zn == n:
                        home[z] = home.get(z, 0) | races
    sides = (ALLIANCE_RACES, HORDE_RACES)

    def giver_home(q):
        st = q.get("start") or {}
        got = set()
        for n in st.get("n") or ():
            got |= set((npcs.get(n) or {}).get("spawns") or ())
        for o in st.get("o") or ():
            got |= set((objects.get(o) or {}).get("spawns") or ())
        if not got or any(z not in home for z in got):
            return 0
        m = 0
        for z in got:
            m |= home[z]
        return m
    def early(q):
        cls, req = q.get("cls") or 0, q.get("req") or q.get("lvl") or 0
        return cls and not cls & (cls - 1) and req and req <= HOME_CLASS_LEVEL   # (one class's: not Vile Familiars)
    memo = {}

    def whose(qid, side, depth=0):
        """the races of side a quest is for: its giver's home, and whoever leads into it (the quest before it whose next
        it is: the Gnome warlock's Slaughtered Lamb in Ironforge sends you to Stormwind's Surena Caledon). The whole side
        where it isn't known"""
        q = quests.get(qid)
        if not q or not early(q) or depth > 20:
            return side
        if qid in memo:
            return memo[qid]
        memo[qid] = side   # (a loop in the data: the whole side)
        m = giver_home(q) & side
        pre = (q.get("pre") or []) + (q.get("pre1") or [])
        led = [p for p in pre if (quests.get(p) or {}).get("next") == qid] or pre
        for p in led:
            m |= whose(p, side, depth + 1)
        memo[qid] = m or side
        return memo[qid]
    narrowed = {}
    for qid, q in quests.items():
        races = q.get("races") or 0
        if not early(q):
            continue
        side = next((sd for sd in sides if races & sd == sd), 0)   # (the whole side: the data doesn't say whose)
        if not side:
            continue
        h = whose(qid, side)
        if h != side:
            narrowed[qid] = ((races & ~side) & ~((1 << 32) | (1 << 33))) | h
    for qid, m in narrowed.items():
        quests[qid]["races"] = m


def _map_yards(con) -> dict:
    """{the game's map: (width, height) in yards} as Goldfang measured them (wowgold.ingest: map_yards)"""
    try:
        return {int(m): (float(w), float(h)) for m, w, h in con.execute("SELECT map, w, h FROM map_yards")}
    except Exception:  # noqa: BLE001  (no table yet: Classic's sizes, guide.ZONE_YARDS)
        return {}


# what crafters buy from trade supplies vendors, and the capitals they're looked for in (supply_places): spices, flux,
# coal, thread, dyes, salt, bleach, vials, wood, stocks, dust of decay
SUPPLIES = (159, 2678, 2692, 3713, 2880, 3466, 18567, 3857, 2320, 2321, 4291, 8343, 14341, 2604, 2605, 6260, 4340, 4341, 2325,
            2324, 4289, 3371, 3372, 8925, 4470, 11291, 4399, 4400, 2928, 2930, 3777, 5173, 8923, 8924)
CAPITALS = (1637, 1638, 1497, 1519, 1537, 1657)
RANK_BOOKS = (16072, 16084, 16083)   # Expert Cookbook, Expert First Aid - Under Wraps, Expert Fishing - The Bass and You


def pre_lists(qid: int, s: dict, row) -> tuple[list[int], list[int]]:
    """(all of these first, one of these first): preQuestGroup and preQuestSingle, and the quest an item-started quest
    needs before its item drops or can be used, kept in the summary's field 34 (2026-12-20, the owner killing Silithid
    Searchers "for ages" for a Cracked Silithid Carapace: Parts of the Swarm needs The Swarm Grows (1147) first, and the
    route sent you without it. 8 quests have it, all item-started)"""
    ints = lambda v: [int(x) for x in (v or []) if isinstance(x, int)]   # noqa: E731
    pre_all, pre_any = ints(row(f"X-Quest-{qid}-12")), ints(row(f"X-Quest-{qid}-13"))
    drop = s.get(34)
    if isinstance(drop, int) and drop > 0 and drop not in pre_any:
        pre_any.append(drop)
    return pre_all, pre_any


def rep_rows(quests: dict, f: str) -> dict:
    """{faction: "quest[r][x]:reputation,..."} by level, the factions with 3 or more: r a repeatable one, x one for some
    classes or races of side f only (Reps.lua asks whether you're one of them for those alone)"""
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    per, whole = {}, (HORDE_RACES if f == "H" else ALLIANCE_RACES) | SKYBORNE[f]
    for q, x in sorted(quests.items(), key=lambda kv: (kv[1].get("lvl") or 0, kv[0])):
        marks = ("r" if x.get("repeat") else "") + ("x" if x.get("cls") or (x.get("races") and x["races"] & whole != whole) else "")
        for fac, amt in x.get("rep") or []:
            if fac not in OTHER_SIDE_FACTIONS[f]:   # (a quest lists both sides': the game gives you your own)
                per.setdefault(fac, []).append(f"{q}{marks}:{amt}")
    return {fac: ",".join(v) for fac, v in per.items() if len(v) >= 3}


def build(con, addons: str | None, drop_items: set | None = None, value_quest=None, factions=("H",),
          own_times: bool = True, own_drops: bool = True, route_cache=None, gather=None, value_steady=None,
          own_trainers: bool = True, route_steps: dict | None = None, not_in_game=None) -> dict:
    """{quests, npcs, objects, items, zones, drops}; {} without QuestieDB. drop_items: the items to list drop sources
    for in tooltips (usually everything with a price). value_quest(qid) -> {gold, xp} (questroute.Valuer.quest): what
    a quest pays all in (quest gold, reward items at what they sell for, the loot of the mobs it makes you kill).
    value_steady(qid): the same without the auction house (rewards at vendor prices, the kills' loot as their coin):
    "gs", what the levelling route counts (journey.LEVELLING_GOLD); value_quest's when it's not given.
    gather: the goal character's gathering professions ("Mining", "Herbalism", "Skinning"): the levelling route's gold
    selection counts them in a level's worth of farming time (journey.farm_rate)
    own_times: each quest's minutes from your own times and stalls where Goldfang learned them
    (wowgold.guide.learned_quests; the release package passes False: nothing of yours ships).
    own_drops: drop rates from your own looting where you've looted a mob OWN_MIN_CORPSES times (the release package
    passes False too: its rates are Classic's).
    own_trainers: the class trainer lists your characters' games read (wowgold.ingest.trainer_lists, per class and race:
    every character of it is guided by them); the release package passes False: game facts, but read in your play, held
    back like your times and drops until the owner says they ship.
    route_steps: the route to use (the release's checked one) instead of planning one. not_in_game: quest ids left out
    besides Questie's blacklist (the release's list: a player with QuestieDB and no Questie has no blacklist)"""
    if not addons or not Q.available(addons):
        return {}
    value_steady = value_steady or value_quest
    meta = Q._meta(addons)
    row = lambda k: Q._row(meta, k)

    def srow(k):
        """A scalar row: a map, or a plain list when its fields are 1..n."""
        r = row(k)
        if isinstance(r, list):
            return {i + 1: v for i, v in enumerate(r)}
        return r if isinstance(r, dict) else {}
    classic = {}
    try:
        C.ensure(con)
        # (what an object summons: classic_summon, by the quests' objectives below; read once the import's current)
        summons = {}
        for n, g in con.execute("SELECT npc, go FROM classic_summon"):
            summons.setdefault(int(n), []).append(int(g))
        for q, money, xp, kills, items, qtype, players in con.execute(
                "SELECT quest, money, xp, kills, items, qtype, players FROM classic_quests"):
            classic[int(q)] = (money, xp, json.loads(kills or "[]"), json.loads(items or "[]"), qtype or 0, players or 0)
    except Exception:  # noqa: BLE001  (gold and counts only add detail)
        pass
    timers = {}
    try:   # a timed quest's limit in seconds (classicdb VERSION 11; Classic's: Forever may differ, it's a guide)
        if "timer" in {r[1] for r in con.execute("PRAGMA table_info(classic_quests)")}:
            timers = {int(q): int(t) for q, t in con.execute("SELECT quest, timer FROM classic_quests WHERE timer > 0")}
    except Exception:  # noqa: BLE001
        timers = {}
    limits = {}
    try:   # who may take it, for the quests the Forever data leaves unmarked (an import before classicdb VERSION 7: races only)
        have = {r[1] for r in con.execute("PRAGMA table_info(classic_quests)")}
        extra = ", classes, skill, skillv" if {"classes", "skill", "skillv"} <= have else ", 0, 0, 0"
        for q, races, classes, skill, skillv in con.execute(f"SELECT quest, races{extra} FROM classic_quests"):
            limits[int(q)] = (int(races or 0), int(classes or 0), int(skill or 0), int(skillv or 0))
    except Exception:  # noqa: BLE001
        limits = {}
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    want_races = (HORDE_RACES | SKYBORNE["H"] if "H" in factions else 0) | (ALLIANCE_RACES | SKYBORNE["A"] if "A" in factions else 0)
    quests, want_n, want_o, want_i = {}, set(), set(), set()
    # (not in WoW Forever: Questie's blacklist as it judges Forever, and the data's placeholders; 2026-12-02, the
    # overnight research: a third of the quests the route couldn't place)
    not_real = Q.blacklist(addons) | {int(q) for q in (not_in_game or ())}
    for qid in _ids(meta, "Quest"):
        if qid in not_real:
            continue
        s = srow(f"X-Quest-{qid}-S")
        # who can take it (2026-11-22, the owner: "cross check it for other classes"): the Forever data's race and class
        # masks and the profession it needs; where it has none, Classic's (races for 6 quests: Winds in the Desert was
        # offered to the Alliance; a class for 1; a profession for 6, fishing's among them). Where both say, the Forever data's is kept (it
        # differs for ~80 quests, mostly Skyborne's bits and masks Forever widened or narrowed)
        c_races, c_cls, c_skill, c_skillv = limits.get(qid, (0, 0, 0, 0))
        races = s.get(6) or _classic_races(c_races)
        cls = s.get(7) or c_cls or (SORT_CLASS.get(s.get(17)) if isinstance(s.get(17), int) else None)
        skill = _skill(row(f"X-Quest-{qid}-18"), (c_skill, c_skillv))   # requiredSkill: {skill line, rank}
        if races and not (races & want_races):   # your characters' factions (release plan: no longer Horde only)
            continue
        name = s.get(1)
        if not isinstance(name, str) or not name or re.search(r"<NYI>|\bREUSE ?ME\b|^\[DEPRECATED\]", name, re.I):
            continue
        start, finish = _givers(row(f"X-Quest-{qid}-2")), _givers(row(f"X-Quest-{qid}-3"))
        # (no starter in Questie's data: the item the game itself says starts it, its item table's StartQuestID;
        # tools/startitems.py, 2026-12-02: The Old Key, Farholde Scouting Report, Memories of Rockard)
        if not (start["n"] or start["o"] or start["i"]) and qid in _START_ITEMS:
            start["i"] = list(_START_ITEMS[qid])
        obj = _objectives(row(f"X-Quest-{qid}-10"))
        money, xp, kills, items, qtype, players = classic.get(qid, (None, None, [], [], 0, 0))
        # a group quest (2026-11-17, the guide's solo/group setting): Classic's suggested players, its "group" type, or
        # a kill objective that's an elite, rare elite or boss (Questie's rank)
        elite = any(_is_elite(srow, n) for n in obj.get("n", []))
        # ...or an item only elites drop (2026-11-30 in game, the owner at Ceasing Operations, the Clearcutter Key from
        # the level 12 elite Venture Co. Clearcutter: "this quest is way too hard its elites"): every mob that drops it
        # is elite, and no object holds it
        elite = elite or any(_elite_item(row, srow, i) for i in obj.get("i", []))
        grp = players if players and players > 1 else (2 if qtype == 1 or elite else None)
        counts = {int(a): int(b) for a, b in list(kills) + list(items) if isinstance(a, int) and a > 0}
        ints = lambda v: [int(x) for x in (v or []) if isinstance(x, int)]
        pre_all, pre_any = pre_lists(qid, s, row)
        excl = ints(row(f"X-Quest-{qid}-16"))   # exclusiveTo: the same quest from another giver (you do one of them)
        rr = row(f"X-Quest-{qid}-26")   # reputationReward: [[faction, amount], ...] (the guide's reputation plans)
        rep_reward = [(int(a), int(b)) for a, b in (rr or []) if isinstance(a, int) and isinstance(b, int) and b > 0]             if isinstance(rr, list) and all(isinstance(x, list) and len(x) == 2 for x in rr) else []
        # "one of these first" never counts the quest itself or one it rules out (2026-11-17: the Orc and Tauren Call of
        # Earth each listed itself and the other two, so neither could ever be taken)
        pre_any = [p for p in pre_any if p != qid and p not in excl]
        val = None
        if value_quest:
            try:
                val = value_quest(qid)
            except Exception:  # noqa: BLE001  (the value only ranks quests)
                val = None
        sval = None
        if value_steady:
            try:
                sval = value_steady(qid)
            except Exception:  # noqa: BLE001
                sval = None
        quests[qid] = {"gv": int(val["gold"]) if val and val.get("gold") else None,
                       "gs": int(sval["gold"]) if sval and sval.get("gold") else None,
                       "gx": int(val["xp"]) if val and val.get("xp") else None,
                       "name": name, "lvl": s.get(5), "req": s.get(4), "zone": s.get(17), "next": s.get(22),
                       "src": s.get(11), "start": start, "finish": finish, "obj": obj, "pre": pre_all or None, "pre1": pre_any or None,
                       "cls": cls or None, "races": races or None, "skill": skill,
                       "repeat": bool((s.get(24) or 0) & 1) or None,
                       "excl": excl or None, "grp": grp, "rep": rep_reward or None,   # specialFlags 1: repeatable (the guide leaves them out)
                       "money": int(money) if money else None, "xp": int(xp) if xp else None,
                       "counts": counts or None, "timer": timers.get(qid),
                       # an escort (its completion text: "Escort Corporal Keeshan back to Redridge", "Protect Feero
                       # Ironhand"): the guide starts it at its own step, never earlier (2026-11-23)
                       "escort": bool(ESCORT.search(_trigger_text(row(f"X-Quest-{qid}-9")))
                                      or ESCORT_OBJ.search(" ".join(x for x in (row(f"X-Quest-{qid}-8") or [])
                                                                    if isinstance(x, str)))) or None}
        for g in (start, finish):
            want_n |= set(g["n"]); want_o |= set(g["o"]); want_i |= set(g["i"])
        want_n |= set(obj.get("n", [])); want_o |= set(obj.get("o", [])); want_i |= set(obj.get("i", []))
        if s.get(11):
            want_i.add(int(s[11]))
        # the items it needs in your bags before an objective can be done (requiredSourceItems: 2026-11-27 in game, the
        # owner: Marla's Last Wish sent a level 4 to Marla's Grave without Samuel's Remains, which Samuel Fipps drops;
        # 118 quests have them, keys, shrine baubles and the like). The guide sends you for them first (Guide.lua)
        # an objective that's a place, no mob, object or item (the data's trigger: "Cleanse the Winterhoof Water Well",
        # "Explore the waters of the Forgotten Pools", where an escort ends): where it's done, for the guide's step to it.
        # 2026-12-05 in game, the owner's Winterhoof Cleansing, taken at level 8, still in his log at 20: the route had
        # its accept and hand-in and nothing between, and the hand-in waited for an objective no step sent him to
        trig = _trigger_place(row(f"X-Quest-{qid}-9"))
        if trig and not any(obj.get(x) for x in ("n", "o", "i")):
            quests[qid]["trig"] = trig
        need = [int(i) for i in (row(f"X-Quest-{qid}-21") or []) if isinstance(i, int) and i != s.get(11)]
        if need:
            quests[qid]["need"] = need
            want_i |= set(need)
        # a target summoned by using an object (classic_summon: Goggeroc by the Resonite Cask; 2026-12-08 in game, the
        # owner: "needed to click the stone and spawn goggeroc"): {npc: [objects]}, the objects' spawns shipped too
        use = {n: summons[n] for n in obj.get("n", []) if n in (summons or {})}
        if use:
            quests[qid]["use"] = use
            want_o |= {g for gs in use.values() for g in gs}
    # what a quest needs that its objectives don't say (wowgold.questnotes, 2026-12-01: Verog only comes when you kill
    # Kolkar), for the quests here: the guide shows it under the step
    notes = {}
    try:
        for q, n in con.execute("SELECT quest, note FROM classic_quest_notes ORDER BY quest, n"):
            if int(q) in quests:
                notes.setdefault(int(q), []).append(n)
    except Exception:  # noqa: BLE001  (an import before classicdb VERSION 16)
        notes = {}
    from .questnotes import EXTRA, USED_ON, used_note
    for q, n in EXTRA.items():   # (here too: the import's own are as old as the import)
        if q in quests and n not in notes.get(q, []):
            notes.setdefault(q, []).append(n)
    for q in USED_ON:   # (first: it's how the step gets done)
        if q in quests:
            notes.setdefault(q, []).insert(0, used_note(q))
    db_notes = {q: " ".join(v) for q, v in notes.items()}
    # the world event each event quest belongs to (wowgold.events: Details > Events; they leave the Quests tab's lists)
    from . import events as EV
    try:
        classic_ev = {}
        for q, e in con.execute("SELECT quest, event FROM classic_quest_events"):
            classic_ev.setdefault(int(q), set()).add(e)
    except Exception:  # noqa: BLE001  (an import before classicdb VERSION 8: the categories alone)
        classic_ev = {}
    for q, e in EV.classify(quests, classic_ev).items():
        quests[q]["ev"] = e
    # a crafted item it needs (2026-12-11 in game, the owner at Pixel: "I cant do this quest because I dont have the
    # gun": Warsong Supplies needs her Warsong Saw Blades, and she only gives them for a Deadly Blunderbuss, which nothing
    # drops or sells): the item it comes down to, so the guide asks before sending you
    for qid, item in _crafted_needs(con, row, quests).items():
        quests[qid]["craft"] = item
    items = {}
    for iid in sorted(want_i):
        s = srow(f"X-Item-{iid}-S")
        drops = [int(x) for x in (row(f"X-Item-{iid}-2") or []) if isinstance(x, int)]
        odrops = [int(x) for x in (row(f"X-Item-{iid}-3") or []) if isinstance(x, int)]
        # (none: inside another item, a container: what drops that, 2026-12-02: Ship Schedules in a Pirate's Footlocker
        # the Bloodsail pirates drop; Questie's itemDrops, the item's field 4)
        if not drops and not odrops:
            for box in (row(f"X-Item-{iid}-4") or []):
                if isinstance(box, int):
                    drops += [int(x) for x in (row(f"X-Item-{box}-2") or []) if isinstance(x, int) and int(x) not in drops]
                    odrops += [int(x) for x in (row(f"X-Item-{box}-3") or []) if isinstance(x, int) and int(x) not in odrops]
        items[iid] = {"name": s.get(1), "n": drops[:20] or None, "o": odrops[:10] or None}
        want_n |= set(drops[:20]); want_o |= set(odrops[:10])
        # nothing drops it and nothing holds it: who sells it (2026-11-28 in game, the owner at Gretchen Dedmar: "she
        # requires thread you never told me to buy", The Chill of Death's Coarse Thread). The guide sends you to the
        # nearest of your faction's
        if not drops and not odrops:
            sellers = [int(x) for x in (row(f"X-Item-{iid}-14") or []) if isinstance(x, int)]
            if sellers:
                items[iid]["v"] = sellers
                want_n |= set(sellers)
    # drop sources for tooltips: which Forever mobs drop it (Questie), with a rate (yours, else Classic's)
    drops, shown = {}, {}   # (shown: the tooltip's, where a quest's item has better ones to hunt than the route's list)
    classic, own = _drop_rates(con)
    if not own_drops:
        own = {}
    for iid in sorted(set(drop_items or ()) | set(items)):
        srcs = [int(x) for x in (row(f"X-Item-{iid}-2") or []) if isinstance(x, int)]
        if not srcs and iid in classic:
            # Questie leaves out drops that nearly everything has (cloth): Classic's best sources that exist on Forever,
            # normal hostile mobs only (rares and bosses aren't where you farm cloth; guards aren't either)
            best = sorted(classic[iid].items(), key=lambda kv: -kv[1])
            for nid, _ in best:
                srow_ = srow(f"X-Npc-{nid}-S")
                if srow_.get(1) and not srow_.get(6) and not srow_.get(13):   # normal, and not a faction's guard or townsfolk
                    srcs.append(nid)
                if len(srcs) >= DROP_SOURCES * 3:
                    break
        if not srcs:
            continue
        rated = []
        for nid in srcs:
            if iid in own and nid in own[iid]:
                rated.append((own[iid][nid][0], nid, 1))
            elif iid in classic and nid in classic[iid]:
                rated.append((classic[iid][nid], nid, 0))
            else:
                rated.append((-1.0, nid, 2))
        rated.sort(key=lambda x: -x[0])
        if iid not in items:   # (a quest's items as they were: the route's times are worked out from them)
            rated = farm_first(rated, srow, lambda n: sum(len(v) for v in _spawns(row(f"X-Npc-{n}-7"), 50).values()))
            if not rated:
                continue
            rated = rated[:DROP_SHOWN]
        elif iid in (drop_items or ()):   # (the tooltip's own: "Moss Agate drops from Greater Healing Ward", 2026-12-23)
            show = farm_first(rated, srow, lambda n: sum(len(v) for v in _spawns(row(f"X-Npc-{n}-7"), 50).values()))[:DROP_SHOWN]
            if show:
                shown[iid] = show
                want_n |= {nid for _, nid, _ in show}
        drops[iid] = rated[:DROP_SOURCES]
        want_n |= {nid for _, nid, _ in drops[iid]}
    # services: spirit healers, flight masters, inns, repair, trainers, mailboxes (the guide's death helper, /gf near,
    # travel): one string per kind, "id@friendly to@name@spawns#..." (memory: a row per NPC cost 100 KB over budget)
    from .gamedata import mailboxes, services
    svc, svc_zones = {}, set()
    kinds = dict(services(addons))
    kinds["mail"] = mailboxes(addons)
    # the rank books, as services "Book<item>" (2026-12-08, the owner at the fishing trainer for Expert: "he cant train
    # it"; "what vendor?"): Cooking's, First Aid's and Fishing's Expert is a book a vendor sells, not the trainer's.
    # Who sells each, from the Classic vendor table (Wulan and Shandrina the cookbook, Old Man Heming the fishing book)
    for item in RANK_BOOKS:
        try:
            ids = sorted({int(r[0]) for r in con.execute("SELECT npc FROM classic_vendor WHERE item=?", (item,))})
        except Exception:  # noqa: BLE001  (no Classic import: none)
            ids = []
        if ids:
            kinds[f"Book{item}"] = ids
    # a profession's trainers that teach a rank, as "<profession> <rank>" ("Blacksmithing Expert"), where they aren't all
    # of its trainers: the next rank's line pointed at the nearest trainer, who may not teach it (2026-12-14, the owner
    # sent to Karn Stonehoof in Thunder Bluff for Expert Blacksmithing: "Karn doesn't teach expert")
    try:
        taught = {}
        for npc, prof, rank in con.execute("SELECT npc, prof, rank FROM classic_prof_rank"):
            taught.setdefault((prof, rank), set()).add(int(npc))
    except Exception:  # noqa: BLE001  (no Classic import: the full lists)
        taught = {}
    for (prof, rank), who in sorted(taught.items()):
        ids = kinds.get(prof)
        if ids and rank in ("Journeyman", "Expert", "Artisan"):
            some = [i for i in ids if i in who]
            if some and len(some) < len(ids):
                kinds[f"{prof} {rank}"] = some
    for kind, ids in kinds.items():
        parts = []
        for i in ids:
            s = srow(f"X-Object-{i}-S" if kind == "mail" else f"X-Npc-{i}-S")
            sp = _spawns(row(f"X-Object-{i}-4" if kind == "mail" else f"X-Npc-{i}-7"), MAX_SPAWNS)
            if s.get(1) and sp:
                f = "" if kind == "mail" else (s.get(13) or "")
                name = str(s.get(1)).replace("@", " ").replace("#", " ")
                parts.append(f"{int(i)}@{f}@{name}@{_spraw(sp)}")
                svc_zones |= set(sp)
        if parts:
            svc[kind] = "#".join(parts)
    try:
        sold = {(int(n), int(i)) for n, i in con.execute("SELECT npc, item FROM classic_vendor")}
    except Exception:  # noqa: BLE001  (no Classic import: the arrow goes on to the next step it has a place for)
        sold = set()
    sellers = {}
    for n in {n for n, i in sold if i in SUPPLIES}:
        s, sp = srow(f"X-Npc-{n}-S"), _spawns(row(f"X-Npc-{n}-7"), MAX_SPAWNS) or {}
        sp = {a: v for a, v in sp.items() if a in CAPITALS}
        if s.get(1) and sp:
            sellers[n] = (str(s.get(1)), s.get(13) or "", sp)
    svc.update(supply_places(sellers, sold))
    from .routetime import flights   # (the route's time: the trips by the flight paths, as the guide has you take them)
    fl = flights(svc.get("flight", ""))
    # class training (the guide's "train" step): per class, the levels a class trainer has something new and what it
    # costs, from cmangos (public data, this ships)
    train = {}
    try:
        from .gamedata import CLASS_IDS
        for cls, level, cost in con.execute("SELECT cls, level, SUM(cost) FROM classic_trainer GROUP BY cls, level"):
            name = CLASS_IDS.get(int(cls))
            if name and 1 < int(level) <= 60:
                train.setdefault(name, {})[int(level)] = int(cost or 0)
    except Exception:  # noqa: BLE001  (no Classic import: no training steps)
        train = {}
    # each spell itself (2026-11-22 in game: a level 3 warlock at Nartok wasn't told to train Immolate: the level 1 spells
    # were left out, and the step went by the level Goldfang first saw you): "level:copper:spell you learn[:races]", the
    # game checks your spellbook (Guide.lua's ns.TrainDue); a priest's racial spells only for those races
    spells = {}
    try:
        from .gamedata import CLASS_IDS
        rows = con.execute("SELECT t.cls, t.level, t.cost, l.learn, l.name, l.first FROM classic_trainer t "
                           "JOIN classic_trainer_learn l ON l.spell = t.spell WHERE t.level BETWEEN 1 AND 60 ORDER BY t.cls, t.level, l.learn").fetchall()
        taught = {}
        for cls, _, _, learn, _, _ in rows:
            taught.setdefault(cls, set()).add(learn)
        for cls, level, cost, learn, name, first in rows:
            c = CLASS_IDS.get(int(cls))
            if c:
                races = RACIAL_SPELLS.get(name)
                # its chain's first rank, when the trainer doesn't teach that one: a talent's (Holy Nova, Mortal Strike)
                # or a quest's (Searing Totem) rank 1; only for those who have it (2026-11-22, the owner: "all classes
                # races and specs")
                need = first if first and first != learn and first not in taught[cls] else None
                spells.setdefault(c, []).append(f"{int(level)}:{int(cost or 0)}:{int(learn)}"
                                                + (f":{races or ''}:{need}" if need else (f":{races}" if races else "")))
    except Exception:  # noqa: BLE001  (an import before classicdb VERSION 9: the per-level costs alone)
        spells = {}
    # each class trainer's own list as your characters' games read it (2026-11-28, the owner: a list one character
    # recorded helps every character of that class and race): "Name|Rank" -> "level:cost[:what it needs first]"
    recorded = {}
    if own_trainers:
        from .ingest import trainer_lists
        recorded = trainer_lists(con)
    hostile = set()
    for q in quests.values():
        hostile |= set(q["obj"].get("n", []))
    for it in items.values():
        hostile |= set(it["n"] or [])
    npcs = {}
    for nid in sorted(want_n):
        s = srow(f"X-Npc-{nid}-S")
        if not s.get(1):
            continue
        npcs[nid] = {"name": shown_name(s.get(1)), "min": s.get(4), "max": s.get(5) or s.get(4), "zone": s.get(9),
                     "f": s.get(13) or None, "spawns": _spawns(row(f"X-Npc-{nid}-7"), HOSTILE_MAX_SPAWNS if nid in hostile else MAX_SPAWNS)}
        if nid not in hostile:   # (a quest giver or hand-in: where to look for one that walks)
            path = _path(row(f"X-Npc-{nid}-8"))
            if path:
                npcs[nid]["path"] = path
    objects = {}
    for oid in sorted(want_o):
        s = srow(f"X-Object-{oid}-S")
        if not s.get(1):
            continue
        objects[oid] = {"name": shown_name(s.get(1)), "zone": s.get(5), "spawns": _spawns(row(f"X-Object-{oid}-4"), MAX_SPAWNS)}
    # downstairs or upstairs (2026-11-27: the Captured Scarlet Zealot in the Brill inn's cellar), and the routes the quest
    # data has none for, from Classic's (wowgold.floors, classicdb.walks)
    _classic_places(con, npcs, objects, {nid: srow(f"X-Npc-{nid}-S").get(1) for nid in npcs},
                    {oid: srow(f"X-Object-{oid}-S").get(1) for oid in objects}, hostile)
    _inside_dungeons(row, quests, npcs, objects, hostile, addons)
    used_zones ={q["zone"] for q in quests.values() if isinstance(q["zone"], int) and q["zone"] > 0} | svc_zones
    used_zones |= {q["trig"][0] for q in quests.values() if q.get("trig")}
    for x in list(npcs.values()) + list(objects.values()):
        used_zones |= set(x["spawns"])
        if isinstance(x.get("zone"), int):
            used_zones.add(x["zone"])
    zn = Q._zones(addons)
    ui = _ui_maps(addons)
    # (Goldfang's older route order, route_order, went 2026-12-16: the addon reads each quest's place on the route it
    # follows, Goldfang_Guide's GuideRouteAt; the guide review found 707 of its quests on neither levelling route)
    db = {"quests": quests, "npcs": npcs, "objects": objects, "items": items, "drops": drops, "dropsShown": shown, "flights": fl,
          "zones": {z: zn[z] for z in sorted(used_zones) if z in zn},   # (the guide drops dungeon quests by zone name)
          "notes": db_notes}
    _home_class_quests(db)
    # hostile mobs' camps, for the arrow to go round those well over you (wowgold.camps, Danger.lua)
    try:
        from . import camps as CM
        db["camps"] = CM.build(addons)
    except Exception:  # noqa: BLE001  (the arrow goes straight without them)
        db["camps"] = {}
    # each zone's size as the game gives it (Goldfang measures them: GoldfangDB.mapYards), by name: walking times
    # the best mob farms per level for each side (wowgold.mobfarm.level_farms): the gold selection's worth of gold in time,
    # and where the game sends you to farm when you're behind for your mount (2026-11-24, the owner)
    try:
        from .mobfarm import level_farms
        db["farms"] = {f: theirs_out(level_farms(con, addons, f), f, zn) for f in factions}
        for per in db["farms"].values():
            for farms in per.values():
                used_zones.update(x["area"] for x in farms)
    except Exception:  # noqa: BLE001  (only adds: the gold selection goes by quests alone without it)
        db["farms"] = {}
    measured = _map_yards(con)
    db["yards"] = {zn[z]: measured[m] for z, m in ui.items() if z in zn and m in measured}
    from .guide import set_zones
    set_zones(db)
    # (after set_zones: its reach goes by each zone's size. 2026-12-18: worked out before it, a release built in a fresh
    # process measured every zone at the default size and the route check, a build in it before, at the real ones, so the
    # check judged routes on another fpq than players got: a Horde warrior 3 h slower to 60 on the shipped one)
    fpq = _fp_quests(svc.get("flight", ""), quests, npcs)
    from .standings import apply as standings_kills
    standings_kills(db, factions)   # (the kills a standing with a faction takes, as the quest's own; 2026-12-28)
    try:   # done as you go: spread over the zone and thin on the ground (wowgold.camps.mark_sparse)
        from . import camps as CM
        CM.mark_sparse(db, addons)
    except Exception:  # noqa: BLE001  (journey.is_spread from the route data alone)
        pass
    nodes = {}
    try:   # gathering nodes: the skill each needs and the zones with most (the profession guide)
        from .gamedata import gather_nodes
        from .gathering_ref import has_yield, node_skills, skillup_tables
        need = node_skills(skillup_tables(addons))   # (the same skills as the companion's plan: 2026-12-01)
        for name, per in gather_nodes(addons, con).items():
            if not has_yield(name):
                continue
            prof, skill = need[name]
            nodes[name] = node_row(prof, skill, per)
            used_zones.update(z for i, z in enumerate(sorted(per, key=lambda z: -per[z][0])) if i < NODE_ZONES or per[z][0] >= NODE_UP)
    except Exception:  # noqa: BLE001  (only adds)
        nodes = {}
    node_gph, zone_level = {}, {}
    try:   # gathering for your mount (2026-11-24, the owner: "add gathering to the farm stops"): a node's worth an hour
        from .gathering_ref import node_gph as _node_gph
        node_gph = _node_gph(con, list(nodes))
    except Exception:  # noqa: BLE001  (only adds)
        node_gph = {}
    by_zone = {}   # each zone's usual level (its quests' middle one): where a gathering stop suits your level
    for x in quests.values():
        if isinstance(x.get("zone"), int) and x["zone"] > 0 and x.get("lvl"):
            by_zone.setdefault(x["zone"], []).append(x["lvl"])
    zone_level = {z: sorted(v)[len(v) // 2] for z, v in by_zone.items() if len(v) >= 5}
    # (the gold selection goes by them: the goal character's gathering is worth its time, journey.farm_rate)
    db["nodes"], db["nodeGph"], db["zoneLevel"] = nodes, node_gph, zone_level
    db["gather"] = sorted(gather or ())
    try:   # the levelling guide's steps (wowgold.guide): accept, objectives, hand in, per faction
        from .guide import build_steps, learned_quests
        # (2026-11-22, the owner wants the companion to use your own quest times: the Fast path's XP a minute from how
        # long each quest took you, where Goldfang learned it; and a step you got stuck on, "Lower its priority": its
        # stall is its minutes when that's slower. Quests.lua's minutes stay the estimate: the game puts yours on itself)
        db["learned"] = learned_quests(con) if own_times else {}
        if route_steps is not None:
            # (a route given, the one the route guard judged: the release's, 2026-11-28; each quest's minutes from the data
            # of now, the quests guide.NOT_LEVELLING leaves out taken out, as _cached_steps does with a kept route)
            from .guide import plan_minutes, route_quests
            plan_minutes(db)
            # (and a quest the quest data here hasn't: a player's copy older than the release's, 2026-12-02)
            have = set(db.get("quests") or {})
            gone = {q for v in route_steps.values() for q in route_quests(v)} - have
            steps = kept_steps({k: v for k, v in route_steps.items() if k.split(".", 1)[0] in factions}, db, gone)
        else:
            steps = _cached_steps(db, factions, route_cache) if route_cache else build_steps(db, factions)
    except Exception as e:  # noqa: BLE001  (the quest database works without it)
        # (said: a release stops on it, and a player's guide stays the one it had. Silent, it shipped quests with no
        # guide; 2026-12-22, a review)
        steps, db["guide_error"] = {}, f"{type(e).__name__}: {e}"
    reps = {}
    try:   # reputation: per faction, the quests that give it, for each side's guide
        from .guide import guide_quests
        for f in factions:
            mine = guide_quests(db, f, dungeons=True, repeatables=True)
            reps[f] = rep_rows(mine, f)
    except Exception:  # noqa: BLE001  (only adds)
        reps = {}
    dungeons = {}
    try:   # the dungeon guides: each dungeon's quests, when it's worth most, the run's steps
        from .gamedata import dungeons as dungeon_table
        from .guide import dungeon_guides
        table = dungeon_table(addons)
        for f in factions:
            dungeons[f] = dungeon_guides(db, f, table)
            for d in dungeons[f].values():
                used_zones.update(a for a, _, _ in d["entrances"])
    except Exception:  # noqa: BLE001  (only adds)
        dungeons = {}
    # the levelling routes' long carries out (_long_out_of: the release's route and this PC's export, not a route built
    # here afresh, the tests'), after the dungeons: their quests and what they need first stay
    if route_steps is not None or route_cache:
        try:
            from .guide import drop_quests
            steps = {k: drop_quests(v, _long_out_of(k, v, db, dungeons)) for k, v in steps.items()}
        except Exception:  # noqa: BLE001  (as the steps above: the quest database works without it)
            pass
    drun = {}
    try:   # each dungeon run's time and mob XP by level, and the route's XP an hour: when a run's worth it (Dungeons.lua)
        from .routetime import dungeon_worth
        drun = dungeon_worth(db, steps, dungeons)
    except Exception:  # noqa: BLE001  (only adds: without it the guide offers runs as before)
        drun = {}
    events = {}
    try:   # the event guides: each event's quests for your side, in walking order (Events.lua)
        from .guide import event_guides
        events = {f: event_guides(db, f) for f in factions}
    except Exception:  # noqa: BLE001  (only adds)
        events = {}
    return {"steps": steps, "guide_error": db.get("guide_error"), "quests": quests, "npcs": npcs, "objects": objects, "items": items, "drops": drops,
            "dropsShown": shown, "svc": svc, "fpq": fpq, "dungeons": dungeons, "drun": drun, "reps": reps, "nodes": nodes, "events": events, "farms": db.get("farms") or {},
            "camps": db.get("camps") or {},   # (2026-11-25: left out here, the installed data had none and the arrow went straight)
            "notes": db.get("notes") or {},   # (2026-12-01: likewise, the release had "ns.qdb.notes = {}")
            "trig": {q: x["trig"] for q, x in quests.items() if x.get("trig")},   # (a place objective: _trigger_place)
            "nodeGph": node_gph, "zoneLevel": zone_level, "gather": db.get("gather") or [],
            "train": {c: ",".join(f"{lv}:{cost}" for lv, cost in sorted(t.items())) for c, t in train.items()},
            "trainSpells": {c: ",".join(v) for c, v in spells.items()},
            "trainerLists": recorded,
            "pp": pickpocket(con, npcs, hostile),
            "zones": {z: zn[z] for z in sorted(used_zones) if z in zn},
            "maps": {z: ui[z] for z in sorted(used_zones) if ui.get(z)},
            "_route_pending": db.get("_route_pending")}   # (a new route to judge: wowgold.routeguard, from the export)


# ----------------------------------------------------------------------------- Quests.lua

from .luapack import lua_str, packed  # noqa: E402

def _lua_str(s) -> str:
    # (one line, NULs dropped: Quests.lua and GuideData.lua ship, and come out as they always have)
    return lua_str(str(s).replace("\0", ""), oneline=True)


def _num(x) -> str:
    return "nil" if x is None else str(int(x))


FP_QUEST_YARDS = 200   # a quest given or handed in this close to a flight master: you've stood by him
FP_QUEST_MAX = 12


def _fp_quests(flight: str, quests: dict, npcs: dict) -> dict:
    """{flight master: "quest,quest,..."}: quests given or handed in within FP_QUEST_YARDS of him (2026-12-10, a first
    login at level 30 by Michael Garrett in Undercity was told to get the flight path: Goldfang can't trust the game's
    word on which flight paths you have till it has seen your flight map, so until then one of these done counts)."""
    from .guide import yd_per_pct
    at = {}   # (zone, npc) -> its points there
    for nid, n in npcs.items():
        for z, pts in (n.get("spawns") or {}).items():
            at[(z, nid)] = pts
    out = {}
    for entry in (flight or "").split("#"):
        bits = entry.split("@")
        if len(bits) != 4:
            continue
        fid, raw = int(bits[0]), bits[3]
        near = []
        for part in raw.split("|"):
            z, _, xs = part.partition(":")
            v = [float(c) for c in xs.split(",") if c]
            if not z or len(v) < 2:
                continue
            z, fx, fy = int(z), v[0], v[1]
            reach = FP_QUEST_YARDS / yd_per_pct(z)
            for qid, q in sorted(quests.items()):
                hit = False
                for part_ in ("start", "finish"):
                    for nid in ((q.get(part_) or {}).get("n") or []):
                        for x, y in at.get((z, nid), ()):
                            if (x - fx) ** 2 + (y - fy) ** 2 <= reach ** 2:
                                hit = True
                if hit and qid not in near:
                    near.append(qid)
        if near:
            out[fid] = ",".join(str(q) for q in near[:FP_QUEST_MAX])
    return out


def _spraw(sp) -> str:
    """Spawns as one string, "zone:x,y,x,y|zone:x,y" (memory: decoded by the addon only when a pin or lookup needs it)."""
    return "|".join(f"{int(z)}:" + ",".join(f"{x:g},{y:g}" for x, y in pts) for z, pts in sp.items()) if sp else ""


def _sppack(sp) -> str:
    """Spawns as the NPCs' and objects' rows have them (quests format 2, 2026-12-22 memory pass: the coordinates as text
    were 440 KB of the addon's memory): "zone!" then two characters a coordinate, its tenths of a percent in base 32 from
    "0" up (QuestDB.lua's spawns reads both). A zone with one that doesn't fit so (more decimals, off the map) as text"""
    out = []
    for z, pts in (sp or {}).items():
        t = [round(v * 10, 6) for p in pts for v in p[:2]]
        if t and all(v == int(v) and 0 <= v < 1024 for v in t):
            out.append(f"{int(z)}!" + "".join(chr(48 + int(v) // 32) + chr(48 + int(v) % 32) for v in t))
        else:
            out.append(_spraw({z: pts}))
    return "|".join(out)


def _sp(sp) -> str:
    return _lua_str(_spraw(sp)) if sp else "nil"


def _csv(xs) -> str:
    return ",".join(str(int(x)) for x in xs) if xs else ""


def _grp(g) -> str:
    """{npcs, objects, items} as "n,n;o,o;i,i", trailing empties dropped ("123" = one NPC)."""
    if not g:
        return ""
    return ";".join((_csv(g.get("n")), _csv(g.get("o")), _csv(g.get("i")))).rstrip(";")


def _mins(q: dict) -> str | None:
    """A quest's minutes for Quests.lua: the estimate alone ("est", wowgold.guide.build_steps; else "mins", a quest the
    guide didn't plan), never your own times: the game puts those on itself (Learn.lua's ns.QuestMinutes; 2026-11-22
    review: with yours here too they were held to a quarter..4x twice). None for 0: the game reads no estimate."""
    m = q.get("est", q.get("mins"))
    return ("%g" % m) if m else None


FLOOR_CODE = {-1: "d", 1: "u", "in": "i"}   # an NPC's or object's floor in Quests.lua: downstairs, upstairs, inside
                                            # its zone, a dungeon (_inside_dungeons); nothing: the ground


def _crafted_needs(con, row, quests: dict) -> dict:
    """{quest: item} for the quests (of `quests`) that need an item you can only have made or buy: nothing drops it
    (Questie's or Classic's drops, a container's), no object holds it, no vendor sells it, no node, skin or pocket gives
    it, no quest hands it out at the start, and it isn't a quest item (class 12: pieces you put together yourself). An
    item a quest rewards counts when every quest that gives it needs such an item (Pixel's blades for her gun)."""
    import json
    reward_of, needs = {}, {}
    try:
        for q, fixed, choice, its in con.execute("SELECT quest, fixed, choice, items FROM classic_quests"):
            for part in (fixed, choice):
                for x in json.loads(part or "[]"):
                    if isinstance(x, list) and x:
                        reward_of.setdefault(int(x[0]), set()).add(int(q))
            needs[int(q)] = [int(x[0]) for x in json.loads(its or "[]") if isinstance(x, list) and x]
    except Exception:  # noqa: BLE001  (no Classic import: nothing known)
        return {}

    def items_of(table):
        try:
            return {int(r[0]) for r in con.execute(f"SELECT DISTINCT item FROM {table}")}
        except Exception:  # noqa: BLE001  (an import without the table)
            return set()
    world = set()
    for t in ("classic_drops", "classic_quest_drops", "classic_vendor", "classic_skin", "classic_pickpocket", "classic_node"):
        world |= items_of(t)
    try:
        # (a quest item: class 12, or bound as one, bonding 4: pieces you put together, Pamela's Doll)
        klass = {int(i): (12 if b == 4 else c) for i, c, b in con.execute("SELECT item, class, bonding FROM classic_items")}
    except Exception:  # noqa: BLE001
        return {}
    given = {int(q["src"]) for q in quests.values() if isinstance(q.get("src"), int)}

    def questie_source(it):
        for f in (2, 3, 14, 4):
            v = row(f"X-Item-{it}-{f}")
            if isinstance(v, list) and any(isinstance(x, int) for x in v):
                return True
        return False
    memo: dict = {}

    def crafted(it):
        if it in memo:
            return memo[it]
        memo[it] = None   # (a loop: not crafted)
        res = None
        if it in reward_of:
            found = []
            for q in reward_of[it]:
                found.append(next((c for c in (crafted(n) for n in needs.get(q, [])) if c), None))
            res = found[0] if found and all(found) else None
        elif it not in world and it not in given and klass.get(it) not in (None, 12) and not questie_source(it):
            res = it
        memo[it] = res
        return res
    out = {}
    for qid in quests:
        for it in needs.get(qid, []):
            c = crafted(it)
            if c:
                out[qid] = c
                break
    return out


def _row(*fields) -> str:
    """A row as one TAB-separated string (2026-11-15 memory pass: a string costs a fraction of a table; Goldfang splits
    it when something looks the row up). Empty field = nil. Unquoted: render() packs the rows (luapack, 2026-11-21)."""
    return "\t".join("" if f is None else str(f) for f in fields)


# what only the levelling guide reads (Goldfang Guide's GuideData.lua since 2026-11-29, the owner: "do the memory
# follow-up too"): ~400 KB a player who unticks the guide doesn't load. The rest stays in Goldfang's Quests.lua (the
# tracker, quest values, farms, services and the learning read it)
GUIDE_KEYS = frozenset({"steps", "dsteps", "drun", "esteps", "camps", "rep", "train", "trainSpells", "trainerLists", "dungeons",
                        "events", "notes", "trig"})


def split_text(text: str, guide_fmt: int | None = None) -> tuple[str, str]:
    """a whole Quests.lua's text (render's) as (Goldfang's Quests.lua, Goldfang Guide's GuideData.lua): each
    ns.qdb.<key> assignment, and the comments just before it, in the guide's file when its key is a GUIDE_KEYS one"""
    core, guide, pending = [], [], []
    for line in text.split("\n"):
        if line.startswith("--"):
            pending.append(line)
            continue
        m = re.match(r"ns\.qdb\.(\w+)\s*=", line)
        dest = guide if (m and m.group(1) in GUIDE_KEYS) else core
        dest.extend(pending)
        pending = []
        dest.append(line)
    core.extend(pending)
    at = re.search(r"ns\.qdbAt = (\d+)", text)
    head = ["-- Generated by WoWGold (python -m wowgold.addon export) from public quest data (sources and licences: CREDITS.md).",
            "-- Do not edit; it is overwritten. The levelling guide's part of Goldfang's quest database (Quests.lua).",
            WRITTEN_BY + writer_version(),
            "local _, ns = ...", _stamp("guide", guide_fmt), f"ns.qdbGuideAt = {at.group(1) if at else 0}",
            "ns.qdb = ns.qdb or {}"]
    return "\n".join(core).rstrip("\n") + "\n", "\n".join(head + guide).rstrip("\n") + "\n"


def _stamp(kind: str, fmt: int | None = None) -> str:
    """the data format and version line (wowgold.dataformat: the addon reads only the formats it knows)"""
    from .dataformat import stamp
    return stamp(kind, fmt=fmt).rstrip()


WRITTEN_BY = "-- written by Goldfang "   # (+ the version: wowgold.companion's sync_addon writes the data again when it isn't its own)


def writer_version() -> str:
    """the version of the Goldfang that writes the data (its addon's toc, as the companion carries it)"""
    import re as _re
    from .paths import resource_root
    try:
        text = (resource_root() / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8")
        m = _re.search(r"^## Version:\s*(\S+)", text, _re.M)
        return m.group(1) if m else "?"
    except OSError:
        return "?"


def written_by(text: str) -> str | None:
    """the version a Quests.lua or GuideData.lua was written by (its WRITTEN_BY line), or None"""
    for line in text.splitlines()[:6]:
        if line.startswith(WRITTEN_BY):
            return line[len(WRITTEN_BY):].strip() or None
    return None


def supply_places(sellers: dict, sold: set) -> dict:
    """Where the capitals' vendors of crafting supplies are, for the Gold and Professions tabs' arrow (2026-12-26, the
    owner: "can the arrow swap depending on tab?"; Services.lua's ns.SupplyKind). sellers: {npc: (name, friendly to,
    spawns)}, sold: {(npc, item)}. Items the same vendors sell share a letter: "sup" = "a:2678,2692;b:2880", and each
    vendor of "supplies" has its letters after its side ("Hab")"""
    by = {}
    for i in SUPPLIES:
        who = frozenset(n for n in sellers if (n, i) in sold)
        if who:
            by.setdefault(who, []).append(i)
    if not by:
        return {}
    groups = sorted(by.items(), key=lambda kv: kv[1])[:26]
    letter = lambda k: chr(ord("a") + k)   # noqa: E731
    clean = lambda t: t.replace("@", " ").replace("#", " ")   # noqa: E731
    rows = []
    for n in sorted(sellers):
        name, side, sp = sellers[n]
        has = "".join(letter(k) for k, (who, _) in enumerate(groups) if n in who)
        if has:
            rows.append(f"{int(n)}@{side or 'AH'}{has}@{clean(name)}@{_spraw(sp)}")
    return {"supplies": "#".join(rows), "sup": ";".join(f"{letter(k)}:" + ",".join(map(str, ids)) for k, (_, ids) in enumerate(groups))}


def class_key(quests: dict) -> set:
    """killtime.key_quests that the data has, and every quest before one in its chain (its pre, pre1 and the quests
    whose next it is), so the chain that leads to a key quest comes first with it"""
    from .killtime import key_quests
    before: dict = {}
    for q, x in quests.items():
        n = x.get("next")
        if n:
            before.setdefault(n, []).append(q)
    out, todo = set(), [q for q in key_quests() if q in quests]
    while todo:
        q = todo.pop()
        if q in out or q not in quests:
            continue
        out.add(q)
        x = quests[q]
        todo += [p for p in (x.get("pre") or []) + (x.get("pre1") or []) if isinstance(p, int) and p > 0]
        todo += before.get(q, [])
    return out


SIDE_RACES = {4294967373: "A", 8589934770: "H"}   # every race of a side (QuestDB.lua's SIDE_RACES; quests format 3)


def _races(v, fmt: int | None):
    return None if v is None else int(v) if fmt in (1, 2) else SIDE_RACES.get(int(v), int(v))


def render_parts(db: dict, at: int, fmt: int | None = None) -> tuple[str, str]:
    """(Goldfang's Quests.lua, Goldfang Guide's GuideData.lua): split_text of render's"""
    return split_text(render(db, at, fmt), guide_format(fmt))


def guide_format(fmt: int | None) -> int | None:
    """the guide's format that goes with a quests format (an addon that reads quests 3 reads guide 2: they came together)"""
    return 1 if fmt in (1, 2) else None


def render(db: dict, at: int, fmt: int | None = None) -> str:
    """Quests.lua. Positional rows (memory): see the field comments. fmt: the quests format (dataformat.write_format: 1
    for an addon from before 2, its coordinates as text; 2 before a side's races were its letter and the camps packed)"""
    from . import camps as CM
    camps = str if fmt in (1, 2) else CM.pack
    places = _spraw if fmt == 1 else _sppack
    L = ["-- Generated by WoWGold (python -m wowgold.addon export) from public quest data (sources and licences: CREDITS.md).",
         "-- Do not edit; it is overwritten.",
         WRITTEN_BY + writer_version(),
         "local _, ns = ...", _stamp("quests", fmt), f"ns.qdbAt = {int(at)}", "local Z = {}",
         "ns.qdb = { zones = Z }",
         "-- quests, NPCs, objects, items and drops are packed (Pack.lua: ~24 rows a string, id=row), a row each as below",
         "-- Q[id] = {name, level, required level, zone, start {npcs, objects, items}, finish {...}, objectives {npcs, objects, items},",
         "--          all of these first, next in chain, money, xp, counts {[id] = n}, source item, any one of these first, class mask,",
         "--          gold all in (money + rewards at what they sell for + the loot of its kills), xp all in (with the kills),",
         "--          races that can take it (bit 2^(race id - 1); A, H: a side's; empty = any), the quests it rules out (you do one of them),",
         "--          players it needs (a group or elite quest), about how many minutes it takes (the levelling route),",
         "--          the profession it needs \"skill line:rank\", the world event it belongs to (ns.qdb.events),",
         "--          a timed quest's limit in minutes, 1 for an escort, 1 when its mobs are spread over the zone (as you go),",
         "--          the items it needs in your bags before an objective can be done (I: who drops them, where they're found)}"]
    # one TAB-separated string per quest, the fields in the order above; {npcs, objects, items} as "n,n;o,o;i,i",
    # counts as "id=n,id=n" (QuestDB.lua's ns.Quest splits it; its scan reads the level without splitting)
    Q, N, O, I, D = {}, {}, {}, {}, {}
    from . import journey as JY
    npcs_, objects_, items_ = db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}
    for qid, q in sorted(db.get("quests", {}).items()):
        counts = ",".join(f"{int(k)}={int(v)}" for k, v in sorted((q.get("counts") or {}).items()))
        n = lambda x: None if x is None else int(x)
        Q[qid] = _row(q["name"], n(q["lvl"]), n(q["req"]), n(q["zone"]), _grp(q["start"]), _grp(q["finish"]),
                                     _grp(q["obj"]), _csv(q.get("pre")), n(q.get("next")), n(q.get("money")), n(q.get("xp")),
                                     counts, n(q.get("src")), _csv(q.get("pre1")), n(q.get("cls")), n(q.get("gv")), n(q.get("gx")),
                                     _races(q.get("races"), fmt), _csv(q.get("excl")), n(q.get("grp")),
                                     _mins(q),
                                     "%d:%d" % tuple(q["skill"]) if q.get("skill") else None,
                                     n(q.get("ev")),
                                     # a timed quest's limit in minutes (the guide: do it at once, Guide.lua)
                                     n(-(-q["timer"] // 60)) if q.get("timer") else None,
                                     1 if q.get("escort") else None,   # (an escort: 1)
                                     # (its mobs spread over the zone: done as you go, journey.SPREAD_CELLS)
                                     1 if (q["spread"] if "spread" in q else JY.is_spread(q, npcs_, objects_, items_)) else None,
                                     _csv(q.get("need")),
                                     # (what an object summons for it: "npc:obj,obj;npc:obj", questnotes.summon_objects)
                                     ";".join(f"{int(n)}:{_csv(gs)}" for n, gs in sorted((q.get("use") or {}).items())) or None,
                                     n(q.get("craft")),   # (a crafted item it needs: _crafted_needs)
                                     ).rstrip("\t")   # (empty tail: nil; need: I's items)
    # NPCs, objects, items and drops: one TAB-separated string each (QuestDB.lua's row() splits them)
    L.append("-- N[id] = \"name<TAB>min level<TAB>max level<TAB>zone<TAB>friendly to (H, A, AH)<TAB>spawns zone:x,y,x,y|zone:x,y (or zone!, two characters a coordinate: _sppack)"
             "<TAB>the path it walks, zone:x,y,x,y (in order)<TAB>d downstairs, u upstairs, i inside its zone (a dungeon)\"")
    for nid, n in sorted(db.get("npcs", {}).items()):
        f = n["f"] if isinstance(n.get("f"), str) else None
        N[nid] = _row(n["name"], n["min"] and int(n["min"]), n["max"] and int(n["max"]),
                      n["zone"] and int(n["zone"]), f, places(n["spawns"]), places(n.get("path")) or None,
                      FLOOR_CODE.get(n.get("fl"))).rstrip("\t")
    L.append("-- O[id] = \"name<TAB>zone<TAB>spawns<TAB>d downstairs, u upstairs, i inside its zone (a dungeon)\"")
    for oid, o in sorted(db.get("objects", {}).items()):
        fl = FLOOR_CODE.get(o.get("fl"))   # (only when it has one: the rows of before stay as they were)
        O[oid] = _row(o["name"], o["zone"] and int(o["zone"]), places(o["spawns"]), *((fl,) if fl else ()))
    L.append("-- I[id] = \"name<TAB>dropped by npc,npc<TAB>found in object,object\"")
    for iid, it in sorted(db.get("items", {}).items()):
        I[iid] = _row(it["name"] or "", _csv(it.get("n")), _csv(it.get("o")), _csv(it.get("v")))
    L.append("-- D[item] = \"npc,chance per kill (0-1; -1 unknown),source (0 Classic, 1 yours, 2 unknown),...\": who drops it")
    for iid, rows in sorted({**db.get("drops", {}), **(db.get("dropsShown") or {})}.items()):
        D[iid] = ",".join(f"{nid},{(round(r, 4) if r >= 0 else -1):g},{src}" for r, nid, src in rows)
    for key, rows in (("quests", Q), ("npcs", N), ("objects", O), ("items", I), ("drops", D)):
        L.append(f"ns.qdb.{key} = " + packed(rows))
    for z, name in sorted(db.get("zones", {}).items()):
        L.append(f"Z[{int(z)}]={_lua_str(name)}")
    # each race's starting zone (the guide's STARTERS): the Quests tab leaves another race's starting quests out of
    # "Other zones" (2026-11-22: an Orc at level 1 was shown Deathknell's and Camp Narache's; every Horde race may take
    # them, so they still show when you're there)
    from .guide import STARTER_MAX, STARTERS
    zone_id = {name: int(z) for z, name in (db.get("zones") or {}).items()}
    starts = {}
    for side in STARTERS.values():
        for name, bits in side.items():
            if name in zone_id:
                starts[zone_id[name]] = starts.get(zone_id[name], 0) | bits
    L.append("-- starting zones: S[area id] = the races that start there (bit 2^(race id - 1)); their quests up to startMax")
    L.append("ns.qdb.starts = {" + ",".join(f"[{z}]={b}" for z, b in sorted(starts.items())) + f"}}; ns.qdb.startMax = {STARTER_MAX}")
    # the class quests that teach a skill, a pet, a totem, a demon, a form, poisons or a stance, or give a weapon
    # (killtime.key_quests), and the quests before them in their chains: Class quests first puts these ahead of the
    # route, the rest of a class's quests stay in the route's order (2026-12-16: every class quest first was 2 to 7 h
    # slower to 60 for warlocks, paladins and Alliance warriors; the shamans' totems early, 2.5 to 3 h quicker)
    L.append("-- the key class quests (Class quests first): classKey[quest] = 1")
    L.append("ns.qdb.classKey = {" + ",".join(f"[{q}]=1" for q in sorted(class_key(db.get("quests") or {}))) + "}")
    from .standings import shipped
    stand, feud = shipped(db.get("quests") or {})
    L.append("-- a faction's standing a quest needs: stand[quest] = faction * 100000 + 1 + standing (0: none); feud[faction] = the one it undoes")
    L.append("ns.qdb.stand = {" + ",".join(f"[{q}]={n}" for q, n in stand.items()) + "}; ns.qdb.feud = {"
             + ",".join(f"[{f}]={g}" for f, g in sorted(feud.items())) + "}")
    L.append("-- the levelling guide, per faction: a<quest> accept, c<quest> do its objectives, t<quest> hand it in")
    L.append("ns.qdb.steps = {" + ",".join(f"[{_lua_str(f)}]={_lua_str(v)}" for f, v in sorted((db.get("steps") or {}).items())) + "}")
    L.append("-- services by what they do: \"id@friendly to@name@spawns#...\" (the guide's death helper, /gf near)")
    L.append("ns.qdb.svc = {" + ",".join(f"[{_lua_str(k)}]={_lua_str(v)}" for k, v in sorted((db.get("svc") or {}).items())) + "}")
    L.append("-- quests given or handed in by each flight master (\"quest,...\"): one done counts his flight path known till your flight map is seen")
    L.append("ns.qdb.fpq = {" + ",".join(f"[{int(k)}]={_lua_str(v)}" for k, v in sorted((db.get("fpq") or {}).items())) + "}")
    L.append("-- class training: the levels a class trainer has something new, \"level:copper,...\" (the guide's train step)")
    L.append("ns.qdb.train = {" + ",".join(f"{c}={_lua_str(v)}" for c, v in sorted((db.get("train") or {}).items())) + "}")
    L.append("-- each class trainer spell: \"level:copper:spell you learn[:races[:the spell you need first]]\" (the guide checks your spellbook)")
    L.append("ns.qdb.trainSpells = {" + ",".join(f"{c}={_lua_str(v)}" for c, v in sorted((db.get("trainSpells") or {}).items())) + "}")
    L.append("-- class trainers' own lists, read in your games, per class and race: [\"Name|Rank\"] = \"level:copper[:what it needs first;...]\"")
    L.append("-- (a character's own reading wins; another race of the class goes by the list above)")
    L.append("ns.qdb.trainerLists = {" + ",".join(
        f"[{_lua_str(k)}]={{" + ",".join(f"[{_lua_str(sk)}]={_lua_str(v)}" for sk, v in sorted(rows.items())) + "}"
        for k, rows in sorted((db.get("trainerLists") or {}).items())) + "}")
    L.append("-- dungeons per faction: \"name|lo|hi|best|quests|xp|gold|area:x,y;...\" (when it's worth most), and a run's steps")
    dg = db.get("dungeons") or {}
    L.append("ns.qdb.dungeons = {" + ",".join(
        f"{f}={{" + ",".join(f"[{int(did)}]=" + _lua_str("|".join([d["name"], str(d["lo"]), str(d["hi"]), str(d["best"]), str(d["n"]),
                                                                     str(int(d["xp"])), str(int(d["gold"])),
                                                                     ";".join(f"{a}:{x:g},{y:g}" for a, x, y in d["entrances"])]))
                             for did, d in sorted(ds.items())) + "}" for f, ds in sorted(dg.items())) + "}")
    L.append("ns.qdb.dsteps = {" + ",".join(
        f"{f}={{" + ",".join(f"[{int(did)}]=" + _lua_str(" ".join(d["steps"])) for did, d in sorted(ds.items())) + "}"
        for f, ds in sorted(dg.items())) + "}")
    L.append("-- a run's worth (Dungeons.lua: offered when its XP an hour beats questing): finding the group (s), the least share")
    L.append("-- of a dungeon a run is; per faction the route's XP an hour, pace = \"level:xp,...\", and each dungeon's whole run,")
    L.append("-- \"level:seconds inside:mob XP:seconds outside (its givers, the entrance, its hand-ins),...\" (routetime.dungeon_worth)")
    from .routetime import DUNGEON_FIND_SECS, DUNGEON_MIN_SHARE, DUNGEON_WORTH
    dr = db.get("drun") or {}
    from .advisor import XP_TO_NEXT
    tomax = {lv: sum(v for k, v in XP_TO_NEXT.items() if k >= lv) for lv in sorted(XP_TO_NEXT)}   # (XP from a level's start to the cap)
    L.append("ns.qdb.drun = {" + ",".join([f"find={int(DUNGEON_FIND_SECS)}", f"share={DUNGEON_MIN_SHARE:g}", f"worth={DUNGEON_WORTH:g}",
                                           "tomax=" + _lua_str(",".join(f"{lv}:{int(v)}" for lv, v in tomax.items()))] + [
        f"{f}={{" + ",".join(
            [f"pace={_lua_str(','.join(f'{int(lv)}:{int(v)}' for lv, v in sorted(w['pace'].items())))}"]
            + [f"[{int(did)}]=" + _lua_str(",".join(f"{int(lv)}:{int(s)}:{int(x)}:{int(t)}" for lv, (s, x, t) in sorted(per.items())))
               for did, per in sorted(w["runs"].items())]) + "}"
        for f, w in sorted(dr.items())]) + "}")
    L.append("-- gathering nodes: \"M|H:skill|zone:count:x,y;...\" (the zones with most, where they centre)")
    L.append("-- mob farms per side and level: \"npc@name@copper an hour@skinning copper an hour@area:x,y,x,y|...\" (Mount")
    L.append("-- money's farm stops; the skinning only if you skin)")
    L.append("ns.qdb.farms = {" + ",".join(
        f"{f}={{" + ",".join(f"[{int(lv)}]=" + _lua_str("|".join(
            f"{x['npc']}@{x['name']}@{int(x['gph'])}@{int(x.get('skin') or 0)}@{x['area']}:" + ",".join(f"{a:g},{b:g}" for a, b in x["spots"])
            for x in farms)) for lv, farms in sorted(per.items())) + "}"
        for f, per in sorted((db.get("farms") or {}).items())) + "}")
    L.append("-- a gathering node's worth an hour (copper, at a farming route's pace), and each zone's usual level")
    L.append("ns.qdb.nodeGph = {" + ",".join(f"[{_lua_str(k)}]={int(v)}" for k, v in sorted((db.get("nodeGph") or {}).items())) + "}")
    L.append("ns.qdb.zoneLevel = {" + ",".join(f"[{int(z)}]={int(v)}" for z, v in sorted((db.get("zoneLevel") or {}).items())) + "}")
    L.append("ns.qdb.nodes = {" + ",".join(f"[{_lua_str(k)}]={_lua_str(v)}" for k, v in sorted((db.get("nodes") or {}).items())) + "}")
    L.append("-- reputation per faction: \"quest:amount,...\" (r after a repeatable quest), Reps.lua's plans")
    L.append("ns.qdb.rep = {" + ",".join(f"{f}={{" + ",".join(f"[{int(fac)}]={_lua_str(v)}" for fac, v in sorted(rs.items())) + "}"
                                          for f, rs in sorted((db.get("reps") or {}).items())) + "}")
    # world events (wowgold.events, Events.lua): "name|usually|from mmdd|to mmdd|calendar name", and per faction each
    # event's guide: a<quest> accept, c<quest> do its objectives, t<quest> hand it in, r<quest> a repeatable turn-in
    from .events import table as event_table
    L.append("ns.qdb.events = {" + ",".join(f"[{eid}]=" + _lua_str("|".join([name, when, str(w[0]) if w else "", str(w[1]) if w else "", cal]))
                                            for eid, (name, when, w, cal) in sorted(event_table().items())) + "}")
    L.append("ns.qdb.esteps = {" + ",".join(
        f"{f}={{" + ",".join(f"[{int(eid)}]=" + _lua_str(" ".join(steps)) for eid, steps in sorted(es.items()) if steps) + "}"
        for f, es in sorted((db.get("events") or {}).items())) + "}")
    # hostile mobs' camps per area, "x,y,r,min,max,elite,friendly to,name;..." (wowgold.camps; Danger.lua goes round them)
    L.append("ns.qdb.camps = {" + ",".join(f"[{int(a)}]=" + _lua_str(camps(v)) for a, v in sorted((db.get("camps") or {}).items())) + "}")
    # what a quest needs that its objectives don't say (wowgold.questnotes): the guide's note under the step
    L.append("ns.qdb.notes = {" + ",".join(f"[{int(q)}]=" + _lua_str(v) for q, v in sorted((db.get("notes") or {}).items())) + "}")
    # a quest whose objective is a place (its trigger: an event, somewhere to find, an escort's end): "area,x,y" (the
    # guide's step to it, Guide.lua's trigOf)
    L.append("ns.qdb.trig = {" + ",".join(f"[{int(q)}]=" + _lua_str(f"{int(a)},{x:g},{y:g}")
                                          for q, (a, x, y) in sorted((db.get("trig") or {}).items())) + "}")
    # the mobs a rogue can Pick Pocket, "npc,npc,..." (Pickpocket.lua's hint while leveling; Classic's pickpocket loot)
    L.append("ns.qdb.pp = " + _lua_str(",".join(str(int(n)) for n in db.get("pp") or ())))
    L.append("-- M[area id] = UI map id (map pins)")
    L.append("local M = {}; ns.qdb.maps = M")
    for z, m in sorted(db.get("maps", {}).items()):
        L.append(f"M[{int(z)}]={int(m)}")
    return "\n".join(L) + "\n"
