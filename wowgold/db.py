"""SQLite storage. All money values are copper (integers or REAL for averages)."""
from __future__ import annotations

import datetime as dt
import sqlite3
import time
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS runs (
    run_id       INTEGER PRIMARY KEY,
    started_at   INTEGER NOT NULL,
    finished_at  INTEGER,
    status       TEXT,
    notes        TEXT
);

-- how far thin_history has got: the last local day (days since 1970) thinned of each history
CREATE TABLE IF NOT EXISTS thinned (name TEXT PRIMARY KEY, day INTEGER NOT NULL) WITHOUT ROWID;

-- Copies of source files taken by a run (only when the file changed).
CREATE TABLE IF NOT EXISTS source_files (
    run_id     INTEGER NOT NULL REFERENCES runs(run_id),
    name       TEXT NOT NULL,
    src_path   TEXT NOT NULL,
    copy_path  TEXT NOT NULL,
    mtime      INTEGER NOT NULL,
    size       INTEGER NOT NULL,
    sha256     TEXT NOT NULL,
    PRIMARY KEY (run_id, name)
);
CREATE INDEX IF NOT EXISTS source_files_sha ON source_files(name, sha256);

-- ---------------------------------------------------------------- TSM AppHelper market data
CREATE TABLE IF NOT EXISTS apphelper_blocks (
    block_id      INTEGER PRIMARY KEY,
    tag           TEXT NOT NULL,
    realm         TEXT NOT NULL,        -- 'Forever-US' (region) or 'Normal-Horde' (AH)
    download_time INTEGER NOT NULL,
    n_rows        INTEGER NOT NULL,
    run_id        INTEGER NOT NULL,
    UNIQUE (tag, realm, download_time)
);
CREATE TABLE IF NOT EXISTS apphelper_values (
    block_id  INTEGER NOT NULL REFERENCES apphelper_blocks(block_id),
    item      TEXT NOT NULL,            -- TSM item string, e.g. 'i:2589'
    source    TEXT NOT NULL,            -- TSM source name, e.g. 'DBMarket'
    value     REAL NOT NULL,
    PRIMARY KEY (block_id, item, source)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS apphelper_values_item ON apphelper_values(item, source);

-- ---------------------------------------------------------------- TSM accounting (dedup by full row + dup_index)
CREATE TABLE IF NOT EXISTS tsm_sales (
    realm TEXT, item TEXT, stack_size INTEGER, quantity INTEGER, price INTEGER,
    other_player TEXT, player TEXT, time INTEGER, source TEXT, dup_index INTEGER,
    first_run INTEGER,
    PRIMARY KEY (realm, item, stack_size, quantity, price, other_player, player, time, source, dup_index)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tsm_buys (
    realm TEXT, item TEXT, stack_size INTEGER, quantity INTEGER, price INTEGER,
    other_player TEXT, player TEXT, time INTEGER, source TEXT, dup_index INTEGER,
    first_run INTEGER,
    PRIMARY KEY (realm, item, stack_size, quantity, price, other_player, player, time, source, dup_index)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tsm_expired (
    realm TEXT, item TEXT, stack_size INTEGER, quantity INTEGER, player TEXT, time INTEGER, dup_index INTEGER,
    first_run INTEGER,
    PRIMARY KEY (realm, item, stack_size, quantity, player, time, dup_index)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tsm_cancelled (
    realm TEXT, item TEXT, stack_size INTEGER, quantity INTEGER, player TEXT, time INTEGER, dup_index INTEGER,
    first_run INTEGER,
    PRIMARY KEY (realm, item, stack_size, quantity, player, time, dup_index)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tsm_income (
    realm TEXT, type TEXT, amount INTEGER, other_player TEXT, player TEXT, time INTEGER, dup_index INTEGER,
    first_run INTEGER,
    PRIMARY KEY (realm, type, amount, other_player, player, time, dup_index)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tsm_expense (
    realm TEXT, type TEXT, amount INTEGER, other_player TEXT, player TEXT, time INTEGER, dup_index INTEGER,
    first_run INTEGER,
    PRIMARY KEY (realm, type, amount, other_player, player, time, dup_index)
) WITHOUT ROWID;

-- ---------------------------------------------------------------- Gold per character
CREATE TABLE IF NOT EXISTS gold_log (           -- TSM goldLog: one point per change, minute resolution
    character TEXT NOT NULL, realm TEXT NOT NULL, minute INTEGER NOT NULL, copper INTEGER NOT NULL,
    PRIMARY KEY (character, realm, minute)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gold_observations (  -- point-in-time balances from other addons
    character TEXT NOT NULL, source TEXT NOT NULL, observed_at INTEGER NOT NULL, copper INTEGER NOT NULL,
    PRIMARY KEY (character, source, observed_at)
) WITHOUT ROWID;

-- ---------------------------------------------------------------- Inventory & played time
CREATE TABLE IF NOT EXISTS inventory_snapshots (   -- tradable (unbound) items per character, from Syndicator
    character TEXT NOT NULL, observed_at INTEGER NOT NULL, location TEXT NOT NULL,  -- bags|bank|mail|auctions
    item_id INTEGER NOT NULL, quantity INTEGER NOT NULL,
    PRIMARY KEY (character, observed_at, location, item_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS character_xp (          -- from DataStore at each logout: level progress
    character TEXT NOT NULL, observed_at INTEGER NOT NULL, level INTEGER, xp INTEGER, max_xp INTEGER,
    played_seconds INTEGER,
    PRIMARY KEY (character, observed_at)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS character_played (      -- from DataStore at each logout
    character TEXT NOT NULL, observed_at INTEGER NOT NULL, played_seconds INTEGER NOT NULL, level INTEGER,
    PRIMARY KEY (character, observed_at)
) WITHOUT ROWID;

-- ---------------------------------------------------------------- Ledgerwright addon logs
CREATE TABLE IF NOT EXISTS addon_sessions (
    character TEXT NOT NULL, start INTEGER NOT NULL, stop INTEGER, start_money INTEGER, stop_money INTEGER,
    unclean INTEGER, level INTEGER, zone TEXT,
    PRIMARY KEY (character, start)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_gathered (
    character TEXT NOT NULL, t INTEGER NOT NULL, item_id INTEGER NOT NULL, quantity INTEGER NOT NULL, zone TEXT,
    PRIMARY KEY (character, t, item_id, quantity)
) WITHOUT ROWID;
-- Ledgerwright's own list of your auctions (current state from the latest LedgerwrightDB; replaced on each ingest).
-- status: active (listed), sold (gold on its way to / in the mailbox), mail (gone from the list: sold, expired
-- or cancelled, waiting in the mailbox). Entries clear in game when you open your mail.
CREATE TABLE IF NOT EXISTS addon_auctions (
    character TEXT NOT NULL, auction_id INTEGER NOT NULL, item_id INTEGER NOT NULL, quantity INTEGER NOT NULL,
    buyout INTEGER, status TEXT NOT NULL, posted_at INTEGER, expires_at INTEGER, updated_at INTEGER,
    PRIMARY KEY (character, auction_id)
) WITHOUT ROWID;
-- Ledgerwright activity log (0.6.0+): what each way of playing earns. See wowgold/activity.py.
CREATE TABLE IF NOT EXISTS addon_minutes (      -- one row per minute with activity
    character TEXT NOT NULL, t INTEGER NOT NULL, field_secs INTEGER NOT NULL, xp INTEGER NOT NULL, money INTEGER NOT NULL,
    PRIMARY KEY (character, t)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_quests (       -- quest turn-ins
    character TEXT NOT NULL, t INTEGER NOT NULL, quest_id INTEGER NOT NULL, xp INTEGER, money INTEGER,
    PRIMARY KEY (character, t, quest_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_loot (         -- loot windows: kind fish|node|mob|other; item_id 0 = coin
    character TEXT NOT NULL, t INTEGER NOT NULL, kind TEXT NOT NULL, item_id INTEGER NOT NULL, qty INTEGER NOT NULL,
    PRIMARY KEY (character, t, kind, item_id)
) WITHOUT ROWID;
-- Auction results from your mailbox (Ledgerwright 0.8.0+): one row per "Auction successful / expired / cancelled" mail.
-- key identifies the mail (subject, money, arrival hour) so re-reading the mailbox doesn't count it twice.
CREATE TABLE IF NOT EXISTS addon_outcomes (
    character TEXT NOT NULL, key TEXT NOT NULL, t INTEGER NOT NULL, item_id INTEGER, qty INTEGER,
    result TEXT NOT NULL, money INTEGER,           -- result: sold | expired | cancelled
    PRIMARY KEY (character, key)
) WITHOUT ROWID;
-- What you bought (Ledgerwright 0.9.0+): AH buys from the panel (plan, flip, snipe, reset) and vendor flips.
CREATE TABLE IF NOT EXISTS addon_purchases (
    character TEXT NOT NULL, t INTEGER NOT NULL, item_id INTEGER NOT NULL, qty INTEGER NOT NULL, unit INTEGER NOT NULL,
    source TEXT NOT NULL,                          -- plan | flip | snipe | reset | vendor
    expect INTEGER,                                -- the resale unit Goldfang expected (0.18.1+; the advice scorecard)
    PRIMARY KEY (character, t, item_id, source)
) WITHOUT ROWID;
-- What you sold to vendors (Goldfang 0.15.2+, Accounting.lua): money is what the vendor paid for the stack.
-- AH prices Goldfang saw in game (db.live: the cheapest listing of an item when you looked). Not Battle.net API data,
-- so no 30-day limit; also how the pipeline finds which auction house is yours (bnet.detect_house).
CREATE TABLE IF NOT EXISTS addon_live (
    item_id INTEGER NOT NULL, t INTEGER NOT NULL, price INTEGER NOT NULL,
    PRIMARY KEY (item_id, t)
) WITHOUT ROWID;
-- Goldfang's AH price scans (Scan.lua): every item's cheapest unit price and quantity listed at that time. In-game data,
-- not Battle.net API data: kept as long as you like (the long price history, and later the shared database's feed)
CREATE TABLE IF NOT EXISTS addon_scans (
    t INTEGER NOT NULL, item_id INTEGER NOT NULL, min INTEGER NOT NULL, qty INTEGER, mode TEXT,
    PRIMARY KEY (t, item_id)
) WITHOUT ROWID;
-- Goldfang's own Lua errors (GoldfangDB.errors): message, how many times, the addon version. Sent with an upload when
-- sharing is on (wowgold.share), names and paths taken out, so the author sees what breaks for players
-- 2026-11-22, learning from play (the addon's Paths.lua and Learn.lua: GoldfangDB.paths and .learn, the current state,
-- replaced on each read): the squares walked between per UI map (200 a side), the ways out of caves and buildings, where
-- mobs were looted, where NPCs and objects stood, minutes per quest, skips and the longest a step stayed first
CREATE TABLE IF NOT EXISTS learn_paths (map INTEGER NOT NULL, a INTEGER NOT NULL, b INTEGER NOT NULL, n INTEGER NOT NULL,
                                        PRIMARY KEY (map, a, b)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS learn_doors (map INTEGER NOT NULL, cell INTEGER NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (map, cell)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS learn_mobs (npc INTEGER NOT NULL, area INTEGER NOT NULL, x REAL NOT NULL, y REAL NOT NULL);
-- (learn_places: the last few places each, 2026-11-22 review; it was one per NPC or object, keyed on it)
CREATE TABLE IF NOT EXISTS learn_places (kind TEXT NOT NULL, id INTEGER NOT NULL, area INTEGER NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
                                         inside INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS learn_quests (quest INTEGER PRIMARY KEY, minutes TEXT, skips INTEGER, stuck INTEGER);
-- each map's size in yards as the game gives it (GoldfangDB.mapYards, 2026-11-24): the route's walking times
CREATE TABLE IF NOT EXISTS map_yards (map INTEGER PRIMARY KEY, w REAL NOT NULL, h REAL NOT NULL);
-- each class trainer's list as Goldfang read it from the window (GoldfangDB.trainerLists, 2026-11-28), per class and
-- race ("PALADIN:Scourge"), spell "Name|Rank 2": the level it needs, its cost, what it needs first ("a;b"), when seen.
-- No character's "known" marks: every character of that class and race is guided by it (Quests.lua trainerLists)
CREATE TABLE IF NOT EXISTS addon_trainer_lists (
    class_race TEXT NOT NULL, spell_key TEXT NOT NULL, level INTEGER NOT NULL, cost INTEGER NOT NULL,
    reqs TEXT NOT NULL DEFAULT '', seen_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (class_race, spell_key)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_errors (
    message TEXT NOT NULL, version TEXT NOT NULL DEFAULT '', n INTEGER NOT NULL, t INTEGER NOT NULL,
    PRIMARY KEY (message, version)
) WITHOUT ROWID;
-- the reports a player wrote in game (Report.lua, 2026-11-28): a bug, a route oddity or an idea; send = they ticked
-- "send this with the companion" (wowgold.share.send_reports sends it once)
CREATE TABLE IF NOT EXISTS addon_reports (
    id TEXT PRIMARY KEY, t INTEGER NOT NULL, kind TEXT NOT NULL, version TEXT NOT NULL DEFAULT '', what TEXT NOT NULL,
    expected TEXT NOT NULL DEFAULT '', ctx TEXT NOT NULL DEFAULT '[]', send INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
-- each character as the game reported it at login (Goldfang 0.19+): faction, race, class, realm
CREATE TABLE IF NOT EXISTS addon_characters (
    character TEXT PRIMARY KEY, faction TEXT, race INTEGER, class TEXT, realm TEXT, level INTEGER, t INTEGER,
    region TEXT
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_professions (     -- each character's profession ranks, from Goldfang (GoldfangDB.profs)
    character TEXT NOT NULL, profession TEXT NOT NULL, rank INTEGER NOT NULL, max INTEGER NOT NULL, t INTEGER,
    PRIMARY KEY (character, profession)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_vendor_sales (
    character TEXT NOT NULL, t INTEGER NOT NULL, item_id INTEGER NOT NULL, qty INTEGER NOT NULL, money INTEGER NOT NULL,
    PRIMARY KEY (character, t, item_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS addon_deposits (
    character TEXT NOT NULL, t INTEGER NOT NULL, auction_id INTEGER, copper INTEGER NOT NULL,
    PRIMARY KEY (character, t, copper)
) WITHOUT ROWID;
-- TSM's own record of your posts (c@<char>@internalData@auctionSaleHints): used to match deposits to items
CREATE TABLE IF NOT EXISTS tsm_post_hints (
    character TEXT NOT NULL, item TEXT NOT NULL, quantity INTEGER NOT NULL, buyout INTEGER NOT NULL, time INTEGER NOT NULL,
    PRIMARY KEY (character, item, quantity, buyout, time)
) WITHOUT ROWID;

-- ---------------------------------------------------------------- AuctionatorInsights (aggregates, seed history)
CREATE TABLE IF NOT EXISTS auctionator_item_stats (
    realm TEXT NOT NULL, item_key TEXT NOT NULL, observed_at INTEGER NOT NULL,
    item_id INTEGER, name TEXT, quality INTEGER,
    gross INTEGER, net INTEGER, sales INTEGER, units INTEGER,
    posted INTEGER, expired INTEGER, cancelled INTEGER, last_sale REAL,
    PRIMARY KEY (realm, item_key, observed_at)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS auctionator_daily (
    realm TEXT NOT NULL, day TEXT NOT NULL, net INTEGER, units INTEGER, observed_at INTEGER,
    PRIMARY KEY (realm, day)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS auctionator_posts (
    item_id INTEGER NOT NULL, time INTEGER NOT NULL, price INTEGER NOT NULL, quantity INTEGER NOT NULL,
    PRIMARY KEY (item_id, time, price, quantity)
) WITHOUT ROWID;

-- ---------------------------------------------------------------- Battle.net API auction snapshots
-- An auction answer far shorter than the last one, not taken as read until others agree (bnet.snapshot_house)
CREATE TABLE IF NOT EXISTS ah_short_answers (
    house_id INTEGER NOT NULL, kind TEXT NOT NULL, last_modified INTEGER NOT NULL,
    n_auctions INTEGER NOT NULL, streak INTEGER NOT NULL,
    PRIMARY KEY (house_id, kind)
);
CREATE TABLE IF NOT EXISTS ah_snapshots (
    snapshot_id   INTEGER PRIMARY KEY,
    house_id      INTEGER NOT NULL,
    kind          TEXT NOT NULL,          -- 'items' | 'commodities'
    last_modified INTEGER NOT NULL,       -- from HTTP Last-Modified (unix)
    fetched_at    INTEGER NOT NULL,
    n_auctions    INTEGER NOT NULL,
    raw_path      TEXT,
    run_id        INTEGER,
    UNIQUE (house_id, kind, last_modified)
);
-- Per-item stats per snapshot. variant '' = all variants of the item combined.
CREATE TABLE IF NOT EXISTS ah_item_stats (
    snapshot_id INTEGER NOT NULL REFERENCES ah_snapshots(snapshot_id),
    item_id     INTEGER NOT NULL,
    n_auctions  INTEGER NOT NULL,
    quantity    INTEGER NOT NULL,
    min_unit    REAL,
    p10_unit    REAL,
    median_unit REAL,
    market_unit REAL,                     -- mean of the cheapest 15% of units
    gone_auctions INTEGER,                -- listings in previous snapshot that vanished
    gone_quantity INTEGER,
    gone_not_short_quantity INTEGER,      -- vanished while not in SHORT time left: likely sold/cancelled, not expired
    gone_value  REAL,                     -- sum(unit price * qty) of vanished not-short listings
    PRIMARY KEY (snapshot_id, item_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ah_item_stats_item ON ah_item_stats(item_id);
-- Listing-level state of the latest snapshot per house/kind (for the vanished-listing diff).
CREATE TABLE IF NOT EXISTS ah_last_listings (
    house_id INTEGER NOT NULL, kind TEXT NOT NULL, auction_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL, quantity INTEGER NOT NULL, unit_price REAL, time_left TEXT,
    PRIMARY KEY (house_id, kind, auction_id)
) WITHOUT ROWID;
-- Each version's prices (2026-12-19, the owner on two tooltips: "different versions are worth different prices"): the
-- same item with another random suffix ("of the Bear", "of the Eagle") is its own price. Per items snapshot, each
-- item's listings by variant (the API's bonus lists, sorted and joined by ","; the game's item links carry the same ids)
CREATE TABLE IF NOT EXISTS ah_variant_stats (
    snapshot_id INTEGER NOT NULL,           -- ah_snapshots (no foreign key: prune_api_data deletes both)
    item_id     INTEGER NOT NULL,
    variant     TEXT NOT NULL,
    n_auctions  INTEGER NOT NULL,
    quantity    INTEGER NOT NULL,
    min_unit    REAL,
    market_unit REAL,
    PRIMARY KEY (snapshot_id, item_id, variant)
) WITHOUT ROWID;
-- Realm sales (wowgold.realmsales, 2026-11-22): each listing's expiry bounds (unix), narrowed by every time_left
-- bucket it was seen in, and its variant (bonus lists, items only), beside ah_last_listings. Own tables rather than
-- new columns, so the existing tables keep their shape.
CREATE TABLE IF NOT EXISTS ah_last_bounds (
    house_id INTEGER NOT NULL, kind TEXT NOT NULL, auction_id INTEGER NOT NULL,
    exp_lo REAL NOT NULL, exp_hi REAL NOT NULL, variant TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (house_id, kind, auction_id)
) WITHOUT ROWID;
-- Snapshots whose vanished listings were classified, against the snapshot at prev_modified (the hours watched)...
CREATE TABLE IF NOT EXISTS ah_fate_snapshots (
    snapshot_id   INTEGER PRIMARY KEY,           -- ah_snapshots (no foreign key: prune_api_data deletes both)
    prev_modified INTEGER NOT NULL
);
-- ...and per item what went: bought, cancelled (a cheaper one sat there all hour) or ran out. REAL: a listing whose
-- expiry straddles the snapshot is split by how likely each is. Only items with something gone.
CREATE TABLE IF NOT EXISTS ah_item_fates (
    snapshot_id INTEGER NOT NULL,
    item_id     INTEGER NOT NULL,
    sold_quantity REAL, sold_auctions REAL, cancelled_quantity REAL, expired_quantity REAL, expired_auctions REAL,
    PRIMARY KEY (snapshot_id, item_id)
) WITHOUT ROWID;

-- ---------------------------------------------------------------- Item metadata (static API)
CREATE TABLE IF NOT EXISTS items (
    item_id        INTEGER PRIMARY KEY,
    name           TEXT,
    quality        TEXT,
    item_class     TEXT,
    item_subclass  TEXT,
    item_class_id  INTEGER,
    item_subclass_id INTEGER,
    level          INTEGER,
    required_level INTEGER,
    max_count      INTEGER,
    is_equippable  INTEGER,
    is_stackable   INTEGER,
    purchase_price INTEGER,
    sell_price     INTEGER,
    status         INTEGER,             -- HTTP status of the lookup (404 = not in static-forever)
    fetched_at     INTEGER
);
"""


# Columns added after a table first shipped: (table, column, type). Applied once, idempotently.
MIGRATIONS = [
    ("addon_characters", "region", "TEXT"),   # us | eu | kr | tw, from the game (GetCurrentRegion)
    # 2026-11-27: the ruleset each character is on (Normal | PvP | RP | RPPvP | Hardcore, wowgold.rulesets: each is its own
    # world) and the game's mode record for it (C_GameRules.GetCurrentGameModeRecordID, for diagnosis)
    ("addon_characters", "ruleset", "TEXT"), ("addon_characters", "game_mode", "INTEGER"),
    ("addon_purchases", "expect", "INTEGER"),   # Goldfang 0.18.1+: the resale unit it expected (advice scorecard)
    ("addon_sessions", "start_level", "INTEGER"), ("addon_sessions", "start_xp_total", "INTEGER"),
    ("addon_sessions", "stop_level", "INTEGER"), ("addon_sessions", "stop_xp_total", "INTEGER"),
    ("addon_auctions", "posted_qty", "INTEGER"),
    # Ledgerwright 0.5.1+: time out in the world (not resting, not AFK) and the money earned there vs at the market
    ("addon_sessions", "field_seconds", "INTEGER"), ("addon_sessions", "field_money", "INTEGER"),
    ("addon_sessions", "market_money", "INTEGER"),   # quantity when posted (a partly sold listing shrinks)
    ("addon_sessions", "own_money", "INTEGER"),      # moved from (+) or to (-) your own characters: not made or lost
    # Ledgerwright 0.8.0+: the zone of each loot window and minute (best gathering zone per character)
    ("addon_loot", "zone", "TEXT"), ("addon_minutes", "zone", "TEXT"), ("addon_minutes", "dungeon", "INTEGER DEFAULT 0"),
    # Ledgerwright 0.13+: the mob a loot window came from (one kind of mob in it), and item_id -1 rows = corpses looted
    ("addon_loot", "npc", "INTEGER"),
    # ...and crowding: hostile mobs on your nameplates, sampled every 10 s, and how many someone else had tagged
    ("addon_minutes", "mobs_seen", "INTEGER"), ("addon_minutes", "mobs_tapped", "INTEGER"), ("addon_minutes", "mobs_samples", "INTEGER"),
    ("addon_minutes", "players_near", "INTEGER"),   # most other players seen fighting nearby in that minute
    # 2026-12-07 (Goldfang after 0.29.47): the rested XP used that minute (the kills' bonus), the group's size (1 solo) and in
    # an instance the members in it with you; NULL: not recorded (older rows) or hidden by the game
    ("addon_minutes", "rested_xp", "INTEGER"), ("addon_minutes", "party", "INTEGER"), ("addon_minutes", "party_inside", "INTEGER"),
    # 2026-11-22: an NPC or object found indoors (Goldfang's learned place "area:x,y:i"): reached by its way in
    ("learn_places", "inside", "INTEGER NOT NULL DEFAULT 0"),
    # 2026-11-27: the ruleset whose auction house it was (each ruleset has its own: wowgold.rulesets); rows from before
    # are the Normal ruleset's, the only one Goldfang priced then
    ("addon_live", "ruleset", "TEXT NOT NULL DEFAULT 'Normal'"), ("addon_scans", "ruleset", "TEXT NOT NULL DEFAULT 'Normal'"),
]


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        return _set_up(con)
    except BaseException:
        con.close()   # (left open, Windows wouldn't let a damaged file be moved aside for its backup)
        raise


def _set_up(con: sqlite3.Connection) -> sqlite3.Connection:
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    # 2026-11-22 review: learn_places was keyed on the NPC or object (one place each); it keeps the last few now. It's the
    # current state, filled again on every read of the saved data, so the old one is simply made again
    old = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'learn_places'").fetchone()
    if old and "PRIMARY KEY" in (old[0] or ""):
        con.execute("DROP TABLE learn_places")
        con.executescript(SCHEMA)
    for table, col, typ in MIGRATIONS:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    con.commit()
    return con


KEEP_ALL_DAYS = 30


def thin_history(con, now: float | None = None, seconds: float = 10.0) -> dict:
    """Your AH scans (addon_scans) and what your characters held (inventory_snapshots): every row of the last
    KEEP_ALL_DAYS days, and before that one a day (each item's last price of the day; each character's last look of the
    day, whole). They grew by 100 to 300 MB a year of daily play (2026-12-22). What reads older rows gets the same from
    this: the addon's scans list takes the newest, a share upload what's new since the last, and day-to-day changes in
    what you held add up the same. A day at a time, each its own transaction, for `seconds` at most: the next run goes
    on from there. Returns the rows removed {"scans", "inventory"}"""
    now = time.time() if now is None else now
    off = int(dt.datetime.fromtimestamp(now).astimezone().utcoffset().total_seconds())   # (local days, as analytics)
    cut = (int(now) + off) // 86400 - KEEP_ALL_DAYS
    end, out = time.monotonic() + seconds, {"scans": 0, "inventory": 0}
    con.commit()

    def walk(name: str, kind: str, first_sql: str, delete_sql: str, key: tuple):
        row = con.execute("SELECT day FROM thinned WHERE name = ?", (name,)).fetchone()
        done = row[0] if row else -1
        while time.monotonic() < end:
            first = con.execute(first_sql, (*key, (done + 1) * 86400 - off)).fetchone()[0]
            if first is None or (first + off) // 86400 >= cut:
                return
            done = (first + off) // 86400
            span = (*key, done * 86400 - off, (done + 1) * 86400 - off)
            out[kind] += con.execute(delete_sql, span + span).rowcount
            con.execute("INSERT OR REPLACE INTO thinned VALUES (?, ?)", (name, done))
            con.commit()

    walk("scans", "scans", "SELECT MIN(t) FROM addon_scans WHERE t >= ?",
         # (one number a row: SQLite compared a pair against the whole list, 0.2 s a day of scans)
         "DELETE FROM addon_scans WHERE t >= ? AND t < ? AND t * 10000000 + item_id NOT IN "
         "(SELECT MAX(t) * 10000000 + item_id FROM addon_scans WHERE t >= ? AND t < ? GROUP BY item_id, ruleset)", ())
    for (who,) in con.execute("SELECT DISTINCT character FROM inventory_snapshots").fetchall():
        walk("inventory:" + who, "inventory",
             "SELECT MIN(observed_at) FROM inventory_snapshots WHERE character = ? AND observed_at >= ?",
             "DELETE FROM inventory_snapshots WHERE character = ? AND observed_at >= ? AND observed_at < ? AND observed_at < "
             "(SELECT MAX(observed_at) FROM inventory_snapshots WHERE character = ? AND observed_at >= ? AND observed_at < ?)",
             (who,))
    return out


def connect_ro(path: str | Path, timeout: float | None = None, immutable: bool = False) -> sqlite3.Connection:
    """A database opened read-only, no schema or migrations (2026-12-08: one copy of what five places did by hand).
    By URI from Path.as_uri(), so a space, # or % in a folder's name is encoded (an f"file:{path}" URI cut the path at a
    #). immutable: no -shm or -wal made beside the file (a WAL database opened plain read-only left two), for a copy
    nothing else writes. timeout: sqlite3's default (5 s) when None."""
    uri = Path(path).resolve().as_uri() + "?mode=ro" + ("&immutable=1" if immutable else "")
    return sqlite3.connect(uri, uri=True) if timeout is None else sqlite3.connect(uri, uri=True, timeout=timeout)
