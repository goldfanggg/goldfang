"""Quests carried (2026-12-05 in game, the owner, a level 20 Tauren warrior with 33 quests in his log: "I have a lot of
quest items stacking... I feel like I've been picking up a lot of quests and either not doing them or not handing them
in"; "maybe something else we need to monitor"). The mechanisms found, each a rule for every quest like it:
  - a quest whose objective is a place (the data's trigger: Winterhoof Cleansing's well, an area to explore, where an
    escort ends) had its accept and hand-in on the route and no step between: its hand-in waited for an objective
    nothing sent you to. Now ns.qdb.trig has the place and the guide gives it an objectives step there
  - a finished quest's hand-in in the town by you on another map (Undercity from the zeppelin tower) waited for the
    route's own visit, 30 levels on: now it comes first when it's near and on the way (HANDIN_TOWN)
  - a quest in your log that turned gray while it still paid 60-80% of its XP was left and offered for dropping, its
    objectives on the map you were on (LOW_PAYS)
  - a quest you skipped sat in the log: the cleanup offers to drop it
and /gf check's quest log lines (ns.QuestLogReport) and the play-through's carry measure (tools/playthrough.py Carry).
A level 26 Orc warrior in Thousand Needles at 40, 45; the test world is 1000 x 1000 yards a map, every map on one plane."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, _q, asked, boot_with_steps
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tools import playthrough as PT
from wowgold import questdb as QD

# Cleanse the Well: no mob, object or item, its objective a place (the well at 70, 20); Message to Thork: done in Thousand
# Needles, handed in to Thork in area 17 (51.5, 30.9: ~180 yards from you on the test world's one plane; a town map there);
# Fresh Gray (19, gray at 26 but 7 under: 60% of its XP) and Old Gray (18: 40%), their mobs the Grimtotem Spy at 15, 30
_QUESTS = {**DB["quests"],
           910: _q("Cleanse the Well", 25, 10),
           911: _q("Message to Thork", 25, 10, finish=11),
           912: _q("Fresh Gray", 19, 10, obj={"n": [21]}, counts={21: 1}),
           913: _q("Old Gray", 18, 10, obj={"n": [21]}, counts={21: 1})}


def _boot(steps, trig=None, town=False):
    db = dict(DB, maps={400: 1441, 17: 1458 if town else 1413}, steps={"H": steps}, quests=_QUESTS, trig=trig or {})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def _log(L, *entries):
    """entries: (quest, complete, objective text)"""
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = 'q{q}', complete = {'true' if c else 'false'}, "
        f"objs = {{ {{ text = '{t}', finished = {'true' if c else 'false'} }} }} }}" for q, c, t in entries) + "}")


def _steps(ns):
    ns.GuideInvalidate()
    return [(str(s.st.k), int(s.st.q or 0)) for s in ns.GuideSteps(8).values()]


def _drops(ns):
    return {int(u.e.id): u.why for u in (ns.GuideUnneeded() or {}).values()}


# ---------------------------------------------------------------- a place objective (the data's trigger)

def test_the_trigger_place_is_read_from_the_data_and_none_inside_a_dungeon():
    assert QD._trigger_place(["Cleanse the Winterhoof Water Well", {215: [[51.76, 68.43]]}]) == (215, 51.8, 68.4)
    assert QD._trigger_place(["Help Willix escape", {491: [[-1, -1]]}]) is None        # (inside: the data's -1, -1)
    assert QD._trigger_place(None) is None and QD._trigger_place(["text only"]) is None
    text = QD.render(dict(DB, maps={400: 1441}, steps={"H": ""}, trig={910: (400, 70.0, 20.0)}), 0)
    core, guide = QD.split_text(text)
    assert 'ns.qdb.trig = {[910]="400,70,20"}' in guide and "ns.qdb.trig" not in core   # (the guide's file)


def test_a_place_objective_gets_its_own_step_between_accept_and_hand_in():
    L, ns = _boot("z400 a910 t910", trig={910: (400, 70.0, 20.0)})
    assert _steps(ns)[0] == ("a", 910)
    _log(L, (910, False, "Cleanse the Well"))
    ns.GuideInvalidate()
    s = ns.GuideSteps(8)[1]
    assert (str(s.st.k), int(s.st.q)) == ("c", 910)
    assert (round(float(s.where.x)), round(float(s.where.y))) == (70, 20)               # (at the place, not the giver)
    assert "Cleanse the Well" in str(s.title)
    _log(L, (910, True, "Cleanse the Well"))
    assert _steps(ns)[0] == ("t", 910)


def test_without_the_place_it_was_left_with_nothing_to_send_you_to():
    # (the data as it was: the hand-in waits for the objective, and no step at all)
    L, ns = _boot("z400 a910 t910")
    _log(L, (910, False, "Cleanse the Well"))
    assert ("c", 910) not in _steps(ns) and ("t", 910) not in _steps(ns)


# ---------------------------------------------------------------- a hand-in in the town by you, on another map

def test_a_finished_quests_hand_in_in_the_town_by_you_on_another_map_comes_first():
    L, ns = _boot("z400 a911 c911 a100 c100 t100 z17 t911", town=True)   # (the Barrens as a town: Undercity's map)
    _log(L, (911, True, "done"))
    assert _steps(ns)[0] == ("t", 911)                                                   # (~180 yd, another map)
    L.execute("MOCK.px, MOCK.py = 0.05, 0.95")                                           # (~790 yd off: the route's turn)
    assert _steps(ns)[0] != ("t", 911)
    ns.GuideHandinTune(0)                                                                # (the rule off: as before)
    L.execute("MOCK.px, MOCK.py = 0.40, 0.45")
    assert _steps(ns)[0] != ("t", 911)
    ns.GuideHandinTune(700, 1400)


# ---------------------------------------------------------------- gray in your log, and skipped

def test_a_quest_gone_gray_that_still_pays_well_is_still_routed_on_this_map():
    L, ns = _boot("z400 a912 c912 t912 a913 c913 t913 a100 c100 t100")
    _log(L, (912, False, "Grimtotem Spy slain: 0/1"), (913, False, "Grimtotem Spy slain: 0/1"))
    steps = _steps(ns)
    assert ("c", 912) in steps and ("c", 913) not in steps        # (7 under: 60% of its XP; 8 under: 40%)
    drops = _drops(ns)
    assert 912 not in drops and drops[913] == "over-leveled: gray now, the Fastest route won't do it"


def test_a_quest_you_skipped_is_offered_for_dropping():
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, "
              "objs = { { text = 'Galak Scout slain: 3/12', finished = false } } } }")
    assert 100 not in _drops(ns)
    ns.GuideInvalidate()
    ns.GuideSkip()
    assert _drops(ns)[100] == "you skipped it: the guide won't send you to it"


# ---------------------------------------------------------------- a camp's quests together

def test_a_quest_on_the_same_mobs_is_taken_before_the_camp_and_done_with_it():
    # Spy Hunt and More Spies both kill the Grimtotem Spy (15, 30), More Spies taken after Spy Hunt's camp on the route
    # (as Tribes at War after Consumed by Hatred's tusks); Spies Later is on the same mobs, its objectives over you
    quests = {**_QUESTS, 914: _q("Spy Hunt", 25, 10, obj={"n": [21]}, counts={21: 4}),
              915: _q("More Spies", 26, 10, obj={"n": [21]}, counts={21: 6}),
              916: _q("Spies Later", 30, 10, obj={"n": [21]}, counts={21: 6})}
    db = dict(DB, maps={400: 1441, 17: 1413}, quests=quests,
              steps={"H": "z400 a914 c914 t914 a916 c916 t916 a915 c915 t915 a100 c100 t100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    _log(L, (914, False, "Grimtotem Spy slain: 0/4"))
    steps = _steps(ns)
    assert steps.index(("a", 915)) < steps.index(("c", 914))       # (taken first: its giver's on the way)
    assert ("a", 916) not in steps[:steps.index(("c", 914))]       # (its kills wait for level 28: not pulled)
    _log(L, (914, False, "Grimtotem Spy slain: 0/4"), (915, False, "Grimtotem Spy slain: 0/6"))
    ns.GuideInvalidate()
    first = [s for s in ns.GuideSteps(8).values() if str(s.st.k) == "c"][0]
    assert sorted(int(q) for q in first.quests.values()) == [914, 915]   # (one step: the camp's quests together)


# ---------------------------------------------------------------- /gf check

def test_the_check_lists_quests_done_carried_long_and_quest_items_left_over():
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101")
    L.execute("""MOCK.log = {
      { id = 100, title = 'Pacify the Centaur', complete = true, objs = { { text = 'Galak Scout slain: 12/12', finished = true } } },
      { id = 101, title = 'Grimtotem Spying', complete = false, objs = { { text = 'Grimtotem Note: 0/1', finished = false } } } }
    MOCK.counts[30], MOCK.counts[777] = 1, 3
    MOCK.questItems = { [30] = true, [777] = true }
    C_Container.GetContainerItemID = function(bag, slot) local i = C_Container.GetContainerItemInfo(bag, slot) return i and i.itemID end
    C_Container.GetContainerItemQuestInfo = function(bag, slot)
      local i = C_Container.GetContainerItemInfo(bag, slot)
      return { isQuestItem = i and MOCK.questItems[i.itemID] or false } end""")
    me = ns.PlayerName()
    L.eval("function(me) GoldfangDB.learn = GoldfangDB.learn or {}; local l = GoldfangDB.learn; "
           "l.qa = { [me] = { [100] = 'A10000:0', [101] = 'A0:0' } }; l.act = { [me] = 21600 } end")(me)
    r = ns.QuestLogReport()
    assert r.n == 2
    assert [str(d.title) for d in r.done.values()] == ["Pacify the Centaur"]
    assert [(str(d.title), round(float(d.hours))) for d in r.old.values()] == [("Grimtotem Spying", 6)]   # (6 h of play)
    assert [(str(d.name), int(d.count)) for d in r.left.values()] == [("item 777", 3)]   # (30: Grimtotem Spying's)
    lines = {str(c.what): str(c.detail) for c in ns.SelfCheck().values()}
    assert lines["Quests to hand in"].startswith("1 done: Pacify the Centaur")
    assert lines["Quests carried long"].startswith("1 taken 5+ hours of play ago: Grimtotem Spying (6 h)")
    assert lines["Quest items left over"] == "1 kind for no quest in your log: item 777 x3"


# ---------------------------------------------------------------- the play-through's measure

def test_the_play_through_counts_quests_carried_and_finished_ones_kept_by_their_hand_in():
    c = PT.Carry()
    c.take(1, 10, 0, "Quick")
    c.finish(1, 100)
    c.hand_in(1, 10, 600)
    c.take(2, 12, 0, "Delivery")
    c.finish(2, 1000)
    c.by_hand_in(2, 2000, "by the city")             # (kept: handed in two hours later)
    c.by_hand_in(2, 2100, "still by it")              # (the same visit)
    c.hand_in(2, 20, 4 * 3600)
    c.take(3, 14, 0, "Next Door")
    c.by_hand_in(3, 100, "on the way")                # (handed in a minute later: not counted)
    c.hand_in(3, 14, 160)
    c.take(4, 15, 0, "Dropped")
    c.drop(4, 16, 500)
    c.take(5, 18, 3600, "Left")
    s = c.summary(19, 5 * 3600)
    assert [x[0] for x in s["levels"]] == [2] and [x[0] for x in s["hours"]] == [2]
    assert s["passed"] == {"Delivery": ["by the city"]}
    assert [d[0] for d in s["dropped"]] == [4] and [x[0] for x in s["left"]] == [5]
    assert PT.seg_yards((1, 5.0, 3.0), (1, 0.0, 0.0), (1, 10.0, 0.0)) == 3.0
    assert PT.seg_yards((2, 0.0, 0.0), (1, 0.0, 0.0), (1, 1.0, 0.0)) is None
    assert any("finished, by its hand-in" in line for line in PT.carry_lines(s))


def test_a_hand_in_close_by_is_done_before_a_long_trip():
    """2026-12-05 in game, the owner: an escort done at the foot of Ratchet's hill, its hand-in up in Ratchet, and the
    guide said hearth: "would make more sense to hand it in at ratchet and then hearth"; "and you need to run back".
    Before a step a hearth or a flight is for (HEARTH_FAR away), a finished quest's hand-in within LEAVE_NEAR comes
    first. The test makes any step "far" to stand in for the long trip"""
    L, ns = _boot("z400 a912 c912 t912 t910")
    _log(L, (912, False, "Grimtotem Spy slain: 0/1"), (910, True, "done"))
    L.execute("MOCK.px, MOCK.py = 0.20, 0.20")              # (Cliffwatcher Longhorn ~400 yd off, the Spy ~110)
    assert _steps(ns)[0] == ("c", 912)                      # (a short way to the next step: the route's order)
    L.execute("local ns = ...; ns.HEARTH_FAR_WAS = ns.HEARTH_FAR; ns.HEARTH_FAR = 50", ns)
    assert _steps(ns)[0] == ("t", 910)                      # a long trip next: the hand-in close by first
    L.execute("local ns = ...; ns.HEARTH_FAR = ns.HEARTH_FAR_WAS", ns)


def test_a_timed_quest_running_comes_first_and_a_failed_one_is_taken_again():
    """2026-12-05 in game, the owner: Trial at the Field of Giants (30 min) "is already failed before I was told to start
    it and there was no urgency given on it". A timed quest in your log, running, has its objectives first, with the
    time left; failed, its steps give way to one: abandon it and take it again from its giver"""
    quests = {**_QUESTS, 920: _q("Trial of Speed", 25, 10, obj={"n": [21]}, counts={21: 1}, timer=30)}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 a920 c920 t920"}, quests=quests, trig={})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    _log(L, (100, False, "Galak Scout slain: 0/12"), (920, False, "Grimtotem Spy slain: 0/1"))
    assert _steps(ns)[0] == ("c", 920)                                   # (the route had the Centaurs first)
    L.execute("C_QuestLog.GetTimeAllowed = function(q) if q == 920 then return 1800, 600 end end")
    ns.GuideInvalidate()
    assert "(20 min left!)" in ns.GuideSteps(1)[1].title
    L.execute("C_QuestLog.GetTimeAllowed = nil; C_QuestLog.IsFailed = function(q) return q == 920 end")
    first = (ns.GuideInvalidate(), ns.GuideSteps(3)[1])[1]
    assert first.title == "Take Trial of Speed again" and "time ran out" in first.special.why
    assert ("c", 920) not in _steps(ns)
    L.execute("C_QuestLog.IsFailed = nil")


def test_an_escort_under_way_comes_first():
    """2026-12-08 in game, the owner escorting Kaya (Protect Kaya) while the guide sent him 700 yards off for Resonite
    Crystal: "the quest guide is saying to go do something else again". An escort in your log, not done or failed, has
    its objectives first, as a timed quest's do"""
    quests = {**_QUESTS, 921: _q("Protect Someone", 25, 10, obj={"n": [21]}, counts={21: 1}, escort=True)}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 a921 c100 t100 c921 t921"}, quests=quests, trig={})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    _log(L, (100, False, "Galak Scout slain: 0/12"), (921, False, "Kaya escorted: 0/1"))
    assert _steps(ns)[0] == ("c", 921)                                   # (the route had the Galak Scouts first)


def test_an_item_a_route_quest_wants_soon_isnt_sold():
    """2026-12-05 in game, the owner: the guide sent him to hunt a Blood Shard after the vendor list had him sell every one
    he'd collected: "if there's a quest item that I need soon I shouldn't be vendoring them". An item a quest on your
    route wants within 4 levels of you (not in your log yet) stays off the vendor and AH sell lists"""
    quests = {**_QUESTS, 930: _q("Shards Wanted", 25, 10, obj={"i": [30]}, counts={30: 4})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 a930 c930 t930"}, quests=quests, trig={})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    _log(L, (100, False, "Galak Scout slain: 0/12"))
    assert L.eval("function(ns) return ns.GuideSoonItems()[30] ~= nil end")(ns) is True
    assert ns.QuestNeedsItem(30) is True
    L.execute("local ns = ...; ns.VendorPrice = function() return 25 end; ns.data = ns.data or {}; ns.data.items = ns.data.items or {};"
              " ns.data.items[30] = { p = 10 }", ns)
    assert ns.VendorReason(L.eval("{ itemID = 30, quality = 1, isBound = false }")) is None
    assert ns.QuestNeedsItem(31) is False


def test_a_quest_giver_who_isnt_there_is_set_aside_for_a_while():
    """2026-12-05 in game, the owner: "if the pickup isn't here it's not worth waiting for". By the giver's spot 45 s,
    not talked to and the quest not taken: their quests are set aside for now and the guide moves on; talking to them
    brings them back"""
    L, ns = _boot("z400 a102 t102 a100 c100 t100")
    _log(L)
    first = (ns.GuideInvalidate(), ns.GuideStepsCached(1)[1])[1]
    assert first.st.k == "a" and first.where.whoId == 10                       # (Cliffwatcher Longhorn ~80 yd off)
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")                               # (on their spot)
    ns.GuideInvalidate(); ns.GuideStepsCached(1)
    ns.GiverCheck(100); ns.GiverCheck(130)
    assert not ns.GiverAway(10)                                                # (30 s: not yet)
    ns.GiverCheck(146)
    assert ns.GiverAway(10)
    assert not any(s.st.k == "a" and s.where and s.where.whoId == 10 for s in (ns.GuideInvalidate(), ns.GuideSteps(3))[1].values())
    L.execute("UnitGUID = function(u) if u == 'npc' then return 'Creature-0-1-2-3-10-0000ABCD' end end; MOCK.fire('GOSSIP_SHOW')")
    assert not ns.GiverAway(10)                                                # talked to: back


def test_a_secret_npc_guid_is_never_read():
    """2026-12-05 in game, in Wailing Caverns: "Travel.lua:791: attempt to index local 'guid' (a secret string value,
    while execution tainted by 'Goldfang_Guide')" on GOSSIP_SHOW. Every GUID read goes through ns.SafeGUID: a secret
    one reads as nothing. The test client's secret is a table that errors when indexed, as the game's does"""
    L, ns = _boot("z400 a100 c100 t100")
    L.execute("""SECRET_GUID = setmetatable({}, { __index = function() error("attempt to index a secret string value") end })
      issecretvalue = function(v) return v == SECRET_GUID end
      UnitGUID = function(u) return SECRET_GUID end""")
    for event in ("GOSSIP_SHOW", "TAXIMAP_OPENED", "QUEST_DETAIL", "QUEST_GREETING", "TRAINER_SHOW", "MERCHANT_SHOW", "QUEST_ACCEPTED"):
        L.execute(f"MOCK.fire('{event}')")
    assert ns.SafeGUID("npc") is None and ns.UnitNpcID("npc") is None
    L.execute("issecretvalue = nil; UnitGUID = function() return nil end")


def test_secret_answers_about_the_player_are_not_tested():
    """2026-12-05 in game: "Goldfang/Core.lua:424: attempt to negate a secret boolean value" in IsOutInWorld: the game
    handed UnitIsAFK("player") back secret. AFK, resting, dead, in combat, on a taxi, grouped: a secret answer reads as
    "can't tell", never an error. The test client's secret boolean errors when tested, as the game's does"""
    L, ns = _boot("z400 a100 c100 t100")
    L.execute("""SECRET_B = setmetatable({}, { __index = function() error("secret") end })
      issecretvalue = function(v) return v == SECRET_B end
      local secretFn = function() return SECRET_B end
      UnitIsAFK, IsResting, UnitIsDeadOrGhost, UnitAffectingCombat, UnitOnTaxi = secretFn, secretFn, secretFn, secretFn, secretFn
      IsInGroup, IsInRaid = secretFn, secretFn""")
    assert ns.IsOutInWorld() is True
    L.execute("for i = 1, 3 do MOCK.gametime = MOCK.gametime + 61; for _, f in ipairs(MOCK.frames) do"
              " local s = f._scripts and f._scripts.OnUpdate; if s then s(f, 61) end end end")
    L.execute("issecretvalue = nil")


def test_a_target_an_object_summons_is_a_step_to_use_the_object():
    """2026-12-08 in game, the owner at Earthen Arise: "Kill Goggeroc", the arrow at Goggeroc, who only comes when you use
    the Resonite Cask: "needed to click the stone and spawn goggeroc". The step says use the object, and points at it"""
    npcs = {**DB["npcs"], 22: {"name": "Goggeroc", "min": 20, "max": 20, "zone": 400, "f": None, "spawns": {}}}
    objects = {41: {"name": "Resonite Cask", "zone": 400, "spawns": {400: [(57.6, 89.5)]}}}
    quests = {**_QUESTS, 922: _q("Earthen Arise", 20, 10, obj={"n": [22]}, counts={22: 1}, use={22: [41]})}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a922 c922 t922"}, quests=quests, npcs=npcs,
              objects=objects, trig={})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    _log(L, (922, False, "Goggeroc slain: 0/1"))
    ns.GuideInvalidate()
    s = ns.GuideSteps(1)[1]
    assert s.title.startswith("Use the Resonite Cask: Goggeroc appears")
    assert abs(s.where.x - 57.6) < 0.01 and abs(s.where.y - 89.5) < 0.01
