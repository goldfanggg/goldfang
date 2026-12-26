"""Goldfang on its own (release plan section 6): no Data.lua from the companion. Setup, what works, and Details
sections that say what they need; and the release package keeps your names out."""
from wowgold import release as R
from tests.test_addon_lua import load_addon
from tests.test_alts_raid_review import line, tab


def _boot():
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_today_has_setup_and_what_works_without_the_companion():
    L, ns = _boot()
    rows = [line(d) for d in tab(L, "today")]
    assert rows[0].startswith("Set up Goldfang") and any(r.startswith("Pick a goal: Mount at 40 suggested") for r in rows)
    # 2026-11-22 ("pick with suggestion"): one click takes the suggestion; Settings calls it suggested until then
    assert any("This is a suggestion" in line(d) for d in tab(L, "settings"))
    tab(L, "today")
    L.execute("for _, d in ipairs(GoldfangCurrentItems()) do if (d.title or ''):find('^Pick a goal') then d.onClick(d) end end")
    assert L.eval("GoldfangDB.settings.goals.Normal.name") == "Mount at 40" and L.eval("GoldfangDB.settings.goals.Normal.level") == 40
    rows = [line(d) for d in tab(L, "today")]
    assert any(r.startswith("Your goal: Mount at 40") for r in rows)
    assert not any("(suggested" in line(d) for d in tab(L, "settings"))
    tab(L, "today")
    assert any(r.startswith("Goldfang on its own") for r in rows)
    assert any("Scan prices" in r for r in rows)
    # Done hides the setup
    L.execute("for _, d in ipairs(GoldfangCurrentItems()) do if d.title == 'Done' then d.onClick(d) end end")
    assert not any(line(d).startswith("Set up Goldfang") for d in tab(L, "today"))


def test_details_say_what_needs_the_companion_and_settings_work():
    L, ns = _boot()
    market = [line(d) for d in tab(L, "market")]
    assert market[0] == "Market: only with the companion" and any("before raid week" in m for m in market)
    assert any(d.get("header") == "Goal" for d in tab(L, "settings"))


def test_with_the_companion_and_a_goal_no_setup_shows():
    from tests.test_alts_raid_review import ALTS, boot
    L, ns = boot(ALTS)
    L.execute("GoldfangDB.settings.goals = { Normal = { name = 'Mount at 40', gold = 1000000 } }")
    assert not any(line(d).startswith("Set up Goldfang") for d in tab(L, "today"))


def test_the_package_check_finds_your_names(tmp_path):
    (tmp_path / "Core.lua").write_text("-- the crates Somebody Real sniped\nlocal x = 1\n", encoding="utf-8")
    (tmp_path / "Other.lua").write_text("-- nothing personal\n", encoding="utf-8")
    assert R.leaks(tmp_path, {"Somebody Real"}) == ["Core.lua: Somebody Real"]
    assert R.leaks(tmp_path, {"Nobody"}) == []


def test_a_new_player_is_welcomed_once_and_details_waits_to_be_opened():
    # (2026-12-15: Details no longer opens by itself on a first login: the welcome, the tour and the first look are the
    # setup, the engagement review's one-screen setup)
    L, ns = _boot()
    assert L.execute("return GoldfangDetailsFrame == nil or not GoldfangDetailsFrame:IsShown()")
    chat = list(L.execute("return MOCK.chat").values())
    assert any("welcome!" in m for m in chat) and not any("setup is on Today" in m for m in chat)
    n = len(chat)
    L.execute("MOCK.fire('PLAYER_LOGIN')")                                    # the next login: no welcome again
    assert not any("welcome!" in m for m in list(L.execute("return MOCK.chat").values())[n:])


def test_a_paladins_suggested_goal_asks_for_no_mount_gold():
    L, ns = load_addon(None, setup="UnitClass = function() return 'Paladin', 'PALADIN', 2 end\nMOCK.level = 20")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    pick = next(d for d in ns.SetupItems(ns.PlayerName()).values() if (d.title or "").startswith("Pick a goal"))
    assert "only need gold for class training" in pick.sub
    pick.onClick(pick)
    assert ns.MyGoal().gold == 0 and ns.MyGoal().level == 40
    rows = [line(d) for d in tab(L, "plan")]
    assert any("only need gold for class training" in r for r in rows) and not any("100g" in r for r in rows)
