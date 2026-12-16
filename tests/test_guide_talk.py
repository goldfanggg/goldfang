"""Two changes the owner approved on 2026-11-25 ("1/2/3/4/6 are good to go"): accepts and hand-ins at one NPC as one
step ("Accept 3 quests from Gadrin"), and a new character's first questions (the path, dungeon and group quests) in the
Next box instead of the Gold path taken without asking. Since the paths collapsed (2026-11-25), the route and Mount
money first, and the saved paths from before."""
import re

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, _cq
from tests.test_next_box import ROWS, plain

_NPCS = {**DB["npcs"], 12: {"name": "Grunt Gorn", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(60.0, 60.0)]}}}
_QUESTS = {**DB["quests"],
           800: _q("Alpha", 25, 10, obj={"n": [20]}, counts={20: 5}),
           801: _q("Beta", 25, 10, obj={"n": [20]}, counts={20: 5}),
           802: _q("Gamma", 25, 10, obj={"n": [20]}, counts={20: 5}),
           803: _q("Delta", 25, 12, obj={"n": [20]}, counts={20: 5}),
           810: _q("Chain", 25, 10, obj={"n": [20]}, counts={20: 5}, next=811),
           811: _q("Chain", 25, 10, obj={"n": [20]}, counts={20: 5}),
           820: _cq("Warrior One", 25, 10), 821: _cq("Warrior Two", 25, 10)}


def _boot(steps, setup=""):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=_QUESTS, npcs=_NPCS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + setup)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.px, MOCK.py = 0.46, 0.51")   # (at the NPC: the scouts aren't "right here")
    ns.GuideInvalidate()
    return L, ns


def _log(L, *entries):
    """(quest, complete) in your log"""
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = 'q{q}', complete = {'true' if c else 'false'}, "
        f"objs = {{ {{ text = 'Galak Scout slain: {5 if c else 0}/5', finished = {'true' if c else 'false'} }} }} }}"
        for q, c in entries) + "}")


def _first(ns):
    ns.GuideInvalidate()
    return ns.GuideSteps(3)[1]


def _does(g):
    return [(d.k, int(d.q)) for d in g.does.values()] if g.does else None


_ALL = "z400 a800 a801 a802 c800 c801 c802 t800 t801 t802"


# ------------------------------------------------------------------------------------------------ one stop at one NPC

def test_accepts_at_one_npc_are_one_step():
    L, ns = _boot(_ALL)
    g = _first(ns)
    assert g.title == "Accept 3 quests at Cliffwatcher Longhorn"
    assert g.sub == "Alpha, Beta, Gamma · Thousand Needles 45.7, 50.7"           # the names on the sub line
    assert sorted(g.quests.values()) == [800, 801, 802]
    assert _does(g) == [("a", 800), ("a", 801), ("a", 802)]
    assert g.where.who == "Cliffwatcher Longhorn"                                 # the arrow and the pin: the NPC, once


def test_each_finishes_on_its_own_and_the_step_stays_until_all_are_done():
    L, ns = _boot(_ALL)
    _log(L, (800, False))
    g = _first(ns)
    assert g.title == "Accept 2 quests at Cliffwatcher Longhorn" and _does(g) == [("a", 801), ("a", 802)]
    _log(L, (800, False), (801, False))
    g = _first(ns)
    assert g.title == "Accept Gamma" and g.does is None                           # one left: the step as it was


def test_hand_ins_at_one_npc_are_one_step():
    L, ns = _boot(_ALL)
    _log(L, (800, True), (801, True), (802, False))
    g = _first(ns)
    assert g.title == "Hand in 2 quests at Cliffwatcher Longhorn"
    assert g.sub.startswith("Alpha, Beta · ")                                       # (the route's order)
    assert _does(g) == [("t", 800), ("t", 801)]


def test_hand_ins_and_accepts_together_hand_ins_first():
    L, ns = _boot(_ALL)
    _log(L, (800, True))
    g = _first(ns)
    assert g.title == "Hand in and accept at Cliffwatcher Longhorn"
    assert g.sub.startswith("hand in Alpha · accept Beta, Gamma")
    assert _does(g) == [("t", 800), ("a", 801), ("a", 802)]


def test_a_hand_in_that_opens_the_next_part_there_takes_it_too():
    L, ns = _boot("z400 a810 c810 t810 a811 c811 t811")
    _log(L, (810, True))
    g = _first(ns)
    assert g.title == "Hand in and accept at Cliffwatcher Longhorn"
    assert g.sub.startswith("hand in Chain (part 1) · accept Chain (part 2)")
    assert _does(g) == [("t", 810), ("a", 811)]                                   # the game's order
    # handed in: part 2's accept on its own
    L.execute("MOCK.log = {}; MOCK.done[810] = true")
    g = _first(ns)
    assert g.title == "Accept Chain (part 2)" and g.does is None


def test_only_steps_one_after_another_at_the_same_npc():
    L, ns = _boot("z400 a800 a803 a801 c800 c803 c801")
    titles = [g.title for g in ns.GuideSteps(3).values()]
    assert titles == ["Accept Alpha", "Accept Delta", "Accept Beta"]


def test_class_quests_stay_steps_of_their_own():
    L, ns = _boot("z400 k1 a820 a821")
    g = _first(ns)
    assert g.title in ("Accept Warrior One", "Accept Warrior Two") and g.does is None


def test_skipping_the_stop_skips_each_of_its_quests():
    L, ns = _boot(_ALL)
    ns.GuideSkip()
    skipped = L.eval("(function() local t = {} for q in pairs(GoldfangDB.guideSkip[next(GoldfangDB.guideSkip)]) do t[#t + 1] = q end "
                     "table.sort(t) return table.concat(t, ',') end)()")
    assert skipped == "800,801,802"
    assert not any(q in (800, 801, 802) for g in ns.GuideSteps(3).values() for q in g.quests.values())


def test_the_party_note_counts_each_hand_in_of_the_stop():
    L, ns = _boot(_ALL, setup="IsInGroup = function() return true end; IsInRaid = function() return false end")
    _log(L, (800, True), (801, True))
    L.execute("GoldfangDB.settings.partySync = true")
    ns.party.Ayla = L.eval("{ level = 25, title = '', log = { [801] = false } }")   # still on Beta
    g = _first(ns)
    assert "Ayla is still on it" in g.why


def test_the_next_box_and_today_show_the_stop():
    L, ns = _boot(_ALL)
    ns.SetGuidePath("levelling")                                                   # (no route question here)
    ns.GuideInvalidate()
    ns.RefreshTracker()
    rows = [plain(r.title) for r in L.execute(ROWS).values()]
    assert any(r.startswith("Accept 3 quests at Cliffwatcher Longhorn\nAlpha · accept") for r in rows)   # (a line a quest)
    today = [r.title for r in ns.GuideTodayRows().values() if r.title]
    assert "Accept 3 quests at Cliffwatcher Longhorn" in today


# ------------------------------------------------------------------------------------------------ first questions
# (2026-11-25, the owner: "collapse the paths as you described": "Levelling or Completionist?", then "Help with mount
# money?", then the dungeon and group questions)

def _ask(ns):
    a = ns.GuideFirstAsk()
    return a and (a.kind, a.title, [(x.text, x.hint) for x in a.answers.values()])


def test_a_new_character_is_asked_the_route_then_mount_money_and_dungeons_and_groups_as_they_come():
    L, ns = _boot(_ALL)
    kind, title, answers = _ask(ns)
    # (the names the player sees, 2026-12-07, the owner; the keys "levelling" and "all" as they were)
    assert (kind, title) == ("path", "Which route?")
    assert answers == [("Fastest", "the best quests for your time, to 60"),
                       ("Every quest", "zone by zone, and it keeps going after 60")]
    # until then: Levelling, and Mount money on (2026-12-14, the owner: "make Mount money on by default")
    assert ns.GuidePath() == "levelling" and ns.MountMoney()
    assert _first(ns).title.startswith("Accept") and _first(ns).title.endswith(" at Cliffwatcher Longhorn")
    assert ns.GuideFirstAnswer("levelling") and ns.GuidePath() == "levelling"
    kind, title, answers = _ask(ns)
    assert (kind, title) == ("money", "Help with mount money?")
    assert [a for a, _ in answers] == ["Yes", "No"] and "behind for your mounts" in answers[0][1]
    assert ns.GuideFirstAnswer("yes") and ns.MountMoney()
    # (dungeon and group quests: not asked here since 2026-12-15, the engagement review; the box asks when the first
    # dungeon quest comes up, and each group quest as you come to it)
    assert ns.GuideFirstAsk() is None
    assert L.eval("GoldfangDB.settings.dungeonQuests") is None and L.eval("GoldfangDB.settings.groupQuests") is None
    # asked once: not again, whatever changes after
    L.execute("GoldfangDB.settings.dungeonQuests = nil")
    assert ns.GuideFirstAsk() is None


def test_completionist_and_no_mount_money():
    L, ns = _boot(_ALL)
    assert ns.GuideFirstAnswer("completionist") and ns.GuidePath() == "all"
    assert _ask(ns)[0] == "money"
    assert ns.GuideFirstAnswer("no") and not ns.MountMoney()
    assert ns.GuideFirstAsk() is None


def test_the_question_says_so_in_chat_once():
    L, ns = _boot(_ALL)
    L.execute("GoldfangDB.guideSetup = nil")                                   # (a first look)
    printed = []
    ns.Print = lambda s: printed.append(str(s))
    ns.GuideFirstAsk(); ns.GuideFirstAsk()
    assert len([p for p in printed if "a few quick questions are waiting in the guide box" in p]) == 1


def test_a_character_with_a_route_and_mount_money_saved_is_not_asked():
    L, ns = _boot(_ALL)
    L.execute("GoldfangDB.guideSetup = nil")                                   # (saved before its first look)
    me = ns.PlayerName()
    L.execute(f"GoldfangDB.guidePath = {{ ['{me}'] = 'leveling' }}; GoldfangDB.guideMoney = {{ ['{me}'] = false }}")
    assert ns.GuideFirstAsk() is None
    assert L.eval("GoldfangDB.settings.dungeonQuests") is None                      # (and not asked the rest)
    assert ns.GuideFirstAsk() is None


def test_answers_for_all_characters_are_not_asked_again():
    L, ns = _boot(_ALL)
    L.execute("GoldfangDB.settings.dungeonQuests = false; GoldfangDB.settings.groupQuests = true")
    assert _ask(ns)[0] == "path"
    ns.SetGuidePath("all")                                                         # /gf path, Settings: an answer too
    assert _ask(ns)[0] == "money"
    L.execute("SlashCmdList.GOLDFANG('money off')")                                # /gf money: an answer too
    assert ns.GuideFirstAsk() is None


def test_levelling_chosen_is_kept_as_chosen():
    L, ns = _boot(_ALL)
    ns.SetGuidePath("levelling")
    me = ns.PlayerName()
    assert L.globals().GoldfangDB.guidePath[me] == "levelling"
    assert _ask(ns)[0] == "money"                                                  # (the route answered: on to the next)


def test_the_next_box_and_today_ask_it_first_with_its_answers_as_buttons():
    # (the box's one question row, Tracker.lua's ns.NextQuestion, as for any of the guide's questions: 2026-11-25)
    L, ns = _boot(_ALL)
    q = ns.NextQuestion()
    assert q.title == "Which route?"
    assert [a.text for a in q.answers.values()] == ["Fastest", "Every quest"]
    assert "Fastest: the best quests for your time" in q.sub                         # what each means, on hover
    q.answers[2].onClick()
    assert ns.GuidePath() == "all"
    q = ns.NextQuestion()
    assert q.title == "Help with mount money?" and [a.text for a in q.answers.values()] == ["Yes", "No"]
    q.answers[1].onClick()
    assert ns.MountMoney()
    q = ns.NextQuestion()
    assert q is None or q.title != "Dungeon quests?"


def test_the_guide_off_asks_nothing():
    L, ns = _boot(_ALL)
    L.execute("GoldfangDB.settings.guide = false")
    assert ns.GuideFirstAsk() is None
    L.execute("GoldfangDB.settings.guide = true")
    assert _ask(ns)[0] == "path"                                                    # (asked when it's on)


# ------------------------------------------------------------------------------------------------ the old paths

def _saved(L, me, path, setup=True, money=None):
    L.execute(f"GoldfangDB.guidePath = {{ ['{me}'] = '{path}', ['Other Char'] = 'gold' }}; GoldfangDB.guidePathV = nil")
    L.execute("GoldfangDB.guideSetup = { " + (f"['{me}'] = true" if setup else "") + " }")
    if money is not None:
        L.execute(f"GoldfangDB.guideMoney = {{ ['{me}'] = {'true' if money else 'false'} }}")


def test_saved_paths_from_before_become_a_route_and_mount_money():
    # Fast: Levelling, Mount money off; Gold and Balanced: Levelling, on; the completionist's stays, Mount money unasked
    for old, route, money in (("fast", "levelling", False), ("gold", "levelling", True),
                              ("balanced", "levelling", True), ("all", "all", None)):
        L, ns = _boot(_ALL)
        me = ns.PlayerName()
        _saved(L, me, old)
        assert ns.GuidePath() == route
        assert L.eval(f"GoldfangDB.guideMoney and GoldfangDB.guideMoney['{me}']") == money
        assert L.eval("GoldfangDB.guidePath['Other Char']") == "levelling"         # (every character, once)
        assert L.eval("GoldfangDB.guideMoney['Other Char']") is True
        assert L.eval("GoldfangDB.guidePathV") == 2


def test_characters_asked_before_are_asked_only_mount_money_if_never_answered():
    L, ns = _boot(_ALL)
    me = ns.PlayerName()
    _saved(L, me, "gold")                                                           # answered: Mount money on
    assert ns.GuideFirstAsk() is None and ns.MountMoney()
    L, ns = _boot(_ALL)
    _saved(L, me, "all")                                                            # a completionist: never answered
    assert _ask(ns)[0] == "money"
    assert ns.GuideFirstAnswer("yes") and ns.MountMoney()
    assert ns.GuideFirstAsk() is None                                               # (not the dungeon questions)
    assert L.eval("GoldfangDB.settings.dungeonQuests") is None
    L, ns = _boot(_ALL)
    _saved(L, me, "all", setup=False)                                               # saved, never looked at
    assert _ask(ns)[0] == "money"
    ns.SetMountMoney(False)
    assert ns.GuideFirstAsk() is None
    L, ns = _boot(_ALL)
    _saved(L, me, "all", money=True)                                                # answered since: not asked
    assert ns.GuideFirstAsk() is None and ns.MountMoney()


def test_gf_path_takes_the_old_names():
    L, ns = _boot(_ALL)
    for word, route, money in (("gold", "levelling", True), ("fast", "levelling", False),
                               ("completionist", "all", False), ("balanced", "levelling", True),
                               ("levelling", "levelling", True)):
        L.execute(f"SlashCmdList.GOLDFANG('path {word}')")
        assert ns.GuidePath() == route and ns.MountMoney() == money, word
    L.execute("SlashCmdList.GOLDFANG('money off')")
    assert not ns.MountMoney()
    L.execute("SlashCmdList.GOLDFANG('money on')")
    assert ns.MountMoney()
    L.execute("SlashCmdList.GOLDFANG('money')")                                    # (a toggle)
    assert not ns.MountMoney()


# ------------------------------------------------------------------------------------------------ Mount money's quests

_MONEY = {**_QUESTS, 900: _q("Rich Pickings", 58, 10, obj={"n": [20]}, counts={20: 5})}


def _boot_money(level):
    db = dict(DB, maps={400: 1441, 17: 1413}, quests=_MONEY, npcs=_NPCS,
              steps={"H": "z400 a800 c800 t800", "H.money": "z400 a900 c900 t900", "H.all": "z400 a800 c800 t800 a900 c900 t900"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + f"MOCK.lvl = {level}")
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.GuideInvalidate()
    return L, ns


def test_mount_money_adds_the_quests_after_60_to_the_levelling_route():
    L, ns = _boot_money(60)
    ns.SetGuidePath("levelling")
    ns.SetMountMoney(False)
    assert not ns.GuideHas(900) and not ns.GuideOn()                               # off: done at 60, none of them
    ns.SetMountMoney(True)
    assert ns.GuideHas(900) and ns.GuideOn()                                       # on: they're on the route
    assert any(900 in [q for q in g.quests.values()] if g.quests else g.st.q == 900 for g in ns.GuideSteps(3).values())
    ns.SetGuidePath("all")                                                         # (the completionist's has them)
    assert ns.GuideHas(900) and ns.GuideOn()
    ns.SetMountMoney(False)
    assert ns.GuideHas(900) and ns.GuideOn()


def test_a_stop_with_many_quests_names_three_and_says_how_many_more():
    # 2026-11-27, every text of a play-through: "Accept 14 quests from Field Captain Arunnel" had all 14 names under it
    L, ns = _boot("z400 a800 a801 a802 a810 a100 c800 t800")
    g = ns.GuideSteps(1)[1]
    assert g.title == "Accept 5 quests at Cliffwatcher Longhorn"
    assert g.sub.startswith("Alpha, Beta, Gamma +2 more")
    # four or fewer: all of them
    L, ns = _boot("z400 a800 a801 a802 a810 c800 t800")
    assert ns.GuideSteps(1)[1].sub.startswith("Alpha, Beta, Gamma, Chain")


def test_mount_money_is_on_until_turned_off_but_not_for_a_bank_character():
    """2026-12-14, the owner: "make Mount money on by default"; a bank character has no mount to save for"""
    L, ns = _boot(_ALL)
    assert ns.MountMoneySaved() is None and ns.MountMoney()
    assert ns.SetMountMoney(False) and not ns.MountMoney()
    assert ns.SetMountMoney(True) and ns.MountMoney()
    L, ns = _boot(_ALL)
    L.execute("local ns = ...; GoldfangDB.roles = { [ns.PlayerName()] = 'bank' }", ns)
    assert ns.MountMoneySaved() is None and not ns.MountMoney()
