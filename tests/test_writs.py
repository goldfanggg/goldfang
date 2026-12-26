"""Craftsman's Writs that pay (Writs.lua, WritData.lua, wowgold/writs.py; 2026-12-22)."""
import re

from tests.test_opportunities import boot
from wowgold import writs as W

SLEEP, SLEEP_POTION = 264117, 12190      # Artisan, Blasted Lands (4), Kum'isha the Collector
BAG, RUNECLOTH_BAG = 264153, 14046       # Artisan, the same place
MANA, MANA_POTION = 264013, 3385         # Journeyman, Ashenvale (331)


def _boot(prices, level=60, done=()):
    L, ns, _ = boot()
    rows = ", ".join(f"[{i}] = '{p}'" for i, p in prices.items())
    ids = ", ".join(f"[{q}] = true" for q in done)
    L.execute(f"""local ns = ...
      ns.prices = {{ {rows} }}; ns.pricesAt = time(); ns.pricesSource = nil
      UnitLevel = function() return {level} end
      ns.qdb = ns.qdb or {{}}; ns.qdb.zoneLevel = {{ [4] = 50, [331] = 22 }}
      ns.ZoneName = function(a) return ({{ [4] = 'Blasted Lands', [331] = 'Ashenvale' }})[a] end
      local d = {{ {ids} }}; ns.QuestDone = function(q) return d[q] or false end
      GoldfangDB.live = {{}}; ns.WritsReset()""", ns)
    return L, ns


def _page(L, ns):
    return list(L.eval("function(ns) local t = {}; ns.WritItems(t); return t end")(ns).values())


PRICES = {SLEEP: "1300", SLEEP_POTION: "400", BAG: "100", RUNECLOTH_BAG: "50000", MANA: "500", MANA_POTION: "300"}


def test_writs_that_cost_less_than_the_pouch_are_listed_by_zone():
    L, ns = _boot(PRICES)
    w = ns.WritsThatPay()
    # the bag costs more than an Artisan pouch is likely to hold (4g 20s), so it isn't there
    assert int(w.n) == 2 and int(w.total) == 150
    assert int(w.gain) == (42000 - 1700) + (7000 - 800) and int(w.cost) == 2500
    page = _page(L, ns)
    assert page[0].header == "Craftsman's Writs"
    assert page[1].title == "2 writs pay more than they cost" and "about 25s in all" in page[1].sub
    assert page[2].pill == "add to Buy tab"
    page.pop(2)
    assert [p.title for p in page[2:]] == ["Blasted Lands: 1 writ", "Ashenvale: 1 writ"]
    assert "Kum'isha the Collector takes it." in page[2].tip and "writ 13s" in page[2].tip
    page[2].onClick()
    assert int(ns.arrowOverride.t.area) == 4 and ns.arrowOverride.title == "Kum'isha the Collector"


def test_the_cheapest_listing_counts_before_the_usual_price():
    L, ns = _boot({**PRICES, SLEEP_POTION: "90000,,,,3,400"})
    assert int(ns.WritsThatPay().n) == 2


def test_a_writ_with_none_up_for_sale_isnt_offered():
    """your auction house's listings are known (the bag's writ is up), and the Sleeping potion's writ has none"""
    L, ns = _boot({**PRICES, MANA: "500,,,,2,450", MANA_POTION: "300,,,,4,280", SLEEP_POTION: "400,,,,9,400"})
    assert [int(z.area) for z in ns.WritsThatPay().zones.values()] == [331]
    L.execute(f"C_Item.GetItemCount = function(id) return id == {SLEEP} and 1 or 0 end")   # (you have it: it stays)
    ns.WritsReset()
    assert int(ns.WritsThatPay().n) == 2


def test_a_writ_whose_item_nobody_lists_isnt_offered():
    """the writ is up, the potion it asks for isn't: you'd hold a writ you can't hand in"""
    L, ns = _boot({**PRICES, MANA: "500,,,,2,450"})
    assert int(ns.WritsThatPay().n) == 0
    L.execute(f"C_Item.GetItemCount = function(id) return id == {MANA_POTION} and 1 or 0 end")
    ns.WritsReset()
    assert [int(z.area) for z in ns.WritsThatPay().zones.values()] == [331]


def test_a_zone_without_a_level_counts_as_a_high_one():
    """Deadwind Pass has no quest level to go by: a level 35 was sent to it"""
    row = next(r for r in _data() if r[4] == 41)
    prices = {row[1]: "100", row[2]: "100"}
    assert int(_boot(prices, level=35)[1].WritsThatPay().n) == 0
    assert int(_boot(prices, level=50)[1].WritsThatPay().n) == 1


def test_one_youve_done_is_left_out_and_its_tooltip_says_so():
    quest = next(r for r in _data() if r[1] == SLEEP)[0]
    L, ns = _boot(PRICES, done=[quest])
    w = ns.WritsThatPay()
    assert int(w.n) == 1 and int(w.done) == 1
    assert "you've done 1 of 150" in _page(L, ns)[1].sub
    assert "already done" in ns.WritLines(SLEEP)[1][2]
    assert ns.WritLines(MANA)[1][2] == "Ash'alari, Ashenvale" and "up to 1g" in ns.WritLines(MANA)[3][2]
    assert ns.WritLines(2771) is None


def test_a_level_too_low_or_a_zone_too_dangerous_isnt_offered():
    assert int(_boot(PRICES, level=9)[1].WritsThatPay().n) == 0
    assert int(_boot(PRICES, level=16)[1].WritsThatPay().n) == 0         # (Ashenvale's quests are about 22)
    assert int(_boot(PRICES, level=20)[1].WritsThatPay().n) == 1
    assert int(_boot(PRICES, level=40)[1].WritsThatPay().n) == 1         # (Artisan from 35, but Blasted Lands is 50)


def test_no_prices_no_section():
    L, ns = _boot({})
    assert _page(L, ns) == []


def test_the_gold_page_has_it():
    L, ns = _boot(PRICES)
    assert "Craftsman's Writs" in [x.header for x in ns.GoldItems().values() if x.header]


def _shop(L, ns):
    return list(L.eval("function(ns) local t = {}; ns.WritBuyItems(t); return t end")(ns).values())


def test_the_buy_tab_lists_them_once_asked_with_a_most_that_still_pays():
    L, ns = _boot(PRICES)
    L.execute(POUCH + "HAVE = {}")
    assert _shop(L, ns) == []                                          # not until you put them there
    _page(L, ns)[2].onClick()
    assert ns.WritBuyOn() and _page(L, ns)[2].pill == "on Buy tab"
    rows = _shop(L, ns)
    assert [r.item for r in rows if r.item] == [SLEEP, SLEEP_POTION, MANA, MANA_POTION]
    assert "Blasted Lands" in rows[1].sub and "about 13s" in rows[1].sub
    # both at their most: 20s still left of what the pouch is counted at
    for a, b, pay in ((1300, 400, 42000), (500, 300, 7000)):
        slack = pay - a - b - 2000
        assert int(a + slack / 2) + int(b + slack / 2) <= pay - 2000
    # what you have comes off; with both, it's ready
    was = rows[2].value
    L.execute(f"HAVE = {{ [{SLEEP}] = 1 }}")
    assert [r.item for r in _shop(L, ns) if r.item] == [SLEEP_POTION, MANA, MANA_POTION]
    assert _shop(L, ns)[1].value == was                     # (its most stays: the writ may have cost its own)
    L.execute(f"HAVE = {{ [{SLEEP}] = 1, [{SLEEP_POTION}] = 1 }}")
    assert _shop(L, ns)[-1].text.startswith("1 writ is ready to hand in")
    _page(L, ns)[2].onClick()
    assert _shop(L, ns) == []


def test_a_row_searches_the_games_auction_window_and_says_so_when_it_cant():
    L, ns = _boot(PRICES)
    L.execute("""
      SAID, FIND = {}, nil
      C_Item.GetItemInfo = function(id) if id ~= 5 then return "Item " .. id end end
      AuctionHouseFrameDisplayMode = { Buy = "buy" }
      AuctionHouseFrame = CreateFrame("Frame")
      AuctionHouseFrame.SetDisplayMode = function(_, m) MODE = m end
      AuctionHouseFrame.SearchBar = { SetSearchText = function(_, t) TEXT = t end }
      -- (as the game's: a category picked before narrows every search until it's taken off)
      CATEGORY = 'Weapons'
      AuctionHouseFrame.GetCategoriesList = function() return { SetSelectedCategory = function(_, c) CATEGORY = c end } end
      AuctionHouseFrame.SendBrowseQuery = function(_, t, lo, hi, filters)
        FIND, WITHIN, NARROWED = t, CATEGORY, lo ~= 0 or hi ~= 0 or #filters > 0 end""")
    L.execute("local ns = ...; ns.Print = function(t) SAID[#SAID + 1] = t end", ns)
    g = L.globals()
    assert ns.AHSearch(77) is False and "Search the auction house for: Item 77" in g.SAID[1]   # (no auctioneer open)
    L.execute("""Enum = Enum or {}; Enum.PlayerInteractionType = Enum.PlayerInteractionType or {}
      Enum.PlayerInteractionType.Auctioneer = Enum.PlayerInteractionType.Auctioneer or 21
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.Auctioneer)""")
    assert ns.AHSearch(77) is True and (g.FIND, g.TEXT, g.MODE) == ("Item 77", "Item 77", "buy")
    assert g.WITHIN is None and g.NARROWED is False   # (in every category, whatever was picked before)
    assert ns.AHSearch(5) is False and "still loading" in g.SAID[2]
    L.execute("AuctionHouseFrame.SendBrowseQuery = function() error('changed') end")
    assert ns.AHSearch(78) is False and "Item 78" in g.SAID[3]


POUCH = """
  T = {}; C_Timer.After = function(_, fn) T[#T + 1] = fn end
  MOCK.gametime = 100; MOCK.money = 50000
  HAVE = { [284586] = 3, [284584] = 1 }
  C_Item.GetItemCount = function(id) return HAVE[id] or 0 end
  SLOT = 284586
  C_Container.GetContainerItemInfo = function() return { itemID = SLOT, stackCount = 1 } end
  function use() C_Container.UseContainerItem(0, 1) end
  function wait(n) for _ = 1, n do MOCK.gametime = MOCK.gametime + 1; local t = T; T = {}; for _, fn in ipairs(t) do fn() end end end
"""


def _pouches():
    L, ns = _boot(PRICES)
    L.execute(POUCH)
    return L, ns, lambda tier=3: (lambda p: p and p[tier] and (p[tier].n, p[tier].c))(L.globals().GoldfangDB.pouches)


def test_a_pouch_you_open_is_measured_and_counts_more_with_each():
    L, ns, got = _pouches()
    assert ns.PouchPay(3) == (42000, 0)
    L.execute("use(); wait(1); HAVE[284586] = 2; wait(1); MOCK.money = 80000; wait(3)")   # (its money a moment later)
    assert got() == (1, 30000)
    pay, n, avg = ns.PouchPay(3)
    assert (pay, n, avg) == ((42000 * 4 + 30000) / 5, 1, 30000)
    # two in a row are counted together
    L.execute("use(); HAVE[284586] = 1; MOCK.money = 110000; use(); HAVE[284586] = 0; MOCK.money = 140000; wait(3)")
    assert got() == (3, 90000)
    assert "You've opened 3 of the \"up to 6g\" pouch, 3g on average" in _page(L, ns)[1].tip
    assert "about 3g 68s" in ns.WritLines(SLEEP)[3][2] or "about 3g 69s" in ns.WritLines(SLEEP)[3][2]


def test_money_from_elsewhere_isnt_taken_for_a_pouch():
    sell = "MOCK.money = 90000; HAVE[284586] = 2; wait(4)"
    for case in ("use(); MOCK.fire('QUEST_TURNED_IN', 1, 0, 40000); " + sell,          # a quest paid too
                 "MOCK.fire('MERCHANT_SHOW'); use(); " + sell,                           # sold to a merchant
                 "MOCK.fire('MAIL_SHOW'); use(); " + sell,                               # sent, or mail opened
                 "SLOT = 2771; use(); " + sell,                                          # another item
                 "use(); SLOT = 284584; use(); HAVE[284584] = 0; " + sell,               # two kinds at once
                 "use(); MOCK.money = 900000; HAVE[284586] = 2; wait(4)",                # far more than it can hold
                 "use(); MOCK.money = 90000; wait(20); HAVE[284586] = 2; wait(4)"):      # never opened
        L, ns, got = _pouches()
        L.execute(case)
        assert not got(), case
    L, ns, got = _pouches()   # (and the window closed again: measured)
    L.execute("MOCK.fire('MERCHANT_SHOW'); MOCK.fire('MERCHANT_CLOSED'); use(); " + sell)
    assert got() == (1, 40000)


def _data():
    text = W.ADDON_FILE.read_text(encoding="utf-8")
    body = text[text.index("[[\n") + 3:text.index("\n]]")]
    return [tuple(int(x) if re.fullmatch(r"\d+", x) else x for x in line.split(",")) for line in body.split("\n")]


def test_the_data_has_each_writ_once():
    d = _data()
    assert len(d) == 150 and len({r[0] for r in d}) == len({r[1] for r in d}) == 150
    assert {r[1] for r in d} == set(range(264011, 264161))               # (Writs.lua's FIRST and LAST)
    assert [sum(1 for r in d if r[3] == t) for t in (1, 2, 3)] == [45, 60, 45]


def test_rows_reads_a_quest_and_leaves_out_one_with_a_part_missing(monkeypatch):
    m = {"X-Quest-94004-S": {1: "Craftsman's Writ: Elixir", 4: 10}, "X-Quest-94004-2": {3: [264011]},
         "X-Quest-94004-3": [[257281]], "X-Quest-94004-10": {3: [[264011, None, 0], [3391, None, 0]]},
         "X-Npc-257281-7": {36: [[38.4, 61.13]]}, "X-Npc-257281-S": {1: "Sos'mol"},
         "X-Quest-94005-S": {1: "Craftsman's Writ: Lost", 4: 20}, "X-Quest-94005-2": {3: [264012]},
         "X-Quest-94005-3": [[1]], "X-Quest-94005-10": {3: [[264012, None, 0], [5, None, 0]]},
         "X-Quest-94006-S": {1: "Another quest", 4: 20}}
    monkeypatch.setattr(W.Q, "_row", lambda meta, k: meta.get(k))
    assert W.rows(m) == [(94004, 264011, 3391, 1, 36, 38.4, 61.1, "Sos'mol")]
    assert "94004,264011,3391,1,36,38.4,61.1,Sos'mol" in W.render_lua(W.rows(m))


def _carry(L, ns):
    """the Sleeping potion's writ and its potion are in your bags"""
    L.execute(POUCH + f"""HAVE = {{ [{SLEEP}] = 1, [{SLEEP_POTION}] = 1 }}
      local ns = ...; ns.db.held = {{ [ns.CharKey()] = {{ bags = {{ [{SLEEP}] = 1, [{SLEEP_POTION}] = 1 }} }} }}""", ns)
    ns.WritsReset()


def test_a_writ_you_hold_stays_listed_when_the_next_one_costs_more_than_it_pays():
    """2026-12-22, the product review: both bought, and once the next writ up was dearer nothing said where to take them"""
    L, ns = _boot({**PRICES, SLEEP: "90000"})
    assert [int(z.area) for z in ns.WritsThatPay().zones.values()] == [331]     # (not one to buy at 9g)
    _carry(L, ns)
    ns.SetWritBuy(True)
    w = ns.WritsThatPay()
    assert int(w.n) == 2 and int(w.cost) == 800 and int(w.zones[1].gain) == 42000 - 380   # (the potion sells for 4s less 5%)
    assert _shop(L, ns)[-1].text.startswith("1 writ is ready to hand in")
    tip = next(p.tip for p in _page(L, ns) if p.title and p.title.startswith("Blasted Lands"))
    assert "you have the writ, you have the item" in tip
    # an item worth more sold than the pouch holds isn't one to hand in
    L, ns = _boot({**PRICES, SLEEP_POTION: "90000"})
    _carry(L, ns)
    assert [int(z.area) for z in ns.WritsThatPay().zones.values()] == [331]


def test_a_held_pair_without_any_price_is_listed_and_costs_nothing_more():
    L, ns = _boot({SLEEP: "", SLEEP_POTION: ""})
    _carry(L, ns)
    w = ns.WritsThatPay()
    assert (int(w.n), int(w.cost), int(w.gain)) == (1, 0, 42000)
    assert _page(L, ns)[1].sub.startswith("You have what it takes")


def test_a_writ_handed_in_leaves_the_list_at_once():
    L, ns = _boot(PRICES)
    assert int(ns.WritsThatPay().n) == 2
    row = ns.WritsThatPay().zones[1].rows[1].r
    L.execute("local ns, q = ...; ns.QuestDone = function(x) return x == q end; MOCK.fire('QUEST_TURNED_IN', 1, 0, 0)", ns, row.quest)
    assert int(ns.WritsThatPay().n) == 2                       # (another quest: the list isn't worked out again)
    L.execute("MOCK.fire('QUEST_TURNED_IN', ..., 0, 0)", row.quest)
    assert int(ns.WritsThatPay().n) == 1
