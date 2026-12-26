"""The Goldfang shared-database server (release plan section 4, 2026-11-15): receives players' uploads
(wowgold.share), combines them, and publishes one data file per region. Standard library only, so it runs on any
host; the owner chose to run it locally until a host is picked.

    python -m server.app --port 8787            # serve
    python -m server.app --publish              # rebuild the published files now (the server also does it hourly)

Environment: GOLDFANG_IP_SECRET (needed to serve: the key of the address hashes, 32+ characters), GOLDFANG_ADMIN_KEY
(the price feed's uploads), GOLDFANG_DISCORD_WEBHOOK (reports to the author's channel). None is ever printed or logged.

Endpoints
  POST /v1/upload            gzipped JSON from wowgold.share.bundle; headers X-Install (random id) and X-Token (issued on
                             the first upload, required after). Max 5 MB, 48 uploads a day per install. X-Upload-Id
                             (optional): the same upload sent again is answered, not added again
  GET  /v1/data/<region>.json.gz   the published file (CC BY 4.0)
  POST /v1/register          a new install's token (header X-Install), without uploading anything: for the price feed
                             with sharing off
  POST /v1/prices/<region>   the hourly price feed (wowgold.pricefeed), from the author's own Battle.net API pull; header
                             X-Admin (the GOLDFANG_ADMIN_KEY the server was started with). Max 25 MB
  GET  /v1/prices/<region>.json.gz   the price feed, to Goldfang installs only (X-Install and X-Token): Blizzard's API
                             terms allow its data to the application's own users, not to anyone else (2026-11-25). Not
                             served once it's PRICES_MAX_AGE old (their 30-day limit)
  POST /v1/report            a report a player wrote in game (a bug, a route oddity or an idea), sent by the companion
                             when they ticked "send"; X-Install and X-Token (registered). MAX_REPORTS_A_DAY an install.
                             Kept for the author (--reports), and posted to the author's Discord channel when the server
                             has a webhook (GOLDFANG_DISCORD_WEBHOOK); never published
  POST /v1/board             the opt-in leaderboards (2026-11-30): JSON {"chars": [[cid, name, region, level, earned,
                             hours, streak]], "off": [cid, ...]}; X-Install and X-Token (registered). MAX_BOARD bytes,
                             MAX_BOARD_CHARS characters. A name must pass name_problem (400 with the reason) and is shown
                             only once the author approves it (--names, --approve, --reject); until then "A player"
  GET  /v1/board?region=us   the boards (top BOARD_TOP of each): gold earned out in the world, gold an hour (3+ hours),
                             the bounty streak; all levels and each band. Established installs only, rows over the
                             plausibility caps (BAND_CAP) left out (--names lists them). Cached BOARD_CACHE_SECS; readable
                             from goldfang.gg (CORS)
  GET  /v1/ranked?region=us  ranked seasons (2026-12-09, server/ranked.py): the season, how many are in each tier, the
                             region's top (Goldfang) and its ladder; from the "days" a leaderboard post carries
                             ([[cid, day, level, earned, hours]]), each day settled as a match against its level band.
                             A post's answer has its own characters' ranks ("ranked"). Cached BOARD_CACHE_SECS, CORS
  GET  /v1/hoard?region=us   the Hoard's first finds (2026-12-10): the newest HOARD_LIST items a leaderboard character of
                             the region found first (its name, when), and how many have found each; from the "finds" a
                             leaderboard post carries ([[cid, item, t]]). Cached BOARD_CACHE_SECS, CORS
  GET  /v1/health

Publishing rules (poisoning and privacy): a number is only published when enough different installs agree:
  drops   - an npc's rates: MIN_INSTALLS installs and MIN_CORPSES corpses in all
  quests  - money and XP: the median of MIN_INSTALLS installs (quest rewards are fixed: they agree)
  rates   - gold and XP an hour per zone, level band and kind: MIN_INSTALLS installs, 1+ hour each
  prices  - per house and item: the latest day's median cheapest price from MIN_PRICE_INSTALLS installs
  sales   - per item, region-wide: sold / expired / cancelled counts and the median sale price, MIN_PRICE_INSTALLS installs
  pace    - seconds a kill per class and 5-level band: the median over MIN_INSTALLS installs, MIN_PACE_KILLS kills each
  questtimes - minutes a quest takes: the median of MIN_INSTALLS installs' own middle times (the walked squares, ways
            out and places they also send are kept, not published)
  compare - "How you compare" (2026-11-30): per level band ("1-29", "30-49", "50-60"), the 10th to 90th percentiles of
            gold an hour out in the world over the last week, one figure per install (its characters' median), from
            MIN_COMPARE_INSTALLS installs with an hour+ each; rows over the band's BAND_CAP left out
Only installs a day old count (ESTABLISHED_SECS), each once; a summed figure takes each install's part only up to a few
times the middle one's (fair_sum). Each install's stored rows are capped (MAX_INSTALL_ROWS), uploads and reports wait
while the disk is short (MIN_FREE_BYTES, 507), and a write that meets a lock for BUSY_MS gets 503.
No install id or house of any contributor appears in a published file. Error reports (Goldfang's own Lua errors, names
and paths taken out on the player's PC) are kept for the author (--errors) and never published. So are Goldfang's slow
moments (2026-12-06, "slow" in an upload, under the same setting as error reports): per install, version and tag, the
worst ms, how many times, and at the worst the level band, zone, in a fight, the guide step's kind, quests in the log and
quest items in the bags (--slow lists them by version and tag, worst first; blocked installs left out).
"""
from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import statistics
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:   # (the dashboard: python -m server.app, or the tests' import)
    from . import dash
    from . import ranked as R
    from .hoard_ids import HOARD_IDS
except ImportError:   # pragma: no cover
    import dash  # type: ignore
    import ranked as R  # type: ignore
    from hoard_ids import HOARD_IDS  # type: ignore

ROOT = Path(__file__).resolve().parent
MAX_BODY = 5_000_000
MAX_UPLOADS_A_DAY = 48
MIN_INSTALLS = 3
MIN_CORPSES = 20
MIN_PACE_KILLS = 30   # an install's class and band counts toward the published kill pace with this many kills
MIN_PRICE_INSTALLS = 3     # prices and sales: 3, so no one contributor can work out another's numbers
PUBLISH_EVERY = 3600
REGIONS = ("us", "eu", "kr", "tw")
# goldfang.gg's downloads counted a day at a time (2026-12-19, the owner approved: "daily download count per goldfang.gg
# file, numbers only"): the site keeps no access log, so its download buttons come here first (/v1/dl/<file>), which
# adds one to the file's count for the day and sends the browser on to the file. Only Goldfang's own file names; nothing
# about who downloaded it is kept (no address, no time but the day)
DL_NAME = re.compile(r"^(GoldfangCompanionSetup|Goldfang)(-stable|-\d+\.\d+\.\d+)?\.(exe|zip)$")
DL_TO = "https://goldfang.gg/downloads/"
MAX_PRICES = 25_000_000            # the price feed's upload
MAX_FEED_INFLATED = 150_000_000    # ...and what it may unpack to (today's ~10 MB)
PRICES_MAX_AGE = 29 * 86400        # Blizzard's API terms: no data kept or shown past 30 days
LICENSE = "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/): Goldfang contributors"

SCHEMA = """
CREATE TABLE IF NOT EXISTS installs (install TEXT PRIMARY KEY, token_hash TEXT NOT NULL, first INTEGER, last INTEGER,
                                     ip_hash TEXT);
CREATE TABLE IF NOT EXISTS uploads (install TEXT, t INTEGER, bytes INTEGER, region TEXT);
CREATE INDEX IF NOT EXISTS uploads_install ON uploads (install, t);
-- uploads stored, by the id the companion gave each (X-Upload-Id): one sent again after its answer was lost isn't added
-- twice (2026-12-22, the review). Kept KEEP_UPLOAD_IDS_DAYS
CREATE TABLE IF NOT EXISTS upload_ids (install TEXT, id TEXT, t INTEGER, PRIMARY KEY (install, id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS scans (install TEXT, region TEXT, house INTEGER, t INTEGER, item INTEGER, min INTEGER, qty INTEGER,
                                  PRIMARY KEY (install, house, t, item)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sales (install TEXT, region TEXT, day INTEGER, item INTEGER, unit INTEGER, result TEXT, n INTEGER,
                                  PRIMARY KEY (install, day, item, unit, result)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS quests (install TEXT, region TEXT, quest INTEGER, money INTEGER, xp INTEGER, band INTEGER,
                                   PRIMARY KEY (install, quest)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS kills (install TEXT, region TEXT, npc INTEGER, corpses INTEGER, PRIMARY KEY (install, npc)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS drops (install TEXT, region TEXT, npc INTEGER, item INTEGER, qty INTEGER,
                                  PRIMARY KEY (install, npc, item)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS rates (install TEXT, region TEXT, zone TEXT, band INTEGER, kind TEXT, hours REAL, gold INTEGER, xp INTEGER,
                                  PRIMARY KEY (install, zone, band, kind)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS errors (install TEXT, version TEXT, message TEXT, n INTEGER, t INTEGER,
                                   PRIMARY KEY (install, version, message)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS nodes (install TEXT, region TEXT, zone TEXT, item INTEGER, qty INTEGER,
                                  PRIMARY KEY (install, zone, item)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pace (install TEXT, region TEXT, cls TEXT, band INTEGER, kills INTEGER, mean REAL, median REAL,
                                 PRIMARY KEY (install, cls, band)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS learn_paths (install TEXT, region TEXT, map INTEGER, a INTEGER, b INTEGER, n INTEGER);
CREATE INDEX IF NOT EXISTS learn_paths_install ON learn_paths (install);
CREATE TABLE IF NOT EXISTS learn_doors (install TEXT, region TEXT, map INTEGER, cell INTEGER, n INTEGER);
CREATE INDEX IF NOT EXISTS learn_doors_install ON learn_doors (install);
CREATE TABLE IF NOT EXISTS learn_mobs (install TEXT, region TEXT, npc INTEGER, area INTEGER, x REAL, y REAL);
CREATE INDEX IF NOT EXISTS learn_mobs_install ON learn_mobs (install);
CREATE TABLE IF NOT EXISTS learn_places (install TEXT, region TEXT, kind TEXT, id INTEGER, area INTEGER, x REAL, y REAL,
                                         inside INTEGER);
CREATE INDEX IF NOT EXISTS learn_places_install ON learn_places (install);
CREATE TABLE IF NOT EXISTS learn_quests (install TEXT, region TEXT, quest INTEGER, minutes TEXT, skips INTEGER, stuck INTEGER,
                                         PRIMARY KEY (install, quest)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reports (install TEXT, id TEXT, t INTEGER, received INTEGER, kind TEXT, version TEXT, what TEXT,
                                    expected TEXT, ctx TEXT, PRIMARY KEY (install, id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS week (install TEXT, region TEXT, band INTEGER, earned INTEGER, hours REAL, t INTEGER);
CREATE INDEX IF NOT EXISTS week_install ON week (install);
CREATE TABLE IF NOT EXISTS board (install TEXT, cid TEXT, region TEXT, name TEXT, level INTEGER, earned INTEGER,
                                  hours REAL, streak INTEGER, t INTEGER, flagged INTEGER DEFAULT 0,
                                  PRIMARY KEY (install, cid)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS names (name TEXT PRIMARY KEY COLLATE NOCASE, state TEXT NOT NULL DEFAULT 'pending',
                                  first_seen INTEGER, owner TEXT);
-- your dashboard's history (2026-12-03, the owner: "Dashboard is very weak ... even just more visuals"): a row a day per
-- install, written with its upload, of the totals it had then (quests, their XP, kills, hours and gold out in the world,
-- the last 7 days' gold and hours, its highest level band). Only the account's own dashboard reads it; kept a year
CREATE TABLE IF NOT EXISTS history (install TEXT, day INTEGER, quests INTEGER, xp INTEGER, kills INTEGER, hours REAL,
                                    gold INTEGER, week_earned INTEGER, week_hours REAL, band INTEGER,
                                    PRIMARY KEY (install, day)) WITHOUT ROWID;
-- ranked seasons (2026-12-09, server/ranked.py): an opted-in character's days out in the world (from its leaderboard
-- posts, kept RANKED_KEEP_DAYS), each day's level bands once settled (the sorted gold an hour of one character an
-- install; NULL with fewer than ranked.MIN_BAND), the season's standing, and each match played (delta NULL: no match)
CREATE TABLE IF NOT EXISTS ranked_days (install TEXT, cid TEXT, day INTEGER, level INTEGER, earned INTEGER, hours REAL,
                                        t INTEGER, PRIMARY KEY (install, cid, day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ranked_settled (day INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS ranked_bands (day INTEGER, band TEXT, n INTEGER, gph TEXT, PRIMARY KEY (day, band)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ranked (season INTEGER, install TEXT, cid TEXT, fp INTEGER, placed INTEGER, pcts TEXT,
                                   matches INTEGER, wins INTEGER, best INTEGER, last_day INTEGER, last_delta INTEGER,
                                   last_pct REAL, PRIMARY KEY (season, install, cid)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ranked_matches (season INTEGER, install TEXT, cid TEXT, day INTEGER, pct REAL, delta INTEGER,
                                           PRIMARY KEY (install, cid, day)) WITHOUT ROWID;
-- the Hoard's finds (2026-12-10): an opted-in character's first loot of a Hoard item, from HOARD_START on
CREATE TABLE IF NOT EXISTS hoard_finds (install TEXT, cid TEXT, item INTEGER, t INTEGER,
                                        PRIMARY KEY (install, cid, item)) WITHOUT ROWID;
-- ...told FIND_LATE after its time (2026-12-22): when it was told, which is what counts for who was first
CREATE TABLE IF NOT EXISTS hoard_late (install TEXT, cid TEXT, item INTEGER, received INTEGER,
                                       PRIMARY KEY (install, cid, item)) WITHOUT ROWID;
-- installs the owner left out of everything shared (--block; its family with it), 2026-12-01
CREATE TABLE IF NOT EXISTS blocked (install TEXT PRIMARY KEY, t INTEGER, why TEXT) WITHOUT ROWID;
-- companions in use (2026-12-15, the owner: "add the count"): a day's count of installs that fetched the price feed, and
-- how many of them shared in the two days before. feed_seen keeps today's keyed hashes only, so an install counts once a
-- day; yesterday's go when today's first fetch comes. No install ids or addresses are kept
CREATE TABLE IF NOT EXISTS feed_days (day INTEGER PRIMARY KEY, n INTEGER, sharing INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS feed_seen (day INTEGER, h TEXT, PRIMARY KEY (day, h)) WITHOUT ROWID;
-- (a download counted once a day per address and file: today's keyed hashes only; 2026-12-20, the security review: one
-- script could make the admin page's download numbers say anything)
CREATE TABLE IF NOT EXISTS dl_seen (day INTEGER, h TEXT, PRIMARY KEY (day, h)) WITHOUT ROWID;
-- goldfang.gg's downloads (2026-12-19): a day's count per file (DL_NAME), nothing else
CREATE TABLE IF NOT EXISTS dl_days (day INTEGER, file TEXT, n INTEGER, PRIMARY KEY (day, file)) WITHOUT ROWID;
-- Goldfang's slow moments (2026-12-06): its own work over 5 ms at a time, per install, version and tag, with what the
-- player was doing at its worst (no names or times; t is when it was last sent). For the author (--slow), never published
CREATE TABLE IF NOT EXISTS slow (install TEXT, version TEXT, tag TEXT, worst REAL, n INTEGER, band INTEGER, zone TEXT,
                                 fight INTEGER, kind TEXT, log INTEGER, qitems INTEGER, t INTEGER,
                                 PRIMARY KEY (install, version, tag)) WITHOUT ROWID;
"""
# what Goldfang learned from a player's play (2026-11-28, the owner: "why wouldn't we just start capturing the data on
# the server?"): the latest whole set per install, replaced by each upload that carries it ("learned": the companion sends
# it when it has changed). Quest minutes are published (MIN_INSTALLS players a quest); the walked squares, ways out and
# places are kept, not published, until Goldfang has a use for everyone's
LEARNED = ("learn_paths", "learn_doors", "learn_mobs", "learn_places", "learn_quests")
CLASSES = ("WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID")


INSTALL_RE = re.compile(r"[0-9a-f]{24}")   # an install's id, as every companion makes it (share.state)


def new_id_ok(c, install: str) -> bool:
    """a new install's id is of the companions' kind, and its first 8 characters, by which the dashboard and the admin
    page name a PC, are no other's (2026-12-22, the review: a PC that chose a short id, one in capitals or one alike could
    join an account with a copied key and never be removed or blocked)"""
    return bool(INSTALL_RE.fullmatch(install)) and not (len(install) == 24 and c.execute(
        "SELECT 1 FROM installs WHERE substr(install, 1, 8)=?", (install[:8],)).fetchone())


class Store:
    def __init__(self, path: Path, ip_secret: str | None = None):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        # (the address hash, keyed with a secret only this server has: an unkeyed SHA-256 of an IPv4 address can be
        # reversed by trying them all; 2026-11-29, the security pass. Second pass, same day: the key is GOLDFANG_IP_SECRET
        # from the environment (/etc/goldfang/ip.env, root only), not a file next to the database: a copy of the data
        # folder no longer carries the key with it. No key: nothing derived from an address is stored at all, and the
        # per-address limits are off; the server itself won't start without one, main)
        self.ip_key = ip_secret.encode() if ip_secret else None
        self._parsing = threading.BoundedSemaphore(PARSE_SLOTS)
        # (WAL: the hourly publish and the nightly backup read while uploads write, neither waits for the other; a
        # write that does meet a lock waits BUSY_MS, then the request gets 503, never a hang; 2026-11-29, the security pass)
        self.con = sqlite3.connect(str(path), check_same_thread=False, timeout=BUSY_MS / 1000)
        self.con.execute(f"PRAGMA busy_timeout = {int(BUSY_MS)}")
        self.con.execute("PRAGMA journal_mode = WAL")
        self.con.execute("PRAGMA synchronous = NORMAL")
        self.con.executescript(SCHEMA + dash.SCHEMA)
        dash.migrate(self.con)
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(installs)")}
        if "ip_hash" not in cols:   # a database from before the per-address limit
            self.con.execute("ALTER TABLE installs ADD COLUMN ip_hash TEXT")
        if "ip_hash" not in {r[1] for r in self.con.execute("PRAGMA table_info(reports)")}:
            self.con.execute("ALTER TABLE reports ADD COLUMN ip_hash TEXT")
        # (the upload log's kind: NULL a share upload, 'board' a leaderboard post, 2026-11-30: both make an install
        # established, only share uploads count toward MAX_UPLOADS_A_DAY)
        if "kind" not in {r[1] for r in self.con.execute("PRAGMA table_info(uploads)")}:
            self.con.execute("ALTER TABLE uploads ADD COLUMN kind TEXT")
        # (a leaderboard name's owner: the install that first used it, 2026-11-30, the second security pass: another
        # install posting "VZI" showed as the approved "Vzi")
        if "owner" not in {r[1] for r in self.con.execute("PRAGMA table_info(names)")}:
            self.con.execute("ALTER TABLE names ADD COLUMN owner TEXT")
        # (a name from before owners, already on a board: the oldest install showing it, not whoever posts it next.
        # Since owners, only a name approved ahead and never used has none; 2026-12-01, the review)
        self.con.execute("UPDATE names SET owner = (SELECT b.install FROM board b JOIN installs i ON i.install = b.install "
                         "WHERE b.name = names.name COLLATE NOCASE ORDER BY i.first, b.install LIMIT 1) "
                         "WHERE owner IS NULL AND EXISTS (SELECT 1 FROM board b WHERE b.name = names.name COLLATE NOCASE)")
        # (an install's family: the installs made from the same network on the same day, 2026-12-01, the second security
        # pass. net_hash is the network's keyed hash, gone after a day as ip_hash; family is the first such install's id,
        # no address in it. The published files count one install a family)
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(installs)")}
        if "net_hash" not in cols:
            self.con.execute("ALTER TABLE installs ADD COLUMN net_hash TEXT")
        if "family" not in cols:
            self.con.execute("ALTER TABLE installs ADD COLUMN family TEXT")
        # (the days an install shared on that the upload log no longer has: prune adds them; 2026-12-22. The first time,
        # for one older than the log, from its dashboard history, a row for each day it shared)
        if "old_days" not in cols:
            self.con.execute("ALTER TABLE installs ADD COLUMN old_days INTEGER")
            log_from = log_starts(int(time.time()))
            self.con.execute("UPDATE installs SET old_days = (SELECT COUNT(*) FROM history h WHERE h.install = "
                             "installs.install AND h.day < ?) WHERE first < ?", (log_from, log_from * 86400))
        self._board_cache: dict = {}   # region -> (when, bytes)
        self._ranked_cache: dict = {}  # region -> (when, bytes)
        self._hoard_cache: dict = {}   # region -> (when, bytes)
        self._ranked_at = 0            # when matches were last settled
        self.trust_notes: dict = {}   # region -> the last publish's trust notes (trust-<region>.json)
        if self.ip_key:   # (hashes made with another key, or the old ip.secret file's: gone, they only limit the last day)
            mark = hmac.new(self.ip_key, b"goldfang ip key check", hashlib.sha256).hexdigest()[:16]
            row = self.con.execute("SELECT v FROM meta WHERE k='ip_key'").fetchone()
            if not row or row[0] != mark:
                self.con.execute("UPDATE installs SET ip_hash = NULL, net_hash = NULL")
                self.con.execute("UPDATE reports SET ip_hash = NULL")
                self.con.execute("INSERT OR REPLACE INTO meta VALUES ('ip_key', ?)", (mark,))
        self.con.commit()
        self.lock = threading.Lock()

    @contextlib.contextmanager
    def _writing(self):
        """the shared connection, under the lock; anything that fails inside is rolled back before the lock is let go
        (2026-11-29, the security pass: a failed write left its transaction open for the next request to commit)"""
        with self.lock:
            try:
                yield self.con
            except BaseException:
                self.con.rollback()
                raise

    # -------------------------------------------------------------- upload
    def register(self, install: str, now: int | None = None, ip: str = "") -> tuple[int, dict]:
        """(HTTP status, answer): a token for a new install, as its first upload would give it (the price feed is for
        Goldfang installs only, sharing on or off). The same limit of new installs an address a day."""
        now = int(now or time.time())
        if not install or len(install) > 64 or not install.isalnum():
            return 400, {"error": "X-Install missing or bad"}
        with self._writing() as c:
            if c.execute("SELECT 1 FROM installs WHERE install=?", (install,)).fetchone():
                return 409, {"error": "already registered"}
            if not new_id_ok(c, install):   # (409: a look-alike by chance, and the companion takes another id)
                return 409 if INSTALL_RE.fullmatch(install) else 400, {"error": "X-Install taken or bad"}
            ip_h = self.ip_hash(ip)
            if too_many_new(c, ip_h, now):
                return 429, {"error": "too many new installs from this address just now"}
            token = secrets.token_hex(16)
            net_h = self.net_hash(ip)
            c.execute("INSERT INTO installs (install, token_hash, first, last, ip_hash, net_hash, family) "
                      "VALUES (?,?,?,?,?,?,?)", (install, _h(token), now, now, ip_h or None, net_h or None,
                                                 family_for(c, install, net_h, now)))
            c.commit()
        return 200, {"ok": True, "token": token}

    def ip_hash(self, ip: str) -> str:
        """the address keyed with GOLDFANG_IP_SECRET (HMAC-SHA256); "" with no address or no key (nothing stored).
        An IPv6 address counts by its /64, ip_group: one home or phone has a whole /64, so one address each would let
        a single machine make installs without limit (2026-11-29, the security pass)"""
        if not ip or not self.ip_key:
            return ""
        return hmac.new(self.ip_key, ("ip:" + ip_group(ip)).encode(), hashlib.sha256).hexdigest()

    def net_hash(self, ip: str) -> str:
        """the address's network (net_group: an IPv4 /24, an IPv6 /48) keyed as ip_hash; "" with no address or key"""
        if not ip or not self.ip_key:
            return ""
        return hmac.new(self.ip_key, ("net:" + net_group(ip)).encode(), hashlib.sha256).hexdigest()

    def known(self, install: str, token: str) -> bool:
        """an install's token is the one it was given (and it was heard from now: noted once a day)"""
        if not install or not token or len(install) > 64 or not install.isalnum():
            return False
        with self.lock:
            row = self.con.execute("SELECT token_hash, last FROM installs WHERE install=?", (install,)).fetchone()
            ok = bool(row) and secrets.compare_digest(_h(token), row[0])
            # (2026-12-22, the review: only uploads and leaderboard posts were noted, so a companion with sharing off,
            # fetching prices every day, would have been forgotten after a year: forget_gone)
            now = int(time.time())
            if ok and (row[1] or 0) < now - 86400:
                try:
                    self.con.execute("UPDATE installs SET last=? WHERE install=?", (now, install))
                    self.con.commit()
                except sqlite3.Error:   # (never worth a failed request: the next one notes it)
                    self.con.rollback()
        return ok

    def feed_fetched(self, install: str, now: int | None = None) -> None:
        """a known install fetched the price feed: counted once a day (feed_days), the day's keyed hash its only trace"""
        now = int(now or time.time())
        day = now // 86400
        h = hmac.new(self.ip_key or b"goldfang feed", f"feed:{day}:{install}".encode(), hashlib.sha256).hexdigest()[:16]
        with self.lock:
            c = self.con
            try:
                c.execute("DELETE FROM feed_seen WHERE day < ?", (day,))
                if c.execute("INSERT OR IGNORE INTO feed_seen VALUES (?, ?)", (day, h)).rowcount:
                    shared = int(bool(c.execute("SELECT 1 FROM uploads WHERE install=? AND t >= ? AND kind IS NULL LIMIT 1",
                                                (install, now - 2 * 86400)).fetchone()))
                    c.execute("INSERT INTO feed_days VALUES (?, 1, ?) ON CONFLICT(day) DO UPDATE SET n = n + 1, "
                              "sharing = sharing + excluded.sharing", (day, shared))
                c.commit()
            except sqlite3.Error:   # (a count is never worth a failed feed)
                c.rollback()

    def downloaded(self, file: str, now: int | None = None, ip: str = "") -> bool:
        """one download of a goldfang.gg file (DL_NAME's) counted for the day, once per address; False for any other
        name"""
        if not DL_NAME.match(file or ""):
            return False
        day = int(now or time.time()) // 86400
        h = hmac.new(self.ip_key or b"goldfang dl", f"dl:{day}:{file}:{ip}".encode(), hashlib.sha256).hexdigest()[:16]
        with self.lock:
            try:
                self.con.execute("DELETE FROM dl_seen WHERE day < ?", (day,))
                if ip and not self.con.execute("INSERT OR IGNORE INTO dl_seen VALUES (?, ?)", (day, h)).rowcount:
                    self.con.commit()
                    return True
                self.con.execute("INSERT INTO dl_days VALUES (?, ?, 1) ON CONFLICT(day, file) DO UPDATE SET n = n + 1",
                                 (day, file))
                self.con.commit()
            except sqlite3.Error:   # (a count is never worth a failed download)
                self.con.rollback()
        return True

    def dl_days(self, days: int = 30) -> list[tuple[str, str, int]]:
        """(date, file, downloads) for the last `days` days, newest first"""
        with self.lock:
            rows = self.con.execute("SELECT day, file, n FROM dl_days WHERE day >= (SELECT MAX(day) FROM dl_days) - ? "
                                    "ORDER BY day DESC, n DESC, file", (days - 1,)).fetchall()
        return [(time.strftime("%Y-%m-%d", time.gmtime(d * 86400)), f, n) for d, f, n in rows]

    def feed_days(self, days: int = 30) -> list[tuple[str, int, int]]:
        """(date, installs that fetched the feed, of them sharing), newest first"""
        with self.lock:
            rows = self.con.execute("SELECT day, n, sharing FROM feed_days ORDER BY day DESC LIMIT ?", (days,)).fetchall()
        return [(time.strftime("%Y-%m-%d", time.gmtime(d * 86400)), n, sh) for d, n, sh in rows]

    def accept(self, install: str, token: str, body: bytes, now: int | None = None, ip: str = "",
               upload_id: str = "") -> tuple[int, dict]:
        """(HTTP status, answer). Totals per install are kept (an install's later upload adds to its earlier ones).
        Every attempt counts toward the daily limit; a malformed row rejects the whole upload, nothing of it kept (one
        with a number out of range is left out: _kept). upload_id
        (a companion from before sends none): one already stored answers "seen", and nothing is added again"""
        now = int(now or time.time())
        upload_id = upload_id if UPLOAD_ID_RE.match(upload_id or "") else ""
        if not install or len(install) > 64 or not install.isalnum():
            return 400, {"error": "X-Install missing or bad"}
        if len(body) > MAX_BODY:
            return 413, {"error": "too big"}
        if self.disk_low():
            return 507, {"error": "the server is short of space: try later"}
        with self._writing() as c:
            row = c.execute("SELECT token_hash FROM installs WHERE install=?", (install,)).fetchone()
            if row is not None and not secrets.compare_digest(_h(token or ""), row[0]):
                return 403, {"error": "bad token"}
            if upload_id and c.execute("SELECT 1 FROM upload_ids WHERE install=? AND id=?", (install, upload_id)).fetchone():
                return 200, {"ok": True, "seen": True}
            # (checked before anything is written: a refusal leaves no transaction open; 2026-11-29, the security pass)
            n = c.execute("SELECT COUNT(*) FROM uploads WHERE install=? AND t > ? AND kind IS NULL",
                          (install, now - 86400)).fetchone()[0]
            if n >= MAX_UPLOADS_A_DAY:
                return 429, {"error": "too many uploads today"}
            issued = None
            if row is None:
                if not new_id_ok(c, install):
                    return 400, {"error": "X-Install missing or bad"}
                ip_h = self.ip_hash(ip)
                if too_many_new(c, ip_h, now):
                    return 429, {"error": "too many new installs from this address just now"}
                issued = secrets.token_hex(16)
                net_h = self.net_hash(ip)
                c.execute("INSERT INTO installs (install, token_hash, first, last, ip_hash, net_hash, family) "
                          "VALUES (?,?,?,?,?,?,?)", (install, _h(issued), now, now, ip_h or None, net_h or None,
                                                     family_for(c, install, net_h, now)))
            c.execute("INSERT INTO uploads (install, t, bytes, region) VALUES (?,?,?,?)",
                      (install, now, len(body), None))   # counted whatever happens next
            c.commit()
        # (read and checked with the lock let go: a big upload no longer holds every other request up; 2026-11-29),
        # PARSE_SLOTS at a time (2026-12-15)
        if not self._parsing.acquire(timeout=SLOT_WAIT):
            return 503, {"error": "busy: try again in a minute"}
        try:
            try:
                b = json.loads(_inflate(body), parse_constant=_no_constant)
            except (ValueError, RecursionError, zlib.error) as e:
                return 400, {"error": f"not a valid upload ({type(e).__name__})"}
            if not isinstance(b, dict) or b.get("v") != 1:
                return 400, {"error": "unknown bundle version"}
            try:
                region, rows = _validate(b, now)
            except (TypeError, ValueError, KeyError, OverflowError, RecursionError) as e:
                return 400, {"error": f"bad row: {e}"[:200]}
        finally:
            self._parsing.release()
        with self.lock:
            c = self.con
            try:
                if not c.execute("SELECT 1 FROM installs WHERE install=?", (install,)).fetchone():
                    c.rollback()   # (deleted while this was being read, --forget: rows of no install would stay for good)
                    return 503, {"error": "busy: try later"}
                if upload_id and not c.execute("INSERT OR IGNORE INTO upload_ids VALUES (?,?,?)",
                                               (install, upload_id, now)).rowcount:   # (the same one, sent twice at once)
                    c.rollback()
                    return 200, {"ok": True, "seen": True}
                full = self._insert(install, region, rows, now)
                self._history(install, now)
                c.execute("UPDATE uploads SET region=? WHERE install=? AND t=? AND kind IS NULL", (region, install, now))
                c.execute("UPDATE installs SET last=? WHERE install=?", (now, install))
                c.commit()
            except Exception as e:  # noqa: BLE001  (anything: none of it kept, 2026-11-29)
                c.rollback()
                if isinstance(e, sqlite3.OperationalError):   # (locked past BUSY_MS: the next run sends it again)
                    return 503, {"error": "busy: try later"}
                # (in the service's log, the table's name with it and nothing of the player's: it went unseen for two weeks)
                print(f"upload not stored: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr, flush=True)
                return 500, {"error": f"store failed ({type(e).__name__})"}
        out = {"ok": True}
        if issued:
            out["token"] = issued
        if full:   # (taken, the rest of those kinds left out: the companion marks it sent and goes on)
            out["full"] = full
        return 200, out

    def disk_low(self) -> bool:
        """under MIN_FREE_BYTES free where the database is: uploads and reports wait, so this server can't fill the
        disk the host's other sites share (2026-11-29, the security pass)"""
        import shutil
        try:
            return shutil.disk_usage(str(self.path.parent)).free < MIN_FREE_BYTES
        except OSError:
            return False

    def _room(self, table: str, install: str, rows: list) -> tuple[list, bool]:
        """(the rows that fit under the install's MAX_INSTALL_ROWS of this table, whether some didn't): an install's
        stored rows are capped, so one install can't fill the disk (2026-11-29, the security pass: every distinct key
        was a new row for ever, 200,000 of a kind an upload, 48 uploads a day)"""
        cap = MAX_INSTALL_ROWS.get(table)
        if not rows or cap is None:
            return rows, False
        have = self.con.execute(f"SELECT COUNT(*) FROM {table} WHERE install=?", (install,)).fetchone()[0]
        room = max(cap - have, 0)
        return (rows, False) if len(rows) <= room else (rows[:room], True)

    def _insert(self, install: str, region: str, r: dict, now: int) -> list:
        """the rows stored; the tables that were full for this install (some rows left out)"""
        c = self.con
        full = []
        for table in MAX_INSTALL_ROWS:
            r[table], over = self._room(table, install, r[table])
            if over:
                full.append(table)
        c.executemany("INSERT OR REPLACE INTO scans VALUES (?,?,?,?,?,?,?)", [(install, region, *x) for x in r["scans"]])
        for x in r["sales"]:
            c.execute("INSERT INTO sales VALUES (?,?,?,?,?,?,1) ON CONFLICT DO UPDATE SET n = n + 1", (install, region, *x))
        c.executemany("INSERT OR REPLACE INTO quests VALUES (?,?,?,?,?,?)", [(install, region, *x) for x in r["quests"]])
        for x in r["kills"]:
            c.execute("INSERT INTO kills VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET corpses = corpses + excluded.corpses",
                      (install, region, *x))
        for x in r["drops"]:
            c.execute("INSERT INTO drops VALUES (?,?,?,?,?) ON CONFLICT DO UPDATE SET qty = qty + excluded.qty", (install, region, *x))
        for x in r["rates"]:
            c.execute("INSERT INTO rates VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET hours = hours + excluded.hours, "
                      "gold = gold + excluded.gold, xp = xp + excluded.xp", (install, region, *x))
        for x in r["nodes"]:
            c.execute("INSERT INTO nodes VALUES (?,?,?,?,?) ON CONFLICT DO UPDATE SET qty = qty + excluded.qty", (install, region, *x))
        if r["learned"]:        # (the install's whole set as it is now: the latest replaces)
            widths = {"learn_paths": 6, "learn_doors": 5, "learn_mobs": 6, "learn_places": 8, "learn_quests": 6}
            for table in LEARNED:
                c.execute(f"DELETE FROM {table} WHERE install=?", (install,))
                rows = r[table]
                if table == "learn_paths" and len(rows) > MAX_INSTALL_PATHS:
                    rows = sorted(rows, key=lambda x: -x[3])[:MAX_INSTALL_PATHS]
                c.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * widths[table])})",
                              [(install, region, *x) for x in rows])
        for x in r["pace"]:     # (the install's figures as they are now: the latest replaces)
            c.execute("INSERT OR REPLACE INTO pace VALUES (?,?,?,?,?,?,?)", (install, region, *x))
        if r["week"] is not None:   # (the last 7 days as they are now, "How you compare": the latest replaces, empty clears)
            c.execute("DELETE FROM week WHERE install=?", (install,))
            c.executemany("INSERT INTO week VALUES (?,?,?,?,?,?)", [(install, region, *x, now) for x in r["week"]])
        for x in r["errors"]:   # error reports: kept for the author, never published
            c.execute("INSERT INTO errors VALUES (?,?,?,?,?) ON CONFLICT DO UPDATE SET n = MAX(n, excluded.n), t = excluded.t",
                      (install, x[1], x[0], x[2], now))
        # slow moments, the same: the most times seen, the worst, and what the player was doing at the worst
        # (the game's list counts since its last reset, so a lower count is one from after a reset: the most is kept)
        for x in r["slow"]:
            c.execute("INSERT INTO slow VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET n = MAX(n, excluded.n), "
                      "t = excluded.t, worst = MAX(worst, excluded.worst), "
                      + ", ".join(f"{k} = CASE WHEN excluded.worst >= worst THEN excluded.{k} ELSE {k} END"
                                  for k in SLOW_CONTEXT), (install, *x, now))
        return full

    def _history(self, install: str, now: int) -> None:
        """today's row of the install's dashboard history: its totals as they are after this upload (the latest a day
        replaces the one before)"""
        c = self.con
        q = c.execute("SELECT COUNT(*), COALESCE(SUM(xp), 0) FROM quests WHERE install=?", (install,)).fetchone()
        k = c.execute("SELECT COALESCE(SUM(corpses), 0) FROM kills WHERE install=?", (install,)).fetchone()
        r = c.execute("SELECT COALESCE(SUM(hours), 0), COALESCE(SUM(gold), 0) FROM rates WHERE install=?", (install,)).fetchone()
        w = c.execute("SELECT COALESCE(SUM(earned), 0), COALESCE(SUM(hours), 0), MAX(band) FROM week WHERE install=?",
                      (install,)).fetchone()
        c.execute("INSERT OR REPLACE INTO history VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (install, now // 86400, q[0], q[1], k[0], round(r[0], 2), r[1], w[0], round(w[1], 2), w[2]))

    # -------------------------------------------------------------- publish
    def published(self, region: str, now: int | None = None, con=None, prev: dict | None = None) -> dict:
        """the region's published file (con: a connection of its own, publish's, so the reading holds no lock).
        prev: the file this replaces, for the daily limit on how far a number moves (steady)"""
        now = int(now or time.time())
        c = con or self.con
        out = {"v": 1, "region": region, "at": now, "license": LICENSE, "drops": {}, "quests": {}, "rates": [], "prices": {},
               "sales": {}, "nodes": []}
        # (one install a family: a few installs made on one network can't decide a median; 2026-12-01)
        est = one_a_family(c, counted(c, now))
        # (2026-12-01, the owner: "surely there's a better way to handle them being able to manipulate the data in
        # general?" Each install is weighed (trust): by the days it has shared on, and by how well its quest money and
        # prices agree with everyone else's. Every median below is weighted; one far out on a number that should agree
        # (a quest's money, a price) is left out of it; and nothing is published without MIN_WEIGHT behind it)
        qrows, prows = {}, {}
        for q, money, xp, band, install in c.execute("SELECT quest, money, xp, band, install FROM quests WHERE region=?",
                                                     (region,)):
            if install in est:
                qrows.setdefault(q, {})[install] = (money or 0, xp or 0, band or 0)
        # prices: per house and item, the newest day's cheapest prices. The newest day is the established installs'
        # newest scan, never past now (2026-11-29, the security pass: one install of any age sending a scan dated 2038
        # moved "the newest day" there, and every real price dropped out)
        latest = max((t for install, t in c.execute(
            "SELECT install, MAX(t) FROM scans WHERE region=? AND t <= ? GROUP BY install", (region, now + SCAN_AHEAD))
            if install in est), default=0)
        for house, item, install, mn, qty in c.execute(
                "SELECT house, item, install, MIN(min), MAX(qty) FROM scans WHERE region=? AND t >= ? AND t <= ? "
                "GROUP BY house, item, install", (region, latest - 86400, now + SCAN_AHEAD)):
            if install in est:
                prows.setdefault((house, item), {})[install] = (mn, qty or 0)
        w, info = trust(c, est, now, qrows, prows)
        est = {i for i in est if w.get(i, 0) > 0}
        # drops: per npc, from MIN_INSTALLS+ installs with MIN_INSTALL_CORPSES+ corpses each and MIN_CORPSES+ in all: per
        # item, the median of each install's own rate (each capped at MAX_PER_CORPSE): one install can't move it
        corpses_of = {}
        for npc, install, corpses in c.execute("SELECT npc, install, corpses FROM kills WHERE region=?", (region,)):
            if install in est and corpses >= MIN_INSTALL_CORPSES:
                corpses_of.setdefault(npc, {})[install] = min(corpses, MAX_INSTALL_CORPSES)
        got = {}
        for npc, install, item, qty in c.execute("SELECT npc, install, item, qty FROM drops WHERE region=?", (region,)):
            if install in corpses_of.get(npc, {}):
                got.setdefault((npc, item), {})[install] = qty
        for npc, per in corpses_of.items():
            total = fair_sum(per.values())
            if enough(per, w, MIN_INSTALLS) and total >= MIN_CORPSES:
                items = {}
                for (n2, item), q in got.items():
                    if n2 == npc:
                        rates = [(min(q.get(i, 0) / cps, MAX_PER_CORPSE), w[i]) for i, cps in per.items()]
                        items[str(item)] = round(wmedian(rates), 4)
                out["drops"][str(npc)] = {"corpses": total, "installs": len(per),
                                          "items": {k: v for k, v in items.items() if v > 0}}
        # quests: the median money and XP of MIN_INSTALLS+ installs (2026-11-29, the security pass: it was 2, and the
        # "median" of two is their average: one install of the two moved it half way to whatever it sent). Money far
        # from the rest's is left out (a quest pays everyone the same)
        dropped = 0
        for q, per in qrows.items():
            per = {i: v for i, v in per.items() if i in est}
            mid = wmedian([(v[0], w[i]) for i, v in per.items()])
            kept = {i: v for i, v in per.items() if agrees(v[0], mid, "quest")}
            dropped += len(per) - len(kept)
            if enough(per, w, MIN_INSTALLS) and majority(kept, per, w):
                out["quests"][str(q)] = [int(wmedian([(v[0], w[i]) for i, v in kept.items()])),
                                         int(wmedian([(v[1], w[i]) for i, v in kept.items()])), len(kept)]
        # rates: per zone, level band and kind, from MIN_INSTALLS+ installs with an hour+ each: the median gold and XP an hour
        by = {}
        for zone, band, kind, hours, gold, xp, install in c.execute(
                "SELECT zone, band, kind, hours, gold, xp, install FROM rates WHERE region=? AND hours >= 1", (region,)):
            if install in est:
                by.setdefault((zone, band, kind), {})[install] = (gold / hours, xp / hours, hours)
        for (zone, band, kind), rows in by.items():
            if enough(rows, w, MIN_INSTALLS):
                out["rates"].append({"zone": zone, "band": band, "kind": kind,
                                     "gph": int(wmedian([(r[0], w[i]) for i, r in rows.items()])),
                                     "xph": int(wmedian([(r[1], w[i]) for i, r in rows.items()])),
                                     "hours": round(fair_sum(r[2] for r in rows.values()), 1), "installs": len(rows)})
        # prices: the median over MIN_PRICE_INSTALLS+ installs, one far from the rest's left out
        for (house, item), per in prows.items():
            per = {i: v for i, v in per.items() if i in est}
            mid = wmedian([(v[0], w[i]) for i, v in per.items()])
            kept = {i: v for i, v in per.items() if agrees(v[0], mid, "price")}
            dropped += len(per) - len(kept)
            if enough(per, w, MIN_PRICE_INSTALLS) and majority(kept, per, w):
                out["prices"].setdefault(str(house), {})[str(item)] = [
                    int(wmedian([(v[0], w[i]) for i, v in kept.items()])), int(wmedian([(v[1], w[i]) for i, v in kept.items()]))]
        # sales: region-wide per item, MIN_PRICE_INSTALLS+ installs: sold, expired, cancelled (each install's counts capped
        # at MAX_INSTALL_COUNT, then at FAIR_SHARE times the middle install's: fair_sum), and the median of each install's
        # own median sale unit (one install can't move it)
        per = {}
        for item, install, unit, result, n in c.execute("SELECT item, install, unit, result, n FROM sales WHERE region=?", (region,)):
            if install not in est:
                continue
            d = per.setdefault(item, {}).setdefault(install, {"s": 0, "e": 0, "c": 0, "units": []})
            d[result] += n
            if result == "s" and unit and unit > 0:
                d["units"] += [unit] * min(n, 50)
        for item, installs in per.items():
            if enough(installs, w, MIN_PRICE_INSTALLS):
                tot = {k: fair_sum(min(d[k], MAX_INSTALL_COUNT) for d in installs.values()) for k in ("s", "e", "c")}
                mids = [(statistics.median(d["units"]), w[i]) for i, d in installs.items() if d["units"]]
                out["sales"][str(item)] = {"sold": tot["s"], "expired": tot["e"], "cancelled": tot["c"],
                                           "unit": int(wmedian(mids)) if mids else None}
        # nodes: per zone and item, from MIN_INSTALLS+ installs
        by = {}
        for zone, item, install, qty in c.execute("SELECT zone, item, install, qty FROM nodes WHERE region=?", (region,)):
            if install in est:
                by.setdefault((zone, item), {})[install] = min(qty, MAX_INSTALL_NODES)
        for (zone, item), qs in by.items():
            if enough(qs, w, MIN_INSTALLS):
                out["nodes"].append({"zone": zone, "item": item, "qty": fair_sum(qs.values()), "installs": len(qs)})
        # kill pace: per class and level band, from MIN_INSTALLS+ installs with MIN_PACE_KILLS+ kills each: the median of
        # their mean and median seconds a kill (the play-through's kill time by class, once there's enough)
        out["pace"] = []
        by = {}
        for cls, band, kills, mean, median, install in c.execute(
                "SELECT cls, band, kills, mean, median, install FROM pace WHERE region=? AND kills >= ?", (region, MIN_PACE_KILLS)):
            if install in est:
                by.setdefault((cls, band), {})[install] = (min(kills, MAX_INSTALL_CORPSES), mean, median)
        for (cls, band), rows in sorted(by.items()):
            if enough(rows, w, MIN_INSTALLS):
                out["pace"].append({"cls": cls, "band": band, "kills": fair_sum(r[0] for r in rows.values()),
                                    "installs": len(rows),
                                    "mean": round(wmedian([(r[1], w[i]) for i, r in rows.items()]), 1),
                                    "median": round(wmedian([(r[2], w[i]) for i, r in rows.items()]), 1)})
        # quest minutes: each install's middle time for a quest (its last few, as Goldfang keeps them), the median over
        # MIN_INSTALLS+ installs: how long a quest really takes, for the route's planning
        out["questtimes"] = {}
        by = {}
        for q, mins, install in c.execute("SELECT quest, minutes, install FROM learn_quests WHERE region=? AND minutes IS NOT NULL",
                                          (region,)):
            if install not in est:
                continue
            vals = [int(v) for v in str(mins).split(",") if v.isdigit() and int(v) > 0]
            if vals:
                by.setdefault(q, {})[install] = statistics.median(vals)
        for q, mids in by.items():
            if enough(mids, w, MIN_INSTALLS):
                out["questtimes"][str(q)] = [round(wmedian([(m, w[i]) for i, m in mids.items()]), 1), len(mids)]
        # how you compare (2026-11-30): per level band, gold an hour out in the world over the last week. One figure an
        # install (its characters' median in the band: twenty alts don't count twenty times), an hour+ each, nothing over
        # the band's cap, from MIN_COMPARE_INSTALLS installs: [p10, p25, p50, p75, p90, installs]
        out["compare"] = {}
        by = {}
        for install, band, earned, hours in c.execute(
                "SELECT install, band, earned, hours FROM week WHERE region=? AND hours >= 1 AND t >= ?",
                (region, now - BOARD_MAX_AGE)):
            label = band_label(band)
            if install in est and not suspicious(band, earned, hours):
                by.setdefault(label, {}).setdefault(install, []).append(earned / hours)
        for label in BANDS:
            vals = sorted(statistics.median(v) for v in by.get(label, {}).values())
            if len(vals) >= MIN_COMPARE_INSTALLS:
                out["compare"][label] = [int(percentile(vals, q)) for q in (10, 25, 50, 75, 90)] + [len(vals)]
        out["contributors"] = c.execute("SELECT COUNT(DISTINCT install) FROM uploads WHERE region=?", (region,)).fetchone()[0]
        pinned = steady(out, prev)
        # the quests players get stuck on (2026-12-01: those want a quest note, wowgold.questnotes): a step first in the
        # guide STUCK_MINUTES+ (Learn.lua's middle stall) or skipped twice, by MIN_STUCK_INSTALLS+ installs; for --trust
        stuck = {}
        for q, install, skips, st in c.execute("SELECT quest, install, skips, stuck FROM learn_quests WHERE region=?", (region,)):
            if install in est and ((st or 0) >= STUCK_MINUTES or (skips or 0) >= 2):
                stuck.setdefault(q, []).append(st or 0)
        top = sorted(((len(v), statistics.median(v), q) for q, v in stuck.items() if len(v) >= MIN_STUCK_INSTALLS),
                     reverse=True)[:10]
        self.trust_notes[region] = {"at": now, "installs": info, "pinned": pinned, "left_out": dropped,
                                    "stuck": [[q, n, round(m)] for n, m, q in top]}
        return out

    # -------------------------------------------------------------- the dashboard (2026-12-02, server/dash.py)
    def rotate(self, install: str, token: str) -> tuple[int, dict]:
        """(2026-12-19, the security review's L3: a stolen token never ran out) the companion's Log out everywhere: a new
        token for the install, the old one no longer works, and every dashboard session, unused login and move code and
        Battle.net link of its account ends (dash.new_key). Same install, so its shared data, leaderboard places and
        dashboard stay. bnet: a Battle.net link ended (sign in again)"""
        if not self.known(install, token):
            return 403, {"error": "not a registered Goldfang install"}
        new = secrets.token_hex(16)
        with self._writing() as c:
            c.execute("UPDATE installs SET token_hash=? WHERE install=?", (_h(new), install))
            unlinked = dash.new_key(c, install)
            c.commit()
        return 200, {"ok": True, "token": new, "bnet": unlinked}

    def login_start(self, install: str, token: str, now: int | None = None) -> tuple[int, dict]:
        """a one-time login for the companion holding this install's token"""
        if not self.known(install, token):
            return 403, {"error": "not a registered Goldfang install"}
        now = int(now or time.time())
        with self._writing() as c:
            ans = dash.login_start(c, install, now, key=self.ip_key)
            c.commit()
        return ans

    def login(self, body: bytes, ip: str = "", now: int | None = None) -> tuple[int, dict]:
        now = int(now or time.time())
        with self._writing() as c:
            ans = dash.login(c, body, self.ip_hash(ip), now, net_h=self.net_hash(ip), key=self.ip_key)
            c.commit()
        return ans

    def logout(self, auth: str) -> None:
        with self._writing() as c:
            dash.logout(c, auth, key=self.ip_key)
            c.commit()

    # -------------------------------------------------------------- a new PC: Battle.net and move codes (2026-12-19)
    def bnet_begin(self, install: str, token: str, base: str, body: bytes = b"", now: int | None = None) -> tuple[int, dict]:
        """the companion's Sign in with Battle.net: {url} for the browser (this server's /v1/bnet/go, which marks the
        browser and goes on to Blizzard). body {port}: where the companion listens on 127.0.0.1 for the browser's claim
        once Blizzard says yes (2026-12-19, the security review: without it a sign-in link sent to someone else joined
        the sender's PC to their account). A companion from before (no port) is told it isn't ready"""
        if not self.known(install, token):
            return 403, {"error": "not a registered Goldfang install"}
        try:
            port = int((json.loads(body or b"{}") or {}).get("port") or 0)
        except (ValueError, TypeError, AttributeError):
            port = 0
        if not 1024 <= port <= 65535:
            return 503, {"error": "update the companion to sign in with Battle.net: a move code works meanwhile"}
        now = int(now or time.time())
        with self._writing() as c:
            status, ans = dash.bnet_start(c, install, "", now, key=self.ip_key)
            if status == 200:
                dash.bnet_pending_start(c, ans["state"], install, port, now, key=self.ip_key)
            c.commit()
        if status != 200:
            return status, ans
        return 200, {"ok": True, "url": f"{base}/v1/bnet/go?s={ans['state']}"}

    def bnet_dash_start(self, ip: str = "", now: int | None = None, admin: bool = False) -> tuple[int, dict]:
        """the dashboard's Log in with Battle.net (or the admin page's, admin=True): a sign-in for no install, limited
        per address"""
        now = int(now or time.time())
        with self._writing() as c:
            ans = dash.bnet_start(c, dash.ADMIN_MARK if admin else "", self.ip_hash(ip), now, key=self.ip_key)
            c.commit()
        return ans

    def bnet_back(self, state: str, bnet_id: int, now: int | None = None) -> tuple[str, dict]:
        """a sign-in came back from Blizzard with this Battle.net account: ("claim", {port, claim}) for a companion's
        (the browser takes the claim to it: bnet_claim), ("dash", {code}) or ("unknown", {}) for the dashboard's
        (("admin", {code}) for the admin page's), ("expired", {}) for a state unknown or too old"""
        now = int(now or time.time())
        with self._writing() as c:
            install = dash.bnet_state(c, state, now, key=self.ip_key)
            if install is None:
                c.commit()
                return "expired", {}
            if install and install != dash.ADMIN_MARK:
                ans = dash.bnet_pending_back(c, state, install, bnet_id, now, key=self.ip_key)
                c.commit()
                return ("claim", ans) if ans else ("expired", {})
            code = dash.bnet_dashboard(c, bnet_id, now, key=self.ip_key, admin=install == dash.ADMIN_MARK)
            c.commit()
        if not code:
            return "unknown", {}
        return ("admin" if install == dash.ADMIN_MARK else "dash"), {"code": code}

    def bnet_claim(self, install: str, token: str, body: bytes, now: int | None = None) -> tuple[int, dict]:
        """the companion hands in the claim its browser brought back from Blizzard: {joined} for the install that started
        the sign-in, 403 for any other"""
        if not self.known(install, token):
            return 403, {"error": "not a registered Goldfang install"}
        try:
            claim = (json.loads(body or b"{}") or {}).get("claim")
        except (ValueError, AttributeError):
            claim = None
        with self._writing() as c:
            ans = dash.bnet_claim(c, install, claim, int(now or time.time()), key=self.ip_key)
            c.commit()
        return ans

    def bnet_state_ok(self, state: str, now: int | None = None) -> bool:
        """a sign-in under way, not yet back (the /go step checks it before sending the browser on)"""
        if not isinstance(state, str) or not 20 <= len(state) <= 100:
            return False
        now = int(now or time.time())
        with self.lock:
            row = self.con.execute("SELECT expires FROM bnet_states WHERE state_hash=?",
                                   (dash._h(state, self.ip_key),)).fetchone()
        return bool(row) and row[0] >= now

    def account(self, install: str, token: str, now: int | None = None) -> tuple[int, dict]:
        """what the companion shows of its account: {bnet, pcs}"""
        if not self.known(install, token):
            return 403, {"error": "not a registered Goldfang install"}
        with self._writing() as c:
            ans = dash.account_info(c, install, int(now or time.time()))
            c.commit()
        return 200, ans

    def move_start(self, install: str = "", token: str = "", auth: str = "", now: int | None = None) -> tuple[int, dict]:
        """a move code for the account of this install (its token), or of the dashboard's session (auth) when that
        session is under MOVE_FRESH_SECS old (2026-12-20, the security review: a stolen session made codes that joined
        the thief's PC for good)"""
        now = int(now or time.time())
        if not auth and not self.known(install, token):   # (before the lock: known takes it too)
            return 403, {"error": "not a registered Goldfang install"}
        with self._writing() as c:
            if auth:
                row = dash.session_row(c, auth, now, key=self.ip_key)
                if not row:
                    return 401, {"error": "not logged in"}
                account, made, _ = row
                if made < now - dash.MOVE_FRESH_SECS:
                    return 403, {"error": "for your safety, move codes come from a fresh login: open My dashboard from "
                                          "the companion again, or make the code on the companion's Account page",
                                 "fresh": False}
            else:
                account = dash.account_of(c, install, now)
            ans = dash.move_start(c, account, now, key=self.ip_key)
            c.commit()
        return ans

    def move_join(self, install: str, token: str, body: bytes, ip: str = "", now: int | None = None) -> tuple[int, dict]:
        """a move code typed into this install's companion: it joins the code's account"""
        if not self.known(install, token):
            return 403, {"error": "not a registered Goldfang install"}
        now = int(now or time.time())
        with self._writing() as c:
            ans = dash.move_join(c, install, body, self.ip_hash(ip), now, net_h=self.net_hash(ip), key=self.ip_key)
            c.commit()
        return ans

    def me(self, auth: str, pub: Path, now: int | None = None) -> tuple[int, dict]:
        """your dashboard, read on a connection of its own with the lock let go (WAL: uploads write meanwhile; 2026-12-02,
        the security review: under the lock, a few dozen callers in a loop held every upload and login up)"""
        now = int(now or time.time())
        ro = sqlite3.connect(f"{Path(self.path).resolve().as_uri()}?mode=ro", uri=True, timeout=BUSY_MS / 1000)
        try:
            ro.execute(f"PRAGMA busy_timeout = {int(BUSY_MS)}")
            account = dash.session_account(ro, auth, now, key=self.ip_key)
            if not account:
                return 401, {"error": "not logged in"}
            return 200, dash.me(ro, account, pub, now)
        finally:
            ro.close()

    def me_paths(self, auth: str, map_id: int, now: int | None = None) -> tuple[int, dict]:
        """your dashboard's map: the stretches the account's installs have walked on one map (as me(): its own connection)"""
        now = int(now or time.time())
        ro = sqlite3.connect(f"{Path(self.path).resolve().as_uri()}?mode=ro", uri=True, timeout=BUSY_MS / 1000)
        try:
            ro.execute(f"PRAGMA busy_timeout = {int(BUSY_MS)}")
            account = dash.session_account(ro, auth, now, key=self.ip_key)
            if not account:
                return 401, {"error": "not logged in"}
            return 200, dash.paths(ro, account, map_id)
        finally:
            ro.close()

    # -------------------------------------------------------------- the admin page (2026-12-11, goldfang.gg/admin.html)
    def add_admin(self, prefix: str) -> str | None:
        """mark an install (its id's first 6+ characters) as the author's: its account opens the admin page. The id, or
        None when the prefix matches no install or more than one"""
        p = str(prefix).strip().lower()
        if len(p) < 6 or not p.isalnum():
            return None
        with self._writing() as c:
            hits = [i for (i,) in c.execute("SELECT install FROM installs WHERE install LIKE ?", (p + "%",))]
            if len(hits) != 1:
                return None
            got = dash.admin_installs(c)
            if hits[0] not in got:
                got.append(hits[0])
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (dash.ADMINS_KEY, json.dumps(got)))
            # (the Battle.net account linked on it first is the author's; with none, the next to sign in on the admin page)
            now = int(time.time())
            account = dash.account_of(c, hits[0], now)
            dash.pin_admin(c, next(iter(dash.own_links(c, account)), None), account, now)
            c.commit()
        return hits[0]

    def admin_names(self, auth: str, now: int | None = None) -> tuple[int, dict]:
        """the leaderboard names for the author to skim: those waiting (oldest first), each with the board rows using it,
        and those already decided. 401 not logged in, 403 not the author"""
        now = int(now or time.time())
        ro = sqlite3.connect(f"{Path(self.path).resolve().as_uri()}?mode=ro", uri=True, timeout=BUSY_MS / 1000)
        try:
            ro.execute(f"PRAGMA busy_timeout = {int(BUSY_MS)}")
            status, account = dash.admin_session(ro, auth, now, key=self.ip_key)
            if status != 200:
                return status, {"error": "not logged in" if status == 401 else "not the author's admin sign-in"}
            rows: dict = {}
            for name, region, level, earned, hours, streak, t, flagged in ro.execute(
                    "SELECT name, region, level, earned, hours, streak, t, flagged FROM board ORDER BY t DESC"):
                rows.setdefault(name.casefold(), []).append(
                    {"region": region, "level": level, "earned": earned, "hours": round(hours or 0, 2),
                     "streak": streak, "t": t, "flagged": bool(flagged),
                     "over": suspicious(level, earned, hours, streak, now)})
            out = {"ok": True, "pending": [], "decided": []}
            for name, state, first in ro.execute(
                    "SELECT name, state, first_seen FROM names ORDER BY state='pending' DESC, first_seen, name"):
                item = {"name": name, "state": state, "first": first, "chars": rows.get(name.casefold(), [])}
                out["pending" if state == "pending" else "decided"].append(item)
            return 200, out
        finally:
            ro.close()

    def admin_review(self, auth: str, body: bytes, now: int | None = None) -> tuple[int, dict]:
        """one name approved ("ok"), turned down ("rejected") or put back to waiting ("pending"), from the admin page"""
        now = int(now or time.time())
        with self.lock:
            status, account = dash.admin_session(self.con, auth, now, key=self.ip_key)
        if status != 200:
            return status, {"error": "not logged in" if status == 401 else "not the author's admin sign-in"}
        try:
            got = json.loads(body or b"{}")
        except ValueError:
            return 400, {"error": "not JSON"}
        name, state = (got.get("name") if isinstance(got, dict) else None), (got.get("state") if isinstance(got, dict) else None)
        if not isinstance(name, str) or not name.strip() or len(name) > 64 or state not in ("ok", "rejected", "pending"):
            return 400, {"error": "name and state (ok, rejected or pending) needed"}
        with self.lock:
            known = self.con.execute("SELECT 1 FROM names WHERE name=? COLLATE NOCASE", (" ".join(name.split()),)).fetchone()
        if not known:
            return 404, {"error": "no such name"}
        done = self.review_names([name], state, now)
        with self._writing() as c:
            dash.admin_note(c, account, "name", f"{done[0] if done else name}: {state}", now)
            c.commit()
        return 200, {"ok": True, "name": done[0] if done else name, "state": state}

    def remove_pc(self, auth: str, body: bytes, now: int | None = None) -> tuple[int, dict]:
        """the dashboard's Remove beside a PC: {pc (its id's first 6+ characters)}. dash.remove_pc"""
        now = int(now or time.time())
        try:
            got = json.loads(body or b"{}")
        except ValueError:
            return 400, {"error": "not JSON"}
        if not isinstance(got, dict):
            return 400, {"error": "not JSON"}
        with self._writing() as c:
            account = dash.session_account(c, auth, now, key=self.ip_key)
            if not account:
                return 401, {"error": "not logged in"}
            ans = dash.remove_pc(c, account, got.get("pc"), now, dash.sid_hash(auth, self.ip_key))
            c.commit()
        return ans

    # -------------------------------------------------------------- the admin dashboard (2026-12-19)
    # (the owner: "With the new logon process, would it make sense to have an admin dashboard for some of these tasks?"):
    # what the regular check reads over ssh, on one page for the author's account only. Read from a read-only connection
    # (the shared one's lock is not taken while it reads); the only change it makes is blocking an install, logged
    def _admin_ro(self, auth: str, now: int):
        """(status, error answer or None, read-only connection or None, account): 401 not logged in, 403 not the author"""
        ro = sqlite3.connect(f"{Path(self.path).resolve().as_uri()}?mode=ro", uri=True, timeout=BUSY_MS / 1000)
        ro.execute(f"PRAGMA busy_timeout = {int(BUSY_MS)}")
        status, account = dash.admin_session(ro, auth, now, key=self.ip_key)
        if status != 200:
            ro.close()
            return status, {"error": "not logged in" if status == 401 else "not the author's admin sign-in"}, None, None
        return 200, None, ro, account

    def _feed_info(self, pub: Path, region: str) -> dict | None:
        """one region's price feed as served: when it was made, its houses, and the houses and items with version
        prices (read once per file, by its time)"""
        f = Path(pub) / f"prices-{region}.json.gz"
        try:
            st = f.stat()
        except OSError:
            return None
        cache = self.__dict__.setdefault("_feed_cache", {})
        hit = cache.get(region)
        if hit and hit[0] == (st.st_mtime_ns, st.st_size):
            return hit[1]
        try:
            b = json.loads(gzip.decompress(f.read_bytes()))
        except (OSError, ValueError):
            return {"region": region, "bad": True}
        houses = b.get("houses") or {}
        hs = list(houses.values()) if isinstance(houses, dict) else []
        vs = [len(h.get("vars") or {}) for h in hs if isinstance(h, dict)]
        info = {"region": region, "at": b.get("at"), "bytes": st.st_size, "houses": len(hs),
                "houses_vars": sum(1 for n in vs if n), "vars": sum(vs)}
        cache[region] = ((st.st_mtime_ns, st.st_size), info)
        return info

    def admin_overview(self, auth: str, pub: Path, now: int | None = None) -> tuple[int, dict]:
        """the admin page's overview: installs, companions in use, downloads, errors, reports, the price feed, blocked
        installs and the admin log"""
        now = int(now or time.time())
        status, err, ro, _ = self._admin_ro(auth, now)
        if err:
            return status, err
        try:
            week, fortnight = now - 7 * 86400, now - 14 * 86400
            one = lambda q, *a: ro.execute(q, a).fetchone()[0] or 0   # noqa: E731
            installs = {"total": one("SELECT COUNT(*) FROM installs"),
                        "new_7d": one("SELECT COUNT(*) FROM installs WHERE first >= ?", week),
                        "active_7d": one("SELECT COUNT(*) FROM installs WHERE last >= ?", week),
                        "sharing_7d": one("SELECT COUNT(DISTINCT install) FROM uploads WHERE t >= ?", week),
                        # (sent something in the last day and none of it could be kept: an upload gets its region once it's
                        # stored. 2026-12-23: 3 of the 4 newest had failed for days with nothing here to show it)
                        "lost_1d": one("SELECT COUNT(*) FROM (SELECT install FROM uploads WHERE t >= ? AND kind IS NULL "
                                       "GROUP BY install HAVING COUNT(region) = 0)", now - 86400),
                        "accounts": one("SELECT COUNT(*) FROM accounts"),
                        "bnet": one("SELECT COUNT(*) FROM account_bnet")}
            newest = [{"id": i[:8], "first": f, "last": la} for i, f, la in ro.execute(
                "SELECT install, first, last FROM installs ORDER BY first DESC LIMIT 10")]
            feed = [{"day": time.strftime("%Y-%m-%d", time.gmtime(d * 86400)), "n": n, "sharing": sh}
                    for d, n, sh in ro.execute("SELECT day, n, sharing FROM feed_days ORDER BY day DESC LIMIT 14")]
            dl: dict = {}
            for d, f, n in ro.execute("SELECT day, file, n FROM dl_days WHERE day >= ? ORDER BY day DESC",
                                      (now // 86400 - 13,)):
                row = dl.setdefault(d, {"day": time.strftime("%Y-%m-%d", time.gmtime(d * 86400)), "n": 0, "files": {}})
                row["n"] += n
                row["files"][f] = row["files"].get(f, 0) + n
            errors = [{"version": v, "message": m[:400], "players": p, "times": n} for v, m, p, n in ro.execute(
                "SELECT version, message, COUNT(DISTINCT install), SUM(n) FROM errors WHERE t >= ? GROUP BY version, "
                "message ORDER BY COUNT(DISTINCT install) DESC, SUM(n) DESC LIMIT 25", (fortnight,))]
            reports = []
            for i, rid, t, k, v, w, e, c in ro.execute(
                    "SELECT install, id, received, kind, version, what, expected, ctx FROM reports WHERE received >= ? "
                    "ORDER BY received DESC LIMIT 40", (now - 30 * 86400,)):
                try:
                    ctx = [str(x)[:200] for x in (json.loads(c or "[]") or [])][:12]
                except ValueError:
                    ctx = []
                reports.append({"install": i[:8], "id": rid, "t": t, "kind": KIND_WORDS.get(k, k), "version": v,
                                "what": (w or "")[:2000], "expected": (e or "")[:1000], "ctx": ctx})
            blocked = [{"id": i[:8], "t": t, "why": why} for i, t, why in
                       ro.execute("SELECT install, t, why FROM blocked ORDER BY t DESC")]
            log = [{"t": t, "action": a, "detail": d} for t, a, d in
                   ro.execute("SELECT t, action, detail FROM admin_log ORDER BY t DESC LIMIT 50")]
        finally:
            ro.close()
        prices = [dict(x) for x in (self._feed_info(pub, r) for r in ("us", "eu")) if x]   # (copies: the cache stays clean)
        for x in prices:   # (a feed held back as far off the last one: when, and why)
            try:
                x["held"] = json.loads((Path(pub).parent / "held" / f"prices-{x['region']}.why.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return 200, {"ok": True, "now": now, "installs": installs, "newest": newest, "feed": feed,
                     "downloads": sorted(dl.values(), key=lambda r: r["day"], reverse=True), "errors": errors,
                     "reports": reports, "prices": prices, "blocked": blocked, "log": log}

    def admin_block(self, auth: str, body: bytes, now: int | None = None) -> tuple[int, dict]:
        """an install left out of everything shared (on) or let back in, from the admin page: {id (its first 6+
        characters), on, why}. Never the author's own installs"""
        now = int(now or time.time())
        status, err, ro, account = self._admin_ro(auth, now)
        if err:
            return status, err
        try:
            admins = dash.admin_installs(ro)
        finally:
            ro.close()
        try:
            got = json.loads(body or b"{}")
        except ValueError:
            return 400, {"error": "not JSON"}
        if not isinstance(got, dict):
            return 400, {"error": "not JSON"}
        p, on, why = str(got.get("id") or "").strip().lower(), got.get("on") is not False, str(got.get("why") or "")[:200]
        if len(p) < 6 or len(p) > 64 or not p.isalnum():
            return 400, {"error": "the install's id: its first 6 or more letters and numbers"}
        if on and any(a.startswith(p) for a in admins):
            return 400, {"error": "that's one of your own installs"}
        done = self.block([p], why, on=on)
        if not done:
            return 404, {"error": "no single install starts with that" if on else "no blocked install starts with that"}
        with self._writing() as c:
            dash.admin_note(c, account, "block" if on else "unblock", ", ".join(i[:8] for i in done) +
                            (f" ({why})" if on and why else ""), now)
            c.commit()
        return 200, {"ok": True, "done": [i[:8] for i in done], "on": on}

    # -------------------------------------------------------------- reports (2026-11-28)
    def report(self, install: str, token: str, body: bytes, now: int | None = None, ip: str = "") -> tuple[int, dict, dict | None]:
        """(HTTP status, answer, the report when it's new): a player's report, from a registered install"""
        now = int(now or time.time())
        if len(body) > MAX_REPORT:
            return 413, {"error": "too big"}, None
        if not self.known(install, token):
            return 403, {"error": "for Goldfang installs: register first"}, None
        if self.disk_low():
            return 507, {"error": "the server is short of space: try later"}, None
        try:
            # (RecursionError: 64 KB of "[[[[" got past this as an unhandled error; NaN and Infinity refused as in an
            # upload; 2026-11-29, the security pass)
            r = validate_report(json.loads(body, parse_constant=_no_constant))
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as e:
            return 400, {"error": f"not a valid report ({type(e).__name__})"}, None
        with self._writing() as c:
            if c.execute("SELECT 1 FROM reports WHERE install=? AND id=?", (install, r["id"])).fetchone():
                return 200, {"ok": True, "seen": True}, None   # (sent before, its answer lost: once is enough)
            if c.execute("SELECT COUNT(*) FROM reports WHERE install=? AND received > ?",
                         (install, now - 86400)).fetchone()[0] >= MAX_REPORTS_A_DAY:
                return 429, {"error": "too many reports today"}, None
            ip_h = self.ip_hash(ip)
            if ip_h and c.execute("SELECT COUNT(*) FROM reports WHERE ip_hash=? AND received > ?",
                                  (ip_h, now - 86400)).fetchone()[0] >= MAX_REPORTS_PER_IP_DAY:
                return 429, {"error": "too many reports from this address today"}, None
            c.execute("INSERT INTO reports (install, id, t, received, kind, version, what, expected, ctx, ip_hash) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (install, r["id"], r["t"], now, r["kind"], r["version"], r["what"], r["expected"],
                       json.dumps(r["ctx"]), ip_h or None))
            c.commit()
        return 200, {"ok": True}, dict(r, install=install, received=now)

    def reports(self, days: int = 14) -> list[dict]:
        """the reports players sent, newest first (for the author; never published)"""
        since = int(time.time()) - days * 86400
        return [{"install": i, "id": rid, "t": t, "kind": k, "version": v, "what": w, "expected": e, "ctx": json.loads(c or "[]")}
                for i, rid, t, k, v, w, e, c in self.con.execute(
                    "SELECT install, id, received, kind, version, what, expected, ctx FROM reports WHERE received >= ? "
                    "ORDER BY received DESC", (since,))]

    def errors(self, days: int = 14) -> list[dict]:
        """Goldfang's errors players sent, grouped: most players first (for the author; not published)."""
        since = int(time.time()) - days * 86400
        return [{"version": v, "message": m, "players": p, "times": n} for v, m, p, n in self.con.execute(
            "SELECT version, message, COUNT(DISTINCT install), SUM(n) FROM errors WHERE t >= ? GROUP BY version, message "
            "ORDER BY COUNT(DISTINCT install) DESC, SUM(n) DESC", (since,))]

    def slow_spots(self, version: str = "", days: int = 30, now: int | None = None) -> list[dict]:
        """Goldfang's slow moments players sent (for the author; never published), by version (newest first) and tag
        (worst first): players, the worst ms, the middle of the players' worst, times in all, and what the player was
        doing at the worst. Sent in the last `days`; blocked installs and their families left out (--block)"""
        now = int(now or time.time())
        with self.lock:
            out_ = left_out(self.con)
            rows = self.con.execute(f"SELECT install, version, tag, worst, n, {', '.join(SLOW_CONTEXT)} FROM slow "
                                    "WHERE t >= ?" + (" AND version = ?" if version else ""),
                                    (now - days * 86400, *([version] if version else []))).fetchall()
        groups: dict = {}
        for install, v, tag, worst, n, *ctx in rows:
            if install not in out_:
                groups.setdefault((v, tag), []).append((worst, n, ctx))
        out = []
        for (v, tag), xs in groups.items():
            top = max(xs, key=lambda x: x[0])
            out.append({"version": v, "tag": tag, "players": len(xs), "worst": top[0],
                        "median": statistics.median(x[0] for x in xs), "times": sum(x[1] for x in xs),
                        "doing": dict(zip(SLOW_CONTEXT, top[2]))})
        out.sort(key=lambda r: (_version_key(r["version"]), r["worst"]), reverse=True)
        return out

    # -------------------------------------------------------------- leaderboards (2026-11-30)
    def board_post(self, install: str, token: str, body: bytes, now: int | None = None) -> tuple[int, dict]:
        """(HTTP status, answer): an install's opted-in characters. Each row replaces that character's (cid), "off"
        removes one. The answer says each name's review state, for the companion's log"""
        now = int(now or time.time())
        if len(body) > MAX_BOARD:
            return 413, {"error": "too big"}
        if not self.known(install, token):
            return 403, {"error": "for Goldfang installs: register first"}
        if self.disk_low():
            return 507, {"error": "the server is short of space: try later"}
        try:
            got = json.loads(body, parse_constant=_no_constant)
            chars, off = validate_board(got)
            days = validate_days(got, {x[0] for x in chars}, now)
            finds = validate_finds(got, {x[0] for x in chars}, now)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as e:
            return 400, {"error": str(e)[:200] if isinstance(e, NameRefused) else f"not a valid board ({e})"[:200]}
        with self._writing() as c:
            if c.execute("SELECT COUNT(*) FROM uploads WHERE install=? AND t > ? AND kind='board'",
                         (install, now - 86400)).fetchone()[0] >= MAX_BOARDS_A_DAY:
                return 429, {"error": "too many leaderboard updates today"}
            # (logged with the uploads: a board-only install, sharing off, becomes established the same way)
            c.execute("INSERT INTO uploads (install, t, bytes, region, kind) VALUES (?,?,?,NULL,'board')",
                      (install, now, len(body)))
            for cid in off:
                c.execute("DELETE FROM board WHERE install=? AND cid=?", (install, cid))
            # (2026-11-30, the second security pass: a name is the install's that first used it, another install's
            # rows with it show as "A player"; and an install starts at most MAX_NEW_NAMES_A_DAY names a day, so the
            # review list can't be flooded)
            states = {}
            new_today = c.execute("SELECT COUNT(*) FROM names WHERE owner=? AND first_seen > ?",
                                  (install, now - 86400)).fetchone()[0]
            for cid, name, region, level, earned, hours, streak in chars:
                got = c.execute("SELECT state, owner FROM names WHERE name=?", (name,)).fetchone()
                if got is None:
                    if new_today >= MAX_NEW_NAMES_A_DAY:
                        states[name], name = "too many new names today", None
                    else:
                        c.execute("INSERT INTO names (name, state, first_seen, owner) VALUES (?, 'pending', ?, ?)",
                                  (name, now, install))
                        new_today += 1
                        states[name] = "pending"
                elif got[1] is None:   # (approved or turned down ahead, before anyone used it: the first to use it)
                    c.execute("UPDATE names SET owner=? WHERE name=?", (install, name))
                    states[name] = got[0]
                elif got[1] != install and not dash.same_account(c, got[1], install):
                    states[name], name = "taken", None
                else:   # (its own, or another PC's of the same account, which stays its owner: dash.pass_names)
                    states[name] = got[0]
                flag = 1 if suspicious(level, earned, hours, streak, now) else 0
                c.execute("INSERT OR REPLACE INTO board VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (install, cid, region, name, level, earned, hours, streak, now, flag))
            # (an install's rows capped: the newest MAX_BOARD_ROWS kept)
            c.execute("DELETE FROM board WHERE install=? AND cid NOT IN (SELECT cid FROM board WHERE install=? "
                      "ORDER BY t DESC, cid LIMIT ?)", (install, install, MAX_BOARD_ROWS))
            for cid, day, level, earned, hours in days:   # (ranked: each day's figures replace that day's)
                c.execute("INSERT OR REPLACE INTO ranked_days VALUES (?,?,?,?,?,?,?)",
                          (install, cid, day, level, earned, hours, now))
            for cid in off:
                c.execute("DELETE FROM ranked_days WHERE install=? AND cid=?", (install, cid))
                c.execute("DELETE FROM hoard_finds WHERE install=? AND cid=?", (install, cid))
                c.execute("DELETE FROM hoard_late WHERE install=? AND cid=?", (install, cid))
            # (the Hoard: a character's first find of an item is kept as it first came, MAX_INSTALL_FINDS an install. One
            # told FIND_LATE after its time counts from when it was told: 2026-12-22, the review, a post could claim any
            # item's first find with an early time)
            have = c.execute("SELECT COUNT(*) FROM hoard_finds WHERE install=?", (install,)).fetchone()[0]
            for cid, item, t in finds:
                if have >= MAX_INSTALL_FINDS:
                    break
                if c.execute("INSERT OR IGNORE INTO hoard_finds VALUES (?,?,?,?)", (install, cid, item, t)).rowcount:
                    have += 1
                    if t < now - FIND_LATE:
                        c.execute("INSERT OR IGNORE INTO hoard_late VALUES (?,?,?,?)", (install, cid, item, now))
            c.execute("UPDATE installs SET last=? WHERE install=?", (now, install))
            c.commit()
        if now - self._ranked_at >= RANKED_SETTLE_SECS:
            self.ranked_settle(now)
        return 200, {"ok": True, "names": states, "ranked": self.ranked_mine(install, now)}

    # -------------------------------------------------------------- the Hoard's first finds (2026-12-10)
    def hoard(self, region: str, now: int | None = None) -> dict:
        """the region's first finds (GET /v1/hoard): for each Hoard item found by an opted-in character still on the
        boards (established installs, approved names; the rest "A player"), who found it first and when, the newest
        HOARD_LIST; and how many characters have found each. No install, cid or other region"""
        now = int(now or time.time())
        with self.lock:
            c = self.con
            rows = c.execute(
                "SELECT f.install, f.item, f.t, n.state, n.name FROM hoard_finds f "
                "JOIN board b ON b.install = f.install AND b.cid = f.cid "
                "LEFT JOIN hoard_late l ON l.install = f.install AND l.cid = f.cid AND l.item = f.item " + NAME_JOIN +
                "WHERE b.region=? ORDER BY COALESCE(l.received, f.t), f.t, f.install", (region,)).fetchall()
            cnt = one_a_family(c, counted(c, now) & {r[0] for r in rows})   # (one a family, as the published files:
            # 2026-12-15; of those with something to show: 2026-12-22, a PC no longer used hid the one that replaced it)
        first, count = {}, {}
        for inst, item, t, state, name in rows:
            if inst not in cnt or item not in HOARD_IDS:   # (kept, not shown: a newer addon's item, or a made-up one)
                continue
            count[item] = count.get(item, 0) + 1
            if item not in first:
                first[item] = {"item": item, "t": t, "name": name if state == "ok" else ANON}
        newest = sorted(first.values(), key=lambda x: -x["t"])[:HOARD_LIST]
        return {"at": now, "first": newest, "found": {str(k): v for k, v in count.items()}}

    def hoard_json(self, region: str, now: float | None = None) -> bytes:
        now = now or time.time()
        got = self._hoard_cache.get(region)
        if not got or got[0] < now - BOARD_CACHE_SECS:
            got = self._hoard_cache[region] = (now, json.dumps(self.hoard(region, int(now)), separators=(",", ":")).encode())
        return got[1]

    # -------------------------------------------------------------- ranked seasons (2026-12-09, server/ranked.py)
    def ranked_settle(self, now: int | None = None) -> int:
        """settle the days that are due (their level bands, once) and play every match not yet played, oldest day first.
        The number of matches played"""
        now = int(now or time.time())
        self._ranked_at = now
        limit = R.settles_by(now)
        first = limit - R.MATCH_MAX_AGE
        played = 0
        with self._writing() as c:
            cnt = one_a_family(c, counted(c, now))   # (one a family: fake installs from one PC can't fill a band)
            done = {d for (d,) in c.execute("SELECT day FROM ranked_settled WHERE day >= ?", (first,))}
            for (day,) in c.execute("SELECT DISTINCT day FROM ranked_days WHERE day BETWEEN ? AND ?", (first, limit)).fetchall():
                if day in done:
                    continue
                best = {}   # (install, band) -> (hours, gold an hour): one character an install in a band's day
                for inst, lv, earned, hours in c.execute("SELECT install, level, earned, hours FROM ranked_days WHERE day=?",
                                                         (day,)).fetchall():
                    b = band_label(lv)
                    if inst not in cnt or hours < R.MATCH_HOURS or earned / hours > BAND_CAP[b]:
                        continue
                    if (inst, b) not in best or hours > best[(inst, b)][0]:
                        best[(inst, b)] = (hours, earned / hours)
                for b in BANDS:
                    vals = sorted(round(g) for (_, bb), (_, g) in best.items() if bb == b)
                    c.execute("INSERT OR REPLACE INTO ranked_bands VALUES (?,?,?,?)",
                              (day, b, len(vals), json.dumps(vals) if len(vals) >= R.MIN_BAND else None))
                c.execute("INSERT OR IGNORE INTO ranked_settled VALUES (?)", (day,))
            bands = {(d, b): (json.loads(g) if g else None)
                     for d, b, g in c.execute("SELECT day, band, gph FROM ranked_bands WHERE day >= ?", (first,))}
            todo = c.execute(
                "SELECT d.install, d.cid, d.day, d.level, d.earned, d.hours FROM ranked_days d LEFT JOIN ranked_matches m "
                "ON m.install = d.install AND m.cid = d.cid AND m.day = d.day "
                "WHERE m.day IS NULL AND d.day BETWEEN ? AND ? ORDER BY d.day, d.install, d.cid", (first, limit)).fetchall()
            for inst, cid, day, lv, earned, hours in todo:
                s = R.season_of(day * 86400)
                if s is None or inst not in cnt:   # (an install not established yet may be before the day's too old)
                    continue
                b = band_label(lv)
                band = bands.get((day, b))
                if band is None or hours < R.MATCH_HOURS or earned / hours > BAND_CAP[b]:
                    c.execute("INSERT INTO ranked_matches VALUES (?,?,?,?,?,?)", (s[0], inst, cid, day, None, None))
                    continue
                pct = R.standing(earned / hours, band)
                delta = self._ranked_play(c, s[0], inst, cid, day, pct)
                c.execute("INSERT INTO ranked_matches VALUES (?,?,?,?,?,?)", (s[0], inst, cid, day, round(pct, 3), delta))
                played += 1
            c.commit()
        if played:
            self._ranked_cache.clear()
        return played

    @staticmethod
    def _ranked_play(c, season: int, inst: str, cid: str, day: int, pct: float) -> int:
        """a match's result on the character's season standing: a placement match (delta 0; the fifth places it), or
        Fang Points won or lost (after any decay for time away)"""
        row = c.execute("SELECT fp, placed, pcts, matches, wins, best, last_day FROM ranked WHERE season=? AND install=? "
                        "AND cid=?", (season, inst, cid)).fetchone()
        fp, placed, pcts, matches, wins, best, last = row or (0, 0, "[]", 0, 0, 0, None)
        pcts = json.loads(pcts or "[]")
        if placed < R.PLACEMENT:
            pcts.append(round(pct, 3))
            placed += 1
            new = R.placement_fp(sum(pcts) / len(pcts)) if placed == R.PLACEMENT else 0
            delta = 0
        else:
            fp = R.decayed(fp, last, day)
            delta = R.points(pct)
            new = max(0, fp + delta)
        c.execute("INSERT OR REPLACE INTO ranked VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (season, inst, cid, new, placed, json.dumps(pcts), matches + 1, wins + (pct >= 0.5), max(best or 0, new),
                   max(last or day, day), delta, round(pct, 3)))
        return delta

    def ranked_mine(self, install: str, now: int | None = None) -> dict:
        """an install's characters' standing this season, by cid (the post's answer: the companion gives it to the game)"""
        now = int(now or time.time())
        s = R.season_of(now)
        if s is None:
            return {}
        out = {}
        with self.lock:
            rows = self.con.execute("SELECT cid, fp, placed, last_day, last_delta, last_pct, matches, wins FROM ranked "
                                    "WHERE season=? AND install=?", (s[0], install)).fetchall()
        for cid, fp, placed, last, delta, pct, matches, wins in rows:
            fp = R.decayed(fp, last, now // 86400)
            t, d, lp = R.tier(fp)
            placed_in = placed >= R.PLACEMENT
            out[cid] = {"season": s[1], "placement": min(placed, R.PLACEMENT), "of": R.PLACEMENT, "matches": matches,
                        "wins": wins, "last": {"day": last, "delta": delta, "pct": pct}}
            if placed_in:
                out[cid].update({"fp": fp, "tier": t, "div": d, "lp": lp, "label": R.label(fp)})
        return out

    def ranked(self, region: str, now: int | None = None) -> dict:
        """the region's ranked page (GET /v1/ranked): the season, how many placed characters are in each tier, the top
        (Goldfang: the best TOP_N from Arcanite up) and the ladder (its first RANKED_LADDER). Established installs, opted-in
        characters still on the boards, approved names (the rest "A player"); no install, cid or other region"""
        now = int(now or time.time())
        s = R.season_of(now)
        out = {"at": now, "season": None, "tiers": list(R.TIERS), "spread": {t: 0 for t in R.TIERS}, "top": [], "ladder": []}
        if s is None:
            return out
        out["season"] = {"id": s[0], "name": s[1], "start": s[2], "end": s[3]}
        today = now // 86400
        with self.lock:
            c = self.con
            rows = c.execute(
                "SELECT r.install, r.fp, r.last_day, r.matches, r.wins, b.level, n.state, n.name, b.name, b.t FROM ranked r "
                "JOIN board b ON b.install = r.install AND b.cid = r.cid " + NAME_JOIN +
                "WHERE r.season=? AND r.placed >= ? AND b.region=?", (s[0], R.PLACEMENT, region)).fetchall()
            cnt = one_a_family(c, counted(c, now) & {r[0] for r in rows})
            # (what counts first, then the newest of an account's two: a new PC's row, not counted yet, hid the old PC's)
            rows = [x[:8] for x in dash.one_an_account(c, [r for r in rows if r[0] in cnt])]
        players = sorted(((R.decayed(fp, last, today), m, w, inst, lv, name if state == "ok" else ANON)
                          for inst, fp, last, m, w, lv, state, name in rows),
                         key=lambda p: (-p[0], -p[2], p[4]))
        per = {}
        for fp, m, w, inst, lv, name in players:
            t, d, lp = R.tier(fp)
            out["spread"][t] += 1
            if per.get(inst, 0) >= BOARD_PER_INSTALL:   # (one person's alts can't fill the ladder)
                continue
            per[inst] = per.get(inst, 0) + 1
            if len(out["ladder"]) < RANKED_LADDER:
                out["ladder"].append({"name": name, "level": lv, "fp": fp, "tier": t, "div": d, "lp": lp, "matches": m, "wins": w})
        out["top"] = [x for x in out["ladder"] if x["fp"] >= R.TOP_FROM][:R.TOP_N]
        return out

    def ranked_json(self, region: str, now: float | None = None) -> bytes:
        """ranked() as JSON, worked out at most every BOARD_CACHE_SECS a region (settling what's due first)"""
        now = now or time.time()
        if now - self._ranked_at >= RANKED_SETTLE_SECS:
            self.ranked_settle(int(now))
        got = self._ranked_cache.get(region)
        if not got or got[0] < now - BOARD_CACHE_SECS:
            got = self._ranked_cache[region] = (now, json.dumps(self.ranked(region, int(now)), separators=(",", ":")).encode())
        return got[1]

    def boards(self, region: str, now: int | None = None) -> dict:
        """the region's boards (GET /v1/board): established installs, rows of the last BOARD_MAX_AGE, nothing over the
        caps; approved names, the rest "A player". No install, cid or other region in it"""
        now = int(now or time.time())
        with self.lock:
            c = self.con
            rows = c.execute(
                "SELECT b.install, b.level, b.earned, b.hours, b.streak, n.state, n.name, b.name, b.t FROM board b "
                + NAME_JOIN + "WHERE b.region=? AND b.t >= ?", (region, now - BOARD_MAX_AGE)).fetchall()
            # (the blocked are off the boards too; and one install a family, so one PC's many installs can't fill
            # the top places: 2026-12-15, the security review. What counts first, then the newest of an account's two:
            # 2026-12-22, a new PC's row, not counted for its first days, hid the old PC's and the player with it)
            est = one_a_family(c, counted(c, now) & {r[0] for r in rows})
            rows = [r for r in rows if r[0] in est and not suspicious(r[1], r[2], r[3], r[4], now)]
            rows = [x[:7] for x in dash.one_an_account(c, rows)]
        values = {"earned": lambda r: r[2] if r[2] > 0 else None,
                  "gph": lambda r: int(r[2] / r[3]) if r[3] >= BOARD_GPH_HOURS and r[2] > 0 else None,
                  "streak": lambda r: r[4] if r[4] > 0 else None}
        out = {"week_of": time.strftime("%Y-%m-%d", time.gmtime(now - 7 * 86400)), "at": now, "boards": {}}
        for board, value in values.items():
            got = [(value(r), r) for r in rows]
            got = sorted(((v, r) for v, r in got if v is not None), key=lambda x: (-x[0], -x[1][1]))
            out["boards"][board] = {}
            for label in ("all",) + BANDS:
                # (at most BOARD_PER_INSTALL places a board for one install: one person's alts can't fill it; 2026-11-30)
                top, per = [], {}
                for v, r in got:
                    if (label == "all" or band_label(r[1]) == label) and per.get(r[0], 0) < BOARD_PER_INSTALL:
                        per[r[0]] = per.get(r[0], 0) + 1
                        top.append((v, r))
                top = top[:BOARD_TOP]
                out["boards"][board][label] = [{"name": r[6] if r[5] == "ok" else ANON, "level": r[1], "value": v}
                                               for v, r in top]
        return out

    def boards_json(self, region: str, now: float | None = None) -> bytes:
        """boards() as JSON, worked out at most every BOARD_CACHE_SECS a region"""
        now = now or time.time()
        got = self._board_cache.get(region)
        if not got or got[0] < now - BOARD_CACHE_SECS:
            got = self._board_cache[region] = (now, json.dumps(self.boards(region, int(now)), separators=(",", ":")).encode())
        return got[1]

    def pending_names(self) -> list[tuple[str, int, int]]:
        """(name, first seen, characters using it): the names waiting for the author's review, oldest first"""
        return self.con.execute("SELECT n.name, n.first_seen, (SELECT COUNT(*) FROM board b WHERE b.name = n.name COLLATE NOCASE) "
                                "FROM names n WHERE n.state='pending' ORDER BY n.first_seen, n.name").fetchall()

    def suspicious_rows(self, now: int | None = None) -> list[dict]:
        """the board rows over the caps (kept, left out of the boards and of compare): for the author to look at"""
        now = int(now or time.time())
        out = []
        for install, name, region, level, earned, hours, streak, t in self.con.execute(
                "SELECT install, name, region, level, earned, hours, streak, t FROM board WHERE t >= ? ORDER BY t DESC",
                (now - BOARD_MAX_AGE,)):
            why = suspicious(level, earned, hours, streak, now)
            if why:
                out.append({"install": install, "name": name, "region": region, "level": level, "earned": earned,
                            "hours": hours, "streak": streak, "why": why})
        return out

    def review_names(self, names, state: str, now: int | None = None) -> list[str]:
        """names approved ('ok') or turned down ('rejected'); one not seen yet is added so (a name approved ahead)"""
        now = int(now or time.time())
        done = []
        with self._writing() as c:
            for n in names:
                n = " ".join(str(n).split())
                if not n:
                    continue
                c.execute("INSERT INTO names (name, state, first_seen) VALUES (?,?,?) ON CONFLICT DO UPDATE SET "
                          "state = excluded.state", (n, state, now))
                done.append(n)
            c.commit()
        self._board_cache.clear()
        return done

    def publish(self, out_dir: Path) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        with self._writing() as c:   # (its prune commits: never in the middle of an upload's writes; 2026-11-29)
            prune(c)
        # the reading on a connection of its own, in one read transaction (one consistent snapshot), with the lock let
        # go: WAL lets uploads write meanwhile (2026-11-29, the security pass: the whole publish ran under the lock, so
        # every upload, report and price-feed request waited for it)
        ro = sqlite3.connect(str(self.path), timeout=BUSY_MS / 1000)
        try:
            ro.execute("BEGIN")
            regions = [r for (r,) in ro.execute("SELECT DISTINCT region FROM uploads WHERE region IS NOT NULL")]
            data = {r: self.published(r, con=ro, prev=previous(out_dir / f"{r}.json.gz")) for r in regions}
        finally:
            ro.close()
        for old in out_dir.parent.glob("trust-*.json"):   # (a region nobody shares from any more: its ids go too)
            if old.stem[len("trust-"):] not in data:
                old.unlink(missing_ok=True)
        for region, d in data.items():
            p = out_dir / f"{region}.json.gz"
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(json.dumps(d, separators=(",", ":")).encode()))
            tmp.replace(p)
            files.append(p)
            # (the trust notes, for --trust: beside the database, never in the served folder)
            notes = out_dir.parent / f"trust-{region}.json"
            tmp = notes.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.trust_notes.get(region, {})), encoding="utf-8")
            tmp.replace(notes)
        return files

    def block(self, prefixes, why: str = "", on: bool = True) -> list[str]:
        # (and its dashboard sessions end, dash.end_sessions: 2026-12-02, the security review)
        """leave installs (and their families) out of everything shared, or let them back in: by an id's first 6+
        characters, as --trust shows them. The ids it matched"""
        done = []
        with self._writing() as c:
            for p in prefixes:
                p = str(p).strip().lower()
                if len(p) < 6 or not p.isalnum():
                    continue
                table = "installs" if on else "blocked"
                hits = [i for (i,) in c.execute(f"SELECT install FROM {table} WHERE install LIKE ?", (p + "%",))]
                if on and len(hits) == 1:
                    c.execute("INSERT OR REPLACE INTO blocked VALUES (?,?,?)", (hits[0], int(time.time()), why[:200]))
                    dash.end_sessions(c, hits[0])
                    done.append(hits[0])
                elif not on:
                    for i in hits:
                        c.execute("DELETE FROM blocked WHERE install=?", (i,))
                    done += hits
            c.commit()
        self._board_cache.clear()
        return done

    def forget(self, prefix: str, account: bool = False, really: bool = False) -> dict | None:
        """(2026-12-22, PRIVACY.md: "ask to have your uploads removed") one install, or every PC of its account, deleted
        as one not heard from in a year is (wipe_gone): {"installs": [ids], "rows": {table: rows}}. A dry run, nothing
        changed, unless really. None when no single install starts with the prefix (6+ characters); {"own": True} for the
        author's own (as admin_block)"""
        p = str(prefix).strip().lower()
        if len(p) < 6 or not p.isalnum():
            return None
        with self._writing() as c:
            hits = [i for (i,) in c.execute("SELECT install FROM installs WHERE install LIKE ?", (p + "%",))]
            if len(hits) != 1:
                return None
            if account:
                hits = [i for (i,) in c.execute(
                    "SELECT install FROM account_installs WHERE account = (SELECT account FROM account_installs WHERE "
                    "install=?) ORDER BY linked, install", (hits[0],))] or hits
            if set(hits) & set(dash.admin_installs(c)):
                return {"own": True}
            c.execute("DROP TABLE IF EXISTS temp.gone")
            c.execute("CREATE TEMP TABLE gone (install TEXT)")
            c.executemany("INSERT INTO temp.gone VALUES (?)", [(i,) for i in hits])
            rows = wipe_gone(c)
            if really:
                c.execute("DROP TABLE temp.gone")
                c.commit()
            else:
                c.rollback()
                c.execute("DROP TABLE IF EXISTS temp.gone")
                c.commit()
        return {"installs": hits, "rows": rows}

    def blocked(self) -> list[tuple]:
        """(install, when, why) for each blocked install"""
        with self.lock:
            return self.con.execute("SELECT install, t, why FROM blocked ORDER BY t").fetchall()


MAX_INFLATED = 8_000_000       # an upload may expand to at most this (a gzip bomb stops here). 2026-12-15, the security
# review: was 20 MB, and a 19 KB gzip of "1.5,1.5,..." to 20 MB took 183 MB to parse. The biggest real upload, a full
# one from the owner's 17 days of play, is about 1 MB unpacked
PARSE_SLOTS = 2                # uploads unpacked, parsed and checked at once (the rest wait SLOT_WAIT, then 503): with
# MAX_CONNECTIONS of them at once, a few big ones could take the service past its 512 MB (2026-12-15, the security review)
# what's published counts only installs this old, and each install once (2026-11-29, the security pass: drop rates and
# sales were raw totals across installs, so one install sending "10 million drops" moved them, and a burst of new installs
# from one address could outvote the rest)
ESTABLISHED_SECS = 86400
MIN_UPLOAD_DAYS = 2            # ...and uploaded on this many different days (UTC), 2026-11-30
MAX_PER_CORPSE = 20            # an install's drops of one item per corpse, at most (no mob drops more)
MIN_INSTALL_CORPSES = 5        # an install's corpses of a mob for its drop rate to count
MAX_INSTALL_COUNT = 2_000      # an install's sales (sold, expired or cancelled) of an item, at most
MAX_INSTALL_NODES = 20_000     # an install's gathered quantity of an item in a zone, at most
MAX_INSTALL_CORPSES = 50_000   # an install's corpses of a mob, at most
# reports to the author's Discord: at most these many, the rest kept (--reports) and summed up in one note
DISCORD_PER_HOUR, DISCORD_PER_DAY = 30, 100
MAX_REPORTS_PER_IP_DAY = 20
MAX_REPORTS_A_DAY = 10         # reports an install may send a day (2026-11-28: a player's own words, by hand)
KEEP_REPORT_DAYS = 365         # a report's kept a year (PRIVACY.md)
MAX_REPORT = 64_000            # bytes, a report's body
REPORT_KINDS = ("bug", "route", "idea", "note")   # (note: a quest tip, 2026-12-01)
# new install ids one address may create: a day, and an hour (2026-11-29, the owner: "yes do it". It was 3 a day,
# which one evening's testing used up from the owner's own address; many players share an address without knowing it:
# a household, a university, a mobile provider's hundreds of customers. The hour's cap still stops a script making
# installs, and nothing is published unless MIN_INSTALLS installs agree)
NEW_INSTALLS_PER_IP = 30
NEW_INSTALLS_PER_IP_HOUR = 10
MAX_ROWS = 200_000             # rows of any one kind in an upload
MAX_INSTALL_PATHS = 20_000     # walked stretches kept per install, the most walked (2026-12-19, the owner's disk
                               # projection: 85 bytes each, the addon keeps up to ~60,000; the busiest carry the route)
KEEP_SCANS_DAYS = 30
KEEP_LOG_DAYS = 90
KEEP_UPLOAD_IDS_DAYS = 30      # (the companion sends the same upload again for up to share.PENDING_DAYS)
UPLOAD_ID_RE = re.compile(r"^[0-9a-f]{16,64}\Z")
MAX_CONNECTIONS = 32
SOCKET_TIMEOUT = 15
BODY_SECS = 120                # a request's whole body must come within this (2026-11-29, the security pass)
MAX_OPEN_PER_IP = 8            # requests with a body one address may have open at once (a companion sends one at a time)
MAX_READING = 64_000_000       # bytes of request bodies held at once for installs with their token (the service has 512 MB)
MAX_READING_NEW = 10_000_000   # ...and for everyone else: a first upload from a companion that hasn't registered
MAX_READING_PER_IP = 16_000_000   # ...and of either, for one address
SLOT_WAIT = 30                 # seconds a request waits for one of MAX_CONNECTIONS, then 503
# (2026-11-29, the security pass, second round)
# a summed figure (sales counts, gathered quantities, corpses, kill-pace kills, hours) takes each install's part up to
# FAIR_SHARE times the middle install's (at least FAIR_FLOOR): one install's 2,000 "sold" beside the others' 5 no
# longer makes an item look like it sells hundreds a day. The published medians were already safe from one install
FAIR_SHARE, FAIR_FLOOR = 5, 10
# rows an install may have stored in each table (the "learned" tables hold only its latest set, so MAX_ROWS caps those).
# The owner's own data, 2026-11-29: ~8,000 scan rows an hour scanned, 241 quests, 135 mobs and 584 mob-item pairs; these
# are many times a heavy player's. Past them an upload is still taken, the rest of that kind left out ("full")
MAX_INSTALL_ROWS = {"scans": 2_000_000, "sales": 500_000, "quests": 50_000, "kills": 20_000, "drops": 100_000,
                    "rates": 20_000, "nodes": 20_000, "errors": 1_000, "pace": 500, "slow": 2_000}
# Goldfang's slow moments (2026-12-06): an upload's rows at most (the addon keeps 40 tags, the companion 60), a tag's
# characters (as the companion's wowgold.slowspots.TAG_RE: a test keeps the two agreeing), a version's, a step kind's,
# and the context kept with the worst
MAX_SLOW_ROWS = 100
SLOW_TAG_RE = re.compile(r"^[A-Za-z0-9 _.:#,'()/<>+&-]{1,120}$")
SLOW_VERSION_RE = re.compile(r"^[A-Za-z0-9.+-]{1,20}$")
SLOW_KIND_RE = re.compile(r"^[a-z]{1,8}$")
SLOW_CONTEXT = ("band", "zone", "fight", "kind", "log", "qitems")
SLOW_MAX_MS = 60_000.0
SCAN_AHEAD = 2 * 3600          # a scan dated more than this ahead of the server's clock: left out (and not published)
MIN_FREE_BYTES = 2_000_000_000  # uploads and reports wait while the disk has less free (it's shared with other sites)
BUSY_MS = 5000                 # a write that meets sqlite's lock waits this long, then the request gets 503
IP_SECRET_ENV = "GOLDFANG_IP_SECRET"   # the address hash's key: from the environment only (/etc/goldfang/ip.env)
MIN_IP_SECRET = 32             # characters, at least (`openssl rand -hex 32` gives 64)
# "How you compare" and the leaderboards (2026-11-30, the owner: "make sure we're not counting any gold that's earn't
# through trades or random mail"; "I want to avoid goldbuyers leading the board"). What counts is gold earned out in the
# world only (the companion's week_stats): no trades, mail, auction house or bank
BANDS = ("1-29", "30-49", "50-60")
# the most an hour out in the world can plausibly earn, in copper: 15g, 40g, 100g. Over it (or earned past cap * hours,
# or more hours than a week has) a row is kept but left out of the boards and of compare, and listed by --names
BAND_CAP = {"1-29": 150_000, "30-49": 400_000, "50-60": 1_000_000}
WEEK_HOURS = 7 * 24
MIN_COMPARE_INSTALLS = 5       # (not 3: a percentile from 3 players says too much about each of them)
MAX_WEEK_ROWS = 50             # characters in an upload's "week"
MAX_BOARD = 32_000             # bytes, a leaderboard post
MAX_BOARD_CHARS = 20           # characters in one post (and as many "off")
MAX_BOARD_ROWS = 50            # board rows an install may have stored (the newest kept)
MAX_BOARDS_A_DAY = 48          # leaderboard posts an install may make a day (the companion's is hourly)
BOARD_MAX_AGE = 8 * 86400      # a row not updated in this long is off the boards (and out of compare)
KEEP_BOARD_DAYS = 30           # ...and deleted after this
KEEP_HISTORY_DAYS = 366        # your dashboard's history: a year (PRIVACY.md)
KEEP_GONE_DAYS = 365           # an install not heard from in a year: all it shared, and then its account if empty (PRIVACY.md)
# (a blocked install's id and reason stay: what the owner left out stays out. A Battle.net link is its account's, which
# another PC may still use: it goes with the account, dash.forget_empty)
KEEP_GONE_SPARE = ("blocked", "account_bnet")
BOARD_TOP = 25
# trust (2026-12-01): how much each install's numbers count in what's published
MAX_LEVEL_BAND = 60            # a quest row's band at the level cap (the companion's 5-level bands)
TRUST_FULL_DAYS = 7            # days uploaded on for an install to count in full (2 days: 2/7)
TRUST_EXACT = 10               # up to this many installs on a number, each is checked against the others' middle
TRUST_MIN_CHECKS = 5           # agreement counts once an install has this many numbers others also have
MIN_WEIGHT = 0.75              # trust behind a published number, at least (three installs 2 days in: 3 x 2/7)
AGREE = {"quest": (1.5, 100), "price": (3.0, 100)}   # within this factor of the middle one, with a floor in copper
STUCK_MINUTES = 20             # a quest step first in the guide this long (its middle stall) counts as stuck
MIN_STUCK_INSTALLS = 2         # ...by this many installs, to be listed
MAX_DAILY_MOVE = 1.5           # a published number moves at most this many times over a day (prices excepted)
BOARD_PER_INSTALL = 3          # places one install may hold on a board (its best characters)
MAX_NEW_NAMES_A_DAY = 5        # new names an install may start in a day (each waits for review)
BOARD_GPH_HOURS = 3            # the gold-an-hour board needs this many hours in the week
BOARD_CACHE_SECS = 300
RANKED_SETTLE_SECS = 600       # matches settled at most this often (on a post or the page)
HOARD_START = 1796947200       # 2026-12-11 00:00 UTC: the Hoard's finds count from here (older loot was seeded in game)
HOARD_LIST = 50                # first finds on the page
MAX_FINDS = 200                # finds in one post (the companion sends what's new since its last)
MAX_INSTALL_FINDS = 5_000      # finds kept an install (the Hoard has 799 items)
FIND_LATE = 2 * 86400          # a find told this long after its time counts from when it was told, for who was first
RANKED_LADDER = 100            # places on a region's ranked ladder
RANKED_KEEP_DAYS = 30          # a character's days kept (matches use the last ranked.MATCH_MAX_AGE)
MAX_RANKED_DAYS = 8 * MAX_BOARD_CHARS   # day rows in one post: a week and today, each character
BOUNTY_START = 1_795_824_000   # 2026-11-28 00:00 UTC: no bounty streak is longer than the days since (Goldfang 0.28.0)
ANON = "A player"              # a name not approved (yet)
# a board row's name (n), when it's the row's own: its owner is the row's install, or another PC of the same account
NAME_JOIN = ("LEFT JOIN names n ON n.name = b.name AND (n.owner IS NULL OR n.owner = b.install OR "
             "(SELECT account FROM account_installs WHERE install = n.owner) = "
             "(SELECT account FROM account_installs WHERE install = b.install)) ")
DASH_PATHS = ("/v1/login", "/v1/logout", "/v1/me", "/v1/me/paths", "/v1/me/move", "/v1/admin/names",
              "/v1/admin/overview", "/v1/admin/block", "/v1/me/pcs")   # (the dashboard's and the
# admin page's, called from the site)
MAX_LOGIN = 512                # bytes, a login's body
# Signing in with Battle.net (2026-12-19, server/dash.py): Blizzard's authorization code flow, its one global host
# (community.developer.battle.net, "Authorization Code Flow": authorize, token with the client's id and secret as HTTP
# basic, userinfo with the access token: the account's id and BattleTag). Only the id is used, keyed (dash.bnet_hash);
# the token is used once and never kept
BNET_AUTHORIZE = "https://oauth.battle.net/authorize"
BNET_TOKEN = "https://oauth.battle.net/token"
BNET_USERINFO = "https://oauth.battle.net/userinfo"
BNET_REDIRECT = "https://share.goldfang.gg/v1/bnet/back"   # (as registered on the client in Blizzard's API Access tool)
BNET_COOKIE = "gf_bnet"        # the browser that started a sign-in is the one it comes back to (a link someone sends you
                               # can't sign your Battle.net in to their Goldfang)
DASHBOARD_PAGE = "https://goldfang.gg/me.html"
ADMIN_PAGE = "https://goldfang.gg/admin.html"
BOARD_ORIGINS = ("https://goldfang.gg", "http://localhost:8791")   # (the site, and its local preview)


def established(c, now: int) -> set:
    """the installs whose data counts: a day old or more (ESTABLISHED_SECS; 2026-11-29, the security pass) and uploaded on
    MIN_UPLOAD_DAYS different days (2026-11-30, the owner: "do all of them": a batch of fake installs made from many
    addresses has to keep coming back for days before it counts). Leaderboard posts are in the log too"""
    days = days_shared(c)
    return {i for (i,) in c.execute("SELECT install FROM installs WHERE first <= ?", (now - ESTABLISHED_SECS,))
            if days.get(i, 0) >= MIN_UPLOAD_DAYS}


def days_shared(c) -> dict:
    """{install: the different days (UTC) it has uploaded on}: the upload log's, and those from before it (old_days).
    2026-12-22, the review: any install older than the log counted in full, so one made and left alone for 90 days did"""
    days = dict(c.execute("SELECT install, COUNT(DISTINCT t / 86400) FROM uploads GROUP BY install"))
    for i, n in c.execute("SELECT install, old_days FROM installs WHERE old_days > 0"):
        days[i] = days.get(i, 0) + n
    return days


def log_starts(now: int) -> int:
    """the first day (UTC day number) the upload log keeps: whole days, so none is counted twice (days_shared)"""
    return now // 86400 - KEEP_LOG_DAYS


def band_label(level) -> str:
    """a level (or a 5-level band's floor) as the boards' band"""
    lv = int(level or 0)
    return "1-29" if lv < 30 else "30-49" if lv < 50 else "50-60"


def suspicious(level, earned, hours, streak=0, now: int | None = None) -> str:
    """why a row is past what's plausible ("" when it isn't): gold an hour over the band's cap, more hours than a week
    has, a bounty streak longer than the bounty has existed"""
    cap = BAND_CAP[band_label(level)]
    if hours > WEEK_HOURS:
        return f"{hours:.1f} hours in a week"
    if earned > cap * hours:
        return f"{earned / 10000:.0f}g in {hours:.2f}h, over {cap // 10000}g/h"
    days = ((now or time.time()) - BOUNTY_START) // 86400 + 2
    if streak and streak > days:
        return f"a {streak}-day bounty streak (the bounty is {days - 1} days old)"
    return ""


def percentile(sorted_vals: list, q: float) -> float:
    """the q-th percentile (0-100) of sorted values, linear between the nearest two"""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * q / 100
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


# a leaderboard name (2026-11-30): 3-16 letters, digits and single spaces, a letter first. Not a link or an advert, nothing
# from a short list of slurs; every name is reviewed by the author anyway (--names), so the list needn't be complete.
# The companion checks the same rules first (wowgold.share.board_name_problem; a test keeps the two agreeing)
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 ]{2,15}$")
LINK_WORDS = ("www", "http", "discord", "twitch", "ttv", "youtube", "dotcom", "dotnet", "dotorg", "dotgg", "dotio")
TLD_WORDS = {"com", "net", "org", "gg", "io"}
GOLD_WORDS = ("gold", "g0ld", "gld")
SELL_WORDS = ("buy", "sell", "cheap", "shop", "store", "fast", "delivery", "boost")
# (matched anywhere, after 0->o 1->i 3->e 4->a 5->s 7->t; WORD_SLURS only as a whole word: they're inside ordinary words)
SLURS = {"fuck", "fuk", "fck", "shit", "cunt", "nigger", "nigga", "niga", "faggot", "fagot", "retard", "whore", "slut",
         "bitch", "nazi", "hitler", "porn", "penis", "vagina", "pussy", "asshole", "wanker", "twat", "tranny", "kike",
         "dildo", "molest", "pedophile", "paedo"}
WORD_SLURS = {"fag", "rape", "rapist", "cum", "spic", "chink", "dick", "cock", "coon", "gook", "ass", "tits", "sex", "kkk",
              "jizz", "pedo", "wank"}
_LEET = str.maketrans("013457", "oieast")


class NameRefused(ValueError):
    """a leaderboard name the rules turn down: the 400's reason"""


def name_problem(name) -> str:
    """why a leaderboard name is refused ("" when it's fine)"""
    if not isinstance(name, str):
        return "not text"
    n = name.strip()
    if "  " in n:
        return "two spaces in a row"
    if not NAME_RE.match(n):
        return "3 to 16 A to Z letters (no accents), digits or spaces, starting with a letter"
    low = n.lower()
    flat = re.sub(r"[^a-z0-9]", "", low)
    words = low.split()
    if any(w in flat for w in LINK_WORDS) or (len(words) > 1 and words[-1] in TLD_WORDS) or \
            any(w in TLD_WORDS for w in words[1:-1]):
        return "looks like a link"
    if re.search(r"\d{4,}", flat):
        return "looks like an advert (4 or more digits)"
    if any(g in flat for g in GOLD_WORDS) and any(s in flat for s in SELL_WORDS):
        return "looks like an advert"
    leet = flat.translate(_LEET)
    if any(s in flat or s in leet for s in SLURS) or any(w in WORD_SLURS or w.translate(_LEET) in WORD_SLURS for w in words):
        return "not allowed"
    return ""


def _cid(v) -> str:
    if not isinstance(v, str) or len(v) != 16 or any(ch not in "0123456789abcdef" for ch in v):
        raise ValueError("bad character id")
    return v


def validate_board(b) -> tuple[list, list]:
    """([(cid, name, region, level, earned, hours, streak)], [cid off]): a leaderboard post, every field checked; a name
    the rules refuse raises NameRefused (the whole post refused, its reason the answer)"""
    if not isinstance(b, dict):
        raise TypeError("expected an object")
    chars, off = b.get("chars") or [], b.get("off") or []
    if not isinstance(chars, list) or not isinstance(off, list) or len(chars) > MAX_BOARD_CHARS or len(off) > MAX_BOARD_CHARS:
        raise ValueError(f"chars and off: lists of at most {MAX_BOARD_CHARS}")
    rows, seen = [], set()
    for x in chars:
        if not isinstance(x, list) or len(x) != 7:
            raise ValueError("a row isn't 7 fields")
        cid = _cid(x[0])
        if cid in seen:
            raise ValueError("a character twice")
        seen.add(cid)
        why = name_problem(x[1])
        if why:
            raise NameRefused(f"name {safe_text(str(x[1]))[:20]!r}: {why}")
        if x[2] not in REGIONS:
            raise ValueError("region")
        rows.append((cid, x[1].strip(), x[2], _int(x[3], 1, 60), _int(x[4], 0, 10 ** 11), round(_num(x[5], 0, 10 ** 4), 2),
                     _int(x[6], 0, 10 ** 5)))
    return rows, [_cid(x) for x in off]


def validate_days(b, cids: set, now: int) -> list:
    """[(cid, day, level, earned, hours)]: a leaderboard post's days for ranked (2026-12-09), each for a character the
    same post sends, up to a day's hours. Days outside the last week and today (UTC day numbers) are left out. Absent (an
    older companion): []"""
    xs = b.get("days") if isinstance(b, dict) else None
    if xs is None:
        return []
    if not isinstance(xs, list) or len(xs) > MAX_RANKED_DAYS:
        raise ValueError(f"days: a list of at most {MAX_RANKED_DAYS}")
    today, rows, seen = now // 86400, [], set()
    for x in xs:
        if not isinstance(x, list) or len(x) != 5:
            raise ValueError("a day isn't 5 fields")
        cid = _cid(x[0])
        if cid not in cids:
            raise ValueError("a day for a character the post doesn't send")
        day = _int(x[1], 0)
        if not today - 7 <= day <= today:   # (left out, not refused: a PC's clock a little off mustn't lose the post)
            continue
        if (cid, day) in seen:
            raise ValueError("a day twice")
        seen.add((cid, day))
        rows.append((cid, day, _int(x[2], 1, 60), _int(x[3], 0, 10 ** 10), round(_num(x[4], 0, 24), 2)))
    return rows


def validate_finds(b, cids: set, now: int) -> list:
    """[(cid, item, t)]: a leaderboard post's Hoard finds (2026-12-10), each for a character the same post sends; finds
    from before HOARD_START or ahead of now are left out. Absent (an older companion): []"""
    xs = b.get("finds") if isinstance(b, dict) else None
    if xs is None:
        return []
    if not isinstance(xs, list) or len(xs) > MAX_FINDS:
        raise ValueError(f"finds: a list of at most {MAX_FINDS}")
    rows = []
    for x in xs:
        if not isinstance(x, list) or len(x) != 3:
            raise ValueError("a find isn't 3 fields")
        cid = _cid(x[0])
        if cid not in cids:
            raise ValueError("a find for a character the post doesn't send")
        item, t = _int(x[1], 1, 10 ** 7), _int(x[2], 0)
        if HOARD_START <= t <= now + 300:
            rows.append((cid, item, t))
    return rows


def fair_sum(values) -> int | float:
    """the sum, each value capped at FAIR_SHARE times the median (at least FAIR_FLOOR): one install can't make a total"""
    vs = list(values)
    if not vs:
        return 0
    cap = max(FAIR_SHARE * statistics.median(vs), FAIR_FLOOR)
    return sum(min(v, cap) for v in vs)


def net_group(ip: str) -> str:
    """an address's network, for an install's family: IPv4 by its /24, IPv6 by its /48 (2026-12-01)"""
    import ipaddress
    s = (ip or "").strip()
    try:
        a = ipaddress.ip_address(s.split("%")[0])
    except ValueError:
        return s
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    return str(ipaddress.ip_network(f"{a}/{24 if a.version == 4 else 48}", strict=False))


def family_for(c, install: str, net_h: str, now: int) -> str:
    """a new install's family: the first install made from its network in the last day, if that one began its own
    family, else its own id. (Never inherited: 2026-12-01, the review. Each install joining whoever came the day before
    chained a busy network's installs, a mobile or shared /24, into one family for weeks)"""
    if net_h:
        row = c.execute("SELECT install FROM installs WHERE net_hash=? AND first > ? "
                        "AND (family IS NULL OR family = install) ORDER BY first, install LIMIT 1",
                        (net_h, now - 86400)).fetchone()
        if row:
            return row[0]
    return install


def counted(c, now: int) -> set:
    """the established installs, less those the owner blocked (--block) and their families (2026-12-01)"""
    est = established(c, now)
    out = left_out(c)
    return est - out if out else est


def left_out(c) -> set:
    """the installs the owner blocked (--block) and their families"""
    blocked = {i for (i,) in c.execute("SELECT install FROM blocked")}
    if not blocked:
        return set()
    fam = dict(c.execute("SELECT install, COALESCE(family, install) FROM installs"))
    out_fams = {fam.get(i, i) for i in blocked} | blocked
    return blocked | {i for i, f in fam.items() if f in out_fams}


def _version_key(v: str) -> tuple:
    """a version for sorting: its numbers ("0.29.40" -> (0, 29, 40))"""
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def slow_doing(d: dict) -> str:
    """what the player was doing at a slow moment's worst, in words (--slow)"""
    p = []
    if d.get("band") is not None:
        p.append(f"level {d['band']}" + (f"-{d['band'] + 4}" if d["band"] < 60 else ""))
    if d.get("zone"):
        p.append(safe_text(d["zone"]))
    if d.get("fight"):
        p.append("in a fight")
    if d.get("kind"):
        p.append(f"step {d['kind']}")
    if d.get("log") is not None:
        p.append(f"{d['log']} quests")
    if d.get("qitems") is not None:
        p.append(f"{d['qitems']} quest items")
    return ", ".join(p)


def wmedian(pairs) -> float:
    """the weighted median of (value, weight) pairs: the plain median when the weights are equal (the middle two
    averaged when they split it evenly). 0 with nothing"""
    pairs = sorted((v, wt) for v, wt in pairs if wt > 0)
    if not pairs:
        return 0
    total = sum(wt for _, wt in pairs)
    run = 0.0
    for k, (v, wt) in enumerate(pairs):
        run += wt
        if abs(run - total / 2) <= 1e-9 * total and k + 1 < len(pairs):
            return (v + pairs[k + 1][0]) / 2
        if run > total / 2:
            return v
    return pairs[-1][0]


def agrees(v, mid, kind: str) -> bool:
    """a number everyone should see much the same (a quest's money, an item's price) is near the middle one: within
    AGREE[kind]'s factor, with its floor in copper, so 1c against 3c isn't a disagreement"""
    factor, floor = AGREE[kind]
    hi, lo = max(v, mid) + floor, min(v, mid) + floor
    return lo > 0 and hi / lo <= factor


def majority(kept: dict, per: dict, w: dict) -> bool:
    """the installs that agree hold over half the trust of all that sent a number (the rest were left out of it)"""
    return sum(w.get(i, 0) for i in kept) > sum(w.get(i, 0) for i in per) / 2


def enough(per: dict, w: dict, n: int) -> bool:
    """n+ installs behind a number, and MIN_WEIGHT of trust between them"""
    return len(per) >= n and sum(w.get(i, 0) for i in per) >= MIN_WEIGHT - 1e-9


def trust(c, est: set, now: int, qrows: dict, prows: dict) -> tuple[dict, dict]:
    """({install: weight 0-1}, {install's first 8: how it was weighed}) for the published numbers (2026-12-01).
    The weight is time times agreement. Time: the days an install has uploaded on, full at TRUST_FULL_DAYS. Agreement: its quest money and prices against the rest's middle, where 2+
    others have the same one; from TRUST_MIN_CHECKS of them, full at 90% agreeing and nothing at 50% or less"""
    days = days_shared(c)
    age = {i: min(1.0, days.get(i, 0) / TRUST_FULL_DAYS) for i in est}
    checks = {i: [0, 0] for i in est}   # agreed, checked
    for kind, rows in (("quest", qrows), ("price", prows)):
        for per in rows.values():
            # (a quest handed in at 60 pays gold in place of its XP: not a disagreement, so not checked)
            per = {i: v for i, v in per.items() if i in est and not (kind == "quest" and v[2] >= MAX_LEVEL_BAND)}
            if len(per) < 3:
                continue
            # (against the others' middle while there are few; past TRUST_EXACT, everyone's, where one install hardly
            # moves it: the others' middle for each of hundreds of installs on thousands of prices took minutes)
            whole = wmedian([(o[0], max(age[j], 1e-6)) for j, o in per.items()]) if len(per) > TRUST_EXACT else None
            for i, v in per.items():
                mid = whole if whole is not None else wmedian([(o[0], max(age[j], 1e-6)) for j, o in per.items() if j != i])
                checks[i][1] += 1
                checks[i][0] += agrees(v[0], mid, kind)
    w, info = {}, {}
    for i in est:
        ok, n = checks[i]
        agree = 1.0 if n < TRUST_MIN_CHECKS else max(0.0, min(1.0, (ok / n - 0.5) / 0.4))
        w[i] = round(age[i] * agree, 3)
        info[i[:8]] = {"weight": w[i], "days": days.get(i, 0), "agreed": ok, "checked": n}
    return w, info


def steady(out: dict, prev: dict | None) -> list[str]:
    """a published number moves at most MAX_DAILY_MOVE times over a day from the last file's, pro rata (prices, sales
    and counts excepted: an auction house can really double overnight). The ones held back, for --trust. 2026-12-01"""
    if not isinstance(prev, dict) or not isinstance(prev.get("at"), int):
        return []
    hours = max(0.0, min(7 * 24.0, (out["at"] - prev["at"]) / 3600))
    f = MAX_DAILY_MOVE ** (hours / 24)
    pinned = []

    def hold(new, old, name, digits=None):
        if not isinstance(old, (int, float)) or isinstance(old, bool) or old <= 0 or not isinstance(new, (int, float)):
            return new
        lo, hi = old / f, old * f
        if lo <= new <= hi:
            return new
        pinned.append(name)
        v = min(max(new, lo), hi)
        return int(round(v)) if digits is None else round(v, digits)

    for q, row in out["quests"].items():
        old = (prev.get("quests") or {}).get(q)
        if isinstance(old, list) and len(old) >= 2:
            row[0] = hold(row[0], old[0], f"quest {q} money")
            row[1] = hold(row[1], old[1], f"quest {q} xp")
    olds = {(r.get("zone"), r.get("band"), r.get("kind")): r for r in prev.get("rates") or [] if isinstance(r, dict)}
    for r in out["rates"]:
        old = olds.get((r["zone"], r["band"], r["kind"]))
        if old:
            r["gph"] = hold(r["gph"], old.get("gph"), f"rate {r['zone']} {r['band']} {r['kind']} gold")
            r["xph"] = hold(r["xph"], old.get("xph"), f"rate {r['zone']} {r['band']} {r['kind']} xp")
    olds = {(r.get("cls"), r.get("band")): r for r in prev.get("pace") or [] if isinstance(r, dict)}
    for r in out["pace"]:
        old = olds.get((r["cls"], r["band"]))
        if old:
            r["mean"] = hold(r["mean"], old.get("mean"), f"pace {r['cls']} {r['band']}", 1)
            r["median"] = hold(r["median"], old.get("median"), f"pace {r['cls']} {r['band']} median", 1)
    for q, row in out["questtimes"].items():
        old = (prev.get("questtimes") or {}).get(q)
        if isinstance(old, list) and old:
            row[0] = hold(row[0], old[0], f"quest {q} minutes", 1)
    for npc, d in out["drops"].items():
        old = ((prev.get("drops") or {}).get(npc) or {}).get("items") or {}
        for item, rate in d["items"].items():
            d["items"][item] = hold(rate, old.get(item), f"drop {npc} {item}", 4)
    return pinned


def previous(path: Path) -> dict | None:
    """the published file a publish replaces (for steady); None when there's none or it can't be read"""
    try:
        return json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, ValueError, EOFError):
        return None


def one_a_family(c, installs: set) -> set:
    """of these installs, one a family (its oldest): what the published files count (2026-12-01)"""
    keep = {}
    for install, family, first in c.execute("SELECT install, COALESCE(family, install), first FROM installs"):
        if install in installs and (family not in keep or (first, install) < keep[family][1:]):
            keep[family] = (install, first, install)
    return {v[0] for v in keep.values()}


def ip_group(ip: str) -> str:
    """what an address counts as for the per-address limits: IPv4 as it is, IPv6 by its /64 (a home or a phone gets a
    whole /64, so each of its addresses counting alone let one machine make new installs without end), an IPv4-mapped
    IPv6 address as its IPv4 one (2026-11-29, the security pass)"""
    import ipaddress
    s = (ip or "").strip()
    try:
        a = ipaddress.ip_address(s.split("%")[0])
    except ValueError:
        return s
    if a.version == 6:
        if a.ipv4_mapped:
            return str(a.ipv4_mapped)
        return str(ipaddress.ip_network(f"{a}/64", strict=False))
    return str(a)


def ip_secret_from_env(environ=None) -> str | None:
    """GOLDFANG_IP_SECRET, when it's long enough; None otherwise. Never printed or logged"""
    import os
    v = (environ if environ is not None else os.environ).get(IP_SECRET_ENV, "").strip()
    return v if len(v) >= MIN_IP_SECRET else None


def _no_constant(name):
    raise ValueError(f"{name} isn't a number")


def _feed_json(data: bytes):
    """a price feed (gzip) parsed, unpacked to at most MAX_FEED_INFLATED (2026-12-20, the security review: three
    uncapped gzip.decompress calls on the feed, the last one and the one held back)"""
    import zlib
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        out = d.decompress(data, MAX_FEED_INFLATED)
        if d.unconsumed_tail or len(out) >= MAX_FEED_INFLATED:
            raise ValueError("expands too far")
        out += d.flush()
    except zlib.error as e:
        raise ValueError(f"not gzip ({e})") from None
    if not d.eof:
        raise ValueError("cut short")
    return json.loads(out)


# The region's prices for goldfang.gg's public price page (2026-12-21): off unless GOLDFANG_PUBLIC_PRICES=1, the owner's
# decision (Blizzard's API terms: "to end users for their personal use via Your Application"). Never a house's own prices or
# listings: one figure an item over the faction houses, as the addon's shipped region prices are
PUBLIC_PRICES_ENV = "GOLDFANG_PUBLIC_PRICES"
PUBLIC_MIN_HOUSES = 3          # an item priced in fewer houses isn't a region price
PUBLIC_REGION_SCALE = 1.16     # sold a day: wowgold.pricefeed.REGION_SCALE, so the page and the tooltips agree
_PUBLIC_CACHE: dict = {}
_PUBLIC_LOCK = threading.Lock()


def region_prices(feed: dict) -> dict:
    """{at, region, houses, source, items: {id: [price, low, high, sold a day, this week's change in %]}}: the middle
    house's market price, the 20th and 80th percentile houses', the houses' mean sold a day, their middle change"""
    fx = {f: k for k, f in enumerate(feed.get("fields") or [])}
    hx = {f: k for k, f in enumerate(feed.get("histFields") or [])}
    live = [h for h in (feed.get("houses") or {}).values()
            if isinstance(h, dict) and h.get("items") and "Blackwater" not in (h.get("name") or "")]

    def num(row, k):
        v = row[k] if k is not None and isinstance(row, list) and k < len(row) else None
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None
    price, sold, week = {}, {}, {}
    for h in live:
        hist = h.get("hist") or {}
        for i, row in h["items"].items():
            m, s = num(row, fx.get("market")), num(row, fx.get("spd"))
            if m and m > 0:
                price.setdefault(i, []).append(m)
            if s is not None:
                sold[i] = sold.get(i, 0) + s
            c = num(hist.get(i), hx.get("chg7"))
            if c is not None:
                week.setdefault(i, []).append(c)
    items = {}
    for i, ps in price.items():
        if len(ps) < min(PUBLIC_MIN_HOUSES, len(live)) or not str(i).isdigit():
            continue
        ps.sort()
        cut = len(ps) // 5
        c = week.get(i) or []
        items[str(int(i))] = [int(round(statistics.median(ps))), int(ps[cut]), int(ps[-1 - cut]),
                              round(sold.get(i, 0) / len(live) * PUBLIC_REGION_SCALE, 1),
                              int(round(statistics.median(c) * 100)) if len(c) >= min(PUBLIC_MIN_HOUSES, len(live)) else None]
    return {"at": int(feed.get("at") or 0), "region": feed.get("region"), "houses": len(live),
            "source": str(feed.get("source") or ""), "items": items}


def region_prices_json(pub: Path, region: str, now: float | None = None) -> bytes | None:
    """region_prices of the feed being served, worked out once a feed; None: no feed, unreadable, or over PRICES_MAX_AGE"""
    f = Path(pub) / f"prices-{region}.json.gz"
    with _PUBLIC_LOCK:
        try:
            st = f.stat()
            key = (str(f), st.st_mtime_ns, st.st_size)
            hit = _PUBLIC_CACHE.get(region)
            if not hit or hit[0] != key:
                d = region_prices(_feed_json(f.read_bytes()))
                hit = (key, d["at"], json.dumps(d, separators=(",", ":")).encode())
                _PUBLIC_CACHE[region] = hit
        except (OSError, ValueError, TypeError, AttributeError):
            return None
    return hit[2] if (now or time.time()) - hit[1] <= PRICES_MAX_AGE else None


def _inflate(body: bytes) -> bytes:
    """The upload, gunzipped with a size cap (plain JSON passes through)."""
    import zlib
    if body[:2] != b"\x1f\x8b":
        return body
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = d.decompress(body, MAX_INFLATED)
    if d.unconsumed_tail or len(out) >= MAX_INFLATED:
        raise ValueError("expands too far")
    return out


class OutOfRange(ValueError):
    """a number, but not one its field can have"""


def _kept(xs: list, key: str, make) -> list:
    """make(row) for each row, without those holding a number out of range: one price of 0 in a scan, or one odd count,
    refused everything a player had sent, every hour (2026-12-23). A row of the wrong shape still refuses the upload, and
    so do rows mostly out of range: that's no companion's"""
    out, bad = [], 0
    for x in xs:
        try:
            out.append(make(x))
        except OutOfRange:
            bad += 1
    if bad * 2 > len(xs):
        raise ValueError(f"{key}: most rows out of range")
    return out


def _int(v, lo=None, hi=None, none=False):
    if hi is None:   # (unbounded fields: an id or a time; past 2**63 sqlite raised OverflowError mid-insert)
        hi = 2 ** 31 - 1
    if v is None and none:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        raise TypeError(f"expected a number, got {type(v).__name__}")
    v = int(v)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise OutOfRange(f"{v} out of range")
    return v


def _num(v, lo=0.0, hi=1e7):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        raise ValueError("bad number")
    if not lo <= v <= hi:
        raise OutOfRange("number out of range")
    return float(v)


def _str(v, n=64):
    if not isinstance(v, str) or not v or len(v) > n:
        raise TypeError("expected a short string")
    return v


def _rows(b: dict, key: str, n: int) -> list:
    xs = b.get(key) or []
    if not isinstance(xs, list) or len(xs) > MAX_ROWS:
        raise ValueError(f"{key}: not a list, or too long")
    for x in xs:
        if not isinstance(x, list) or len(x) < n:
            raise ValueError(f"{key}: a row is too short")
    return xs


def safe_text(s: str) -> str:
    """control characters (C0 but newline, DEL, C1) and invisible ones (zero-width, direction overrides) and half characters
    (sqlite can't store one: the report got no answer; 2026-12-22, random input) out: what a player
    sent can't move a terminal's cursor, hide text or reverse it (2026-11-29, the security pass)"""
    return "".join(ch for ch in str(s) if ch == "\n" or not (ch < " " or "\x7f" <= ch <= "\x9f" or "\u200b" <= ch <= "\u200f"
                                                             or "\u202a" <= ch <= "\u202e" or "\u2066" <= ch <= "\u2069"
                                                             or "\ud800" <= ch <= "\udfff" or ch == "\ufeff"))


def _text(v, n):
    """a player's own words: a string, cut to n characters, control and invisible characters out (newlines kept)"""
    if v is None:
        return ""
    if not isinstance(v, str):
        raise TypeError("expected text")
    return safe_text(v)[:n].strip()


def validate_report(b: dict) -> dict:
    """{id, t, kind, version, what, expected, ctx}: the report as the companion sends it (wowgold.share.send_reports)"""
    if not isinstance(b, dict):
        raise TypeError("expected an object")
    rid = _str(b.get("id"), 32)
    if not rid.isalnum():
        raise ValueError("bad id")
    kind = b.get("kind")
    if kind not in REPORT_KINDS:
        raise ValueError("bad kind")
    what = _text(b.get("what"), 2000)
    if not what:
        raise ValueError("no text")
    ctx = b.get("ctx") or []
    if not isinstance(ctx, list) or len(ctx) > 80:
        raise ValueError("ctx: not a list, or too long")
    return {"id": rid, "t": _int(b.get("t"), 0, 2 ** 40), "kind": kind, "version": _text(b.get("version"), 16),
            "what": what, "expected": _text(b.get("expected"), 1000), "ctx": [_text(x, 300) for x in ctx]}


KIND_WORDS = {"bug": "Bug", "route": "Route oddity", "idea": "Idea", "note": "Quest tip"}


def _md(s: str) -> str:
    """Discord's formatting characters shown as themselves: a report can't hide a link behind other words or fake a
    heading (2026-11-29, the security pass)"""
    import re
    return re.sub(r"([\\*_~|>#\[\]()`:])", r"\\\1", s)


def discord_message(r: dict) -> dict:
    """the webhook's message for a report: an embed, no pings (allowed_mentions empty: a report can't @everyone), the
    player's words with Discord's formatting neutralised, the time the server got it"""
    desc = _md(r["what"][:1600])
    if r.get("expected"):
        desc += "\n\n**Expected:** " + _md(r["expected"][:500])
    ctx = "\n".join(r.get("ctx") or [])[:950].replace("`", "'")
    # (the version is the player's to send too: neutralised like the rest; 2026-11-29, the security pass)
    embed = {"title": f"{KIND_WORDS.get(r['kind'], r['kind'])} · Goldfang {_md(r.get('version') or '?')}"[:250],
             "description": desc,
             "footer": {"text": f"install {r['install'][:6]} · report {r['id']}"},
             "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r.get("received") or time.time()))}
    if ctx:
        embed["fields"] = [{"name": "Details", "value": "```\n" + ctx + "\n```"}]
    return {"username": "Goldfang reports", "allowed_mentions": {"parse": []}, "embeds": [embed]}


def post_discord(webhook: str, body: dict) -> float:
    """post to the author's Discord channel; 0, or the seconds Discord asks to wait (best effort: a report that can't go
    stays in --reports)"""
    import urllib.error
    import urllib.request
    try:
        req = urllib.request.Request(webhook, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "Goldfang-server"})
        urllib.request.urlopen(req, timeout=15).close()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            try:
                return float(json.loads(e.read() or b"{}").get("retry_after", 2))
            except (ValueError, AttributeError):
                return 2.0
        print("discord post failed:", e.code)
    except Exception as e:  # noqa: BLE001
        print("discord post failed:", type(e).__name__)
    return 0.0


class DiscordQueue:
    """one poster, in order, Discord's own rate limits waited out, and at most DISCORD_PER_HOUR / DISCORD_PER_DAY posts:
    the rest are kept (--reports) and summed up in one note when there's room again (2026-11-29, the security pass: a
    thread per report, no cap: one address's installs could post hundreds a day)"""

    def __init__(self, webhook: str, post=post_discord, clock=time.time):
        import collections
        import queue
        self.webhook, self.post, self.clock = webhook, post, clock
        self.q, self.sent, self.held = queue.Queue(maxsize=1000), collections.deque(), 0
        threading.Thread(target=self._run, daemon=True).start()

    def add(self, r: dict) -> None:
        try:
            self.q.put_nowait(r)
        except Exception:  # noqa: BLE001  (full: kept in --reports)
            self.held += 1

    def room(self) -> bool:
        now = self.clock()
        while self.sent and self.sent[0] < now - 86400:
            self.sent.popleft()
        return len(self.sent) < DISCORD_PER_DAY and sum(1 for s in self.sent if s > now - 3600) < DISCORD_PER_HOUR

    def _send(self, body: dict) -> None:
        for _ in range(5):
            wait = self.post(self.webhook, body)
            if not wait:
                break
            time.sleep(min(wait, 60) + 0.5)
        self.sent.append(self.clock())

    def _run(self) -> None:
        import queue
        while True:
            try:
                r = self.q.get(timeout=600)
            except queue.Empty:
                r = None
            if self.held and self.room():   # (the ones kept back: one note)
                n, self.held = self.held, 0
                self._send({"username": "Goldfang reports", "allowed_mentions": {"parse": []},
                            "content": f"{n} more report{'s' if n > 1 else ''} kept back (over the hourly or daily cap): "
                                       f"python -m server.app --reports"})
            if r is None:
                continue
            if self.room():
                self._send(discord_message(r))
            else:
                self.held += 1


def _zone(v) -> str:
    """a zone's name: short, control and invisible characters out (it's published to every player)"""
    z = safe_text(_str(v)).strip()
    if not z:
        raise ValueError("zone: empty")
    return z


def _validate(b: dict, now: int | None = None) -> tuple[str, dict]:
    """(region, typed rows ready to insert): every field checked, so nothing malformed reaches the tables."""
    now = int(now or time.time())
    region = b.get("region") if b.get("region") in REGIONS else "us"
    # (the house through _int: past 2**63 it failed in sqlite as a 500, not a 400; 2026-11-29, the security pass)
    house = b.get("house")
    house = _int(house, 0) if isinstance(house, int) and not isinstance(house, bool) else None
    big = 10 ** 12
    r = {"scans": [], "sales": [], "quests": [], "kills": [], "drops": [], "rates": [], "nodes": [], "errors": [], "pace": [],
         "slow": [], "learned": bool(b.get("learned")), "learn_paths": [], "learn_doors": [], "learn_mobs": [], "learn_places": [],
         "learn_quests": [], "week": None}
    # "How you compare" (2026-11-30): per character, its 5-level band, gold earned out in the world over the last 7 days
    # and hours out in the world. None when the upload doesn't carry it (an older companion): what's stored stays
    if "week" in b:
        xs = _rows(b, "week", 3)
        if len(xs) > MAX_WEEK_ROWS:
            raise ValueError("week: too many rows")
        r["week"] = [(_int(x[0], 0, 60), min(_int(x[1], 0, big), 10 ** 11), _num(x[2], 0, 10 ** 4)) for x in xs]
    # scans dated within the kept KEEP_SCANS_DAYS and no more than SCAN_AHEAD ahead (2026-11-29, the security pass: a
    # scan dated 2038 was never pruned, and moved "the newest day" the published prices come from). Ones outside are
    # left out, not refused: a companion that hasn't sent for weeks still gets its newer ones through
    t_lo, t_hi = now - KEEP_SCANS_DAYS * 86400, now + SCAN_AHEAD
    if house:
        # (a price of 0: a stack listed at less than a copper each, rounded down by the addon until 0.29.127)
        r["scans"] = [row for row in _kept([x for x in _rows(b, "scans", 4) if x[2] != 0], "scans", lambda x: (
            house, _int(x[0], 0), _int(x[1], 1), _int(x[2], 1, big), _int(x[3], 0, big, none=True)))
            if t_lo <= row[1] <= t_hi]

    def sale(x):
        if x[3] not in ("s", "e", "c"):
            raise ValueError("sales: result")
        unit = _int(x[2], 0, big) if x[2] is not None else -1
        return _int(x[0], 0), _int(x[1], 1), unit, x[3]
    r["sales"] = _kept(_rows(b, "sales", 4), "sales", sale)
    r["quests"] = _kept(_rows(b, "quests", 4), "quests", lambda x: (
        _int(x[0], 1), _int(x[1], 0, big, none=True), _int(x[2], 0, 10 ** 7, none=True), _int(x[3], 0, 100, none=True)))
    r["kills"] = _kept(_rows(b, "kills", 2), "kills", lambda x: (_int(x[0], 1), _int(x[1], 1, 10 ** 6)))
    r["drops"] = _kept(_rows(b, "drops", 3), "drops", lambda x: (_int(x[0], 1), _int(x[1], 1), _int(x[2], 1, 10 ** 7)))

    def rate(x):
        if x[2] not in ("field", "dungeon"):
            raise ValueError("rates: kind")
        return _zone(x[0]), _int(x[1], 0, 100, none=True), x[2], _num(x[3], 0, 10 ** 5), _int(x[4], 0, big), _int(x[5], 0, big)
    for row in _kept(_rows(b, "rates", 6), "rates", rate):
        # (no level known: left out. The table can't hold one, so the whole upload failed, every hour: until 0.29.127 the
        # companion knew levels only from another addon, and 3 of the 4 newest installs shared nothing; 2026-12-23)
        if row[1] is not None:
            r["rates"].append(row)
    r["nodes"] = _kept(_rows(b, "nodes", 3), "nodes", lambda x: (_zone(x[0]), _int(x[1], 1), _int(x[2], 1, 10 ** 7)))
    for x in _rows(b, "errors", 3):
        if x[1] is not None and not isinstance(x[1], str):   # (a version: text, not a nested object turned into text)
            raise ValueError("errors: version")
        r["errors"].append((safe_text(_str(x[0], 500)) or "?", safe_text(x[1] or "")[:20], min(_int(x[2], 1), 10 ** 7)))
    # kill pace (2026-11-28): class, 5-level band, kills, mean and median seconds a kill (wowgold.killpace)
    for x in _rows(b, "pace", 5):
        if x[0] not in CLASSES:
            raise ValueError("pace: class")
        r["pace"].append((x[0], _int(x[1], 0, 60), _int(x[2], 1, 10 ** 7), _num(x[3], 1, 240), _num(x[4], 1, 240)))
    # Goldfang's slow moments (2026-12-06; wowgold.slowspots.share_rows): version, tag, worst ms, times, and at the worst
    # the 5-level band, zone, in a fight (1/0), the guide step's kind, quests in the log, quest items in the bags
    xs = _rows(b, "slow", 10)
    if len(xs) > MAX_SLOW_ROWS:
        raise ValueError("slow: too many rows")
    for x in xs:
        v = x[0] if x[0] is not None else ""
        if not isinstance(v, str) or (v and not SLOW_VERSION_RE.match(v)):
            raise ValueError("slow: version")
        if not isinstance(x[1], str) or not SLOW_TAG_RE.match(x[1]):
            raise ValueError("slow: tag")
        if x[7] is not None and not (isinstance(x[7], str) and SLOW_KIND_RE.match(x[7])):
            raise ValueError("slow: kind")
        r["slow"].append((v, x[1], _num(x[2], 0, SLOW_MAX_MS), _int(x[3], 1, 10 ** 7), _int(x[4], 0, 60, none=True),
                          _zone(x[5]) if x[5] is not None else None, _int(x[6], 0, 1, none=True), x[7],
                          _int(x[8], 0, 1000, none=True), _int(x[9], 0, 10 ** 5, none=True)))
    if r["learned"]:
        for x in _rows(b, "paths", 4):
            r["learn_paths"].append((_int(x[0], 0, 10 ** 6), _int(x[1], 0, 10 ** 7), _int(x[2], 0, 10 ** 7), _int(x[3], 1, 10 ** 7)))
        for x in _rows(b, "doors", 3):
            r["learn_doors"].append((_int(x[0], 0, 10 ** 6), _int(x[1], 0, 10 ** 7), _int(x[2], 1, 10 ** 7)))
        for x in _rows(b, "mobs", 4):
            r["learn_mobs"].append((_int(x[0], 1), _int(x[1], 0, 10 ** 6), _num(x[2], 0, 100), _num(x[3], 0, 100)))
        for x in _rows(b, "places", 6):
            if x[0] not in ("n", "o"):
                raise ValueError("places: kind")
            r["learn_places"].append((x[0], _int(x[1], 1), _int(x[2], 0, 10 ** 6), _num(x[3], 0, 100), _num(x[4], 0, 100),
                                      _int(x[5], 0, 1, none=True)))
        for x in _rows(b, "questtimes", 4):
            m = x[1]
            if m is not None and not (isinstance(m, str) and len(m) <= 64 and all(p.isdigit() for p in m.split(","))):
                raise ValueError("questtimes: minutes")
            r["learn_quests"].append((_int(x[0], 1), m, _int(x[2], 0, 10 ** 4, none=True), _int(x[3], 0, 10 ** 6, none=True)))
    return region, r


def prune(con, now: int | None = None) -> None:
    """Scans after KEEP_SCANS_DAYS, upload and error logs after KEEP_LOG_DAYS: the server keeps no more than it needs."""
    now = int(now or time.time())
    con.execute("DELETE FROM scans WHERE t < ?", (now - KEEP_SCANS_DAYS * 86400,))
    log_from = log_starts(now) * 86400   # (the days that go are added to the install's count: days_shared)
    con.execute("UPDATE installs SET old_days = COALESCE(old_days, 0) + (SELECT COUNT(DISTINCT t / 86400) FROM uploads u "
                "WHERE u.install = installs.install AND u.t < ?) WHERE install IN (SELECT install FROM uploads WHERE t < ?)",
                (log_from, log_from))
    con.execute("DELETE FROM uploads WHERE t < ?", (log_from,))
    # (the day's marks of who fetched the feed or downloaded a file: they went with the next day's first, so a quiet day
    # kept them; 2026-12-22)
    con.execute("DELETE FROM feed_seen WHERE day < ?", (now // 86400,))
    con.execute("DELETE FROM dl_seen WHERE day < ?", (now // 86400,))
    con.execute("DELETE FROM upload_ids WHERE t < ?", (now - KEEP_UPLOAD_IDS_DAYS * 86400,))
    con.execute("DELETE FROM errors WHERE t < ?", (now - KEEP_LOG_DAYS * 86400,))
    con.execute("DELETE FROM slow WHERE t < ?", (now - KEEP_LOG_DAYS * 86400,))
    con.execute("DELETE FROM reports WHERE received < ?", (now - KEEP_REPORT_DAYS * 86400,))
    # (the leaderboards and compare: a row not updated in KEEP_BOARD_DAYS goes, and a pending name no one uses any more)
    con.execute("DELETE FROM board WHERE t < ?", (now - KEEP_BOARD_DAYS * 86400,))
    con.execute("DELETE FROM week WHERE t < ?", (now - KEEP_BOARD_DAYS * 86400,))
    con.execute("DELETE FROM history WHERE day < ?", (now // 86400 - KEEP_HISTORY_DAYS,))
    con.execute("DELETE FROM ranked_days WHERE day < ?", (now // 86400 - RANKED_KEEP_DAYS,))
    for t in ("hoard_finds", "hoard_late"):
        con.execute(f"DELETE FROM {t} WHERE NOT EXISTS (SELECT 1 FROM board b WHERE b.install = {t}.install AND b.cid = {t}.cid)")
    con.execute("DELETE FROM ranked_settled WHERE day < ?", (now // 86400 - RANKED_KEEP_DAYS,))
    con.execute("DELETE FROM ranked_bands WHERE day < ?", (now // 86400 - RANKED_KEEP_DAYS,))
    con.execute("DELETE FROM ranked_matches WHERE day < ?", (now // 86400 - KEEP_HISTORY_DAYS,))
    con.execute("DELETE FROM names WHERE state='pending' AND first_seen < ? AND NOT EXISTS "
                "(SELECT 1 FROM board b WHERE b.name = names.name COLLATE NOCASE)", (now - KEEP_BOARD_DAYS * 86400,))
    # (an address hash is only for the last day's limits: gone after it)
    con.execute("UPDATE installs SET ip_hash = NULL, net_hash = NULL WHERE first < ? AND "
                "(ip_hash IS NOT NULL OR net_hash IS NOT NULL)", (now - 86400,))
    con.execute("UPDATE reports SET ip_hash = NULL WHERE received < ? AND ip_hash IS NOT NULL", (now - 86400,))
    forget_gone(con, now)
    dash.prune(con, now)   # (logins, sessions and wrong-code counts past their time)
    con.commit()


def forget_gone(con, now: int) -> int:
    """(2026-12-20, the security review's L2: what an install shared was kept for good) an install not heard from in
    KEEP_GONE_DAYS: every row it has in any table with an install column (found from the schema, so a new table is
    covered too), the name it first used, then the install itself, and an account left with no installs. Returns how
    many installs went"""
    con.execute("DROP TABLE IF EXISTS temp.gone")
    con.execute("CREATE TEMP TABLE gone AS SELECT install FROM installs WHERE COALESCE(last, first) < ?",
                (now - KEEP_GONE_DAYS * 86400,))
    n = con.execute("SELECT COUNT(*) FROM temp.gone").fetchone()[0]
    if n:
        wipe_gone(con)
    con.execute("DROP TABLE temp.gone")
    return n


def wipe_gone(con) -> dict:
    """everything the server holds of the installs in temp.gone: {table: rows deleted}. A leaderboard name another PC of
    the account still shows goes to that PC, as it was decided"""
    out = {}
    gone = "(SELECT install FROM temp.gone)"
    ids = {i for (i,) in con.execute("SELECT install FROM temp.gone")}
    dash.pass_names(con, ids)
    # (the admin page's log keeps what was done, not to which name or id; a blocked one's id stays, as its block does)
    for (n,) in con.execute(f"SELECT name FROM names WHERE owner IN {gone}").fetchall():
        con.execute("UPDATE admin_log SET detail='(deleted)' WHERE action='name' AND substr(detail, 1, ?) = ? COLLATE NOCASE",
                    (len(n) + 2, n + ": "))
    con.execute(f"UPDATE admin_log SET detail='(deleted)' WHERE action IN ('block', 'unblock') AND substr(detail, 1, 8) IN "
                f"(SELECT substr(install, 1, 8) FROM temp.gone WHERE install NOT IN (SELECT install FROM blocked))")
    admins = dash.admin_installs(con)
    if ids & set(admins):   # (else whoever registered that id next would be the author)
        con.execute("UPDATE meta SET v=? WHERE k=?", (json.dumps([i for i in admins if i not in ids]), dash.ADMINS_KEY))

    def rid(t, where):
        n = con.execute(f"DELETE FROM main.{t} WHERE {where} IN {gone}").rowcount
        if n:
            out[t] = n
    for (t,) in con.execute("SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        if t not in ("installs", *KEEP_GONE_SPARE) and "install" in {r[1] for r in con.execute(f"PRAGMA main.table_info({t})")}:
            rid(t, "install")
    rid("names", "owner")
    # (one linked lately goes with its PC, as in dash.remove_pc; an older one is the account's, its PC no longer named)
    con.execute(f"DELETE FROM account_bnet WHERE install IN {gone} AND linked >= ?", (int(time.time()) - dash.JOINS_DAYS * 86400,))
    con.execute(f"UPDATE account_bnet SET install='' WHERE install IN {gone}")
    # (a block covers the family of the install blocked, and its id stays: what's left of the family is called by it)
    for i, f in con.execute(f"SELECT install, COALESCE(family, install) FROM installs WHERE install IN {gone} AND install IN "
                            "(SELECT install FROM blocked)").fetchall():
        con.execute(f"UPDATE installs SET family=? WHERE COALESCE(family, install)=? AND install NOT IN {gone}", (i, f))
    # (a family is called by its first install's id: the oldest left gives it its own)
    for (f,) in con.execute(f"SELECT DISTINCT family FROM installs WHERE family IN {gone} AND install NOT IN {gone} "
                            "AND family NOT IN (SELECT install FROM blocked)").fetchall():
        con.execute(f"UPDATE installs SET family = (SELECT install FROM installs WHERE family=? AND install NOT IN {gone} "
                    "ORDER BY first, install LIMIT 1) WHERE family=?", (f, f))
    rid("installs", "install")
    n = con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    dash.forget_empty(con)
    n -= con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    if n:
        out["accounts"] = n
    return out


def too_many_new(c, ip_h: str, now: int) -> bool:
    """this address has made its share of new installs (the day's or the hour's)"""
    if not ip_h:
        return False
    day, hour = c.execute("SELECT COUNT(*), SUM(first > ?) FROM installs WHERE ip_hash=? AND first > ?",
                          (now - 3600, ip_h, now - 86400)).fetchone()
    return day >= NEW_INSTALLS_PER_IP or (hour or 0) >= NEW_INSTALLS_PER_IP_HOUR


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


PROXIES = ("127.0.0.1", "::1")


def _forwarded(headers) -> str:
    """every X-Forwarded-For line joined, in order (2026-12-02, the security review: headers.get takes the first line; were
    the web server to add its own line rather than append to the client's, the client's forged one would be read)"""
    return ",".join(headers.get_all("X-Forwarded-For") or [])


def public_base() -> str:
    """this server's address as players reach it (GF_PUBLIC_BASE for a local test server)"""
    import os
    return (os.environ.get("GF_PUBLIC_BASE") or "https://share.goldfang.gg").rstrip("/")


def client_ip(addr: str, forwarded: str | None, behind_proxy: bool) -> str:
    """The player's address. Behind the host's web server (--behind-proxy) every request comes from 127.0.0.1, so the
    address is the last X-Forwarded-For entry: the one that web server added (earlier entries are the client's to forge)."""
    if behind_proxy and addr in PROXIES and forwarded:
        last = forwarded.split(",")[-1].strip()
        if last:
            return last
    return addr


# A price feed far off the last one is held back (2026-12-19, the security review's M3: "Refuse a price feed far off the
# last one, in the companion and on the server"): one broken Blizzard answer or a tampered file would otherwise reprice
# every player at once. Judged across auction houses (one house alone can double overnight): the middle of each house's
# middle price change, over items in both feeds. A real shift isn't stuck: the next feed agreeing with the one held back
# is taken. The same rule as server/app.py's feed_shift (tests/test_feedcheck.py runs both on the same cases)
SHIFT_LIMIT = 3.0          # prices this many times higher, or lower, than the last feed's
SHIFT_MIN_ITEMS = 20       # items a house needs in both feeds to be judged
# Between feeds close together, each house and each item is judged too (2026-12-20, the security review's L1: changing
# only the 20 or 30 items worth flipping left the middle of the middles at 1.0). Measured on the producer's own hourly
# snapshots, 48 hours of US and EU: no house's middle change ever left 1.0, and no item seen in 5 houses moved 5 times
# in 6 hours. A day apart a few items really do, so feeds further apart get only the checks above
ITEM_LIMIT = 5.0           # one item's price this many times the last feed's (its middle change across houses)
ITEM_MIN_HOUSES = 5        # houses an item needs in both feeds to be judged
ITEM_HOURS = 6             # feeds at most this many hours apart get the house and item checks


def _feed_price(row):
    if isinstance(row, (list, tuple)):
        for v in row[:2]:   # (market, then the lowest listed)
            if isinstance(v, (int, float)) and v > 0:
                return float(v)
    return None


def feed_shift(old: dict, new: dict, limit: float = SHIFT_LIMIT) -> str:
    """why `new` is held back against `old` ('' if it isn't): most houses or item prices gone, or prices `limit` times
    off across houses"""
    import statistics
    oh, nh = (old or {}).get("houses"), (new or {}).get("houses")
    if not isinstance(oh, dict) or not isinstance(nh, dict) or not oh:
        return ""
    if len(oh) >= 4 and len(nh) < len(oh) * 0.5:
        return f"only {len(nh)} of the last feed's {len(oh)} auction houses"
    ratios, n_old, n_new, per_item = {}, 0, 0, {}
    for k in set(oh) & set(nh):
        oi = (oh[k] or {}).get("items") if isinstance(oh[k], dict) else None
        ni = (nh[k] or {}).get("items") if isinstance(nh[k], dict) else None
        if not isinstance(oi, dict) or not isinstance(ni, dict):
            continue
        n_old, n_new = n_old + len(oi), n_new + len(ni)
        rs = []
        for i in set(oi) & set(ni):
            a, b = _feed_price(oi[i]), _feed_price(ni[i])
            if a and b:
                rs.append(b / a)
                per_item.setdefault(i, []).append(b / a)
        if len(rs) >= SHIFT_MIN_ITEMS:
            ratios[k] = statistics.median(rs)
    if n_old >= 200 and n_new < n_old * 0.3:
        return f"only {n_new} item prices where the last feed had {n_old}"
    if ratios:
        m = statistics.median(ratios.values())
        if m > limit or m < 1 / limit:
            return f"prices {m:.2f} times the last feed's"
    oa, na = old.get("at"), new.get("at")
    if not (isinstance(oa, (int, float)) and isinstance(na, (int, float)) and abs(na - oa) <= ITEM_HOURS * 3600):
        return ""
    for k, m in sorted(ratios.items()):
        if m > limit or m < 1 / limit:
            name = nh[k].get("name") if isinstance(nh[k].get("name"), str) else ""
            return f"prices at house {k}{' (' + name[:40] + ')' if name else ''} {m:.2f} times the last feed's"
    off = sorted((i for i, rs in per_item.items() if len(rs) >= ITEM_MIN_HOUSES
                  and not 1 / ITEM_LIMIT <= statistics.median(rs) <= ITEM_LIMIT), key=str)
    if off:
        return (f"{len(off)} item{'s' if len(off) > 1 else ''} priced over {ITEM_LIMIT:g} times the last feed's across "
                f"auction houses ({', '.join(map(str, off[:5]))}{', ...' if len(off) > 5 else ''})")
    return ""


def put_prices(pub: Path, region: str, body: bytes, now: int | None = None, force: bool = False) -> tuple[int, dict]:
    """the price feed (wowgold.pricefeed) checked and kept as pub/prices-<region>.json.gz"""
    if region not in REGIONS:
        return 404, {"error": "unknown region"}
    if len(body) > MAX_PRICES:
        return 413, {"error": "too big"}
    try:
        b = _feed_json(body)
    except (OSError, ValueError, EOFError) as e:
        return 400, {"error": f"not a price feed ({e})"}
    now = int(now or time.time())
    if not (isinstance(b, dict) and b.get("v") == 1 and isinstance(b.get("houses"), dict) and isinstance(b.get("at"), int)):
        return 400, {"error": "not a price feed"}
    if b.get("region") not in (None, region):   # (one region's feed sent as another's: every player there mispriced)
        return 400, {"error": f"a {b.get('region')} feed, not {region}"}
    if b["at"] < now - PRICES_MAX_AGE:
        return 400, {"error": "older than 30 days"}
    if not b["houses"]:   # (an empty feed would replace every player's good one; 2026-11-26 review)
        return 400, {"error": "no houses in it"}
    held = pub.parent / "held"   # (beside the served folder, never in it)
    hf, hn = held / f"prices-{region}.json.gz", held / f"prices-{region}.why.json"
    try:
        last = _feed_json((pub / f"prices-{region}.json.gz").read_bytes())
    except (OSError, ValueError, EOFError):
        last = {}
    fresh = isinstance(last, dict) and isinstance(last.get("at"), int) and last["at"] >= now - 3 * 86400
    why = feed_shift(last, b) if fresh else ""
    if why and not force:   # (held back, unless the one held back last agrees with it: a real shift, two in a row)
        try:   # (a newer feed, not the held one sent again: 2026-12-20, the security review's L1)
            h = _feed_json(hf.read_bytes())
            agree = not feed_shift(h, b) and b["at"] > int(h.get("at") or 0)
        except (OSError, ValueError, EOFError, AttributeError, TypeError):
            agree = False
        if not agree:
            held.mkdir(parents=True, exist_ok=True)
            hf.write_bytes(body)
            hn.write_text(json.dumps({"at": now, "feed_at": b["at"], "why": why}), encoding="utf-8")
            return 409, {"error": f"held back: {why}. The next feed that agrees with it is taken (or send with ?force=1)"}
    for f in (hf, hn):
        f.unlink(missing_ok=True)
    pub.mkdir(parents=True, exist_ok=True)
    tmp = pub / f"prices-{region}.json.gz.tmp"
    tmp.write_bytes(body)
    import os
    os.utime(tmp, (b["at"], b["at"]))   # (its age is the feed's own: served until then + PRICES_MAX_AGE, 2026-11-26 review)
    tmp.replace(pub / f"prices-{region}.json.gz")
    return 200, {"ok": True, "houses": len(b["houses"])}


_PRICES_CACHE: dict = {}   # region -> (file key, bytes, ETag): read once per upload, not per request (2026-11-26 review)


def get_prices(pub: Path, region: str, now: float | None = None) -> tuple[bytes, str] | None:
    """(the price feed's bytes, their ETag), or None (none, or past PRICES_MAX_AGE: deleted). Together (2026-12-22, the
    review): the tag asked for afterwards could be a newer feed's, and a companion then kept the old one an hour more"""
    p = pub / f"prices-{region}.json.gz"
    if region not in REGIONS or not p.is_file():
        return None
    st = p.stat()
    mt = st.st_mtime
    if mt < (now or time.time()) - PRICES_MAX_AGE:
        p.unlink(missing_ok=True)
        _PRICES_CACHE.pop(region, None)
        return None
    got = _PRICES_CACHE.get(region)
    if not got or got[0] != (mt, st.st_size, st.st_mtime_ns, st.st_ino):
        body = p.read_bytes()
        got = _PRICES_CACHE[region] = ((mt, st.st_size, st.st_mtime_ns, st.st_ino), body,
                                       '"' + hashlib.sha256(body).hexdigest()[:32] + '"')
    return got[1], got[2]


class _Busy(Exception):
    """no slot free in SLOT_WAIT, or the body didn't come in BODY_SECS: the request gets 503"""


class Bodies:
    """the requests whose bodies are being read or worked on. who: (the address's keyed hash, as the other limits, "" with
    no key: not limited; whether the request has a registered install's token). MAX_OPEN_PER_IP and MAX_READING_PER_IP
    each, and in all MAX_READING bytes with a token, MAX_READING_NEW without. 2026-12-22, the review: a body was read
    while holding one of MAX_CONNECTIONS, so 32 stalled uploads kept everyone out; now it's read first, however slowly.
    And with one allowance for all, 13 of them without any install filled it for everyone"""

    def __init__(self):
        self.lock, self.open, self.bytes = threading.Lock(), {}, {}   # (bytes: by who, and by token or not)

    def enter(self, who: tuple[str, bool]) -> bool:
        with self.lock:
            if who[0] and self.open.get(who, 0) >= MAX_OPEN_PER_IP:
                return False
            self.open[who] = self.open.get(who, 0) + 1
            return True

    def add(self, who: tuple[str, bool], n: int) -> bool:
        with self.lock:
            mine, every = self.bytes.get(who, 0) + n, self.bytes.get(who[1], 0) + n
            if every > (MAX_READING if who[1] else MAX_READING_NEW) or (who[0] and mine > MAX_READING_PER_IP):
                return False
            self.bytes[who], self.bytes[who[1]] = mine, every
            return True

    def leave(self, who: tuple[str, bool], n: int) -> None:
        with self.lock:
            for d, k, less in ((self.bytes, who, n), (self.bytes, who[1], n), (self.open, who, 1)):
                d[k] = d.get(k, 0) - less
                if not d[k]:
                    del d[k]


class Bnet:
    """Blizzard's sign-in for this server's client (the price feed's: BLIZZARD_CLIENT_ID and BLIZZARD_CLIENT_SECRET)"""

    def __init__(self, client_id: str, secret: str, redirect: str = BNET_REDIRECT):
        self.client_id, self.secret, self.redirect = client_id, secret, redirect

    def authorize_url(self, state: str) -> str:
        import urllib.parse
        return BNET_AUTHORIZE + "?" + urllib.parse.urlencode({"response_type": "code", "client_id": self.client_id,
                                                               "scope": "openid", "state": state,
                                                               "redirect_uri": self.redirect})

    def account(self, code: str) -> tuple[int, str]:
        """(the Battle.net account's id, its BattleTag) for a sign-in's code; raises if Blizzard says no"""
        import base64
        import urllib.parse
        import urllib.request
        auth = base64.b64encode(f"{self.client_id}:{self.secret}".encode()).decode()
        req = urllib.request.Request(BNET_TOKEN, method="POST", data=urllib.parse.urlencode(
            {"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect}).encode(),
            headers={"Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=15) as r:   # noqa: S310  (Blizzard's https address)
            tok = json.loads(r.read(100_000)).get("access_token")
        if not isinstance(tok, str) or not tok:
            raise RuntimeError("no access token")
        req = urllib.request.Request(BNET_USERINFO, headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(req, timeout=15) as r:   # noqa: S310
            info = json.loads(r.read(100_000))
        bid = info.get("id", info.get("sub"))
        return int(bid), str(info.get("battletag") or "")


def bnet_from_env(environ=None) -> "Bnet | None":
    import os
    env = environ if environ is not None else os.environ
    cid, sec = env.get("BLIZZARD_CLIENT_ID", "").strip(), env.get("BLIZZARD_CLIENT_SECRET", "").strip()
    return Bnet(cid, sec, env.get("GF_BNET_REDIRECT", "").strip() or BNET_REDIRECT) if cid and sec else None


def _page(title: str, text: str, link: tuple[str, str] | None = None) -> bytes:
    """a small page of the server's own (a Battle.net sign-in's end): nothing loaded from anywhere"""
    import html
    a = f'<p><a href="{html.escape(link[0])}">{html.escape(link[1])}</a></p>' if link else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><meta name="robots" content="noindex"><title>{html.escape(title)} - Goldfang</title><style>'
            f'body{{font:16px/1.5 system-ui,sans-serif;background:#14110d;color:#eee4d0;max-width:34em;margin:12vh auto;'
            f'padding:0 1em}}h1{{color:#e8b64c;font-size:1.4em}}a{{color:#e8b64c}}</style></head><body><h1>'
            f'{html.escape(title)}</h1><p>{html.escape(text)}</p>{a}</body></html>').encode()


PAGE_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", "Cache-Control": "no-store",
                "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"}


def handler(store: Store, pub: Path, behind_proxy: bool = False, admin_key: str = "", webhook: str = "",
            bnet: "Bnet | None" = None):
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    bodies = Bodies()
    discord = DiscordQueue(webhook) if webhook else None
    # (the site only, live; its local preview only on a local run: 2026-12-02, the security review)
    origins = BOARD_ORIGINS[:1] if behind_proxy else BOARD_ORIGINS

    @contextlib.contextmanager
    def slot():
        """one of MAX_CONNECTIONS, waited for SLOT_WAIT at most (2026-11-29, the security pass: it waited for ever)"""
        if not slots.acquire(timeout=SLOT_WAIT):
            raise _Busy()
        try:
            yield
        finally:
            slots.release()

    class H(BaseHTTPRequestHandler):
        timeout = SOCKET_TIMEOUT   # a slow or stalled client is dropped (slowloris)
        def _send(self, status: int, body: bytes, ctype="application/json", headers=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _read(self, n: int, author: bool = False) -> bytes:
            """the body, all n bytes within BODY_SECS (2026-11-29, the security pass: the socket's timeout is per read,
            so a client sending a byte every few seconds held its slot as long as it liked). Counted in bodies until the
            request ends (do_POST), but for the author's price feed, whose key was checked; the bytes of one as small as
            a login aren't, so a full allowance keeps no one from logging in"""
            if n and not author:
                who = (store.ip_hash(self._ip()), store.known(self.headers.get("X-Install", ""), self.headers.get("X-Token", "")))
                if not bodies.enter(who):
                    raise _Busy()
                self._who = who
            deadline, parts, got = time.monotonic() + BODY_SECS, [], 0
            while got < n:
                if time.monotonic() > deadline:
                    raise _Busy()
                try:
                    chunk = self.rfile.read1(min(65536, n - got))
                except OSError:
                    raise _Busy() from None
                if not chunk:   # (the client stopped short: what came is refused as malformed)
                    break
                if n > MAX_LOGIN and not author:
                    if not bodies.add(self._who, len(chunk)):
                        raise _Busy()
                    self._held += len(chunk)
                parts.append(chunk)
                got += len(chunk)
            return b"".join(parts)

        def _ip(self):
            return client_ip(self.client_address[0] if self.client_address else "", _forwarded(self.headers),
                             behind_proxy)

        def do_POST(self):
            # (a database that stays locked past BUSY_MS, or any sqlite failure: 503 and the request ends, rather than
            # an unhandled error with no answer; Store rolled back already; 2026-11-29, the security pass)
            self._who, self._held = None, 0
            try:
                return self._post()
            except (sqlite3.Error, _Busy):
                self.close_connection = True
                return self._send(503, b'{"error":"busy: try later"}')
            finally:
                if self._who is not None:
                    bodies.leave(self._who, self._held)

        def do_GET(self):
            try:
                return self._get()
            except (sqlite3.Error, _Busy):
                return self._send(503, b'{"error":"busy: try later"}')

        def _download(self, count: bool):
            """/v1/dl/<file>: counted (a GET), then on to the file on goldfang.gg"""
            name = self.path.split("?", 1)[0][len("/v1/dl/"):]
            if not DL_NAME.match(name):
                return self._send(404, b'{"error":"not found"}')
            if count:
                store.downloaded(name, ip=self._ip())
            self.send_response(302)
            self.send_header("Location", DL_TO + name)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_HEAD(self):   # (a link check, the site's deploy: not a download)
            if self.path.startswith("/v1/dl/"):
                return self._download(count=False)
            self._send(405, b"")

        def _cors(self):
            """the dashboard's: goldfang.gg's page (and its local preview) calls these with its session"""
            origin = self.headers.get("Origin", "")
            return {"Access-Control-Allow-Origin": origin if origin in origins else origins[0], "Vary": "Origin",
                    "Cache-Control": "no-store"}

        def do_OPTIONS(self):
            if self.path.split("?", 1)[0] in DASH_PATHS:
                self.send_response(204)
                for k, v in self._cors().items():
                    self.send_header(k, v)
                self.send_header("Access-Control-Allow-Methods", "GET, POST")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Max-Age", "600")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send(404, b'{"error":"not found"}')

        def _post(self):
            if self.path == "/v1/token/rotate":   # (the companion's Log out everywhere)
                status, ans = store.rotate(self.headers.get("X-Install", ""), self.headers.get("X-Token", ""))
                return self._send(status, json.dumps(ans).encode())
            if self.path in ("/v1/bnet/begin", "/v1/bnet/claim", "/v1/account", "/v1/move/start", "/v1/move", "/v1/me/move"):
                return self._account_post()
            if self.path == "/v1/login/start":   # (the companion: its install and token)
                status, ans = store.login_start(self.headers.get("X-Install", ""), self.headers.get("X-Token", ""))
                return self._send(status, json.dumps(ans).encode())
            if self.path in ("/v1/login", "/v1/logout"):   # (the site's page)
                try:
                    n = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    n = -1
                if n < 0 or n > MAX_LOGIN:
                    return self._send(413, b'{"error":"too big"}', headers=self._cors())
                body = self._read(n)
                if self.path == "/v1/logout":
                    store.logout(self.headers.get("Authorization", ""))
                    return self._send(200, b'{"ok":true}', headers=self._cors())
                status, ans = store.login(body, ip=self._ip())
                return self._send(status, json.dumps(ans).encode(), headers=self._cors())
            if self.path in ("/v1/admin/names", "/v1/admin/block", "/v1/me/pcs"):   # (the admin page: a name decided, an
                # install blocked; the dashboard: a PC removed from your account)
                try:
                    n = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    n = -1
                if n < 0 or n > MAX_LOGIN:
                    return self._send(413, b'{"error":"too big"}', headers=self._cors())
                body = self._read(n)
                act = {"/v1/admin/names": store.admin_review, "/v1/admin/block": store.admin_block,
                       "/v1/me/pcs": store.remove_pc}[self.path]
                status, ans = act(self.headers.get("Authorization", ""), body)
                return self._send(status, json.dumps(ans).encode(), headers=self._cors())
            if self.path == "/v1/register":
                status, ans = store.register(self.headers.get("X-Install", ""), ip=self._ip())
                return self._send(status, json.dumps(ans).encode())
            if self.path.startswith("/v1/prices/"):
                if not admin_key:
                    return self._send(503, b'{"error":"no price feed on this server"}')
                if not secrets.compare_digest(_h(self.headers.get("X-Admin", "")), _h(admin_key)):
                    return self._send(403, b'{"error":"not the author"}')
                try:
                    n = int(self.headers.get("Content-Length") or "")
                except ValueError:
                    return self._send(411, b'{"error":"Content-Length needed"}')
                if n < 0 or n > MAX_PRICES:
                    return self._send(413, b'{"error":"too big"}')
                where, _, query = self.path[len("/v1/prices/"):].partition("?")
                with slot():
                    status, ans = put_prices(pub, where, self._read(n, author=True), force=query == "force=1")
                return self._send(status, json.dumps(ans).encode())
            if self.path == "/v1/report":
                try:
                    n = int(self.headers.get("Content-Length") or "")
                except ValueError:
                    return self._send(411, b'{"error":"Content-Length needed"}')
                if n < 0 or n > MAX_REPORT:
                    return self._send(413, b'{"error":"too big"}')
                body = self._read(n)   # (before the slot: Bodies)
                with slot():
                    status, ans, new = store.report(self.headers.get("X-Install", ""), self.headers.get("X-Token", ""),
                                                    body, ip=self._ip())
                if new and discord:
                    discord.add(new)
                return self._send(status, json.dumps(ans).encode())
            if self.path == "/v1/board":   # the opt-in leaderboards (2026-11-30)
                try:
                    n = int(self.headers.get("Content-Length") or "")
                except ValueError:
                    return self._send(411, b'{"error":"Content-Length needed"}')
                if n < 0 or n > MAX_BOARD:
                    return self._send(413, b'{"error":"too big"}')
                body = self._read(n)
                with slot():
                    status, ans = store.board_post(self.headers.get("X-Install", ""), self.headers.get("X-Token", ""), body)
                return self._send(status, json.dumps(ans).encode())
            if self.path != "/v1/upload":
                return self._send(404, b'{"error":"not found"}')
            try:
                n = int(self.headers.get("Content-Length") or "")
            except ValueError:
                return self._send(411, b'{"error":"Content-Length needed"}')
            if n < 0 or n > MAX_BODY:
                return self._send(413, b'{"error":"too big"}')
            body = self._read(n)
            with slot():   # at most MAX_CONNECTIONS uploads at once
                status, ans = store.accept(self.headers.get("X-Install", ""), self.headers.get("X-Token", ""), body,
                                           ip=self._ip(), upload_id=self.headers.get("X-Upload-Id", ""))
            self._send(status, json.dumps(ans).encode())

        def _account_post(self):
            """a new PC's ways in (2026-12-19): the companion's (its install and token) and the dashboard's move code"""
            try:
                n = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                n = -1
            dash_call = self.path == "/v1/me/move"
            cors = self._cors() if dash_call else None
            if n < 0 or n > MAX_LOGIN:
                return self._send(413, b'{"error":"too big"}', headers=cors)
            body = self._read(n)
            inst, tok = self.headers.get("X-Install", ""), self.headers.get("X-Token", "")
            if self.path == "/v1/bnet/begin":
                if not bnet:
                    return self._send(503, b'{"error":"Battle.net sign-in isn\'t set up on this server yet"}')
                status, ans = store.bnet_begin(inst, tok, public_base(), body)
            elif self.path == "/v1/bnet/claim":
                status, ans = store.bnet_claim(inst, tok, body)
            elif self.path == "/v1/account":
                status, ans = store.account(inst, tok)
            elif self.path == "/v1/move/start":
                status, ans = store.move_start(inst, tok)
            elif self.path == "/v1/me/move":
                status, ans = store.move_start(auth=self.headers.get("Authorization", ""))
            else:
                status, ans = store.move_join(inst, tok, body, ip=self._ip())
            return self._send(status, json.dumps(ans).encode(), headers=cors)

        def _redirect(self, to: str, cookie: str | None = None):
            self.send_response(302)
            self.send_header("Location", to)
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            for k, v in PAGE_HEADERS.items():
                self.send_header(k, v)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _bnet_get(self):
            """/v1/bnet/go: the browser marked (a cookie for this sign-in only) and sent to Blizzard. /v1/bnet/back:
            Blizzard's answer, for the browser that went"""
            import urllib.parse
            path, _, query = self.path.partition("?")
            q = urllib.parse.parse_qs(query)
            one = lambda k: (q.get(k) or [""])[0][:400]   # noqa: E731
            secure = "; Secure" if behind_proxy else ""
            page = lambda st, t, x, link=None, cookie=None: self._send(   # noqa: E731
                st, _page(t, x, link), "text/html; charset=utf-8",
                headers={**PAGE_HEADERS, **({"Set-Cookie": cookie} if cookie else {})})
            if not bnet:
                return page(503, "Not set up yet", "Signing in with Battle.net isn't set up on Goldfang's server yet.")
            if path == "/v1/bnet/go":
                state = one("s")
                if one("dash"):   # (dash=admin: the admin page's, back to it)
                    with slot():
                        status, ans = store.bnet_dash_start(ip=self._ip(), admin=one("dash") == "admin")
                    if status != 200:
                        return page(429, "Try again later", ans.get("error", "Too many sign-ins just now."))
                    state = ans["state"]
                elif not store.bnet_state_ok(state):
                    return page(400, "That link has run out",
                                "Sign-in links work for 10 minutes. Click Sign in with Battle.net in the companion again.")
                return self._redirect(bnet.authorize_url(state), f"{BNET_COOKIE}={state}; Path=/v1/bnet; Max-Age="
                                      f"{dash.STATE_SECS}; HttpOnly; SameSite=Lax{secure}")
            # /v1/bnet/back
            clear = f"{BNET_COOKIE}=; Path=/v1/bnet; Max-Age=0; HttpOnly; SameSite=Lax{secure}"
            state, code = one("state"), one("code")
            mine = ""
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == BNET_COOKIE:
                    mine = v
            if one("error"):
                return page(200, "Not signed in", "The Battle.net sign-in was cancelled. Nothing was changed.",
                            cookie=clear)
            if not state or not mine or not secrets.compare_digest(state.encode(), mine.encode()):
                return page(400, "Start again from Goldfang", "This sign-in didn't start in this browser. Click Sign in "
                            "with Battle.net in the companion (or Log in with Battle.net on the dashboard) again.",
                            cookie=clear)
            if not store.bnet_state_ok(state):   # (before asking Blizzard: only a sign-in this server started)
                return page(400, "That sign-in has run out", "Sign-ins must finish within 10 minutes. Start it again "
                            "from Goldfang.", cookie=clear)
            try:
                with slot():
                    bid, tag = bnet.account(code)
            except Exception:  # noqa: BLE001  (Blizzard said no, or couldn't be reached)
                return page(502, "Couldn't sign in", "Battle.net didn't confirm the sign-in. Try again in a minute.",
                            cookie=clear)
            with slot():
                kind, ans = store.bnet_back(state, bid)
            who = f" as {tag}" if tag else ""
            if kind == "expired":
                return page(400, "That sign-in has run out", "Sign-ins must finish within 10 minutes. Start it again from "
                            "the companion.", cookie=clear)
            if kind == "claim":   # (to the companion on this PC, which hands the claim in: Store.bnet_claim)
                return self._redirect(f"http://127.0.0.1:{int(ans['port'])}/goldfang-bnet?c={ans['claim']}", clear)
            if kind in ("dash", "admin"):
                return self._redirect((ADMIN_PAGE if kind == "admin" else DASHBOARD_PAGE) + "#c=" + ans["code"], clear)
            if kind == "unknown":
                return page(200, "No Goldfang account yet", f"You signed in{who}, but no Goldfang companion has signed in "
                            "with this Battle.net account yet. In the companion, open Settings and click Sign in with "
                            "Battle.net first.", ("https://goldfang.gg/download.html", "Get the companion"), cookie=clear)
            return page(400, "That sign-in has run out", "Start it again from Goldfang.", cookie=clear)

        def _get(self):
            if self.path.split("?", 1)[0] in ("/v1/bnet/go", "/v1/bnet/back"):   # signing in with Battle.net
                return self._bnet_get()
            if self.path == "/v1/me":   # your dashboard (the site's page, with its session)
                with slot():
                    status, ans = store.me(self.headers.get("Authorization", ""), pub)
                return self._send(status, json.dumps(ans).encode(), headers=self._cors())
            if self.path == "/v1/admin/names":   # the admin page: the leaderboard names to review
                with slot():
                    status, ans = store.admin_names(self.headers.get("Authorization", ""))
                return self._send(status, json.dumps(ans).encode(), headers=self._cors())
            if self.path == "/v1/admin/overview":   # the admin page: the regular check on one page
                with slot():
                    status, ans = store.admin_overview(self.headers.get("Authorization", ""), pub)
                return self._send(status, json.dumps(ans).encode(), headers=self._cors())
            if self.path.split("?", 1)[0] == "/v1/me/paths":   # your dashboard's map: where you've walked on one map
                import urllib.parse
                q = urllib.parse.parse_qs(self.path.partition("?")[2])
                try:
                    m = int((q.get("map") or [""])[0])
                except ValueError:
                    return self._send(400, b'{"error":"map: a number"}', headers=self._cors())
                with slot():
                    status, ans = store.me_paths(self.headers.get("Authorization", ""), m)
                return self._send(status, json.dumps(ans).encode(), headers=self._cors())
            if self.path == "/v1/health":
                # (and how old each price feed is, in seconds: the author's watchdog warns when the VPS's hourly pull
                # stops; 2026-11-26. An age, nothing else)
                ages = {}
                for r in sorted(REGIONS):
                    p = pub / f"prices-{r}.json.gz"
                    if p.is_file():
                        ages[r] = int(time.time() - p.stat().st_mtime)
                return self._send(200, json.dumps({"ok": True, "prices_age": ages}).encode())
            if self.path.split("?", 1)[0] == "/v1/board":
                # the leaderboards, read by goldfang.gg's page (the browser's CORS: that site, and its local preview)
                import urllib.parse
                q = urllib.parse.parse_qs(self.path.partition("?")[2])
                region = (q.get("region") or [""])[0]
                origin = self.headers.get("Origin", "")
                cors = {"Access-Control-Allow-Origin": origin if origin in origins else origins[0],
                        "Vary": "Origin", "Cache-Control": f"public, max-age={BOARD_CACHE_SECS}"}
                if region not in REGIONS:
                    return self._send(400, b'{"error":"region: us, eu, kr or tw"}', headers=cors)
                with slot():
                    return self._send(200, store.boards_json(region), headers=cors)
            if self.path.split("?", 1)[0] == "/v1/region-prices" and os.environ.get(PUBLIC_PRICES_ENV) == "1":
                import urllib.parse
                q = urllib.parse.parse_qs(self.path.partition("?")[2])
                region = (q.get("region") or [""])[0]
                origin = self.headers.get("Origin", "")
                cors = {"Access-Control-Allow-Origin": origin if origin in origins else origins[0], "Vary": "Origin, Accept-Encoding"}
                if region not in REGIONS:
                    return self._send(400, b'{"error":"region: us, eu, kr or tw"}', headers=cors)
                with slot():
                    body = region_prices_json(pub, region)
                    if body is None:
                        return self._send(404, b'{"error":"no recent prices"}', headers=cors)
                    cors["Cache-Control"] = "public, max-age=600"
                    if "gzip" in self.headers.get("Accept-Encoding", ""):
                        body = gzip.compress(body, 6)
                        cors["Content-Encoding"] = "gzip"
                    return self._send(200, body, headers=cors)
            if self.path.split("?", 1)[0] == "/v1/hoard":   # the Hoard's first finds, read by goldfang.gg (2026-12-10)
                import urllib.parse
                q = urllib.parse.parse_qs(self.path.partition("?")[2])
                region = (q.get("region") or [""])[0]
                origin = self.headers.get("Origin", "")
                cors = {"Access-Control-Allow-Origin": origin if origin in origins else origins[0],
                        "Vary": "Origin", "Cache-Control": f"public, max-age={BOARD_CACHE_SECS}"}
                if region not in REGIONS:
                    return self._send(400, b'{"error":"region: us, eu, kr or tw"}', headers=cors)
                with slot():
                    return self._send(200, store.hoard_json(region), headers=cors)
            if self.path.split("?", 1)[0] == "/v1/ranked":   # ranked seasons, read by goldfang.gg (2026-12-09)
                import urllib.parse
                q = urllib.parse.parse_qs(self.path.partition("?")[2])
                region = (q.get("region") or [""])[0]
                origin = self.headers.get("Origin", "")
                cors = {"Access-Control-Allow-Origin": origin if origin in origins else origins[0],
                        "Vary": "Origin", "Cache-Control": f"public, max-age={BOARD_CACHE_SECS}"}
                if region not in REGIONS:
                    return self._send(400, b'{"error":"region: us, eu, kr or tw"}', headers=cors)
                with slot():
                    return self._send(200, store.ranked_json(region), headers=cors)
            if self.path.startswith("/v1/prices/") and self.path.endswith(".json.gz"):
                # (Goldfang installs only: Blizzard's API terms, 2026-11-25)
                if not store.known(self.headers.get("X-Install", ""), self.headers.get("X-Token", "")):
                    return self._send(403, b'{"error":"for Goldfang installs: register first"}')
                with slot():   # (at most MAX_CONNECTIONS at once)
                    region = self.path[len("/v1/prices/"):-len(".json.gz")]
                    got = get_prices(pub, region)
                    if got is None:
                        return self._send(404, b'{"error":"no price feed"}')
                    store.feed_fetched(self.headers.get("X-Install", ""))
                    # (2026-12-19, the owner's traffic projection: 2.7 MB a download; a companion holding this feed
                    # already gets 304 and no body)
                    body, tag = got
                    if self.headers.get("If-None-Match", "") == tag:
                        return self._send(304, b"", headers={"ETag": tag})
                    return self._send(200, body, "application/gzip", headers={"ETag": tag})
            if self.path.startswith("/v1/dl/"):
                return self._download(count=True)
            if self.path.startswith("/v1/data/") and self.path.endswith(".json.gz"):
                region = self.path[len("/v1/data/"):-len(".json.gz")]
                p = pub / f"{region}.json.gz"
                if region.isalpha() and p.is_file():
                    return self._send(200, p.read_bytes(), "application/gzip")
            self._send(404, b'{"error":"not found"}')

        def log_message(self, fmt, *args):   # quiet: no request log with install ids
            pass
    return H


def trust_report(store, folder: Path) -> str:
    """--trust: per region, from the last publish: each install's weight (lowest first), what was held back by the daily
    limit, how many numbers were left out of a median; then the blocked installs"""
    lines = []
    for p in sorted(folder.glob("trust-*.json")):
        try:
            n = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        region = p.stem[len("trust-"):]
        lines.append(f"== {region}, {time.strftime('%Y-%m-%d %H:%M', time.gmtime(n.get('at') or 0))} UTC")
        inst = sorted((n.get("installs") or {}).items(), key=lambda kv: (kv[1].get("weight", 0), kv[0]))
        for i, d in inst:
            low = "  <- low" if d.get("weight", 0) < 0.5 and d.get("days", 0) >= TRUST_FULL_DAYS else ""
            lines.append(f"  {i}  weight {d.get('weight', 0):.2f}  days {d.get('days', 0)}  "
                         f"agreed {d.get('agreed', 0)}/{d.get('checked', 0)}{low}")
        if not inst:
            lines.append("  (no install counted yet)")
        pinned = n.get("pinned") or []
        lines.append(f"  held back by the daily limit: {len(pinned)}" + (": " + ", ".join(pinned[:20]) if pinned else ""))
        lines.append(f"  numbers left out of a median (far from the rest): {n.get('left_out', 0)}")
        stuck = n.get("stuck") or []
        if stuck:   # (quests that want a note: 2026-12-01)
            lines.append("  quests players get stuck on: " + ", ".join(f"{q} ({k} players, {m} min)" for q, k, m in stuck))
    rows = store.blocked()
    lines.append("blocked: " + (", ".join(f"{i[:8]} ({time.strftime('%Y-%m-%d', time.gmtime(t))}{': ' + w if w else ''})"
                                          for i, t, w in rows) if rows else "none"))
    return "\n".join(lines)


def slow_report(rows: list[dict]) -> str:
    """--slow: a heading a version, then a line a tag, worst first"""
    if not rows:
        return "No slow moments sent in the last 30 days."
    lines, at = [], None
    for r in rows:
        if r["version"] != at:
            at = r["version"]
            lines.append(f"{safe_text(at) or 'unknown version'}")
        doing = slow_doing(r["doing"])
        lines.append(f"  {r['worst']:7.1f} ms worst, {r['median']:6.1f} middle, {r['players']:3d} players x{r['times']:<6d} "
                     f"{safe_text(r['tag'])}" + (f"  ({doing})" if doing else ""))
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--db", default=str(ROOT / "data" / "server.sqlite"))
    ap.add_argument("--publish", action="store_true", help="rebuild the published files and exit")
    ap.add_argument("--errors", action="store_true", help="list the errors players sent in the last 14 days and exit")
    ap.add_argument("--reports", action="store_true", help="list the reports players sent in the last 14 days and exit")
    ap.add_argument("--slow", nargs="?", const="", metavar="VERSION",
                    help="list Goldfang's slow moments players sent in the last 30 days, by version and tag, worst first "
                         "(only VERSION's, given one), and exit")
    ap.add_argument("--feed", action="store_true",
                    help="list each day's companions in use (installs that fetched the price feed; of them sharing), and exit")
    ap.add_argument("--downloads", action="store_true",
                    help="list each day's downloads of goldfang.gg's files (the last 30 days), and exit")
    ap.add_argument("--behind-proxy", action="store_true",
                    help="behind the host's web server on this machine: take the player's address from X-Forwarded-For")
    ap.add_argument("--backup", metavar="FILE", help="write a consistent copy of the database to FILE and exit")
    ap.add_argument("--names", action="store_true",
                    help="list the leaderboard names waiting for review (and the rows over the caps) and exit")
    ap.add_argument("--approve", nargs="+", metavar="NAME", help="show these leaderboard names and exit")
    ap.add_argument("--reject", nargs="+", metavar="NAME", help="keep these leaderboard names hidden (\"A player\") and exit")
    ap.add_argument("--admin", metavar="ID", help="let this install's account (first 6+ characters of the id) open the "
                    "admin page on goldfang.gg (admin.html), and exit")
    ap.add_argument("--trust", action="store_true",
                    help="list how much each install counts, what the last publish held back or left out, and exit")
    ap.add_argument("--block", nargs="+", metavar="ID", help="leave these installs (first 6+ characters of the id) and their "
                    "families out of everything shared, and exit")
    ap.add_argument("--unblock", nargs="+", metavar="ID", help="let these installs back in, and exit")
    ap.add_argument("--why", default="", help="with --block: a note of why")
    ap.add_argument("--forget", metavar="ID", help="a player asked: show everything the server holds of this install (first "
                    "6+ characters of the id), and delete it with --yes")
    ap.add_argument("--forget-account", metavar="ID", help="the same for every PC in this install's account")
    ap.add_argument("--yes", action="store_true", help="with --forget or --forget-account: really delete. It can't be undone")
    a = ap.parse_args(argv)
    # the address hash's key (2026-11-29, the security pass): serving, the server won't start without it, because it
    # would run with the per-address limits on new installs and reports switched off (and those limits are part of what
    # keeps a burst of fake installs out of the published numbers). The listings, publish and backup don't need it
    serving = not (a.reports or a.errors or a.publish or a.backup or a.names or a.approve or a.reject or a.trust or a.admin
                   or a.block or a.unblock or a.slow is not None or a.feed or a.downloads or a.forget or a.forget_account)
    secret = ip_secret_from_env() if serving else None
    if serving and not secret:
        import sys
        print(f"{IP_SECRET_ENV} is not set, or shorter than {MIN_IP_SECRET} characters: the server keys the players' "
              f"address hashes with it. Put {IP_SECRET_ENV}=<the output of `openssl rand -hex 32`> in /etc/goldfang/ip.env "
              "(root, mode 600; server/deploy/README.md) and start it again.", file=sys.stderr)
        return 2
    store, pub = Store(Path(a.db), ip_secret=secret), Path(a.db).parent / "published"
    if a.reports:
        for r in store.reports():
            print(f"--- {time.strftime('%Y-%m-%d %H:%M', time.gmtime(r['t']))} {KIND_WORDS.get(r['kind'], r['kind'])} "
                  f"{r['version']} (install {r['install'][:6]}, report {r['id']})")
            print(r["what"])
            if r["expected"]:
                print("Expected:", r["expected"])
            for line in r["ctx"]:
                print("  " + line)
        return 0
    if a.downloads:   # (2026-12-19: goldfang.gg's downloads, a day at a time)
        for d, f, n in store.dl_days():
            print(f"{d}  {n:5d}  {f}")
        return 0
    if a.feed:   # (2026-12-15: companions in use, a day at a time)
        for d, n, sh in store.feed_days():
            print(f"{d}  {n} fetched the price feed, {sh} of them sharing")
        return 0
    if a.approve or a.reject:   # (the leaderboards' names, 2026-11-30)
        for n in store.review_names(a.approve or [], "ok"):
            print(f"approved: {safe_text(n)}")
        for n in store.review_names(a.reject or [], "rejected"):
            print(f"turned down: {safe_text(n)}")
        return 0
    if a.admin:   # (2026-12-11: the admin page's one account)
        got = store.add_admin(a.admin)
        print(f"admin: {got[:8]}" if got else "no single install starts with that")
        return 0 if got else 1
    if a.forget or a.forget_account:   # (2026-12-22: a player's request, PRIVACY.md)
        got = store.forget(a.forget or a.forget_account, account=bool(a.forget_account), really=a.yes)
        if not got:
            print("no single install starts with that")
            return 1
        if got.get("own"):
            print("that's one of your own installs, which open the admin page: not deleted")
            return 1
        print(("Deleted" if a.yes else "Would delete") + f" {len(got['installs'])} install{'s' if len(got['installs']) > 1 else ''}: "
              + ", ".join(i[:8] for i in got["installs"]))
        for t, n in sorted(got["rows"].items()):
            print(f"  {n:7d}  {t}")
        print("The published files leave it out from the next hourly publish. The nightly backups still hold it for up to 8 "
              "days, and reports posted to the Discord channel are deleted there by hand."
              if a.yes else "Nothing was changed. Check the id with the player, then run it again with --yes.")
        return 0
    if a.block or a.unblock:   # (2026-12-01: an install whose numbers look made up)
        for i in store.block(a.block or [], a.why, on=True):
            print(f"blocked: {i[:8]} (and its family)")
        for i in store.block(a.unblock or [], on=False):
            print(f"let back in: {i[:8]}")
        return 0
    if a.trust:
        print(trust_report(store, pub.parent))
        return 0
    if a.names:
        # one pending name a line: the name, when it was first seen, how many characters use it. Then the board rows
        # over the caps (kept, not shown), under "suspicious"
        for name, first, n in store.pending_names():
            print(f"{safe_text(name)}\t{time.strftime('%Y-%m-%d', time.gmtime(first or 0))}\t{n} character{'' if n == 1 else 's'}")
        sus = store.suspicious_rows()
        if sus:
            print("\nsuspicious")
            for r in sus:
                print(f"{safe_text(r['name'])}\t{r['region']}\tlevel {r['level']}\t{r['earned'] / 10000:.1f}g in "
                      f"{r['hours']:.2f}h\tstreak {r['streak']}\t{r['why']}\tinstall {r['install'][:6]}")
        return 0
    if a.slow is not None:
        print(slow_report(store.slow_spots(a.slow)))
        return 0
    if a.errors:
        for e in store.errors():
            print(f"{e['players']:3d} players x{e['times']:<4d} {safe_text(e['version']):8s} {safe_text(e['message'])[:160]}")
        return 0
    if a.publish:
        for p in store.publish(pub):
            print(p)
        return 0
    if a.backup:   # sqlite's online backup: safe while the server is writing
        out = Path(a.backup)
        tmp = out.with_name(out.name + ".tmp") if out.suffix == ".gz" else out
        dst = sqlite3.connect(tmp)
        try:
            store.con.backup(dst)
        finally:
            dst.close()
        if tmp != out:   # (FILE.gz: compressed, about a quarter the size; 2026-12-19, the owner's disk projection)
            import gzip
            import shutil
            with open(tmp, "rb") as f, gzip.open(out.with_name(out.name + ".part"), "wb", compresslevel=6) as g:
                shutil.copyfileobj(f, g, 1 << 20)
            out.with_name(out.name + ".part").replace(out)
            tmp.unlink()
        print(a.backup)
        return 0

    def every_hour():
        while True:
            try:
                store.publish(pub)
            except Exception as e:  # noqa: BLE001
                print("publish failed:", e)
            time.sleep(PUBLISH_EVERY)
    threading.Thread(target=every_hour, daemon=True).start()
    print(f"Goldfang shared-database server on http://127.0.0.1:{a.port} (data in {a.db})")
    import os
    admin = os.environ.get("GOLDFANG_ADMIN_KEY", "")   # (the price feed's uploads: the author's own; none, no feed)
    webhook = os.environ.get("GOLDFANG_DISCORD_WEBHOOK", "")   # (reports to the author's channel; none, kept only)
    bnet = bnet_from_env()   # (Battle.net sign-in: the price feed's client, /etc/goldfang/blizzard.env; none, no sign-in)
    ThreadingHTTPServer(("127.0.0.1", a.port), handler(store, pub, a.behind_proxy, admin, webhook, bnet)).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
