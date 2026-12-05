from wowgold.tsm_price import ANY, INVALID, MAYBE, Evaluator, PriceStringError, parse, referenced_sources, tokenize

import pytest

DATA = {"dbmarket": {"i:1": 1000.0}, "dbminbuyout": {"i:1": 800.0, "i:2": 50.0}, "dbregionsalerate": {"i:1": 0.25}}


def src(name, item):
    if name in DATA:
        return DATA[name].get(item, INVALID)
    if name == "crafting":
        return MAYBE
    if name in ("numinventory", "maxstack"):
        return ANY
    return INVALID


def ev(s, item="i:1", custom=None):
    return Evaluator(src, custom).evaluate(s, item)


def test_money_and_percent():
    assert [t.kind for t in tokenize("1g50s + 75%dbmarket")] == ["money", "op", "num", "op", "ident"]
    assert ev("1g50s") == 15000
    assert ev("75%dbmarket") == 750
    assert ev("95% dbmarket - 2c") == 948


def test_precedence_and_negative():
    assert ev("2 + 3 * 4 ^ 2") == 50
    assert ev("-dbmarket + 1") == -999
    assert ev("(2 + 3) * 4") == 20


def test_invalid_propagation_and_first():
    assert ev("dbmarket", "i:2") is INVALID
    assert ev("dbmarket + 1", "i:2") is INVALID
    assert ev("first(dbmarket, dbminbuyout)", "i:2") == 50
    assert ev("min(dbmarket, dbminbuyout)", "i:2") == 50
    assert ev("max(dbmarket, 1c)", "i:2") == 1
    assert ev("avg(dbmarket, dbminbuyout)") == 900


def test_comparisons_and_check():
    assert ev("ifgt(dbmarket, dbminbuyout, 1, 2)") == 1
    assert ev("ifgt(dbminbuyout, dbmarket, 1)") is INVALID  # no false branch
    assert ev("check(dbmarket, 5, 6)") == 5
    assert ev("ifgt(dbmarket, 1, 2, 3)", "i:2") is INVALID


def test_three_valued():
    assert ev("crafting") is MAYBE
    assert ev("first(crafting, 0)") is ANY
    assert ev("max(crafting, dbmarket)") is ANY
    assert ev("numinventory * 2") is ANY
    assert ev("ifgte(maxstack, 50, 1, 2)") is ANY


def test_item_arguments_and_custom_sources():
    assert ev("dbmarket(i:1)", "i:2") == 1000
    assert ev("dbregionsalerate(baseitem)") == 0.25
    assert ev("myval * 2", custom={"MyVal": "dbmarket"}) == 2000
    assert ev("loop", custom={"loop": "loop + 1"}) is INVALID


def test_errors():
    for bad in ["DBMarket_", "min()", "foo(1)", "dbmarket dbmarket", "1g.5"]:
        with pytest.raises(PriceStringError):
            parse(bad)
    assert ev("min()") is INVALID


def test_referenced_sources():
    n = parse("max(first(dbmarket, 0), convert(dbminbuyout), vendorsell(i:5))")
    assert referenced_sources(n) == {"dbmarket", "dbminbuyout", "vendorsell"}
