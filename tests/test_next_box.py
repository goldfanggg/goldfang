"""The guide box. 2026-11-23, the owner: "I dont like that this is like a block of text" (an icon per line, the step you're
on a lit card, the detail on hover). 2026-11-25, the trimmed default and a Skip button (the owner: "1/2/3/4/6 are good
to go"; work/night/guide_screen_proposal.html): four rows with the guide on, the step with where it is (place, yards,
coordinates), one row of context, "then X · then Y", a status line with Skip and Open; everything else on hover or in
Open. With the guide off the box stays the gold plan."""
import math
import re

from tests.test_guide import boot_with_steps

ROWS = """local t = {}
  for _, f in ipairs(MOCK.frames) do
    if f._parent == GoldfangTracker.body and f._shown and f.title then
      t[#t + 1] = { title = f.cardText or f.title:GetText() or '', body = (f.body._shown and f.body:GetText()) or '',
        dist = (f.dist and f.dist._shown and f.dist:GetText()) or '',
        icon = f.icon._shown == true, lit = f.hl._shown == true, tip = f.tip and TIPTEXT(f.tip) or '',
        click = f.onClick ~= nil or f.questID ~= nil, right = f.onRightClick ~= nil, frame = f, top = f.top }
    end
  end
  table.sort(t, function(a, b) return a.top < b.top end)
  return t"""

BUTTONS = """local t = {}
  for _, b in ipairs(GoldfangTracker._buttons or {}) do
    if b._shown then t[#t + 1] = { text = b.text, frame = b, tip = b.tip and TIPTEXT(b.tip) or '' } end
  end
  return t"""


def plain(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s or "")


def place(r):
    """the card's place line as one line: who, then the distance and time at its right (UI step 2: two font strings)"""
    left, right = plain(r.body), plain(r.dist)
    return left + (" · " + right if right and not right.startswith(" |T") else right)


STRIP = """local t = {}
  local s = GoldfangTracker.strip
  if not (s and s._shown) then return t end
  for _, c in ipairs(s.chips) do
    if c._shown then t[#t + 1] = { label = c.label:GetText(), now = c.line._shown == true, tip = TIPTEXT(c.tipFor(c)),
      frame = c, x = c.x, w = c.w } end
  end
  return t"""


def strip(L, ns):
    """the loop strip's parts on show, left to right: [{label, now, tip, frame, x, w}]"""
    ns.RefreshTracker()
    return [c for c in L.execute(STRIP).values()]


# the card's how-sure icon at the end of its place line (2026-12-07): the quest data's
MAP_ICON = " |TInterface\\Icons\\INV_Misc_Map_01:12:12:0:0:64:64:5:59:5:59|t"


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
    """Nothing for the context row: no step or objective right here, nothing to restock, no question, no bounty."""
    for f in ("GuideNearby", "GuideAsYouGo", "RestockLine", "PartyLines", "GuideUnneeded", "BountyRow"):
        setattr(ns, f, L.eval("function() return nil end"))


# ------------------------------------------------------------------------------------------------ the four rows

def test_the_guides_box_is_the_step_context_the_loop_strip_and_status():
    # (2026-12-07, UI step 2: the "then X · then Y" line became the loop strip, its parts on hover)
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30.2, sub = 'from Longhorn', st = { q = 101 } } end")
    L.execute("UnitXPMax = function() return 1000 end; MOCK.xp = 420")
    r = rows(L, ns)
    t = [plain(x.title) for x in r]
    assert len(r) == 3, t
    assert t[0] == "Accept Pacify the Centaur" and r[0].lit and r[0].icon
    assert t[1] == "Also here: Accept Grimtotem Spying · 30 yd" and r[1].icon
    assert t[2] == "L26 · 42% · 0/20"
    chips = strip(L, ns)
    assert [plain(c.label) for c in chips] == ["Accept 2"] and chips[0].now     # (the two accepts, the phase you're in)
    assert "Accept Pacify the Centaur" in chips[0].tip and "Accept Elsewhere" in chips[0].tip
    # no gold, pace, crowd, goal row or quest list on the box itself
    assert not any(x.startswith(("Gold:", "Quests  ", "[", "XP ", "Right now")) for x in t)
    assert not L.eval("GoldfangTracker.goalRow and GoldfangTracker.goalRow:IsShown()")
    assert set(buttons(L)) == {"Skip", "Gold", "Details"}
    assert not L.eval("GoldfangTracker.openTop:IsShown()")                          # (Details is on the status line)


def test_the_step_says_where_place_yards_and_coordinates_and_follows_you():
    L, ns = boot(log=False)
    quiet(L, ns)
    L.execute("MOCK.yd = 120")
    ns.ArrowBearing = L.eval("function() return MOCK.yd, 0 end")
    first = rows(L, ns)[0]
    # (2026-12-07: place · yards · time and the how-sure icon, nothing else; the coordinates on the hover. UI step 2:
    # who on the left, the yards and time on the right, where they're never cut off)
    assert place(first) == "Cliffwatcher Longhorn · 120 yd · ~15 s" + MAP_ICON
    assert plain(first.body) == "Cliffwatcher Longhorn" and plain(first.dist) == "120 yd · ~15 s" + MAP_ICON
    assert "Why: " in first.tip and "Click: the quest's details" in first.tip and "Right-click" in first.tip
    assert "Where it is: from the quest data." in first.tip
    L.execute("MOCK.yd = 35")
    upd = L.eval("GoldfangTracker").GetScript(L.eval("GoldfangTracker"), "OnUpdate")
    upd(None, 0.6)
    live = lambda: plain(first.frame.body.GetText(first.frame.body)) + " · " + plain(first.frame.dist.GetText(first.frame.dist))  # noqa: E731
    assert live() == "Cliffwatcher Longhorn · 35 yd · ~5 s" + MAP_ICON
    L.execute("MOCK.yd = 4")                                                       # there: "here", as the arrow's tick
    upd(None, 0.6)
    assert live() == "Cliffwatcher Longhorn · here" + MAP_ICON
    # the arrow going the way round: its walk, not the straight line, rounded as it rounds (2026-12-12 in game, the
    # owner at Shadowfang Keep: the box "728 yd · ~1 min 40 s" under the arrow's "1,000 yd · ~2 min 20 s the way
    # around": "Is this right?")
    L.execute("MOCK.yd = 728")
    ns.ArrowWalkYards = L.eval("function() return 1003 end")
    upd(None, 0.6)
    assert live() == "Cliffwatcher Longhorn · %s" % plain(ns.ArrowHowFar(1000)) + MAP_ICON
    assert plain(ns.ArrowHowFar(1000)).startswith("1,000 yd · ~")
    ns.ArrowWalkYards = None
    # no distance (another continent): the zone and its coordinates, one decimal as everywhere
    ns.ArrowBearing = L.eval("function() return nil end")
    assert place(rows(L, ns)[0]) == "Cliffwatcher Longhorn · Thousand Needles 45.7, 50.7" + MAP_ICON


def test_the_context_row_is_the_first_of_question_here_restock_and_the_rest_are_on_hover():
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30, st = { q = 101 } } end")
    ns.GuideAsYouGo = L.eval("function() return { { q = 1, text = 'Scorpid Worker slain: 0/10' } } end")
    ns.RestockLine = L.eval("function() return 'Food low (2) · Innkeeper, 40 yd' end")
    ns.GuideQuestion = L.eval("""function() return { title = 'Levelling or Completionist?', sub = 'Asked once, on your first login.',
      answers = { { text = 'Levelling', onClick = function() MOCK.answer = 'levelling' end },
                  { text = 'Completionist', onClick = function() MOCK.answer = 'all' end } } } end""")
    r = rows(L, ns)
    assert plain(r[1].title) == "Levelling or Completionist?" and "Asked once" in r[1].tip   # first, its detail on hover
    b = buttons(L)
    assert {"Levelling", "Completionist", "Skip", "Gold", "Details"} == set(b)
    click(L, b["Completionist"].frame)
    assert L.eval("MOCK.answer") == "all"
    status = r[-1]
    for x in ("Also here: Accept Grimtotem Spying", "As you go: Scorpid Worker slain: 0/10", "Food low (2)"):
        assert x in status.tip, x                                                 # not on the box: on the status hover
    # no question: the step right here; then the objectives as you go; then restocking. (UI step 2: a one-line step
    # leaves room for two of them; the rest still on the hover)
    ns.GuideQuestion = None
    ns.ArrowBearing = L.eval("function() return 30, 0 end")                     # (the place line one line: 30 yd off)
    t = titles(L, ns)
    assert t[1] == "Also here: Accept Grimtotem Spying · 30 yd"
    assert t[2] == "As you go: Scorpid Worker slain: 0/10"               # (stubbed: the words are GuideAsYouGo's)
    assert "Food low (2)" in rows(L, ns)[-1].tip and not any(x.startswith("Food low") for x in t)
    ns.GuideNearby = L.eval("function() return nil end")
    t = titles(L, ns)
    assert t[1] == "As you go: Scorpid Worker slain: 0/10" and t[2].startswith("Food low (2) · Innkeeper")
    ns.GuideAsYouGo = L.eval("function() return nil end")
    assert titles(L, ns)[1].startswith("Food low (2) · Innkeeper")
    ns.RestockLine = L.eval("function() return nil end")
    assert len(titles(L, ns)) == 2                                               # nothing: no row for it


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
    # (2026-12-15, the owner: "structure these tooltips better" and "tool tip right above shows a lot of the same text":
    # the goal and your pace are the bar's; here the gold steps by their titles, what's here, your quests)
    spine = L.execute("return TIPTEXT(GoldfangTracker.spine.tip)")
    assert "Mount at 40" in spine and "Mount at 40" not in tip
    assert tip.startswith("Level 26 · 0% · quests 1/20")
    assert "Gold steps  Details > Gold" in tip
    assert "1. Mail 2s 00c from Bank Ember (has 7g 65s 90c) to Tarn Ember" in tip and "Mailbox" not in tip
    assert "2. Then post" in tip and "Copper Ore" not in tip                  # (what's in a step: the Gold page)
    assert "Grinding Vile Familiar: 9c a kill" in tip and "(quiet)" not in tip
    assert "Your quests  1/20" in tip and "To hand in: " in tip and "Click: your quests" in tip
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
    # the blocks' RegisterForClicks and OnClick; and the Gold tab's items' (2026-12-26: right-click one to keep it)
    assert tracker.count('"RightButton"') == 2 and tracker.count('"RightButtonUp"') == 2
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
    assert "Drop Pacify the Centaur" in t and t[-1] == "L26 · 0% · 1/3"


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
    L.execute("C_Item.GetItemIconByID = function(id) return id == 6948 and 'hearthstone.blp' or nil end")
    assert icon("{ st = { k = 'hearth', q = 0 }, special = { item = 6948 } }") == "hearthstone.blp"
    assert icon("{ st = { k = 'zzz', q = 0 } }") == I.map


# ------------------------------------------------------------- 2026-11-23, the owner: "it still feels very flat"

LAYOUT = """local t = {}
  for _, f in ipairs(MOCK.frames) do
    if f._parent == GoldfangTracker.body and f._shown and f.top then
      t[#t + 1] = { top = f.top, h = f.h, card = f.hl and f.hl._shown == true or false, icon = f.iconSize or 0,
        pad = f.pad or 0, title = f.cardText or (f.title and f.title:GetText()) or 'goal row' }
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
    # (the title says which tab it is; open, the goal's on the status hover)
    assert plain(L.eval("GoldfangTracker.head:GetText()")) == "Leveling" and L.eval("GoldfangTracker.tabLevel:IsShown()")
    L.execute("GoldfangDB.settings.trackerCollapsed = true")
    ns.RefreshTracker()
    assert plain(L.eval("GoldfangTracker.head:GetText()")) == "Leveling  Mount at 40 · 12%"
    assert not L.eval("GoldfangTracker.rail:IsShown()")                          # (folded: the title bar alone)
    assert titles(L, ns) == [] and buttons(L) == {} and L.eval("GoldfangTracker.openTop:IsShown()")


def test_the_step_youre_on_is_a_card_and_the_rest_sit_tight_under_it():
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    quiet(L, ns)
    ns.RestockLine = L.eval("function() return 'Food low (2) · Innkeeper, 40 yd' end")
    rs = layout(L, ns)
    card, ctx, loop = rs[0], rs[1], rs[2]
    assert plain(card["title"]) == "Accept Pacify the Centaur" and loop["title"] == "goal row"   # (the strip: no title)
    assert card["card"] and card["icon"] == 18 and card["pad"] == 7
    assert not ctx["card"] and ctx["icon"] == 16 and ctx["h"] == 16              # one line, no line's gap under it
    assert ctx["top"] == card["top"] + card["h"] + 7                           # a little space under the card
    assert loop["top"] - (ctx["top"] + ctx["h"]) == 2                          # one section: tight under it
    edges = L.execute("local n = 0 for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f.hl and f.hl._shown "
                      "then for _, e in ipairs(f.edges) do if e._shown then n = n + 1 end end end end return n")
    assert edges == 4                                                          # its edge, all round


def test_the_status_line_has_the_spine_over_it_and_nothing_overlaps_at_any_size():
    # (UI step 2: the spine, this level's XP as a bar, is the line between the steps and the status line; it was a divider)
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
    assert divs == []
    spine = L.eval("GoldfangTracker.spine")
    status = next(r for r in base if plain(r["title"]).startswith("L26 · "))
    assert spine._shown and spine.top + spine.h <= status["top"]               # the spine just over the status line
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
    ns.qdb.classKey = None   # (every class quest a key one, as the data had it before 2026-12-16: ns.ClassKey)
    ns.SetClassFirst(False, True)   # (class quests first off: the route's own order. On by default since 2026-12-16)
    ns.GuideInvalidate()
    quiet(L, ns)
    assert not any("click to stop" in t for t in titles(L, ns))
    ns.ClassCommand("on")
    r = rows(L, ns)
    assert plain(r[1].title) == "Following: Class quests first · click to stop" and r[1].click and not r[1].right
    assert "/gf" not in r[0].tip                                                   # (the step's why: no command)
    click(L, r[1].frame)
    assert plain(rows(L, ns)[1].title) == "Click again to turn off class quests first" and ns.ClassFirst()
    click(L, rows(L, ns)[1].frame)
    assert not ns.ClassFirst() and not any("click to stop" in t for t in titles(L, ns))
    # a zone you kept the guide in: one click follows the route again
    ns.GuideFocus(400)
    row = next(x for x in rows(L, ns) if plain(x.title).startswith("Staying in"))
    assert plain(row.title) == "Staying in Thousand Needles · click to follow the route"
    # (while you've kept a zone yourself, no other is offered)
    L.eval("function(ns) ns.GuideLeaveOffer = function() return { area = 45, name = 'Arathi Highlands' } end end")(ns)
    assert not any("first" in plain(x.title) for x in rows(L, ns))
    ns.GuideFocus(None)
    row = next(x for x in rows(L, ns) if plain(x.title).startswith("Do Arathi"))
    assert plain(row.title) == "Do Arathi Highlands first · what's left here is above your level"
    click(L, row.frame)
    assert ns.GuidePinned() == 45   # (the guide goes there, and says so on the same row)
    click(L, next(x for x in rows(L, ns) if plain(x.title).startswith("Staying in ")).frame)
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


def test_the_minimap_draws_only_your_leg_and_a_dot_at_the_step_after():
    # 2026-12-06 in game, the owner: the later legs, cut at the minimap's edge, looked like stray lines ("do we need to
    # show them?"): the minimap draws the leg from you to the step and a dot at the next one; the world map keeps them all
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Just east', where = { area = 400, x = 50, y = 45 } },
        { title = 'Then south', where = { area = 400, x = 45, y = 52 } },
        { title = 'Then west', where = { area = 400, x = 40, y = 55 } } } end end""")(ns)
    L.execute("""C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end""")
    M = L.eval("CreateFrame('Frame')")
    size = L.eval("{ w = 1000, h = 1000 }")
    nl, nd = ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 150, 70, False, 0, 1)
    assert (nl, nd) == (1, 2)               # (your leg; the step's dot and the next step's, 86 yd off: no line to it)
    assert len(ns.GuideWay(1441)) == 3      # (the world map: all three legs)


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
    first, _, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    walked, _, _ = ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    # round the hill, as the arrow: drawn as soon as the walk's found (here at once: the test's search runs in one go;
    # 2026-12-16, the map draws the arrow's own way, Arrow.lua's ns.WayFromYou)
    assert first == 3 and walked == 3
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
      ns.WalkPath = function(c, an, aw, bn, bw) return { { an, aw }, { an - 150, aw }, { an - 150, bw }, { bn, bw } }, 500 end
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
    step = ns.GuideMapPoints(1441)[1].where
    ns.ArrowTarget(step, "Past the hill")
    # (its walk, for the guide box's place line: the search's length, then what's left of it as you walk along the way;
    # 2026-12-15, the distance shrinks as you walk)
    # (the line's own yards; the search's 500, more than a line's worth, count for the minutes only: 2026-12-24)
    yards, slow = ns.ArrowWalkYards(step)
    drawn = L.eval("""function(ns, w) local v = ns.ArrowTerrainVia(w); return v.total, v.slow end""")(ns, step)
    assert (yards, slow) == tuple(drawn) and slow >= yards
    assert ns.ArrowWalkYards(ns.GuideMapPoints(1441)[2].where) is None   # (not another step's)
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


MAP_LINES = """
UIParent.GetEffectiveScale = function() return 1 end
local canvas = CreateFrame('Frame'); canvas:SetSize(1000, 1000); canvas.GetEffectiveScale = function() return 1 end
MOCK.segs = {}
local function keepEnds(parent)   -- a line that keeps its ends (and its parent: what it's anchored to is checked)
  local ln = CreateFrame('Frame')
  ln._parent_host = parent
  ln.SetStartPoint = function(s, _, rel, x, y) s.sx, s.sy, s.srel = x, y, rel end
  ln.SetEndPoint = function(s, _, rel, x, y) s.ex, s.ey, s.erel = x, y, rel end
  MOCK.segs[#MOCK.segs + 1] = ln
  return ln
end
canvas.CreateLine = keepEnds
-- (the lines are drawn on Goldfang's own frame on the canvas, over the map's layers: its frames' lines kept too)
local make = CreateFrame
CreateFrame = function(kind, name, parent, ...)
  local f = make(kind, name, parent, ...)
  if parent == canvas then
    f.CreateLine = keepEnds
    f.SetFrameLevel = function(s, n) s._level = n end
    f.GetFrameLevel = function(s) return s._level end
  end
  return f
end
WorldMapFrame = CreateFrame('Frame'); WorldMapFrame.ScrollContainer = { Child = canvas }
WorldMapFrame.GetMapID = function() return 1441 end
"""


def _drawn(L):
    """the world map's line pieces on show: ((x, y), (x, y)) in map percent"""
    segs = L.execute("local t = {} for _, s in ipairs(MOCK.segs) do if s._shown and s.sx then "
                     "t[#t + 1] = { s.sx / 10, -s.sy / 10, s.ex / 10, -s.ey / 10 } end end return t").values()
    return {((round(s[1], 1), round(s[2], 1)), (round(s[3], 1), round(s[4], 1))) for s in segs}


def test_the_world_maps_first_leg_runs_from_you_to_the_step_you_are_on_when_the_steps_change():
    # 2026-12-06 in game, the owner at Camp Taurajo with the world map open beside the quest log: "theres no line on the
    # big map to my current mini map location but there's a later line". A quest event redrew the map at once, with the
    # steps on show; the guide's new steps came a moment later (its pass, a frame at a time) and the map wasn't drawn
    # again till you walked on, so it kept the old way while the minimap had the new one
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")              # (straight legs here)
    L.execute(MAP_LINES)
    L.execute("""C_Map.GetBestMapForUnit = function() return 1441 end
      C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end""")
    old = """function(ns) ns.GuideSteps = function() return {
        { title = 'Hand in here', where = { area = 400, x = 41, y = 45 } },
        { title = 'Far west', where = { area = 400, x = 10, y = 45 } } } end end"""
    new = """function(ns) ns.GuideSteps = function() return {
        { title = 'Then east', where = { area = 400, x = 60, y = 45 } },
        { title = 'Far west', where = { area = 400, x = 10, y = 45 } } } end end"""
    L.eval(old)(ns)
    tick = L.eval("function(ns, dt) MOCK.gametime = MOCK.gametime + dt; ns.PinsTicker:GetScript('OnUpdate')(ns.PinsTicker, dt) end")
    for _ in range(3):
        tick(ns, 1.0)                                                 # the map open: the way drawn
    you = (40.0, 45.0)
    assert (you, (41.0, 45.0)) in _drawn(L) and ((41.0, 45.0), (10.0, 45.0)) in _drawn(L)
    # the hand-in done: the guide's new steps (its pass ended: GuideChanged), you standing where you were
    L.eval(new)(ns)
    ns.GuideChanged()
    tick(ns, 0.3)
    drawn = _drawn(L)
    assert (you, (60.0, 45.0)) in drawn                                # from you to the step you're on now
    assert ((60.0, 45.0), (10.0, 45.0)) in drawn and not any(b == (41.0, 45.0) for _, b in drawn)
    # and it's the minimap's leg too
    M, size = L.eval("CreateFrame('Frame')"), L.eval("{ w = 1000, h = 1000 }")
    ns.DrawMiniRoute(M, 1441, 0.40, 0.45, size, 300, 70, False, 0, 1)
    way = ns.GuideWay(1441)
    assert [(round(p.x), round(p.y)) for p in way.fromYou.values()] == [(40, 45), (60, 45)]


def test_the_line_from_you_heads_for_the_step_you_are_on_even_off_this_map_never_a_later_one_on_it():
    # 2026-12-12 in game, the owner in north Silverpine, the step Krusk at Tarren Mill in Hillsbrad (off the Silverpine
    # map), a later step at the Sepulcher: the map's line from you ran to the Sepulcher while the guide and the arrow
    # walked you to Krusk, "the map doesn't align with what the guide is telling me"
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")              # (straight legs here)
    L.execute(MAP_LINES)
    # (1441 world 0-1000 yards; 1442 the zone to its east, the next 1000 yards; 1500 one far off on the same continent)
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v)
        local east = map == 1442 and 1000 or map == 1500 and 5000 or 0
        return 1, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 - east } end
      C_Map.GetBestMapForUnit = function() return 1441 end
      C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end""")
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Accept from Krusk', where = { map = 1442, x = 30, y = 45 } },
        { title = 'Hand in at the Sepulcher', where = { area = 400, x = 20, y = 60 } } } end end""")(ns)
    pts = list(ns.GuideMapPoints(1441).values())
    # (and nothing after it: the Sepulcher comes after Krusk, off this map. 2026-12-15, the owner: "Create the route,
    # all guides and maps follow that guide")
    assert [(p.n, round(p.x), round(p.y), bool(p.off)) for p in pts] == [(1, 130, 45, True)]
    way = ns.GuideWay(1441)
    assert [(round(p.x), round(p.y)) for p in way.fromYou.values()] == [(40, 45), (130, 45)]   # (toward Krusk)
    _, marks, _ = ns.DrawGuideMap(L.eval("CreateFrame('Frame')"), 1441, 1000, 1000, 1)
    assert marks == 0                                                 # (no mark out past the map's edge, nor after it)
    # the step you're on far off this map (not even near it): no line from you, and none for the steps after it
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Far east', where = { map = 1500, x = 30, y = 45 } },
        { title = 'Hand in at the Sepulcher', where = { area = 400, x = 20, y = 60 } },
        { title = 'Then north', where = { area = 400, x = 20, y = 30 } } } end end""")(ns)
    ns.GuideWayReset()
    way = ns.GuideWay(1441)
    assert way.fromYou is None and way[1] is None and len(list(way.pts.values())) == 0


def test_the_maps_way_stops_where_you_leave_it_for_a_flight_or_another_continent():
    # 2026-12-15 in game, the owner with class quests first: Fly to Orgrimmar for The Windwatcher in Alterac, and the map's
    # line ran from the flight master to the route's Thousand Needles stop, after the Eastern Kingdoms steps between
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")
    L.execute(MAP_LINES)
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v)
        if map == 1416 then return 0, { x = v.x * 1000, y = v.y * 1000 } end   -- (another continent)
        return 1, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end
      C_Map.GetBestMapForUnit = function() return 1441 end
      C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end""")
    # (2026-12-16, the guide review's stage 5, flights on the map: a flight now goes on, dashed, to where it lands, and
    # the steps after are drawn from there while it lands on this map: tests/test_map_travel_lines.py. Where it lands is
    # given here, on the other continent, so the way still stops at the flight master)
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Fly to Orgrimmar', st = { k = 'fly', q = 0 }, where = { map = 1441, x = 52, y = 30 },
          special = { to = { map = 1416, x = 80, y = 60 } } },
        { title = 'Speak with Bathrah', st = { k = 'c', q = 1791 }, where = { map = 1416, x = 80, y = 67 } },
        { title = 'Thousand Needles', st = { k = 'a', q = 5 }, where = { map = 1441, x = 45, y = 90 } } } end end""")(ns)
    assert [(p.n, round(p.x)) for p in ns.GuideMapPoints(1441).values()] == [(1, 52)]   # (the flight master, then gone)
    # a step on another continent first: the line stops before it
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Hand in here', st = { k = 't', q = 4 }, where = { map = 1441, x = 50, y = 40 } },
        { title = 'Speak with Bathrah', st = { k = 'c', q = 1791 }, where = { map = 1416, x = 80, y = 67 } },
        { title = 'Thousand Needles', st = { k = 'a', q = 5 }, where = { map = 1441, x = 45, y = 90 } } } end end""")(ns)
    assert [p.n for p in ns.GuideMapPoints(1441).values()] == [1]
    # the hearth (no place of its own): the line ends before it (with no inn known; with one on this map, the line goes
    # on from the inn: 2026-12-16, tests/test_map_travel_lines.py)
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Hand in here', st = { k = 't', q = 4 }, where = { map = 1441, x = 50, y = 40 } },
        { title = 'Hearth to the Crossroads', st = { k = 'hearth', q = 0 } },
        { title = 'Thousand Needles', st = { k = 'a', q = 5 }, where = { map = 1441, x = 45, y = 90 } } } end end""")(ns)
    assert [p.n for p in ns.GuideMapPoints(1441).values()] == [1]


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



def test_the_world_maps_lines_are_on_a_frame_of_their_own_over_the_maps_layers():
    # 2026-12-07 in game, the owner: "big map still not working": the step marks on the Barrens map and no line. The
    # lines were the canvas's own textures, under the map's tiles and layers (frames on that canvas); now a frame of
    # Goldfang's on the canvas holds them, over the map's layers and under its marks and pins, and the game's canvas
    # table isn't written to
    L, ns = boot(log=False)
    L.execute("GoldfangDB.settings.learn = false")
    ns.WalkLater = L.eval("function() return false end")
    L.execute(MAP_LINES)
    L.execute("""C_Map.GetBestMapForUnit = function() return 1441 end
      C_Map.GetPlayerMapPosition = function(map) return { GetXY = function() return 0.40, 0.45 end } end""")
    L.eval("""function(ns) ns.GuideSteps = function() return {
        { title = 'Here', where = { area = 400, x = 60, y = 45 } } } end end""")(ns)
    canvas = L.eval("WorldMapFrame.ScrollContainer.Child")
    keys = set(L.eval("function(t) local k = {} for key in pairs(t) do k[#k + 1] = tostring(key) end return k end")(canvas).values())
    ns.DrawGuideMap(canvas, 1441, 1000, 1000, 1)
    host = ns.GuideLineHost(canvas)
    assert L.eval("function(h, c) return h:GetParent() == c end")(host, canvas)
    assert L.eval("function(h) return h:GetFrameLevel() end")(host) == 2019    # (just under the marks, 2020: 2026-12-08)
    assert ((40.0, 45.0), (60.0, 45.0)) in _drawn(L)
    # (each line anchored to its own parent, the lines' frame: anchored to the canvas, the game drew none on the big
    # map; 2026-12-07 in game, 0.29.44: "lines dont show on big map")
    assert L.execute("for _, s in ipairs(MOCK.segs) do if s._shown and s.sx and (s.srel ~= s._parent_host or s.erel ~= s._parent_host) "
                     "then return false end end return true") is True
    after = set(L.eval("function(t) local k = {} for key in pairs(t) do k[#k + 1] = tostring(key) end return k end")(canvas).values())
    assert after == keys                                                  # (nothing of ours written into the canvas)


# ------------------------------------------------------------------------------------------------ ways in to Details
# (2026-12-10, the owner: a new player "didn't seem to realize how much extra there was outside of the guide panel")

def test_a_tip_points_at_a_page_you_havent_opened_once_a_session():
    L, ns = boot(log=False)
    quiet(L, ns)
    L.execute("MOCK.gt = 1000; GetTime = function() return MOCK.gt end")
    ns.TipsReset()
    assert not any(t.startswith("Tip:") for t in titles(L, ns))                 # (not in the first minute)
    L.execute("MOCK.gt = 1061")
    r = [x for x in rows(L, ns) if plain(x.title).startswith("Tip:")]
    assert [plain(x.title) for x in r] == ["Tip: Got an hour? The Gold page plans the best way to spend it."]
    click(L, r[0].frame)                                                        # (click: the page, and that tip's done)
    assert L.execute("return GoldfangDB.settings.details.section") == "gold"
    assert L.eval("GoldfangDB.tips.seen.gold") is True
    assert not any(t.startswith("Tip:") for t in titles(L, ns))                 # (one a session)
    ns.TipsReset()                                                              # (the next session: the next page)
    L.execute("MOCK.gt = 2000"); titles(L, ns); L.execute("MOCK.gt = 2061")
    r = [x for x in rows(L, ns) if plain(x.title).startswith("Tip:")]
    assert "Guide page" in plain(r[0].title)
    click(L, r[0].frame, "RightButton")                                         # (right-click: hidden for good)
    assert L.eval("GoldfangDB.tips.seen.guide") is True
    assert not any(t.startswith("Tip:") for t in titles(L, ns))
    # Settings > Help > Tips turns them off
    ns.TipsReset(); ns.SetTips(False)
    L.execute("MOCK.gt = 3000"); titles(L, ns); L.execute("MOCK.gt = 3061")
    assert not any(t.startswith("Tip:") for t in titles(L, ns))
    assert "Tips" in [d.title for d in ns.SettingsItems("help").values() if d.title]


def test_the_gold_button_and_the_mount_money_bar_open_the_gold_page():
    L, ns = boot(log=False)
    quiet(L, ns)
    b = buttons(L)
    click(L, b["Gold"].frame)
    assert L.execute("return GoldfangDB.settings.details.section") == "gold"
    click(L, b["Details"].frame)
    assert L.execute("return GoldfangDB.settings.details.section") == "today"
    L.eval("function(f) f._scripts.OnMouseUp(f, 'LeftButton') end")(L.eval("GoldfangTracker.spine"))
    assert L.execute("return GoldfangDB.settings.details.section") in ("gold", "guide")
    assert L.execute("return TIPTEXT(GoldfangTracker.spine.tip)").split("\n")[-1].startswith("Click:")


def test_after_a_login_the_route_is_worked_out_a_frame_at_a_time_the_box_saying_so():
    # 2026-12-12, the owner's Goldfang Perf and Details > Speed: PLAYER_LOGIN up to 207 ms, the box's first draw 230: the
    # whole route worked out in the login's frame. Now its first pass runs a frame at a time (GuideWarm), the box saying
    # so meanwhile, and anything asking for the steps outright gets them at once, as before
    L, ns = boot(log=False)
    quiet(L, ns)
    ns.GuideInvalidate()
    assert ns.GuideWarm() and ns.GuideWarming()
    assert titles(L, ns)[0] == "Working out your route..."
    assert ns.GuideTodo() is None                                       # (nothing's dropped by an empty list meanwhile)
    while ns.GuideWarming():
        ns.GuidePassStep(math.inf)
    assert titles(L, ns)[0] == "Accept Pacify the Centaur"
    # asked for outright while it's on its way: at once
    ns.GuideInvalidate()
    ns.GuideWarm()
    assert ns.GuideSteps(1)[1].title == "Accept Pacify the Centaur" and not ns.GuideWarming()


def test_camp_holds_are_kept_from_one_session_to_the_next_for_the_same_data():
    # (~40% of the first pass after a login was working every quest's camp hold out again: GoldfangDB.holdKept)
    L, ns = boot(log=False)
    ns.GuideSteps(8)
    kept = L.eval("GoldfangDB.holdKept")
    assert kept is not None and kept.stamp and len(list(kept.h.keys())) > 0
    q = next(iter(kept.h.keys()))
    assert L.eval("function(ns, q) return GoldfangDB.holdKept.h[q] == ns.GuideCampOf(q) end")(ns, q)   # (read back)


def test_the_gold_tab_shows_the_gold_box_and_a_fight_brings_back_leveling():
    """2026-12-14, the owner: "Maybe the tab should be gold focused? the gold guide, and the leveling guide?"; "yes build
    the tabs\""""
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    quiet(L, ns)
    ns.RefreshTracker()
    assert L.eval("GoldfangTracker.tabLevel.line:IsShown()") and not L.eval("GoldfangTracker.tabGold.line:IsShown()")
    lvl = titles(L, ns)
    L.execute("GoldfangTracker.tabGold._scripts.OnClick(GoldfangTracker.tabGold)")
    assert L.eval("GoldfangDB.settings.boxTab") == "gold" and L.eval("GoldfangTracker.tabGold.line:IsShown()")
    gold = titles(L, ns)
    assert gold != lvl                                                            # the gold box
    # (gold only: no quests, no drops, no questions. 2026-12-14, the owner: "quests shouldn't even show?")
    assert not any(t.startswith(("Quests", "Drop", "[")) for t in gold), gold
    # (the goal at the top with its bar, not in the title: 2026-12-14, under the gear)
    assert plain(L.eval("GoldfangTracker.head:GetText()")) == "Gold" and L.eval("GoldfangTracker.goalRow:IsShown()")
    L.execute("local ns = ...; ns.InCombat = function() return true end", ns)
    ns.RefreshTracker()
    assert not L.eval("GoldfangTracker.tabGold.line:IsShown()")                  # (in a fight: Leveling)
    L.execute("local ns = ...; ns.InCombat = function() return false end", ns)
    L.execute("GoldfangTracker.tabLevel._scripts.OnClick(GoldfangTracker.tabLevel)")
    assert L.eval("GoldfangDB.settings.boxTab") == "level"


def test_shopping_on_the_gold_tab_the_plan_catches_up_in_two_seconds():
    """2026-12-14, the owner, Simple Wood bought at a vendor with the Gold tab open: "it updated but it was slow" (with
    the guide on, the plan waited for the guide's next redraw, 10 s at the least)"""
    L, ns = boot_with_steps("z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103")
    quiet(L, ns)
    L.execute("""local ns = ...; ns.data.plan = ns.data.plan or {}
      ns.SummaryText = function() ns.summaryModel = { steps = {} } end
      GoldfangDB.settings.boxTab = 'gold'; IsResting = function() return true end
      MOCK.after = {}; C_Timer.After = function(d, fn) table.insert(MOCK.after, d) end""", ns)
    ns.RefreshTracker()
    L.execute("MOCK.money = (MOCK.money or 0) + 1234")
    ns.RefreshTracker()
    waits = list(L.eval("MOCK.after").values())
    assert waits and max(waits) <= 2                                             # (not PLAN_SOON's 10)
    L.execute("IsResting = function() return false end; MOCK.after = {}; MOCK.money = MOCK.money + 1")
    ns.RefreshTracker()


def test_the_arrow_keeps_a_way_only_while_you_follow_it():
    # 2026-12-16 in game, the owner in Thousand Needles: the arrow "pointing backwards" at 2,030 yards the way around while
    # the walk from there was 791: a way searched from elsewhere passed by him heading round a mesa, and was kept for
    # being within 25 yards of it
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA, SETUP as OPP_SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP)
    L.execute("MOCK.t = 100; GetTime = function() return MOCK.t end; MOCK.me = { 0, 1000 }; MOCK.searches = 0")
    L.eval("""function(ns)
      ns.PlayerWorld = function() return 1, MOCK.me[1], MOCK.me[2] end
      ns.WorldPos = function(t) return 1, 0, 0 end
      ns.WalkLineOpen = function() return false end
      ns.WalkBusy = function() return false end
      ns.WalkLater = function(key, run, done) MOCK.searches = MOCK.searches + 1; done(run()); return true end
      -- (round the far side: east first, then back west to the step at 0, 0)
      ns.WalkPath = function(c, an, aw) return { { an, aw }, { an, aw + 500 }, { an + 500, aw + 500 }, { an + 500, 0 }, { 0, 0 } }, 3000 end
    end""")(ns)
    t = L.eval("{ n = 0 }")
    ns.WayTerrain(t)
    assert L.eval("MOCK.searches") == 1
    # following it, a few seconds on and a little way along it: kept, no search
    L.execute("MOCK.t = 104; MOCK.me = { 0, 1080 }")
    assert ns.WayTerrain(t) is not None and L.eval("MOCK.searches") == 1
    # 200 yards on from where it was searched: searched again from here
    L.execute("MOCK.t = 108; MOCK.me = { 0, 1200 }")
    ns.WayTerrain(t)
    assert L.eval("MOCK.searches") == 2
    # a way not followed for a while, you near it again: searched afresh, not taken up where you stand
    L.execute("MOCK.t = 200; MOCK.me = { 0, 1300 }")              # (on it, 100 yards from its start, another square)
    ns.WayTerrain(t)
    assert L.eval("MOCK.searches") == 3


def test_a_named_mob_at_one_of_a_few_places_says_how_many_and_what_the_guide_does():
    # 2026-12-18 in game, the owner at one of Rok'Alim the Pounder's spots: "been waiting for a long time for this respawn,
    # didn't realize there's more than one spawn location ... there's nothing to suggest it"
    from tests.test_guide import DB, _q
    quests = {**DB["quests"], 600: _q("The Pounder", 26, 10, obj={"n": [21]}, counts={21: 1})}
    npcs = {**DB["npcs"], 21: dict(DB["npcs"][21], spawns={400: [(52.0, 40.0), (60.0, 30.0), (20.0, 70.0)]})}
    L, ns = boot_with_steps("z400 a600 c600 t600", quests=quests, npcs=npcs)
    L.execute("MOCK.log = { { id = 600, title = 'The Pounder', complete = false, objs = { "
              "{ text = 'Grimtotem Spy slain: 0/1', finished = false } } } }")
    ns.GuideInvalidate()
    w = ns.GuideSteps(1)[1].where
    assert w.spot and w.spots == 3
    ns.RefreshTracker()
    rows = " ".join(plain(r.title) + " " + plain(r.tip) for r in L.execute(ROWS).values())
    assert "spawns at 3 places" in rows


def test_the_arrow_says_a_cliff_is_in_the_way_when_the_way_round_is_much_longer():
    # 2026-12-18 in game, the owner 122 yards under Lakota Windsong's cliff, the arrow behind him "870 yd · the way
    # around": "another bad path". It was the way up, by a bridge from the north; the arrow now says why it goes back
    L, ns = boot_with_steps("z400 a100 c100 t100")
    L.execute("MOCK.t = 100; GetTime = function() return MOCK.t end")
    L.eval("""function(ns)
      ns.MapYards = function() return { w = 4900, h = 3270 } end             -- (a real zone's size, not a city's)
      ns.PlayerWorld = function() return 1, 0, 1000 end
      ns.WorldPos = function(t) return 1, 0, 1122 end                        -- (122 yards off in a line)
      ns.WalkLineOpen = function() return false end
      ns.WalkLater = function(key, run, done) done(run()); return true end
      ns.WalkPath = function(c, an, aw, bn, bw) return { { an, aw }, { an + 400, aw }, { bn + 400, bw }, { bn, bw } }, 891 end
    end""")(ns)
    ns.GuideInvalidate()
    step = ns.GuideSteps(1)[1]
    ns.ArrowTarget(step.where, step.title, "here")
    ns.ArrowUpdate()
    words = plain(L.eval("GoldfangArrow.text:GetText()"))
    assert "a cliff is in the way" in words and "120 yd in a line" in words   # (rounded, as the arrow rounds)


def test_the_maps_lines_redrawn_are_the_ones_a_first_draw_gives():
    # 2026-12-23, the speed check: legs that are the same as last time are left as they are; steps come, go and change
    # order, and you walk on: what shows is what a map drawn for the first time shows
    routes = [[(50, 45), (60, 45), (60, 60)], [(50, 45), (60, 60)], [(50, 45), (60, 45), (60, 60), (30, 30)], [(60, 45), (60, 60), (30, 30)],
              [(50, 45)], [(50, 45), (60, 45), (60, 60)]]

    def draw(L, ns, canvas, route, scale):
        steps = ", ".join(f"{{ title = 'S{i}', where = {{ area = 400, x = {x}, y = {y} }} }}" for i, (x, y) in enumerate(route))
        L.eval(f"function(ns) ns.GuideSteps = function() return {{ {steps} }} end end")(ns)
        ns.DrawGuideMap(canvas, 1441, 1000, 1000, scale)
        got = L.eval("""function() local out = {} for _, l in ipairs(MOCK.segs) do
            if l.shown then out[#out + 1] = string.format('%.1f %.1f %.1f %.1f %.2f', l.a, l.b, l.c, l.d, l.t) end end table.sort(out)
            return table.concat(out, '\\n') end""")()
        return got

    def start():
        L, ns = boot(log=False)
        L.execute("GoldfangDB.settings.learn = false; MOCK.segs = {}")
        canvas = L.eval("CreateFrame('Frame')")
        L.eval("""function(ns, canvas) ns.GuideLineHost(canvas).CreateLine = function()
          local l = { SetColorTexture = function() end }
          MOCK.segs[#MOCK.segs + 1] = l
          function l:SetThickness(t) l.t = t end
          function l:SetStartPoint(_, _, x, y) l.a, l.b = x, y end
          function l:SetEndPoint(_, _, x, y) l.c, l.d = x, y end
          function l:Show() l.shown = true end
          function l:Hide() l.shown = false end
          return l end end""")(ns, canvas)
        return L, ns, canvas

    L, ns, canvas = start()
    for route, scale in [(r, s) for s in (1, 1, 2) for r in routes]:
        kept = draw(L, ns, canvas, route, scale)
        assert kept == draw(*start(), route, scale) and len(kept.split("\n")) == 2 * len(route), route
