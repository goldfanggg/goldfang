"""Prices.lua (2026-11-15): every priced item in
Goldfang's own file, so tooltips and maths don't need TSM loaded."""
from pathlib import Path

import pandas as pd
import pytest

from wowgold import addon as W
from tests.test_addon_lua import load_addon
from tests.test_opportunities import strip

lupa = pytest.importorskip("lupa.lua51")

PRICES = pd.DataFrame([
    {"item_id": 2772, "price": 311.0, "DBMarket": 330.0, "DBRegionSaleAvg": 244.0, "DBRegionSoldPerDay": 1760.4, "listed_qty": 900.0, "api_min": 290.0},
    {"item_id": 999, "price": 50.0, "DBMarket": float("nan"), "DBRegionSaleAvg": 50.0, "DBRegionSoldPerDay": 0.4,
     "listed_qty": float("nan"), "api_min": float("nan")},
    {"item_id": 5, "price": float("nan"), "DBMarket": 1.0},                       # no price: left out
])


def lua_with_pack():
    """A bare Lua with Pack.lua loaded (the generated files use its ns.Packed)."""
    L = lupa.LuaRuntime()
    ns = L.table()
    L.eval("loadstring")((Path(__file__).parents[1] / "addon" / "Goldfang" / "Pack.lua").read_text(encoding="utf-8"), "@Pack.lua")("Goldfang", ns)
    return L, ns


def test_packed_tables_read_like_plain_ones_at_half_the_memory():
    """2026-11-21 memory pass: ~24 rows a string, bucketed by id (Pack.lua, wowgold.luapack)."""
    from wowgold.luapack import packed
    rows = {i: f"row {i}\twith \"quotes\" and \\ and =" for i in range(1, 3000, 7)}
    rows[123456] = "big id"
    rows[5] = ""                                              # an empty row is still there
    L, ns = lua_with_pack()
    t = L.eval("loadstring")("local _, ns = ...; return " + packed(rows), "=t")("Goldfang", ns)
    for i, r in rows.items():
        assert t[i] == r
    assert t[9] is None and t[2] is None and t["1"] is None and t[1234567] is None
    one = L.eval("loadstring")("local _, ns = ...; return " + packed({123456: "a", 7: "b"}), "=one")("Goldfang", ns)
    assert one[123456] == "a" and one[23456] is None and one[3456] is None and one[12345] is None   # whole ids only
    got = dict(L.eval("function(ns, t) local o = {} for id, r in ns.Rows(t) do o[id] = r end return o end")(ns, t).items())
    assert got == rows
    assert L.eval("function(ns, t) return ns.HasRows(t) end")(ns, t) is True
    assert L.eval("function(ns) return ns.HasRows(ns.Packed({})) end")(ns) is False
    assert L.eval("function(ns) local n = 0 for _ in ns.Rows({ [3] = 'x', [9] = 'y' }) do n = n + 1 end return n end")(ns) == 2
    assert L.eval("function(t) return (pcall(function() t[1] = 'x' end)) end")(t) is False   # read-only


def test_prices_lua_lists_every_priced_item_compactly():
    text = W.render_prices_lua(PRICES, {2772: (-0.12, 48), 999: (0.01, 48)}, at=1794700000)
    assert '2772=311,330,244,1760,900,290,-.12' in text
    assert '999=50,,50,0.4' in text                           # trailing unknowns dropped; a 1% trend isn't worth a field
    assert "\\n5=" not in text
    L, ns = lua_with_pack()
    L.eval("loadstring")(text, "@Prices.lua")("Goldfang", ns)
    assert ns.prices[2772] == "311,330,244,1760,900,290,-.12" and ns.pricesAt == 1794700000
    assert ns.prices[999] == "50,,50,0.4" and ns.prices[5] is None and ns.prices[27] is None


def test_numbers_are_written_short_and_the_game_reads_them_the_same():
    # 2026-12-22: Prices.lua is in memory all session. Whole numbers come back exactly, whatever their zeros
    L, _ = lua_with_pack()
    num = L.eval("function(s) return tonumber(s) end")
    for n in (0, 5, 100, 1000, 99900, 250000, 12345000, 1000001, 3519000, -30000):
        assert num(W.short(n)) == n and len(W.short(n)) <= len(str(n)), n
    assert W.short(250000) == "25e4" and W.short(8500) == "8500"
    for v in (-0.06, 0.05, 0.5, -0.994, 0.996, 1.0, 1.25, -1.0, 10.06):
        assert abs(num(W.short_share(v)) - v) <= 0.0051, v
    assert [W.short_sold(v) for v in (0, 0.4, 3.24, 9.9, 10, 77.8, 9000)] == ["0", "0.4", "3.2", "9.9", "10", "78", "9000"]
    text = W.render_rules_lua({7: dict(mn=8326, nm=21000, mx=250000, uc=0, g="A", op="B")})
    assert "7=8326\t21e3\t25e4" in text


def test_tooltip_and_price_work_for_items_only_prices_lua_knows():
    L, ns = load_addon(None)
    L.eval("loadstring")(W.render_prices_lua(PRICES, {2772: (-0.12, 48)}), "@Prices.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    assert ns.Price(2772) == 311
    lines = [(strip(a), strip(b)) for a, b in ((l[1], l[2]) for l in ns.TooltipLines(2772).values())]
    assert lines[0] == ("Market", "3s 11c  (1760/day region)")
    assert ("Sells for", "2s 44c  (region avg)") in lines
    assert ("Your AH", "from 2s 90c  900 listed") in lines and ("AH price", "-12% this week") in lines
    assert ns.TooltipLines(424242) is None


def test_the_real_prices_file_compiles_in_lua_5_1():
    real = Path(r"C:\Games\Battle.net\World of Warcraft\_forever_\Interface\AddOns\Goldfang\Prices.lua")
    if not real.exists():
        pytest.skip("Goldfang not installed here")
    L, ns = lua_with_pack()
    chunk = L.eval("loadstring")(real.read_text(encoding="utf-8"), "@Prices.lua")
    assert chunk is not None
    chunk("Goldfang", ns)
    assert L.eval("function(ns) local n = 0 for _ in ns.Rows(ns.prices) do n = n + 1 end return n end")(ns) > 1000


def test_posting_rules_price_the_ah_panel_like_tsm():
    # 2026-11-15: your TSM Auctioning rules, carried in Prices.lua: never under min, your undercut, normal when alone, max cap
    rules = W.render_rules_lua({2772: {"mn": 166, "nm": 420, "mx": 1000, "uc": 0, "g": "Filtered Search", "op": "High Deposit"},
                                2589: {"mn": 50, "nm": 120, "mx": 300, "g": "Cloth", "op": "Low Deposit"}})
    L, ns = load_addon(None)
    L.eval("loadstring")("local _, ns = ...\n" + rules, "@Prices.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    r = ns.PostRule(2772)
    assert (r.mn, r.nm, r.mx, r.uc, r.g, r.op) == (166, 420, 1000, 0, "Filtered Search", "High Deposit")
    assert ns.Floor(2772) == 166
    assert ns.AHPostPrice(2772, 300) == 300          # undercut 0c: match the lowest
    assert ns.AHPostPrice(2772, 150) is None         # under min: hold
    assert ns.AHPostPrice(2772, 5000) == 1000        # above max: post at max
    assert ns.AHPostPrice(2772, None) == 420         # nobody else selling: normal
    assert ns.AHPostPrice(2589, 100) == 99           # no undercut in the rule: 1c
    assert "Filtered Search (High Deposit): min" in strip(ns.PostRuleNote(2772))   # the rule that prices it
    # 2026-12-20, the owner: "why is the suggested price so much lower than auctioneer?" A version of gear worth 4.09x
    # the item (Pathfinder Footpads of the Bandit: 1g 02s against 24s 94c): the rule's normal and max go with it, like
    # its min, so alone it posts at 4.09 x normal (was its own min), and a dear listing is capped at 4.09 x max
    s = 4.09
    assert ns.AHPostPrice(2772, None, s) == round(420 * s)      # nobody else selling: the version's normal
    assert ns.AHPostPrice(2772, 3000, s) == 3000                 # under its max now (1000 x 4.09): 1c under, uc 0
    assert ns.AHPostPrice(2772, 9000, s) == round(1000 * s)      # above it: the version's max
    assert ns.AHPostPrice(2772, 600, s) is None                  # under the version's min (166 x 4.09): hold
    assert "normal 17s 18c" in strip(ns.PostRuleNote(2772, s)) and "(x4.1 for this version)" in strip(ns.PostRuleNote(2772, s))
    # 2026-12-05 (memory): each group and operation written once, the rows naming them by number; an older file's rows
    # (all six fields) read as before
    assert rules.count("Filtered Search") == 1 and rules.count("Low Deposit") == 1
    r = ns.PostRule(2589)
    assert (r.mn, r.nm, r.mx, r.uc, r.g, r.op) == (50, 120, 300, None, "Cloth", "Low Deposit")
    L.execute("local ns = ...; ns.postRuleNames = nil; ns.postRules = ns.Packed({ '\\n2772=166\\t420\\t1000\\t0\\tOld Group\\tOld Op\\n' })", ns)
    r = ns.PostRule(2772)
    assert (r.mn, r.nm, r.mx, r.uc, r.g, r.op) == (166, 420, 1000, 0, "Old Group", "Old Op")


def test_data_lua_packs_the_snipe_rows_and_mob_values_and_leaves_the_data_alone():
    """2026-11-21 (the owner: "do Data.lua snipe and mob farms too"): ~450 KB and ~150 KB a character before."""
    from wowgold.addon import render_data_lua
    data = {"generated": 1794500000, "plan": {
        "snipe": {2771: {"s": 300, "d": 1, "c": 10}, 4000: {"s": 5000, "d": 2, "c": 1, "g": 1}},
        "mobFarms": {"Tarn Ember": {"pace": 30, "ev": {4093: {"k": 200, "n": "Galak Wrangler"}}, "measured": []},
                     "Bank Ember": {"ev": {}}}}}
    src = render_data_lua(data)
    assert data["plan"]["snipe"][2771] == {"s": 300, "d": 1, "c": 10}      # Python's copy untouched
    L, ns = lua_with_pack()
    L.eval("loadstring")(src, "@Data.lua")("Goldfang", ns)
    plan = ns.data.plan
    s, g = plan.snipe[2771], plan.snipe[4000]    # packed records (2026-11-22), read as tables
    assert (s.s, s.d, s.c, s.g) == (300, 1, 10, None) and (g.s, g.d, g.c, g.g) == (5000, 2, 1, 1) and plan.snipe[9] is None
    e = plan.mobFarms["Tarn Ember"].ev[4093]
    assert (e.k, e.n) == (200, "Galak Wrangler") and plan.mobFarms["Tarn Ember"].pace == 30
    assert not ns.HasRows(plan.mobFarms["Bank Ember"].ev)


def test_packed_item_records_come_back_as_the_same_tables():
    """2026-11-21 (the owner: "do the item prices too"): Data.lua's items, read field by field all over the addon."""
    from wowgold.luapack import packed_records
    rows = {i: {"p": i * 10, "fl": i * 8, "s": 34.4, "sr": 0.801} for i in range(1, 200)}
    rows[2865] = {"p": 572, "fl": 1257, "cb": "Tarn, Lira", "cp": -651, "ns": True, "td": -0.23}
    rows[777] = {"p": 5, "f": "Demand spike 2.0x today", "st": 0.25, "ok": 0}
    L, ns = lua_with_pack()
    t = L.eval("loadstring")("local _, ns = ...; return " + packed_records(rows), "@items")("Goldfang", ns)
    a = t[2865]
    assert (a.p, a.fl, a.cb, a.cp, a.ns, a.td, a.s) == (572, 1257, "Tarn, Lira", -651, True, -0.23, None)
    b = t[777]
    assert (b.p, b.f, b.st, b.ok, b.fl) == (5, "Demand spike 2.0x today", 0.25, 0, None)
    assert t[50].p == 500 and t[50].s == 34.4 and t[9999] is None
    assert L.eval("function(t) return t[2865] == t[2865] end")(t)            # the same table each read
    got = L.eval("function(ns, t) local n, sum = 0, 0 for id, r in ns.Rows(t) do n = n + 1; sum = sum + r.p end return n, sum end")(ns, t)
    assert tuple(got) == (len(rows), sum(r["p"] for r in rows.values()))
    assert L.eval("function(t) return (pcall(function() t[1] = {} end)) end")(t) is False


def test_the_rest_of_data_lua_is_built_when_first_read():
    """2026-11-21 (the owner: "do the rest of Data.lua too"): each character's sections, the trainers by profession and
    the Stats tab's data stay as source until read; the item names are packed."""
    from wowgold.addon import render_data_lua
    data = {"generated": 1794500000, "names": {2772: "Iron Ore", 2840: "Copper Bar"},
            "trainers": {"Mining": [{"map": 1454, "x": 73.1, "y": 26.1}], "Skinning": [{"map": 1456, "x": 44, "y": 45}]},
            "plan": {"flags": {}, "stats": {"chars": ["Tarn Ember"], "note": "a ]] in text"},
                     "profPlans": {"Tarn Ember": {"Mining": {"to": 150, "say": 'a "quote"'}}, "Bank Ember": {}},
                     "mobFarms": {"Tarn Ember": {"pace": 30, "ev": {4093: {"k": 200, "n": "Galak Wrangler"}}}}}}
    L, ns = lua_with_pack()
    L.eval("loadstring")(render_data_lua(data), "@Data.lua")("Goldfang", ns)
    d, raw = ns.data, L.eval("rawget")
    pp = d.plan.profPlans
    assert raw(pp, "Tarn Ember") is None                                   # not built yet
    assert pp["Tarn Ember"].Mining.to == 150 and pp["Tarn Ember"].Mining.say == 'a "quote"'
    assert raw(pp, "Tarn Ember") is not None and raw(pp, "Bank Ember") is None   # built once and kept; the other not
    assert pp["Nobody"] is None
    assert d.plan.mobFarms["Tarn Ember"].ev[4093].k == 200   # packed records inside a lazy section
    assert raw(d.plan, "stats") is None and d.plan.stats.note == "a ]] in text" and d.plan.stats.chars[1] == "Tarn Ember"
    assert d.trainers.Mining[1].x == 73.1 and raw(d.trainers, "Skinning") is None
    assert d.names[2772] == "Iron Ore"
    names = L.eval("function(ns, t) local r = {} for k, v in ns.Rows(t) do r[#r + 1] = k .. '=' .. v end table.sort(r) return table.concat(r, ',') end")
    assert names(ns, d.names) == "2772=Iron Ore,2840=Copper Bar"
    keys = L.eval("function(ns, t) local r = {} for k in ns.Rows(t) do r[#r + 1] = k end table.sort(r) return table.concat(r, ',') end")
    assert keys(ns, d.plan.profPlans) == "Bank Ember,Tarn Ember"              # ns.Rows builds what's left, then goes through all


def test_packed_records_refuse_a_value_that_would_come_back_different():
    """2026-11-22: a field that wouldn't read back in game as it went in is an error naming the row, not a quietly
    different value (text "12" read as a number, "true" as true, a tab split into two fields, a NaN gone)."""
    from wowgold.luapack import packed, packed_records
    for v in ("12", " 0x1F", "1e5", "-3.5", "inf", "nan", "true", "", "a\ttab", "two\nlines", float("nan")):
        with pytest.raises(ValueError, match="row 7's f"):
            packed_records({1: {"f": "fine"}, 7: {"f": v}})
    packed_records({1: {"f": "Iron Ore", "p": 0.12345, "q": 1234.56789, "n": -651, "t": True, "x": None, "y": False}})
    with pytest.raises(ValueError, match="row 9"):
        packed({9: "Iron\nOre"}, strict=True)
    assert "Iron Ore" in packed({9: "Iron\nOre"})                               # the quest data: a space, as before


def test_a_lazy_section_that_wont_build_is_reported_once_and_reads_as_missing():
    """2026-11-22: it used to read as missing without a word. Reported through the error handler (your error list,
    the error window); the same source would fail the same way, so it isn't tried again."""
    L, ns = lua_with_pack()
    L.execute("REPORTED = {}; function geterrorhandler() return function(m) REPORTED[#REPORTED + 1] = m end end")
    t = L.eval("""function(ns) return ns.Lazy({ keep = 1 }, {
        good = "local ns = ...; return { 1, 2 }",
        broken = "local ns = ...; return { 1, ",
        throws = "local ns = ...; return ns.Nope.x" }, "plan.test") end""")(ns)
    assert t.good[2] == 2 and t.keep == 1
    assert t.broken is None and t.broken is None and t.throws is None and t.throws is None
    reported = list(L.eval("REPORTED").values())
    assert len(reported) == 2
    assert reported[0].startswith("Goldfang: Data.lua's plan.test.broken wouldn't build:")
    assert reported[1].startswith("Goldfang: Data.lua's plan.test.throws wouldn't build:")
