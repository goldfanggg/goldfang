"""Goldfang 0.12.1: a Settings tab (in the Details window's sidebar by category since 2026-11-27). The goal (name, character, gold, level) is set in the game, saved in
GoldfangDB.settings.goals[ruleset] since 2026-11-27 (settings.goal before: the Normal ruleset's), and read by the pipeline from the copied save file on its next run."""
import pytest

from wowgold import addon as W
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import DATA, SETUP, strip


def test_the_goal_set_in_the_game_wins_and_a_gold_only_goal_needs_no_levelling(con, tmp_path):  # noqa: F811
    # 2026-11-14: "the target being Tarn's mount ... won't always be the case, it needs to be settable"
    sv = tmp_path / "Goldfang.lua"
    sv.write_text('GoldfangDB = { ["settings"] = { ["goal"] = { ["name"] = "Epic mount", ["character"] = "Oro Ember", '
                  '["gold"] = 10000000, ["level"] = 60, ["at"] = 1794700000 } } }', encoding="utf-8")
    g = W.goal_from_game(sv)
    assert g == {"target": 10000000, "at": 1794700000, "source": "game", "name": "Epic mount", "character": "Oro Ember", "level": 60}
    goal = W.goal_from_config({})
    goal.update(g)
    assert goal["target"] == 10000000 and goal["character"] == "Oro Ember"
    # gold only: the character's level now, so nothing to level for
    con.execute("INSERT INTO character_xp VALUES ('Oro Ember', ?, 11, 0, 8800, 3600)", (T0,))
    r = W.resolve_goal(con, dict(goal, level=None))
    assert r["level"] == 11 and r["noLevel"]
    # "back to the default": no gold, just the time it was set
    sv.write_text('GoldfangDB = { ["settings"] = { ["goal"] = { ["at"] = 1794700100, ["reset"] = true } } }', encoding="utf-8")
    assert W.goal_from_game(sv) == {"at": 1794700100}
    assert W.goal_from_game(None) is None


def boot():
    data = DATA.replace("plan = {", """plan = { goalSet = { name = "Mount at 40", character = "Tarn Ember", gold = 1000000, level = 40, at = 0,
      source = "config" }, gold = { ["Tarn Ember"] = 100, ["Bank Ember"] = 50, ["Oro Ember"] = 10 },""", 1)
    L, ns = load_addon(data, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('settings')")
    return L, ns


def rows(L):
    return [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]


def find(L, title, cat=None):
    if cat:   # another category of the Settings (Details > Settings > ...)
        L.execute(f"SlashCmdList.GOLDFANG('settings {cat}')")
    return next(r for r in rows(L) if r.get("title") == title)


def test_settings_tab_sets_the_goal_and_says_when_its_in_use():
    L, ns = boot()
    # /gf settings: the Details window at the Settings' Goal (the main window has no Settings tab now)
    assert L.execute("return GoldfangDetailsFrame:IsShown()") and L.execute("return GoldfangDB.settings.details.section") == "settings_goal"
    assert strip(L.execute("return GoldfangDetailsFrame.buttons.settings_goal.label:GetText()")) == "Goal"
    heads = [r["header"] for r in rows(L) if r.get("header")]
    assert heads == ["Goal", "Mount money"]   # (Mount money's rows here since 2026-12-10)
    assert find(L, "Name")["sub"] == "Mount at 40" and find(L, "Character")["sub"].startswith("Tarn Ember")
    # character: the next of yours, alphabetically
    find(L, "Character")["onClick"](None)
    assert find(L, "Character")["sub"].startswith("Bank Ember")          # after Tarn, back to the top
    find(L, "Character")["onClick"](None)
    assert find(L, "Character")["sub"].startswith("Oro Ember")
    ns.SetGoalField("gold", 10000000)
    ns.SetGoalField("level", False)
    assert find(L, "Gold")["sub"].startswith("1,000g") and find(L, "Level")["sub"].startswith("None")
    g = L.execute("return GoldfangDB.settings.goals.Normal")
    assert g["character"] == "Oro Ember" and g["gold"] == 10000000 and g["name"] == "Mount at 40"
    assert ns.GoalPending() and next(r for r in rows(L) if r.get("header") == "Goal")["note"].startswith("saved")
    # the pipeline ran with it: in use
    ns.data.plan.goalSet.at = g["at"]
    L.execute("SlashCmdList.GOLDFANG('settings')")
    assert not ns.GoalPending() and next(r for r in rows(L) if r.get("header") == "Goal")["note"] == "in use"


def test_settings_toggles_apply_at_once():
    L, ns = boot()
    assert not ns.HoldsOn()
    find(L, "Hold flips and gear snipes", "money")["onClick"](None)
    assert ns.HoldsOn() and find(L, "Hold flips and gear snipes")["pill"] == "on"
    find(L, "Bank Ember", "characters")["onClick"](None)
    assert ns.IsBank("Bank Ember") and find(L, "Bank Ember")["pill"] == "bank"
    find(L, "Vendor panel", "money")["onClick"](None)
    assert L.execute("return GoldfangDB.settings.vendorPanel") is False


def test_errors_reach_the_log_with_buggrabber_and_before_the_saved_data():
    # 2026-11-14 review: !BugGrabber makes seterrorhandler a no-op, and errors before ADDON_LOADED were dropped
    L, ns = load_addon(None, setup="""
      MOCK.cbs = {}
      EventRegistry = { RegisterCallback = function(_, name, fn, owner) MOCK.cbs[name] = fn end }
      MOCK.grabbed = { [7] = { message = 'Interface/AddOns/Goldfang/Plan.lua:10: boom', session = 3 } }
      BugGrabber = { GetErrorByID = function(_, id) return MOCK.grabbed[id] end, GetSessionId = function() return 3 end,
        GetDB = function() return { { message = 'Interface/AddOns/Goldfang/Core.lua:5: early', session = 3 },
                                    { message = 'Interface/AddOns/Other/x.lua:1: not ours', session = 3 },
                                    { message = 'Interface/AddOns/Goldfang/Core.lua:6: last time', session = 2 } } end }
    """)
    ns.NoteError("Interface/AddOns/Goldfang/Activity.lua:99: before the saved data")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    L.execute("MOCK.cbs['BugGrabber.BugGrabbed'](nil, 7)")
    msgs = sorted(e.m for e in L.globals().GoldfangDB.errors.values())
    assert msgs == ["Activity.lua:99: before the saved data", "Core.lua:5: early", "Plan.lua:10: boom"]


def test_goldfang_never_writes_blizzard_globals():
    # 2026-11-15: "StaticPopupDialogs = StaticPopupDialogs or {}" tainted a Blizzard global, and Escape while casting then
    # failed with "Goldfang tried to call the protected function SpellStopCasting()". Assigning any Blizzard table taints it.
    import re
    from tests.test_addon_lua import ADDON
    for f in ADDON.glob("*.lua"):
        src = f.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(StaticPopupDialogs|UISpecialFrames|GameTooltip|ChatFrame\w*|StaticPopup_\w+)\s*=", src, re.M), f.name
        assert "StaticPopupDialogs" not in src, f.name


def test_the_prompt_is_goldfangs_own_dialog():
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    got = []
    ns.Prompt("Goal gold", "100g", lambda t: got.append(t))
    L.execute("GoldfangPromptFrame.edit:SetText('150g')")
    L.execute("GoldfangPromptFrame.edit:GetScript('OnEnterPressed')(GoldfangPromptFrame.edit)")
    assert got == ["150g"] and not L.execute("return GoldfangPromptFrame:IsShown()")


def test_gf_check_reports_what_works_on_this_client():
    # 2026-11-15: "/gf check": one line per feature; the mock has no mail looting, no map canvas, Ledgerwright still on
    L, ns = load_addon(None, setup="C_AddOns = { IsAddOnLoaded = function(n) return n == 'Ledgerwright' end }")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); SlashCmdList.GOLDFANG('check')")
    chat = "\n".join(L.execute("return MOCK.chat").values())
    assert "Ledgerwright: still on" in chat and "Map pins: the world map has no canvas" in chat
    assert "Companion data" in chat and "Quest database" in chat
    assert "ok," in chat and "worth a look," in chat and "missing" in chat


def test_back_to_the_default_shows_the_default_goal_not_blanks():
    # 2026-11-16 in game: after "Back to the default", Level said "none" and the row named wowgold.toml
    L, ns = boot()
    L.execute("GoldfangDB.settings.goals = { Normal = { at = 999999999999, reset = true } }"); ns.RefreshPlan()
    g = ns.GoalSetting()
    assert g.name == "Mount at 40" and g.level == 40 and g.gold == 1000000
    r = {d.get("title"): d.get("sub") for d in rows(L)}
    assert r["Name"] == "Mount at 40" and r["Level"] == "40" and "Back to the default" not in r
    assert not any("toml" in str(v) for v in r.values())
    ns.SetGoalField("gold", 2000000)      # set here again: no longer a reset
    assert L.globals().GoldfangDB.settings.goals.Normal.reset is None
    r = {d.get("title"): d.get("sub") for d in rows(L)}
    assert r["Back to the default"] == "Mount at 40: 100g 00s 00c, level 40"


def test_the_max_ah_price_is_one_setting_with_one_range():
    """2026-11-22 (the owner: "these should be the same setting"): Settings took 100-300 and /gf maxprice 50-500 for
    the same value; both now go through ns.SetMaxPricePct, 50-300."""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("SlashCmdList.GOLDFANG('maxprice 60')")
    assert ns.MaxPricePct() == 60                                   # under 100: only below the plan's price
    L.execute("SlashCmdList.GOLDFANG('maxprice 400')")
    assert ns.MaxPricePct() == 60 and "50-300" in strip(L.eval("MOCK.chat[#MOCK.chat]"))
    assert ns.SetMaxPricePct("150%") == 150 and ns.MaxPricePct() == 150
    assert ns.SetMaxPricePct("abc") == (None, "50-300") and ns.MaxPricePct() == 150   # (nil and the range)


def test_a_trainer_is_one_of_your_own_side():
    """2026-11-22 (the owner: "it should ship with this info"): Data.lua lists both factions' trainers with the side
    each serves; a Horde character is never sent to an Alliance one in the same zone, nor the other way."""
    trainers = """local _, ns = ...
ns.data = { generated = 1794500000, trainers = { Skinning = {
  { map = 1417, x = 10, y = 10, side = "A" }, { map = 1417, x = 70, y = 30, side = "H" },
  { map = 1453, x = 50, y = 50, side = "A" }, { map = 1454, x = 60, y = 60, side = "H" } } } }"""
    for faction, want in (("Horde", "70.0, 30.0"), ("Alliance", "10.0, 10.0")):
        L, ns = load_addon(trainers, setup=f"""UnitFactionGroup = function() return '{faction}', '{faction}' end
C_Map = C_Map or {{}}; C_Map.GetBestMapForUnit = function() return 1417 end
C_Map.GetMapInfo = function(m) return {{ name = 'Arathi Highlands' }} end""")
        assert ns.TrainerWhere("Skinning") == "Arathi Highlands " + want, faction


def test_away_from_a_trainer_it_is_one_in_your_own_sides_capital():
    """2026-12-13 (the undefined-globals check): the capitals were looked up by a global `side` that was never set, so the
    Alliance got the list's first trainer (here Darnassus's) rather than Stormwind's."""
    trainers = """local _, ns = ...
ns.data = { generated = 1794500000, trainers = { Skinning = {
  { map = 1457, x = 20, y = 20, side = "A" }, { map = 1453, x = 50, y = 50, side = "A" },
  { map = 1456, x = 30, y = 30, side = "H" }, { map = 1454, x = 60, y = 60, side = "H" } } } }"""
    for faction, want in (("Horde", "Orgrimmar 60.0, 60.0"), ("Alliance", "Stormwind City 50.0, 50.0")):
        L, ns = load_addon(trainers, setup=f"""UnitFactionGroup = function() return '{faction}', '{faction}' end
C_Map = C_Map or {{}}; C_Map.GetBestMapForUnit = function() return 1429 end
local names = {{ [1453] = 'Stormwind City', [1454] = 'Orgrimmar', [1456] = 'Thunder Bluff', [1457] = 'Darnassus' }}
C_Map.GetMapInfo = function(m) return {{ name = names[m] or 'Elwynn Forest' }} end""")
        assert ns.TrainerWhere("Skinning") == want, faction


def test_the_trainer_named_is_one_who_teaches_the_rank():
    """2026-12-22, a whole update with only Goldfang installed: the companion lists no trainers without a quest addon, and
    its list doesn't say who teaches what. The addon's own does ("Mining Artisan")."""
    L, ns = load_addon("local _, ns = ...\nns.data = { generated = 1794500000 }")
    L.execute("""local ns = ...
ns.qdb = ns.qdb or {}
ns.qdb.svc = { ["Mining"] = "a", ["Mining Journeyman"] = "a", ["Mining Artisan"] = "a", ["Cooking"] = "a",
  ["Cooking Journeyman"] = "a", ["ClassWarrior"] = "a" }
ns.ZoneName = function(z) return z == 1637 and "Orgrimmar" or nil end
ns.NearestService = function(kind, straight) ASKED = kind; return straight and { area = 1637, x = 73.1, y = 26.4 } or nil end""", ns)
    assert ns.TrainerWhere("Mining", "Artisan Mining (cap 225 -> 300)") == "Orgrimmar 73.1, 26.4"
    assert L.eval("ASKED") == "Mining Artisan"
    ns.TrainerWhere("Mining")
    assert L.eval("ASKED") == "Mining"
    assert ns.TrainerWhere("ClassWarrior") == "Orgrimmar 73.1, 26.4"
    assert ns.TrainerWhere("Cooking", "Expert Cooking") is None        # (a book, not a trainer)
    # the step as the companion writes it (advisor.opt_training) names the rank
    ns.TrainerWhere("Mining", "Tarn Ember: visit the Mining trainer for Artisan (2g 25s)")
    assert L.eval("ASKED") == "Mining Artisan"
    # none on this continent: not one from the companion's list, which doesn't say who teaches what
    L.execute("""local ns = ...; ns.NearestService = function() return nil end
ns.data.trainers = { Mining = { { map = 1454, x = 10, y = 10, side = "HA" } } }""", ns)
    assert ns.TrainerWhere("Mining", "Artisan Mining") is None


def test_the_goals_character_can_be_the_one_youre_on_before_the_companion_knows_it():
    # 2026-12-01 in game, the owner on a new character: "cant change my goal to my current char, the name doesn't show up"
    # (the list was the companion's plan alone, which has a character only after a /reload and its next run)
    data = DATA.replace("plan = {", """plan = { goalSet = { name = "Mount at 40", character = "Bank Ember", gold = 1000000, level = 40,
      at = 0, source = "config" }, gold = { ["Bank Ember"] = 50, ["Oro Ember"] = 10 },""", 1)
    L, ns = load_addon(data, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('settings')")
    me = ns.PlayerName()
    assert me not in ("Bank Ember", "Oro Ember")
    seen = []
    for _ in range(3):
        find(L, "Character")["onClick"](None)
        seen.append(find(L, "Character")["sub"].split(". Its level")[0])
    assert me in seen and "Oro Ember" in seen


def test_keep_mats_turns_back_on_and_a_mistyped_level_is_said_not_taken():
    L, ns = boot()
    for want in (False, True):
        find(L, "Keep mats for my professions", "money")["onClick"](None)
        assert ns.CraftKeepOn() is want
    assert "same ruleset and faction" in find(L, "Character", "goal")["sub"]
    L.execute("local ns = ...; ns.Prompt = function(_, _, fn) MOCK.answer = fn end", ns)
    find(L, "Level", "goal")["onClick"](None)
    for typed, level in (("6o", 40), ("70", 40), ("50", 50), ("", False)):
        L.globals().MOCK.answer(typed)
        assert (ns.MyGoal() is None) if typed in ("6o", "70") else (ns.MyGoal().level == level), typed
    assert any("from 1 to 60" in m for m in L.execute("return MOCK.chat").values())


def test_a_deleted_character_is_forgotten_and_can_be_brought_back():
    """2026-12-22, the product review: nothing let you say a character was gone, and its gold and bags counted for good"""
    L, ns = boot()
    L.execute("local ns = ...; ns.SetGoalField('character', 'Oro Ember'); GoldfangDB.settings.category = nil; ns.ShowSettings('characters')", ns)
    row = lambda title: next((r for r in L.execute("return GoldfangCurrentItems()").values() if r.title == title), None)
    assert row("Oro Ember").pill == "player" and ns.SameRuleset("Oro Ember")
    row("Forget a character").onClick()
    picks = [r for r in L.execute("return GoldfangCurrentItems()").values() if r.pill == "forget"]
    assert [r.title for r in picks] == ["Bank Ember", "Oro Ember"]                 # (never the one you're on)
    picks[1].onClick()
    assert ns.Gone("Oro Ember") and not ns.SameRuleset("Oro Ember") and not ns.CanMail("Oro Ember")
    assert ns.GoalSetting().character != "Oro Ember"                               # (a goal for it is dropped)
    assert "Oro Ember" not in dict(ns.OnMyRuleset(ns.data.plan.gold)) and "Bank Ember" in dict(ns.OnMyRuleset(ns.data.plan.gold))
    back = row("Oro Ember")
    assert back.pill == "bring back"
    back.onClick()
    assert ns.SameRuleset("Oro Ember") and L.execute("return GoldfangDB.gone") is None


def test_the_character_youre_on_is_never_forgotten():
    L, ns = boot()
    me = ns.PlayerName()
    ns.SetGone(me, True)
    assert not ns.Gone(me)
    # forgotten from another character, then played again: back at its login
    L.execute("GoldfangDB.gone = { [...] = 1 }; MOCK.fire('PLAYER_LOGIN')", me)
    assert not ns.Gone(me)
