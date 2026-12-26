"""Found in game on 2026-11-22 (the first run through the smoke test, on the bank character): the Route section gave a
bank character a levelling route, and that route began a level 1 Orc in the Tauren's and the Undead's starting areas;
the Reputation section listed the Alliance's shipping faction as "Faction 2586" (Forever's quests list both sides')."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP
from wowgold import questdb as QD
from wowgold import questroute as QR

ORC, UNDEAD = 2, 5


def test_another_races_starting_area_is_left_out_of_the_route():
    assert QR.other_races_start(ORC, 3, "Red Cloud Mesa") and QR.other_races_start(ORC, 8, "Tirisfal Glades")
    assert not QR.other_races_start(ORC, 3, "Valley of Trials") and not QR.other_races_start(ORC, 10, "Durotar")
    assert not QR.other_races_start(ORC, 20, "Tirisfal Glades")          # past the starting levels: anyone's
    assert not QR.other_races_start(ORC, 12, "The Barrens")
    assert QR.other_races_start(UNDEAD, 4, "Valley of Trials") and not QR.other_races_start(UNDEAD, 4, "Deathknell")
    assert not QR.other_races_start(None, 3, "Red Cloud Mesa")           # no record of the race yet: all kept
    assert not QR.other_races_start(40, 3, "Red Cloud Mesa")             # a race id none of the starts names


def test_the_other_sides_factions_are_never_in_your_reputation_list():
    assert 2586 in QD.OTHER_SIDE_FACTIONS["H"] and 2587 in QD.OTHER_SIDE_FACTIONS["A"]
    assert {72, 47, 69} <= QD.OTHER_SIDE_FACTIONS["H"] and {76, 68, 81} <= QD.OTHER_SIDE_FACTIONS["A"]
    assert not QD.OTHER_SIDE_FACTIONS["H"] & QD.OTHER_SIDE_FACTIONS["A"]
    quests = {i: {"lvl": i, "rep": [(72, 10), (76, 20)]} for i in range(1, 4)}      # Stormwind and Orgrimmar
    assert set(QD.rep_rows(quests, "H")) == {76} and set(QD.rep_rows(quests, "A")) == {72}


ROUTE = """plan = { questRoute = { ["Tarn Ember"] = { xph = 16000, sections = {}, route = {
    { zone = "Red Cloud Mesa", lo = 2, hi = 5, gold = 1242, xp = 7416, perLevel = 234, startLevel = 1, endLevel = 5.9, quests = 11 } } } },"""


def test_a_bank_character_gets_no_questing_route_and_unmet_factions_have_names():
    L, ns = load_addon(DATA.replace("plan = {", ROUTE, 1), setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    items = L.table()
    ns.QuestRouteItems(items, "Tarn Ember")
    assert any((i.header or "") == "Zones by gold per level" for i in items.values())   # (its name since 2026-12-11)
    ns.SetBank("Tarn Ember", True)
    items = L.table()
    ns.QuestRouteItems(items, "Tarn Ember")
    assert [i.text for i in items.values()] == ["No questing route here: a bank character doesn't level."]
    assert ns.RepStanding(2586) == "Azeroth Commerce Authority" or ns.RepStanding(2586)[0] == "Azeroth Commerce Authority"


def test_a_zone_map_keyed_from_1_still_reads_as_zones():
    # Dun Morogh is area 1: Questie's {[1] = {{29.93, 71.2}}} comes back as a list, and every NPC there had no spawns
    # (no Coldridge Valley in the dwarf and gnome start, no arrow or pins in Dun Morogh)
    from wowgold import questie as Q
    assert Q.zone_map([[[29.93, 71.2]]]) == {1: [[29.93, 71.2]]}
    assert Q.zone_map({14: [[43.3, 68.5]]}) == {14: [[43.3, 68.5]]}
    assert QD._spawns([[[29.93, 71.2]], [[10.0, 20.0]]], 12) == {1: [(29.9, 71.2)], 2: [(10.0, 20.0)]}


def test_a_starting_area_is_walked_from_where_you_appear():
    # a new Orc was sent into Gornek's cave first (he gives the most), then out to Kaltunk, who stands where you appear
    quests = {1: {"name": "Your Place In The World", "lvl": 1, "start": {"n": [10]}},
              2: {"name": "Wayward Weapons", "lvl": 1, "start": {"n": [11]}},
              3: {"name": "Cutting Teeth", "lvl": 1, "start": {"n": [11]}}}
    npcs = {10: {"spawns": {14: [(43.3, 68.5)]}}, 11: {"spawns": {14: [(42.1, 68.3)]}}}
    assert QD._walk([1, 2, 3], 14, quests, npcs)[0] in (2, 3)                       # the busiest giver first
    assert QD._walk([1, 2, 3], 14, quests, npcs, begin=(43.3, 68.6))[0] == 1      # where the Orc appears
    from wowgold import guide as G
    assert set(G.STARTER_SPAWNS) <= {n for side in G.STARTERS.values() for n in side}


def test_auto_accept_is_off_until_you_turn_it_on_and_leaves_grey_and_repeatable_ones():
    # 2026-11-22, the owner: "add auto accept as an option in settings"
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.did = {}; MOCK.shift = false
      IsShiftKeyDown = function() return MOCK.shift end
      GetQuestID = function() return 3 end
      AcceptQuest = function() table.insert(MOCK.did, 'accept') end
      C_GossipInfo = { GetAvailableQuests = function() return {
          { questID = 1, isTrivial = true }, { questID = 2, repeatable = true }, { questID = 3 }, { questID = 4 } } end,
        SelectAvailableQuest = function(id) table.insert(MOCK.did, 'gossip ' .. id) end }
      MOCK.avail = { { true, 0, false }, { false, 0, true }, { false, 0, false } }
      GetNumAvailableQuests = function() return #MOCK.avail end
      GetAvailableQuestInfo = function(i) return unpack(MOCK.avail[i]) end
      SelectAvailableQuest = function(i) table.insert(MOCK.did, 'greeting ' .. i) end""")
    did = lambda: list(L.eval("MOCK.did").values())
    for e in ("QUEST_DETAIL", "GOSSIP_SHOW", "QUEST_GREETING"):
        ns.AutoAcceptEvent(e)
    assert did() == []                                                   # off by default
    L.execute("SlashCmdList.GOLDFANG('autoaccept')")
    for e in ("GOSSIP_SHOW", "QUEST_DETAIL", "QUEST_GREETING"):
        ns.AutoAcceptEvent(e)
    assert did() == ["gossip 3", "accept", "greeting 3"]                 # the first that isn't grey or repeatable
    L.execute("MOCK.did = {}; MOCK.shift = true")
    ns.AutoAcceptEvent("QUEST_DETAIL")
    assert did() == []                                                   # Shift held: not this one
    L.execute("SlashCmdList.GOLDFANG('settings quests')")
    row = next(r for r in L.execute("return GoldfangCurrentItems()").values() if r["title"] == "Auto-accept quests")
    assert row["pill"] == "on"
    row["onClick"]()
    assert L.eval("GoldfangDB.settings.autoAccept") is False


def test_auto_turn_in_hands_in_finished_quests_but_waits_on_a_reward_choice_or_a_cost():
    # 2026-11-22, the owner: "add auto turn-in too"
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.did = {}; MOCK.choices = 0; MOCK.cost = 0
      IsShiftKeyDown = function() return false end
      AcceptQuest = function() table.insert(MOCK.did, 'accept') end
      IsQuestCompletable = function() return true end
      CompleteQuest = function() table.insert(MOCK.did, 'continue') end
      GetNumQuestChoices = function() return MOCK.choices end
      GetQuestMoneyToGet = function() return MOCK.cost end
      GetQuestReward = function(i) table.insert(MOCK.did, 'reward ' .. tostring(i)) end
      C_GossipInfo = { GetActiveQuests = function() return { { questID = 7, isComplete = false }, { questID = 8, isComplete = true } } end,
        SelectActiveQuest = function(id) table.insert(MOCK.did, 'gossip in ' .. id) end,
        GetAvailableQuests = function() return { { questID = 3 } } end,
        SelectAvailableQuest = function(id) table.insert(MOCK.did, 'gossip take ' .. id) end }
      GetNumActiveQuests = function() return 2 end
      GetActiveTitle = function(i) return 'Q' .. i, i == 2 end
      SelectActiveQuest = function(i) table.insert(MOCK.did, 'greeting in ' .. i) end""")
    did = lambda: list(L.eval("MOCK.did").values())
    for e in ("GOSSIP_SHOW", "QUEST_PROGRESS", "QUEST_COMPLETE"):
        ns.AutoAcceptEvent(e)
    assert did() == []                                                   # off by default
    L.execute("SlashCmdList.GOLDFANG('autoturnin')")
    for e in ("GOSSIP_SHOW", "QUEST_GREETING", "QUEST_PROGRESS", "QUEST_COMPLETE", "QUEST_DETAIL"):
        ns.AutoAcceptEvent(e)
    # the finished one (not the unfinished, nor a quest to take: auto-accept is off), then its pages
    assert did() == ["gossip in 8", "greeting in 2", "continue", "reward 0"]
    L.execute("MOCK.did = {}; MOCK.choices = 3")
    ns.AutoAcceptEvent("QUEST_COMPLETE")
    L.execute("MOCK.choices = 1; MOCK.cost = 500")
    ns.AutoAcceptEvent("QUEST_COMPLETE")
    assert did() == []                                                   # a reward to choose, or gold to pay: you do it
    L.execute("MOCK.cost = 0; SlashCmdList.GOLDFANG('autoaccept')")
    ns.AutoAcceptEvent("QUEST_COMPLETE")
    ns.AutoVisitEnd()                                                    # (another visit: 8 was opened in this one)
    ns.AutoAcceptEvent("GOSSIP_SHOW")
    assert did() == ["reward 1", "gossip in 8"]                          # one reward: taken; hand-ins before new quests
    L.execute("SlashCmdList.GOLDFANG('settings quests')")
    assert next(r for r in L.execute("return GoldfangCurrentItems()").values() if r["title"] == "Auto hand-in quests")["pill"] == "on"
