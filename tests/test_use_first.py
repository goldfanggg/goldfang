"""A hand-in that needs a quest item used first (2026-11-29 in game, the owner, at Deathguard Falgan for A Lesson in
Divinity part 5: "I thought an alliance player had killed him and was waiting for him to respawn, but i needed to use
the quest item"): the step says so, and the item button holds it, aimed at the one it's handed in to."""
import pytest

pytest.importorskip("lupa.lua51")

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, asked

_NPCS = {**DB["npcs"], 60: {"name": "Deathguard Falgan", "min": 10, "max": 10, "zone": 400, "f": "H",
                            "spawns": {400: [(40.0, 45.0)]}}}
_QUESTS = {**DB["quests"], 180: _q("A Lesson in Divinity", 25, 60, need=[6866])}


def _boot(have=True):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 t180"}, quests=_QUESTS, npcs=_NPCS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.lvl = 26; MOCK.px, MOCK.py = 0.40, 0.44")
    L.execute("MOCK.log = { { id = 180, title = 'A Lesson in Divinity', complete = true, objs = {} } }")
    L.execute(f"MOCK.counts[6866] = {1 if have else 0}; C_Item.GetItemSpell = function(id) if id == 6866 then return 'Resurrect', 1 end end;"
              " local gii = GetItemInfo; GetItemInfo = function(id, ...) if id == 6866 then return 'Symbol of Life' end"
              " if gii then return gii(id, ...) end end")
    ns.GuideInvalidate()
    return L, ns


def test_the_hand_in_says_to_use_the_item_on_them_first():
    L, ns = _boot()
    st = ns.GuideSteps(2)[1]
    assert st.title.startswith("Use Symbol of Life on Deathguard Falgan, then hand in A Lesson in Divinity")
    assert ns.GuideItemFor(180) == 6866
    item, who, _ = ns.GuideButtonItem(st, True)
    assert item == 6866 and who == "Deathguard Falgan"


def test_without_the_item_it_is_a_plain_hand_in():
    L, ns = _boot(have=False)
    assert ns.GuideSteps(2)[1].title.startswith("Hand in A Lesson in Divinity")
