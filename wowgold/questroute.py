"""Questing by gold: which levelling sections pay the most gold for the XP they give.

2026-11-14: "pull in the quest guides ... quest data and gold rewards, cross check that against the mobs involved in the
quests to identify the most gold efficient route to level via questing". Every route needs the same XP to the goal
level, so the gold-efficient route is the one that pays most gold per level; gold/hour then follows from your XP/hour.

Sections, from two sources (read-only, on your PC):
  * a levelling guide addon you have installed, through a local reader (on the owner's PC only, not in the public
    repository): its section names and levels. Only names, levels and quest IDs, never a guide's text.
  * Zones: Horde quests in no guide section, by zone and level band.
Per quest (wowgold.classicdb, Classic data; your own turn-ins replace it where you have them, and on Forever they
matched Classic for every quest checked):
  gold = quest money + its item rewards (the best choice; gear at the vendor price, since it binds) + the loot and coin
  of the mobs it makes you kill (kill objectives, and quest items: count / drop chance kills of the best source)
  xp   = quest XP + those kills' XP (Classic: 45 + 5 x mob level for an even-level mob)
Section: gold per level gained, and gold/hour at your questing XP/hour.
"""
from __future__ import annotations

import json
import sqlite3
import re
from pathlib import Path

from . import classicdb as C
from . import questie as Q

WINDOW = (-1, 4)          # sections from 1 level under you to 4 over
LIMIT = 8
ZONE_BAND = 4             # quest-data zones: quests within this many levels of each other
BATTLEGROUNDS = {"Arathi Basin", "Warsong Gulch", "Alterac Valley"}


def guide_sections(addons: str | None, wtf: Path | None, work: Path) -> tuple[list, list]:
    """(sections of one installed guide, of the other): read on the owner's PC by wowgold.guidehooks, which isn't in
    the public repository or the companion build (2026-11-22, the owner: keep it on my PC only); ([], []) without it."""
    try:
        from . import guidehooks as H
    except ImportError:
        return [], []
    return (H.zygor_sections(addons) if addons else []), H.rxp_sections(wtf, work)


def _zone_match(want: str, zone: str | None) -> bool:
    if not zone:
        return False
    w = re.sub(r"^(Northern|Southern|Eastern|Western|Upper|Lower) ", "", want).lower()
    return w in zone.lower() or zone.lower() in w


class Valuer:
    """Gold and XP of one quest, from Classic data, your own turn-ins and what things sell for now."""

    def __init__(self, con, addons, values: dict, vendor: dict, gear: set, own: dict):
        self.con, self.addons, self.values, self.vendor, self.gear, self.own = con, addons, values, vendor, gear, own
        self._ev = {}

    def item(self, iid: int) -> float:
        """Bound on pickup: the vendor price; else what it sells for (AH, else vendor)."""
        if iid in self.gear:
            return float(self.vendor.get(iid, 0))
        return float(self.values.get(iid) or self.vendor.get(iid, 0))

    def kill(self, npc: int) -> tuple[float, float]:
        """(gold, xp) a kill of this mob brings: coin + loot (Classic rates), and even-level XP."""
        if npc not in self._ev:
            row = self.con.execute("SELECT min, max, coin FROM classic_npc WHERE npc=?", (npc,)).fetchone()
            lvl = ((row[0] + row[1]) / 2) if row else 0
            gold = (row[2] or 0) + sum(r * self.values.get(i, 0.0) for i, r in C.rates(self.con, npc).items()) if row else 0.0
            self._ev[npc] = (gold, 45 + 5 * lvl if lvl else 0)
        return self._ev[npc]

    def quest(self, q: int) -> dict | None:
        row = self.con.execute("SELECT title, level, min, races, zone, money, xp, choice, fixed, kills, items FROM classic_quests "
                               "WHERE quest=?", (q,)).fetchone()
        mine = self.own.get(q)
        if not row and not mine:
            return None
        title, level, mn, races, zone, money, xp, choice, fixed, kills, items = row or (None, None, None, 0, 0, 0, 0, "[]", "[]", "[]", "[]")
        if mine:
            money, xp = mine.get("money", money), mine.get("xp") or xp
        else:   # other players' turn-ins of it on Forever (the shared database), over the Classic numbers
            from .share import CURRENT
            sh = (CURRENT.get("quests") or {}).get(str(q))
            if sh:
                money, xp = sh[0], sh[1] or xp
        reward = max((self.item(i) * n for i, n in json.loads(choice)), default=0.0) + sum(self.item(i) * n for i, n in json.loads(fixed))
        kg = kx = nk = 0.0
        for npc, n in json.loads(kills):
            if npc > 0:
                g, x = self.kill(npc)
                kg, kx, nk = kg + g * n, kx + x * n, nk + n
        for iid, n in json.loads(items):
            src = self.con.execute("SELECT npc, chance FROM classic_quest_drops WHERE item=? ORDER BY chance DESC LIMIT 1", (iid,)).fetchone()
            if src and src[1] > 0:
                k = n / (src[1] / 100)
                g, x = self.kill(src[0])
                kg, kx, nk = kg + g * k, kx + x * k, nk + k
        return {"quest": q, "title": title, "level": level, "zone": zone, "money": money or 0, "reward": reward,
                "kills": nk, "killGold": kg, "xp": (xp or 0) + kx, "gold": (money or 0) + reward + kg, "own": bool(mine)}


def _section(v: Valuer, sec: dict, quests: list, xp_level) -> dict | None:
    rows = [r for r in (v.quest(q) for q in quests) if r and r["xp"] > 0]
    if len(rows) < 3:
        return None
    gold, xp = sum(r["gold"] for r in rows), sum(r["xp"] for r in rows)
    mid = (sec["lo"] + sec["hi"]) // 2
    levels = xp / max(xp_level(mid), 1)
    return {"source": sec["source"], "name": sec["name"], "lo": sec["lo"], "hi": sec["hi"], "quests": len(rows),
            "gold": int(gold), "xp": int(xp), "perLevel": int(gold / levels) if levels > 0 else None,
            "questGold": int(sum(r["money"] for r in rows)), "rewardGold": int(sum(r["reward"] for r in rows)),
            "killGold": int(sum(r["killGold"] for r in rows)), "kills": int(sum(r["kills"] for r in rows)),
            "own": sum(1 for r in rows if r["own"])}


def valuer(con, addons: str, values: dict, char: str | None = None) -> Valuer:
    """A Valuer with vendor prices, bound gear and (for `char`) your own turn-ins: what each quest pays."""
    from . import analytics as A
    _, vendor = A.vendor_prices(addons)
    vendor = dict(vendor)
    gear = set()
    for iid, sell, bonding in con.execute("SELECT item, sell, bonding FROM classic_items"):
        if sell and int(iid) not in vendor:
            vendor[int(iid)] = sell
        if bonding == 1:
            gear.add(int(iid))
    own = {}
    if char:
        for q, x, m in con.execute("SELECT quest_id, MAX(xp), MAX(money) FROM addon_quests WHERE character=? GROUP BY quest_id", (char,)):
            own[int(q)] = {"xp": x, "money": m}
    return Valuer(con, addons, values, vendor, gear, own)


def sections(con, addons: str | None, wtf: Path | None, work: Path, level: int, values: dict, xph: float | None,
             char: str, window: tuple[int, int] = WINDOW, limit: int | None = LIMIT * 2, include_done: bool = False) -> dict:
    con.executescript(C.SCHEMA)
    if not addons or not con.execute("SELECT COUNT(*) FROM classic_quests").fetchone()[0]:
        return {"sections": [], "error": "no quest data"}
    from .advisor import XP_TO_NEXT
    xp_level = lambda lv: XP_TO_NEXT.get(lv, XP_TO_NEXT[max(XP_TO_NEXT)])
    from . import analytics as A
    from .mobfarm import INSTANCES
    _, vendor = A.vendor_prices(addons)
    vendor = dict(vendor)
    gear = set()   # binds when picked up: only a vendor buys it
    for iid, sell, bonding in con.execute("SELECT item, sell, bonding FROM classic_items"):
        if sell and int(iid) not in vendor:
            vendor[int(iid)] = sell
        if bonding == 1:
            gear.add(int(iid))
    own = {}
    for q, x, m in con.execute("SELECT quest_id, MAX(xp), MAX(money) FROM addon_quests WHERE character=? GROUP BY quest_id", (char,)):
        own[int(q)] = {"xp": x, "money": m}
    v = Valuer(con, addons, values, vendor, gear, own)
    zones = Q._zones(addons) if Q.available(addons) else {}
    lo, hi = level + window[0], level + window[1]
    out, used = [], set()
    zy, rxp = guide_sections(addons, wtf, work)
    for s in zy:
        used |= set(s["quests"])
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE, character_faction
    f = character_faction(con, char) or ""
    mask = {"H": HORDE_RACES | SKYBORNE["H"], "A": ALLIANCE_RACES | SKYBORNE["A"]}.get(f, HORDE_RACES | ALLIANCE_RACES | SKYBORNE["H"] | SKYBORNE["A"])
    horde = [(q, lv, zones.get(z)) for q, lv, z, races in con.execute(   # your faction's quests (both if unknown)
        "SELECT quest, level, zone, races FROM classic_quests WHERE level > 0 AND zone > 0")
        if not races or races & mask]
    for s in zy:
        if s["hi"] >= lo and s["lo"] <= hi:
            r = _section(v, s, s["quests"], xp_level)
            if r:
                out.append(r)
    for s in rxp:
        if s["hi"] >= lo and s["lo"] <= hi:
            qs = [q for q, lv, zn in horde if s["lo"] - 1 <= lv <= s["hi"] + 2 and any(_zone_match(z, zn) for z in s["zones"])]
            r = _section(v, s, qs, xp_level)
            if r:
                out.append(r)
    # Goldfang's own legs (2026-11-15): every quest of your faction by zone and level band, not just the ones the
    # guides skip; and the route through them from your level
    rows = []
    done = set() if include_done else {   # the calibration measures the zones you did: it keeps your quests in
        int(q) for (q,) in con.execute("SELECT DISTINCT quest_id FROM addon_quests WHERE character=?", (char,))}
    try:
        race = (con.execute("SELECT race FROM addon_characters WHERE character=?", (char,)).fetchone() or [None])[0]
    except sqlite3.OperationalError:
        race = None
    theirs = lambda lv, zn: other_races_start(race, lv, zn)
    for q, lv, zn in horde:
        if zn and zn not in INSTANCES and zn not in BATTLEGROUNDS and q not in done and not theirs(lv, zn):   # what's left for you
            r = v.quest(q)
            if r and r["xp"] > 0:
                rows.append((q, lv, zn, r["gold"], r["xp"]))
    legs = build_legs(rows, xp_level)
    for g in legs:
        if g["hi"] >= lo and g["lo"] <= hi:   # valued as the guide sections are (quest, reward and kill gold apart)
            r = _section(v, {"source": "Goldfang", "name": g["zone"], "lo": g["lo"], "hi": g["hi"]}, g["quests"], xp_level)
            if r:
                out.append(r)
    route = plan_route(legs, level, 60, xp_level)
    for r in out + route:
        r["gph"] = int(r["gold"] / (r["xp"] / xph)) if xph and r["xp"] else None
    out.sort(key=lambda r: -(r["perLevel"] or 0))
    return {"sections": out[:limit] if limit else out, "xph": int(xph) if xph else None,
            "route": [{k: g[k] for k in ("zone", "lo", "hi", "gold", "xp", "perLevel", "gph", "startLevel", "endLevel")}
                      | {"quests": len(g["quests"])} for g in route[:ROUTE_SHOWN]]}


def other_races_start(race, lv, zone: str | None) -> bool:
    """A quest in another race's starting area (2026-11-22 in game: a level 1 Orc's route began in Red Cloud Mesa, then
    Tirisfal): up to STARTER_MAX it's that race's, as the guide has it (guide.STARTERS, STARTER_AREAS). A race none of
    them names (no record yet, a new race's id) keeps them all."""
    from .guide import STARTER_AREAS, STARTER_MAX, STARTERS
    starts = {}
    for side in STARTERS.values():
        for name, bits in side.items():
            starts[name] = starts.get(name, 0) | bits
    bit = (1 << (int(race) - 1)) if race else 0
    if not any(b & bit for b in starts.values()):
        return False
    home = STARTER_AREAS.get(zone, zone)
    return home in starts and (lv or 99) <= STARTER_MAX and not starts[home] & bit


# ---------------------------------------------------------------------------- Goldfang's own route (2026-11-15)
# Release plan section 3: our own gold-ranked levelling route from public data (Forever's quests, their gold
# and XP all in). Legs are a zone's quests within ZONE_BAND levels
# of each other; the route takes, level by level, the leg you can do that pays the most gold per level gained.
ROUTE_SHOWN = 8           # legs of the route exported (from your level on)
ROUTE_AHEAD = 2           # a leg is doable when its lowest quest is at most this many levels above you...
ROUTE_BEHIND = 0          # ...and its highest is at least this many levels below you (lower ones give little XP)


def build_legs(rows, xp_level, band: int = ZONE_BAND, skip_zones: set | None = None) -> list:
    """rows: [(quest, level, zone, gold, xp)] -> legs [{zone, lo, hi, quests [ids], gold, xp, perLevel}], a zone's
    quests split where the level jumps more than `band` from the leg's first."""
    by_zone = {}
    for q, lv, zone, gold, xp in rows:
        if lv and lv > 0 and zone and (not skip_zones or zone not in skip_zones) and xp and xp > 0:
            by_zone.setdefault(zone, []).append((int(lv), int(q), float(gold or 0), float(xp)))
    legs = []
    for zone, qs in by_zone.items():
        qs.sort()
        cur = []
        for row in qs + [None]:
            if row is None or (cur and row[0] - cur[0][0] > band):
                if len(cur) >= 3:
                    gold, xp = sum(r[2] for r in cur), sum(r[3] for r in cur)
                    lo, hi = cur[0][0], cur[-1][0]
                    levels = xp / max(xp_level((lo + hi) // 2), 1)
                    legs.append({"zone": zone, "lo": lo, "hi": hi, "quests": [r[1] for r in cur], "gold": int(gold),
                                 "xp": int(xp), "perLevel": int(gold / levels) if levels > 0 else 0})
                cur = []
            if row is not None:
                cur.append(row)
    return legs


def plan_route(legs: list, from_level: float, to_level: int, xp_level) -> list:
    """The legs in the order to do them: at each level, the unused leg you can do now (lo <= level + ROUTE_AHEAD,
    hi >= level - ROUTE_BEHIND) with the most gold per level; its XP moves you on. A level with none is grinding."""
    out, used, lvl = [], set(), float(from_level)
    while lvl < to_level:
        L = int(lvl)
        ok = [i for i, g in enumerate(legs) if i not in used and g["lo"] <= L + ROUTE_AHEAD and g["hi"] >= L - ROUTE_BEHIND]
        if not ok:
            lvl = L + 1.0
            continue
        i = max(ok, key=lambda k: (legs[k]["perLevel"], legs[k]["xp"]))
        used.add(i)
        g = dict(legs[i], startLevel=round(lvl, 1))
        xp = g["xp"]
        while xp > 0 and lvl < to_level:      # spend the leg's XP level by level
            need = xp_level(int(lvl)) * (1 - (lvl - int(lvl)))
            if xp >= need:
                xp, lvl = xp - need, float(int(lvl) + 1)
            else:
                lvl += xp / xp_level(int(lvl))
                xp = 0
        g["endLevel"] = round(lvl, 1)
        out.append(g)
    return out


def best_rate(result: dict, level: int, goal: int) -> tuple[float, float] | None:
    """(gold per XP, share of the XP to goal covered) over the best sections from `level` to `goal`, one per level band."""
    secs = [s for s in result.get("sections", []) if s["hi"] >= level and s["lo"] <= goal and s.get("perLevel")]
    if not secs:
        return None
    gold = xp = 0.0
    covered = set()
    for s in sorted(secs, key=lambda s: -(s["gold"] / max(s["xp"], 1))):
        band = set(range(max(s["lo"], level), min(s["hi"], goal) + 1))
        if band - covered:
            covered |= band
            gold, xp = gold + s["gold"], xp + s["xp"]
    return (gold / xp if xp else 0.0), len(covered) / max(1, goal - level + 1)


CAL_MIN_HOURS = 1.0     # a zone counts toward the calibration after this many hours out in the world there
CAL_FULL_HOURS = 10.0   # ...and the calibration is taken at face value from this many hours in all
CAL_RANGE = (0.5, 1.5)


def calibration(con, addons: str | None, char: str, values: dict, wtf: Path | None, work: Path,
                days: int = 30, now: int | None = None) -> dict:
    """How the model's quest + kill gold per XP compared with what you earned, in zones you've quested in.

    Measured, per zone (last `days`, out in the world, not dungeons): money gained + mob loot at what it sells for (nodes
    and fish left out: the route counts those separately), per XP gained (without the rested bonus: it doubles XP, not
    gold). Model: the same zone's sections at the levels you were there, quest money + kill gold per XP (reward items
    left out: they're sold in town, so the measure misses them). factor = measured / model over all those zones, pulled toward 1 until there are CAL_FULL_HOURS of data.
    """
    import time as _t
    since = (now or int(_t.time())) - days * 86400
    lv_obs = con.execute("SELECT observed_at, level FROM character_xp WHERE character=? AND level IS NOT NULL ORDER BY observed_at",
                         (char,)).fetchall()

    def level_at(t):
        best = None
        for at, lv in lv_obs:
            if at <= t or best is None:
                best = lv
            if at > t:
                break
        return best

    rows = []
    for zone, hours, xp, money, t_lo, t_hi in con.execute(
            "SELECT zone, SUM(field_secs)/3600.0, SUM(xp - COALESCE(rested_xp, 0)), SUM(MAX(money, 0)), MIN(t), MAX(t) FROM addon_minutes "
            "WHERE character=? AND t>=? AND field_secs>0 AND zone IS NOT NULL AND COALESCE(dungeon,0)=0 GROUP BY zone",
            (char, since)).fetchall():
        if not hours or hours < CAL_MIN_HOURS or not xp:
            continue
        loot = sum(q * values.get(int(i), 0.0) for i, q in con.execute(
            "SELECT item_id, qty FROM addon_loot WHERE character=? AND zone=? AND t>=? AND item_id>0 AND kind NOT IN ('node','fish','skin')",
            (char, zone, since)))
        lvs = [lv for lv in (level_at(t_lo), level_at(t_hi)) if lv]
        rows.append({"zone": zone, "hours": round(float(hours), 1), "xp": int(xp), "measured": int(money + loot),
                     "lo": min(lvs) if lvs else None, "hi": max(lvs) if lvs else None})
    if not rows:
        return {"factor": 1.0, "hours": 0.0, "zones": []}
    los = [r["lo"] for r in rows if r["lo"]]
    his = [r["hi"] for r in rows if r["hi"]]
    if not los:
        return {"factor": 1.0, "hours": 0.0, "zones": []}
    base = min(los)
    secs = sections(con, addons, wtf, work, base, values, None, char, window=(-1, max(his) - base + 1), limit=None,
                    include_done=True)["sections"]
    meas = model = hours = 0.0
    used = []
    for r in rows:
        match = [s for s in secs if _zone_match(r["zone"], s["name"].split(" (")[0].split("/")[0]) or _zone_match(r["zone"], s["name"])]
        if r["lo"]:
            match = [s for s in match if s["hi"] >= r["lo"] - 1 and s["lo"] <= (r["hi"] or r["lo"]) + 1] or match
        # our own legs hold every quest of the zone: measured against them alone (a guide section repeats their quests)
        match = [s for s in match if s["source"] == "Goldfang"] or match
        sx = sum(s["xp"] for s in match)
        if not sx:
            continue
        per_xp = sum(s["questGold"] + s["killGold"] for s in match) / sx
        r["model"] = int(per_xp * r["xp"])
        meas, model, hours = meas + r["measured"], model + r["model"], hours + r["hours"]
        used.append(r)
    if not model:
        return {"factor": 1.0, "hours": 0.0, "zones": []}
    ratio = meas / model
    w = min(1.0, hours / CAL_FULL_HOURS)
    f = min(CAL_RANGE[1], max(CAL_RANGE[0], 1 + (ratio - 1) * w))
    return {"factor": round(f, 2), "ratio": round(ratio, 2), "hours": round(hours, 1), "zones": used}


def _apply(result: dict, f: float) -> dict:
    """Scale each section's quest + kill gold by the calibration factor (reward items as they are)."""
    if abs(f - 1.0) < 0.005:
        return result
    for s in result.get("sections", []):
        qk = s["questGold"] + s["killGold"]
        gold = s["rewardGold"] + qk * f
        scale = gold / s["gold"] if s["gold"] else 1.0
        s["gold"] = int(gold)
        if s.get("perLevel"):
            s["perLevel"] = int(s["perLevel"] * scale)
        if s.get("gph"):
            s["gph"] = int(s["gph"] * scale)
    result["sections"].sort(key=lambda r: -(r["perLevel"] or 0))
    return result


_cache: dict = {}


def wtf_dir(addons: str | None) -> Path | None:
    """The WTF account folder next to this AddOns folder (where each character's RXPGuides save file is)."""
    if not addons:
        return None
    acc = Path(addons).resolve().parents[1] / "WTF" / "Account"
    if not acc.exists():
        return None
    dirs = [d for d in acc.iterdir() if d.is_dir() and any(d.glob("*/*/SavedVariables"))]
    return max(dirs, key=lambda d: d.stat().st_mtime) if dirs else None


def for_char(con, addons: str | None, char: str, level: int, xph: float | None) -> dict:
    """Ranked sections around `level` for one character (cached per run)."""
    key = (char, level, int(xph or 0))
    if key not in _cache:
        from . import mobfarm as MF
        C.ensure(con)   # the Classic quest data, imported once
        values, _ = MF._values(con, addons)
        values = MF.estimate_values(values, addons)   # kill loot is a Classic estimate: vendor items don't count
        from .paths import project_root
        work = project_root() / "work" / "sv"
        wtf = wtf_dir(addons)
        res = sections(con, addons, wtf, work, level, values, xph, char)
        try:
            cal = calibration(con, addons, char, values, wtf, work)
        except Exception as e:  # noqa: BLE001  (the calibration only refines the estimate)
            cal = {"factor": 1.0, "hours": 0.0, "zones": [], "error": f"{type(e).__name__}: {e}"}
        res["calibration"] = {k: cal[k] for k in ("factor", "ratio", "hours") if k in cal}
        _cache[key] = _apply(res, cal["factor"])
    return _cache[key]
