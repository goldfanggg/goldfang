"""Price alerts while you're away from the game (2026-12-21, the owner: "Do all"; in the companion since 0.29.125, off until
turned on: its Alerts page). In game Goldfang already says when something on your watch list is cheap and when your
auctions are undercut (Gold.lua); this works the same two out on the PC from the hourly prices the companion has, for a
Windows notification and a message in a Discord channel of your own (check, every EVERY seconds: companion.Tray).

  * cheap     - an item you watch is listed at UNDER of its price or less (Gold.lua's ALERT_UNDER), or at your own price
  * undercut  - someone lists an item under your auction since you posted it

Each is said once when it turns true, and again only after it has stopped being true and SAY_AGAIN has passed, or once it's
AGAIN_LOWER cheaper than when it was said. On three weeks of hourly prices a watched trade good is said about once a week.

The Discord message goes from this PC straight to the webhook address you paste (your own channel's), never through
Goldfang's server. The address is a secret (anyone who has it can post there): kept with share.py's encryption, never
logged or shown whole.

What it can't know: an auction that sold, or one you canceled or reposted, before the game saves again. So nothing is said
while the game is open (the game says it itself, and the saved auctions are old by then). Items sold in versions ("of the
Bear", "of the Eagle") are left out of both kinds: the cheapest listing is any version's.

    python -m wowgold.alerts            # what it would say now, from this PC's data; sends nothing
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import net

UNDER = 0.80                 # as Gold.lua's ALERT_UNDER
FRESH = 3 * 3600             # prices older than this say nothing (Gold.lua's ALERT_FRESH_H)
SAY_AGAIN = 12 * 3600
AGAIN_LOWER = 0.80           # said again when it's down to this share of the price last said
KEEP_STATE = 14 * 86400
MAX_LINES = 5                # lines in one message; the rest is a count
EVERY = 30 * 60              # looked at this often (the feed changes hourly and comes back empty when it hasn't)
NOTE_MAX = 250               # Windows takes 255 characters in a notification, and the tray icon drops a longer one unsaid
RECENT = 5                   # alerts kept to read back in the window
WEBHOOK = re.compile(r"https://(?:(?:ptb\.|canary\.)?discord|discordapp)\.com/api/webhooks/\d{5,25}/[A-Za-z0-9_-]{30,120}")


def money(c: int) -> str:
    """1g 20s, 45s, 45s 10c, 80c: as the game's text"""
    c = max(0, int(round(c)))
    g, s, k = c // 10000, c // 100 % 100, c % 100
    if g:
        return f"{g:,}g" + (f" {s}s" if s and g < 100 else "")
    return f"{s}s" + (f" {k}c" if k else "") if s else f"{k}c"


def cheap(watched: dict, rows: dict, at: int, now: float | None = None) -> list[dict]:
    """watched {item: True, or your own price in copper} against rows {item: {"min", "market"}} read at `at`"""
    if (now or time.time()) - at > FRESH:
        return []
    out = []
    for item, want in watched.items():
        r = rows.get(int(item)) or {}
        low, usual = r.get("min"), r.get("market")
        own = want if isinstance(want, int) and not isinstance(want, bool) and want > 0 else None
        if not low or low <= 0 or not want:
            continue
        if (low <= own) if own else (usual and low <= usual * UNDER):
            out.append({"key": f"cheap:{int(item)}" + (f":at{own}" if own else ""), "kind": "cheap", "item": int(item), "price": int(low),
                        "usual": int(usual) if usual else None, "own": own})
    return sorted(out, key=lambda a: a["price"] / (a["usual"] or a["own"] or a["price"]))


def undercut(auctions: list, rows: dict, at: int, now: float | None = None) -> list[dict]:
    """auctions [{character, item, buyout (an item), posted, expires}] of yours still up at one auction house, against the
    same rows: only prices read after you posted, one line an item, and never your own other character's listing"""
    now = now or time.time()
    if now - at > FRESH:
        return []
    mine: dict = {}
    for a in auctions:
        if not a.get("buyout") or a["buyout"] <= 0 or (a.get("expires") and a["expires"] <= at):
            continue
        m = mine.setdefault(int(a["item"]), {"n": 0, "price": a["buyout"], "posted": 0})
        m["n"] += 1
        m["price"], m["posted"] = min(m["price"], a["buyout"]), max(m["posted"], a.get("posted") or 0)
    out = []
    for item, m in mine.items():
        low = (rows.get(item) or {}).get("min")
        if low and 0 < low < m["price"] and at > m["posted"]:
            out.append({"key": f"undercut:{item}", "kind": "undercut", "item": item, "price": int(low), "mine": int(m["price"]),
                        "n": m["n"]})
    return sorted(out, key=lambda a: -(a["mine"] - a["price"]) * a["n"])


def decide(found: list[dict], state: dict, now: float | None = None) -> tuple[list[dict], dict]:
    """(what to say now, the state to keep): state {key: {"on", "said", "price"}}. The state passed in isn't changed"""
    now = int(now or time.time())
    new = {k: dict(v, on=False) for k, v in state.items()
           if isinstance(v, dict) and now - int(v.get("said") or 0) < KEEP_STATE}
    say = []
    for a in found:
        was = state.get(a["key"]) if isinstance(state.get(a["key"]), dict) else None
        lower = was and a["price"] <= (was.get("price") or 0) * AGAIN_LOWER
        soon = was and 0 <= now - int(was.get("said") or 0) < SAY_AGAIN   # (one dated ahead: the clock was set back since)
        if not was or lower or not (was.get("on") or soon):
            say.append(a)
            new[a["key"]] = {"on": True, "said": now, "price": a["price"]}
        else:   # (back too soon to say: still "off", so it's said once SAY_AGAIN is up. It was "on" and never said)
            new[a["key"]] = {"on": bool(was.get("on")), "said": int(was.get("said") or 0), "price": was.get("price") or a["price"]}
    return say, new


def line(a: dict, name) -> str:
    where = f" ({a['where']})" if a.get("where") else ""   # (which auction house, when you use more than one)
    if a["kind"] == "undercut":
        n = f"your {a['n']} auctions are" if a["n"] > 1 else "your auction is"
        return f"{name(a['item'])}{where}: {n} undercut, {money(a['price'])} against your {money(a['mine'])}"
    if a.get("own"):
        return f"{name(a['item'])}{where} is listed at {money(a['price'])}, and your price is {money(a['own'])}"
    return f"{name(a['item'])}{where} is listed at {money(a['price'])}, usually {money(a['usual'])}"


def message(say: list[dict], name, limit: int | None = None) -> tuple[str, str] | None:
    """(title, text) for one notification or Discord message, or None: nothing to say. limit: characters the text may
    take (NOTE_MAX for Windows): fewer lines and a bigger count"""
    if not say:
        return None
    kinds = {a["kind"] for a in say}
    title = "Your auctions were undercut" if kinds == {"undercut"} else "Cheap at the auction house" if kinds == {"cheap"} \
        else "Auction house news"
    lines = [line(a, name) for a in say[:MAX_LINES]]
    while True:
        text = "\n".join(lines) + (f"\nand {len(say) - len(lines)} more" if len(say) > len(lines) else "")
        if not limit or len(text) <= limit:
            return title, text
        if len(lines) == 1:
            return title, text[:limit - 3] + "..."
        lines.pop()


def named(say: list[dict], name, limit: int | None = None) -> int:
    """how many of say message() gives a line of their own"""
    m = message(say, name, limit)
    return 0 if m is None else len(m[1].split("\n")) - (1 if re.search(r"\nand \d+ more$", m[1]) else 0)


# ---------------------------------------------------------------------------------------------------- your own Discord
def webhook_ok(url) -> bool:
    """a Discord webhook's address and nothing else (so a pasted link can't send your messages anywhere else)"""
    return isinstance(url, str) and bool(WEBHOOK.fullmatch(url.strip()))


def _post(url: str, body: bytes) -> int:
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "Goldfang"})
    try:
        with net.urlopen(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def send_discord(url: str, title: str, text: str, post=_post) -> str:
    """"sent", "gone" (the webhook was deleted or the address is wrong: forget it and say so) or "later" (try at the next
    check). Never raises and never names the address"""
    if not webhook_ok(url):
        return "gone"
    # (no mentions, whatever an item's name says; Discord's limit is 2,000 characters)
    body = {"username": "Goldfang", "content": f"**{title}**\n{text}"[:1900], "allowed_mentions": {"parse": []}}
    try:
        status = post(url.strip(), json.dumps(body).encode())
    except Exception:  # noqa: BLE001  (no network, Discord down)
        return "later"
    # (401: the wrong token, 404: no such webhook. A 403 is Discord's front door turning this PC away for now, not the webhook)
    return "sent" if 200 <= status < 300 else "gone" if status in (401, 404) else "later"


# ------------------------------------------------------------------------------------- what's kept (data/alerts.json)
# {hook_dp: the webhook's address, encrypted for this Windows user (share._dpapi), hook_end: its number's last four
#  digits, to show which it is, gone: when Discord last said it doesn't exist, said: decide's state, later: a message
#  Discord couldn't take yet, checked, watching, auctions, note: the last check, recent: [{t, title, text}]}
_lock = threading.RLock()   # (the check's thread and the window's both write it)


def _path(root: Path) -> Path:
    return Path(root) / "data" / "alerts.json"


def load(root: Path) -> dict:
    try:
        s = net.read_dict(_path(root))
    except (OSError, ValueError):
        return {}
    return s if isinstance(s, dict) else {}


def keep(root: Path, **kw) -> dict:
    """these fields saved over the ones there (None: taken out); the file is swapped in whole"""
    with _lock:
        s = load(root)
        s.update(kw)
        s = {k: v for k, v in s.items() if v is not None}
        p = _path(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(s), encoding="utf-8")
        os.replace(tmp, p)
        return s


def set_webhook(root: Path, url: str | None) -> bool:
    """your channel's address kept (encrypted), or taken out (None). False: not a webhook, or it can't be encrypted here"""
    if not url:
        keep(root, hook_dp=None, hook_end=None, later=None, gone=None)
        return True
    if not webhook_ok(url):
        return False
    from .share import _dpapi
    sealed = _dpapi(url.strip().encode(), protect=True)
    if not sealed:
        return False
    keep(root, hook_dp=base64.b64encode(sealed).decode(), hook_end=url.strip().split("/")[-2][-4:], gone=None, later=None)
    return True


def webhook(root: Path) -> str | None:
    from .share import _dpapi
    try:
        plain = _dpapi(base64.b64decode(load(root)["hook_dp"]), protect=False)
    except (KeyError, ValueError, TypeError, OSError):
        return None
    return plain.decode() if plain else None   # (another Windows user's or PC's file: none)


def options(settings: dict) -> dict:
    """wowgold.toml's [alerts]: {on (off until turned on), cheap, undercut (both on unless turned off)}"""
    a = settings.get("alerts") if isinstance(settings.get("alerts"), dict) else {}
    return {"on": a.get("on") is True, "cheap": a.get("cheap") is not False, "undercut": a.get("undercut") is not False}


def due(settings: dict, root: Path, now: float | None = None) -> bool:
    now, last = now or time.time(), load(root).get("checked") or 0
    return options(settings)["on"] and not 0 <= now - last < EVERY


def game_running() -> bool:
    """Forever is open (Wow.exe, which retail is called too; the Classic versions are WowClassic.exe). Only the list of
    programs is read, the game itself is never opened"""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class ENTRY(ctypes.Structure):   # (PROCESSENTRY32W)
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRY)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x2, 0)   # (TH32CS_SNAPPROCESS)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return False
    try:
        e = ENTRY()
        e.dwSize = ctypes.sizeof(ENTRY)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == "wow.exe":
                return True
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return False


# ---------------------------------------------------------------------------------------------------- this PC's data
def from_database(con, house: int) -> tuple[dict, int]:
    """({item: {"min", "market"}}, when read) from the newest snapshots of your auction house (a PC with its own API key)"""
    rows, at = {}, 0
    for item, low, market, t in con.execute(
            "SELECT s.item_id, s.min_unit, s.market_unit, sn.last_modified FROM ah_item_stats s JOIN ah_snapshots sn USING(snapshot_id) "
            "WHERE sn.snapshot_id IN (SELECT MAX(snapshot_id) FROM ah_snapshots WHERE house_id=? GROUP BY kind)", (house,)):
        rows[int(item)] = {"min": low, "market": market}
        at = max(at, int(t))
    return rows, at


def from_feed(feed: dict, house: int) -> tuple[dict, int]:
    """the same from the price feed (every other PC)"""
    from . import pricefeed as F
    ix = {f: k for k, f in enumerate(feed.get("fields") or F.FIELDS)}
    h = (feed.get("houses") or {}).get(str(house)) or {}
    return {i: {"min": v[ix["min"]], "market": v[ix["market"]]} for i, v in F.rows_for(feed, house).items()}, int(h.get("at") or 0)


def houses(con, root: Path, cfg: dict, feed: dict | None = None) -> list[dict]:
    """[{house, ruleset, characters}] for the auction houses your characters use (each ruleset has its own), the ones the
    companion has found (data/house.json, pipeline.resolve_house); Normal's first. characters: those who list there. A
    faction's house is only its own characters' (by its name in the feed); where no name says whose it is, nobody's when a
    ruleset has characters of both"""
    from . import pricefeed as F
    from .gamedata import character_faction
    from . import rulesets as RS
    try:
        found = net.read_dict(Path(root) / "data" / "house.json")
    except (OSError, ValueError):
        found = {}
    found = found if isinstance(found, dict) else {}
    by: dict = {}
    for c, rs in RS.by_character(con).items():
        by.setdefault(rs, set()).add(c)
    out = []
    for rs in sorted(by, key=lambda r: (r != RS.NORMAL, r)):
        set_by_hand = (cfg.get("api") or {}).get("house_id") if rs == RS.NORMAL else None
        at = found if rs == RS.NORMAL else (found.get("rulesets") or {}).get(rs) or {}
        house = set_by_hand if isinstance(set_by_hand, int) else at.get("house_id")
        if isinstance(house, int):
            name = ((feed or {}).get("houses") or {}).get(str(house), {}).get("name") or ""
            side = {c: character_faction(con, c) for c in by[rs]}
            whose = "H" if "Horde" in name else "A" if "Alliance" in name else None
            if whose:
                here = {c for c in by[rs] if side[c] in (whose, None)}
            else:
                here = by[rs] if F.NEUTRAL in name or len(set(side.values()) - {None}) < 2 else set()
            out.append({"house": house, "ruleset": rs, "characters": here})
    return out


def prices(con, feed: dict, house: int) -> tuple[dict, int]:
    """(rows, when read) of one house, from the newer of the price feed and this PC's own snapshots, the items sold in
    versions left out"""
    from . import pricefeed as F
    import sqlite3
    rows, at = from_feed(feed, house) if feed else ({}, 0)
    versions = set(F.vars_for(feed, house)) if feed else set()
    try:
        own, own_at = from_database(con, house)
        if own_at > at:
            rows, at = own, own_at
        versions |= set(F.house_variants(con, house))
    except sqlite3.Error:   # (no snapshots of its own: nearly every PC)
        pass
    return {i: r for i, r in rows.items() if i not in versions}, at


def your_auctions(con) -> list[dict]:
    from .analytics import gone
    left = gone(con)   # (a character you deleted: nothing to undercut)
    return [{"character": w, "item": i, "buyout": b, "posted": p, "expires": e} for w, i, b, p, e in con.execute(
        "SELECT character, item_id, buyout, posted_at, expires_at FROM addon_auctions WHERE status='active' AND item_id IS NOT NULL")
        if w not in left]


def watched(saved: dict) -> dict:
    """{item: True, or the price of your own in copper (Gold.lua's ns.WatchPriceAsk)} from Goldfang's settings.watch"""
    w = ((saved.get("GoldfangDB") or {}).get("settings") or {}).get("watch") or {}
    if isinstance(w, list):   # (a table with items 1..n reads as a list)
        w = {i + 1: v for i, v in enumerate(w)}
    return {int(k): v for k, v in w.items() if v and str(k).isdigit()}


def saved_names(saved: dict) -> dict:
    """{item: its name} the game kept for what you watch and have listed (Gold.lua's ns.KeepNames): a PC without its own
    API keys has no item names of its own"""
    n = (saved.get("GoldfangDB") or {}).get("itemNames") or {}
    if isinstance(n, list):
        n = {i + 1: v for i, v in enumerate(n)}
    return {int(k): v[:80] for k, v in n.items() if isinstance(v, str) and v and str(k).isdigit()}


def look(root: Path, opts: dict, fetch: bool = True, now: float | None = None) -> dict:
    """what's true now: {found: [..] for decide, name: item -> its name, watching, auctions, note: why nothing could be
    looked at ("" when it could)}. fetch: a newer price feed first, if there is one"""
    from . import pricefeed as F, share as S
    from .addon import addon_dir
    from .db import connect_ro
    from .luasv import load_savedvariables
    from .pipeline import load_config, resolve_region
    now = now or time.time()
    cfg = load_config(root)
    out: dict = {"found": [], "name": lambda i: f"Item {i}", "watching": 0, "auctions": 0, "note": ""}
    db = Path(root) / cfg["db_path"]
    if not db.is_file():
        return dict(out, note="Log in to the game once so Goldfang knows your auction house.")
    watch, names = {}, {}
    for f in (addon_dir(cfg).parents[2] / "WTF" / "Account").glob("*/SavedVariables/Goldfang.lua"):
        try:
            saved = load_savedvariables(f)
        except Exception:  # noqa: BLE001  (being written, or not a save file)
            continue
        watch.update(watched(saved))
        names.update(saved_names(saved))
    con = connect_ro(db, timeout=5)
    try:
        names = {**dict(con.execute("SELECT item_id, name FROM items WHERE name IS NOT NULL")), **names}
        mine = [a for a in your_auctions(con) if not (a.get("expires") and a["expires"] <= now)]
        out.update(watching=len(watch), auctions=len(mine), name=lambda i: names.get(i) or f"Item {i}")
        if not (opts["cheap"] and watch) and not (opts["undercut"] and mine):
            return out   # (nothing to look for: no download)
        if not houses(con, root, cfg):
            return dict(out, note="Open the auction house in the game once so Goldfang can find yours.")
        region, feed = resolve_region(cfg, con), {}
        if (cfg.get("prices") or {}).get("feed", True):
            if fetch:
                try:
                    F.fetch(region, (cfg.get("share") or {}).get("server", S.DEFAULT_SERVER), root)
                except Exception:  # noqa: BLE001  (no network, or the feed held back: the last one, while it's fresh)
                    pass
            feed = F.load(region, root)
        yours = houses(con, root, cfg, feed)
        fresh = False
        for h in yours:
            rows, at = prices(con, feed, h["house"])
            fresh = fresh or now - at <= FRESH
            got = (cheap(watch, rows, at, now) if opts["cheap"] else []) + \
                (undercut([a for a in mine if a["character"] in h["characters"]], rows, at, now) if opts["undercut"] else [])
            for a in got:
                a["key"] += f":{h['house']}"
                if len(yours) > 1:
                    a["where"] = h["ruleset"]
            out["found"] += got
        if not fresh:
            out["note"] = "Couldn't get fresh prices just now. Goldfang tries again in half an hour."
        return out
    finally:
        con.close()


def check(root: Path, settings: dict, notify, post=_post, now: float | None = None) -> list[dict]:
    """one look: what's new is said through notify(title, text) and your Discord channel. Returns what was said"""
    now = int(now or time.time())
    st = load(root)
    got = look(root, options(settings), now=now)
    # (prices too old to judge: what was true stays as it was, or it would all be said again when they're back)
    say, said = ([], st.get("said") or {}) if got["note"] else decide(got["found"], st.get("said") or {}, now)
    # (only counted, "and 3 more": named at the next look. Your channel names MAX_LINES; without one, what fits Windows' box)
    limit = None if webhook(root) else NOTE_MAX
    for a in say[named(say, got["name"], limit):]:
        was = (st.get("said") or {}).get(a["key"])
        said.pop(a["key"])
        if was:
            said[a["key"]] = was
    new = {"checked": now, "watching": got["watching"], "auctions": got["auctions"], "note": got["note"] or None, "said": said}
    if say:
        title, text = message(say, got["name"], limit)
        new["recent"] = ([{"t": now, "title": title, "text": text}] + (st.get("recent") or []))[:RECENT]
    keep(root, **new)   # (before it's sent: said once, whatever happens to the sending)
    if say:
        notify(*message(say, got["name"], NOTE_MAX))
    to_discord(root, message(say, got["name"]), notify, post, now)
    return say


def to_discord(root: Path, msg: tuple[str, str] | None, notify, post=_post, now: float | None = None) -> str:
    """msg to your channel, after one Discord couldn't take last time (while it's still news). "" with no channel set"""
    now = int(now or time.time())
    url = webhook(root)
    if not url:
        return ""
    late = load(root).get("later")
    waiting = [(late["title"], late["text"], late["t"])] if isinstance(late, dict) and now - (late.get("t") or 0) <= FRESH else []
    if msg:
        waiting.append((*msg, now))
    how = ""
    left = None
    for title, text, t in waiting:
        how = send_discord(url, title, text, post)
        if how == "gone":
            keep(root, hook_dp=None, hook_end=None, later=None, gone=now)
            notify("Goldfang", "Discord says your alert channel's webhook is gone, so alerts stopped going there. "
                               "You can add a new one on the Alerts page.")
            return how
        if how == "later":
            left = {"title": title, "text": text, "t": t}   # (the newest of them)
    keep(root, later=left)
    return how


def main() -> int:
    """what it would say now; read only, nothing downloaded or sent and no state kept"""
    from .paths import project_root
    got = look(project_root(), {"on": True, "cheap": True, "undercut": True}, fetch=False)
    print(f"{got['watching']} watched, {got['auctions']} auctions up. {got['note']}")
    msg = message(decide(got["found"], {})[0], got["name"])
    print("\n".join(msg) if msg else "nothing to say")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
