"""Goldfang's own quest database and Quests tab (2026-11-15)."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP, strip
from wowgold import questdb as QD

DB = {
    "quests": {
        100: {"name": "Pacify the Centaur", "lvl": 25, "req": 23, "zone": 400, "next": 101, "src": None,
              "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []}, "obj": {"n": [20]},
              "pre": None, "pre1": None, "cls": None, "money": 1800, "xp": 2000, "counts": {20: 12}},
        101: {"name": "Grimtotem Spying", "lvl": 28, "req": 25, "zone": 400, "next": None, "src": None,
              "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []}, "obj": {"i": [30]},
              "pre": [100], "pre1": None, "cls": None, "money": 2500, "xp": 2600, "counts": {30: 1}},
        102: {"name": "Mage Only", "lvl": 26, "req": 20, "zone": 400, "next": None, "src": None,
              "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []}, "obj": {},
              "pre": None, "pre1": None, "cls": 128, "money": None, "xp": None, "counts": None},
        103: {"name": "Elsewhere", "lvl": 30, "req": 25, "zone": 17, "next": None, "src": None,
              "start": {"n": [11], "o": [], "i": []}, "finish": {"n": [11], "o": [], "i": []}, "obj": {},
              "pre": None, "pre1": None, "cls": None, "money": 900, "xp": 1000, "counts": None},
    },
    "npcs": {10: {"name": "Cliffwatcher Longhorn", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(45.7, 50.7)]}},
             11: {"name": "Thork", "min": 42, "max": 42, "zone": 17, "f": "H", "spawns": {17: [(51.5, 30.9)]}},
             20: {"name": "Galak Scout", "min": 25, "max": 26, "zone": 400, "f": None, "spawns": {400: [(33.0, 39.0), (34.0, 40.0)]}},
             21: {"name": "Grimtotem Spy", "min": 28, "max": 28, "zone": 400, "f": None, "spawns": {400: [(15.0, 30.0)]}}},
    "objects": {},
    "items": {30: {"name": "Grimtotem Notes", "n": [21], "o": None}},
    "zones": {400: "Thousand Needles", 17: "The Barrens"},
}

SETUP = """
GetRealZoneText = function() return 'Thousand Needles' end
UnitLevel = function() return 26 end
UnitClass = function() return 'Warrior', 'WARRIOR', 1 end
UnitRace = function() return 'Orc', 'Orc', 2 end
MOCK.done = {}
C_QuestLog = { IsQuestFlaggedCompleted = function(id) return MOCK.done[id] or false end, GetLogIndexForQuestID = function() return nil end }
"""


def boot():
    L, ns = load_addon(DATA.replace("plan = {", "plan = {", 1), setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(DB, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def rows(L):
    """the Quests tab's rows; its quest tables (2026-12-10) read back as the rows they were: "[25] Name", the giver or
    zone (with " · Goldfang route"), the gold pill or "2000 xp", the gold"""
    L.execute("SlashCmdList.GOLDFANG('quests')")
    out = []
    for d in L.execute("return GoldfangCurrentItems()").values():
        if d.table:
            col3 = d.table.cols[3].label
            for r in d.table.rows.values():
                c = [strip(str(x)) for x in r.cells.values()]
                tip = [strip(str(x)) for x in r.tip.values()]
                pill = next((t[len("This one: "):] for t in tip if t.startswith("This one: ")), None)
                out.append({"title": f"[{c[0]}] {c[1]}", "sub": ("From " if col3 == "From" else "") + c[2]
                            + (" · Goldfang route" if c[5] else ""), "pill": pill or (c[3] + " xp" if c[3] else None),
                            "value": c[4], "onClick": r.onClick})
            continue
        out.append({k: (strip(v) if isinstance(v, str) else v) for k, v in d.items()})
    return out


def test_available_here_respects_level_class_and_prerequisites():
    L, ns = boot()
    r = rows(L)
    here = [d["title"] for d in r if d.get("title", "").startswith("[")]
    assert here[0] == "[25] Pacify the Centaur"                       # in this zone
    assert not any("Grimtotem Spying" in t for t in here)              # its prerequisite isn't done
    assert not any("Mage Only" in t for t in here)                     # another class's quest
    assert any(d.get("header") == "Other zones for your level" for d in r) and "[30] Elsewhere" in here
    pac = next(d for d in r if d.get("title") == "[25] Pacify the Centaur")
    assert pac["sub"] == "From Cliffwatcher Longhorn (Thousand Needles 45.7, 50.7)" and pac["pill"] == "2000 xp"
    L.execute("MOCK.done[100] = true; MOCK.fire('QUEST_TURNED_IN', 100)")   # the game says so: the cache is redone
    assert any("Grimtotem Spying" in d.get("title", "") for d in rows(L))


def test_a_quests_detail_says_where_everything_is():
    L, ns = boot()
    ns.questPick = 101
    t = [(d.get("title") or d.get("header"), d.get("sub")) for d in rows(L)]
    assert ("Collect 1 x Grimtotem Notes", "From Grimtotem Spy (Thousand Needles 15.0, 30.0)") in t
    assert ("Hand in to Cliffwatcher Longhorn (Thousand Needles 45.7, 50.7)", None) in t
    ns.questPick = 100
    t = [(d.get("title") or d.get("header"), d.get("sub")) for d in rows(L)]
    assert ("Kill 12 x Galak Scout", "level 25-26 · Thousand Needles 33.0, 39.0") in t
    assert any(x[0] == "[28] Grimtotem Spying" and x[1] == "Next in the chain" for x in t)


def test_search_finds_quests_npcs_and_items():
    L, ns = boot()
    ns.questSearch = "grimtotem"
    r = rows(L)
    heads = [d["header"] for d in r if d.get("header")]
    assert heads == ["Quests", "NPCs", "Items"]
    item = next(d for d in r if d.get("item") == 30)
    assert item["sub"] == "Dropped by Grimtotem Spy"


def test_tooltips_say_who_drops_an_item_and_how_often():
    db = dict(DB, drops={30: [(0.12, 21, 0), (2.5, 20, 1), (-1.0, 10, 2)]})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    lines = [(strip(l[1]), strip(l[2])) for l in ns.TooltipLines(30).values()]
    assert lines[0] == ("Drops from Grimtotem Spy (28, Thousand Needles)", "12%")
    assert lines[1] == ("  Galak Scout (25-26, Thousand Needles)", "2.5 a kill yours")
    assert lines[2] == ("  Cliffwatcher Longhorn (30, Thousand Needles)", "?")


LOG_MODERN = """
C_QuestLog.GetNumQuestLogEntries = function() return 3 end
C_QuestLog.GetInfo = function(i) return ({ { title = 'Thousand Needles', isHeader = true },
  { questID = 100, title = 'Pacify the Centaur', level = 25 }, { questID = 101, title = 'Grimtotem Spying', level = 28 } })[i] end
C_QuestLog.IsComplete = function(id) return id == 101 end
C_QuestLog.GetLogIndexForQuestID = function(id) return ({ [100] = 2, [101] = 3 })[id] end
C_QuestLog.GetQuestObjectives = function(id)
  if id == 100 then return { { text = 'Galak Scout slain: 3/12', finished = false } } end
  return { { text = 'Grimtotem Notes: 1/1', finished = true } } end
"""


def test_tracker_lists_your_quests_with_progress_gold_and_where_next():
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + LOG_MODERN)
    L.eval("loadstring")(QD.render(DB, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert strip(L.execute("return GoldfangTracker.questHead")) == "Quests  2/20 · 43s 00c to hand in"
    log = list(ns.QuestLogEntries().values())
    assert [e.id for e in log] == [100, 101]
    nxt = {e.id: ns.QuestNext(e)[0] for e in log}
    assert nxt[100] == "Galak Scout: Thousand Needles 33.0, 39.0"                     # the objective still to do
    assert nxt[101] == "Hand in: Cliffwatcher Longhorn (Thousand Needles 45.7, 50.7)"  # done: who to hand it in to


def test_tracker_reads_the_classic_quest_log_too():
    classic = """
C_QuestLog.GetInfo = nil; C_QuestLog.GetNumQuestLogEntries = nil; C_QuestLog.GetQuestObjectives = nil
GetNumQuestLogEntries = function() return 1 end
GetQuestLogTitle = function(i) return 'Pacify the Centaur', 25, nil, false, false, 1, nil, 100 end
GetNumQuestLeaderBoards = function() return 1 end
GetQuestLogLeaderBoard = function() return 'Galak Scout slain: 12/12', 'monster', true end
"""
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + classic)
    L.eval("loadstring")(QD.render(DB, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    e = list(ns.QuestLogEntries().values())[0]
    assert (e.id, e.complete, e.objectives[1].done) == (100, True, True)
    assert ns.QuestNext(e)[0].startswith("Hand in: Cliffwatcher Longhorn")


PINS = """
UIParent.GetEffectiveScale = function() return 1 end
local canvas = CreateFrame('Frame'); canvas:SetSize(1000, 700); canvas.GetEffectiveScale = function() return 1 end
WorldMapFrame = CreateFrame('Frame'); WorldMapFrame.ScrollContainer = { Child = canvas }
WorldMapFrame.GetMapID = function() return MOCK.mapID end
MOCK.mapID = 1441
Minimap = CreateFrame('Frame'); Minimap:SetSize(140, 140); Minimap.GetZoom = function() return 0 end
CreateVector2D = function(x, y) return { x = x, y = y, GetXY = function(v) return v.x, v.y end } end
C_Map = { GetBestMapForUnit = function() return 1441 end,
  GetPlayerMapPosition = function() return CreateVector2D(MOCK.px or 0.33, MOCK.py or 0.39) end,
  -- a 1000 x 1000 yard zone: world x runs north, y runs west
  GetWorldPosFromMapPos = function(_, v) return 0, { x = 1000 - v.y * 1000, y = 1000 - v.x * 1000 } end }
GetCVar = function() return '0' end
IsIndoors = function() return false end
IsInInstance = function() return false end
"""


def test_pins_on_the_world_map_and_minimap():
    db = dict(DB, maps={400: 1441, 17: 1413})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + LOG_MODERN + PINS)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    pins = list(ns.BuildPins().values())
    kinds = sorted({(p.kind, p.title) for p in pins})
    # objectives of the open quest (Galak Scouts), the finished one's turn-in, nothing to pick up here (both in the log)
    assert ("obj", "Pacify the Centaur") in kinds and ("turnin", "Grimtotem Spying") in kinds
    assert not any(k == "avail" for k, _ in kinds)
    L.execute("WorldMapFrame:Show()")
    ns.RefreshPins()
    canvas = L.execute("return WorldMapFrame.ScrollContainer.Child")
    shown = [f for f in L.execute("local t = {} for _, f in ipairs(MOCK.frames) do if f._parent == WorldMapFrame.ScrollContainer.Child and f._shown and f.pin then t[#t+1] = f end end return t").values()]
    assert len(shown) == 3                                    # two Galak Scout spawns + the turn-in NPC
    scout = next(f for f in shown if f.pin.x == 33.0)
    assert list(scout._point.values())[3:5] == [330.0, -273.0]   # 33% of 1000 wide, 39% of 700 high
    # minimap: you're standing at 33, 39; the scout at 34, 40 is 10 yards east and 10 south
    mini = [f for f in L.execute("local t = {} for _, f in ipairs(MOCK.frames) do if f._parent == Minimap and f._shown and f.pin then t[#t+1] = f end end return t").values()]
    near = next(f for f in mini if f.pin.x == 34.0)
    x, y = list(near._point.values())[3:5]
    assert abs(x - 10 / (466.6667 / 2) * 70) < 0.01 and abs(y + 10 / (466.6667 / 2) * 70) < 0.01
    # the turn-in at 45.7, 50.7 is ~170 yards away: inside the outdoor radius at zoom 0 (233 yards)
    assert any(f.pin.kind == "turnin" for f in mini)



def test_the_minimap_shows_only_the_current_steps_quest_spots_in_orange():
    """2026-12-05 in game, the owner: "The mini map dots is weird and confusing": every quest's spots in yellow beside
    the route's yellow dots. With the guide on, only the step you're on, as small orange dots; the world map keeps all"""
    db = dict(DB, maps={400: 1441, 17: 1413})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + LOG_MODERN + PINS)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    mini = ("local t = {} for _, f in ipairs(MOCK.frames) do if f._parent == Minimap and f._shown and f.pin then"
            " t[#t+1] = f end end return t")
    L.execute("local ns = ...; ns.GuideOn = function() return true end;"
              " ns.GuideSteps = function() return { { quests = { 101 } } } end", ns)
    ns.MiniStepQuests(); ns.RefreshPins()
    shown = list(L.execute(mini).values())
    assert not any(f.pin.kind == "obj" for f in shown)              # another quest's step: its spots stay off
    assert any(f.pin.kind == "turnin" for f in shown)               # (hand-ins are their own icon: kept)
    L.execute("local ns = ...; ns.GuideSteps = function() return { { quests = { 100 } } } end", ns)
    ns.MiniStepQuests(); ns.RefreshPins()
    objs = [f for f in L.execute(mini).values() if f.pin.kind == "obj"]
    assert objs and all(f.pin.q == 100 for f in objs)
    assert all(abs(f.GetWidth(f) - 7) < 0.01 for f in objs)          # the small orange dot, not the log's yellow marker


ADVICE = """plan = { questRoute = { ["Tarn Ember"] = { xph = 10000, sections = {} } },
  advice = { ["Tarn Ember"] = { goal = { name = "Mount at 40", owner = "Tarn Ember", target = 1134000, total = 200000, pct = 0.18,
    level = 26, goalLevel = 40, rates = { { label = "Quest in Iron zones", gph = 10000, source = "measured" } } }, options = {} } },"""


def test_quests_ranked_by_gold_per_xp_and_the_best_on_today():
    # 2026-11-15 "gold-ranked quests": your questing makes 1c per XP here; Pacify the Centaur pays 6000 all in for 2500 XP
    db = {**DB, "quests": {**DB["quests"], 100: {**DB["quests"][100], "gv": 6000, "gx": 2500}}}
    L, ns = load_addon(DATA.replace("plan = {", ADVICE, 1), setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert abs(ns.QuestGoldRate("Tarn Ember") - 1.0) < 1e-9
    r = rows(L)
    first = next(d for d in r if d.get("title", "").startswith("["))
    assert first["title"] == "[25] Pacify the Centaur" and first["pill"] == "good gold"
    assert first["value"].startswith("60")   # 6000c all in = 60s (coin icons stripped)
    today = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Best quests here: Pacify the Centaur" in today


def test_guide_route_marks_quests_and_can_sort_them():
    # 2026-11-15 "guide pick": the guide's route does Elsewhere (103) then Pacify (100); quest IDs only, no guide text.
    # The guide isn't named anywhere in game ("remove any wording of zygor")
    db = {**DB, "guide": {103: 1, 100: 2}}
    assert "G[103]=1" in QD.render(db, 0) and "G[100]=2" in QD.render(db, 0)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    r = rows(L)
    pac = next(d for d in r if d.get("title") == "[25] Pacify the Centaur")
    assert pac["sub"].endswith("· Goldfang route")
    toggle = next(d for d in r if d.get("title", "").startswith("Sorted:"))
    assert toggle["title"] == "Sorted: most gold per XP first"
    L.execute("GoldfangDB.settings.questSort = 'guide'")
    r = rows(L)
    quests = [d["title"] for d in r if d.get("title", "").startswith("[")]
    assert quests[0] == "[25] Pacify the Centaur"                      # here: in the route
    assert next(d for d in r if d.get("title", "").startswith("Sorted:"))["title"] == "Sorted: Goldfang route order"
    import re
    from tests.test_addon_lua import ADDON
    for f in ADDON.glob("*.lua"):   # no "Zygor" in anything the game shows (comments may name an addon Goldfang reads)
        for line in f.read_text(encoding="utf-8").splitlines():
            code = line.split("--")[0]
            assert not re.search(r'"[^"]*Zygor[^"]*"', code) or "Zygor =" in code, (f.name, line)


def test_a_kill_credit_markers_name_is_shown_tidied():
    # 2026-11-27, the play-through: the arrow would say "<TXT>Crown Guard Capture Quest Doodad" at the Eastern
    # Plaguelands' towers; real names stay as they are
    from wowgold.questdb import shown_name
    assert shown_name("<TXT>Crown Guard Capture Quest Doodad") == "Crown Guard Tower"
    assert shown_name("Silithus Dust Turnin Quest Doodad Horde") == "Silithus Dust turn-in"
    assert shown_name("[DNT] Kill Credit: Place Explosives") == "Place Explosives"
    assert shown_name("Corrupted Moonwell Spell Focus (DND)") == "Corrupted Moonwell Spell Focus"
    for real in ("Kreenig Snarlsnout", "Credit", "Tarn Ember's guards", None):
        assert shown_name(real) == real


def test_no_farm_in_the_other_sides_land():
    # 2026-11-29, the owner's screenshot: a level 15 Troll's Gold page said "Farm Kobold Vermin in Elwynn Forest"
    per = {15: [{"name": "Kobold Vermin", "area": 12, "zone": 12}, {"name": "Razormane Quilboar", "area": 17, "zone": 17}]}
    zn = {12: "Elwynn Forest", 17: "The Barrens"}
    assert [x["name"] for x in QD.theirs_out(per, "H", zn)[15]] == ["Razormane Quilboar"]
    assert [x["name"] for x in QD.theirs_out(per, "A", zn)[15]] == ["Kobold Vermin", "Razormane Quilboar"]
