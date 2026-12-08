"""Quest items no quest needs any more (2026-12-06 in game, the owner: "anything in my bags I can drop and are no longer
needed for quests?", after "I have a lot of quest items stacking"). The game marks quest items and Goldfang never
suggested one; now one that no quest in your log, on the route soon, or still open to you uses is suggested first in
the Bags row (shift-click twice deletes), even with room in your bags."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import _q
from tests.test_next_box import plain
from tests.test_visit import _ITEMS, _QUESTS, _TOWN, _bags, _boot, _least
import tests.test_visit as V

_QUEST_INFO = """
C_Container.GetContainerItemQuestInfo = function(bag, slot)
  local info = C_Container.GetContainerItemInfo(bag, slot)
  return { isQuestItem = info and MOCK.items[info.itemID] and MOCK.items[info.itemID].class == 12 }
end"""

# Gnoll Ears (level 25, giver Gorn) collects Gnoll Ears (50006)
_EARS = {**_QUESTS, 907: _q("Gnoll Ears", 25, 30, obj={"i": [50006]}, counts={50006: 5})}


def _boot_ears():
    V_QUESTS = V._QUESTS
    V._QUESTS = _EARS
    try:
        return _boot(_TOWN, setup=_ITEMS + _QUEST_INFO)
    finally:
        V._QUESTS = V_QUESTS


def test_a_quest_item_a_quest_still_open_to_you_uses_is_kept():
    L, ns = _boot_ears()
    _bags(L, {50006: 3, 50001: 1}, {50006: 1, 50001: 1})
    assert ns.BagsLeftover(50006) is False             # (Gnoll Ears: not taken yet, level 25, yours to take)
    assert _least(L, ns)[0] == "Linen Cloth"


def test_once_its_quest_is_done_it_is_suggested_first_and_the_row_shows_with_room_in_your_bags():
    L, ns = _boot_ears()
    L.execute("MOCK.done[907] = true; MOCK.fire('QUEST_TURNED_IN', 907)")
    _bags(L, {50006: 3, 50001: 1}, {50006: 1, 50001: 1})
    L.execute("MOCK.fire('BAG_UPDATE_DELAYED')")
    assert ns.BagsLeftover(50006) is True
    assert _least(L, ns)[0] == "Gnoll Ear"             # (ahead of Linen Cloth, worth less: it only takes a slot)
    V._at(L, ns, 49, 51)
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.bagsRow")
    assert row is not None                             # (20 slots free: shown for the leftover)
    assert plain(row.title.GetText(row.title)).startswith("Gnoll Ear x3: quest done")   # (the item first, 2026-12-07)
    # deleted: the row goes
    L.execute("MOCK.counts[50006] = nil; MOCK.fire('BAG_UPDATE_DELAYED')")
    V._at(L, ns, 49, 51)
    ns.RefreshTracker()
    assert L.eval("GoldfangTracker.bagsRow") is None


def test_in_your_log_it_is_kept_and_a_gray_quest_not_taken_does_not_keep_it():
    L, ns = _boot_ears()
    L.execute("MOCK.log = { { id = 907, title = 'Gnoll Ears', complete = false, objs = {} } }")
    _bags(L, {50006: 3}, {50006: 1})
    assert ns.BagsLeftover(50006) is False
    L.execute("MOCK.log = {}; MOCK.fire('QUEST_LOG_UPDATE'); MOCK.lvl = 40; MOCK.fire('PLAYER_LEVEL_UP')")
    assert ns.BagsLeftover(50006) is True              # (level 25 is gray at 40: the guide won't do it)
