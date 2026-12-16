"""The setup in one screen and a first look (2026-12-15, the engagement review's idea 3, the owner: "start these
first"): the welcome asks the route and Mount money (dungeon and group quests come up in the guide box), the tour is two
cards, and the setup ends on a card with your gold, what your bags would fetch and your next mount."""
import pytest

pytest.importorskip("lupa.lua51")
from tests.test_fun import boot   # noqa: E402

BAGS = """local ns = ...
MOCK.money = 123456                                                 -- 12g 34s 56c
ns.BagsForAH = function() return { { item = 2589, qty = 20, value = 30000 }, { item = 2770, qty = 10, value = 20000 } }, 50000 end
ns.VendorPrice = function(id) return id == 2589 and 100 or 500 end  -- (20 x 1s + 10 x 5s = 70s at a vendor)
GoldfangDB.firstLook = nil
"""


def card(L, ns):
    f = L.execute("local ns = ...; return ns.FunCardShown()", ns)
    return f, [str(x) for x in f.lines.values()] if f else []


def test_the_first_look_says_your_gold_your_bags_and_your_mount_once_a_character():
    L, ns = boot()
    L.execute(BAGS, ns)
    ns.FirstLook()
    f, lines = card(L, ns)
    assert f is not None and str(f.title.GetText(f.title)).endswith("Your first look|r")
    assert lines[0] == "You have 12g."
    assert lines[1] == "Your bags hold about 5g of things to sell on the auction house, where a vendor would pay 70s."
    assert lines[2].startswith("Your next mount, at level 40, needs about 100g.")
    assert lines[-1].startswith("Details > Gold has your mount money")
    assert f.line is None                                           # (nothing to copy: it's yours)
    L.execute("local ns = ...; ns.FunCardShown():Hide()", ns)
    assert ns.FirstLook() is None and L.execute("local ns = ...; return ns.FunCardShown()", ns) is None   # (once)
    # it shows with the fun cards turned off: it's the setup's end, not a fun card
    L.execute("GoldfangDB.firstLook = nil; GoldfangDB.settings.fun = false")
    assert ns.FirstLook() is not None


def test_empty_bags_and_no_gold_still_read_as_sentences():
    L, ns = boot()
    L.execute(BAGS, ns)
    L.execute("local ns = ...; MOCK.money = 0; ns.BagsForAH = function() return {}, 0 end", ns)
    lines = [str(x) for x in ns.FirstLookLines().values()]
    assert lines[0] == "You have no gold yet: your first quests pay some."
    assert lines[1] == "Nothing in your bags sells for clearly more on the auction house than at a vendor yet."


def test_the_setup_runs_welcome_then_the_two_card_tour_then_the_first_look():
    L, ns = boot()
    L.execute(BAGS, ns)
    L.execute("local ns = ...; GoldfangDB.tourDone = nil; GoldfangDB.welcomeDone = nil", ns)
    ns.WelcomeOpen()
    f = L.globals().GoldfangWelcomeFrame
    assert f.pick.dungeons is None and f.pick.group is None
    L.execute("local ns = ...; ns.ShareChoose = function() end", ns)
    L.execute("GoldfangWelcomeFrame.pick.share = 'none'")
    f.startButton._scripts.OnClick(f.startButton)
    assert L.execute("return GoldfangDB.settings.dungeonQuests") is None   # (asked in the box when one comes up)
    assert L.execute("return GoldfangTour:IsShown()")
    assert L.execute("local ns = ...; return ns.FunCardShown()", ns) is None
    for _ in range(2):
        L.execute("GoldfangTour.next._scripts.OnClick(GoldfangTour.next)")
    assert not L.execute("return GoldfangTour:IsShown()")
    f, lines = card(L, ns)
    assert f is not None and lines[0] == "You have 12g."
    # another character: the tour's done, so the welcome goes straight to the first look
    L.execute("local ns = ...; ns.FunCardShown():Hide(); GoldfangDB.firstLook = nil", ns)
    ns.TourDue()
    assert not L.execute("return GoldfangTour:IsShown()")
    assert L.execute("local ns = ...; return ns.FunCardShown()", ns) is not None
