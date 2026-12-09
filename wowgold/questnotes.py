"""Quest notes: what a quest needs that its objectives don't say, worked out from the Classic server's own rules (cmangos
classic-db, GPLv3, the dump Goldfang already ships; CREDITS.md), in Goldfang's own words.

2026-12-01, the play session: "Loot Verog's Head" sent the owner to Verog, who isn't there until you kill Kolkar near
the command tent (each kill: a 1 in 20 chance to bring him). The owner: "can you pull notes like this for other quests?"
and "there must be freely available information about things like this". The server's database is: its scripts say
who summons whom and when, which quests are timed, which are escorts, and which quest items come from objects.

    derive(data, cols) -> {quest: [note, ...]}   (data, cols: classicdb._read of NOTE_TABLES)

Kinds of note, each one sentence:
  * a target (or the mob a quest item drops from) that has no spawn of its own and is summoned by a script: what
    starts the script (killing some mobs, with the chance; using an object; taking the quest; an item);
  * timed quests: the minutes;
  * escorts: the quest giver walks a route once you take it;
  * a quest item that comes only from objects, not from mobs.
Hand-written ones (EXTRA) add to these where the data can't say it.
"""
from __future__ import annotations

SCRIPT_TABLES = ("dbscripts_on_relay", "dbscripts_on_event", "dbscripts_on_quest_start", "dbscripts_on_go_template_use",
                 "dbscripts_on_go_use", "dbscripts_on_creature_death", "dbscripts_on_spell")
NOTE_TABLES = ("quest_template", "creature_template", "creature", "creature_spawn_entry", "spawn_group", "spawn_group_spawn",
               "spawn_group_entry", "creature_ai_scripts",
               "creature_loot_template", "gameobject_loot_template", "gameobject_template", "gameobject",
               "item_template", "script_waypoint", "creature_questrelation", *SCRIPT_TABLES)
SUMMON = "10"                       # dbscripts: summon a creature (datalong = its entry)
AI_RELAY, AI_SUMMON = "53", "12"    # EventAI actions: start a relay script; summon a creature
AI_DEATH = "6"                      # EventAI event: the creature died
QUEST_ITEM_CLASS = "12"             # item_template class: a quest item
MAX_OBJECTS = 3                     # an item from more kinds of object than this: too general to be a note

# notes the data can't give (quest -> note), in Goldfang's own words
EXTRA: dict[int, str] = {}


def _rows(data, cols, table):
    cs = cols.get(table) or []
    return [dict(zip(cs, r)) for r in data.get(table) or []]


def _int(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def _list(names: list, conj: str = "or") -> str:
    names = sorted(set(names))
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + f" {conj} " + names[-1]


def _same(a: str, b: str) -> bool:
    """two names for one thing ("Mudsnout Blossoms" and "Mudsnout Blossom", "Bingles' X" and "Bingles's X")"""
    norm = lambda s: "".join(ch for ch in s.lower().replace("'s", "").rstrip("s") if ch.isalnum())
    return norm(a) == norm(b)


def summon_objects(data: dict, cols: dict) -> dict[int, list[int]]:
    """{npc: [object entries]} for a creature with no spawn of its own that using an object summons (the server's
    dbscripts_on_go_template_use by the object's entry, dbscripts_on_go_use by one spawn of it). 2026-12-08 in game, the
    owner at Earthen Arise: "Kill Goggeroc" while Goggeroc comes only from the Resonite Cask: "needed to click the stone
    and spawn goggeroc". The guide's step says use the object, and points at it"""
    from .classicdb import spawn_entries
    spawned = {e for es in spawn_entries(data, cols).values() for e, _ in es}
    go_of_guid = {_int(d["guid"]): _int(d["id"]) for d in _rows(data, cols, "gameobject") if d.get("guid") and d.get("id")}
    out: dict[int, set] = {}
    for table in ("dbscripts_on_go_template_use", "dbscripts_on_go_use"):
        for d in _rows(data, cols, table):
            if d.get("command") != SUMMON:
                continue
            npc, sid = _int(d["datalong"]), _int(d["id"])
            go = sid if table == "dbscripts_on_go_template_use" else go_of_guid.get(sid)
            if npc and go and npc not in spawned:
                out.setdefault(npc, set()).add(go)
    return {n: sorted(g) for n, g in out.items()}

def derive(data: dict, cols: dict) -> dict[int, list[str]]:
    npc_name = {_int(d["Entry"]): d["Name"] for d in _rows(data, cols, "creature_template")}
    go_name = {_int(d["entry"]): d["name"] for d in _rows(data, cols, "gameobject_template")}
    item_name = {_int(d["entry"]): d["name"] for d in _rows(data, cols, "item_template")}
    quest_item = {_int(d["entry"]) for d in _rows(data, cols, "item_template") if d.get("class") == QUEST_ITEM_CLASS}
    # (every creature the game spawns somewhere: an id 0 spawn's picks too, creature_spawn_entry's and its spawn group's)
    from .classicdb import spawn_entries
    spawned = {e for es in spawn_entries(data, cols).values() for e, _ in es}

    # who summons whom: {summoned npc: [how]}, how = ("kill", [npcs], chance) | ("object", name) | ("quest", quest) |
    # ("event", None)
    relay_starts = {}   # relay script id -> [(npc, event type, chance)]
    how: dict[int, list] = {}
    for d in _rows(data, cols, "creature_ai_scripts"):
        for a in ("action1", "action2", "action3"):
            kind, p1 = d.get(a + "_type"), _int(d.get(a + "_param1"))
            if kind == AI_RELAY:
                relay_starts.setdefault(p1, []).append((_int(d["creature_id"]), d["event_type"], _int(d["event_chance"]) or 100))
            elif kind == AI_SUMMON and d["event_type"] == AI_DEATH:
                how.setdefault(p1, []).append(("kill", [_int(d["creature_id"])], _int(d["event_chance"]) or 100))
    for table in SCRIPT_TABLES:
        for d in _rows(data, cols, table):
            if d.get("command") != SUMMON:
                continue
            npc, sid = _int(d["datalong"]), _int(d["id"])
            if table == "dbscripts_on_relay":
                kills = [(n, ch) for n, ev, ch in relay_starts.get(sid, []) if ev == AI_DEATH]
                if kills:
                    how.setdefault(npc, []).append(("kill", [n for n, _ in kills], min(ch for _, ch in kills)))
            elif table in ("dbscripts_on_go_template_use", "dbscripts_on_go_use"):
                how.setdefault(npc, []).append(("object", go_name.get(sid)))
            elif table == "dbscripts_on_quest_start":
                how.setdefault(npc, []).append(("quest", sid))
            elif table in ("dbscripts_on_event", "dbscripts_on_spell"):
                how.setdefault(npc, []).append(("event", None))

    def appears(npc: int, quest: dict) -> str | None:
        """a sentence on how a summoned-only npc comes, or None if it has a spawn of its own or nothing summons it"""
        if npc in spawned or npc not in how:
            return None
        name = npc_name.get(npc) or "It"
        ways = how[npc]
        kills = [w for w in ways if w[0] == "kill"]
        if kills:
            mobs = sorted({npc_name.get(m, "") for w in kills for m in w[1]} - {""})
            ch = min(w[2] for w in kills)
            odds = "" if ch >= 100 else f": about 1 kill in {max(2, round(100 / ch))} does it"
            return f"{name} only appears when you kill {_list(mobs)} nearby{odds}."
        objs = sorted({w[1] for w in ways if w[0] == "object" and w[1]})
        if objs:
            return f"{name} only appears when you use the {_list(objs)}."
        if any(w[0] == "quest" for w in ways):
            return f"{name} appears once you take the quest."
        src = _int(quest.get("SrcItemId"))
        if src and item_name.get(src):
            return f"{name} only appears when you use the {item_name[src]} at the spot."
        return f"{name} isn't always there: something at the spot brings them (the quest text says what)."

    droppers: dict[int, set] = {}
    for d in _rows(data, cols, "creature_loot_template"):
        if _int(d["ChanceOrQuestChance"]) != 0 or _int(d["mincountOrRef"]) > 0:
            droppers.setdefault(_int(d["item"]), set()).add(_int(d["entry"]))
    go_loot = {_int(d["entry"]) for d in _rows(data, cols, "gameobject_loot_template")}
    from_objects: dict[int, set] = {}
    obj_loot_id = {}
    for d in _rows(data, cols, "gameobject_template"):
        if d.get("type") in ("3", "25"):   # chest / fishing hole: data1 is its loot id
            obj_loot_id.setdefault(_int(d.get("data1")), []).append(_int(d["entry"]))
    for d in _rows(data, cols, "gameobject_loot_template"):
        for go in obj_loot_id.get(_int(d["entry"]), []):
            from_objects.setdefault(_int(d["item"]), set()).add(go)
    escorts = {_int(d["Entry"]) for d in _rows(data, cols, "script_waypoint")}
    givers: dict[int, list] = {}
    for d in _rows(data, cols, "creature_questrelation"):
        givers.setdefault(_int(d["quest"]), []).append(_int(d["id"]))

    out: dict[int, list[str]] = {}
    for q in _rows(data, cols, "quest_template"):
        qid = _int(q["entry"])
        notes = []
        by_objects: dict[tuple, list] = {}   # (objects) -> quest items from them, for one note each
        for i in range(1, 5):
            target = _int(q.get(f"ReqCreatureOrGOId{i}"))
            if target > 0:
                s = appears(target, q)
                if s:
                    notes.append(s)
            item = _int(q.get(f"ReqItemId{i}"))
            if item:
                srcs = droppers.get(item, set())
                ways = [appears(n, q) for n in srcs]
                if srcs and all(ways):
                    notes += [w for w in ways if w not in notes]
                elif not srcs and from_objects.get(item) and go_loot and item in quest_item:
                    # (a quest item only, from objects not named like it and not too many kinds: "Stolen Silver comes
                    # from Stolen Silver" says nothing, and a bar or crystal you can buy or smelt isn't "from chests")
                    objs = tuple(sorted({go_name.get(g, "") for g in from_objects[item]} - {""}))
                    if objs and len(objs) <= MAX_OBJECTS and not any(_same(item_name.get(item, ""), o) for o in objs):
                        by_objects.setdefault(objs, []).append(item_name.get(item, "The item"))
        for objs, items in by_objects.items():
            notes.append(f"{_list(items, 'and')} {'comes' if len(items) == 1 else 'come'} from {_list(list(objs))}, not from mobs.")
        mins = _int(q.get("LimitTime"))
        if mins:
            m = max(1, round(mins / 60))
            notes.append(f"Timed: {m} minute{'' if m == 1 else 's'} from when you take it.")
        escort = [g for g in givers.get(qid, []) if g in escorts]
        if escort:
            notes.append(f"An escort: {npc_name.get(escort[0], 'the quest giver')} sets off when you take it. Stay close "
                         "and keep them alive.")
        if qid in EXTRA:
            notes.append(EXTRA[qid])
        seen = []
        for n in notes:
            if n not in seen:
                seen.append(n)
        if seen:
            out[qid] = seen
    return out
