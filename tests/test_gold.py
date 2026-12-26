"""Gold while levelling and Details > Gold (Gold.lua, Bags.lua's BagsForAH, Visit.lua's AH stop, AH.lua's post cap;
2026-11-29, the owner: "The point was to be gold focused ... please work on all the other aspects"), and the companion's
sales by hour (analytics.sales_hours / post_window, the feed's hours)."""
import sqlite3

import pytest

pytest.importorskip("lupa.lua51")

from tests.test_visit import _boot, _at, _stops, _bags, _ITEMS, _TOWN, _SVC

_SVC_AH = {**_SVC, "ah": "42@H@Auctioneer Tal@400:52,52"}


def _prices(L, ns, rows):
    """ns.data.items rows: {item: (price, sold a day)}"""
    for i, (p, s) in rows.items():
        L.execute(f"local ns = ...; ns.data.items[{i}] = {{ p = {p}, s = {s} }}", ns)
    ns.BagsForAHReset()


# ------------------------------------------------------------------------------------------------ bags and the AH stop

def test_bags_for_the_ah_are_what_sells_there_for_clearly_more_than_a_vendor_pays():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 20, 50002: 3}, {50001: 1, 50002: 0})
    _prices(L, ns, {50001: (200, 30), 50002: (6, 30)})       # (the fang: 6c on the AH, 5c at a vendor: not worth it)
    lst, total = ns.BagsForAH()
    assert [(int(x.item), int(x.qty)) for x in lst.values()] == [(50001, 20)] and int(total) == 3800
    assert ns.BagsForAHText() == "1 item, about 38s 00c (Linen Cloth x20)"
    _prices(L, ns, {50001: (200, 0.2)})                      # (hardly sells: not for the AH)
    assert int(ns.BagsForAH()[1]) == 0


def test_mount_money_adds_an_ah_stop_in_town_when_the_bags_hold_enough():
    L, ns = _boot(_TOWN, svc=_SVC_AH, setup=_ITEMS)
    _bags(L, {50001: 100}, {50001: 1})
    _prices(L, ns, {50001: (200, 30)})                       # 100 x 1s 90c = 1g 90s
    ns.SetMountMoney(False)
    _at(L, ns, 49, 51)
    assert not any("AH" in s for s in _stops(ns))
    ns.VisitReset()
    ns.SetMountMoney(True)
    _at(L, ns, 49, 51)
    stops = _stops(ns)
    assert "Post on the AH: about 1g 90s" in stops
    # done once the auction house has been open and closed this visit
    L.execute("MOCK.fire('AUCTION_HOUSE_CLOSED')")
    _at(L, ns, 53, 54)
    assert not any("AH" in s for s in _stops(ns))


def test_too_little_to_sell_is_no_ah_stop():
    L, ns = _boot(_TOWN, svc=_SVC_AH, setup=_ITEMS)
    ns.SetMountMoney(True)
    _bags(L, {50001: 5}, {50001: 1})
    _prices(L, ns, {50001: (200, 30)})                       # 9s 50c: under the stop's minimum
    _at(L, ns, 49, 51)
    assert not any("AH" in s for s in _stops(ns))


def test_the_vendor_stop_says_what_to_keep_for_the_ah():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 20}, {50001: 1})
    _prices(L, ns, {50001: (200, 30)})
    L.execute("MOCK.free = 4")
    g = None
    for s in _at(L, ns, 49, 51).values():
        if s.st and s.st.k == "vendor":
            g = s
    assert g is not None and "keep for the AH: 1 item, about 38s" in g.special.why


# ------------------------------------------------------------------------------------------------ nodes

_NODES = """
local ns = ...
ns.qdb.nodes = { ['Copper Vein'] = 'M:1|400:30:50,50', ['Iron Deposit'] = 'M:125|400:12:40,40', Peacebloom = 'H:1|17:20:30,30' }
ns.qdb.nodeGph = { ['Iron Deposit'] = 12500 }
ns.data.items[2770] = { p = 100, s = 50 }   -- Copper Ore
ns.data.items[2835] = { p = 20, s = 10 }    -- Rough Stone
ns.MyProfessions = function() return { { name = 'Mining', rank = 50, max = 75 } } end
"""


def test_a_node_is_worth_its_yield_at_todays_prices_after_the_cut():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute(_NODES, ns)
    v, prof, need = ns.NodeValue("Copper Vein")
    assert (int(v), prof, int(need)) == (201, "Mining", 1)    # (2 ore x 1s + 0.6 stone x 20c) x 0.95
    assert int(ns.NodeValue("Iron Deposit")[0]) == 500           # (no prices: the companion's 125s an hour / 25 nodes)
    assert ns.NodeWords("Iron Deposit") == "Iron Deposit: ~5s 00c a node · needs Mining 125 (you: 50)"
    assert int(ns.NodeValue("Tin Vein")[0]) == 606               # (Tin Ore doesn't sell on the AH here: its vendor 3s x 2)
    assert ns.NodeWords("Copper Vein").startswith("Copper Vein: ~2s 01c a node")
    assert ns.NodeValue("Linen Cloth") is None


def test_gather_here_lists_what_you_can_gather_in_this_zone_with_mount_money_on():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute(_NODES, ns)
    _at(L, ns, 49, 51)
    ns.SetMountMoney(False)
    assert ns.GatherHereLine() is None
    ns.SetMountMoney(True)
    line = ns.GatherHereLine()[0]
    assert line == "Gather here: Copper Vein ~2s 01c"           # (Tin needs 65; Peacebloom's another zone, no Herbalism)
    # kept for the zone, your skill and the prices (2026-12-09: every node read at each Next box redraw): no node read
    # again till one of them changes, then the new answer at once
    n = L.eval("""function(ns) local real, n = ns.NodeRow, 0
      ns.NodeRow = function(...) n = n + 1; return real(...) end
      ns.GatherHereLine()
      local kept = n
      ns.MyProfessions = function() return { { name = 'Mining', rank = 130, max = 150 } } end
      local line = ns.GatherHereLine()
      ns.NodeRow = real
      return kept, line end""")(ns)
    assert n[0] == 0 and n[1].startswith("Gather here: Iron Deposit")   # (Mining 130: Iron opens, worth most)


def test_a_node_tooltip_gets_its_worth():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute(_NODES, ns)
    L.execute("""
      FakeTTTextLeft1 = { GetText = function() return 'Copper Vein\\nSilverleaf' end }
      MOCK.ttLines = {}
      FakeTT = { NumLines = function() return 1 end, GetName = function() return 'FakeTT' end,
                 AddLine = function(_, s) table.insert(MOCK.ttLines, s) end, Show = function() end }
    """)
    ns.NodeTooltip(L.eval("FakeTT"))
    lines = list(L.eval("MOCK.ttLines").values())
    assert len(lines) == 2 and lines[0].startswith("Goldfang: Copper Vein: ~2s 01c a node")
    assert lines[1].startswith("Goldfang: Silverleaf") and "no auction price" in lines[1]


# ------------------------------------------------------------------------------------------------ mount money

def test_mount_progress_counts_what_the_quests_still_pay():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("MOCK.money = 300000")                           # 30g, a level-30 character, the 100g mount at 40
    m = ns.MountProgress()
    assert int(m.level) == 40 and int(m.target) == 1000000 and int(m.have) == 300000
    assert int(m.short) == 1000000 - 300000 - int(m.toCome)
    ns.SetMountMoney(True)
    text, tip, _figures = ns.MountLine()   # (and its figures, for the Next box's spine)
    # (a section with its figures side by side: 2026-12-15, the owner, "structure these tooltips better")
    lines = L.eval("TIPTEXT")(tip).split("\n")
    assert text == "30g/100g" and lines[0] == "Mount money: Riding at 40  30%"
    assert "Your gold: 30g" in lines and "Needed by level 40: 100g" in lines


# ------------------------------------------------------------------------------------------------ posting

def test_posting_is_capped_at_what_sells_in_an_auctions_time():
    from tests.test_ah_panel import open_ah, DATA, AH
    from tests.test_addon_lua import load_addon   # noqa: F401  (open_ah's)
    import tests.test_ah_panel as T
    data = DATA.replace("[2771] = { p = 250, fl = 200, dp = 5 }", "[2771] = { p = 250, fl = 200, dp = 5, s = 4.2 }")
    old = T.DATA
    T.DATA = data
    try:
        L, ns, label, calls = open_ah(AH)
    finally:
        T.DATA = old
    assert int(ns.PostCap(2771)[0]) == 5                          # 4.2 a day, 24 h auctions: 5
    assert label() == "Check the AH price for Tin Ore x5"
    assert "posting 5 of 29: about 4.2 sell a day here" in T.strip(L.execute("return GoldfangAHFrame.status:GetText()"))


# ------------------------------------------------------------------------------------------------ alerts, the hour, Gold

def test_price_alerts_for_what_you_watch_when_it_is_well_under_its_usual():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("local ns = ...; ns.data.generated = time() - 600; ns.prices = { [50001] = '200,200,,30,500,150,,' }", ns)
    assert len(ns.PriceAlerts()) == 0                          # (not watched)
    assert ns.WatchToggle(50001) is True
    a = ns.PriceAlerts()
    assert len(a) == 1 and int(a[1].now) == 150 and int(a[1].usual) == 200
    L.execute("local ns = ...; ns.prices[50001] = '200,200,,30,500,170,,'", ns)   # 15% under: not an alert
    assert len(ns.PriceAlerts()) == 0
    L.execute("local ns = ...; ns.prices[50001] = '200,200,,30,500,150,,'; ns.data.generated = time() - 4 * 3600", ns)
    assert len(ns.PriceAlerts()) == 0                          # (old prices: not trusted for an alert)


def test_a_watched_item_can_have_a_price_of_your_own():
    # 2026-12-22: "tell me when it's under 30g", whatever it usually sells for
    L, ns = _boot(_TOWN, setup=_ITEMS)
    said = []
    ns.Print = lambda t, *a: said.append(str(t))
    L.execute("local ns = ...; ns.data.generated = time() - 600; ns.prices = { [50001] = '200,200,,30,500,150,,' }", ns)
    ns.Prompt = L.eval("function(text, default, fn) ns_prompt, ns_default = fn, default end")
    ns.WatchAsk()
    L.execute("ns_prompt('50001')")                            # the item, then the box asks for the price
    assert L.eval("GoldfangDB.settings.watch[50001]") is True and L.eval("ns_default") == ""
    L.execute("ns_prompt('1s 40c')")
    assert int(L.eval("GoldfangDB.settings.watch[50001]")) == 140
    assert len(ns.PriceAlerts()) == 0                          # (25% under the usual, but over your own price)
    L.execute("local ns = ...; ns.prices[50001] = '200,200,,30,500,140,,'", ns)
    a = ns.PriceAlerts()
    assert len(a) == 1 and int(a[1].own) == 140
    ns.SayPriceAlerts()
    assert "at 1s 40c (your price is 1s 40c; on your watch list)" in said[-1]
    # its row says your price, a click asks for it again with the price in the box, and nonsense changes nothing
    row = next(d for d in ns.GoldItems().values() if d.item == 50001 and d.dim)
    assert "at 1s 40c or less" in row.sub
    row.onClick()
    assert L.eval("ns_default") == "1s 40c"
    L.execute("ns_prompt('cheap')")
    assert int(L.eval("GoldfangDB.settings.watch[50001]")) == 140 and "couldn't read" in said[-1]
    # a price over the usual works too, and an item with no usual price at all
    L.execute("ns_prompt('3s')")
    assert int(ns.PriceAlerts()[1].own) == 300
    # emptied: back to 20% under. Right-click: not watched
    L.execute("ns_prompt('')")
    assert L.eval("GoldfangDB.settings.watch[50001]") is True
    row.onRightClick()
    assert L.eval("GoldfangDB.settings.watch[50001]") is None
    L.execute("ns_prompt('5s')")                               # (the box still open: it doesn't come back)
    assert L.eval("GoldfangDB.settings.watch[50001]") is None


def test_got_an_hour_posts_the_bags_first_then_the_best_gold_an_hour():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 20}, {50001: 1})
    _prices(L, ns, {50001: (200, 30)})
    ns.FarmFor = L.eval("function() return { kind = 'mob', name = 'Galak Scout', gph = 30000, area = 400, x = 30, y = 40 } end")
    p = ns.HourPlan(60)
    steps = list(p.steps.values())
    assert steps[0].title == "Post what's in your bags on the AH" and int(steps[0].mins) == 5
    rest = 60 - sum(int(s.mins) for s in steps[:-1])
    assert steps[-1].title.startswith("Farm Galak Scout") and int(steps[-1].mins) == rest
    assert int(steps[-1].gold) == 30000 * rest // 60           # the rest of the hour at 3g an hour
    items = list(ns.GoldItems().values())
    # (the session plan's first row under its header: today's steps come first since 2026-12-11, the cross-check)
    at = next(i for i, x in enumerate(items) if x.header == "Got some time?")
    assert items[at + 1].title.startswith("1 hour: about")


def test_details_has_a_gold_section_and_gf_hour_prints_the_plan():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    items = ns.DetailItems("gold", ns.PlayerName(), 100000)
    heads = [x.header for x in items.values() if x.header]
    # (the session plan first: the bounty is on Trophies since 2026-12-11, the cross-check)
    assert heads[0] in ("Today's steps", "Got some time?") and "Got some time?" in heads and "Cheap now" in heads
    assert "Today's bounty" not in heads and "Gathering that pays" not in heads
    L.execute("SlashCmdList.GOLDFANG('hour 30')")
    chat = [str(c) for c in L.eval("MOCK.chat").values()]
    assert any("Got 30 minutes?" in c or "Got an hour? Nothing to plan" in c for c in chat)


# ------------------------------------------------------------------------------------------------ the companion

def _hours_db(hourly):
    """a house's snapshots a day apart for 4 days, an hour apart, `hourly[h]` units bought of 40 items each UTC hour"""
    con = sqlite3.connect(":memory:")
    con.executescript("""CREATE TABLE ah_snapshots (snapshot_id INTEGER PRIMARY KEY, house_id INT, kind TEXT, last_modified INT);
                         CREATE TABLE ah_item_stats (snapshot_id INT, item_id INT, gone_not_short_quantity INT, gone_quantity INT,
                                                     market_unit INT);""")
    t0, sid = 1_800_000_000 - (1_800_000_000 % 86400), 0
    for k in range(4 * 24):
        sid += 1
        t = t0 + k * 3600 + 1800 + 3600   # (each snapshot half an hour into the next hour: sold in the hour before)
        con.execute("INSERT INTO ah_snapshots VALUES (?, 114, 'realm', ?)", (sid, t))
        h = (t - 1800) // 3600 % 24
        for item in range(40):
            con.execute("INSERT INTO ah_item_stats VALUES (?, ?, ?, ?, 100)", (sid, 1000 + item, hourly[h], hourly[h]))
    return con


def test_sales_hours_finds_the_busy_evening_and_says_it_in_your_time():
    from wowgold import analytics as A
    busy = [2] * 24
    for h in (19, 20, 21, 22):
        busy[h] = 10
    con = _hours_db(busy)
    hours = A.sales_hours(con, 114)
    assert hours and abs(sum(hours) - 1) < 1e-2 and max(hours) == hours[20]
    w = A.post_window(hours, offset_s=0)
    assert w["from"] == 19 and w["to"] == 23 and w["share"] > 0.4
    assert A.post_window(hours, offset_s=-5 * 3600)["from"] == 14
    assert A.post_window([1] * 24) is None                     # (flat: no hours worth naming)


def test_a_gap_in_the_snapshots_doesnt_make_the_next_hour_look_busy():
    from wowgold import analytics as A
    con = _hours_db([3] * 24)
    # (the PC asleep 6 hours: the snapshot after holds them all)
    con.execute("DELETE FROM ah_snapshots WHERE snapshot_id BETWEEN 30 AND 35")
    con.execute("UPDATE ah_item_stats SET gone_not_short_quantity = 18 WHERE snapshot_id = 36")
    hours = A.sales_hours(con, 114)
    usual = sorted(hours)[12]
    assert hours[12] <= usual * 1.1                            # (snapshot 36's hour: not 6 hours' sales)


def test_the_feed_carries_each_houses_hours():
    from wowgold import pricefeed as PF
    feed = {"houses": {"114": {"hours": [10] * 12 + [73] * 12}}}
    h = PF.hours_for(feed, 114)
    assert len(h) == 24 and h[0] == 0.01
    assert PF.hours_for({"houses": {"114": {"hours": [1] * 23}}}, 114) is None
    assert PF.hours_for({"houses": {"114": {"hours": [5000] * 24}}}, 114) is None


def test_the_welcome_says_which_gathering_pays_for_a_character_without_two_professions():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute(_NODES, ns)
    ns.MyProfessions = L.eval("function() return {} end")
    text = ns.GatherPickText(30)
    assert text.startswith("For gold while you level: Mining (~")
    L.execute("local ns = ...; ns.db.welcomeDone = nil; ns.db.guideSetup = nil", ns)
    ns.WelcomeOpen()
    assert L.eval("GoldfangWelcomeFrame.profs:GetText()") == text
    assert L.eval("GoldfangWelcomeFrame:GetHeight()") == 472   # (400 and the pick's 72: no dungeon or group questions)
    # (2026-12-14: in the order they paid gathered along the route, and what that was)
    assert "Mining (~" in text and "Gathered along your route, it paid about 100g by 60" in text and text.endswith("Learn it early, so your skill keeps up.")


# ------------------------------------------------------------------------------------------------ round two

def test_with_a_bank_character_the_stop_is_a_mailbox_to_send_them_there():
    L, ns = _boot(_TOWN, svc={**_SVC_AH, "mail": "60@@Mailbox@400:51,52"}, setup=_ITEMS)
    L.execute("local ns = ...; ns.db.roles = { ['Bank Ember'] = 'bank' }; ns.SameRuleset = function() return true end", ns)
    _bags(L, {50001: 100}, {50001: 1})
    _prices(L, ns, {50001: (200, 30)})
    ns.SetMountMoney(True)
    _at(L, ns, 49, 51)
    assert "Mail your AH goods to Bank Ember: about 1g 90s" in _stops(ns)
    L.execute("MOCK.fire('AUCTION_HOUSE_CLOSED')")                 # (not the auction house: still to do)
    _at(L, ns, 53, 54)
    assert any("Mail your AH goods" in s for s in _stops(ns))
    L.execute("MOCK.fire('MAIL_CLOSED')")
    _at(L, ns, 53, 54)
    assert not any("Mail your AH goods" in s for s in _stops(ns))


def test_a_profession_rank_due_is_a_trainer_stop_on_the_visit():
    L, ns = _boot(_TOWN, svc={**_SVC, "Mining": "43@H@Brek@400:52,48"}, setup=_ITEMS)
    ns.MyProfessions = L.eval("function() return { { name = 'Mining', rank = 75, max = 75 } } end")
    _at(L, ns, 49, 51)
    assert "Train Journeyman Mining at Brek" in _stops(ns)
    # (2026-12-05, the review: the class trainer's window closing isn't Brek's stop done)
    L.execute("UnitGUID = function() return 'Creature-0-1-0-1-3169-0000' end; MOCK.fire('TRAINER_SHOW'); MOCK.fire('TRAINER_CLOSED')")
    _at(L, ns, 53, 54)
    assert any("Mining" in s for s in _stops(ns))
    L.execute("UnitGUID = function() return 'Creature-0-1-0-1-43-0000' end; MOCK.fire('TRAINER_SHOW'); MOCK.fire('TRAINER_CLOSED')")
    _at(L, ns, 53, 54)
    assert not any("Mining" in s for s in _stops(ns))
    ns.VisitReset()
    _at(L, ns, 49, 51)                                              # (asked once: not again for that rank)
    assert not any("Mining" in s for s in (_stops(ns) or []))


def test_valuable_loot_says_keep_it_once():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _prices(L, ns, {50001: (40000, 0.5)})                          # (3g 80s after the cut: over 2g 60s, 10s a level at 26)
    ns.OnLooted(L.eval("{ [50001] = 1 }"))
    ns.OnLooted(L.eval("{ [50001] = 1 }"))
    said = [str(c) for c in L.eval("MOCK.chat").values() if "worth keeping" in str(c)]
    assert len(said) == 1 and "~3g 80s on the AH (a vendor pays 13c)" in said[0] and "about 4 a week" in said[0]
    _prices(L, ns, {50002: (60, 30)})                               # (60c: not worth a line)
    ns.OnLooted(L.eval("{ [50002] = 1 }"))
    assert len([c for c in L.eval("MOCK.chat").values() if "worth keeping" in str(c)]) == 1


def test_the_last_session_line():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      table.insert(ns.db.sessions, 1, { char = ns.CharKey(), start = 1000, stop = 1000 + 5400, fieldMoney = 11000,
        marketMoney = 12000, startMoney = 0, stopMoney = 23000 })""", ns)
    s = ns.LastSessionText()
    assert s == "last session (1 h 30 m): earned +1g 10s (coin 1g 10s, loot ~0c) · AH, mail and trades +1g 20s · ~73s 33c an hour."


def test_a_purchase_says_what_it_does_to_your_mount_money():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("MOCK.money = 300000")
    ns.SetMountMoney(True)
    w = ns.SpendWords(40000)
    assert w.startswith("Mount money 30g -> 26g of 100g")
    assert ns.SpendWords(500) is None                               # (5s: under 1% of the target)
    ns.SetMountMoney(False)
    assert ns.SpendWords(40000) is None


def test_a_node_whose_ore_just_rose_says_sell_soon():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute(_NODES, ns)
    L.execute("local ns = ...; ns.data.items[2770].rise = 0.15", ns)
    assert "up 15% in 2 days: sell soon" in ns.NodeWords("Copper Vein")


def test_a_farm_stop_prefers_a_zone_on_your_route():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      ns.qdb.nodes = { ['Copper Vein'] = 'M:1|17:30:20,20;400:20:50,50' }
      ns.qdb.nodeGph = { ['Copper Vein'] = 10000 }
      ns.qdb.zoneLevel = { [400] = 25, [17] = 25 }
      ns.MyProfessions = function() return { { name = 'Mining', rank = 50, max = 75 } } end""", ns)
    f = ns.FarmFor(26)
    assert f.name == "Copper Vein" and int(f.area) == 400           # (20 on the route beats 30 off it)


def test_a_big_shortfall_points_at_the_farm_near_the_mounts_level():
    # 2026-11-29, the owner's screenshot: a level 15 was told "Short about 113g: ~264.1 h of Earthroot". Since
    # 2026-12-14 (the owner, "go with option 1"), for the level 60 mount only: riding at 40 comes from posting your loot
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      ns.qdb.farms = { H = { [45] = '1@Plainstrider@3000@0@400:50,50', [60] = '2@Whirlwind Shredder@900000@0@400:40,40' } }
      MOCK.lvl = 45; MOCK.money = 10000; IsMounted = function() return true end""", ns)
    m = ns.MountProgress()
    assert m.level == 60 and int(m.short) > 0 and m.hours > 40
    w = ns.MountShortWords(m)
    assert w.startswith("Easier later: from level 60, Whirlwind Shredder") and "an hour, about" in w


def test_riding_at_40_says_post_your_loot_and_suggests_a_bank_alt():
    """2026-12-14, the owner: "work on the riding at 40 bank alt message": with a bank alt, Mount money's auction house
    stops are mailbox stops; without one, the mount line and the Gold page say so, and the Gold page's row opens
    Settings > Bank and alts"""
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("MOCK.lvl = 15; MOCK.money = 10000")
    m = ns.MountProgress()
    assert m.level == 40 and int(m.short) > 0
    assert ns.MountShortWords(m).startswith("Post the loot that sells on the auction house")
    tip = ns.MountBankTip(m)
    assert tip and tip.title == "Save the trips to the auction house" and tip.sub.endswith(".")
    ns.SetMountMoney(True)
    text, lines, _ = ns.MountLine()
    assert "Save the trips to the auction house: make one of your characters your bank alt" in L.eval("TIPTEXT")(lines)
    rows = list(ns.GoldItems().values())
    row = next(r for r in rows if str(r.title or "") == "Save the trips to the auction house")
    assert str(row.click) == "Click: Details > Settings > Bank and alts"
    # with a bank character of yours: no tip
    L.execute("local ns = ...; GoldfangDB.roles = { ['Bank Ember'] = 'bank' }; ns.SameRuleset = function() return true end", ns)
    assert ns.BankCharacter() == "Bank Ember" and ns.MountBankTip(ns.MountProgress()) is None


def test_gathering_prefers_the_zone_youre_in():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      ns.qdb.nodes = { ['Earthroot'] = 'H:15|17:30:20,20;400:20:50,50' }
      ns.qdb.nodeGph = { ['Earthroot'] = 4000 }
      ns.qdb.zoneLevel = { [400] = 15, [17] = 15 }
      ns.MyProfessions = function() return { { name = 'Herbalism', rank = 50, max = 75 } } end
      ns.GuideLegAreas = function() return { 400, 17 } end""", ns)
    f = ns.FarmFor(15)
    assert int(f.area) == 400   # (you're in 400: 20 here beats 30 a zone away)


def test_undercut_auctions_are_found_away_from_the_ah():
    # 2026-11-30, the owner: "do all of them", undercut alerts: your listings against the cheapest seen since you posted
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      local now = time()
      local me = ns.CharKey()
      GoldfangDB.auctions = { [me] = {
        [101] = { item = 2589, qty = 20, buyout = 30, status = 'active', posted = now - 7200, expires = now + 36000, t = now - 7200 },
        [102] = { item = 2589, qty = 20, buyout = 32, status = 'active', posted = now - 7200, expires = now + 36000, t = now - 7200 },
        [103] = { item = 2840, qty = 5, buyout = 500, status = 'active', posted = now - 600, expires = now + 36000, t = now - 600 } } }
      ns.prices = ns.prices or {}
      ns.prices[2589] = '40,,,,,26,,'      -- cheapest 26c, seen in the hourly snapshot after the Linen went up
      ns.prices[2840] = '600,,,,,400,,'    -- cheapest 400c, but that snapshot's older than the Copper Bar post
      ns.pricesAt = now - 1800
      ns.Floor = function() return nil end""", ns)
    u = list(ns.Undercuts().values())
    assert len(u) == 1 and int(u[0].item) == 2589 and int(u[0].n) == 2 and int(u[0].mine) == 30 and int(u[0].by) == 4
    text = ns.UndercutText(3)[0]
    assert text.startswith("2 of your auctions are undercut:") and "by 4c" in text
    L.execute("local ns = ...; ns.Floor = function() return 28 end", ns)   # (reposting 25c would go under your floor)
    assert len(list(ns.Undercuts().values())) == 0


def test_mount_money_shows_your_gold_with_the_items_to_sell_beside_it():
    # (2026-12-09, the owner: "why is this saying I have 40g" with 10g in coin: 33g of it was items to sell, ore for
    # smelting among them). The line and the bar lead with your gold; the items are a shade of their own and say so
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...
      MOCK.money = 100000
      if ns.session then ns.session.startMoney = MOCK.money end   -- (nothing earned since login)
      ns.data.plan.advice = ns.data.plan.advice or {}
      ns.data.plan.advice[ns.PlayerName()] = { goal = { goalLevel = 40, target = 1407000, total = 433729, gold = 97837,
        liquid = 335892, kept = 60000, projected = 873649, short = 533351 } }""", ns)
    m = ns.MountProgress()
    assert int(m.have) == 433729 and int(m.gold) == 97837 and int(m.goods) == 335892
    ns.SetMountMoney(True)
    text, tip, _ = ns.MountLine()
    assert text == "9g/141g"      # (the goal rounded as the page has it: 140g 70s)
    lines = L.eval("TIPTEXT")(tip).split("\n")
    assert "Your gold: 10g" in lines and "Items to sell, all characters: 34g" in lines   # (rounded; the bar shows whole gold)
    assert "Needed by level 40: 141g" in lines and "Still short: ~53g" in lines
    assert "Not counted: ~6g of materials your profession climbs will use." in lines
    assert ns.SpendWords(20000).startswith("Mount money 9g -> 7g of 141g")


def test_loot_the_companion_hasnt_priced_yet_is_on_the_post_list_from_the_price_file():
    # 2026-12-13, the owner: a recipe looted that hour, priced in its tooltip, "why aren't these on my post tab?": the
    # post list read only the companion's items; new loot is in the price file (Prices.lua) before the next run
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 2}, {50001: 1})
    L.execute("local ns = ...; ns.data.items[50001] = nil; ns.prices = ns.prices or {}; ns.prices[50001] = '12000,,12000,8'", ns)
    ns.BagsForAHReset()
    sell = [(int(x.item), int(x.qty), int(x.value)) for x in ns.SellFromBags(L.eval("{}")).values()]
    assert sell == [(50001, 2, 24000)]
    L.execute("local ns = ...; ns.prices[50001] = '12000,,12000,0.2'", ns)   # (hardly sells: not posted)
    ns.BagsForAHReset()
    assert len(ns.SellFromBags(L.eval("{}"))) == 0


def test_the_hour_spends_your_gold_once():
    """2026-12-22, the audit of the gold figures: the crafts' mats and the flips each had all of it, the reserve off twice"""
    L, ns = _boot(_TOWN, setup=_ITEMS)
    L.execute("""local ns = ...; MOCK.money = 110000; ns.Reserve = function() return 10000 end
      ns.BuildPlan = function(money) SEEN = money; return { spent = 99000, crafts = { { n = 1, c = { profit = 29700 } } } } end
      ns.FlipSummary = function(cash) FLIPS = cash; if cash >= 100000 then return 1, 30000 end return 0, 0 end""", ns)
    p = ns.HourPlan(60)
    assert L.eval("SEEN") == 110000 and L.eval("FLIPS") == 1000   # (BuildPlan keeps the reserve back itself)
    titles = [s.title for s in p.steps.values()]
    assert any("Make 1 craft" in t for t in titles) and not any("flip" in t for t in titles)
