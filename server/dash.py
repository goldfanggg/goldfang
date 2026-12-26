"""Your dashboard on goldfang.gg (2026-12-02, the owner: "a login process on the site and add dashboards for users based on
their data? That way it incentivizes users to use the companion"; then "yes go with your recommendations").

Logging in takes no password and no e-mail: the companion, which holds its install's token, asks for a one-time login
(login_start) and opens the site with it, or shows its short code to type on a phone; the site swaps either for a session
(login) that lasts SESSION_DAYS. Only hashes of the codes and sessions are kept. An account is a set of installs.

Two ways bring a new PC's install into an account (2026-12-19, the owner: "I think it's better to just do a login, what if
they get a new pc but want to keep their stats?"): signing in with Battle.net (bnet_*: Blizzard's own login; the server
keeps a keyed hash of the Battle.net account's number, never its BattleTag or e-mail), and a move code (move_*: the old
PC's companion, or the dashboard, shows a code that the new PC's companion types in once).

The dashboard (me) shows what your installs already share, beside what everyone's do (the region's published file: the
trust-weighted medians). The one thing kept for it (2026-12-03, the owner: "Dashboard is very weak ... even just more
visuals to represent the data"): a row a day of each install's totals (app.py's history), so it can show them over time.
"""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import secrets
import statistics
from pathlib import Path

LOGIN_SECS = 600              # a login code lasts this long
SESSION_DAYS = 30             # a session lasts this long
SHORT_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"   # (no 0/O, 1/I/L, U: typed on a phone)
SHORT_LEN = 8
MAX_FAILS_HOUR = 10           # wrong codes from one address in an hour: then 429 for the rest of it
MAX_FAILS_NET_HOUR = 60       # ...and from its network (an IPv4 /24, an IPv6 /48: one host has 65,536 /64s)
MAX_LOGINS_HOUR = 12          # login codes an account may ask for in an hour
MAX_SESSIONS = 20             # sessions an account may hold (the oldest go)
SALES_DAYS = 30               # your auctions on the dashboard: the last this many days
TOP = 12                      # rows in a list
SALES_ALL = 2000              # items in the sales spreadsheet file
HISTORY_DAYS = 180            # your history on the dashboard: the last this many days
MAX_PATHS = 30_000            # stretches walked sent for one map (the most walked first)
PATH_GRID = 200               # the addon's walked squares per map side (Paths.lua GRID)
# your quest times beside everyone's: how many times as long you took, in these steps (quicker on the left)
RATIO_EDGES = (0.5, 0.75, 0.9, 1.1, 1.33, 2.0)

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (account TEXT PRIMARY KEY, created INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS account_installs (install TEXT PRIMARY KEY, account TEXT NOT NULL, linked INTEGER) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS account_installs_account ON account_installs (account);
CREATE TABLE IF NOT EXISTS logins (code_hash TEXT PRIMARY KEY, short_hash TEXT, account TEXT NOT NULL, made INTEGER,
                                   expires INTEGER) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS logins_short ON logins (short_hash);
CREATE TABLE IF NOT EXISTS sessions (sid_hash TEXT PRIMARY KEY, account TEXT NOT NULL, created INTEGER, expires INTEGER)
                                     WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS sessions_account ON sessions (account);
CREATE TABLE IF NOT EXISTS login_fails (ip_hash TEXT, t INTEGER);
CREATE INDEX IF NOT EXISTS login_fails_ip ON login_fails (ip_hash, t);
CREATE TABLE IF NOT EXISTS login_log (account TEXT, t INTEGER);
CREATE INDEX IF NOT EXISTS login_log_account ON login_log (account, t);
-- a Battle.net account's keyed hash -> the Goldfang account it signs in to (2026-12-19)
CREATE TABLE IF NOT EXISTS account_bnet (bnet_hash TEXT PRIMARY KEY, account TEXT NOT NULL, linked INTEGER) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS account_bnet_account ON account_bnet (account);
-- a Battle.net sign-in under way: the install it's for ('' for the dashboard's), the browser's address hash, 10 minutes
CREATE TABLE IF NOT EXISTS bnet_states (state_hash TEXT PRIMARY KEY, install TEXT NOT NULL, ip_hash TEXT, made INTEGER,
                                        expires INTEGER) WITHOUT ROWID;
-- a companion's sign-in under way (2026-12-19, the security review: a sign-in link sent to someone else joined the
-- sender's PC to their account): the port its companion listens on, on 127.0.0.1. Back from Blizzard, the browser goes
-- there with a one-time claim, and only that same install's companion can use it (bnet_claim)
CREATE TABLE IF NOT EXISTS bnet_pending (state_hash TEXT PRIMARY KEY, install TEXT NOT NULL, port INTEGER NOT NULL,
                                         claim_hash TEXT, bnet_hash TEXT, expires INTEGER) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS bnet_pending_claim ON bnet_pending (claim_hash);
-- move codes: an account's, typed once into a new PC's companion within MOVE_SECS
CREATE TABLE IF NOT EXISTS moves (code_hash TEXT PRIMARY KEY, account TEXT NOT NULL, made INTEGER, expires INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS move_log (account TEXT, t INTEGER);
-- what the admin page changed (2026-12-19, the admin dashboard): when, by which account, what. Kept a year
CREATE TABLE IF NOT EXISTS admin_log (t INTEGER, account TEXT, action TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS admin_log_t ON admin_log (t);
-- a PC that joined an account (2026-12-20, the security review: a join was silent, so a PC brought in with a stolen
-- session stayed unnoticed): the dashboard and every companion of the account say so for JOINS_DAYS
CREATE TABLE IF NOT EXISTS account_joins (account TEXT NOT NULL, install TEXT NOT NULL, t INTEGER, how TEXT);
CREATE INDEX IF NOT EXISTS account_joins_account ON account_joins (account, t);
"""


def migrate(c) -> None:
    """columns added since the tables were made (2026-12-20, the security review): a login and a session made by the
    admin page's own Battle.net sign-in are marked admin"""
    for t in ("logins", "sessions"):
        if "admin" not in {r[1] for r in c.execute(f"PRAGMA table_info({t})")}:
            c.execute(f"ALTER TABLE {t} ADD COLUMN admin INTEGER DEFAULT 0")
    # (the PC that signed in with it last, to take a removed PC's own link away with it; 2026-12-22, the review)
    if "install" not in {r[1] for r in c.execute("PRAGMA table_info(account_bnet)")}:
        c.execute("ALTER TABLE account_bnet ADD COLUMN install TEXT")

STATE_SECS = 600              # a Battle.net sign-in must come back within this long
MAX_STATES_HOUR = 12          # Battle.net sign-ins an install, or a browser's address, may start in an hour
MOVE_SECS = 1800              # a move code lasts this long
MAX_MOVES_HOUR = 6            # move codes an account may ask for in an hour
# (2026-12-20, the security review: owner rights rode on every 30-day dashboard session, a phone's included, and a
# session alone made move codes, so whoever held one could join their own PC to the account for good)
ADMIN_SECS = 4 * 3600         # an admin session (the admin page's own Battle.net sign-in) lasts this long
MOVE_FRESH_SECS = 600         # the dashboard makes a move code only in a session this new (the companion's always)
JOINS_DAYS = 30               # a PC that joined is shown this long


def _h(s: str, key: bytes | None = None) -> str:
    """a code's or session's hash: keyed with the server's key when there is one (2026-12-02, the security review: a short
    code has 39 bits, so a plain hash in a copy of the database gave the live ones back in seconds)"""
    if key:
        return hmac.new(key, b"dash:" + s.encode(), hashlib.sha256).hexdigest()
    return hashlib.sha256(s.encode()).hexdigest()


def _short() -> str:
    return "".join(secrets.choice(SHORT_ALPHABET) for _ in range(SHORT_LEN))


def _norm_short(s: str) -> str:
    """a typed short code as it was made: capitals, no spaces or dashes"""
    return "".join(ch for ch in str(s or "").upper() if ch.isalnum())


def account_of(c, install: str, now: int) -> str:
    """the install's account, made the first time"""
    row = c.execute("SELECT account FROM account_installs WHERE install=?", (install,)).fetchone()
    if row:
        return row[0]
    account = secrets.token_hex(12)
    c.execute("INSERT INTO accounts VALUES (?,?)", (account, now))
    c.execute("INSERT INTO account_installs VALUES (?,?,?)", (install, account, now))
    return account


def same_account(c, a: str, b: str) -> bool:
    """two installs in one account"""
    return bool(c.execute("SELECT 1 FROM account_installs x JOIN account_installs y ON x.account = y.account "
                          "WHERE x.install=? AND y.install=?", (a, b)).fetchone())


def pass_names(c, gone: set, before: int = 1 << 40) -> None:
    """the leaderboard names these installs used first, each to the PC of the same account that showed it last, if any (both
    in the account since `before`). Decided as it was: a name still waiting still waits"""
    for name, owner in c.execute("SELECT name, owner FROM names WHERE owner IS NOT NULL").fetchall():
        if owner not in gone:
            continue
        for (i,) in c.execute("SELECT b.install FROM board b JOIN account_installs a ON a.install = b.install "
                              "JOIN account_installs o ON o.account = a.account WHERE o.install=? AND b.name=? COLLATE NOCASE "
                              "AND MAX(a.linked, o.linked) <= ? ORDER BY b.t DESC", (owner, name, before)).fetchall():
            if i not in gone:
                c.execute("UPDATE names SET owner=? WHERE name=?", (i, name))
                break


def one_an_account(c, rows: list) -> list:
    """board rows (install first, the row's name and time last) with a name an account shows from two PCs once, the
    newest: the old PC's row stays a week after a move (2026-12-22, the review)"""
    acct = dict(c.execute("SELECT install, account FROM account_installs"))
    newest = {}
    for r in rows:
        k = (acct.get(r[0]) or r[0], (r[-2] or "").casefold())
        if r[-2] and k[0] != r[0]:
            newest[k] = max(newest.get(k, (0, "")), (r[-1] or 0, r[0]))
    return [r for r in rows if newest.get((acct.get(r[0]) or r[0], (r[-2] or "").casefold()), (0, r[0]))[1] == r[0]]


def login_start(c, install: str, now: int, key: bytes | None = None) -> tuple[int, dict]:
    """(status, answer): a one-time login for an install the caller has checked (its token): {code, short, expires}"""
    account = account_of(c, install, now)
    # (every one asked for counts, used or not: 2026-12-02, the security review: a used one's row goes, so the count of
    # rows let an install make sessions without end)
    n = c.execute("SELECT COUNT(*) FROM login_log WHERE account=? AND t > ?", (account, now - 3600)).fetchone()[0]
    if n >= MAX_LOGINS_HOUR:
        return 429, {"error": "too many logins just now: try again in a while"}
    c.execute("INSERT INTO login_log VALUES (?,?)", (account, now))
    code, short = secrets.token_urlsafe(32), _short()
    c.execute("INSERT INTO logins (code_hash, short_hash, account, made, expires) VALUES (?,?,?,?,?)",
              (_h(code, key), _h(short, key), account, now, now + LOGIN_SECS))
    return 200, {"ok": True, "code": code, "short": short[:4] + "-" + short[4:], "expires": LOGIN_SECS}


def _too_many(c, ip_h: str, net_h: str, now: int) -> bool:
    if ip_h and c.execute("SELECT COUNT(*) FROM login_fails WHERE ip_hash=? AND t > ?",
                          (ip_h, now - 3600)).fetchone()[0] >= MAX_FAILS_HOUR:
        return True
    return bool(net_h) and c.execute("SELECT COUNT(*) FROM login_fails WHERE ip_hash=? AND t > ?",
                                     ("net:" + net_h, now - 3600)).fetchone()[0] >= MAX_FAILS_NET_HOUR


def login(c, body: bytes, ip_h: str, now: int, net_h: str = "", key: bytes | None = None) -> tuple[int, dict]:
    """(status, answer): a login code (the link's) or short code (typed) swapped for a session: {session, expires}.
    A right code always works; wrong ones are counted per address and per network, and past the limit only wrong ones
    are refused outright (2026-12-02, the security review: the limit came first, so someone else on your address, a
    shared one at a university or a phone network, could lock you out for an hour)"""
    try:
        b = json.loads(body or b"{}")
    except ValueError:
        return 400, {"error": "bad body"}
    if not isinstance(b, dict):
        return 400, {"error": "bad body"}
    code, short = b.get("code"), b.get("short")
    row = None
    blocked = _too_many(c, ip_h, net_h, now)
    if isinstance(code, str) and 20 <= len(code) <= 100:
        row = c.execute("SELECT code_hash, account, expires, admin FROM logins WHERE code_hash=?", (_h(code, key),)).fetchone()
    elif isinstance(short, str) and len(short) <= 20 and not blocked:   # (past the limit, no more guessing short codes)
        s = _norm_short(short)
        if len(s) == SHORT_LEN:
            row = c.execute("SELECT code_hash, account, expires, admin FROM logins WHERE short_hash=?", (_h(s, key),)).fetchone()
    if not row or row[2] < now:
        if blocked:
            return 429, {"error": "too many wrong codes: try again in an hour"}
        if ip_h:
            c.execute("INSERT INTO login_fails VALUES (?,?)", (ip_h, now))
        if net_h:
            c.execute("INSERT INTO login_fails VALUES (?,?)", ("net:" + net_h, now))
        return 403, {"error": "that code isn't right, or it's over 10 minutes old: open the dashboard from the companion again"}
    c.execute("DELETE FROM logins WHERE code_hash=?", (row[0],))   # (once)
    session = secrets.token_urlsafe(32)
    sid = _h(session, key)
    admin = 1 if row[3] else 0
    life = ADMIN_SECS if admin else SESSION_DAYS * 86400
    c.execute("INSERT INTO sessions (sid_hash, account, created, expires, admin) VALUES (?,?,?,?,?)",
              (sid, row[1], now, now + life, admin))
    # (the oldest sessions go past MAX_SESSIONS; never the one just made: 2026-12-02, the security review, a tie on the
    # second took it)
    # (nor an admin one: a copied key's logins pushed the author's out; it ends by itself in ADMIN_SECS. 2026-12-22)
    c.execute("DELETE FROM sessions WHERE account=? AND admin=0 AND sid_hash != ? AND sid_hash NOT IN (SELECT sid_hash FROM "
              "sessions WHERE account=? AND admin=0 AND sid_hash != ? ORDER BY created DESC LIMIT ?)", (row[1], sid, row[1], sid, MAX_SESSIONS - 1))
    return 200, {"ok": True, "session": session, "expires": life, **({"admin": True} if admin else {})}


def _bearer(auth: str) -> str | None:
    if not auth or auth[:7].lower() != "bearer ":
        return None
    sid = auth[7:].strip()
    return sid if 20 <= len(sid) <= 100 else None


def session_account(c, auth: str, now: int, key: bytes | None = None) -> str | None:
    """the account of an "Authorization: Bearer <session>" header, or None"""
    sid = _bearer(auth)
    if not sid:
        return None
    row = c.execute("SELECT account, expires FROM sessions WHERE sid_hash=?", (_h(sid, key),)).fetchone()
    return row[0] if row and row[1] >= now else None


def session_row(c, auth: str, now: int, key: bytes | None = None) -> tuple[str, int, bool] | None:
    """(account, created, admin) of a live "Authorization: Bearer <session>" header's session, or None"""
    sid = _bearer(auth)
    if not sid:
        return None
    row = c.execute("SELECT account, created, expires, admin FROM sessions WHERE sid_hash=?", (_h(sid, key),)).fetchone()
    return (row[0], int(row[1] or 0), bool(row[3])) if row and row[2] >= now else None


ADMINS_KEY = "admins"   # meta: the installs whose accounts may open the admin page (JSON list; --admin adds one)


def admin_installs(c) -> list[str]:
    row = c.execute("SELECT v FROM meta WHERE k=?", (ADMINS_KEY,)).fetchone()
    try:
        got = json.loads(row[0]) if row else []
    except ValueError:
        return []
    return [str(i) for i in got if isinstance(i, str)]


def is_admin(c, account: str | None) -> bool:
    """an account the author marked (2026-12-11, the owner: "can we add an admin dashboard to the site where I can skim
    through and click accept?"): one of its installs is in meta's admins. Only the author's own command adds one"""
    if not account:
        return False
    admins = set(admin_installs(c))
    return bool(admins) and any(i in admins for (i,) in
                                c.execute("SELECT install FROM account_installs WHERE account=?", (account,)))


def admin_session(c, auth: str, now: int, key: bytes | None = None) -> tuple[int, str | None]:
    """(status, account) for the admin page: 200 and the account for an admin session (made by the admin page's own
    Battle.net sign-in, ADMIN_SECS) of an account the author marked; 401 no live session; 403 a dashboard session (it
    must sign in on the admin page) or not the author"""
    row = session_row(c, auth, now, key)
    if not row:
        return 401, None
    account, _, admin = row
    if not admin or not is_admin(c, account):
        return 403, account
    return 200, account


def admin_note(c, account: str, action: str, detail: str, now: int) -> None:
    """one change made from the admin page, for its log"""
    c.execute("INSERT INTO admin_log VALUES (?,?,?,?)", (now, account, action[:40], str(detail)[:300]))


ADMIN_MARK = "#admin"   # a Battle.net sign-in started on the admin page (bnet_states.install): back to admin.html


# ---------------------------------------------------------------------- a new PC: Battle.net and move codes (2026-12-19)
def bnet_hash(bnet_id, key: bytes | None) -> str:
    """the Battle.net account's number, keyed (the number itself is never kept)"""
    return _h("bnet:" + str(int(bnet_id)), key)


def bnet_start(c, install: str, ip_h: str, now: int, key: bytes | None = None) -> tuple[int, dict]:
    """a Battle.net sign-in starting: {state} for the install the caller has checked, or for the dashboard (install
    ''), limited to MAX_STATES_HOUR an install or an address"""
    if install and install != ADMIN_MARK:
        n = c.execute("SELECT COUNT(*) FROM bnet_states WHERE install=? AND made > ?", (install, now - 3600)).fetchone()[0]
    else:   # (the dashboard's and the admin page's: by address)
        n = c.execute("SELECT COUNT(*) FROM bnet_states WHERE install IN ('', ?) AND ip_hash=? AND made > ?",
                      (ADMIN_MARK, ip_h, now - 3600)).fetchone()[0] if ip_h else 0
    if n >= MAX_STATES_HOUR:
        return 429, {"error": "too many sign-ins just now: try again in a while"}
    state = secrets.token_urlsafe(24)
    c.execute("INSERT INTO bnet_states VALUES (?,?,?,?,?)", (_h(state, key), install, ip_h, now, now + STATE_SECS))
    return 200, {"ok": True, "state": state}


def bnet_state(c, state: str, now: int, key: bytes | None = None) -> str | None:
    """the install a sign-in under way is for ('' the dashboard's), used up; None if unknown or too old"""
    if not isinstance(state, str) or not 20 <= len(state) <= 100:
        return None
    h = _h(state, key)
    row = c.execute("SELECT install, expires FROM bnet_states WHERE state_hash=? AND expires >= 0", (h,)).fetchone()
    if not row:
        return None
    c.execute("UPDATE bnet_states SET expires=-1 WHERE state_hash=?", (h,))   # (once; the row stays for the hour's count)
    return row[0] if row[1] >= now else None


def _join(c, install: str, account: str, now: int, how: str = "") -> bool:
    """the install moved into `account` (True if it moved), noted for the account's PCs to see (account_joins). Its old
    account, left with no install and no Battle.net, goes with its sessions"""
    old = account_of(c, install, now)
    if old == account:
        return False
    c.execute("UPDATE account_installs SET account=?, linked=? WHERE install=?", (account, now, install))
    c.execute("INSERT INTO account_joins VALUES (?,?,?,?)", (account, install, now, how[:10]))
    if not c.execute("SELECT 1 FROM account_installs WHERE account=?", (old,)).fetchone():
        # (its Battle.net doesn't come along: whoever moved a PC with a copied key kept the player's link after it left, and
        # the player's next sign-in put the PC back in that account. Signing in again links it here; 2026-12-22, the review)
        for t in ("account_bnet", "sessions", "logins", "moves"):
            c.execute(f"DELETE FROM {t} WHERE account=?", (old,))
        c.execute("DELETE FROM accounts WHERE account=?", (old,))
    return True


CLAIM_SECS = 120   # the browser, back from Blizzard, has this long to hand its claim to the companion


def bnet_pending_start(c, state: str, install: str, port: int, now: int, key: bytes | None = None) -> None:
    c.execute("INSERT OR REPLACE INTO bnet_pending VALUES (?,?,?,?,?,?)",
              (_h(state, key), install, int(port), None, None, now + STATE_SECS))


def bnet_pending_back(c, state: str, install: str, bnet_id, now: int, key: bytes | None = None) -> dict | None:
    """a companion's sign-in back from Blizzard (its state already used up by bnet_state): {port, claim} for the
    browser to take to the companion on 127.0.0.1, or None when none was started for this install"""
    sh = _h(state, key)
    row = c.execute("SELECT install, port FROM bnet_pending WHERE state_hash=?", (sh,)).fetchone()
    if not row or row[0] != install:
        return None
    claim = secrets.token_urlsafe(24)
    c.execute("UPDATE bnet_pending SET claim_hash=?, bnet_hash=?, expires=? WHERE state_hash=?",
              (_h(claim, key), bnet_hash(bnet_id, key), now + CLAIM_SECS, sh))
    return {"port": int(row[1]), "claim": claim}


def bnet_claim(c, install: str, claim: str, now: int, key: bytes | None = None) -> tuple[int, dict]:
    """the companion hands in the claim its browser brought back: the sign-in counts only for the install that started
    it (one sent to someone else reaches their PC, whose companion is another install: refused). Once"""
    if not isinstance(claim, str) or not 20 <= len(claim) <= 100:
        return 400, {"error": "no sign-in to finish"}
    row = c.execute("SELECT state_hash, install, bnet_hash, expires FROM bnet_pending WHERE claim_hash=?",
                    (_h(claim, key),)).fetchone()
    if not row:
        return 404, {"error": "that sign-in has run out"}
    c.execute("DELETE FROM bnet_pending WHERE state_hash=?", (row[0],))
    if row[1] != install:
        return 403, {"error": "this sign-in was started on another PC"}
    if not row[2] or row[3] < now:
        return 404, {"error": "that sign-in has run out"}
    return 200, {"ok": True, **_bnet_link(c, install, row[2], now)}


def bnet_signed_in(c, install: str, bnet_id, now: int, key: bytes | None = None) -> dict:
    """a companion's Battle.net sign-in came back: a Battle.net account already signed in to Goldfang brings this
    install into that account (a new PC: its stats with it); a new one is linked to the install's own account"""
    return _bnet_link(c, install, bnet_hash(bnet_id, key), now)


def _bnet_link(c, install: str, h: str, now: int) -> dict:
    mine = account_of(c, install, now)
    row = c.execute("SELECT account FROM account_bnet WHERE bnet_hash=?", (h,)).fetchone()
    if row:
        c.execute("UPDATE account_bnet SET install=? WHERE bnet_hash=?", (install, h))
    if row and row[0] != mine:
        _join(c, install, row[0], now, "bnet")
        return {"joined": True}
    if not row:
        c.execute("INSERT INTO account_bnet (bnet_hash, account, linked, install) VALUES (?,?,?,?)", (h, mine, now, install))
    return {"joined": False}


ADMIN_BNET_KEY = "admin_bnet"   # meta: the author's Battle.net account (its keyed hash), the only one the admin page takes


def _authors_bnet(c, account: str, h: str, now: int) -> bool:
    """the admin page's sign-in is by the author's own Battle.net account: the one --admin found linked (pin_admin), else
    the first that signs in there for an account the author marked. 2026-12-22, the review: a copied companion key could
    link another Battle.net account to the author's PC, or move that PC into another account, and open the page with it"""
    got = c.execute("SELECT v FROM meta WHERE k=?", (ADMIN_BNET_KEY,)).fetchone()
    if got:
        if got[0] != h and is_admin(c, account):
            admin_note(c, account, "sign-in", "refused: another Battle.net account", now)
        return got[0] == h
    if is_admin(c, account):
        if h not in own_links(c, account):
            admin_note(c, account, "sign-in", "refused: a Battle.net account linked on another PC than the author's", now)
            return False
        pin_admin(c, h, account, now)
    return True


def own_links(c, account: str) -> list[str]:
    """the account's Battle.net links made on a PC the author marked (or before links noted their PC), oldest first: a PC
    that joined with a copied key links its own"""
    marked = admin_installs(c)
    return [h for h, i in c.execute("SELECT bnet_hash, install FROM account_bnet WHERE account=? ORDER BY linked", (account,))
            if i is None or i in marked]


def pin_admin(c, h: str | None, account: str, now: int) -> None:
    """the admin page is this Battle.net account's from now on (None: the next to sign in there for a marked install),
    and every admin session and login made before ends"""
    c.execute("DELETE FROM meta WHERE k=?", (ADMIN_BNET_KEY,))
    if h:
        c.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (ADMIN_BNET_KEY, h))
        admin_note(c, account, "sign-in", "the admin page now takes this account's Battle.net login only", now)
    c.execute("DELETE FROM sessions WHERE admin=1")
    c.execute("DELETE FROM logins WHERE admin=1")


def bnet_dashboard(c, bnet_id, now: int, key: bytes | None = None, admin: bool = False) -> str | None:
    """the dashboard's Battle.net sign-in came back: a one-time login code for its account (the page swaps it for a
    session, as the companion's), or None when no companion has signed in with this Battle.net account yet. admin: the
    admin page's sign-in, whose session is an admin one (ADMIN_SECS)"""
    h = bnet_hash(bnet_id, key)
    row = c.execute("SELECT account FROM account_bnet WHERE bnet_hash=?", (h,)).fetchone()
    if not row:
        return None
    if admin:
        admin = _authors_bnet(c, row[0], h, now)
    code = secrets.token_urlsafe(32)
    c.execute("INSERT INTO logins (code_hash, short_hash, account, made, expires, admin) VALUES (?,?,?,?,?,?)",
              (_h(code, key), None, row[0], now, now + LOGIN_SECS, 1 if admin else 0))
    return code


def move_start(c, account: str, now: int, key: bytes | None = None) -> tuple[int, dict]:
    """a move code for the account: {code: "ABCD-EFGH", expires}, typed once into a new PC's companion"""
    n = c.execute("SELECT COUNT(*) FROM move_log WHERE account=? AND t > ?", (account, now - 3600)).fetchone()[0]
    if n >= MAX_MOVES_HOUR:
        return 429, {"error": "too many move codes just now: try again in a while"}
    c.execute("INSERT INTO move_log VALUES (?,?)", (account, now))
    code = _short()
    c.execute("INSERT INTO moves VALUES (?,?,?,?)", (_h("move:" + code, key), account, now, now + MOVE_SECS))
    return 200, {"ok": True, "code": code[:4] + "-" + code[4:], "expires": MOVE_SECS}


def move_join(c, install: str, body: bytes, ip_h: str, now: int, net_h: str = "", key: bytes | None = None) -> tuple[int, dict]:
    """a move code typed into a companion: its install joins the code's account. Wrong codes count as wrong login codes
    (per address and network), and past the limit none is tried"""
    try:
        b = json.loads(body or b"{}")
    except ValueError:
        return 400, {"error": "bad body"}
    code = _norm_short(b.get("code") if isinstance(b, dict) and isinstance(b.get("code"), str) and len(b["code"]) <= 20 else "")
    if _too_many(c, ip_h, net_h, now):
        return 429, {"error": "too many wrong codes: try again in an hour"}
    row = None
    if len(code) == SHORT_LEN:
        row = c.execute("SELECT code_hash, account, expires FROM moves WHERE code_hash=?",
                        (_h("move:" + code, key),)).fetchone()
    if not row or row[2] < now:
        if ip_h:
            c.execute("INSERT INTO login_fails VALUES (?,?)", (ip_h, now))
        if net_h:
            c.execute("INSERT INTO login_fails VALUES (?,?)", ("net:" + net_h, now))
        return 403, {"error": "that code isn't right, or it's over 30 minutes old: make a new one on your other PC"}
    c.execute("DELETE FROM moves WHERE code_hash=?", (row[0],))   # (once)
    moved = _join(c, install, row[1], now, "move")
    return 200, {"ok": True, "joined": moved}


def joins(c, account: str, now: int, but: str = "") -> list[dict]:
    """the PCs that joined the account in the last JOINS_DAYS, newest first (not `but`, the asking PC itself): {id, t,
    how ("move", "bnet"), here (still in the account)}"""
    out = []
    for i, t, how in c.execute("SELECT install, t, how FROM account_joins WHERE account=? AND t >= ? AND how<>'out' "
                               "ORDER BY t DESC LIMIT 10", (account, now - JOINS_DAYS * 86400)):
        if i == but:
            continue
        here = bool(c.execute("SELECT 1 FROM account_installs WHERE install=? AND account=?", (i, account)).fetchone())
        out.append({"id": i[:8], "t": t, "how": how or "", "here": here})
    return out


def links(c, account: str, now: int) -> list[dict]:
    """the Battle.net accounts linked to the account in the last JOINS_DAYS and still linked, newest first: [{t}]
    (2026-12-22, the review: a link was silent, and whoever held a copied key could make one)"""
    return [{"t": t} for (t,) in c.execute("SELECT linked FROM account_bnet WHERE account=? AND linked >= ? "
                                           "ORDER BY linked DESC LIMIT 10", (account, now - JOINS_DAYS * 86400))]


def account_info(c, install: str, now: int) -> dict:
    """what the companion shows of its account: signed in with Battle.net or not, how many PCs are in it, and the PCs
    that joined it and the Battle.net accounts linked to it lately (2026-12-20: each companion of the account says so).
    moved: {t, how} when this PC itself joined the account lately, or was taken out of one (how "out") (2026-12-22, the review: with a copied key it could be
    moved into someone else's, and only their companion was told)"""
    account = account_of(c, install, now)
    own = c.execute("SELECT t, how FROM account_joins WHERE account=? AND install=? AND t >= ? ORDER BY t DESC LIMIT 1",
                    (account, install, now - JOINS_DAYS * 86400)).fetchone()
    return {**({"moved": {"t": own[0], "how": own[1] or ""}} if own else {}),
            "ok": True, "bnet": bool(c.execute("SELECT 1 FROM account_bnet WHERE account=?", (account,)).fetchone()),
            "pcs": c.execute("SELECT COUNT(*) FROM account_installs WHERE account=?", (account,)).fetchone()[0],
            "id": install[:8],   # (this PC's, as the dashboard's list of PCs shows it)
            "joins": [j for j in joins(c, account, now, but=install) if j["here"]], "links": links(c, account, now)}


def remove_pc(c, account: str, pc: str, now: int, keep_sid_hash: str = "") -> tuple[int, dict]:
    """a PC taken out of the account (2026-12-19: a PC sold or lost could still read your dashboard): its install moves to
    an account of its own (it keeps working and sharing), and every other dashboard session of the account ends, with
    its unused logins and move codes. Never the account's last PC"""
    pc = str(pc or "").strip().lower()
    if not 6 <= len(pc) <= 64 or not pc.isalnum():
        return 400, {"error": "the PC's id: its first 6 or more letters and numbers"}
    installs = [i for (i,) in c.execute("SELECT install FROM account_installs WHERE account=?", (account,))]
    hits = [i for i in installs if i.startswith(pc)]
    if len(hits) != 1:
        return 404, {"error": "no PC in your account has that id"}
    if len(installs) < 2:
        return 400, {"error": "that's the only PC in your account"}
    # (a leaderboard name it used first that another of your PCs shows stays with you, once both have been in the account
    # for JOINS_DAYS, so every PC was told: 2026-12-22, the review, a PC that joined could post your name, remove yours
    # and have the name for good)
    pass_names(c, {hits[0]}, before=now - JOINS_DAYS * 86400)
    own = secrets.token_hex(12)
    c.execute("INSERT INTO accounts VALUES (?,?)", (own, now))
    c.execute("UPDATE account_installs SET account=?, linked=? WHERE install=?", (own, now, hits[0]))
    # (that PC is told: moved in and out again with a copied key, nothing was left to see; 2026-12-22, the review)
    c.execute("INSERT INTO account_joins VALUES (?,?,?,?)", (own, hits[0], now, "out"))
    c.execute("DELETE FROM sessions WHERE account=? AND sid_hash<>?", (account, keep_sid_hash))
    c.execute("DELETE FROM logins WHERE account=?", (account,))
    c.execute("DELETE FROM moves WHERE account=?", (account,))
    # (and a Battle.net account that PC linked lately: whoever joined with a copied key logged in with theirs and came
    # back. One linked over JOINS_DAYS ago stays, as every PC was told of it: yours, on the old PC you now remove)
    c.execute("DELETE FROM account_bnet WHERE account=? AND install=? AND linked >= ?", (account, hits[0], now - JOINS_DAYS * 86400))
    return 200, {"ok": True, "removed": hits[0][:8], "pcs": len(installs) - 1}


def sid_hash(auth: str, key: bytes | None = None) -> str:
    """the stored hash of an "Authorization: Bearer <session>" header's session ('' if none)"""
    sid = _bearer(auth)
    return _h(sid, key) if sid else ""


def logout(c, auth: str, key: bytes | None = None) -> None:
    sid = _bearer(auth)
    if sid:
        c.execute("DELETE FROM sessions WHERE sid_hash=?", (_h(sid, key),))


def end_sessions(c, install: str) -> None:
    """an install left out (--block), or its token changed (Log out everywhere): its account's sessions end, and the
    logins not yet used with them"""
    c.execute("DELETE FROM sessions WHERE account IN (SELECT account FROM account_installs WHERE install=?)", (install,))
    c.execute("DELETE FROM logins WHERE account IN (SELECT account FROM account_installs WHERE install=?)", (install,))


def new_key(c, install: str) -> bool:
    """the install's token changed (Get a new key): everything the old one could have left behind in its account ends
    too, its sessions, unused logins and move codes, sign-ins under way and Battle.net links (2026-12-22, the review: a
    copied key could link a Battle.net account or make a move code, and both outlived the new key). The PC with the new
    key opens the dashboard and signs in again. True if a Battle.net link went"""
    end_sessions(c, install)
    acct = "(SELECT account FROM account_installs WHERE install=?)"
    c.execute(f"DELETE FROM moves WHERE account IN {acct}", (install,))
    c.execute(f"DELETE FROM bnet_pending WHERE install IN (SELECT install FROM account_installs WHERE account IN {acct})",
              (install,))
    return c.execute(f"DELETE FROM account_bnet WHERE account IN {acct}", (install,)).rowcount > 0


def forget_empty(c) -> None:
    """an account with no installs left (they all went, app.forget_gone): the account and everything kept for it"""
    empty = "SELECT account FROM accounts WHERE account NOT IN (SELECT account FROM account_installs)"
    for t in ("account_bnet", "account_joins", "sessions", "logins", "moves", "move_log", "login_log"):
        c.execute(f"DELETE FROM {t} WHERE account IN ({empty})")
    c.execute(f"DELETE FROM accounts WHERE account IN ({empty})")


def prune(c, now: int) -> None:
    c.execute("DELETE FROM bnet_states WHERE expires < ?", (now - 3600,))   # (kept an hour: they count toward the limit)
    c.execute("DELETE FROM bnet_pending WHERE expires < ?", (now,))
    c.execute("DELETE FROM moves WHERE expires < ?", (now,))
    c.execute("DELETE FROM move_log WHERE t < ?", (now - 3600,))
    c.execute("DELETE FROM admin_log WHERE t < ?", (now - 366 * 86400,))
    c.execute("DELETE FROM account_joins WHERE t < ?", (now - 90 * 86400,))
    c.execute("DELETE FROM logins WHERE expires < ?", (now,))
    c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
    c.execute("DELETE FROM login_fails WHERE t < ?", (now - 3600,))
    c.execute("DELETE FROM login_log WHERE t < ?", (now - 3600,))


_pub_cache: dict = {}   # region -> (mtime, the published file parsed): read once each time the hourly publish changes it


def _published(pub: Path, region: str) -> dict:
    p = pub / f"{region}.json.gz"
    if not (region and region.isalpha() and p.is_file()):
        return {}
    try:
        mt = p.stat().st_mtime
        hit = _pub_cache.get(region)
        if hit and hit[0] == mt:
            return hit[1]
        d = json.loads(gzip.decompress(p.read_bytes()))
        _pub_cache[region] = (mt, d)
        return d
    except (OSError, ValueError):
        return {}


def _band_label(level) -> str:
    lv = int(level or 0)
    return "1-29" if lv < 30 else "30-49" if lv < 50 else "50-60"


def me(c, account: str, pub: Path, now: int) -> dict:
    """your dashboard: what your installs share, each beside everyone's (the published medians)"""
    installs = [i for (i,) in c.execute("SELECT install FROM account_installs WHERE account=?", (account,))]
    q = ",".join("?" * len(installs))
    if not installs:
        return {"ok": True, "installs": 0, "bnet": False}
    first = c.execute(f"SELECT MIN(first), MAX(last) FROM installs WHERE install IN ({q})", installs).fetchone()
    row = c.execute(f"SELECT region FROM uploads WHERE install IN ({q}) AND region IS NOT NULL ORDER BY t DESC LIMIT 1",
                    installs).fetchone()
    region = row[0] if row else None
    everyone = _published(pub, region) if region else {}
    # (signed in with Battle.net or not: the page offers it, or a move code for a new PC; 2026-12-19)
    bnet = bool(c.execute("SELECT 1 FROM account_bnet WHERE account=?", (account,)).fetchone())
    out = {"ok": True, "installs": len(installs), "bnet": bnet, "region": region, "since": first[0], "last": first[1], "at": now,
           "contributors": everyone.get("contributors"),
           # (your PCs, each by the first 8 characters of its id as the companion shows it, to remove one: 2026-12-19)
           "pcs": [{"id": i[:8], "first": f, "last": la} for i, f, la in c.execute(
               f"SELECT install, first, last FROM installs WHERE install IN ({q}) ORDER BY first", installs)],
           # (the PCs that joined lately: 2026-12-20, a join was silent)
           "joins": joins(c, account, now), "links": links(c, account, now)}

    # the week: each character's gold an hour out in the world, beside everyone's in its band ("How you compare")
    week = []
    for band, earned, hours in c.execute(f"SELECT band, earned, hours FROM week WHERE install IN ({q}) ORDER BY band DESC",
                                         installs):
        if hours and hours > 0:
            week.append({"band": band, "earned": earned, "hours": round(hours, 1), "gph": int(earned / hours),
                         "label": _band_label(band)})
    out["week"] = week
    out["compare"] = everyone.get("compare") or {}

    # gold and XP an hour by zone and what you were doing, beside everyone's in the same zone, band and activity
    theirs = {(r["zone"], r["band"], r["kind"]): r for r in everyone.get("rates") or []}
    rates = {}
    for zone, band, kind, hours, gold, xp in c.execute(
            f"SELECT zone, band, kind, hours, gold, xp FROM rates WHERE install IN ({q})", installs):
        r = rates.setdefault((zone, band, kind), [0.0, 0, 0])
        r[0] += hours or 0
        r[1] += gold or 0
        r[2] += xp or 0
    out["rates"] = sorted(({"zone": z, "band": b, "kind": k, "hours": round(h, 1), "gph": int(g / h), "xph": int(x / h),
                            "everyone": ({"gph": theirs[(z, b, k)]["gph"], "xph": theirs[(z, b, k)]["xph"],
                                          "installs": theirs[(z, b, k)]["installs"]} if (z, b, k) in theirs else None)}
                           for (z, b, k), (h, g, x) in rates.items() if h >= 0.25), key=lambda r: -r["hours"])[:TOP * 2]

    # kill pace: seconds a kill by class and band, beside everyone's
    theirs = {(r["cls"], r["band"]): r for r in everyone.get("pace") or []}
    out["pace"] = [{"cls": cls, "band": band, "kills": kills, "mean": round(mean, 1), "median": round(median, 1),
                    "everyone": ({"median": theirs[(cls, band)].get("median"), "installs": theirs[(cls, band)].get("installs")}
                                 if (cls, band) in theirs else None)}
                   for cls, band, kills, mean, median in c.execute(
                       f"SELECT cls, band, kills, mean, median FROM pace WHERE install IN ({q}) ORDER BY band", installs)]

    # quests you've timed: your middle time beside everyone's; the ones you were quickest and slowest at
    times = everyone.get("questtimes") or {}
    mine = {}
    for quest, mins in c.execute(f"SELECT quest, minutes FROM learn_quests WHERE install IN ({q}) AND minutes IS NOT NULL",
                                 installs):
        vals = [int(v) for v in str(mins).split(",") if v.isdigit() and int(v) > 0]
        if vals:
            mine[quest] = statistics.median(vals)
    rows = [{"quest": qq, "mins": round(m, 1), "everyone": times[str(qq)][0] if str(qq) in times else None}
            for qq, m in mine.items()]
    vs = [r for r in rows if r["everyone"]]
    vs.sort(key=lambda r: r["mins"] / max(r["everyone"], 0.5))
    ratio = lambda r: r["mins"] / max(r["everyone"], 0.5)
    out["quests"] = {"timed": len(rows), "compared": len(vs),
                     "quickest": [r for r in vs if ratio(r) < 1][:TOP // 2],            # (quicker than most players)
                     "slowest": [r for r in vs[::-1] if ratio(r) > 1][:TOP // 2],       # (slower than most)
                     "median_ratio": round(statistics.median([r["mins"] / max(r["everyone"], 0.5) for r in vs]), 2) if vs else None}
    steps = [0] * (len(RATIO_EDGES) + 1)   # (how many quests took you each step of everyone's time, quicker first)
    for r in vs:
        steps[sum(1 for e in RATIO_EDGES if ratio(r) >= e)] += 1
    out["quests"]["ratio_steps"] = {"edges": list(RATIO_EDGES), "n": steps}

    # your auctions over the last SALES_DAYS: sold, expired, cancelled and the gold they made, by item
    # (a sale's day is the epoch second its day began, as the companion sends it: share.bundle. 2026-12-03: this was
    # compared with a day number, so every sale ever counted, not the last SALES_DAYS)
    day0 = (now // 86400 - SALES_DAYS) * 86400
    items = {}
    for item, unit, result, n in c.execute(
            f"SELECT item, unit, result, n FROM sales WHERE install IN ({q}) AND day >= ?", (*installs, day0)):
        r = items.setdefault(item, {"item": item, "sold": 0, "expired": 0, "cancelled": 0, "gold": 0})
        key = {"s": "sold", "e": "expired", "c": "cancelled"}[result]
        r[key] += n
        if result == "s" and unit and unit > 0:
            r["gold"] += unit * n
    lst = sorted(items.values(), key=lambda r: -r["gold"])
    total = {k: sum(r[k] for r in lst) for k in ("sold", "expired", "cancelled", "gold")}
    out["sales"] = {"days": SALES_DAYS, "total": total, "items": lst[:TOP],
                    # (every item, for the page's spreadsheet file: the list above is the first TOP. 2026-12-21)
                    "all": [[r["item"], r["sold"], r["expired"], r["cancelled"], r["gold"]] for r in lst[:SALES_ALL]]}

    extra(c, installs, q, out, now)

    # what you share (the companion's settings: each part fills a part of this page)
    out["shared"] = {k: bool(c.execute(f"SELECT 1 FROM {t} WHERE install IN ({q}) LIMIT 1", installs).fetchone())
                     for k, t in (("gold", "rates"), ("week", "week"), ("pace", "pace"), ("quests", "learn_quests"),
                                  ("auctions", "sales"), ("prices", "scans"))}
    return out


def extra(c, installs: list, q: str, out: dict, now: int) -> None:
    """the dashboard's charts (2026-12-03): totals, where the time went, quests by level, kills and loot, gathering,
    auctions a day, your history, your characters on the leaderboard, your reports and where you've walked"""
    # totals out in the world, and by what you were doing (out in the open, in dungeons)
    kinds = []
    for kind, h, g, x in c.execute(f"SELECT kind, SUM(hours), SUM(gold), SUM(xp) FROM rates WHERE install IN ({q}) "
                                   "GROUP BY kind ORDER BY 2 DESC", installs):
        if h:
            kinds.append({"kind": kind, "hours": round(h, 1), "gold": int(g or 0), "xp": int(x or 0)})
    out["kinds"] = kinds
    qn, qx, qg = c.execute(f"SELECT COUNT(DISTINCT quest), COALESCE(SUM(xp), 0), COALESCE(SUM(money), 0) FROM quests "
                           f"WHERE install IN ({q})", installs).fetchone()
    kn = c.execute(f"SELECT COALESCE(SUM(corpses), 0) FROM kills WHERE install IN ({q})", installs).fetchone()[0]
    out["totals"] = {"hours": round(sum(k["hours"] for k in kinds), 1), "gold": sum(k["gold"] for k in kinds),
                     "xp": sum(k["xp"] for k in kinds), "quests": qn, "quest_xp": int(qx), "quest_gold": int(qg), "kills": int(kn)}

    # quests done by level band (5 levels), and your quest times beside everyone's in steps
    by = {}
    for band, n, x, g in c.execute(f"SELECT band, COUNT(*), SUM(xp), SUM(money) FROM quests WHERE install IN ({q}) "
                                   "AND band IS NOT NULL GROUP BY band", installs):
        b = by.setdefault(int(band) // 5 * 5, [0, 0, 0])
        b[0] += n
        b[1] += int(x or 0)
        b[2] += int(g or 0)
    qd = out.setdefault("quests", {})
    qd["by_band"] = [{"band": b, "n": v[0], "xp": v[1], "gold": v[2]} for b, v in sorted(by.items())]

    # kills, loot and gathering: the most first
    out["kills"] = [{"npc": npc, "n": int(n)} for npc, n in c.execute(
        f"SELECT npc, SUM(corpses) FROM kills WHERE install IN ({q}) GROUP BY npc ORDER BY 2 DESC LIMIT ?", (*installs, TOP))]
    out["drops"] = [{"item": item, "n": int(n)} for item, n in c.execute(
        f"SELECT item, SUM(qty) FROM drops WHERE install IN ({q}) GROUP BY item ORDER BY 2 DESC LIMIT ?", (*installs, TOP))]
    out["nodes"] = [{"zone": zone, "item": item, "n": int(n)} for zone, item, n in c.execute(
        f"SELECT zone, item, SUM(qty) FROM nodes WHERE install IN ({q}) GROUP BY zone, item ORDER BY 3 DESC LIMIT ?",
        (*installs, TOP))]

    # your auctions a day, over the same days as the list
    day0 = (now // 86400 - SALES_DAYS) * 86400   # (the epoch second a day began: as above)
    days = {}
    for day, unit, result, n in c.execute(f"SELECT day, unit, result, n FROM sales WHERE install IN ({q}) AND day >= ?",
                                          (*installs, day0)):
        d = days.setdefault(day // 86400, {"day": day // 86400, "gold": 0, "sold": 0, "expired": 0, "cancelled": 0})
        d[{"s": "sold", "e": "expired", "c": "cancelled"}[result]] += n
        if result == "s" and unit and unit > 0:
            d["gold"] += unit * n
    out.setdefault("sales", {})["by_day"] = [days[k] for k in sorted(days)]

    # your history: each day's totals, an install that didn't send that day counted at its last ones
    rows = {}
    for inst, day, *v in c.execute(f"SELECT install, day, quests, xp, kills, hours, gold, week_earned, week_hours, band "
                                   f"FROM history WHERE install IN ({q}) ORDER BY day", installs):
        rows.setdefault(inst, []).append((day, v))
    all_days = sorted({d for xs in rows.values() for d, _ in xs if d > now // 86400 - HISTORY_DAYS})
    hist, at = [], {i: -1 for i in rows}
    for day in all_days:
        t = [0, 0, 0, 0.0, 0, 0, 0.0, None]
        for inst, xs in rows.items():
            while at[inst] + 1 < len(xs) and xs[at[inst] + 1][0] <= day:
                at[inst] += 1
            if at[inst] >= 0:
                v = xs[at[inst]][1]
                for i in range(7):
                    t[i] += v[i] or 0
                if v[7] is not None:
                    t[7] = max(t[7] or 0, v[7])
        hist.append({"day": day, "quests": t[0], "xp": t[1], "kills": t[2], "hours": round(t[3], 1), "gold": t[4],
                     "week_earned": t[5], "week_hours": round(t[6], 1), "band": t[7]})
    out["history"] = hist

    # your characters on the leaderboard (only those you put on it, as it shows them)
    out["board"] = [{"name": name, "level": level, "earned": earned, "hours": round(hours or 0, 1), "streak": streak,
                     "state": state or "pending"}
                    for name, level, earned, hours, streak, state in c.execute(
                        f"SELECT b.name, b.level, b.earned, b.hours, b.streak, n.state FROM board b LEFT JOIN names n "
                        f"ON n.name = b.name WHERE b.install IN ({q}) ORDER BY b.earned DESC", installs)]

    # your reports (what you wrote, when; the newest first)
    out["reports"] = [{"t": t, "kind": kind, "version": version, "what": what} for t, kind, version, what in c.execute(
        f"SELECT t, kind, version, what FROM reports WHERE install IN ({q}) ORDER BY t DESC LIMIT 10", installs)]

    # where you've walked: the maps, the most walked first (their stretches: paths())
    out["walked"] = [{"map": m, "stretches": int(n), "times": int(t)} for m, n, t in c.execute(
        f"SELECT map, COUNT(*), SUM(n) FROM learn_paths WHERE install IN ({q}) GROUP BY map ORDER BY 3 DESC", installs)]


def paths(c, account: str, map_id: int) -> dict:
    """your dashboard's map: [[square, square, times]] the account's installs walked on one map (PATH_GRID squares a
    side, a square x * PATH_GRID + y), the most walked first"""
    installs = [i for (i,) in c.execute("SELECT install FROM account_installs WHERE account=?", (account,))]
    if not installs:
        return {"ok": True, "map": map_id, "grid": PATH_GRID, "edges": []}
    q = ",".join("?" * len(installs))
    edges = [[a, b, int(n)] for a, b, n in c.execute(
        f"SELECT a, b, SUM(n) FROM learn_paths WHERE install IN ({q}) AND map=? GROUP BY a, b ORDER BY 3 DESC LIMIT ?",
        (*installs, map_id, MAX_PATHS))]
    return {"ok": True, "map": map_id, "grid": PATH_GRID, "edges": edges}
