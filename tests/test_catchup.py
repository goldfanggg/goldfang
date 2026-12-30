"""Starting from here, the catch-up card (2026-12-07, the owner: "consider a player that is a random level say 46,
they've been questing on their own and they just installed goldfang. Do we have a method to sync them into the guide?
For example, telling them to drop a set of quests, finishing up quests they already have before aligning to the guide,
clearing bag space, and anything else ..."). A character new to the guide, above level 10 with a full log, is asked
once (Start / Not now); the card drops what the guide won't use, finishes what's done or nearly done close by (by the
travel clock), makes bag space and lists the flight paths on the way, then the route. Details > Guide has it any time.

The test world: a 1000 x 1000 yard square a map, you at 40, 45 in Thousand Needles (area 400, map 1441), level 46."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import boot_with_steps, _q   # noqa: E402
from tests.test_quests import DB   # noqa: E402
from tests.test_next_box import ROWS, BUTTONS, plain   # noqa: E402

ROUTE = list(range(300, 310))      # on the route, level 46, not started on (0/8 Grimtotem Spies)
DONE = [310, 311, 312]             # on the route, done: hand in to Longhorn, ~80 yd away
NEARLY = [313, 314]                # on the route, 8/10 Galak Scouts, ~85 yd away
LONG = 315                         # on the route, half done, but 30 minutes' work: not "close"
GRAY = [316, 317, 318, 319]        # on the route, level 30 (gray at 46), their mobs in the Barrens
OFF = list(range(320, 328))        # not on the route
OFF_DONE = 328                     # not on the route, done, its hand-in by you

QUESTS = {**DB["quests"]}
for q in ROUTE:
    QUESTS[q] = _q(f"Route Task {q}", 46, 10, obj={"n": [21]}, counts={21: 8})
for q in DONE:
    QUESTS[q] = _q(f"Done Near {q}", 45, 10, obj={"n": [21]}, counts={21: 8})
for q in NEARLY:
    QUESTS[q] = _q(f"Nearly {q}", 46, 10, obj={"n": [20]}, counts={20: 10})
QUESTS[LONG] = _q("Long Haul", 46, 10, obj={"n": [20]}, counts={20: 10}, mins=30)
for q in GRAY:
    QUESTS[q] = _q(f"Old Task {q}", 30, 10, obj={"n": [22]}, counts={22: 8})
for q in OFF:
    QUESTS[q] = _q(f"Off Route {q}", 44, 10, obj={"n": [23]}, counts={23: 8})   # (its own mob: one of a route quest's is
    # done beside it, Beside.lua)
QUESTS[OFF_DONE] = _q("Off Route Done", 44, 10, obj={"n": [21]}, counts={21: 8})
NPCS = {**DB["npcs"], 23: {"name": "Far Mob", "min": 44, "max": 44, "zone": 400, "f": None, "spawns": {400: [(90.0, 90.0)]}}, 22: {"name": "Barrens Mob", "min": 30, "max": 30, "zone": 17, "f": None, "spawns": {17: [(80.0, 80.0)]}}}
STEPS = "z400 a100 c100 t100 " + " ".join(f"a{q} c{q} t{q}" for q in ROUTE + DONE + NEARLY + [LONG] + GRAY)


def _entry(q, have, need, done=False):
    return (f"{{ id = {q}, title = '{QUESTS[q]['name']}', complete = {'true' if done else 'false'}, "
            f"objs = {{ {{ text = 'Mob slain: {have}/{need}', finished = {'true' if done else 'false'}, "
            f"numFulfilled = {have}, numRequired = {need} }} }} }}")


def full_log():
    e = [_entry(q, 0, 8) for q in ROUTE]
    e += [_entry(q, 8, 8, True) for q in DONE]
    e += [_entry(q, 8, 10) for q in NEARLY]
    e.append(_entry(LONG, 5, 10))
    e += [_entry(q, 2, 8) for q in GRAY]
    e += [_entry(q, 1, 8) for q in OFF]
    e.append(_entry(OFF_DONE, 8, 8, True))
    return "MOCK.log = {" + ",".join(e) + "}"


ABANDON = """MOCK.dropped = {}
C_QuestLog.SetSelectedQuest = function(id) MOCK.sel = id end
C_QuestLog.SetAbandonQuest = function() end
C_QuestLog.AbandonQuest = function() table.insert(MOCK.dropped, MOCK.sel) end
MOCK.free = 20
C_Container.GetContainerNumFreeSlots = function(bag) if bag == 0 then return MOCK.free, 0 end return 0, 0 end"""


def boot(level=46, log=True):
    L, ns = boot_with_steps(STEPS, QUESTS, NPCS)
    L.execute(f"MOCK.lvl = {level}; MOCK.level = {level}; MOCK.now = 1000")
    L.execute(ABANDON)
    if log:
        L.execute(full_log())
    ns.GuideInvalidate()
    return L, ns


def new_to_guide(L, ns):
    """A character Goldfang's guide hasn't seen before: its first questions asked (Fastest, no to the rest)"""
    L.execute("GoldfangDB.guideSetup = nil; GoldfangDB.guidePath = nil; GoldfangDB.settings.dungeonQuests = nil; "
              "GoldfangDB.settings.groupQuests = nil")
    for _ in range(6):
        ask = ns.GuideFirstAsk()
        if ask is None:
            break
        answers = list(ask.answers.values())
        (answers[0] if ask.kind == "path" else answers[-1]).choose()
    assert ns.GuideFirstAsk() is None
    ns.GuideInvalidate()


def rec(L, ns):
    return L.eval(f"GoldfangDB.catchUp and GoldfangDB.catchUp['{ns.PlayerName()}']")


def ids(lst, key="e"):
    return {int(x[key].id) for x in lst.values()}


def box(L, ns):
    ns.RefreshTracker()
    return [plain(r.title) for r in L.execute(ROWS).values()]


def buttons(L):
    return {b.text: b for b in L.execute(BUTTONS).values()}


def click(L, b):
    L.eval("function(f) f._scripts.OnClick(f) end")(b.frame)


def remove(L, qs):
    L.execute("local keep = {} for _, e in ipairs(MOCK.log) do if not ({" + ",".join(f"[{q}]=true" for q in qs) +
              "})[e.id] then keep[#keep + 1] = e end end MOCK.log = keep")


def step_quests(ns, n=8):
    ns.GuideInvalidate()
    out = []
    for s in ns.GuideSteps(n).values():
        out.append({int(q) for q in (s.quests or {}).values()} or {int(s.st.q)})
    return out


# ------------------------------------------------------------------------------------------------ the offer

def test_a_level_46_with_30_quests_new_to_the_guide_is_asked_once():
    L, ns = boot()
    new_to_guide(L, ns)
    q = ns.NextQuestion()
    assert q.kind == "catchup" and q.title == "Starting from here: sort out your 29 quests first?"
    assert [a.text for a in q.answers.values()] == ["Start", "Not now"]
    assert "drop the 12 it won't use" in q.sub and "finish the 6 close by" in q.sub
    assert "Starting from here: sort out your 29 quests first?" in box(L, ns)
    assert rec(L, ns).s == "offer"


def test_drop_lists_exactly_the_quests_the_guide_wont_use():
    L, ns = boot()
    p = ns.CatchUpPlan()
    drop = {int(u.e.id): u.why for u in p.drop.values()}
    assert set(drop) == set(GRAY + OFF)
    assert all(drop[q] == "not on Goldfang's route" for q in OFF)
    assert all(drop[q].startswith("gray") for q in GRAY)
    # never a quest the route does, one done with its hand-in by you, nor the log-nearly-full pick
    assert not set(drop) & set(ROUTE + DONE + NEARLY + [LONG, OFF_DONE])


def test_finish_first_is_done_and_nearly_done_close_by_by_the_travel_clock():
    L, ns = boot()
    fin = ns.CatchUpPlan().finish
    assert ids(fin) == set(DONE + NEARLY + [OFF_DONE])            # (not Long Haul: 15 minutes' work left)
    secs = [x.secs for x in fin.values()]
    assert secs == sorted(secs) and max(secs) <= 6 * 60


def test_start_drops_them_with_two_clicks_then_finishes_first_then_the_route():
    L, ns = boot()
    new_to_guide(L, ns)
    ns.NextQuestion().answers[1].onClick()                         # Start
    assert rec(L, ns).s == "on" and rec(L, ns).part == "drop"
    t = box(L, ns)
    assert t[0] == "Starting from here: Drop 12 quests the guide won't use"
    assert "Drop q" not in " ".join(t) and not any(x.startswith("Drop ") for x in t[1:])   # (no one-at-a-time Drop row too)
    b = buttons(L)
    assert "Drop these 12" in b and "Skip" in b
    click(L, b["Drop these 12"])                                    # asks
    assert L.eval("#MOCK.dropped") == 0
    ns.RefreshTracker()
    b = buttons(L)
    assert "Yes, drop 12" in b
    click(L, b["Yes, drop 12"])                                     # drops them, all of them
    assert sorted(L.eval("MOCK.dropped").values()) == sorted(GRAY + OFF)
    remove(L, GRAY + OFF)                                           # (the game takes them out of the log)
    t = box(L, ns)
    r = rec(L, ns)
    assert r.part == "finish" and {int(q) for q in r.fin.keys()} == set(DONE + NEARLY + [OFF_DONE])
    assert t[0] == "Starting from here: Finish 6 quests close by first"
    # the guide's steps: the six first, nearest first, then the route
    steps = step_quests(ns)
    fin = set(DONE + NEARLY + [OFF_DONE])
    seen, k = set(), 0
    while k < len(steps) and steps[k] <= fin:
        seen |= steps[k]
        k += 1
    assert seen == fin, steps
    assert ns.GuideSteps(1)[1].why.startswith("catching up")
    # handed in and finished: on to bags (room: nothing to do), flight paths (none here), caught up
    remove(L, sorted(fin))
    L.execute("".join(f"MOCK.done[{q}] = true; " for q in sorted(fin)))
    ns.GuideInvalidate()
    t = box(L, ns)
    assert rec(L, ns).s == "done"
    assert t[0] == "You're caught up: the guide takes it from here"
    assert not any(s.st.k == "t" and int(s.st.q) in fin for s in ns.GuideSteps(3).values())


def test_bags_nearly_full_is_a_part_and_passes_once_there_is_room():
    L, ns = boot()
    L.execute("MOCK.free = 2")
    ns.CatchUpStart()
    ns.CatchUpSkip()                                                # (not the drop)
    ns.CatchUpSkip()                                                # (nor finishing first)
    assert rec(L, ns).part == "bags"
    t = box(L, ns)
    assert t[0] == "Starting from here: Make bag space (2 slots free)"
    b = buttons(L)
    assert "Nearest vendor" in b and "Skip" in b
    lines = plain(L.eval("GoldfangTracker.catchUpRow.body:GetText()"))
    assert "Drop what the guide won't use: skipped" in lines and "Finish what's close: skipped" in lines
    L.execute("MOCK.free = 12")                                      # sold
    box(L, ns)
    assert rec(L, ns).s == "done" and rec(L, ns).res.bags == "done"


FLIGHT = """local ns = ...
local list = ns.ServiceList
ns.ServiceList = function(kind)
  if kind == 'flight' then return { { id = 99, name = 'Nyse', f = 'H', spawns = { [400] = { 46, 51 } } } } end
  return list(kind)
end"""


def test_flight_paths_on_the_route_ahead_are_listed_and_picked_up_as_you_pass():
    L, ns = boot()
    L.execute(FLIGHT, ns)
    ns.GuideSteps(3)                                                 # (the route ahead: Thousand Needles)
    assert [fm.name for fm in ns.TravelFlightsAhead(3).values()] == ["Nyse"]
    ns.CatchUpStart()
    for _ in range(3):
        ns.CatchUpSkip()                                             # (drop, finish; bags have room)
        if rec(L, ns).part == "travel":
            break
    assert rec(L, ns).part == "travel"
    t = box(L, ns)
    assert t[0] == "Starting from here: 1 flight path on your way"
    assert "Thousand Needles: picked up as you pass" in plain(L.eval("GoldfangTracker.catchUpRow.body:GetText()"))
    # (no trip for it: the guide's own "Get the flight path" when you're by it, as for anyone)
    click(L, buttons(L)["Got it"])
    assert rec(L, ns).s == "done"
    ns.LearnFlight(99)
    assert len(ns.TravelFlightsAhead(3)) == 0


def test_skipping_finish_first_gives_the_route_its_order_back():
    L, ns = boot()
    ns.CatchUpStart()
    ns.CatchUpSkip()                                                 # (not the drop)
    assert rec(L, ns).part == "finish"
    assert ns.GuideSteps(1)[1].why.startswith("catching up")
    ns.CatchUpSkip()
    assert rec(L, ns).part != "finish"
    assert not any((s.why or "").startswith(("catching up", "then, catching up")) for s in ns.GuideSteps(8).values())


def test_not_now_is_never_asked_again():
    L, ns = boot()
    new_to_guide(L, ns)
    ns.NextQuestion().answers[2].onClick()                          # Not now
    assert rec(L, ns).s == "off"
    assert ns.NextQuestion() is None
    L.execute("MOCK.now = MOCK.now + 86400")                        # (another day, a reload: the same)
    ns.GuideInvalidate()
    assert ns.NextQuestion() is None and "Starting from here" not in " ".join(box(L, ns))
    # Details > Guide still has it
    titles = [i.title for i in ns.GuideItems().values() if i.title]
    assert "Catch up from here" in titles


def test_a_new_level_5_character_never_sees_it():
    L, ns = boot(level=5)
    new_to_guide(L, ns)
    assert ns.NextQuestion() is None and rec(L, ns).s == "no"
    L.execute("MOCK.lvl = 46; MOCK.level = 46")                     # (the guide took it from low levels: never)
    ns.GuideInvalidate()
    assert ns.NextQuestion() is None


def test_a_character_set_up_before_is_not_asked():
    L, ns = boot()                                                  # (asked before this version: guideSetup saved)
    assert ns.NextQuestion() is None and rec(L, ns) is None


def test_an_empty_log_is_not_asked_and_catching_up_by_hand_goes_straight_to_the_route():
    L, ns = boot(log=False)
    new_to_guide(L, ns)
    assert ns.NextQuestion() is None and rec(L, ns).s == "new"      # (the log may not be in yet at login)
    L.execute("MOCK.now = MOCK.now + 60")
    assert ns.NextQuestion() is None and rec(L, ns).s == "no"
    ns.CatchUpStart()                                               # (Details > Guide)
    r = rec(L, ns)
    assert r.s == "done" and all(v == "none" for v in r.res.values())
    assert box(L, ns)[0] == "You're caught up: the guide takes it from here"


def test_details_guide_lists_the_drop_and_a_click_keeps_one():
    L, ns = boot()
    ns.CatchUpStart()
    items = [i for i in ns.GuideItems().values()]
    titles = [plain(i.title or "") for i in items]
    assert "Starting from here" in [i.header for i in items if i.header]
    assert "Off Route 320" in titles and "Stop catching up" in titles
    keep = next(i for i in items if plain(i.title or "") == "Off Route 320")
    keep.onClick()
    assert 320 not in ids(ns.CatchUpPlan().drop)
    box(L, ns)
    assert "Drop these 11" in buttons(L)


def test_the_slash_command_starts_it_too():
    L, ns = boot()
    L.execute("SlashCmdList.GOLDFANG('catchup')")
    assert rec(L, ns).s == "on" and rec(L, ns).part == "drop"


def test_progress_reads_counts_or_the_text():
    L, ns = boot()
    e = L.eval("{ id = 1, objectives = { { text = 'Scouts slain: 3/4', done = false }, { done = true } } }")
    assert ns.CatchUpProgress(e) == pytest.approx((0.75 + 1) / 2)


def test_the_flight_paths_part_ends_once_you_have_them_all():
    # 2026-12-22, the product review: "0 flight paths on your way" stayed on the card till "Got it"
    L, ns = boot()
    L.execute(FLIGHT, ns)
    ns.GuideSteps(3)
    ns.CatchUpStart()
    for _ in range(3):
        ns.CatchUpSkip()
        if rec(L, ns).part == "travel":
            break
    assert rec(L, ns).part == "travel"
    ns.LearnFlight(99)
    box(L, ns)
    assert rec(L, ns).s == "done"


def test_the_second_click_drops_only_what_the_first_named():
    L, ns = boot()
    take = lambda q: L.execute(f"for i = #MOCK.log, 1, -1 do if MOCK.log[i].id == {q} then table.remove(MOCK.log, i) end end")
    take(321)
    ns.CatchUpStart()
    ns.CatchUpDrop()                                                 # names the 11
    take(316)
    L.execute(f"table.insert(MOCK.log, {_entry(321, 1, 8)})")        # taken since: not named
    ns.CatchUpKeep(320, True)
    ns.CatchUpDrop()
    assert sorted(L.eval("MOCK.dropped").values()) == sorted(set(GRAY + OFF) - {316, 320, 321})
