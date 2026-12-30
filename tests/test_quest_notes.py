"""Quest notes (2026-12-01, the play session): what a quest needs that its objectives don't say, from the Classic
server's own scripts (wowgold.questnotes), shown under the step in the Next box. Verog the Dervish only comes when you
kill Kolkar near the command tent: about 1 kill in 20."""
from wowgold import questdb as QD
from wowgold import questnotes as N
from tests.test_guide_1125 import _words_boot, DB, _QUESTS, _NPCS, _OBJECTS, _ITEMS
from tests.test_next_box import LAYOUT


def _db():
    data = {
        "creature_template": [["3395", "Verog the Dervish"], ["3397", "Kolkar Bloodcharger"], ["3273", "Kolkar Stormer"],
                              ["3465", "Gilthares Firebough"], ["5000", "Spawned Boss"]],
        "creature": [["1", "3397"], ["2", "3273"], ["3", "3465"], ["4", "5000"]],
        "creature_spawn_entry": [],
        "creature_ai_scripts": [["1", "3397", "6", "5", "53", "9005"], ["2", "3273", "6", "5", "53", "9005"]],
        "dbscripts_on_relay": [["9005", "10", "3395"], ["9006", "10", "5000"]],
        "creature_loot_template": [["3395", "5021", "-100", "0"]],
        "gameobject_loot_template": [["900", "6000", "-100", "0"]],
        "gameobject_template": [["7000", "3", "Weathered Bookcase", "900"]],
        "item_template": [["5021", "Verog's Head", "12"], ["6000", "Worn Leather Book", "12"]],
        "script_waypoint": [["3465"]],
        "creature_questrelation": [["3465", "898"]],
        "quest_template": [["851", "0", "0", "0", "5021"], ["898", "0", "0", "0", "0"], ["540", "0", "0", "0", "6000"],
                           ["903", "1800", "0", "5000", "0"]],
    }
    cols = {
        "creature_template": ["Entry", "Name"], "creature": ["guid", "id"], "creature_spawn_entry": ["guid", "entry"],
        "creature_ai_scripts": ["id", "creature_id", "event_type", "event_chance", "action1_type", "action1_param1"],
        "dbscripts_on_relay": ["id", "command", "datalong"],
        "creature_loot_template": ["entry", "item", "ChanceOrQuestChance", "mincountOrRef"],
        "gameobject_loot_template": ["entry", "item", "ChanceOrQuestChance", "mincountOrRef"],
        "gameobject_template": ["entry", "type", "name", "data1"],
        "item_template": ["entry", "name", "class"], "script_waypoint": ["Entry"],
        "creature_questrelation": ["id", "quest"],
        "quest_template": ["entry", "LimitTime", "SrcItemId", "ReqCreatureOrGOId1", "ReqItemId1"],
    }
    return data, cols


def test_notes_come_from_the_servers_own_scripts():
    out = N.derive(*_db())
    assert out[851] == ["Verog the Dervish only appears when you kill Kolkar Bloodcharger or Kolkar Stormer nearby: about "
                        "1 kill in 20 does it."]
    assert out[898] == ["An escort: Gilthares Firebough sets off when you take it. Stay close and keep them alive."]
    assert out[540] == ["Worn Leather Book comes from Weathered Bookcase, not from mobs."]
    assert out[903] == ["Timed: 30 minutes from when you take it."]                 # (5000 has a spawn of its own: no note)


def _boot_with_note(steps):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": steps}, quests=_QUESTS, npcs=_NPCS, objects=_OBJECTS,
              items=_ITEMS, notes={700: "Verog the Dervish only appears when you kill Kolkar nearby."})
    text = QD.render(db, 0)
    assert "ns.qdb.notes = {[700]=" in QD.split_text(text)[1]                    # (in the guide's file)
    from tests.test_guide_1125 import load_addon, DATA, OPP_SETUP, SETUP
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(text, "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.globals().GoldfangDB.guideSetup = L.eval("{}")
    L.globals().GoldfangDB.guideSetup[ns.PlayerName()] = True
    L.globals().GoldfangDB.guideMoney = L.eval("{}")
    L.globals().GoldfangDB.guideMoney[ns.PlayerName()] = False
    ns.GuideInvalidate()
    return L, ns


def test_the_next_box_shows_the_steps_note_under_it():
    L, ns = _boot_with_note("z400 a700 c700 t700")
    L.execute("""MOCK.log = { { id = 700, title = 'Vile Familiars', complete = false, objs = {
        { text = 'Vile Familiar Head: 0/6', finished = false } } } }""")
    ns.GuideInvalidate()
    ns.RefreshTracker()
    rows = [dict(r) for r in L.execute(LAYOUT).values()]
    assert any((r["title"] or "").startswith("Note: |r") or "Note: " in (r["title"] or "") for r in rows)
    # done, on its hand-in: no note
    L.execute("MOCK.log[1].complete = true; MOCK.log[1].objs[1].finished = true")
    ns.GuideInvalidate()
    ns.RefreshTracker()
    rows = [dict(r) for r in L.execute(LAYOUT).values()]
    assert not any("Note: " in (r["title"] or "") for r in rows)


def test_a_step_of_several_quests_shows_the_second_ones_note():
    """2026-12-26, the owner on "Loot Sceptre of Light, Loot Infused Burning Gem 0/15": "no idea what I'm doing on this
    quest". The gem's quest was the step's second"""
    L, ns = _boot_with_note("z400 a700 c700 t700")
    L.execute("""local ns = ...
      MOCK.log = { { id = 700, title = 'Vile Familiars', complete = false, objs = {
        { text = 'Vile Familiar Head: 0/6', finished = false } } } }
      ns.GuideInvalidate()
      local was = ns.GuideSteps
      ns.GuideSteps = function(...) local l = was(...); if l[1] and l[1].st then
        l[1].quests = { 699, 700 }; l[1].st = { k = 'c', q = 699, leg = l[1].st.leg } end; return l end""", ns)
    ns.RefreshTracker()
    rows = [dict(r) for r in L.execute(LAYOUT).values()]
    assert any("Verog the Dervish only appears" in (r["title"] or "") for r in rows)


def test_quests_whose_item_is_used_on_a_mob_say_how():
    assert N.used_note(1435) == ("Fight one down to about 100 health, use the Burning Gem and stand still. "
                                 "It has to die while the Burning Gem is channeling.")
    assert N.used_note(3126) == "Kill one, then use the Treant Muisek Vessel on its body."
    assert N.used_note(700) is None
    assert all(N.used_note(q) for q in N.USED_ON)
