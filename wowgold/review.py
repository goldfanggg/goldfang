"""The week in review: what earned what over the last DAYS days, across all your characters, so you can see which
way of playing pays and whether the rules still hold on your own data.

  * out in the world, per mode (wowgold.activity's labels: questing, gathering, grinding, fishing, dungeon): hours,
    gold (coin and quest rewards, plus loot at what it sells for) and XP. Spending isn't income: minutes where money
    went down (a trainer, a repair) count as zero here;
  * the AH (TSM accounting, net of the cut), split by what was sold: resale (bought to sell again), crafted (a recipe
    one of you knows makes it), gathered (from your gathering professions), other (drops);
  * vendor sales (TSM accounting);
  * resale results (opportunities.flip_results over the same days), per source, with a verdict once a source has
    MIN_RESULTS sales: too few and the honest answer is "not enough data yet";
  * gold change per character over the window (TSM's gold log and DataStore readings);
  * which spot pays best (2026-12-10, the owner: "Do the store page and which spot pays best"): each place you've
    played out in the world over the last SPOT_DAYS days (a zone, or a dungeon by its name) and how you played it
    there, its gold an hour split into gold you have (coin, quest rewards and loot a vendor pays most for) and loot
    still to sell on the AH (at its price after the cut), from SPOT_HOURS of play there; the best SPOT_MAX.
"""
from __future__ import annotations

import time

import pandas as pd

from . import activity as ACT
from . import analytics as A
from . import opportunities as O

DAYS = 7
# Sales that turn loot into gold: what you looted is already counted, at what it sells for, in the time you looted it
# (and on the character that looted it, wherever it's sold: the bank selling Tarn's ore doesn't make the bank's time pay)
LOOT_SALES = {"ah_gathered", "ah_other", "vendor"}
MIN_RESULTS = 5       # sales of a resale source before it gets a verdict
SPOT_DAYS = 30        # which spot pays best: a month of play (a week is too little for most places)
SPOT_HOURS = 0.5      # play in a place before it's listed
SPOT_MAX = 8
LABELS = {"questing": "Questing", "gathering": "Gathering", "grinding": "Grinding mobs", "fishing": "Fishing",
          "dungeon": "Dungeons", "ah_resale": "AH: resold buys (profit)", "ah_crafted": "AH: your crafts (profit)",
          "ah_gathered": "AH: what you gathered", "ah_other": "AH: drops and other", "vendor": "Vendor sales"}


def _classify(con, char: str, cache: dict | None):
    """activity.classify, kept in `cache` for the review's parts (the week and the spots read the same minutes)"""
    if cache is None:
        return ACT.classify(con, char)
    if char not in cache:
        cache[char] = ACT.classify(con, char)
    return cache[char]


def _field(con, addons, since: int, keep=None, cache=None) -> dict:
    """{mode: {hours, gold, xp}} across characters (this ruleset's, with `keep`), minutes since `since`."""
    values = ACT.item_values(con, addons)
    out = {}
    for (char,) in con.execute("SELECT DISTINCT character FROM addon_minutes"):
        if keep is not None and not keep(char):
            continue
        m = _classify(con, char, cache)
        if m.empty:
            continue
        m = m.sort_values("t").reset_index(drop=True)
        loot = O._df(con, "SELECT t, item_id, qty FROM addon_loot WHERE character=? AND item_id > 0 AND t >= ?", (char, since))
        if not loot.empty:
            loot["value"] = [q * values.get(int(i), 0) for i, q in zip(loot["item_id"], loot["qty"])]
            lv = loot.groupby("t", as_index=False)["value"].sum().sort_values("t")
            lv = pd.merge_asof(lv, m[["t", "mode"]].rename(columns={"t": "bt"}), left_on="t", right_on="bt", direction="forward")
            loot_by = lv.dropna(subset=["mode"]).groupby("mode")["value"].sum().to_dict()
        else:
            loot_by = {}
        w = m[(m["t"] >= since) & m["mode"].notna()]
        for mode, g in w.groupby("mode"):
            o = out.setdefault(mode, {"hours": 0.0, "gold": 0.0, "xp": 0.0})
            o["hours"] += g["field_secs"].sum() / 3600
            o["gold"] += float(g["money"].clip(lower=0).sum()) + float(loot_by.get(mode, 0.0))
            o["xp"] += float(g["xp"].sum())
    return out


def spots(con, addons, since: int, keep=None, cache=None) -> list[dict]:
    """[{zone, mode, dungeon, hours, coin, vendor, ah, gph}] for each place and way of playing it with SPOT_HOURS or
    more since `since`, best gold an hour first. Loot counts where it was looted: in the minute it fell in (as _field)."""
    values = ACT.item_sources(con, addons)
    acc = {}
    for (char,) in con.execute("SELECT DISTINCT character FROM addon_minutes"):
        if keep is not None and not keep(char):
            continue
        m = _classify(con, char, cache)
        if m.empty:
            continue
        m = m.sort_values("t").reset_index(drop=True)
        loot = O._df(con, "SELECT t, item_id, qty FROM addon_loot WHERE character=? AND item_id > 0 AND t >= ?", (char, since))
        by_minute = {}
        if not loot.empty:
            loot["ah"] = [q * values[int(i)][0] if values.get(int(i), (0, False))[1] else 0 for i, q in zip(loot["item_id"], loot["qty"])]
            loot["vendor"] = [q * values[int(i)][0] if not values.get(int(i), (0, True))[1] else 0 for i, q in zip(loot["item_id"], loot["qty"])]
            lv = loot.groupby("t", as_index=False)[["ah", "vendor"]].sum().sort_values("t")
            lv = pd.merge_asof(lv, m[["t"]].rename(columns={"t": "bt"}), left_on="t", right_on="bt", direction="forward")
            for bt, g in lv.dropna(subset=["bt"]).groupby("bt"):
                by_minute[int(bt)] = (float(g["ah"].sum()), float(g["vendor"].sum()))
        w = m[(m["t"] >= since) & m["mode"].notna() & m["zone"].notna()]
        for r in w.itertuples(index=False):
            key = (r.zone, r.mode)
            o = acc.setdefault(key, {"secs": 0.0, "coin": 0.0, "vendor": 0.0, "ah": 0.0, "dungeon": bool(r.dungeon)})
            o["secs"] += r.field_secs
            o["coin"] += max(0, r.money)
            ah, vend = by_minute.get(int(r.t), (0.0, 0.0))
            o["ah"] += ah
            o["vendor"] += vend
    out = []
    for (zone, mode), o in acc.items():
        hours = o["secs"] / 3600
        if hours < SPOT_HOURS:
            continue
        gold = o["coin"] + o["vendor"] + o["ah"]
        out.append({"zone": zone, "mode": mode, "label": LABELS.get(mode, mode), "dungeon": o["dungeon"], "hours": round(hours, 1),
                    "coin": int(o["coin"]), "vendor": int(o["vendor"]), "ah": int(o["ah"]), "gph": int(gold / hours)})
    out.sort(key=lambda s: -s["gph"])
    return out[:SPOT_MAX]


# kinds whose gold is profit, not takings: what you paid (the buy) or the mats (the craft) comes off (2026-11-14: the
# Week tab showed resale at +5g 98s in sales while it was -7c after what was paid)
COSTED = {"ah_resale", "ah_crafted"}


def _sale_costs(con, crafted: set, craft_cost: dict) -> dict:
    """{(time, item_id): cost} for every AH sale: your purchases of that item first, oldest first (TSM's buys: the AH
    and vendors), then the mats at today's prices if one of you crafts it. Sales of things you neither bought nor
    crafted cost nothing (loot)."""
    tx = A.tsm_transactions(con)
    buys = tx["tsm_buys"]
    lots = {}
    if not buys.empty:
        for b in buys.dropna(subset=["item_id"]).sort_values("time").itertuples():
            lots.setdefault(int(b.item_id), []).append([int(b.time), int(b.quantity), float(b.price)])
    out = {}
    sales = tx["tsm_sales"]
    if sales.empty:
        return out
    for r in sales[sales["source"] == "Auction"].dropna(subset=["item_id"]).sort_values("time").itertuples():
        iid, need, cost = int(r.item_id), int(r.quantity), 0.0
        for lot in lots.get(iid, []):
            if need <= 0:
                break
            if lot[0] <= r.time and lot[1] > 0:
                take = min(lot[1], need)
                cost += take * lot[2]
                lot[1] -= take
                need -= take
        if need > 0 and iid in crafted and craft_cost.get(iid):
            cost += need * craft_cost[iid]
        out[(int(r.time), iid)] = out.get((int(r.time), iid), 0.0) + cost
    return out


def _sales(con, addons, chars: dict, since: int, keep=None) -> dict:
    """{key: {gold, n}} for AH sales (by kind) and vendor sales since `since`. For resale and your crafts, gold is the
    profit (takings - cost) and takings/cost are kept too."""
    tx = A.tsm_transactions(con)
    s = tx["tsm_sales"]
    out = {}
    if s.empty:
        return out
    s = s[(s["time"] >= since) & s["item_id"].notna()]
    if keep is not None and "player" in s:
        s = s[s["player"].map(keep)]
    resold = {}
    try:
        for iid, t in con.execute(f"SELECT item_id, MIN(t) FROM addon_purchases WHERE source IN ({','.join('?' * len(O.RESOLD))}) "
                                  "GROUP BY item_id", O.RESOLD):
            resold[int(iid)] = int(t)
    except Exception:  # noqa: BLE001
        pass
    crafted, gathered = set(), set()
    if addons:
        from . import groups as G
        T, R = A._skillup(addons)
        mine = {p for per in chars.values() for p in per}
        known = {sp for per in chars.values() for info in per.values() for sp in info.get("spells", ())}
        crafted = {r["output"][0] for sp, r in R.items() if r["output"] and sp in known}
        gathered = {int(k) for k, v in (T.get("GatheredBy") or {}).items() if G.GATHERING.get(v) in mine}
    # and whatever you looted from a node or a catch (stone and gems from veins, say)
    try:
        gathered |= {int(r[0]) for r in con.execute("SELECT DISTINCT item_id FROM addon_loot WHERE kind IN ('node','fish','skin') AND item_id > 0")}
    except Exception:  # noqa: BLE001
        pass
    # bought on the AH before Ledgerwright logged purchases (TSM's record): resale too, unless it's a mat you craft with
    reagents = set()
    if addons:
        reagents = {i for sp, r in R.items() if sp in known for i, _q in r["reagents"]}
    bought = {}
    b = tx["tsm_buys"]
    if not b.empty:
        for iid, t in b[(b["source"] == "Auction") & b["item_id"].notna()].groupby("item_id")["time"].min().items():
            if int(iid) not in reagents:
                bought[int(iid)] = int(t)
    craft_cost = {}
    if addons and crafted:
        try:
            m = A.crafting_margins(con, addons)
            mm = m[m["item_id"].isin(crafted)].dropna(subset=["cost"])
            craft_cost = {int(k): float(v) for k, v in (mm["cost"] / mm["output_qty"]).groupby(mm["item_id"]).min().items()}
        except Exception:  # noqa: BLE001  (no mat prices: the craft's cost stays unknown)
            craft_cost = {}
    costs = _sale_costs(con, crafted, craft_cost)
    seen_cost = set()
    for r in s.itertuples():
        iid, gold = int(r.item_id), float(r.price) * int(r.quantity)
        if r.source == "Vendor":
            key = "vendor"
        elif r.source != "Auction":
            continue
        elif iid in resold and resold[iid] <= r.time:
            key = "ah_resale"
        elif iid in crafted:
            key = "ah_crafted"
        elif iid in bought and bought[iid] <= r.time:
            key = "ah_resale"
        elif iid in gathered:
            key = "ah_gathered"
        else:
            key = "ah_other"
        o = out.setdefault(key, {"gold": 0.0, "n": 0})
        o["gold"] += gold
        o["n"] += int(r.quantity)
        if key in COSTED:
            k = (int(r.time), iid)
            cost = costs.get(k, 0.0) if k not in seen_cost else 0.0
            seen_cost.add(k)
            o["takings"] = o.get("takings", 0.0) + gold
            o["cost"] = o.get("cost", 0.0) + cost
            o["gold"] -= cost
    return out


def _gold_change(con, since: int, keep=None) -> dict:
    gh = A.gold_history(con)
    if keep is not None and not gh.empty:
        gh = gh[gh["character"].map(keep)]
    if gh.empty:
        return {}
    out = {}
    for char, g in gh.sort_values("ts").groupby("character"):
        before = g[g["ts"] < since]
        start = int(before["copper"].iloc[-1]) if not before.empty else int(g["copper"].iloc[0])
        end = int(g["copper"].iloc[-1])
        if end != start:
            out[char] = end - start
    return out


def week(con, addons: str | None, chars: dict, dep_rate: float, dep_min: int = 0, days: int = DAYS,
         now: int | None = None, keep=None) -> dict:
    """keep: only this ruleset's characters (wowgold.rulesets.keeper; 2026-11-27, the week's gold was every ruleset's)"""
    now = now or int(time.time())
    since = now - days * 86400
    sources = []
    cache = {}
    field = _field(con, addons, since, keep, cache)
    modes = []
    for mode, o in sorted(field.items(), key=lambda kv: -kv[1]["gold"]):
        gph = o["gold"] / o["hours"] if o["hours"] > 0 else None
        modes.append({"mode": mode, "hours": round(o["hours"], 1), "gold": int(o["gold"]), "gph": int(gph) if gph else None,
                      "xph": int(o["xp"] / o["hours"]) if o["hours"] > 0 else None})
        sources.append({"key": mode, "label": LABELS.get(mode, mode), "gold": int(o["gold"]), "hours": round(o["hours"], 1),
                        "gph": int(gph) if gph else None})
    for key, o in _sales(con, addons, chars, since, keep).items():
        sources.append({"key": key, "label": LABELS.get(key, key), "gold": int(o["gold"]), "n": o["n"],
                        **({"loot": True} if key in LOOT_SALES else {}),
                        **({"takings": int(o.get("takings", 0)), "cost": int(o.get("cost", 0)), "profit": True} if key in COSTED else {})})
    sources.sort(key=lambda x: (bool(x.get("loot")), -x["gold"]))

    res = O.flip_results(con, addons, dep_rate, dep_min, days=days)
    resale = []
    for src, v in sorted((res.get("by") or {}).items()):
        n = v.get("sold", 0)
        if n >= MIN_RESULTS:
            verdict = "paying" if v.get("profit", 0) > 0 else "losing"
        else:
            verdict = "too few sales to judge"
        resale.append({"source": src, "bought": v.get("bought", 0), "sold": n, "profit": v.get("profit", 0), "verdict": verdict})

    change = _gold_change(con, since, keep)
    notes = []
    timed = [s for s in sources if s.get("gph") and s.get("hours", 0) >= ACT.MIN_HOURS]
    if timed:
        best = max(timed, key=lambda s: s["gph"])
        notes.append(f"Best gold per hour out in the world: {best['label']} at {A.money(best['gph'])}/h over {best['hours']} h.")
    earned = [s for s in sources if not s.get("loot")]
    if earned:
        top = max(earned, key=lambda s: s["gold"])
        notes.append(f"Most gold in all: {top['label']} ({A.money(top['gold'])}).")
    sold_loot = sum(s["gold"] for s in sources if s.get("loot"))
    if sold_loot:
        notes.append(f"Selling loot brought in {A.money(sold_loot)} (AH and vendor, on whichever character sold it): "
                     "already counted, at what it sells for, in the time it was looted.")
    judged = [r for r in resale if r["verdict"] != "too few sales to judge"]
    if resale and not judged:
        notes.append("Resale (flips, hold flips, snipes): not enough sales yet to say which pays. Give it another week.")
    for r in judged:
        notes.append(f"{r['source'].capitalize()}: {r['sold']} sold, {'+' if r['profit'] >= 0 else '-'}{A.money(abs(r['profit']))}: {r['verdict']}.")
    try:
        spot_list = spots(con, addons, now - SPOT_DAYS * 86400, keep, cache)
    except Exception:   # (the week's review doesn't fail for its spots)
        spot_list = []
    return {"days": days, "since": since, "change": sum(change.values()), "chars": change, "sources": sources,
            "modes": modes, "resale": resale, "notes": notes, "spots": spot_list, "spotDays": SPOT_DAYS}
