"""Your own kills on tooltips (Kills.lua, 2026-12-26)."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA

ME = "Tarn - Ember"


def boot(loot=(), kills=None):
    L, ns = load_addon(DATA)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    L.eval("function(ns) ns.LootValue = function(id) return ({ [2592] = 80, [774] = 500 })[id] or 0 end end")(ns)
    db = L.globals().GoldfangDB
    db.loot = L.table(*loot)
    db.myKills = kills
    ns.KillsReady()
    return L, ns


def note(L, ns, npc, corpses=1, coin=0, k="mob", **items):
    row = L.table(t=1000, k=k, coin=coin, n=L.table_from({npc: corpses}), items=L.table_from({int(i[1:]): q for i, q in items.items()}))
    ns.KillNote(row)


def lines(t):
    import re
    return [re.sub(r"\|c\w{8}|\|r", "", f"{x[1]} | {x[2]}") for x in t.values()] if t else None


def test_the_first_time_it_starts_from_the_loot_log():
    rows = [f"100;{ME};mob;12;Durotar;2592:1;3100:1", f"101;{ME};mob;8;Durotar;;3100:1", f"102;{ME};node;0;Durotar;2770:2;",
            f"103;{ME};mob;5;Durotar;2592:2;3100:1,3101:1"]
    L, ns = boot(rows)
    m = ns.MyMob(3100)
    assert (m.n, m.coin) == (2, 10)                   # (two kinds of mob in one window: whose drop isn't known)
    assert m["items"][1].id == 2592 and m["items"][1].hits == 1
    assert ns.MyMob(3101) is None and ns.MyMob(2770) is None
    ns.KillsReady()                                    # (the next login: not counted twice)
    assert ns.MyMob(3100).n == 2


def test_a_mob_tooltip_says_what_it_gave_you():
    L, ns = boot()
    for i in range(75):
        note(L, ns, 3100, coin=10, **({"i2592": 1} if i < 24 else {}))
    m = ns.MyMob(3100)
    assert m.n == 75 and m.value == pytest.approx(10 + 24 / 75 * 80)
    out = lines(ns.MobLines(3100))
    assert out[0].startswith("75 looted | ~") and out[0].endswith(" each")
    assert out[1].endswith("| 32% (24 of 75)")
    assert ns.MobLines(999) is None


def test_few_corpses_are_called_rough():
    L, ns = boot()
    for _ in range(3):
        note(L, ns, 3100, i774=1)
    assert "rough" in lines(ns.MobLines(3100))[0]
    assert [ns.HowSure(n, h) for n, h in ((3, 3), (50, 2), (50, 5), (200, 5), (200, 20))] == ["rough", "rough", "fair", "fair", "solid"]


def test_one_lucky_drop_doesnt_beat_a_solid_rate():
    L, ns = boot()
    note(L, ns, 1, i774=1)
    note(L, ns, 1)
    note(L, ns, 1)                                     # 1 of 3: 33%
    for i in range(100):
        note(L, ns, 2, **({"i774": 1} if i < 30 else {}))   # 30 of 100
    assert [d.npc for d in ns.MyDrops(774).values()] == [2, 1]
    assert [d.sure for d in ns.MyDrops(774).values()] == ["solid", "rough"]


def test_an_item_tooltip_has_your_own_rate_once_there_is_enough_of_it():
    L, ns = boot()
    ns.QDrops = L.eval("function() return { 1, 0.05, 2, 2, 0.4, 2 } end")
    ns.QNpc = L.eval("function(id) return { name = 'Mob ' .. id, min = 10, max = 11 } end")
    ns.QWhere = None
    for i in range(5):
        note(L, ns, 1, i774=1)
    out = lines(ns.DropLines(774))
    assert out[0].endswith("| 40%") and "Mob 1" in out[1] and "yours" not in out[1]      # (5 looted: the data's stays)
    for i in range(45):
        note(L, ns, 1)
    out = lines(ns.DropLines(774))
    assert "Mob 1" in out[1] and out[1].endswith("| 10% yours, 5 of 50")
    # (a mob the data doesn't have: yours, said to be rough)
    note(L, ns, 7, i774=1)
    assert any("Mob 7" in x and x.endswith("(rough)") for x in lines(ns.DropLines(774)))


def test_stacks_and_reading_it_back():
    L, ns = boot()
    note(L, ns, 5, i2592=3)
    note(L, ns, 5, i2592=2)
    m = ns.MyMob(5)
    assert m["items"][1].hits == 2 and m.value == pytest.approx(5 / 2 * 80)
    assert L.eval("GoldfangDB.myKills[5]") == "2;0;1000;2592:2:5"


def test_only_so_many_mobs_are_kept_the_oldest_going_first():
    L, ns = boot(kills=None)
    kills = L.eval("function() local t = {}; for i = 1, 450 do t[i] = '1;0;' .. i .. ';' end return t end")()
    L.globals().GoldfangDB.myKills = kills
    ns.KillsReady()
    assert ns.MyMob(50) is None and ns.MyMob(51) is not None and ns.MyMob(450) is not None


def test_hovering_a_mob_and_the_setting_that_turns_it_off():
    L, ns = boot()
    note(L, ns, 3100, coin=10)
    tip = L.eval("""{ out = {}, AddLine = function(s, a) s.out[#s.out + 1] = a end,
      AddDoubleLine = function(s, a, b) s.out[#s.out + 1] = a .. ' | ' .. b end }""")
    hover = L.eval("function(ns, tip, g) ns.MobTooltip(tip, { guid = g }) return #tip.out end")
    assert hover(ns, tip, "Player-1-000000AA") == 0
    assert hover(ns, tip, "Creature-0-1-2-3-3100-0000ABCD") == 2
    L.execute("GoldfangDB.settings.tooltip = false")
    assert hover(ns, tip, "Creature-0-1-2-3-3100-0000ABCD") == 2
    L.execute("GoldfangDB.settings.tooltip = nil; issecretvalue = function() return true end")
    assert hover(ns, tip, "Creature-0-1-2-3-3100-0000ABCD") == 2


def test_looting_a_mob_in_play_counts_it():
    L, ns = boot()
    L.execute("""MOCK.fire('PLAYER_LOGIN'); IsFishingLoot = function() return false end
      GetNumLootItems = function() return 1 end; MOCK.bagc = {}
      GetLootSourceInfo = function() return 'Creature-0-1-2-3-3100-0000ABCD', 1 end""")
    L.eval("function(ns) ns.BagCounts = function() return MOCK.bagc end end")(ns)
    L.execute("MOCK.fire('LOOT_READY'); MOCK.bagc = { [2592] = 1 }; MOCK.fire('LOOT_CLOSED'); if MOCK.runTimers then MOCK.runTimers() end")
    m = ns.MyMob(3100)
    assert m is not None and m.n == 1 and m["items"][1].id == 2592
