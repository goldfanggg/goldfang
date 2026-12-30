"""Group quests are asked about before the guide sends you to them (2026-12-28 in game, the owner, sent into a cave for The
Giant in the Den, which an item starts and whose mob has to be called: "been in the cave for ages, where's this mob?")."""
from tests.test_addon_lua import load_addon
from tests.test_guide import DATA, DB, OPP_SETUP, SETUP, asked, boot_with_steps
from wowgold import questdb as QD

GIANT, MALLET, WRISTS = 92707, 216483, 31


def _giant():
    quests = {**DB["quests"], GIANT: {"name": "The Giant in the Den", "lvl": 25, "req": 20, "zone": 400, "next": None, "grp": 2,
                                      "start": {"n": [], "o": [], "i": [WRISTS]}, "finish": {"n": [10], "o": [], "i": []},
                                      "obj": {"i": [WRISTS]}, "counts": {WRISTS: 1}, "xp": 1500, "pre": None, "pre1": None}}
    items = {**DB["items"], WRISTS: {"name": "Goliath's Wristguards", "n": [20], "o": None}}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": f"z400 c{GIANT} t{GIANT} a100 c100 t100"}, quests=quests, items=items,
              notes={GIANT: "It only comes when you ring the gong."})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    ns.GuideInvalidate()
    return L, ns


def first(ns):
    ns.GuideInvalidate()
    return ns.GuideSteps(1)[1]


def test_a_mob_you_have_to_call_is_off_the_route_until_you_can_call_it():
    L, ns = _giant()
    assert first(ns).st.q == 100 and ns.GuideGroupAsk() is None                  # no mallet: nothing of it, and not asked
    L.execute(f"MOCK.counts[{MALLET}] = 1; MOCK.fire('BAG_UPDATE_DELAYED')")
    g = first(ns)
    assert g.st.q == GIANT and g.title.startswith("Use the ") and "appears" in g.title
    ask = ns.GuideGroupAsk()
    assert ask.q == GIANT and "gong" in ask.note and not ask.inLog
    q = ns.NextQuestion()
    assert q.title == "The Giant in the Den: a group quest. Do it?" and "ring the gong" in q.sub
    q.answers[1].onClick()                                                       # yes: the step stays, no more asking
    assert first(ns).st.q == GIANT and ns.GuideGroupAsk() is None
    L.execute(f"MOCK.counts[{MALLET}] = nil")                                    # used up, no wristguards: gone again
    assert first(ns).st.q == 100


def test_no_leaves_an_item_started_group_quest_out():
    L, ns = _giant()
    L.execute(f"MOCK.counts[{MALLET}] = 1")
    first(ns)
    assert ns.GuideGroupChoice(False) and first(ns).st.q == 100
    L.execute("GoldfangDB.groupChoice = nil; GoldfangDB.settings.groupQuests = false")
    assert first(ns).st.q == 100                                                 # Group quests off: never


def test_a_group_quest_already_in_your_log_is_asked_about_at_its_objectives():
    quests = {**DB["quests"], 100: dict(DB["quests"][100], grp=3)}
    L, ns = boot_with_steps("z400 a100 c100 t100 a103 t103", quests)
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = { { text = 'Galak Scout slain: 0/12', done = false } } } }")
    g = first(ns)
    assert g.st.k == "c" and g.st.q == 100
    ask = ns.GuideGroupAsk()
    assert ask.q == 100 and ask.inLog and "you can abandon it" in ns.NextQuestion().sub
    assert ns.GuideGroupChoice(False)
    g = first(ns)
    assert g is None or g.st.q != 100
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].done = true")    # done anyway: its hand-in still comes
    g = first(ns)
    assert g.st.k == "t" and g.st.q == 100
