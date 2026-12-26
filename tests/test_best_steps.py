"""The Gold page's best eight steps, the rest under "More", and what to bank for a climb's later steps (2026-12-23, the
owner's answers after the advice review)."""
import pytest

pytest.importorskip("lupa")
from tests.test_advice_review import DATA, _climbs, _plan_of  # noqa: E402


def _model(ns, L, steps):
    """steps: [(key, gain or None)]"""
    L.execute("""local ns, keys, gains = ...
      ns.MinuteWorth = function() return 100 end
      ns.summaryModel = { steps = {}, notes = {} }
      for i = 1, #keys do ns.summaryModel.steps[i] = { n = i, text = keys[i], notes = {},
        meta = { key = keys[i], title = "T " .. keys[i], gain = gains[i] or nil } } end
      ns.BestSteps(ns.summaryModel)""", ns, L.table_from([k for k, _ in steps]), L.table_from([g or False for _, g in steps]))
    m = ns.summaryModel
    return [s.meta.key for s in m.steps.values()], m.more


MANY = [("bank:x", 50), ("ahbuy:1", None), ("Craft 2 Bags", 90), ("post:x", 900), ("train:Tarn:Mining", None), ("vflip:1:2", 40),
        ("alt:letter:Lira", None), ("writs", 5000), ("run:Iron", None), ("keep:1,2", None), ("quest", None)]


def test_eight_steps_show_the_best_ones_in_their_order():
    L, ns, _ = _plan_of(DATA, 30, 900)
    keys, more = _model(ns, L, MANY)
    # the auction house round stays whole, what you do between stays, and the few silver wait under More
    assert keys == ["bank:x", "ahbuy:1", "Craft 2 Bags", "post:x", "train:Tarn:Mining", "writs", "run:Iron", "quest",
                    "vflip:1:2", "alt:letter:Lira", "keep:1,2"] and more == 3
    assert [s.n for s in ns.summaryModel.steps.values()] == list(range(1, 12))
    # gold comes before "Quest toward level 40", which the guide shows anyway (5g of writs were under More)
    keys, _ = _model(ns, L, [(k, 5000 if k.startswith(("vflip", "alt")) else g) for k, g in MANY])
    assert "quest" in keys[8:] and "vflip:1:2" in keys[:8] and "writs" in keys[:8]
    assert _model(ns, L, MANY[:8]) == ([k for k, _ in MANY[:8]], None)                      # (eight: nothing to fold)


def test_the_rest_open_under_more_and_stay_open():
    L, ns, _ = _plan_of(DATA, 30, 900)
    _model(ns, L, MANY)
    rows = lambda: [dict(r) for r in ns.P.todayItems(ns.PlayerName()).values()]              # noqa: E731
    shut = rows()
    fold = next(r for r in shut if r.get("title") == "More (3)")
    assert [r["num"] for r in shut if r.get("num")] == list(range(1, 9)) and "T vflip:1:2" in fold["sub"]
    fold["onClick"]()
    assert [r["num"] for r in rows() if r.get("num")] == list(range(1, 12))
    assert L.eval("GoldfangDB.settings.todayMoreOpen") is True


PLAN = ("Leatherworking = { from = 100, milestones = { { skill = 110, net = -1, capital = 1, steps = { { item = 1, n = 5, from = 100, to = 110, "
        "reagents = { { item = 2318, qty = 1 } } } }, mats = { { item = 2318, qty = 5, price = 30 } } }, "
        "{ skill = 200, net = -1, capital = 1, steps = { { item = 3, n = 90, from = 110, to = 200, reagents = { { item = 2319, qty = 1 } } } }, "
        "mats = { { item = 2319, qty = 90, price = 90 } } } } }")


def _later(counts, lua=""):
    L, ns = _climbs(PLAN, {"Leatherworking": 100})
    for i, n in counts.items():
        L.execute(f"MOCK.counts[{i}] = {n}")
    L.execute("C_Item.GetItemMaxStackSizeByID = function() return 20 end")
    if lua:
        L.execute(lua, ns)
    ns.CraftKeepReset()
    got = ns.BankLater()
    ns.SummaryText(ns.PlayerName(), 900)
    step = next(((s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values() if "Put in" in (s.meta.sub or "") + (s.meta.title or "")), None)
    return [(x.item, x.qty, x.slots) for x in got[0].values()], step


def test_mats_for_later_go_to_the_bank_and_the_batch_stays():
    got, step = _later({2318: 5, 2319: 80})
    assert got == [(2319, 80, 4)]                                                             # (the 5 for now stay in your bags)
    assert step[0] == "Put in the bank" and "x80" in step[1] and "frees 4 bag slots" in step[1]


def test_what_a_climb_wont_use_isnt_banked_and_a_slot_or_two_is_no_trip():
    assert _later({2319: 150})[0] == [(2319, 90, 5)]                                          # (the other 60 are for sale)
    got, step = _later({2319: 30})
    assert got == [(2319, 30, 2)] and step is None


def test_on_a_bank_trip_already_planned_it_is_the_next_step():
    got, step = _later({2319: 40}, "local ns = ...; ns.BankToSell = function() return { { item = 2318, qty = 40 } }, 90000, {}, 0 end")
    assert got == [(2319, 40, 2)] and step[0] == "Put in the bank"                             # (two slots are enough then)


def test_a_mat_to_mail_or_for_a_quest_stays_in_the_bags():
    got, _ = _later({2319: 80}, "local ns = ...; ns.ForOthers = function() return { [2319] = 30 } end; ns.QuestKeep = function() return 10 end")
    assert got == [(2319, 40, 2)]
