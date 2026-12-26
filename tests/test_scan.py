"""The AH price scan (Scan.lua; release plan section 6): the full dump where the client has it, else the browse
paged on a timer; every item's cheapest price and quantity saved, nothing bought or posted."""
from tests.test_addon_lua import load_addon

SETUP = """
MOCK.calls = {}
local function log(...) table.insert(MOCK.calls, table.concat({ ... }, " ")) end
MOCK.timers, MOCK.deadlines = {}, {}
-- (a page's deadline, 45 s, kept apart: the tests fire the page timers by number)
C_Timer.After = function(d, fn) table.insert(d >= 45 and MOCK.deadlines or MOCK.timers, fn) end
Enum.AuctionHouseFilter = { PoorQuality = 0, ArtifactQuality = 6 }
Enum.AuctionHouseSortOrder = { Price = 0, Name = 1 }
MOCK.pages = { { { itemKey = { itemID = 2772 }, minPrice = 300, totalQuantity = 40 }, { itemKey = { itemID = 2589 }, minPrice = 25, totalQuantity = 500 } },
               { { itemKey = { itemID = 3858 }, minPrice = 900, totalQuantity = 12 }, { itemKey = { itemID = 2589 }, minPrice = 20, totalQuantity = 10, containsOwnerItem = true } } }
MOCK.page = 0
C_AuctionHouse = {
  SendBrowseQuery = function() log("browse") end,
  RequestMoreBrowseResults = function() log("more") end,
  GetBrowseResults = function() return MOCK.pages[1] end,
  HasFullBrowseResults = function() return MOCK.page >= #MOCK.pages end,
  PlaceBid = function() log("BID") end, ConfirmCommoditiesPurchase = function() log("BUY") end,
}
"""


def boot(extra=""):
    L, ns = load_addon(None, setup=SETUP + extra)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.AHIsOpen = L.eval("function() return true end")
    return L, ns


def test_browse_pages_on_a_timer_until_the_ah_is_done():
    L, ns = boot()
    ok, msg = ns.ScanStart()
    assert ok and "page by page" in msg
    L.execute("MOCK.page = 1; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')")
    assert ns.ScanRunning() and len(list(L.execute("return MOCK.timers").values())) == 1
    L.execute("MOCK.timers[1](); MOCK.page = 2; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_ADDED', MOCK.pages[2])")
    assert not ns.ScanRunning()
    calls = list(L.execute("return MOCK.calls").values())
    assert calls == ["browse", "more"]                       # searches only: no bid, no buy
    live = L.execute("return GoldfangDB.live")
    assert live[2772].startswith("300:") and live[2772].endswith(":40") and live[2589].startswith("25:")   # not your 20c
    assert tuple(ns.Live(2772))[0::2] == (300, 40)
    sc = list(L.execute("return GoldfangDB.scans").values())[0]
    assert sc.mode == "browse" and sc.n == 3 and "3858:900:12" in sc.d


def test_a_page_the_ah_never_answers_ends_the_scan_with_what_it_has():
    # (the 2026-12-08 review: it sat on "Scanning: first page..." for good)
    L, ns = boot()
    ns.ScanStart()
    L.execute("MOCK.page = 1; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')")
    L.execute("MOCK.deadlines[1]()")                    # page 1 came: its deadline does nothing
    assert ns.ScanRunning()
    L.execute("MOCK.timers[1]()")                       # page 2 asked for, no answer
    L.execute("MOCK.deadlines[2]()")
    assert not ns.ScanRunning() and L.execute("return GoldfangDB.lastScan.n") == 2
    # a first page that never comes: nothing to keep, the button is free again
    L2, ns2 = boot()
    ns2.ScanStart()
    L2.execute("MOCK.deadlines[1]()")
    assert not ns2.ScanRunning() and L2.execute("return GoldfangDB.lastScan") is None and ns2.ScanStart()[0]


def test_closing_the_ah_stops_the_scan_and_keeps_what_it_read():
    L, ns = boot()
    ns.ScanStart()
    L.execute("MOCK.page = 1; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED'); MOCK.fire('AUCTION_HOUSE_CLOSED')")
    assert not ns.ScanRunning() and L.execute("return GoldfangDB.lastScan.n") == 2
    L.execute("for _, fn in ipairs(MOCK.timers) do fn() end")    # the pending page doesn't fire with the AH shut
    ns.AHIsOpen = L.eval("function() return false end")
    assert list(L.execute("return MOCK.calls").values()) == ["browse"]


def test_the_full_dump_is_one_request_where_the_client_has_it():
    L, ns = boot("""
C_AuctionHouse.ReplicateItems = function() table.insert(MOCK.calls, "dump") end
C_AuctionHouse.GetNumReplicateItems = function() return 2 end
C_AuctionHouse.GetReplicateItemInfo = function(i)
  if i == 0 then return 'Iron Ore', nil, 20, 1, true, 1, 0, 0, 0, 6000, 0, false, nil, 'x', 'x', 0, 2772, true end
  return 'Iron Ore', nil, 5, 1, true, 1, 0, 0, 0, 1400, 0, false, nil, 'y', 'y', 0, 2772, true
end""")
    ok, msg = ns.ScanStart()
    assert ok and "in one go" in msg
    L.execute("MOCK.fire('REPLICATE_ITEM_LIST_UPDATE')")
    assert tuple(ns.Live(2772))[0::2] == (280, 25)
    # within 15 minutes it falls back to the browse
    ok, msg = ns.ScanStart()
    assert ok and "page by page" in msg


def test_without_the_companion_tooltips_use_your_scans():
    L, ns = boot()
    L.execute("GoldfangDB.live = { [2772] = (300 .. ':' .. (time() - 7200) .. ':40') }")
    lines = {l[1]: l[2] for l in ns.TooltipLines(2772).values()}
    import re
    plain = re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|]*\|t", "", lines["Your AH"])
    assert "40 listed, your scan 2h ago" in plain and plain.startswith("from 3")


def test_only_its_own_pages_count_and_one_request_at_a_time():
    """2026-11-15 review: Snipe's pages (and your own searches) were taken as the scan's, each queueing another page."""
    L, ns = boot()
    ns.ScanStart()
    L.execute("MOCK.page = 1; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')")       # the scan's first page
    L.execute("MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_ADDED', MOCK.pages[2])")         # someone else's page: ignored
    assert len(list(L.execute("return MOCK.timers").values())) == 1                       # one next page queued, not two
    L.execute("MOCK.timers[1](); MOCK.timers[1]()")                                        # firing twice still asks once
    assert list(L.execute("return MOCK.calls").values()).count("more") == 1


def test_it_waits_for_snipe_auto_scan_and_falls_back_when_no_dump_comes():
    L, ns = boot("""
C_AuctionHouse.ReplicateItems = function() table.insert(MOCK.calls, "dump") end
C_AuctionHouse.GetNumReplicateItems = function() return 0 end
C_AuctionHouse.GetReplicateItemInfo = function() end""")
    ns.SnipeAutoOn = L.eval("function() return true end")
    ok, msg = ns.ScanStart()
    assert not ok and "auto-scan" in msg
    ns.SnipeAutoOn = L.eval("function() return false end")
    ok, msg = ns.ScanStart()
    assert ok and "in one go" in msg
    L.execute("for _, fn in ipairs(MOCK.timers) do fn() end")                             # 30 s, no dump arrived
    assert list(L.execute("return MOCK.calls").values()) == ["dump", "browse"]


def test_the_scan_prices_button_shows_how_far_it_has_got():
    """2026-11-27, the owner: "clicked scan prices, how do I know when it's done? Can we have some progress feedback?" """
    L, ns = boot()
    L.execute("MOCK.labels = {}; MOCK.printed = {}")
    ns.OnScanProgress = L.eval("function() table.insert(MOCK.labels, ns_ScanLabel()) end")
    L.globals().ns_ScanLabel = ns.ScanLabel
    ns.Print = L.eval("function(m) table.insert(MOCK.printed, m) end")
    assert ns.ScanLabel() == "Scan prices"
    ns.ScanStart()
    L.execute("MOCK.page = 1; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')")
    L.execute("MOCK.timers[1](); MOCK.page = 2; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_ADDED', MOCK.pages[2])")
    labels = list(L.execute("return MOCK.labels").values())
    assert labels == ["Scanning: first page...", "Scanning: page 2, 2 items", "Scan prices"]
    printed = list(L.execute("return MOCK.printed").values())
    # (no companion here: what the scan did for you, not "/reload ... for the companion": 2026-12-15)
    assert printed[-1].startswith("AH scan done: 3 items priced") and "now use your own realm's prices" in printed[-1]
    # the dump: per cent of the rows read
    L, ns = boot("""
C_AuctionHouse.ReplicateItems = function() end
C_AuctionHouse.GetNumReplicateItems = function() return 2500 end
C_AuctionHouse.GetReplicateItemInfo = function(i) return 'x', nil, 1, 1, true, 1, 0, 0, 0, 100, 0, false, nil, 'y', 'y', 0, 1000 + i, true end""")
    ns.ScanStart()
    assert ns.ScanLabel() == "Scanning: waiting for the AH..."
    L.execute("MOCK.timers = {}; MOCK.fire('REPLICATE_ITEM_LIST_UPDATE')")
    assert ns.ScanLabel() == "Scanning: 40%"
    L.execute("MOCK.timers[1]()")
    assert ns.ScanLabel() == "Scanning: 80%"
    L.execute("MOCK.timers[2]()")
    # (2,500 items: saved 1,500 a frame, the 2026-12-08 speed check)
    assert ns.ScanLabel() == "Scanning: saving..." and L.execute("return GoldfangDB.lastScan") is None
    L.execute("MOCK.timers[3]()")
    assert ns.ScanLabel() == "Scan prices" and L.execute("return GoldfangDB.lastScan.n") == 2500
    # closing the AH part way says it stopped, not done
    L, ns = boot()
    L.execute("MOCK.printed = {}")
    ns.Print = L.eval("function(m) table.insert(MOCK.printed, m) end")
    ns.ScanStart()
    L.execute("MOCK.page = 1; MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED'); MOCK.fire('AUCTION_HOUSE_CLOSED')")
    assert list(L.execute("return MOCK.printed").values())[-1].startswith("AH scan stopped (auction house closed): kept the 2 items")


def test_the_companion_reads_live_prices_in_both_saved_formats():
    # 2026-11-21 memory pass: a string each ("price:at" or "price:at:qty"); saved data from before, a table each
    from wowgold.ingest import _live
    assert _live("300:1794500000:40") == (300, 1794500000)
    assert _live("25:1794500000") == (25, 1794500000)
    assert _live({"price": 300, "at": 5, "q": 1}) == (300, 5)
    assert _live("junk") == (None, None) and _live(None) == (None, None)


def test_the_full_dump_leaves_out_your_own_listings():
    """2026-12-22, the product review: they'd be the price the Post tab undercuts"""
    L, ns = boot("""
C_AuctionHouse.ReplicateItems = function() end
C_AuctionHouse.GetNumReplicateItems = function() return 2 end
C_AuctionHouse.GetReplicateItemInfo = function(i)
  if i == 0 then return 'Iron Ore', nil, 20, 1, true, 1, 0, 0, 0, 6000, 0, false, nil, 'x', 'x', 0, 2772, true end
  return 'Iron Ore', nil, 5, 1, true, 1, 0, 0, 0, 1400, 0, false, nil, UnitName('player'), 'y', 0, 2772, true
end""")
    ns.ScanStart()
    L.execute("MOCK.fire('REPLICATE_ITEM_LIST_UPDATE')")
    assert tuple(ns.Live(2772))[0::2] == (300, 20)


def test_a_stack_under_a_copper_each_is_scanned_as_one_copper():
    """2026-12-23: saved as 0, and the share server refused everything the player sent with it"""
    L, ns = boot("""
C_AuctionHouse.ReplicateItems = function() end
C_AuctionHouse.GetNumReplicateItems = function() return 1 end
C_AuctionHouse.GetReplicateItemInfo = function() return 'Iron Ore', nil, 20, 1, true, 1, 0, 0, 0, 10, 0, false, nil, 'x', 'x', 0, 2772, true end""")
    ns.ScanStart()
    L.execute("MOCK.fire('REPLICATE_ITEM_LIST_UPDATE')")
    assert tuple(ns.Live(2772))[0::2] == (1, 20)
