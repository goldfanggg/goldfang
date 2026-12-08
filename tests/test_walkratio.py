"""Stage 2 of the walking map: the route planner, its measure and the play-through walk the terrain (wowgold.walkratio,
from tools/terrain.py's tables of WoW Forever's own terrain)."""
import pytest

from wowgold import walkratio as WR

DUROTAR = 14


@pytest.mark.terrain
def test_the_walk_round_the_valley_of_trials_counts_more_than_the_straight_line():
    # 2026-12-01: from the Barrens' edge (Durotar 27.2, 74.5) Frang in the Valley of Trials, 848 yards in a straight line,
    # 2,825 round the mountains (2026-12-06, the quads' true slopes: about 2,000, 2.36 times); Razor Hill's trainer near
    # enough straight
    assert WR.factor(DUROTAR, (27.2, 74.5), (43.0, 69.0)) > 2.0
    assert WR.factor(DUROTAR, (27.2, 74.5), (52.0, 42.0)) < 1.4


@pytest.mark.terrain
def test_no_table_or_one_square_is_the_straight_line():
    assert WR.factor(999999, (10, 10), (90, 90)) == 1.0          # (a zone it hasn't)
    assert WR.factor(DUROTAR, (40.0, 40.0), (41.0, 41.0)) == 1.0  # (one lattice square)
    assert WR.factor(DUROTAR, None, (41.0, 41.0)) == 1.0


def test_without_the_tables_its_the_straight_line():
    assert WR.factor(DUROTAR, (27.2, 74.5), (43.0, 69.0)) == 1.0   # (the tests' default: conftest's _no_terrain)


@pytest.mark.terrain
def test_a_zone_id_where_a_map_id_was_asked_for_still_finds_its_lattice():
    # 2026-12-02 review: the builder's measure (routetime.hours) has no maps yet, so it asks by the Questie area; the
    # lookup by map missed and the terrain counted for nothing there
    assert WR.factor(DUROTAR, (27.2, 74.5), (43.0, 69.0), by_map=True) > 2.0
    assert WR.factor(1411, (27.2, 74.5), (43.0, 69.0), by_map=True) > 2.0     # (Durotar's game map id)
