"""Fixes from the 2026-11-23 review of auto-accept, the training step, flight paths and event guides, and from the
raid-week rehearsal (the owner: "yes fix them all, use the two-click confirm")."""
import datetime as dt

from wowgold import questdb as QD
from wowgold import raidprep as RP
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, _travel_boot, settle
from tests import test_events as EV
from tests.test_raid_watch import _boot as raid_boot


# ------------------------------------------------------------------------------------------- the training step

def _trainer_boot():
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"},
              trainSpells={"WARRIOR": "1:10:348,4:100:172,4:100:702"},
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.known = {}; IsPlayerSpell = function(id) return MOCK.known[id] == true end
      MOCK.names = { [348] = 'Immolate', [172] = 'Corruption', [702] = 'Curse of Weakness' }
      GetSpellInfo = function(id) return MOCK.names[id] end
      GetSpellSubtext = function(id) return 'Rank 1' end
      GetNumTrainerServices = function() return #MOCK.services end
      GetTrainerServiceInfo = function(i) return unpack(MOCK.services[i]) end
      MOCK.lvl = 6; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    return L, ns


def _due(ns):
    settle(ns)   # (a trainer's list seen: the steps worked out again a frame at a time, ns.GuideRedo)
    tr = next((s for s in ns.GuideSteps(3).values() if s.st.k == "train"), None)
    return tr.why if tr else ""


def test_a_weapon_master_or_riding_trainer_says_nothing_about_your_class_spells():
    L, ns = _trainer_boot()
    assert "Immolate" in _due(ns) and "Corruption" in _due(ns)
    L.execute("""MOCK.services = { { 'Swords', '', 'available' }, { 'Two-Handed Axes', '', 'used' } }
      MOCK.fire('TRAINER_SHOW')""")
    assert "Immolate" in _due(ns) and "Corruption" in _due(ns)            # before: every spell due passed over for good
    # your class trainer: what it doesn't list is passed over (Forever's list differs), what it does stays
    L.execute("""MOCK.services = { { 'Corruption', 'Rank 1', 'available' }, { 'Immolate', 'Rank 1', 'available' } }
      MOCK.fire('TRAINER_SHOW')""")
    assert "Curse of Weakness" not in _due(ns) and "Corruption" in _due(ns) and "Immolate" in _due(ns)


def test_a_spell_labelled_differently_by_the_trainer_still_counts_as_taught():
    L, ns = _trainer_boot()
    # the trainer says "Passive" where the spellbook says "Rank 1"; Immolate's rank 1 known, its next rank to learn
    L.execute("""MOCK.services = { { 'Corruption', 'Passive', 'available' }, { 'Immolate', 'Rank 1', 'used' },
        { 'Immolate', 'Rank 2', 'available' } }
      GetSpellSubtext = function(id) return id == 348 and 'Rank 2' or 'Rank 1' end
      MOCK.fire('TRAINER_SHOW')""")
    assert "Corruption" in _due(ns) and "Immolate" in _due(ns)
    assert "Curse of Weakness" not in _due(ns)


# ------------------------------------------------------------------------------------------- auto-accept

def _auto_boot():
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.did = {}; MOCK.shift = false; MOCK.qid = 3; MOCK.gametime = 100; MOCK.npc = 'Creature-1'
      MOCK.player = false; MOCK.log = {}
      IsShiftKeyDown = function() return MOCK.shift end
      UnitGUID = function(u) if u == 'npc' then return MOCK.npc end end
      UnitIsPlayer = function(u) return MOCK.player end
      GetQuestID = function() return MOCK.qid end
      AcceptQuest = function() table.insert(MOCK.did, 'accept ' .. MOCK.qid) end
      IsQuestCompletable = function() return true end
      CompleteQuest = function() table.insert(MOCK.did, 'continue') end
      MOCK.choices = 0
      GetNumQuestChoices = function() return MOCK.choices end
      GetQuestMoneyToGet = function() return 0 end
      GetQuestReward = function(i) table.insert(MOCK.did, 'reward') end
      C_GossipInfo = { GetAvailableQuests = function() return { { questID = 3 }, { questID = 4 } } end,
        SelectAvailableQuest = function(id) table.insert(MOCK.did, 'take ' .. id) end,
        GetActiveQuests = function() return { { questID = 8, isComplete = true } } end,
        SelectActiveQuest = function(id) table.insert(MOCK.did, 'in ' .. id) end }
      GoldfangDB.settings.autoAccept = true""")
    return L, ns


def _did(L):
    out = list(L.eval("MOCK.did").values())
    L.execute("MOCK.did = {}")
    return out


def _walk_away(L, ns):
    ns.AutoAcceptEvent("GOSSIP_CLOSED")
    L.execute("MOCK.gametime = MOCK.gametime + 5")


def test_shift_held_when_you_start_talking_pauses_auto_accept_until_you_walk_away():
    L, ns = _auto_boot()
    L.execute("MOCK.shift = true")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    L.execute("MOCK.shift = false")                                         # let go, then click a quest
    ns.AutoAcceptEvent("GOSSIP_CLOSED")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert _did(L) == []                                                    # before: accepted once Shift was let go
    _walk_away(L, ns)
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    ns.AutoAcceptEvent("GOSSIP_CLOSED")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert _did(L) == ["take 3", "accept 3"]                               # next visit: back on


def test_only_a_quest_goldfang_opened_or_the_npc_opened_is_accepted():
    L, ns = _auto_boot()
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    ns.AutoAcceptEvent("GOSSIP_CLOSED")
    L.execute("MOCK.qid = 9")                                               # you clicked another one in the list
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert _did(L) == ["take 3"]
    _walk_away(L, ns)
    ns.AutoAcceptEvent("QUEST_DETAIL")                                      # a giver with one quest opens its page
    assert _did(L) == ["accept 9"]
    _walk_away(L, ns)
    L.execute("MOCK.player = true; MOCK.qid = 10")                          # a party member shares one
    ns.AutoAcceptEvent("QUEST_DETAIL")
    L.execute("MOCK.player = false")
    _walk_away(L, ns)
    ns.AutoAcceptEvent("QUEST_DETAIL", 5000)                                # an item starts one
    assert _did(L) == []


def test_a_grey_quest_page_the_npc_opens_is_left_for_you():
    L, ns = _auto_boot()
    L.execute("MOCK.lvl = 40")
    ns.QuestLevelOf = L.eval("function(id) return id == 3 and 20 or 40 end")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert _did(L) == []                                                    # level 20 at 40: grey
    L.execute("MOCK.qid = 4")
    _walk_away(L, ns)
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert _did(L) == ["accept 4"]


def test_a_full_log_or_a_reward_to_choose_doesnt_trap_you_on_the_quest_page():
    L, ns = _auto_boot()
    L.execute("GoldfangDB.settings.autoTurnIn = true; MOCK.choices = 3")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    ns.AutoAcceptEvent("QUEST_COMPLETE")                                    # a reward to choose: you do it...
    ns.AutoAcceptEvent("QUEST_FINISHED")
    ns.AutoAcceptEvent("GOSSIP_SHOW")                                       # ...you went back to the NPC's page
    assert _did(L) == ["in 8", "take 3"]                                    # not 8 again: the next thing
    # a full log: nothing to take, so the NPC's own page (a flight master, a vendor) stays
    L.execute("""GoldfangDB.settings.autoTurnIn = false
      MOCK.log = {} for i = 1, 20 do MOCK.log[i] = { id = 5000 + i, title = 'Q' .. i, complete = false, objs = {} } end""")
    _walk_away(L, ns)
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert _did(L) == []


def test_a_follow_up_the_game_opens_after_a_hand_in_is_accepted():
    L, ns = _auto_boot()
    L.execute("GoldfangDB.settings.autoTurnIn = true")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    ns.AutoAcceptEvent("GOSSIP_CLOSED")
    ns.AutoAcceptEvent("QUEST_PROGRESS")
    ns.AutoAcceptEvent("QUEST_COMPLETE")
    L.execute("MOCK.qid = 12")
    ns.AutoAcceptEvent("QUEST_DETAIL")                                      # its follow-up
    assert _did(L) == ["in 8", "continue", "reward", "accept 12"]


def _guided(L, ns):
    """the guide on, its steps not yet worked out with the quest handed in (MOCK.takes: what it takes now)"""
    L.execute("""local ns = ...
      GoldfangDB.settings.autoTurnIn = true; MOCK.takes = {}; MOCK.timers = {}; MOCK.soon = 0
      C_Timer.After = function(_, fn) table.insert(MOCK.timers, fn) end
      MOCK.tick = function() local t = MOCK.timers; MOCK.timers = {}; for _, fn in ipairs(t) do fn() end end
      ns.GuideOn = function() return true end
      ns.GuideHas = function() return true end
      ns.GuideTakesNow = function(q) return MOCK.takes[q] == true end
      ns.GuideSoon = function() MOCK.soon = MOCK.soon + 1 end""", ns)


def _hand_in(L, ns, follow):
    for e in ("GOSSIP_SHOW", "GOSSIP_CLOSED", "QUEST_PROGRESS", "QUEST_COMPLETE"):
        ns.AutoAcceptEvent(e)
    L.execute(f"MOCK.qid = {follow}")
    ns.AutoAcceptEvent("QUEST_DETAIL")


def test_a_follow_up_is_accepted_once_the_guide_has_caught_up_with_the_hand_in():
    """2026-12-26, the owner: "after I hand in a quest, i need to pick up the next quest but I have to stop talking to the
    person and then restart for the auto pick up to take it"."""
    L, ns = _auto_boot()
    _guided(L, ns)
    _hand_in(L, ns, 12)
    assert _did(L) == ["in 8", "continue", "reward"] and L.eval("MOCK.soon") == 1
    L.execute("MOCK.tick()")
    assert _did(L) == []                                                    # not yet
    L.execute("MOCK.takes[12] = true; MOCK.tick(); MOCK.tick()")
    assert _did(L) == ["accept 12"] and L.eval("#MOCK.timers") == 0         # the same page, once


def test_a_follow_up_the_guide_leaves_or_you_close_is_left_alone():
    L, ns = _auto_boot()
    _guided(L, ns)
    _hand_in(L, ns, 12)
    L.execute("for i = 1, 60 do MOCK.tick() end; MOCK.takes[12] = true; MOCK.tick()")
    assert _did(L) == ["in 8", "continue", "reward"] and L.eval("#MOCK.timers") == 0   # looked at for a few seconds only
    for stop in ("ns.AutoAcceptEvent('QUEST_FINISHED')", "MOCK.qid = 13", "MOCK.shift = true"):
        _walk_away(L, ns)
        L.execute("MOCK.takes = {}; MOCK.shift = false")
        _hand_in(L, ns, 12)
        L.execute("local ns = ...; " + stop + "; MOCK.takes[12] = true; MOCK.tick(); MOCK.tick()", ns)
        assert "accept" not in " ".join(_did(L)), stop


def test_a_follow_up_after_a_reward_you_chose_is_accepted():
    L, ns = _auto_boot()
    _guided(L, ns)
    L.execute("MOCK.choices = 3; MOCK.takes[12] = true")
    _hand_in(L, ns, 12)                                                     # (you picked the reward yourself)
    assert _did(L) == ["in 8", "continue", "accept 12"]


def test_a_givers_list_shown_again_after_a_hand_in_is_looked_at_again():
    L, ns = _auto_boot()
    _guided(L, ns)
    for e in ("GOSSIP_SHOW", "GOSSIP_CLOSED", "QUEST_PROGRESS", "QUEST_COMPLETE", "GOSSIP_SHOW"):
        ns.AutoAcceptEvent(e)
    assert _did(L) == ["in 8", "continue", "reward"]
    L.execute("MOCK.takes[4] = true; MOCK.tick()")
    assert _did(L) == ["take 4"]
    # with no hand-in before it, a list is looked at once, as ever
    _walk_away(L, ns)
    L.execute("MOCK.timers = {}; C_GossipInfo.GetActiveQuests = function() return {} end; MOCK.takes = {}")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    assert L.eval("#MOCK.timers") == 0


# ------------------------------------------------------------------------------------------- flight paths

def test_a_flight_list_without_the_undiscovered_field_isnt_taken_as_known():
    quests = {**DB["quests"], 151: _q("Far Away", 26, 11)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    L.execute("""C_TaxiMap = { GetTaxiNodesForMap = function(map)
        if map ~= 1441 then return {} end
        return { { name = 'Thousand Needles', position = { x = 0.457, y = 0.507 } } } end }
      UnitGUID = function() return nil end""")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Get the flight path"            # before: every flight path read as known


# ------------------------------------------------------------------------------------------- events

def test_the_calendar_is_loaded_after_login_so_on_now_can_show():
    L, ns = EV.boot()
    L.execute("""MOCK.opened = 0
      C_Calendar = C_Calendar or {}
      C_Calendar.OpenCalendar = function() MOCK.opened = MOCK.opened + 1 end
      MOCK.fire('PLAYER_ENTERING_WORLD'); MOCK.fire('PLAYER_ENTERING_WORLD')""")
    assert L.eval("MOCK.opened") == 1                                      # once
    e = next(x for x in ns.EventList().values() if x.cal)
    L.execute("""MOCK.today = '0101'
      C_DateAndTime = { GetCurrentCalendarTime = function() return { year = 2026, month = 12, monthDay = 20 } end }
      C_Calendar.GetMonthInfo = function() return { year = 2026, month = 12 } end
      C_Calendar.GetNumDayEvents = function(off, day) return MOCK.ready and 1 or 0 end
      C_Calendar.GetDayEvent = function() return { calendarType = 'HOLIDAY', title = MOCK.title } end""")
    L.execute("MOCK.title = ...", e.name)
    assert ns.EventNow(e) is None                                          # not loaded yet
    L.execute("MOCK.ready = true; MOCK.fire('CALENDAR_UPDATE_EVENT_LIST')")
    assert ns.EventNow(e) == "on"


# ------------------------------------------------------------------------------------------- raid week

def test_the_phase_carries_what_the_game_needs_to_work_it_out_again():
    p = RP.phase(dt.date(2026, 12, 3))
    assert p["unlockAt"] == int(dt.datetime(2026, 12, 9).timestamp())
    assert (p["holdDays"], p["sellDays"], p["sellUp"]) == (RP.HOLD_DAYS, RP.SELL_DAYS, RP.SELL_UP)


def _clock(L, ns, when):
    unlock = int(dt.datetime(2026, 12, 9).timestamp())
    ph = ns.data.plan.raid.phase
    ph.unlockAt, ph.holdDays, ph.sellDays, ph.sellUp = unlock, 7, 15, 0.10
    L.execute(f"MOCK.now = {int(when.timestamp())}")


def test_data_from_the_week_before_stops_holding_once_raids_open():
    # the 2026-11-23 rehearsal: data written Dec 8 kept raid mats off the Post step on Dec 10
    L, ns = raid_boot("week", 1)
    L.execute("MOCK.counts[3858] = 20; MOCK.counts[4304] = 5")
    _clock(L, ns, dt.datetime(2026, 12, 8, 18))
    assert ns.RaidHold(3858) and not ns.RaidWatch().stale                  # the data's own day: as it says
    _clock(L, ns, dt.datetime(2026, 12, 10, 18))
    rw = ns.RaidWatch()
    assert rw.phase.name == "open" and rw.stale and not ns.RaidHold(3858)
    sells = {x.item: x.sell for x in list(rw.supply.values())}
    assert sells == {3858: "now", 4304: "wait"}                             # +30% and +5% on the pre-raid price
    text = ns.SummaryText("Tarn Ember", 100000)
    assert "the companion last ran before" in text and "Not up yet, holding:" in text
    _clock(L, ns, dt.datetime(2026, 12, 14, 18))      # (2026-11-28: selling runs to Dec 23 now, not Dec 14)
    assert {x.item: x.sell for x in list(ns.RaidWatch().supply.values())} == {3858: "now", 4304: "wait"}
    _clock(L, ns, dt.datetime(2026, 12, 23, 18))
    assert {x.item: x.sell for x in list(ns.RaidWatch().supply.values())} == {3858: "now", 4304: "now"}
    _clock(L, ns, dt.datetime(2026, 12, 24, 18))
    assert ns.RaidWatch().phase.name == "after" and not any(x.sell for x in ns.RaidWatch().supply.values())


def test_data_from_before_the_hold_week_starts_holding_on_time():
    L, ns = raid_boot("before", 10)
    _clock(L, ns, dt.datetime(2026, 12, 4, 12))
    assert ns.RaidWatch().phase.name == "week" and ns.RaidHold(3858) and ns.RaidHold(4304)


def test_older_quest_data_counts_only_your_class_trainer_as_training():
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, train={"WARRIOR": "24:1000,26:2500"},
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("for k in pairs(GoldfangDB.trained) do GoldfangDB.trained[k] = 22 end")
    ns.GuideInvalidate()
    assert any(s.st.k == "train" for s in ns.GuideSteps(3).values())
    L.execute("UnitGUID = function(u) if u == 'npc' then return 'Creature-0-1-2-3-2704-0000AA' end end; MOCK.fire('TRAINER_SHOW')")
    ns.GuideInvalidate()
    assert any(s.st.k == "train" for s in ns.GuideSteps(3).values())     # a weapon master: still due
    L.execute("UnitGUID = function(u) if u == 'npc' then return 'Creature-0-1-2-3-11-0000AA' end end; MOCK.fire('TRAINER_SHOW')")
    ns.GuideInvalidate()
    assert all(s.st.k != "train" for s in ns.GuideSteps(3).values())     # Thork: trained


# ------------------------------------------------------------------------------------------- the quest item button

def test_the_item_button_finds_a_later_steps_item_and_uses_it_on_its_npc():
    # 2026-11-23, the owner: "an icon that I can click that will use the blackjack on a nearby viable target" (Lazy
    # Peons was a "then" step, so the button wasn't shown)
    from tests.test_guide import boot_with_steps
    quests = {**DB["quests"], 101: _q("Lazy Peons", 26, 11, obj={"n": [20]})}
    quests[101]["src"] = 16114
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101", quests)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} },
        { id = 101, title = 'Lazy Peons', complete = false, objs = {} } }
      MOCK.counts[16114] = 1; MOCK.itemSpells = { [16114] = 'Use: Wake' }""")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                                 # not the current step
    ns.UpdateGuideButtons()
    it = L.eval("GoldfangItemButton")
    assert it.IsShown(it) and it.GetAttribute(it, "type") == "macro"
    assert it.GetAttribute(it, "macrotext") == "/targetexact [nocombat] Galak Scout\n/use item:16114"
    assert it.label == "Use " + ns.ItemName(16114) + " on Galak Scout"
    # with the buttons turned off (Settings), nothing
    L.execute("GoldfangDB.settings.guideButtons = false")
    ns.UpdateGuideButtons()
    assert not it.IsShown(it)


def test_the_train_step_waits_until_you_can_pay_for_a_spell():
    # 2026-11-23, the owner: "the skill costs 1 silver, i have 6 copper. I cant train it ... I think this can be calculated"
    L, ns = _trainer_boot()                                              # Immolate 10c (level 1), Corruption and Curse 1s each
    L.execute("MOCK.money = 6"); ns.GuideInvalidate()
    assert _due(ns) == ""                                                # 6c: nothing you can buy
    L.execute("MOCK.money = 50; MOCK.fire('PLAYER_MONEY')")
    assert ns.GuideRefreshBusy()                                         # (worked out a frame at a time: 2026-12-05)
    while ns.GuideRefreshBusy():
        ns.GuidePassStep(1e9)
    why = _due(ns)
    assert why.startswith("Immolate, about 10c; 2 more for 2s 00c once you have it")
    L.execute("MOCK.money = 500"); ns.GuideInvalidate()
    assert "more for" not in _due(ns) and "Corruption" in _due(ns)


# ------------------------------------------------------------------------------------------- the way out

def test_an_npc_where_youve_walked_indoors_isnt_behind_the_way_out():
    # 2026-11-23 in game: in the Den, the arrow said "19 yd the way out" for Nartok, who stands in it
    from tests.test_learning import boot as learn_boot, walk
    L, ns = learn_boot()
    walk(L, ns, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)       # in the Den
    walk(L, ns, [(42.6, 69.2)])                                                 # out of its mouth
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.420, 0.688")
    nartok = L.table_from({"area": 400, "x": 41.3, "y": 68.2, "npc": True, "who": "Nartok"})
    assert ns.PathVia(nartok) is None                                           # straight at Nartok: same building
    # a mob's spawn over the same spot (the rock above the cave) still goes by the way out
    rock = L.table_from({"area": 400, "x": 41.3, "y": 68.2, "objective": True})
    assert ns.PathVia(rock).kind == "door"
    # outside, the same NPC: by the way in
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.45, 0.72")
    via = ns.PathVia(L.table_from({"area": 400, "x": 41.3, "y": 68.2, "npc": True}))
    assert via and via.kind == "door" and via.into
    L.execute("MOCK.inside = false")


# ------------------------------------------------------------------------------------------- an NPC that walks a path

def test_a_quest_giver_who_walks_a_path_is_looked_for_along_it():
    # 2026-11-23 in game: the arrow pointed at Lar Prowltusk's one recorded spot while he walked up and down by Sen'jin;
    # the owner: "your wording needs to tell the user to look for the npc on the path"
    npcs = {**DB["npcs"], 10: {**DB["npcs"][10], "path": {400: [(45.0, 40.0), (45.0, 50.0), (45.0, 60.0)]}}}
    db = dict(DB, npcs=npcs, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.px = 0.50; MOCK.py = 0.44")
    ns.GuideInvalidate()
    w = ns.GuideSteps(1)[1].where
    assert w.walks and abs(w.x - 45.0) < 0.01 and abs(w.y - 44.0) < 0.01      # the nearest point of the path
    assert "(walks a path)" in ns.NextWhere(ns.GuideSteps(1)[1])
    # one that stands still: its spot, as before
    db2 = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"})
    L2, ns2 = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L2.eval("loadstring")(QD.render(db2, 0), "@Quests.lua")("Goldfang", ns2)
    L2.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns2.GuideInvalidate()
    w2 = ns2.GuideSteps(1)[1].where
    assert not w2.walks and (w2.x, w2.y) == (45.7, 50.7)


def test_only_a_real_patrol_is_kept():
    from wowgold import questdb as QDB
    assert QDB._path({14: [[[54.2, 73.2], [54.3, 74.1], [54.4, 75], [54, 76.2], [54.4, 75], [54.3, 74.1]]]}) == \
        {14: [(54.2, 73.2), (54.3, 74.1), (54.4, 75.0), (54.0, 76.2)]}
    assert QDB._path({14: [[[50.0, 50.0], [50.2, 50.1]]]}) == {}                # a step or two: stands still
    assert QDB._path(None) == {}


def test_an_item_the_game_hasnt_loaded_is_asked_for_and_the_window_refreshed():
    # 2026-11-23: a new character's vendor sales read "item 4917" on Review (the game names any item once it's fetched)
    L, ns = load_addon(DATA, setup=OPP_SETUP)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.asked = {}; MOCK.loaded = {}
      C_Item.GetItemNameByID = function(id) return MOCK.loaded[id] end
      C_Item.RequestLoadItemDataByID = function(id) table.insert(MOCK.asked, id) end
      MOCK.refreshed = 0""")
    ns.RefreshTracker = L.eval("function() MOCK.refreshed = MOCK.refreshed + 1 end")
    assert ns.ItemName(4917) == "item 4917" and list(L.eval("MOCK.asked").values()) == [4917]
    L.execute("MOCK.loaded[4917] = 'Battleworn Axe'; MOCK.fire('GET_ITEM_INFO_RECEIVED', 4917, true)")
    L.execute("if MOCK.timers then for _, t in ipairs(MOCK.timers) do t() end end")
    assert ns.ItemName(4917) == "Battleworn Axe"


def test_a_quest_taken_for_later_says_where_its_done_and_if_it_may_be_too_hard():
    # 2026-11-23, the owner: "include them when the route goes there but give suggestion where they may be too hard"
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 p103 a100 c100 t100 z17 t103")
    title, sub = ns.GuideText(L.eval("{ k = 'a', q = 103 }"))[0:2]
    assert title == "Accept Elsewhere (for later)" and "do it in The Barrens" in sub
    L.execute("MOCK.lvl = 20")                                                 # Elsewhere is level 30
    ns.GuideInvalidate()
    assert "level 30, may be too hard" in ns.GuideText(L.eval("{ k = 'a', q = 103 }"))[1]
    title, sub = ns.GuideText(L.eval("{ k = 'a', q = 100 }"))[0:2]
    assert title == "Accept Pacify the Centaur"                                # an ordinary accept: as before


# ------------------------------------------------------------------------------------------- the four from the review

def test_a_group_quest_is_asked_about_once_and_no_leaves_it_out():
    # 2026-11-23, the owner: "yes do all 4" (ask once per group or elite quest)
    from tests.test_guide import boot_with_steps
    quests = {**DB["quests"], 100: dict(DB["quests"][100], grp=5)}
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101", quests)
    ask = ns.GuideGroupAsk()
    assert ask and ask.q == 100 and ask.size == 5
    assert ns.GuideGroupChoice(False)
    first = ns.GuideSteps(1)[1]
    assert ns.GuideGroupAsk() is None and (first is None or first.st.q != 100)  # left out (and 101, which needs it)
    L.execute("GoldfangDB.settings.groupQuests = false")                         # off...
    L.execute("SlashCmdList.GOLDFANG('group')")                                  # ...and on again: asked afresh
    assert ns.GuideGroupAsk().q == 100
    assert ns.GuideGroupChoice(True) and ns.GuideSteps(1)[1].st.q == 100 and ns.GuideGroupAsk() is None


def test_a_nearly_full_log_suggests_a_grey_quest_then_the_furthest_along_the_route():
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101")
    L.execute("""C_QuestLog.GetMaxNumQuestsCanAccept = function() return 40 end
      MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }
      for i = 1, 36 do table.insert(MOCK.log, { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} }) end""")
    assert list(ns.GuideUnneeded().values()) == []                              # 37 of 40, all needed: nothing
    L.execute("table.insert(MOCK.log, { id = 101, title = 'Grimtotem Spying', complete = false, objs = {} })")
    out = list(ns.GuideUnneeded().values())
    assert out and out[0].e.id == 101 and "furthest along the route" in out[0].why
    L.execute("MOCK.lvl = 45")                                                   # now both grey: the grey one first
    out = list(ns.GuideUnneeded().values())
    assert out and "gray" in out[0].why


def test_a_timed_quest_says_so():
    from tests.test_guide import boot_with_steps
    quests = {**DB["quests"], 100: dict(DB["quests"][100], timer=1800)}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests)
    title = ns.GuideText(L.eval("{ k = 'a', q = 100 }"))[0]
    assert title == "Accept Pacify the Centaur (timed: 30 min)"


def test_a_giver_who_doesnt_offer_the_quest_is_passed_over_until_you_level():
    # 2026-11-23 in game: "the guide is saying to grab a quest from this troll but there isn't one" (Pa'zula's A Pain in
    # the Neck, an enchanters' quest, for a warlock)
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 a100 c100 t100 a103 t103")
    L.execute("""MOCK.offers = {}; MOCK.active = {}
      UnitGUID = function(u) if u == 'npc' then return 'Creature-0-1-2-3-10-0000AA' end end
      C_GossipInfo = { GetAvailableQuests = function() return MOCK.offers end, GetActiveQuests = function() return MOCK.active end }""")
    assert ns.GuideSteps(1)[1].st.q == 100
    L.execute("MOCK.active = { { questID = 555, isComplete = true } }")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    assert ns.GuideSteps(1)[1].st.q == 100                                     # a hand-in there first: not judged yet
    L.execute("MOCK.active = {}; MOCK.offers = { { questID = 100 } }")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    assert ns.GuideSteps(1)[1].st.q == 100                                     # offered: stays
    L.execute("MOCK.offers = {}")
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    first = ns.GuideSteps(1)[1]
    assert first is None or first.st.q != 100                                  # not offered: passed over
    L.execute("MOCK.lvl = 27"); ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                                     # a level on: back, to try again


def test_professions_are_read_with_the_newer_call_when_the_skills_list_isnt_there():
    # 2026-11-23 in game: a warlock with Skinning and Mining was offered an enchanters' quest (Goldfang read no professions)
    from tests.test_guide import boot_with_steps
    quests = {**DB["quests"], 100: dict(DB["quests"][100], skill=(333, 1))}   # Enchanting 1
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101", quests)
    L.execute("""GetNumSkillLines = nil; GetSkillLineInfo = nil
      GetProfessions = function() return 1, 2 end
      GetProfessionInfo = function(i) if i == 1 then return 'Skinning', 0, 12, 75 else return 'Mining', 0, 20, 75 end end""")
    assert [p.name for p in ns.MyProfessions().values()] == ["Skinning", "Mining"]
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first is None or first.st.q != 100                                  # no Enchanting: not offered
    L.execute("GetProfessions = nil; GetProfessionInfo = nil"); ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                                     # can't tell at all: offered, as before


def test_other_quests_mobs_around_you_are_killed_as_you_go():
    # 2026-11-23, the owner: "yes do all 4" (kill objectives in an area you pass through, as you meet them)
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 a100 c100 t100 a101 c101 t101")
    # (the current step a hand-in: objective steps next to each other are re-planned from where you are, so the spy's
    # would just become the current step, test_replan.py)
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = true, objs = {} },
        { id = 101, title = 'Grimtotem Spying', complete = false, objs = { { text = 'Grimtotem Notes: 0/1', done = false } } } }
      MOCK.px, MOCK.py = 0.152, 0.302""")                                       # by the Grimtotem Spy (15, 30)
    ns.GuideInvalidate()
    # one spot of theirs close by isn't enough (2026-11-24 in game, the owner: "there's no naga in this area why is it
    # saying that": one stray spawn of the coast's naga, across the cliffs)
    assert ns.GuideAsYouGo() is None
    from tests.test_guide import DATA, OPP_SETUP, SETUP
    from tests.test_addon_lua import load_addon
    from wowgold import questdb as QD
    spy = dict(DB["npcs"][21], spawns={400: [(15.0, 30.0), (16.0, 31.0)]})   # (two spots of theirs: a camp)
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100 a101 c101 t101"}, npcs={**DB["npcs"], 21: spy})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = true, objs = {} },
        { id = 101, title = 'Grimtotem Spying', complete = false, objs = { { text = 'Grimtotem Notes: 0/1', done = false } } } }
      MOCK.px, MOCK.py = 0.152, 0.302""")
    ns.GuideInvalidate()
    # (2026-12-04: by the spy's camp the step itself is the notes, "right here: do it on the way", so it isn't repeated
    # as you go. Asked for 1 step the guide had said the hand-in, the Next box's 3 the notes: one answer for all now)
    assert ns.GuideSteps(1)[1].st.q == 101 and ns.GuideAsYouGo() is None
    L.execute("ns_skip = true")
    ns.GuideSkip()                                                             # the notes not now: they're as you go
    go = list((ns.GuideAsYouGo() or {}).values())
    assert [g.q for g in go] == [101]
    L.execute("MOCK.px, MOCK.py = 0.50, 0.50"); ns.GuideInvalidate()
    assert ns.GuideAsYouGo() is None                                           # nowhere near: nothing


def test_an_escort_says_so_and_is_never_taken_for_later():
    from tests.test_guide import boot_with_steps
    quests = {**DB["quests"], 100: dict(DB["quests"][100], escort=True)}
    L, ns = boot_with_steps("z400 a100 c100 t100", quests)
    assert ns.GuideText(L.eval("{ k = 'a', q = 100 }"))[0] == "Accept Pacify the Centaur (escort)"
