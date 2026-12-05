"""A quest item nothing drops: the guide says where to buy it (2026-11-28 in game, the owner at Gretchen Dedmar: "she
requires thread you never told me to buy", The Chill of Death's Coarse Thread)."""
import pytest
lupa = pytest.importorskip("lupa.lua51")

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, asked

THREAD = 2320


def boot():
    quests = dict(DB["quests"])
    quests[150] = dict(DB["quests"][101], name="The Chill of Thread", pre=None, obj={"i": [THREAD]}, counts={THREAD: 1})
    npcs = dict(DB["npcs"])
    npcs[60] = {"name": "Tarn Ember", "min": 10, "max": 10, "zone": 400, "f": "H", "spawns": {400: [(46.0, 51.0)]}}
    npcs[61] = {"name": "Bank Ember", "min": 10, "max": 10, "zone": 400, "f": "A", "spawns": {400: [(45.0, 50.0)]}}
    items = dict(DB["items"])
    items[THREAD] = {"name": "Coarse Thread", "n": None, "o": None, "v": [61, 60]}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a150 c150 t150"}, quests=quests, npcs=npcs, items=items)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_a_quest_item_only_vendors_sell_is_bought_from_your_factions_nearest_seller():
    L, ns = boot()
    assert list(ns.QItem(THREAD).vendors.values()) == [61, 60]
    L.execute("MOCK.log = { { id = 150, title = 'The Chill of Thread', complete = false, "
              "objs = { { text = 'Coarse Thread: 0/1', done = false } } } }")
    ns.GuideInvalidate()
    st = ns.GuideSteps(1)[1]
    assert st.title.startswith("Buy Coarse Thread") and "Tarn Ember" in st.sub      # the Horde seller, not the nearer Alliance one


def test_the_quest_data_carries_who_sells_an_item_nothing_drops():
    lua = QD.render(dict(DB, items={THREAD: {"name": "Coarse Thread", "n": None, "o": None, "v": [60, 61]}}), 0)
    assert "Coarse Thread\t\t\t60,61" in lua
