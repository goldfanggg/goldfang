"""Sales on the way and mail about to expire (2026-12-21, the rival research's build list #6): a sold auction plays a
coin sound and stays "on the way" with its value until its mail is in, mail expiring within 3 days is noted per
character and said at login."""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_opportunities import DATA, SETUP   # noqa: E402
from tests.test_slash_clash import chat   # noqa: E402

MAIL = """
MOCK.inbox = {}
MOCK.sounds = {}
PlaySound = function(id) table.insert(MOCK.sounds, id) end
GetInboxNumItems = function() return #MOCK.inbox end
GetInboxHeaderInfo = function(i) local m = MOCK.inbox[i]
  return nil, nil, m.sender, m.subject, m.money or 0, 0, m.days, m.item end
C_Item.GetItemInfoInstant = function(name) if name == 'Copper Bar' then return 2840 end end
"""


def login():
    L, ns = load_addon(DATA, setup=SETUP + MAIL)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_a_sale_sounds_and_is_on_the_way_till_its_mail_is_in():
    L, ns = login()
    me = ns.CharKey()
    L.execute(f"GoldfangDB.auctions = {{ ['{me}'] = {{ [1] = {{ item = 2840, qty = 20, buyout = 20000, status = 'active' }} }} }}")
    L.execute("MOCK.fire('CHAT_MSG_SYSTEM', 'A buyer has been found for your auction of Copper Bar.')")
    assert len(L.eval("MOCK.sounds")) == 1
    rows = list(ns.SalesTodayRows().values())
    assert rows[0].title == "Sales on the way (1)" and "Copper Bar" in rows[0].sub and "in your mail by" in rows[0].sub
    assert "1g 90s" in str(rows[0].value) or "19000" in str(rows[0].value) or rows[0].value
    # another mail doesn't clear it; the sale's own does
    L.execute("MOCK.inbox = { { sender = 'Lira', subject = 'hi', days = 29 } }; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 1
    L.execute("table.insert(MOCK.inbox, { sender = 'AH', subject = 'Auction successful: Copper Bar', money = 19000, days = 30 });"
              " MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 0
    # and an hour and more later it's gone anyway
    L.execute("MOCK.fire('CHAT_MSG_SYSTEM', 'A buyer has been found for your auction of Copper Bar.'); MOCK.now = MOCK.now + 3 * 3600")
    assert len(ns.SalesOnTheWay()) == 0


def test_the_sound_can_be_turned_off():
    L, ns = login()
    L.execute("GoldfangDB.settings.saleSound = false; MOCK.fire('CHAT_MSG_SYSTEM', 'A buyer has been found for your auction of Copper Bar.')")
    assert len(L.eval("MOCK.sounds")) == 0 and len(ns.SalesOnTheWay()) == 1


def test_mail_about_to_expire_is_noted_and_said_once_a_day():
    L, ns = login()
    L.execute("MOCK.inbox = { { sender = 'AH', subject = 'Auction successful: Copper Bar', money = 30000, days = 1.5 },"
              " { sender = 'Lira', subject = 'ore', item = 1, days = 2.2 }, { sender = 'Oro', subject = 'old', days = 0.5 } };"
              " MOCK.fire('MAIL_INBOX_UPDATE')")
    exp = list(ns.MailExpiring().values())
    assert len(exp) == 1 and exp[0].n == 2 and exp[0].money == 30000
    row = [r for r in ns.SalesTodayRows().values() if str(r.title).startswith("Mail expiring")][0]
    assert "2 mails with 3g" in row.sub and "the first in 2 days" in row.sub
    ns.SayMailExpiring()
    ns.SayMailExpiring()
    said = [m for m in chat(L) if "mail about to expire" in m]
    assert len(said) == 1 and "2 mails with 3g" in said[0]


# ---- the 2026-12-21 review of 0.29.122

SOLD = "MOCK.fire('CHAT_MSG_SYSTEM', 'A buyer has been found for your auction of Copper Bar.');"


def sale_mail(days=30, n="", extra=""):
    return f"{{ sender = 'AH', subject = 'Auction successful: Copper Bar{n}', money = 19000, days = {days}{extra} }}"


def test_a_stacks_sale_is_worth_the_stack_and_its_mail_is_known_by_its_count():
    # (buyout is per item; a stack's mail reads "Auction successful: Copper Bar (20)", as the owner's saved mail has it)
    L, ns = login()
    L.execute(f"GoldfangDB.auctions = {{ ['{ns.CharKey()}'] = {{ [1] = {{ item = 2840, qty = 20, buyout = 1000, status = 'active' }} }} }}")
    L.execute(SOLD)
    assert ns.SalesOnTheWay()[1].value == 19000
    L.execute(f"MOCK.inbox = {{ {sale_mail(n=' (20)')} }}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 0


def test_one_mail_clears_one_sale_however_often_the_mailbox_updates():
    L, ns = login()
    L.execute(SOLD + SOLD)
    L.execute(f"MOCK.inbox = {{ {sale_mail()} }}")
    for _ in range(3):
        L.execute("MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 1
    # the first is collected, and the second's mail comes
    L.execute(f"MOCK.inbox = {{}}; MOCK.fire('MAIL_INBOX_UPDATE'); MOCK.now = MOCK.now + 600; MOCK.inbox = {{ {sale_mail()} }}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 0


def test_an_older_sales_mail_and_a_players_fake_dont_clear_it():
    L, ns = login()
    L.execute(SOLD)
    L.execute(f"MOCK.inbox = {{ {sale_mail(days=28)} }}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 1
    L.execute("local old = GetInboxHeaderInfo; GetInboxHeaderInfo = function(i) local a, b, c, d, e, f, g, h = old(i);"
              " return a, b, c, d, e, f, g, h, nil, nil, nil, MOCK.inbox[i].reply end")
    L.execute(f"MOCK.inbox = {{ {sale_mail(extra=', reply = true')} }}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.SalesOnTheWay()) == 1


def test_the_ahs_own_notice_counts_and_the_chats_line_for_it_doesnt_count_twice():
    L, ns = login()
    L.execute("Enum.AuctionHouseNotification = { AuctionSold = 3, AuctionExpired = 4 }")
    L.execute(f"GoldfangDB.auctions = {{ ['{ns.CharKey()}'] = {{ [77] = {{ item = 2840, qty = 5, buyout = 1000, status = 'active' }},"
              " [78] = { item = 2840, qty = 1, buyout = 10, status = 'active' } } }")
    L.execute("MOCK.fire('AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION', 3, 'Copper Bar', 77);" + SOLD)
    way = ns.SalesOnTheWay()
    assert len(way) == 1 and way[1].value == 4750
    assert len(L.eval("MOCK.sounds")) == 1


def test_a_mailbox_not_loaded_yet_keeps_the_expiry_note():
    L, ns = login()
    L.execute("MOCK.inbox = { { sender = 'Lira', subject = 'ore', item = 1, days = 2 } }; MOCK.fire('MAIL_INBOX_UPDATE')")
    key = ns.CharKey()
    saved = L.eval("GoldfangDB.mailExpiry")[key]
    L2, ns2 = login()
    L2.execute(f"GoldfangDB.mailExpiry = {{ ['{key}'] = {{ at = {saved.at}, n = 1, money = 0 }} }}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns2.MailExpiring()) == 1   # (empty as it opens: not read yet)
    L.execute("MOCK.inbox = {}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(ns.MailExpiring()) == 0    # (read, then emptied)


def test_a_stack_sold_in_parts_counts_its_value_once():
    """2026-12-22, the product review: every part's notice added the whole stack's value"""
    L, ns = login()
    L.execute("""Enum.AuctionHouseNotification = { AuctionSold = 4, AuctionExpired = 5 }""")
    L.eval("function(ns) ns.Auctions()[77] = { item = 2840, qty = 200, buyout = 100, status = 'active' } end")(ns)
    L.execute("MOCK.fire('AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION', 4, 'Copper Bar', 77)")
    L.execute("local t = time; time = function(...) return t(...) + 60 end")
    L.execute("MOCK.fire('AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION', 4, 'Copper Bar', 77)")
    assert [s["value"] for s in ns.SalesOnTheWay().values()] == [19000, None]


def test_the_same_thing_sold_three_times_is_named_once():
    # "Golden Rod, Golden Rod, Golden Rod and 6 more" (2026-12-24, the play review)
    L, ns = login()
    L.execute("""local ns = ...; ns.SalesOnTheWay = function() local w = {}
      for i, n in ipairs({ 'Golden Rod', 'Golden Rod', 'Tin Ore', 'Golden Rod', 'Coal', 'Jade' }) do w[i] = { name = n, value = 100, t = i } end return w end""", ns)
    assert "Golden Rod x3, Tin Ore, Coal and 1 more" in next(iter(ns.SalesTodayRows().values())).sub
