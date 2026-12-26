"""Questing by gold (wowgold.questroute): guide sections ranked by the gold they pay per level gained (2026-11-14)."""
import json

import pytest

from wowgold import classicdb as C
from wowgold import questroute as QR
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import DATA, SETUP, strip

try:   # the guide fixtures live with the guide readers, on the owner's PC only (tests/test_guidehooks.py)
    from tests.test_guidehooks import RXP, ZYGOR
    HOOKS = True
except ImportError:
    RXP = ZYGOR = ""
    HOOKS = False


def _setup(con, tmp_path):
    con.executescript(C.SCHEMA)
    # quests 101-103 in Hillsbrad (zone 267), 104-106 in Arathi (45); 107 a Hillsbrad quest neither guide uses
    q = [(101, "A", 30, 25, 178, 267, 5000, 3000, "[[900, 1]]", "[]", "[[1, 10]]", "[]"),
         (102, "B", 31, 25, 0, 267, 2000, 3000, "[]", "[]", "[]", "[[800, 5]]"),
         (103, "C", 31, 25, 0, 267, 0, 3000, "[]", "[]", "[]", "[]"),
         (104, "D", 32, 28, 0, 45, 100, 3000, "[]", "[]", "[]", "[]"),
         (105, "E", 32, 28, 0, 45, 100, 3000, "[]", "[]", "[]", "[]"),
         (106, "F", 33, 28, 0, 45, 100, 3000, "[]", "[]", "[]", "[]"),
         (107, "G", 30, 25, 0, 267, 9000, 3000, "[]", "[]", "[]", "[]"),
         (108, "H", 30, 25, 0, 267, 9000, 3000, "[]", "[]", "[]", "[]"),
         (109, "I", 30, 25, 0, 267, 9000, 3000, "[]", "[]", "[]", "[]"),
         (110, "Alliance only", 30, 25, 77, 267, 99999, 3000, "[]", "[]", "[]", "[]")]
    con.executemany("INSERT INTO classic_quests (quest, title, level, min, races, zone, money, xp, choice, fixed, kills, items) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", q)
    con.execute("INSERT INTO classic_npc VALUES (1, 'Mob', 30, 30, 0, 50, 7)")      # 50c coin, level 30
    con.execute("INSERT INTO classic_npc VALUES (2, 'Dropper', 30, 30, 0, 0, 7)")
    con.execute("INSERT INTO classic_drops VALUES (1, 700, 0.5)")                    # half the kills: item 700
    con.execute("INSERT INTO classic_quest_drops VALUES (800, 2, 50)")               # quest item 800: 50% from mob 2
    con.execute("INSERT INTO classic_items VALUES (900, 300, 2, 4, 1)")              # reward 900: binds, vendor 3s
    con.execute("INSERT INTO classic_meta VALUES ('dump', 'none')")
    # addons: Zygor's guide and Questie's zone names
    a = tmp_path / "AddOns"
    z = a / "ZygorGuidesViewerForever/Guides-Forever/Leveling"
    z.mkdir(parents=True)
    (z / "ZygorLevelingHordeCLASSIC.lua").write_text(ZYGOR, encoding="utf-8")
    (a / "QuestieDB").mkdir()
    (a / "QuestieDB" / "QuestieDB_Forever.toc").write_text("## X-Item-1-2: gA==\n", encoding="utf-8")
    (a / "Questie/Localization/lookups").mkdir(parents=True)
    (a / "Questie/Localization/lookups/lookupZones.lua").write_text('[267]="Hillsbrad Foothills",[45]="Arathi Highlands",',
                                                                    encoding="utf-8")
    wtf = tmp_path / "WTF/Account/1/R/Tarn-Ember/SavedVariables"
    wtf.mkdir(parents=True)
    (wtf / "RXPGuides.lua").write_text(RXP, encoding="utf-8")
    from wowgold import questie as Q
    Q._meta.cache_clear(); Q._zones.cache_clear()
    return str(a), tmp_path / "WTF/Account/1"


def test_a_quest_is_its_gold_rewards_and_the_mobs_it_makes_you_kill(con, tmp_path):  # noqa: F811
    a, wtf = _setup(con, tmp_path)
    v = QR.Valuer(con, a, {700: 200}, {900: 300}, {900}, {})
    q = v.quest(101)
    # 50s + the bound reward at its vendor price (3s) + 10 kills x (50c coin + half a 2s item, at the 65% of Classic's drops
    # Forever's mobs give: 65c) = 50s + 3s + 11s 50c
    assert q["money"] == 5000 and q["reward"] == 300 and q["killGold"] == pytest.approx(10 * (50 + 65))
    assert q["gold"] == pytest.approx(5000 + 300 + 1150)
    assert q["xp"] == 3000 + 10 * (45 + 5 * 30)
    # 5 quest items at a 50% drop: 10 kills of the dropper
    assert v.quest(102)["kills"] == 10
    # your own turn-in replaces Classic's gold
    assert QR.Valuer(con, a, {}, {}, set(), {103: {"money": 777, "xp": 2500}}).quest(103)["money"] == 777


def test_sections_rank_by_gold_per_level_and_horde_only(con, tmp_path):  # noqa: F811
    a, wtf = _setup(con, tmp_path)
    r = QR.sections(con, a, wtf, tmp_path / "work", 30, {700: 200}, 20000, "Tarn Ember")
    by = {(s["source"], s["name"]): s for s in r["sections"]}
    if HOOKS:   # the installed guides' sections, on the owner's PC
        assert ("Zygor", "Hillsbrad Foothills") in by and ("Zygor", "Arathi Highlands") in by
        assert ("RestedXP", "Hillsbrad/Arathi") in by
    # Goldfang's own leg (2026-11-15): every Horde quest in the zone and band, not only what the guides skip
    leg = by[("Goldfang", "Hillsbrad Foothills")]
    assert leg["quests"] >= 3 and not any(s["source"] == "Zone" for s in r["sections"])
    assert r["route"] and r["route"][0]["startLevel"] == 30
    per = [s["perLevel"] for s in r["sections"]]
    assert per == sorted(per, reverse=True)
    s = by[("Zygor", "Arathi Highlands")] if HOOKS else leg
    assert s["gph"] == int(s["gold"] / (s["xp"] / 20000))
    gpx, cover = QR.usual_rate(r, 30, 33)
    assert gpx > 0 and cover == 1.0


ROUTE = """plan = { questRoute = { ["Tarn Ember"] = { xph = 16000, sections = {
    { source = "Zygor", name = "Thousand Needles", lo = 28, hi = 30, quests = 27, gold = 82000, xp = 400000, perLevel = 40800,
      questGold = 16000, rewardGold = 26000, killGold = 8000, kills = 38, own = 3, gph = 14700 },
    { source = "RestedXP", name = "Thousand Needles", lo = 28, hi = 30, quests = 22, gold = 95000, xp = 380000, perLevel = 57500,
      questGold = 22000, rewardGold = 20000, killGold = 42000, kills = 105, own = 0, gph = 20700 },
    { source = "Zone", name = "Hillsbrad Foothills (quests the guides skip)", lo = 30, hi = 30, quests = 5, gold = 20000, xp = 50000,
      perLevel = 50300, kills = 40, gph = 17000 } } } },
  advice = { ["Tarn Ember"] = { goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 200000, pct = 0.18, level = 29,
    goalLevel = 40, route = { hours = 40, segments = { { mode = "questing", label = "Quest in Iron zones", hours = 31, gold = 524646,
    xp = 566584 } } } }, options = {} } },"""


def test_route_tab_and_today_name_the_best_section():
    L, ns = load_addon(DATA.replace("plan = {", ROUTE, 1), setup=SETUP + "\nUnitLevel = function() return 29 end\n")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('route')")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    assert any(r.get("header") == "Questing by gold" for r in rows)
    tn = [r for r in rows if (r.get("title") or "").startswith("Thousand Needles (28-30)")]
    assert [r["pill"] for r in tn] == ["your guide", "your guide"]   # no guide addon is named in game
    assert tn[1]["sub"] == "5g 75s a level · 22 quests · 105 kills"
    nx = ns.NextQuestSection("Tarn Ember")
    assert nx["source"] == "RestedXP"                                    # the guide section, not the leftovers
    L.execute("SlashCmdList.GOLDFANG('today')")
    step = next(r for r in L.execute("return GoldfangCurrentItems()").values() if (r["title"] or "").startswith("Quest toward"))
    assert strip(step["sub"]).startswith("Best now: Thousand Needles 28-30 (your guide, 5g 75s a level)")


def test_calibration_scales_quest_and_kill_gold_by_what_you_earned(con, tmp_path):  # noqa: F811
    # 2026-11-14: "Calibrate the estimates": the model against your own gold per XP, in zones you quested in
    a, wtf = _setup(con, tmp_path)
    vals = {700: 200}
    raw = QR.sections(con, a, wtf, tmp_path / "work", 30, vals, None, "Tarn Ember", window=(-1, 2), limit=None)["sections"]
    hb = [s for s in raw if "Hillsbrad" in s["name"] and s["source"] == "Goldfang"]   # measured against our own legs
    per_xp = sum(s["questGold"] + s["killGold"] for s in hb) / sum(s["xp"] for s in hb)
    con.execute("INSERT INTO character_xp(character, observed_at, level) VALUES ('Tarn Ember', ?, 30)", (T0,))
    # 2 h in Hillsbrad: 120 minutes, 100k XP; money + mob loot = twice what the model says; a mined ore doesn't count
    for i in range(120):
        con.execute("INSERT INTO addon_minutes(character, t, field_secs, xp, money, zone) VALUES ('Tarn Ember', ?, 60, ?, ?, ?)",
                    (T0 + 60 * i, 100000 // 120, 0, "Hillsbrad Foothills"))
    target = 2 * per_xp * (100000 // 120 * 120)
    con.execute("UPDATE addon_minutes SET money=? WHERE t=?", (int(target - 2000), T0))
    con.execute("INSERT INTO addon_loot(character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'mob', 700, 10, 'Hillsbrad Foothills')", (T0,))
    con.execute("INSERT INTO addon_loot(character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'node', 700, 50, 'Hillsbrad Foothills')", (T0,))
    c = QR.calibration(con, a, "Tarn Ember", vals, wtf, tmp_path / "work", now=T0 + 7200)
    assert c["hours"] == 2.0 and abs(c["ratio"] - 2.0) < 0.02
    assert c["factor"] == round(1 + 1.0 * 2 / QR.CAL_FULL_HOURS, 2)       # 2 of 10 hours: a fifth of the way to x2
    # applied: rewards stay, quest + kill gold scale, the ranking is redone
    res = QR.sections(con, a, wtf, tmp_path / "work", 30, vals, 20000, "Tarn Ember")
    before = {(s["source"], s["name"]): dict(s) for s in res["sections"]}
    QR._apply(res, c["factor"])
    for s in res["sections"]:
        b = before[(s["source"], s["name"])]
        assert s["gold"] == int(b["rewardGold"] + (b["questGold"] + b["killGold"]) * c["factor"])
    per = [s["perLevel"] for s in res["sections"]]
    assert per == sorted(per, reverse=True)
    # no questing measured: no change
    con.execute("DELETE FROM addon_minutes")
    assert QR.calibration(con, a, "Tarn Ember", vals, wtf, tmp_path / "work", now=T0 + 7200)["factor"] == 1.0
