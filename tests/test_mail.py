"""Mail.lua (2026-11-15: TSM's Mailing in Goldfang): collect and send at the mailbox, one mail per click."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import strip

DATA = """
local _, ns = ...
ns.data = { generated = 1794500000 - 3600, names = { [2772] = "Iron Ore", [2840] = "Copper Bar" }, items = {},
  plan = { altPlans = { ["Bank Ember"] = { level = 1, gold = 50000, todo = {
      { kind = "mail", title = "Mail Iron Ore x20 to Tarn Ember", sub = "For Blacksmithing", item = 2772, qty = 20, to = "Tarn Ember" },
      { kind = "gold", title = "Mail 2g to Tarn Ember", sub = "toward the mount", to = "Tarn Ember", value = 20000 } } } } } }
"""

SETUP = """
MOCK.timers = {}
C_Timer.After = function(_, fn) table.insert(MOCK.timers, fn) end   -- later, as in game
MOCK.calls = {}
local function log(...) table.insert(MOCK.calls, table.concat({ ... }, " ")) end
MOCK.inbox = {
  { subject = "Auction successful: Tin Ore", sender = "Auction House", money = 4500 },
  { subject = "Auction expired: Copper Bar", sender = "Auction House", items = 1 },
  { subject = "COD from a stranger", sender = "Somebody", cod = 100, items = 1 },
}
GetInboxNumItems = function() return #MOCK.inbox end
GetInboxHeaderInfo = function(i) local m = MOCK.inbox[i]
  return nil, nil, m.sender, m.subject, m.money or 0, m.cod or 0, 29, m.items, nil, nil, nil, m.sender ~= "Auction House" end
GetInboxItem = function(i, a) local m = MOCK.inbox[i]; if m.items and a <= m.items then return "x" end end
TakeInboxMoney = function(i) log("money", i) end
TakeInboxItem = function(i, a) log("item", i, a) end
ClearSendMail = function() log("clear") end
ClickSendMailItemButton = function() log("attach") end
SetSendMailMoney = function(c) log("money=" .. c) end
SetSendMailCOD = function() end
SendMail = function(to, subject) log("send", to, subject) end
C_Container.PickupContainerItem = function(b, s) log("pickup", b, s) end
UnitName = function() return "Bank", "Ember" end
CHARACTERNAME_SURNAME_SEPARATOR = " "
"""


def boot():
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.money = 60000; MOCK.counts[2772] = 25; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)")
    return L, ns


def calls(L):
    return list(L.execute("return MOCK.calls").values())


def action(L):
    return strip(L.execute("return GoldfangMailFrame.actionText"))


def test_collects_one_mail_per_click_gold_first_and_leaves_cod_mail():
    L, ns = boot()
    assert action(L) == "Take 45s 00c: Auction successful: Tin Ore"
    ns.MailClick()
    assert calls(L) == ["money 1"]
    L.execute("table.remove(MOCK.inbox, 1); MOCK.fire('MAIL_INBOX_UPDATE')")
    assert action(L).startswith("Take the items: Auction expired: Copper Bar")
    ns.MailClick()
    assert calls(L)[-1] == "item 1 1"
    L.execute("table.remove(MOCK.inbox, 1); MOCK.fire('MAIL_INBOX_UPDATE')")
    assert "COD" not in action(L)                                   # cash on delivery: left for you


def test_sends_the_plans_errands_to_the_full_name():
    L, ns = boot()
    L.execute("MOCK.inbox = {}; MOCK.fire('MAIL_INBOX_UPDATE')")
    assert action(L) == "Mail Iron Ore x25 to Tarn Ember"            # whole stacks: 25 for the 20 needed
    ns.MailClick()
    assert calls(L)[-5:] == ["clear", "pickup 0 1", "attach", "money=0", "send Tarn Ember Iron Ore x25"]
    # a failure says so and keeps the full name (no first-name guess: first names repeat now there are surnames)
    L.execute("MOCK.fire('MAIL_FAILED')")
    assert strip(L.execute("return GoldfangMailFrame.noteText")) == "Not sent to Tarn Ember."
    ns.MailClick()
    assert calls(L)[-1] == "send Tarn Ember Iron Ore x25"
    L.execute("MOCK.fire('MAIL_SEND_SUCCESS')")
    # done: the gold is next, keeping the postage
    assert action(L) == "Mail 2g 00s 00c to Tarn Ember"
    ns.MailClick()
    assert "money=20000" in calls(L) and calls(L)[-1].startswith("send Tarn Ember Gold:")


def test_a_mail_that_moved_or_is_cod_is_never_taken():
    # 2026-11-15 review: after a take the list can be a mail behind; a raw take of a COD mail would pay it
    L, ns = boot()
    L.execute("MOCK.inbox[1] = { subject = 'COD from a stranger', sender = 'Somebody', cod = 100, items = 1 }")
    ns.MailClick()                                    # the list still says "Auction successful" at index 1
    assert "money 1" not in calls(L) and not any(c.startswith("item") for c in calls(L))


def test_mail_panel_can_be_turned_off():
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); GoldfangDB.settings.mailPanel = false")
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)")
    assert L.execute("return GoldfangMailFrame") is None


def test_a_send_with_no_answer_does_not_stay_stuck():
    L, ns = boot()
    L.execute("MOCK.inbox = {}; MOCK.fire('MAIL_INBOX_UPDATE')")
    ns.MailClick()
    assert action(L) == "Sending..."
    L.execute("for _, fn in ipairs(MOCK.timers) do fn() end")     # 10 s later, no event came
    assert action(L) == "Mail Iron Ore x25 to Tarn Ember"
    assert "No answer" in strip(L.execute("return GoldfangMailFrame.noteText"))


TAKE = """
TakeInboxMoney = function(i) table.insert(MOCK.calls, 'money ' .. i); local m = MOCK.inbox[i]
  m.money = 0; if not m.items then table.remove(MOCK.inbox, i) end end
AutoLootMailItem = function(i) table.insert(MOCK.calls, 'loot ' .. i); table.remove(MOCK.inbox, i) end
"""


def test_take_all_gold_takes_only_money_and_take_everything_the_rest():
    # 2026-11-15: "a take all or take just gold option"
    L, ns = load_addon(DATA, setup=SETUP + TAKE)
    L.execute("""MOCK.inbox = {
        { subject = 'Auction successful: Tin Ore', sender = 'Auction House', money = 4500 },
        { subject = 'Auction expired: Copper Bar', sender = 'Auction House', items = 1 },
        { subject = 'COD from a stranger', sender = 'Somebody', cod = 100, items = 1 },
        { subject = 'Auction successful: Iron Ore', sender = 'Auction House', money = 9000 } }
      MOCK.money = 60000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)""")
    ns.MailTakeAll("gold")
    for _ in range(5):
        L.execute("MOCK.fire('MAIL_INBOX_UPDATE')")
    assert calls(L) == ["money 1", "money 3"]                       # the two sales; items and the COD left
    assert strip(L.execute("return GoldfangMailFrame.noteText")) == "Took 2 mails (1g 35s 00c)."
    ns.MailTakeAll("all")
    for _ in range(5):
        L.execute("MOCK.fire('MAIL_INBOX_UPDATE')")
    assert calls(L)[2:] == ["loot 1"]                                 # the expired Copper Bar; never the COD
    assert [m.subject for m in L.execute("return MOCK.inbox").values()] == ["COD from a stranger"]


def test_take_all_stops_on_full_bags_or_a_second_click():
    L, ns = load_addon(DATA, setup=SETUP + TAKE + "ERR_INV_FULL = 'Inventory is full.'")
    L.execute("""MOCK.inbox = { { subject = 'a', sender = 'x', items = 1 }, { subject = 'b', sender = 'x', items = 1 } }
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)""")
    ns.MailTakeAll("all")
    L.execute("MOCK.fire('UI_ERROR_MESSAGE', 0, 'Inventory is full.')")
    assert "your bags are full" in strip(L.execute("return GoldfangMailFrame.noteText"))
    n = len(calls(L))
    L.execute("MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(calls(L)) == n                                         # stopped: nothing more taken


AH_DATA = """
local _, ns = ...
ns.data = { generated = 1794500000 - 3600, names = { [2772] = "Iron Ore", [2840] = "Copper Bar", [4306] = "Silk Cloth",
    [159] = "Refreshing Spring Water", [5087] = "Plainstrider Beak", [2589] = "Linen Cloth" },
  items = { [2840] = { p = 500, v = 10 }, [4306] = { p = 300, v = 37 }, [159] = { p = 50, v = 1, ns = 1 },
            [2589] = { p = 10, v = 13 }, [2772] = { p = 800, v = 50 } },
  plan = { crafts = { { reagents = { { item = 2772, qty = 4 } } } } } }
"""


def test_whats_for_the_ah_is_mailed_to_your_bank_character_in_one_mail():
    # 2026-11-25 in game, the owner: "Can also suggest mailing anything for the ah to the bank alt?"
    L, ns = load_addon(AH_DATA, setup=SETUP)
    L.execute("""MOCK.money = 60000
      MOCK.counts[2840], MOCK.counts[4306], MOCK.counts[159], MOCK.counts[2589], MOCK.counts[2772] = 10, 20, 5, 20, 8
      MOCK.counts[5087] = 3                                    -- (a quest item: no price, not mailed)
      MOCK.quality = { [2840] = 1, [4306] = 1, [159] = 1, [2589] = 1, [2772] = 1, [5087] = 1 }
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.roles = { ['Vault Ember'] = 'bank' }
      MOCK.inbox = {}
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)""")
    stacks, net = ns.ForTheAH()
    got = sorted(int(s.item) for s in stacks.values())
    # Copper Bar and Silk: the AH nets more than a vendor; not the water (you use it), the Linen (a vendor pays more),
    # the Iron Ore (the plan crafts with it), the beaks (no price)
    assert got == [2840, 4306]
    assert action(L) == "Mail 2 AH items to Vault Ember (~1g 04s 50c)"   # 10 x 475 + 20 x 285
    ns.MailClick()
    assert calls(L)[-6:] == ["clear", "pickup 0 2", "attach", "pickup 0 4", "attach", "money=0"] or \
        calls(L)[-1].startswith("send Vault Ember For the AH: 2 items")
    assert calls(L)[-1] == "send Vault Ember For the AH: 2 items"
    # you are the bank character: nothing to mail yourself
    L.execute("GoldfangDB.roles = { ['Bank Ember'] = 'bank' }")
    assert ns.BankCharacter() is None


def test_what_your_own_profession_climb_uses_isnt_mailed_to_the_bank():
    """2026-12-14, the owner: "my warrior just auto-mailed my coarse stone to my bank and my bank is saying to send my
    stone back": the Coarse Stone (here Silk Cloth) a climb step uses, and the ore (here Copper Bar's) its mats are
    made from, stay"""
    L, ns = load_addon(AH_DATA, setup=SETUP)
    L.execute("""MOCK.money = 60000
      MOCK.counts[2840], MOCK.counts[4306] = 10, 20
      MOCK.quality = { [2840] = 1, [4306] = 1 }
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.roles = { ['Vault Ember'] = 'bank' }""")
    me = ns.PlayerName()
    L.eval("""function(ns, me) ns.data.plan.profPlans = { [me] = { Blacksmithing = { from = 75, milestones = { { skill = 150,
        steps = { { item = 3478, n = 25, reagents = { { item = 4306, qty = 2 } } } },
        mats = { { item = 9999, qty = 5, own = { recipes = { { item = 9999, inputs = { { item = 2840, qty = 1 } } } } } } } } } } } } end""")(ns, me)
    L.execute("MOCK.inbox = {}; MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)")
    stacks, _ = ns.ForTheAH()
    assert len(list(stacks.values())) == 0


def test_a_send_on_the_inbox_switches_to_the_send_mail_tab_first():
    # 2026-11-29, the owner: "is it possible to swap to the correct tab when I press mail?" (it said "open the Send
    # Mail tab of the mailbox, then click again")
    L, ns = boot()
    L.execute("""MOCK.inbox = {}; MOCK.fire('MAIL_INBOX_UPDATE')
      SendMailFrame = { shown = false, IsShown = function(self) return self.shown end }
      MailFrameTab2 = { Click = function() table.insert(MOCK.calls, 'tab 2'); SendMailFrame.shown = true end }""")
    ns.MailClick()
    assert calls(L)[0] == "tab 2" and calls(L)[-1] == "send Tarn Ember Iron Ore x25"


def test_a_rows_click_does_that_one_whatever_is_above_it():
    # (2026-12-09, the owner: mail to collect above the gold and the AH items to send, with no bag space or near a
    # bank: a row's click does that row, one mailbox action, as the big button would)
    L, ns = boot()
    L.execute("""local real = GoldfangMailFrame.rows.Set
      GoldfangMailFrame.rows.Set = function(self, items) MOCK.mailRows = items; return real(self, items) end""")
    ns.RefreshMail()
    rows = lambda: [dict(r) for r in L.execute("return MOCK.mailRows").values()]
    got = rows()
    gold = next(r for r in got if strip(r.get("title") or "") == "Gold to Tarn Ember")
    assert gold["click"] == "Click: send this one now."
    gold["onClick"]()
    assert calls(L)[-3:] == ["clear", "money=20000", "send Tarn Ember Gold: toward the mount"]   # the plan's 2g
    assert "money 1" not in calls(L) and not any(c.startswith("item") for c in calls(L))   # the mails above untouched
    L.execute("MOCK.fire('MAIL_SEND_SUCCESS')")
    # the items mail, below the gold mail: taken on its own
    items = next(r for r in rows() if strip(r.get("title") or "") == "Auction expired: Copper Bar")
    assert items["click"] == "Click: take this one now."
    items["onClick"]()
    assert calls(L)[-1] == "item 2 1"
    # COD mail has no click
    assert not any(strip(r.get("title") or "") == "COD from a stranger" and r.get("onClick") for r in rows())


def test_a_rows_click_on_a_mail_that_moved_takes_nothing():
    L, ns = boot()
    L.execute("""local real = GoldfangMailFrame.rows.Set
      GoldfangMailFrame.rows.Set = function(self, items) MOCK.mailRows = items; return real(self, items) end""")
    ns.RefreshMail()
    items = next(dict(r) for r in L.execute("return MOCK.mailRows").values()
                 if strip(dict(r).get("title") or "") == "Auction expired: Copper Bar")
    L.execute("table.remove(MOCK.inbox, 1)")          # the gold mail taken elsewhere: the items mail is now 1st
    items["onClick"]()
    assert not any(c.startswith("item") for c in calls(L))


def test_goldfang_keeps_each_mailbox_as_opened_and_what_was_sent_since():
    """2026-12-14, the owner: count the mailbox, correctly (the inventory addon's record never took out what's collected)"""
    L, ns = boot()
    L.execute("""GetInboxItem = function(i, a)
        if i == 1 and a == 1 then return 'Copper Bar', 2840, nil, 10 end
        if i == 2 and a == 1 then return 'Coarse Stone', 2836, nil, 20 end end
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo); MOCK.fire('MAIL_INBOX_UPDATE')""")
    me = ns.PlayerName()
    b = L.eval("GoldfangDB.mailbox")[me]
    assert dict(b["items"]) == {2840: 10, 2836: 20} and b["t"]
    # mail to an alt: noted as on its way to it, by whatever sends it
    L.execute("""GetSendMailItem = function(a) if a == 1 then return 'Tin Ore', 2771, nil, 15 end end""")
    L.execute("SendMail('Vault Ember-Realm', 'x', '')")
    sent = L.eval("GoldfangDB.mailbox")["Vault Ember"].sent
    assert [dict(x["items"]) for x in sent.values()] == [{2771: 15}]
    # the alt opens its mailbox: what's there now, the sent list cleared
    L.execute("UnitName = function() return 'Vault', 'Ember' end; GetInboxNumItems = function() return 0 end; MOCK.fire('MAIL_INBOX_UPDATE')")
    v = L.eval("GoldfangDB.mailbox")["Vault Ember"]
    assert v["sent"] is None and dict(v["items"]) == {}


def test_take_all_gold_takes_every_one_of_many_alike_and_passes_over_one_that_wont_come_out():
    # 2026-12-15 in game, the owner: "Take all gold doesn't take all gold": five "Auction successful: Golden Rod" at the
    # same price were one mail to the run, tried twice, and the other three left
    L, ns = load_addon(DATA, setup=SETUP + TAKE)
    L.execute("""MOCK.inbox = {}
      for i = 1, 5 do table.insert(MOCK.inbox, { subject = 'Auction successful: Golden Rod', sender = 'Horde Auction House', money = 2664 }) end
      table.insert(MOCK.inbox, { subject = 'Auction successful: Big Bronze Knife', sender = 'Horde Auction House', money = 3330 })
      table.insert(MOCK.inbox, { subject = 'Auction successful: Big Bronze Knife', sender = 'Horde Auction House', money = 3330 })
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', Enum.PlayerInteractionType.MailInfo)""")
    ns.MailTakeAll("gold")
    for _ in range(12):
        L.execute("MOCK.fire('PLAYER_MONEY')")                           # (the money first: not a failed try)
        L.execute("MOCK.fire('MAIL_INBOX_UPDATE')")
    assert len(list(L.execute("return MOCK.inbox").values())) == 0
    assert strip(L.execute("return GoldfangMailFrame.noteText")) == "Took 7 mails (1g 99s 80c)."
    # one that won't come out: tried twice, then passed over, the rest taken
    L.execute("""TakeInboxMoney = function(i) table.insert(MOCK.calls, 'money ' .. i); local m = MOCK.inbox[i]
        if m.stuck then return end
        m.money = 0; if not m.items then table.remove(MOCK.inbox, i) end end
      MOCK.calls = {}
      MOCK.inbox = { { subject = 'Stuck', sender = 'x', money = 100, stuck = true }, { subject = 'Fine', sender = 'x', money = 200 } }""")
    ns.MailTakeAll("gold")
    for _ in range(8):
        L.execute("MOCK.fire('MAIL_INBOX_UPDATE')")
    assert calls(L) == ["money 1", "money 1", "money 2"]
    assert [m.subject for m in L.execute("return MOCK.inbox").values()] == ["Stuck"]
