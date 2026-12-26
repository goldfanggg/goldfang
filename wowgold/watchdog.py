"""Pipeline-down alert (2026-11-15: "if the hourly task stops or the API fails for 3+ hours, a Windows notification
tells you"). Runs from its own scheduled task ("WoWGold watchdog", tools/watchdog.pyw), so it still speaks when the
pipeline's task is the thing that stopped. Reads the database read-only.

Problems, worst first:
  * stopped  - no scheduled pipeline run has started for STALE_H hours (task off, PC asleep through it, crash at start)
  * failing  - the last FAIL_RUNS scheduled runs all had a failed step (the line from the latest is shown)
  * no AH data - no new auction snapshot for STALE_H hours while runs happen (API credentials or an outage)
  * data held back - the latest run's dry run failed, so Goldfang kept the last good data (shown at once)
  * stale price feed - the share server's price feed is STALE_H+ hours old: the VPS's hourly pull (goldfang-prices)
    stopped. Only with prices.watch_feed in wowgold.toml (the author's; 2026-11-26)

After sleep or a restart, "stopped" and "no AH data" wait until the next check (the pipeline catches up first).
A problem is announced once, again every REPEAT_H hours while it lasts, and "back to normal" once when it clears.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from .db import connect_ro

STALE_H = 3
FAIL_RUNS = 3
REPEAT_H = 12
AWAKE_GAP_H = 1.5     # the hourly check ran within this: the PC was awake


def _fmt(ts: int) -> str:
    import datetime as dt
    d = dt.datetime.fromtimestamp(ts)
    return f"{d:%a} {d:%H:%M}"


def _failed_lines(notes: str) -> list[str]:
    return [ln.strip() for ln in (notes or "").splitlines() if "FAILED" in ln and "will retry" not in ln]


def problems(db: Path, now: int | None = None, own_prices: bool = True) -> list[dict]:
    """[{key, title, text}] (empty when all is well). own_prices: this PC asks Blizzard for prices itself; without that
    (most players: the price feed) it never has a snapshot, and that isn't a problem (2026-12-22, the product review: "No
    new auction prices for a while", then "back to normal", over and over)"""
    now = int(now or time.time())
    if not db.is_file():
        return [{"key": "nodb", "title": "WoWGold: no database", "text": f"{db} is missing."}]
    con = connect_ro(db)
    try:
        # scheduled runs read the game files first; one-off runs (python -m wowgold.pipeline --steps addon) don't
        runs = con.execute("SELECT started_at, status, notes FROM runs WHERE notes LIKE '%''files''%' ORDER BY run_id DESC LIMIT ?",
                           (FAIL_RUNS,)).fetchall()
        snap = con.execute("SELECT MAX(fetched_at) FROM ah_snapshots").fetchone()[0]
    finally:
        con.close()
    out = []
    if not runs or now - runs[0][0] > STALE_H * 3600:
        since = f"since {_fmt(runs[0][0])}" if runs else "yet"
        out.append({"key": "stopped", "title": "WoWGold pipeline stopped",
                    "text": f"No hourly run {since}. Check the 'WoWGold pipeline' task in Task Scheduler."})
        return out
    if len(runs) >= FAIL_RUNS and all(_failed_lines(n) or s != "ok" for _, s, n in runs):
        first = (_failed_lines(runs[0][2]) or [runs[0][1]])[0]
        out.append({"key": "failing:" + first[:40], "title": f"WoWGold: {FAIL_RUNS} runs failing", "text": first[:200]})
    if (snap is not None or own_prices) and (snap is None or now - int(snap) > STALE_H * 3600):
        since = f"since {_fmt(int(snap))}" if snap else "yet"
        out.append({"key": "noah", "title": "WoWGold: no new AH data",
                    "text": f"No auction snapshot {since}. Battle.net API down, or the credentials need renewing."})
    held = [ln for ln in _failed_lines(runs[0][2]) if "dry run FAILED" in ln]
    if held:
        out.append({"key": "held:" + held[0][:40], "title": "WoWGold: kept the last good data",
                    "text": "New data broke a Goldfang view, so the game keeps the previous files. " + held[0][:160]})
    return out


def companion_problems(home: Path, now: int | None = None) -> list[dict]:
    """the Companion app hasn't updated for STALE_H hours (closed, or crashed): it can't say so itself (2026-11-29, the
    owner chose the Companion over the toolkit's own pipeline task; its own alerts cover failing runs and no AH data)"""
    now = int(now or time.time())
    try:
        t = int(json.loads((home / "work" / "companion-run.json").read_text(encoding="utf-8")).get("t") or 0)
    except (OSError, ValueError):
        t = 0
    if now - t > STALE_H * 3600:
        since = f"since {_fmt(t)}" if t else "yet"
        return [{"key": "stopped", "title": "Goldfang Companion isn't updating",
                 "text": f"No update {since}. Is the Companion running (its icon by the clock)? Start it from the Start menu."}]
    return []


def companion_home() -> Path | None:
    """the installed Companion's data folder, when there is one"""
    import os
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Goldfang"
    return base if (base / "wowgold.toml").is_file() else None


def feed_key(region: str) -> str:
    return "feed" if region == "us" else f"feed:{region}"


def feed_problems(server: str, region="us", get=None) -> list[dict] | None:
    """the price feed's age from the share server's health page; None when it doesn't answer (a blip isn't news, nor
    is it "back to normal": main keeps what was open). region: one, or a list (2026-11-28: the EU feed too)"""
    if not isinstance(region, str):
        out = []
        for r in region:
            got = feed_problems(server, r, get)
            if got is None:
                return None
            out += got
        return out
    import urllib.request
    try:
        if get is None:
            with urllib.request.urlopen(server.rstrip("/") + "/v1/health", timeout=20) as r:
                body = json.loads(r.read())
        else:
            body = get(server.rstrip("/") + "/v1/health")
    except Exception:  # noqa: BLE001
        return None
    age = (body.get("prices_age") or {}).get(region)
    which = "the price feed" if region == "us" else f"the {region.upper()} price feed"
    if age is None:
        return [{"key": feed_key(region), "title": f"WoWGold: no {which[4:]}",
                 "text": f"The share server has no {region} price feed. Check goldfang-prices on the VPS."}]
    if age > STALE_H * 3600:
        return [{"key": feed_key(region), "title": f"WoWGold: {which} is stale",
                 "text": f"Last sent {age // 3600} h ago. Check goldfang-prices on the VPS (journalctl -u goldfang-prices)."}]
    return []


def decide(found: list[dict], state: dict, now: int | None = None) -> tuple[list[dict], dict]:
    """What to announce now, and the new state ({key: last announced} plus "open": the keys still open)."""
    now = int(now or time.time())
    seen = state.get("seen", {})
    say = []
    keys = {p["key"] for p in found}
    for p in found:
        if now - seen.get(p["key"], 0) >= REPEAT_H * 3600:
            say.append(p)
            seen[p["key"]] = now
    if state.get("open") and not keys:
        say.append({"key": "ok", "title": "WoWGold is back to normal", "text": "Updates are running and the prices are fresh."})
    for k in list(seen):
        if k not in keys:
            del seen[k]
    return say, {"seen": seen, "open": sorted(keys)}


def toast(title: str, text: str) -> None:
    """A Windows notification through PowerShell's own app id (no module to install)."""
    # (PowerShell takes curly single quotes as quotes too: made plain, then doubled; 2026-12-02, the security review)
    esc = lambda s: (s.translate({0x2018: "'", 0x2019: "'", 0x201A: "'", 0x201B: "'"}).replace("&", "&amp;")
                     .replace("<", "&lt;").replace(">", "&gt;").replace("'", "''"))
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
          "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
          "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
          f"$x.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{esc(title)}</text><text>{esc(text)}</text>"
          "</binding></visual></toast>');"
          "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show("
          "[Windows.UI.Notifications.ToastNotification]::new($x))")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], check=False,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)


def main(root: Path, test: bool = False) -> list[dict]:
    from .pipeline import load_config
    cfg = load_config(root)
    state_path = root / "work" / "watchdog.json"
    if test:
        toast("WoWGold watchdog", "Test notification: alerts will look like this.")
        return []
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    now = int(time.time())
    # (the Companion installed: it's what updates the game now, so it's what's watched; its own tray alerts cover the
    # rest. Else the toolkit's pipeline and database, as before)
    home = companion_home()
    found = companion_problems(home, now) if home else problems(root / cfg["db_path"], now)
    watch = (cfg.get("prices") or {}).get("watch_feed")
    if watch:
        from .share import DEFAULT_SERVER
        region = (cfg.get("api") or {}).get("region") or "us"
        # (watch_feed = true: your region's; a list: those regions', e.g. ["us", "eu"])
        regions = [str(r).lower() for r in watch] if isinstance(watch, list) else [region if region != "auto" else "us"]
        feed = feed_problems((cfg.get("share") or {}).get("server", DEFAULT_SERVER), regions)
        if feed is None:   # (no answer: as it was. Already said, it isn't said again before REPEAT_H)
            feed = [{"key": k, "title": "WoWGold: the price feed is stale", "text": ""}
                    for k in state.get("open", []) if k in {feed_key(r) for r in regions}]
        found += feed
    # just woke from sleep or switched on: the pipeline catches up within the hour, so "stopped" and "no AH data"
    # count only when this check also ran an hour ago (the PC was awake and the pipeline still didn't run)
    if now - int(state.get("lastCheck", 0)) > AWAKE_GAP_H * 3600:
        found = [p for p in found if p["key"] not in ("stopped", "noah")]
    say, state = decide(found, state, now)
    state["lastCheck"] = now
    for p in say:
        toast(p["title"], p["text"])
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return say


if __name__ == "__main__":
    import sys
    from .paths import project_root
    for p in main(project_root(), test="--test" in sys.argv) or []:
        print(p["title"], "-", p["text"])
    print("problems now:", [p["title"] for p in problems(project_root() / "data" / "wowgold.sqlite")])
