"""The Next box. 2026-11-23, the owner: "I dont like that this is like a block of text" (an icon per line, the step you're
on a lit card, the detail on hover). 2026-11-25, the trimmed default and a Skip button (the owner: "1/2/3/4/6 are good
to go"; work/night/guide_screen_proposal.html): four rows with the guide on, the step with where it is (place, yards,
coordinates), one row of context, "then X · then Y", a status line with Skip and Open; everything else on hover or in
Open. With the guide off the box stays the gold plan."""
import re

from tests.test_guide import boot_with_steps

ROWS = """local t = {}
  for _, f in ipairs(MOCK.frames) do
    if f._parent == GoldfangTracker.body and f._shown and f.title then
      t[#t + 1] = { title = f.title:GetText() or '', body = (f.body._shown and f.body:GetText()) or '',
        icon = f.icon._shown == true, lit = f.hl._shown == true, tip = f.tip and table.concat(f.tip, '\\n') or '',
        click = f.onClick ~= nil or f.questID ~= nil, right = f.onRightClick ~= nil, frame = f, top = f.top }
    end
  end
  table.sort(t, function(a, b) return a.top < b.top end)
  return t"""

BUTTONS = """local t = {}
  for _, b in ipairs(GoldfangTracker._buttons or {}) do
    if b._shown then t[#t + 1] = { text = b.text, frame = b, tip = b.tip and table.concat(b.tip, '\\n') or '' } end
  end
  return t"""


def plain(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s or "")


def rows(L, ns):
    ns.RefreshTracker()
    return [r for r in L.execute(ROWS).values()]


def titles(L, ns):
    return [plain(r.title) for r in rows(L, ns)]


def buttons(L):
    return {b.text: b for b in L.execute(BUTTONS).values()}


def click(L, frame, button=None):
    L.eval("function(f, b) f._scripts.OnClick(f, b) end")(frame, button)


def boot(log=True):
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    if log:
        L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, "
                  "objs = { { text = 'Galak Scout slain: 0/10', finished = false } } } }")
    ns.GuideInvalidate()
    return L, ns


def quiet(L, ns):
    """Nothing for the context row: no step or objective right here, nothing to restock, no question."""
    for f in ("GuideNearby", "GuideAsYouGo", "RestockLine", "PartyLines", "GuideUnneeded"):
        setattr(ns, f, L.eval("function() return nil end"))


# ------------------------------------------------------------------------------------------------ the four rows

def test_the_guides_box_is_four_rows_the_step_context_then_and_status():
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30.2, sub = 'from Longhorn', st = { q = 101 } } end")
    L.execute("UnitXPMax = function() return 1000 end; MOCK.xp = 420")
    r = rows(L, ns)
    t = [plain(x.title) for x in r]
    assert len(r) == 4, t
    assert t[0] == "Accept Pacify the Centaur" and r[0].lit and r[0].icon
    assert t[1] == "Also here: Accept Grimtotem Spying · 30 yd" and r[1].icon
    assert t[2] == "then Accept Elsewhere" and not r[2].icon                        # muted, one line
    assert t[3] == "L26 · 42% · Quests 0/20"
    # no gold, pace, crowd, goal row or quest list on the box itself
    assert not any(x.startswith(("Gold:", "Quests  ", "[", "XP ", "Right now")) for x in t)
    assert not L.eval("GoldfangTracker.goalRow and GoldfangTracker.goalRow:IsShown()")
    assert set(buttons(L)) == {"Skip", "Details"}
    assert not L.eval("GoldfangTracker.openTop:IsShown()")                          # (Details is on the status line)


def test_the_step_says_where_place_yards_and_coordinates_and_follows_you():
    L, ns = boot(log=False)
    quiet(L, ns)
    L.execute("MOCK.yd = 120")
    ns.ArrowBearing = L.eval("function() return MOCK.yd, 0 end")
    first = rows(L, ns)[0]
    assert plain(first.body) == "Cliffwatcher Longhorn · 120 yd · 46, 51"
    assert "Why: " in first.tip and "Click: the quest's details" in first.tip and "Right-click" in first.tip
    L.execute("MOCK.yd = 35")
    upd = L.eval("GoldfangTracker").GetScript(L.eval("GoldfangTracker"), "OnUpdate")
    upd(None, 0.6)
    assert plain(first.frame.body.GetText(first.frame.body)) == "Cliffwatcher Longhorn · 35 yd · 46, 51"
    # no distance (another continent): the zone and its coordinates
    ns.ArrowBearing = L.eval("function() return nil end")
    assert plain(rows(L, ns)[0].body) == "Cliffwatcher Longhorn · Thousand Needles 46, 51"


def test_the_context_row_is_the_first_of_question_here_restock_and_the_rest_are_on_hover():
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30, st = { q = 101 } } end")
    ns.GuideAsYouGo = L.eval("function() return { { q = 1, text = 'Scorpid Worker slain: 0/10' } } end")
    ns.RestockLine = L.eval("function() return 'Restock: food and drink (2 left) at Innkeeper, 40 yd' end")
    ns.GuideQuestion = L.eval("""function() return { title = 'Levelling or Completionist?', sub = 'Asked once, on your first login.',
      answers = { { text = 'Levelling', onClick = function() MOCK.answer = 'levelling' end },
                  { text = 'Completionist', onClick = function() MOCK.answer = 'all' end } } } end""")
    r = rows(L, ns)
    assert plain(r[1].title) == "Levelling or Completionist?" and "Asked once" in r[1].tip   # first, its detail on hover
    b = buttons(L)
    assert {"Levelling", "Completionist", "Skip", "Details"} == set(b)
    click(L, b["Completionist"].frame)
    assert L.eval("MOCK.answer") == "all"
    status = r[-1]
    for x in ("While you're here: Accept Grimtotem Spying", "As you go: Scorpid Worker slain: 0/10", "Restock: food and drink"):
        assert x in status.tip, x                                                 # not on the box: on the status hover
    # no question: the step right here; then the objectives as you go; then restocking
    ns.GuideQuestion = None
    assert titles(L, ns)[1] == "Also here: Accept Grimtotem Spying · 30 yd"
    ns.GuideNearby = L.eval("function() return nil end")
    assert titles(L, ns)[1] == "As you go: Scorpid Worker slain: 0/10"   # (stubbed: the words are GuideAsYouGo's)
    ns.GuideAsYouGo = L.eval("function() return nil end")
    assert titles(L, ns)[1].startswith("Restock: food and drink (2 left)")
    ns.RestockLine = L.eval("function() return nil end")
    assert len(titles(L, ns)) == 3                                               # nothing: no row for it


def test_the_guides_own_questions_ask_on_the_box_with_their_answers():
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()                              # skipped twice: leave it out?
    t = titles(L, ns)
    assert "Leave Pacify the Centaur out from now on?" in t
    b = buttons(L)
    assert {"Yes, leave it out", "No, keep it"} <= set(b)
    click(L, b["No, keep it"].frame)
    assert ns.GuideLeaveAsk() is None and not any("out from now on?" in x for x in titles(L, ns))
    assert "No, keep it" not in buttons(L)                                        # its buttons go with it


def test_the_status_line_has_the_goal_gold_and_right_now_on_hover_and_a_click_shows_your_quests():
    L, ns = boot()
    quiet(L, ns)
    L.execute("""ns_model = { steps = {
        { n = 1, meta = { title = 'Mail 2s 00c from Bank Ember (has 7g 65s 90c) to Tarn Ember', sub = 'Mailbox' } },
        { n = 2, meta = { title = 'Then post', sub = 'Copper Ore x7, Ruined Leather Scraps x15' } } } }""")
    ns.SummaryText = L.eval("function(ns) return function() ns.summaryModel = ns_model; ns.headGoal = '21%' end end")(ns)
    ns.data["plan"]["advice"] = L.eval("{}")
    ns.data["plan"]["advice"][ns.PlayerName()] = L.eval("{ goal = { name = 'Mount at 40' } }")
    ns.PaceLine = L.eval("function() return 'XP 6.2k/h · 7 in 26 m' end")
    ns.CrowdLine = L.eval("function() return '|cff8d8b85Here now:|r |cff5fbf5fno hostile mobs in view|r |cff8d8b85(quiet)|r' end")
    ns.GrindLine = L.eval("function() return 'Grinding Vile Familiar: 9c a kill' end")
    status = rows(L, ns)[-1]
    tip = status.tip
    assert "Goal: Mount at 40 · 21%" in tip
    assert "1. Mail 2s 00c from Bank Ember (has 7g 65s 90c) to Tarn Ember: Mailbox" in tip
    assert "2. Then post: Copper Ore x7, Ruined Leather Scraps x15" in tip
    assert "XP 6.2k/h · 7 in 26 m" in tip and "Here now: no hostile mobs in view (quiet)" in tip and "Grinding Vile Familiar" in tip
    assert "Quests 1/20 · " in tip and "Click: your quests" in tip
    assert not any(plain(x.title).startswith(("Gold:", "XP ")) for x in rows(L, ns))
    # a click: your quests under it, each with its objectives; another folds them
    assert not any(t.startswith("[") for t in titles(L, ns))
    click(L, rows(L, ns)[-1].frame)
    r = rows(L, ns)
    assert any("Pacify the Centaur" in plain(x.title) and plain(x.title).startswith("[") for x in r)
    assert L.eval("GoldfangDB.settings.nextQuestsShown") is True
    click(L, next(x for x in r if plain(x.title).startswith("L26 · ")).frame)
    assert not any(t.startswith("[") for t in titles(L, ns))


def test_the_quest_list_starts_folded_even_if_it_was_open_before():
    L, ns = boot()
    L.execute("GoldfangDB.settings.nextQuestsOpen = true")                     # the first version's key, left open
    assert not any(t.startswith("[") for t in titles(L, ns))
    assert L.eval("GoldfangDB.settings.nextQuestsOpen") is None


def test_details_opens_details_at_today_and_the_box_stays():
    # (2026-12-03, the owner: "the transition from next to plan is via 'open'... it's a weird interaction"; two layers)
    L, ns = boot()
    rows(L, ns)
    click(L, buttons(L)["Details"].frame)
    assert L.eval("GoldfangDetailsFrame:IsShown()") and L.eval("GoldfangTracker:IsShown()")
    assert L.eval("GoldfangDB.settings.details.section") == "today"


# ------------------------------------------------------------------------------------------------ Skip

def test_skip_and_right_click_on_the_step_skip_it_and_nothing_else_does():
    L, ns = boot(log=False)
    quiet(L, ns)
    assert titles(L, ns)[0] == "Accept Pacify the Centaur"
    skip = buttons(L)["Skip"]
    assert "Skip Accept Pacify the Centaur" in skip.tip and "right-click" in skip.tip
    click(L, skip.frame)
    assert titles(L, ns)[0] == "Accept Elsewhere"
    assert any("skipped Accept Pacify the Centaur" in m for m in L.eval("MOCK.chat").values())
    ns.GuideUnskip()
    r = rows(L, ns)
    assert plain(r[0].title) == "Accept Pacify the Centaur" and r[0].right
    assert not any(x.right for x in r[1:])                                         # only the step you're on
    # a right-click on the then line or the status line does nothing (no click of theirs either)
    L.execute("MOCK.picked = nil")
    ns.ShowDetails = L.eval("function() MOCK.picked = ns_pick() end")
    L.execute("ns_pick = function() return 'x' end")
    for x in r[1:]:
        click(L, x.frame, "RightButton")
    assert titles(L, ns)[0] == "Accept Pacify the Centaur" and L.eval("MOCK.picked") is None
    assert L.eval("GoldfangDB.settings.nextQuestsShown") is None
    # a left click on the step: its quest's details, not a skip
    click(L, rows(L, ns)[0].frame)
    assert L.eval("MOCK.picked") == "x" and titles(L, ns)[0] == "Accept Pacify the Centaur"
    # right-click: skipped
    click(L, rows(L, ns)[0].frame, "RightButton")
    assert titles(L, ns)[0] == "Accept Elsewhere"


def test_nothing_else_on_the_box_takes_a_right_click():
    # (2026-11-25: right-click to skip mustn't clash: the box had none, the title bar drags with the left button, and the
    # guide's item and target buttons (Buttons.lua) are their own frames)
    import pathlib
    src = pathlib.Path(__file__).resolve().parent.parent / "addon" / "Goldfang"
    tracker = (src / "Tracker.lua").read_text(encoding="utf-8")
    assert tracker.count("RightButton") == 2                                       # the blocks' RegisterForClicks and OnClick
    # (the Target button's own right-click makes its macro for your bars, 2026-11-28: its frame, not the box's)
    assert (src.parent / "Goldfang_Guide" / "Buttons.lua").read_text(encoding="utf-8").count("RightButton") == 1


# ------------------------------------------------------------------------------------------------ only when it matters

def test_party_shows_only_in_a_group_and_drop_only_when_the_log_is_nearly_full():
    L, ns = boot()
    quiet(L, ns)
    assert not any(t.startswith("Party") for t in titles(L, ns))
    ns.PartyLines = L.eval("function() return { 'Ally (12): Kill 10 Mottled Boar', 'Bob (11): Accept Lazy Peons' } end")
    party = next(r for r in rows(L, ns) if plain(r.title).startswith("Party: "))
    assert plain(party.title) == "Party: Ally (12): Kill 10 Mottled Boar · Bob (11): Accept Lazy Peons"
    ns.PartyLines = L.eval("function() return nil end")
    ns.GuideUnneeded = L.eval("function(log) return { { e = log[1], why = \"not on Goldfang's route\" } } end")
    t = titles(L, ns)
    assert not any(x.startswith("Drop") for x in t)
    assert "Not needed in your log: Pacify the Centaur (not on Goldfang's route)" in rows(L, ns)[-1].tip
    ns.QuestLogMax = L.eval("function() return 3 end")                             # 1 of 3: nearly full
    t = titles(L, ns)
    assert "Drop Pacify the Centaur" in t and t[-1] == "L26 · 0% · Quests 1/3"


def test_with_the_guide_off_the_box_is_the_gold_plan_as_before():
    L, ns = boot()
    L.execute("""ns_model = { steps = { { n = 1, meta = { title = 'Mail 2s 00c from Bank Ember (has 7g 65s 90c) to Tarn Ember', sub = 'Mailbox' } } } }""")
    ns.SummaryText = L.eval("function(ns) return function() ns.summaryModel = ns_model end end")(ns)
    ns.PaceLine = L.eval("function() return 'XP 6.2k/h · 7 in 26 m' end")
    L.execute("GoldfangDB.settings.guide = false")
    t = titles(L, ns)
    assert "1. Mail 2s 00c from Bank Ember (has 7g 65s 90c) to Tarn Ember" in t and "Right now" in t
    assert any(x.startswith("Quests  1/20") for x in t) and any(x.startswith("[") for x in t)   # the list, open
    assert buttons(L) == {} and L.eval("GoldfangTracker.openTop:IsShown()")


def test_each_kind_of_step_has_its_icon():
    L, ns = boot()
    I = ns.NextIcons
    icon = lambda lua: ns.NextStepIcon(L.eval(lua))
    assert icon("{ st = { k = 'a', q = 1 } }") == I.a
    assert icon("{ st = { k = 't', q = 1 } }") == I.t
    assert icon("{ st = { k = 'c', q = 1 }, where = { npc = true } }") == I.kill
    assert icon("{ st = { k = 'c', q = 1 }, where = { } }") == I.collect
    assert icon("{ st = { k = 'train', q = 0 } }") == I.train
    assert icon("{ st = { k = 'fly', q = 0 }, special = { title = 'Fly' } }") == I.fly
    L.execute("GetItemIcon = function(id) return id == 6948 and 'hearthstone.blp' or nil end")
    assert icon("{ st = { k = 'hearth', q = 0 }, special = { item = 6948 } }") == "hearthstone.blp"
    assert icon("{ st = { k = 'zzz', q = 0 } }") == I.map


# ------------------------------------------------------------- 2026-11-23, the owner: "it still feels very flat"

LAYOUT = """local t = {}
  for _, f in ipairs(MOCK.frames) do
    if f._parent == GoldfangTracker.body and f._shown and f.top then
      t[#t + 1] = { top = f.top, h = f.h, card = f.hl and f.hl._shown == true or false, icon = f.iconSize or 0,
        pad = f.pad or 0, title = f.title and f.title:GetText() or 'goal row' }
    end
  end
  table.sort(t, function(a, b) return a.top < b.top end)
  return t"""


def layout(L, ns):
    ns.RefreshTracker()
    return [dict(r) for r in L.execute(LAYOUT).values()]


def test_folded_the_title_bar_says_the_goal():
    L, ns = boot()
    ns.SummaryText = L.eval("function(ns) return function() ns.headGoalPct = 12; ns.headGoal = '12%' end end")(ns)
    ns.data["plan"]["advice"] = L.eval("{}")
    ns.data["plan"]["advice"][ns.PlayerName()] = L.eval("{ goal = { name = 'Mount at 40' } }")
    ns.RefreshTracker()
    assert plain(L.eval("GoldfangTracker.head:GetText()")) == "Next"               # open: the goal is on the status hover
    L.execute("GoldfangDB.settings.trackerCollapsed = true")
    ns.RefreshTracker()
    assert plain(L.eval("GoldfangTracker.head:GetText()")) == "Next  Mount at 40 · 12%"
    assert titles(L, ns) == [] and buttons(L) == {} and L.eval("GoldfangTracker.openTop:IsShown()")


def test_the_step_youre_on_is_a_card_and_the_rest_sit_tight_under_it():
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    quiet(L, ns)
    ns.RestockLine = L.eval("function() return 'Restock: food and drink (2 left) at Innkeeper, 40 yd' end")
    rs = layout(L, ns)
    card, ctx, then = rs[0], rs[1], rs[2]
    assert plain(card["title"]) == "Accept Pacify the Centaur" and plain(then["title"]).startswith("then Accept Elsewhere")
    assert card["card"] and card["icon"] == 18 and card["pad"] == 7
    assert not ctx["card"] and ctx["icon"] == 16 and ctx["h"] == 16              # one line, no line's gap under it
    assert ctx["top"] == card["top"] + card["h"] + 7                           # a little space under the card
    assert then["top"] - (ctx["top"] + ctx["h"]) == 2                          # one section: two tight lines
    edges = L.execute("local n = 0 for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f.hl and f.hl._shown "
                      "then for _, e in ipairs(f.edges) do if e._shown then n = n + 1 end end end end return n")
    assert edges == 4                                                          # its edge, all round


def test_the_status_line_has_a_divider_and_nothing_overlaps_at_any_size():
    L, ns = boot()
    L.execute("ns_divs = function() return GoldfangTracker._dividers or {} end")
    L.execute("GoldfangDB.settings.nextQuestsShown = true")                    # (the quest list open too)
    def check():
        rs = layout(L, ns)
        for a, b in zip(rs, rs[1:]):
            assert b["top"] >= a["top"] + a["h"], (a, b)                        # no overlaps
        return rs
    base = check()
    divs = sorted(L.execute("local t = {} for k, d in ipairs(ns_divs()) do if d._shown then t[#t + 1] = d.top end end return t").values())
    assert len(divs) == 1                                                     # the steps | the status line
    assert all(not any(r["top"] < d < r["top"] + r["h"] for r in base) for d in divs)   # between rows, not through one
    for size in (0.6, 1.6):                                                    # Settings > Size: the box scales whole
        L.execute(f"GoldfangDB.settings.scale = {size}")
        ns.ApplyScale()
        assert check() == base and L.eval("GoldfangTracker:GetScale()") == size
    body_h = L.eval("GoldfangTracker.body:GetHeight()")
    assert body_h >= max(r["top"] + r["h"] for r in base)                     # the box is tall enough for all of it


# ------------------------------------------------------------------------------------------------ rows you click, not commands

def test_a_plan_leading_the_guide_stops_with_two_clicks_and_a_kept_zone_with_one():
    # 2026-12-03, the owner: "i dont expect many users to use commands at all the ui needs to be good and clear"; "make
    # them all clickable" ... "make sure the UI is clean and has good usability" (the step's why said "/gf class stop")
    from tests.test_guide import _cq, DB
    L, ns = boot_with_steps("z400 a100 c100 t100 z400 k1 a600 t600", {**DB["quests"], 600: _cq("Far Class Quest", 26, 11)})
    L.execute("MOCK.px, MOCK.py = 0.90, 0.90")
    ns.GuideInvalidate()
    quiet(L, ns)
    assert not any("click to stop" in t for t in titles(L, ns))
    ns.ClassCommand("on")
    r = rows(L, ns)
    assert plain(r[1].title) == "Class quests first · click to stop" and r[1].click and not r[1].right
    assert "/gf" not in r[0].tip                                                   # (the step's why: no command)
    click(L, r[1].frame)
    assert plain(rows(L, ns)[1].title) == "Click again to turn off class quests first" and ns.ClassFirst()
    click(L, rows(L, ns)[1].frame)
    assert not ns.ClassFirst() and not any("click to stop" in t for t in titles(L, ns))
    # a zone you kept the guide in: one click follows the route again
    ns.GuideFocus(400)
    row = next(x for x in rows(L, ns) if plain(x.title).startswith("Staying in"))
    assert plain(row.title) == "Staying in Thousand Needles · click to follow the route"
    click(L, row.frame)
    assert ns.GuidePinned() is None


def test_a_dungeon_at_its_best_is_planned_with_a_click_unless_you_said_no_to_dungeon_quests():
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.DungeonAdvice = L.eval("function() return { id = 718, name = 'Wailing Caverns', lo = 17, hi = 24, n = 6, xp = 12000 } end")
    L.execute("GoldfangDB.settings.dungeonQuests = true")
    r = rows(L, ns)
    assert plain(r[1].title) == "Wailing Caverns is at its best now · click to plan the run" and "levels 17-24" in r[1].tip
    click(L, r[1].frame)
    assert L.execute("local _, v = next(GoldfangDB.dungeonPlan or {}); return v") == 718
    L.execute("GoldfangDB.dungeonPlan = nil; GoldfangDB.settings.dungeonQuests = false")
    assert not any("at its best" in t for t in titles(L, ns))


def test_the_box_never_tells_you_to_type_a_command():
    L, ns = boot()
    quiet(L, ns)
    ns.GuideUnneeded = L.eval("function(log) return { { e = log[1], why = 'not on the route' }, { e = log[1], why = 'x' } } end")
    ns.QuestLogMax = L.eval("function() return 3 end")
    every = [plain(x.title) + "\n" + x.body + "\n" + x.tip for x in rows(L, ns)] + [b.tip for b in buttons(L).values()]
    assert not any("/gf" in t for t in every), [t for t in every if "/gf" in t]


def test_the_arrow_sent_elsewhere_has_a_row_back_to_the_guide():
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.ArrowOverride({"area": 400, "x": 50.0, "y": 50.0}, "Brumn Winterhoof", "the nearest a mining trainer", "arrive")
    row = next(x for x in rows(L, ns) if plain(x.title).startswith("Arrow:"))
    assert plain(row.title) == "Arrow: Brumn Winterhoof · click for the guide again" and "nearest" in row.tip
    click(L, row.frame)
    assert ns.arrowOverride is None and not any(t.startswith("Arrow:") for t in titles(L, ns))


def test_the_gold_side_needs_no_commands_either():
    # 2026-12-03, the owner: "yes do the gold side too"
    import pathlib
    from tests.test_ui_1127 import boot as uiboot, ALTS
    L, ns = uiboot(ALTS)
    # a watch is added from Details > Gold: a box takes a name or a shift-clicked item
    row = next(d for d in ns.GoldItems().values() if d.title == "Watch an item")
    L.execute("ns_got = nil")
    ns.Prompt = L.eval("function(text, default, fn) ns_prompt = fn end")
    row.onClick()
    L.execute("ns_prompt('|cff1eff00|Hitem:2772::::::::|h[Iron Ore]|h|r')")
    assert L.eval("GoldfangDB.settings.watch[2772]") is True
    # Settings > Help: report, check, what's new, the tour
    help_rows = [d.title for d in ns.SettingsItems("help").values() if d.title]
    assert help_rows[:4] == ["Report a bug or an idea", "Check everything works", "What's new", "The tour"]
    # no text the player sees names a command (chat replies to a command typed and the /gf help line aside)
    src = pathlib.Path(__file__).resolve().parent.parent / "addon" / "Goldfang"
    for f in ("Gold.lua", "MarketView.lua", "Plan.lua", "AH.lua", "Crafting.lua", "Bags.lua", "Settings.lua", "Professions.lua"):
        for n, line in enumerate((src / f).read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("--")[0]
            if "/gf" in code and "Print(" not in code:
                raise AssertionError(f"{f}:{n}: {line.strip()}")


def test_details_guide_finds_the_nearest_with_a_click():
    L, ns = boot(log=False)
    row = next(d for d in ns.GuideItems().values() if d.title == "Repair")
    ns.NearestService = L.eval("function() return { area = 400, x = 50, y = 50, who = 'Grunt Smith' }, 120 end")
    row.onClick()
    assert ns.arrowOverride is not None and ns.arrowOverride.title == "Grunt Smith"


# ------------------------------------------------------------------------------------------------ the map's route line

def _map_boot():
    """Thousand Needles (1441) is world 0-1000 yards; a city (1413 here) is a 200-yard square inside it, at 400-600"""
    L, ns = boot(log=False)
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v)
        if map == 1413 then return 1, { x = 400 + (1 - v.y) * 200, y = 400 + (1 - v.x) * 200 } end
        return 1, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end""")
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'In the city', where = { area = 17, x = 0, y = 0 } },
        { title = 'Out in the zone', where = { area = 400, x = 10, y = 10 } } } end end""")(ns)
    return L, ns


def test_the_map_line_has_the_steps_of_a_city_on_its_zones_map_and_starts_at_you_in_the_city():
    # 2026-12-03, the owner: "sometimes I see these lines for the route on my map but sometimes its just pieces or not
    # at all" (a city and its zone are two maps; each drew its own steps only)
    L, ns = _map_boot()
    pts = [(p.n, round(p.x, 1), round(p.y, 1)) for p in ns.GuideMapPoints(1441).values()]
    assert pts == [(1, 40.0, 40.0), (2, 10.0, 10.0)]                # (the city's corner at 40, 40 on its zone)
    assert [p.n for p in ns.GuideMapPoints(1413).values()] == [1]   # (the zone's step isn't inside the city)
    # you in the city: its zone's map draws the line from you
    L.execute("""C_Map.GetBestMapForUnit = function() return 1413 end
      C_Map.GetPlayerMapPosition = function(map) if map == 1413 then return { GetXY = function() return 0.5, 0.5 end } end end""")
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")              # (straight legs here)
    nl, nm, _ = ns.DrawGuideMap(L.eval("CreateFrame('Frame')"), 1441, 1000, 1000, 1)
    assert nm == 2 and nl == 2                                        # you -> the city's step -> the zone's


def test_the_route_shows_on_the_minimap_as_lines_cut_at_its_circle_and_a_dot_at_each_step():
    # 2026-12-04, the owner: "no path lines" (the minimap had none), then "yes do all four"; then "can the minimap be
    # lines between dots and fewer dots? It looked like a lot before, hard to see nodes for gathering"
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")              # (straight legs here)
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Just east', where = { area = 400, x = 50, y = 45 } } } end end""")(ns)
    L.execute("""C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end""")
    M = L.eval("CreateFrame('Frame')")
    size = L.eval("{ w = 1000, h = 1000 }")
    nl, nd = ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 150, 70, False, 0, 1)
    assert (nl, nd) == (1, 1)                                         # (100 yards: one line, the step's dot)
    # a step 400 yards off: the line stops at the minimap's edge (135 yards: 0.9 of its 150), no dot
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Far east', where = { area = 400, x = 80, y = 45 } } } end end""")(ns)
    nl, nd = ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 150, 70, False, 0, 1)
    assert (nl, nd) == (1, 0)
    # the route off in Settings (Display > Route on the map): nothing
    L.execute("GoldfangDB.settings.routeLines = false")
    assert tuple(ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 150, 70, False, 0, 1)) == (0, 0)


def test_the_map_line_goes_the_way_on_foot_the_arrow_does():
    # 2026-12-03, the owner: "they are also point to point but the arrow is pointing to a path, shouldn't these lines
    # follow that path?"
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Past the hill', where = { area = 400, x = 50, y = 45 } } } end end""")(ns)
    # (you at 40, 45: 100 yards straight; the walk round, world yards, 3 times that)
    L.eval("""function(ns)
      ns.WalkBusy = function() return false end
      ns.WalkLater = function(key, run, done) done(run()); return true end
      ns.WalkPath = function(c, an, aw, bn, bw) return { { an, aw }, { an - 150, aw }, { an - 150, bw }, { bn, bw } }, 400 end
    end""")(ns)
    canvas = L.eval("CreateFrame('Frame')")
    first, _, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    assert first == 1                                     # (under 120 yards: straight, as the arrow)
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Past the hill', where = { area = 400, x = 60, y = 45 } } } end end""")(ns)   # (200 yards)
    straight, _, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    walked, _, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    assert straight == 1 and walked == 3                  # straight till the walk's found, then round the hill
    # a walk hardly longer than the straight line: straight (the arrow's 1.25)
    L.eval("function(ns) ns.WalkPath = function(c, an, aw, bn, bw) return { { an, aw }, { an - 5, aw - 100 }, { bn, bw } }, 210 end end")(ns)
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Flat', where = { area = 400, x = 40, y = 70 } } } end end""")(ns)
    ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    assert ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)[0] == 1


def test_the_map_the_minimap_and_the_arrow_share_one_way():
    # 2026-12-04, the owner: "why arent the minimap, main map, arrow, and route all not using the same path? surely they
    # dont need to draw so much?" (each searched the way from you itself, and the lines went through camps the arrow
    # went round)
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Past the hill', where = { area = 400, x = 60, y = 45 } },
        { title = 'Further', where = { area = 400, x = 60, y = 75 } } } end end""")(ns)
    L.execute("""MOCK.searches = {}; MOCK.legs = 0""")
    L.eval("""function(ns)
      ns.WalkBusy = function() return false end
      ns.WalkLater = function(key, run, done) MOCK.searches[#MOCK.searches + 1] = key; done(run()); return true end
      ns.WalkPath = function(c, an, aw, bn, bw) return { { an, aw }, { an - 150, aw }, { an - 150, bw }, { bn, bw } }, 400 end
      local leg = ns.PathLeg
      ns.PathLeg = function(...) MOCK.legs = MOCK.legs + 1; return leg(...) end
    end""")(ns)
    canvas, M = L.eval("CreateFrame('Frame')"), L.eval("CreateFrame('Frame')")
    size = L.eval("{ w = 1000, h = 1000 }")
    ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 150, 70, False, 0, 1)
    searches = list(L.eval("MOCK.searches").values())
    assert searches.count("arrow") == 1          # the way from you: the arrow's own search, once, for both maps
    via = ns.ArrowTerrainVia(ns.GuideMapPoints(1441)[1].where)
    assert via is not None and via.kind == "terrain"                   # (and the arrow points along that same way)
    way = ns.GuideWay(1441)
    assert len(list(way[1].values())) == 4 and len(list(way.fromYou.values())) == 4   # (round the hill, as the arrow)
    legs = L.eval("MOCK.legs")
    for _ in range(5):                                                 # redrawn, you not having moved: nothing again
        ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
        ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 150, 70, False, 0, 1)
    assert L.eval("MOCK.legs") == legs and list(L.eval("MOCK.searches").values()) == searches
    # a camp well over you on a leg: the line goes round it, as the arrow does (Danger.lua's way round)
    ns.GuideWayReset()
    L.eval("""function(ns) ns.DangerVia = function(map, px, py, tx, ty)
        if px < 59 and math.abs(py - 45) < 1 then return { x = 50, y = 40, camp = {} } end end end""")(ns)
    way = ns.GuideWay(1441)
    assert [(round(p.x), round(p.y)) for p in way[1].values()] == [(40, 45), (50, 40), (60, 45)]


def test_the_minimap_button_opens_details_and_settings_and_can_be_hidden():
    # 2026-12-04, the owner: "Minimap icon?" (every other addon's in a button bag)
    L, ns = boot(log=False)
    L.execute("Minimap = Minimap or CreateFrame('Frame'); MOCK.fire('PLAYER_LOGIN')")   # (the test client has no minimap)
    assert L.eval("GoldfangMinimapButton ~= nil and GoldfangMinimapButton:IsShown()")
    L.execute("GoldfangMinimapButton:GetScript('OnClick')(GoldfangMinimapButton, 'LeftButton')")
    assert L.eval("GoldfangDetailsFrame:IsShown()") and L.eval("GoldfangDB.settings.details.section") == "today"
    L.execute("GoldfangMinimapButton:GetScript('OnClick')(GoldfangMinimapButton, 'RightButton')")
    assert L.eval("GoldfangDB.settings.details.section").startswith("settings_")
    L.execute("GoldfangMinimapButton:GetScript('OnClick')(GoldfangMinimapButton, 'LeftButton')")   # (open: closes)
    assert not L.eval("GoldfangDetailsFrame:IsShown()")
    ns.SetMinimapButton(False)                                               # Settings > Display > Minimap button
    assert not L.eval("GoldfangMinimapButton:IsShown()") and L.eval("GoldfangDB.settings.minimapButton.hide")
    ns.SetMinimapButton(True)
    assert L.eval("GoldfangMinimapButton:IsShown()")
