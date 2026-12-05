"""Fixes from the 2026-11-22 review of learning from play (Learn.lua) and the leave-out question (Guide.lua): every
spawn of a thing kept when you loot or talk to one, your quest times applied once, "bring it back" bringing it back,
the question with learning off, stalls counted only while you play (the owner: "pause the clock while you're AFK or in a
city, and use the typical stall rather than the longest"), quest times through a /reload, broken saved values, and the
Next box's question only with the guide on. Old saved values keep loading."""
from tests.test_addon_lua import load_addon
from tests.test_analytics import con  # noqa: F401  (pytest fixture)
from tests.test_guide import DATA, OPP_SETUP, SETUP, boot, current
from tests.test_quests import DB
from tests.test_learning import boot as learn_boot
from wowgold import questdb as QD

WEAPONS = [(30.0, 30.0), (35.0, 30.0), (40.0, 30.0), (30.0, 35.0), (35.0, 35.0), (40.0, 35.0)]


def chat(L):
    return "\n".join(L.eval("MOCK.chat").values())


def weapons_boot():
    """A quest to loot Abandoned Training Weapons (object 40, six spawns), from Cliffwatcher Longhorn (one spawn)."""
    quests = dict(DB["quests"])
    quests[110] = dict(DB["quests"][100], name="Training Weapons", obj={"o": [40]}, counts={40: 6}, next=None)
    db = dict(DB, quests=quests, maps={400: 1441, 17: 1413}, steps={"H": "z400 a110 c110 t110"},
              objects={40: {"name": "Abandoned Training Weapon", "zone": 400, "spawns": {400: WEAPONS}}})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.inside = false; IsIndoors = function() return MOCK.inside end
      GetNumLootItems = function() return 1 end
      GetLootSourceInfo = function() return 'GameObject-0-1-2-3-40-00001', 1 end""")
    return L, ns


def loot_at(L, x, y):
    L.execute(f"MOCK.px, MOCK.py = {x / 100}, {y / 100}; MOCK.fire('LOOT_OPENED')")


def pts(t):
    v = list(t.values())
    return [(round(v[i], 2), round(v[i + 1], 2)) for i in range(0, len(v), 2)]


# ------------------------------------------------------------------ 1. one looted object doesn't hide the rest

def test_looting_one_of_six_weapons_keeps_all_six_and_adds_one_found_elsewhere():
    L, ns = weapons_boot()
    loot_at(L, 30.0, 30.0)                                               # the first weapon, emptied
    assert L.eval("GoldfangDB.learn.obj[40]") == "400:30,30"
    assert pts(ns.QObject(40).spawns[400]) == WEAPONS                   # all six still there (it's near one of them)
    loot_at(L, 70.0, 70.0)                                               # one the data didn't have
    assert pts(ns.QObject(40).spawns[400]) == WEAPONS + [(70.0, 70.0)]
    loot_at(L, 30.4, 30.3)                                               # the first one again: one place, the newest
    assert L.eval("GoldfangDB.learn.obj[40]") == "400:70,70;400:30.4,30.3"
    for i in range(12):                                                  # the last ten kept
        loot_at(L, 50.0 + i * 2, 80.0)
    kept = L.eval("GoldfangDB.learn.obj[40]").split(";")
    assert len(kept) == 10 and kept[-1] == "400:72,80" and kept[0] == "400:54,80"
    # the guide's step still goes to the nearest spawn the data has, not to the one you emptied far off
    L.execute("GoldfangDB.learn.obj[40] = '400:30,30'; MOCK.px, MOCK.py = 0.41, 0.36")
    L.execute("MOCK.log = { { id = 110, title = 'Training Weapons', complete = false, objs = { { text = 'Abandoned Training Weapon: 1/6', finished = false } } } }")
    ns.GuideInvalidate()
    w = ns.GuideSteps(1)[1].where
    assert (w.x, w.y) != (30.0, 30.0)


def test_an_npc_the_data_has_in_one_place_is_where_you_found_it_and_indoors_is_the_newest_place():
    L, ns = learn_boot()
    L.execute("UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-10-000AB' or nil end")
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.50, 0.55; MOCK.fire('GOSSIP_SHOW')")
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.60, 0.65; MOCK.fire('GOSSIP_SHOW')")
    n = ns.QNpc(10)
    assert pts(n.spawns[400]) == [(50.0, 55.0), (60.0, 65.0)]          # the data's one place replaced (Forever moved some)
    assert n.inside is None                                              # the newest was outdoors
    L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.50, 0.55; MOCK.fire('GOSSIP_SHOW')")
    n = ns.QNpc(10)
    assert L.eval("GoldfangDB.learn.npc[10]") == "400:60,65;400:50,55:i"
    assert n.inside and list(n.insideAt.values()) == [400, 50.0, 55.0]
    # an NPC the data has in two places keeps both, with yours added when it's not by one of them
    L.execute("UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-20-000AB' or nil end")
    L.execute("MOCK.inside = false; MOCK.px, MOCK.py = 0.335, 0.395; MOCK.fire('GOSSIP_SHOW')")
    assert pts(ns.QNpc(20).spawns[400]) == [(33.0, 39.0), (34.0, 40.0)]
    L.execute("MOCK.px, MOCK.py = 0.80, 0.20; MOCK.fire('GOSSIP_SHOW')")
    assert pts(ns.QNpc(20).spawns[400]) == [(33.0, 39.0), (34.0, 40.0), (80.0, 20.0)]


def test_old_single_places_load_and_the_companion_reads_the_lists(con):  # noqa: F811
    L, ns = learn_boot()
    ns.LearnStore()
    L.execute("GoldfangDB.learn.npc[10] = '400:41.2,68.1:i'; GoldfangDB.learn.obj[40] = '400:1,2'")   # from before the lists
    n = ns.QNpc(10)
    assert n.inside and pts(n.spawns[400]) == [(41.2, 68.1)]
    L.execute("MOCK.px, MOCK.py = 0.50, 0.50; UnitGUID = function(u) return u == 'npc' and 'Creature-0-1-2-3-10-000AB' or nil end")
    L.execute("MOCK.fire('GOSSIP_SHOW')")
    assert L.eval("GoldfangDB.learn.npc[10]") == "400:41.2,68.1:i;400:50,50"
    from wowgold import ingest, share
    db = {"learn": {"npc": {3145: "400:42.9,69.2", 3146: "400:42.1,69.8:i;400:50,50"}, "obj": {40: "400:30,30;400:70,70:i"}}}
    assert ingest.ingest_learning(con, db)["learned_places"] == 5
    assert con.execute("SELECT kind, id, area, x, y, inside FROM learn_places ORDER BY kind, id, x").fetchall() == [
        ("n", 3145, 400, 42.9, 69.2, 0), ("n", 3146, 400, 42.1, 69.8, 1), ("n", 3146, 400, 50.0, 50.0, 0),
        ("o", 40, 400, 30.0, 30.0, 0), ("o", 40, 400, 70.0, 70.0, 1)]
    assert sorted(share.bundle(con)["places"])[:2] == [["n", 3145, 400, 43.0, 69.0, 0], ["n", 3146, 400, 42.0, 70.0, 1]]


def test_a_database_with_the_old_one_place_table_is_made_again(tmp_path):
    import sqlite3
    from wowgold import db as D
    path = tmp_path / "old.db"
    old = sqlite3.connect(str(path))
    old.execute("CREATE TABLE learn_places (kind TEXT NOT NULL, id INTEGER NOT NULL, area INTEGER NOT NULL, x REAL NOT NULL, "
                "y REAL NOT NULL, PRIMARY KEY (kind, id)) WITHOUT ROWID")
    old.commit()
    old.close()
    con2 = D.connect(path)
    con2.executemany("INSERT INTO learn_places (kind, id, area, x, y, inside) VALUES (?,?,?,?,?,?)",
                     [("o", 40, 400, 30.0, 30.0, 0), ("o", 40, 400, 70.0, 70.0, 1)])
    assert con2.execute("SELECT COUNT(*) FROM learn_places").fetchone()[0] == 2


# ------------------------------------------------------------------ 2. your quest times applied once

def test_quests_lua_carries_the_estimate_and_the_game_puts_your_time_on_once(monkeypatch):
    from tests.test_learning import _fast_db
    from wowgold import guide as G
    db = _fast_db(monkeypatch)
    steps = G.build_steps(dict(db, learned={500: {"times": [200.0, 200.0], "stuck": None}}), ("H",))
    est = db["quests"][500]["est"]
    assert db["quests"][500]["mins"] == round(est * 4, 1)               # planned with yours
    assert "a500" not in steps["H"].split()
    assert QD._mins(db["quests"][500]) == "%g" % est                    # Quests.lua: the estimate
    # in the game: yours held to 4x the estimate once, not 4x of 4x
    L, ns = learn_boot()
    ns.LearnStore()
    L.execute("GoldfangDB.learn.qmin[100] = '200,200'")
    assert ns.QuestMinutes(100, est) == est * 4


# ------------------------------------------------------------------ 3. bringing a left-out quest back

def test_bring_it_back_clears_every_characters_skip_and_unskip_says_it_is_left_out():
    L, ns = boot()
    ns.GuideSkip()                                                       # Tarn skips it
    L.execute("UnitName = function() return 'Lira', 'Ember' end")
    ns.GuideInvalidate()
    ns.GuideSkip()                                                       # and Lira: asked
    assert ns.GuideLeaveAsk().q == 100
    ns.GuideLeaveOut(True)
    # unskipping it: it stays out, and says where it comes back
    assert ns.GuideUnskip(100) == (False, "left out")
    assert "Pacify the Centaur is left out on all your characters (Details > Guide brings it back)" in chat(L)
    L.globals().SlashCmdList.GOLDFANG("guide reset")
    assert "1 quest is left out on all your characters (Details > Guide brings it back)" in chat(L)
    assert not ns.GuideHas(100)                                          # reset doesn't undo your Yes
    # Details > Guide's "bring it back": back on every character, Tarn's own skip too
    back = [r for r in ns.GuideItems().values() if r.pill == "left out"][0]
    back.onClick()
    assert ns.GuideHas(100)
    L.execute("UnitName = function() return 'Tarn', 'Ember' end")
    ns.GuideInvalidate()
    assert ns.GuideHas(100) and current(ns)[0][0] == "Accept Pacify the Centaur"


def test_slash_unskip_on_a_left_out_quest_does_not_say_nothing_skipped():
    L, ns = boot()
    ns.GuideSkip()
    ns.GuideLeaveOut(True, 100)
    L.execute("MOCK.chat = {}")
    L.globals().SlashCmdList.GOLDFANG("unskip")
    text = chat(L)
    assert "is left out on all your characters" in text and "nothing skipped" not in text


def test_unskipping_the_asked_quest_drops_the_question():
    L, ns = boot()
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()
    assert ns.GuideLeaveAsk().q == 100
    assert ns.GuideUnskip(100)
    assert ns.GuideLeaveAsk() is None


# ------------------------------------------------------------------ 4. the question with learning off

def test_the_question_counts_skips_with_learning_off_and_starts_from_learnings_count():
    L, ns = boot()
    L.execute("GoldfangDB.settings.learn = false")
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()
    assert ns.GuideLeaveAsk().skips == 2
    assert L.eval("GoldfangDB.guideLeftOut.n[100]") == 2
    assert L.eval("GoldfangDB.learn and GoldfangDB.learn.skip and GoldfangDB.learn.skip[100]") is None
    # saved data from before the count: Learn.lua's skips start it, so one more skip asks
    L, ns = boot()
    ns.LearnStore()
    L.execute("GoldfangDB.learn.skip[100] = 1; GoldfangDB.guideLeftOut = { out = {}, keep = {} }")
    ns.GuideSkip()
    assert ns.GuideLeaveAsk().q == 100 and ns.GuideLeaveAsk().skips == 2


# ------------------------------------------------------------------ 5. stalls: only while you play, the typical one

def test_a_stall_counts_only_while_you_play_and_the_middle_of_the_last_five_counts():
    L, ns = learn_boot()
    L.execute("MOCK.afk, MOCK.rest, MOCK.dead = false, false, false"
              "; UnitIsAFK = function() return MOCK.afk end; IsResting = function() return MOCK.rest end"
              "; UnitIsDeadOrGhost = function() return MOCK.dead end"
              "; UnitAffectingCombat = function() return true end")   # (playing: in a fight, the idle rule)

    def stall(q, minutes_played, away=0):
        ns.LearnFirst(q)
        for flag in ("afk", "rest", "dead"):                             # away, in town, a corpse run: not counted
            L.execute(f"MOCK.{flag} = true"); ns.LearnTick(away * 60); L.execute(f"MOCK.{flag} = false")
        ns.LearnTick(minutes_played * 60)
        ns.LearnFirst(999)

    stall(101, 12, away=60)
    assert L.eval("GoldfangDB.learn.stuck[101]") == "12"
    stall(101, 5, away=600)                                              # under ten minutes of play: no stall
    assert L.eval("GoldfangDB.learn.stuck[101]") == "12"
    stall(101, 30); stall(101, 14)
    assert L.eval("GoldfangDB.learn.stuck[101]") == "12,30,14" and ns.LearnedStall(101) == 14
    assert ns.QuestMinutes(101, 5) == 14                                 # the typical stall, not the longest
    for m in (40, 50, 60):
        stall(101, m)
    assert L.eval("GoldfangDB.learn.stuck[101]") == "30,14,40,50,60"    # the last five
    # learning off: nothing counted
    L.execute("GoldfangDB.settings.learn = false")
    ns.LearnFirst(102); ns.LearnTick(3600); L.execute("GoldfangDB.settings.learn = true"); ns.LearnFirst(999)
    assert L.eval("GoldfangDB.learn.stuck[102]") is None


def test_an_old_longest_stall_number_still_loads_and_starts_the_list():
    L, ns = learn_boot()
    ns.LearnStore()
    L.execute("GoldfangDB.learn.stuck[101] = 45; UnitAffectingCombat = function() return true end")   # (playing)
    assert ns.LearnedStall(101) == 45 and ns.QuestMinutes(101, 5) == 45
    ns.LearnFirst(101); ns.LearnTick(20 * 60); ns.LearnFirst(999)
    assert L.eval("GoldfangDB.learn.stuck[101]") == "45,20" and ns.LearnedStall(101) == 20


def test_the_game_and_the_companion_give_the_same_minutes(con):  # noqa: F811
    from wowgold import guide as G, ingest
    L, ns = learn_boot()
    ns.LearnStore()
    cases = [(6.0, "12,14", None), (6.0, "200", None), (6.0, "0", None), (1.0, "0", None), (None, "12", None),
             (0, "12", None), (None, "0", None), (6.0, None, "12,30,14"), (6.0, "12", "45"), (None, None, "600"),
             (6.0, "x,,12", "y")]
    for i, (est, times, stall) in enumerate(cases):
        q = 700 + i
        L.execute(f"GoldfangDB.learn.qmin[{q}] = {repr(times) if times else 'nil'}; "
                  f"GoldfangDB.learn.stuck[{q}] = {repr(stall) if stall else 'nil'}")
        game = L.eval(f"function(ns) return ns.QuestMinutes({q}, {est if est is not None else 'nil'}) end")(ns)
        ingest.ingest_learning(con, {"learn": {"qmin": {q: times} if times else {}, "stuck": {q: stall} if stall else {},
                                               "qv": 2}})
        mine = G.own_minutes(est, G.learned_quests(con).get(q))
        assert (round(game, 1) if game is not None else None) == mine, (est, times, stall, game, mine)
    assert G.own_minutes(0, {"times": [12.0, 12.0], "stuck": None}) == 12.0   # no estimate: yours, only the half-minute floor
    assert G.middle_minutes("12,30,14") == 14 and G.middle_minutes(45) == 45 and G.middle_minutes("x,") is None


# ------------------------------------------------------------------ 6. quest times through a /reload

def test_a_reload_and_a_logout_keep_the_quest_clock_counting_only_play():
    L, ns = learn_boot()
    # (your playing time: 5-second ticks while fighting, 2026-11-25's idle rule; the playing seconds are kept in the
    # saved data, so a /reload doesn't lose them)
    L.globals().Goldfang_NS = ns
    L.execute("""MOCK.gt = 1000; GetTime = function() return MOCK.gt end; UnitAffectingCombat = function() return true end
      function Play(mins) for i = 1, mins * 12 do MOCK.gt = MOCK.gt + 5; MOCK.now = MOCK.now + 5; Goldfang_NS.LearnTick(5) end end""")
    L.execute("MOCK.fire('PLAYER_ENTERING_WORLD', true, false)")        # logged in
    L.execute("MOCK.fire('QUEST_ACCEPTED', 3, 100)")
    L.execute("Play(5); MOCK.fire('PLAYER_ENTERING_WORLD', false, true)")   # a /reload
    L.execute("Play(7); MOCK.fire('QUEST_TURNED_IN', 100, 0, 0)")
    assert L.eval("GoldfangDB.learn.qmin[100]") == "12"
    L.execute("MOCK.fire('QUEST_ACCEPTED', 3, 101)")
    L.execute("Play(1); MOCK.fire('PLAYER_ENTERING_WORLD', false, false)")      # a loading screen
    L.execute("MOCK.now = MOCK.now + 600; MOCK.fire('PLAYER_ENTERING_WORLD', true, false)")      # logged out and in
    L.execute("Play(1); MOCK.fire('QUEST_TURNED_IN', 101, 0, 0)")
    # across a logout: its playing time either side (2026-11-26 review: it was thrown away, and the times leaned to
    # the short quests); the ten minutes logged out aren't in it
    assert L.eval("GoldfangDB.learn.qmin[101]") == "2"


# ------------------------------------------------------------------ 7. broken saved values

def test_broken_quest_times_are_passed_over_not_thrown_on():
    L, ns = learn_boot()
    ns.LearnStore()
    L.execute("GoldfangDB.learn.qmin[100] = 'x,14,,nan,12'; GoldfangDB.learn.qmin[101] = 'x,'"
              "; GoldfangDB.learn.stuck[100] = 'abc'; GoldfangDB.learn.stuck[101] = true")
    assert ns.LearnedMinutes(100) == 12 and ns.LearnedMinutes(101) is None
    assert ns.LearnedStall(100) is None and ns.LearnedStall(101) is None
    assert ns.Quest(100) is not None


# ------------------------------------------------------------------ 8. the Next box asks only with the guide on

def test_the_next_box_asks_only_with_the_guide_on():
    L, ns = boot()
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()
    shown = ("local t = {} for _, f in ipairs(MOCK.frames) do if f._parent == GoldfangTracker.body and f._shown and f.title "
             "then t[#t+1] = f.title:GetText() end end return table.concat(t, '\\n')")
    ns.RefreshTracker()
    assert "out from now on?" in L.execute(shown)
    L.execute("GoldfangDB.settings.guide = false")
    ns.RefreshTracker()
    assert "out from now on?" not in L.execute(shown)
    assert ns.GuideLeaveAsk() is not None                                # still asked once the guide's back on
