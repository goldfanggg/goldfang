"""The tray icon's tooltip (2026-12-20, the companion review: it said only "Goldfang: last run 15:58 ok"): when the last
update was and your plan now, as the window shows it, within Windows' 127 characters."""
import json
import time

from wowgold import companion as C


def _write(root, run=None, plan=None):
    (root / "work").mkdir(parents=True, exist_ok=True)
    if run is not None:
        (root / "work" / "companion-run.json").write_text(json.dumps(run), encoding="utf-8")
    if plan is not None:
        (root / "work" / "plan_now.json").write_text(json.dumps(plan), encoding="utf-8")


def test_before_any_update_it_says_so(tmp_path):
    assert C.tray_tip(tmp_path) == "Goldfang: getting your first prices and plan ready"


def test_it_shows_the_plan_now(tmp_path):
    _write(tmp_path, {"t": int(time.time()), "ok": True},
           {"char": "Testchar", "goal": "Your mount", "need": 1_250_000, "ready": False, "hours": 6.4,
            "best": {"title": "Mining in Badlands", "gph": 452_000}, "flips": 3})
    tip = C.tray_tip(tmp_path)
    lines = tip.split("\n")
    assert lines[0].startswith("Goldfang: updated ") and ("AM" in lines[0] or "PM" in lines[0])
    assert lines[1] == "Best now: 45g an hour, Mining in Badlands"
    assert lines[2] == "Your mount: 125g to go, about 6 hours"
    assert lines[3] == "3 flips waiting"
    assert len(tip) <= C.TIP_MAX


def test_a_failed_update_and_a_long_plan_still_fit(tmp_path):
    _write(tmp_path, {"t": int(time.time()), "ok": False},
           {"goal": "G" * 200, "need": 10, "ready": True, "best": {"title": "T" * 200, "gph": 10 ** 9}, "flips": 1})
    tip = C.tray_tip(tmp_path)
    assert tip.startswith("Goldfang: the last update didn't finish") and len(tip) <= C.TIP_MAX
