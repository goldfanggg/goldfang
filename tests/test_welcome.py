"""The welcome and What's new windows (Welcome.lua, 2026-11-29) and the sharing answer's way to the companion."""
import pytest

from wowgold import companion as C

lupa = pytest.importorskip("lupa.lua51")


def _boot():
    from tests.test_guide import boot
    return boot()


def test_a_new_character_gets_the_welcome_and_start_needs_a_sharing_answer():
    L, ns = _boot()
    L.execute("local ns = ...; ns.db.welcomeDone = nil; ns.db.guideSetup = nil; ns.db.guidePath = nil", ns)
    ns.WelcomeDue()
    assert L.eval("GoldfangWelcomeFrame and GoldfangWelcomeFrame:IsShown()")
    ns.ShareChoose("levelling")
    c = L.eval("GoldfangDB").shareChoice
    assert c.choice == "levelling" and c.t > 0


def test_whats_new_shows_once_for_a_version_and_asks_about_sharing_once():
    L, ns = _boot()
    L.execute("local ns = ...; ns.db.welcomeDone = { [ns.PlayerName()] = true }; ns.db.whatsNewSeen = nil;"
              " ns.data = ns.data or {}; ns.db.shareChoice = nil", ns)
    L.execute("local ns = ...; local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata;"
              " ns.WHATS_NEW[meta and meta('Goldfang', 'Version') or '?'] = { 'a line' }", ns)
    ns.WelcomeDue()
    assert L.eval("GoldfangWhatsNewFrame and GoldfangWhatsNewFrame:IsShown()")
    L.execute("GoldfangWhatsNewFrame:Hide()")
    ns.WelcomeDue()                                     # (seen: not again)
    assert not L.eval("GoldfangWhatsNewFrame:IsShown()")


def test_the_companion_takes_the_newest_sharing_choice(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    C.write_settings(tmp_path, {"share": {"enabled": False}})
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": "levelling", "t": 1000}}) == "levelling"
    s = C.read_settings(tmp_path)
    assert s["share"]["enabled"] is True and s["share"]["levelling"] is True and s["share"]["prices"] is False
    # (an older in-game answer, or "later", changes nothing; a choice made in the companion since wins)
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": "none", "t": 999}}) is None
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": "later", "t": 5000}}) is None
    C.write_settings(tmp_path, C.chosen_here(C.read_settings(tmp_path)))
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": "none", "t": 2000}}) is None
    assert C.read_settings(tmp_path)["share"]["enabled"] is True


def test_an_in_game_answer_dated_ahead_doesnt_beat_the_companion(tmp_path):
    # 2026-12-02, the security review: any addon can write GoldfangDB.shareChoice; one dated far ahead won over every
    # later choice made in the companion, so turning sharing off there never stuck
    import time
    from wowgold import companion as C
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": "all", "t": 9999999999}}) is None
    assert C.apply_share_choice(tmp_path, {"shareChoice": {"choice": "all", "t": int(time.time()) - 5}}) == "all"


def test_the_newest_whats_new_is_short_lines_for_players():
    # 2026-12-02, the owner: the release notes were "a lot of information that's not useful to an end user ... summarize
    # it into something like 'Next box logic updated'"; the Discord post is made from these lines (tools/release_post.py)
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang" / "Welcome.lua").read_text(encoding="utf-8")
    toc = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8")
    v = re.search(r"^## Version:\s*(\S+)", toc, re.M).group(1)
    m = re.search(r'\["' + re.escape(v) + r'"\]\s*=\s*\{(.*?)\n\s*\},', text, re.S)
    assert m, f"no What's new lines for {v} (Welcome.lua's ns.WHATS_NEW): the release post is made from them"
    if m:
        for line in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)):
            assert len(line) <= 90, line


def test_whats_new_title_says_the_version():
    """2026-12-05, the owner: the version on the What's new window, so it's clear (a top-right label was hidden under
    the title bar)"""
    L, ns = _boot()
    L.execute("C_AddOns = { GetAddOnMetadata = function() return '9.8.7' end }")
    L.execute("local ns = ...; ns.WHATS_NEW['9.8.7'] = { 'a line' }", ns)
    ns.WhatsNewOpen(True)
    assert L.eval("GoldfangWhatsNewFrame.bar.title:GetText()") == "What's new in 9.8.7"
    L.execute("C_AddOns = nil")
