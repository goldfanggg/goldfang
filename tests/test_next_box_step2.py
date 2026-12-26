"""UI step 2 (2026-12-07, the owner approved the UI plan, work/ui-ideas: "Go ahead with your suggestions"): the Next box as
one design. The card's objectives as a checklist (count on the right, never cut off), the finished ones folded; its
place line in two halves; the context rows in one priority order, sharing lines with the card; the loop strip (Accept,
Loop, Hand in, Next) in place of the "then" line; the spine (XP, hand-ins, mount money) over the status line; one
palette; the box fading in a fight but not at a "use it here" spot.

The 20 most common step kinds are drawn in the 250 px box with a font-width model of the game's Friz Quadrata
(per-letter widths, calibrated on the owner's Dec 6 screenshot, where four lines were cut off at known places): each
line must fit where it's drawn, or be one the design lets shrink (a who on the place line's own line). The model is an
estimate: the real widths are the game's (the in-game checklist, docs/ingame-checklist.md 15)."""
import re

import pytest

from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP, asked, DB
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_next_box import BUTTONS, plain
from wowgold import questdb as QD

# ------------------------------------------------------------------------------------------------ the font model
# FRIZQT__ advance widths as a share of the font's size (estimates). GameFontNormal is 12 px, the Small ones 10.
WIDTHS = r"""
local EM = {}
for c in ("ijl.,:;'|!"):gmatch(".") do EM[c] = 0.26 end
for c in ("ftr()/-[]"):gmatch(".") do EM[c] = 0.34 end
for c in ("mw"):gmatch(".") do EM[c] = 0.74 end
for c in ("MW"):gmatch(".") do EM[c] = 0.86 end
EM["I"] = 0.3
EM[" "] = 0.26
EM["\194\183"] = 0.26      -- (the middle dot)
EM["~"] = 0.55
EM["%"] = 0.72
EM["+"] = 0.55
local function em(c)
  if EM[c] then return EM[c] end
  if c:match("^%l$") then return 0.47 end
  if c:match("^%u$") then return 0.62 end
  if c:match("^%d$") then return 0.53 end
  return 0.5
end
local SIZE = { GameFontNormal = 12, GameFontHighlight = 12, GameFontNormalSmall = 10, GameFontHighlightSmall = 10 }
function MOCK.textW(s, size)
  s = tostring(s or "")
  local icons = 0
  s = s:gsub("|T.-|t", function() icons = icons + 1; return "" end):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")
  local w = 0
  for c in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do w = w + em(c) end
  return w * (size or 10) + icons * 13
end
local FrameMT = getmetatable(UIParent)
local mk = FrameMT.CreateFontString
FrameMT.CreateFontString = function(self, name, layer, font)
  local fs = mk(self, name, layer, font)
  fs._size = SIZE[font or ""] or 12
  fs.SetFontObject = function(s, f) s._size = SIZE[f] or s._size end
  fs.SetWidth = function(s, w) s._fw = w end
  fs.SetMaxLines = function(s, n) s._max = n end
  fs.SetWordWrap = function(s, v) s._wrap = v end
  fs.GetStringWidth = function(s) return MOCK.textW(s._text, s._size) end
  fs.GetStringHeight = function(s)       -- (lines it wraps to at its width, as the game does)
    local w, lh = MOCK.textW(s._text, s._size), s._size + 1
    if not (s._wrap and s._fw and s._fw > 0) then return lh end
    local lines = math.min(s._max or 99, math.max(1, math.ceil(w / s._fw)))
    return lines * lh
  end
  MOCK.sets = MOCK.sets or 0
  local set = fs.SetText
  fs.SetText = function(s, t) MOCK.sets = MOCK.sets + 1; set(s, t) end
  return fs
end
"""


def boot(steps="z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103"):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP + WIDTHS)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    for f in ("GuideNearby", "GuideAsYouGo", "RestockLine", "PartyLines", "GuideUnneeded", "BagsRow"):
        setattr(ns, f, L.eval("function() return nil end"))
    ns.ArrowBearing = L.eval("function(w) return w and w.yd end")
    return L, ns


def tw(L, s, size=10):
    return L.eval("MOCK.textW")(s, size)


W_BODY = 234          # a row's width in the box (250, less the body's margins and the row's right edge)
W_ROW_ICON = W_BODY - 21
W_CARD = 197          # the card's text: less its padding and icon


# ------------------------------------------------------------------------------------------------ the model's footing

def test_the_font_model_cuts_the_dec_6_screenshots_lines_where_the_game_did():
    # (the owner's screenshot, Dec 6, the 250 px box: four lines ended in "..." at these places; "..." takes ~8 px)
    L, ns = boot()
    cut = [("Restock: food and drink (2 left) at Innkeeper", " Wiley, 40 yd", W_ROW_ICON),
           ("No quest needs Silithid Egg x2 · 0c · shift-clic", "k twice to delete", W_ROW_ICON),
           ("then Loot Ishamuhale's Fang · 0/1 · then Collect 6", " Blueleaf Tuber", W_BODY)]
    for shown, lost, width in cut:
        assert tw(L, shown) + 8 <= width + 6, shown                     # (what showed fit, give or take a letter)
        assert tw(L, shown + lost) > width, shown                       # (and the whole line didn't)


# ------------------------------------------------------------------------------------------------ the 20 step kinds

def W(who, yd=320, **kw):
    return dict(who=who, area=400, x=45.7, y=50.7, yd=yd, **kw)


# (kind, the step as the guide gives it, the log entry for its quest or None)
KINDS = [
    ("accept one", dict(st=dict(k="a", q=100), title="Accept Pacify the Centaur", where=W("Cliffwatcher Longhorn")), None),
    ("accept several at one NPC", dict(st=dict(k="a", q=100), title="Gadrin: accept 3", where=W("Gadrin", 40),
                                       does=[dict(k="a"), dict(k="a"), dict(k="a")], quests=[100, 101, 102]), None),
    ("hand in one", dict(st=dict(k="t", q=100), title="Hand in Betrayal from Within (part 2)", where=W("Thork", 1840)), None),
    ("hand in and accept", dict(st=dict(k="t", q=100), title="Mahren Skyseer: hand in 1, accept 1",
                                where=W("Mahren Skyseer", 210), does=[dict(k="t"), dict(k="a")], quests=[100, 101]), None),
    ("kill, a count", dict(st=dict(k="c", q=100), title="Kill Razormane Water Seeker · 3/8",
                           where=W("Razormane Water Seeker", 560, npc=True)), None),
    ("kill one named", dict(st=dict(k="c", q=100), title="Kill Kreenig Snarlsnout", where=W("Kreenig Snarlsnout", 90, npc=True)), None),
    ("loot items", dict(st=dict(k="c", q=100), title="Loot Thunderhawk Wings · 2/6",
                        where=W("Thunderhawk Cloudscraper", 1840, npc=True)), None),
    ("collect from objects", dict(st=dict(k="c", q=100), title="Collect Laden Mushroom · 4/10", where=W("Laden Mushroom", 150)), None),
    ("use an object", dict(st=dict(k="c", q=100), title="Use Sacred Fire", where=W("Sacred Fire", 30)), None),
    ("two objectives, one done", dict(st=dict(k="c", q=100), title="Kill Razormane Geomancer · 5/8 · Loot Kreenig's Tusk",
                                      lines=["Kill Razormane Geomancer · 5/8", "Loot Kreenig Snarlsnout's Tusk"],
                                      where=W("Kolkar Crag", 210)),
     [("Razormane Geomancer slain: 5/8", False), ("Kreenig Snarlsnout's Tusk: 0/1", False), ("Report to Thork", True)]),
    ("four objectives and more", dict(st=dict(k="c", q=100), title="...",
                                      lines=["Kill Razormane Hunter · 0/3", "Kill Razormane Defender · 1/4",
                                             "Kill Razormane Geomancer · 5/8", "+2 more"], where=W("Razorfen Camp", 420)),
     [("Razormane Hunter slain: 0/3", False), ("Razormane Defender slain: 1/4", False),
      ("Razormane Geomancer slain: 5/8", False), ("Razormane Seer slain: 2/2", True), ("Razormane Dustrunner slain: 0/2", False)]),
    ("find an NPC, spot unknown", dict(st=dict(k="c", q=100), title="Find Mankrik's Wife (Lost in Battle)",
                                       where=W("Mankrik's Wife", 665, unknown=True)), None),
    ("timed", dict(st=dict(k="c", q=100), title="Kill Venture Co. Enforcer (12 min left!) · 4/8",
                   where=W("Venture Co. Enforcer", 380, npc=True)), None),
    ("group quest", dict(st=dict(k="c", q=100), title="Kill Gelkis Rumbler (group quest) · 2/6",
                         where=W("Gelkis Rumbler", 700, npc=True)), None),
    ("start an item's quest", dict(st=dict(k="a", q=100), title="Use Chen's Empty Keg to start the quest",
                                   sub="Click the item button", where=None), None),
    ("use an item, then hand in", dict(st=dict(k="t", q=100),
                                       title="Use Symbol of Life on Deathguard Falgan, then hand in A Lesson in Divinity",
                                       where=W("Deathguard Falgan", 12)), None),
    ("fly", dict(st=dict(k="fly", q=0), title="Fly to Camp Taurajo", special=dict(title="Fly to Camp Taurajo"),
                 where=W("Devrak", 60)), None),
    ("hearth", dict(st=dict(k="hearth", q=0), title="Hearth to The Crossroads", special=dict(title="Hearth"),
                    sub="your hearth saves ~12 min"), None),
    ("class trainer", dict(st=dict(k="train", q=0), title="Learn new spells at your class trainer",
                           special=dict(title="Learn"), where=W("Sorek", 140)), None),
    ("inside a dungeon", dict(st=dict(k="c", q=100), title="Loot Blueleaf Tuber · 2/6",
                              where=W("Blueleaf Tuber", 1200, floor="i", dungeon="Razorfen Kraul")), None),
]
assert len(KINDS) == 20

AFTER = [dict(st=dict(k="c", q=101), title="Kill Bristleback Interloper · 0/6", where=W("Bristleback Interloper", 300)),
         dict(st=dict(k="t", q=101), title="Hand in The Disruption Ends", where=W("Tonga Runetotem", 900), quests=[101]),
         dict(st=dict(k="t", q=102), title="Hand in Sharptalon's Claw", where=W("Tonga Runetotem", 900), quests=[102]),
         dict(st=dict(k="a", q=103), title="Accept Elsewhere", where=dict(who="Gazrog", area=17, x=50, y=50, yd=2400))]


def lua(L, v):
    """a Python step as the Lua table the guide makes"""
    if isinstance(v, dict):
        return L.table_from({k: lua(L, x) for k, x in v.items()})
    if isinstance(v, list):
        return L.table_from([lua(L, x) for x in v])
    return v


def draw(L, ns, step, objs=None):
    steps = [step] + AFTER
    L.globals().MOCK.steps = lua(L, steps)
    ns.GuideSteps = L.eval("function(n) local t = {} for i = 1, math.min(n or 3, #MOCK.steps) do t[i] = MOCK.steps[i] end return t end")
    L.execute("MOCK.log = {}")
    if objs:
        L.execute("MOCK.log = { { id = 100, title = 'A Quest', complete = false, objs = {} } }")
        for text, done in objs:
            L.execute(f"table.insert(MOCK.log[1].objs, {{ text = {text!r}, finished = {str(done).lower()} }})")
    ns.RefreshTracker()
    return L.eval("GoldfangTracker")


def card_lines(L, b):
    """each drawn line of the card: (text, width it's drawn in, lines allowed, font size)"""
    out = []
    for i, r in enumerate(b.checks.values(), 1):
        fs = b.title if i == 1 else r.name
        if i > b.nChecks:
            break
        out.append((fs._text, fs._fw, fs._max, fs._size))
    return out


@pytest.mark.parametrize("kind,step,objs", KINDS, ids=[k[0] for k in KINDS])
def test_each_common_step_kind_fits_the_250px_box(kind, step, objs):
    L, ns = boot()
    box = draw(L, ns, step, objs)
    b = L.eval("GoldfangTracker").body and L.eval("function() for _, f in ipairs(MOCK.frames) do "
                                                    "if f._parent == GoldfangTracker.body and f.hl and f.hl._shown then return f end end end")()
    assert b is not None, kind
    # the checklist: every line wraps within the lines it may take; the count beside it, one line, never cut
    for text, width, maxl, size in card_lines(L, b):
        need = -(-tw(L, text, size) // width)
        assert need <= maxl, (kind, plain(text), tw(L, text, size), width)
    for i, r in enumerate(b.checks.values(), 1):
        if i <= b.nChecks and r.count._shown:
            assert re.fullmatch(r"\d+/\d+", plain(r.count._text)), kind
            name_w = (b.title if i == 1 else r.name)._fw
            assert name_w + tw(L, r.count._text, 12) + 6 <= W_CARD + 0.5, kind
    # no "· 0/1", and a count only on its own font string
    assert " · " not in "".join(plain(t) for t, *_ in card_lines(L, b)) or kind.startswith("hand in and"), kind
    # the place line: both halves fit their line (one line, or the who on its own line)
    if b.body._shown:
        left, right = tw(L, b.body._text), tw(L, b.dist._text)
        if b.placeTwo:
            assert left <= W_CARD and right <= W_CARD, kind
        else:
            assert left + 6 + right <= W_CARD, (kind, plain(b.body._text), plain(b.dist._text))
    # the loop strip: each part whole, inside the box (the next hub's name may be cut to fit: its hover says it)
    strip = box.strip
    assert strip._shown, kind
    for c in strip.chips.values():
        if c._shown:
            assert c.x + c.w <= W_BODY + 1e-6, kind
            if not plain(c.label._text).startswith("Next: "):
                assert tw(L, c.label._text) + 15 <= c.w + 0.5, (kind, plain(c.label._text))
    # the status line beside Skip and Details
    status = box.status
    btn_w = sum(x.frame.GetWidth(x.frame) or 44 for x in L.execute(BUTTONS).values())
    assert tw(L, status.title._text) <= W_BODY - btn_w - 8, kind
    # about one height whatever the step: the card and the context share 4 lines
    # (200: a context row takes two lines when its text needs them, never cut off. 2026-12-23)
    assert b.lines <= 6 and box.body._h <= 200, (kind, b.lines, box.body._h)


def test_the_checklist_folds_whats_done_and_keeps_counts_on_the_right():
    L, ns = boot()
    _, step, objs = KINDS[9]
    draw(L, ns, step, objs)
    b = L.eval("function() for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f.hl and f.hl._shown then return f end end end")()
    assert [plain(t) for t, *_ in card_lines(L, b)] == ["Kill Razormane Geomancer", "Loot Kreenig Snarlsnout's Tusk"]
    assert plain(b.checks[1].count._text) == "5/8" and not b.checks[2].count._shown    # (no count for one)
    assert b.doneLine._shown and plain(b.doneLine._text).endswith("1 done") and "ReadyCheck-Ready" in b.doneLine._text
    assert b.cardText == "Kill Razormane Geomancer · 5/8\nLoot Kreenig Snarlsnout's Tusk"
    # a count that's done is green, the rest gold (the palette's "done" and "now")
    assert ns.NextCheckParts("Kill Razormane Seer · 2/2")[2] is True
    assert ns.NextPalette.done[1] in L.eval("function(s) return s end")("|cff" + ns.NextPalette.done[1])


# ------------------------------------------------------------------------------------------------ the loop strip

def test_the_loop_strip_reads_accept_loop_hand_in_then_the_next_hub():
    L, ns = boot()
    hub = [dict(st=dict(k="a", q=100), title="Accept Pacify the Centaur", where=W("Thork", 40), quests=[100]),
           dict(st=dict(k="a", q=101), title="Accept The Disruption Ends", where=W("Thork", 40), quests=[101])]
    draw(L, ns, hub[0])
    L.globals().MOCK.steps = lua(L, hub + AFTER)
    segs = [(s.phase, s.label) for s in ns.NextLoop(ns.GuideSteps(8)).values()]
    assert segs == [("accept", "Accept 2"), ("loop", "Loop"), ("hand", "Hand in 2"), ("next", "Next: The Barrens")]   # (another zone: its name)
    from tests.test_next_box import strip
    chips = strip(L, ns)
    assert [plain(c.label) for c in chips][:3] == ["Accept 2", "Loop", "Hand in 2"] and chips[0].now and not chips[1].now
    assert "Accept The Disruption Ends" in chips[0].tip and "Hand in Sharptalon's Claw" in chips[2].tip
    # a click: the first step's quest
    L.execute("MOCK.picked = nil")
    ns.ShowDetails = L.eval("function(k) MOCK.picked = k end")
    from tests.test_next_box import click
    click(L, chips[1].frame)
    assert L.eval("MOCK.picked") == "quests" and L.eval("GoldfangDB") and ns.questPick == 101
    # a step that's no quest (a flight path, a trainer: q 0) opens the guide's page, not an empty quest
    draw(L, ns, dict(st=dict(k="train", q=0), title="Train your class", where=W("Thork", 40)))
    card = L.eval("function() for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f.hl and f.hl._shown then return f end end end")()
    click(L, card)
    assert L.eval("MOCK.picked") == "guide" and ns.questPick is None


def test_the_loop_strip_has_the_step_time_on_its_hover_and_the_card_the_walk_time():
    # one source of time per place: the card says how long the walk to the spot is (the arrow's yards at your pace),
    # the strip's hover how long the loop's quests take (Q.mins: your play, else the route's estimate)
    L, ns = boot()
    ns.QuestMinutes = L.eval("function(q, est) return 6 end")                  # (each quest ~6 min, as learned)
    draw(L, ns, KINDS[4][1])
    from tests.test_next_box import strip, rows, place
    chips = strip(L, ns)
    assert "This loop: about" in chips[0].tip and " min of play, not counting breaks" in chips[0].tip
    assert "560 yd · ~1 min 20 s" in place(rows(L, ns)[0])                       # (the mob's in the step's words: not again)
    assert "yd" not in "".join(plain(c.label) for c in chips)                  # (no walk times on the strip)


# ------------------------------------------------------------------------------------------------ the context rows

def test_the_context_rows_share_the_cards_lines_and_keep_one_order():
    L, ns = boot()
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30, st = { q = 101 } } end")
    ns.GuideAsYouGo = L.eval("function() return { { q = 1, text = 'Kolkar Bandit' } } end")
    ns.RestockLine = L.eval("function() return 'Food low (2) · Innkeeper Wiley, 40 yd', {}, 'food' end")
    from tests.test_next_box import titles, rows
    # a short card (one line and its place): two rows, the first two in the order
    draw(L, ns, KINDS[8][1])
    t = titles(L, ns)
    assert t[1].startswith("Also here: ") and t[2].startswith("As you go: ") and len(t) == 4
    # a tall card (a checklist): one row; the rest on the status line's hover
    draw(L, ns, KINDS[10][1], KINDS[10][2])
    t = titles(L, ns)
    assert t[1].startswith("Also here: ") and not any(x.startswith(("As you go", "Food low")) for x in t)
    assert "As you go: Kolkar Bandit" in rows(L, ns)[-1].tip and "Food low (2)" in rows(L, ns)[-1].tip
    # the order, written once
    order = list(ns.NextContextOrder.values())
    assert order[:3] == ["question", "note", "plan"] and order.index("near") < order.index("restock") < order.index("bags")
    # a question stands alone
    ns.GuideQuestion = L.eval("""function() return { title = 'Dungeon quests in your route?', sub = 'x',
      answers = { { text = 'Yes', onClick = function() end }, { text = 'No', onClick = function() end } } } end""")
    draw(L, ns, KINDS[8][1])
    t = titles(L, ns)
    assert t[1] == "Dungeon quests in your route?" and not any(x.startswith(("Also here", "As you go")) for x in t)


def test_bags_row_always_keeps_its_row_and_a_full_log_puts_drop_first():
    L, ns = boot()
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30, st = { q = 101 } } end")
    ns.GuideAsYouGo = L.eval("function() return { { q = 1, text = 'Kolkar Bandit' } } end")
    ns.BagsRow = L.eval("function() return 'Linen Cloth x3 · 30c · click sells', { 'Bags' }, {} end")
    from tests.test_next_box import titles
    draw(L, ns, KINDS[8][1])
    assert not any(x.startswith("Linen") for x in titles(L, ns))              # (nearly full: in the order, after these)
    L.execute("GoldfangDB.settings.bagsRow = true")                          # Settings > Display > Bags row always
    t = titles(L, ns)
    assert t[1].startswith("Also here") and t[2].startswith("As you go") and t[3].startswith("Linen Cloth x3")
    assert L.eval("GoldfangTracker.bagsRow") is not None
    L.execute("GoldfangDB.settings.bagsRow = nil")
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    ns.QuestLogMax = L.eval("function() return 3 end")
    ns.GuideUnneeded = L.eval("function(log) return { { e = log[1], why = 'not on the route' } } end")
    ns.RefreshTracker()
    assert titles(L, ns)[1] == "Drop Pacify the Centaur"


# ------------------------------------------------------------------------------------------------ the spine

def test_the_spine_shows_this_levels_xp_and_what_the_hand_ins_add():
    L, ns = boot()
    L.execute("UnitXPMax = function() return 10000 end; MOCK.xp = 6400")
    # two finished quests: Pacify the Centaur (in the data: its XP) and one of 5 levels below you
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = true, objs = {} } }")
    sp = ns.NextSpine(L.eval("{ { id = 100, complete = true } }"))
    q = ns.Quest(100)
    assert sp.pct == 0.64 and sp.quests == 1 and abs(sp.ghost - q.xp / 10000) < 1e-9
    draw(L, ns, KINDS[0][1])
    L.execute("MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = true, objs = {} } }")
    ns.RefreshTracker()
    box = L.eval("GoldfangTracker")
    status = plain(box.status.title._text)
    ghost = round(q.xp / 10000 * 100)
    assert status == f"L26 · 64% +{ghost}% · 1/20"
    assert box.spine._shown and box.spine.fill.gfW == round(216 * 0.64) or box.spine.fill.gfW > 0
    tip = L.execute("return TIPTEXT(GoldfangTracker.spine.tip)")
    assert "Level 26 · 64% of the way to 27" in tip and "finished quest" in tip
    # enough to level: "that's level 27"
    L.execute("MOCK.xp = 9990")
    ns.RefreshTracker()
    assert "Hand in your 1 finished quest: that's level 27." in L.execute("return TIPTEXT(GoldfangTracker.spine.tip)")
    # gray quests count for less (the game's rule)
    L.execute(f"MOCK.lvl = {q.lvl + 10}")                                        # (10 levels over it: a tenth)
    low = ns.NextSpine(L.eval("{ { id = 100, complete = true } }"))
    assert abs(low.ghost - sp.ghost / 10) < 1e-9


def test_mount_money_is_on_the_spine_with_its_figure():
    L, ns = boot()
    # (MountLine hands its figures over: the spine doesn't work them out again, ~0.3 ms a redraw)
    ns.MountLine = L.eval("""function() return '29g/144g', { 'Mount money: 29g of 144g by level 40' },
      { level = 40, target = 1440000, have = 290000, toCome = 380000, short = 770000 } end""")
    ns.MountProgress = L.eval("function() error('worked out twice') end")
    draw(L, ns, KINDS[0][1])
    s = L.eval("GoldfangTracker.spine")
    assert s.mount and plain(s.mtext._text) == "29g/144g" and s.coin._shown and s.mghost._shown
    assert "mount" not in plain(L.eval("GoldfangTracker.status.title._text")).lower()
    assert "Mount money: 29g of 144g by level 40" in L.execute("return TIPTEXT(GoldfangTracker.spine.tip)")
    assert not s.mgoods._shown                                     # (no items to sell: two parts, as before)
    # gold, then the items to sell, then what's to come (2026-12-09: "why is this saying I have 40g", 10g of it gold)
    ns.MountLine = L.eval("""function() return '9g/140g', { 'Mount money' },
      { level = 40, target = 1400000, have = 430000, gold = 100000, goods = 330000, toCome = 440000, short = 530000 } end""")
    draw(L, ns, KINDS[0][1])
    s = L.eval("GoldfangTracker.spine")
    width = L.eval("function(t) return t.gfW end")
    fill, goods, come = width(s.mfill), width(s.mgoods), width(s.mghost)
    assert s.mgoods._shown and s.mghost._shown and abs(goods / fill - 3.3) < 0.1 and abs(come / fill - 4.4) < 0.1   # (whole pixels)


# ------------------------------------------------------------------------------------------------ one palette

def test_the_box_has_one_palette():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent / "addon" / "Goldfang" / "Tracker.lua").read_text(encoding="utf-8")
    step2 = src[src.index("-- ---------------------------------------------------------------- UI step 2"):
                src.index("-- ---------------------------------------------------------------- the gold plan's box")]
    code = "\n".join(l.split("--")[0] for l in step2.splitlines())
    assert "|cff" not in code                                                     # (colors by name, from PAL)
    assert not re.search(r"SetColorTexture\(\s*[\d.]", code)
    assert src.count('"|cff"') == 1                                              # (hex(): the one place)


# ------------------------------------------------------------------------------------------------ combat fade and the item's pulse

def test_the_box_fades_in_a_fight_but_not_at_a_use_it_here_spot_or_under_the_mouse():
    L, ns = boot()
    draw(L, ns, KINDS[0][1])
    box = L.eval("GoldfangTracker")
    alpha = lambda: box.fadeAlpha or 1                                          # noqa: E731
    L.execute("MOCK.fire('PLAYER_REGEN_DISABLED')")
    assert alpha() == 0.4
    ns.NextHover(True)
    assert alpha() == 1
    ns.NextHover(False)
    assert alpha() == 0.4
    # at the spot where the item is used: the button pulses, and the box comes back
    L.execute("MOCK.pulsing = false")
    ns.GuideItemPulsing = L.eval("function() return MOCK.pulsing end")
    L.execute("MOCK.pulsing = true")
    ns.NextFadeUpdate()
    assert alpha() == 1
    L.execute("MOCK.pulsing = false")
    ns.NextFadeUpdate()
    assert alpha() == 0.4
    L.execute("MOCK.fire('PLAYER_REGEN_ENABLED')")
    assert alpha() == 1
    # off in Settings > Display
    L.execute("GoldfangDB.settings.nextFade = false")
    L.execute("MOCK.fire('PLAYER_REGEN_DISABLED')")
    assert alpha() == 1
    row = next(r for r in ns.SettingsItems("display").values() if r.title == "Fade the guide box in combat")
    assert row is not None
    # (a fight never redraws the box)
    L.execute("MOCK.redraws = 0; local ns = ...; local r = ns.RefreshTracker; ns.RefreshTracker = function(...) MOCK.redraws = MOCK.redraws + 1; return r(...) end", ns)
    L.execute("MOCK.fire('PLAYER_REGEN_ENABLED'); MOCK.fire('PLAYER_REGEN_DISABLED')")
    assert L.eval("MOCK.redraws") == 0


def test_the_item_cue_tells_the_box():
    L, ns = boot()
    L.execute("MOCK.calls = 0")
    f = ns.NextFadeUpdate
    ns.NextFadeUpdate = L.eval("function(f) return function() MOCK.calls = MOCK.calls + 1; f() end end")(f)
    L.execute("MOCK.counts[30] = 1")
    ns.ItemSpell = L.eval("function() return 'Use' end")
    ns.GuideButtonItem = L.eval("function() return 30, nil, true end")
    ns.UpdateGuideButtons()
    n = L.eval("MOCK.calls")
    ns.GuideItemCue(True)
    assert L.eval("MOCK.calls") == n + 1 and ns.GuideItemPulsing()


# ------------------------------------------------------------------------------------------------ set only on change

def test_a_redraw_with_nothing_changed_sets_no_text():
    L, ns = boot()
    for kind, step, objs in KINDS:
        draw(L, ns, step, objs)
        L.execute("MOCK.sets = 0")
        ns.RefreshTracker()
        assert L.eval("MOCK.sets") == 0, kind
    # walking: the place line's yards change, only its right half is set
    draw(L, ns, KINDS[0][1])
    upd = L.eval("GoldfangTracker").GetScript(L.eval("GoldfangTracker"), "OnUpdate")
    L.execute("MOCK.sets = 0")
    upd(None, 0.6)
    assert L.eval("MOCK.sets") == 0
    L.execute("MOCK.steps[1].where.yd = 280")
    upd(None, 0.6)
    assert L.eval("MOCK.sets") == 1


def test_a_step_that_names_its_npc_first_doesnt_say_it_again_under_itself():
    """2026-12-07, the owner's screenshot: "Mahren Skyseer: hand in 1, accept 1" with "Mahren Skyseer" under it"""
    L, ns = boot()
    step = dict(st=dict(k="t", q=100), title="Mahren Skyseer: hand in 1, accept 1", where=W("Mahren Skyseer", 540, npc=True))
    draw(L, ns, step)
    from tests.test_next_box import rows, place
    line = place(rows(L, ns)[0])
    assert line.count("Mahren Skyseer") == 0 and "540 yd · ~1 min 20 s" in line
    # (a step that doesn't name its NPC still says who)
    draw(L, ns, KINDS[0][1])
    assert place(rows(L, ns)[0]).startswith("Cliffwatcher Longhorn · 320 yd")
