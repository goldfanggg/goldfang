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
