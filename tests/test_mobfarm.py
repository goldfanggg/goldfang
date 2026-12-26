"""Mob farms (Goldfang 0.13): the mob of each loot window is logged, Questie's Forever data says who drops what, and
wowgold.mobfarm turns your own kills into gold per kill and per hour (2026-11-14: "How come you don't ever suggest
grinding certain mobs for certain items that sell well?")."""
import base64
import glob
import re
import struct
from pathlib import Path

from wowgold import ingest
from wowgold import mobfarm as MF
from wowgold import questie as Q
from tests.test_activity import SETUP as ACT_SETUP
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import DATA, SETUP, strip

LOOT = ACT_SETUP + """
MOCK.slots = {}
GetNumLootItems = function() return #MOCK.slots end
GetLootSourceInfo = function(slot) local s = MOCK.slots[slot]; if s then return unpack(s) end return MOCK.source end
"""


def test_each_loot_window_records_its_mob_and_a_second_window_is_skinning():
    L, ns = load_addon(None, setup=LOOT)
    L.execute("""MOCK.money = 1000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      -- a Whirlwind Shredder (11578): coin and an Elemental Air
      MOCK.source = 'Creature-0-1-2-3-11578-AA01'; MOCK.slots = { { 'Creature-0-1-2-3-11578-AA01', 1 } }
      MOCK.fire('LOOT_OPENED'); MOCK.money = 1040; MOCK.counts[7069] = 1; MOCK.fire('LOOT_CLOSED'); MOCK.after()
      -- the same corpse again: skinning, not a second kill
      MOCK.fire('LOOT_OPENED'); MOCK.counts[4234] = 1; MOCK.fire('LOOT_CLOSED'); MOCK.after()
      -- an AoE loot of two corpses of one kind
      MOCK.slots = { { 'Creature-0-1-2-3-11578-AA02', 1, 'Creature-0-1-2-3-11578-AA03', 1 } }
      MOCK.fire('LOOT_OPENED'); MOCK.money = 1100; MOCK.fire('LOOT_CLOSED'); MOCK.after()""")
    loot = [ns.LootRow(x) for x in map(ns.LootRow, L.globals().GoldfangDB.loot.values())]   # (a string a row since 2026-11-27)
    assert loot[0].k == "mob" and dict(loot[0].n) == {11578: 1} and dict(loot[0]["items"]) == {7069: 1}
    assert loot[1].k == "skin" and loot[1].n is None
    assert loot[2].k == "mob" and dict(loot[2].n) == {11578: 2} and loot[2].coin == 60


def test_ingest_keeps_the_mob_and_the_corpses(con, tmp_path):  # noqa: F811
    f = tmp_path / "Goldfang.lua"
    f.write_text('GoldfangDB = { ["loot"] = { { ["t"] = %d, ["c"] = "Tarn Ember - R", ["k"] = "mob", ["coin"] = 40, '
                 '["items"] = { [7069] = 1 }, ["n"] = { [11578] = 2 } } } }' % T0, encoding="utf-8")
    ingest.ingest_ledgerwright(con, f)
    rows = sorted(con.execute("SELECT item_id, qty, npc FROM addon_loot").fetchall())
    assert rows == [(-1, 2, 11578), (0, 40, 11578), (7069, 1, 11578)]


def _farm(con, npc, kills, gap, coin, items, start=T0):
    sql = "INSERT INTO addon_loot (character, t, kind, item_id, qty, zone, npc) VALUES ('Tarn Ember', ?, 'mob', ?, ?, 'Desolace', ?)"
    for i in range(kills):
        t = start + i * gap
        con.execute(sql, (t, -1, 1, npc))
        con.execute(sql, (t, 0, coin, npc))
        for iid, every in items:
            if i % every == 0:
                con.execute(sql, (t, iid, 1, npc))


def test_measured_farm_is_gold_per_kill_times_your_pace(con):  # noqa: F811
    # 40 Shredders, one a minute: 40c coin each, an Elemental Air (20s) every 2nd kill -> ~10s 40c a kill, 60 kills/h
    _farm(con, 11578, 40, 60, 40, [(7069, 2)])
    _farm(con, 9999, 5, 60, 10, [], start=T0 + 86400)                               # too few corpses to say anything
    r = MF.measured(con, "Tarn Ember", {7069: 2000}, {7069: "Elemental Air"})
    assert len(r) == 1
    x = r[0]
    assert x["corpses"] == 40 and x["perKill"] == 1040 and round(x["kph"]) == 60 and x["gph"] == 1040 * 60
    assert x["drops"][0] == {"item": 7069, "name": "Elemental Air", "per100": 50.0, "value": 2000}


def _cbor_text(s):
    b = s.encode()
    return bytes([0x40 | len(b)]) + b


def _toc(path):
    """A tiny QuestieDB_Forever.toc: Elemental Air (7069) drops from 11578; 11578 = Whirlwind Shredder, 32-34, zone 405."""
    drops = bytes([0x81, 0x19]) + struct.pack(">H", 11578)
    npc = bytes([0xA5, 0x01]) + _cbor_text("Whirlwind Shredder") + bytes([0x04, 0x18, 32, 0x05, 0x18, 34, 0x06, 0x00, 0x09, 0x19]) + struct.pack(">H", 405)
    lines = ["## Interface: 16001", "## X-Item-7069-2: " + base64.b64encode(drops).decode(),
             "## X-Npc-11578-S: " + base64.b64encode(npc).decode()]
    (path / "QuestieDB").mkdir(parents=True)
    (path / "QuestieDB" / "QuestieDB_Forever.toc").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (path / "Questie" / "Localization" / "lookups").mkdir(parents=True)
    (path / "Questie" / "Localization" / "lookups" / "lookupZones.lua").write_text('[405]="Desolace",', encoding="utf-8")


def test_questie_says_who_drops_what_on_forever(tmp_path):
    _toc(tmp_path)
    Q._meta.cache_clear(); Q._zones.cache_clear()
    assert Q.drops(str(tmp_path), 7069) == [11578]
    assert Q.npc(str(tmp_path), 11578) == {"name": "Whirlwind Shredder", "min": 32, "max": 34, "rank": 0, "zone": "Desolace"}
    assert Q.drops(str(tmp_path), 1) == [] and Q.npc(str(tmp_path), 1) is None


ROUTE = """plan = { mobFarms = { ["Tarn Ember"] = { minCorpses = 15, questie = true,
    measured = { { npc = 11578, name = "Whirlwind Shredder", zone = "Desolace", min = 32, max = 34, corpses = 40, perKill = 1040,
      coin = 40, kph = 60, gph = 62400, drops = { { item = 7069, per100 = 50, value = 2000 } } } },
    try = { { npc = 11577, name = "Whirlwind Stormwalker", zone = "Desolace", min = 35, max = 37, perKill = 1329, gph = 39870,
      source = "Classic estimate", drops = { { item = 7069, per100 = 83.7, value = 1557 } },
      market = { item = 7069, listed = 300, trend = -0.18, hours = 72, oversupplied = false, saturated = true } },
      { npc = 900001, name = "Riverglades Drake", zone = "Riverglades", min = 30, max = 31, source = "Forever mob: rate unknown",
      drops = { { item = 7068, value = 1947 } } } },
    zones = { { zone = "Ashenvale", hours = 4.0, gph = 10067, xph = 11804, kph = 22, crowd = 0.4, busy = true, density = 3.5, pace = 18 },
              { zone = "Stonetalon Mountains", hours = 0.5, gph = 26042, xph = 43064 } },
    pace = 30, paceSource = "estimate" } },
  advice = { ["Tarn Ember"] = { goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 200000, pct = 0.18, level = 29,
    goalLevel = 40, rates = { { label = "Quest", gph = 10582, source = "measured over 6.1 h" } } }, options = {} } },"""


def test_route_lists_your_farms_and_ones_to_try_and_today_says_when_one_pays():
    L, ns = load_addon(DATA.replace("plan = {", ROUTE, 1), setup=SETUP)
    ns.data.names[7069], ns.data.names[7068] = "Elemental Air", "Elemental Fire"
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('route')")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    heads = [r.get("header") for r in rows if r.get("header")]
    assert "Mob farms" in heads and "Worth trying" in heads
    farm = next(r for r in rows if (r.get("title") or "").startswith("Whirlwind Shredder"))
    assert farm["title"] == "Whirlwind Shredder (32-34)" and farm["pill"] == "measured" and "60 kills/h" in farm["sub"]
    t = next(r for r in rows if (r.get("title") or "").startswith("Whirlwind Stormwalker"))
    # its drop is down 18% this week: everyone farms it (sharding can't hide that)
    assert t["pill"] == "saturated" and t["sub"].startswith("Desolace · 13s 29c a kill · Elemental Air 83.7%")
    assert "Elemental Air down 18%" in t["sub"] and t.get("onClick") is None          # no /who any more
    u = next(r for r in rows if (r.get("title") or "").startswith("Riverglades Drake"))
    assert u["pill"] == "rate unknown" and "drops Elemental Fire ~19s 47c" in u["sub"]
    z = next(r for r in rows if r.get("title") == "Ashenvale")
    assert z["pill"] == "contested" and "40% tagged by others · ~3.5 mobs in view · your pace 18 kills/h (usually 30)" in z["sub"]
    assert next(r for r in rows if r.get("title") == "Stonetalon Mountains").get("pill") is None   # crowding not measured
    # 6g 24s/h against questing's 1g 06s/h: a Today step
    text = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Farm Whirlwind Shredder in Desolace" in text


def test_no_texture_path_loses_its_backslashes():
    # Lua 5.1 drops an unknown escape: "Interface\\Icons\\X" written with single backslashes is "InterfaceIconsX" (no icon)
    bad = []
    for f in glob.glob("addon/Goldfang*/*.lua"):
        for i, line in enumerate(open(f, encoding="utf-8"), 1):
            if re.search(r'"Interface\\[A-Za-z]', line) and "\\\\" not in line:
                bad.append(f"{f}:{i}")
    assert bad == []


def test_classic_rates_are_a_starting_guess_your_kills_take_over(con):  # noqa: F811
    from wowgold import classicdb as C
    con.executescript(C.SCHEMA)
    con.execute("INSERT INTO classic_drops VALUES (11578, 7069, 0.8)")   # Classic: Elemental Air on 80% of kills
    # 20 of your kills, the air on only 5 of them (25%); Forever's mobs give 65% of Classic's drops, so 52% is the guess:
    # blended (5 + 0.52 x 20) / (20 + 20) = 38.5%
    _farm(con, 11578, 20, 60, 0, [(7069, 4)])
    x = MF.measured(con, "Tarn Ember", {7069: 2000}, {}, True)[0]
    assert x["drops"][0]["per100"] == 38.5 and x["source"] == "your kills + Classic"
    assert x["perKill"] == int(0.385 * 2000)


DUMP = """CREATE TABLE `creature_template` (
  `Entry` mediumint,
  `Name` char(100),
  `MinLevel` tinyint,
  `MaxLevel` tinyint,
  `Rank` tinyint,
  `MinLootGold` mediumint,
  `MaxLootGold` mediumint,
  `LootId` mediumint,
  `CreatureType` tinyint
) ENGINE=MyISAM;
INSERT INTO `creature_template` VALUES (11578,'Whirlwind Shredder',32,34,0,10,30,11578,4);
CREATE TABLE `creature_loot_template` (
  `entry` mediumint,
  `item` mediumint,
  `ChanceOrQuestChance` float,
  `groupid` tinyint,
  `mincountOrRef` mediumint,
  `maxcount` tinyint,
  `condition_id` mediumint,
  `comments` varchar(300)
) ENGINE=MyISAM;
INSERT INTO `creature_loot_template` VALUES (11578,7069,50,0,1,1,0,''),(11578,1,30,1,1,1,0,'it''s, (odd)'),(11578,2,0,1,1,3,0,''),(11578,0,50,0,-900,2,0,''),(11578,5,-100,0,1,1,0,'quest');
CREATE TABLE `reference_loot_template` (
  `entry` mediumint,
  `item` mediumint,
  `ChanceOrQuestChance` float,
  `groupid` tinyint,
  `mincountOrRef` mediumint,
  `maxcount` tinyint,
  `condition_id` mediumint,
  `comments` varchar(300)
) ENGINE=MyISAM;
INSERT INTO `reference_loot_template` VALUES (900,3,10,0,1,1,0,'');
"""


def test_classic_import_works_out_drops_per_kill(con, tmp_path, monkeypatch):  # noqa: F811
    import gzip
    from wowgold import classicdb as C
    (tmp_path / "cmangos").mkdir()
    with gzip.open(tmp_path / "cmangos" / "ClassicDB_1_12_1_test.sql.gz", "wt", encoding="utf-8") as f:
        f.write(DUMP)
    monkeypatch.setattr(C, "DUMP_DIR", tmp_path / "cmangos")
    assert C.ensure(con)
    r = dict(con.execute("SELECT item, per_kill FROM classic_drops WHERE npc=11578"))   # (as Classic has them)
    # 50% item; a group: 30% explicit, the other 70% to its zero-chance item (x2 average count); a reference rolled 2x at 50% x 10%
    assert r[7069] == 0.5 and r[1] == 0.3 and abs(r[2] - 1.4) < 1e-9 and abs(r[3] - 0.1) < 1e-9 and 5 not in r
    assert C.coin(con, 11578) == 20.0
    assert C.ensure(con)                                            # imported already: nothing to do


def test_zones_pay_and_crowding(con):  # noqa: F811
    rows = [("Desolace", 60, 100, 50, 10, 1)] * 30 + [("Ashenvale", 60, 50, 20, 10, 5)] * 30
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, mobs_seen, mobs_tapped) "
                    "VALUES ('Tarn Ember', ?, ?, ?, ?, ?, ?, ?)",
                    [(T0 + 60 * i, f, x, m, z, s, tp) for i, (z, f, x, m, s, tp) in enumerate(rows)])
    z = {x["zone"]: x for x in MF.zones(con, "Tarn Ember", {}, now=T0 + 7200)}
    assert z["Desolace"]["gph"] == 3000 and z["Desolace"]["crowd"] == 0.1 and not z["Desolace"]["busy"]
    assert z["Ashenvale"]["crowd"] == 0.5 and z["Ashenvale"]["busy"]


def test_the_addon_samples_crowding_from_nameplates():
    L, ns = load_addon(None, setup=LOOT + """
MOCK.plates = {}
C_NamePlate = { GetNamePlates = function() local t = {} for i, u in ipairs(MOCK.plates) do t[i] = { namePlateUnitToken = u } end return t end }
UnitCanAttack = function() return true end
UnitIsPlayer = function(u) return u == "player2" end
UnitIsDead = function() return false end
UnitIsTapDenied = function(u) return u == "nameplate2" end
""")
    L.execute("""MOCK.money = 1000; MOCK.gametime = 0; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.plates = { 'nameplate1', 'nameplate2', 'player2' }""")
    ns.SampleCrowd()
    ns.SampleCrowd()
    L.execute("local tick = MOCK.tickers[#MOCK.tickers]; MOCK.gametime = 60; tick()")
    m = ns.MinuteRow(list(L.globals().GoldfangDB.minutes.values())[-1])
    assert m.s == 4 and m.tp == 2                                  # two samples: 2 mobs, 1 tagged by someone else each time



def test_the_today_card_says_how_busy_your_copy_of_the_zone_is_right_now():
    L, ns = load_addon(DATA.replace("plan = {", ROUTE, 1), setup=SETUP + """
MOCK.plates = {}
C_NamePlate = { GetNamePlates = function() local t = {} for i, u in ipairs(MOCK.plates) do t[i] = { namePlateUnitToken = u } end return t end }
UnitCanAttack = function() return true end
UnitIsPlayer = function() return false end
UnitIsDead = function() return false end
UnitIsTapDenied = function(u) return MOCK.tapped[u] end
MOCK.tapped = {}
""")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('')")
    card = lambda: strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()"))
    assert "Here now" not in card()                                   # too few samples yet
    L.execute("MOCK.plates = { 'n1', 'n2', 'n3', 'n4' }; MOCK.tapped = { n1 = true, n2 = true }")
    for _ in range(3):
        ns.SampleCrowd()
    assert "Here now: 2 of 4 mobs in view tagged by others (busy: others are farming here)" in card()
    L.execute("MOCK.tapped = {}")
    for _ in range(6):
        ns.SampleCrowd()
    assert "Here now: 0 of 4 mobs in view tagged by others (quiet)" in card()
    # three other players' nameplates in view (Forever has no combat log for addons): busy, with the mobs untagged.
    # You and your party member don't count.
    L.execute("""MOCK.plates = { 'n1', 'n2', 'n3', 'n4', 'p1', 'p2', 'p3', 'me', 'pal' }
      local players = { p1 = true, p2 = true, p3 = true, me = true, pal = true }
      UnitIsPlayer = function(u) return players[u] or false end
      UnitCanAttack = function(_, u) return not players[u] end
      UnitIsUnit = function(a, b) return a == b or (a == 'me' and b == 'player') end
      UnitInParty = function(u) return u == 'pal' end""")
    ns.SampleCrowd()
    assert ns.OthersNearby() == 3
    assert "Here now: 3 other players in view · 0 of 4 mobs in view tagged by others (busy: others are farming here)" in card()
    # the combat log isn't registered (a restricted client would throw)
    src = (Path(__file__).resolve().parents[1] / "addon/Goldfang/Activity.lua").read_text(encoding="utf-8")
    assert not re.search(r'RegisterEvent\(\s*"COMBAT_LOG_EVENT_UNFILTERED"', src)


def test_zone_density_and_your_pace_there(con):  # noqa: F811
    # 30 minutes in Desolace, 3 samples a minute seeing 2 mobs each; 20 kills a minute apart there
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money, zone, mobs_seen, mobs_tapped, mobs_samples) "
                    "VALUES ('Tarn Ember', ?, 60, 10, 10, 'Desolace', 6, 0, 3)", [(T0 + 60 * i,) for i in range(30)])
    sql = "INSERT INTO addon_loot (character, t, kind, item_id, qty, zone, npc) VALUES ('Tarn Ember', ?, 'mob', -1, 1, 'Desolace', 1)"
    con.executemany(sql, [(T0 + 60 * i,) for i in range(20)])
    z = MF.zones(con, "Tarn Ember", {}, now=T0 + 7200)[0]
    assert z["density"] == 2.0 and z["pace"] == 60.0


def test_a_farms_main_drop_falling_is_saturated():
    import pandas as pd
    prices = pd.DataFrame([{"item_id": 7069, "listed_qty": 300, "oversupplied": False}]).set_index("item_id")
    assert MF.market(prices, {7069: (-0.18, 72)}, 7069)["saturated"]
    assert not MF.market(prices, {7069: (-0.05, 72)}, 7069)["saturated"]
    assert MF.market(prices, {}, 1) is None


def test_crowd_follows_nameplate_events_and_counts_mobs_whose_tagging_is_hidden():
    # 2026-11-14: a camp of Galak centaurs read "no hostile mobs in view" (Platynator / EllesmereUI nameplates)
    L, ns = load_addon(None, setup=LOOT + """
C_NamePlate = { GetNamePlates = function() return {} end }     -- the frame list finds nothing
UnitCanAttack = function() return true end
UnitIsPlayer = function() return false end
UnitIsDead = function() return false end
MOCK.hidden = {}
issecretvalue = function(v) return type(v) == "table" and v.secret end
UnitIsTapDenied = function(u) if MOCK.hidden[u] then return { secret = true } end return u == "nameplate2" end
""")
    L.execute("""MOCK.money = 1000; MOCK.gametime = 0; MOCK.chat = {}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.fire('NAME_PLATE_UNIT_ADDED', 'nameplate1'); MOCK.fire('NAME_PLATE_UNIT_ADDED', 'nameplate2')
      MOCK.fire('NAME_PLATE_UNIT_ADDED', 'nameplate3'); MOCK.hidden.nameplate3 = true
      MOCK.fire('NAME_PLATE_UNIT_ADDED', 'nameplate4'); MOCK.fire('NAME_PLATE_UNIT_REMOVED', 'nameplate4')""")
    ns.SampleCrowd()
    L.execute("local tick = MOCK.tickers[#MOCK.tickers]; MOCK.gametime = 60; tick()")
    m = ns.MinuteRow(list(L.globals().GoldfangDB.minutes.values())[-1])
    assert m.s == 3 and m.tp == 1                                  # 3 mobs (one with tagging hidden), 1 tagged by someone else
    L.execute("SlashCmdList.GOLDFANG('crowd')")
    said = " ".join(strip(x) for x in L.globals().MOCK.chat.values())
    assert "3 nameplates (3 from events, 0 from the frame list), 3 hostile mobs, 1 tagged by others, 1 with tagging hidden" in said



from wowgold.luapack import packed_records   # noqa: E402  (Data.lua packs ev as records: 2026-11-22)

GRIND = """plan = { mobFarms = { ["Tarn Ember"] = { minCorpses = 15, pace = 30, paceSource = "estimate", measured = {},
    ev = """ + packed_records({4093: {"k": 200, "n": "Galak Wrangler"}}) + """,
    try = { { npc = 11578, name = "Whirlwind Shredder", zone = "Desolace", min = 32, max = 34, perKill = 1350, gph = 40500,
      source = "Classic estimate", drops = { { item = 7069, per100 = 84.8, value = 1557 } } } } } },
  advice = { ["Tarn Ember"] = { goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 200000, pct = 0.18, level = 29,
    goalLevel = 40, rates = { { label = "Quest in Iron zones", gph = 10600, source = "measured over 6.1 h" } } }, options = {} } },"""


def test_today_says_whether_your_grind_pays_and_where_a_better_one_is():
    # 2026-11-14: "I dont see any of the mob data ... places worth grinding, or ... if I should keep grinding where I am"
    L, ns = load_addon(DATA.replace("plan = {", GRIND, 1), setup=SETUP + "\nUnitLevel = function() return 29 end\n")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # the best farm near your level, ~4g/h against questing's ~1g 06s/h: a Today step
    text = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Worth grinding: Whirlwind Shredder (Desolace, level 32-34: ~4g 05s/h" in text
    # 12 Galak Wranglers a minute apart, 2s each in coin: your grind, against questing and that farm
    L.execute("""local s = GoldfangDB.sessions[#GoldfangDB.sessions]
      s.start = time() - 3600
      for i = 1, 12 do
        table.insert(GoldfangDB.loot, { t = time() - 720 + 60 * i, c = s.char, k = 'mob', items = {}, coin = 200, n = { [4093] = 1 } })
      end
      SlashCmdList.GOLDFANG('today')""")
    line = strip(ns.GrindLine("Tarn Ember"))
    assert line.startswith("Grinding Galak Wrangler: 2s 00c a kill, ~60/h = ~1g 20s/h (12 kills).")
    assert "move: Whirlwind Shredder in Desolace pays ~4g 05s/h" in line
    assert "Grinding Galak Wrangler" in strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()"))
    # a mob the prices know nothing of is named by the quest data, else "these mobs": never its number (2026-12-24, the
    # play review: "Grinding NPC 5629")
    L.execute("for _ = 1, 5 do table.insert(GoldfangDB.loot, { t = time(), c = GoldfangDB.sessions[#GoldfangDB.sessions].char, k = 'mob', items = {}, coin = 200, n = { [987654] = 1 } }) end")
    ns.NpcTargetName = L.eval("function(id) return id == 987654 and 'Theramore Commando' or nil end")
    assert strip(ns.GrindLine("Tarn Ember")).startswith("Grinding Theramore Commando: ")
    ns.NpcTargetName = L.eval("function() return nil end")
    assert strip(ns.GrindLine("Tarn Ember")).startswith("Grinding these mobs: ")
    # one kill of a named mob isn't a grind (2026-12-24, the owner's screen: "Broodmother Valraxx: ~89/h est. (1 kill):
    # keep going, it beats questing")
    L.execute("table.insert(GoldfangDB.loot, { t = time(), c = GoldfangDB.sessions[#GoldfangDB.sessions].char, k = 'mob', items = {}, coin = 200, n = { [987655] = 1 } })")
    assert ns.GrindLine("Tarn Ember") is None
    # nothing killed in the last 5 minutes: no verdict
    L.execute("for _, l in ipairs(GoldfangDB.loot) do l.t = l.t - 3600 end")
    assert ns.GrindLine("Tarn Ember") is None


def test_loot_review_fixes_slot_sources_races_skinning_and_loot_ready():
    # 2026-11-14 review: most mob kills were logged "other" (only slot 1 was read; with auto-loot the coin slot often
    # names no source); a quick second window lost its items to the first one's timer; skinning a corpse you never
    # looted counted as a kill; LOOT_READY + LOOT_OPENED for one window must make one record
    L, ns = load_addon(None, setup=LOOT + """
      MOCK.timers = {}
      C_Timer.After = function(_, fn) table.insert(MOCK.timers, fn) end
      C_Spell = { GetSpellName = function(id) return ({ [8613] = 'Skinning', [8617] = 'Skinning', [78] = 'Heroic Strike' })[id] end }
    """)
    L.execute("""MOCK.money = 1000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.gametime = 100
      -- slot 1 (coin) names nothing, slot 2 the mob
      MOCK.source = nil; MOCK.slots = { {}, { 'Creature-0-1-2-3-4093-B1', 1 } }
      MOCK.fire('LOOT_READY'); MOCK.fire('LOOT_OPENED'); MOCK.money = 1200; MOCK.counts[2592] = 1; MOCK.fire('LOOT_CLOSED')
      -- the next corpse opens before the first window's 0.5 s timer has run
      MOCK.slots = { { 'Creature-0-1-2-3-4093-B2', 1 } }
      MOCK.fire('LOOT_OPENED')
      MOCK.timers[1]()                       -- window 1's timer: finishes window 1 only
      MOCK.counts[2592] = 3; MOCK.fire('LOOT_CLOSED'); MOCK.timers[2]()
      -- a Skinning cast, then a corpse never looted before: leather, not a kill
      MOCK.gametime = 200
      MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', 'cast-1', 8617)
      MOCK.slots = { { 'Creature-0-1-2-3-4093-B9', 1 } }
      MOCK.fire('LOOT_OPENED'); MOCK.counts[4234] = 2; MOCK.fire('LOOT_CLOSED'); MOCK.timers[3]()
      -- a Heroic Strike doesn't make the next corpse a skinning
      MOCK.gametime = 300
      MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', 'cast-2', 78)
      MOCK.slots = { { 'Creature-0-1-2-3-4093-B10', 1 } }
      MOCK.fire('LOOT_OPENED'); MOCK.fire('LOOT_CLOSED'); MOCK.timers[4]()""")
    loot = [(x.k, dict(x.n) if x.n else None, dict(x["items"]), x.coin) for x in map(ns.LootRow, L.globals().GoldfangDB.loot.values())]
    assert loot == [("mob", {4093: 1}, {2592: 1}, 200), ("mob", {4093: 1}, {2592: 2}, 0), ("skin", None, {4234: 2}, 0),
                    ("mob", {4093: 1}, {}, 0)]


def test_activity_still_loads_when_the_client_lacks_an_event():
    # a restricted client throws on RegisterEvent of an event it doesn't have: the rest of the file must still load
    L, ns = load_addon(None, setup=LOOT + """
      local cf = CreateFrame
      CreateFrame = function(...)
        local f = cf(...)
        local reg = f.RegisterEvent
        rawset(f, "RegisterEvent", function(self, e)
          if e == 'LOOT_READY' or e == 'UNIT_SPELLCAST_SUCCEEDED' then error('Attempt to register unknown event "' .. e .. '"') end
          return reg(self, e)
        end)
        return f
      end
    """)
    assert ns.SessionGrind is not None and ns.LiveCrowd is not None and ns.FlushActivity is not None


def test_estimates_dont_count_items_vendors_sell(monkeypatch):
    # cmangos: Dalaran Miners drop Coal and Strong Flux 100%; a vendor sells both, so a farm can't sell them
    from wowgold import analytics as A
    monkeypatch.setattr(A, "vendor_prices", lambda addons: ({3857: 500, 3466: 2000}, {}))
    est = MF.estimate_values({3857: 393.0, 3466: 500.0, 2589: 21.8}, "x")
    assert est == {3857: 0.0, 3466: 0.0, 2589: 21.8}


def test_a_quest_worth_handing_in_comes_first_and_no_verdict_without_a_comparison():
    # 2026-11-22, the owner (a level 2 warlock, Vile Familiars done, told "keep going: it beats questing" with no questing
    # rate for a new character): a finished class quest, or one that opens a follow-up, is handed in first; with nothing
    # to compare, the rate alone; under level 10 no verdict but that one
    def boot(level, plan):
        L, ns = load_addon(DATA.replace("plan = {", plan, 1), setup=SETUP + f"\nUnitLevel = function() return {level} end\n")
        L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
          local s = GoldfangDB.sessions[#GoldfangDB.sessions]
          s.start = time() - 3600
          for i = 1, 12 do
            table.insert(GoldfangDB.loot, { t = time() - 720 + 60 * i, c = s.char, k = 'mob', items = {}, coin = 200, n = { [4093] = 1 } })
          end
          MOCK.entries = {}""")
        L.globals().GoldfangNS = ns
        L.execute("GoldfangNS.QuestLogEntries = function() return MOCK.entries end")
        return L, ns
    no_rates = GRIND.replace('rates = { { label = "Quest in Iron zones", gph = 10600, source = "measured over 6.1 h" } }', "rates = {}") \
                    .replace("try = {", "try_ = {")
    L, ns = boot(29, no_rates)
    line = strip(ns.GrindLine("Tarn Ember"))
    assert line == "Grinding Galak Wrangler: 2s 00c a kill, ~60/h = ~1g 20s/h (12 kills)."     # nothing to compare: no claim
    L, ns = boot(29, GRIND)
    L.globals().ns_quest = L.eval("function(id) return id == 7 and { id = 7, name = 'Vile Familiars', cls = 256 } "
                                  "or id == 8 and { id = 8, name = 'Wayward Weapons', nxt = 9 } or id == 9 and { id = 9, name = 'The Next One' } end")
    L.execute("GoldfangNS.Quest = ns_quest; MOCK.entries = { { id = 8, complete = true } }")
    assert strip(ns.GrindLine("Tarn Ember")).endswith("hand in Wayward Weapons first: it opens The Next One")
    L.execute("MOCK.entries = { { id = 8, complete = true }, { id = 7, complete = true } }")
    assert strip(ns.GrindLine("Tarn Ember")).endswith("hand in Vile Familiars first: your class quest")
    L.execute("MOCK.entries = { { id = 7, complete = false } }")
    assert "move: Whirlwind Shredder" in strip(ns.GrindLine("Tarn Ember"))                   # unfinished: as before
    L, ns = boot(5, GRIND)
    assert strip(ns.GrindLine("Tarn Ember")).endswith("(12 kills).")                         # under 10: no verdict


def test_the_grind_reads_only_new_loot_and_says_what_a_fresh_read_does():
    # (2026-12-09, the owner's saved state: each Next box redraw decoded the whole session's loot, ~20% of it)
    L, ns = load_addon(DATA.replace("plan = {", GRIND, 1), setup=SETUP + "\nUnitLevel = function() return 29 end\n")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""local s = GoldfangDB.sessions[#GoldfangDB.sessions]
      s.start = time() - 3600
      table.insert(GoldfangDB.loot, { t = time() - 4000, c = s.char, k = 'mob', items = {}, coin = 900, n = { [4093] = 1 } })
      for i = 1, 8 do
        table.insert(GoldfangDB.loot, { t = time() - 600 + 60 * i, c = s.char, k = 'mob', items = {}, coin = 200, n = { [4093] = 1 } })
      end""")
    first = strip(ns.GrindLine("Tarn Ember") or "")
    rows = L.eval("""function(ns) local real, n = ns.LootRow, 0
      ns.LootRow = function(r) n = n + 1; return real(r) end
      ns.GrindLine('Tarn Ember'); ns.GrindLine('Tarn Ember')
      local s = GoldfangDB.sessions[#GoldfangDB.sessions]
      for i = 1, 5 do   -- (a new mob: the newest kills, read alone)
        table.insert(GoldfangDB.loot, ns.LootString({ t = time() - 100 + 10 * i, c = s.char, k = 'mob', items = {}, coin = 350, n = { [3426] = 1 } }))
      end
      local before = n
      local line = ns.GrindLine('Tarn Ember')
      ns.LootRow = real
      return before, n - before, line end""")(ns)
    before, read, line = rows
    assert first and before == 0 and read == 5                  # kept, then only the 5 new rows read
    ns.SessionGrindReset()
    assert strip(line) == strip(ns.GrindLine("Tarn Ember"))     # the same as reading them all again
    assert strip(line).startswith("Grinding")


def test_a_drop_is_never_worth_less_than_a_vendor_pays(con, monkeypatch):  # noqa: F811
    import pandas as pd
    from wowgold import analytics as A
    p = pd.DataFrame([{"item_id": 901, "price": 1000.0, "thin_market": False, "DBRegionSaleAvg": 100.0}])
    monkeypatch.setattr(A, "current_prices", lambda c: p)
    con.execute("INSERT INTO items(item_id, name, sell_price, status) VALUES (901, 'x', 500, 200)")
    # listed at 10s, sells for 1s, a vendor pays 5s: 5s, not 95c
    assert MF._values(con, None)[0][901] == 500
