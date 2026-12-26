"""The companion for a player with no other addon installed (2026-12-22, the product review): gold, level, professions and
what the characters hold all from Goldfang's own save file."""
from tests.test_analytics import BAR, BRACERS, ORE, T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_addon_lua import load_addon
from wowgold import addon as W
from wowgold import advisor as V
from wowgold import analytics as A
from wowgold import groups as G
from wowgold import ingest
from wowgold import stats as S

SAVE = '''GoldfangDB = {
 ["chars"] = { ["Lira Ember - "] = { ["faction"] = "Horde", ["level"] = 30, ["t"] = %(t)d, ["ruleset"] = "Normal" },
               ["Oro Ember - "] = { ["faction"] = "Alliance", ["level"] = 12, ["t"] = %(t)d, ["ruleset"] = "Normal" } },
 ["sessions"] = {
  { ["char"] = "Lira Ember - ", ["start"] = %(a)d, ["stop"] = %(t)d, ["startMoney"] = 900000, ["stopMoney"] = 950000,
    ["startLevel"] = 30, ["stopLevel"] = 30, ["startXP"] = 100, ["stopXP"] = 9000 },
  { ["char"] = "Oro Ember - ", ["start"] = %(a)d, ["stop"] = %(t)d, ["startMoney"] = 10, ["stopMoney"] = 500000,
    ["startLevel"] = 12, ["stopLevel"] = 12, ["startXP"] = 1, ["stopXP"] = 20 },
  { ["char"] = "Lira Ember - ", ["start"] = %(b)d, ["stop"] = %(c)d, ["startMoney"] = 950000, ["stopMoney"] = 0,
    ["startLevel"] = 30, ["stopLevel"] = 1, ["startXP"] = 9000, ["stopXP"] = 0 } },
 ["profs"] = { ["Lira Ember - "] = { ["t"] = %(t)d, ["Blacksmithing"] = { 5, 75 }, ["Cooking"] = { 1, 75 } } },
 ["known"] = { ["Lira Ember - "] = { [2663] = true } },
 ["held"] = { ["Lira Ember - "] = { ["at"] = %(t)d, ["bags"] = { [2770] = 40, [2853] = 1 }, ["bank"] = { [2770] = 10 } } },
}
''' % {"t": T0 + 7200, "a": T0, "b": T0 + 8000, "c": T0 + 9000}


def _save(con, tmp_path, text=SAVE):  # noqa: F811
    sv = tmp_path / "Goldfang.lua"
    sv.write_text(text, encoding="utf-8")
    for t in ("tsm_sales", "tsm_buys", "gold_observations", "gold_log"):
        con.execute(f"DELETE FROM {t}")
    ingest.ingest_addon(con, sv)
    return sv


def test_gold_level_and_professions_come_from_goldfangs_own_save(con, addons, tmp_path, monkeypatch):  # noqa: F811
    sv = _save(con, tmp_path)
    ingest.ingest_addon(con, sv)                                      # (read again each hour: nothing twice)
    assert con.execute("SELECT COUNT(*) FROM character_xp").fetchone()[0] == 2     # (the cut-off session's level 1 isn't one)
    assert V.levels(con) == {"Lira Ember": 30, "Oro Ember": 12}
    chars = G.characters(con)
    assert chars["Lira Ember"]["Blacksmithing"] == {"rank": 5, "max": 75, "spells": set()}
    a = V.advise(con, addons, chars, "Lira Ember", dict(V.GOAL_DEFAULT, character="Lira Ember"))
    assert a["goal"]["gold"] == 950000                                # the other side's 50g can't be mailed over
    plans = W.profession_plans(con, addons, chars, known=W.known_from_game(sv))
    assert plans["Lira Ember"]["Blacksmithing"]["from"] == 5


def test_what_they_hold_is_goldfangs_count_where_no_inventory_addon_has_one(con, addons, tmp_path, monkeypatch):  # noqa: F811
    sv = _save(con, tmp_path)
    monkeypatch.setattr(A, "_goldfang_db", lambda c: ingest.load_savedvariables(sv)["GoldfangDB"])
    inv = A.inventory_value(con)
    assert {(r.location, r.item_id): r.quantity for r in inv.itertuples()} == {("bags", ORE): 40, ("bank", ORE): 10}   # (no gear: it may be bound)
    con.execute("INSERT INTO inventory_snapshots VALUES ('Lira Ember', ?, 'bags', ?, 3)", (T0, BAR))
    inv = A.inventory_value(con)
    assert {(r.location, r.item_id): r.quantity for r in inv.itertuples()} == {("bags", BAR): 3}      # the inventory addon's


def test_soulbound_things_arent_stock_and_a_count_a_day_newer_wins(con, tmp_path, monkeypatch):  # noqa: F811
    """a PC with no API key knows no item's class (the items table is empty), and an inventory addon that was removed left
    its last look behind"""
    con.execute("DELETE FROM items")
    held = {"at": T0, "bags": {ORE: 3, BRACERS: 2}, "bagsBound": {BRACERS: 1}, "bank": {BAR: 5}, "bankBound": {BAR: 5}}
    monkeypatch.setattr(A, "_goldfang_db", lambda c: {"held": {"Lira Ember - ": held}})

    def has():
        return {(r.location, r.item_id): r.quantity for r in A.inventory_value(con).itertuples()}
    assert has() == {("bags", ORE): 3, ("bags", BRACERS): 1}
    con.execute("INSERT INTO inventory_snapshots VALUES ('Lira Ember', ?, 'bags', ?, 200)", (T0 - 3600, ORE))
    assert has() == {("bags", ORE): 200}                              # (both from the same evening: the addon's)
    con.execute("UPDATE inventory_snapshots SET observed_at=?", (T0 - 90 * 86400,))
    assert has() == {("bags", ORE): 3, ("bags", BRACERS): 1}


def test_an_old_played_time_goes_with_the_level_it_was_at(con):  # noqa: F811
    con.execute("DELETE FROM character_xp")
    con.execute("INSERT INTO character_xp VALUES ('Lira Ember', ?, 10, 0, 7600, ?)", (T0 - 60 * 86400, 5 * 3600))
    was = V.leveling(con, "Lira Ember", 40)["xp_per_hour"]
    con.execute("INSERT INTO character_xp VALUES ('Lira Ember', ?, 30, 0, 100000, NULL)", (T0,))
    now = V.leveling(con, "Lira Ember", 40)
    assert now["level"] == 30 and now["xp_per_hour"] == was == V.total_xp(10, 0) / 5


def test_a_dropped_profession_goes_and_a_save_without_the_record_keeps_the_last(con, tmp_path):  # noqa: F811
    _save(con, tmp_path)
    _save(con, tmp_path, SAVE.replace('["Cooking"] = { 1, 75 }', ''))
    assert set(G.characters(con)["Lira Ember"]) == {"Blacksmithing"}
    _save(con, tmp_path, 'GoldfangDB = { ["profs"] = "x" }')
    assert set(G.characters(con)["Lira Ember"]) == {"Blacksmithing"}
    _save(con, tmp_path, 'GoldfangDB = { ["profs"] = { ["Lira Ember - "] = { ["t"] = 5 } } }')   # (every one dropped)
    assert con.execute("SELECT COUNT(*) FROM addon_professions").fetchone()[0] == 0


def test_the_addon_saves_your_professions_as_you_leave():
    lua, ns = load_addon('local _, ns = ...\nns.data = { generated = os.time(), names = {}, items = {} }')
    out = lua.eval("""function(ns)
        GetNumSkillLines, GetSkillLineInfo = function() return 1 end, function() return 'Mining', false, false, 90, 0, 0, 150 end
        ns.db = ns.db or {}
        ns.NoteProfessions()
        local r = ns.db.profs[ns.CharKey()]
        GetNumSkillLines = function() return 0 end       -- (nothing read: the last record stays)
        GetProfessions = nil
        ns.NoteProfessions()
        return r.Mining[1], r.Mining[2], ns.db.profs[ns.CharKey()] == r
    end""")(ns)
    assert tuple(out) == (90, 150, True)


def test_gold_moved_between_your_own_characters_is_not_made_or_lost(con, tmp_path):  # noqa: F811
    """2026-12-22, the second review: the sessions' ownMoney was never read, so Stats counted a move as gold lost"""
    _save(con, tmp_path, '''GoldfangDB = { ["sessions"] = {
  { ["char"] = "Lira Ember - ", ["start"] = %(a)d, ["stop"] = %(t)d, ["startMoney"] = 900000, ["stopMoney"] = 50000,
    ["ownMoney"] = -900000 } } }
''' % {"a": T0, "t": T0 + 3600})
    s = A.sessions(con).iloc[0]
    assert (s["gold_change"], s["gold_per_hour"], s["stop_money"]) == (50000, 50000, 50000)
    assert S.sessions(con)["list"][0]["g"] == 50000


def test_the_recipes_the_game_says_you_know_make_your_crafts(con, addons, tmp_path, monkeypatch):  # noqa: F811
    """a player with only Goldfang had no crafts at all, and was told to learn the ones they know"""
    sv = _save(con, tmp_path)
    monkeypatch.setattr(W, "_save_file", lambda c: sv)
    chars = W.known_characters(con, addons)
    assert chars["Lira Ember"]["Blacksmithing"]["spells"] == {2663} and chars["Lira Ember"]["Cooking"]["spells"] == set()
    m = A.crafting_margins(con, addons, chars).set_index("spell")
    assert m.at[2663, "learned_by"] == "Lira Ember" and "Lira Ember" not in m.at[2663, "learnable_by"]
    monkeypatch.setattr(W, "_save_file", lambda c: tmp_path / "gone.lua")
    assert W.known_characters(con, addons) == G.characters(con)          # (no save to read: as before)


def test_dont_smelt_only_when_the_ore_brings_in_more():
    """the auction house takes its cut of the ore too: Copper Bar at 1s 2c is worth more than Copper Ore at 1s"""
    import pandas as pd
    recipes = {1: {"reagents": [(ORE, 1)]}, 2: {"reagents": [(BAR, 1), (2771, 1)]}, 3: {"reagents": [(BAR, 1), (3857, 1)]}}

    def flags(price, qty=1, spell=1, name="Copper Bar", item=BAR, vbuy=None):
        cm = pd.DataFrame([{"spell": spell, "profession": "Mining", "mine": True, "name": name, "output_qty": qty,
                            "revenue_net": price[item] * qty * (1 - A.AH_CUT) if item in price else None}])
        return W.smelt_flags(cm, recipes, price, vbuy or {}, {ORE: "Copper Ore"})
    assert flags({ORE: 100, BAR: 102}) == [] and flags({ORE: 100, BAR: 100}) == []
    assert flags({ORE: 100, BAR: 80}) == ["|cffe06060Don't smelt:|r Copper Bar: Copper Ore sells for 19c more a bar. To sell, post that; smelt only what a craft of yours uses."]
    # two things into two Bronze Bars: worth 2s 40c, the bars 2s: 20c a bar before the cut
    f, = flags({BAR: 90, 2771: 150, 2841: 100}, 2, 2, "Bronze Bar", 2841)
    assert "Bronze Bar: what goes into it sells for 19c more a bar" in f
    # (coal comes from a vendor and sells for nothing there: its price is the bar's cost, not something to sell)
    assert "Copper Ore" not in flags({BAR: 100, 9: 110}, 1, 3, "Steel Bar", 9, {3857: 50})[0]
    assert flags({BAR: 100, 9: 160}, 1, 3, "Steel Bar", 9, {3857: 50}) == []
    assert flags({ORE: 100}) == [] and flags({BAR: 100}) == []             # (no price, nothing to say)


def test_how_many_to_make_is_in_crafts(con, addons):  # noqa: F811
    """2 a day of something made 200 at a time is one craft; it said two, 400 of them"""
    from pathlib import Path
    from tests.test_opportunities import _region
    f = Path(addons) / "SkillUpForever" / "Data" / "Recipes.lua"
    f.write_text(f.read_text(encoding="utf-8").replace(f"itemID = {BRACERS}, quantity = 1", f"itemID = {BRACERS}, quantity = 200"), encoding="utf-8")
    A._skillup.cache_clear()
    _region(con, BRACERS, DBMarket=1000, DBRegionMarketAvg=1000, DBRegionSaleAvg=1000, DBRegionSoldPerDay=40, DBRegionSaleRate=0.9)
    chars = {"Tarn Ember": {"Blacksmithing": {"rank": 105, "max": 150, "spells": {2663}}}}
    (c,) = [c for c in W.build_data(con, addons, chars)["plan"]["crafts"] if c["item"] == BRACERS]
    assert (c["suggest"], c["out"]) == (1, 200)


def test_what_they_share_is_stored(tmp_path):
    """2026-12-23, the live server: a companion with no other addon to read knew no levels, and every upload failed"""
    import json

    from server.app import Store
    from wowgold import db as D
    from wowgold import share
    save = SAVE.rstrip().removesuffix("}") + ''' ["minutes"] = { { ["c"] = "Lira Ember - ", ["t"] = %d, ["f"] = 60, ["x"] = 900, ["m"] = 120, ["z"] = "Durotar" } },
}''' % (T0 + 600)
    (tmp_path / "Goldfang.lua").write_text(save, encoding="utf-8")
    con = D.connect(tmp_path / "w.sqlite")
    ingest.ingest_addon(con, tmp_path / "Goldfang.lua")
    b = share.bundle(con)
    st = Store(tmp_path / "s.sqlite")
    assert st.accept("a1", "", json.dumps({k: v for k, v in b.items() if k[0] != "_"}).encode())[0] == 200
    assert st.con.execute("SELECT zone, band, gold, xp FROM rates").fetchall() == [("Durotar", 30, 120, 900)]
