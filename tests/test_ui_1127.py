"""2026-11-27, the owner on the windows: the "g" alone, transparent, big over the corner ("I don't like the square logo at
the top"); Settings in the Details window ("I feel like 'settings' should be part of details"), in categories ("so
it's clearer for users to find what they're after"); and a scroll bar you can see ("it's not clear that there is
more")."""
import re
from pathlib import Path

import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import ADDON, GUIDE  # noqa: E402
from tests.test_alts_raid_review import ALTS, boot, tab  # noqa: E402


def titles(rows):
    return [d["title"] for d in rows if d.get("title")]


def test_settings_are_in_details_by_category_each_setting_in_one():
    L, ns = boot(ALTS)
    cats = [(c.key, c.label) for c in ns.SETTINGS.values()]
    assert cats == [("goal", "Goal"), ("guide", "Leveling guide"), ("quests", "Quests and party"),
                    ("money", "Money and AH"), ("fun", "Fun and friends"), ("characters", "Bank and alts"),
                    ("display", "Display"), ("help", "Help")]
    seen = {}
    for key, label in cats:
        rows = tab(L, f"settings {key}")
        # the Details window, at that category, with its sidebar entry lit
        assert L.execute("return GoldfangDetailsFrame:IsShown()")
        assert L.execute("return GoldfangDB.settings.details.section") == "settings_" + key
        assert L.execute(f"return GoldfangDetailsFrame.buttons.settings_{key}.active") is True
        assert L.execute(f"return GoldfangDetailsFrame.buttons.settings_{key}.label:GetText()") == label
        assert label in L.execute("return GoldfangDetailsFrame.title:GetText()")
        assert rows and rows[0].get("header")                           # each page starts with its heading
        for t in titles(rows):
            assert t not in seen, f"{t} is in {seen.get(t)} and {key}"
            seen[t] = key
    # every setting there was in the one long page is in exactly one category
    every = titles([dict(d) for d in ns.P.settingsItems("Tarn Ember").values()])
    assert sorted(every) == sorted(seen)
    for t, key in {"Name": "goal", "Reserve": "money", "Max AH price": "money", "Hold flips and gear snipes": "money",
                   "AH panel": "money", "Tooltip lines": "money", "Lira Ember": "characters", "Leveling guide": "guide",
                   "Route": "guide", "Mount money": "goal", "Daily bounty": "fun", "Auto-accept quests": "quests", "Party sync": "quests",
                   "Arrow": "display", "Size": "display", "Minimap pins": "display", "Bags row always": "display",
                   "Report a bug or an idea": "help", "Check everything works": "help", "What's new": "help"}.items():
        assert seen[t] == key, t
    # the start of a name works too, and /gf settings alone opens the last one you looked at
    tab(L, "settings money")
    tab(L, "settings level")
    assert L.execute("return GoldfangDB.settings.details.section") == "settings_guide"
    tab(L, "today")
    tab(L, "settings")
    assert L.execute("return GoldfangDB.settings.details.section") == "settings_guide"
    assert ns.PlanTabIs("settings") and ns.PlanTabIs("settings_guide") and not ns.PlanTabIs("settings_goal")


def test_the_main_window_has_no_settings_tab_and_its_links_open_the_details():
    L, ns = boot(ALTS)
    tab(L, "today")
    assert L.execute("return GoldfangDB.settings.details.section") == "today"   # (Today is Details' first page)
    # an old saved page that isn't one any more opens Today
    L.execute("GoldfangDB.settings.details.section = 'nothing'; GoldfangDetailsFrame:Hide(); SlashCmdList.GOLDFANG('today')")
    assert L.execute("return GoldfangDB.settings.details.section") == "today"
    ns.PlanTab("settings")
    assert L.execute("return GoldfangDB.settings.details.section") == "settings_goal"
    assert L.execute("return GoldfangDetailsFrame.items ~= nil")
    # the window's sidebar: the sections, then a Settings heading over its categories
    assert L.execute("return GoldfangDetailsFrame.settingsHead:GetText()") == "Settings"


def test_text_that_sends_you_to_a_setting_names_a_real_one():
    # "Details > Settings > Levelling guide > Mount money": the category has a row of that title
    L, ns = boot(ALTS)
    calls = set()
    for f in [*ADDON.glob("*.lua"), *GUIDE.glob("*.lua")]:
        calls |= set(re.findall(r'SettingPath\("(\w+)"(?:, "([^"]+)")?\)', f.read_text(encoding="utf-8")))
    assert len(calls) >= 8
    for cat, title in calls:
        assert ns.SettingsLabel(cat), cat
        if title:
            assert title in titles([dict(d) for d in ns.SettingsItems(cat, "Tarn Ember").values()]), (cat, title)
    assert ns.SettingPath("display", "Arrow") == "Details > Settings > Display > Arrow"
    # nothing in game says "Settings > ..." without the Details any more
    for f in [*ADDON.glob("*.lua"), *GUIDE.glob("*.lua")]:
        for ln in f.read_text(encoding="utf-8").splitlines():
            code = ln.split("--")[0]
            assert not re.search(r'"[^"]*(?<!Details > )Settings >', code), (f.name, ln)


def test_the_scroll_bar_shows_when_theres_more_and_follows_the_wheel_and_drag():
    L, ns = boot(ALTS)
    tab(L, "settings money")
    body = "GoldfangDetailsFrame.body"
    L.execute(f"{body}:SetSize(600, 200); {body}:UpdateBar()")
    full = L.execute("return GoldfangDetailsFrame.child:GetHeight()")
    assert full > 200
    assert L.execute(f"return {body}.bar:IsShown()")
    # the thumb is the share you can see
    assert L.execute(f"return {body}.bar.thumb:GetHeight()") == max(16, int((200 - 4) * 200 / full + 0.5))
    assert L.execute(f"return select(2, {body}.bar:GetMinMaxValues())") == full - 200
    # the wheel scrolls and moves the thumb; dragging the thumb scrolls
    L.execute(f"{body}:GetScript('OnMouseWheel')({body}, -1)")
    assert L.execute(f"return {body}:GetVerticalScroll()") == 40 and L.execute(f"return {body}.bar:GetValue()") == 40
    L.execute(f"{body}.bar:SetValue(90)")
    assert L.execute(f"return {body}:GetVerticalScroll()") == 90
    L.execute(f"{body}.bar:GetScript('OnMouseWheel')({body}.bar, 1)")
    assert L.execute(f"return {body}:GetVerticalScroll()") == 50
    L.execute(f"for i = 1, 50 do {body}:GetScript('OnMouseWheel')({body}, -1) end")
    assert L.execute(f"return {body}:GetVerticalScroll()") == full - 200        # not past the end
    # a page that fits: no bar, back at the top
    L.execute(f"{body}:SetSize(600, 2000)")
    tab(L, "settings characters")
    assert L.execute("return GoldfangDetailsFrame.child:GetHeight()") < 2000
    assert not L.execute(f"return {body}.bar:IsShown()") and L.execute(f"return {body}:GetVerticalScroll()") == 0
    # every scrolling list has one: the main window's too
    tab(L, "today")
    assert L.execute("return GoldfangDetailsFrame.body.bar ~= nil")


def test_the_logo_is_the_g_alone_over_the_windows_corner():
    from PIL import Image
    L, ns = boot(ALTS)
    mark = ns.UI.MARK
    assert mark == r"Interface\AddOns\Goldfang\Assets\mark.png"
    img = Image.open(ADDON / "Assets" / "mark.png")
    w, h = img.size
    assert img.mode == "RGBA" and w & (w - 1) == 0 and h & (h - 1) == 0 and h == 2 * w
    alpha = img.getchannel("A")
    assert alpha.getextrema() == (0, 255)                                    # see-through round the letter, solid in it
    assert all(alpha.getpixel(p) == 0 for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)))
    tab(L, "today")
    tab(L, "settings")
    for win in ("GoldfangDetailsFrame",):
        bar = f"{win}.titleBar"
        assert L.execute(f"return {bar}.mark:GetTexture()") == mark
        holder = L.execute(f"return {bar}.markFrame")
        # bigger than the bar, out past the top-left corner, on a frame of its own that takes no clicks
        assert (holder._w, holder._h) == (23, 46) and holder._h > ns.UI.TITLE_H
        p = list(holder._point.values())
        assert p[0] == "TOPLEFT" and p[2] == "TOPLEFT" and p[3] < 0 and p[4] > 0
        assert L.execute(f"return {bar}.markFrame._parent == {win}")
        assert not list(holder._scripts.keys())
    # the Next box: the big one over its corner too (2026-11-27, the owner: "next doesn't follow the overlay like the
    # other windows"); the panels too (theirs are built at the AH, vendor and mailbox)
    ns.RefreshTracker()
    nb = "GoldfangTracker.head:GetParent()"
    assert L.execute(f"return {nb}.mark:GetTexture()") == mark
    assert L.execute(f"return {nb}.markFrame ~= nil and {nb}.markFrame._parent == GoldfangTracker")
    for f in [*ADDON.glob("*.lua"), *GUIDE.glob("*.lua")]:
        assert "UI.LOGO)" not in f.read_text(encoding="utf-8"), f.name
    assert Path(ADDON / "Goldfang.toc").read_text(encoding="utf-8").count(r"Assets\icon.png") == 1   # the addon list keeps it
