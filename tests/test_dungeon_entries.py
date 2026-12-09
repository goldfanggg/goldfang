"""The dungeon entry limit and a rogue's pickpocketing (2026-12-08, the gold methods report, approved by the owner).

Forever lets you enter each dungeon 5 times an hour (hotfix, 20 Nov 2026); Dire Maul's wings share one count (players'
reports). Instances.lua counts your entries per character, saved, an hour at a time; the Next box says so from the 4th.
Pickpocket.lua offers rogues 58+ a Blackrock Depths lap (Details > Gold, the hour plan) and, while leveling, a quiet
"Pick Pocket first" row where the step's mobs have pockets (Quests.lua's pp, Classic's pickpocket loot)."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon
from tests.test_guide import SETUP as GUIDE_SETUP, asked
from tests.test_next_box import plain
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from wowgold import addon as W
from wowgold import questdb as QD

# a dungeon you're in: MOCK.inst = { name, instance id, the map you're on }; nil out in the world
INSTANCE = """
MOCK.inst = nil
GetInstanceInfo = function()
  local i = MOCK.inst
  if not i then return 'Kalimdor', 'none', 0, '', 0, 0, false, 1 end
  return i[1], 'party', 1, 'Normal', 5, 0, false, i[2]
end
C_Map = C_Map or {}
local best = C_Map.GetBestMapForUnit
C_Map.GetBestMapForUnit = function(u) if MOCK.inst then return MOCK.inst[3] end return best and best(u) end
"""
BRD = "{'Blackrock Depths', 230, 242}"
T0 = 1_800_000_000


def boot(setup="", db_lua=None):
    L, ns = load_addon(None, setup=INSTANCE + setup)
    if db_lua:
        L.execute("GoldfangDB = " + db_lua)
    L.execute(f"MOCK.now = {T0}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def go(L, where, at=None, reload=False):
    """zone in (a loading screen) or out; reload: a /reload where you are"""
    if at is not None:
        L.execute(f"MOCK.now = {T0 + at}")
    L.execute(f"MOCK.inst = {where or 'nil'}; MOCK.fire('PLAYER_ENTERING_WORLD', false, {'true' if reload else 'false'})")


def entries(L, ns):
    c = L.globals().GoldfangDB.inst[ns.CharKey()]
    return [str(s) for s in c.e.values()] if c else []


def lap(L, at, where=BRD, reset=True):
    """in at `at` minutes, out 5 later, reset"""
    go(L, where, at * 60)
    go(L, None, at * 60 + 300)
    if reset:
        L.execute("MOCK.fire('CHAT_MSG_SYSTEM', 'Blackrock Depths has been reset.')")


def test_each_new_run_is_an_entry_and_a_death_or_a_trip_out_is_not():
    L, ns = boot()
    lap(L, 0)
    lap(L, 10)
    assert len(entries(L, ns)) == 2
    lap(L, 20, reset=False)
    assert len(entries(L, ns)) == 3
    # in again with no reset (a death, a hearth back): the same run, not counted
    lap(L, 36)
    assert len(entries(L, ns)) == 3
    # a long time after, with no reset seen: the game will have reset it
    lap(L, 40, reset=False)
    lap(L, 90)
    assert entries(L, ns)[-2:] == [f"{T0 + 2400}:Blackrock Depths", f"{T0 + 5400}:Blackrock Depths"]
    assert all(e.endswith(":Blackrock Depths") for e in entries(L, ns))


def test_the_hour_window_and_the_row_from_the_fourth_entry():
    L, ns = boot()
    for m in (0, 10, 20):
        lap(L, m)
    assert ns.DungeonEntriesRow() is None                       # (3: quiet)
    lap(L, 30)
    L.execute(f"MOCK.now = {T0 + 48 * 60}")
    r = ns.DungeonEntriesRow()
    assert r.plain == "Blackrock Depths: 4 of 5 entries, next free in 12 min"   # (the first, at :00, frees at 1:00)
    assert not r.full
    tip = list(r.tip.values())
    assert tip[0] == "Dungeon entries this hour" and tip[1].startswith("Blackrock Depths: 4 of 5 (")
    assert "Next free at" in tip[2]
    lap(L, 50)
    r = ns.DungeonEntriesRow()
    assert r.full and r.plain.startswith("Blackrock Depths: 5 of 5 entries")
    assert ns.DungeonEntriesLeft("Blackrock Depths") == 0
    # an hour after the first, it's gone again
    L.execute(f"MOCK.now = {T0 + 61 * 60}")
    assert ns.DungeonEntriesRow().plain.endswith(": 4 of 5 entries, next free in 12 min") or ns.DungeonEntriesRow().plain.find(": 4 of 5 entries") > 0
    assert ns.DungeonEntriesLeft("Blackrock Depths") == 1


def test_a_warning_in_chat_before_the_last_entry_and_at_it():
    L, ns = boot()
    for m in (0, 10, 20, 30):
        lap(L, m)
    chat = [plain(m) for m in L.execute("return MOCK.chat").values()]
    assert any("Blackrock Depths: entry 4 of 5 this hour. One more, then the next is free at" in m for m in chat)
    lap(L, 40)
    chat = [plain(m) for m in L.execute("return MOCK.chat").values()]
    assert any("entry 5 of 5 this hour. The next is free at" in m for m in chat)


GUIDS = "UnitGUID = function(u) return MOCK.guid end; UnitExists = function() return MOCK.guid ~= nil end"


def target(L, run):
    """a creature inside, its GUID's run id `run` (nil: the game hides it)"""
    L.execute(f"MOCK.guid = {('[[Creature-0-3110-230-%d-8891-0000AAAA]]' % run) if run else 'nil'}; MOCK.fire('PLAYER_TARGET_CHANGED')")


def test_a_creatures_run_id_tells_a_new_instance_from_the_last_when_the_game_shows_it():
    L, ns = boot(GUIDS)
    go(L, BRD, 0)
    target(L, 111)
    go(L, None, 300)
    # your party leader reset it from outside (no message for you): the guards are a new instance's
    go(L, BRD, 600)
    assert len(entries(L, ns)) == 1
    target(L, 222)
    assert len(entries(L, ns)) == 2 and entries(L, ns)[-1] == f"{T0 + 600}:Blackrock Depths"
    # away 40 min and back to the same instance (the game kept it): not an entry after all
    go(L, None, 900)
    go(L, BRD, 900 + 2400)
    assert len(entries(L, ns)) == 3
    target(L, 222)
    assert len(entries(L, ns)) == 2
    assert ns.DungeonEntriesCheck()[1].endswith("run ids readable")


def test_dire_mauls_wings_share_one_count_and_each_wing_is_its_own_run():
    L, ns = boot()
    go(L, "{'Dire Maul', 429, 239}", 0)            # East
    go(L, None, 600)
    go(L, "{'Dire Maul', 429, 235}", 700)          # North: another wing, no reset: still an entry
    go(L, None, 1300)
    go(L, "{'Dire Maul - Capital Gardens', 9999, 236}", 1400)   # (West, if the game names the wing: by the name)
    L.execute("MOCK.inst = {'Dire Maul', 429, 237}; MOCK.fire('ZONE_CHANGED')")   # (down a floor: the same run)
    assert entries(L, ns) == [f"{T0}:Dire Maul", f"{T0 + 700}:Dire Maul", f"{T0 + 1400}:Dire Maul"]
    assert ns.DungeonEntriesLeft("Dire Maul") == 2
    # the shared list is data: one entry to change
    shared = ns.DungeonCap.shared
    assert shared[1].name == "Dire Maul" and list(shared[1].ids.values()) == [429]


def test_scarlet_monasterys_wings_are_each_an_entry_and_next_free_goes_by_the_limit():
    # (the review, 2026-12-08: the four wings share instance id 189; from the Armory into the Cathedral is an entry)
    L, ns = boot()
    go(L, "{'Scarlet Monastery', 189, 1001}", 0)     # the Armory
    go(L, None, 600)
    go(L, "{'Scarlet Monastery', 189, 1002}", 700)   # the Cathedral, no reset
    assert entries(L, ns) == [f"{T0}:Scarlet Monastery", f"{T0 + 700}:Scarlet Monastery"]
    # in another language, the pickpocket lap's dungeon found by its id once you've been in
    go(L, None, 1300)
    go(L, "{'Schwarzfelstiefen', 230}", 1400)
    assert ns.DungeonEntriesLeft("Blackrock Depths", None, 230) == 4
    # more than 5 counted (a reset Goldfang didn't see): the next is free when the one leaving 4 ends its hour
    db = L.globals().GoldfangDB
    c = db.inst[ns.CharKey()]
    for i, at in enumerate((100, 200, 300, 400, 500, 600)):
        c.e[len(c.e) + 1] = f"{T0 + 2000 + at}:Zul'Farrak"
    L.execute(f"MOCK.now = {T0 + 2700}")
    r = ns.DungeonEntriesRow(T0 + 2700)
    assert r.plain == "Zul'Farrak: 6 of 5 entries, next free in 52 min"   # (the 2nd, at +2200, ends at +5800)


def lua_value(v):
    """a lupa table as plain Python (for the saved data, carried to a new game session)"""
    if hasattr(v, "items"):
        d = {k: lua_value(x) for k, x in v.items()}
        if d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)):
            return [d[i] for i in range(1, len(d) + 1)]
        return d
    return v


def test_a_reload_or_a_logout_keeps_the_count_and_an_hour_on_it_goes():
    L, ns = boot()
    lap(L, 0)
    go(L, BRD, 20 * 60)
    L.execute("MOCK.fire('PLAYER_LOGOUT')")       # (a /reload inside: the saved data written)
    saved = W.to_lua({"inst": lua_value(L.globals().GoldfangDB.inst)})
    L2, ns2 = boot(db_lua=saved)
    go(L2, BRD, 20 * 60 + 30, reload=True)         # (back where you were: the same run)
    assert len(entries(L2, ns2)) == 2
    go(L2, None, 30 * 60)
    L2.execute("MOCK.fire('CHAT_MSG_SYSTEM', 'Blackrock Depths has been reset.')")
    go(L2, BRD, 31 * 60)
    assert len(entries(L2, ns2)) == 3
    # logged out for an hour and more: pruned at logout, nothing left
    go(L2, None, 45 * 60)
    L2.execute(f"MOCK.now = {T0 + 200 * 60}; MOCK.fire('PLAYER_LOGOUT')")
    assert L2.globals().GoldfangDB.inst[ns2.CharKey()] is None


def test_another_characters_entries_are_on_the_hover():
    other = W.to_lua({"inst": {"Vzi Bank - CAMWOW US1 Realm 5 PvE": {"e": [f"{T0 - 600}:Dire Maul", f"{T0 - 300}:Dire Maul"]}}})
    L, ns = boot(db_lua=other)
    for m in (0, 10, 20, 30):
        lap(L, m)
    tip = list(ns.DungeonEntriesRow().tip.values())
    assert "  Vzi Bank: Dire Maul 2" in tip
    assert any("not known yet if the limit counts each character or your whole account" in t for t in tip)


def test_the_games_too_many_message_is_recorded_and_shown():
    L, ns = boot()
    lap(L, 0)
    L.execute(f"MOCK.now = {T0 + 1200}; MOCK.fire('UI_ERROR_MESSAGE', 0, 'You have entered too many instances recently.')")
    c = L.globals().GoldfangDB.inst[ns.CharKey()]
    assert str(c.hit[1]) == f"{T0 + 1200}:1"        # (with what Goldfang had counted then)
    r = ns.DungeonEntriesRow()
    assert r.full and r.plain == "Dungeons: the game says too many, try again in 40 min"


def test_the_check_line_and_the_details_gold_section():
    L, ns = boot()
    go(L, BRD, 0)
    ok, text = ns.DungeonEntriesCheck()
    assert ok and text.startswith("Blackrock Depths 1 this hour (limit 5 per dungeon per hour); here: Blackrock Depths, instance id 230")
    check = [c for c in ns.SelfCheck().values() if c.what == "Dungeon entries"]
    assert check and check[0].detail == text
    items = L.table()
    ns.DungeonEntryItems(items)
    rows = [lua_value(x) for x in items.values()]
    assert rows[0]["header"] == "Dungeon entries" and rows[1]["title"] == "Blackrock Depths: 1 of 5 this hour"


def test_the_row_is_on_the_next_box_with_the_guide_off():
    L, ns = boot()
    for m in (0, 10, 20, 30):
        lap(L, m)
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.entriesRow")
    assert row is not None and plain(row.title.GetText(row.title)).find(": 4 of 5 entries, next free in") > 0


def test_entries_is_high_in_the_context_rows_and_pickpocket_low():
    L, ns = boot()
    order = list(ns.NextContextOrder.values())
    assert order.index("entries") < order.index("drop") and order.index("keep") < order.index("pickpocket") < order.index("goal")


# ------------------------------------------------------------------------------------------------ pickpocketing

ROGUE = """
UnitClass = function() return 'Rogue', 'ROGUE', 4 end
IsPlayerSpell = function(id) return MOCK.spells and MOCK.spells[id] or false end
"""


def boot_guide(lvl=26, steps="z400 c100 t100"):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, pp=[20, 21])
    L, ns = load_addon(DATA, setup=OPP_SETUP + GUIDE_SETUP + INSTANCE + ROGUE)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute(f"MOCK.lvl = {lvl}; MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def in_view(L, ns, *npcs):
    ns.WantedInView = L.eval("function(ids) local n = 0; for _, id in ipairs({%s}) do if ids[id] then n = n + 1 end end return n end"
                             % ",".join(map(str, npcs)))


def step(L, q=100):
    return L.eval("{ st = { k = 'c', q = %d } }" % q)


def test_quests_lua_carries_the_mobs_with_pockets():
    assert 'ns.qdb.pp = "20,21"' in QD.render(dict(DB, pp=[20, 21]), 0)
    assert 'ns.qdb.pp = ""' in QD.render(DB, 0)


def test_the_companion_lists_the_quest_mobs_classic_gives_pickpocket_loot():
    import sqlite3
    from wowgold import classicdb as C
    con = sqlite3.connect(":memory:")
    con.executescript(C.SCHEMA)
    con.executemany("INSERT INTO classic_pickpocket VALUES (?)", [(20,), (99,), (10,)])
    # (a hostile quest mob with pockets; one not in the quest data; a friendly giver)
    assert QD.pickpocket(con, DB["npcs"], {20, 21}) == [20]
    assert QD.pickpocket(sqlite3.connect(":memory:"), DB["npcs"], {20}) == []   # (an older import: none)


def test_pick_pocket_first_once_a_camp_out_of_combat_with_the_spell_known():
    L, ns = boot_guide()
    in_view(L, ns, 20)
    assert ns.PickpocketHere(step(L)) is None                  # (Pick Pocket not known)
    L.execute("MOCK.spells = { [921] = true }")
    r = ns.PickpocketHere(step(L))
    assert r.plain == "Pick Pocket first: Galak Scout"
    ns.PickpocketPlaced(r.camp)                                # (the guide box put it on screen)
    L.execute("MOCK.combat = true")
    assert ns.PickpocketHere(step(L)) is None                  # (in a fight: quiet)
    L.execute("MOCK.combat = false")
    in_view(L, ns)
    assert ns.PickpocketHere(step(L)) is None                  # (none of them in view)
    in_view(L, ns, 20)
    # a cast of Pick Pocket: that camp is done
    L.execute("MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', 'cast', 921)")
    assert ns.PickpocketHere(step(L)) is None
    # an item quest's droppers count (Grimtotem Notes from the Grimtotem Spy), shown 90 s at most
    in_view(L, ns, 21)
    L.execute("MOCK.gametime = 1000")
    r = ns.PickpocketHere(step(L, 101))
    assert r.plain == "Pick Pocket first: Grimtotem Spy"
    L.execute("MOCK.gametime = 1050")
    assert ns.PickpocketHere(step(L, 101)) is not None         # (its 90 s start once it's on screen, not before)
    ns.PickpocketPlaced(r.camp)
    L.execute("MOCK.gametime = 1141")
    assert ns.PickpocketHere(step(L, 101)) is None
    L.execute("MOCK.gametime = 1145")
    assert ns.PickpocketHere(step(L, 101)) is None             # (once: not back)


def test_not_for_other_classes_or_without_the_data():
    L, ns = boot_guide()
    L.execute("MOCK.spells = { [921] = true }")
    in_view(L, ns, 20)
    ns.qdb.pp = None
    assert ns.PickpocketHere(step(L)) is None
    ns.qdb.pp = "20"
    assert ns.PickpocketHere(step(L)) is not None
    L.execute("UnitClass = function() return 'Warrior', 'WARRIOR', 1 end")
    assert ns.PickpocketHere(step(L)) is None


def test_the_row_shows_on_the_guide_box():
    L, ns = boot_guide()
    L.execute("MOCK.spells = { [921] = true }; MOCK.log = { { id = 100, title = 'Pacify the Centaur', complete = false, objs = {} } }")
    L.execute("MOCK.fire('QUEST_LOG_UPDATE')")
    ns.GuideInvalidate()
    in_view(L, ns, 20)
    for f in ("GuideNearby", "GuideAsYouGo", "RestockLine", "PartyLines", "GuideUnneeded", "BagsRow", "GatherHereLine", "ProfKeepHere"):
        setattr(ns, f, L.eval("function() return nil end"))
    g = ns.GuideSteps(1)[1]
    assert g.st.k == "c" and g.st.q == 100
    ns.RefreshTracker()
    row = L.eval("GoldfangTracker.pickpocketRow")
    assert row is not None and plain(row.title.GetText(row.title)) == "Pick Pocket first: Galak Scout"


def test_the_brd_lap_for_a_rogue_at_58_in_details_gold_and_the_hour_plan():
    L, ns = boot_guide(lvl=57)
    L.execute("MOCK.spells = { [921] = true }")
    assert ns.PickpocketBRD() is None                          # (57: not yet)
    L.execute("MOCK.lvl = 58")
    p = ns.PickpocketBRD()
    assert p.gph == 450000 and p.left == 5 and p.own is None   # (the reported low end, 45g, till your own laps)
    items = [lua_value(x) for x in ns.GoldItems().values()]
    titles = [x.get("title") or x.get("header") for x in items]
    assert "Pick pockets in Blackrock Depths" in titles
    i = titles.index("Pick pockets in Blackrock Depths")
    assert items[i + 1]["title"] == "Reported 45-55g an hour, 70-100g with the bosses"
    assert "1. Get there" in titles and "7. Out and reset" in titles
    assert "Bloodhounds see through stealth: go round them." in titles
    assert "Fireguards (fire elementals) break stealth: keep clear." in titles
    plan = ns.HourPlan(60)
    names = [s.title for s in plan.steps.values()] + [o.title for o in plan.others.values() if o]
    assert "Pick pockets in Blackrock Depths" in names
    # the hour's entries there used up: not in the plan
    for m in (0, 15, 30, 45, 50):
        lap(L, m)
    assert ns.PickpocketBRD().left == 0
    plan = ns.HourPlan(60)
    names = [s.title for s in plan.steps.values()] + [o.title for o in plan.others.values() if o]
    assert "Pick pockets in Blackrock Depths" not in names


def test_your_own_laps_replace_the_reported_rate():
    L, ns = boot_guide(lvl=60)
    L.execute("MOCK.spells = { [921] = true }")
    me = ns.CharKey()
    db = L.globals().GoldfangDB
    db.ppSince = L.table_from({me: T0})   # (the lap first offered: level 58, Pick Pocket known)
    def minute(at, m, g):
        db.minutes[len(db.minutes) + 1] = ns.MinuteString(
            L.table_from({"t": at, "c": me, "f": 60, "m": m, "z": "Blackrock Depths", "d": 1, "g": g}))
    # 40 solo minutes in the dungeon, 40s a minute: 24g an hour
    for i in range(40):
        minute(T0 + i * 60, 4000, 1)
    # not laps: a group run there, and questing there before you could run it (the review, 2026-12-08)
    for i in range(20):
        minute(T0 + 3000 + i * 60, 90000, 5)
        minute(T0 - 5000 + i * 60, 90000, 1)
    L.execute("MOCK.gametime = 5000")
    p = ns.PickpocketBRD()
    assert p.own and p.own.mins == 40 and round(p.gph) == 240000
    assert ns.PickpocketHour().sub == "Your own laps: 24g 00s an hour"


def test_player_text_names_no_other_addon_and_says_where_the_figures_come_from():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "addon" / "Goldfang"
    for f in ("Instances.lua", "Pickpocket.lua"):
        src = (root / f).read_text(encoding="utf-8")
        for name in ("Questie", "Zygor", "RestedXP", "TradeSkillMaster", "Auctionator"):
            assert name not in src
        assert "read 2026-12-07" in src                        # (the figures' source and date, by the data)
