"""wowgold.profplan: a crafting profession as an investment (realistic levelling cost, what it earns once there)."""
import pandas as pd
import pytest

from wowgold import analytics as A
from wowgold import profplan as P
from wowgold import skillup

BS = {v: k for k, v in skillup.SKILL_LINES.items()}["Blacksmithing"]
BAR, SWORD, HELM, GAUNTLETS = 1, 10, 20, 30


def _setup(monkeypatch, sword_spd=10.0):
    R = {101: {"skill_line": BS, "reagents": [(BAR, 2)], "output": (SWORD, 1)},      # skill-up recipe, cheap
         102: {"skill_line": BS, "reagents": [(BAR, 4)], "output": (HELM, 1)},       # trainable at 120
         103: {"skill_line": BS, "reagents": [(BAR, 6)], "output": (GAUNTLETS, 1)}}  # drop recipe: no skill data
    T = {"Thresholds": {101: [100, 110, 120, 140], 102: [120, 130, 140, 160]},
         "TrainerFees": {102: [500, 120]},
         "TrainerRanks": {BS: [[150, 450, 50, 10], [225, 4500, 125, 20], [300, 50000, 200, 35]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 50, HELM: 80, GAUNTLETS: 100}))
    prices = pd.DataFrame([
        {"item_id": BAR, "price": 100.0, "DBRegionSaleAvg": 100.0, "DBRegionSoldPerDay": 1000.0, "name": "Bar"},
        {"item_id": SWORD, "price": 260.0, "DBRegionSaleAvg": 250.0, "DBRegionSoldPerDay": sword_spd, "name": "Sword"},
        {"item_id": HELM, "price": 600.0, "DBRegionSaleAvg": 600.0, "DBRegionSoldPerDay": 5.0, "name": "Helm"},
        {"item_id": GAUNTLETS, "price": 3000.0, "DBRegionSaleAvg": 2000.0, "DBRegionSoldPerDay": 4.0, "name": "Gauntlets"}])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)


def _chars(rank=100, cap=150):
    return {"Tarn Ember": {"Blacksmithing": {"rank": rank, "max": cap, "spells": [101]}}}


def test_products_resell_only_as_the_market_absorbs_them(monkeypatch):
    # Swords: 2 bars (2s) each, sell for 2s 50c (2s 37c after the cut); the market takes 10% x 10/day x 7 = 7 of them
    _setup(monkeypatch)
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    assert pl["to"] == 110 and pl["path"] == [{"item": SWORD, "name": "Sword", "n": 10}]
    # 10 crafts x 2s of bars; 7 resold at 2s 37.5c, 3 vendored at 50c: net = 20s - 16s 62c - 1s 50c
    assert pl["capital"] == 2000 and pl["net"] == pytest.approx(2000 - 7 * 237.5 - 3 * 50, abs=1)
    # a market that takes none: everything goes to the vendor
    _setup(monkeypatch, sword_spd=0.5)
    assert P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)["net"] == 2000 - 10 * 50


def test_ranks_are_trained_at_the_cap_and_stop_at_your_level(monkeypatch):
    _setup(monkeypatch)
    pl = P.plan(None, None, _chars(140, 150), "Tarn Ember", "Blacksmithing", level=28, target=300)
    ranks = [t for t in pl["training"] if "cap" in t]
    assert ranks == [{"cap": 225, "fee": 4500, "level": 20, "skill": 125}]   # Expert at 150 (you're 28), trainable from 125
    assert {"recipe": "Helm", "fee": 500} in pl["training"]                 # Helm learned when it's the better skill-up
    assert pl["to"] <= 160 and "no recipe" in pl["stop"]                    # nothing left that gives skill-ups
    low = P.plan(None, None, _chars(149, 150), "Tarn Ember", "Blacksmithing", level=15, target=300)
    assert low["to"] == 150 and low["stop"] == "the next rank (to 225) needs level 20"


def test_earnings_list_profit_and_how_many_the_market_takes(monkeypatch):
    _setup(monkeypatch)
    e = {x["name"]: x for x in P.plan(None, None, _chars(), "Tarn Ember", "Blacksmithing", level=28)["earn"]}
    # Gauntlets: sells for 20s (not the 30s listings), 6 bars = 6s: +13s each; the market takes ~2.8 a week
    g = e["Gauntlets"]
    assert g["profit"] == 1300 and g["per_week"] == pytest.approx(2.8) and g["skill"] is None and g["source"] == "recipe"
    assert "Sword" not in e                                                   # +37c a craft isn't a reason to level


def test_each_milestone_says_what_to_craft_in_order_and_what_mats_to_get(monkeypatch):
    # 2026-11-14: "do I buy mats, what mats, what do I create?" The tab listed only totals for the whole climb.
    _setup(monkeypatch)
    ORE = 2
    R = A._skillup(None)[1]
    R[901] = {"skill_line": 186, "reagents": [(ORE, 1)], "output": (BAR, 1)}          # Mining: smelt a bar from ore
    prices = A.current_prices(None)
    prices.loc[len(prices)] = {"item_id": ORE, "price": 30.0, "DBRegionSaleAvg": 30.0, "DBRegionSoldPerDay": 500.0, "name": "Ore"}
    chars = _chars(100, 150)
    chars["Tarn Ember"]["Mining"] = {"rank": 50, "max": 75, "spells": [901]}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=28, target=300)
    m = pl["milestones"][0]
    assert m["steps"][0]["item"] == SWORD and m["steps"][0]["from"] == 100
    assert m["steps"][0]["reagents"] == [{"item": BAR, "name": "Bar", "qty": 2}]
    assert [s["to"] for s in m["steps"]] == sorted(s["to"] for s in m["steps"])     # in skill order
    assert sum(s["n"] for s in m["steps"]) >= m["skill"] - 100
    bar = next(x for x in m["mats"] if x["item"] == BAR)
    # the bar costs 1s on the AH; this Miner smelts it from 30c of ore
    assert bar["price"] == 100 and bar["make"]["prof"] == "Mining" and bar["make"]["cost"] == 30
    # a plan that stops between milestones still lists the crafts up to there
    low = P.plan(None, None, _chars(130, 140), "Tarn Ember", "Blacksmithing", level=5, target=300)   # 150 needs level 10
    assert low["to"] == 140 and low["milestones"][-1]["skill"] == 140 and low["milestones"][-1]["steps"]


def test_reagents_you_hold_are_used_before_any_are_bought(monkeypatch):
    # 2026-12-08, the owner's Cooking at 75: "Rainbow Fin Albacore x95, need 32 Raw Rainbow Fin Albacore" with 57 Raw
    # Longjaw Mud Snapper in the bags. At market prices Albacore was half a copper a craft better (it resells for more),
    # so the plan bought fish rather than cook the Longjaw you had. Your stock goes first; buying wins only when it
    # clearly saves (OWN_SAVE_SHARE, as for mats made from your own stock)
    COOK = {v: k for k, v in skillup.SKILL_LINES.items()}["Cooking"]
    RAW_ALB, RAW_LJ, ALB, LJ = 6361, 6289, 5095, 4592
    R = {7213: {"skill_line": COOK, "reagents": [(RAW_ALB, 1)], "output": (ALB, 1)},
         7752: {"skill_line": COOK, "reagents": [(RAW_LJ, 1)], "output": (LJ, 1)}}
    T = {"Thresholds": {7213: [50, 90, 110, 130], 7752: [50, 90, 110, 130]}, "TrainerFees": {},
         "TrainerRanks": {COOK: [[150, 500, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {ALB: 2, LJ: 1}))
    prices = pd.DataFrame([
        {"item_id": RAW_ALB, "price": 10.0, "DBRegionSaleAvg": 10.0, "DBRegionSoldPerDay": 1179.0, "name": "Raw Rainbow Fin Albacore"},
        {"item_id": RAW_LJ, "price": 4.0, "DBRegionSaleAvg": 4.0, "DBRegionSoldPerDay": 2872.0, "name": "Raw Longjaw Mud Snapper"},
        {"item_id": ALB, "price": 17.0, "DBRegionSaleAvg": 17.0, "DBRegionSoldPerDay": 566.0, "name": "Rainbow Fin Albacore"},
        {"item_id": LJ, "price": 10.0, "DBRegionSaleAvg": 10.0, "DBRegionSoldPerDay": 1793.0, "name": "Longjaw Mud Snapper"}])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    chars = {"Tarn Ember": {"Cooking": {"rank": 75, "max": 150, "spells": [7213, 7752]}}}
    # nothing held: the market's pick, Albacore all the way
    bare = P.plan(None, None, chars, "Tarn Ember", "Cooking", level=24, target=125)
    assert [s["item"] for s in bare["milestones"][0]["steps"]] == [ALB]
    # 63 Albacore and 57 Longjaw held: both used, no fish bought
    pl = P.plan(None, None, chars, "Tarn Ember", "Cooking", level=24, target=125, stock={RAW_ALB: 63, RAW_LJ: 57})
    steps = pl["milestones"][0]["steps"]
    assert {s["item"] for s in steps} == {ALB, LJ}
    assert sum(s["n"] for s in steps if s["item"] == ALB) <= 63 + 1
    assert pl["capital"] == 0


def _cooking(monkeypatch, wolf_raw, charred=5):
    """Cooking at 75 as the owner had it: Albacore and Longjaw (gray at 130), and Charred Wolf Meat (25% at 75, gray
    at 82), its Stringy Wolf Meat at wolf_raw copper"""
    COOK = {v: k for k, v in skillup.SKILL_LINES.items()}["Cooking"]
    R = {7213: {"skill_line": COOK, "reagents": [(6361, 1)], "output": (5095, 1)},
         7752: {"skill_line": COOK, "reagents": [(6289, 1)], "output": (4592, 1)},
         2538: {"skill_line": COOK, "reagents": [(2672, 1)], "output": (2679, 1)}}
    T = {"Thresholds": {7213: [50, 90, 110, 130], 7752: [50, 90, 110, 130], 2538: [1, 55, 68, 82]}, "TrainerFees": {},
         "TrainerRanks": {COOK: [[150, 500, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {5095: 2, 4592: 1, 2679: 1, 2672: 4}))
    rows = [(6361, 10.0, 1179.0, "Raw Rainbow Fin Albacore"), (6289, 4.0, 2872.0, "Raw Longjaw Mud Snapper"),
            (5095, 17.0, 566.0, "Rainbow Fin Albacore"), (4592, 10.0, 1793.0, "Longjaw Mud Snapper"),
            (2672, float(wolf_raw), 812.0, "Stringy Wolf Meat"), (2679, float(charred), 165.0, "Charred Wolf Meat")]
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": s, "name": n}
                           for i, p, s, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    return {"Tarn Ember": {"Cooking": {"rank": 75, "max": 150, "spells": [7213, 7752, 2538]}}}


def test_stock_that_goes_gray_soonest_is_used_first_when_its_worth_using(monkeypatch):
    # 2026-12-08, the owner: Charred Wolf Meat "should have been suggested first as they wouldnt give a skill up for
    # much longer". Wolf meat worth next to nothing: cooked first, while it still gives points
    chars = _cooking(monkeypatch, wolf_raw=2, charred=1)
    pl = P.plan(None, None, chars, "Tarn Ember", "Cooking", level=24, target=125, stock={6361: 63, 6289: 57, 2672: 20})
    steps = pl["milestones"][0]["steps"]
    # (14 of the 20: about 3 points at 25% and falling; the last 6 can't make a whole point, so they're listed to sell)
    assert steps[0]["item"] == 2679 and steps[0]["from"] == 75 and steps[0]["n"] == 14
    assert steps[1]["item"] == 5095 and pl["capital"] == 0
    assert next(u for u in pl["unused"] if u["item"] == 2672)["qty"] == 6


def test_stock_worth_more_sold_stays_out_and_the_plan_says_sell_it(monkeypatch):
    # the owner's real prices: Stringy Wolf Meat sells for ~1s, Charred Wolf Meat for 5c, 25% a point at 75: ~4s a
    # point. Left out, and named with what it sells for (2026-12-08: "now I have the meat but no use for it?")
    chars = _cooking(monkeypatch, wolf_raw=102)
    pl = P.plan(None, None, chars, "Tarn Ember", "Cooking", level=24, target=125, stock={6361: 63, 6289: 57, 2672: 20})
    assert all(s["item"] != 2679 for m in pl["milestones"] for s in m["steps"])
    wolf = next(u for u in pl["unused"] if u["item"] == 2672)
    assert wolf["qty"] == 20 and wolf["ah"] == 96 and wolf["name"] == "Stringy Wolf Meat"
