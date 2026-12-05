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
