"""Packed and lazy tables read only by key or through ns.Rows (2026-11-22): pairs() sees nothing in a packed table and
only what's been built of a lazy one, next() finds no row, and # counts nothing, so any of those over one is a view that
quietly shows nothing. This goes through the addon's source for them, on the tables themselves and on a local holding
one (local P = ns.data.plan.snipe ... pairs(P))."""
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "addon" / "Goldfang"

# Data.lua's packed and lazy tables (wowgold/addon.py's _packed_plan), Prices.lua's and Quests.lua's packed ones (the route's
# order, ns.qdb.guide, packed as it loads since 2026-12-07: QuestDB.lua)
_DATA = r"(items|names|trainers|snipe|profPlans|questRoute|mobFarms|gathering|classTraining|zones|stats|review|scorecard)"
PACKED = re.compile(r"(\bns\.data(\.plan)?\." + _DATA + r"|\bns\.data\.plan|\bns\.(prices|postRules)"
                    r"|\bns\.qdb\.(quests|npcs|objects|items|drops|guide)|\b(mf|f)\.ev)\s*(or\s*\{\s*\})?\s*$")
WHOLE = re.compile(r"\b(pairs|next)\s*\(\s*([^()]*?)\s*\)|#\s*([\w.]+)")
LOCAL = re.compile(r"^\s*local\s+(\w+)\s*=\s*(.+?)\s*$")


def whole_reads(name: str, text: str) -> list[str]:
    out, alias = [], set()
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split("--")[0]
        m = LOCAL.match(code)
        if m and PACKED.search(m.group(2)):
            alias.add(m.group(1))
        for w in WHOLE.finditer(code):
            e = (w.group(2) or w.group(3) or "").strip()
            if PACKED.search(e) or e.split(" or ")[0].strip() in alias:
                out.append(f"{name}:{n}: {line.strip()}")
    return out


def test_the_scan_finds_a_whole_read():
    sample = """local P = ns.data and ns.data.plan and ns.data.plan.snipe or {}
for id, x in pairs(P) do end
for c, p in pairs(ns.data.plan.profPlans) do end
if next(ns.qdb.npcs) then end
local n = #ns.data.names
for prof, pl in pairs(ns.data.plan.profPlans[me] or {}) do end   -- fine: one character's, a plain table
for id, x in ns.Rows(P) do end                                    -- fine
for _, m in pairs(ns.qdb and ns.qdb.maps or {}) do end            -- fine: maps isn't packed
"""
    assert [r.split(": ", 1)[0] for r in whole_reads("x.lua", sample)] == ["x.lua:2", "x.lua:3", "x.lua:4", "x.lua:5"]


def test_nothing_reads_a_packed_or_lazy_table_whole():
    bad = []
    for p in sorted([*ADDON.glob("*.lua"), *ADDON.parent.joinpath("Goldfang_Guide").glob("*.lua")]):
        bad += whole_reads(p.name, p.read_text(encoding="utf-8"))
    # the dry run's own Lua too (its tooltip step went through the names with pairs, so saw none once they were packed)
    dry = ADDON.parents[1] / "wowgold" / "dryrun.py"
    bad += whole_reads(dry.name, dry.read_text(encoding="utf-8").replace("GOLDFANG_NS", "ns"))
    assert bad == [], "use ns.Rows / ns.HasRows (Pack.lua):\n" + "\n".join(bad)


def test_a_name_with_long_brackets_in_it_doesnt_stop_data_lua_loading():
    # 2026-12-02, the security review: Lua 5.1 refuses "[[" inside a level-0 long string
    import lupa.lua51 as lupa
    from wowgold import addon as A
    for s in ('a [[b]] c', 'd ]] e', 'f ]=] g [==['):
        src = "return " + A._long_string("return " + A.to_lua(s))
        assert lupa.LuaRuntime().execute(src) == "return " + A.to_lua(s)
