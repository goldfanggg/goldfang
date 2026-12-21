"""Run the data pipeline once. Safe to schedule (e.g. hourly).

    python -m wowgold.pipeline              # everything
    python -m wowgold.pipeline --no-api     # local files only
    python -m wowgold.pipeline --steps api,items

Source files are read once, hashed, and copied to work/raw/<timestamp>/ only when they changed;
everything is parsed from the copy. Nothing outside this project is ever written.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import time
import tomllib
from pathlib import Path

from . import bnet, ingest
from .db import connect
from .paths import discover, project_root

DEFAULTS = {
    "install_dir": None,
    "account": None,
    "db_path": "data/wowgold.sqlite",
    "raw_dir": "work/raw",
    "api_raw_dir": "work/api/raw",
    "keep_raw_days": 7,                      # (2026-12-19, the owner: "yes do ... disk cap": was 30, 1.2 GB here)
    "keep_api_raw_days": 14,
    "backup_dir": "data/backups",
    "keep_backups": 3,                       # daily gzipped copies of the database (7 till 2026-12-19: 1.7 GB here)
    # house_id "auto": found from your AH visits (bnet.detect_house) and kept in data/house.json; a number overrides
    # tsm "auto": the TSM desktop app's prices when its AppHelper file is fresh (TSM_FRESH_DAYS), else Goldfang's own
    # estimates from your auction house's snapshots (analytics.own_market); true / false force it
    "tsm": "auto",
    # the shared database (release plan section 4): off until you turn it on; the server is the local test one for now
    "share": {"enabled": False, "server": "https://share.goldfang.gg"},
    # the price feed (wowgold.pricefeed): without your own Battle.net API keys, prices from the author's pull
    # produce: the author's side, the feed made from your own API pull every run and sent to the share server
    # (wowgold.pricefeed; GOLDFANG_ADMIN_KEY), for these houses ([] = every house of the region)
    "prices": {"feed": True, "produce": False, "houses": [], "upload": True},
    # region "auto": from the game (each character's GetCurrentRegion, recorded by Goldfang), else us
    "api": {"region": "auto", "house_id": "auto", "ruleset": 2, "namespace": "dynamic-forever-us",
            "static_namespace": "static-forever-us", "max_new_items": 3000},
}
ALL_STEPS = ["files", "api", "items", "prune", "backup", "report", "addon"]

# name -> (how to find it, ingest function key)
SOURCES = [
    ("AppData.lua", "appdata"),
    ("TradeSkillMaster.lua", "sv"),
    ("DataStore.lua", "sv"),
    ("DataStore_Characters.lua", "sv"),
    ("DataStore_Crafts.lua", "sv"),          # copied for wowgold.groups (learned recipes)
    ("Syndicator.lua", "sv"),
    ("AuctionatorInsights.lua", "sv"),
    ("Auctionator.lua", "sv"),
    ("Goldfang.lua", "sv"),                  # our addon's sessions / gathering / deposit logs
    ("Ledgerwright.lua", "sv"),              # ...under its old name (until 2026-11-15); duplicates are ignored
]


def load_config(root: Path) -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    p = root / "wowgold.toml"
    if p.exists():
        user = tomllib.loads(p.read_text(encoding="utf-8"))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def _alive(pid: int) -> bool:
    """Is that process still running? (True when it can't be told, so a live run is never pushed aside.)"""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.GetLastError() == 5              # access denied: it exists; otherwise it's gone
        try:
            code = ctypes.c_ulong()
            return not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value == 259   # STILL_ACTIVE
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class Lock:
    def __init__(self, path: Path):
        self.path = path

    def _stale(self) -> bool:
        # 2026-11-26: the scheduled task stops a run at 30 minutes, which leaves the lock behind; it waited 3 hours
        # to count as stale, so the next two hourly runs were turned away. Now a lock whose run has gone is stale at once.
        if time.time() - self.path.stat().st_mtime > 3 * 3600:
            return True
        try:
            pid = int(self.path.read_text().strip() or 0)
        except (OSError, ValueError):
            return False
        return pid > 0 and not _alive(pid)                     # (no pid yet: a run is just starting)

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if self._stale():  # a crashed or stopped run's lock
                self.path.unlink()
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            else:
                raise SystemExit(f"another pipeline run holds {self.path}")
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def _last_sha(con, name):
    r = con.execute("SELECT sha256 FROM source_files WHERE name=? ORDER BY run_id DESC LIMIT 1", (name,)).fetchone()
    return r[0] if r else None


def latest_copy(con, name: str) -> Path | None:
    r = con.execute("SELECT copy_path FROM source_files WHERE name=? ORDER BY run_id DESC LIMIT 1", (name,)).fetchone()
    return Path(r[0]) if r and Path(r[0]).exists() else None


def step_files(con, run_id: int, paths, snap_dir: Path, log, reingest: bool = False) -> None:
    copies: dict[str, Path] = {}
    for name, kind in SOURCES:
        src =paths.appdata if kind == "appdata" else paths.sv(name)
        if not src.exists():
            log(f"  {name}: not present, skipped")
            continue
        data = src.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if sha == _last_sha(con, name):
            log(f"  {name}: unchanged")
            continue
        snap_dir.mkdir(parents=True, exist_ok=True)
        dst = snap_dir / name
        dst.write_bytes(data)
        copies[name] = dst
        con.execute("INSERT INTO source_files VALUES (?,?,?,?,?,?,?)",
                    (run_id, name, str(src), str(dst), int(src.stat().st_mtime), len(data), sha))
    if reingest:  # re-run ingestion on the latest copies of unchanged files (idempotent), e.g. after adding a table
        for name, _ in SOURCES:
            if name not in copies and (p := latest_copy(con, name)):
                copies[name] = p
        log(f"  reingest: {sorted(copies)}")

    def attempt(label, fn):
        try:
            res = fn()
            log(f"  {label}: {res}")
            con.commit()
        except Exception as e:  # a half-written SavedVariables file: retry next run
            con.rollback()
            con.execute("DELETE FROM source_files WHERE run_id=? AND name=?", (run_id, label))
            con.commit()
            log(f"  {label}: FAILED ({type(e).__name__}: {e}); will retry next run")

    mt = lambda name: int(paths.sv(name).stat().st_mtime) if paths.sv(name).exists() else int(time.time())
    if "AppData.lua" in copies:
        attempt("AppData.lua", lambda: ingest.ingest_apphelper(con, run_id, copies["AppData.lua"]))
    if "TradeSkillMaster.lua" in copies:
        attempt("TradeSkillMaster.lua", lambda: ingest.ingest_tsm(con, run_id, copies["TradeSkillMaster.lua"]))
    if "DataStore_Characters.lua" in copies or "DataStore.lua" in copies:
        ds = copies.get("DataStore.lua") or latest_copy(con, "DataStore.lua")
        dsc = copies.get("DataStore_Characters.lua") or latest_copy(con, "DataStore_Characters.lua")
        if ds and dsc:
            attempt("DataStore_Characters.lua", lambda: {"gold_obs_new": ingest.ingest_datastore_gold(con, ds, dsc),
                                                         "played_new": ingest.ingest_datastore_played(con, ds, dsc)})
    if "Syndicator.lua" in copies:
        attempt("Syndicator.lua", lambda: {
            "gold_obs_new": ingest.ingest_syndicator_gold(con, copies["Syndicator.lua"], mt("Syndicator.lua")),
            "inventory_rows_new": ingest.ingest_syndicator_inventory(con, copies["Syndicator.lua"], mt("Syndicator.lua"))})
    if "AuctionatorInsights.lua" in copies:
        attempt("AuctionatorInsights.lua", lambda: ingest.ingest_auctionator_insights(con, copies["AuctionatorInsights.lua"], mt("AuctionatorInsights.lua")))
    if "Auctionator.lua" in copies:
        attempt("Auctionator.lua", lambda: {"posts_new": ingest.ingest_auctionator_posts(con, copies["Auctionator.lua"])})
    for name in ("Ledgerwright.lua", "Goldfang.lua"):
        if name in copies:
            attempt(name, lambda name=name: ingest.ingest_addon(con, copies[name]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--steps", default=",".join(ALL_STEPS), help=f"comma list of {ALL_STEPS}")
    ap.add_argument("--no-api", action="store_true", help="skip Battle.net API steps")
    ap.add_argument("--reingest", action="store_true", help="re-ingest the latest copies of unchanged files")
    a = ap.parse_args(argv)
    steps = [s.strip() for s in a.steps.split(",") if s.strip()]
    if a.no_api:
        steps = [s for s in steps if s not in ("api", "items")]

    root = project_root()
    cfg = load_config(root)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    lines: list[str] = []

    def log(msg):
        lines.append(msg)
        print(msg, flush=True)

    with Lock(root / "work" / "pipeline.lock"):
        con = connect(root / cfg["db_path"])
        run_id = con.execute("INSERT INTO runs(started_at, status) VALUES (?, 'running')", (int(time.time()),)).lastrowid
        con.commit()
        log(f"run {run_id} at {stamp}; steps={steps}")
        status = "ok"
        try:
            if "files" in steps:
                paths = discover(cfg["install_dir"], cfg["account"])
                log(f"files (client {paths.client}, account {paths.account.name}):")
                if not paths.saved_variables.is_dir():
                    log("  no saved game data yet: log in to World of Warcraft once with Goldfang on, then this fills in")
                step_files(con, run_id, paths, root / cfg["raw_dir"] / stamp / "forever", log, a.reingest)
            client = None
            if "api" in steps or "items" in steps:
                try:
                    region = resolve_region(cfg, con)
                    client = bnet.Client.from_env(region)
                except bnet.NoCredentials as e:
                    log(f"api: skipped ({e})")
            from . import analytics as _A0
            _A0.USE_TSM = resolve_tsm(cfg, con)
            # the shared database (release plan section 4): send what's new (opt-in), fetch the published file, use it
            from . import share as _S
            region_now = resolve_region(cfg, con)
            sh = cfg.get("share") or {}
            if sh.get("enabled") and "api" in steps:
                try:
                    ans = _S.upload(con, sh.get("server", _S.DEFAULT_SERVER), root, parts=_S.parts_on(sh))
                    log(f"share: sent ({'ok' if ans.get('ok') else ans})")
                except Exception as e:  # noqa: BLE001  (sharing must never cost a run)
                    log(f"share: upload skipped ({type(e).__name__}: {e})")
                try:
                    _S.download(region_now, sh.get("server", _S.DEFAULT_SERVER), root)
                except Exception as e:  # noqa: BLE001
                    log(f"share: download skipped ({type(e).__name__}: {e})")
            # the reports you wrote in game and ticked to send (2026-11-28): sharing on or off, each asks for itself
            if "api" in steps:
                try:
                    rs = _S.send_reports(con, sh.get("server", _S.DEFAULT_SERVER), root)
                    if rs.get("sent") or rs.get("left"):
                        log(f"reports: {rs['sent']} sent" + (f", {rs['left']} next run" if rs.get("left") else ""))
                except Exception as e:  # noqa: BLE001  (never costs a run)
                    log(f"reports: not sent ({type(e).__name__}: {e})")
            got = _S.load_current(region_now, root)
            if got:
                log(f"share: using the shared data ({got.get('contributors', 0)} players, {len(got.get('drops') or {})} mobs, "
                    f"{len(got.get('quests') or {})} quests)")
            if not _A0.USE_TSM:
                log("prices: Goldfang's own estimates from your auction house (" +
                    ("TSM turned off in settings" if cfg.get("tsm") is False else "no fresh TSM app data") + ")")
            # no keys of your own: the price feed (2026-11-25, the owner: players won't make API keys). Set afresh each run:
            # the tray app runs this in one process, and a feed gone past 30 days mustn't carry on (2026-11-26 review)
            _A0.FEED, _A0.FEED_AT, _A0.FEED_USED, _A0.FEED_REGION, _A0.FEED_HIST = {}, 0, False, {}, {}
            _A0.FEED_LOCKOUT, _A0.FEED_VARS = {}, {}
            feed = {}
            # (with keys of your own but no TSM: the feed too, for its region-wide figures; 2026-11-26. And with characters
            # on another ruleset: its auction house's prices are the feed's, 2026-11-27)
            from . import rulesets as _RS
            others = sorted(set(_RS.by_character(con).values()) - {_RS.NORMAL})
            if (client is None or not _A0.USE_TSM or others) and "api" in steps and (cfg.get("prices") or {}).get("feed", True):
                from . import pricefeed as _PF
                try:
                    _PF.fetch(region_now, sh.get("server", _S.DEFAULT_SERVER), root)
                except Exception as e:  # noqa: BLE001  (the last one downloaded, if any, is used)
                    log(f"prices: feed download skipped ({type(e).__name__}: {e})")
                feed = _PF.load(region_now, root)
            house = resolve_house(root, cfg, con, client, log, feed, region_now)
            if house:
                from . import analytics as _A
                _A.HOUSE_ID = house     # everything after this (report, addon export) reads your house
                if feed:
                    from . import pricefeed as _PF
                    if not _A.USE_TSM:
                        _A.FEED_REGION = _PF.region_rows(feed)
                        log(f"prices: region-wide sales from the price feed ({len(feed.get('houses') or {})} auction houses)")
                    _A.FEED = _PF.rows_for(feed, house) if client is None else {}
                    _A.FEED_HIST = _PF.hist_for(feed, house)   # (used only where your own snapshots have none)
                    _A.FEED_HOURS = _PF.hours_for(feed, house)
                    _A.FEED_LOCKOUT = _PF.lockout_of(feed)   # (the region's, measured across its houses)
                    _A.FEED_VARS = _PF.vars_for(feed, house)   # (each version's price; your own snapshots' first)
                    _A.FEED_AT = int(((feed.get("houses") or {}).get(str(house)) or {}).get("at") or feed.get("at") or 0)
                    if _A.FEED:
                        log(f"prices: the price feed for your auction house ({len(_A.FEED)} items; {_PF.SOURCE})")
            if feed and others:
                resolve_ruleset_houses(root, con, feed, others, house, log)
            if client and "api" in steps and house:
                api = cfg["api"]
                from . import realmsales
                done = root / "data" / f".realm_sales_backfill_{house}"
                if realmsales.needs_backfill(con, house) and not done.exists():
                    con.commit()       # what came before is kept whatever the backfill does
                    # once (2-3 minutes): the realm sales history from the raw dumps kept, so it doesn't start from
                    # nothing; rerunning it is harmless (python -m wowgold.realmsales backfill). The mark keeps it
                    # once even if no hour could be classified (a PC that runs this less than hourly)
                    try:
                        bf = realmsales.backfill(con, root / cfg["api_raw_dir"], house)
                        con.commit()
                        done.parent.mkdir(parents=True, exist_ok=True)
                        done.write_text(str(int(time.time())), encoding="utf-8")
                        log(f"realm sales: filled from {bf['dumps']} saved snapshots ({bf['stored']} hours)")
                    except Exception as e:  # noqa: BLE001  (the estimate can start from nothing instead)
                        con.rollback()
                        log(f"realm sales: backfill skipped ({type(e).__name__}: {e})")
                res = bnet.snapshot_house(con, client, run_id, root / cfg["api_raw_dir"], house, api["ruleset"], api["namespace"])
                con.commit()
                log(f"api house {house}: {res}")
            # the price feed, the author's side (prices.produce): pulled, worked out and sent (wowgold.pricefeed)
            pf = cfg.get("prices") or {}
            if client and "api" in steps and pf.get("produce"):
                try:
                    from . import pricefeed as _PF
                    _PF.produce(root, cfg, [int(h) for h in pf.get("houses") or []] or None, bool(pf.get("upload", True)), log)
                except Exception as e:  # noqa: BLE001  (the feed must never cost your own run)
                    log(f"pricefeed: FAILED ({type(e).__name__}: {e})")
            if client and "items" in steps:
                res = bnet.update_items(con, client, cfg["api"]["max_new_items"], cfg["api"]["static_namespace"])
                con.commit()
                log(f"items: {res}")
            if "items" in steps:
                try:
                    from .questie import fill_item_names
                    n = fill_item_names(con, str(discover(cfg["install_dir"], cfg["account"]).addons),
                                        feed)   # (which items are sold in versions: random suffixes)
                    con.commit()
                    if n:
                        log(f"items: named {n} from Questie (not in Blizzard's API)")
                except Exception as e:  # names are cosmetic: never let them break the run
                    log(f"items: Questie names FAILED ({type(e).__name__}: {e})")
            if "prune" in steps:
                n_api = bnet.prune_raw(root / cfg["api_raw_dir"], min(cfg["keep_api_raw_days"], bnet.API_TTL_DAYS))
                n_raw = prune_snapshots(root / cfg["raw_dir"], cfg["keep_raw_days"])
                # Battle.net API terms: no API data older than 30 days, in the database or the weekly reports
                gone = bnet.prune_api_data(con)
                con.commit()
                # deleted rows can linger in free pages until the file is rewritten: compact it, at most once a day
                mark = root / "data" / ".last_vacuum"
                if (gone["snapshots"] or gone["items"] or gone["listings"]) and (
                        not mark.exists() or time.time() - mark.stat().st_mtime > 86400):
                    con.execute("VACUUM")
                    mark.parent.mkdir(parents=True, exist_ok=True)
                    mark.write_text(str(int(time.time())), encoding="utf-8")
                n_rep = prune_reports(root / "reports", bnet.API_TTL_DAYS)
                log(f"prune: API data over {bnet.DB_TTL_DAYS} days: {gone['snapshots']} snapshots, {gone['stats']} price rows, "
                    f"{gone['items']} item records, {n_rep} weekly reports")
                log(f"prune: removed {n_api} API dumps, {n_raw} old SavedVariables snapshot folders")
            if "backup" in steps:
                try:
                    from .backup import daily
                    con.commit()
                    log(daily(root / cfg["db_path"], root / cfg["backup_dir"], int(cfg["keep_backups"])))
                except Exception as e:  # never let a backup break data collection
                    log(f"backup: FAILED ({type(e).__name__}: {e})")
            if "report" in steps:
                try:
                    from .report import write_weekly
                    log(f"report: {write_weekly(root, cfg, con=con, once_a_day=True)}")
                except Exception as e:  # never let the report break data collection
                    log(f"report: FAILED ({type(e).__name__}: {e})")
            # the opt-in leaderboards (2026-11-30): the characters turned on in game, sharing on or off (opting in is its
            # own consent); here, after the prices, so the week's loot is valued as the rest of the run values it
            if "api" in steps:
                try:
                    gdb = _S.read_goldfang_db(cfg)
                    if gdb.get("board") or _S.state(root).get("board_on"):
                        rb = _S.send_board(con, gdb, sh.get("server", _S.DEFAULT_SERVER), root)
                        if rb.get("sent") or rb.get("off") or rb.get("notes"):
                            log(f"leaderboard: {rb['sent']} sent, {rb['off']} turned off" +
                                "".join(f"; {n}" for n in rb.get("notes") or []))
                except Exception as e:  # noqa: BLE001  (never costs a run)
                    log(f"leaderboard: not sent ({type(e).__name__}: {e})")
            if "addon" in steps:
                try:
                    from .addon import export
                    before, adir = {}, None
                    try:   # what the game has now, to put back if the new data breaks the addon
                        from . import dryrun
                        adir, sv = dryrun.discover(cfg.get("install_dir"), cfg.get("account"))
                        before = dryrun.snapshot(adir)
                    except Exception:  # noqa: BLE001  (no lupa, no install: export unchecked)
                        dryrun = None
                    out = export(root, cfg, con=con)
                    log(f"addon: {out or 'Goldfang not installed in the game yet: Setup in the companion installs it'}")
                    from .addon import load_match
                    from .dataformat import ADDON_NEWER, words
                    match = load_match(root)
                    if words(match):   # (the addon there isn't this companion's version: what was kept)
                        log(f"addon: {words(match)}")
                    if out and dryrun and adir and match.get("mismatch") == ADDON_NEWER:
                        # (a newer addon's code against this companion's older test client could fail on what the
                        # client lacks, not on the data, and put back files for nothing: 2026-12-07)
                        log("addon: dry run skipped (the addon in the game is newer than this companion)")
                    elif out and dryrun and adir:
                        try:
                            ok, msg = dryrun.check(adir, sv, before)
                        except Exception as e:  # noqa: BLE001  (the check must never cost the export)
                            msg = f"dry run skipped ({type(e).__name__}: {e})"
                        log(f"addon: {msg}")
                except Exception as e:
                    log(f"addon: FAILED ({type(e).__name__}: {e})")
        except Exception as e:
            status = f"error: {type(e).__name__}: {e}"
            log(status)
            raise
        finally:
            con.execute("UPDATE runs SET finished_at=?, status=?, notes=? WHERE run_id=?",
                        (int(time.time()), status, "\n".join(lines)[-4000:], run_id))
            con.commit()
            con.close()
            # tell the game: a failed step shows in Goldfang (a half-written file retried next run doesn't count)
            try:
                from .addon import write_status
                problems = [ln.strip() for ln in lines if "FAILED" in ln and "will retry" not in ln]
                if status != "ok":
                    problems.append(status)
                write_status(cfg, problems, root)
            except Exception as e:  # noqa: BLE001  (status is best effort)
                print(f"status: FAILED ({type(e).__name__}: {e})", flush=True)
    # 2: the run finished but a step failed (the tray says "failed", --run-once exits non-zero)
    return 2 if any("FAILED" in ln and "will retry" not in ln for ln in lines) else 0


TSM_FRESH_DAYS = 3


def resolve_tsm(cfg: dict, con) -> bool:
    """Use TSM's region data? wowgold.toml's tsm = true/false, else (auto) when AppHelper data is under TSM_FRESH_DAYS old."""
    v = cfg.get("tsm", "auto")
    if isinstance(v, bool):
        return v
    try:
        t = con.execute("SELECT MAX(download_time) FROM apphelper_blocks").fetchone()[0]
    except Exception:  # noqa: BLE001
        t = None
    return bool(t) and time.time() - int(t) < TSM_FRESH_DAYS * 86400


def resolve_region(cfg: dict, con) -> str:
    """us / eu / kr / tw: wowgold.toml's api.region, else the one your characters play on, else us. The namespaces
    follow it unless wowgold.toml sets them."""
    r = cfg["api"].get("region")
    if r in (None, "", "auto"):
        try:
            row = con.execute("SELECT region FROM addon_characters WHERE region IS NOT NULL GROUP BY region "
                              "ORDER BY COUNT(*) DESC LIMIT 1").fetchone()
        except Exception:  # noqa: BLE001
            row = None
        r = row[0] if row else "us"
    if r not in ("us", "eu", "kr", "tw"):   # (wowgold.toml or the saved files: a region there is, nothing else)
        r = "us"
    for k in ("namespace", "static_namespace"):
        if cfg["api"].get(k, "").endswith("-us") and r != "us":
            cfg["api"][k] = cfg["api"][k][:-3] + "-" + r
    return r


def _house_region() -> str | None:
    """the region data/house.json's house was found in (None: not said, from before there was an EU feed)"""
    from .paths import project_root
    try:
        r = json.loads((project_root() / "data" / "house.json").read_text(encoding="utf-8")).get("region")
    except (OSError, ValueError, AttributeError):
        return None
    return r if isinstance(r, str) else None


def resolve_house(root: Path, cfg: dict, con, client, log, feed: dict | None = None, region: str | None = None) -> int | None:
    """Your auction house: wowgold.toml's api.house_id if it's a number, else data/house.json, else found now from your
    AH visits (bnet.detect_house, once; then kept in data/house.json); without API keys, from the price feed's houses
    (pricefeed.detect). A house found in another region than yours now is found again (2026-11-28: the US and the EU
    have the same house ids, 110-125, so the number alone can't tell)."""
    from . import analytics as A
    hid = cfg["api"].get("house_id")
    if isinstance(hid, int):
        return hid
    cached = A.load_house()
    was = _house_region() if cached else None
    if cached and region and was and was != region:
        log(f"api: your auction house was found in the {was.upper()} region, you now play in the {region.upper()}: "
            f"finding it again")
        cached = None
    if cached:
        return cached
    if not client and not feed:
        return None
    from .gamedata import account_faction
    from .groups import characters
    try:
        if client:
            r = bnet.detect_house(con, client, account_faction(con, characters(con)), cfg["api"]["ruleset"], cfg["api"]["namespace"])
        else:
            from .pricefeed import detect
            r = detect(con, feed)
    except Exception as e:  # noqa: BLE001
        log(f"api: finding your auction house FAILED ({type(e).__name__}: {e})")
        return None
    if not r.get("house"):
        log(f"api: auction house not found yet: {r.get('reason')}")
        return None
    out = root / "data" / "house.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    got = {"house_id": r["house"], "found": int(time.time()), "score": r.get("score"), "scores": r.get("scores")}
    if region:
        got["region"] = region
    out.write_text(json.dumps(got), encoding="utf-8")
    log(f"api: your auction house is {r['house']} ({r.get('reason')}, score {r.get('score')})")
    return r["house"]


def resolve_ruleset_houses(root: Path, con, feed: dict, rulesets: list, normal_house: int | None, log) -> dict:
    """Each other ruleset's auction house (2026-11-27, the owner on a PvP-ruleset priest: "now do the PvP auction house
    prices"): data/house.json's "rulesets", else found now from what that ruleset's characters saw at the AH
    (pricefeed.detect over the feed's houses of their faction, the other rulesets' left out), then kept there.
    {ruleset: house or None}"""
    from . import rulesets as RS
    from .gamedata import character_faction
    from .pricefeed import detect
    path = root / "data" / "house.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    if saved.get("rulesets") and saved.get("region") and feed.get("region") and saved["region"] != feed["region"]:
        saved["rulesets"] = {}     # (found in another region: the same house ids there are other houses, 2026-11-28)
    def kept(rs):
        try:
            return int(((saved.get("rulesets") or {}).get(rs) or {})["house_id"])
        except (KeyError, TypeError, ValueError):
            return None
    known = RS.by_character(con)
    out, changed = {}, False
    for rs in rulesets:
        if kept(rs):
            out[rs] = kept(rs)
            continue
        sides = {character_faction(con, c) for c, r in known.items() if r == rs} - {None}
        taken = {h for h in [normal_house] + [kept(o) for o in rulesets if o != rs] + list(out.values()) if h}
        try:
            r = detect(con, feed, ruleset=rs, faction=sides.pop() if len(sides) == 1 else None, taken=taken)
        except Exception as e:  # noqa: BLE001
            log(f"prices: finding the {rs} ruleset's auction house FAILED ({type(e).__name__}: {e})")
            r = {}
        out[rs] = r.get("house")
        if not r.get("house"):
            log(f"prices: the {rs} ruleset's auction house not found yet: {r.get('reason') or 'no feed'} "
                f"(region-wide prices for it meanwhile)")
            continue
        saved.setdefault("rulesets", {})[rs] = {"house_id": r["house"], "found": int(time.time()), "score": r.get("score"),
                                                "scores": r.get("scores")}
        changed = True
        log(f"prices: the {rs} ruleset's auction house is {r['house']} ({r.get('reason')}, score {r.get('score')})")
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved), encoding="utf-8")
    return out


def prune_reports(reports: Path, keep_days: int) -> int:
    """Weekly HTML reports older than keep_days (they show Battle.net API prices: the 30-day limit)."""
    if not reports.is_dir():
        return 0
    cutoff = time.time() - keep_days * 86400
    n = 0
    for p in reports.glob("weekly-*.html"):
        if p.stat().st_mtime < cutoff:
            p.unlink()
            n += 1
    return n


def prune_snapshots(raw_root: Path, keep_days: int) -> int:
    """Remove pipeline-created snapshot folders (YYYYMMDD-HHMMSS) older than keep_days."""
    if not raw_root.is_dir():
        return 0
    cutoff = dt.datetime.now() - dt.timedelta(days=keep_days)
    n = 0
    for d in raw_root.iterdir():
        try:
            when = dt.datetime.strptime(d.name, "%Y%m%d-%H%M%S")
        except ValueError:
            continue
        if d.is_dir() and when < cutoff:
            shutil.rmtree(d)
            n += 1
    return n


if __name__ == "__main__":
    sys.exit(main())
