"""WoWGold dashboard (local only).   Run:  python -m streamlit run dashboard/app.py"""
from __future__ import annotations

import datetime as dt
import sqlite3
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wowgold import analytics as A  # noqa: E402
from wowgold import groups as G  # noqa: E402
from wowgold.paths import discover  # noqa: E402
from wowgold.pipeline import latest_copy, load_config  # noqa: E402

st.set_page_config(page_title="WoWGold · Forever", page_icon="🪙", layout="wide")

CFG = load_config(ROOT)
DB = ROOT / CFG["db_path"]
A.DEPOSIT_RATE = float(CFG.get("deposit_rate", A.DEPOSIT_RATE))
try:
    DARK = st.context.theme.type == "dark"
except Exception:
    DARK = False
BLUE = "#3987e5" if DARK else "#2a78d6"      # categorical slot 1 (reference palette)
ORANGE = "#d95926" if DARK else "#eb6834"    # slot 2
MUTED = "#8a8985"


def con():
    return sqlite3.connect(DB)


@st.cache_data(ttl=300)
def addons_dir() -> str:
    return str(discover(CFG["install_dir"], CFG["account"]).addons)


@st.cache_data(ttl=300)
def characters():
    c = con()
    return G.characters(c)


@st.cache_data(ttl=300)
def load(name: str, *args):
    c = con()
    fn = {"prices": lambda: A.current_prices(c), "trends": lambda: A.trends(c), "daily": lambda: A.daily_history(c),
          "craft": lambda: A.crafting_margins(c, addons_dir(), characters()),
          "craft_hist": lambda: A.crafting_margin_history(c, addons_dir()),
          "profit": lambda: A.realized_profit(c, addons_dir(), _my_crafted()), "sell": lambda: A.sell_through(c),
          "dts": lambda: A.days_to_sell(c), "inv": lambda: A.inventory_value(c), "gold": lambda: A.gold_history(c),
          "gph": lambda: A.gold_per_played_hour(c), "gather": lambda: A.gathering_value(c, addons_dir(), characters()),
          "groups": lambda: A.group_audit(c, A.tsm_item_groups(latest_copy(c, "TradeSkillMaster.lua")), depth=args[0] if args else 3),
          "patterns": lambda: A.time_patterns(c), "snap": lambda: A.snapshot_history(c),
          "sessions": lambda: A.sessions(c), "gsess": lambda: A.gathering_sessions(c),
          "depcal": lambda: A.deposit_calibration(c, addons_dir())}[name]
    return fn()


def _my_crafted() -> set[int]:
    m = A.crafting_margins(con(), addons_dir(), characters())
    return set(m.loc[m["mine"], "item_id"]) if not m.empty else set()


def gold(c):
    return None if c is None or pd.isna(c) else c / 10000


GOLD = st.column_config.NumberColumn(format="%.4f g", help="gold.silver-copper: 0.0142 g = 1s 42c")
PCT = st.column_config.NumberColumn(format="percent")


def money_cols(df: pd.DataFrame, cols) -> pd.DataFrame:
    df = df.copy()
    for c in cols:
        if c in df:
            df[c] = df[c].map(gold)
    return df


def line(df, x, y, title, color=BLUE, y_title="gold", events=True):
    base = alt.Chart(df).encode(x=alt.X(x, title=None))
    ln = base.mark_line(strokeWidth=2, color=color, point=alt.OverlayMarkDef(size=36, color=color)).encode(
        y=alt.Y(y, title=y_title), tooltip=[alt.Tooltip(x, title="time"), alt.Tooltip(y, title=y_title, format=",.2f")])
    layers = [ln]
    field = x.split(":")[0]
    if events and not df.empty and pd.api.types.is_datetime64_any_dtype(df[field]):
        tz = getattr(df[field].dt, "tz", None)
        ev = pd.DataFrame([{"t": pd.Timestamp(d).tz_localize(tz) if tz else pd.Timestamp(d), "label": lbl} for d, lbl in A.EVENTS])
        ev = ev[(ev["t"] >= df[field].min()) & (ev["t"] <= df[field].max())]
        if not ev.empty:
            layers.append(alt.Chart(ev).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(x="t:T", tooltip=["label"]))
    return alt.layer(*layers).properties(title=title, height=260)


# ---------------------------------------------------------------------------- header

c0 = con()
runs = pd.read_sql_query("SELECT finished_at, status FROM runs ORDER BY run_id DESC LIMIT 1", c0)
snap = pd.read_sql_query("SELECT MAX(last_modified) lm FROM ah_snapshots", c0)
n_snaps = pd.read_sql_query("SELECT COUNT(DISTINCT last_modified) n FROM ah_snapshots", c0).iat[0, 0]
st.title("WoWGold · Forever US / Normal / Horde")
fresh = []
if not runs.empty and runs.iat[0, 0]:
    fresh.append(f"last pipeline run {dt.datetime.fromtimestamp(runs.iat[0, 0]):%a %H:%M} ({runs.iat[0, 1]})")
if snap.iat[0, 0]:
    fresh.append(f"AH snapshot {dt.datetime.fromtimestamp(snap.iat[0, 0]):%a %H:%M} · {n_snaps} snapshots collected")
st.caption(" · ".join(fresh) + f" · raid unlock in {(A.RAID_UNLOCK - dt.date.today()).days} days")

tabs = st.tabs(["Goal & advice", "Overview", "Crafting", "Market trends", "My sales", "Inventory & gold", "Gathering", "Groups", "Time patterns"])

# ---------------------------------------------------------------------------- goal & advice
with tabs[0]:
    from wowgold import advisor as V
    from wowgold.addon import current_goal
    goal = current_goal(con(), CFG)   # Goldfang's Settings, else wowgold.toml
    who = st.selectbox("Character", [r[0] for r in con().execute("SELECT character FROM character_xp GROUP BY character ORDER BY MAX(level) DESC")])
    if who:
        adv = V.advise(con(), addons_dir(), characters(), who, goal)
        g = adv["goal"]
        st.subheader(f"{g['name']}: {A.money(g['total'])} of {A.money(g['target'])}")
        st.progress(min(1.0, g["pct"]))
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Gold (all characters)", A.money(g["gold"]))
        k2.metric("Sellable goods", A.money(g["liquid_goods"]))
        k3.metric(f"Hours of play to level {goal['level']}", f"{g['hours_to_level']:.0f} h" if g.get("hours_to_level") else "—",
                  help=g.get("xp_source"))
        k4.metric("Needed gold per hour played", A.money(g["need_gph"]) if g.get("need_gph") else "—")
        st.caption(f"XP pace: {g.get('xp_per_hour') or 0:,.0f} XP/h ({g.get('xp_source')}). Mount: 100g at 40 with the first "
                   "mount included (90g at Honored), per guides citing Blizzard; set [goal] in wowgold.toml to change.")
        st.subheader("Ways to make gold, ranked for this goal")
        rows = [{"verdict": o["verdict"], "option": o["title"],
                 "gold": o["gold"] / 10000 if o["gold"] is not None else None,
                 "gold/hour": o["gph"] / 10000 if o["gph"] else None,
                 "capital needed": o["capital"] / 10000 if o["capital"] else None,
                 "confidence": o["confidence"], "why": o["why"]} for o in adv["options"]]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                     column_config={"gold": GOLD, "gold/hour": GOLD, "capital needed": GOLD,
                                    "why": st.column_config.TextColumn(width="large")})
        if adv["xp_warnings"]:
            st.warning("XP table mismatch: " + "; ".join(adv["xp_warnings"]))

# ---------------------------------------------------------------------------- overview
with tabs[1]:
    gh, inv, cm, tr = load("gold"), load("inv"), load("craft"), load("trends")
    latest = gh.sort_values("ts").groupby("character").tail(1) if not gh.empty else gh
    total_gold = latest["copper"].sum() if not latest.empty else 0
    inv_val = inv["value"].sum() if not inv.empty else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Gold (all characters)", A.money(total_gold))
    k2.metric("Tradable inventory value", A.money(inv_val))
    k3.metric("Net worth", A.money(total_gold + inv_val))
    mine_ok = cm[cm["mine"] & (cm["profit"] > 0) & ~cm["thin_market"]] if not cm.empty else cm
    k4.metric("Profitable crafts you know", len(mine_ok))

    st.subheader("Today's flags")
    hist = load("craft_hist")
    newly = A.newly_profitable(hist)
    cols = st.columns(3)
    with cols[0]:
        st.markdown("**Newly profitable recipes**")
        if newly:
            st.dataframe(money_cols(cm[cm["spell"].isin(newly)][["profession", "name", "profit", "learned_by", "learnable_by"]], ["profit"]),
                         hide_index=True, column_config={"profit": GOLD})
        else:
            st.caption("None yet. Needs at least 2 days of AH history." if len(hist) == 0 or hist["day"].nunique() < 2 else "None today.")
    with cols[1]:
        st.markdown("**Demand spikes** (est. sold ≥ 2× its recent daily average)")
        if not tr.empty and tr["demand_spike"].any():
            st.dataframe(tr[tr["demand_spike"]].sort_values("demand_ratio", ascending=False)[["name", "demand_ratio", "est_sold_today"]].head(15),
                         hide_index=True, column_config={"demand_ratio": st.column_config.NumberColumn(format="%.1f×")})
        else:
            st.caption("Needs at least 3 days of AH history.")
    with cols[2]:
        st.markdown("**Prices falling > 3%/day on items you hold**")
        held = set(inv["item_id"]) if not inv.empty else set()
        if not tr.empty and "decaying" in tr:
            d = tr[tr["decaying"] & tr["item_id"].isin(held)]
            if not d.empty:
                st.dataframe(d[["name", "daily_trend", "chg_1d"]], hide_index=True,
                             column_config={"daily_trend": PCT, "chg_1d": PCT})
            else:
                st.caption("None of your held items are falling.")
        else:
            st.caption("Needs at least 3 days of AH history.")

# ---------------------------------------------------------------------------- crafting
with tabs[2]:
    cm = load("craft")
    if cm.empty:
        st.info("No recipe data (is SkillUpForever installed?).")
    else:
        f1, f2, f3, f4 = st.columns(4)
        scope = f1.selectbox("Recipes", ["Known by me", "Learnable by me now", "All Forever recipes"])
        profs = f2.multiselect("Profession", sorted(cm["profession"].dropna().unique()))
        liquid = f3.toggle("Hide thin markets", value=True)
        profitable = f4.toggle("Profitable only", value=False)
        v = cm.copy()
        if scope == "Known by me":
            v = v[v["mine"]]
        elif scope == "Learnable by me now":
            v = v[v["learnable_by"] != ""]
        if profs:
            v = v[v["profession"].isin(profs)]
        if liquid:
            v = v[~v["thin_market"]]
        if profitable:
            v = v[v["profit"] > 0]
        newly = A.newly_profitable(load("craft_hist"))
        v["new!"] = v["spell"].isin(newly)
        show = money_cols(v.sort_values("profit", ascending=False),
                          ["cost", "revenue_net", "profit", "recipe_item_price", "vendor_sell"])
        st.dataframe(show[["new!", "profession", "name", "cost", "revenue_net", "profit", "margin", "region_sold_per_day",
                           "required_skill", "learn_from", "recipe_item_price", "learned_by", "learnable_by", "missing_prices"]],
                     hide_index=True, height=520,
                     column_config={"cost": GOLD, "revenue_net": GOLD, "profit": GOLD, "recipe_item_price": GOLD, "margin": PCT,
                                    "region_sold_per_day": st.column_config.NumberColumn("region sold/day", format="%.0f")})
        st.caption("Cost = reagents at current market (vendor reagents at vendor price). Revenue = output market × 0.95 (AH cut). "
                   "Prices are the median of the API price and TSM's realm/region values. Thin = <1 sold/day region-wide or ≤2 listed.")
        hist = load("craft_hist")
        if not hist.empty and hist["day"].nunique() >= 2:
            pick = st.selectbox("Profit history for", v["name"].dropna().unique()[:200])
            sp = v.loc[v["name"] == pick, "spell"].iloc[0]
            h = hist[hist["spell"] == sp].assign(day=lambda d: pd.to_datetime(d["day"]), profit=lambda d: d["profit"] / 10000)
            st.altair_chart(line(h, "day:T", "profit:Q", f"Profit per craft: {pick}", y_title="gold per craft"), use_container_width=True)

# ---------------------------------------------------------------------------- market trends
with tabs[3]:
    prices, tr, snaps = load("prices"), load("trends"), load("snap")
    named = prices.dropna(subset=["name"]).sort_values("region_traded_per_day", ascending=False)
    pick = st.selectbox("Item", named["name"].unique(), index=0 if len(named) else None)
    if pick is not None and not snaps.empty:
        iid = int(named.loc[named["name"] == pick, "item_id"].iloc[0])
        h = snaps[snaps["item_id"] == iid].sort_values("time")
        if h.empty:
            st.caption("No API history for this item yet.")
        else:
            a, b = st.columns(2)
            a.altair_chart(line(h.assign(g=h["market_unit"] / 10000), "time:T", "g:Q", f"{pick}: market price (cheapest 15%)"),
                           use_container_width=True)
            b.altair_chart(line(h.fillna({"est_sold": 0}), "time:T", "est_sold:Q", f"{pick}: est. units sold per snapshot",
                                color=ORANGE, y_title="units"), use_container_width=True)
            row = prices[prices["item_id"] == iid].iloc[0]
            st.caption(f"TSM region: sold/day {row['DBRegionSoldPerDay'] if pd.notna(row['DBRegionSoldPerDay']) else '—'}, "
                       f"sale avg {A.money(row['DBRegionSaleAvg'])}, market avg {A.money(row['DBRegionMarketAvg'])} · "
                       "est. sold counts listings that vanished before expiring, so it includes cancellations.")
    st.subheader("Biggest movers")
    if tr.empty:
        st.caption("Trends need at least 2 days of AH snapshots. The pipeline collects one an hour.")
    else:
        t = money_cols(tr, ["price_now"])
        st.dataframe(t.sort_values("daily_trend")[["name", "item_subclass", "price_now", "chg_1d", "chg_3d", "daily_trend", "days", "demand_ratio"]],
                     hide_index=True, height=420,
                     column_config={"price_now": GOLD, "chg_1d": PCT, "chg_3d": PCT, "daily_trend": PCT,
                                    "demand_ratio": st.column_config.NumberColumn(format="%.1f×")})

# ---------------------------------------------------------------------------- my sales
with tabs[4]:
    pr, stt, dts = load("profit"), load("sell"), load("dts")
    if pr.empty:
        st.info("No TSM auction sales on Forever yet. They appear here after TSM records a sale and you log out or /reload.")
    else:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Net revenue", A.money(pr["revenue_net"].sum()))
        k2.metric("Cost basis", A.money(pr["cost"].sum()))
        k3.metric("Realized profit", A.money(pr["profit"].sum()))
        k4.metric("Lost deposits (est.)", A.money(pr.drop_duplicates("item_id")["est_lost_deposits_item"].sum()))
        by = pr.groupby(["item_id", "name"], dropna=False).agg(units=("quantity", "sum"), revenue_net=("revenue_net", "sum"),
                                                                cost=("cost", "sum"), profit=("profit", "sum"),
                                                                basis=("basis", "first")).reset_index()
        st.dataframe(money_cols(by.sort_values("profit", ascending=False), ["revenue_net", "cost", "profit"]), hide_index=True,
                     column_config={"revenue_net": GOLD, "cost": GOLD, "profit": GOLD})
    st.subheader("Sell-through")
    if stt.empty:
        st.caption("No sales history yet.")
    else:
        st.dataframe(money_cols(stt, ["revenue_net"])[["source", "name", "sold", "expired", "cancelled", "sell_through", "expire_rate", "cancel_rate", "revenue_net"]],
                     hide_index=True, column_config={"sell_through": PCT, "expire_rate": PCT, "cancel_rate": PCT, "revenue_net": GOLD})
        st.caption("Auctionator counts auctions, not units. TSM counts units. Sale prices are net of the 5% cut.")
    if not dts.empty:
        st.metric("Median hours from posting to sale", f"{dts['hours_to_sell'].median():.1f} h")
    st.subheader("Deposit calibration (from Goldfang)")
    dc = load("depcal")
    if dc.empty:
        st.caption(f"Using an assumed deposit rate of {A.DEPOSIT_RATE:.0%} of vendor price. Once Goldfang has logged "
                   "some posts, real deposits are matched to TSM's post records here.")
    else:
        med = dc["rate"].median()
        st.metric("Measured deposit rate (median)", f"{med:.1%} of vendor price × qty",
                  help="Put this in wowgold.toml as deposit_rate to replace the assumed rate.")
        st.dataframe(money_cols(dc, ["deposit", "vendor_sell"]), hide_index=True,
                     column_config={"deposit": GOLD, "vendor_sell": GOLD, "rate": PCT})

# ---------------------------------------------------------------------------- inventory & gold
with tabs[5]:
    inv, gh, gph = load("inv"), load("gold"), load("gph")
    if not gh.empty:
        tot = gh.pivot_table(index="time", columns="character", values="copper", aggfunc="last").sort_index().ffill()
        total = tot.sum(axis=1).reset_index(name="copper")
        st.altair_chart(line(total.assign(g=total["copper"] / 10000), "time:T", "g:Q", "Gold across all characters"),
                        use_container_width=True)
        st.dataframe(money_cols(gh.sort_values("ts").groupby("character").tail(1)[["character", "copper", "source", "time"]], ["copper"]),
                     hide_index=True, column_config={"copper": st.column_config.NumberColumn("gold", format="%.4f g")})
    if not inv.empty:
        st.subheader("Gold tied up in inventory")
        by = inv.groupby(["character", "location"])["value"].sum().reset_index()
        st.dataframe(money_cols(by, ["value"]), hide_index=True, column_config={"value": GOLD})
        top = inv.groupby(["item_id", "name"], dropna=False).agg(quantity=("quantity", "sum"), value=("value", "sum")).reset_index()
        st.dataframe(money_cols(top.sort_values("value", ascending=False).head(25), ["value"]), hide_index=True, column_config={"value": GOLD})
    ses = load("sessions")
    if not ses.empty:
        st.subheader("Play sessions (Goldfang)")
        st.dataframe(money_cols(ses.sort_values("start", ascending=False)[["character", "started", "hours", "zone", "gold_change", "gold_per_hour", "unclean"]],
                                ["gold_change", "gold_per_hour"]), hide_index=True,
                     column_config={"gold_change": GOLD, "gold_per_hour": GOLD, "hours": st.column_config.NumberColumn(format="%.2f")})
        st.caption("Gold change includes mail between your characters. 'unclean' = closed by a crash/disconnect, using the last heartbeat.")
    if not gph.empty:
        st.subheader("Gold per /played hour (between logouts)")
        st.dataframe(money_cols(gph[["character", "observed_at", "d_played_h", "d_gold", "gold_per_hour"]], ["d_gold", "gold_per_hour"]),
                     hide_index=True, column_config={"d_gold": GOLD, "gold_per_hour": GOLD})

# ---------------------------------------------------------------------------- gathering
with tabs[6]:
    gs = load("gsess")
    if not gs.empty:
        st.subheader("Gathering per session (Goldfang log)")
        st.dataframe(money_cols(gs.sort_values("started", ascending=False)[["character", "started", "zone", "hours", "items_gathered", "top_item", "value", "value_per_hour"]],
                                ["value", "value_per_hour"]), hide_index=True,
                     column_config={"value": GOLD, "value_per_hour": GOLD, "hours": st.column_config.NumberColumn(format="%.2f")})
        st.caption("Valued at today's robust price. Counts items that entered your bags while no mail, AH, bank, merchant or trade window was open.")
        st.subheader("Coarse estimate (before the addon)")
    gv = load("gather")
    st.caption("Value of your gathering professions' mats: TSM sales of them plus the change in stock held, per day, "
               "divided by /played hours logged that day. Coarse until the companion addon logs sessions.")
    if gv.empty:
        st.info("Not enough history yet (needs two inventory snapshots or a sale of a gathered mat).")
    else:
        st.dataframe(money_cols(gv, ["sold_value", "stock_change_value", "value", "value_per_hour"]), hide_index=True,
                     column_config={k: GOLD for k in ("sold_value", "stock_change_value", "value", "value_per_hour")})

# ---------------------------------------------------------------------------- groups
with tabs[7]:
    depth = st.radio("Group depth", [2, 3, 4], index=1, horizontal=True)
    ga = load("groups", depth)
    if ga.empty:
        st.info("No TSM profile copy yet.")
    else:
        verdicts = st.multiselect("Verdict", sorted(ga["verdict"].unique()), default=sorted(ga["verdict"].unique()))
        st.dataframe(money_cols(ga[ga["verdict"].isin(verdicts)], ["region_market_per_day", "revenue_net", "inventory_value"]),
                     hide_index=True, height=520,
                     column_config={"region_market_per_day": st.column_config.NumberColumn("region traded/day", format="%.0f g"),
                                    "revenue_net": GOLD, "inventory_value": GOLD})
        st.caption("Region traded/day = robust price × TSM region sold per day, summed over the group's items.")

# ---------------------------------------------------------------------------- time patterns
with tabs[8]:
    tp = load("patterns")
    span = tp.get("span_days", 0)
    st.caption(f"{span:.1f} days of AH snapshots. Hour-of-day patterns show after 7 days, day-of-week after 14.")
    for key, title, x in (("by_hour", "Est. value sold by hour of day", "hour:O"), ("by_dow", "Est. value sold by day of week", "dow:N")):
        d = tp.get(key)
        if d is not None and not d.empty:
            d = d.assign(g=d["est_sold_value"] / 10000)
            st.altair_chart(alt.Chart(d).mark_bar(color=BLUE, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                x=alt.X(x, title=None), y=alt.Y("g:Q", title="gold"),
                tooltip=[x.split(":")[0], alt.Tooltip("g:Q", format=",.0f", title="gold")]).properties(title=title, height=240),
                use_container_width=True)
