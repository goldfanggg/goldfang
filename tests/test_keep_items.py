"""Items you say to keep (2026-12-26, the owner, on the Gold tab's Tin Ore to post and Heavy Stone to take out of the bank:
"what if I dont want to sell these mats, and I want to store them?"): a right-click on one in the box, never in a step to
sell again, listed on Details > Gold with an undo. And a right-click on a step skips it there, as on Details > Gold."""
import pytest

pytest.importorskip("lupa")
from tests.test_advice_review import LEATHER, ORE  # noqa: E402
from tests.test_ah_panel import strip  # noqa: E402
from tests.test_step_icons import blocks, box  # noqa: E402


def step(L, title):
    return next((b for b in blocks(L) if b["title"].endswith(title)), None)


def cell(L, b, item):
    return L.execute("local b, i = ...; for _, c in ipairs(b.cells) do if c:IsShown() and c.item == i then return c end end", b["b"], item)


def right(L, frame):
    L.execute("local f = ...; f._scripts.OnClick(f, 'RightButton')", frame)


def tip(L, frame):
    return strip(L.execute("""local f, t = ..., {}
      GameTooltip = setmetatable({}, { __index = function() return function() end end })
      GameTooltip.AddLine = function(_, x) t[#t + 1] = tostring(x) end
      GameTooltip.SetText = function(_, x) t[#t + 1] = tostring(x) end
      GameTooltip.AddDoubleLine = function(_, x, y) t[#t + 1] = tostring(x) .. " " .. tostring(y) end
      f._scripts.OnEnter(f)
      GameTooltip = nil
      return table.concat(t, "\\n")""", frame))


def items(L, b):
    return {x.rsplit("x", 1)[0] for x in b["icons"]} if b else set()


def test_a_right_click_keeps_an_item_out_of_every_step_to_sell_at_once():
    L, ns = box({ORE: 40}, {LEATHER: 40})
    post = step(L, "Post on the AH")
    assert str(ORE) in items(L, post)
    c = cell(L, post, ORE)
    assert "Right-click: keep it" in tip(L, c)
    right(L, c)
    # (gone from the list straight away, and to the bank instead)
    assert str(ORE) not in items(L, step(L, "Post on the AH"))
    put = step(L, "Put in the bank")
    assert f"{ORE}x40" in put["icons"] or str(ORE) in items(L, put)
    assert ns.IsKept(ORE) and ns.SpareOf(ORE, None) == 0
    assert "Goldfang won't say to sell it" in L.eval("MOCK.chat[#MOCK.chat]")
    # the bank's to sell
    take = step(L, "Take from the bank")
    sell = next(c for c in [cell(L, take, LEATHER)] if c)
    right(L, sell)
    take = step(L, "Take from the bank")
    assert take is None or "Sell on the AH" not in take["labels"]
    assert [x.item for x in ns.BankToSell(ns.BuildPlan(1000000, ns.PlayerName(), None))[0].values()] == []
    # (kept on this character only)
    assert list(L.globals().GoldfangDB.keptItems) == [ns.CharKey()]


def test_the_other_lists_that_sell_leave_it_out():
    L, ns = box({ORE: 40}, {})
    plan = lambda: ns.BuildPlan(1000000, ns.PlayerName(), None)
    info = lambda: L.eval(f"{{ itemID = {ORE}, stackCount = 40, quality = 1 }}")
    L.execute(f"local ns = ...; ns.VendorPrice = function() return 50 end; ns.data.items[{ORE}].ns = nil; REAL = ns.VendorIsBest", ns)
    posts = lambda: {x.item for x in ns.PostQueue(plan(), 1000000)[0].values()}
    ns.BagsForAHReset()
    bags = lambda: {x.item for x in ns.BagsForAH()[0].values()}
    assert ORE in posts() and ORE in bags()
    L.execute("local ns = ...; ns.VendorIsBest = function() return true end", ns)
    assert ns.VendorReason(info())
    ns.KeepItem(ORE, True)
    assert ns.VendorReason(info()) is None                                  # (the merchant panel, and "Vendor instead")
    assert ORE not in {x.item for x in (ns.PostQueue(plan(), 1000000)[4] or L.table()).values()}
    L.execute("local ns = ...; ns.VendorIsBest = REAL", ns)
    assert ORE not in posts() and ORE not in bags()
    assert ns.KeptWhy(ORE) == "you chose to keep it"
    # (a craft that makes one: not posted either)
    L.execute(f"local ns = ...; P = {{ crafts = {{ {{ n = 2, c = {{ item = {ORE}, out = 1 }} }} }} }}", ns)
    assert not len(ns.PostQueue(L.globals().P, 1000000)[0])
    ns.KeepItem(ORE, False)
    assert ORE in posts() and ORE in bags() and not L.globals().GoldfangDB.keptItems[ns.CharKey()]


def test_kept_items_are_listed_on_the_gold_page_and_let_go_of_there_or_in_the_box():
    L, ns = box({ORE: 40}, {ORE: 5})
    rows = lambda: [r for r in ns.GoldItems().values()]
    assert not [r for r in rows() if r.header == "Kept items"]
    ns.KeepItem(ORE, True)
    got = rows()
    i = next(i for i, r in enumerate(got) if r.header == "Kept items")
    assert got[i + 1].item == ORE and got[i + 1].sub == "40 in your bags, 5 in your bank" and got[i + 1].pill == "undo"
    got[i + 1].onClick()
    assert not ns.IsKept(ORE) and not [r for r in rows() if r.header == "Kept items"]
    ns.KeepItem(ORE, True)
    c = cell(L, step(L, "Put in the bank"), ORE)
    assert "Right-click: stop keeping it" in tip(L, c)
    right(L, c)
    assert not ns.IsKept(ORE) and str(ORE) in items(L, step(L, "Post on the AH"))


def test_a_right_click_on_a_step_skips_it_there_too():
    L, ns = box({ORE: 40}, {})
    post = step(L, "Post on the AH")
    said = tip(L, post["b"])
    assert "Right-click here: skip this step for 24 h." in said and "Right-click an item to keep it" in said
    right(L, post["b"])
    assert step(L, "Post on the AH") is None
    assert ns.summaryModel.skipped == 1
    ns.UnskipSteps(); ns.PlanAgain()
    assert step(L, "Post on the AH")
