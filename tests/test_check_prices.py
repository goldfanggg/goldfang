"""The Buy tab checks its prices first (2026-12-23): one click looks up every mat of the plan at the auction house, then
the plan and the crafting stretch go by what the amount you need costs. The owner: "why is gold planning things that I
can't buy again"; "maybe give a plan but require a scan of items in the plan first and then adjust the plan as needed"."""
import pytest

from tests.test_addon_lua import load_addon
from tests.test_ah_panel import AH, DATA, strip

# two crafts for the gold plan: the Bracers (Bar) go first, the Rod (Wire) takes their place when they don't pay
TWO = DATA.replace("reagents = { { item = 10, qty = 2, price = 300 } } }", """cost = 600, reagents = { { item = 10, qty = 2, price = 300 } } },
  { name = "Rod", item = 21, profit = 200, cost = 400, suggest = 3, who = "Tarn Ember", reagents = { { item = 11, qty = 1, price = 400 } } }""")
assert TWO != DATA

# the owner's Blacksmithing stretch and their four mats: what the companion says today, and what they cost when the
# stretch was set three days before (the limits on the screenshot are 120% of these)
CLIMB = """
ns.data.names[3478], ns.data.names[2319], ns.data.names[1705], ns.data.names[2770] =
  "Coarse Grinding Stone", "Medium Leather", "Lesser Moonstone", "Copper Ore"
ns.data.plan.crafts = {}
local function mats(stone, leather, moon, ore)
  return { { item = 3478, qty = 8, price = stone }, { item = 2319, qty = 12, price = leather },
           { item = 1705, qty = 4, price = moon }, { item = 2770, qty = 20, price = ore } } end
ns.TestMats = mats
ns.data.plan.profPlans = { ["Tarn Ember"] = { Blacksmithing = { from = 112, capNow = 150, to = 150,
  milestones = { { skill = 125, capital = 3000, net = 0, crafts = {},
    steps = { { item = 31, n = 4, from = 112, to = 125, ah = 0, sale = 900, vendor = 100, made = 1, learn = 0,
      reagents = { { item = 3478, qty = 2 }, { item = 2319, qty = 3 }, { item = 1705, qty = 1 }, { item = 2770, qty = 5 } } } },
    mats = mats(MOCK.p[1], MOCK.p[2], MOCK.p[3], MOCK.p[4]) } } } } }
"""


def start(data, pre="", money=100000):
    L, ns = load_addon(data, setup=AH + pre)
    L.execute("local ns = ...; ns.MinuteWorth = function() return 100 end", ns)   # (its crafts make silver: worth your time here)
    L.execute("MOCK.money = ...; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')", money)
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21); MOCK.idle = #MOCK.tickers
      local real = GoldfangAHFrame.rows.Set
      GoldfangAHFrame.rows.Set = function(self, items) MOCK.ahRows = items; return real(self, items) end""")
    return L, ns


def ticking(L):
    """tickers of its own: over the ones the addon always has"""
    return len(L.globals().MOCK.tickers) - L.globals().MOCK.idle


def label(L):
    return strip(L.execute("return GoldfangAHFrame.actionText"))


def calls(L):
    return list(L.globals().MOCK.calls.values())


def rows(L):
    return [{k: strip(v) if isinstance(v, str) else v for k, v in dict(r).items()} for r in L.execute("return MOCK.ahRows").values()]


def run_check(L, ns, listings, most=60):
    """click, then answer each search as it's sent; what was searched, in order"""
    for item, levels in listings.items():
        t = ", ".join("{ unitPrice = %d, quantity = %d, numOwnerItems = 0 }" % x for x in levels)
        L.execute("MOCK.ah[%d] = { %s }" % (item, t))
    n = len(calls(L))
    ns.AHClick()
    for _ in range(most):
        if not label(L).startswith("Checking"):
            break
        sent = [c for c in calls(L) if c.startswith("search")]
        L.execute("MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', ...)", int(sent[-1].split()[1]))
        L.execute("MOCK.gametime = MOCK.gametime + 2.5; for _, fn in ipairs({ unpack(MOCK.tickers) }) do fn() end")
    return [int(c.split()[1]) for c in calls(L)[n:] if c.startswith("search")]


def test_one_click_checks_every_mat_and_only_searches():
    L, ns = start(TWO)
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    assert label(L).startswith("Check prices for 4 items")               # (two mats, two things to sell)
    first = rows(L)
    assert first[0]["text"].startswith("An estimate, at the companion's prices")
    assert {r["title"]: r["pill"] for r in first if r.get("title")} == {"Bar x4": "not checked", "item 11 x3": "not checked"}
    before = len(calls(L))
    assert sorted(run_check(L, ns, {10: [(300, 50)], 11: [(400, 50)], 20: [], 21: []})) == [10, 11, 20, 21]
    assert all(c.startswith("search") for c in calls(L)[before:])          # (nothing is bought, posted or priced by it)
    assert label(L).startswith("Get a price for") and ticking(L) == 0
    assert not any(r.get("header") for r in rows(L))                       # (nothing changed: nothing to say)


def test_a_craft_that_no_longer_pays_drops_out_with_its_mats_and_says_why():
    L, ns = start(TWO, money=100000)
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    # one cheap Bar in front: the amount needed is what counts, not the cheapest one
    run_check(L, ns, {10: [(200, 1), (900, 50)], 11: [(410, 50)], 20: [], 21: []})
    shown = rows(L)
    assert [r["title"] for r in shown if r.get("title")] == ["item 11 x3"]
    text = " ".join(r.get("text") or "" for r in shown)
    assert "Dropped Bracers x2: its mats cost" in text and "more than planned at the prices you checked" in text
    # the Gold page has the same plan
    ns.SummaryText("Tarn Ember", 100000)
    steps = [s.meta for s in L.eval("function(ns) return ns.summaryModel end")(ns).steps.values()]
    buy = next(m for m in steps if (m.title or "").endswith("uy on the AH"))
    assert buy.title == "Buy on the AH" and buy.sub == "item 11 x3"
    assert not any("Bracers" in (m.title or "") for m in steps)


def test_what_takes_a_dropped_crafts_place_is_checked_by_the_same_click():
    L, ns = start(TWO, money=1000 + 1250)      # (12s 50c to spend: the Bracers' mats only)
    ns.db.settings.reserve = 1000
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    titles = [r["title"] for r in rows(L) if r.get("title")]
    assert titles == ["Bar x4"]
    seen = run_check(L, ns, {10: [(900, 50)], 11: [(400, 50)], 20: [], 21: []})
    assert 11 in seen
    assert [r["title"] for r in rows(L) if r.get("title")] == ["item 11 x3"]
    assert "Added Rod x3" in " ".join(r.get("text") or "" for r in rows(L))


def test_the_price_things_sell_for_counts_and_one_bait_listing_does_not():
    L, ns = start(TWO)
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    run_check(L, ns, {10: [(300, 50)], 11: [(400, 50)], 20: [(5, 1), (1000, 90)], 21: [(450, 80)]})
    # Bracers: sale 9s 90c by the companion, a bait at 5c, then 10s: they still pay. The Rod's 6s 31c is 4s 50c now
    assert [r["title"] for r in rows(L) if r.get("title")] == ["Bar x4"]
    assert "Dropped Rod x3: it sells for too little at the prices you checked" in " ".join(r.get("text") or "" for r in rows(L))


def test_the_owners_stretch_is_judged_by_todays_prices_not_the_day_it_was_set():
    """the limits read 2s 84c, 1s 35c, 8s 28c and 2s 98c's was old too: at the companion's prices for the day all four
    could be bought"""
    L, ns = start(DATA + CLIMB, pre="MOCK.p = { 237, 113, 690, 190 }")
    pl = ns.data.plan.profPlans["Tarn Ember"].Blacksmithing
    nx = ns.ProfNext("Tarn Ember", "Blacksmithing", pl)                    # (the stretch is set, at that day's prices)
    assert {b.item: b.price for b in nx.buys.values()} == {3478: 237, 2319: 113, 1705: 690, 2770: 190}
    ns.SetCraftBuy("Tarn Ember", "Blacksmithing", 125)
    # three days later: new prices, the same recipes
    L.execute("""local ns = ...; MOCK.now = MOCK.now + 3 * 86400; ns.data.generated = time()
      ns.data.plan.profPlans["Tarn Ember"].Blacksmithing.milestones[1].mats = ns.TestMats(550, 164, 995, 330)""", ns)
    ns.AHTab("buy")
    assert label(L).startswith("Check prices for 4 items")
    run_check(L, ns, {3478: [(549, 40)], 2319: [(145, 60)], 1705: [(988, 9)], 2770: [(298, 200)]})
    got = {r["title"]: r for r in rows(L) if r.get("title")}
    assert set(got) == {"Coarse Grinding Stone x8", "Medium Leather x12", "Lesser Moonstone x4", "Copper Ore x20"}
    assert not any(r.get("pill") == "wait" for r in got.values())
    assert label(L).endswith("(max 6s 60c each)")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 549, 549 * 8)")
    assert label(L) == "Buy Coarse Grinding Stone x8 for 43s 92c (5s 49c each)"


def test_a_stretch_mat_over_your_max_waits_and_the_part_within_it_is_bought():
    L, ns = start(DATA + CLIMB, pre="MOCK.p = { 550, 164, 995, 330 }")
    ns.SetCraftBuy("Tarn Ember", "Blacksmithing", 125)
    ns.AHTab("buy")
    # the stone all over; three of four moonstones within 11s 94c on average, the last at 40s; no leather at all
    run_check(L, ns, {3478: [(900, 40)], 2319: [], 1705: [(900, 3), (4000, 9)], 2770: [(298, 200)]})
    got = {r["title"]: r for r in rows(L) if r.get("title")}
    assert got["Coarse Grinding Stone x8"]["pill"] == "wait" and "9s 00c each, over your max 6s 60c" in got["Coarse Grinding Stone x8"]["sub"]
    assert got["Medium Leather x12"]["pill"] == "wait" and got["Medium Leather x12"]["sub"].startswith("none listed now")
    assert got["Lesser Moonstone x3"].get("pill") != "wait" and got["Lesser Moonstone x1"]["pill"] == "wait"
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    text = " ".join(strip(r.text or "") for r in L.execute("return GoldfangCurrentItems()").values())
    assert "Coarse Grinding Stone is over your max on the AH (9s 00c; max 6s 60c)" in text
    assert "Medium Leather isn't on the AH now" in text and "Copper Ore is over" not in text


def test_skip_leaves_a_mat_off_with_its_craft_and_a_click_puts_it_back():
    L, ns = start(TWO)
    ns.CheckSave(10, L.eval("{ { 300, 50 } }")); ns.CheckSave(11, L.eval("{ { 400, 50 } }"))
    ns.CheckSave(20, L.eval("{}")); ns.CheckSave(21, L.eval("{}"))
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    assert label(L).startswith("Get a price for")
    skipped = label(L).split(" for ")[1].split(" x")[0]
    ns.AHSkip()
    left = [r for r in rows(L) if r.get("title")]
    row = next(r for r in left if r["title"] == skipped)
    assert row["pill"] == "skipped" and "Click" in row["click"]
    ns.SummaryText("Tarn Ember", 100000)
    steps = [s.meta for s in L.eval("function(ns) return ns.summaryModel end")(ns).steps.values()]
    assert not any(skipped + " x" in (m.sub or "") for m in steps)         # (the Gold page heard of it)
    row["onClick"](None)
    assert any(r["title"].startswith(skipped + " x") for r in rows(L) if r.get("title"))


def test_what_is_in_the_mail_is_yours_on_the_gold_page_too_and_after_a_reload():
    L, ns = start(DATA)
    ns.CheckSave(10, L.eval("{ { 300, 50 } }")); ns.CheckSave(20, L.eval("{}"))
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 300, 1200)")
    ns.AHClick()
    L.execute("MOCK.fire('COMMODITY_PURCHASE_SUCCEEDED')")
    have = L.eval("function(i) return MOCK.counts[i] or 0 end")
    assert ns.InMail(10) == 4 and len(list(ns.BuildPlan(100000, "Tarn Ember", have).buy.values())) == 0
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.InMail(10) == 4
    L.execute("MOCK.counts[10] = 3")                                        # (three collected, one left)
    assert ns.InMail(10) == 1
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 17)")
    assert ns.InMail(10) == 1
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 17)")
    assert ns.InMail(10) == 0


def test_no_answer_never_blocks_buying_and_leaving_stops_it():
    L, ns = start(DATA)
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    ns.AHClick()
    tick = "MOCK.gametime = MOCK.gametime + 11; for _, fn in ipairs({ unpack(MOCK.tickers) }) do fn() end"
    for _ in range(12):
        L.execute(tick)
    assert calls(L).count("search 10") == 2                                 # (asked twice, then the companion's price stands)
    assert label(L) == "Get a price for Bar x4 (max 3s 60c each)"
    L.execute("GoldfangDB.checked = nil")
    ns.AHRebuild()
    ns.AHClick()
    assert label(L).startswith("Checking")
    ns.AHTab("post")
    assert ticking(L) == 0
    ns.AHTab("buy")
    assert label(L).startswith("Check prices for")
    ns.AHClick()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21)")
    assert ticking(L) == 0


def test_a_check_gets_old_and_newer_companion_prices_go_first():
    L, ns = start(DATA)
    ns.CheckSave(10, L.eval("{ { 900, 50 } }"))
    L.execute("local ns = ...; ns.data.generated = time() - 600", ns)
    assert ns.CheckedCost(10, 0, 4)[0] == 3600
    assert ns.CheckedAt(L.eval("{ { item = 10 } }")) is not None
    L.execute("MOCK.now = MOCK.now + 20 * 60")
    assert ns.CheckedAt(L.eval("{ { item = 10 } }")) is None                 # (the Buy tab asks again; the plan still goes by it)
    assert ns.CheckedCost(10, 0, 4)[0] == 3600
    L.execute("local ns = ...; MOCK.now = MOCK.now + 7200; ns.data.generated = time()", ns)
    assert ns.CheckedCost(10, 0, 4) is None


@pytest.mark.parametrize("qty,want", [(3, 3), (4, 3), (20, 3)])
def test_the_amount_within_your_max(qty, want):
    L, ns = start(DATA)
    ns.CheckSave(10, L.eval("{ { 4000, 9 }, { 900, 3 } }"))
    assert ns.CheckedWithin(10, 0, qty, 1194) == want
    assert ns.CheckedWithin(99, 0, qty, 1194) is None


def test_a_whole_market_scan_is_the_price_check_too():
    L, ns = start(DATA, pre="""
      C_AuctionHouse.ReplicateItems = function() end
      C_AuctionHouse.GetNumReplicateItems = function() return 3 end
      C_AuctionHouse.GetReplicateItemInfo = function(i)
        local r = ({ [0] = { 5, 1550, 10 }, { 20, 8000, 10 }, { 3, 300, 99 } })[i]
        return nil, nil, r[1], nil, nil, nil, nil, nil, nil, r[2], nil, nil, nil, nil, nil, nil, r[3] end""")
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    assert label(L).startswith("Check prices for 2 items")
    L.execute("local ns = ...; local real = C_Timer.After; C_Timer.After = function(s, fn) if s < 1 then real(s, fn) end end; ns.ScanStart(); "
              "C_Timer.After = real", ns)
    L.execute("local real = C_Timer.After; MOCK.fire('REPLICATE_ITEM_LIST_UPDATE')")
    assert ns.CheckedCost(10, 0, 6)[0] == 5 * 310 + 400
    ns.AHTab("buy")
    assert label(L) == "Get a price for Bar x4 (max 3s 72c each)"            # (120% of the 3s 10c four cost here now)


def test_it_goes_a_search_a_second_while_the_game_is_ready_and_slows_down_when_told():
    L, ns = start(TWO, pre="MOCK.ready = true; C_AuctionHouse.IsThrottledMessageSystemReady = function() return MOCK.ready end\n"
                           "ERR_AUCTION_DATABASE_ERROR = 'Internal auction error.'")
    L.execute('for i, p in pairs({ [10] = 300, [11] = 400 }) do MOCK.ah[i] = { { unitPrice = p, quantity = 90, numOwnerItems = 0 } } end')
    ns.SetPlanBuy(True)
    ns.AHTab("buy")
    n = lambda: sum(c.startswith("search") for c in calls(L))
    step = lambda s: L.execute("MOCK.gametime = MOCK.gametime + ...; for _, fn in ipairs({ unpack(MOCK.tickers) }) do fn() end", s)
    answer = lambda: L.execute("MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', ...)", int(calls(L)[-1].split()[1]))
    ns.AHClick()
    assert n() == 1
    answer(); step(0.5)
    assert n() == 1
    step(0.6)
    assert n() == 2
    answer()
    L.execute("MOCK.ready = false")
    step(1.1)
    assert n() == 2                                                     # (the game isn't ready: it waits)
    L.execute("MOCK.ready = true")
    step(0.1)
    assert n() == 3
    L.execute("MOCK.fire('UI_ERROR_MESSAGE', 1, 'Internal auction error.')")
    step(3)
    assert n() == 3                                                     # (told off: a few seconds' rest, the same item again)
    step(4)
    assert n() == 4 and calls(L)[-1] == calls(L)[-2]
    answer(); step(1.1)
    assert n() == 4 and label(L).startswith("Checking")                    # (2 s apart now)
    step(1)
    assert not label(L).startswith("Checking 3")


def test_the_gold_page_says_to_take_a_crafts_mats_from_the_bank_or_the_mail():
    """2026-12-23, the owner: "Craft 3 Golden Rod" with the three Gold Bars in the bank, none in the bags: "I think it
    should be saying to collect gold bars from bank\""""
    data = DATA.replace("profit = 340", "profit = 3400")
    L, ns = start(data, pre="MOCK.bankcounts[10] = 3; MOCK.counts[10] = 1")
    def steps():
        ns.SummaryText("Tarn Ember", 100000)
        return [(s.meta.title, s.meta.sub) for s in L.eval("function(ns) return ns.summaryModel end")(ns).steps.values()]
    got = steps()
    i = next(i for i, s in enumerate(got) if s[0] == "Take from the bank")
    assert got[i][1] == "Bar x3 for the crafts below." and got[i + 1][0] == "Craft to sell" and got[i + 1][1].startswith("2 ")
    assert "Take from the bank: Bar x3" in strip(ns.PlanText("Tarn Ember", 100000))
    L.execute("MOCK.bankcounts[10] = nil; MOCK.counts[10] = 4")               # (taken out)
    assert not any(s[0] == "Take from the bank" for s in steps())
    L.execute("MOCK.counts[10] = 0")
    ns.NoteInMail(10, 4)
    got = steps()
    assert ("Collect your mail", "Bar x4 for the crafts below.") in got and not any("buy on the AH" in s[0] for s in got)


def test_a_stretch_makes_a_mat_or_buys_it_whichever_is_cheaper_here():
    """2026-12-22, the owner: "just saw it tell me to buy copper bars, when ore is cheaper and I have the skill too". The
    stretch is as the plan set it; the prices checked turn it round when that saves 5% or more"""
    recipe = "{ { item = 3478, out = 1, spell = 3326, inputs = { { item = 2836, qty = 2 } } } }"
    raw = "{ { item = 2836, name = 'Coarse Stone', per = 2, price = 160, vendor = false } }"

    def stretch(way, checked, counts=""):
        L, ns = start(DATA + CLIMB + f"""ns.data.names[2836] = "Coarse Stone"
          ns.data.plan.profPlans["Tarn Ember"].Blacksmithing.milestones[1].mats[1].{way} =
            {{ prof = "Blacksmithing", known = true, crafts = {{ {{ item = 3478 }} }}, recipes = {recipe}, buy = {raw} }}""",
                      pre="MOCK.p = { 550, 164, 995, 330 }; " + counts)
        for i, (price, n) in checked.items():
            L.execute(f"(...).CheckSave({i}, {{ {{ {price}, {n} }} }})", ns)
        nx = ns.ProfNext("Tarn Ember", "Blacksmithing", ns.data.plan.profPlans["Tarn Ember"].Blacksmithing)
        return ({b.item: b.qty for b in nx.buys.values() if b.item in (3478, 2836)}, {m.item: m.qty for m in nx.makes.values()},
                set(nx.look.keys()), next((b.into for b in nx.buys.values() if b.item == 2836), None))
    made, bought = ({2836: 16}, {3478: 8}, {3478, 2836}, 3478), ({3478: 8}, {}, {3478, 2836}, None)
    assert stretch("make", {}) == made
    assert stretch("make", {3478: (300, 50), 2836: (200, 50)}) == bought                  # (4s made, 3s bought)
    assert stretch("make", {3478: (310, 50), 2836: (160, 50)}) == made                    # (3% isn't worth a new list)
    assert stretch("own", {}) == made                                                     # (3s 20c made, 5s 50c bought)
    assert stretch("own", {3478: (300, 50), 2836: (200, 50)}) == bought
    assert stretch("make", {2836: (100, 3)}) == bought                                    # (not enough stone listed)
    # five stones in the bags: two made from them either way
    assert stretch("own", {3478: (300, 50), 2836: (200, 50)}, "MOCK.counts[2836] = 5")[:2] == ({3478: 6}, {3478: 2})


def test_a_stretch_from_before_this_learns_how_its_mats_are_made():
    """the audit, 2026-12-22: a stretch set days before had 22 Coarse Grinding Stone to buy at twice the stone's price"""
    L, ns = start(DATA + CLIMB, pre="MOCK.p = { 550, 164, 995, 330 }")
    pl = ns.data.plan.profPlans["Tarn Ember"].Blacksmithing
    assert 3478 in {b.item for b in ns.ProfNext("Tarn Ember", "Blacksmithing", pl).buys.values()}
    ns.SetCraftBuy("Tarn Ember", "Blacksmithing", 125)
    L.execute("""local ns = ...; MOCK.now = MOCK.now + 86400; ns.data.generated = time()
      local x = ns.data.plan.profPlans["Tarn Ember"].Blacksmithing.milestones[1].mats[1]
      x.make = { prof = "Blacksmithing", known = true, crafts = { { item = 3478 } },
        recipes = { { item = 3478, out = 1, spell = 3326, inputs = { { item = 2836, qty = 2 } } } },
        buy = { { item = 2836, per = 2, price = 160, vendor = false } } }""", ns)
    got = {b.item: b.qty for b in ns.ProfNext("Tarn Ember", "Blacksmithing", pl).buys.values()}
    assert got[2836] == 16 and 3478 not in got
    # the plans not in yet: what you put on the Buy tab stays on it
    L.execute("local ns = ...; MOCK.pp = ns.data.plan.profPlans; ns.data.plan.profPlans = nil; ns.CraftBuys(ns.PlayerName()); ns.data.plan.profPlans = MOCK.pp", ns)
    assert ns.CraftBuyOn("Tarn Ember", "Blacksmithing", 125)


PLANS = """
ns.data.names[3611], ns.data.names[31] = "Plans: Boots", "Boots"
local m = ns.data.plan.profPlans["Tarn Ember"].Blacksmithing.milestones[1]
m.net, m.steps[1].learn, m.steps[1].spell = -10000, 1394, 3334
m.steps[1].buy = { item = 3611, where = "ah", name = "Plans: Boots" }
"""
SINGLE = """MOCK.p = { 237, 113, 690, 190 }
C_AuctionHouse.GetNumItemSearchResults = function() return #(MOCK.items or {}) end
C_AuctionHouse.GetItemSearchResultInfo = function(key, i) return MOCK.items[i] end
local real = C_Item.GetItemInfo
C_Item.GetItemInfo = function(i) if i == 3611 then return "Plans: Boots", nil, 2, 1, 1, "Recipe", "", 1 end return real(i) end
"""


def boots(L, ns):
    """the crafting page's row for the Boots, and the stretch's heading"""
    L.execute("(...).SetCraftBuy('Tarn Ember', 'Blacksmithing', 125)", ns)
    nx = ns.ProfNext("Tarn Ember", "Blacksmithing", ns.data.plan.profPlans["Tarn Ember"].Blacksmithing)
    s = nx.steps[1].step
    return strip(ns.LearnHow(s, "Blacksmithing")[0]), nx.cost, ns.StretchNet(nx.milestone)


def test_a_recipe_costs_what_it_costs_on_the_ah_not_what_the_stretch_was_set_at():
    """2026-12-24, the owner, "cost doesnt match": "Buy Plans: Green Iron Boots (13s 94c)" beside an auction house where the
    cheapest was 75s, and a Buy tab that never looked them up"""
    L, ns = start(DATA + CLIMB + PLANS, pre=SINGLE)
    how, cost, net = boots(L, ns)
    assert how == "Buy Plans: Boots on the AH (13s 94c) · " and net == -10000
    # the companion's cheapest today, without a check
    L.execute("(...).prices[3611] = '1904,8499,1269,4.7,27,8498'", ns)
    assert boots(L, ns) == ("Buy Plans: Boots on the AH (84s 98c) · ", cost + 8498 - 1394, -10000 + 8498 - 1394)
    # seen on the AH since, by searching for them yourself
    L.execute("(...).RecordLive(3611, 7600)", ns)
    assert boots(L, ns)[0] == "Buy Plans: Boots on the AH (76s 00c) · "
    # the Buy tab's check looks them up with the mats
    ns.AHTab("buy")
    assert label(L).startswith("Check prices for 5 items")
    L.execute("MOCK.items = { { buyoutAmount = 7700, quantity = 1 }, { buyoutAmount = 7500, quantity = 1 }, { buyoutAmount = 100, quantity = 1, containsOwnerItem = true } }")
    for i, p in {3478: 230, 2319: 110, 1705: 680, 2770: 180}.items():
        L.execute("MOCK.ah[%d] = { { unitPrice = %d, quantity = 500, numOwnerItems = 0 } }" % (i, p))
    ns.AHClick()
    for _ in range(20):
        if not label(L).startswith("Checking"):
            break
        item = int([c for c in calls(L) if c.startswith("search")][-1].split()[1])
        L.execute("""local id = ...
          if id == 3611 then MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = id }) else MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', id) end
          MOCK.gametime = MOCK.gametime + 2.5; for _, fn in ipairs({ unpack(MOCK.tickers) }) do fn() end""", item)
    assert boots(L, ns)[0] == "Buy Plans: Boots on the AH (75s 00c) · "
    r = next(r for r in rows(L) if r.get("title", "").startswith("Plans: Boots"))
    assert r["pill"] == "in Browse" and "To learn Boots" in r["sub"] and "set at 13s 94c" in r["tip"] and r["onClick"]
    assert not label(L).endswith("Plans: Boots x1")                          # (the button is for the mats)


def test_a_recipe_the_game_hasnt_loaded_is_named_and_the_panel_redrawn_when_a_name_comes():
    """2026-12-24, the owner's Buy tab: "item 3611 x1" """
    L, ns = start(DATA + CLIMB + PLANS + "ns.data.names[3611], ns.data.names[1705] = nil, nil",
                  pre="MOCK.p = { 237, 113, 690, 190 }; C_Item.GetItemNameByID = function(i) return MOCK.named and MOCK.named[i] end; C_Item.RequestLoadItemDataByID = function() end")
    boots(L, ns)
    ns.AHTab("buy")
    titles = lambda: [r["title"] for r in rows(L) if r.get("title")]
    assert "Plans: Boots x1" in titles() and "item 1705 x4" in titles()     # (the plan names the recipe; a mat it doesn't)
    L.execute("MOCK.named = { [1705] = 'Lesser Moonstone' }; MOCK.fire('GET_ITEM_INFO_RECEIVED', 1705, true)")
    assert "Lesser Moonstone x4" in titles()


def test_a_recipe_in_your_bags_is_learned_not_bought_again():
    L, ns = start(DATA + CLIMB + PLANS, pre=SINGLE)
    cost = boots(L, ns)[1]
    L.execute("MOCK.counts[3611] = 1")
    how, now, net = boots(L, ns)
    assert how == "Learn it: it's in your bags · " and now == cost - 1394 and net == -10000
    assert len(list(ns.CraftRecipes("Tarn Ember").values())) == 0
