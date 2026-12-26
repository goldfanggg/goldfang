"""Guards for addon lines a mutation run could break without any other test noticing."""
import pytest

from tests.test_accounting import boot as boot_accounting, purchases
from tests.test_addon_lua import load_addon
from tests.test_ah_panel import open_ah
from tests.test_mail import DATA as MAIL_DATA, SETUP as MAIL_SETUP, boot as boot_mail, calls as mail_calls

DAY = 86400


# ---------------------------------------------------------------- Core.lua

def _plain():
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_pruning_keeps_rows_and_sessions_newer_than_the_companions_copy():
    L, ns = _plain()
    now = 2_000_000_000
    old, newer = now - 60 * DAY, now - 50 * DAY     # both long past the keeping time
    db = L.eval(f"""{{ loot = {{ "{old};Tarn;x", "{newer};Tarn;x" }},
      sessions = {{ {{ start = {old}, stop = {old + 600}, char = "Tarn", fieldMoney = 5 }},
                    {{ start = {newer}, stop = {newer + 600}, char = "Tarn", fieldMoney = 5 }} }} }}""")
    L.eval(f"""function(ns) ns.data = ns.data or {{}}
      ns.data.copied = {{ chars = {{ Tarn = {{ l = {old}, s = {old} }} }} }} end""")(ns)
    ns.PruneCopied(db, now)
    assert list(db.loot.values()) == [f"{newer};Tarn;x"]
    assert [s.start for s in db.sessions.values()] == [newer]


def test_an_item_whose_posts_expire_isnt_valued():
    L, ns = _plain()
    L.eval("""function(ns) ns.data = ns.data or {}; ns.data.items = { [9001] = { p = 1000, s = 5 },
      [9002] = { p = 1000, s = 5, xp = 1 } } end""")(ns)
    assert L.eval("function(ns) return (ns.AHWorth(9001)) end")(ns) > 0
    assert L.eval("function(ns) return (ns.AHWorth(9002)) end")(ns) is None


def test_another_characters_loot_isnt_counted_as_yours():
    L, ns = _plain()
    L.eval("function(ns) ns.LootValue = function() return 100 end end")(ns)
    log = L.eval("""{ { t = 500, c = "Tarn", items = { [9001] = 2 } }, { t = 600, c = "Lira", items = { [9001] = 7 } } }""")
    assert ns.LootEarned("Tarn", 0, None, log) == 200


# ---------------------------------------------------------------- Mail.lua

def test_a_mail_that_turned_cod_before_the_click_isnt_taken():
    L, ns = boot_mail()
    L.execute("MOCK.inbox[1].cod = 100")     # same sender and subject as listed
    ns.MailClick()
    assert not any(c.startswith(("money", "item")) for c in mail_calls(L))


def test_items_that_moved_in_the_bags_arent_mailed():
    L, ns = boot_mail()
    L.execute("MOCK.inbox = {}; MOCK.fire('MAIL_INBOX_UPDATE')")
    L.execute("C_Container.GetContainerItemInfo = function() return { itemID = 9999, stackCount = 25 } end")
    ns.MailClick()
    assert not any(c.startswith(("pickup", "send")) for c in mail_calls(L))


def test_a_gold_errand_leaves_what_it_says_to_keep():
    data = MAIL_DATA.replace("value = 20000", "value = 58000, keep = 10000")
    L, ns = load_addon(data, setup=MAIL_SETUP)
    L.execute("MOCK.money = 60000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.inbox = {}; MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)")
    ns.MailClick()
    assert f"money={60000 - 30 - 10000}" in mail_calls(L)


# ---------------------------------------------------------------- Vendor.lua

def test_soulbound_unsellable_and_planned_items_arent_offered_to_the_vendor():
    L, ns, *_ = open_ah()
    L.eval("""function(ns)
      for _, id in ipairs({ 9001, 9002, 10 }) do ns.data.items[id] = { p = 1000 }; MOCK.counts[id] = 1 end
      ns.data.items[9002].ns = true
      ns.VendorPrice = function() return 1500 end
    end""")(ns)
    offer = lambda s: ns.VendorReason(L.eval(s))
    assert offer("{ itemID = 9001, quality = 1 }") is not None          # (the control: the vendor pays more)
    assert offer("{ itemID = 9001, quality = 1, isBound = true }") is None
    assert offer("{ itemID = 9002, quality = 1 }") is None              # marked "ns"
    assert offer("{ itemID = 10, quality = 1 }") is None                # a planned craft uses it


# ---------------------------------------------------------------- AH.lua

def test_snipe_leaves_out_your_own_commodity_listings():
    L, ns, *_ = open_ah()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 100, quantity = 10, numOwnerItems = 10 },
      { unitPrice = 200, quantity = 5, numOwnerItems = 2 }, { unitPrice = 2000, quantity = 5, numOwnerItems = 0 } }""")
    deal = ns.SnipeDeal(L.eval("{ item = 2771, cap = 3, sell = 1000, dl = 0 }"), 100000)
    deal = deal[0] if isinstance(deal, tuple) else deal
    assert (deal.qty, deal.cost, deal.max) == (3, 600, 200)


def test_snipe_doesnt_spend_past_its_budget():
    L, ns, *_ = open_ah()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 100, quantity = 2, numOwnerItems = 0 },
      { unitPrice = 500, quantity = 5, numOwnerItems = 0 } }""")
    deal = L.eval("function(ns, b) return (ns.SnipeDeal({ item = 2771, cap = 2, sell = 1000, dl = 0 }, b)) end")
    assert deal(ns, 200).cost == 200
    for budget in (150, 99):                      # covers one unit, or none, of the two
        got = deal(ns, budget)
        assert got is None or got.cost <= budget


def test_a_reset_counts_the_ahs_cut():
    L, ns, *_ = open_ah()
    plan = L.eval("""function(ns, nxt)
      return ns.ResetPlan({ qty = 100 }, { { 100, 10 }, { nxt, 100 } }, nil, 100000) end""")
    assert plan(ns, 114).post == 113          # 7% over cost after the cut
    assert plan(ns, 109) is None              # 8% over before the cut, under 5% after it


def test_a_max_below_the_min_never_posts_below_the_min():
    L, ns, *_ = open_ah()
    L.eval("function(ns) ns.Floor = function() return 500 end; ns.PostRule = function() return { mx = 300 } end end")(ns)
    assert ns.AHPostPrice(2771, 1000) == 500


def test_nothing_is_posted_without_gold_for_the_deposit():
    L, ns, label, calls = open_ah()
    ns.AHClick()
    L.execute("""MOCK.ah[2771] = { { unitPrice = 300, quantity = 20, numOwnerItems = 0 } }
      MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2771)
      MOCK.money = 10""")
    ns.AHClick()
    assert not any(c.startswith("post") for c in calls())
    L.execute("MOCK.money = 100000")          # (the control: with the deposit, the same click posts)
    ns.AHClick()
    assert calls()[-1].startswith("post")


# ---------------------------------------------------------------- Accounting.lua

def test_a_bid_below_the_buyout_isnt_logged_as_a_purchase():
    L, ns = boot_accounting()
    L.execute("""MOCK.results = { { auctionID = 77, buyoutAmount = 25000, quantity = 1, itemKey = { itemID = 13287 } } }
      MOCK.fire('ITEM_SEARCH_RESULTS_UPDATED', { itemID = 13287 })
      MOCK.gametime = 100
      C_AuctionHouse.PlaceBid(77, 100)
      MOCK.gametime = 104
      for _, fn in ipairs(MOCK.timers) do fn() end""")
    assert purchases(L) == []
