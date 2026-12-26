"""The release ships the route the route guard played through and kept, the one the owner's game uses (2026-11-28, the
owner: "Sure"): it built its own afresh before, never played through, and on 2026-11-28 that route had an Undead stuck
at level 16. Without a checked route it refuses rather than ship one nobody played."""
import json
import os
import time

import pytest

from wowgold import release as R


def _route(folder, name, steps, age=0, jv=None):
    from wowgold import journey as JY
    p = folder / f"route_{name}.json"
    p.write_text(json.dumps({"steps": steps, "mins": {}, "jv": JY.VERSION if jv is None else jv}), encoding="utf-8")
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def test_the_newest_checked_route_is_the_one_shipped(tmp_path):
    _route(tmp_path, "old", {"H": "a1", "A": "a2"}, age=3600)
    _route(tmp_path, "new", {"H": "a1 a3", "H.all": "a1 a3 a4", "A": "a2"})
    assert R.checked_route(tmp_path) == {"H": "a1 a3", "H.all": "a1 a3 a4", "A": "a2"}


def test_no_checked_route_or_a_faction_missing_refuses(tmp_path):
    with pytest.raises(RuntimeError, match="no checked route"):
        R.checked_route(tmp_path)
    _route(tmp_path, "h", {"H": "a1"})
    with pytest.raises(RuntimeError, match="no A route"):
        R.checked_route(tmp_path)


def test_a_route_another_planner_version_built_refuses(tmp_path):
    # 2026-12-01: 0.29.4 to 0.29.9 shipped the route checked on 11-28; 0.29.9's own route changes were in none of them
    from wowgold import journey as JY
    _route(tmp_path, "stale", {"H": "a1", "A": "a2"}, jv=JY.VERSION - 1)
    with pytest.raises(RuntimeError, match="planner version"):
        R.checked_route(tmp_path)
    p = tmp_path / "route_stale.json"
    p.write_text(json.dumps({"steps": {"H": "a1", "A": "a2"}, "mins": {}}), encoding="utf-8")   # (no version: before 43)
    with pytest.raises(RuntimeError, match="before 43"):
        R.checked_route(tmp_path)


def test_a_given_route_is_the_quest_databases_with_the_left_out_quests_taken_out(monkeypatch):
    from wowgold import guide as G
    from wowgold import questdb as QD
    db = {"quests": {1: {"name": "Kill Boars"}, 2: {"name": "Legacy Reward: Warrior"}}}
    monkeypatch.setattr(G, "plan_minutes", lambda d: None)
    out = {q for q, x in db["quests"].items() if G.NOT_LEVELLING.match(x["name"])}
    assert out == {2}
    assert G.drop_quests("a1 c1 a2 t2 t1", out) == "a1 c1 t1"
    assert QD.build.__defaults__ is not None and "route_steps" in QD.build.__code__.co_varnames


# ------------------------------------------------------------------------------------------- every player's route
# 2026-12-02, the owner: "why would they rebuild the route, what's the benefit?", then yes: a player with QuestieDB had
# their companion plan its own route every hour, never played through (5 to 9 h slower to 60 overnight), and a player
# without it kept their first version's Quests.lua for good

def test_the_release_carries_its_route_and_the_quests_not_in_the_game(tmp_path, monkeypatch):
    from wowgold import journey as JY
    from wowgold import questie as Q
    monkeypatch.setattr(Q, "blacklist", lambda addons: {7, 3})
    p = R.route_file(tmp_path / R.ROUTE_FILE, {"H": "a1", "A": "a2"}, "addons")
    hit = R.shipped_route(p)
    assert hit == {"jv": JY.VERSION, "steps": {"H": "a1", "A": "a2"}, "notreal": [3, 7]}
    # (another planner's, or none carried: None, and the companion plans as before)
    p.write_text(json.dumps({**hit, "jv": JY.VERSION - 1}), encoding="utf-8")
    assert R.shipped_route(p) is None and R.shipped_route(tmp_path / "none.json") is None


def test_a_players_companion_follows_the_shipped_route(tmp_path, monkeypatch):
    from wowgold import addon as AD
    from wowgold import questdb as QD
    from wowgold import routeguard as RG
    import pandas as pd
    seen = {}

    def build(*a, **kw):
        seen.update(kw)
        return {}
    monkeypatch.setattr(QD, "build", build)
    monkeypatch.setattr(AD.A, "current_prices", lambda con: pd.DataFrame({"item_id": []}))
    shipped = {"steps": {"H": "a1"}, "notreal": [9]}
    monkeypatch.setattr(R, "shipped_route", lambda path=None: shipped)
    monkeypatch.setattr(RG, "available", lambda: False)                  # (a player's PC: no play-through)
    AD.write_quests(None, tmp_path)
    assert seen["route_steps"] == {"H": "a1"} and seen["not_in_game"] == [9] and seen["route_cache"] is None
    monkeypatch.setattr(RG, "available", lambda: True)                   # (the owner's: planned and judged there)
    AD.write_quests(None, tmp_path)
    assert seen["route_steps"] is None and seen["route_cache"] is not None


def test_each_version_puts_its_quest_data_in(tmp_path, monkeypatch):
    from pathlib import Path
    from wowgold import addon as AD
    from wowgold import paths as P
    res = tmp_path / "res"
    (res / "release").mkdir(parents=True)
    (res / "release" / "Quests.lua").write_text("-- 0.29.13's quests\n-- written by Goldfang 0.29.13\n", encoding="utf-8")
    (res / "release" / "GuideData.lua").write_text("-- 0.29.13's route\n", encoding="utf-8")
    dst = tmp_path / "AddOns" / "Goldfang"
    dst.mkdir(parents=True)
    (dst / "Quests.lua").write_text("-- 0.29.5's quests " + "x" * 5000, encoding="utf-8")   # (a full one: was kept)
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    monkeypatch.setattr(P, "resource_root", lambda: res)
    AD.install(Path(__file__).resolve().parents[1], {})
    # (since 2026-12-07 in the addon's shipped names, as the CurseForge zip has them; the companion's own Quests.lua is
    # the hourly run's and stays: the game uses the shipped one while it's older, wowgold.dataformat)
    shipped = (dst / "QuestsShipped.lua").read_text(encoding="utf-8")
    assert "-- 0.29.13's quests" in shipped and "-- written by Goldfang 0.29.13" in shipped and "UseCompanionQuests(\"0.29.13\")" in shipped
    assert "-- 0.29.13's route" in (dst.parent / "Goldfang_Guide" / "GuideDataShipped.lua").read_text(encoding="utf-8")
    assert (dst / "Quests.lua").read_text(encoding="utf-8").startswith("-- 0.29.5's quests")
    # a release build's, already in that form (the companion carries those since 2026-12-07): as it is
    (res / "release" / "Quests.lua").write_text(shipped, encoding="utf-8")
    AD.install(Path(__file__).resolve().parents[1], {})
    assert (dst / "QuestsShipped.lua").read_text(encoding="utf-8") == shipped


def test_a_route_quest_this_questiedb_hasnt_is_left_out():
    from wowgold import guide as G
    assert G.route_quests("z14 a12 c12+13 t7|9 s5 x99") == {12, 13, 7, 9, 5}
    assert G.drop_quests("a1 a2 c1 t1 t2", {2}) == "a1 c1 t1"


def test_a_quest_the_data_now_gives_objectives_gets_its_step_before_the_hand_in():
    # 2026-12-02: the route checked on QuestieDB 1.1.7 met 1.1.9, which gave Kits and Cats and Meet the Elders
    # objectives; the route had no step for them, so neither was ever handed in, nor the quests after them
    from wowgold import guide as G
    quests = {1: {"obj": {"n": [5]}}, 2: {"obj": {}}, 3: {"obj": {"o": [7]}}, 4: {"obj": {"i": [9]}}}
    assert G.fill_objectives("a1 a2 t1 t2 a3 c3 t3 a4 t4|2", quests) == "a1 a2 c1 t1 t2 a3 c3 t3 a4 c4 t4|2"
    assert G.fill_objectives("a1 c1+3 t1 t3", quests) == "a1 c1+3 t1 t3"     # (already done in a shared step)


def test_a_release_without_a_guide_stops_and_says_why():
    """2026-12-22, a review: an error while the steps were built was swallowed, and the release would ship quests with no guide"""
    R.need_guide({"steps": {"H": "a1", "A.Human": "a2"}})
    for db, say in (({"steps": {}, "guide_error": "KeyError: 'x'"}, "KeyError: 'x'"), ({"steps": {"H": "a1"}}, "for A")):
        with pytest.raises(RuntimeError, match=say):
            R.need_guide(db)


def test_a_players_guide_stays_when_a_new_one_cant_be_built(tmp_path, monkeypatch):
    from wowgold import addon as AD
    from wowgold import questdb as QD
    from wowgold import routeguard as RG
    import pandas as pd
    dst, guide = tmp_path / "Goldfang", tmp_path / AD.GUIDE_ADDON
    dst.mkdir(), guide.mkdir()
    (guide / "GuideData.lua").write_text("the one before", encoding="utf-8")
    db = {"steps": {}, "guide_error": "KeyError: 'x'"}
    monkeypatch.setattr(QD, "build", lambda *a, **kw: db)
    monkeypatch.setattr(QD, "render_parts", lambda *a: ("quests", "an empty guide"))
    monkeypatch.setattr(AD.A, "current_prices", lambda con: pd.DataFrame({"item_id": []}))
    monkeypatch.setattr(RG, "available", lambda: False)
    AD.write_quests(None, dst)
    assert (guide / "GuideData.lua").read_text(encoding="utf-8") == "the one before"
    assert (dst / "Quests.lua").read_text(encoding="utf-8") == "quests"
    db.pop("guide_error")
    AD.write_quests(None, dst)
    assert (guide / "GuideData.lua").read_text(encoding="utf-8") == "an empty guide"
