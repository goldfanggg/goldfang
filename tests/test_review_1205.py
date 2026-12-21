"""Fixes from the 2026-12-05 review of everything since 0.25 (the owner: "Do 1 and 2", the bug review before testers)."""
import re

from wowgold import companion as CO, dryrun as DR, share as S
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_guide import SETUP


def test_the_dry_runs_snapshot_keeps_the_guides_data_too(tmp_path):
    g, gd = tmp_path / "Goldfang", tmp_path / "Goldfang_Guide"
    g.mkdir()
    gd.mkdir()
    (g / "Quests.lua").write_text("old core", encoding="utf-8")
    (gd / "GuideData.lua").write_text("old guide", encoding="utf-8")
    before = DR.snapshot(g)
    assert before[DR.GUIDE_DATA] == b"old guide"
    (gd / "GuideData.lua").write_text("new, broken", encoding="utf-8")
    for n, b in before.items():   # (as check() puts it back)
        (g / n).write_bytes(b)
    assert (gd / "GuideData.lua").read_text(encoding="utf-8") == "old guide"


def test_an_update_that_adds_files_is_told_apart(tmp_path):
    g = tmp_path / "Goldfang"
    g.mkdir()
    (g / "Goldfang.toc").write_text("## Title: Goldfang\nCore.lua\n# a comment\n", encoding="utf-8")
    old = CO.toc_files(tmp_path)
    assert old == {"Goldfang/", "Goldfang/Core.lua"}
    (g / "Goldfang.toc").write_text("## Title: Goldfang\nCore.lua\nWalk.lua\n", encoding="utf-8")
    (tmp_path / "Goldfang_Guide").mkdir()
    (tmp_path / "Goldfang_Guide" / "Goldfang_Guide.toc").write_text("Guide.lua\n", encoding="utf-8")
    assert CO.toc_files(tmp_path) - old == {"Goldfang/Walk.lua", "Goldfang_Guide/", "Goldfang_Guide/Guide.lua"}


def test_an_addon_that_couldnt_be_put_in_the_game_folder_is_said(tmp_path):
    assert CO.sync_problem(tmp_path) == ""
    CO.sync_failed(tmp_path, "PermissionError: [WinError 5] Access is denied")
    said = CO.sync_problem(tmp_path)
    # (2026-12-19: in plain words, no exception text or folder paths)
    assert "Couldn't update the Goldfang addon in your game folder. Windows wouldn't let" in said and "WinError" not in said
    CO.sync_failed(tmp_path, None)
    assert CO.sync_problem(tmp_path) == ""


def test_share_state_is_written_whole_and_keeps_its_id(tmp_path):
    s = S.state(tmp_path)
    s["last"] = {"loot": 5}
    S.save_state(s, tmp_path)
    assert not list((tmp_path / "data").glob("*.tmp"))
    again = S.state(tmp_path)
    assert again["install"] == s["install"] and again["last"] == {"loot": 5}


def _news():
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.execute("local ns = ...; ns.WHATS_NEW = { ['0.29.30'] = { 'a', 'b' }, ['0.29.9'] = { 'c' }, ['0.29.10'] = { 'd' },"
              " ['0.25.0'] = { 'e' } }", ns)
    return L, ns


def test_whats_new_shows_every_version_since_the_one_you_saw():
    L, ns = _news()
    assert ns.VersionNewer("0.29.10", "0.29.9") and not ns.VersionNewer("0.29.9", "0.29.10")
    lines = [str(x) for x in ns.WhatsNewLines("0.29.30", "0.29.9").values()]
    # newest first, each version named when there's more than one; not 0.29.9 itself (seen) nor 0.25.0
    plain = [re.sub(r"\|c\w{8}|\|r|^- ", "", l).lstrip("- ").strip() for l in lines]
    assert plain == ["0.29.30", "a", "b", "0.29.10", "d"]
    one = [str(x) for x in ns.WhatsNewLines("0.29.30", None).values()]
    assert len(one) == 2 and one[0].endswith("a")                   # (none seen: this version's alone)
    assert len(ns.WhatsNewLines("0.29.30", "0.29.30")) == 0


# ------------------------------------------------------------------ "fix all" (the owner, 2026-12-05): the rest of the review
def test_a_try_out_manifest_keeps_its_own_issue_time():
    # with update_url taken out again, Stable's latest.json isn't "older than one seen before"
    import time as _t
    from tests.test_updater import PUB, URL, fetcher, signed
    from wowgold import updater as U
    now = int(_t.time())
    seen = {"issued": now - 7200}
    U.check_track("0.24.0", url=URL, fetch=fetcher(signed(issued=now)), public_key=PUB, seen=seen)
    assert seen["issued_url"] == now and seen["issued"] == now - 7200
    assert U.check_track("0.24.0", fetch=fetcher(signed(issued=now - 3600)), public_key=PUB, seen=seen)


def test_a_quest_just_handed_in_counts_as_done_before_the_game_marks_it():
    from tests.test_guide import boot_with_steps
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("MOCK.gametime = 1000")
    assert not ns.QuestDone(100)
    L.execute("MOCK.fire('QUEST_TURNED_IN', 100, 0, 0)")
    assert ns.QuestDone(100)                       # (its follow-up offered at once: the quest before it is done)
    L.execute("MOCK.gametime = 1010")
    assert not ns.QuestDone(100)                   # (the game's own flag from then on; a repeatable one isn't flagged)


def test_a_quest_starting_item_in_your_bags_makes_the_next_pass_a_whole_one():
    from tests.test_guide import DB, _q, boot_with_steps
    quests = {**DB["quests"], 105: _q("Wanted Poster Drop", 25, None, obj={"n": [20]}, start={"i": [5000]})}
    L, ns = boot_with_steps("z400 a100 c100 t100 c105 t105", quests=quests)
    assert ns.GuideStartItem(105) == 5000
    ns.GuideInvalidate()
    ns.GuideSteps(3)
    before = ns.GuideMemo().fp
    L.execute("MOCK.counts[5000] = 1")
    assert ns.GuideMemo().fp == before
    ns.GuideRefreshLater()
    for t in range(200):
        ns.GuideTick(1000 + t * 0.02)
        if not ns.GuideRefreshBusy():
            break
    ns.GuideSteps(3)
    assert ns.GuideMemo().fp != before and "5000" in ns.GuideMemo().fp
