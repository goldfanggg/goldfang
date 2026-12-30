"""Catching stutter before players feel it (2026-12-06, the owner: "is there a way we can pre-emptively do something to
detect that it will stutter?" -> "yes do all three"; the speed check missed a 13 ms spike that real play had, as its
characters carried no quest items):
  - your real state, saved at logout (addon Replay.lua: GoldfangDB.replay), played by the speed check (wowgold.replay)
  - Goldfang timing itself in game (addon Speed.lua): a moment over 5 ms noted with what it was, Details > Settings > Help > Speed and
    /gf speed list them, the companion keeps and shows them (wowgold.slowspots)"""
import json
import sys
from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import load_addon  # noqa: E402
from wowgold import dryrun as D  # noqa: E402
from wowgold import replay as R  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# the game's millisecond clock, moved by hand; a quest log, bags with quest items, a map
CLOCK = "MOCK.clock = 0; debugprofilestop = function() return MOCK.clock end\n"
GAME = """
MOCK.qlog = {}
for i = 1, 40 do
  MOCK.qlog[i] = { id = 800 + i, title = 'A Quest With A Longish Name ' .. i, level = 20, done = i % 4 == 0,
    objectives = { { text = (i % 8) .. '/8 Razormane Water Seeker slain', type = 'monster', finished = false,
      numFulfilled = i % 8, numRequired = 8 }, { text = '0/10 Prairie Wolf Paw', type = 'item', finished = false,
      numFulfilled = 0, numRequired = 10 } } }
end
C_QuestLog = { GetNumQuestLogEntries = function() return #MOCK.qlog end,
  GetInfo = function(i) local q = MOCK.qlog[i]; if q then return { title = q.title, questID = q.id, level = q.level, isHeader = false } end end,
  IsComplete = function(id) for _, q in ipairs(MOCK.qlog) do if q.id == id then return q.done end end return false end,
  GetQuestObjectives = function(id) for _, q in ipairs(MOCK.qlog) do if q.id == id then return q.objectives end end return {} end,
  GetMaxNumQuestsCanAccept = function() return 40 end }
MOCK.questItems = {}
for i = 1, 60 do MOCK.counts[5000 + i] = i; if i <= 15 then MOCK.questItems[5000 + i] = true end end
MOCK.itemSpells = { [5001] = 'Use', [5040] = 'Use' }
C_Container.GetContainerItemQuestInfo = function(bag, slot)
  local i = C_Container.GetContainerItemInfo(bag, slot)
  return { isQuestItem = i and MOCK.questItems[i.itemID] or false } end
C_Map = { GetBestMapForUnit = function() return 1413 end,
  GetPlayerMapPosition = function() return { x = 0.523, y = 0.311, GetXY = function() return 0.523, 0.311 end } end }
UnitRace = function() return 'Tauren', 'Tauren', 6 end
MOCK.level = 21
"""


def boot(clock=True, game=True):
    L, ns = load_addon(None, setup=(CLOCK if clock else "") + (GAME if game else ""))
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def py(v):
    """a Lua table as Python (arrays as lists)"""
    if lupa.lua_type(v) != "table":
        return v
    keys = list(v.keys())
    if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
        return [py(v[k]) for k in sorted(keys)]
    return {k: py(x) for k, x in v.items()}


def sv_text(name, value, depth=0):
    """the saved file as the game writes it (each array entry numbered on a line of its own), to measure its size"""
    tab = "\t" * depth
    if isinstance(value, dict):
        rows = "".join(f'{tab}\t[{json.dumps(k) if isinstance(k, str) else k}] = {sv_text(None, x, depth + 1)},\n' for k, x in value.items())
        return "{\n" + rows + tab + "}"
    if isinstance(value, list):
        rows = "".join(f"{tab}\t{sv_text(None, x, depth + 1)}, -- [{i}]\n" for i, x in enumerate(value, 1))
        return "{\n" + rows + tab + "}"
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value) if isinstance(value, str) else repr(value)


# ---------------------------------------------------------------------------------------------- replay your real state
def test_a_snapshot_of_your_real_state_is_saved_at_logout_small_and_whole():
    L, ns = boot()
    L.execute("GoldfangDB.settings.dungeonQuests = false; GoldfangDB.settings.arrow = false;"
              "GoldfangDB.guidePath = { ['Tarn Ember'] = 'all' }; GoldfangDB.dungeonPlan = { ['Tarn Ember'] = 1581 };"
              "GoldfangDB.groupChoice = { [123] = 'skip' }; GoldfangDB.settings.window = { x = 1 };"
              "GoldfangDB.dungeonLeft = { ['Tarn Ember'] = { [718] = true, [209] = true } }")
    L.execute("MOCK.fire('PLAYER_LOGOUT')")
    rep = py(L.eval("GoldfangDB.replay"))
    assert list(rep) == ["Tarn Ember - CAMWOW US1 Realm 5 PvE"]          # (the latest a character)
    s = rep["Tarn Ember - CAMWOW US1 Realm 5 PvE"]
    assert (s["level"], s["race"], s["zone"], s["map"]) == (21, "Tauren", "The Barrens", 1413)
    assert (s["x"], s["y"], s["cap"]) == (52.3, 31.1, 40) and s["t"] > 0
    # the log: each quest's id, done, level, title and objectives with their counts
    assert len(s["log"]) == 40
    assert s["log"][0] == "801;0;20;A Quest With A Longish Name 1;1/8/0:monster:1/8 Razormane Water Seeker slain;0/10/0:item:0/10 Prairie Wolf Paw"
    assert s["log"][3].startswith("804;1;")
    # the bags: each kind of item's count, whether it's a quest item (1) and has a use (2)
    bags = dict(b.split(":", 1) for b in s["bags"].split(","))
    assert len(bags) == 60 and bags["5001"] == "1:3" and bags["5015"] == "15:1" and bags["5016"] == "16:0" and bags["5040"] == "40:2"
    # the settings that change what runs, and this character's route, run and answers; not the window's place
    assert s["set"]["dungeonQuests"] is False and s["set"]["arrow"] is False and "window" not in s["set"]
    assert s["path"] == "all" and s["dungeon"] == 1581 and s["group"] == {123: "skip"}
    assert list(s["dungeonLeft"].values() if isinstance(s["dungeonLeft"], dict) else s["dungeonLeft"]) == [209, 718]   # (runs over, hand-ins left)
    # a few KB, as the game writes it (a full log of 40 and 60 kinds of item)
    size = len(sv_text("replay", rep).encode())
    assert size < 8000, size


def test_only_the_newest_characters_are_kept():
    L, ns = boot(clock=False)
    L.execute("GoldfangDB.replay = {}; for i = 1, 12 do GoldfangDB.replay['Alt' .. i .. ' - R'] = { t = time() - i * 3600 } end;"
              "GoldfangDB.replay['Old - R'] = { t = time() - 90 * 86400 }")
    L.execute("MOCK.fire('PLAYER_LOGOUT')")
    keys = set(py(L.eval("GoldfangDB.replay")))
    assert len(keys) == 8 and "Tarn Ember - CAMWOW US1 Realm 5 PvE" in keys and "Old - R" not in keys
    assert {f"Alt{i} - R" for i in range(1, 8)} <= keys


def _snapshot():
    L, ns = boot()
    L.execute("GoldfangDB.settings.arrow = false; MOCK.fire('PLAYER_LOGOUT')")
    return dict(py(L.eval("GoldfangDB.replay"))["Tarn Ember - CAMWOW US1 Realm 5 PvE"], key="Tarn Ember - CAMWOW US1 Realm 5 PvE")


def test_the_speed_check_builds_a_character_from_a_snapshot():
    snap = _snapshot()
    label, kw = R.scenario(snap)
    assert "Tauren" in label and "level 21" in label and "40 quests" in label and "15 quest items" in label
    assert "Tarn" not in label                                           # (no names: the labels go into the build's results)
    assert kw["char"] == ("Tarn", "Ember") and kw["race"] == "Tauren" and kw["level"] == 21 and kw["zone"] == "The Barrens"
    # (the one way a character's state comes in: dryrun.run(play=...))
    play = kw["play"]
    assert [e["id"] for e in play["log"][:3]] == [801, 802, 803] and play["logSize"] == 40
    assert play["log"][0]["objectives"][0] == {"have": 1, "need": 8, "done": False, "type": "monster",
                                               "text": "1/8 Razormane Water Seeker slain"}
    assert play["bags"][5001] == 1 and play["questItems"][5001] and play["usable"][5040] and 5016 not in play["usable"]
    assert play["settings"]["arrow"] is False and play["map"] == 1413 and play["dungeon"] is False
    # the test client set up from it: the log with its counts, the quest items, the map, the spot, the settings
    L = D.runtime()
    L.execute(D.GAME)
    D.identity(L, kw["char"], kw["zone"])
    L.execute("GoldfangDB = { settings = { arrow = true } }")
    D.setup_play(L, play)
    assert L.eval("#MOCK.qlog") == 40 and L.eval("MOCK.qlog[1].objectives[1].numFulfilled") == 1
    assert L.eval("MOCK.qlog[4].done") is True and L.eval("C_QuestLog.GetMaxNumQuestsCanAccept()") == 40
    n = L.eval("C_Container.GetContainerNumSlots(0)")
    quest = [L.eval(f"(function() local q = C_Container.GetContainerItemQuestInfo(0, {i}); return q.isQuestItem end)()")
             for i in range(1, n + 1)]
    assert sum(1 for q in quest if q) == 15 and L.eval("(select(12, GetItemInfo(5001)))") == 12
    assert L.eval("C_Item.GetItemSpell(5040)") and not L.eval("C_Item.GetItemSpell(5016)")
    assert L.eval("MOCK.mapID") == 1413 and abs(L.eval("MOCK.px") - 0.523) < 1e-9
    assert L.eval("GoldfangDB.settings.arrow") is False                   # (the saved settings: the snapshot's)
    # (a finished run's hand-ins: the runs over, 2026-12-07)
    L.execute("GoldfangDB.dungeonLeft = nil")
    D.setup_play(L, R.play_of(dict(snap, dungeonLeft=[718])))
    assert L.eval("GoldfangDB.dungeonLeft['Tarn Ember'][718]") is True
    # a new kind of item looted takes a slot of its own
    L.execute("MOCK.counts[2589] = 3")
    assert L.eval("C_Container.GetContainerNumSlots(0)") == n + 1
    # the play scenes' log (made from the quest data) gets the snapshot's progress
    L.execute("MOCK.campE = { { id = 801, objectives = { { numFulfilled = 0, numRequired = 8, finished = false, text = 'x' } } } };"
              " MOCK.playProgress(MOCK.campE)")
    assert L.eval("MOCK.campE[1].objectives[1].numFulfilled") == 1 and L.eval("MOCK.campE[1].title") == "A Quest With A Longish Name 1"


def test_a_snapshot_plays_in_the_test_client_without_errors():
    _, kw = R.scenario(_snapshot())
    r = D.run(D.SRC, None, **kw)
    assert r["errors"] == [], r["errors"][:2]


def test_the_speed_check_plays_the_newest_snapshots_in_the_saved_file(tmp_path, monkeypatch):
    snap = _snapshot()
    rep = {}
    for i, key in enumerate(("Tarn Ember - R", "Oro Ember - R", "Bank Ember - R")):
        rep[key] = dict({k: v for k, v in snap.items() if k != "key"}, t=snap["t"] - i * 100, level=20 + i)
    sv = tmp_path / "Goldfang.lua"
    sv.write_text("GoldfangDB = " + sv_text(None, {"replay": rep, "settings": {}}) + "\n", encoding="utf-8")
    got = R.scenarios(sv)
    assert len(got) == R.REPLAY_MAX == 2
    assert [kw["level"] for kw in got.values()] == [20, 21]               # (the newest first)
    assert [kw["char"][0] for kw in got.values()] == ["Tarn", "Oro"]
    assert R.scenarios(None) == {} and R.scenarios(tmp_path / "none.lua") == {}
    # tools/speedcheck.py measures them with its own characters, the camp and the run-around included
    sys.path.insert(0, str(ROOT / "tools"))
    import speedcheck as S
    ran = []

    def run(addon_dir, sv_, **kw):
        ran.append(kw)
        return {"work_k": {}, "worst_frame_k": {}, "busy_frames": {}, "memory_kb": {"after login": 1, "after session": 1}, "errors": []}
    monkeypatch.setattr(S.D, "run", run)
    monkeypatch.setattr(S, "scenarios", lambda sv_: {"level 60": {"level": 60}})
    out = S.measure(D.SRC, D.SRC, sv)
    assert list(out)[0] == "level 60" and len(out) == 3
    played = [k for k in ran if k.get("play")]
    assert len(played) == 2 and all(k["camp"] and k["around"] and k["play"]["log"] for k in played)


# ---------------------------------------------------------------------------------------------- Goldfang timing itself
def spots(ns):
    return {s.tag: s for s in ns.SpeedPart("show").spots().values()}


def test_a_slow_handler_is_noted_with_its_tag_and_ms_and_a_fast_one_isnt():
    L, ns = boot()
    # an event handler (Core.lua's dispatcher), the guide's own frame's handler and a named pass
    L.execute("local ns = ...; ns.handlers.PLAYER_MONEY = function() MOCK.clock = MOCK.clock + 12.34 end;"
              " ns.handlers.PLAYER_XP_UPDATE = function() MOCK.clock = MOCK.clock + 4.9 end", ns)
    L.execute("MOCK.fire('PLAYER_MONEY'); MOCK.fire('PLAYER_XP_UPDATE')")
    s = spots(ns)
    assert "PLAYER_MONEY" in s and s["PLAYER_MONEY"].worst == 12.3 and s["PLAYER_MONEY"].n == 1
    assert "PLAYER_XP_UPDATE" not in s                                    # (under 5 ms: not noted)
    w = s["PLAYER_MONEY"].w[1]
    assert w.ms == 12.3 and w.z == "The Barrens" and w.l == 40 and w.q == 15
    # a guide frame's slow update shows under the guide's name (its pass, called by name from its frame, made slow)
    L.execute("local ns = ...; ns.GuideTick = function() MOCK.clock = MOCK.clock + 9 end", ns)
    L.execute("for _, f in ipairs(MOCK.frames) do local u = f._scripts.OnUpdate; if u then u(f, 0.1) end end")
    tags = set(spots(ns))
    assert any(t.startswith("Every frame: Guide #") for t in tags), tags   # (the guide's update that called it)


def test_goldfangs_passes_are_timed_by_name():
    L, ns = boot()
    L.execute("local ns = ...; for _, k in ipairs({ 'GuidePassStep', 'RefreshTracker', 'OnBagsChanged' }) do"
              " assert(ns[k], k) end", ns)
    # the wrapped one runs the original (its answers too) and is timed
    L.execute("local ns = ...; MOCK.calls2 = 0; local t = ns.Timed('x', function(a, b) MOCK.calls2 = MOCK.calls2 + 1;"
              " MOCK.clock = MOCK.clock + 6; return a + b, 'two' end); MOCK.r1, MOCK.r2 = t(2, 3)", ns)
    assert L.eval("MOCK.r1") == 5 and L.eval("MOCK.r2") == "two" and L.eval("MOCK.calls2") == 1
    ns.RefreshTracker()
    assert "Guide box" not in spots(ns)                                    # (quick: not noted)
    # a slow Next box redraw shows as "Next box" (the clock jumps 8 ms on its second read: the wrapper's end)
    L.execute("local n = 0; debugprofilestop = function() n = n + 1; if n == 2 then MOCK.clock = MOCK.clock + 8 end"
              " return MOCK.clock end")
    ns.RefreshTracker()
    assert spots(ns)["Guide box"].worst == 8


def test_the_record_stays_bounded():
    L, ns = boot()
    for i in range(100):
        ns.SpeedPart("note").note(f"tag {i:03d}", 6 + i / 10)
    for i in range(50):
        ns.SpeedPart("note").note("tag 099", 6 + i)
    sp = ns.db.speed
    assert sp.n == 40 and len(list(sp.tags.keys())) == 40
    s = spots(ns)
    assert "tag 000" not in s and "tag 099" in s                          # (the mildest went)
    assert s["tag 099"].n == 51 and s["tag 099"].worst == 55 and len(list(s["tag 099"].w.values())) == 3
    assert [e.ms for e in s["tag 099"].w.values()] == [55, 54, 53]        # (its worst few, worst first)
    ns.SpeedPart("note").note("mild", 5.5)                                             # (full, and milder than all: not kept)
    assert "mild" not in spots(ns)


def test_a_newer_version_starts_a_tag_over():
    """2026-12-26: a stutter of 311 ms under 0.29.137 went on as 0.29.138's once the same part was over 5 ms again"""
    L, ns = boot()
    L.execute("C_AddOns = C_AddOns or {}; C_AddOns.GetAddOnMetadata = function(_, k) return k == 'Version' and MOCK.version or nil end")
    note = ns.SpeedPart("note").note
    L.execute("MOCK.version = '0.29.137'")
    for ms in (311, 6, 7, 8):
        note("Guide box", ms)
    note("Map pins", 20)
    assert spots(ns)["Guide box"].v == "0.29.137" and spots(ns)["Guide box"].n == 4
    L.execute("MOCK.version = '0.29.138'")
    note("Guide box", 5.5)                                                 # (milder than all it had: still the new one's)
    r = spots(ns)["Guide box"]
    assert (r.v, r.worst, r.n, len(list(r.w.values()))) == ("0.29.138", 5.5, 1, 1)
    assert spots(ns)["Map pins"].v == "0.29.137" and spots(ns)["Map pins"].worst == 20   # (not seen since: the old one's)


def test_details_speed_lists_them_and_resets():
    L, ns = boot()
    ns.SpeedPart("note").note("QUEST_LOG_UPDATE", 13.2)
    ns.SpeedPart("note").note("QUEST_LOG_UPDATE", 9)
    ns.SpeedPart("note").note("Guide box", 6.1)
    ns.ShowDetails("speed")
    rows = list(L.eval("GoldfangCurrentItems()").values())
    titles = [r.title for r in rows if r.title]
    assert titles[:2] == ["QUEST_LOG_UPDATE", "Guide box"] and titles[-1] == "Reset the list"
    q = rows[[r.title for r in rows].index("QUEST_LOG_UPDATE")]
    assert q.value == "13.2 ms" and q.sub.startswith("2 times, last just now")
    assert "13.2 ms just now: The Barrens" in q.tip and "40 quests, 15 quest items" in q.tip
    # reachable by clicking: Details > Settings > Help has a row that opens it (no sidebar button: memory at login)
    help_rows = [r for r in ns.SettingsItems("help").values() if r.title and r.title.startswith("Speed")]
    assert len(help_rows) == 1
    ns.ShowDetails("today")
    help_rows[0].onClick(help_rows[0])
    assert ns.DetailsIs("speed") and L.eval("GoldfangDetailsFrame.buttons.speed") is None
    assert "Speed" in L.eval("GoldfangDetailsFrame.title:GetText()")
    rows = list(L.eval("GoldfangCurrentItems()").values())
    rows[-1].onClick(rows[-1])
    rows = list(L.eval("GoldfangCurrentItems()").values())
    assert [r.title for r in rows if r.title] == ["Reset the list"] and rows[1].text.startswith("None since")


def test_gf_speed_prints_the_worst_few():
    L, ns = boot()
    for i in range(7):
        ns.SpeedPart("note").note(f"spot {i}", 6 + i)
    L.execute("MOCK.chat = {}; SlashCmdList.GOLDFANG('speed')")
    chat = list(L.eval("MOCK.chat").values())
    assert "7 slow spots" in chat[0] and len(chat) == 6 and "spot 6: 12.0 ms, 1 time" in chat[1] and "The Barrens" in chat[1]
    L.execute("MOCK.chat = {}; SlashCmdList.GOLDFANG('speed reset'); SlashCmdList.GOLDFANG('speed')")
    chat = list(L.eval("MOCK.chat").values())
    assert "cleared" in chat[0] and "nothing over 5 ms" in chat[1]


def test_timing_costs_a_few_instructions_a_call():
    # the speed check counts the work in Lua instructions: a timed call costs its two clock reads and a compare (here
    # the clock is a Lua function, counted too; the game's is the client's own)
    L, ns = boot()
    count = L.eval("""function(fn, n)
      local k = 0
      debug.sethook(function() k = k + 1 end, '', 1)
      for i = 1, n do fn(i) end
      debug.sethook()
      return k end""")
    bare = L.eval("function(i) return i end")
    timed = ns.Timed("x", bare)
    per = (count(timed, 1000) - count(bare, 1000)) / 1000
    assert per < 30, per
    # without the client's clock nothing is wrapped
    L2, ns2 = load_addon(None)
    assert L2.execute("local ns = ...; local f = function() end; return ns.Timed('x', f) == f", ns2) is True


# ---------------------------------------------------------------------------------------------- frames made later
def _late(L, ns):
    """the look Core.lua makes once a second (its frame's update, a second on): Goldfang's frames made since, wrapped"""
    L.execute("MOCK.gametime = MOCK.gametime + 1.1; for _, f in ipairs(MOCK.frames) do local u = f._scripts.OnUpdate;"
              " if u then u(f, 1.1) end end")


def test_goldfangs_frames_made_later_are_timed_and_no_other_addons():
    L, ns = boot()
    n = L.eval("#MOCK.frames")
    # Goldfang's made after load: a named one, one on it (an event), one on that (an update); another addon's named one,
    # an unnamed one on the screen, and one made on another addon's frame
    L.execute("""
      local function slow(ms) return function() MOCK.clock = MOCK.clock + ms end end
      MOCK.late = CreateFrame("Frame", "GoldfangLateWindow", UIParent)
      MOCK.late:SetScript("OnUpdate", slow(7))
      MOCK.lateKid = CreateFrame("Frame", nil, MOCK.late)
      MOCK.lateKid:RegisterEvent("BAG_UPDATE_DELAYED"); MOCK.lateKid:SetScript("OnEvent", slow(8))
      MOCK.lateGrandkid = CreateFrame("Button", nil, MOCK.lateKid)
      MOCK.lateGrandkid:SetScript("OnUpdate", slow(9))
      MOCK.otherFn = slow(20)
      MOCK.other = CreateFrame("Frame", "SomeOtherAddonFrame", UIParent); MOCK.other:SetScript("OnUpdate", MOCK.otherFn)
      MOCK.loose = CreateFrame("Frame", nil, UIParent); MOCK.loose:SetScript("OnUpdate", MOCK.otherFn)
      MOCK.otherKid = CreateFrame("Frame", nil, MOCK.other); MOCK.otherKid:SetScript("OnUpdate", MOCK.otherFn)
    """)
    assert L.eval("MOCK.late._scripts.OnUpdate") is not None
    _late(L, ns)
    # (the update above ran them all once: Goldfang's three timed, under the window's name; the others' not)
    s = spots(ns)
    assert s["GoldfangLateWindow"].worst == 7 and s["Every frame: GoldfangLateWindow (part)"].worst == 9, set(s)
    L.execute("MOCK.fire('BAG_UPDATE_DELAYED')")
    assert spots(ns)["BAG_UPDATE_DELAYED"].worst == 8
    assert not any(t.startswith("SomeOther") or "20" in str(v.worst) for t, v in spots(ns).items())
    for f in ("MOCK.other", "MOCK.loose", "MOCK.otherKid"):     # (never changed: their own scripts, their own SetScript)
        assert L.eval(f + "._scripts.OnUpdate == MOCK.otherFn") and L.eval(f"rawget({f}, 'SetScript')") is None, f
    # a script set later on one of Goldfang's is timed too (the minimap button's drag); one of another addon's isn't
    L.execute("MOCK.late:SetScript('OnUpdate', function() MOCK.clock = MOCK.clock + 11 end); MOCK.late._scripts.OnUpdate(MOCK.late, 0.1)")
    assert spots(ns)["GoldfangLateWindow"].worst == 11
    L.execute("MOCK.late:SetScript('OnUpdate', nil)")
    assert L.eval("MOCK.late._scripts.OnUpdate") is None
    L.execute("MOCK.other:SetScript('OnUpdate', MOCK.otherFn)")
    assert L.eval("MOCK.other._scripts.OnUpdate == MOCK.otherFn")
    # the frames looked at once: the next look walks only what's new since
    assert L.eval("#MOCK.frames") > n


def test_every_goldfang_frame_with_an_update_or_event_is_timed_after_play():
    # the frames Goldfang made at login and as you play (the Next box, the arrow, a toast, the coin shower, the Details
    # window): after a look, each with an update or an event script is timed
    L, ns = boot()
    L.execute("local ns = ...; ns.FunToast('Hi', 'there'); ns.Jackpot('Gold', 999999);"
              " if ns.ArrowTarget then ns.ArrowTarget({ x = 50, y = 50, map = 1413 }, 'Here', 'why') end", ns)
    ns.ShowDetails("speed")
    _late(L, ns)
    _late(L, ns)
    loose = L.execute("""
      local out = {}
      local function goldfangs(f)
        for _ = 1, 10 do
          if not f then return false end
          local n = f._name
          if n then return n:find('^Goldfang') ~= nil end
          f = f._parent
        end
      end
      for i, f in ipairs(MOCK.frames) do
        local s = f._scripts
        if goldfangs(f) and (s.OnUpdate or s.OnEvent) and rawget(f, 'SetScript') == nil then
          out[#out + 1] = (f._name or ('#' .. i)) end
      end
      return out""")
    assert list(loose.values()) == []
    named = L.execute("local t = {} for _, k in ipairs({ 'GoldfangTracker', 'GoldfangToast', 'GoldfangCoinShower' }) do"
                      " t[#t + 1] = _G[k] and rawget(_G[k], 'SetScript') ~= nil end return t")
    assert list(named.values()) == [True, True, True]


def test_a_frame_made_in_a_fight_is_timed_after_it():
    L, ns = boot()
    L.execute("MOCK.combat = true; MOCK.f = CreateFrame('Frame', 'GoldfangFightFrame', UIParent);"
              " MOCK.f:SetScript('OnUpdate', function() MOCK.clock = MOCK.clock + 6 end)")
    ns.SpeedLate()
    assert L.eval("rawget(MOCK.f, 'SetScript')") is None
    L.execute("MOCK.combat = false")
    ns.SpeedLate()
    L.execute("MOCK.f._scripts.OnUpdate(MOCK.f, 0.1)")
    assert spots(ns)["GoldfangFightFrame"].worst == 6


def test_looking_for_new_frames_and_timing_an_update_cost_little():
    L, ns = boot()
    _late(L, ns)
    count = L.eval("""function(fn, n, ...)
      local k = 0
      debug.sethook(function() k = k + 1 end, '', 1)
      for i = 1, n do fn(...) end
      debug.sethook()
      return k end""")
    # no new frames: one call (and the fight check); here both are Lua, the mock's, counted too (the game's are its own)
    mock = count(L.eval("function() InCombatLockdown(); EnumerateFrames(MOCK.frames[#MOCK.frames]) end"), 100) / 100
    per = count(ns.SpeedLate, 100) / 100 - mock
    assert per < 20, per
    # an update timed: two clock reads and a compare, no extra arguments (it runs every frame)
    bare = L.eval("function(self, dt) return dt end")
    timed = ns.SpeedPart("wrap").update("x", bare)
    per = (count(timed, 1000, None, 0.1) - count(bare, 1000, None, 0.1)) / 1000
    assert per < 25, per
    src = (ROOT / "addon" / "Goldfang" / "Speed.lua").read_text(encoding="utf-8")
    body = src[src.index("function P.update("):src.index("P.wrapped[w] = true", src.index("function P.update("))]
    assert "..." not in body and "function(self, dt)" in body


def test_a_slow_moment_keeps_your_level():
    L, ns = boot()
    ns.SpeedPart("note").note("QUEST_LOG_UPDATE", 13.2)
    w = spots(ns)["QUEST_LOG_UPDATE"].w[1]
    assert w.lv == 21 and "The Barrens, level 21" in ns.SpeedPart("show").doing(w)


# ---------------------------------------------------------------------------------------------- the companion
def test_the_companion_keeps_the_slow_moments_and_shows_the_worst(tmp_path):
    from wowgold.db import connect
    from wowgold.ingest import ingest_addon
    from wowgold import slowspots as SL
    sv = tmp_path / "Goldfang.lua"
    sv.write_text("""GoldfangDB = { ["speed"] = { ["since"] = 1795900000, ["n"] = 2, ["tags"] = {
      ["QUEST_LOG_UPDATE"] = { ["n"] = 83, ["worst"] = 13.2, ["total"] = 500, ["last"] = 1795900100, ["v"] = "0.29.39",
        ["w"] = { { ["ms"] = 13.2, ["t"] = 1795900100, ["z"] = "The Barrens", ["c"] = 1, ["l"] = 36, ["q"] = 15 } } },
      ["Guide box"] = { ["n"] = 1, ["worst"] = 6.1, ["last"] = 1795900000 },
      ["broken"] = "x" } } }""", encoding="utf-8")
    con = connect(tmp_path / "c.sqlite")
    stats = ingest_addon(con, sv)
    assert stats["slow_spots"] == 2 and stats["slow_worst"] == "QUEST_LOG_UPDATE 13.2 ms (83x)"
    top = SL.top(con)
    assert [(r["tag"], r["worst"], r["n"]) for r in top] == [("QUEST_LOG_UPDATE", 13.2, 83), ("Guide box", 6.1, 1)]
    assert SL.words(top) == "QUEST_LOG_UPDATE 13.2 ms (83 times) · Guide box 6.1 ms (once)"
    doing = json.loads(con.execute("SELECT doing FROM addon_slow WHERE tag='QUEST_LOG_UPDATE'").fetchone()[0])
    assert doing == [{"ms": 13.2, "t": 1795900100, "z": "The Barrens", "c": 1, "l": 36, "q": 15}]
    # reset in game: cleared here too; an older addon's file (no list): kept as it was
    sv.write_text('GoldfangDB = { ["speed"] = { ["tags"] = {} } }', encoding="utf-8")
    ingest_addon(con, sv)
    assert SL.top(con) == []
    con.execute("INSERT INTO addon_slow VALUES ('x', 7, 1, 0, NULL, '[]')")
    sv.write_text('GoldfangDB = { ["settings"] = {} }', encoding="utf-8")
    ingest_addon(con, sv)
    assert len(SL.top(con)) == 1
    # shared with error reports (2026-12-06; tests/test_slow_share.py: what's sent and the server)
    from wowgold import share
    assert [k for k, (_, kinds) in share.PARTS.items() if "slow" in kinds] == ["errors"]


def test_the_companion_window_no_longer_shows_them(tmp_path, monkeypatch):
    """2026-12-19, the owner: "I don't think this slow piece should be displayed in the companion app": the slow moments
    still go up with sharing (errors), the window doesn't list them"""
    from wowgold import companion as C
    from wowgold.db import connect
    from wowgold.pipeline import load_config
    from wowgold import slowspots as SL
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    monkeypatch.setattr(C, "autostart", lambda on: None)
    api = C.Api(tmp_path, C.Tray(tmp_path))
    con = connect(tmp_path / load_config(tmp_path)["db_path"])
    SL.ingest(con, {"speed": {"tags": {"QUEST_LOG_UPDATE": {"n": 83, "worst": 13.2, "last": 1}}}})
    con.commit()
    assert "slow" not in api.state()
    assert SL.top(con, 3)[0]["tag"] == "QUEST_LOG_UPDATE"     # (still kept, for sharing)
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    assert 'id="slowline"' not in page and "S.slow" not in page


def test_the_look_for_new_frames_takes_a_millisecond_at_most_and_goes_on_from_there():
    # 2026-12-07 in game, the owner after handing in a quest: "Every frame: Goldfang #4" (Core.lua's once-a-second look,
    # ns.SpeedLate) 92.9 ms, 6 times: other addons made hundreds of frames at once and one look walked them all. Now a
    # look stops at LATE_MS and the next one, a second later, goes on from there
    L, ns = boot()
    L.execute("""
      for i = 1, 3000 do CreateFrame("Frame", nil, UIParent) end   -- (another addon's, all at once)
      MOCK.lateWin = CreateFrame("Frame", "GoldfangLaterStill", UIParent)
      MOCK.lateWin:SetScript("OnUpdate", function() MOCK.clock = MOCK.clock + 6 end)
      local walk = EnumerateFrames
      EnumerateFrames = function(f) MOCK.clock = MOCK.clock + 0.002; return walk(f) end   -- (2 us a frame looked at)
    """)
    looks = 0
    while L.eval("rawget(MOCK.lateWin, 'SetScript') == nil") and looks < 20:
        t0 = L.eval("MOCK.clock")
        ns.SpeedLate()
        looks += 1
        assert L.eval("MOCK.clock") - t0 < 1.2                    # (a millisecond, and the frames to the next clock read)
    assert 3 <= looks < 20                                        # (a few looks to get through them all)
    L.execute("MOCK.lateWin._scripts.OnUpdate(MOCK.lateWin, 0.1)")
    assert spots(ns)["GoldfangLaterStill"].worst == 6             # (and the window made after them is timed)
