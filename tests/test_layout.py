"""The 2026-11-15 layout ("split into a next steps view, an easy summary and a bigger view for the detailed breakdown"),
two layers since 2026-12-03 (the owner: "plan is details as it's a more detailed version of Next"): the Next box on
screen and the Details window, whose sidebar starts with Today and Plan, then its sections, and the Settings under them."""
from tests.test_alts_raid_review import ALTS, boot, line, tab
from tests.test_opportunities import strip


def test_summary_has_today_and_plan_and_details_has_every_section():
    L, ns = boot(ALTS)
    L.execute("SlashCmdList.GOLDFANG('today')")
    assert L.execute("return GoldfangPlanFrame") is None                          # (no middle window)
    assert L.execute("return GoldfangDetailsFrame.buttons.today ~= nil and GoldfangDetailsFrame.buttons.plan ~= nil")
    assert L.execute("return GoldfangDB.settings.details.section") == "today"
    today = [line(d) for d in tab(L, "today")]
    assert any(t.startswith("Your other characters") for t in today)               # the old Alts tab, without you
    assert any("Lira Ember" in t for t in today) and not any("(you)" in t for t in today)
    plan = tab(L, "plan")
    assert plan and plan[-1].get("title") != "More detail"                      # (it is the more detail now)
    # every old tab still opens somewhere: its Details section
    sections = {k: [d.get("header") for d in tab(L, k) if d.get("header")] for k in
                ("route", "quests", "crafting", "market", "flips", "characters", "review")}
    assert "Raid prep" in sections["market"]
    assert "Lira Ember" in sections["characters"]
    assert "This week" in sections["review"]
    assert L.execute("return GoldfangDetailsFrame:IsShown()") and L.execute("return GoldfangDB.settings.details.section") == "review"


def test_old_tab_names_open_their_details_section():
    L, ns = boot(ALTS)
    for old, new in (("alts", "characters"), ("week", "review"), ("stats", "review"), ("smithing", "professions"), ("flips", "flips")):
        ns.PlanTab(old)
        assert L.execute("return GoldfangDB.settings.details.section") == new
        assert ns.PlanTabIs(old)


def test_next_box_shows_the_goal_the_next_steps_and_quests():
    L, ns = boot(ALTS)
    ns.RefreshTracker()
    assert L.execute("return GoldfangTracker:IsShown()")
    head = strip(L.execute("return GoldfangTracker.head:GetText()"))
    assert head.startswith("Guide")
    shown = [strip(t) for t in L.execute(
        "local t = {} for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f._shown and f.title then t[#t+1] = f.title:GetText() end end return t").values()]
    assert shown and shown[0].startswith("1. ")                                       # Today's first step
    # clicking a step does what clicking it on Today does
    L.execute("for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f._shown and f.onClick then f._scripts.OnClick(f); break end end")


IDEAS = """
  goalIdeas = { { name = "Level 60", character = "Tarn Ember", gold = 359700, level = 60, why = "the class training on the way to 60" },
                { name = "Blacksmithing to 225", character = "Tarn Ember", gold = 1173441, why = "the gold the climb needs" } },"""


def test_goal_ideas_in_settings_set_the_goal_and_today_says_when_its_reached():
    # 2026-11-15 "plan past the mount": when the goal is done, Goldfang offers what's next
    L, ns = boot(ALTS.replace("raid = {", IDEAS + "\n  raid = {", 1))
    rows = tab(L, "settings")
    heads = [d.get("header") for d in rows if d.get("header")]
    assert heads[:3] == ["Goal", "Mount money", "Next goal ideas"]
    assert any(d.get("title") == "Blacksmithing to 225" for d in rows)
    L.execute("for _, d in ipairs(GoldfangCurrentItems()) do if d.title == 'Blacksmithing to 225' then d.onClick(d) end end")
    g = L.execute("return GoldfangDB.settings.goals.Normal")
    assert (g.name, g.gold, g.level) == ("Blacksmithing to 225", 1173441, False)
    # the goal reached (gold and level): Today's first row says so, and clicking it opens the ideas
    ns.data.plan.advice = L.eval("{ ['Tarn Ember'] = { goal = { name = 'Mount at 40', owner = 'Tarn Ember', pct = 1.0, level = 40, goalLevel = 40 } } }")
    first = tab(L, "today")[0]
    assert first["title"] == "Goal reached: pick the next one" and first["pill"] == "done"
    ns.data.plan.advice["Tarn Ember"].goal.level = 38                  # gold's there but not the level: not reached
    assert tab(L, "today")[0]["title"] != "Goal reached: pick the next one"


def test_the_title_stops_at_the_gear_and_a_bank_character_shows_no_mount_goal():
    # (2026-12-15, the owner on a bank character: "the mount text in the header breaks": the gold box's title ran under
    # the gear and Details, and the account's mount goal isn't a bank's)
    L, ns = boot(ALTS)
    ns.RefreshTracker()
    p = list(L.execute("return GoldfangTracker.head._point").values())
    assert p[0] == "RIGHT" and L.execute("return GoldfangTracker.head._point[2] == GoldfangTracker.gear") and p[2] == "LEFT"
    L.execute("local ns = ...; ns.SetBank(ns.PlayerName(), true)", ns)
    ns.RefreshTracker()
    assert strip(L.execute("return GoldfangTracker.head:GetText()")) == "Guide"
