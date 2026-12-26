"""Battle.net Game Data API client for WoW Forever (verified 2026-11-11).

Namespace `dynamic-forever-us`; auctions are addressed by ruleset:
  /data/wow/ruleset/{ruleset}/auctions/{house}               non-commodities
  /data/wow/ruleset/{ruleset}/auctions/{house}/commodities   stackables
House 114 = US Normal Horde (matches TSM 'Normal-Horde' exactly).
The EU is the same with `dynamic-forever-eu` on eu.api.blizzard.com (checked 2026-11-28): the same 15 house ids
(110-125), its own listings.

Credentials come only from the environment (BLIZZARD_CLIENT_ID / BLIZZARD_CLIENT_SECRET)
and are never written anywhere.
"""
from __future__ import annotations

import base64
import collections
import email.utils
import gzip
import http.client
import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from . import net
from . import realmsales

API = "https://us.api.blizzard.com"   # the US host; Client.get uses its own region's (eu, kr, tw)


class NoCredentials(RuntimeError):
    pass


@dataclass
class Client:
    token: str
    region: str = "us"
    calls: int = 0        # requests sent (the API's limit is 36,000 an hour per client, across regions)

    @classmethod
    def from_env(cls, region: str = "us") -> "Client":
        cid, secret = os.environ.get("BLIZZARD_CLIENT_ID"), os.environ.get("BLIZZARD_CLIENT_SECRET")
        if not cid or not secret:
            raise NoCredentials("BLIZZARD_CLIENT_ID / BLIZZARD_CLIENT_SECRET not set")
        req = urllib.request.Request(
            "https://oauth.battle.net/token", data=b"grant_type=client_credentials",
            headers={"Authorization": "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode(),
                     "Content-Type": "application/x-www-form-urlencoded"})
        with net.urlopen(req, timeout=30) as r:
            return cls(json.load(r)["access_token"], region)

    def get(self, path: str, namespace: str, retries: int = 3) -> tuple[int, bytes, dict]:
        host = API if self.region == "us" else f"https://{self.region}.api.blizzard.com"
        url = f"{host}{path}?{urllib.parse.urlencode({'namespace': namespace, 'locale': 'en_US'})}"
        for attempt in range(retries):
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.token}", "Accept-Encoding": "gzip"})
            self.calls += 1
            try:
                with net.urlopen(req, timeout=120) as r:
                    body = net.read(r)
                    if r.headers.get("Content-Encoding") == "gzip":
                        body = net.gunzip(body)
                    return r.status, body, dict(r.headers)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                # (2026-11-29, the companion: a 404's body cut short, http.client.IncompleteRead, ended the whole run;
                # an error's body is never needed)
                try:
                    body = e.read()
                except (http.client.HTTPException, OSError):
                    body = b""
                return e.code, body, dict(e.headers or {})
            except (urllib.error.URLError, TimeoutError, http.client.HTTPException, ConnectionError):
                # (a download cut short, IncompleteRead or a dropped connection: tried again like a timeout)
                if attempt < retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise
        raise AssertionError("unreachable")


# ----------------------------------------------------------------------------- auction snapshots


def _unit_listings(kind: str, auctions: list[dict]):
    """Yield (auction_id, item_id, quantity, unit_price|None, time_left)."""
    for a in auctions:
        q = int(a.get("quantity", 1)) or 1
        if kind == "commodities":
            unit = a.get("unit_price")
        else:
            bo = a.get("buyout")
            unit = bo / q if bo else None
        yield int(a["id"]), int(a["item"]["id"]), q, (float(unit) if unit else None), a.get("time_left")


def _weighted_quantile(sorted_pairs: list[tuple[float, int]], frac: float) -> float:
    total = sum(q for _, q in sorted_pairs)
    target = frac * total
    acc = 0
    for p, q in sorted_pairs:
        acc += q
        if acc >= target:
            return p
    return sorted_pairs[-1][0]


def item_stats(listings: list[tuple]) -> dict[int, dict]:
    by_item: dict[int, list] = collections.defaultdict(list)
    for _aid, iid, q, unit, _tl in listings:
        by_item[iid].append((unit, q))
    out = {}
    for iid, rows in by_item.items():
        priced = sorted((u, q) for u, q in rows if u is not None)
        st = {"n_auctions": len(rows), "quantity": sum(q for _, q in rows),
              "min_unit": None, "p10_unit": None, "median_unit": None, "market_unit": None}
        if priced:
            st["min_unit"] = priced[0][0]
            st["p10_unit"] = _weighted_quantile(priced, 0.10)
            st["median_unit"] = _weighted_quantile(priced, 0.50)
            # mean of the cheapest 15% of units (at least one unit)
            want = max(1, round(0.15 * sum(q for _, q in priced)))
            tot = cnt = 0
            for u, q in priced:
                take = min(q, want - cnt)
                tot += u * take
                cnt += take
                if cnt >= want:
                    break
            st["market_unit"] = tot / cnt
        out[iid] = st
    return out


def vanished(prev: dict[int, tuple], cur_ids: dict[int, int]) -> dict[int, dict]:
    """prev: auction_id -> (item_id, qty, unit, time_left); cur_ids: auction_id -> qty now.
    Returns per-item vanished counts. Partially bought commodity stacks count as sold units."""
    out: dict[int, dict] = collections.defaultdict(lambda: {"gone_auctions": 0, "gone_quantity": 0,
                                                            "gone_not_short_quantity": 0, "gone_value": 0.0})
    for aid, (iid, q, unit, tl) in prev.items():
        now_q = cur_ids.get(aid)
        if now_q is None:
            d = out[iid]
            d["gone_auctions"] += 1
            d["gone_quantity"] += q
            if tl != "SHORT":
                d["gone_not_short_quantity"] += q
                d["gone_value"] += (unit or 0) * q
        elif now_q < q:
            d = out[iid]
            d["gone_quantity"] += q - now_q
            d["gone_not_short_quantity"] += q - now_q
            d["gone_value"] += (unit or 0) * (q - now_q)
    return out


def variant_stats(full: list[tuple]) -> dict[tuple[int, str], dict]:
    """{(item, variant): item_stats' figures} for the items with listings of two or more variants (an item with one
    has its own price already). full: realmsales.parse_auctions' rows"""
    seen: dict[int, set] = collections.defaultdict(set)
    for r in full:
        seen[r[1]].add(r[5])
    rows = [(aid, (iid, v), q, u, tl) for aid, iid, q, u, tl, v in full if len(seen[iid]) > 1]
    return item_stats(rows)


# An empty or cut-short answer is no snapshot: everything missing from it would count as sold. Short: empty where the
# last one had listings, or under SHORT_SHARE of SHORT_MIN or more. A market can really empty out, so SHORT_CONFIRM
# answers in a row (each with a new Last-Modified) of about the same size are taken as true.
SHORT_SHARE = 0.5
SHORT_MIN = 20          # under this many listings before, only an empty answer is doubted
SHORT_CONFIRM = 3
SHORT_AGREE = 0.25      # "about the same size": within this share, or 5 listings


def doubt(con: sqlite3.Connection, house_id: int, kind: str, last_mod: int, n: int) -> tuple[str | None, bool]:
    """(why this answer of n auctions isn't taken, or None; True when it is taken only because others agreed)"""
    before = con.execute("SELECT COUNT(*) FROM ah_last_listings WHERE house_id=? AND kind=?", (house_id, kind)).fetchone()[0]
    row = con.execute("SELECT last_modified, n_auctions, streak FROM ah_short_answers WHERE house_id=? AND kind=?",
                      (house_id, kind)).fetchone()
    con.execute("DELETE FROM ah_short_answers WHERE house_id=? AND kind=?", (house_id, kind))
    if not (before and (n == 0 or (before >= SHORT_MIN and n < before * SHORT_SHARE))):
        return None, False
    if row and row[0] == last_mod:
        streak = row[2]
    elif row and abs(n - row[1]) <= max(SHORT_AGREE * max(n, row[1]), 5):
        streak = row[2] + 1
    else:
        streak = 1
    if streak >= SHORT_CONFIRM:
        return None, True
    con.execute("INSERT INTO ah_short_answers VALUES (?,?,?,?,?)", (house_id, kind, last_mod, n, streak))
    return f"skipped: {n} auctions where there were {before} (the last listings kept)", False


def snapshot_house(con: sqlite3.Connection, client: Client, run_id: int, raw_dir: Path,
                   house_id: int = 114, ruleset: int = 2, namespace: str = "dynamic-forever-us") -> dict:
    result = {}
    for kind, suffix in (("items", ""), ("commodities", "/commodities")):
        status, body, headers = client.get(f"/data/wow/ruleset/{ruleset}/auctions/{house_id}{suffix}", namespace)
        if status != 200:
            result[kind] = f"HTTP {status}"
            continue
        lm_hdr = headers.get("Last-Modified") or headers.get("last-modified")
        last_mod = int(email.utils.parsedate_to_datetime(lm_hdr).timestamp()) if lm_hdr else int(time.time())
        if con.execute("SELECT 1 FROM ah_snapshots WHERE house_id=? AND kind=? AND last_modified=?",
                       (house_id, kind, last_mod)).fetchone():
            result[kind] = "unchanged"
            continue
        try:
            auctions = json.loads(body).get("auctions") or []
            full = realmsales.parse_auctions(kind, auctions)      # + the variant (bonus lists), for the realm sales
        except (ValueError, KeyError, TypeError, AttributeError):   # (cut off on the way)
            result[kind] = "skipped: the answer couldn't be read (the last listings kept)"
            continue
        # an auction listed twice in one snapshot (the API did it on 2026-11-22 and 11-25: the listings' unique key
        # failed and the whole hourly run with it): the first kept
        seen = set()
        full = [r for r in full if not (r[0] in seen or seen.add(r[0]))]
        skipped, confirmed = doubt(con, house_id, kind, last_mod, len(full))
        if skipped:   # (no raw dump either: realmsales.backfill would read it as a snapshot)
            result[kind] = skipped
            continue
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path = raw_dir / f"house{house_id}_{kind}_{last_mod}.json.gz"
        raw_path.write_bytes(gzip.compress(body))
        listings = [r[:5] for r in full]
        stats = item_stats(listings)
        prev = {aid: (iid, q, u, tl) for aid, iid, q, u, tl in con.execute(
            "SELECT auction_id, item_id, quantity, unit_price, time_left FROM ah_last_listings WHERE house_id=? AND kind=?",
            (house_id, kind))}
        if confirmed:   # (hours went unrecorded: what vanished in them wasn't seen to sell)
            prev = {}
        gone = vanished(prev, {aid: q for aid, _i, q, _u, _t in listings}) if prev else {}
        prev_ts = con.execute("SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=? AND kind=?", (house_id, kind)).fetchone()[0]
        cur = con.execute("INSERT INTO ah_snapshots(house_id, kind, last_modified, fetched_at, n_auctions, raw_path, run_id) "
                          "VALUES (?,?,?,?,?,?,?)", (house_id, kind, last_mod, int(time.time()), len(auctions), str(raw_path), run_id))
        sid = cur.lastrowid
        # sold / cancelled / ran out per item (wowgold.realmsales), against the listings kept from the last snapshot
        realmsales.snapshot_step(con, house_id, kind, sid, None if confirmed else prev_ts, last_mod, full)
        rows = []
        for iid in set(stats) | set(gone):
            s = stats.get(iid, {"n_auctions": 0, "quantity": 0, "min_unit": None, "p10_unit": None, "median_unit": None, "market_unit": None})
            g = gone.get(iid, {}) if prev else {}
            rows.append((sid, iid, s["n_auctions"], s["quantity"], s["min_unit"], s["p10_unit"], s["median_unit"], s["market_unit"],
                         g.get("gone_auctions") if prev else None, g.get("gone_quantity") if prev else None,
                         g.get("gone_not_short_quantity") if prev else None, g.get("gone_value") if prev else None))
        con.executemany("INSERT INTO ah_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        if kind == "items":   # (each version's own prices: variant_stats)
            con.executemany("INSERT INTO ah_variant_stats VALUES (?,?,?,?,?,?,?)",
                            [(sid, iid, v, s["n_auctions"], s["quantity"], s["min_unit"], s["market_unit"])
                             for (iid, v), s in variant_stats(full).items()])
        con.execute("DELETE FROM ah_last_listings WHERE house_id=? AND kind=?", (house_id, kind))
        con.executemany("INSERT INTO ah_last_listings VALUES (?,?,?,?,?,?,?)",
                        [(house_id, kind, aid, iid, q, u, tl) for aid, iid, q, u, tl in listings])
        result[kind] = f"{len(auctions)} auctions, {len(stats)} items, diff vs previous: {'yes' if prev else 'first snapshot'}"
    return result


# Blizzard Developer API Terms of Use: "You must implement a maximum 30-day TTL (time-to-live) policy for all Data
# obtained through our APIs." Auction snapshots and their stats go after API_TTL_DAYS; item metadata is refetched
# after ITEM_REFRESH_DAYS and dropped at API_TTL_DAYS if it couldn't be (refetched as new the next run).
API_TTL_DAYS = 30         # the terms' limit, for anything that keeps API data (weekly reports, raw dumps)
DB_TTL_DAYS = 23          # the database: + 7 days of daily backups = never more than 30 days in any copy (2026-11-15 review)
ITEM_REFRESH_DAYS = 20


def houses(client: Client, ruleset: int = 2, namespace: str = "dynamic-forever-us") -> list[dict]:
    """[{id, name}] of a ruleset's auction houses ("Horde Auction House" ...: Forever lists 5 per faction for Normal)."""
    status, body, _ = client.get(f"/data/wow/ruleset/{ruleset}/auctions/index", namespace)   # (no "/index": 404)
    if status != 200:
        return []
    out = []
    for h in json.loads(body).get("auctions") or []:
        name = h.get("name")
        out.append({"id": int(h["id"]), "name": name.get("en_US") if isinstance(name, dict) else name})
    return out


DETECT_MIN = 5            # matches the best house needs...
DETECT_LEAD = 1.5         # ...and this many times the next one's (2026-11-15, real data: 114 scored 851, the next 436)


def detect_house(con: sqlite3.Connection, client: Client, faction: str | None = None, ruleset: int = 2,
                 namespace: str = "dynamic-forever-us", recent_days: int = 3) -> dict:
    """Which auction house is yours: the one whose listings match what your game saw. Scores each candidate (your
    faction's houses, plus neutral) by your own auctions in it (same item, quantity and unit buyout) and the cheapest
    prices Goldfang saw at the AH in the last `recent_days` (within 3% of its cheapest). One download per candidate,
    nothing stored (the API terms' 30-day limit). Returns {house, score, scores, reason}; house None if unclear."""
    word = {"H": "Horde", "A": "Alliance"}.get(faction or "")
    cands = [h for h in houses(client, ruleset, namespace) if not word or word in (h["name"] or "") or "Blackwater" in (h["name"] or "")]
    since = int(time.time()) - recent_days * 86400
    live = dict(con.execute("SELECT item_id, price FROM addon_live WHERE t >= ? AND ruleset = 'Normal' GROUP BY item_id "
                            "HAVING t = MAX(t)", (since,)))   # (another ruleset's AH is another house: pipeline.resolve_ruleset_houses)
    mine = {(int(i), int(q), int(b)) for i, q, b in con.execute(
        "SELECT item_id, quantity, buyout FROM addon_auctions WHERE status != 'sold' AND buyout > 0")}
    if not live and not mine:
        return {"house": None, "scores": {}, "reason": "no AH visits recorded yet: open the auction house in game, then run again"}
    scores = {}
    for h in cands:
        cheapest, seen = {}, set()
        for kind, suffix in (("items", ""), ("commodities", "/commodities")):
            status, body, _ = client.get(f"/data/wow/ruleset/{ruleset}/auctions/{h['id']}{suffix}", namespace)
            if status != 200:
                continue
            for aid, iid, q, unit, _tl in _unit_listings(kind, json.loads(body).get("auctions") or []):
                if not unit:
                    continue
                if iid not in cheapest or unit < cheapest[iid]:
                    cheapest[iid] = unit
                seen.add((iid, q, int(round(unit * q))))     # an auction's buyout is the total or the unit price
                seen.add((iid, q, int(round(unit))))
        s = sum(1 for i, p in live.items() if cheapest.get(i) and abs(cheapest[i] - p) <= 0.03 * p)
        s += 5 * sum(1 for m in mine if m in seen)      # your own auction is close to proof
        scores[h["id"]] = s
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    if not ranked or ranked[0][1] < DETECT_MIN or (len(ranked) > 1 and ranked[0][1] < DETECT_LEAD * max(ranked[1][1], 1)):
        return {"house": None, "scores": scores, "reason": "no clear match yet: visit the AH again so Goldfang sees more prices"}
    return {"house": ranked[0][0], "score": ranked[0][1], "scores": scores, "reason": "matched your AH visits"}


def prune_api_data(con: sqlite3.Connection, now: int | None = None, ttl_days: int = DB_TTL_DAYS) -> dict:
    """Delete Battle.net API data older than ttl_days. Returns {snapshots, stats, items} deleted."""
    cutoff = int(now or time.time()) - ttl_days * 86400
    old = [r[0] for r in con.execute("SELECT snapshot_id FROM ah_snapshots WHERE fetched_at < ?", (cutoff,))]
    stats = 0
    for i in range(0, len(old), 500):
        chunk = old[i:i + 500]
        q = ",".join("?" * len(chunk))
        stats += con.execute(f"DELETE FROM ah_item_stats WHERE snapshot_id IN ({q})", chunk).rowcount
        con.execute(f"DELETE FROM ah_item_fates WHERE snapshot_id IN ({q})", chunk)       # realm sales (realmsales)
        con.execute(f"DELETE FROM ah_variant_stats WHERE snapshot_id IN ({q})", chunk)    # each version's (variant_stats)
        con.execute(f"DELETE FROM ah_fate_snapshots WHERE snapshot_id IN ({q})", chunk)
        con.execute(f"DELETE FROM ah_snapshots WHERE snapshot_id IN ({q})", chunk)
    # (0: from the files the companion ships, wowgold.itemfacts, not from the API)
    items = con.execute("DELETE FROM items WHERE status=200 AND fetched_at > 0 AND fetched_at < ?", (cutoff,)).rowcount
    # the last listings of a house no longer fetched (its newest snapshot is gone): kept forever otherwise
    listings = con.execute("DELETE FROM ah_last_listings WHERE house_id NOT IN (SELECT DISTINCT house_id FROM ah_snapshots)").rowcount
    con.execute("DELETE FROM ah_last_bounds WHERE house_id NOT IN (SELECT DISTINCT house_id FROM ah_snapshots)")
    return {"snapshots": len(old), "stats": stats, "items": items, "listings": listings}


def prune_raw(raw_dir: Path, keep_days: int) -> int:
    if not raw_dir.is_dir():
        return 0
    cutoff = time.time() - keep_days * 86400
    n = 0
    for p in raw_dir.glob("house*_*.json.gz"):
        if p.stat().st_mtime < cutoff:
            p.unlink()
            n += 1
    return n


# ----------------------------------------------------------------------------- item metadata


def _fetch_item(client: Client, iid: int, namespace: str):
    try:
        status, body, _ = client.get(f"/data/wow/item/{iid}", namespace)
    except Exception:  # noqa: BLE001  (one item's trouble: asked again next run, not the run's end; 2026-11-29)
        return iid, -1, None
    if status != 200:
        return iid, status, None
    return iid, status, json.loads(body)


def _name(v):
    return v.get("en_US") if isinstance(v, dict) and "en_US" in v else v


def update_items(con: sqlite3.Connection, client: Client, max_new: int = 3000,
                 namespace: str = "static-forever-us", refetch_404_days: int = 7) -> dict:
    """Fetch metadata for items seen in auctions / TSM data that we don't have yet, or fetched ITEM_REFRESH_DAYS+ ago
    (the API terms' 30-day limit: refreshed before prune_api_data drops it). The oldest go first."""
    now = int(time.time())
    known = {r[0] for r in con.execute(
        "SELECT item_id FROM items WHERE (status=200 AND fetched_at > ?) OR (status!=200 AND fetched_at > ?)",
        (now - ITEM_REFRESH_DAYS * 86400, now - refetch_404_days * 86400))}
    age = dict(con.execute("SELECT item_id, fetched_at FROM items"))
    wanted = {r[0] for r in con.execute("SELECT DISTINCT item_id FROM ah_item_stats")}
    for (item,) in con.execute("SELECT DISTINCT item FROM apphelper_values"):
        if item.startswith("i:") and item[2:].split(":")[0].isdigit():
            wanted.add(int(item[2:].split(":")[0]))
    todo = sorted(wanted - known, key=lambda i: (age.get(i, -1), i))[:max_new]   # new ones, then the stalest
    ok = missing = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for iid, status, d in pool.map(lambda i: _fetch_item(client, i, namespace), todo):
            if status == -1:
                continue
            if d is None:
                con.execute("INSERT OR REPLACE INTO items(item_id, status, fetched_at) VALUES (?,?,?)", (iid, status, int(time.time())))
                missing += 1
                continue
            ic, isc = d.get("item_class") or {}, d.get("item_subclass") or {}
            con.execute("INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                iid, _name(d.get("name")), (d.get("quality") or {}).get("type"), _name(ic.get("name")), _name(isc.get("name")),
                ic.get("id"), isc.get("id"), d.get("level"), d.get("required_level"), d.get("max_count"),
                int(bool(d.get("is_equippable"))), int(bool(d.get("is_stackable"))), d.get("purchase_price"), d.get("sell_price"),
                status, int(time.time())))
            ok += 1
    return {"requested": len(todo), "fetched": ok, "not_found": missing, "remaining": max(0, len(wanted - known) - len(todo))}
