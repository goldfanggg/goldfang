"""Who a quest is for (2026-11-22, the owner: "definitely and cross check it for other classes"): the class, race and
profession a quest needs come through from the quest data to Quests.lua, the Quests tab offers a quest only to who can
take it, and only where it can be picked up (an NPC or object gives it, or the item that begins it is in your bags)."""
import base64
import sqlite3
import struct

from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import SETUP as QUEST_SETUP
from wowgold import classicdb as C
from wowgold import questdb as QD
from wowgold import questie as Q


# ----------------------------------------------------------------------------- a small QuestieDB_Forever.toc
def _cbor(v) -> bytes:
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        for info, fmt in ((24, ">B"), (25, ">H"), (26, ">I"), (27, ">Q")):
            if n < 256 ** struct.calcsize(fmt):
                return bytes([major << 5 | info]) + struct.pack(fmt, n)
    if v is None:
        return b"\xf6"
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, float):
        return b"\xfb" + struct.pack(">d", v)
    if isinstance(v, str):
        b = v.encode()
        return head(2, len(b)) + b
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(_cbor(x) for x in v)
    return head(5, len(v)) + b"".join(_cbor(k) + _cbor(x) for k, x in v.items())


SKY_H, SKY_A = 1 << 33, 1 << 32
HORDE = 2 | 16 | 32 | 128
# id: (scalar row, startedBy, requiredSkill): Questie's fields 1 name, 4 required level, 5 level, 6 races, 7 classes, 17 zone
QUESTS = {
    834: ({1: "Winds in the Desert", 4: 7, 5: 9, 17: 14}, [[3293]], None),            # no race mask; Classic says Horde
    2: ({1: "Sharptalon's Claw", 4: 16, 5: 20, 6: HORDE | SKY_H, 17: 331}, {3: [16305]}, None),   # begun by an item
    8249: ({1: "Junkboxes Needed", 4: 50, 5: 60, 17: -162}, [[6707]], None),          # no class mask; Classic says Rogue
    98341: ({1: "The Great Windborne Cat Spirit", 4: 20, 5: 20, 6: SKY_A | SKY_H, 17: -263}, [[11802]], None),  # druid quests
    866: ({1: "Root Samples", 4: 9, 5: 16, 17: -24}, [[3446]], [182, 1]),             # herbalism
    4641: ({1: "Your Place In The World", 4: 1, 5: 1, 6: HORDE | SKY_H, 17: 363}, [[10176]], None),  # Classic: 130
}
NPCS = {3293: ("Rezlak", "AH", 14), 6707: ("Fahrad", "AH", 1497), 11802: ("Dendrite Starblaze", "AH", 493),
        3446: ("Mebok Mizzyrix", "AH", 17), 10176: ("Kaltunk", "H", 14)}


def _addons(path):
    lines = ["## Interface: 11500"]
    put = lambda k, v: lines.append(f"## {k}: " + base64.b64encode(_cbor(v)).decode())
    for qid, (s, start, skill) in QUESTS.items():
        put(f"X-Quest-{qid}-S", s)
        put(f"X-Quest-{qid}-2", start)
        if skill:
            put(f"X-Quest-{qid}-18", skill)
    for nid, (name, f, zone) in NPCS.items():
        put(f"X-Npc-{nid}-S", {1: name, 4: 20, 5: 20, 9: zone, 13: f})
        put(f"X-Npc-{nid}-7", {zone: [[50.0, 50.0]]})
    put("X-Item-16305-S", {1: "Sharptalon's Claw"})
    (path / "QuestieDB").mkdir(parents=True)
    (path / "QuestieDB" / "QuestieDB_Forever.toc").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (path / "Questie" / "Localization" / "lookups").mkdir(parents=True)
    (path / "Questie" / "Localization" / "lookups" / "lookupZones.lua").write_text(
        '[14]="Durotar",[17]="The Barrens",[331]="Ashenvale",[363]="Valley of Trials",[1497]="Undercity",[493]="Moonglade",',
        encoding="utf-8")
    Q._meta.cache_clear(); Q._zones.cache_clear()
    return str(path)


def _classic(monkeypatch):
    """Classic's quest table (no dump imported): Winds in the Desert Horde only, Junkboxes for rogues, Your Place In The
    World for orcs and trolls (the Forever data says every Horde race: its mask is kept)."""
    monkeypatch.setattr(C, "dump_path", lambda: None)
    con = sqlite3.connect(":memory:")
    C.ensure(con)
    con.executemany("INSERT INTO classic_quests (quest, races, classes, skill, skillv) VALUES (?,?,?,?,?)",
                    [(834, 178, 0, 0, 0), (8249, 0, 8, 0, 0), (866, 255, 0, 0, 0), (4641, 130, 0, 0, 0)])
    return con


def test_build_keeps_who_can_take_each_quest(tmp_path, monkeypatch):
    """The race, class and profession limits reach Quests.lua: the Forever data's masks, Classic's where it has none
    (Winds in the Desert was offered to the Alliance), the class of a quest filed under a class's quests, a profession's
    rank, and a quest begun by an item keeps its item (it was read as no giver at all)."""
    addons = _addons(tmp_path)
    con = _classic(monkeypatch)
    db = QD.build(con, addons, set(), None, factions=("H", "A"))
    q = db["quests"]
    assert q[834]["races"] == HORDE | SKY_H                      # Classic's Horde mask, with Skyborne's Horde bit
    assert q[4641]["races"] == HORDE | SKY_H                     # the Forever data's mask kept over Classic's (130)
    assert q[8249]["cls"] == 8                                   # Classic: rogues
    assert q[98341]["cls"] == 1024                               # filed under druid quests
    assert q[866]["skill"] == (182, 1) and q[866]["races"] is None
    assert q[2]["start"] == {"n": [], "o": [], "i": [16305]}
    alliance = QD.build(con, addons, set(), None, factions=("A",))
    assert 834 not in alliance["quests"] and 866 in alliance["quests"]
    rows = QD.render(db, 0)
    assert "182:1" in rows and "ns.qdb.starts = {[14]=130" in rows


def test_classic_race_masks_read_in_the_forever_datas_bits():
    """Classic's all-races (255) and later races' bits are no limit; a whole faction gets Skyborne's bit too."""
    assert QD._classic_races(255) == 0 and QD._classic_races(0) == 0
    assert QD._classic_races(178) == HORDE | SKY_H and QD._classic_races(690) == HORDE | SKY_H   # 690: + a later race
    assert QD._classic_races(77) == (1 | 4 | 8 | 64) | SKY_A
    assert QD._classic_races(130) == 130 and QD._classic_races(16) == 16
    assert QD._skill({1: 165, 2: 10}) == (165, 10) and QD._skill(None, (356, 1)) == (356, 1) and QD._skill(None) is None


# ----------------------------------------------------------------------------- the Quests tab
def _q(name, lvl, giver, zone=400, **kw):
    start = giver if isinstance(giver, dict) else {"n": [giver], "o": [], "i": []}
    return dict({"name": name, "lvl": lvl, "req": max(1, lvl - 3), "zone": zone, "next": None, "src": None, "start": start,
                 "finish": {"n": [10], "o": [], "i": []}, "obj": {}, "pre": None, "pre1": None, "cls": None, "money": 100,
                 "xp": 100, "counts": None}, **kw)


DB = {
    "quests": {
        500: _q("Herbs Please", 26, 10, skill=(182, 50)),
        501: _q("Rogue Business", 26, 10, cls=8),
        502: _q("Druids Only", 26, 10, cls=1024),
        503: _q("Undead Business", 26, 10, races=16),
        504: _q("A Strange Claw", 26, {"n": [], "o": [], "i": [40]}),            # begun by an item
        505: _q("A Present", 26, {"n": [], "o": [60], "i": []}, zone=-22),       # begun at an object (Winter Veil)
        506: _q("Nobody Gives This", 26, {"n": [], "o": [], "i": []}),
        # another race's starting zone: for every Horde race, as the data has Deathknell's (2026-12-16: one with no race
        # there is Zephras Isle's kind, the new race's only: QuestDB.lua's NotYourStart)
        507: _q("Deathknell Errand", 10, 12, zone=154, races=2 | 16 | 32 | 128),
        509: _q("Zephras Errand", 10, 12, zone=154),
        508: _q("Valley Errand", 10, 13, zone=363),                               # your own
    },
    "npcs": {10: {"name": "Cliffwatcher Longhorn", "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(45.7, 50.7)]}},
             12: {"name": "Shadow Priest Sarvis", "min": 5, "max": 5, "zone": 85, "f": "H", "spawns": {85: [(30.0, 70.0)]}},
             13: {"name": "Kaltunk", "min": 5, "max": 5, "zone": 14, "f": "H", "spawns": {14: [(43.0, 68.0)]}}},
    "objects": {60: {"name": "Carefully Wrapped Present", "zone": 1637, "spawns": {1637: [(52.4, 69.5)]}}},
    "items": {40: {"name": "Strange Claw", "n": None, "o": None}},
    "zones": {400: "Thousand Needles", 85: "Tirisfal Glades", 14: "Durotar", 154: "Deathknell", 363: "Valley of Trials",
              1637: "Orgrimmar"},
}


def _boot(level=26, zone="Thousand Needles"):
    L, ns = load_addon(DATA, setup=OPP_SETUP + QUEST_SETUP.replace("return 26", f"return {level}")
                       .replace("return 'Thousand Needles'", f"return '{zone}'"))
    L.eval("loadstring")(QD.render(DB, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.skills = { { 'Professions', true } }
      GetNumSkillLines = function() return #MOCK.skills end
      GetSkillLineInfo = function(i) return unpack(MOCK.skills[i]) end""")
    return L, ns


def _offered(L, ns, level=26, zone="Thousand Needles"):
    ns.InvalidateQuests()
    here, other = ns.AvailableQuests(level, zone, True)
    return {q.name: (ns.ZoneName(q.where) if q.where else None) for q in list(here.values()) + list(other.values())}


def test_quests_tab_offers_a_quest_only_to_who_can_take_it():
    """An Orc Warrior with no professions and empty bags: no rogue's, druid's or Undead's quest, no herbalist's until he
    has the rank, no quest begun by an item until it's in his bags, none that nothing gives; a present under a tree says
    where the tree is."""
    L, ns = _boot()
    got = _offered(L, ns)
    assert "Rogue Business" not in got and "Druids Only" not in got and "Undead Business" not in got
    assert "Herbs Please" not in got and "A Strange Claw" not in got and "Nobody Gives This" not in got
    assert got["A Present"] == "Orgrimmar"                       # was "?": the object's zone
    L.execute("MOCK.skills[2] = { 'Herbalism', false, false, 49, 0, 0, 75 }")
    assert "Herbs Please" not in _offered(L, ns)                 # rank 49 of the 50 it needs
    L.execute("MOCK.skills[2] = { 'Herbalism', false, false, 50, 0, 0, 75 }; MOCK.counts[40] = 1")
    got = _offered(L, ns)
    assert "Herbs Please" in got and "A Strange Claw" in got


def test_another_races_starting_quests_stay_out_of_other_zones():
    """A level 8 Orc: Deathknell's quests are the Undead's start (every Horde race may take them, so they show when
    you're there), the Valley of Trials his own (under Durotar, the zone the game says he is in:
    2026-12-23)."""
    L, ns = _boot(level=8, zone="Durotar")
    got = _offered(L, ns, 8, "Durotar")
    assert got.get("Valley Errand") == "Durotar" and "Deathknell Errand" not in got
    assert "Deathknell Errand" in _offered(L, ns, 8, "Tirisfal Glades")
    assert "Zephras Errand" not in _offered(L, ns, 8, "Tirisfal Glades")              # (no race of its own: not yours)


def test_early_class_quests_are_your_races_own():
    """2026-11-25, the play-through: the level 10 warrior chains and Forever's Human hunter Taming the Beast are marked
    for any Alliance race; each is for the race whose starting zone or capital gives it, and its chain after it, so a
    Night Elf hunter isn't sent to Elwynn. A chain that sends you to another race's capital keeps you (a Gnome warlock
    to Stormwind), and later class quests, or ones given out in the world, stay open to all."""
    from wowgold import questdb as QD
    A = 1 | 4 | 8 | 64
    zones = {1: "Elwynn Forest", 2: "Stormwind City", 3: "Ironforge", 4: "Darnassus", 5: "Darkshore", 6: "Dun Morogh"}
    npcs = {10: {"spawns": {2: []}}, 11: {"spawns": {3: []}}, 12: {"spawns": {4: []}}, 13: {"spawns": {1: []}},
            14: {"spawns": {5: []}}, 15: {"spawns": {2: []}}}
    q = lambda giver, **k: {"cls": 1, "req": 10, "races": A | (1 << 32), "start": {"n": [giver], "o": [], "i": []}, **k}
    quests = {1639: q(10, next=1640), 1678: q(11, next=1680), 1683: q(12, next=1686),
              1640: q(10, pre1=[1639, 1678, 1683]), 1680: q(11, pre1=[1639, 1678, 1683]), 1686: q(12, pre1=[1639, 1678, 1683]),
              94792: q(13, cls=4),                       # (a hunter's, in Elwynn)
              500: q(11, cls=256, next=501), 501: q(15, cls=256, pre1=[500]),   # Ironforge's warlock, sent to Stormwind
              600: q(14),                                # given in Darkshore: anyone's
              700: q(10, req=20)}                        # later: anyone's
    QD._home_class_quests({"zones": zones, "npcs": npcs, "objects": {}, "quests": quests})
    r = {k: v["races"] for k, v in quests.items()}
    assert r[1639] == r[1640] == 1 and r[94792] == 1
    assert r[1678] == r[1680] == 4 | 64
    assert r[1683] == r[1686] == 8
    assert r[501] == 1 | 4 | 64          # the Gnome and Dwarf warlock keep Stormwind's
    assert r[600] == r[700] == A | (1 << 32)


def test_build_carries_the_quest_notes(tmp_path, monkeypatch):
    # (2026-12-01: the release's guide data had "ns.qdb.notes = {}": the notes must reach the export)
    addons = _addons(tmp_path)
    con = _classic(monkeypatch)
    con.execute("INSERT INTO classic_quest_notes VALUES (834, 0, 'A note.'), (834, 1, 'Timed: 5 minutes.'), (999999, 0, 'x')")
    db = QD.build(con, addons, set(), None, factions=("H", "A"))
    assert db["notes"] == {834: "A note. Timed: 5 minutes."}
    assert "ns.qdb.notes = {[834]=" in QD.split_text(QD.render(db, 0))[1]
    # (and how an item is used on a mob goes first: questnotes.USED_ON)
    monkeypatch.setitem(__import__("wowgold.questnotes", fromlist=["x"]).USED_ON, 834, ("Burning Gem", "dying"))
    db = QD.build(con, addons, set(), None, factions=("H", "A"))
    assert db["notes"][834].startswith("Fight one down to about 100 health, use the Burning Gem")
    assert db["notes"][834].endswith("channeling. A note. Timed: 5 minutes.")


def test_reputation_quests_for_some_classes_or_races_are_marked():
    whole = HORDE | SKY_H
    rep = [(76, 50)]
    quests = {1: {"lvl": 1, "rep": rep}, 2: {"lvl": 2, "rep": rep, "races": whole}, 3: {"lvl": 3, "rep": rep, "races": 16},
              4: {"lvl": 4, "rep": rep, "cls": 8}, 5: {"lvl": 5, "rep": rep, "repeat": True, "cls": 8},
              6: {"lvl": 6, "rep": [(81, 10)]}}
    assert QD.rep_rows(quests, "H") == {76: "1:50,2:50,3x:50,4x:50,5rx:50"}     # (81: fewer than three quests)
