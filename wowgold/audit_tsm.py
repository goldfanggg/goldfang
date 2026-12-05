"""Audit a TSM profile (groups + operations + custom sources) against WoW Forever.

Read-only. Usage:
    python -m wowgold.audit_tsm --sv <copied TradeSkillMaster.lua> --profile "<profile name>" \
        --appdata <copied AppData.lua> --addons "<_forever_>/Interface/AddOns" --out docs/audit
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
from pathlib import Path

from .apphelper import load_appdata, price_sources
from .forever_items import ForeverItemIndex, item_id
from .luasv import load_savedvariables
from .tsm_price import ANY, INVALID, MAYBE, Evaluator, PriceStringError, parse, referenced_sources

# Price-string fields per operation module (TSM 4.15).
PRICE_FIELDS = {
    "Auctioning": ["minPrice", "normalPrice", "maxPrice", "undercut", "postCap", "cancelRepostThreshold", "stackSize", "keepQuantity", "maxExpires"],
    "Crafting": ["minProfit", "craftPriceMethod", "minRestock", "maxRestock"],
    "Shopping": ["maxPrice", "restockQuantity"],
    "Sniper": ["belowPrice"],
    "Vendoring": ["vsMarketValue", "vsMaxMarketValue", "vsDestroyValue", "vsMaxDestroyValue", "keepQty", "restockQty", "sellAfterExpired"],
    "Warehousing": ["moveQuantity", "keepBagQuantity", "keepBankQuantity", "restockQuantity", "stackSize"],
    "Mailing": ["keepQty", "maxQtyEnabled"],
}
KEY_FIELDS = {("Auctioning", "minPrice"), ("Auctioning", "normalPrice"), ("Auctioning", "maxPrice"),
              ("Crafting", "minProfit"), ("Crafting", "craftPriceMethod"), ("Shopping", "maxPrice"), ("Sniper", "belowPrice")}

APPHELPER_SOURCES = {"dbmarket", "dbminbuyout", "dbrecent", "dbhistorical", "dbnumauctions",
                     "dbregionmarketavg", "dbregionhistorical", "dbregionsaleavg", "dbregionsalerate", "dbregionsoldperday"}
ALT_SOURCES = {"dbaltmarket", "dbaltminbuyout", "dbaltrecent", "dbalthistorical", "dbaltnumauctions"}
ACCOUNTING = {"avgsell", "maxsell", "minsell", "avgbuy", "smartavgbuy", "maxbuy", "minbuy", "numexpires", "salerate"}
ITEMINFO = {"itemquality", "itemlevel", "requiredlevel", "maxstack"}
VOLATILE = {"crafting", "matprice", "destroy", "vendorbuy", "convert"}
OPERATION_SOURCES = {"auctioningopmin": ("Auctioning", "minPrice"), "auctioningopmax": ("Auctioning", "maxPrice"),
                     "auctioningopnormal": ("Auctioning", "normalPrice"), "shoppingopmax": ("Shopping", "maxPrice"),
                     "sniperopmax": ("Sniper", "belowPrice")}
# External sources only register when their addon is installed+enabled on the Forever client.
EXTERNAL = {"atrvalue": "Auctionator", "aucappraiser": "Auc-Advanced", "aucminbuyout": "Auc-Advanced",
            "aucmarket": "Auc-Advanced", "oerealm": "OribosExchange", "oeregion": "OribosExchange",
            "ahdbminbuyout": "AuctionDB", "ahdbminbid": "AuctionDB"}
FOREVER_SOURCES = (APPHELPER_SOURCES | ALT_SOURCES | ACCOUNTING | ITEMINFO | VOLATILE | set(OPERATION_SOURCES)
                   | {"vendorsell", "numinventory"})


def _names(entry) -> list[str]:
    if isinstance(entry, list):
        return [x for x in entry if isinstance(x, str)]
    if isinstance(entry, dict):
        return [entry[k] for k in sorted(k for k in entry if isinstance(k, int))]
    return []


class Profile:
    def __init__(self, db: dict, name: str):
        self.name = name
        self.ops = db[f"p@{name}@userData@operations"]
        self.groups = db[f"p@{name}@userData@groups"]
        self.items = db[f"p@{name}@userData@items"]
        self.custom = db.get("g@ @userData@customPriceSources", {}) or {}
        self.globals = {k.split("@", 3)[3] if k.count("@") >= 3 else k: v for k, v in db.items()
                        if isinstance(k, str) and k.startswith("g@ @") and isinstance(v, str)}

    def group_ops(self, group: str, module: str) -> list[str]:
        g = group
        while True:
            names = _names(self.groups.get(g, {}).get(module))
            if names:
                return names
            if "`" not in g:
                return []
            g = g.rsplit("`", 1)[0]

    def op_field(self, module: str, op_name: str, fld: str, depth=0):
        op = self.ops.get(module, {}).get(op_name)
        if op is None:
            return None
        rel = (op.get("relationships") or {}).get(fld)
        if rel and depth < 10 and rel in self.ops.get(module, {}):
            return self.op_field(module, rel, fld, depth + 1)
        return op.get(fld)


def build_source_fn(prices, item_index: ForeverItemIndex, vendor_sell: dict[int, int], installed: set[str], profile: Profile, evaluator_ref):
    def fn(name: str, item: str):
        if name in APPHELPER_SOURCES:
            return float(prices.get(name, {}).get(item, INVALID)) if item in prices.get(name, {}) else INVALID
        iid = item_id(item)
        exists = iid is not None and item_index.exists(iid)
        if name in ITEMINFO:
            return ANY if exists else INVALID
        if name == "vendorsell":
            v = vendor_sell.get(iid)
            return float(v) if v else (MAYBE if exists else INVALID)
        if name == "numinventory":
            return ANY
        if name in VOLATILE:
            return MAYBE if exists else INVALID
        if name in ACCOUNTING or name in ALT_SOURCES:
            return INVALID  # no Forever TSM accounting / alt-realm data yet
        if name in OPERATION_SOURCES:
            module, fld = OPERATION_SOURCES[name]
            group = profile.items.get(item) or profile.items.get(f"i:{iid}")
            names = profile.group_ops(group, module) if group else []
            if not names:
                return INVALID
            s = profile.op_field(module, names[0], fld)
            return evaluator_ref[0].evaluate(str(s), item) if s is not None else INVALID
        if name in EXTERNAL:
            return MAYBE if EXTERNAL[name] in installed else INVALID
        return INVALID
    return fn


def classify_identifiers(text: str, custom: set[str], installed: set[str]):
    """Static check: returns (parse_error, unknown_sources, not_registered_sources, empty_sources)."""
    try:
        node = parse(text)
    except PriceStringError as e:
        return str(e), set(), set(), set()
    refs = referenced_sources(node)
    unknown = {r for r in refs if r not in FOREVER_SOURCES and r not in EXTERNAL and r not in custom}
    not_registered = {r for r in refs if r in EXTERNAL and EXTERNAL[r] not in installed}
    empty = {r for r in refs if r in ACCOUNTING or r in ALT_SOURCES}
    return None, unknown, not_registered, empty


def run(sv_path: Path, profile_name: str, appdata: Path, addons: Path, out_dir: Path, realm: str, region: str,
        vendor_sv: Path | None):
    db = load_savedvariables(sv_path)["TradeSkillMasterDB"]
    prof = Profile(db, profile_name)
    blocks = load_appdata(appdata)
    raw = price_sources(blocks, realm, region)
    prices = {k.lower(): v for k, v in raw.items()}
    ah_items = set().union(*(set(v) for v in raw.values()))
    index = ForeverItemIndex.build(addons, ah_items)
    installed = {p.name for p in addons.iterdir() if p.is_dir()}
    vendor_sell: dict[int, int] = {}
    if vendor_sv and vendor_sv.exists():
        ai = load_savedvariables(vendor_sv).get("AuctionInsightsDB", {})
        vendor_sell = {int(k): int(v) for k, v in (ai.get("vendor") or {}).items()}

    ev_ref = [None]
    ev = Evaluator(build_source_fn(prices, index, vendor_sell, installed, prof, ev_ref), prof.custom)
    ev_ref[0] = ev
    custom_names = {k.lower() for k in prof.custom}

    # ---------------- (a) price strings: static
    static_rows = []
    def check(where, text):
        err, unknown, notreg, empty = classify_identifiers(str(text), custom_names, installed)
        if err or unknown or notreg or empty:
            static_rows.append({"where": where, "parse_error": err or "", "unknown_sources": ",".join(sorted(unknown)),
                                "addon_not_installed": ",".join(sorted(notreg)), "empty_on_forever": ",".join(sorted(empty)),
                                "text": str(text)[:400]})
    for name, text in prof.custom.items():
        check(f"customSource:{name}", text)
    for key, text in prof.globals.items():
        if any(s in key.lower() for s in ("pricesource", "pricemethod", "costmethod", "pctsource", "alertsource", "marketvalue", "deaboveprice", "destroyvaluesource")):
            check(f"setting:{key}", text)
    for module, ops in prof.ops.items():
        for op_name, op in ops.items():
            for fld in PRICE_FIELDS.get(module, []):
                if fld in op and isinstance(op[fld], str) and not (op.get("relationships") or {}).get(fld):
                    check(f"{module}:{op_name}:{fld}", op[fld])

    # ---------------- (a) price strings: evaluated over the items each operation applies to
    items_by_group = collections.defaultdict(list)
    for it, grp in prof.items.items():
        items_by_group[grp].append(it)
    eval_stats = collections.defaultdict(collections.Counter)  # (module, op, field) -> outcome counts
    examples = {}
    for grp, its in items_by_group.items():
        for module in ("Auctioning", "Crafting", "Shopping", "Sniper"):
            if module == "Crafting" and "`Crafted" not in grp:
                continue
            for op_name in prof.group_ops(grp, module)[:1]:
                for fld in PRICE_FIELDS[module]:
                    if (module, fld) not in KEY_FIELDS:
                        continue
                    text = prof.op_field(module, op_name, fld)
                    if text is None:
                        continue
                    for it in its:
                        iid = item_id(it)
                        if iid is None or not index.exists(iid):
                            continue  # (b) handles non-Forever items
                        r = ev.evaluate(str(text), it)
                        outcome = "valid" if isinstance(r, float) else ("valid_offline_unknown" if r is ANY else ("depends" if r is MAYBE else "INVALID"))
                        eval_stats[(module, op_name, fld)][outcome] += 1
                        if outcome == "INVALID":
                            examples.setdefault((module, op_name, fld), it)

    # ---------------- (b) items
    item_rows = []
    status_counts = collections.Counter()
    for it, grp in prof.items.items():
        iid = item_id(it)
        st = index.status(iid) if iid else "bad_item_string"
        status_counts[st] += 1
        if st not in ("on_forever_ah", "in_forever_db"):
            item_rows.append({"item": it, "status": st, "group": grp})

    # ---------------- write outputs
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = "".join(c if c.isalnum() else "_" for c in profile_name).strip("_")
    with open(out_dir / f"{slug}_price_strings.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["where", "parse_error", "unknown_sources", "addon_not_installed", "empty_on_forever", "text"])
        w.writeheader(); w.writerows(static_rows)
    with open(out_dir / f"{slug}_items_not_in_forever.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["item", "status", "group"])
        w.writeheader(); w.writerows(sorted(item_rows, key=lambda r: (r["status"], r["group"])))
    with open(out_dir / f"{slug}_operation_eval.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["module", "operation", "field", "items_evaluated", "valid", "valid_offline_unknown", "depends", "INVALID", "pct_invalid", "example_invalid_item"])
        for (m, o, f), c in sorted(eval_stats.items(), key=lambda kv: -kv[1]["INVALID"] / max(1, sum(kv[1].values()))):
            n = sum(c.values())
            w.writerow([m, o, f, n, c["valid"], c["valid_offline_unknown"], c["depends"], c["INVALID"], f"{100*c['INVALID']/n:.1f}", examples.get((m, o, f), "")])

    return {
        "profile": profile_name, "n_groups": len(prof.groups), "n_items": len(prof.items),
        "ops": {m: len(v) for m, v in prof.ops.items()}, "n_custom": len(prof.custom),
        "static_rows": static_rows, "item_status": status_counts, "eval_stats": eval_stats, "examples": examples,
        "index_sizes": {"forever_db": len(index.db_items), "ah_seen": len(index.ah_seen)},
    }


def summarize(res) -> str:
    lines = [f"### {res['profile']}", "",
             f"{res['n_groups']} groups, {res['n_items']} items, {res['n_custom']} custom sources, operations: {res['ops']}", ""]
    st = res["item_status"]
    total = sum(st.values())
    lines.append("Items: " + ", ".join(f"{k} {v} ({100*v/total:.0f}%)" for k, v in st.most_common()))
    lines.append("")
    agg = collections.defaultdict(collections.Counter)
    for (m, o, f), c in res["eval_stats"].items():
        agg[(m, f)].update(c)
    lines.append("| Field | Item-evaluations | valid now | valid (value needs game) | depends on crafting/vendor data | INVALID now |")
    lines.append("|---|---|---|---|---|---|")
    for (m, f), c in sorted(agg.items()):
        n = sum(c.values())
        lines.append(f"| {m}.{f} | {n} | {c['valid']} | {c['valid_offline_unknown']} | {c['depends']} | {c['INVALID']} ({100*c['INVALID']/n:.0f}%) |")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sv", type=Path, required=True)
    ap.add_argument("--profile", action="append", required=True)
    ap.add_argument("--appdata", type=Path, required=True)
    ap.add_argument("--addons", type=Path, required=True)
    ap.add_argument("--vendor-sv", type=Path, help="copied AuctionatorInsights.lua (vendor sell prices)")
    ap.add_argument("--realm", default="Normal-Horde")
    ap.add_argument("--region", default="Forever-US")
    ap.add_argument("--out", type=Path, default=Path("docs/audit"))
    a = ap.parse_args()
    for p in a.profile:
        res = run(a.sv, p, a.appdata, a.addons, a.out, a.realm, a.region, a.vendor_sv)
        print(summarize(res))
        print("static price-string findings:", len(res["static_rows"]))
        for r in res["static_rows"][:40]:
            print("  ", {k: v for k, v in r.items() if v and k != "text"})
        print(f"(generated {dt.datetime.now():%Y-%m-%d %H:%M})\n")


if __name__ == "__main__":
    main()
