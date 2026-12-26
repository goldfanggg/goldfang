"""Weekly summary as a self-contained static HTML file: reports/weekly-<ISO year>-W<week>.html.

    python -m wowgold.report            # this week so far (also run by the pipeline's 'report' step)
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import sqlite3
import time
from pathlib import Path

import pandas as pd

from . import analytics as A
from .paths import discover, project_root

CSS = """
:root { color-scheme: light; --surface:#fcfcfb; --card:#ffffff; --border:#e4e3df; --text:#0b0b0b; --text2:#52514e;
        --muted:#8a8985; --series:#2a78d6; --good:#0b7a3b; --bad:#c23b3a; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
        color-scheme: dark; --surface:#1a1a19; --card:#232322; --border:#3a3a38; --text:#f0efec; --text2:#c3c2b7;
        --muted:#8f8e88; --series:#3987e5; --good:#4cc37e; --bad:#e66767; } }
:root[data-theme="dark"] { color-scheme: dark; --surface:#1a1a19; --card:#232322; --border:#3a3a38; --text:#f0efec;
        --text2:#c3c2b7; --muted:#8f8e88; --series:#3987e5; --good:#4cc37e; --bad:#e66767; }
* { box-sizing: border-box; }
body { margin:0; background:var(--surface); color:var(--text); font:15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1040px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { font-size: 26px; margin: 0 0 4px; } h2 { font-size: 18px; margin: 32px 0 8px; }
.sub { color: var(--text2); margin: 0 0 20px; }
.tiles { display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.tile { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:12px 14px; }
.tile .k { color:var(--text2); font-size:13px; } .tile .v { font-size:22px; font-weight:600; font-variant-numeric: tabular-nums; }
.wrap { overflow-x:auto; } table { border-collapse:collapse; width:100%; font-variant-numeric: tabular-nums; }
th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--border); white-space:nowrap; }
th { color:var(--text2); font-weight:600; font-size:13px; } td.n { text-align:right; }
.note { color:var(--muted); font-size:13px; } .pos { color:var(--good); } .neg { color:var(--bad); }
svg text { fill: var(--text2); font-size: 11px; }
"""


# the columns' names as a player reads them (2026-12-19 companion review: the page showed per_hour, revenue_net ...)
COLUMNS = {"per_hour": "Per hour", "revenue_net": "After the AH cut", "region_sold_per_day": "Sold a day (region)",
           "learned_by": "Known by", "learnable_by": "Could learn", "required_skill": "Skill needed",
           "learn_from": "Learn from", "recipe_item_price": "Recipe price", "price_now": "Price now",
           "chg_1d": "1 day", "chg_3d": "3 days", "daily_trend": "Trend a day", "item_subclass": "Kind",
           "est_sold_today": "Sold today (est.)", "est_sold_baseline": "Usual a day (est.)", "demand_ratio": "x usual",
           "region_market_per_day": "Market a day (region)"}


def _col(c) -> str:
    return COLUMNS.get(c, str(c).replace("_", " ").capitalize())


def _table(df: pd.DataFrame, money_cols=(), pct_cols=(), limit=12) -> str:
    if df is None or df.empty:
        return '<p class="note">No data yet.</p>'
    df = df.head(limit)
    head = "".join(f"<th>{html.escape(_col(c))}</th>" for c in df.columns)
    rows = []
    for _, r in df.iterrows():
        cells = []
        for c in df.columns:
            v = r[c]
            if c in money_cols:
                cls = "n neg" if pd.notna(v) and v < 0 else "n"
                cells.append(f'<td class="{cls}">{A.money(v)}</td>')
            elif c in pct_cols:
                cells.append(f'<td class="n">{"—" if pd.isna(v) else f"{v:+.0%}"}</td>')
            elif isinstance(v, float) and c == "required_skill":   # (a skill level: 195, not 195.0)
                cells.append(f'<td class="n">{"—" if pd.isna(v) else int(v)}</td>')
            elif isinstance(v, float):
                cells.append(f'<td class="n">{"—" if pd.isna(v) else f"{v:,.1f}"}</td>')
            else:
                cells.append(f"<td>{html.escape('' if pd.isna(v) else str(v))}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def _bars(days: pd.DataFrame, value_col: str, label: str, none: str = "No daily sales yet.") -> str:
    """Single-series daily bar chart as inline SVG with native <title> tooltips."""
    if days.empty:
        return f'<p class="note">{none}</p>'
    w, h, pad_l, pad_b = 640, 180, 56, 22
    vmax = max(float(days[value_col].max()), 1.0)
    n = len(days)
    bw = max(4, (w - pad_l) / n - 2)
    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{html.escape(label)}">',
             f'<text x="0" y="12">{A.money(vmax)}</text><text x="0" y="{h - pad_b}">0</text>']
    for i, r in enumerate(days.itertuples()):
        v = float(getattr(r, value_col))
        bh = (h - pad_b - 16) * v / vmax
        x = pad_l + i * ((w - pad_l) / n)
        y = h - pad_b - bh
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(bh, 0):.1f}" rx="2" fill="var(--series)">'
                     f'<title>{r.day}: {A.money(v)}</title></rect>')
        parts.append(f'<text x="{x + bw / 2:.1f}" y="{h - 6}" text-anchor="middle">{pd.Timestamp(r.day):%a %d}</text>')
    parts.append("</svg>")
    return "".join(parts)


def build(con: sqlite3.Connection, addons: str, chars: dict, week_start: dt.date, detail: dict | None = None) -> str:
    """detail: filled with the week's top gold sources and best sellers, for the companion's Your week page"""
    week_end = week_start + dt.timedelta(days=6)
    t0 = int(dt.datetime.combine(week_start, dt.time()).timestamp())
    t1 = int(dt.datetime.combine(week_end + dt.timedelta(days=1), dt.time()).timestamp())

    gh = A.gold_history(con)
    gold_now = gh.sort_values("ts").groupby("character").tail(1)["copper"].sum() if not gh.empty else 0
    change = None
    if not gh.empty:
        last = gh[gh["ts"] < t1].sort_values("ts").groupby("character").tail(1).set_index("character")["copper"]
        prior = gh[gh["ts"] < t0].sort_values("ts").groupby("character").tail(1).set_index("character")["copper"]
        if not prior.empty:   # only characters with a reading before the week started
            change = int((last.reindex(prior.index) - prior).sum())
    inv = A.inventory_value(con)
    inv_val = inv["value"].sum() if not inv.empty else 0

    # what your characters can craft, for the mats' cost (2026-12-22: none was given, so a craft's whole price read as profit)
    cm = A.crafting_margins(con, addons, chars)
    crafted = set(cm.loc[cm["mine"], "item_id"].dropna().astype(int)) if not cm.empty else set()
    pr = A.realized_profit(con, addons, crafted)
    wk = pr[(pr["time"] >= t0) & (pr["time"] < t1)] if not pr.empty else pr
    daily = pd.DataFrame()
    if not wk.empty:
        wk = wk.assign(day=A._local_day(wk["time"]))
        daily = wk.groupby("day")["revenue_net"].sum().reset_index()
    atr = pd.read_sql_query("SELECT day, net FROM auctionator_daily WHERE day BETWEEN ? AND ?", con,
                            params=(week_start.isoformat(), week_end.isoformat()))
    source_note = ("your auction addon's records and Goldfang's sales log" if A.USE_TSM
                   else "Goldfang's sales log (your sold-auction mail)")
    if daily.empty and not atr.empty:
        daily = atr.rename(columns={"net": "revenue_net"})
        source_note = "your auction addon's sales history (no other sales recorded this week yet)"

    hist = A.crafting_margin_history(con, addons)
    newly = A.newly_profitable(hist)
    tr = A.trends(con)
    held = set(inv["item_id"]) if not inv.empty else set()
    item_groups = A.tsm_item_groups(_latest(con, "TradeSkillMaster.lua"))
    ga = A.group_audit(con, item_groups, depth=3)
    fed = A.FEED_USED   # (as the page's first line says; what's worked out below may set it again)

    tiles = [("Gold (all characters)", A.money(gold_now)),
             ("Change this week*", A.money(change) if change is not None else "—"),
             ("Tradable inventory", A.money(inv_val)), ("Net worth", A.money(gold_now + inv_val)),
             ("Net sales this week", A.money(daily["revenue_net"].sum()) if not daily.empty else "—")]
    if A.RAID_UNLOCK >= dt.date.today():   # (gone once the raids are open: it showed "-10")
        tiles.append(("Days to raid unlock", str((A.RAID_UNLOCK - dt.date.today()).days)))
    s = []
    s.append(f"<h1>Week of {week_start:%b %d}–{week_end:%b %d, %Y}</h1>")
    s.append(f'<p class="sub">{html.escape(_place(con))} · prices from {html.escape(_price_source(con))} · generated {dt.datetime.now():%a %b %d %H:%M}</p>')
    s.append('<div class="tiles">' + "".join(f'<div class="tile"><div class="k">{k}</div><div class="v">{v}</div></div>' for k, v in tiles) + "</div>")

    s.append('<p class="note">*Change counts only characters with a gold reading from before this week.</p>')
    s.append("<h2>Daily net sales</h2>" + _bars(daily, "revenue_net", "Daily net sales",
             f"No auction sales since the week began on {week_start:%A, %B} {week_start.day}.") + f'<p class="note">Source: {source_note}. Net of the 5% AH cut.</p>')
    # the week in review (wowgold.review): where the gold came from, and whether resale pays yet
    try:
        from . import review as RV
        from .addon import deposit_model
        rate, dmin, _ = deposit_model(con, addons)
        rv = RV.week(con, addons, chars, rate, dmin)
        src = pd.DataFrame([{"source": x["label"] + (" (loot sold: counted when looted)" if x.get("loot") else ""),
                             "gold": x["gold"], "hours": x.get("hours"), "per_hour": x.get("gph"),
                             "sold": x.get("n")} for x in rv["sources"]])
        if detail is not None:   # (counted once: loot sold is already in the gold it was looted for)
            detail["sources"] = [{"label": x["label"], "gold": int(x["gold"])} for x in rv["sources"]
                                 if not x.get("loot") and x["gold"] > 0][:4]
        s.append("<h2>Where the gold came from (last 7 days)</h2>" + _table(src, money_cols=("gold", "per_hour"))
                 + "".join(f'<p class="note">{html.escape(str(n))}</p>' for n in rv["notes"]))
    except Exception:  # noqa: BLE001  (the review only adds detail)
        s.append('<h2>Where the gold came from</h2><p class="note">Not worked out this week. It comes back after the next '
                 'update.</p>')
    if not wk.empty:
        # (less the deposits lost to auctions that ran out or were canceled this week; 2026-12-22, the product review)
        gone = wk["item_id"].map(A.deposits_gone(con, addons, t0, t1)).where(~wk["item_id"].duplicated()).fillna(0)
        by = wk.assign(profit=wk["profit"] - gone).groupby("name", dropna=False).agg(
            units=("quantity", "sum"), revenue=("revenue_net", "sum"), profit=("profit", "sum")).reset_index().sort_values("profit", ascending=False)
        s.append("<h2>Best sellers</h2>" + _table(by, money_cols=("revenue", "profit")))
    if detail is not None and not pr.empty:   # (the last 7 days, as its sources: this week's were none each Monday, 2026-12-22)
        by = pr[pr["time"] >= time.time() - 7 * 86400].groupby("name").agg(units=("quantity", "sum"), revenue=("revenue_net", "sum"))
        detail["sellers"] = [{"name": str(n), "gold": int(r["revenue"]), "units": int(r["units"])}
                             for n, r in by.sort_values("revenue", ascending=False).head(4).iterrows() if r["revenue"] > 0]

    mine = cm[cm["mine"] & ~cm["thin_market"]].sort_values("profit", ascending=False) if not cm.empty else cm
    s.append("<h2>Your most profitable crafts right now</h2>" + _table(
        mine[["profession", "name", "cost", "revenue_net", "profit", "region_sold_per_day", "learned_by"]] if not mine.empty else mine,
        money_cols=("cost", "revenue_net", "profit")))
    learn = cm[(cm["learnable_by"] != "") & (cm["profit"] > 0) & ~cm["thin_market"]].sort_values("profit", ascending=False) if not cm.empty else cm
    s.append("<h2>Worth learning</h2>" + _table(
        learn[["profession", "name", "profit", "region_sold_per_day", "required_skill", "learn_from", "recipe_item_price", "learnable_by"]] if not learn.empty else learn,
        money_cols=("profit", "recipe_item_price"), limit=10))
    fresh = cm[cm["spell"].isin(newly) & (cm["profit"] > 0)] if newly and not cm.empty else pd.DataFrame()
    if not fresh.empty:   # (profitable over the days, at a loss at today's prices: left out, it showed -10s 10c)
        s.append("<h2>Newly profitable</h2>" + _table(fresh[["profession", "name", "profit", "learned_by"]], money_cols=("profit",)))

    if not tr.empty:
        mv = tr[tr["item_id"].isin(held)].sort_values("daily_trend")
        s.append("<h2>Price moves on items you hold</h2>" + _table(mv[["name", "price_now", "chg_1d", "chg_3d", "daily_trend"]],
                                                                   money_cols=("price_now",), pct_cols=("chg_1d", "chg_3d", "daily_trend")))
        sp = tr[tr["demand_spike"]].sort_values("demand_ratio", ascending=False)
        s.append("<h2>Demand spikes</h2>" + _table(sp[["name", "item_subclass", "est_sold_today", "est_sold_baseline", "demand_ratio"]]))
    else:   # (with the price feed there are none of your own, ever: the game shows the feed's; 2026-12-22, the review)
        s.append('<h2>Price trends</h2><p class="note">' + ("What's rising and falling is on Goldfang's Market page in game." if fed
                 else "Need at least 2 days of hourly AH snapshots.") + "</p>")

    if not ga.empty:
        s.append("<h2>Groups: earning and opportunities</h2>" + _table(
            ga[ga["verdict"].isin(["earning", "opportunity (big market, unused)"])][["group", "items", "verdict", "revenue_net", "region_market_per_day"]],
            money_cols=("revenue_net", "region_market_per_day"), limit=15))
    s.append('<p class="note">Estimates: lost deposits use an assumed rate; "est. sold" counts AH listings that vanished '
             'before expiring and includes cancellations.</p>')
    if _has_api(con):
        s.append('<p class="note">Auction house data from the Blizzard Battle.net API. World of Warcraft is a trademark '
                 'of Blizzard Entertainment, Inc.</p>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Goldfang weekly</title><style>{CSS}</style></head><body><main>{''.join(s)}</main></body></html>")


def _place(con) -> str:
    """'WoW Forever · US · <realm> · Horde' from your characters (only what's known)."""
    try:
        rows = con.execute("SELECT region, realm, faction FROM addon_characters").fetchall()
    except Exception:  # noqa: BLE001
        rows = []
    one = lambda i: {x[i] for x in rows if x[i]}
    bits = ["WoW Forever"]
    side = lambda f: {"H": "Horde", "A": "Alliance"}.get(f, str(f))   # noqa: E731
    for i, fmt in ((0, str.upper), (1, str), (2, side)):
        vals = one(i)
        if len(vals) == 1:
            bits.append(fmt(vals.pop()))
        elif vals:
            bits.append(" / ".join(sorted(map(fmt, vals))))
    return " · ".join(bits)


def _has_api(con) -> bool:
    try:
        return con.execute("SELECT 1 FROM ah_snapshots LIMIT 1").fetchone() is not None
    except Exception:  # noqa: BLE001
        return False


def _price_source(con) -> str:
    api = _has_api(con)
    if A.FEED_USED:   # (the price feed: Blizzard's AH data, credited, 2026-11-26 review)
        return ("your auction addon's market data and " if A.USE_TSM else "") + "Blizzard's auction house data (Goldfang's price feed)"
    if A.USE_TSM:
        return "your auction addon's market data and Blizzard's auction house data" if api else "your auction addon's market data"
    return "Blizzard's auction house data" if api else "your own AH scans"


def _latest(con, name):
    r = con.execute("SELECT copy_path FROM source_files WHERE name=? ORDER BY run_id DESC LIMIT 1", (name,)).fetchone()
    return Path(r[0]) if r and Path(r[0]).exists() else None


LATE_DAYS = 3   # (its last 7 days are counted from now: any later and they'd be the new week's)


def write_weekly(root: Path, cfg: dict, day: dt.date | None = None, con: sqlite3.Connection | None = None,
                 once_a_day: bool = False) -> Path:
    """once_a_day (the pipeline's, 2026-12-08): not written again the day it was last written (each hourly run worked
    out the crafting margins, the price history and its trends again for a page read once a week). con: the pipeline's
    own (else one opened here)."""
    day = day or dt.date.today()
    week_start = day - dt.timedelta(days=day.weekday())
    iso = week_start.isocalendar()
    out = root / "reports" / f"weekly-{iso.year}-W{iso.week:02d}.html"
    if once_a_day and out.is_file() and dt.date.fromtimestamp(out.stat().st_mtime) == dt.date.today():
        return out
    if con is None:
        con = sqlite3.connect(root / cfg["db_path"])
    addons = str(discover(cfg["install_dir"], cfg["account"]).addons)
    from .addon import known_characters
    chars = known_characters(con, addons)
    out.parent.mkdir(parents=True, exist_ok=True)
    # last week's page, once more with its last day in it (2026-12-22: the page was written by Sunday's first update and
    # never again, so Sunday's play wasn't in it): on the new week's first update, while that's close enough behind
    prev = week_start - dt.timedelta(days=7)
    old, began = root / "reports" / f"weekly-{prev.isocalendar().year}-W{prev.isocalendar().week:02d}.html", dt.datetime.combine(week_start, dt.time()).timestamp()
    if once_a_day and old.is_file() and old.stat().st_mtime < began and time.time() - began < LATE_DAYS * 86400:
        with A.run_cache():
            old.write_text(build(con, addons, chars, prev), encoding="utf-8")
    detail: dict = {}
    with A.run_cache():
        out.write_text(build(con, addons, chars, week_start, detail), encoding="utf-8")
    # (the companion's Your week page: where the gold came from and the best sellers, 2026-12-20 redesign)
    try:
        (root / "work").mkdir(parents=True, exist_ok=True)
        (root / "work" / "week_detail.json").write_text(json.dumps({"at": int(time.time()), **detail}), encoding="utf-8")
    except OSError:
        pass
    return out


def main(argv=None) -> int:
    from .pipeline import load_config
    ap = argparse.ArgumentParser(description="Write the weekly summary HTML")
    ap.add_argument("--date", type=dt.date.fromisoformat, help="any day in the week (default: today)")
    a = ap.parse_args(argv)
    root = project_root()
    print(write_weekly(root, load_config(root), a.date))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
