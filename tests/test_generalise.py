"""Release plan section 1: what was built around one player, now from data (events, auction house, supply list,
characters)."""
import json
import time

from wowgold import analytics as A
from wowgold import bnet
from wowgold import db as D
from wowgold import pipeline
from wowgold import raidprep as RP
from tests.test_addon_lua import load_addon


def test_events_come_from_the_events_file():
    raids = A.event("raids")
    assert raids["date"] == A.RAID_UNLOCK.isoformat() and raids["notes"]
    assert A.event("ah_rules")["ts"] == 1794938400


def test_supply_says_who_from_your_professions():
    chars = {"Tarn Ember": {"Mining": {"rank": 134}}, "Lira Ember": {"Skinning": {"rank": 93}}}
    assert RP.supply_who("Mining", 125, "mines", "", chars) == "Tarn mines it"
    assert RP.supply_who("Mining", 175, "smelts", "Goblin Sapper and dense stones need it", chars) == \
        "Tarn from Mining 175: Goblin Sapper and dense stones need it"
    assert RP.supply_who("Skinning", 150, "skins", "", {}) == "Skinning 150"       # none of yours has it
    assert RP.supply_who(None, None, None, "drops at 50+", chars) == "drops at 50+"


class FakeClient:
    """Three Horde houses; 114 holds the prices you saw and your auction."""
    def __init__(self):
        self.calls = []

    def get(self, path, ns):
        self.calls.append(path)
        if path.endswith("/auctions/index"):
            return 200, json.dumps({"auctions": [{"id": i, "name": n} for i, n in
                                                 ((110, "Alliance Auction House"), (113, "Horde Auction House"),
                                                  (114, "Horde Auction House"), (116, "Blackwater Auction House"))]}).encode(), {}
        house = int(path.split("/")[-2] if path.endswith("commodities") else path.split("/")[-1])
        if path.endswith("commodities"):
            base = 1000 if house == 114 else 1500
            return 200, json.dumps({"auctions": [{"id": k, "item": {"id": k}, "quantity": 5, "unit_price": base + k}
                                                 for k in range(1, 9)]}).encode(), {}
        items = [{"id": 99, "item": {"id": 500}, "quantity": 1, "buyout": 2999}] if house == 114 else []
        return 200, json.dumps({"auctions": items}).encode(), {}


def test_your_auction_house_is_the_one_that_matches_your_visits(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    now = int(time.time())
    con.executemany("INSERT INTO addon_live (item_id, t, price) VALUES (?,?,?)", [(k, now - 600, 1000 + k) for k in range(1, 9)])
    con.execute("INSERT INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status) VALUES ('Tarn Ember', 1, 500, 1, 2999, 'active')")
    fc = FakeClient()
    r = bnet.detect_house(con, fc, "H")
    assert r["house"] == 114 and r["scores"][114] == 8 + 5 and set(r["scores"]) == {113, 114, 116}   # no Alliance house
    # the pipeline keeps the answer
    logs = []
    cfg = pipeline.load_config(tmp_path)
    monkey_house = pipeline.resolve_house(tmp_path, cfg, con, fc, logs.append)
    assert monkey_house in (114, A.load_house())   # (a real data/house.json in the project wins when there is one)


def test_no_visits_yet_says_so(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    r = bnet.detect_house(con, FakeClient(), "H")
    assert r["house"] is None and "open the auction house" in r["reason"]


def test_characters_record_their_faction_and_realm():
    L, ns = load_addon(None, setup="UnitFactionGroup = function() return 'Horde', 'Horde' end\n"
                                   "UnitRace = function() return 'Orc', 'Orc', 2 end\nUnitClass = function() return 'Warrior', 'WARRIOR', 1 end")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    c = list(L.execute("return GoldfangDB.chars").values())[0]
    assert (c.faction, c.race, c["class"], c.realm) == ("Horde", 2, "WARRIOR", "CAMWOW US1 Realm 5 PvE")


def test_region_comes_from_your_characters(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    cfg = pipeline.load_config(tmp_path)
    assert pipeline.resolve_region(cfg, con) == "us" and cfg["api"]["namespace"] == "dynamic-forever-us"
    con.execute("INSERT INTO addon_characters (character, faction, region) VALUES ('Someone Else', 'A', 'eu')")
    cfg = pipeline.load_config(tmp_path)
    assert pipeline.resolve_region(cfg, con) == "eu"
    assert (cfg["api"]["namespace"], cfg["api"]["static_namespace"]) == ("dynamic-forever-eu", "static-forever-eu")


def test_a_german_client_logs_and_matches_english_zone_names():
    L, ns = load_addon(None, setup="GetRealZoneText = function() return 'Tausend Nadeln' end\n"
                                   "C_Map = { GetBestMapForUnit = function() return 1441 end }")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.qdb = L.eval("{ zones = { [400] = 'Thousand Needles', [17] = 'The Barrens' }, maps = { [400] = 1441, [17] = 1413 } }")
    assert ns.CurrentZone() == "Thousand Needles"
    L.execute("C_Map.GetBestMapForUnit = function() return 9999 end")    # a map the quest data doesn't cover
    assert ns.CurrentZone() == "Tausend Nadeln"
