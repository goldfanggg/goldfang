"""Parser for WoW SavedVariables files and TSM AppHelper data blobs.

SavedVariables are a small subset of Lua: top-level `NAME = <value>` assignments,
where values are tables, strings, numbers, booleans or nil. TSM's AppHelper blobs
are similar but use bare identifier keys (`downloadTime=...`) and bare base-32
tokens (`7Q`) as values, so the parser optionally accepts barewords as strings.

Read-only: this module never writes anything.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+|--\[\[.*?\]\]|--[^\n]*)
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<lstr>\[(?P<eq>=*)\[.*?\](?P=eq)\])
  | (?P<nonfinite>(?:-(?:inf|nan)(?:\(ind\))?|nan\(ind\)|-?1\.\#(?:INF|IND|QNAN|SNAN))(?![A-Za-z_0-9.]))
  | (?P<num>-?(?:0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(?![A-Za-z_0-9.]))
  | (?P<word>[A-Za-z_0-9][A-Za-z_0-9#.]*)
  | (?P<punct>[{}\[\]=,;])
    """,
    re.VERBOSE | re.DOTALL,
)

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "\n": "\n", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


class LuaParseError(ValueError):
    pass


MAX_DEPTH = 200                          # tables inside tables (saved data nests a handful)
_LONG_OPEN = re.compile(r"=*\[")         # after a "[": a long string's opening


def _unescape(body: str) -> str:
    if "\\" not in body:
        return body
    out = []
    i = 0
    n = len(body)
    while i < n:
        c = body[i]
        if c != "\\":
            out.append(c)
            i += 1
            continue
        i += 1
        e = body[i]
        if e.isdigit():
            j = i
            while j < n and j - i < 3 and body[j].isdigit():
                j += 1
            out.append(chr(int(body[i:j])))
            i = j
        else:
            out.append(_ESCAPES.get(e, e))
            i += 1
    return "".join(out)


class _Parser:
    def __init__(self, text: str, barewords: bool, raw_numbers: bool = False):
        self.tokens = self._tokenize(text)
        self.pos = 0
        self.barewords = barewords
        self.raw_numbers = raw_numbers
        self.depth = 0

    @staticmethod
    def _tokenize(text: str) -> list[tuple[str, str]]:
        toks = []
        pos = 0
        n = len(text)
        match = _TOKEN_RE.match
        while pos < n:
            m = match(text, pos)
            if not m:
                raise LuaParseError(f"unexpected character {text[pos]!r} at offset {pos}")
            pos = m.end()
            kind = m.lastgroup
            # an opening with no end is refused at once: tried again at each later one, it took quadratic time
            v = m.group()
            if (v == "[" and _LONG_OPEN.match(text, pos)) or (v.startswith("--[[") and not v.endswith("]]")):
                raise LuaParseError(f"unterminated long bracket at offset {m.start()}")
            if kind == "ws":
                continue
            if kind == "eq":
                kind = "lstr"
            toks.append((kind, m.group(kind)))
        return toks

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def next(self) -> tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise LuaParseError("unexpected end of input")
        self.pos += 1
        return tok

    def expect(self, val: str) -> None:
        kind, v = self.next()
        if v != val:
            raise LuaParseError(f"expected {val!r}, got {v!r} at token {self.pos}")

    def value(self) -> Any:
        kind, v = self.next()
        if kind == "str":
            return _unescape(v[1:-1])
        if kind == "lstr":
            eq = len(v) - len(v.lstrip("[").lstrip("=")) - 1
            body = v[2 + eq : -(2 + eq)]
            return body[1:] if body.startswith("\n") else body
        if kind == "num":
            if self.raw_numbers:
                return v
            if v.lower().lstrip("-").startswith("0x"):
                return int(v, 16)
            if re.fullmatch(r"-?\d+", v):
                return int(v)
            return float(v)
        if kind == "nonfinite":   # (inf and not-a-number, as the game writes them: no value)
            return None
        if kind == "word":
            if v in ("inf", "nan") and not self.barewords:
                return None
            if v == "true":
                return True
            if v == "false":
                return False
            if v == "nil":
                return None
            if self.barewords:
                return v
            raise LuaParseError(f"unexpected bareword {v!r}")
        if v == "{":
            self.depth += 1
            if self.depth > MAX_DEPTH:
                raise LuaParseError(f"tables nested over {MAX_DEPTH} deep")
            t = self.table()
            self.depth -= 1
            return t
        raise LuaParseError(f"unexpected token {v!r}")

    def table(self) -> dict | list:
        result: dict[Any, Any] = {}
        idx = 1
        while True:
            tok = self.peek()
            if tok is None:
                raise LuaParseError("unterminated table")
            if tok[1] == "}":
                self.pos += 1
                break
            if tok[1] == "[" and tok[0] == "punct":
                self.pos += 1
                key = self.value()
                self.expect("]")
                self.expect("=")
                result[key] = self.value()
            elif (
                tok[0] == "word"
                and self.pos + 1 < len(self.tokens)
                and self.tokens[self.pos + 1][1] == "="
            ):
                self.pos += 2
                result[tok[1]] = self.value()
            else:
                result[idx] = self.value()
                idx += 1
            sep = self.peek()
            if sep and sep[1] in (",", ";"):
                self.pos += 1
        # Pure 1..n arrays become Python lists for convenience.
        if result and all(isinstance(k, int) for k in result) and set(result) == set(range(1, len(result) + 1)):
            return [result[i] for i in range(1, len(result) + 1)]
        return result

    def assignments(self) -> dict[str, Any]:
        out = {}
        while self.peek() is not None:
            kind, name = self.next()
            if kind != "word":
                raise LuaParseError(f"expected variable name, got {name!r}")
            self.expect("=")
            out[name] = self.value()
        return out


def parse_value(text: str, barewords: bool = False, raw_numbers: bool = False) -> Any:
    """Parse a single Lua value (e.g. a table literal).

    barewords: accept unquoted identifiers/tokens as strings (TSM AppHelper blobs).
    raw_numbers: return numeric literals as their source text (callers decode them,
    e.g. TSM's base-32 price fields that may look like decimal digits).
    """
    p = _Parser(text, barewords, raw_numbers)
    v = p.value()
    if p.peek() is not None:
        raise LuaParseError(f"trailing tokens after value: {p.peek()}")
    return v


def parse_savedvariables(text: str) -> dict[str, Any]:
    """Parse a SavedVariables file body into {global_name: value}."""
    return _Parser(text, barewords=False).assignments()


def load_savedvariables(path: str | Path) -> dict[str, Any]:
    raw = Path(path).read_bytes()
    return parse_savedvariables(raw.decode("utf-8", errors="replace"))
