"""Packed Lua tables (2026-11-21 memory pass): the big generated tables as ~24 rows a string, bucketed by id, read by
Pack.lua's ns.Packed (a lookup finds its row in its bucket). Half the memory of a table slot and a string per row."""
from __future__ import annotations

import re

PER_BUCKET = 24


def lua_str(s, oneline: bool = False) -> str:
    """s as a Lua string literal: backslashes, quotes, line breaks and NULs escaped, every other byte as it is (Lua 5.1
    strings are bytes, so UTF-8 comes back as it went in; JSON's \\uXXXX isn't Lua). oneline: each line break a space
    instead (a packed row, where one ends the row, and the shipped quest data, written that way from the start).
    2026-12-08: the one copy; there were five, one leaving line breaks raw and one writing \\uXXXX. (A NUL is \\000,
    three digits: "\\0" then a digit would read as one escape.)"""
    s = str(s).replace("\\", "\\\\").replace('"', '\\"')
    s = s.replace("\r", " ").replace("\n", " ") if oneline else s.replace("\n", "\\n").replace("\r", "\\r")
    return '"' + s.replace("\0", "\\000") + '"'


def _esc(s: str) -> str:
    """A row inside a Lua string literal: no newline (it ends a row), quotes and backslashes escaped."""
    return lua_str(s, oneline=True)[1:-1]


def _buckets(rows: dict[int, str], per: int) -> str:
    n = max(1, len(rows) // per)
    out: list[list[str]] = [[] for _ in range(n)]
    for i, r in sorted(rows.items()):
        out[int(i) % n].append(f"{int(i)}={_esc(r)}")
    return "{\n" + ",\n".join('"\\n' + "\\n".join(b) + '\\n"' for b in out) + "\n}"


def packed(rows: dict[int, str], per: int = PER_BUCKET, strict: bool = False) -> str:
    """Lua source for ns.Packed({...}) holding these rows ({} when there are none). strict: a row that wouldn't come
    back as it is (a line break in it, which ends a row: _esc makes it a space) is an error, not changed."""
    if not rows:
        return "{}"
    if strict:
        for i, r in rows.items():
            if "\n" in str(r) or "\r" in str(r):
                raise ValueError(f"packed: row {i} has a line break: {str(r)[:60]!r}")
    return "ns.Packed(" + _buckets(rows, per) + ")"


def _field(v) -> str:
    if v is None or v is False:
        return ""
    if v is True:
        return "true"
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            return ""
        if v.is_integer():
            return str(int(v))
        return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) >= 1 else f"{v:.4g}"
    if isinstance(v, int):
        return str(v)
    return str(v).replace("\t", " ")


# text Lua's tonumber would read as a number (C's strtod: hex, exponents, inf, nan, spaces round it)
_NUMBERISH = re.compile(r"^\s*[-+]?(0x[0-9a-f]+|(\d+\.?\d*|\.\d+)(e[-+]?\d+)?|inf(inity)?|nan)\s*$", re.I)


def _comes_back(v, s: str) -> bool:
    """Would Pack.lua's decode of field text s give back v (floats to the 4 places _field keeps)?"""
    if v is None or v is False:
        return s == ""
    if v is True:
        return s == "true"
    if isinstance(v, int):
        return s == str(v)
    if isinstance(v, float):
        if s == "":
            return False
        return abs(float(s) - v) <= max(1e-4, abs(v) * 1e-3)
    if isinstance(v, str):
        return s == v and v not in ("", "true") and not _NUMBERISH.match(v) and not any(c in v for c in "\t\n\r")
    return False


def packed_records(rows: dict[int, dict], per: int = PER_BUCKET) -> str:
    """Lua source for ns.PackedRecords(fields, {...}): rows of small flat records (numbers, text, true), each kept as
    its fields TAB-joined in one order (the commonest first, empty ones at the end left off); in game t[id] gives the
    record back as a table, decoded when first read (2026-11-21: Data.lua's items, ~600 bytes a row as tables).
    Every field is checked to come back as it went in (2026-11-22): text that would read as a number or true, or with a
    tab or line break in it, an empty text, NaN: an error naming the row, not a quietly different value in game."""
    if not rows:
        return "{}"
    count: dict[str, int] = {}
    for r in rows.values():
        for k, v in r.items():
            if isinstance(v, (dict, list, tuple)):
                raise TypeError(f"packed_records: {k} is a {type(v).__name__}")
            count[k] = count.get(k, 0) + 1
    fields = sorted(count, key=lambda k: (-count[k], k))
    out = {}
    for i, r in rows.items():
        vals = [_field(r.get(f)) for f in fields]
        for f, s in zip(fields, vals):
            if not _comes_back(r.get(f), s):
                raise ValueError(f"packed_records: row {i}'s {f} = {r.get(f)!r} would read back in game as {s!r}")
        while vals and vals[-1] == "":
            vals.pop()
        out[int(i)] = "\t".join(vals)
    names = "{ " + ", ".join('"' + _esc(f) + '"' for f in fields) + " }"
    return "ns.PackedRecords(" + names + ", " + _buckets(out, per) + ")"
