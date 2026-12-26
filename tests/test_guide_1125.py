"""Fixes from the 2026-11-25 product review of the levelling guide (work/night/product_review.md): steps worded as
instructions, class quests that don't take over the zone, hand-ins before travel and home steps, a guide pass that
can't fail every 3 seconds and waits while you fight or fly, and no "While you're here" in chat."""
from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, _cq, boot_with_steps


# ------------------------------------------------------------------------------------------------ step wording

_NPCS = {**DB["npcs"], 40: {"name": "Vile Familiar", "min": 2, "max": 3, "zone": 400, "f": None, "spawns": {400: [(36.0, 42.0)]}},
         41: {"name": "Razormane Quilboar", "min": 8, "max": 9, "zone": 400, "f": None, "spawns": {400: [(37.0, 43.0)]}},
         42: {"name": "Lieutenant Benedict", "min": 8, "max": 8, "zone": 400, "f": None, "spawns": {400: [(38.0, 44.0)]}},
         43: {"name": "Kul Tiras Sailor", "min": 6, "max": 7, "zone": 400, "f": None, "spawns": {400: [(38.0, 45.0)]}}}
_OBJECTS = {50: {"name": "Thazz'ril's Pick Rack", "zone": 400, "spawns": {400: [(39.0, 41.0)]}},
            51: {"name": "Sacred Fire", "zone": 400, "spawns": {400: [(41.0, 41.0)]}},
            52: {"name": "Canvas Bundle", "zone": 400, "spawns": {400: [(38.5, 44.5)]}}}
_ITEMS = {**DB["items"], 60: {"name": "Vile Familiar Head", "n": [40], "o": None},
          61: {"name": "Thazz'ril's Pick", "n": None, "o": [50]},
          62: {"name": "Canvas Scraps", "n": None, "o": [52]}}
_QUESTS = {**DB["quests"],
           700: _q("Vile Familiars", 25, 10, obj={"i": [60]}, counts={60: 6}),
           701: _q("Thazz'ril's Pick", 25, 10, obj={"i": [61]}, counts={61: 1}),
           702: _q("Encroachment", 25, 10, obj={"n": [41]}, counts={41: 4}),
           703: _q("Lighting the Fire", 25, 10, obj={"o": [51]}, counts={51: 1}),
           704: _q("Vanquish the Betrayers", 25, 10, obj={"n": [42, 43]}, counts={42: 1, 43: 10}),
           705: _q("Thwarting Kolkar", 25, 10, obj={"i": [62]}, counts={62: 8}),
           710: _q("Sarkoth", 25, 10, next=711), 711: _q("Sarkoth", 25, 10)}


def _words_boot(steps="z400 a700 c700 t700", setup=""):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=_QUESTS, npcs=_NPCS, objects=_OBJECTS, items=_ITEMS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + setup)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # (a character that's had its first questions, 2026-11-25: the box shows the guide, not "Which levelling path?")
    L.globals().GoldfangDB.guideSetup = L.eval("{}")
    L.globals().GoldfangDB.guideSetup[ns.PlayerName()] = True
    L.globals().GoldfangDB.guideMoney = L.eval("{}")   # (and Mount money answered, off: 2026-11-25)
    L.globals().GoldfangDB.guideMoney[ns.PlayerName()] = False
    ns.GuideInvalidate()
    return L, ns


def _title(L, ns, q, text):
    entry = L.eval(f"{{ id = {q}, objectives = {{ {{ text = \"{text}\", done = false }} }} }}")
    return ns.GuideText(L.eval(f"{{ k = 'c', q = {q} }}"), entry)[0]


def test_an_objective_is_worded_as_what_you_do_with_its_count_last():
    # 2026-11-25 review: "Vile Familiars: Vile Familiar Head: 0/6", "Thazz'ril's Pick: Thazz'ril's Pick: 0/1" (no verb,
    # the name twice); the data says what kind each objective is
    L, ns = _words_boot()
    # (2026-12-07, the text audit: "Verb Name · 2/6", no number in front, no count for one)
    assert _title(L, ns, 700, "Vile Familiar Head: 2/6") == "Loot Vile Familiar Head · 2/6"            # a drop
    assert _title(L, ns, 701, "Thazz'ril's Pick: 0/1") == "Collect Thazz'ril's Pick"                  # from an object
    assert _title(L, ns, 703, "Sacred Fire: 0/1") == "Use Sacred Fire"                                 # an object
    # the quest's name only when it says something the objective doesn't
    assert _title(L, ns, 702, "Razormane Quilboar slain: 1/4") == "Kill Razormane Quilboar (Encroachment) · 1/4"
    # nothing in your log to go by: the data's objective, as the Next box words it once it is (not "Do Vile Familiars")
    assert ns.GuideText(L.eval("{ k = 'c', q = 700 }"), None)[0] == "Loot Vile Familiar Head"


def test_objectives_in_one_spot_read_as_instructions_not_the_logs_words():
    # 2026-11-25 review, Orc step 34: "Lieutenant Benedict slain: 0/1 · Canvas Scraps: 0/8"
    L, ns = _words_boot("z400 a704 a705 c704+705 t704 t705")
    L.execute("""MOCK.log = {
      { id = 704, title = 'Vanquish the Betrayers', complete = false, objs = { { text = 'Lieutenant Benedict slain: 0/1', finished = false } } },
      { id = 705, title = 'Thwarting Kolkar', complete = false, objs = { { text = 'Canvas Scraps: 0/8', finished = false } } } }
      MOCK.px, MOCK.py = 0.38, 0.44""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.title == "Kill Lieutenant Benedict, Collect Canvas Scraps · 0/8"
    assert first.sub.startswith("Vanquish the Betrayers, Thwarting Kolkar")


def test_a_step_of_several_objectives_is_one_a_line_on_the_next_box():
    # 2026-11-27, the owner, from a screenshot: "Loot Kreenig Snarlsnout's Tusk 0/1 · Kill Razormane Geomancer 0/8 · K..."
    # was cut off after two lines on the Next box, the third objective lost
    from tests.test_next_box import LAYOUT
    L, ns = _words_boot("z400 a704 a705 c704+705 t704 t705")
    L.execute("""MOCK.log = {
      { id = 704, title = 'Vanquish the Betrayers', complete = false, objs = {
        { text = 'Lieutenant Benedict slain: 0/1', finished = false }, { text = 'Kul Tiras Sailor slain: 0/10', finished = false } } },
      { id = 705, title = 'Thwarting Kolkar', complete = false, objs = { { text = 'Canvas Scraps: 0/8', finished = false } } } }
      MOCK.px, MOCK.py = 0.38, 0.44""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    lines = list(first.lines.values())
    # the title stays one line for chat, the map, the hover and your group; the box has a line each, in the same order
    assert first.title == ", ".join(lines)
    assert len(lines) == 3 and lines[2] == "Collect Canvas Scraps · 0/8"
    ns.RefreshTracker()
    rs = [dict(r) for r in L.execute(LAYOUT).values()]
    card = rs[0]
    assert card["card"] and card["title"].count("\n") == 2 and "Collect Canvas Scraps · 0/8" in card["title"]
    for a, b in zip(rs, rs[1:]):
        assert b["top"] >= a["top"] + a["h"], (a, b)                            # the box grows: nothing under it overlaps
    assert card["h"] >= 7 + 3 * 16 + 7                                         # (three lines of the card's font, its pad)
    assert L.eval("GoldfangTracker.body:GetHeight()") >= max(r["top"] + r["h"] for r in rs)
    # past four: three and "+N more"
    many = ns.GuideStepLines(L.table_from({i + 1: f"Kill Tarn Ember {i}/1" for i in range(6)}))
    assert list(many.values()) == ["Kill Tarn Ember 0/1", "Kill Tarn Ember 1/1", "Kill Tarn Ember 2/1", "+3 more"]
    four = ns.GuideStepLines(L.table_from({i + 1: f"Kill Tarn Ember {i}/1" for i in range(4)}))
    assert len(four) == 4 and four[4] == "Kill Tarn Ember 3/1"
    assert ns.GuideStepLines(L.table_from({1: "Kill Tarn Ember 0/1"})) is None       # one: the title as it is


def test_a_chain_of_quests_of_one_name_says_which_part():
    # 2026-11-25 review: "Accept Sarkoth" twice in a row (Orc 19, 23) read as the guide stuck on one step
    L, ns = _words_boot("z400 a710 t710 a711 t711")
    assert ns.GuideSteps(1)[1].title == "Accept Sarkoth (part 1)"
    L.execute("MOCK.done[710] = true"); ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Accept Sarkoth (part 2)"
    L, ns = _words_boot("z400 a700 t700")
    assert ns.GuideSteps(1)[1].title == "Accept Vile Familiars"                        # not a chain: no part


def test_the_step_youre_on_wraps_to_three_lines_and_the_rest_to_two():
    # 2026-11-25 review: the Next box cut a long step's end off, and the end is the count
    L, ns = _words_boot(setup="""MOCK.fonts = {}
      local make = CreateFrame
      CreateFrame = function(...)
        local f = make(...)
        local mk = f.CreateFontString
        f.CreateFontString = function(self, ...)
          local fs = mk(self, ...)
          fs.SetWordWrap = function(s, v) s._wrap = v end
          fs.SetMaxLines = function(s, n) s._lines = n end
          table.insert(MOCK.fonts, fs)
          return fs
        end
        return f
      end""")
    ns.GuideInvalidate()
    ns.RefreshTracker()
    titles = L.eval("""(function()
      local out = {}
      for _, fs in ipairs(MOCK.fonts) do if fs._lines then out[#out + 1] = fs._lines .. (fs._wrap and 'w' or '') .. ':' .. tostring(fs._text) end end
      return table.concat(out, '\\n')
    end)()""").split("\n")
    # (2026-12-07, UI step 2: up to three, for the longest step's words, "Use Symbol of Life on Deathguard Falgan, then
    # hand in A Lesson in Divinity"; the box's test of the 20 step kinds checks they fit, tests/test_next_box_step2.py)
    two = [t for t in titles if t.startswith("3w:")]
    assert len(two) == 1 and "Accept Vile Familiars" in two[0]                 # the step you're on
    # (every other row: one line, a second only when its text needs it. 2026-12-23: a row cut off said "(ab...")
    assert all(t.startswith(("1:", "2w:")) for t in titles if t not in two)


# ------------------------------------------------------------------------------------------------ class quests

_CLS_NPCS = {**DB["npcs"], **{n: {"name": name, "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [xy]}}
                              for n, name, xy in ((12, "Far Trainer", (95.0, 5.0)), (13, "Scout Camp Trainer", (30.0, 36.0)),
                                                  (14, "Close Trainer", (41.0, 46.0)))}}


def _cls(steps, extra, px, py, log=True):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests={**DB["quests"], **extra}, npcs=_CLS_NPCS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.SetClassFirst(False, True)   # (class quests first off: the route's own order. On by default since 2026-12-16)
    if log:   # Pacify the Centaur taken: its scouts (33,39 and 34,40), then its hand-in at Longhorn (45.7,50.7)
        L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
          objs = { { text = 'Galak Scout slain: 0/12', finished = false } } } }""")
    L.execute(f"MOCK.px, MOCK.py = {px}, {py}")
    ns.GuideInvalidate()
    return L, ns


def _order(ns, n=4):
    return [(s.st.k, s.st.q) for s in ns.GuideSteps(n).values()]


def test_a_class_quest_across_the_zone_waits_for_the_route_to_pass_it():
    # 2026-11-25 review: every class step on your map went first (an Orc at Sen'jin sent 2,300 yd to Skull Rock with
    # the accepts 47 yd away); now one goes in just after the route's step that passes within 300 yd of it
    L, ns = _cls("z400 a100 c100 t100 z400 k1 a690 t690", {690: _cq("Scout Camp Trainer", 25, 13)}, 0.60, 0.60)
    order = _order(ns)
    assert order[0] == ("c", 100)                                   # the zone's step first (the scouts, 33,39)
    assert order[1] == ("a", 690)                                   # then the trainer by the scouts (~70 yd from them)
    assert ns.GuideSteps(4)[2].why == "then your class quest"


def test_a_class_quest_the_route_never_passes_comes_when_youre_done_where_you_are():
    # (2026-11-25: after the whole zone, a hunter's pet and a warlock's Voidwalker came past level 12): once the place
    # you're at is done; here you're nowhere near the scouts, so it's next
    L, ns = _cls("z400 a100 c100 t100 z400 k1 a691 t691", {691: _cq("Far Off", 25, 12)}, 0.60, 0.60)
    assert _order(ns) == [("a", 691), ("c", 100)]                  # (t100 isn't a step till the scouts are done)
    # ...and standing by the scouts, them first
    L, ns = _cls("z400 a100 c100 t100 z400 k1 a691 t691", {691: _cq("Far Off", 25, 12)}, 0.335, 0.395)
    assert _order(ns)[:2] == [("c", 100), ("a", 691)]


def test_a_class_quest_right_where_you_are_still_comes_first():
    # 2026-11-24, the owner: the next warlock quest was right at the hand-in and the guide walked off
    L, ns = _cls("z400 a100 c100 t100 z400 k1 a692 t692", {692: _cq("Close By", 25, 14)}, 0.40, 0.45)
    first = ns.GuideSteps(1)[1]
    assert (first.st.k, first.st.q) == ("a", 692) and first.why == "your class quest"
    # and from 300+ yards off it no longer is
    L.execute("MOCK.px, MOCK.py = 0.80, 0.80"); ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q != 692


# ------------------------------------------------------------------------------------- hand-ins, travel, home

def test_a_hand_in_right_here_comes_before_making_this_inn_your_home():
    # 2026-11-25 review, the play-through: Human L7 "Make this inn your home" (153 yd) ahead of The Adventurer's hand-in
    # 94 yd away: travel was put in front after the hand-ins had been
    quests = {**DB["quests"], 777: _q("The Adventurer", 25, 10)}
    L, ns = boot_with_steps("z400 a100 c100 a101 c101 t100 t101", quests)
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      ns.HomeStep = function() return { st = { k = 'home', q = 0 }, key = 'home', special = { title = 'Make this inn your home',
        sub = '', where = { area = 400, x = 41.0, y = 46.0, who = 'Innkeeper' }, why = 'a long stretch here' } } end
      MOCK.log = { { id = 777, title = 'The Adventurer', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.445, 0.495""")                                    # ~20 yd from Longhorn
    ns.GuideInvalidate()
    titles = [s.title for s in ns.GuideSteps(3).values()]
    # (2026-11-27: a town visit, Visit.lua: the hand-in and Longhorn's accept are one stop there, then the inn)
    assert titles[:2] == ["Hand in and accept at Cliffwatcher Longhorn", "Make this inn your home"]


def test_a_hand_in_in_town_comes_first_up_to_150_yards():
    # 2026-11-25 review: Kharanos's hand-ins at 140-150 yd and Elwynn's at 127-131 were past 120 yards
    # (handed in to someone beside Longhorn: at Longhorn himself it'd be one stop with his accept, 2026-11-25)
    quests = {**DB["quests"], 777: _q("The Adventurer", 25, 10, finish=25)}
    npcs = {**DB["npcs"], 25: {"name": "Brakk", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(45.7, 50.7)]}}}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests, npcs)
    L.execute("""MOCK.log = { { id = 777, title = 'The Adventurer', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.32, 0.495""")                                     # 138 yd west of Longhorn, 105 from the scouts
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Hand in The Adventurer"
    L.execute("MOCK.px = 0.27"); ns.GuideInvalidate()                       # 187 yd: still first (2026-11-27, Visit.lua:
    assert ns.GuideSteps(1)[1].title == "Hand in The Adventurer"            # the visit to Brakk and Longhorn stands)
    ns.VisitReset(); ns.GuideHoldReset(); ns.GuideInvalidate()               # coming to 187 yd from afar: not first
    assert ns.GuideSteps(1)[1].title != "Hand in The Adventurer"


# ------------------------------------------------------------------------------------ the guide's pass itself

def test_an_error_in_the_guide_pass_is_reported_once_and_the_last_step_stays():
    # 2026-11-25 review: the OnUpdate and GuideChanged weren't caught: one bad quest record raised every 3 s
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      MOCK.t = 100; GetTime = function() return MOCK.t end
      MOCK.arrow = {}; ns.ArrowTarget = function(w, title) MOCK.arrow[#MOCK.arrow + 1] = title end""")
    ns.GuideChanged()
    assert list(L.eval("MOCK.arrow").values()) == ["Accept Pacify the Centaur"]
    L.execute("""local ns = GoldfangNS
      MOCK.reported = {}
      ns.GuideWhere = function() error('Goldfang/Guide.lua:1: bad quest record') end""")
    ns.GuideInvalidate()
    ok = L.eval("function(ns) return pcall(ns.GuideChanged) end")(ns)
    assert ok                                                                  # not raised
    for t in (103, 106, 109, 112):                                             # walking: a pass every 3 s
        L.execute(f"MOCK.t = {t}; MOCK.px = (MOCK.px or 0.40) + 0.1; MOCK.fire('QUEST_LOG_UPDATE')")
        frame_update = L.eval("""function()
          for _, f in ipairs(MOCK.frames) do
            local s = f._scripts.OnUpdate
            if s and f._events.QUEST_TURNED_IN then s(f, 0.1) end
          end
        end""")
        frame_update()
        L.execute(f"MOCK.t = {t + 1.5}")
        frame_update()
    reported = list(L.eval("MOCK.reported").values())
    assert len(reported) == 1 and "bad quest record" in reported[0]
    assert list(L.eval("MOCK.arrow").values()) == ["Accept Pacify the Centaur"]   # the arrow kept the last step


def test_no_guide_pass_on_a_flight_or_in_a_fight_and_one_after():
    # 2026-11-25 review: a pass (~12 ms) ran every 3 s on a flight path and a second after each loot in combat
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      MOCK.taxi, MOCK.fight = false, false
      UnitOnTaxi = function() return MOCK.taxi end
      UnitAffectingCombat = function() return MOCK.fight end
      MOCK.changes = 0; local changed = ns.GuideChanged
      ns.GuideChanged = function(...) MOCK.changes = MOCK.changes + 1; return changed(...) end
      -- (a pass's redraw in three frames since 2026-12-11, its first the box's dear parts: ns.TrackerPrep)
      local prep = ns.TrackerPrep
      if prep then ns.TrackerPrep = function(...) MOCK.changes = MOCK.changes + 1; return prep(...) end end""")

    def tick(t):
        L.execute(f"MOCK.gametime = {t}")
        ns.GuideTick(t)
    L.execute("MOCK.fight = true; MOCK.gametime = 100; MOCK.fire('QUEST_LOG_UPDATE')")
    tick(101.5); tick(104)
    assert L.eval("MOCK.changes") == 0                                          # in combat: waits
    L.execute("MOCK.fight = false; MOCK.gametime = 104.2; MOCK.fire('PLAYER_REGEN_ENABLED')")
    # out of it: the moment after the fight first (ns.Settling: a second, and while the loot window's open; 2026-12-11,
    # Goldfang Perf in game), then one pass with the loot in, a frame at a time, its redraw on the frames after
    tick(104.5); tick(105)
    assert L.eval("MOCK.changes") == 0                                          # settling: waits
    tick(105.3); tick(105.6); tick(105.65); tick(105.7); tick(105.75)
    assert L.eval("MOCK.changes") == 1
    L.execute("MOCK.taxi = true; MOCK.px = 0.9")
    tick(110); tick(114); tick(118)
    assert L.eval("MOCK.changes") == 1                                          # flying: none
    L.execute("MOCK.taxi = false")
    tick(120); tick(121); tick(121.05); tick(121.1)
    assert L.eval("MOCK.changes") == 2                                          # landed: one


def test_a_fight_and_its_loot_for_nothing_of_yours_dont_work_the_steps_out_again():
    # 2026-12-13, the owner's Goldfang Perf: every fight's end a guide pass and the arrow's walk worked out again, the
    # biggest addon share after a fight, after mobs no quest needs too. Only an event the steps go by brings one now
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      MOCK.fight = false
      UnitAffectingCombat = function() return MOCK.fight end
      MOCK.passes = 0; local refresh = ns.GuideRefreshLater
      ns.GuideRefreshLater = function(...) MOCK.passes = MOCK.passes + 1; return refresh(...) end""")

    def tick(t):
        L.execute(f"MOCK.gametime = {t}")
        ns.GuideTick(t)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
      objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }; MOCK.fire('QUEST_ACCEPTED')""")
    ns.GuideSteps(3)
    for i in range(40):                                     # (the login's pass done and drawn first)
        tick(101 + i * 0.05)
    L.execute("MOCK.passes = 0")
    # a fight with a mob nothing of yours needs: the fight's end and its loot (gray, cloth) only
    L.execute("MOCK.fight = true; MOCK.gametime = 200")
    tick(201); tick(203)
    L.execute("MOCK.fight = false; MOCK.gametime = 204; MOCK.fire('PLAYER_REGEN_ENABLED'); MOCK.fire('BAG_UPDATE_DELAYED')")
    for t in (204.5, 205, 205.5, 206, 207, 208):
        tick(t)
    assert L.eval("MOCK.passes") == 0
    # a kill for a quest that moves its count: its words, no pass
    L.execute("MOCK.fight = true; MOCK.gametime = 209; MOCK.log[1].objs[1].text = 'Galak Scout slain: 4/12'; "
              "MOCK.fire('QUEST_LOG_UPDATE'); MOCK.fight = false")
    for t in (209.2, 209.4, 209.6, 209.8):
        tick(t)
    assert L.eval("MOCK.passes") == 0
    # the kill that finishes it: one pass once the fight's settled
    L.execute("MOCK.fight = true; MOCK.gametime = 210; MOCK.log[1].objs[1].finished = true; MOCK.log[1].complete = true; "
              "MOCK.fire('QUEST_LOG_UPDATE')")
    tick(211)
    L.execute("MOCK.fight = false; MOCK.gametime = 212; MOCK.fire('PLAYER_REGEN_ENABLED'); MOCK.fire('BAG_UPDATE_DELAYED')")
    for t in (212.5, 213, 213.5, 214, 215):
        tick(t)
    assert L.eval("MOCK.passes") == 1


def test_while_youre_here_stays_in_the_box_and_isnt_said_in_chat():
    # 2026-11-25 review: each new "While you're here" was printed to chat on top of the box's row
    src = (__import__("pathlib").Path(__file__).parents[1] / "addon" / "Goldfang" / "Tracker.lua").read_text(encoding="utf-8")
    assert 'ns.Print("Also here' not in src and 'ns.Print("While you\'re here' not in src
    assert '"Also here: "' in src                                              # the row is still there (one name, 2026-12-07)


def test_every_objective_in_the_camp_is_listed_with_forevers_count_first_words():
    """2026-11-25 in game, the owner: "why is this quest saying to kill waterseekers but not the other mobs in the same
    area" (Disrupt the Attacks: Water Seekers, Thornweavers and Hunters in the same camps; the step read "Kill 0/8
    Razormane Water Seeker slain", Forever's count-first words taken as the name). "if im going to an area with 5 quests
    in the same place it show me them so I can do them as I can"."""
    camp = [(50.0 + dx, 60.0 + dy) for dx in (-2, 0, 2) for dy in (-2, 0, 2)]
    npcs = {**DB["npcs"],
            50: {"name": "Razormane Water Seeker", "min": 12, "max": 13, "zone": 400, "f": None, "spawns": {400: camp}},
            51: {"name": "Razormane Thornweaver", "min": 12, "max": 13, "zone": 400, "f": None, "spawns": {400: [(x + 1, y) for x, y in camp]}},
            52: {"name": "Razormane Hunter", "min": 12, "max": 13, "zone": 400, "f": None, "spawns": {400: [(x, y + 1) for x, y in camp]}},
            53: {"name": "Razormane Seer", "min": 13, "max": 14, "zone": 400, "f": None, "spawns": {400: [(80.0, 20.0), (81.0, 21.0)]}}}
    quests = {**DB["quests"], 792: _q("Disrupt the Attacks", 13, 10, obj={"n": [50, 51, 52, 53]}, counts={50: 8, 51: 8, 52: 3, 53: 2})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a792 c792 t792"}, quests=quests, npcs=npcs)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + "MOCK.lvl = 13")   # (at its level: not grey)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.log = { { id = 792, title = 'Disrupt the Attacks', complete = false, objs = {
        { text = '1/8 Razormane Water Seeker slain', finished = false },
        { text = '1/8 Razormane Thornweaver slain', finished = false },
        { text = '0/3 Razormane Hunter slain', finished = false },
        { text = '0/2 Razormane Seer slain', finished = false } } } }
      MOCK.px, MOCK.py = 0.47, 0.57""")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    # (the three in the camp, each with its count; the Seers, far off, wait for the arrow to get there)
    assert first.title == ("Kill Razormane Water Seeker · 1/8, Kill Razormane Thornweaver · 1/8, Kill Razormane Hunter · 0/3")
    assert first.sub.startswith("Disrupt the Attacks")
    # (one left: as before, the number to kill first)
    L.execute("for i = 1, 3 do MOCK.log[1].objs[i].finished = true end; MOCK.log[1].objs[1].text = '8/8 Razormane Water Seeker slain'")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Kill Razormane Seer (Disrupt the Attacks) · 0/2"
    assert ns.GuideObjectiveWords(None, "0/8 Razormane Water Seeker slain") == "Kill Razormane Water Seeker · 0/8"


def test_a_quest_whose_mobs_are_all_over_the_zone_is_done_as_you_go_and_finished_last():
    """2026-11-25 in game, the owner: "this quest has raptors few and far between over the whole barrens, other guides
    just has this as a do this if you see them while doing other quests rather than running all over the barrens"."""
    raptors = [(x, y) for x in (10.0, 30.0, 50.0, 70.0, 90.0) for y in (15.0, 45.0, 75.0)]
    camp = [(50.0 + dx, 60.0 + dy) for dx in (-2, 0, 2) for dy in (-2, 0, 2)]
    npcs = {**DB["npcs"],
            60: {"name": "Sunscale Lashtail", "min": 11, "max": 13, "zone": 400, "f": None, "spawns": {400: raptors}},
            61: {"name": "Razormane Hunter", "min": 12, "max": 13, "zone": 400, "f": None, "spawns": {400: camp}}}
    items = {**DB["items"], 62: {"name": "Raptor Head", "n": [60], "o": None}}
    quests = {**DB["quests"], 793: _q("Raptor Thieves", 12, 10, obj={"i": [62]}, counts={62: 12}),
              794: _q("Disrupt the Attacks", 12, 10, obj={"n": [61]}, counts={61: 8})}
    # (the route as built before: the raptors first)
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a793 a794 c793 c794 t794 t793"}, quests=quests,
              npcs=npcs, items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + "MOCK.lvl = 12")   # (at its level: not grey)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert ns.Quest(793).spread and not ns.Quest(794).spread                  # (the flag rides in Quests.lua)
    L.execute("""MOCK.log = {
        { id = 793, title = 'Raptor Thieves', complete = false, objs = { { text = '1/12 Raptor Head', finished = false } } },
        { id = 794, title = 'Disrupt the Attacks', complete = false, objs = { { text = '0/8 Razormane Hunter slain', finished = false } } } }
      MOCK.px, MOCK.py = 0.31, 0.16""")                                       # (right by a raptor's spot)
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first.st.q == 794                                                   # the camp, not the raptors
    go = list((ns.GuideAsYouGo() or {}).values())
    assert [g.q for g in go] == [793] and go[0].text == "Loot Raptor Head · 1/12"
    L.execute("MOCK.px, MOCK.py = 0.20, 0.30"); ns.GuideInvalidate()           # (between their spots: still on)
    assert [g.q for g in (ns.GuideAsYouGo() or {}).values()] == [793]
    # the camp done and handed in: the raptors are what's left, as a step of their own
    L.execute("table.remove(MOCK.log, 2); MOCK.done[794] = true")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 793


def test_a_hand_in_on_the_way_to_a_step_isnt_put_before_a_nearer_hand_in_that_is_the_step():
    # 2026-12-02 in game, the owner by Vrang Wildgore: his Vrang's Game to hand in 190 yards off (the route's next step),
    # sent to the Crossroads first for Fungal Spores, 1,173 yards: it was on the way to the first step that wasn't a
    # hand-in. "just did this quest and now its sending me away instead of handing it in?"
    quests = {**DB["quests"], 777: _q("Vrang's Game", 25, 10, finish=25), 778: _q("Fungal Spores", 25, 10, finish=26)}
    npcs = {**DB["npcs"],
            25: {"name": "Vrang", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(30.0, 50.0)]}},
            26: {"name": "Helbrim", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(70.0, 50.0)]}},
            10: {**DB["npcs"][10], "spawns": {400: [(90.0, 50.0)]}}}          # (Longhorn far east, past Helbrim)
    L, ns = boot_with_steps("z400 t777 t778 a100 c100 t100", quests, npcs)
    L.execute("""MOCK.log = { { id = 777, title = "Vrang's Game", complete = true, objs = {} },
                              { id = 778, title = 'Fungal Spores', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.48, 0.50""")                 # (Vrang 180 yd west; Helbrim 220 east, on the way to Longhorn, 420)
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].title == "Hand in Vrang's Game"


def test_the_target_button_names_the_nearest_mobs_your_quests_need():
    # 2026-12-02 in game, the owner at a Sprung Trap in the Barrens: "Target Southsea Brigand", the pirates by Ratchet for a
    # quest higher in the log, a Savannah Patriarch 23 yards off: "not the correct targets for the guide"
    quests = {**DB["quests"], 801: _q("Southsea Freebooters", 25, 10, obj={"n": [61]}, counts={61: 8}),
              802: _q("Bruised Pride", 25, 10, obj={"n": [62]}, counts={62: 6})}
    npcs = {**DB["npcs"],
            61: {"name": "Southsea Brigand", "min": 25, "max": 26, "zone": 400, "spawns": {400: [(95.0, 95.0)]}},
            62: {"name": "Savannah Patriarch", "min": 25, "max": 26, "zone": 400, "spawns": {400: [(41.0, 45.0)]}}}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests, npcs)
    L.execute("""MOCK.log = { { id = 801, title = 'Southsea Freebooters', complete = false, objs = { { text = 'Southsea Brigand slain: 0/8', finished = false } } },
                              { id = 802, title = 'Bruised Pride', complete = false, objs = { { text = 'Savannah Patriarch slain: 0/6', finished = false } } } }
      MOCK.px, MOCK.py = 0.40, 0.45""")
    ns.GuideInvalidate()
    names = list(ns.GuideTargetNames(None).values())
    assert names == ["Savannah Patriarch"]                    # (the brigands 750 yards off: not from here)


def test_a_name_cant_add_lines_to_a_macro():
    # 2026-12-02, the security review: every name going into a macro is one line, without [ ] or ;
    L, ns = boot_with_steps("z400 a100 c100 t100")
    assert ns.MacroName("Kobold\n/run DoEvil()") == "Kobold /run DoEvil()"
    assert ns.MacroName("A [mod:shift] B; /cast X") == "A mod:shift B /cast X"
    assert len(ns.MacroName("x" * 300)) == 60


def test_gf_why_saves_what_the_guide_was_thinking():
    # 2026-12-02, the owner: the Vrang Wildgore case had to be worked out from the route alone: the quest log isn't kept
    L, ns = boot_with_steps("z400 a100 c100 t100 z400 a101 t101")
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false,
        objs = { { text = 'Kolkar Bandit slain: 3/8', finished = false } } } }
      C_QuestLog = C_QuestLog or {}
      C_QuestLog.IsQuestFlaggedCompleted = function(id) return id == 101 end""")
    ns.GuideInvalidate()
    for _ in range(6):
        L.execute("SlashCmdList.GOLDFANG('why')")
    why = ns.db.why
    assert len(why) == 5                                         # (the last five kept)
    s = why[len(why)]
    assert s.level and s.map and s.log[1].id == 100 and s.log[1].objs[1].text == "Kolkar Bandit slain: 3/8"
    assert s.done == "101" and s.steps[1].title and s.steps[1].k
    assert s.settings is not None and s.path
    assert s.race and s['class'] and s.faction                     # (an "and" kept only the race's name: none)
    assert s.train is not None and s.trainKnown is not None     # (the trainer step's list, and flight paths below)
    L.eval("function(ns) ns.LearnFlight(42) end")(ns)
    L.execute("SlashCmdList.GOLDFANG('why')")
    assert ns.db.why[len(ns.db.why)].travel.fp[42]


def test_a_stop_kept_between_passes_says_its_place_once():
    # 2026-12-23, the advice review: "In The Barrens: stop 1 of 7 · In The Barrens: stop 1 of 7 · You'll come back here
    # later", the inn's step being kept and its words put in front again each pass
    quests = {**DB["quests"], 777: _q("The Adventurer", 25, 10)}
    L, ns = boot_with_steps("z400 a100 c100 a101 c101 t100 t101", quests)
    L.globals().GoldfangNS = ns
    L.execute("""local ns = GoldfangNS
      local kept = { st = { k = 'home', q = 0 }, key = 'home', special = { title = 'Make this inn your home',
        sub = '', where = { area = 400, x = 41.0, y = 46.0, who = 'Innkeeper' }, why = 'a long stretch here' } }
      ns.HomeStep = function() return kept end
      MOCK.log = { { id = 777, title = 'The Adventurer', complete = true, objs = {} } }
      MOCK.px, MOCK.py = 0.445, 0.495""")
    for _ in range(3):
        ns.GuideInvalidate()
        why = next(s.why for s in ns.GuideSteps(3).values() if s.title == "Make this inn your home")
        assert why.count("stop") == 1 and why.endswith("a long stretch here")
