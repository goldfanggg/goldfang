"""Each ruleset's own auction house prices (2026-11-27, the owner on a PvP-ruleset priest: "now do the PvP auction house
prices"). Forever's rulesets each have their own auction houses: the game keeps the AH prices it sees per ruleset, the
companion finds each ruleset's house from them and prices it from the feed, and the game builds only its own ruleset's
plan and prices."""
import json

import pytest
lupa = pytest.importorskip("lupa.lua51")
import pandas as pd

from wowgold import addon as W
from wowgold import analytics as A
from wowgold import ingest
from wowgold import pipeline as P
from wowgold import pricefeed as PF
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_rulesets import RULES

IRON = 2772


def feed(now):
    """the feed: the Normal house 114, two other Horde ones, an Alliance one and a neutral one; Iron Ore priced at each"""
    def h(name, mn, spd=20.0):
        return {"name": name, "at": now - 600, "items": {str(IRON): [mn + 5, mn, 300, 12, spd, mn, 0.5]}}
    return {"v": 1, "at": now - 600, "houses": {"114": h("Horde Auction House", 1000), "113": h("Horde Auction House", 1500),
                                                "120": h("Horde Auction House", 2500), "110": h("Alliance Auction House", 1520),
                                                "116": h("Blackwater Auction House", 4000, 0.5)}}


def saved(tmp_path, body):
    p = tmp_path / "Goldfang.lua"
    p.write_text(body, encoding="utf-8")
    return p


def test_the_game_keeps_each_rulesets_ah_prices_apart():
    L, ns = load_addon(None, setup=RULES)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("GoldfangDB.live = { [2772] = '1000:1794000000' }")
    # on the PvP ruleset: its own table; Normal's is neither read nor written
    assert ns.Live(IRON) is None
    ns.SetLive(IRON, 1500, 1794000100, 300)
    assert L.execute("return GoldfangDB.liveSets.PvP[2772]") == "1500:1794000100:300"
    assert L.execute("return GoldfangDB.live[2772]") == "1000:1794000000"
    assert ns.Live(IRON)[0] == 1500
    # and on Normal, Normal's
    L.execute("MOCK.rules = {}")
    assert ns.Live(IRON)[0] == 1000
    # a scan on PvP is marked with its ruleset; its age counts on PvP only
    L.execute("MOCK.rules = { [31] = true }")
    L.execute("GoldfangDB.lastScan = { t = time() - 60, n = 5, r = 'PvP' }")
    assert ns.LastScan() is not None
    L.execute("MOCK.rules = {}")
    assert ns.LastScan() is None


def test_ingest_tags_live_prices_and_scans_with_their_ruleset(con, tmp_path):  # noqa: F811
    p = saved(tmp_path, f"""GoldfangDB = {{
  live = {{ [{IRON}] = "1000:{T0}" }},
  liveSets = {{ PvP = {{ [{IRON}] = "1500:{T0 + 5}:300" }} }},
  scans = {{ {{ t = {T0}, mode = "dump", n = 1, d = "{IRON}:1000:200" }},
            {{ t = {T0 + 9}, mode = "dump", n = 1, d = "{IRON}:1500:300", r = "PvP" }} }} }}""")
    ingest.ingest_addon(con, p)
    assert sorted(con.execute("SELECT ruleset, price FROM addon_live").fetchall()) == [("Normal", 1000), ("PvP", 1500)]
    assert sorted(con.execute("SELECT ruleset, min FROM addon_scans").fetchall()) == [("Normal", 1000), ("PvP", 1500)]


def test_a_rulesets_house_is_found_from_its_own_characters_ah_visits(con, tmp_path):  # noqa: F811
    import time
    now = int(time.time())
    f = feed(now)
    con.execute("INSERT INTO addon_characters (character, faction, ruleset) VALUES ('Tarn Ember', 'H', 'PvP')")
    # Normal saw 114's price, PvP saw 1500: 113 (Horde) and 110 (Alliance) both list it at about that
    rows = [(1000 + i, now - 60, 1000, "Normal") for i in range(8)] + [(2000 + i, now - 60, 1500, "PvP") for i in range(8)]
    for h in f["houses"].values():
        mn = h["items"][str(IRON)][1]
        h["items"].update({str(1000 + i): [0, 1000 if mn == 1000 else 9999] for i in range(8)})
        h["items"].update({str(2000 + i): [0, mn] for i in range(8)})
    con.executemany("INSERT INTO addon_live (item_id, t, price, ruleset) VALUES (?,?,?,?)", rows)
    r = PF.detect(con, f, ruleset="PvP", faction="H", taken={114})
    assert r["house"] == 113 and 110 not in r["scores"] and 114 not in r["scores"]
    # without the faction it can't tell 113 from the Alliance house
    assert PF.detect(con, f, ruleset="PvP", taken={114})["house"] is None
    # Normal's own detection sees only Normal's visits
    assert PF.detect(con, f)["house"] == 114
    # the pipeline keeps it next to the Normal one
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "house.json").write_text(json.dumps({"house_id": 114}), encoding="utf-8")
    log = []
    assert P.resolve_ruleset_houses(tmp_path, con, f, ["PvP"], 114, log.append) == {"PvP": 113}
    kept = json.loads((tmp_path / "data" / "house.json").read_text(encoding="utf-8"))
    assert kept["house_id"] == 114 and kept["rulesets"]["PvP"]["house_id"] == 113
    assert "auction house is 113" in log[0]
    # and isn't looked for again
    assert P.resolve_ruleset_houses(tmp_path, con, {}, ["PvP"], 114, log.append) == {"PvP": 113} and len(log) == 1


def test_another_rulesets_prices_come_from_its_house_in_the_feed(con, monkeypatch):  # noqa: F811
    import time
    f = feed(int(time.time()))
    monkeypatch.setattr(A, "load_house", lambda rs="Normal": {"Normal": 114, "PvP": 113}.get(rs))
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    normal = A.current_prices(con).set_index("item_id")
    with W.priced_for("PvP", f):
        assert (A.RULESET, A.HOUSE_ID, A.USE_TSM) == ("PvP", 113, False) and A.FEED_REGION
        pvp = A.current_prices(con).set_index("item_id")
        body = W.prices_body(con, as_set=True)
    # everything as it was after
    assert (A.RULESET, A.HOUSE_ID, A.FEED) == ("Normal", 114, {})
    assert pvp.at[IRON, "api_min"] == 1500 and pvp.at[IRON, "price_source"] == "feed"
    assert IRON not in normal.index or normal.at[IRON, "api_min"] != 1500
    assert body.startswith("{at = ") and "house = 113" in body
    # no house found yet: the region's figures (and your scans on that ruleset, none here)
    monkeypatch.setattr(A, "load_house", lambda rs="Normal": 114 if rs == "Normal" else None)
    with W.priced_for("PvP", f):
        p = A.current_prices(con).set_index("item_id")
        assert A.HOUSE_ID is None and p.at[IRON, "DBRegionSoldPerDay"] > 0 and p.at[IRON, "price_source"] != "feed"


def sets_files():
    data = W.render_data_sets_lua({"Normal": {"generated": 1, "names": {IRON: "Iron Ore"}, "items": {}, "plan": {"tag": "normal"}},
                                   "PvP": {"generated": 1, "names": {IRON: "Iron Ore"}, "items": {}, "plan": {"tag": "pvp"}}})
    prices = W.render_prices_sets_lua({"Normal": "{at = 5, source = 'tsm', feed = false, house = 114, prices = {}}",
                                       "PvP": "{at = 6, source = 'region', feed = true, house = 113, prices = {[2772] = '1500'}}"})
    return data, prices


def load_with(setup, data, prices):
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    from tests.test_addon_lua import ADDON
    from pathlib import Path
    L.execute((Path(__file__).parent / "wow_mock.lua").read_text(encoding="utf-8"))
    L.execute(setup)
    ns = L.table()
    for name, src in (("Pack.lua", (ADDON / "Pack.lua").read_text(encoding="utf-8")), ("Data.lua", data), ("Prices.lua", prices)):
        L.eval("loadstring")(src, "@" + name)("Goldfang", ns)
    return L, ns


def test_the_game_builds_only_its_own_rulesets_plan_and_prices():
    data, prices = sets_files()
    assert data.count("ns.RulesetSet(\"data\"") == 2 and prices.count("ns.RulesetSet(\"prices\"") == 2
    L, ns = load_with(RULES, data, prices)
    assert ns.data.plan.tag == "pvp" and ns.prices[IRON] == "1500" and ns.pricesHouse == 113 and ns.pricesAt == 6
    assert ns.pricesSource == "region" and ns.pricesFeed is True and ns.dataRuleset == "PvP"
    # Normal: Normal's
    L, ns = load_with(RULES + "MOCK.rules = {}", data, prices)
    assert ns.data.plan.tag == "normal" and ns.prices[IRON] is None and ns.pricesHouse == 114
    # the game hasn't said the ruleset as the files load: Normal's for now, then the right one at login
    L, ns = load_with(RULES + "SAVED_RULES = C_GameRules; C_GameRules = nil", data, prices)
    assert ns.data.plan.tag == "normal"
    L.execute("C_GameRules = SAVED_RULES")
    ns.PickRulesetSets()
    assert ns.data.plan.tag == "pvp" and ns.prices[IRON] == "1500"
    # a ruleset with none of its own: nothing (another ruleset's prices would be another auction house's)
    L, ns = load_with(RULES + "MOCK.rules = { [33] = true }", data, prices)
    assert ns.data is None and ns.pricesHouse is None


def test_only_the_normal_ruleset_writes_the_plain_files():
    plain = W.render_data_sets_lua({"Normal": {"generated": 1, "names": {}, "items": {}, "plan": {}}})
    assert "ns.data = {" in plain and "RulesetSet" not in plain


def test_the_whole_addon_loads_a_two_ruleset_data_file_and_says_whose_prices():
    data, prices = sets_files()
    L, ns = load_addon(data, setup=RULES)
    L.eval("loadstring")(prices, "@Prices.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    lines = {c.what: c.detail for c in ns.SelfCheck().values()}
    assert "this ruleset's auction house" in lines["Prices"]


def test_totals_say_whose_characters_they_are():
    # the companion counts each ruleset's characters only (goal gold, Stats, the week's review): the game says so
    L, ns = load_addon(None, setup=RULES)
    assert ns.CharactersLabel() == "your PvP characters"
    L.execute("MOCK.rules = {}")
    assert ns.CharactersLabel() == "all characters"                    # one ruleset: as before


def test_a_character_of_the_other_faction_gets_no_flips_from_your_auction_house():
    """2026-12-22, the product review: Horde characters and a Human on one ruleset. The companion prices the Horde's
    auction house, and the Human was told to buy a flip listed there"""
    data = """local _, ns = ...
    ns.data = { generated = time(), names = {}, items = {}, copied = { chars = { ["Tarn Ember"] = { f = "Horde" }, ["Lira Ember"] = {} } },
      plan = { side = "H", crafts = {}, flags = {}, vendorFlips = { { item = 5, buy = 1, sell = 900, profit = 700, where = {} } }, snipe = { [5] = { s = 9 } },
        flips = { at = time(), list = { { item = 5, qty = 1, max = 10, cost = 10, sell = 900, profit = 700, spd = 9 } }, hold = {} } } }"""
    def boot(side):
        L, ns = load_addon(data, setup=f"UnitFactionGroup = function() return '{side}', '{side}' end")
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        L.execute("SlashCmdList.GOLDFANG('gold')")
        shown = lambda: " ".join(f"{d['title'] or ''} {d['sub'] or ''} {d['text'] or ''}"   # noqa: E731
                                 for d in L.execute("return GoldfangCurrentItems()").values())
        gold = " ".join(d.text or "" for d in ns.P.todayItems("Tarn Ember").values())   # (Today's steps)
        L.execute("SlashCmdList.GOLDFANG('flips')")
        return ns, gold, shown()
    ns, gold, flips = boot("Horde")
    assert ns.otherHouse is None and ns.FlipsFresh() and len(ns.VendorFlipList()) == 1
    assert "auction house. This character uses another one" not in gold
    ns, gold, flips = boot("Alliance")
    assert ns.otherHouse == "Horde" and not ns.FlipsFresh() and len(ns.VendorFlipList()) == 0
    assert ns.SnipeRegionPrices() and ns.data.plan.snipe is None
    assert "These prices are from the Horde auction house. This character uses another one" in gold
    assert "listed at the Horde auction house, where this character can't buy" in flips


def test_the_plan_says_whose_auction_house_it_is(monkeypatch):
    from wowgold import addon as AD, analytics as A, pipeline as PL
    feed = {"houses": {"114": {"name": "Horde Auction House", "at": 1}, "110": {"name": "Alliance Auction House", "at": 1},
                       "116": {"name": "Blackwater Auction House", "at": 1}}}
    assert [PL._house_side(h, feed, noted=False) for h in (114, 110, 116, 999)] == ["H", "A", None, None]
    monkeypatch.setattr(A, "HOUSE_SIDE", "H")
    monkeypatch.setattr(A, "load_house", lambda rs="Normal": 110)
    with AD.priced_for("PvP", feed):
        assert A.HOUSE_SIDE == "A"
    assert A.HOUSE_SIDE == "H"
    with AD.priced_for("Normal", feed):
        assert A.HOUSE_SIDE == "H"


def test_each_factions_auction_house_has_prices_of_its_own(tmp_path):
    """2026-12-22, the product review: an account with characters of both factions. A scan at the Alliance's auction house
    wrote over the Horde's prices, and the companion read both as one house's"""
    def login(name, side, level, more=""):
        full = {"H": "Horde", "A": "Alliance"}[side]
        L.execute(f"UnitName = function() return '{name}' end; UnitLevel = function() return {level} end; "
                  f"UnitFactionGroup = function() return '{full}', '{full}' end; {more} MOCK.now = (MOCK.now or time()) + 100")
        ns.keptKey = None
        L.execute("MOCK.fire('PLAYER_LOGIN')")
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); GoldfangDB.live = { [2772] = '900:1794000000' }")
    login("Tarn", "H", 40)
    ns.SetLive(IRON, 1000, 1794000100)
    login("Lira", "A", 12)
    assert ns.Live(IRON) is None                       # (the Horde's price isn't this character's)
    ns.SetLive(IRON, 5000, 1794000200)
    assert ns.Live(IRON)[0] == 5000
    assert L.eval("GoldfangDB.live[2772]") == "1000:1794000100" and L.eval("GoldfangDB.liveSets['Normal:A'][2772]") == "5000:1794000200"
    L.execute("GoldfangDB.bought = { [2772] = { unit = 7000, t = time(), rs = 1 } }")
    L.execute("GoldfangDB.snipeCheap = { Normal = { [2772] = 'h' } }")
    assert ns.Bought(IRON) is None                     # (nor is what the Horde character paid a floor here)
    L.execute("GoldfangDB.lastScan = { t = time() - 60, n = 5, r = 'Normal:A' }")
    assert ns.LastScan() is not None
    login("Tarn", "H", 40)
    assert ns.Live(IRON)[0] == 1000 and ns.LastScan() is None
    # the companion prices the Alliance's: its scans are the ones it reads now, and nothing is lost
    ns.data = L.eval("{ plan = { side = 'A' } }")
    ns.SettleHouse()
    assert L.eval("GoldfangDB.live[2772]") == "5000:1794000200" and ns.Live(IRON)[0] == 1000
    # (what the Horde character paid and saw cheap goes with it; 2026-12-22, the second review)
    assert ns.Bought(IRON).unit == 7000 and L.eval("GoldfangDB.bought[2772]") is None
    assert L.eval("GoldfangDB.snipeCheap['Normal:H'][2772]") == "h" and L.eval("GoldfangDB.snipeCheap.Normal") is None
    # your only character moves to the other faction: its scans are the account's again
    L.execute("GoldfangDB.gone = { Lira = 1 }")
    ns.data = L.eval("{ plan = { side = 'H' } }")
    ns.SettleHouse()
    login("Tarn", "A", 41)
    ns.SetLive(IRON, 6000, 1794000300)
    assert L.eval("GoldfangDB.live[2772]") == "6000:1794000300"


def test_a_buy_from_before_the_sides_were_told_apart_is_still_a_floor():
    """2026-12-22, the second review: after the update, the other faction's character could post under what it had paid"""
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None)
    L.execute("""GoldfangDB = GoldfangDB or {}
      GoldfangDB.bought = { [2772] = { unit = 7000, t = time() - 3600, rs = 1 } }
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L.execute("GoldfangDB.ahSide = nil")
    ns.data = L.eval("{ plan = { side = 'H' } }")
    L.execute("""local ns = ...; UnitFactionGroup = function() return 'Alliance', 'Alliance' end
      local me = next(GoldfangDB.chars); GoldfangDB.chars[me].faction = 'Alliance'
      GoldfangDB.chars['Tarn - Realm'] = { faction = 'Horde', level = 40 }
      ns.SettleHouse()""", ns)
    assert ns.aside == ":A" and ns.Bought(IRON).unit == 7000
    L.execute("GoldfangDB.bought[2772].t = time() + 60")                 # (bought since: the Horde character's own)
    assert ns.Bought(IRON) is None
