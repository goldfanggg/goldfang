"""The reviews of 2026-12-22, evening: the weekly report's crafts and last day, saved data cut short, a move to the other
faction, alerts for a character you deleted, a sale of more than you bought."""
import datetime as dt
import json
import os
import time

import pytest

from wowgold import alerts, dryrun, pipeline
from wowgold import analytics as A
from wowgold import opportunities as O
from wowgold import report as R
from wowgold.db import connect


def test_the_weekly_report_takes_a_crafts_mats_off(tmp_path, monkeypatch):
    con = connect(tmp_path / "p.sqlite")
    now = int(time.time())
    con.execute("INSERT INTO addon_outcomes (character,key,t,item_id,qty,result,money) VALUES('Tarn Ember','k',?,2862,1,'sold',12000)", (now - 60,))
    con.execute("INSERT INTO items (item_id, name, status) VALUES (2862, 'Rough Sharpening Stone', 200)")
    import pandas as pd
    monkeypatch.setattr(A, "crafting_margins", lambda *a, **k: pd.DataFrame(
        [{"item_id": 2862, "mine": True, "cost": 10000.0, "output_qty": 1, "thin_market": False, "profit": 2000.0, "spell": 1,
          "profession": "Blacksmithing", "name": "Rough Sharpening Stone", "revenue_net": 12000.0, "region_sold_per_day": 1.0,
          "learned_by": "Tarn Ember", "learnable_by": "", "required_skill": 1, "learn_from": "", "recipe_item_price": None}]))
    detail = {}
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    page = R.build(con, str(tmp_path), {}, monday, detail)
    seller = page[page.index("Best sellers"):]
    assert "1g 20s" in seller[:900] and "20s" in seller[:900].replace("1g 20s", "")   # (12,000 taken, 2,000 of it profit)
    # the companion's Your week page goes by the last 7 days, whatever day the week began (none showed each Monday)
    assert detail["sellers"] == [{"name": "Rough Sharpening Stone", "gold": 12000, "units": 1}]
    later = {}
    R.build(con, str(tmp_path), {}, monday + dt.timedelta(days=7), later)
    assert later["sellers"] == detail["sellers"]


def test_the_weekly_report_reads_as_words(tmp_path, monkeypatch):
    """2026-12-22, the review: "US · A / H", a skill of "195.0", and price-feed players told to gather their own"""
    import pandas as pd
    con = connect(tmp_path / "p.sqlite")
    con.execute("INSERT INTO addon_characters (character, faction, region) VALUES ('Tarn Ember', 'H', 'us'), ('Lira Ember', 'A', 'us')")
    assert R._place(con) == "WoW Forever · US · Alliance / Horde"
    assert '">195<' in R._table(pd.DataFrame([{"required_skill": 195.0}]))
    monkeypatch.setattr(A, "FEED_USED", False)
    monkeypatch.setattr(A, "group_audit", lambda *a, **k: setattr(A, "FEED_USED", True) or pd.DataFrame())   # (the feed priced this run)
    page = R.build(con, str(tmp_path), {}, dt.date.today())
    assert "Market page in game" in page and "hourly AH snapshots" not in page


def test_last_weeks_page_gets_its_last_day(tmp_path, monkeypatch):
    con = connect(tmp_path / "p.sqlite")
    monkeypatch.setattr(R, "discover", lambda *a: type("P", (), {"addons": tmp_path})())
    built = []
    monkeypatch.setattr(R, "build", lambda con, addons, chars, week, detail=None: built.append(week) or "<html></html>")
    monday = dt.date(2026, 12, 21)
    began = dt.datetime.combine(monday, dt.time()).timestamp()
    monkeypatch.setattr(R.time, "time", lambda: began + 9 * 3600)
    old = tmp_path / "reports" / "weekly-2026-W51.html"
    old.parent.mkdir()
    old.write_text("Sunday morning")
    os.utime(old, (began - 14 * 3600,) * 2)
    cfg = {"db_path": "p.sqlite", "install_dir": None, "account": None}
    R.write_weekly(tmp_path, cfg, day=monday, con=con, once_a_day=True)
    assert built == [monday - dt.timedelta(days=7), monday]
    R.write_weekly(tmp_path, cfg, day=monday, con=con, once_a_day=True)
    assert built.count(monday - dt.timedelta(days=7)) == 1              # (written since the week ended: done)
    os.utime(old, (began - 14 * 3600,) * 2)
    monkeypatch.setattr(R.time, "time", lambda: began + 5 * 86400)       # (its "last 7 days" would be this week's by now)
    R.write_weekly(tmp_path, cfg, day=monday, con=con, once_a_day=True)
    assert built.count(monday - dt.timedelta(days=7)) == 1


def test_saved_data_cut_short_is_told_from_whole(tmp_path):
    pytest.importorskip("lupa")
    sv = tmp_path / "Goldfang.lua"
    assert dryrun.reads(None) and dryrun.reads(sv)
    sv.write_text('GoldfangDB = { ["roles"] = { ["Bank Ember"] = "bank" } }', encoding="utf-8")
    assert dryrun.reads(sv)
    sv.write_text('GoldfangDB = { ["roles"] = { ["Bank Ember"] = "ba', encoding="utf-8")
    assert not dryrun.reads(sv)


def test_saved_data_cut_short_doesnt_throw_the_new_data_away(tmp_path, monkeypatch):
    sv = tmp_path / "Goldfang.lua"
    sv.write_text("GoldfangDB = { [", encoding="utf-8")
    seen = []
    monkeypatch.setattr(dryrun, "run", lambda d, s, **k: seen.append(s) or {"errors": [], "memory_kb": {"after load": 1}})
    ok, msg = dryrun.check(tmp_path, sv, {})
    assert ok and set(seen) == {None}, msg


def test_the_auction_house_is_found_again_after_a_move_to_the_other_faction(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    house = tmp_path / "data" / "house.json"
    cfg = pipeline.load_config(tmp_path)
    con = connect(tmp_path / "player.sqlite")
    now = int(time.time())
    con.executemany("INSERT INTO addon_live (item_id, t, price, ruleset) VALUES (?,?,?,'Normal')",
                    [(3000 + k, now, 500 + k) for k in range(6)])
    con.execute("INSERT INTO addon_characters (character, faction, t, ruleset) VALUES ('Tarn Ember','H',5,'Normal')")
    feed = {"region": "us", "houses": {
        "114": {"name": "Horde Auction House", "items": {str(3000 + k): [500, 500 + k] for k in range(6)}},
        "111": {"name": "Alliance Auction House", "items": {str(3000 + k): [500, 500 + k] for k in range(6)}}}}
    find = lambda: pipeline.resolve_house(tmp_path, cfg, con, None, lambda s: None, feed, "us")   # noqa: E731
    house.write_text(json.dumps({"house_id": 114, "region": "us", "rulesets": {"PvP": {"house_id": 113}}}), encoding="utf-8")
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    assert find() == 114
    con.execute("INSERT INTO addon_characters (character, faction, t, ruleset) VALUES ('Lira Ember','A',9,'Normal')")
    assert find() == 114                                     # (one of each: as it was)
    monkeypatch.setattr(A, "gone", lambda c: {"Tarn Ember"})   # the Horde one deleted
    assert find() == 111
    assert json.loads(house.read_text(encoding="utf-8"))["faction"] == "A" and find() == 111
    assert json.loads(house.read_text(encoding="utf-8"))["rulesets"] == {"PvP": {"house_id": 113}}   # (another ruleset's stays)
    # moved, and nothing seen at the new one's auction house yet: the old one's prices aren't used meanwhile
    house.write_text(json.dumps({"house_id": 114, "region": "us"}), encoding="utf-8")
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    con.execute("DELETE FROM addon_live")
    assert find() is None and A.HOUSE_ID is None


def test_no_alerts_for_a_deleted_characters_auctions(tmp_path, monkeypatch):
    con = connect(tmp_path / "p.sqlite")
    con.executemany("INSERT INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status) VALUES (?,?,2770,1,90,'active')",
                    [("Tarn Ember", 1), ("Lira Ember", 2)])
    monkeypatch.setattr(A, "gone", lambda c: {"Lira Ember"})
    assert [a["character"] for a in alerts.your_auctions(con)] == ["Tarn Ember"]


def test_flips_come_from_the_feed_once_your_own_listings_are_old(tmp_path, monkeypatch):
    con = connect(tmp_path / "p.sqlite")
    now = int(time.time())
    con.execute("INSERT INTO ah_snapshots (snapshot_id, run_id, house_id, kind, last_modified, fetched_at, n_auctions) VALUES (1,1,?,'commodities',?,?,0)",
                (A.HOUSE_ID, now - 20 * 86400, now - 20 * 86400))
    monkeypatch.setattr(A, "FEED_FLIPS", {"at": now, "list": [], "hold": []})
    monkeypatch.setattr(O, "_feed_flips", lambda *a: "the feed's")
    assert O.flips(con, None, 0.05) == "the feed's"


def test_a_price_file_with_no_prices_leaves_the_ones_the_addon_came_with():
    import pandas as pd
    from wowgold import addon as W
    empty = pd.DataFrame(columns=["item_id", "price"])
    assert "ns.pricesAt = nil" in W.render_prices_lua(empty, {}, at=1794700000)
    assert "{at = nil," in W.render_prices_lua(empty, {}, at=1794700000, as_set=True)
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA
    lua, ns = load_addon(DATA)
    ns.pricesAt = None
    use = lua.eval("function(ns) GetCurrentRegion = function() return 1 end; "
               "ns.pricesShipped = { at = 5, us = function() return { [2589] = '40,,40,9.0' } end }; return ns.UseShippedPrices() end")
    assert use(ns) and ns.pricesSource == "snapshot"


def test_before_your_auction_house_is_known_the_regions_prices_are_yours(tmp_path, monkeypatch):
    con = connect(tmp_path / "p.sqlite")
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "FEED", {})
    monkeypatch.setattr(A, "FEED_REGION", {2589: [900.0, 40, 0.8], 2770: [500.0, 90, 0.7]})
    got = A.current_prices(con).set_index("item_id")
    assert got.at[2589, "price"] == 40 and got.at[2770, "price"] == 90
    # one item scanned at the auction house: the others keep theirs
    import pandas as pd
    monkeypatch.setattr(A, "scan_prices", lambda c: pd.DataFrame(
        [{"item_id": 2589, "api_market": 44.0, "api_min": 42.0, "listed_qty": 10, "listed_auctions": 2, "api_ts": int(time.time())}]))
    got = A._current_prices(con).set_index("item_id")
    assert got.at[2589, "api_min"] == 42 and got.at[2770, "price"] == 90


def test_a_training_step_names_the_rank_to_learn(tmp_path, monkeypatch):
    from wowgold import advisor
    monkeypatch.setattr(advisor, "levels", lambda con: {"Tarn Ember": 25})
    from wowgold import skillup
    line = {v: k for k, v in skillup.SKILL_LINES.items()}["Mining"]
    monkeypatch.setattr(A, "_skillup", lambda a: ({"TrainerRanks": {line: [(225, 5000, 125, 20)]}}, {}))
    got = advisor.opt_training(None, {"Tarn Ember": {"Mining": {"rank": 150, "max": 150}}}, "")
    assert got[0].steps == ["Tarn Ember: visit the Mining trainer for Expert (50s 00c)"]


def test_another_rulesets_auction_house_is_found_again_after_a_faction_change_too(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    house = tmp_path / "data" / "house.json"
    con = connect(tmp_path / "player.sqlite")
    now = int(time.time())
    con.executemany("INSERT INTO addon_live (item_id, t, price, ruleset) VALUES (?,?,?,'PvP')", [(3000 + k, now, 500 + k) for k in range(6)])
    con.execute("INSERT INTO addon_characters (character, faction, t, ruleset) VALUES ('Oro Ember','A',5,'PvP')")
    items = {str(3000 + k): [500, 500 + k] for k in range(6)}
    feed = {"region": "us", "houses": {"113": {"name": "Horde Auction House", "items": items}, "110": {"name": "Alliance Auction House", "items": items},
                                       "116": {"name": "Blackwater Auction House", "items": {}}}}
    find = lambda: pipeline.resolve_ruleset_houses(tmp_path, con, feed, ["PvP"], 114, lambda s: None)   # noqa: E731
    for saved, want in ((113, 110), (110, 110), (116, 116)):     # (the Horde's: found again; yours, or the neutral one: kept)
        house.write_text(json.dumps({"house_id": 114, "region": "us", "faction": "H", "rulesets": {"PvP": {"house_id": saved}}}), encoding="utf-8")
        assert find() == {"PvP": want}
    assert json.loads(house.read_text(encoding="utf-8"))["house_id"] == 114


def test_a_goal_with_no_play_measured_counts_the_routes_quest_gold():
    """a new player's Gold page read "52s of 152g, you'll earn ~0c more, on track": no projection isn't nothing short"""
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA
    lua, ns = load_addon(DATA)
    lua.execute("local ns = ...; ns.GuideGoldToCome = function() return 630000 end", ns)
    now = lambda **kw: ns.GoalNow(lua.table_from(dict({"target": 1515000, "total": 5000, "gold": 5000, "goalLevel": 40}, **kw)), "Tarn Ember")   # noqa: E731
    n = now()
    assert (n.toCome, n.short, n.measured) == (630000, 880000, False)
    n = now(projected=1200000, short=315000, rate=30000)                 # (measured: the companion's own)
    assert (n.toCome, n.short, n.measured) == (1195000, 315000, True)
    n = now(projected=1600000, short=0, rate=30000)
    assert (n.short, n.measured) == (0, True)
    assert [ns.ShortFrom(lua.table_from(x)) for x in ({"measured": True}, {"toCome": 5}, {"toCome": 0})] == \
        [" at your pace", " after your route's quests", ""]
    lua.execute("UnitLevel = function() return 45 end")                    # (past the goal's level: nothing is on the way to it)
    n = now()
    assert (n.toCome, n.short, n.measured) == (0, 0, True)
    lua.execute("UnitLevel = function() return 60 end")
    assert now(goalLevel=60, target=10000000).toCome == 630000
    route = lambda *src: lua.table_from({"route": lua.table_from({"segments": lua.table_from([lua.table_from({"source": x}) for x in src])})})   # noqa: E731
    assert not ns.RouteMeasured(route("estimate")) and not ns.RouteMeasured(route("estimate incl. ~6 nodes you pass", "estimate; gold from the best quest sections to 40 (estimate)")) and \
        ns.RouteMeasured(route("estimate", "your pace over 3.0 h")) and not ns.RouteMeasured(lua.table_from({}))


def test_gathering_trains_its_next_rank_at_the_levels_the_game_asks():
    """2026-12-22: Expert Mining was said to need level 20 and Artisan 35, crafting's levels; the game asks 10 and 25"""
    pytest.importorskip("lupa")
    from tests.test_addon_lua import load_addon
    from tests.test_opportunities import DATA
    lua, ns = load_addon(DATA)

    def due(name, rank, cap, level):
        lua.execute(f"UnitLevel = function() return {level} end")
        r = ns.ProfessionRankDue(lua.table_from({"name": name, "rank": rank, "max": cap}))
        return r.name, r.level, r.ready
    for prof in ("Mining", "Herbalism"):
        assert due(prof, 150, 150, 10) == ("Expert", 10, True) and due(prof, 150, 150, 9)[2] is False
        assert due(prof, 225, 225, 25) == ("Artisan", 25, True)
    assert due("Skinning", 150, 150, 10)[2] is True and due("Skinning", 225, 225, 25) == ("Artisan", 35, False)
    assert due("Blacksmithing", 150, 150, 19) == ("Expert", 20, False) and due("Blacksmithing", 225, 225, 35)[2] is True
    assert due("Cooking", 150, 150, 5)[1] == 0 and due("Fishing", 150, 150, 19)[1] == 20
