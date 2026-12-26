"""What you bought to craft with is kept while a recipe you'll reach soon uses it, not put on the sell list when the route
changes (2026-12-23, the owner: "I seem to buy a lot of mats that it later tells me to post and then at some point I'll need
it, is it not just better to hold on to it"); and the gold plan leaves what a climb uses now to it."""
import pytest

pytest.importorskip("lupa")
from tests.test_advice_review import _climbs  # noqa: E402

GEM, MOON = 1210, 1705
PLAN = ("Blacksmithing = {{ from = 160, later = {{ [1210] = {at} }}, milestones = {{ {{ skill = 200, net = -1, capital = 1, steps = {{ "
        "{{ item = 3, n = 5, from = 160, to = 200, reagents = {{ {{ item = 1705, qty = 1 }} }} }} }}, "
        "mats = {{ {{ item = 1705, qty = 5, price = 90 }} }} }} }} }}")


def _bought(unit=900, qty=6, held=6, price=700, source="plan", days=3, money=100000, who=None, at=205, plan=None):
    L, ns = _climbs((plan or PLAN).format(at=at), {"Blacksmithing": 160},
                    f"MOCK.counts[{GEM}] = {held}; MOCK.money = {money};"
                    f" GoldfangDB.purchases = {{ {{ t = time() - {days} * 86400, i = {GEM}, q = {qty}, u = {unit}, s = '{source}' }} }}")
    L.execute(f"""local ns, who = ...
      ns.data.items[{GEM}] = {{ p = {price}, fl = 1, dp = 0, v = 1 }}
      GoldfangDB.purchases[1].c = who or ns.CharKey(); ns.CraftKeepReset()""", ns, who)
    return L, ns


def _kept(**k):
    _, ns = _bought(**k)
    keep = ns.CraftKeep(ns.PlayerName())
    keep = keep[0] if isinstance(keep, tuple) else keep
    return keep[GEM] or 0, ns.SpareOf(GEM, None)


def test_what_you_bought_for_a_recipe_soon_isnt_for_sale():
    assert _kept() == (6, 0)
    assert _kept(held=10) == (6, 4)                    # (four you looted: for sale)
    assert _kept(held=2) == (2, 0)


def test_its_for_sale_when_it_pays_more_than_you_paid():
    # sells for 1,000: 950 after the cut
    assert _kept(price=1000, unit=940) == (0, 6)
    assert _kept(price=1000, unit=960) == (6, 0)


def test_not_what_no_recipe_uses_or_someone_else_bought_or_you_bought_to_resell():
    assert _kept(plan=PLAN.replace("later = {{ [1210] = {at} }}, ", "")) == (0, 6)
    assert _kept(who="Lira Ember") == (0, 6)
    assert _kept(source="flip") == (0, 6) and _kept(source="snipe") == (0, 6)
    assert _kept(days=31) == (0, 6)
    _, ns = _bought()
    ns.db.settings.keepCraftMats = False               # (the setting: nothing kept but the batch)
    ns.CraftKeepReset()
    assert ns.SpareOf(GEM, None) == 6


def test_only_so_much_gold_is_held_back():
    # 60 at 1,000 each (950 after the cut): a gold's worth, or a tenth of your gold
    assert _kept(unit=2000, price=1000, qty=60, held=60) == (10, 50)
    assert _kept(unit=2000, price=1000, qty=60, held=60, money=300000) == (31, 29)


def test_a_climb_that_uses_it_too_keeps_both_lots_once():
    plan = PLAN.replace("later = {{ [1210]", "later = {{ [1705] = 160, [1210]")
    L, ns = _bought(plan=plan)
    L.execute(f"""local ns = ...; MOCK.counts[{MOON}] = 12; ns.data.items[{MOON}] = {{ p = 90, fl = 1, dp = 0, v = 1 }}
      table.insert(GoldfangDB.purchases, {{ t = time(), i = {MOON}, q = 8, u = 100, s = 'plan', c = ns.CharKey() }}); ns.CraftKeepReset()""", ns)
    assert ns.SpareOf(MOON, None) == 4                 # (8 bought, 5 of them the climb's)
    assert ns.BoughtKept(MOON).qty == 3


def test_why_its_kept_is_said_and_it_goes_to_the_bank():
    L, ns = _bought(qty=40, held=40, unit=900, price=20, money=100000)
    assert ns.KeptWhy(GEM) == "40 you bought at 9s 00c each, for Blacksmithing from 205"
    L.execute("C_Item.GetItemMaxStackSizeByID = function() return 10 end")
    ns.SummaryText(ns.PlayerName(), 900)
    step = next(s.meta for s in ns.summaryModel.steps.values() if s.meta.title == "Put in the bank")
    assert "to craft with, and selling now pays less than you paid" in step["sub"]


def test_its_climbs_page_doesnt_say_sell_it():
    L, ns = _bought(held=8)
    pl = L.eval(f"{{ milestones = {{}}, unused = {{ {{ item = {GEM}, qty = 8, ah = 600 }} }} }}")
    assert [(u.item, u.qty) for u in ns.ProfSpare(pl, None).values()] == [(GEM, 2)]


# ---- the gold plan's crafts and a climb's batch: what you hold counted once

STONE, RAW, ROD, SPELL = 3478, 2836, 11128, 14379
BOOTS = ("Blacksmithing = {{ from = 159, milestones = {{ {{ skill = 164, net = -1, capital = 1, steps = {{ {{ item = 3, n = 8, from = 159, to = 164, "
         "reagents = {{ {{ item = {s}, qty = 2 }} }} }} }}, mats = {{ {{ item = {s}, qty = 16, price = 500, make = {{ prof = 'Blacksmithing', "
         "recipes = {{ {{ item = {s}, inputs = {{ {{ item = {r}, qty = 2 }} }} }} }}, buy = {{ {{ item = {r}, per = 2, price = 140 }} }} }} }} }} }} }} }}").format(s=STONE, r=RAW)


def _rods(stones, raw, added=True):
    L, ns = _climbs(BOOTS, {"Blacksmithing": 159}, f"MOCK.counts[{STONE}] = {stones}; MOCK.counts[{RAW}] = {raw}; MOCK.money = 1000000")
    L.execute(f"""local ns, added = ...
      ns.MinuteWorth = function() return 1 end; ns.KnowsRecipe = function() return true end
      ns.data.items[{ROD}] = {{ p = 90000, fl = 1, dp = 0, v = 1 }}
      ns.data.plan.crafts = {{ {{ spell = {SPELL}, name = "Golden Rod", item = {ROD}, profit = 50000, suggest = 3, who = ns.PlayerName(),
        reagents = {{ {{ item = {STONE}, qty = 2, price = 500, own = {{ spell = 3326, out = 1, mats = {{ {{ item = {RAW}, qty = 2, price = 140 }} }} }} }} }} }} }}
      if added then ns.SetCraftBuy(ns.PlayerName(), "Blacksmithing", 164) end
      ns.CraftKeepReset()""", ns, added)
    p = ns.BuildPlan(1000000, ns.PlayerName())
    climb = {m.item: m.qty for m in ns.ProfNext(ns.PlayerName(), "Blacksmithing", ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing).makes.values()}
    return ns, p, climb, {m.item: m.qty for m in p.make.values()}, {b.item: b.qty for b in p.buy.values()}


def test_the_grinding_stones_you_hold_are_the_climbs_or_the_rods_not_both():
    # the owner's: 2 stones and 40 Coarse Stone, 16 for the boots and 6 for the rods; it said make 14 and 4
    ns, p, climb, make, buy = _rods(2, 40)
    assert climb[STONE] == 14 and make[STONE] == 6 and not buy
    assert ns.SpareOf(RAW, p) == 0 and ns.SpareOf(STONE, p) == 0
    assert p.uses(RAW) == 12 and p.left(RAW) == 28     # (what the crafts use, and what they leave)


def test_the_buy_tab_adds_what_both_need_once():
    ns, p, climb, make, buy = _rods(2, 0)
    assert climb[STONE] == 14 and make[STONE] == 6 and buy == {RAW: 12}
    ns.SetPlanBuy(True)
    assert {b.item: b.qty for b in ns.CraftBuys(ns.PlayerName())[0].values()} == {RAW: 28}


def test_a_climb_you_havent_added_leaves_your_stock_to_the_plan():
    _, _, _, make, _ = _rods(2, 40, added=False)
    assert make[STONE] == 4


def test_a_gem_only_a_vendor_would_take_counts_at_the_vendors_price():
    # the auction house's 1,000 beats the 900 paid, but its auctions come back and a vendor gives 250
    L, ns = _bought(price=1000, unit=900)
    assert ns.SpareOf(GEM, None) == 6
    L.execute("local ns = ...; ns.PostVerdict = function() return 'vendor' end; ns.VendorPrice = function() return 250 end; ns.CraftKeepReset()", ns)
    assert ns.SpareOf(GEM, None) == 0


def test_what_a_later_step_uses_isnt_to_sell_on_the_climbs_page():
    # "Not needed for the climb: sell it: Heavy Stone x23", with "Put in the bank: Heavy Stone x23, your professions use them later"
    L, ns = _climbs(BOOTS, {"Blacksmithing": 159}, f"MOCK.counts[{RAW}] = 40")
    pl = L.eval(f"{{ milestones = {{}}, unused = {{ {{ item = {RAW}, qty = 40, ah = 100 }} }} }}")
    assert [(u.item, u.qty) for u in ns.ProfSpare(pl, None).values()] == [(RAW, 8)]   # (32 for the boots' 16 stones)


def test_todays_crafts_use_whats_in_your_bags_before_the_banks():
    # 48 in the bags: 28 for the boots, 12 for the rods; none to fetch
    ns, p, climb, make, _ = _rods(2, 48)
    assert make[STONE] == 6 and p.uses(RAW) == 12 and not list(p.bank.values())


def _comes_back(vendor):
    L, ns = _climbs("", {"Blacksmithing": 159}, f"MOCK.counts[{STONE}] = 6; MOCK.money = 1000000")
    L.execute(f"""local ns, vendor = ...
      ns.MinuteWorth = function() return 1 end
      ns.data.items[{ROD}] = {{ p = 90000, fl = 1, dp = 0, v = 1 }}
      ns.data.plan.crafts = {{ {{ spell = {SPELL}, name = "Golden Rod", item = {ROD}, profit = 50000, cost = 1000, suggest = 3,
        who = ns.PlayerName(), reagents = {{ {{ item = {STONE}, qty = 2, price = 500 }} }} }} }}
      if vendor then ns.PostVerdict = function() return "vendor" end; ns.VendorPrice = function() return vendor end end""", ns, vendor)
    return ns.BuildPlan(1000000, ns.PlayerName()).crafts[1]


def test_a_craft_whose_auctions_come_back_is_worth_what_a_vendor_pays():
    assert _comes_back(None).n == 3
    c = _comes_back(900)                                # (its mats: 1,000)
    assert c.n == 0 and "keep coming back" in c.skip
    c = _comes_back(4000)
    assert c.n == 3 and c.profit == 3000
