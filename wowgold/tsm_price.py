"""TSM custom price string tokenizer, parser and offline evaluator.

Reads the custom price strings in your TradeSkillMaster settings, when it's installed, and evaluates them the way
that addon does (checked against its 4.15.6 Forever build):

* strings are lower-cased; identifiers are [a-z]+ only (anything else is a token error);
* an unknown source name makes the whole string invalid;
* a missing value is INVALID; arithmetic and comparisons involving INVALID yield INVALID;
* min/max/avg skip INVALID args (INVALID only if all are); first() returns the first valid arg;
* `a % b` means a/100*b; operator priority: + - (1), * / % (2), ^ (3);
* `source(i:123)` / `source(baseitem)` evaluate a source for another item;
* check(a, b[, c]) == ifgt(a, 0, b, c).

The evaluator is three-valued so it can run offline without a game client: besides
real numbers it uses ANY (definitely valid, value unknown offline) and MAYBE (may or
may not be valid, e.g. Crafting cost) alongside INVALID.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Callable

FUNCTIONS = {
    "check": (2, 3), "iflte": (3, 4), "iflt": (3, 4), "ifgte": (3, 4), "ifgt": (3, 4), "ifeq": (3, 4),
    "round": (1, 2), "roundup": (1, 2), "rounddown": (1, 2),
    "min": (1, math.inf), "max": (1, math.inf), "avg": (1, math.inf), "first": (1, math.inf),
    "convert": (1, 2),
}
COMPARISON_FUNCS = {"iflte", "iflt", "ifgte", "ifgt", "ifeq"}


class _Sentinel:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


INVALID = _Sentinel("INVALID")
ANY = _Sentinel("ANY")      # valid, value unknown offline
MAYBE = _Sentinel("MAYBE")  # might be INVALID, might be valid


class PriceStringError(ValueError):
    pass


# ----------------------------------------------------------------------------- tokenizer

_COLOR_RE = re.compile(r"\|c[0-9a-f]{8}|\|r")
_MONEY_RE = re.compile(r"(\d+)g(?:\s*(\d+)s)?(?:\s*(\d+)c)?|(\d+)s(?:\s*(\d+)c)?|(\d+)c")
_NUM_RE = re.compile(r"[0-9.]+(?:e-?\d+)?")
_WORD_END = re.compile(r"[\n \t/.\-,()+^*%|]")


@dataclass
class Tok:
    kind: str  # num, money, ident, func, op, neg, lparen, rparen, comma, unknown
    text: str
    value: float | None = None


def _money_value(m: re.Match) -> int:
    g, s1, c1, s2, c2, c3 = m.groups()
    if g is not None:
        return int(g) * 10000 + int(s1 or 0) * 100 + int(c1 or 0)
    if s2 is not None:
        return int(s2) * 100 + int(c2 or 0)
    return int(c3)


def tokenize(text: str) -> list[Tok]:
    text = _COLOR_RE.sub("", text.lower())
    toks: list[Tok] = []
    pos, n = 0, len(text)
    while pos < n:
        ch = text[pos]
        if ch in " \t\n":
            pos += 1
            continue
        if ch == "-" and (not toks or toks[-1].kind in ("comma", "lparen", "op", "neg")):
            toks.append(Tok("neg", ch))
            pos += 1
            continue
        if ch == "." or ch.isdigit():
            m = _MONEY_RE.match(text, pos)
            nm = _NUM_RE.match(text, pos)
            if m and m.end() >= nm.end() and text[nm.end():nm.end() + 1] in ("g", "s", "c"):
                toks.append(Tok("money", m.group(0), _money_value(m)))
                pos = m.end()
                continue
            s = nm.group(0)
            try:
                toks.append(Tok("num", s, float(s)))
            except ValueError:
                toks.append(Tok("unknown", s))
            pos = nm.end()
            continue
        if ch == ",":
            toks.append(Tok("comma", ch)); pos += 1; continue
        if ch == "(":
            toks.append(Tok("lparen", ch)); pos += 1; continue
        if ch == ")":
            toks.append(Tok("rparen", ch)); pos += 1; continue
        if ch in "+-*/^%":
            toks.append(Tok("op", ch)); pos += 1; continue
        m = _WORD_END.search(text, pos + 1)
        end = m.start() if m else n
        word = text[pos:end]
        # item string params like i:1234 or i:1234::i1 contain ':' but no word-end chars
        if word == "baseitem" or re.fullmatch(r"[ip]:[0-9:\-i]+", word) or re.fullmatch(r"item:[0-9:\-]+", word):
            toks.append(Tok("item", word))
        elif not re.fullmatch(r"[a-z]+", word):
            toks.append(Tok("unknown", word))
        elif re.match(r"\s*\(", text[end:]):
            toks.append(Tok("func", word))
        else:
            toks.append(Tok("ident", word))
        pos = end
    return toks


# ----------------------------------------------------------------------------- parser

@dataclass
class Node:
    kind: str  # const, source, item, call, binop
    value: object = None
    args: list["Node"] = field(default_factory=list)
    item: str | None = None  # for source(item)


_PRIO = {"+": 1, "-": 1, "*": 2, "/": 2, "%": 2, "^": 3}


class _Parser:
    def __init__(self, toks: list[Tok]):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self, kind=None):
        t = self.peek()
        if t is None or (kind and t.kind != kind):
            raise PriceStringError(f"expected {kind or 'token'}, got {t.text if t else 'end of string'!r}")
        self.i += 1
        return t

    def expr(self, min_prio=1) -> Node:
        left = self.unary()
        while True:
            t = self.peek()
            if t is None or t.kind != "op" or _PRIO[t.text] < min_prio:
                return left
            self.i += 1
            right = self.expr(_PRIO[t.text] + (0 if t.text == "^" else 1))
            left = Node("binop", t.text, [left, right])

    def unary(self) -> Node:
        t = self.peek()
        if t is not None and t.kind == "neg":
            self.i += 1
            return Node("binop", "-", [Node("const", 0.0), self.unary()])
        return self.primary()

    def primary(self) -> Node:
        t = self.take()
        if t.kind in ("num", "money"):
            return Node("const", float(t.value))
        if t.kind == "lparen":
            e = self.expr()
            self.take("rparen")
            return e
        if t.kind == "item":
            return Node("item", t.text)
        if t.kind == "ident":
            return Node("source", t.text)
        if t.kind == "func":
            self.take("lparen")
            args = []
            if self.peek() and self.peek().kind != "rparen":
                args.append(self.expr())
                while self.peek() and self.peek().kind == "comma":
                    self.i += 1
                    args.append(self.expr())
            self.take("rparen")
            if t.text in FUNCTIONS:
                lo, hi = FUNCTIONS[t.text]
                if not lo <= len(args) <= hi:
                    raise PriceStringError(f"{t.text}() takes {lo}-{hi} args, got {len(args)}")
                return Node("call", t.text, args)
            # source(itemParam)
            if len(args) != 1 or args[0].kind != "item":
                raise PriceStringError(f"unknown function {t.text!r} (or source with a non-item argument)")
            return Node("source", t.text, item=args[0].value)
        raise PriceStringError(f"unexpected token {t.text!r}")


def parse(text: str) -> Node:
    toks = tokenize(str(text))
    bad = [t.text for t in toks if t.kind == "unknown"]
    if bad:
        raise PriceStringError(f"invalid token(s): {bad}")
    if not toks:
        raise PriceStringError("empty price string")
    p = _Parser(toks)
    node = p.expr()
    if p.peek() is not None:
        raise PriceStringError(f"unexpected trailing token {p.peek().text!r}")
    return node


def referenced_sources(node: Node) -> set[str]:
    out = set()
    stack = [node]
    while stack:
        n = stack.pop()
        if n.kind == "source":
            out.add(n.value)
        if n.kind == "call" and n.value == "convert" and n.args and n.args[0].kind == "source":
            out.add(n.args[0].value)
        stack.extend(n.args)
    return out


# ----------------------------------------------------------------------------- evaluator

def _is_num(v):
    return isinstance(v, float)


def _combine(a, b):
    """Result when we can't tell which of two outcomes happens."""
    if _is_num(a) and _is_num(b) and a == b:
        return a
    if a is INVALID and b is INVALID:
        return INVALID
    if a in (INVALID, MAYBE) or b in (INVALID, MAYBE):
        return MAYBE
    return ANY


def _arith(op, a, b):
    if a is INVALID or b is INVALID:
        return INVALID
    if a is MAYBE or b is MAYBE:
        return MAYBE
    if a is ANY or b is ANY:
        return ANY
    try:
        if op == "+": return a + b
        if op == "-": return a - b
        if op == "*": return a * b
        if op == "/": return a / b if b != 0 else INVALID
        if op == "%": return a / 100 * b
        if op == "^": return float(a ** b)
    except (OverflowError, ZeroDivisionError, ValueError):
        return INVALID
    raise AssertionError(op)


SourceFn = Callable[[str, str], object]  # (source_name, itemString) -> float|INVALID|ANY|MAYBE


class Evaluator:
    def __init__(self, source_fn: SourceFn, custom_sources: dict[str, str] | None = None):
        self.source_fn = source_fn
        self.custom = {k.lower(): v for k, v in (custom_sources or {}).items()}
        self._parsed: dict[str, Node | PriceStringError] = {}
        self._stack: list[tuple[str, str]] = []

    def parsed(self, text: str) -> Node:
        r = self._parsed.get(text)
        if r is None:
            try:
                r = parse(text)
            except PriceStringError as e:
                r = e
            self._parsed[text] = r
        if isinstance(r, PriceStringError):
            raise r
        return r

    def evaluate(self, text: str, item: str):
        try:
            return self._eval(self.parsed(text), item)
        except PriceStringError:
            return INVALID

    def source(self, name: str, item: str):
        if name in self.custom:
            key = (name, item)
            if key in self._stack:
                return INVALID  # TSM rejects circular custom sources
            self._stack.append(key)
            try:
                return self.evaluate(self.custom[name], item)
            finally:
                self._stack.pop()
        return self.source_fn(name, item)

    def _eval(self, n: Node, item: str):
        k = n.kind
        if k == "const":
            return n.value
        if k == "source":
            target = item if n.item in (None, "baseitem") else _norm_item(n.item)
            return self.source(n.value, target)
        if k == "item":
            return INVALID
        if k == "binop":
            return _arith(n.value, self._eval(n.args[0], item), self._eval(n.args[1], item))
        f, args = n.value, n.args
        if f in ("min", "max"):
            vals = [self._eval(a, item) for a in args]
            nums = [v for v in vals if _is_num(v)]
            fuzzy = [v for v in vals if v in (ANY, MAYBE)]
            if not nums and not fuzzy:
                return INVALID
            if not fuzzy:
                return min(nums) if f == "min" else max(nums)
            return ANY if (nums or ANY in fuzzy) else MAYBE
        if f == "avg":
            vals = [self._eval(a, item) for a in args]
            nums = [v for v in vals if _is_num(v)]
            fuzzy = [v for v in vals if v in (ANY, MAYBE)]
            if not nums and not fuzzy:
                return INVALID
            if not fuzzy:
                return sum(nums) / len(nums)
            return ANY if (nums or ANY in fuzzy) else MAYBE
        if f == "first":
            uncertain = False
            for a in args:
                v = self._eval(a, item)
                if _is_num(v):
                    return ANY if uncertain else v
                if v is ANY:
                    return ANY
                if v is MAYBE:
                    uncertain = True
            return MAYBE if uncertain else INVALID
        if f in ("round", "roundup", "rounddown"):
            v = self._eval(args[0], item)
            sig = self._eval(args[1], item) if len(args) > 1 else 1.0
            if v is INVALID or sig is INVALID:
                return INVALID
            if not (_is_num(v) and _is_num(sig)):
                return MAYBE if MAYBE in (v, sig) else ANY
            if sig == 0:
                return INVALID
            fn = {"round": lambda x: math.floor(x + 0.5), "roundup": math.ceil, "rounddown": math.floor}[f]
            return float(fn(v / sig) * sig)
        if f == "convert":
            return MAYBE  # depends on TSM's conversion tables (milling/prospecting/transform)
        if f == "check":
            args = [args[0], Node("const", 0.0)] + args[1:]
            f = "ifgt"
        if f in COMPARISON_FUNCS:
            left, right = self._eval(args[0], item), self._eval(args[1], item)
            if left is INVALID or right is INVALID:
                return INVALID
            tv = self._eval(args[2], item)
            fv = self._eval(args[3], item) if len(args) > 3 else INVALID
            if _is_num(left) and _is_num(right):
                ok = {"iflte": left <= right, "iflt": left < right, "ifgte": left >= right,
                      "ifgt": left > right, "ifeq": left == right}[f]
                return tv if ok else fv
            r = _combine(tv, fv)
            if MAYBE in (left, right):
                r = _combine(r, INVALID)
            return r
        raise AssertionError(f)


def _norm_item(s: str) -> str:
    s = s.lower()
    if s.startswith("item:"):
        return "i:" + s.split(":")[1]
    return s
