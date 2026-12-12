"""The page shapes (2026-12-10, docs/ui-review-plan.md step 1; the owner: "a lot of the options have the exact same
layout"): tiles, tabs, a table, a grid and a progress bar in the Details window's list, first on Review and Trophies."""
from tests.test_alts_raid_review import ALTS, boot, tab


def shown(L, kind):
    """the list's shapes of one kind on show"""
    return [f for f in L.execute(f"local o = {{}} for _, f in ipairs(GoldfangDetailsFrame.list.shapes.{kind}) do "
                                 f"if f._shown then o[#o + 1] = f end end return o").values()]


def test_review_has_its_numbers_on_top_and_its_parts_as_tabs():
    L, ns = boot(ALTS)
    # (the advice part: the scorecard; Review's resale results are Flips' since 2026-12-11)
    L.execute("local ns = ...; ns.ScorecardItems = function() return { { header = 'Advice scorecard' }, { title = 'Flips', sub = 'x' } } end", ns)
    rows = tab(L, "review", review_tab="week")
    assert rows[0].get("tiles") and [t["label"] for t in rows[0]["tiles"].values()] == ["Gold this week", "Best spot", "It paid"]
    assert rows[1].get("tabs") and rows[1]["active"] == "week"
    keys = [t["key"] for t in rows[1]["tabs"].values()]
    assert keys == ["week", "advice"]                                         # (only the parts it has)
    heads = [d.get("header") for d in rows if d.get("header")]
    assert "This week" in heads and "Advice scorecard" not in heads         # (one part at a time)
    # the tiles and the tab strip are drawn
    tiles = shown(L, "tiles")
    assert len(tiles) == 1 and L.eval("function(f) return f.boxes[1].value:GetText() end")(tiles[0])
    strip = shown(L, "tabs")[0]
    # a tab's click shows that part, and it's kept
    advice = next(b for b in strip.buttons.values() if b.key == "advice")
    L.eval("function(b) b._scripts.OnClick(b) end")(advice)
    assert L.execute("return GoldfangDB.settings.details.reviewTab") == "advice"
    heads = [d.header for d in L.execute("return GoldfangCurrentItems()").values() if d.header]
    assert "Advice scorecard" in heads and "This week" not in heads


def test_a_table_lines_up_columns_and_a_header_click_sorts_it():
    L, ns = boot(ALTS)
    tab(L, "review")
    L.execute("""GoldfangDetailsFrame.list:Set({ { table = { cols = { { label = 'Item', w = 3 }, { label = 'Profit', w = 1, right = true } },
      rows = { { cells = { 'Bronze Bar', '5s' }, sort = { 'Bronze Bar', 500 } }, { cells = { 'Iron Bar', '20s' }, sort = { 'Iron Bar', 2000 } },
               { cells = { 'Copper Bar', '1s' }, sort = { 'Copper Bar', 100 } } } } } })""")
    t = shown(L, "table")[0]
    cells = lambda: [r.cells[1]._text for r in t.trows.values() if r._shown]
    assert cells() == ["Bronze Bar", "Iron Bar", "Copper Bar"]               # (as given)
    profit = t.heads[2]
    L.eval("function(b) b._scripts.OnClick(b) end")(profit)                  # (a number column: biggest first)
    assert cells() == ["Iron Bar", "Bronze Bar", "Copper Bar"] and profit.fs._text.endswith(" v")
    L.eval("function(b) b._scripts.OnClick(b) end")(profit)                  # (again: the other way)
    assert cells() == ["Copper Bar", "Bronze Bar", "Iron Bar"]


def test_trophies_are_a_grid_lit_once_earned_and_the_career_a_bar():
    L, ns = boot(ALTS)
    L.execute("GoldfangDB.trophies = { pocket = { t = 1765000000, c = 'Tarn Ember - Doomhowl' } }")
    rows = tab(L, "trophies")
    assert rows[0].get("tiles")
    grid = shown(L, "grid")[0]
    lit = [c for c in grid.cells.values() if c._shown and c.lit]
    assert len(lit) == 1 and "Pocket change" in lit[0].tipLines[1]
    assert len([c for c in grid.cells.values() if c._shown]) == L.execute("local ns = ...; return #ns.TROPHIES", ns)
    assert shown(L, "progress")                                              # (the career's way to its next rank)
