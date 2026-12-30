"""Write addon/Goldfang/CraftData.lua: the crafting recipes the addon's own climb planner (CraftPlan.lua) works from, for
players without the companion (2026-12-29, the owner: "yes start on the profession plans without the companion").

    python tools/craft_data.py --addons=<the game's AddOns folder>

From the recipe data tables CREDITS.md names (data/skillup, the repository's own copy), and the vendors who sell a recipe
(opportunities.recipe_vendors: Classic's vendor table and where the quest data has them stand). Without those two at
hand the file is left as it is.

Only recipes a player can count on getting: taught by the profession itself, by a trainer, by a vendor, or by a recipe
item that sells on the auction house (the release's price snapshot). The rest would be half as much again, never used.

Packed, for the memory: numbers in base 90, a fixed number of characters each (`num`), one text a profession. A recipe:
  spell 4, item made 3, a vendor's price for one 3, kind 1, how many 1, orange 2, yellow, green and gray each as points past the
  one before 1, [cooldown in hours 2], [trainer: fee 3, skill 2, sides 1], [recipe item: item 3, skill 2, a vendor's price 3, side 1, vendors for the
  Horde 2, for the Alliance 2, always has it 1], reagents 1, then each its place in `items` 2 and how many 1.
kind: 1 a trainer teaches it, 2 a recipe item does, 4 it has a cooldown, 8 it's a transmute (they share one), 16 one of its
  counts or skill steps is 90 or more, so all of those take 2 characters, 32 nobody to learn it from that can be counted on
  (it's there for who knows it already, when what it makes sells every day).
`drops`: what Cooking uses that mobs drop (profplan.drop_sources: ordinary mobs, one kill in twenty or better): item 3, how
many mobs 1, each mob's id 3, the lowest level first.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "addon" / "Goldfang" / "CraftData.lua"
TRAINERS = ROOT / "tests" / "fixtures" / "craft_trainers.json"   # (who teaches these: test_craft_plan_alone's comparison)
PRICES = ROOT / "release-data" / "PricesShipped.lua"
BASE = 90
PROFS = ("Alchemy", "Blacksmithing", "Cooking", "Enchanting", "Engineering", "First Aid", "Leatherworking", "Mining",
         "Tailoring")


def num(n: int, width: int) -> str:
    """n in base 90, `width` characters: "#" up to "~", without the backslash and "]" (they'd end or change the text)"""
    n = int(n)
    if not 0 <= n < BASE ** width:
        raise ValueError(f"{n} doesn't fit in {width}")
    out = ""
    for _ in range(width):
        n, d = divmod(n, BASE)
        c = d + 35
        out = chr(c + 2 if c >= 92 else c) + out
    return out


def tables() -> tuple[dict, dict]:
    """the repository's own copy, whatever's installed here"""
    from wowgold import skillup as SK
    out: dict = {}
    for f in sorted((ROOT / "data" / "skillup").glob("*.lua.gz")):
        out.update(SK.load_tables(f))
    SK._orange_from_trainer(out)
    SK._rank_levels(out)
    return out, SK.recipes(out)


def vendors(con, addons: str | None):
    """f(recipe item) -> {"H": (places, always), "A": ...}, recipe_vendors' for each side"""
    from wowgold import opportunities as O
    by = {s: O.recipe_vendors(con, addons, s) for s in ("H", "A")}
    return lambda item: {s: by[s](item) for s in by}


def place_text(places: list) -> str:
    return ";".join(f"{p['map']},{p['x']:g},{p['y']:g},{p.get('lvl') or ''},{p.get('who') or ''}" for p in places)


def build(T: dict, R: dict, ask, npcs: dict, on_ah: set, drops: dict, sells: set) -> dict:
    """{texts: {profession: packed}, items: packed, places: [text], ranks: {profession: text}, inside: {spell: who}}"""
    from wowgold import analytics as A, profplan as P, skillup as SK
    lines = {v: k for k, v in SK.SKILL_LINES.items()}
    th = T["Thresholds"]
    fees = {int(k): v for k, v in T["TrainerFees"].items()}
    scrolls = {int(k): v for k, v in T["RecipeScrolls"].items()}
    sides = {int(k): v for k, v in (T.get("VendorPatternSides") or {}).items()}
    buy = {int(k): int(v) for k, v in T["VendorPrices"].items() if int(k) not in A.NOT_SOLD_BY_VENDORS}
    sell = {int(k): int(v) for k, v in T["ItemSellPrices"].items()}
    who = {int(k): [int(n) for n in v] for k, v in SK._rows(T["TrainerSets"])}
    taught = {int(k): who.get(int(v)) or [] for k, v in SK._rows(T["RecipeTrainerSets"])}
    items: dict[int, int] = {}
    places: dict[str, int] = {"": 0}
    inside: dict[int, str] = {}
    texts, ranks = {}, {}

    def trainer(sp):
        """(sides that can be taught it: 1 Horde, 2 Alliance; 4 and 8: only away from its cities), as _plan's teachers()"""
        from wowgold.opportunities import CITIES
        bits, ids = 0, taught.get(sp)
        if not ids:
            return 3 if fees[sp][0] else 0   # (nobody listed: only counted on when it has a fee)
        for s, can, away in (("H", 1, 4), ("A", 2, 8)):
            at = {npcs[n]["map"] for n in ids if n in npcs and npcs[n]["side"] in (s, "B")}
            if at:
                bits |= can | (0 if at & CITIES[s] else away)
        gone = next((n for n in ids if n not in npcs), None)
        if gone is not None and bits & 3 != 3:
            inside[sp] = P.FEW_CAN_REACH.get(gone, ("",))[0]
        return bits

    for prof in PROFS:
        line, out = lines[prof], []
        free = P.free_spells(T, R, line)
        for sp, r in sorted(R.items()):
            t = th.get(sp)
            if r["skill_line"] != line or not r["output"] or not t or len(t) < 4 or not r["reagents"]:
                continue
            kind, how = 0, ""
            sc = scrolls.get(sp)
            if sp in free:
                pass
            else:
                bits = trainer(sp) if sp in fees else 0
                if sp in fees:
                    kind |= 1
                    how += num(max(1, fees[sp][0]), 3) + num(fees[sp][1] or 1, 2) + num(bits, 1)
                if sc and len(sc) >= 2 and bits & 3 != 3:
                    it = int(sc[0])
                    if buy.get(it) or it in on_ah:
                        v = ask(it) if buy.get(it) else {}
                        ref, always = [], 0
                        for n, s in enumerate(("H", "A")):
                            at, al = v.get(s) or ([], None)
                            ref.append(num(places.setdefault(place_text(at), len(places)), 2))
                            always += {None: 0, False: 1, True: 2}[al] * (3 ** n)
                        kind |= 2
                        how += num(it, 3) + num(sc[1] or 1, 2) + num(buy.get(it) or 0, 3) + num({"H": 1, "A": 2}.get(sides.get(it), 0), 1) \
                            + "".join(ref) + num(always, 1)
                if not kind & 2 and (not kind or not bits & 3) and sp not in inside:
                    if int(r["output"][0]) not in sells:
                        continue
                    kind, how = 32, ""   # (nobody to count on: only for who knows it already, for the crafts to sell)
            cd = r.get("cooldown") or 0
            if cd > P.COOLDOWN_MAX:
                kind |= 4
                how = num(max(1, round(cd / 3600)), 2) + how
            if sp in SK.TRANSMUTES:
                kind |= 8
            item, q = r["output"]
            steps = [t[n + 1] - t[n] for n in range(3)]
            w = 2 if max(q, *steps, *(n for _, n in r["reagents"])) >= BASE else 1
            kind |= 16 if w == 2 else 0
            out.append(num(sp, 4) + num(item, 3) + num(sell.get(item) or 0, 3) + num(kind, 1) + num(q, w) + num(t[0], 2)
                       + "".join(num(x, w) for x in steps) + how + num(len(r["reagents"]), 1)
                       + "".join(num(items.setdefault(int(i), len(items) + 1), 2) + num(n, w) for i, n in r["reagents"]))
        texts[prof] = "".join(out)
        rows = []
        for s in ("H", "A"):
            rows.append(";".join(",".join(str(x if x is not None else "") for x in r) for r in P.rank_list(T, line, s)))
        ranks[prof] = rows[0] + "|" + (rows[1] if rows[1] != rows[0] else "=")   # (the Horde's, then the Alliance's)
    kept = {i: sorted(rows, key=lambda x: (x["min"], x["npc"]))[:BASE - 1] for i, rows in sorted(drops.items()) if i in items}
    return {"drops": "".join(num(i, 3) + num(len(rows), 1) + "".join(num(x["npc"], 3) for x in rows) for i, rows in kept.items()),
            "texts": texts, "ranks": ranks, "places": sorted(places, key=places.get), "inside": inside,
            "items": "".join(num(i, 3) + num(buy.get(i) or 0, 3) + num(sell.get(i) or 0, 3) for i in items)}


def render(d: dict) -> str:
    out = ["-- The crafting recipes CraftPlan.lua plans a climb from without the companion, packed (its reader is there).",
           "-- Generated: tools/craft_data.py. Don't edit.", "local _, ns = ...", "ns.craftData = {", "\trecipes = {"]
    out += [f"\t\t[{p!r}] = [[{t}]],".replace("'", '"', 2) for p, t in d["texts"].items()]
    out += ["\t},", f"\titems = [[{d['items']}]],", "\tranks = {"]
    out += [f"\t\t[{p!r}] = \"{t}\",".replace("'", '"', 2) for p, t in d["ranks"].items()]
    # (Lua drops a newline right after [[, and the first place is the empty one)
    out += ["\t},", "\tplaces = [[\n" + "\n".join(d["places"]) + "\n]],"]
    out.append(f"\tdrops = [[{d['drops']}]],")
    out += ["\tinside = { " + ", ".join(f'[{k}] = "{v}"' for k, v in sorted(d["inside"].items())) + " },", "}", ""]
    return "\n".join(out)


def sold_daily() -> set:
    """what the region buys one or more of a day, as the release's prices have it: what the crafts to sell can be"""
    from wowgold import pricesnapshot as PS
    return {int(i) for i, (_, _, d) in PS.read(PRICES).items() if (d or 0) >= 1}


def on_the_ah() -> set:
    from wowgold import pricesnapshot as PS
    return set(PS.read(PRICES)) if PRICES.is_file() else set()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "wowgold.sqlite"), help="a companion database with Classic's vendor table")
    ap.add_argument("--addons", help="the AddOns folder with the quest data")
    a = ap.parse_args(argv)
    from wowgold import gamedata as G
    npcs = G.npcs(a.addons) if a.addons else {}
    if not npcs or not Path(a.db).is_file():
        print("needs --addons (the quest data's folder) and a companion database: CraftData.lua left as it is")
        return 1
    con = sqlite3.connect(f"file:{Path(a.db).as_posix()}?mode=ro", uri=True)
    T, R = tables()
    from wowgold import profplan as P
    looted = {int(k) for k in T.get("LootedFrom") or {}}
    meats = {int(i) for r in R.values() if r.get("profession") == "Cooking" for i, _ in r["reagents"]} & looted
    d = build(T, R, vendors(con, a.addons), npcs, on_the_ah(), P.drop_sources(a.addons, sorted(meats), con), sold_daily())
    text = render(d)
    if re.search(r"[^\x09\x0a\x20-\x7e]", text):
        raise SystemExit("not plain text: " + repr(re.findall(r".{20}[^\x09\x0a\x20-\x7e]", text)[:3]))
    OUT.write_text(text, encoding="utf-8", newline="\n")
    from wowgold import skillup as SK
    teach = sorted({int(n) for _, v in SK._rows(T["TrainerSets"]) for n in v} & set(npcs))
    TRAINERS.write_text("{" + ",\n".join(f'"{n}": ["{npcs[n]["side"]}", {npcs[n]["map"]}]' for n in teach) + "}\n", encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size:,} bytes; " + ", ".join(f"{p} {len(t):,}" for p, t in d["texts"].items())
          + f"; items {len(d['items']):,}, places {sum(map(len, d['places'])):,} in {len(d['places'])}, inside {d['inside']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
