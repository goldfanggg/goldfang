"""The 2026-12-24 play review's second round: what the readers of the screens found."""
import json

import pytest

pytest.importorskip("lupa")
from tests.test_alts_raid_review import ALTS, boot, line, tab  # noqa: E402
from tests.test_best_steps import _later  # noqa: E402

ENDED = """local ns, who = ...; local now = time()
  ns.db.auctions = { [ns.CharKey()] = { { item = 2771, qty = 1, status = 'active', expires = now + 9000, buyout = 90000 } },
    ['Lira Ember - '] = { { item = 2771, qty = 1, status = 'active', expires = now + 9000, buyout = 90000 } } }
  local t = who == 'me' and ns.db.auctions[ns.CharKey()] or ns.db.auctions['Lira Ember - ']
  for i = 2, 6 do t[i] = { item = 2772, qty = 1, status = 'active', expires = now - 3600, buyout = 9000 } end
  t[7] = { item = 2318, qty = 7, status = 'mail', buyout = 50000 }
  t[8] = { item = 2318, qty = 7, status = 'sold', buyout = 50000 }"""


def _steps(L, ns):
    ns.SummaryText(ns.PlayerName(), 100000)
    return [(s.meta.title, s.meta.sub) for s in ns.summaryModel.steps.values() if s.meta and s.meta.title]


def test_auctions_that_ended_are_a_step_to_fetch_them_till_the_mailbox_is_opened():
    L, ns = boot(ALTS)
    assert "Collect your mail" not in dict(_steps(L, ns))
    L.execute(ENDED, ns, "me")
    got = dict(_steps(L, ns))
    assert "x7" in got["Collect your mail"] and "x5" in got["Collect your mail"] and "2771" not in got["Collect your mail"]
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)")
    assert "Collect your mail" not in dict(_steps(L, ns))


def test_a_few_coppers_of_ended_auctions_are_no_trip():
    L, ns = boot(ALTS)
    L.execute("local ns = ...; ns.db.auctions = { [ns.CharKey()] = { { item = 2772, qty = 1, status = 'mail', buyout = 3 } } }", ns)
    assert "Collect your mail" not in dict(_steps(L, ns))


def test_another_characters_page_says_its_auctions_ended():
    L, ns = boot(ALTS)
    assert not any("These auctions have ended" in line(d) for d in tab(L, "alts"))
    L.execute(ENDED, ns, "Lira")
    rows = tab(L, "alts")
    i = next(i for i, d in enumerate(rows) if (d.get("header") or "").startswith("Lira Ember"))
    j = next(i for i, d in enumerate(rows) if d.get("title") == "Collect the mail")
    k = next(k for k, d in enumerate(rows) if k > i and d.get("header"))
    assert i < j < k and "x7" in rows[j]["sub"]


def _raid(money, reserve, saving):
    L, ns = boot(ALTS)
    L.execute("""local ns, money, reserve, pct = ...; GetMoney = function() return money end; ns.db.settings.reserve = reserve
      local items = {}; ns.RaidPrepItems(items, { goal = { pct = pct } }); ROWS = items""", ns, money, reserve, 0.3 if saving else 1)
    row = next(d for d in L.globals().ROWS.values() if d.item == 13452)
    return row.title, row.pill, row.value, row.tip


def test_a_stock_up_is_no_bigger_than_the_gold_you_can_spare():
    title, pill, value, _ = _raid(100000, 0, False)
    assert title.endswith(" x6") and pill == "stock up" and value
    title, pill, value, tip = _raid(3500, 1000, False)                      # (2,500 to spare, 1,000 each)
    assert title.endswith(" x2") and pill == "stock up" and "buy 2" in tip
    title, pill, value, tip = _raid(100000, 0, True)                        # (the mount first)
    assert " x" not in title[-4:] and pill == "cheap now" and value is None and "for the mount first" in tip
    title, pill, value, tip = _raid(1000, 5000, False)
    assert pill == "cheap now" and "over your reserve" in tip


def test_a_reserve_over_all_your_gold_is_said_on_the_shopping_list():
    L, ns = boot(ALTS)
    L.execute("GetMoney = function() return 100000 end; local ns = ...; ns.db.settings.reserve = 200000", ns)
    text = [line(d) for d in tab(L, "crafting")]
    assert any("Shopping list" in t and "you keep" in t for t in text) and any("inside your reserve" in t for t in text)
    L.execute("local ns = ...; ns.db.settings.reserve = 0", ns)
    assert not any("inside your reserve" in line(d) for d in tab(L, "crafting"))


def _order(free):
    from tests.test_best_steps import PLAN
    from tests.test_advice_review import _climbs
    L, ns = _climbs(PLAN, {"Leatherworking": 100})
    L.execute(f"""local ns = ...; MOCK.counts[2319] = 80; C_Item.GetItemMaxStackSizeByID = function() return 20 end
      ns.BagsFree = function() return {free} end
      local build = ns.BuildPlan
      ns.BuildPlan = function(...) local p = build(...); p.buy = {{ {{ item = 2318, qty = 5, price = 30 }} }}; return p end""", ns)
    ns.CraftKeepReset()

    def titles():
        ns.SummaryText(ns.PlayerName(), 90000)
        return [s.meta.title for s in ns.summaryModel.steps.values() if s.meta and s.meta.title]
    return L, titles


def test_with_no_room_in_your_bags_the_bank_comes_before_what_you_buy():
    L, titles = _order(0)
    t = titles()
    assert t.index("Put in the bank") < next(i for i, x in enumerate(t) if "buy on the AH" in x or x == "Buy on the AH")
    # half of it put away: room now, and it stays the first step till it's done
    L.execute("MOCK.counts[2319] = 40; MOCK.fire('BAG_UPDATE_DELAYED')")
    t = titles()
    assert t.index("Put in the bank") < next(i for i, x in enumerate(t) if "buy on the AH" in x or x == "Buy on the AH")
    assert t.count("Put in the bank") == 1
    _, titles = _order(12)
    t = titles()
    assert t.index("Put in the bank") > next(i for i, x in enumerate(t) if "buy on the AH" in x or x == "Buy on the AH")


def test_the_route_to_beat_is_the_shipped_one_not_the_newest_file(tmp_path):
    from tools import route_check as RC
    f = tmp_path / "route.json"
    f.write_text(json.dumps({"steps": {"H": "z1 a1 t1"}}), encoding="utf-8")
    pend = {"old": {"H": "z1 a2 t2"}, "db": {"quests": {1: {"name": "One"}, 2: {"name": "Two"}}}}
    assert RC.against_shipped(pend, f) and pend["old"]["H"].split()[1] == "a1"
    assert not RC.against_shipped(pend, tmp_path / "none.json") and pend["old"]["H"].split()[1] == "a1"


# ------------------------------------------------ an evening's plan, one action at a time (tools/play_evening.py)
from tests.test_play_evening import BOLT, DATA, EGG, ITEMS, JADE, KIT, ROD, SILK, STONE, WOOL, Player  # noqa: E402,F401

BAR = f"{{ item = {STONE}, qty = 1, price = 150 }}"
BOLTS = f"{{ item = {BOLT}, qty = 2, price = 580, own = {{ spell = 61, out = 1, mats = {{ {BAR} }} }} }}"
MAKES = f"spell = 62, out = 1, mats = {{ {BAR}, {BOLTS}, {{ item = {EGG}, qty = 1, price = 20 }} }}"


def _made_of(name, item, spell, profit, suggest, reagents):
    return (f'{{ name = "{name}", item = {item}, spell = {spell}, profit = {profit}, suggest = {suggest}, who = "Tarn Ember", '
            f'reagents = {{ {reagents} }} }}')


def test_a_part_to_make_is_still_made_once_its_bars_are_bought():
    # (the bolts from those bars counted at a bolt's price: "make a Copper Modulator" turned into "buy one")
    rod = _made_of("Rod", ROD, 73, 9000, 1, f"{{ item = {KIT}, qty = 1, price = 895, own = {{ {MAKES} }} }}")
    p = Player([rod])
    first = p.page()
    assert first["Check prices, then buy on the AH"] == {STONE: 3, EGG: 1} and first["Make your mats"] == {BOLT: 2, KIT: 1}
    p.add(STONE, 3)
    left = p.page()
    assert left["Make your mats"] == {BOLT: 2, KIT: 1} and left["Check prices, then buy on the AH"] == {EGG: 1}
    p.add(STONE, -2)
    p.add(BOLT, 2)
    left = p.page()
    assert left["Make your mats"] == {KIT: 1} and left["Check prices, then buy on the AH"] == {EGG: 1}


def test_a_round_begun_doesnt_change_its_mind_for_pennies():
    # (two Tin Ore bought for one craft: the other's tubes were then made of them, and two more ore asked for)
    ore = f"{{ item = {STONE}, qty = 2, price = 200 }}"
    a = _made_of("Rod", ROD, 73, 9000, 1, f"{{ item = {KIT}, qty = 1, price = 402, own = {{ spell = 62, out = 1, mats = {{ {ore} }} }} }}")
    b = _made_of("Jade", JADE, 74, 3000, 1, f"{ore}, {{ item = {EGG}, qty = 1, price = 100 }}")
    p = Player([a, b])
    assert p.page()["Check prices, then buy on the AH"] == {KIT: 1, STONE: 2, EGG: 1}
    p.add(STONE, 2)
    assert p.page()["Check prices, then buy on the AH"] == {KIT: 1, EGG: 1}


def test_a_craft_begun_stays_while_it_doesnt_lose():
    # (worth 21% on its mats as you begin; its bars made, 14%: gone from the page, the bars to post)
    bolts = f"{{ item = {BOLT}, qty = 14, price = 232, own = {{ spell = 61, out = 1, mats = {{ {{ item = {STONE}, qty = 1, price = %d }} }} }} }}"
    axe = lambda ore, profit: _made_of("Rod", ROD, 73, profit, 1, bolts % ore + f", {{ item = {EGG}, qty = 1, price = 2000 }}")  # noqa: E731
    # (not begun: the same whatever you hold. With 12 of the 14 it was out, with 8 or all 14 in: test_a_craft_pays_the_same...)
    assert ["Craft to sell" in Player([axe(150, 728)], bags={BOLT: n}).page() for n in (0, 8, 12, 14)] == [True] * 4
    assert "Craft to sell" not in Player([axe(300, 728)], bags={BOLT: 12}).page()
    # (the egg 30s at the auction house, not 20s: too little to begin, no loss once begun)
    dearer = lambda p: (p.ns.CheckSave(EGG, p.L.eval("{ { 3000, 50 } }")), p.page())[1]  # noqa: E731
    assert "Craft to sell" not in dearer(Player([axe(150, 728)]))
    q = Player([axe(150, 728)])
    q.page()
    q.add(STONE, 14)
    q.page()
    assert dearer(q)["Craft to sell"] == {ROD: 1}
    p = Player([axe(150, 728)])
    assert p.page()["Craft to sell"] == {ROD: 1}
    p.add(STONE, 12)
    assert p.page()["Craft to sell"] == {ROD: 1}
    p.add(STONE, -12)                                                       # (two more ore still to buy)
    p.add(BOLT, 12)
    assert p.page()["Craft to sell"] == {ROD: 1}


def test_what_the_climb_makes_bars_from_isnt_sold_when_todays_crafts_take_its_bars():
    # ("Post Mithril Ore x5" beside "Craft 7 Unstable Trigger" from the bars: the seven made, the climb wanted the ore)
    rod = _made_of("Rod", ROD, 73, 9000, 1, f"{{ item = {BOLT}, qty = 4, price = 580 }}")
    climb = """local ns = ...; ns.LiveProfessions = function() return { Blacksmithing = { rank = 40, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 40, milestones = { { skill = 60, net = -1, capital = 1, steps = {} },
        { skill = 90, net = -1, capital = 1,
        steps = { { item = 9002, name = 'Kit', spell = 9, from = 60, to = 90, n = 4, reagents = { { item = 9001, qty = 1 } } } },
        mats = { { item = 9001, qty = 4, price = 900, make = { recipes = { { item = 9001, out = 1, inputs = { { item = 9006, qty = 1 } } } } } } } } } } } }"""
    posted = lambda p: p.page().get("Post on the AH", {}).get(WOOL, 0)  # noqa: E731
    p = Player([], bags={BOLT: 4, WOOL: 10})
    p.L.execute(climb, p.ns)
    assert posted(p) == 10                                                  # (the climb has its four bolts)
    q = Player([rod], bags={BOLT: 4, WOOL: 10})
    q.L.execute(climb, q.ns)
    assert "Craft to sell" in q.page() and posted(q) == 6                   # (the rod takes them: four are made again)


def test_the_put_in_half_of_a_bank_trip_stays_after_the_last_thing_taken_out():
    p = Player([], bank={WOOL: 6})
    p.L.execute("local ns = ...; ns.BankLater = function() return { { item = 9007, qty = 40, slots = 2 } }, 2 end", p.ns)
    assert "Put in the bank" in p.page()
    p.take(WOOL, 6)
    assert "Put in the bank" in p.page()
    q = Player([], bags={WOOL: 6})
    q.L.execute("local ns = ...; ns.BankLater = function() return { { item = 9007, qty = 40, slots = 2 } }, 2 end", q.ns)
    assert "Put in the bank" not in q.page()                                # (two slots are no trip by themselves)


def _cooks(p, cook, smith=None):
    """a plan for Cooking (and Blacksmithing) from the rank given, each {rank, max}"""
    p.L.eval("""function(ns, cook, smith)
      local function plan(name, from) return { from = from, unused = { { item = 9007, qty = 9, ah = 300 } }, milestones = { { skill = from + 25, net = -1, capital = 1, mats = {},
        steps = { { item = 9002, name = name, spell = 9, from = from, to = from + 25, n = 25, reagents = { { item = 9001, qty = 1 } } } } } } } end
      ns.LiveProfessions = function() return { Cooking = { rank = cook[1], max = cook[2] }, Blacksmithing = smith and { rank = smith[1], max = smith[2] } or nil } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Cooking = plan('Chops', cook[1]), Blacksmithing = smith and plan('Bracers', smith[1]) or nil } }
      MOCK.gametime = MOCK.gametime + 60
    end""")(p.ns, p.L.table_from(cook), smith and p.L.table_from(smith))
    row = p.ns.ProfClimbRow(True)
    return row and row.text


def test_the_next_line_isnt_a_craft_a_capped_profession_gets_no_point_for():
    # "Cooking 150/150: Hot Lion Chops until 175 (about 25)", with the book it needs first two lines under it
    assert _cooks(Player([]), [120, 150]).startswith("Cooking 120/150: ")
    assert _cooks(Player([]), [150, 150]) is None
    assert _cooks(Player([]), [150, 150], [160, 225]).startswith("Blacksmithing 160/225: ")


def test_what_todays_crafts_use_isnt_spare_for_the_climb():
    # "Not needed for the climb: sell it: Empty Vial x1" beside "Craft 10 Blackmouth Oil", a vial each
    def spare(crafts):
        p = Player(crafts, bags={SILK: 9})
        _cooks(p, [120, 150])
        return [(s["item"], s.qty) for s in p.ns.ProfSpare(p.L.eval("(...).data.plan.profPlans['Tarn Ember'].Cooking", p.ns), None).values()]
    assert spare([]) == [(SILK, 9)]
    assert spare([_made_of("Rod", ROD, 73, 9000, 1, f"{{ item = {SILK}, qty = 8, price = 300 }}")]) == [(SILK, 1)]


def test_what_you_hold_is_used_unless_buying_is_a_tenth_cheaper():
    # ("buy Heavy Grinding Stone x5", 10s each, with 18 Heavy Stones in the bags that would sell for 10s 34c a grinding
    # stone: 50s to spend for 3%. 2026-12-24)
    rod = lambda price: _made_of("Rod", ROD, 73, 9000, 1, f"{{ item = {KIT}, qty = 1, price = {price}, own = {{ spell = 62, out = 1, keep = true, "  # noqa: E731
                                 f"mats = {{ {{ item = {STONE}, qty = 3, price = 300 }} }} }} }}")
    p = Player([rod(830)], bags={STONE: 18})                                # (three stones sold: 855)
    assert p.page()["Make your mats" if "Make your mats" in p.page() else "Make from your own mats"] == {KIT: 1}
    assert "Check prices, then buy on the AH" not in p.page()
    assert Player([rod(700)], bags={STONE: 18}).page()["Check prices, then buy on the AH"] == {KIT: 1}   # (18% cheaper)
    assert Player([rod(830)]).page()["Check prices, then buy on the AH"] == {KIT: 1}                      # (no stones: 900 to buy)


def test_what_a_craft_and_a_climb_both_need_isnt_spare():
    # (28 Mageweave Cloth bought, 7 for a craft and 21 for Tailoring: 7 of them then to post on the AH)
    p = Player([_made_of("Rod", ROD, 73, 90000, 1, f"{{ item = {STONE}, qty = 7, price = 300 }}")], bags={STONE: 28})
    spare = p.L.eval("""function(ns, id, keep) ns.CraftKeep = function() return { [id] = keep }, { [id] = 'Tailoring' } end
      ns.CraftKeepAfter = ns.CraftKeep
      return ns.SpareOf(id, ns.BuildPlan(GetMoney(), ns.PlayerName())) end""")
    assert spare(p.ns, STONE, 21) == 0
    assert spare(p.ns, STONE, 15) == 6      # (over both)
    assert spare(p.ns, STONE, 0) == 21


def test_a_craft_pays_the_same_with_some_of_its_ore_in_hand():
    # ("post Tin Ore x3", and with it gone a dagger came on the page and asked for 3 Tin Ore: what making the bars saved
    # counted for the ore to buy, not for the ore in the bags)
    rod = _made_of("Rod", ROD, 73, -10000, 1, f"{{ item = {KIT}, qty = 4, price = 10000, own = {{ spell = 62, out = 1, "
                                              f"mats = {{ {{ item = {STONE}, qty = 1, price = 5000 }} }} }} }}")

    def made(stones):
        p = Player([rod], bags={STONE: stones})
        n = p.L.eval("function(ns) for _, e in ipairs(ns.BuildPlan(1000000, ns.PlayerName()).crafts) do return e.n end end")
        return n(p.ns)
    assert [made(n) for n in range(4)] == [1, 1, 1, 1]
