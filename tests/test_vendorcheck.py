"""wowgold.vendorcheck: the vendor prices Goldfang uses, checked against what merchants in the game charge (2026-12-15:
Blizzard cut six dungeon materials from 2.50g to 50s on 2026-12-07 without a word in the hotfix notes)."""
from wowgold import analytics as A
from wowgold import vendorcheck as V

NOW = 1_800_000_000
DATA = {1: 10000, 2: 12000, 3: 400, 4: 100, 5: 25000}


def seen(rows):
    return V.parse({i: f"{p}:{s}:{t}:{npc}" for i, p, s, t, npc in rows})


def test_prices_that_match_with_the_visits_discount_are_not_changes():
    # Honored (10% off) at one merchant, Neutral at another; a bundle of 5 priced as 5 units
    s = seen([(1, 9000, 1, NOW - 60, 4610), (2, 10800, 1, NOW - 60, 4610), (3, 360, 1, NOW - 60, 4610),
              (4, 500, 5, NOW - 3600, 1234), (5, 25000, 1, NOW - 3600, 1234)])
    assert V.check(s, DATA, NOW) == ({}, [])


def test_a_price_that_doesnt_fit_its_visit_is_a_change_with_the_discount_taken_back_off():
    # Honored here (items 2 and 3 say so); item 1 shows 18g: 20g before the discount, was 1g
    s = seen([(1, 180000, 1, NOW - 60, 4610), (2, 10800, 1, NOW - 60, 4610), (3, 360, 1, NOW - 60, 4610)])
    over, changes = V.check(s, DATA, NOW)
    assert over == {1: 200000}
    assert changes == [{"item": 1, "was": 10000, "now": 200000, "t": NOW - 60, "npc": 4610}]


def test_alone_at_a_merchant_only_a_price_no_discount_explains_is_a_change():
    # 50s for what the data says is 2.50g: under any discount (the 2026-12-07 cut); 2.25g is Honored, not a change
    # (2026-12-22: the price as seen. It took the largest discount there is, and showed 69s for a 50s price; nothing
    # here or in the save tells which discount you have)
    assert V.check(seen([(5, 5000, 1, NOW - 60, 9)]), DATA, NOW)[0] == {5: 5000}
    # every item of the visit cut: still the prices seen
    cut = seen([(1, 2000, 1, NOW - 60, 9), (2, 2400, 1, NOW - 60, 9), (5, 5000, 1, NOW - 60, 9)])
    assert V.check(cut, DATA, NOW)[0] == {1: 2000, 2: 2400, 5: 5000}
    assert V.check(seen([(5, 22500, 1, NOW - 60, 9)]), DATA, NOW) == ({}, [])
    # dearer than the data with no discount at all: the price you saw
    assert V.check(seen([(5, 30000, 1, NOW - 60, 9)]), DATA, NOW)[0] == {5: 30000}


def test_old_sightings_and_items_without_data_say_nothing():
    s = seen([(1, 180000, 1, NOW - 31 * 86400, 1), (99, 5, 1, NOW, 1)])
    assert V.check(s, DATA, NOW) == ({}, [])
    assert V.parse({1: "junk", 2: "0:1:5:0", "x": "1:1:1:1"}) == {}


def test_the_seen_prices_replace_the_datas_for_everything_that_uses_them(monkeypatch):
    monkeypatch.setattr(A, "_skillup", lambda addons: ({"VendorPrices": {1: 10000, 2: 12000}, "ItemSellPrices": {}}, {}))
    monkeypatch.setattr(A, "VENDOR_SEEN", {1: 200000, 77: 5})
    assert A.vendor_prices("x")[0] == {1: 200000, 2: 12000}             # (77: not a vendor item in the data)
    assert A.vendor_prices("x", seen_prices=False)[0] == {1: 10000, 2: 12000}


def test_only_the_last_two_weeks_changes_are_listed():
    ch = [{"item": 1, "t": NOW - 86400}, {"item": 2, "t": NOW - 20 * 86400}]
    assert [c["item"] for c in V.shown(ch, NOW)] == [1]


def test_from_a_save_file(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "_skillup", lambda addons: ({"VendorPrices": DATA, "ItemSellPrices": {}}, {}))
    monkeypatch.setattr(A, "VENDOR_SEEN", {1: 1})                     # (last run's: not what it's checked against)
    sv = tmp_path / "Goldfang.lua"
    sv.write_text("GoldfangDB = {\n[\"merchantSeen\"] = {\n[1] = \"180000:1:%d:4610\",\n[2] = \"10800:1:%d:4610\",\n"
                  "[3] = \"360:1:%d:4610\",\n},\n}\n" % ((NOW - 60,) * 3), encoding="utf-8")
    over, changes = V.from_save(sv, "x", NOW)
    assert over == {1: 200000} and changes[0]["was"] == 10000
    assert V.from_save(None, "x", NOW) == ({}, [])
