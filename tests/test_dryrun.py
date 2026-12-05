"""The dry run (wowgold/dryrun.py) as a test: Goldfang loaded with the real installed data and a copy of the real
GoldfangDB, every view opened and every row clicked, a session's events fired. Skipped without a game install."""
import re

import pytest

pytest.importorskip("lupa.lua51")
from wowgold import dryrun  # noqa: E402

# memory after login (2026-11-27, the owner: "look into the memory test failure"): one limit of 10,500 KB was met by
# Goldfang with the owner's own saved data, which grows as they play (10,634 KB: 5.4 MB Goldfang, ~3 MB saved data,
# ~2 MB built from it). Now Goldfang's own, with no saved data (release plan: under 9 MB on a weaker PC), and with real
# saved data a looser bound; test_saved_data_at_its_caps_stays_bounded holds the saved data's part
OWN_KB = 7400   # (7000 to 2026-12-01; the owner: "raise it to 7200" for the walking map, WalkData.lua, ~85 KB;
#   2026-12-03 at 7,209 with the data grown and Details > Class quests, the owner: "raise it, but look to see where we
#   can optimize"): then 6,984, the other side's service NPCs not decoded and the route's first-step kinds kept only
#   where they aren't the accept)
REAL_KB = 12000


@pytest.fixture(scope="module")
def real():
    try:
        return dryrun.discover()
    except (FileNotFoundError, OSError) as e:
        pytest.skip(f"no Forever install: {e}")


@pytest.mark.parametrize("n", [0, 1, 2, 3])
def test_dry_run_with_real_data_has_no_errors(real, n):
    """Your main without and with TSM, then with Goldfang Guide unticked (2026-11-29, the split), and your bank (or second)
    character: from the saved data (dryrun.runs_for)."""
    addon_dir, sv = real
    runs = list(dryrun.runs_for(sv).values())
    if n >= len(runs):
        pytest.skip("only one character in the saved data")
    kw = runs[n]
    r = dryrun.run(addon_dir, sv, **kw)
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
                       expect=["Companion data: none yet", "Levelling guide: no steps in the quest database"]),
    "addon-only, Alliance level 1": dict(data="stubs", kw=dict(char=("Pell", ""), race="Gnome", zone="Dun Morogh", level=1, new=True),
                                         clicks=20, pins=0, expect=["Companion data: none yet"]),
    # a character made today on a fresh install: no saved data, an empty quest log, no professions, no gold. The guide
    # starts at its first step; fewer clicks than your main's (no plan of its own yet)
    "new level 1, fresh install": dict(data="fresh", kw=dict(char=("Newbie", ""), zone="Durotar", level=1, new=True),
                                       clicks=20, pins=1, expect=["Accept "], never=["nothing to do at your level here"]),
    # your main at the cap in a level 60 zone (the companion's data is from its lower level): the guide is off, or on
    # with Mount money's quests after 60 (2026-11-25, the paths collapsed: a Gold or Balanced path came over as
    # Levelling with Mount money on, and it carries on at 60)
    "level 60": dict(data="main", kw=dict(zone="Winterspring", level=60), clicks=20, pins=1,
                     expect_any=["Levelling guide: off at level 60", "Levelling guide: on"]),
    # an Alliance alt on your account: its first login (the companion's quest data may have only the Horde's steps:
    # then /gf check says so, never "nothing to do"), in its starting zone and in a city
    "Alliance level 1, Elwynn Forest": dict(data="real", kw=dict(char=("Pell", ""), race="Human", zone="Elwynn Forest", level=1, new=True),
                                            clicks=20, pins=1, never=["nothing to do at your level here"]),
    "Alliance level 30, Stormwind City": dict(data="real", kw=dict(char=("Brann", ""), race="Dwarf", zone="Stormwind City", level=30),
                                              clicks=20, pins=1),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_dry_run_in_situations_your_characters_never_play(request, name):
    s = SCENARIOS[name]
    if s["data"] == "stubs":
        addon_dir, sv = dryrun.SRC, None
    else:
        addon_dir, sv = request.getfixturevalue("real")
        if s["data"] == "fresh":
            sv = None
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
    assert r["memory_kb"]["after login"] < (OWN_KB if s["data"] in ("stubs", "fresh") else REAL_KB), r["memory_kb"]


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


def test_packed_and_lazy_tables_show_the_same_as_plain_ones(real):
    """2026-11-22: the same installed files read packed (as the game does) and with every packed and lazy table made
    a plain one first (dryrun.UNPACK): every view, row, click, tooltip and chat line the same; packed is only smaller."""
    addon_dir, sv = real
    kw = list(dryrun.runs_for(sv).values())[0]
    a = dryrun.run(addon_dir, sv, **kw)
    b = dryrun.run(addon_dir, sv, plain=True, **kw)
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
