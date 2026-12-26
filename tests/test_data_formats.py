"""The addon and the companion at different versions (2026-12-07, the owner approved: the addon also comes from
CurseForge). Each companion-written file carries its data format and the companion's version; the addon reads only the
formats it declares (Formats.lua) and falls back on the quest data it shipped with (QuestsShipped.lua,
GuideDataShipped.lua); the companion writes only what the addon reads, and never an older route over a newer addon's
(wowgold.dataformat). Each way round, at a compatible and at a breaking format change, with nothing lost."""
import json
import re
from pathlib import Path

import pytest

from wowgold import addon as AD
from wowgold import dataformat as DF
from wowgold import questdb as QD
from tests.test_addon_lua import ADDON, FILES, GUIDE, GUIDE_FILES
from tests.test_quests import DB
from tests.test_quests import SETUP as QSETUP

lupa = pytest.importorskip("lupa.lua51")
ROOT = Path(__file__).resolve().parents[1]
MOCK = (Path(__file__).parent / "wow_mock.lua").read_text(encoding="utf-8")


# ----------------------------------------------------------------------------------------------- the files themselves

def companion_files(monkeypatch, version, name, at, steps="z400 a100 c100 t100", fmt=1):
    """(Quests.lua, GuideData.lua) as a companion of `version` writes them, quest 100 named `name` (whose data it is)"""
    monkeypatch.setattr(QD, "writer_version", lambda: version)
    monkeypatch.setitem(DF.FORMAT, "quests", fmt)
    monkeypatch.setitem(DF.FORMAT, "guide", fmt)
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps},
              quests={**DB["quests"], 100: dict(DB["quests"][100], name=name)})
    return QD.render_parts(db, at)


def shipped_files(monkeypatch, version, name, at, steps="z400 a100 c100 t100 a101"):
    core, guide = companion_files(monkeypatch, version, name, at, steps)
    return DF.shipped_text(core, "quests"), DF.shipped_text(guide, "guide")


def data_lua(version, fmt=1, sets=False):
    """a Data.lua of the companion's: format fmt, a plain table or one ruleset's set"""
    stamp = DF.stamp("data", version).replace("ns.dataFormat.data = 1", f"ns.dataFormat.data = {fmt}")
    plan = "{ generated = 1794500000, items = {}, plan = { flags = {}, crafts = {} } }"
    body = (f"ns.data = nil\nns.RulesetSet(\"data\", \"Normal\", function() return {plan} end)\n" if sets
            else f"ns.data = {plan}\n")
    return "local _, ns = ...\n" + stamp + body


def status_lua(version, problems=()):
    return AD.render_status_lua(list(problems), at=1794500000, match={"companion": version})


def boot(files=None, guide_files=None, version="0.29.46", reads=None, login=True):
    """the addon as the game loads it: Goldfang's files then the guide's, with `files` / `guide_files` in place of the
    source's (the companion's and the shipped data), this addon at `version`, Formats.lua's ns.DATA_READS changed by
    `reads` ({kind: (lo, hi)}: a newer or older addon)"""
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    L.execute(MOCK)
    L.execute(QSETUP)
    L.execute(f"GetAddOnMetadata = function(_, k) return k == 'Version' and '{version}' or nil end")
    ns = L.table()
    for name in FILES:
        src = (files or {}).get(name) or (ADDON / name).read_text(encoding="utf-8")
        if name == "Formats.lua":
            for kind, (lo, hi) in (reads or {}).items():
                src = re.sub(rf"{kind} = \{{ \d+, \d+ \}}", f"{kind} = {{ {lo}, {hi} }}", src)
        chunk = L.eval("loadstring")(src, "@" + name)
        assert chunk is not None, name
        chunk("Goldfang", ns)
    gns = L.table()
    for name in GUIDE_FILES:
        src = (guide_files or {}).get(name) or (GUIDE / name).read_text(encoding="utf-8")
        chunk = L.eval("loadstring")(src, "@" + name)
        assert chunk is not None, name
        chunk("Goldfang_Guide", gns)
    if login:
        L.execute("MOCK.chat = {}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def quest_name(ns):
    return ns.Quest(100).name


def plain(s):
    return re.sub(r"\|c\w{8}|\|r", "", s or "")


def install(tmp_path, version, reads=None, shipped=None, guide=True):
    """an installed addon folder (AddOns/Goldfang): its toc's version, Formats.lua's reads (None: an addon from before
    0.29.46, which has none), its shipped quest data written by `shipped`"""
    dst = tmp_path / "AddOns" / "Goldfang"
    dst.mkdir(parents=True)
    (dst / "Goldfang.toc").write_text(f"## Title: Goldfang\n## Version: {version}\n", encoding="utf-8")
    if reads is not None:
        text = (ADDON / "Formats.lua").read_text(encoding="utf-8")
        for kind, (lo, hi) in reads.items():
            text = re.sub(rf"{kind} = \{{ \d+, \d+ \}}", f"{kind} = {{ {lo}, {hi} }}", text)
        (dst / "Formats.lua").write_text(text, encoding="utf-8")
    if shipped:
        (dst / "QuestsShipped.lua").write_text(f"-- Goldfang's own\n-- x\n-- written by Goldfang {shipped}\n", encoding="utf-8")
    if guide:
        (tmp_path / "AddOns" / "Goldfang_Guide").mkdir()
    return dst


# ----------------------------------------------------------------------------------------------- the formats, declared

def test_this_versions_addon_reads_every_format_this_versions_companion_writes():
    r = DF.reads(ADDON)
    assert set(r) == set(DF.FORMAT)
    for kind, f in DF.FORMAT.items():
        assert r[kind][0] <= f <= r[kind][1], kind


def test_every_companion_written_file_carries_its_stamp(monkeypatch):
    monkeypatch.setattr(QD, "writer_version", lambda: "0.29.46")
    core, guide = QD.render_parts(dict(DB, steps={"H": "a100"}), 5)
    assert 'ns.dataFormat.quests = 3; ns.dataBy = ns.dataBy or {}; ns.dataBy.quests = "0.29.46"' in core
    assert 'ns.dataFormat.guide = 2' in guide and 'ns.dataBy.guide = "0.29.46"' in guide
    assert "ns.dataFormat.data = 1" in AD.render_data_lua({"generated": 1794500000, "items": {}, "plan": {}})
    assert "ns.dataFormat.status = 1" in AD.render_status_lua([])
    # an addon from before (no Formats.lua): the stamps are plain assignments it never reads, the files load as before
    L = lupa.LuaRuntime()
    ns = L.table()
    L.eval("loadstring")((ADDON / "Pack.lua").read_text(encoding="utf-8"), "@Pack.lua")("Goldfang", ns)
    L.eval("loadstring")(core, "@Quests.lua")("Goldfang", ns)
    assert ns.qdb.quests is not None and ns.dataFormat.quests == 3


def test_an_addon_without_formats_lua_reads_format_one(tmp_path):
    assert DF.reads(tmp_path) == {k: (1, 1) for k in DF.FORMAT}


# ----------------------------------------------------------------------------------------------- the companion's side

def test_same_version_writes_everything(tmp_path):
    dst = install(tmp_path, "0.29.46", reads={}, shipped="0.29.46")
    m = DF.plan(dst, "0.29.46")
    assert m["write"] == set(DF.FORMAT) and m["kept"] == {} and m["mismatch"] is None
    assert DF.words(m) == ""


def test_old_companion_new_addon_compatible_keeps_the_addons_route_and_writes_the_rest(tmp_path):
    dst = install(tmp_path, "0.29.47", reads={}, shipped="0.29.47")
    m = DF.plan(dst, "0.29.46")
    assert m["write"] == {"data", "prices", "status"}
    assert m["kept"] == {"quests": "newer", "guide": "newer"} and m["mismatch"] == DF.ADDON_NEWER
    assert "newer than this companion" in DF.words(m) and "checking for an update" in DF.words(m)


def test_old_companion_new_addon_breaking_writes_only_what_it_reads(tmp_path):
    # the newer addon reads quests and data format 2 only: this companion's format 1 of those isn't written
    dst = install(tmp_path, "0.30.0", reads={"quests": (4, 4), "data": (2, 2)}, shipped="0.30.0")
    m = DF.plan(dst, "0.29.46")
    assert m["write"] == {"prices", "status"}
    assert m["kept"] == {"quests": "format", "guide": "format", "data": "format"} and m["mismatch"] == DF.ADDON_NEWER


def test_new_companion_old_addon_compatible_writes_its_newer_route(tmp_path):
    # an older addon (CurseForge's Stable under an Early companion) that reads format 1: the newer data goes in
    dst = install(tmp_path, "0.29.45", reads=None, shipped=None)
    m = DF.plan(dst, "0.29.46")
    assert m["write"] == set(DF.FORMAT) and m["mismatch"] == DF.ADDON_OLDER
    assert "older than this companion" in DF.words(m) and "CurseForge" in DF.words(m)


def test_new_companion_old_addon_breaking_keeps_the_addons_own(tmp_path, monkeypatch):
    # this companion writes quests format 2; the older addon (no Formats.lua) reads 1: its own quest data stays
    monkeypatch.setitem(DF.FORMAT, "quests", 3)
    monkeypatch.setitem(DF.OLDEST, "quests", 3)
    dst = install(tmp_path, "0.29.45", reads=None)
    m = DF.plan(dst, "0.29.46")
    assert m["write"] == {"data", "prices", "status"}
    assert m["kept"] == {"quests": "format", "guide": "format"} and m["mismatch"] == DF.ADDON_OLDER


def test_a_shipped_route_newer_than_the_companion_is_kept_even_at_the_same_toc_version(tmp_path):
    dst = install(tmp_path, "0.29.46", reads={}, shipped="0.29.47")
    assert DF.plan(dst, "0.29.46")["kept"] == {"quests": "newer", "guide": "newer"}


def test_not_installed_plans_everything(tmp_path):
    m = DF.plan(tmp_path / "nothing", "0.29.46")
    assert m["write"] == set(DF.FORMAT) and m["addon"] is None and m["mismatch"] is None


def run_export(tmp_path, monkeypatch, addon_version, reads, shipped):
    """the export with the work stubbed out: which files it writes into an installed addon"""
    import sqlite3
    dst = install(tmp_path, addon_version, reads=reads, shipped=shipped)
    keep = {"Data.lua": "-- the addon's own Data", "Prices.lua": "-- the addon's own Prices",
            "Quests.lua": "-- the last good Quests"}
    for n, t in keep.items():
        (dst / n).write_text(t, encoding="utf-8")
    (dst.parent / "Goldfang_Guide" / "GuideData.lua").write_text("-- the last good guide", encoding="utf-8")
    calls = []
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    import wowgold.db as DBM
    monkeypatch.setattr(DBM, "connect", lambda p: sqlite3.connect(":memory:"))
    monkeypatch.setattr(AD.G, "characters", lambda con: {})
    monkeypatch.setattr(AD, "current_goals", lambda con, cfg: {"Normal": {}})
    monkeypatch.setattr(AD, "current_goal", lambda con, cfg: {})
    monkeypatch.setattr(AD, "goal_gathering", lambda con, chars, goal: [])
    monkeypatch.setattr(AD, "build_data", lambda *a, **k: {"generated": 1794500000, "items": {}, "plan": {}})
    monkeypatch.setattr(AD, "prices_body", lambda con, as_set=False: "local _, ns = ...\n" + DF.stamp("prices") + "ns.prices = {}\n")
    monkeypatch.setattr(AD, "write_prices", lambda con, d, sets=None: (d / "Prices.lua").write_text(next(iter(sets.values())), encoding="utf-8"))
    monkeypatch.setattr(AD, "write_migrate", lambda con, d: calls.append("migrate"))
    monkeypatch.setattr(AD, "write_quests", lambda con, d, gather=None, guide=True: calls.append(("quests", guide)))
    monkeypatch.setattr(QD, "writer_version", lambda: "0.29.46")
    AD.export(tmp_path, {"db_path": "x.sqlite"})
    return dst, keep, calls


def test_export_old_companion_new_addon_keeps_its_quest_data_and_says_so(tmp_path, monkeypatch):
    dst, keep, calls = run_export(tmp_path, monkeypatch, "0.29.47", {}, "0.29.47")
    assert ("quests", True) not in calls and ("quests", False) not in calls            # (the route: the addon's)
    assert (dst / "Quests.lua").read_text(encoding="utf-8") == keep["Quests.lua"]
    assert (dst.parent / "Goldfang_Guide" / "GuideData.lua").read_text(encoding="utf-8") == "-- the last good guide"
    assert (dst / "QuestsShipped.lua").read_text(encoding="utf-8").endswith("0.29.47\n")    # (never touched)
    assert "ns.dataFormat.data = 1" in (dst / "Data.lua").read_text(encoding="utf-8")       # (the rest: written)
    assert "ns.dataFormat.prices = 1" in (dst / "Prices.lua").read_text(encoding="utf-8")
    m = AD.load_match(tmp_path)
    assert m["mismatch"] == DF.ADDON_NEWER and sorted(m["kept"]) == ["guide", "quests"]
    # Status.lua says which companion wrote it and what it kept, the last run's problems kept when it's said again
    AD.write_status({}, ["report: FAILED (x)"], tmp_path)
    s = (dst / "Status.lua").read_text(encoding="utf-8")
    assert 'companion = "0.29.46", addon = "0.29.47", mismatch = "addon newer", kept = { "guide", "quests" }' in s
    AD.write_status({}, None, tmp_path)
    assert AD.read_status(dst)[1] == ["report: FAILED (x)"]


def test_export_old_companion_new_addon_breaking_writes_only_what_it_reads(tmp_path, monkeypatch):
    dst, keep, calls = run_export(tmp_path, monkeypatch, "0.30.0", {"quests": (3, 3), "data": (2, 2)}, "0.30.0")
    assert [c for c in calls if c != "migrate"] == []
    assert (dst / "Data.lua").read_text(encoding="utf-8") == keep["Data.lua"]          # (nothing over it)
    assert (dst / "Quests.lua").read_text(encoding="utf-8") == keep["Quests.lua"]
    assert "ns.dataFormat.prices = 1" in (dst / "Prices.lua").read_text(encoding="utf-8")


def test_export_new_companion_old_addon_compatible_writes_everything(tmp_path, monkeypatch):
    dst, keep, calls = run_export(tmp_path, monkeypatch, "0.29.45", None, None)
    assert ("quests", True) in calls and "ns.dataFormat.data = 1" in (dst / "Data.lua").read_text(encoding="utf-8")
    assert AD.load_match(tmp_path)["mismatch"] == DF.ADDON_OLDER


def test_export_new_companion_old_addon_breaking_keeps_the_addons_quests(tmp_path, monkeypatch):
    monkeypatch.setitem(DF.FORMAT, "quests", 3)
    monkeypatch.setitem(DF.OLDEST, "quests", 3)
    dst, keep, calls = run_export(tmp_path, monkeypatch, "0.29.45", None, None)
    assert not any(isinstance(c, tuple) for c in calls)
    assert (dst / "Quests.lua").read_text(encoding="utf-8") == keep["Quests.lua"]
    assert "ns.dataFormat.data = 1" in (dst / "Data.lua").read_text(encoding="utf-8")


def test_the_companion_never_reinstalls_its_older_addon_over_a_newer_one(tmp_path, monkeypatch):
    from wowgold import companion as C
    dst = install(tmp_path, "0.30.0", reads={})
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    monkeypatch.setattr(AD, "install", lambda root, cfg: pytest.fail("installed over a newer addon"))
    monkeypatch.setattr(C, "_version", lambda: "0.29.46")
    import wowgold.pipeline as PL
    monkeypatch.setattr(PL, "load_config", lambda root: {})
    r = C.Api(tmp_path, None).install_addon()
    assert r["ok"] and "newer than this companion's" in r["msg"]


def test_sync_says_its_version_and_checks_for_its_own_update_when_the_addon_is_newer(tmp_path, monkeypatch):
    from wowgold import companion as C
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "companion.json").write_text("{}")
    dst = install(tmp_path, "0.29.47", reads={}, shipped="0.29.47")
    (dst / "Status.lua").write_text(AD.render_status_lua(["report: FAILED (y)"], at=1794500000, match={"companion": "0.29.40"}),
                                    encoding="utf-8")
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    monkeypatch.setattr(AD, "install", lambda root, cfg: pytest.fail("installed over a newer addon"))
    monkeypatch.setattr(C, "_version", lambda: "0.29.46")
    monkeypatch.setattr(QD, "writer_version", lambda: "0.29.46")
    checked = []
    t = C.Tray(tmp_path)
    t.notify = lambda *a: None
    t.maybe_update = lambda force=False: checked.append(force)
    t.sync_addon()
    import time
    for _ in range(50):
        if checked:
            break
        time.sleep(0.02)
    assert checked == [False]                                                   # (its own update check, at once)
    s = (dst / "Status.lua").read_text(encoding="utf-8")
    assert 'companion = "0.29.46"' in s and "at = 1794500000" in s and "report: FAILED (y)" in s
    assert "newer than this companion" in C.match_problem(tmp_path)


# ----------------------------------------------------------------------------------------------- the game's side

def test_curseforge_only_uses_the_shipped_data_and_says_nothing(monkeypatch):
    core, guide = shipped_files(monkeypatch, "0.29.46", "Shipped Centaur", 100)
    L, ns = boot({"QuestsShipped.lua": core}, {"GuideDataShipped.lua": guide})
    assert ns.qdbFrom == "shipped" and quest_name(ns) == "Shipped Centaur" and ns.qdb.steps.H.endswith("a101")
    assert ns.DataMismatch() is None


def test_same_version_uses_the_companions_data_and_says_nothing(monkeypatch):
    core, guide = shipped_files(monkeypatch, "0.29.46", "Shipped Centaur", 100)
    ccore, cguide = companion_files(monkeypatch, "0.29.46", "Companion Centaur", 200)
    L, ns = boot({"QuestsShipped.lua": core, "Quests.lua": ccore, "Status.lua": status_lua("0.29.46")},
                 {"GuideDataShipped.lua": guide, "GuideData.lua": cguide})
    assert ns.qdbFrom == "companion" and quest_name(ns) == "Companion Centaur" and ns.qdb.steps.H == "z400 a100 c100 t100"
    assert ns.qdbAt == 200 and ns.DataMismatch() is None


def test_old_companion_new_addon_compatible_the_addons_route_and_one_line(monkeypatch):
    # an older companion's files (it predates the addon from CurseForge): its prices and plan read, its older route not
    core, guide = shipped_files(monkeypatch, "0.29.47", "Shipped Centaur", 100)
    ccore, cguide = companion_files(monkeypatch, "0.29.46", "Old Centaur", 200)
    files = {"QuestsShipped.lua": core, "Quests.lua": ccore, "Status.lua": status_lua("0.29.46"),
             "Data.lua": data_lua("0.29.46")}
    L, ns = boot(files, {"GuideDataShipped.lua": guide, "GuideData.lua": cguide}, version="0.29.47")
    assert ns.qdbFrom == "shipped" and quest_name(ns) == "Shipped Centaur" and ns.qdb.steps.H.endswith("a101")
    assert ns.qdbOlder == "0.29.46" and ns.data is not None                    # (the plan: read)
    text, tip, side = ns.DataMismatch()
    assert text == "Your companion is older than the addon: open it to update." and side == "old"
    tip = list(tip.values())
    assert tip[0] == "Companion 0.29.46, addon 0.29.47." and any("came with the addon" in t for t in tip)
    assert_shown_everywhere(L, ns, text)


def test_old_companion_new_addon_breaking_drops_what_it_cant_read_and_keeps_its_own(monkeypatch):
    # the addon reads quests and data format 2 only; the old companion's are format 1: ignored, the shipped data in
    core, guide = shipped_files(monkeypatch, "0.30.0", "Shipped Centaur", 100)
    ccore, cguide = companion_files(monkeypatch, "0.29.46", "Old Centaur", 200)
    files = {"QuestsShipped.lua": core, "Quests.lua": ccore, "Status.lua": status_lua("0.29.46"),
             "Data.lua": data_lua("0.29.46")}
    L, ns = boot(files, {"GuideDataShipped.lua": guide, "GuideData.lua": cguide}, version="0.30.0",
                 reads={"quests": (4, 4), "data": (2, 2), "guide": (3, 3)})
    assert ns.qdbFrom == "shipped" and quest_name(ns) == "Shipped Centaur" and ns.qdb.steps.H.endswith("a101")
    assert ns.data is None                                                       # (format 1: dropped)
    text, tip, side = ns.DataMismatch()
    assert side == "old" and any("Not read" in t and "Data.lua" in t and "Quests.lua" in t for t in tip.values())
    # a ruleset set's plan is refused as it loads too
    L2, ns2 = boot({"QuestsShipped.lua": core, "Data.lua": data_lua("0.29.46", sets=True)}, version="0.30.0",
                   reads={"data": (2, 2)})
    assert ns2.data is None and ns2.DataMismatch()[2] == "old"


def test_new_companion_old_addon_compatible_uses_the_newer_route_and_one_line(monkeypatch):
    core, guide = shipped_files(monkeypatch, "0.29.46", "Shipped Centaur", 100)
    ccore, cguide = companion_files(monkeypatch, "0.29.47", "New Centaur", 200, steps="z400 a100 c100 t100 a102")
    files = {"QuestsShipped.lua": core, "Quests.lua": ccore, "Status.lua": status_lua("0.29.47"),
             "Data.lua": data_lua("0.29.47")}
    L, ns = boot(files, {"GuideDataShipped.lua": guide, "GuideData.lua": cguide}, version="0.29.46")
    assert ns.qdbFrom == "companion" and quest_name(ns) == "New Centaur" and ns.qdb.steps.H.endswith("a102")
    text, tip, side = ns.DataMismatch()
    assert text == "The addon is older than your companion: update it (CurseForge or the companion)." and side == "new"
    assert_shown_everywhere(L, ns, text)


def test_new_companion_old_addon_breaking_keeps_the_addons_own(monkeypatch):
    # a newer companion's format 2 quest file (it wouldn't write one, but one left there): not read, the shipped data in
    core, guide = shipped_files(monkeypatch, "0.29.46", "Shipped Centaur", 100)
    ccore, cguide = companion_files(monkeypatch, "0.30.0", "Future Centaur", 200, fmt=4)
    files = {"QuestsShipped.lua": core, "Quests.lua": ccore, "Status.lua": status_lua("0.30.0"),
             "Data.lua": data_lua("0.30.0", fmt=2)}
    L, ns = boot(files, {"GuideDataShipped.lua": guide, "GuideData.lua": cguide}, version="0.29.46")
    assert ns.qdbFrom == "shipped" and quest_name(ns) == "Shipped Centaur" and ns.qdb.steps.H.endswith("a101")
    assert ns.data is None
    text, tip, side = ns.DataMismatch()
    assert side == "new" and any("Not read (made for a newer version)" in t for t in tip.values())


def test_an_old_companions_unstamped_files_load_and_the_shipped_route_wins(monkeypatch):
    # a companion from before 0.29.46 (no stamps, no version in Status.lua): format 1, older than any shipped data
    core, guide = shipped_files(monkeypatch, "0.29.46", "Shipped Centaur", 100)
    ccore, cguide = companion_files(monkeypatch, "0.29.44", "Unstamped Centaur", 200)
    strip = lambda t: "\n".join(l for l in t.split("\n") if not l.startswith("ns.dataFormat"))
    files = {"QuestsShipped.lua": core, "Quests.lua": strip(ccore), "Data.lua": data_lua("x").split("\n", 2)[0] + "\nns.data = { generated = 1, items = {}, plan = {} }\n",
             "Status.lua": "local _, ns = ...\nns.status = { at = 1794500000, problems = {} }\n"}
    L, ns = boot(files, {"GuideDataShipped.lua": guide, "GuideData.lua": strip(cguide)})
    assert ns.qdbFrom == "shipped" and quest_name(ns) == "Shipped Centaur" and ns.data is not None
    assert ns.DataMismatch() is None                                             # (no version said: nothing to say)


def test_the_sources_placeholder_keeps_a_readable_companion_file_and_drops_an_unreadable_one(monkeypatch):
    ccore, cguide = companion_files(monkeypatch, "0.29.40", "Dev Centaur", 200)
    L, ns = boot({"Quests.lua": ccore}, {"GuideData.lua": cguide})
    assert ns.qdbFrom == "companion" and quest_name(ns) == "Dev Centaur" and ns.qdb.steps.H == "z400 a100 c100 t100"
    ccore, cguide = companion_files(monkeypatch, "0.30.0", "Future Centaur", 200, fmt=4)
    L, ns = boot({"Quests.lua": ccore}, {"GuideData.lua": cguide})
    assert ns.Quest(100) is None and ns.qdb.steps is None and ns.qdb.quests is not None   # (empty, never broken)


def assert_shown_everywhere(L, ns, text):
    """the line in the Next box (a click opens Details > Today), on Today, in /gf check, and in chat at login"""
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.versionsRow")
    assert row is not None and plain(row.title.GetText(row.title)) == text
    row.onClick()
    assert ns.DetailsIs("today")
    L.execute("SlashCmdList.GOLDFANG('today')")
    rows = [plain(d["title"] or d["text"] or "") for d in L.execute("return GoldfangCurrentItems()").values()]
    assert text in rows
    check = [c for c in ns.SelfCheck().values() if c.what == "Companion version"]
    assert check and check[0].detail.startswith(text)
    assert any(text in plain(m) for m in L.execute("return MOCK.chat").values())


def test_the_line_shows_in_the_guides_next_box_too(monkeypatch):
    from tests import test_guide as TG
    L, ns = TG.boot()
    L.execute("GetAddOnMetadata = function(_, k) return k == 'Version' and '0.29.47' or nil end")
    L.eval("loadstring")(status_lua("0.29.46"), "@Status.lua")("Goldfang", ns)
    assert ns.GuideSteps(1)[1] is not None
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.versionsRow")
    assert row is not None and plain(row.title.GetText(row.title)) == ns.MISMATCH_OLDER
    # matched again (the companion updated itself and said so): gone
    L.eval("loadstring")(status_lua("0.29.47"), "@Status.lua")("Goldfang", ns)
    ns.RefreshTracker()
    assert L.eval("GoldfangTracker.versionsRow") is None


def test_the_messages_name_no_other_addon_and_are_plain_us_english():
    text = (ADDON / "Formats.lua").read_text(encoding="utf-8")
    for line in re.findall(r'"([^"]*(?:companion|addon)[^"]*)"', text):
        assert "colour" not in line and "levelling" not in line and "/gf" not in line, line


def test_a_file_this_addon_cant_read_stops_at_its_stamp_so_nothing_in_it_can_break_the_load(monkeypatch):
    # a later format may call a helper this version hasn't got: the stamp's guard stops it before it runs
    core, guide = shipped_files(monkeypatch, "0.29.46", "Shipped Centaur", 100)

    def future(kind):
        return ("local _, ns = ...\n" + DF.stamp(kind, "0.31.0", fmt=9)
                + "ns.NoSuchHelper()\n")
    files = {"QuestsShipped.lua": core, "Quests.lua": future("quests"), "Data.lua": future("data"),
             "Prices.lua": future("prices"), "Status.lua": status_lua("0.31.0")}
    L, ns = boot(files, {"GuideDataShipped.lua": guide, "GuideData.lua": future("guide")})
    assert ns.qdbFrom == "shipped" and quest_name(ns) == "Shipped Centaur" and ns.qdb.steps.H.endswith("a101")
    text, tip, side = ns.DataMismatch()
    assert side == "new" and text == ns.MISMATCH_NEWER
    assert any("Data.lua, GuideData.lua, Prices.lua, Quests.lua" in t for t in tip.values())


def test_the_export_writes_the_format_the_installed_addon_reads(tmp_path, monkeypatch):
    """the whole way (addon.write_quests), into an addon that reads format 1 only, then one that reads both"""
    import sqlite3
    from wowgold import questdb, release, routeguard
    monkeypatch.setattr(questdb, "build", lambda *a, **k: dict(DB, steps={"H": "a100"}))
    monkeypatch.setattr(release, "shipped_route", lambda: None)
    monkeypatch.setattr(AD.A, "current_prices", lambda con: {"item_id": __import__("pandas").Series([2770])})
    monkeypatch.setattr(routeguard, "available", lambda: False)
    for k, (reads, stamped) in enumerate((((1, 1), 1), ((1, 2), 2), ((1, 3), 3))):
        dst = install(tmp_path / str(k), "0.29.116", reads={"quests": reads})
        AD.write_quests(sqlite3.connect(":memory:"), dst)
        assert f"ns.dataFormat.quests = {stamped};" in (dst / "Quests.lua").read_text(encoding="utf-8")


def test_an_addon_that_reads_only_the_format_before_gets_its_quests_in_it():
    db = dict(DB, steps={"H": "a100"})
    assert DF.write_format("quests", (1, 1)) == 1 and DF.write_format("quests", (1, 2)) == 2
    assert DF.write_format("quests", (1, 3)) == 3 and DF.write_format("quests", (4, 4)) is None and DF.write_format("data", (2, 2)) is None
    old, new = QD.render(db, 5, 1), QD.render(db, 5)
    assert "ns.dataFormat.quests = 1;" in old and "ns.dataFormat.quests = 3;" in new
    assert re.search(r"\d+:[\d.]+,[\d.]+", old) and "!" not in "".join(re.findall(r"^ns.qdb.npcs = .*?^}\)", old, re.M | re.S))
