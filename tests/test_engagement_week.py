"""Batch 3 of the engagement review (2026-12-15, the owner: "yes start batch 3"): a weekly card made for a screenshot,
and class farms with your own measured rate (Goldfang's own log, without the companion) and a card when it beats what
players report."""
import calendar

import pytest

pytest.importorskip("lupa.lua51")
from tests.test_fun import boot, chat   # noqa: E402
from tests.test_goldmethods import _boot, _rows   # noqa: E402

DAY = 86400

WEEK = """local ns = ...
C_DateAndTime = { GetSecondsUntilWeeklyReset = function() return 3 * 86400 end }   -- (the reset 4 days ago)
local me, now = ns.CharKey(), MOCK.now
local r = now - 4 * 86400                                    -- last week: r - 7 days to r
GoldfangDB.sessions = {
  { char = me, start = r - 6 * 86400, stop = r - 6 * 86400 + 3600, fieldMoney = 50000 },
  { char = me, start = r - 5 * 86400, stop = r - 5 * 86400 + 1800, fieldMoney = 20000 },
  { char = me, start = now - 86400, stop = now - 80000, fieldMoney = 999999 },        -- (this week: not last week's)
}
GoldfangDB.outcomes = { { t = r - 6 * 86400, c = me, r = 'sold', m = 30000 } }
GoldfangDB.levelsUp = { { t = r - 6 * 86400, c = me, l = 23 } }
GoldfangDB.hourRuns = { { t = r - 6 * 86400, c = me, mins = 60, paid = true }, { t = r - 5 * 86400, c = me, mins = 60 } }
local st = ns.HOARD[1]
local e = st.items[1]
GoldfangDB.hoard = { [e[1]] = { t = r - 5 * 86400, c = me } }
GoldfangDB.trophies = { [ns.TROPHIES[1].id] = { t = r - 6 * 86400, c = me } }
GoldfangDB.weekCard = nil
MOCK.chat = {}
return e[2], e[3], ns.TROPHIES[1].title
"""


def rows(f):
    return [(str(r[1]), str(r[2])) for r in f.rowsShown.values()]


def test_the_weekly_card_shows_last_week_once_at_login():
    L, ns = boot()
    name, odds, trophy = L.execute(WEEK, ns)
    assert ns.WeekCheck() is True
    f = L.execute("local ns = ...; return ns.WeekShown()", ns)
    assert f is not None
    got = dict(rows(f))
    assert got["Earned out in the world"] == "7g"                       # (5g + 2g; this week's 99g isn't in it)
    assert got["Auction house sales"] == "1 for 3g"
    assert got["Best session"] == "5g in 1 h"
    assert got["Levels gained"] == "1"
    assert got["Timed gold plans that paid"] == "1 of 2"
    assert got["Hoard find"].startswith(str(name)) and "1 in " in got["Hoard find"]
    assert got["Trophy"] == str(trophy)
    line = str(f.line)
    assert line.startswith("My week with Goldfang: earned 7g out in the world, sold 1 auction for 3g, best session 5g")
    assert line.endswith("goldfang.gg") and ns.CharKey() not in line and ns.PlayerName() not in line   # (no name)
    # once a week
    L.execute("local ns = ...; ns.WeekShown():Hide()", ns)
    assert ns.WeekCheck() is None and L.execute("local ns = ...; return ns.WeekShown()", ns) is None
    # Details > Trophies shows it again
    row = next(x for x in ns.TrophyItems().values() if x.title == "Last week's card")
    row.onClick()
    assert L.execute("local ns = ...; return ns.WeekShown()", ns) is not None


def test_the_weekly_card_waits_for_the_welcome_and_stays_off_when_asked():
    L, ns = boot()
    L.execute(WEEK, ns)
    L.execute("GoldfangWhatsNewFrame = { IsShown = function() return true end }")
    assert ns.WeekCheck() is False                                       # (What's new is up: a moment later)
    L.execute("GoldfangWhatsNewFrame = nil")
    assert ns.WeekCheck() is True
    L.execute(WEEK, ns)
    L.execute("GoldfangDB.settings.weekCard = false")
    assert ns.WeekCheck() is None


def test_an_empty_week_shows_no_card_and_isnt_tried_again():
    L, ns = boot()
    L.execute("""C_DateAndTime = { GetSecondsUntilWeeklyReset = function() return 86400 end }
      GoldfangDB.sessions = {}; GoldfangDB.outcomes = {}; GoldfangDB.levelsUp = nil; GoldfangDB.hourRuns = nil
      GoldfangDB.hoard = {}; GoldfangDB.trophies = {}; GoldfangDB.weekCard = nil""")
    assert ns.WeekCheck() is None                                        # (nil: not "try again")
    assert not any(x.title == "Last week's card" for x in ns.TrophyItems().values() if x.title)


def test_the_reset_falls_back_to_the_regions_usual_time():
    L, ns = boot()
    thursday = calendar.timegm((2026, 12, 17, 12, 0, 0))                # a Thursday, 12:00 UTC
    L.execute(f"C_DateAndTime = nil; MOCK.now = {thursday}")
    assert ns.LastWeeklyReset() == calendar.timegm((2026, 12, 15, 15, 0, 0))   # the Americas: Tuesday 15:00 UTC
    L.execute("GetCurrentRegion = function() return 3 end")
    assert ns.LastWeeklyReset() == calendar.timegm((2026, 12, 16, 4, 0, 0))    # Europe: Wednesday 04:00 UTC
    tuesday = calendar.timegm((2026, 12, 15, 14, 0, 0))                 # before the reset that day: the week before's
    L.execute(f"GetCurrentRegion = nil; MOCK.now = {tuesday}")
    assert ns.LastWeeklyReset() == calendar.timegm((2026, 12, 8, 15, 0, 0))


def test_a_level_up_is_logged_for_the_week():
    L, ns = boot()
    L.execute("GoldfangDB.levelsUp = nil; MOCK.level = 12")
    ns.LevelUp(13)
    ups = L.execute("return GoldfangDB.levelsUp")
    assert len(ups) == 1 and ups[1].l == 13 and ups[1].c == ns.CharKey()


DUNGEON = """local ns = ...
local me, t0 = ns.CharKey(), MOCK.now - 20000
ns.LootValue = function() return 10000 end                          -- (1g an item)
GoldfangDB.minutes, GoldfangDB.loot = {}, {}
for i = 1, 20 do                                                     -- two visits, 20 minutes each
  table.insert(GoldfangDB.minutes, ns.MinuteString({ t = t0 + i * 60, c = me, f = 60, m = 2000, z = 'Dire Maul', d = 1 }))
end
for i = 1, 20 do
  table.insert(GoldfangDB.minutes, ns.MinuteString({ t = t0 + 7200 + i * 60, c = me, f = 60, m = 2000, z = 'Dire Maul', d = 1 }))
end
-- not counted: out in the world, another character, another dungeon
table.insert(GoldfangDB.minutes, ns.MinuteString({ t = t0 + 9000, c = me, f = 60, m = 900000, z = 'Feralas' }))
table.insert(GoldfangDB.minutes, ns.MinuteString({ t = t0 + 9060, c = 'Alt - Realm', f = 60, m = 900000, z = 'Dire Maul', d = 1 }))
table.insert(GoldfangDB.minutes, ns.MinuteString({ t = t0 + 9120, c = me, f = 60, m = 900000, z = 'Maraudon', d = 1 }))
table.insert(GoldfangDB.loot, ns.LootString({ t = t0 + 300, c = me, k = 'mob', z = 'Dire Maul', items = { [4338] = LOOT } }))
table.insert(GoldfangDB.loot, ns.LootString({ t = t0 + 400, c = me, k = 'mob', z = 'Feralas', items = { [4338] = 500 } }))
GoldfangDB.farmBeat = nil
MOCK.chat = {}
"""


def farm_row(ns):
    items = _rows(ns, ns.GatherItems())
    return items[next(k for k, x in enumerate(items) if x.header == "Farms for your class") + 1]


def test_your_own_dungeon_minutes_measure_the_farm_without_the_companion():
    L, ns = _boot("HUNTER", 60)
    f = farm_row(ns)
    assert f.pill == "reported" and "half an hour there" in f.tip
    L.execute(DUNGEON.replace("LOOT", "3"), ns)                     # 8g coin + 3g loot in 40 minutes: ~16g an hour
    f = farm_row(ns)
    assert f.pill == "measured" and f.value.startswith("~16"), f.value
    assert "Your measured rate, over 2 visits, 0.7 h" in f.sub and "players report ~55-90g/h" in f.sub
    m = ns.ClassFarmMeasured("dire maul")
    assert m.own and m.visits == 2 and int(m.gph) == 165000
    assert ns.FarmBeatCheck() is None                                 # (under what players report: no card)


def test_a_rate_that_beats_the_reports_gets_a_card_once():
    L, ns = _boot("HUNTER", 60)
    L.execute(DUNGEON.replace("LOOT", "60"), ns)                    # 8g + 60g in 40 minutes: 102g an hour
    L.execute("IsInInstance = function() return true, 'party' end")
    assert ns.FarmBeatCheck() is None                                 # (still inside: after the run)
    L.execute("IsInInstance = function() return false, 'none' end")
    assert ns.FarmBeatCheck() == ns.CharKey() + "|Dire Maul North Tribute"
    assert any("Dire Maul North Tribute runs make about 102g an hour, more than the 55-90g" in c
               for c in [str(x) for x in L.execute("return MOCK.chat").values()])
    f = L.execute("local ns = ...; return ns.FunCardShown()", ns)
    assert f is not None and str(f.title.GetText(f.title)).endswith("Your rate beats the reports|r")
    assert str(f.line).startswith("My Dire Maul North Tribute runs make about 102g an hour, measured by Goldfang")
    assert ns.FarmBeatCheck() is None                                 # (once)


def test_last_weeks_card_has_its_first_days_with_the_companion():
    """2026-12-22, the product review: the copied sessions and loot went after 8 days, and the card lost the week's start"""
    L, ns = boot()
    L.execute(WEEK, ns)
    L.execute("""local ns = ...
      local me = ns.CharKey()
      ns.LootValue = function() return 100 end
      for _, s in ipairs(GoldfangDB.sessions) do s.startMoney, s.stopMoney = 0, s.fieldMoney end
      local first = GoldfangDB.sessions[1].start
      GoldfangDB.loot = { (first + 60) .. ";" .. me .. ";mob;0;Durotar;2589:100" }
      ns.data.copied = { chars = { [ns.PlayerName()] = { s = MOCK.now, l = MOCK.now } } }
      ns.PruneCopied(GoldfangDB, MOCK.now)""", ns)
    assert L.execute("return #GoldfangDB.sessions < 3 and #GoldfangDB.oldSessions > 0 and #GoldfangDB.loot == 0")
    assert ns.WeekCheck() is True
    got = dict(rows(L.execute("local ns = ...; return ns.WeekShown()", ns)))
    assert got["Earned out in the world"] == "8g" and got["Best session"] == "6g in 1 h"   # (5g and 1g of loot; 2g)
