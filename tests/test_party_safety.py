"""Party messages from other players (2026-11-29, the security pass): shown safely, kept in range, not a flood of
redraws; and yours always fit the game's 255 bytes."""
import pytest

pytest.importorskip("lupa.lua51")

from tests.test_guide import boot, settle


def _grouped(L):
    L.execute("""MOCK.sent = {}
      IsInGroup = function() return true end; IsInRaid = function() return false end
      C_ChatInfo = C_ChatInfo or {}
      C_ChatInfo.SendAddonMessage = function(prefix, msg, chan) table.insert(MOCK.sent, msg) end""")


def test_a_party_members_escape_codes_and_huge_numbers_are_made_harmless():
    L, ns = boot()
    _grouped(L)
    evil = "G1|c|99999999999|9000|1,2c|Hi |TInterface\\Buttons\\WHITE8X8:2000:2000|t |cffff0000red|r" + chr(10) + "x" * 300
    ns.PartyReceive("Goldfang", evil[:250], "PARTY", "Grief-Realm")
    p = L.eval("function(ns) return ns.party['Grief'] end")(ns)
    assert p.level == 60 and p.q == 0
    assert "|" not in p.title and len(p.title.encode()) <= 80
    line = list(ns.PartyLines().values())[0]
    assert "|T" not in line and "|c" not in line


def test_the_same_message_again_redraws_nothing():
    L, ns = boot()
    _grouped(L)
    L.execute("MOCK.redraws = 0; local r = ns_refresh")
    L.execute("local ns = ...; local orig = ns.RefreshTracker; ns.RefreshTracker = function(...) MOCK.redraws = MOCK.redraws + 1; if orig then return orig(...) end end", ns)
    for _ in range(5):
        L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|a|103|24|5001c|Accept Elsewhere', 'PARTY', 'Ayla-Realm')")
    settle(ns)   # (one pass for them all, a frame at a time, and the box redrawn at its end)
    assert L.eval("MOCK.redraws") == 1


def test_your_message_fits_with_a_full_forty_quest_log():
    L, ns = boot()
    _grouped(L)
    L.execute("""MOCK.log = {}
      for i = 1, 40 do MOCK.log[i] = { id = 90000 + i, title = 'Q' .. i, complete = (i % 3 == 0), objs = {} } end""")
    ns.GuideInvalidate()
    m = ns.PartyMessage()
    assert len(m.encode("latin-1")) <= 250
    log = m.split("|")[4].split(",")
    assert len(log) >= 25 and not log[0].endswith("c")                      # (open quests first)


def test_text_is_cut_without_splitting_a_letter():
    L, ns = boot()
    s = "é" * 50                                                            # (2 bytes each)
    out = ns.PartyCut(s, 81)
    assert len(out) <= 81 and len(out) % 2 == 0


def test_party_sync_off_takes_nothing_in_and_lets_go_of_what_it_had():
    # (the 2026-12-08 review: with Party sync off, updates were still stored and redrew the guide)
    L, ns = boot()
    _grouped(L)
    party = lambda: L.eval("function(ns) local n = 0; for _ in pairs(ns.party) do n = n + 1 end; return n end")(ns)
    ns.PartyReceive("Goldfang", "G1|a|103|24|5001c|Accept Elsewhere", "PARTY", "Ayla-Realm")
    assert party() == 1
    row = next(r for r in ns.SettingsItems("quests").values() if r.title == "Party sync")
    row.onClick()                                   # (turned off)
    assert L.eval("GoldfangDB.settings.partySync") is False and party() == 0
    ns.PartyReceive("Goldfang", "G1|a|104|25|5001c|Accept Elsewhere", "PARTY", "Ayla-Realm")
    assert party() == 0


def test_a_log_too_long_for_one_message_is_no_word_that_you_lack_a_quest():
    # 2026-12-22, the product review: a quest cut from a full message read as not in their log, "share it"
    L, ns = boot()
    _grouped(L)
    L.execute("MOCK.log = {}; for i = 1, 40 do MOCK.log[i] = { id = 90000 + i, title = 'Q' .. i, complete = false, objs = {} } end")
    m = ns.PartyMessage()
    assert "90040" not in m
    ns.PartyReceive("Goldfang", m, "PARTY", "Lira-Realm")
    note = L.eval("function(ns) return ns.PartyNote({ k = 'c', q = 90040 }) end")
    assert note(ns) is None
    ns.PartyReceive("Goldfang", "G1|a|103|24|5001|Tarn", "PARTY", "Lira-Realm")     # (a short one is the whole log)
    assert note(ns).startswith("Lira hasn't got it")
