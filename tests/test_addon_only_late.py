"""A player who installs Goldfang at 52 or 60, with no companion (2026-12-21, the addon-only review past level 40; the
owner: "do what you can without me"): a level 60 with 600g was offered "Mount at 40, 100g", Plan then called the goal
done while Mount money said 232g short of the epic mount, and Plan's quest gold stopped at 60 where Mount money's
counts the route's level 60 quests."""
import re

from tests.test_addon_only_newbie import boot, page
from wowgold import dryrun as D


def _texts(L, ns, key):
    return page(L, ns, key)[1]


def test_from_40_the_suggested_goal_is_the_epic_mount_and_plan_agrees_with_mount_money():
    L, ns = boot("Orc", level=60, money=6000000, zone="Winterspring")
    today = _texts(L, ns, "today")
    assert any(t.startswith("Pick a goal: Epic mount at 60 suggested | 1,000g 00s by level 60") for t in today), today
    plan = next(t for t in _texts(L, ns, "plan") if t.startswith("600g of 1,000g by level 60"))
    gold = _texts(L, ns, "gold")
    short = next(t for t in gold if re.match(r"~\d+g short \|", t))
    assert "done" not in plan.split(" | ")[-1]
    # (the same gold left to make on both)
    left = re.search(r"leaves about (\d+)g to make", plan)
    assert left and short.startswith(f"~{left.group(1)}g short"), (plan, short)
    assert "speeds up as you level" not in short                    # (no more leveling at 60)


def test_below_40_the_suggestion_is_still_riding_at_40():
    L, ns = boot("Orc")
    assert any(t.startswith("Pick a goal: Mount at 40 suggested | 100g 00s by level 40") for t in _texts(L, ns, "today"))


def test_a_level_52_has_the_epic_mount_suggested_and_plan_counts_the_route_like_mount_money():
    L, ns = boot("Orc", level=52, money=1500000, zone="Burning Steppes")
    L.execute("IsMounted = function() return true end")             # (it rides; on foot, riding comes first: test_advice_review)
    plan = next(t for t in _texts(L, ns, "plan") if t.startswith("150g of 1,000g by level 60"))
    head = next(t for t in _texts(L, ns, "gold") if t.startswith("150g of 1,000g by level 60"))
    paid = lambda t: re.search(r"pay (?:about |~)(\d+)g more", t).group(1)
    assert paid(plan) == paid(head), (plan, head)


def test_at_60_the_route_question_says_what_each_route_does_there():
    L, ns = boot("Orc", level=60, money=6000000, zone="Winterspring")
    q = next(t for t in _texts(L, ns, "today") if t.startswith("Which route?"))
    assert "Fastest: the quests that pay best for your time, toward your epic mount" in q
    assert "Every quest: zone by zone, for reputation and finishing zones" in q and "to 60" not in q
    L, ns = boot("Orc")
    q = next(t for t in _texts(L, ns, "today") if t.startswith("Which route?"))
    assert "Fastest: the best quests for your time, to 60" in q


def test_the_welcome_at_60_offers_the_routes_in_level_60_words():
    L, ns = boot("Orc", level=60, money=6000000, zone="Winterspring")
    L.execute("local ns = ...; if not GoldfangWelcomeFrame then ns.WelcomeOpen() end", ns)
    texts = [str(t) for t in L.execute("""local o = {}
        for _, fs in ipairs(MOCK.fonts) do if fs._text then o[#o + 1] = fs._text end end
        return o""").values()]
    assert any("Fastest: the quests that pay best for your time, toward your epic mount" in t for t in texts)
    assert not any("Fastest: the best quests for your time, to 60" in t for t in texts)
