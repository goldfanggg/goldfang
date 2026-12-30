"""The gold side of Goldfang without the companion (2026-12-15, the addon-only review: about 30 to 40 players run the
addon alone, and its gold half was thin): the guide box's Gold tab filled from the addon's own data, your mount in
hours at your own pace, tooltips that show your own scan, and the age of the prices the release came with."""
import pytest

pytest.importorskip("lupa.lua51")
from tests.test_addon_only_newbie import boot   # noqa: E402
from tests.test_next_box import ROWS, plain   # noqa: E402

DAY = 86400


@pytest.fixture(scope="module", params=["Orc", "Human"])
def newbie(request):
    L, ns = boot(request.param)
    assert not ns.HasCompanion()
    return request.param, L, ns


def gold_tab(L, ns):
    L.execute("local ns = ...; GoldfangDB.settings.boxTab = 'gold'; ns.InCombat = function() return false end;"
              " ns.GoldTabRowsReset(); ns.RefreshTracker()", ns)
    rows = [r for r in L.execute(ROWS).values()]
    return rows, [plain(str(r.title)) for r in rows]


def test_the_gold_tab_has_your_mount_money_not_an_empty_box(newbie):
    _, L, ns = newbie
    rows, texts = gold_tab(L, ns)
    assert not any(t.startswith("No gold steps right now") for t in texts), texts
    # the head: the mount and its bar (riding at 40, the suggested 100g)
    head = plain(str(L.eval("GoldfangTracker.goalRow.left:GetText()")))
    assert head.startswith("Riding at 40: ") and head.endswith("/ 100g"), head
    assert L.eval("GoldfangTracker.goalRow:IsShown()")
    # at level 1 nothing's measured yet: what closes the gap, in whole sentences
    first = texts[0]
    assert first[:1].isupper() and first.endswith("."), texts
    # what the companion adds: one quiet line that opens the link
    last = rows[-1]
    assert plain(str(last.title)).startswith("The companion adds your realm's prices and flips, fresh after each play session") and last.click


def test_your_pace_turns_the_mount_into_hours_of_play(newbie):
    _, L, ns = newbie
    # three hours played this week on this character, 9g kept: 3g an hour; 100g short is about 33 hours
    L.execute("""local ns = ...
      local me = ns.CharKey(); local t = time() - 3 * 86400
      ns.db.sessions = { { char = me, start = t, stop = t + 3 * 3600, startMoney = 0, stopMoney = 90000 } }""", ns)
    _, texts = gold_tab(L, ns)
    assert texts[0].startswith("About 33 hours of play at your pace, which is 3g an hour over your last 3 hours"), texts
    # another character's sessions and old ones don't count
    L.execute("""local ns = ...
      local t = time() - 30 * 86400
      ns.db.sessions = { { char = 'Someone - Elsewhere', start = time() - 3600 * 4, stop = time(), startMoney = 0, stopMoney = 9000000 },
        { char = ns.CharKey(), start = t, stop = t + 5 * 3600, startMoney = 0, stopMoney = 9000000 } }""", ns)
    L.execute("MOCK.gametime = MOCK.gametime + 120")
    _, texts = gold_tab(L, ns)
    assert "at your pace" not in texts[0]
    L.execute("local ns = ...; ns.db.sessions = {}", ns)


def test_bags_worth_posting_show_on_the_gold_tab(newbie):
    _, L, ns = newbie
    L.execute("""local ns = ...
      ns.BagsForAHText = function() return '2 items, about 4g 20s (Linen Cloth x20, Copper Ore x12)' end""", ns)
    rows, texts = gold_tab(L, ns)
    post = next(r for r in rows if plain(str(r.title)).startswith("Post on the auction house: 2 items"))
    assert post.click and "more than a vendor pays" in str(post.tip)
    L.execute("local ns = ...; ns.BagsForAHText = function() return nil end", ns)


def test_old_prices_are_said_and_a_scan_clears_it(newbie):
    _, L, ns = newbie
    at = L.execute("local ns = ...; return ns.pricesAt", ns)
    L.execute(f"local ns = ...; ns.pricesAt = time() - 12 * {DAY}", ns)
    _, texts = gold_tab(L, ns)
    old = next(t for t in texts if t.startswith("Your prices are 12 days old."))
    assert "Update Goldfang, or scan prices at an auction house." in old and "rough" not in old
    L.execute(f"local ns = ...; ns.pricesAt = time() - 45 * {DAY}", ns)
    _, texts = gold_tab(L, ns)
    assert any(t.startswith("Your prices are 45 days old, so these figures are rough.") for t in texts)
    L.execute("local ns = ...; ns.LastScan = function() return { t = time() - 3600 } end", ns)
    _, texts = gold_tab(L, ns)
    assert not any(t.startswith("Your prices are") for t in texts)
    L.execute(f"local ns = ...; ns.pricesAt = {at}", ns)


def test_tooltips_show_your_own_scan_first_and_the_age_of_region_prices(newbie):
    _, L, ns = newbie
    item = 2589                                                                   # (Linen Cloth: in every snapshot)
    assert L.execute("local ns, id = ...; local p = ns.PriceInfo(id); return p and p.price and p.spd", ns, item)
    lines = lambda: [(plain(str(l[1])), plain(str(l[2]))) for l in L.execute(  # noqa: E731
        "local ns, id = ...; return ns.TooltipLines(id) or {}", ns, item).values()]
    before = lines()
    assert not any(a == "Your AH" for a, _ in before) and before[0][0] == "Market"
    assert before[0][1].endswith("region)")                                       # (an hour old: no age)
    L.execute("local ns, id = ...; ns.SetLive(id, 12345, time() - 7200, 4)", ns, item)
    after = lines()
    assert after[0][0] == "Your AH" and "your scan 2h ago" in after[0][1] and after[1][0] == "Market"
    at = L.execute("local ns = ...; return ns.pricesAt", ns)
    L.execute(f"local ns = ...; ns.pricesAt = time() - 12 * {DAY}", ns)
    assert "region, 12 days ago)" in next(b for a, b in lines() if a == "Market")
    L.execute(f"local ns = ...; ns.pricesAt = {at}", ns)


def test_companion_only_pages_say_what_they_would_show_and_why(newbie):
    # (2026-12-15, the owner: "a page that explains what it would do but that it's only available when using the
    # companion app and why", "worded as a benefit for them, not just for us"): the AH's Buy, Flip and Snipe tabs and
    # (the Crafting tab was one until 2026-12-29: the climbs are worked out in the game now, CraftPlan.lua)
    _, L, ns = newbie
    for key, title in (("buy", "Buy"), ("flip", "Flips"), ("snipe", "Snipe")):
        rows = list(ns.NeedsCompanion(key).values())
        assert plain(str(rows[0].header)) == title + ": only with the companion"
        assert "only available with the Goldfang companion" in plain(str(rows[1].text))
        heads = [plain(str(r.header)) for r in rows if r.header]
        assert "Why only with the companion" in heads
        texts = [plain(str(r.text)) for r in rows if r.text]
        assert all(t.endswith(".") for t in texts), texts                               # (whole sentences)
        assert any("shares nothing unless you turn sharing on" in t for t in texts)
        assert plain(str(rows[-1].title)) == "Get the Goldfang companion"
    # Professions > Crafting shows the crafting page
    L.execute("local ns = ...; ns.ShowDetails('professions'); MOCK.runTimers()", ns)
    heads = [plain(str(d.header)) for d in L.execute("return GoldfangCurrentItems() or {}").values() if d.header]
    assert "With the Goldfang companion" in heads and not any("only with the companion" in h for h in heads)


def test_the_crafting_plan_says_what_it_saves(newbie):
    _, L, ns = newbie
    sv = L.execute("local ns = ...; return ns.ProfSaving({ usual = 334000, net = 93000, to = 225 })", ns)
    assert sv.saved == 241000
    assert plain(str(sv.sub)) == ("To 225, this plan costs about 9g. Buying every material and vendoring what you make "
                                  "would cost about 33g.")
    paid = L.execute("local ns = ...; return ns.ProfSaving({ usual = 32000, net = -19000, to = 150 })", ns)
    assert plain(str(paid.sub)).startswith("To 150, this plan pays for itself and leaves you about 2g ahead.")
    # under 1g, or under a tenth of the usual way: nothing said
    assert L.execute("local ns = ...; return ns.ProfSaving({ usual = 69000, net = 66000, to = 210 })", ns) is None
    assert L.execute("local ns = ...; return ns.ProfSaving({ net = 66000, to = 210 })", ns) is None
