"""2026-12-07, the owner approved the UI and text plan (work/ui-ideas, "Go ahead with your suggestions"), step 1: the text
audit's fixes as rules for every quest like it, the route choices shown as "Fastest" and "Every quest", time next to
distance on the arrow and the Next box (the arrow green in its last 40 yards, its texts set only when they change),
the restock row a click to the nearest vendor, the item button's "use it here" pulse, and the card's how-sure icon."""
import re

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, asked, boot


_NPCS = {**DB["npcs"],
         44: {"name": "Mankrik's Wife", "min": 20, "max": 20, "zone": 400, "f": None, "spawns": {400: [(36.0, 42.0)]}},
         45: {"name": "Captured Grunt", "min": 20, "max": 20, "zone": 400, "f": "H", "spawns": {400: [(37.0, 42.0)]}},
         46: {"name": "Thunderhawk Cloudscraper", "min": 20, "max": 21, "zone": 400, "f": None,
              "spawns": {400: [(38.0, 46.0)]}},
         47: {"name": "Tiragarde Sailor", "min": 20, "max": 21, "zone": 400, "f": None, "spawns": {400: [(39.0, 46.0)]}}}
_ITEMS = {**DB["items"], 63: {"name": "Thunderhawk Wings", "n": [46], "o": None},
          64: {"name": "Blueleaf Tuber", "n": [47], "o": None}}
_QUESTS = {**DB["quests"],
           720: _q("Lost in Battle", 25, 10, obj={"n": [44]}, counts={44: 1}),
           721: _q("Free the Grunt", 25, 10, obj={"n": [45]}, counts={45: 1}),
           722: _q("Cry of the Thunderhawk", 25, 10, obj={"i": [63]}, counts={63: 1}),
           723: _q("Tubers", 25, 10, obj={"i": [64]}, counts={64: 6})}


def _boot():
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a720 c720 t720"}, quests=_QUESTS, npcs=_NPCS, items=_ITEMS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def _title(L, ns, q, text):
    entry = L.eval(f"{{ id = {q}, objectives = {{ {{ text = \"{text}\", done = false }} }} }}")
    return ns.GuideText(L.eval(f"{{ k = 'c', q = {q} }}"), entry)[0]


def _plain(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|]*\|t", "", s or "").strip()


# ------------------------------------------------------------------------------------------------ the words

def test_an_objective_that_already_says_what_to_do_gets_no_verb_of_ours():
    # the Dec 6 screenshot: "Kill Find Mankrik's Wife (Lost in Battle) · 0/1" (the verb from her being an NPC)
    L, ns = _boot()
    assert _title(L, ns, 720, "Find Mankrik's Wife: 0/1") == "Find Mankrik's Wife (Lost in Battle)"
    assert _title(L, ns, 720, "0/1 Find Mankrik's Wife") == "Find Mankrik's Wife (Lost in Battle)"   # (Forever's order)
    assert ns.GuideOwnVerb("Speak with Mebok") and ns.GuideOwnVerb("Escort Kaya")
    # (a name that only starts like one is a name: "Burning Blade Medallion", "Destroyer's Plate")
    assert not ns.GuideOwnVerb("Burning Blade Medallion") and not ns.GuideOwnVerb("Destroyer's Plate")
    # a hostile NPC is killed; one friendly to you is found, not killed
    assert _title(L, ns, 721, "Captured Grunt: 0/1") == "Find Captured Grunt"
    assert _title(L, ns, 720, "Mankrik's Wife: 0/1") == "Kill Mankrik's Wife (Lost in Battle)"


def test_one_count_format_verb_name_count_and_none_for_one():
    L, ns = _boot()
    assert _title(L, ns, 723, "Blueleaf Tuber: 2/6") == "Loot Blueleaf Tuber · 2/6"               # no "6" in front
    assert _title(L, ns, 722, "Thunderhawk Wings: 0/1") == "Loot Thunderhawk Wings"             # no "· 0/1"
    assert ns.GuideObjectiveWords(None, "Razormane Hunter slain: 0/3") == "Kill Razormane Hunter · 0/3"


def test_a_step_not_in_your_log_reads_as_it_will_once_it_is():
    # Details > Guide had "Do Cry of the Thunderhawk" where the Next box says "Loot Thunderhawk Wings"
    L, ns = _boot()
    st = L.eval("{ k = 'c', q = 722 }")
    assert ns.GuideText(st, None)[0] == "Loot Thunderhawk Wings"
    assert _title(L, ns, 722, "Thunderhawk Wings: 0/1") == ns.GuideText(st, None)[0]
    assert ns.GuideText(L.eval("{ k = 'c', q = 720 }"), None)[0] == "Kill Mankrik's Wife (Lost in Battle)"


def test_small_words_then_lines_items_that_start_quests_and_mobs_on_the_way():
    L, ns = _boot()
    assert ns.NextThenWords("Hand in Betrayal from Within (part 2)") == "hand in Betrayal from Within (part 2)"
    assert ns.NextThenWords("Accept 2 quests at Cliffwatcher Longhorn") == "accept 2 quests at Cliffwatcher Longhorn"   # (a verb first now)
    assert ns.GuideStartsWords("Chen's Empty Keg", "Chen's Empty Keg") == "(starts a quest)"
    assert ns.GuideStartsWords("Cortello's Riddle", "Cortello's Riddle (part 1)") == "(starts Cortello's Riddle (part 1))"
    via = L.table_from({"via": L.table_from(["Tiragarde Sailor", "Tiragarde Marine", "Tiragarde Sailor"])})
    assert ns.GuideOnTheWay(via) == " · kill Tiragarde Sailor, Marine on the way"
    assert ns.GuideOnTheWay(L.table_from({"via": L.table_from(["Kolkar Outrunner"])})) == " · kill Kolkar Outrunner on the way"


def test_how_long_a_walk_takes_seconds_then_minutes():
    L, ns = boot()
    t = ns.WalkTimeText
    assert t(320, 7) == "~45 s" and t(20, 7) == "~5 s"
    assert t(560, 7) == "~1 min 20 s" and t(415, 7) == "~1 min"
    assert t(1840, 7) == "~4 min" and t(1840, 11.2) == "~3 min"                 # past 1,000 yd: minutes only; riding
    assert ns.TravelPace() == 7                                                  # (level 26: on foot)


# ------------------------------------------------------------------------------------------------ the route's names

def test_the_route_choices_are_fastest_and_every_quest_with_the_keys_as_they_were():
    L, ns = boot()
    assert ns.GuidePathName("levelling") == "Fastest" and ns.GuidePathName("all") == "Every quest"
    assert list(ns.GUIDE_PATHS.values()) == ["levelling", "all"]
    L.globals().SlashCmdList.GOLDFANG("path every")
    assert ns.GuidePath() == "all"
    L.globals().SlashCmdList.GOLDFANG("path fastest")
    assert ns.GuidePath() == "levelling"
    L.globals().SlashCmdList.GOLDFANG("path completionist")                     # (the old word still works)
    assert ns.GuidePath() == "all"
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / "addon"
    for f in ("Goldfang_Guide/GuideChoices.lua", "Goldfang/Settings.lua", "Goldfang/Check.lua"):
        src = (root / f).read_text(encoding="utf-8")
        code = "\n".join(l for l in src.splitlines() if not l.strip().startswith("--"))
        assert "Completionist" not in code and "Leveling way" not in code, f


# ------------------------------------------------------------------------------------------------ the arrow

COUNT = """local a = GoldfangArrow
  MOCK.sets, MOCK.colors = 0, 0
  local d, t = a.dist.SetText, a.text.SetText
  a.dist.SetText = function(s, x) MOCK.sets = MOCK.sets + 1; d(s, x) end
  a.text.SetText = function(s, x) MOCK.sets = MOCK.sets + 1; t(s, x) end
  a.arrow.SetVertexColor = function(s, r, g, b) MOCK.colors = MOCK.colors + 1; MOCK.green = g == 1 and r < 1 end
  local tc = a.arrow.SetTexCoord
  MOCK.coords = 0
  a.arrow.SetTexCoord = function(s, ...) MOCK.coords = MOCK.coords + 1 end"""


def _at(L, ns, px, py, n=1):
    L.execute(f"MOCK.px, MOCK.py = {px}, {py}")
    for _ in range(n):
        ns.ArrowUpdate()
    return _plain(L.eval("GoldfangArrow.dist:GetText()")), _plain(L.eval("GoldfangArrow.text:GetText()"))


def test_the_arrow_says_how_long_turns_green_near_and_sets_its_text_only_when_it_changes():
    L, ns = boot()
    ns.PathVia = None                                                            # (straight at it)
    ns.ArrowTarget(L.table_from({"area": 400, "x": 40.0, "y": 60.0, "who": "Tarn Ember"}), "Kill Tarn Ember", "here")
    L.execute(COUNT)
    dist, _ = _at(L, ns, 0.40, 0.45)                                             # 150 yards (10 a map percent)
    assert dist == "150 yd · ~20 s\nTarn Ember"
    L.execute("MOCK.sets, MOCK.colors, MOCK.coords = 0, 0, 0")
    _at(L, ns, 0.40, 0.45, n=20)                                                 # a second standing still
    assert L.eval("MOCK.sets") == 0 and L.eval("MOCK.coords") == 0 and L.eval("MOCK.colors") == 0
    # walking: the yards are rounded (to 5 past 100), so most ticks set nothing
    for k in range(10):
        _at(L, ns, 0.40, 0.45 + k * 0.0003)
    assert L.eval("MOCK.sets") <= 1
    # within 40 yards: green, one color change as you cross it, not one a tick
    dist, _ = _at(L, ns, 0.40, 0.57, n=5)
    assert dist == "30 yd · ~5 s\nTarn Ember" and L.eval("MOCK.colors") == 1 and L.eval("MOCK.green")
    _at(L, ns, 0.40, 0.575, n=5)
    assert L.eval("MOCK.colors") == 1
    dist, _ = _at(L, ns, 0.40, 0.599)                                            # there: the tick, no longer tinted
    assert dist == "You're here\nTarn Ember" and L.eval("MOCK.colors") == 2 and not L.eval("MOCK.green")


def test_the_arrow_names_a_camp_once_and_says_a_spot_it_doesnt_know():
    L, ns = boot()
    ns.PathVia = None
    ns.DangerAt = L.eval("function() return { lo = 18, hi = 19, e = true, name = 'Razormane Berserker' } end")
    ns.ArrowTarget(L.table_from({"area": 400, "x": 40.0, "y": 60.0, "who": "Kreenig"}), "Kill Kreenig", "here")
    _, text = _at(L, ns, 0.40, 0.45)
    assert text == "Elite camp · level 18-19"
    assert "Elite camp: level 18-19 Razormane Berserker" in list(ns.ArrowTip().values())   # the mob on hover
    assert ns.DangerWords(L.table_from({"lo": 18, "hi": 19, "e": True})) == "around a level 18-19 elite camp"
    ns.DangerAt = L.eval("function() return nil end")
    ns.ArrowTarget(L.table_from({"area": 400, "x": 40.0, "y": 60.0, "who": "Mebok", "unknown": True}), "Kill it", "here")
    dist, text = _at(L, ns, 0.40, 0.45)
    assert dist == "150 yd · ~20 s\nMebok" and text == "No exact spot: search near here"


# ------------------------------------------------------------------------------------------------ the item's pulse

def test_the_item_button_pulses_at_a_use_steps_spot_only_when_that_changes():
    L, ns = boot()
    L.execute("MOCK.counts[30] = 1")
    ns.ItemSpell = L.eval("function() return 'Use' end")
    ns.GuideButtonItem = L.eval("function() return 30, nil, MOCK.mine end")
    L.execute("MOCK.mine = true")
    ns.UpdateGuideButtons()
    L.execute("""MOCK.plays, MOCK.stops = 0, 0
      GoldfangItemButton.pulse = { Play = function() MOCK.plays = MOCK.plays + 1 end, Stop = function() MOCK.stops = MOCK.stops + 1 end }""")
    assert not ns.GuideItemPulsing()
    ns.GuideItemCue(True)
    ns.GuideItemCue(True)
    assert ns.GuideItemPulsing() and L.eval("MOCK.plays") == 1
    ns.GuideItemCue(False)
    assert not ns.GuideItemPulsing() and L.eval("MOCK.stops") == 1
    # the next step's item, not this one's: no pulse here
    L.execute("MOCK.mine = false")
    ns.UpdateGuideButtons()
    ns.GuideItemCue(True)
    assert not ns.GuideItemPulsing()
    # the arrow tells it once as you arrive, never each tick
    L.execute("MOCK.cues = {}")
    ns.GuideItemCue = L.eval("function(on) table.insert(MOCK.cues, on) end")
    ns.PathVia = None
    L.execute("MOCK.px, MOCK.py = 0.40, 0.40")                                   # (60 yards off)
    ns.ArrowTarget(L.table_from({"area": 400, "x": 40.0, "y": 46.0, "who": "Falgan"}), "Hand in", "here")
    _at(L, ns, 0.40, 0.40, n=5)
    _at(L, ns, 0.40, 0.459, n=5)
    _at(L, ns, 0.40, 0.40, n=5)
    assert list(L.eval("MOCK.cues").values()) == [True, False]


# ------------------------------------------------------------------------------------------------ the Next box

def _box():
    from tests.test_next_box import boot as box_boot, quiet
    L, ns = box_boot(log=False)
    quiet(L, ns)
    return L, ns


def _rows(L, ns):
    from tests.test_next_box import rows
    return rows(L, ns)


def test_the_restock_row_points_the_arrow_at_the_nearest_vendor_with_a_click():
    L, ns = _box()
    ns.RestockLine = L.eval("function() return 'Food low (2) · Innkeeper Wiley, 40 yd', {}, 'food' end")
    ns.Near = L.eval("function(k) MOCK.near = k end")
    row = next(r for r in _rows(L, ns) if _plain(r.title).startswith("Food low"))
    assert row.click and "Click: the arrow points there, then back to the guide." in row.tip
    from tests.test_next_box import click
    click(L, row.frame)
    assert L.eval("MOCK.near") == "food"
    # (a line with nowhere to send you, bags nearly full: no click)
    ns.RestockLine = L.eval("function() return 'Bags: 1 slot free', nil, nil end")
    row = next(r for r in _rows(L, ns) if _plain(r.title).startswith("Bags:"))
    assert not row.click


def test_the_card_ends_its_place_line_with_how_sure_the_guide_is_of_the_spot():
    L, ns = _box()
    first = _rows(L, ns)[0]
    assert "INV_Misc_Map_01" in first.dist and "Where it is: from the quest data." in first.tip   # (UI step 2: at the right of the line)
    g = lambda **w: L.table_from({"where": L.table_from(w)})                     # noqa: E731
    assert ns.WhereSure(g(unknown=True)) == "unknown" and ns.WhereSure(g(floor="i", dungeon="Razorfen Kraul")) == "dungeon"
    assert ns.WhereSure(g(learned=True)) == "learned" and ns.WhereSure(g(area=400)) == "data"
    assert ns.WhereSure(L.table_from({"special": L.table_from({}), "where": L.table_from({})})) is None   # (travel)
    line = ns.NextPlaceLine(g(who="Mebok Mizzyrix", unknown=True, area=400, x=45.7, y=50.7))
    assert "INV_Misc_QuestionMark" in line and "spot unknown" not in line and "search near" not in line
    icons = ns.NextSureIcons
    assert icons.unknown[2] == "No exact spot in our data yet: look around here. Your play helps fill this in."


def test_a_spot_from_where_players_found_the_mobs_is_marked_found_by_players():
    L, ns = boot()
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
      objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }""")
    ns.GuideInvalidate()
    assert ns.WhereSure(ns.GuideSteps(1)[1]) == "data"
    L.execute("""local l = GoldfangDB.learn or {}; GoldfangDB.learn = l
      l.mob = { [20] = '400:30,30;400:30.5,30.5;400:31,30' }""")
    ns.GuideInvalidate()
    step = ns.GuideSteps(1)[1]
    assert step.where.learned and ns.WhereSure(step) == "learned"
