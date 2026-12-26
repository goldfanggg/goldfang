"""What the 2026-12-24 play review left over, each traced to its cause."""
import math

import pandas as pd
import pytest

pytest.importorskip("lupa")
from tests import test_profplan as PP  # noqa: E402
from tests import test_writs as W  # noqa: E402
from tests.test_alts_raid_review import ALTS, boot, tab  # noqa: E402
from tests.test_next_box import boot as guide_boot  # noqa: E402
from wowgold import analytics as A  # noqa: E402
from wowgold import profplan as P  # noqa: E402
from wowgold import skillup as SU  # noqa: E402
from wowgold import stats as S  # noqa: E402

FLIP = """local ns, sell = ...
  ns.HoldsOn = function() return false end
  ns.data.plan.flips = { at = time() - 600, list = {
    { item = 2771, qty = 10, max = 250, cost = 2000, sell = 400, profit = 1800, spd = 100 } } }"""


def _titles(ns):
    ns.SummaryText(ns.PlayerName(), L_MONEY[0])
    return [s.meta.title for s in ns.summaryModel.steps.values() if s.meta and s.meta.title]


L_MONEY = [0]


@pytest.mark.parametrize("money, there", [(60000, True), (50100, False), (36472, False)])
def test_the_flip_step_and_the_flip_tab_spend_the_same_gold(money, there):
    # "Flip on the AH: 2 listings" with nothing on the tab: the step counted the reserve as gold to spend
    L, ns = boot(ALTS)
    L.execute(FLIP, ns)
    L.execute("local ns, m = ...; MOCK.money = m; ns.db.settings.reserve = 50000; ns.MinuteWorth = function() return 100 end", ns, money)
    assert int(ns.Reserve()) == 50000
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    ns.AHTab("flip")
    assert (L.execute("return GoldfangAHFrame.actionText") != "Nothing left to do here") == there
    L_MONEY[0] = money
    assert any("Flip" in t for t in _titles(ns)) == there


def test_a_flip_worth_less_than_its_clicks_is_no_step_either_and_part_of_one_counts_part():
    L, ns = boot(ALTS)
    L.execute(FLIP, ns)
    L.execute("local ns = ...; ns.MinuteWorth = function() return 100 end", ns)
    n, profit, cost, _, _ = ns.FlipSummary(1000)                 # (gold for four of the ten)
    assert (n, profit, cost) == (1, 720, 800)
    L.execute("local ns = ...; ns.MinuteWorth = function() return 9000 end", ns)
    assert ns.FlipSummary(100000)[0] == 0


def test_transmutes_are_marked_as_sharing_one_cooldown(monkeypatch):
    assert 17187 in SU.TRANSMUTES and 11479 not in SU.TRANSMUTES
    PP._setup(monkeypatch)
    names = {x["name"]: x for x in P.plan(None, None, PP._chars(), "Tarn Ember", "Blacksmithing", level=28)["earn"]}
    spell = names["Gauntlets"]["spell"]
    assert "shared" not in names["Gauntlets"]
    monkeypatch.setattr(SU, "TRANSMUTES", frozenset({spell}))
    names = {x["name"]: x for x in P.plan(None, None, PP._chars(), "Tarn Ember", "Blacksmithing", level=28)["earn"]}
    assert names["Gauntlets"]["shared"] is True


def _learn(known_weekly, shared=True):
    L, ns = boot(ALTS)
    earn = [{"item": 1, "name": "Living Essence", "skill": 275, "spell": 11, "known": True, "profit": 35000, "per_week": 7, "weekly": known_weekly,
             "cooldown": 82800, "shared": shared},
            {"item": 2, "name": "Arcanite Bar", "skill": 275, "spell": 12, "fee": 70000, "profit": 105000, "per_week": 3.5, "weekly": 367500,
             "cost": 300000, "cooldown": 169200, "shared": shared}]
    L.eval("""function(ns, earn) local me = ns.PlayerName(); ns.data.plan.profPlans = { [me] = { Alchemy = { from = 280, earn = earn } } }
      ns.LiveProfessions = function() return {} end; ns.db.settings.reserve = 0 end""")(ns, L.table_from(earn, recursive=True))
    ns.SummaryText(ns.PlayerName(), 6500000)
    return [s.meta.title for s in ns.summaryModel.steps.values() if str(s.meta and s.meta.key).startswith("learn:")]


def test_learning_a_transmute_counts_only_what_it_brings_over_the_one_you_make():
    assert _learn(100000) == ["Learn Arcanite Bar"]
    assert _learn(340000) == []                                  # (2g 75s a week more, for 7g)
    assert _learn(340000, shared=None) == ["Learn Arcanite Bar"]   # (its own cooldown: all of it)


def test_what_it_earns_says_one_transmute_or_another():
    L, ns = boot(ALTS)
    L.eval("""function(ns) local me = ns.PlayerName()
      ns.data.plan.profPlans = { [me] = { Alchemy = { from = 300, to = 300, milestones = {}, earn = {
        { item = 1, name = 'Arcanite Bar', profit = 105000, per_week = 3.5, weekly = 367500, skill = 275, shared = true },
        { item = 2, name = 'Elixir', profit = 5000, per_week = 10, weekly = 50000, skill = 275 },
        { item = 3, name = 'Living Essence', profit = 35000, per_week = 7, weekly = 245000, skill = 275, shared = true } } } } } end""")(ns)
    rows = {r["title"]: r for r in tab(L, "smithing") if r.get("title")}
    assert "instead of Arcanite Bar" in rows["Living Essence"]["sub"] and rows["Living Essence"]["value"].startswith("or ")
    assert "instead" not in rows["Arcanite Bar"]["sub"] and "instead" not in rows["Elixir"]["sub"]


def test_a_price_that_stopped_rising_is_no_mover(monkeypatch):
    # Demonsage "+10%/day" beside "1 day -2%, 3 days +2%"
    def row(i, d3, daily):
        return {"item_id": i, "days": 7, "price_now": 5000, "chg_1d": 0.01, "chg_3d": d3, "daily_trend": daily}
    tr = pd.DataFrame([row(1, 0.02, 0.10), row(2, 0.30, 0.10), row(3, 0.0, -0.14), row(4, -0.35, -0.14), row(5, math.nan, 0.10)])
    monkeypatch.setattr(A, "trends", lambda c: tr)
    m = S.movers(None, pd.DataFrame([{"item_id": i, "DBRegionSoldPerDay": 100} for i in range(1, 6)]))
    assert sorted(x["item"] for x in m["up"]) == [2, 5] and [x["item"] for x in m["down"]] == [4]


def test_margins_have_a_product_once_at_its_best(monkeypatch):
    base = {"profession": "Alchemy", "cost": 100, "revenue_net": 1, "margin": 0.1, "region_sold_per_day": 9, "thin_market": False}
    cm = pd.DataFrame([{**base, "item_id": i, "profit": p, "spell": s, "mine": m, "learnable_by": None if m else "Tarn Ember"}
                       for i, p, s, m in ((7080, 17300, 17561, False), (7080, 27500, 17563, False), (7080, 9000, 5, True), (7076, 100, 6, True))])
    monkeypatch.setattr(A, "crafting_margins", lambda *a: cm)
    monkeypatch.setattr(A, "crafting_margin_history", lambda *a, **k: pd.DataFrame())
    assert [(r["spell"], r["mine"]) for r in S.margins(None, "x", {})] == [(17563, False), (5, True), (6, True)]


def test_the_buy_tab_points_to_the_writs_without_the_companion():
    L, ns = W._boot(W.PRICES)
    L.execute("local ns = ...; ns.HasCompanion = function() return false end; GoldfangDB.settings.writBuy = nil", ns)
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    ns.AHTab("buy")
    rows = [r.title for r in L.eval("GoldfangAHFrame.rows.items").values()]
    assert rows and rows[0] == "Craftsman's Writs work without it"


def test_at_sixty_quests_go_by_their_gold():
    L, ns = boot(ALTS)
    small, big = L.table_from({"gv": 900, "gx": 10}), L.table_from({"gv": 80000, "gx": 9000})
    L.execute("UnitLevel = function() return 40 end")
    assert ns.QuestPays(small) > ns.QuestPays(big)
    L.execute("UnitLevel = function() return 60 end")
    assert ns.QuestPays(small) < ns.QuestPays(big)


def test_the_tooltip_has_one_word_on_which_way_the_price_goes():
    L, ns = boot(ALTS)
    L.execute("""local ns = ...; ns.PriceInfo = function() return { low = 100, high = 300, trend = 1.14 } end
      ns.data.items[2771].td, ns.data.items[2771].tdh, ns.data.items[2771].p = -0.55, 168, 200""", ns)
    said = " | ".join(f"{r[1]} {r[2]}" for r in ns.TooltipLines(2771).values())
    assert "down 55%" in said and "rising" not in said and "low " in said


def test_the_yards_dont_jump_where_the_line_turns_into_a_way():
    # "750 yd" on the line, then "936" with 736 to go: the search's length, a fifth over the walk, was shown as yards
    L, ns = guide_boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    L.eval("""function(ns)
      ns.WalkBusy = function() return false end
      ns.WalkLater = function(key, run, done) done(run()); return true end
      ns.WalkPath = function(c, an, aw, bn, bw) return { { an, aw }, { an + 1, (aw + bw) / 2 }, { bn, bw } },
        1.5 * math.sqrt((an - bn) ^ 2 + (aw - bw) ^ 2) end end""")(ns)
    to = L.eval("{ area = 400, x = 60, y = 45 }")
    ns.WayFromYou(to)
    via = ns.ArrowTerrainVia(to)
    assert via is not None
    _, pn, pw = ns.PlayerWorld()
    _, tn, tw = ns.WorldPos(to)
    assert via.total == pytest.approx(math.hypot(tn - pn, tw - pw), rel=0.02) and via.slow > 1.2 * via.total


def test_the_guide_says_how_many_quests_to_take_before_the_long_walk():
    # at the Sepulcher: one quest, then "your class quest" across the sea, with four more to take a few steps away. The
    # arrow found the next after each accept; the list didn't say so
    from tests.test_replan import _boot_near
    L, ns = _boot_near(0.457, 0.507, "z400 c300 a303 c303 t300 t303", [300])
    order = L.eval("""function(ns)
      local function at(x, y) return { area = 400, map = 1441, x = x, y = y } end
      ns.GuideText = function(st) return '', '', nil end
      ns.Quest = function(q) return { name = 'Q' .. q, escort = q == 5 or nil } end
      local o = { { st = { k = 'c', q = 1 }, where = at(5, 95) }, { st = { k = 'a', q = 2 }, where = at(46.5, 50.7) },
        { st = { k = 'c', q = 9 }, where = at(47, 51) }, { st = { k = 'a', q = 3 }, where = at(50, 51) },
        { st = { k = 'a', q = 4 }, where = at(95, 5) }, { st = { k = 'a', q = 5 }, where = at(47, 50) }, { st = { k = 'a', q = 6 }, where = at(48, 51) } }
      ns.GuideTakeNear(o, 0, {}, 400)
      return o end""")(ns)
    # (each beside the last; not the escort, nor the one far away. The order as before but for the first: 14 characters
    # came to 60 four hours later in all with the rest moved up too)
    assert [int(t.st.q) for t in order.values()] == [2, 1, 9, 3, 4, 5, 6]
    assert int(order[1].takeCount) == 3


def test_ore_for_a_climb_isnt_spare_when_todays_craft_takes_the_bars_between():
    # 99 Copper Ore bought for Engineering, then "10 to sell": the climb's bolts are made of bars, the bars of ore, and it
    # counted the 10 bars a craft of today's uses as its own
    from tests.test_play_evening import BOLT, ROD, WOOL, Player
    from tests.test_play_review_fixes import _made_of
    climb = """local ns = ...; ns.LiveProfessions = function() return { Blacksmithing = { rank = 60, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 60, milestones = { { skill = 90, net = -1, capital = 1,
        steps = { { item = 9002, name = 'Kit', spell = 9, from = 60, to = 90, n = 4, reagents = { { item = 9007, qty = 1 } } } },
        mats = { { item = 9007, qty = 4, price = 900, make = { recipes = { { item = 9007, out = 1, inputs = { { item = 9001, qty = 1 } } },
          { item = 9001, out = 1, inputs = { { item = 9006, qty = 1 } } } } } } } } } } } }"""
    rod = _made_of("Rod", ROD, 73, 9000, 1, f"{{ item = {BOLT}, qty = 4, price = 580 }}")
    spare = "function(ns, id) return ns.SpareOf(id, ns.BuildPlan(GetMoney(), ns.PlayerName())) end"

    def left(crafts):
        p = Player(crafts, bags={BOLT: 4, WOOL: 10})
        p.L.execute(climb, p.ns)
        return p.L.eval(spare)(p.ns, WOOL)
    assert left([]) == 10 and left([rod]) == 6
