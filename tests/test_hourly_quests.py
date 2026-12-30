"""Quests offered about once an hour stay off the leveling routes (2026-12-29, the route review)."""
from wowgold import journey as JY
from wowgold.questnotes import EXTRA, HOURLY


def test_a_quest_offered_once_an_hour_is_not_in_the_routes_pool():
    # 2026-12-26 in game, the owner: "ran all over the map for this guy", "just found him... no quest"
    assert HOURLY and HOURLY <= JY.POOL_OUT
    said = {q for q, note in EXTRA.items() if "once an hour" in note}
    assert said == HOURLY       # what the guide says about a quest and what the planner knows are the same fact
