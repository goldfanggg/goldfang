"""The levelling route is replaced only when the new one isn't slower (2026-11-27, the owner: "Yes, only replace the route
if it's not slower"). The journey comes out another way whenever what it's built from changes (the quests, your own
quest times, the prices of then): 2026-11-27 a rebuild for an unrelated change took a Human 7 hours longer to 60 in the
play-through.

So when questdb._cached_steps finds no route for the data of now, the export keeps the route it had (its minutes from
the data of now: guide.plan_minutes) and hands the whole database to this, in the background (the journey takes ~20
minutes, past the hourly run's limit): build the new route, play both through (tools/playthrough.py, each race to 60 on
the levelling path), and keep each faction's new route only if none of its races reaches 60 or 25 later (the other
faction's judged by its own races: 2026-11-28). Either way the route is filed under
the data's key, so the next export takes it as it does any cached route.

Without tools/playthrough.py (the packaged companion: it stays on the owner's PC) there's nothing to judge by: the
route is built at once, as before.

    python -m wowgold.routeguard <pending.pkl> [--no-money]   (started by start(), at most once a day; a log in
                                                     <route_cache>/guard.log; --no-money: played with Mount money
                                                     off, as before 2026-12-16)
"""
from __future__ import annotations

import json
import os
import pickle
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYTHROUGH = ROOT / "tools" / "playthrough.py"
# the races played through: faction, race. Every race (2026-12-17, the owner: "do all races, don't leave it for chance":
# with each side's two, the Horde solo route of 0.29.99's check was taken with a Tauren an hour later to 25, found only
# by playing the other races after)
RACES = (("H", "Orc"), ("H", "Scourge"), ("H", "Tauren"), ("H", "Troll"),
         ("A", "Human"), ("A", "NightElf"), ("A", "Dwarf"), ("A", "Gnome"),
         # (and the Skyborne, Forever's new race on both sides: 2026-12-18, the owner, "yes add skyborne and test all
         # classes"; the play-through's names for it, one a side)
         ("H", "SkyborneH"), ("A", "SkyborneA"))
LOCK_HOURS = 2   # a guard still running after this is taken for dead
# at most one a day (2026-11-27, the owner: "make it run once a day"): your quest times change as you play, so the data's
# key moved every hour and a ~30-minute build ran in the background each time; the route of before is kept meanwhile
EVERY_HOURS = 24
PARALLEL = 8     # play-throughs at once (~1 core and ~90 s each; 8 since every race is played, 2026-12-17)
# the planner's other ways played too, each faction's (2026-12-03, the owner: "mitigate the risk": the guard played only
# its pick, and below its pick the planner's order doesn't follow the play-through's, tools/route_explore.py, so a
# rebuild whose pick is slower could miss a quicker way): up to ALT_PLAY besides its pick, the quickest by its measure
# of each selection first, each played by its own side's two races (4 ways: 16 play-throughs more, ~6 minutes)
ALT_PLAY = 4
# combined routes (2026-12-17, the owner: "yes add the combined routes to the route check"): the kept route to a level,
# then the new route from where it reaches that level, played as alternatives (alt_H_m50, solo_H_m50) by every race of
# the side. The Horde solo route's rebuild was behind the kept one at every band to 50 and 6.6 h ahead at 50-60, where
# the kept one runs out of quests and grinds: the kept route's start and the new route's end. At each of these levels
# (20: 2026-12-23, the first routes planned on Forever's own quest facts. The new solo routes were 12 to 25 h quicker to
# 60 and left out, a race reaching 25 later; the kept start to 20 with them, no race later and 12 to 28 h quicker)
SPLICE_LEVELS = (20, 25, 30, 35, 40, 45, 50, 55)   # (25 to 35: 2026-12-24, from 20 it was 17 h quicker and later to 25)
SPLICE_AHEAD = 30   # hand-ins: a cut is where the median level of the next this many reaches the level
# the solo route (Group quests off: "H.solo") judged on its own, by its own play (Group quests off), and its planner's
# other ways played too (ALT_PLAY of them, "solo_H_0"...): it's kept or taken whatever the levelling route's verdict, and
# the levelling route whatever the solo route's (2026-12-07: the solo route's removal-walk selection was 9-10 h quicker
# to 60 for the Horde and 3 h for the Alliance, and wasn't taken because the levelling route, a route other players
# play, was slower for one race; the solo play was judged as part of each levelling route, and no other solo way played).
# Each route still replaces the one before only when none of its races reaches 25 or 60 later. False: as before, the
# faction's routes taken or kept together, the new route's solo route with every levelling alternative
SOLO_APART = True
# the races played with Mount money on (2026-12-16, the guide review's stage 1: the game's default is Mount money on,
# Common.lua's ns.MountMoney since 2026-12-14, and the guard played every route with it off, so it judged a player few
# are; the same runs as before, so the check takes about as long). False (--no-money): with it off, as before
MONEY = True


def available() -> bool:
    return PLAYTHROUGH.is_file()


def _lock(folder: Path) -> Path:
    return Path(folder) / "guard.lock"


def _last(folder: Path) -> Path:
    return Path(folder) / "guard.last"


def too_soon(folder) -> bool:
    """the last guard finished less than EVERY_HOURS ago"""
    try:
        return time.time() - _last(folder).stat().st_mtime < EVERY_HOURS * 3600
    except OSError:
        return False


def running(folder) -> bool:
    lk = _lock(folder)
    try:
        return lk.is_file() and time.time() - lk.stat().st_mtime < LOCK_HOURS * 3600
    except OSError:
        return False


def start(db: dict) -> bool:
    """Judge db's new route in the background (db["_route_pending"]: what _cached_steps left). False when one is running
    already (the next export after it finishes starts another if the data moved on) or it couldn't start."""
    pend = db.get("_route_pending")
    if not pend or not available():
        return False
    folder = Path(pend["folder"])
    if running(folder) or too_soon(folder):
        return False
    folder.mkdir(parents=True, exist_ok=True)
    pkl = folder / "pending.pkl"
    with open(pkl, "wb") as f:
        pickle.dump(db, f, protocol=pickle.HIGHEST_PROTOCOL)
    _lock(folder).write_text(f"{os.getpid()} {time.time():.0f} starting", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    log = open(folder / "guard.out", "ab")
    kw = {}
    if os.name == "nt":
        # (its own process, low priority, out of the scheduled task's job so it outlives the hourly run)
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x00004000   # DETACHED, NEW_PROCESS_GROUP, BELOW_NORMAL
        try:
            subprocess.Popen([sys.executable, "-m", "wowgold.routeguard", str(pkl)], cwd=str(ROOT), env=env,
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                             creationflags=kw["creationflags"] | 0x01000000)   # CREATE_BREAKAWAY_FROM_JOB
            return True
        except OSError:
            pass   # (a job that doesn't allow breaking away: the plain one)
    try:
        subprocess.Popen([sys.executable, "-m", "wowgold.routeguard", str(pkl)], cwd=str(ROOT), env=env,
                         stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=os.name != "nt", **kw)
        return True
    except OSError:
        _lock(folder).unlink(missing_ok=True)
        return False


# (the play-through's saved settings for a solo player: Group quests off, Guide.lua takes the solo route)
SOLO_LINE = ("\nGoldfangDB = GoldfangDB or {}; GoldfangDB.settings = GoldfangDB.settings or {}; "
             "GoldfangDB.settings.groupQuests = false\n")
TOTAL = re.compile(r"in all ([0-9.]+) h")
AT25 = re.compile(r"\b25: ([0-9.]+)")


def parse(text: str) -> dict:
    """{reached, hours, at25} from a play-through's output"""
    first = text.strip().splitlines()[0] if text.strip() else ""
    # (25's hours from the hours line: the walked-by-level line above it has a "25:" of its own, in thousands of yards)
    hours_line = next((ln for ln in text.splitlines() if "hours by level" in ln), "")
    m, m25 = TOTAL.search(text), AT25.search(hours_line)
    return {"reached": first.startswith("reached level 60"), "hours": float(m.group(1)) if m else None,
            "at25": float(m25.group(1)) if m25 else None}


# 25 a little later for a lot sooner to 60 (2026-12-07, the owner: "yes to both"): a route that reaches 60 at least
# AT25_GAIN hours sooner may reach 25 up to AT25_LEEWAY hours later (the time to 25 moves 0.2-0.9 h with any small
# change; the Horde's solo route was 9-10 h quicker to 60 and the Undead 0.2 h later to 25)
AT25_LEEWAY = 0.25
AT25_GAIN = 5.0


def not_slower(old: dict, new: dict) -> bool:
    """new no later than old to 60 and to 25 (a race old didn't take to 60 doesn't hold new back; 25 up to AT25_LEEWAY
    later when 60 is AT25_GAIN or more sooner). A new play that ran and gave no hours (it crashed) never passes"""
    if new and new.get("hours") is None:
        return False
    if not old.get("reached"):
        return True
    if not new.get("reached") or old.get("hours") is None:
        return False
    if new["hours"] > old["hours"]:
        return False
    if old.get("at25") is None:
        return True
    if new.get("at25") is None:
        return False
    leeway = AT25_LEEWAY if old["hours"] - new["hours"] >= AT25_GAIN else 0.0
    return new["at25"] <= old["at25"] + leeway + 1e-9


def alt_name(fac: str, i: int) -> str:
    return f"alt_{fac}_{i}"


def _ids(tok: str) -> list:
    return [int(x) for x in tok[1:].replace("|", "+").split("+") if x.isdigit()]


def splice_at(steps: str, quests: dict, level: int):
    """the index of the zone token (z) where a route reaches level: the first after which the median level of the next
    SPLICE_AHEAD hand-ins is level or more (the route's own order: a hub's hand-ins at about your level); None if
    never"""
    toks = steps.split()
    turn = [(i, (quests.get(q) or {}).get("lvl") or 0) for i, t in enumerate(toks) if t[0] == "t"
            for q in _ids(t)[:1]]
    k = 0   # (the first hand-in after the zone token)
    for i, t in enumerate(toks):
        while k < len(turn) and turn[k][0] <= i:
            k += 1
        if t[0] != "z":
            continue
        ahead = sorted(lv for _, lv in turn[k:k + SPLICE_AHEAD])
        if len(ahead) >= SPLICE_AHEAD // 2 and ahead[(len(ahead) - 1) // 2] >= level:   # (the lower middle)
            return i
    return None


def splice(old: str, new: str, quests: dict, level: int):
    """old's steps to where it reaches level, then new's from where it does (splice_at), less what old's part already
    did (a quest taken, its objectives, its hand-in: each once). A quest old's part took whose hand-in new's part
    hasn't: old's own steps for it, in old's order with their zones, first. None when either never reaches level or the
    result is old or new"""
    i, j = splice_at(old, quests, level), splice_at(new, quests, level)
    if i is None or j is None:
        return None
    a, b, rest = old.split()[:i], new.split()[j:], old.split()[i:]
    done = {(t[0].replace("p", "a"), q) for t in a if t[0] in "acpt" for q in _ids(t)}
    taken = {q for k, q in done if k == "a"} - {q for k, q in done if k == "t"}

    def keep(t, have):
        if t[0] not in "acpt":
            return t
        ids = [q for q in _ids(t) if (t[0].replace("p", "a"), q) not in have]
        if not ids:
            return None
        return t if len(ids) == len(_ids(t)) else t[0] + "+".join(map(str, ids))
    tail = [x for x in (keep(t, done) for t in b) if x]
    later = {q for t in tail if t[0] == "t" for q in _ids(t)}
    orphan = taken - later
    carry, zone = [], None
    for t in rest:   # (old's steps for what old's part took and new's part never hands in)
        if t[0] == "z":
            zone = t
        elif t[0] in "ct" and any(q in orphan for q in _ids(t)):
            ids = [q for q in _ids(t) if q in orphan]
            if zone and (not carry or zone not in carry[-2:]):
                carry.append(zone)
            carry.append(t if len(ids) == len(_ids(t)) else t[0] + "+".join(map(str, ids)))
    out = " ".join(a + carry + tail)
    return None if out in (old, new) else out


def solo_alt_name(fac: str, i: int) -> str:
    return f"solo_{fac}_{i}"


def races_of(name: str) -> list:
    """the races a file's played with: an alternative way (alt_H_0, solo_H_0) only its own faction's, the rest every
    race"""
    if name.startswith("alt_") or name.startswith("solo_"):
        fac = name.split("_")[1]
        return [race for f, race in RACES if f == fac]
    return [race for _, race in RACES]


def alternatives(ways: list, chosen) -> list:
    """the ways to play besides the planner's pick (chosen: its steps): the quickest by its measure of each selection
    ("pick": the XP margins and the gold selection), then the next quickest, ALT_PLAY at most, each different"""
    seen, out = {chosen}, []
    by_h = sorted(ways, key=lambda w: w["h"])
    firsts = [next(w for w in by_h if w["pick"] == p) for p in sorted({w["pick"] for w in ways})]
    for w in firsts + by_h:
        if len(out) < ALT_PLAY and w["steps"] not in seen:
            seen.add(w["steps"])
            out.append(w)
    return out


def playthrough_argv(race: str, path, money: bool | None = None) -> list:
    """the play-through's command for one race on one Quests.lua: a warrior to 60 on the levelling path, with Mount
    money on unless money (default MONEY) is False (2026-12-16, the guide review's stage 1: the default player)"""
    money = MONEY if money is None else money
    return ([sys.executable, str(PLAYTHROUGH), race, "warrior", "60", "--steps=9000", "--path=levelling",
             f"--data={path}", "--camps", "--field"] + (["--money"] if money else []))


def play(files: dict, out: Path) -> dict:
    """{(name, race): parse()} for each Quests.lua in files ({name: path}), PARALLEL at a time"""
    jobs = [(name, race, path) for name, path in files.items() for race in races_of(name)]
    res, live = {}, []
    flags = 0x00004000 if os.name == "nt" else 0   # BELOW_NORMAL
    while jobs or live:
        while jobs and len(live) < PARALLEL:
            name, race, path = jobs.pop(0)
            f = open(out / f"p_{name}_{race}.txt", "w", encoding="utf-8")
            p = subprocess.Popen(playthrough_argv(race, path), cwd=str(ROOT), stdout=f, stderr=subprocess.STDOUT,
                                 creationflags=flags)
            live.append((name, race, p, f))
        time.sleep(2)
        for item in list(live):
            name, race, p, f = item
            if p.poll() is not None:
                f.close()
                res[(name, race)] = parse((out / f"p_{name}_{race}.txt").read_text(encoding="utf-8", errors="replace"))
                live.remove(item)
    return res


def faction_of(key: str) -> str:
    """a steps key's faction: "H", "H.all", "H.money" -> "H" (guide.ROUTE_KEYS)"""
    return key.split(".", 1)[0]


def pick(old: dict, new: dict, res: dict, alts: dict | None = None) -> tuple[dict, dict]:
    """(steps, {faction: "new" | "old" | "same" | an alternative's name}): each faction judged by its own races
    (2026-11-28, the owner: a slower Alliance rebuild kept the Horde's quicker one out, as the file was taken or kept
    whole). A race plays only its own faction's steps, so the two sides' routes don't touch. alts ({name: steps},
    alt_name's): the planner's other ways, the new route with another levelling route; of the new route and those not
    slower for any race, the quickest (its races' hours added up) is taken"""
    factions = sorted({faction_of(k) for k in (*old, *new)})
    chosen, said = {}, {}
    for fac in factions:
        o = {k: v for k, v in old.items() if faction_of(k) == fac}
        n = {k: v for k, v in new.items() if faction_of(k) == fac}
        races = [race for f, race in RACES if f == fac]

        def solo_ok():   # (the new route's solo play, which every alternative shares, not slower)
            return all(not_slower(res.get(("old_solo", r)) or {}, res.get(("new_solo", r)) or {})
                       for r in races if ("old_solo", r) in res)

        def hours(name):
            return sum((res.get((name, r)) or {}).get("hours") or 0 for r in races)
        if SOLO_APART and races and any(("new_solo", r) in res for r in races):
            use, said[fac], said[fac + ".solo"] = _pick_apart(fac, o, n, res, alts or {}, races, hours)
            chosen.update(use)
            continue
        good = []   # (hours, name, steps)
        if o != n and races and solo_ok() and all(not_slower(res.get(("old", r)) or {}, res.get(("new", r)) or {})
                                                  for r in races):
            good.append((hours("new"), 0, "new", n))
        for name, steps in (alts or {}).items():
            a = {k: v for k, v in steps.items() if faction_of(k) == fac}
            if name.split("_")[1] == fac and a != o and races and solo_ok() and all(
                    not_slower(res.get(("old", r)) or {}, res.get((name, r)) or {}) for r in races):
                good.append((hours(name), 1, name, a))
        if good:
            _, _, name, use = min(good, key=lambda g: g[:2])
            said[fac] = name
        elif o == n:
            said[fac], use = "same", n
        else:   # (slower for one of its races, or a faction no race plays: kept as it was)
            said[fac], use = "old", o
            # (but the Completionist's route, every quest, isn't one for time: the newest has the quests it can place;
            # 2026-12-02, quests the quest data newly places weren't on it while the levelling route was kept)
            for k in n:
                if k.endswith(".all"):
                    use = dict(use)
                    use[k] = n[k]
        chosen.update(use)
    return chosen, said


def solo_of(steps: dict, fac: str):
    """a faction's solo route: its own ("H.solo"), else its levelling route (build_steps files one only where it differs)"""
    return steps.get(fac + ".solo") or steps.get(fac)


def _pick_apart(fac, o, n, res, alts, races, hours):
    """(steps, the levelling route's verdict, the solo route's) for one faction, each route judged on its own
    (SOLO_APART): the levelling route by the grouped play ("old", "new", alt_), the solo route by the solo play
    ("old_solo", "new_solo", solo_); of those no race is slower with, the quickest"""
    def ok(base, name):
        return all(not_slower(res.get((base, r)) or {}, res.get((name, r)) or {}) for r in races)

    def mine(steps):
        return {k: v for k, v in steps.items() if faction_of(k) == fac}
    good = []   # (hours, order, name, steps): the levelling route
    if n.get(fac) != o.get(fac) and ok("old", "new"):
        good.append((hours("new"), 0, "new", n))
    for name, steps in alts.items():
        if name.startswith("alt_") and name.split("_")[1] == fac and steps.get(fac) != o.get(fac) and ok("old", name):
            good.append((hours(name), 1, name, mine(steps)))
    if good:
        _, _, gname, use = min(good, key=lambda g: g[:2])
    else:
        gname, use = ("same" if n.get(fac) == o.get(fac) else "old"), o
    sgood = []   # the solo route
    if solo_of(n, fac) != solo_of(o, fac) and ok("old_solo", "new_solo"):
        sgood.append((hours("new_solo"), 0, "new", solo_of(n, fac)))
    for name, steps in alts.items():
        if (name.startswith("solo_") and name.split("_")[1] == fac and solo_of(steps, fac) != solo_of(o, fac)
                and ok("old_solo", name)):
            sgood.append((hours(name), 1, name, solo_of(steps, fac)))
    if sgood:
        _, _, sname, solo = min(sgood, key=lambda g: g[:2])
    else:
        sname, solo = ("same" if solo_of(n, fac) == solo_of(o, fac) else "old"), solo_of(o, fac)
    use = {k: v for k, v in use.items() if k != fac + ".solo"}
    # (the Completionist's route, every quest, isn't one for time: the newest has the quests it can place; 2026-12-02)
    if fac + ".all" in n:
        use[fac + ".all"] = n[fac + ".all"]
    if solo is not None and solo != use.get(fac):
        use[fac + ".solo"] = solo
    return use, gname, sname


def release_render():
    """the release's own quest data for a set of route steps (wowgold.release.build_quests: estimates, Classic's drop
    rates, no auction prices, nobody's own times): what every player's guide plays a route with. 2026-12-02: the check
    played routes on this PC's data, its own quest times and prices in it, and the guide in the game decides by those;
    the Alliance's new route was 4 h quicker to 60 that way and 5 h slower on the data players get"""
    from .db import connect
    from .paths import discover
    from .pipeline import load_config
    from .release import build_quests
    cfg = load_config(ROOT)
    con = connect(ROOT / cfg["db_path"])
    addons = str(discover(cfg.get("install_dir"), cfg.get("account")).addons)
    return lambda steps: build_quests(con, addons, steps)


def judge(db: dict, render=None) -> dict:
    """Build db's new route, play it and the kept one through, file the one to use. Returns what it decided.
    render(steps) -> a Quests.lua's text to play a route with (release_render: the data players get); else db's"""
    from . import questdb as QD
    from .guide import build_steps
    from . import guide as G
    pend = db.pop("_route_pending")
    folder, key, old = Path(pend["folder"]), pend["key"], pend["old"]
    inner = pend.get("db") or db   # (what the route is built from: its quests are Quests.lua's, the same dicts)
    inner.pop("_route_pending", None)
    t0 = time.time()
    G.ROUTE_ALTS = {}
    try:
        new = build_steps(inner, tuple(pend["factions"]))   # (and each quest's minutes, as filed below)
        ways = G.ROUTE_ALTS or {}
    finally:
        G.ROUTE_ALTS = None
    mins = {str(q): (x.get("est"), x.get("mins"), x.get("kxp")) for q, x in (inner.get("quests") or {}).items()}
    verdict = {"key": key, "built_s": round(time.time() - t0), "money": MONEY}   # (played with Mount money on or off)
    # (an alternative is the new route with another levelling route; only where the faction has a solo route of its
    # own: without one the solo play is the levelling route, and the solo route would change with it)
    alts, alt_info = {}, {}
    for fac, ws in sorted(ways.items()):
        if fac.endswith(".solo"):   # (the solo route's ways: SOLO_APART)
            f = faction_of(fac)
            if SOLO_APART and f in new:
                for i, w in enumerate(alternatives(ws, solo_of(new, f))):
                    alts[solo_alt_name(f, i)] = dict(new, **{fac: w["steps"]})
                    alt_info[solo_alt_name(f, i)] = {k: w[k] for k in ("h", "pick", "trim", "tail")}
        elif fac in new and fac + ".solo" in new:
            for i, w in enumerate(alternatives(ws, new[fac])):
                alts[alt_name(fac, i)] = dict(new, **{fac: w["steps"]})
                alt_info[alt_name(fac, i)] = {k: w[k] for k in ("h", "pick", "trim", "tail")}
    # combined routes: the kept route to SPLICE_LEVELS, the new route after (alt_H_m50, solo_H_m50; the levelling route's
    # only where the faction has a solo route of its own, as the planner's ways above)
    qs = inner.get("quests") or {}
    for fac in sorted(k for k in new if "." not in k):
        pairs = []
        if fac + ".solo" in new and fac in old and old[fac] != new[fac]:
            pairs.append((alt_name, fac, old[fac], new[fac]))
        if SOLO_APART and solo_of(old, fac) and solo_of(old, fac) != solo_of(new, fac):
            pairs.append((solo_alt_name, fac + ".solo", solo_of(old, fac), solo_of(new, fac)))
        for namer, sect, o_s, n_s in pairs:   # (sect, not key: key names the route file)
            seen = set()
            for lv in SPLICE_LEVELS:
                s = splice(o_s, n_s, qs, lv)
                if s and s not in seen:
                    seen.add(s)
                    alts[namer(fac, f"m{lv}")] = dict(new, **{sect: s})
                    alt_info[namer(fac, f"m{lv}")] = {"h": None, "pick": None, "trim": None, "tail": None, "splice": lv}
    if new == old and not alts:
        verdict["result"] = "same route"
        chosen = new
    else:
        work = folder / "guard"
        work.mkdir(exist_ok=True)
        files = {}
        for name, steps in (("old", old), ("new", new)):
            files[name] = work / f"Quests_{name}.lua"
            files[name].write_text(render(steps) if render else QD.render(dict(db, steps=steps), 0), encoding="utf-8")
            # (and played with Group quests off: the solo route, guide.build_steps' "H.solo", or the levelling route
            # where a route has none. 2026-12-01, the owner: "yes do the solo route": a slower solo route isn't taken)
            files[name + "_solo"] = work / f"Quests_{name}_solo.lua"
            files[name + "_solo"].write_text(files[name].read_text(encoding="utf-8") + SOLO_LINE, encoding="utf-8")
        for name, steps in alts.items():
            files[name] = work / f"Quests_{name}.lua"
            files[name].write_text((render(steps) if render else QD.render(dict(db, steps=steps), 0))
                                   + (SOLO_LINE if name.startswith("solo_") else ""), encoding="utf-8")
        res = play(files, work)
        verdict["races"] = {race: {k: res.get((k, race)) for k in ("old", "new", "old_solo", "new_solo", *alts)
                                   if (k, race) in res} for _, race in RACES}
        verdict["alternatives"] = alt_info
        chosen, verdict["factions"] = pick(old, new, res, alts)
        took = [f for f, v in verdict["factions"].items() if v not in ("old", "same")]
        verdict["result"] = ("new route: no race slower" if len(took) == len(verdict["factions"]) else
                             f"new route for {', '.join(took)}; kept the rest: slower for a race" if took else
                             "kept the route: the new one is slower for a race")
        for fac, v in sorted(verdict["factions"].items()):
            if (v.startswith("alt_") or v.startswith("solo_")) and alt_info[v].get("splice"):
                verdict["result"] += f"; {fac}: the kept route to {alt_info[v]['splice']}, then the new one"
            elif v.startswith("alt_") or v.startswith("solo_"):
                w = alt_info[v]
                verdict["result"] += (f"; {fac}: another of the planner's ways (selection {w['pick']}, trim {w['trim']}, "
                                      f"{'with' if w['tail'] else 'without'} the tail; {w['h']:.1f} h by its measure)")
    from . import journey as JY
    QD.write_route(folder, key, {"steps": chosen, "mins": mins, "guard": verdict, "jv": JY.VERSION})
    return verdict


def main(argv) -> int:
    global MONEY
    if "--no-money" in argv:   # (Mount money off, as the guard played before 2026-12-16)
        MONEY = False
    pkl = Path(next(a for a in argv if not a.startswith("--")))
    folder = pkl.parent
    lk = _lock(folder)
    lk.write_text(f"{os.getpid()} {time.time():.0f} judging", encoding="utf-8")
    try:
        with open(pkl, "rb") as f:
            db = pickle.load(f)
        v = judge(db, release_render())
        line = time.strftime("%Y-%m-%d %H:%M") + " " + json.dumps(v)
    except Exception as e:  # noqa: BLE001  (logged; the kept route stays in use)
        line = time.strftime("%Y-%m-%d %H:%M") + f" failed: {type(e).__name__}: {e}"
    finally:
        lk.unlink(missing_ok=True)
        pkl.unlink(missing_ok=True)
        _last(folder).write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")   # (EVERY_HOURS from now)
    with open(folder / "guard.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
