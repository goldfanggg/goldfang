"""Goldfang 0.11.0: slow vendor flips at the realm price, raid prep, alt plans, the week in review, and the
mailbox fix (a sold mail read again after you took its gold was counted twice)."""
from pathlib import Path

import pandas as pd
import pytest

from wowgold import alts as AL
from wowgold import opportunities as O
from wowgold import raidprep as RP
from wowgold import review as RV
from tests.test_addon_lua import load_addon
from tests.test_analytics import BAR, ORE, T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import DATA, RECIPE, SETUP, _region, _vendor_data, strip


# ============================================================================ pipeline

def test_vendor_flips_value_slow_sellers_at_your_realms_price(con, addons, monkeypatch):  # noqa: F811
    _vendor_data(addons, monkeypatch)
    con.execute("INSERT INTO items(item_id, name, purchase_price, sell_price, status) VALUES (?, 'Pattern: Barbaric Bracers', 2000, 500, 200)",
                (RECIPE,))
    # sells 34g region-wide but ~14g here, ~1 a day: the realm's price, not the region's
    _region(con, RECIPE, DBMarket=14556, DBRegionMarketAvg=34000, DBRegionSaleAvg=34000, DBRegionSoldPerDay=1.2, DBRegionSaleRate=0.5)
    v = O.vendor_flips(con, addons, 0.2)
    assert v[0]["sell"] == 14556
    # a fast seller keeps the region price (capped by what it sells for)
    con.execute("UPDATE apphelper_values SET value=20 WHERE item=? AND source='DBRegionSoldPerDay'", (f"i:{RECIPE}",))
    assert O.vendor_flips(con, addons, 0.2)[0]["sell"] == 34000


POT, ELIX, FOOD, ODD = 13446, 13452, 13931, 13928   # (the foods: raid buff foods, raidprep.BUFF_FOODS)


def _raid_prices():
    rows = [  # item, subclass, price now, region sale, realm market, sold/day
        (POT, "Potions", 100, 200, 200, 20.0),      # steady, half what it sells for: stock up
        (ELIX, "Elixirs", 100, 200, 200, 20.0),     # same price, but falling
        (FOOD, "Food & Drink", 190, 200, 210, 50.0),  # near what it sells for: watch
        (ODD, "Food & Drink", 100, 1000, 120, 30.0),  # the region price is from busier realms; here it's 120
    ]
    return pd.DataFrame([{"item_id": i, "item_class": "Consumable", "item_subclass": s, "level": 55, "required_level": 45,
                          "price": p, "DBRegionSaleAvg": sale, "DBMarket": realm, "DBRegionSoldPerDay": spd,
                          "DBRegionSaleRate": 0.9, "name": f"item {i}"} for i, s, p, sale, realm, spd in rows])


def test_raid_prep_stocks_up_on_steady_or_dipped_cheap_ones(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {POT: (0.0, 48), ELIX: (-0.3, 48), FOOD: (0.02, 48), ODD: (0.0, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {ELIX: -0.3})
    monkeypatch.setattr(O, "rises", lambda c: {})
    con.executemany("INSERT INTO ah_last_listings VALUES (114, 'commodities', ?, ?, ?, ?, 'LONG')",
                    [(1, POT, 4, 100), (2, POT, 50, 140), (3, ELIX, 50, 100)])
    r = RP.watch(con, None, {}, 0.2, held={FOOD: 3}, prices=_raid_prices())
    got = {x["item"]: x for x in r["list"]}
    # dipped 30% (2026-11-15 flip: dips have tended to bounce): a buy too, when it's this far under what it sells for
    assert got[ELIX]["verdict"] == "buy" and got[ELIX]["dip"]
    assert got[FOOD]["verdict"] == "watch" and got[FOOD]["held"] == 3
    assert got[ODD]["verdict"] == "watch" and got[ODD]["sale"] == 120        # valued at what it sells for here
    pot = got[POT]
    # cap: 10% of 20 a day over 3 days = 6; 4 @ 100, then 2 @ 140 (190 net still clears 25% over 140)
    assert pot["verdict"] == "buy" and (pot["qty"], pot["cost"]) == (6, 680) and pot["profit"] == 6 * 190 - 680
    # (days to the raids from today: negative once they've opened, 2026-12-09)
    import datetime as _dt
    from wowgold import analytics as _A
    assert r["days"] == (_A.RAID_UNLOCK - _dt.date.today()).days


def _trainer_ranks(addons_dir):  # noqa: F811
    p = Path(addons_dir) / "SkillUpForever" / "Data" / "Trainer.lua"
    p.write_text("local _, ns = ...\nns.TrainerFees = { [2657] = { 50, 1 } }\n"
                 "ns.TrainerRanks = { [393] = { { 150, 500, 50, 0 } }, [165] = { { 150, 500, 50, 10 } } }\n", encoding="utf-8")


def test_alt_plans_mail_mats_to_who_levels_with_them_and_spare_gold_to_the_goal(con, addons):  # noqa: F811
    _trainer_ranks(addons)
    LEATHER, MEAT = 2318, 2672
    con.executemany("INSERT INTO character_xp (character, observed_at, level) VALUES (?, ?, ?)",
                    [("Tarn Ember", T0, 28), ("Oro Ember", T0, 11), ("Lira Ember", T0, 14), ("Bank Ember", T0, 1)])
    con.execute("INSERT INTO addon_purchases (character, t, item_id, qty, unit, source) VALUES ('Bank Ember', ?, 9999, 1, 100, 'flip')", (int(pd.Timestamp.now().timestamp()),))
    chars = {"Tarn Ember": {}, "Oro Ember": {"Leatherworking": {"rank": 55, "max": 75, "spells": set()},
                                         "Skinning": {"rank": 75, "max": 75, "spells": set()}},
             "Lira Ember": {"Skinning": {"rank": 93, "max": 150, "spells": set()}}}
    inv = pd.DataFrame([("Lira Ember", "bags", LEATHER, 34), ("Lira Ember", "bags", MEAT, 17), ("Lira Ember", "bank", ORE, 1)],
                       columns=["character", "location", "item_id", "quantity"])
    plans = {"Oro Ember": {"Leatherworking": {"from": 55, "capNow": 75, "stretchCap": 75,
                                             "matsNow": [{"item": LEATHER, "qty": 40, "vendor": False}]}}}
    prices = pd.DataFrame({"price": {LEATHER: 30, MEAT: 120, ORE: 50}, "DBRegionSaleAvg": {LEATHER: 28, MEAT: 124, ORE: 50},
                           "DBRegionSoldPerDay": {LEATHER: 5000, MEAT: 900, ORE: 2000},
                           "name": {LEATHER: "Light Leather", MEAT: "Stringy Wolf Meat", ORE: "Copper Ore"}})
    gold = {"Tarn Ember": 27000, "Oro Ember": 300, "Lira Ember": 17600, "Bank Ember": 12000}
    out = AL.plans(con, addons, chars, inv, plans, [], prices, gold, "Tarn Ember")
    lira = out["Lira Ember"]["todo"]
    assert lira[0] == {"kind": "mail", "title": "Mail Light Leather x34 to Oro Ember", "sub": "For Leatherworking 55 to 75",
                        "item": LEATHER, "qty": 34, "to": "Oro Ember", "value": 34 * 28}
    # Oro is capped at 75 Skinning and can't pay both trainers: Lira covers the gap first, then the rest goes to Tarn
    gold_lines = [(t["to"], t["value"]) for t in lira if t["kind"] == "gold"]
    assert gold_lines == [("Oro Ember", 700), ("Tarn Ember", 17600 - 2000 - 700)]
    # (under a gold toward the goal isn't worth the letter: 2026-12-23, the advice review, "Mail 39s 52c to Cy Frost")
    few = AL.plans(con, addons, chars, inv, plans, [], prices, dict(gold, **{"Lira Ember": 7600}), "Tarn Ember")["Lira Ember"]["todo"]
    assert [(t["to"], t["value"]) for t in few if t["kind"] == "gold"] == [("Oro Ember", 700)]
    assert [t["title"] for t in lira if t["kind"] == "sell"] == ["Sell Stringy Wolf Meat x17"]   # the 1 ore is too little
    oro = out["Oro Ember"]["todo"]
    assert oro[0]["kind"] == "train" and oro[0]["title"] == "Train Journeyman Skinning" and oro[0]["urgent"]
    assert {t["title"] for t in oro if t["kind"] == "train"} == {"Train Journeyman Skinning"}   # (Leatherworking at 55 of 75: not yet, 2026-12-23)
    # a few copper short of the fee is a kill or two away, not a letter ("Mail 55c to Lira Ember", the audit, 2026-12-22)
    near = AL.plans(con, addons, chars, inv, plans, [], prices, dict(gold, **{"Oro Ember": 945}), "Tarn Ember")["Lira Ember"]["todo"]
    assert [(t["to"], t["value"]) for t in near if t["kind"] == "gold"] == [("Tarn Ember", 15600)]
    # Bank Ember buys to resell: its gold is flip capital, so nothing to mail
    assert out["Bank Ember"]["trader"] and not [t for t in out["Bank Ember"]["todo"] if t["kind"] == "gold"]


def test_your_own_plans_keep_what_they_need_and_only_the_rest_is_mailed(con, addons):  # noqa: F811
    # 2026-12-15, the owner: "why would I mail my cloth to a char with first aid when I have tailoring?" Vzi held 47
    # Linen Cloth and his Tailoring needed 42 for its next stretch; all 47 were to go to an alt's First Aid
    LINEN = 2589
    chars = {"Tarn Ember": {"Tailoring": {"rank": 20, "max": 75, "spells": set()}},
             "Lira Ember": {"First Aid": {"rank": 60, "max": 75, "spells": set()}}}
    plans = {"Tarn Ember": {"Tailoring": {"from": 20, "capNow": 75, "stretchCap": 75,
                                       "matsNow": [{"item": LINEN, "qty": 42, "vendor": False}]}},
             "Lira Ember": {"First Aid": {"from": 60, "capNow": 75, "stretchCap": 75,
                                         "matsNow": [{"item": LINEN, "qty": 40, "vendor": False}]}}}
    prices = pd.DataFrame({"price": {LINEN: 100}, "DBRegionSaleAvg": {LINEN: 100}, "DBRegionSoldPerDay": {LINEN: 5000},
                           "name": {LINEN: "Linen Cloth"}})

    def mails(held):
        inv = pd.DataFrame([("Tarn Ember", "bags", LINEN, held)], columns=["character", "location", "item_id", "quantity"])
        out = AL.plans(con, addons, chars, inv, plans, [], prices, {}, None)
        return [(t["title"], t["qty"]) for t in out["Tarn Ember"]["todo"] if t["kind"] == "mail"]
    assert mails(47) == [("Mail Linen Cloth x5 to Lira Ember", 5)]   # (the 5 spare, not all 47)
    assert mails(42) == []                                          # (none spare)
    assert mails(82) == [("Mail Linen Cloth x40 to Lira Ember", 40)]  # (82 held, 42 kept: the 40 spare go)


def test_profession_plans_list_the_mats_for_the_next_stretch(con, addons):  # noqa: F811
    from wowgold import profplan
    _region(con, ORE, DBMarket=10, DBRegionSaleAvg=10, DBRegionSoldPerDay=500)
    _region(con, BAR, DBMarket=40, DBRegionSaleAvg=40, DBRegionSoldPerDay=500)
    chars = {"Tarn Ember": {"Mining": {"rank": 1, "max": 75, "spells": {2657}}}}
    pl = profplan.plan(con, addons, chars, "Tarn Ember", "Mining", level=28)
    assert pl["stretchCap"] == 75 and pl["matsNow"] and pl["matsNow"][0]["item"] == ORE
    assert pl["matsNow"][0]["qty"] <= pl["mats"][0]["qty"]


def test_week_in_review_splits_ah_sales_and_judges_resale_only_with_enough_sales(con, addons):  # noqa: F811
    now = T0 + 3 * 86400
    # questing: minutes around a quest turn-in, 50s coin; a trainer took 20s in one of them (spending, not income)
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', ?, 60, 100, ?)",
                    [(now - 7200 + 60 * i, 5000 if i == 0 else -2000 if i == 5 else 0) for i in range(60)])
    con.execute("INSERT INTO addon_quests VALUES ('Tarn Ember', ?, 1, 100, 0)", (now - 7000,))
    # AH: the bar is a craft (Tarn knows 2657), the ore is gathered
    con.execute("DELETE FROM tsm_sales")
    con.executemany("INSERT INTO tsm_sales VALUES ('Normal', ?, 1, ?, ?, 'x', 'Tarn Ember', ?, 'Auction', 0, 1)",
                    [(f"i:{BAR}", 2, 300, now - 100), (f"i:{ORE}", 10, 20, now - 100)])
    chars = {"Tarn Ember": {"Mining": {"rank": 50, "max": 75, "spells": {2657}}}}
    r = RV.week(con, addons, chars, 0.2, now=now)
    src = {s["key"]: s for s in r["sources"]}
    # the bars: 6s in sales, less the ore they're made from at today's prices (2026-11-14: gold is profit, not takings)
    assert src["ah_crafted"]["takings"] == 600 and src["ah_crafted"]["cost"] > 0
    assert src["ah_crafted"]["gold"] == 600 - src["ah_crafted"]["cost"] and src["ah_gathered"]["gold"] == 200
    # selling ore you mined turns loot into gold: already counted when looted, so it's apart and not "most gold"
    assert src["ah_gathered"].get("loot") and not src["ah_crafted"].get("loot")
    assert [x["key"] for x in r["sources"]][-1] == "ah_gathered"
    assert any(n.startswith("Selling loot brought in") for n in r["notes"])
    assert src["questing"]["gold"] == 5000 and 0 < src["questing"]["hours"] <= 1.0
    assert r["resale"] == []


def test_which_spot_pays_best_splits_gold_in_hand_from_loot_to_sell(con, addons, monkeypatch):  # noqa: F811
    """2026-12-10 (the owner: "which spot pays best"): each place and how you played it, by gold an hour; coin and
    loot a vendor pays most for are in hand, loot worth more on the AH is still to sell; too little play isn't listed"""
    now = T0 + 3 * 86400
    con.execute("DELETE FROM addon_minutes")
    con.execute("DELETE FROM addon_loot")
    rows = [(now - 7200 + 60 * i, 1000, "The Barrens", 0) for i in range(60)]           # an hour questing, 10s a minute
    rows += [(now - 3000 + 60 * i, 0, "Wailing Caverns", 1) for i in range(40)]          # 40 min in a dungeon
    rows += [(now - 500 + 60 * i, 5000, "Durotar", 0) for i in range(5)]                 # 5 minutes: too little
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, dungeon) VALUES ('Tarn Ember', ?, 60, 100, ?, ?, ?)", rows)
    con.executemany("INSERT INTO addon_quests VALUES ('Tarn Ember', ?, ?, 100, 0)", [(now - 7170 + 600 * i, i + 1) for i in range(6)])
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'mob', ?, 4, 'Wailing Caverns')", (now - 2900, BAR))
    # the bar sells on the AH (225c after the cut), the pelt only to a vendor (5c)
    monkeypatch.setattr(RV.ACT, "item_sources", lambda con, addons: {BAR: (225, True), 4865: (5, False)})
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'mob', 4865, 10, 'Wailing Caverns')", (now - 2800,))
    r = RV.week(con, addons, {}, 0.2, now=now)
    spots = {s["zone"]: s for s in r["spots"]}
    assert set(spots) == {"The Barrens", "Wailing Caverns"} and r["spotDays"] == RV.SPOT_DAYS
    b = spots["The Barrens"]
    assert b["mode"] == "questing" and b["coin"] == 60000 and b["hours"] == 1.0 and b["gph"] == 60000 and not b["dungeon"]
    w = spots["Wailing Caverns"]
    assert w["dungeon"] and w["ah"] == 900 and w["vendor"] == 50 and w["coin"] == 0
    assert w["gph"] == int((w["ah"] + w["vendor"]) / (40 / 60))
    assert [s["zone"] for s in r["spots"]] == sorted(spots, key=lambda z: -spots[z]["gph"])


# ============================================================================ addon

def boot(data_extra=""):
    L, ns = load_addon(DATA.replace("plan = {", "plan = {" + data_extra, 1), setup=SETUP)
    L.execute("MOCK.money = 100000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_a_sold_mail_read_again_after_taking_its_gold_is_not_counted_twice():
    L, ns = boot()
    L.execute("""MOCK.inbox = { { subject = "Auction successful: Tin Ore", name = "Tin Ore", sold = true, money = 4500, count = 20, days = 29.9 } }
      MOCK.fire('MAIL_INBOX_UPDATE')
      MOCK.inbox[1].money = 0          -- you took the gold; the mail is about to go
      MOCK.fire('MAIL_INBOX_UPDATE')""")
    db = L.globals().GoldfangDB
    assert [(o.r, o.m) for o in db.outcomes.values()] == [("sold", 4500)]


ALTS = """
  altPlans = {
    ["Tarn Ember"] = { level = 28, gold = 27000, todo = {} },
    ["Lira Ember"] = { level = 14, gold = 7600, profs = { Skinning = "93/150" }, todo = {
      { kind = "mail", title = "Mail Light Leather x34 to Oro Ember", sub = "For Leatherworking 55 to 75", item = 2318, qty = 34, to = "Oro Ember", value = 952 },
      { kind = "gold", title = "Mail 56s 00c to Tarn Ember", sub = "Toward the goal; keeps 20s 00c here", to = "Tarn Ember", value = 5600 } } },
    ["Oro Ember"] = { level = 11, gold = 300, todo = {
      { kind = "train", title = "Train Journeyman Skinning", sub = "Cap 75 to 150", prof = "Skinning", fee = 500, urgent = true } } },
    ["Bank Ember"] = { level = 1, gold = 12000, trader = true, todo = {} },
  },
  raid = { days = 26, list = {
    { item = 13446, now = 2000, low = 1900, high = 5000, sale = 3800, spd = 7.1, trend = -0.6, verdict = "falling" },
    { item = 13452, now = 1000, sale = 2000, spd = 20, trend = 0, verdict = "buy", qty = 6, cost = 6000, profit = 5400 } },
    notes = { "Dec 9 opens Onyxia (40), Barrow Deeps (10) and Hyjal Summit (20). Molten Core has no date." },
    supply = { { item = 2772, role = "levelling", who = "Tarn mines it", now = 300, trend = -0.12, verdict = "sell", held = 8 },
               { item = 14042, role = "fire", who = "only if Molten Core is announced", now = 2000, verdict = "wait" } } },
  review = { days = 7, change = 39804, chars = { ["Tarn Ember"] = 27735 },
    sources = { { key = "questing", label = "Questing", gold = 48964, hours = 4.9, gph = 9896 },
                { key = "ah_gathered", label = "AH: what you gathered", gold = 46818, n = 300 } },
    resale = { { source = "flip", bought = 7, sold = 2, profit = 145, verdict = "too few sales to judge" } },
    notes = { "Best gold per hour out in the world: Questing at 98s 96c/h over 4.9 h." },
    spotDays = 30, spots = { { zone = "Wailing Caverns", mode = "dungeon", label = "Dungeons", dungeon = true, hours = 1.5, coin = 9000, vendor = 3000, ah = 6000, gph = 12000 },
                             { zone = "The Barrens", mode = "questing", label = "Questing", hours = 0.6, coin = 2000, vendor = 400, ah = 0, gph = 4000 } } },
"""


def tab(L, which, review_tab="all"):
    # (Review's parts are tabs since 2026-12-10: "all" shows every part at once, as the page was)
    L.execute(f"GoldfangDB.settings.details = GoldfangDB.settings.details or {{}}; GoldfangDB.settings.details.reviewTab = '{review_tab}'"
              f"; GoldfangDB.settings.details.tabs = {{ market = '{review_tab}', professions = '{review_tab}' }}")
    L.execute(f"SlashCmdList.GOLDFANG('{which}')")
    out = []
    for d in L.execute("return GoldfangCurrentItems()").values():
        out.append({k: (strip(v) if isinstance(v, str) else v) for k, v in d.items()})
    return out


def line(d):
    return " | ".join(str(d[k]) for k in ("header", "note", "title", "sub", "text", "pill", "value") if d.get(k))


def test_the_character_youre_on_shows_what_it_has_now():
    """2026-12-22, the product review: your own row had the level, gold and ranks of the companion's last run"""
    L, ns = boot(ALTS)
    L.execute("UnitLevel = function() return 37 end; GetMoney = function() return 123400 end; "
              "local ns = ...; ns.LiveProfessions = function() return { Mining = { rank = 151, max = 225 } } end", ns)
    rows = tab(L, "alts")
    i = next(i for i, d in enumerate(rows) if d.get("header") == "Tarn Ember (you)")
    assert rows[i]["note"].startswith("level 37 · 12g 34s")
    assert [(t.label, t.value) for t in rows[i + 1]["tiles"].values()] == [("Mining", "151/225")]


def test_alts_tab_lists_each_characters_errands_you_first():
    L, ns = boot(ALTS)
    rows = tab(L, "alts")
    heads = [d["header"] for d in rows if d.get("header")]
    assert heads[0] == "Tarn Ember (you)" and set(heads[1:]) == {"Lira Ember", "Bank Ember", "Oro Ember"}
    mail = next(d for d in rows if d.get("title") == "Mail Light Leather x34 to Oro Ember")
    assert mail["item"] == 2318 and "Leatherworking 55 to 75" in mail["sub"]
    train = next(d for d in rows if d.get("title") == "Train Journeyman Skinning")
    assert train["pill"] == "capped"
    assert any("Keeps its gold" in (d.get("text") or "") for d in rows)


def test_week_tab_shows_sources_and_says_when_its_too_early_to_judge():
    L, ns = boot(ALTS)
    rows = [line(d) for d in tab(L, "week")]
    assert any(r.startswith("Questing") and "4.9 h" in r for r in rows)
    # (the resale results are Flips' since 2026-12-11, "Did your flips pay?": not on Review too)
    assert not any("Did resale pay?" in r for r in rows)
    assert any("Best gold per hour" in r for r in rows)


def test_week_tab_lists_which_spot_pays_best():
    L, ns = boot(ALTS)
    rows = [line(d) for d in tab(L, "week")]
    i = next(i for i, r in enumerate(rows) if r.startswith("Which spot pays best"))
    assert "last 30 days" in rows[i]
    assert rows[i + 1].startswith("Wailing Caverns | Dungeons · 1.5 h · 1g 20s in hand · 60s 00c to sell on the AH | best")
    assert rows[i + 2].startswith("The Barrens | Questing · 0.6 h · 24s 00c in hand | little data") and "to sell" not in rows[i + 2]


def test_market_tab_has_raid_prep_with_a_verdict_per_item():
    L, ns = boot(ALTS)
    rows = tab(L, "market")
    assert any(d.get("header") == "Raid prep" for d in rows)
    pills = [d.get("pill") for d in rows if d.get("item") in (13446, 13452)]
    assert pills == ["dipped", "stock up"]
    buy = next(d for d in rows if d.get("item") == 13452)
    assert buy["title"].endswith("x6") and buy["value"].startswith("+")


def test_on_an_alt_today_lists_its_mail_and_gold_errands():
    L, ns = boot(ALTS)
    text = strip(ns.SummaryText("Lira Ember", 100000))
    assert "Mail Light Leather x34 to Oro Ember" in text and "Mail 56s 00c to Tarn Ember" in text
    assert "Mail Light Leather" not in strip(ns.SummaryText("Tarn Ember", 100000))


def test_resale_is_capped_at_the_realms_typical_price():
    r = {"price": 1097.0, "DBRegionSaleAvg": 1097.0}
    assert O._resale(r) == 1097.0
    assert O._resale(r, realm=905.0) == 905.0          # Scroll of Liminal Passage: ~9s middle here, 11s region-wide
    assert O._resale(r, realm=float("nan")) == 1097.0


def test_flips_count_the_minimum_deposit_per_auction(con):  # noqa: F811
    from tests.test_opportunities import _commodity_ah
    # 8 Commonplace Herb Seeds: 2c of deposit by the rate, but 1s per auction by the minimum, and 41% sell
    assert O._auction_dep_lost(0.25, 8, 100, 0.415) == pytest.approx(100 * 0.585 / 0.415)
    _commodity_ah(con, [(5, 150), (3, 200), (30, 290)])
    assert O.flips(con, None, 0.2)["list"]                         # a flip without the minimum...
    assert O.flips(con, None, 0.2, dep_min=20000)["list"] == []    # ...gone once a deposit eats the profit


def test_week_counts_resale_as_profit_after_what_you_paid(con, addons):  # noqa: F811
    # 2026-11-14: the Week tab showed "AH: resold buys +5g 98s" (takings) while resale was -7c after what was paid
    now = T0 + 3 * 86400
    con.execute("DELETE FROM tsm_sales")
    con.execute("DELETE FROM tsm_buys")
    con.execute("INSERT INTO tsm_buys VALUES ('Normal', 'i:4000', 1, 2, 5000, 'Bob', 'Tarn Ember', ?, 'Auction', 0, 1)", (now - 7200,))
    con.execute("INSERT INTO tsm_sales VALUES ('Normal', 'i:4000', 1, 2, 4000, 'x', 'Bank Ember', ?, 'Auction', 0, 1)", (now - 100,))
    r = RV.week(con, addons, {}, 0.2, now=now)
    src = {s["key"]: s for s in r["sources"]}
    assert src["ah_resale"]["takings"] == 8000 and src["ah_resale"]["cost"] == 10000 and src["ah_resale"]["gold"] == -2000
    # three more of it sold than was ever bought: those came from play, not from a resale that cost nothing
    con.execute("INSERT INTO tsm_sales VALUES ('Normal', 'i:4000', 1, 3, 4000, 'x', 'Bank Ember', ?, 'Auction', 0, 1)", (now - 50,))
    src = {s["key"]: s for s in RV.week(con, addons, {}, 0.2, now=now)["sources"]}
    assert src["ah_resale"]["takings"] == 8000 and src["ah_other"]["gold"] == 12000 and src["ah_other"]["n"] == 3


def test_market_tab_lists_what_you_supply_for_raid_week():
    # 2026-11-14 research: Dec 9 isn't Molten Core; sell levelling mats as you go, wait on fire resistance gear
    # (2026-11-28: only the gear; fire mats are raid mats now)
    L, ns = boot(ALTS)
    rows = tab(L, "market")
    assert any("Molten Core has no date" in (d.get("text") or "") for d in rows)
    sup = {d["item"]: d for d in rows if d.get("item") in (2772, 14042)}
    assert sup[2772]["pill"] == "sell as you go" and "-12% this week" in sup[2772]["sub"] and "you hold 8" in sup[2772]["sub"]
    assert sup[14042]["pill"] == "wait" and sup[14042]["dim"]


def test_supply_verdicts_follow_role_and_trend(monkeypatch):
    import pandas as pd
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {3860: (-0.2, 48), 4304: (0.03, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {3860: -0.2})
    monkeypatch.setattr(O, "rises", lambda c: {})
    prices = pd.DataFrame([{"item_id": i, "price": 1000.0, "DBRegionSaleAvg": 900.0, "DBRegionSoldPerDay": 50.0}
                           for i in (2772, 3860, 4304, 7068)])
    got = {x["item"]: x for x in RP.supply(None, held={4304: 5}, prices=prices)}
    assert got[2772]["verdict"] == "sell"                     # a levelling mat
    assert got[3860]["verdict"] == "hold"                     # dipped 20%: hold a day for the bounce (was "sell")
    assert got[4304]["verdict"] == "watch" and got[4304]["held"] == 5
    assert got[7068]["verdict"] == "watch" and got[7068]["role"] == "raid"   # Elemental Fire: a raid mat (2026-11-28)
    assert 3858 not in got                                    # no price: left out


def test_a_rise_is_wait_to_buy_and_sell_what_you_supply(con, monkeypatch):  # noqa: F811
    """2026-11-15 flip of the steady advice: up 10%+ in 2 days has mostly fallen back, so raid prep waits on it and
    your mats say sell into it."""
    import pandas as pd
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {POT: (0.0, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {POT: 0.25, 4304: 0.3})
    con.execute("INSERT INTO ah_last_listings VALUES (114, 'commodities', 1, ?, 4, 100, 'LONG')", (POT,))
    got = {x["item"]: x for x in RP.watch(con, None, {}, 0.2, prices=_raid_prices())["list"]}
    assert got[POT]["verdict"] == "risen" and got[POT]["rise"] == 0.25 and "qty" not in got[POT]
    prices = pd.DataFrame([{"item_id": i, "price": 1000.0, "DBRegionSaleAvg": 900.0, "DBRegionSoldPerDay": 50.0} for i in (4304, 2772)])
    sup = {x["item"]: x["verdict"] for x in RP.supply(con, prices=prices)}
    assert sup == {4304: "risen", 2772: "sell"}


def test_your_own_mail_errand_goes_by_what_you_hold_now():
    """2026-12-14, the owner's bank told to "Mail Coarse Stone x129 to Code Execution": "my bank doesn't have any stone"
    (it was in the mail by then). Yours are checked against your bags and bank; another character's stay as written"""
    L, ns = boot(ALTS)
    L.execute("UnitName = function() return 'Lira', 'Ember' end")
    me = ns.PlayerName()
    assert me == "Lira Ember"
    L.execute("MOCK.counts[2318] = 0")
    assert "Mail Light Leather" not in strip(ns.SummaryText("Lira Ember", 100000))          # none left: no step
    L.execute("MOCK.counts[2318] = 12")
    assert "Mail Light Leather x12 to Oro Ember" in strip(ns.SummaryText("Lira Ember", 100000))   # what you have
    L.execute("MOCK.counts[2318] = 50")
    assert "Mail Light Leather x34 to Oro Ember" in strip(ns.SummaryText("Lira Ember", 100000))   # as planned


def test_raid_stock_up_buys_no_more_than_is_listed_and_counts_the_minimum_deposit(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(O, "price_trends", lambda c, days=7: {POT: (0.0, 48)})
    monkeypatch.setattr(O, "dips", lambda c: {})
    monkeypatch.setattr(O, "rises", lambda c: {})
    p = _raid_prices().assign(listed_qty=4, buy_price=110.0)   # no listings of its own (the price feed's houses)
    got = next(x for x in RP.watch(con, None, {}, 0.0, prices=p)["list"] if x["item"] == POT)
    # the cap is 6, 4 are listed at 1s 10c; each nets 1s 90c: 4 x 190 - 440
    assert (got["qty"], got["cost"], got["profit"]) == (4, 440, 320)
    # a 1s minimum on the one auction of 6, lost 1 time in 9: 190 - 11/6 = 188.1, under the 25% asked at 151 a unit
    p = _raid_prices().assign(buy_price=151.0, price=151)
    kept = next(x for x in RP.watch(con, None, {}, 0.0, prices=p)["list"] if x["item"] == POT)
    less = next(x for x in RP.watch(con, None, {}, 0.0, prices=p, dep_min=100)["list"] if x["item"] == POT)
    assert kept["verdict"] == "buy" and less["verdict"] == "watch"


def test_a_craft_two_of_yours_can_make_gets_its_materials_once(con, addons):  # noqa: F811
    """2026-12-22, the product review: each was mailed the whole lot. The one who already holds most of them makes it"""
    prices = pd.DataFrame([{"item_id": BAR, "price": 5000.0, "DBRegionSaleAvg": 5000.0, "DBRegionSoldPerDay": 50.0, "name": "Bar"}]).set_index("item_id")
    inv = pd.DataFrame([{"character": "Tarn Ember", "item_id": BAR, "location": "bags", "quantity": 60},
                        {"character": "Lira Ember", "item_id": BAR, "location": "bags", "quantity": 3}])
    crafts = [{"name": "Thing", "who": "Bank Ember, Lira Ember", "suggest": 10, "reagents": [{"item": BAR, "qty": 2}]}]
    out = AL.plans(con, addons, {}, inv, {}, crafts, prices, {}, None)
    mails = [(c, t["to"], t["qty"]) for c, p in out.items() for t in p["todo"] if t["kind"] == "mail"]
    assert mails == [("Tarn Ember", "Lira Ember", 17)]   # (it holds 3 of the 20)


def test_a_character_forgotten_in_game_counts_nowhere(con, monkeypatch):  # noqa: F811
    """2026-12-22, the product review: a deleted character's last gold and bags counted for good"""
    from wowgold import addon as W
    from wowgold import advisor
    from wowgold import analytics as A
    con.executemany("INSERT INTO gold_observations (character, observed_at, copper, source) VALUES (?, ?, 5000000, 'goldfang')", [("Gone Ember", T0), ("Tarn Ember", T0)])
    con.execute("INSERT INTO character_xp VALUES ('Gone Ember', ?, 11, 0, 8800, 3600)", (T0,))
    con.execute("INSERT INTO inventory_snapshots (character, observed_at, location, item_id, quantity) VALUES ('Gone Ember', ?, 'bags', ?, 7)", (T0, BAR))
    seen = lambda: ("Gone Ember" in W.alt_gold(con), "Gone Ember" in advisor.levels(con), "Gone Ember" in set(A.inventory_value(con)["character"]))
    assert seen() == (True, True, True)
    monkeypatch.setattr(A, "_goldfang_db", lambda c: {"gone": {"Gone Ember": 1797970000}})
    assert seen() == (False, False, False)
    assert "Tarn Ember" in W.alt_gold(con)                                           # (the others still do)
    for odd in ({"gone": [1]}, {"gone": "x"}, {}, None):                    # (a save with something else there)
        monkeypatch.setattr(A, "_goldfang_db", lambda c, odd=odd: odd)
        assert seen() == (True, True, True)
