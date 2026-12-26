"""Goldfang on a client in another language (2026-11-30, the owner: German, French, Spanish and Russian clients are common
in the EU). Quests.lua's names are English and the game's are not: the guide matches a quest log's objectives to the
quest's mobs and items by their place in the log (ns.ObjectiveTargets), professions by skill line, NPCs to target by
the name the game showed for their id, and the older quest list by id. GetLocale is the mock's MOCK.locale."""
from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, _q
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import questdb as QD

GERMAN = """
MOCK.locale = 'deDE'
QUEST_MONSTERS_KILLED = '%s getötet: %d/%d'
GetRealZoneText = function() return 'Tausend Nadeln' end
GetSubZoneText = function() return 'Klingenhügel' end
"""
# (a unit's name and GUID, as the game gives them: MOCK.units[unit] = { guid, name }; the player stays Tarn Ember)
UNITS = """
MOCK.units = {}
UnitGUID = function(u) return MOCK.units[u] and MOCK.units[u][1] or nil end
UnitName = function(u) if MOCK.units[u] then return MOCK.units[u][2] end return 'Tarn', 'Ember' end
"""

# you stand at 40, 45 (test_guide's SETUP); the striders are beside you, the wolves far off, the Kolkar together
_NPCS = {**DB["npcs"],
         80: {"name": "Plainstrider", "min": 24, "max": 25, "zone": 400, "f": None, "spawns": {400: [(42.0, 46.0)]}},
         81: {"name": "Prairie Wolf", "min": 24, "max": 25, "zone": 400, "f": None, "spawns": {400: [(80.0, 20.0)]}},
         82: {"name": "Kolkar Drudge", "min": 24, "max": 25, "zone": 400, "f": None, "spawns": {400: [(60.0, 60.0)]}},
         83: {"name": "Kolkar Outrunner", "min": 24, "max": 25, "zone": 400, "f": None, "spawns": {400: [(60.5, 60.5)]}}}
_ITEMS = {**DB["items"], 90: {"name": "Plainstrider Beak", "n": [80], "o": None},
          91: {"name": "Wolf Fang", "n": [81], "o": None}}
_QUESTS = {**DB["quests"],
           800: _q("Plains Hunt", 25, 10, obj={"n": [80, 81]}, counts={80: 6, 81: 4}),
           801: _q("Trophies", 25, 10, obj={"i": [90, 91]}, counts={90: 5, 91: 3}),
           802: _q("Kolkar Trouble", 25, 10, obj={"n": [82, 83]}, counts={82: 5, 83: 3})}


def _boot(steps, setup=GERMAN, quests=None):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=quests or _QUESTS, npcs=_NPCS, items=_ITEMS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + UNITS + setup)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    g = L.globals().GoldfangDB
    g.guideSetup = L.eval("{}")
    g.guideSetup[ns.PlayerName()] = True
    g.guideMoney = L.eval("{}")
    g.guideMoney[ns.PlayerName()] = False
    ns.GuideInvalidate()
    return L, ns


def _log(L, q, title, objs):
    """objs: (text, done, type or None, have, need)"""
    rows = []
    for text, done, kind, have, need in objs:
        t = f"type = '{kind}', " if kind else ""
        rows.append(f"{{ text = \"{text}\", finished = {str(done).lower()}, {t}numFulfilled = {have}, numRequired = {need} }}")
    L.execute(f"MOCK.log = {{ {{ id = {q}, title = \"{title}\", complete = false, objs = {{ {', '.join(rows)} }} }} }}")


def _step(ns):
    ns.GuideInvalidate()
    s = ns.GuideSteps(1)[1]
    assert s is not None and s.st.k == "c"
    return s


def test_a_german_log_points_at_the_open_objectives_mob_not_the_done_one():
    # 2026-11-30: every objective name failed to match on a German client, so the guide took all the quest's mobs and
    # went for the nearest: the striders you'd already killed, not the wolves still to do
    L, ns = _boot("z400 a800 c800 t800")
    _log(L, 800, "Jagd in der Ebene", [("Ebenenschreiter getötet: 6/6", True, "monster", 6, 6),
                                        ("Präriewolf getötet: 1/4", False, "monster", 1, 4)])
    s = _step(ns)
    assert s.where.who == "Prairie Wolf" and round(s.where.x) == 80
    # worded from the game's own "getötet" (QUEST_MONSTERS_KILLED), the count last; the verb in German (Locale.lua)
    assert s.title.startswith("Töte Präriewolf") and s.title.endswith(" · 1/4")
    # the tracker's "where next" and the map pins go by it too: no pin for the striders already done
    entry = ns.QuestLogEntries()[1]
    assert ns.QuestNext(entry)[0].startswith("Prairie Wolf")
    entry.failed = True                              # (its mobs don't count any more: 2026-12-22, the product review)
    assert ns.QuestNext(entry)[0] .startswith("Fehlgeschlagen")
    entry["id"] = 99999999   # (a quest the data doesn't have, too)
    assert ns.QuestNext(entry)[0].startswith("Fehlgeschlagen")
    entry.failed = None
    subs = [p.sub for p in ns.BuildPins().values() if p.kind == "obj"]
    assert "Prairie Wolf" in subs and "Plainstrider" not in subs


def test_a_german_count_first_objective_is_worded_without_the_games_slain_word():
    # 2026-11-30 review: Forever writes objectives count-first ("1/4 Präriewolf getötet"); the "getötet" stayed in the
    # step's words ("Kill Präriewolf getötet")
    L, ns = _boot("z400 a800 c800 t800")
    _log(L, 800, "Jagd in der Ebene", [("6/6 Ebenenschreiter getötet", True, "monster", 6, 6),
                                        ("1/4 Präriewolf getötet", False, "monster", 1, 4)])
    s = _step(ns)
    assert s.where.who == "Prairie Wolf" and "getötet" not in s.title and "Präriewolf" in s.title
    assert ns.KilledName("1/4 Präriewolf getötet") == "Präriewolf"


def test_english_is_as_it_was():
    L, ns = _boot("z400 a800 c800 t800", setup="")
    _log(L, 800, "Plains Hunt", [("Plainstrider slain: 6/6", True, "monster", 6, 6),
                                 ("Prairie Wolf slain: 1/4", False, "monster", 1, 4)])
    s = _step(ns)
    assert s.where.who == "Prairie Wolf"
    assert s.title.startswith("Kill Prairie Wolf") and s.title.endswith(" · 1/4")


def test_a_german_item_objective_finds_the_mob_that_drops_it_and_says_loot():
    L, ns = _boot("z400 a801 c801 t801")
    _log(L, 801, "Trophäen", [("Ebenenschreiterschnabel: 5/5", True, "item", 5, 5), ("Wolfsfang: 0/3", False, "item", 0, 3)])
    s = _step(ns)
    assert s.where.who == "Prairie Wolf"
    assert s.title.startswith("Erbeute Wolfsfang")


def test_without_the_logs_types_a_quest_of_one_kind_goes_by_place():
    # (an older client's log: no objective types)
    L, ns = _boot("z400 a801 c801 t801")
    _log(L, 801, "Trophäen", [("Ebenenschreiterschnabel: 5/5", True, None, 5, 5), ("Wolfsfang: 0/3", False, None, 0, 3)])
    assert _step(ns).where.who == "Prairie Wolf"


def test_objectives_done_in_one_spot_are_one_step_in_german_too():
    # pt.here went by name: on a German client the step had one objective of the two at the camp
    L, ns = _boot("z400 a802 c802 t802")
    _log(L, 802, "Ärger mit den Kolkar", [("Kolkarschufter getötet: 0/5", False, "monster", 0, 5),
                                          ("Kolkarläufer getötet: 0/3", False, "monster", 0, 3)])
    s = _step(ns)
    assert s.where.who in ("Kolkar Drudge", "Kolkar Outrunner")
    lines = list(s.lines.values())
    assert lines == ["Töte Kolkarschufter · 0/5", "Töte Kolkarläufer · 0/3"]


def test_counts_that_dont_agree_with_the_data_tell_nothing_and_the_quests_mobs_are_all_candidates():
    # (the k-th of a type is the k-th of the data's only when each count is the data's: else no target, never a wrong one)
    L, ns = _boot("z400 a800 c800 t800")
    _log(L, 800, "Jagd in der Ebene", [("Ebenenschreiter getötet: 6/6", True, "monster", 6, 6),
                                        ("Präriewolf getötet: 1/7", False, "monster", 1, 7)])
    entry = ns.QuestLogEntries()[1]
    assert len(ns.ObjectiveTargets(ns.Quest(800), entry.objectives)) == 0
    s = _step(ns)
    assert s.where.who in ("Plainstrider", "Prairie Wolf")       # one of its mobs (the loose fallback), not its giver
    assert not list(L.globals().MOCK.reported.values())


def test_the_target_button_goes_by_the_name_the_game_showed_for_that_npc():
    L, ns = _boot("z400 a800 c800 t800")
    _log(L, 800, "Jagd in der Ebene", [("Ebenenschreiter getötet: 6/6", True, "monster", 6, 6),
                                        ("Präriewolf getötet: 1/4", False, "monster", 1, 4)])
    cur = _step(ns)
    assert list(ns.GuideTargetNames(cur).values()) == []        # the English "Prairie Wolf" would find nothing
    L.execute("MOCK.units.target = { 'Creature-0-1-2-3-81-0000', 'Präriewolf' }; MOCK.fire('PLAYER_TARGET_CHANGED')")
    assert list(ns.GuideTargetNames(cur).values()) == ["Präriewolf"]
    assert L.globals().GoldfangDB.npcNames[81] == "Präriewolf"   # kept for the next session
    ns.UpdateGuideButtons()
    assert "/targetexact Präriewolf" in L.eval("GoldfangTargetButton:GetAttribute('macrotext')")
    # an English client: the data's names, nothing kept
    L.execute("MOCK.locale = 'enUS'")
    assert ns.NpcTargetName(81) == "Prairie Wolf"


def test_professions_by_skill_line_in_german():
    quests = {**_QUESTS, 100: dict(DB["quests"][100], skill=(186, 100)),    # Mining 100: yours
              103: dict(DB["quests"][103], zone=400, start={"n": [10]}, finish={"n": [10]}, skill=(333, 1))}   # Enchanting
    L, ns = _boot("z400 a103 t103 a100 c100 t100", quests=quests)
    L.execute("""GetNumSkillLines = function() return 1 end
      GetSkillLineInfo = function() return 'Bergbau', false, nil, 120, nil, nil, 150 end
      GetProfessions = function() return 1, 2 end
      GetProfessionInfo = function(i)
        if i == 1 then return 'Bergbau', 136248, 150, 150, 0, 0, 186 end
        return 'Kürschnerei', 134366, 60, 75, 0, 0, 393
      end""")
    assert [(p.name, p.rank) for p in ns.MyProfessions().values()] == [("Mining", 150), ("Skinning", 60)]
    live = ns.LiveProfessions()
    assert live["Mining"].max == 150 and live["Skinning"].rank == 60
    titles = [i.title for i in ns.ProfessionItems().values() if i.title]
    assert "Mining  150/150" in titles and "Skinning  60/75" in titles
    assert "Lerne Expert Mining (150/150)" in ns.ProfessionLine()
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                       # the miners' quest yours, the enchanters' not


def test_a_german_zone_and_subzone():
    L, ns = _boot("z400 a800 c800 t800")
    assert ns.CurrentZone() == "Thousand Needles"                 # by the map id, as the data names it
    L.execute("GetBindLocation = function() return 'Klingenhügel' end")
    assert ns.HomeStep(20, 400) is None                           # bound to this inn: no "make this inn your home"
    ns.RefreshTracker()
    ns.BuildPins()
    assert not list(L.globals().MOCK.reported.values())


def test_the_older_quest_list_goes_by_id_and_never_by_a_german_title():
    # GuideNotOffered went by the list's titles: on a German client none is the data's, so every quest that giver has
    # would have been "not offered" and passed over
    L, ns = _boot("z400 a100 c100 t100")
    L.execute("""MOCK.units.npc = { 'Creature-0-1-2-3-10-0000', 'Klippenwächter Langhorn' }
      GetNumActiveQuests = function() return 0 end
      GetNumAvailableQuests = function() return 1 end
      GetAvailableTitle = function() return 'Befriedet die Zentauren' end
      SelectAvailableQuest = function(i) MOCK.selected = i end""")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100
    ns.AutoAcceptEvent("QUEST_GREETING")
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100                         # a title alone: can't tell, nothing passed over
    # the quest's id from the list: offered, and auto-accept takes it
    L.execute("GetAvailableQuestInfo = function() return false, 0, false, false, 100 end")
    L.globals().GoldfangDB.settings.autoAccept = True
    ns.AutoVisitEnd()
    ns.AutoAcceptEvent("QUEST_GREETING")
    assert L.eval("MOCK.selected") == 1
    ns.GuideInvalidate()
    assert ns.GuideSteps(1)[1].st.q == 100
    # another quest's id: this one isn't offered, passed over
    L.execute("GetAvailableQuestInfo = function() return false, 0, false, false, 999 end; MOCK.selected = nil")
    L.globals().GoldfangDB.settings.autoAccept = False
    ns.AutoVisitEnd()
    ns.AutoAcceptEvent("QUEST_GREETING")
    ns.GuideInvalidate()
    first = ns.GuideSteps(1)[1]
    assert first is None or first.st.q != 100


def test_shipped_trainer_lists_are_english_only():
    # their names are an English client's spells: on another every one would read as one to train
    L, ns = _boot("z400 a800 c800 t800")
    q = L.eval("function(ns) return ns.qdb end")(ns)
    q.trainerLists = L.eval("{ ['WARRIOR:Orc'] = { ['Battle Shout|Rank 1'] = '1:10' } }")
    L.execute("GetNumSpellTabs = function() return 1 end; GetSpellTabInfo = function() return 'General', nil, 0, 1 end; "
              "GetSpellBookItemName = function() return 'Attack', '' end; IsPlayerSpell = function() return true end")   # (a spellbook with only Attack)
    ns.TrainBookReset()
    assert len(ns.TrainMissing(60) or {}) == 0
    L.execute("MOCK.locale = 'enUS'")
    ns.TrainBookReset()
    assert [m.name for m in (ns.TrainMissing(60) or L.eval("{}")).values()] == ["Battle Shout"]
