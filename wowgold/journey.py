"""The levelling route as one journey (2026-11-23, the owner after Durotar: "the pathing and routing need to be
optimal ... it should flow though the zones, and into other zones if needed where it makes sense ... Really full
should probably determine the route, with gold/speed quests being selected where it makes sense"; docs/route-redesign.md
on the owner's PC; they chose "Yes, rebuild").

  the pool      every quest your side can take solo in the open world, dungeon and group quests too (the game asks you
                whether to do those, Guide.lua), less what a levelling route has no use for (POOL_OUT, the other side's
                lands, raids, quests with nowhere to start)
  the journey   one zone visit after another. A visit is a stay on one map: everything there that's for your level, as
                one sweep (plan_visit), then the next visit is the map that gives the most for the time it takes to get
                there and do it (travel between maps: TRAVEL, a continent's zones near each other, a boat between them)
  a visit       its steps (accept, objectives, hand-in) in the order that walks least while keeping the rules: a quest
                before its follow-up, nothing taken before your level allows (your level along the way from the XP of
                what's handed in and of the kills), objectives HARD_OVER over you left for later, the 40-quest log
                (LOG_CAP), a timed quest or an escort done at once. Built nearest-first with a look ahead, then improved
                by moving steps and runs of steps while the walk gets shorter and the rules hold
  the routes    the completionist route is the journey. The levelling route is the same journey with fewer stops
                (select): the quests that pay for their time, XP per minute with the walk they add, and enough of the
                rest to stay on level for what comes next (never LEVELLING_OUT's, measured slower); the journey's order of visits is kept and each visit's walk
                planned again for what's left. After it, the quests after 60 that pay well enough (after_sixty), which
                the game adds with Mount money on (2026-11-25, the owner: "collapse the paths as you described": Fast,
                Balanced and Gold were three routes, and chosen from one set of ways all three picked the same one)
"""
from __future__ import annotations

import json
import math
import os
from collections import defaultdict
from pathlib import Path

from . import camps as CM
from . import walkratio as WR
from . import guide as G
from . import mapworld as MW
from . import standings as ST
from . import routetime as RT
from .questnotes import HOURLY
from .advisor import XP_AT, level_of_xp as level_of   # (2026-12-08: one XP-to-level search for everything, advisor's)

VERSION = 55   # bump when the journey changes (questdb's cache of the built route goes by it; the release refuses a
               # route a planner of another version built: 2026-12-01, 0.29.9's solo route, sweep and item steps never
               # reached a game, the cached route of before still matching. 43: no_group, sweep, Quest.objstart;
               # 44: the builder's measure with mobs' levels and the guide's hold, routetime.hours;
               # 45: walks over the terrain, walkratio; 48: picks that don't go by a set's order, the solo route's
               # removal-walk selection, EXTRA_PICKS; 49: the zones' sizes in any process (guide.build_steps),
               # early_keep, each side's EARLY_TRIM and the Alliance's ZONE_WAIT in FACTION_SETTINGS); 50: a kill's
               # time with the quests' gear (killtime.green_share, weapon_dps: whites to 9, greens in by 20);
               # 51: the open world's mobs with their id 0 spawns (classicdb.spawn_entries: killtime's tables);
               # 52: the walking map and walk ratios rebuilt with the id 0 spawns' patrols (Thousand Needles, Feralas)
               # 53: routetime pays the class trainer before the mount (TRAIN_DUE): riding from 45-49, not 40-42
               # 54: routetime holds objectives as Guide.lua's holdOf: by a fight level only, never a group quest's
               # 55: the zones where they are and at their size (mapworld), the walk between zones over the terrain (WR.far)

LOG_CAP = G.LOG_CAP
LEVEL_AHEAD = 3      # a quest up to this many levels over you is taken (orange: guides take them)
HARD_OVER = 3        # objectives this many levels over you wait (up to 2 over are done, as guides do)
# objectives planned by the level of their mobs (Quest.olvl, camps.fight_level), not the quest's (the guide holds them
# so: Guide.lua's OWN_OVER). Off: planned at the quest's level as before, the guide holding them, the builder's measure
# (routetime.hours) knowing the hold and the fights over you. 2026-12-01, the play-through to 60 (warrior), the new
# guide: on, the Horde 119-121 h and the Alliance 125-126 h; off, the Horde 120-121 h, the Alliance 114-116 h (solo
# 136 h), against the routes of before 116-118 h (solo 140-154); so off, and the route check keeps each side's quicker
OBJ_BY_FIGHT = bool(int(os.environ.get("GF_OBJ_BY_FIGHT", "0")))
SAME_SPOT = 1.0      # map percent: steps this close are at the same place (an NPC's accept and hand-in)
LOOK = 6             # stops looked ahead when choosing the next one (guide._tour_first's loop)
WINDOW = 80          # steps: how far the improvement moves a step
TWO_OPT = os.environ.get("GF_TWO_OPT") == "1"   # (improve: stretches turned round; tried 2026-12-02)
TWO_OPT_SPAN = 14   # steps: the longest stretch turned round
CROSS_NEAR = 4       # a quest done on another map is taken when that map has this many quests for its level
# choosing the next visit: a hand-in's XP counts for HANDIN_WEIGHT of itself (the work's done: it's had whenever you pass,
# so hand-ins wait to be batched, or for a full log, not a trip each), and each visit costs VISIT_SEC more (a first try
# made 319 visits against a guide's 147, Orgrimmar 21 times)
HANDIN_WEIGHT = 0.25
VISIT_SEC = 180.0
SMALL_VISIT, HANDIN_BATCH, SMALL_SHARE = 3, 4, 0.2   # a trip for under 3 steps, or for under 4 hand-ins alone: a fifth
AHEAD_LEVELS, AHEAD_MIN = 4, 6   # a zone with 6 quests or more in the 4 levels past what you can take: a trip back
# a zone entered while most of what's left there is still a few levels over you (2026-12-04, the owner: "do 2", the 25-40
# dig: Desolace crossed four or five times between 31 and 33 and come back to at 36): its value counted down by
# ZONE_WAIT_COST when the quests it has within ZONE_WAIT_LEVELS past what you can take are over ZONE_WAIT of what's left
# there for your level and those (GF_ZONE_WAIT: 0 is off). Measured 2026-12-05, every way built and played to 60 (warrior,
# group): at 0.4 the best ways beat the route players had on all eight races (Orc 121.6 -> 120.2 h, Human 118.1 -> 115.7,
# Dwarf and Gnome 121.8 -> 115.7, the rest -1.4 to -1.5; the Human's 25-40 37.8 -> 33.0 h), the same build with it off
# peaking at 122.9 / 120.0; 0.5 a little less, 0.6 at half the cost nothing. The owner: "go ahead"
ZONE_WAIT = float(os.environ.get("GF_ZONE_WAIT", "0.4"))
ZONE_WAIT_LEVELS = int(os.environ.get("GF_ZONE_WAIT_LEVELS", "5"))
ZONE_WAIT_COST = float(os.environ.get("GF_ZONE_WAIT_COST", "1.0"))
GRIND_LEVELS = 1    # only small trips left and a proper visit opens within this many levels: grind to it instead
RETURN_VISIT = 3    # going back to a zone already visited: for this many steps or more (2026-11-23: 10 tried for
                    # Desolace's six short visits; more visits and more walking overall, so as any other trip)
SMALL_TRIP_SEC = 240.0   # ...and when only those are left, one farther than this is left out
# a faction's own settings over the module's, while its journey is built (build). The Horde's (2026-11-28, the
# play-through against the reference, 25 to 40: the Orc 8.5 h behind, the Undead warrior 5.7 and priest 7.8, in 85
# zone visits to its 45, with 57 flights and 18 crossings: a zeppelin and a flight each way for a quest or two at a
# time, Orgrimmar to Undercity and back, and 1.9 h ground waiting for quests to open): a trip for under 6 steps is a
# small one (SMALL_VISIT 6: one quest's accept, objectives and hand-in, and a step or two more; it was 3) and the other
# side of the sea is taken only when it's twice as good (CONTINENT_STICK 2.0, it was 1.6). Measured on the play-through, --camps --field --bags,
# levelling, routes built from two captures of the quest data (2026-11-28, 2026-11-26), to 25/40/60: Orc 17.4/50.9/96.8
# -> 17.4/44.0/90.4 and 17.4/46.3/95.4 -> 17.3/45.5/89.2, Undead warrior 14.6/45.9/91.9 -> 14.6/40.2/86.2 and
# 14.7/41.7/90.8 -> 14.5/41.6/85.9, Undead priest 15.1/48.0/93.3 -> 15.1/41.2/89.0 and 15.0/42.1/90.1 -> 14.6/40.7/86.5.
# (Each alone was less: SMALL_VISIT 6 -2.2/+1.0/+0.3 h to 60, CONTINENT_STICK 2.0 -1.9/-1.9/-0.9; 5 and 7, and a
# crossing priced at 10 minutes, DOCK_SEC 600, helped on one capture and less on the other.) The Alliance keeps the
# module's: there the same were up to 0.5 h slower to 25 (Human 14.5 -> 15.0) and the Night Elf 0.2 h slower to 60.
# 2026-12-07, each side's early trim (EARLY_TRIM: the long trips cut from the quests under SPLIT_LEVEL) and the
# Alliance's zone wait (ZONE_WAIT), on the route check's data (the release's quest data, played as tools/route_check.py
# plays it: warrior, --camps --field, levelling, to 60 (to 25), grouped and solo), with early_keep. The Horde's trim
# 0.5 (0.7 before): grouped Orc 140.3 (21.1) -> 141.0 (19.9), Undead 137.0 (19.7) -> 138.1 (18.9); solo Orc 157.2
# (20.3 -> 20.2), Undead 154.9 (19.1 -> 18.9); 1.0 the same as 0.7, none Orc 142.7 (20.0) / 159.6 (20.5) solo. The
# Alliance's no trim and a zone wait of 0.3 (0.7 and 0.4 before): grouped Human 137.5 (19.4) -> 134.4 (17.7), Night Elf
# 139.9 (21.3) -> 138.0 (20.4); solo Human 151.9 (19.1) -> 142.5 (18.0), Night Elf 152.0 (20.2) -> 142.5 (19.3). The
# same wait with the trims of 0.7 and 1.0: grouped 132.0/133.3 both, solo 148.3/149.9 and 145.0/147.1 (the Human 18.8
# and 18.7 h to 25); the wait 0.3 for the Horde: grouped Orc 143.5-144.6, solo 167.8 h. (One capture: the route moves
# a few hours either way with small changes, 2026-12-07's four quest orders, journey.py's note by EXTRA_PICKS)
FACTION_SETTINGS = {"H": {"CONTINENT_STICK": 2.0, "SMALL_VISIT": 6, "EARLY_TRIM": 0.5},
                    "A": {"EARLY_TRIM": None, "ZONE_WAIT": 0.3}}
# what the walk's order costs besides walking, in map percent (2026-11-23: Vile Familiars and Thazz'ril's Pick, taken in
# the valley at 4, were done on the way north and handed in at 11, the shortest walk but not how anyone plays it): each
# step a finished quest waits to be handed in, each level a hand-in is under you past GREY_FROM; and the next stop is
# chosen with the quests you have counting at MINE_SHARE of their distance (finish what you have before taking more)
HOLD_COST = 0.25
EXIT_PCT = 45.0     # map percent from the centre: where a map is left towards the next (exit_point)
EXITS = 0           # build's re-planning with the way out counted (refine_exits; 0: off)
# starting zones built area by area: their areas' size (map percent), and whether areas are drawn around centres (the
# busiest spot and all near it) rather than chained (spots near one to the next). The play-through's say, 2026-11-24:
# chained helped Durotar and Elwynn; in Dun Morogh and Teldrassil, thick with quests, chains joined up into one area
AREA_PLAN_ZONES = {"Durotar": (5.0, False), "Elwynn Forest": (5.0, False), "Dun Morogh": (8.0, True),
                   "Teldrassil": (15.0, True)}
AREA_CENTRED = False   # (the zone being built's)
# plan_visit area by area, areas this many map percent across (_next; 0: the nearest step each time): the shared journey's
# (2026-11-25, the play-through, hours to 25 for six races: 79.3 to 78.7, none slower); starting zones: AREA_PLAN_ZONES
AREA_PLAN = 5.0
AREA_OVERHEAD = 10.0   # map percent: an area's walk counted on top of the way there, when choosing the next
AREA_MOVES = 0      # improve's area moves on (0: off)
AREA_RADIUS = 5.0  # map percent: objectives this close, one to the next, are one area (improve's area moves)
AREA_JOIN = 15.0   # ...and its stretch is tried after steps this close to where it starts
CARRY_COST = 0.0   # map percent a step, for each quest taken whose objectives are here and doable, not being done
# (measured again 2026-12-06 with kill times by class, the release's data, ways at margins 1.0/1.2 and the gold pick,
# no trim, each played to 60: the best way Orc/Human 128.9/126.2 h at 0, 130.3/126.1 at 0.5, 136.4/126.7 at 2.0;
# the planner's own pick 128.9/127.3, 130.3/126.1, 137.1/133.1; quests carried 3+ h no fewer. Left off)
# two quests whose objectives share a place (within guide.MERGE_DIST) done in two goes, not one step: what it costs, in
# map percent (2026-11-25 in game, the owner, at the Crossroads: "you have me farming plainstriders without picking up
# the other quests when some of these mob groups overlap, I could be doing 3 quests at the same time but im doing one
# and waiting for respawns"; the walk alone saw nothing lost, the beaks were by the gate). improve's overlap moves take
# the other quest up first and its objectives alongside. 0: off
OVERLAP_COST = 6.0
# a quest whose mobs are spread thin over the whole zone (Raptor Thieves over the Barrens: 51 spawns in 34 of the map's
# 4% squares, the busiest with 4): done as you go, its objectives step last in the visit (actions) and never merged
# with a camp's (objectives_overlap). Spread = its objective map's spawns in SPREAD_CELLS or more squares, the busiest
# with SPREAD_TOP of them or less, SPREAD_RMS map % or more round their middle (2026-11-25 in game, the owner: "this
# quest has raptors few and far between over the whole barrens, other guides just has this as a do this if you see them
# while doing other quests rather than running all over the barrens")
SPREAD_CELLS, SPREAD_TOP, SPREAD_RMS = 12, 0.15, 9.0
# the walk round camps of mobs well over you counts (wowgold.camps, as the arrow goes round them: Danger.lua; 2026-11-25,
# the owner: "do the planner detour cost and simulator too")
DETOUR = True
# a quest whose giver or objectives are in a camp of mobs well over you is held by the game until you're clear of it
# (Guide.lua's heldAt, wowgold.camps.hold_lifts: 2026-11-27, the owner, on a level 6 priest sent to Seeking Refuge, an
# escort by the Vile Fin camp): the planner takes that level as the quest's required level, so the route has it where
# you'll be by then (in a later visit to its zone, or not at all). True: every quest the game would hold; "escort":
# escorts only (what the game holds as shipped); False: off. Off: measured 2026-11-27 on the play-through to 60 (routes
# rebuilt from the same capture), "escort" was Orc -0.2, Undead -0.2, Human +8.4, Night Elf +6.1 h with the game's hold
# alike (the rebuild reshuffles the route), and True left the game's full hold +6 to +21 h
CAMP_HOLD = False
GREY_FROM, GREY_COST = 3, 3.0
MINE_SHARE = 0.75
# a zone on the continent you're on counts this many times over when choosing the next (2026-11-23: between 29 and 49
# the gold path crossed the sea a dozen times, Desolace and Stranglethorn by turns; a guide does one side's levels, then
# the other's)
CONTINENT_STICK = 1.6
PACE_MARGIN = 1.05
KXP_BY_PHYSICS = os.environ.get("GF_KXP_BY_PHYSICS", "1") != "0"   # (Quest.kxp: RT.mob_xp's, 2026-12-02)
STOP_MARGIN = 1.10   # a levelling path goes on past the XP for its last level (the estimates are rough: 2026-12-02,
                     # at 1.03 the play-through came to 59 with the route done and ground the rest, 8 h at the
                     # dearest level; quests past what the estimate needs are done only if you're short)       # the completionist's pace: a little over, so the last zones aren't short of their levels

# getting between maps, in seconds: a map's own walk is walk_sec (its own size); another zone on the same continent
# ZONE_SEC plus FLY_SEC per percent of the continent between them; another continent BOAT_SEC (a boat or a zeppelin,
# its wait, and getting to the dock). Rough, and only the order between choices matters
def walk_sec(pct: float, m, level: int = 1) -> float:
    """seconds to walk pct map percent on map m at a level (guide.walk_min: the zone's own size, your mount)"""
    return G.walk_min(pct, m, level) * 60
ZONE_SEC, FLY_SEC, BOAT_SEC, UNKNOWN_SEC = 60.0, 4.0, 420.0, 240.0
# where each zone's middle is, by name: its continent, and east and south of the world's middle in hundredths of
# RT.CONTINENT_YARDS, from the game's own table (wowgold.mapworld; 2026-12-24, the play review: percents of the continent's
# map typed in by hand, taken for a square, had put the zones 1.7 times too far apart in the middle)
GEO = {n: MW.geo(n, RT.CONTINENT_YARDS) for n in (
    # Kalimdor
    "Teldrassil", "Darnassus", "Darkshore", "Moonglade", "Winterspring", "Felwood", "Mount Hyjal", "Ashenvale",
    "Azshara", "Stonetalon Mountains", "Orgrimmar", "Durotar", "The Barrens", "Mulgore", "Thunder Bluff",
    "Desolace", "Dustwallow Marsh", "Thousand Needles", "Feralas", "Shen'dralas", "Tanaris", "Un'Goro Crater",
    "Silithus",
    # the Eastern Kingdoms
    "Tirisfal Glades", "Undercity", "Silverpine Forest", "Western Plaguelands", "Eastern Plaguelands",
    "Alterac Mountains", "Hillsbrad Foothills", "The Hinterlands", "Arathi Highlands", "Wetlands", "Dun Morogh", "Ironforge",
    "Loch Modan", "Badlands", "Searing Gorge", "Burning Steppes", "Redridge Mountains", "Elwynn Forest",
    "Stormwind City", "Westfall", "Duskwood", "Deadwind Pass", "Swamp of Sorrows", "Blasted Lands", "Stranglethorn Vale",
    "Riverglades")}
# the Skyborne start on their own island (the Riverglades were here too till 2026-12-24: they're reached on foot from
# Redridge and the Badlands, by both sides' flights and by boat from Tanaris)
ISLANDS = {"Zephras Isle": 300.0}
CAPITAL = {"H": {"Orgrimmar", "Thunder Bluff", "Undercity"}, "A": {"Stormwind City", "Ironforge", "Darnassus"}}
# the other side's levelling lands (2026-11-23: a Horde route went to Westfall for Captain Sander's treasure and to
# Duskwood for its missions): a quest whose giver stands only there isn't in the route
LANDS = {"H": {"Westfall", "Loch Modan", "Darkshore", "Redridge Mountains", "Duskwood", "Wetlands"},
         "A": {"Silverpine Forest"}}
# quests no levelling route wants that the data doesn't mark as repeatable: Field Captain Palandar's Duskwood Missions
# (Nightmare incursions, done over and over)
# (and the quests offered about once an hour: 2026-12-26 in game, the owner, "ran all over the map for this guy", "just
# found him... no quest"; 2026-12-29, the route review: neither of the other guides uses them)
POOL_OUT = set(range(81730, 81748)) | HOURLY
# quests the levelling route leaves out, with the quests that need them (left_out); the completionist's journey keeps
# them. Each was measured by the play-through (tools/playthrough.py, --camps --field, to 60): the route built without
# it, against the same data with it, on three builds
#   Horde, 552 Helcular's Revenge, 550 Battle of Hillsbrad (the last part, handed in at Undercity), 513 Elixir of
#     Agony (the second part, and the three after it): Tarren Mill to Undercity and the south of Hillsbrad and back at
#     27-30. To 60, Orc 93.1 to 89.4 h, Undead 89.9 to 86.6 (and on two other builds -0.8/-1.4, -0.9/-1.1); to 25 the
#     same or quicker
#   Alliance, 1021 Vile Satyr! Dryads in Danger and 1031 The Branch of Cenarius (Ashenvale, level 32, and the quest
#     after them): a trip back to Kalimdor at 29. To 60, Human 94.1 to 88.1 h, Night Elf 94.9 to 89.4 (and on two
#     other builds -8.4/-7.0, -5.9/-6.5; on a third -1.6/-0.8, with 25 reached 0.3/0.9 h later); to 25 the same
LEVELLING_OUT = {552, 550, 513, 1021, 1031}


def left_out(J, pool) -> set:
    """LEVELLING_OUT's quests in pool and every quest in pool that needs one of them: all of pre, all of an either-or
    pre1, or the quest whose kills drop the item that starts it (J.carrier)"""
    out = {q for q in LEVELLING_OUT if q in J.Q}
    grew = bool(out)
    while grew:
        grew = False
        for q in pool:
            if q in out or q not in J.Q:
                continue
            Q = J.Q[q]
            if (any(p in out for p in Q.pre) or (Q.pre1 and all(p in out for p in Q.pre1))
                    or J.carrier.get(q) in out):
                out.add(q)
                grew = True
    return out


def travel_sec(a: str | None, b: str | None) -> float:
    """Seconds to get from zone a to zone b (names). The same zone: 0."""
    if a is None or b is None or a == b:
        return 0.0
    if a in ISLANDS or b in ISLANDS:
        return ISLANDS.get(a, 0.0) + ISLANDS.get(b, 0.0)
    ga, gb = GEO.get(a), GEO.get(b)
    if not (ga and gb):
        return UNKNOWN_SEC
    d = ((ga[1] - gb[1]) ** 2 + (ga[2] - gb[2]) ** 2) ** 0.5
    return ZONE_SEC + FLY_SEC * d + (BOAT_SEC if ga[0] != gb[0] else 0.0)


# trips as you make them (2026-11-25, the play-through against the reference, hours to 25: travel_sec has every trip a
# flight, a minute and 4 s a percent of the continent, where the play-through walks 51 s a percent until you know the
# flight paths at both ends: a quarter of the walking to 25 was some ten trips of 2,500 yd or more, Westfall to Loch
# Modan on foot at 15, Stonetalon to Darkshore at 24, and the journey chose its next zone thinking them a few minutes).
# Journey.trip: on foot, or by the flight paths of the zones the journey has been to; another continent by its docks
TRIPS = True
# ...while you're under TRIPS_TO, and each visit then costs VISIT_SEC_EARLY (fewer, longer stays while trips are walks).
# The play-through, the 8 races to 25 (Gold, Fast, hours in all) and an Orc warlock and a Human warrior to 60 (Orc Fast,
# Human Fast, Orc Gold, Human Gold): before, 133.6, 135.1 and 99.4, 104.2, 92.7, 97.5; to 40 at 600 s, 129.6, 125.7 and
# 100.7, 94.2, 91.1, 98.5; tried: to 60 (128.5, 128.5; Orc Fast 105.3), to 30 (Orc Fast 111.2), to 35, to 45, 180 s
# (Fast to 25 136.4), 900 s and 1200 s (Orc Gold 95.2 and 95.6)
TRIPS_TO = 40
VISIT_SEC_EARLY = 600.0
# (2026-12-16, the guide review's stage 7: one time model. The continent's span, the speeds on foot and on a flight, a
# flight's takeoff and landing and a boat's crossing are routetime's, which Travel.lua's copies are held to by
# tests/test_shared_constants.py; they had been typed in here as the same numbers, 36,000 yd, 7 and 30 yd a second,
# 20 s and 240 s, so the values and the routes built from them are unchanged)
RUN_PCT = RT.CONTINENT_YARDS / 100 / RT.RUN_YPS   # seconds a percent of a continent on foot (~36,000 yd, 7 yd a second)
FLY_PCT = RT.CONTINENT_YARDS / 100 / RT.FLY_YPS   # ...on a flight the game's chart hasn't (_fly)
FLY_WAIT = RT.FLY_SECS                            # a flight's take-off and landing
DOCK_SEC = RT.BOAT_SECS                           # a boat or zeppelin: the wait and the crossing
# the zones with a flight master of your side (the game's, public); a capital's own or the one beside it
FLIGHTS = {
    "A": {"Stormwind City", "Ironforge", "Teldrassil", "Darnassus", "Westfall", "Loch Modan", "Redridge Mountains",
          "Duskwood", "Wetlands", "Arathi Highlands", "Hillsbrad Foothills", "Darkshore", "Ashenvale",
          "Stonetalon Mountains", "Desolace", "Feralas", "Dustwallow Marsh", "Tanaris", "Stranglethorn Vale",
          "The Barrens", "Searing Gorge", "Burning Steppes", "Blasted Lands", "The Hinterlands", "Western Plaguelands",
          "Eastern Plaguelands", "Winterspring", "Felwood", "Azshara", "Silithus", "Un'Goro Crater", "Moonglade",
          "Mount Hyjal", "Riverglades"},
    "H": {"Orgrimmar", "Thunder Bluff", "Undercity", "The Barrens", "Silverpine Forest", "Hillsbrad Foothills",
          "Stonetalon Mountains", "Ashenvale", "Thousand Needles", "Desolace", "Feralas", "Dustwallow Marsh",
          "Tanaris", "Stranglethorn Vale", "Arathi Highlands", "Badlands", "Swamp of Sorrows", "The Hinterlands",
          "Searing Gorge", "Burning Steppes", "Felwood", "Azshara", "Winterspring", "Moonglade", "Un'Goro Crater",
          "Silithus", "Eastern Plaguelands", "Riverglades", "Mount Hyjal"},   # (Mount Hyjal, Forever's: both sides' flight master in
                                                                 # the shipped data, 2026-12-16)
}
# the boats and zeppelins between the continents, both ways: the zones their docks are in
DOCKS = {"A": [("Wetlands", "Darkshore"), ("Wetlands", "Dustwallow Marsh"), ("Stranglethorn Vale", "The Barrens"),
               ("Stormwind City", "Darkshore"), ("Hillsbrad Foothills", "Darkshore"), ("Tanaris", "Riverglades")],
         "H": [("Durotar", "Tirisfal Glades"), ("Durotar", "Stranglethorn Vale"),
               ("Stranglethorn Vale", "The Barrens"), ("Tanaris", "Riverglades")]}
# ...and on one continent, where there's no way on foot
FERRIES = {"A": [("Teldrassil", "Darkshore"), ("Darnassus", "Darkshore")], "H": [("Tirisfal Glades", "Stranglethorn Vale")]}


def _gd(a: str, b: str) -> float:
    ga, gb = GEO[a], GEO[b]
    return ((ga[1] - gb[1]) ** 2 + (ga[2] - gb[2]) ** 2) ** 0.5


def _walk(a: str, b: str) -> float:
    """the way on foot between two zones' middles, as _gd: their straight line times the walk over it (walkratio.far)"""
    return _gd(a, b) * WR.far(MW.centre(a), MW.centre(b))


_FLY: dict = {}


def _fly(a: str, b: str) -> float:
    """seconds of the flight between two zones' flight masters, by the game's own flight paths (routetime.flight_rows)"""
    if not _FLY:
        from .flight_data import LEGS, ZONES
        for x, row in RT.flight_rows({i for k in LEGS for i in k}).items():
            for y, s in row.items():
                k = (ZONES[x], ZONES[y])
                if x != y and s < _FLY.get(k, 1e9):
                    _FLY[k] = s
    beside = {"Darnassus": "Teldrassil"}   # (its flight master is Rut'theran Village's)
    s = _FLY.get((beside.get(a, a), beside.get(b, b)))
    return _gd(a, b) * FLY_PCT if s is None else s


def land_sec(a: str, b: str, known) -> float:
    """Seconds from zone a to zone b on one continent: on foot, or by two flight paths you know (known: zone names)."""
    best = _walk(a, b) * RUN_PCT
    cont = GEO[a][0]
    ks = [k for k in known if k in GEO and GEO[k][0] == cont]
    for f in ks:
        fa = _walk(a, f) * RUN_PCT
        if fa >= best:
            continue
        for t in ks:
            if t != f:
                c = fa + _fly(f, t) + FLY_WAIT + _walk(t, b) * RUN_PCT
                if c < best:
                    best = c
    return best


def trip_sec(a: str | None, b: str | None, f: str, known) -> float:
    """Seconds from zone a to zone b as you'd make the trip (TRIPS above); travel_sec where the map can't say."""
    if a is None or b is None or a == b:
        return 0.0
    if a in ISLANDS or b in ISLANDS or a not in GEO or b not in GEO:
        return travel_sec(a, b)
    best = None
    if GEO[a][0] == GEO[b][0]:
        best = land_sec(a, b, known)
        for x, y in FERRIES.get(f, ()):
            for p, q in ((x, y), (y, x)):
                if GEO[p][0] == GEO[a][0]:
                    best = min(best, land_sec(a, p, known) + DOCK_SEC + land_sec(q, b, known))
        return best
    for x, y in DOCKS.get(f, ()):
        for p, q in ((x, y), (y, x)):
            if GEO[p][0] == GEO[a][0] and GEO[q][0] == GEO[b][0]:
                c = land_sec(a, p, known) + DOCK_SEC + land_sec(q, b, known)
                if best is None or c < best:
                    best = c
    return best if best is not None else travel_sec(a, b)


class Quest:
    """What the planner needs of a quest. Spots per map, map percent."""
    __slots__ = ("id", "req", "lvl", "xp", "kxp", "gold", "coin", "mins", "timer", "escort", "grp", "pre", "pre1", "soft",
                 "give", "fin", "obj", "objmap", "item", "name", "kills", "mins0", "kxp0", "dropmap", "spread", "objstart",
                 "olvl", "flvl", "nkills", "ospot")

    def __init__(self, q, x, npcs, objects, items, drops=None, usual=None):
        self.id, self.name = q, x.get("name")
        self.req, self.lvl = x.get("req") or 1, x.get("lvl") or 1
        # the quest's own reward: gx is all in, its kills too, and the kills are kxp (2026-11-25, the play-through with
        # the XP counted once: the planner counted every quest's kills twice, so its picks fell short and you ground
        # 30-odd levels; Fast, picking least, ground most)
        self.xp = (x.get("xp") or x.get("xpe") or max(0.0, (x.get("gx") or 0) - (x.get("kxp") or 0))
                   or typical_xp(self.lvl))
        self.kxp = x.get("kxp") or 0
        self.gold = x.get("gv") or x.get("money") or 0
        # (its worth at vendor prices, the kills' loot as their coin: the release build's gv, prices out; LEVELLING_GOLD)
        self.coin = x.get("gs") or x.get("money") or 0
        self.mins = x.get("mins") or x.get("est") or 5.0
        self.timer, self.escort, self.grp = x.get("timer"), x.get("escort"), x.get("grp")
        self.pre, self.pre1, self.soft = list(x.get("pre") or []), list(x.get("pre1") or []), []
        g = G._who(x.get("start") or {}, npcs, objects)
        f = G._who(x.get("finish") or {}, npcs, objects)
        self.give = {m: [tuple(p) for p in pts] for m, pts in ((g or {}).get("spawns") or {}).items()} if g else {}
        self.fin = {m: [tuple(p) for p in pts] for m, pts in ((f or {}).get("spawns") or {}).items()} if f else {}
        self.item = g is None   # starts from an item that drops: no accept step
        self.obj, self.objmap = objective_spots(x, npcs, objects, items)
        # (the spots, as one number: objectives_overlap's cache goes by them, not by quest ids, which another
        # Journey's data may have elsewhere)
        self.ospot = hash(tuple((m, tuple(p)) for m, p in sorted(self.obj.items())))
        # (the data's mark when it has one: spread and sparse, wowgold.camps.mark_sparse; else spread alone)
        self.spread = x["spread"] if "spread" in x else is_spread(x, npcs, objects, items)
        # a quest an item starts: the map its item drops on (2026-11-24 in game, the owner: "do we have this item quest
        # in there?": A Simmering Storm, started by the Dull Storm Orb from Dustwind Storm Witches, has nothing to do but
        # the hand-in, so it had no map and was never planned)
        self.dropmap = drop_map(x, npcs, items, objects) if self.item else None
        # (an object holds the item that starts it: the route has a step to get it, "a<quest>", where the journey takes
        # it; Guide.lua's startItemStep. 2026-12-01, the play-through: without one, the item's step went with the
        # hand-in's zone, and the guide flew between that zone and the item's for ever)
        self.objstart = bool(self.item and any(((objects or {}).get(o) or {}).get("spawns")
                                                 for i in (x.get("start") or {}).get("i") or []
                                                 for o in (items.get(i) or {}).get("o") or []))
        self.kills = kills_by_mob(x, items, drops or {})
        # the level its objectives are done at: the quest's, or the level of the mobs you fight for them, the higher
        # (camps.fight_level, Guide.lua's fightLevel: done when that's under HARD_OVER over you, as the game offers them)
        f = CM.fight_level(x, npcs, items) if OBJ_BY_FIGHT else None
        self.olvl = max(self.lvl, math.floor(f[0])) if f else self.lvl
        # its kills' XP as the play-through and routetime count them: objective_kills at the mobs' own level
        # (camps.fight_level), at your level when you do them (RT.mob_xp: apply, below), here at the quest's (2026-12-02:
        # kxp, each kill at the quest's level and the kills each drop rate takes, came to 1.84 M XP over an Orc's route
        # against 1.15 M in the play-through: the planner's level ran ahead of yours, its route stopped short of 60)
        fl = f if OBJ_BY_FIGHT else CM.fight_level(x, npcs, items)
        self.flvl = fl[0] if fl else None
        # (2026-12-06, as the play-through counts them: a quest the data has neither XP nor counts for at its level's usual
        # counts, usual: routetime.usual_counts; what only objects hold gathered, not killed, so no kills' XP for it)
        self.nkills = RT.objective_kills(x, usual, npcs, items or {})
        if KXP_BY_PHYSICS:
            self.kxp = RT.mob_xp(self.lvl, self.flvl, self.nkills) if self.nkills else 0.0
        self.mins0, self.kxp0 = self.mins, self.kxp


def typical_xp(level: int) -> float:
    """A quest's XP when the data has none and nothing of its level to go by: about a fifteenth of the level."""
    from .advisor import XP_TO_NEXT
    return XP_TO_NEXT.get(max(1, min(level, 59)), 1000) / 15


def drop_map(x, npcs, items, objects=None):
    """the map where the item that starts a quest comes from (its first source with spawns: a mob that drops it, else an
    object that holds it), or None. (2026-12-01 in game, the owner at Chen's Empty Keg, found in a keg on the ground in
    the Barrens: "why dont we pick this quest up?": an object's item was read as nowhere, so the quest and the two after
    it were on no route; 32 quests start from an item only an object holds)"""
    for i in (x.get("start") or {}).get("i") or []:
        it = items.get(i) or {}
        for n in it.get("n") or []:
            sp = (npcs.get(n) or {}).get("spawns") or {}
            if sp:
                return next(iter(sp))
        for o in it.get("o") or []:
            sp = ((objects or {}).get(o) or {}).get("spawns") or {}
            if sp:
                return next(iter(sp))
    return None


def kills_by_mob(x, items, drops) -> dict:
    """{mob: kills} a quest's objectives take: its mobs to kill, and for an item that drops, the kills its best drop
    rate takes (guide.kill_xp's count, by mob)."""
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    out = defaultdict(float)
    for n in obj.get("n") or []:
        out[n] += counts.get(n) or 8
    for i in obj.get("i") or []:
        need = RT.takes(i, counts.get(i)) or 6
        rows = [r for r in drops.get(i) or [] if r and r[0] and r[0] > 0]
        if rows:
            rate, mob = max(rows, key=lambda r: r[0])[:2]
            out[mob] += need / max(rate, 0.05)
        elif not (items.get(i) or {}).get("o"):
            mobs = (items.get(i) or {}).get("n") or []
            if mobs:
                out[mobs[0]] += need / G.UNKNOWN_DROP
    return dict(out)


def _objective_points(x, npcs, objects, items) -> dict:
    """{map: [(x, y), ...]}: every spawn of a quest's mobs, objects, or the mobs and objects its items come from"""
    o = x.get("obj") or {}
    things = [npcs.get(n) for n in o.get("n") or []] + [objects.get(b) for b in o.get("o") or []]
    for i in o.get("i") or []:
        it = items.get(i) or {}
        things += [npcs.get(n) for n in it.get("n") or []] + [objects.get(b) for b in it.get("o") or []]
    per = defaultdict(list)
    for t in things:
        for m, pts in ((t or {}).get("spawns") or {}).items():
            per[m] += [tuple(p) for p in pts]
    return per


def is_spread(x, npcs, objects, items) -> bool:
    """A quest whose objectives are spread thin over the map they're mostly on (SPREAD_CELLS above): done as you go.
    Mobs only: objects to collect aren't met as you go (2026-11-26 review: the fallback when camps.mark_sparse can't
    run brought Filthy Paws' Miners' Gear back)."""
    o = x.get("obj") or {}
    if not (o.get("n") or any((items.get(i) or {}).get("n") for i in o.get("i") or [])):
        return False
    per = _objective_points(x, npcs, objects, items)
    if not per:
        return False
    pts = per[max(per, key=lambda m: len(per[m]))]
    if len(pts) < 8:
        return False
    cells = defaultdict(int)
    for p in pts:
        cells[(int(p[0] // 4), int(p[1] // 4))] += 1
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    rms = (sum((p[0] - cx) ** 2 + (p[1] - cy) ** 2 for p in pts) / len(pts)) ** 0.5
    return len(cells) >= SPREAD_CELLS and max(cells.values()) <= SPREAD_TOP * len(pts) and rms >= SPREAD_RMS


def objective_spots(x, npcs, objects, items):
    """({map: (x, y)}, the map they're mostly done on): where a quest's mobs, objects or dropping mobs mostly are on
    each map (the busiest 4% square's middle, not one stray spawn), and the map with the most of them."""
    per = _objective_points(x, npcs, objects, items)
    spots = {}
    for m, pts in per.items():
        cells = defaultdict(list)
        for p in pts:
            cells[(int(p[0] // 4), int(p[1] // 4))].append(p)
        top = max(len(c) for c in cells.values())
        # each busy square (a third of the busiest or more, at least 2): where you'd stop for them, the nearest one
        spots[m] = [(sum(p[0] for p in c) / len(c), sum(p[1] for p in c) / len(c))
                    for c in cells.values() if len(c) >= max(2, top / 3) or len(c) == top]
    objmap = max(per, key=lambda m: len(per[m])) if per else None
    return spots, objmap


_OVERLAP = {}


def objectives_overlap(Qa, Qb, m) -> bool:
    """Quests Qa and Qb (Quest) have objectives on map m within guide.MERGE_DIST of each other: their mobs mixed, done as
    one step (OVERLAP_COST; steps_of merges them)"""
    if Qa is Qb or Qa.id == Qb.id or Qa.spread or Qb.spread:   # (spread: as you go, SPREAD_CELLS)
        return False
    key = (m, Qa.ospot, Qb.ospot) if Qa.ospot < Qb.ospot else (m, Qb.ospot, Qa.ospot)
    v = _OVERLAP.get(key)
    if v is None:
        a, b = Qa.obj.get(m) or (), Qb.obj.get(m) or ()
        near = G.MERGE_DIST ** 2
        v = _OVERLAP[key] = any((x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2 <= near for x in a for y in b)
    return v


def _d(a, b) -> float:
    """The walk between two spots; nothing for a step with no spot (an item that drops)."""
    if a is None or b is None:
        return 0.0
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _near(pts, pos):
    if not pts:
        return None
    if pos is None:
        return pts[0]
    return min(pts, key=lambda p: (p[0] - pos[0]) ** 2 + (p[1] - pos[1]) ** 2)


class State:
    """Where you are along the journey: your map and spot, XP, quests done, quests in your log (q: "acc" taken,
    "obj" objectives done)."""
    __slots__ = ("map", "pos", "xp", "done", "open")

    def __init__(self, xp=0.0, map_=None, pos=None):
        self.map, self.pos, self.xp = map_, pos, xp
        self.done, self.open = set(), {}

    def copy(self):
        s = State(self.xp, self.map, self.pos)
        s.done, s.open = set(self.done), dict(self.open)
        return s

    def level(self):
        return level_of(self.xp)


def quest_xp(Q: Quest, level: int) -> float:
    """A quest's XP handed in at your level: routetime.hand_in_xp's cut (2026-12-08: one definition for the planner
    and the play-through)."""
    return RT.hand_in_xp(Q.xp, level, Q.lvl)


def _level_counts():
    return defaultdict(int)


class _Done:
    """A state's quests done as s0's (not copied: improve's trials start from it hundreds of thousands of times) and
    those done since"""
    __slots__ = ("base", "extra")

    def __init__(self, base, extra):
        self.base, self.extra = base, extra

    def __contains__(self, q):
        return q in self.extra or q in self.base

    def add(self, q):
        self.extra.add(q)


def _same_start(a, b) -> int:
    """how many steps a and b start with alike"""
    n, i = min(len(a), len(b)), 0
    while i < n and (a[i] is b[i] or a[i] == b[i]):
        i += 1
    return i


class _Trials:
    """improve's trials, measured as check measures them, quicker (2026-12-07, the owner: "is there a way to make the
    route builds faster": check was 97% of a build, 5.3 million trials): a trial starts from the state where it parts
    from the order it would replace (kept a step at a time for that order), and stops once its walk reaches the best
    less 0.01, as it can't be taken then (every cost check counts adds). The same order taken, the same walks: the
    route alike to the byte."""

    def __init__(self, J, m, s0: State, pool):
        self.J, self.m, self.s0, self.pool = J, m, s0, pool
        self.seq = None
        self.snaps = [(s0.xp, s0.pos, dict(s0.open), set(), 0.0)]   # (the state before each step of seq)

    def _state(self, n):
        xp, pos, open_, extra, walk = self.snaps[n]
        s = State.__new__(State)
        s.map, s.pos, s.xp = self.s0.map, pos, xp
        s.done, s.open = _Done(self.s0.done, set(extra)), dict(open_)
        return s, walk

    def __call__(self, cur, cand, best):
        """check(m, s0, cand, pool) where it's under best - 0.01, else None; cur: the order it would replace"""
        if cur is not self.seq:
            if self.seq is not None:
                del self.snaps[_same_start(self.seq, cur) + 1:]
            self.seq = cur
        n = _same_start(cur, cand)
        have = len(self.snaps) - 1
        if have < n:
            s, walk = self._state(have)
            self.J._walk(self.m, s, walk, cur, have, n, self.pool, snaps=self.snaps)
        s, walk = self._state(n)
        bound = best - 0.01
        if walk >= bound:
            return None
        walk = self.J._walk(self.m, s, walk, cand, n, len(cand), self.pool, bound=bound)
        return None if walk is None else self.J._walk_end(self.m, self.s0, s, walk, cand)


class Journey:
    """The planner for one faction: the pool's quests, indexed by map."""

    def __init__(self, pool: dict, npcs, objects, items, zones: dict, f: str, drops: dict | None = None):
        self.f, self.zones = f, zones
        self.npcs, self.items, self.drops = npcs or {}, items or {}, drops or {}
        self.objects = objects or {}
        self.unsure, self.carrier = set(), {}   # (unsure_quests: what the levelling paths don't count on)
        # (prerequisites met outside the pool being planned: class quests, the class legs'; have, what the starting
        # legs hand in. stranded)
        self.classq, self.have = set(), set()
        self.scale = 1.0   # XP counted for each quest (the completionist's pace: run(pace=True))
        self.exit = None   # where you leave the map for the next one (refine_exits; check counts the walk to it)
        self._areas = {}   # map -> its areas (_area_of)
        self.grey = False  # grey quests are done too (the completionist's: run(grey=True))
        self.known = set()   # the zones whose flight paths you know by now (run: the ones visited; trip)
        self._trips = {}
        self.camps = {}      # map -> camps (wowgold.camps.parse; build sets them): the walk round those over you
        self._danger, self._detours = {}, {}
        usual = RT.db_usual_counts(pool)
        self.Q = {q: Quest(q, x, npcs, objects, items, drops, usual) for q, x in pool.items()}
        # the quest before it in its chain ("next" in the data, mostly a breadcrumb to it): handed in first while it's in
        # your log, not needed otherwise (2026-11-23: Sergra Darkthorn, a Tauren's breadcrumb from Thunder Bluff, held
        # Plainstrider Menace and The Zhevra back for an Orc at the Crossroads)
        for q, x in pool.items():
            n = x.get("next")
            if n in self.Q and n != q:
                self.Q[n].soft.append(q)
        self.givers = defaultdict(list)
        self.dropped = defaultdict(list)   # quests that start from an item: on the map where they're done
        for q, Q in self.Q.items():
            for m in Q.give:
                self.givers[m].append(q)
            if Q.item and (Q.objmap or Q.dropmap) is not None:
                self.dropped[Q.objmap if Q.objmap is not None else Q.dropmap].append(q)
        # quests for each level on each map (whether another map is worth carrying a quest to)
        self.reset()

    def __getstate__(self):
        """pickled for the build's workers (_ways): the camp detours' cache left behind (it fills again as asked)"""
        d = dict(self.__dict__)
        d["_detours"] = {}
        return d

    def share(self, pool):
        """Kill quests on the same mobs, of about the same level, among pool: their kills overlap (killing the most any
        of them needs does them all), so each quest's minutes and kill XP count only its share of those kills (2026-11-23,
        the owner: "yes fix the shared mobs": Plainstrider Menace and The Zhevra by the Crossroads were timed as if each
        were done alone, and gold and fast left out quests a guide does on the way)."""
        by_mob = defaultdict(list)
        for q in sorted(pool):   # (in quest order: a set's own order is no rule, and the shares' sums go by it)
            Q = self.Q.get(q)
            if Q is None:
                continue
            Q.mins, Q.kxp = Q.mins0, Q.kxp0
            for mob, k in Q.kills.items():
                by_mob[mob].append((Q, k))
        saved = defaultdict(float)
        for mob, rows in by_mob.items():
            if len(rows) < 2:
                continue
            for Q, k in rows:
                mates = [kk for R, kk in rows if abs(R.lvl - Q.lvl) <= SHARE_LEVELS]
                if len(mates) < 2:
                    continue
                saved[Q.id] += k * (1 - max(mates) / sum(mates))
        for q, cut in saved.items():
            Q = self.Q[q]
            total = sum(Q.kills.values())
            Q.mins = max(Q.mins0 - G.KILL_MIN * cut, 0.5)
            Q.kxp = Q.kxp0 * (1 - cut / total) if total else Q.kxp0

    def reset(self, pool=None):
        """The quests still to do on each map, per level (counted down as the journey hands them in)."""
        self.left = defaultdict(_level_counts)
        for q, Q in self.Q.items():
            if pool is not None and q not in pool:
                continue
            for m in self._maps(Q):
                self.left[m][Q.lvl] += 1

    @staticmethod
    def _maps(Q):
        return set(Q.give) | ({Q.objmap} if Q.objmap else set()) | ({Q.dropmap} if Q.dropmap else set())

    def name(self, m):
        return self.zones.get(m)

    def trip(self, a, b, level: int = 1) -> float:
        """seconds from map a to map b (TRIPS: as you'd make it, with the flight paths you know, under TRIPS_TO; else
        travel_sec)"""
        na, nb = self.name(a), self.name(b)
        if not TRIPS or level >= TRIPS_TO:
            return travel_sec(na, nb)
        key = (na, nb)
        t = self._trips.get(key)
        if t is None:
            t = self._trips[key] = trip_sec(na, nb, self.f, self.known)
        return t

    def learn(self, m):
        """a visit to map m: its flight path known from now on"""
        n = self.name(m)
        if n in FLIGHTS.get(self.f, ()) and n not in self.known:
            self.known.add(n)
            self._trips = {}

    def continent(self, m):
        n = self.name(m)
        g = GEO.get(n)
        return g[0] if g else n

    def place(self, m) -> bool:
        """A map the journey visits: a zone or a capital (not a continent's own map, where a few NPCs are filed)."""
        n = self.name(m)
        return n in GEO or n in ISLANDS

    # ---------------------------------------------------------------------------------------------- the rules
    def ready(self, Q: Quest, s: State, pool) -> bool:
        if Q.id in s.done or Q.id in s.open or Q.id not in pool:
            return False
        if any(p in pool and p not in s.done for p in Q.pre):
            return False
        if Q.pre1 and not any(p in s.done for p in Q.pre1) and any(p in pool for p in Q.pre1):
            return False
        if any(p in s.open for p in Q.soft):   # (a breadcrumb you have: handed in first; one you don't isn't needed)
            return False
        lv = s.level()
        return Q.req <= lv and Q.lvl <= lv + LEVEL_AHEAD and (self.grey or Q.lvl > G.grey_level(lv))

    def stranded(self, qs, done=()) -> set:
        """the quests of qs the game would never offer someone who does qs: a prerequisite (all of pre, one of pre1:
        QuestDB.lua's QuestEligible) that's neither among them, nor done (done, have), nor a class quest, or is itself
        stranded (2026-12-22: ready() takes what's outside the pool for done, so a route had the follow-ups of quests
        no route does: Proving Allegiance without Return the Book, a solo route's after a group quest)"""
        out, grew = set(), True

        def met(p):
            return p in done or p in self.have or p in self.classq or (p in qs and p not in out)
        while grew:
            grew = False
            for q in qs:
                Q = self.Q.get(q)
                if q in out or Q is None:
                    continue
                if not all(met(p) for p in Q.pre) or (Q.pre1 and not any(met(p) for p in Q.pre1)):
                    out.add(q)
                    grew = True
        return out

    def discard(self, q, s: State, pool: set):
        """q left out of the journey (too far, or over you): out of pool and your log, and with it the quests that can't
        be had without it (ready() would take them for unlocked)"""
        pool.discard(q)
        s.open.pop(q, None)
        for r in sorted(pool):
            R = self.Q.get(r)
            if R is None or r not in pool or r in s.done:
                continue
            if q in R.pre or (q in R.pre1 and not any(p in pool or p in s.done or p in self.have or p in self.classq
                                                      for p in R.pre1)):
                self.discard(r, s, pool)

    def worth_carrying(self, Q: Quest, m) -> bool:
        """Taken on map m though it's done elsewhere: its other map has enough for that level to be on the journey
        (or it's a capital). Always, in the completionist's sweep (sweep)."""
        if getattr(self, "sweeping", False):
            return True
        others = ({Q.objmap} if Q.objmap else set(Q.fin)) - {m}
        if not others or (Q.objmap == m and m in Q.fin):
            return True
        if Q.timer or Q.escort:
            return False
        for o in others:
            if self.name(o) in CAPITAL[self.f]:
                continue
            d = self.left[o]   # (what's still to do there: a zone already done isn't visited again for one quest)
            if sum(d.get(lv, 0) for lv in range(Q.lvl - 3, Q.lvl + 4)) < CROSS_NEAR:
                return False
        return True

    def actions(self, m, s: State, pool) -> list:
        """What can be done on map m now: [(kind, q, spot)]."""
        lv = s.level()
        out = []
        busy = next((q for q in s.open if (self.Q[q].timer or self.Q[q].escort) and s.open[q] == "acc"
                     and self.Q[q].objmap == m), None)
        if busy is not None:   # a timed quest or an escort under way: that first
            Q = self.Q[busy]
            out = [("c", busy, _near(Q.obj[m], s.pos))]
            # ...but what the same giver offers is taken before you set off (2026-11-24: Tooga's escort in Tanaris, then
            # a walk back across the zone for Oasis from the same goblin)
            if s.pos is not None and len(s.open) < LOG_CAP:
                for q in self.givers.get(m, ()):
                    G2 = self.Q[q]
                    if (not G2.item and not (G2.timer or G2.escort) and self.ready(G2, s, pool)
                            and self.worth_carrying(G2, m) and _d(_near(G2.give[m], s.pos), s.pos) <= SAME_SPOT):
                        out.append(("a", q, _near(G2.give[m], s.pos)))
            return out
        if len(s.open) < LOG_CAP:
            for q in self.givers.get(m, ()):
                Q = self.Q[q]
                if not Q.item and self.ready(Q, s, pool) and self.worth_carrying(Q, m):
                    out.append(("a", q, _near(Q.give[m], s.pos)))
            for q in self.dropped.get(m, ()):   # (it drops where its objectives are: in your log as you get there)
                # (one whose item drops from another quest's kills once they're done: J.carrier)
                c = self.carrier.get(q)
                if self.ready(self.Q[q], s, pool) and (c is None or c in s.done or s.open.get(c) == "obj"):
                    out.append(("a", q, None))
        spread = []   # (done as you go: their objectives step once nothing else is left here, SPREAD_CELLS)
        for q, st in s.open.items():
            Q = self.Q[q]
            if st == "acc" and Q.objmap == m and Q.olvl < lv + HARD_OVER:
                (spread if Q.spread else out).append(("c", q, _near(Q.obj[m], s.pos)))
            elif (st == "obj" or (st == "acc" and Q.objmap is None)) and m in Q.fin:
                out.append(("t", q, _near(Q.fin[m], s.pos)))
        return out or spread

    def apply(self, act, s: State, count: bool = False):
        k, q, p = act
        Q = self.Q[q]
        if k == "a":
            s.open[q] = "acc"
        elif k == "c":
            s.open[q] = "obj"
            # (at your level now: kills under you are worth less, RT.mob_xp; its share of shared mobs, share())
            kx = Q.kxp
            if KXP_BY_PHYSICS and Q.kxp0:
                kx = RT.mob_xp(s.level(), Q.flvl, Q.nkills) * (Q.kxp / Q.kxp0)
            s.xp += kx * self.scale
        else:
            s.xp += quest_xp(Q, s.level()) * self.scale
            s.open.pop(q, None)
            s.done.add(q)
            if count:
                for mm in self._maps(Q):
                    self.left[mm][Q.lvl] -= 1
        if p is not None:
            s.pos = p

    # ---------------------------------------------------------------------------------------------- a visit
    def plan_visit(self, m, s: State, pool) -> list:
        """The visit's steps on map m from state s (s is moved along): built nearest first with a look ahead, then
        improved."""
        s0 = s.copy()
        seq = []
        while True:
            acts = self.actions(m, s, pool)
            if not acts:
                break
            act = self._next(acts, s)
            self.apply(act, s)
            seq.append(act)
            if len(seq) > 2000:   # (a guard: a visit never has this many)
                break
        if len(seq) > 2:
            seq = self.improve(m, s0, seq, pool)
            s2 = s0.copy()
            for a in seq:
                self.apply(a, s2)
            for k in State.__slots__:
                setattr(s, k, getattr(s2, k))
        for k, q, _ in seq:   # (handed in: no longer left to do there)
            if k == "t":
                for mm in self._maps(self.Q[q]):
                    self.left[mm][self.Q[q].lvl] -= 1
        return seq

    def _area_of(self, m, p):
        """the area of map m a spot is in (AREA_PLAN): places within AREA_RADIUS of each other, one to the next, from every
        quest's givers, objectives and hand-ins there; its index, or None"""
        if p is None:
            return None
        radius = AREA_PLAN if AREA_PLAN and AREA_PLAN > 1 else AREA_RADIUS
        key = (m, radius, AREA_CENTRED)
        cl = self._areas.get(key)
        if cl is None:
            pts = set()
            for Q in self.Q.values():
                for d in (Q.give, Q.fin, Q.obj):
                    for x in (d.get(m) or ()):
                        pts.add((round(x[0], 1), round(x[1], 1)))
            groups = []
            if AREA_CENTRED:   # the busiest place and all within the radius of it, then the busiest left, and so on
                left = sorted(pts)
                while left:
                    c = max(left, key=lambda x: sum(1 for o in left if _d(x, o) <= radius))
                    groups.append([o for o in left if _d(c, o) <= radius])
                    left = [o for o in left if _d(c, o) > radius]
            else:              # chained: places within the radius, one to the next
                for x in sorted(pts):
                    joined = [g for g in groups if any(_d(x, o) <= radius for o in g)]
                    g = [x]
                    for h in joined:
                        g += h
                        groups.remove(h)
                    groups.append(g)
            cl = self._areas[key] = groups
        best, bd = None, None
        for i, g in enumerate(cl):
            d = min(_d(p, o) for o in g)
            if bd is None or d < bd:
                best, bd = i, d
        return best

    def _next(self, acts, s: State):
        pos = s.pos
        # an item quest's taking: no walk, so at once (2026-11-25: it was left for the end of the visit, Elwynn's
        # Nibbled-On Book from the kobolds taken last, and Book Inventory, which needs it, and its chain never came)
        free = next((a for a in acts if a[0] == "a" and a[2] is None), None)
        if free is not None:
            return free
        if AREA_PLAN and pos is not None and s.map is not None:
            # area by area (2026-11-24, the owner: "yes do the area-based planner"; the play-through against the reference:
            # Durotar was walked as the nearest step each time, the north at 8 to 11 and then back south for Yarrog and
            # the Echo Isles, 13% more walking than an area at a time): what's doable in the area you're in first, then
            # the area that pays most for the walk there
            here_area = self._area_of(s.map, pos)
            in_area = [a for a in acts if a[2] is not None and self._area_of(s.map, a[2]) == here_area]
            if in_area:
                acts = in_area
            else:
                worth, near = defaultdict(float), {}
                lv = s.level()
                for a in acts:
                    if a[2] is None:
                        continue
                    k, q, p = a
                    Q = self.Q[q]
                    ar = self._area_of(s.map, p)
                    worth[ar] += (quest_xp(Q, lv) if k == "t" else Q.kxp + 0.5 * quest_xp(Q, lv) if k == "c"
                                  else 0.1 * quest_xp(Q, lv))
                    d = _d(pos, p) * WR.factor(s.map, pos, p)
                    if ar not in near or d < near[ar]:
                        near[ar] = d
                if worth:
                    pick = max(worth, key=lambda ar: worth[ar] / (near[ar] + AREA_OVERHEAD))
                    acts = [a for a in acts if a[2] is not None and self._area_of(s.map, a[2]) == pick] or acts
        # at the same spot: hand in, then accept, then objectives
        here = [a for a in acts if a[2] is not None and pos is not None and G._dist(a[2], pos) <= SAME_SPOT]
        for kind in ("t", "a", "c"):
            for a in here:
                if a[0] == kind:
                    return a
        if pos is None:
            return min(acts, key=lambda a: ({"a": 0, "t": 1, "c": 2}[a[0]], a[1]))
        cands = [(G._dist(a[2], pos) * (MINE_SHARE if a[0] != "a" else 1.0), a[0], a[1], a[2]) for a in acts
                 if a[2] is not None]
        if not cands:
            return acts[0]
        first = G._tour_first(cands, pos, None)
        return next(a for a in acts if a[0] == first[1] and a[1] == first[2])

    def check(self, m, s0: State, seq, pool):
        """The walk of seq from s0 (map percent), or None if it breaks a rule."""
        s = s0.copy()
        walk = self._walk(m, s, 0.0, seq, 0, len(seq), pool)
        return None if walk is None else self._walk_end(m, s0, s, walk, seq)

    def _walk(self, m, s: State, walk: float, seq, i: int, j: int, pool, bound=None, snaps=None):
        """check's walk over seq[i:j] from s (moved along) and the walk so far: the walk then, or None if a step breaks
        a rule or (bound) the walk reaches bound, past which it can't be taken (every cost adds). snaps: the state
        after each step kept (_Trials)"""
        for k, q, p in seq[i:j]:
            Q = self.Q[q]
            lv = s.level()
            if k == "a":
                if q in s.open or q in s.done or len(s.open) >= LOG_CAP:
                    return None
                if any(x in pool and x not in s.done for x in Q.pre) or any(x in s.open for x in Q.soft):
                    return None
                if Q.pre1 and not any(x in s.done for x in Q.pre1) and any(x in pool for x in Q.pre1):
                    return None
                if Q.req > lv or Q.lvl > lv + LEVEL_AHEAD:
                    return None
            elif k == "c":
                if s.open.get(q) != "acc" or Q.olvl >= lv + HARD_OVER:
                    return None
            else:
                if q not in s.open or (s.open[q] == "acc" and Q.objmap is not None):
                    return None
            p = self.spot(k, Q, m, s.pos, p)
            # (on foot over the terrain, round mountains: walkratio; and round camps well over you: DETOUR)
            walk += _d(s.pos, p) * WR.factor(m, s.pos, p) + self.detour(m, s.pos, p, lv)
            if k == "t" and lv - Q.lvl > GREY_FROM:   # (handed in well under your level: XP lost)
                walk += GREY_COST * (lv - Q.lvl - GREY_FROM)
            walk += HOLD_COST * sum(1 for st in s.open.values() if st == "obj")   # (done and still in your log)
            # taken, its objectives here and doable, and not being done: carried on (2026-11-24, the play-through against
            # the reference: Burning Blade Medallion taken in the Valley at 6 and Yarrog killed at 11; the Echo Isles'
            # quests taken at 7 and done at 12)
            if CARRY_COST:
                walk += CARRY_COST * sum(1 for x, st in s.open.items() if st == "acc" and x != q
                                         and self.Q[x].objmap == m and self.Q[x].olvl < lv + HARD_OVER)
            self.apply((k, q, p), s)
            if snaps is not None:
                snaps.append((s.xp, s.pos, dict(s.open), set(s.done.extra), walk))
            elif bound is not None and walk >= bound:
                return None
        return walk

    def _walk_end(self, m, s0: State, s: State, walk: float, seq) -> float:
        """check's walk with what comes after the steps: the way out of the map, objectives done in two goes"""
        if self.exit is not None and s.pos is not None:   # (and out of the map towards the next one: refine_exits)
            walk += _d(s.pos, self.exit) * WR.factor(m, s.pos, self.exit)
        if OVERLAP_COST:   # (objectives sharing a place done in two goes: OVERLAP_COST)
            walk += OVERLAP_COST * len(self.split_pairs(m, self.placed(m, s0, seq)))
        return walk

    def detour(self, m, a, b, level: int) -> float:
        """The extra walk (map percent) going round camps of mobs well over you between a and b on map m, as the arrow
        does (wowgold.camps.path_yards); 0 without camps or for a step with no spot."""
        if not DETOUR or a is None or b is None or m not in self.camps:
            return 0.0
        key = (m, round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1), level)
        v = self._detours.get(key)
        if v is None:
            w, h = G.zone_yards(m)
            lst = self._danger.get((m, level))
            if lst is None:
                lst = self._danger[(m, level)] = CM.dangers(self.camps[m], level, self.f, w, h) if w and h else []
            if not lst:
                v = 0.0
            else:
                # (from the key's spots, not a and b: the cached walk is the same whichever pair asked first, so a way
                # built on the cache another left plans as one built afresh; 2026-12-07)
                a, b = key[1:3], key[3:5]
                pa, pb = (a[0] * w / 100, a[1] * h / 100), (b[0] * w / 100, b[1] * h / 100)
                straight = ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) ** 0.5
                v = max(0.0, CM.path_yards(lst, pa, pb) - straight) / max(G.yd_per_pct(m), 1e-6)
            if len(self._detours) > 500_000:
                self._detours.clear()
            self._detours[key] = v
        return v

    def overlaps(self, m, q, r) -> bool:
        """Quests q and r have objectives on map m within guide.MERGE_DIST of each other (their mobs mixed: done as one)."""
        return q != r and objectives_overlap(self.Q[q], self.Q[r], m)

    def split_pairs(self, m, seq) -> list:
        """[(i, j)]: objective steps i < j of two quests whose objectives share a place, not in one step (steps_of's
        merge: next to each other, within MERGE_DIST, up to MERGE_MAX)"""
        cs = [(i, q, p) for i, (k, q, p) in enumerate(seq) if k == "c"]
        if len(cs) < 2:
            return []
        run, r = {}, 0   # step -> its merged step (as steps_of makes them)
        start = None
        for n, (i, q, p) in enumerate(cs):
            if (start is not None and i == cs[n - 1][0] + 1 and n - start[0] < G.MERGE_MAX
                    and ((p and start[1] and G._dist(p, start[1]) <= G.MERGE_DIST) or self.overlaps(m, start[2], q))):
                run[i] = r
            else:
                r += 1
                start = (n, p, q)
                run[i] = r
        out = []
        for a in range(len(cs)):
            for b in range(a + 1, len(cs)):
                i, q, _ = cs[a]
                j, qq, _ = cs[b]
                if run[i] != run[j] and self.overlaps(m, q, qq):
                    out.append((i, j))
        return out

    def spot(self, k, Q, m, pos, p):
        """Where a step is done coming from pos: the nearest of its giver's, objectives' or hand-in's spots."""
        if p is None or pos is None:
            return p
        pts = Q.give.get(m) if k == "a" else (Q.obj.get(m) if k == "c" else Q.fin.get(m))
        return _near(pts, pos) if pts else p

    def placed(self, m, s0: State, seq):
        """seq with each step's spot the nearest to where the one before leaves you."""
        pos, out = s0.pos, []
        for k, q, p in seq:
            p = self.spot(k, self.Q[q], m, pos, p)
            out.append((k, q, p))
            pos = p or pos
        return out

    def _area_blocks(self, seq) -> list:
        """[set of quests] whose objectives in seq lie in one area (within AREA_RADIUS map percent of each other, linked
        one to the next), two quests or more: improve's area moves"""
        pts = [(q, p) for k, q, p in seq if k == "c" and p is not None]
        groups = []
        for q, p in pts:
            joined = [g for g in groups if any(_d(p, o) <= AREA_RADIUS for _, o in g)]
            g = [(q, p)]
            for h in joined:
                g += h
                groups.remove(h)
            groups.append(g)
        return [qs for qs in ({q for q, _ in g} for g in groups) if len(qs) >= 2]

    def improve(self, m, s0: State, seq, pool) -> list:
        """Move steps and runs of up to 3 steps to where the walk is shorter, while the rules hold."""
        best = self.check(m, s0, seq, pool)
        if best is None:
            return seq
        trial = _Trials(self, m, s0, pool)
        timed = {q for _, q, _ in seq if self.Q[q].timer or self.Q[q].escort}
        for _ in range(8):
            better = False
            for size in (1, 2, 3):
                i = 0
                while i + size <= len(seq):
                    block = seq[i:i + size]
                    if any(q in timed for _, q, _ in block):
                        i += 1
                        continue
                    prev = seq[i - 1][2] if i > 0 else s0.pos
                    nxt = seq[i + size][2] if i + size < len(seq) else None
                    saved = _d(prev, block[0][2]) + _d(block[-1][2], nxt) - _d(prev, nxt)
                    if saved <= 0.01:
                        i += 1
                        continue
                    rest = seq[:i] + seq[i + size:]
                    moved = False
                    for j in range(max(0, i - WINDOW), min(len(rest), i + WINDOW) + 1):
                        if j == i:
                            continue
                        a = rest[j - 1][2] if j > 0 else s0.pos
                        d = rest[j][2] if j < len(rest) else None
                        added = _d(a, block[0][2]) + _d(block[-1][2], d) - _d(a, d)
                        if added < saved - 0.01:
                            cand = rest[:j] + block + rest[j:]
                            w = trial(seq, cand, best)
                            if w is not None and w < best - 0.01:
                                seq, best, better, moved = self.placed(m, s0, cand), w, True, True
                                break
                    if not moved:
                        i += 1
            # a whole quest moved: its steps taken out and each put back where it adds least, in order (2026-11-23:
            # Vile Familiars and Thazz'ril's Pick, taken in the valley, were done on the way past at the end of
            # Durotar and handed in after; moving the objectives or the hand-in alone only made the walk longer)
            for q in list(dict.fromkeys(a[1] for a in seq)):
                if q in timed:
                    continue
                mine = [a for a in seq if a[1] == q]
                if len(mine) < 2:
                    continue
                rest = [a for a in seq if a[1] != q]
                tries = [rest]
                for a in mine:   # each step at the cheapest place after the one before it, the best 3 for the first
                    nxt_tries = []
                    for r in tries:
                        lo = max((i + 1 for i, b in enumerate(r) if b[1] == q), default=0)
                        costs = []
                        for j in range(lo, len(r) + 1):
                            pa = r[j - 1][2] if j > 0 else s0.pos
                            pd = r[j][2] if j < len(r) else None
                            costs.append((_d(pa, a[2]) + _d(a[2], pd) - _d(pa, pd), j))
                        costs.sort()
                        for _, j in costs[:3 if a is mine[0] else 1]:
                            nxt_tries.append(r[:j] + [a] + r[j:])
                    tries = nxt_tries
                for cand in tries:
                    w = trial(seq, cand, best)
                    if w is not None and w < best - 0.01:
                        seq, best, better = self.placed(m, s0, cand), w, True
                        break
            # the quests done in one area, moved together: their objectives and hand-ins as one stretch, tried at each
            # place (2026-11-24, the play-through against the reference: the Echo Isles' five quests were taken at
            # Sen'jin at 7 and done at 12; moving any one of them alone is a trip for one quest, always longer, so no
            # single move found it; the reference does the islands in one go at 9)
            # a stretch walked the other way round (2-opt: a path that crosses itself, out to one place, back past where
            # it started and out again, untangled), while the rules hold (2026-12-02, the owner's three visits to Vrang
            # Wildgore in one stay in the Barrens; the moves above shift steps but never turn a stretch round)
            if TWO_OPT:
                n = len(seq)
                for i in range(n - 2):
                    if seq[i][1] in timed:
                        continue
                    pa = seq[i - 1][2] if i > 0 else s0.pos
                    for j in range(i + 2, min(n, i + TWO_OPT_SPAN)):
                        if seq[j][1] in timed:
                            break
                        pd = seq[j + 1][2] if j + 1 < n else None
                        gain = (_d(pa, seq[i][2]) + _d(seq[j][2], pd)) - (_d(pa, seq[j][2]) + _d(seq[i][2], pd))
                        if gain <= 0.01:
                            continue
                        cand = seq[:i] + seq[i:j + 1][::-1] + seq[j + 1:]
                        w = trial(seq, cand, best)
                        if w is not None and w < best - 0.01:
                            seq, best, better = self.placed(m, s0, cand), w, True
                            n = len(seq)
                            pa = seq[i - 1][2] if i > 0 else s0.pos
            if AREA_MOVES:
                cands = self._area_blocks(seq)
                for qs in cands:
                    block = [a for a in seq if a[1] in qs and a[0] != "a"]
                    rest = [a for a in seq if not (a[1] in qs and a[0] != "a")]
                    if len(block) < 3:
                        continue
                    first = block[0][2]
                    tried = 0
                    for j in range(len(rest) + 1):
                        pa = rest[j - 1][2] if j > 0 else s0.pos
                        if pa is None or first is None or _d(pa, first) > AREA_JOIN:
                            continue   # (from somewhere near it: a stretch of its own, not a trip across the map)
                        cand = rest[:j] + block + rest[j:]
                        if cand == seq:
                            continue
                        w = trial(seq, cand, best)
                        tried += 1
                        if w is not None and w < best - 0.01:
                            seq, best, better = self.placed(m, s0, cand), w, True
                            break
            # objectives sharing a place done as one (OVERLAP_COST): the later quest's objectives brought next to the
            # earlier's, its accept before them where it comes after; or the earlier's taken to the later's
            if OVERLAP_COST:
                for i, j in self.split_pairs(m, seq):
                    q, r = seq[i][1], seq[j][1]
                    if q in timed or r in timed:
                        continue
                    acc = next((n for n, a in enumerate(seq) if a[0] == "a" and a[1] == r), None)
                    cands = []
                    rest = [a for n, a in enumerate(seq) if n != j and n != acc]
                    at = rest.index(seq[i])
                    if acc is not None and acc > i:   # (taken after: taken before it, at the cheapest place before)
                        for x in range(at + 1):
                            cands.append(rest[:x] + [seq[acc]] + rest[x:at] + [seq[i], seq[j]] + rest[at + 1:])
                    else:
                        r2 = [a for n, a in enumerate(seq) if n != j]
                        at2 = r2.index(seq[i])
                        cands.append(r2[:at2 + 1] + [seq[j]] + r2[at2 + 1:])
                    r3 = [a for n, a in enumerate(seq) if n != i]   # (the earlier's to the later's)
                    at3 = r3.index(seq[j])
                    cands.append(r3[:at3] + [seq[i]] + r3[at3:])
                    # ...with what has to come after it: its hand-in, and quests it opens or must be handed in first
                    # for (2026-11-25, the Crossroads: Plainstrider Menace's beaks, then its hand-in and The Zhevra)
                    after = [a for n, a in enumerate(seq) if i < n < j and (a[1] == q or q in self.Q[a[1]].pre
                                                                          or q in self.Q[a[1]].pre1 or q in self.Q[a[1]].soft)]
                    if after:
                        gone = set(id(a) for a in after) | {id(seq[i])}
                        r4 = [a for a in seq if id(a) not in gone]
                        at4 = r4.index(seq[j])
                        end = at4 + 1   # (after the later's whole step: the objectives done with it)
                        while end < len(r4) and r4[end][0] == "c" and self.overlaps(m, r4[end][1], r):
                            end += 1
                        cands.append(r4[:at4] + [seq[i]] + r4[at4:end] + after + r4[end:])
                    for cand in cands:
                        w = trial(seq, cand, best)
                        if w is not None and w < best - 0.01:
                            seq, best, better = self.placed(m, s0, cand), w, True
                            break
                    if better:
                        break
            # a stretch walked backwards (a star around a camp untangled into a loop)
            n = len(seq)
            for i in range(n - 1):
                prev = seq[i - 1][2] if i > 0 else s0.pos
                for j in range(i + 1, min(n, i + 2 * WINDOW)):
                    nxt = seq[j + 1][2] if j + 1 < n else None
                    delta = _d(prev, seq[j][2]) + _d(seq[i][2], nxt) - _d(prev, seq[i][2]) - _d(seq[j][2], nxt)
                    if delta < -0.01:
                        cand = seq[:i] + seq[i:j + 1][::-1] + seq[j + 1:]
                        w = trial(seq, cand, best)
                        if w is not None and w < best - 0.01:
                            seq, best, better = self.placed(m, s0, cand), w, True
                            prev = seq[i - 1][2] if i > 0 else s0.pos
            if not better:
                break
        return seq

    # ---------------------------------------------------------------------------------------------- the journey
    def value(self, m, s: State, pool):
        """(XP to be had on map m now, seconds it takes there, counting the trip)."""
        acts = self.actions(m, s, pool)
        if not acts:
            return 0.0, 0.0, 0, False
        lv = s.level()
        xp, sec = 0.0, self.trip(s.map, m, lv) if s.map != m else 0.0
        work = any(k != "t" for k, _, _ in acts)
        visit = VISIT_SEC_EARLY if TRIPS and lv < TRIPS_TO else VISIT_SEC
        for k, q, _ in acts:
            Q = self.Q[q]
            whole = Q.objmap in (m, None) and m in Q.fin
            if k == "a":
                xp += quest_xp(Q, lv) * (1.0 if whole else 0.4) + Q.kxp * (Q.objmap == m)
                sec += Q.mins * 60 * (1.0 if Q.objmap in (m, None) else 0.2)
            elif k == "c":
                xp += Q.kxp + quest_xp(Q, lv) * (1.0 if m in Q.fin else 0.5)
                sec += Q.mins * 60
            else:
                xp += quest_xp(Q, lv) * HANDIN_WEIGHT
                sec += 30
        # a zone with a lot just over your level: going now means coming back for it (2026-11-23, the owner: "fix ...
        # desolace": eight short visits on the gold path, each doing what was open and leaving the rest a level or two
        # off), so now costs that second trip too
        d = self.left[m]
        ahead = sum(d.get(x, 0) for x in range(lv + LEVEL_AHEAD + 1, lv + LEVEL_AHEAD + 1 + AHEAD_LEVELS))
        if m != s.map and ahead >= AHEAD_MIN:
            sec += self.trip(s.map, m, lv) + visit
        if ZONE_WAIT and m != s.map:
            now = sum(max(0, d.get(x, 0)) for x in range(lv - 6, lv + LEVEL_AHEAD + 1))   # (green and up: grey ones wait for no one)
            soon = sum(max(0, d.get(x, 0)) for x in range(lv + LEVEL_AHEAD + 1, lv + LEVEL_AHEAD + 1 + ZONE_WAIT_LEVELS))
            if now + soon and soon / (now + soon) > ZONE_WAIT:
                sec *= 1.0 + ZONE_WAIT_COST
        return xp, sec + visit, len(acts), work

    def run(self, s: State, pool: set, maps: set | None = None, order: list | None = None, stop_level: int = 60,
            pace: bool = False, grey: bool = False):
        """[(map, steps)] from state s: the next visit each time the map giving the most XP per second (maps: only
        these; order: these maps in this order, the gold and fast paths keeping the completionist's journey).
        pace: the completionist's, every quest counted at a share of its XP so that you reach stop_level as they run
        out (doing them all earns about twice what 60 takes: counted in full, zones went grey before the route got
        there, 2026-11-23), so your level along the way follows the quests' own. (Tried 2026-11-23: your level fell so
        far behind that every zone had a few quests at a time, and the route hopped between them all; not used.)
        grey: the completionist's, quests gone grey are still done while you're there (their XP draws no trip)."""
        visits = []
        idle = 0
        been = set()   # maps visited already: going back is for RETURN_VISIT steps or more
        self.known, self._trips = set(), {}   # (flight paths: the ones of the maps visited on this journey)
        if s.map is not None:
            self.learn(s.map)
        pool = set(pool)
        self.reset(pool)
        self.share(pool)
        self.scale, self.grey = 1.0, grey
        if pace:
            total = sum(self.Q[q].xp + self.Q[q].kxp for q in sorted(pool))
            need = xp_at(stop_level) - s.xp
            self.scale = min(1.0, need / total * PACE_MARGIN) if total > 0 else 1.0
        if order is not None:
            for m in order:
                seq = self.plan_visit(m, s, pool)
                if seq:
                    visits.append((m, seq))
                    s.map = m
            return visits
        while stop_level is None or s.xp < xp_at(stop_level + 1) * STOP_MARGIN:
            cands = maps if maps is not None else (set(self.givers) | {self.Q[q].objmap for q in s.open}
                                                   | {m for q in s.open for m in self.Q[q].fin})
            best, bv, big = None, 0.0, False
            smalls = []
            for m in sorted(m for m in cands if m is not None):   # (in map order: a tie goes by it, not by a set's)
                if not self.place(m):
                    continue
                xp, sec, n, work = self.value(m, s, pool)
                if xp <= 0:
                    continue
                v = xp / max(sec, 60.0)
                small = m != s.map and (n < (RETURN_VISIT if m in been else SMALL_VISIT)
                                         or (not work and n < HANDIN_BATCH and len(s.open) < LOG_CAP - 4))
                if small:
                    v *= SMALL_SHARE   # (a trip for one or two steps, or a few hand-ins: only when nothing else will do)
                if self.continent(m) == self.continent(s.map):
                    v *= CONTINENT_STICK   # (the other side of the sea only when it's clearly better)
                    smalls.append(m)
                else:
                    big = True
                if v > bv:
                    best, bv = m, v
            if best is not None and not big and stop_level is not None and idle <= 60:
                # only trips for a step or two are left: when a proper visit opens within GRIND_LEVELS, you'd level
                # there by grinding (the game's grind step) rather than go round the world for them (2026-11-23: the
                # Alliance's quests run thin at 46 to 51, and the gold path made some 25 trips of a step or two at 47)
                t = s.copy()
                t.xp = max(t.xp, xp_at(t.level() + GRIND_LEVELS))
                soon = any(self.value(m, t, pool)[2] >= SMALL_VISIT * 2 for m in cands
                           if m is not None and self.place(m) and m not in smalls)
                if soon:
                    s.xp = t.xp
                    idle += 1
                    continue
            if best is not None and not big and travel_sec(self.name(s.map), self.name(best)) > SMALL_TRIP_SEC:
                # only trips for a step or two are left, and this one's far: those quests are left out (a journey that
                # ends flying the world for one objective at a time isn't one; Goldfang's Quests list still has them)
                for k, q, _ in self.actions(best, s, pool):
                    self.discard(q, s, pool)
                continue
            if best is None:
                # nothing for your level anywhere: you level by other means (the game's grind step) to the next quest
                left = [Q for q, Q in self.Q.items() if q in pool and q not in s.done and q not in s.open
                        and not any(p in pool and p not in s.done for p in Q.pre)]
                nxt = min((max(Q.req, Q.lvl - LEVEL_AHEAD) for Q in left if max(Q.req, Q.lvl - LEVEL_AHEAD) > s.level()),
                          default=None)
                if nxt is None or nxt > (stop_level or 60) or idle > 60:
                    break
                s.xp = max(s.xp, xp_at(nxt))
                idle += 1
                continue
            if best != s.map:
                s.pos = None   # (another map: the walk there starts at its first step)
                been.add(best)
                self.learn(best)
            seq = self.plan_visit(best, s, pool)
            s.map = best
            if seq:
                visits.append((best, seq))
            self.leave(best, s, pool)
        return visits

    def sweep(self, s: State, pool, maps: set | None = None, rounds: int = 600) -> list:
        """The completionist's last pass, after its journey (run): every quest of pool not done yet that you can still
        do, a map at a time, the nearest with any first, grey or not (maps: only these). run goes where the XP is, so
        quests grey by the time it passed, trips for a step or two, and a starting zone's quests its leg stopped short
        of were on no route, though the completionist's is the one with them all (2026-12-01, the owner: "are there
        other quests like this we're missing?": 219 of the Horde's, The New Horde, Conscript of the Horde, Test of Lore,
        Goblin Sponsorship among them). [(map, steps)], s moved along."""
        pool = {q for q in pool if q not in s.done}
        visits = []
        keep = self.grey, getattr(self, "sweeping", False)
        self.grey, self.sweeping = True, True
        try:
            for _ in range(rounds):
                carry = {self.Q[q].objmap for q in s.open} | {m for q in s.open for m in self.Q[q].fin}
                cands = set(self.givers) | set(self.dropped) | carry
                if maps is not None:   # (and where what you've taken is done or handed in: a delivery out of the zone)
                    cands = (cands & set(maps)) | carry
                cands = [m for m in cands if m is not None and self.place(m) and self.actions(m, s, pool)]
                if not cands:
                    break
                best = min(cands, key=lambda m: (0.0 if m == s.map else travel_sec(self.name(s.map), self.name(m)), m))
                if best != s.map:
                    s.pos = None
                    self.learn(best)
                seq = self.plan_visit(best, s, pool)
                s.map = best
                if not seq:   # (nothing came of it: its quests out, so the pass ends)
                    for _, q, _ in self.actions(best, s, pool):
                        self.discard(q, s, pool)
                    continue
                visits.append((best, seq))
        finally:
            self.grey, self.sweeping = keep
        return visits

    def leave(self, m, s: State, pool: set):
        """Leaving map m: a quest whose objectives here are still over you is kept for when the journey comes back
        (the map has enough for that level left: CROSS_NEAR), else dropped (2026-11-23: Raising Spirits, 3 over you
        when Arathi was done, waited in the log for a trip back at 60)."""
        lv = s.level()
        for q in [q for q, st in s.open.items() if st == "acc"]:
            Q = self.Q[q]
            if q not in s.open or Q.objmap != m or Q.olvl < lv + HARD_OVER:
                continue
            d = self.left[m]
            if sum(d.get(x, 0) for x in range(Q.lvl - 2, Q.lvl + 4)) - 1 < CROSS_NEAR:
                self.discard(q, s, pool)


def xp_at(level: int) -> float:
    return float(XP_AT[min(max(level, 1), 60)])


def steps_of(visits: list, quests: dict, races: int | None = None, spare: set | None = None) -> list[str]:
    """The route's tokens: "z<map>" (and "r<races>") per visit, then its steps; objectives at one spot are one step
    ("c1+2"); an accept whose objectives are on another map is "p" (for later). "s<quest>" before a spare quest's first
    step (select's spare: done only when you've left out dungeon or group quests)."""
    out, marked = [], set()
    for m, seq in visits:
        out.append(f"z{m}")
        if races:
            out.append(f"r{races}")
        i = 0
        while i < len(seq):
            k, q, p = seq[i]
            if spare and q in spare and q not in marked:
                marked.add(q)
                out.append(f"s{q}")
            if k == "c":
                grp, j = [q], i + 1
                # (next to each other and close, or their objectives sharing a place: OVERLAP_COST, 2026-11-25)
                while (j < len(seq) and seq[j][0] == "c" and len(grp) < G.MERGE_MAX
                       and ((seq[j][2] and p and G._dist(seq[j][2], p) <= G.MERGE_DIST)
                            or (OVERLAP_COST and objectives_overlap(quests[q], quests[seq[j][1]], m)))
                       and not (spare and seq[j][1] in spare and seq[j][1] not in marked)):
                    grp.append(seq[j][1])
                    j += 1
                out.append("c" + "+".join(str(x) for x in grp))
                i = j
                continue
            if k == "a":
                Q = quests[q]
                if not Q.item:
                    later = Q.objmap is not None and Q.objmap != m
                    out.append(f"{'p' if later else 'a'}{q}")
                elif getattr(Q, "objstart", False):   # (get the item an object holds: Quest.objstart)
                    out.append(f"a{q}")
            else:
                out.append(f"t{q}")
            i += 1
    return out


def exit_point(J: Journey, m, nxt):
    """where on map m you leave for map nxt: the map's edge towards it (GEO), or None (another continent, or unknown)"""
    a, b = GEO.get(J.name(m)), GEO.get(J.name(nxt))
    if not (a and b) or a[0] != b[0]:
        return None
    dx, dy = b[1] - a[1], b[2] - a[2]
    n = math.hypot(dx, dy)
    if n < 0.5:
        return None
    return (50.0 + EXIT_PCT * dx / n, 50.0 + EXIT_PCT * dy / n)


def refine_exits(J: Journey, visits: list, s: State, pool: set) -> list:
    """Each visit re-planned knowing where you leave the map for the next visit's (2026-11-24, the play-through against
    the reference: the planner never counted the walk out of a zone, so whatever was far went last for free; the Echo
    Isles were done at the end of Durotar, then the walk back north to Orgrimmar)."""
    out = []
    s = s.copy()
    for i, (m, seq) in enumerate(visits):
        nxt = next((mm for mm, _ in visits[i + 1:] if mm != m), None)
        J.exit = exit_point(J, m, nxt) if nxt is not None else None
        if J.exit is not None:
            if m != s.map:
                s.pos = None
            seq = J.improve(m, s, seq, pool)
        J.exit = None
        for a in seq:
            J.apply(a, s)
        s.map = m
        out.append((m, seq))
    return out


def prune(visits: list) -> list:
    """Quests the journey takes but never hands in: their steps out (nothing in your log for nothing)."""
    handed = {q for _, seq in visits for k, q, _ in seq if k == "t"}
    out = []
    for m, seq in visits:
        seq = [a for a in seq if a[1] in handed]
        if not seq:
            continue
        if out and out[-1][0] == m:   # (one visit after another on the same map: one)
            out[-1] = (m, out[-1][1] + seq)
        else:
            out.append((m, seq))
    return out


# each starting zone's capital: its visits can go there (hand-ins in Orgrimmar from Durotar)
SHARED_START = {"A": "Stormwind City"}   # the shared journey's first place (the Horde's: wherever pays best)
START_CAPITAL = {"Durotar": "Orgrimmar", "Mulgore": "Thunder Bluff", "Tirisfal Glades": "Undercity",
                 "Elwynn Forest": "Stormwind City", "Dun Morogh": "Ironforge", "Teldrassil": "Darnassus"}


def pool_of(db: dict, f: str) -> dict:
    """The quests the journey can use for faction f (the module's note)."""
    zones, npcs, objects, items = db.get("zones") or {}, db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}
    other = "A" if f == "H" else "H"
    theirs = G.HOME[other] | LANDS[f]
    out = {}
    for q, x in G.guide_quests(db, f, dungeons=True).items():
        # (a raid's: filed under it, or an objective found only inside one, guide.instance_quest; 2026-12-06, The Molten
        # Core's Lord Garr and the rest were on the completionist's route, filed under Blackrock Mountain's mouth)
        if G.one_class(x) or q in POOL_OUT or G.instance_quest(x, db, G.RAIDS) or (x.get("req") or 0) >= 60:
            continue
        g = G._who(x.get("start") or {}, npcs, objects)
        places = {zones.get(m) for m in ((g or {}).get("spawns") or {})}
        if places and places <= theirs:
            continue
        if g is None and objective_spots(x, npcs, objects, items)[1] is None and drop_map(x, npcs, items, objects) is None:
            continue   # (nowhere to start it and nothing to do: the data's Crafting quests)
        out[q] = x
    return out


def never_quests(pool: dict, quests: dict) -> set:
    """The pool's quests you can't take: one they need first (all of pre, or any of pre1) isn't in the pool, and isn't a
    class quest (those are the class legs'), or can't be taken itself. 2026-11-25, the play-through: the planner took a
    prerequisite it didn't have for done (Journey.ready), so the route had The Admiral's Orders without the envelope
    that starts it, Chen's Empty Keg without the keg, Elixir of Agony's second part without the first, In Nightmares
    without Wailing Caverns' shard, and the guide passed every one over: their XP was counted and never came."""
    def there(p):
        return p in pool or G.one_class(quests.get(p) or {})
    out = set()
    grew = True
    while grew:
        grew = False
        for q, x in pool.items():
            if q in out:
                continue
            pre, pre1 = x.get("pre") or [], x.get("pre1") or []
            if any(not there(p) or p in out for p in pre) or (pre1 and all(not there(p) or p in out for p in pre1)):
                out.add(q)
                grew = True
    return out


START_SURE = 0.5   # a quest an item starts: kept on a levelling path when the item drops this often or more (or at a
                   # rate the data doesn't know) from a mob another quest has you kill...


def unsure_quests(J: Journey, pool: dict) -> set:
    """Quests the levelling paths (select) don't count on, though the completionist's journey has them (2026-11-25, the
    play-through: an Orc warlock on Fast passed over 91 of its route's quests below its level by 35 and ground 14 levels;
    every one of these was among them, their XP counted and never had):
      an item starts it and nothing on the route gets you the item: kept when the item comes from the quest's own
      objectives (their mobs drop it; the route's step for them is there), or drops START_SURE or more from a mob
      another quest has you kill (that quest comes with it: J.carrier); not a rare's or a named roamer's drop nobody
      sends you for (Lakota'mani, Owatanka, Ursangous's Paw) nor a 3% drop (A Talking Head, Resting in Pieces)
      its objectives are nowhere the data has (The Warsong Reports' updates, Dragonslayer's Helm), outside a dungeon
      (a dungeon's quests are asked about in the game, and the route's spare quests make them up when you say no)
      it needs a profession (A Pain in the Neck, an enchanter's)
      it needs one of these first
    Sets J.carrier: quest -> the quest whose kills drop the item that starts it."""
    from .mobfarm import INSTANCES
    drops = J.drops
    killers = defaultdict(list)   # mob -> pool quests that have you kill it: its target, or the one or two that drop
    for q, x in pool.items():     # what it wants (not one of many: Mutanus among Wailing Caverns' deviates); outdoors
        o = x.get("obj") or {}
        mobs = set(o.get("n") or [])
        for i in o.get("i") or []:
            srcs = (J.items.get(i) or {}).get("n") or []
            if len(srcs) <= 2:
                mobs |= set(srcs)
        for n in mobs:
            if (J.npcs.get(n) or {}).get("spawns"):
                killers[n].append(q)
    J.carrier = {}
    out = set()
    for q, Q in J.Q.items():
        x = pool.get(q) or {}
        obj = x.get("obj") or {}
        has_obj = any(obj.get(k) for k in ("n", "o", "i"))
        if x.get("skill"):
            out.add(q)
            continue
        # (one filed under its dungeon is the game's question, Dungeon quests. One filed outside whose objectives are
        # only inside, guide.instance_quest, stays here: counted on, 2026-12-06, it took Haze of Evil and Bloodpetal
        # Sprouts into the Alliance's levelling route and the Human 1.9 h longer to 60 in the play-through)
        if has_obj and Q.objmap is None and J.zones.get(x.get("zone")) not in INSTANCES:
            out.add(q)
            continue
        if not Q.item:
            continue
        sure = False
        own_items = set(obj.get("i") or [])
        own_mobs = set(obj.get("n") or [])
        for i in own_items:
            own_mobs |= set((J.items.get(i) or {}).get("n") or [])
        for i in (x.get("start") or {}).get("i") or []:
            src = J.items.get(i) or {}
            if Q.objmap is not None and (i in own_items or own_mobs & set(src.get("n") or [])):
                sure = True
                break
            # (an object that holds it: the guide's step sends you to it, Guide.lua's startItemStep; 2026-12-01, Chen's
            # Empty Keg)
            if any(((J.objects.get(o) or {}).get("spawns")) for o in src.get("o") or []):
                sure = True
                break
            rows = [r for r in drops.get(i) or [] if r and len(r) > 1 and r[0] is not None]
            rates = {r[1]: r[0] for r in rows if r[0] >= 0}
            known = max(rates.values(), default=None)   # (a mob the data has no rate for: the item's best known one)
            for n in src.get("n") or []:
                rate = rates.get(n, known)
                if (rate is None or rate >= START_SURE) and any(c != q for c in killers.get(n, ())):
                    J.carrier[q] = min((c for c in killers[n] if c != q), key=lambda c: (J.Q[c].lvl, c))
                    sure = True
                    break
            if sure:
                break
        if not sure:
            out.add(q)
    grew = True
    while grew:
        grew = False
        for q, Q in J.Q.items():
            if q in out:
                continue
            c = J.carrier.get(q)
            if (any(p in out for p in Q.pre) or (Q.pre1 and all(p in out or p not in J.Q for p in Q.pre1))
                    or (c is not None and c in out)):
                out.add(q)
                grew = True
    return out


def _chain_back(J: Journey, q, pool, keep: set):
    """keep q and what it needs: its prerequisites, the quest before it, one of its either-or ones, the quest whose kills
    drop the item that starts it (J.carrier); none of it if any of that is a quest the levelling paths don't count on
    (J.unsure: unsure_quests)."""
    unsure, carrier = J.unsure, J.carrier
    new, stack = set(), [q]
    while stack:
        c = stack.pop()
        if c in keep or c in new or c not in pool:
            continue
        if c in unsure:
            return
        new.add(c)
        Q = J.Q[c]
        stack += [p for p in Q.pre if p in pool]   # (not the breadcrumb before it: the game doesn't need it)
        if Q.pre1 and not any(p in keep or p in new for p in Q.pre1):
            p = next((p for p in Q.pre1 if p in pool and p not in unsure), None)
            if p is not None:
                stack.append(p)
        if carrier.get(c) is not None:
            stack.append(carrier[c])
    keep |= new


def finish_sets(J: Journey, keep: set, done: set, pool) -> None:
    """A set finished: a quest that needs several others first, when one of them is kept, comes with all of them (and
    what they need), if they're all done on the completionist's journey (done) and within SET_LEVELS of it (2026-11-24,
    the owner: "add the un'goro pylons": gold did the northern pylon and left the eastern and western, and Making Sense
    of It that the three open; a guide does the set)."""
    grew = True
    while grew:
        grew = False
        for q in sorted(done - keep):
            Q = J.Q[q]
            if (len(Q.pre) >= 2 and any(p in keep for p in Q.pre) and all(p in done for p in Q.pre)
                    and all(abs(J.Q[p].lvl - Q.lvl) <= SET_LEVELS for p in Q.pre)):
                n = len(keep)
                _chain_back(J, q, pool, keep)
                grew = grew or len(keep) > n   # (none of it, when it needs a quest not counted on: unsure_quests)


def select_walks(J: Journey, visits: list, walk: str = "near") -> dict:
    """{quest: minutes of walking it adds where visits do it} (select's walk: its note)"""
    add = {}
    if walk == "removal":
        for m, seq in visits:
            base = visit_walk(seq, m)
            for q in sorted({q for _, q, p in seq if p is not None}):
                add[q] = add.get(q, 0.0) + walk_sec(max(0.0, base - visit_walk([a for a in seq if a[1] != q], m)), m,
                                                    J.Q[q].lvl) / 60
        return add
    for m, seq in visits:
        here = {}
        for k, q, p in seq:
            if p is not None:
                here.setdefault(q, []).append(p)
        for q, mine in here.items():
            others = [p for r, ps in here.items() if r != q for p in ps]
            d = min((_d(a, b) for a in mine for b in others), default=0.0)
            add[q] = max(add.get(q, 0.0), walk_sec(2 * d, m, J.Q[q].lvl) / 60)
    return add


def select(J: Journey, visits: list, start_level: int, path: str, pool: set, solo: set | None = None,
           margin: float | None = None, gold_worth: float = 0.0, farm_gpm=None, gold=None,
           walk: str = "near") -> tuple[set, set]:
    """The gold or fast path's quests (the module's note): for each level, the quests of about that level that pay best
    for their time (fast: XP a minute; gold: gold a minute first, KEEP_SHARE of the best or better, then XP a minute)
    until that level's XP is covered BAND_MARGIN times over, with what each needs before it in its chain. A quest's
    time counts the walk it adds where the completionist's journey does it (to its nearest neighbour there and back).
    The journey is then planned through them as through the completionist's (Journey.run).

    Returns (kept, spare). spare: solo quests (in solo, not group ones) that make up, level by level, the XP of the kept
    dungeon and group quests; the route has them, and the game does them only after you've left out a dungeon or group
    quest (2026-11-24, the owner: a player questing solo came to 89-91% of the XP for 60 without them).

    gold_worth, farm_gpm (the gold and balanced paths, 2026-11-24, the owner: the gold path is "to help players get
    their level 40 and 60 mount money"): a quest's worth is the levelling time its XP saves (at its level's usual XP a
    minute) plus gold_worth times the time its gold would take farming (farm_gpm(level): copper a minute at the best
    farm); it's kept when that's more than its own minutes, and its level's XP is still covered as above.

    walk: a quest's walk where the completionist's journey does it, "near": to its nearest neighbour there and back,
    straight; "removal": what the visit's walk over the terrain is longer for its steps (lone_trips' measure; EXTRA_PICKS)"""
    from .advisor import XP_TO_NEXT
    gold = gold or (lambda Q: Q.gold)
    add = select_walks(J, visits, walk)
    done_in_full = set(add)
    J.share(done_in_full)   # (each quest's time with the kills it shares: among what's done)

    def mins(Q):
        return max(Q.mins + add.get(Q.id, 0.0), 0.5)

    def xpm(Q):
        return (Q.xp + Q.kxp) / mins(Q)
    keep = set()
    bands = defaultdict(list)
    for q in sorted(pool):   # (a quest under the level you start at is done at that level: its XP counts there; 2026-11-23,
        # Plainstrider Menace at 12, with the journey starting at 13, had no level of its own to count for)
        if q in done_in_full and q not in J.unsure:   # (unsure_quests: not counted on)
            bands[max(J.Q[q].lvl, start_level)].append(J.Q[q])
    for lv in range(1, 61):
        qs = bands.get(lv) or []
        if not qs:
            continue
        need = XP_TO_NEXT.get(max(lv, start_level), 0) * (margin or BAND_MARGIN) if lv >= start_level else 0
        got = sum(J.Q[q].xp + J.Q[q].kxp for q in sorted(keep) if max(J.Q[q].lvl, start_level) == lv)
        if gold_worth and farm_gpm:
            xr = sum(Q.xp + Q.kxp for Q in qs) / max(sum(mins(Q) for Q in qs), 1.0)   # (the level's usual XP a minute)

            def worth(Q):
                return ((Q.xp + Q.kxp) / max(xr, 1.0) + gold_worth * gold(Q) / max(farm_gpm(Q.lvl), 1.0)) / mins(Q)
            for Q in sorted(qs, key=worth, reverse=True):
                if worth(Q) < 1.0 and got >= need:
                    break
                if Q.id not in keep:
                    before = set(keep)
                    _chain_back(J, Q.id, pool, keep)
                    got += sum(J.Q[q].xp + J.Q[q].kxp for q in sorted(keep - before) if max(J.Q[q].lvl, start_level) == lv)
            continue
        if path == "gold":
            best = max(gold(Q) / mins(Q) for Q in qs)
            for Q in sorted(qs, key=lambda Q: gold(Q) / mins(Q), reverse=True):
                if best > 0 and gold(Q) / mins(Q) >= KEEP_SHARE * best and Q.id not in keep:
                    before = set(keep)
                    _chain_back(J, Q.id, pool, keep)
                    got += sum(J.Q[q].xp + J.Q[q].kxp for q in sorted(keep - before) if max(J.Q[q].lvl, start_level) == lv)
        bar = KEEP_SHARE * max(xpm(Q) for Q in qs)
        for Q in sorted(qs, key=xpm, reverse=True):
            if got >= need and xpm(Q) < bar:
                break
            if path == "fast" and xpm(Q) < GRIND_SHARE * grind_xpm(Q.lvl):
                continue   # (slower than killing mobs of its level, as you really do it: grinding is the quicker XP)
            if Q.id not in keep:
                before = set(keep)
                _chain_back(J, Q.id, pool, keep)
                got += sum(J.Q[q].xp + J.Q[q].kxp for q in sorted(keep - before) if max(J.Q[q].lvl, start_level) == lv)
    finish_sets(J, keep, done_in_full, pool)
    spare = set()
    if solo is None:
        return keep, spare

    def band(q):
        return max(J.Q[q].lvl, start_level)

    def grouped(q):
        return q not in solo or bool(J.Q[q].grp)
    debt = 0.0   # (a level without solo quests to spare: the next levels' make it up, as the game does it)
    for lv in range(1, 61):
        debt += SPARE_MARGIN * sum(J.Q[q].xp + J.Q[q].kxp for q in sorted(keep) if band(q) == lv and grouped(q))
        for Q in sorted(bands.get(lv) or [], key=xpm, reverse=True):
            if debt <= 0:
                break
            if Q.id in keep or Q.id in spare or grouped(Q.id):
                continue
            if path == "fast" and xpm(Q) < GRIND_SHARE * grind_xpm(Q.lvl):
                continue
            chain = keep | spare
            _chain_back(J, Q.id, pool, chain)
            new = chain - keep - spare
            if any(grouped(q) for q in new):
                continue   # (it needs a group quest first)
            spare |= new
            debt -= sum(J.Q[q].xp + J.Q[q].kxp for q in sorted(new))
    return keep, spare




LONE_MIN = 4.0      # minutes: a kept quest whose steps add more walking than this is a trip of its own...
SET_LEVELS = 3      # select's sets: their quests this many levels apart or closer
LONE_TAIL = 3       # ...judged with the kept quests after it in its chain, when they're this many or fewer
GOLD_WORTH = 1.0    # the gold selection's gold, in farming time at your level's best farm (one of the levelling ways)
# what the levelling route's gold selection counts (2026-11-26): "coin", the quests' worth at vendor prices with their
# kills' coin (gs, as the release build values them) and the mobs' coin (coin_rate), the game's own figures, so the
# route is the same whatever the prices; "live", the auction house's worth of their rewards and loot and your farms
# (gv, farm_rate), as it was. Live, the route moved with the prices: three builds of the day, the same code, to 60:
# Orc 89.4/89.1/93.2 h, Undead 86.5/86.1/88.3, Human 88.1/92.7/88.2, Night Elf 89.4/94.2/89.9 (the play-through,
# warrior, --camps --field). "coin" with SPLIT_LEVEL 30 on the same data: 89.6, 86.1, 92.0, 91.4, and to 25 the same
# or quicker for all four (16.3, 13.5, 14.0, 14.9 h against live's 16.5, 14.4, 14.0, 15.4). Left on "live" for the
# owner's choice: the Alliance is 1-4 h slower to 60. (The route no longer follows the prices hour by hour either
# way: questdb's cache leaves them out)
LEVELLING_GOLD = "live"


def coin_rate(level: int) -> float:
    """copper an hour from the coin mobs drop at a level: Classic's coin a kill at 30 kills an hour (farm_rate's fallback)"""
    return float((min(max(level, 1), 60) * 5 + 45) * 30)
AFTER_SHARE = 0.5   # after 60, a quest kept when it pays this share of the best farm's gold a minute or more
AFTER_LEVEL = 54    # ...of this level or more
# build's ways to build the levelling route, the quickest kept (2026-11-24, the owner: "I dont think zone visit count
# matters at all really it's about efficiency": no charge for zone visits); they were Fast's (2026-11-25: Gold's and
# Balanced's ways, VARIANTS, went with them)
LEVELLING_MARGINS = (1.0, 1.2, 1.4)   # the XP selections (select's margin: a level's XP covered this many times)...
LEVELLING_TRIMS = (None, 0.7, 1.0)    # ...each built with no long-trip trim and these lone_trips' bars, and the gold
# (route exploration, tools/route_explore.py, private: more ways tried, and every way's steps written out to play each
# through, not only the quickest by the planner's own measure: GF_JY_MARGINS="0.9,1.0", GF_JY_TRIMS="none,0.5",
# GF_JY_DUMP=<folder>)
# the levelling route's other ways, kept when the route guard asks (2026-12-03, tools/route_explore.py, each side's 24
# ways played to 60: the planner's pick was the play-through's quickest for both, but below it the order doesn't hold,
# the Human's 10th by the planner 123.0 h and its 3rd 125.1): {(faction, no_group): [way]}, each
# {"h": the planner's hours, "pick", "trim", "tail", "steps"}; None (the default) keeps nothing
ALTS = None
if os.environ.get("GF_JY_MARGINS"):
    LEVELLING_MARGINS = tuple(float(x) for x in os.environ["GF_JY_MARGINS"].split(","))
if os.environ.get("GF_JY_TRIMS"):
    LEVELLING_TRIMS = tuple(None if x == "none" else float(x) for x in os.environ["GF_JY_TRIMS"].split(","))
# selection too
# the levelling route's quests under SPLIT_LEVEL come from one way for all its ways: the gold selection, trimmed at
# EARLY_TRIM; the ways differ above it (2026-11-25: choosing each way by its time to 60 moved the route to 25 with it,
# 0.3 to 0.7 h a race, the Troll's Fast 17.6 to 18.3 h and Gold 17.7 to 18.3, and the measure can't tell the ways apart
# to 25, correlation 0.0 to 0.3 with the play-through; with them held, of the 8 races to 25 none slower by more than
# 0.1 h, Fast quicker for six, and to 60 the Orc warlock's Fast 92.1 h and Gold 92.4, the Human warrior's 92.1 and 93.3)
SPLIT_LEVEL, EARLY_TRIM = 25, 0.7
if os.environ.get("GF_SPLIT_LEVEL"):   # (experiments)
    SPLIT_LEVEL = int(os.environ["GF_SPLIT_LEVEL"])
if os.environ.get("GF_EARLY_TRIM"):
    EARLY_TRIM = None if os.environ["GF_EARLY_TRIM"] == "none" else float(os.environ["GF_EARLY_TRIM"])
# ...and a way's later quests don't pull quests under it into the way (early_keep): 2026-12-07, a later quest of the
# gold selection that needed one under SPLIT_LEVEL the early selection had left out brought it in (the Horde's Weapons of
# Choice, 24, for the quests after it; the Alliance solo route's Ashenvale and Barrens chains), and the route under 25
# moved with the way chosen. The route check's data, the play-through (warrior, --camps --field, levelling) to 60
# (to 25), grouped then solo: Orc 145.7 (20.6) -> 140.3 (21.1), Undead 143.2 (19.5) -> 137.0 (19.7), Human and Night Elf
# grouped the same; solo Orc and Undead the same, Human 159.3 (19.3) -> 151.9 (19.1), Night Elf 159.5 (20.6) -> 152.0
# (20.2): -26.5 h to 60 over the eight
EARLY_PULL = os.environ.get("GF_EARLY_PULL", "0") != "0"   # (1: pulled in, as before)


def early_keep(J, kept, early: set, pool, band) -> set:
    """a levelling way's quests: the early selection's under SPLIT_LEVEL and its own from SPLIT_LEVEL on, with what
    they need first; one whose chain needs a quest under SPLIT_LEVEL the early selection hasn't is left out (EARLY_PULL:
    pulled in, as before 2026-12-07)"""
    keep = set(early)
    for q in sorted(q for q in kept if band(q) >= SPLIT_LEVEL):
        chain = set(keep)
        _chain_back(J, q, pool, chain)
        if EARLY_PULL or not any(band(p) < SPLIT_LEVEL for p in chain - keep):
            keep = chain
    return keep

# the levelling ways' more selections (2026-12-07, the 25-40 band, slower than the reference guide's mostly by walking):
# each select's settings ({"path": "gold" (the default) or "fast", "gold_worth", "margin", "walk", "only": "solo" or
# "group": the solo route's (no_group) or the grouped one's alone}), built with EXTRA_TRIMS and chosen among the others
# as they are. {"walk": "removal"}: the gold selection with each quest's walk what its steps add to the completionist's
# visit over the terrain (lone_trips' measure), not to its nearest neighbour and back in a line (a quest given and
# handed in at the hub had no walk at all, however far its objectives). Measured 2026-12-07, the play-through (warrior,
# --camps --field --bags, levelling) on four copies of one capture, its quests listed in four orders (the route moves
# with the order of ties: the Human to 40 59.0 h on one, 66.2 on another), each against the same without it, hours to
# 60 summed over Orc, Undead, Human, Night Elf: solo -32.0, -28.5, -4.5, -19.6 (no race slower to 25 or 60 on any);
# grouped -4.2, +6.5, -1.0, -1.8 (the Horde's 25-40 quicker on all four, Orc -1.6 to -2.7 h; on the second the Orc and
# Undead 2.8 and 3.7 h slower to 60). On for the solo route alone (2026-12-07: no race slower on any of the four);
# the grouped route's waits for a measure that holds on every order
EXTRA_PICKS = ({"walk": "removal", "only": "solo"},)
EXTRA_TRIMS = (None,)
# (tried 2026-12-07 for the 25-40 band, the same play-through, hours to 25/40/60 summed over the four races against the
# route without it, grouped, first capture: the Alliance's ZONE_WAIT 0.3 (FACTION_SETTINGS) -2.1/-5.3/-4.0, the Human
# to 40 -4.3, -11.2, -9.1 h on three quest orders but +6.0 to 60 on the fourth, and 0.1-0.7 h later to 25 solo; ZONE_WAIT
# 0.3 for both sides -2.1/-4.8/-0.8 (the Horde slower to 60), 0.5 -0.3/-2.2/+1.0; LONE_MIN 2 +1.8/-5.8/-2.9 (the Night
# Elf 1.5 h later to 25); lone_trips counting a visit's trip on its quests (half of it) -0.2/+1.4/-7.4, (all of it)
# -0.4/-1.0/+7.6, its walks over the terrain -2.1/-1.4/+0.5; LONE_ROUNDS 4 -0.7/+10.2/+3.2; a trim at 1.3 more: not
# chosen; SPLIT_LEVEL 35 -0.3/+2.5/+8.3; LEVEL_AHEAD 4 +0.6/+8.5/+7.6; RETURN_VISIT 6 -0.4/-5.0/+8.5; group quests timed
# with their elites and the group's finding (routetime's) +0.3/+3.5/+4.2, half the finding -0.8/+15.5/+16.0; the gold
# selection at gold_worth 0.5 more: +0.0/+0.5/+1.3; the gold selection's own walk "removal" (under 25 too)
# -0.7/+0.4/-1.1; "removal" measured again on its own journey -0.6/-6.4/-1.9; the 25-40 quests of the "removal"
# selection for every way -0.6/-7.4/-2.5, solo the Human 1.1 h later to 25, on another order +0.7/-15.0/-1.1; the
# Alliance's CONTINENT_STICK 2.0 -1.0/+1.6/+6.0; AREA_MOVES -0.7/+11.4/+3.0; VISIT_SEC_EARLY 900 +0.8/+3.7/+4.4;
# TWO_OPT -0.0/-0.3/-0.5, on another order +0.0/+0.1/+0.1; a margin of 0.9 more: not chosen)
LONE_ROUNDS = 2     # (each round can trim the new end of a chain)
LONE_SHARE = 0.7    # ...and is left out when, with that walk, it pays under this share of its level's typical quest


# each visit's order improved again once the levelling route is whole (2026-12-06, the walking): a visit is planned and
# improved as the journey goes (plan_visit), and then the route changes under it: what the journey took and never handed
# in comes out and two visits to one map, one after the other, become one (prune), the spare quests go in where they add
# least (fit_spares), the quests after the levelling ones go on the end (level_tail). Improving each visit of the
# finished route again (Journey.improve, its rules and measure, from where the route has you by then) shortened the
# biggest visits' walks 10-33% by the planner's own measure (the Hinterlands 629 -> 477 map %, Silithus 940 -> 628)
REFINE = os.environ.get("GF_REFINE", "1") != "0"


def refine_visits(J: "Journey", visits: list, s: "State") -> list:
    """visits (the levelling route's, [(map, [(k, q, spot)])]) each improved again (Journey.improve) from the state s,
    the route's start (moved along); one whose order breaks the rules as it is stays as it is"""
    pool = {q for _, seq in visits for _, q, _ in seq}
    out = []
    for m, seq in visits:
        if s.map != m:
            s.pos = None
        s.map = m
        if len(seq) > 2:
            seq = J.improve(m, s.copy(), seq, pool)
        for a in seq:
            J.apply(a, s)
        out.append((m, seq))
    return out


def visit_walk(seq, m=None) -> float:
    """the walk through seq's spots (map percent); with its map m, over the terrain (walkratio)"""
    pts = [p for _, _, p in seq if p is not None]
    if m is None:
        return sum(_d(a, b) for a, b in zip(pts, pts[1:]))
    return sum(_d(a, b) * WR.factor(m, a, b) for a, b in zip(pts, pts[1:]))


def lone_trips(J: Journey, visits: list, kept: set, start_level: int, share: float = None) -> set:
    """Kept quests that are a long walk of their own in the built route (their steps add over LONE_MIN of walking) and pay under
    LONE_SHARE of their level's typical quest counting that walk, with the kept quests after them in their chain (up to
    LONE_TAIL in all, judged together: a chain trims from its end; 2026-11-24, the owner asked to cut the walking in
    Hillsbrad and the other zones that walked too much: Tarren Mill to the south coast and back for the fourth Elixir of Agony, the far south
    of the Barrens for A Host of Evil)."""
    added = defaultdict(float)   # (minutes of walking each quest's steps add)
    for m, seq in visits:
        base = visit_walk(seq)
        for q in sorted({q for _, q, _ in seq}):
            added[q] += walk_sec(base - visit_walk([a for a in seq if a[1] != q]), m, J.Q[q].lvl) / 60

    def rate(qs):
        qs = sorted(qs)
        return (sum(J.Q[q].xp + J.Q[q].kxp for q in qs)
                / sum(max(J.Q[q].mins, 0.5) + added.get(q, 0.0) for q in qs))
    by_band = defaultdict(list)
    for q in sorted(kept):
        if q in added:
            Q = J.Q[q]
            by_band[max(Q.lvl, start_level)].append((Q.xp + Q.kxp) / max(Q.mins, 0.5))
    typical = {lv: sorted(r)[len(r) // 2] for lv, r in by_band.items() if r}
    after = defaultdict(set)   # quest -> the kept quests that need it
    for q in sorted(kept):
        for p in J.Q[q].pre + J.Q[q].pre1:
            after[p].add(q)

    def tail(q):
        out, stack = set(), [q]
        while stack and len(out) <= LONE_TAIL:
            c = stack.pop()
            if c not in out:
                out.add(c)
                stack += sorted(after.get(c, ()), reverse=True)   # (the lowest quest first off the stack)
        return out
    out = set()
    for q, w in sorted(added.items(), key=lambda kv: (-kv[1], kv[0])):
        if q not in kept or q in out or w <= LONE_MIN:
            continue
        t = tail(q)
        if len(t) > LONE_TAIL or any(len(J.Q[x].pre) >= 2 for x in t):
            continue   # (it opens a long chain, or is one of a set another quest needs: kept)
        if rate(t) < (LONE_SHARE if share is None else share) * typical.get(max(J.Q[q].lvl, start_level), 0.0):
            out |= t
    return out

SPARE_MARGIN = 2.0  # spare quests picked for this many times the XP left out (some fit nowhere; the game turns on only
                    # as many as your left-out quests were worth)
SPARE_WALK = 35.0   # map percent: a spare quest that adds more walking than this to the visit it'd go in is left out


def fit_spares(J: Journey, visits: list, spare: set, start_xp: float) -> list:
    """The route's visits with select's spare quests fitted in, each taken, done and handed in during one visit on its
    map where the route already goes, at the places in it that add least walking; the route's own steps keep their
    order (a player in a group walks it as if they weren't there; 2026-11-24: planning the route with them in moved its
    zones about, and the Alliance's took 3 h more). A spare that needs quests first goes after them; one that fits
    nowhere (or adds more than SPARE_WALK) is left out."""
    if not spare:
        return visits
    visits = [(m, list(seq)) for m, seq in visits]
    # your level as each visit starts, on the route's own quests
    starts, xp = [], start_xp
    for m, seq in visits:
        starts.append(level_of(xp))
        for k, q, _ in seq:
            Q = J.Q[q]
            xp += Q.kxp if k == "c" else quest_xp(Q, level_of(xp)) if k == "t" else 0.0
    done_at = {q: (vi, i) for vi, (m, seq) in enumerate(visits) for i, (k, q, _) in enumerate(seq) if k == "t"}

    def needs(Q):
        hard = [p for p in Q.pre if p in done_at or p in spare]
        one = [p for p in Q.pre1 if p in done_at or p in spare]
        return hard, one

    def walk_in(seq, i, pts):
        """the walk added by putting the points pts (in order) before step i of seq"""
        prev = next((seq[j][2] for j in range(i - 1, -1, -1) if seq[j][2] is not None), None)
        nxt = next((seq[j][2] for j in range(i, len(seq)) if seq[j][2] is not None), None)
        path = [x for x in (prev, *pts, nxt) if x is not None]
        base = _d(prev, nxt) if prev is not None and nxt is not None else 0.0
        return sum(_d(a, b) for a, b in zip(path, path[1:])) - base

    def near(spots, seq, i):
        prev = next((seq[j][2] for j in range(i - 1, -1, -1) if seq[j][2] is not None), None)
        return _near(spots, prev) if prev is not None else spots[0]
    spare = spare - J.stranded(spare, done_at)
    todo = sorted(spare, key=lambda q: (J.Q[q].lvl, q))
    placed = True
    while todo and placed:
        placed = False
        for q in list(todo):
            Q = J.Q[q]
            hard, one = needs(Q)
            if any(p in spare and p not in done_at for p in hard) or (one and not any(p in done_at for p in one)):
                if any(p in todo for p in hard + one):
                    continue   # (what it needs first isn't in yet: next time round)
                todo.remove(q)
                continue
            todo.remove(q)
            after = max([done_at[p] for p in hard] + ([min(done_at[p] for p in one if p in done_at)] if one else []),
                        default=(-1, -1))
            best = None
            for vi, (m, seq) in enumerate(visits):
                if vi < after[0] or Q.item or m not in Q.give or m not in Q.fin or Q.objmap not in (m, None):
                    continue
                lv = starts[vi]
                if not (Q.req <= lv and Q.lvl <= lv + LEVEL_AHEAD and Q.lvl > G.grey_level(lv)
                        and (Q.objmap is None or Q.olvl < lv + HARD_OVER)):
                    continue
                lo = after[1] + 1 if vi == after[0] else 0
                n = len(seq)
                # the accept, objectives and hand-in at places ia <= ic <= it (steps put in before those of the visit)
                alone_t = [walk_in(seq, i, [near(Q.fin[m], seq, i)]) for i in range(n + 1)]
                best_t = [(0.0, 0)] * (n + 2)   # (the cheapest hand-in place after each place)
                best_t[n + 1] = (float("inf"), n)
                for i in range(n, -1, -1):
                    best_t[i] = min((alone_t[i], i), best_t[i + 1])
                best_a = (float("inf"), lo)   # (the cheapest accept place before ic)
                for ic in range(lo, n + 1):
                    a = near(Q.give[m], seq, ic)
                    c = [near(Q.obj[m], seq, ic)] if Q.objmap is not None else []
                    t = near(Q.fin[m], seq, ic)
                    wc = walk_in(seq, ic, c) if c else 0.0
                    later = best_t[ic + 1]
                    for cost, ia, it in ((walk_in(seq, ic, [a] + c + [t]), ic, ic),
                                         (walk_in(seq, ic, [a] + c) + later[0], ic, later[1]),
                                         (best_a[0] + walk_in(seq, ic, c + [t]), best_a[1], ic),
                                         (best_a[0] + wc + later[0], best_a[1], later[1])):
                        if best is None or cost < best[0]:
                            best = (cost, vi, ia, ic, it)
                    best_a = min(best_a, (walk_in(seq, ic, [a]), ic))
            if best is None or best[0] > SPARE_WALK:
                continue
            _, vi, ia, ic, it = best
            m, seq = visits[vi]
            # put them in from the back, so the earlier places don't move
            t = ("t", q, near(Q.fin[m], seq, it))
            c = ("c", q, near(Q.obj[m], seq, ic)) if Q.objmap is not None else None
            a = ("a", q, near(Q.give[m], seq, ia))
            seq.insert(it, t)
            if c:
                seq.insert(ic, c)
            seq.insert(ia, a)
            done_at = {x: (v, i) for v, (_, sq) in enumerate(visits) for i, (k, x, _) in enumerate(sq) if k == "t"}
            placed = True
    return visits


def farm_rate(db: dict, f: str):
    """copper an hour at the best farm for a level, as a function of the level: the best mob farm (db["farms"],
    wowgold.mobfarm.level_farms: the nearest level under it that has one), with its skinning if the goal character
    skins (db["gather"]), or the nodes it can gather there (db["nodes"], nodeGph, in a zone of about that level:
    zoneLevel), its skill taken as keeping pace with its level (GATHER_PACE a level). Without farms, Classic's coin a
    kill at 30 kills an hour (2026-11-24, the owner: "yes do both": the goal character's gathering in the gold route)"""
    per = (db.get("farms") or {}).get(f) or {}
    gather = set(db.get("gather") or ())

    def skin_skill(lv):
        return 1 if lv <= 10 else (lv - 10) * 10 if lv <= 20 else lv * 5
    best = {}
    for lv, farms in per.items():
        lv = int(lv)
        best[lv] = max(x["gph"] + (x.get("skin") or 0 if "Skinning" in gather and skin_skill(lv) <= lv * GATHER_PACE else 0)
                       for x in farms) if farms else 0
    nodes = []   # (skill, copper an hour, [zone levels]) for what it gathers
    letters = {"M": "Mining", "H": "Herbalism"}
    zl = db.get("zoneLevel") or {}
    for name, raw in (db.get("nodes") or {}).items():
        prof, _, zones = raw.partition("|")
        letter, _, need = prof.partition(":")
        gph = (db.get("nodeGph") or {}).get(name)
        if letters.get(letter) in gather and gph:
            lvls = [zl.get(int(z.split(":")[0])) for z in zones.split(";") if z]
            nodes.append((int(need or 0), gph, [x for x in lvls if x]))

    def rate(level: int) -> float:
        mob = 0.0
        for lv in range(min(max(level, 1), 60), 0, -1):
            if lv in best:
                mob = float(best[lv])
                break
        else:
            mob = coin_rate(level)
        node = max((gph for need, gph, lvls in nodes if need <= min(300, level * GATHER_PACE)
                    and any(level - 15 <= x <= level + 2 for x in lvls)), default=0.0)
        return max(mob, float(node))
    return rate


GATHER_PACE = 5   # skill points a level a gatherer keeps up (farm_rate: what it can gather by then)


def after_sixty(J: Journey, visits: list, pool: set, farm, home, spare=()) -> list:
    """Mount money's quests after 60 (the Gold and Balanced paths' till 2026-11-25; 2026-11-24, the owner: "I would also
    expect gold to continue after level 60?"): the quests of AFTER_LEVEL or more not done yet that pay AFTER_SHARE of the
    best farm's gold a minute or more, planned as a journey by their gold (their XP no longer counts), from where the
    levelling route ends."""
    done = {q for _, seq in visits for k, q, _ in seq if k == "t"}
    gpm = farm(60) / 60
    left = {q for q in pool if q not in done and q not in J.unsure and J.Q[q].lvl >= AFTER_LEVEL and J.Q[q].gold > 0
            and J.Q[q].gold / max(J.Q[q].mins, 0.5) >= AFTER_SHARE * gpm}
    left -= J.stranded(left, done - set(spare))   # (spare: only for someone who leaves others out, so not counted on)
    if not left:
        return []
    saved = {q: (J.Q[q].xp, J.Q[q].kxp) for q in left}
    for q in left:   # (the journey goes by XP: at 60 a quest's worth is its gold)
        J.Q[q].xp, J.Q[q].kxp = float(J.Q[q].gold), 0.0
    try:
        last = visits[-1][0] if visits else home
        s = State(xp_at(60), last, None)
        s.done = set(done)
        out = prune(J.run(s, left, stop_level=None, grey=True))
    finally:
        for q, (x, k) in saved.items():
            J.Q[q].xp, J.Q[q].kxp = x, k
    return out

def level_tail(J: Journey, visits: list, pool: set, solo: set, home, spare=()) -> list:
    """The levelling route's quests after its levelling quests (Fast's till the paths collapsed; 2026-11-25, the
    play-through: Fast's route ran out at 57 or 58 and you ground the rest, where Gold, the same route to there with its
    quests after 60 behind it, did those and was 3 h quicker to 60, the Orc warlock 95.8 h and 92.8): the solo quests of
    AFTER_LEVEL or more not done yet that pay better than grinding (select's fast rule), planned as a journey from where
    the route ends. build measures each way with it and without."""
    done = {q for _, seq in visits for k, q, _ in seq if k == "t"}
    left = {q for q in pool if q in solo and q not in done and q not in J.unsure and J.Q[q].lvl >= AFTER_LEVEL
            and (J.Q[q].xp + J.Q[q].kxp) / max(J.Q[q].mins, 0.5) >= GRIND_SHARE * grind_xpm(J.Q[q].lvl)}
    left -= J.stranded(left, done - set(spare))   # (as after_sixty's)
    if not left:
        return []
    last = visits[-1][0] if visits else home
    s = State(xp_at(60), last, None)
    s.done = done
    return prune(J.run(s, left, stop_level=None, grey=True))


def grind_xpm(level: int) -> float:
    """XP a minute killing mobs of a level (routetime.kill_xp_at a kill, guide.KILL_MIN a kill)."""
    return RT.kill_xp_at(level) / G.KILL_MIN


GRIND_SHARE = 0.6   # grinding as you really do it (finding mobs, resting): this share of a kill every KILL_MIN

BAND_MARGIN = 1.4  # a level's quests kept until they're worth this many times its XP (some are out of reach when due)
SHARE_LEVELS = 3   # kill quests on the same mobs this many levels apart or closer are done together
KEEP_SHARE = 0.5   # a quest at half the visit's best rate or better is worth its time


def hold_reqs(J: "Journey", db: dict, pool: dict) -> int:
    """CAMP_HOLD: each quest the game would hold for a camp well over you is taken from the level it's clear from (its
    required level, if that's lower); how many were"""
    n = 0
    if CAMP_HOLD:
        for q, lv in CM.hold_lifts(db, pool).items():
            if CAMP_HOLD == "escort" and not (pool.get(q) or {}).get("escort"):
                continue
            if q in J.Q and lv > J.Q[q].req:
                J.Q[q].req = lv
                n += 1
    return n


def build(db: dict, f: str, paths=("levelling", "all"), no_group: bool = False) -> dict:
    """{route: [tokens]} for faction f: the starting zones (each race's, "r<races>"), then the journey. Routes
    (2026-11-25): "levelling" (the quickest to 60) and "all" (the completionist's); with "levelling", "money" too: the
    quests after 60 that pay well enough, after the levelling route (Mount money in the game). With the faction's own
    settings (FACTION_SETTINGS) while it's built. no_group: planned without group and elite quests (the solo route,
    guide.build_steps' "H.solo")."""
    g = globals()
    # (a setting given for an experiment, GF_<NAME>, wins over the faction's: 2026-12-07, the review)
    mine = {k: v for k, v in (FACTION_SETTINGS.get(f) or {}).items() if not os.environ.get("GF_" + k)}
    keep = {k: g[k] for k in mine}
    g.update(mine)
    try:
        return _build(db, f, paths, no_group)
    finally:
        g.update(keep)


def _build(db: dict, f: str, paths=("levelling", "all"), no_group: bool = False) -> dict:
    """{route: [tokens]} for faction f: the starting zones (each race's, "r<races>"), then the journey. Routes
    (2026-11-25): "levelling" (the quickest to 60) and "all" (the completionist's); with "levelling", "money" too: the
    quests after 60 that pay well enough, after the levelling route (Mount money in the game)."""
    zones, npcs, objects, items = db.get("zones") or {}, db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}
    zone_id = {n: z for z, n in zones.items()}
    pool = pool_of(db, f)
    never = never_quests(pool, db.get("quests") or {})   # (none of the routes: you can't take them)
    pool = {q: x for q, x in pool.items() if q not in never}
    # the solo route (2026-12-01, the owner: "yes build it"): planned without group and elite quests, for Group quests
    # off. The play-through, Group quests off: the Tauren warrior 163.6 -> 152.0 h, the Orc hunter 164.4 -> 153.7 h, the
    # Undead mage 164.5 -> 151.8 h (the levelling route planned round them left its spare quests short, and it ground)
    grouped = {q for q, x in pool.items() if x.get("grp")} if no_group else set()
    pool = {q: x for q, x in pool.items() if q not in grouped}
    # (of two factions whose quests undo each other, one's; and none whose standing the route's own quests and a fair
    # number of kills don't reach: wowgold.standings, 2026-12-28)
    out_of = ST.other_side(f + (".solo" if no_group else ""), pool)
    pool = {q: x for q, x in pool.items() if q not in out_of}
    _, first, short = ST.plan(pool, npcs, items)
    pool = {q: dict(x, pre=[*(x.get("pre") or []), *(p for p in first[q] if p not in (x.get("pre") or []))]) if q in first else x
            for q, x in pool.items() if q not in short}
    never = never_quests(pool, db.get("quests") or {})   # (...and what needed a group quest, or one of those)
    pool = {q: x for q, x in pool.items() if q not in never}
    J = Journey(pool, npcs, objects, items, zones, f, db.get("drops") or {})
    J.camps = {int(m): CM.parse(v) for m, v in (db.get("camps") or {}).items()}
    J.classq = {q for q, x in (db.get("quests") or {}).items() if G.one_class(x)}
    hold_reqs(J, db, pool)
    J.unsure = unsure_quests(J, pool)   # (the completionist's only)

    def start_zone(Q: Quest):
        if Q.lvl > G.STARTER_MAX:
            return None
        # (a quest an item starts: where it's done, else where the item drops; 2026-11-25, the play-through: Elwynn's
        # Nibbled-On Book, from the kobolds, went to the shared journey as nowhere's, grey by then, and Book Inventory,
        # which needs it, was planned in Elwynn without it: the chain after it never offered)
        names = {zones.get(m) for m in Q.give} or {zones.get(m) for m in (Q.objmap, Q.dropmap) if m is not None}
        return next((n for n in G.STARTERS[f] if n in names), None)
    starter, ends, used, leg_races = [], [], set(), []
    starter_all = []   # (the completionist's: the legs with their sweeps)
    have, have_all = set(), set()   # (what the legs hand in, without the sweeps and with)
    for name, races in G.STARTERS[f].items():
        z = zone_id.get(name)
        mine = {q for q, Q in J.Q.items() if start_zone(Q) == name}
        if not (z and mine):
            continue
        J.have = set()   # (a leg is one race's: what it needs, it does itself)
        mine -= J.stranded(mine)   # (needing what isn't the leg's: the shared journey's, if it has that)
        used |= mine
        every = set(mine)   # (the completionist's sweep of the leg: all of them, Journey.sweep)
        # (every path starts with these legs: none the levelling paths don't count on, unsure_quests; 2026-11-25)
        mine -= J.unsure
        cap = zone_id.get(START_CAPITAL.get(name))
        sp = G.STARTER_SPAWNS.get(name)
        # area by area where the play-through measured it better (2026-11-24, against the reference, zone walking:
        # Durotar 31.5k to 25.9k yards, Mulgore 16.9k to 14.5k, Elwynn 23.8k to 22.0k; Tirisfal 23.4k to 28.8k, so not
        # there; Dun Morogh 32.6k to 22.9k and Teldrassil, to level 12, 64.8k to 52.8k, with areas drawn around centres,
        # 2026-11-25). The planner's own time measure disagreed with the play-through,
        # which follows the guide as you'd play it, so it doesn't choose
        global AREA_PLAN, AREA_CENTRED
        keep = AREA_PLAN, AREA_CENTRED
        AREA_PLAN, AREA_CENTRED = AREA_PLAN_ZONES.get(name, (0, False))   # (the shared journey's own: AREA_PLAN)
        try:
            s = State(0.0, z, sp)
            s0 = s.copy()
            visits = prune(J.run(s, mine, maps={z} | ({cap} if cap else set()), stop_level=G.STARTER_MAX))
            if EXITS:
                visits = prune(refine_exits(J, visits, s0, mine))
        finally:
            AREA_PLAN, AREA_CENTRED = keep
        starter += steps_of(visits, J.Q, races)
        # the completionist's leg: what this one stopped short of, swept up on its maps after it (Journey.sweep)
        handed = {q for _, seq in visits for k, q, _ in seq if k == "t"}
        sw = State(s.xp, s.map, s.pos)
        sw.done = set(handed)
        extra = prune(J.sweep(sw, every - handed, maps={z} | ({cap} if cap else set())
                              | {m for q in every if q in J.Q for m in J.Q[q].give}))
        starter_all += steps_of(visits + extra, J.Q, races)
        have |= handed
        have_all |= handed | {q for _, seq in extra for k, q, _ in seq if k == "t"}
        leg_races += [n for n, b in RT.RACE_BITS.items() if b and b & races][:1]
        ends.append(s.xp)
    shared = set(pool) - used
    start_xp = sorted(ends)[len(ends) // 2] if ends else 0.0
    # where the shared journey starts (2026-11-23, the owner: "fix the alliance routes too": with nowhere in particular it
    # began in Loch Modan, went to Westfall, back to Loch Modan and to Westfall again; every Alliance race goes on to
    # Westfall from its starting zone, as guides have it, by way of Stormwind)
    home = zone_id.get(SHARED_START.get(f) or "")
    solo = set(G.guide_quests(db, f)) - grouped   # (no dungeon quests)

    def begin():
        return State(start_xp, home, None)
    farm = farm_rate(db, f)
    J.have = have_all
    all_shared = shared - J.stranded(shared)
    s_full = begin()
    full = prune(J.run(s_full, all_shared, grey=True, stop_level=None))   # (every quest: past 60 too)
    # (the completionist's route: the journey, then the sweep of what it left, Journey.sweep; the levelling route picks
    # from the journey alone, as before)
    s_full.open = {}   # (taken and not handed in: pruned from the journey, so taken afresh in the sweep)
    swept = prune(J.sweep(s_full, all_shared))
    out = {"all": starter_all + steps_of(full + swept, J.Q)}
    J.have = have
    shared -= J.stranded(shared)
    lvl0 = level_of(start_xp)

    # (the levelling ways' own: _way, here and in the build's workers)
    ctx = {"shared": shared, "solo": solo, "home": home, "start_xp": start_xp, "lvl0": lvl0, "leg_races": leg_races,
           "starter": starter, "pool": pool, "db": db, "f": f}

    def band(q):
        return max(J.Q[q].lvl, lvl0)

    def trimmed(kept0, share):
        return _trimmed(J, ctx, kept0, share)
    if "levelling" not in paths:
        return out
    # the levelling route (2026-11-25, the owner: "collapse the paths as you described": Fast, Balanced and Gold, chosen
    # from one set of ways, all picked the same one, the quests' gold a few gold apart, so one levelling route, Fast's,
    # and the gold a toggle in the game, Mount money): built a few ways, the quickest to 60 kept (2026-11-24, the owner:
    # "fix human fast": the planner is sensitive, a few quests more or less sending it another way later, 2 to 3 h
    # either side; measured as the route bench does, wowgold.routetime). The selections: XP a minute with a few margins
    # of XP to spare per level, and the gold selection too (it was Gold's: 2026-11-24, the owner: "make fast actually
    # faster than gold", they shared 92% of their quests), each with a few trims of the long trips (LEVELLING_TRIMS);
    # under SPLIT_LEVEL they all have one way's quests (EARLY_TRIM). Measured 2026-11-25: the same steps as Fast's
    # before, byte for byte, both sides (the play-through to 60: the Orc warlock 91.8 h, the Human warrior 90.0 h; the
    # 8 races to 25 unchanged), in about half the build time (Gold's and Balanced's ways gone)
    # (the levelling route's quests: less LEVELLING_OUT and what needs them; the completionist's journey has them all)
    lshared = shared - left_out(J, shared)
    lshared -= J.stranded(lshared)
    if LEVELLING_GOLD == "coin":
        gk, gs = select(J, full, lvl0, "gold", lshared, solo, gold_worth=GOLD_WORTH,
                        farm_gpm=lambda lv: coin_rate(lv) / 60, gold=lambda Q: Q.coin)
    else:
        gk, gs = select(J, full, lvl0, "gold", lshared, solo, gold_worth=GOLD_WORTH, farm_gpm=lambda lv: farm(lv) / 60)
    early = None
    if SPLIT_LEVEL:
        ek, _ = trimmed(gk, EARLY_TRIM)
        early = ({q for q in ek if band(q) < SPLIT_LEVEL}, {q for q in gs if band(q) < SPLIT_LEVEL})

    picks = [select(J, full, lvl0, "fast", lshared, solo, margin=m) for m in LEVELLING_MARGINS] + [(gk, gs)]
    jobs = [(pi, share) for pi in range(len(picks)) for share in LEVELLING_TRIMS]
    for x in EXTRA_PICKS:   # (more selections, each a way or more: EXTRA_PICKS)
        if x.get("only") and x["only"] != ("solo" if no_group else "group"):
            continue   # (the solo route's only, or the grouped one's)
        if x.get("path", "gold") == "gold":
            picks.append(select(J, full, lvl0, "gold", lshared, solo, gold_worth=x.get("gold_worth", GOLD_WORTH),
                                farm_gpm=lambda lv: farm(lv) / 60, margin=x.get("margin"), walk=x.get("walk", "near")))
        else:
            picks.append(select(J, full, lvl0, "fast", lshared, solo, margin=x.get("margin"), walk=x.get("walk", "near")))
        jobs += [(len(picks) - 1, share) for share in EXTRA_TRIMS]
    best = None
    # (a quick build, tools/route_time.py --quick: only the way a full build chose last time, GF_ROUTE_WAYS)
    name = f + (".solo" if no_group else "")
    only = (json.loads(os.environ.get("GF_ROUTE_WAYS") or "{}")).get(name)
    if only and tuple(only) in jobs:
        jobs = [tuple(only)]
    ctx.update(picks=picks, early=early, lshared=lshared)
    for (pi, share), ways in zip(jobs, _ways(J, ctx, jobs)):
        kept0 = picks[pi][0]
        for ti, (h, reached, kept, visits, spare0, tail, wsteps) in enumerate(ways):
            if ALTS is not None:   # (each way, for the route guard to play the likeliest through: ALTS)
                ALTS.setdefault((f, no_group), []).append({
                    "h": h, "pick": next(i for i, p in enumerate(picks) if p[0] is kept0), "trim": share,
                    "tail": bool(ti), "steps": starter + wsteps})
            if os.environ.get("GF_JY_DUMP"):   # (each way's steps, as the route would have them: route_explore)
                dump = Path(os.environ["GF_JY_DUMP"])
                dump.mkdir(parents=True, exist_ok=True)
                pi2 = next(i for i, p in enumerate(picks) if p[0] is kept0)
                name = f"{f}{'.solo' if no_group else ''}_p{pi2}_t{share}_{'tail' if ti else 'notail'}"
                (dump / f"{name}.json").write_text(json.dumps({
                    "steps": starter + wsteps, "planner_h": h,
                    "pick": pi2, "margin": (LEVELLING_MARGINS + ("gold",) + tuple(EXTRA_PICKS))[pi2], "trim": share, "tail": bool(ti),
                    "faction": f, "solo": no_group}), encoding="utf-8")
            if os.environ.get("JY_DEBUG"):   # (route tuning: each way's time)
                print(f"[{f} levelling] variant {share}{' +tail' if tail else ''}: {h:.1f} h, {len(kept)} quests, "
                      f"{len(visits)} visits, reaches {reached}", flush=True)
            # the quickest, the rest ground when its quests run out counted in its hours (2026-11-24, the owner: "yes
            # do the fast fix": fast's quickest ended at 59). 2026-11-25: no longer one that reaches 60 on its quests
            # first: played as the guide has you play it (routetime.hours) none of them does, quests passed over grey
            # or waiting till you're high enough, and the grinding is in the hours
            if best is None or h < best[0]:
                best = (h, kept, visits, spare0, tail)
                WAYS_CHOSEN[name] = [pi, share]
    h, kept, visits, spare, tail = best
    if os.environ.get("JY_DEBUG"):
        print(f"[{f} levelling] chosen: {h:.1f} h", flush=True)
    J.share(kept)
    visits = fit_spares(J, visits, spare, start_xp) + tail
    if REFINE:
        visits = refine_visits(J, visits, begin())
    out["levelling"] = starter + steps_of(visits, J.Q, spare=spare)
    # Mount money's quests after 60 (2026-11-24, the owner: "I would also expect gold to continue after level 60?"; they
    # were the Gold and Balanced routes' end): built once, after the levelling route; the game adds them with Mount
    # money on ("H.money", wowgold.guide.build_steps)
    out["money"] = steps_of(after_sixty(J, visits, shared, farm, home, spare), J.Q)
    return out


# ------------------------------------------------------------------------------------------------- the levelling ways
# Each of _build's levelling ways (a selection, LEVELLING_MARGINS and gold, with a trim, LEVELLING_TRIMS) is built and
# measured on its own: here, one after the other, or in worker processes side by side (2026-12-07, the owner: "is there
# a way to make the route builds faster": 12 ways a build, four builds a release). Each way is built from its own copy
# of the Journey as it is when the ways start (the planner's settings of then in a worker), here or in a worker alike,
# and the quickest chosen in the same order: the same route whatever the number of workers (_ways).
BUILD_WORKERS = int(os.environ.get("GF_BUILD_WORKERS") or 0)   # 0: by the machine (_workers); 1: one after the other
WAYS_CHOSEN = {}     # "H", "H.solo", ...: the way each build chose ([pick, trim]; tools/route_time.py --quick)
PARALLEL_MIN = 300   # quests in the pool: under this, the ways one after the other (a test's small data)


def _begin(c) -> "State":
    return State(c["start_xp"], c["home"], None)


def _trimmed(J, c, kept0, share):
    """a selection's quests, less lone_trips' at bar share, and its journey (a levelling path: done at 60)"""
    kept = set(kept0) - J.stranded(set(kept0))
    visits = prune(J.run(_begin(c), kept, stop_level=59))
    for _ in range(LONE_ROUNDS if share is not None else 0):
        lone = lone_trips(J, visits, kept, c["lvl0"], share)
        if not lone:
            break
        kept -= lone
        kept -= J.stranded(kept)
        visits = prune(J.run(_begin(c), kept, stop_level=59))
    return kept, visits


def _measure(c, steps):
    """(hours, the level its quests reach) for the shared journey's steps: played from each starting zone's leg,
    level 1 on (2026-11-25: from the starting legs' middle XP with no leg before it, it chose the Orc's Fast 2 h
    slower than playing it from Durotar did), the mean of them"""
    db, pool, solo = c["db"], c["pool"], c["solo"]
    runs = []
    for race in c["leg_races"] or [None]:
        walk = RT.walk_of(db, " ".join((c["starter"] if race else []) + steps), race, solo=True,
                          left_out=set(pool) - solo)
        h, _, reached = RT.hours(db, c["f"], walk, start_xp=0.0 if race else c["start_xp"], finish=True)
        runs.append((h, reached))
    return sum(r[0] for r in runs) / len(runs), min(r[1] for r in runs)


def _way(J, c, pi, share) -> list:
    """one levelling way, without the tail and with it: [(hours, level reached, kept, visits, spare, tail, steps)]"""
    kept0, spare0 = c["picks"][pi]
    kept, visits = _trimmed(J, c, kept0, share)
    early = c["early"]
    if early:
        band = lambda q: max(J.Q[q].lvl, c["lvl0"])
        keep = early_keep(J, kept, early[0], c["shared"], band)
        keep -= J.stranded(keep)
        kept, spare0 = keep, (early[1] | {q for q in spare0 if band(q) >= SPLIT_LEVEL}) - keep
        spare0 -= J.stranded(spare0, keep)
        visits = prune(J.run(_begin(c), kept, stop_level=59))
    # measured as the play-through plays it (2026-11-25): solo, the dungeon quests left out and the spare quests
    # fitted in to make up for them, with the quests after the levelling ones (level_tail) and without, the quicker
    # kept (J's minutes and kill XP put back after, so the next way plans the same)
    held = {q: (Q.mins, Q.kxp) for q, Q in J.Q.items()}
    J.share(kept)
    with_spares = fit_spares(J, visits, spare0, c["start_xp"])
    # (the kept quests the journey stopped short of too: it stops at what the planner counts as 60)
    tails = [[], level_tail(J, with_spares, c["lshared"] - spare0, c["solo"], c["home"], spare0)]
    for q, (mn, kx) in held.items():
        J.Q[q].mins, J.Q[q].kxp = mn, kx
    out = []
    for tail in tails:
        way = refine_visits(J, with_spares + tail, _begin(c)) if REFINE else with_spares + tail
        steps = steps_of(way, J.Q, spare=spare0)
        h, reached = _measure(c, steps)
        out.append((h, reached, kept, visits, spare0, tail, steps))
    return out


def _budget() -> int:
    """the worker processes a build may have in all: GF_BUILD_WORKERS, else the cores less two; one in the packaged
    companion (a worker would start the app again)"""
    import sys
    if getattr(sys, "frozen", False):
        return 1
    return max(1, BUILD_WORKERS or (os.cpu_count() or 1) - 2)


def _workers(n_jobs: int) -> int:
    """worker processes for n_jobs jobs: the budget's, at most one a job"""
    return max(1, min(_budget(), n_jobs))


_W = {}   # a worker's Journey and ways (_way_start)


def _main_guarded() -> bool:
    """A worker starts by loading the script that started the build (Windows starts processes afresh): one whose build
    isn't under `if __name__ == "__main__":` would build again in every worker. Such a script's ways go one after the
    other (a script given to python -c, or none, has nothing to load)"""
    import sys
    path = getattr(sys.modules.get("__main__"), "__file__", None)
    if not path:
        return True
    try:
        src = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "__name__ == \"__main__\"" in src or "__name__ == '__main__'" in src


def _settings() -> dict:
    """the planner's settings as they are now (FACTION_SETTINGS put on, an experiment's changes): every module of the
    planner's upper-case names, for a worker to have them too"""
    import pickle
    import sys
    out = {}
    for name, mod in list(sys.modules.items()):
        if not name.startswith("wowgold.") or name.endswith("_data") or mod is None:
            continue
        vals = {}
        for k, v in vars(mod).items():
            if k.isupper() and not callable(v) and not isinstance(v, type(sys)):
                try:
                    pickle.dumps(v)
                except Exception:   # noqa: BLE001  (not a setting a worker needs)
                    continue
                vals[k] = v
        out[name] = vals
    return out


def _way_start(blob: bytes, settings: dict):
    import importlib
    for name, vals in settings.items():
        try:
            mod = importlib.import_module(name)
        except Exception:   # noqa: BLE001
            continue
        for k, v in vals.items():
            setattr(mod, k, v)
    _W["blob"] = blob


def _way_job(job):
    """a way in a worker: from its own copy of the Journey (a worker may build more than one)"""
    import pickle
    return _way(*pickle.loads(_W["blob"]), *job)


def _build_one(db, f, paths, no_group, alts):
    """build's routes for one task, with its ways for the route guard (ALTS) when alts, and the way it chose"""
    global ALTS
    ALTS = {} if alts else None
    try:
        routes = build(db, f, paths, no_group=no_group)
        ways = (ALTS or {}).get((f, no_group)) or []
    finally:
        ALTS = None
    return routes, ways, WAYS_CHOSEN.get(f + (".solo" if no_group else ""))


def _builds_start(blob: bytes, settings: dict, inner: int):
    _way_start(blob, settings)
    global BUILD_WORKERS
    BUILD_WORKERS = inner   # (this build's share of the budget, for its ways)


def _builds_job(task):
    import pickle
    (f, paths, no_group), alts = task
    return _build_one(pickle.loads(_W["blob"]), f, paths, no_group, alts)


def builds(db: dict, tasks, alts: bool = False) -> list:
    """build for each task ((faction, paths, no_group)), [(routes, ways)] in tasks' order: side by side in worker
    processes where it pays, each with its share of the budget for its own ways (guide.build_steps: a side's journey
    and its solo route, both sides; 2026-12-07). Each from its own copy of db, here and in a worker alike (_ways). alts:
    the route guard's ways (ALTS) of each task, the solo routes' too (the guard plays them: routeguard.alternatives)"""
    import pickle
    n = _workers(len(tasks)) if len(db.get("quests") or {}) >= PARALLEL_MIN and _main_guarded() else 1
    blob = pickle.dumps(db, protocol=pickle.HIGHEST_PROTOCOL)
    jobs = [(t, alts) for t in tasks]
    if n <= 1:
        res = [pickle.loads(pickle.dumps(_build_one(pickle.loads(blob), *t, a), protocol=pickle.HIGHEST_PROTOCOL))
               for t, a in jobs]
    else:
        from concurrent.futures import ProcessPoolExecutor
        inner = max(1, _budget() // n)
        with ProcessPoolExecutor(max_workers=n, initializer=_builds_start,
                                 initargs=(blob, _settings(), inner)) as ex:
            res = list(ex.map(_builds_job, jobs))
    out = []
    for (f, _, no_group), (routes, ways, chosen) in zip(tasks, res):
        if chosen is not None:
            WAYS_CHOSEN[f + (".solo" if no_group else "")] = chosen
        out.append((routes, ways))
    return out


def _ways(J, c, jobs) -> list:
    """_way for each job ((pick, trim)), in jobs' order: side by side in worker processes where it pays (_workers)"""
    import pickle
    n = _workers(len(jobs)) if len(J.Q) >= PARALLEL_MIN and _main_guarded() else 1
    # (each way from a copy of the Journey and back as a copy, here too: the same start for each way whatever the number
    # of workers; 2026-12-07, the Alliance's levelling route had one quest's place apart, built one way after the other
    # against side by side. Since then nothing the planner picks goes by the order a set lists its quests in, or by what
    # an earlier way left in its caches: sets are walked in quest or map order where a tie or a sum could go by it, and
    # the camp detours' cache keeps the same walk whichever spots asked first, Journey.detour; tests/test_journey.py)
    blob = pickle.dumps((J, c), protocol=pickle.HIGHEST_PROTOCOL)
    if n <= 1:
        return [pickle.loads(pickle.dumps(_way(*pickle.loads(blob), *job), protocol=pickle.HIGHEST_PROTOCOL))
                for job in jobs]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=n, initializer=_way_start, initargs=(blob, _settings())) as ex:
        return list(ex.map(_way_job, jobs))
