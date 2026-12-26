"""The shared database, client side (release plan section 4, 2026-11-15): what your game recorded, uploaded (opt-in) to
the Goldfang server, which combines everyone's and publishes data files back. Combined data is published under
CC BY 4.0 (the owner's choice).

    python -m wowgold.share preview     # what an upload would hold, without sending anything
    python -m wowgold.share upload      # send it (only with share.enabled = true in wowgold.toml)
    python -m wowgold.share download    # fetch the published file for your region

What goes up (from Goldfang's own logs; no character names, no Battle.net API data, times coarsened):
  scans   - your AH price scans: hour, item, cheapest unit price, quantity listed (with your house id)
  sales   - how your auctions ended: day, item, unit price, sold / expired / cancelled
  quests  - quest, money, XP, and the level you were (a 5-level band)
  kills   - mobs you looted: npc, corpses, and the items and counts they dropped
  nodes   - gathering: zone, item, count
  rates   - time out in the world per zone, level band and kind (field / dungeon): hours, gold, XP; since 2026-12-07
            also the rested XP used (and the XP of the minutes that recorded it) and the group's size (and in an
            instance how many were in it with you) times the hours, over the hours that recorded it
  crowd   - per zone and hour of day: mobs seen, tagged by others, players near
  learned - what Goldfang learned from your play (2026-11-22): the ~25-yard squares walked between per map (counts, no
            times or order), the ways out of caves and buildings, where mobs were looted and NPCs and objects stood
            (half a percent of the map), minutes per quest, skips and stalls
  pace    - kill pace (2026-11-28): per class and 5-level band, how many kills and the mean and median seconds from one
            corpse looted to the next (wowgold.killpace; no times, no names)
  week    - "How you compare" (2026-11-30): per character with half an hour+ out in the world in the last 7 days, its
            5-level band, the gold earned out in the world (week_stats) and the hours; the server publishes each band's
            spread (compare) and Goldfang shows where you are in it
  slow    - Goldfang's slow moments (2026-12-06, under error reports): its own work over 5 ms at a time, as the game
            lists them: version, what it was, the worst ms, how many times, and at the worst the 5-level band, zone, in a
            fight, the guide step's kind, quests in the log and quest items (wowgold.slowspots.share_rows; no times or
            names). For the Goldfang team (the server's --slow), never published
Apart from sharing, the opt-in leaderboards (send_board, 2026-11-30): only the characters you turned on in game, each as
an id made from the install id and the character (no name or realm), the display name you chose, level, the week's
gold earned out in the world and hours, and the bounty streak. Its own consent: sent whether sharing is on or not.
Each kind is under one of the settings in PARTS (2026-11-28, the owner: "a few sharing settings ... behind a share all
toggle": a player may share levelling data but not how they make gold); each is on unless you turn it off, and none is
sent with "Share my game data" off. A kind turned off isn't sent later when it's turned on: only what's new from then.
Each install has a random id (data/share.json); that and your house id are the only identifiers.
"""
from __future__ import annotations

import gzip
import base64
import bisect
import functools
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import net
from .paths import project_root

VERSION = 1
LEVEL_BAND = 5
DEFAULT_SERVER = "https://share.goldfang.gg"   # the Goldfang server (server/deploy); a local test one is http://127.0.0.1:8787
MAX_BUNDLE = 4_000_000                        # bytes, gzipped (the server's cap is 5 MB)

# what you can share, each its own setting under "Share my game data" ([share] in wowgold.toml: prices = false ...):
# the setting, its words, and the upload's kinds under it
PARTS = {
    "prices": ("Auction prices you scan", ("scans",)),
    "sales": ("How your auctions sold (sold, expired, canceled; prices to 3 figures)", ("sales",)),
    "levelling": ("Leveling: quest rewards and times, time and XP per zone, kill pace, routes you walked",
                  ("quests", "rates", "pace", "paths", "doors", "mobs", "places", "questtimes")),
    "loot": ("Drops and gathering: what mobs dropped, what nodes gave, and what an hour out in the world earns",
             ("kills", "drops", "nodes", "week")),
    "errors": ("Goldfang's error reports and slow moments (names and folders taken out)", ("errors", "slow")),
}


def parts_on(sh: dict | None) -> set:
    """the PARTS on in a [share] table: each on unless it says false"""
    sh = sh or {}
    return {k for k in PARTS if sh.get(k, True) is not False}


def kinds_of(parts) -> set:
    return {kind for k in parts for kind in PARTS[k][1]}


def _state_path(root: Path) -> Path:
    return root / "data" / "share.json"


# the install's token, kept encrypted on Windows with DPAPI (for this Windows user only: a copy of share.json taken off the
# PC, or read by another user, doesn't give it). 2026-12-02, the security review: the token is also the key to your
# dashboard login now, and it was kept as plain text. Elsewhere (tests on another system), as it was
def _dpapi(data: bytes, protect: bool) -> bytes | None:
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out))   # (CRYPTPROTECT_UI_FORBIDDEN)
    if not ok:
        return None
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def state(root: Path | None = None) -> dict:
    """{install, token, last: {part: last time sent}}; a new random install id the first time."""
    p = _state_path(root or project_root())
    s = {}
    for _ in range(3):
        try:
            s = net.read_dict(p)
            break
        except FileNotFoundError:
            break
        except (OSError, ValueError):   # (2026-12-05, the review: read while being written; files are swapped in whole
            time.sleep(0.2)             # now, and one being swapped in can be locked for a moment)
    if not s.get("install"):
        s = {"install": secrets.token_hex(12), "token": None, "last": {}}
        save_state(s, root)
    if s.get("token_dp"):   # (kept encrypted: opened for this run)
        try:
            plain = _dpapi(base64.b64decode(s["token_dp"]), protect=False)
        except (ValueError, OSError):
            plain = None
        s["token"] = plain.decode() if plain else None   # (another user's or PC's: none, registered afresh)
    elif s.get("token") and os.name == "nt":   # (a plain one from before: encrypted from now on)
        save_state(s, root)
    s.pop("token_dp", None)
    return s


def save_state(s: dict, root: Path | None = None) -> None:
    p = _state_path(root or project_root())
    p.parent.mkdir(parents=True, exist_ok=True)
    out = {k: v for k, v in s.items() if k != "token_dp"}
    token = out.get("token")
    if token:
        sealed = _dpapi(token.encode(), protect=True)
        if sealed:
            out.pop("token")
            out["token_dp"] = base64.b64encode(sealed).decode()
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    os.replace(tmp, p)   # (whole or not at all: a read never sees it half written)


def _band(level) -> int | None:
    return int(level) // LEVEL_BAND * LEVEL_BAND if level else None


def _level_at(con):
    """f(character, t) -> level then (character_xp observations)."""
    obs = {}
    for c, t, lv in con.execute("SELECT character, observed_at, level FROM character_xp WHERE level IS NOT NULL ORDER BY observed_at"):
        obs.setdefault(c, []).append((t, lv))
    # (and the levels its sessions say, start and end: 2026-12-23)
    try:
        own = con.execute("SELECT character, start, level, stop, stop_level FROM addon_sessions ORDER BY start").fetchall()
    except Exception:  # noqa: BLE001  (a database from before them)
        own = []
    for c, a, lv, z, lv2 in own:   # (a session cut off can end on a wrong, lower level)
        obs.setdefault(c, []).extend((t, v) for t, v in ((a, lv), (z, lv2 if (lv2 or 0) >= (lv or 0) else None)) if t and v)
    for xs in obs.values():
        xs.sort()
    times = {c: [t for t, _ in xs] for c, xs in obs.items()}

    def at(c, t):
        xs = obs.get(c)
        return xs[max(bisect.bisect_right(times[c], t) - 1, 0)][1] if xs else None   # (before the first: the first)
    return at


LEARNED_KINDS = ("paths", "doors", "mobs", "places", "questtimes")
MAX_SHARED_SCANS = 100_000  # scanned prices in an upload, the newest (the server takes 200,000 rows and 8 MB unpacked)
MAX_SHARED_PATHS = 20_000   # walked stretches shared, the most walked (the server's MAX_INSTALL_PATHS)


def learned_hash(b: dict) -> str:
    """the learned kinds' fingerprint: sent again only when it changes"""
    import hashlib
    return hashlib.sha1(json.dumps([b.get(k) or [] for k in LEARNED_KINDS], separators=(",", ":")).encode()).hexdigest()


def bundle(con, last: dict | None = None, now: int | None = None, parts=None, sent_learned: str | None = None) -> dict:
    """The upload: everything recorded since `last` (per part), coarsened and without names; only the kinds of `parts`
    (PARTS' keys; all of them when None). What Goldfang learned is the whole set each time, and goes only when it has
    changed since the one sent (sent_learned: its learned_hash; 2026-11-28, the owner: more than once a day, with the
    whole set ~28 KB): then "learned" is 1 and the server replaces its copy."""
    from . import analytics as A
    from .gamedata import account_faction, character_faction
    from .groups import characters
    last = last or {}
    now = int(now or time.time())
    level = _level_at(con)
    since = lambda part: int(last.get(part, 0))
    b = {"v": VERSION, "house": A.HOUSE_ID, "faction": account_faction(con, characters(con)), "to": now}
    try:
        b["region"] = (con.execute("SELECT region FROM addon_characters WHERE region IS NOT NULL LIMIT 1").fetchone() or [None])[0]
    except Exception:  # noqa: BLE001
        b["region"] = None
    # (the newest MAX_SHARED_SCANS: a first upload with weeks of scans was past what the server reads, each time bigger)
    b["scans"] = [[t // 3600 * 3600, i, m, q] for t, i, m, q in con.execute(
        "SELECT * FROM (SELECT t, item_id, min, qty FROM addon_scans WHERE t > ? AND ruleset = ? AND min > 0 ORDER BY t DESC LIMIT ?) "
        "ORDER BY t", (since("scans"), A.RULESET, MAX_SHARED_SCANS))]
    # sale prices to 3 significant figures (2026-11-15 review: an exact price could be matched to your auction)
    # (sales on this house's ruleset only: another ruleset's are another auction house's, 2026-11-27)
    from . import rulesets as RS
    known = RS.by_character(con)
    # (nor those of a character of the other faction, which sells at an auction house of its own; 2026-12-22, the review)
    side = functools.lru_cache(None)(lambda c: character_faction(con, c))
    here = lambda c: known.get(c, RS.NORMAL) == A.RULESET and not (A.HOUSE_SIDE and side(c) not in (None, A.HOUSE_SIDE))   # noqa: E731
    takings = A.sale_takings(con)   # (without the deposit handed back: on cheap items it was much of the price)
    b["sales"] = [[t // 86400 * 86400, i, _sig3(int(round(takings(i, qty, money) / max(qty or 1, 1)))) if r == "sold" else None, (r or "?")[0]]
                  for c, t, i, qty, r, money in con.execute(
                      "SELECT character, t, item_id, qty, result, money FROM addon_outcomes WHERE t > ? AND item_id > 0", (since("sales"),))
                  if here(c)]
    b["quests"] = [[q, m, x, _band(level(c, t))] for c, t, q, x, m in con.execute(
        "SELECT character, t, quest_id, xp, money FROM addon_quests WHERE t > ?", (since("quests"),))]
    kills, drops = {}, {}
    for npc, item, qty in con.execute("SELECT npc, item_id, SUM(qty) FROM addon_loot WHERE kind IN ('mob', 'skin') AND npc IS NOT NULL "
                                      "AND t > ? GROUP BY npc, item_id", (since("kills"),)):
        if item == -1:
            kills[int(npc)] = int(qty)
        elif item and item > 0:
            drops[(int(npc), int(item))] = int(qty)
    b["kills"] = [[n, c] for n, c in kills.items()]
    b["drops"] = [[n, i, q] for (n, i), q in drops.items() if n in kills]
    b["nodes"] = [[z, i, int(q)] for z, i, q in con.execute(
        "SELECT zone, item_id, SUM(qty) FROM addon_loot WHERE kind='node' AND zone IS NOT NULL AND item_id > 0 AND t > ? "
        "GROUP BY zone, item_id", (since("nodes"),))]
    rates = {}
    for c, t, secs, xp, money, zone, dungeon, rx, g, gi in con.execute(
            "SELECT character, t, field_secs, xp, money, zone, dungeon, rested_xp, party, party_inside FROM addon_minutes "
            "WHERE t > ? AND zone IS NOT NULL", (since("rates"),)):
        k = (zone, _band(level(c, t)), "dungeon" if dungeon else "field")
        r = rates.setdefault(k, [0.0, 0, 0, None, None, None, None, None])
        h = (secs or 0) / 3600
        r[0] += h
        r[1] += max(money or 0, 0)
        r[2] += max(xp or 0, 0)
        if rx is not None:   # (the minutes that recorded it: their rested XP and their XP)
            r[3], r[4] = (r[3] or 0) + rx, (r[4] or 0) + (xp or 0)
        if g is not None:    # (the group's size and, in an instance, those in it with you, times the hours; and the hours)
            r[5], r[7] = (r[5] or 0.0) + g * h, (r[7] or 0.0) + h
            if gi is not None:
                r[6] = (r[6] or 0.0) + gi * h
    rnd = lambda v: None if v is None else round(v, 3)   # noqa: E731
    # (2026-12-07, added at the end, the server reads the first six: the rested XP and the XP of the minutes that recorded
    # it, the group's size and those inside with you times the hours, and the hours with the group's size known)
    b["rates"] = [[z, lv, kind, round(h, 3), g, x, rx, rk, rnd(pg), rnd(pi), rnd(ph)]
                  for (z, lv, kind), (h, g, x, rx, rk, pg, pi, ph) in rates.items() if h > 0 and lv is not None]   # (the server can't keep one with no level)
    # (crowding isn't sent: the server didn't use it; 2026-11-15 review)
    # Goldfang's own errors (release plan section 8: error reports), with your characters' names and any folder paths out
    names = _names(con)
    b["errors"] = [[clean_error(m, names), v, n] for m, v, n in con.execute(
        "SELECT message, version, n FROM addon_errors WHERE t > ?", (since("errors"),))]
    # Goldfang's slow moments: the game's list as it is each time (the server keeps each one's most times and worst)
    from . import slowspots
    b["slow"] = slowspots.share_rows(con, names)
    # what Goldfang learned from your play: the current state each time (the server keeps the latest per install)
    try:
        half = lambda v: round(v * 2) / 2
        # (the most walked MAX_SHARED_PATHS: the server keeps no more, 2026-12-19)
        b["paths"] = [list(r) for r in con.execute("SELECT map, a, b, n FROM learn_paths ORDER BY n DESC LIMIT ?",
                                                    (MAX_SHARED_PATHS,))]
        b["doors"] = [list(r) for r in con.execute("SELECT map, cell, n FROM learn_doors")]
        b["mobs"] = [[n, a, half(x), half(y)] for n, a, x, y in con.execute("SELECT npc, area, x, y FROM learn_mobs")]
        # (inside: 1 when it was found indoors, reached by its way in)
        b["places"] = [[k, i, a, half(x), half(y), n] for k, i, a, x, y, n in con.execute(
            "SELECT kind, id, area, x, y, inside FROM learn_places")]
        b["questtimes"] = [list(r) for r in con.execute("SELECT quest, minutes, skips, stuck FROM learn_quests")]
    except Exception:  # noqa: BLE001  (a database from before the learning tables)
        pass
    # kill pace: the current figures each time, as the learning (the server keeps the latest per install)
    from . import killpace
    b["pace"] = killpace.rows(con)
    # the last 7 days out in the world, per character (the server keeps the latest per install): How you compare
    try:
        b["week"] = week_rows(week_stats(con, now))
    except Exception:  # noqa: BLE001  (never costs the upload)
        b["week"] = []
    if parts is not None:   # (the settings: a kind not shared goes out empty)
        keep = kinds_of(parts)
        for kind in kinds_of(PARTS) - keep:
            b[kind] = []
    h = learned_hash(b)
    if not any(b.get(k) for k in LEARNED_KINDS) or h == sent_learned:
        for k in LEARNED_KINDS:   # (nothing learned, or the same as last time: not sent)
            b[k] = []
    else:
        b["learned"], b["_learned_hash"] = 1, h
    return b


def _names(con) -> list:
    """your characters' names, longest first (to take out of what's sent)"""
    return sorted({c for (c,) in con.execute("SELECT DISTINCT character FROM addon_sessions")} |
                  {c for (c,) in con.execute("SELECT character FROM addon_characters")}, key=len, reverse=True)


def clean_error(message: str, names: list, limit: int = 500) -> str:
    """An error message with nothing of yours: character names (full and first) and folder paths replaced."""
    import re
    m = re.sub(r"[A-Za-z]:[\\/][^:\n]*?[\\/]Interface[\\/]AddOns[\\/]", "", message)   # C:\...\Interface\AddOns\Goldfang\X.lua
    m = re.sub(r"(Interface|WTF)[\\/]+Account[\\/]+[^\\/\s:]+([\\/]+[^\\/\s:]+){0,2}", r"\1/Account/<account>", m)
    # any other path on your PC or a network share, whoever's folder it is: folders may have spaces in them ("Jane Doe"),
    # the last part (the file) ends at a space or a colon (2026-11-29, the security pass: "C:\\Users\\Jane Doe\\..." kept "Doe")
    seg, last = r"(?:[^\\/\n:\"'<>|]+[\\/])*", r"[^\\/\s:\"'<>|]*"
    m = re.sub(r"[A-Za-z]:[\\/]" + seg + last, "<path>", m)
    m = re.sub(r"\\\\[^\\/\s]+[\\/]" + seg + last, "<path>", m)
    # your Windows user name wherever it is, a BattleTag (Name#1234), an email address
    import os
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    if len(user) >= 3:
        m = re.sub(re.escape(user), "<user>", m, flags=re.I)
    m = re.sub(r"\b[^\s#@]{2,12}#\d{4,6}\b", "<battletag>", m)
    m = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "<email>", m)
    for n in names:
        for part in {n, *n.split()[:1]}:
            if len(part) >= 3:
                m = re.sub(r"\b" + re.escape(part) + r"\b", "<character>", m)
    return m[:limit]


def _sig3(v: int) -> int:
    """A price to 3 significant figures (12345 -> 12300)."""
    if v < 1000:
        return v
    k = 10 ** (len(str(v)) - 3)
    return int(round(v / k)) * k


REGIONS = ("us", "eu", "kr", "tw")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def _safe_server(server: str) -> str:
    """https, unless it's this PC (the local test server): the install token mustn't travel in the clear."""
    import urllib.parse
    u = urllib.parse.urlparse(server)
    if u.scheme != "https" and u.hostname not in LOCAL_HOSTS:
        raise ValueError(f"the shared server must use https:// ({server})")
    return server.rstrip("/")


def summary(b: dict) -> str:
    parts = ["scans", "sales", "quests", "kills", "drops", "nodes", "rates", "errors", "paths", "doors", "mobs", "places",
             "questtimes", "pace", "week", "slow"]
    return ", ".join(f"{len(b.get(p) or [])} {p}" for p in parts) + f" (house {b.get('house')}, region {b.get('region')})"


def last_sent(root: Path | None = None) -> int | None:
    """when an upload last got through, None for never (the state file only read, no id made). "last" isn't it: that
    moves on for an upload given up too"""
    try:
        s = net.read_dict(_state_path(root or project_root()))
        if isinstance(s.get("sent_at"), int):
            return s["sent_at"] or None
        last = s.get("last")   # (sent by a companion from before sent_at)
        return max((int(v) for v in last.values() if isinstance(v, (int, float))), default=None) if isinstance(last, dict) else None
    except (OSError, ValueError):
        return None


def mark_sent(s: dict, b: dict) -> dict:
    """every part marked to b's time, sent or turned off (one turned off isn't sent later, when it's turned on)"""
    s.setdefault("last", {})
    for part in ("scans", "sales", "quests", "kills", "nodes", "rates", "errors"):
        s["last"][part] = b["to"]
    return s


# an upload whose answer never came may have been stored, and what it held is added up on the server: sent afresh, it
# counted twice (2026-12-22, the review). So each is kept here with an id until the server answers, and sent again as it
# was; the server adds an id once. One at most (MAX_BUNDLE), for PENDING_DAYS and one try more. Unless
# the server refused it, what it held is never bundled again: given up, or a kind of it turned off, its time counts as sent
PENDING_DAYS = 7
RESEND_DAYS = 28   # (past this, not even once more: the server forgets an id after KEEP_UPLOAD_IDS_DAYS, 30)


def _pending_path(root: Path | None) -> Path:
    return (root or project_root()) / "data" / "share_pending.json"


def _drop_pending(root: Path | None) -> None:
    try:
        _pending_path(root).unlink(missing_ok=True)
    except OSError:   # (held open for a moment: it goes, or runs out, next time)
        pass


def _keep_pending(p: dict, root: Path | None) -> None:
    path = _pending_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(dict(p, body=base64.b64encode(p["body"]).decode())), encoding="utf-8")
    os.replace(tmp, path)


def _pending(server: str, root: Path | None) -> dict | None:
    """the upload still waiting for its answer, or None: none, unreadable, another install's or server's, or one already
    marked sent (each: dropped)"""
    if not _pending_path(root).is_file():
        return None
    s = state(root)
    try:
        p = json.loads(_pending_path(root).read_text(encoding="utf-8"))
        ok = (p["install"] == s.get("install") and p["server"] == server and isinstance(p["at"], int)
              and isinstance(p["to"], int) and p["to"] > max([0, *(s.get("last") or {}).values()])
              and re.fullmatch(r"[0-9a-f]{32}", p["id"]) and set(p["parts"]) <= set(PARTS))
        p["body"] = base64.b64decode(p["body"])
        ok = ok and 0 < len(p["body"]) <= MAX_BUNDLE
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        ok = False
    if not ok:
        _drop_pending(root)
    return p if ok else None


def _give_up(p: dict, root: Path | None) -> None:
    """the kept upload deleted, and its time marked as sent: the server may have it already (2026-12-22, the review:
    bundled again, it counted twice)"""
    s = state(root)
    s.setdefault("sent_at", last_sent(root) or 0)   # (given up isn't sent)
    save_state(mark_sent(s, p), root)
    _drop_pending(root)


def sharing_off(root: Path | None = None, server: str = DEFAULT_SERVER) -> None:
    """sharing is off (all of it, or every kind): an upload still waiting for its answer is given up"""
    p = _pending(_safe_server(server), root)
    if p:
        _give_up(p, root)


def _without(p: dict, parts: set, root: Path | None) -> dict:
    """the kept upload with the kinds turned off since taken out, in the file too. Under the same id: a server that has
    the whole of it adds nothing, one that hasn't gets only what's still shared"""
    b = json.loads(gzip.decompress(p["body"]))
    for kind in kinds_of(PARTS) - kinds_of(parts):
        if kind in b:
            b[kind] = []
    p = dict(p, parts=sorted(set(p["parts"]) & set(parts)))
    if not any(b.get(k) for k in LEARNED_KINDS):   # ("learned" with none of it: the server would empty its copy)
        b.pop("learned", None)
        p["learned_hash"] = None
    p["body"] = gzip.compress(json.dumps(b, separators=(",", ":")).encode())
    _keep_pending(p, root)
    return p


def _send_pending(p: dict, token: str, server: str, root: Path | None) -> dict:
    """send it; marked sent once the server has it. Kept for the next run when no answer came or the server is busy;
    dropped when the server won't take it (an answer of 400 to 499, but not too many today or a token it doesn't know)"""
    req = urllib.request.Request(server + "/v1/upload", data=p["body"], method="POST",
                                 headers={"Content-Type": "application/json", "Content-Encoding": "gzip",
                                          "X-Install": p["install"], "X-Token": token, "X-Upload-Id": p["id"]})
    try:
        with net.urlopen(req, timeout=60) as r:
            ans = json.loads(net.read(r, 1_000_000))
    except urllib.error.HTTPError as e:
        if 400 <= e.code < 500 and e.code not in (403, 429):
            _drop_pending(root)
        raise
    s = state(root)
    if isinstance(ans.get("token"), str) and ans["token"]:   # (the server no longer had this install: registered again)
        s["token"] = ans["token"]
    if p.get("learned_hash"):
        s["learned_hash"] = p["learned_hash"]
    s["sent_at"] = int(time.time())
    save_state(mark_sent(s, p), root)
    _drop_pending(root)
    return ans


def upload(con, server: str = DEFAULT_SERVER, root: Path | None = None, parts=None) -> dict:
    """Send what's new since the last upload, of the kinds in parts (PARTS' keys; all when None), after one whose answer
    never came, if any (_pending). Returns the server's answer; marks the parts sent on success. Nothing at all to share:
    nothing sent ({"ok": True, "skipped": ...})"""
    server = _safe_server(server)
    if parts is not None and not parts:
        sharing_off(root, server)
        s = state(root)
        s.setdefault("sent_at", last_sent(root) or 0)
        save_state(mark_sent(s, {"to": int(time.time())}), root)   # (a kind turned on later starts from then)
        return {"ok": True, "skipped": "every kind of sharing is turned off"}
    install, token = credentials(root, server)   # (a token first: with the first upload's answer lost, so was its token)
    now = int(time.time())
    p = _pending(server, root)
    age = abs(now - p["at"]) // 86400 if p else 0
    if p and age >= RESEND_DAYS:
        _give_up(p, root)
    elif p:
        if parts is not None and not set(p["parts"]) <= set(parts):
            p = _without(p, parts, root)
        try:
            _send_pending(p, token, server, root)
        except Exception:
            if _pending_path(root).is_file():   # (not now; refused for good: dropped, and what's new goes below)
                if age >= PENDING_DAYS:
                    _give_up(p, root)
                raise
    s = state(root)
    b = bundle(con, s.get("last"), parts=parts, sent_learned=s.get("learned_hash"))
    sent = dict(b, to=b["to"] // 3600 * 3600)      # the hour, not the exact second (b["to"] marks what was sent)
    sent.pop("_learned_hash", None)
    body = gzip.compress(json.dumps(sent, separators=(",", ":")).encode())
    if len(body) > MAX_BUNDLE:
        raise ValueError(f"upload too big ({len(body) // 1024} KB): send more often")
    p = {"id": secrets.token_hex(16), "install": install, "server": server, "at": now, "to": b["to"],
         "parts": sorted(PARTS if parts is None else parts), "learned_hash": b.get("_learned_hash"),
         "body": body}
    try:
        _keep_pending(p, root)
    except OSError:   # (no room or no right to write: sent all the same, as before)
        pass
    return _send_pending(p, token, server, root)


REPORTS_A_RUN = 5   # (the server takes 10 an install a day)


DASHBOARD_PAGE = "https://goldfang.gg/me.html"


def dashboard_login(root: Path | None = None, server: str = DEFAULT_SERVER) -> dict:
    """a one-time login to your dashboard on goldfang.gg (2026-12-02, server/dash.py): {url, short}: url opens the page
    logged in (the code after "#", never sent to the site's own server); short is typed on a phone, 10 minutes"""
    server = _safe_server(server)
    install, token = credentials(root, server)
    req = urllib.request.Request(server + "/v1/login/start", data=b"", method="POST",
                                 headers={"X-Install": install, "X-Token": token})
    with net.urlopen(req, timeout=30) as r:
        ans = json.loads(net.read(r, 64_000))
    # (only a code shaped as the server makes them goes into the address the browser is opened with: 2026-12-02, the
    # security review, a server's answer pasted into a command line)
    code, short = ans.get("code"), ans.get("short") or ""
    if not (isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_-]{20,100}", code)):
        raise RuntimeError("no login from the server")
    if not (isinstance(short, str) and re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", short)):
        short = ""
    return {"url": DASHBOARD_PAGE + "#c=" + code, "short": short}


# ---------------------------------------------------------------------- a new PC (2026-12-19, server/dash.py): signing in
# with Battle.net, or a move code from the old PC, brings this install into the account it had, dashboard and stats with it
def _account_call(path: str, root: Path | None, server: str, body: dict | None = None) -> dict:
    server = _safe_server(server)
    install, token = credentials(root, server)
    req = urllib.request.Request(server + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Install": install, "X-Token": token})
    with net.urlopen(req, timeout=30) as r:
        return json.loads(net.read(r, 64_000))


def account_status(root: Path | None = None, server: str = DEFAULT_SERVER) -> dict:
    """{bnet: signed in with Battle.net, pcs: the PCs in this account, id: this PC's, as the dashboard lists it}"""
    ans = _account_call("/v1/account", root, server)
    pid = ans.get("id")
    # (the PCs that joined the account lately, newest first: 2026-12-20, the security review, a join was silent)
    joins = []
    for j in ans.get("joins") or []:
        if isinstance(j, dict) and isinstance(j.get("id"), str) and j["id"].isalnum() and len(j["id"]) <= 16 \
                and isinstance(j.get("t"), int):
            joins.append({"id": j["id"], "t": j["t"], "how": j.get("how") if j.get("how") in ("move", "bnet") else ""})
    # (and the Battle.net accounts linked to it lately: 2026-12-22, the review; a server from before sends none)
    links = [{"t": x["t"]} for x in ans.get("links") or [] if isinstance(x, dict) and isinstance(x.get("t"), int)]
    # (and when this PC itself joined the account it's in, lately: None when it didn't, or from a server from before)
    m = ans.get("moved")
    moved = {"t": m["t"], "how": m.get("how") if m.get("how") in ("move", "bnet", "out") else ""} \
        if isinstance(m, dict) and isinstance(m.get("t"), int) else None
    return {"moved": moved, "bnet": ans.get("bnet") is True, "pcs": int(ans.get("pcs") or 1),
            "id": pid if isinstance(pid, str) and pid.isalnum() and len(pid) <= 16 else "", "joins": joins[:10],
            "links": links[:10]}


def bnet_sign_in(root: Path | None = None, server: str = DEFAULT_SERVER, port: int = 0) -> str:
    """the address that signs this install in with Battle.net, for the browser: the server's own /v1/bnet/go (it goes on
    to Blizzard's sign-in page). port: where this companion listens for the browser coming back (BnetCatcher). Only an
    address shaped as the server makes them is given back"""
    server = _safe_server(server)
    url = _account_call("/v1/bnet/begin", root, server, {"port": int(port)}).get("url")
    import urllib.parse
    u = urllib.parse.urlparse(url if isinstance(url, str) else "")
    want = urllib.parse.urlparse(server)
    ok_host = u.hostname == want.hostname or (want.hostname in LOCAL_HOSTS and u.hostname in LOCAL_HOSTS)
    if not (ok_host and u.scheme in ("https", want.scheme) and u.path == "/v1/bnet/go"
            and re.fullmatch(r"s=[A-Za-z0-9_-]{20,100}", u.query or "")):
        raise RuntimeError("no sign-in address from the server")
    return url


def bnet_claim(claim: str, root: Path | None = None, server: str = DEFAULT_SERVER) -> dict:
    """the claim the browser brought back from Blizzard, handed in by this install: {joined}. Raises HTTPError 403 when
    the sign-in was started on another PC, 404 when it ran out"""
    ans = _account_call("/v1/bnet/claim", root, server, {"claim": claim})
    return {"joined": ans.get("joined") is True}


class BnetCatcher:
    """the browser, back from Blizzard's sign-in, comes here (127.0.0.1 only, a port of the system's choosing) with a
    one-time claim, and this companion hands it in with its own install's token (2026-12-19, the security review: a
    sign-in link sent to someone else joined the sender's PC to their account; now their browser comes back to their own
    PC, where the sender's companion isn't). Answers once, then stops; stops by itself after `secs`"""

    PATH = "/goldfang-bnet"

    def __init__(self, root: Path | None = None, server: str = DEFAULT_SERVER, secs: int = 900, on_done=None):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        catcher = self
        self.result: dict | None = None

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):   # (nothing on the console)
                pass

            def do_GET(self):   # noqa: N802
                import urllib.parse
                path, _, query = self.path.partition("?")
                claim = (urllib.parse.parse_qs(query).get("c") or [""])[0]
                if path != catcher.PATH or not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", claim) or catcher.result:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                try:
                    ans = bnet_claim(claim, root, server)
                    catcher.result = {"ok": True, **ans}
                    title, text = (("Signed in, stats brought over", "This PC now shares the account you used before, "
                                    "so your dashboard and stats come with it. You can close this tab.") if ans["joined"]
                                   else ("Signed in", "On a new PC, sign in with the same Battle.net account and your "
                                         "dashboard and stats come with you. You can close this tab."))
                except urllib.error.HTTPError as e:
                    catcher.result = {"ok": False, "code": e.code}
                    title, text = (("Not signed in", "This sign-in was started on another PC, so nothing was changed. "
                                    "If you didn't start it, someone may have sent you their link: ignore it.")
                                   if e.code == 403 else ("Not signed in", "That sign-in ran out. Start it again from "
                                                          "the companion's Account page."))
                except Exception:  # noqa: BLE001
                    catcher.result = {"ok": False, "code": 0}
                    title, text = "Not signed in", "Couldn't reach Goldfang just now. Try again in a minute."
                import html
                body = (f"<!doctype html><meta charset='utf-8'><title>Goldfang</title><body style='font:16px/1.5 "
                        f"Segoe UI,Arial,sans-serif;background:#0b0908;color:#e9e1d3;max-width:560px;margin:60px auto'>"
                        f"<h1 style='color:#d9aa45;font-size:22px'>{html.escape(title)}</h1><p>{html.escape(text)}</p>").encode()
                self.send_response(200)
                for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
                             ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'"),
                             ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer")):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)
                if on_done:
                    with __import__("contextlib").suppress(Exception):
                        on_done(catcher.result)
                threading.Thread(target=catcher.stop, daemon=True).start()

        self._srv = HTTPServer(("127.0.0.1", 0), H)
        self._srv.timeout = 1
        self.port = self._srv.server_address[1]
        self._timer = threading.Timer(secs, self.stop)
        self._timer.daemon = True
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)

    def start(self) -> "BnetCatcher":
        self._thread.start()
        self._timer.start()
        return self

    def stop(self) -> None:
        self._timer.cancel()
        with __import__("contextlib").suppress(Exception):
            self._srv.shutdown()
            self._srv.server_close()


def move_code(root: Path | None = None, server: str = DEFAULT_SERVER) -> dict:
    """{code: "ABCD-EFGH", minutes}: typed into the companion on a new PC, once, to bring it into this account"""
    ans = _account_call("/v1/move/start", root, server)
    code = ans.get("code")
    if not (isinstance(code, str) and re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", code)):
        raise RuntimeError("no move code from the server")
    return {"code": code, "minutes": int(ans.get("expires") or 1800) // 60}


def move_here(code: str, root: Path | None = None, server: str = DEFAULT_SERVER) -> dict:
    """a move code from the other PC: this install joins its account. {joined}; raises HTTPError 403 for a wrong or old
    code, 429 after too many wrong ones"""
    clean = "".join(ch for ch in str(code or "").upper() if ch.isalnum())[:8]
    ans = _account_call("/v1/move", root, server, {"code": clean})
    return {"joined": ans.get("joined") is True}


def send_reports(con, server: str = DEFAULT_SERVER, root: Path | None = None) -> dict:
    """The reports you wrote in game and ticked "send this with the companion" (Report.lua, 2026-11-28, the owner: each
    report asks, whatever the share settings), each sent once, your characters' names and folders taken out. Returns
    {"sent": n, "left": n}; nothing to send, nothing contacted."""
    s = state(root)
    done = set(s.get("reports_sent") or [])
    try:
        rows = [r for r in con.execute("SELECT id, t, kind, version, what, expected, ctx FROM addon_reports WHERE send = 1 "
                                       "ORDER BY t") if r[0] not in done]
    except Exception:  # noqa: BLE001  (a database from before reports)
        return {"sent": 0, "left": 0}
    if not rows:
        return {"sent": 0, "left": 0}
    server = _safe_server(server)
    install, token = credentials(root, server)
    names = _names(con)
    sent = 0
    for rid, t, kind, version, what, expected, ctx in rows[:REPORTS_A_RUN]:
        body = json.dumps({"id": rid, "t": int(t or 0) // 3600 * 3600, "kind": kind, "version": version,   # (the hour)
                           "what": clean_error(what, names, 2000), "expected": clean_error(expected or "", names, 1000),
                           "ctx": [clean_error(x, names, 300) for x in json.loads(ctx or "[]")]},
                          ensure_ascii=False).encode("utf-8", "replace")   # (escaped, Russian took three times the room)
        req = urllib.request.Request(server + "/v1/report", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "X-Install": install, "X-Token": token})
        try:
            with net.urlopen(req, timeout=60) as r:
                json.loads(net.read(r, 64_000))
        except urllib.error.HTTPError as e:
            if e.code in (400, 413):   # (one the server won't take: not again, or it held up every later one)
                done.add(rid)
                continue
            break   # (too many today, or the server's down: the next run)
        done.add(rid)
        sent += 1
    s = state(root)
    s["reports_sent"] = sorted(done)[-200:]
    save_state(s, root)
    return {"sent": sent, "left": len(rows) - sent}


def problem_report(what: str, version: str, ctx: list, names: list) -> dict:
    """the companion's Report a problem (2026-12-19, the owner: "yes do the report a problem button"): what the player
    wrote and the companion's own lines (its version, what the window says, the newest log lines), with character and
    account names, folder paths, the Windows user name and e-mail addresses taken out (clean_error). Sent only when the
    player clicks Send, after they can see it all (send_problem); kind "bug", as a report written in game"""
    return {"id": secrets.token_hex(8), "t": int(time.time()) // 3600 * 3600, "kind": "bug", "version": str(version)[:16],
            "what": clean_error("Companion: " + (what.strip() or "(no words given)"), names, 2000), "expected": "",
            "ctx": [clean_error(x, names, 300) for x in ctx if str(x).strip()][:80]}


def send_problem(report: dict, root: Path | None = None, server: str = DEFAULT_SERVER) -> dict:
    """the report to Goldfang's server (/v1/report, as the game's reports): {ok} or raises"""
    server = _safe_server(server)
    install, token = credentials(root, server)
    req = urllib.request.Request(server + "/v1/report", data=json.dumps(report).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Install": install, "X-Token": token})
    with net.urlopen(req, timeout=60) as r:
        return json.loads(net.read(r, 64_000))


def _not_a_test_copy(root: Path | None, server: str) -> None:
    """a copy run from the temporary folder (a test of the installer, a simulator run) never registers with a server
    that isn't on this PC (2026-12-01: seven test copies had registered with the live server, so it counted 8 installs
    where there was one player). A real install never lives there"""
    import tempfile
    import urllib.parse
    if urllib.parse.urlparse(server).hostname in LOCAL_HOSTS:
        return
    try:
        Path(root or project_root()).resolve().relative_to(Path(tempfile.gettempdir()).resolve())
    except ValueError:
        return
    raise RuntimeError("a test copy in the temporary folder doesn't register with the live server (use a local one)")


def credentials(root: Path | None = None, server: str = DEFAULT_SERVER) -> tuple[str, str]:
    """(install id, token): registered with the server for a token the first time (the price feed, wowgold.pricefeed,
    is for Goldfang installs only, sharing on or off; 2026-11-25). Nothing of yours is sent: just the random install id."""
    server = _safe_server(server)
    s = state(root)
    if not s.get("token"):
        _not_a_test_copy(root, server)
        for attempt in range(2):
            req = urllib.request.Request(server + "/v1/register", data=b"", method="POST", headers={"X-Install": s["install"]})
            try:
                with net.urlopen(req, timeout=60) as r:
                    ans = json.loads(net.read(r, 1_000_000))
            except urllib.error.HTTPError as e:
                # (the server knows this id but we never got its token: its answer was lost. A new id, once; 2026-11-26)
                if e.code == 409 and attempt == 0:
                    s["install"] = secrets.token_hex(12)
                    continue
                raise
            break
        if not ans.get("token"):
            raise RuntimeError(f"no token from the server ({ans})")
        s["token"] = ans["token"]
        save_state(s, root)
    return s["install"], s["token"]


def rotate_token(root: Path | None = None, server: str = DEFAULT_SERVER) -> bool:
    """Log out everywhere (2026-12-19, the security review's L3): the server gives this install a new token, the old one
    stops working, and every dashboard login on any browser or phone ends, with unused move codes and Battle.net links.
    The new token is kept as the old was (DPAPI). True when a Battle.net link ended (sign in again to have it back).
    Raises if the server can't be reached or says no; the token kept is then the old one, unchanged"""
    server = _safe_server(server)
    install, token = credentials(root, server)
    req = urllib.request.Request(server + "/v1/token/rotate", data=b"", method="POST",
                                 headers={"X-Install": install, "X-Token": token})
    with net.urlopen(req, timeout=30) as r:
        ans = json.loads(net.read(r, 64_000))
    new = ans.get("token")
    if not (isinstance(new, str) and re.fullmatch(r"[0-9a-f]{32}", new)):
        raise RuntimeError("no new token from the server")
    s = state(root)
    s["token"] = new
    save_state(s, root)
    return ans.get("bnet") is True


def forget_token(root: Path | None = None) -> None:
    """the server doesn't know this install's token any more (its database was reset): a new id and token next time"""
    s = state(root)
    s["install"], s["token"] = secrets.token_hex(12), None
    save_state(s, root)


def download(region: str, server: str = DEFAULT_SERVER, root: Path | None = None) -> Path:
    """The published file for your region, to data/shared/<region>.json.gz (what the pipeline reads)."""
    root = root or project_root()
    if region not in REGIONS:
        raise ValueError(f"unknown region {region!r}")
    with net.urlopen(_safe_server(server) + f"/v1/data/{region}.json.gz", timeout=60) as r:
        body = net.read(r)
    out = root / "data" / "shared" / f"{region}.json.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(body)
    return out


CURRENT: dict = {}      # the published data in use this run (pipeline: load_current); {} without one


def load_current(region: str | None, root: Path | None = None) -> dict:
    CURRENT.clear()
    CURRENT.update(published(region, root))
    return CURRENT


def published(region: str | None, root: Path | None = None) -> dict:
    """The last downloaded published data ({} if none): drops, quests, rates, prices, sales."""
    if not region:
        return {}
    p = (root or project_root()) / "data" / "shared" / f"{region}.json.gz"
    try:
        return json.loads(net.gunzip(p.read_bytes()))
    except (OSError, ValueError):
        return {}


# ----------------------------------------------------------------------------- How you compare, and the leaderboards
# (2026-11-30, the owner: "make sure we're not counting any gold that's earn't through trades or random mail"; "I want
# to avoid goldbuyers leading the board"). Earned = gold earned out in the world only: the sessions' field money (the
# addon counts money only with no mailbox, auction house, bank or trade window open, nor within 5 s of one closing)
# plus what was looted at the auction house price after its cut. Never market money; a vendor sale counts only for
# something looted that the auction house has no price for (grey loot): anything else sold to a vendor was either bought
# or mailed (not earned), or is already counted at its auction house price when it was looted
WEEK_SECS = 7 * 86400
LOOT_KINDS = ("mob", "skin", "node", "fish")
COMPARE_MIN_HOURS = 1.0        # a character's week counts toward How you compare with this many hours out in the world
WEEK_MIN_HOURS = 0.5           # ...and is sent (the server's figure needs an hour; a little less is kept for when it does)
COMPARE_BANDS = ("1-29", "30-49", "50-60")


def _loot_prices(con) -> dict:
    """{item: what one sells for on the auction house, after its cut}; {} without prices"""
    from . import analytics as A
    try:
        from .goldmethods import capped_prices   # (held to a vendor's selling price: Black Lotus at 50g)
        price = capped_prices(A.current_prices(con).set_index("item_id")["price"].to_dict())
    except Exception:  # noqa: BLE001  (no prices yet: loot counts nothing, the field money still does)
        return {}
    return {int(i): float(p) * (1 - A.AH_CUT) for i, p in price.items() if p == p and p and p > 0}


def week_stats(con, now: int | None = None, price: dict | None = None, since: int | None = None,
               loot: dict | None = None) -> dict:
    """{character: {"earned": copper, "hours": float, "level": int|None, "region": str|None}} for the characters out in
    the world in the last 7 days (sessions starting in them; since: from then instead): see the note above for what
    counts. loot: {character: (from, to)}, when each one's loot counts if not since to now (day_stats)"""
    now = int(now or time.time())
    since = now - WEEK_SECS if since is None else int(since)
    loot = loot or {}
    lo = min([since] + [a for a, _ in loot.values()])
    hi = max([now] + [b for _, b in loot.values()])

    def counts(c, t):
        a, b = loot.get(c, (since, now))
        return a <= t <= b
    price = _loot_prices(con) if price is None else price
    out = {}
    for c, secs, money in con.execute(
            "SELECT character, SUM(field_seconds), SUM(COALESCE(field_money, 0)) FROM addon_sessions "
            "WHERE start >= ? AND start <= ? AND field_seconds > 0 GROUP BY character", (since, now)):
        out[c] = {"earned": float(money or 0), "hours": (secs or 0) / 3600, "level": None, "region": None}
    if not out:
        return {}
    looted = {}
    for c, item, qty, t in con.execute(
            f"SELECT character, item_id, SUM(qty), t FROM addon_loot WHERE t >= ? AND t <= ? AND item_id > 0 "
            f"AND kind IN ({','.join('?' * len(LOOT_KINDS))}) GROUP BY character, item_id, t", (lo, hi, *LOOT_KINDS)):
        if c in out and counts(c, t):
            looted.setdefault(c, set()).add(int(item))
            out[c]["earned"] += (qty or 0) * price.get(int(item), 0.0)
    # (as the note above says: a vendor sale added only for something looted with no auction house price, grey loot.
    # It subtracted every other one instead, from field money that never had them: the addon keeps a merchant window's
    # money out of field money. 2026-12-08, the review: the owner's week 11% low, another character's 4%, the greys
    # never counted)
    try:
        for c, item, money, t in con.execute("SELECT character, item_id, SUM(money), t FROM addon_vendor_sales "
                                             "WHERE t >= ? AND t <= ? GROUP BY character, item_id, t", (lo, hi)):
            if c in out and counts(c, t) and int(item) in looted.get(c, ()) and int(item) not in price:
                out[c]["earned"] += money or 0
    except Exception:  # noqa: BLE001  (a database from before vendor sales were logged)
        pass
    from .advisor import levels   # (the level now: the newest record of it, 2026-12-08)
    lv_now = levels(con)
    for c, region in con.execute("SELECT character, region FROM addon_characters"):
        if c in out:
            out[c]["region"] = region
    for c in out:
        out[c]["level"] = lv_now.get(c)
    for c, lv in con.execute("SELECT character, COALESCE(stop_level, level) FROM addon_sessions WHERE start >= ? "
                             "ORDER BY start", (since,)):
        if c in out and not out[c]["level"] and lv:
            out[c]["level"] = lv
    for v in out.values():
        v["earned"] = max(int(round(v["earned"])), 0)
    return out


MAX_FINDS = 200                # the Hoard's finds in one leaderboard post (as the server's MAX_FINDS)
RANKED_DAYS = 8                # ranked (2026-12-09): today and the week before, each UTC day a match on the server
RANKED_MIN_HOURS = 0.05        # a day sent with this much out in the world (the server's match needs half an hour)


def days_earned(con, n: int, now: int, price: dict):
    """(UTC day number, its start, its end, week_stats for the sessions starting that day) for today and the n - 1 days
    before, oldest first. Each character's loot goes with the day its session started: a session going past midnight
    UTC keeps what it looted after (2026-12-10: the test, run at 22:51 UTC, had a session's loot after midnight counted on
    neither day). The ranked days and the companion's Your week chart both count days so"""
    today = now // 86400
    carry = {}   # character -> the last second a day before has taken
    for day in range(today - n + 1, today + 1):
        start, end = day * 86400, min((day + 1) * 86400 - 1, now)
        stops = dict(con.execute("SELECT character, MAX(COALESCE(stop, start)) FROM addon_sessions WHERE start >= ? "
                                 "AND start <= ? GROUP BY character", (start, end)).fetchall())
        loot = {}
        for c in set(stops) | set(carry):
            a = max(start, carry.get(c, start - 1) + 1)
            b = min(now, max(end, int(stops.get(c) or end)))
            loot[c] = (a, b)
            carry[c] = max(carry.get(c, 0), b)
        yield day, start, end, week_stats(con, end, price, since=start, loot=loot)


def day_stats(con, now: int | None = None, price: dict | None = None) -> dict:
    """{character: [(UTC day number, level, earned, hours)]} for today and the RANKED_DAYS - 1 days before: each day's
    gold out in the world as week_stats counts it (sessions starting that day), at the highest level played that day"""
    now = int(now or time.time())
    price = _loot_prices(con) if price is None else price
    out = {}
    for day, start, end, st in days_earned(con, RANKED_DAYS, now, price):
        if not st:
            continue
        lv = dict(con.execute("SELECT character, MAX(COALESCE(stop_level, level)) FROM addon_sessions WHERE start >= ? "
                              "AND start <= ? GROUP BY character", (start, end)).fetchall())
        for c, v in st.items():
            level = lv.get(c) or v.get("level")
            if level and v["hours"] >= RANKED_MIN_HOURS:
                out.setdefault(c, []).append((day, int(level), int(v["earned"]), round(v["hours"], 2)))
    return out


def week_rows(stats: dict) -> list:
    """the upload's "week": [5-level band, earned, hours] per character with WEEK_MIN_HOURS+ (no names)"""
    return [[_band(v["level"]), v["earned"], round(v["hours"], 2)] for _, v in sorted(stats.items())
            if v["level"] and v["hours"] >= WEEK_MIN_HOURS]


def compare_band(level) -> str:
    lv = int(level or 0)
    return "1-29" if lv < 30 else "30-49" if lv < 50 else "50-60"


def compare_pct(gph: float, pcts) -> int:
    """the share (1-99) of other players' gold an hour below gph, from the published [p10, p25, p50, p75, p90]:
    straight lines between them, from nothing at 0 and up to 100 at p90 plus the p50-p90 gap"""
    p10, p25, p50, p75, p90 = (float(x) for x in pcts[:5])
    pts = [(0.0, 0.0), (p10, 10), (p25, 25), (p50, 50), (p75, 75), (p90, 90), (p90 + max(p90 - p50, 1.0), 100)]
    pct = 100.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if gph <= x1:
            pct = y1 if x1 <= x0 else y0 + (y1 - y0) * (gph - x0) / (x1 - x0)
            break
    return int(min(max(round(pct), 1), 99))


def compare_plan(stats: dict, published_compare: dict | None) -> dict:
    """Data.lua's plan.compare: per character with COMPARE_MIN_HOURS+ this week and a published spread for its band,
    {gph, earned, hours, band, pct, players}"""
    out = {}
    for c, v in sorted(stats.items()):
        band = compare_band(v.get("level"))
        pub = (published_compare or {}).get(band)
        if v["hours"] < COMPARE_MIN_HOURS or not isinstance(pub, list) or len(pub) < 6:
            continue
        gph = v["earned"] / v["hours"]
        out[c] = {"gph": int(gph), "earned": int(v["earned"]), "hours": round(v["hours"], 2), "band": band,
                  "pct": compare_pct(gph, pub), "players": int(pub[5])}
    return out


# the leaderboard name rules, as the server's (server.app.name_problem; a test keeps the two agreeing): checked here
# first so one bad name doesn't hold up the rest
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 ]{2,15}$")
_LINK_WORDS = ("www", "http", "discord", "twitch", "ttv", "youtube", "dotcom", "dotnet", "dotorg", "dotgg", "dotio")
_TLD_WORDS = {"com", "net", "org", "gg", "io"}
_GOLD_WORDS = ("gold", "g0ld", "gld")
_SELL_WORDS = ("buy", "sell", "cheap", "shop", "store", "fast", "delivery", "boost")
_SLURS = {"fuck", "fuk", "fck", "shit", "cunt", "nigger", "nigga", "niga", "faggot", "fagot", "retard", "whore", "slut",
          "bitch", "nazi", "hitler", "porn", "penis", "vagina", "pussy", "asshole", "wanker", "twat", "tranny", "kike",
          "dildo", "molest", "pedophile", "paedo"}
_WORD_SLURS = {"fag", "rape", "rapist", "cum", "spic", "chink", "dick", "cock", "coon", "gook", "ass", "tits", "sex", "kkk",
               "jizz", "pedo", "wank"}
_LEET = str.maketrans("013457", "oieast")


def board_name_problem(name) -> str:
    """why a leaderboard name would be refused ("" when it's fine)"""
    if not isinstance(name, str):
        return "not text"
    n = name.strip()
    if "  " in n:
        return "two spaces in a row"
    if not _NAME_RE.match(n):
        return "3 to 16 A to Z letters (no accents), digits or spaces, starting with a letter"
    low = n.lower()
    flat = re.sub(r"[^a-z0-9]", "", low)
    words = low.split()
    if any(w in flat for w in _LINK_WORDS) or (len(words) > 1 and words[-1] in _TLD_WORDS) or \
            any(w in _TLD_WORDS for w in words[1:-1]):
        return "looks like a link"
    if re.search(r"\d{4,}", flat):
        return "looks like an advert (4 or more digits)"
    if any(g in flat for g in _GOLD_WORDS) and any(s in flat for s in _SELL_WORDS):
        return "looks like an advert"
    leet = flat.translate(_LEET)
    if any(s in flat or s in leet for s in _SLURS) or any(w in _WORD_SLURS or w.translate(_LEET) in _WORD_SLURS for w in words):
        return "not allowed"
    return ""


def board_cid(install: str, char: str, key: str = "") -> str:
    """a character's leaderboard id: the install id and the character's name, keyed with a secret only this PC has
    (key; 2026-11-30, the second security pass: a plain hash of install:name let whoever holds the server's database,
    which has the install id, check a guessed character name). The server never sees a name or realm"""
    import hashlib
    import hmac
    msg = f"{install}:{char}".encode()
    if key:
        return hmac.new(key.encode(), msg, hashlib.sha256).hexdigest()[:16]
    return hashlib.sha256(msg).hexdigest()[:16]


def _char_key(k, known) -> str:
    """the companion's character key from the game's "Name Surname - Realm" (as wowgold.ingest's char())"""
    name = str(k or "").rsplit(" - ", 1)[0]
    if " " not in name:
        full = [n for n in known if n.startswith(name + " ")]
        if len(full) == 1:
            return full[0]
    return name


def bounty_streak(entry, today=None) -> int:
    """the daily bounty's streak (GoldfangDB.bounty[CharKey]): it counts only if its last day is today or yesterday"""
    import datetime as dt
    if not isinstance(entry, dict):
        return 0
    today = today or dt.date.today()
    try:
        last = dt.date.fromisoformat(str(entry.get("last") or ""))
        n = int(entry.get("streak") or 0)
    except (TypeError, ValueError):
        return 0
    return max(n, 0) if (today - last).days in (0, 1) else 0


def board_payload(db: dict, con, install: str, prev_on=(), now: int | None = None, stats: dict | None = None,
                  today=None, cid_key: str = "", days: dict | None = None, who: dict | None = None,
                  hoard_since: int = 0) -> tuple[dict, list, list]:
    """(the POST /v1/board body, the cids now on, notes for the log) from GoldfangDB (its board and bounty) and your
    week: a row per character turned on in game, and its days for ranked (2026-12-09: day_stats); "off" for one that
    was on last time (prev_on) and isn't now. who: filled with {cid: character}. finds (2026-12-10, the Hoard's first
    finds): each turned-on character's Hoard finds newer than hoard_since (GoldfangDB.hoard), oldest first, MAX_FINDS"""
    board = (db or {}).get("board") if isinstance(db, dict) else None
    bounty = (db or {}).get("bounty") if isinstance(db, dict) else None
    board = board if isinstance(board, dict) else {}
    bounty = bounty if isinstance(bounty, dict) else {}
    stats = week_stats(con, now) if stats is None else stats
    days = day_stats(con, now) if days is None else days
    known = {r[0]: (r[1], r[2]) for r in con.execute("SELECT character, level, region FROM addon_characters")}
    chars, on, notes, day_rows, find_rows = [], [], [], [], []
    hoard = (db or {}).get("hoard") if isinstance(db, dict) else None
    hoard = hoard if isinstance(hoard, dict) else {}
    # (a find from while the PC's clock was ahead: left out, or everything found later counted as sent; 2026-12-23)
    ahead = (now or time.time()) + 300
    hoard_since = hoard_since if (hoard_since or 0) <= ahead else 0   # (all again: the server has each once)
    for key, v in sorted(board.items(), key=lambda kv: str(kv[0])):
        if not isinstance(v, dict) or v.get("on") is not True:
            continue
        char = _char_key(key, known)
        name = " ".join(str(v.get("name") or "").split())
        why = board_name_problem(name)
        if why:
            notes.append(f"{char}: the name isn't allowed ({why})")
            continue
        st = stats.get(char) or {}
        level, region = known.get(char, (None, None))
        level = level or st.get("level")
        region = region or st.get("region")
        if not level or region not in REGIONS:
            notes.append(f"{char}: no level or region yet (log in with it once)")
            continue
        cid = board_cid(install, char, cid_key)
        if cid in on or len(chars) >= 20:
            continue
        on.append(cid)
        if who is not None:
            who[cid] = char
        chars.append([cid, name, region, int(min(max(int(level), 1), 60)), int(st.get("earned") or 0),
                      round(float(st.get("hours") or 0), 2), bounty_streak(bounty.get(key), today)])
        day_rows += [[cid, d, min(max(lv, 1), 60), earned, min(hours, 24.0)] for d, lv, earned, hours in days.get(char, ())]
        for item, f in hoard.items():
            if isinstance(f, dict) and f.get("c") == key and isinstance(f.get("t"), (int, float)) and hoard_since < f["t"] <= ahead:
                try:
                    find_rows.append([cid, int(item), int(f["t"])])
                except (TypeError, ValueError):
                    pass
    off = [c for c in prev_on if c not in on][:20]
    find_rows = sorted(find_rows, key=lambda r: r[2])[:MAX_FINDS]
    return {"chars": chars, "off": off, "days": day_rows, "finds": find_rows}, on, notes


def read_goldfang_db(cfg: dict) -> dict:
    """GoldfangDB from the game's saved file ({} without one), as the companion reads the sharing answer"""
    from .luasv import load_savedvariables
    from .paths import discover
    sv = discover(cfg.get("install_dir"), cfg.get("account")).saved_variables / "Goldfang.lua"
    if not sv.is_file():
        return {}
    return (load_savedvariables(sv) or {}).get("GoldfangDB") or {}


def send_board(con, db: dict, server: str = DEFAULT_SERVER, root: Path | None = None, now: int | None = None) -> dict:
    """The leaderboards: the characters turned on in game sent (sharing on or off: opting in is its own consent), and
    "off" once for each turned off since. {"sent": n, "off": n, "notes": [...]}; none on and none to turn off: nothing
    contacted. A name the server refuses: its reason in the notes, nothing kept as sent"""
    s = state(root)
    prev = list(s.get("board_on") or [])
    # (the ids' key, made once and kept on this PC; ids from before it are in prev, so they go as "off" once)
    if not s.get("board_key"):
        s["board_key"] = secrets.token_hex(16)
        save_state(s, root)
    key = s["board_key"]
    who = {}
    since = int(s.get("hoard_sent") or 0)
    body, on, notes = board_payload(db, con, s["install"], prev, now, cid_key=key, who=who, hoard_since=since)
    if not body["chars"] and not body["off"]:
        return {"sent": 0, "off": 0, "notes": notes}
    server = _safe_server(server)
    install, token = credentials(root, server)
    if install != s["install"]:   # (a new id from registering: the ids are made from it)
        # (the old ids still go as "off": 2026-12-05, the review, else each character showed twice)
        who.clear()
        body, on, notes = board_payload(db, con, install, prev, now, cid_key=key, who=who, hoard_since=since)
    req = urllib.request.Request(server + "/v1/board", data=json.dumps(body, separators=(",", ":")).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Install": install, "X-Token": token})
    try:
        with net.urlopen(req, timeout=60) as r:
            ans = json.loads(net.read(r, 1_000_000))
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read() or b"{}").get("error") or e.code
        except (ValueError, AttributeError):
            why = e.code
        return {"sent": 0, "off": 0, "notes": notes + [f"the server said no ({why})"], "error": e.code}
    s = state(root)
    s["board_on"] = on
    # (ranked, 2026-12-09: the server's answer has each character's season standing; the game gets it with its data)
    ranked = ans.get("ranked") if isinstance(ans.get("ranked"), dict) else {}
    s["ranked"] = {who[cid]: v for cid, v in ranked.items() if cid in who and isinstance(v, dict)}
    if body.get("finds"):   # (the Hoard: the next post sends only what's newer)
        s["hoard_sent"] = max(since, max(r[2] for r in body["finds"]))
    save_state(s, root)
    for name, st in sorted((ans.get("names") or {}).items()):
        if st == "pending":
            notes.append(f"'{name}' is waiting to be reviewed (shown as \"A player\" until then)")
        elif st == "rejected":
            notes.append(f"'{name}' was turned down: it shows as \"A player\" (pick another in game)")
        elif st == "taken":
            notes.append(f"'{name}' is someone else's: it shows as \"A player\" (pick another in game)")
        elif st != "ok":
            notes.append(f"'{name}': {st}; it shows as \"A player\" for now")
    return {"sent": len(body["chars"]), "off": len(body["off"]), "notes": notes}


def main(argv) -> int:
    from .db import connect
    from .pipeline import load_config
    root = project_root()
    cfg = load_config(root)
    con = connect(root / cfg["db_path"])
    cmd = argv[0] if argv else "preview"
    sh = cfg.get("share") or {}
    if cmd == "preview":
        st = state(root)
        b = bundle(con, st.get("last"), parts=parts_on(sh), sent_learned=st.get("learned_hash"))
        print("An upload now would hold:", summary(b))
        off = [PARTS[k][0] for k in PARTS if k not in parts_on(sh)]
        if off:
            print("Not shared (turned off):", "; ".join(off))
        print("Sharing is", "ON" if sh.get("enabled") else "off (share.enabled = true in wowgold.toml turns it on)")
        return 0
    if cmd == "upload":
        if not sh.get("enabled"):
            print("Sharing is off: set share.enabled = true in wowgold.toml first.")
            return 1
        print(upload(con, sh.get("server", DEFAULT_SERVER), root, parts=parts_on(sh)))
        return 0
    if cmd == "download":
        print(download(sys.argv[2] if len(sys.argv) > 2 else "us", sh.get("server", DEFAULT_SERVER), root))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
