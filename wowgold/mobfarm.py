"""Mob farms and your zones: where killing things pays, from your own play on Forever, with Classic drop rates as a
starting guess.

2026-11-14: "How come you don't ever suggest grinding certain mobs for certain items that sell well?", then: Classic
rates as a baseline (labelled), gold per zone as you level, and crowding ("find under populated areas ... not
fighting for spawns").

  * measured - mobs you've looted MIN_CORPSES+ corpses of (Ledgerwright 0.13+ logs the mob of each loot window).
    Drop rates: your own, blended with the Classic estimate (wowgold.classicdb) as PRIOR_KILLS kills' worth, so
    yours take over as you farm. Corpses per hour: your own pace on that mob (runs of kills with gaps under GAP s).
  * try      - mobs near your level that Forever has (Questie's Forever data) ranked by expected value per kill:
    Classic rates where cmangos has the mob, else "rate unknown" (Forever's new mobs). Gold/hour at YOUR pace
    (your runs of kills, else DEFAULT_KPH, labelled).
  * zones    - per zone you've played (last ZONE_DAYS days): gold/hour (coin + loot at what it sells for), XP/hour,
    kills/hour, and crowding in YOUR copy of the zone (sharding makes realm-wide /who counts useless for spawns):
    the share of hostile mobs on your nameplates someone else had tagged, how many were in view on average
    (a farmed-out area shows few), and your kill pace there against your usual pace.
  * market   - each farm's main drop on the AH: price trend over the last week and whether it's oversupplied, since
    a farm everyone is doing shows up there whatever shard you're on.
Values: AH price after the cut, capped at the region's sale price (a farm sells a lot of one thing), else vendor.
Rates are per looted corpse: the game opens no loot window on an empty one.
"""
from __future__ import annotations

import time

import pandas as pd

from . import analytics as A
from . import classicdb as C
from . import questie as Q
from .killtime import DUNGEONS

MIN_CORPSES = 15          # looted corpses before a mob counts as measured
PRIOR_KILLS = 20          # the Classic estimate counts as this many kills of evidence
GAP = 180                 # seconds between kills that still count as one run of farming
MIN_RUN = 5               # corpses in a run before it says anything about your pace
DEFAULT_KPH = 30          # kills an hour when nothing of yours is measured (an estimate, labelled; a warrior rests)
# not farms: instances (their mobs don't respawn for you), and totems, critters and gas clouds (cmangos CreatureType)
# (the Classic dungeons' names from killtime.DUNGEONS, 2026-12-08: one table of them), and the raids
INSTANCES = {n for _, _, names in DUNGEONS for n in names} | {
    "Molten Core", "Onyxia's Lair", "Blackwing Lair", "Zul'Gurub", "Ruins of Ahn'Qiraj", "Ahn'Qiraj", "Temple of Ahn'Qiraj",
    "Naxxramas", "Hyjal Summit", "Barrow Deeps"}
# WoW Forever's own dungeons (QuestieDB's Forever dungeon table, 1.1.9: each with its entrance). 2026-12-02: none were
# here, so their quests counted as open-world ones: the Horde route, solo too, had A Lost Memento, whose item drops only
# inside Blackmaw Hold (and mob farms could be offered inside them)
FOREVER_INSTANCES = {"The Hall of Thanes", "Ruins of Lordaeron", "Excavation Site: Wetlands", "City of Dalaran",
                     "The Drowned City", "Krol'dok Stronghold", "Alcaz Prison", "Blackmaw Hold", "The Shaper's Terrace"}
INSTANCES = INSTANCES | FOREVER_INSTANCES
NOT_FARMS = {8, 11, 13}
TRY_LEVELS = (-2, 2)      # mobs from 2 under to 2 over your level, the highest of them (2026-12-23, the advice review: a
                          # level 44 sent to grind "level 46-48" at the pace of its own level)
TRY_LIMIT = 10
MEASURED_LIMIT = 8
# Forever-only mobs (no Classic rates): only these trade goods, since Questie lists every item ever seen from a mob
TRY_SUBCLASSES = {"Elemental", "Cloth", "Cooking", "Leather"}
TRY_MIN_VALUE = 300
ZONE_DAYS = 14
ZONE_MIN_HOURS = 0.25
CROWD_BUSY = 0.25         # a quarter of the mobs around you already tagged: contested
CROWD_PLAYERS = 3         # ...or this many other players fighting near you, on average


def _pace(times: list[int]) -> tuple[int, float]:
    """(corpses, hours) over your runs of MIN_RUN+ kills: how fast you kill when you farm."""
    runs, cur = [], [times[0]] if times else []
    for t in times[1:]:
        if t - cur[-1] <= GAP:
            cur.append(t)
        else:
            runs.append(cur)
            cur = [t]
    if cur:
        runs.append(cur)
    n, secs = 0, 0.0
    for r in runs:
        if len(r) >= MIN_RUN:
            span = r[-1] - r[0]
            n += len(r)
            secs += span + span / (len(r) - 1)   # the first kill took about one gap too
    return n, secs / 3600


def _values(con, addons):
    from . import activity as ACT
    values = dict(ACT.item_values(con, addons))
    p = A.current_prices(con).set_index("item_id")
    vend = ACT.vendor_sells(con, addons)
    for iid, sale in p["DBRegionSaleAvg"].items():
        if sale == sale and sale and int(iid) in values:   # (never under what a vendor pays)
            values[int(iid)] = min(values[int(iid)], A.net_sale(float(sale), vend.get(int(iid))))
    return values, p


def estimate_values(values: dict, addons: str | None) -> dict:
    """Item values for Classic-estimate farms: items vendors sell count 0 (2026-11-14 review: cmangos has Dalaran Miners
    drop Coal, Weak and Strong Flux 100% of the time; you can't sell a farm's worth of a vendor item, e.g. Strong Flux
    sells ~15 a day region-wide). What you actually loot is still valued in full (measured farms)."""
    buy, _ = A.vendor_prices(addons)
    return {i: (0.0 if i in buy else v) for i, v in values.items()}


SATURATED_TREND = -0.10   # the main drop's price down 10%+ over the week: lots of people farming it


def market(prices, trends: dict, item: int | None) -> dict | None:
    """The main drop on the AH: {item, trend (change over the window), hours, listed, oversupplied, saturated}."""
    if not item or item not in prices.index:
        return None
    r = prices.loc[item]
    tr = trends.get(item)
    listed = r.get("listed_qty")
    over = bool(r.get("oversupplied")) if r.get("oversupplied") == r.get("oversupplied") else False
    out = {"item": int(item), "listed": int(listed) if listed == listed and listed is not None else None, "oversupplied": over}
    if tr:
        out["trend"], out["hours"] = round(float(tr[0]), 2), int(tr[1])
    out["saturated"] = bool(over or (tr and tr[0] <= SATURATED_TREND))
    return out


# How much of a farm's haul the auction house takes: this share of what sells there in a day, an hour's farming. The rest at a vendor's price. (2026-12-22, the advice review: a level 8 was offered 16g an hour from
# Farmer's Brooms, 9 of which sell a day; Magic Dust made a level 16's Dust Devils 36g an hour)
HOUR_SHARE = 0.10


def depth(prices) -> dict:
    """{item: how many sell a day here}, where that's known"""
    col = prices.get("plan_sold_per_day", prices.get("DBRegionSoldPerDay"))
    return {} if col is None else {int(i): float(n) for i, n in col.items() if n == n and n is not None}


def an_hour(rate: dict, coin: float, kph: float, values: dict, sold: dict, vendor: dict) -> float:
    """what an hour's kills bring: coin, and each drop at its price for as many as the auction house takes"""
    out = (coin or 0) * kph
    for i, r in rate.items():
        v, n = values.get(i, 0.0), r * kph
        most = sold[i] * HOUR_SHARE if i in sold else n
        out += min(n, most) * v + max(0.0, n - most) * min(v, vendor.get(i) or 0)
    return out


def common(rates: dict) -> dict:
    """An estimate's drops: the ones you'd see in an hour, 1 kill in 20 or more often. (A pattern Classic dropped 2% of the
    time was all of a farm's "27g an hour", 2026-12-22)"""
    return {i: r for i, r in rates.items() if r >= 0.05}


ELEMENTAL = 4   # (classic_npc's creature type)


def guess_ok(ctype, coin) -> bool:
    """Can Classic's drop rates be taken as rates a kill? They count the corpses that had something. Most mobs carry coin
    or a hide, so that's nearly every one; an elemental without coin is empty most of the time (players report 2 Elemental
    Air from 50 Whirlwind Stormwalkers, against a listed 84%), so its value isn't known till someone measures it.
    (2026-12-22, the advice review: a level 30 was told to grind Whirlwind Shredders for 15g an hour, a level 32 for 92g)"""
    return not (ctype == ELEMENTAL and not coin)


def _main_drop(drops: list) -> int | None:
    best = max(drops, key=lambda d: (d.get("per100") or 100) * (d.get("value") or 0), default=None)
    return best and best["item"]


def your_pace(con, char: str) -> tuple[float, str]:
    """Kills an hour when you farm: over all your runs of kills (any mob), else DEFAULT_KPH (estimate)."""
    times = sorted(int(r[0]) for r in con.execute(
        "SELECT DISTINCT t FROM addon_loot WHERE character=? AND kind='mob' AND item_id=-1", (char,)))
    n, hours = _pace(times)
    if n >= MIN_CORPSES and hours > 0:
        return n / hours, f"your pace over {n} kills"
    return float(DEFAULT_KPH), "estimate"


def measured(con, char: str, values: dict, names: dict, have_classic: bool = False, addons: str | None = None) -> list:
    df = pd.read_sql_query("SELECT t, item_id, qty, zone, npc FROM addon_loot WHERE character=? AND kind='mob' AND npc IS NOT NULL",
                           con, params=(char,))
    out = []
    from . import activity as ACT
    try:
        sold, vend = depth(A.current_prices(con).set_index("item_id")), ACT.vendor_sells(con, addons)
    except Exception:  # noqa: BLE001  (no prices yet: every drop at its value)
        sold, vend = {}, {}
    for npc, g in df.groupby("npc"):
        npc = int(npc)
        corpses = int(g.loc[g["item_id"] == -1, "qty"].sum())
        if corpses < MIN_CORPSES:
            continue
        coin = float(g.loc[g["item_id"] == 0, "qty"].sum()) / corpses
        own = {int(i): float(q) for i, q in g[g["item_id"] > 0].groupby("item_id")["qty"].sum().items()}
        prior = C.rates(con, npc) if have_classic else {}
        w = PRIOR_KILLS if prior else 0
        rate = {iid: (own.get(iid, 0.0) + prior.get(iid, 0.0) * w) / (corpses + w) for iid in set(own) | set(prior)}
        per = coin + sum(r * values.get(i, 0.0) for i, r in rate.items())
        times = sorted(set(int(t) for t in g.loc[g["item_id"] == -1, "t"]))
        n, hours = _pace(times)
        kph = n / hours if hours > 0 else None
        if kph:   # (what an hour of it sells for, not one kill's times the kills: an_hour)
            per = an_hour(rate, coin, kph, values, sold, vend) / kph
        info = (Q.npc(addons, npc) if addons and Q.available(addons) else None) or {}
        zone = info.get("zone") or (g["zone"].mode().iat[0] if g["zone"].notna().any() else None)
        top = sorted(rate.items(), key=lambda kv: -kv[1] * values.get(kv[0], 0.0))[:3]
        out.append({"npc": npc, "name": info.get("name") or f"NPC {npc}", "zone": zone, "min": info.get("min"), "max": info.get("max"),
                    "corpses": corpses, "perKill": int(per), "coin": int(coin), "kph": round(kph, 1) if kph else None,
                    "gph": int(per * kph) if kph else None, "source": "your kills" + (" + Classic" if prior else ""),
                    "drops": [{"item": i, "name": names.get(i), "per100": round(100 * r, 1), "value": int(values.get(i, 0))}
                              for i, r in top]})
    out.sort(key=lambda x: -(x["gph"] or x["perKill"]))
    return out[:MEASURED_LIMIT]


def spots(addons: str, npc: int) -> int:
    """How many places a mob spawns at, all its zones together (at most 50 a zone counted)."""
    from .questdb import _spawns
    return sum(len(v) for v in _spawns(Q._row(Q._meta(addons), f"X-Npc-{npc}-7"), 50).values())


def to_try(con, addons: str | None, level: int | None, values: dict, prices, names: dict, skip: set, have_classic: bool,
           kph: float, faction: str | None = None, vendor: dict | None = None) -> list:
    """Mobs Forever has near `level`, by expected value per kill (Classic rates), plus Forever-only mobs that drop
    trade goods worth trying (no rate)."""
    if not (addons and level and Q.available(addons)):
        return []
    lo, hi = level + TRY_LEVELS[0], level + TRY_LEVELS[1]
    from .gamedata import HOME
    # (nor in the other side's own lands: guards and towns, 2026-12-22: Horde players were sent to Westfall)
    skip_zones = INSTANCES | _battlegrounds() | HOME.get({"H": "A", "A": "H"}.get(faction or "", ""), set())
    sold = depth(prices)
    out = []
    if have_classic:
        for npc, name, mn, mx, rank, coin, ctype in con.execute(
                "SELECT npc, name, min, max, rank, coin, ctype FROM classic_npc WHERE rank=0 AND max>=? AND max<=?", (lo, hi)).fetchall():
            if npc in skip or ctype in NOT_FARMS:
                continue
            info = Q.npc(addons, npc)
            if not info or info.get("rank") or not info.get("zone") or info["zone"] in skip_zones or not guess_ok(ctype, coin):
                continue   # not on Forever (Questie doesn't know it), an elite/rare there, or in a dungeon
            if info.get("min") and not lo <= (info.get("max") or info["min"]) <= hi:
                continue   # (another level on Forever: Caer Darrow's citizens are 57 there, and a level 15 was sent to them)
            if spots(addons, npc) < FARM_SPAWNS:
                continue   # (no camp: "Worth grinding: Granistad", one named beast, 2026-12-22)
            if townsfolk(addons, npc):
                continue
            rate = common(C.rates(con, npc))
            worth = sorted(((i, r, r * values.get(i, 0.0)) for i, r in rate.items()), key=lambda x: -x[2])
            per = an_hour(rate, coin, kph, values, sold, vendor or {}) / kph if kph else 0
            if per < 100:
                continue
            out.append({"npc": npc, "name": info.get("name") or name, "zone": info.get("zone"), "min": info.get("min") or mn,
                        "max": info.get("max") or mx, "perKill": int(per), "gph": int(per * kph), "source": "Classic estimate",
                        "drops": [{"item": i, "name": names.get(i), "per100": round(100 * r, 1), "value": int(values.get(i, 0))}
                                  for i, r, w in worth[:3] if w > 0]})
    # Forever's own mobs (no Classic rates): those that drop trade goods worth trying
    known = {x["npc"] for x in out} | skip
    cls = {int(r[0]): r[1] for r in con.execute("SELECT item_id, item_subclass FROM items WHERE item_class='Trade Goods'")}
    by_npc = {}
    for iid in prices.index:
        iid = int(iid)
        spd = prices["DBRegionSoldPerDay"].get(iid)
        if values.get(iid, 0) >= TRY_MIN_VALUE and spd == spd and (spd or 0) >= 10 and cls.get(iid) in TRY_SUBCLASSES:
            for npc in Q.drops(addons, iid):
                if npc not in known and not (have_classic and C.coin(con, npc) is not None):
                    by_npc.setdefault(npc, []).append(iid)
    for npc, items in by_npc.items():
        info = Q.npc(addons, npc)
        if not info or info.get("rank") or not info.get("min") or not info.get("zone") or info["zone"] in skip_zones:
            continue
        if not lo <= (info.get("max") or info["min"]) <= hi:
            continue
        if spots(addons, npc) < FARM_SPAWNS:
            continue
        items.sort(key=lambda i: -values.get(i, 0))
        out.append({"npc": npc, "name": info["name"], "zone": info.get("zone"), "min": info["min"], "max": info.get("max"),
                    "perKill": None, "gph": None, "source": "Forever mob: rate unknown",
                    "drops": [{"item": i, "name": names.get(i), "value": int(values.get(i, 0))} for i in items[:3]]})
    out.sort(key=lambda x: (x["perKill"] is None, -(x["perKill"] or 0), abs(((x["min"] or 0) + (x["max"] or 0)) / 2 - level)))
    return out[:TRY_LIMIT]


def zones(con, char: str, values: dict, days: int = ZONE_DAYS, now: int | None = None) -> list:
    """Per zone you've played lately: gold/hour, XP/hour (without the rested bonus), kills/hour and crowding."""
    since = (now or int(time.time())) - days * 86400
    m = pd.read_sql_query("SELECT zone, field_secs, xp - COALESCE(rested_xp, 0) AS xp, money, mobs_seen, mobs_tapped, mobs_samples, players_near FROM addon_minutes "
                          "WHERE character=? AND t>=? AND field_secs>0 AND zone IS NOT NULL AND COALESCE(dungeon,0)=0",
                          con, params=(char, since))
    if m.empty:
        return []
    loot = pd.read_sql_query("SELECT zone, item_id, qty FROM addon_loot WHERE character=? AND t>=? AND zone IS NOT NULL AND item_id>0",
                             con, params=(char, since))
    kills = dict(con.execute("SELECT zone, SUM(qty) FROM addon_loot WHERE character=? AND t>=? AND item_id=-1 GROUP BY zone",
                             (char, since)).fetchall())
    ktimes = {}
    for zone, t in con.execute("SELECT DISTINCT zone, t FROM addon_loot WHERE character=? AND t>=? AND item_id=-1 ORDER BY t",
                               (char, since)):
        ktimes.setdefault(zone, []).append(int(t))
    lv = {}
    if not loot.empty:
        loot["v"] = [q * values.get(int(i), 0.0) for i, q in zip(loot["item_id"], loot["qty"])]
        lv = loot.groupby("zone")["v"].sum().to_dict()
    out = []
    for zone, g in m.groupby("zone"):
        hours = g["field_secs"].sum() / 3600
        if hours < ZONE_MIN_HOURS:
            continue
        gold = float(g["money"].clip(lower=0).sum()) + float(lv.get(zone, 0.0))
        seen = pd.to_numeric(g["mobs_seen"], errors="coerce").fillna(0).sum()
        samples = pd.to_numeric(g["mobs_samples"], errors="coerce").fillna(0).sum()
        crowd = (pd.to_numeric(g["mobs_tapped"], errors="coerce").fillna(0).sum() / seen) if seen >= 30 else None
        n, ph = _pace(ktimes.get(zone, []))
        near = pd.to_numeric(g["players_near"], errors="coerce").dropna()
        out.append({"zone": zone, "hours": round(float(hours), 1), "gph": int(gold / hours), "xph": int(g["xp"].sum() / hours),
                    "kph": round((kills.get(zone) or 0) / hours, 1) if kills.get(zone) else None,
                    "crowd": round(float(crowd), 2) if crowd is not None else None,
                    "players": round(float(near.mean()), 1) if len(near) >= 5 else None,   # other players fighting nearby
                    "busy": bool((crowd is not None and crowd >= CROWD_BUSY) or (len(near) >= 5 and near.mean() >= CROWD_PLAYERS)),
                    "density": round(float(seen / samples), 1) if samples >= 18 else None,   # mobs in view, on average
                    "pace": round(n / ph, 1) if n >= MIN_CORPSES and ph > 0 else None})       # your kills/h farming there
    out.sort(key=lambda z: -z["gph"])
    return out


EV_LEVELS = (-8, 4)       # mobs whose Classic value per kill goes to the game (the grind verdict for what you're killing)


def per_kill_table(con, addons: str | None, level: int | None, values: dict) -> dict:
    """{npc: {k = copper per kill (Classic estimate), n = name}} for normal mobs around `level`, so the game can value what
    you're killing before you've killed enough of it to measure."""
    if not level:
        return {}
    out = {}
    lo, hi = level + EV_LEVELS[0], level + EV_LEVELS[1]
    for npc, name, coin, ctype in con.execute("SELECT npc, name, coin, ctype FROM classic_npc WHERE rank=0 AND max>=? AND min<=?",
                                             (lo, hi)).fetchall():
        if ctype in NOT_FARMS or not guess_ok(ctype, coin):
            continue
        per = (coin or 0) + sum(r * values.get(i, 0.0) for i, r in C.rates(con, npc).items())
        if per >= 20:
            out[int(npc)] = {"k": int(per), "n": name}
    return out


def farms(con, addons: str | None, char: str, level: int | None) -> dict:
    values, prices = _values(con, addons)
    names = prices["name"].to_dict()
    have_classic = C.ensure(con)
    kph, pace_src = your_pace(con, char)
    mine = measured(con, char, values, names, have_classic, addons)
    est = estimate_values(values, addons)
    from . import activity as ACT
    from .gamedata import character_faction
    tries = to_try(con, addons, level, est, prices, names, {m["npc"] for m in mine}, have_classic, kph,
                   character_faction(con, char), ACT.vendor_sells(con, addons))
    from . import opportunities as O
    trends = O.price_trends(con)
    for x in mine + tries:
        mk = market(prices, trends, _main_drop(x.get("drops") or []))
        if mk:
            x["market"] = mk
    return {"measured": mine, "try": tries, "ev": per_kill_table(con, addons, level, est) if have_classic else {},
            "zones": zones(con, char, values), "pace": round(kph), "paceSource": pace_src,
            "minCorpses": MIN_CORPSES, "questie": bool(addons and Q.available(addons)), "classic": have_classic}


def _battlegrounds() -> set:
    from .questroute import BATTLEGROUNDS
    return BATTLEGROUNDS


FARM_SPAWNS = 8        # a mob with this many spawns or more is a camp worth farming (level_farms)
FARM_LEVELS = (-3, 1)  # mobs from 3 under to 1 over a level: killed quickly, still worth it
FARM_TOP = 3           # farms kept per level
FARM_KPH = DEFAULT_KPH


def townsfolk(addons, npc: int) -> bool:
    """an NPC friendly to one side: a guard or a townsman, no farm for either ("Worth grinding: Stonard Grunt", to a dwarf.
    2026-12-23, the advice review)"""
    s = Q._row(Q._meta(addons), f"X-Npc-{npc}-S")
    return isinstance(s, dict) and bool(s.get(13))


def level_farms(con, addons: str | None, faction: str) -> dict:
    """{level: [{npc, name, zone, min, max, perKill, gph}, ...]} the best mob farms for each level 1-60 for a faction:
    normal mobs on Forever (not in a dungeon or battleground, not the faction's own), FARM_SPAWNS or more of them, by
    Classic's coin and drop rates at auction prices (estimate_values), at FARM_KPH kills an hour (2026-11-24, the owner:
    the gold path is "to help players get their level 40 and 60 mount money": where to farm when you're behind)."""
    if not (addons and Q.available(addons)) or not C.ensure(con):
        return {}
    values, prices = _values(con, addons)
    est = estimate_values(values, addons)
    from . import activity as ACT
    from .gamedata import HOME
    sold, vend = depth(prices), ACT.vendor_sells(con, addons)
    theirs = HOME.get({"H": "A", "A": "H"}.get(faction, ""), set())
    meta = Q._meta(addons)
    from .questdb import _spawns
    mobs = []
    # (what each one's skin gives, for a character who skins. 2026-12-23, the advice review: every beast's was counted as
    # 1.3 of its level's leather, and a level 20 hunter was sent to skin spiders for an hour, which have no skin)
    skins = {}
    for npc, item, q in con.execute("SELECT npc, item, per_skin FROM classic_skins"):
        skins[npc] = skins.get(npc, 0.0) + q * est.get(item, 0.0)
    for npc, name, mn, mx, coin, ctype in con.execute(
            "SELECT npc, name, min, max, coin, ctype FROM classic_npc WHERE rank=0").fetchall():
        if ctype in NOT_FARMS or not guess_ok(ctype, coin):
            continue
        info = Q.npc(addons, npc)
        if not info or info.get("rank") or not info.get("zone") or info["zone"] in INSTANCES | _battlegrounds() | theirs:
            continue
        s = Q._row(meta, f"X-Npc-{npc}-S")
        if isinstance(s, dict) and s.get(13):
            continue   # (friendly to you or to the other side: a town's guards, not a farm)
        sp = _spawns(Q._row(meta, f"X-Npc-{npc}-7"), 50)
        if sum(len(v) for v in sp.values()) < FARM_SPAWNS:
            continue
        per = an_hour(common(C.rates(con, npc)), coin, FARM_KPH, est, sold, vend) / FARM_KPH
        if per <= 0:
            continue
        z, pts = max(sp.items(), key=lambda kv: len(kv[1]))   # (where most of them are)
        mobs.append({"npc": int(npc), "name": info["name"] or name, "zone": info["zone"], "min": info["min"] or mn,
                     "max": info["max"] or mx, "perKill": int(per), "gph": int(per * FARM_KPH),
                     "skin": int(skins.get(npc, 0.0) * FARM_KPH), "area": int(z), "spots": [tuple(p) for p in pts[:6]]})
    out = {}
    for lv in range(1, 61):
        here = [m for m in mobs if m["min"] >= lv + FARM_LEVELS[0] and m["max"] <= lv + FARM_LEVELS[1]]
        best = sorted(here, key=lambda m: -m["gph"])[:FARM_TOP]
        # (and the best for a skinner, when that's another: the game picks by what you can do)
        for m in sorted(here, key=lambda m: -(m["gph"] + m["skin"]))[:2]:
            if m["skin"] and m not in best:
                best.append(m)
        if best:
            out[lv] = best
    return out
