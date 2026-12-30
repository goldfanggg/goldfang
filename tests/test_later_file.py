"""Files kept as text till they're first used (Speed.lua's ns.LaterFile, 2026-12-26: a third of the memory)."""
import re
from pathlib import Path

import pytest

pytest.importorskip("lupa.lua51")
import lupa.lua51 as lupa

from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA

ADDON = Path(__file__).resolve().parent.parent / "addon"
FILES = [p for p in ADDON.glob("Goldfang*/*.lua") if re.search(r"^core\.LaterFile\(", p.read_text(encoding="utf-8"), re.M)]


def parts(p):
    s = p.read_text(encoding="utf-8")
    m = re.search(r'^core\.LaterFile\("(\w+)", "([^"]+)", \[==\[\n(.*)\n\]==\]\)\s*$', s, re.M | re.S)
    assert m, f"{p.name}: not in ns.LaterFile's form"
    return m[1], m[2].split(), m[3]


def test_there_are_some():
    assert {"Check.lua", "Report.lua", "Review.lua", "MarketView.lua"} <= {p.name for p in FILES}


@pytest.mark.parametrize("p", FILES, ids=lambda p: p.name)
def test_every_function_the_file_gives_is_named_and_it_compiles(p):
    name, names, code = parts(p)
    assert name == p.stem
    given = set(re.findall(r"^function ns\.(\w+)", code, re.M))
    shared = re.search(r"^local P = ns\.(\w+)", code, re.M)
    given |= {f"{shared[1]}.{x}" for x in re.findall(r"^P\.(\w+) = ", code, re.M)} if shared else set()
    assert given == set(names)                       # (one left out would be nil till another of them is called)
    ok = lupa.LuaRuntime(unpack_returned_tuples=True).eval("loadstring")(code, "=" + name)
    assert not isinstance(ok, tuple), ok


@pytest.mark.parametrize("p", FILES, ids=lambda p: p.name)
def test_any_of_them_called_first_loads_the_file_once(p):
    name, names, _ = parts(p)
    for fn in names:
        L, ns = load_addon(DATA)
        L.execute("MOCK.loads = {}; local l = loadstring; loadstring = function(s, n) MOCK.loads[#MOCK.loads + 1] = n; return l(s, n) end")
        L.eval("""function(ns, fn) local t, k = fn:match('^(%w+)%.(%w+)$'); local at = t and ns[t] or ns
          MOCK.stub = at[k or fn]; pcall(MOCK.stub); pcall(MOCK.stub); MOCK.now2 = at[k or fn] end""")(ns, fn)
        assert list(L.eval("MOCK.loads").values()).count("=Goldfang " + name) == 1, fn
        assert L.eval("MOCK.now2 ~= MOCK.stub"), fn


# The game blocks these from code that came through loadstring (Warcraft Wiki: #noscript, or a hardware event). 0.29.147
# kept the auction, mailbox and merchant panels as text: a search from there was never answered, and no search worked
# after it, the game's own neither, till you logged out; posts were refused (2026-12-30 in game)
BLOCKED = re.compile(r"\b(?:SendSearchQuery|SendSellSearchQuery|SendBrowseQuery|RequestMoreBrowseResults|ReplicateItems|"
                     r"QueryOwnedAuctions|PostItem|PostCommodity|ConfirmPost\w+|CancelAuction|PlaceBid|"
                     r"(?:Start|Confirm|Cancel)CommoditiesPurchase|SendMail|SetSendMailMoney|ClickSendMailItemButton|"
                     r"TakeInbox\w+|AutoLootMailItem|UseContainerItem|PickupContainerItem|BuyMerchantItem|CraftRecipe|"
                     r"AcceptQuest|GetQuestReward|SetBindingClick|SetOverrideBindingClick)\(")


def test_nothing_the_game_blocks_from_loadstring_is_kept_as_text():
    bad = []
    for p in ADDON.glob("Goldfang*/*.lua"):
        for text in re.findall(r"LaterFile\([^\[]*\[==\[(.*?)\]==\]", p.read_text(encoding="utf-8"), re.S):
            code = re.sub(r"--[^\n]*", "", text)
            bad += [f"{p.name}: {m[0]}" for m in BLOCKED.finditer(code)]
    assert not bad


def test_the_text_is_held_smaller_and_comes_back_to_the_byte():
    L, ns = load_addon(DATA)
    try_ = L.eval("""function(ns, s) local P = ns.SpeedParts(); local t, packed = P.pack(s)
      return packed, (packed and P.unpacked(t) or t) == s, #s, #t end""")
    was = held = 0
    for p in ADDON.glob("Goldfang*/*.lua"):
        for text in re.findall(r"LaterFile\([^\[]*\[==\[(.*?)\]==\]", p.read_text(encoding="utf-8"), re.S):
            packed, same, a, b = try_(ns, text)
            assert packed and same, p.name
            was, held = was + a, held + b
    assert was > 300_000 and held < 0.75 * was, (was, held)
    assert try_(ns, "a = '\x05'")[:2] == (False, True)            # (one that uses those bytes itself: as it is)
