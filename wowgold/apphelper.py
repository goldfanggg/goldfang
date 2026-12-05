"""Decoder for TSM AppHelper's AppData.lua (written by the TSM Desktop app).

Each line of AppData.lua looks like:

    select(2, ...).LoadData("TAG","REALM",[[return {downloadTime=N,fields={...},data={{...},...}}]]) --<TAG,REALM,N[,extra]>

* itemString column: decimal item id ("25") or a TSM item string ("i:285282::i1").
* every other column: an integer encoded in base 32 (digits 0-9A-V), e.g. "7Q" = 250.
  Prices are copper; DBRegionSaleRate / DBRegionSoldPerDay are stored x1000.

Read-only: never writes to the AppHelper folder.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .luasv import parse_value

_LINE_RE = re.compile(
    r'^select\(2, \.\.\.\)\.LoadData\("(?P<tag>[^"]+)","(?P<realm>[^"]+)",'
    r"\[\[return (?P<body>.*)\]\]\)\s*--<(?P<trailer>[^>]*)>\s*$"
)

# AppData field name -> TSM price source name (from TSM 4.15.6 AuctionDBConfig.lua).
FIELD_TO_SOURCE = {
    "marketValue": "DBMarket",
    "minBuyout": "DBMinBuyout",
    "marketValueRecent": "DBRecent",
    "historical": "DBHistorical",
    "numAuctions": "DBNumAuctions",
    "regionMarketValue": "DBRegionMarketAvg",
    "regionHistorical": "DBRegionHistorical",
    "regionSale": "DBRegionSaleAvg",
    "regionSalePercent": "DBRegionSaleRate",
    "regionSoldPerDay": "DBRegionSoldPerDay",
}
# Sources TSM divides by 1000 before use.
SCALED_BY_1000 = {"regionSalePercent", "regionSoldPerDay"}


@dataclass
class Block:
    tag: str
    realm: str  # e.g. "Forever-US" (region) or "Normal-Horde" (realm/AH)
    download_time: int
    fields: list[str]
    rows: dict[str, dict[str, int]]  # itemString -> {field: raw int}
    extra: dict[str, str] = field(default_factory=dict)


def normalize_item_string(raw: str) -> str:
    return f"i:{raw}" if raw.isdigit() else raw


def decode_line(line: str) -> Block | None:
    m = _LINE_RE.match(line.rstrip("\r\n"))
    if not m:
        return None
    t = parse_value(m["body"], barewords=True, raw_numbers=True)
    dl = int(t.get("downloadTime", 0))
    extra = {k: v for k, v in t.items() if k not in ("downloadTime", "fields", "data")}
    fields = t.get("fields") or []
    rows: dict[str, dict[str, int]] = {}
    data = t.get("data")
    if isinstance(data, list):
        for row in data:
            item = normalize_item_string(row[0])
            rows[item] = {f: int(v, 32) for f, v in zip(fields[1:], row[1:])}
    return Block(m["tag"], m["realm"], dl, list(fields), rows, extra)


def load_appdata(path: str | Path) -> list[Block]:
    blocks = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                b = decode_line(line)
                if b is not None:
                    blocks.append(b)
    return blocks


def price_sources(blocks: list[Block], realm: str, region: str) -> dict[str, dict[str, float]]:
    """Return {TSMSourceName: {itemString: value}} for one AH realm key + region key.

    Values are copper for price sources, plain numbers for SaleRate/SoldPerDay.
    """
    out: dict[str, dict[str, float]] = {}
    for b in blocks:
        if b.realm not in (realm, region) or not b.tag.startswith("AUCTIONDB_"):
            continue
        for item, vals in b.rows.items():
            for f, v in vals.items():
                src = FIELD_TO_SOURCE.get(f)
                if src is None:
                    continue
                out.setdefault(src, {})[item] = v / 1000 if f in SCALED_BY_1000 else v
    return out
