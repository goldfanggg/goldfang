"""Ingest copied SavedVariables / AppHelper files into SQLite. Idempotent: re-running on the
same files inserts nothing new."""
from __future__ import annotations

import collections
import csv
import datetime as dt
import io
import json
import re
import sqlite3
import time
from pathlib import Path

from .apphelper import FIELD_TO_SOURCE, SCALED_BY_1000, load_appdata
from .luasv import load_savedvariables

# ----------------------------------------------------------------------------- AppHelper


def ingest_apphelper(con: sqlite3.Connection, run_id: int, path: Path) -> dict:
    added = skipped = 0
    for b in load_appdata(path):
        if not b.tag.startswith("AUCTIONDB_"):
            continue
        cur = con.execute("INSERT OR IGNORE INTO apphelper_blocks(tag, realm, download_time, n_rows, run_id) VALUES (?,?,?,?,?)",
                          (b.tag, b.realm, b.download_time, len(b.rows), run_id))
        if cur.rowcount == 0:
            skipped += 1
            continue
        block_id = cur.lastrowid
        rows = []
        for item, vals in b.rows.items():
            for f, v in vals.items():
                src = FIELD_TO_SOURCE.get(f)
                if src:
                    rows.append((block_id, item, src, v / 1000 if f in SCALED_BY_1000 else v))
        con.executemany("INSERT OR IGNORE INTO apphelper_values VALUES (?,?,?,?)", rows)
        added += 1
    return {"blocks_added": added, "blocks_already_had": skipped}


# ----------------------------------------------------------------------------- TSM accounting + gold

_CSV_TABLES = {
    "csvSales": ("tsm_sales", ["itemString", "stackSize", "quantity", "price", "otherPlayer", "player", "time", "source"]),
    "csvBuys": ("tsm_buys", ["itemString", "stackSize", "quantity", "price", "otherPlayer", "player", "time", "source"]),
    "csvExpired": ("tsm_expired", ["itemString", "stackSize", "quantity", "player", "time"]),
    "csvCancelled": ("tsm_cancelled", ["itemString", "stackSize", "quantity", "player", "time"]),
    "csvIncome": ("tsm_income", ["type", "amount", "otherPlayer", "player", "time"]),
    "csvExpense": ("tsm_expense", ["type", "amount", "otherPlayer", "player", "time"]),
}
_INT_COLS = {"stackSize", "quantity", "price", "time", "amount"}


def parse_tsm_csv(text: str, expected: list[str]) -> list[tuple]:
    if not text:
        return []
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if header != expected:
        raise ValueError(f"unexpected TSM CSV header {header}, expected {expected}")
    out = []
    for row in reader:
        if len(row) != len(expected):
            continue
        out.append(tuple(int(v) if c in _INT_COLS else v for c, v in zip(expected, row)))
    return out


def insert_with_multiplicity(con, table: str, realm: str, rows: list[tuple], run_id: int) -> int:
    """Insert rows keeping the max multiplicity ever seen: identical rows get dup_index 0..k-1."""
    counts = collections.Counter(rows)
    n_cols = len(rows[0]) + 3 if rows else 0
    ph = ",".join("?" * n_cols)
    before = con.total_changes
    for row, k in counts.items():
        con.executemany(f"INSERT OR IGNORE INTO {table} VALUES ({ph})",
                        [(realm, *row, i, run_id) for i in range(k)])
    return con.total_changes - before


def ingest_tsm(con: sqlite3.Connection, run_id: int, path: Path) -> dict:
    db = load_savedvariables(path)["TradeSkillMasterDB"]
    stats = collections.Counter()
    for key, val in db.items():
        if not isinstance(key, str) or key.count("@") < 3:
            continue
        scope, scope_key, ns, name = key.split("@", 3)
        if scope == "r" and ns == "internalData" and name in _CSV_TABLES:
            table, cols = _CSV_TABLES[name]
            rows = parse_tsm_csv(val or "", cols)
            stats[f"{table}_new"] += insert_with_multiplicity(con, table, scope_key, rows, run_id)
            stats[f"{table}_in_file"] += len(rows)
        elif scope == "c" and ns == "internalData" and name == "auctionSaleHints" and isinstance(val, dict):
            char = scope_key.rsplit(" - ", 1)[0]
            rows = []
            for hint, t in val.items():
                parts = str(hint).split("\x01")   # name \1 itemString \1 quantity \1 buyout
                if len(parts) == 4 and parts[2].isdigit() and parts[3].isdigit() and isinstance(t, (int, float)):
                    rows.append((char, parts[1], int(parts[2]), int(parts[3]), int(t)))
            before = con.total_changes
            con.executemany("INSERT OR IGNORE INTO tsm_post_hints VALUES (?,?,?,?,?)", rows)
            stats["post_hints_new"] += con.total_changes - before
        elif scope == "s" and ns == "internalData" and name in ("goldLog", "money"):
            parts = scope_key.split(" - ")
            if len(parts) < 3:
                continue
            char, realm = " - ".join(parts[:-2]), parts[-1]
            if name == "goldLog" and val:
                pts = [tuple(int(x) for x in ln.split(",")) for ln in str(val).splitlines()[1:] if ln.strip()]
                before = con.total_changes
                con.executemany("INSERT OR IGNORE INTO gold_log VALUES (?,?,?,?)", [(char, realm, m, c) for m, c in pts])
                stats["gold_log_new"] += con.total_changes - before
            elif name == "money" and isinstance(val, (int, float)):
                upd = db.get(f"s@{scope_key}@internalData@goldLogLastUpdate")
                if isinstance(upd, (int, float)):
                    con.execute("INSERT OR IGNORE INTO gold_observations VALUES (?,?,?,?)", (char, "tsm", int(upd), int(val)))
    return dict(stats)


# ----------------------------------------------------------------------------- other addons' gold


def ingest_datastore_gold(con, datastore_path: Path, characters_path: Path) -> int:
    ids = load_savedvariables(datastore_path).get("DataStore_CharacterIDs", {})
    info = load_savedvariables(characters_path).get("DataStore_Characters_Info", [])
    n = 0
    for key, idx in (ids.get("Set") or {}).items():
        row = info[idx - 1] if isinstance(info, list) and idx <= len(info) else (info.get(idx) if isinstance(info, dict) else None)
        if not row or "money" not in row or "lastLogoutTimestamp" not in row:
            continue
        char = key.split(".", 2)[-1]
        cur = con.execute("INSERT OR IGNORE INTO gold_observations VALUES (?,?,?,?)",
                          (char, "datastore", int(row["lastLogoutTimestamp"]), int(row["money"])))
        n += cur.rowcount
    return n


def _live(r) -> tuple[int | None, int | None]:
    """A live price from the saved data: (price, at). Goldfang 0.23+ saves "price:at" or "price:at:qty" (2026-11-21
    memory pass); older saved data a table {price, at, q}."""
    if isinstance(r, str):
        parts = r.split(":")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            return int(parts[0]), int(parts[1])
    elif isinstance(r, dict) and r.get("price") and r.get("at"):
        return int(r["price"]), int(r["at"])
    return None, None


def _fields(s: str, n: int = 14) -> list:
    return (s.split(";") + [""] * n)[:n]


def _num(v):
    if v in ("", None):
        return None
    try:
        f = float(v)
    except ValueError:
        return None
    return int(f) if f == int(f) else f


def _counts(v: str) -> dict:
    out = {}
    for part in (v or "").split(","):
        if ":" in part:
            k, n = part.split(":", 1)
            if k.strip().isdigit() and _num(n) is not None:
                out[int(k)] = _num(n)
    return out


def minute_row(r):
    """the addon's per-minute row: a string "t;c;f;x;m;z;d;s;tp;sn;op" since 2026-11-27 (Core.lua ns.MinuteString: a
    table each was ~650 bytes in the game), a table before; as a dict. 2026-12-07: ";rx;g;gi" after it (the rested XP
    used that minute, the group's size, in an instance the members in it with you; None where the row has none or the
    game hid it), and the empty fields at the end left off"""
    if not isinstance(r, str):
        return r
    f = _fields(r)
    return {"t": _num(f[0]), "c": f[1] or None, "f": _num(f[2]), "x": _num(f[3]), "m": _num(f[4]), "z": f[5] or None,
            "d": _num(f[6]), "s": _num(f[7]), "tp": _num(f[8]), "sn": _num(f[9]), "op": _num(f[10]),
            "rx": _num(f[11]), "g": _num(f[12]), "gi": _num(f[13])}


def loot_row(r):
    """the addon's loot window: a string "t;c;k;coin;z;id:n,..;npc:n,.." since 2026-11-27 (ns.LootString), a table before"""
    if not isinstance(r, str):
        return r
    f = _fields(r)
    return {"t": _num(f[0]), "c": f[1] or None, "k": f[2] or None, "coin": _num(f[3]), "z": f[4] or None,
            "items": _counts(f[5]), "n": _counts(f[6]) or None}


def ingest_addon(con, path: Path) -> dict:
    """Our addon's save data (GoldfangDB; LedgerwrightDB before the 2026-11-15 rename): sessions, gathering log,
    deposits, auctions. Character keys are 'Name - Realm'. Every log row is keyed, so reading the same records from
    both files adds nothing."""
    sv = load_savedvariables(path)
    db = sv.get("GoldfangDB") or sv.get("LedgerwrightDB") or {}
    # Ledgerwright 0.1.0 logged first names only ("Tarn"); map them to the full name other sources use.
    known = {r[0] for r in con.execute("SELECT DISTINCT character FROM gold_observations")}
    def char(k):
        name = str(k or "").rsplit(" - ", 1)[0]
        if " " not in name:
            full = [n for n in known if n.startswith(name + " ")]
            if len(full) == 1:
                return full[0]
        return name
    rows = lambda x: x if isinstance(x, list) else list((x or {}).values())
    stats = collections.Counter()
    from .advisor import total_xp

    def xp_total(level, xp):
        try:
            return total_xp(int(level), int(xp)) if level is not None and xp is not None else None
        except KeyError:   # beyond the table (level 40+)
            return None
    # the addon's own Lua errors in the last day (it keeps them in LedgerwrightDB.errors): into the run log
    recent = [e for e in rows(db.get("errors")) if isinstance(e, dict) and time.time() - float(e.get("t") or 0) < 86400]
    if recent:
        stats["addon_errors_24h"] = len(recent)
        stats["addon_error_latest"] = str(max(recent, key=lambda e: float(e.get("t") or 0)).get("m"))[:200]
    for s in rows(db.get("sessions")):
        if isinstance(s, dict) and s.get("start"):
            cur = con.execute("""INSERT INTO addon_sessions (character, start, stop, start_money, stop_money, unclean, level, zone,
                                     start_level, start_xp_total, stop_level, stop_xp_total, field_seconds, field_money, market_money)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                 ON CONFLICT(character, start) DO UPDATE SET stop=excluded.stop, stop_money=excluded.stop_money,
                                 unclean=excluded.unclean, stop_level=excluded.stop_level, stop_xp_total=excluded.stop_xp_total,
                                 field_seconds=excluded.field_seconds, field_money=excluded.field_money, market_money=excluded.market_money
                                 WHERE stop IS NOT excluded.stop OR stop_xp_total IS NOT excluded.stop_xp_total
                                    OR field_seconds IS NOT excluded.field_seconds""",
                              (char(s.get("char")), int(s["start"]), s.get("stop"), s.get("startMoney"), s.get("stopMoney"),
                               int(bool(s.get("unclean"))), s.get("level"), s.get("zone"),
                               s.get("startLevel"), xp_total(s.get("startLevel"), s.get("startXP")),
                               s.get("stopLevel"), xp_total(s.get("stopLevel"), s.get("stopXP")),
                               s.get("fieldSecs"), s.get("fieldMoney"), s.get("marketMoney")))
            stats["sessions"] += cur.rowcount
    stats["sessions_repaired"] = repair_session_ends(con)
    for g in rows(db.get("gathered")):
        if isinstance(g, dict) and g.get("item"):
            stats["gathered"] += con.execute("INSERT OR IGNORE INTO addon_gathered VALUES (?,?,?,?,?)",
                                             (char(g.get("char")), int(g["t"]), int(g["item"]), int(g["qty"]), g.get("zone"))).rowcount
    for d in rows(db.get("deposits")):
        if isinstance(d, dict) and d.get("copper") is not None:
            stats["deposits"] += con.execute("INSERT OR IGNORE INTO addon_deposits VALUES (?,?,?,?)",
                                             (char(d.get("char")), int(d["t"]), d.get("auctionID"), int(d["copper"]))).rowcount
    # activity log: minutes, quest turn-ins, loot
    for r in rows(db.get("minutes")):
        r = minute_row(r)
        if isinstance(r, dict) and r.get("t"):
            stats["minutes"] += con.execute("INSERT OR IGNORE INTO addon_minutes (character, t, field_secs, xp, money, zone, "
                                            "dungeon, mobs_seen, mobs_tapped, mobs_samples, players_near, rested_xp, party, "
                                            "party_inside) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                            (char(r.get("c")), int(r["t"]), int(r.get("f") or 0), int(r.get("x") or 0),
                                             int(r.get("m") or 0), r.get("z"), 1 if r.get("d") else 0,
                                             r.get("s"), r.get("tp"), r.get("sn"), r.get("op"),
                                             r.get("rx"), r.get("g"), r.get("gi"))).rowcount
    for r in rows(db.get("quests")):
        if isinstance(r, dict) and r.get("q"):
            stats["quests"] += con.execute("INSERT OR IGNORE INTO addon_quests VALUES (?,?,?,?,?)",
                                           (char(r.get("c")), int(r["t"]), int(r["q"]), r.get("x"), r.get("m"))).rowcount
    for r in rows(db.get("loot")):
        r = loot_row(r)
        if isinstance(r, dict) and r.get("t"):
            c, t, k, z = char(r.get("c")), int(r["t"]), str(r.get("k") or "other"), r.get("z")
            # the mobs this window came from: {npc: corpses}; one kind of mob -> its drops are attributable to it
            npcs = {int(n): int(q) for n, q in (r.get("n") or {}).items()} if isinstance(r.get("n"), dict) else {}
            npc = next(iter(npcs)) if len(npcs) == 1 else None
            sql = "INSERT OR IGNORE INTO addon_loot (character, t, kind, item_id, qty, zone, npc) VALUES (?,?,?,?,?,?,?)"
            for iid, q in (r.get("items") or {}).items():
                stats["loot"] += con.execute(sql, (c, t, k, int(iid), int(q), z, npc)).rowcount
            if r.get("coin"):
                con.execute(sql, (c, t, k, 0, int(r["coin"]), z, npc))
            if npcs:
                con.execute(sql, (c, t, k, -1, sum(npcs.values()), z, npc))   # corpses looted in this window
    for r in rows(db.get("outcomes")):
        if isinstance(r, dict) and r.get("k") and r.get("r") in ("sold", "expired", "cancelled"):
            if r["r"] == "sold" and not r.get("m"):
                continue   # a sold mail whose gold you'd taken: logged already, with its money (Ledgerwright < 0.11)
            stats["outcomes"] += con.execute("INSERT OR IGNORE INTO addon_outcomes VALUES (?,?,?,?,?,?,?)",
                                             (char(r.get("c")), str(r["k"]), int(r.get("t") or 0), r.get("i"), r.get("q"),
                                              r["r"], r.get("m"))).rowcount
    # ...and the ones logged before this check (they doubled sales counts and broke the export, 2026-11-13)
    stats["outcomes_dupes_removed"] = con.execute(
        "DELETE FROM addon_outcomes WHERE result='sold' AND money IS NULL").rowcount
    stats.setdefault("vendor_sales", 0)
    for r in rows(db.get("vendorSales")):
        if isinstance(r, dict) and r.get("i") and r.get("q") and r.get("m"):
            stats["vendor_sales"] += con.execute("INSERT OR IGNORE INTO addon_vendor_sales VALUES (?,?,?,?,?)",
                                                 (char(r.get("c")), int(r["t"]), int(r["i"]), int(r["q"]), int(r["m"]))).rowcount
    stats.setdefault("purchases", 0)
    for r in rows(db.get("purchases")):
        if isinstance(r, dict) and r.get("i") and r.get("q") and r.get("u") is not None:
            stats["purchases"] += con.execute(
                "INSERT OR IGNORE INTO addon_purchases (character, t, item_id, qty, unit, source, expect) VALUES (?,?,?,?,?,?,?)",
                (char(r.get("c")), int(r.get("t") or 0), int(r["i"]), int(r["q"]), int(r["u"]), str(r.get("s") or "plan"),
                 int(r["e"]) if isinstance(r.get("e"), (int, float)) else None)).rowcount
    for e in rows(db.get("errors")):
        if isinstance(e, dict) and e.get("m"):
            con.execute("INSERT INTO addon_errors VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET n = MAX(n, excluded.n), "
                        "t = MAX(t, excluded.t)", (str(e["m"])[:500], str(e.get("v") or ""), int(e.get("n") or 1), int(e.get("t") or 0)))
    # the reports you wrote in game (Report.lua, 2026-11-28): kept here; sent only those you ticked (share.send_reports)
    for r in rows(db.get("reports")):
        if isinstance(r, dict) and r.get("id") and r.get("what") and str(r["id"]).isalnum():
            ctx = [str(x) for x in rows(r.get("ctx"))][:80]
            con.execute("INSERT INTO addon_reports VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET send = excluded.send",
                        (str(r["id"])[:32], int(r.get("t") or 0), str(r.get("kind") or "bug"), str(r.get("v") or ""),
                         str(r["what"])[:2000], str(r.get("expected") or "")[:1000], json.dumps(ctx), 1 if r.get("send") else 0))
    stats.setdefault("live_prices", 0)
    # (db.live: the Normal ruleset's auction house, as before the split; db.liveSets[ruleset] each other ruleset's,
    # 2026-11-27: each ruleset has its own auction house)
    live_sets = [("Normal", db.get("live"))] + [(str(rs), t) for rs, t in (db.get("liveSets") or {}).items() if rs != "Normal"]
    for rs, table in live_sets:
        for iid, r in (table or {}).items() if isinstance(table, dict) else ():
            price, at = _live(r)
            if price and at and str(iid).isdigit():
                stats["live_prices"] += con.execute("INSERT OR IGNORE INTO addon_live (item_id, t, price, ruleset) VALUES (?,?,?,?)",
                                                    (int(iid), at, price, rs)).rowcount
    stats.setdefault("scan_rows", 0)
    for sc in rows(db.get("scans")):
        if isinstance(sc, dict) and sc.get("t") and isinstance(sc.get("d"), str):
            out = []
            for part in sc["d"].split(";"):
                bits = part.split(":")
                if len(bits) == 3 and bits[0].isdigit() and bits[1].isdigit():
                    out.append((int(sc["t"]), int(bits[0]), int(bits[1]), int(bits[2]) if bits[2].isdigit() else None, sc.get("mode"),
                                str(sc.get("r") or "Normal")))   # (r: the ruleset whose AH it was; none = Normal)
            stats["scan_rows"] += con.executemany("INSERT OR IGNORE INTO addon_scans (t, item_id, min, qty, mode, ruleset) "
                                                  "VALUES (?,?,?,?,?,?)", out).rowcount
    # oldest first, so a character keyed under both its old realm ("... PvE") and "" (GetRealmName is "" on Forever now)
    # keeps its newest row: the one with its ruleset (2026-11-27, wowgold.rulesets)
    chars_in = [(k, r) for k, r in (db.get("chars") or {}).items() if isinstance(r, dict)]
    for key, r in sorted(chars_in, key=lambda kr: kr[1].get("t") if isinstance(kr[1].get("t"), (int, float)) else 0):
        mode = r.get("mode")
        con.execute("INSERT OR REPLACE INTO addon_characters (character, faction, race, class, realm, level, t, region, "
                    "ruleset, game_mode) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (char(key), {"Horde": "H", "Alliance": "A"}.get(r.get("faction"), r.get("faction")), r.get("race"),
                     r.get("class"), r.get("realm"), r.get("level"), r.get("t"),
                     # (only a region there is: it goes into web addresses and file names; 2026-11-29, the security pass)
                     r.get("region") if r.get("region") in ("us", "eu", "kr", "tw") else None,
                     r.get("ruleset") if isinstance(r.get("ruleset"), str) and r.get("ruleset") else None,
                     int(mode) if isinstance(mode, (int, float)) and not isinstance(mode, bool) else None))
    stats.update(ingest_learning(con, db))
    from . import slowspots   # (Goldfang's slow moments in game, Speed.lua: kept here, shown in the window)
    for k, v in slowspots.ingest(con, db).items():   # (a count and a line: set, not added)
        stats[k] = v
    stats.update(ingest_map_yards(con, db))
    stats.update(ingest_trainer_lists(con, db))
    # auctions: the file holds the current state per character, so replace that character's rows
    for key, auctions in (db.get("auctions") or {}).items():
        c = char(key)
        con.execute("DELETE FROM addon_auctions WHERE character=?", (c,))
        for aid, a in (auctions or {}).items():
            if isinstance(a, dict) and a.get("item") and a.get("qty"):
                con.execute("""INSERT OR REPLACE INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status,
                               posted_at, expires_at, updated_at, posted_qty) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (c, int(aid), int(a["item"]), int(a["qty"]), a.get("buyout"), str(a.get("status") or "active"),
                             a.get("posted"), a.get("expires"), a.get("t"), a.get("pq")))
                stats["auctions"] += 1
    return dict(stats)


ingest_ledgerwright = ingest_addon   # the old name

PATH_GRID = 200   # the addon's Paths.lua: squares per map side


def ingest_map_yards(con, db: dict) -> dict:
    """Each map's size in yards as the game gave it (GoldfangDB.mapYards: map -> "width,height", Pins.lua), kept:
    the levelling route's walking times (wowgold.guide.walk_min)."""
    rows = []
    for m, raw in (db.get("mapYards") or {}).items():
        try:
            w, h = (float(v) for v in str(raw).split(","))
        except ValueError:
            continue
        if w > 0 and h > 0:
            rows.append((int(float(m)), w, h))
    if rows:
        con.executemany("INSERT OR REPLACE INTO map_yards VALUES (?, ?, ?)", rows)
    return {"map_sizes": len(rows)} if rows else {}


TRAINER_KEY = re.compile(r"^[A-Z]+:[A-Za-z]+$")              # "PALADIN:Scourge" (a race the game didn't give: "?", left out)
TRAINER_ROW = re.compile(r"^(\d+):(\d+)(?::(.*))?$")          # "level:cost[:u][:req;req]"


# a row keyed by the trainer line's kind where its rank goes ("Battle Shout|available"): Goldfang before 0.29.30 read
# Forever's trainer window the wrong way round (its ranks lost, one row per spell and kind). Never kept nor shipped: a
# part list stops the full Classic one filling in (2026-12-05)
TRAINER_KINDS = {"available", "unavailable", "used", "header"}


def ingest_trainer_lists(con, db: dict) -> dict:
    """Your class trainers' lists as Goldfang read them (GoldfangDB.trainerLists["PALADIN:Scourge"] = {at, s = {["Holy
    Strike|Rank 2"] = "level:cost[:u][:req;req]"}}), kept per class and race for every character of it (Quests.lua
    trainerLists). The "u" mark (the character who opened the window knew it) is one character's, so it's dropped; the
    newest visit wins per spell, whichever account's saved data it came from."""
    rows = []
    for key, rec in (db.get("trainerLists") or {}).items():
        if not (isinstance(key, str) and TRAINER_KEY.match(key) and isinstance(rec, dict)):
            continue
        at = rec.get("at")
        at = int(at) if isinstance(at, (int, float)) and not isinstance(at, bool) else 0
        spells = rec.get("s")
        for spell, raw in (spells.items() if isinstance(spells, dict) else ()):
            m = TRAINER_ROW.match(raw) if isinstance(raw, str) else None
            if not (isinstance(spell, str) and "|" in spell and m) or spell.rsplit("|", 1)[1] in TRAINER_KINDS:
                continue
            rest = m.group(3) or ""
            if rest == "u" or rest.startswith("u:"):   # (what it needs first follows the mark, Goldfang 2026-11-28 on)
                rest = rest[2:]
            rows.append((key, spell, int(m.group(1)), int(m.group(2)), rest, at))
    if rows:
        con.executemany("INSERT INTO addon_trainer_lists VALUES (?,?,?,?,?,?) ON CONFLICT (class_race, spell_key) DO UPDATE "
                        "SET level = excluded.level, cost = excluded.cost, reqs = excluded.reqs, seen_at = excluded.seen_at "
                        "WHERE excluded.seen_at >= addon_trainer_lists.seen_at", rows)
    return {"trainer_spells": len(rows)} if rows else {}


def trainer_lists(con) -> dict:
    """{ "PALADIN:Scourge": {"Holy Strike|Rank 2": "12:800[:req;req]"} }: the recorded lists, as Quests.lua ships them."""
    out = {}
    try:
        for key, spell, level, cost, reqs in con.execute(
                "SELECT class_race, spell_key, level, cost, reqs FROM addon_trainer_lists ORDER BY class_race, spell_key"):
            if spell.rsplit("|", 1)[-1] in TRAINER_KINDS:
                continue
            out.setdefault(key, {})[spell] = f"{int(level)}:{int(cost)}" + (f":{reqs}" if reqs else "")
    except sqlite3.OperationalError:   # (a database from before the table)
        return {}
    return out


def ingest_learning(con, db: dict) -> dict:
    """What Goldfang learned from your play (GoldfangDB.paths, .learn: the current state, so the tables are replaced): the
    walked squares and ways out per map, where mobs were looted, where NPCs and objects stood, quest minutes, skips and
    stalls. Nothing in it names you."""
    paths, learn = db.get("paths") or {}, db.get("learn") or {}
    if not (paths or learn):
        return {}
    import re
    n2 = PATH_GRID * PATH_GRID
    edges, doors = [], []
    for m, rec in (paths.get("maps") or {}).items():
        # a map's squares as a table ("e"), or packed as the addon saves them since 2026-12-10 ("es": "key:count,...")
        es = (rec or {}).get("es")
        packed = re.findall(r"(\d+):(\d+)", es) if isinstance(es, str) else []
        for k, n in list(((rec or {}).get("e") or {}).items()) + packed:
            k = int(float(k))
            edges.append((int(m), k // n2, k % n2, int(n)))
        for c, n in ((rec or {}).get("d") or {}).items():
            doors.append((int(m), int(float(c)), int(n)))
    mobs = [(int(npc), int(a), float(x), float(y)) for npc, raw in (learn.get("mob") or {}).items()
            for a, x, y in re.findall(r"(\d+):([\d.]+),([\d.]+)", str(raw))]
    places = []
    for kind, key in (("n", "npc"), ("o", "obj")):
        for i, raw in (learn.get(key) or {}).items():
            # "area:x,y;area:x,y" (the last few places, 2026-11-22 review: one looted object of several hid the rest; a
            # place from before is one "area:x,y"), ":i" after one when it was found indoors (quest givers inside
            # buildings)
            for part in str(raw).split(";"):
                m = re.match(r"^(\d+):([\d.]+),([\d.]+)(:i)?$", part)
                if m:
                    places.append((kind, int(i), int(m.group(1)), float(m.group(2)), float(m.group(3)), 1 if m.group(4) else 0))
    quests = {}
    # (quest times and stalls only from Goldfang's idle rule on, learn.qv 2: before it the clock ran while you idled,
    # 2026-11-25; the game sets the old ones aside at its next login)
    timed = (learn.get("qv") or 0) >= 2
    for q, raw in ((learn.get("qmin") or {}) if timed else {}).items():
        quests.setdefault(int(q), [None, None, None])[0] = str(raw)
    for q, n in (learn.get("skip") or {}).items():
        quests.setdefault(int(q), [None, None, None])[1] = int(n)
    from .guide import middle_minutes
    for q, raw in ((learn.get("stuck") or {}) if timed else {}).items():
        # the typical stall (2026-11-22, the owner: "use the typical stall rather than the longest"): the middle of the
        # last few ("m,m,m"; a plain number from before reads as one), as the game's ns.LearnedStall
        m = middle_minutes(raw)
        if m is not None:
            quests.setdefault(int(q), [None, None, None])[2] = int(m)
    for table, rows, cols in (("learn_paths", edges, ""), ("learn_doors", doors, ""), ("learn_mobs", mobs, ""),
                              ("learn_places", places, " (kind, id, area, x, y, inside)"),
                              ("learn_quests", [(q, *v) for q, v in quests.items()], "")):
        con.execute(f"DELETE FROM {table}")
        if rows:
            ph = ",".join("?" * len(rows[0]))
            con.executemany(f"INSERT OR REPLACE INTO {table}{cols} VALUES ({ph})", rows)
    return {"learned_path_edges": len(edges), "learned_doors": len(doors), "learned_mob_points": len(mobs),
            "learned_places": len(places), "learned_quests": len(quests)}


def repair_session_ends(con) -> int:
    """Sessions whose end was recorded during logout read 0 money and sometimes a lower level (Forever's API during
    PLAYER_LOGOUT; fixed in Goldfang 0.15.1). Money and level don't change while you're logged out, so the next session's
    start is the true end. Run after every ingest: the save file still holds the bad values, and re-reading it would
    put them back. Returns how many rows were repaired."""
    rows = con.execute("SELECT character, start, start_money, stop_money, start_level, stop_level, start_xp_total, stop_xp_total "
                       "FROM addon_sessions WHERE stop IS NOT NULL ORDER BY character, start").fetchall()
    n = 0
    for (ch, st, sm, em, sl, el, sx, ex), nxt in zip(rows, rows[1:] + [None]):
        if not nxt or nxt[0] != ch:
            continue
        bad_money = em == 0 and (sm or 0) > 0 and (nxt[2] or 0) > 0
        bad_level = el is not None and sl is not None and el < sl
        if bad_money or bad_level:
            con.execute("UPDATE addon_sessions SET stop_money=?, stop_level=?, stop_xp_total=? WHERE character=? AND start=?",
                        (nxt[2] if bad_money else em, nxt[4] if bad_level else el, nxt[6] if bad_level else ex, ch, st))
            n += 1
    return n


def ingest_datastore_played(con, datastore_path: Path, characters_path: Path) -> int:
    ids = load_savedvariables(datastore_path).get("DataStore_CharacterIDs", {})
    info = load_savedvariables(characters_path).get("DataStore_Characters_Info", [])
    n = 0
    for key, idx in (ids.get("Set") or {}).items():
        row = info[idx - 1] if isinstance(info, list) and idx <= len(info) else (info.get(idx) if isinstance(info, dict) else None)
        if not row or "played" not in row or "lastLogoutTimestamp" not in row:
            continue
        level = int(row["BaseInfo"]) & 0x7F if isinstance(row.get("BaseInfo"), int) else None
        char = key.split(".", 2)[-1]
        n += con.execute("INSERT OR IGNORE INTO character_played VALUES (?,?,?,?)",
                         (char, int(row["lastLogoutTimestamp"]), int(row["played"]), level)).rowcount
        if "XP" in row and "maxXP" in row:
            con.execute("INSERT OR IGNORE INTO character_xp VALUES (?,?,?,?,?,?)",
                        (char, int(row["lastLogoutTimestamp"]), level, int(row["XP"]), int(row["maxXP"]), int(row["played"])))
    return n


def _slots(container):
    if isinstance(container, dict):
        container = list(container.values())
    for s in container or []:
        if isinstance(s, dict) and "itemID" in s:
            yield s
        elif isinstance(s, (list, dict)):
            yield from _slots(s.get("slots") if isinstance(s, dict) and "slots" in s else s)


def ingest_syndicator_inventory(con, path: Path, observed_at: int) -> int:
    """Tradable item counts per character and location. Bound items are skipped."""
    chars = (load_savedvariables(path).get("SYNDICATOR_DATA") or {}).get("Characters") or {}
    rows = []
    for key, c in chars.items():
        if not isinstance(c, dict):
            continue
        char = (c.get("details") or {}).get("character") or key.rsplit("-", 1)[0]
        for loc, src in (("bags", c.get("bags")), ("bank", c.get("bankTabs") or c.get("bank")),
                         ("mail", c.get("mail")), ("auctions", c.get("auctions"))):
            totals = collections.Counter()
            for s in _slots(src):
                if not s.get("isBound"):
                    totals[int(s["itemID"])] += int(s.get("itemCount", 1))
            rows += [(char, observed_at, loc, iid, q) for iid, q in totals.items()]
    before = con.total_changes
    con.executemany("INSERT OR IGNORE INTO inventory_snapshots VALUES (?,?,?,?,?)", rows)
    return con.total_changes - before


def ingest_syndicator_gold(con, path: Path, observed_at: int) -> int:
    chars = (load_savedvariables(path).get("SYNDICATOR_DATA") or {}).get("Characters") or {}
    n = 0
    for key, c in chars.items():
        if isinstance(c, dict) and isinstance(c.get("money"), (int, float)):
            char = (c.get("details") or {}).get("character") or key.rsplit("-", 1)[0]
            # Only record when the balance changed since the last Syndicator observation.
            last = con.execute("SELECT copper FROM gold_observations WHERE character=? AND source='syndicator' "
                               "ORDER BY observed_at DESC LIMIT 1", (char,)).fetchone()
            if last is None or last[0] != int(c["money"]):
                n += con.execute("INSERT OR IGNORE INTO gold_observations VALUES (?,?,?,?)",
                                 (char, "syndicator", observed_at, int(c["money"]))).rowcount
    return n


# ----------------------------------------------------------------------------- AuctionatorInsights / Auctionator


def ingest_auctionator_insights(con, path: Path, observed_at: int) -> dict:
    db = load_savedvariables(path).get("AuctionInsightsDB") or {}
    stats = collections.Counter()
    for realm, r in (db.get("sales") or {}).items():
        for name, it in (r.get("items") or {}).items():
            key = str(it["id"]) if it.get("id") else f"name:{name}"
            vals = (it.get("id"), it.get("n", name), it.get("q"), it.get("gross", 0), it.get("net", 0), it.get("sales", 0),
                    it.get("units", 0), it.get("posted", 0), it.get("expired", 0), it.get("cancelled", 0), it.get("last"))
            prev = con.execute("SELECT item_id,name,quality,gross,net,sales,units,posted,expired,cancelled,last_sale "
                               "FROM auctionator_item_stats WHERE realm=? AND item_key=? ORDER BY observed_at DESC LIMIT 1",
                               (realm, key)).fetchone()
            if prev is None or tuple(prev) != vals:
                con.execute("INSERT OR IGNORE INTO auctionator_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (realm, key, observed_at, *vals))
                stats["item_rows"] += 1
        for day, d in (r.get("days") or {}).items():
            date = (dt.date(1970, 1, 1) + dt.timedelta(days=int(day))).isoformat()
            con.execute("INSERT INTO auctionator_daily VALUES (?,?,?,?,?) ON CONFLICT(realm, day) DO UPDATE SET "
                        "net=excluded.net, units=excluded.units, observed_at=excluded.observed_at "
                        "WHERE net IS NOT excluded.net OR units IS NOT excluded.units",
                        (realm, date, d.get("net"), d.get("units"), observed_at))
            stats["days"] += 1
    return dict(stats)


def ingest_auctionator_posts(con, path: Path) -> int:
    hist = load_savedvariables(path).get("AUCTIONATOR_POSTING_HISTORY") or {}
    rows = []
    for item, posts in hist.items():
        if not str(item).isdigit():
            continue
        for p in posts if isinstance(posts, list) else posts.values():
            if isinstance(p, dict) and {"time", "price", "quantity"} <= set(p):
                rows.append((int(item), int(p["time"]), int(p["price"]), int(p["quantity"])))
    before = con.total_changes
    con.executemany("INSERT OR IGNORE INTO auctionator_posts VALUES (?,?,?,?)", rows)
    return con.total_changes - before
