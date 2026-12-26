"""The box's gold steps show their items as icons, grouped (2026-12-23, the owner on the bank step: "the layout of this isn't
very user friendly, grab these from bank, and then a paragraph")"""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon  # noqa: E402
from tests.test_advice_review import DATA, LEATHER, MEAT, ORE  # noqa: E402

IDS = (LEATHER, MEAT, ORE) + tuple(range(5001, 5041))


def box(bags, bank):
    """the Gold tab's blocks: { title, words under it, labels, icons { item, count, x, y }, top, h }"""
    L, ns = load_addon(DATA)
    L.execute("MOCK.level = 20; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.bankcounts = MOCK.bankcounts or {}; local ns = ...; ns.TradableBagCounts = function() return MOCK.counts end;"
              " GoldfangDB.settings.boxTab = 'gold'; ns.InCombat = function() return false end", ns)
    for i, n in bags.items():
        L.execute(f"MOCK.counts[{i}] = {n}")
    for i, n in bank.items():
        L.execute(f"""MOCK.bankcounts[{i}] = {n}; local ns = ...; local k = ns.CharKey(); GoldfangDB.held = GoldfangDB.held or {{}}
          local h = GoldfangDB.held; h[k] = h[k] or {{}}; h[k].bank = h[k].bank or {{}}; h[k].bank[{i}] = {n}
          ns.data.items[{i}] = ns.data.items[{i}] or {{ p = 3000 + {i}, fl = 200, dp = 5, s = 50 }}""", ns)
    L.execute("MOCK.money = 1000000; MOCK.gametime = (MOCK.gametime or 0) + 100")
    ns.PlanSoon = None
    ns.SummaryText("Tarn Ember", 1000000)
    ns.RefreshTracker()
    return L, ns


def blocks(L):
    got = L.execute("""local o = {}
      for _, b in ipairs(MOCK.frames) do
        if b.title and b.body and b.top and b:IsShown() then
          local r = { title = b.title:GetText(), body = b.body:IsShown() and b.body:GetText() or "", top = b.top, h = b.h, icons = {}, labels = {}, b = b }
          for _, c in ipairs(b.itemsOn and b.cells or {}) do if c:IsShown() then r.icons[#r.icons + 1] = c.item .. "x" .. c.qty end end
          for _, l in ipairs(b.itemsOn and b.labels or {}) do if l:IsShown() then r.labels[#r.labels + 1] = l:GetText() end end
          o[#o + 1] = r
        end
      end
      table.sort(o, function(x, y) return x.top < y.top end); return o""")
    from tests.test_ah_panel import strip
    return [dict(title=strip(b.title), body=strip(b.body or ""), top=b.top, h=b.h, icons=list(b.icons.values()),
                 labels=[strip(x) for x in b.labels.values()], b=b.b) for b in got.values()]


def test_the_bank_step_is_icons_by_what_they_are_for_not_a_paragraph():
    L, ns = box({LEATHER: 3}, {LEATHER: 40, ORE: 20})
    bank = next(b for b in blocks(L) if b["title"].endswith("Take from the bank"))
    assert bank["body"] == "" and bank["labels"] == ["Sell on the AH", "Mail"]
    assert set(bank["icons"]) == {f"{LEATHER}x39", f"{ORE}x20", f"{LEATHER}x1"}
    shown = blocks(L)
    for a, b in zip(shown, shown[1:]):
        assert b["top"] >= a["top"] + a["h"], (a, b)                 # nothing over anything


def test_everything_to_take_is_there_and_a_full_list_says_how_many_more():
    L, ns = box({}, {i: 10 for i in range(5001, 5010)})
    bank = next(b for b in blocks(L) if b["title"].endswith("Take from the bank"))
    assert len(bank["icons"]) == 9                                   # (it named four and "+ 5 more")
    L, ns = box({}, {i: 10 for i in range(5001, 5041)})
    bank = next(b for b in blocks(L) if b["title"].endswith("Take from the bank"))
    more = next(x for x in bank["labels"] if x.startswith("+"))
    assert len(bank["icons"]) + int(more[1:]) == 40


def test_the_icons_go_when_their_block_is_another_step():
    L, ns = box({}, {ORE: 20})
    assert any(b["icons"] for b in blocks(L))
    L.execute(f"MOCK.bankcounts[{ORE}] = 0; local ns = ...; GoldfangDB.held[ns.CharKey()].bank = {{}}; MOCK.gametime = MOCK.gametime + 100", ns)
    ns.SummaryText("Tarn Ember", 1000000)
    ns.RefreshTracker()
    assert blocks(L)
    assert not any(b["icons"] or b["labels"] for b in blocks(L))


def test_by_an_auctioneer_the_box_does_not_say_mail_it_to_the_bank_character():
    def line(near_ah):
        L, ns = load_addon(DATA)
        L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        L.execute("""local ns, ah = ...; ns.BankCharacter = function() return 'Bank Ember' end
          ns.ForTheAH = function() return { {}, {}, {}, {}, {}, {} }, 4001 end; ns.BagsRow = nil
          ns.NearestService = function(k) if k == 'mail' then return { who = 'Mailbox' }, 50 elseif k == 'ah' then return { who = 'Stampi' }, ah end end""",
                  ns, 35 if near_ah else 5000)
        return ns.RestockLine() or ""
    assert "Bank Ember" in str(line(False)) and "Bank Ember" not in str(line(True))


# ---- as a list, and out of the bank (2026-12-23)
def shown_bars(L, title):
    got = L.eval("""(function(want) local o = {}
      for _, b in ipairs(MOCK.frames) do
        if b.title and b.itemsOn and b:IsShown() and b.title:GetText():find(want, 1, true) then
          for _, c in ipairs(b.cells) do if c:IsShown() then
            o[#o + 1] = { c.name and c.name:IsShown() ~= false and c.bar and c.name:GetText() or false, c.count:GetText(), c.item, c.qty, c._point[3], c._h } end end
        end
      end return o end)""")(title)
    return [tuple(x[i] for i in range(1, 7)) for x in got.values()]


def test_the_items_as_a_list_with_names_and_back_to_icons():
    # the owner: "some people will prefer the text name of the item than the icon, maybe it can be an option"
    L, ns = box({}, {i: 10 for i in range(5001, 5013)})
    row = next(r for r in ns.SettingsItems("display").values() if r.title == "Items on the Gold tab")
    assert row.pill == "icons"
    row.onClick()
    ns.RefreshTracker()
    bars = shown_bars(L, "Take from the bank")
    assert len(bars) == 6 and all(name and count == "x10" for name, count, *_ in bars)
    ys = [y for *_, y, _h in bars]
    assert all(a - b >= 17 for a, b in zip(ys, ys[1:]))                       # (one under another, not over it)
    step = next(b for b in blocks(L) if b["title"].endswith("Take from the bank"))
    assert any(x.startswith("+6 more") for x in step["labels"])
    shown = blocks(L)
    for a, b in zip(shown, shown[1:]):
        assert b["top"] >= a["top"] + a["h"], (a, b)
    assert next(r for r in ns.SettingsItems("display").values() if r.title == "Items on the Gold tab").pill == "list"
    row.onClick()
    ns.RefreshTracker()
    icons = shown_bars(L, "Take from the bank")
    assert len(icons) == 12 and not any(name for name, *_ in icons)


# a game's bags and bank: slots you pick up from and put down in, moved when the server says so (MOCK.land)
SLOTS = """
local S = { [0] = { size = 6 }, [1] = { size = 0 }, [-1] = { size = 28 } }
MOCK.S, MOCK.moves, MOCK.max = S, 0, 20
NUM_BAG_SLOTS, NUM_BANKBAGSLOTS, BANK_CONTAINER = 1, 0, -1
local hand
C_Container.GetContainerNumSlots = function(b) return S[b] and S[b].size or 0 end
C_Container.GetContainerNumFreeSlots = function(b) local n = 0; for i = 1, S[b] and S[b].size or 0 do if not S[b][i] then n = n + 1 end end return n, 0 end
C_Container.GetContainerItemInfo = function(b, s) local x = S[b] and S[b][s]; return x and { itemID = x.id, stackCount = x.n, isBound = false, isLocked = x.lock } end
C_Item.GetItemMaxStackSizeByID = function() return MOCK.max end
GetCursorInfo = function() if hand or MOCK.holding then return "item" end end
C_Container.UseContainerItem = function() error("used an item") end
C_Container.SplitContainerItem = function(b, s, n) assert(not hand and S[b][s].n > n); S[b][s].lock = true; hand = { b, s, n } end
local landing = {}
C_Container.PickupContainerItem = function(b, s)
  if not hand then assert(not S[b][s].lock); S[b][s].lock = true; hand = { b, s, S[b][s].n }; return end
  local from = S[hand[1]][hand[2]]; local n, h = hand[3], hand; hand = nil
  assert(not S[b][s] or (S[b][s].id == from.id and S[b][s].n + n <= MOCK.max), "put down on another item")
  landing[#landing + 1] = function()
    MOCK.moves = MOCK.moves + 1; from.n, from.lock = from.n - n, nil
    if from.n == 0 then S[h[1]][h[2]] = nil end
    if S[b][s] then S[b][s].n = S[b][s].n + n else S[b][s] = { id = from.id, n = n } end
  end
end
MOCK.land = function() for _, f in ipairs(landing) do f() end landing = {} end
MOCK.count = function(b, id) local n = 0; for i = 1, S[b].size do if S[b][i] and S[b][i].id == id then n = n + S[b][i].n end end return n end
MOCK.tick = function() for _, f in ipairs({ unpack(MOCK.tickers) }) do f() end end
"""


def at_bank(bank, bags=()):
    L, ns = box({}, {})
    L.execute(SLOTS)
    for i, (item, n) in enumerate(bank, 1):
        L.execute(f"MOCK.S[-1][{i}] = {{ id = {item}, n = {n} }}")
    for i, (item, n) in enumerate(bags, 1):
        L.execute(f"MOCK.S[0][{i}] = {{ id = {item}, n = {n} }}")
    L.execute("MOCK.now = 1000; GetTime = function() return MOCK.now end; MOCK.fire('BANKFRAME_OPENED'); MOCK.tickers = {}; MOCK.chat = {}")
    return L, ns


def run(L, ns, wants, ticks=60, lag=2, move="BankTake"):
    ns[move](L.table_from([L.table_from({"item": i, "qty": n}) for i, n in wants]))
    for t in range(ticks):
        if t % lag == lag - 1:
            L.execute("MOCK.land()")
        L.execute("MOCK.now = MOCK.now + 0.1; MOCK.tick()")


def test_take_out_moves_what_the_step_needs_and_no_more():
    L, ns = at_bank([(ORE, 20), (LEATHER, 8), (ORE, 20), (MEAT, 5)], [(LEATHER, 3)])
    run(L, ns, [(ORE, 10), (LEATHER, 8), (ORE, 15)])              # (ore for the crafts and to sell: 25 of the 40)
    count = lambda b, i: L.eval(f"MOCK.count({b}, {i})")
    assert (count(0, ORE), count(-1, ORE)) == (25, 15)
    assert (count(0, LEATHER), count(-1, LEATHER)) == (11, 0)       # (onto the stack you had)
    assert (count(0, MEAT), count(-1, MEAT)) == (0, 5)
    assert not ns.BankTaking() and L.eval("#MOCK.tickers") == 0 and L.eval("#MOCK.chat") == 0


def test_take_out_stops_and_says_why():
    L, ns = at_bank([(i, 5) for i in range(5001, 5010)])            # (nine kinds, six slots)
    run(L, ns, [(i, 5) for i in range(5001, 5010)])
    assert L.eval("MOCK.moves") == 6 and not ns.BankTaking() and "bags are full" in L.eval("MOCK.chat[1]")
    L, ns = at_bank([(ORE, 20)])
    L.execute("MOCK.holding = true")
    run(L, ns, [(ORE, 20)])
    assert L.eval("MOCK.moves") == 0 and "holding" in L.eval("MOCK.chat[1]")
    L, ns = at_bank([(ORE, 20)])                                    # (the game never moves it)
    run(L, ns, [(ORE, 20)], lag=1000)
    assert not ns.BankTaking() and "didn't move" in L.eval("MOCK.chat[1]")
    L, ns = at_bank([(ORE, 20), (MEAT, 5)])                         # (the bank shut part way)
    ns.BankTake(L.table_from([L.table_from({"item": ORE, "qty": 20}), L.table_from({"item": MEAT, "qty": 5})]))
    L.execute("MOCK.fire('BANKFRAME_CLOSED'); MOCK.land(); MOCK.tick()")
    assert L.eval("MOCK.moves") == 1 and not ns.BankTaking()


def test_the_button_is_there_only_at_the_bank():
    L, ns = box({}, {ORE: 20})
    button = lambda: next((b["b"].take for b in blocks(L) if b["title"].endswith("Take from the bank")), None)
    assert button() is None
    L.execute("local ns = ...; ns.BankOpen = function() return true end; ns.BankTake = function(x) TOOK = x end", ns)
    ns.RefreshTracker()
    assert button()._shown is not False and button().label.GetText(button().label) == "Take out"
    L.execute("local b = ...; b._scripts.OnClick(b)", button())
    assert sum(x.qty for x in L.globals().TOOK.values() if x.item == ORE) == 20
    # clicked again before the plan caught up with your bags: worked out first, so nothing's taken twice
    L.execute(f"TOOK = nil; MOCK.bankcounts[{ORE}] = 0; local ns, b = ...; ns.NoteBank = function() GoldfangDB.held[ns.CharKey()].bank = {{}} end;"
              " ns.NoteBags = function() end; b._scripts.OnClick(b)", ns, button())
    assert L.globals().TOOK is None and button() is None
    L.execute("local ns = ...; ns.BankOpen = function() return false end", ns)
    ns.RefreshTracker()
    assert button() is None


def test_a_small_craft_that_gets_posted_is_its_own_step_first():
    # 2026-12-23, the owner: "this says post without saying to craft it first"
    from tests.test_opportunities import DATA as OPP, SETUP
    data = OPP.replace("crafts = {},", 'crafts = { { name = "Copper Bar", item = 2840, profit = 80, suggest = 6, who = "Tarn Ember", '
                       'reagents = { { item = 2770, qty = 1, price = 5 } } } },', 1)
    L, ns = load_addon(data, setup=SETUP)
    L.execute("MOCK.money = 100000; MOCK.counts[2770] = 6; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # (the plan posts what it crafts: six bars)
    L.execute("local ns = ...; ns.PostQueue = function() return { { item = 2840, qty = 6, value = 600 } }, {}, 5, {}, {}, {}, {} end;"
              " ns.FlipSummary = function() return 0, 0, 0 end", ns)
    ns.SummaryText("Tarn Ember", 100000)
    steps = [s.meta for s in ns.summaryModel.steps.values()]
    titles = [m.title for m in steps]
    i = titles.index("Post on the AH")
    assert titles[i - 1] == "Craft to sell"
    craft, post = steps[i - 1], steps[i]
    assert [(x.item, x.qty) for x in craft.groups[1]["items"].values()] == [(2840, 6)]
    assert post.note == "With what you craft above" and "first" not in post.sub


def test_crafts_not_worth_their_step_are_left_out_and_say_so():
    # 2026-12-23, the advice audit: "Craft 10 Coarse Grinding Stone" for 4s 50c at 39, a step of its own
    from tests.test_opportunities import DATA as OPP, SETUP
    craft = ('{ name = "%s", item = %d, profit = %d, suggest = 6, who = "Tarn Ember", reagents = { { item = 2770, qty = 1, price = 5 } } }')
    def crafted(*crafts):
        data = OPP.replace("crafts = {},", "crafts = { " + ", ".join(craft % c for c in crafts) + " },", 1)
        L, ns = load_addon(data, setup=SETUP)
        L.execute("MOCK.money = 100000; MOCK.level = 39; MOCK.counts[2770] = 40; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
        return {e.c.name: (e.n, e.skip or "") for e in ns.BuildPlan(100000, "Tarn Ember").crafts.values()}
    assert 780 < load_addon(OPP, setup=SETUP)[1].MinuteWorth(39) < 820
    # (4s 50c on its own isn't worth a minute; beside one that is, it's a click more and stays)
    got = crafted(("Stone", 2840, 75))
    assert got["Stone"][0] == 0 and got["Stone"][1].endswith("in all, not worth the time")
    got = crafted(("Stone", 2840, 75), ("Buckle", 2841, 400))
    assert got["Stone"][0] == 6 and got["Buckle"][0] == 6


def test_put_in_is_take_out_the_other_way():
    L, ns = at_bank([(ORE, 5)], [(ORE, 20), (LEATHER, 8), (MEAT, 5)])
    run(L, ns, [(ORE, 14), (LEATHER, 8)], move="BankPut")
    count = lambda b, i: L.eval(f"MOCK.count({b}, {i})")
    assert (count(0, ORE), count(-1, ORE)) == (6, 19)                # (a stack split: six stay for today's craft)
    assert (count(0, LEATHER), count(-1, LEATHER)) == (0, 8)
    assert (count(0, MEAT), count(-1, MEAT)) == (5, 0)
    assert not ns.BankTaking() and L.eval("#MOCK.chat") == 0
    L, ns = at_bank([(6000 + i, 1) for i in range(28)], [(ORE, 20)])
    run(L, ns, [(ORE, 20)], move="BankPut")
    assert L.eval("MOCK.moves") == 0 and L.eval("MOCK.chat[1]").endswith("Your bank is full. Make some room, then press Put in again.")


def test_the_put_in_button_puts_in():
    L, ns = box({}, {})
    L.execute("""local ns = ...; ns.BankOpen = function() return true end; ns.BankPut = function(x) PUT = x end
      ns.BankTake = function() error("took") end
      local real = ns.SummaryText
      ns.BankLater = function() return { { item = 2771, qty = 40, slots = 2 }, { item = 2836, qty = 60, slots = 3 } }, 5 end
      ns.PlanAgain()""", ns)
    b = next(b for b in blocks(L) if b["title"].endswith("Put in the bank"))["b"]
    assert b.take._shown is not False and b.take.label.GetText(b.take.label) == "Put in"
    L.execute("local b = ...; b._scripts.OnClick(b)", b.take)
    assert {x.item: x.qty for x in L.globals().PUT.values()} == {2771: 40, 2836: 60}


def test_a_dungeon_on_now_is_a_row_that_opens_its_page():
    L, ns = box({}, {})
    L.execute("""local ns = ...; ns.GuideOn = function() return true end
      ns.DungeonAdvice = function() return { id = 1, name = "City of Dalaran", lo = 29, hi = 41, n = 9, xp = 1 } end
      ns.ShowDetails = function(k) OPENED = k end; ns.PlanAgain(); MOCK.gametime = MOCK.gametime + 100; ns.RefreshTracker()""", ns)
    b = next((b for b in blocks(L) if "Dungeon now" in b["title"]), None)
    assert b and "City of Dalaran (29-41), 9 quests" in b["title"] and "Details >" not in b["title"]
    L.execute("local b = ...; b._scripts.OnClick(b, 'LeftButton')", b["b"])
    assert L.globals().OPENED == "dungeons"
