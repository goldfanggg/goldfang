"""What the plan has you craft to sell stays in the steps to sell once it's made, though it's a thing you'd use (2026-12-23,
the owner: "I created them and then it removed the campfire and mudsnappers from the post part")"""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_opportunities import DATA, SETUP   # noqa: E402

FISH, RAW, SPELL = 4592, 6289, 7753


def start(fish=0, raw=10):
    data = DATA.replace("crafts = {},", f'crafts = {{ {{ spell = {SPELL}, name = "Longjaw Mud Snapper", item = {FISH}, profit = 2600, suggest = 10, '
                        f'who = "Tarn Ember", reagents = {{ {{ item = {RAW}, qty = 1, price = 5 }} }} }} }},', 1)
    data = data.replace("  items = {\n", f"  items = {{\n    [{FISH}] = {{ p = 3700, fl = 3000, dp = 1, v = 1, ns = true }},\n", 1)
    assert "ns = true" in data and "7753" in data
    L, ns = load_addon(data, setup=SETUP)
    L.execute(f"MOCK.money = 100000; MOCK.counts[{RAW}] = {raw}; MOCK.counts[{FISH}] = {fish};"
              " MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def steps(ns):
    ns.SummaryText("Tarn Ember", 100000)
    out = {}
    for s in ns.summaryModel.steps.values():
        out[s.meta.title] = {x.item: x.qty for g in (s.meta.groups.values() if s.meta.groups else ()) for x in g["items"].values()}
    return out


def cook(L, ns, n):
    for _ in range(n):
        L.execute(f"MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', 'x', {SPELL});"
                  f" MOCK.counts[{RAW}] = MOCK.counts[{RAW}] - 1; MOCK.counts[{FISH}] = MOCK.counts[{FISH}] + 1; MOCK.fire('BAG_UPDATE_DELAYED')")


def later(L, ns, secs):
    L.execute(f"MOCK.now = MOCK.now + {secs}; MOCK.fire('BAG_UPDATE_DELAYED')")
    ns.LaterNow()


def test_what_you_crafted_to_sell_is_still_to_post_once_its_made():
    L, ns = start()
    got = steps(ns)
    assert got["Craft to sell"] == {FISH: 10} and got["Post on the AH"][FISH] == 10
    cook(L, ns, 10)
    ns.LaterNow()                                             # (counted down at once: what's just made isn't lost)
    later(L, ns, 60)
    got = steps(ns)
    assert "Craft to sell" not in got and got["Post on the AH"][FISH] == 10
    assert ns.KeptWhy(FISH) != "for you to use"
    # (the bags' own list, priced by the price file)
    L.execute("local ns = ...; ns.AHWorth = function() return 3500 end; ns.BagsForAHReset()", ns)
    assert any(x.item == FISH and x.qty == 10 for x in ns.BagsForAH()[0].values())


def test_food_you_hold_or_make_for_yourself_stays_yours():
    L, ns = start(fish=12, raw=0)                             # (twelve of your own, none asked for)
    assert FISH not in steps(ns).get("Post on the AH", {}) and ns.KeptWhy(FISH) == "for you to use"
    L, ns = start(fish=8, raw=30)
    assert steps(ns)["Craft to sell"] == {FISH: 2}            # (it makes them up to ten)
    cook(L, ns, 9)                                            # (the two it asked for and seven for you)
    assert ns.ForSale(FISH) == 2 and steps(ns)["Post on the AH"][FISH] == 2
    L, ns = start(raw=0)                                      # (a cast the plan never asked for)
    L.execute(f"MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', 'x', 2550); MOCK.counts[{FISH}] = 3")
    assert ns.ForSale(FISH) == 0


def test_listed_sold_and_back_in_the_mail():
    L, ns = start()
    steps(ns)
    cook(L, ns, 10)
    # posted: nothing left to post, and not forgotten
    L.execute(f"MOCK.counts[{FISH}] = 0; local ns = ...; ns.Auctions()[1] = {{ item = {FISH}, qty = 10, status = 'active', expires = time() + 86400 }}", ns)
    later(L, ns, 600)
    assert ns.ForSale(FISH) == 0 and FISH not in steps(ns).get("Post on the AH", {})
    # run out unsold a day later, back from the mail: to post again
    L.execute(f"local ns = ...; ns.Auctions()[1].status = 'expired'; MOCK.counts[{FISH}] = 10", ns)
    later(L, ns, 86400)
    assert ns.ForSale(FISH) == 10
    # sold, and three days on: food you cook now is yours
    L.execute(f"MOCK.counts[{FISH}] = 0")
    later(L, ns, 3 * 86400)
    L.execute(f"MOCK.counts[{FISH}] = 5")
    later(L, ns, 60)
    assert ns.ForSale(FISH) == 0


def test_some_eaten_leaves_the_rest_for_sale():
    L, ns = start()
    steps(ns)
    cook(L, ns, 10)
    L.execute(f"MOCK.counts[{FISH}] = 6")
    later(L, ns, 60)
    L.execute(f"MOCK.counts[{FISH}] = 12")                    # (six more bought to eat)
    later(L, ns, 60)
    assert ns.ForSale(FISH) == 6


def test_each_craft_says_what_it_should_make():
    """2026-12-29: the profit beside each craft, and a skipped step that stays skipped when prices move"""
    L, ns = start()
    ns.SummaryText("Tarn Ember", 100000)
    st = next(s for s in ns.summaryModel.steps.values() if s.meta.title == "Craft to sell")
    x = st.meta.groups[1]["items"][1]
    assert (x.item, x.qty, x.gain) == (FISH, 10, 26000)
    assert "10 Longjaw Mud Snapper (+2g 60s" in st.meta.sub
    assert st.meta.key == "Craft 10 Longjaw Mud Snapper"
    L.execute("GoldfangDB.settings.boxTab = 'gold'; GoldfangDB.settings.goldList = false; local ns = ...; ns.InCombat = function() return false end", ns)
    ns.RefreshTracker()
    from tests.test_ah_panel import strip
    from tests.test_step_icons import shown_bars
    (name, count, item, qty, *_), = shown_bars(L, "Craft to sell")          # (in words, though the box is set to icons)
    assert (item, qty) == (FISH, 10) and name and strip(count).startswith("x10  +2g")
