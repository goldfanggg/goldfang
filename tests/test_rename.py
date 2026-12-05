"""2026-11-15: Ledgerwright became Goldfang (full rename). The game loads a save file only under its addon's own name and
WTF is never written, so the pipeline carries Ledgerwright's save data over once through our own Migrate.lua."""
import os
from pathlib import Path

import pytest

from wowgold import addon as W
from wowgold import ingest
from tests.test_addon_lua import ADDON, FILES, load_addon
from tests.test_analytics import con  # noqa: F401

lupa = pytest.importorskip("lupa.lua51")

OLD = '''
LedgerwrightDB = {
["settings"] = {
["goal"] = { ["name"] = "Mount at 40", ["gold"] = 1000000, ["level"] = 40, },
["reserve"] = 5000,
},
["roles"] = { ["Bank Ember"] = "bank", },
["purchases"] = {
{ ["i"] = 12202, ["c"] = "Tarn Ember - R", ["u"] = 1234.5678, ["t"] = 1794599023, ["q"] = 1, ["s"] = "snipe", },
},
["sessions"] = { { ["char"] = "Tarn Ember - R", ["start"] = 1794500000, ["stop"] = 1794503600, }, },
["loot"] = { { ["t"] = 1794500100, ["c"] = "Tarn Ember - R", ["k"] = "mob", ["n"] = { [4093] = 1, }, ["coin"] = 200, }, },
}
'''


def test_the_toc_and_the_tests_load_the_same_files():
    toc = (ADDON / "Goldfang.toc").read_text(encoding="utf-8")
    assert "## Title: Goldfang" in toc and "## SavedVariables: GoldfangDB" in toc
    listed = [ln.strip() for ln in toc.splitlines() if ln.strip().endswith(".lua")]
    assert listed == FILES


def test_migrate_lua_copies_the_old_save_file_until_goldfang_has_imported_it(tmp_path):
    old = tmp_path / "Ledgerwright.lua"
    old.write_text(OLD, encoding="utf-8")
    text = W.render_migrate_lua(old, None)
    assert text.startswith("-- Written by the WoWGold pipeline") and "ns.migrate = {" in text and "LedgerwrightDB" not in text
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    ns = L.table()
    L.eval("loadstring")(text, "@Migrate.lua")("Goldfang", ns)
    assert ns.migrate.settings.goal.gold == 1000000 and ns.migrate.purchases[1].u == 1234.5678   # exact, no rounding
    # Goldfang's own save file says it imported: nothing more to carry
    new = tmp_path / "Goldfang.lua"
    new.write_text('GoldfangDB = { ["migratedFrom"] = { ["name"] = "Ledgerwright" } }', encoding="utf-8")
    assert W.render_migrate_lua(old, new) == W.MIGRATE_STUB
    new.write_text('GoldfangDB = { ["sessions"] = {} }', encoding="utf-8")       # not imported yet (played before the data came)
    assert "ns.migrate = {" in W.render_migrate_lua(old, new)
    assert W.render_migrate_lua(None, None) == W.MIGRATE_STUB


def _migrate_lua(tmp_path):
    old = tmp_path / "Ledgerwright.lua"
    old.write_text(OLD, encoding="utf-8")
    return W.render_migrate_lua(old, None)


def test_goldfang_imports_ledgerwrights_data_once_and_keeps_what_it_logged_first(tmp_path):
    mig = _migrate_lua(tmp_path)
    # a Goldfang session from before the data arrived
    L, ns = load_addon(None, setup="""GoldfangDB = { sessions = { { char = 'Tarn Ember - R', start = 1794600000, stop = 1794601000 } },
                                                   settings = { tooltip = false } }""")
    L.eval("loadstring")(mig, "@Migrate.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    db = L.globals().GoldfangDB
    assert db.settings.goals.Normal.name == "Mount at 40" and db.settings.goal is None and db.settings.reserve == 5000 and db.roles["Bank Ember"] == "bank"
    assert [s.start for s in db.sessions.values()][:2] == [1794500000, 1794600000]
    assert db.purchases[1].i == 12202 and db.migratedFrom.name == "Ledgerwright"
    assert ns.migrate is None and ns.carriedOver
    # the next login: already imported, so a stale Migrate.lua changes nothing
    L2, ns2 = load_addon(None, setup="GoldfangDB = { migratedFrom = { name = 'Ledgerwright' }, settings = { reserve = 9 } }")
    L2.eval("loadstring")(mig, "@Migrate.lua")("Goldfang", ns2)
    L2.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    assert L2.globals().GoldfangDB.settings.reserve == 9 and not ns2.carriedOver


def test_today_warns_while_ledgerwright_is_still_on():
    L, ns = load_addon(None, setup="C_AddOns = { IsAddOnLoaded = function(n) return n == 'Ledgerwright' end }")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    assert any("Ledgerwright (Goldfang's old name) is still on" in s for s in ns.DataHealth().values())
    L, ns = load_addon(None, setup="C_AddOns = { IsAddOnLoaded = function(n) return false end }")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    assert not any("still on" in s for s in ns.DataHealth().values())


def test_both_save_files_ingest_and_the_same_records_count_once(con, tmp_path):  # noqa: F811
    old = tmp_path / "Ledgerwright.lua"
    old.write_text(OLD, encoding="utf-8")
    new = tmp_path / "Goldfang.lua"
    new.write_text(OLD.replace("LedgerwrightDB", "GoldfangDB"), encoding="utf-8")
    a = ingest.ingest_addon(con, old)
    b = ingest.ingest_addon(con, new)
    assert a.get("purchases") == 1 and b.get("purchases", 0) == 0 and b.get("sessions", 0) == 0
    assert con.execute("SELECT COUNT(*) FROM addon_purchases").fetchone()[0] == 1


def test_the_goal_is_read_from_goldfangs_save_file():
    p = Path(os.environ.get("TMP", ".")) / "gf_goal_test.lua"
    p.write_text('GoldfangDB = { ["settings"] = { ["goal"] = { ["name"] = "Epic mount", ["gold"] = 9000000 } } }', encoding="utf-8")
    try:
        g = W.goal_from_game(p)
        assert g["name"] == "Epic mount" and g["target"] == 9000000
    finally:
        p.unlink()


def test_the_icon_paths_point_at_the_shipped_icon():
    toc = (ADDON / "Goldfang.toc").read_text(encoding="utf-8")
    icon = next(ln.split(":", 1)[1].strip() for ln in toc.splitlines() if ln.startswith("## IconTexture:"))
    assert icon == r"Interface\AddOns\Goldfang\Assets\icon.png"
    assert (ADDON / "Assets" / "icon.png").exists() and (ADDON.parent.parent / "docs" / "goldfang-logo.png").exists()
    # the title bars' texture: the same path once Lua has read the string (a single backslash would be an escape)
    line = next(ln for ln in (ADDON / "UI.lua").read_text(encoding="utf-8").splitlines() if ln.startswith("UI.LOGO ="))
    L = lupa.LuaRuntime()
    assert L.execute("local UI = {}; " + line + "; return UI.LOGO") == icon


def test_code_in_the_old_save_file_isnt_carried_into_migrate_lua(tmp_path):
    # 2026-12-02, the security review: its text after "LedgerwrightDB = " was pasted into Migrate.lua as it was
    old = tmp_path / "Ledgerwright.lua"
    old.write_text('LedgerwrightDB = { ["a"] = 1 }\nos.execute("calc")\nLedgerwrightDB.b = loadstring("x")', encoding="utf-8")
    text = W.render_migrate_lua(old, None)
    assert "os.execute" not in text and "loadstring" not in text
