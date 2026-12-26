"""The raid lockout's price pattern, measured (2026-12-15, the engagement review's "weekly ritual for raid night", the
owner: "build the measured version"): the feed producer works out, from every house's daily prices, which day of the
lockout an item sells best on, and sends it only when whole lockouts since raids opened agree."""
import datetime as dt

from wowgold import analytics as A
from wowgold import pricefeed as PF
from wowgold.db import connect

OPEN = dt.date(2026, 12, 9)        # a Wednesday: the Americas' lockout began Tuesday Dec 8, Europe's on the 9th


def _daily(con, houses, items, start, days):
    """feed_daily rows: items = {item: fn(house, day index from start) -> price}"""
    PF._ensure_daily(con)
    rows = []
    for h in houses:
        for k in range(days):
            day = (start + dt.timedelta(days=k)).isoformat()
            for item, fn in items.items():
                p = fn(h, k)
                if p:
                    rows.append((h, item, day, int(p)))
    con.executemany("INSERT OR REPLACE INTO feed_daily VALUES (?,?,?,?)", rows)
    con.commit()


def _at(d):
    return int(dt.datetime.combine(d, dt.time(12), dt.timezone.utc).timestamp())


ITEMS = {
    13510: lambda h, k: 4000 * (1.25 if k % 7 == 1 else 1.0),        # Flask: 25% up on day 1 (Wednesday), every week
    13444: lambda h, k: 200 * (1.30 if k == 1 else 1.0),              # Major Mana: up only in the first lockout
    2589: lambda h, k: 50 + (k % 3),                                  # Linen: no pattern
    13463: lambda h, k: 70 * (1.12 if k % 7 == 6 else 1.0),           # Dreamfoil: 12% up the day before the reset
}


def test_a_pattern_two_whole_lockouts_agree_on_is_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "RAID_UNLOCK", OPEN)
    con = connect(tmp_path / "feed.sqlite")
    start = dt.date(2026, 12, 8)                                      # (the Americas' lockout raids opened in)
    _daily(con, [1, 2, 3, 4, 5], ITEMS, start, 21)
    lo = PF.lockout(con, "us", _at(dt.date(2026, 12, 23)))           # two whole lockouts before today's
    assert lo["resetDay"] == 1 and lo["weeks"] == 2
    items = {int(k): v for k, v in lo["items"].items()}
    assert items[13510][0] == 1 and abs(items[13510][1] - 0.25) < 0.02 and items[13510][2] == 2
    assert items[13463][0] == 6 and items[13463][1] >= 0.10
    assert 13444 not in items                                         # (one lockout's spike: not a pattern)
    assert 2589 not in items
    # one whole lockout so far: nothing yet
    lo = PF.lockout(con, "us", _at(dt.date(2026, 12, 16)))
    assert lo["weeks"] == 1 and lo["items"] == {}
    # before raids open: nothing
    assert PF.lockout(con, "us", _at(dt.date(2026, 12, 5)))["weeks"] == 0


def test_too_few_houses_or_a_gap_in_the_week_sends_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "RAID_UNLOCK", OPEN)
    con = connect(tmp_path / "feed.sqlite")
    start = dt.date(2026, 12, 8)
    _daily(con, [1, 2, 3], {13510: ITEMS[13510]}, start, 14)          # three houses: under LOCKOUT_HOUSES
    _daily(con, [4, 5, 6, 7], {13510: lambda h, k: 0 if k == 3 else ITEMS[13510](h, k)}, start, 14)   # a day missing
    assert PF.lockout(con, "us", _at(dt.date(2026, 12, 23)))["items"] == {}


def test_europe_counts_from_its_wednesday_reset_and_the_feed_carries_it(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "RAID_UNLOCK", OPEN)
    con = connect(tmp_path / "feed.sqlite")
    start = dt.date(2026, 12, 9)                                      # (Europe's: the reset's Wednesday)
    _daily(con, [1, 2, 3, 4], {13510: lambda h, k: 4000 * (1.2 if k % 7 == 2 else 1.0)}, start, 14)
    lo = PF.lockout(con, "eu", _at(dt.date(2026, 12, 23)))
    assert lo["resetDay"] == 2 and lo["items"]["13510"][0] == 2
    # the companion reads it, and a bad or older feed gives nothing
    got = PF.lockout_of({"lockout": lo})
    assert got["items"][13510][0] == 2 and got["resetDay"] == 2
    assert PF.lockout_of({}) == {} and PF.lockout_of({"lockout": {"items": {"1": [9, 0.2, 2]}}})["items"] == {}


# ------------------------------------------------------------------------------------------------ the shipped file

def test_the_release_ships_the_pattern_for_players_without_the_companion():
    from wowgold import pricesnapshot as PS
    feed = {"at": 1, "houses": {"1": {"name": "Horde", "items": {"13510": [400000, 1, 5, 5, 20.0, 400000, 0.5]}}},
            "lockout": {"resetDay": 1, "weeks": 2, "items": {"13510": [1, 0.25, 2]}}}
    text = PS.render({"us": feed})
    assert 'lockout = { us = { r = 1, w = 2, i = "|13510=1,25,2" } },' in text
    assert PS.read  # (the rows' reader is untouched by it)
    import lupa.lua51 as lupa
    L = lupa.LuaRuntime()
    ns = L.eval("{}")
    L.execute(text.replace("local _, ns = ...", "local ns = ..."), ns)
    assert ns.pricesShipped.lockout.us.i == "|13510=1,25,2"


# ------------------------------------------------------------------------------------------------ the guide box row

import calendar  # noqa: E402

import pytest  # noqa: E402

lupa = pytest.importorskip("lupa.lua51")
from tests.test_fun import boot  # noqa: E402

WEDNESDAY = calendar.timegm((2026, 12, 23, 12, 0, 0))   # (the Americas' lockout began Tuesday: day 1)
PLAN = """local ns = ...
ns.data.plan = ns.data.plan or {}
ns.data.plan.lockout = { resetDay = 1, weeks = 2, items = {
  [13510] = { best = 1, lift = 0.25, weeks = 2 }, [13463] = { best = 6, lift = 0.12, weeks = 2 },
  [13444] = { best = 1, lift = 0.31, weeks = 2 } } }
ns.ItemName = function(id) return ({ [13510] = 'Flask of the Titans', [13463] = 'Dreamfoil', [13444] = 'Major Mana Potion' })[id] end
MOCK.counts[13510] = 3; MOCK.bankcounts[13510] = 2; MOCK.counts[13463] = 20
ns.LockoutRowReset()
"""


@pytest.mark.parametrize("packed", (True, False))
def test_the_gold_tab_says_what_you_hold_that_sells_best_today(packed):
    L, ns = boot()
    L.execute(f"MOCK.now = {WEDNESDAY}")
    L.execute(PLAN, ns)
    if packed:   # (a companion before 0.29.130 wrote a table per item)
        from wowgold.pricefeed import lockout_line
        ns.data.plan.lockout["items"] = lockout_line({13510: (1, 0.25, 2), 13463: (6, 0.12, 2), 13444: (1, 0.31, 2)})
        ns.LockoutRowReset()
    assert ns.LockoutDay(ns.Lockout()) == 1
    r = ns.LockoutRow()
    assert r.text == "Sells best today: Flask of the Titans x5"           # (bags and bank; Dreamfoil's day is Monday)
    tip = [str(x) for x in r.tip.values()]
    assert "In each of the last 2 weeks since raids opened, these sold best on Wednesdays" in tip[1]
    assert "Flask of the Titans x5: about 25% over its usual price that week." in tip
    # (nor a tool, nor what your crafts keep: 2026-12-24, "Sells best today: Flint and Tinder x1" to a cook)
    if not packed:
        ns.data.plan.lockout["items"][4471] = L.eval("{ best = 1, lift = 0.9, weeks = 2 }")
        L.execute("MOCK.counts[4471] = 1; GOLDFANG_NS = ...; KEEP = GOLDFANG_NS.CraftKeep; GOLDFANG_NS.CraftKeep = function() return { [13510] = 2 } end", ns)
        ns.LockoutRowReset()
        assert ns.LockoutRow().text == "Sells best today: Flask of the Titans x3"
        L.execute("GOLDFANG_NS.CraftKeep = KEEP"); ns.LockoutRowReset()
        r = ns.LockoutRow()
    opened = []
    ns.ShowDetails = lambda k: opened.append(k)
    r.onClick()
    assert opened == ["market"]                                            # (not at the auction house: raid prep)
    # holding none of today's: no row
    L.execute("local ns = ...; MOCK.counts[13510] = 0; MOCK.bankcounts[13510] = 0; ns.LockoutRowReset()", ns)
    assert ns.LockoutRow() is None
    # Monday: the Dreamfoil
    L.execute(f"local ns = ...; MOCK.now = {WEDNESDAY + 5 * 86400}; ns.LockoutRowReset()", ns)
    assert ns.LockoutRow().text == "Sells best today: Dreamfoil x20"


def test_without_the_companion_the_release_s_pattern_is_used():
    L, ns = boot()
    L.execute(f"MOCK.now = {WEDNESDAY}")
    L.execute("""local ns = ...
      ns.data.plan = ns.data.plan or {}; ns.data.plan.lockout = nil; ns.pricesAt = nil
      ns.pricesShipped = { at = 1, us = function() return {} end, lockout = { us = { r = 1, w = 2, i = "|13510=1,25,2|13444=3,40,2" } } }
      GetCurrentRegion = function() return 1 end
      MOCK.counts[13510] = 1""", ns)
    ns.UseShippedPrices()
    L.execute("local ns = ...; ns.LockoutRowReset(); ns.ItemName = function() return 'Flask of the Titans' end", ns)
    assert ns.LockoutRow().text == "Sells best today: Flask of the Titans x1"
    # no pattern anywhere: nothing, whatever day it is
    L.execute("local ns = ...; ns.lockoutShipped = nil; ns.LockoutRowReset()", ns)
    assert ns.Lockout() is None and ns.LockoutRow() is None
