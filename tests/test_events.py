"""World events (2026-11-22, the owner on event quests: "listed as separate guides that you can select that opens a new
tab, something similar maybe?"): event quests leave the Quests lists and the levelling guide; Details > Events lists
each event with when it usually runs and its quests, and following one has the guide take you through them."""
from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, _q
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import classicdb as C
from wowgold import events as EV
from wowgold import guide as G
from wowgold import questdb as QD

VEIL, HALLOW, LUNAR = 8, 7, 1


def test_a_quest_gets_its_event_from_classic_its_category_its_name_or_its_chain():
    quests = {1: {"name": "Treats for Great-father Winter", "zone": -22},
              2: {"name": "Stolen Winter Veil Treats", "zone": -22},            # Forever's own copy of 3
              3: {"name": "Stolen Winter Veil Treats", "zone": -22},
              4: {"name": "Morndeep the Elder", "zone": -366},                  # the Lunar Festival's own category
              5: {"name": "The Hero of the Day", "zone": -22, "pre": [1]},      # comes after an event quest
              6: {"name": "Friend of the Library", "zone": -284},               # Special, but no event
              7: {"name": "Stolen Winter Veil Treats", "zone": 400},            # a zone's quest of the same name: left
              8353: {"name": "Chicken Clucking for a Mint", "zone": -22},       # on no Classic event list (KNOWN)
              9: {"name": "Gift Giving", "zone": 400}}                          # a zone's, on Classic's list
    classic = {1: {"Feast of Winter Veil"}, 3: {"Winter Veil: Gifts"}, 9: {"Love is in the Air"},
               4: {"Nights"}}                                                   # not an event with quests: the category wins
    out = EV.classify(quests, classic)
    assert out == {1: VEIL, 2: VEIL, 3: VEIL, 4: LUNAR, 5: VEIL, 8353: HALLOW, 9: 2}
    assert EV.of_classic("AQ War Effort Phase 1 Item collection") == 12 and EV.of_classic("DayTime 7AM to 8PM") is None


def test_the_classic_import_reads_the_events_quest_lists_and_givers_that_only_stand_during_one():
    data = {
        "game_event": [["2", "Feast of Winter Veil"], ["12", "Hallow's End"]],
        "game_event_quest": [["100", "2"]],
        "creature": [["1", "500"], ["2", "501"], ["3", "501"]],                 # 501 stands all year too (guid 3)
        "game_event_creature": [["1", "2"], ["2", "12"], ["3", "-12"]],         # (-12: removed during it, not added)
        "creature_questrelation": [["500", "200"], ["501", "201"]],
        "gameobject": [["9", "700"]], "game_event_gameobject": [["9", "2"]], "gameobject_questrelation": [["700", "202"]],
    }
    cols = {"game_event": ["entry", "description"], "game_event_quest": ["quest", "event"], "creature": ["guid", "id"],
            "game_event_creature": ["guid", "event"], "creature_questrelation": ["id", "quest"], "gameobject": ["guid", "id"],
            "game_event_gameobject": ["guid", "event"], "gameobject_questrelation": ["id", "quest"]}
    assert C.quest_events(data, cols) == {(100, "Feast of Winter Veil"), (200, "Feast of Winter Veil"), (202, "Feast of Winter Veil")}


def event_db():
    quests = {**DB["quests"],
              300: _q("Great-father Winter is Here!", 60, 10, obj={}, ev=VEIL, req=1),
              301: _q("Treats for Great-father Winter", 60, 10, obj={"i": [30]}, ev=VEIL, req=10, pre=[300]),
              302: _q("A Gaily Wrapped Present", 20, None, ev=VEIL),                       # begun by an item: no accept
              303: _q("Stormwind's Treats", 60, 12, ev=VEIL),                               # the Alliance's giver
              304: _q("Smokywood Pastures' Turn-in", 60, 10, ev=VEIL, repeat=True),
              305: _q("Elder Bellowrage", 60, 10, ev=LUNAR, req=1),
              306: _q("Rare Fish - Brownell's Blue Striped Racer", 35, 10, ev=10, repeat=True)}
    quests[302]["start"] = {"i": [40]}
    npcs = {**DB["npcs"], 12: {"name": "Wulmort Jinglepocket", "min": 30, "max": 30, "zone": 1519, "f": "A", "spawns": {1519: [(60.0, 70.0)]}}}
    return dict(DB, quests=quests, npcs=npcs, zones={**DB["zones"], 1519: "Stormwind City"})


def test_an_events_guide_walks_its_quests_for_your_side_and_lists_repeatables_apart():
    db = event_db()
    steps = G.event_guides(db, "H")
    s = steps[VEIL]
    assert "a303" not in s and "t303" not in s                       # the Alliance's
    assert s.index("a300") < s.index("a301") and s.index("c301") < s.index("t301")
    assert "a302" not in s and "t302" in s                           # begun by an item: nothing to walk to
    assert s[-1] == "r304" and "a304" not in s                       # a repeatable turn-in: listed, not walked
    assert "t303" in G.event_guides(db, "A")[VEIL]
    assert steps[LUNAR] == ["a305", "t305"] and steps[10] == ["r306"]
    # and the levelling guide's own pool and route leave them all out
    assert not set(G.guide_quests(db, "H")) & {300, 301, 302, 303, 304, 305}
    rows = QD.route_legs({300: dict(db["quests"][300], zone=400, gv=10, gx=10)}, db["npcs"], "H")
    assert not any(300 in leg["quests"] for leg in rows)


EV_SETUP = SETUP + """
MOCK.today = '1220'
date = function(f, t) if f == '%m%d' then return MOCK.today end return os.date(f, t) end
"""


def boot(level=26, cal=None):
    db = dict(event_db(), maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    db["events"] = {"H": G.event_guides(db, "H"), "A": G.event_guides(db, "A")}
    L, ns = load_addon(DATA, setup=OPP_SETUP + EV_SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    if cal:
        L.execute("""C_DateAndTime = { GetCurrentCalendarTime = function() return { year = 2026, month = 12, monthDay = 20 } end }
          C_Calendar = { GetMonthInfo = function() return { year = 2026, month = 12 } end,
            GetNumDayEvents = function(off, day) return off == 0 and day == 20 and 1 or 0 end,
            GetDayEvent = function() return { calendarType = 'HOLIDAY', title = '%s' } end }""" % cal)
    L.execute(f"MOCK.lvl = {level}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_event_quests_leave_the_quests_lists_but_search_still_finds_them():
    L, ns = boot()
    here, other = ns.AvailableQuests(26, "Thousand Needles", True)
    ids = {q.id for q in list(here.values()) + list(other.values())}
    assert 100 in ids and not ids & {300, 302, 305}
    assert 300 in list(ns.QuestSearch("great-father").quests.values())
    assert ns.Quest(300).ev == VEIL and ns.EventName(VEIL) == "Feast of Winter Veil"


def test_details_events_lists_each_event_with_its_dates_and_quests():
    L, ns = boot()
    items = list(ns.EventItems().values())
    veil = next(i for i in items if i.title == "Feast of Winter Veil")
    assert veil.sub.startswith("usually December 15 to January 2 · 3 quests") and "1 repeatable turn-in" in veil.sub
    assert veil.pill == "around now"                                  # December 20: its usual dates (no calendar)
    fish = next(i for i in items if i.title == "Stranglethorn Fishing Extravaganza")
    assert fish.sub == "usually Sundays, 2 to 4 pm · 1 repeatable turn-in"     # not "0 quests · ..." (2026-11-22 in game)
    lunar = next(i for i in items if i.title == "Lunar Festival")
    assert lunar.pill is None                                         # no fixed dates: never "around now"
    veil.onClick()
    items = list(ns.EventItems().values())
    titles = [i.title for i in items]
    assert "Follow the Feast of Winter Veil guide" in titles
    assert "[60] Great-father Winter is Here!" in titles and "[60] Stormwind's Treats" not in titles
    present = next(i for i in items if i.title == "[60] Treats for Great-father Winter")
    assert present.pill is None and "Cliffwatcher Longhorn" in present.sub
    present.onClick()
    detail = list(ns.EventItems().values())
    assert detail[0].header == "Treats for Great-father Winter" and "Feast of Winter Veil" in detail[0].note
    detail[1].onClick()                                               # < Back: to the events, not the Quests tab
    assert any(i.title == "Follow the Feast of Winter Veil guide" for i in ns.EventItems().values())


def test_following_an_event_puts_its_quests_first_and_works_at_60():
    L, ns = boot(level=60)
    ns.SetGuidePath("levelling"); ns.SetMountMoney(False)             # (Mount money carries on after 60, 2026-11-25)
    assert not ns.GuideOn()                                           # at 60 the levelling guide is done...
    ns.EventCommand("winter veil")
    assert ns.EventPlanned().name == "Feast of Winter Veil" and ns.GuideOn()   # ...but an event's carries on
    first = ns.GuideSteps(3)[1]
    assert first.title.startswith("Accept Great-father Winter is Here!") and first.why.startswith("your Feast of Winter Veil guide")
    L.execute("MOCK.lvl = 26")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 300                                          # filed at 60, taken from 1: not "too high"
    ns.EventCommand("stop")
    assert ns.EventPlanned() is None
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].st.q == 100


def test_the_games_calendar_says_when_one_is_on_and_the_next_box_says_so():
    L, ns = boot(cal="Feast of Winter Veil")
    e, now = ns.EventAdvice()
    assert e.name == "Feast of Winter Veil" and now == "on"
    assert next(i for i in ns.EventItems().values() if i.title == "Feast of Winter Veil").pill == "on now"
    L.execute("MOCK.today = '0301'")
    assert ns.EventAdvice()[1] == "on"                                # the calendar's word over the usual dates
    L, ns = boot()
    L.execute("MOCK.today = '0301'")
    adv = ns.EventAdvice()
    assert (adv[0] if isinstance(adv, tuple) else adv) is None        # no calendar, not its dates: nothing
