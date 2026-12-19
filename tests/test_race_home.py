"""Whose quest is it (the guide review, 2026-12-16): on the quest data a release ships, no race is given another race's
starting-zone quests, by the route it follows, its class quests or the check of what it can take. 2026-12-15, the owner:
"this zephras quest is on my list, I assume that's a mistake, I'm a tauren"."""
import pytest

from tests.test_memory_pass import load

RACES = {"Horde": [("Orc", 2), ("Scourge", 5), ("Tauren", 6), ("Troll", 8)],
         "Alliance": [("Human", 1), ("Dwarf", 3), ("NightElf", 4), ("Gnome", 7)]}
CLASSES = [("Warrior", "WARRIOR", 1), ("Mage", "MAGE", 8)]


@pytest.mark.parametrize("faction", ["Horde", "Alliance"])
def test_no_race_gets_another_races_starting_zone(faction):
    L, ns = load(faction)
    check = L.eval("""function(ns)
      local GS = ns.GuideShared
      local bad = {}
      local S = ns.GuideParse()
      for i = 1, S.n do
        local q = math.floor(S.kq[i] / 8192)
        local Q = ns.Quest(q)
        if Q and not (Q.races and Q.races > 0) and ns.OtherRacesStart(Q) then bad[#bad + 1] = "route " .. q end
      end
      for _, c in ipairs(ns.GuideClassQuests and ns.GuideClassQuests() or {}) do
        local Q = c.q and ns.Quest(c.q) or c.Q
        if Q and ns.OtherRacesStart(Q) then bad[#bad + 1] = "class " .. Q.id end
      end
      return table.concat(bad, ", ") end""")
    for race, rid in RACES[faction]:
        for cname, ctoken, cid in CLASSES:
            L.execute(f"UnitRace = function() return '{race}', '{race}', {rid} end; "
                      f"UnitClass = function() return '{cname}', '{ctoken}', {cid} end")
            ns.GuideInvalidate()
            L.eval("function(ns) ns.GuideShared.steps = nil end")(ns)
            assert check(ns) == "", (race, cname)


def test_zephras_isles_quests_are_not_a_taurens_to_take():
    L, ns = load("Horde")
    L.execute("UnitRace = function() return 'Tauren', 'Tauren', 6 end; MOCK.lvl = 5")
    n = L.eval("""function(ns)
      local n, mine = 0, 0
      for q, Q in ns.Rows(ns.qdb.quests) do
        Q = ns.Quest(q)
        if Q and not (Q.races and Q.races > 0) and ns.OtherRacesStart(Q) then
          n = n + 1
          if ns.QuestEligible(Q, 14) then mine = mine + 1 end
        end
      end
      return n, mine end""")(ns)
    assert n[0] > 0 and n[1] == 0


def test_a_class_chain_begun_by_another_race_is_theirs():
    # 2026-12-16, a Night Elf warrior's play-through did Ironband's Compound (Ironforge): the data has it for the whole
    # Alliance, any one of the three races' level 10 quests before it, but it comes after Tormus Deepforge, the Dwarf's
    # and Gnome's (warcraft.wiki.gg: Muren Stormpike, Vejrek, Tormus Deepforge, Ironband's Compound, Grey Iron Weapons)
    L, ns = load("Alliance")
    L.execute("UnitClass = function() return 'Warrior', 'WARRIOR', 1 end")
    def notmine(race, rid, q):
        L.execute(f"UnitRace = function() return '{race}', '{race}', {rid} end")
        ns.MeReset()
        # (the chains as the guide's route has them: read before any pass, GuideRoute.lua's parse)
        return L.eval(f"function(ns) ns.GuideParse(); return ns.NotYourStart(ns.Quest({q})) end")(ns)
    assert notmine("NightElf", 4, 1681) and notmine("NightElf", 4, 1682) and notmine("Human", 1, 1681)
    assert not notmine("Dwarf", 3, 1681) and not notmine("Gnome", 7, 1682)
