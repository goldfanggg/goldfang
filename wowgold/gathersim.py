"""Gathering while you level, for the play-through (tools/playthrough.py GF_GATHER=Skinning,Mining).

2026-12-14, the owner: the Alliance came to 40 with 75 g of the 100 g riding costs and rode at 42, the Horde at 40;
what does a gathering profession bring by 40 and 60, what does it cost in time, and which should the guide have you
take early? Here each of Skinning, Mining and Herbalism is played as a player who has it plays it: every kill of a
skinnable mob skinned, every node near the way you walk (and round the spot where you kill) gathered, the skill rising
as the game raises it, the trainers' ranks bought as you need them.

The rules, the game's (the cmangos Classic dump, data/cmangos, and its server code where the dump has no number):

* Skinning a mob needs skill 1 up to level 10, (level - 10) x 10 for 11-20 and level x 5 above (cmangos'
  Spell::EffectSkinning; Wowpedia's Skinning page gives the same three bands). skin_need.
* A node needs the skill gathering_ref.node_skills gives it (Forever's own where the game's data has it, else
  Classic's): Copper 1, Tin 65, Iron 125, Mithril 175, Peacebloom 1, Briarthorn 70 ...
* Each skin or gather rolls a skill point: always while the skill is under need + 25 (orange), 75% under need + 50
  (yellow), 25% under need + 100 (green), never after (cmangos' Player::UpdateGatherSkill and SkillGainChance, the
  default SkillChance.Orange/Yellow/Green/Grey 100/75/25/0). gain_chance; the expected point a try is added, so the
  skill is a smooth curve, not a dice roll.
* Mining and Herbalism can fail and be tried again while the node is near your skill: it fails when the node's skill
  is over a roll of your skill - 25 to your skill + 37 (cmangos' Spell::CheckCast, SPELL_FAILED_TRY_AGAIN). fail_chance.
* A vein is mined 2-4 times (a Thorium vein 1-2), a herb picked once: gameobject_template's data4/data5 (min and max
  restock), each time its loot table (gameobject_loot_template: ore, stone and gems; herbs 1-3 at a time).
* The ranks, the dump's trainer rows (npc_trainer): Apprentice 75 for 10 copper, Journeyman 150 at skill 50 for 5 silver,
  Expert 225 at skill 125 for 50 silver (Mining 45), Artisan 300 at skill 200 for 5 g; the character levels Classic asks
  of a gathering profession (warcraft.wiki.gg, Classic proficiency): none, 10, 10, 25, and the dump's 35 for Artisan
  Skinning. A Mining Pick (81 c) and a Skinning Knife (82 c), the vendors' price.
* What a skin or node brings: its loot table's expected items, each at the better of the vendor's price and what it
  nets posted (killtime.ah_worth: the release's US sale price less the 5% cut, an item the region sells
  killtime.AH_SELLS_MIN a day or more of), sold as you go.

Judgement (each a constant below, some an environment switch): the seconds a skin and a gather take; how far off your
way you go for a node (DETOUR_YD); the share of nodes another player hasn't taken first (NODE_FREE); the respawn; the
trainer's trip; the expensive rank put off until you ride.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

PROFS = ("Skinning", "Mining", "Herbalism")
MAX_PROFS = 2   # (the game's: two primary professions)
LETTER = {"M": "Mining", "H": "Herbalism"}
# each rank: (the skill it caps at, the character level it needs, the skill it needs, its fee in copper); the dump's
# npc_trainer rows for the fees and skills, the levels Classic's (above)
RANKS = {
    "Mining": ((75, 1, 0, 10), (150, 10, 50, 500), (225, 10, 125, 4500), (300, 25, 200, 50000)),
    "Herbalism": ((75, 1, 0, 10), (150, 10, 50, 500), (225, 10, 125, 5000), (300, 25, 200, 50000)),
    "Skinning": ((75, 1, 0, 10), (150, 10, 50, 500), (225, 10, 125, 5000), (300, 35, 200, 50000)),
}
TOOLS = {"Mining": 81, "Skinning": 82}   # copper: a Mining Pick (2901), a Skinning Knife (7005), the vendor's BuyPrice
# a rank whose fee is DEAR_FEE or more (Artisan's 5 g) is put off until you ride (judgement, 2026-12-14: the gold for
# riding first; it opens Truesilver, Thorium and the 230+ herbs, which the route reaches past 45)
DEAR_FEE = 10000
TRAIN_TRIP_SECS = 120.0   # judgement: a rank learned from a trainer in a town you pass through (the trip itself not routed)

SKIN_SECS = 4.0       # judgement: the skinning cast and the loot window, the corpse already beside you
USE_SECS = 4.0        # judgement: a gather's cast and loot (a vein mined 3 times: 3 of them)
MOUNT_SECS = 3.0      # the game's: back on the mount after a node (you gather on foot)
REACH_YD = 5.0        # the game's: a node is gathered from this far
DETOUR_YD = float(os.environ.get("GF_GATHER_YD") or 50)   # judgement: a node this far off your way is worth the detour
# judgement: the share of nodes up near your way that another player hasn't taken first (a fresh realm's leveling
# zones are busy); GF_GATHER_FREE another
NODE_FREE = float(os.environ.get("GF_GATHER_FREE") or 0.5)
# the skill keeps pace with your level (2026-12-14, the owner's "skill keeps pace if you skin what you kill"): at least
# pace_skill(level), up to the rank's cap, whatever the skins and nodes taken gave. Without it (GF_GATHER_PACE=0), the
# skill is only what they gave, and Skinning stalls: the route's quest kills from 1 to 10 have about 30 beasts among them,
# skill 16 by 10, while a level 14 mob needs 40 (a player skins the beasts they kill on their way too, which the
# play-through doesn't count)
PACE = os.environ.get("GF_GATHER_PACE", "1") != "0"
ROAM_R = 150.0        # yards round a kill step's spot its mobs are found in (playthrough.FIELD_R's)
CELL = 200.0          # the node grid's cell, yards


def skin_need(level: float) -> int:
    """the Skinning a mob of this level needs (the game's three bands)"""
    lv = int(round(level))
    return 1 if lv <= 10 else (lv - 10) * 10 if lv <= 20 else lv * 5


def pace_skill(prof: str, level: float) -> int:
    """the skill a gatherer keeping pace has at a level: what a mob of the level needs (Skinning), (level - 10) x 5 for
    a node (the inverse of gamedata.node_level: Tin 65 at 23, Iron 125 at 35, Mithril 175 at 45)"""
    return skin_need(level) if prof == "Skinning" else max(1, int((level - 10) * 5))


def gain_chance(skill: float, need: float) -> float:
    """the chance a skin or gather of something needing `need` raises `skill` a point (cmangos' SkillGainChance)"""
    if skill >= need + 100:
        return 0.0
    if skill >= need + 50:
        return 0.25
    if skill >= need + 25:
        return 0.75
    return 1.0


def fail_chance(skill: float, need: float) -> float:
    """the chance a gather of a node needing `need` fails at `skill` (the node's skill over a roll of skill - 25 to
    skill + 37, cmangos' TRY_AGAIN); 1 when the skill is under it (it can't be gathered at all)"""
    if need > skill:
        return 1.0
    lo = int(skill) - 25
    return max(0, min(63, int(need) - lo)) / 63.0


def parse(spec: str | None) -> list:
    """GF_GATHER's professions ("Skinning,Mining"), checked: known names, at most MAX_PROFS, no repeats"""
    out = []
    for p in (spec or "").replace("+", ",").split(","):
        p = p.strip()
        if not p:
            continue
        name = next((x for x in PROFS if x.lower() == p.lower()), None)
        if not name:
            raise ValueError(f"GF_GATHER: {p!r} isn't one of {', '.join(PROFS)}")
        if name not in out:
            out.append(name)
    if len(out) > MAX_PROFS:
        raise ValueError(f"GF_GATHER: at most {MAX_PROFS} professions ({', '.join(out)})")
    return out


# ------------------------------------------------------------------------------------------------ from the dump
GATHER_TABLES = ("creature_template", "skinning_loot_template", "reference_loot_template", "item_template",
                 "gameobject_loot_template")


def item_worth(items, prices: dict) -> tuple[dict, dict]:
    """({item: copper one brings, the better of the vendor's and posted}, {item: its stack size}) for the dump's item
    rows (dicts); prices {item: (sale, sold a day)} (killtime.shipped_prices)"""
    from .killtime import ah_worth
    items = list(items)
    sell = {int(r["entry"]): float(r.get("SellPrice") or 0) for r in items}
    stack = {int(r["entry"]): max(1, int(r.get("stackable") or 1)) for r in items}
    for i, v in ah_worth(items, prices or {}).items():
        sell[i] = max(sell.get(i, 0.0), v)
    return sell, stack


def derive_tables(data: dict, cols: dict, prices: dict | None = None, nodes=None) -> dict:
    """the gathering tables from the dump's rows ({table: rows}, {table: columns}: classicdb._read's) and prices ({item:
    (region sale, sold a day)}); nodes: classicdb.node_spawns' [(guid, name, map, x, y, up)] (none: from the dump's
    spawns, read with NODE_TABLES). JSON-ready:
      npc   {npc: [level, copper a skin, bag slots a skin]}: every creature with skinning loot
      level {level: [spawns skinnable, spawns in all, copper a skin x spawns, slots a skin x spawns]}: the open world's
            normal mobs at each level (a kill whose mob isn't known: grinding, passing), spawn-weighted as killtime's loot
      kind  {node: [profession letter, skill, uses, copper a use, slots a use]}
      nodes [[map, x, y, up, node], ...]: every node spawn, world yards
      respawn: the node spawns' median respawn, seconds"""
    from .classicdb import _expected, node_spawns, spawn_counts
    from .gathering_ref import herb_times, node_skills

    def rows(t):
        c = cols.get(t) or []
        return (dict(zip(c, r)) for r in data.get(t) or [])

    def table(t):
        out_ = {}
        for r in data.get(t) or []:
            out_.setdefault(int(r[0]), []).append((int(r[1]), float(r[2]), int(r[3]), int(r[4]), int(r[5])))
        return out_
    worth, stack = item_worth(rows("item_template"), prices or {})
    refs = table("reference_loot_template")

    def value(drops):
        return (sum(q * worth.get(i, 0.0) for i, q in drops.items()),
                sum(q / stack.get(i, 20) for i, q in drops.items()))
    skin_t = table("skinning_loot_template")
    spawns = spawn_counts(data, cols, maps=(0, 1)) if cols.get("creature") else {}
    npc, level = {}, {}
    seen = {}
    for r in rows("creature_template"):
        sid = int(r.get("SkinningLootId") or 0)
        if not sid:
            continue
        if sid not in seen:
            seen[sid] = value(_expected(sid, skin_t, refs))
        cop, slots = seen[sid]
        if cop <= 0:
            continue
        lo, hi = int(r["MinLevel"]), int(r["MaxLevel"])
        npc[int(r["Entry"])] = [round((lo + hi) / 2, 1), round(cop, 2), round(slots, 4)]
    for r in rows("creature_template"):   # (each level's mobs: the open world's normal ones, as killtime's loot)
        n = spawns.get(int(r["Entry"]), 0)
        lo, hi = int(r["MinLevel"]), int(r["MaxLevel"])
        if (not n or str(r.get("Rank")) != "0" or int(r.get("Civilian") or 0) or int(r.get("NpcFlags") or 0)
                or int(r.get("CreatureType") or 0) == 8 or hi > 63):
            continue
        s = npc.get(int(r["Entry"]))
        for lv in range(lo, hi + 1):
            w = n / (hi - lo + 1)
            t = level.setdefault(lv, [0.0, 0.0, 0.0, 0.0])
            t[1] += w
            if s:
                t[0] += w
                t[2] += w * s[1]
                t[3] += w * s[2]
    need = node_skills()
    go_t = table("gameobject_loot_template")
    per = {}   # node -> [(uses, copper a use, slots a use)] over its templates
    for r in rows("gameobject_template"):
        name = r.get("name")
        if name not in need or int(r.get("type") or 0) != 3:
            continue
        lid = int(r.get("data1") or 0)
        drops = _expected(lid, go_t, refs) if lid else {}
        if not drops:
            continue
        lo, hi = int(r.get("data4") or 0), int(r.get("data5") or 0)
        uses = (lo + hi) / 2 if hi >= lo > 0 else 1.0
        times = herb_times(name) if need[name][0] == "H" else 1.0   # (Forever's doubled herbs, 2026-12-17)
        copper, slots = value(drops)
        per.setdefault(name, []).append((uses, copper * times, slots * times))
    kind = {n: [need[n][0], need[n][1], round(sum(x[0] for x in v) / len(v), 2), round(sum(x[1] for x in v) / len(v), 2),
                round(sum(x[2] for x in v) / len(v), 4)] for n, v in per.items()}
    if nodes is None:
        nodes = node_spawns(data, cols)
    respawn = []   # (each spawn's, the middle of its least and most: spawntimesecsmin/max, or spawntimesecs)
    gc = cols.get("gameobject") or []
    times = [c for c in ("spawntimesecsmin", "spawntimesecsmax") if c in gc] or [c for c in ("spawntimesecs",) if c in gc]
    if "guid" in gc and times:
        want = {int(g) for g, *_ in nodes}
        gi, ti = gc.index("guid"), [gc.index(c) for c in times]
        respawn = sorted(sum(int(r[i]) for i in ti) / len(ti) for r in data.get("gameobject") or ()
                         if int(r[gi]) in want)
    return {"npc": npc, "level": {lv: [round(x, 3) for x in t] for lv, t in sorted(level.items())}, "kind": kind,
            "nodes": [[int(m), round(float(x), 1), round(float(y), 1), round(float(up), 4), name]
                      for _g, name, m, x, y, up in nodes if name in kind and m in (0, 1)],
            "respawn": respawn[len(respawn) // 2] if respawn else 600}


VERSION = 3   # (the cache: bump when derive_tables changes; 2: the respawn from spawntimesecsmin/max, 2026-12-14; 3: herbs
#               doubled, 2026-12-22)


def load(cache: Path, con=None, addons: str | None = None, dump: Path | None = None) -> dict:
    """the gathering tables (derive_tables) and the zones' frames ({zone: [map, a, b, c, d]}: gamedata.node_frames,
    the quest data's map percent from world yards), kept in cache: made again when the dump, the price snapshot or
    VERSION changes. dump: the Classic dump (classicdb.dump_path's when none: a worktree has none of its own)"""
    from . import classicdb as C
    from .paths import project_root
    dump = dump or C.dump_path()
    snap = project_root() / "release-data" / "PricesShipped.lua"
    key = [VERSION, dump.name if dump else None, snap.stat().st_size if snap.is_file() else 0,
           int(snap.stat().st_mtime) if snap.is_file() else 0]
    try:
        got = json.loads(Path(cache).read_text(encoding="utf-8"))
        if got.get("key") == key:
            return got
    except (OSError, ValueError):
        pass
    if not dump:
        raise SystemExit("GF_GATHER needs the Classic dump (data/cmangos)")
    from .classicdb import NODE_TABLES, SPAWN_TABLES
    from .killtime import shipped_prices
    data, cols = C._read(dump, {*GATHER_TABLES, *SPAWN_TABLES, *NODE_TABLES})
    out = derive_tables(data, cols, shipped_prices())
    frames = {}
    if con is not None and addons:
        from .gamedata import node_frames
        frames = {int(z): [m, a, b, c, d] for z, (m, (a, b), (c, d)) in node_frames(con, addons).items()}
    out.update(key=key, frames=frames)
    text = json.dumps(out)
    Path(cache).parent.mkdir(parents=True, exist_ok=True)
    Path(cache).write_text(text, encoding="utf-8")
    return json.loads(text)   # (as the cache gives it, string keys and all)


# ------------------------------------------------------------------------------------------------ played
class Gatherer:
    """a character's gathering professions as it levels: its skill, ranks, the nodes it has taken (when), and what it
    earned and spent. Each call returns (copper, seconds, bag slots) for the caller to add to the character"""

    def __init__(self, profs, tables: dict, learn_at: int = 1, free: float | None = None, detour: float | None = None,
                 pace: bool | None = None):
        self.profs = list(profs)
        self.pace = PACE if pace is None else pace
        self.T = tables
        self.learn_at = learn_at
        self.free = NODE_FREE if free is None else free
        self.detour = DETOUR_YD if detour is None else detour
        self.skill = {p: 0.0 for p in self.profs}
        self.rank = {p: -1 for p in self.profs}
        self.npc = {int(k): v for k, v in (tables.get("npc") or {}).items()}
        self.level = {int(k): v for k, v in (tables.get("level") or {}).items()}
        self.kind = tables.get("kind") or {}
        self.respawn = float(tables.get("respawn") or 600)
        mine = {LETTER.get(v[0]) for v in self.kind.values()} & set(self.profs)
        self.nodes = [n for n in tables.get("nodes") or [] if n[4] in self.kind and LETTER.get(self.kind[n[4]][0]) in mine]
        self.grid = {}
        for i, (m, x, y, _up, _n) in enumerate(self.nodes):
            self.grid.setdefault((m, int(x // CELL), int(y // CELL)), []).append(i)
        self.taken = {}   # node index -> when it was last taken (secs)
        self.acct = {p: {"copper": 0.0, "count": 0.0, "secs": 0.0} for p in self.profs}
        self.met = {"walk": 0.0, "roam": 0.0}   # (nodes taken on your walks, and round your kill steps)
        self.fees = 0.0
        self.train_secs = 0.0
        self.skill_at = {}   # level -> {profession: skill} (the first time each level is seen: train())

    def cap(self, p) -> int:
        return RANKS[p][self.rank[p]][0] if self.rank[p] >= 0 else 0

    def _rise(self, p, need, n) -> None:
        """n tries at something needing `need`: the expected points (gain_chance each), up to the rank's cap"""
        left = n
        while left > 1e-9 and self.skill[p] < self.cap(p):
            w = min(1.0, left)
            self.skill[p] = min(self.cap(p), self.skill[p] + w * gain_chance(self.skill[p], need))
            left -= w
            if gain_chance(self.skill[p], need) == 0:
                break

    def train(self, level: int, money: float, mounted: bool) -> tuple:
        """the skill brought up to pace (PACE), and the ranks due bought: the first at learn_at (with its tool), each
        next once the skill is at the cap and your level allows it; a dear one (DEAR_FEE) not before you ride, and none
        you can't pay for. (copper, secs)"""
        cost = secs = 0.0
        for p in self.profs:
            if self.pace and self.rank[p] >= 0:   # (PACE)
                self.skill[p] = max(self.skill[p], min(self.cap(p), pace_skill(p, level)))
            nxt = self.rank[p] + 1
            if nxt >= len(RANKS[p]) or level < self.learn_at:
                continue
            capn, lvl, need, fee = RANKS[p][nxt]
            fee += TOOLS.get(p, 0) if nxt == 0 else 0
            due = nxt == 0 or self.skill[p] >= self.cap(p) - 1e-6
            if not due or level < lvl or self.skill[p] < need or (fee >= DEAR_FEE and not mounted) \
                    or money - cost < fee:
                continue
            self.rank[p] = nxt
            if nxt == 0:
                self.skill[p] = 1.0
            cost += fee
            secs += TRAIN_TRIP_SECS
        self.fees += cost
        self.train_secs += secs
        self.skill_at.setdefault(level, {p: round(self.skill[p]) for p in self.profs})
        return cost, secs

    # -------------------------------------------------------------------------------------------- skinning
    def skins(self, level: float, kills: float, mobs: dict | None = None, group: int = 1) -> tuple:
        """kills of mobs ({npc: kills}, the step's; none: mobs of about your level, the open world's) skinned where
        your skill allows: (copper, secs, slots). In a party of `group`, your share of the skins (the others skin too)"""
        p = "Skinning"
        if p not in self.skill or self.rank[p] < 0 or kills <= 0:
            return 0.0, 0.0, 0.0
        kills /= max(1, group)
        parts = []   # (kills, mob level, copper, slots) of the skinnable ones
        known = {int(n): v for n, v in (mobs or {}).items() if v > 0}
        if known:
            tot = sum(known.values())
            for n, v in known.items():
                s = self.npc.get(n)
                if s:
                    parts.append((kills * v / tot, s[0], s[1], s[2]))
        else:
            sk = w = cop = sl = 0.0
            for lv in (int(level) - 1, int(level), int(level) + 1):
                t = self.level.get(lv)
                if t:
                    sk, w, cop, sl = sk + t[0], w + t[1], cop + t[2], sl + t[3]
            if sk > 0:
                parts.append((kills * sk / w, level, cop / sk, sl / sk))
        copper = secs = slots = 0.0
        for n, lv, c, s in parts:
            need = skin_need(lv)
            if need > self.skill[p]:
                continue
            copper += n * c
            slots += n * s
            secs += n * SKIN_SECS
            self._rise(p, need, n)
            self.acct[p]["count"] += n
        self.acct[p]["copper"] += copper
        self.acct[p]["secs"] += secs
        return copper, secs, slots

    # -------------------------------------------------------------------------------------------- nodes
    def _near(self, m, x0, y0, x1, y1, r):
        """[(node index, yards from the walk)] within r of the walk (x0, y0)-(x1, y1) on map m"""
        out = []
        gx0, gx1 = int((min(x0, x1) - r) // CELL), int((max(x0, x1) + r) // CELL)
        gy0, gy1 = int((min(y0, y1) - r) // CELL), int((max(y0, y1) + r) // CELL)
        if (gx1 - gx0 + 1) * (gy1 - gy0 + 1) > 4000:   # (a long walk: the nodes' own cells, not every cell it spans)
            cells = [k for k in self.grid if k[0] == m and gx0 <= k[1] <= gx1 and gy0 <= k[2] <= gy1]
        else:
            cells = [(m, gx, gy) for gx in range(gx0, gx1 + 1) for gy in range(gy0, gy1 + 1)]
        dx, dy = x1 - x0, y1 - y0
        nn = dx * dx + dy * dy
        for c in cells:
            for i in self.grid.get(c, ()):
                _m, px, py, _u, _nm = self.nodes[i]
                t = 0.0 if nn == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / nn))
                d = math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))
                if d <= r:
                    out.append((i, d))
        return out

    def _take(self, i, share, off, now, yps, mounted, how="walk") -> tuple:
        """node i gathered with chance share (times its being up and not taken by another), off yards from your way"""
        _m, _x, _y, up, name = self.nodes[i]
        letter, need, uses, cop, sl = self.kind[name]
        p = LETTER[letter]
        if p not in self.skill or self.rank[p] < 0 or need > self.skill[p]:
            return 0.0, 0.0, 0.0
        was = self.taken.get(i)
        avail = up if was is None else up * min(1.0, max(0.0, now - was) / self.respawn)
        g = avail * self.free * share
        if g <= 0:
            return 0.0, 0.0, 0.0
        self.taken[i] = now
        tries = uses / max(1e-6, 1.0 - fail_chance(self.skill[p], need))
        secs = g * (2 * max(0.0, off - REACH_YD) / yps + tries * USE_SECS + (MOUNT_SECS if mounted else 0.0))
        self._rise(p, need, g * uses)
        self.acct[p]["copper"] += g * uses * cop
        self.acct[p]["count"] += g
        self.acct[p]["secs"] += secs
        self.met[how] += g
        return g * uses * cop, secs, g * uses * sl

    def walk(self, m, a, b, now, yps, mounted=False) -> tuple:
        """the nodes within the detour of the walk from a to b (world yards (x, y) on map m) gathered: (copper, secs,
        slots)"""
        tot = [0.0, 0.0, 0.0]
        if not self.nodes:
            return tuple(tot)
        for i, d in self._near(m, a[0], a[1], b[0], b[1], self.detour):
            for k, v in enumerate(self._take(i, 1.0, d, now, yps, mounted)):
                tot[k] += v
        return tuple(tot)

    def roam(self, m, p, yards, now, yps, mounted=False) -> tuple:
        """yards walked looking for mobs round p (world yards on map m, within ROAM_R): each node there met as the
        sweep (yards x twice the detour) covers its share of the area, each taken at most once"""
        tot = [0.0, 0.0, 0.0]
        if not self.nodes or yards <= 0:
            return tuple(tot)
        share = min(1.0, yards * 2 * self.detour / (math.pi * ROAM_R ** 2))
        for i, d in self._near(m, p[0], p[1], p[0], p[1], ROAM_R):
            for k, v in enumerate(self._take(i, share, self.detour / 2, now, yps, mounted, "roam")):
                tot[k] += v
        return tuple(tot)


def world_of(frame, x: float, y: float):
    """(map, world x, world y) of a map spot (percent) through a zone's frame [map, a, b, c, d] (x% = a * world y + b,
    y% = c * world x + d: questdb.zone_frames)"""
    m, a, b, c, d = frame
    return int(m), (y - d) / c, (x - b) / a
