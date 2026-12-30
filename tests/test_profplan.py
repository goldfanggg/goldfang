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
    # Gauntlets: sells for 20s (not the 30s listings), 6 bars = 6s, a lost deposit of 20c: +12s 80c each; the market takes ~2.8 a week
    g = e["Gauntlets"]
    assert g["profit"] == 1280 and g["per_week"] == pytest.approx(2.8) and g["skill"] is None and g["source"] == "recipe"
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
    # (where it turns yellow and gray: the checklist counts what's left by the chance of each point, 2026-12-20)
    assert m["steps"][0]["yg"] == [110, 140]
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
    # nothing held: the market's pick, one fish all the way (since 2026-12-14 its resale counted at RESALE_SURE, the
    # cheaper Longjaw: Albacore's half a copper a craft better came from reselling it at full price)
    bare = P.plan(None, None, chars, "Tarn Ember", "Cooking", level=24, target=125)
    assert len({s["item"] for s in bare["milestones"][0]["steps"]}) == 1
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
    # (the first of the 20 while a point costs under STOCK_RATIO times the fish's, 2026-12-14: 9 at 25% and falling; the
    # rest are listed to sell. 14 before the ratio)
    assert steps[0]["item"] == 2679 and steps[0]["from"] == 75 and 8 <= steps[0]["n"] <= 14
    assert steps[1]["item"] in (5095, 4592) and pl["capital"] == 0
    assert next(u for u in pl["unused"] if u["item"] == 2672)["qty"] == 20 - steps[0]["n"]


def test_stock_worth_more_sold_stays_out_and_the_plan_says_sell_it(monkeypatch):
    # the owner's real prices: Stringy Wolf Meat sells for ~1s, Charred Wolf Meat for 5c, 25% a point at 75: ~4s a
    # point. Left out, and named with what it sells for (2026-12-08: "now I have the meat but no use for it?")
    chars = _cooking(monkeypatch, wolf_raw=102)
    pl = P.plan(None, None, chars, "Tarn Ember", "Cooking", level=24, target=125, stock={6361: 63, 6289: 57, 2672: 20})
    assert all(s["item"] != 2679 for m in pl["milestones"] for s in m["steps"])
    wolf = next(u for u in pl["unused"] if u["item"] == 2672)
    assert wolf["qty"] == 20 and wolf["ah"] == 96 and wolf["name"] == "Stringy Wolf Meat"


def test_mats_you_can_make_from_what_you_hold_are_made_not_bought_and_their_inputs_not_sold(monkeypatch):
    """2026-12-14, the owner's Blacksmithing at 36: "Why is this saying for me to buy mats that I either have myself or
    can craft?": 79 Rough Grinding Stones to buy with 160 Rough Stone in the bank (and the Rough Stone on the sell
    list), and Silver Bars to buy with Silver Ore mined after the companion's run"""
    MINING = {v: k for k, v in skillup.SKILL_LINES.items()}["Mining"]
    STONE, GRIND, ORE, SBAR = 2835, 3470, 2775, 2842
    R = {101: {"skill_line": BS, "reagents": [(BAR, 2), (GRIND, 1), (SBAR, 1)], "output": (SWORD, 1)},
         104: {"skill_line": BS, "reagents": [(STONE, 2)], "output": (GRIND, 1)},          # Rough Grinding Stone
         201: {"skill_line": MINING, "reagents": [(ORE, 1)], "output": (SBAR, 1)}}          # Smelt Silver
    T = {"Thresholds": {101: [100, 110, 120, 140]}, "TrainerFees": {},
         "TrainerRanks": {BS: [[150, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 50}))
    rows = [(BAR, 100.0, "Bar"), (SWORD, 260.0, "Sword"), (STONE, 6.0, "Rough Stone"), (GRIND, 6.0, "Rough Grinding Stone"),
            (ORE, 600.0, "Silver Ore"), (SBAR, 537.0, "Silver Bar")]   # (ore dearer: no make from bought ore)
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": 1000.0, "name": n}
                           for i, p, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 100, "max": 150, "spells": [101, 104]},
                            "Mining": {"rank": 131, "max": 150, "spells": [201]}}}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=125, stock={STONE: 160})
    mats = {m["item"]: m for m in pl["milestones"][0]["mats"]}
    grind = mats[GRIND]
    assert grind["own"]["prof"] == "Blacksmithing" and grind["own"]["n"] > 0          # made from your Rough Stone
    assert [r["inputs"] for r in grind["own"]["recipes"]] == [[{"item": STONE, "qty": 2}]]
    spare = {u["item"]: u["qty"] for u in pl.get("unused") or []}                         # and on the sell list only
    assert grind["own"]["n"] >= grind["qty"] - 1 and spare.get(STONE, 0) == 160 - 2 * grind["qty"]   # what's left over
    sbar = mats[SBAR]                                                                    # no ore held when planned:
    assert sbar["own"]["prof"] == "Mining" and sbar["own"]["n"] == 0                     # the smelt is still there,
    assert sbar["own"]["recipes"][0]["inputs"] == [{"item": ORE, "qty": 1}]              # for ore you pick up


def test_the_climb_makes_the_mats_it_uses_for_its_skill_ups(monkeypatch):
    """2026-12-14, the owner at Blacksmithing 38: "why is it suggesting making daggers over the grinding stone at this
    level?": 77 Rough Grinding Stones to buy for the climb's daggers and rods, 156 Rough Stone on the sell list, and the
    stones (orange to 45) worth only their vendor price as a skill-up. A mat the climb uses that this profession makes
    is made first, as a step, while it still gives skill-ups: it's made anyway"""
    STONE, GRIND, DUST, FILL = 2835, 3470, 50, 51
    R = {101: {"skill_line": BS, "reagents": [(BAR, 2), (GRIND, 1)], "output": (SWORD, 1)},    # a dagger: pays, 3 a week
         104: {"skill_line": BS, "reagents": [(STONE, 2)], "output": (GRIND, 1)},             # Rough Grinding Stone
         108: {"skill_line": BS, "reagents": [(DUST, 1)], "output": (FILL, 1)}}               # a cheap filler
    T = {"Thresholds": {101: [30, 90, 100, 110], 104: [1, 45, 65, 85], 108: [1, 90, 100, 110]}, "TrainerFees": {},
         "TrainerRanks": {BS: [[75, 10, 1, 5], [150, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 150, GRIND: 0, FILL: 0}))
    rows = [(BAR, 100.0, 1000.0, "Bar"), (SWORD, 400.0, 5.0, "Sword"), (STONE, 6.0, 1000.0, "Rough Stone"),
            (GRIND, 6.0, 0.1, "Rough Grinding Stone"), (DUST, 5.0, 1000.0, "Dust"), (FILL, 1.0, 0.1, "Filler")]
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": s, "name": n}
                           for i, p, s, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 38, "max": 75, "spells": [101, 104, 108]}}}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=75, stock={STONE: 156})
    steps = pl["milestones"][0]["steps"]
    assert steps[0]["item"] == GRIND and steps[0]["from"] == 38                     # the stones the swords use, first
    assert steps[1]["item"] == SWORD                                               # then the swords that pay
    made = sum(s["n"] for s in steps if s["item"] == GRIND)
    assert made >= sum(s["n"] for s in steps if s["item"] == SWORD) > 0
    assert {m["item"]: m["qty"] for m in pl["milestones"][0]["mats"]}.get(GRIND, 0) == 0   # none to buy
    assert "_selfMats" not in pl


def test_a_mat_the_climb_uses_is_made_first_only_while_yellow_and_for_the_next_stretch(monkeypatch):
    """2026-12-14, the owner at 84: "Make Coarse Grinding Stone x54, 84 to 90: you think this is a wise move for 6
    skills?" (green, one point in ten; and 133 made for the whole climb when 48 were used in the next stretch)"""
    STONE, GRIND, DUST, FILL = 2835, 3470, 50, 51
    R = {101: {"skill_line": BS, "reagents": [(BAR, 2), (GRIND, 1)], "output": (SWORD, 1)},
         104: {"skill_line": BS, "reagents": [(STONE, 2)], "output": (GRIND, 1)},
         108: {"skill_line": BS, "reagents": [(DUST, 1)], "output": (FILL, 1)}}
    T = {"Thresholds": {101: [30, 90, 100, 110], 104: [50, 50, 70, 90], 108: [1, 90, 100, 110]}, "TrainerFees": {},
         "TrainerRanks": {BS: [[150, 10, 1, 5], [225, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 150, GRIND: 0, FILL: 0}))
    rows = [(BAR, 100.0, 1000.0, "Bar"), (SWORD, 400.0, 5.0, "Sword"), (STONE, 6.0, 1000.0, "Rough Stone"),
            (GRIND, 6.0, 0.1, "Coarse Grinding Stone"), (DUST, 5.0, 1000.0, "Dust"), (FILL, 1.0, 0.1, "Filler")]
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": s, "name": n}
                           for i, p, s, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    # at 84, green: not made first; the swords' stones are made when a step needs them (a mat with its recipe)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 84, "max": 150, "spells": [101, 104, 108]}}}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=125, stock={STONE: 400})
    steps = pl["milestones"][0]["steps"]
    assert steps[0]["item"] != GRIND

    grind = next(m for m in pl["milestones"][0]["mats"] if m["item"] == GRIND)
    assert grind["own"]["prof"] == "Blacksmithing"
    # at 55, yellow: made first, as many as the next stretch uses, and the step says they're kept for later
    chars["Tarn Ember"]["Blacksmithing"]["rank"] = 55
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=75, stock={STONE: 400})
    first = pl["milestones"][0]
    assert first["steps"][0]["item"] == GRIND and first["steps"][0].get("later", 0) > 0
    used = sum(s["n"] for s in first["steps"] if s["item"] == SWORD)
    assert first["steps"][0]["later"] <= used + 1                                  # no more than the stretch uses


def test_a_placeholder_orange_start_becomes_the_trainers_skill():
    """2026-12-14, the owner: Coarse Grinding Stone "it's never orange, I think your reference is wrong" (1/50/70/90,
    taught at 50)"""
    t = {"Thresholds": {3326: [1, 50, 70, 90], 2159: [1, 70, 85, 100], 2657: [1, 25, 47, 70]},
         "TrainerFees": {3326: [225, 50], 2159: [550, 50]}}
    skillup._orange_from_trainer(t)
    assert t["Thresholds"][3326] == [50, 50, 70, 90]          # never orange, as the game's bar shows
    assert t["Thresholds"][2159] == [50, 70, 85, 100]         # orange from 50
    assert t["Thresholds"][2657] == [1, 25, 47, 70]           # no trainer (a starting recipe): as it was


def test_stock_isnt_used_to_make_more_of_what_you_already_have_spare(monkeypatch):
    """2026-12-14, the owner at 88: "Make Coarse Grinding Stone x18" at 5% beside "sell 15 Coarse Grinding Stone\""""
    STONE, GRIND, DUST, FILL = 2835, 3470, 50, 51
    R = {104: {"skill_line": BS, "reagents": [(STONE, 2)], "output": (GRIND, 1)},
         108: {"skill_line": BS, "reagents": [(DUST, 1)], "output": (FILL, 1)}}
    T = {"Thresholds": {104: [50, 50, 70, 90], 108: [1, 90, 100, 110]}, "TrainerFees": {},
         "TrainerRanks": {BS: [[150, 10, 1, 5], [225, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {GRIND: 0, FILL: 0}))
    rows = [(STONE, 6.0, 1000.0, "Coarse Stone"), (GRIND, 6.0, 0.1, "Coarse Grinding Stone"), (DUST, 5.0, 1000.0, "Dust"),
            (FILL, 1.0, 0.1, "Filler")]
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": s, "name": n}
                           for i, p, s, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 70, "max": 150, "spells": [104, 108]}}}
    # cheap stone in stock: made into stones, the gray soonest...
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=100, stock={STONE: 400})
    assert pl["milestones"][0]["steps"][0]["item"] == GRIND
    # ...but not with 15 of them already spare
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=100, stock={STONE: 400, GRIND: 15})
    assert all(s["item"] != GRIND for s in pl["milestones"][0]["steps"])


def test_when_buying_beats_making_from_your_stock_the_plan_says_so(monkeypatch):
    """2026-12-14, the owner: "Why does this say to buy silverbars when I have ore?" (Silver Ore 8s 84c, the bar ~5s 37c)"""
    MINING = {v: k for k, v in skillup.SKILL_LINES.items()}["Mining"]
    ORE, SBAR = 2775, 2842
    R = {101: {"skill_line": BS, "reagents": [(BAR, 2), (SBAR, 1)], "output": (SWORD, 1)},
         201: {"skill_line": MINING, "reagents": [(ORE, 1)], "output": (SBAR, 1)}}
    T = {"Thresholds": {101: [30, 90, 100, 110]}, "TrainerFees": {}, "TrainerRanks": {BS: [[150, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 50}))
    rows = [(BAR, 100.0, "Bar"), (SWORD, 260.0, "Sword"), (ORE, 884.0, "Silver Ore"), (SBAR, 537.0, "Silver Bar")]
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": 500.0, "name": n}
                           for i, p, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 100, "max": 150, "spells": [101]},
                            "Mining": {"rank": 131, "max": 150, "spells": [201]}}}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=125, stock={ORE: 11})
    sbar = next(m for m in pl["milestones"][0]["mats"] if m["item"] == SBAR)
    assert "own" not in sbar and sbar["buyOver"]["item"] == ORE and sbar["buyOver"]["each"] == int(round(884 * 0.95))


def test_twenty_profitable_crafts_for_one_point_lose_to_an_orange_recipe(monkeypatch):
    """2026-12-14, the owner at 103: Copper Claymore x20 for one point, "surely the other way around is more optimal?":
    a point's profit counts once, not once a craft, and each craft costs your time (CRAFT_EFFORT a level)"""
    GREEN, ORANGE, G_ITEM, O_ITEM = 301, 302, 40, 41
    R = {GREEN: {"skill_line": BS, "reagents": [(BAR, 1)], "output": (G_ITEM, 1)},
         ORANGE: {"skill_line": BS, "reagents": [(BAR, 1)], "output": (O_ITEM, 1)}}
    T = {"Thresholds": {GREEN: [10, 20, 30, 105], ORANGE: [50, 120, 130, 140]}, "TrainerFees": {},
         "TrainerRanks": {BS: [[150, 450, 50, 10]]}}
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {G_ITEM: 1, O_ITEM: 1}))
    rows = [(BAR, 100.0, 1000.0, "Bar"), (G_ITEM, 400.0, 500.0, "Claymore"), (O_ITEM, 60.0, 500.0, "Knife")]
    prices = pd.DataFrame([{"item_id": i, "price": p, "DBRegionSaleAvg": p, "DBRegionSoldPerDay": s, "name": n}
                           for i, p, s, n in rows])
    monkeypatch.setattr(A, "current_prices", lambda con: prices)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 103, "max": 150, "spells": [GREEN, ORANGE]}}}
    pl = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=30, target=104)
    assert [s["item"] for s in pl["milestones"][0]["steps"]] == [O_ITEM]     # the orange knife, one craft


def _twin(monkeypatch, flux_price):
    """recipe 104: recipe 101's twin (same skill range, a Shield) that also takes a Flux"""
    _setup(monkeypatch)
    SHIELD, FLUX = 40, 41
    T, R = A._skillup(None)
    R[104] = {"skill_line": BS, "reagents": [(BAR, 2), (FLUX, 1)], "output": (SHIELD, 1)}
    T["Thresholds"][104] = list(T["Thresholds"][101])
    prices = A.current_prices(None)
    prices.loc[len(prices)] = {"item_id": SHIELD, "price": 260.0, "DBRegionSaleAvg": 250.0, "DBRegionSoldPerDay": 10.0, "name": "Shield"}
    prices.loc[len(prices)] = {"item_id": FLUX, "price": flux_price, "DBRegionSaleAvg": flux_price, "DBRegionSoldPerDay": 500.0,
                               "name": "Flux"}
    chars = _chars(100, 150)
    chars["Tarn Ember"]["Blacksmithing"]["spells"] = [101, 104]
    return chars


def test_the_recipes_you_follow_stay_unless_another_is_clearly_cheaper(monkeypatch):
    """2026-12-14, the owner: "these instructions are changing all the time, set a plan so I can follow it"; the hourly
    prices swapped Golden Rod for Heavy Bronze Mace mid-stretch"""
    chars = _twin(monkeypatch, 10.0)                       # (the Flux: a few percent a point more)
    first = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=28, target=150)
    assert first["milestones"][0]["steps"][0]["spell"] == 101 and "changed" not in first
    kept = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=28, target=150, prev={104})
    assert kept["milestones"][0]["steps"][0]["spell"] == 104                       # (the one you follow)
    # (once the Shields the market takes are made, the Sword is clearly cheaper: that change is said)
    assert kept["changed"]["at"] > 100
    # clearly cheaper: it gives way, and says why
    chars = _twin(monkeypatch, 400.0)
    moved = P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=28, target=150, prev={104})
    assert moved["milestones"][0]["steps"][0]["spell"] == 101
    assert moved["changed"]["from"] == "Shield" and moved["changed"]["to"] == "Sword" and moved["changed"]["pct"] > 20


def test_usual_way_says_what_the_plan_saves(monkeypatch):
    # 2026-12-15, the companion's saving figure: the same climb with every mat bought and every product vendored
    _setup(monkeypatch)
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    # 10 swords: 2s of bars each, 50c back from a vendor = 15s; the plan resells 7 at the market's pace
    assert pl["usual"] == 1500 and pl["net"] < pl["usual"]
    # a market that takes none: the plan is the usual way, nothing saved
    _setup(monkeypatch, sword_spd=0.5)
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    assert pl["usual"] == pl["net"] == 1500


def _scroll_setup(monkeypatch, side=None, listed=None):
    """Blacksmithing to 160 needs the Gauntlets (no trainer teaches them): their plans from a vendor (2s) and, the
    Helm, on the AH. Before 2026-12-20 the climb stopped where the trainer's recipes ran out"""
    _setup(monkeypatch)
    T, R = A._skillup(None)
    PLANS, HELM_PLANS = 40, 41
    T["Thresholds"][103] = [140, 150, 160, 180]
    T["RecipeScrolls"] = {103: [PLANS, 140], 102: [HELM_PLANS, 120]}
    if side:
        T["VendorPatternSides"] = {PLANS: side}
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({PLANS: 200}, {SWORD: 50, HELM: 80, GAUNTLETS: 100}))
    prices = A.current_prices(None)
    prices.loc[len(prices)] = {"item_id": PLANS, "price": 900.0, "DBRegionSaleAvg": 900.0, "DBRegionSoldPerDay": 3.0,
                               "name": "Plans: Gauntlets"}
    return PLANS


def test_a_recipe_no_trainer_teaches_is_bought_from_a_vendor(monkeypatch):
    PLANS = _scroll_setup(monkeypatch)
    pl = P.plan(None, None, _chars(140, 225), "Tarn Ember", "Blacksmithing", level=40, target=180)
    assert pl["to"] == 180 and not pl["stop"]
    bought = [t for t in pl["training"] if t.get("buy")]
    assert bought == [{"recipe": "Gauntlets", "fee": 200, "buy": {"item": PLANS, "where": "vendor", "open": True, "name": "Plans: Gauntlets"}}]
    step = next(s for m in pl["milestones"] for s in m["steps"] if s["item"] == GAUNTLETS)
    assert step["learn"] == 200 and step["buy"]["where"] == "vendor"
    # the Helm is still the trainer's (its fee, not its plans' price)
    assert all(not t.get("buy") for t in pl["training"] if t.get("recipe") == "Helm")


def test_a_vendor_recipe_for_the_other_faction_isnt_bought(monkeypatch):
    _scroll_setup(monkeypatch, side="A")
    T = A._skillup(None)[0]
    # Horde: the vendor's plans aren't yours. The AH has them (3 sold a day) at 9s, a drop: not counted on since
    # 2026-12-26 ("I don think the guide should route to rare plans"): the climb stops there, and names them
    pl = P.plan(None, None, _chars(140, 225), "Tarn Ember", "Blacksmithing", level=40, target=180, faction="H")
    assert not [t for t in pl["training"] if t.get("buy")] and pl["to"] == 160
    assert pl["stop"] == "no recipe you can be sure to get gives skill-ups at 160"
    c = pl["carry"]
    assert (c["where"], c["name"], c["makes"], c["fee"], c["to"]) == ("ah", "Plans: Gauntlets", "Gauntlets", 900, 180)
    # nothing on the AH either: the climb stops as it did
    T["RecipeScrolls"] = {103: [99, 140]}
    pl = P.plan(None, None, _chars(140, 225), "Tarn Ember", "Blacksmithing", level=40, target=180, faction="H")
    assert pl["to"] < 180 and "no recipe" in pl["stop"] and "carry" not in pl


def test_a_drop_the_ah_has_plenty_of_is_counted_on(monkeypatch):
    """2026-12-27: with no drops at all Leatherworking from 1 went from 17g to 542g. Ten on your auction house isn't rare"""
    PLANS = _scroll_setup(monkeypatch, side="A")
    prices = A.current_prices(None)
    prices["listed_qty"] = float("nan")

    def climb(n, **k):
        prices.loc[prices["item_id"] == PLANS, "listed_qty"] = n
        pl = P.plan(None, None, _chars(140, 225), "Tarn Ember", "Blacksmithing", level=40, target=180, **k)
        return pl["to"], [t["buy"] for t in pl["training"] if t.get("buy")]
    ah = {"item": PLANS, "where": "ah", "open": True, "name": "Plans: Gauntlets"}
    assert climb(9, faction="H") == (160, []) and climb(float("nan"), faction="H") == (160, [])
    assert climb(10, faction="H") == (180, [ah])
    # one your vendors have a few at a time of: the AH's, once it has plenty
    A._skillup(None)[0].pop("VendorPatternSides")
    import wowgold.opportunities as O
    monkeypatch.setattr(O, "recipe_vendors", lambda *a: lambda it: ([], False))
    assert climb(9) == (160, []) and climb(10) == (180, [ah])


def test_a_recipe_on_the_ah_costs_its_cheapest_listing(monkeypatch):
    """2026-12-24, the owner, "cost doesnt match": plans worth 19s, with 85s the cheapest on their auction house"""
    PLANS = _scroll_setup(monkeypatch, side="A")
    prices = A.current_prices(None)
    prices["buy_price"] = prices["price"]
    prices.loc[prices["item_id"] == PLANS, "buy_price"] = 1200.0

    def fee():
        pl = P.plan(None, None, _chars(140, 225), "Tarn Ember", "Blacksmithing", level=40, target=180, faction="H")
        return pl["carry"]["fee"]
    assert fee() == 1200
    prices["api_min"] = float("nan")
    prices.loc[prices["item_id"] == PLANS, "api_min"] = 1150.0
    assert fee() == 1150


def test_a_recipe_on_a_long_cooldown_isnt_a_way_to_climb(monkeypatch):
    # a transmute or Mooncloth (2 to 4 days) made the climb look like a 1,000g profit: it was crafted ~100 times
    _scroll_setup(monkeypatch)
    R = A._skillup(None)[1]
    R[103]["cooldown"] = 2 * 86400
    pl = P.plan(None, None, _chars(140, 225), "Tarn Ember", "Blacksmithing", level=40, target=180)
    assert all(s["item"] != GAUNTLETS for m in pl["milestones"] for s in m["steps"])
    g = next(e for e in pl["earn"] if e["item"] == GAUNTLETS)   # still an earner at the top: 3.5 a week
    assert g["cooldown"] == 2 * 86400 and g["per_week"] <= 3.5 and g["source"] == "recipe"


def test_compare_plans_every_profession_from_one_and_keeps_it_for_hours(monkeypatch):
    import sqlite3
    _setup(monkeypatch)
    A._skillup(None)[0]["TrainerFees"][101] = [10, 1]   # (the Sword from the trainer at 1: a new character's start)
    calls = []
    real = P.plan

    def counted(*a, **k):
        calls.append(a[4])
        return real(*a, **k)
    monkeypatch.setattr(P, "plan", counted)
    con = sqlite3.connect(":memory:")
    got = P.compare_cached(con, None, 114, "H", now=1_000_000)
    rows = got["rows"]
    assert [r["prof"] for r in rows] == ["Blacksmithing"]   # (the made-up data has only Blacksmithing's recipes)
    r = rows[0]
    assert r["to"] == 160 and "no recipe" in r["stop"] and r["capital"] > 0
    assert r["train"] == 450 + 4500 and r["recipes"] == 10 + 500   # Journeyman and Expert; the Sword's and Helm's fees
    assert set(r) >= {"net", "capital", "usual", "train", "recipes", "crafts", "steps", "to", "stop", "mats", "earn"}
    n = len(calls)
    assert P.compare_cached(con, None, 114, "H", now=1_000_000 + 3600)["rows"] == rows and len(calls) == n   # kept
    P.compare_cached(con, None, 114, "H", now=1_000_000 + 13 * 3600)
    assert len(calls) == 2 * n                                                                              # 12 h on


@pytest.mark.bundled
def test_the_companion_carries_recipe_data_for_players_without_the_addon(tmp_path):
    (tmp_path / "AddOns").mkdir()
    T = skillup.load(str(tmp_path / "AddOns"))
    R = skillup.recipes(T)
    assert len(R) > 2000 and T.get("TrainerRanks") and T.get("VendorPrices") and T.get("RecipeScrolls")
    assert R[2670]["output"] == (2866, 1)   # (a Blacksmithing recipe, from the real tables)


def _bullets(monkeypatch, sword_spd=100.0):
    """the Sword made 200 a craft, as ammunition is"""
    _setup(monkeypatch, sword_spd=sword_spd)
    A._skillup(None)[1][101]["output"] = (SWORD, 200)


def test_a_batch_of_200_counts_the_market_in_items_not_crafts(monkeypatch):
    from wowgold import advisor
    _bullets(monkeypatch)
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    # 10 crafts make 2,000; the market takes 10% x 100 x 7 = 70 of them at 2s 37.5c, the other 1,930 vendor at 50c
    assert pl["net"] == pytest.approx(2000 - 70 * 237.5 - 1930 * 50, abs=1)
    assert pl["milestones"][0]["steps"][0]["ah"] == 1                       # one batch listed, not all ten
    e = next(x for x in pl["earn"] if x["item"] == SWORD)
    # a craft: 200 x (2s 37.5c less a lost deposit of 10c) - 2s of bars = 45,300c; 70 items a week are 0.35 of a craft:
    # 15,855c, 226c an item
    assert (e["profit"], e["per_week"], e["weekly"]) == (226, 70, 15855)
    # 2,000 items at 10 a day: longer than the horizon (10 crafts at 10 a day read as one day)
    assert advisor.profession_investment(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing")["sell_days"] == P.HORIZON_DAYS


def test_a_vendor_that_pays_more_than_the_auction_house_is_the_sale(monkeypatch):
    _setup(monkeypatch)
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({}, {SWORD: 500}))
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    # 10 x 2s of bars, every Sword to a vendor at 5s (the AH would bring 2s 37c)
    assert pl["net"] == 2000 - 10 * 500 and pl["milestones"][0]["steps"][0]["ah"] == 0


def test_what_a_vendor_stocks_sells_for_the_auction_houses_price_when_you_make_it(monkeypatch):
    """2026-12-23, the advice review: a climb's 54 Heavy Dynamite counted 14s each, a goblin's price for the two he has,
    where the AH pays 4s: "+5g 78s" for a stretch that comes out about even"""
    _setup(monkeypatch)
    plain = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    vsell = A.vendor_prices(None)[1]
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({SWORD: 1400}, vsell))
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    assert pl["net"] == plain["net"] and pl["milestones"][0]["steps"][0]["sale"] == 250
    # (and a vendor that asks less than the AH: nobody buys yours for more)
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({SWORD: 200}, vsell))
    pl = P.plan(None, None, _chars(100, 110), "Tarn Ember", "Blacksmithing", level=28, target=110)
    assert pl["milestones"][0]["steps"][0]["sale"] == 200


def test_what_recipes_soon_use_is_told_to_the_game(monkeypatch):
    # (`later`: what you bought is kept for these, tests/test_keep_bought.py)
    _setup(monkeypatch)
    T, R = A._skillup(None)
    R[104] = {"skill_line": BS, "reagents": [(77, 1)], "output": (40, 1)}   # learned at 151: over 50 points off
    R[105] = {"skill_line": BS, "reagents": [(78, 1)], "output": (41, 1)}   # green in 5 points
    R[106] = {"skill_line": BS, "reagents": [(79, 1)], "output": (42, 1)}   # learned at 150
    R[107] = {"skill_line": BS, "reagents": [(80, 1)], "output": (43, 1)}   # no way to learn it
    T["Thresholds"].update({104: [151, 170, 180, 190], 105: [90, 95, 105, 115], 106: [140, 170, 180, 190], 107: [100, 130, 140, 150]})
    T["TrainerFees"].update({104: [5, 151], 105: [5, 90], 106: [5, 150]})
    prices = A.current_prices(None)
    more = pd.DataFrame([{"item_id": i, "price": 50.0, "DBRegionSaleAvg": 50.0, "DBRegionSoldPerDay": 9.0, "name": str(i)}
                         for i in (40, 41, 42, 43, 77, 78, 79, 80)])
    monkeypatch.setattr(A, "current_prices", lambda con: pd.concat([prices, more], ignore_index=True))
    pl = P.plan(None, None, _chars(100, 150), "Tarn Ember", "Blacksmithing", level=28, target=150)
    assert pl["later"] == {BAR: 100, 79: 150}
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({79: 40}, {}))   # (a vendor sells it: no need to keep any)
    assert P.plan(None, None, _chars(100, 150), "Tarn Ember", "Blacksmithing", level=28, target=150)["later"] == {BAR: 100}


def _limited(monkeypatch, some=True):
    """the plans' vendors: Vharr, who has one at a time, and with `some` False one who always has them"""
    from wowgold import opportunities as O
    at = [{"map": 1434, "x": 32.4, "y": 27.9, "lvl": 30, "who": "Vharr"}]
    monkeypatch.setattr(O, "recipe_vendors", lambda con, addons, faction: lambda item: (at, not some))


def _steps(pl):
    return [s for m in pl["milestones"] for s in m["steps"]]


def test_the_climb_never_counts_on_a_recipe_vendors_have_a_few_of(monkeypatch):
    """2026-12-26, the owner, sent for Plans: Massive Iron Axe, one at a time at both its vendors: "I don think the guide
    should route to rare plans"."""
    PLANS = _scroll_setup(monkeypatch)
    _limited(monkeypatch)

    def plan(stock=None, spells=(101,)):
        chars = _chars(140, 225)
        chars["Tarn Ember"]["Blacksmithing"]["spells"] = list(spells)
        return P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=40, target=180, faction="H", stock=stock)
    pl = plan()
    assert pl["to"] == 160 and all(s["item"] != GAUNTLETS for s in _steps(pl))
    c = pl["carry"]
    assert (c["where"], c["item"], c["name"], c["fee"], c["to"]) == ("vendor", PLANS, "Plans: Gauntlets", 200, 180)
    assert c["places"][0]["who"] == "Vharr"
    # you hold the plans, or know the recipe: used, as before
    held = plan(stock={PLANS: 1})
    assert held["to"] == 180 and any(s["item"] == GAUNTLETS for s in _steps(held)) and "carry" not in held
    assert plan(spells=(101, 103))["to"] == 180
    # a vendor who always has them: counted on
    _limited(monkeypatch, some=False)
    pl = plan()
    assert pl["to"] == 180 and next(s for s in _steps(pl) if s["item"] == GAUNTLETS)["buy"]["open"] is True


def test_a_recipe_taught_only_inside_a_dungeon_isnt_counted_on(monkeypatch):
    """2026-12-26, the owner at Cooking 179, "Make Goldthorn Tea until 200", which only Henry Stern teaches, inside
    Razorfen Downs, for no fee: "I don't know the skill"."""
    _scroll_setup(monkeypatch)
    T = A._skillup(None)[0]
    T["RecipeScrolls"] = {}
    T["TrainerFees"][103] = [0, 140]

    def plan(spells=(101,), faction="H"):
        chars = _chars(140, 225)
        chars["Tarn Ember"]["Blacksmithing"]["spells"] = list(spells)
        return P.plan(None, None, chars, "Tarn Ember", "Blacksmithing", level=40, target=180, faction=faction)
    T["TrainerSets"], T["RecipeTrainerSets"] = {1: [8696], 2: [8696, 77], 3: [2818]}, {103: 1}
    pl = plan()
    assert pl["to"] == 160 and all(s["item"] != GAUNTLETS for s in _steps(pl))
    assert (pl["carry"]["where"], pl["carry"]["who"], pl["carry"]["makes"]) == ("inside", "Henry Stern", "Gauntlets")
    assert plan(spells=(101, 103))["to"] == 180                              # (known: used)
    # no fee, and nobody known to teach it
    T["RecipeTrainerSets"] = {}
    assert plan()["to"] == 160
    # another trainer has it too: free, but still something to learn, so the step says from whom
    T["RecipeTrainerSets"] = {103: 2}
    s = next(s for s in _steps(plan()) if s["item"] == GAUNTLETS)
    assert s["learn"] > 0 and not s.get("buy")
    # the other side's only trainer
    T["RecipeTrainerSets"], T["TrainerFees"][103] = {103: 3}, [500, 140]
    assert plan(faction="H")["to"] == 180 and plan(faction="A")["to"] == 160


def test_of_two_recipes_that_cost_about_the_same_the_one_in_your_city_goes_first(monkeypatch):
    from wowgold import opportunities as O
    PLANS = _scroll_setup(monkeypatch)
    T, R = A._skillup(None)
    R[104] = {"skill_line": BS, "reagents": [(BAR, 6)], "output": (GAUNTLETS, 1)}
    T["Thresholds"][104] = list(T["Thresholds"][103])
    T["RecipeScrolls"] = {103: [PLANS, 140], 104: [42, 140]}
    buy = {PLANS: 200, 42: 230}                                              # (the one across the world a little cheaper)
    monkeypatch.setattr(A, "vendor_prices", lambda addons: (buy, {SWORD: 50, HELM: 80, GAUNTLETS: 100}))
    at = {PLANS: 1434, 42: 1454}
    monkeypatch.setattr(O, "recipe_vendors", lambda con, addons, faction: lambda item: ([{"map": at[item], "x": 1, "y": 1}], True))

    def pick():
        pl = P.plan(None, None, _chars(158, 225), "Tarn Ember", "Blacksmithing", level=40, target=180, faction="H")
        return next(s for s in _steps(pl) if s.get("buy"))["buy"]["item"]
    assert pick() == 42
    buy[42] = 20000                                                          # (not when it costs far more)
    assert pick() == PLANS


@pytest.mark.bundled
def test_a_cook_at_179_gets_a_recipe_they_can_learn_with_its_vendor_named(monkeypatch, tmp_path):
    """2026-12-26, the owner on "Make Goldthorn Tea until 200", which only Henry Stern teaches, inside Razorfen Downs: "I
    don't know the skill". With the recipe data the companion ships"""
    import sqlite3
    from wowgold import gamedata as G
    COOKING, TEA, TROUT, SHANKYS, KEENA = 185, 13028, 17062, 3333, 2821
    top = tmp_path / "AddOns"
    top.mkdir()
    T, R = A._skillup(str(top))
    ids = {i for r in R.values() if r.get("skill_line") == COOKING and r.get("output") for i in [r["output"][0], *(x[0] for x in r["reagents"])]}
    others = {int(v[0]) for sp, v in T["RecipeScrolls"].items() if (R.get(int(sp)) or {}).get("skill_line") == COOKING} - {TROUT}
    monkeypatch.setattr(A, "current_prices", lambda con: pd.DataFrame(
        [{"item_id": i, "price": 100.0, "DBRegionSaleAvg": 100.0, "DBRegionSoldPerDay": 50.0, "name": f"Item {i}"} for i in sorted(ids)]))
    monkeypatch.setattr(G, "npcs", lambda a: {SHANKYS: {"map": 1454, "x": 69.8, "y": 29.2, "side": "H", "name": "Shankys"},
                                                KEENA: {"map": 1417, "x": 74.0, "y": 32.6, "side": "H", "name": "Keena"}})
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE classic_vendor (npc INTEGER, item INTEGER, maxcount INTEGER, incrtime INTEGER)")
    con.executemany("INSERT INTO classic_vendor VALUES (?, ?, 0, 0)", [(SHANKYS, TROUT)] + [(KEENA, i) for i in others])
    con.execute("CREATE TABLE items (item_id INTEGER, name TEXT, purchase_price INTEGER, sell_price INTEGER, status INTEGER)")
    con.commit()

    def plan(spells):
        chars = {"Tarn Ember": {"Cooking": {"rank": 179, "max": 225, "spells": spells}}}
        return P.plan(con, str(top), chars, "Tarn Ember", "Cooking", level=34, target=225, faction="H")
    tea = R[TEA]["output"][0]
    pl = plan([2538])
    assert pl["to"] == 225 and all(s["item"] != tea for s in _steps(pl))
    # (every recipe to learn has its vendor; the trout's, by Orgrimmar's fishing trainer, before Hammerfall's)
    learn = {s["buy"]["item"]: s["buy"] for s in _steps(pl) if s.get("buy")}
    assert learn[TROUT]["places"][0]["who"] == "Shankys" and all(b["open"] and b["places"][0]["who"] for b in learn.values())
    assert next(iter(learn)) == TROUT
    assert any(s["item"] == tea for s in _steps(plan([2538, TEA])))           # (known: used)
