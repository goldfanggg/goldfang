"""Farm sessions (Farm.lua), the Your farming page (FarmPage.lua) and saving for an item (Settings.lua), 2026-12-26."""
import re

import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA

GUID = "Creature-0-1-2-3-3100-0000ABCD"


def boot(db=""):
    L, ns = load_addon(DATA)
    L.execute("""NOW, CLOCK, OUT = 1800000000, 1000, true
      time = function() return NOW end; GetTime = function() return CLOCK end; SAID = {}""")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    L.eval("""function(ns) ns.LootValue = function(id) return ({ [2592] = 80, [774] = 500 })[id] or 0 end
      ns.IsOutInWorld = function() return OUT end; ns.Print = function(s) SAID[#SAID + 1] = s end
      ns.CurrentZone = function() return 'Durotar' end end""")(ns)
    if db:
        L.execute(db)
    ns.KillsReady()
    return L, ns


def loot(L, ns, npc=3100, n=1, coin=0, k="mob", z="Durotar", **items):
    row = L.table(t=L.eval("NOW"), k=k, coin=coin, z=z, n=L.table_from({npc: n}) if npc else None,
                  items=L.table_from({int(i[1:]): q for i, q in items.items()}))
    ns.KillNote(row)
    ns.FarmNote(row)


def go(L, secs):
    L.execute(f"NOW, CLOCK = NOW + {secs}, CLOCK + {secs}")


def said(L):
    return re.sub(r"\|c\w{8}|\|r|\|T.-\|t", "", list(L.eval("SAID").values())[-1])


def test_a_session_adds_up_coin_and_loot_and_what_an_hour_brings():
    L, ns = boot()
    loot(L, ns, i774=1)                               # (before it started: not in it)
    ns.FarmStart()
    go(L, 600)
    loot(L, ns, coin=100, i2592=2)
    go(L, 600)
    loot(L, ns, npc=None, k="node", i774=1)
    s = ns.FarmSession()
    assert ns.FarmTime() == 1200 and ns.FarmValue(s) == 100 + 160 + 500 and s.n == 1
    assert ns.FarmRate(760, 1200) == 2280 and ns.FarmRate(760, 60) is None
    ns.FarmStop()
    assert ns.FarmSession() is None
    r = ns.FarmLog()[1]
    assert (r.secs, r.value, r.n, r.zone, r.npc) == (1200, 760, 1, "Durotar", 3100)
    assert "in 20 min" in said(L)


def test_time_away_and_in_a_city_isnt_counted():
    L, ns = boot()
    ns.FarmStart()
    go(L, 300)
    L.execute("OUT = false; MOCK.fire('PLAYER_FLAGS_CHANGED', 'player')")
    assert ns.FarmAway()
    go(L, 5000)
    L.execute("OUT = true; MOCK.fire('PLAYER_UPDATE_RESTING')")
    go(L, 100)
    assert ns.FarmTime() == 400


def test_a_relog_carries_on_without_the_time_logged_out():
    L, ns = boot()
    ns.FarmStart()
    go(L, 300)
    loot(L, ns, coin=50)
    go(L, 60)
    L.execute("MOCK.fire('PLAYER_LOGOUT'); NOW, CLOCK = NOW + 3000, 5; MOCK.fire('PLAYER_LOGIN')")   # (a new client: its clock starts again)
    go(L, 40)
    assert ns.FarmTime() == 400 and ns.FarmSession().coin == 50


def test_one_left_running_overnight_is_closed_and_kept():
    L, ns = boot()
    ns.FarmStart()
    go(L, 300)
    loot(L, ns, coin=50)
    L.execute("MOCK.fire('PLAYER_LOGOUT'); NOW, CLOCK = NOW + 30000, 5; MOCK.fire('PLAYER_LOGIN')")
    assert ns.FarmSession() is None and ns.FarmLog()[1].secs == 300


def test_nothing_looted_and_stopped_at_once_isnt_kept():
    L, ns = boot()
    ns.FarmStart()
    go(L, 10)
    ns.FarmStop()
    assert len(list(ns.FarmLog().values())) == 0 and "isn't kept" in said(L)


def test_your_usual_is_this_zones_when_there_is_one():
    L, ns = boot()
    for zone, coin in (("Durotar", 600), ("Barrens", 1200)):
        ns.FarmStart()
        go(L, 600)
        loot(L, ns, coin=coin, z=zone)
        ns.FarmStop()
    me = ns.CharKey()
    assert tuple(ns.FarmUsual(me, "Durotar")) == (3600, True)
    assert tuple(ns.FarmUsual(me, "Mulgore")) == (5400, False)
    assert ns.FarmUsual("Somebody - Else", "Durotar") is None


def test_what_goldfang_said_is_kept_from_the_first_kill():
    L, ns = boot()
    L.eval("""function(ns) ns.data = ns.data or {}; ns.data.plan = ns.data.plan or {}
      ns.data.plan.mobFarms = { [ns.PlayerName()] = { try = { { npc = 3100, gph = 7200 } } } } end""")(ns)
    ns.FarmStart()
    loot(L, ns, coin=300)
    L.eval("function(ns) ns.data.plan.mobFarms[ns.PlayerName()].try[1].gph = 1 end")(ns)
    go(L, 600)
    loot(L, ns, coin=300)
    ns.FarmStop()
    assert ns.FarmLog()[1].said == 7200
    L.eval("function(ns) ns.ShowDetails('farming') end")(ns)
    pick(L, "sessions")
    text = side(L)
    assert "Goldfang said" in text and "paid 50% of what Goldfang said." in text


def page(L):
    return [d for d in L.eval("GoldfangDetailsFrame.items").values()]


def pick(L, tab):
    t = next(d for d in page(L) if d["tabs"])
    t.onPick(tab)


def split(L):
    return next(d for d in page(L) if d["split"])["split"]


def side(L):
    s = split(L).side
    return re.sub(r"\|c\w{8}|\|r", "", s.title + "\n" + "\n".join(f"{x[1]} {x[2] or ''}".strip() for x in s.lines.values()))


def test_the_page_lists_mobs_and_items_sorts_them_and_shows_the_one_picked():
    L, ns = boot()
    for i in range(30):
        loot(L, ns, npc=100, coin=5, **({"i774": 1} if i < 3 else {}))
    for _ in range(2):
        loot(L, ns, npc=200, i2592=1)
    ns.ShowDetails("farming")
    assert not L.eval("next(MOCK.errors or {})")
    rows = split(L).table.rows
    assert [r.key for r in rows.values()] == [100, 200]            # (worth each, best first; two kills' 80c comes after)
    assert rows[2].dim and not rows[1].dim
    head = L.eval("GoldfangDetailsFrame.list.shapes.split[1].tbl.heads[2]")
    head._scripts.OnClick(head)
    assert [r.key for r in split(L).table.rows.values()] == [100, 200]   # (looted most)
    assert "Looted 30" in side(L) and "10% 3" in side(L)
    row = L.eval("GoldfangDetailsFrame.list.shapes.split[1].tbl.trows[2]")
    row._scripts.OnClick(row)
    assert split(L).picked == 200 and "A rough guess" in side(L)
    pick(L, "items")
    assert [r.key for r in split(L).table.rows.values()] == [774, 2592]
    assert "10% 3 of 30" in side(L)


def test_a_long_list_comes_a_page_at_a_time():
    L, ns = boot()
    for i in range(40):
        loot(L, ns, npc=1000 + i, coin=i + 1)
    ns.ShowDetails("farming")
    assert len(list(split(L).table.rows.values())) == 15 and split(L)["from"] == 1
    split(L).go(1)
    split(L).go(1)
    assert (split(L)["from"], split(L).to, split(L).total) == (31, 40, 40)


def test_the_page_without_anything_and_its_start_and_stop():
    L, ns = boot()
    ns.ShowDetails("farming")
    assert any("loot some mobs" in (d["text"] or "") for d in page(L))
    next(d for d in page(L) if d["title"] == "Start a farm session").onClick()
    assert ns.FarmSession() is not None
    go(L, 600)
    loot(L, ns, coin=700)                              # (the page follows)
    tiles = next(d for d in page(L) if d["tiles"]).tiles
    assert tiles[4].value == "10 min"
    words = ns.FarmRow()[0]
    assert words.startswith("Farming 10 min: 7s") and words.endswith("/h)")
    next(d for d in page(L) if d["title"] == "Stop the farm session").onClick()
    assert ns.FarmSession() is None and ns.FarmRow() is None


def test_saving_for_an_item_makes_its_price_the_goal():
    L, ns = boot()
    L.eval("""function(ns) ns.Prompt = function(text, _, fn) ASKED = text; ANSWER = fn end; HAVE = 1
      ns.ItemName = function(id) return 'Item ' .. id end; ns.HeldNow = function() return HAVE end
      ns.LivePrice = function(id) return id == 774 and 250000 or nil end; ns.Price = function() return nil end end""")(ns)
    ns.SaveForAsk()
    L.eval("ANSWER")("|cffffffff|Hitem:774::::|h[Item 774]|h|r")
    g = ns.MyGoal()
    assert (g.name, g.gold, g.item, g.level) == ("Item 774", 250000, 774, False)
    assert ns.GoalSetting().gold == 250000
    goal = L.table(name="Item 774")
    assert not ns.GoalBought(goal, "Tarn")
    L.execute("HAVE = 2")
    assert ns.GoalBought(goal, "Tarn")
    # one Goldfang has no price for: you're asked
    ns.SaveForAsk()
    L.eval("ANSWER")("item:999")
    assert "What does it cost" in L.eval("ASKED")
    L.eval("ANSWER")("nonsense")
    assert ns.MyGoal().item == 774
    ns.SaveForAsk()
    L.eval("ANSWER")("item:999")
    L.eval("ANSWER")("30g")
    assert ns.MyGoal().item == 999 and ns.MyGoal().gold == 300000


def test_the_goal_page_offers_it_and_todays_price():
    L, ns = boot()
    L.eval("function(ns) PRICE = 100000; ns.ItemCost = function() return PRICE end; ns.HeldNow = function() return 0 end end")(ns)
    ns.SaveFor(774, 100000)
    titles = lambda: {d["title"]: d for d in ns.SettingsItems("goal", "Tarn").values() if d["title"]}
    assert "Save for an item" in titles() and "Its price has changed" not in titles()
    L.execute("PRICE = 80000")
    titles()["Its price has changed"].onClick()
    assert ns.MyGoal().gold == 80000 and ns.MyGoal().item == 774


def test_characters_shows_what_you_own_and_finds_who_has_an_item():
    L, ns = boot()
    L.eval("""function(ns) ns.NoteBags = function() end; GetMoney = function() return 500 end
      ns.ItemName = function(id) return ({ [2592] = 'Wool Cloth', [774] = 'Malachite' })[id] end
      ns.Prompt = function(_, _, fn) ANSWER = fn end
      GoldfangDB.held = { [ns.CharKey()] = { bags = { [2592] = 5, [774] = 1 }, bagsBound = { [774] = 1 }, gold = 500 },
        ['Bank Ember - Ember'] = { bags = {}, bank = { [2592] = 40 }, gold = 9500 }, ['Oro - Ember'] = { bags = { [2592] = 1 } } } end""")(ns)
    rows = lambda: list(ns.OwnedItems().values())
    tiles = rows()[0].tiles
    assert [t.label for t in tiles.values()] == ["Everything", "Gold", "Goods"]
    assert ns.HeldAll()[1] == 10000 and "Oro" in tiles[2].tip
    assert re.sub(r"\D", "", re.sub(r"\|T.-\|t|\|c\w{8}", "", tiles[3].value.split("|T")[0])) == "36"   # (46 wool at 80c; the bound gem isn't)
    rows()[1].onClick()
    L.eval("ANSWER")("|cffffffff|Hitem:2592::::|h[Wool Cloth]|h|r")
    hit = rows()[2]
    assert hit.title == "Wool Cloth x46" and "Bank Ember 40 (bank)" in hit.sub
    rows()[1].onClick()
    L.eval("ANSWER")("copper")
    assert "None of your characters" in rows()[2].text
    rows()[1].onRightClick()
    assert len(rows()) == 2
