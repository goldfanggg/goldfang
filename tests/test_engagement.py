"""Batch 2 of the engagement review (2026-12-15, the owner: "yes start batch 2"): a timed gold plan that says whether
it paid, your own pace in the level-up line, rare Hoard finds on a card that stays, and the daily bounty in the guide
box."""
import pytest

pytest.importorskip("lupa.lua51")
from tests.test_fun import boot, chat   # noqa: E402

PLAN = """local ns = ...
ns.HourPlan = function(m) return { mins = m or 60, total = 3000, steps = {
  { title = 'Farm Murlocs', sub = '', mins = 55, gold = 2000, gph = 2182 },
  { title = 'Post your bags on the AH', sub = '', mins = 5, gold = 1000, where = 'ah' } } } end
ns.LootEarned = function() return MOCK.lootNow or 0 end
GoldfangDB.hourRuns = nil; GoldfangDB.hourRun = nil; GoldfangDB.hourShow = nil; GoldfangDB.outcomes = {}
MOCK.lootNow = 0; MOCK.chat = {}
"""


def later(L, secs):
    L.execute(f"MOCK.now = MOCK.now + {secs}; MOCK.gametime = (MOCK.gametime or 0) + {max(secs, 10)}")


def card(L, ns):
    return L.execute("local ns = ...; return ns.FunCardShown()", ns)


def test_a_timed_plan_counts_what_you_make_and_says_whether_it_paid():
    L, ns = boot()
    L.execute(PLAN, ns)
    r = ns.HourStart(60)
    assert int(r.est) == 2000 and int(r.later) == 1000          # (the farm is the figure to beat; posting pays later)
    assert any("the clock is running: 60 minutes" in c for c in chat(L))
    # the Gold page while it runs: how it's going, and a click finishes it
    items = L.eval("{}")
    ns.HourRows(items, ns.HourPlan(60))
    assert str(items[1].title).startswith("Running: 0 of 60 minutes") and items[1].onClick
    # coin out in the world (Activity's hook), loot, an auction sale from the mailbox, and a post
    ns.OnFieldMoney(1500)
    L.execute("""local ns = ...
      MOCK.lootNow = 900
      GoldfangDB.outcomes = { { t = MOCK.now + 60, c = ns.CharKey(), r = 'sold', m = 400 },
                              { t = MOCK.now + 60, c = 'Someone else', r = 'sold', m = 99999 } }
      GoldfangDB.auctions = GoldfangDB.auctions or {}
      GoldfangDB.auctions[ns.CharKey()] = { { posted = MOCK.now + 120 } }
      MOCK.chat = {}""", ns)
    later(L, 3600)
    ns.HourTick()                                                # (time up)
    lines = chat(L)
    assert any(c.startswith("Goldfang: Your hour paid. The plan said about") and "out in the world. You made" in c
               for c in lines) or any("Your hour paid. The plan said about" in c for c in lines), lines
    f = card(L, ns)
    assert f is not None and "Your hour paid" in str(f.title.GetText(f.title))
    text = " ".join(str(x) for x in f.lines.values())
    assert "in coin and " in text and "in loot." in text and "Your auctions brought in 4s 00c meanwhile, beside the plan." in text, text
    assert "You posted 1 auction, which pays as it sells. The plan put its posting, flips and crafts at about" in text, text
    assert str(f.line).startswith("My hour with Goldfang: the plan said") and str(f.line).endswith("goldfang.gg")
    runs = L.execute("return GoldfangDB.hourRuns")
    assert len(runs) == 1 and runs[1].paid
    assert L.execute("return GoldfangDB.hourRun") is None
    # a second run that falls short, finished early from the Gold page: the record shows on the card
    L.execute("local ns = ...; ns.FunCardShown():Hide(); MOCK.lootNow = 0; GoldfangDB.outcomes = {}; MOCK.chat = {}", ns)
    ns.HourStart(60)
    ns.OnFieldMoney(100)
    # (6g of auctions posted before it don't make it pay: 2026-12-22, the product review)
    L.execute("local ns = ...; GoldfangDB.outcomes = { { t = MOCK.now + 60, c = ns.CharKey(), r = 'sold', m = 60000 } }", ns)
    later(L, 1200)
    items = L.eval("{}")
    ns.HourRows(items, ns.HourPlan(60))
    items[1].onClick()
    f = card(L, ns)
    assert "came in under the plan" in str(f.title.GetText(f.title))
    assert "1 of your last 2 plans paid." in " ".join(str(x) for x in f.lines.values())
    items = L.eval("{}")
    ns.HourRows(items, ns.HourPlan(60))
    assert str(items[1].title) == "Start this plan" and "1 of your last 2 plans paid" in str(items[2].text)


def test_a_run_too_short_isnt_counted_and_one_at_logout_shows_at_the_next_login():
    L, ns = boot()
    L.execute(PLAN, ns)
    ns.HourStart(30)
    later(L, 60)
    assert ns.HourFinish() is None
    assert any("isn't counted" in c for c in chat(L)) and L.execute("return GoldfangDB.hourRuns") is None
    # logging out part-way: counted quietly, the card at the next login
    ns.HourStart(30)
    ns.OnFieldMoney(5000)
    later(L, 1500)
    L.execute("MOCK.fire('PLAYER_LOGOUT')")
    assert card(L, ns) is None
    L.execute("MOCK.chat = {}; MOCK.fire('PLAYER_ENTERING_WORLD', true, false)")
    f = card(L, ns)
    assert f is not None and "Your 30 minutes paid" in str(f.title.GetText(f.title))
    assert L.execute("return GoldfangDB.hourShow") is None


def test_the_timed_plan_is_a_bounty_and_the_bounty_is_a_row():
    L, ns = boot()
    L.execute(PLAN, ns)
    L.execute("""local ns = ...
      ns.BagsForAH = function() return {}, 0 end
      GoldfangDB.bounty = {}""", ns)
    b = ns.Bounty()
    L.execute("local ns = ...; local b = GoldfangDB.bounty[ns.CharKey()]; b.kind, b.target = 'hour', 1", ns)
    ns.BountyRowReset()
    row = ns.BountyRow()
    assert str(row.text) == "Today's bounty: Finish a timed gold plan from the Gold page (0/1)" and not row.done
    assert row.onClick and "Details > Settings > Fun and friends > Daily bounty" in str(row.tip[3])
    assert b is not None
    ns.HourStart(60)
    ns.OnFieldMoney(3000)
    later(L, 3600)
    ns.HourTick()
    assert L.execute("local ns = ...; return GoldfangDB.bounty[ns.CharKey()].done", ns)
    ns.BountyRowReset()
    assert ns.BountyRow().done


def test_the_bounty_is_on_the_gold_tab_above_the_companion_line():
    from tests.test_addon_only_gold import gold_tab
    from tests.test_addon_only_newbie import boot as newbie_boot
    from tests.test_next_box import plain
    L, ns = newbie_boot("Orc")
    rows, texts = gold_tab(L, ns)
    at = [i for i, t in enumerate(texts) if t.startswith("Today's bounty: ")]
    assert at and at[0] < len(texts) - 1, texts
    assert plain(str(rows[-1].title)).startswith("The companion adds")


SPLITS = """local ns = ...
  local xp = ns.XP_TO_NEXT
  local me = ns.PlayerName()
  local s, w = {}, {}
  for l = 30, 33 do s[l] = xp[l] * 0.05; w[l] = true end
  s[34] = xp[34] * 0.04; w[34] = true                                  -- (a quick one: 41 m against a usual 52 m)
  s[35] = xp[35] * 0.07; w[35] = true                                  -- (a slow one)
  GoldfangDB.pace = { [me] = { splits = s, whole = w, level = 36, secs = 0, up = true } }
  GoldfangDB.levelLog = nil; MOCK.chat = {}
  ns.LootEarned = function() return 0 end
"""


def test_the_level_up_line_compares_with_your_own_usual():
    L, ns = boot("UnitLevel = function() return MOCK.lvl or 34 end")
    L.execute(SPLITS, ns)
    ns.LevelUp(34)
    L.execute("MOCK.lvl = 35")
    ns.LevelSay(ns.LevelUp(35))
    lines = chat(L)
    assert any("level 34 done in 41 m, faster than your usual 52 m at levels 30 to 39: " in c
               and c.endswith("Your quickest pace at levels 30 to 39 yet.") for c in lines), lines
    assert L.execute("return GoldfangDB.trophies.best ~= nil")
    L.execute("MOCK.chat = {}; MOCK.lvl = 36")
    ns.LevelSay(ns.LevelUp(36))
    lines = chat(L)
    assert any("level 35 done in 1 h 18 m (your usual at levels 30 to 39 is 55 m): " in c and "quickest" not in c
               for c in lines), lines


def test_your_usual_needs_three_whole_levels_and_old_splits_drop_their_first():
    L, ns = boot("UnitLevel = function() return MOCK.lvl or 44 end")
    # (an alt from before 0.29.96: no `whole`, so its lowest split may be part of a level and is left out)
    L.execute("""local ns = ...
      local xp = ns.XP_TO_NEXT
      GoldfangDB.pace = { Alt = { splits = { [40] = 60 * 60, [41] = xp[41] * 0.05, [42] = xp[42] * 0.05 } } }""", ns)
    assert ns.LevelUsual(44) is None
    L.execute("""local ns = ...
      local xp = ns.XP_TO_NEXT
      GoldfangDB.pace = { Alt = { splits = { [40] = 60 * 60, [41] = xp[41] * 0.05, [42] = xp[42] * 0.05,
        [43] = xp[43] * 0.05 } } }""", ns)
    usual = L.execute("local ns = ...; return {ns.LevelUsual(44)}", ns)
    assert abs(float(usual[1]) - 111800 * 0.05) < 1 and int(usual[2]) == 40 and int(usual[3]) == 49
    # a level begun part-way (logged in at it) isn't whole
    L.execute("""local ns = ...
      GoldfangDB.pace[ns.PlayerName()] = { splits = {}, whole = {}, level = 19, secs = 0 }
      MOCK.lvl = 20
      MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.pace[ns.PlayerName()].secs = 600
      MOCK.lvl = 21
      MOCK.fire('PLAYER_LEVEL_UP', 21)""", ns)
    got = L.execute("local ns = ...; return {ns.LevelTime(20)}", ns)
    assert int(got[1]) >= 600 and got[2] is False


def test_a_rare_hoard_find_gets_a_card_that_stays():
    L, ns = boot()
    L.execute("""local ns = ...
      GoldfangDB.hoard = nil; GoldfangDB.hoardSeeded = true
      MOCK.copied = nil
      ns.CopyWindow = function(title, note, text) MOCK.copied = text end""", ns)
    ns.TrophyCheck()
    pick = L.execute("""local ns = ...
      local rare, common
      for _, st in ipairs(ns.HOARD) do
        for _, e in ipairs(st.items) do
          if e[3] >= 1000 and not rare then rare = e end
          if e[3] < 1000 and not common then common = e end
        end
      end
      return { rare[1], rare[2], common[1] }""", ns)
    ns.HoardLoot(L.eval("{ [%d] = 1 }" % int(pick[1])))
    f = card(L, ns)
    assert f is not None and str(f.title.GetText(f.title)).find("Hoard: " + str(pick[2])) >= 0
    text = " ".join(str(x) for x in f.lines.values())
    assert text.startswith("A 1 in ") and "find, by Classic's odds." in text and " of " in text and "found." in text
    assert "for my Goldfang Hoard" in str(f.line)
    assert f.GetScript(f, "OnUpdate") is None                                # (no fade: it stays till closed)
    L.execute("local ns = ...; ns.FunCardShown().copy:GetScript('OnClick')()", ns)
    assert "for my Goldfang Hoard" in str(L.execute("return MOCK.copied"))
    # a commoner find keeps the toast
    L.execute("local ns = ...; ns.FunCardShown():Hide()", ns)
    ns.HoardLoot(L.eval("{ [%d] = 1 }" % int(pick[3])))
    assert card(L, ns) is None


def test_under_leveling_the_bounty_takes_a_spare_row_until_its_done():
    from tests.test_next_box import boot as box_boot, quiet, rows, titles
    L, ns = box_boot(log=False)
    quiet(L, ns)
    L.execute("""local ns = ...
      ns.BountyRow = function() return { text = "Today's bounty: Sell 3 auctions (1/3)", done = MOCK.bountyDone,
        tip = { "Today's bounty" } } end""", ns)
    assert "Today's bounty: Sell 3 auctions (1/3)" in titles(L, ns)
    L.execute("MOCK.bountyDone = true")
    assert not any(t.startswith("Today's bounty") for t in titles(L, ns))
    # (a busier step: the bounty is the last to get a row, and goes on the status line's hover)
    L.execute("MOCK.bountyDone = nil")
    ns.GuideNearby = L.eval("function() return { title = 'Accept Grimtotem Spying', yards = 30, st = { q = 101 } } end")
    ns.GuideAsYouGo = L.eval("function() return { { q = 1, text = 'Scorpid Worker slain: 0/10' } } end")
    ns.ArrowBearing = L.eval("function() return 30, 0 end")
    t = titles(L, ns)
    assert not any(x.startswith("Today's bounty") for x in t), t
    assert "Today's bounty: Sell 3 auctions (1/3)" in rows(L, ns)[-1].tip


def test_your_pace_leaves_out_gold_moved_between_your_own_characters():
    """2026-12-22, the product review: 90g mailed over from your bank read as 30g an hour"""
    L, ns = boot()
    L.execute("""local ns = ...
      GoldfangDB.sessions = { { char = ns.CharKey(), start = MOCK.now - 20000, stop = MOCK.now - 9200,
        startMoney = 10000, stopMoney = 940000, ownMoney = 900000 } }""", ns)
    ns.GoldTabRowsReset()
    assert ns.GoldPace().gph == 10000


def test_a_reload_leaves_the_timed_plan_running_and_the_next_login_ends_it_where_you_left():
    """2026-12-22, the product review: the game sends PLAYER_LOGOUT for a /reload too, and the run ended there"""
    L, ns = boot()
    L.execute(PLAN, ns)
    ns.HourStart(60)
    later(L, 600)
    L.execute("MOCK.fire('PLAYER_LOGOUT'); MOCK.fire('PLAYER_ENTERING_WORLD', false, true)")
    later(L, 600)
    assert card(L, ns) is None and L.execute("return GoldfangDB.hourRun ~= nil and GoldfangDB.hourRun.made == nil")
    L.execute("MOCK.fire('PLAYER_LOGOUT')")
    later(L, 3 * 86400)                                             # (days later: the run ended at the logout)
    L.execute("MOCK.fire('PLAYER_ENTERING_WORLD', true, false)")
    assert L.execute("return GoldfangDB.hourRun") is None and card(L, ns) is not None
    assert L.execute("return GoldfangDB.hourRuns[1].secs") == 1200


def test_a_run_the_game_closed_on_ends_where_it_was_last_seen():
    """2026-12-22, the second review: no logout after a crash, so the run ended at the next login, the time away in it"""
    L, ns = boot()
    L.execute(PLAN, ns)
    ns.HourStart(60)
    L.execute("""local ns = ...
      ns.session.stop, ns.session.start = MOCK.now + 900, MOCK.now - 60
      ns.session = nil""", ns)                                      # (as the next login closes a crashed session)
    later(L, 86400)
    L.execute("MOCK.fire('PLAYER_ENTERING_WORLD', true, false)")
    ns.HourTick()
    assert L.execute("return GoldfangDB.hourRuns[1].secs") == 900
