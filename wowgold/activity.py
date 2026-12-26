"""What each way of playing earns, measured from Ledgerwright's activity log, and the fastest route to the goal.

Modes: questing, grinding, fishing, gathering (dedicated node farming), dungeon. Each minute out in the world is
labelled from the events around it:
  * dungeon    - Ledgerwright 0.8.1+ logged it inside a dungeon or raid instance;
  * fishing    - a fishing loot within the last 3 minutes (or the next one);
  * gathering  - 2+ node loots within +-5 min, more nodes than mob loots, and no quest turn-in within +-15 min;
  * questing   - a quest turn-in within +-15 min;
  * grinding   - 2+ mob loots within +-5 min (and no quest turn-in near);
  * otherwise (travel, resting between pulls) the nearest labelled minute within 10 min; beyond that it's left out.
Earnings per mode = money earned in those minutes (quest rewards, looted coin; not AH/mail/vendor windows) + loot
from those minutes at its value (AH price after the cut if the market is liquid, else what a vendor pays).
Vendor sales aren't counted: they turn loot that was already valued into gold.

Each mode is measured over your latest RECENT_HOURS of it, so the rate follows you as you level and move zones (quest
rewards and mob coin grow with level). Until a mode has MIN_HOURS of data its rate is an estimate (labelled as such); the route uses whatever is best known.
The route is the mix of modes that reaches the goal level AND the gold target in the fewest hours (a two-constraint
linear program; the optimum uses at most two modes, so all singles and pairs are checked).
"""
from __future__ import annotations

import itertools

import pandas as pd

from . import analytics as A
from .dungeonruns import RUN_GAP, run_ids

MIN_HOURS = 0.5
RECENT_HOURS = 5.0           # each mode's rate comes from your latest this-many hours of it
FISH_PER_HOUR = 150          # estimate: one catch every ~24 s including casts and walking between pools
# Estimates used until measured (Classic-era norms for levels ~25-40; labelled "estimate" wherever shown)
PRIOR = {"questing": {"xph": 15000, "gph": 5000}, "grinding": {"xph": 10000, "gph": 4000}}
INCIDENTAL_NODES = 8         # nodes per hour you pass while questing, if you gather
SKILL_PER_NODE = 0.8         # Mining points per node on the way to the next tier (orange, then yellow, some green)
COMMON_NODES = ("Copper Vein", "Tin Vein", "Iron Deposit", "Mithril Deposit", "Small Thorium Vein", "Rich Thorium Vein",
                "Heavy Thorium Vein")


def _df(con, sql, params=()):
    return pd.read_sql_query(sql, con, params=params)


def item_values(con, addons: str | None) -> dict:
    """Copper per unit you'd realistically get: AH price after the cut for liquid markets, else the vendor price. The AH
    price is held to what a vendor sells the item for (goldmethods.VENDOR_CAPS: Black Lotus at 50g)."""
    return {iid: v for iid, (v, _) in item_sources(con, addons).items()}


def vendor_sells(con, addons: str | None) -> dict:
    """{item: what a vendor pays for one}"""
    return A.vendor_sells(con, addons)


def item_sources(con, addons: str | None) -> dict:
    """{item: (copper per unit, True if that's the AH's price after the cut, False if a vendor's)}: item_values with
    where the value comes from (2026-12-10, which spot pays best: loot already worth its gold at a vendor, or still to
    sell on the AH)."""
    from .goldmethods import cap_frame
    p = cap_frame(A.current_prices(con)).set_index("item_id")
    sells = vendor_sells(con, addons)
    out = {}
    for iid in set(p.index) | set(sells):
        vend = sells.get(iid) or 0
        price = p["price"].get(iid) if iid in p.index else None
        liquid = iid in p.index and not bool(p["thin_market"].get(iid))
        ah = price * (1 - A.AH_CUT) if liquid and price == price and price else 0
        out[int(iid)] = (ah, True) if ah > vend else (vend, False)
    return out


def classify(con, char: str) -> pd.DataFrame:
    # (xp without the rested bonus, 2026-12-07: rested XP doubles kills' XP while it lasts, so a mode played rested
    # isn't faster; rested is what Goldfang after 0.29.47 records each minute, 0 before)
    m = _df(con, "SELECT t, field_secs, xp - COALESCE(rested_xp, 0) AS xp, money, zone, COALESCE(dungeon, 0) AS dungeon FROM addon_minutes "
                 "WHERE character=? AND field_secs > 0 ORDER BY t", (char,))
    if m.empty:
        return m.assign(mode=pd.Series(dtype=str))
    q = _df(con, "SELECT t FROM addon_quests WHERE character=?", (char,))["t"].to_numpy()
    loot = _df(con, "SELECT DISTINCT t, kind FROM addon_loot WHERE character=?", (char,))
    by = {k: loot.loc[loot["kind"] == k, "t"].to_numpy() for k in ("fish", "node", "mob")}

    def n(arr, lo, hi):
        return int(((arr > lo) & (arr <= hi)).sum()) if len(arr) else 0

    modes = []
    for t, dungeon in zip(m["t"], m["dungeon"]):
        if dungeon:
            modes.append("dungeon")
            continue
        quests = n(q, t - 900, t + 900)
        nodes, mobs = n(by["node"], t - 300, t + 300), n(by["mob"], t - 300, t + 300)
        if n(by["fish"], t - 180, t + 60):
            modes.append("fishing")
        elif nodes >= 2 and nodes > mobs and not quests:
            modes.append("gathering")
        elif quests:
            modes.append("questing")
        elif mobs >= 2:
            modes.append("grinding")
        else:
            modes.append(None)
    m["mode"] = modes
    # unlabelled minutes (travel, between pulls) take the nearest labelled minute within 10 minutes
    lab = m.dropna(subset=["mode"])
    if not lab.empty:
        near = pd.merge_asof(m[["t"]], lab[["t", "mode"]].rename(columns={"t": "lt"}), left_on="t", right_on="lt",
                             direction="nearest")
        fill = (m["mode"].isna()) & ((near["lt"] - m["t"]).abs() <= 600)
        m.loc[fill, "mode"] = near.loc[fill, "mode"]
    return m


MINUTE_LATE = 90   # seconds a minute's row can close after what was looted in it (it's logged every 60)


def in_minute(events: pd.DataFrame, minutes: pd.DataFrame) -> pd.DataFrame:
    """events with `minutes`' columns of the minute each fell in: the one that closes at or after it, its time as "bt"
    (none: looted while resting, an hour's fishing in a city, which went to the next minute out in the world and made
    questing 0.6g an hour read 8.1g; 2026-12-22, the product review)"""
    return pd.merge_asof(events.sort_values("t"), minutes.rename(columns={"t": "bt"}).sort_values("bt"), left_on="t", right_on="bt",
                         direction="forward", tolerance=MINUTE_LATE)


def measured(con, char: str, addons: str | None) -> dict:
    """{mode: {hours, xp, money, loot, gph, xph, nodes, node_loot, quests}} from the activity log, each mode over your
    latest RECENT_HOURS of it."""
    m = classify(con, char)
    m = m.dropna(subset=["mode"]) if not m.empty else m
    if m.empty:
        return {}
    values = item_values(con, addons)
    loot = _df(con, "SELECT t, kind, item_id, qty FROM addon_loot WHERE character=? AND item_id > 0", (char,))
    m = m.sort_values("t").reset_index(drop=True)
    # latest RECENT_HOURS per mode: count back from the newest minute (the minute that crosses the line still counts)
    back = m.iloc[::-1].groupby("mode")["field_secs"].cumsum().iloc[::-1]
    m["recent"] = (back - m["field_secs"]) < RECENT_HOURS * 3600
    nodes_by_mode, node_loot_by_mode = {}, {}
    if not loot.empty:
        loot["value"] = [q * values.get(int(i), 0) for i, q in zip(loot["item_id"], loot["qty"])]
        loot["node"] = loot["kind"] == "node"
        lv = loot.groupby(["t", "node"], as_index=False)["value"].sum()
        # (matched against every minute, so older loot can't fall into a recent minute; then only recent ones count)
        lv = in_minute(lv, m[["t", "mode", "recent"]])
        lv = lv[lv["mode"].notna() & lv["recent"].eq(True)]
        loot_by_mode = lv.groupby("mode")["value"].sum().to_dict()
        nl = lv[lv["node"]]
        nodes_by_mode = nl.groupby("mode")["t"].nunique().to_dict()          # one loot window = one node
        node_loot_by_mode = nl.groupby("mode")["value"].sum().to_dict()
    else:
        loot_by_mode = {}
    q = _df(con, "SELECT t FROM addon_quests WHERE character=?", (char,))
    out = {}
    green = _green_drops(con, char)
    if not green.empty:   # the minute each one belongs to, as for loot above
        green = in_minute(green, m[["t", "mode", "recent"]])
    for mode, g in m[m["recent"]].groupby("mode"):
        hours = g["field_secs"].sum() / 3600
        if hours <= 0:
            continue
        # spending logged as field money before Ledgerwright 0.11.1 (a trainer, a flight) isn't earning: gains only
        money, lootv, xp = float(g["money"].clip(lower=0).sum()), float(loot_by_mode.get(mode, 0.0)), float(g["xp"].sum())
        out[mode] = {"hours": hours, "xp": xp, "money": money, "loot": lootv, "gph": (money + lootv) / hours, "xph": xp / hours,
                     "nodes": int(nodes_by_mode.get(mode, 0)), "node_loot": float(node_loot_by_mode.get(mode, 0.0)),
                     "quests": int(((q["t"] >= g["t"].min() - 60) & (q["t"] <= g["t"].max())).sum()) if mode == "questing" else 0}
        if mode == "dungeon":
            out[mode]["instances"] = _instances(g, lv if not loot.empty else None)
            out[mode]["greens"] = 0 if green.empty else int((green["mode"].eq("dungeon") & green["recent"].eq(True)).sum())
    return out


def _instances(g: pd.DataFrame, lv) -> list:
    """Per instance (the minute's zone, inside the instance only): hours, runs (dungeonruns.run_ids' splitting),
    gold/h and XP/h, most time first. The walk there counts toward dungeons overall, not toward an instance."""
    g = g[g["dungeon"] == 1].sort_values("t")
    zones = g["zone"].fillna("?")
    g = g.assign(run=run_ids(zip(itertools.repeat(None), g["t"], zones)))
    out = []
    for zone, z in g.groupby(zones):
        hours = z["field_secs"].sum() / 3600
        if hours <= 0:
            continue
        runs = int(z["run"].nunique())
        loot = float(lv[lv["bt"].isin(z["t"])]["value"].sum()) if lv is not None else 0.0
        out.append({"zone": zone, "hours": hours, "runs": runs, "gph": (float(z["money"].sum()) + loot) / hours,
                    "xph": float(z["xp"].sum()) / hours})
    return sorted(out, key=lambda x: -x["hours"])


def _green_drops(con, char: str) -> pd.DataFrame:
    """Loot times of uncommon-or-better items: valued at what a vendor pays (their AH prices are too thin to trust), so
    the dungeon rate is a floor and Details says how many there were."""
    return _df(con, "SELECT l.t FROM addon_loot l JOIN items i ON i.item_id = l.item_id WHERE l.character=? "
                    "AND i.quality IN ('UNCOMMON', 'RARE', 'EPIC')", (char,))


def _nodes(con, addons: str) -> list:
    """[(node name, copper per node after the cut, skill needed)] for the common nodes, by skill. Rare spawns (Silver,
    Gold, Truesilver) can't be farmed on purpose, so they're left out."""
    from .advisor import node_value
    from .gathering_ref import MINING_NODES
    T, _ = A._skillup(addons)
    from .gathering_ref import node_skills
    need = {k: v[1] for k, v in node_skills(T).items()}
    from .goldmethods import capped_prices
    price = capped_prices(A.current_prices(con).set_index("item_id")["price"].to_dict())
    return sorted(((n, node_value(n, price), need[n]) for n in MINING_NODES if n in COMMON_NODES and n in need),
                  key=lambda x: x[2])


def _best_node(con, char: str, chars: dict, addons: str, skill: int | None = None):
    """(node name, copper per node after the cut, skill needed) for the best node at a Mining skill."""
    rank = skill if skill is not None else (chars.get(char, {}).get("Mining") or {}).get("rank")
    if rank is None:
        return None
    ok = [x for x in _nodes(con, addons) if x[2] <= rank]
    return max(ok, key=lambda x: x[1]) if ok else None


def node_zone(con, addons: str | None, node: str, char: str | None = None):
    """(zone, level it starts at) to farm a node, e.g. ("Arathi Highlands", 35) for Iron Deposits: where it spawns most
    for its skill, outside the other faction's home zones (wowgold.gamedata, Questie's Forever spawns)."""
    from . import gamedata as G
    if not addons:
        return None, None
    T, _ = A._skillup(addons)
    from .gathering_ref import node_skills
    skill = (node_skills(T).get(node) or (None, None))[1]
    return G.node_zone(con, addons, node, skill, G.character_faction(con, char) if char else None)


UNLOCK_WORTH = 1.2   # a next node's skill is a step of its own when it pays this much more ("~1.0x the gold per node", 2026-12-22)


def estimates(con, char: str, chars: dict, addons: str) -> dict:
    """Rates for modes without enough data yet, clearly estimates. Also an 'unlock' mining mode if the next node
    tier is close: its overhead is the time to get the skill points mining the current tier."""
    from .advisor import NODES_PER_HOUR_DEDICATED
    est = {}
    node = _best_node(con, char, chars, addons) if addons else None
    rank = (chars.get(char, {}).get("Mining") or {}).get("rank") or 0
    soon = _best_node(con, char, chars, addons, skill=rank + 15) if node else None
    passing = soon if soon and soon[1] > node[1] else node    # a few skill points away: you'll have it early on
    incidental = INCIDENTAL_NODES * passing[1] if passing else 0
    est["questing"] = {"xph": PRIOR["questing"]["xph"], "gph": PRIOR["questing"]["gph"] + incidental,
                       "note": "estimate" + (f" incl. ~{INCIDENTAL_NODES} {passing[0]}s/h you pass" if passing else "")}
    est["grinding"] = {"xph": PRIOR["grinding"]["xph"], "gph": PRIOR["grinding"]["gph"], "note": "estimate"}
    if node:
        est["gathering"] = {"xph": 0, "gph": NODES_PER_HOUR_DEDICATED * node[1], "note": f"estimate: ~{NODES_PER_HOUR_DEDICATED} {node[0]}s/h",
                            "label": f"Mine {node[0]}", "node": node[0], "node_value": node[1]}
        nxt = soon
        if nxt and nxt[0] != node[0] and nxt[1] >= UNLOCK_WORTH * node[1]:
            points = nxt[2] - rank
            # ~1 point per node mined below the next tier (current tier is green/yellow); overhead in hours
            est["gathering+"] = {"xph": 0, "gph": NODES_PER_HOUR_DEDICATED * nxt[1],
                                 "overhead": points / NODES_PER_HOUR_DEDICATED,
                                 "note": f"estimate: ~{NODES_PER_HOUR_DEDICATED} {nxt[0]}s/h",
                                 "label": f"Mine {nxt[0]}",
                                 "unlock": f"Get Mining {rank} -> {nxt[2]}: mine ~{points + 2} {node[0]}s "
                                           f"(unlocks {nxt[0]}s, ~{nxt[1] / node[1]:.1f}x the gold per node)"}
        # the tier after that (Iron -> Mithril at 175): too far to unlock now, but the skill comes while you quest
        # where the current best node is. plan_for prices the points you'd still lack as mining time.
        best = max(node, soon or node, key=lambda x: x[1])
        later = [x for x in _nodes(con, addons) if x[2] > rank + 15 and x[1] > best[1]]
        if later:
            n2 = later[0]
            zone, level = node_zone(con, addons, n2[0], char)
            est["gathering++"] = {"xph": 0, "gph": NODES_PER_HOUR_DEDICATED * n2[1], "node": n2[0], "node_value": n2[1],
                                  "skill": n2[2], "points": n2[2] - rank, "level": level, "zone": zone,
                                  "note": f"estimate: ~{NODES_PER_HOUR_DEDICATED} {n2[0]}s/h",
                                  "label": f"Mine {n2[0]}" + (f" in {zone}" if zone else "") + f", from Mining {n2[2]}"}
    fish = (chars.get(char, {}).get("Fishing") or {}).get("rank")
    vals = _catchable_values(con, addons, fish) if fish else []
    if vals:
        # you don't pick your catch: value an average cast at the median catchable fish
        est["fishing"] = {"xph": 0, "gph": FISH_PER_HOUR * float(pd.Series(vals).median()),
                          "note": f"estimate: ~{FISH_PER_HOUR} catches/h at ~{A.money(float(pd.Series(vals).median()))} each"}
    return est


def _catchable_values(con, addons: str, rank: int) -> list:
    """Values (copper, what you'd get) of fish you can catch at a Fishing skill: Forever's fishing sources, item
    level within reach of the skill (a loose zone proxy, as in the plan's gathering section)."""
    from . import groups as G
    T, _ = A._skillup(addons)
    ids = [int(k) for k, v in (T.get("GatheredBy") or {}).items() if G.GATHERING.get(v) == "Fishing"]
    level = {int(r[0]): r[1] for r in con.execute("SELECT item_id, level FROM items WHERE status=200 AND level IS NOT NULL")}
    values = item_values(con, addons)
    reach = rank / 5 + 5
    return [values[i] for i in ids if i in level and level[i] <= reach and values.get(i, 0) > 0]


LABELS = {"questing": "Quest", "grinding": "Grind mobs", "fishing": "Fish", "gathering": "Mine", "dungeon": "Run dungeons"}


def rates(con, char: str, chars: dict, addons: str) -> dict:
    """Best-known rate per mode: measured once there's MIN_HOURS of it, else the estimate."""
    meas = measured(con, char, addons) if addons else measured(con, char, None)
    est = estimates(con, char, chars, addons) if addons else {}
    out = {}
    for mode in set(est) | set(meas):
        base = mode.rstrip("+")
        m = meas.get(base)
        e = est.get(mode, {})
        if m and m["hours"] >= MIN_HOURS and (mode == base or e.get("node_value")):
            out[mode] = {"gph": m["gph"], "xph": m["xph"], "source": f"measured over {m['hours']:.1f} h",
                         "label": e.get("label") or LABELS.get(base, base), "hours": m["hours"]}
            for k in ("overhead", "unlock", "skill", "points", "level", "zone", "node"):
                if k in e:
                    out[mode][k] = e[k]
            nodes = m.get("nodes") or 0
            if nodes:
                out[mode]["nph"] = nodes / m["hours"]
            # nodes measured on a lower tier (Tin) say nothing about a better node (Iron, later Mithril): keep your
            # measured pace (nodes/h, the mobs and coin on the way) but value each node at the better one. Questing
            # too: the nodes you pass are worth that much if you quest where they are (the node's farming zone).
            g = est.get("gathering", {})
            node = e.get("node") or (g.get("node") if mode == "questing" else None)
            v = e.get("node_value") or (g.get("node_value") if mode == "questing" else 0) or 0
            if node and nodes and v > m["node_loot"] / nodes:
                nph = nodes / m["hours"]
                out[mode]["gph"] = m["gph"] + nph * (v - m["node_loot"] / nodes)
                out[mode]["source"] = (f"your pace over {m['hours']:.1f} h ({nph:.0f} nodes/h), valued as {node}s "
                                       f"(~{A.money(v)} each)")
                if mode == "questing":
                    zone, level = node_zone(con, addons, node, char)
                    out[mode]["label"] = f"Quest in {node.split()[0]} zones"
                    if zone:
                        out[mode]["zone"], out[mode]["level"] = zone, level
            if mode == "dungeon" and m.get("instances"):
                top = m["instances"][0]
                out[mode]["instances"] = m["instances"]
                out[mode]["label"] = f"Run {top['zone']}" if len(m["instances"]) == 1 else f"Run dungeons ({top['zone']} most)"
                out[mode]["source"] += (f", {sum(i['runs'] for i in m['instances'])} runs"
                                        + (f"; {m['greens']} green+ drops at vendor value" if m.get("greens") else ""))
        elif e:
            out[mode] = dict(e, source=e.get("note", "estimate"), label=e.get("label") or LABELS.get(base, base))
    return out


def route(rates: dict, xp_needed: float, gold_needed: float) -> dict | None:
    """Fewest hours to get xp_needed XP and gold_needed copper from the modes' rates (h_i >= 0):
    min sum h_i  s.t.  sum h_i * xph_i >= X,  sum h_i * gph_i >= G. Checks every single mode and pair."""
    X, G = max(0.0, xp_needed), max(0.0, gold_needed)
    modes = [(k, v) for k, v in rates.items() if (v.get("gph") or 0) > 0 or (v.get("xph") or 0) > 0]
    best = None

    def consider(plan):
        nonlocal best
        hours = sum(h for _, h in plan) + sum(rates[k].get("overhead", 0) for k, h in plan if h > 0)
        if best is None or hours < best[0] - 1e-9:
            best = (hours, plan)

    for k, v in modes:
        x, g = v.get("xph") or 0, v.get("gph") or 0
        if (X > 0 and x <= 0) or (G > 0 and g <= 0):
            continue
        consider([(k, max(X / x if X else 0, G / g if G else 0))])
    for (a, va), (b, vb) in itertools.combinations(modes, 2):
        xa, ga, xb, gb = va.get("xph") or 0, va.get("gph") or 0, vb.get("xph") or 0, vb.get("gph") or 0
        det = xa * gb - xb * ga
        if abs(det) < 1e-9:
            continue
        ha, hb = (X * gb - xb * G) / det, (xa * G - X * ga) / det
        if ha >= -1e-9 and hb >= -1e-9:
            consider([(a, max(ha, 0)), (b, max(hb, 0))])
    if best is None:
        return None
    hours, plan = best
    segs = []
    for k, h in sorted(plan, key=lambda kh: -(rates[kh[0]].get("xph") or 0)):   # levelling first, gold-only after
        if h <= 1e-6:
            continue
        r = rates[k]
        segs.append({"mode": k.rstrip("+"), "label": r["label"], "hours": h, "gold": h * (r.get("gph") or 0),
                     "xp": h * (r.get("xph") or 0), "source": r["source"], "unlock": r.get("unlock"),
                     "overhead": r.get("overhead", 0), "zone": r.get("zone"), "level": r.get("level"),
                     "skill": r.get("skill")})
    return {"hours": hours, "segments": segs}


def plan_for(con, char: str, chars: dict, addons: str, xp_needed: float, gold_needed: float,
             goal_level: int | None = None) -> dict:
    """the rates and the route to the goal. xp_needed: the XP left as advisor.leveling weighs it ("xp_left_now", each
    level's XP at what an hour's XP is worth now), so a mode's hours are hours_rising's at its rate (2026-12-08)"""
    r = rates(con, char, chars, addons)
    late = r.get("gathering++")
    if late:
        if goal_level and late.get("level") and late["level"] > goal_level:
            del r["gathering++"]            # its zone is above the goal level: not part of this goal
        else:
            # the skill points it needs: those from nodes you pass while levelling are free, the rest is mining time
            from .advisor import NODES_PER_HOUR_DEDICATED
            q = r.get("questing", {})
            nodes_needed = late["points"] / SKILL_PER_NODE
            passed = (xp_needed / q["xph"]) * q.get("nph", INCIDENTAL_NODES) if q.get("xph") else 0
            pace = r.get("gathering", {}).get("nph") or NODES_PER_HOUR_DEDICATED
            late["overhead"] = max(0.0, nodes_needed - passed) / pace
            late["source"] += (f"; Mining {late['skill']} needs ~{nodes_needed:.0f} more nodes"
                               + (f", ~{min(passed, nodes_needed):.0f} of them passed while leveling" if passed else ""))
    # questing gold from what the quest sections to the goal pay (wowgold.questroute), at your questing XP/hour
    q = r.get("questing")
    if q and q.get("xph") and goal_level:
        try:
            from . import questroute as QR
            from .advisor import levels
            lvl = levels(con).get(char) or None
            br = QR.usual_rate(QR.for_char(con, addons, char, lvl, q["xph"]), lvl, goal_level) if lvl else None
            if br and br[1] >= 0.5 and br[0] > 0:
                q["gphMeasured"] = q.get("gph")
                q["gph"] = br[0] * q["xph"]
                q["source"] = (q.get("source") or "") + f"; gold from what the quests to {goal_level} pay (estimate)"
        except Exception:  # noqa: BLE001  (the quest sections only refine the estimate)
            pass
    rt = route(r, xp_needed, gold_needed)
    return {"rates": r, "route": rt}

