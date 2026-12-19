"""Town visits and the least valuable item (2026-11-27, the owner: "I can be walking in a town and it can flip flop
between different quests ... you should know that I'm back in camp, all of these quests exist, I need to pick up x out
of y quests, route me to sell and repair, and send me back out questing"; "also repair when gear gets low"; and "suggest
what the least value item is and give a way to delete it like shift click"). Visit.lua, Bags.lua, the Next box rows.

The test world is 1000 x 1000 yards a map (test_guide's SETUP): 1 map percent is 10 yards."""
import pytest

pytest.importorskip("lupa.lua51")

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, asked
from tests.test_next_box import ROWS, plain

# a town round (50, 50): Gorn, Bartholomew 60 yd east, Mara 80 yd south; a general goods vendor and a smith who
# repairs; the scouts 200 yd off
_NPCS = {**DB["npcs"],
         30: {"name": "Gorn", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(50.0, 50.0)]}},
         31: {"name": "Bartholomew", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(56.0, 50.0)]}},
         32: {"name": "Mara", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(50.0, 58.0)]}},
         33: {"name": "Far Fen", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(90.0, 90.0)]}},
         34: {"name": "Kel", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(53.0, 47.0)]}}}
_QUESTS = {**DB["quests"],
           900: _q("Alpha", 25, 30, obj={"n": [20]}, counts={20: 5}),
           901: _q("Beta", 25, 31, obj={"n": [20]}, counts={20: 5}),
           902: _q("Gamma", 25, 32, obj={"n": [20]}, counts={20: 5}),
           903: _q("Delta", 25, 30, obj={"n": [20]}, counts={20: 5}, finish=31),
           904: _q("Far Off", 25, 33, obj={"n": [20]}, counts={20: 5}),
           906: _q("Epsilon", 25, 30, obj={"n": [20]}, counts={20: 5}, finish=34)}
_SVC = {"general": "40@H@Duokna@400:53,54", "repair": "41@H@Smith Arn@400:45,56"}
_TOWN = "z400 a900 a901 a902 c900 c901 c902 t900 t901 t902"

_BAGS = """
MOCK.free, MOCK.dura, MOCK.items = 20, 100, {}
C_Container.GetContainerNumFreeSlots = function(bag) if bag == 0 then return MOCK.free, 0 end return 0, 0 end
GetInventoryItemDurability = function(slot) if slot == 5 then return MOCK.dura, 100 end return nil end
"""


def _boot(steps, svc=_SVC, setup=""):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=_QUESTS, npcs=_NPCS, svc=svc)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + _BAGS + setup)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def _at(L, ns, x, y):
    L.execute(f"MOCK.px, MOCK.py = {x / 100}, {y / 100}")
    ns.GuideInvalidate()
    return ns.GuideSteps(3)


def _log(L, *entries):
    """(quest, complete) in your log"""
    L.execute("MOCK.log = {" + ",".join(
        f"{{ id = {q}, title = 'q{q}', complete = {'true' if c else 'false'}, "
        f"objs = {{ {{ text = 'Galak Scout slain: {5 if c else 0}/5', finished = {'true' if c else 'false'} }} }} }}"
        for q, c in entries) + "}")


def _stops(ns):
    v = ns.VisitInfo()
    return [ns.VisitStopText(s) for s in v.stops.values()] if v and v.stops else None


# ------------------------------------------------------------------------------------------------ the visit

def test_arriving_fixes_the_stops_and_walking_round_town_never_reorders_them():
    L, ns = _boot(_TOWN)
    first = _at(L, ns, 49, 51)[1]
    v = ns.VisitInfo()
    assert v.head == "In Thousand Needles: 1 of 3" and v.total == 3
    order = _stops(ns)
    assert order == ["Accept quest at Gorn", "Accept quest at Bartholomew", "Accept quest at Mara"]     # (the shortest walk from Gorn)
    assert first.title == "Accept Alpha" and first.why == "In Thousand Needles: stop 1 of 3"
    # walking round: near Mara, then near Bartholomew, then between them; the order stays
    for x, y in ((50, 57), (55, 51), (53, 54), (48, 49)):
        _at(L, ns, x, y)
        assert _stops(ns) == order
        assert ns.GuideSteps(3)[1].title == "Accept Alpha"


def test_the_visit_only_shrinks_as_you_tick_stops_off():
    L, ns = _boot(_TOWN)
    _at(L, ns, 49, 51)
    _log(L, (900, False))                                  # Alpha taken
    g = _at(L, ns, 50, 57)[1]                              # (standing by Mara: Bartholomew is still next)
    assert _stops(ns) == ["Accept quest at Bartholomew", "Accept quest at Mara"]
    assert ns.VisitInfo().head == "In Thousand Needles: 2 of 3"
    assert g.title == "Accept Beta" and g.why == "In Thousand Needles: stop 2 of 3"
    _log(L, (900, False), (901, False), (902, False))
    _at(L, ns, 50, 57)
    assert ns.VisitInfo().finished                         # all done: out you go
    assert ns.GuideSteps(3)[1].st.k == "c"


def test_hand_ins_round_town_flipped_as_you_walked_and_now_stay_put():
    # three hand-ins, one at each NPC: before, the nearest went first, so it changed as you walked round
    L, ns = _boot(_TOWN)
    _log(L, (900, True), (901, True), (902, True))
    real, hold = ns.VisitOrder, ns.GuideHoldApply
    ns.VisitOrder, ns.GuideHoldApply = None, None   # (as it was: neither the visit nor the hold)
    assert _at(L, ns, 49, 51)[1].title == "Hand in Alpha"
    assert _at(L, ns, 56, 52)[1].title == "Hand in Beta"
    assert _at(L, ns, 51, 57)[1].title == "Hand in Gamma"
    ns.VisitOrder, ns.GuideHoldApply = real, hold
    ns.GuideHoldReset()
    first = _at(L, ns, 49, 51)[1].title
    for x, y in ((56, 52), (51, 57), (53, 53)):
        assert _at(L, ns, x, y)[1].title == first


def test_a_stop_that_turns_up_goes_where_it_adds_least_and_the_rest_keep_their_order():
    L, ns = _boot("z400 a900 a901 a902 a903 a906 c900 c901 c902 t900 t901 t902 t903 t906")
    _log(L, (903, False), (906, False))
    _at(L, ns, 49, 51)
    before = _stops(ns)
    assert before == ["Accept quest at Gorn", "Accept quest at Bartholomew", "Accept quest at Mara"]
    _log(L, (903, True), (906, False))                     # Delta's done: its hand-in is at Bartholomew, already a stop
    _at(L, ns, 50, 52)
    assert _stops(ns) == ["Accept quest at Gorn", "Hand in and accept at Bartholomew", "Accept quest at Mara"]
    assert ns.VisitInfo().total == 3
    _log(L, (903, True), (906, True))                      # Epsilon's too: Kel, between Gorn and Bartholomew
    _at(L, ns, 48, 58)                                     # (wherever you are when it turns up)
    assert _stops(ns) == ["Accept quest at Gorn", "Hand in quest at Kel", "Hand in and accept at Bartholomew", "Accept quest at Mara"]
    assert ns.VisitInfo().total == 4


def test_a_vendor_stop_when_four_or_fewer_bag_slots_are_free():
    L, ns = _boot(_TOWN)
    L.execute("MOCK.free = 5")
    _at(L, ns, 49, 51)
    assert not any("Sell" in s for s in _stops(ns))
    ns.VisitReset()
    L.execute("MOCK.free = 4")
    _at(L, ns, 49, 51)
    stops = _stops(ns)
    assert "Sell at Duokna" in stops and len(stops) == 4
    # done when you've been to the merchant (its window closed), and not back this visit
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', Enum.PlayerInteractionType.Merchant)")
    _at(L, ns, 53, 54)
    assert "Sell at Duokna" not in _stops(ns)


def test_bags_filling_up_on_a_visit_adds_the_vendor_stop():
    L, ns = _boot(_TOWN)
    _at(L, ns, 49, 51)
    assert ns.VisitInfo().total == 3
    L.execute("MOCK.free = 2")
    _at(L, ns, 50, 51)
    v = ns.VisitInfo()
    assert v.total == 4 and "Sell at Duokna" in _stops(ns)
    g = next(s for s in ns.GuideSteps(8).values() if s.st.k == "vendor")
    assert g.special.where.who == "Duokna" and "bags: 2 slots free" in g.why


def test_worn_gear_is_repaired_at_a_vendor_that_repairs():
    L, ns = _boot(_TOWN)
    L.execute("MOCK.dura = 25")
    _at(L, ns, 49, 51)
    assert "Repair at Smith Arn" in _stops(ns)
    g = next(s for s in ns.GuideSteps(8).values() if s.st.k == "vendor")
    assert g.special.repair and "gear at 25%" in g.why
    ns.VisitReset()
    L.execute("MOCK.free = 3")                             # both: one stop
    _at(L, ns, 49, 51)
    assert "Sell and repair at Smith Arn" in _stops(ns)
    assert sum(1 for s in _stops(ns) if "at Duokna" in s or "at Smith" in s) == 1


def test_no_repairer_in_town_no_stop_for_it_and_the_box_says_the_next_town():
    L, ns = _boot(_TOWN, svc={"general": "40@H@Duokna@400:53,54"})
    L.execute("MOCK.dura = 25")
    _at(L, ns, 49, 51)
    assert not any("Repair" in s or "Sell" in s for s in _stops(ns))
    assert ns.VisitInfo().noRepair
    ns.RefreshTracker()
    rows = [plain(r.title) for r in L.execute(ROWS).values()]
    assert any(r.startswith("In Thousand Needles: 1 of 3") for r in rows)
    tips = "\n".join(r.tip for r in L.execute(ROWS).values())
    assert "repair in the next town" in tips


def test_leaving_town_ends_the_visit_and_coming_back_plans_afresh():
    L, ns = _boot(_TOWN + " z400 a904 c904 t904")
    _at(L, ns, 49, 51)
    assert ns.VisitInfo().total == 3
    _at(L, ns, 90, 89)                                     # 500 yd off, at Far Fen's
    v = ns.VisitInfo()
    assert v is None or "Gorn" not in " ".join(_stops(ns) or [])
    _at(L, ns, 57, 51)                                     # back, at Bartholomew's this time: his first
    assert _stops(ns)[0] == "Accept quest at Bartholomew"


def test_the_next_box_shows_the_visit_and_its_stops():
    L, ns = _boot(_TOWN)
    _at(L, ns, 49, 51)
    ns.RefreshTracker()
    rows = [plain(r.title) for r in L.execute(ROWS).values()]
    assert rows[0] == "Accept Alpha"
    assert "In Thousand Needles: 1 of 3 · then Accept quest at Bartholomew · Accept quest at Mara" in rows


_LATER = "z400 a900 a901 c903 c900 c901 t900 t901 t903 z17 a103 t103 z400 a906 a902 c906 c902 t906 t902"
# (Epsilon this round: taken from Gorn after the round's objectives, before its hand-ins at Bartholomew)
_ROUND = "z400 a900 a901 c903 c900 c901 a906 t900 t901 t903 c906 t906"


def test_this_rounds_later_accept_at_a_stop_is_picked_up():
    # Gorn's Epsilon comes later in this round in Thousand Needles; you're at Gorn anyway, so it's taken on this visit
    # (2026-11-27, the owner: "picking a quest up that you're next to doesn't cost too much")
    L, ns = _boot(_ROUND)
    _log(L, (903, False))
    _at(L, ns, 49, 51)
    assert sorted(_stops(ns)) == ["Accept 2 quests at Gorn", "Accept quest at Bartholomew"]
    g = ns.GuideSteps(3)[1]
    assert g.title == "Accept 2 quests at Gorn" and "Epsilon" in g.sub


def test_a_later_rounds_accept_waits_for_its_round():
    # Epsilon on the route's second round in Thousand Needles (after The Barrens) is a later loop's (2026-12-17, the
    # owner: "we should establish the loops and take what's needed"): not taken now, though you're at Gorn
    L, ns = _boot(_LATER)
    _log(L, (903, False))
    _at(L, ns, 49, 51)
    assert sorted(_stops(ns)) == ["Accept quest at Bartholomew", "Accept quest at Gorn"]
    assert not any("Epsilon" in (s.sub or "") for s in ns.GuideSteps(3).values())
    # (as before it, the play-through's experiments: ns.VisitTune.loop)
    ns.VisitTune.loop = False
    ns.VisitReset()
    _at(L, ns, 49, 51)
    assert "Accept 2 quests at Gorn" in _stops(ns)
    ns.VisitTune.loop = True


def test_no_later_round_pickups_without_room_in_the_log():
    # (the room rule on its own: a later round's taken here, as ns.VisitTune.loop off has it)
    L, ns = _boot(_LATER)
    ns.VisitTune.loop = False
    # 903 and 11 others in the log: 20 - 12 - the visit's own 2 = 6 free, Epsilon leaves 5: taken; one more in it: not
    filler = [(9000 + i, False) for i in range(11)]
    _log(L, (903, False), *filler)
    _at(L, ns, 49, 51)
    assert "Accept 2 quests at Gorn" in _stops(ns)
    ns.VisitReset()
    _log(L, (903, False), *filler, (9100, False))
    _at(L, ns, 49, 51)
    assert "Accept quest at Gorn" in _stops(ns)
    ns.VisitTune.loop = True


def test_later_round_pickups_only_for_quests_on_the_route():
    # (Far Off isn't on this route: never offered, however close its giver)
    L, ns = _boot("z400 a900 a901 c903 c900 c901 t900 t901 t903")
    _log(L, (903, False))
    _at(L, ns, 49, 51)
    assert not any("Far Fen" in s or "Mara" in s for s in _stops(ns))


def test_one_stop_on_its_own_is_no_visit():
    L, ns = _boot("z400 a900 c900 t900")
    _at(L, ns, 49, 51)
    assert ns.VisitInfo() is None


# ------------------------------------------------------------------------------------------------ the hold on the road

def test_a_step_a_near_rule_put_first_stays_first_until_you_are_well_away():
    # Delta ready to hand in to Bartholomew; the route's step is the scouts. Within 150 yd of him the hand-in comes first
    # (HANDIN_NEAR); a step out past 150 it went back to the scouts before (the flip); now it stays until 300 yd
    L, ns = _boot("z400 a900 c900 t900 t903", svc={})
    _log(L, (900, False), (903, True))
    assert _at(L, ns, 42, 50)[1].title == "Hand in Delta"          # 140 yd off
    assert _at(L, ns, 38, 50)[1].title == "Hand in Delta"          # 180: held
    assert _at(L, ns, 30, 50)[1].title == "Hand in Delta"          # 260: still
    assert _at(L, ns, 23, 50)[1].title != "Hand in Delta"          # 330: let go
    ns.GuideHoldReset()
    assert _at(L, ns, 38, 50)[1].title != "Hand in Delta"          # (and at 180 from afar: not pulled)


def test_a_step_names_the_rule_that_put_it_first_and_its_tier():
    # 2026-12-16, the guide review's stage 6: a hand-in moved first said the zone's reason, as the route's next step
    # does; now its own, and each step carries the rule that placed it and its tier (1 urgent .. 5 the route)
    L, ns = _boot("z400 a900 c900 t900 t903", svc={})
    _log(L, (900, False), (903, True))
    first = _at(L, ns, 42, 50)[1]
    assert first.title == "Hand in Delta" and first.rule == "handinHere" and first.tier == 2
    assert first.why == "ready to hand in, right here"
    ns.GuideHoldReset()
    rest = _at(L, ns, 23, 50)[1]
    assert rest.rule == "route" and rest.tier == 5


# ------------------------------------------------------------------------------------------------ least worth

_ITEMS = """
MOCK.items = {
  [50001] = { name = 'Linen Cloth', q = 1, sell = 13, class = 7 },
  [50002] = { name = 'Broken Fang', q = 0, sell = 5, class = 15 },
  [50003] = { name = 'Cracked Bone', q = 0, sell = 13, class = 15 },
  [50004] = { name = 'Dented Buckler', q = 1, sell = 2, class = 4, equip = 'INVTYPE_SHIELD', ilvl = 10 },
  [50005] = { name = 'Bound Helm', q = 2, sell = 1, class = 4, equip = 'INVTYPE_HEAD', ilvl = 30 },
  [50006] = { name = 'Gnoll Ear', q = 1, sell = 0, class = 12 },
  [50007] = { name = 'Soul Shard', q = 1, sell = 0, class = 5 },
  [2901]  = { name = 'Mining Pick', q = 1, sell = 1, class = 2, equip = 'INVTYPE_WEAPON', ilvl = 5 },
  [6948]  = { name = 'Hearthstone', q = 1, sell = 0, class = 15 },
  [50009] = { name = 'Ice Cold Milk', q = 1, sell = 1, class = 0 },
  [50010] = { name = 'Small Pouch', q = 1, sell = 1, class = 1 },
  [50011] = { name = 'Old Shield', q = 1, sell = 3, class = 4, equip = 'INVTYPE_SHIELD', ilvl = 20 },
  [50012] = { name = 'Blank Card', q = 1, sell = 0, class = 15 },
}
MOCK.worn = { [17] = 15 }
GetItemInfo = function(id)
  if type(id) == 'string' then id = tonumber(id:match('item:(%d+)')) end
  local i = MOCK.items[id]
  if i then return i.name, nil, i.q, i.ilvl, nil, nil, nil, nil, i.equip, nil, i.sell, i.class end
end
GetInventoryItemLink = function(_, slot) return MOCK.worn[slot] and ('|Hitem:' .. (60000 + slot) .. '|h') end
MOCK.items[60017] = { name = 'Worn Shield', q = 1, sell = 1, class = 4, equip = 'INVTYPE_SHIELD', ilvl = 15 }
GetCursorInfo = function() if MOCK.cursor then return 'item', MOCK.cursor end end
C_Container.PickupContainerItem = function(bag, slot)
  local info = C_Container.GetContainerItemInfo(bag, slot)
  MOCK.cursor = info and info.itemID; table.insert(MOCK.calls, 'pickup ' .. bag .. ' ' .. slot)
end
DeleteCursorItem = function() table.insert(MOCK.calls, 'delete ' .. tostring(MOCK.cursor)); MOCK.counts[MOCK.cursor] = nil; MOCK.cursor = nil end
ClearCursor = function() MOCK.cursor = nil end
IsShiftKeyDown = function() return MOCK.shift == true end
"""


def _bags(L, counts, quality=None, bound=None):
    L.execute("MOCK.counts = {" + ",".join(f"[{i}]={n}" for i, n in counts.items()) + "}; MOCK.quality = {"
              + ",".join(f"[{i}]={q}" for i, q in (quality or {}).items()) + "}; MOCK.bound = {"
              + ",".join(f"[{i}]=true" for i in (bound or [])) + "}; MOCK.calls = MOCK.calls or {}")


def _least(L, ns):
    x = ns.LeastWorth()
    return x and (L.eval(f"MOCK.items[{x.item}].name"), int(x.count), int(x.value))


def test_least_worth_counts_the_stack_and_greys_go_first_on_a_tie():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 3, 50003: 1}, {50001: 1, 50002: 0, 50003: 0})
    # Linen Cloth x1 13c, Broken Fang x3 15c, Cracked Bone x1 13c: the tie at 13c goes to the grey
    assert _least(L, ns) == ("Cracked Bone", 1, 13)
    _bags(L, {50001: 1, 50002: 3}, {50001: 1, 50002: 0})
    assert _least(L, ns) == ("Linen Cloth", 1, 13)        # (a white cheaper than the grey stack)


def test_least_worth_takes_the_ah_where_it_really_sells():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 1}, {50001: 1, 50002: 0})
    ns.prices = L.eval("{ [50001] = '1000,,,5,,,,' , [50002] = '1000,,,0.1,,,,' }")   # (Linen sells 5 a day; the fang doesn't)
    assert _least(L, ns) == ("Broken Fang", 1, 5)


def test_never_suggested_quest_items_tools_reagents_food_bags_and_gear_you_might_wear():
    L, ns = _boot(_TOWN, setup=_ITEMS + """
C_Container.GetContainerItemQuestInfo = function(bag, slot)
  local info = C_Container.GetContainerItemInfo(bag, slot)
  return { isQuestItem = info and info.itemID == 50006 }
end""")
    # (the Gnoll Ear: a quest in your log needs it; one no quest needs any more is suggested: test_bags_leftover.py)
    ns.Quest = L.eval("""(function(real) return function(id)
      if id == 905 then return { id = 905, name = 'Ears', obj = { {}, {}, { 50006 } } } end return real(id) end end)""")(ns.Quest)
    L.execute("MOCK.log = { { id = 905, title = 'Ears', complete = false, objs = {} } }")
    keep = [50005, 50006, 50007, 2901, 6948, 50009, 50010, 50011, 50012]
    _bags(L, {i: 1 for i in keep} | {50004: 1}, {i: 1 for i in keep} | {50005: 2, 50004: 1}, bound=[50005])
    # the Dented Buckler (ilvl 10 under the worn shield's 15, unbound) is the only one
    assert _least(L, ns) == ("Dented Buckler", 1, 2)
    _bags(L, {i: 1 for i in keep}, {i: 1 for i in keep} | {50005: 2}, bound=[50005])
    assert ns.LeastWorth() is None                         # (the Old Shield is ilvl 20: it might be an upgrade)


def test_an_item_a_quest_in_your_log_needs_is_kept():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 9}, {50001: 1, 50002: 0})
    assert _least(L, ns)[0] == "Linen Cloth"
    ns.Quest = L.eval("""(function(real) return function(id)
      if id == 905 then return { id = 905, name = 'Cloth Run', obj = { {}, {}, { 50001 } } } end return real(id) end end)""")(ns.Quest)
    L.execute("MOCK.log = { { id = 905, title = 'Cloth Run', complete = false, objs = {} } }")
    assert _least(L, ns)[0] == "Broken Fang"


def test_the_bags_row_shows_when_nearly_full_and_a_shift_click_deletes():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 9}, {50001: 1, 50002: 0})
    _at(L, ns, 49, 51)
    ns.RefreshTracker()
    assert L.eval("GoldfangTracker.bagsRow") is None       # 20 slots free: no row
    L.execute("MOCK.free = 4")
    _at(L, ns, 49, 51)
    ns.RefreshTracker()
    # (2026-12-07, UI step 2: the bags row is one of the context rows, in their order; here the town visit and "Sell 1
    # gray at Duokna" come first, and it's on the status line's hover)
    # (one bags row, 2026-12-13 in game, the owner: "Bags full" with slots left, beside "Bags: 1 slot free: sell 2 grays
    # at the next vendor". Grays to sell and a slot free: the vendor line says it, not this row)
    from tests.test_next_box import rows
    assert L.eval("GoldfangTracker.bagsRow") is None and "Linen Cloth" not in plain(rows(L, ns)[-1].tip)
    _bags(L, {50001: 1}, {50001: 1})                                        # (the grays sold)
    L.execute("MOCK.free = 4")
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.bagsRow")
    if row is None:
        assert "4 slots left: Linen Cloth x1 · 13c · Shift-click twice deletes" in plain(rows(L, ns)[-1].tip)
        L.execute("MOCK.free = 0")
        ns.RefreshTracker()
        row = L.eval("GoldfangTracker.bagsRow")
        L.execute("MOCK.free = 4")
    assert plain(row.title.GetText(row.title)).endswith("Linen Cloth x1 · 13c · Shift-click twice deletes")
    assert "Shift-click: delete it" in "\n".join(row.tip.values())
    # a plain click away from a vendor does nothing
    L.execute("MOCK.calls = {}")
    row._scripts.OnClick(row, "LeftButton")
    assert not any(str(c).startswith(("delete", "use", "pickup")) for c in L.eval("MOCK.calls").values())
    assert L.eval("MOCK.counts[50001]") == 1
    # shift-click: Linen Cloth isn't grey, so the first names it and the second deletes it (2026-11-29, the security pass:
    # the game's delete asks nothing)
    L.execute("MOCK.shift = true")
    row._scripts.OnClick(row, "LeftButton")
    assert not any(str(c).startswith("delete") for c in L.eval("MOCK.calls").values())
    assert "shift-click again within 5 s to delete Linen Cloth x1" in plain(str(list(L.eval("MOCK.chat").values())[-1]))
    row._scripts.OnClick(row, "LeftButton")
    calls = list(L.eval("MOCK.calls").values())
    assert calls[-2:] == ["pickup 0 1", "delete 50001"]

    # no slot free: on the box whatever else is there (2026-12-08 in game, the owner, a grey he couldn't loot:
    # "inventory full and no option to drop cheapest"; it was in the hover list under the other rows)
    ns.RestockLine = L.eval("function() return 'Sell 1 gray at Duokna' end")
    L.execute("MOCK.free = 0")
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.bagsRow")
    assert row is not None and plain(row.title.GetText(row.title)).startswith("Bags full: Linen Cloth x1")


def test_a_click_at_a_vendor_sells_and_never_with_something_on_the_cursor():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 9}, {50001: 1, 50002: 0})
    L.execute("MOCK.free = 3; MOCK.calls = {}")
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.Merchant)")
    _at(L, ns, 49, 51)
    text = ns.BagsRow()[0]
    assert plain(text) == "Sell Linen Cloth x1 · 13c: click (shift-click twice deletes)"
    ns.BagsClick()
    assert any(str(c) == "use 0 1 50001" for c in L.eval("MOCK.calls").values())
    # holding something: the shift-click doesn't pick up (it would put that down in the slot)
    L.execute("MOCK.calls = {}; MOCK.cursor = 50002; MOCK.shift = true")
    ns.BagsClick()
    assert not any(str(c).startswith(("pickup", "delete")) for c in L.eval("MOCK.calls").values())


def test_the_slot_must_still_hold_what_was_shown():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 9}, {50001: 1, 50002: 0})
    x = ns.LeastWorth()
    _bags(L, {50002: 9}, {50002: 0})                       # (sold or moved meanwhile)
    L.execute("MOCK.shift = true; MOCK.calls = {}")
    ns.BagsClick(x)
    assert not any(str(c).startswith(("pickup", "delete")) for c in L.eval("MOCK.calls").values())


def test_gf_bags_shows_the_row_always():
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1}, {50001: 1})
    L.execute("SlashCmdList.GOLDFANG('bags')")
    assert any("cheapest now Linen Cloth x1" in str(m) for m in L.eval("MOCK.chat").values())
    text = ns.BagsRow()[0]
    assert plain(text).startswith("Cheapest in your bags: Linen Cloth x1")


def test_one_bags_row_grays_first_then_the_cheapest_stack_with_the_slots_left():
    # (2026-12-13 in game, the owner: "Bags full" with slots left, beside "Bags: 1 slot free: sell 2 grays at the next
    # vendor": two rows for one thing, and the first word wrong)
    L, ns = _boot(_TOWN, setup=_ITEMS)
    _bags(L, {50001: 1, 50002: 9}, {50001: 1, 50002: 0})
    L.execute("MOCK.free = 1")
    _at(L, ns, 10, 90)                                               # (no vendor near)
    assert ns.BagsRow() is None                                     # grays to sell: the vendor line says it
    line = ns.RestockLine()
    assert line and line[0] == "1 bag slot left: sell 1 gray at the next vendor"
    _bags(L, {50001: 1}, {50001: 1})                                 # the grays sold
    L.execute("MOCK.free = 1")
    assert plain(ns.BagsRow()[0]).startswith("1 slot left: Linen Cloth x1")
    assert ns.RestockLine() is None                                  # (no second row)
    L.execute("MOCK.free = 0")
    assert plain(ns.BagsRow()[0]).startswith("Bags full: Linen Cloth x1")


def test_class_quests_first_clicked_in_town_goes_to_them_at_once():
    # 2026-12-15, the owner: "If I click class quests first it needs to switch to route me to them, like the arrow and
    # guide do". A town visit kept its stops first, and a step a near-you rule put first stayed there, until you walked
    # well away (the guide review's stage 2, 2026-12-16: a choice you make is worked out afresh, GuideDecided)
    from tests.test_guide import _cq
    quests = {**_QUESTS, 680: _cq("Far Class Quest", 26, 33)}
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": _TOWN + " z400 k1 a680 t680"}, quests=quests, npcs=_NPCS, svc=_SVC)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + _BAGS)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN'); MOCK.lvl = 26")
    ns.qdb.classKey = None   # (every class quest a key one, as the data had it before 2026-12-16: ns.ClassKey)
    ns.SetClassFirst(False, True)   # (class quests first off: the route's own order. On by default since 2026-12-16)
    first = _at(L, ns, 49, 51)[1]
    assert ns.VisitInfo() and first.title == "Accept Alpha"          # (the visit: Gorn's quest first)
    ns.ClassCommand("")                                                # (Details > Class quests > first)
    # no more visit: the class quest, after the accepts within reach on your way out (GuideTakeNear: a quest within 300
    # yards of you first when the step is 600 or more off, measured quicker to 60; the one it put first held while you
    # walk, GuideHoldApply), never the town's whole round
    def class_next():
        steps = list(ns.GuideSteps(3).values())
        assert any(x.st.q == 680 for x in steps), [(x.st.q, x.why) for x in steps]
        return not ns.VisitInfo()
    assert class_next()
    for x, y in ((50, 57), (55, 51)):                                  # (walking round town: still)
        _at(L, ns, x, y)
        assert class_next()
    # off again: the town's stops come back
    ns.ClassCommand("stop")
    assert ns.GuideSteps(3)[1].title == "Accept Alpha" and ns.VisitInfo()
