"""Goldfang's auction tracker: in game (Lua via lupa) and in the pipeline (ingest + valuation)."""
import time

from wowgold import analytics as A
from wowgold import ingest
from tests.test_addon_lua import load_addon
from tests.test_analytics import BAR, ORE, T0, con  # noqa: F401  (pytest fixtures)

DATA = """
local _, ns = ...
ns.data = { generated = os.time(), names = {}, items = { [3478] = { p = 175 }, [2771] = { p = 200 } },
  plan = { crafts = {}, flags = {}, alts = {}, deposit = { rate = 0.2, source = "estimate", duration = 2 } } }
"""

SETUP = """
MOCK.bags = { [3478] = 77, [2771] = 29 }
C_Container = {
  GetContainerNumSlots = function(bag) return bag == 0 and 2 or 0 end,
  GetContainerItemInfo = function(bag, slot)
    local id = ({ 3478, 2771 })[slot]
    local n = MOCK.bags[id] or 0
    if n > 0 then return { itemID = id, stackCount = n } end
  end,
}
MOCK.owned = {}
C_AuctionHouse = {
  GetNumOwnedAuctions = function() return #MOCK.owned end,
  GetOwnedAuctionInfo = function(i) return MOCK.owned[i] end,
}
Enum.PlayerInteractionType.Auctioneer = 21
Enum.PlayerInteractionType.MailInfo = 17
Enum.AuctionStatus = { Active = 0, Sold = 1 }
Enum.AuctionHouseNotification = { AuctionSold = 4, AuctionExpired = 5 }
"""


def test_tracker_follows_post_sale_and_mailbox():
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    auctions = lambda: {int(k): dict(v) for k, v in L.globals().GoldfangDB.auctions["Tarn Ember - CAMWOW US1 Realm 5 PvE"].items()}

    # open the AH, post the stones: the bag update arrives before the created event
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    L.execute("MOCK.bags[3478] = 0; MOCK.fire('BAG_UPDATE_DELAYED'); MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 501)")
    a = auctions()[501]
    assert (a["item"], a["qty"], a["status"]) == (3478, 77, "active") and a["expires"] - a["posted"] == 24 * 3600

    # then the ore; the full list from the AH later shows the stones sold
    L.execute("MOCK.bags[2771] = 0; MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 502)")
    assert auctions()[502]["item"] == 2771
    L.execute("""MOCK.owned = { { auctionID = 501, itemKey = { itemID = 3478 }, quantity = 77, status = 1, buyoutAmount = 175 },
                                { auctionID = 502, itemKey = { itemID = 2771 }, quantity = 29, status = 0, timeLeftSeconds = 3600 } }
                 MOCK.fire('OWNED_AUCTIONS_UPDATED')""")
    # all 77 sold: the sold part lives under -501 (with the posted quantity), the listing entry is gone
    assert 501 not in auctions() and auctions()[-501]["status"] == "sold" and auctions()[-501]["pq"] == 77
    assert auctions()[502]["status"] == "active"
    n, value = ns.AuctionTotals()
    assert n == 2 and value == 77 * 175 + 29 * 200

    # the ore expires; opening the mail clears it, but the sale's gold may not have arrived yet
    L.execute("MOCK.fire('AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION', 5, '', 502)")
    assert auctions()[502]["status"] == "mail"
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 17)")
    assert set(auctions()) == {-501}
    L.execute("MOCK.now = MOCK.now + 3600; MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 17)")
    assert auctions() == {}


def test_two_quick_posts_are_not_guessed():
    L, ns = load_addon(DATA, setup=SETUP + "\nC_Timer.After = function(_, fn) MOCK.timer = fn end")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)
                 MOCK.bags[3478] = 0; MOCK.bags[2771] = 0
                 MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 1); MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 2); MOCK.timer()""")
    db = L.globals().GoldfangDB.auctions
    assert db is None or len(list(db["Tarn Ember - CAMWOW US1 Realm 5 PvE"].keys())) == 0


SV = """
GoldfangDB = {
  ["auctions"] = {
    ["Tarn Ember - CAMWOW US1 Realm 5 PvE"] = {
      [501] = { ["item"] = %(bar)d, ["qty"] = 10, ["status"] = "active", ["expires"] = %(future)d, ["t"] = 1 },
      [502] = { ["item"] = %(ore)d, ["qty"] = 5, ["status"] = "sold", ["t"] = 1 },
    },
  },
}
"""


def test_pipeline_values_tracked_auctions_instead_of_syndicators(con, tmp_path):  # noqa: F811
    con.execute("INSERT INTO gold_observations VALUES ('Tarn Ember', 'datastore', ?, 0)", (T0,))
    con.executemany("INSERT INTO inventory_snapshots VALUES ('Tarn Ember', ?, ?, ?, ?)",
                    [(T0, "bags", ORE, 2), (T0, "auctions", BAR, 99)])   # Syndicator's stale auction list
    f = tmp_path / "Goldfang.lua"
    f.write_text(SV % {"bar": BAR, "ore": ORE, "future": int(time.time()) + 3600}, encoding="utf-8")
    assert ingest.ingest_ledgerwright(con, f)["auctions"] == 2
    inv = A.inventory_value(con)
    got = {(r.location, int(r.item_id)): int(r.quantity) for r in inv.itertuples()}
    assert got == {("bags", ORE): 2, ("auctions", BAR): 10, ("auction sold", ORE): 5}
    # a re-ingest replaces the character's list rather than adding to it
    f.write_text(SV.replace("[502]", "-- [502]") % {"bar": BAR, "ore": ORE, "future": int(time.time()) + 3600}, encoding="utf-8")
    ingest.ingest_ledgerwright(con, f)
    assert con.execute("SELECT COUNT(*) FROM addon_auctions").fetchone()[0] == 1


def test_partly_sold_listing_keeps_both_parts():
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)
                 MOCK.bags[3478] = 0; MOCK.fire('AUCTION_HOUSE_AUCTION_CREATED', 600)
                 MOCK.owned = { { auctionID = 600, itemKey = { itemID = 3478 }, quantity = 37, status = 0, timeLeftSeconds = 3600 },
                                { auctionID = 600, itemKey = { itemID = 3478 }, quantity = 40, status = 1 } }
                 MOCK.fire('OWNED_AUCTIONS_UPDATED')""")
    a = {int(k): dict(v) for k, v in L.globals().GoldfangDB.auctions["Tarn Ember - CAMWOW US1 Realm 5 PvE"].items()}
    assert (a[600]["qty"], a[600]["status"], a[600]["pq"]) == (37, "active", 77)
    assert (a[-600]["qty"], a[-600]["status"]) == (40, "sold")
    assert ns.Listed(3478) == 37


def test_mail_counts_from_goldfangs_mailbox_record_not_the_inventory_addons(con):  # noqa: F811
    """2026-12-14, the owner: the inventory addon's mail record for his bank listed 210 Coarse Stone after he'd opened
    its empty mailbox and logged out; "we should still count mailbox, but figure out a way for it to be correct\""""
    now = time.time()
    db = {"mailbox": {
        "Bank Ember": {"t": now - 3600, "items": {}, "sent": [{"t": now - 7200, "items": {ORE: 210}},   # before: taken
                                                            {"t": now - 60, "items": {BAR: 5}}]},       # since: on its way
        "Old Ember": {"t": now - 3600, "sent": [{"t": now - 40 * 86400, "items": {ORE: 3}}]}}}           # a month old: gone
    mb = A.goldfang_mailboxes(db, now)
    assert mb == {"Bank Ember": {BAR: 5}, "Old Ember": {}}
    con.executemany("INSERT INTO inventory_snapshots VALUES (?, ?, ?, ?, ?)",
                    [("Bank Ember", T0, "mail", ORE, 210), ("Bank Ember", T0, "bags", BAR, 1),
                     ("Tarn Ember", T0, "mail", ORE, 4)])                     # (no record of Goldfang's: as it was)
    inv = A.inventory_value(con, mailboxes=mb)
    got = {(r.character, r.location, int(r.item_id)): int(r.quantity) for r in inv.itertuples()}
    assert got == {("Bank Ember", "bags", BAR): 1, ("Bank Ember", "mail", BAR): 5, ("Tarn Ember", "mail", ORE): 4}


def test_bags_arent_counted_on_every_change_after_leaving_the_auction_house():
    L, ns = load_addon(DATA, setup=SETUP + """
      MOCK.counted = 0
      local slots = C_Container.GetContainerNumSlots
      C_Container.GetContainerNumSlots = function(bag) MOCK.counted = MOCK.counted + 1; return slots(bag) end""")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")

    def bag_change():
        L.execute("MOCK.counted = 0; MOCK.fire('BAG_UPDATE_DELAYED')")
        return L.eval("MOCK.counted")

    never = bag_change()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21)")
    assert bag_change() > never
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21)")
    assert bag_change() == never
