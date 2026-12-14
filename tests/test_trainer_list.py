"""Your class trainer's own list, recorded (2026-11-27 in game, the owner on a level 8 paladin at Hilda the Breaker:
"nothing to train", the guide said train; "other addons are aware of this"; "yes build the trainer list recording").
Forever's class spells aren't Classic's, so the window's list (every level, with the level each needs) is kept and
checked against your spellbook."""
import pytest
lupa = pytest.importorskip("lupa.lua51")

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP

# the Classic list says two spells by level 8 (one Forever doesn't have); the trainer says otherwise
CLASSIC = {"WARRIOR": "1:10:348,4:100:172,8:100:1973,10:300:1120"}
TRAINER = """
MOCK.services = {
  { 'Immolate', 'Rank 1', 'used', 1, 10 },
  { 'Corruption', 'Rank 1', 'used', 4, 100 },
  { 'Holy Strike', 'Rank 1', 'used', 6, 100 },
  { 'Seal of Fury', 'Rank 1', 'unavailable', 10, 300 },
  { 'Holy Strike', 'Rank 2', 'unavailable', 12, 800, 'Holy Strike (Rank 1)' },
  { 'Divine Thing', '', 'unavailable', 12, 800, 'Divine Talent' },
}
GetNumTrainerServices = function() return #MOCK.services end
GetTrainerServiceInfo = function(i) local s = MOCK.services[i]; return s[1], s[2], s[3] end
GetTrainerServiceLevelReq = function(i) return MOCK.services[i][4] end
GetTrainerServiceCost = function(i) return MOCK.services[i][5] end
GetTrainerServiceNumAbilityReq = function(i) return MOCK.services[i][6] and 1 or 0 end
GetTrainerServiceAbilityReq = function(i, j) return MOCK.services[i][6], false end
MOCK.book = { { 'Immolate', 'Rank 1' }, { 'Corruption', 'Rank 1' }, { 'Holy Strike', 'Rank 1' } }
GetNumSpellTabs = function() return 1 end
GetSpellTabInfo = function(t) return 'General', nil, 0, #MOCK.book end
GetSpellBookItemName = function(i) return MOCK.book[i][1], MOCK.book[i][2] end
"""


def boot(level=8):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, trainSpells=CLASSIC,
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.known = { [348] = true, [172] = true }; IsPlayerSpell = function(id) return MOCK.known[id] == true end
      MOCK.names = { [348] = 'Immolate', [172] = 'Corruption', [1973] = 'Old Classic Spell', [1120] = 'Drain Soul' }
      GetSpellInfo = function(id) return MOCK.names[id] end
      MOCK.lvl = %d; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""" % level)
    return L, ns


def train(ns):
    return next((s for s in ns.GuideSteps(3).values() if s.st.k == "train"), None)


def test_the_trainers_list_is_recorded_and_used_over_the_classic_one():
    L, ns = boot(8)
    assert train(ns) is not None and "Old Classic Spell" in train(ns).why      # the Classic list: a spell Forever hasn't
    L.execute(TRAINER + "MOCK.fire('TRAINER_SHOW')")
    rec = ns.TrainerList()
    assert rec is not None and rec.s["Holy Strike|Rank 2"] == "12:800:Holy Strike (Rank 1)"
    assert rec.s["Immolate|Rank 1"] == "1:10:u"
    ns.GuideInvalidate()
    assert train(ns) is None                                                     # nothing due by 8 on the trainer's list
    # at 10 (the window shut): Seal of Fury, not the Classic level 10 spell
    L.execute("MOCK.lvl = 10"); ns.GuideInvalidate()
    assert "Seal of Fury" in train(ns).why and "Drain Soul" not in train(ns).why
    # at 12: Holy Strike rank 2 (you have rank 1); not the spell whose talent you haven't taken
    L.execute("MOCK.lvl = 12"); ns.GuideInvalidate()
    why = train(ns).why
    assert "Holy Strike" in why and "Divine Thing" not in why
    L.execute("table.insert(MOCK.book, { 'Divine Talent', '' }); MOCK.fire('SPELLS_CHANGED')"); ns.GuideInvalidate()
    assert "Divine Thing" in train(ns).why or "and 1 more" in train(ns).why
    # learned (the spellbook may show only the highest rank): gone
    L.execute("MOCK.book = { { 'Holy Strike', 'Rank 2' }, { 'Seal of Fury', 'Rank 1' }, { 'Divine Talent', '' }, { 'Divine Thing', '' } }"
              "; MOCK.fire('SPELLS_CHANGED')"); ns.GuideInvalidate()
    assert train(ns) is None


def test_gf_train_says_what_it_read_and_whats_due():
    L, ns = boot(8)
    L.execute(TRAINER + "MOCK.fire('TRAINER_SHOW')")
    L.execute("MOCK.lvl = 10"); ns.GuideInvalidate()
    ns.TrainReport()
    chat = "\n".join(L.eval("MOCK.chat").values())
    assert "your trainer's list, 6 spells" in chat and "Due by level 10: Seal of Fury Rank 1 (10)" in chat
    assert "6 lines, 6 spells read, your class trainer, available ones shown" in chat


def test_the_window_filter_hiding_available_ones_still_records():
    L, ns = boot(8)
    L.execute(TRAINER + "GetTrainerServiceTypeFilter = function(k) return k ~= 'available' end; MOCK.fire('TRAINER_SHOW')")
    assert ns.TrainerList() is not None


# ---- 2026-11-28, the owner: a list one character recorded helps every character of that class and race. The
# companion reads GoldfangDB.trainerLists, drops the "known" marks (one character's) and ships the lists in Quests.lua

SV = """GoldfangDB = {
  ["trainerLists"] = {
    ["WARRIOR:Orc"] = { ["at"] = 2000, ["who"] = "Tarn Ember", ["s"] = {
      ["Immolate|Rank 1"] = "1:10:u",
      ["Divine Thing|"] = "12:800:u:Divine Talent",
      ["Holy Strike|Rank 2"] = "12:800:Holy Strike (Rank 1)",
      ["Seal of Fury|Rank 1"] = "10:300",
      ["Bad Row|Rank 1"] = "ten:300",
    } },
    ["WARRIOR:?"] = { ["at"] = 2000, ["s"] = { ["Immolate|Rank 1"] = "1:10" } },
  },
}
"""


def test_the_companion_reads_the_lists_without_anyones_known_marks(tmp_path):
    from wowgold.db import connect
    from wowgold import ingest
    p = tmp_path / "Goldfang.lua"
    p.write_text(SV, encoding="utf-8")
    con = connect(tmp_path / "db.sqlite")
    assert ingest.ingest_addon(con, p)["trainer_spells"] == 4
    lists = ingest.trainer_lists(con)
    assert list(lists) == ["WARRIOR:Orc"]                       # (a race the game didn't give: no one's list)
    assert lists["WARRIOR:Orc"] == {"Immolate|Rank 1": "1:10", "Divine Thing|": "12:800:Divine Talent",
                                    "Holy Strike|Rank 2": "12:800:Holy Strike (Rank 1)", "Seal of Fury|Rank 1": "10:300"}
    # another visit (another account's saved data): the newer one wins per spell, an older one changes nothing
    ingest.ingest_trainer_lists(con, {"trainerLists": {"WARRIOR:Orc": {"at": 3000, "s": {"Seal of Fury|Rank 1": "12:350"}}}})
    ingest.ingest_trainer_lists(con, {"trainerLists": {"WARRIOR:Orc": {"at": 1000, "s": {"Seal of Fury|Rank 1": "8:1",
                                                                                         "Holy Strike|Rank 2": "2:2"}}}})
    lists = ingest.trainer_lists(con)["WARRIOR:Orc"]
    assert lists["Seal of Fury|Rank 1"] == "12:350" and lists["Holy Strike|Rank 2"] == "12:800:Holy Strike (Rank 1)"
    # no character's name anywhere in what ships
    out = QD.render(dict(DB, trainerLists=ingest.trainer_lists(con)), 0)
    assert "Tarn" not in out and "Ember" not in out


def test_quests_lua_ships_them_and_the_release_package_doesnt():
    import inspect
    from wowgold import release
    out = QD.render(dict(DB, trainerLists={"WARRIOR:Orc": {"Seal of Fury|Rank 1": "10:300",
                                                           "Holy Strike|Rank 2": "12:800:Holy Strike (Rank 1)"}}), 0)
    assert ('ns.qdb.trainerLists = {["WARRIOR:Orc"]={["Holy Strike|Rank 2"]="12:800:Holy Strike (Rank 1)",'
            '["Seal of Fury|Rank 1"]="10:300"}}') in out
    assert "ns.qdb.trainerLists = {}" in QD.render(DB, 0)
    assert "own_trainers=True" in inspect.getsource(release.build_quests)   # (2026-11-28, the owner: ship them)
    src = inspect.getsource(QD.build)
    assert src.index("if own_trainers:") < src.index("trainer_lists(con)") < src.index('"trainerLists": recorded')


SHIPPED = {"WARRIOR:Orc": {"Immolate|Rank 1": "1:10", "Corruption|Rank 1": "4:100", "Holy Strike|Rank 1": "6:100",
                           "Seal of Fury|Rank 1": "10:300", "Holy Strike|Rank 2": "12:800:Holy Strike (Rank 1)",
                           "Divine Thing|": "12:800:Divine Talent"}}


def boot_shipped(level, lists=SHIPPED, classic=CLASSIC):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 c100 t100"}, trainSpells=classic, trainerLists=lists,
              svc={"ClassWarrior": "11@H@Thork@" + QD._spraw(DB["npcs"][11]["spawns"])})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute(TRAINER + """
      MOCK.services = {}
      MOCK.known = { [348] = true, [172] = true }; IsPlayerSpell = function(id) return MOCK.known[id] == true end
      MOCK.names = { [348] = 'Immolate', [172] = 'Corruption', [1973] = 'Old Classic Spell', [1120] = 'Drain Soul',
        [2000] = 'Human Thing' }
      GetSpellInfo = function(id) return MOCK.names[id] end
      MOCK.lvl = %d; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""" % level)
    return L, ns


def report(L, ns):
    L.execute("MOCK.chat = {}")
    ns.TrainReport()
    return "\n".join(L.eval("MOCK.chat").values())


def test_a_shipped_list_guides_a_character_that_never_opened_the_trainer():
    L, ns = boot_shipped(8)
    assert ns.TrainerList() is None
    assert train(ns) is None                                        # not the Classic list's spell Forever hasn't
    L.execute("MOCK.lvl = 10"); ns.GuideInvalidate()
    assert "Seal of Fury" in train(ns).why and "Drain Soul" not in train(ns).why
    L.execute("MOCK.lvl = 12"); ns.GuideInvalidate()
    assert "Holy Strike" in train(ns).why and "Divine Thing" not in train(ns).why   # (its talent: you haven't it)
    chat = report(L, ns)
    assert "Training: your other characters' trainer list (Warrior, Orc), 6 spells" in chat
    assert "Past level 12: the Classic list." in chat


def test_another_race_of_the_class_uses_its_list_but_not_that_races_own_spells():
    # 2026-11-28, the owner: "should be the same across races". A Human's list for an Orc: the class's spells, not the
    # Human-only one (the Classic list marks it: race mask 1, Human)
    human = dict(SHIPPED["WARRIOR:Orc"], **{"Human Thing|Rank 1": "10:300"})
    L, ns = boot_shipped(8, {"WARRIOR:Human": human}, {"WARRIOR": CLASSIC["WARRIOR"] + ",10:300:2000:1"})
    assert train(ns) is None                                          # not the Classic list's spell Forever hasn't
    L.execute("MOCK.lvl = 10"); ns.GuideInvalidate()
    why = train(ns).why
    assert "Seal of Fury" in why and "Human Thing" not in why


def test_your_own_reading_wins_over_the_shipped_list():
    L, ns = boot_shipped(10)
    assert "Seal of Fury" in train(ns).why
    # your trainer says Seal of Fury is at 14 here, and lists a spell the shipped list hasn't
    L.execute("""MOCK.services = {
      { 'Seal of Fury', 'Rank 1', 'unavailable', 14, 300 },
      { 'Battle Shout', 'Rank 1', 'available', 10, 100 },
      { 'Immolate', 'Rank 1', 'used', 1, 10 },
    }
    MOCK.fire('TRAINER_SHOW')""")
    ns.GuideInvalidate()
    why = train(ns).why
    assert "Battle Shout" in why and "Seal of Fury" not in why
    chat = report(L, ns)
    assert "Training: your trainer's list, 3 spells" in chat
    assert "; 4 more from your other characters' trainer list (Warrior, Orc)." in chat     # (merged: the rest still count)


def test_another_characters_known_marks_on_this_account_are_not_yours():
    L, ns = boot_shipped(10, {})
    L.execute("""GoldfangDB.trainerLists = { ['WARRIOR:Orc'] = { at = 0, who = 'Lira Ember', s = {
      ['Seal of Fury|Rank 1'] = '10:300:u', ['Divine Thing|'] = '10:800:u:Divine Talent', ['Immolate|Rank 1'] = '1:10:u' } } }""")
    ns.GuideInvalidate()
    why = train(ns).why
    assert "Seal of Fury" in why and "Divine Thing" not in why      # (Lira knew both; you haven't the talent)
    assert "Training: your other characters' trainer list (Warrior, Orc), 3 spells" in report(L, ns)
    # your own visit (its filter showing only some): the rest lose Lira's marks, and the list is yours from now on
    L.execute("""MOCK.services = { { 'Battle Shout', 'Rank 1', 'available', 10, 100 }, { 'Immolate', 'Rank 1', 'used', 1, 10 } }
      MOCK.fire('TRAINER_SHOW')""")
    rec = ns.TrainerList()
    assert rec.who == "Tarn Ember" and rec.s["Seal of Fury|Rank 1"] == "10:300"
    assert rec.s["Divine Thing|"] == "10:800:Divine Talent" and rec.s["Battle Shout|Rank 1"] == "10:100"
    assert rec.s["Immolate|Rank 1"] == "1:10:u"                      # (yours now)
    assert "Training: your trainer's list, 4 spells" in report(L, ns)


def test_a_known_spell_keeps_what_it_needs_first():
    L, ns = boot_shipped(8, {})
    L.execute("""MOCK.services = { { 'Divine Thing', '', 'used', 12, 800, 'Divine Talent' }, { 'Immolate', 'Rank 1', 'used', 1, 10 } }
      MOCK.fire('TRAINER_SHOW')""")
    assert ns.TrainerList().s["Divine Thing|"] == "12:800:u:Divine Talent"


def test_with_no_spell_names_from_the_game_your_class_trainer_is_known_by_who_it_is():
    # 2026-12-01 in game, a level 8 warrior at Krang Stonehoof, every spell listed needing level 10+: the step stayed.
    # Forever's GetSpellInfo gives nothing ("/dump GetSpellInfo(2687)": no value), so the trainer was never taken for
    # your class's ("ours" false) and nothing it showed was kept
    L, ns = boot(8)
    L.execute("GetSpellInfo = function() return nil end")
    assert train(ns) is not None                                                  # (the Classic list: due)
    services = TRAINER.replace("'used', 1, 10", "'unavailable', 10, 10").replace("'used', 4, 100", "'unavailable', 10, 100") \
                      .replace("'used', 6, 100", "'unavailable', 10, 100")
    # at someone else first (not on your class's list): nothing kept
    L.execute(services + "UnitGUID = function() return 'Creature-0-0-0-0-99-0' end; MOCK.fire('TRAINER_SHOW')")
    assert ns.TrainerList() is None
    # at Thork, your class's trainer by id: kept, and nothing to learn by 8, so no step
    L.execute("UnitGUID = function() return 'Creature-0-0-0-0-11-0' end; MOCK.fire('TRAINER_SHOW')")
    assert ns.TrainerList() is not None and L.eval("GoldfangDB.trainerRead.ours") is True
    ns.GuideInvalidate()
    assert train(ns) is None


def test_a_spells_name_comes_from_the_newer_call_when_the_old_one_gives_nothing():
    L, ns = boot(8)
    L.execute("GetSpellInfo = function() return nil end; C_Spell = C_Spell or {}; "
              "C_Spell.GetSpellName = function(id) return id == 2687 and 'Bloodrage' or nil end")
    assert ns.SpellName(2687) == "Bloodrage" and ns.SpellName(1) is None and ns.SpellName(None) is None


# ---- 2026-12-05: Forever's client gives a trainer line as today's game does (name, kind, icon, level), not Classic's
# (name, rank, kind): every list recorded on Forever was keyed "Battle Shout|available", its ranks lost
FOREVER = """
MOCK.services = {
  { 'Immolate', 'used', 136197, 1, 10 },
  { 'Corruption', 'used', 136118, 4, 100 },
  { 'Holy Strike', 'used', 135891, 6, 100 },
  { 'Seal of Fury', 'unavailable', 135924, 10, 300 },
  { 'Holy Strike', 'unavailable', 135891, 12, 800, 'Holy Strike (Rank 1)' },
  { 'Holy Strike', 'unavailable', 135891, 20, 2000, 'Holy Strike (Rank 2)' },
}
"""


def test_forevers_trainer_lines_are_read_in_their_own_order():
    L, ns = boot(8)
    L.execute(TRAINER + FOREVER + "MOCK.fire('TRAINER_SHOW')")
    s = dict(ns.TrainerList().s)
    assert not any(k.endswith(("|used", "|available", "|unavailable")) for k in s)
    assert s["Holy Strike|Rank 1"] == "6:100:u" and s["Holy Strike|Rank 2"] == "12:800:Holy Strike (Rank 1)"
    assert s["Holy Strike|Rank 3"] == "20:2000:Holy Strike (Rank 2)" and s["Immolate|"] == "1:10:u"
    L.execute("MOCK.lvl = 12"); ns.GuideInvalidate()
    assert "Holy Strike" in train(ns).why                                    # (rank 2 due: you have rank 1)


def test_rows_recorded_the_wrong_way_round_are_dropped():
    L, ns = boot(12)
    L.execute("""GoldfangDB.trainerLists = { ['WARRIOR:Orc'] = { at = 1, s = { ['Holy Strike|unavailable'] = '20:2000:Holy Strike (Rank 2)',
      ['Holy Strike|available'] = '12:800:Holy Strike (Rank 1)' } } }""")
    ns.GuideInvalidate()
    # (the old list counts for nothing: the Classic one's level 10 spell is due, as with no list at all)
    assert "Drain Soul" in train(ns).why
    L.execute(TRAINER + FOREVER + "MOCK.fire('TRAINER_SHOW')")
    assert not any(k.endswith("available") for k in dict(ns.TrainerList().s))


def test_the_companion_never_ships_rows_read_the_wrong_way_round(tmp_path):
    from wowgold.db import connect
    from wowgold import ingest
    p = tmp_path / "Goldfang.lua"
    p.write_text("""GoldfangDB = { ["trainerLists"] = { ["WARRIOR:Orc"] = { ["at"] = 2000, ["s"] = {
      ["Battle Shout|available"] = "12:900:Battle Shout (Rank 1)", ["Battle Shout|Rank 2"] = "12:900:Battle Shout (Rank 1)" } } } }""",
                 encoding="utf-8")
    con = connect(tmp_path / "db.sqlite")
    ingest.ingest_addon(con, p)
    con.execute("INSERT INTO addon_trainer_lists VALUES ('WARRIOR:Orc', 'Charge|unavailable', 46, 32000, '', 1)")
    assert ingest.trainer_lists(con) == {"WARRIOR:Orc": {"Battle Shout|Rank 2": "12:900:Battle Shout (Rank 1)"}}


def test_what_the_trainer_doesnt_offer_is_passed_over_and_its_nothing_to_learn_doesnt_come_back_near_one():
    # 2026-12-12 in game, the owner at 28 in Brill, 35 yards from the warrior trainer, whose window had nothing till 30:
    # "telling me to train when I have nothing to train". A spell on the recorded list (a passive) read as unknown from
    # the spellbook, and the step the trainer had put off came back on walking up to one (the Skip's TRAIN_BACK)
    L, ns = boot(20)
    L.execute("GetMoney = function() return 100000 end")
    L.execute(TRAINER + """MOCK.services = {
        { 'Immolate', 'Rank 1', 'used', 1, 10 },
        { 'Dual Wield', '', 'available', 20, 3400 },
        { 'Berserker Rage', '', 'unavailable', 30, 12000 } }
      MOCK.fire('TRAINER_SHOW')""")
    assert ns.TrainerList().s["Dual Wield|"] == "20:3400"
    # learned, but the spellbook doesn't list it by that name (a passive): due by the list
    L.execute("MOCK.lvl = 28"); ns.GuideInvalidate()
    assert train(ns) is not None and "Dual Wield" in train(ns).why
    # at the trainer: nothing to learn till 30 (Forever's window hides what you know)
    L.execute("""MOCK.services = { { 'Immolate', 'Rank 1', 'used', 1, 10 }, { 'Berserker Rage', '', 'unavailable', 30, 12000 } }
      MOCK.fire('TRAINER_SHOW')""")
    ns.GuideInvalidate()
    assert train(ns) is None and not any(m.name == "Dual Wield" for m in ns.TrainMissing(28).values())
    # off questing, then back by a trainer: still nothing (it was the trainer that said so, not your Skip)
    L.execute("MOCK.trainYards = 2000")
    ns.NearestService = L.eval("function(kind) return { who = 'Thork', area = 400, x = 50, y = 50 }, MOCK.trainYards end")
    for yards in (2000, 30):
        L.execute("MOCK.trainYards = %d; MOCK.gametime = (MOCK.gametime or 0) + 5" % yards)
        assert ns.TrainDue() is None
    # at 30, something new: the step, without the spell the trainer didn't offer
    L.execute("MOCK.lvl = 30"); ns.GuideInvalidate()
    t = ns.TrainDue()
    assert t is not None and "Berserker Rage" in t.why and "Dual Wield" not in t.why
    # offered again (a reset, a respec): due again
    L.execute("""MOCK.services = { { 'Immolate', 'Rank 1', 'used', 1, 10 }, { 'Dual Wield', '', 'available', 20, 3400 },
        { 'Berserker Rage', '', 'available', 30, 12000 } }
      MOCK.fire('TRAINER_SHOW')""")
    assert any(m.name == "Dual Wield" for m in ns.TrainMissing(30).values())


def test_forevers_spellbook_is_read_with_the_newer_calls_and_an_unread_one_isnt_nothing_known():
    # 2026-12-13 in game, the owner's level 29 warrior, "/gf train": every spell from 18 to 28 due (Execute, Revenge,
    # Thunder Clap Rank 3...) and "Learn new spells at your class trainer" by every trainer. Forever's spellbook is read
    # with C_SpellBook; the Classic calls gave nothing, so nothing read as known
    L, ns = boot(20)
    L.execute("GetMoney = function() return 100000 end")
    L.execute(TRAINER + """MOCK.services = {
        { 'Immolate', 'Rank 1', 'used', 1, 10 },
        { 'Holy Strike', 'Rank 2', 'available', 12, 800, 'Holy Strike (Rank 1)' },
        { 'Execute', 'Rank 1', 'available', 20, 3400 } }
      MOCK.fire('TRAINER_SHOW')""")
    # learned since; the game's spellbook is today's: no GetNumSpellTabs, C_SpellBook instead
    L.execute("""GetNumSpellTabs, GetSpellTabInfo, GetSpellBookItemName = nil, nil, nil
      MOCK.book = { { 'Attack', '' }, { 'Immolate', 'Rank 1' }, { 'Holy Strike', 'Rank 2' }, { 'Execute', 'Rank 1' } }
      Enum = Enum or {}; Enum.SpellBookSpellBank = { Player = 0, Pet = 1 }
      C_SpellBook = { GetNumSpellBookSkillLines = function() return 1 end,
        GetSpellBookSkillLineInfo = function(t) return { itemIndexOffset = 0, numSpellBookItems = #MOCK.book } end,
        GetSpellBookItemName = function(i, bank) return MOCK.book[i][1], MOCK.book[i][2] end }
      MOCK.lvl = 29""")
    ns.TrainBookReset(); ns.GuideInvalidate()
    assert ns.TrainBookRead()
    assert [m.name for m in ns.TrainMissing(29).values() if m.name] == []
    # a spell you really haven't learned is still due
    L.execute("table.remove(MOCK.book)"); ns.TrainBookReset(); ns.GuideInvalidate()
    assert [m.name for m in ns.TrainMissing(29).values() if m.name] == ["Execute"]
    # a spellbook that can't be read at all: can't tell, so nothing on the recorded list is due
    L.execute("C_SpellBook = nil"); ns.TrainBookReset(); ns.GuideInvalidate()
    assert not ns.TrainBookRead()
    assert [m.name for m in ns.TrainMissing(29).values() if m.name] == []
