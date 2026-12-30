"""Where a step is done when there are several places (2026-12-29, the route review's play-throughs before 30).

* A Night Elf of 9 with Empty Vial and Refreshing Spring Water to buy went from Teldrassil to Stormwind for them: the
  water's sellers in another zone were taken for a camp of mobs, a vial seller among them for its deepest target.
* A place on another map was as far as one on any other: the first in the data won, whatever continent it was on.
* At 18 beside Matriarchs of 19, sent 3,100 yards for the Sires of 18 that drop the same pelts, and back."""
from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, _q, asked
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import questdb as QD


def seller(name, zone, at):
    return {"name": name, "min": 20, "max": 20, "zone": zone, "f": "AH", "spawns": {zone: [at]}}


def beast(name, lvl, at):
    x, y = at
    return {"name": name, "min": lvl, "max": lvl, "zone": 400, "f": None,
            "spawns": {400: [(x + dx, y + dy) for dx in (0, 1, 2) for dy in (0, 1)]}}


WATERS = {60 + i: seller(f"Far Water Seller {i}", 17, (40.0 + i, 40.0)) for i in range(4)}
WATERS.update({70 + i: seller(f"Water Seller {i}", 400, (56.0 + i, 50.0)) for i in range(7)})
NPCS = {**DB["npcs"], **WATERS, 80: seller("Far Vial Seller", 17, (42.0, 41.0)),
        81: seller("Near Vial Seller", 400, (52.0, 50.0)), 82: seller("Near Water Seller", 400, (54.0, 50.0)),
        83: seller("Seller Over the Sea", 500, (50.0, 50.0)), 84: seller("Seller Next Door", 17, (50.0, 50.0)),
        90: beast("Low Cat", 18, (10.0, 95.0)), 91: beast("High Cat", 19, (52.0, 52.0)), 92: beast("Low Wolf", 18, (60.0, 60.0)),
        93: beast("High Wolf", 19, (52.0, 52.0))}
ITEMS = {**DB["items"], 50: {"name": "Empty Vial", "n": None, "o": None, "v": [80, 81]},
         51: {"name": "Spring Water", "n": None, "o": None, "v": [*WATERS, 82]},
         52: {"name": "Rare Dye", "n": None, "o": None, "v": [83, 84]},
         53: {"name": "Cat Pelt", "n": [90, 91], "o": None}, 54: {"name": "Wolf Pelt", "n": [92, 93], "o": None}}
QUESTS = {**DB["quests"], 160: _q("A Shopping List", 20, 10, obj={"i": [50, 51]}, xp=900, counts={50: 1, 51: 1}),
          161: _q("Dye Job", 20, 10, obj={"i": [52]}, xp=900, counts={52: 1}),
          162: _q("Cat Pelts", 20, 10, obj={"i": [53]}, xp=900, counts={53: 5}),
          163: _q("Wolf Pelts", 20, 10, obj={"i": [54]}, xp=900, counts={54: 5})}


def boot():
    db = dict(DB, maps={400: 1441, 17: 1413, 500: 1500}, quests=QUESTS, npcs=NPCS, items=ITEMS,
              zones={**DB["zones"], 500: "Farshore"}, steps={"H": "z400 a160 c160 t160 a161 c161 t161 a162 c162 t162 a163 c163 t163"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    # (maps of 4,000 yards; 1500 over the sea)
    L.execute("C_Map.GetWorldPosFromMapPos = function(map, v) return map == 1500 and 2 or 1, "
              "{ x = (1 - v.y) * 4000 + (map == 1413 and 4000 or 0), y = (1 - v.x) * 4000 } end")
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 18; C_Map.GetBestMapForUnit = function() return 1441 end; MOCK.px, MOCK.py = 0.50, 0.50")
    ns.WorldReset()
    return L.eval("""function(ns, q, ...)
      local objs = {}
      for _, t in ipairs({ ... }) do objs[#objs + 1] = { text = t .. ': 0/1', done = false } end
      local w = ns.GuideWhere({ k = 'c', q = q }, { objectives = objs })
      return w and w.who end"""), ns


def test_things_to_buy_are_bought_here_not_from_a_crowd_of_sellers_elsewhere():
    where, ns = boot()
    assert where(ns, 160, "Empty Vial", "Spring Water") == "Near Vial Seller"      # (Far Vial Seller, before)
    assert where(ns, 160, "Spring Water") == "Near Water Seller"


def test_a_place_on_another_map_is_as_far_as_it_is():
    where, ns = boot()
    assert where(ns, 161, "Rare Dye") == "Seller Next Door"      # (not the first in the data, over the sea)


def test_a_dropper_a_level_over_you_is_hunted_when_the_lower_ones_are_far():
    where, ns = boot()
    assert where(ns, 162, "Cat Pelt") == "High Cat"              # (the Low Cats: 2,400 yards off)
    assert where(ns, 163, "Wolf Pelt") == "Low Wolf"             # (500 yards: at your level first)
