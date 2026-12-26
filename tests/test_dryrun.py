"""The dry run (wowgold/dryrun.py) as a test: Goldfang loaded with the real installed data and a copy of the real
GoldfangDB, every view opened and every row clicked, a session's events fired. Skipped without a game install."""
import re
import shutil

import pytest
from pathlib import Path

pytest.importorskip("lupa.lua51")
from wowgold import dryrun  # noqa: E402

# memory after login (2026-11-27, the owner: "look into the memory test failure"): one limit of 10,500 KB was met by
# Goldfang with the owner's own saved data, which grows as they play (10,634 KB: 5.4 MB Goldfang, ~3 MB saved data,
# ~2 MB built from it). Now Goldfang's own, with no saved data (release plan: under 9 MB on a weaker PC), and with real
# saved data a looser bound; test_saved_data_at_its_caps_stays_bounded holds the saved data's part.
# OWN_KB: Goldfang's code and the data a release ships (2026-12-05, the owner: split the test "so it measures code, not
# the owner's day"): the repo's addon with release-data/'s Quests.lua and GuideData.lua and the source stubs for the
# companion's Data.lua and Prices.lua, no saved data (shipped_data below), the same on any PC at any hour. It was the
# installed files, rewritten hourly from the price feed and the owner's plan: 7,381 KB at 19:00 and 7,506 at 20:40 with
# no code change, over the 7,400 limit (7000 to 2026-12-01; the owner: "raise it to 7200" for the walking map,
# WalkData.lua, ~85 KB; 2026-12-03 at 7,209 with the data grown and Details > Class quests, the owner: "raise it, but
# look to see where we can optimize": then 6,984, the other side's service NPCs not decoded and the route's first-step
# kinds kept only where they aren't the accept). The shipped data measured 6,544 KB on 2026-12-05: 6,900 is that and
# ~5%, the same tight headroom as before (the owner sets this budget: raise it only on their word). Later that day
# 6,713 with the guide's items-wanted-soon list (ns.GuideSoonItems, ~160 KB: a table per route quest that wants items)
# 2026-12-06: 6,899 with the stutter fixes' caches (+21 KB) and the in-game timing to come; the owner: "Raise to 7,500
# KB" (asked between 7,200, keeping 6,900 and trimming, and 7,500: room for several releases)
OWN_KB = 7500
# FRESH_KB (2026-12-07, the memory pass, asked for ~500 KB of headroom under OWN_KB: 7,434 -> ~6,930 KB with the route's
# order packed, the guide's per-quest tables cut, the camps' names and the services' places kept smaller and the
# decoded records at their size; no change in what the addon does, tests/test_memory_pass.py): the fresh install pinned
# a little over that, so the headroom isn't spent unnoticed. Moved up with a feature that needs it, said in its commit
# 2026-12-11, the owner: "Sure raise it" (to 7,300 KB): the Details pages' new shapes, the tips and the crafted-item
# question took the fresh install to ~7,100; comparable addons use tens of MB, so room for a few releases
# 2026-12-14 (at 7,299 KB, the owner: "yes do the memory trim"): 7,033 KB, the quest data's other side and other
# classes dropped at login (ns.KeepYourPart), camps' elite names read without parsing their area, gathering nodes'
# zones when first asked for; the same answers, tests/test_memory_pass.py
FRESH_KB = 7300
# The installed (companion-written, live) files and the owner's saved data change by the hour as they play, so these
# are loose bounds: growth still shows (each run's figures are listed at the end of the test run: conftest's summary),
# a normal day's prices, plan and play don't fail the suite.
# LIVE_KB: the fresh install on the installed files, no saved data: 7,506 KB on 2026-12-05 at 20:40, 7,675 with the
# guide's soon items; ~210 KB less once the companion writes the price feed's posting rules compactly (0.29.33)
# 2026-12-19: 8,522 after login with the feed's version prices (264 KB in each of Normal and PvP's sets): 8,800
LIVE_KB = 8800
# REAL_KB: with the owner's saved data (12,000 to 2026-12-05, then met by the saved data's growth alone: 12,153-12,160 KB
# on your main and at 60, no code change; ~11,950 with the compact posting rules): ~15% over that
REAL_KB = 14000


def show_memory(request, what: str, limit: int, r: dict) -> None:
    """the run's memory after login, for the list at the end of the test run (conftest's pytest_terminal_summary)"""
    request.node.user_properties.append(("memory", f"{r['memory_kb']['after login']:,} KB after login (limit {limit:,}; {what})"))


@pytest.fixture(scope="module")
def shipped_data(tmp_path_factory):
    """An installed-looking addon folder with what a release ships and nothing of anyone's own: the companion's files as
    the source stubs (Data.lua, Prices.lua, Status.lua, Migrate.lua), release-data/'s quest data and the guide's part
    (as the CurseForge zip has it since 2026-12-07: dryrun.shipped_install)"""
    gf = dryrun.shipped_install(tmp_path_factory.mktemp("shipped"))
    if gf is None:
        pytest.skip("no release-data/ (run from the source)")
    return gf


@pytest.fixture(scope="module")
def real():
    try:
        return dryrun.discover()
    except (FileNotFoundError, OSError) as e:
        pytest.skip(f"no Forever install: {e}")


@pytest.mark.parametrize("n", [0, 1, 2, 3])
def test_dry_run_with_real_data_has_no_errors(request, real, n):
    """Your main without and with TSM, then with Goldfang Guide unticked (2026-11-29, the split), and your bank (or second)
    character: from the saved data (dryrun.runs_for)."""
    addon_dir, sv = real
    runs = list(dryrun.runs_for(sv).values())
    if n >= len(runs):
        pytest.skip("only one character in the saved data")
    kw = runs[n]
    r = dryrun.run(addon_dir, sv, **kw)
    show_memory(request, "live data and saved data", REAL_KB, r)
    assert r["errors"] == []
    assert r["odd"] == []
    assert all(r["panels"].values()), r["panels"]
    guided = kw.get("guide", True)   # (the map's pins and the party's routes are the guide's)
    assert r["coverage"]["row clicks"] > 20 and (r["coverage"]["maps with pins drawn"] > 0 or not guided)
    # learning and the party's routes played too (2026-11-22): walked, out of a cave, sent to the party and received.
    # Without the guide the walking's still learned (2026-11-29: shared whichever guide you follow)
    c = r["coverage"]
    assert c["stretches walked"] > 20 and c["ways out found"] >= 1, c
    if guided:
        assert c["party messages sent"] > 0 and c["from the party"] > 0 and c["ways out from the party"] >= 1, c
        assert any("Routes:" in line for line in r["chat"]), r["chat"]
    # memory budget (2026-11-15 pass: 11.0 MB -> 7.3 MB after load, the quest data as strings). 2026-11-16: 10.5 MB, as
    # the owner's data grew (saved data 2.7 MB with 6,400 live prices from Snipe auto-scan, now capped at 4,000; prices
    # for ~15,000 items), with the guide adding ~10 KB; after login is what the game keeps once Goldfang has pruned.
    # 2026-11-21 (the owner: "reduce memory so there's more headroom"): 10.2 MB -> 7.7 MB after login, the big data
    # tables packed (Pack.lua) and the guide's caches trimmed; then 7.0 MB with the live prices a string each ("do the
    # live prices too"), 6.3 MB with Data.lua's Snipe rows and mob values packed, 6.1 MB with its items, 5.8 MB with the rest built when first read; the budget stays where it was, so
    # that's the headroom
    assert r["memory_kb"]["after load"] < REAL_KB, r["memory_kb"]
    assert r["memory_kb"]["after login"] < REAL_KB, r["memory_kb"]


# 2026-11-22: situations the owner's characters never play (all Horde, mid-level, with the companion's data). Each:
# run()'s settings; "data": the generated files from the source stubs ("stubs": no companion, no install needed), the
# installed ones with no SavedVariables ("fresh") or with a copy of the real ones ("real", your main for "main");
# the row clicks and maps with pins it must reach; text the chat or the Next box must show, and must never show.
SCENARIOS = {
    # Goldfang on its own, a fresh install: the source stubs (no plan, prices or quest data) and no saved data. Fewer
    # clicks (most views only say they need the companion) and no pins (no quest data to pin)
    "addon-only": dict(data="stubs", kw={}, clicks=20, pins=0,
                       expect=["Companion data: none yet", "Leveling guide: no steps in the quest database"]),
    "addon-only, Alliance level 1": dict(data="stubs", kw=dict(char=("Pell", ""), race="Gnome", zone="Dun Morogh", level=1, new=True),
                                         clicks=20, pins=0, expect=["Companion data: none yet"]),
    # a character made today on a fresh install: no saved data, an empty quest log, no professions, no gold. The guide
    # starts at its first step; fewer clicks than your main's (no plan of its own yet). With the data a release ships
    # (the memory budget, OWN_KB: no install needed), and with the companion's installed files (LIVE_KB)
    "new level 1, fresh install": dict(data="shipped", kw=dict(char=("Newbie", ""), zone="Durotar", level=1, new=True),
                                       clicks=20, pins=1, expect=["Accept "], never=["nothing to do at your level here"]),
    "new level 1, fresh install, live data": dict(data="fresh", kw=dict(char=("Newbie", ""), zone="Durotar", level=1, new=True),
                                                  clicks=20, pins=1, expect=["Accept "], never=["nothing to do at your level here"]),
    # your main at the cap in a level 60 zone (the companion's data is from its lower level): the guide is off, or on
    # with Mount money's quests after 60 (2026-11-25, the paths collapsed: a Gold or Balanced path came over as
    # Levelling with Mount money on, and it carries on at 60)
    "level 60": dict(data="main", kw=dict(zone="Winterspring", level=60), clicks=20, pins=1,
                     expect_any=["Leveling guide: off at level 60", "Leveling guide: on"]),
    # an Alliance alt on your account: its first login (the companion's quest data may have only the Horde's steps:
    # then /gf check says so, never "nothing to do"), in its starting zone and in a city
    "Alliance level 1, Elwynn Forest": dict(data="real", kw=dict(char=("Pell", ""), race="Human", zone="Elwynn Forest", level=1, new=True),
                                            clicks=20, pins=1, never=["nothing to do at your level here"]),
    "Alliance level 30, Stormwind City": dict(data="real", kw=dict(char=("Brann", ""), race="Dwarf", zone="Stormwind City", level=30),
                                              clicks=20, pins=1),
}


def as_this_build_writes(addon_dir, tmp):
    """the installed folder, its Prices.lua in this build's form when an older companion wrote it (before 0.29.124: each
    version's price as "12718=6500", every posting rule in five fields; before 0.29.126: 250000 for 25e4, versions within
    3% together): the budget is for what this build's players load"""
    from wowgold import addon as W
    text = (Path(addon_dir) / "Prices.lua").read_text(encoding="utf-8")

    def versions(m):
        rows = re.findall(r'\\n(\d+)=([^\\"]*)', m.group(0))
        return "vars = " + W.render_vars({int(i): dict(x.split("=") for x in r.split(";")) for i, r in rows})

    def prices(m):
        def row(r):
            f = r.group(2).split(",")
            for i in (0, 1, 2, 5):
                if len(f) > i and f[i].isdigit():
                    f[i] = W.short(f[i])
            if len(f) > 3 and f[3]:
                f[3] = W.short_sold(float(f[3]))
            if len(f) > 6 and f[6]:
                f[6] = W.short_share(float(f[6]))
            return r.group(1) + ",".join(f)
        return re.sub(r"(\\n\d+=)([^\\\"]*)", row, m.group(0))
    if re.search(r"\\n\d+=\d{5}=\d", text):
        text = re.sub(r"vars = ns\.Packed\(\{.*?\}\)", versions, text, flags=re.S)
    text = re.sub(r"prices = ns\.Packed\(\{.*?\}\)", prices, text, flags=re.S)
    head, sep, rules = text.partition("ns.postRules = ")
    rules = re.sub(r"(?<=[=\t])\d+000(?=[\t\\])", lambda m: W.short(m.group(0)), rules)
    out = Path(tmp) / "Goldfang"
    shutil.copytree(addon_dir, out)
    guide = Path(addon_dir).parent / "Goldfang_Guide"
    if guide.is_dir():
        shutil.copytree(guide, Path(tmp) / "Goldfang_Guide")
    (out / "Prices.lua").write_text(head + sep + re.sub(r"\t0\t1(?=\\n)", "", rules), encoding="utf-8")
    # (spawn coordinates two characters each since 2026-12-22: questdb._sppack)
    q = (out / "Quests.lua").read_text(encoding="utf-8")
    for kind in ("npcs", "objects"):
        start = q.find(f"ns.qdb.{kind} = ns.Packed(")
        end = q.find("\n})", start)
        if start >= 0:
            q = q[:start] + re.sub(r"(?<=\t)\d+:[\d.]+,[\d.,]+(?:\|\d+:[\d.,]+)*", _packed, q[start:end]) + q[end:]
    (out / "Quests.lua").write_text(q, encoding="utf-8")
    # (the raid week's pattern in one line since 0.29.130: pricefeed.lockout_line)
    d = (out / "Data.lua").read_text(encoding="utf-8")
    row = r"\[(\d+)\] = \{\s*best = (\d),\s*lift = ([\d.]+),\s*weeks = (\d+),\s*\},\s*"
    (out / "Data.lua").write_text(re.sub(r"(?<=\titems = )\{\s*(?:" + row + r")+\}", lambda m: '"' + "".join(
        f"|{i}={b},{round(float(x) * 100)},{w}" for i, b, x, w in re.findall(row, m.group(0))) + '"', d), encoding="utf-8")
    return out


def _packed(m):
    from wowgold import questdb as Q
    sp = {}
    for part in m.group(0).split("|"):
        z, pts = part.split(":")
        v = [float(x) for x in pts.split(",")]
        sp[int(z)] = list(zip(v[::2], v[1::2]))
    return Q._sppack(sp)


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_dry_run_in_situations_your_characters_never_play(request, name, tmp_path):
    s = SCENARIOS[name]
    if s["data"] == "stubs":
        addon_dir, sv = dryrun.SRC, None
    elif s["data"] == "shipped":
        addon_dir, sv = request.getfixturevalue("shipped_data"), None
    else:
        addon_dir, sv = request.getfixturevalue("real")
        if s["data"] == "fresh":
            addon_dir, sv = as_this_build_writes(addon_dir, tmp_path), None
    kw = dict(s["kw"])
    if s["data"] == "main":
        kw = dict(list(dryrun.runs_for(sv).values())[0], **kw)
    r = dryrun.run(addon_dir, sv, **kw)
    assert r["errors"] == []
    assert r["odd"] == []
    assert all(r["panels"].values()), r["panels"]
    assert r["coverage"]["row clicks"] > s["clicks"], r["coverage"]
    assert r["coverage"]["maps with pins drawn"] >= s["pins"], r["coverage"]
    if s["pins"] == 0:
        assert r["coverage"]["maps with pins drawn"] == 0
    shown = "\n".join(dryrun.plain(c) for c in r["chat"] + r["texts"]["next box"])
    for t in s.get("expect", []):
        assert t in shown, t
    if s.get("expect_any"):
        assert any(t in shown for t in s["expect_any"]), s["expect_any"]
    for t in s.get("never", []):
        assert t not in shown, t
    assert not re.search(r"-\d+ (min|h) old", shown)   # the dry run's clock is after the data's (run())
    limit = {"stubs": OWN_KB, "shipped": FRESH_KB, "fresh": LIVE_KB}.get(s["data"], REAL_KB)
    show_memory(request, {"stubs": "no companion data", "shipped": "code and shipped data", "fresh": "live data"}.get(
        s["data"], "live data and saved data"), limit, r)
    if r["memory_kb"]["after login"] >= limit:   # (work spread over frames, still going when measured on a busy PC: 7,362
        # KB once for 7,296 every other time, 2026-12-23. Too much is too much twice, the second time with every search run
        # to its end: with the whole suite going, both read 7,307 half way through one, and 7,256 with it all done)
        r = dryrun.run(addon_dir, sv, **dict(kw, unsliced=True))
    assert r["memory_kb"]["after login"] < limit, (s["data"], limit, r["memory_kb"])


def test_hourly_check_puts_the_last_good_data_back_when_new_data_breaks_a_view(tmp_path):
    import shutil
    addon = tmp_path / "Goldfang"
    shutil.copytree(dryrun.SRC, addon)
    good = (addon / "Data.lua").read_bytes()
    before = dryrun.snapshot(addon)
    ok, msg = dryrun.check(addon, None, before)
    assert ok and msg.startswith("dry run ok")
    # new data the views can't handle: plan.advice is a string, not a table
    (addon / "Data.lua").write_text("local _, ns = ...\nns.data = { version = 1, generated = 0, plan = { advice = 'oops' }, items = {} }\n",
                                    encoding="utf-8")
    ok, msg = dryrun.check(addon, None, before)
    assert not ok and "FAILED (kept the last good data)" in msg
    assert (addon / "Data.lua").read_bytes() == good


def test_packed_and_lazy_tables_show_the_same_as_plain_ones(real, tmp_path):
    """2026-11-22: the same installed files read packed (as the game does) and with every packed and lazy table made
    a plain one first (dryrun.UNPACK): every view, row, click, tooltip and chat line the same; packed is only smaller.
    Both runs read one copy of the files (2026-12-05: the game writes the saved data on a /reload and the companion its
    files every hour, so two reads of the live files a minute apart could differ, and the test failed now and then)"""
    import shutil
    addon_dir, sv = real
    for name in ("Goldfang", "Goldfang_Guide"):
        if (addon_dir.parent / name).is_dir():
            shutil.copytree(addon_dir.parent / name, tmp_path / "AddOns" / name)
    addon_dir = tmp_path / "AddOns" / "Goldfang"
    if sv and sv.is_file():
        (tmp_path / "sv").mkdir()
        sv = Path(shutil.copy2(sv, tmp_path / "sv" / sv.name))
    kw = list(dryrun.runs_for(sv).values())[0]
    # unsliced (2026-12-05): on the PC's own clock a search run a slice a frame paused wherever the PC's load put it, so
    # the guide's step at the skip, the Next box's rows and the row clicks (75 packed against 73 plain) changed from run
    # to run and with the plain tables' speed: the same in game once each search ends, so neither run slices here
    a = dryrun.run(addon_dir, sv, unsliced=True, **kw)
    b = dryrun.run(addon_dir, sv, plain=True, unsliced=True, **kw)
    assert a["errors"] == [] and b["errors"] == []
    assert a["coverage"].pop("lazy tables built") > 0 and b["coverage"].pop("lazy tables built") == 0
    for k in ("views", "coverage", "texts", "chat", "calls", "odd"):
        assert a[k] == b[k], k
    assert a["memory_kb"]["after login"] < b["memory_kb"]["after login"] - 2000


def test_dry_run_plays_learning_with_no_saved_data():
    """The addon alone, a first login: walking, a cave, an NPC indoors, skips, the party's routes, /gf learned."""
    r = dryrun.run(dryrun.SRC, None)
    assert r["errors"] == [] and r["odd"] == []
    assert r["coverage"]["stretches walked"] > 20 and r["coverage"]["party messages sent"] > 0


def test_saved_data_at_its_caps_stays_bounded():
    """A player who plays all day: the activity log at its caps (5,000 minutes and 5,000 loot windows, a string each),
    4,000 live prices: what that holds in the game, and what's left of it after login's pruning (2026-11-27: at the
    old caps and a table a row it was ~10 MB)"""
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None)
    mem = L.eval("function() collectgarbage('collect'); return collectgarbage('count') end")
    before = mem()
    L.execute("""GoldfangDB = { minutes = {}, loot = {}, live = {} }
      for i = 1, 8000 do GoldfangDB.minutes[i] = { t = MOCK.now - 8000 + i, c = 'Tarn Ember-Realm', f = 60, x = 1234,
        m = 87, z = 'Stranglethorn Vale', s = 6, tp = 2, sn = 2 } end
      for i = 1, 8000 do GoldfangDB.loot[i] = { t = MOCK.now - 8000 + i, c = 'Tarn Ember-Realm', k = 'mob', coin = 120,
        z = 'Stranglethorn Vale', items = { [4306] = 2, [4338] = 1 }, n = { [1557] = 1 } } end
      for i = 1, 4000 do GoldfangDB.live[i] = '12345:' .. (MOCK.now - i) end
      MOCK.fire('ADDON_LOADED', 'Goldfang')""")
    assert L.execute("return #GoldfangDB.minutes") == 5000 and L.execute("return #GoldfangDB.loot") == 5000
    kb = mem() - before
    assert kb < 2500, kb
