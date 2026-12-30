"""What a quest asks for that you already hold (2026-12-26, the owner, on "Buy 8 Liferoot at the auction house" for
Cyclonian: "Telling me to buy more but I have 16 in the bank"): the guide's step goes to your bank first, then your
mail, and only the rest is bought."""
import math

from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, asked
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import questdb as QD

ROOT = 3357


def _boot(quest=None, items=None, steps="z400 c200 t200", maps=None):
    q = {**DB["quests"][100], "name": "Cyclonian", "next": None, "src": None, "pre": None, "pre1": None,
         "start": {"n": [10], "o": [], "i": []}, "finish": {"n": [10], "o": [], "i": []},
         "obj": {"n": [], "o": [], "i": [ROOT]}, "counts": {ROOT: 8}, **(quest or {})}
    npcs = {**DB["npcs"], 90: {"name": "Vault Ember", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(44.0, 45.0)]}},
            91: {"name": "Auctioneer Ember", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(50.0, 45.0)]}}}
    objects = {**DB["objects"], 95: {"name": "Liferoot", "zone": 400, "spawns": {400: [(41.0, 46.0)]}},
               96: {"name": "Mailbox", "zone": 400, "spawns": {400: [(46.0, 45.0)]}}}

    def one(n):
        x = {**npcs, 96: dict(objects[96], f="AH")}[n]
        return f"{n}@{x['f']}@{x['name']}@" + QD._spraw(x["spawns"])
    db = dict(DB, quests={**DB["quests"], 200: q}, npcs=npcs, objects=objects,
              items={**DB["items"], ROOT: {"name": "Liferoot", "n": None, "o": [95]}, **(items or {})},
              maps=maps or {400: 1441, 17: 1413}, steps={"H": steps}, svc={"bank": one(90), "ah": one(91), "mail": one(96)})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""local ns = ...
      BAGS, BANK, MAIL = {}, {}, {}
      C_Item.GetItemCount = function(id, bank) return (BAGS[id] or 0) + (bank and BANK[id] or 0) end
      ns.InMail = function(id) return MAIL[id] or 0 end
      ns.CantGather = function(id) return CAN ~= true and 'Herbalism' or nil end
      ns.Price = function(id) return id == 3357 and 1000 or nil end
      MOCK.log = { { id = 200, title = 'Cyclonian', level = 26, complete = false,
        objs = { { text = '0/8 Liferoot', type = 'item', numRequired = 8, numFulfilled = 0 } } } }""", ns)
    asked(L, ns)
    return L, ns


def _step(L, ns, bags=0, bank=0, mail=0, item=ROOT):
    L.execute(f"BAGS, BANK, MAIL = {{}}, {{}}, {{}}; BAGS[{item}], BANK[{item}], MAIL[{item}] = {bags}, {bank}, {mail}")
    ns.GuideInvalidate(True)
    s = ns.GuideSteps(1)[1]
    return s.title, s.where


def test_enough_in_the_bank_is_taken_not_bought():
    L, ns = _boot()
    title, w = _step(L, ns)
    assert title.startswith("Buy 8 Liferoot at the auction house") and w.who == "Auctioneer Ember"
    title, w = _step(L, ns, bank=16)
    assert title == "Take 8 Liferoot from your bank" and w.who == "Vault Ember" and (w.x, w.y) == (44.0, 45.0)
    assert w.buy is None
    title, w = _step(L, ns, bags=6, bank=16)
    assert title == "Take 2 Liferoot from your bank"


def test_some_in_the_bank_is_taken_and_only_the_rest_bought_nearest_first():
    L, ns = _boot()
    title, w = _step(L, ns, bank=5)
    assert title == "Take 5 Liferoot from your bank" and w.who == "Vault Ember"
    title, w = _step(L, ns, bags=5)                                        # (taken)
    assert title.startswith("Buy 3 Liferoot at the auction house")
    L.execute("MOCK.px = 0.52")                                            # (beside the auctioneer: that first, 3 of it)
    title, w = _step(L, ns, bank=5)
    assert title.startswith("Buy 3 Liferoot at the auction house")
    title, w = _step(L, ns, bags=3, bank=5)
    assert title == "Take 5 Liferoot from your bank"


def test_bought_and_in_your_mail_or_another_characters():
    L, ns = _boot()
    title, w = _step(L, ns, mail=8)
    assert title == "Get 8 Liferoot from your mail" and (w.x, w.npc) == (46.0, None)
    L.execute("""local ns = ...
      GoldfangDB.held = { ['Lira Ember - Realm'] = { bags = { [3357] = 12 }, bank = {} } }; ns.HeldChanged()""", ns)
    title, w = _step(L, ns)
    assert title.startswith("Buy 8 Liferoot") and "Lira Ember has 12" in ns.GuideSteps(1)[1].sub


def test_an_herb_you_could_gather_is_taken_when_the_bank_has_all_of_it():
    L, ns = _boot()
    L.execute("CAN = true")
    assert _step(L, ns, bank=16)[0] == "Take 8 Liferoot from your bank"
    assert "bank" not in _step(L, ns, bank=5)[0]                           # (gathered: no trip for part of it)


def test_an_item_needed_first_or_that_starts_the_quest_is_taken_from_the_bank():
    key = {77: {"name": "Rusty Key", "n": [20], "o": None}}
    L, ns = _boot(quest={"obj": {"n": [], "o": [95], "i": []}, "counts": None, "need": [77]}, items=key)
    L.execute("MOCK.log[1].objs = { { text = '0/1 Old chest opened', type = 'object', numRequired = 1, numFulfilled = 0 } }")
    assert "first" in _step(L, ns, item=77)[0]
    title, w = _step(L, ns, bank=1, item=77)
    assert title == "Take Rusty Key from your bank" and w.who == "Vault Ember"
    assert "Rusty Key" not in _step(L, ns, bags=1, item=77)[0]


def test_the_guides_card_has_the_banks_take_out_button():
    L, ns = _boot()
    _step(L, ns, bank=16)
    L.execute("""local ns = ...
      TAKEN = {}; ns.BankOpen = function() return true end; ns.BankTaking = function() end
      ns.BankTake = function(items) for _, x in ipairs(items) do TAKEN[#TAKEN + 1] = x.item .. 'x' .. x.qty end end
      GoldfangDB.settings.boxTab = 'level'; ns.RefreshTracker()""", ns)
    L.execute("""local ns = ...
      for _, b in ipairs(MOCK.frames) do
        if b.title and b.top and b:IsShown() and b.take and b.take:IsShown() then b.take._scripts.OnClick(b.take) end
      end""", ns)
    assert list(L.eval("TAKEN").values()) == ["3357x8"]


def _tusks():
    """Cyclonian: 8 Liferoot here, then 30 tusks over the sea in Stranglethorn (map 1434, on continent 2)"""
    npcs = {**DB["npcs"], 60: {"name": "Bloodscalp Warrior", "min": 26, "max": 27, "zone": 33, "f": None, "spawns": {33: [(29.8, 19.1)]}}}
    old = DB["npcs"]
    DB["npcs"] = npcs
    try:
        L, ns = _boot(quest={"obj": {"n": [], "o": [], "i": [ROOT, 78]}, "counts": {ROOT: 8, 78: 30}},
                      items={78: {"name": "Bloodscalp Tusk", "n": [60], "o": None}}, maps={400: 1441, 17: 1413, 14: 1411, 33: 1434, 85: 1420})
    finally:
        DB["npcs"] = old
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v)
        return (map == 1434 or map == 1420) and 2 or 1, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end
      function LOG(n) MOCK.log[1].objs = {
        { text = n .. '/8 Liferoot', type = 'item', numRequired = 8, numFulfilled = n, finished = n == 8 },
        { text = '0/30 Bloodscalp Tusk', type = 'item', numRequired = 30, numFulfilled = 0 } } end
      LOG(0)""")
    ns.GuideInvalidate(True)
    return L, ns


def _again(L, ns):
    """worked out again as the game does it, the step you were walking to remembered (a skip or a setting forgets it)"""
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 100")
    ns.GuideRefreshLater()
    ns.GuidePassStep(math.inf)
    return ns.GuideSteps(4)


def test_a_quests_next_objective_over_the_sea_starts_with_the_way_there():
    # 2026-12-27 in game, the owner in Orgrimmar, the Liferoot just fetched: "Loot Bloodscalp Tusk (Cyclonian) 0/30,
    # Stranglethorn Vale" came first, the arrow said "on another continent", and the zeppelin was the step after it
    L, ns = _tusks()
    first = _again(L, ns)[1]
    assert first.title.startswith("Buy 8 Liferoot")
    L.execute("BAGS[3357] = 8; LOG(8)")
    got = _again(L, ns)
    assert got[1].st.k == "boat" and got[1].title.startswith("Take the zeppelin to"), [s.title for s in got.values()]
    assert got[1].where.area == 14 and ns.ArrowBearing(got[1].where)
    assert "Bloodscalp Tusk" in got[2].title
    # (whatever puts it first: the way there leads. A timed quest's rule stands in for one here)
    L.execute("""local ns = ...
      ns.GuideClockFirst = function(order)
        for i, t in ipairs(order) do if t.st and t.st.k == 'c' and t.st.q == 200 then table.insert(order, 1, table.remove(order, i)); break end end
        return order end""", ns)
    assert [s.st.k for s in _again(L, ns).values()][:2] == ["boat", "c"]
    # skipped, there's no other: the step itself, and the arrow says so in a sentence
    ns.TravelSteps = L.eval("function() return {} end")
    assert "Bloodscalp Tusk" in _again(L, ns)[1].title
