"""A quest whose item only elites drop is an elite quest, as one that asks you to kill an elite is (2026-11-30 in game,
the owner at Ceasing Operations, the Clearcutter Key from the level 12 elite Venture Co. Clearcutter: "this quest is way
too hard its elites")."""
from wowgold import questdb as QD

ELITE, PLAIN, BOSS = 1, 0, 3
RANKS = {10: ELITE, 11: ELITE, 12: PLAIN, 13: BOSS, 14: ELITE}
FRIENDLY = {14: "AH"}   # an elite townsman who hands it over


def srow(key):
    nid = int(key.split("-")[2])
    return {6: RANKS.get(nid, PLAIN), 13: FRIENDLY.get(nid)}


def rows(drops, objects=None):
    data = {"X-Item-500-2": drops, "X-Item-500-3": objects}
    return lambda key: data.get(key)


def test_an_item_every_dropper_of_which_is_elite_is_an_elite_item():
    assert QD._elite_item(rows([10, 11]), srow, 500)
    assert QD._elite_item(rows([13]), srow, 500)          # a boss's


def test_one_ordinary_mob_that_drops_it_makes_it_ordinary():
    assert not QD._elite_item(rows([10, 12]), srow, 500)


def test_an_item_a_friendly_elite_hands_over_is_no_fight():
    assert not QD._elite_item(rows([14]), srow, 500)


def test_an_item_an_object_holds_or_nothing_drops_is_not_elite():
    assert not QD._elite_item(rows([10], objects=[900]), srow, 500)
    assert not QD._elite_item(rows(None), srow, 500)
    assert not QD._elite_item(rows([]), srow, 500)
