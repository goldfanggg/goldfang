"""The travel clock (2026-12-05, the owner, after a day of travel complaints: "I think we should be calculating the travel
time, and going off that, I think travel keeps coming up as an issue how can we resolve that?"). Travel.lua times each
way to the next step (walk on the ground, fly by the flight paths you know, hearth, a boat) and takes the quickest; no
distance decides it. Each of the day's complaints is a case here."""
import pytest

from tests.test_guide import DB, _q, _travel_boot

lupa = pytest.importorskip("lupa.lua51")

QUESTS = {**DB["quests"], 151: _q("Far Away", 26, 11)}   # (its giver: Thork, the Barrens' flight master)


def _boot(barrens_off, ground=1.0, over=1000.0, quests=None):
    """you in Thousand Needles by Cliffwatcher Longhorn's flight path (10), Thork's (11) in the Barrens barrens_off
    yards further; the walking map stood in: a walk over `over` yards straight is `ground` times it (a mesa in the
    way). MOCK.walks counts the walking map's searches"""
    L, ns = _travel_boot("z17 a151 t151", quests or QUESTS, {"flight": [10, 11]})
    # (the docks' maps, Durotar's, Tirisfal's and Stranglethorn's, on the other continent: no crossing here)
    L.execute(f"""C_Map.GetWorldPosFromMapPos = function(map, v)
        local off = map == 1413 and {barrens_off} or 0
        local cont = (map == 1411 or map == 1420 or map == 1434) and 2 or 1
        return cont, {{ x = (1 - v.y) * 1000 + off, y = (1 - v.x) * 1000 }} end
      MOCK.px, MOCK.py = 0.457, 0.507""")
    L.execute(f"""local ns = ...
      ns.WalkLater = nil
      MOCK.walks = 0
      ns.WalkFrom = function(cont, x, y, targets, limit)
        if debug.traceback():find("Travel.lua", 1, true) then MOCK.walks = MOCK.walks + 1 end   -- (travel's only)
        local out = {{}}
        for k, t in ipairs(targets) do
          local d = math.sqrt((t[1] - x) ^ 2 + (t[2] - y) ^ 2)
          out[k] = d > {over} and d * {ground} or d
        end
        return out
      end
      -- (the clock's first look, the walk to the step itself: one directed search, the same ground)
      ns.WalkHasMap = function() return true end
      ns.WalkPath = function(cont, x, y, tx, ty)
        local d = math.sqrt((tx - x) ^ 2 + (ty - y) ^ 2)
        return {{}}, d > {over} and d * {ground} or d
      end""", ns)
    return L, ns


def _know(L, *npcs):
    """the flight paths of these flight masters known (their flight maps opened)"""
    L.execute("GoldfangDB.settings.learn = false")
    for npc in npcs:
        L.execute(f"UnitGUID = function() return 'Creature-0-1-2-3-{npc}-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    L.execute("UnitGUID = function() return nil end")


def _first(ns):
    ns.GuideInvalidate()
    return ns.GuideSteps(3)[1]


def test_a_flight_under_1500_yards_is_taken_when_the_walk_on_the_ground_is_long():
    """2026-12-05 in game, the owner at Camp Taurajo's flight master, sent to walk to Thunder Bluff's warrior trainer
    1,384 yd off in a straight line (round the mesa and up the lift on foot): "is walking to this trainer from camp
    taurajo genuinely faster than flying"; "1min 52 flight vs a walk which was definitely longer". Flights were looked at
    only for a step 1,500 yd off in a straight line, and the walk was that line"""
    L, ns = _boot(1150, ground=2.5)
    _know(L, 10, 11)
    first = _first(ns)
    assert first.title == "Fly to The Barrens (Thork)"
    # (the why: each way's time, the one taken first; the walk the ground's, 2.5 times the 1,349 yd line)
    assert first.why == "Fly ~1 min (Cliffwatcher Longhorn → The Barrens) · or walk ~8 min"


def test_the_flight_a_minute_or_less_quicker_is_walked_and_the_step_says_so():
    """a flight has to save FLY_SAVES (a minute) over walking; walked, the step's own why gives both times when the
    flight came close (the walk to the step 272 s on the ground, to the flight master and the flight 213 s)"""
    L, ns = _boot(1150, ground=1.15, over=800)
    L.execute("MOCK.px, MOCK.py = -0.443, 0.507")   # (900 yd to the side of Cliffwatcher Longhorn)
    _know(L, 10, 11)
    first = _first(ns)
    assert not first.title.startswith(("Fly to", "Hearth to"))
    assert first.why.endswith("Walk ~5 min · or fly ~4 min (Cliffwatcher Longhorn → The Barrens)")


def test_nothing_is_searched_for_a_step_no_flight_or_hearth_could_help_with():
    """the speed check (2026-12-05: starting walks at a new character's login cost 21%): with no two flight paths and
    no home, or a step under TRIVIAL yards, the walking map isn't searched"""
    L, ns = _boot(1150, ground=2.5)
    first = _first(ns)
    assert first.title == "Get the flight path" and L.eval("MOCK.walks") == 0
    _know(L, 10)                                            # (one flight path: no flight to take)
    _first(ns)
    assert L.eval("MOCK.walks") == 0
    _know(L, 11)
    L.execute("MOCK.px, MOCK.py = 0.515, -0.6; MOCK.walks = 0")   # (by Thork: 241 yd from the step)
    _first(ns)
    assert L.eval("MOCK.walks") == 0


def test_the_hearth_on_cooldown_is_said_and_a_ready_one_is_timed():
    L, ns = _boot(1150, ground=2.5)
    _know(L, 10, 11)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 17, x = 51, y = 31, name = 'Crossroads' }}
      MOCK.counts[6948] = 1""")
    L.execute("MOCK.gametime = 5000; C_Container.GetItemCooldown = function() return 4400, 3600 end")   # (50 min left)
    first = _first(ns)
    assert first.title.startswith("Fly to") and first.why.endswith("· hearth on cooldown (~50 min)")
    L.execute("C_Container.GetItemCooldown = function() return 0, 0 end")
    first = _first(ns)
    # (home is by the step: the cast and the load, ~30 s, against the flight's ~1 min: a minute isn't saved, so the
    # flight shown stays (SWITCH_SECS) and the hearth isn't spent on it)
    assert first.title.startswith("Fly to") and "hearth ~1 min" in first.why


def test_the_hearth_is_taken_when_it_saves_a_minute_or_more():
    L, ns = _boot(3000, ground=2.5)
    _know(L, 10, 11)
    me = list(L.eval("GoldfangDB.travel").keys())[0]
    L.execute(f"""GoldfangDB.travel['{me}'].home = {{ area = 17, x = 51, y = 31, name = 'Crossroads' }}
      MOCK.counts[6948] = 1; C_Container.GetItemCooldown = function() return 0, 0 end""")
    first = _first(ns)
    assert first.title == "Hearth to Crossroads" and first.why.startswith("Hearth ~1 min · or fly ~3 min")


def test_a_flight_taken_is_timed_and_its_time_is_what_the_next_one_weighs():
    """the game gives no flight times (the flight map lists points, hops and costs): takeoff (TakeTaxiNode) to landing
    (control back, by a flight master) is kept per flight (Learn.lua), and the middle of your times is the flight's"""
    L, ns = _boot(1150, ground=2.5)
    _know(L, 10, 11)
    L.execute("GoldfangDB.settings.learn = true")
    L.execute("UnitGUID = function() return 'Creature-0-1-2-3-10-0000ABCD' end; MOCK.fire('TAXIMAP_OPENED')")
    ns.TravelTookOff()                                       # (the click on Thork's flight point)
    L.execute("MOCK.gametime = MOCK.gametime + 600; MOCK.px, MOCK.py = 0.515, -0.841")   # (10 min later, at Thork)
    L.execute("MOCK.fire('PLAYER_CONTROL_GAINED')")
    assert L.eval("GoldfangDB.learn.fly['10>11']") == "600"
    assert ns.LearnedFlightTime(10, 11) == 600
    fms = {fm.id: fm for fm in ns.TravelKnown().values()}
    assert ns.TravelFlightSecs(fms[10], fms[11]) == 600
    assert ns.TravelFlightSecs(fms[11], fms[10]) < 120       # (the other way: not flown, its straight line)
    # back by Cliffwatcher Longhorn: a 10 minute flight against an 8 minute walk is walked now
    L.execute("MOCK.px, MOCK.py = 0.457, 0.507")
    first = _first(ns)
    assert not first.title.startswith("Fly to") and "fly" not in first.why   # (not even close: not said)
    ns.LearnFlightTime(10, 11, 90)
    ns.LearnFlightTime(10, 11, 80)
    assert ns.LearnedFlightTime(10, 11) == 90                # (the middle of 600, 90, 80)


def test_a_flight_shown_stays_while_the_walks_are_worked_out_and_the_choice_is_a_minute_clear():
    """2026-12-04, the owner: "these screenshots are about 3 seconds apart, why isn't it a clear decision?": both sides
    are straight lines until both sides' walks are in, then the choice shown sticks unless another is SWITCH_SECS
    quicker (ns.TravelPick)"""
    L, ns = _boot(1150, ground=2.5)
    L.execute("""local ns = ...
      MOCK.later = {}
      ns.WalkLater = function(key, run, done) MOCK.later[#MOCK.later + 1] = { run, done } return true end""", ns)
    _know(L, 10, 11)
    seen = []
    for _ in range(4):
        seen.append(_first(ns).title)
        for job in list(L.eval("MOCK.later").values()):
            job[2](job[1]())
        L.execute("MOCK.later = {}")
    # (straight lines first: 1,349 yd is 3 min walked, the flight ~1 min: flown from the start, and still once the
    # ground's 8 min is in)
    assert set(seen) == {"Fly to The Barrens (Thork)"}, seen


def test_no_travel_while_escorting_even_when_a_flight_would_be_quicker():
    """2026-12-05 in game, the owner, walking Gilthares Firebough to Ratchet: "im on a patrol quest and it's asking me
    to hearth": the clock's rules on top: an escort under way, no flight, hearth or boat"""
    quests = {**QUESTS, 160: _q("Free From the Hold", 22, 10, escort=True)}
    L, ns = _travel_boot("z17 a151 t151", quests, {"flight": [10, 11]})
    _know(L, 10, 11)
    assert _first(ns).title.startswith("Fly to")
    L.execute("table.insert(MOCK.log, { id = 160, title = 'Free From the Hold', complete = false, objs = {} })")
    ns.EscortStarted(160)
    titles = [s.title for s in (ns.GuideInvalidate(), ns.GuideSteps(3))[1].values()]
    assert not any(x.startswith(("Fly to", "Hearth to", "Take the")) for x in titles)


def test_a_hand_in_close_by_comes_before_a_trip_the_clock_sends_you_on_nearer_than_1500_yards():
    """2026-12-05 in game, the owner: the hearth offered with a hand-in 200 yd off: "would make more sense to hand it in
    ... and then hearth". GuideOrder's hand-ins within LEAVE_NEAR came first only before a trip 1,500 yd off; the clock
    flies or hearths for nearer ones, and those count too (ns.TravelLeaves)"""
    L, ns = _boot(1150, ground=2.5)
    _know(L, 10, 11)
    assert _first(ns).title == "Fly to The Barrens (Thork)"
    w = L.eval("{ area = 17, x = 51.5, y = 30.9 }")
    assert ns.TravelLeaves(w)
    assert not ns.TravelLeaves(L.eval("{ area = 17, x = 10, y = 10 }"))
    L.execute("MOCK.gametime = MOCK.gametime + 601")
    assert not ns.TravelLeaves(w)                           # (remembered LEAVE_FOR: ten minutes)


def test_the_hand_in_by_the_flight_master_is_done_before_the_flight_the_clock_offers():
    """the same in the guide: a finished quest's hand-in 300 yd off (over HANDIN_NEAR, inside LEAVE_NEAR) and the step
    1,349 yd on: the clock flies there, and the hand-in comes first, then the flight"""
    quests = {**QUESTS, 152: _q("Near Done", 25, 10)}       # (taken from and handed in to Cliffwatcher Longhorn)
    L, ns = _boot(1150, ground=2.5, quests=quests)
    L.execute("MOCK.px, MOCK.py = 0.457, 0.207")             # (300 yd from Cliffwatcher Longhorn, away from the Barrens)
    _know(L, 10, 11)
    L.execute("table.insert(MOCK.log, { id = 152, title = 'Near Done', complete = true, objs = {} })")
    seen = [_first(ns).title, _first(ns).title]
    assert seen[0] == "Fly to The Barrens (Thork)" or seen[0] == "Hand in Near Done", seen
    assert seen[1] == "Hand in Near Done", seen
    # (handed in: the flight now; MOCK.px stays, so it's the walk to the flight master and the flight)
    L.execute("MOCK.log = {}; MOCK.done[152] = true")
    assert _first(ns).title == "Fly to The Barrens (Thork)"


def test_the_why_line_puts_the_way_taken_first():
    L, ns = _boot(1150)
    c = L.eval("{ walk = 400, fly = 100, hearthNote = 'hearth on cooldown (~12 min)' }")
    assert ns.TravelWhyLine("fly", c) == "Fly ~2 min · or walk ~7 min · hearth on cooldown (~12 min)"
    assert ns.TravelWhyLine("walk", c) == "Walk ~7 min · or fly ~2 min · hearth on cooldown (~12 min)"
    c = L.eval("{ walk = 2820, boat = 250, boatWhat = \"the zeppelin to Grom'gol\" }")
    assert ns.TravelWhyLine("boat", c) == "Zeppelin ~4 min (to Grom'gol) · or walk ~47 min"


def test_you_walk_at_40_until_you_can_ride():
    # (2026-12-06: riding at 40 costs 100 g; it was taken as riding from 40 whatever. Now: seen mounted, or a riding
    # spell known, kept for the character; under 40 never)
    L, ns = _boot(2000)
    L.execute("MOCK.lvl = 45; IsMounted = function() return false end")
    assert not ns.TravelCanRide() and ns.TravelPace() == 7
    L.execute("IsMounted = function() return true end")
    assert ns.TravelCanRide() and ns.TravelPace() == 7 * 1.6
    L.execute("IsMounted = function() return false end")
    assert ns.TravelCanRide()                                  # (off the mount now: you still can)
    L.execute("MOCK.lvl = 30")
    assert not ns.TravelCanRide() and ns.TravelPace() == 7


def test_ruling_a_boat_out_early_never_changes_the_way_picked(monkeypatch):
    """2026-12-29, the speed check: ten docks' trips were worked out on every pass at 60, nearly all of them hopeless. One
    whose ways to the dock and on can't be quick enough even in straight lines, or by a flight that takes no time, is left
    out before that. In six made-up worlds (the zones thrown about on one continent), 400 trips each, the way picked and
    why are the same as with every dock worked out, and boats are among them"""
    import random
    from pathlib import Path

    def ways(early):
        read = Path.read_text

        def text(self, *a, **k):
            s = read(self, *a, **k)
            if not early and self.name == "Travel.lua":
                assert s.count("least < most and") == 1
                s = s.replace("least < most and", "true and")
            return s
        monkeypatch.setattr(Path, "read_text", text)
        rnd, out = random.Random(7), []
        for _ in range(6):   # (a world each: Goldfang keeps where docks and flight masters are)
            L, ns = _travel_boot("z17 a151 t151", QUESTS, {"flight": [10, 11]})
            at = ",".join(f"[{m}]={{{rnd.randint(0, 22000)},{rnd.randint(0, 22000)}}}" for m in (1441, 1413, 1411, 1434, 1420))
            L.execute(f"""local at = {{{at}}}
              C_Map.GetWorldPosFromMapPos = function(map, v)
                local o = at[map] or {{ 0, 0 }}
                return 1, {{ x = (1 - v.y) * 1000 + o[1], y = (1 - v.x) * 1000 + o[2] }} end""")
            _know(L, 10, 11)
            go = L.eval("""function(ns, area, x, y, px, py)
                MOCK.px, MOCK.py = px, py
                ns.GuideInvalidate()
                local o = {}
                for _, v in ipairs(ns.TravelSteps({ area = area, x = x, y = y }, 0, {})) do
                  local p = v.special or v
                  o[#o + 1] = tostring(p.title) .. '|' .. tostring(p.why)
                end
                return table.concat(o, ';') end""")
            for _ in range(400):
                out.append(go(ns, rnd.choice([17, 14, 33, 85]), rnd.randint(5, 95), rnd.randint(5, 95), rnd.random(), rnd.random()))
        monkeypatch.setattr(Path, "read_text", read)
        return out
    early, all_ = ways(True), ways(False)
    assert early == all_
    assert sum("Take the" in w for w in early) >= 5 and sum("Fly to" in w for w in early) >= 5, early
