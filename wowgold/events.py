"""World events (Details > Events, 2026-11-22, the owner on event quests: "listed as separate guides that you can select
that opens a new tab, something similar maybe? also open to suggestion").

Event quests (Winter Veil, Hallow's End, the Lunar Festival's elders, the Darkmoon Faire...) only open while their event
is on, so they're left out of the Quests tab's lists and the levelling guide; each event gets its own guide instead,
which you pick in Details > Events (or /gf event <name>) and the guide then takes you through.

Which event a quest belongs to, in order:
  1. the Classic data's (classicdb.classic_quest_events): the event's own quest list, or its giver stands only while
     the event is on;
  2. a few by id (KNOWN), and the quest data's category for a few events (Questie files the Lunar Festival,
     Midsummer, the Darkmoon Faire and the war effort under their own; the rest share "Seasonal" or "Special");
  3. for a quest in one of those categories still without one, another quest's of the same name (Forever's own copies
     of the Winter Veil quests; each innkeeper's Hallow's End treat), else a quest it chains with.
When an event runs is Classic's usual dates (not checked against Forever's calendar: the game's own calendar says so
when it can, Events.lua)."""
from __future__ import annotations

# (id, name, usually, (from mmdd, to mmdd) or None, the game calendar's name for it (lowercase, a part of it),
#  Classic event names (prefixes), quest categories)
EVENTS = (
    (1, "Lunar Festival", "late January or February, about three weeks", None, "lunar festival", ("Lunar Festival",), (-366,)),
    (2, "Love is in the Air", "around February 14", (210, 216), "love is in the air", ("Love is in the Air",), ()),
    (3, "Noblegarden", "Easter week", None, "noblegarden", ("Noblegarden",), ()),
    (4, "Children's Week", "the first week of May", (501, 508), "children's week", ("Children's Week",), ()),
    (5, "Midsummer Fire Festival", "June 21 to July 5", (621, 705), "midsummer", ("Midsummer",), (-369,)),
    (6, "Harvest Festival", "late September, a week", (927, 1004), "harvest festival", ("Harvest Festival",), ()),
    (7, "Hallow's End", "October 18 to November 1", (1018, 1101), "hallow's end", ("Hallow's End",), ()),
    (8, "Feast of Winter Veil", "December 15 to January 2", (1215, 102), "winter veil",
     ("Feast of Winter Veil", "Winter Veil", "New Year"), ()),
    (9, "Darkmoon Faire", "a week each month, in Elwynn Forest or Mulgore", None, "darkmoon faire", ("Darkmoon Faire",), (-364,)),
    (10, "Stranglethorn Fishing Extravaganza", "Sundays, 2 to 4 pm", None, "fishing extravaganza", ("Fishing Extravaganza",), ()),
    (11, "Scourge Invasion", "when the realm opens it", None, "scourge invasion", ("Scourge Invasion",), ()),
    (12, "Ahn'Qiraj War Effort", "when the realm opens Ahn'Qiraj", None, "ahn'qiraj", ("AQ War Effort",), (-365,)),
)
# Hallow's End's innkeeper treats (an emote for a candy: Chicken Clucking for a Mint, Dancing for Marzipan, Incoming
# Gumdrop), Seasonal in the quest data and on no Classic event list; Flexing for Nougat is on it
KNOWN = {8353: 7, 8354: 7, 8355: 7, 8357: 7, 8358: 7, 8360: 7}
# the categories event quests are filed under (Seasonal, Special and the events' own): steps 2 and 3 only look at these
EVENT_SORTS = {-22, -284} | {s for e in EVENTS for s in e[6]}


def of_classic(name: str) -> int | None:
    """The event id for a Classic event name ("AQ War Effort Phase 1 Item collection" -> 12), or None (the day/night
    cycle, the Edge of Madness bosses and the like aren't events with quests of their own)."""
    for eid, *_, prefixes, _sorts in EVENTS:
        if any(name.startswith(p) for p in prefixes):
            return eid
    return None


def classify(quests: dict, classic: dict) -> dict:
    """{quest id: event id}. quests: questdb's {id: {name, zone, pre, pre1, next}}; classic: {quest id: {Classic event
    names}} (classicdb.classic_quest_events)."""
    by_sort = {s: e[0] for e in EVENTS for s in e[6]}
    out = {}
    for q, x in quests.items():
        ids = sorted({i for i in (of_classic(n) for n in classic.get(q, ())) if i})
        if ids:
            out[q] = ids[0]
        elif q in KNOWN:
            out[q] = KNOWN[q]
        elif x.get("zone") in by_sort:
            out[q] = by_sort[x["zone"]]
    left = {q for q, x in quests.items() if q not in out and x.get("zone") in EVENT_SORTS}
    before = {}
    for p, y in quests.items():
        if y.get("next"):
            before.setdefault(y["next"], []).append(p)
    changed = True
    while left and changed:
        changed = False
        names = {}
        for q, e in out.items():
            names.setdefault(quests[q].get("name"), e)
        for q in sorted(left):
            x = quests[q]
            links = list(x.get("pre") or []) + list(x.get("pre1") or []) + ([x["next"]] if x.get("next") else [])
            links += before.get(q, [])   # (a quest it comes after)
            e = names.get(x.get("name")) or next((out[p] for p in links if p in out), None)
            if e:
                out[q] = e
                left.discard(q)
                changed = True
    return out


def table() -> dict:
    """{id: (name, usually, window, calendar name)} for Quests.lua."""
    return {e[0]: (e[1], e[2], e[3], e[4]) for e in EVENTS}
