"""Goldfang's UI (0.10): the main window's tabs and step rows, the AH and merchant panels' rows. The text views the
other tests read stay the same; these check what the rows show and what clicking a step does."""
import re

from tests.test_opportunities import boot, SNIPE_AH


def strip(s):
    return re.sub(r"\|c[0-9a-f]{8}|\|r|\|T.*?\|t", "", s or "")


def items(L):
    out = []
    for d in L.execute("return GoldfangCurrentItems()").values():
        out.append({k: (strip(v) if isinstance(v, str) else v) for k, v in d.items()})
    return out


def open_plan(L, ns):
    L.execute("SlashCmdList.GOLDFANG('')")
    assert L.execute("return GoldfangDetailsFrame:IsShown()")


def test_today_shows_numbered_step_rows_with_short_titles_and_the_why_on_hover():
    L, ns, calls = boot()
    open_plan(L, ns)
    rows = [d for d in items(L) if d.get("num")]
    titles = [d["title"] for d in rows]
    assert titles[0] == "Post on the AH" and rows[0]["sub"].startswith("Coarse Stone x10")
    assert rows[0]["value"].startswith("+") and rows[0]["item"] == 2836
    assert "Vendor instead" in titles and "Flip on the AH" in titles
    flip = next(d for d in rows if d["title"] == "Flip on the AH")
    assert flip["click"].startswith("Click at the auction house: opens the AH panel's Flip tab.")
    assert flip["click"].endswith("Right-click: skip this step for 24 h.")
    assert "deposits" in rows[0]["tip"]                                   # the full step, for the tooltip
    # the goal card isn't a row; the footer is
    assert sum("Prices from" in (d.get("text") or "") for d in items(L)) == 1   # once, not twice


def test_clicking_a_step_opens_the_right_ah_tab_only_at_the_ah():
    L, ns, calls = boot()
    open_plan(L, ns)
    flip = next(d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Flip on the AH")
    flip.onClick()                                                        # not at the AH: just a hint in chat
    assert "open the auction house first" in L.execute("return MOCK.chat[#MOCK.chat]")
    L.execute(SNIPE_AH)                                                   # now the auctioneer is open
    flip.onClick()
    assert L.execute("return GoldfangAHFrame.actionText").startswith("Get a price for Tin Ore x5")


def test_tabs_switch_the_rows():
    L, ns, calls = boot()
    open_plan(L, ns)
    ns.PlanTab("flips")
    heads = [d["header"] for d in items(L) if d.get("header")]
    assert heads == ["Did your flips pay?", "AH flips", "Vendor flips"]
    # (a table since 2026-12-10: item, qty, buy under, resells, a day, profit)
    table = next(d for d in items(L) if d.get("table"))["table"]
    assert [c.label for c in table.cols.values()] == ["Item", "Qty", "Buy under", "Resells", "A day", "Profit"]
    flip = next(r for r in table.rows.values() if r.cells[1] == "Tin Ore")
    assert flip.cells[2] == "5" and flip.cells[4] == "2s 90c" and strip(flip.cells[6]).startswith("+") and flip.item == 2771
    ns.PlanTab("crafting")                     # the shopping list lives with the crafting now (2026-11-15 layout)
    assert "Shopping list" in [d.get("header") for d in items(L)]
    ns.PlanTab("market")
    assert "Shopping list" not in [d.get("header") for d in items(L)]
    ns.PlanTab("route")                        # gathering and farms live on Where gold pays (2026-12-11, the cross-check)
    assert "Best gold for your time" in [d.get("header") for d in items(L)]
    ns.PlanTab("today")
    assert any(d.get("num") == 1 for d in items(L))
    assert L.execute("return GoldfangDB.settings.details.section") == "today"


def test_ah_rows_show_price_status_and_the_current_one():
    L, ns, calls = boot()
    L.execute(SNIPE_AH)
    ns.AHTab("flip")
    rows = [d for d in L.execute("return GoldfangAHFrame.rows.rows").values() if d.data]
    first = rows[0].data
    assert strip(first.title) == "Tin Ore x5" and first.selected and first.pill == "next" and first.pillStyle == "warn"
    assert first.item == 2771 and "max" in strip(first.value)


def test_merchant_panel_rows():
    L, ns, calls = boot()
    L.execute("MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)")
    data = [r.data for r in L.execute("return GoldfangVendorFrame.rows.rows").values() if r.data]
    assert strip(data[0].title) == "Buy Pattern: Raptor Hide Harness" and data[0].pill == "flip" and data[0].selected
    assert any(strip(d.title).startswith("Tin Ore x29") for d in data)


def test_the_mock_rejects_apis_the_game_does_not_have():
    # so a typo like SetTextColour or a made-up method fails here instead of in game
    import pytest
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None)
    L.execute("local f = CreateFrame('Frame'); f:SetPoint('CENTER'); f:SetBackdropColor(0, 0, 0, 1)")   # real APIs: fine
    with pytest.raises(Exception, match="not a WoW widget API: SetTextColour"):
        L.execute("local f = CreateFrame('Frame'); f:SetTextColour(1, 1, 1)")



def test_flips_that_havent_sold_yet_say_waiting_not_zero():
    from tests.test_opportunities import DATA, SETUP
    from tests.test_addon_lua import load_addon
    data = DATA.replace("zones = {", "flipResults = { days = 14, bought = 7, cost = 30200, sold = 0, profit = 0, unsold = 7, unsold_cost = 30200, "
                        "expired = 0, by = { snipe = { profit = 0, bought = 7, sold = 0 } }, items = {} }, zones = {", 1)
    L, ns = load_addon(data, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('flips')")
    rows = items(L)
    tiles = [dict(t) for t in rows[1]["tiles"].values()]
    assert [(t["label"], t["value"]) for t in tiles] == [("Bought", "7"), ("Sold", "0"), ("Profit", "waiting")]
    kinds = list(rows[2]["table"]["rows"].values())
    assert list(kinds[0].cells.values()) == ["Snipe", "7", "0", "waiting"]


# ---------------------------------------------------------------- 0.10.1: polish and the extras

def test_small_steps_fold_into_one():
    from tests.test_opportunities import DATA, SETUP
    from tests.test_addon_lua import load_addon
    # a craft for pennies and a small flip: one "Small stuff" step in the place of the first
    data = DATA.replace("crafts = {},", 'crafts = { { name = "Copper Bar", item = 2840, profit = 80, suggest = 6, who = "Tarn Ember", '
                        'reagents = { { item = 2770, qty = 1, price = 5 } } } },', 1)
    assert data != DATA
    L, ns = load_addon(data, setup=SETUP)
    L.execute("MOCK.money = 100000; MOCK.counts[2771] = 29; MOCK.counts[2836] = 10; MOCK.counts[2770] = 6; "
              "MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    t = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "1. Small stuff +13s 80c in all: Craft 6 Copper Bar" in t and "Flip on the AH +9s 00c" in t
    assert t.count("Flip on the AH") == 1                                  # folded, not repeated
    st = ns.summaryModel.steps[1]
    assert st.meta.title == "Small stuff" and st.meta.action == "flip"
    # 2026-11-14: "cant skip this step": right-click skips every step folded into it
    L.execute("SlashCmdList.GOLDFANG('today')")
    row = next(d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Small stuff")
    row["onRightClick"](row)
    t = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "Small stuff" not in t and "Copper Bar" not in t and "Flip on the AH" not in t


def test_vendor_flips_out_of_reach_go_under_later():
    L, ns, calls = boot()
    L.execute("ns_v = nil")
    ns.data["plan"]["vendorFlips"][1]["where"][1]["lvl"] = 55
    open_plan(L, ns)
    ns.PlanTab("flips")
    rows = items(L)
    heads = [d.get("header") for d in rows if d.get("header")]
    assert heads[-1] == "Later"
    later = [d.get("header") for d in rows].index("Later")
    table = next(d for d in rows[later:] if d.get("table"))["table"]
    raptor = next(r for r in table.rows.values() if r.cells[1] == "Pattern: Raptor Hide Harness")
    assert raptor.dim


def test_this_session_on_the_goal_card():
    from tests.test_field_rate import PLAN
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(PLAN)
    L.execute("MOCK.money = 10000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.now = MOCK.now + 1800; MOCK.money = 25000; SlashCmdList.GOLDFANG('')")
    card = strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()"))
    assert "This session: +1 50 (~3g 00s/h)" in card                   # +1g 50s in half an hour


def test_a_sale_of_something_you_bought_to_resell_is_announced():
    L, ns, calls = boot()
    L.execute("""GoldfangDB.purchases = { { t = time() - 600, c = 'Tarn Ember - CAMWOW US1 Realm 5 PvE', i = 2771, q = 20, u = 150, s = 'snipe' } }
      MOCK.inbox = { { subject = "Auction successful: Tin Ore", name = "Tin Ore", sold = true, money = 4600, count = 20, days = 29.9 },
                     { subject = "Auction expired: Tin Ore", name = "Tin Ore", id = 2771, count = 5, days = 29.5 } }
      MOCK.fire('MAIL_INBOX_UPDATE')""")
    chat = [strip(m) for m in L.globals().MOCK.chat.values()]
    assert any("sold Tin Ore x20 for 45s 00c (you paid 30s 00c): +15s 00c" in m for m in chat)
    assert any("Tin Ore x5 expired: it's back in your mail" in m for m in chat)


def test_a_snipe_scan_refreshes_live_prices_for_the_whole_ah():
    L, ns, calls = boot()
    L.execute(SNIPE_AH)
    ns.AHTab("snipe")
    ns.AHClick()
    L.execute("""MOCK.full = true; MOCK.browse = { { itemKey = { itemID = 2836 }, minPrice = 95 },
      { itemKey = { itemID = 4000 }, minPrice = 5000, containsOwnerItem = true } }
      MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED')""")
    assert ns.LivePrice(2836)[0] == 95                 # tooltips and holds now use the AH as it is
    assert ns.LivePrice(4000) is None                  # the cheapest might be yours: not taken as the market


def test_route_labels_your_pace_apart_from_measured():
    from tests.test_field_rate import PLAN
    from tests.test_addon_lua import load_addon
    plan = PLAN.replace('{ label = "Mine Iron", gph = 31347, source = "estimate" }',
                        '{ label = "Mine Mithril", gph = 45000, source = "your pace over 0.6 h (18 nodes/h), valued as Mithril Deposits" }')
    L, ns = load_addon(plan)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('route')")
    # (your rates as a table since 2026-12-10: way of playing, gold an hour, from)
    table = next(d for d in items(L) if d.get("table") and d["table"].cols[1].label == "Way of playing")["table"]
    pills = {strip(r.cells[1]): strip(r.cells[3]) for r in table.rows.values()}
    assert pills["Mine Mithril"] == "your pace" and pills["Quest"] == "measured" and pills["Fish"] == "estimate"


def test_a_losing_session_shows_minus_per_hour_too():
    from tests.test_field_rate import PLAN
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(PLAN)
    L.execute("MOCK.money = 10000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.now = MOCK.now + 1800; MOCK.money = 9600; SlashCmdList.GOLDFANG('')")   # -4s in half an hour
    card = strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()"))
    assert "This session: -4 (~-8s 00c/h)" in card



def test_right_click_skips_a_step_until_you_bring_it_back():
    L, ns, calls = boot()
    open_plan(L, ns)
    rows = list(L.execute("return GoldfangCurrentItems()").values())
    flip = next(d for d in rows if d["title"] == "Flip on the AH")
    flip.onRightClick()
    titles = [d.get("title") for d in items(L)]
    assert "Flip on the AH" not in titles and "1 step skipped" in titles
    assert "Flip on the AH" not in strip(ns.SummaryText("Tarn Ember", 100000))
    L.execute("MOCK.now = MOCK.now + 25 * 3600")                        # a day later it's back
    ns.data["plan"]["flips"]["at"] = L.execute("return MOCK.now") - 1800   # (with that day's AH data: old lists aren't offered)
    assert "Flip on the AH" in strip(ns.SummaryText("Tarn Ember", 100000))
    ns.RefreshPlan()
    flip = next(d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Flip on the AH")
    flip.onRightClick()
    back = next(d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "1 step skipped")
    back.onClick()                                                       # or bring it back yourself
    assert "Flip on the AH" in [d.get("title") for d in items(L)]


def test_flips_you_have_worked_leave_today_until_new_ah_data():
    L, ns, calls = boot()
    L.execute(SNIPE_AH)
    ns.AHTab("flip")
    ns.AHClick()                                                        # get the price...
    L.execute("MOCK.fire('COMMODITY_PRICE_UPDATED', 999, 4995)")        # ...over the max: skipped
    assert "Flip on the AH" not in strip(ns.SummaryText("Tarn Ember", 100000))
    ns.AHRebuild()
    assert L.execute("return GoldfangAHFrame.actionText") == "Nothing left to do here"
    ns.data["plan"]["flips"]["at"] = ns.data["plan"]["flips"]["at"] + 3600   # the next hourly AH data, same price
    assert "Flip on the AH" not in strip(ns.SummaryText("Tarn Ember", 100000))
    ns.data["plan"]["flips"]["list"][1]["max"] = 300                           # it's worth more than when you checked
    assert "Flip on the AH" in strip(ns.SummaryText("Tarn Ember", 100000))
    ns.data["plan"]["flips"]["list"][1]["max"] = 250
    L.execute("MOCK.now = MOCK.now + 7 * 3600")                                # or after 6 h
    ns.data["plan"]["flips"]["at"] = L.execute("return MOCK.now") - 1800      # (on fresh AH data)
    assert "Flip on the AH" in strip(ns.SummaryText("Tarn Ember", 100000))


def test_addon_code_uses_only_lua_5_1():
    # WoW runs Lua 5.1; the test runtime accepts some newer syntax (goto, ::labels::, //, bit operators), so check
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1] / "addon" / "Goldfang"
    for f in root.glob("*.lua"):
        code = re.sub(r"(?s)\[\[.*?\]\]", '""', f.read_text(encoding="utf-8"))   # texts out (CraftData.lua's; [==[ is code)
        code = re.sub(r"--.*", "", code)                                    # comments out
        code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)                  # strings out
        for bad in (r"\bgoto\b", r"::\w+::", r"//", r"(?<![<>=~])[&|~](?![=])", r"<<|>>"):
            assert not re.search(bad, code), f"{f.name}: Lua 5.1 has no {bad}"


def test_flips_from_old_ah_data_are_not_offered():
    # 2026-11-14: a 10 h old list bought a hold flip whose resale price had already gone
    L, ns, calls = boot()
    assert "Flip on the AH" in strip(ns.SummaryText("Tarn Ember", 100000))
    L.execute("MOCK.now = MOCK.now + 4 * 3600")
    assert "Flip on the AH" not in strip(ns.SummaryText("Tarn Ember", 100000))
    L.execute(SNIPE_AH)
    ns.AHTab("flip")
    assert L.execute("return GoldfangAHFrame.actionText") == "Nothing left to do here"


def test_loot_counts_for_the_session_that_looted_it_even_once_mailed_to_the_bank():
    # 2026-11-14: "mail things to my bank ... tracked as profit from that session so it's clear that the leveling time
    # was the profitable part"
    from tests.test_field_rate import PLAN
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(PLAN)
    L.execute("MOCK.money = 10000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.data["items"][2771] = L.eval("{ p = 250, s = 100 }")             # Tin Ore: sells every day at 2s 50c
    L.execute("MOCK.money = 10500; MOCK.fire('PLAYER_MONEY')")       # 5s of looted coin out in the world
    L.execute("table.insert(GoldfangDB.loot, { t = time(), c = 'x', k = 'node', items = { [2771] = 10 }, coin = 0 })")
    L.execute("GoldfangDB.loot[#GoldfangDB.loot].c = GoldfangDB.sessions[#GoldfangDB.sessions].char")
    earned, coin, loot, _ = ns.SessionEarned()
    assert coin == 500 and loot == 2375 and earned == 2875          # 10 x 2s 37.5c after the cut
    # mailed to the bank: gone from the bags, still this session's earnings
    L.execute("MOCK.counts[2771] = 0; MOCK.now = MOCK.now + 1800; SlashCmdList.GOLDFANG('')")
    assert ns.SessionEarned()[0] == 2875
    card = strip(L.execute("return GoldfangDetailsFrame.card.route:GetText()"))
    assert "This session: +28 75" in card and "loot ~" in card


def test_escape_closes_details_and_it_stays_closed_but_a_logout_leaves_it():
    """2026-12-14, the owner: "I feel like pressing escape when this window is open should close it\""""
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None, setup="UISpecialFrames = {}")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.ShowDetails("gold")
    assert "GoldfangDetailsFrame" in list(L.eval("UISpecialFrames").values())
    assert L.eval("GoldfangDB.settings.details.shown") is True
    L.execute("local f = GoldfangDetailsFrame; f:Hide(); for _, h in ipairs(f._hooks and f._hooks.OnHide or {}) do h(f) end")   # (what Escape does: the game hides the listed frames, OnHide run)
    assert L.eval("GoldfangDB.settings.details.shown") is None
    ns.ShowDetails("gold")
    L.execute("MOCK.fire('PLAYER_LOGOUT'); local f = GoldfangDetailsFrame; f:Hide(); for _, h in ipairs(f._hooks and f._hooks.OnHide or {}) do h(f) end")
    assert L.eval("GoldfangDB.settings.details.shown") is True             # (a logout or /reload: open again after it)


def test_a_hidden_guide_box_comes_back_from_the_minimap_button_details_or_a_key():
    """2026-12-14, the owner: "When i close the guide box theres no easy way to get it back without going to settings";
    "yes build all four\""""
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.ShowGuideBox(False)
    assert ns.GuideBoxHidden() and L.eval("GoldfangDB.settings.questTracker") is False
    ns.ShowDetails("gold")
    assert L.eval("GoldfangDetailsFrame.boxButton:IsShown()") is True      # Details' title bar: "Guide box"
    L.execute("GoldfangBoxButton._scripts.OnClick(GoldfangBoxButton)")     # the key binding's button
    assert not ns.GuideBoxHidden() and L.eval("GoldfangDetailsFrame.boxButton:IsShown()") is False
    ns.ShowGuideBox(False)
    assert ns.GuideBoxHidden()
