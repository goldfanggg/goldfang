"""The memory cuts (2026-12-10, the owner: "can we look for cuts anywhere else, or optimizations?", then "do all"):
the logs the companion has copied let go of after a week; the Hoard's lookup without unpacking every set; the Details
tables sharing one pool of rows."""
import sqlite3

from tests.test_addon_lua import load_addon
from wowgold import addon as A
from wowgold import db as D


DAY = 86400


def test_the_companion_says_how_far_it_has_each_characters_logs(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    con.execute("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', 100, 60, 0, 0)")
    con.execute("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', 300, 60, 0, 0)")
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', 250, 'mob', 0, 5)")
    con.execute("INSERT INTO addon_gathered VALUES ('Lira Ember', 400, 2770, 1, 'Durotar')")
    con.execute("INSERT INTO addon_scans (t, item_id, min, qty, mode) VALUES (500, 2770, 10, 1, 'full')")
    got = A._copied(con)
    assert got["chars"] == {"Tarn Ember": {"m": 300, "l": 250}, "Lira Ember": {"g": 400}}
    assert got["scans"] == [500]
    assert A._copied(sqlite3.connect(":memory:")) == {"chars": {}, "scans": []}   # (no tables yet: nothing copied)


def test_what_the_companion_has_copied_goes_after_a_week_and_the_rest_stays():
    L, ns = load_addon(None)
    now = L.eval("MOCK.now")
    old, recent = now - 10 * DAY, now - 2 * DAY
    L.execute(f"""local ns = ...
      ns.data = {{ copied = {{ chars = {{ ['Tarn Ember'] = {{ m = {recent}, l = {recent}, g = {recent} }} }}, scans = {{ 10, 20 }} }} }}
      local db = {{
        minutes = {{ '{old};Tarn Ember - Doomhowl;60', '{recent};Tarn Ember - Doomhowl;60', '{old};Lira Ember - Doomhowl;60' }},
        loot = {{ '{old};Tarn Ember - Doomhowl;mob;5', '{now};Tarn Ember - Doomhowl;mob;5' }},
        gathered = {{ {{ t = {old}, char = 'Tarn Ember - Doomhowl', item = 2770, qty = 1 }}, {{ t = {now - 3 * DAY}, char = 'Tarn Ember - Doomhowl', item = 2770, qty = 1 }} }},
        scans = {{ {{ t = 10 }}, {{ t = 20 }}, {{ t = 30 }} }},
      }}
      ns.PruneCopied(db, {now})
      PRUNED = db""", ns)
    db = L.eval("PRUNED")
    minutes = list(db.minutes.values())
    # copied and over a week old: gone; copied but recent, and a character the companion hasn't copied: kept
    assert minutes == [f"{recent};Tarn Ember - Doomhowl;60", f"{old};Lira Ember - Doomhowl;60"]
    assert list(db.loot.values()) == [f"{now};Tarn Ember - Doomhowl;mob;5"]                 # (newer than the copy: kept)
    assert [g.t for g in db.gathered.values()] == [now - 3 * DAY]
    assert [s.t for s in db.scans.values()] == [30]                                         # (copied ones go; 30 isn't)
    # nothing copied (no companion): nothing goes
    L.execute(f"""local ns = ...; ns.data = nil
      PRUNED = {{ minutes = {{ '{old};Tarn Ember - Doomhowl;60' }} }}; ns.PruneCopied(PRUNED, {now})""", ns)
    assert len(list(L.eval("PRUNED").minutes.values())) == 1


def test_a_hoard_item_is_found_without_unpacking_every_set():
    from tests.test_hoard import boot
    L, ns = boot()
    packed = lambda: sum(1 for st in L.eval("(...).HOARD", ns).values() if L.eval("function(t) return rawget(t, 'items') ~= nil end")(st))
    first = L.eval("(...).HOARD[3].packed", ns)
    item = int(first.split("^", 1)[0])
    before = packed()
    si, e = ns.HoardLookup(item)
    assert si == 3 and e[1] == item
    assert packed() <= before + 1                        # (that set only)
    assert ns.HoardLookup(999999) is None


def test_a_quest_needing_an_item_only_a_profession_makes_is_marked_through_a_chain():
    # 2026-12-11 in game, the owner at Pixel: Warsong Supplies (6571) needs Warsong Saw Blades (16742), which Pixel's
    # quest (6581) gives for a Deadly Blunderbuss (4369): nothing drops or sells it
    from wowgold import questdb as QD
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE classic_quests (quest, title, fixed, choice, items)")
    con.executemany("INSERT INTO classic_quests VALUES (?,?,?,?,?)", [
        (6571, "Warsong Supplies", "[]", "[]", "[[16742, 1], [2589, 5]]"),
        (6581, "Warsong Saw Blades", "[[16742, 1]]", "[]", "[[4369, 1]]"),
        (7000, "A Doll", "[]", "[]", "[[12885, 1]]"),
        (7001, "Some Cloth", "[]", "[]", "[[2589, 5]]")])
    con.execute("CREATE TABLE classic_items (item, sell, quality, class, bonding)")
    con.executemany("INSERT INTO classic_items VALUES (?,?,?,?,?)",
                    [(4369, 1179, 2, 2, 2), (16742, 0, 1, 12, 4), (12885, 0, 1, 0, 4), (2589, 13, 1, 7, 0)])
    con.execute("CREATE TABLE classic_drops (item, npc, rate)")
    con.execute("INSERT INTO classic_drops VALUES (2589, 1, 0.3)")      # (cloth drops)
    quests = {6571: {"name": "Warsong Supplies"}, 7000: {"name": "A Doll"}, 7001: {"name": "Some Cloth"}}
    got = QD._crafted_needs(con, lambda k: None, quests)
    assert got == {6571: 4369}                       # (the doll is bound as a quest item: put together, not crafted)


def test_copied_sessions_turn_ins_and_deposits_go_too_but_not_sales_or_an_open_session():
    L, ns = load_addon(None)
    now = L.eval("MOCK.now")
    old = now - 20 * DAY                       # (10 days old: kept short, for the weekly card and your pace)
    L.execute(f"""local ns = ...
      ns.data = {{ copied = {{ chars = {{ ['Tarn Ember'] = {{ s = {now}, q = {now}, d = {now} }} }} }} }}
      local db = {{
        sessions = {{ {{ start = {old}, stop = {old + 60}, char = 'Tarn Ember - Doomhowl' }}, {{ start = {old}, char = 'Tarn Ember - Doomhowl' }} }},
        quests = {{ {{ t = {old}, c = 'Tarn Ember - Doomhowl', q = 1 }} }},
        deposits = {{ {{ t = {old}, char = 'Tarn Ember - Doomhowl', copper = 5 }} }},
        outcomes = {{ {{ t = {old}, r = 'sold', m = 100 }} }},
      }}
      ns.PruneCopied(db, {now})
      PRUNED = db""", ns)
    db = L.eval("PRUNED")
    assert [s.stop for s in db.sessions.values()] == [None]          # (the open one stays: it's still being played)
    assert len(list(db.quests.values())) == 0 and len(list(db.deposits.values())) == 0
    assert len(list(db.outcomes.values())) == 1                       # (two trophies count two months of sales)


def test_what_you_did_after_the_save_the_companion_read_counts_though_its_file_is_newer(tmp_path):
    """2026-12-22, the product review: the companion writes its file each hour for the prices, from the last logout's save.
    An auction that ended between the two was in neither its counts nor the addon's"""
    con = D.connect(tmp_path / "t.sqlite")
    for start, stop in ((100, 900), (1000, 2000)):
        con.execute("INSERT INTO addon_sessions (character, start, stop) VALUES ('Tarn Ember', ?, ?)", (start, stop))
    assert A._copied(con)["chars"] == {"Tarn Ember": {"s": 1000, "e": 2000}}
    L, ns = load_addon(None)
    L.execute("""local ns = ...
      ns.db = { chars = { ["Tarn Ember - Doomhowl"] = {}, ["Lira Ember - Doomhowl"] = {} },
        outcomes = { { i = 2589, t = 1900, r = "sold" }, { i = 2589, t = 2500, r = "sold" }, { i = 2589, t = 3500, r = "expired" } } }
      ns.data = { generated = 3000, items = { [2589] = { tr = 4, ok = 4 } },
        copied = { chars = { ["Tarn Ember"] = { s = 1000, e = 2000 }, ["Lira Ember"] = { e = 1500 }, ["Oro Ember"] = { e = 2900 } } } }""", ns)
    assert ns.ReadUntil() == 2000                                     # (Oro's another account's: its own save)
    assert tuple(ns.SellStats(2589)) == (6, 5, 1)
    # an older companion's file says nothing of it: since it was written, as before
    L.execute("local ns = ...; ns.data = { generated = 3000, items = ns.data.items }", ns)
    assert ns.ReadUntil() == 3000 and tuple(ns.SellStats(2589)) == (5, 4, 1)
