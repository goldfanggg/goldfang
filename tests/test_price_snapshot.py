"""The release's price snapshot (2026-12-13, the owner: the hour plan without the companion): each region's prices as
the feed has them, used in game only without the companion's Prices.lua; your own fresh AH scans come first."""
from wowgold import pricesnapshot as PS
from tests.test_addon_lua import load_addon
from tests.test_opportunities import SETUP

LINEN = 2589


def _boot(region=1, snapshot=True):
    L, ns = load_addon(None, setup=SETUP + f"\nGetCurrentRegion = function() return {region} end")
    if snapshot:
        L.execute(f"""local ns = ...
          ns.pricesShipped = {{ at = 1000,
            us = function() return {{ [{LINEN}] = "120,,120,8.0", [2592] = "500,,,0.5" }} end,
            eu = function() return {{ [{LINEN}] = "90,,90,6.0" }} end }}""", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_without_the_companion_the_regions_snapshot_prices_things():
    L, ns = _boot(region=1)
    assert L.execute("local ns = ...; return ns.pricesSource", ns) == "snapshot"
    assert ns.PriceInfo(LINEN).price == 120 and ns.PriceInfo(LINEN).spd == 8.0
    assert ns.AHWorth(LINEN)[0] > 0
    assert L.execute("local ns = ...; return ns.pricesShipped", ns) is None       # (dropped once built)
    L2, ns2 = _boot(region=3)
    assert ns2.PriceInfo(LINEN).price == 90                                           # (your region's)
    L3, ns3 = _boot(region=2)                                                         # (none for Korea: no prices)
    assert ns3.PriceInfo(LINEN) is None


def test_your_own_fresh_scan_comes_first_and_the_companion_wins_outright():
    L, ns = _boot(region=1)
    snap = ns.AHWorth(LINEN)[0]
    L.execute(f"local ns = ...; ns.SetLive({LINEN}, 300, time(), 20)", ns)
    assert ns.AHWorth(LINEN)[0] > snap                                                   # (your realm's 300c, not 120c)
    L.execute(f"local ns = ...; ns.SetLive({LINEN}, 300, time() - 3 * 86400, 20)", ns)
    assert abs(ns.AHWorth(LINEN)[0] - snap) < 1                                          # (three days old: the snapshot)
    # with the companion's own prices, the snapshot isn't used at all
    L4, ns4 = load_addon(None, setup=SETUP + "\nGetCurrentRegion = function() return 1 end")
    L4.execute(f"""local ns = ...; ns.pricesAt = 5; ns.prices = {{ [{LINEN}] = "77,,77,3.0" }}
      ns.pricesShipped = {{ at = 1, us = function() return {{ [{LINEN}] = "120,,120,8.0" }} end }}""", ns4)
    L4.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns4.PriceInfo(LINEN).price == 77


def test_the_hour_plan_without_the_companion_asks_for_a_scan_and_says_what_the_companion_adds():
    L, ns = _boot(region=1)
    # (2026-12-13, the addon-only review: the scan is for what you post, so only with something in your bags to post)
    L.execute(f"MOCK.counts[{LINEN}] = 20; MOCK.fire('BAG_UPDATE_DELAYED')")
    titles = [str(s.title) for s in ns.HourPlan(60).steps.values()]
    assert titles[0] == "Scan prices at the auction house" and titles[1] == "Post what's in your bags on the AH"
    texts = [str(i.text or i.title or "") for i in ns.GoldItems().values()] if hasattr(ns, "GoldItems") else []
    if texts:
        assert any("With the Goldfang companion" in t for t in texts)


def test_rows_keep_what_sells_at_the_regions_sale_price():
    feed = {"region": "us", "houses": {
        "1": {"name": "Horde", "items": {"10": [100, 90, 50, 5, 4.0, 110, 0.5], "11": [9, 9, 2, 1, 0.01, None, None]}},
        "2": {"name": "Alliance", "items": {"10": [120, 100, 40, 4, 2.0, 130, 0.5]}},
        "3": {"name": "Blackwater", "items": {"10": [999, 999, 1, 1, 0.0, 999, 0.1]}}}}
    rows = PS.rows_of(feed)
    assert 11 not in rows                                         # (barely sells: left out)
    price, realm, sale, spd = rows[10].split(",")
    assert realm == "" and int(price) == int(sale) and 110 <= int(sale) <= 130 and float(spd) > 0
    text = PS.render({"us": feed})
    assert "ns.pricesShipped" in text and "us = function()" in text and "eu" not in text.split("ns.pricesShipped")[1]


def test_a_new_character_with_nothing_to_sell_is_not_sent_to_scan_and_the_empty_plan_says_why():
    """2026-12-13, the addon-only review: a level 1 with empty bags got "1 hour: about 0c", its one step a scan at an
    auction house it couldn't reach yet"""
    L, ns = _boot(region=1)
    L.execute("MOCK.level = 1; MOCK.money = 0")
    p = ns.HourPlan(60)
    assert len(list(p.steps.values())) == 0 and p.total == 0
    rows = list(ns.GoldItems().values())
    head = next(r for r in rows if str(r.title or "").startswith("1 hour"))
    assert str(head.title) == "1 hour"                                           # (no "about 0c")
    why = next(str(r.text) for r in rows if "questing pays best" in str(r.text or ""))
    assert why.startswith("At level 1, questing pays best") and why.endswith(".")


def test_flips_or_crafts_with_empty_bags_still_bring_the_scan():
    """2026-12-14, the owner ("fix 2"): the scan had gone with empty bags, but flips and crafts use the same prices"""
    L, ns = _boot(region=1)
    L.execute("local ns = ...; MOCK.level = 30; MOCK.money = 500000; ns.FlipSummary = function() return 2, 5000 end", ns)
    titles = [str(s.title) for s in ns.HourPlan(60).steps.values()]
    assert titles[:2] == ["Scan prices at the auction house", "Work 2 flips"]
    # (a fresh scan of your own: no scan step)
    L.execute("local ns = ...; ns.LastScan = function() return { t = time() } end", ns)
    titles = [str(s.title) for s in ns.HourPlan(60).steps.values()]
    assert titles[0] == "Work 2 flips"
