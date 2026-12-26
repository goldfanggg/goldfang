"""Each ruleset is its own world for your characters (2026-11-27, the owner on a new PvP-ruleset priest: Goldfang said
"Mail 6 AH items to Bank Ember", a Normal-ruleset character, listed the Normal characters and pooled their gold toward
the mount). Forever's one realm holds several rulesets; the game refuses mail between them."""
import pandas as pd

from wowgold import addon as W
from wowgold import advisor as V
from wowgold import alts as AL
from wowgold import db as D
from wowgold import ingest
from wowgold import rulesets as R
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import strip

# the game's rules as the owner's PvP-ruleset bank character answered them in game (2026-11-27): the PvP flag on,
# game mode record 14
RULES = """
Enum.GameRule = { PvPRuleset = 31, RPRuleset = 32, HardcoreRuleset = 33 }
MOCK.rules = { [31] = true }
C_GameRules = { IsGameRuleActive = function(r) return MOCK.rules[r] == true end,
                GetCurrentGameModeRecordID = function() return 14 end }
GetRealmName = function() return "" end
"""

# Tarn Ember is on PvP; Bank Ember logged in before rulesets were recorded (its realm the old "... PvE": Normal); Lira
# Ember has no row at all (unknown: Normal); Vault Ember is on PvP by its own login, Oro Ember by the companion's data
SAVED = """
GoldfangDB = { chars = {
    ["Bank Ember - CAMWOW US1 Realm 5 PvE"] = { realm = "CAMWOW US1 Realm 5 PvE", t = 1794000000 },
    ["Vault Ember - "] = { realm = "", ruleset = "PvP", mode = 14, t = 1794400000 } },
  roles = { ["Bank Ember"] = "bank", ["Vault Ember"] = "bank" } }
"""

DATA = """
local _, ns = ...
ns.data = { generated = 1794500000 - 3600, names = { [2772] = "Iron Ore" }, items = {},
  plan = { rulesets = { ["Oro Ember"] = "PvP" },
    gold = { ["Tarn Ember"] = 100, ["Bank Ember"] = 90000, ["Lira Ember"] = 50, ["Vault Ember"] = 20, ["Oro Ember"] = 10 },
    altPlans = {
      ["Tarn Ember"] = { level = 20, gold = 100, todo = {
        { kind = "gold", title = "Mail 2g to Bank Ember", sub = "toward the mount", to = "Bank Ember", value = 20000 },
        { kind = "mail", title = "Mail Iron Ore x20 to Vault Ember", sub = "For Blacksmithing", item = 2772, qty = 20, to = "Vault Ember" } } },
      ["Bank Ember"] = { level = 1, gold = 90000, todo = {} },
      ["Lira Ember"] = { level = 14, gold = 50, todo = {} },
      ["Vault Ember"] = { level = 1, gold = 20, todo = {} },
      ["Oro Ember"] = { level = 11, gold = 10, todo = {} } } } }
"""


def boot(setup=""):
    L, ns = load_addon(DATA, setup=RULES + SAVED + setup)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_the_ruleset_comes_from_the_games_rules_and_is_recorded_at_login():
    L, ns = boot()
    assert ns.Ruleset() == "PvP" and ns.GameModeID() == 14
    me = L.execute("return GoldfangDB.chars['Tarn Ember - ']")
    assert (me.ruleset, me.mode) == ("PvP", 14)
    for rules, name in (("{ [31] = true, [32] = true }", "RPPvP"), ("{ [32] = true }", "RP"), ("{ [33] = true }", "Hardcore"),
                        ("{}", "Normal")):
        L.execute(f"MOCK.rules = {rules}")
        assert ns.Ruleset() == name
    # no rules on this client (or a call that errors): nil, and you count as Normal
    L.execute("C_GameRules = nil")
    assert ns.Ruleset() is None and ns.CharRuleset("Tarn Ember") == "Normal"
    L.execute("C_GameRules = { IsGameRuleActive = function() error('no') end }")
    assert ns.Ruleset() is None and ns.GameModeID() is None
    # a client with no C_GameRules at all records no ruleset
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    c = list(L.execute("return GoldfangDB.chars").values())[0]
    assert c.ruleset is None and c.mode is None


def test_other_rulesets_characters_are_left_out_everywhere():
    L, ns = boot()
    # whose ruleset: your own login records first, then the companion's, then the old realm, else Normal
    assert [ns.CharRuleset(n) for n in ("Tarn Ember", "Vault Ember", "Oro Ember", "Bank Ember", "Lira Ember")] == \
        ["PvP", "PvP", "PvP", "Normal", "Normal"]
    assert ns.SameRuleset("Vault Ember") and not ns.SameRuleset("Bank Ember") and not ns.SameRuleset("Lira Ember")
    # the bank character to mail AH items to: Vault Ember, never Bank Ember (the game refuses that mail)
    assert ns.BankCharacter() == "Vault Ember"
    L.execute("GoldfangDB.roles['Vault Ember'] = nil")
    assert ns.BankCharacter() is None
    # Details > Characters: you and the PvP characters only
    heads = [strip(r.header) for r in ns.P.altsItems("Tarn Ember").values() if r.header]
    assert heads == ["Tarn Ember (you)", "Oro Ember", "Vault Ember"]
    # gold to fund deposits: never from Bank Ember's 9g
    donors = ns.OnMyRuleset(ns.data.plan.gold)
    assert sorted(donors.keys()) == ["Oro Ember", "Tarn Ember", "Vault Ember"]
    # Settings > Characters (and the goal's character to pick from)
    L.execute("SlashCmdList.GOLDFANG('settings characters')")
    titles = [strip(r.title) for r in L.execute("return GoldfangCurrentItems()").values() if r.title]
    assert "Vault Ember" in titles and "Oro Ember" in titles and "Bank Ember" not in titles and "Lira Ember" not in titles


def test_the_mail_panel_never_mails_to_another_ruleset():
    from tests.test_mail import SETUP
    L, ns = load_addon(DATA, setup=SETUP + RULES + SAVED + "UnitName = function() return 'Tarn', 'Ember' end\n")
    L.execute("""MOCK.money = 60000; MOCK.counts[2772] = 25; MOCK.inbox = {}
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)""")
    # the plan's "Mail 2g to Bank Ember" (a Normal character) is left out; Vault Ember (PvP, like you) is next (whole
    # stacks: all 25)
    assert strip(L.execute("return GoldfangMailFrame.actionText")) == "Mail Iron Ore x25 to Vault Ember"
    # once Bank Ember says it's on PvP too (its next login), its gold line is back
    L.execute("""GoldfangDB.chars['Bank Ember - '] = { realm = '', ruleset = 'PvP', t = 1794500000 }
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)""")
    assert strip(L.execute("return GoldfangMailFrame.actionText")) == "Mail 2g 00s 00c to Bank Ember"


def test_check_says_which_ruleset_youre_on():
    L, ns = boot()
    c = next(c for c in ns.SelfCheck().values() if c.what == "Ruleset")
    assert c.detail.startswith("PvP (game mode 14): only this ruleset's characters")
    L.execute("C_GameRules = nil")
    c = next(c for c in ns.SelfCheck().values() if c.what == "Ruleset")
    assert c.detail == "the game doesn't say: counted as Normal"


def test_the_ruleset_is_read_in_and_the_column_added_to_an_old_database(tmp_path):
    # a database from before the column: connect() adds it, the rows already there kept
    path = tmp_path / "old.sqlite"
    import sqlite3
    old = sqlite3.connect(str(path))
    old.execute("CREATE TABLE addon_characters (character TEXT PRIMARY KEY, faction TEXT, race INTEGER, class TEXT, "
                "realm TEXT, level INTEGER, t INTEGER, region TEXT) WITHOUT ROWID")
    old.execute("INSERT INTO addon_characters (character, realm) VALUES ('Bank Ember', 'CAMWOW US1 Realm 5 PvE')")
    old.commit()
    old.close()
    con = D.connect(path)
    cols = {r[1] for r in con.execute("PRAGMA table_info(addon_characters)")}
    assert {"ruleset", "game_mode"} <= cols
    sv = tmp_path / "Goldfang.lua"
    # Tarn Ember under its old realm (older) and "" (newer, with its ruleset): the newer row is the one kept
    sv.write_text('GoldfangDB = { ["chars"] = { '
                  '["Tarn Ember - "] = { ["realm"] = "", ["ruleset"] = "PvP", ["mode"] = 14, ["t"] = 1794400000, ["faction"] = "Horde" }, '
                  '["Tarn Ember - CAMWOW US1 Realm 5 PvE"] = { ["realm"] = "CAMWOW US1 Realm 5 PvE", ["t"] = 1794000000 }, '
                  '["Lira Ember - "] = { ["realm"] = "", ["t"] = 1794400000 } } }', encoding="utf-8")
    ingest.ingest_addon(con, sv)
    rows = {r[0]: r[1:] for r in con.execute("SELECT character, ruleset, game_mode, realm FROM addon_characters")}
    assert rows["Tarn Ember"] == ("PvP", 14, "")
    assert rows["Lira Ember"] == (None, None, "")
    assert R.by_character(con) == {"Tarn Ember": "PvP", "Lira Ember": "Normal", "Bank Ember": "Normal"}
    assert R.of(con, "Someone Else") == "Normal"


def _two_rulesets(con):  # noqa: F811
    """Normal: Bank Ember (level 1, 90g), Lira Ember (level 30, 10g). PvP: Tarn Ember (level 20, 5g), Vault Ember
    (level 1, 3g)."""
    con.executemany("INSERT INTO addon_characters (character, realm, ruleset, game_mode) VALUES (?,?,?,?)",
                    [("Tarn Ember", "", "PvP", 14), ("Vault Ember", "", "PvP", 14),
                     ("Bank Ember", "CAMWOW US1 Realm 5 PvE", None, None)])          # (Lira Ember: no row, Normal)
    con.executemany("INSERT INTO character_played VALUES (?, ?, ?, ?)",
                    [("Tarn Ember", T0, 36000, 20), ("Vault Ember", T0, 600, 1), ("Bank Ember", T0, 600, 1),
                     ("Lira Ember", T0, 72000, 30)])
    con.executemany("INSERT INTO character_xp VALUES (?, ?, ?, 0, 8800, 3600)",
                    [("Tarn Ember", T0, 20), ("Vault Ember", T0, 1), ("Bank Ember", T0, 1), ("Lira Ember", T0, 30)])
    con.executemany("INSERT INTO gold_observations VALUES (?, 'test', ?, ?)",
                    [("Tarn Ember", T0, 50000), ("Vault Ember", T0, 30000), ("Bank Ember", T0, 900000), ("Lira Ember", T0, 100000)])


def test_each_ruleset_has_its_own_goal_character_and_only_its_gold_counts(con, addons):  # noqa: F811
    _two_rulesets(con)
    goal = dict(V.GOAL_DEFAULT, character="Lira Ember")
    assert V.goal_character(con, goal) == "Lira Ember"                       # (no ruleset: as before)
    assert V.goal_character(con, goal, "Normal") == "Lira Ember"
    assert V.goal_character(con, goal, "PvP") == "Tarn Ember"                # Lira is on Normal: PvP's highest level
    assert V.goal_character(con, V.GOAL_DEFAULT, "Hardcore") is None
    assert V.net_worth(con)["gold"] == 1080000
    assert V.net_worth(con, "PvP")["gold"] == 80000 and V.net_worth(con, "Normal")["gold"] == 1000000
    a = V.advise(con, addons, {}, "Vault Ember", goal)
    assert a["goal"]["owner"] == "Tarn Ember" and a["goal"]["gold"] == 80000 and a["goal"]["ruleset"] == "PvP"
    b = V.advise(con, addons, {}, "Bank Ember", goal)
    assert b["goal"]["owner"] == "Lira Ember" and b["goal"]["gold"] == 1000000


def test_alt_plans_never_mail_mats_or_gold_across_rulesets(con, addons):  # noqa: F811
    _two_rulesets(con)
    LEATHER = 2318
    known = R.by_character(con)
    chars = {"Tarn Ember": {"Leatherworking": {"rank": 55, "max": 75, "spells": set()}}, "Lira Ember": {}}
    plans = {"Tarn Ember": {"Leatherworking": {"from": 55, "capNow": 75, "stretchCap": 75,
                                              "matsNow": [{"item": LEATHER, "qty": 40, "vendor": False}]}}}
    inv = pd.DataFrame([("Bank Ember", "bags", LEATHER, 30), ("Vault Ember", "bags", LEATHER, 10)],
                       columns=["character", "location", "item_id", "quantity"])
    prices = pd.DataFrame({"price": {LEATHER: 300}, "DBRegionSaleAvg": {LEATHER: 300}, "DBRegionSoldPerDay": {LEATHER: 5000},
                           "name": {LEATHER: "Light Leather"}})
    gold = {"Tarn Ember": 5000, "Vault Ember": 30000, "Bank Ember": 900000, "Lira Ember": 100000}
    out = AL.plans(con, addons, chars, inv, plans, [], prices, gold, {"PvP": "Tarn Ember", "Normal": "Lira Ember"}, known)
    todo = lambda c: [(t["kind"], t.get("to")) for t in out[c]["todo"] if t["kind"] in ("mail", "gold")]
    # Vault Ember (PvP) mails its leather and gold to Tarn Ember (PvP); Bank Ember (Normal) sends Lira its gold, never
    # Tarn its leather, and its leather is for selling (nobody on Normal needs it)
    assert todo("Vault Ember") == [("mail", "Tarn Ember"), ("gold", "Tarn Ember")]
    assert todo("Bank Ember") == [("gold", "Lira Ember")]
    assert any(t["kind"] == "sell" and t["item"] == LEATHER for t in out["Bank Ember"]["todo"])
    assert (out["Vault Ember"]["ruleset"], out["Bank Ember"]["ruleset"]) == ("PvP", "Normal")
    # one goal character (a name): only the characters on its ruleset send it gold
    out = AL.plans(con, addons, chars, inv, plans, [], prices, gold, "Lira Ember", known)
    assert todo("Vault Ember") == [("mail", "Tarn Ember")] and todo("Bank Ember") == [("gold", "Lira Ember")]


def test_the_data_file_says_each_characters_ruleset(con, addons):  # noqa: F811
    _two_rulesets(con)
    d = W.build_data(con, addons, {"Tarn Ember": {}})
    assert d["plan"]["rulesets"] == {"Tarn Ember": "PvP", "Vault Ember": "PvP"}      # (Normal is the default)
    ap = d["plan"]["altPlans"]
    gold_to = {c: [t["to"] for t in p["todo"] if t["kind"] == "gold"] for c, p in ap.items() if isinstance(p, dict)}
    assert gold_to.get("Vault Ember") == ["Tarn Ember"] and gold_to.get("Bank Ember") == ["Lira Ember"]



def test_each_rulesets_plan_has_only_its_own_characters(con, addons):  # noqa: F811
    """2026-11-27, the owner on a PvP character: Details > Characters listed the Normal characters under "Other
    characters" with crafts to make, and Stats added up every ruleset's gold."""
    _two_rulesets(con)
    keep = R.keeper(con, "PvP")
    assert keep("Tarn Ember") and keep("Vault Ember - Some Realm") and not keep("Lira Ember") and not keep("Bank Ember")
    assert R.keeper(con, None)("Lira Ember")
    d = W.build_data(con, addons, {"Tarn Ember": {}, "Lira Ember": {}}, ruleset="PvP")
    pl = d["plan"]
    assert set(pl["advice"]) == {"Tarn Ember", "Vault Ember"}
    assert set(pl["gold"]) <= {"Tarn Ember", "Vault Ember"} and set(pl["classTraining"]) <= {"Tarn Ember", "Vault Ember"}
    assert set(pl["altPlans"]) <= {"Tarn Ember", "Vault Ember"}
    assert {c["char"] for c in pl["stats"]["gold"]["chars"]} == {"Tarn Ember", "Vault Ember"}
    assert pl["stats"]["gold"]["series"][-1]["c"] == 80000                       # PvP's gold only
    assert set(pl["goalSets"]) == {"Normal", "PvP"} and pl["goalSets"]["PvP"]["character"] == "Tarn Ember"
    import json
    assert "Lira Ember" not in json.dumps(d, default=str) and "Bank Ember" not in json.dumps(d, default=str)
    # and Normal's has only Normal's
    n = W.build_data(con, addons, {"Tarn Ember": {}, "Lira Ember": {}}, ruleset="Normal")["plan"]
    assert set(n["advice"]) == {"Lira Ember", "Bank Ember"} and n["stats"]["gold"]["series"][-1]["c"] == 1000000


# ---- one goal per ruleset (2026-11-27, the owner: "yes, separate goal per ruleset")

OLD_GOAL = "GoldfangDB.settings = { goal = { name = 'Mount at 40', character = 'Bank Ember', gold = 1000000, level = 40, at = 1794000000 } }\n"


def test_the_one_goal_of_before_becomes_the_normal_rulesets_once():
    L, ns = boot(OLD_GOAL)
    s = L.execute("return GoldfangDB.settings")
    assert s.goal is None and s.goals.Normal.name == "Mount at 40" and s.goals.Normal.gold == 1000000
    assert s.goals.PvP is None
    # the next login (the old one is gone): Normal's and PvP's stay as they are
    later = "GoldfangDB.settings = { goals = { Normal = { name = 'Kept', gold = 5, at = 1794100000 }, PvP = { name = 'Mine', gold = 7 } } }\n"
    L, ns = boot(later)
    s = L.execute("return GoldfangDB.settings")
    assert s.goal is None and (s.goals.Normal.name, s.goals.PvP.name) == ("Kept", "Mine")
    # an older Goldfang that wrote the one goal again after the split: the newer of the two is Normal's
    for at, name in ((1, "Kept"), (1894000000, "Newer")):
        L, ns = boot(later + f"GoldfangDB.settings.goal = {{ name = 'Newer', gold = 5, at = {at} }}\n")
        s = L.execute("return GoldfangDB.settings")
        assert s.goal is None and s.goals.Normal.name == name and s.goals.PvP.name == "Mine"


def test_a_goal_set_on_pvp_leaves_the_normal_goal_alone():
    data = DATA.replace("plan = { rulesets", """plan = { goalSets = {
        Normal = { name = "Mount at 40", character = "Bank Ember", gold = 1000000, level = 40, at = 1794000000, source = "game" },
        PvP = { name = "Mount at 40", gold = 1000000, level = 40, at = 0, source = "config" } },
      goalIdeasSets = { Normal = { { name = "Epic mount at 60", gold = 10000000, level = 60 } },
                        PvP = { { name = "Level 60", character = "Tarn Ember", gold = 5000, level = 60 } } },
      rulesets""", 1)
    L, ns = load_addon(data, setup=RULES + SAVED + OLD_GOAL)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # on the PvP priest: nothing set here yet, so the companion's goal for PvP, and PvP's ideas
    assert ns.MyGoal() is None and ns.GoalInUse().source == "config" and ns.GoalIdeas()[1].name == "Level 60"
    ns.SetGoalField("name", "Epic at 60")
    ns.SetGoalField("gold", 10000000)
    g = L.execute("return GoldfangDB.settings.goals")
    assert (g.PvP.name, g.PvP.gold) == ("Epic at 60", 10000000) and ns.GoalPending()
    assert (g.Normal.name, g.Normal.gold, g.Normal.character) == ("Mount at 40", 1000000, "Bank Ember")   # untouched
    ns.ResetGoal()
    assert L.execute("return GoldfangDB.settings.goals.PvP.reset") is True and g.Normal.name == "Mount at 40"
    # on a Normal character: its own goal, in use, and Normal's ideas
    L.execute("MOCK.rules = {}")
    assert ns.GoalSetting().name == "Mount at 40" and ns.GoalInUse().source == "game" and not ns.GoalPending()
    assert ns.GoalIdeas()[1].name == "Epic mount at 60"
    ns.SetGoal(L.table_from({"name": "Bags", "gold": 50000}))
    assert g.Normal.name == "Bags" and g.PvP.reset is True
    # data from before the split (one goalSet): Normal's only
    ns.data.plan.goalSets = None
    ns.data.plan.goalSet = L.table_from({"name": "Old one", "source": "config"})
    assert ns.GoalInUse().name == "Old one"
    L.execute("MOCK.rules = { [31] = true }")
    assert ns.GoalInUse().name is None


def test_the_companion_reads_each_rulesets_goal_and_an_old_save_file_is_normals(tmp_path):
    sv = tmp_path / "Goldfang.lua"
    sv.write_text('GoldfangDB = { ["settings"] = { ["goal"] = { ["name"] = "Mount at 40", ["gold"] = 1000000, ["level"] = 40, '
                  '["at"] = 1794000000 } } }', encoding="utf-8")
    assert W.goals_from_game(sv) == {"Normal": {"target": 1000000, "at": 1794000000, "source": "game", "name": "Mount at 40", "level": 40}}
    assert W.goal_from_game(sv)["name"] == "Mount at 40" and W.goal_from_game(sv, "PvP") is None
    sv.write_text('GoldfangDB = { ["settings"] = { ["goals"] = { '
                  '["Normal"] = { ["name"] = "Mount at 40", ["gold"] = 1000000, ["level"] = 40, ["at"] = 1794000000 }, '
                  '["PvP"] = { ["name"] = "Epic at 60", ["character"] = "Tarn Ember", ["gold"] = 10000000, ["level"] = 60, ["at"] = 1794500000 }, '
                  '["RP"] = { ["at"] = 1794600000, ["reset"] = true } } } }', encoding="utf-8")
    # a class whose quest gives the mount: 0 gold and a chosen character is a goal, "back to the default" isn't one
    free = {"name": "Mount at 40", "character": "Lira Ember", "gold": 0, "level": 40, "at": 5}
    assert W._game_goal(free) == {"target": 0, "at": 5, "source": "game", "name": "Mount at 40", "character": "Lira Ember", "level": 40}
    assert W._game_goal({"at": 5, "reset": True}) == {"at": 5} == W._game_goal({"at": 5, "gold": 0})
    g = W.goals_from_game(sv)
    assert g["PvP"] == {"target": 10000000, "at": 1794500000, "source": "game", "name": "Epic at 60", "character": "Tarn Ember", "level": 60}
    assert g["Normal"]["name"] == "Mount at 40" and g["RP"] == {"at": 1794600000}


def test_the_companion_plans_two_rulesets_for_two_goals(con, addons, tmp_path, monkeypatch):  # noqa: F811
    _two_rulesets(con)
    sv = tmp_path / "Goldfang.lua"
    sv.write_text('GoldfangDB = { ["settings"] = { ["goals"] = { '
                  '["PvP"] = { ["name"] = "Epic at 60", ["gold"] = 10000000, ["level"] = 60, ["at"] = 1794500000 } } } }',
                  encoding="utf-8")
    monkeypatch.setattr(W, "_save_file", lambda con: sv)
    goals = W.current_goals(con, {"goal": {"name": "Mount at 40", "gold": "100g", "level": 40}})
    assert sorted(goals) == ["Normal", "PvP"]
    assert (goals["PvP"]["name"], goals["PvP"]["target"], goals["PvP"]["level"]) == ("Epic at 60", 10000000, 60)
    assert (goals["Normal"]["name"], goals["Normal"]["target"], goals["Normal"]["level"]) == ("Mount at 40", 1000000, 40)
    d = W.build_data(con, addons, {"Tarn Ember": {}}, goal=goals["Normal"], goals=goals)
    adv = d["plan"]["advice"]
    pvp, normal = adv["Vault Ember"]["goal"], adv["Bank Ember"]["goal"]
    assert (pvp["name"], pvp["mount"], pvp["goalLevel"], pvp["owner"], pvp["gold"]) == ("Epic at 60", 10000000, 60, "Tarn Ember", 80000)
    assert (normal["name"], normal["mount"], normal["goalLevel"], normal["owner"], normal["gold"]) == \
        ("Mount at 40", 1000000, 40, "Lira Ember", 1000000)
    sets = d["plan"]["goalSets"]
    assert (sets["PvP"]["name"], sets["PvP"]["gold"], sets["PvP"]["character"], sets["PvP"]["source"]) == \
        ("Epic at 60", 10000000, "Tarn Ember", "game")
    assert (sets["Normal"]["name"], sets["Normal"]["character"], sets["Normal"]["source"]) == ("Mount at 40", "Lira Ember", "config")
    assert d["plan"]["goalSet"] == sets["Normal"]
    assert set(d["plan"]["goalIdeasSets"]) == {"Normal", "PvP"}
    assert all(i["character"] == "Tarn Ember" for i in d["plan"]["goalIdeasSets"]["PvP"])
    # a gold-only goal on PvP is at the PvP goal character's level now
    sv.write_text('GoldfangDB = { ["settings"] = { ["goals"] = { ["PvP"] = { ["name"] = "Bags", ["gold"] = 50000, ["level"] = false, '
                  '["at"] = 1794500000 } } } }', encoding="utf-8")
    goals = W.current_goals(con, {})
    assert goals["PvP"]["level"] == 20 and goals["PvP"]["noLevel"] and goals["Normal"]["name"] == "Mount at 40"


def test_with_no_goal_set_the_companions_default_follows_the_goal_characters_level(con, tmp_path, monkeypatch):  # noqa: F811
    """2026-12-21 (the addon-only review past 40; the owner: "yes do both and build it"): with no goal in Goldfang's
    Settings and none in the config, a goal character under 40 plans for riding at 40, one of 40 or over for the epic
    mount at 60 at Mount money's gold for 60 (settings.goal60), as the game's ns.DefaultGoal does. A goal set anywhere
    is kept as it is."""
    _two_rulesets(con)
    sv = tmp_path / "Goldfang.lua"
    sv.write_text('GoldfangDB = { ["settings"] = { ["goal60"] = 12000000, ["goals"] = { ["Normal"] = { ["at"] = 1794600000, '
                  '["reset"] = true } } } }', encoding="utf-8")
    monkeypatch.setattr(W, "_save_file", lambda con: sv)
    goals = W.current_goals(con, {})
    assert (goals["Normal"]["name"], goals["Normal"]["level"]) == ("Mount at 40", 40)   # (Lira Ember: 30)
    con.execute("INSERT INTO character_xp VALUES ('Lira Ember', ?, 45, 0, 8800, 3600)", (T0 + 60,))
    goals = W.current_goals(con, {})
    assert (goals["Normal"]["name"], goals["Normal"]["target"], goals["Normal"]["level"]) == ("Epic mount at 60", 12000000, 60)
    assert W.current_goal(con, {}, "Normal")["name"] == "Epic mount at 60"
    assert goals["PvP"]["name"] == "Mount at 40"                                       # (Tarn Ember: 20)
    # a goal set in the game, or in the config, stays
    assert W.current_goals(con, {"goal": {"name": "Mount at 40", "gold": "100g", "level": 40}})["Normal"]["name"] == "Mount at 40"
    sv.write_text('GoldfangDB = { ["settings"] = { ["goals"] = { ["Normal"] = { ["name"] = "Bags", ["gold"] = 50000, ["level"] = 40, '
                  '["at"] = 1794500000 } } } }', encoding="utf-8")
    assert W.current_goals(con, {})["Normal"]["name"] == "Bags"


def test_no_mail_to_your_character_of_the_other_side():
    """2026-12-22, the product review: Forever has no mail across factions. A side nobody recorded counts as the same"""
    L, ns = boot()
    L.execute("""UnitFactionGroup = function() return "Horde" end
      GoldfangDB.chars["Vault Ember - "].faction = "Alliance" """)
    assert not ns.CanMail("Vault Ember") and ns.BankCharacter() is None
    L.execute("""GoldfangDB.chars["Vault Ember - "].faction = "Horde" """)
    assert ns.CanMail("Vault Ember") and ns.BankCharacter() == "Vault Ember"
    L.execute("""GoldfangDB.chars["Vault Ember - "].faction = nil""")
    assert ns.CanMail("Vault Ember") and not ns.CanMail("Bank Ember")                # (Bank Ember: another ruleset)


def test_the_companions_errands_never_mail_across_factions(con, addons):  # noqa: F811
    con.executemany("INSERT INTO addon_characters (character, faction) VALUES (?,?)",
                    [("Tarn Ember", "H"), ("Vault Ember", "A"), ("Oro Ember", "H")])
    LEATHER = 2318
    chars = {"Tarn Ember": {}, "Vault Ember": {}, "Oro Ember": {}}
    plans = {"Tarn Ember": {"Leatherworking": {"from": 55, "capNow": 75,
                                              "matsNow": [{"item": LEATHER, "qty": 40, "vendor": False}]}}}
    inv = pd.DataFrame([("Vault Ember", "bags", LEATHER, 30), ("Oro Ember", "bags", LEATHER, 10)],
                       columns=["character", "location", "item_id", "quantity"])
    prices = pd.DataFrame({"price": {LEATHER: 300}, "DBRegionSaleAvg": {LEATHER: 300}, "DBRegionSoldPerDay": {LEATHER: 5000},
                           "name": {LEATHER: "Light Leather"}})
    out = AL.plans(con, addons, chars, inv, plans, [], prices, {"Vault Ember": 30000, "Oro Ember": 30000}, "Tarn Ember")
    to = lambda c: [(t["kind"], t["to"]) for t in out[c]["todo"] if t["kind"] in ("mail", "gold")]
    assert to("Vault Ember") == [] and to("Oro Ember") == [("mail", "Tarn Ember"), ("gold", "Tarn Ember")]


def test_a_crafts_reagents_never_come_from_a_character_of_the_other_side(con, addons):  # noqa: F811
    """2026-12-22, the product review: "make: Lira Ember (Mining)" for a mat that could never be mailed over"""
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 105, "max": 150, "spells": {2663}}},
             "Lira Ember": {"Mining": {"rank": 118, "max": 150, "spells": {2657}}}}
    con.execute("INSERT INTO apphelper_blocks VALUES (9,'AUCTIONDB_REGION_SALE','Forever-US',1,3,1)")
    con.executemany("INSERT INTO apphelper_values VALUES (9,?, 'DBRegionSoldPerDay', 30.0)", [(f"i:{i}",) for i in (2770, 2840, 2853)])
    con.executemany("INSERT INTO addon_characters (character, faction) VALUES (?,?)", [("Tarn Ember", "H"), ("Lira Ember", "A")])

    def bar():
        crafts = W.build_data(con, addons, chars)["plan"]["crafts"]
        return next(r for c in crafts if c["name"] == "Copper Bracers" for r in c["reagents"] if r["item"] == 2840)
    assert "make" not in bar()
    con.execute("UPDATE addon_characters SET faction='H' WHERE character='Lira Ember'")
    assert bar()["make"] == "Lira Ember (Mining)"
