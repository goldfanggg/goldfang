"""The menu cross-check (2026-12-11, the owner: "can we do some cross checks on each menu item and see if some of the
functions or objectives of each is duplicated anywhere?"; then "As you recommend"): one goal figure everywhere, one
place each for the gold plan, gathering, flip results, comparisons and the bounty, and the clicks that went to the
wrong page."""
from tests.test_alts_raid_review import ALTS, boot, tab

GOAL = """local ns = ...
  ns.data.plan.advice = ns.data.plan.advice or {}
  ns.data.plan.advice[ns.PlayerName()] = { goal = { name = "Mount at 40", owner = ns.PlayerName(), goalLevel = 40, level = 26,
    target = 1000000, total = 400000, gold = 100000, liquid = 300000, short = 300000, projected = 700000, pct = 0.4 } }
  ns.session.startMoney = MOCK.money - 50000   -- (5g made since logging in)"""


def _guide_on(L, ns):
    L.execute("""local ns = ...
      ns.GuideOn = function() return true end
      ns.GuideSteps = function() return { { title = "Kill boars", st = { k = "k", q = 0 } } } end""", ns)


def test_the_goal_reads_the_same_on_today_plan_and_the_guide_box():
    L, ns = boot(ALTS)
    L.execute(GOAL, ns)
    n = ns.GoalNow(L.execute("local ns = ...; return ns.data.plan.advice[ns.PlayerName()].goal", ns))
    assert (int(n.gold), int(n.total), int(n.short)) == (150000, 450000, 250000)   # (the session's 5g counted)
    assert ns.GoalWords(n) == "15g / 100g" and ns.GoalItemsWords(n) == "+30g in items to sell"
    # the guide box's mount figure
    ns.SetMountMoney(True)
    assert ns.MountLine()[0] == "15g/100g"
    # Plan's tile
    plan = tab(L, "plan")
    assert plan[0]["tiles"][1]["value"] == "15g / 100g"
    # Today's tile and bar, the guide on; the tile opens Plan (it opened Where gold pays)
    _guide_on(L, ns)
    today = tab(L, "today")
    tile = next(t for t in today[0]["tiles"].values() if t.label == "Mount at 40")
    assert tile.value == "15g / 100g"
    assert abs(next(d for d in today if d.get("progress") is not None)["progress"] - 0.45) < 1e-9
    L.eval("function(t) t.onClick() end")(tile)
    assert L.execute("local ns = ...; return ns.DetailsIs('plan')", ns)


def test_plan_links_to_quest_search_instead_of_a_table_that_broke_on_click():
    L, ns = boot(ALTS)
    L.execute(GOAL, ns)
    L.execute("""local ns = ...
      ns.QuestItems = function() return { { header = "Available here", note = "The Barrens, most gold per XP first" },
        { table = { cols = {}, rows = { { cells = { "15", "Boar Hunt", "Bob", "1200", "1s 00c", "" } } } } } } end
      ns.questPick = 123""", ns)
    plan = tab(L, "plan")
    assert not any(d.get("table") for d in plan)
    link = next(d for d in plan if d.get("title") == "1 quest to pick up here")
    assert link["sub"] == "First: Boar Hunt (most gold per XP first)"
    L.eval("function(ns) for _, d in ipairs(GoldfangCurrentItems()) do if d.title == '1 quest to pick up here' then d.onClick() end end end")(ns)
    assert L.execute("local ns = ...; return ns.DetailsIs('quests') and ns.questPick == nil", ns)


def test_the_raid_step_opens_markets_raids_tab_and_hints_name_todays_pages():
    L, ns = boot(ALTS)
    L.execute("GoldfangDB.settings.details = { tabs = { market = 'movers' } }")
    L.execute("local ns = ...; ns.P.stepClick('raid')", ns)
    assert L.execute("return GoldfangDB.settings.details.tabs.market") == "raids"
    assert L.execute("local ns = ...; return ns.DetailsIs('market')", ns)
    hints = [ns.P.clickHint(a) for a in ("smithing", "vendorflips", "route", "quests", "raid")]
    assert not any("tab)" in h and "Details >" not in h for h in hints)
    assert "Details > Professions > Crafting" in hints[0] and "Details > Where gold pays" in hints[2]


def test_the_gold_plan_is_on_gold_and_gathering_on_where_gold_pays():
    L, ns = boot(ALTS)
    L.execute(GOAL, ns)
    L.execute("""local ns = ...
      ns.data.plan.advice[ns.PlayerName()].options = { { key = "mine", title = "Mine Iron", verdict = "do", why = "It pays. More here." } }""", ns)
    gold = [d.get("header") for d in tab(L, "gold") if d.get("header")]
    assert "Best ways to make gold now" in gold and "Today's bounty" not in gold and "How you compare" not in gold
    assert "Gathering that pays now" not in gold and "Farms for your class" not in gold
    market = [d.get("header") for d in tab(L, "market") if d.get("header")]
    assert "Best ways to make gold now" not in market and "Best gold for your time" not in market
    assert not any((h or "").startswith("Mail to") for h in market)


def test_the_bounty_and_how_you_compare_are_on_trophies():
    L, ns = boot(ALTS)
    L.execute("""local ns = ...
      ns.BountyText = function() return "Today's bounty: Earn 50s 00c out in the world" end
      ns.CompareText = function() return "2g an hour this week: more than 70% of players" end""", ns)
    titles = [d.title for d in ns.TrophyItems().values() if d.title]
    assert "Today's bounty: Earn 50s 00c out in the world" in titles
    assert "2g an hour this week: more than 70% of players" in titles


def test_the_scorecard_keeps_its_verdict_and_flips_keep_the_numbers():
    L, ns = boot(ALTS)
    L.execute("""local ns = ...
      ns.data.plan.scorecard = { minSample = 10, resale = { by = { flip = { bought = 12, sold = 11, profit = 500 },
        snipe = { bought = 3, sold = 2, profit = -40 } } } }""", ns)
    rows = {d.title: d for d in ns.ScorecardItems(ns.PlayerName()).values() if d.title}
    assert rows["Flips"].value is None and rows["Flips"].pill == "trust it"
    assert rows["Flips"].sub == "They made money over the last 30 days."
    assert rows["Snipes"].sub == "Not enough sold yet to judge."
    L.eval("function(r) r.onClick() end")(rows["Flips"])
    assert L.execute("local ns = ...; return ns.DetailsIs('flips')", ns)


def test_reviews_gold_keeps_the_chart_and_links_to_characters():
    L, ns = boot(ALTS)
    L.execute("""local ns = ...
      ns.data.plan.stats = ns.data.plan.stats or {}
      ns.data.plan.stats.gold = { series = { { t = 1765000000, c = 10000 }, { t = 1765090000, c = 20000 } },
        chars = { { char = "Tarn Ember", t = 1765090000, c = 20000 } } }""", ns)
    titles = [d.title for d in ns.P.statsItems(ns.PlayerName()).values() if d.title]
    assert "Gold across your characters" in titles and "Each character's gold" in titles and "Tarn Ember" not in titles
