"""Replay your real state (2026-12-06, the owner: "is there a way we can pre-emptively do something to detect that it will
stutter?" -> "yes do all three"). The speed check (tools/speedcheck.py) missed a 13 ms spike that real play had: its
characters carried no quest items. So at logout the addon keeps a small picture of each character's real state in
GoldfangDB.replay (addon/Goldfang/Replay.lua: the quest log with its objectives' counts, the bags with their quest items
and usable items, the settings that change what runs, level, zone, map and spot), and the speed check plays the newest
few in the test client (wowgold.dryrun) as characters of their own, so whatever real play has gets measured.

    scenarios(sv)        {label: run kwargs} for the newest REPLAY_MAX snapshots in the saved data
    scenario(snap)       (label, run kwargs) for one snapshot (a dict, as the saved file has it)
    play_of(snap)        the snapshot as a character's state, dryrun.run(play=...): the one way a character's state
                         reaches the test client (dryrun.PLAY_STATE; dryrun.PLAY_SETUP sets the client up from it)

The snapshot comes from the saved file, written by the game: it's read here into plain values (each checked), and
reaches the test client as data (Lua tables made from Python values), never pasted into Lua source, and each value's
type is checked there too (2026-11-29, the security pass).
Read-only on the game: the saved file is only read (the dry run plays a copy of it)."""
from __future__ import annotations

import re
from pathlib import Path

REPLAY_MAX = 2   # the newest snapshots played (each adds a character to the speed check's run)

# the game's race file names (UnitRace's second answer) -> the dry run's races (dryrun.RACES)
RACE_OF_FILE = {"Orc": "Orc", "Scourge": "Undead", "Undead": "Undead", "Tauren": "Tauren", "Troll": "Troll",
                "Human": "Human", "Dwarf": "Dwarf", "NightElf": "Night Elf", "Gnome": "Gnome"}


def _rows(x) -> list:
    """a Lua array as the parser gives it (a list, or a dict keyed 1..n)"""
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        return [x[k] for k in sorted(k for k in x if isinstance(k, int))]
    return []


def snapshots(sv: Path | None, n: int = REPLAY_MAX) -> list[dict]:
    """the newest n snapshots in the saved data (each with its "key", the character's), newest first"""
    if not sv or not Path(sv).is_file():
        return []
    from .luasv import load_savedvariables
    try:
        db = (load_savedvariables(sv) or {}).get("GoldfangDB") or {}
    except Exception:  # noqa: BLE001  (a file the game was writing: no replays this time)
        return []
    out = []
    for key, s in (db.get("replay") or {}).items():
        if isinstance(s, dict) and isinstance(s.get("t"), (int, float)) and isinstance(key, str):
            out.append(dict(s, key=key))
    out.sort(key=lambda s: -s["t"])
    return out[:n]


def _quest(line) -> dict | None:
    """a log line as the addon saves it, "id;flag;level;title;have/need/done:type:text;..." (flag: 1 done, -1 failed),
    as a play log entry (dryrun.PLAY_LOG); None for one that isn't"""
    if not isinstance(line, str):
        return None
    q = line.split(";")
    if not q[0].isdigit():
        return None
    flag = int(q[1]) if len(q) > 1 and q[1].lstrip("-").isdigit() else 0
    e = {"id": int(q[0]), "done": flag == 1, "failed": flag == -1, "objectives": []}
    if len(q) > 2 and q[2].isdigit():
        e["level"] = int(q[2])
    if len(q) > 3 and q[3]:
        e["title"] = q[3]
    for part in q[4:]:
        m = _OBJECTIVE.match(part)
        if m:
            have, need, done, kind, text = m.groups()
            o = {"done": done == "1", "type": kind or "monster", "text": text}
            if have:
                o["have"] = int(have)
            if need:
                o["need"] = int(need)
            e["objectives"].append(o)
    return e


_OBJECTIVE = re.compile(r"^(\d*)/(\d*)/(\d):([^:]*):(.*)$", re.S)


def _bags(s) -> tuple[dict, dict, dict]:
    """the bags as the addon saves them, "id:count:flags,..." (flags: 1 a quest item, 2 it has a use): ({item: count},
    {quest item: True}, {usable item: True})"""
    bags, quest, usable = {}, {}, {}
    for b in (s if isinstance(s, str) else "").split(","):
        p = b.split(":")
        if len(p) == 3 and all(x.isdigit() for x in p):
            i, n, f = (int(x) for x in p)
            bags[i] = n
            if f % 2 == 1:
                quest[i] = True
            if f >= 2:
                usable[i] = True
    return bags, quest, usable


def play_of(snap: dict) -> dict:
    """a snapshot as the character's state for the test client (dryrun.run(play=...), dryrun.PLAY_STATE): its log with
    each quest's progress, its bags with their quest and usable items, the free slots, map and spot, the log's size,
    its settings, route, Mount money, planned dungeon (none: none, not the dry run's own pick) and group answers"""
    from . import dryrun as D
    log = [e for e in (_quest(x) for x in _rows(snap.get("log"))) if e]
    bags, quest, usable = _bags(snap.get("bags"))
    num = D._num
    s = snap.get("set")
    group = snap.get("group") if isinstance(snap.get("group"), dict) else {}
    more = {"questItems": quest, "usable": usable,
            "free": num(snap.get("free")), "map": num(snap.get("map")), "cap": num(snap.get("cap")),
            "path": snap.get("path") if isinstance(snap.get("path"), str) else None,
            "money": snap.get("money") if isinstance(snap.get("money"), bool) else None,
            "dungeon": num(snap.get("dungeon")) or False,
            "dungeonLeft": [int(i) for i in (snap.get("dungeonLeft") or []) if num(i)] or None,   # (runs over, hand-ins left)
            "group": {q: v for q, v in group.items() if isinstance(q, int) and isinstance(v, str)}}
    if num(snap.get("x")) is not None and num(snap.get("y")) is not None:
        more["x"], more["y"] = snap["x"], snap["y"]
    return D.play_state(log=log, bags=bags, settings=s if isinstance(s, dict) else {}, **more)


def scenario(snap: dict) -> tuple[str, dict]:
    """(label, dryrun.run kwargs) for a snapshot: the character, its level, race and zone, and its state (play=, the
    log, bags, settings, spot and choices) for the test client to be set up from and the camp and the run-around to
    play"""
    key = str(snap.get("key") or "")
    name = key.rsplit(" - ", 1)[0].strip()
    char = tuple(name.split(" ", 1)) if " " in name else (name or "Tarn", "")
    race = RACE_OF_FILE.get(str(snap.get("race") or ""), "Orc")
    level = snap.get("level")
    level = int(level) if isinstance(level, (int, float)) and 1 <= level <= 60 else 30
    zone = snap.get("zone") if isinstance(snap.get("zone"), str) and snap.get("zone") else "Thousand Needles"
    play = play_of(snap)
    kw = {"char": char, "zone": zone, "level": level, "race": race, "play": play}
    n, qi = len(play.get("log", [])), sum(1 for i in play["questItems"] if play["bags"].get(i))
    label = f"your {race}, level {level}, {zone}: {n} quests, {qi} quest items (saved at logout)"
    return label, kw


def scenarios(sv: Path | None, n: int = REPLAY_MAX) -> dict[str, dict]:
    """{label: run kwargs} for the newest n snapshots in the saved data (none: {})"""
    out = {}
    for snap in snapshots(sv, n):
        label, kw = scenario(snap)
        while label in out:   # (two alike: told apart)
            label += " +"
        out[label] = kw
    return out
