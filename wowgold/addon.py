"""Goldfang addon (Ledgerwright until 2026-11-15): install it and write its data file.

    python -m wowgold.addon install   # copy addon/Goldfang into <_forever_>/Interface/AddOns/Goldfang, then export
    python -m wowgold.addon export    # (re)write AddOns/Goldfang/Data.lua; the game reads it on /reload

The only files this writes outside the project are inside our own AddOns/Goldfang folder.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import functools
import json
import math
import re
import os
import shutil
import sqlite3
import time
from pathlib import Path

import pandas as pd

from . import analytics as A
from . import dataformat as DF
from . import groups as G
from . import skillup
from .luapack import lua_str, packed, packed_records
from .paths import discover, project_root

ADDON = "Goldfang"
GUIDE_ADDON = "Goldfang_Guide"   # the levelling guide, its own addon (2026-11-29, the owner: "go with the two part split")
GUIDE_GENERATED = ("GuideData.lua",)   # its part of the quest database, written by the pipeline as Quests.lua is
OLD_ADDON = "Ledgerwright"   # the addon's name until 2026-11-15; its save file is carried over once (Migrate.lua)
GENERATED = ("Data.lua", "Prices.lua", "Quests.lua", "Status.lua", "Migrate.lua")   # written by the pipeline: install never overwrites them
PLAN_CRAFTS = 10       # candidate crafts per character
MAX_SUGGEST = 10
MIN_PROFIT = 10        # copper per craft; smaller gains just clutter the plan
SPIKE = 1.25         # a reagent dearer than this x its usual value today: the plan says so ("up on the usual")
# profession tools (Mining Pick, Blacksmith Hammer, Skinning Knife, Arclight Spanner, enchanting rods): never "spare stock"
TOOLS = {2901, 5956, 7005, 6219, 6218, 6339, 11130, 11145, 16207, 4471, 10498, 9149, 6256, 6365, 6366, 6367, 12225, 19022, 19970}   # + Flint and Tinder
FLOOR_SHARE = 0.8      # post if the AH price is at least this share of the market price; deeper undercuts usually recover
# A slide no longer lowers the floor (2026-11-15, the advice scorecard): after a 10%+ two-day drop the next day's price
# was up a median 3.7% (49% rose 5%+, vs 31% of all items), so dumping into a dip sells for less, not more.


POST_DEPOSIT_RATE = 0.20   # deposit per post as a share of vendor sell, for 24 h posts (until yours are measured)
                           # Replaced by your logged deposits once >= 3 match.


# Forever's Nov 17 2026 maintenance (US, Tuesday morning Pacific) is reported to cut AH deposits; posts before it
# measure the old rules. 2026-11-17 18:00 UTC.
AH_RULES_CHANGED = int((A.event("ah_rules") or {}).get("ts") or 1794938400)   # wowgold/events.json


def deposit_model(con: sqlite3.Connection, addons: str) -> tuple[float, int, str]:
    """(rate, minimum, source): an auction's deposit = rate x vendor price x quantity, at least `minimum` copper.

    Measured from your posts (analytics.deposit_calibration). The minimum is the smallest deposit seen when several
    posts paid exactly it; the rate is the median over posts that paid more than the minimum. (On 2026-11-13: 20%,
    1s minimum, from 14 posts; the old single-ratio median said 33% because the 1s minimum inflated cheap stacks.)"""
    try:
        c = A.deposit_calibration(con, addons)
        c = c.dropna(subset=["rate"]) if not c.empty else c
        # the AH rules change with patches (2026-11-17: Forever's maintenance is reported to cut deposits): once there
        # are enough posts since the latest change, only those count
        note = ""
        if not c.empty and "time" in c.columns:
            since = c[c["time"] >= AH_RULES_CHANGED]
            if len(since) >= 3:
                c, note = since, " since the Nov 17 AH change"
            elif int(time.time()) >= AH_RULES_CHANGED:
                # too few under the new rules to measure them: the old ones on their own (not a mix of both), flagged
                c = c[c["time"] < AH_RULES_CHANGED]
                note = " before the Nov 17 AH change: post a few things to re-measure"
        if len(c) >= 3:
            low = int(c["deposit"].min())
            minimum = low if int((c["deposit"] == low).sum()) >= 2 else 0
            above = c[c["deposit"] > minimum] if minimum else c
            if len(above) >= 2:
                return (float(above["rate"].median()), minimum,
                        f"measured from {len(c)} of your posts" + (f" (at least {A.money(minimum)} per auction)" if minimum else "")
                        + note)
    except Exception:  # noqa: BLE001  (calibration is optional)
        pass
    return POST_DEPOSIT_RATE, 0, "estimate (20% of vendor price a post)"


def deposit_rate(con: sqlite3.Connection, addons: str) -> tuple[float, str]:
    rate, _, source = deposit_model(con, addons)
    return rate, source


def tsm_post_duration(con: sqlite3.Connection) -> int:
    """Most common Auctioning duration (1, 2 or 3) in your current TSM profile; 2 if it can't be read."""
    try:
        from collections import Counter
        db = _tsm_db(con)
        prof = _tsm_main_profile(db)
        ops = db[f"p@{prof}@userData@operations"]["Auctioning"]
        durations = Counter(int(o["duration"]) for o in ops.values() if isinstance(o, dict) and o.get("duration") in (1, 2, 3))
        return durations.most_common(1)[0][0]
    except Exception:  # noqa: BLE001
        return 2


def _tsm_db(con: sqlite3.Connection):
    """The copied TradeSkillMaster.lua, or None."""
    try:
        from .pipeline import latest_copy
        return A.saved_file(latest_copy(con, "TradeSkillMaster.lua"))["TradeSkillMasterDB"]
    except Exception:  # noqa: BLE001  (TSM is optional)
        return None


def _tsm_main_profile(db: dict) -> str | None:
    """The profile with the most groups among those your characters use (Default only if nothing else is)."""
    used = set((db.get("_currentProfile") or {}).values())
    return max(used, key=lambda p: (len(db.get(f"p@{p}@userData@groups") or {}), p != "Default"), default=None)


def _trainers(con, addons: str, chars: dict | None = None) -> dict:
    """Trainer locations for both factions, each with the side it serves ("H", "A", "AH"), from Questie's NPC data
    (wowgold.gamedata): {"Skinning": [{"map", "x", "y", "side"}...], "ClassWarrior": [...]}. Both always (2026-11-22,
    the owner: "it should ship with this info"): a new character of the other faction had none; the game picks its own
    side's (Today.lua's TrainerWhere)."""
    from . import gamedata as G
    return {k: [{"map": r["map"], "x": round(r["x"], 1), "y": round(r["y"], 1), "side": r.get("side")} for r in v]
            for k, v in G.trainers(addons, "B").items()}


def alt_gold(con: sqlite3.Connection) -> dict:
    """Latest known gold per character (alts' gold only changes when you play them, so old readings are fine)."""
    gh = A.gold_history(con)
    if gh.empty:
        return {}
    last = gh.sort_values("ts").groupby("character").tail(1)
    return {r.character: int(r.copper) for r in last.itertuples() if r.copper == r.copper and r.copper is not None and r.copper >= 0}


def post_floor(price, vendor_sell=None, craft_profit=None, falling: bool = False) -> int | None:
    """Lowest unit price worth posting at. Below it, keep the item and check again on your next AH visit.

    - FLOOR_SHARE of the robust market price: a deeper undercut is usually one seller dumping, and it recovers; a
      slide (`falling`) is treated the same since 2026-11-15: dips have bounced more often than not;
    - never under what a vendor pays (grossed up for the 5% AH cut);
    - for things you craft that pay, never under break-even: the mats cost, grossed up for the cut. One that sells for
      less than its mats (most of what levels a profession) has no such floor, as what you bought for more than it now
      sells for hasn't (Market.lua's ns.Underwater): the mats are spent, and Copper Bracers at 48c were held for 6s 45c, 81
      of 426 items like it, their climb counting on the sale (2026-12-23, the advice review)."""
    if price is None or price != price or price <= 0:
        return None
    floor = FLOOR_SHARE * price
    if vendor_sell:
        floor = max(floor, vendor_sell / (1 - A.AH_CUT))
    if craft_profit is not None and craft_profit == craft_profit and craft_profit >= 0:
        # craft_profit = price * 0.95 - unit cost, so break-even = unit cost / 0.95
        floor = max(floor, price - craft_profit / (1 - A.AH_CUT))
    return int(math.ceil(floor))


# ----------------------------------------------------------------------------- Lua serialisation


class LuaRaw(str):
    """Lua source to_lua writes as it is (a packed table: luapack.packed)."""


LUA_KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local", "nil", "not",
                "or", "repeat", "return", "then", "true", "until", "while"}


def lua_name(k) -> bool:
    """a key Lua takes bare (name = ...): ASCII letters, digits and _, not starting with a digit, not a keyword
    (2026-11-29, the security pass: Python's isidentifier() also takes "Zoë" and "end", and either one broke the whole file)"""
    import re
    return isinstance(k, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) is not None and k not in LUA_KEYWORDS


def to_lua(v, indent=0) -> str:
    pad = "\t" * indent
    if isinstance(v, LuaRaw):
        return str(v)
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isinf(v):
            return "nil"   # Lua text "inf" loads as nil and "-inf" fails the whole file (2026-11-15 review)
        if v.is_integer():
            return str(int(v))
        return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) >= 1 else f"{v:.4g}"   # 123456.5 copper stays exact
    if isinstance(v, str):
        return lua_str(v.replace("\r", ""))   # (a \r dropped, as Data.lua always has)
    if isinstance(v, (list, tuple)):
        if not v:
            return "{}"
        return "{ " + ", ".join(to_lua(x, indent + 1) for x in v) + " }"
    if isinstance(v, dict):
        if not v:
            return "{}"
        parts = []
        for k, x in v.items():
            s = to_lua(x, indent + 1)
            if s == "nil":
                continue
            key = f"[{k}]" if isinstance(k, int) else (k if lua_name(k) else f"[{to_lua(str(k))}]")
            parts.append(f"{pad}\t{key} = {s},")
        return "{\n" + "\n".join(parts) + f"\n{pad}}}"
    raise TypeError(type(v))


# ----------------------------------------------------------------------------- data model


def _num(x, nd=None):
    if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x):
        return None
    return round(float(x), nd) if nd is not None else int(round(float(x)))


def _price_of(prices):
    """item id -> its price (copper) from current_prices' frame (indexed by item), None where it has none"""
    col = prices["price"] if prices is not None and "price" in getattr(prices, "columns", ()) else None

    def price(i):
        v = col.get(i) if col is not None else None
        return _num(v) if v is not None else None
    return price


def character_classes(con) -> dict:
    """{"Tarn Ember": "WARRIOR"}: Goldfang's own record of each character, DataStore's for any it hasn't seen (2026-12-22:
    before, a player without that addon had no class training, on Today or in the goal ideas)"""
    try:
        from .pipeline import latest_copy
        from .gamedata import datastore_classes
        out = datastore_classes(latest_copy(con, "DataStore.lua"), latest_copy(con, "DataStore_Characters.lua"))
    except Exception:  # noqa: BLE001  (not installed)
        out = {}
    try:
        out.update({c: k for c, k in con.execute("SELECT character, class FROM addon_characters") if k})
    except Exception:  # noqa: BLE001  (classes only add detail)
        pass
    return out


def class_training_by_level(con, addons: str) -> dict:
    """Per character: class and required/optional spell cost for each level above the current one (wowgold.gamedata:
    cmangos trainer data, with a local guide reader's optional marks where there is one)."""
    from . import gamedata as G
    from .advisor import levels as levels_now
    levels = levels_now(con)
    out = {}
    for char, cls in character_classes(con).items():
        per = {}
        for lvl, row in G.class_training(con, addons).get(cls, {}).items():
            if lvl > (levels.get(char) or 0) and lvl <= 60:
                per[lvl] = {"req": sum(c for _, c, o in row if not o), "opt": sum(c for _, c, o in row if o)}
        if per:
            out[char] = {"cls": cls, "levels": per}
    return out


def _route_out(plan: dict | None):
    rt = (plan or {}).get("route")
    if not rt:
        return None
    return {"hours": _num(rt["hours"], 1),
            "segments": [{"mode": s["mode"], "label": s["label"], "hours": _num(s["hours"], 1), "gold": _num(s["gold"]),
                          "xp": _num(s["xp"]), "source": s["source"], "unlock": s.get("unlock"), "zone": s.get("zone"),
                          "level": s.get("level"), "skill": s.get("skill")} for s in rt["segments"]]}


def _post_hours(con):
    try:
        return A.post_window(A.sales_hours(con) or A.FEED_HOURS)
    except Exception:  # noqa: BLE001  (only adds)
        return None


def _compare(con, keep=None) -> dict:
    """plan.compare: {character: {gph, earned, hours, band, pct, players}} from your week (share.week_stats) and the
    published spread (share.CURRENT's compare); {} without either"""
    try:
        from . import share as S
        pub = S.CURRENT.get("compare")
        if not pub:
            return {}
        stats = {c: v for c, v in S.week_stats(con).items() if keep is None or keep(c)}
        return S.compare_plan(stats, pub)
    except Exception:  # noqa: BLE001  (only adds)
        return {}


def _copied(con) -> dict:
    """how far this PC's database has your saved logs (2026-12-10, the owner: "do all" of the memory cuts): each
    character's newest minute, loot window and gathering row ({name: {m, l, g}}), when the last session read ended (e:
    everything before it was in that save, ns.ReadUntil), and the newest scans' times. The addon
    lets go of what's here once it's older than a week (Core.lua: COPIED_KEEP): it kept two weeks of each in case the
    companion hadn't read them yet, ~1.4 MB on the owner's account"""
    out: dict = {}
    # (and since 2026-12-11 sessions, quest turn-ins and deposits, kept 60 days: ~650 KB on the owner's account. Not the
    # AH outcomes: two trophies count sales over two months; nor purchases: resale is told for 14 days)
    for table, key, col in (("addon_minutes", "m", "t"), ("addon_loot", "l", "t"), ("addon_gathered", "g", "t"),
                            ("addon_sessions", "s", "start"), ("addon_sessions", "e", "stop"), ("addon_quests", "q", "t"), ("addon_deposits", "d", "t")):
        try:
            for c, t in con.execute(f"SELECT character, MAX({col}) FROM {table} GROUP BY character"):
                if c and t:
                    out.setdefault(str(c), {})[key] = int(t)
        except Exception:  # noqa: BLE001  (an older database without the table: nothing copied of it)
            pass
    try:
        scans = [int(r[0]) for r in con.execute("SELECT DISTINCT t FROM addon_scans ORDER BY t DESC LIMIT 12")]
    except Exception:  # noqa: BLE001
        scans = []
    return {"chars": out, "scans": scans}


def _ranked(keep=None) -> dict:
    """plan.ranked: {character: the server's standing (season, placement, tier, div, lp, fp, label, last)}, as the
    companion's last leaderboard post was answered; {} before one"""
    try:
        from . import share as S
        got = S.state().get("ranked") or {}
        return {c: v for c, v in got.items() if isinstance(v, dict) and (keep is None or keep(c))}
    except Exception:  # noqa: BLE001  (only adds)
        return {}


def _rates_out(plan: dict | None):
    r = (plan or {}).get("rates") or {}
    order = ["questing", "dungeon", "grinding", "fishing", "gathering", "gathering+", "gathering++"]
    out = []
    for k in sorted(r, key=lambda k: order.index(k) if k in order else 9):
        row = {"mode": k, "label": r[k]["label"], "gph": _num(r[k].get("gph")), "xph": _num(r[k].get("xph")),
               "source": r[k]["source"]}
        if r[k].get("instances"):   # dungeons: your runs per instance
            row["instances"] = [{"zone": i["zone"], "hours": _num(i["hours"], 1), "runs": i["runs"], "gph": _num(i["gph"]),
                                 "xph": _num(i["xph"])} for i in r[k]["instances"]]
        out.append(row)
    return out


GATHERING_PROFS = ("Mining", "Skinning", "Herbalism", "Fishing")
# (Cooking and First Aid are planned too since 2026-12-07, the owner: "there's actually nothing in there for cooking";
# Fishing's advice, where to fish at your skill, is the game's own: Professions.lua. It has no recipes to plan)


def known_from_game(sv) -> dict:
    """{character: set(spell)}: the recipes Goldfang saw you know (GoldfangDB.known["Name - Realm"]: the profession
    window's scan, and the game's IsPlayerSpell for the recipes a plan makes mats with, ProfCoach.lua); {} without"""
    if not sv:
        return {}
    try:
        db = A.saved_file(sv).get("GoldfangDB") or {}
    except Exception:  # noqa: BLE001  (a save file mid-write)
        return {}
    out = {}
    for key, spells in (db.get("known") or {}).items() if isinstance(db.get("known"), dict) else []:
        if not isinstance(spells, dict):
            continue
        name = str(key).split(" - ")[0]
        out.setdefault(name, set()).update(int(s) for s, v in spells.items() if v is True and str(s).isdigit())
    return out


def known_characters(con, addons: str) -> dict:
    """groups.characters with the recipes the game says each knows: without them a player with only Goldfang had no
    crafts, and was told to learn recipes they know (2026-12-22, the product review)"""
    left = A.gone(con)
    chars = {c: per for c, per in G.characters(con).items() if c not in left}
    try:
        return with_known(chars, known_from_game(_save_file(con)), A._skillup(addons)[1])
    except Exception:  # noqa: BLE001  (the game's record only adds)
        return chars


def with_known(chars: dict, known: dict, R: dict) -> dict:
    """chars with the recipes the game says each character knows (known_from_game) added to the profession each
    belongs to (R: skillup.recipes)"""
    if not known:
        return chars
    from . import skillup
    lines = {v: k for k, v in skillup.SKILL_LINES.items()}
    out = {}
    for c, per in chars.items():
        extra = known.get(c) or set()
        out[c] = {}
        for prof, info in per.items():
            mine = {s for s in extra if (R.get(s) or {}).get("skill_line") == lines.get(prof)}
            out[c][prof] = {**info, "spells": set(info.get("spells") or ()) | mine} if mine else info
    return out


def profession_plans(con, addons: str, chars: dict, inv=None, known: dict | None = None) -> dict:
    """{char: {prof: profplan.plan(...)}} for every crafting profession, Cooking and First Aid: the cost to level it
    realistically and what it earns once there. The character's level gates the trainer ranks. inv: what each character
    holds (analytics.inventory_value, this ruleset's characters): the plan uses your own stock and your alts' (by mail)
    before buying. known: known_from_game, the recipes the game says each character knows."""
    from . import gamedata as GD
    from . import profplan
    from .alts import mailable
    out = {}
    stock_of, held = {}, {}
    try:
        if inv is not None and not inv.empty:
            rows = inv[inv["location"].isin(["bags", "bank", "mail"])]
            for (c, iid), q in rows.groupby(["character", "item_id"])["quantity"].sum().items():
                stock_of.setdefault(c, {})[int(iid)] = int(q)
                held.setdefault(int(iid), {})[c] = int(q)
    except Exception:  # noqa: BLE001  (the stock only adds)
        stock_of, held = {}, {}
    if known:
        try:
            chars = with_known(chars, known, A._skillup(addons)[1])
        except Exception:  # noqa: BLE001  (the game's record only adds)
            pass
    drops = None
    from .advisor import levels as levels_now
    lv_now = levels_now(con)

    @functools.cache
    def side(c):
        try:
            return GD.character_faction(con, c)
        except Exception:  # noqa: BLE001
            return None

    for char, per in chars.items():
        for prof in per:
            if prof in GATHERING_PROFS:
                continue
            try:
                level = lv_now.get(char)
                fac = side(char)
                # (your alts' stock comes by mail: never from the other side's)
                alts = {i: {c: q for c, q in v.items() if c != char and mailable(side(c), fac)} for i, v in held.items()}
                kw = {}
                if prof == "Cooking":   # (the meats mobs drop: keep them as you go)
                    if drops is None:
                        T, R = A._skillup(addons)
                        looted = {int(k) for k in (T.get("LootedFrom") or {})}
                        cook = {i for r in R.values() if r.get("profession") == "Cooking" for i, _q in r["reagents"]}
                        drops = profplan.drop_sources(addons, sorted(cook & looted), con)
                    kw = {"drops": drops}
                prev = last_plan_spells(con, char, prof)
                pl = profplan.plan(con, addons, chars, char, prof, level=level, stock=stock_of.get(char) or {},
                                   alts=alts, faction=fac, prev=prev, **kw)
                if pl:
                    save_plan_spells(con, char, prof, pl)
            except Exception:  # noqa: BLE001  (a plan only adds detail)
                pl = None
            if pl and (pl["to"] > pl["from"] or pl["earn"] or pl.get("carry")):
                out.setdefault(char, {})[prof] = pl
    return out


PLAN_LAST = """CREATE TABLE IF NOT EXISTS prof_plan_last (char TEXT NOT NULL, prof TEXT NOT NULL, spells TEXT NOT NULL,
                                                       t REAL NOT NULL, PRIMARY KEY (char, prof))"""
PLAN_LAST_DAYS = 7   # (a plan older than this: prices have moved on, it's planned afresh)


def last_plan_spells(con, char: str, prof: str) -> set:
    """the spells the last plan for this character's profession chose (profplan's prev: they stay unless another is
    clearly cheaper. 2026-12-14, the owner: "these instructions are changing all the time, set a plan so I can follow
    it"); empty when there's none, or it's over PLAN_LAST_DAYS old"""
    import time
    try:
        con.execute(PLAN_LAST)
        r = con.execute("SELECT spells, t FROM prof_plan_last WHERE char=? AND prof=?", (char, prof)).fetchone()
        if not r or time.time() - float(r[1]) > PLAN_LAST_DAYS * 86400:
            return set()
        return {int(x) for x in str(r[0]).split(",") if x.strip().isdigit()}
    except Exception:  # noqa: BLE001  (a read-only copy, or none: no stickiness)
        return set()


def save_plan_spells(con, char: str, prof: str, pl: dict) -> None:
    import time
    spells = sorted({int(st["spell"]) for m in pl.get("milestones") or [] for st in m.get("steps") or [] if st.get("spell")})
    try:
        con.execute(PLAN_LAST)
        con.execute("INSERT OR REPLACE INTO prof_plan_last VALUES (?,?,?,?)", (char, prof, ",".join(map(str, spells)), time.time()))
        con.commit()
    except Exception:  # noqa: BLE001
        pass


def build_advice(con, addons: str, chars: dict, goal: dict | None, goals: dict | None = None, keep=None,
                 reserved: dict | None = None) -> dict:
    """Per character: goal progress and ranked ways to make gold (wowgold.advisor). goals: {ruleset: goal}, each
    character planned for its own ruleset's (2026-11-27, the owner: "yes, separate goal per ruleset"); a ruleset not in
    it has `goal`."""
    from . import advisor as V
    from . import rulesets as RS
    goal = goal or V.GOAL_DEFAULT
    known = RS.by_character(con)
    classes = character_classes(con)
    out, mounts = {}, mounts_bought(con)
    base_goal = goal
    left = A.gone(con)
    for (char,) in con.execute("SELECT DISTINCT character FROM character_xp").fetchall():   # (read whole: a plan may import tables)
        # (another ruleset's character: its own plan has it; one forgotten in game: none)
        if char in left or (keep is not None and not keep(char)):
            continue
        goal = (goals or {}).get(RS.of(con, char, known)) or base_goal
        try:
            a = V.advise(con, addons, chars, char, goal, classes=classes,
                         reserved=(reserved or {}).get(RS.of(con, char, known)))
        except Exception as e:  # advice must never break the data file
            out[char] = {"error": f"{type(e).__name__}: {e}"}
            continue
        g = a["goal"]
        out[char] = {
            "goal": {"name": g["name"], "owner": g.get("owner"), "target": _num(g.get("target_total", g["target"])),
                     "mount": _num(g["target"]), "training": _num(g.get("training")), "trainingOptional": _num(g.get("training_optional")),
                     "cls": g.get("cls"), "classQuest": g.get("class_quest"), "classQuestUnpriced": g.get("class_quest_unpriced") or None, "total": _num(g["total"]), "gold": _num(g["gold"]),
                     "rate": _num(g.get("rate")), "rateHours": _num(g.get("rate_hours"), 1), "projected": _num(g.get("projected")),
                     "short": _num(g.get("short")), "topupHours": _num(g.get("topup_hours"), 1), "farmGph": _num(g.get("farm_gph")),
                     "route": _route_out(g.get("plan")), "rates": _rates_out(g.get("plan")),
                     "routeError": (g.get("plan") or {}).get("error"),
                     "liquid": _num(g["liquid_goods"]), "kept": _num(g.get("kept_goods")) or None,
                     "pct": _num(g["pct"], 3), "level": g.get("level"),
                     "bought": goal_bought(dict(goal, class_quest=g.get("class_quest")), g.get("owner"), mounts) or None,
                     "goalLevel": goal["level"], "hours": _num(g.get("hours_to_level"), 1),
                     "xph": _num(g.get("xp_per_hour")), "xpSource": g.get("xp_source"), "needGph": _num(g.get("need_gph"))},
            "options": [{"key": o["key"], "title": o["title"], "gold": _num(o["gold"]), "hours": _num(o["hours"], 2),
                         "gph": _num(o["gph"]), "capital": _num(o["capital"]), "confidence": o["confidence"],
                         "verdict": o["verdict"], "why": o["why"], "steps": o["steps"]} for o in a["options"]],
            **({"failed": a["failed"]} if a.get("failed") else {}),
        }
    return out


NEWLY_MIN_MARGIN = 0.05     # a "newly profitable" flag needs at least 5% over its cost today
NEWLY_MIN_PROFIT = 10       # and 10c a craft


def newly_profitable_flags(cm, newly: set) -> list[str]:
    """Crafts you (or an alt) can make that turned profitable. `newly` is from the daily history; the profit shown is
    today's: both must agree, and a few copper isn't news (2026-11-15 dry run: "+-2s 24c each", "+0c each")."""
    ok = (cm["profit"].fillna(0) >= NEWLY_MIN_PROFIT) & (cm["margin"].fillna(0) >= NEWLY_MIN_MARGIN)
    rows = cm[cm["spell"].isin(newly) & ok & (cm["mine"] | (cm["learnable_by"] != ""))]
    # (an item's profit, not a craft's: one that makes 2 at +20s a craft is 10s each; 2026-12-22, the product review)
    each = [(r.name, r.profit / (getattr(r, "output_qty", 1) or 1)) for r in rows.itertuples()]
    return [f"|cff40c040Newly profitable:|r {name} (+{A.money(p)} each)" for name, p in each if p >= 1]


LEARN_MINS = 20   # a trip for a recipe, and learning it (Today.lua's: the Gold page's "Learn ..." step goes by the same)


def worth_learning(cm, fees: dict, levels: dict):
    """The crafts one of yours can learn whose first week pays for the recipe and the trip (Today.lua's rule for its "Learn"
    step), the best week first. (2026-12-23, the advice review: "worth learning: Greenhouse, +22s 74c, recipe 16g 80s", of
    which two a day sell: a month to get the recipe's price back)"""
    from . import profplan as P
    from .alts import minute_worth
    c = cm[(cm["learnable_by"] != "") & (cm["profit"] > 0) & ~cm["thin_market"]].copy()
    if c.empty:
        return c
    out = pd.to_numeric(c["output_qty"], errors="coerce").fillna(1).clip(lower=1)
    crafts = (pd.to_numeric(c["region_sold_per_day"], errors="coerce").fillna(0) * P.ABSORB_SHARE * 7 / out).clip(upper=P.WEEK_MAKE)
    fee = pd.to_numeric(c["recipe_item_price"], errors="coerce").fillna(
        c["spell"].map(lambda s: (fees.get(s) or fees.get(str(s)) or [0])[0] if isinstance(fees, dict) else 0)).fillna(0)
    trip = c["learnable_by"].map(lambda w: LEARN_MINS * min((minute_worth(levels.get(x.strip())) for x in str(w).split(",")), default=0))
    c["first_week"] = c["profit"] * crafts - fee
    return c[c["first_week"] >= trip].sort_values("first_week", ascending=False)


MAKE_LOOK = 1.5   # a mat this much dearer to make than to buy is still weighed in game: prices there can turn it round


def makes_worth(recipes: dict, price: dict, vbuy: dict, profs=("Mining",)) -> dict[int, dict]:
    """{mat: {spell, out, mats: [{item, qty}]}} for the mats that cost more to buy than what you'd make them from would
    bring in, after the auction house cut: the plan makes those from what's in your bags instead of selling it and buying
    them (2026-12-22, the product review: "Post Copper Ore x40" beside "Buy Copper Bar x22", 14% lost a bar; bolts and
    grinding stones too). Silver's and gold's ore was worth more than the bar, so those are bought. profs: your
    characters'. Not what has a cooldown (a transmute).
    What goes into it carries its price, so the game can weigh buying that and making the mat against buying the mat, at
    the prices you check there (2026-12-22, the owner: "why is this saying to buy coarse grinding stone, when it's cheaper
    to make it and I have the skill to?"). So one up to MAKE_LOOK dearer to make is here too, as "keep": what you hold of
    its mats sells for more than the bar, never used up for it unasked"""
    from .profplan import COOLDOWN_MAX
    out: dict[int, tuple[float, dict]] = {}
    for spell, r in recipes.items():
        if r.get("profession") not in profs or not r["output"] or (r.get("cooldown") or 0) > COOLDOWN_MAX:
            continue
        bar, n = r["output"][0], max(1, int(r["output"][1] or 1))
        if bar in vbuy or not (price.get(bar) or 0) > 0 or any(i not in vbuy and not (price.get(i) or 0) > 0 for i, _ in r["reagents"]):
            continue
        cost = sum(vbuy[i] * q if i in vbuy else price[i] * q * (1 - A.AH_CUT) for i, q in r["reagents"]) / n
        saves = price[bar] - cost
        if cost <= price[bar] * MAKE_LOOK and (bar not in out or saves > out[bar][0]):
            out[bar] = (saves, {"spell": int(spell), "out": n, **({"keep": True} if saves < 1 else {}),
                                "mats": [{"item": int(i), "qty": int(q), "price": _num(vbuy[i] if i in vbuy else price[i]),
                                          **({"vendor": True} if i in vbuy else {})} for i, q in r["reagents"]]})
    got = {bar: x for bar, (_, x) in out.items()}
    for x in got.values():   # (a bar made of bars: those from their own ore too, Bronze from Copper and Tin Ore)
        for m in x["mats"]:
            if m["item"] in got and m["item"] not in (z["item"] for z in got[m["item"]]["mats"]):
                m["own"] = {**got[m["item"]], "mats": [dict(z) for z in got[m["item"]]["mats"]]}
    return got


def without_ammo(con, inv):
    """the inventory less each hunter's arrows and bullets: used, never spare (2026-12-23, the advice review: "Risen:
    Feathered Arrow, post the 159 now")"""
    if inv is None or inv.empty:
        return inv
    hunters = {c for c, k in character_classes(con).items() if str(k).upper() == "HUNTER"}
    ammo = {int(r[0]) for r in con.execute("SELECT item_id FROM items WHERE item_class='Projectile'")}
    return inv[~(inv["character"].isin(hunters) & inv["item_id"].isin(ammo))]


def skin_reach(rank: int) -> float:
    """the highest mob a Skinning rank can skin (gathersim.skin_need the other way round)"""
    return rank / 5 if rank >= 100 else rank / 10 + 10


LEATHER = {2934, 2318, 2319, 4234, 4304, 8170}   # Ruined Scraps, Light, Medium, Heavy, Thick, Rugged: nearly every skin's
SKIN_LEVELS = 14   # a skin's from mobs about this many levels up from its own (Heavy Leather, 30: mobs to 44)


def skins_for(rank: int, level: int, ids, item_level: dict, names: dict, price: dict, spd: dict) -> tuple:
    """(what the beasts you fight at `level` give a skinner of `rank`, best first; what the next levels of skill add,
    {item: skill}). By what a skin brings: leather's nearly every skin's, a hide one in twenty, a scale (or a
    bear's own leather) one in five.
    2026-12-23, the advice review: a skinner of 285, level 52, told "skin what you kill (Heavy Hide, Medium Hide)": the
    two bands of the rule were the wrong way round, and a hide's price counted as if every skin gave one"""
    from .gathersim import skin_need
    reach = skin_reach(rank)
    top = min(reach, (level or 60) + 1)
    share = lambda i: 1 if i in LEATHER else 0.05 if (names.get(i) or "").endswith("Hide") else 0.2
    score = lambda i: (-(price.get(i) or 0) * share(i) * min(spd.get(i) or 0, 200), i)
    now = sorted((i for i in ids if top - SKIN_LEVELS <= item_level[i] <= top), key=score)
    nxt = {i: skin_need(item_level[i]) for i in ids if reach < item_level[i] <= min(reach + 10, 60)}
    return now, nxt


MOVE_MIN = 1000   # copper of an item you hold from which its price moving is worth a line (10s)


def on_the_move(inv, price: dict, uses: dict | None = None) -> dict:
    """{item: (how many could be posted, the characters with it)} of what you hold and the climbs don't use, worth MOVE_MIN
    or more. (2026-12-23, the advice review: "Risen: Herb Baked Egg +625%, post now" for a few copper, and Linen Cloth to
    post that a climb was made of; "you hold some" didn't say who)"""
    if inv is None or inv.empty:
        return {}
    have = inv[inv["location"].isin(["bags", "bank", "mail"])].groupby(["item_id", "character"])["quantity"].sum()
    by: dict[int, dict] = {}
    for (i, c), q in have.items():
        by.setdefault(int(i), {})[str(c)] = int(q)
    out = {}
    for i, who in by.items():
        n = int(sum(who.values()) - (uses or {}).get(i, 0))
        p = price.get(i)
        if n > 0 and p and p == p and n * p >= MOVE_MIN:
            out[i] = (n, sorted(who, key=lambda c: -who[c]))
    return out


def risen_flags(con, inv, price: dict, uses: dict, risen, names: dict, alt_plans: dict) -> list[str]:
    """"Risen: ... post the 8 now" for what you hold of the items that jumped, worth most first: less what the climbs use and
    what one character's to mail another"""
    if risen is None or not len(risen):
        return []
    uses = dict(uses)
    for a in (alt_plans or {}).values():
        for t in (a.get("todo") or []) if isinstance(a, dict) else []:
            if t.get("kind") == "mail" and t.get("item"):
                uses[t["item"]] = max(uses.get(t["item"], 0), t.get("qty") or 0)
    spare, out = on_the_move(without_ammo(con, inv), price, uses), []
    for iid in sorted((i for i in risen if i in spare), key=lambda i: -spare[i][0] * price[i])[:10]:
        n, who = spare[iid]
        out.append(f"|cff40c040Risen:|r {names.get(iid, 'item ' + str(iid))} {risen[iid]:+.0%} in 2 days: post the {n} now "
                   f"({', '.join(who[:2])}{' and others' if len(who) > 2 else ''} "
                   f"{'has' if len(who) == 1 else 'have'} them), rises like this have mostly fallen back")
    return out


def smelt_flags(cm, recipes: dict, price: dict, vbuy: dict, names: dict) -> list[str]:
    """"Don't smelt" for the bars that bring in less than what goes into them would, both sold and both after the auction
    house cut (2026-12-22, the product review: the cut came off the bar alone, so a bar worth more read as a loss)"""
    out = []
    for r in cm[cm["mine"] & (cm["profession"] == "Mining") & cm["name"].fillna("").str.endswith(" Bar")].itertuples():
        reag = recipes[r.spell]["reagents"]
        sold = [(i, q) for i, q in reag if i not in vbuy]
        if not sold or r.revenue_net != r.revenue_net or r.revenue_net is None or any(not (price.get(i) or 0) > 0 for i, _ in sold):
            continue
        raw = sum(price[i] * q for i, q in sold) * (1 - A.AH_CUT)
        less = (raw - (r.revenue_net - sum(vbuy[i] * q for i, q in reag if i in vbuy))) / max(1, r.output_qty or 1)
        if less < 1:
            continue
        what = names.get(sold[0][0], "the ore") if len(sold) == 1 else "what goes into it"
        out.append(f"|cffe06060Don't smelt:|r {r.name}: {what} sells for {A.money(less)} more a bar. To sell, post that; smelt only what a craft of yours uses.")
    return out


def build_data(con: sqlite3.Connection, addons: str, chars: dict, share: float = 0.05, goal: dict | None = None,
               goals: dict | None = None, ruleset: str | None = None) -> dict:
    """goal: the Normal ruleset's (and any ruleset's without its own); goals: {ruleset: goal} (current_goals).
    ruleset: build it for that ruleset's characters only (export builds one per ruleset; 2026-11-27, the owner on the
    PvP priest saw the Normal characters as "Other characters" with crafts to make, in what they hold, who can make a
    craft and the Stats totals). None: every character, as before."""
    from . import rulesets as RS
    known_rulesets = RS.by_character(con)
    keep = RS.keeper(con, ruleset, known_rulesets) if ruleset else None
    if keep is not None:
        chars = {c: v for c, v in chars.items() if keep(c)}
    T, recipes = A._skillup(addons)
    prices = A.current_prices(con).set_index("item_id")
    names = prices["name"].dropna().to_dict()
    cm = A.crafting_margins(con, addons, chars)
    tr = A.trends(con)
    inv = A.inventory_value(con)
    if keep is not None and not inv.empty:
        inv = inv[inv["character"].map(keep)]
    held = set(inv.loc[inv["location"] != "auction sold", "item_id"]) if not inv.empty else set()
    hist = A.crafting_margin_history(con, addons)
    newly = A.newly_profitable(hist)

    my_profs = {p for per in chars.values() for p in per}
    gathered = sorted(int(k) for k, v in (T.get("GatheredBy") or {}).items() if G.GATHERING.get(v) in my_profs)
    gathered_items_by_prof = {}
    for k, v in (T.get("GatheredBy") or {}).items():
        if G.GATHERING.get(v):
            gathered_items_by_prof.setdefault(G.GATHERING[v], []).append(int(k))

    # ---- plan: crafts worth making now
    # The addon budgets these in game against the logged-in character's gold and bags, so here we only
    # supply candidates (top PLAN_CRAFTS per character), reagent prices and what alts hold.
    crafts, mats = [], {}
    if not cm.empty:
        oversupplied = prices["oversupplied"].to_dict()
        # (what it makes at its usual price, or today's if that's lower: analytics.crafting_margins. 2026-12-29)
        cm = cm.assign(profit=cm["profit_usual"])
        ok = cm[cm["mine"] & (cm["profit"] >= MIN_PROFIT) & ~cm["thin_market"]
                & ~cm["item_id"].map(lambda i: bool(oversupplied.get(i, False)))].copy()
        ok["score"] = ok["profit"] * ok["region_sold_per_day"].fillna(0).clip(upper=50)
        vbuy, _ = A.vendor_prices(addons)
        from .goldmethods import capped_prices
        # (a reagent at what buying it costs today, so the Buy tab's max is over it: analytics._current_prices
        # buy_price; and its usual value beside it, for "up on the usual")
        price = capped_prices(prices["buy_price"].to_dict())
        usual = capped_prices(prices["price"].to_dict())
        ok = ok.sort_values("score", ascending=False)
        chosen = set()
        for char in sorted({c.strip() for who in ok["learned_by"] for c in who.split(",") if c.strip()}):
            chosen |= set(ok[ok["learned_by"].str.contains(char, regex=False)].head(PLAN_CRAFTS)["spell"])
        # where else a reagent can come from: one of your gathering professions, or a recipe you know
        gathered_by = {int(k): G.GATHERING.get(v) for k, v in (T.get("GatheredBy") or {}).items()}
        prof_chars = {}
        for char, per in chars.items():
            for prof in per:
                prof_chars.setdefault(prof, []).append(char)
        made_by = {}
        for spell_id, rr in recipes.items():
            if rr["output"]:
                for char, per in chars.items():
                    info = per.get(rr["profession"] or "")
                    if info and spell_id in info["spells"]:
                        made_by.setdefault(rr["output"][0], []).append((char, rr["profession"]))
        from .alts import mailable, sides
        side = sides(con, chars)
        makes_own = makes_worth(recipes, price, vbuy, my_profs)
        for r in ok[ok["spell"].isin(chosen)].itertuples():
            # (in crafts: one of Blasting Powder or arrows makes many at a time; it asked for that many crafts)
            makes = max(1, int(recipes[r.spell]["output"][1] or 1))
            suggest = int(min(MAX_SUGGEST, max(1, math.ceil(round((r.region_sold_per_day or 0) * share) / makes))))
            reag = []
            # (what another character gathers or makes for this craft comes by mail: never from the other side's,
            # 2026-12-22, the product review)
            learners = [c.strip() for c in r.learned_by.split(",") if c.strip()]

            def mails(c):
                return any(mailable(side.get(c), side.get(w)) for w in learners)

            for i, q in recipes[r.spell]["reagents"]:
                p = vbuy.get(i) if i in vbuy else price.get(i)
                entry = {"item": i, "qty": q, "vendor": i in vbuy, "price": _num(p)}
                u = usual.get(i)
                if i not in vbuy and p and u and u == u and p > SPIKE * u:
                    entry["usual"] = _num(u)
                prof = gathered_by.get(i)
                gatherers = sorted(c for c in prof_chars.get(prof, []) if mails(c))
                if gatherers:
                    entry["gather"] = f"{prof} ({', '.join(gatherers)})"
                    if prof == "Mining":
                        from .gathering_ref import MINING_NODES
                        from .gathering_ref import node_skills
                        need = node_skills(T)
                        nodes = [(n, (need.get(n) or (None, None))[1]) for n, ids in MINING_NODES.items() if i in ids]
                        nodes = [x for x in nodes if x[1] is not None]
                        if nodes:
                            n, sk = min(nodes, key=lambda x: x[1])
                            entry["node"], entry["nodeSkill"] = n, sk
                if i in makes_own:
                    entry["own"] = makes_own[i]
                    for m in makes_own[i]["mats"]:   # (named in game, and what your alts hold of them)
                        mats[m["item"]] = True
                        mats.update({z["item"]: True for z in (m.get("own") or {}).get("mats", [])})
                maker = next((m for m in made_by.get(i, []) if mails(m[0])), None)
                if maker:
                    entry["make"] = f"{maker[0]} ({maker[1]})"
                reag.append(entry)
                mats[i] = True
            crafts.append({"spell": int(r.spell), "item": int(r.item_id), "name": r.name or f"item {r.item_id}",
                           "profit": _num(r.profit), "suggest": suggest, "who": r.learned_by, "reagents": reag,
                           **({"out": makes} if makes > 1 else {}),
                           "cost": _num(r.cost)})
    # what each character holds of those reagents (from Syndicator; the addon ignores the logged-in character's
    # row and counts its own bags live)
    alts = {}
    inv_all = inv[inv["location"].isin(["bags", "bank", "mail"])] if not inv.empty else None   # what can be mailed over
    if inv_all is not None:
        for (char, iid), q in inv_all[inv_all["item_id"].isin(list(mats))].groupby(["character", "item_id"])["quantity"].sum().items():
            alts.setdefault(int(iid), {})[char] = int(q)

    # ---- gathering: best use of time per character (see gathering_ref for what is Forever vs Classic data)
    from .gathering_ref import MINING_NODES, MINING_ZONES, herb_skills, node_skills
    node_skill = {k: v[1] for k, v in node_skills(T).items()}
    herb_skill = herb_skills(T)
    spd = prices["DBRegionSoldPerDay"]
    yours = {}
    try:
        for iid, zone, q in con.execute("SELECT item_id, zone, SUM(quantity) FROM addon_gathered WHERE zone IS NOT NULL "
                                        "GROUP BY item_id, zone ORDER BY 3 DESC"):
            yours.setdefault(iid, [])
            if len(yours[iid]) < 3:
                yours[iid].append(zone)
    except sqlite3.OperationalError:
        pass

    item_level = {int(r[0]): r[1] for r in con.execute("SELECT item_id, level FROM items WHERE status=200 AND level IS NOT NULL")}
    # a skinned item's level is the lowest level of the mobs it comes from where Classic's data has it: the item data has
    # level 1 for some (2026-11-23: Brilliant Chromatic Scale and Perfect Deviate Scale suggested to skinning 27)
    skinned = set()   # what Classic's skinning table has: the skill-up data also lists Wool Cloth under skinning (2026-11-23)
    try:
        # (not the Wailing Caverns beasts': "skin what you kill (Perfect Deviate Scale)" in Desolace. 2026-12-23)
        for iid, lv in con.execute("SELECT item, level FROM classic_skin WHERE item NOT IN (6470, 6471)"):
            skinned.add(int(iid))
            if (item_level.get(int(iid)) or 0) <= 1 or lv > item_level[int(iid)]:
                item_level[int(iid)] = lv
    except sqlite3.OperationalError:
        pass

    # (fishing: a loose zone proxy. Skinning's rule is skins_for; herbs and ore have nodes, and a node's skill is
    # gathering_ref.node_skills')
    def fish_reach(rank):
        return rank / 5 + 5

    def fish_skill(level):
        return int(max(1, (level - 5) * 5))

    def item_row(i):
        return {"item": i, "price": _num(prices["price"].get(i)), "spd": _num(spd.get(i), 0)}

    def node_where(node, skill, char):
        """the zones with most of a node up at once for the character's side ("Tanaris ~22 up"), 2026-12-08 (was
        MINING_ZONES, a Classic list by hand: Silver and Gold "rare spawn among ..."); that list without the game's data"""
        try:
            from .gamedata import character_faction, node_zones
            top = node_zones(con, addons, node, skill, character_faction(con, char), 4)
        except Exception:  # noqa: BLE001  (the list by hand)
            top = []
        return [f"{z} ~{max(1, round(n))} up" for z, _lv, n in top] or MINING_ZONES.get(node, [])

    sold_by_vendors = set(A.vendor_prices(addons)[0])
    try:
        from .advisor import levels as levels_now
        char_levels = levels_now(con)
    except sqlite3.OperationalError:
        char_levels = {}
    gathering = {}
    for char, per in chars.items():
        g = {}
        if "Mining" in per and per["Mining"].get("rank") is not None:
            rank = per["Mining"]["rank"]
            nodes = []
            for node, ids in MINING_NODES.items():
                skill = node_skill.get(node)
                if skill is None or skill > rank + 60:
                    continue
                rows = [item_row(i) for i in ids if prices["price"].get(i) == prices["price"].get(i)]
                mine_zones = sorted({z for i in ids for z in yours.get(i, [])})
                nodes.append({"name": node, "skill": skill, "can": skill <= rank, "items": rows,
                              "zones": node_where(node, skill, char), "yours": mine_zones})
            nodes.sort(key=lambda n: n["skill"])
            g["Mining"] = {"rank": rank, "max": per["Mining"].get("max"), "nodes": nodes}
        for prof in ("Skinning", "Fishing", "Herbalism"):
            if prof in per and per[prof].get("rank") is not None:
                rank = per[prof]["rank"]
                ids = [i for i in gathered_items_by_prof.get(prof, []) if prices["price"].get(i) == prices["price"].get(i)
                       and item_level.get(i) is not None and (prof != "Skinning" or not skinned or i in skinned)
                       and i not in sold_by_vendors]   # (Coal, which the fishing data has too: "fish (Deviate Fish, Coal)")
                if prof == "Herbalism":
                    # (a herb's skill is its node's, from node_skills like every other place: 2026-12-01, the
                    # item-level guess listed Briarthorn, 70, at Herbalism 61)
                    need = {i: herb_skill[i] for i in ids if i in herb_skill}
                    ids = list(need)
                    now = [i for i in ids if need[i] <= rank]
                    nxt = sorted((i for i in ids if rank < need[i] <= rank + 50), key=lambda i: need[i])
                elif prof == "Skinning":
                    skins, need = skins_for(rank, char_levels.get(char) or 0, ids, item_level, names, prices["price"], spd)
                    now, nxt = skins, sorted(need, key=lambda i: need[i])
                else:
                    reach = fish_reach(rank)
                    need = {i: fish_skill(item_level[i]) for i in ids}
                    now = [i for i in ids if item_level[i] <= reach]
                    nxt = sorted((i for i in ids if reach < item_level[i] <= reach + 10), key=lambda i: item_level[i])
                score = lambda i: -(prices["price"].get(i) or 0) * min(spd.get(i) or 0, 200)
                rows = [dict(item_row(i), yours=yours.get(i, []), can=True)
                        for i in (now if prof == "Skinning" else sorted(now, key=score))[:5]]
                rows += [dict(item_row(i), yours=[], can=False, atSkill=need[i]) for i in sorted(nxt, key=score)[:2]]
                g[prof] = {"rank": rank, "max": per[prof].get("max"), "items": rows}
        if g:
            gathering[char] = g

    # ---- flags
    flags = []
    if not cm.empty:
        flags += newly_profitable_flags(cm, newly)
        from . import goldmethods as _GM
        flags += smelt_flags(cm, recipes, _GM.capped_prices(prices["price"].to_dict()), A.vendor_prices(addons)[0], names)
        # training: you're at (or near) your rank cap and qualify for the next rank (Forever TrainerRanks)
        line_of = {v: k for k, v in skillup.SKILL_LINES.items()}
        from .advisor import levels as levels_now
        from .profplan import trainer_ranks
        taught = trainer_ranks(T)
        levels = levels_now(con)
        rank_names = {150: "Journeyman", 225: "Expert", 300: "Artisan"}
        for char, per in chars.items():
            for prof, info in per.items():
                cur, cap = info.get("rank"), info.get("max")
                line = line_of.get(prof)
                if cur is None or cap is None or line is None:
                    continue
                for new_cap, fee, req_skill, req_level in taught.get(line, []):
                    if new_cap <= cap:
                        continue
                    lvl = levels.get(char)
                    if cur >= req_skill and (lvl is None or lvl >= req_level):
                        flags.insert(0, f"|cff40c040Train now:|r {char}: {rank_names.get(new_cap, '')} {prof} (cap {cap} -> {new_cap}, "
                                        f"{A.money(fee)}){' - you are capped' if cur >= cap else ''}")
                    elif cur >= cap - 15 or cur >= req_skill - 10:
                        need = []
                        if cur < req_skill:
                            need.append(f"skill {req_skill}")
                        if lvl is not None and lvl < req_level:
                            need.append(f"level {req_level}")
                        flags.append(f"Train soon: {char}: {rank_names.get(new_cap, '')} {prof} at {' and '.join(need)} (now {cur}/{cap})")
                    break
        for r in worth_learning(cm, T.get("TrainerFees") or {}, levels).head(3).itertuples():
            extra = f", recipe ~{A.money(r.recipe_item_price)}" if pd.notna(r.recipe_item_price) else ""
            flags.append(f"Worth learning: {r.name} (+{A.money(r.profit / (r.output_qty or 1))} each, {r.learnable_by}{extra})")
    item_flag, risen = {}, {}   # (no price history yet: nothing has risen)
    if not tr.empty:
        # flipped 2026-11-15 (advice scorecard): a 10%+ drop has tended to bounce within a day, so hold, don't dump.
        # Only drops that size over 2 days (opportunities.dips, what was backtested): a slow decline wasn't, so it
        # gets no advice either way (it used to say "sell soon").
        from . import opportunities as _opp
        slides = set(_opp.dips(con))
        moving = on_the_move(without_ammo(con, inv), prices["price"].to_dict())
        for r in tr[tr["decaying"] & tr["item_id"].isin(set(moving)) & tr["item_id"].isin(slides)].itertuples():
            item_flag[int(r.item_id)] = "Dipped 10%+: tends to bounce, hold a day before selling"
            flags.append(f"|cffd4af37Dipped:|r {r.name} {r.daily_trend:+.0%}/day (you hold some): hold a day, dips have bounced more often than not")
        # and rises (flipped 2026-11-15): up 10%+ in 2 days on something you hold, sell into it
        # (not a tool you use: "Fishing Pole +160%: post now", to the one who fishes with it. 2026-12-23, the advice review)
        up = {i: v for i, v in _opp.rises(con).items() if int(i) not in TOOLS}
        risen = {int(i): v for i, v in up.items() if int(i) in moving}
        for iid in risen:
            item_flag[iid] = f"Up {risen[iid]:.0%} in 2 days: post now, rises like this have mostly fallen back"
        relevant = held | set(gathered) | {c["item"] for c in crafts}
        for r in tr[tr["demand_spike"] & tr["item_id"].isin(relevant)].itertuples():
            item_flag[int(r.item_id)] = f"Demand spike {r.demand_ratio:.1f}x today"
            flags.append(f"|cffd4af37Demand spike:|r {r.name} {r.demand_ratio:.1f}x usual")

    # ---- per-item tooltip stats
    st = A.sell_through(con)
    pr = A.realized_profit(con, addons, set(cm.loc[cm["mine"], "item_id"]) if not cm.empty else set())
    tsm_st = st[st["source"] == "TSM"].set_index("item_id") if not st.empty else pd.DataFrame()
    atr_st = st[st["source"] != "TSM"].dropna(subset=["item_id"]) if not st.empty else pd.DataFrame()
    if not atr_st.empty:
        atr_st = atr_st.assign(item_id=atr_st["item_id"].astype(int)).set_index("item_id")
    by_item = pr.groupby("item_id").agg(rev=("revenue_net", "sum"), cost=("cost", "sum"), q=("quantity", "sum"),
                                        unknown=("unknown_cost_qty", "sum")) if not pr.empty else pd.DataFrame()
    craft_best = {}
    if not cm.empty:
        for r in cm[cm["mine"] & cm["profit"].notna()].itertuples():
            per = r.profit / (r.output_qty or 1)
            if r.item_id not in craft_best or per > craft_best[r.item_id][0]:
                # (the third: before deposits lost, for the post floor's break-even on the mats; 2026-12-22)
                craft_best[int(r.item_id)] = (per, r.learned_by, per + r.deposits_lost / (r.output_qty or 1))
    ids = set(held) | set(gathered) | set(craft_best) | set(item_flag)
    if not tsm_st.empty:
        ids |= {int(i) for i in tsm_st.index if pd.notna(i)}
    if not atr_st.empty:
        ids |= set(atr_st.index)
    item_class = {int(r[0]): r[1] for r in con.execute("SELECT item_id, item_class FROM items WHERE status=200")}
    fishing_poles = {int(r[0]) for r in con.execute("SELECT item_id FROM items WHERE status=200 AND item_subclass='Fishing Pole'")}
    vbuy_all, vsell = A.vendor_prices(addons)
    any_sell = A.vendor_sells(con, addons)
    dep_rate, dep_min, dep_source = deposit_model(con, addons)
    # ---- opportunities (wowgold.opportunities): your own sell rates, AH flips, vendor flips, best gathering zones
    from . import opportunities as O
    outc = O.outcomes(con).set_index("item_id")
    ids |= set(outc.index)
    flips = O.flips(con, addons, dep_rate, prices.reset_index(), dep_min=dep_min)
    trends = O.price_trends(con)
    dip, rise = O.dips(con), O.rises(con)
    results = O.flip_results(con, addons, dep_rate, dep_min, keep=keep)
    try:
        known_spells = known_from_game(_save_file(con))
    except Exception:  # noqa: BLE001  (the game's record only adds)
        known_spells = {}
    prof_plans = profession_plans(con, addons, chars, inv=inv, known=known_spells)
    # every profession side by side, 1 to 300 on your house's prices: which to pick (profplan.compare, kept 12 hours)
    try:
        from . import gamedata as _GF
        from . import profplan as _PP
        prof_compare = _PP.compare_cached(con, addons, A.HOUSE_ID, _GF.account_faction(con, chars)) if A.HOUSE_ID else {}
    except Exception:  # noqa: BLE001  (a comparison only adds)
        prof_compare = {}
    for r in prof_compare.get("rows") or []:
        ids |= {m["item"] for m in r.get("mats") or []} | {e["item"] for e in r.get("earn") or []}
    # what each ruleset's profession climbs will use: not mount money (advisor.net_worth), and not written out
    climb_uses = {}   # (all of them together: the rises below)
    for per in prof_plans.values():
        for pl in per.values():
            for i, q in (pl.get("uses") or {}).items():
                climb_uses[int(i)] = climb_uses.get(int(i), 0) + q
    risen_at = len(flags)   # (the rises, once the letters are known: risen_flags)
    reserved_by = {}
    for c, per in prof_plans.items():
        rsv = reserved_by.setdefault(RS.of(con, c, known_rulesets), {})
        for pl in per.values():
            for i, q in (pl.pop("uses", None) or {}).items():
                rsv[i] = rsv.get(i, 0) + q
    for per in prof_plans.values():   # the Crafting tab names every craft and mat in its next steps
        for pl in per.values():
            for m in pl.get("milestones") or []:
                for st in m.get("steps") or []:
                    ids |= {st["item"]} | {r["item"] for r in st["reagents"]}
                for x in m.get("mats") or []:
                    mk, ow = x.get("make") or {}, x.get("own") or {}
                    ids |= {x["item"]} | {f["item"] for f in mk.get("buy", []) + mk.get("crafts", []) + ow.get("crafts", [])}
                    for r in ow.get("recipes") or []:
                        ids |= {j["item"] for j in r["inputs"]}
            ids |= {k["item"] for k in pl.get("keep") or []}
            ids |= {u["item"] for u in pl.get("unused") or []}   # (the stock the climb leaves: named to sell)
            ids |= {t["item"] for t in pl.get("training") or [] if t.get("item")}
            ids |= {i for i in [(pl.get("carry") or {}).get("item")] if i}
    ids |= {i["item"] for i in results.get("items", [])}
    from . import gamedata as _G
    vflips = O.vendor_flips(con, addons, dep_rate, faction=_G.account_faction(con, chars), prices=prices.reset_index(),
                            dep_min=dep_min)
    # never sell what you flip under what it cost (gross of the cut and deposit)
    cost_floor = {f["item"]: f["max"] for f in flips["list"] + flips.get("hold", [])}
    for v in vflips:
        cost_floor[v["item"]] = max(cost_floor.get(v["item"], 0), v["buy"])
    ids |= set(cost_floor)
    # the Snipe scan's prices: not things a vendor sells (a vendor caps what anyone pays for them). Names come from
    # the game when one turns up, so they aren't exported for all of them.
    snipe = {k: v for k, v in O.snipe_prices(con, addons, dep_rate, prices.reset_index(), dep_min=dep_min).items() if k not in vbuy_all}
    advice = build_advice(con, addons, chars, goal, goals, keep, reserved=reserved_by)
    owner = next((a["goal"].get("owner") for a in advice.values() if a.get("goal") and a["goal"].get("owner")), None)
    # each ruleset's goal character (2026-11-27, wowgold.rulesets: the alt plans mail gold to it, never across rulesets)
    owners = {}
    for c, a in advice.items():
        if a.get("goal") and a["goal"].get("owner"):
            owners.setdefault(RS.of(con, c, known_rulesets), a["goal"]["owner"])
    owner = owners.get(RS.NORMAL) or owner
    from . import alts as AL, raidprep as RP, review as RV
    gold_by_char = {c: g for c, g in alt_gold(con).items() if keep is None or keep(c)}
    try:   # (a dear rank that doesn't pay yet: said, not told to do)
        cls_of, lv_of = character_classes(con), AL._levels(con)
        for a in advice.values():
            for o in a.get("options") or []:
                k = str(o.get("key") or "").split(":")
                if k[0] == "train" and len(k) == 3 and o.get("verdict") == "do":
                    why = AL.rank_waits(k[2], lv_of.get(k[1]), cls_of.get(k[1]), int(gold_by_char.get(k[1]) or 0),
                                        (prof_plans.get(k[1]) or {}).get(k[2]), o.get("capital") or 0)
                    if why:
                        o["verdict"], o["why"] = "not yet", why
    except Exception:  # noqa: BLE001  (the advice stands as it was)
        pass
    try:
        alt_plans = AL.plans(con, addons, chars, without_ammo(con, inv), prof_plans, crafts, prices, gold_by_char,
                             {rs: o for rs, o in owners.items() if not ((advice.get(o) or {}).get("goal") or {}).get("bought")},   # (nothing to save for)
                             known_rulesets,
                             own_use={i for i, k in item_class.items() if k in ("Consumable", "Projectile")} | TOOLS | fishing_poles)
    except Exception as e:  # noqa: BLE001  (alt plans only add detail)
        alt_plans = {"error": f"{type(e).__name__}: {e}"}
    # (posted is what no other character is mailed: "Risen: Solid Stone, post the 65 now" beside "Mail Solid Stone x57". 2026-12-23)
    flags[risen_at:risen_at] = risen_flags(con, inv, prices["price"].to_dict(), climb_uses, risen, names, alt_plans)
    if keep is not None and "error" not in alt_plans:
        alt_plans = {c: v for c, v in alt_plans.items() if keep(c)}
    held_all = (inv[inv["location"].isin(["bags", "bank", "mail", "auctions"])].groupby("item_id")["quantity"].sum().to_dict()
                if not inv.empty else {})
    try:
        raid = RP.watch(con, addons, chars, dep_rate, {int(k): int(v) for k, v in held_all.items()}, prices.reset_index(),
                       dep_min=dep_min)
    except Exception as e:  # noqa: BLE001
        raid = {"error": f"{type(e).__name__}: {e}"}
    try:   # what you gather or make that raid prep touches (Dec 9 supply watch)
        if "error" not in raid:
            raid["supply"] = RP.supply(con, {int(k): int(v) for k, v in held_all.items()}, prices.reset_index(), chars,
                                       skip={x["item"] for x in raid.get("list", [])})
            raid["notes"] = RP.SUPPLY_NOTES
    except Exception as e:  # noqa: BLE001
        raid["supplyError"] = f"{type(e).__name__}: {e}"
    try:   # the raid-week watch: pre-raid baseline, moves, hold / sell timing (2026-11-15)
        if "error" not in raid:
            RP.annotate(raid, con)
    except Exception as e:  # noqa: BLE001
        raid["watchError"] = f"{type(e).__name__}: {e}"
    try:   # what happened after Goldfang's calls (2026-11-15)
        from . import scorecard as SC
        scorecard = SC.build(con, addons, dep_rate, dep_min, keep=keep, normal=ruleset in (None, RS.NORMAL))
    except Exception as e:  # noqa: BLE001
        scorecard = {"error": f"{type(e).__name__}: {e}"}
    try:
        review = RV.week(con, addons, chars, dep_rate, dep_min, keep=keep)
    except Exception as e:  # noqa: BLE001
        review = {"error": f"{type(e).__name__}: {e}"}
    ids |= {x["item"] for x in raid.get("list", []) + raid.get("supply", [])}
    # mob farms (wowgold.mobfarm): your own kills, and mobs near each character's level worth trying (Questie, Forever)
    mob_farms, quest_route = {}, {}
    from . import mobfarm as MF
    from .advisor import levels as levels_now
    for char, level in sorted(levels_now(con).items()):
        if keep is not None and not keep(char):
            continue
        try:
            mf = MF.farms(con, addons, char, level)
        except Exception as e:  # noqa: BLE001  (farms only add detail)
            mf = {"error": f"{type(e).__name__}: {e}"}
        mob_farms[char] = mf
        for x in mf.get("measured", []) + mf.get("try", []):
            ids |= {d["item"] for d in x.get("drops", [])}
        # questing by gold (wowgold.questroute): guide sections around this level, by gold per level
        try:
            from . import activity as ACT
            from . import questroute as QR
            xph = (ACT.measured(con, char, addons).get("questing") or {}).get("xph")
            quest_route[char] = QR.for_char(con, addons, char, level, xph)
        except Exception as e:  # noqa: BLE001
            quest_route[char] = {"error": f"{type(e).__name__}: {e}"}
    zones = {}
    for (char,) in con.execute("SELECT DISTINCT character FROM addon_loot"):
        if keep is not None and not keep(char):
            continue
        try:
            z = O.gather_zones(con, char, addons)
        except Exception:  # noqa: BLE001  (zones only add detail)
            z = {}
        if z:
            zones[char] = z
    # each ruleset's goal (2026-11-27, the owner: "yes, separate goal per ruleset"): its own, else `goal`; the game shows
    # its own ruleset's (Settings.lua's ns.GoalInUse, ns.GoalIdeas)
    rulesets_here = sorted(({RS.NORMAL} | set(owners) | set(goals or {})) if ruleset is None else {RS.NORMAL, ruleset})
    goal_of = {rs: (goals or {}).get(rs) or goal for rs in rulesets_here}
    goal_sets, goal_ideas_sets = {}, {}
    for rs in rulesets_here:
        g = goal_of[rs] or {}
        ow = (g.get("character") if g.get("character") and RS.of(con, g.get("character"), known_rulesets) == rs else None) \
            or owners.get(rs)
        # the goal this data was built for, so the Settings tab can tell "in use" from "waiting for a run"
        goal_sets[rs] = {"name": g.get("name"), "character": ow, "gold": g.get("target"),
                         "level": None if g.get("noLevel") else g.get("level"), "at": g.get("at", 0),
                         "source": g.get("source", "config")}
        # what to aim for next once this goal is reached (wowgold.nextgoals)
        try:
            from . import nextgoals as NG
            from .advisor import levels as levels_now
            goal_ideas_sets[rs] = NG.ideas(dict(g, character=ow), class_training_by_level(con, addons), prof_plans,
                                           raid if isinstance(raid, dict) else {}, levels_now(con).get(ow) or None,
                                           character_classes(con).get(ow), price=_price_of(prices))
        except Exception as e:  # noqa: BLE001
            goal_ideas_sets[rs] = {"error": f"{type(e).__name__}: {e}"}
    goal_ideas = goal_ideas_sets[RS.NORMAL]
    # the Stats tab (wowgold.stats): the web dashboard's tables and charts, precomputed small
    from . import stats as ST
    try:
        stats = ST.build(con, addons, chars, prices.reset_index(), keep)
        ids |= ST.item_ids(stats)
    except Exception as e:  # noqa: BLE001
        stats = {"error": f"{type(e).__name__}: {e}"}
    items = {}
    for iid in sorted(i for i in ids if i is not None and not pd.isna(i)):
        iid = int(iid)
        row = {"p": _num(prices["price"].get(iid)), "s": _num(prices["DBRegionSoldPerDay"].get(iid), 1)}
        vs = any_sell.get(iid)
        tr = trends.get(iid)
        if tr and abs(tr[0]) >= 0.05:
            row["td"], row["tdh"] = round(tr[0], 2), int(tr[1])   # AH price trend: change and the hours it spans
        if iid in dip:
            row["dip"] = round(dip[iid], 2)   # down 10%+ in 2 days: a dip (hold a day, it tends to bounce)
        if iid in rise:
            row["rise"] = round(rise[iid], 2)  # up 10%+ in 2 days: sell into it, rises have mostly fallen back
        row["fl"] = post_floor(prices["price"].get(iid), vs, craft_best.get(iid, (None,) * 3)[2],
                               falling=bool(tr and tr[0] <= O.FALLING))
        if iid in cost_floor and row["fl"] is not None:
            row["fl"] = max(row["fl"], int(math.ceil((cost_floor[iid] + (vs or 0) * dep_rate) / (1 - A.AH_CUT))))
        if vs:
            row["dp"] = round(vs * dep_rate, 2)   # estimated deposit per unit; the addon asks the game when at the AH
            row["v"] = int(vs)                    # what a vendor pays
        sr = prices["DBRegionSaleRate"].get(iid)
        if sr == sr and sr is not None:
            row["sr"] = round(float(sr), 3)       # region-wide share of auctions that sell (TSM)
        if _mostly_expires(prices, iid):
            row["xp"] = 1                         # sells region-wide, but mostly runs out unsold on your realm
        src = tsm_st if (not tsm_st.empty and iid in tsm_st.index) else (atr_st if (not atr_st.empty and iid in atr_st.index) else None)
        if src is not None:
            s = src.loc[iid]
            s = s.iloc[0] if isinstance(s, pd.DataFrame) else s
            row["n"] = _num(s.get("sold"))
            row["st"] = _num(s.get("sell_through"), 2)
            if row["n"]:
                row["a"] = _num((s.get("revenue_net") or 0) / row["n"])
        if not by_item.empty and iid in by_item.index:
            b = by_item.loc[iid]
            if b["rev"] > 0 and b["unknown"] == 0 and b["cost"] > 0:
                row["m"] = _num((b["rev"] - b["cost"]) / b["rev"], 2)
        if iid in outc.index:
            o = outc.loc[iid]
            # how YOUR auctions of it ended (auctions, not units); replaces the unit-based sell-through above
            row["tr"], row["ok"], row["ex"] = int(o["tries"]), int(o["sold"]), int(o["expired"])
            row["st"] = round(float(o["st"]), 2)
        if iid in craft_best:
            row["cp"], row["cb"] = _num(craft_best[iid][0]), craft_best[iid][1]
        if iid in item_flag:
            row["f"] = item_flag[iid]
        if iid in cost_floor:
            pass   # a flip or vendor flip: it passed a region sales check, so it does sell on the AH
        elif item_class.get(iid) in ("Consumable", "Projectile") or iid in TOOLS or iid in fishing_poles or iid in vbuy_all:
            # things you use yourself (food, potions, ammo, profession tools) and anything a vendor sells: a buyer
            # can get those from the vendor, so an AH listing above the vendor price rarely sells
            row["ns"] = True
        items[iid] = {k: v for k, v in row.items() if v is not None}

    used = set(items) | {c["item"] for c in crafts} | set(mats)
    for pl in (alt_plans.values() if isinstance(alt_plans, dict) else []):
        if isinstance(pl, dict):
            used |= {t["item"] for t in [*pl.get("todo", []), *pl.get("holds", [])] if t.get("item")}
    for g in gathering.values():
        for prof in g.values():
            for n in prof.get("nodes", []):
                used |= {x["item"] for x in n["items"]}
            used |= {x["item"] for x in prof.get("items", [])}
    # (the recipes a climb buys: the game names an item once it has seen it. 2026-12-24, the owner's Buy tab: "item 3611")
    for per in prof_plans.values():
        for pl in per.values():
            steps = [s for m in pl.get("milestones") or [] for s in m.get("steps") or []]
            used |= {x["buy"]["item"] for x in [*(pl.get("training") or []), *(pl.get("earn") or []), *steps] if (x.get("buy") or {}).get("item")}
    return {"generated": int(time.time()), "version": 1, "copied": _copied(con),
            "plan": {"raidDays": (A.RAID_UNLOCK - dt.date.today()).days, "crafts": crafts, "flags": flags, "alts": alts,
                     "gathering": gathering, "advice": advice, "altPlans": alt_plans, "raid": raid, "review": review, "scorecard": scorecard,
                     "lockout": lockout_plan(),
                     "deposit": {"rate": round(dep_rate, 3), "min": dep_min, "source": dep_source, "duration": tsm_post_duration(con)},
                     "gold": gold_by_char,
                     "classTraining": {c: v for c, v in class_training_by_level(con, addons).items() if keep is None or keep(c)},
                     # (whose auction house these are: a character of the other faction can't buy there. Pack.lua)
                     "side": A.HOUSE_SIDE,
                     "flips": flips, "vendorFlips": vflips, "snipe": snipe, "zones": zones,
                     "flipResults": results, "profPlans": prof_plans, "profCompare": prof_compare, "mobFarms": mob_farms, "questRoute": quest_route, "stats": stats,
                     "goalIdeas": goal_ideas,
                     # when your auction house sells most, in your time (analytics.sales_hours: your snapshots, else the
                     # price feed's): the Post tab's "most sales between" (2026-11-29)
                     "postHours": _post_hours(con),
                     # How you compare (2026-11-30): your week's gold an hour out in the world against everyone's in
                     # your level band (the shared data's compare); only characters with an hour+ this week
                     "compare": _compare(con, keep),
                     # ranked seasons (2026-12-09): each opted-in character's standing, from the leaderboard post's answer
                     "ranked": _ranked(keep),
                     # each character's ruleset (wowgold.rulesets; one not listed is Normal): the addon lists and uses
                     # only the ruleset you're on (ns.SameRuleset), its own login records first
                     "rulesets": {c: r for c, r in sorted(known_rulesets.items()) if r != RS.NORMAL},
                     # the goal this data was built for, per ruleset (goalSet: Normal's, as data before the split had)
                     "goalSet": goal_sets[RS.NORMAL], "goalSets": goal_sets, "goalIdeasSets": goal_ideas_sets},
            "trainers": _trainers(con, addons, chars),
            "gathered": gathered, "items": items,
            "names": {int(i): names[i] for i in sorted(used) if i in names}}


def to_lua_compact(v) -> str:
    """to_lua without the indentation (a lazy section's source is kept in memory until it's read)."""
    if isinstance(v, (list, tuple)):
        return "{" + ",".join(to_lua_compact(x) for x in v) + "}" if v else "{}"
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            s = to_lua_compact(x)
            if s == "nil":
                continue
            key = f"[{k}]" if isinstance(k, int) else (k if lua_name(k) else f"[{to_lua(str(k))}]")
            parts.append(f"{key}={s}")
        return "{" + ",".join(parts) + "}" if parts else "{}"
    return to_lua(v)


def _long_string(s: str) -> str:
    # (level 1 at least: Lua 5.1 refuses "[[" inside a level-0 long string, so one name with "[[" in it stopped the whole
    # Data.lua loading; 2026-12-02, the security review)
    n = 1
    while f"]{'=' * n}]" in s:
        n += 1
    return f"[{'=' * n}[{s}]{'=' * n}]"


def lazy(plain: dict, later: dict, name: str = "data") -> LuaRaw:
    """ns.Lazy(plain, {key = source}, name): the `later` values built in game only when first read (Pack.lua); name
    (plan.profPlans) is what an error in game calls the section."""
    entries = []
    for k, v in later.items():
        key = f"[{k}]" if isinstance(k, int) else f"[{to_lua(str(k))}]"
        entries.append(f"{key} = " + _long_string("local ns = ...; return " + to_lua_compact(v)))
    return LuaRaw("ns.Lazy(" + to_lua(plain) + ", {\n" + ",\n".join(entries) + "\n}, " + to_lua(name) + ")")


# per-character sections of the plan: only the character you're on is read at login (2026-11-21 probe of the dry run)
LAZY_BY_CHARACTER = ("profPlans", "questRoute", "mobFarms", "gathering", "classTraining", "zones")
LAZY_WHOLE = ("stats", "review", "scorecard")   # only their Details views read them


def _packed_plan(data: dict) -> dict:
    """Data.lua's biggest tables packed (2026-11-21 memory pass, the owner: "do Data.lua snipe and mob farms too", then
    "do the item prices too": items, ~370 rows, decoded back to a table when read):
    plan.snipe ({item: {s, d, c, g}}, ~1,700 rows, was ~450 KB) and each character's mobFarms ev ({npc: {k, n}},
    ~850 rows each, was ~150 KB), packed records like the items (2026-11-22: one format, Pack.lua decodes them all).
    The game reads them by id (AH.lua's Snipe, Activity.lua's SessionGrind). A copy: the data itself stays as it is
    for Python."""
    if isinstance((data or {}).get("items"), dict):   # the item prices, ~600 bytes a row as tables (Pack.lua)
        data = {**data, "items": LuaRaw(packed_records(data["items"]))}
    plan = (data or {}).get("plan")
    if not isinstance(plan, dict):
        return data
    plan = dict(plan)
    if isinstance(plan.get("snipe"), dict):
        plan["snipe"] = LuaRaw(packed_records({int(i): {"s": int(r["s"]), "d": int(r["d"]), "c": int(r["c"]),
                                                        "g": 1 if r.get("g") else None}
                                               for i, r in plan["snipe"].items()}))
    if isinstance(plan.get("mobFarms"), dict):
        mf = {}
        for char, f in plan["mobFarms"].items():
            if isinstance(f, dict) and isinstance(f.get("ev"), dict):
                f = dict(f)
                f["ev"] = LuaRaw(packed_records({int(n): {"k": int(e["k"]), "n": e.get("n") or None}
                                                 for n, e in f["ev"].items()}))
            mf[char] = f
        plan["mobFarms"] = mf
    # the rest (the owner: "do the rest of Data.lua too"): built in game when first read
    for k in LAZY_BY_CHARACTER:
        if isinstance(plan.get(k), dict) and plan[k]:
            plan[k] = lazy({}, plan[k], "plan." + k)
    later = {k: plan.pop(k) for k in LAZY_WHOLE if isinstance(plan.get(k), (dict, list)) and plan.get(k)}
    out = {**data}
    out["plan"] = lazy(plan, later, "plan") if later else plan
    if isinstance(out.get("trainers"), dict) and out["trainers"]:
        out["trainers"] = lazy({}, out["trainers"], "trainers")
    if isinstance(out.get("names"), dict) and out["names"]:
        out["names"] = LuaRaw(packed({int(i): str(n) for i, n in out["names"].items()}, strict=True))
    return out


def render_data_lua(data: dict) -> str:
    return ("-- Generated by WoWGold (python -m wowgold.addon export). Do not edit; it is overwritten.\n"
            f"-- {dt.datetime.fromtimestamp(data['generated']):%Y-%m-%d %H:%M}\n"
            "local _, ns = ...\n" + DF.stamp("data") + "ns.data = " + to_lua(_packed_plan(data)) + "\n")


def render_data_sets_lua(sets: dict) -> str:
    """Data.lua with each ruleset's plan ({ruleset: build_data's}, 2026-11-27: each priced at its own ruleset's auction
    house); the game builds only its own ruleset's (Pack.lua's ns.RulesetSet). Only Normal's: the plain file, as before."""
    if list(sets) == ["Normal"]:
        return render_data_lua(sets["Normal"])
    first = next(iter(sets.values()))
    return ("-- Generated by WoWGold (python -m wowgold.addon export). Do not edit; it is overwritten.\n"
            f"-- {dt.datetime.fromtimestamp(first['generated']):%Y-%m-%d %H:%M}; one plan per ruleset: only the one you're "
            "on is built (Pack.lua's ns.RulesetSet)\n"
            "local _, ns = ...\n" + DF.stamp("data") + "ns.data = nil\n" +
            "".join(f"ns.RulesetSet(\"data\", {to_lua(rs)}, function() return " + to_lua(_packed_plan(d)) + " end)\n"
                    for rs, d in sets.items()))


def goal_from_config(cfg: dict) -> dict:
    """[goal] in wowgold.toml: name = "Mount at 40", gold = "100g", level = 40, character = "Tarn Ember"
    (character defaults to your highest-level character)"""
    from .advisor import GOAL_DEFAULT
    g = dict(GOAL_DEFAULT)
    c = cfg.get("goal") or {}
    if "name" in c:
        g["name"] = str(c["name"])
    if "level" in c:
        g["level"] = int(c["level"])
    if c.get("character"):
        g["character"] = str(c["character"])
    if "gold" in c:
        v = str(c["gold"]).lower().replace(" ", "")
        import re
        m = re.fullmatch(r"(?:(\d+)g)?(?:(\d+)s)?(?:(\d+)c)?", v)
        g["target"] = (int(v) * 10000) if v.isdigit() else (int(m.group(1) or 0) * 10000 + int(m.group(2) or 0) * 100 + int(m.group(3) or 0))
    return g


def _game_goal(g) -> dict | None:
    """One goal as Settings saves it ({name, character, gold, level, at, reset}) made the companion's."""
    if not isinstance(g, dict):
        return None
    # (0 gold with a name is a goal of its own: a class quest gives the mount, the training is all it takes)
    free = g.get("gold") == 0 and g.get("name") and not g.get("reset")
    if not g.get("gold") and not free:   # "back to the default": keep the config's goal, but say which setting this is
        return {"at": int(g.get("at") or 0)} if g.get("at") else None
    out = {"target": int(g["gold"]), "at": int(g.get("at") or 0), "source": "game"}
    if g.get("name"):
        out["name"] = str(g["name"])
    if g.get("character"):
        out["character"] = str(g["character"])
    out["level"] = int(g["level"]) if g.get("level") else None
    return out


def goals_from_game(sv: Path | None) -> dict:
    """Each ruleset's goal set in Goldfang's Settings (GoldfangDB.settings.goals[ruleset] in the copied save file,
    2026-11-27, the owner: "yes, separate goal per ruleset"): {ruleset: {name, character, gold (copper), level (or none:
    no levelling), at}}. A save file from before has the one settings.goal: the Normal ruleset's (the owner set it on
    the Normal characters)."""
    if not sv:
        return {}
    try:
        from .luasv import load_savedvariables
        sv_ = load_savedvariables(sv)
        settings = (sv_.get("GoldfangDB") or sv_.get("LedgerwrightDB") or {}).get("settings") or {}
    except Exception:  # noqa: BLE001  (a save file mid-write: keep the config's goal)
        return {}
    out = {}
    goals = settings.get("goals")
    for rs, g in (goals.items() if isinstance(goals, dict) else []):
        x = _game_goal(g)
        if x:
            out[str(rs)] = x
    old = _game_goal(settings.get("goal"))
    if old and ("Normal" not in out or (old.get("at") or 0) > (out["Normal"].get("at") or 0)):
        out["Normal"] = old
    return out


def goal_from_game(sv: Path | None, ruleset: str = "Normal") -> dict | None:
    """The goal set in Goldfang's Settings for one ruleset (goals_from_game). It wins over wowgold.toml: the game is
    where you set it (2026-11-14: "the target being Tarn's mount ... needs to be settable")."""
    return goals_from_game(sv).get(ruleset)


EPIC_DEFAULT_FROM = 40   # (Settings.lua's ns.DefaultGoal: the same rule in the game)


def _gold_at_60(sv: Path | None) -> int | None:
    """Mount money's gold at 60 (GoldfangDB.settings.goal60, copper) from the copied save file, or None"""
    if not sv:
        return None
    try:
        from .luasv import load_savedvariables
        sv_ = load_savedvariables(sv)
        v = ((sv_.get("GoldfangDB") or {}).get("settings") or {}).get("goal60")
        return int(v) if v and int(v) > 0 else None
    except Exception:  # noqa: BLE001
        return None


def level_default(con, goal: dict, ruleset: str | None, gold60: int | None) -> dict:
    """With no goal set (none in Goldfang's Settings, no [goal] in the config): the default follows the goal
    character's level (2026-12-21, the owner: "yes do both and build it"; the addon-only review: a level 60 with 600g
    planned for "Mount at 40, 100g"). From EPIC_DEFAULT_FROM, the epic mount at 60 at Mount money's gold for 60
    (settings.goal60, 1,000g); class_goal then makes a Paladin's or Warlock's the class mount chain's cost."""
    from .advisor import goal_character, levels
    who = goal_character(con, goal, ruleset)
    if (levels(con).get(who) or 1) < EPIC_DEFAULT_FROM:
        return goal
    return dict(goal, name="Epic mount at 60", target=int(gold60 or 10_000_000), level=60)


def resolve_goal(con, goal: dict, ruleset: str | None = None) -> dict:
    """A goal without a level (gold only) is at the character's level now (its ruleset's goal character, given one):
    nothing to level for."""
    if goal.get("level"):
        return goal
    from .advisor import goal_character, levels
    who = goal_character(con, goal, ruleset)
    return dict(goal, level=levels(con).get(who) or 1, noLevel=True)


def _save_file(con):
    from .pipeline import latest_copy
    return latest_copy(con, f"{ADDON}.lua") or latest_copy(con, f"{OLD_ADDON}.lua")


def current_goal(con, cfg: dict, ruleset: str = "Normal") -> dict:
    """The goal everything on a ruleset plans for: Goldfang's Settings if set there for it, else wowgold.toml's [goal],
    else the default."""
    sv = _save_file(con)
    goal = goal_from_config(cfg)
    game = goal_from_game(sv, ruleset) or {}
    goal.update(game)
    if not cfg.get("goal") and "target" not in game:
        goal = level_default(con, goal, ruleset, _gold_at_60(sv))
    return resolve_goal(con, goal, ruleset)


def current_goals(con, cfg: dict) -> dict:
    """{ruleset: goal} for each ruleset with characters or a goal set (2026-11-27: each plans for its own); one with
    none set has the config's or the default, as before."""
    from . import rulesets as RS
    sv = _save_file(con)
    game = goals_from_game(sv)
    gold60 = _gold_at_60(sv)
    out = {}
    for rs in sorted({RS.NORMAL} | set(RS.by_character(con).values()) | set(game)):
        goal = goal_from_config(cfg)
        goal.update(game.get(rs) or {})
        if not cfg.get("goal") and "target" not in (game.get(rs) or {}):
            goal = level_default(con, goal, rs, gold60)
        out[rs] = resolve_goal(con, goal, rs)
    return out


# ----------------------------------------------------------------------------- install / export


def addon_dir(cfg) -> Path:
    return discover(cfg["install_dir"], cfg["account"]).addons / ADDON


def toc_files(folder: Path, toc: str) -> set:
    """the files an addon's .toc loads, and the .toc: what a copy of the addon is (top-level names)"""
    names = {toc}
    for line in (folder / toc).read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.add(line.replace("\\", "/").split("/")[0])
    return names


def install(root: Path, cfg: dict) -> Path:
    from .paths import resource_root
    src = root / "addon" / ADDON if (root / "addon" / ADDON).is_dir() else resource_root() / "addon" / ADDON   # packaged
    dst = addon_dir(cfg)
    dst.mkdir(parents=True, exist_ok=True)
    # (only what the .toc lists, and the toc itself: 2026-12-01, the play session. The companion's own folder kept files
    # from an older version, which this copied into the game as if they were still Goldfang's: the guide's old
    # Bindings.xml in Goldfang's folder set its key bindings twice)
    ours = toc_files(src, "Goldfang.toc")
    for f in src.iterdir():
        if f.is_dir():   # Assets/ (the logo and icon)
            shutil.copytree(f, dst / f.name, dirs_exist_ok=True)
            continue
        if f.name not in ours or (f.name in GENERATED and (dst / f.name).exists()):
            continue  # keep the generated data, the last run's status and the carried-over save data
        shutil.copy2(f, dst / f.name)
    # a Lua file an older Goldfang had and this one doesn't (TSM.lua went in 0.22.0): out, so the folder matches the
    # version (only .lua files in Goldfang's own folder, never the generated ones)
    shipped_names = ours | set(GENERATED)
    for old in [*dst.glob("*.lua"), *dst.glob("*.xml")]:   # (.xml: Bindings.xml went to the guide's folder in 0.27.0)
        if old.name not in shipped_names:
            old.unlink()
    # the levelling guide, its own folder beside Goldfang's (Goldfang_Guide; the game lists it under Goldfang, ticked)
    gsrc = src.parent / GUIDE_ADDON
    if gsrc.is_dir():
        gdst = dst.parent / GUIDE_ADDON
        gdst.mkdir(parents=True, exist_ok=True)
        keep = toc_files(gsrc, GUIDE_ADDON + ".toc") | {"Bindings.xml"} | set(GUIDE_GENERATED)
        for f in gsrc.iterdir():
            if f.is_file() and f.name in keep and not (f.name in GUIDE_GENERATED and (gdst / f.name).exists()):
                shutil.copy2(f, gdst / f.name)
        for old in [*gdst.glob("*.lua"), *gdst.glob("*.xml")]:
            if old.name not in keep:
                old.unlink()
    # the release's full quest database and route (packaged with the companion), each time this version goes in (setup,
    # and sync_addon after an update): it went in only when there was none (2026-12-02), so a player without QuestieDB kept
    # their first version's quests and route for good. With QuestieDB the next run writes them again, on the same route.
    # Since 2026-12-07 as the addon's own shipped copy (QuestsShipped.lua, GuideDataShipped.lua, as the CurseForge zip
    # has them: wowgold.dataformat), never the companion's Quests.lua: that one is the hourly run's, and the shipped copy
    # is what the game falls back on when the hourly one is older or can't be read
    for name, folder, kind in (("Quests.lua", dst, "quests"), ("GuideData.lua", dst.parent / GUIDE_ADDON, "guide")):
        rel = resource_root() / "release" / name
        if rel.is_file() and folder.is_dir():
            tmp = folder / (DF.SHIPPED[kind] + ".tmp")
            tmp.write_text(DF.shipped_text(rel.read_text(encoding="utf-8"), kind), encoding="utf-8")
            os.replace(tmp, folder / DF.SHIPPED[kind])
    # (the release's price snapshot, as the CurseForge zip has it: used in game only without this companion's Prices.lua)
    rel = resource_root() / "release" / "PricesShipped.lua"
    if rel.is_file() and dst.is_dir():
        shutil.copy2(rel, dst / "PricesShipped.lua")
    return dst


def render_status_lua(problems: list, at: int | None = None, match: dict | None = None) -> str:
    """Status.lua. match (dataformat.plan's): the companion's version, the addon's as it found it, a mismatch and the
    kinds it kept the addon's own of (2026-12-07: the addon also comes from CurseForge), for the game's one line
    (Formats.lua's ns.DataMismatch). Additive only (dataformat: the status kind never changes format)"""
    at = int(at or time.time())
    body = ", ".join(json.dumps(p[:300], ensure_ascii=False) for p in problems)
    q = lambda s: json.dumps(str(s)[:40], ensure_ascii=True)
    from .questdb import writer_version
    m = match or {}
    extra = f", companion = {q(m.get('companion') or writer_version())}"
    if m.get("addon"):
        extra += f", addon = {q(m['addon'])}"
    if m.get("mismatch"):
        extra += f", mismatch = {q(m['mismatch'])}"
    if m.get("kept"):
        extra += ", kept = { " + ", ".join(q(k) for k in sorted(m["kept"])) + " }"
    return ("-- Written by the WoWGold pipeline after each run. Do not edit; it is overwritten.\n"
            "local _, ns = ...\n" + DF.stamp("status") +
            f"ns.status = {{ at = {at}, problems = {{ {body} }}{extra} }}\n")


def read_status(dst: Path) -> tuple[int | None, list]:
    """(when, problems) of the Status.lua in dst, as render_status_lua wrote them; (None, []) without one"""
    import re
    try:
        text = (dst / "Status.lua").read_text(encoding="utf-8")
    except OSError:
        return None, []
    at = re.search(r"ns\.status = \{ at = (\d+), problems = \{ (.*?) \}(?:, companion| \})", text)
    if not at:
        return None, []
    try:
        problems = json.loads("[" + at.group(2) + "]")
    except ValueError:
        problems = []
    return int(at.group(1)), [str(p) for p in problems]


def write_status(cfg: dict, problems: list | None, root: Path | None = None) -> Path | None:
    """Status.lua: when the pipeline last ran and what failed, so the game can say so instead of showing old data
    as if it were current (the export failed for a day on 2026-11-13 and nothing in game said why); and which companion
    wrote it and whether the addon there matches it (dataformat.plan, also kept in root/work/addon-match.json for the
    companion's window). problems None: the last run's kept, only the versions said again (the companion just updated
    itself or the addon: sync_addon)."""
    dst = addon_dir(cfg)
    if not dst.is_dir():
        return None
    m = DF.plan(dst)
    if root is not None:
        save_match(root, m)
    if "status" not in m["write"]:   # (an addon that can't read this companion's: never happens while it's additive)
        return None
    at = None
    if problems is None:
        at, problems = read_status(dst)
    tmp = dst / "Status.lua.tmp"
    tmp.write_text(render_status_lua(problems, at=at, match=m), encoding="utf-8")
    os.replace(tmp, dst / "Status.lua")
    return dst / "Status.lua"


MATCH_FILE = "addon-match.json"   # (work/: the last export's dataformat.plan, for the companion's window and its update check)


def save_match(root: Path, m: dict) -> None:
    p = Path(root) / "work" / MATCH_FILE
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({**m, "write": sorted(m.get("write") or []), "t": int(time.time())}), encoding="utf-8")
    except OSError:
        pass


def load_match(root: Path) -> dict:
    try:
        return json.loads((Path(root) / "work" / MATCH_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


MIGRATE_STUB = "-- Written by the WoWGold pipeline: Ledgerwright's save data, carried over once. Nothing left to carry.\n"


def render_migrate_lua(old_sv: Path | None, new_sv: Path | None) -> str:
    """Migrate.lua: the old addon's save file (the pipeline's copy of WTF/.../Ledgerwright.lua) as ns.migrate, which
    Goldfang imports once on first load (the game only loads a save file under its own addon's name, and WTF is never
    written). The text is copied as it is, so nothing is lost in a round trip. Once Goldfang's own save file says it
    imported it, a stub."""
    from .luasv import load_savedvariables
    if new_sv:
        try:
            if (load_savedvariables(new_sv).get("GoldfangDB") or {}).get("migratedFrom"):
                return MIGRATE_STUB
        except Exception:  # noqa: BLE001  (a save file mid-write: carry the data again; the addon imports only once)
            pass
    if not old_sv:
        return MIGRATE_STUB
    # (read as data and written out again, never its text pasted in as code: 2026-12-02, the security review)
    try:
        db = load_savedvariables(old_sv).get("LedgerwrightDB")
    except Exception:  # noqa: BLE001  (not a save file the game wrote)
        return MIGRATE_STUB
    if not isinstance(db, (dict, list)):
        return MIGRATE_STUB
    return ("-- Written by the WoWGold pipeline: Ledgerwright's save data, carried over once into GoldfangDB.\n"
            f"local _, ns = ...\nns.migrateAt = {int(old_sv.stat().st_mtime)}\nns.migrate = " + to_lua(db) + "\n")


PRICE_FIELDS = ("price", "DBMarket", "DBRegionSaleAvg", "DBRegionSoldPerDay", "listed_qty", "api_min")


def _mostly_expires(prices: pd.DataFrame, iid: int) -> bool:
    """analytics.with_realm_sales' mostly_expires for one item (prices indexed by item_id; False without the column)."""
    if "mostly_expires" not in prices.columns or iid not in prices.index:
        return False
    v = prices.at[iid, "mostly_expires"]
    return bool(v) if v == v and v is not None else False


def short(n) -> str:
    """a whole number as Lua's tonumber reads it, its zeros as an exponent where that's shorter: 250000 -> "25e4"
    (2026-12-22: ~14 KB of Prices.lua, in memory all session; the same number, and every version of the addon reads it)"""
    s = str(int(n))
    m = re.fullmatch(r"(-?[1-9]\d*?)(0{3,})", s)
    return f"{m[1]}e{len(m[2])}" if m else s


def short_sold(v: float) -> str:
    """sold a day: a decimal under 10 ("3.2"), whole from there"""
    return str(round(float(v))) if v >= 10 else f"{float(v):.1f}".rstrip("0").rstrip(".")


def short_share(v: float) -> str:
    """a trend's share without the zero before its point ("-.06" for -0.06)"""
    return f"{float(v):.2f}".replace("0.", ".", 1) if abs(v) < 0.995 else f"{float(v):.2f}"


def render_rules_lua(rules: dict) -> str:
    """ns.postRules[id] = {min, normal, max, undercut, group, operation}: your TSM Auctioning rules (wowgold.postrules).
    Each group and operation pair is written once (ns.postRuleNames) and each row names its pair by number (2026-12-05,
    the price feed's memory: on the owner's 8,323 rules the same two pairs were ~230 KB of the file's ~430 KB, all of it
    held in game). Market.lua's ns.PostRule reads either form."""
    if not rules:
        return "ns.postRuleNames = nil\nns.postRules = {}\n"
    q = lambda v: "" if v is None else short(v)
    s = lambda v: str(v).replace("\\", "/").replace('"', "'").replace("\t", " ").replace("\n", " ")
    pairs = [(s(r.get('g', '')), s(r.get('op', ''))) for r in rules.values()]
    names = [p for p, _ in collections.Counter(pairs).most_common()]   # (the commonest first: the shortest numbers)
    num = {p: i + 1 for i, p in enumerate(names)}
    # (no undercut and the first pair, 4 in 5 of the owner's: left out, 2026-12-22)
    last = lambda r, p: () if r.get('uc') == 0 and num[p] == 1 else (q(r.get('uc')), str(num[p]))
    rows = {int(iid): "\t".join((q(r.get('mn')), q(r.get('nm')), q(r.get('mx')), *last(r, p)))
            for (iid, r), p in zip(rules.items(), pairs)}
    return ("-- TSM Auctioning rules per item: \"min<TAB>normal<TAB>max<TAB>undercut<TAB>n\", n: its group and operation in\n"
            "-- ns.postRuleNames (packed: Pack.lua); the last two left out: 0 and 1\n"
            "ns.postRuleNames = { " + ", ".join(f"{{ {to_lua(g)}, {to_lua(op)} }}" for g, op in names) + " }\n"
            "ns.postRules = " + packed(rows) + "\n")


VAR_BASE, VAR_CHARS = 12000, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
# versions within this of each other share a price, the middle one's (a version's is a median of a few listings).
# 0.03 to 2026-12-22: 14 KB more, and there are more versions each day until the 7 days they're kept for have passed
VAR_STEP = 0.05


def var_key(k: str) -> str | None:
    """a one-id version as two characters (Tooltip.lua's versionCode reads it), None: written in full"""
    n = int(k) - VAR_BASE if str(k).isdigit() else -1
    return VAR_CHARS[n // 62] + VAR_CHARS[n % 62] if 0 <= n < 62 * 62 else None


def var_price(m: int) -> str:
    """copper in three figures, a letter for its zeros: 48123 -> "481b", 6500 -> "65b", 998 -> 998"""
    m, z = int(m), max(0, len(str(int(m))) - 3)
    m = (m + 10 ** z // 2) // 10 ** z
    while m >= 10 and m % 10 == 0:
        m, z = m // 10, z + 1
    return f"{m}{chr(96 + z) if z else ''}"


def render_vars(vs: dict) -> str:
    """ns.priceVars' rows: each version's price of an item with two or more priced ({item: {variant: market}}), one row an
    item: "price=versions;price=versions", the versions two characters each (a variant is the item link's bonus ids,
    sorted, joined by ","; one that doesn't fit two characters is written "variant=market"). 2026-12-22: it was
    "variant=market" for each, 493 KB for 42,810 versions four days after they began and growing, in memory all session"""
    rows = {}
    for iid, v in vs.items():
        priced = sorted((int(m), str(k)) for k, m in v.items() if m and int(m) > 0 and re.fullmatch(r"[\d,]+", str(k)))
        if len(priced) < 2:
            continue
        parts = [f"{k}={m}" for m, k in priced if not var_key(k) and len(k) > 3]
        short = [(m, var_key(k)) for m, k in priced if var_key(k)]
        i = 0
        while i < len(short):
            j = i
            while j + 1 < len(short) and short[j + 1][0] <= short[i][0] * (1 + VAR_STEP):
                j += 1
            parts.append(f"{var_price(short[(i + j) // 2][0])}=" + "".join(k for _, k in short[i:j + 1]))
            i = j + 1
        rows[int(iid)] = ";".join(parts)
    return packed(rows)


def price_vars(con) -> dict:
    """{item: {variant: market}}: your house's own snapshots' (pricefeed.house_variants), else the feed's"""
    from . import pricefeed as PF
    own = {}
    if A.HOUSE_ID:
        try:
            own = PF.house_variants(con, int(A.HOUSE_ID))
        except Exception:  # noqa: BLE001  (a database from before ah_variant_stats)
            own = {}
    if own:
        return {i: {k: x[0] for k, x in v.items()} for i, v in own.items()}
    return {i: {k: x.get("market") for k, x in v.items()} for i, v in (getattr(A, "FEED_VARS", None) or {}).items()}


def render_prices_lua(prices: pd.DataFrame, trends: dict, at: int | None = None, as_set: bool = False,
                      lohi: dict | None = None, vars_: dict | None = None) -> str:
    """Prices.lua: every item with a price, so Goldfang's tooltips and maths work for anything without TSM loaded
    (2026-11-15). The numbers are the pipeline's:
    your realm's AH (Battle.net snapshot) and TSM's realm and region values (the TSM desktop app's AppData.lua).
    ns.prices[id] = { price (robust: median of AH now, realm min buyout, region sale avg), realm market, region sale avg,
    region sold/day, listed on your AH, cheapest on your AH, 7-day AH trend (share), 1 if it mostly runs out unsold on
    your realm (analytics.with_realm_sales), the 7-day low and high on your AH as % of the price (lohi:
    opportunities.price_lohi, only with 3+ days of history; 2026-11-30, the owner: price history on tooltips) }."""
    rows = {}
    for r in prices.itertuples(index=False):
        d = r._asdict()
        if d.get("price") is None or d["price"] != d["price"]:
            continue
        iid = int(d["item_id"])
        vals = []
        for f in PRICE_FIELDS:
            v = d.get(f)
            vals.append("nil" if v is None or v != v else (short_sold(v) if f == "DBRegionSoldPerDay" else short(round(float(v)))))
        tr = trends.get(iid)
        vals.append(short_share(tr[0]) if tr and abs(tr[0]) >= 0.05 else "nil")
        xp = d.get("mostly_expires")
        vals.append("1" if xp is True or xp == 1 else "nil")      # mostly runs out unsold on your realm
        # the 7-day low and high as whole percents of the price (85 and 130 for 22s and 33s at 26s: on house 114, 7,235
        # items, 66 KB against 88 KB as copper, 2026-11-30)
        lh, price = (lohi or {}).get(iid), round(float(d["price"]))
        vals += ([str(round(lh[0] / price * 100)), str(round(lh[1] / price * 100))] if lh and price > 0
                 else ["nil", "nil"])
        while vals and vals[-1] == "nil":
            vals.pop()
        rows[iid] = ",".join("" if v == "nil" else v for v in vals)
    # (none at all: no date either, so the game uses the region prices the addon came with. Core.lua's ns.UseShippedPrices)
    at = int(at or time.time()) if rows else "nil"
    src = to_lua('tsm' if A.USE_TSM else ('region' if A.FEED_REGION else 'goldfang'))
    feed = 'true' if A.FEED_USED else 'false'
    if as_set:   # (one ruleset's, for render_prices_sets_lua)
        house = str(int(A.HOUSE_ID)) if A.HOUSE_ID else "nil"
        return (f"{{at = {at}, source = {src}, feed = {feed}, house = {house}, prices = " + packed(rows) +
                ", vars = " + render_vars(vars_ or {}) + "}")
    return (PRICES_HEADER +
            "local _, ns = ...\n" + DF.stamp("prices") +
            f"ns.pricesAt = {at}\nns.pricesSource = {src}\nns.pricesFeed = {feed}\n"
            "ns.prices = " + packed(rows) + "\n" + "ns.priceVars = " + render_vars(vars_ or {}) + "\n")


PRICES_HEADER = ("-- Generated by WoWGold (python -m wowgold.addon export). Do not edit; it is overwritten.\n"
                 "-- Every priced item: \"price,realm market,region sale avg,region sold/day,listed here,cheapest here,7-day trend,\n"
                 "-- mostly runs out unsold here (1),7-day low here,7-day high here (both % of the price)\"\n"
                 "-- (one string each, packed ~24 to a string by Pack.lua's ns.Packed: read on demand; empty = unknown)\n")


def render_prices_sets_lua(sets: dict) -> str:
    """Prices.lua with each ruleset's prices ({ruleset: render_prices_lua(..., as_set=True)}, 2026-11-27: each ruleset
    has its own auction houses); the game builds only its own ruleset's (Pack.lua's ns.RulesetSet). (With only
    Normal's, write_prices writes the plain file, as before.)"""
    return (PRICES_HEADER + "-- (one set per ruleset: only the one you're on is built, Pack.lua's ns.RulesetSet)\n"
            "local _, ns = ...\n" + DF.stamp("prices") + "ns.prices = {}\n" +
            "".join(f"ns.RulesetSet(\"prices\", {to_lua(rs)}, function() return {body} end)\n" for rs, body in sets.items()))


def prices_body(con, as_set: bool = False) -> str:
    """Prices.lua's prices for the auction house analytics is set to (render_prices_lua)"""
    from . import opportunities as O
    p = A.current_prices(con)
    try:
        trends = O.price_trends(con)
    except Exception:  # noqa: BLE001  (trends only add a column)
        trends = {}
    try:
        lohi = O.price_lohi(con)
    except Exception:  # noqa: BLE001  (the low and high only add two columns)
        lohi = {}
    try:
        vs = price_vars(con)
    except Exception:  # noqa: BLE001  (each version's price only adds)
        vs = {}
    return render_prices_lua(p, trends, as_set=as_set, lohi=lohi, vars_=vs)


def write_prices(con, dst: Path, sets: dict | None = None) -> Path:
    """Prices.lua: the prices (sets: {ruleset: prices_body(as_set=True)} when there's more than one ruleset, else
    the one analytics is set to) and your posting rules"""
    try:
        from .postrules import rules
        post_rules = rules(con, str(dst.parent))
    except Exception:  # noqa: BLE001  (no TSM profile copy: the panel keeps its own min)
        post_rules = {}
    if sets and len(sets) > 1:
        body = render_prices_sets_lua(sets)
    else:
        body = next(iter(sets.values())) if sets else prices_body(con)
    tmp = dst / "Prices.lua.tmp"
    tmp.write_text(body + render_rules_lua(post_rules), encoding="utf-8")
    os.replace(tmp, dst / "Prices.lua")
    return dst / "Prices.lua"


def write_quests(con, dst: Path, gather=None, guide: bool = True) -> Path | None:
    """Quests.lua: Goldfang's own quest database (wowgold.questdb). gather: the goal character's gathering professions
    (the gold paths count them). guide: the levelling guide's part (GuideData.lua) too (export: when the addon reads
    its format)."""
    from . import questdb as QD
    try:
        priced = {int(i) for i in A.current_prices(con)["item_id"].dropna()}
        value_quest = value_steady = None
        try:   # what each quest pays all in, as the quest route values it (wowgold.questroute)
            from . import mobfarm as MF, questroute as QR
            values, _ = MF._values(con, str(dst.parent))
            v = QR.valuer(con, str(dst.parent), MF.estimate_values(values, str(dst.parent)))
            value_quest = v.quest
            # (and without the auction house, as the release build has it: the levelling route's, so it doesn't move
            # with the prices every run; 2026-11-26)
            value_steady = QR.valuer(con, str(dst.parent), {}).quest
        except Exception:  # noqa: BLE001
            pass
        # both factions always (2026-11-22, the owner: "it should ship with this info"): it was your characters'
        # factions only, so a new character of the other one had no quests or guide until the next run. ~465 KB more
        # after login (5.86 -> 6.32 MB in the dry run)
        from .paths import project_root
        # the route: the release's checked one (2026-12-02, the owner: "why would they rebuild the route, what's the
        # benefit?"): planned here every hour without the play-through to check it, it came out 5 to 9 h slower to 60.
        # Planned here only where the route guard can judge it (the owner's PC) or no route came with the companion
        from . import routeguard as RG
        from .release import shipped_route
        given = None if RG.available() else shipped_route()
        db = QD.build(con, str(dst.parent), priced, value_quest, factions=("H", "A"),
                      route_cache=None if given else project_root() / "work" / "route_cache",   # (built again only on a change)
                      gather=gather, value_steady=value_steady,
                      route_steps=given["steps"] if given else None, not_in_game=given.get("notreal") if given else None)
    except Exception:  # noqa: BLE001  (without it the quest features just say there's no data)
        db = {}
    if not db:
        return None
    # (the levelling guide's part in its own folder, when it's installed: GuideData.lua, 2026-11-29)
    fmt = DF.write_format("quests", DF.reads(dst)["quests"])   # (CurseForge's Stable under an Early companion reads the one before)
    core, guide_part = QD.render_parts(db, int(time.time()), fmt)
    gdir = dst.parent / GUIDE_ADDON
    if not gdir.is_dir() and (dst / "Guide.lua").is_file():
        # (2026-12-05, the review: a Goldfang from before 0.25's split, the guide still inside it, the companion's
        # own update of it off: the split data left its guide empty; it gets everything in Quests.lua, as it reads it)
        core = QD.render(db, int(time.time()), fmt)
    if gdir.is_dir() and guide and not db.get("guide_error"):   # (one that couldn't be built: the guide it has stays)
        gtmp = gdir / "GuideData.lua.tmp"
        gtmp.write_text(guide_part, encoding="utf-8")
        os.replace(gtmp, gdir / "GuideData.lua")
    tmp = dst / "Quests.lua.tmp"
    tmp.write_text(core, encoding="utf-8")
    os.replace(tmp, dst / "Quests.lua")
    if db.get("_route_pending"):   # (the route of before went in: the new one judged in the background, wowgold.routeguard)
        try:
            from . import routeguard
            routeguard.start(db)
        except Exception as e:  # noqa: BLE001  (the kept route stays; the next export tries again)
            try:
                with open(Path(db["_route_pending"]["folder"]) / "guard.log", "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M") + f" not started: {type(e).__name__}: {e}\n")
            except OSError:
                pass
    return dst / "Quests.lua"


def write_migrate(con, dst: Path) -> Path:
    from .pipeline import latest_copy
    tmp = dst / "Migrate.lua.tmp"
    tmp.write_text(render_migrate_lua(latest_copy(con, f"{OLD_ADDON}.lua"), latest_copy(con, f"{ADDON}.lua")),
                   encoding="utf-8")
    os.replace(tmp, dst / "Migrate.lua")
    return dst / "Migrate.lua"


def _feed_for_export(con, cfg: dict, root: Path) -> dict:
    """the price feed downloaded last (pricefeed.fetch, the pipeline's), for the other rulesets' auction houses; {} if
    none"""
    try:
        from . import pricefeed as PF
        from .pipeline import resolve_region
        return PF.load(resolve_region(cfg, con), root)
    except Exception:  # noqa: BLE001  (without it those rulesets get your own AH scans' prices, if any)
        return {}


class priced_for:
    """analytics priced for one ruleset's auction house while in it (2026-11-27: each ruleset has its own auction
    houses). Normal's: as it was set (the pipeline's: your house's Battle.net snapshots, TSM, the feed). Another's: its
    house (data/house.json's rulesets, found by pipeline.resolve_ruleset_houses) from the price feed, without TSM (its
    realm figures are your Normal realm's); with no house found yet, your AH scans on that ruleset and the feed's
    region-wide figures."""

    KEEP = ("RULESET", "HOUSE_ID", "HOUSE_SIDE", "FEED", "FEED_AT", "FEED_REGION", "FEED_HIST", "FEED_HOURS", "USE_TSM", "FEED_USED",
            "FEED_VARS", "FEED_FLIPS")

    def __init__(self, ruleset: str, feed: dict | None):
        self.ruleset, self.feed = ruleset, feed or {}

    def __enter__(self):
        self.kept = {k: getattr(A, k) for k in self.KEEP}
        if self.ruleset == "Normal":
            return self
        from . import pricefeed as PF
        house = A.load_house(self.ruleset)
        h = (self.feed.get("houses") or {}).get(str(house)) or {} if house else {}
        A.RULESET, A.HOUSE_ID, A.USE_TSM = self.ruleset, house, False
        from .pipeline import _house_side
        A.HOUSE_SIDE = _house_side(house, self.feed, noted=False) if house else None
        A.FEED = PF.rows_for(self.feed, house) if house else {}
        A.FEED_HIST = PF.hist_for(self.feed, house) if house else {}
        A.FEED_HOURS = PF.hours_for(self.feed, house) if house else None
        A.FEED_VARS = PF.vars_for(self.feed, house) if house else {}
        A.FEED_FLIPS = PF.flips_for(self.feed, house) if house else {}
        A.FEED_AT = int(h.get("at") or self.feed.get("at") or 0)
        A.FEED_REGION = PF.region_rows(self.feed) if self.feed else {}
        return self

    def __exit__(self, *exc):
        for k, v in self.kept.items():
            setattr(A, k, v)
        return False


def lockout_plan() -> dict | None:
    """the raid lockout's price pattern for the addon (pricefeed.lockout: measured across the region's houses), from
    the feed: {resetDay, weeks, items = pricefeed.lockout_line}, or None when no item has one yet"""
    from .pricefeed import lockout_line
    lo = getattr(A, "FEED_LOCKOUT", None) or {}
    if not lo.get("items"):
        return None
    return {"resetDay": lo["resetDay"], "weeks": lo["weeks"],
            "items": lockout_line(lo["items"])}


FAILED: list[str] = []   # what the last export couldn't work out, for the log (failed_parts)


def failed_parts(sets: dict) -> list[str]:
    """What a plan is missing because working it out failed, one line each, with how many characters (never their names:
    a problem report may carry the log). 2026-12-22, the product review: in a test player's data every character's
    plan had failed, the pages were only empty, and the log said nothing"""
    seen: dict[str, int] = {}
    for data in sets.values():
        plan = (data or {}).get("plan") or {}
        for key, part in plan.items():
            if not isinstance(part, dict):
                continue
            if part.get("error"):
                seen[f"{key}: {part['error']}"] = seen.get(f"{key}: {part['error']}", 0) + 1
            elif key in ("advice", "questRoute", "goalIdeasSets"):
                for who, p in part.items():
                    if isinstance(p, dict) and not (key == "goalIdeasSets" and who == "Normal"):   # (goalIdeas, above)
                        goal = p.get("goal")
                        route = goal.get("routeError") if isinstance(goal, dict) else None   # (the goal's route, kept apart from its options)
                        for why in ([p["error"]] if p.get("error") else []) + ([f"route: {route}"] if route else []) + list(p.get("failed") or []):
                            seen[f"{key}: {why}"] = seen.get(f"{key}: {why}", 0) + 1
    return [what + (f" ({n} characters)" if n > 1 else "") for what, n in sorted(seen.items())]


def export(root: Path, cfg: dict, con=None) -> Path | None:
    """con: the pipeline's (2026-12-08: a second connection of its own read the database while the pipeline held one);
    else one opened here, with the schema migrations, as the pipeline opens it"""
    dst = addon_dir(cfg)
    if not dst.is_dir():
        return None
    if con is None:
        from .db import connect
        con = connect(root / cfg["db_path"])
    with A.run_cache():
        return _export(root, cfg, con, dst)


def _export(root: Path, cfg: dict, con, dst: Path) -> Path:
    from .pipeline import latest_copy
    chars = known_characters(con, str(dst.parent))   # newest DataStore copy, with missing profession ranks from earlier ones
    goals = current_goals(con, cfg)   # (2026-11-27: one per ruleset; Normal's is also every ruleset's fallback)
    # each ruleset's plan and prices from its own auction house (2026-11-27, the owner: "now do the PvP auction house
    # prices"); Normal's as the pipeline set them up, the others' from the price feed (priced_for)
    from . import rulesets as RS
    rulesets = [RS.NORMAL] + sorted(set(RS.by_character(con).values()) - {RS.NORMAL})
    feed = _feed_for_export(con, cfg, root) if len(rulesets) > 1 else {}
    # what merchants charge now where the recipe data's price is out of date (wowgold.vendorcheck, 2026-12-15): every
    # vendor price below uses it, and the Flips page lists the changes
    from . import vendorcheck
    try:
        A.VENDOR_SEEN, vchanged = vendorcheck.from_save(_save_file(con), str(dst.parent))
        A.VENDOR_STOCK = vendorcheck.stock_from_save(_save_file(con))
    except Exception:  # noqa: BLE001  (the check only adds)
        A.VENDOR_SEEN, A.VENDOR_STOCK, vchanged = {}, {}, []
    sets, price_sets = {}, {}
    for rs in rulesets:
        with priced_for(rs, feed):
            # (only that ruleset's characters when there's more than one: wowgold.rulesets.keeper)
            sets[rs] = build_data(con, str(dst.parent), chars, float(cfg.get("plan_market_share", 0.05)), goals["Normal"], goals,
                                  ruleset=rs if len(rulesets) > 1 else None)
            price_sets[rs] = prices_body(con, as_set=len(rulesets) > 1)
            if vchanged and isinstance(sets[rs].get("plan"), dict):
                sets[rs]["plan"]["vendorChanged"] = vendorcheck.shown(vchanged)
    # only what the addon there can read, and never an older route over a newer addon's (2026-12-07: the addon also
    # comes from CurseForge, so it can be newer or older than this companion; wowgold.dataformat). What isn't written
    # stays as it is: the addon falls back to the quest data it shipped with. Status.lua says so (write_status)
    FAILED[:] = failed_parts(sets)
    m = DF.plan(dst)
    save_match(root, m)
    now_set, now_char = playing_now(con, sets)
    write_plan_now(root, now_set, on_foot(con), now_char)
    write_your_week(root, con, now_set)
    if "data" in m["write"]:
        tmp = dst / "Data.lua.tmp"
        tmp.write_text(render_data_sets_lua(sets), encoding="utf-8")
        os.replace(tmp, dst / "Data.lua")
    write_migrate(con, dst)
    if "prices" in m["write"]:
        write_prices(con, dst, price_sets)
    if "quests" in m["write"]:
        write_quests(con, dst, goal_gathering(con, chars, current_goal(con, cfg)), guide="guide" in m["write"])
    return dst / "Data.lua"


def on_foot(con) -> set:
    """The characters the game has seen at no riding (GoldfangDB.travel's `rides`, Common.lua's ns.CanRide), but for those
    whose class quest gives it: from 40 their next mount is the first one (Gold.lua's ns.RidingDue)"""
    from .goldmethods import quest_rides
    try:
        from .luasv import load_savedvariables
        travel = (load_savedvariables(_save_file(con)).get("GoldfangDB") or {}).get("travel") or {}
        cls = dict(con.execute("SELECT character, class FROM addon_characters"))
    except Exception:  # noqa: BLE001  (no save file, or an older database: nobody known to walk)
        return set()
    return {c for c, t in travel.items() if isinstance(t, dict) and not t.get("rides") and cls.get(c) and not quest_rides(cls[c], 40)}


def mounts_bought(con) -> dict:
    """{character: 60 or 40}: the mount the game has seen it ride (GoldfangDB.travel's `epic` and `rides`: ns.HasEpic)"""
    try:
        from .luasv import load_savedvariables
        travel = (load_savedvariables(_save_file(con)).get("GoldfangDB") or {}).get("travel") or {}
    except Exception:  # noqa: BLE001  (no save file: nobody seen riding)
        return {}
    return {c: 60 if t.get("epic") else 40 for c, t in travel.items() if isinstance(t, dict) and (t.get("epic") or t.get("rides"))}


def goal_bought(goal: dict | None, owner: str | None, mounts: dict) -> bool:
    """A goal for a mount its owner has bought: reached, whatever gold is left (Common.lua's ns.GoalBought. 2026-12-24, the
    play review: with the epic mount bought, the plan saved for it again and the other characters mailed their gold to it)"""
    g = goal or {}
    level = g.get("level") if "goalLevel" not in g else g["goalLevel"]
    return bool((g.get("class_quest") or g.get("classQuest") or "mount" in str(g.get("name") or "").lower())
                and level in (40, 60) and mounts.get(owner, 0) >= level)


PLAYED_SECS = 60   # out in the world in a session: played, not a bank character fetching its mail


def playing_now(con, sets: dict) -> tuple[dict, str | None]:
    """(the plan of the ruleset you're playing on, the character you last played out in the world), for the companion's
    window, the tray and Your week (2026-12-26, the owner: "this shows my plan for my pve char and not my pvp char which
    I've been playing more recently": they always took Normal's). With nobody out in the world yet, the ruleset of the
    last one logged in and no character; Normal's before any play is recorded"""
    from . import rulesets as RS
    known = RS.by_character(con)
    of = lambda c: sets.get(RS.of(con, c, known)) or {}   # noqa: E731
    here = lambda c: c in ((of(c).get("plan") or {}).get("advice") or {})   # noqa: E731  (not one forgotten in game)
    try:
        rows = con.execute("SELECT character, MAX(start), MAX(CASE WHEN field_seconds >= ? THEN start END) "
                           "FROM addon_sessions GROUP BY character", (PLAYED_SECS,)).fetchall()
    except Exception:  # noqa: BLE001  (an older database)
        rows = []
    out = max((r for r in rows if r[2] and here(r[0])), key=lambda r: r[2], default=None)
    if out:
        return of(out[0]), out[0]
    seen = max((r for r in rows if here(r[0])), key=lambda r: r[1], default=None)
    return (of(seen[0]) if seen else sets.get(RS.NORMAL) or next(iter(sets.values()), {})), None


def plan_now(data: dict, walkers=(), played: str | None = None) -> dict | None:
    """Your plan now, for the companion's window (2026-12-19, the owner approved: "best gold an hour, flips waiting,
    mount in hours"): the goal's character (its owner), the best way to make gold the plan has for it (the option with
    the most gold an hour that it says to do or consider; played: that character's instead, the goal still its owner's), how many flips are waiting, and the hours to the goal's gold
    at the gold an hour you make out in the world (none when that isn't measured yet). Amounts in copper"""
    plan = (data or {}).get("plan") or {}
    adv = {c: a for c, a in (plan.get("advice") or {}).items() if isinstance(a, dict) and a.get("goal")}
    if not adv:
        return None
    owner = next((c for c, a in adv.items() if a["goal"].get("owner") == c), None) or next(iter(adv))
    char = played if played in adv else owner
    g = adv[owner]["goal"]
    # (40 or over and still on foot: riding first, as the game's page has it. 2026-12-23, the advice review: "Epic mount at
    # 60, 894g to go" here beside "16g of 100g for riding" there)
    if owner in walkers and EPIC_DEFAULT_FROM <= (g.get("level") or 0) and (g.get("goalLevel") or 0) > 40:
        from .alts import MOUNT_COST
        g = {"name": "Riding and your first mount", "target": MOUNT_COST, "total": g.get("gold") or 0, "rate": g.get("rate"), "level": g["level"]}
    need = 0 if g.get("bought") else max(0, int((g.get("target") or 0) - (g.get("total") or 0)))
    rate = g.get("rate") or 0
    # (what you'll have by the goal's level at your pace, as the game says it: "104g to go, about 123 hours" here, with
    # level 40 ~47 hours off and "41g short" in the game. 2026-12-23, the advice review)
    timed = need and g.get("projected") is not None and (g.get("goalLevel") or 0) > (g.get("level") or 0)
    opts = [o for o in adv[char].get("options") or [] if o.get("verdict") in ("do", "consider") and (o.get("gph") or 0) > 0]
    # (and the mob farms the game's "Worth grinding" goes by: ns.BestFarm)
    mf = (plan.get("mobFarms") or {}).get(char)
    for x in [*(mf.get("measured") or []), *(mf.get("try") or [])] if isinstance(mf, dict) else []:
        if (x.get("gph") or 0) > 0 and not (x.get("market") or {}).get("saturated"):
            opts.append({"title": f"Farm {x.get('name')}" + (f" in {x['zone']}" if x.get("zone") else ""), "gph": x["gph"]})
    best = max(opts, key=lambda o: o["gph"]) if opts else None
    name = g.get("name") if char == owner or not g.get("name") else f"{g['name']} for {owner}"
    return {"char": char, "goal": name, "need": need, "ready": need == 0, **({"bought": True} if g.get("bought") else {}), "training": int(g.get("training") or 0),
            "hours": round(need / rate, 1) if need and rate > 0 and not timed else None,
            **({"level": int(g["goalLevel"]), "short": max(0, int((g.get("target") or 0) - g["projected"]))} if timed else {}),
            "best": {"title": best["title"], "gph": int(best["gph"])} if best else None,
            "flips": len((plan.get("flips") or {}).get("list") or []), "at": int(time.time())}


COMPARE_SHOW_PLAYERS = 10   # Your week's "beside your level band" only with this many players in the band's spread


def your_week(con, data: dict, now: int | None = None) -> dict | None:
    """Your week, for the companion's window (2026-12-19, the owner: "yes build the Your week section"): from this PC's
    own records, so it shows with sharing off too (the companion review): gold earned out in the world (share.week_stats:
    field money and loot at its auction house price, never market or mail money), hours out in the world, quests turned
    in and auction gold in the last 7 days, the same gold for each of the last 14 days, and where your gold an hour sits
    in your level band (plan.compare, published from what players share) when the band has COMPARE_SHOW_PLAYERS+ players.
    None before any play is recorded. Amounts in copper"""
    from . import share as S
    now = int(now or time.time())
    week = now - S.WEEK_SECS
    price = S._loot_prices(con)
    stats = S.week_stats(con, now=now, price=price)
    one = lambda q, *a: (con.execute(q, a).fetchone() or [0])[0] or 0   # noqa: E731
    try:
        takings = A.sale_takings(con)   # (without the deposits handed back: 2026-12-22, the product review)
        auctions = int(sum(takings(i, q, m) for i, q, m in con.execute(
            "SELECT item_id, qty, money FROM addon_outcomes WHERE result='sold' AND money > 0 AND t >= ?", (week,))))
    except Exception:  # noqa: BLE001  (an older database)
        auctions = 0
    quests = int(one("SELECT COUNT(*) FROM addon_quests WHERE t >= ?", week))
    # (oldest first, today so far last; loot after midnight goes with its session's day, as the ranked days count it)
    days = [{"day": start, "earned": int(sum(v["earned"] for v in st.values()))}
            for _, start, _, st in S.days_earned(con, 14, now, price)]
    if not stats and not quests and not auctions and not any(x["earned"] for x in days):
        return None
    earned = sum(v["earned"] for v in stats.values())
    hours = sum(v["hours"] for v in stats.values())
    cmp = {c: v for c, v in ((data or {}).get("plan") or {}).get("compare", {}).items()
           if isinstance(v, dict) and (v.get("players") or 0) >= COMPARE_SHOW_PLAYERS}
    top = max(cmp.items(), key=lambda kv: kv[1].get("hours") or 0) if cmp else None
    return {"earned": int(earned), "hours": round(hours, 1), "gph": int(earned / hours) if hours >= 0.25 else None,
            "quests": quests, "auctions": auctions, "days": days,
            "compare": {"char": top[0], "band": top[1]["band"], "pct": int(top[1]["pct"]), "players": int(top[1]["players"]),
                        "gph": int(top[1]["gph"])} if top else None, "at": now}


def write_your_week(root: Path, con, data: dict) -> None:
    try:
        w = your_week(con, data)
    except Exception:  # noqa: BLE001  (the window's summary only adds)
        w = None
    out = root / "work" / "your_week.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(w), encoding="utf-8")


def write_plan_now(root: Path, data: dict, walkers=(), played: str | None = None) -> None:
    try:
        p = plan_now(data, walkers, played)
    except Exception:  # noqa: BLE001  (the window's summary only adds)
        p = None
    out = root / "work" / "plan_now.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(p), encoding="utf-8")


GATHERING = ("Mining", "Herbalism", "Skinning")


def goal_gathering(con, chars: dict, goal: dict) -> list:
    """The gathering professions of the character the goal is for (the mount money): the gold paths' routes count them
    (2026-11-24, the owner: "yes do both": the companion counting your gathering in the gold route)"""
    from .advisor import goal_character
    try:
        who = goal_character(con, goal)
    except Exception:  # noqa: BLE001
        return []
    return sorted(p for p in (chars.get(who) or {}) if p in GATHERING)


def main(argv=None) -> int:
    from .pipeline import load_config
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["install", "export"])
    a = ap.parse_args(argv)
    root = project_root()
    cfg = load_config(root)
    if a.command == "install":
        print("installed to", install(root, cfg))
    out = export(root, cfg)
    print("data written to", out if out else "(addon not installed; run `python -m wowgold.addon install`)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
