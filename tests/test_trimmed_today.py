"""The trimmed Today and arrow (2026-11-25, the owner: "1/2/3/4/6 are good to go"; work/night/guide_screen_proposal.html).
Today, for a character the guide is on: the guide's step first with "then ..." under it, the goal in one line, the gold
folded under "Gold today (N)", the other characters under "Your other characters (N)", Goldfang's own problems one line.
The others keep the gold plan, tidied the same way. The arrow: "120 yd · who"; coordinates and a useful why on hover."""
from tests.test_addon_lua import load_addon
from tests.test_alts_raid_review import ALTS
from tests.test_guide import SETUP as GUIDE_SETUP
from tests.test_opportunities import DATA, SETUP as OPP_SETUP, strip
from tests.test_quests import DB
from wowgold import questdb as QD

STEPS = "z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103"
GOAL = """function(ns) ns.data.plan.advice = ns.data.plan.advice or {}
  ns.data.plan.advice['Tarn Ember'] = { goal = { name = 'Mount at 40', total = 340000, target = 1000000, pct = 0.34,
    level = 26, goalLevel = 40, projected = 1100000, short = 0 } }
  GoldfangDB.settings.setupDone = true end"""


def boot(guide=True):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": STEPS})
    L, ns = load_addon(DATA.replace("plan = {", "plan = {" + ALTS, 1), setup=OPP_SETUP + GUIDE_SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.money = 100000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # (a character that's had its first questions, 2026-11-25: the path, dungeon and group quests)
    L.globals().GoldfangDB.guideSetup = L.eval("{}")
    L.globals().GoldfangDB.guideSetup[ns.PlayerName()] = True
    L.globals().GoldfangDB.guideMoney = L.eval("{}")   # (and Mount money answered, off: 2026-11-25)
    L.globals().GoldfangDB.guideMoney[ns.PlayerName()] = False
    if ns.GuideInvalidate:
        ns.GuideInvalidate()
    L.eval(GOAL)(ns)
    if not guide:
        L.execute("GoldfangDB.settings.guide = false")
    ns.GuideInvalidate()
    return L, ns


def today(L):
    L.execute("SlashCmdList.GOLDFANG('today')")
    return [dict(d) for d in L.execute("return GoldfangCurrentItems()").values()]


def title(d):
    return strip(d.get("title") or d.get("header") or d.get("text") or "")


def test_today_on_the_guide_leads_with_gold_then_the_step_then_the_goal_and_folds_the_rest():
    L, ns = boot()
    assert ns.TodayOnGuide()
    rows = today(L)
    t = [title(d) for d in rows]
    # (2026-11-29, the owner: "Do all" of "gold leads the Today screen": your gold first, then the guide's step; since
    # 2026-12-10 your gold, this session and the goal as tiles, the goal's bar, then the step as the page's one card)
    tiles = [dict(x) for x in rows[0]["tiles"].values()]
    assert [x["label"] for x in tiles] == ["Your gold", "This session", "Mount at 40"]
    assert strip(tiles[2]["value"]) == "34g / 100g" and "level 26 of 40" in tiles[2]["tip"]   # (ns.GoalWords, 2026-12-11)
    assert rows[1]["progress"] == 0.34 and rows[1]["label"] == "On track" and rows[1]["right"] == "Level 26 of 40"
    assert t[2] == "Accept Pacify the Centaur" and strip(rows[2]["sub"]) == "then Accept Elsewhere" and rows[2]["pill"] == "now"
    assert rows[2]["card"] and "Why: here in Thousand Needles" in rows[2]["tip"]      # the detail on hover
    assert not L.eval("GoldfangDetailsFrame.card:IsShown()")                         # no goal card: the tile and bar
    gold = next(d for d in rows if title(d).startswith("Gold today ("))
    n = int(title(gold)[len("Gold today ("):-1])
    assert n > 0 and "1. " in gold["tip"]
    # your other characters: one line each, a click to Characters (their errands were here too, the same as there)
    head = next(i for i, d in enumerate(rows) if d.get("header") == "Your other characters")
    lira = next(d for d in rows[head:] if title(d) == "Lira Ember")
    assert "thing" in strip(lira["sub"]) or "nothing to do" in strip(lira["sub"])
    lira["onClick"](lira)
    assert L.execute("return GoldfangDB.settings.details.section") == "characters"
    assert not any(d.get("num") for d in today(L))                                # no gold steps on screen
    # a click opens the Gold page, where today's steps are with the rest of the gold plan (2026-12-11, the cross-check:
    # it folded open here)
    rows = today(L)
    gold = next(d for d in rows if title(d).startswith("Gold today ("))
    gold["onClick"](gold)
    assert L.execute("return GoldfangDB.settings.details.section") == "gold"
    rows = [dict(d) for d in L.execute("return GoldfangCurrentItems()").values()]
    assert rows[0].get("header") == "Today's steps" and sum(1 for d in rows if d.get("num")) == n


def test_the_goal_line_says_how_short_it_will_be_at_your_pace():
    L, ns = boot()
    g = ns.data["plan"]["advice"]["Tarn Ember"]["goal"]
    g["short"], g["topupHours"], g["projected"] = 120000, 2.5, g["target"] - 120000
    rows = today(L)
    assert rows[1]["label"] == "12g 00s short at your pace"                       # (the goal's bar)
    assert "~2.5 h of farming covers it" in rows[0]["tiles"][3]["tip"]


def test_today_off_the_guide_keeps_the_gold_plan_and_folds_the_other_characters():
    L, ns = boot(guide=False)
    assert not ns.TodayOnGuide()
    rows = today(L)
    assert L.eval("GoldfangDetailsFrame.card:IsShown()")                             # the card, as before
    assert any(d.get("num") == 1 for d in rows)                                   # the gold steps, on screen
    assert not any(title(d).startswith("Gold today") for d in rows)
    assert any(d.get("header") == "Your other characters" for d in rows)          # (one line each, as on the guide)
    assert any(title(d) == "Lira Ember" for d in rows) and not any(d.get("header") == "Lira Ember" for d in rows)


def test_a_goldfang_problem_is_one_line_on_today_on_the_guide_too():
    L, ns = boot()
    ns.NoteError("Interface/AddOns/Goldfang/Guide.lua:812: attempt to index a nil value")
    rows = today(L)
    assert title(rows[-1]) == "1 Goldfang problem · click for details" and "Guide.lua:812" in rows[-1]["tip"]
    assert not any("Guide.lua" in title(d) for d in rows)
    rows[-1]["onClick"](rows[-1])
    assert any(title(d).startswith("Goldfang error: Guide.lua:812") for d in today(L))


def test_todays_guide_row_skips_on_right_click_and_asks_the_guides_question():
    L, ns = boot()
    row = today(L)[2]
    assert "Right-click: skip this step" in row["click"]
    row["onRightClick"](row)
    assert title(today(L)[2]) == "Accept Elsewhere"
    ns.GuideUnskip()
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()                              # skipped twice: the guide asks
    rows = today(L)
    q = next(i for i, d in enumerate(rows) if title(d) == "Leave Pacify the Centaur out from now on?")
    assert [title(d) for d in rows[q + 1:q + 3]] == ["Yes, leave it out", "No, keep it"]
    rows[q + 2]["onClick"](rows[q + 2])
    assert ns.GuideLeaveAsk() is None


# ------------------------------------------------------------------------------------------------ the arrow

def arrow(L, ns, where, title, why, yards=120):
    L.execute("CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end")
    ns.ArrowBearing = L.eval(f"function() return {yards}, 0 end")
    ns.PathVia = None
    ns.ArrowTarget(L.table_from(where), title, why)
    return strip(L.eval("GoldfangArrow.dist:GetText()")), strip(L.eval("GoldfangArrow.text:GetText()"))


def test_the_arrow_says_how_far_and_who_with_the_rest_on_hover():
    L, ns = boot()
    dist, text = arrow(L, ns, {"area": 400, "x": 52.3, "y": 41.0, "who": "Mottled Boar"}, "Kill 10 Mottled Boar",
                       "here in Thousand Needles, on your route")
    assert dist == "120 yd · ~15 s\nMottled Boar" and text == ""   # (who on its own line)
    tip = list(ns.ArrowTip().values())
    assert tip[0] == "Kill 10 Mottled Boar" and "Mottled Boar · Thousand Needles 52.3, 41.0" in tip
    assert not any(l.startswith("Why") for l in tip)                              # the route's order isn't news
    dist, _ = arrow(L, ns, {"area": 400, "x": 52.3, "y": 41.0}, "Your corpse", None, yards=2500)
    assert dist == "2,500 yd · ~6 min\nYour corpse"                              # no who: the step


def test_the_why_shows_on_hover_only_when_it_says_something():
    L, ns = boot()
    assert ns.UsefulWhy("here in Durotar, on your route") is None
    assert ns.UsefulWhy("next on your route, The Barrens") is None
    assert ns.UsefulWhy("after that, on your route") is None
    assert ns.UsefulWhy("your quest log is full: drop one first") == "your quest log is full: drop one first"
    assert ns.UsefulWhy("here in Durotar, on your route · Ally still needs it") == "Ally still needs it"
    arrow(L, ns, {"area": 400, "x": 52.3, "y": 41.0, "who": "Thork"}, "Fly to Orgrimmar", "flying saves 4 min")
    assert "Why: flying saves 4 min" in list(ns.ArrowTip().values())


def test_without_a_distance_the_arrow_says_where():
    L, ns = boot()
    L.execute("CreateVector2D = CreateVector2D or function(x, y) return { x = x, y = y } end")
    ns.ArrowBearing = L.eval("function() return nil, nil, 'on another continent' end")
    ns.PathVia = None
    ns.ArrowTarget(L.table_from({"area": 400, "x": 52.3, "y": 41.0, "who": "Thork"}), "Hand in", None)
    assert strip(L.eval("GoldfangArrow.dist:GetText()")) == "It's on another continent, and Goldfang\nhas no boat or zeppelin to suggest."
    assert strip(L.eval("GoldfangArrow.text:GetText()")) == "Thork · Thousand Needles 52.3, 41.0"
