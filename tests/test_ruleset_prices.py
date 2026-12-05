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
