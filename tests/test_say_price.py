"""Say price in chat (SayPrice.lua, 2026-12-22): the text goes in the player's chat box and nothing is ever sent."""
import re
from pathlib import Path

from tests.test_opportunities import boot

TIN = 2771
LINK = "|cffffffff|Hitem:2771::::::::20:::::|h[Tin Ore]|h|r"
CHAT = """
  MOCK.opened, MOCK.said = {}, {}
  ChatFrameUtil = { OpenChat = function(t) table.insert(MOCK.opened, t) end, GetActiveWindow = function() return MOCK.box end }
  SendChatMessage = function(...) table.insert(MOCK.said, 'x') end
  C_ChatInfo = C_ChatInfo or {}; C_ChatInfo.SendChatMessage = SendChatMessage
"""


def _boot(prices="154,,,2617.4", source="nil", age=0):
    L, ns, _ = boot()
    L.execute(CHAT)
    L.execute(f"""local ns = ...; ns.data.items[{TIN}] = nil; ns.prices = {{ [{TIN}] = '{prices}' }}; ns.pricesSource = {source}
      ns.pricesAt = time() - {age}; if GoldfangDB.live then GoldfangDB.live[{TIN}] = nil end""", ns)
    return L, ns


def _opened(L):
    return list(L.globals().MOCK.opened.values())


def test_the_price_goes_in_the_chat_box_and_is_never_sent():
    L, ns = _boot()
    assert ns.SayPrice(TIN, LINK) is True
    assert _opened(L) == [LINK + " goes for about 1s 54c at the auction house, about 2,617 sold a day in the region"]
    assert len(L.globals().MOCK.said) == 0


def test_it_goes_after_what_youre_typing():
    L, ns = _boot()
    L.execute("""MOCK.box = { t = 'hi there', GetText = function(s) return s.t end, Insert = function(s, x) s.t = s.t .. x end }""")
    assert ns.SayPrice(TIN, LINK) is True
    assert L.eval("MOCK.box.t").startswith("hi there " + LINK + " goes for") and _opened(L) == []
    L.execute("MOCK.box.t = ''")
    ns.SayPrice(TIN, LINK)
    assert len(_opened(L)) == 1


def test_shipped_and_old_prices_say_what_they_are():
    L, ns = _boot(source="'snapshot'", age=5 * 86400)
    assert ns.SayPriceText(TIN, LINK).endswith("goes for about 1s 54c in this region, about 2,617 sold a day (prices from 5 days ago)")
    # your own scan of today beats them; an older one doesn't
    L.execute(f"local ns = ...; ns.SetLive({TIN}, 90, time() - 7200, 5)", ns)
    assert ns.SayPriceText(TIN, LINK) == LINK + ": the cheapest at the auction house was 90c, seen 2h ago"
    L.execute(f"local ns = ...; ns.SetLive({TIN}, 90, time() - 3 * 86400, 5)", ns)
    assert "in this region" in ns.SayPriceText(TIN, LINK)


def test_a_version_is_said_at_its_own_price():
    L, ns = _boot()
    L.execute(f"local ns = ...; ns.priceVars = {{ [{TIN}] = '12745=42000' }}", ns)
    bear = "|cff1eff00|Hitem:2771::::::::17:1491:::1:12745|h[Tin Ore of the Bear]|h|r"
    assert ns.SayPriceText(TIN, bear) == bear + " goes for about 4g 20s at the auction house"
    assert "all versions of it together" in ns.SayPriceText(TIN, LINK)


def test_no_price_a_fight_or_a_secret_link_put_nothing_in_chat():
    L, ns = _boot()
    assert ns.SayPrice(999999, None) is False
    L.execute("MOCK.combat = true")
    assert ns.SayPrice(TIN, LINK) is False
    L.execute("MOCK.combat = false; MOCK.isSecret = issecretvalue; issecretvalue = function(v) return v == 'secret' end")
    assert "secret" not in ns.SayPriceText(TIN, "secret")
    assert _opened(L) == [] and len(L.globals().MOCK.said) == 0


def test_the_button_shows_only_under_a_clicked_links_window():
    L, ns = _boot()
    L.execute("GameTooltip = CreateFrame('GameTooltip', 'GameTooltip', UIParent); ItemRefTooltip = CreateFrame('GameTooltip', 'ItemRefTooltip', UIParent)")
    g = L.globals()
    L.execute(f"MOCK.tooltipPostCalls[Enum.TooltipDataType.Item](GameTooltip, {{ id = {TIN}, hyperlink = '{LINK}' }})")
    assert ns.sayPriceButton is None
    show = lambda i: L.execute(f"MOCK.tooltipPostCalls[Enum.TooltipDataType.Item](ItemRefTooltip, {{ id = {i}, hyperlink = '{LINK}' }})")
    show(TIN)
    b = ns.sayPriceButton
    assert b.IsShown(b)
    L.execute("local ns = ...; ns.sayPriceButton:GetScript('OnClick')(ns.sayPriceButton)", ns)
    assert len(_opened(L)) == 1 and _opened(L)[0].startswith(LINK)
    show(999999)                                            # an item with no price
    assert not b.IsShown(b)
    show(TIN)
    L.execute("for _, h in ipairs(ItemRefTooltip._hooks.OnTooltipCleared) do h(ItemRefTooltip) end")   # a spell or quest link next
    assert not b.IsShown(b) and g.MOCK.said is not None


def test_the_gold_page_asks_for_an_item():
    L, ns = _boot()
    row = next(d for d in ns.GoldItems().values() if d.title == "Say a price in chat")
    L.execute("local ns = ...; ns.Prompt = function(t, d, fn) MOCK.ask = fn end", ns)
    row.onClick()
    L.globals().MOCK.ask(LINK)
    assert _opened(L)[0].startswith(LINK)


def test_goldfang_never_sends_a_chat_message():
    for f in Path("addon").rglob("*.lua"):
        assert not re.search(r"\bSendChatMessage\b", f.read_text(encoding="utf-8")), f.name
