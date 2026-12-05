"""Probe the Battle.net Game Data API for WoW Forever auction data.

Reads credentials from environment variables (never pass them on the command line):
    BLIZZARD_CLIENT_ID, BLIZZARD_CLIENT_SECRET

Prints status codes and small summaries only. The token and secret are never printed.
Saves the auction-house index JSON to work/api/ for inspection.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://us.api.blizzard.com"
OUT = Path(__file__).resolve().parent.parent / "work" / "api"


def get_token(cid: str, secret: str) -> str:
    req = urllib.request.Request(
        "https://oauth.battle.net/token",
        data=b"grant_type=client_credentials",
        headers={"Authorization": "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode(),
                 "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["access_token"]


def get(token: str, path: str, namespace: str):
    url = f"{API}{path}?{urllib.parse.urlencode({'namespace': namespace, 'locale': 'en_US'})}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main() -> int:
    cid, secret = os.environ.get("BLIZZARD_CLIENT_ID"), os.environ.get("BLIZZARD_CLIENT_SECRET")
    if not cid or not secret:
        print("Set BLIZZARD_CLIENT_ID and BLIZZARD_CLIENT_SECRET first (see docs/developer.md).")
        return 2
    try:
        token = get_token(cid, secret)
    except urllib.error.HTTPError as e:
        print(f"token request failed: HTTP {e.code} (check the client ID/secret)")
        return 1
    print("token: OK")
    OUT.mkdir(parents=True, exist_ok=True)

    checks = [
        ("control: classic1x connected realms", "/data/wow/connected-realm/index", "dynamic-classic1x-us"),
        ("forever ruleset index", "/data/wow/ruleset/index", "dynamic-forever-us"),
        ("forever ruleset 2 (Normal)", "/data/wow/ruleset/2", "dynamic-forever-us"),
        ("forever auctions index, ruleset 2", "/data/wow/ruleset/2/auctions/", "dynamic-forever-us"),
        ("forever auctions index, no trailing slash", "/data/wow/ruleset/2/auctions", "dynamic-forever-us"),
        ("forever connected-realm index", "/data/wow/connected-realm/index", "dynamic-forever-us"),
        ("forever static item 2589 (Linen Cloth)", "/data/wow/item/2589", "static-forever-us"),
    ]
    houses = None
    for label, path, ns in checks:
        status, body = get(token, path, ns)
        snippet = ""
        try:
            data = json.loads(body) if body else None
        except ValueError:
            data = None
        if status == 200 and isinstance(data, dict):
            keys = [k for k in data if k != "_links"]
            snippet = f"keys={keys[:6]}"
            if path.startswith("/data/wow/ruleset/2/auctions"):
                houses = data
                (OUT / "forever_ruleset2_auctions_index.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
            if path == "/data/wow/ruleset/index":
                (OUT / "forever_ruleset_index.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"[{status}] {label}: {path} ns={ns} {snippet}")

    if houses:
        print("\nAuction houses listed:")
        for h in houses.get("auctions", houses.get("auction_houses", [])):
            name = h.get("name")
            if isinstance(name, dict):
                name = name.get("en_US")
            print(f"  id={h.get('id')} name={name!r}")
        print(f"(full index saved to {OUT / 'forever_ruleset2_auctions_index.json'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
