"""Recipes Blizzard changed by hotfix (skillup.HOTFIX_COUNTS): the tables are made from the game's files, which don't have
its hotfixes (2026-12-22: the four flasks still planned at 30 herbs, 20 since 11 December)."""
import pytest

from wowgold import skillup


def one(spell, *reagents):
    return skillup.recipes({"RecipeData": {spell: {"skillLine": 171, "reagents": [{"itemID": i, "quantity": n} for i, n in reagents],
                                                   "output": {"itemID": 1, "quantity": 1}}}})[spell]["reagents"]


def test_an_old_count_becomes_the_new_one():
    assert one(17635, (8846, 30), (8925, 1), (13423, 10), (13468, 1)) == [(8846, 20), (8925, 1), (13423, 6), (13468, 1)]


def test_an_imbued_vial_becomes_a_crystal_one_only_where_it_did():
    assert one(1251734, (13463, 2), (18256, 1)) == [(13463, 2), (8925, 1)]
    assert one(999, (13463, 2), (18256, 1)) == [(13463, 2), (18256, 1)]


def test_tables_with_the_hotfix_in_or_changed_again_are_left_alone():
    assert one(17635, (8846, 20), (13423, 6)) == [(8846, 20), (13423, 6)]
    assert one(17635, (8846, 15), (13423, 10)) == [(8846, 15), (13423, 6)]


@pytest.mark.bundled
def test_every_hotfix_is_for_a_recipe_we_ship_and_its_old_count(tmp_path):
    """each spell is an Alchemy recipe with those mats, at either count (newer tables will have the new one)"""
    T = skillup.load(str(tmp_path))
    raw = {int(k): {x["itemID"]: x["quantity"] for x in v["reagents"]} for k, v in T["RecipeData"].items()
           if isinstance(v, dict) and v.get("skillLine") == 171}
    for spell, change in skillup.HOTFIX_COUNTS.items():
        for item, counts in change.items():
            assert raw[spell][item] in counts, (spell, item)
    assert all({18256, 8925} & set(raw[s]) for s in skillup.HOTFIX_SWAP)
    R = skillup.recipes(T)
    assert dict(R[17636]["reagents"])[13463] == 20 and dict(R[1250787]["reagents"]).get(8925) == 1
