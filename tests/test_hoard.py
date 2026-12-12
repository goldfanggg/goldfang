"""The Hoard (2026-12-10, docs/fun-design.md): the book of world-drop treasures and recipes found in the wild, built
from the Classic loot tables (tools/make_hoard.py, HoardData.lua); looting one collects it, Details > Hoard shows the
sets."""
from tests.test_fun import boot, chat


def test_the_book_is_built_and_shipped():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import make_hoard as H
    lua = (H.OUT).read_text(encoding="utf-8")
    assert "Treasures of level 10 to 19" in lua and "Enchanting recipes in the wild" in lua
    L, ns = boot()
    n = int(L.execute("local ns = ...; return #ns.HOARD", ns))
    assert n >= 10
    first = L.execute("local ns = ...; return ns.HOARD[1].items[1]", ns)
    assert int(first[1]) > 0 and str(first[2]) and int(first[3]) >= 1


def test_looting_a_treasure_collects_it_once_and_says_so():
    L, ns = boot()
    L.execute("GoldfangDB.hoard = nil; GoldfangDB.hoardSeeded = true")
    ns.TrophyCheck()                                                          # (login's check: new trophies caught up)
    L.execute("MOCK.chat = {}")
    item = int(L.execute("local ns = ...; return ns.HOARD[1].items[1][1]", ns))
    name = str(L.execute("local ns = ...; return ns.HOARD[1].items[1][2]", ns))
    ns.HoardLoot(L.eval("{ [%d] = 1 }" % item))
    lines = chat(L)
    assert any(f"the Hoard: {name}, 1 in " in c and "Treasures of level 10 to 19: 1 of" in c for c in lines), lines
    assert any("trophy: Treasure hunter" in c for c in lines)
    L.execute("MOCK.chat = {}")
    ns.HoardLoot(L.eval("{ [%d] = 1 }" % item))
    assert not any("the Hoard" in c for c in chat(L))                       # (once)
    ns.HoardLoot(L.eval("{ [2589] = 4 }"))                                    # (linen: not in the book)
    assert not chat(L)


def test_the_first_look_collects_the_loot_log_quietly_and_the_page_shows_sets():
    L, ns = boot()
    item = int(L.execute("local ns = ...; return ns.HOARD[2].items[1][1]", ns))
    L.execute("""local ns, item = ...
      GoldfangDB.hoard = nil; GoldfangDB.hoardSeeded = nil; MOCK.chat = {}
      ns.LootRow = function(row) return row end
      GoldfangDB.loot = { { t = 100, c = 'Someone', items = { [item] = 1 } } }""", ns, item)
    while ns.HoardSeedStep():                                                 # (the loot log, a slice a frame)
        pass
    items = list(ns.HoardItems().values())
    assert any("you'd found 1 treasure already" in c for c in chat(L))
    # (tiles, then the sets, since 2026-12-10; an open set is its bar and a grid of its items, lit once found)
    assert items[0].tiles and items[0].tiles[1].value.startswith("1 of ")
    assert items[1].header == "The Hoard" and items[1].note.startswith("1 of ")
    sets = [i for i in items if i.pill and " of " in str(i.pill)]
    assert len(sets) >= 10 and str(sets[1].pill).startswith("1 of ")
    sets[1].onClick()
    opened = list(ns.HoardItems().values())
    grid = next(i for i in opened if i.grid)
    lit = [c for c in grid.grid.values() if c.lit]
    assert len(lit) == 1 and lit[0].item and "Found" in list(lit[0].tip.values())[1]
    assert any(i.progress is not None for i in opened) and len(opened) > len(items)
