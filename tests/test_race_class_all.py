"""Every race and class on Forever, on the quest data a release ships (2026-12-16, the owner: "run the tests with other
classes and races to see if there's any issues or misses"): the Class quests list has only yours and every one-class
quest of yours the route keeps, and nothing from another race's starting zone; the route keeps no step that's none of
yours there. Forever's pairs: Classic's, the six new ones (Orc mage, Troll warlock, Undead paladin, Gnome priest, Dwarf
shaman, Human hunter) and the Skyborne on both sides."""
import pytest

from tests.test_memory_pass import load

CLS = {"Warrior": 1, "Paladin": 2, "Hunter": 3, "Rogue": 4, "Priest": 5, "Shaman": 7, "Mage": 8, "Warlock": 9, "Druid": 11}
COMBOS = {
 "Horde": {("Orc", 2): "Warrior Hunter Rogue Shaman Warlock Mage", ("Scourge", 5): "Warrior Rogue Priest Mage Warlock Paladin",
           ("Tauren", 6): "Warrior Hunter Shaman Druid", ("Troll", 8): "Warrior Hunter Rogue Priest Shaman Mage Warlock",
           ("Skyborne", 34): "Warrior Hunter Rogue Druid Shaman"},
 "Alliance": {("Human", 1): "Warrior Paladin Rogue Priest Mage Warlock Hunter", ("Dwarf", 3): "Warrior Paladin Hunter Rogue Priest Shaman",
              ("NightElf", 4): "Warrior Hunter Rogue Priest Druid", ("Gnome", 7): "Warrior Rogue Mage Warlock Priest",
              ("Skyborne", 35): "Warrior Hunter Mage Rogue Druid"}}
CHECK = """function(ns)
  local GS = ns.GuideShared
  local out = { route = {}, cls = {}, miss = {}, absent = {}, n = 0, ncls = 0 }
  local S = ns.GuideParse()
  out.n = S.n
  for i = 1, S.n do
    local q = math.floor(S.kq[i] / 8192)
    local Q = ns.Quest(q)
    for _, a in ipairs(S.alts[i] or {}) do   -- (of alternatives, the one that's yours)
      local A = ns.Quest(a)
      if A and not ns.NotYourStart(A) and not (A.cls and A.cls > 0 and not ns.ClassIn(A.cls))
          and not (A.races and A.races > 0 and not ns.RaceIn(A.races)) then Q = A; break end
    end
    if Q then
      if ns.NotYourStart(Q) then out.route[#out.route + 1] = q .. " start" end
      if Q.cls and Q.cls > 0 and not ns.ClassIn(Q.cls) then out.route[#out.route + 1] = q .. " class" end
      if Q.races and Q.races > 0 and not ns.RaceIn(Q.races) then out.route[#out.route + 1] = q .. " race" end
    end
  end
  local listed = {}
  for _, c in ipairs(ns.GuideClassQuests() or {}) do
    local Q = c.q and ns.Quest(c.q)
    if Q then
      listed[Q.id] = true
      out.ncls = out.ncls + 1
      if ns.NotYourStart(Q) then out.cls[#out.cls + 1] = Q.id .. " start" end
      if not (Q.cls and Q.cls > 0 and ns.ClassIn(Q.cls)) then out.cls[#out.cls + 1] = Q.id .. " notclass" end
      if Q.races and Q.races > 0 and not ns.RaceIn(Q.races) then out.cls[#out.cls + 1] = Q.id .. " race" end
    end
  end
  for i = 1, S.n do   -- (a listed step's other alternatives: listed with it)
    local alts = S.alts[i]
    if alts then
      local any = false
      for _, a in ipairs(alts) do if listed[a] then any = true end end
      if any then for _, a in ipairs(alts) do listed[a] = true end end
    end
  end
  -- yours by the data (your class, your race or none, not another's start) and not listed
  for q in ns.Rows(ns.qdb.quests) do
    local Q = ns.Quest(q)
    if Q and Q.cls and Q.cls > 0 and ns.ClassIn(Q.cls) and not (Q.races and Q.races > 0 and not ns.RaceIn(Q.races))
        and not ns.NotYourStart(Q) and (Q.lvl or 0) <= 60 and not listed[q] then
      local t = q .. " " .. (Q.name or "?") .. " L" .. tostring(Q.lvl) .. " cls=" .. tostring(Q.cls)
      if S.acceptAt[q] or S.firstAt[q] then out.miss[#out.miss + 1] = t else out.absent[#out.absent + 1] = t end
    end
  end
  return out
end"""


@pytest.mark.parametrize("faction", ["Horde", "Alliance"])
def test_every_race_and_class_gets_its_own_class_quests_and_no_others(faction):
    L, ns = load(faction)
    check = L.eval(CHECK)
    bad = {}
    for (race, rid), classes in COMBOS[faction].items():
        for c in classes.split():
            L.execute(f"UnitRace = function() return '{race}', '{race}', {rid} end; "
                      f"UnitClass = function() return '{c}', '{c.upper()}', {CLS[c]} end; MOCK.lvl = 60")
            ns.MeReset()
            ns.GuideInvalidate()
            L.eval("function(ns) ns.GuideShared.steps = nil end")(ns)
            o = check(ns)
            assert o.ncls > 5, (race, c)
            # (a quest for several classes isn't a class quest: Vile Familiars, Armaments of War)
            miss = [m for m in o.miss.values() if bin(int(m.split("cls=")[1])).count("1") == 1]
            issues = list(o.cls.values()) + miss + [x for x in o.route.values() if x.endswith(" start")]
            if issues:
                bad[f"{race} {c}"] = issues
    assert not bad, bad
