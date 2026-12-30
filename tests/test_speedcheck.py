"""The speed check (tools/speedcheck.py, 2026-12-04, the owner: "add the laggy build check"): work counted in Lua
instructions, the same every run; a build that does more than the last published one is refused at publishing."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("lupa.lua51")
from wowgold import dryrun as D  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


S = load("speedcheck")


def measured(work=None, worst=None, login=11000, session=13000, errors=()):
    return {"work": {"ADDON_LOADED + PLAYER_LOGIN": 12000, "Next box x10": 1400, "walk, minimap": 2000,
                     "tooltip every item": 50000, **(work or {})},
            "worst": {"walk, minimap": 220, "walk, map open": 180, **(worst or {})},
            "memory": {"after login": login, "after session": session}, "errors": list(errors)}


def test_the_count_is_the_same_every_run_and_walking_is_measured():
    a = D.run(D.SRC, None, count=True, walk=True)
    b = D.run(D.SRC, None, count=True, walk=True)
    assert a["errors"] == [] and a["work_k"] == b["work_k"] and a["worst_frame_k"] == b["worst_frame_k"]
    assert a["work_k"]["ADDON_LOADED + PLAYER_LOGIN"] > 0 and a["work_k"]["walk, minimap"] > 0
    assert set(a["worst_frame_k"]) == {"walk, minimap", "walk, map open"}
    # a plain dry run counts nothing and doesn't walk (its texts and the tests on them unchanged)
    c = D.run(D.SRC, None)
    assert c["work_k"] == {} and c["worst_frame_k"] == {}
    with pytest.raises(ValueError):
        D.run(D.SRC, None, count=True, profile="Next box")


def test_more_work_heavier_frames_and_more_memory_fail_and_small_changes_dont():
    old = {"x": measured()}
    assert S.compare(old, {"x": measured()}) == []
    # a little more (under 20%, or under ~2 ms): passes
    assert S.compare(old, {"x": measured(work={"Next box x10": 1550, "ADDON_LOADED + PLAYER_LOGIN": 12150})}) == []
    # a play moment 50% slower, a frame 40% heavier, memory 600 KB more: each named
    bad = S.compare(old, {"x": measured(work={"Next box x10": 2100}, worst={"walk, map open": 260}, session=13600)})
    assert len(bad) == 3 and any("Next box x10" in b for b in bad) and any("worst frame" in b for b in bad) \
        and any("after session" in b for b in bad)
    # the coverage sweeps (a tooltip for every item) aren't play: not checked
    assert S.compare(old, {"x": measured(work={"tooltip every item": 90000})}) == []
    # a frame over ~8 ms fails with nothing to compare with, and so do errors
    assert any("a frame does" in b for b in S.compare({}, {"x": measured(worst={"walk, minimap": 900})}))
    assert any("errors" in b for b in S.compare(old, {"x": measured(errors=["boom"])}))


def test_publishing_refuses_a_build_that_failed_and_checks_again_if_the_addon_changed(tmp_path, monkeypatch):
    P = load("publish_companion")
    monkeypatch.setattr(P.speedcheck, "DIST", tmp_path)
    monkeypatch.setattr(P.speedcheck, "source_hash", lambda root=None: "abc")
    ran = []

    def check(*a, **k):
        ran.append(1)
        return {"ok": False, "problems": ["walk, minimap: +60% work"], "source": "abc"}
    monkeypatch.setattr(P.speedcheck, "check", check)
    assert P.speed_ok("9.9.9") is False and ran == [1]   # not checked yet: run, failed
    assert P.speed_ok("9.9.9") is False and ran == [1]   # its saved result read, not run again
    assert P.speed_ok("9.9.9", slower_ok=True) is True
    (tmp_path / "speed-9.9.9.json").write_text(json.dumps({"ok": True, "problems": [], "source": "abc"}), encoding="utf-8")
    assert P.speed_ok("9.9.9") is True and ran == [1]
    monkeypatch.setattr(P.speedcheck, "source_hash", lambda root=None: "changed")   # the addon edited after the build
    assert P.speed_ok("9.9.9") is False and ran == [1, 1]


def test_the_build_to_beat_is_set_and_its_commit_exists():
    b = S.baseline()
    assert b and b["version"] and len(b["commit"]) == 40 and b["measured"]



def _snapshot(addon_dir, sv, tmp_path):
    """one copy of the live files for a test's runs: the game and the companion rewrite them while you play"""
    import shutil
    for name in ("Goldfang", "Goldfang_Guide"):
        if (addon_dir.parent / name).is_dir():
            shutil.copytree(addon_dir.parent / name, tmp_path / "AddOns" / name)
    if sv and sv.is_file():
        (tmp_path / "sv").mkdir()
        sv = Path(shutil.copy2(sv, tmp_path / "sv" / sv.name))
    return tmp_path / "AddOns" / "Goldfang", sv


def test_questing_in_a_camp_with_a_full_log_is_played_and_measured(tmp_path):
    # 2026-12-05, the owner's profiler at level 20 in the Barrens with 36 quests in the log: "the stutter seems to happen
    # after I kill a mob or loot it". The speed check plays it now (dryrun's CAMP): a full log, ten kills with their
    # target, fight, credit, XP, loot and bags, and a vein's tooltip, each moment counted
    try:
        addon_dir, sv = D.discover()
    except (FileNotFoundError, OSError) as e:
        pytest.skip(f"no Forever install: {e}")
    addon_dir, sv = _snapshot(addon_dir, sv, tmp_path)
    main = list(D.runs_for(sv).values())[0]
    kw = dict(main, zone="The Barrens", level=19)
    a = D.run(addon_dir, sv, count=True, camp=True, **kw)
    assert a["errors"] == []
    c = a["camp"]
    assert c["log"] >= 30 and c["kills"] == D.CAMP_KILLS and c["open"] > 0
    assert {"target", "fight", "kill", "looted", "bags settle", "hover a node"} <= set(c["moments"])
    assert "questing in a camp" in a["worst_frame_k"] and a["work_k"]["questing in a camp"] > 0
    # a kill and its loot coalesce: about one guide pass and one or two Next box redraws a kill, not two and four
    # (2026-12-05: a pass after the fight, another after the loot, and the box drawn by each and by its own timer)
    assert c["calls"].get("GuideRefreshLater", 0) <= 1.5 * c["kills"], c["calls"]
    assert c["calls"].get("RefreshTracker", 0) <= 2.5 * c["kills"], c["calls"]
    # the same every run (the speed check gates it)
    b = D.run(addon_dir, sv, count=True, camp=True, **kw)
    # (to a thousand instructions, ~0.01 ms, well under the gate's 20% and ~2 ms: 2026-12-06, the merged stutter caches
    # left logout at 3k one run and 4k the next, a table's iteration order between two Lua states)
    assert set(b["work_k"]) == set(a["work_k"])
    assert all(abs(b["work_k"][k] - a["work_k"][k]) <= 1 for k in a["work_k"]), (a["work_k"], b["work_k"])
    assert b["worst_frame_k"] == a["worst_frame_k"]


def test_more_frames_over_a_millisecond_fail():
    # 2026-12-05, the owner's profiler: "over 1 ms 155x" in 30 s running round the Barrens. The speed check counts the
    # frames over ~1 ms while running around and in a camp, and a build with a quarter more (and 10 more) fails
    old = {"x": dict(measured(), busy={"running around": 100})}
    assert S.compare(old, {"x": dict(measured(), busy={"running around": 108})}) == []
    bad = S.compare(old, {"x": dict(measured(), busy={"running around": 140})})
    assert len(bad) == 1 and "frames over ~1 ms" in bad[0]
    assert S.compare({"x": measured()}, {"x": dict(measured(), busy={"running around": 140})}) == []   # (nothing before)


def test_running_around_with_a_full_log_is_played_and_measured(tmp_path):
    # 2026-12-05, the owner at level 21 in the Barrens: "seems I'm still seeing lagg" (Goldfang over 1 ms 155 times in
    # 30 s, peaks of 15 ms, running about). dryrun's AROUND: three minutes' running from one of the log's mob camps to the
    # next with a full log, the Next box and the minimap's route, nameplates, the mouse over mobs, the log's updates, a
    # loot and two NPC stops, 30 frames a second, each frame counted
    try:
        addon_dir, sv = D.discover()
    except (FileNotFoundError, OSError) as e:
        pytest.skip(f"no Forever install: {e}")
    # (both runs on one copy of the live files: the game and the companion rewrite them while you play)
    import shutil
    for name in ("Goldfang", "Goldfang_Guide"):
        if (addon_dir.parent / name).is_dir():
            shutil.copytree(addon_dir.parent / name, tmp_path / "AddOns" / name)
    addon_dir = tmp_path / "AddOns" / "Goldfang"
    if sv and sv.is_file():
        (tmp_path / "sv").mkdir()
        sv = Path(shutil.copy2(sv, tmp_path / "sv" / sv.name))
    main = list(D.runs_for(sv).values())[0]
    kw = dict(main, zone="The Barrens", level=21, race="Tauren")
    a = D.run(addon_dir, sv, count=True, around=True, **kw)
    assert a["errors"] == []
    r = a["around"]
    assert r["log"] >= 30 and r["frames"] >= D.AROUND_SECS * D.AROUND_FPS   # (and the settle before)
    assert {"running", "events", "at an NPC"} <= set(r["moments"])
    assert "running around" in a["worst_frame_k"] and a["work_k"]["running around"] > 0
    assert a["busy_frames"]["running around"] == r["over"][0]
    # the same every run (the speed check gates it)
    b = D.run(addon_dir, sv, count=True, around=True, **kw)
    # (to a thousand instructions, ~0.01 ms, well under the gate's 20% and ~2 ms: 2026-12-06, the merged stutter caches
    # left logout at 3k one run and 4k the next, a table's iteration order between two Lua states)
    assert set(b["work_k"]) == set(a["work_k"])
    assert all(abs(b["work_k"][k] - a["work_k"][k]) <= 1 for k in a["work_k"]), (a["work_k"], b["work_k"])
    assert b["worst_frame_k"] == a["worst_frame_k"] and b["busy_frames"] == a["busy_frames"]


def test_the_owners_stutter_and_the_worst_case_are_played_quest_items_usable_items_and_a_dungeon_run(tmp_path):
    # 2026-12-06, the owner's profiler at 23 round Camp Taurajo, "getting stutters": ~15 quest items in the bags, the
    # item button showing (items with a use), Dungeon quests on with Wailing Caverns planned. None of it was in the
    # speed check's play, so none of what it costs was counted. Every levelling character's camp and run has them now,
    # and the stress character (dryrun.STRESS) has everything at once: a full 40-quest log with gray, finished, timed,
    # escort and failed ones, every display option on, the world map open
    try:
        addon_dir, sv = D.discover()
    except (FileNotFoundError, OSError) as e:
        pytest.skip(f"no Forever install: {e}")
    sc = S.scenarios(sv)
    assert "Tauren, The Barrens, level 23" in sc and sc["stress: full log, everything on"]["play"] is D.STRESS
    assert set(D.STRESS) <= set(D.PLAY_STATE)
    addon_dir, sv = _snapshot(addon_dir, sv, tmp_path)
    main = list(D.runs_for(sv).values())[0]
    a = D.run(addon_dir, sv, count=True, camp=True, **dict(main, zone="The Barrens", level=23, race="Tauren", play=D.STRESS))
    assert a["errors"] == []
    held = a["camp"]["held"]
    assert a["camp"]["log"] == 40 and held["questItems"] >= 10 and held["usable"] >= 5 and held["run"] > 0
    assert held["failed"] == 1 and held["done"] >= 5
    # the realistic one: quest items and a run, a log near the owner's
    b = D.run(addon_dir, sv, count=True, camp=True, **dict(main, zone="The Barrens", level=23, race="Tauren"))
    assert b["errors"] == [] and b["camp"]["held"]["questItems"] >= 5 and b["camp"]["held"]["usable"] >= 1
    assert b["camp"]["held"]["run"] > 0


def test_a_characters_saved_state_can_be_played():
    # (a character's log, bags and settings go straight in: run(play=...), the one way a character's state comes in,
    # a snapshot saved at logout's too: wowgold.replay.play_of)
    st = D.play_state(log=[{"id": 1, "done": True}, {"id": 2, "failed": True, "title": "Two", "objectives": [
                          {"have": 1, "need": 8, "done": False, "type": "monster", "text": "1/8 Boar slain"}]}],
                      bags={"2589": 20}, settings={"bagsRow": True}, mapOpen=True, map=1413, x=52.3, y=31.1)
    assert st == {"log": [{"id": 1, "done": True}, {"id": 2, "failed": True, "title": "Two", "objectives": [
                      {"have": 1, "need": 8, "done": False, "type": "monster", "text": "1/8 Boar slain"}]}],
                  "logSize": 2, "bags": {2589: 20}, "settings": {"bagsRow": True}, "mapOpen": True, "map": 1413,
                  "x": 52.3, "y": 31.1}
    with pytest.raises(ValueError):
        D.play_state(bagz={})
    with pytest.raises(ValueError):
        D.play_state(log=[{"id": 1, "dun": True}])
    with pytest.raises(ValueError):
        D.play_state(map="1413")
    # the test client from it, before the addon loads: the log with its counts, the bags, the spot, the settings
    L = D.runtime()
    L.execute(D.GAME)
    D.identity(L, ("Tarn", "Ember"), "The Barrens")
    D.setup_play(L, st)
    assert L.eval("#MOCK.qlog") == 2 and L.eval("MOCK.qlog[2].failed") is True and L.eval("MOCK.qlog[2].title") == "Two"
    assert L.eval("MOCK.qlog[2].objectives[1].numFulfilled") == 1 and L.eval("MOCK.mapID") == 1413
    assert L.eval("MOCK.counts[2589]") == 20 and L.eval("GoldfangDB.settings.bagsRow") is True
    # the play's own knobs alone (STRESS's kind) leave the client as it is
    L2 = D.runtime()
    L2.execute(D.GAME)
    D.setup_play(L2, {"logSize": 40, "gray": 6, "mapOpen": True})
    assert L2.eval("GoldfangDB") is None


def test_a_scene_that_fails_is_measured_again_at_other_load_timings_and_each_versions_best_compared(monkeypatch):
    """2026-12-14: questing in a camp read 691.6 or 839.7 ms in both 0.29.85 and 0.29.86 by the work a file did at load
    (the owner: "yes fix the speed check")"""
    from pathlib import Path
    import speedcheck as SC
    sc = "Orc, The Barrens, level 19"
    def m(work, busy):
        return {sc: {"work": {"questing in a camp": work}, "worst": {"questing in a camp": 400}, "busy": {"questing in a camp": busy},
                     "memory": {}, "errors": []}}
    old, new = m(69160, 228), m(83980, 313)
    assert SC.compare(old, new)                                     # (+21% and more busy frames: fails as measured)
    runs = {"new": {2000: (83910, 315), 20000: (83910, 311), 200000: (69170, 227)},
            "old": {2000: (69160, 228), 20000: (83970, 313), 200000: (69160, 228)}}
    def fake_measure(src, addon_dir, sv, only=None, shift=0, zones=None):
        w, b = runs["new" if src == SC.D.SRC else "old"][shift]
        return m(w, b)
    monkeypatch.setattr(SC, "measure", fake_measure)
    again = SC.settle(old, new, Path("old"), None, None)
    assert again == [sc] and SC.compare(old, new) == []           # (each version's best: the same)
    # a real slowdown stays slower at every timing
    old, new = m(69160, 228), m(83980, 313)
    runs["new"] = {k: (83980, 313) for k in SC.SHIFTS}
    SC.settle(old, new, Path("old"), None, None)
    assert SC.compare(old, new)


def test_a_build_that_goes_to_another_zone_is_compared_with_the_last_one_going_there_too(monkeypatch):
    """2026-12-28: a change of which zone is next walked the test character to Ashenvale, not round the Barrens: +236% on
    one moment, with the last build just as heavy on that step"""
    from pathlib import Path
    import speedcheck as SC
    sc, walk = "Tauren, The Barrens, level 23", "walk, minimap"
    slower = [0]
    def fake_measure(src, addon_dir, sv, only=None, shift=0, zones=None):
        new = src == SC.D.SRC
        to = [331] if new else (zones or {}).get(sc, {}).get(walk, [17])
        w = (14000 if to == [331] else 9000) + (slower[0] if new else 0)
        return {sc: {"work": {walk: w}, "worst": {walk: w // 40}, "busy": {}, "memory": {}, "errors": [], "zones": {walk: to}}}
    monkeypatch.setattr(SC, "measure", fake_measure)
    for more, fails in ((0, False), (5000, True)):                 # (and code that is slower still fails there)
        slower[0] = more
        old, new = fake_measure(Path("old"), None, None), fake_measure(SC.D.SRC, None, None)
        assert SC.compare(old, new)
        assert SC.settle(old, new, Path("old"), None, None) == [sc]
        assert bool(SC.compare(old, new)) is fails


def test_another_runs_zones_can_be_chosen_here():
    from lupa import LuaRuntime
    L = LuaRuntime(unpack_returned_tuples=True)
    L.execute("""MOCK = { moment = "walk" }
      ns = { GuideChooseZone = function(legs) return legs.a, "here", legs.b end }
      legs = { a = { area = 17 }, b = { area = 331 } }""")
    put = L.eval(D.ZONES)
    put(L.eval("ns"), L.eval('{ walk = { 17, 331 }, gone = { 999 } }'))
    said = lambda: [L.eval("(ns.GuideChooseZone(legs))").area for _ in range(3)]
    assert said() == [17, 331, 331]                    # (each in its turn, the last from then on)
    L.execute('MOCK.moment = "gone"')
    assert said() == [17, 17, 17]                      # (not open here: as chosen)
    L.execute('MOCK.moment = "other"')
    assert said() == [17, 17, 17]
    assert list(L.eval("MOCK.zonesTo.walk").values()) == [17, 331, 331]


def test_a_skip_on_another_quest_is_only_held_to_its_limit():
    """2026-12-26: an escort now held put another quest first, and "skip twice" read 86% slower: the way to that one's
    place looked for, further off. On the same quest it's compared as anything is; on another, it only mustn't be long"""
    old = {"x": dict(measured(work={S.SKIP: 5300}), skip="Escort Tarn / Accept A Lost Page")}
    same = {"x": dict(measured(work={S.SKIP: 8100}), skip="Escort Tarn / Accept A Lost Page")}
    other = {"x": dict(measured(work={S.SKIP: 8100}), skip="Accept A Lost Page / Kill Boars")}
    long = {"x": dict(measured(work={S.SKIP: 10100}), skip="Accept A Lost Page / Kill Boars")}
    assert len(S.compare(old, same)) == 1
    assert S.compare(old, other) == []
    assert len(S.compare(old, long)) == 1
